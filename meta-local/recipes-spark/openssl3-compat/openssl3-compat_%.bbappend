# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (masina spark: SH4, musl). do_configure din recipes-local/openssl3-compat
# stie numai arm, aarch64 si mips: pe spark tinta e linux-sh4 si reteta se opreste cu „openssl3-compat: tinta neprevazuta
# linux-sh4” (hdsatelit-base il cere pe toate masinile). OpenSSL n-are o tinta linux-sh4; openembedded-core (openssl_4.0.3.bb)
# da linux-generic32 pentru linux-sh3/linux-sh4, deci la fel aici. Aceeasi functie ca in reteta, numai cu tinta asta, si numai
# pe sh4: pe celelalte masini do_configure ramane neschimbat (si semnatura lui la fel).
do_configure:sh4 () {
	PERLEXTERNAL="$(realpath ${S}/external/perl/Text-Template-*/lib)"
	test -d "$PERLEXTERNAL" || bbfatal "PERLEXTERNAL '$PERLEXTERNAL' not found!"
	HASHBANGPERL="/usr/bin/env perl" PERL=perl PERL5LIB="$PERLEXTERNAL" \
	perl ${S}/Configure ${EXTRA_OECONF} --prefix=${prefix} --openssldir=${COMPAT_SSLDIR} --libdir=${baselib} linux-generic32
}
