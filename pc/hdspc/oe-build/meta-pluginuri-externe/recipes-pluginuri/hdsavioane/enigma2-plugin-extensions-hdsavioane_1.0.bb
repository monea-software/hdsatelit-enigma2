SUMMARY = "HD Satelit: nearby aircraft"
DESCRIPTION = "Original optional aircraft viewer using adsb.lol public data (ODbL 1.0), without a key. Manual refresh, TV and web."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://COPYING;md5=eb723b61539feef013de476e68b5c50a"
SRC_URI = "file://COPYING file://__init__.py file://date.py file://plugin.py file://web.py"
S = "${UNPACKDIR}"
inherit allarch
INHIBIT_DEFAULT_DEPS = "1"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -d ${D}${libdir}/enigma2/python/Plugins/Extensions/HdsAvioane
    for f in __init__.py date.py plugin.py web.py; do
        install -m 0644 ${S}/$f ${D}${libdir}/enigma2/python/Plugins/Extensions/HdsAvioane/$f
    done
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/COPYING ${D}${datadir}/licenses/${PN}/COPYING
}
FILES:${PN} = "${libdir}/enigma2/python/Plugins/Extensions/HdsAvioane ${datadir}/licenses/${PN}"
