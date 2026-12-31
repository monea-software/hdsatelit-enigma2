# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (masina spark: SH4). aio-grab (capturile de ecran, meta-oe-alliance) are cod
# numai pentru SH4 (`#if defined(__sh__)` in main.c: memoria video prin /dev/bpamem0) si cere atunci `#include <bpamem.h>`, pe
# care reteta OE-Alliance nu-l da (DEPENDS = jpeg libpng zlib): pe spark compilarea ar cadea la antetul lipsa. Antetul vine din
# spark-driver-antete (${includedir}/spark-driver/bpamem/bpamem.h, fara alte #include), iar bpamem.ko e printre modulele
# binare ale testerului (catalogul gis8120.json). Numai pe spark.
DEPENDS:append:spark = " spark-driver-antete"
CFLAGS:append:spark = " -I${STAGING_INCDIR}/spark-driver/bpamem"
# RST0812A (08.12.2026): main.c cheama strcasestr(), extensie GNU pe care musl o declara numai cu _GNU_SOURCE (glibc o da si fara):
# pe gis8120 do_compile cadea cu „implicit declaration of function 'strcasestr'” (eroare in GCC 14+).
CFLAGS:append:spark = " -D_GNU_SOURCE"
