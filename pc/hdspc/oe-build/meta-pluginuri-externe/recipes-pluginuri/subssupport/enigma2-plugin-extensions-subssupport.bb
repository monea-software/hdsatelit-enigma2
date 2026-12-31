# SubsSupport by mx3L and OE-Alliance, built only for the external plugin feed.
SUMMARY = "SubsSupport subtitles for MediaPlayer2"
HOMEPAGE = "https://github.com/oe-mirrors/subssupport"
LICENSE = "GPL-2.0-or-later"
LIC_FILES_CHKSUM = "file://COPYING;md5=b234ee4d69f5fce4486a80fdaf4a4263"

SRC_URI = "git://github.com/oe-mirrors/subssupport.git;protocol=https;branch=master \
           file://0001-hds-integrare.patch \
           file://0002-hds-reparatii6.patch \
           file://setup.xml"
SRCREV = "7d583fe93736c860ee1d806f64fe5b4524acdef1"
PV = "1.5.7+git${SRCPV}"
PR = "r5"
S = "${WORKDIR}/git"

inherit python3native
DEPENDS = "gettext-native"
RDEPENDS:${PN} = "enigma2 python3-core python3-requests python3-six python3-future \
                  python3-xmlrpc python3-compression python3-codecs python3-zlib \
                  python3-difflib python3-html python3-xml python3-json \
                  python3-unixadmin python3-twisted-core unrar"
RRECOMMENDS:${PN} = "python3-rarfile"

do_configure[noexec] = "1"
do_compile() {
    ${PYTHON} -m compileall -q -b -d ${libdir}/enigma2/python/Plugins/Extensions/SubsSupport ${S}/plugin
    for po in ${S}/locale/*.po; do
        msgfmt -o "${po%.po}.mo" "$po" || exit 1
    done
}

do_install() {
    install -d ${D}${libdir}/enigma2/python/Plugins/Extensions/SubsSupport
    cp -R ${S}/plugin/. ${D}${libdir}/enigma2/python/Plugins/Extensions/SubsSupport/
    install -m 0644 ${UNPACKDIR}/setup.xml ${D}${libdir}/enigma2/python/Plugins/Extensions/SubsSupport/setup.xml
    for po in ${S}/locale/*.po; do
        lang=$(basename "$po" .po)
        dest=${D}${libdir}/enigma2/python/Plugins/Extensions/SubsSupport/locale/$lang/LC_MESSAGES
        install -d "$dest"
        install -m 0644 "${po%.po}.mo" "$dest/SubsSupport.mo"
        install -m 0644 "$po" "$dest/$lang.po"
    done
    install -d ${D}${localstatedir}/lib/subssupport ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/COPYING ${D}${datadir}/licenses/${PN}/COPYING
    install -m 0644 ${S}/AUTHORS ${D}${datadir}/licenses/${PN}/AUTHORS
}

FILES:${PN} = "${libdir}/enigma2/python/Plugins/Extensions/SubsSupport ${localstatedir}/lib/subssupport ${datadir}/licenses/${PN}"
