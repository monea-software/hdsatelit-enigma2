# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only

# On 32-bit ARM, request the large Wi-Fi module before smaller modules
# fragment the kernel's module mapping area. Only ship the hook with this driver.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:arm = " file://S03zz-hds-8852bu"
PR:append:arm = ".hds1"

do_install:append:arm() {
    install -d ${D}${sysconfdir}/rcS.d
    install -m 0755 ${UNPACKDIR}/S03zz-hds-8852bu ${D}${sysconfdir}/rcS.d/
}

FILES:${PN}:append:arm = " ${sysconfdir}/rcS.d/S03zz-hds-8852bu"

#
# Driver Wi-Fi USB din feed (hdsatelit-drivere-feed, 11.11.2026, agentul WD), instalat singur cand omul baga stickul.
# Amiko Viper 4K V20, V30, Protek 4K X2 (u57) si V40 (u571): modulul cu -mlong-calls, ca modulele nucleului (motivul in
# dinobot-kernel/linux-dinobot_%.bbappend: zona modulelor e la 32,25 MB de capatul codului nucleului; un modul care
# nimereste la inceputul ei cade cu "relocation out of range"). Driverul e din afara nucleului, deci KCFLAGS (din
# kcflags.inc, dat lui make prin mediu) atinge numai modulul. Pe celelalte masini reteta ramane neschimbata.
KCFLAGS:append:u57 = " -mlong-calls"
KCFLAGS:append:u571 = " -mlong-calls"
KCFLAGS:append:u53 = " -mlong-calls"

# NOK1212A: module recompilate pentru ABI-ul Novaler 4.4.176.
PR:append:multibox = ".nok44176"
PR:append:multiboxpro = ".nok44176"
PR:append:multiboxse = ".nok44176"
KCFLAGS:append:u53 = " -mlong-calls"
KCFLAGS:append:u55 = " -mlong-calls"

require recipes-local/hds-mv200/abi.inc
