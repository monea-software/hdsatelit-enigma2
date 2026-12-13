# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Driverele placii si TPM sunt obligatorii, nu simple recomandari de masina.
RDEPENDS:${PN}:append:dm500hd = " tpmd wdog"
# DM500HD (DHD0412A): sistemul intreg pe discul eSATA, aceleasi limite MIPS ca Solo SE pe stick (randul vusolose din
# recipes-local/packagegroups/hdsatelit-base.bbappend): nucleul 3.2 nu poate construi rt8188fu (4.x), iar recunoasterea
# textului nu are inca constructie MIPS. FARA hdsatelit-radacina-usb: radacina e radacina.ext4 prin loop, iar swap-ul
# il porneste pornirea mica (hds-pornire-stick) inainte de sistem.
RDEPENDS:${PN}:remove:dm500hd = "rt8188fu firmware-rt8188fu ${@' '.join(p for p in d.getVar('HDS_FUNCTII_MIPS_IN_ASTEPTARE').split() if p not in (d.getVar('HDS_FUNCTII_MIPS_PREGATITE') or '').split())}"
# NFV1112A (11.12.2026): zram (modul al nucleului 3.2, linux-dreambox_3.2.bbappend) pentru swap-ul in memorie al lui HdsSwap.py
RDEPENDS:${PN}:append:dm500hd = " kernel-module-zram"
PR:append:dm500hd = ".dm500hd1.nfv1"
