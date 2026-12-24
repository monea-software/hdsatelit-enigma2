# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (masina spark: SH4, musl). waf-samba.bbclass (meta-networking) face in
# do_configure `cat ${WAF_CROSS_ANSWERS_PATH}/cross-answers-${TARGET_ARCH}.txt`, iar meta-networking n-are fisier pentru sh4
# (numai arm, mips*, i586/i686, x86_64, powerpc*, riscv*, aarch64*): pe spark libtalloc (cerut de cifs-utils si samba) ar cadea
# la do_configure. bitbake -g pe gis8120 il arata: „Unable to get checksum for libtalloc SRC_URI entry cross-answers-sh4.txt”.
# files/waf-cross-answers/cross-answers-sh4.txt = copia exacta a lui cross-answers-arm.txt din meta-networking 533d0a63ac
# (md5 e2f850e552c784d82694eb48aa9d27a1; arm = i586 in acel dosar): sh4 e tot Linux pe 32 de biti little-endian, cu _NSIG 65 /
# SIGRTMAX 64 (musl arch/sh/bits/signal.h) si cu apelurile cu uid pe 32 de biti (__NR_setresuid32 208 in musl sh), ca arm;
# mipsel difera tocmai aici (NSIG 128). Numai pe sh4 (TRANSLATED_TARGET_ARCH in OVERRIDES); pe celelalte masini calea ramane
# cea din clasa.
WAF_CROSS_ANSWERS_PATH:sh4 := "${THISDIR}/files/waf-cross-answers"
