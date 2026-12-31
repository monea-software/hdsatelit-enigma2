# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Reboot reason for the boot firmware of the Amlogic GX boxes"
DESCRIPTION = "The vendor U-Boot starts the SD card only when the reset came with the reason 'update'. The PSCI driver of the \
mainline kernel drops the string of the restart, so every restart of the X96 mini ended in Android (seen on 30.12.2026). \
This module passes the reason in the first argument of PSCI SYSTEM_RESET, as the drivers of the vendor kernels do; the \
numbers are the interface of the firmware (public Amlogic kernel and U-Boot sources), the code is ours. Loaded by the \
initramfs of the card, so it serves the boot menu, the recovery and every slot."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://amlgx-reboot-reason.c;beginline=1;endline=1;md5=fcab174c20ea2e2bc0be64b493708266"
COMPATIBLE_MACHINE = "^amlgx$"
FILESEXTRAPATHS:prepend := "${THISDIR}/files/amlgx-reboot-reason:"
SRC_URI = "file://amlgx-reboot-reason.c file://Makefile"
S = "${UNPACKDIR}"
PR = "r0"

inherit module

MAKE_TARGETS = "modules"
do_install() {
    install -Dm0644 ${S}/amlgx-reboot-reason.ko ${D}${nonarch_base_libdir}/modules/${KERNEL_VERSION}/updates/amlgx-reboot-reason.ko
}
