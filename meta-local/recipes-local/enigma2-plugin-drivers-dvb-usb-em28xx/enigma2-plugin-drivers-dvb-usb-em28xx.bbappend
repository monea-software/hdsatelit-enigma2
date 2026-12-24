# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Novaler Multibox 4K PRO: frontendurile sunt atasate dinamic de em28xx-dvb.
# Dependintele obligatorii intra si in culegerea feedului, nu numai in opkg.
PACKAGE_ARCH:multiboxpro = "${MACHINE_ARCH}"
PR:multiboxpro = "r0.hds1"
RDEPENDS:${PN}:append:multiboxpro = " kernel-module-em28xx kernel-module-em28xx-dvb \
    kernel-module-si2168 kernel-module-si2157 kernel-module-tveeprom firmware-dvb-fe-si2168"
