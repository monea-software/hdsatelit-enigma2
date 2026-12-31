# Radio DAB+ prin USB: posturile DAB+ terestre printr-un stick RTL-SDR, in lista de radio a imaginii, ca un satelit. Plugin din feedul Monea Software, nu din
# imagine. Numai Python, facut de noi; demodularea e in pachetul hds-dab-sdr.
#
# Sursa: depozitul imaginii, pluginuri-feed/DabTerestru (in afara lib/python/Plugins, deci nu intra in imagine). Comiterea o da cine construieste, ca la
# Radio online:
#   construieste-pluginuri-externe-60.sh --reteta enigma2-plugin-extensions-dabterestru <comiterea> - - r0
# Fara comitere data, fetch-ul cade cu zerourile de mai jos: nu se construieste din greseala altceva.
#
# Cere imaginea cu Components/HdsDabUsb.py si HdsLocuriLista.dateRadio (0.7.1). Intrarea din meniu si pagina web sunt ale imaginii si instaleaza pachetul de aici.
# La dezinstalare nu ramane nimic: pkg_prerm opreste programul de receptie, pkg_postrm sterge __pycache__, posturile si setarile, iar imaginea
# (Components/HdsLocuriLista.py) vede ca dosarul pluginului lipseste si scoate randul din lista de radio, buchetele si posturile din Favorite.

SUMMARY = "Radio DAB+ prin USB ${PV}"
DESCRIPTION = "Posturi DAB+ terestre printr-un stick USB RTL-SDR: cautare, lista de radio obisnuita, Favorite, textul postului, o pagina in browser in \
reteaua locala. Nu ocupa niciun tuner de satelit. Numai pentru imaginea HD Satelit.\n\
Licenta: GPL-2.0-only."
HOMEPAGE = "https://moneasoftware.com"
SECTION = "extra"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"

SRC_URI = "git:///hds/hdsatelit-image;protocol=file;nobranch=1;destsuffix=imagine"
SRCREV = "0000000000000000000000000000000000000000"
PV = "0.1.0"
PR = "r0"
PR:append = ".prm2dab1.dab1212a1.trp1312a1"

S = "${UNPACKDIR}/imagine/pluginuri-feed/DabTerestru"
B = "${WORKDIR}/traduceri"

# numai .py si traduceri: fara compilator
INHIBIT_DEFAULT_DEPS = "1"

DEPENDS = "gettext-native"
PACKAGE_ARCH = "${TUNE_PKGARCH}"

do_configure[noexec] = "1"

do_compile() {
    rm -rf ${B}/locale
    for po in ${S}/po/*.po; do
        l=$(basename "$po" .po)
        install -d ${B}/locale/$l/LC_MESSAGES
        msgfmt --check-format -o ${B}/locale/$l/LC_MESSAGES/DabTerestru.mo "$po" || bbfatal "msgfmt: $po"
    done
    [ -f ${S}/po/DabTerestru.pot ] || bbfatal "po/DabTerestru.pot lipseste"
    [ -f ${S}/po/ro.po ] || bbfatal "po/ro.po lipseste"
}

PLUGINDIR = "${libdir}/enigma2/python/Plugins/Extensions/DabTerestru"

do_install() {
    install -d ${D}${PLUGINDIR}
    for f in __init__ date ecran locuri motor plugin proces releu; do
        install -m 0644 ${S}/$f.py ${D}${PLUGINDIR}/$f.py
    done
    install -m 0644 ${S}/plugin.png ${D}${PLUGINDIR}/plugin.png
    install -m 0644 ${S}/LICENSE ${D}${PLUGINDIR}/LICENSE
    install -m 0644 ${S}/PROVENIENTA.md ${D}${PLUGINDIR}/PROVENIENTA.md
    cp -r ${B}/locale ${D}${PLUGINDIR}/locale
    chmod -R u=rwX,go=rX ${D}${PLUGINDIR}/locale
}

# gzip instead of the zstd default: older opkg versions do not unpack zstd (as the other recipes of this layer)
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

PACKAGES = "${PN}"
FILES:${PN} = "${PLUGINDIR}"
RDEPENDS:${PN} = "hds-dab-sdr"

pkg_prerm:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
# OE ruleaza scriptul cu set -e; procesul poate lipsi sau se poate inchide intre cele doua comenzi.
if pidof hds-dab-sdr >/dev/null 2>&1; then
    killall hds-dab-sdr 2>/dev/null || :
fi
exit 0
}

pkg_postrm:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
case "$1" in
    upgrade) exit 0 ;;
esac
rm -rf /usr/lib/enigma2/python/Plugins/Extensions/DabTerestru /etc/enigma2/dab_terestru /tmp/hdsatelit/dab_terestru || :
exit 0
}
