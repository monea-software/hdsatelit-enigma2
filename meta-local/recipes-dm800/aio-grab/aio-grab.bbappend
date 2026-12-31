# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), DM800HD (masina dm800: mips32el-nf, musl). aio-grab (meta-oe-alliance) cheama strcasestr() in main.c,
# extensie GNU pe care musl o declara numai cu _GNU_SOURCE (glibc o da si fara): pe musl do_compile cade cu „implicit
# declaration of function 'strcasestr'” (vazut pe gis8120, tot musl, 08.12 ~16:30). Numai pe dm800.
CFLAGS:append:dm800 = " -D_GNU_SOURCE"
