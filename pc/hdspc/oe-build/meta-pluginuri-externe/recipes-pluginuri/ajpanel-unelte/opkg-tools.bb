# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# enigma2-plugin-extensions-opkg-tools: the package that AJPanel 10.8.6 installs first when "ar -V" does not print
# "GNU ar" (then it tries "binutils"). The GNU ar program comes from the oe-core binutils recipe (binutils_2.47.bb),
# built by us for each processor; its update-alternatives priority (100) is above the BusyBox applet (50), so
# /usr/bin/ar becomes GNU ar once binutils is installed. This empty compatibility package only pulls binutils.

SUMMARY = "GNU ar for IPK packages"
DESCRIPTION = "Installs GNU ar from binutils for reading and creating IPK and DEB packages. This package has no screen."
HOMEPAGE = "https://hdsatelit.com"
LICENSE = "MIT"
SECTION = "console/utils"
PR = "r1"
PV = "2.47"

inherit allarch

PKG:${PN} = "enigma2-plugin-extensions-opkg-tools"
ALLOW_EMPTY:${PN} = "1"
RDEPENDS:${PN} = "binutils"
