# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RBX2012A: the files that make the HK1 RBOX R1 start and answer its remote: /boot/extlinux/extlinux.conf (U-Boot standard
# boot: kernel and box tree from /boot, root=PARTUUID of the fixed MBR disk id of files/wic/hk1rboxr1.wks; a second entry with the
# mainline A95X Z2 tree) and the NEC key tables of the box remotes for ir-keytable (loaded by udev when gpio-ir-recv appears).
SUMMARY = "HK1 RBOX R1 boot menu and remote keymap"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "^hk1rboxr1$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
SRC_URI = "file://extlinux.conf file://hk1rboxr1.toml file://hk1rboxr1-rc_maps.cfg file://hds-maskrom file://hds-mareste-radacina \
    file://hk1rboxr1-marire.init file://directfbrc"
PR = "r2"
inherit update-rc.d
INITSCRIPT_NAME = "hk1rboxr1-marire"
INITSCRIPT_PARAMS = "start 12 S ."
S = "${UNPACKDIR}"
RDEPENDS:${PN} = "ir-keytable python3-core python3-ctypes python3-fcntl e2fsprogs-resize2fs"

do_install() {
	install -d ${D}/boot/extlinux ${D}${sysconfdir}/rc_keymaps ${D}${sbindir}
	install -m 0755 ${S}/hds-maskrom ${S}/hds-mareste-radacina ${D}${sbindir}/
	install -d ${D}${sysconfdir}/init.d
	install -m 0755 ${S}/hk1rboxr1-marire.init ${D}${sysconfdir}/init.d/hk1rboxr1-marire
	install -m 0644 ${S}/directfbrc ${D}${sysconfdir}/directfbrc
	install -m 0644 ${S}/extlinux.conf ${D}/boot/extlinux/extlinux.conf
	install -m 0644 ${S}/hk1rboxr1.toml ${D}${sysconfdir}/rc_keymaps/hk1rboxr1.toml
	install -m 0644 ${S}/hk1rboxr1-rc_maps.cfg ${D}${sysconfdir}/rc_keymaps/hk1rboxr1-rc_maps.cfg
}
# ir-keytable reads /etc/rc_maps.cfg (owned by v4l-utils): our line is added at install time, once
pkg_postinst:${PN}() {
	f=$D${sysconfdir}/rc_maps.cfg
	grep -qs 'hk1rboxr1.toml' $f || cat $D${sysconfdir}/rc_keymaps/hk1rboxr1-rc_maps.cfg >> $f
}
FILES:${PN} = "/boot/extlinux ${sysconfdir}/rc_keymaps ${sbindir} ${sysconfdir}/init.d/hk1rboxr1-marire ${sysconfdir}/directfbrc"
