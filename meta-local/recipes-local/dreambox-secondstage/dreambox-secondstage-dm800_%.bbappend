# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Incarcatorul se livreaza in NFI, fara scriere la instalarea unui pachet (DM800, DHD0412A, ca DM500HD).
pkg_postinst:${PN}() {
    :
}
do_install:append() {
    rm -f ${D}/tmp/secondstage-*.bin
    rmdir ${D}/tmp 2>/dev/null || true
}
FILES:${PN} = ""
ALLOW_EMPTY:${PN} = "1"
RDEPENDS:${PN} = ""
