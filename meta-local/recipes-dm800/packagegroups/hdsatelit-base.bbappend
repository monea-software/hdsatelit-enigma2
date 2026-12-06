# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DHD0412A (04.12.2026): Dreambox DM800 cu musl, nucleul 2.6.18 si sistemul pe stick/disc USB.
# - glibc-gconv-*: pe musl conversiile (cp1250, iso8859-2/15/16, utf-16) sunt in libc;
# - rt8188fu si driverele USB pentru nuclee 4.x nu se construiesc pe 2.6.18; recunoasterea textului nu are MIPS;
# - hdsatelit-radacina-usb nu: radacina e radacina.ext3 prin loop, pornita de pornirea mica (hds-pornire-stick);
# - tpmd si wdog sunt programe Dream legate de glibc (mips32el-nf): merg pe musl prin gcompat.
RDEPENDS:${PN}:remove:dm800 = "glibc-gconv-cp1250 glibc-gconv-iso8859-15 glibc-gconv-iso8859-16 glibc-gconv-iso8859-2 glibc-gconv-utf-16 rt8188fu firmware-rt8188fu hdsatelit-radacina-usb ${@' '.join(p for p in (d.getVar('HDS_FUNCTII_MIPS_IN_ASTEPTARE') or '').split() if p not in (d.getVar('HDS_FUNCTII_MIPS_PREGATITE') or '').split())}"
RDEPENDS:${PN}:append:dm800 = " tpmd wdog gcompat"
PR:append:dm800 = ".dm8001"
