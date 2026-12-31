# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (masina spark: SH4, musl). wireless-tools 30.pre9 (meta-oe-alliance): ifrename.c cheama basename() fara <libgen.h>;
# glibc il declara si in <string.h>, musl nu, deci do_compile cadea cu „implicit declaration of function 'basename'” (eroare
# in GCC 14+; gis8120 si dm800-usb, 08.12 ~16:16). Peticul adauga #include <libgen.h>. Numai pe spark.
FILESEXTRAPATHS:prepend:spark := "${THISDIR}/files:"
SRC_URI:append:spark = " file://wireless-tools-ifrename-libgen.patch"
