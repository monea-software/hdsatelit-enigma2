# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# LAN2512A (25.12.2026; start reports 761249, 486541, 3584): the /init of OE-A 6.0 inside these kernels stored STARTUP again at every start, from the
# file whose number stands in the name of the root partition. On a USB stick the names begin at rootfs2 and the places at STARTUP_5, so the image of
# place 11 (rootfs8) got the kernel of place 8 at its next start: no drivers (E304) when that one is of another version. Our /init finds the file by
# its root= and stores nothing when none, or more than one, fits. Source: hds-initramfs/init; the archive in files/ is made from it and from the archive
# of OE-A (everything else in it unchanged) by reface_initramfs.py. One archive for all the kernels with the "native" profile, in place of the one of
# each recipe (they were all the same, md5 d5d83a5003d0fdd83461d63f4f9b32c5).
# Not here: the 4.10.12 (HD51, H7, H17 ...) and 4.1.20 (gb7252, gb72604, Duo 4K Lite) boards have the same routine, but their kernels are only in the
# internal memory and no report shows the fault.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
