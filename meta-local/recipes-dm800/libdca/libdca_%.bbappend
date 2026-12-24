# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), DM800HD (masina dm800: mips32el-nf, musl). libdca (meta-oe-alliance, recipes-multimedia/vlc) are
# getopt.c/getopt.h proprii, pe care configure le foloseste cand biblioteca C nu e glibc. In getopt.h, ramura fara
# __GNU_LIBRARY__ declara `extern int getopt ();` (si getopt.c `extern char *getenv ();`): in C23, standardul implicit al lui
# GCC 16, `()` inseamna „fara argumente”, deci getopt.c, extract_dca.c si dcadec.c cad cu „too many arguments to function
# 'getopt'” (dm800-usb, coada 08.12 14:07; pe glibc ramura asta nu se compileaza). -std=gnu17 pastreaza regula veche;
# numai pe dm800, pe celelalte masini reteta ramane neschimbata.
CFLAGS:append:dm800 = " -std=gnu17"
