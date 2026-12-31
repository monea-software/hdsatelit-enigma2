# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hds-atsc-usb: optiunile modulului au0828 pentru stickurile USB ATSC (0.8.0, ATS0312A; tester de0095, Octagon SF8008, SUA,
# Hauppauge WinTV-HVR-950Q 2040:7200). Probat la el prin asistenta (AS379, 03.12.2026 03:21-03:25): fara fisier, la pornirea
# rece stickul putea lua adapter0 inaintea placii (nucleul producatorului n-are rezervarea adaptoarelor), iar receptorul IR
# al stickului aparea ca „MCE IR Keyboard/Mouse”. Cu /etc/modprobe.d/hds-au0828.conf: stickul pe adapter1, placa pe adapter0,
# zero dispozitive de intrare au0828, Tuner C prin puntea vtuner.
# Il cer invelisurile enigma2-plugin-drivers-atsc-usb-hauppauge si -atsc-950q-usb-hauppauge (bbappend-urile din
# recipes-local/enigma2-plugin-drivers-atsc-usb-hauppauge); un singur pachet tine fisierul, ca invelisurile sa nu se bata
# pe el. Allarch: optiunile sunt aceleasi pe toate nucleele (un parametru pe care un nucleu nu-l stie e ignorat, cu un rand
# in dmesg).
SUMMARY = "Optiunile modulului au0828 pentru stickurile USB ATSC"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
PR = "r0"

inherit allarch

SRC_URI = "file://hds-au0828.conf"
S = "${UNPACKDIR}"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
	install -d ${D}${sysconfdir}/modprobe.d
	install -m 0644 ${S}/hds-au0828.conf ${D}${sysconfdir}/modprobe.d/hds-au0828.conf
}

FILES:${PN} = "${sysconfdir}/modprobe.d/hds-au0828.conf"
CONFFILES:${PN} = "${sysconfdir}/modprobe.d/hds-au0828.conf"
