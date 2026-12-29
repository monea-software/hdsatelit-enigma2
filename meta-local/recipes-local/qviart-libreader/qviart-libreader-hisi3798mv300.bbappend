# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Qviart OG 2S 4K (machine og2s4k, family hisi3798mv300 with libreader; OGS1712A 17.12.2026): as on the SF8008
# (octagon-libreader-hisi3798mv200.bbappend), the vendor rcS S05 script starts libreader in the foreground and the boot
# stops there on a board whose authorization check does not pass. Our script (files/) does the same steps, with libreader
# in the background, waited for at most 60 seconds. The vendor script for this family is the same text as the Octagon
# mv300 one (resize2fs p16, mount p3 on /boot, libreader 720P_50), so ours is the same as octagon-libreader-hisi3798mv300.sh.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
# hds2: the model guard before the board program; nothing of the host in a NeoBoot guest (SPX2512A)
PR:append = ".hds3"
