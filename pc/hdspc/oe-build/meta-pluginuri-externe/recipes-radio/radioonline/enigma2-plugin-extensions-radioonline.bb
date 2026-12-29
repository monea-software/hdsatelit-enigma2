# Radio online: posturi de radio de pe internet, din directorul public Radio Browser (https://www.radio-browser.info: datele in
# domeniul public, API liber si fara cheie). Plugin din feedul Monea Software, nu din imagine. Numai Python, facut de noi.
#
# Sursa: depozitul imaginii, pluginuri-feed/RadioOnline (in afara lib/python/Plugins, deci nu intra in imagine). Comiterea o da
# cine construieste, ca la enigma2-hdsatelit:
#   construieste-pluginuri-externe-60.sh --reteta enigma2-plugin-extensions-radioonline <comiterea> - - r0
# Fara comitere data, fetch-ul cade cu zerourile de mai jos, ceea ce e bine: nu se construieste din greseala altceva.
# Publicarea: lucru-sesiune/oe-60/radio-online-070/publica_radio_online.py (nu e in PACHETE din oscam_actualizare.py: acolo sunt programele
# altora, urmarite si urcate zilnic; pluginul urca numai cand spune coordonatorul).
#
# Arhitectura: procesorul, nu „all”, ca Aglare si OpenWebif: feedul are un dosar pe procesor (acolo se uita opkg de pe receptor),
# iar construieste-pluginuri-externe-60.sh si oscam_actualizare.py iau pachetele numai din deploy/ipk/<procesor>.
# La dezinstalare nu ramane nimic: pkg_postrm sterge si __pycache__, favoritele si cache-ul, iar imaginea (Components/HdsLocuriLista.py)
# vede ca dosarul pluginului lipseste si scoate randul din lista de radio, buchetele si posturile din Favorite. Nimic in /etc/enigma2/settings.
# Fara RDEPENDS: tot ce importa pluginul e deja in imagine (test_radio_online.py), iar enigma2-hdsatelit ca dependenta ar construi toata imaginea.

SUMMARY = "Radio online ${PV}"
DESCRIPTION = "Posturi de radio de pe internet, din directorul public Radio Browser: dupa tara si gen, cautare, favorite, \
melodia cand postul o trimite, sigle, o pagina in browser in reteaua locala. Receptorul asculta direct fluxul public al fiecarui post. \
Numai pentru imaginea HD Satelit.\n\
Licenta: GPL-2.0-only. Datele posturilor: radio-browser.info, domeniu public."
HOMEPAGE = "https://moneasoftware.com"
SECTION = "extra"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"

SRC_URI = "git:///hds/hdsatelit-image;protocol=file;nobranch=1;destsuffix=imagine"
SRCREV = "0000000000000000000000000000000000000000"
PV = "0.2.5"
PR = "r0"
PR:append = ".dab1212a1.trp1312a1"

S = "${UNPACKDIR}/imagine/pluginuri-feed/RadioOnline"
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
        msgfmt --check-format -o ${B}/locale/$l/LC_MESSAGES/RadioOnline.mo "$po" || bbfatal "msgfmt: $po"
    done
    n=$(ls ${S}/po/*.po | wc -l)
    [ "$n" -ge 30 ] || bbfatal "only $n languages in po/"
}

PLUGINDIR = "${libdir}/enigma2/python/Plugins/Extensions/RadioOnline"

do_install() {
    install -d ${D}${PLUGINDIR}
    for f in __init__ adrese date director ecran ecran_filtre ecran_lista filtre locuri motor plugin releu sigle web; do
        install -m 0644 ${S}/$f.py ${D}${PLUGINDIR}/$f.py
    done
    install -m 0644 ${S}/plugin.png ${D}${PLUGINDIR}/plugin.png
    cp -r ${B}/locale ${D}${PLUGINDIR}/locale
    chmod -R u=rwX,go=rX ${D}${PLUGINDIR}/locale
}

# gzip instead of the zstd default: older opkg versions do not unpack zstd (as the other recipes of this layer)
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

PACKAGES = "${PN}"
FILES:${PN} = "${PLUGINDIR}"

pkg_postrm:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
case "$1" in
    upgrade) exit 0 ;;
esac
rm -rf /usr/lib/enigma2/python/Plugins/Extensions/RadioOnline /etc/enigma2/radio_online /tmp/radio-online || :
exit 0
}
