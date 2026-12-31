# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# shadowsocks-libev 3.3.6 (C): clientul Shadowsocks (ss-local, proxy SOCKS5 pe 127.0.0.1), pentru cheile ss:// (Outline
# si serverele proprii). Nu e in OE-Alliance 6.0: reteta noua. 3.3.6 merge cu mbedtls 3 (src/crypto.c verifica
# MBEDTLS_VERSION_NUMBER) si cu pcre2; libcork, libipset si libbloom vin din submodulele lui (gitsm, legate static).
# Traficul receptorului intra in ss-local prin hev-socks5-tunnel (tun2socks, reteta de alaturi), pornite amandoua de
# Components/HdsVpn.py; fara script de pornire. In pachetul principal numai ss-local; serverul si celelalte unelte
# (ss-server, ss-manager, ss-redir cu iptables, ss-tunnel, ss-nat) in shadowsocks-libev-alte, neinstalat de ecran.
SUMMARY = "Shadowsocks client (ss-local)"
HOMEPAGE = "https://github.com/shadowsocks/shadowsocks-libev"
SECTION = "net"
LICENSE = "GPL-3.0-or-later"
LIC_FILES_CHKSUM = "file://LICENSE;md5=66e1eeb3afdf47b310a8c763864b70c8"

SRC_URI = "gitsm://github.com/shadowsocks/shadowsocks-libev.git;protocol=https;nobranch=1"
SRCREV = "c5e8788013a37afe54ea1c2b7c03395cccc663cf"

DEPENDS = "libev c-ares mbedtls libsodium libpcre2"

inherit cmake pkgconfig

# gcc 16 + glibc 2.44: strchr pastreaza const (C23), iar gcc 16 face din discarded-qualifiers eroare implicit (src/netutils.c)
CFLAGS:append = " -Wno-error -Wno-error=discarded-qualifiers"

EXTRA_OECMAKE = "-DWITH_STATIC=OFF -DWITH_EMBEDDED_SRC=ON -DWITH_DOC_MAN=OFF -DWITH_DOC_HTML=OFF \
                 -DENABLE_CONNMARKTOS=OFF -DENABLE_NFTABLES=OFF"

# ss-nat e un script bash pentru iptables (ss-redir pe routere): receptorul n-are bash, iar unele nuclee n-au iptables
do_install:append () {
    rm -f ${D}${bindir}/ss-nat
}

PACKAGES =+ "${PN}-alte"
FILES:${PN}-alte = "${bindir}/ss-server ${bindir}/ss-manager ${bindir}/ss-redir ${bindir}/ss-tunnel"
FILES:${PN} = "${bindir}/ss-local ${libdir}/libshadowsocks-libev${SOLIBS}"
