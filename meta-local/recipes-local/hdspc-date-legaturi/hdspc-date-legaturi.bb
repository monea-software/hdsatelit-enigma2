# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Setarile si jurnalele HD Satelit OS pe partitia de date, deci raman la schimbarea slotului A/B (PCX1112B)"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "hdspc"
SRC_URI = "file://hdspc-date-legaturi"
S = "${UNPACKDIR}"
inherit update-rc.d
INITSCRIPT_NAME = "hdspc-date-legaturi"
# dupa montarea partitiilor (mountall S 03), inainte de orice program care citeste setari (S 40+)
INITSCRIPT_PARAMS = "start 04 S ."
do_install() {
	install -d ${D}${sysconfdir}/init.d
	install -m 0755 ${UNPACKDIR}/hdspc-date-legaturi ${D}${sysconfdir}/init.d/hdspc-date-legaturi
}
PACKAGE_ARCH = "${MACHINE_ARCH}"
