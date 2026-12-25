#!/bin/sh
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Before every start of the interface (called by /usr/bin/enigma2_pre_start.sh, which enigma2.sh runs after it finished an update cut in the middle):
# was enigma2-hdsatelit installed again since the correction was put? Then its old files are back and the correction is put once more. Nothing changed = two
# small commands, no Python. PUB2112A, 25.12.2026 (an old interface installed after the correction left 75 of its 80 files old, for good).
D=${HDS_COR_DOSAR:-/usr/share/hdsatelit/corectura}
I=${HDS_COR_INFO:-/var/lib/opkg/info/enigma2-hdsatelit}
[ -f "$D/tabel.json" ] || exit 0
acum=$(stat -c '%i %s %Y' "$I.control" "$I.list" 2>/dev/null)
[ -n "$acum" ] && [ -f "$D/pusa" ] && [ "$acum" = "$(cat "$D/pusa")" ] && exit 0
${HDS_COR_PYTHON:-/usr/bin/python3} ${HDS_COR_PROGRAM:-/usr/libexec/hds-corectura.py} "${1:---pornire}" < /dev/null > /run/hds-corectura.log 2>&1
exit 0
