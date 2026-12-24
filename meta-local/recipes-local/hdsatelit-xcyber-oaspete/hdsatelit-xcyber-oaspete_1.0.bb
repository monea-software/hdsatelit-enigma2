# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "HD Satelit on the XCONN X-CYBER as a guest in the XC boot chain"
DESCRIPTION = "The module list with the names of the XC images (slot 1 gives the modules of the shared kernel) and the \
xc-hdmimode name the XC slot ramfs calls before the system starts (XCB1712A, 17.12.2026)."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "^xcyber$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
SRC_URI = "file://hds-xcyber-xc.conf"
S = "${UNPACKDIR}"
RDEPENDS:${PN} = "gtx-hdmimode"
do_install() {
    install -Dm0644 ${S}/hds-xcyber-xc.conf ${D}${sysconfdir}/modules-load.d/hds-xcyber-xc.conf
    # the XC slot ramfs calls /usr/sbin/xc-hdmimode --start in the new root; here the program is gtx-hdmimode
    install -d ${D}${sbindir}
    ln -sf gtx-hdmimode ${D}${sbindir}/xc-hdmimode
}
FILES:${PN} = "${sysconfdir}/modules-load.d/hds-xcyber-xc.conf ${sbindir}/xc-hdmimode"
