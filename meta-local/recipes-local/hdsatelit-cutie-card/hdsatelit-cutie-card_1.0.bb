# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "HD Satelit pe cutiile TV Amlogic pornite de pe card sau stick: telecomanda cutiei si repornirea inapoi pe card"
DESCRIPTION = "Tabela telecomenzii din Androidul cutiei (unelte/stb/fdt_telecomanda_toml.py) si repornirea cu motivul \
update, ca u-boot-ul cutiei sa porneasca iar de pe card/stick fara sa se scrie nimic pe eMMC (AML1312A, 13.12.2026)."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "^(hk1box)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
PR = "r2"
SRC_URI = "file://${MACHINE}.toml file://hds-cutie-telecomanda file://82-hds-cutie-telecomanda.rules file://hds-cutie-repornire"
S = "${UNPACKDIR}"
inherit update-rc.d
INITSCRIPT_NAME = "hds-cutie-repornire"
# ultimul in nivelul 6, inaintea lui S90reboot (OE: umountfs S40, umountnfs S31; reboot S90)
INITSCRIPT_PARAMS = "start 89 6 ."
RDEPENDS:${PN} = "ir-keytable kernel-module-meson-ir kernel-module-ir-nec-decoder python3-ctypes python3-core"
do_install() {
    install -Dm0644 ${S}/${MACHINE}.toml ${D}${sysconfdir}/rc_keymaps/${MACHINE}.toml
    install -Dm0755 ${S}/hds-cutie-telecomanda ${D}${sbindir}/hds-cutie-telecomanda
    sed -i 's/@MASINA@/${MACHINE}/g' ${D}${sbindir}/hds-cutie-telecomanda
    install -Dm0644 ${S}/82-hds-cutie-telecomanda.rules ${D}${sysconfdir}/udev/rules.d/82-hds-cutie-telecomanda.rules
    install -Dm0755 ${S}/hds-cutie-repornire ${D}${sysconfdir}/init.d/hds-cutie-repornire
}
FILES:${PN} += "${sysconfdir}/rc_keymaps ${sysconfdir}/udev/rules.d"
