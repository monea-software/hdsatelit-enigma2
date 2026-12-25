# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Driver Wi-Fi USB din feed (hdsatelit-drivere-feed, 11.11.2026, agentul WD), instalat singur cand omul baga stickul.
# Amiko Viper 4K V20, V30, Protek 4K X2 (u57) si V40 (u571): modulul cu -mlong-calls, ca modulele nucleului (motivul in
# dinobot-kernel/linux-dinobot_%.bbappend: zona modulelor e la 32,25 MB de capatul codului nucleului; un modul care
# nimereste la inceputul ei cade cu "relocation out of range"). Driverul e din afara nucleului, deci KCFLAGS (din
# kcflags.inc, dat lui make prin mediu) atinge numai modulul. Pe celelalte masini reteta ramane neschimbata.
KCFLAGS:append:u57 = " -mlong-calls"
KCFLAGS:append:u571 = " -mlong-calls"
KCFLAGS:append:u53 = " -mlong-calls"
KCFLAGS:append:u55 = " -mlong-calls"

# ZER1: fara depanare in driverul Wi-Fi livrat.
PR:append = ".hdszer1"
EXTRA_OEMAKE:append = " CONFIG_RTW_DEBUG=n"

FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://0001-hds-mercusys-usb-ids.patch"
PR:append = ".hds1"

# ZeroCD switches to Wi-Fi through the existing 40-realtek-zerocd udev rule.
# These must be installed with the driver, including on models without the optional driver feed.
RDEPENDS:${PN}:append = " usb-modeswitch usb-modeswitch-data linux-firmware-8821cu"

SRCREV = "7f3b3d614ccf2a169173a60d8640b74006ad6c86"

# Match the version embedded by the maintained driver source.
PV = "5.12.0.4+git"
PKGV = "5.12.0.4+git${GITPKGV}"
PR:append = ".wif2"
SRC_URI += "file://0002-hds-usb-rxagg-mode.patch"

# Every installation of this USB driver receives the tested transport profile.
RDEPENDS:${PN}:append = " hdsatelit-wifi-8821cu"
PR:append = ".wif2b"
python populate_packages:append() {
    for package in d.getVar("PACKAGES").split():
        if package in ("kernel-module-8821cu", "kernel-module-8821cu-" + d.getVar("KERNEL_VERSION")):
            d.appendVar("RDEPENDS:" + package, " hdsatelit-wifi-8821cu")
}

# NOK1212A: module recompilate pentru ABI-ul Novaler 4.4.176.
PR:append:multibox = ".nok44176"
PR:append:multiboxpro = ".nok44176"
PR:append:multiboxse = ".nok44176"

require recipes-local/hds-mv200/abi.inc
