# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "HDSatelit: compatibilitatea adreselor web vechi"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "0.1.0"
PR = "r2.pyc1512a"

inherit allarch

SRC_URI = "file://__init__.py file://plugin.py file://rute_vechi.py"
S = "${UNPACKDIR}"
do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${libdir}/enigma2/python/Plugins/SystemPlugins/HdsRuteVechi
    install -m 0644 ${S}/__init__.py ${S}/plugin.py ${S}/rute_vechi.py \
        ${D}${libdir}/enigma2/python/Plugins/SystemPlugins/HdsRuteVechi/
}

FILES:${PN} = "${libdir}/enigma2/python/Plugins/SystemPlugins/HdsRuteVechi"

# PYC1412A (14.12.2026): .pyc-urile se fac aici (hds-pyc-pornire.py din enigma2-hdsatelit, ca la enigma2), nu la primul
# import pe receptor (canarul 0.8.1: pluginul fara niciun .pyc, 3 module). Python-ul nativ e cel al imaginii (3.14).
inherit python3native
FILESEXTRAPATHS:prepend := "${THISDIR}/../enigma2-hdsatelit/files:"
SRC_URI += " file://hds-pyc-pornire.py"
do_install:append() {
    ${PYTHON} ${UNPACKDIR}/hds-pyc-pornire.py ${D} ${libdir}/enigma2/python/Plugins/SystemPlugins/HdsRuteVechi ${SOURCE_DATE_EPOCH_FALLBACK} ${PYTHON_BASEVERSION}
}
RDEPENDS:${PN} = "enigma2-hdsatelit python3-core python3-twisted-web"
