# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Qviart OG 2S 4K (machine og2s4k, OGS1712A 17.12.2026): the flash-apploader script is left out of the image, as on the
# SF8008 (octagon-partitions-sf8008.bbappend; the full reason is in dinobot-partitions-hisi3798mv200.bbappend).
# The package qviart-partitions-og2s4k (archive og2s4k-partitions-20230710, pulled by the machine through
# MACHINE_ESSENTIAL_EXTRA_RDEPENDS of qviart-hisi.inc) installs /etc/init.d/flash-apploader, started at every boot (S90),
# which rewrites the loader partition with dd when its first 4 MiB differ from /usr/share/apploader.bin. The loader
# partition is the safety net of the receiver (and its recovery menu); our image never writes it (REGULI-FLASH-RECEPTOR).
# No rcS link (INHIBIT_UPDATERCD_BBCLASS), the script removed, only the three known data files stay: bootargs.bin,
# fastboot.bin, apploader.bin (they write nothing by themselves; do_deploy of the recipe is not touched).
# The build stops with an error if the script is no longer where we know it or if anything else stays in the package.

PR:append = ".hds1"

INHIBIT_UPDATERCD_BBCLASS = "1"

do_install:append() {
    [ -f ${D}${sysconfdir}/init.d/flash-apploader ] || \
        bbfatal "HDSatelit: recipe ${PN} no longer installs /etc/init.d/flash-apploader; review this bbappend"
    rm -f ${D}${sysconfdir}/init.d/flash-apploader
    rmdir ${D}${sysconfdir}/init.d ${D}${sysconfdir} 2>/dev/null || true
    rest=$(find ${D} ! -type d ! -path ${D}/usr/share/bootargs.bin ! -path ${D}/usr/share/fastboot.bin ! -path ${D}/usr/share/apploader.bin)
    if [ -n "$rest" ]; then
        bbfatal "HDSatelit: something other than bootargs.bin, fastboot.bin, apploader.bin stayed in ${PN}: $rest"
    fi
    for f in bootargs.bin fastboot.bin apploader.bin; do
        [ -s ${D}/usr/share/$f ] || bbfatal "HDSatelit: /usr/share/$f is missing from ${PN}"
    done
}
