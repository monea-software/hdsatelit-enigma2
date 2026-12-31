# ArchivCZSK (https://github.com/archivczsk/archivczsk, GPL-2.0, authors: skyjet18, mx3L and the ArchivCZSK project):
# the Enigma2 plugin that plays the Czech and Slovak video archives through its addons (from its own addon repository,
# https://github.com/archivczsk/archivczsk-doplnky, downloaded by the plugin when the user opens it). Built from the
# upstream source for the external plugin feed; not part of any image. Asked for by Eduard on 15.12.2026 13:56-13:57
# (ACZ1512A): the plugin is open source, so it goes into our feed, improved, with the authors and the license kept.
# Study and probes: hdsatelit-unelte/receptor/imagine-hdsatelit/lucru-sesiune/paralel-1111b/runda-0013/STADIU-ACZ1512A.md
#
# The source is unchanged except the patches in files/ (each one says what and why at its top):
#   0001-hds-python3.patch: decode_string used unicode() (a NameError on Python 3; the image's Python 2 translator then
#     rewrote 9 files of the plugin on the receiver), the subservice seek called a seekToPts that does not exist, and
#     the regular expressions were plain strings (SyntaxWarning on every start on Python 3.12+);
#   0002-hds-actualizari-fara-firul-interfetei.patch: the addon checks, downloads and unzipping ran on the GUI thread
#     (join() and addon.update() from an eTimer: tens of seconds without a frame on a slow box, and the watchdog of the
#     image stops a GUI that does not answer for 120 s); now on worker threads, the GUI thread only polls every 200 ms.
#     ArchivCZSK itself is not replaced any more by the upstream ipk (that build has none of these fixes): this feed
#     brings its new versions with opkg upgrade. The addons are still updated from their repository.
#   0003-hds-poster-jurnal.patch: the poster handler called self.debug, which does not exist (AttributeError in the image
#     callback when the list moves faster than the posters come, seen on the receiver with iVysilani);
#   0004-hds-limba-romana.patch: locale/ro.po, the 441 texts of the plugin in Romanian (translated and checked for this
#     feed: every placeholder kept, msgfmt -c clean); the plugin picks it when the receiver is in Romanian.
#   0005-hds-arhivele-publice-intai.patch: Eduard 15.12.2026 15:32: at first only the public and free TV archives
#     (settings.py PUBLIC_ADDONS: iVysilani, STVR, TA3, TV Noe, TV Lux, Markiza, JOJ, Nova, Prima+, Seznam, MTR, tvcom,
#     Aktualne, iDNES, Autosalon, with the tools they need) are offered for download and listed (all addons, the user's
#     categories, the addon manager, the search); every other addon (paid services, binaries without source code,
#     tools.player.*) with "Show all addons" in the main settings (default No; the list is shown again at once when it
#     changes); Romanian in the language choice. Probed on .121: 18 addons offered instead of 36, downloaded on the
#     worker threads with no stop of the GUI thread over 0.5 s, the list without YouTube; with "Show all addons" = Yes
#     YouTube listed and 33 more addons offered;
#   0006-hds-romana-noutati.patch: "Changelog" = "Noutăți" (the yellow button text fits).
#
# Left out of the package: engine/loader/_loader_{aarch64,armv7l,mips}.so, the loader of the encrypted addon modules
# (.pye). It is a binary without source in the upstream repository, so this GPL package cannot redistribute it; without
# it the plugin and all its addons work, except an addon whose code is encrypted (today only plugin.video.antiktv,
# atk_client.pye), which shows the plugin's own message "Cannot load encrypted-module loader". The upstream ipk keeps it.
# The binaries of the addons (tools.player.* with exteplayer3/ffmpeg, tools.cenc) are not in this package either: the
# plugin downloads them from the addon repository when the user installs those addons, as with the upstream ipk.
#
# Pinned: SRCREV, PV and PKGV name the same upstream revision; do_configure checks the version in src/version.py.
# PKGV sorts after the upstream "4.0.1" (opkg: "+" is after the end of the string), so a receiver with the upstream
# 4.0.1 gets this one with opkg upgrade. A newer upstream revision is a change of these lines and a new probe.
SUMMARY = "ArchivCZSK ${PKGV}"
DESCRIPTION = "Plays the Czech and Slovak video archives (the public TV archives and more) through addons that the \
plugin downloads from its addon repository.\n\
License: GPL-2.0, text in /usr/share/licenses/${PN}/LICENSE.\n\
Built from the upstream source: ${HOMEPAGE} revision ${SRCREV}, with compatibility patches."
HOMEPAGE = "https://github.com/archivczsk/archivczsk"
MAINTAINER = "ArchivCZSK project <https://github.com/archivczsk/archivczsk>"
SECTION = "extra"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://LICENSE;md5=ffa10f40b98be2c2bc9608f56827ed23"

SRC_URI = "git://github.com/archivczsk/archivczsk.git;protocol=https;branch=main;destsuffix=archivczsk \
           file://0001-hds-python3.patch \
           file://0002-hds-actualizari-fara-firul-interfetei.patch \
           file://0003-hds-poster-jurnal.patch \
           file://0004-hds-limba-romana.patch \
           file://0005-hds-arhivele-publice-intai.patch \
           file://0006-hds-romana-noutati.patch \
           "
# upstream main of 09.12.2026 (release 4.0.1, then "added agents data"), cloned on 15.12.2026
SRCREV = "2bc1ea6dcf26c0ef56c14b4376b4df74ee296d99"
PV = "4.0.1+git618"
PKGV = "4.0.1+hds1+2bc1ea6"
PR = "r0"

S = "${UNPACKDIR}/archivczsk"
B = "${WORKDIR}/traduceri"

# PKGV already names the revision (see the OAWeather recipe)
python package_setup_pkgv() {
    pass
}

# Python, pictures and translations only: no compiler
INHIBIT_DEFAULT_DEPS = "1"
DEPENDS = "gettext-native"

# one feed directory per processor (see the OAWeather recipe): not allarch
PACKAGE_ARCH = "${TUNE_PKGARCH}"

# what the upstream install_dependencies.sh installed with opkg after the installation (opkg update + install in the
# background, with the GUI running): here as dependencies of the package
RDEPENDS:${PN} = "curl rtmpdump python3-requests python3-pycryptodome python3-beautifulsoup4 python3-lxml \
                  python3-twisted-core python3-ctypes python3-html python3-json python3-xml python3-email \
                  python3-compression python3-codecs python3-netclient python3-netserver python3-pickle \
                  python3-crypt python3-threading python3-mime python3-unixadmin"

do_configure() {
    v=$(sed -n 's/^version = "\(.*\)"$/\1/p' ${S}/src/version.py)
    case "${PKGV}" in
        "$v"+*) ;;
        *) bbfatal "the source at ${SRCREV} is version '$v', the recipe expects '${PKGV}'" ;;
    esac
    [ -e ${S}/src/engine/loader/__init__.py ] || bbfatal "unexpected: no engine/loader in the source"
}

do_compile() {
    rm -rf ${B}/locale
    for po in ${S}/locale/*.po; do
        l=$(basename "$po" .po)
        install -d ${B}/locale/$l/LC_MESSAGES
        msgfmt -o ${B}/locale/$l/LC_MESSAGES/archivCZSK.mo "$po" || bbfatal "msgfmt: $po"
    done
}

E2PY = "${libdir}/enigma2/python"
PLUGINDIR = "${E2PY}/Plugins/Extensions/archivCZSK"

do_install() {
    install -d ${D}${PLUGINDIR} ${D}${E2PY}/Components/Converter
    # cp -r, not cp -a: the files must belong to root in the package
    cp -r ${S}/src/. ${D}${PLUGINDIR}/
    install -m 0644 ${S}/src/converter/ACZSKKodiToE2List.py ${D}${E2PY}/Components/Converter/ACZSKKodiToE2List.py
    rm -rf ${D}${PLUGINDIR}/converter
    # as the upstream build_ipk.sh: no data of a previous installation
    rm -rf ${D}${PLUGINDIR}/resources/data/*
    # the binary loader of the encrypted addon modules has no source: not in this package (see the top)
    rm -f ${D}${PLUGINDIR}/engine/loader/_loader_*.so
    # the pytest file of the bundled iso8601 library: never imported on the receiver, and its `import iso8601` from inside
    # iso8601/ is read by the image's Python 2 translator as an implicit relative import (seen on .121: the whole plugin
    # translated and imported again while running)
    rm -f ${D}${PLUGINDIR}/resources/libraries/iso8601/test_iso8601.py
    cp -r ${B}/locale/. ${D}${PLUGINDIR}/locale/
    find ${D}${E2PY} -type d -exec chmod 0755 {} +
    find ${D}${E2PY} -type f -exec chmod 0644 {} +
    chmod 0755 ${D}${PLUGINDIR}/script/*.sh
    [ -z "$(find ${D}${E2PY} ! -type f ! -type d)" ] || bbfatal "links or special files in the source"
    [ -z "$(find ${D}${E2PY} -name '*.so')" ] || bbfatal "a binary library would go into the package"
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/LICENSE ${D}${datadir}/licenses/${PN}/LICENSE
}

# gzip instead of the zstd default: older opkg versions do not unpack zstd (as the other recipes of this layer)
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

PACKAGES = "${PN}"
FILES:${PN} = "${PLUGINDIR} ${E2PY}/Components/Converter/ACZSKKodiToE2List.py ${datadir}/licenses/${PN}"

# The upstream control scripts (build/control), without install_dependencies.sh (RDEPENDS above): the bytecode of the
# previous version goes before the files are replaced, categories.xml is kept over an upgrade, and the first start
# after the installation shows the plugin's changelog.
pkg_preinst:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
if [ -d /usr/lib/enigma2/python/Plugins/Extensions/archivCZSK ] ; then
    find /usr/lib/enigma2/python/Plugins/Extensions/archivCZSK -name '*.pyc' -type f -delete
    find /usr/lib/enigma2/python/Plugins/Extensions/archivCZSK -name '*.pyo' -type f -delete
    find /usr/lib/enigma2/python/Plugins/Extensions/archivCZSK -name __pycache__ -type d | xargs rm -rf
fi
exit 0
}

pkg_prerm:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
mkdir -p /tmp/archivczsk
if [ -f /usr/lib/enigma2/python/Plugins/Extensions/archivCZSK/categories.xml ]; then
    cp /usr/lib/enigma2/python/Plugins/Extensions/archivCZSK/categories.xml /tmp/archivczsk/
fi
if [ -f /usr/lib/enigma2/python/Plugins/Extensions/archivCZSK/version.py ]; then
    grep version /usr/lib/enigma2/python/Plugins/Extensions/archivCZSK/version.py | cut -d \" -f2 > /tmp/archivczsk/last_version.txt
fi
exit 0
}

pkg_postinst:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
ARCHIVCZSK=/usr/lib/enigma2/python/Plugins/Extensions/archivCZSK
TMP=/tmp/archivczsk
if [ -f $TMP/categories.xml ] ; then
    cp $TMP/categories.xml $ARCHIVCZSK/resources/data/
fi
touch $ARCHIVCZSK/.first_start
rm -f $ARCHIVCZSK/engine/loader/.loader_status
if [ -f $TMP/last_version.txt ] ; then
    cat $TMP/last_version.txt > $ARCHIVCZSK/.first_start
fi
rm -rf $TMP
exit 0
}

pkg_postrm:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
if [ -d /usr/lib/enigma2/python/Plugins/Extensions/archivCZSK ] ; then
    find /usr/lib/enigma2/python/Plugins/Extensions/archivCZSK -name '*.pyc' -type f -delete
    find /usr/lib/enigma2/python/Plugins/Extensions/archivCZSK -name '*.pyo' -type f -delete
    find /usr/lib/enigma2/python/Plugins/Extensions/archivCZSK -name __pycache__ -type d | xargs rm -rf
fi
rm -f /usr/lib/enigma2/python/Components/Converter/ACZSKKodiToE2List.pyc \
      /usr/lib/enigma2/python/Components/Converter/__pycache__/ACZSKKodiToE2List.*.pyc
exit 0
}
