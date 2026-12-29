# YouTube (https://github.com/Taapat/enigma2-plugin-youtube, GPL-2.0, author Taapat): search and watch YouTube videos,
# playlists, subscriptions and the user's own account (sign-in with a code on youtube.com/activate), download to disk.
# Built from the upstream source for the external plugin feed; not part of any image. The best-known open source plugin
# on the LinuxSat file base (YouTube by Taapat, files #747/#749, and its derivatives CiefpYouTube #977 and YouTube Plus
# #1035); first in the list of other people's plugins for the external feed (TODO.md, 25.10.2026, 26.10 research).
# Inventory and decision: hdsatelit-unelte/receptor/imagine-hdsatelit/lucru-sesiune/paralel-1111b/runda-0013/STADIU-LSF.md
#
# Own recipe, not a bbappend of the OE-Alliance 6.0 one (meta-oe-alliance enigma2-plugin-extensions-youtube.bb, layer
# priority 7; this layer has 50, so this recipe wins): that recipe depends on "enigma2" (DEPENDS, and extra_depends of
# do_split_packages), which the distro masks (bitbake would build the image's Enigma2), runs setup.py with a distutils
# patch and installs an empty /etc/enigma2/YouTube.key template; undoing all of that in a bbappend is longer than this.
#
# r3, YTL5: list and Info downloads off the UI thread; expired finite movie recovery keeps player and position.
# The source is unchanged except files/youtube-imagine.patch (changes listed at its top: HTTPS checks kept on
# under Python 3; r2, 16.11.2026: two-stream videos (DASH MP4 picture + separate sound, 720p and 1080p) played on the
# image's own player through a small MPD in /tmp, with sound and seeking, and another player from the settings only
# when Enigma2 has it; on the image's player only MP4 formats (H.264, AAC), a live stream with its own sound first;
# r1, 15.11.2026: the list thumbnails downloaded on a background thread, not on the Enigma2 main thread, which stood
# still 10 s on a receiver). Before r2 two-stream videos went to ServiceApp when its directory existed (nothing
# played with a ServiceApp that failed to load) and DASH was skipped without it (360p at most).
# Note: upstream ships, in src/OAuth.py, the author's own Google API key and OAuth client of the plugin (obfuscated,
# public in the repository, the same in every build of this plugin); a person can put their own in
# /etc/enigma2/YouTube.key (API_KEY=, CLIENT_ID=, CLIENT_SECRET=). Nothing of it is a receiver or access key.
#
# Pinned: SRCREV, PV and PKGV name the same upstream revision (PKGV in the OE-Alliance form git<commits>+<sha7>, what
# its recipe gives with GITPKGV) and do_configure checks it against the source.

SUMMARY = "YouTube ${PKGV}"
DESCRIPTION = "YouTube on the receiver: search, most viewed and recent videos, playlists, channels, your subscriptions \
and liked videos after signing in, playback and download to disk. Live streams, and videos up to 1080p with sound on \
the receiver's own player.\n\
Author: Taapat. License: GPL-2.0-only, text in /usr/share/licenses/${PN}/LICENSE.\n\
Built from the upstream source: ${HOMEPAGE} revision ${SRCREV}, with a small compatibility patch."
HOMEPAGE = "https://github.com/Taapat/enigma2-plugin-youtube"
MAINTAINER = "Taapat <https://github.com/Taapat/enigma2-plugin-youtube>"
SECTION = "multimedia"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://COPYING.GPLv2;md5=b234ee4d69f5fce4486a80fdaf4a4263"

SRC_URI = "git://github.com/Taapat/enigma2-plugin-youtube.git;protocol=https;branch=master;destsuffix=youtube \
           file://youtube-imagine.patch \
           "
# upstream master of 11.03.2026, checked with git ls-remote on 14.11.2026; 1296 commits
SRCREV = "15a7fba89b63476177ac083b032ee499262f64fb"
PV = "0+git1296"
PKGV = "git1296+15a7fba"
PR = "r3"

S = "${UNPACKDIR}/youtube"
B = "${WORKDIR}/traduceri"

# PKGV already names the revision; package_setup_pkgv of package.bbclass would append the git revision again to a PKGV
# with "+" (as OpenWebif and OAWeather in this layer)
python package_setup_pkgv() {
    pass
}

# Python, pictures and translations only: no compiler
INHIBIT_DEFAULT_DEPS = "1"
DEPENDS = "gettext-native"

# what the plugin imports beyond the image's Enigma2 (the OE-Alliance recipe's list); no "enigma2": bitbake would build
# the whole image's Enigma2 for this package
RDEPENDS:${PN} = "python3-core python3-datetime python3-email python3-io python3-json"

# the external feed has one directory per processor (the receivers' opkg looks there), and the build scripts take
# packages only from deploy/ipk/<processor>: not allarch
PACKAGE_ARCH = "${TUNE_PKGARCH}"

# the source is the revision the version names
do_configure() {
    cd ${S}
    r=$(git rev-parse HEAD)
    [ "$r" = "${SRCREV}" ] || bbfatal "the source is at $r, the recipe pins ${SRCREV}"
    v="git$(git rev-list --count ${SRCREV})+$(echo ${SRCREV} | cut -c1-7)"
    [ "$v" = "${PKGV}" ] || bbfatal "the source at ${SRCREV} is version '$v', the recipe expects '${PKGV}'"
    grep -q 'def hds_player' ${S}/src/compat.py || bbfatal "youtube-imagine.patch not applied"
    grep -q 'class hds_requests' ${S}/src/compat.py || bbfatal "youtube-imagine.patch without asynchronous lists"
    grep -q 'def hdsRefreshTick' ${S}/src/YouTubeUi.py || bbfatal "youtube-imagine.patch without URL recovery"
    grep -q 'class hds_thumbnails' ${S}/src/compat.py || bbfatal "youtube-imagine.patch without the thumbnail thread"
    grep -q 'def hds_path' ${S}/src/compat.py || bbfatal "youtube-imagine.patch without the MPD of two-stream videos"
    ! grep -q 'hds_serviceapp' ${S}/src/YouTubeVideoUrl.py || bbfatal "youtube-imagine.patch still skips DASH on 4097"
}

# the translations, as the OE-Alliance recipe and setup.py (po/<language>.po -> locale/<language>/LC_MESSAGES/YouTube.mo)
do_compile() {
    rm -rf ${B}/locale
    for po in ${S}/po/*.po; do
        l=$(basename "$po" .po)
        install -d ${B}/locale/$l/LC_MESSAGES
        msgfmt -o ${B}/locale/$l/LC_MESSAGES/YouTube.mo "$po" || bbfatal "msgfmt: $po"
    done
    n=$(ls ${S}/po/*.po | wc -l)
    [ "$n" -ge 15 ] || bbfatal "only $n languages in po/"
}

E2PY = "${libdir}/enigma2/python"
PLUGINDIR = "${E2PY}/Plugins/Extensions/YouTube"

do_install() {
    install -d ${D}${PLUGINDIR}
    # src/ is the plugin directory (setup.py: package_dir Extensions.YouTube = src), .svg icons included (plugin.py takes
    # YouTube.svg on skins that ask for svg); cp -r, not cp -a: the files must belong to root in the package
    cp -r ${S}/src/. ${D}${PLUGINDIR}/
    cp -r ${B}/locale ${D}${PLUGINDIR}/locale
    find ${D}${PLUGINDIR} -type d -exec chmod 0755 {} +
    find ${D}${PLUGINDIR} -type f -exec chmod 0644 {} +
    [ -z "$(find ${D}${PLUGINDIR} ! -type f ! -type d)" ] || bbfatal "links or special files in the source"
    [ -f ${D}${PLUGINDIR}/plugin.py ] || bbfatal "no plugin.py in src/"
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/COPYING.GPLv2 ${D}${datadir}/licenses/${PN}/LICENSE
    printf '%s\nrevision %s\n' "${HOMEPAGE}" "${SRCREV}" > ${D}${datadir}/licenses/${PN}/SOURCE
    install -m 0644 ${UNPACKDIR}/youtube-imagine.patch ${D}${datadir}/licenses/${PN}/
}

# gzip instead of the zstd default: older opkg versions do not unpack zstd (as the other recipes of this layer)
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

PACKAGES = "${PN}"
FILES:${PN} = "${PLUGINDIR} ${datadir}/licenses/${PN}"

# Removing (not upgrading): the plugin directory with the bytecode Python wrote next to the sources. The
# config.plugins.YouTube.* lines in /etc/enigma2/settings stay (Enigma2 rewrites that file from memory); a
# YouTube.key the person wrote stays too.
pkg_postrm:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
case "$1" in
    remove|purge) ;;
    *) exit 0 ;;
esac
rm -rf /usr/lib/enigma2/python/Plugins/Extensions/YouTube
exit 0
}
