# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), DM800HD (masina dm800: mips32el-nf, musl). wireless-tools 30.pre9 (meta-oe-alliance): ifrename.c cheama basename() fara <libgen.h>;
# glibc il declara si in <string.h>, musl nu, deci do_compile cadea cu „implicit declaration of function 'basename'” (eroare
# in GCC 14+; gis8120 si dm800-usb, 08.12 ~16:16). Peticul adauga #include <libgen.h>. Numai pe dm800.
FILESEXTRAPATHS:prepend:dm800 := "${THISDIR}/files:"
SRC_URI:append:dm800 = " file://wireless-tools-ifrename-libgen.patch"
