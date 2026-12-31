FILESEXTRAPATHS:prepend := "${THISDIR}/../hds-acces/files:${THISDIR}/../files:"
SRC_URI:append = " file://hds-acces-migrare.py"

# STU2112A (21.12.2026): one recipe for the image layer and for the external feed: the source and the changes of the feed (git11027),
# the start script, the transition helper, the resolver and the first copy of the native files of the image.
# NCam, built from the upstream public source (github.com/fairbird/NCam) with four small changes, as a softcam module next to
# OSCam and OSCam-emu in the external plugin feed. NCam is based on OSCam and oscam-emu; same build system (config.sh
# to choose the options, then cmake).
#
# Regula: modulele se compileaza COMPLETE, fara fisiere de chei. The options left off are listed
# with their reason in module-oprite.txt next to this recipe; unelte/oscam_actualizare.py reads the options compiled
# into the program in the package and refuses to publish it if any other one is missing.
#
# Everything the source offers is built, EXCEPT:
#   - WITH_SOFTCAM: this option links a SoftCam.Key file INTO the program. It stays OFF, so no key of any kind is part
#     of the package. The emulator (WITH_EMU) stays ON, exactly like OSCam-emu in this feed: the emulator is code, not
#     a key; with no SoftCam.Key it has no keys to use, and the user adds his own if he is allowed to.
#   - WITH_SIGNING: self-signs the binary with a certificate created at build time; off, to keep a clean reproducible
#     build (not a conditional-access feature).
#   - WITH_NEUTRINO: support for the Neutrino user interface (not Enigma2); off, irrelevant here.
#   - CARDREADER_STAPI / CARDREADER_STAPI5 / CARDREADER_GXAPI: need proprietary ST/GX chipset libraries that do not
#     exist for this (HiSilicon) receiver, so they cannot be built.
#   (13.11.2026, Eduard: the modules complete, no feature cut) libusb and PC/SC are ON, as in the author's own build
#   (.github/workflows/build.yml: USE_LIBUSB=1 USE_PCSC=1): SmartReader/Smargo readers on USB (libusb-1.0, already in
#   the image) and PC/SC readers (libpcsclite1 from the external feed; the pcscd daemon is only suggested, it is needed
#   only with a PC/SC reader). OE-Alliance builds NCam with both off.
# Built WITH libcurl, as the author builds it (Eduard, 13.11.2026 20:58: "Da, porneste-o"): the source then adds
# down_line() (lines read from pages at "http..." addresses written by the user in ncam.fs or CCcam.cfg, added as
# readers) and down_softcam() (a SoftCam.Key read from an "http..." address given as the device of an emulator reader).
# No address and no line is in the source or in this package; the starting ncam.fs has only a comment, with
# example.com. libcurl4 comes from the image or, where the image has none (Vu+ 4K, Solo SE), from the external feed.
#
# No key file, server list, account or sharing configuration is installed: the user puts his own files in the
# configuration directory; the install script makes a starting configuration only when there is none, without Stream
# Relay (since 12.11.2026). The build stops if any
# *.key file is found in the source.
#
# Version: NCam has no numeric version in its source (CS_VERSION is "Unofficial"; the numbers like 15.8 are those of the
# binaries the author publishes elsewhere and are not in the source). The package is versioned on the git revision
# number of the author's repository after 15.8, the number of the author's last published binaries (V15.8, April 2026),
# since this source is newer: 15.8+git<number of commits>+<sha7> (oscam_actualizare.py, NCAM_BAZA); the module list of
# the image shows "15.8+ (<DD.MM.YYYY of the commit>, git <number>, <sha7>)" from /usr/share/hdsatelit/cam/ncam.json. construieste-pluginuri-externe.sh gives SRCREV, PV, PKGV and PR with bitbake -R, so a newer
# upstream revision needs no recipe change.
#
# SoftCSA (image 0.7.4 and newer): enigma2 descrambles the CSA-ALT channels in software and takes their control words
# from the module by protocol 3. NCam has the extended control word API built in (globals.h defines WITH_EXTENDED_CW;
# it is not a config.sh option) and hands the CSA-ALT words to enigma2 (ca_soft_csa) since its revision 2b52a946
# (21.12.2025); do_configure checks both. In [dvbapi] it needs pmt_mode = 6 and extended_cw_api = 1: the start script
# (files/softcam.init) sets those two keys only when the image says it has SoftCSA (/usr/share/hdsatelit/softcsa) and
# only in the starting configuration made at first install; pmt_mode = 6 on an image without SoftCSA would leave every
# channel scrambled.

# FAL1612L (AS1031, 17.12.2026): people know NCam by a number and a date; the number of our package stays the author's
# last published one (15.8, NCAM_BAZA of oscam_actualizare.py), so the date of the author's commit goes next to it in
# the first line of the description (the line the module screen of the image shows for a module of the feed) and in
# the version line below. oscam_actualizare.py gives HDS_DATA_SURSEI (DD.MM.YYYY, from its copy of the author's
# repository) with --data of construieste-pluginuri-externe-60.sh; without it (image build) the text is the old one.
# Display only: PV, PKGV and PE do not use it.
HDS_DATA_SURSEI ??= ""
NCAM_EDITIE = "${@'NCam %s+ (%s)' % (d.getVar('PV').split('+git')[0], d.getVar('HDS_DATA_SURSEI')) if d.getVar('HDS_DATA_SURSEI') else 'NCam'}"
SUMMARY = "${NCAM_EDITIE} softcam (unofficial), built from source without any key"
DESCRIPTION = "License: GPL-3.0, text in /usr/share/licenses/${PN}/COPYING.\n\
Built from the upstream public source: ${NCAM_GIT} revision ${SRCREV}, with four changes: SoftCam.Key is looked for in the configuration directory, /etc/tuxbox/config/, /usr/keys/ and /var/keys/ (the first one found is used); Stream Relay frees the keys of a connection only once (a quick channel change no longer stops NCam); the lines of your own CCcam.cfg and ncam.fs are used by the receiver (the readers made from them are in group 64, which the dvbapi account usually does not have), they are read also when there is no ncam.server, and a file missing from the configuration directory (or with no line) is read from /etc/tuxbox/config/ or /var/tuxbox/config/ (CCcam.cfg also from /etc/ or /var/etc/); with the control word cycle check on, the new option cwcycle_onbad_lg = 1 in [cache] (off by default) drops also a control word marked as made by a card (lg) whose cycle is broken, while another reader answers the same request, and that reader's answer is used (with no other reader the word is used as before).\n\
Source archive: the NCam-*.tar.gz file of this version, next to this package in the feed.\n\
Based on OSCam and oscam-emu; the emulator is built in, but no SoftCam.Key or any other key is linked or included.\n\
Version 15.8+git<number>+<commit>: newer than the NCam V15.8 binaries the author published in April 2026, built from the same author's repository at a later commit${@' (the commit of %s)' % d.getVar('HDS_DATA_SURSEI') if d.getVar('HDS_DATA_SURSEI') else ''} (the source itself has no version number).\n\
Card readers: internal slot, serial, USB (SmartReader/Smargo, libusb) and PC/SC (install pcsc-lite for the pcscd daemon).\n\
Built with libcurl, as by the author: the module can read lines from web addresses that you put in ncam.fs or CCcam.cfg, and a SoftCam.Key from an http address given as the device of an emulator reader. No address and no line is included.\n\
No keys, server lists or accounts included. Configuration: /etc/tuxbox/config/${CAMNAME}/ (ncam.conf, ncam.server, ncam.user, ncam.dvbapi, SoftCam.Key, constant.cw). If your own files are in /etc/tuxbox/config/ or /var/tuxbox/config/ (an ncam.conf, or a reader in ncam.server), the module starts with that folder instead; nothing is moved. If there is none, installing makes a starting configuration: no keys, no servers, web interface on the local network."
HOMEPAGE = "${NCAM_GIT}"
MAINTAINER = "NCam project (Fairbird) <https://github.com/fairbird/NCam>"
SECTION = "softcams"

LICENSE = "GPL-3.0-only"
LIC_FILES_CHKSUM = "file://COPYING;md5=d32239bcb673463ab874e80d47fae504"

CAMNAME = "ncam"
NCAM_TITLU = "NCam"
NCAM_GIT = "https://github.com/fairbird/NCam.git"

SRC_URI = "git://github.com/fairbird/NCam.git;protocol=https;branch=master"
SRC_URI += "file://softcam.init file://hds-cam-transition.py file://hds-resolver-route.c"
# One change to the upstream source: the emulator looks for SoftCam.Key in the configuration directory (or the path
# of its reader), then in /etc/tuxbox/config/, /usr/keys/ and /var/keys/ (the name in any case); the first one found
# is used and the log says which file was read. No key file is part of the package.
SRC_URI += "file://softcam-key-locuri.patch"
# Second change (05.11.2026): Stream Relay frees the keys of a connection once and sets them to NULL (as OSCam 6fb8ad9);
# a client that left before its request (a quick channel change) freed them again and stopped NCam with
# "double free or corruption (!prev)".
SRC_URI += "file://streamrelay-cheile-eliberate.patch"
# Third change (15.11.2026, a tester on LinuxSat: CCcam.cfg and ncam.fs "do not work"): the author's reading of the two
# files stays; around it, the readers made from the lines (group 64) are used by the receiver itself (dvbapi, whose
# account usually has group 1; other clients still need the group), the files are read with or without ncam.server,
# and a file missing from the configuration directory or without a line is looked for in /etc/tuxbox/config/ and
# /var/tuxbox/config/ (CCcam.cfg also /etc/ and /var/etc/). Only the user's files on his receiver; nothing in the package.
SRC_URI += "file://cccam-cfg-fs-citite.patch"
# Fourth change (01.12.2026, a tester with two lines on the same channel: the picture stopped 8-9 s when one line sent a
# wrong control word marked "lg", made by a card): new option cwcycle_onbad_lg in [cache], default 0 (nothing changes).
# With 1 and the cycle check on (cwcycle_check_enable, cwcycle_onbad), a lg-flagged control word with a broken cycle is
# dropped like any other while another reader answers the same request (answered with a word that passed, or asked,
# connected and not answered yet); with no such reader it is used as before, so the channel keeps a control word.
# The image writes the line next to the three cycle check lines when its "key cycle check" setting is on.
# 17.12.2026 (FAX1612N): adapted to upstream 24790a47 and newer, where "lg" is also every answer of a local card reader;
# the patch no longer applies on older revisions (before 24790a47), hence SRCREV below. The daily external feed run
# stopped from 08.12 because the old patch did not apply on the newer source.
SRC_URI += "file://cwcycle-lg-alta-linie.patch"
# Applied after the alternate-reader cycle-check patch of this recipe.
SRC_URI:append = " file://cwcycle-old-alta-linie.patch"
# upstream master (default; construieste-pluginuri-externe.sh gives the newest revision): ae166351 (14.12.2026), the revision
# published in the external feed on 20.12.2026. It must be 24790a47 or newer for the patches above.
SRCREV = "ae166351e6b27e7aeaf84c0c822b46b909214022"
PV = "15.8+git11027"
# r2 = the start script of the image over r1 of the feed. The daily build gives its own PR, one more than the last one published.
PR = "r2"
# Epoch 1 (06.12.2026): the image build used to make the package version 15.8+git109230+b5f72b53b0 (package_setup_pkgv of
# package.bbclass glued AUTOINC+<sha> to the end of PV), which opkg takes as newer than every 15.8+git<n> of this feed:
# the image update replaced a newer NCam with that one. With PKGV fixed as here (15.8+git<number>+<sha7>; for this feed
# oscam_actualizare.py gives it with bitbake -R) and epoch 1 in both feeds, every 1:... version is newer than the old
# 15.8+git109230 one, and between them the number of commits decides. oscam_actualizare.py reads PE from this recipe.
PE = "1"
PKGV = "${PV}+${@d.getVar('SRCREV')[:7]}"

PACKAGE_ARCH = "${TUNE_PKGARCH}"

# PKGV already names the revision; package_setup_pkgv of package.bbclass would append the git revision again to a PKGV
# with "+" (as commandcenter and OpenWebif in this layer)
python package_setup_pkgv() {
    pass
}

# openssl for WITH_SSL/libcrypto; libdvbcsa for MODULE_STREAMRELAY (the receiver image already ships libdvbcsa1);
# libusb1 for the USB readers, pcsc-lite for the PC/SC readers, curl for down_line/down_softcam (the libraries come in
# RDEPENDS from the shared library check: libusb-1.0-0, libpcsclite1, libcurl4)
DEPENDS = "openssl libdvbcsa libusb1 pcsc-lite curl"
# python3-misc, not python3-subprocess: OE 6.0 has no such package, and in our images (compiled .pyc only) subprocess.pyc,
# used by hds-cam-transition.py, is packed in python3-misc.
RDEPENDS:${PN} = "softcam-support libdvbcsa python3-core python3-crypt python3-fcntl python3-misc"
# the PC/SC daemon, only for a PC/SC reader: suggested, not installed by itself (the Solo SE has 256 MB)
RSUGGESTS:${PN} = "pcsc-lite"

inherit cmake

# Our own object next to the unchanged source: IPv6 routes are checked only inside the module, the system DNS stays as it is.
# Not LDFLAGS: CMake puts those twice on the link line and the object would be there twice (MOD2212A, first build of 22.12.2026); as in oscam-comun.inc.
OECMAKE_C_LINK_FLAGS:append = " ${B}/hds-resolver-route.o -Wl,--wrap=getaddrinfo"

# All options the source offers, except the ones that cannot or must not be built (see the header). Everything not in
# this list is disabled. WITH_SOFTCAM stays out (no key linked); WITH_EMU stays in (the emulator).
NCAM_PORNITE = " \
    WEBIF WEBIF_LIVELOG WEBIF_JQUERY WITH_COMPRESS_WEBIF TOUCH WITH_SSL HAVE_DVBAPI READ_SDT_CHARSETS IRDETO_GUESSING \
    CS_ANTICASC WITH_DEBUG MODULE_MONITOR WITH_LB CS_CACHEEX CS_CACHEEX_AIO CW_CYCLE_CHECK LCDSUPPORT LEDSUPPORT \
    CLOCKFIX IPV6SUPPORT WITH_CARDLIST WITH_EMU \
    MODULE_CAMD33 MODULE_CAMD35 MODULE_CAMD35_TCP MODULE_NEWCAMD MODULE_CCCAM MODULE_CCCSHARE MODULE_GBOX \
    MODULE_RADEGAST MODULE_SCAM MODULE_SERIAL MODULE_CONSTCW MODULE_PANDORA MODULE_GHTTP MODULE_STREAMRELAY \
    READER_NAGRA READER_NAGRA_MERLIN READER_IRDETO READER_CONAX READER_CRYPTOWORKS READER_SECA READER_VIACCESS \
    READER_VIDEOGUARD READER_DRE READER_TONGFANG READER_STREAMGUARD READER_JET READER_BULCRYPT READER_GRIFFIN \
    READER_DGCRYPT \
    CARDREADER_PHOENIX CARDREADER_INTERNAL CARDREADER_SC8IN1 CARDREADER_MP35 CARDREADER_SMARGO CARDREADER_DB2COM \
    CARDREADER_STINGER CARDREADER_DRECAS \
    "

# build switches that are not config.sh options; dvbcsa is found in the sysroot (DEPENDS), so streamrelay builds
EXTRA_OECMAKE = " \
    -DCS_CONFDIR=/etc/tuxbox/config/${CAMNAME} \
    -DWITH_SSL=1 -DHAVE_LIBUSB=1 -DSTATIC_LIBUSB=0 -DUSE_COMPRESS=0 \
    "

do_configure[vardeps] += "NCAM_PORNITE"
do_configure:prepend() {
    ${CC} ${CPPFLAGS} ${CFLAGS} -c ${UNPACKDIR}/hds-resolver-route.c -o ${B}/hds-resolver-route.o
    cd ${S}
    for f in $(find ${S} -path '*/.git' -prune -o -type f -iname '*.key' -print); do
        bbfatal "the source contains a key file ($f); nothing like that goes into this package"
    done
    valide=" $(./config.sh --show-valid | tr '\n' ' ') "
    for o in ${NCAM_PORNITE}; do
        case "$valide" in *" $o "*) ;; *) bbfatal "config.sh no longer knows the option $o" ;; esac
    done
    # SoftCSA (see the header): the extended control word API always built in, the CSA-ALT words handed to enigma2
    grep -Eq '^#define[[:space:]]+WITH_EXTENDED_CW[[:space:]]+1' globals.h \
        || bbfatal "globals.h of the source at ${SRCREV} no longer defines WITH_EXTENDED_CW (needed for SoftCSA)"
    grep -q 'ca_soft_csa' module-dvbapi.c \
        || bbfatal "the source at ${SRCREV} cannot hand CSA-ALT control words to enigma2 (needed for SoftCSA)"
    ./config.sh --disable all >/dev/null
    ./config.sh --enable ${NCAM_PORNITE} >/dev/null
    cd ${B}
}

do_compile:append() {
    cd ${S}
    ./config.sh --show-enabled | sort > ${B}/options-enabled.txt
    printf '%s\n' ${NCAM_PORNITE} | sort > ${B}/options-wanted.txt
    cmp -s ${B}/options-enabled.txt ${B}/options-wanted.txt || bbfatal "enabled options differ from the recipe: $(diff ${B}/options-wanted.txt ${B}/options-enabled.txt | tr '\n' ' ')"
    [ "$(./config.sh --enabled WITH_SOFTCAM)" = "N" ] || bbfatal "WITH_SOFTCAM must stay disabled (no key is linked into the program)"
    [ "$(./config.sh --enabled WITH_EMU)" = "Y" ] || bbfatal "WITH_EMU is not enabled"
    # the readers of the author's build (13.11.2026): USB through libusb and PC/SC
    cat ${B}/build.ninja ${B}/CMakeFiles/ncam.dir/flags.make 2>/dev/null | grep -q -- '-DWITH_LIBUSB=1' || bbfatal "built without libusb (USB card readers)"
    cat ${B}/build.ninja ${B}/CMakeFiles/ncam.dir/flags.make 2>/dev/null | grep -q -- '-DWITH_PCSC=1' || bbfatal "built without PC/SC (PC/SC card readers)"
    cat ${B}/build.ninja ${B}/CMakeFiles/ncam.dir/flags.make 2>/dev/null | grep -q -- '-DWITH_LIBCURL=1' || bbfatal "built without libcurl"
    if grep -q -i 'softcam.key' ${B}/CMakeFiles/ncam.dir/link.txt 2>/dev/null; then
        bbfatal "the link command embeds a SoftCam.Key file"
    fi
    cd ${B}
}

do_install() {
    install -d ${D}${libexecdir}/hdsatelit
    install -m 0755 ${UNPACKDIR}/hds-acces-migrare.py ${D}${libexecdir}/hdsatelit/hds-acces-migrare-${CAMNAME}.py
    install -m 0755 ${UNPACKDIR}/hds-cam-transition.py ${D}${libexecdir}/hdsatelit/hds-cam-transition-${CAMNAME}.py
    install -d ${D}/usr/softcams
    install -m 0755 ${B}/ncam ${D}/usr/softcams/${CAMNAME}
    install -d ${D}${sysconfdir}/init.d
    sed -e 's|@CAM@|${CAMNAME}|g' -e 's|@TITLE@|${NCAM_TITLU}|g' ${UNPACKDIR}/softcam.init \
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
    # the revision number of the author's repository (PV = 0+git<number>), then the commit
    n=$(echo "${PV}" | sed -n 's/.*git\([0-9][0-9]*\).*/\1/p')
    # the base before +git: the number of the author's published binaries (15.8, given by oscam_actualizare.py), or 0
    baza=$(echo "${PV}" | sed -n 's/^\([0-9][0-9.]*\)+git.*/\1/p')
    # FAL1612L: with the date of the author's commit (DD.MM.YYYY) first, as people know NCam versions by date; this
    # reaches the module screen of every image (0.8.0 and newer) with the package update
    dz=$(echo "$ds" | awk -F- '{print $3"."$2"."$1}')
    if [ -n "$n" ] && [ -n "$baza" ] && [ "$baza" != 0 ]; then
        v="$baza+ ($dz, git $n, $(echo ${SRCREV} | cut -c1-7))"
    elif [ -n "$n" ]; then
        v="$n (git $(echo ${SRCREV} | cut -c1-7))"
    else
        v="git$(echo ${SRCREV} | cut -c1-7)"
    fi
    install -d ${D}${datadir}/hdsatelit/cam
    # (the lines of the file are indented: a line with only a closing brace would end the function for bitbake)
    cat > ${D}${datadir}/hdsatelit/cam/${CAMNAME}.json <<EOF
    {
      "modul": "${CAMNAME}",
      "pachet": "${PN}",
      "versiune": "$v",
      "revizie": "${PR}",
      "sursa": "${NCAM_GIT}",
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
    ${libexecdir}/hdsatelit/hds-cam-transition-${CAMNAME}.py \
    ${bindir}/${CAMNAME} \
    /usr/softcams/${CAMNAME} \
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
/usr/bin/python3 "$H" "$C" ncam "$D" || exit 1
# Update (0.7.7, report 132786): the starting configuration made before 15.11.2026 has above [webif] a comment that names
# the two web interface keys without "=", and plugins that read the file line by line (OScamInfo, Levi45 MultiCam Manager)
# stop on it. Only that line, written by this package, is replaced, and only while the whole line is exactly as it was
# written; a copy of the file is kept next to it first (never overwritten). Readers, servers, accounts and every other line
# stay as they are; a link, a file with Windows line ends or an edited comment is left alone.
f="$C/ncam.conf"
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
# Some list editors only write to an existing regular file, even before
# the first start. Keep it empty so migration cannot mistake it for a list.
flat="$D/etc/tuxbox/config/ncam.server"
if [ ! -e "$flat" ] && [ ! -L "$flat" ]; then
    (umask 077; set -C; : > "$flat") || true
fi
if [ ! -e "$C/ncam.conf" ]; then
    cat > "$C/ncam.conf" <<'EOC'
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
httpport = 8181
httpallowed = 127.0.0.1,192.168.0.0-192.168.255.255,10.0.0.0-10.255.255.255,172.16.0.0-172.31.255.255
EOC
    if [ ! -e "$C/ncam.user" ]; then
        cat > "$C/ncam.user" <<'EOC'
# The internal account through which the receiver (dvbapi) talks to the module. It is not a sharing account.
[account]
user = dvbapi
group = 1
au = 1
EOC
    fi
    if [ ! -e "$C/ncam.server" ]; then
        cat > "$C/ncam.server" <<'EOC'
# Your readers go here. Nothing in this file is active: to use an example, remove the # and put your own values.
# This folder is /etc/tuxbox/config/ncam/. If you keep your files in /etc/tuxbox/config/ or /var/tuxbox/config/ (an
# ncam.conf, or a reader in ncam.server), NCam starts with that folder instead, as long as you have not set up this one.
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
    if [ ! -e "$C/ncam.dvbapi" ]; then
        cat > "$C/ncam.dvbapi" <<'EOC'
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
# Eduard, 13.11.2026 20:42: the files people look for are there, at least empty and explained. Each one only when it is
# missing (never overwritten), with comments only: no key, no line, no address.
if [ ! -e "$C/SoftCam.Key" ] && [ ! -e "$C/softcam.key" ]; then
    cat > "$C/SoftCam.Key" <<'EOC'
; SoftCam.Key: the keys of the built-in emulator (an [reader] with protocol = emu in ncam.server).
; This file has no keys. NCam reads the first SoftCam.Key with keys it finds in: this folder, /etc/tuxbox/config/,
; /usr/keys/, /var/keys/ (a file with only comments, like this one, is skipped).
; One key per line: <system letter> <provider or service id, hex> <key index> <key, hex>
; Lines that start with ; or # are comments.
EOC
fi
if [ ! -e "$C/constant.cw" ]; then
    cat > "$C/constant.cw" <<'EOC'
# constant.cw: fixed control words for channels whose keys do not change (a [reader] with protocol = constcw in
# ncam.server and device = the path of this file). This file has none.
# One line per channel: CAID:PROVID:SID:PMTPID:ECMPID:VIDEOPID::<16 control word bytes, hex, separated by spaces>
# Lines that start with # are comments.
EOC
fi
if [ ! -e "$C/ncam.fs" ]; then
    cat > "$C/ncam.fs" <<'EOC'
# ncam.fs: extra readers written as one line each, read when the module starts. This file has none.
# A line can also be a web address: the module reads that page and adds the lines it finds there as readers, for example
# http://example.com/my-lines.txt
# Lines that start with # are comments. While this file has no line, NCam reads ncam.fs from /etc/tuxbox/config/ or
# /var/tuxbox/config/ if you keep it there (CCcam.cfg the same, and also from /etc/ or /var/etc/).
EOC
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
