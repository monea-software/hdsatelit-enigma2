# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# XCONN X-CYBER (XCB1712A, 17.12.2026): the OE-A recipe gtx-rc-keymap (through the gtxcombo override) needs
# files/${MACHINE}.toml, i.e. xcyber.toml, which OE-A does not have. Our table holds the GTX compatible handset (NEC 0x03,
# as gtxcombo.toml) and the original XCONN handset (extended NEC 0x449b); gtx-ir-keymap loads it when meson-ir appears.
FILESEXTRAPATHS:prepend:xcyber := "${THISDIR}/files/xcyber:"

PR:append:xcyber = ".xcy7"
RDEPENDS:${PN}:append:xcyber = " hds-xcyber-radio"
SRC_URI:append:xcyber = " file://xc_keys.py"
RDEPENDS:${PN}:append:xcyber = " python3-core python3-shell"
do_install:append:xcyber() {
    install -Dm0644 ${UNPACKDIR}/xc_keys.py ${D}${libdir}/hds-xcyber/xc_keys.py
}
FILES:${PN}:append:xcyber = " ${libdir}/hds-xcyber/xc_keys.py"
pkg_preinst:${PN}:append:xcyber() {
    if [ -z "$D" ] && [ -f /etc/rc_keymaps/xcyber.toml ]; then
        cp -p /etc/rc_keymaps/xcyber.toml /etc/rc_keymaps/.xc-before-upgrade
    fi
}
pkg_postinst:${PN}:append:xcyber() {
    if [ -z "$D" ]; then
        /usr/bin/python3 -B /usr/lib/hds-xcyber/xc_keys.py /etc/rc_keymaps/xcyber.toml /etc/rc_keymaps/.xc-before-upgrade
    fi
}
