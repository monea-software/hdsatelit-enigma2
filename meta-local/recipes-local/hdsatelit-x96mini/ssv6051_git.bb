# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "iComm SSV6051P SDIO WLAN driver for the internal Wi-Fi of the X96 mini"
DESCRIPTION = "The X96 mini S905W carries an iComm SSV6051P on SDIO (3030:3030, read with adb on both boxes of Eduard), \
which has no driver in mainline Linux. This is the vendor driver of South Silicon Valley / iComm (GPL) as ported to \
current kernels by github.com/eloirotava/6051 (tested there on RK3229 with Linux 6.18), built for the amlgx kernel \
(Linux 7.3.4) with one patch: strscpy instead of strncpy, which Linux 7 no longer declares. CTV1912A, 20.12.2026: \
compiled for linux 7.3.4 with the amlgx config and the OE 6.0 cross compiler (proba_wifi_ssv6051.sh), every symbol it \
needs exported there; not yet proved on the box."
HOMEPAGE = "https://github.com/eloirotava/6051"
# The sources carry the GPL v3 or later header of iComm (no licence file); MODULE_LICENSE says "Dual BSD/GPL".
# ssv6051-sw.bin, the closed firmware of the chip (no source, no licence), comes from ssv6051-firmware_1.0.bb (LICENSE
# CLOSED, vendor catalog x96mini): a recipe of its own, so every package of this one is GPL only.
LICENSE = "GPL-3.0-or-later"
LIC_FILES_CHKSUM = "file://ssv6051-generic-wlan.c;beginline=1;endline=15;md5=a20ddb9ad031d7af8f2ecd94e11600db"

SRC_URI = "git://github.com/eloirotava/6051.git;protocol=https;branch=main;destsuffix=${BP} \
           file://0001-smac-strscpy-instead-of-strncpy.patch \
           file://ssv6051-wifi.cfg"
SRCREV = "d6718be301635f9aade72000f978f81aa53acb3a"
# a fixed version: "+git" would make OE append the Git count and hash, which the vendor catalog cannot know before a build
PV = "1.0"
PR = "r0"

FILESEXTRAPATHS:prepend := "${THISDIR}/ssv6051:"
COMPATIBLE_MACHINE = "^(x96mini)$"

inherit module

# The kernel build system directly, as in the compile test: their Makefile's own "modules" target runs the host strip
# on the arm64 module and asks the running kernel. KBUILD_TOP of their Makefile is $(PWD), so PWD names the sources.
MAKE_TARGETS = "-C ${STAGING_KERNEL_DIR} M=${S} PWD=${S} modules"

do_install() {
    install -Dm0644 ${S}/ssv6051.ko ${D}${nonarch_base_libdir}/modules/${KERNEL_VERSION}/extra/ssv6051.ko
    # The driver reads /lib/firmware/ssv6051-wifi.cfg (DEFAULT_CFG_PATH) and loads ssv6051-sw.bin (ssv6051-firmware)
    install -Dm0644 ${UNPACKDIR}/ssv6051-wifi.cfg ${D}${nonarch_base_libdir}/firmware/ssv6051-wifi.cfg
}

# our cfg (written here) in ${PN}; the module loads by its SDIO table (MODULE_DEVICE_TABLE sdio 3030:3030); the machine
# recommends the module, ${PN} and ssv6051-firmware together (x96mini.conf)
FILES:${PN} += "${nonarch_base_libdir}/firmware/ssv6051-wifi.cfg"
RRECOMMENDS:${PN} += "ssv6051-firmware"
