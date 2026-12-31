# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# ZeroTier One, the network agent only (ZTT2112A, 21.12.2026; asked by Paly on the forum, topic 801).
# License: since 1.16.0 (21.08.2025) node/, osdep/, service/ and include/ are MPL-2.0; the network controller in nonfree/ has a
# commercial license. do_unpack removes nonfree/ before anything is compiled and puts our empty header there (fara-controler.hpp:
# the agent includes it even without the controller), so nothing of it can reach the binary.
# Built without the single sign-on part (ZT_EMBEDDED, ZT_SSO_SUPPORTED=0: that one is Rust), optimized for size: 0.7 MB on ARM,
# 1.5 MB on MIPS, 4 MB of memory while it runs. One binary: zerotier-cli and zerotier-idtool are links to it.
# It works in RAM: /var/lib/zerotier-one is a link to /run/zerotier-one; the identity and the network id are kept by the init script
# in /etc/enigma2/hdsatelit/zerotier.conf, so nothing is written on flash while it runs.
SUMMARY = "ZeroTier network agent, off until the user turns it on"
HOMEPAGE = "https://www.zerotier.com/"
SECTION = "net"
LICENSE = "MPL-2.0 & BSD-3-Clause & MIT & Apache-2.0"
LIC_FILES_CHKSUM = "file://LICENSE.txt;md5=10a2f6efeb9fb6ee1dd67b697c8cbc56 \
    file://LICENSE-MPL.txt;md5=9741c346eef56131163e13b9db1241b3 \
    file://ext/miniupnpc/LICENSE;md5=4a95d5317ee6dac993b7598848c72c1e \
    file://ext/libnatpmp/LICENSE;md5=63b8bf0fd09f4909d823a94c6e6fc06b \
    file://ext/http-parser/LICENSE-MIT;md5=20d989143ee48a92dacde4f06bbcb59a \
    file://ext/nlohmann/LICENSE.MIT;md5=f8a8f918f1513404c8366d7a63ab6d97 \
    file://ext/prometheus-cpp-lite-1.0/LICENSE;md5=d27da99b4eb55dc000e9399148d861d6 \
    file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"
PR = "r0"
COMPATIBLE_HOST = "(arm|aarch64|mipsel)-.*-linux"

# A branch of the project is also named 1.16.2; the revision is the one of the tag.
SRC_URI = "git://github.com/zerotier/ZeroTierOne.git;protocol=https;nobranch=1;destsuffix=ZeroTierOne-${PV} \
    file://hds-zerotier.init \
    file://fara-controler.hpp \
    file://0001-tap-join-before-close.patch \
    file://0002-join-control-plane-threads.patch"
SRCREV = "fc5c3ec22090b5b2a0f274e863651fe9ca489bf4"
S = "${UNPACKDIR}/ZeroTierOne-${PV}"

inherit update-rc.d
INITSCRIPT_NAME = "hds-zerotier"
INITSCRIPT_PARAMS = "start 80 2 3 4 5 . stop 20 0 1 6 ."
RRECOMMENDS:${PN} = "kernel-module-tun"
RCONFLICTS:${PN} = "zerotier zerotier-one"

SELECTED_OPTIMIZATION = "-Os -pipe"
CFLAGS += "-ffunction-sections -fdata-sections"
CXXFLAGS += "-ffunction-sections -fdata-sections"
LDFLAGS += "-Wl,--gc-sections"
EXTRA_OEMAKE = "-f make-linux.mk ZT_EMBEDDED=1 ZT_SSO_SUPPORTED=0 ZT_NONFREE=0"
# 64-bit atomics are library calls on 32-bit MIPS
HDS_ZT_LIBS = ""
HDS_ZT_LIBS:mipsel = "-latomic"
# SH4 is not built: make-linux.mk stops on a processor it does not know ("architecture could not be determined"); it would need
# ZT_ARCHITECTURE=0, DEFS=-DZT_NO_TYPE_PUNNING and -latomic, and a try on a receiver.

do_unpack[postfuncs] += "hds_fara_nonfree"
hds_fara_nonfree() {
    rm -rf ${S}/nonfree
    install -d ${S}/nonfree/controller
    install -m 0644 ${UNPACKDIR}/fara-controler.hpp ${S}/nonfree/controller/EmbeddedNetworkController.hpp
    : > ${S}/nonfree/controller/PostgreSQL.hpp
    : > ${S}/nonfree/controller/Redis.hpp
}

do_configure[noexec] = "1"
do_compile() {
    oe_runmake one CC="${CC}" CXX="${CXX}" STRIP=true CFLAGS="${CFLAGS}" CXXFLAGS="${CXXFLAGS}" LDFLAGS="${LDFLAGS}" LDLIBS="${HDS_ZT_LIBS}"
}

do_install() {
    install -d ${D}${sbindir} ${D}${sysconfdir}/init.d ${D}${localstatedir}/lib
    install -m 0755 ${S}/zerotier-one ${D}${sbindir}/zerotier-one
    ln -s zerotier-one ${D}${sbindir}/zerotier-cli
    ln -s zerotier-one ${D}${sbindir}/zerotier-idtool
    ln -s /run/zerotier-one ${D}${localstatedir}/lib/zerotier-one
    install -m 0755 ${UNPACKDIR}/hds-zerotier.init ${D}${sysconfdir}/init.d/hds-zerotier
}
