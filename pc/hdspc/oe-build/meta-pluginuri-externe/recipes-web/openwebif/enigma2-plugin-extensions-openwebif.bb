# OpenWebif, the browser interface for Enigma2 receivers, built from the upstream source
# (https://github.com/oe-alliance/OpenWebif) for the external plugin feed; not part of any image. Same build as the
# OE-Alliance recipe (cheetah-compile, setup.py for the translations, compileall -o2 -b), one package with the themes,
# plus a compatibility patch for images that lack what OpenWebif expects (files/openwebif-compat.patch, every change
# listed at its top) and the HTTP port chosen at installation (pkg_postinst below).
#
# construieste-pluginuri-externe.sh gives SRCREV, PV, PKGV and PR through versiuni.conf (bitbake -R), so a newer
# upstream revision needs no recipe change. PKGV has the OE-Alliance form <tag>-git<commits>+<sha7> (gittag.bbclass);
# do_configure checks it against the source.

MODULE = "OpenWebif"
OPENWEBIF_GIT = "https://github.com/oe-alliance/OpenWebif"

# The HTTP port is chosen on a fresh installation: the first port from OPENWEBIF_PORT_FIRST that nothing listens on
# and that is not in OPENWEBIF_PORTS_RESERVED. 80 is never taken (the image's own web interface may use it); 443 is
# HTTPS; 8001 and 8002 are the streaming ports of Enigma2; 8080 is where an image's web interface goes when 80 is taken;
# 8888 (the usual OSCam web port), 8889 and 8898 (local stream relays) are opened only while in use.
OPENWEBIF_PORT_FIRST = "8081"
OPENWEBIF_PORTS_RESERVED = "80 443 8001 8002 8080 8888 8889 8898"

SUMMARY = "OpenWebif ${PKGV}"
DESCRIPTION = "Browser interface for the receiver: channels, EPG, timers, recordings, remote control, streaming.\n\
HTTP port: ${OPENWEBIF_PORT_FIRST}, or the next free port, chosen at installation (never 80, left to the image's own web interface); the address is shown after installation and the port can be changed in the OpenWebif setup screen (plugin list, OpenWebif).\n\
License: GPL-3.0-or-later, text in /usr/share/licenses/${PN}/LICENSE.\n\
Built from the upstream source: ${OPENWEBIF_GIT} revision ${SRCREV}, with a compatibility patch (in the source archive).\n\
Source archive: ${MODULE}-${PKGV}.tar.gz, next to this package in the feed."
HOMEPAGE = "${OPENWEBIF_GIT}"
MAINTAINER = "OpenWebif project <${OPENWEBIF_GIT}>"
SECTION = "extra"
LICENSE = "GPL-3.0-or-later"
LIC_FILES_CHKSUM = "file://LICENSE;md5=1ebbd3e34237af26da5dc08a4e440464"

SRC_URI = "git://github.com/oe-alliance/${MODULE}.git;protocol=https;branch=main \
           file://setuptools-auto-discovery.patch \
           file://openwebif-compat.patch \
           file://hardware/viper4k_front.png \
           file://hardware/viper4kv20_front.png \
           file://hardware/viper4kv30_front.png \
           file://hardware/viper4kv40_front.png \
           file://hardware/sf8008_front.png \
           file://hardware/sf8008m_front.png \
           file://hardware/ustym4kpro_front.png \
           file://hardware/vusolo4k_front.png \
           file://hardware/vuuno4kse_front.png \
           file://hardware/vuduo4k_front.png \
           file://hardware/vusolose_front.png \
           file://hardware/vuduo4klite_front.png \
           file://hardware/vuultimo4k_front.png \
           file://hardware/vuzero4k_front.png \
           file://hardware/vuduo4kse_front.png \
           file://hardware/gbtrio4k_front.png \
           file://hardware/gbquad4kpro_front.png \
           file://hardware/protek4kx2_front.png \
           file://hardware/osmio4kplus_front.png \
           file://hardware/osmini4k_front.png \
           file://hardware/pulse4k_front.png \
           file://hardware/pulse4kmini_front.png \
           file://hardware/iziboxelite4k_front.png \
           file://hardware/zgemmah9combo_front.png \
           file://hardware/zgemmah9twinse_front.png \
           file://hardware/ax51_front.png \
           file://hardware/vuzero_front.png \
           file://hardware/dm900_front.png \
           file://hardware/dm920_front.png \
           file://hardware/novaler4kpro_front.png \
           file://hardware/novaler4kse_front.png \
           file://hardware/gbx34k_front.png \
           file://hardware/dual_front.png \
           file://hardware/zgemmah17combo_front.png \
           file://hardware/zgemmass_front.png \
           file://hardware/hitube4kplus_front.png \
           file://hardware/iziboxx4_front.png \
           file://hardware/sf4008_front.png \
           file://hardware/zgemmah92h_front.png \
           file://hardware/gbip4k_front.png \
           file://hardware/gbtrio4kpro_front.png \
           file://hardware/zgemmah92hse_front.png \
           file://hardware/gbquad4k_front.png \
           file://hardware/gbue4k_front.png \
           file://hardware/zgemmah11s_front.png \
           file://hardware/osmio4k_front.png \
           file://hardware/vuduo2_front.png \
           file://hardware/sx88v2_front.png \
           file://hardware/sx988_front.png \
           "
# upstream main of 18.10.2026 (default; construieste-pluginuri-externe.sh gives the newest revision)
SRCREV = "49eb4aa44a9892ad598cfd801be82a64ec9ae4a6"
PV = "2.4.0+git364"
PKGV = "2.4.0-git364+49eb4aa"
PR = "r1"

inherit setuptools3-openplugins gettext

# PKGV already names the revision (the OE-Alliance form above); package_setup_pkgv of package.bbclass would append the
# git revision again to a PKGV with "+" (2.4.0-git364+49eb4aa0+49eb4aa44a in the description and in pkgdata).
python package_setup_pkgv() {
    pass
}

DEPENDS += "python3-cheetah-native"

PACKAGE_ARCH = "${TUNE_PKGARCH}"

# the source is the revision the version names
do_configure:prepend() {
    cd ${S}
    n=$(git rev-list --count ${SRCREV})
    t=$(git describe --tags ${SRCREV} 2>/dev/null | sed -e 's/^ver//' -e 's/^v//' -e 's/^\([0-9].*\)-[^-]*-g[0-9a-f]*$/\1/')
    v="$t-git$n+$(echo ${SRCREV} | cut -c1-7)"
    [ "$v" = "${PKGV}" ] || bbfatal "the source at ${SRCREV} is version '$v', the recipe expects '${PKGV}'"
    cd ${B}
}

# as the OE-Alliance recipe: the Cheetah templates become Python modules
do_compile() {
    cheetah-compile -R --nobackup ${S}/plugin
}

PLUGINPATH = "${libdir}/enigma2/python/Plugins/Extensions/${MODULE}"
do_install:append() {
    install -d ${D}${PLUGINPATH}
    cp -r ${S}/plugin/* ${D}${PLUGINPATH}
    chmod -R a+rX ${D}${PLUGINPATH}
    # bytecode next to the sources (-b), as OE-Alliance does; sources, templates and catalogues stay in the source archive
    ${PYTHON} -m compileall -q -o2 -b -d ${PLUGINPATH} ${D}${PLUGINPATH}
    find ${D}${PLUGINPATH} -type f \( -name '*.py' -o -name '*.tmpl' -o -name '*.po' -o -name '*.pot' \) -delete
    find ${D}${PLUGINPATH} -depth -type d -name __pycache__ -exec rm -rf {} \;
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/LICENSE ${D}${datadir}/licenses/${PN}/LICENSE
    # the picture of each receiver in Box Info (Eduard, 05.11.2026): the real receiver redrawn in 3D, "E2" on its
    # display, one file per machine (files/hardware/, made with receptor/imagine-hdsatelit/unelte/poze_receptoare.py,
    # the same picture as on the receiver's page of the site); the name is the machinebuild of the model rules
    # (ax51, novaler4kpro, gbx34k, dual, zgemmass...), not the OE machine, because compat.boxImage asks for that first;
    # in a directory of its own, so no file of an image's package is replaced (compat.boxImage looks there after the
    # image's own hardware/<machine>_front.png); every picture of SRC_URI is installed
    install -d ${D}${OPENWEBIF_POZE}
    for f in ${UNPACKDIR}/hardware/*_front.png; do
        install -m 0644 "$f" ${D}${OPENWEBIF_POZE}/
    done
}

# gzip instead of the zstd default: older opkg versions do not unpack zstd
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

OPENWEBIF_POZE = "${datadir}/enigma2/hardware/openwebif"
PACKAGES = "${PN}"
FILES:${PN} = "${PLUGINPATH} ${datadir}/licenses/${PN} ${OPENWEBIF_POZE}"

# The OE-Alliance list without python3-ipaddress (in python3-core since Python 3.3) and without "enigma2" (images name
# their Enigma2 package differently); python3-ctypes for the login check of the compatibility patch.
RDEPENDS:${PN} = " \
    aio-grab \
    python3-cheetah \
    python3-compression \
    python3-ctypes \
    python3-json \
    python3-misc \
    python3-numbers \
    python3-pyopenssl \
    python3-pprint \
    python3-shell \
    python3-twisted-web \
    python3-unixadmin \
    "
# one package with what OE-Alliance splits (themes, translations, template sources)
RPROVIDES:${PN} = "${PN}-themes ${PN}-terminal ${PN}-webtv ${PN}-vxg"
RREPLACES:${PN} = "${PN}-themes ${PN}-terminal ${PN}-webtv ${PN}-vxg ${PN}-po ${PN}-src"
RCONFLICTS:${PN} = "${PN}-themes ${PN}-terminal ${PN}-webtv ${PN}-vxg ${PN}-po ${PN}-src"

INSANE_SKIP:${PN} += "build-deps"

# A fresh installation (not an upgrade) chooses the HTTP port in pkg_postinst.
pkg_preinst:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
if [ "$1" = "install" ]; then
    : > /tmp/.openwebif-fresh-install 2>/dev/null || true
else
    rm -f /tmp/.openwebif-fresh-install
fi
exit 0
}

# The port goes into /etc/enigma2/openwebif-port; OpenWebif puts it once into its settings at its next start
# (Enigma2 rewrites /etc/enigma2/settings from memory, so the settings file is not written here). A port already in the
# settings (an earlier installation) is kept.
pkg_postinst:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
M=/tmp/.openwebif-fresh-install
[ -e "$M" ] || exit 0
rm -f "$M"
ip=$(ip -4 addr show scope global 2>/dev/null | awk '/inet / { sub("/.*", "", $2); print $2; exit }')
[ -n "$ip" ] || ip="<receiver address>"
p=$(sed -n 's/^config\.OpenWebif\.port=\([0-9][0-9]*\)$/\1/p' /etc/enigma2/settings 2>/dev/null | head -n 1)
if [ -n "$p" ]; then
    echo "OpenWebif: http://$ip:$p/ after the next restart of the user interface (HTTP port $p, kept from the settings)."
    exit 0
fi
busy=" $(for f in /proc/net/tcp /proc/net/tcp6; do
    [ -r "$f" ] && awk 'NR > 1 && $4 == "0A" { n = split($2, a, ":"); print a[n] }' "$f"
done | while read h; do printf '%d ' "0x$h"; done)"
p=${OPENWEBIF_PORT_FIRST}
while [ "$p" -lt 65535 ]; do
    case " ${OPENWEBIF_PORTS_RESERVED} $busy " in
        *" $p "*) p=$((p + 1)) ;;
        *) break ;;
    esac
done
echo "$p" > /etc/enigma2/openwebif-port
echo "OpenWebif: http://$ip:$p/ after the next restart of the user interface (HTTP port $p, chosen at installation; port 80 stays with the image's own web interface; change it in the OpenWebif setup screen)."
exit 0
}

# Removing: the port file if it was never applied, and whatever OpenWebif left in its own directory.
pkg_postrm:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then
    rm -f /etc/enigma2/openwebif-port /tmp/.openwebif-fresh-install
    rm -rf ${PLUGINPATH}
fi
exit 0
}
