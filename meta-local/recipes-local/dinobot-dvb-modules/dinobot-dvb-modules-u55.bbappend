# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# The u55 drivers (Hitube 4K / Hitube 4K Combo, Hi3798MV200, NAND; HTB1912A 19.12.2026) without the commercial NTFS
# module: the same change as dinobot-dvb-modules-u57.bbappend (the full reason is there: tntfs.ko is license=Commercial
# and cannot be redistributed; NTFS disks are mounted by ntfs-3g through FUSE, CONFIG_FUSE_FS=y in the u55 defconfig
# too, hence the package needs ntfs-3g), plus the 2560x1440 patch of hi_fb.ko.
#
# Archive u55-drivers-4.4.35-20200828 (sha256 9ad56980, read by HTB1912A on 19.12.2026: 44 files, modules with vermagic
# 4.4.35_hi3798mv2x): it has tntfs.ko, the `load` script has exactly one `insmod tntfs.ko` line and exactly one
# `insmod hi_fb.ko` line (no vram0_size), and hi_fb.ko has once each two of the three signatures the OE-Alliance class
# hisi-hifb-wqhd looks for (hifb_set_par adjacent and hifb_disp_setdispsize), as on u53, so the patch applies and the
# guards below pass the same way. The body of do_install:append is the same as in dinobot-dvb-modules-u53.bbappend.
# The build stops with an error, it does not pass silently, if tntfs.ko is no longer in the archive (another archive:
# to be read again before changing anything), if `load` does not have exactly one `insmod tntfs.ko` line, or if tntfs
# is still in the modules folder or in `load` after the change.
# The video memory stays the factory one (load without vram0_size).
# PR with ".hds2" (as on u57, u571 and u53), so the changed package shows in the manifest and in "opkg list-installed".

PR:append = ".hds2"

RDEPENDS:${PN} += "ntfs-3g"

HISI_HIFB_WQHD_PATCH = "1"

do_install:append() {
	extra="${D}${nonarch_base_libdir}/modules/${KV}/extra"
	[ -f "$extra/tntfs.ko" ] || bbfatal "tntfs.ko is no longer in the driver archive of ${PN}; the archive changed, read it again"
	[ "$(grep -c -x 'insmod tntfs\.ko' "$extra/load")" = "1" ] || bbfatal "load of ${PN} does not have exactly one 'insmod tntfs.ko' line"
	rm -f "$extra/tntfs.ko"
	sed -i -e '/^insmod tntfs\.ko$/d' "$extra/load"
	[ ! -e "$extra/tntfs.ko" ] || bbfatal "tntfs.ko is still in the package ${PN}"
	! grep -q tntfs "$extra/load" || bbfatal "load of ${PN} still mentions tntfs"
	# R2K: hi_fb.ko patched by the hisi-hifb-wqhd class (above); the video memory stays the factory one (load without vram0_size)
	ldhds="$(find ${D} -path '*/modules/*/extra/load' | head -1)"
	kohds="$(find ${D} -path '*/modules/*/extra/hi_fb.ko' | head -1)"
	[ -n "$kohds" ] && [ -n "$ldhds" ] || bbfatal "R2K: hi_fb.ko or load missing from ${PN}"
	sed -i -e 's/^insmod hi_fb\.ko video="hi_fb:vram0_size:${HISI_HIFB_WQHD_VRAM0_SIZE}"$/insmod hi_fb.ko/' "$ldhds"
	[ "$(grep -c -x 'insmod hi_fb\.ko' "$ldhds")" = "1" ] || bbfatal "R2K: load of ${PN} does not have exactly one 'insmod hi_fb.ko' line"
	python3 -c 'import sys; d = open(sys.argv[1], "rb").read(); sys.exit(0 if any(bytes.fromhex(n) in d for n in sys.argv[2:]) else 1)' \
		"$kohds" a03500e30a0c52e3 0a0c52e33e0000ca041091e5a03500e3 a03500e3030058e10a0c5793 \
		|| bbfatal "R2K: hi_fb.ko of ${PN} is not patched for 2560x1440 (another archive of the maker: read it again)"
}
