/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef __emvi_h
#define __emvi_h

#include <lib/gdi/gpixmap.h>

/* Writes a 32-bit 1920x1080 gPixmap as an MPEG-2 boot screen (.mvi), the one that
   showiframe displays before the interface starts. "quantiser_scale_code"
   ranges from 1 to 31: smaller means a better picture and a larger file. Defaults to 4, as in
   the recipe gallery and in PLAN.md (P6): it yields smaller files, and on the receiver we do
   not yet know if showiframe has any size limit. Screens made with ffmpeg use 2. Returns 0
   on success and a negative number on failure. */
int saveMVI(const char *filename, gPixmap *pixmap, int quantiser_scale_code = 4);

#endif
