# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# 7.0.3 foloseste baza IANA din pachetul Python tzdata si zoneinfo.
RDEPENDS:${PN}:append = " python3-tzdata"
PR:append = ".hds1"
