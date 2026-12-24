# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCP1312A 15.12 (NOTA 12:43: nu taiem functii pe PC): pe HD Satelit OS (hdspc, x86-64 = arhitectura masinii de constructie)
# compile_et/asn1_compile tinta ruleaza prin qemu-x86_64 -L sysroot (samba-waf.inc, peticul 403), dar ld.so-ul tintei citea ld.so.cache
# al gazdei si lua /lib/x86_64-linux-gnu/libc.so.6 al containerului („undefined symbol __nptl_change_stack_perm”). Pe ARM nu se poate.
# LD_LIBRARY_PATH in oaspete (caile trec prin -L in sysroot) ii da intai bibliotecile tintei. Numai pe hdspc.
QEMU_EXEC:hdspc = "${@qemu_target_binary(d)} -L ${STAGING_DIR_HOST} -E LD_LIBRARY_PATH=/lib:/usr/lib"
QEMU_EXEC[vardepsexclude] = "STAGING_DIR_HOST"
