# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120: mkfs.jffs2 comprima nodurile cu zlib la nivelul 3 (compr_zlib.c,
# deflateInit(&strm, 3)); la nivelul 9 radacina 0.8.0 iese cu ~2,3 MiB mai mica (masurat pe nodurile de 4 KiB: 112,8 -> 110,5
# MiB). Nucleul despacheteaza orice nivel, deci pe receptor nu se schimba nimic. Numai mtd-utils-native si numai in constructiile
# care au HDS_JFFS2_ZLIB_9 = "1" (conf/machine/spark.conf). Prin functie anonima, nu prin :spark: native.bbclass goleste
# MACHINEOVERRIDES, iar asa celelalte masini raman cu reteta neschimbata (aceeasi semnatura).
HDS_MTD_FISIERE := "${THISDIR}/files"
python () {
    if d.getVar('HDS_JFFS2_ZLIB_9') == '1' and bb.data.inherits_class('native', d):
        d.prependVar('FILESEXTRAPATHS', d.getVar('HDS_MTD_FISIERE') + ':')
        d.appendVar('SRC_URI', ' file://mkfs-jffs2-zlib-9.patch')
}
