# SPDX-License-Identifier: GPL-2.0-only
# Keep the original S04 entry point and replace only its shell list. No second loader.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:spiderx4k = " file://spiderx4k-load"
PR:append:spiderx4k = ".spx3"
INHIBIT_PACKAGE_STRIP:spiderx4k = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT:spiderx4k = "1"
do_install:append:spiderx4k() {
    rm "${D}${sysconfdir}/modules-load.d/_sx88v2.conf"
    d=${D}/lib/modules/4.4.176/extra
    for m in hi_common hi_demux hi_fb hi_venc hi_advca hisi-ir cfg80211; do
        rm "$d/$m.ko"
    done
    install -m 0755 ${UNPACKDIR}/spiderx4k-load "$d/load"
}
