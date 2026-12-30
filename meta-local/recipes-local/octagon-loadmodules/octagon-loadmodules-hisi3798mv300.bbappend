# SPDX-License-Identifier: GPL-2.0-only
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:spiderx4k = " file://spiderx4k-s04"
PR:append:spiderx4k = ".spx3"
do_install:append:spiderx4k() {
    install -m 0755 ${UNPACKDIR}/spiderx4k-s04 ${D}${sysconfdir}/init.d/octagon-loadmodules
}
