# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# MDE1912B (19.12.2026): evremote2 from Duckbox-Developers/apps (tools/evremote2, GPLv2, same commit as the other duckbox
# programs) for the Fortis HS8200 board (atevio7500). The nuvoton front processor driver gives the remote control keys on
# /dev/rc (147:1); evremote2 reads them and feeds an input device for enigma2, as in the Open Vision atevio7500 image
# (evremote2.sh: "evremote2 10 140", the Fortis repeat delay and period). It finds the board from /proc/stb/info/model
# ("atevio7500" from e2_proc.ko). Built on the PC with the sh4 musl gcc 16.2 of SPK0512A (R/STADIU-MDE1912B.md) with the
# time64 patch below and the flags of duckbox-apps.inc.
SUMMARY = "Remote control of the Fortis front processor (nuvoton): /dev/rc to an input device"
DUCKBOX_UNEALTA = "evremote2"
require duckbox-apps.inc
COMPATIBLE_MACHINE = "^(atevio7500)$"
PR = "r0"
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://evremote2-time64.patch file://evremote2.init"
inherit update-rc.d
INITSCRIPT_NAME = "evremote2"
# after the modules (modutils.sh S06) and the device nodes (spark-placa S07), as S40evremote2 in Open Vision
INITSCRIPT_PARAMS = "start 40 S ."
do_install:append() {
	install -d ${D}${sysconfdir}/init.d
	install -m 0755 ${UNPACKDIR}/evremote2.init ${D}${sysconfdir}/init.d/evremote2
}
FILES:${PN} += "${sysconfdir}/init.d"
