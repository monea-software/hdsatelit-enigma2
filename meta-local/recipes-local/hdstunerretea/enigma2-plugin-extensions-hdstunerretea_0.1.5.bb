# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# TRP1112A (11.12.2026, cerut de Eduard 21:36): pluginul tunerului din retea, in feedul si in imaginile TUTUROR receptoarelor.
# Fara el, HD Satelit OS / Windows / Linux nu pot folosi tunerele receptorului prin retea (portul 8001, imperechere cu PIN).
# Pana acum se instala numai de pe PC (receptor/tuner-retea/construieste_ipk.py, pachetul de mana); de la 0.8.1 vine din feed
# ca orice alt pachet: `opkg install enigma2-plugin-extensions-hdstunerretea`, iar imaginile il au deja (hdsatelit-base.bbappend).
# Pachetul de mana si acesta au acelasi nume, deci opkg le vede ca versiuni ale aceluiasi pachet.
#
# Sursa e in files/ (copie a lui receptor/tuner-retea/receptor/usr/lib/enigma2/python/Plugins/Extensions/HdsTunerRetea din
# depozitul de unelte: reteta trebuie sa fie intreaga in oe-build, fiindca stratul se arhiveaza numai de acolo). Proba
# receptor/tuner-retea/probe/proba_reteta_feed.py pica daca cele doua copii difera sau versiunea retetei nu e cea din protocol.py.
# Pe memoria mica (DM500HD nand-mica) iese odata cu enigma2-plugin-extensions-* (hds-nand-mica-dm500hd.txt) si se ia din feed.
SUMMARY = "Tunerele receptorului folosite de pe PC, prin retea (HD Satelit)"
DESCRIPTION = "Server de tuner prin retea pe portul 8001: PC-ul (HD Satelit OS, Windows, Linux) se imperecheaza cu PIN si \
foloseste tunerele receptorului. Se opreste singur la oprirea enigma2; un fisier /etc/enigma2/hdstunerretea.dezactivat il opreste."
HOMEPAGE = "https://hdsatelit.com"
SECTION = "extra"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "0.1.5"
# r1 (NEU1212A 15.12): 0.1.5 a TRD1212A + .pyc-urile PYC1412A (r2.pyc1512a pe 0.1.4).
PR = "r1.pyc1512a.trd1212a"
PR:append = ".dab1212a1.trp1312a1"

SRC_URI = " \
    file://__init__.py file://clienti.py file://contor8001.py file://diseqc.py file://dvb.py \
    file://ecran.py file://flux8001.py file://jurnal.py file://legatura_e2.py file://plugin.py \
    file://protocol.py file://server.py file://texte.py file://tuner.py file://unelte.py \
"
S = "${UNPACKDIR}"

INHIBIT_DEFAULT_DEPS = "1"
# 12.12 coord: PACKAGE_ARCH = "all" fara inherit allarch facea manifestul sstate de negasit la do_rootfs (canarul 0.8.1 sf8008)
inherit allarch
do_configure[noexec] = "1"
do_compile[noexec] = "1"

PLUGINDIR = "${libdir}/enigma2/python/Plugins/Extensions/HdsTunerRetea"

do_install() {
    install -d ${D}${PLUGINDIR}
    for f in ${S}/*.py; do
        [ "$(basename $f)" = hds-pyc-pornire.py ] && continue
        install -m 0644 $f ${D}${PLUGINDIR}/
    done
}

# PYC1412A (14.12.2026): .pyc-urile se fac aici (hds-pyc-pornire.py din enigma2-hdsatelit, ca la enigma2), nu la primul
# import pe receptor (canarul 0.8.1: pluginul fara niciun .pyc, 15 module, ~15 s in prima bataie pe Zgemma .133). Python-ul nativ e cel al imaginii (3.14).
inherit python3native
FILESEXTRAPATHS:prepend := "${THISDIR}/../enigma2-hdsatelit/files:"
SRC_URI += " file://hds-pyc-pornire.py"
do_install:append() {
    ${PYTHON} ${UNPACKDIR}/hds-pyc-pornire.py ${D} ${PLUGINDIR} ${SOURCE_DATE_EPOCH_FALLBACK} ${PYTHON_BASEVERSION}
}

# socket, select, struct, array: nucleul; hmac si hashlib: crypt; json si threading: pachete proprii
RDEPENDS:${PN} = "python3-core python3-json python3-threading python3-crypt python3-misc python3-io python3-netclient"

# gzip, ca celelalte retete ale noastre din feed: opkg-urile vechi nu despacheteaza zstd
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

PACKAGES = "${PN}"
FILES:${PN} = "${PLUGINDIR}"

pkg_postinst:${PN}() {
#!/bin/sh
# Nimic la construirea imaginii; pe receptor: dosarul cheilor (pluginul si-l face si singur) si pluginul pornit iar
[ -n "$D" ] && exit 0
mkdir -p /etc/enigma2/hdstunerretea
chmod 700 /etc/enigma2/hdstunerretea
rm -f /etc/enigma2/hdstunerretea.dezactivat
exit 0
}

# Serverul din enigma2 vede fisierul in cel mult 1 s: opreste motorul, da tunerele inapoi si scrie /tmp/hdstunerretea.oprit
pkg_prerm:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
if pidof enigma2 > /dev/null 2>&1; then
    rm -f /tmp/hdstunerretea.oprit || :
    if touch /tmp/hdstunerretea.opreste; then
        i=0
        while [ $i -lt 5 ]; do
            [ -f /tmp/hdstunerretea.oprit ] && break
            sleep 1 || :
            i=$((i + 1))
        done
    fi
fi
exit 0
}

pkg_postrm:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
DOSAR=/usr/lib/enigma2/python/Plugins/Extensions/HdsTunerRetea
case "$1" in
    remove|purge)
        rm -rf "$DOSAR" /etc/enigma2/hdstunerretea /etc/enigma2/hdstunerretea.dezactivat || :
        if [ -f /etc/enigma2/settings ] && grep -q '^config\.plugins\.hdstunerretea\.' /etc/enigma2/settings; then
            sed -i '/^config\.plugins\.hdstunerretea\./d' /etc/enigma2/settings || :
        fi
        rm -f /tmp/hdstunerretea.opreste /tmp/hdstunerretea.oprit || :
        ;;
    upgrade)
        if [ -d "$DOSAR" ]; then
            find "$DOSAR" -name '*.pyc' -exec rm -f {} \; 2>/dev/null || :
            rm -rf "$DOSAR/__pycache__" || :
        fi
        ;;
esac
exit 0
}
