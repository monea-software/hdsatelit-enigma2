/* Copyright (C) 2026 HD Satelit. SPDX-License-Identifier: GPL-2.0-only */
#ifndef HDS_KODI_SIZE_H
#define HDS_KODI_SIZE_H
#include <stdlib.h>
#include <stdint.h>
static inline void hds_kodi_render_size(unsigned width, unsigned height,
                                        unsigned *render_width, unsigned *render_height)
{
  *render_width = width; *render_height = height;
  const char *text = getenv("HDS_KODI_GUI_MAX_WIDTH");
  if (!text || !*text) return;
  char *end = NULL;
  unsigned long maximum = strtoul(text, &end, 10);
  if (*end || maximum < 320 || maximum >= width || maximum > 4096) return;
  unsigned w = (unsigned)maximum & ~1U;
  unsigned h = (unsigned)((uint64_t)height * w / width) & ~1U;
  if (h < 180) return;
  *render_width = w; *render_height = h;
}
#endif
