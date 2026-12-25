# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# OE-Alliance BSP, revizii publice fixate pentru reproducere. Sursele raman nemodificate.
SRCREV:gtcombo = "fb0f583c7130dbab9e901ac4ef40505a8ab07c3f"
SRCREV:gtxcombo = "fb0f583c7130dbab9e901ac4ef40505a8ab07c3f"
# HK1 BOX S905X3 (hk1box, AML1312A, 13.12.2026): aceeasi punte vtuner GT Media pentru tunerele USB si SAT>IP, dar cutia
# n-are cele doua tunere GT Media pe care driverul le asteapta inaintea celor virtuale (publish_frontend: -EAGAIN la
# nesfarsit). Peticul nostru adauga parametrul onboard (implicit 2, ca pana acum); pe hk1box se incarca cu onboard=0.
# Revizia e cea fixata mai sus (hk1box are override-ul gtcombo), deci peticul se aplica mereu pe acelasi cod.
FILESEXTRAPATHS:prepend:hk1box := "${THISDIR}/files:"
SRC_URI:append:hk1box = " file://hk1box/0001-gtx-vtuner-onboard.patch"
KERNEL_MODULE_PROBECONF:append:hk1box = " gtx_vtuner"
module_conf_gtx_vtuner:hk1box = "options gtx_vtuner onboard=0"
