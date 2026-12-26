# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Uclan Ustym 4K S2 OTT X (machine ustym4ks2ottx, MDD1912B 19.12.2026): no commercial NTFS module, as on Octagon SX88V2
# (octagon-tntfs-3798mv300.bbappend; the full explanation is in octagon-tntfs-3798mv200.bbappend). The machine pulls
# uclan-tntfs-3798mv300 (MACHINE_ESSENTIAL_EXTRA_RDEPENDS with ${HICHIPSET}); same recipe body and same archive as the
# Octagon one (3798mv300-tntfs-20230217, KV 4.4.176). tntfs.ko is license=Commercial and cannot be redistributed; we drop
# it and tntfs.conf, the package stays empty (ALLOW_EMPTY) and pulls ntfs-3g (NTFS disks via FUSE; defconfig
# ustym4ks2ottx: CONFIG_FUSE_FS=y).

PR:append = ".hds1"

ALLOW_EMPTY:${PN} = "1"

RDEPENDS:${PN} += "ntfs-3g"

do_install:append() {
	[ -f "${D}/lib/modules/${KV}/extra/tntfs.ko" ] || bbfatal "tntfs.ko is no longer where we know it in ${PN}; read again"
	[ -f "${D}${sysconfdir}/modules-load.d/tntfs.conf" ] || bbfatal "tntfs.conf is no longer where we know it in ${PN}; read again"
	rm -f "${D}/lib/modules/${KV}/extra/tntfs.ko" "${D}${sysconfdir}/modules-load.d/tntfs.conf"
	find "${D}" -mindepth 1 -depth -type d -empty -delete
	rest=$(find "${D}" -mindepth 1 ! -type d)
	[ -z "$rest" ] || bbfatal "package ${PN} still has: $rest"
}
