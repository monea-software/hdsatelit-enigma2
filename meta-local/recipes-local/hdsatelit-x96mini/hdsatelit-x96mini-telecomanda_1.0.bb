# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "X96 mini: the remote control of the box works from the first start, without teaching"
DESCRIPTION = "Keymap of the X96 mini handset (CTV1912A, 19.12.2026), from remote.conf and Vendor_0001_Product_0001.kl of \
the Android of the two X96 mini boxes of Eduard (read with adb, read only; identical on both): NEC address 0x01 \
(customcode 0xfe01, 37 keys) and the second handset of remote.conf, NEC extended 0x02bd (14 keys), Android key names \
turned into Enigma2 keys by unelte/stb/remote_conf_toml.py. amlx3sd-ir-keymap (OE-Alliance amlx3sd-rc-keymap) loads \
/etc/rc_keymaps/amlx3sd.toml when no remote is taught; the image also puts the table on the boot FAT as \
amlx3sd/rc_keymap.toml (hdsatelit-image.bbappend of strat-60/dynamic-layers/amlogic-layer/amlgx), so the boot menu, \
the recovery and every slot use it; teaching another remote in the boot menu replaces that file."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
# A recipe of its own, not a .bbappend of amlx3sd-rc-keymap: that recipe exists only in the OE-Alliance of the amlgx-60
# environment (c7c98f4a2), a .bbappend would dangle on the other 6.0 environments of the layer (sm1-60: 4594621).
COMPATIBLE_MACHINE = "^(x96mini)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
SRC_URI = "file://amlx3sd.toml"
S = "${UNPACKDIR}"
do_install() {
    install -Dm0644 ${S}/amlx3sd.toml ${D}${sysconfdir}/rc_keymaps/amlx3sd.toml
}
FILES:${PN} = "${sysconfdir}/rc_keymaps/amlx3sd.toml"
RDEPENDS:${PN} = "amlx3sd-rc-keymap"
