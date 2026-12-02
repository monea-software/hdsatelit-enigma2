/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef HDS_SOFTWARE_VIDEO_MODE_H
#define HDS_SOFTWARE_VIDEO_MODE_H

static constexpr unsigned HDS_SOFTWARE_VIDEO = 0x48445356;
static constexpr unsigned HDS_SOFTWARE_VIDEO_LOW = 0x48445357;
static constexpr unsigned HDS_SOFTWARE_VIDEO_EXTERNAL = 0x48445358;
static constexpr unsigned HDS_SOFTWARE_VIDEO_EXTERNAL_LOW = 0x48445359;
static constexpr int HDS_SOFTWARE_VIDEO_HANDLER = 0x4856;

static inline int hdsVideoHandler(int type, unsigned mode)
{
    return (type == 4097 || type == 5001 || type == 5002) && mode >= HDS_SOFTWARE_VIDEO && mode <= HDS_SOFTWARE_VIDEO_EXTERNAL_LOW
        ? HDS_SOFTWARE_VIDEO_HANDLER : type;
}
#endif
