# OAWeather (https://github.com/oe-alliance/OAWeather, GPL-3.0-only): the weather plugin (overview, hourly details,
# favourite cities) plus the OAWeather source, converter and renderer that skins use to show the weather. Built from
# the upstream source for the external plugin feed; not part of any image. Asked for on the HD Satelit forum (Vu+
# Duo4K, 10.11.2026). Audit of exactly this revision:
# hdsatelit-unelte/receptor/imagine-hdsatelit/lucru-sesiune/oe-60/oaweather/AUDIT-OAWeather-2.4-git165.md
#
# The source is unchanged except files/oaweather-compat.patch (eight small changes for the image's Enigma2 and its
# Tools/Weatherinfo.py, Open-Meteo as the default weather service, and the moon rise and set computed on the receiver in
# the new hdsluna.py, since Open-Meteo gives none; each one listed at the top of the patch; probed on a 0.7.3 receiver on
# 11.11.2026; points 8-10 after the forum, 12.11.2026: the overview did not open by day, the plugin did not load with
# fallback.font, no moon times; point 11, 14.11.2026: a refresh interval of 0 asked for the weather without a pause, so
# the shortest interval is now 30 minutes; points 12-13, 15.11.2026: shorter debug lines, the error counter set back to 0
# after a good answer). The image's Tools/Weatherinfo.py (0.7.5) also answers the same place from memory for 10 minutes,
# whatever plugin asks and however often. The plugin has no network code of its own: everything goes through the image's
# Tools/Weatherinfo.py (in the image since 0.7.1), which asks Open-Meteo (no key) for every service the plugin offers.
#
# No RDEPENDS: the OE-Alliance recipe depends on enigma2-tools-weatherinfo, whose only file is Tools/Weatherinfo.py; the
# image has its own Tools/Weatherinfo.py in its Enigma2 package, so that package must never be installed next to it (it
# would replace the image's file). Everything else the plugin imports is in the image. No "enigma2" either: bitbake
# would build the whole image's Enigma2 for this package.
#
# Pinned: SRCREV, PV and PKGV name the same upstream revision (PKGV in the OE-Alliance form <tag>-git<commits>+<sha7>,
# naming) and do_configure checks it against the source. A newer upstream revision is a change of
# these three lines, a new audit and a new probe on a receiver; construieste-pluginuri-externe-60.sh can also give them
# through versiuni.conf (--reteta enigma2-plugin-extensions-oaweather <sha> <pv> <pkgv> <pr>).

# Display corrections are in files/oaweather-corectii-afisare.patch (OA4).
# The pinned source, upstream license, authors and settings stay unchanged.
SUMMARY = "OAWeather ${PKGV}"
DESCRIPTION = "Weather plugin: current weather, five-day forecast, hourly details, favourite cities (search by name), \
and the OAWeather source, converter and renderer used by skins that show the weather. The weather data comes from \
Open-Meteo (no account or key needed), the default service in the settings.\n\
License: GPL-3.0-only, text in /usr/share/licenses/${PN}/LICENSE.\n\
Built from the upstream source: ${HOMEPAGE} revision ${SRCREV}, with a small compatibility patch."
HOMEPAGE = "https://github.com/oe-alliance/OAWeather"
MAINTAINER = "OAWeather project <https://github.com/oe-alliance/OAWeather>"
SECTION = "extra"
LICENSE = "GPL-3.0-only"
LIC_FILES_CHKSUM = "file://LICENSE;md5=1ebbd3e34237af26da5dc08a4e440464"

SRC_URI = "git://github.com/oe-alliance/OAWeather.git;protocol=https;branch=main;destsuffix=oaweather \
           file://oaweather-compat.patch \
           file://oaweather-corectii-afisare.patch \
           file://oaweather-receiver-location.patch \
           "
# upstream main of 08.11.2026 (a fix for a crash in the detail view), checked with
# git ls-remote on 11.11.2026; tag 2.4 + 9 commits
SRCREV = "273f372e7fb9ea824bea53b425caad8a3c4768a4"
PV = "2.4+git165"
PKGV = "2.4-git165+273f372"
PR = "r9"

S = "${UNPACKDIR}/oaweather"
B = "${WORKDIR}/traduceri"

# PKGV already names the revision; package_setup_pkgv of package.bbclass would append the git revision again to a PKGV
# with "+".
python package_setup_pkgv() {
    pass
}

# Python, pictures and translations only: no compiler
INHIBIT_DEFAULT_DEPS = "1"
DEPENDS = "gettext-native"

# the external feed has one directory per processor (the receivers' opkg looks there), and construieste-pluginuri-
# externe-60.sh and oscam_actualizare.py take packages only from deploy/ipk/<processor>: not allarch
PACKAGE_ARCH = "${TUNE_PKGARCH}"

# the source is the revision the version names
do_configure() {
    cd ${S}
    n=$(git rev-list --count ${SRCREV})
    t=$(git describe --tags ${SRCREV} 2>/dev/null | sed -e 's/^ver//' -e 's/^v//' -e 's/^\([0-9].*\)-[^-]*-g[0-9a-f]*$/\1/')
    v="$t-git$n+$(echo ${SRCREV} | cut -c1-7)"
    [ "$v" = "${PKGV}" ] || bbfatal "the source at ${SRCREV} is version '$v', the recipe expects '${PKGV}'"
    # nothing of the OE-Alliance dependency may come in through the source
    [ ! -e ${S}/src/Tools ] || bbfatal "unexpected: the source has src/Tools (the image has its own Tools/Weatherinfo.py)"
}

# the translations, as the OE-Alliance recipe (po/<language>.po -> locale/<language>/LC_MESSAGES/OAWeather.mo)
do_compile() {
    rm -rf ${B}/locale
    for po in ${S}/po/*.po; do
        l=$(basename "$po" .po)
        install -d ${B}/locale/$l/LC_MESSAGES
        msgfmt -o ${B}/locale/$l/LC_MESSAGES/OAWeather.mo "$po" || bbfatal "msgfmt: $po"
    done
    n=$(ls ${S}/po/*.po | wc -l)
    [ "$n" -ge 20 ] || bbfatal "only $n languages in po/"
}

E2PY = "${libdir}/enigma2/python"
PLUGINDIR = "${E2PY}/Plugins/Extensions/OAWeather"

do_install() {
    install -d ${D}${E2PY}
    # src/ holds Components/{Converter,Renderer,Sources}/OAWeather* and Plugins/Extensions/OAWeather; cp -r, not cp -a:
    # the files must belong to root in the package
    cp -r ${S}/src/. ${D}${E2PY}/
    cp -r ${B}/locale ${D}${PLUGINDIR}/locale
    find ${D}${E2PY} -type d -exec chmod 0755 {} +
    find ${D}${E2PY} -type f -exec chmod 0644 {} +
    [ -z "$(find ${D}${E2PY} ! -type f ! -type d)" ] || bbfatal "links or special files in the source"
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/LICENSE ${D}${datadir}/licenses/${PN}/LICENSE
}

# gzip instead of the zstd default: older opkg versions do not unpack zstd (as the other recipes of this layer)
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

PACKAGES = "${PN}"
# The external feed already shipped r8 with these relations. Only the optional
# alias shares a path with the plugin. The image keeps its own weather source.
RREPLACES:${PN} = "enigma2-hdsatelit-oaweather-compat"
RCONFLICTS:${PN} = "enigma2-hdsatelit-oaweather-compat"

FILES:${PN} = "${PLUGINDIR} ${E2PY}/Components/Converter/OAWeather.py ${E2PY}/Components/Renderer/OAWeatherPixmap.py \
               ${E2PY}/Components/Sources/OAWeather.py ${datadir}/licenses/${PN}"

# Removing (not upgrading): what Python and the plugin leave behind. The favourite cities and the weather cache in
# /etc/enigma2, the plugin directory with its bytecode, and the bytecode of the three Components files (the image's
# Python writes OAWeather.pyc next to OAWeather.py, seen on the receiver; __pycache__ too, for other setups). The
# config.plugins.OAWeather.* lines in /etc/enigma2/settings stay (Enigma2 rewrites that file from memory).
pkg_postrm:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
case "$1" in
    remove|purge) ;;
    *) exit 0 ;;
esac
rm -rf /usr/lib/enigma2/python/Plugins/Extensions/OAWeather
rm -f /etc/enigma2/oaweather_fav.dat /etc/enigma2/OAWeather.dat
for d in Converter Renderer Sources; do
    rm -f /usr/lib/enigma2/python/Components/$d/OAWeather.pyc \
          /usr/lib/enigma2/python/Components/$d/OAWeatherPixmap.pyc \
          /usr/lib/enigma2/python/Components/$d/__pycache__/OAWeather.*.pyc \
          /usr/lib/enigma2/python/Components/$d/__pycache__/OAWeatherPixmap.*.pyc
done
exit 0
}
