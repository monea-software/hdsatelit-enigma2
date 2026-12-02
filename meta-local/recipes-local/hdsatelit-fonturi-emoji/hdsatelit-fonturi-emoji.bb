SUMMARY = "Font monocrom pentru emoji"
DESCRIPTION = "Subset static din Noto Emoji 3.002, Google Fonts, greutate 400. Font suplimentar folosit numai pentru pictogramele lipsa."
HOMEPAGE = "https://github.com/googlefonts/noto-emoji"
LICENSE = "OFL-1.1"
LIC_FILES_CHKSUM = "file://OFL.txt;md5=cdc5040ed1e8cf5d3516f5285fd7b636"
PV = "3.002"
PR = "r0"

SRC_URI = "file://emoji.font file://OFL.txt file://SURSA.json"
S = "${UNPACKDIR}"

inherit allarch

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${datadir}/fonts
    install -m 0644 ${S}/emoji.font ${D}${datadir}/fonts/emoji.font
    install -m 0644 ${S}/OFL.txt ${D}${datadir}/fonts/emoji-OFL.txt
    install -d ${D}${datadir}/doc/${PN}
    install -m 0644 ${S}/SURSA.json ${D}${datadir}/doc/${PN}/SURSA.json
}

FILES:${PN} = "${datadir}/fonts/emoji.font ${datadir}/fonts/emoji-OFL.txt"
