# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only

SUMMARY = "IPAudioPro optional tools"
DESCRIPTION = "Provides audio utilities and Python modules for a compatible IPAudioPro plugin. Install the author's plugin separately."
HOMEPAGE = "https://hdsatelit.com"
LICENSE = "MIT"
SECTION = "multimedia"
PR = "r2"
PV = "1.0"

inherit allarch

# Pachetul nu contine codul sau fisierele pluginului autorului.
# Dependintele aleg ABI-ul construit de retetele imaginii.
PKG:${PN} = "enigma2-plugin-extensions-ipaudio-dependinte"
ALLOW_EMPTY:${PN} = "1"
# Umbrela este radacina feedului de extensii; aduce si metapachetul ALSA real.
RDEPENDS:${PN} = "alsa-plugins alsa-utils ffmpeg python3-core python3-cryptography"
