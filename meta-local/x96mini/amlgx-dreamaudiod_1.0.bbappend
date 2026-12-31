# SPDX-License-Identifier: GPL-2.0-only
# Sound at once after another film or channel: the service waits while the kernel holds the output for the clock.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://dreamaudiod-wait-while-held.patch;striplevel=1"
PR:append = ".hds1"
