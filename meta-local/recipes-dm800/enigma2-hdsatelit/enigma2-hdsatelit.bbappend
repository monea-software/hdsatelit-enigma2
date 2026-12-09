# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DHD0412A (04.12.2026): pe musl (numai Dreambox DM800) backtrace() din <execinfo.h> (lib/base/ebase.cpp, eerror.h)
# vine din libexecinfo (meta-oe), nu din libc.
DEPENDS:append:libc-musl = " libexecinfo"
LDFLAGS:append:libc-musl = " -lexecinfo"
RDEPENDS:${PN}:append:libc-musl = " libexecinfo"
