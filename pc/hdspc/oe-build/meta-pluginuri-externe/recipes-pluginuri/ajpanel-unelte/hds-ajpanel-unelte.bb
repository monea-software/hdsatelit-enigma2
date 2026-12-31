# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# All the optional programs that AJPanel 10.8.6 lists under "Optional Dependencies (for more features)": xz, zip,
# p7zip (7za), unrar, bzip2, ffmpeg, requests, Imaging (Pillow) and GNU ar. Each one is also installed alone by the
# AJPanel installer; this empty package installs all of them at once (from Extensions or the web interface).
# The package does not contain AJPanel. The dependencies pick the ABI built by our recipes.

SUMMARY = "AJPanel optional tools"
DESCRIPTION = "Installs command-line tools for AJPanel. Install AJPanel itself separately; this package has no screen."
HOMEPAGE = "https://hdsatelit.com"
LICENSE = "MIT"
SECTION = "console/utils"
PR = "r1"
PV = "1.0"

inherit allarch

PKG:${PN} = "enigma2-plugin-extensions-ajpanel-unelte"
ALLOW_EMPTY:${PN} = "1"
# bzip2 is in the image (and in the public feed of 0.7.7), not in the external feed: recommended, so the package also
# installs on the bases whose feeds do not have it (verifica_dependente_feed_extern.py, 22.11.2026)
RDEPENDS:${PN} = "xz zip p7zip unrar ffmpeg python3-requests python3-pillow opkg-tools"
RRECOMMENDS:${PN} = "bzip2"
