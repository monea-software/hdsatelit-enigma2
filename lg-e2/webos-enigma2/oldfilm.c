/* libgsthdsoldfilm.so: the films for which the television has no decoder at all.
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 * DivX 3 (msmpeg4 v1-v3), WMV 7 and 8 with their WMA sound, the first Flash video: decoded here and made again MPEG-2, which the decoder of the television takes (bridge.c). Measured on a
 * 55UR78003LK, 720x304, one core: 120-130 pictures a second for the 25 that are needed. Nothing that the television can decode by itself comes here: seek.c takes only these kinds
 * away from the sink of Enigma2, so GStreamer looks for a decoder and finds this one. */
#include <gst/gst.h>

typedef struct { const char *name, *caps, *decoder; } Kind;
static const Kind kinds[] = {
	{"hdsoldmsmpeg4v3", "video/x-msmpeg, msmpegversion=(int)43; video/x-divx, divxversion=(int)3", "avdec_msmpeg4"},
	{"hdsoldmsmpeg4v2", "video/x-msmpeg, msmpegversion=(int)42", "avdec_msmpeg4v2"},
	{"hdsoldmsmpeg4v1", "video/x-msmpeg, msmpegversion=(int)41", "avdec_msmpeg4v1"},
	{"hdsoldwmv1", "video/x-wmv, wmvversion=(int)1", "avdec_wmv1"},
	{"hdsoldwmv2", "video/x-wmv, wmvversion=(int)2", "avdec_wmv2"},
	{"hdsoldflv", "video/x-flash-video, flvversion=(int)1", "avdec_flv"},
	{"hdsoldwma1", "audio/x-wma, wmaversion=(int)1", "avdec_wmav1"},
	{"hdsoldwma2", "audio/x-wma, wmaversion=(int)2", "avdec_wmav2"},
	{"hdsoldwma3", "audio/x-wma, wmaversion=(int)3", "avdec_wmapro"},
};
/* MPEG-2 and not MPEG-4: the television takes it in a transport stream, always with a picture. MPEG-4 of a small size, as Matroska without a length, came without a picture about
 * one time in three (28.12.2026, 70 starts counted). MPEG-2 knows only these rates. */
#define PICTURE "video/mpeg, mpegversion=(int)2, systemstream=(boolean)false"
#define RATES "video/x-raw, framerate=(fraction){ 25/1, 24000/1001, 24/1, 30000/1001, 30/1, 50/1, 60000/1001, 60/1 }"
/* the decoders of WMA give floating samples, which the sound sink of Enigma2 does not take */
#define SOUND "audio/x-raw, format=(string)S16LE, layout=(string)interleaved, rate=(int){ 48000, 44100, 32000 }, channels=(int)[ 1, 2 ]"

/* The encoder moves its clock 1000 hours ahead, so that no time is ever below zero, and moves the segment with it. The sink of Enigma2 writes the time of a packet as it
 * is, and the sound has its own: here the pictures get back the times with which they came. */
typedef struct { guint64 came, ahead; } Clock;
static GstPadProbeReturn arrives(GstPad *pad, GstPadProbeInfo *info, gpointer data)
{
	GstEvent *e = GST_PAD_PROBE_INFO_EVENT(info); const GstSegment *s;
	if (GST_EVENT_TYPE(e) == GST_EVENT_SEGMENT) { gst_event_parse_segment(e, &s); ((Clock *)data)->came = s->start; }
	return GST_PAD_PROBE_OK;
}
static GstPadProbeReturn leaves(GstPad *pad, GstPadProbeInfo *info, gpointer data)
{
	Clock *c = data;
	if (info->type & GST_PAD_PROBE_TYPE_BUFFER) {
		GstBuffer *b = gst_buffer_make_writable(GST_PAD_PROBE_INFO_BUFFER(info));
		if (GST_BUFFER_PTS_IS_VALID(b) && GST_BUFFER_PTS(b) >= c->ahead) GST_BUFFER_PTS(b) -= c->ahead;
		if (GST_BUFFER_DTS_IS_VALID(b)) { if (GST_BUFFER_DTS(b) >= c->ahead) GST_BUFFER_DTS(b) -= c->ahead; else GST_BUFFER_DTS(b) = GST_CLOCK_TIME_NONE; }
		GST_PAD_PROBE_INFO_DATA(info) = b;
	} else if (GST_EVENT_TYPE(GST_PAD_PROBE_INFO_EVENT(info)) == GST_EVENT_SEGMENT) {
		GstEvent *e = GST_PAD_PROBE_INFO_EVENT(info), *n; GstSegment s;
		gst_event_copy_segment(e, &s); c->ahead = s.start > c->came ? s.start - c->came : 0;
		s.start -= c->ahead; if (GST_CLOCK_TIME_IS_VALID(s.stop)) s.stop -= c->ahead;
		if (s.position >= c->ahead) s.position -= c->ahead;
		n = gst_event_new_segment(&s); gst_event_set_seqnum(n, gst_event_get_seqnum(e)); gst_event_unref(e); GST_PAD_PROBE_INFO_DATA(info) = n;
	}
	return GST_PAD_PROBE_OK;
}
static void ghost(GstBin *bin, gpointer g_class, GstElement *e, const char *name)
{
	GstPad *p = gst_element_get_static_pad(e, name);
	gst_element_add_pad(GST_ELEMENT(bin), gst_ghost_pad_new_from_template(name, p, gst_element_class_get_pad_template(g_class, name))); gst_object_unref(p);
}
static void sound(GstBin *bin, gpointer g_class, const Kind *k)
{
	GstElement *e[4] = {gst_element_factory_make(k->decoder, NULL), gst_element_factory_make("audioconvert", NULL), gst_element_factory_make("audioresample", NULL), gst_element_factory_make("capsfilter", NULL)};
	GstCaps *c = gst_caps_from_string(SOUND);
	for (int i = 0; i < 4; i++) if (!e[i]) { while (i--) gst_object_unref(e[i]); gst_caps_unref(c); return; }
	g_object_set(e[3], "caps", c, NULL); gst_caps_unref(c);
	gst_bin_add_many(bin, e[0], e[1], e[2], e[3], NULL);
	if (gst_element_link_many(e[0], e[1], e[2], e[3], NULL)) { ghost(bin, g_class, e[0], "sink"); ghost(bin, g_class, e[3], "src"); }
}
static void begin(GTypeInstance *instance, gpointer g_class)
{
	GstBin *bin = GST_BIN(instance); const Kind *k = g_type_get_qdata(G_TYPE_FROM_CLASS(g_class), g_quark_from_static_string("hds-kind"));
	if (k->caps[0] == 'a') { sound(bin, g_class, k); return; }
	GstElement *d = gst_element_factory_make(k->decoder, NULL), *r = gst_element_factory_make("videorate", NULL), *f = gst_element_factory_make("capsfilter", NULL),
		*e = gst_element_factory_make("avenc_mpeg2video", NULL); GstPad *p; GstCaps *rates = gst_caps_from_string(RATES);
	if (!d || !r || !f || !e) { if (d) gst_object_unref(d); if (r) gst_object_unref(r); if (f) gst_object_unref(f); if (e) gst_object_unref(e); gst_caps_unref(rates); return; }
	g_object_set(f, "caps", rates, NULL); gst_caps_unref(rates);
	g_object_set(e, "bitrate", 6000000, NULL);
	if (g_object_class_find_property(G_OBJECT_GET_CLASS(e), "gop-size")) g_object_set(e, "gop-size", 12, NULL);
	gst_bin_add_many(bin, d, r, f, e, NULL);
	if (!gst_element_link_many(d, r, f, e, NULL)) return;
	Clock *c = g_new0(Clock, 1); g_object_set_data_full(G_OBJECT(bin), "hds-clock", c, g_free);
	p = gst_element_get_static_pad(e, "sink"); gst_pad_add_probe(p, GST_PAD_PROBE_TYPE_EVENT_DOWNSTREAM, arrives, c, NULL); gst_object_unref(p);
	p = gst_element_get_static_pad(e, "src"); gst_pad_add_probe(p, GST_PAD_PROBE_TYPE_EVENT_DOWNSTREAM | GST_PAD_PROBE_TYPE_BUFFER, leaves, c, NULL); gst_object_unref(p);
	ghost(bin, g_class, d, "sink"); ghost(bin, g_class, e, "src");
}
static void describe(gpointer g_class, gpointer data)
{
	const Kind *k = data; GstElementClass *c = GST_ELEMENT_CLASS(g_class); GstCaps *in = gst_caps_from_string(k->caps), *out = gst_caps_from_string(k->caps[0] == 'a' ? SOUND : PICTURE);
	g_type_set_qdata(G_TYPE_FROM_CLASS(g_class), g_quark_from_static_string("hds-kind"), data);
	gst_element_class_add_pad_template(c, gst_pad_template_new("sink", GST_PAD_SINK, GST_PAD_ALWAYS, in));
	gst_element_class_add_pad_template(c, gst_pad_template_new("src", GST_PAD_SRC, GST_PAD_ALWAYS, out));
	gst_element_class_set_static_metadata(c, "HD Satelit old films", k->caps[0] == 'a' ? "Codec/Decoder/Audio" : "Codec/Decoder/Video", "Old kinds of film for a television that has no decoder for them", "HD Satelit <contact@hdsatelit.com>");
	gst_caps_unref(in); gst_caps_unref(out);
}
static gboolean plugin_init(GstPlugin *plugin)
{
	for (guint i = 0; i < G_N_ELEMENTS(kinds); i++) {
		GTypeInfo info = {.class_size = sizeof(GstBinClass), .class_init = describe, .class_data = &kinds[i], .instance_size = sizeof(GstBin), .instance_init = begin};
		if (!gst_element_register(plugin, kinds[i].name, GST_RANK_PRIMARY + 200, g_type_register_static(GST_TYPE_BIN, kinds[i].name, &info, 0))) return FALSE;
	}
	return TRUE;
}
#define PACKAGE "hdsatelit"
GST_PLUGIN_DEFINE(GST_VERSION_MAJOR, GST_VERSION_MINOR, hdsoldfilm, "Old films for the decoder of a television", plugin_init, "1.0", "GPL", "HD Satelit", "https://hdsatelit.com")
