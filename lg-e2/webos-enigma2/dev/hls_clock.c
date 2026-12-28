/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hls_clock ADDRESS [buffers]: what the player of the image (playbin, GStreamer of the image) gives to the decoders of a receiver, not
 * decoded: the segment and the time of the first buffers, picture and sound, and the lines of the player's own subtitle track. One row per buffer, written in the thread that brings it:
 * the rows of gst-launch -v come later and some are lost. */
#include <gst/gst.h>
#include <stdio.h>
#include <stdlib.h>

static int most = 6, count[2];
static GstElement *play;
static GstPadProbeReturn see(GstPad *pad, GstPadProbeInfo *info, gpointer which)
{
	const int w = GPOINTER_TO_INT(which);
	if (info->type & GST_PAD_PROBE_TYPE_EVENT_DOWNSTREAM) {
		GstEvent *e = gst_pad_probe_info_get_event(info);
		if (GST_EVENT_TYPE(e) == GST_EVENT_SEGMENT) {
			const GstSegment *s;
			gst_event_parse_segment(e, &s);
			printf("%c segment start %.3f time %.3f position %.3f base %.3f offset %.3f\n", "VA"[w], s->start / 1e9, s->time / 1e9, s->position / 1e9, s->base / 1e9, s->offset / 1e9);
		}
	} else if (count[w]++ < most) {
		GstBuffer *b = gst_pad_probe_info_get_buffer(info);
		const GstClockTime p = GST_BUFFER_PTS(b);
		printf("%c %d bytes %d pts %.6f key %d\n", "VA"[w], count[w], (int)gst_buffer_get_size(b), GST_CLOCK_TIME_IS_VALID(p) ? p / 1e9 : -1.0,
			!GST_BUFFER_FLAG_IS_SET(b, GST_BUFFER_FLAG_DELTA_UNIT));
		fflush(stdout);
		if (count[0] >= most && count[1] >= most) {
			int n = 0, now = 0;
			g_object_get(play, "n-text", &n, "current-text", &now, NULL);
			printf("subtitle tracks of the player: %d, chosen %d\n", n, now);
			exit(0);
		}
	}
	return GST_PAD_PROBE_OK;
}

static GstPadProbeReturn words(GstPad *pad, GstPadProbeInfo *info, gpointer unused)
{
	GstMapInfo m;
	GstBuffer *b = gst_pad_probe_info_get_buffer(info);
	if (gst_buffer_map(b, &m, GST_MAP_READ)) {
		printf("T pts %.3f lasts %.3f %.*s\n", GST_BUFFER_PTS_IS_VALID(b) ? GST_BUFFER_PTS(b) / 1e9 : -1.0, GST_BUFFER_DURATION_IS_VALID(b) ? GST_BUFFER_DURATION(b) / 1e9 : -1.0, (int)MIN(m.size, 60), (char *)m.data);
		fflush(stdout);
		gst_buffer_unmap(b, &m);
	}
	return GST_PAD_PROBE_OK;
}

int main(int argc, char **argv)
{
	static const char *caps[2] = { "video/x-h264;video/x-h265;video/mpeg", "audio/mpeg;audio/x-ac3;audio/x-eac3" }, *name[2] = { "video-sink", "audio-sink" };
	gst_init(&argc, &argv);
	if (argc < 2) return 2;
	if (argc > 2) most = atoi(argv[2]);
	play = gst_element_factory_make("playbin", NULL);
	g_object_set(play, "uri", argv[1], NULL);
	for (int w = 0; w < 2; ++w) {
		char text[200];
		snprintf(text, sizeof(text), "capsfilter caps=\"%s\" ! fakesink name=s sync=false", caps[w]);
		GstElement *bin = gst_parse_bin_from_description(text, TRUE, NULL), *sink = gst_bin_get_by_name(GST_BIN(bin), "s");
		gst_pad_add_probe(gst_element_get_static_pad(sink, "sink"), GST_PAD_PROBE_TYPE_BUFFER | GST_PAD_PROBE_TYPE_EVENT_DOWNSTREAM, see, GINT_TO_POINTER(w), NULL);
		g_object_set(play, name[w], bin, NULL);
	}
	GstElement *text = gst_element_factory_make("fakesink", NULL);
	g_object_set(text, "sync", FALSE, "async", FALSE, NULL);
	gst_pad_add_probe(gst_element_get_static_pad(text, "sink"), GST_PAD_PROBE_TYPE_BUFFER, words, NULL, NULL);
	g_object_set(play, "text-sink", text, NULL);
	gst_util_set_object_arg(G_OBJECT(play), "flags", "video+audio+text+native-video+native-audio");
	gst_element_set_state(play, GST_STATE_PLAYING);
	GstMessage *m = gst_bus_timed_pop_filtered(gst_element_get_bus(play), 40 * GST_SECOND, GST_MESSAGE_ERROR | GST_MESSAGE_EOS);
	if (m && GST_MESSAGE_TYPE(m) == GST_MESSAGE_ERROR) {
		GError *e = NULL;
		gst_message_parse_error(m, &e, NULL);
		printf("error %s\n", e->message);
	}
	return 0;
}
