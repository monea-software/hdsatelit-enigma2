# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0712A (07.12.2026), Galaxy Innovations S 8120 (masina spark: SH4, musl). libucontext are COMPATIBLE_HOST = ".*-musl.*",
# deci pe masinile cu glibc e sarit, iar pe spark se citeste intreg. map_kernel_arch() din reteta openembedded-core nu are
# sh4 (valid_archs fara sh), deci la fiecare citire fara cache EXTRA_OEMESON da
#   ERROR: .../libucontext_1.5.2.bb: cannot map 'sh4' to a linux kernel architecture
# (bb.error: citirea merge mai departe, dar bitbake iese cu cod 1; coada CNS0412A, 07.12 07:02).
# Sursa libucontext stie SuperH: arch/sh (getcontext.S, setcontext.S, swapcontext.S, makecontext.c), iar meson.build
# insusi face "if cpu == 'sh4' -> cpu = 'sh'" (eticheta libucontext-1.5.2, SRCREV 49e671dd din reteta). Deci numai pe sh4
# dam direct numele dosarului; suprascrierea sh4 vine din TRANSLATED_TARGET_ARCH (OVERRIDES din bitbake.conf), deci pe
# celelalte masini (glibc: reteta sarita; DM800HD musl/mips: alta arhitectura) EXTRA_OEMESON ramane exact ca in reteta.
# Fisierul e in recipes-spark, care se citeste pe toate masinile; libucontext e in openembedded-core din 2019 (1.3.2 in
# arborele vechi, 1.5.2 in 6.0), cu numele libucontext_<versiune>.bb, deci bbappend-ul (cu %) nu ramane fara reteta.
EXTRA_OEMESON:sh4 = "-Dcpu=sh"
