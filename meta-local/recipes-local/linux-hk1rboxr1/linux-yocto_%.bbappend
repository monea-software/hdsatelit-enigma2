# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RBX2012A: the kernel of the HK1 RBOX R1 (machine hk1rboxr1): linux-yocto 6.18 of oe-core, the in-tree arm64 defconfig
# (ARCH_ROCKCHIP, rockchip DRM with the inno HDMI PHY, dw-mmc, stmmac with dwmac-rk, brcmfmac, hantro) as the base, our
# board tree (the mainline A95X Z2 board with the model, LED and remote of the box) and the fragments of HD Satelit OS for
# DVB USB tuners and input, plus rockchip-hk1.cfg. Only on hk1rboxr1.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:${THISDIR}/../linux-hdspc/files:"
COMPATIBLE_MACHINE:hk1rboxr1 = "^hk1rboxr1$"
KMACHINE:hk1rboxr1 = "hk1rboxr1"
KBRANCH:hk1rboxr1 = "v6.18/standard/base"
LINUX_KERNEL_TYPE:hk1rboxr1 = "standard"
# No BSP description of ours in yocto-kernel-cache: the in-tree defconfig is the base (KCONFIG_MODE alldefconfig keeps it)
KBUILD_DEFCONFIG:hk1rboxr1 = "defconfig"
KCONFIG_MODE:hk1rboxr1 = "alldefconfig"
SRC_URI:append:hk1rboxr1 = " file://0001-arm64-dts-rockchip-add-HK1-RBOX-R1.patch \
    file://0002-drm-hdmi-forced-on-without-EDID-1080p-with-sound.patch \
    file://0003-Input-xpad-back-and-menu-buttons-of-Android-gamepads.patch \
    file://0004-net-phy-rockchip-automatic-crossover-on-the-HK1-RBOX-R1.patch file://rockchip-hk1.cfg file://wifi-usb.cfg file://dvb-pc.cfg \
    file://dvb-toate.cfg file://input-pc.cfg"
