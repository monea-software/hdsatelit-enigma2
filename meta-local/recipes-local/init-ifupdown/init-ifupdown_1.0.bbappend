# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Octagon SF8008 si SF8008 MINI: /etc/init.d/networking (rc3 S10) nu mai tine pornirea cat asteapta reteaua. ifup -a
# din busybox cheama "udhcpc -R -b", care trece DHCP in fundal numai dupa 3 runde de cautare (3 x 3 s); fara cablu sau
# numai cu Wi-Fi, pasul S10networking statea astfel 9-15 s (masurat in chroot, lucru-sesiune/pilot-26-09/wifi-sf8008).
# files/hds-networking e scriptul masinii (cel din OE-Alliance, cu check_wol_enable la oprire) cu o singura schimbare la
# pornire: lo indata, restul interfetelor cu ifup -a in fundal. Numai pe sf8008 si sf8008m; pe celelalte masini
# reteta ramane neschimbata. /etc/network/interfaces (conffile) nu se schimba.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:sf8008 = " file://hds-networking"
SRC_URI:append:sf8008m = " file://hds-networking"
# Octagon SX88V2 si SX988 (V19): scriptul masinii din OE-Alliance (meta-oe/recipes-core/init-ifupdown/<masina>/init) e
# identic cu cel SF8008 (md5 016779d9...), deci acelasi hds-networking.
SRC_URI:append:sx88v2 = " file://hds-networking"
SRC_URI:append:sx988 = " file://hds-networking"
# Qviart OG 2S 4K (OGS1712A): OE-Alliance has no init script of its own for og2s4k (the generic one), while its driver has
# /proc/stb/power/wol (hi-dvb.ko og2s4k-hiko-20230804) like the SF8008; hds-networking gives it the network in the background
# and the WOL check at shutdown of the SF8008 script.
SRC_URI:append:og2s4k = " file://hds-networking"
PR:append:og2s4k = ".hds1"
PR:append:sf8008 = ".hds1"
PR:append:sf8008m = ".hds1"
PR:append:sx88v2 = ".hds1"
PR:append:sx988 = ".hds1"
# Uclan Ustym 4K PRO (ustym4kpro): scriptul masinii din OE-Alliance (meta-oe/recipes-core/init-ifupdown/ustym4kpro/init)
# e identic cu cel SF8008, deci acelasi hds-networking.
SRC_URI:append:ustym4kpro = " file://hds-networking"
PR:append:ustym4kpro = ".hds1"
# GigaBlue UHD TRIO 4K (masina gbmv200, MACHINEBUILD gbtrio4k): scriptul masinii din OE-Alliance
# (meta-oe/recipes-core/init-ifupdown/gbmv200/init) e identic cu cel SF8008, deci acelasi hds-networking.
SRC_URI:append:gbtrio4k = " file://hds-networking"
PR:append:gbtrio4k = ".hds1"
# GigaBlue UHD TRIO 4K PRO (gbtrio4kpro, aceeasi masina gbmv200, GBT0112A): acelasi script, deci acelasi pachet ca la Trio.
SRC_URI:append:gbtrio4kpro = " file://hds-networking"
PR:append:gbtrio4kpro = ".hds1"

do_install:append:sf8008() {
	install -m 0755 ${UNPACKDIR}/hds-networking ${D}${sysconfdir}/init.d/networking
}

do_install:append:sf8008m() {
	install -m 0755 ${UNPACKDIR}/hds-networking ${D}${sysconfdir}/init.d/networking
}

do_install:append:ustym4kpro() {
	install -m 0755 ${UNPACKDIR}/hds-networking ${D}${sysconfdir}/init.d/networking
}

do_install:append:sx88v2() {
	install -m 0755 ${UNPACKDIR}/hds-networking ${D}${sysconfdir}/init.d/networking
}

do_install:append:sx988() {
	install -m 0755 ${UNPACKDIR}/hds-networking ${D}${sysconfdir}/init.d/networking
}
do_install:append:gbtrio4k() {
	install -m 0755 ${UNPACKDIR}/hds-networking ${D}${sysconfdir}/init.d/networking
}
do_install:append:gbtrio4kpro() {
	install -m 0755 ${UNPACKDIR}/hds-networking ${D}${sysconfdir}/init.d/networking
}

# Fisa 35: aceeasi pornire (lo indata, restul retelei in fundal, ifup cu fluxurile inchise) pentru cele trei Vu+ 4K.
# GigaBlue UHD TRIO 4K (gbtrio4k) o are deja prin randurile lui de mai sus, deci nu intra aici a doua oara.
HDS_RETEA_FUNDAL = "0"
HDS_RETEA_FUNDAL:vuduo4k = "1"
HDS_RETEA_FUNDAL:vuduo4kse = "1"
HDS_RETEA_FUNDAL:vuuno4kse = "1"
HDS_RETEA_FUNDAL:vuzero4k = "1"
HDS_RETEA_FUNDAL:vusolo4k = "1"
HDS_RETEA_FUNDAL:vuuno4k = "1"
HDS_RETEA_FUNDAL:vuultimo4k = "1"
SRC_URI:append = " ${@'file://hds-networking' if d.getVar('HDS_RETEA_FUNDAL') == '1' else ''}"
PR:append = "${@'.hds35' if d.getVar('HDS_RETEA_FUNDAL') == '1' else ''}"

do_install:append() {
    if [ "${HDS_RETEA_FUNDAL}" = 1 ]; then
        install -m 0755 ${UNPACKDIR}/hds-networking ${D}${sysconfdir}/init.d/networking
    fi
}

# PRF0212C: pe masinile cu scriptul networking al masinii (nu hds-networking), „ifup -a” de la start devine
# „/usr/sbin/hds-retea-pornire || ifup -a”: lo si interfetele cu fir pornesc asteptate ca inainte, iar Wi-Fi-ul porneste in
# fundal numai cand cablul are legatura (pe ZGEMMA H8.2H Plus, cu „auto wlan0” si cablu, S10networking tinea ~12 s pentru
# wlan0). Fara cablu, totul ca inainte. Pe masinile cu hds-networking randul lor nu e „ifup -a” singur, deci raman cum sunt.
SRC_URI:append = " file://hds-retea-pornire"
PR:append = ".prf1"
FILES:${PN} += "${sbindir}/hds-retea-pornire"

do_install:append() {
	install -d ${D}${sbindir}
	install -m 0755 ${UNPACKDIR}/hds-retea-pornire ${D}${sbindir}/hds-retea-pornire
	s=${D}${sysconfdir}/init.d/networking
	if [ -f "$s" ]; then
		awk 'BEGIN { z = 0; f = 0 }
			/^[ \t]*start\)/ { z = 1 }
			z == 1 && f == 0 && $0 ~ /^[ \t]*ifup -a[ \t]*$/ { sub(/ifup -a/, "/usr/sbin/hds-retea-pornire || ifup -a"); f = 1 }
			/;;/ { if (z == 1) z = 2 }
			{ print }' "$s" > "$s.hds"
		cat "$s.hds" > "$s"
		rm -f "$s.hds"
		if grep -q "hds-retea-pornire" "$s"; then
			bbnote "networking: Wi-Fi in fundal cand cablul are legatura (hds-retea-pornire)"
		else
			bbnote "networking: scriptul masinii nu are ifup -a singur la start; ramane cum e"
		fi
	fi
}

do_install:append:og2s4k() {
	install -m 0755 ${UNPACKDIR}/hds-networking ${D}${sysconfdir}/init.d/networking
}
