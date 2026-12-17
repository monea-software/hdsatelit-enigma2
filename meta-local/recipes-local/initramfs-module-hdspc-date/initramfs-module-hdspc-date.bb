# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "initramfs-framework: setarile pe partitia HDS-DATE sau din memorie (HD Satelit OS, DVD/.iso)"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "hdspc"
SRC_URI = "file://hdsdate"
S = "${UNPACKDIR}"
RDEPENDS:${PN} = "initramfs-framework-base util-linux-blkid"
do_install() {
	install -d ${D}/init.d
	install -m 0755 ${UNPACKDIR}/hdsdate ${D}/init.d/95-hdsdate
}
FILES:${PN} = "/init.d/95-hdsdate"
PACKAGE_ARCH = "${MACHINE_ARCH}"
