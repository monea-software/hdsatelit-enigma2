# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCX1112A: firmware-ul tunerelor DVB pentru calculator (nu la cerere: imaginea trebuie sa vada tunerul din prima).
# Din linux-firmware (aceeasi comitere ca firmware-dvb-fe-ds3000 din OE-Alliance): TOATE fisierele dvb-*.fw si
# dvb-usb-*, fiindca un PC poate primi orice stick. Pentru TeVii S660 (dw2102 + ds3000) trebuie dvb-usb-s660.fw si
# dvb-fe-ds3000.fw; constructia cade daca lipsesc. Verificat (11.12.2026) in arborele git al comiterii fixate: dvb-usb-s660.fw si dvb-fe-ds3000.fw sunt acolo (34 de fisiere dvb-*).
require recipes-kernel/linux-firmwares/linux-firmware.inc
SUMMARY = "Firmware pentru tunerele DVB ale calculatorului x64 (HD Satelit)"
SRCREV = "2c7a7f802cdf515e6e7b814111aea56669fac4b2"
COMPATIBLE_MACHINE = "hdspc"
PACKAGE_ARCH = "${MACHINE_ARCH}"

FILES:${PN} += "${datadir}/licenses/${PN}"
# DE FACUT (TUNERE.md): colectia LibreELEC dvb-firmware, firmware-ul TBS (licenta de verificat), firmware-ul din oglinda OE-A care lipseste aici
do_install() {
	install -d ${D}${nonarch_base_libdir}/firmware
	for f in dvb-*.fw dvb-usb-*.fw v4l-cx*.fw ; do
		[ -e "$f" ] && install -m 0644 "$f" ${D}${nonarch_base_libdir}/firmware/ || true
	done
	# licentele firmware-ului ramin langa el (depozitul public al sursei, Eduard 14:32): WHENCE si LICENCE.*/LICENSE.* daca exista
	install -d ${D}${datadir}/licenses/${PN}
	for f in WHENCE LICENCE.* LICENSE.* ; do
		[ -e "$f" ] && install -m 0644 "$f" ${D}${datadir}/licenses/${PN}/ || true
	done
	for f in dvb-usb-s660.fw dvb-fe-ds3000.fw ; do
		[ -e ${D}${nonarch_base_libdir}/firmware/$f ] || bbfatal "lipseste $f in linux-firmware ${SRCREV}: TeVii S660 n-ar merge"
	done
}
