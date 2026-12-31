# MediaPlayer2 by mx3L and OE-Alliance, built only for the external plugin feed.
# License declared by mx3L in the original 0.62 source recipe.
SUMMARY = "MediaPlayer2"
DESCRIPTION = "Media player by mx3L and OE-Alliance, with SubsSupport subtitles."
HOMEPAGE = "https://github.com/oe-mirrors/mediaplayer2"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${UNPACKDIR}/mediaplayer2-license.txt;beginline=3;endline=3;md5=e8096348121f41ed43d3d1cdfc7c8f90 \
                    file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"

SRC_URI = "git://github.com/oe-mirrors/mediaplayer2.git;protocol=https;branch=master \
           https://raw.githubusercontent.com/mx3L/mediaplayer2/c08d6594bd860199fe1a634337dbee75eacb04e8/enigma2-plugin-extensions-mediaplayer2_0.62.bb;name=license;downloadfilename=mediaplayer2-license.txt \
           file://0001-hds-integrare.patch \
           file://setup.xml \
           "
SRCREV = "60908f5e17abdf28baf2844659f5d163da539ebb"
SRC_URI[license.sha256sum] = "a6d9cac8037739a3a266abcfd35985f061616355273b11eb8b6b2000a01db3a7"
PV = "0.8+git${SRCPV}"
PR = "r4"
S = "${WORKDIR}/git"

inherit python3native
DEPENDS = "gettext-native"
RDEPENDS:${PN} = "enigma2 enigma2-plugin-extensions-subssupport python3-core python3-sqlite3"

do_configure[noexec] = "1"
do_compile() {
    ${PYTHON} -m compileall -q -b -d ${libdir}/enigma2/python/Plugins/Extensions/MediaPlayer2 ${S}/plugin
    find ${S}/plugin/locale -type f -name '*.po' | while IFS= read -r po; do
        msgfmt -o "$(dirname "$po")/MediaPlayer2.mo" "$po" || exit 1
    done
}

do_install() {
    install -d ${D}${libdir}/enigma2/python/Plugins/Extensions/MediaPlayer2
    cp -R ${S}/plugin/. ${D}${libdir}/enigma2/python/Plugins/Extensions/MediaPlayer2/
    install -m 0644 ${UNPACKDIR}/setup.xml ${D}${libdir}/enigma2/python/Plugins/Extensions/MediaPlayer2/setup.xml
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${COMMON_LICENSE_DIR}/GPL-2.0-only ${D}${datadir}/licenses/${PN}/COPYING
}

FILES:${PN} = "${libdir}/enigma2/python/Plugins/Extensions/MediaPlayer2 ${datadir}/licenses/${PN}"
