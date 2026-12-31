# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Kernelul Dreambox 3.4 nu poate construi driverul extern rt8188fu pentru 4.x.
# Aceeasi politica MIPS ca la DM800SE V2: navigatorul pregatit ramane, OCR asteapta portarea.
RDEPENDS:${PN}:remove:dm7080 = "rt8188fu firmware-rt8188fu ${@' '.join(p for p in (d.getVar('HDS_FUNCTII_MIPS_IN_ASTEPTARE') or '').split() if p not in (d.getVar('HDS_FUNCTII_MIPS_PREGATITE') or '').split())}"
