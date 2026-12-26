/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsdrmsink.h (RBX2212A): the GStreamer video sink of the DRM screen (hdsdrm.h). It keeps the time by itself (GstVideoSink), tells the
 * decoder that it can take the pictures as they are in the memory of the chip, and shows an interlaced picture as two fields.
 */
#ifndef __lib_dvb_hdsdrmsink_h
#define __lib_dvb_hdsdrmsink_h

typedef struct _GstElement GstElement;
typedef struct _GstObject GstObject;

/* a new sink, or nullptr when the DRM screen (lib/gdi/hdsdrm.h) is not open: any board but the Rockchip RK3318/RK3328 ones */
GstElement *hdsDrmSinkNou();
/* a new pipeline or playbin, before it starts: its hardware decoders give their pictures without a copy */
void hdsDrmPregateste(GstElement *bin);
/* an error of a decoder of the chip, before the pipeline is started again: one or two go on with the chip, the third in a minute leaves it out
   for five minutes and the processor decodes, as it did before (with a line in the log) */
void hdsDrmEroareCip();
/* a playbin with the DRM sink: a picture too large for the processor in a format the chip does not decode (H.265 ...) stops with the error
   "codec not found" of the video sink, which the player already tells to the user; it does not go on at a few pictures a second */
void hdsDrmRefuzaPreaMare(GstElement *playbin, GstElement *sink);
/* a board without the DVB decoder devices (HAVE_HDS_PCDEC) can still have dvbvideosink and dvbaudiosink in its image; playbin and decodebin would
   choose them by rank and nothing would be seen or heard. Called before a playbin is made. */
void hdsPcFaraIesiriDvb();
/* the error comes from a decoder of the chip */
bool hdsDrmDinCip(GstObject *sursa);

struct HdsDrmCifre
{
	unsigned aratate, copiate, tarzii, pierdute; /* shown, copied by the processor, shown late (over half a picture), never shown */
	unsigned cea_mai_lunga_ms;                   /* the longest time between two pictures */
	int w, h, fps_n, fps_d;
	bool intretesut, lat; /* interlaced; 16:9 */
};
/* the numbers of the running sink (w = 0: none runs), for the information bar and the tests */
HdsDrmCifre hdsDrmCifre();

#endif
