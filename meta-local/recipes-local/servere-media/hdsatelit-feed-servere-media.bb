# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# JLF1312A (13.12.2026, 0.8.2): tinta de constructie pentru pachetele serverelor media din feed; nu se instaleaza in imagine.
# DLNA (MiniDLNA, Gerbera) pe toate arhitecturile; Jellyfin numai pe aarch64 (pe ARM 32 nu porneste: masurat pe .133 si
# .122, STADIU-JLF1312A.md); Navidrome cand reteta lui e gata.
SUMMARY = "HD Satelit: serverele media optionale (tinta feedului)"
LICENSE = "MIT"
inherit packagegroup
PACKAGE_ARCH = "${TUNE_PKGARCH}"
RDEPENDS:${PN} = "hds-servere-media minidlna gerbera"
RDEPENDS:${PN}:append:aarch64 = " jellyfin-server"
