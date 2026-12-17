# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# DM800SE V1 (DSE0512A, 05.12.2026): driverele placii si TPM-ul sunt obligatorii, nu simple recomandari de masina (ca DM500HD).
RDEPENDS:${PN}:append:dm800se = " tpmd wdog"
# Aceleasi limite MIPS ca DM500HD si Solo SE pe stick (randul vusolose din recipes-local/packagegroups/hdsatelit-base.bbappend):
# nucleul 3.2 nu poate construi rt8188fu (4.x), iar recunoasterea textului nu are inca constructie MIPS. FARA
# hdsatelit-radacina-usb: pe varianta A radacina e radacina.ext4 prin loop, iar swap-ul il porneste pornirea mica
# (hds-pornire-stick) inainte de sistem; pe varianta B radacina e unionfs-ul din NAND.
RDEPENDS:${PN}:remove:dm800se = "rt8188fu firmware-rt8188fu ${@' '.join(p for p in d.getVar('HDS_FUNCTII_MIPS_IN_ASTEPTARE').split() if p not in (d.getVar('HDS_FUNCTII_MIPS_PREGATITE') or '').split())}"
# NFV1112A (11.12.2026): zram (modul al nucleului 3.2, linux-dreambox_3.2.bbappend) pentru swap-ul in memorie al lui HdsSwap.py
# BAS1312A (13.12.2026): ca RECOMANDARE, nu Depends: imaginile 0.8.0 au nucleul 3.2-r10.hdsdhb1/.hdsdse1, iar modulul se
# construieste numai pentru nucleul nou (.hdsnfv1); cerut tare, base 0.8.1 n-ar mai intra prin actualizare pe receptoarele
# 0.8.0. Imaginile noi il au la fel (recomandarile se instaleaza la construire); HdsSwap merge si fara el (fara zram).
RRECOMMENDS:${PN}:append:dm800se = " kernel-module-zram"
PR:append:dm800se = ".dm800se1.nfv1"
