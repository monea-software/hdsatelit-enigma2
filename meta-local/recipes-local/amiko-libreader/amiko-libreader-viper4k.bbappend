# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Amiko Viper 4K V10 (GRD082, 25.12.2026): the rcS S05 script of the maker started the closed board program before our model guard, on
# whatever board the image was put. Same steps in files/, after the guard; a NeoBoot guest leaves the memory of its host alone.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
PR:append = ".hds1"
