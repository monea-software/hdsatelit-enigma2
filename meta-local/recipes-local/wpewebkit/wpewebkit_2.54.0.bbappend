# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# MOD2212A (22.12.2026): the GStreamer guard (GNF0312A: without it the browser and YouTube TV close when a film starts, "eroare: proces-web") from
# the source on the machines that compile their browser for the first time in 0.8.2. The others take WebKit from sstate, one of the 7 libraries
# whose sum is in oe-build/garda-webkit/garzi.json, and get the binary guard at do_rootfs (GRD2112A); a library compiled now can have another sum
# and would stay without it, silently. Only overrides here, one row for each machine, so the signature of every other machine stays the same;
# a machine goes on this list before its first compile, never after. The revision ".factory1" is what unelte/paznic/poarta_garda_webkit.py asks
# for, and opkg takes it as newer than "+garda1". The patch is GNF0312A c8738f506; no published image had it before 0.8.2.
HDS_WEBKIT_GARDA_SURSA = "file://0040-GStreamer-null-element-factory.patch"

# our recipe (recipes-local/wpewebkit)
SRC_URI:append:osmio4k = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:osmio4k = ".factory1"
SRC_URI:append:osmini4k = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:osmini4k = ".factory1"
SRC_URI:append:u55 = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:u55 = ".factory1"
SRC_URI:append:sx88v2 = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:sx88v2 = ".factory1"
SRC_URI:append:ustym4ks2ottx = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:ustym4ks2ottx = ".factory1"
SRC_URI:append:formuler1 = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:formuler1 = ".factory1"
SRC_URI:append:dm820 = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:dm820 = ".factory1"
SRC_URI:append:dm7080 = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:dm7080 = ".factory1"
SRC_URI:append:inihde = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:inihde = ".factory1"
SRC_URI:append:dm8000 = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:dm8000 = ".factory1"
# the three boards of the old Zgemma receivers (ZSS1012A): never built before 24.12.2026 (MOD2212A)
SRC_URI:append:sh1 = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:sh1 = ".factory1"
SRC_URI:append:lc = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:lc = ".factory1"
SRC_URI:append:h3 = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:h3 = ".factory1"
SRC_URI:append:hk1rboxr1 = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:hk1rboxr1 = ".factory1"

# HD Satelit OS (x86-64): no binary guard exists for it, and the road to the crash is open there too: the board sinks (dvbmediasink) are in the
# image and the browser starts with HDS_DECODOR + WEBKIT_GST_QUIRKS=hdsdvb (Components/HdsDecodorWeb.py), so configureElement asks isBoardSink
SRC_URI:append:hdspc = " ${HDS_WEBKIT_GARDA_SURSA}"
PR:append:hdspc = ".factory1"

# the recipe of OE-Alliance (2.54.0+git, the environments of the TV boxes): its package revision is PKGR
FILESEXTRAPATHS:prepend:starnet-twin4000 := "${THISDIR}/files:"
SRC_URI:append:starnet-twin4000 = " ${HDS_WEBKIT_GARDA_SURSA}"
PKGR:append:starnet-twin4000 = ".factory1"
FILESEXTRAPATHS:prepend:x96mini := "${THISDIR}/files:"
SRC_URI:append:x96mini = " ${HDS_WEBKIT_GARDA_SURSA}"
PKGR:append:x96mini = ".factory1"
# GTX Combo by its MACHINE, not by override: X-CYBER carries the override gtxcombo too, and its browser comes from sstate with a known sum
HDS_WEBKIT_GARDA_DOSAR := "${THISDIR}/files"
python () {
    if d.getVar('MACHINE') == 'gtxcombo':
        d.prependVar('FILESEXTRAPATHS', d.getVar('HDS_WEBKIT_GARDA_DOSAR') + ':')
        d.appendVar('SRC_URI', ' ' + d.getVar('HDS_WEBKIT_GARDA_SURSA'))
        d.appendVar('PKGR', '.factory1')
}
