# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DHD0412A (04.12.2026): pe musl (numai Dreambox DM800) backtrace() din <execinfo.h> (lib/base/ebase.cpp, eerror.h)
# vine din libexecinfo (meta-oe), nu din libc.
DEPENDS:append:libc-musl = " libexecinfo"
LDFLAGS:append:libc-musl = " -lexecinfo"
RDEPENDS:${PN}:append:libc-musl = " libexecinfo"
# RST0812A (09.12.2026): aceleasi doua greseli de musl gasite la GI S8120 (proba 2 la Wlad: enigma2 iesea cu codul 1 la
# primul socket() si enigma2.sh oprea receptorul; toate caile eEnv ieseau goale). Aceleasi petice ca in
# recipes-spark/enigma2-hdsatelit (acolo :spark, aici :dm800, ca sa nu se aplice de doua ori):
#  0001: libopen.so sterge eroarea veche din dlerror() inainte de fiecare dlsym (musl n-o sterge la dlsym reusit);
#  0002: eEnv rezolva ${nume}/$nume fara wordexp (wordexp din musl refuza acoladele cu WRDE_NOCMD).
FILESEXTRAPATHS:prepend:dm800 := "${THISDIR}/files:"
SRC_URI:append:dm800 = " file://0001-libopen-sterge-dlerror-vechi-musl.patch file://0002-eenv-fara-wordexp-pe-musl.patch"
# Peticele locale trebuie sa poata actualiza pachetul construit din acelasi commit.
PR:append:dm800 = ".musl1"
