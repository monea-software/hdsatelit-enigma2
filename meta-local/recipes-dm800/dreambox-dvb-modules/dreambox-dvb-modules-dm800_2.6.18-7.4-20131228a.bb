# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DMC0812A (08.12.2026): driverele DVB inchise ale Dreambox DM800HD (aceeasi arhiva, aceeasi versiune si acelasi PR ca reteta
# OE-Alliance meta-dream/recipes-drivers/dreambox-dvb-modules-dm800_2.6.18-7.4-20131228a.bb de la 87fb811889), in forma
# celorlalte Dreambox (dreambox-dvb-modules.inc): un singur pachet, fara `inherit module`.
# De ce nu reteta OE-Alliance (ramasa de la OE-Alliance 4.x, dm800 a iesit din 4.2): `inherit module` cere
# make-mod-scripts:do_compile, care cere virtual/kernel:do_shared_workdir si do_compile_kernelmodules, sarcini pe care nucleul
# nostru binar (recipes-dm800/linux/linux-dreambox-dm800-bin) nu le are, deci BitBake s-ar opri la pregatirea cozii; apoi
# module.bbclass goleste FILES:${PN} si kernel-module-split muta fiecare .ko intr-un pachet kernel-module-<nume> separat,
# iar LICENSE din extra/ ramane nelivrat; reteta mai citeste ${S}/modules fara sa puna S. conf/machine/dm800.conf o scoate
# din citire (BBMASK), deci aceasta e singura reteta a pachetului.
# Catalogul vendor files/hds-vendor/dm800.json fixeaza pachetul cu toate fisierele lui (cele 16 din arhiva + modules-load).
SUMMARY = "Hardware drivers for Dreambox"
SECTION = "base"
PRIORITY = "required"
require conf/license/license-close.inc

COMPATIBLE_MACHINE = "^(dm800)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
DEPENDS = "virtual/kernel"

# PR ca in reteta OE-Alliance (INC_PR r8 + .3): versiunea din manifest ramane 2.6.18-7.4-20131228a-r8.3
PR = "r8.3"

SRC_URI = "https://source.mynonpublic.com/dreambox/dreambox-dvb-modules-${MACHINE}-${DM_LOCALVERSION}-${DRIVERDATE}.zip;name=modules \
           file://modules \
"
SRC_URI[modules.md5sum] = "ed50381eb09c8278ebc3decba2d0c8e9"
SRC_URI[modules.sha256sum] = "d85e9968ea19a1394ccde7bcf0f57c976e169ba9581eda52d9a979c49541b295"

S = "${UNPACKDIR}"

# modulele sunt pentru un singur nucleu (vermagic 2.6.18-7.4-dm800), deci nu se folosesc variabilele nucleului
DM_LOCALVERSION = "${@'-'.join('${PV}'.split('-')[:-1])}-${MACHINE}"
DRIVERDATE = "${@'${PV}'.split('-')[-1]}"

do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_populate_sysroot[noexec] = "1"

INHIBIT_PACKAGE_STRIP = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT = "1"

do_install() {
    install -d ${D}${sysconfdir}/modules-load.d
    install -m 0644 ${UNPACKDIR}/modules ${D}${sysconfdir}/modules-load.d/${PN}.conf
    install -d ${D}/lib/modules/${DM_LOCALVERSION}/extra
    install -m 0644 ${UNPACKDIR}/LICENSE ${D}/lib/modules/${DM_LOCALVERSION}/extra
    install -m 0644 ${UNPACKDIR}/*.ko ${D}/lib/modules/${DM_LOCALVERSION}/extra
}

PACKAGES = "${PN}"
FILES:${PN} = "${sysconfdir}/modules-load.d/${PN}.conf /lib/modules/${DM_LOCALVERSION}/extra"
# kernel-2.6.18-7.4-dm800 il da reteta nucleului binar (RPROVIDES pe kernel-base); incarcatorul e golit de bbappend-ul V21B
RDEPENDS:${PN} = "dreambox-secondstage-${MACHINE} kernel-${DM_LOCALVERSION}"
# module ELF ale producatorului, fara simboluri de depanare si fara legaturi la biblioteci
INSANE_SKIP:${PN} += "already-stripped arch"
