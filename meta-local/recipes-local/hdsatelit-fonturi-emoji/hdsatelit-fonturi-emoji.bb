SUMMARY = "Fonturi pentru emoji: monocrom si colorat"
DESCRIPTION = "emoji.font: subset static din Noto Emoji 3.002, Google Fonts, greutate 400, folosit numai pentru pictogramele lipsa. \
emoji-color.font: straturile colorate (COLRv0) din Twemoji 14 (Twemoji Mozilla 0.7.0) pentru aceleasi emoji, cu aceleasi numere de glife, \
desenate de enigma2 pe ecranele pe 32 de biti; in rest ramane desenul monocrom."
HOMEPAGE = "https://github.com/googlefonts/noto-emoji"
LICENSE = "OFL-1.1 & CC-BY-4.0"
LIC_FILES_CHKSUM = "file://OFL.txt;md5=cdc5040ed1e8cf5d3516f5285fd7b636 \
                    file://LICENTA-TWEMOJI.txt;md5=b6716efa9d6b0636c5da88a4aa879196"
PV = "3.002"
PR = "r1"

# emoji-color.font se face din emoji.font si Twemoji.Mozilla.ttf cu fa-emoji-color.py (langa reteta); SURSA-COLOR.json
# tine sursele, sha256 si transformarea.
SRC_URI = "file://emoji.font file://OFL.txt file://SURSA.json \
           file://emoji-color.font file://LICENTA-TWEMOJI.txt file://SURSA-COLOR.json"
S = "${UNPACKDIR}"

inherit allarch

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${datadir}/fonts
    install -m 0644 ${S}/emoji.font ${D}${datadir}/fonts/emoji.font
    install -m 0644 ${S}/OFL.txt ${D}${datadir}/fonts/emoji-OFL.txt
    install -m 0644 ${S}/emoji-color.font ${D}${datadir}/fonts/emoji-color.font
    install -m 0644 ${S}/LICENTA-TWEMOJI.txt ${D}${datadir}/fonts/emoji-color-LICENTA.txt
    install -d ${D}${datadir}/doc/${PN}
    install -m 0644 ${S}/SURSA.json ${D}${datadir}/doc/${PN}/SURSA.json
    install -m 0644 ${S}/SURSA-COLOR.json ${D}${datadir}/doc/${PN}/SURSA-COLOR.json
}

FILES:${PN} = "${datadir}/fonts/emoji.font ${datadir}/fonts/emoji-OFL.txt \
               ${datadir}/fonts/emoji-color.font ${datadir}/fonts/emoji-color-LICENTA.txt"
