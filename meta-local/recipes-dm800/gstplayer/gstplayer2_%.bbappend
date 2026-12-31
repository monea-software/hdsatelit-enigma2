# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), CONTINUAREA 5: pe musl (Galaxy Innovations S 8120 / spark si Dreambox DM800HD, singurele masini musl)
# gstplayer nu se compileaza: common/gstplayer.c citeste stdin->_fileno, un camp intern al FILE din glibc (in musl FILE e
# opac: "invalid use of incomplete typedef 'FILE'", pasul de feed ServiceApp din coada, 08.12 21:33). fileno(stdin) e acelasi
# descriptor, din POSIX, si merge pe orice libc. Sursa e git cu AUTOREV, deci inlocuirea, nu un petic cu context fix; numai
# pe DM800HD (spark are aceeasi inlocuire in recipes-spark/gstplayer, cu :spark); pe celelalte masini reteta ramane
# neschimbata. Acelasi cod e in gstplayer si in gstplayer2 (acelasi depozit).
do_compile:prepend:dm800() {
	find ${S}/gstplayer -name '*.c' -exec sed -i -e 's/\b\(stdin\|stdout\|stderr\)->_fileno\b/fileno(\1)/g' {} +
	! grep -rn -e '->_fileno' --include='*.c' ${S}/gstplayer || bbfatal "gstplayer: a ramas ->_fileno (camp glibc) in sursa"
}
