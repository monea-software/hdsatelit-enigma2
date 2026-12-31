# SPDX-License-Identifier: GPL-2.0-only
# One MAC address per box also where the maker burned none (files/amlgx-ethaddr takes the place of the BSP script).
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
PR:append:amlgx = ".hds1"
