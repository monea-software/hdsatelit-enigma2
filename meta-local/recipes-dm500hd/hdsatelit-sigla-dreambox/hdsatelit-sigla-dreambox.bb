# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DM500HD varianta B (DHB0412A, 04.12.2026): poza de pornire din partitia boot a NFI-ului cu tot sistemul in NAND.
# autoexec.bat (reteta nucleului linux-dreambox 3.2, aceeasi la variantele A si B) incepe cu
# „/boot/bootlogo-<masina>.elf.gz filename=/boot/bootlogo-<masina>.jpg”: incarcatorul porneste elf-ul Dream, care deseneaza
# jpg-ul pe televizor inainte de Linux. Retete OE-Alliance pentru sigla MIPS 1.3 nu mai exista, iar singura reteta noastra
# care o pune (hdsatelit-pornire-stick, varianta A) are poza cu discul eSATA si /sbin/init-ul pornirii mici; de aceea un
# pachet separat, numai cu /boot: elf-ul Dream (aceeasi arhiva si suma ca la hdsatelit-pornire-stick) si poza noastra
# files/pornire-nand.jpg (R/DHB0412A/fa_poza_pornire_nand_dm500hd.py: JPEG baseline 1280x720, ce face omul daca sistemul
# din memoria interna nu porneste).
SUMMARY = "HD Satelit: poza de pornire Dreambox pentru sistemul din NAND (DM500HD varianta B)"
LICENSE = "CLOSED"
PV = "0.1.0"
COMPATIBLE_MACHINE = "^(dm500hd)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

BOOTLOGO_DREAM = "1.3"
SRC_URI = " \
    file://pornire-nand.jpg \
    https://source.mynonpublic.com/dreambox/dreambox-bootlogo_${BOOTLOGO_DREAM}_${MACHINE}.tar.bz2;name=${MACHINE} \
    "
SRC_URI[dm500hd.sha256sum] = "d4b0f650711d5d6fdecb42efe9e13987ef803cba829d0950e899608a784ae3b2"
S = "${UNPACKDIR}"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
	elf=$(find ${S} -name "bootlogo-${MACHINE}.elf.gz" | head -1)
	[ -n "$elf" ] || bbfatal "hdsatelit-sigla-dreambox: lipseste bootlogo-${MACHINE}.elf.gz din arhiva Dream"
	install -d ${D}/boot
	install -m 0644 "$elf" ${D}/boot/bootlogo-${MACHINE}.elf.gz
	install -m 0644 ${S}/pornire-nand.jpg ${D}/boot/bootlogo-${MACHINE}.jpg
}

FILES:${PN} = "/boot"
INSANE_SKIP:${PN} += "already-stripped arch"
