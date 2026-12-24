# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Hauppauge WinTV-HVR-955Q (cx231xx + LGDT3306A + Si2157), 0.8.0, ATS0312A. Ca la 950Q
# (enigma2-plugin-drivers-atsc-950q-usb-hauppauge.bbappend): ce trebuie stickului devine RDEPENDS, ca sa intre in culegerea
# feedului: cx231xx-dvb (cere singur cx231xx, cx2341x, tveeprom, videobuf), cx25840, demodulatorul LGDT3306A, tunerul Si2157
# si firmware-ul cx231xx din linux-firmware. firmware-cx231xx al OE-A pune acelasi fisier: scos. LGDT3306A lipseste din
# nucleele 3.13 si 3.14 (Vu+ Solo4K, Ultimo4K, Uno4K, Dreambox DM900/DM920): acolo invelisul nu intra in feed
# (hdsatelit-drivere-feed.bb, HDS_DF_ATSC_955Q).
PR = "r0.hds2"
RRECOMMENDS:${PN}:remove = "firmware-cx231xx"
HDS_ATSC_955Q_DEP = "kernel-module-cx231xx kernel-module-cx231xx-dvb kernel-module-cx25840 kernel-module-lgdt3306a \
    kernel-module-si2157 kernel-module-tveeprom linux-firmware-cx231xx"
RDEPENDS:${PN}:append = " ${HDS_ATSC_955Q_DEP}"

# Dependintele nucleului sunt ale masinii, nu ale arhitecturii comune.
PACKAGE_ARCH = "${MACHINE_ARCH}"
python allarch_package_arch_handler () {
    d.setVar("PACKAGE_ARCH", d.getVar("MACHINE_ARCH"))
}
