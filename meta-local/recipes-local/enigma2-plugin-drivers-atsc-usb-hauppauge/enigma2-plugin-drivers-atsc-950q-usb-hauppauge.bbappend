# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Hauppauge WinTV-HVR-950Q (2040:7200 si rudele lui: au0828 + au8522 + XC5000), 0.8.0, ATS0312A (tester de0095, Octagon
# SF8008, SUA; asistenta AS379, 03.12.2026). Invelisul OE-A e gol si trage totul prin RRECOMMENDS, iar culegerea feedului
# urmeaza numai RDEPENDS: pachetul instalat de om era gol si stickul nu avea driver. Aici ce chiar trebuie stickului devine
# RDEPENDS (ca la dib0700 si turbo): au0828 (cere singur tveeprom), au8522-common si au8522-dig (demodulatorul DVB),
# firmware-ul XC5000 si XC5000C din linux-firmware si optiunile au0828 (hds-atsc-usb). XC5000 e in nucleu (=y) pe toate
# masinile noastre (nu exista kernel-module-xc5000): scos din recomandari, ca si kernel-module-au8522 (pachet care nu exista).
# firmware-xc5000 / firmware-xc5000c ale OE-A pun acelasi fisier ca linux-firmware-xc5000(c): scoase, s-ar bate pe el.
# Allarch, aceleasi Depends pe toate masinile; il publicam numai pe masinile cu modulele (hdsatelit-drivere-feed.bb).
PR = "r0.hds2"
RRECOMMENDS:${PN}:remove = "kernel-module-xc5000 kernel-module-au8522 firmware-xc5000c"
HDS_ATSC_950Q_DEP = "kernel-module-au0828 kernel-module-au8522-common kernel-module-au8522-dig kernel-module-tveeprom \
    linux-firmware-xc5000 linux-firmware-xc5000c hds-atsc-usb"
RDEPENDS:${PN}:append = " ${HDS_ATSC_950Q_DEP}"

# Dependintele nucleului sunt ale masinii, nu ale arhitecturii comune.
PACKAGE_ARCH = "${MACHINE_ARCH}"
python allarch_package_arch_handler () {
    d.setVar("PACKAGE_ARCH", d.getVar("MACHINE_ARCH"))
}
