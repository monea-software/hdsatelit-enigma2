# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Vu+ Solo varianta A (VSO0512A, 05.12.2026; HDS_VARIANTA=usb): radacina e hdsatelit-vusolo/radacina.ext4 de pe stick, montata
# prin loop de pornirea mica (hds-pornire-stick), care porneste si swap-ul; ca la DM500HD/DM800SE pe disc, FARA
# hdsatelit-radacina-usb (randul vusolo din recipes-local/packagegroups/hdsatelit-base.bbappend il pune pentru NAND, unde
# radacina pe stick e cea OE-Alliance/chkroot). Limitele MIPS de acolo raman (rt8188fu cere nucleu 4.x, OCR fara MIPS).
RDEPENDS:${PN}:remove:vusolo = "${@'hdsatelit-radacina-usb' if d.getVar('HDS_VARIANTA') == 'usb' else ''}"
PR:append:vusolo = "${@'.vso1' if d.getVar('HDS_VARIANTA') == 'usb' else ''}"
