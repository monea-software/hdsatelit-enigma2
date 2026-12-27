# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "HD Satelit: a daily notice on the receivers that need a USB stick for the new image"
DESCRIPTION = "On the images whose feed cannot take them further from the menu: once a day, the page of the model."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "1.0"
PR = "r4"

# BAZ2612B (26.12.2026): only for the feeds of the old bases, never in an image: 0.7.0-0.7.4 (r1, ef7bbb8988), 0.7.6 (r3, a96f012d85), 0.8.0 (r4). It comes as a dependency of a package that
# every receiver of the model has, hdsatelit-base or hdsatelit-feed. The packages of the feed are made by files/fa_pachete.py, without a build of the image.
inherit allarch

SRC_URI = "file://plugin.py file://texte.txt"
S = "${UNPACKDIR}"
do_configure[noexec] = "1"
do_compile[noexec] = "1"

HDS_PLUGIN = "${libdir}/enigma2/python/Plugins/SystemPlugins/HdsAnunt082"

do_install() {
    install -d ${D}${HDS_PLUGIN}
    : > ${D}${HDS_PLUGIN}/__init__.py
    install -m 0644 ${S}/plugin.py ${S}/texte.txt ${D}${HDS_PLUGIN}/
}

FILES:${PN} = "${HDS_PLUGIN}"
RDEPENDS:${PN} = "enigma2-hdsatelit"
