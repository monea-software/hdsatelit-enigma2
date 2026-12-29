# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# sstp-client (sstpc): clientul SSTP (Microsoft Secure Socket Tunneling Protocol, PPP peste HTTPS/443), pentru
# furnizorii care il dau (Hide.me, VPN Unlimited, PureVPN, servere Windows). Nu e in OE-Alliance 6.0: reteta noua.
# pppd (reteta ppp din openembedded-core) e pornit de sstpc cu pluginul sstp-pppd-plugin.so; criptarea e TLS (OpenSSL,
# deja in imagine); libevent 2 e singura biblioteca in plus. Pornit numai de Components/HdsVpn.py (fara script de
# pornire). Privilegiile raman ale lui root (fara utilizatorul sstpc: receptorul are un singur cont).
SUMMARY = "SSTP VPN client (sstpc)"
HOMEPAGE = "https://gitlab.com/sstp-project/sstp-client"
SECTION = "net"
LICENSE = "GPL-2.0-or-later"
LIC_FILES_CHKSUM = "file://COPYING;md5=25932daebf2a7a373adb5e647219f285"

SRC_URI = "git://gitlab.com/sstp-project/sstp-client.git;protocol=https;nobranch=1"
SRCREV = "dd243124a1b702a978437082f47dc7b07c9519e5"

DEPENDS = "openssl libevent ppp"

inherit autotools pkgconfig

EXTRA_OECONF = "--enable-user=root --enable-group=root --with-runtime-dir=/var/run/sstpc \
                --with-pppd-plugin-dir=${libdir}/pppd/${PPP_PV}"
# versiunea lui pppd din openembedded-core (dosarul pluginurilor e /usr/lib/pppd/<versiune>)
PPP_PV = "2.5.4"

# biblioteca lui (libsstp_api-0.so, fara versiune in nume) e a programului, nu a pachetului -dev
FILES_SOLIBSDEV = "${libdir}/libsstp_api.so"
FILES:${PN} += "${libdir}/libsstp_api-*.so"

PACKAGES =+ "${PN}-pppd-plugin"
FILES:${PN}-pppd-plugin = "${libdir}/pppd/*/sstp-pppd-plugin.so"
FILES:${PN}-dev += "${libdir}/pppd/*/*.la"
RDEPENDS:${PN} = "ppp ${PN}-pppd-plugin"
