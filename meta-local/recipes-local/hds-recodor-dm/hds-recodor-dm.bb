# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hds-recodor-dm (DMS0812A, 08.12.2026): recodarea unui canal in H.264 + AAC (TS, 720p, 2,5 Mbit/s) cu codorul placii
# Dreambox DM900 / DM920 (/dev/venc0 si /dev/aenc0, driverul bcm7439.ko), pe portul 8002: pentru pagina /tv a
# HdsWebControl (canalele HEVC intr-un browser fara HEVC, Components/HdsTransmisie.py, TranscodareInTeava) si pentru
# playerele din casa (http://<receptor>:8002/<referinta>). Programul e al nostru, scris de la zero, GPLv2 (files/); nu
# folosim componenta GStreamer a producatorului (licenta CC-BY-NC-SA-3.0 / Dream Property, nu e libera; Eduard,
# 08.12.2026 20:41).
# Pornirea e cea de la Vu+ (vuplus-transtreamproxy.bbappend): serviciul hds-transcodare tine portul cu `busybox inetd`,
# fiecare legatura trece prin hds-transcodare-poarta (numai din reteaua de acasa), care porneste hds-recodor-dm cand nu
# exista transtreamproxy. Fisierele serviciului sunt cele din ../hds-transcodare/files (aceleasi pe toate placile cu
# codor; nu ../vuplus-transtreamproxy/files, pe care pregateste-strat-60.sh il scoate din stratul dm900 / dm920, fiindca
# vuplus e in HDS_60_ALTI-ul lor din model-60.sh); pe o masina se pune un singur pachet care le are (Vu+:
# vuplus-transtreamproxy, GigaBlue: gb-transtreamproxy, Dreambox: acesta).
# Reteta e de sine statatoare (nu un bbappend), numai pentru dm900 si dm920 (COMPATIBLE_MACHINE): pe celelalte masini
# bitbake o lasa deoparte, fara BBMASK.
SUMMARY = "Recodarea unui canal in H.264 + AAC cu codorul Dreambox DM900 / DM920 (portul 8002)"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"

FILESEXTRAPATHS:prepend := "${THISDIR}/../hds-transcodare/files:"
SRC_URI = "file://hds-recodor-dm.c file://hds-transcodare file://hds-transcodare.conf file://hds-transcodare-poarta"
S = "${UNPACKDIR}"

COMPATIBLE_MACHINE = "^(dm900|dm920)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
PR = "r0"

inherit update-rc.d
INITSCRIPT_NAME = "hds-transcodare"
INITSCRIPT_PARAMS = "defaults 95"

do_compile() {
    ${CC} ${CFLAGS} -std=gnu11 -Wall -Wextra -Werror -Wshadow -Wformat=2 ${S}/hds-recodor-dm.c -o hds-recodor-dm ${LDFLAGS}
}

do_install() {
    install -d ${D}${bindir} ${D}${sysconfdir}/init.d ${D}${sbindir}
    install -m 0755 hds-recodor-dm ${D}${bindir}/hds-recodor-dm
    install -m 0755 ${UNPACKDIR}/hds-transcodare ${D}${sysconfdir}/init.d/hds-transcodare
    install -m 0644 ${UNPACKDIR}/hds-transcodare.conf ${D}${sysconfdir}/hds-transcodare.conf
    install -m 0755 ${UNPACKDIR}/hds-transcodare-poarta ${D}${sbindir}/hds-transcodare-poarta
    # paza, ca la vuplus-transtreamproxy: numai poarta noastra pe port, niciun rand pentru inetd-ul sistemului
    [ "$(grep -v '^#' ${D}${sysconfdir}/hds-transcodare.conf | grep -c .)" = 1 ] || \
        bbfatal "hds-recodor-dm: hds-transcodare.conf porneste si altceva decat poarta"
    grep -q '/usr/sbin/hds-transcodare-poarta' ${D}${sysconfdir}/hds-transcodare.conf || \
        bbfatal "hds-recodor-dm: hds-transcodare.conf nu trece prin hds-transcodare-poarta"
    grep -q 'hds-recodor-dm' ${D}${sbindir}/hds-transcodare-poarta || \
        bbfatal "hds-recodor-dm: poarta nu porneste hds-recodor-dm"
}

FILES:${PN} = "${bindir}/hds-recodor-dm ${sysconfdir}/init.d/hds-transcodare ${sysconfdir}/hds-transcodare.conf \
    ${sbindir}/hds-transcodare-poarta"
CONFFILES:${PN} = "${sysconfdir}/hds-transcodare.conf"
