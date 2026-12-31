# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# OE-Alliance BSP, revizii publice fixate pentru reproducere. Sursele raman nemodificate, in afara peticului de mai jos.
SRCREV_gtx:gtcombo = "01f89416f2afbd4c24512816d1f4a450c028c1f4"
SRCREV_gtx:gtxcombo = "01f89416f2afbd4c24512816d1f4a450c028c1f4"
# VAL2712A (29.12.2026): the installer of the USB image is packed with LZMA (files/hds-gtx-arhiva.py, hdsatelit-image.bbappend); the reader of the box takes it
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:gtxcombo = " file://0001-accept-an-installer-packed-with-LZMA.patch"
