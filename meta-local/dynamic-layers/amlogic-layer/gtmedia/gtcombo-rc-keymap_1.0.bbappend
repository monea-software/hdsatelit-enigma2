# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# HK1 BOX S905X3 (hk1box, AML1312A, 13.12.2026): masina are override-ul gtcombo, deci COMPATIBLE_MACHINE ^gtcombo$ al
# retetei se potriveste si ea cauta ${MACHINE}.toml (hk1box.toml) la parsare. Telecomanda cutiei vine din
# hdsatelit-cutie-card; reteta GT Combo (cu trezirea din firmware-ul AO GT Media) nu e a cutiei.
COMPATIBLE_MACHINE:hk1box = "(^$)"
# STARNET Twin 4000 (starnet-twin4000, TWF1712A, 17.12.2026): the same recipe looks for ${MACHINE}.toml; ours has the STARNET
# handset (NEC 0x6e) with the power key known so far (files/starnet-twin4000/starnet-twin4000.toml).
FILESEXTRAPATHS:prepend:starnet-twin4000 := "${THISDIR}/files/starnet-twin4000:"
# TWF1712B (17.12.2026): starnet-twin4000.toml is the learning table (unelte/telecomanda_starnet_twin4000.py): the power
# key 0x6e40, a placeholder key for each of the other 255 commands of the STARNET address 0x6e, and the GT Media handset.
# gtx-ir-wake (this recipe) gives the always-on CPU the GT Media power key 0xee11fc03 on every board with the compatible
# gtmedia,gt-combo; on the Twin 4000 the power key that wakes it is the STARNET one, 0xbf40916e (NEC bytes on the wire:
# address 6e, inverse 91, command 40, inverse bf; the remotewakeup of the receiver).
do_configure:prepend:starnet-twin4000() {
    sed -i 's/u32 power_key = 0xee11fc03;/u32 power_key = 0xbf40916e;/' ${S}/gtx-ir-wake.c
    grep -q 'u32 power_key = 0xbf40916e;' ${S}/gtx-ir-wake.c || bbfatal "starnet-twin4000: gtx-ir-wake.c has no GT Media power key to replace"
}
# The table and the wake key above change the content of gtcombo-rc-keymap and kernel-module-gtx-ir-wake on this machine
# only: a version of their own, so a package built before (1.0-r2, the power key alone) is never taken for this one.
# TWN1912A (19.12.2026): the table also carries the maker's STARNET handset (NEC extended 0x449b, 33 keys)
# TCB2312A (24.12.2026): the 47 real keys of the STARNET handset (0x6e) and the "senator" handset (0x6b8e), sent by amrrome
PR:append:starnet-twin4000 = ".twn2412a"
