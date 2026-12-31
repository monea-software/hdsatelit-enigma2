# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Limita de memorie pentru decodarea video prin procesor"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PR = "r1"
SRC_URI = "file://hds-software-video file://hds-software-probe"
S = "${UNPACKDIR}"
inherit allarch
RDEPENDS:${PN} = "ffmpeg busybox"
do_install() {
    install -d ${D}${libexecdir}
    install -m 0755 ${S}/hds-software-video ${D}${libexecdir}/hds-software-video
    install -m 0755 ${S}/hds-software-probe ${D}${libexecdir}/hds-software-probe
}
