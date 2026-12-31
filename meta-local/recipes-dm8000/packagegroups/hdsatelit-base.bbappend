# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Dreambox DM8000HD (DMO2012A, 20.12.2026), like DM800SE V1 variant A: the board drivers and the TPM daemon are mandatory,
# not plain machine recommendations.
RDEPENDS:${PN}:append:dm8000 = " tpmd wdog"
# The same MIPS limits as DM800SE and Solo SE on a stick: kernel 3.2 cannot build rt8188fu (4.x) and text recognition has no
# MIPS build yet. WITHOUT hdsatelit-radacina-usb: the root is radacina.ext4 through loop, and the swap is started by the
# small boot (hds-pornire-stick) before the system.
RDEPENDS:${PN}:remove:dm8000 = "rt8188fu firmware-rt8188fu ${@' '.join(p for p in d.getVar('HDS_FUNCTII_MIPS_IN_ASTEPTARE').split() if p not in (d.getVar('HDS_FUNCTII_MIPS_PREGATITE') or '').split())}"
PR:append:dm8000 = ".dmo1"
