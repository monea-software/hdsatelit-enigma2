# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Firmware of the iComm SSV6051P SDIO WLAN of the X96 mini (closed, no source)"
DESCRIPTION = "ssv6051-sw.bin as the driver port github.com/eloirotava/6051 ships it, the pair of ssv6051_git.bb (same \
SRCREV). Closed firmware of the chip maker, used as it is (as the boxes' Android does; its copy there has another md5). \
In the vendor catalog x96mini (hds-vendor-spec/amlogic-gx.py) and HDS_VENDOR_PACHETE_INCHISE[x96mini]. CTV1912A, 20.12.2026."
LICENSE = "CLOSED"
SRC_URI = "git://github.com/eloirotava/6051.git;protocol=https;branch=main;destsuffix=${BP}"
SRCREV = "d6718be301635f9aade72000f978f81aa53acb3a"
COMPATIBLE_MACHINE = "^(x96mini)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
INHIBIT_DEFAULT_DEPS = "1"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -Dm0644 ${S}/ssv6051-sw.bin ${D}${nonarch_base_libdir}/firmware/ssv6051-sw.bin
}
FILES:${PN} = "${nonarch_base_libdir}/firmware/ssv6051-sw.bin"
