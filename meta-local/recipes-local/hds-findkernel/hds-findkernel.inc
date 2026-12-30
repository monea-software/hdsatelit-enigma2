# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# DPE2212A: the HiSilicon boards start images from a stick or a card (STARTUP with usb0.sdaK), where kernel=/dev/sdaK is only a name.
# The findkerneldevice.sh of the board makers linked /dev/kernel to that name, so with the disks counted differently a kernel package
# was written over the kernel of another image. One script for all of them, in place of the one of each recipe (all were the same).
# Not on the 4.10.12 boards (HD51, H7, H17): their kernel is always in the internal memory.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
