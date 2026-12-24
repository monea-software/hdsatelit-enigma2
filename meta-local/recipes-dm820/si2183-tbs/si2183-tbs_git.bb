# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Sursa externa nemodificata: TBS, linux_media, commit TBS6522: Add card.
# Driverul are in antet GPL versiunea 2 sau ulterioara. Nu este ABI-ul Dreambox.
SUMMARY = "Driver experimental TBS Si2183, separat de driverele interne Dreambox"
HOMEPAGE = "https://github.com/tbsdtv/linux_media"
LICENSE = "GPL-2.0-or-later"
LIC_FILES_CHKSUM = "file://COPYING;md5=d7810fab7487fb0aad327b76f1be7cd7"
PV = "1.0+gitc5d03e9c0e"
PR = "r0"
COMPATIBLE_MACHINE = "^(dm820)$"
TBS_REV = "c5d03e9c0eae4c4bcf280b6e734fd89fe3c79d36"
TBS_RAW = "https://raw.githubusercontent.com/tbsdtv/linux_media/${TBS_REV}"
SRC_URI = "${TBS_RAW}/drivers/media/dvb-frontends/si2183.c;name=source;subdir=tbs \
           ${TBS_RAW}/drivers/media/dvb-frontends/si2183.h;name=header;subdir=tbs \
           ${TBS_RAW}/COPYING;name=license;subdir=tbs \
           file://Makefile"
SRC_URI[source.sha256sum] = "c344ffb61067e30ff6d64d9830ff2bb9ed27f73a111e9a6cde75d24ecd5902dd"
SRC_URI[header.sha256sum] = "3567fc9462155aebced72231bd4b42e8a964b439d65cac89498998e385017289"
SRC_URI[license.sha256sum] = "af8067302947c01fd9eee72befa54c7e3ef8a48fecde7fd71277f2290b2bf0f7"
S = "${UNPACKDIR}/tbs"

inherit module

# Identitatea pachetului ramane fixa; dependinta de ABI este cea a clasei module.
KERNEL_MODULE_PACKAGE_SUFFIX = ""

do_configure() {
    install -m 0644 ${UNPACKDIR}/Makefile ${S}/Makefile
}

EXTRA_OEMAKE += "KERNEL_SRC=${STAGING_KERNEL_DIR} KERNEL_PATH=${STAGING_KERNEL_DIR}"
# Aceeasi identitate I2C, interfata diferita. Nu se instaleaza peste modulul inchis
# folosit de bcm7435; nu exista autoload sau dependinta din imagine/feedul intern.
RCONFLICTS:kernel-module-si2183-tbs = "dreambox-dvb-modules-dm820"
EXCLUDE_FROM_WORLD = "1"
