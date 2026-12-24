# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RBX2012A: the DDR init of the HK1 RBOX R1 (closed Rockchip blob, LPDDR3), read from the idbloader of the box itself
# (sector 64 of its eMMC, 28672 bytes, sha256 521e386474f13d1a...; byte for byte the TPL Armbian rk3318-box starts the box
# with; the rkbin rk3328 DDR v1.22 blobs do not start this memory: "Download Boot Fail, check ddr"). Only deployed for
# U-Boot's binman (ROCKCHIP_TPL=...), never installed in the root filesystem.
SUMMARY = "DDR init (TPL) of the HK1 RBOX R1, Rockchip closed binary"
LICENSE = "CLOSED"
COMPATIBLE_MACHINE = "^hk1rboxr1$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
SRC_URI = "file://rk3318-ddr-hk1rboxr1.bin"
S = "${UNPACKDIR}"
inherit deploy
INHIBIT_DEFAULT_DEPS = "1"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install[noexec] = "1"
do_deploy() {
	install -d ${DEPLOYDIR}
	install -m 0644 ${S}/rk3318-ddr-hk1rboxr1.bin ${DEPLOYDIR}/rk3318-ddr-hk1rboxr1.bin
}
addtask deploy after do_compile
ALLOW_EMPTY:${PN} = "1"
