/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * MPEG-TS already carries Annex B. With an unconstrained DVB sink,
 * h265parse can pick hvc1, removing the in-band parameter sets and
 * requiring a second conversion at the hardware boundary. Keep the
 * transport format and ask the standard parser for complete pictures.
 */
#include <gst/gst.h>

#define OUTPUT_CAPS "video/x-h265, stream-format=byte-stream, alignment=au, parsed=true"

typedef GstBin GstHdsHevc;
typedef GstBinClass GstHdsHevcClass;
G_DEFINE_TYPE(GstHdsHevc, gst_hds_hevc, GST_TYPE_BIN)

static GstStaticPadTemplate input = GST_STATIC_PAD_TEMPLATE("sink", GST_PAD_SINK,
	GST_PAD_ALWAYS, GST_STATIC_CAPS("video/x-h265, stream-format=byte-stream"));
static GstStaticPadTemplate output = GST_STATIC_PAD_TEMPLATE("src", GST_PAD_SRC,
	GST_PAD_ALWAYS, GST_STATIC_CAPS(OUTPUT_CAPS));

static void gst_hds_hevc_class_init(GstHdsHevcClass *klass)
{
	GstElementClass *element = GST_ELEMENT_CLASS(klass);
	gst_element_class_set_static_metadata(element, "HD Satelit Annex B HEVC parser",
		"Codec/Parser/Video", "Keep HEVC access units in Annex B for DVB", "HD Satelit");
	gst_element_class_add_static_pad_template(element, &input);
	gst_element_class_add_static_pad_template(element, &output);
}

static void expose_pad(GstBin *bin, GstElement *child, const char *name)
{
	GstPad *pad = gst_element_get_static_pad(child, name);
	GstPadTemplate *templ = gst_element_class_get_pad_template(GST_ELEMENT_GET_CLASS(bin), name);
	GstPad *ghost = gst_ghost_pad_new_from_template(name, pad, templ);
	gst_object_unref(pad);
	if (!gst_element_add_pad(GST_ELEMENT(bin), ghost))
		gst_object_unref(ghost);
}

static void gst_hds_hevc_init(GstHdsHevc *bin)
{
	GstElement *parser = gst_element_factory_make("h265parse", NULL);
	GstElement *filter = gst_element_factory_make("capsfilter", NULL);
	if (!parser || !filter)
	{
		if (parser) gst_object_unref(parser);
		if (filter) gst_object_unref(filter);
		return;
	}

	GstCaps *caps = gst_caps_from_string(OUTPUT_CAPS);
	g_object_set(filter, "caps", caps, NULL);
	gst_caps_unref(caps);
	g_object_set(parser, "config-interval", -1, NULL);
	gst_bin_add_many(bin, parser, filter, NULL);
	if (!gst_element_link(parser, filter))
		return;
	expose_pad(bin, parser, "sink");
	expose_pad(bin, filter, "src");
}

static gboolean register_hevc(GstPlugin *plugin)
{
	return gst_element_register(plugin, "hdshevc", GST_RANK_SECONDARY + 1, gst_hds_hevc_get_type());
}

#ifndef PACKAGE
#define PACKAGE "enigma2"
#endif
GST_PLUGIN_DEFINE(GST_VERSION_MAJOR, GST_VERSION_MINOR, hdshevc, "HD Satelit HEVC for DVB",
	register_hevc, "1.0", "GPL", "HD Satelit", "https://hdsatelit.com")
