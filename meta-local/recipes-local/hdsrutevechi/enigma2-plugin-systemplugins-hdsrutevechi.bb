# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "HDSatelit: compatibilitatea adreselor web vechi"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "0.1.0"
PR = "r0"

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
RDEPENDS:${PN} = "enigma2-hdsatelit python3-core python3-twisted-web"
