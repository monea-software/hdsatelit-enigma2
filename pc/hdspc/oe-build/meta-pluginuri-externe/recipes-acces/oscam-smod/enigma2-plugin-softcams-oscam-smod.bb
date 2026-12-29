FILESEXTRAPATHS:prepend := "${THISDIR}/../hds-acces/files:"
SRC_URI:append = " file://hds-acces-migrare.py"
RDEPENDS:${PN}:append = " python3-core python3-crypt"

# OSCam-SMOD (Schimmelreiter), from its public source (github.com/Schimmelreiter/oscam-smod): OSCam trunk with the
# "modern" web interface of Gorgone, oscam-emu and the card auto-configuration (WITH_CARDLIST). A separate module,
# installed next to OSCam and OSCam-emu if wanted; it follows OSCam Modern (svn oscam-addons/modern, last change
# 06.06.2018), which it contains, on a newer OSCam trunk.
#
# Built complete: every option that config.sh of this source knows is enabled (every protocol, reader, card reader and
# add-on), except the ones in OSCAM_SMOD_OPRITE, each with its reason in module-oprite.txt next to this recipe:
# WITH_SOFTCAM (it would link a SoftCam.Key file into the program; no key of any kind goes into a package),
# WITH_NEUTRINO (for receivers with the Neutrino interface, not Enigma2) and CARDREADER_STAPI / CARDREADER_STAPI5 (they
# need ST's closed library, which does not exist for this processor). PC/SC and the USB SmartReader stay off, as in the
# OSCam packages of the feed (no pcsc-lite or libusb on the receiver).
#
# Changes to the upstream source:
# - the directory files/ is removed before building (and is not in the source archive of the feed): sample
#   configuration, a server template, a list of constant control words (oscam.constcw) and an empty SoftCam.Key; the
#   build never reads it;
# - time64-formats.patch: printf/scanf formats of time values for the 64-bit time_t of this build (the same change
#   OSCam trunk made in 2025); without it those formats would read the wrong arguments.
# No key file, server list or account of any kind is installed; the install script makes a starting configuration
# only when there is none, without Stream Relay (since 12.11.2026).
#
# Version: CS_VERSION is "smod" (no number); the package is versioned on the git revision, like NCam in this feed:
# PV = 0+git<number of commits>, PKGV = PV+<sha7>. construieste-pluginuri-externe.sh (--reteta) gives SRCREV, PV, PKGV
# and PR through a configuration file read with bitbake -R, so a newer upstream revision needs no recipe change.

SUMMARY = "OSCam-SMOD softcam (OSCam with the modern web interface, emu and card auto-configuration)"
DESCRIPTION = "License: GPL-3.0, text in /usr/share/licenses/${PN}/COPYING.\n\
Built from the upstream source: ${OSCAM_SMOD_GIT} revision ${SRCREV}, with every option of its config.sh except \
SoftCam.Key linking, Neutrino and the ST library card readers. Successor of OSCam Modern (same modern web interface \
and card auto-configuration, newer OSCam trunk); OSCam Modern, if installed, stays as it is.\n\
Source archive: the oscam-smod-*.tar.gz file of this version, next to this package in the feed.\n\
The card auto-configuration has no keys built in; the emulator is built in without any SoftCam.Key.\n\
No keys, server lists or accounts included: put your own configuration in /etc/tuxbox/config/${CAMNAME}/. If there is none, installing makes a starting configuration: no keys, no servers, web interface on the local network."
HOMEPAGE = "https://github.com/Schimmelreiter/oscam-smod"
MAINTAINER = "Schimmelreiter <https://github.com/Schimmelreiter/oscam-smod>"
SECTION = "softcams"
LICENSE = "GPL-3.0-only"
LIC_FILES_CHKSUM = "file://COPYING;md5=d32239bcb673463ab874e80d47fae504"

CAMNAME = "oscam-smod"
FILESEXTRAPATHS:prepend := "${THISDIR}/../files:"
SRC_URI:append = " file://hds-cam-transition.py"
OSCAM_SMOD_TITLU = "OSCam-SMOD"
OSCAM_SMOD_GIT = "https://github.com/Schimmelreiter/oscam-smod.git"
SRC_URI = "git://github.com/Schimmelreiter/oscam-smod.git;protocol=https;branch=master \
           file://time64-formats.patch \
           file://softcam.init \
           "
# upstream master (default; construieste-pluginuri-externe.sh gives the newest revision)
SRCREV = "01bc9cdbdccee92b5a975e3549116a1519df162a"
PV = "0+git2389"
# NEU1212A: r6 (btr1212a) unit cu r5.btr1212f
PR = "r6.btr1212f"
# number of commits from PV (0+git<N>)
OSCAM_SMOD_N = "${@d.getVar('PV').split('+git')[-1]}"

PACKAGE_ARCH = "${TUNE_PKGARCH}"

DEPENDS = "openssl"
# python3-misc, not python3-subprocess: OE 6.0 has no such package, and in our images (compiled .pyc only) subprocess.pyc,
# used by hds-cam-transition.py, is packed in python3-misc.
RDEPENDS:${PN} = "softcam-support python3-core python3-fcntl python3-misc"

inherit cmake

do_install:append() {
    install -d ${D}${libexecdir}/hdsatelit
    install -m 0755 ${UNPACKDIR}/hds-cam-transition.py ${D}${libexecdir}/hdsatelit/hds-cam-transition-${CAMNAME}.py
}
FILES:${PN}:append = " ${libexecdir}/hdsatelit/hds-cam-transition-${CAMNAME}.py"

# the options left off, each with its reason in module-oprite.txt (oscam_actualizare.py compares that list with the
# configuration read from the program in the package)
OSCAM_SMOD_OPRITE = "WITH_SOFTCAM WITH_NEUTRINO CARDREADER_STAPI CARDREADER_STAPI5"

# CMakeLists.txt asks for cmake 2.8.12; cmake 4 needs a minimum policy version. -std=gnu17 keeps the C rules this 2023
# source was written for (C23 is the gcc 15 default); the code itself is not changed by it.
EXTRA_OECMAKE = " \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    -DCS_CONFDIR=/etc/tuxbox/config/${CAMNAME} \
    -DWITH_SSL=1 -DHAVE_LIBUSB=0 -DSTATIC_LIBUSB=0 -DHAVE_PCSC=0 \
    "
TARGET_CFLAGS += "-std=gnu17"

# files/ out of the tree (see the header); only HEAD left in the git checkout, so that config.sh --oscam-revision
# (git rev-list --count HEAD, git rev-list --all --max-count=1) gives exactly the revision being built
do_pregateste() {
    cd ${S}
    rm -rf files
    git checkout -q --detach
    for r in $(git for-each-ref --format='%(refname)'); do
        git update-ref -d "$r"
    done
}
addtask pregateste after do_patch before do_configure
do_pregateste[dirs] = "${S}"

do_configure[vardeps] += "OSCAM_SMOD_OPRITE OSCAM_SMOD_N"
do_configure:prepend() {
    cd ${S}
    v=$(sed -n 's/^#define[[:space:]]*CS_VERSION[[:space:]]*"\([^"]*\)".*/\1/p' globals.h)
    [ "$v" = "smod" ] || bbfatal "the source at ${SRCREV} has CS_VERSION '$v', the recipe expects 'smod'"
    grep -Eqx '[0-9]+' .trunk-svn || bbfatal ".trunk-svn does not hold an OSCam trunk revision"
    [ ! -e files ] || bbfatal "files/ is still in the source tree"
    for f in $(find ${S} -path '*/.git' -prune -o -type f \( -iname '*.key' -o -iname 'softcam.*' -o -iname '*constcw*' \
            -o -iname '*.cw' \) -print); do
        case "$f" in */module-constcw.c) continue ;; esac
        bbfatal "the source contains a key or control word file ($f); nothing like that goes into this package"
    done
    for o in ${OSCAM_SMOD_OPRITE}; do
        ./config.sh --show-valid | grep -qx "$o" || bbfatal "config.sh no longer knows the option $o"
    done
    ./config.sh --enable all >/dev/null
    ./config.sh --disable ${OSCAM_SMOD_OPRITE} >/dev/null
    want="git+${OSCAM_SMOD_N}+$(echo ${SRCREV} | cut -c1-7)+svn$(cat .trunk-svn)+emu$(./config.sh --emu-version)"
    [ "$(./config.sh --oscam-revision)" = "$want" ] \
        || bbfatal "config.sh --oscam-revision gives '$(./config.sh --oscam-revision)', the recipe expects '$want'"
    cd ${B}
}

do_compile:append() {
    cd ${S}
    ./config.sh --show-enabled | sed '/^$/d' | sort > ${B}/options-enabled.txt
    ./config.sh --show-valid | sed '/^$/d' | grep -vxF "$(printf '%s\n' ${OSCAM_SMOD_OPRITE})" | sort > ${B}/options-wanted.txt
    cmp -s ${B}/options-enabled.txt ${B}/options-wanted.txt || bbfatal "enabled options differ from the recipe: $(diff ${B}/options-wanted.txt ${B}/options-enabled.txt | tr '\n' ' ')"
    [ "$(./config.sh --enabled WITH_SOFTCAM)" = "N" ] || bbfatal "WITH_SOFTCAM must stay disabled (no key is linked into the program)"
    [ "$(./config.sh --enabled WITH_EMU)" = "Y" ] || bbfatal "WITH_EMU is not enabled"
    [ "$(./config.sh --enabled WITH_CARDLIST)" = "Y" ] || bbfatal "WITH_CARDLIST is not enabled"
    if grep -q -i 'softcam.key' ${B}/CMakeFiles/*.dir/link.txt 2>/dev/null; then
        bbfatal "the link command embeds a SoftCam.Key file"
    fi
    cd ${B}
}

do_install() {
    install -d ${D}${libexecdir}/hdsatelit
    install -m 0755 ${UNPACKDIR}/hds-acces-migrare.py ${D}${libexecdir}/hdsatelit/hds-acces-migrare-${CAMNAME}.py
    install -d ${D}/usr/softcams
    install -m 0755 ${B}/oscam ${D}/usr/softcams/${CAMNAME}
    install -d ${D}${sysconfdir}/init.d
    sed -e 's|@CAM@|${CAMNAME}|g' -e 's|@TITLE@|${OSCAM_SMOD_TITLU}|g' ${UNPACKDIR}/softcam.init \
        > ${D}${sysconfdir}/init.d/softcam.${CAMNAME}
    chmod 0755 ${D}${sysconfdir}/init.d/softcam.${CAMNAME}
    install -d ${D}${bindir}
    printf '%s\n' '#!/bin/sh' 'if [ "$#" -eq 0 ]; then' \
        'exec ${sysconfdir}/init.d/softcam.${CAMNAME} start' 'fi' \
        'exec /usr/softcams/${CAMNAME} "$@"' > ${D}${bindir}/${CAMNAME}
    chmod 0755 ${D}${bindir}/${CAMNAME}
    install -d ${D}${sysconfdir}/tuxbox/config/${CAMNAME}
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/COPYING ${D}${datadir}/licenses/${PN}/COPYING
    # information file for the image (module screen and web page): the version the module prints, the date of the
    # upstream commit, the date of this build and the package revision
    ts=
    if [ "$(git -c safe.directory='*' -C ${S} rev-parse HEAD 2>/dev/null)" = "${SRCREV}" ]; then
        ts=$(git -c safe.directory='*' -C ${S} log -1 --format=%ct HEAD)
    fi
    [ -n "$ts" ] || ts=$SOURCE_DATE_EPOCH
    ds=$(date -u -d "@$ts" +%Y-%m-%d 2>/dev/null)
    echo "$ds" | grep -Eq '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' || bbfatal "no date for the upstream revision ${SRCREV}"
    dc=$(date -u +%Y-%m-%d)
    v="git$(echo ${SRCREV} | cut -c1-7)"
    install -d ${D}${datadir}/hdsatelit/cam
    # (the lines of the file are indented: a line with only a closing brace would end the function for bitbake)
    cat > ${D}${datadir}/hdsatelit/cam/${CAMNAME}.json <<EOF
    {
      "modul": "${CAMNAME}",
      "pachet": "${PN}",
      "versiune": "$v",
      "revizie": "${PR}",
      "sursa": "${OSCAM_SMOD_GIT}",
      "comiterea": "${SRCREV}",
      "data_sursei": "$ds",
      "data_constructiei": "$dc"
    }
EOF
}

# gzip instead of the zstd default: the package is meant for any receiver with this processor, and older opkg
# versions do not unpack zstd
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

PACKAGES = "${PN}"
FILES:${PN} = " \
    ${libexecdir}/hdsatelit/hds-acces-migrare-${CAMNAME}.py \
    ${bindir}/${CAMNAME} \
    /usr/softcams/${CAMNAME} \
    ${sysconfdir}/init.d/softcam.${CAMNAME} \
    ${sysconfdir}/tuxbox/config/${CAMNAME} \
    ${datadir}/licenses/${PN} \
    ${datadir}/hdsatelit/cam/${CAMNAME}.json \
    "
INSANE_SKIP:${PN} += "already-stripped"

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
        # copies made by opkg itself (the old modified conffiles) are not user files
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
# The image copies the legacy native set only before any private configuration exists.
H="$D${libexecdir}/hdsatelit/hds-acces-migrare-${CAMNAME}.py"
/usr/bin/python3 "$H" "$C" oscam "$D" || exit 1
# Update (0.7.7, report 132786): the starting configuration made before 15.11.2026 has above [webif] a comment that names
# the two web interface keys without "=", and plugins that read the file line by line (OScamInfo, Levi45 MultiCam Manager)
# stop on it. Only that line, written by this package, is replaced, and only while the whole line is exactly as it was
# written; a copy of the file is kept next to it first (never overwritten). Readers, servers, accounts and every other line
# stay as they are; a link, a file with Windows line ends or an edited comment is left alone.
f="$C/oscam.conf"
v='# The web interface answers only from the local network. To add a password: http''user and http''pwd.'
n='# The web interface answers only from the local network. A user name and a password for it can be added in this section.'
if [ -f "$f" ] && [ ! -L "$f" ] && [ ! -e "$f.hds-backup-webif" ] && grep -qxF "$v" "$f" && tr -d '\r' < "$f" | cmp -s - "$f" \
    && cp -p "$f" "$f.hds-backup-webif"; then
    if awk -v v="$v" -v n="$n" '$0 == v { print n; next } { print }' "$f.hds-backup-webif" > "$f.hds-tmp" \
        && [ "$(wc -l < "$f.hds-tmp")" = "$(wc -l < "$f.hds-backup-webif")" ] && ! grep -qxF "$v" "$f.hds-tmp"; then
        cat "$f.hds-tmp" > "$f"
        # a write that did not come out whole: the file goes back as it was and the copy goes away (tried again next time)
        if ! cmp -s "$f" "$f.hds-tmp"; then
            cat "$f.hds-backup-webif" > "$f" && cmp -s "$f" "$f.hds-backup-webif" && rm -f "$f.hds-backup-webif"
        fi
    else
        # nothing changed (a last line without a line end, a check that failed): no copy left behind
        rm -f "$f.hds-backup-webif"
    fi
    rm -f "$f.hds-tmp"
fi
# First install (Eduard, 05.11.2026): a starting configuration, so the module works and its web interface opens, with
# no keys, no real servers (commented examples only) and no account except the local one dvbapi needs. Made here, not packaged: opkg never owns or
# replaces it and the package guard of oscam_actualizare.py still holds. A file that exists is never changed.
mkdir -p "$C"
if [ ! -e "$C/oscam.conf" ]; then
    cat > "$C/oscam.conf" <<'EOC'
# Starting configuration from the HD Satelit image, made at first install. No keys and no servers.
# It is yours to change: installing or updating the module does not overwrite it.
[global]
logfile = /tmp/${CAMNAME}.log
maxlogsize = 512
nice = -1
clientmaxidle = 120
waitforcards = 1
preferlocalcards = 1
lb_mode = 0

[dvbapi]
enabled = 1
au = 1
boxtype = dreambox
pmt_mode = 0
request_mode = 1
user = dvbapi

# The web interface answers only from the local network. A user name and a password for it can be added in this section.
[webif]
httpport = 8888
httpallowed = 127.0.0.1,192.168.0.0-192.168.255.255,10.0.0.0-10.255.255.255,172.16.0.0-172.31.255.255
EOC
    if [ ! -e "$C/oscam.user" ]; then
        cat > "$C/oscam.user" <<'EOC'
# The internal account through which the receiver (dvbapi) talks to the module. It is not a sharing account.
[account]
user = dvbapi
group = 1
au = 1
EOC
    fi
    if [ ! -e "$C/oscam.server" ]; then
        cat > "$C/oscam.server" <<'EOC'
# Your readers go here. Nothing in this file is active: to use an example, remove the # and put your own values.
#
# Example: your card, in the slot of the receiver
# [reader]
# label = my-card
# protocol = internal
# device = /dev/sci0
# detect = cd
# group = 1
#
# Example: a server of your own, in your network
# [reader]
# label = my-server
# protocol = cccam
# device = server.example.com,12000
# user = username
# password = password
# group = 1
EOC
    fi
    if [ ! -e "$C/oscam.dvbapi" ]; then
        cat > "$C/oscam.dvbapi" <<'EOC'
# Which CA systems the module tries first or leaves out. Nothing in this file is active.
#
# Example: try this one first
# P: CAID
#
# Example: leave this one out
# I: CAID
EOC
    fi
fi
# No Stream Relay from the image (12.11.2026): enigma2 descrambles every channel itself, on the TV and in the stream
# to the browser (SoftCSA for CSA-ALT). Nothing is added to the configuration; a [streamrelay] section that is already
# there (put by an older version of this package or by the user) is left as it is.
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
