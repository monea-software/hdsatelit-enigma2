FILESEXTRAPATHS:prepend := "${THISDIR}/../hds-acces/files:"
SRC_URI:append = " file://hds-acces-migrare.py"
RDEPENDS:${PN}:append = " python3-core python3-crypt"

# OSCam, built unmodified from the upstream source (shared part of enigma2-plugin-softcams-oscam and
# enigma2-plugin-softcams-oscam-emu).
#
# Regula: modulele se compileaza COMPLETE, fara fisiere de chei. Every option config.sh offers is
# enabled (OSCAM_PORNITE below), except the ones in module-oprite.txt next to this file, each with its reason;
# unelte/oscam_actualizare.py reads the options compiled into the program in the package and refuses to publish it if
# any other one is missing.
#
# Each recipe sets: CAMNAME, OSCAM_TITLU, OSCAM_GIT (the public address shown in the description), SRC_URI, SRCREV,
# PV (upstream version with dots, for opkg ordering) and OSCAM_VERSIUNE (upstream version as OSCam prints it).
# construieste-pluginuri-externe.sh can override SRCREV, PV and OSCAM_VERSIUNE through a configuration file read with
# bitbake -R, so a newer upstream revision needs no recipe change.
#
# No key file or account of any kind is installed: the user puts his own files in the configuration directory. The
# install script makes the starting files (oscam.conf, oscam.user, oscam.server, oscam.dvbapi, SoftCam.Key, constant.cw) only
# when there is no configuration, with no keys, no lines and no servers (comments and commented examples only), without
# Stream Relay (since 12.11.2026).
#
# STU2112A (21.12.2026): one recipe for the image layer and for the external feed. It has the complete build of the feed
# (USB and PC/SC readers, WEBIF_WIKI) and the start script of the image, with hds-oscam-import.py: the readers of all places, the
# user's CCcam.cfg and oscam.fs included, go into a private copy, the user's own files are never changed. The importer replaces
# the change of the program that read CCcam.cfg and oscam.fs (files/cccam-cfg-oscam-fs.patch, only in OSCam-emu).
#
# Complete, as built by the author and OE-Alliance (Eduard, 13.11.2026 20:50): USB card readers (SmartReader, libusb),
# PC/SC card readers (pcsc-lite; the pcscd daemon and the ccid driver are suggested, needed only for such a reader) and
# the help of every setting in the web interface (WEBIF_WIKI, from the oscam.wiki submodule of the source, fetched with
# gitsm:// and put into the source archive). OSCam does not use libcurl (nothing in its source).
#
# The configuration directory (Eduard, 13.11.2026 20:43): the start script uses /etc/tuxbox/config/<module>/ when the
# user configured it there; otherwise the first original place with the user's files (/etc/tuxbox/config/,
# /etc/tuxbox/config/oscam/, /etc/tuxbox/config/oscam-emu/, /var/tuxbox/config/, /usr/local/etc/); otherwise ours, with
# the starting configuration. Nothing is moved or deleted; the log and the script output say which one was read.
#
# SoftCSA (image 0.7.4 and newer): enigma2 descrambles the CSA-ALT channels in software and takes their control words
# from OSCam by protocol 3. That needs WITH_EXTENDED_CW (in OSCAM_PORNITE), a source from OSCam 11907 on (do_configure
# checks it) and, in [dvbapi], pmt_mode = 6 and extended_cw_api = 1. The start script (files/softcam.init) sets those
# two keys only when the image says it has SoftCSA (/usr/share/hdsatelit/softcsa) and only in the starting
# configuration made below; pmt_mode = 6 on an image without SoftCSA would leave every channel scrambled.

SECTION = "softcams"
LICENSE = "GPL-3.0-only"
LIC_FILES_CHKSUM = "file://COPYING;md5=d32239bcb673463ab874e80d47fae504"

SRC_URI += "file://softcam.init file://softcam-r1.init file://hds-oscam-import.py"

PACKAGE_ARCH = "${TUNE_PKGARCH}"

# openssl for WITH_SSL; libdvbcsa for MODULE_STREAMRELAY (the receiver image already ships libdvbcsa1); libusb1 for the
# USB card readers (libusb-1.0-0 is in every image); pcsc-lite for the PC/SC card readers (libpcsclite1, from the
# external feed). The library packages come in by their shared library names.
DEPENDS = "openssl libdvbcsa libusb1 pcsc-lite"
RDEPENDS:${PN} = "softcam-support python3-core python3-crypt python3-json python3-io"
# a PC/SC card reader needs the pcscd daemon and the ccid driver as well; not installed for everybody (small receivers)
RSUGGESTS:${PN} = "pcsc-lite ccid"

inherit cmake

# Check IPv6 routes only inside the module. Leave system DNS unchanged.
SRC_URI += "file://hds-resolver-route.c"
OECMAKE_C_LINK_FLAGS:append = " ${B}/hds-resolver-route.o -Wl,--wrap=getaddrinfo"

SUMMARY = "${OSCAM_TITLU} ${OSCAM_VERSIUNE}"
# how the program was made from the upstream source (oscam-emu: one change, see its recipe)
OSCAM_SURSA ?= "Built unmodified from the upstream source"
DESCRIPTION = "License: GPL-3.0, text in /usr/share/licenses/${PN}/COPYING.\n\
${OSCAM_SURSA}: ${OSCAM_GIT} revision ${SRCREV}.\n\
Source archive: ${CAMNAME}-${OSCAM_VERSIUNE}.tar.gz, next to this package in the feed.\n\
Complete: every protocol, card system and card reader of the source (the slot of the receiver, serial readers, USB SmartReader, PC/SC readers: for these install pcsc-lite and ccid), and the help of every setting in the web interface.\n\
Configuration: /etc/tuxbox/config/${CAMNAME}/; if your own files are in /etc/tuxbox/config/, /etc/tuxbox/config/oscam/, /etc/tuxbox/config/oscam-emu/, /var/tuxbox/config/ or /usr/local/etc/, the module starts with them there (nothing is moved). No keys or accounts included. Installing adds only the files that are missing: oscam.conf, oscam.user, oscam.server, oscam.dvbapi, an empty SoftCam.Key and an empty constant.cw, each explained inside; no keys, no servers, web interface on the local network."
HOMEPAGE = "${OSCAM_GIT}"

# Options set with config.sh BEFORE cmake: CMakeLists.txt tests WITH_SOFTCAM (and MODULE_STREAMRELAY) before it
# applies -D options, so a -DWITH_SOFTCAM=0 would still link a SoftCam.Key file into the program. Everything not in
# this list is disabled.
#
# Complete build: every module and protocol the source offers, EXCEPT these, each for a stated reason:
#   - WITH_SOFTCAM (oscam-emu): would link a SoftCam.Key file into the program; no key of any kind goes into a package;
#   - WITH_SIGNING: signs the binary with a certificate and private key made at build time; not a module, and it would
#     make the build depend on a key created on the build machine;
#   - WITH_NEUTRINO: support for the Neutrino user interface instead of Enigma2 (it changes how dvbapi talks to the
#     receiver); not for this image;
#   - CARDREADER_STAPI / CARDREADER_STAPI5: need the closed ST chipset libraries, which do not exist for this
#     (HiSilicon) processor.
OSCAM_PORNITE = " \
    WEBIF WEBIF_LIVELOG WEBIF_JQUERY WEBIF_WIKI WITH_COMPRESS_WEBIF HAVE_DVBAPI WITH_EXTENDED_CW READ_SDT_CHARSETS \
    CS_ANTICASC WITH_DEBUG MODULE_MONITOR WITH_LB CS_CACHEEX CS_CACHEEX_AIO CW_CYCLE_CHECK LCDSUPPORT LEDSUPPORT \
    CLOCKFIX IPV6SUPPORT WITH_ARM_NEON \
    MODULE_CAMD33 MODULE_CAMD35 MODULE_CAMD35_TCP MODULE_NEWCAMD MODULE_CCCAM MODULE_CCCSHARE MODULE_GBOX \
    MODULE_RADEGAST MODULE_SCAM MODULE_SERIAL MODULE_CONSTCW MODULE_PANDORA MODULE_GHTTP MODULE_STREAMRELAY \
    READER_NAGRA READER_NAGRA_MERLIN READER_IRDETO READER_CONAX READER_CRYPTOWORKS READER_SECA READER_VIACCESS \
    READER_VIDEOGUARD READER_DRE READER_TONGFANG READER_BULCRYPT READER_GRIFFIN READER_DGCRYPT \
    CARDREADER_PHOENIX CARDREADER_INTERNAL CARDREADER_SC8IN1 CARDREADER_MP35 CARDREADER_SMARGO CARDREADER_DB2COM \
    CARDREADER_STINGER CARDREADER_DRECAS \
    "
OSCAM_PORNITE_EXTRA ?= ""

# build switches that are not config.sh options; dvbcsa comes from the sysroot (DEPENDS) for the stream relay
EXTRA_OECMAKE = " \
    -DCS_CONFDIR=/etc/tuxbox/config/${CAMNAME} \
    -DWITH_SSL=1 -DHAVE_LIBUSB=1 -DSTATIC_LIBUSB=0 -DHAVE_PCSC=1 -DHAVE_LIBDVBCSA=1 -DUSE_COMPRESS=0 \
    "

# The same CS_VERSION in every directory of the build. CMakeLists.txt defines CS_VERSION (config.sh --oscam-version)
# only after add_subdirectory(csctapi, minilzo, cscrypt), so those directories fall back to the CS_VERSION of
# globals.h. With CS_CACHEEX_AIO, struct s_reader holds aio_version[sizeof(CS_VERSION)]: when the two strings differ in
# length (oscam-emu: config.sh adds the emulator version, "-802"), the card reader code in csctapi sees the reader
# structure laid out differently from the rest of the program, reads reader->crdr as NULL and no reader starts
# ("Cannot open device", the emulator included). The header below gives every directory the value the main directory
# gets on the command line (the same text, so it is not a redefinition); do_compile checks that every file has it.
CFLAGS:append = " -include ${B}/hds-cs-version.h"

do_configure[vardeps] += "OSCAM_PORNITE OSCAM_PORNITE_EXTRA OSCAM_VERSIUNE"
do_configure:prepend() {
    cd ${S}
    v=$(./config.sh --oscam-version)
    [ "$v" = "${OSCAM_VERSIUNE}" ] || bbfatal "the source at ${SRCREV} is version '$v', the recipe expects '${OSCAM_VERSIUNE}'"
    printf '#define CS_VERSION "%s"\n' "$v" > ${B}/hds-cs-version.h
    ${CC} ${CPPFLAGS} ${CFLAGS} -c ${UNPACKDIR}/hds-resolver-route.c -o ${B}/hds-resolver-route.o
    for f in $(find ${S} -path '*/.git' -prune -o -type f -iname '*.key' -print); do
        bbfatal "the source contains a key file ($f); nothing like that goes into this package"
    done
    valide=" $(./config.sh --show-valid | tr '\n' ' ') "
    for o in ${OSCAM_PORNITE} ${OSCAM_PORNITE_EXTRA}; do
        case "$valide" in *" $o "*) ;; *) bbfatal "config.sh no longer knows the option $o" ;; esac
    done
    # SoftCSA (see the header): the CSA-ALT control words go to enigma2 by protocol 3 (ca_soft_csa, OSCam 11907 on)
    # WEBIF_WIKI: the help pages come from the wiki submodule (gitsm:// in SRC_URI); without them webif/Makefile stops
    [ -f wiki/pages/configuration/oscam.conf.md ] || bbfatal "the wiki submodule is missing (SRC_URI must be gitsm://)"
    grep -q 'ca_soft_csa' module-dvbapi.c \
        || bbfatal "the source at ${SRCREV} cannot hand CSA-ALT control words to enigma2 (OSCam 11907 or newer needed for SoftCSA)"
    ./config.sh --disable all >/dev/null
    ./config.sh --enable ${OSCAM_PORNITE} ${OSCAM_PORNITE_EXTRA} >/dev/null
    cd ${B}
}

do_compile:append() {
    cd ${S}
    ./config.sh --show-enabled | sort > ${B}/options-enabled.txt
    printf '%s\n' ${OSCAM_PORNITE} ${OSCAM_PORNITE_EXTRA} | sort > ${B}/options-wanted.txt
    cmp -s ${B}/options-enabled.txt ${B}/options-wanted.txt || bbfatal "enabled options differ from the recipe: $(diff ${B}/options-wanted.txt ${B}/options-enabled.txt | tr '\n' ' ')"
    if grep -q -i 'softcam.key' ${B}/CMakeFiles/oscam.dir/link.txt 2>/dev/null; then
        bbfatal "the link command embeds a SoftCam.Key file"
    fi
    # complete as at the author: the USB and PC/SC readers and the wiki pages really compiled in
    for f in -DWITH_LIBUSB=1 -DWITH_PCSC=1; do
        grep -q -- "$f" ${B}/compile_commands.json || bbfatal "built without $f (libusb or pcsc-lite not found by cmake)"
    done
    grep -q 'webif/pages_wiki.c' ${B}/compile_commands.json || bbfatal "webif/pages_wiki.c was not compiled (WEBIF_WIKI)"
    grep -qx "#define CS_VERSION \"${OSCAM_VERSIUNE}\"" ${B}/hds-cs-version.h || bbfatal "hds-cs-version.h does not hold ${OSCAM_VERSIUNE}"
    # every compiled file (csctapi, cscrypt and minilzo included) has the header (generator independent: the compile
    # commands cmake writes for the build)
    c=${B}/compile_commands.json
    [ -f "$c" ] || bbfatal "no compile_commands.json in ${B}: cannot check CS_VERSION in every directory"
    toate=$(grep -c '"command":' "$c")
    cu=$(grep '"command":' "$c" | grep -c 'hds-cs-version.h')
    sub=$(grep '"file":' "$c" | grep -c '/csctapi/')
    [ "$toate" -gt 0 ] && [ "$cu" = "$toate" ] && [ "$sub" -gt 0 ] || bbfatal "CS_VERSION header in $cu of $toate compiled files (csctapi: $sub)"
    cd ${B}
}

do_install() {
    install -d ${D}${libexecdir}/hdsatelit
    install -m 0755 ${UNPACKDIR}/hds-acces-migrare.py ${D}${libexecdir}/hdsatelit/hds-acces-migrare-${CAMNAME}.py
    install -m 0755 ${UNPACKDIR}/hds-oscam-import.py ${D}${libexecdir}/hdsatelit/hds-oscam-import-${CAMNAME}.py
    # the start on an interface older than 0.8.2 (see softcam.init)
    sed -e 's|@CAM@|${CAMNAME}|g' -e 's|@TITLE@|${OSCAM_TITLU} ${OSCAM_VERSIUNE}|g' ${UNPACKDIR}/softcam-r1.init \
        > ${D}${libexecdir}/hdsatelit/softcam-r1-${CAMNAME}.init
    chmod 0644 ${D}${libexecdir}/hdsatelit/softcam-r1-${CAMNAME}.init
    install -d ${D}/usr/softcams
    install -m 0755 ${B}/oscam ${D}/usr/softcams/${CAMNAME}
    install -d ${D}${sysconfdir}/init.d
    sed -e 's|@CAM@|${CAMNAME}|g' -e 's|@TITLE@|${OSCAM_TITLU} ${OSCAM_VERSIUNE}|g' -e 's|/usr/libexec/hdsatelit|${libexecdir}/hdsatelit|g' ${UNPACKDIR}/softcam.init \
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
    v="${OSCAM_VERSIUNE}"
    install -d ${D}${datadir}/hdsatelit/cam
    # (the lines of the file are indented: a line with only a closing brace would end the function for bitbake)
    cat > ${D}${datadir}/hdsatelit/cam/${CAMNAME}.json <<EOF
    {
      "modul": "${CAMNAME}",
      "pachet": "${PN}",
      "versiune": "$v",
      "revizie": "${PR}",
      "sursa": "${OSCAM_GIT}",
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
    ${libexecdir}/hdsatelit/hds-oscam-import-${CAMNAME}.py \
    ${libexecdir}/hdsatelit/softcam-r1-${CAMNAME}.init \
    ${sysconfdir}/init.d/softcam.${CAMNAME} \
    ${sysconfdir}/tuxbox/config/${CAMNAME} \
    ${datadir}/licenses/${PN} \
    ${datadir}/hdsatelit/cam/${CAMNAME}.json \
    "
INSANE_SKIP:${PN} += "already-stripped"

# Upgrading from a package that shipped configuration files as conffiles: opkg removes the files of the old package
# that the new one does not have, conffiles included, so the user's configuration is kept aside before the upgrade
# and put back after it (only files that are missing are put back; the copy is removed).
pkg_preinst:${PN}() {
#!/bin/sh
C="$D/etc/tuxbox/config/${CAMNAME}"
K="$D/etc/tuxbox/config/.${CAMNAME}-upgrade"
if [ "$1" = "upgrade" ] && [ -d "$C" ]; then
    rm -rf "$K"
    mkdir -p "$K" && cp -a "$C/." "$K/" 2>/dev/null || true
fi
# While another OSCam is the chosen module, the image keeps /etc/tuxbox/config/oscam as a link to its directory, for the
# plugins. Installed over the link, this module would get no configuration of its own and none at all once it is chosen.
[ -z "$D" ] && [ "$(readlink "$C")" = .hds-oscam-activ ] && rm -f "$C"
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
# Not on an interface older than 0.8.2: there the module starts as before, with the files where they are.
# S 8120 keeps only the compiled file.
if [ -n "$D" ] || [ -e /usr/lib/enigma2/python/Components/HdsDvbIoctl.py ] ||
        [ -e /usr/lib/enigma2/python/Components/HdsDvbIoctl.pyc ]; then
    H="$D${libexecdir}/hdsatelit/hds-acces-migrare-${CAMNAME}.py"
    /usr/bin/python3 "$H" "$C" oscam "$D" || exit 1
fi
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
# All of them only when there is no oscam.conf; each one only when it is missing: an existing file is never changed or replaced.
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
# This module also starts with your own files in /etc/tuxbox/config/, /etc/tuxbox/config/oscam/,
# /etc/tuxbox/config/oscam-emu/, /var/tuxbox/config/ or /usr/local/etc/ when they are there (nothing is moved).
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
#
# Example: a USB card reader (SmartReader); "Scan USB" in the web interface shows the device name
# [reader]
# label = my-usb-reader
# protocol = smartreader
# device = Serial:Reader 1
# group = 1
#
# Example: a PC/SC card reader (install pcsc-lite and ccid first)
# [reader]
# label = my-pcsc-reader
# protocol = pcsc
# device = 0
# group = 1
#
# Example: fixed control words from constant.cw (see that file)
# [reader]
# label = my-constant-cw
# protocol = constcw
# device = /etc/tuxbox/config/oscam/constant.cw   (the full path of constant.cw, next to this file)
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
    if [ ! -e "$C/SoftCam.Key" ] && [ ! -e "$C/softcam.key" ]; then
        cat > "$C/SoftCam.Key" <<'EOC'
; SoftCam.Key: keys for the emulator (OSCam-emu, OSCam-SMOD and other modules with an emulator). This file has no keys;
; OSCam without an emulator does not read it.
; One key per line: <type> <provider or service id> <key number> <key> ; comment
;   for example (not a real key):  F 12345678 00 0011223344556677 ; example only
; Lines starting with ; or # are comments. The emulator looks for SoftCam.Key in the configuration directory of the
; module, then in /etc/tuxbox/config/, /usr/keys/ and /var/keys/, and uses the first file that has keys; its log says
; which file it read. Put your own file in one of these places.
EOC
    fi
    if [ ! -e "$C/constant.cw" ]; then
        cat > "$C/constant.cw" <<'EOC'
# constant.cw: fixed control words, for a channel whose control words do not change. This file has no control words.
# It is read only by a reader with "protocol = constcw" whose device is this file (an example is in oscam.server).
# One channel per line: CAID:PROVID:SID:PMTPID:ECMPID:VPID:<16 bytes of the control word, in hex, separated by spaces>
#   for example (not a real control word):
#   # 0B00:000000:0001:0020:0030:0040:00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00
# Lines starting with # are comments.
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
