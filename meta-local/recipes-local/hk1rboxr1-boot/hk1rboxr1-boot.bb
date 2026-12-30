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
    file://hk1rboxr1-marire.init file://hk1rboxr1-pornire.init file://hds-pornire.bgrx.xz file://directfbrc file://hds-afisaj-fd655.c file://hds-poza-ecran.c file://hk1rboxr1-wifi-nvram.txt"
PR = "r4"
DEPENDS = "xz-native"
inherit update-rc.d
INITSCRIPT_PACKAGES = "${PN} ${PN}-imagine"
INITSCRIPT_NAME:${PN} = "hk1rboxr1-marire"
INITSCRIPT_PARAMS:${PN} = "start 12 S ."
INITSCRIPT_NAME:${PN}-imagine = "hk1rboxr1-pornire"
INITSCRIPT_PARAMS:${PN}-imagine = "start 02 S ."
PACKAGES =+ "${PN}-imagine"
S = "${UNPACKDIR}"
RDEPENDS:${PN} = "${PN}-imagine ir-keytable python3-core python3-ctypes python3-fcntl e2fsprogs-resize2fs"

# RBX2212A: the front display (hds-afisaj-fd655.c)
do_compile() {
	${CC} ${CFLAGS} ${LDFLAGS} -Wall -o ${B}/hds-afisaj ${S}/hds-afisaj-fd655.c
	# the start picture on the screen all at once (the kernel headers only)
	${CC} ${CFLAGS} ${LDFLAGS} -Wall -o ${B}/hds-poza-ecran ${S}/hds-poza-ecran.c
}

do_install() {
	install -d ${D}/boot/extlinux ${D}${sysconfdir}/rc_keymaps ${D}${sbindir}
	install -m 0755 ${S}/hds-maskrom ${S}/hds-mareste-radacina ${B}/hds-afisaj ${B}/hds-poza-ecran ${D}${sbindir}/
	install -d ${D}${sysconfdir}/init.d
	install -m 0755 ${S}/hk1rboxr1-marire.init ${D}${sysconfdir}/init.d/hk1rboxr1-marire
	install -m 0644 ${S}/directfbrc ${D}${sysconfdir}/directfbrc
	# RBX2212A: the board settings of the Wi-Fi chip (AP6234, nvram_AP6234.txt of the Android of the box): without them brcmfmac makes no
	# wlan0; proved on the box (its own MAC address, networks found). Under the name of the board, which the driver asks for first
	install -d ${D}${nonarch_base_libdir}/firmware/brcm
	install -m 0644 ${S}/hk1rboxr1-wifi-nvram.txt "${D}${nonarch_base_libdir}/firmware/brcm/brcmfmac4334-sdio.hk1,rbox-r1.txt"
	# RBX2212A: the start picture (backdrop.mvi of hdsatelit-bootlogo) as the screen takes it: 1920x1080, 4 bytes a pixel
	install -m 0755 ${S}/hk1rboxr1-pornire.init ${D}${sysconfdir}/init.d/hk1rboxr1-pornire
	install -d ${D}${datadir}/enigma2
	if [ -f ${S}/hds-pornire.bgrx.xz ]; then xz -dc ${S}/hds-pornire.bgrx.xz > ${D}${datadir}/enigma2/hds-pornire.bgrx; else install -m 0644 ${S}/hds-pornire.bgrx ${D}${datadir}/enigma2/; fi
	chmod 0644 ${D}${datadir}/enigma2/hds-pornire.bgrx
	[ "$(stat -c %s ${D}${datadir}/enigma2/hds-pornire.bgrx)" = 8294400 ] || bbfatal "hds-pornire.bgrx is not 1920x1080x4"
	install -m 0644 ${S}/extlinux.conf ${D}/boot/extlinux/extlinux.conf
	install -m 0644 ${S}/hk1rboxr1.toml ${D}${sysconfdir}/rc_keymaps/hk1rboxr1.toml
	install -m 0644 ${S}/hk1rboxr1-rc_maps.cfg ${D}${sysconfdir}/rc_keymaps/hk1rboxr1-rc_maps.cfg
}
# ir-keytable reads /etc/rc_maps.cfg (owned by v4l-utils): our line is added at install time, once
pkg_postinst:${PN}() {
	f=$D${sysconfdir}/rc_maps.cfg
	grep -qs 'hk1rboxr1.toml' $f || cat $D${sysconfdir}/rc_keymaps/hk1rboxr1-rc_maps.cfg >> $f
}
FILES:${PN}-imagine = "${sysconfdir}/init.d/hk1rboxr1-pornire ${sbindir}/hds-poza-ecran ${datadir}/enigma2/hds-pornire.bgrx"
FILES:${PN} = "/boot/extlinux ${sysconfdir}/rc_keymaps ${sbindir} ${sysconfdir}/init.d/hk1rboxr1-marire ${sysconfdir}/directfbrc ${nonarch_base_libdir}/firmware/brcm"
