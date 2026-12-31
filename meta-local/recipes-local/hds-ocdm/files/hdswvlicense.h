/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef HDS_WV_LICENSE_H
#define HDS_WV_LICENSE_H
#include <gst/gst.h>
#include "open_cdm.h"

/* A local application supplies only a short-lived loopback endpoint. Account
 * headers and service-specific envelopes stay in that application. */
GObject* hds_license_owner(GstContext* context, OpenCDMSystem** system);
bool hds_license_init(GObject* owner, const char* system, GstBuffer* data);
void hds_license_cancel(GObject* owner);
#endif
