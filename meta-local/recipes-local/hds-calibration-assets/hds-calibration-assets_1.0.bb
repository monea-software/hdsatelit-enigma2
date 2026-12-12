SUMMARY = "Native calibration video and audio signals"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://COPYING;md5=eb723b61539feef013de476e68b5c50a"
SRC_URI = "file://hds-calibration.tar.xz file://generate.py file://model.py file://COPYING file://SOURCES.txt"
S = "${@d.getVar('UNPACKDIR') or d.getVar('WORKDIR')}"
inherit allarch
do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${datadir}/enigma2/hds-calibration ${D}${datadir}/doc/${PN}
    install -m 0644 ${S}/hds-calibration/* ${D}${datadir}/enigma2/hds-calibration/
    install -m 0644 ${S}/generate.py ${S}/model.py ${S}/SOURCES.txt ${D}${datadir}/doc/${PN}/
}
FILES:${PN} = "${datadir}/enigma2/hds-calibration ${datadir}/doc/${PN}"
