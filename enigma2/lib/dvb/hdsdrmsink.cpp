/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsdrmsink.cpp (RBX2212A): see hdsdrmsink.h.
 */
#include <lib/dvb/hdsdrmsink.h>
#include <lib/gdi/hdsdrm.h>
#include <lib/base/eerror.h>

#include <gst/gst.h>
#include <gst/video/video.h>
#include <gst/video/gstvideosink.h>
#include <gst/allocators/gstdmabuf.h>
#include <gst/pbutils/missing-plugins.h>
#include <string.h>
#include <atomic>
#include <mutex>

struct HdsDrmSink
{
	GstVideoSink parinte;
	GstVideoInfo info;
	gboolean are_info;
	GstBuffer *pe_ecran;               /* the picture on the screen: its memory must not go back to the decoder */
	eHdsDrm::Tampon tampon[3];
	int urmatorul;
	gint64 ultima;                     /* time of the last picture on the screen, us */
	guint nr, copiate, tarzii;
	gint64 lunga;
};
struct HdsDrmSinkClass { GstVideoSinkClass parinte; };

G_DEFINE_TYPE(HdsDrmSink, hds_drm_sink, GST_TYPE_VIDEO_SINK)

static GstStaticPadTemplate s_pad = GST_STATIC_PAD_TEMPLATE("sink", GST_PAD_SINK, GST_PAD_ALWAYS,
	GST_STATIC_CAPS("video/x-raw, format=(string)NV12, width=(int)[ 16, 4096 ], height=(int)[ 16, 2304 ], framerate=(fraction)[ 0/1, 240/1 ]"));

static std::atomic<unsigned> s_aratate, s_copiate, s_tarzii, s_pierdute, s_lunga;
static std::atomic<int> s_w, s_h, s_fn, s_fd, s_intretesut, s_lat;

HdsDrmCifre hdsDrmCifre()
{
	HdsDrmCifre c = { s_aratate, s_copiate, s_tarzii, s_pierdute, s_lunga, s_w, s_h, s_fn, s_fd, s_intretesut != 0, s_lat != 0 };
	return c;
}

/* the frame buffers of a decoder memory, kept with it: the decoder turns a few memories round and round */
struct CadruPastrat { uint32_t fb[3]; gsize loc[2]; gint pas[2]; bool campuri; };

static GQuark quarkCadru()
{
	static GQuark q = g_quark_from_static_string("hds-drm-cadru");
	return q;
}

static void stergePastrat(gpointer p)
{
	CadruPastrat *c = (CadruPastrat *)p;
	eHdsDrm::ecran().stergeCadru(c->fb);
	delete c;
}

static CadruPastrat *cadrulMemoriei(GstBuffer *buf, const GstVideoInfo &info, bool campuri)
{
	if (gst_buffer_n_memory(buf) != 1)
		return nullptr;
	GstMemory *mem = gst_buffer_peek_memory(buf, 0);
	if (!gst_is_dmabuf_memory(mem))
		return nullptr;
	CadruPastrat n;
	memset(&n, 0, sizeof(n));
	n.campuri = campuri;
	GstVideoMeta *vm = gst_buffer_get_video_meta(buf);
	for (int i = 0; i < 2; ++i) {
		n.loc[i] = mem->offset + (vm ? vm->offset[i] : GST_VIDEO_INFO_PLANE_OFFSET(&info, i));
		n.pas[i] = vm ? vm->stride[i] : GST_VIDEO_INFO_PLANE_STRIDE(&info, i);
	}
	CadruPastrat *c = (CadruPastrat *)gst_mini_object_get_qdata(GST_MINI_OBJECT_CAST(mem), quarkCadru());
	if (c && c->campuri == n.campuri && !memcmp(c->loc, n.loc, sizeof(n.loc)) && !memcmp(c->pas, n.pas, sizeof(n.pas)))
		return c;
	eHdsDrm::Cadru k = { gst_dmabuf_memory_get_fd(mem), (uint32_t)GST_VIDEO_INFO_WIDTH(&info), (uint32_t)GST_VIDEO_INFO_HEIGHT(&info),
		{ (uint32_t)n.pas[0], (uint32_t)n.pas[1] }, { (uint32_t)n.loc[0], (uint32_t)n.loc[1] } };
	if (!eHdsDrm::ecran().faCadru(k, campuri, n.fb))
		return nullptr;
	c = new CadruPastrat(n);
	gst_mini_object_set_qdata(GST_MINI_OBJECT_CAST(mem), quarkCadru(), c, stergePastrat);
	return c;
}

static void noteazaPas(HdsDrmSink *s, gint64 pas_us)
{
	gint64 acum = g_get_monotonic_time();
	if (s->ultima) {
		gint64 d = acum - s->ultima;
		if (d > s->lunga)
			s_lunga = (s->lunga = d) / 1000;
		if (pas_us && d > pas_us + pas_us / 2 + 8000)
			s_tarzii = ++s->tarzii;
	}
	s->ultima = acum;
	s_aratate = ++s->nr;
}

static GstFlowReturn arataCadrul(GstVideoSink *vs, GstBuffer *buf)
{
	HdsDrmSink *s = (HdsDrmSink *)vs;
	eHdsDrm &e = eHdsDrm::ecran();
	if (!s->are_info)
		return GST_FLOW_NOT_NEGOTIATED;
	const GstVideoInfo &info = s->info;
	gint64 pas = GST_VIDEO_INFO_FPS_N(&info) > 0 ? G_USEC_PER_SEC * (gint64)GST_VIDEO_INFO_FPS_D(&info) / GST_VIDEO_INFO_FPS_N(&info) : 0;
	GstVideoInterlaceMode mod = GST_VIDEO_INFO_INTERLACE_MODE(&info);
	bool campuri = mod == GST_VIDEO_INTERLACE_MODE_INTERLEAVED ||
		(mod == GST_VIDEO_INTERLACE_MODE_MIXED && GST_BUFFER_FLAG_IS_SET(buf, GST_VIDEO_BUFFER_FLAG_INTERLACED));
	s_intretesut = campuri;
	/* its proportions; where it goes on the screen is known by eHdsDrm (the whole of it, or the small window of a list) */
	const uint64_t lat = (uint64_t)GST_VIDEO_INFO_WIDTH(&info) * GST_VIDEO_INFO_PAR_N(&info), ina = (uint64_t)GST_VIDEO_INFO_HEIGHT(&info) * GST_VIDEO_INFO_PAR_D(&info);
	eHdsDrm::Dreptunghi sursa = { 0, 0, GST_VIDEO_INFO_WIDTH(&info) & ~1, GST_VIDEO_INFO_HEIGHT(&info) & ~1 };

	CadruPastrat *c = cadrulMemoriei(buf, info, mod != GST_VIDEO_INTERLACE_MODE_PROGRESSIVE);
	if (c) {
		bool bun;
		if (campuri && c->fb[1] && c->fb[2]) {
			sursa.h /= 2;
			int intai = GST_BUFFER_FLAG_IS_SET(buf, GST_VIDEO_BUFFER_FLAG_TFF) ? 1 : 2;
			bun = e.arata(c->fb[intai], sursa, lat, ina);
			/* the second field half a picture later; on a 50 Hz screen the next blanking is exactly that */
			if (pas && e.hz() != 50 && !GST_BUFFER_FLAG_IS_SET(buf, GST_VIDEO_BUFFER_FLAG_ONEFIELD))
				g_usleep(MAX((gint64)0, pas / 2 - 16000));
			if (bun && !GST_BUFFER_FLAG_IS_SET(buf, GST_VIDEO_BUFFER_FLAG_ONEFIELD))
				e.arata(c->fb[3 - intai], sursa, lat, ina);
		} else
			bun = e.arata(c->fb[0], sursa, lat, ina);
		if (!bun)
			return GST_FLOW_OK;
	} else {
		/* a picture made by the processor (or in a memory the screen cannot read): written once into a memory of the screen */
		eHdsDrm::Tampon &t = s->tampon[s->urmatorul];
		if (t.w != (uint32_t)GST_VIDEO_INFO_WIDTH(&info) || t.h != (uint32_t)GST_VIDEO_INFO_HEIGHT(&info)) {
			e.stergeTampon(t);
			if (!e.faTampon(t, GST_VIDEO_INFO_WIDTH(&info), GST_VIDEO_INFO_HEIGHT(&info), true))
				return GST_FLOW_OK;
		}
		GstVideoFrame f;
		if (!gst_video_frame_map(&f, &info, buf, GST_MAP_READ))
			return GST_FLOW_OK;
		uint8_t *d = t.mem;
		for (int p = 0; p < 2; ++p) {
			const uint8_t *src = (const uint8_t *)GST_VIDEO_FRAME_PLANE_DATA(&f, p);
			int ps = GST_VIDEO_FRAME_PLANE_STRIDE(&f, p), rand = GST_VIDEO_INFO_WIDTH(&info), linii = GST_VIDEO_INFO_HEIGHT(&info) / (p ? 2 : 1);
			for (int y = 0; y < linii; ++y, d += t.pas)
				memcpy(d, src + (size_t)y * ps, rand);
		}
		gst_video_frame_unmap(&f);
		s_copiate = ++s->copiate;
		if (!e.arata(t.fb, sursa, lat, ina))
			return GST_FLOW_OK;
		s->urmatorul = (s->urmatorul + 1) % 3;
	}
	/* the screen has taken the new picture: the old one goes back to the decoder */
	gst_buffer_replace(&s->pe_ecran, c ? buf : nullptr);
	noteazaPas(s, pas);
	return GST_FLOW_OK;
}

static gboolean seteazaCaps(GstBaseSink *bs, GstCaps *caps)
{
	HdsDrmSink *s = (HdsDrmSink *)bs;
	if (!gst_video_info_from_caps(&s->info, caps))
		return FALSE;
	s->are_info = TRUE;
	GST_VIDEO_SINK_WIDTH(s) = GST_VIDEO_INFO_WIDTH(&s->info);
	GST_VIDEO_SINK_HEIGHT(s) = GST_VIDEO_INFO_HEIGHT(&s->info);
	s_w = GST_VIDEO_INFO_WIDTH(&s->info);
	s_h = GST_VIDEO_INFO_HEIGHT(&s->info);
	s_fn = GST_VIDEO_INFO_FPS_N(&s->info);
	s_fd = GST_VIDEO_INFO_FPS_D(&s->info);
	eHdsDrm::ecran().potriveste(s_fn, s_fd);
	/* the information bar reads the picture from these, the messages of dvbvideosink (lib/service/servicemp3.cpp) */
	bool lat = (guint64)s_w * GST_VIDEO_INFO_PAR_N(&s->info) * 9 >= (guint64)s_h * GST_VIDEO_INFO_PAR_D(&s->info) * 14;
	s_lat = lat;
	const GstStructure *st = gst_caps_get_structure(caps, 0);
	const char *mod = gst_structure_get_string(st, "interlace-mode");
	int progresiv = !mod || !strcmp(mod, "progressive"), cadre = s_fd > 0 ? (int)((gint64)s_fn * 1000 / s_fd) : 0;
	GstObject *o = GST_OBJECT(bs);
	gst_element_post_message(GST_ELEMENT(bs), gst_message_new_element(o, gst_structure_new("eventProgressiveAvail", "progressive", G_TYPE_INT, progresiv, nullptr)));
	if (cadre > 0)
		gst_element_post_message(GST_ELEMENT(bs), gst_message_new_element(o, gst_structure_new("eventFrameRateAvail", "frame_rate", G_TYPE_INT, cadre, nullptr)));
	gst_element_post_message(GST_ELEMENT(bs), gst_message_new_element(o, gst_structure_new("eventSizeChanged", "aspect_ratio", G_TYPE_INT, lat ? 3 : 2,
		"width", G_TYPE_INT, s_w.load(), "height", G_TYPE_INT, s_h.load(), nullptr)));
	return TRUE;
}

/* "give me the pictures with your own stride and offsets": without this answer the decoder copies every picture with the processor */
static gboolean propuneMemorie(GstBaseSink *, GstQuery *q)
{
	gst_query_add_allocation_meta(q, GST_VIDEO_META_API_TYPE, nullptr);
	return TRUE;
}

static gboolean porneste(GstBaseSink *bs)
{
	HdsDrmSink *s = (HdsDrmSink *)bs;
	s->ultima = s->lunga = 0;
	s->nr = s->copiate = s->tarzii = 0;
	s_aratate = s_copiate = s_tarzii = s_pierdute = s_lunga = 0;
	return eHdsDrm::ecran().activ();
}

static gboolean opreste(GstBaseSink *bs)
{
	HdsDrmSink *s = (HdsDrmSink *)bs;
	GstStructure *st = nullptr;
	g_object_get(bs, "stats", &st, nullptr);
	guint64 pierdute = 0;
	if (st) {
		gst_structure_get_uint64(st, "dropped", &pierdute);
		gst_structure_free(st);
	}
	s_pierdute = (unsigned)pierdute;
	eWarning("[hdsdrmsink] %dx%d%s %d/%d at %d Hz: %u shown, %u copied, %u late, %u dropped, longest step %d ms", s_w.load(), s_h.load(),
		s_intretesut ? " interlaced" : "", s_fn.load(), s_fd.load(), eHdsDrm::ecran().hz(), s->nr, s->copiate, s->tarzii, (unsigned)pierdute, (int)(s->lunga / 1000));
	eHdsDrm::ecran().faraImagine();
	gst_buffer_replace(&s->pe_ecran, nullptr);
	for (int i = 0; i < 3; ++i)
		eHdsDrm::ecran().stergeTampon(s->tampon[i]);
	s->are_info = FALSE;
	s_w = s_h = 0;
	return TRUE;
}

static void hds_drm_sink_class_init(HdsDrmSinkClass *k)
{
	GstElementClass *ek = GST_ELEMENT_CLASS(k);
	GstBaseSinkClass *bk = GST_BASE_SINK_CLASS(k);
	gst_element_class_add_static_pad_template(ek, &s_pad);
	gst_element_class_set_static_metadata(ek, "HD Satelit DRM video sink", "Sink/Video", "Pictures on a hardware layer, under the menu", "moneasoftware.com");
	bk->set_caps = seteazaCaps;
	bk->propose_allocation = propuneMemorie;
	bk->start = porneste;
	bk->stop = opreste;
	GST_VIDEO_SINK_CLASS(k)->show_frame = arataCadrul;
}

static void hds_drm_sink_init(HdsDrmSink *s)
{
	/* a late picture is shown, not thrown away: when the processor has to decode it is always late, and the base class would leave one picture
	   standing; the decoder is told it is late and leaves out what it can */
	gst_base_sink_set_max_lateness(GST_BASE_SINK(s), -1);
	s->are_info = FALSE;
	s->pe_ecran = nullptr;
	s->urmatorul = 0;
	for (int i = 0; i < 3; ++i)
		s->tampon[i] = eHdsDrm::Tampon();
}

GstElement *hdsDrmSinkNou()
{
	if (!eHdsDrm::ecran().activ())
		return nullptr;
	return GST_ELEMENT(g_object_new(hds_drm_sink_get_type(), nullptr));
}

/* decodebin and playbin start the decoder before they link it to the sink; it asks once "may my pictures keep their own stride?", finds
   nobody and copies every picture for ever. Everything after it here can read such pictures, so the answer is given on its own pad. */
static GstPadProbeReturn raspundeAlocarii(GstPad *, GstPadProbeInfo *i, gpointer)
{
	GstQuery *q = GST_PAD_PROBE_INFO_QUERY(i);
	if (GST_QUERY_TYPE(q) != GST_QUERY_ALLOCATION)
		return GST_PAD_PROBE_OK;
	if (!gst_query_find_allocation_meta(q, GST_VIDEO_META_API_TYPE, nullptr))
		gst_query_add_allocation_meta(q, GST_VIDEO_META_API_TYPE, nullptr);
	return GST_PAD_PROBE_HANDLED;
}

static bool alCipului(GstElement *e)
{
	GstElementFactory *f = e ? gst_element_get_factory(e) : nullptr;
	return f && g_str_has_prefix(GST_OBJECT_NAME(f), "v4l2sl");
}

static int alegeDecodor(GstElement *, GstPad *, GstCaps *, GstElementFactory *f, gpointer);

static void elementAdaugat(GstBin *, GstBin *, GstElement *e, gpointer)
{
	GstElementFactory *f = gst_element_get_factory(e);
	if (f && !strcmp(GST_OBJECT_NAME(f), "decodebin"))
		g_signal_connect(e, "autoplug-select", G_CALLBACK(alegeDecodor), nullptr);
	if (!alCipului(e))
		return;
	eWarning("[hdsdrmsink] decoder of the chip: %s", GST_OBJECT_NAME(f));
	GstPad *p = gst_element_get_static_pad(e, "src");
	if (p) {
		gst_pad_add_probe(p, (GstPadProbeType)(GST_PAD_PROBE_TYPE_QUERY_DOWNSTREAM | GST_PAD_PROBE_TYPE_PUSH), raspundeAlocarii, nullptr, nullptr);
		gst_object_unref(p);
	}
}

static std::atomic<gint64> s_fara_cip_pana { 0 };

static bool faraCip()
{
	return g_get_monotonic_time() < s_fara_cip_pana;
}

void hdsDrmEroareCip()
{
	static std::mutex lacat;
	static gint64 vechi[2] = { 0, 0 }; /* the two errors before this one */
	std::lock_guard<std::mutex> l(lacat);
	gint64 acum = g_get_monotonic_time();
	if (vechi[0] && acum - vechi[0] < 60 * G_USEC_PER_SEC) {
		s_fara_cip_pana = acum + 300 * G_USEC_PER_SEC;
		vechi[0] = vechi[1] = 0;
		eWarning("[hdsdrmsink] three errors of the decoder of the chip in a minute: the processor decodes for five minutes");
		return;
	}
	vechi[0] = vechi[1];
	vechi[1] = acum;
	eWarning("[hdsdrmsink] error of the decoder of the chip: started again");
}

/* "autoplug-select" of decodebin: 0 = try it, 2 = skip it (GstAutoplugSelectResult, not in a public header) */
static int alegeDecodor(GstElement *, GstPad *, GstCaps *, GstElementFactory *f, gpointer)
{
	return faraCip() && g_str_has_prefix(GST_OBJECT_NAME(f), "v4l2sl") ? 2 : 0;
}

void hdsDrmPregateste(GstElement *bin)
{
	if (!bin || !GST_IS_BIN(bin) || !eHdsDrm::ecran().activ())
		return;
	static bool spus = false;
	if (!spus) {
		spus = true;
		GstPluginFeature *f = gst_registry_lookup_feature(gst_registry_get(), "v4l2slh264dec");
		if (f)
			gst_object_unref(f);
		else
			eWarning("[hdsdrmsink] no H.264 decoder of the chip in GStreamer (v4l2codecs): the processor decodes, HD will not be fluent");
	}
	g_signal_connect(bin, "deep-element-added", G_CALLBACK(elementAdaugat), nullptr);
}

bool hdsDrmDinCip(GstObject *sursa)
{
	return sursa && GST_IS_ELEMENT(sursa) && alCipului(GST_ELEMENT(sursa));
}

/* what the four processor cores of these boxes decode in time, with the drawing left to the chip: 1080p25 of H.264 takes them all and is
   still late (measured on HK1 RBOX R1: 68 s for 60 s), 720x576 at 50 pictures a second is well under half of it */
static const gint64 PUNCTE_PE_SECUNDA_MAX = 1280LL * 720 * 30;

/* what the chip decodes comes to the processor only when the chip is left out: then it is played as well as it goes, not refused */
static bool alCipuluiDeObicei(const GstStructure *s)
{
	int v = 0;
	return gst_structure_has_name(s, "video/x-h264") || gst_structure_has_name(s, "video/x-vp8") || gst_structure_has_name(s, "video/x-vp9") ||
		(gst_structure_has_name(s, "video/mpeg") && gst_structure_get_int(s, "mpegversion", &v) && v == 2);
}

/* playbin keeps its video sink apart until the first picture, so an error posted by the sink itself would reach nobody. No reference to the
   playbin: this belongs to its own signal and to the pads inside it, and would keep it alive for ever */
struct Refuz { GstElement *playbin, *sink; };

static void stergeRefuz(gpointer r)
{
	Refuz *x = (Refuz *)r;
	gst_object_unref(x->sink);
	delete x;
}

static void stergeRefuzulSemnalului(gpointer r, GClosure *)
{
	stergeRefuz(r);
}

static Refuz *refuzNou(GstElement *playbin, GstElement *sink)
{
	return new Refuz { playbin, GST_ELEMENT(gst_object_ref(sink)) };
}

/* the pictures of a refused track stop the stream, as after an error of the decoder */
static GstPadProbeReturn oprescCadrele(GstPad *, GstPadProbeInfo *i, gpointer)
{
	gst_buffer_unref(GST_PAD_PROBE_INFO_BUFFER(i));
	GST_PAD_PROBE_INFO_DATA(i) = nullptr;
	GST_PAD_PROBE_INFO_FLOW_RETURN(i) = GST_FLOW_ERROR;
	return GST_PAD_PROBE_HANDLED;
}

static GstPadProbeReturn vedeMarimea(GstPad *p, GstPadProbeInfo *i, gpointer refuz)
{
	GstEvent *ev = GST_PAD_PROBE_INFO_EVENT(i);
	if (GST_EVENT_TYPE(ev) != GST_EVENT_CAPS)
		return GST_PAD_PROBE_OK;
	GstCaps *caps = nullptr;
	gst_event_parse_caps(ev, &caps);
	GstStructure *s = caps && gst_caps_get_size(caps) ? gst_caps_get_structure(caps, 0) : nullptr;
	int w = 0, h = 0, n = 25, d = 1;
	if (!s || alCipuluiDeObicei(s) || !gst_structure_get_int(s, "width", &w) || !gst_structure_get_int(s, "height", &h))
		return GST_PAD_PROBE_OK;
	if (!gst_structure_get_fraction(s, "framerate", &n, &d) || n <= 0 || d <= 0) {
		n = 25;
		d = 1;
	}
	if ((gint64)w * h * n / d <= PUNCTE_PE_SECUNDA_MAX)
		return GST_PAD_PROBE_OK;
	Refuz *r = (Refuz *)refuz;
	eWarning("[hdsdrmsink] %s %dx%d %d/%d: the chip does not decode this format and the processor is too slow for it", gst_structure_get_name(s), w, h, n, d);
	GstCaps *scurt = gst_caps_new_simple(gst_structure_get_name(s), "width", G_TYPE_INT, w, "height", G_TYPE_INT, h, nullptr);
	gst_element_post_message(r->playbin, gst_missing_decoder_message_new(r->playbin, scurt));
	gst_caps_unref(scurt);
	GError *e = g_error_new_literal(GST_STREAM_ERROR, GST_STREAM_ERROR_CODEC_NOT_FOUND, "no decoder of the chip for this format");
	gst_element_post_message(r->playbin, gst_message_new_error(GST_OBJECT(r->sink), e, nullptr));
	g_error_free(e);
	gst_pad_add_probe(p, GST_PAD_PROBE_TYPE_BUFFER, oprescCadrele, nullptr, nullptr);
	return GST_PAD_PROBE_REMOVE;
}

static void decodorAlProcesorului(GstBin *, GstBin *, GstElement *e, gpointer refuz)
{
	GstElementFactory *f = gst_element_get_factory(e);
	if (!f || alCipului(e) || !gst_element_factory_list_is_type(f, GST_ELEMENT_FACTORY_TYPE_DECODER | GST_ELEMENT_FACTORY_TYPE_MEDIA_VIDEO))
		return;
	GstPad *p = gst_element_get_static_pad(e, "sink");
	if (p) {
		Refuz *r = (Refuz *)refuz;
		gst_pad_add_probe(p, GST_PAD_PROBE_TYPE_EVENT_DOWNSTREAM, vedeMarimea, refuzNou(r->playbin, r->sink), stergeRefuz);
		gst_object_unref(p);
	}
}

void hdsDrmRefuzaPreaMare(GstElement *playbin, GstElement *sink)
{
	if (playbin && sink && GST_IS_BIN(playbin) && eHdsDrm::ecran().activ())
		g_signal_connect_data(playbin, "deep-element-added", G_CALLBACK(decodorAlProcesorului), refuzNou(playbin, sink), stergeRefuzulSemnalului,
			(GConnectFlags)0);
}

void hdsPcFaraIesiriDvb()
{
	static bool facut = false;
	if (facut)
		return;
	facut = true;
	const char *nume[] = { "dvbvideosink", "dvbaudiosink" };
	for (const char *n : nume) {
		GstPluginFeature *f = gst_registry_lookup_feature(gst_registry_get(), n);
		if (f) {
			gst_plugin_feature_set_rank(f, GST_RANK_NONE);
			gst_object_unref(f);
		}
	}
}
