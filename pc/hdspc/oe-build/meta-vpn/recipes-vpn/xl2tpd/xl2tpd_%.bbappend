# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# xl2tpd pentru receptor (L2TP/IPsec cu pppd prin pty), pornit numai de Components/HdsVpn.py:
# - un singur pachet pe arhitectura procesorului, nu unul pe masina: nucleele imaginii n-au L2TP (CONFIG_L2TP oprit
#   pe toate, inventar-nucleu-vpn.sh), deci xl2tpd merge in spatiul utilizatorului ("force userspace"); antetele
#   if_pppol2tp.h vin din linux-libc-headers, nu din sursa nucleului;
# - fara pornire la boot (fara /etc/init.d/xl2tpd si /etc/default/xl2tpd): HdsVpn il porneste cu -c/-p/-C proprii;
# - CFLAGS date pe linia lui make inlocuiesc CFLAGS-ul din Makefile-ul lui xl2tpd, cu tot cu -DSANITY (si -DDEBUG_PPPD
#   -DTRUST_PPPD_TO_DIE -DIP_ALLOCATION). Fara SANITY, check_control() nu mai verifica Ns si nu mai citeste Nr: mesajele
#   de control retrimise de server (SCCRP, ICRP) erau luate drept noi (un apel nou la fiecare), iar confirmarile
#   serverului nu ajungeau la xl2tpd ("Maximum retries exceeded for tunnel", tunelul inchis dupa 30-120 s; vazut pe
#   .122 cu VPN Gate). Se dau inapoi aceleasi optiuni ca in Makefile; PR schimbat, ca pachetul sa treaca peste r0.
PACKAGE_ARCH = "${TUNE_PKGARCH}"
DEPENDS:remove = "virtual/kernel"
INHIBIT_UPDATERCD_BBCLASS = "1"
PR:append = ".hds1"
XL2TPD_OPTIUNI_MAKEFILE = "-DDEBUG_PPPD -DTRUST_PPPD_TO_DIE -DSANITY -DIP_ALLOCATION"

do_compile () {
    oe_runmake CFLAGS="${CFLAGS} -DLINUX ${XL2TPD_OPTIUNI_MAKEFILE}" LDFLAGS="${LDFLAGS}" PREFIX="${prefix}" KERNELSRC=${STAGING_DIR_HOST}${prefix} all
}

do_install:append () {
    rm -f ${D}${sysconfdir}/init.d/xl2tpd ${D}${sysconfdir}/default/xl2tpd
    rmdir --ignore-fail-on-non-empty ${D}${sysconfdir}/init.d ${D}${sysconfdir}/default
}
CONFFILES:${PN}:remove = "${sysconfdir}/default/xl2tpd"
RDEPENDS:${PN} += "ppp"
