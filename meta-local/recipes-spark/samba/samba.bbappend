# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (masina spark: SH4, musl). samba.bb din meta-oe-alliance (samba-waf.inc) face
# in do_configure `WAF_CROSS_ANSWERS_PATH="${THISDIR}/waf-cross-answers"` si apoi `cat ${WAF_CROSS_ANSWERS_PATH}/cross-answers-
# ${TARGET_ARCH}.txt`; dosarul OE-Alliance n-are fisier pentru sh4, deci pe spark samba ar cadea la do_configure.
# Cand variabila WAF_CROSS_ANSWERS_PATH exista in datele retetei, bitbake inlocuieste ${WAF_CROSS_ANSWERS_PATH} din corpul
# functiei cu valoarea ei, deci `cat`-ul citeste fisierul nostru (proba: bitbake -e samba pe gis8120, randul cu cat).
# files/waf-cross-answers/cross-answers-sh4.txt = copia exacta a lui cross-answers-arm.txt din meta-oe-alliance 87fb811889
# (md5 3bf137a71dbdc8dca1beb3a90eda2080; arm = i586 acolo): sh4 e ca arm (32 de biti little-endian, _NSIG 65, SIGRTMAX 64,
# __NR_setresuid32), mipsel difera numai la NSIG 128. Numai pe sh4; pe celelalte masini variabila nu exista si functia ramane
# exact cum e.
WAF_CROSS_ANSWERS_PATH:sh4 := "${THISDIR}/files/waf-cross-answers"
