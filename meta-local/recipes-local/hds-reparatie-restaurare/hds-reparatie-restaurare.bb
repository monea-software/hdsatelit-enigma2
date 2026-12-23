# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "HDSatelit: one-time repair of the settings copy restore after a full 0.8.1 image"
DESCRIPTION = "RSC2012A (20.12.2026): puts the plugins of the copy made before the version change in the image reinstall \
queue and the chosen conditional access module of the copy back, when the restore of a full 0.8.1 image lost them. \
Runs once from postinst, only where the full 0.8.1 image was written; the image installs from its own queue at the next interface start."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "0.1.0"
PR = "r2"

inherit allarch

SRC_URI = "file://hds-reparatie-restaurare.py"
S = "${UNPACKDIR}"
do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${libexecdir}/hdsatelit
    install -m 0755 ${S}/hds-reparatie-restaurare.py ${D}${libexecdir}/hdsatelit/hds-reparatie-restaurare.py
}

# STU2112A (21.12.2026): asked for by enigma2-hdsatelit, so it reaches everybody who updates from the menu. Only there: a full
# 0.8.2 image has the repaired HdsCopieSetari and lets the user choose the restore, so nothing runs (nor waits for the first
# start, as pkg_postinst_ontarget did) when the image is made.
pkg_postinst:${PN}() {
#!/bin/sh
[ -z "$D" ] || exit 0
python3 ${libexecdir}/hdsatelit/hds-reparatie-restaurare.py / || true
}

FILES:${PN} = "${libexecdir}/hdsatelit/hds-reparatie-restaurare.py"
RDEPENDS:${PN} = "enigma2-hdsatelit python3-core"
