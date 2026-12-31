# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# MOD2212A (23.12.2026): the package hdsatelit-wifi-8821cu for the machines whose kernel has the driver itself (HK1 RBOX R1, mainline 6.18; X96 mini, 7.3.4 with the LibreELEC configuration, CONFIG_RTW88_8821CU=m).
# The out-of-tree Realtek driver of hdsatelit-wifi-8821cu.bb is for the 3.x-5.15 kernels of the vendors.
SUMMARY = "RTL8811CU and RTL8821CU USB Wi-Fi: the driver of the kernel (rtw88) and its firmware"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
# before the inherit: afterwards packagegroup has already taken allarch, and the package would go to every receiver
PACKAGE_ARCH = "${MACHINE_ARCH}"
inherit packagegroup
COMPATIBLE_MACHINE = "^(hk1rboxr1|x96mini)$"
PROVIDES += "hdsatelit-wifi-8821cu"
PACKAGES = "hdsatelit-wifi-8821cu"
RDEPENDS:hdsatelit-wifi-8821cu = "hdsatelit-wifi-usb kernel-module-rtw88-8821cu linux-firmware-rtl8821"
