# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: MIT
#
# Biblioteca si programul original de codare MPEG-1/2 Layer II (MP2).
# De ce: releul DAB+ din satelit (enigma2, lib/python/Hds/DabT2/dab/motor/releu_dab.py) decodeaza AAC-ul DAB+ (cadre de
# 960 de esantioane, HE-AAC) cu faad2 pe placile care nu-l stiu (Broadcom: Vu+; forumul nostru 801 #1562, sunet sacadat
# pe Vu+ Uno 4K SE) si da placii MP2, felul de sunet pe care il reda orice decodor de receptor
# (lib/python/Hds/DabT2/sunet_software.py, prin ctypes: twolame_init, twolame_set_*, twolame_init_params,
# twolame_encode_buffer_interleaved, twolame_close). Nicio reteta twolame in straturile OE-Alliance 6.0 / meta-oe.
# lib_package separa programul in twolame-bin; biblioteca ramane libtwolame0
# (debian.bbclass, dupa SONAME), fara dependinta inversa spre CLI sau libsndfile.
SUMMARY = "TwoLAME MPEG Audio Layer 2 encoder and library"
HOMEPAGE = "https://www.twolame.org/"
SECTION = "libs"
LICENSE = "LGPL-2.1-or-later"
LIC_FILES_CHKSUM = "file://COPYING;md5=ade9a053df81f5b9408d2f4f5546df86"
PR = "r1"

DEPENDS = "libsndfile1"

SRC_URI = "https://github.com/njh/twolame/releases/download/${PV}/twolame-${PV}.tar.gz"
SRC_URI[sha256sum] = "cc35424f6019a88c6f52570b63e1baf50f62963a3eac52a03a800bb070d7c87d"

inherit autotools lib_package pkgconfig

# Fara unelte de intretinere; documentatia din arhiva este deja generata.
EXTRA_OECONF = "--enable-sndfile --disable-maintainer-mode"

FILES:${PN}-bin = "${bindir}/twolame"
# Redenumirea SONAME a bibliotecii nu trebuie sa redenumeasca si utilitarul.
DEBIAN_NOAUTONAME:${PN}-bin = "1"
# Shlibs adauga versiunile bibliotecilor ELF; acestea fac explicita inchiderea CLI.
RDEPENDS:${PN}-bin += "${PN} libsndfile1"

do_install:append() {
	# Upstream poate sari frontendul fara eroare daca nu gaseste libsndfile/getopt.
	test -x ${D}${bindir}/twolame || bbfatal "TwoLAME: CLI lipseste dupa instalare"
}
