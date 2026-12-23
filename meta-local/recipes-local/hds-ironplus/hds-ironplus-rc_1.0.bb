# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Icone Iron Plus (ICP2012A, 20.12.2026): MACHINEBUILD ironplus on the OE-Alliance machine sf8008 (same SoC
# Hi3798MV200; octagon-hisi.inc puts MACHINEBUILD in MACHINEOVERRIDES). The board needs nothing else from us on the
# driver side: the public sf8008 hi-dvb.ko (sf8008-hiko-20240104) probes the demodulators on I2C by itself and knows
# the AVL62X1 family of the Iron Plus demodulator (AVL6261, read from the factory kernel). Only the remote differs: the
# Icone/Fortis remote (NEC address 0x02F9, table from the box firmware) is added to hisi-ir.ko at boot.
SUMMARY = "Icone Iron Plus remote table for the sf8008 IR driver"
SECTION = "base"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PACKAGE_ARCH = "${MACHINE_ARCH}"
COMPATIBLE_MACHINE = "^(ironplus)$"
PV = "1.0"
# r1: ironplus.keys with LF line ends (STU2112A)
PR = "r1"

SRC_URI = "file://hds-ironplus-rc file://hds-ironplus-keymap.py file://ironplus.keys"
S = "${UNPACKDIR}"

inherit update-rc.d
INITSCRIPT_NAME = "hds-ironplus-rc"
INITSCRIPT_PARAMS = "start 40 S ."

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${sysconfdir}/init.d ${D}/usr/lib/hds-ironplus ${D}/usr/share/hds-ironplus
    install -m 0755 ${UNPACKDIR}/hds-ironplus-rc ${D}${sysconfdir}/init.d/hds-ironplus-rc
    install -m 0755 ${UNPACKDIR}/hds-ironplus-keymap.py ${D}/usr/lib/hds-ironplus/hds-ironplus-keymap.py
    install -m 0644 ${UNPACKDIR}/ironplus.keys ${D}/usr/share/hds-ironplus/ironplus.keys
}

FILES:${PN} = "${sysconfdir}/init.d/hds-ironplus-rc /usr/lib/hds-ironplus /usr/share/hds-ironplus"
RDEPENDS:${PN} = "python3-core python3-fcntl octagon-dvb-modules-sf8008"
