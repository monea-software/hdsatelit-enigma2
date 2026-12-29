FILESEXTRAPATHS:prepend := "${THISDIR}/../hds-acces/files:"
SRC_URI:append = " file://hds-acces-migrare.py"
RDEPENDS:${PN}:append = " python3-core python3-crypt"

# REMOVED FROM THE FEED (26.10.2026): OSCam Modern is abandoned upstream (last change 06.06.2018, on OSCam trunk 11401)
# and is built here with a 32-bit time_t (wrong time after 19.01.2038). Its successor in the feed is
# enigma2-plugin-softcams-oscam-smod (recipes-acces/oscam-smod: the same modern web interface and card auto-configuration
# on a newer OSCam trunk, 64-bit time). oscam_actualizare.py no longer builds this recipe (key "scos" in PACHETE) and
# "publica ... --scoate oscam-modern" takes the package and its source archive off the channels; receivers that
# installed it keep it. The recipe stays, for the record.
#
# OSCam Modern: OSCam with the "modern" web interface (Gorgone), from the public source on the OSCam project server
# (git.streamboard.tv/common/oscam-modern, the git copy of svn oscam-addons/modern). A separate module, installed next to
# OSCam and OSCam-emu if wanted.
#
# Built complete: every option that config.sh of this source knows is enabled (every protocol, reader, card reader and
# add-on), except the two that need ST's closed library (CARDREADER_STAPI, CARDREADER_STAPI5: no such library exists for
# this processor). PC/SC and the USB SmartReader stay off, as in the OSCam packages of the feed (no pcsc-lite or libusb
# on the receiver).
#
# Changes to the upstream source, none to what the program does:
# - cmake-4.patch: two lines of CMakeLists.txt, so that cmake 4 builds it (CMP0005 OLD is gone from cmake);
# - csctapi/cardlist.h (the card recognition table) is passed through cardlist_fara_chei.py, which empties the boxkey
#   fields that hold bytes; those fields are never used by the program (it copies them only when the rsakey of the
#   entry is not "0", and every such rsakey is "0"), so the program works exactly as built from the upstream file.
# No configuration file, key file or account of any kind is installed.
#
# construieste-pluginuri-externe.sh (--reteta) can override SRCREV, PV and PR through a configuration file read with
# bitbake -R; PV is <version from globals.h without "-stable_svn">.<svn revision of oscam-addons/modern>.

SUMMARY = "OSCam Modern ${OSCAM_MODERN_BAZA} r${OSCAM_MODERN_REV}"
DESCRIPTION = "License: GPL-3.0, text in /usr/share/licenses/${PN}/COPYING.\n\
Built from the upstream source: ${OSCAM_GIT} revision ${SRCREV} (svn oscam-addons/modern r${OSCAM_MODERN_REV}), \
with every option of its config.sh except the ST library card readers. The card recognition table is kept without \
boxkey bytes (never used by the program).\n\
Source archive: ${CAMNAME}-${OSCAM_MODERN_BAZA}-${OSCAM_MODERN_REV}.tar.gz, next to this package in the feed.\n\
No configuration, keys or accounts included: put your own configuration in /etc/tuxbox/config/${CAMNAME}/."
HOMEPAGE = "https://git.streamboard.tv/common/oscam-modern"
MAINTAINER = "OSCam project <https://git.streamboard.tv/common/oscam-modern>"
SECTION = "softcams"
LICENSE = "GPL-3.0-or-later"
LIC_FILES_CHKSUM = "file://COPYING;md5=d32239bcb673463ab874e80d47fae504"

CAMNAME = "oscam-modern"
OSCAM_GIT = "https://git.streamboard.tv/common/oscam-modern.git"
SRC_URI = "git://git.streamboard.tv/common/oscam-modern.git;protocol=https;branch=master \
           file://cmake-4.patch \
           file://softcam.init \
           file://cardlist_fara_chei.py \
           "
# svn oscam-addons/modern r1532 (default; construieste-pluginuri-externe.sh gives the newest revision)
SRCREV = "0210e011ccac00300c373d145995a1907572f4fe"
PV = "1.20.1532"
# NEU1212A: r3, migrarea oem1212a-strat (hds-acces-migrare) schimba continutul pachetului
PR = "r3"
OSCAM_MODERN_BAZA = "${@'.'.join(d.getVar('PV').split('.')[:-1])}"
OSCAM_MODERN_REV = "${@d.getVar('PV').split('.')[-1]}"

PACKAGE_ARCH = "${TUNE_PKGARCH}"

DEPENDS = "openssl"
RDEPENDS:${PN} = "softcam-support"

inherit cmake

# card readers that need ST's closed library (liboscam_stapi.a / liboscam_stapi5.a), which does not exist here
OSCAM_MODERN_OPRITE = "CARDREADER_STAPI CARDREADER_STAPI5"

# CMakeLists.txt asks for cmake 2.4; cmake 4 needs a minimum policy version. -std=gnu17, -fcommon and the -Wno-error
# switches keep the C rules this 2018 source was written for (gcc 10 made -fno-common the default, and oscam-config-null.h
# defines tmp_conf in a header; gcc 14 and newer make some of its warnings errors; C23 is the gcc 15 default); the code
# itself is not changed.
EXTRA_OECMAKE = " \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    -DCS_CONFDIR=/etc/tuxbox/config/${CAMNAME} \
    -DWITH_SSL=1 -DHAVE_LIBUSB=0 -DSTATIC_LIBUSB=0 -DHAVE_PCSC=0 \
    "
# The 2018 source takes time_t to be a long (about 50 printf/sscanf formats "%ld" for time_t, in the log, the web
# interface, the statistics and cw-cycle-check). With the 64-bit time_t of this build those formats would read the wrong
# arguments, so the program is built with the 32-bit time_t and off_t it was written for (glibc keeps both interfaces;
# no library this program uses takes a time_t). Like every 32-bit time program, it will count time wrongly after
# 19.01.2038; OSCam and OSCam-emu of the feed use 64-bit time.
GLIBC_64BIT_TIME_FLAGS = ""
TARGET_CFLAGS += "-std=gnu17 -fcommon -Wno-error=incompatible-pointer-types -Wno-error=implicit-function-declaration \
    -Wno-error=int-conversion -Wno-error=implicit-int -Wno-error=return-mismatch"

# the card recognition table without key bytes; the upstream file is kept in WORKDIR for the check after compiling
do_fara_chei() {
    cd ${S}
    python3 ${UNPACKDIR}/cardlist_fara_chei.py csctapi/cardlist.h --original ${WORKDIR}/cardlist.h.upstream \
        || bbfatal "cardlist.h: cardlist_fara_chei.py failed"
    [ -f ${WORKDIR}/cardlist.h.upstream ] || cp csctapi/cardlist.h ${WORKDIR}/cardlist.h.upstream
}
addtask fara_chei after do_patch before do_configure
do_fara_chei[dirs] = "${S}"

do_configure[vardeps] += "OSCAM_MODERN_OPRITE OSCAM_MODERN_BAZA OSCAM_MODERN_REV"
do_configure:prepend() {
    cd ${S}
    v=$(sed -n 's/^#define[[:space:]]*CS_VERSION[[:space:]]*"\([^"]*\)".*/\1/p' globals.h)
    case "$v" in
        "${OSCAM_MODERN_BAZA}"|"${OSCAM_MODERN_BAZA}"-*) ;;
        *) bbfatal "the source at ${SRCREV} is version '$v', the recipe expects '${OSCAM_MODERN_BAZA}'" ;;
    esac
    rev=$(git log -1 --pretty=%B | sed -n 's/^git-svn-id: .*\/modern@\([0-9][0-9]*\) .*$/\1/p')
    [ "$rev" = "${OSCAM_MODERN_REV}" ] || bbfatal "the source at ${SRCREV} is svn revision '$rev', the recipe expects '${OSCAM_MODERN_REV}'"
    for f in $(find ${S} -path '*/.git' -prune -o -type f \( -iname '*.key' -o -iname 'softcam.*' \) -print); do
        bbfatal "the source contains a key file ($f); nothing like that goes into this package"
    done
    python3 ${UNPACKDIR}/cardlist_fara_chei.py csctapi/cardlist.h | grep -q ', 0 key fields emptied$' \
        || bbfatal "csctapi/cardlist.h still has key bytes"
    for o in ${OSCAM_MODERN_OPRITE}; do
        ./config.sh --show-valid | grep -qx "$o" || bbfatal "config.sh no longer knows the option $o"
    done
    ./config.sh --enable all >/dev/null
    ./config.sh --disable ${OSCAM_MODERN_OPRITE} >/dev/null
    # config.sh --oscam-revision reads svnversion or a "trunk@" line; this tree is "modern@", so svnversion gives it
    mkdir -p ${WORKDIR}/svnversion-bin
    printf '#!/bin/sh\necho %s\n' "${OSCAM_MODERN_REV}" > ${WORKDIR}/svnversion-bin/svnversion
    chmod 0755 ${WORKDIR}/svnversion-bin/svnversion
    export PATH="${WORKDIR}/svnversion-bin:$PATH"
    [ "$(./config.sh --oscam-revision)" = "${OSCAM_MODERN_REV}" ] || bbfatal "config.sh --oscam-revision does not give ${OSCAM_MODERN_REV}"
    cd ${B}
}

do_compile:append() {
    cd ${S}
    ./config.sh --show-enabled | sed '/^$/d' | sort > ${B}/options-enabled.txt
    ./config.sh --show-valid | sed '/^$/d' | grep -vxF "$(printf '%s\n' ${OSCAM_MODERN_OPRITE})" | sort > ${B}/options-wanted.txt
    cmp -s ${B}/options-enabled.txt ${B}/options-wanted.txt || bbfatal "enabled options differ from the recipe: $(diff ${B}/options-wanted.txt ${B}/options-enabled.txt | tr '\n' ' ')"
    if grep -q -i 'softcam.key' ${B}/CMakeFiles/*.dir/link.txt 2>/dev/null; then
        bbfatal "the link command embeds a SoftCam.Key file"
    fi
    python3 ${UNPACKDIR}/cardlist_fara_chei.py --verifica ${WORKDIR}/cardlist.h.upstream ${B}/oscam \
        || bbfatal "the program holds byte strings of the upstream cardlist.h"
    cd ${B}
}

do_install() {
    install -d ${D}${libexecdir}/hdsatelit
    install -m 0755 ${UNPACKDIR}/hds-acces-migrare.py ${D}${libexecdir}/hdsatelit/hds-acces-migrare-${CAMNAME}.py
    install -d ${D}/usr/softcams
    install -m 0755 ${B}/oscam ${D}/usr/softcams/${CAMNAME}
    install -d ${D}${sysconfdir}/init.d
    sed -e 's|@CAM@|${CAMNAME}|g' -e 's|@TITLE@|OSCam Modern ${OSCAM_MODERN_BAZA} r${OSCAM_MODERN_REV}|g' ${UNPACKDIR}/softcam.init \
        > ${D}${sysconfdir}/init.d/softcam.${CAMNAME}
    chmod 0755 ${D}${sysconfdir}/init.d/softcam.${CAMNAME}
    install -d ${D}${sysconfdir}/tuxbox/config/${CAMNAME}
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/COPYING ${D}${datadir}/licenses/${PN}/COPYING
}

# gzip instead of the zstd default: the package is meant for any receiver with this processor, and older opkg
# versions do not unpack zstd
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

PACKAGES = "${PN}"
FILES:${PN} = " \
    ${libexecdir}/hdsatelit/hds-acces-migrare-${CAMNAME}.py \
    /usr/softcams/${CAMNAME} \
    ${sysconfdir}/init.d/softcam.${CAMNAME} \
    ${sysconfdir}/tuxbox/config/${CAMNAME} \
    ${datadir}/licenses/${PN} \
    "
INSANE_SKIP:${PN} += "already-stripped 32bit-time"

# Upgrading: the user's configuration is kept aside before the upgrade and put back after it (only files that are
# missing are put back; the copy is removed), as in the OSCam packages of the feed.
pkg_preinst:${PN}() {
#!/bin/sh
C="$D/etc/tuxbox/config/${CAMNAME}"
K="$D/etc/tuxbox/config/.${CAMNAME}-upgrade"
if [ "$1" = "upgrade" ] && [ -d "$C" ]; then
    rm -rf "$K"
    mkdir -p "$K" && cp -a "$C/." "$K/" 2>/dev/null || true
fi
exit 0
}

# Installing does not select the module: the user selects it in the module screen of the image. On an upgrade of the
# selected module, the new program is started again.
pkg_postinst:${PN}() {
#!/bin/sh
C="$D/etc/tuxbox/config/${CAMNAME}"
K="$D/etc/tuxbox/config/.${CAMNAME}-upgrade"
if [ -d "$K" ]; then
    mkdir -p "$C"
    for f in "$K"/* "$K"/.[!.]*; do
        [ -e "$f" ] || continue
        b=${f##*/}
        case "$b" in *-opkg.backup|*-opkg) continue ;; esac
        if [ ! -e "$C/$b" ]; then
            mv "$f" "$C/$b"
        fi
        if [ -e "$C/$b-opkg.backup" ]; then
            rm -f "$C/$b-opkg.backup"
        fi
    done
    rm -rf "$K"
fi
# Copy the legacy native set only when the private directory is empty.
H="$D${libexecdir}/hdsatelit/hds-acces-migrare-${CAMNAME}.py"
/usr/bin/python3 "$H" "$C" oscam "$D" || exit 1
[ -n "$D" ] && exit 0
if [ "$(readlink /etc/init.d/softcam 2>/dev/null)" = "softcam.${CAMNAME}" ]; then
    /etc/init.d/softcam.${CAMNAME} restart >/dev/null 2>&1 || true
fi
exit 0
}

# Removing stops the module; if it was the selected one, the selection goes back to softcam.None.
pkg_prerm:${PN}() {
#!/bin/sh
[ -n "$D" ] && exit 0
/etc/init.d/softcam.${CAMNAME} stop >/dev/null 2>&1 || true
if [ "$1" != "upgrade" ] && [ "$(readlink /etc/init.d/softcam 2>/dev/null)" = "softcam.${CAMNAME}" ]; then
    if [ -e /etc/init.d/softcam.None ]; then
        ln -sfn softcam.None /etc/init.d/softcam
    else
        rm -f /etc/init.d/softcam
    fi
fi
exit 0
}
