# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RBX2012A: Trusted Firmware-A BL31 for the RK3328/RK3318 (HK1 RBOX R1). The environment has no meta-arm, so this small
# recipe builds only bl31.elf (PLAT=rk3328, release) with the target aarch64 compiler and puts it in the deploy directory,
# where U-Boot's binman takes it (BL31=...). Open source (BSD-3-Clause), from the official TF-A repository, tag v2.14.0.
SUMMARY = "Trusted Firmware-A BL31 for Rockchip RK3328 (HK1 RBOX R1)"
LICENSE = "BSD-3-Clause"
LIC_FILES_CHKSUM = "file://docs/license.rst;md5=6ed7bace7b0bc63021c6eba7b524039e"
COMPATIBLE_MACHINE = "^hk1rboxr1$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

SRC_URI = "git://github.com/ARM-software/arm-trusted-firmware.git;protocol=https;branch=master;nobranch=1"
# v2.14.0
SRCREV = "1d5aa939bc8d3d892e2ed9945fa50e36a1a924cc"
# no S here: OE refuses S = ".../git" at do_unpack, the default of bitbake.conf is the git checkout
B = "${WORKDIR}/build"

inherit deploy
INHIBIT_DEFAULT_DEPS = "1"
DEPENDS = "virtual/cross-cc"
# bare metal firmware: no target libc, no hash style or security flags of the distribution
TOOLCHAIN = "gcc"
CFLAGS[unexport] = "1"
LDFLAGS[unexport] = "1"
AS[unexport] = "1"
LD[unexport] = "1"

do_configure[noexec] = "1"
do_compile() {
	# RBX2212A, tried on this source with a plain cross compiler: TF-A takes ${CROSS_COMPILE}gcc itself (the CC of OE brings sysroot and
	# distribution flags); a gcc that turns on the 843419 linker workaround by itself pads the 4 KiB PMU SRAM section ("region PMUSRAM
	# overflowed by 8 bytes", rk3328 does not ask for this workaround); E=0: a warning of a newer gcc does not stop the build
	unset CC CXX CPP AS LD AR NM OBJCOPY OBJDUMP RANLIB STRIP READELF CFLAGS CXXFLAGS CPPFLAGS LDFLAGS ASFLAGS
	oe_runmake -C ${S} CROSS_COMPILE=${TARGET_PREFIX} PLAT=rk3328 DEBUG=0 E=0 BUILD_BASE=${B} LDFLAGS=-mno-fix-cortex-a53-843419 bl31
}
do_install[noexec] = "1"
do_deploy() {
	install -d ${DEPLOYDIR}
	install -m 0644 ${B}/rk3328/release/bl31/bl31.elf ${DEPLOYDIR}/bl31-rk3328.elf
}
addtask deploy after do_compile
ALLOW_EMPTY:${PN} = "1"
