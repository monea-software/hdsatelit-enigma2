# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Pachet optional. Sursa pluginului ramane separata de codul imaginii.
SUMMARY = "LCD4Linux pentru afisaje si rame foto, instalabil separat"
HOMEPAGE = "https://github.com/oe-alliance-plugins/LCD4linux"
LICENSE = "NPOSL-3.0"
LIC_FILES_CHKSUM = " \
    file://../LICENSE.txt;md5=a06300d1389bd32f84faeb97b6f6771f \
    file://${COMMON_LICENSE_DIR}/NPOSL-3.0;md5=42f47bd574b2eb4a27f42dde3f85d0b2 \
"

SRCREV = "9f3351763cd8e02f03f49e66ef24aaf7eb5db74a"
PV = "5.0.43+git"
# Pastreaza ordinea versiunilor pentru cei care au deja pluginul instalat.
PKGV = "V${GITPKGVTAG}"
PR = "r3.hds1"

# Importurile obligatorii, inclusiv cele pentru ramele USB. Integrarile cu alte
# pluginuri sunt optionale in sursa si nu instaleaza acele pluginuri.
# libusb1 = numele pachetului la rezolvare; in IPK devine singur libusb-1.0-0 (redenumirea debian vine la impachetare).
# Numele debian scris aici nu il furnizeaza nimic (VDU0612A, 06.12.2026: Vu+ Duo2 cadea la hdsatelit-base cu
# "Nothing RPROVIDES 'libusb-1.0-0'"). libusb-0.1-4 merge, fiindca OE-A il pune in RPROVIDES la libusb-compat.
RDEPENDS:${PN} = " \
    enigma2-hdsatelit dpflib libusb-0.1-4 libusb1 \
    python3-core python3-codecs python3-ctypes python3-datetime python3-email \
    python3-fcntl python3-html python3-image python3-io python3-json \
    python3-misc python3-netclient python3-netserver python3-shell \
    python3-threading python3-unixadmin python3-xml \
    python3-icalendar python3-mutagen python3-pillow python3-pyusb \
    python3-requests python3-simplejson python3-soco python3-twisted-web \
"
RDEPENDS:${PN}:append:vuduo2 = " png-util"

# Textul integral si nota originala sunt in pachetul instalat, chiar daca feedul
# elimina pachetele -doc. Arhivatorul pastreaza separat sursa NPOSL si reteta.
COPYLEFT_LICENSE_INCLUDE:append = " NPOSL-3.0"
OEA_PACKAGE_KEEP:append = " ${PN}-src"
do_install:append() {
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/../LICENSE.txt ${D}${datadir}/licenses/${PN}/LICENSE.upstream.txt
    install -m 0644 ${COMMON_LICENSE_DIR}/NPOSL-3.0 ${D}${datadir}/licenses/${PN}/NPOSL-3.0.txt
}
FILES:${PN} += "${datadir}/licenses/${PN}"

# LCD1412A: the disk of a Samsung SPF photo frame (Mass Storage, before LCD4linux switches it to Mini Monitor) is not
# mounted by udev; enigma2 leaves it alone too (Components/Harddisk.isPhotoFrameStorage, with LCD4linux installed).
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append = " file://zz-hds-rame-foto.rules"
do_install:append() {
    install -d ${D}${sysconfdir}/udev/rules.d
    install -m 0644 ${UNPACKDIR}/zz-hds-rame-foto.rules ${D}${sysconfdir}/udev/rules.d/zz-hds-rame-foto.rules
}
FILES:${PN} += "${sysconfdir}/udev/rules.d/zz-hds-rame-foto.rules"
