# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Otex Spider X 4K (SPX1912A, 19.12.2026): the satellite tuner of the Spider X 4K on the OE-Alliance machine sx88v2,
# built only for MACHINEBUILD spiderx4k (octagon-hisi.inc puts MACHINEBUILD in MACHINEOVERRIDES).
# - gx1133.ko: the NationalChip GX1133 DVB-S2 demodulator module of the factory firmware (closed vendor piece, no
#   public source: not in any public sx88v2-hiko archive 20221203..20240313 nor in OE-Alliance; it came with the
#   working image of a tester, R/SPX1912A/DIFERENTE.md). Pinned by sha256 below.
# - hi-dvb.ko: the public sx88v2 hi-dvb.ko (sx88v2-hiko-20240313, the same archive and sha256 as the OE-Alliance recipe
#   octagon-dvb-modules-sx88v2.bb) with the 15-byte proc name "bus/nim_sockets" renamed to "bus/hidvb_socks", so that
#   the /proc/bus/nim_sockets of gx1133.ko is the one enigma2 reads. Input and output pinned by md5.
# - /etc/init.d/hds-spiderx4k-tuner (rcS S01, before octagon-loadmodules): loads both, see the script.
# A separate package, so octagon-dvb-modules-sx88v2 and octagon-loadmodules-hisi3798mv300 stay the same packages as on
# an Octagon SX88 V2.
SUMMARY = "GX1133 satellite tuner of the Otex Spider X 4K"
SECTION = "base"
require conf/license/license-close.inc
PACKAGE_ARCH = "${MACHINE_ARCH}"
COMPATIBLE_MACHINE = "^(spiderx4k)$"

KV = "4.4.176"
PV = "1.0"
PR = "r0"

SRC_URI = "https://source.mynonpublic.com/octagon/sx88v2-hiko-20240313.zip;subdir=hiko-public \
    file://gx1133.ko \
    file://hds-spiderx4k-tuner \
"
SRC_URI[sha256sum] = "e73e1fb7518e92657f8744b082fcca2cb5f283bec9eacc361e9393c62e13e637"

S = "${UNPACKDIR}"

HDS_GX1133_SHA256 = "244cc0940dbe9a1b1e06d57220ab5be035e2c4465b687033360ee17548b44009"
HDS_HIDVB_MD5_IN = "8e28a983a93d2fd4a5128afd7716be1c"
HDS_HIDVB_MD5_OUT = "378d01d49d0587ee0c3119267bc00107"

inherit update-rc.d
INITSCRIPT_NAME = "hds-spiderx4k-tuner"
INITSCRIPT_PARAMS = "start 01 S ."

INHIBIT_PACKAGE_STRIP = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT = "1"
INSANE_SKIP:${PN} += "already-stripped"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    x=${D}/lib/modules/${KV}/hds-spiderx4k
    install -d $x ${D}${sysconfdir}/init.d
    [ "$(sha256sum ${UNPACKDIR}/gx1133.ko | cut -d' ' -f1)" = "${HDS_GX1133_SHA256}" ] || \
        bbfatal "HDSatelit: gx1133.ko is not the pinned file"
    install -m 0644 ${UNPACKDIR}/gx1133.ko $x/gx1133.ko
    src=${UNPACKDIR}/hiko-public/hiko/hi-dvb.ko
    [ "$(md5sum $src | cut -d' ' -f1)" = "${HDS_HIDVB_MD5_IN}" ] || bbfatal "HDSatelit: the public hi-dvb.ko changed"
    python3 - "$src" "$x/hi-dvb.ko" <<'PY'
import sys
data = open(sys.argv[1], 'rb').read()
old, new = b'bus/nim_sockets\x00', b'bus/hidvb_socks\x00'
if data.count(old) != 1:
    sys.exit('HDSatelit: bus/nim_sockets is not exactly once in hi-dvb.ko')
open(sys.argv[2], 'wb').write(data.replace(old, new))
PY
    chmod 0644 $x/hi-dvb.ko
    [ "$(md5sum $x/hi-dvb.ko | cut -d' ' -f1)" = "${HDS_HIDVB_MD5_OUT}" ] || bbfatal "HDSatelit: the renamed hi-dvb.ko is not the pinned file"
    install -m 0755 ${UNPACKDIR}/hds-spiderx4k-tuner ${D}${sysconfdir}/init.d/hds-spiderx4k-tuner
}

FILES:${PN} = "/lib/modules/${KV}/hds-spiderx4k ${sysconfdir}/init.d/hds-spiderx4k-tuner"
RDEPENDS:${PN} = "octagon-dvb-modules-sx88v2"
