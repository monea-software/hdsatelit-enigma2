# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RBX2012A: U-Boot 2026.10 (oe-core) for the HK1 RBOX R1: evb-rk3328_defconfig with the A95X Z2 tree (u-boot-hk1rboxr1.cfg; eMMC and SD card, standard boot with
# extlinux.conf), BL31 from hds-tfa-rk3328 and, as TPL, the DDR init of the box (hk1rboxr1-ddr; binman rockchip-tpl entry).
# The result u-boot-rockchip.bin goes at sector 64 of the eMMC or of the card (files/wic/hk1rboxr1.wks).
FILESEXTRAPATHS:prepend:hk1rboxr1 := "${THISDIR}/files:"
SRC_URI:append:hk1rboxr1 = " file://u-boot-hk1rboxr1.cfg file://0001-rockchip-boot_mode-download-key-on-SARADC-channel-0.patch \
    file://hds-rockchip-pachet.py"
DEPENDS:append:hk1rboxr1 = " python3-pyelftools-native python3-setuptools-native gnutls-native"
do_compile[depends] += "${@'hds-tfa-rk3328:do_deploy hk1rboxr1-ddr:do_deploy' if d.getVar('MACHINE') == 'hk1rboxr1' else ''}"
EXTRA_OEMAKE:append:hk1rboxr1 = " BL31=${DEPLOY_DIR_IMAGE}/bl31-rk3328.elf ROCKCHIP_TPL=${DEPLOY_DIR_IMAGE}/rk3318-ddr-hk1rboxr1.bin"
UBOOT_EXTLINUX:hk1rboxr1 = "0"

do_deploy:append:hk1rboxr1() {
	f=$(find ${B} -maxdepth 2 -name u-boot-rockchip.bin | head -1)
	test -n "$f" || bbfatal "HK1 RBOX R1: binman did not make u-boot-rockchip.bin (BL31/ROCKCHIP_TPL?)"
	install -m 0644 "$f" ${DEPLOYDIR}/u-boot-rockchip.bin
	# RBX2212A: everything in front of the system partition in one file (files/wic/hk1rboxr1.wks): with it the box starts from an SD card
	# while its Android stays untouched in the eMMC
	b=$(find ${B} -maxdepth 2 -name u-boot.bin | head -1)
	python3 ${UNPACKDIR}/hds-rockchip-pachet.py card "$f" "$b" ${DEPLOY_DIR_IMAGE}/bl31-rk3328.elf ${DEPLOYDIR}/hk1rboxr1-incarcatoare.bin \
		|| bbfatal "HK1 RBOX R1: the loaders of the card were not packed"
}
