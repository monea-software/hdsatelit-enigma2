# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Uclan Ustym 4K S2 OTT X (hisi3798mv300 family with libreader, MDD1912B 19.12.2026): as for Ustym 4K PRO
# (uclan-libreader-hisi3798mv200.bbappend) and Octagon SX88V2 (octagon-libreader-hisi3798mv300.bbappend), the vendor rcS
# S05 script starts libreader in the foreground and boot stops there on a board whose authorisation check fails. Our
# script (files/) does the same steps with libreader in the background, waited for at most 60 seconds. The vendor
# script for mv300 is IDENTICAL to the mv200 one and to the Octagon one (md5 7db27a86..., measured 19.12.2026), so
# files/uclan-libreader-hisi3798mv300.sh is a copy of our mv200 script.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
# hds2: the model guard before the board program; nothing of the host in a NeoBoot guest (GRD082)
PR:append = ".hds2"
