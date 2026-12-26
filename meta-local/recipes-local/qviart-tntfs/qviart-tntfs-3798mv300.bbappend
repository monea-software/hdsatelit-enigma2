# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Qviart OG 2S 4K (machine og2s4k, OGS1712A 17.12.2026): without the commercial NTFS module, as on the SF8008
# (octagon-tntfs-3798mv200.bbappend has the full reason). The machine pulls qviart-tntfs-3798mv300 (MACHINE_ESSENTIAL_EXTRA_RDEPENDS
# with ${HICHIPSET}; archive 3798mv300-tntfs-20230217, KV 4.4.176). tntfs.ko has license=Commercial (Tuxera NTFS driver) and
# cannot be redistributed; /etc/modules-load.d/tntfs.conf loads it. Both go away; the package stays empty (ALLOW_EMPTY), so
# the dependency of the machine is met. NTFS disks are mounted by ntfs-3g through FUSE (defconfig og2s4k: CONFIG_FUSE_FS=y).
# The build stops with an error if tntfs.ko or tntfs.conf are no longer where we know them, or if anything stays in the package.

PR:append = ".hds1"

ALLOW_EMPTY:${PN} = "1"

RDEPENDS:${PN} += "ntfs-3g"

do_install:append() {
	[ -f "${D}/lib/modules/${KV}/extra/tntfs.ko" ] || bbfatal "tntfs.ko is no longer where we know it in ${PN}; read the recipe again"
	[ -f "${D}${sysconfdir}/modules-load.d/tntfs.conf" ] || bbfatal "tntfs.conf is no longer where we know it in ${PN}; read the recipe again"
	rm -f "${D}/lib/modules/${KV}/extra/tntfs.ko" "${D}${sysconfdir}/modules-load.d/tntfs.conf"
	find "${D}" -mindepth 1 -depth -type d -empty -delete
	rest=$(find "${D}" -mindepth 1 ! -type d)
	[ -z "$rest" ] || bbfatal "left in package ${PN}: $rest"
}
