# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0512C (06.12.2026), Galaxy Innovations S 8120 (masina spark): configurarile implicite ale driverelor Wi-Fi USB ale
# producatorului, citite de modulele binare de pe receptor (linux-spark-bin): mt7601Usta.ko citeste
# /etc/Wireless/MT7601U/MT7601U.dat, rt5370sta.ko citeste /etc/Wireless/RT2870STA/RT2870STA.dat (caile din module). Receptorul
# testerului le are pe toate trei (transferul din 06.12, R/SPK0412A/DATE-WLAD.md); fara ele driverele n-au profilul lor.
# Sursa (fisierele sunt profilele de exemplu care vin cu pachetele GPL-2.0 ale driverelor, neschimbate, octet cu octet):
# - MT7601U.dat = RT2870STA.dat si MT7601UCard.dat = RT2870STACard.dat din driverul MediaTek MT7601U STA
#   (github.com/2421/mt7601u_driver_linux, licenta GPL-2.0, comiterea 439f21a0fe3f4a43fb5587d714ada714f95b65fd; acelasi
#   fisier MT7601U.dat il au si retetele publice pentru placile Fulan); MT7601UCard.dat nu e citit de modul (n-are calea),
#   e pus ca pe receptorul testerului;
# - RT2870STA.dat din driverul Ralink RT3070/RT5370 STA (rtxx7x) dintr-un arbore public al nucleului Linux
#   (github.com/Pivosgroup/buildroot-linux-kernel-m3, drivers/amlogic/wifi/rtxx7x/RT2870STA.dat, GPL-2.0, comiterea
#   996aed3a802bbc0f04f4549fd2738cdb4d276fe1); acelasi fisier il au si retetele publice pentru placile Fulan.
# sha256: MT7601U.dat 0cd1ecb13e0f008d..., MT7601UCard.dat 62fe00ad714f760c..., RT2870STA.dat 282ad85766ec9675...
# (proba teste/test_spk0512c_wlad_spark.py le verifica). Fara retea si fara parola: SSID=11n-AP si AuthMode=OPEN sunt
# valorile de exemplu ale producatorului; reteaua omului o pune wpa_supplicant din setarile imaginii.
SUMMARY = "Configurarile implicite ale driverelor Wi-Fi USB MT7601U si RT5370 pe placa spark"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "^(spark)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
PR = "r0"
SRC_URI = "file://MT7601U.dat file://MT7601UCard.dat file://RT2870STA.dat"
S = "${UNPACKDIR}"
INHIBIT_DEFAULT_DEPS = "1"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
	install -d ${D}${sysconfdir}/Wireless/MT7601U ${D}${sysconfdir}/Wireless/RT2870STA
	install -m 0644 ${UNPACKDIR}/MT7601U.dat ${D}${sysconfdir}/Wireless/MT7601U/MT7601U.dat
	install -m 0644 ${UNPACKDIR}/MT7601UCard.dat ${D}${sysconfdir}/Wireless/MT7601U/MT7601UCard.dat
	install -m 0644 ${UNPACKDIR}/RT2870STA.dat ${D}${sysconfdir}/Wireless/RT2870STA/RT2870STA.dat
}
FILES:${PN} = "${sysconfdir}/Wireless"
# o schimbare facuta de om (driverul scrie uneori in profil) nu se pierde la actualizare
CONFFILES:${PN} = "${sysconfdir}/Wireless/MT7601U/MT7601U.dat ${sysconfdir}/Wireless/MT7601U/MT7601UCard.dat \
    ${sysconfdir}/Wireless/RT2870STA/RT2870STA.dat"
