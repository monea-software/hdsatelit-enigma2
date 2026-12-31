# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# MOD2212A (22.12.2026): the firmware of the MT7610U / MT7650U Wi-Fi 5 USB sticks for the kernels that have their own driver (mt76x0u, since
# 4.19): Edision OS mio 4K, OS mio+ 4K, OS mini 4K (5.15). The driver asks for mediatek/mt7610e.bin and falls back to mediatek/mt7610u.bin.
# oe-core puts both only in linux-firmware-mediatek (17 MB, every MediaTek chip), too much for a stick; these are the same two files, byte
# for byte, of linux-firmware 20261019 (sha256 538d08c0...3953 and 5a4268e9...1760), under the license its WHENCE gives them.
SUMMARY = "Firmware for the MediaTek MT7610U USB Wi-Fi sticks (kernel driver mt76x0u)"
LICENSE = "Firmware-ralink_a_mediatek_company_firmware"
NO_GENERIC_LICENSE[Firmware-ralink_a_mediatek_company_firmware] = "LICENCE.ralink_a_mediatek_company_firmware"
LIC_FILES_CHKSUM = "file://LICENCE.ralink_a_mediatek_company_firmware;md5=728f1a85fd53fd67fa8d7afb080bc435"
PV = "1.0"
PR = "r0"
SRC_URI = "file://mt7610e.bin file://mt7610u.bin file://LICENCE.ralink_a_mediatek_company_firmware"
S = "${UNPACKDIR}"
inherit allarch

do_install() {
    install -d ${D}${nonarch_base_libdir}/firmware/mediatek
    install -m 0644 ${S}/mt7610e.bin ${S}/mt7610u.bin ${D}${nonarch_base_libdir}/firmware/mediatek/
}

FILES:${PN} = "${nonarch_base_libdir}/firmware/mediatek"
RCONFLICTS:${PN} = "linux-firmware-mediatek"
