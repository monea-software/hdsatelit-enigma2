# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Ecranul de pornire si fundalul HD Satelit pe PC (HD Satelit OS si Linux), ca pe receptoare"
DESCRIPTION = "PCP1312A (Eduard 13.12.2026 18:22): sigla HD Satelit pe grila albastra (ecranul implicit al receptoarelor), \
facuta din SURSA siglei (receptor/imagine-hdsatelit/ecran-pornire/compune-pc.py, fundalul marit cu Real-ESRGAN), PNG \
1920x1080 si 3840x2160. lib/gdi/sdl.cpp ia singur pornire-pc-4k.png pe ecranele mai mari de 2400x1350, altfel \
pornire-pc.png, ca poza de pornire si ca fundal cand nu ruleaza video, si o intinde pe toata fereastra (fara benzi negre). \
Pe receptoare fisierele nu exista."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "hdspc"
SRC_URI = "file://pornire-pc.png file://pornire-pc-4k.png file://directfbrc"
S = "${UNPACKDIR}"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
	install -d ${D}${datadir}/enigma2
	install -m 0644 ${UNPACKDIR}/pornire-pc.png ${D}${datadir}/enigma2/pornire-pc.png
	install -m 0644 ${UNPACKDIR}/pornire-pc-4k.png ${D}${datadir}/enigma2/pornire-pc-4k.png
	install -d ${D}${sysconfdir}
	install -m 0644 ${UNPACKDIR}/directfbrc ${D}${sysconfdir}/directfbrc
}
FILES:${PN} = "${datadir}/enigma2/pornire-pc.png ${datadir}/enigma2/pornire-pc-4k.png ${sysconfdir}/directfbrc"
PACKAGE_ARCH = "${MACHINE_ARCH}"
