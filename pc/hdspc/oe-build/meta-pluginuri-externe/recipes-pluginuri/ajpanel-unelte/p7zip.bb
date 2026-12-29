# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# p7zip: the package name that plugins ask for when they need the 7za program (AJPanel 10.8.6 runs
# "opkg install p7zip", then "which 7za"). OE-Alliance 6.0 has no p7zip recipe any more; meta-oe builds 7zip 26.05
# (recipes-extended/7zip/7zip_26.05.bb); its package "7zip" holds /usr/bin/7za (7z, 7zr and lib7z.so are in
# "7zip-full", recommended). This empty compatibility package only pulls 7zip, built by us from its source for each
# processor (the same 7zip 26.05-r0 already in the external feed); no binary is copied and no link to another ABI.

SUMMARY = "7-Zip compatibility package"
DESCRIPTION = "Provides 7za through 7-Zip for plugins that request p7zip. This package has no screen."
HOMEPAGE = "https://hdsatelit.com"
LICENSE = "MIT"
SECTION = "console/utils"
PR = "r1"
PV = "26.05"

inherit allarch

ALLOW_EMPTY:${PN} = "1"
RDEPENDS:${PN} = "7zip (>= 26.05)"
RRECOMMENDS:${PN} = "7zip-full"
