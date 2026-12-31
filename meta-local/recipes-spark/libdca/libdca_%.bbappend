# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (masina spark: SH4, musl). libdca (meta-oe-alliance, recipes-multimedia/vlc)
# are getopt.c/getopt.h proprii, pe care configure le foloseste cand biblioteca C nu e glibc. In getopt.h, ramura fara
# __GNU_LIBRARY__ declara `extern int getopt ();` (si getopt.c `extern char *getenv ();`): in C23, standardul implicit al lui
# GCC 16, `()` inseamna „fara argumente”, deci getopt.c, extract_dca.c si dcadec.c cad cu „too many arguments to function
# 'getopt'” (DM800HD musl, coada 08.12 14:07; pe glibc ramura asta nu se compileaza). -std=gnu17 pastreaza regula veche;
# numai pe spark, pe celelalte masini reteta ramane neschimbata.
CFLAGS:append:spark = " -std=gnu17"
