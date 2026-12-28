# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "HD Satelit: the update from the menu on receivers with little memory"
DESCRIPTION = "Hands an update that does not fit in RAM over to the start program, which keeps one package at a time in memory."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "1.0"
PR = "r3"

# PNT2212A (22.12.2026): only for the feeds of 0.8.0 and 0.8.2, on the models whose memory does not hold an update; there it comes as a
# dependency of a new hdsatelit-base of the machine (PNT2212A/fa_livrare_a.py). From 0.8.3 the image has it by itself. All but plugin.py
# are the files of the image (lib/python/Components, tools), not changed: fa_livrare_a.py reteta brings them here.
inherit allarch

SRC_URI = "file://plugin.py file://HdsPredare.py file://HdsPredareTexte.py file://HdsListaAlaturata.py file://hds-actualizare-intrerupta.py file://hds-rezerva-ecran.py"
S = "${UNPACKDIR}"
do_configure[noexec] = "1"
do_compile[noexec] = "1"

HDS_PLUGIN = "${libdir}/enigma2/python/Plugins/SystemPlugins/HdsPredare"

do_install() {
    install -d ${D}${HDS_PLUGIN} ${D}${datadir}/hdsatelit/predare
    : > ${D}${HDS_PLUGIN}/__init__.py
    install -m 0644 ${S}/plugin.py ${S}/HdsPredare.py ${S}/HdsPredareTexte.py ${D}${HDS_PLUGIN}/
    install -m 0644 ${S}/HdsListaAlaturata.py ${D}${datadir}/hdsatelit/predare/
    install -m 0755 ${S}/hds-actualizare-intrerupta.py ${S}/hds-rezerva-ecran.py ${D}${datadir}/hdsatelit/predare/
}

FILES:${PN} = "${HDS_PLUGIN} ${datadir}/hdsatelit/predare"
RDEPENDS:${PN} = "enigma2-hdsatelit"
