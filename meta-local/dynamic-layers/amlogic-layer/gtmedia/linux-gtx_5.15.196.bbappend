# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# OE-Alliance BSP, revizii publice fixate pentru reproducere. Sursele raman nemodificate.
SRCREV:gtcombo = "4b441b89793495b4642143b31c87f6a822f18acf"
SRCREV:gtxcombo = "fdb52ec74d6a68e220c4f1cac541a936a6f7ab76"
# XCONN X-CYBER (AML1312A, 13.12.2026): masina xcyber are override-ul gtxcombo, deci acelasi nucleu fixat; in plus
# device tree-ul nostru (files/sm1_s905x3_xcyber.dts), pus langa celelalte dts-uri Amlogic si compilat odata cu ele.
# XCB1712A (17.12.2026): on xcyber exactly the kernel of the X-CYBER boxes in the field (16b721e, vermagic with
# modversions): our image runs as a guest on the shared kernel of the XC chain, with the modules of slot 1; with the same
# revision both module sets match either way. fdb52ec (gtxcombo) = 16b721e + one drm/meson commit (HDMI 4:2:0).
SRCREV:xcyber = "16b721e1f34067fa1a7b08100dc99aea97d97a58"
FILESEXTRAPATHS:prepend:xcyber := "${THISDIR}/files:"
SRC_URI:append:xcyber = " file://sm1_s905x3_xcyber.dts"
do_configure:append:xcyber() {
    install -m 0644 ${UNPACKDIR}/sm1_s905x3_xcyber.dts ${S}/arch/arm64/boot/dts/amlogic/
    grep -q 'sm1_s905x3_xcyber.dtb' ${S}/arch/arm64/boot/dts/amlogic/Makefile || \
        echo 'dtb-y += sm1_s905x3_xcyber.dtb' >> ${S}/arch/arm64/boot/dts/amlogic/Makefile
}
# HK1 BOX S905X3 (AML1312A, 13.12.2026): masina hk1box are override-ul gtcombo, deci nucleul GT Combo fixat de mai sus;
# in plus device tree-ul nostru (files/sm1_s905x3_hk1box.dts, peste dts-ul generic CoreELEC 4g_1gbit) si driverul PHY-ului
# Realtek (RTL8211F al cutiei; gtxcombo_defconfig nu-l are, GT Media foloseste PHY-ul intern).
FILESEXTRAPATHS:prepend:hk1box := "${THISDIR}/files:"
SRC_URI:append:hk1box = " file://sm1_s905x3_hk1box.dts"
# Tunerele din afara (AML1312A, 13.12.2026 seara, Eduard 22:14: imaginile cutiilor sa mearga din prima cu tunerele USB si
# din retea): placa fara tunere GT Media pastreaza adaptorul 0 pentru demuxul Amlogic si primeste /proc/bus/nim_sockets
# (peticul dvbdev, numai pentru compatible „hk1,hk1box”; IR si fbdev neatinse). Tunerele USB si SAT>IP ajung la enigma2
# prin gtx_vtuner pe adaptorul 0 (gtx-vtuner_1.0.bbappend, onboard=0).
SRC_URI:append:hk1box = " file://hk1box/0001-dvbdev-hk1box-nim-sockets.patch"
do_configure:append:hk1box() {
    install -m 0644 ${UNPACKDIR}/sm1_s905x3_hk1box.dts ${S}/arch/arm64/boot/dts/amlogic/
    grep -q 'sm1_s905x3_hk1box.dtb' ${S}/arch/arm64/boot/dts/amlogic/Makefile || \
        echo 'dtb-y += sm1_s905x3_hk1box.dtb' >> ${S}/arch/arm64/boot/dts/amlogic/Makefile
    ${S}/scripts/config --file ${B}/.config --enable REALTEK_PHY
    # driverele DVB-S2 ale stickurilor USB pe care gtxcombo_defconfig nu le are (DVBSky/TBS cu M88RS6000, STV0910 + STV6111,
    # CX24117) si adaptorul virtual vidtv (proba lantului USB -> vtuner -> enigma2 fara tuner fizic, numai la cerere)
    ${S}/scripts/config --file ${B}/.config --enable MEDIA_TEST_SUPPORT --enable DVB_TEST_DRIVERS \
        --module DVB_VIDTV --module MEDIA_TUNER_M88RS6000T --module DVB_STV0910 --module DVB_STV6111 --module DVB_CX24117
    oe_runmake -C ${S} O=${B} olddefconfig
    grep -q '^CONFIG_REALTEK_PHY=y' ${B}/.config || bbfatal "hk1box: CONFIG_REALTEK_PHY lipseste din .config"
    for c in DVB_VIDTV MEDIA_TUNER_M88RS6000T DVB_STV0910 DVB_STV6111 DVB_CX24117; do
        grep -q "^CONFIG_$c=m" ${B}/.config || bbfatal "hk1box: CONFIG_$c nu e modul in .config"
    done
}
# STARNET Twin 4000 (TWF1712A, 17.12.2026): the starnet-twin4000 machine has the gtcombo override, so the pinned GT Combo
# kernel above; in addition our device tree (files/sm1_s905x3_starnet_twin4000.dts, a difference over the GT Combo one),
# put next to the other Amlogic device trees and built with them.
FILESEXTRAPATHS:prepend:starnet-twin4000 := "${THISDIR}/files:"
SRC_URI:append:starnet-twin4000 = " file://sm1_s905x3_starnet_twin4000.dts"
# TWN1912A (19.12.2026): the device tree now has the CPU supply table of the board; the kernel packages of this machine get
# their own revision, so a feed never offers a different device tree under the version already installed.
PR:append:starnet-twin4000 = ".twn1912a"
do_configure:append:starnet-twin4000() {
    install -m 0644 ${UNPACKDIR}/sm1_s905x3_starnet_twin4000.dts ${S}/arch/arm64/boot/dts/amlogic/
    grep -q 'sm1_s905x3_starnet_twin4000.dtb' ${S}/arch/arm64/boot/dts/amlogic/Makefile || \
        echo 'dtb-y += sm1_s905x3_starnet_twin4000.dtb' >> ${S}/arch/arm64/boot/dts/amlogic/Makefile
}
