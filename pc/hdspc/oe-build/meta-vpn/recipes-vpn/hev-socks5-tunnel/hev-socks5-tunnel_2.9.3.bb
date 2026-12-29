# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hev-socks5-tunnel 2.9.3 (C, tun2socks): face o interfata tun si trimite tot ce intra in ea (TCP si UDP) printr-un proxy
# SOCKS5 (aici ss-local din shadowsocks-libev). Asa receptorul fara iptables (nucleul V20/V30/V40 si Vu+) poate trece
# traficul prin Shadowsocks cu aceleasi reguli de rutare ca la OpenVPN (Components/HdsVpn.py). Nu e in OE-Alliance 6.0:
# reteta noua. Submodulele (hev-task-system, lwip, yaml, hev-socks5-core) vin cu gitsm si se leaga static.
SUMMARY = "Tunnel over SOCKS5 proxy (tun2socks)"
HOMEPAGE = "https://github.com/heiher/hev-socks5-tunnel"
SECTION = "net"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://License;md5=e219b9f52ff72511908ce475312b29db"

SRC_URI = "gitsm://github.com/heiher/hev-socks5-tunnel.git;protocol=https;nobranch=1"
SRCREV = "b9b9b7b9b0febe32bb5d8cdb9ffa414d94242b75"

# Makefile-ul lui are -Werror (gcc 16 da avertismente noi) si isi taie singur simbolurile (OE o face la impachetare)
do_configure () {
    sed -i 's/ -Werror / /' ${S}/Makefile
}
do_compile () {
    oe_runmake CROSS_PREFIX="${TARGET_PREFIX}" CC="${CC}" AR="${AR}" PP="${CPP}" STRIP=true \
        CFLAGS="${CFLAGS}" LFLAGS="${LDFLAGS}" exec
}
do_install () {
    install -d ${D}${bindir}
    install -m 0755 ${S}/bin/hev-socks5-tunnel ${D}${bindir}/hev-socks5-tunnel
}
RRECOMMENDS:${PN} = "kernel-module-tun"
