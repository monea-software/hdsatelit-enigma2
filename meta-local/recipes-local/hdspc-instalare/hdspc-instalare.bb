# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCP1312A 15.12 (Eduard 16:18/16:25): „Instaleaza pe disc” pentru HD Satelit OS (tot discul sau langa Windows), unealta hds-instaleaza
SUMMARY = "Instalarea HD Satelit OS pe discul calculatorului"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "hdspc"
SRC_URI = "file://hds-instaleaza"
S = "${UNPACKDIR}"
RDEPENDS:${PN} = "util-linux-sfdisk util-linux-lsblk util-linux-partx util-linux-wipefs util-linux-blkid e2fsprogs-mke2fs e2fsprogs-e2fsck \
    e2fsprogs-resize2fs dosfstools efibootmgr syslinux syslinux-misc ntfsprogs hdspc-slot-ab"
do_install() {
	install -d ${D}${sbindir}
	install -m 0755 ${UNPACKDIR}/hds-instaleaza ${D}${sbindir}/hds-instaleaza
}
PACKAGE_ARCH = "${MACHINE_ARCH}"
