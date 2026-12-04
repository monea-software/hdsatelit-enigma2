# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Selectia LCD4Linux pentru construirea feedului optional"
LICENSE = "MIT"
inherit packagegroup

# Se construieste explicit pentru feed. Nu se adauga in IMAGE_INSTALL sau in
# hdsatelit-base. Dependintele aduc si modulele care nu sunt in imagine.
RDEPENDS:${PN} = "enigma2-plugin-extensions-lcd4linux"
