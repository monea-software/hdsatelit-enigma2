# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Marirea radacinii pana la capatul stickului la prima pornire (HD Satelit OS)"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "hdspc"
SRC_URI = "file://hdspc-primapornire"
S = "${UNPACKDIR}"
inherit update-rc.d
INITSCRIPT_NAME = "hdspc-primapornire"
# PCP1312A 15.12: dupa udev (S05udev) si mountall: la S02 nu exista /dev/disk/by-label, scriptul iesea fara sa mareasca nimic
INITSCRIPT_PARAMS = "start 07 S ."
RDEPENDS:${PN} = "util-linux-sfdisk util-linux-partx e2fsprogs-resize2fs util-linux gawk"
do_install() {
	install -d ${D}${sysconfdir}/init.d
	install -m 0755 ${UNPACKDIR}/hdspc-primapornire ${D}${sysconfdir}/init.d/hdspc-primapornire
}
PACKAGE_ARCH = "${MACHINE_ARCH}"
