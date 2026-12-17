# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCX1112A: stratul CI pe PC: /dev/ciN pentru enigma2 din /dev/dvb/adapterN/caM (modulele CI si CI+ ale placilor: TBS CI, Digital
# Devices Octopus CI, DVBSky CI, TeVii CI, Hauppauge, CAM-uri USB prin dvb_ca_en50221).
SUMMARY = "Legaturi /dev/ciN pentru sloturile CI ale placilor DVB (HD Satelit OS)"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "hdspc"
SRC_URI = "file://hdspc-ci-legaturi file://99-hdspc-ci.rules"
S = "${UNPACKDIR}"
do_install() {
	install -d ${D}${sbindir} ${D}${sysconfdir}/udev/rules.d
	install -m 0755 ${UNPACKDIR}/hdspc-ci-legaturi ${D}${sbindir}/hdspc-ci-legaturi
	install -m 0644 ${UNPACKDIR}/99-hdspc-ci.rules ${D}${sysconfdir}/udev/rules.d/99-hdspc-ci.rules
}
FILES:${PN} = "${sbindir}/hdspc-ci-legaturi ${sysconfdir}/udev/rules.d/99-hdspc-ci.rules"
PACKAGE_ARCH = "${MACHINE_ARCH}"
