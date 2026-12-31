# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Fraunhofer MPEG-H audio decoder library"
HOMEPAGE = "https://github.com/Fraunhofer-IIS/mpeghdec"
LICENSE = "LicenseRef-Fraunhofer-FDK-MPEG-H"
NO_GENERIC_LICENSE[Fraunhofer-FDK-MPEG-H] = "LICENSE.txt"
LIC_FILES_CHKSUM = "file://LICENSE.txt;md5=ed8f10e4875bf3f192608f73aff6ddf2"
PR = "r1"
SRC_URI = "git://github.com/Fraunhofer-IIS/mpeghdec.git;protocol=https;branch=main"
SRCREV = "4448b69738da2fa5f2f2f2b0ce29eea32509e046"
inherit cmake pkgconfig
# Dependencies in FetchContent belong to the demo programs, which are disabled.
EXTRA_OECMAKE = "-DBUILD_SHARED_LIBS=ON -Dmpeghdec_BUILD_BINARIES=OFF -Dmpeghdec_BUILD_UIMANAGER=OFF -DFETCHCONTENT_FULLY_DISCONNECTED=ON"
SOLIBS = ".so"
FILES_SOLIBSDEV = ""
FILES:${PN}-dev += "${datadir}/pkgconfig"
do_install:append() {
    install -d ${D}${datadir}/licenses/mpeghdec
    install -m 0644 ${S}/LICENSE.txt ${D}${datadir}/licenses/mpeghdec/LICENSE.txt
}
