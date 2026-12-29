/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdspcsession.cpp (PCX1112A): see hdspcsession.h. UNCOMPILED until the queue line "pcx-glibc-pc" (R/PCX1112A/RAND-COADA.txt).
 */
#include <lib/dvb/hdspcsession.h>
#include <lib/dvb/hdsdrmsink.h>
#include <lib/base/eerror.h>
#include <lib/gdi/sdl.h>
#include <lib/gdi/hdsdrm.h>
#include <gst/gst.h>
#include <gst/app/gstappsrc.h>
#include <gst/app/gstappsink.h>
#include <gst/video/video.h>
#include <poll.h>
#include <unistd.h>
#include <fcntl.h>
#include <string.h>
#include <time.h>
#include <stdio.h>
#include <stdarg.h>

void hdsPcLog(const char *fmt, ...);

void hdsPcLog(const char *fmt, ...)
{
	/* debugging (PCX1112A): in emulator, /iesire/hdspc.log; on the image the folder is missing and nothing is written */
	FILE *f = fopen("/iesire/hdspc.log", "a");
	if (!f)
		return;
	va_list ap;
	va_start(ap, fmt);
	vfprintf(f, fmt, ap);
	va_end(ap);
	fclose(f);
}

eHdsPcSession::eHdsPcSession(eDVBDemux *demux) : m_demux(demux)
{
	if (!gst_is_initialized())
		gst_init(nullptr, nullptr);
}

eHdsPcSession::~eHdsPcSession()
{
	stop();
}

/* Frame from fakesink (handoff signal): fakesink with sync=true is playbin's usual sink-clock; appsink with pull in callback stopped the
   pipeline after 2-3 frames in enigma2 (11.12.2026), although the same chain with fpsdisplaysink works at 25 fps in gst-launch. */
/* Frame rate (workaround, 11.12.2026): in enigma2, the playbin pipeline with this sink hangs in gst_base_sink_wait_clock for tens of seconds after 3 frames
   (gdb), even though the same pipeline in gst-launch, with the same sound via PulseAudio, runs at 25 fps; the cause of the clock issue is unknown. So the
   sink runs with sync=false, the queue before it DOES NOT drop frames (backpressure keeps the source at pace), and the frame is held until its time on
   the wall clock, starting from the first frame; on a jump (pause, seek) of over 0.4 s, the base resumes. */
static void ritmCadru(GstBuffer *buf)
{
	static gint64 baza_perete = 0, baza_pts = 0;
	if (!buf || !GST_BUFFER_PTS_IS_VALID(buf))
		return;
	gint64 pts = (gint64)(GST_BUFFER_PTS(buf) / 1000);
	gint64 acum = g_get_monotonic_time();
	if (!baza_perete) { baza_perete = acum; baza_pts = pts; }
	gint64 asteapta = (baza_perete + (pts - baza_pts)) - acum;
	if (asteapta > 400000 || asteapta < -400000) { baza_perete = acum; baza_pts = pts; return; }
	if (asteapta > 0)
		g_usleep(asteapta);
}

static void predaCadru(GstElement *, GstBuffer *buf, GstPad *pad, gpointer)
{
	ritmCadru(buf);
	GstCaps *caps = gst_pad_get_current_caps(pad);
	GstVideoInfo info;
	GstVideoFrame fr;
	if (caps && buf && gst_video_info_from_caps(&info, caps) && GST_VIDEO_INFO_FORMAT(&info) == GST_VIDEO_FORMAT_I420 &&
		gst_video_frame_map(&fr, &info, buf, GST_MAP_READ))
	{
		int w = GST_VIDEO_FRAME_WIDTH(&fr) & ~1, h = GST_VIDEO_FRAME_HEIGHT(&fr) & ~1;
		std::vector<uint8_t> o((size_t)w * h * 3 / 2);
		uint8_t *d = o.data();
		for (int p = 0; p < 3; ++p)
		{
			int pw = p ? w / 2 : w, ph = p ? h / 2 : h;
			const uint8_t *src = (const uint8_t *)GST_VIDEO_FRAME_PLANE_DATA(&fr, p);
			int st = GST_VIDEO_FRAME_PLANE_STRIDE(&fr, p);
			for (int y = 0; y < ph; ++y)
			{
				memcpy(d, src + (size_t)y * st, pw);
				d += pw;
			}
		}
		gst_video_frame_unmap(&fr);
		static int nr = 0;
		if (++nr <= 3 || nr % 500 == 0)
			hdsPcLog("[hdspc] cadrul %d: %dx%d t=%lld ms\n", nr, w, h, (long long)(g_get_monotonic_time() / 1000));
		gSDLDC::setVideoFrame(o.data(), w, h);
	}
	if (caps)
		gst_caps_unref(caps);
}


/* RBX2212A: on the boxes with a video layer of their own (lib/gdi/hdsdrm.h) the picture goes to it as the chip decoded it; videoconvert only
   passes it on, and turns to NV12 what the processor decoded. The name "videosink" tells the player whose error it is. */
static GstElement *binDrm()
{
	GstElement *sink = hdsDrmSinkNou();
	if (!sink)
		return nullptr;
	GstElement *bin = gst_bin_new("videosink"), *coada = gst_element_factory_make("queue", nullptr), *conv = gst_element_factory_make("videoconvert", nullptr);
	if (!coada || !conv)
	{
		eWarning("[hdspc] video layer: queue or videoconvert is missing, the picture is drawn by the processor");
		if (coada) gst_object_unref(coada);
		if (conv) gst_object_unref(conv);
		gst_object_unref(sink);
		gst_object_unref(bin);
		return nullptr;
	}
	/* few pictures wait here: the decoder has only a handful of them and needs them back */
	g_object_set(coada, "max-size-buffers", 2, "max-size-bytes", 0, "max-size-time", (guint64)0, nullptr);
	gst_bin_add_many(GST_BIN(bin), coada, conv, sink, nullptr);
	gst_element_link_many(coada, conv, sink, nullptr);
	GstPad *p = gst_element_get_static_pad(coada, "sink");
	gst_element_add_pad(bin, gst_ghost_pad_new("sink", p));
	gst_object_unref(p);
	return bin;
}

/* called from pmt.cpp: a video track that this box can neither decode in its chip nor follow with the processor is noted there as unknown, so
   the message with the name of the format appears at once and the sound still plays, instead of a few pictures a second */
bool hdsPcDecodeaza(int tip)
{
	enum { H265 = 7 };
	return tip != H265 || !eHdsDrm::ecran().activ();
}

GstElement *hdsPcVideoSink()
{
	if (GstElement *drm = binDrm())
		return drm;
	GError *err = nullptr;
	GstElement *bin = gst_parse_bin_from_description(
		"queue max-size-buffers=3 ! videoconvert ! video/x-raw,format=I420 ! fakesink name=hdsvid sync=false signal-handoffs=true silent=true", TRUE, &err);
	if (!bin)
	{
		hdsPcLog("[hdspc] sink video: %s\n", err ? err->message : "?");
		return nullptr;
	}
	hdsPcLog("[hdspc] sink video creat\n");
	GstElement *as = gst_bin_get_by_name(GST_BIN(bin), "hdsvid");
	if (as)
	{
		g_signal_connect(as, "handoff", G_CALLBACK(predaCadru), nullptr);
		gst_object_unref(as);
	}
	return bin;
}

void hdsPcVideoClear()
{
	gSDLDC::clearVideoFrame();
}

void eHdsPcSession::padAdaugat(GstElement *dec, void *pad_, void *self_)
{
	GstPad *pad = (GstPad *)pad_;
	GstElement *pipe = (GstElement *)GST_ELEMENT_PARENT(dec);
	GstCaps *caps = gst_pad_get_current_caps(pad);
	if (!caps)
		caps = gst_pad_query_caps(pad, nullptr);
	const gchar *nume = gst_structure_get_name(gst_caps_get_structure(caps, 0));
	GstElement *lant = nullptr;
	if (g_str_has_prefix(nume, "video/") && (lant = binDrm()))
		;
	else if (g_str_has_prefix(nume, "video/"))
	{
		lant = gst_parse_bin_from_description(
			"queue max-size-buffers=3 ! videoconvert ! video/x-raw,format=I420 ! fakesink name=hdsvid sync=false signal-handoffs=true silent=true", TRUE, nullptr);
	}
	else if (g_str_has_prefix(nume, "audio/"))
	{
		lant = gst_parse_bin_from_description(
			"queue ! audioconvert ! audioresample ! autoaudiosink sync=true", TRUE, nullptr);
	}
	gst_caps_unref(caps);
	if (!lant)
		return;
	gst_bin_add(GST_BIN(pipe), lant);
	gst_element_sync_state_with_parent(lant);
	GstPad *sk = gst_element_get_static_pad(lant, "sink");
	gst_pad_link(pad, sk);
	gst_object_unref(sk);
	if (g_str_has_prefix(nume, "video/"))
	{
		/* appsink is in the chain above: we guess by name. */
		GstElement *as = gst_bin_get_by_name(GST_BIN(lant), "hdsvid");
		if (as)
		{
			g_signal_connect(as, "handoff", G_CALLBACK(predaCadru), nullptr);
			gst_object_unref(as);
		}
	}
	(void)self_;
}

/* RBX2212A: reads what the pipeline says; true after an error of the decoder of the chip (a damaged stream, a driver that stopped): the
   pipeline has to be made again (hdsDrmEroareCip says with which decoder) */
static bool eroareDeLaCip(GstElement *pipe)
{
	bool reia = false;
	GstBus *bus = pipe ? gst_element_get_bus(pipe) : nullptr;
	if (!bus)
		return false;
	while (GstMessage *m = gst_bus_pop_filtered(bus, (GstMessageType)(GST_MESSAGE_ERROR | GST_MESSAGE_LATENCY)))
	{
		if (GST_MESSAGE_TYPE(m) == GST_MESSAGE_LATENCY)
			gst_bin_recalculate_latency(GST_BIN(pipe));
		else
		{
			GError *er = nullptr;
			gchar *d = nullptr;
			gst_message_parse_error(m, &er, &d);
			eWarning("[hdspc] %s: %s (%s)", GST_OBJECT_NAME(GST_MESSAGE_SRC(m)), er ? er->message : "?", d ? d : "");
			if (hdsDrmDinCip(GST_MESSAGE_SRC(m)) && !reia)
			{
				reia = true;
				hdsDrmEroareCip();
			}
			if (er) g_error_free(er);
			g_free(d);
		}
		gst_message_unref(m);
	}
	gst_object_unref(bus);
	return reia;
}

void eHdsPcSession::pornesteGst()
{
	m_pipe = gst_pipeline_new("hds-pc");
	hdsDrmPregateste(m_pipe);
	m_src = gst_element_factory_make("appsrc", "src");
	GstElement *dec = gst_element_factory_make("decodebin", "dec");
	if (!m_pipe || !m_src || !dec)
	{
		eWarning("[hdspc] lipsesc elementele GStreamer (appsrc, decodebin)");
		return;
	}
	g_object_set(m_src, "is-live", TRUE, "format", GST_FORMAT_TIME, "do-timestamp", TRUE, "max-bytes", (guint64)(8 << 20), "block", FALSE, nullptr);
	GstCaps *c = gst_caps_from_string("video/mpegts,systemstream=true,packetsize=188");
	gst_app_src_set_caps(GST_APP_SRC(m_src), c);
	gst_caps_unref(c);
	gst_bin_add_many(GST_BIN(m_pipe), m_src, dec, nullptr);
	gst_element_link(m_src, dec);
	g_signal_connect(dec, "pad-added", G_CALLBACK(+[](GstElement *d, GstPad *p, gpointer s) { eHdsPcSession::padAdaugat(d, p, s); }), this);
	gst_element_set_state(m_pipe, GST_STATE_PLAYING);
}

void eHdsPcSession::opresteGst()
{
	if (m_pipe)
	{
		gst_element_set_state(m_pipe, GST_STATE_NULL);
		gst_object_unref(m_pipe);
	}
	m_pipe = nullptr;
	m_src = nullptr;
	gSDLDC::clearVideoFrame();
}

void eHdsPcSession::fir()
{
	using namespace hdspcdec;
	std::vector<Flux> fl;
	if (m_vpid >= 0) fl.push_back({ m_vpid, tipVideo(m_vtype), false });
	if (m_apid >= 0)
	{
		int t = tipAudio(m_atype);
		fl.push_back({ m_apid, t, t == 0x81 || t == 0x87 });
	}
	uint8_t ccPat = 0, ccPmt = 0;
	int versiune = 0;
	std::vector<uint8_t> tab = tabele(m_pcr >= 0 ? m_pcr : m_vpid, fl, ccPat, ccPmt, versiune);
	std::vector<uint8_t> rest;
	std::vector<uint8_t> buf(188 * 64);
	time_t ultima = 0;
	while (m_run)
	{
		if (eHdsDrm::ecran().activ() && eroareDeLaCip(m_pipe))
		{
			opresteGst();
			pornesteGst();
			ultima = 0;
			rest.clear();
			continue;
		}
		time_t acum = time(nullptr);
		if (m_src && (acum != ultima))
		{
			/* tables at the beginning and every second (own cc: our PSI packets have nothing to do with theirs). */
			std::vector<uint8_t> t = tabele(m_pcr >= 0 ? m_pcr : m_vpid, fl, ccPat, ccPmt, versiune);
			GstBuffer *b = gst_buffer_new_memdup(t.data(), t.size());
			gst_app_src_push_buffer(GST_APP_SRC(m_src), b);
			ultima = acum;
		}
		struct pollfd p = { m_fd[0], POLLIN, 0 };
		if (poll(&p, 1, 200) <= 0)
			continue;
		ssize_t n = read(m_fd[0], buf.data(), buf.size());
		if (n <= 0)
			continue;
		rest.insert(rest.end(), buf.begin(), buf.begin() + n);
		size_t intregi = rest.size() / 188 * 188;
		if (!intregi || !m_src)
			continue;
		GstBuffer *b = gst_buffer_new_memdup(rest.data(), intregi);
		gst_app_src_push_buffer(GST_APP_SRC(m_src), b);
		rest.erase(rest.begin(), rest.begin() + intregi);
	}
}

int eHdsPcSession::play(int vpid, int vtype, int apid, int atype, int pcrpid)
{
	if (m_run && vpid == m_vpid && vtype == m_vtype && apid == m_apid && atype == m_atype && pcrpid == m_pcr)
	{
		if (m_pipe)
			gst_element_set_state(m_pipe, GST_STATE_PLAYING);
		return 0;
	}
	stop();
	if (vpid < 0 && apid < 0)
		return 0;
	m_vpid = vpid; m_vtype = vtype; m_apid = apid; m_atype = atype; m_pcr = pcrpid;
	if (pipe(m_fd) < 0)
		return -1;
	if (!m_demux || m_demux->createTSRecorder(m_rec))
	{
		eWarning("[hdspc] recorderul TS nu se poate crea");
		stop();
		return -1;
	}
	std::vector<int> pids = hdspcdec::pidDeCerut(pcrpid, vpid, apid);
	for (size_t i = 0; i < pids.size(); ++i)
		m_rec->addPID(pids[i]);
	m_rec->setTargetFD(m_fd[1]);
	m_run = true;
	pornesteGst();
	m_thr = std::thread(&eHdsPcSession::fir, this);
	m_rec->start();
	return 0;
}

int eHdsPcSession::pause(bool pe)
{
	if (m_pipe)
		gst_element_set_state(m_pipe, pe ? GST_STATE_PAUSED : GST_STATE_PLAYING);
	return 0;
}

void eHdsPcSession::stop()
{
	if (m_rec)
	{
		m_rec->stop();
		m_rec = 0;
	}
	m_run = false;
	if (m_thr.joinable())
		m_thr.join();
	opresteGst();
	for (int i = 0; i < 2; ++i)
		if (m_fd[i] >= 0)
		{
			close(m_fd[i]);
			m_fd[i] = -1;
		}
	m_vpid = m_apid = m_pcr = -1;
}
