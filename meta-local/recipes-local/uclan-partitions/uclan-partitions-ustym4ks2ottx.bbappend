# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Uclan Ustym 4K S2 OTT X (machine ustym4ks2ottx, MDD1912B 19.12.2026): the flash-apploader script is removed from the
# image, exactly as for Ustym 4K PRO (uclan-partitions-ustym4kpro.bbappend), V20, V10 and SF8008.
#
# Why: uclan-partitions-ustym4ks2ottx (meta-uclan, pulled by MACHINE_ESSENTIAL_EXTRA_RDEPENDS of uclan-hisi.inc; same
# recipe body as uclan-partitions-ustym4kpro, archive ustym4ks2ottx-partitions-20230217) installs
# /etc/init.d/flash-apploader, started at every boot (S90), which rewrites the loader partition when it differs from
# /usr/share/apploader.bin. The loader partition is the safety net of the box; our image never writes it
# (REGULI-FLASH-RECEPTOR.md).
# What: no update-rc.d, the script deleted, only bootargs.bin, fastboot.bin and apploader.bin stay; the build stops if
# the recipe changed.
PR:append = ".hds1"

INHIBIT_UPDATERCD_BBCLASS = "1"

do_install:append() {
    [ -f ${D}${sysconfdir}/init.d/flash-apploader ] || \
        bbfatal "HDSatelit: recipe ${PN} no longer installs /etc/init.d/flash-apploader; review this bbappend"
    rm -f ${D}${sysconfdir}/init.d/flash-apploader
    rmdir ${D}${sysconfdir}/init.d ${D}${sysconfdir} 2>/dev/null || true
    # Guard: only the three data files in /usr/share remain in the package.
    rest=$(find ${D} ! -type d ! -path ${D}/usr/share/bootargs.bin ! -path ${D}/usr/share/fastboot.bin \
        ! -path ${D}/usr/share/apploader.bin)
    if [ -n "$rest" ]; then
        bbfatal "HDSatelit: package ${PN} still has something besides bootargs.bin, fastboot.bin and apploader.bin: $rest"
    fi
    for f in bootargs.bin fastboot.bin apploader.bin; do
        [ -s ${D}/usr/share/$f ] || bbfatal "HDSatelit: /usr/share/$f missing from package ${PN}"
    done
}
