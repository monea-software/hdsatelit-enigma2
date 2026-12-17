# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Invelisul general al stickurilor ATSC Hauppauge (cel din Extensii > Drivere), 0.8.0, ATS0312A. Tester de0095 (Octagon
# SF8008, SUA, WinTV-HVR-950Q) l-a instalat si a primit un pachet gol: OE-A trage totul prin RRECOMMENDS, iar culegerea
# feedului urmeaza numai RDEPENDS, deci niciun modul nu era in feed (asistenta AS379, 03.12.2026). Aici driverul stickurilor
# cu au0828 (950Q, cel mai vandut, si rudele lui) devine RDEPENDS, ca la invelisul -950q-, cu firmware-ul XC5000(C) din
# linux-firmware si optiunile au0828 (hds-atsc-usb); celelalte familii (cx231xx/955Q, em28xx/HVR-850, LGDT3305, TDA18271)
# raman recomandate: opkg le pune unde sunt in feed (/etc/opkg/opkg.conf n-are no_install_recommends), iar invelisul
# -955q- le cere pe ale lui. firmware-xc5000 al OE-A pune acelasi fisier ca linux-firmware-xc5000: scos.
# Allarch, aceleasi Depends pe toate masinile; il publicam numai pe masinile cu modulele (hdsatelit-drivere-feed.bb).
PR = "r0.hds3"
RRECOMMENDS:${PN}:remove = "firmware-xc5000 kernel-module-xc5000 kernel-module-au8522"
RRECOMMENDS:${PN}:append = " linux-firmware-cx231xx"
HDS_ATSC_HAUPPAUGE_DEP = "kernel-module-au0828 kernel-module-au8522-common kernel-module-au8522-dig kernel-module-tveeprom \
    linux-firmware-xc5000 linux-firmware-xc5000c hds-atsc-usb"
RDEPENDS:${PN}:append = " ${HDS_ATSC_HAUPPAUGE_DEP}"

# PixelView 1554:5010, reviziile 4000/4001: cx231xx + MB86A20S (ISDB-T).
# MB86A20S este modul pe toate masinile pe care oferim invelisul general.
RDEPENDS:${PN}:append = " kernel-module-cx231xx-dvb kernel-module-cx25840 kernel-module-mb86a20s linux-firmware-cx231xx"
# Frontenduri incarcate dinamic, necuprinse in Depends-ul ELF al bridge-ului.
RRECOMMENDS:${PN}:append = " kernel-module-em28xx-dvb kernel-module-lgdt330x kernel-module-s5h1409 kernel-module-s5h1411 kernel-module-s5h1432"

RDEPENDS:${PN}:append = " firmware-hds-tunere-usb"
RRECOMMENDS:${PN}:append = " kernel-module-si2165"

# Dependintele nucleului sunt ale masinii, nu ale arhitecturii comune.
PACKAGE_ARCH = "${MACHINE_ARCH}"
python allarch_package_arch_handler () {
    d.setVar("PACKAGE_ARCH", d.getVar("MACHINE_ARCH"))
}
