# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# gb-transtreamproxy in imaginea HD Satelit (HTC0812A, 08.12.2026): transcodarea unui canal in H.264 pentru browser
# (pagina /tv a HdsWebControl, canalele HEVC intr-un browser fara HEVC) si pentru telefon, pe GigaBlue cu codor Broadcom
# (masina gb7252: UHD Quad 4K Pro, Quad 4K, UE 4K; "transcoding" in conf-ul OE-Alliance), ca in celelalte imagini Enigma2.
# Aceeasi sursa ca la Vu+ (GPL-3.0-only, git github.com/oe-mirrors/filestreamproxy, ramura transtreamproxy); reteta de
# baza e cea OE-Alliance (meta-brands/meta-gigablue/recipes-transcode/gb-transtreamproxy.bb, --enable-ext-pid pe gb7252).
# Fata de ea, exact ca vuplus-transtreamproxy.bbappend (TRC, 15.11.2026): SRCREV fix, fara inetd-ul sistemului (imaginea
# nu are inetd; paza ssh din hdsatelit-image.bb), portul 8002 tinut de serviciul nostru hds-transcodare cu poarta numai din
# casa; fisierele serviciului sunt cele din ../hds-transcodare/files (aceleasi pe toate placile cu codor; DMS0812A le-a
# mutat din ../vuplus-transtreamproxy/files, pe care pregateste-strat-60.sh il scoate din stratul gb7252: vuplus e in
# HDS_60_ALTI al lui gbquad4kpro in model-60.sh).
# Dosarul se cheama gigablue-transtreamproxy (nu gb-...): BBMASK-ul din conf/distro/hdsatelit.conf ascunde dosarele
# recipes-local/gigablue-* pe masinile fara stratul GigaBlue, ca bbappend-ul sa nu ramana fara reteta (eroare in bitbake 6.0).
FILESEXTRAPATHS:prepend := "${THISDIR}/../hds-transcodare/files:"

SRCREV = "7275da4c95a6cd1d805ec8dd82e98617f99e141a"
PR:append = ".hds1"

SRC_URI += "file://hds-transcodare file://hds-transcodare.conf file://hds-transcodare-poarta"

RDEPENDS:${PN}:remove = "virtual-inetd"

inherit update-rc.d
INITSCRIPT_NAME = "hds-transcodare"
INITSCRIPT_PARAMS = "defaults 95"

do_install:append() {
    install -d ${D}${sysconfdir}/init.d ${D}${sbindir}
    install -m 0755 ${UNPACKDIR}/hds-transcodare ${D}${sysconfdir}/init.d/hds-transcodare
    install -m 0644 ${UNPACKDIR}/hds-transcodare.conf ${D}${sysconfdir}/hds-transcodare.conf
    install -m 0755 ${UNPACKDIR}/hds-transcodare-poarta ${D}${sbindir}/hds-transcodare-poarta
    # paza: numai poarta noastra pe port, niciun rand pentru inetd-ul sistemului
    [ "$(grep -v '^#' ${D}${sysconfdir}/hds-transcodare.conf | grep -c .)" = 1 ] ||         bbfatal "gb-transtreamproxy: hds-transcodare.conf porneste si altceva decat poarta"
    grep -q '/usr/sbin/hds-transcodare-poarta' ${D}${sysconfdir}/hds-transcodare.conf ||         bbfatal "gb-transtreamproxy: hds-transcodare.conf nu trece prin hds-transcodare-poarta"
    [ ! -e ${D}${sysconfdir}/inetd.conf ] || bbfatal "gb-transtreamproxy: /etc/inetd.conf in pachet"
}

FILES:${PN} += "${sysconfdir}/init.d/hds-transcodare ${sysconfdir}/hds-transcodare.conf ${sbindir}/hds-transcodare-poarta"
CONFFILES:${PN} += "${sysconfdir}/hds-transcodare.conf"

# Scripturile OE-Alliance scriu in /etc/inetd.conf si repornesc inetd.busybox: inlocuite (update-rc.d adauga singur
# pornirea si oprirea lui hds-transcodare, deci aici numai ":").
pkg_preinst:${PN}() {
#!/bin/sh
:
}

pkg_postinst:${PN}() {
#!/bin/sh
:
}

pkg_prerm:${PN}() {
#!/bin/sh
:
}
