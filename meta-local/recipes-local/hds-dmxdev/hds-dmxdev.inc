# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# LOT2212A (reports RAB1212B, RAS1512K, RAH14127, RAP1312Y, RAA12129, RAH1412U): the closed demux drivers of the HiSilicon
# boards deliver PES data to the section callback of a feed that was closed and reused; the kernel oopsed in
# dvb_dmxdev_section_callback, enigma2 waited for ever and the watchdog restarted the receiver. dvb-core is built in the
# kernel, so the check is made there; no structure changes, the closed modules load as before. The same dmxdev.c in all the
# 4.4.35 and 4.4.176 sources of these boards (tried without fuzz).
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://0001-dvb-core-drop-late-data-of-a-reused-feed.patch"
# LOT2212R (reports RAM1212V, RAF1212B): r8188eu lost 16 KB of low memory at every scan of a stick that is not connected.
SRC_URI += "file://0002-staging-rtl8188eu-free-the-firmware-copy.patch"
# RCG2212A (23.12.2026): "kdmx", not "dmx": kernel-module-mn88472 has the version of the kernel plus ".hdsstat1" (linux-octagon, linux-airdigital
# 4.4.176), and for opkg ".dmx2.hdsstat1" is smaller than the ".hdsstat1" of 0.8.2: the module stayed old after the update, and on the SF8008 it
# was also under the version hdsatelit-tunere-usb asks for (HDS_XBOX_MN_MIN).
# XPD2312A: kdmx3, the xpad driver built in these kernels has the two buttons more (classes/hds-bluetooth-kernel.bbclass).
MACHINE_KERNEL_PR:append = ".kdmx3"
