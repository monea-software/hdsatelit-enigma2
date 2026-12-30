# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Otex Spider X 4K (SPX2512A, 25.12.2026; MACHINEBUILD spiderx4k on the machine sx88v2): the public board program is for
# another board and must never run there, so for this model the package is empty: not in the image and, after an update, not on
# the receiver. The Octagon SX88 V2 keeps it unchanged.
PR:append:spiderx4k = ".spx3"
ALLOW_EMPTY:${PN}:spiderx4k = "1"
# Do not even unpack the foreign payload on Spider X.
SRC_URI:spiderx4k = ""
python () {
    if d.getVar("MACHINEBUILD") == "spiderx4k":
        d.setVarFlag("do_install", "noexec", "1")
}

# Ship the original archive member. The shared BSP install step changes its destination copy.
PR:append:hdssx88 = ".sx1"
INHIBIT_PACKAGE_STRIP:hdssx88 = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT:hdssx88 = "1"
do_install:append:hdssx88() {
    install -m 0755 "${S}/libreader" "${D}${bindir}/libreader"
    echo "9d17820181d84f4fce18d247524aa5ea5f2011db9576b2eb77b5fe5e0df01c78  ${D}${bindir}/libreader" | sha256sum -c -
}
