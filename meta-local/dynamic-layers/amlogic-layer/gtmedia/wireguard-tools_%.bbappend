# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# FIN1412A (15.12.2026): wireguard-tools_1.%.bbappend din OE-Alliance cere wireguard-module (modulul din afara nucleului) pe
# orice masina in afara listei lui scrise de mana (gtcombo gtxcombo ...). Cutiile S905X3 de pe card (hk1box, mecoolk5) au acelasi
# nucleu 5.15 cu CONFIG_WIREGUARD=m, iar wireguard-module cade la compilare pe Linux >= 5.6 (mecoolk5 0.8.1, 15.12 06:03).
RRECOMMENDS:${PN}:remove:hk1box = "wireguard-module"
RRECOMMENDS:${PN}:remove:mecoolk5 = "wireguard-module"
RRECOMMENDS:${PN}:append:hk1box = " kernel-module-wireguard"
RRECOMMENDS:${PN}:append:mecoolk5 = " kernel-module-wireguard"
# XCB1712A (17.12.2026): the same on the XCONN X-CYBER (xcyber, the 5.15 gtx kernel 16b721e): wireguard-module fails to build
# there ("WireGuard has been merged into Linux >= 5.6", 0.8.1, 17.12 11:16); WireGuard stays only as the in-kernel module.
RRECOMMENDS:${PN}:remove:xcyber = "wireguard-module"
RRECOMMENDS:${PN}:append:xcyber = " kernel-module-wireguard"
# TWF1712A (17.12.2026): the same on the STARNET Twin 4000 (starnet-twin4000, the 5.15 GT Combo kernel)
RRECOMMENDS:${PN}:remove:starnet-twin4000 = "wireguard-module"
RRECOMMENDS:${PN}:append:starnet-twin4000 = " kernel-module-wireguard"
