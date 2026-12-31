# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# XCONN X-CYBER (XCB1712A, 17.12.2026): the OE-A recipe gtx-rc-keymap (through the gtxcombo override) needs
# files/${MACHINE}.toml, i.e. xcyber.toml, which OE-A does not have. Our table holds the GTX compatible handset (NEC 0x03,
# as gtxcombo.toml) and the original XCONN handset (extended NEC 0x449b); gtx-ir-keymap loads it when meson-ir appears.
FILESEXTRAPATHS:prepend:xcyber := "${THISDIR}/files/xcyber:"
