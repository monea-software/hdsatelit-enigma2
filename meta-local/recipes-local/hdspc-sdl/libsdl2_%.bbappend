# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCL2412A 24.12.2026: HD Satelit OS draws through SDL2 on DirectFB; its renderer was freed twice at the end (once by the driver, once by SDL),
# so the interface died with signal 6 at every restart and at every shutdown, with a crash report each time.
FILESEXTRAPATHS:prepend:hdspc := "${THISDIR}/files:"
SRC_URI:append:hdspc = " file://directfb-renderer-freed-once.patch"
PR:append:hdspc = ".dfb1"
