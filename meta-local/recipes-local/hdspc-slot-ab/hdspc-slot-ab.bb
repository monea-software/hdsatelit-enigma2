# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Sloturile A/B ale HD Satelit OS: actualizare in celalalt slot, revenire singura (PCX1112B)"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "hdspc"
SRC_URI = "file://hds-slot file://hdspc-slot-bun"
S = "${UNPACKDIR}"
inherit update-rc.d
INITSCRIPT_NAME = "hdspc-slot-bun"
# PCP1312A 16.12: imaginea porneste in nivelul 3 (inittab), deci numai „5” insemna ca init/bless nu rulau niciodata (A/B fara confirmare)
INITSCRIPT_PARAMS = "start 90 2 3 4 5 ."
# syslinux: comanda --once pentru BIOS; efibootmgr: alegerea sistemului (ecranul „Pornire”); dosfstools/util-linux: stickurile; xz/unzip: imaginile
RDEPENDS:${PN} = "efibootmgr syslinux dosfstools e2fsprogs e2fsprogs-mke2fs util-linux util-linux-sfdisk util-linux-wipefs util-linux-lsblk xz unzip"
do_install() {
	install -d ${D}${sbindir} ${D}${sysconfdir}/init.d
	install -m 0755 ${UNPACKDIR}/hds-slot ${D}${sbindir}/hds-slot
	install -m 0755 ${UNPACKDIR}/hdspc-slot-bun ${D}${sysconfdir}/init.d/hdspc-slot-bun
	# marcajul HD Satelit OS: ecranele „Pornire”, stickurile si lista tastelor apar numai cu el (SystemInfo HdsPornirePC)
	echo hdspc > ${D}${sysconfdir}/hdsatelit-os
}
PACKAGE_ARCH = "${MACHINE_ARCH}"
