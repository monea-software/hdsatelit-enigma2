# H8 SE foloseste playerul HDS/GStreamer, nu FFmpeg-ul privat al SDK-ului.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
inherit python3native
SRC_URI:append:h8se = " file://filtreaza-biblioteci-h8.py"
PR:append:h8se = ".hds1"
RDEPENDS:${PN}:remove:h8se = "libbluray openssl10"

do_install:append:h8se() {
    ${PYTHON} ${UNPACKDIR}/filtreaza-biblioteci-h8.py ${D}${libdir}/hisilicon
}

# Zgemma H9.2H SE / H9S SE, H9 COMBO / H9 TWIN, H9 TWIN SE (ZGA0412A, 04.12.2026): airdigital-libs.inc cere RDEPENDS libbluray
# si openssl10. libbluray nu intra in imaginea HD Satelit (SKIP_RECIPE din hdsatelit.conf, PACKAGE_EXCLUDE din strat-60), deci
# do_rootfs ar cadea ("requires libbluray"), ca la Novaler (MBX0412A). Dependinta se scoate; fisierele OEM raman exact cele din
# catalogul vendor (pe H9 fara filtrul H8). PR neschimbat. Aceleasi trei randuri pe toate ramurile zga-h9*-strat.
RDEPENDS:${PN}:remove:h9se = "libbluray"
RDEPENDS:${PN}:remove:h9combo = "libbluray"
RDEPENDS:${PN}:remove:h9combose = "libbluray"

# FLT0512A (05.12.2026; Eduard 05.12 01:09: nicio functie, biblioteca sau codec nu se scoate din imagine decat cand nu incape):
# pe H9 decodorul Dolby al placii, libHA.AUDIO.MULTI.decode.so (AC-3 / E-AC-3, prin libavcodec.so.57 al SDK-ului), nu s-ar
# incarca, fiindca libavformat.so.57 cere libssl.so.1.0.0 si libcrypto.so.1.0.0 (NEEDED), iar airdigital-libs.inc le sterge
# (aceeasi cauza ca pe Novaler, NAC0412A). Le punem inapoi pe cele din arhiva, in /usr/lib/hisilicon; libcurl (libcurl.so.4,
# cerut de libdash si libdashadp ale SDK-ului) se aduce. Inchiderea NEEDED a arhivei 20200625 e completa dupa asta
# (R/FLT0512A/inchidere_sdk.py). PR cu ".hds1": pachetul schimbat se vede in manifest si ajunge prin actualizare.
PR:append:h9se = ".hds1"
PR:append:h9combo = ".hds1"
PR:append:h9combose = ".hds1"
RDEPENDS:${PN}:append:h9se = " libcurl"
RDEPENDS:${PN}:append:h9combo = " libcurl"
RDEPENDS:${PN}:append:h9combose = " libcurl"
do_install:append:h9se() {
    install -m 0755 ${S}/hisilicon/libssl.so.1.0.0 ${S}/hisilicon/libcrypto.so.1.0.0 ${D}${libdir}/hisilicon/
}
do_install:append:h9combo() {
    install -m 0755 ${S}/hisilicon/libssl.so.1.0.0 ${S}/hisilicon/libcrypto.so.1.0.0 ${D}${libdir}/hisilicon/
}
do_install:append:h9combose() {
    install -m 0755 ${S}/hisilicon/libssl.so.1.0.0 ${S}/hisilicon/libcrypto.so.1.0.0 ${D}${libdir}/hisilicon/
}
