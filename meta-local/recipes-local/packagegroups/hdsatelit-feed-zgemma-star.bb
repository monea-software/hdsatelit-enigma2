# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# BSP: https://github.com/oe-alliance/oe-alliance-core/tree/87fb81188909919291203c000561328eff2468ef/meta-brands/meta-airdigital
# Metadate proprii; nucleul GPL-2.0-only si driverele OEM cu licenta declarata de reteta raman neschimbate.
SUMMARY = "Completarile feedului pentru familia Zgemma Star"
LICENSE = "MIT"
inherit packagegroup
COMPATIBLE_MACHINE = "^(sh1|lc|h3)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
RDEPENDS:${PN} = "hds-navigator hdsatelit-drivere-feed enigma2-hdsatelit-po-toate enigma2-plugin-systemplugins-serviceapp gstplayer ${@' '.join('enigma2-hdsatelit-po-' + l for l in (d.getVar('HDS_LIMBI_DIN_FEED') or '').split())}"
