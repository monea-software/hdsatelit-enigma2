# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# JLF1312A (13.12.2026, 0.8.2): pornirea si oprirea serverelor media optionale (DLNA cu MiniDLNA sau Gerbera, muzica cu
# Navidrome, filme cu Jellyfin pe 64 de biti). Ecranul e in enigma2 (Screens/HdsServereMedia.py) si in web (/servere-media);
# programele vin din feed, la prima pornire a fiecarui server, pe calea obisnuita a Extensiilor (pe stick cand nu incap).
SUMMARY = "HD Satelit: pornirea serverelor media optionale"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"

SRC_URI = "file://hds-servere-media file://hds-servere-media.init"
S = "${UNPACKDIR}"

inherit allarch update-rc.d

INITSCRIPT_NAME = "hds-servere-media"
# dupa montarea discurilor si dupa retea (avahi 70)
INITSCRIPT_PARAMS = "defaults 91 9"

do_install() {
	install -d ${D}${bindir} ${D}${sysconfdir}/init.d ${D}${sysconfdir}/hds-servere-media
	install -m 0755 ${S}/hds-servere-media ${D}${bindir}/hds-servere-media
	install -m 0755 ${S}/hds-servere-media.init ${D}${sysconfdir}/init.d/hds-servere-media
}

RDEPENDS:${PN} = "busybox"
PR = "r3"
