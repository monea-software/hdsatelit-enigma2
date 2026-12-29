# External data-only skin. Keep the package and skin directory stable across upgrades.
# Regenerate files/ with adapteaza_aglare.py --profil-xml <compiled FHD profile>
# --sursa <unpacked usr/share/enigma2/Aglare> --imagine <image> --hds <HDSatelit>
# --iesire <scratch> --indent --reteta <files>. The universal IPK ships templates,
# not a ready skin.xml. Never execute its installer or ship its plugin or fonts.
SUMMARY = "Aglare-FHD skin ${PV}, adapted for HD Satelit"
DESCRIPTION = "Aglare by MNASR, adapted for HD Satelit (1920x1080) with the image's fonts, converters and menus. \
Built from ${AGLARE_IPK} at ${AGLARE_COMMIT}."
HOMEPAGE = "https://github.com/popking159/aglare"
SECTION = "extra"
LICENSE = "GPL-2.0-or-later"
AGLARE_HEADER = "usr/lib/enigma2/python/Plugins/Extensions/Aglare/sample/head-color0.xml"
LIC_FILES_CHKSUM = "file://${AGLARE_HEADER};beginline=2;endline=12;md5=1b3063eded5a99b30abade59c7f12f0e \
                    file://${COMMON_LICENSE_DIR}/GPL-2.0-or-later;md5=fed54355545ffd980b814dab4a3b312c"

AGLARE_COMMIT = "9e7bf14b8108982c8b3dc2ede0f866e15642c2e4"
AGLARE_IPK = "enigma2-plugin-skins-aglare_9.1.0_all.ipk"
SRC_URI = "https://raw.githubusercontent.com/popking159/aglare/${AGLARE_COMMIT}/${AGLARE_IPK};downloadfilename=aglare-${AGLARE_COMMIT}.ipk;name=autor \
           file://skin.xml \
           file://poze-autor.txt \
           file://imagelogo.png \
           file://top_logo.png \
           file://hds/volum.png \
           file://hds/mut.png \
           file://hds/sigla-meniu.png \
           "
SRC_URI[autor.sha256sum] = "ce5f6ea6fdb824950b700691ea54e4419dcbd27f490fd519bde03d226e9206d4"
PV = "9.1.0"
PR = "r0"

S = "${UNPACKDIR}"

# The external feed uses one directory per processor.
PACKAGE_ARCH = "${TUNE_PKGARCH}"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

SKINDIR = "${datadir}/enigma2/Aglare-FHD"
do_install() {
    A=${UNPACKDIR}/usr/share/enigma2/Aglare
    [ -d "$A" ] || bbfatal "the author's package was not unpacked ($A)"
    install -d ${D}${SKINDIR}
    install -m 0644 ${UNPACKDIR}/skin.xml ${D}${SKINDIR}/skin.xml
    # the author's pictures, by the list (<place in Aglare-FHD> TAB <place in the author's package>)
    grep -v '^#' ${UNPACKDIR}/poze-autor.txt > ${WORKDIR}/poze-autor.lst
    while IFS="$(printf '\t')" read -r dest src; do
        [ -n "$dest" ] || continue
        [ -f "$A/$src" ] || bbfatal "missing in the author's package: $src"
        install -D -m 0644 "$A/$src" "${D}${SKINDIR}/$dest"
    done < ${WORKDIR}/poze-autor.lst
    # every line of the list installed (and nothing else so far)
    n=$(find ${D}${SKINDIR} -type f -name '*.png' | wc -l)
    m=$(grep -c . ${WORKDIR}/poze-autor.lst)
    [ "$n" -eq "$m" ] && [ "$n" -gt 0 ] || bbfatal "$n pictures installed, $m in poze-autor.txt"
    install -m 0644 ${UNPACKDIR}/imagelogo.png ${UNPACKDIR}/top_logo.png ${D}${SKINDIR}/
    install -d ${D}${SKINDIR}/hds
    install -m 0644 ${UNPACKDIR}/hds/volum.png ${UNPACKDIR}/hds/mut.png ${UNPACKDIR}/hds/sigla-meniu.png ${D}${SKINDIR}/hds/
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${COMMON_LICENSE_DIR}/GPL-2.0-or-later ${D}${datadir}/licenses/${PN}/GPL-2.0-or-later
    # The XML compiler drops comments. Keep the original notice and append our credit.
    sed -n '2,12p' "${UNPACKDIR}/${AGLARE_HEADER}" > ${D}${datadir}/licenses/${PN}/AUTHOR-HEADER.txt
    echo "Adapted for HD Satelit by Monea Software / HD Satelit, 2026." >> ${D}${datadir}/licenses/${PN}/AUTHOR-HEADER.txt
}

# gzip instead of the zstd default: older opkg versions do not unpack zstd
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

PACKAGES = "${PN}"
FILES:${PN} = "${SKINDIR} ${datadir}/licenses/${PN}"
# The host image provides the fonts, converters and fallback screens.
