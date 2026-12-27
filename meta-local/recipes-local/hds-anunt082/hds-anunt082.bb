# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "HD Satelit: a daily notice on the receivers that need a USB stick for 0.8.2"
DESCRIPTION = "On the images whose feed cannot take them to 0.8.2 from the menu: once a day, the page of the model."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "1.0"
PR = "r3"

# BAZ2612B (26.12.2026): only for the feeds of the bases 0.7.0-0.7.4 (r1) 0.7.6 and 0.8.0 (r3: Vu+ Duo 4K, Zgemma H7, H17 Combo, GI S 8120, AX HD51, Mut@nt HD51), never in an image. On 0.7.0-0.7.4 it comes as a dependency of
# hdsatelit-feed 0.1.0-r0.1, which carries the same file of sources, byte for byte, as the written image; on 0.7.6 and 0.8.0 of hdsatelit-base, an empty package, or of hdsatelit-feed 0.1.4-r0.anunt1. The packages of the feeds are made by files/fa_pachete.py, without a build of the image.
inherit allarch

SRC_URI = "file://plugin.py file://texte.txt file://modele.json"
S = "${UNPACKDIR}"
do_configure[noexec] = "1"
do_compile[noexec] = "1"

HDS_PLUGIN = "${libdir}/enigma2/python/Plugins/SystemPlugins/HdsAnunt082"

do_install() {
    install -d ${D}${HDS_PLUGIN}
    : > ${D}${HDS_PLUGIN}/__init__.py
    install -m 0644 ${S}/plugin.py ${S}/texte.txt ${S}/modele.json ${D}${HDS_PLUGIN}/
}

FILES:${PN} = "${HDS_PLUGIN}"
RDEPENDS:${PN} = "enigma2-hdsatelit"
