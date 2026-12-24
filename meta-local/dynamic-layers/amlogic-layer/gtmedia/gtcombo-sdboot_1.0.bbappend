# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# OE-Alliance BSP, revizii publice fixate pentru reproducere. Sursele raman nemodificate.
SRCREV:gtcombo = "01f89416f2afbd4c24512816d1f4a450c028c1f4"
SRCREV:gtxcombo = "01f89416f2afbd4c24512816d1f4a450c028c1f4"
# HK1 BOX S905X3 (AML1312A, 13.12.2026): scriptul nostru de pornire de pe card SAU stick, fara saveenv
# (files/hk1box/sdboot.cmd.in); nucleul kernel.img se face la fel, din acelasi gtx-recovery fixat.
SRCREV:hk1box = "01f89416f2afbd4c24512816d1f4a450c028c1f4"
FILESEXTRAPATHS:prepend:hk1box := "${THISDIR}/files/hk1box:"
# STARNET Twin 4000 (TWF1712A, 17.12.2026): our boot script from the USB stick, without saveenv (files/starnet-twin4000/
# sdboot.cmd.in); kernel.img is made the same way, from the same pinned gtx-recovery.
SRCREV:starnet-twin4000 = "01f89416f2afbd4c24512816d1f4a450c028c1f4"
FILESEXTRAPATHS:prepend:starnet-twin4000 := "${THISDIR}/files/starnet-twin4000:"
