/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef HDS_SOFTWARE_VIDEO_H
#define HDS_SOFTWARE_VIDEO_H
#include <gst/gst.h>
#include "hdssoftwarevideomode.h"

/* Only explicitly selected services use this sink. The bounded queue discards
 * old raw frames when encoding is slower than the stream. The ordinary service
 * still gives its original compressed video directly to the board. */
static inline GstElement *hdsSoftwareVideoSink(const char *boardFactory = "dvbvideosink", bool lower = false)
{
    GstElement *bin = gst_bin_new("hds-software-videosink");
    GstElement *input = gst_element_factory_make("capsfilter", "hds-software-limit");
    GstElement *queue = gst_element_factory_make("queue", "hds-software-queue");
    GstElement *scale = gst_element_factory_make("videoscale", nullptr);
    GstElement *convert = gst_element_factory_make("videoconvert", nullptr);
    GstElement *output = gst_element_factory_make("capsfilter", nullptr);
    GstElement *encoder = gst_element_factory_make("avenc_mpeg2video", "hds-software-encoder");
    GstElement *parser = gst_element_factory_make("mpegvideoparse", nullptr);
    GstElement *board = gst_element_factory_make(boardFactory, "hds-software-board");
    GstElement *elements[] = {input, queue, scale, convert, output, encoder, parser, board};
    for (auto element : elements) {
        if (!element) {
            for (auto existing : elements)
                if (existing) gst_object_unref(existing);
            gst_object_unref(bin);
            return nullptr;
        }
    }
    GstCaps *caps = gst_caps_from_string("video/x-raw,width=(int)[1,1920],height=(int)[1,1088]");
    g_object_set(input, "caps", caps, nullptr);
    gst_caps_unref(caps);
    caps = gst_caps_from_string(lower ?
        "video/x-raw,format=(string)I420,width=(int)1024,height=(int)576,pixel-aspect-ratio=(fraction)1/1,colorimetry=(string)bt709" :
        "video/x-raw,format=(string)I420,width=(int)1280,height=(int)720,pixel-aspect-ratio=(fraction)1/1,colorimetry=(string)bt709");
    g_object_set(output, "caps", caps, nullptr);
    gst_caps_unref(caps);
    if (g_object_class_find_property(G_OBJECT_GET_CLASS(convert), "gamma-mode"))
        g_object_set(convert, "gamma-mode", 1, nullptr);
    if (g_object_class_find_property(G_OBJECT_GET_CLASS(convert), "primaries-mode"))
        g_object_set(convert, "primaries-mode", 2, nullptr);
    g_object_set(queue, "leaky", 2, "max-size-buffers", 2u,
        "max-size-bytes", 0u, "max-size-time", static_cast<guint64>(0), nullptr);
    g_object_set(encoder, "bitrate", 3500000, "max-bframes", 0, nullptr);
    for (auto element : elements)
        gst_bin_add(GST_BIN(bin), element);
    if (!gst_element_link_many(input, queue, scale, convert, output, encoder, parser, board, nullptr)) {
        gst_object_unref(bin);
        return nullptr;
    }
    GstPad *pad = gst_element_get_static_pad(input, "sink");
    GstPad *ghost = pad ? gst_ghost_pad_new("sink", pad) : nullptr;
    if (pad) gst_object_unref(pad);
    if (!ghost || !gst_element_add_pad(bin, ghost)) {
        if (ghost) gst_object_unref(ghost);
        gst_object_unref(bin);
        return nullptr;
    }
    return bin;
}
#endif
