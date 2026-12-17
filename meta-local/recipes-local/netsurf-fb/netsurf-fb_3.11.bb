# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Navigatorul web MIC pentru receptoarele FARA navigatorul mare (WPE WebKit): GI S8120 (sh4), Vu+ Solo / Solo2 / Duo2 /
# Solo SE / Zero, DM800SE (mips32el), ZGEMMA H8 fara stick si orice alt receptor fara WebKit. NSF0512A, 05.12.2026
# (Eduard 05.12 13:23: „sa mearga din receptoarele lor”, fara server platit de noi; TODO 05.12 13:25).
#
# NetSurf 3.11 (netsurf-all: NetSurf + bibliotecile lui, toate statice in binar) pe frontend-ul framebuffer, nativ, fara
# X si fara OpenGL: CSS bun, JavaScript limitat (Duktape, oprit din fabrica in Choices), imagini PNG/JPEG/GIF/WebP/SVG.
# Ce e al nostru:
#   files/hds-suprafata.c   suprafata „linux” a libnsfb (libnsfb 0.2.2 nu mai are una pentru framebuffer-ul Linux):
#                           desen in memorie copiat pe pagina vizibila a fb0 cu alfa plin, pan pe hifb fara fisier de
#                           stare, marirea 1280x720 -> 1920x1080, tastele venite de la enigma2 pe intrarea standard
#                           (telecomanda ca mouse: sagetile muta sageata, OK = clic);
#   files/0001-*.patch      suprafata in constructia libnsfb;
#   files/0002-*.patch      frontend-ul: comenzile telecomenzii (Inapoi, Inainte, Reincarca, adresa cu tastatura de pe
#                           ecran, pagina de start, pagina sus/jos, marire) si cautarea din bara de adresa;
#   files/Choices, SearchEngines   optiunile din fabrica (televizor, memorie putina, fara cache pe disc, DuckDuckGo HTML);
#   files/construieste-netsurf.sh  pasii de constructie, aceiasi cu unealta fara bitbake oe-build/netsurf-fb/fa-netsurf.sh;
#   plugin/                 pluginul enigma2 HdsNavigatorMic (lansatorul: lacatul pe fb0, tastele, iesirea) si cardul
#                           „Navigator web mic” pentru meniul Aplicatii (/usr/share/enigma2/hds-aplicatii/navigator-mic.json).
# Pachete: netsurf-fb (binarul ~3,4-3,9 MB fara simboluri si resursele ~170 KB) si enigma2-plugin-extensions-hdsnavigatormic
# (cere netsurf-fb), optionale, in feedul TUTUROR arhitecturilor (Eduard 05.12 22:09): pe receptoarele fara WebKit cardul
# le propune si le instaleaza din feed; unde exista navigatorul mare se instaleaza din Extensii si apare al doilea card.
# sh4: OE nu construieste sh4 (S8120 merge pe linia musl a lui SPK0512A); acolo binarul il face fa-netsurf.sh sh4.
SUMMARY = "HDSatelit: navigatorul web mic (NetSurf pe framebuffer) pentru receptoarele fara WebKit"
DESCRIPTION = "NetSurf 3.11 pe framebuffer, pornit din meniul Aplicatii pe receptoarele fara navigatorul mare. \
Telecomanda e mouse (sagetile muta sageata, OK = clic), VERDE deschide adresa cu tastatura de pe ecran, EXIT iese; \
canalul merge mai departe sub navigator. Monea Software pentru HD Satelit."
HOMEPAGE = "https://www.netsurf-browser.org/"
SECTION = "network"
LICENSE = "GPL-2.0-only & MIT"
LIC_FILES_CHKSUM = "file://netsurf/COPYING;md5=18f143cd9285671a20df639a0cd06c99 \
                    file://libnsfb/COPYING;md5=ff42f2d6731a4c616a3169019c69c32f \
                    file://libcss/COPYING;md5=cf7b66fee3121ea916ec80ea35314e19 \
                    file://nsgenbind/COPYING;md5=7d62c723085cb9411630e235813cc40d \
                    file://libutf8proc/LICENSE.md;md5=5c0df124838d8608038c15fb1fb74420"
PR = "r0.nsf1"
PR:append = ".dab1212a1"

FILESEXTRAPATHS:prepend := "${THISDIR}/plugin:"
SRC_URI = "https://download.netsurf-browser.org/netsurf/releases/source-full/netsurf-all-${PV}.tar.gz \
           file://0001-libnsfb-suprafata-linux-hd-satelit.patch \
           file://0002-framebuffer-comenzile-telecomenzii-si-cautarea.patch \
           file://hds-suprafata.c \
           file://construieste-netsurf.sh \
           file://Choices \
           file://SearchEngines \
           file://plugin.py \
           file://__init__.py \
           file://navigator-mic.json \
           "
SRC_URI[sha256sum] = "4dea880ff3c2f698bfd62c982b259340f9abcd7f67e6c8eb2b32c61f71644b7b"
S = "${UNPACKDIR}/netsurf-all-${PV}"

DEPENDS = "curl openssl libpng jpeg expat freetype libwebp zlib \
           flex-native bison-native gperf-native libpng-native zlib-native"

inherit pkgconfig

# T = numele invelisului din ${B}/cc: ${TARGET_PREFIX} fara liniuta de la coada
NSF_T = "${@d.getVar('TARGET_PREFIX').rstrip('-')}"

do_configure() {
    install -m 0644 ${UNPACKDIR}/hds-suprafata.c ${S}/libnsfb/src/surface/
    # invelisul compilatorului: buildsystem-ul NetSurf cauta CC cu which (un singur cuvant) si ia AR/STRIP de langa el
    rm -rf ${B}/cc
    mkdir -p ${B}/cc
    printf '#!/bin/sh\nexec %s "$@"\n' "${CC}" > ${B}/cc/${TARGET_PREFIX}gcc
    chmod +x ${B}/cc/${TARGET_PREFIX}gcc
    for u in ar ranlib strip nm objcopy readelf; do
        ln -sf "$(command -v ${TARGET_PREFIX}$u)" ${B}/cc/${TARGET_PREFIX}$u
    done
}

do_compile() {
    export S="${S}" T="${NSF_T}" CCW="${B}/cc" SR="${RECIPE_SYSROOT}" LUCRU="${B}/lucru" \
           J="${@oe.utils.parallel_make(d) or 4}" BUILD_CC="${BUILD_CC}" BUILD_CFLAGS="${BUILD_CFLAGS}" \
           BUILD_LDFLAGS="${BUILD_LDFLAGS}"
    bash ${UNPACKDIR}/construieste-netsurf.sh compile
}

PLUGINDIR = "${libdir}/enigma2/python/Plugins/Extensions/HdsNavigatorMic"

do_install() {
    export S="${S}" T="${NSF_T}" CCW="${B}/cc" SR="${RECIPE_SYSROOT}" LUCRU="${B}/lucru" OUT="${D}" \
           BUILD_CC="${BUILD_CC}" BUILD_CFLAGS="${BUILD_CFLAGS}" BUILD_LDFLAGS="${BUILD_LDFLAGS}"
    bash ${UNPACKDIR}/construieste-netsurf.sh install
    install -m 0644 ${UNPACKDIR}/Choices ${UNPACKDIR}/SearchEngines ${D}${datadir}/netsurf/
    install -d ${D}${PLUGINDIR} ${D}${datadir}/enigma2/hds-aplicatii
    install -m 0644 ${UNPACKDIR}/__init__.py ${UNPACKDIR}/plugin.py ${D}${PLUGINDIR}/
    install -m 0644 ${UNPACKDIR}/navigator-mic.json ${D}${datadir}/enigma2/hds-aplicatii/
}

PACKAGES =+ "enigma2-plugin-extensions-hdsnavigatormic"
FILES:${PN} = "${bindir}/netsurf-fb ${datadir}/netsurf"
FILES:enigma2-plugin-extensions-hdsnavigatormic = "${PLUGINDIR} ${datadir}/enigma2/hds-aplicatii/navigator-mic.json"
RDEPENDS:enigma2-plugin-extensions-hdsnavigatormic = "${PN}"
SUMMARY:enigma2-plugin-extensions-hdsnavigatormic = "Navigator web mic"
DESCRIPTION:enigma2-plugin-extensions-hdsnavigatormic = "Bun pentru pagini simple, stiri, forumuri si site-ul nostru: \
porneste repede si foloseste cam 30 MB. YouTube si Netflix merg in navigatorul mare sau in aplicatiile lor."
# fonturile din imagine (HdsRegular, HdsBold, PT Sans, DejaVu Sans Mono) si certificatele pentru https
RRECOMMENDS:${PN} = "ca-certificates"

# gzip, ca celelalte retete ale noastre din feed: opkg-urile vechi nu despacheteaza zstd
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

pkg_postrm:enigma2-plugin-extensions-hdsnavigatormic() {
#!/bin/sh
[ -n "$D" ] && exit 0
case "$1" in
    upgrade) exit 0 ;;
esac
rm -rf /usr/lib/enigma2/python/Plugins/Extensions/HdsNavigatorMic || :
exit 0
}
