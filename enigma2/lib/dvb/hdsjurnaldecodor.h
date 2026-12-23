/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsjurnaldecodor.h: video and audio decoder log (/home/root/logs/hds-decodor.log, format from
 * lib/base/hdsjurnal.h), called from decoder.cpp.
 *
 * WHAT IS WRITTEN (technical data
 *   only): ERROR the device that does not open, refused DEMUX source (cards with libreader), codec refused by the
 *           driver (VIDEO_SET_STREAMTYPE, AUDIO_SET_BYPASS_MODE), refused PES filter, refused startup (VIDEO_PLAY,
 *           AUDIO_PLAY), with errno; the same type of error at most once every 10 s (skipped ones are
 *   counted). INFO chosen DEMUX source (once per device in the current process), image size, frames per second,
 *           progressive or interlaced image and range (SDR, HDR, HDR10, HLG), only when it changes from the previous
 *           row (zapping between channels also writes nothing).
 * Example: "2026-10-29T08:14:05Z [INFO] [video] video0 image 1920x1080 16:9"
 *
 * Written from scratch for the HD Satelit image.
 */
#ifndef __lib_dvb_hdsjurnaldecodor_h
#define __lib_dvb_hdsjurnaldecodor_h

namespace hdsjdecodor
{

/* device = "video" or "audio"; what = the refused call; codec = codec name, 0 if not applicable */
void eroare(const char *dispozitiv, int dev, const char *ce, int err, const char *codec = 0);
void sursaDemux(const char *dispozitiv, int dev);
/* video decoder events: type 1 size (width, height, aspect 2 = 4:3, 3 = 16:9), 2 frames (in thousandths per second),
   16 progressive (0/1), 17 range (0 SDR, 1 HDR, 2 HDR10, 3 HLG) */
void evenimentVideo(int dev, int tip, int a, int b, int c);
const char *numeVideo(int tip);
const char *numeAudio(int tip);

}

#endif
