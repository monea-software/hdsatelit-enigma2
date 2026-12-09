# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (09.12.2026), Galaxy Innovations S 8120 (spark: STx7111, ST40-300, nucleul binar STLinux 2.6.32.81_stm24_0217).
# Proba seriala cu /bin/devinit-ul de diagnostic (strat6, jurnalul R/RST0812A/wlad-diagnostic-m154.txt): programul static
# fara libc merge, musl static scrie (printf merge) si apoi cade cu SIGSEGV, busybox si bash pe musl dinamic se blocheaza.
# Cauza: musl (src/thread/sh/__set_thread_area.c) alege implementarea atomicelor dupa AT_HWCAP: 0x0400 = CPU_HAS_CAS_L
# (cas.l, extensia J2 din Linux 4.x), 0x0040 = LLSC. In nucleul STLinux bitul 0x0400 e CPU_HAS_ICBI (tabela cpu_flags din
# uImage-ul testerului: "... op32 pteaex icbi synco fpchg"), pus pe ST40-300; musl lua deci cas.l, pe care procesorul nu-l
# face (in __sh_cas_cas_l: rts; .word 0x2323): a_cas intorcea valoarea noua fara sa scrie nimic, exit() (a_cas pe
# exit_lock) ajungea in a_crash (scriere la adresa 0 = SIGSEGV), iar orice incuietoare din incarcator se invartea la
# nesfarsit. Peticul pastreaza gUSA (ca glibc pe SH4) si nu mai citeste AT_HWCAP. Numai :spark (musl e pachet sh4).
FILESEXTRAPATHS:prepend:spark := "${THISDIR}/files:"
SRC_URI:append:spark = " file://0001-sh-atomice-gusa-pe-stlinux-2.6.32.patch"
