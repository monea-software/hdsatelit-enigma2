# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# busybox-udhcpc: scriptul nostru /etc/udhcpc.d/50default (files/hds-udhcpc-50default) in locul celui din stratul comun.
# Cel din stratul comun sterge TOATE rutele implicite (si pe cele ale celorlalte placi) si pune ruta noua fara
# "dev <placa>": cu cablul scos, Wi-Fi-ul primea adresa, dar ruta implicita ajungea tot pe cablu, deci trecerea singura
# pe Wi-Fi (Components/HdsComutareRetea.py) nu gasea niciodata o ruta prin Wi-Fi. Al nostru lucreaza numai pe placa
# raspunsului DHCP, cu "dev" si cu metrica 10 pentru placile fara fir (0 pentru cablu).
# PR:append schimba versiunea pachetelor (acelasi busybox), ca opkg sa ia busybox-udhcpc din feed.
#
# busybox-syslog (.hds2, imaginea 0.5.0, lotul imagine-050): jurnalul sistemului mai mare. /etc/syslog-startup.conf
# venea cu ROTATESIZE=256 si ROTATEGENS=1 (syslogd -s 256 -b 1: un singur fisier vechi de 256 KB), iar placa Wi-Fi
# scria ~260 KB in primele 2 minute dupa pornire, deci jurnalul de dinainte de o pana de curent se pierdea (TODO
# 17.10.2026 19:14). Acum 1024 KB si 4 fisiere vechi (cel mult ~5 MB in /home/root/logs). Fisierul e conffile, deci
# schimbarea ajunge numai cu o imagine noua (o actualizare nu rescrie un conffile schimbat).
#
# crond si crontab (.hds3, imaginea 0.7.4, 11.11.2026): pluginurile (Cron Manager din AIO Panel, CronTimers si altele)
# scriu sarcini programate, dar busybox venea fara crond (CONFIG_CROND nesetat in defconfig-ul stratului comun) si
# imaginea nu avea alt cron: sarcinile nu rulau niciodata, fara niciun mesaj. files/hds-crond.cfg pune applet-urile
# crond si crontab (fara e-mail; cu @reboot/@daily), cu dosarul /var/spool/cron/crontabs. Pachetul nou busybox-cron
# are /etc/init.d/crond (files/hds-crond, S90), care porneste crond NUMAI cand exista cel putin o sarcina (altfel
# niciun proces in plus), si dosarul /etc/cron/crontabs. Postinst-ul lui face legaturile /var/spool/cron -> /etc/cron
# (ca in stratul comun, tuxbox-links) si /etc/crontabs -> cron/crontabs (unde cauta AIO intai); daca un plugin facuse
# deja un /etc/crontabs adevarat, sarcinile lui trec in /etc/cron/crontabs. busybox cere busybox-cron, deci vine si
# la actualizarea din feed. Scriptul /etc/init.d/busybox-cron al stratului comun (alt dosar, fara conditie) nu intra.
#
# jurnalul sistemului fara nivelul debug (.hds4, imaginea 0.7.4, 12.11.2026, agentul PERF): pe Octagon SF8008 driverul
# video HiSilicon scrie „kern.debug kernel: video pts” la fiecare citire a PTS-ului; verificarea buclei SoftCSA il
# citeste la 0,5 s, deci 2 randuri pe secunda in /home/root/logs/messages, pe memoria interna (masurat pe receptorul de probe SF8008: 83% din
# randuri, ~10 MB pe zi scrisi degeaba pe eMMC, iar cele 600 de randuri puse in raportul unei caderi acopereau numai
# ~5 minute). LOGLEVEL=7 in /etc/syslog-startup.conf da syslogd -l 7: se scrie tot ce e mai urgent decat debug. In
# jurnalele de pe receptoarele de probe SF8008 si Viper 4K V20 singurele randuri debug erau „video pts” si cateva randuri yaffs
# de la pornire. Urma PTS pentru masurarea inghetarilor se ia la cerere din inelul nucleului (dmesg), de pe PC:
# unealta noastra urma_pts_receptor.py. Valoarea noua intra la urmatoarea pornire a lui syslogd; ca la
# rotirea de mai sus (acelasi conffile), sigur ajunge cu o imagine noua.
#
# klogd fara potop (.hds5, imaginea 0.7.5, 13.11.2026, agentul IPT2): files/hds-klogd-randuri-repetate.patch. Pe Viper 4K V20
# (HiSilicon) driverul decodorului scrie „audio/video cursize ... > ...” (kern.warn) de sute de ori pe secunda cand un flux
# umple decodorul (pana la 482 de randuri pe secunda, 7.178 intr-un minut, 13.11.2026); syslogd le scria pe toate in
# /home/root/logs/messages, pe memoria interna, iar cele 4 fisiere de 1 MB tineau numai ~15 minute de istoric. Acum klogd lasa
# fiecare fel de rand (textul fara cifre) de cel mult 20 de ori pe minut; err si mai grave trec mereu; cele sarite se numara
# intr-un singur rand („klogd: N repeated lines ... left out”) la primul rand din minutul urmator; dmesg le are pe toate.
# syslogd -D (DROPDUPLICATES) nu ajunge: potopul alterneaza doua randuri cu numere care se schimba. E o MASURA (mai putine
# scrieri pe flash in potop), nu reparatia blocarii de la pornirea filmelor din internet. Perechea ei: kernel.printk
# „3 4 1 7” (procps_%.bbappend). Ajunge si prin actualizare (pachetul busybox), nu numai cu imagine noua.
# Proba: test_jurnal_potop_075.py (uneltele noastre).
#
# serverele de nume ale omului (.hds6, imaginea 0.8.0, 26.11.2026, agentul PRM1; Babadem, SF8008 si SF8008 Supreme): cu DHCP,
# 50default rescria /etc/resolv.conf la pornire si la fiecare reinnoire cu serverele routerului, deci cele puse de mana in
# "Nameserver settings" se pierdeau la repornire. Acum 50default ia lista din /etc/enigma2/nameserversdns.conf (numele din
# OE-Alliance), pe care o scrie numai OK in "Nameserver settings" (Components/HdsRetea.py scrieDns, si din web); fara fisier,
# ca inainte. Perechea din imagine: Components/Network.py pune lista la loc si la pornirea interfetei.
#
# crond pornit mereu (.hds7, Actualizarea 7 de 0.8.0, 09.12.2026, UNI0912A; AS822, SimpleZOOMPanel pe Novaler 4K PRO): pana la
# .hds6 /etc/init.d/crond pornea crond numai daca exista deja o sarcina, deci o sarcina scrisa de un plugin dupa pornire
# nu rula pana la repornire, iar tabelul lui root lipsea ("crontab -l" iesea cu "can't open 'root'"). Ca in OE-Alliance
# (busybox-cron si cronie pornesc crond fara conditie): crond pornit mereu, tabelul root gol (0600) creat de postinst si
# de init cand lipseste, /etc/init.d/busybox-cron (numele OE-Alliance, chemat de pluginuri) ca legatura spre crond, iar
# postinst-ul porneste crond. Pe toate masinile si arhitecturile. ATENTIE: pachetele busybox* NU trec prin actualizarea din
# meniu (Components/HdsActualizari.py TIPARE_IMAGINE_NOUA "biblioteci" si scriptul feedului), deci .hds7 vine cu o imagine
# noua; pe receptoarele care au deja 0.8.0 reparatia o duce pachetul hdsatelit-cron (cerut de enigma2-hdsatelit).
# Tot .hds7: scriptul cauta crond dupa linia de comanda, nu dupa nume: pornit ca /etc/init.d/crond, se gasea pe sine
# (start nu mai pornea crond, stop/restart se omora singur), deci nici pluginurile care chemau crond restart nu-l porneau.
# Start cron independently of the shell that called the init script.
PR:append = ".hds9"

FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

SRC_URI += "file://hds-udhcpc-50default file://hds-crond.cfg file://hds-crond file://hds-klogd-randuri-repetate.patch"

PACKAGES =+ "${PN}-cron"
FILES:${PN}-cron = "${sysconfdir}/init.d/crond ${sysconfdir}/init.d/busybox-cron ${sysconfdir}/cron"
RDEPENDS:${PN}-cron = "${PN}"
RDEPENDS:${PN} += "${PN}-cron"
INITSCRIPT_PACKAGES += "${PN}-cron"
INITSCRIPT_NAME:${PN}-cron = "crond"
INITSCRIPT_PARAMS:${PN}-cron = "defaults 90 60"

# un singur dosar de sarcini (/etc/cron/crontabs); /var/spool/cron si /etc/crontabs trimit la el. Ruleaza si la
# facerea imaginii ($D) si pe receptor, la instalare sau actualizare; nu atinge o cale care exista deja altfel.
# Numai comenzi pe care receptorul le are (busybox): fara install (nu exista pe receptor), fara stat.
pkg_postinst:${PN}-cron () {
mkdir -p $D${sysconfdir}/cron/crontabs
chmod 0700 $D${sysconfdir}/cron/crontabs
if [ ! -e $D${localstatedir}/spool/cron ] && [ ! -L $D${localstatedir}/spool/cron ]; then
	mkdir -p $D${localstatedir}/spool
	ln -s ${sysconfdir}/cron $D${localstatedir}/spool/cron
fi
v=$D${sysconfdir}/crontabs
if [ -d "$v" ] && [ ! -L "$v" ]; then
	for f in "$v"/*; do
		[ -f "$f" ] || continue
		n=$D${sysconfdir}/cron/crontabs/${f##*/}
		if [ -e "$n" ]; then
			while IFS= read -r r || [ -n "$r" ]; do
				grep -qxF -- "$r" "$n" || printf '%s\n' "$r" >> "$n"
			done < "$f"
			rm -f "$f"
		else
			mv "$f" "$n"
		fi
	done
	rmdir "$v" 2>/dev/null || true
fi
if [ ! -e "$v" ] && [ ! -L "$v" ]; then
	ln -s cron/crontabs "$v"
fi
# .hds7: tabelul lui root (gol, 0600) cand lipseste; unul existent ramane neatins
r=$D${sysconfdir}/cron/crontabs/root
if [ ! -e "$r" ] && [ ! -L "$r" ]; then
	: > "$r"
	chmod 0600 "$r"
fi
# .hds7: pe receptor (actualizare sau instalare) crond porneste acum, nu abia la repornire; scriptul nu porneste o a doua copie
if [ -z "$D" ] && [ -x ${sysconfdir}/init.d/crond ]; then
	${sysconfdir}/init.d/crond start > /dev/null 2>&1 || true
fi
}

do_install:append() {
    install -d ${D}${sysconfdir}/udhcpc.d
    install -m 0755 ${UNPACKDIR}/hds-udhcpc-50default ${D}${sysconfdir}/udhcpc.d/50default
    f=${D}${sysconfdir}/udhcpc.d/50default
    if grep -q "$(printf '\r')" "$f"; then
        bbfatal "busybox: 50default are sfarsit de rand CRLF"
    fi
    grep -q 'ip route del default dev "$interface"' "$f" || bbfatal "busybox: 50default sterge alte rute decat ale placii"
    grep -q 'dev "$interface" metric' "$f" || bbfatal "busybox: 50default pune ruta implicita fara dev"
    grep -q 'DNS_OMULUI=/etc/enigma2/nameserversdns.conf' "$f" || bbfatal "busybox: 50default nu pastreaza serverele de nume ale omului"
    # jurnalul sistemului (0.5.0): rotirea la 1024 KB, 4 fisiere vechi; fisierul trebuie sa fie cel stiut (jurnalul in
    # /home/root/logs/messages, 256 x 1), altfel constructia se opreste in loc sa scrie peste altceva
    c=${D}${sysconfdir}/syslog-startup.conf
    [ -f "$c" ] || bbfatal "busybox: lipseste /etc/syslog-startup.conf (busybox-syslog)"
    grep -q '^LOGFILE=/home/root/logs/messages[[:space:]]' "$c" || bbfatal "busybox: syslog-startup.conf nu scrie in /home/root/logs/messages"
    grep -q '^ROTATESIZE=256[[:space:]]' "$c" || bbfatal "busybox: syslog-startup.conf fara ROTATESIZE=256 (s-a schimbat fisierul stratului comun)"
    grep -q '^ROTATEGENS=1[[:space:]]' "$c" || bbfatal "busybox: syslog-startup.conf fara ROTATEGENS=1 (s-a schimbat fisierul stratului comun)"
    sed -i -e 's/^ROTATESIZE=256\([[:space:]]\)/ROTATESIZE=1024\1/' -e 's/^ROTATEGENS=1\([[:space:]]\)/ROTATEGENS=4\1/' "$c"
    [ "$(grep -c '^ROTATESIZE=1024[[:space:]]' "$c")" = 1 ] || bbfatal "busybox: ROTATESIZE=1024 nu e pus o singura data"
    [ "$(grep -c '^ROTATEGENS=4[[:space:]]' "$c")" = 1 ] || bbfatal "busybox: ROTATEGENS=4 nu e pus o singura data"
    grep -q '^ROTATE\(SIZE\|GENS\)=\(256\|1\)[[:space:]]' "$c" && bbfatal "busybox: a ramas o valoare veche de rotire"
    # 0.7.4: fara nivelul debug in jurnalul de pe memoria interna (randul comentat al stratului comun devine LOGLEVEL=7)
    grep -q '^LOGLEVEL=' "$c" && bbfatal "busybox: syslog-startup.conf are deja LOGLEVEL (s-a schimbat fisierul stratului comun)"
    grep -q '^#LOGLEVEL=5[[:space:]]' "$c" || bbfatal "busybox: syslog-startup.conf fara randul #LOGLEVEL=5 (s-a schimbat fisierul stratului comun)"
    sed -i -e 's/^#LOGLEVEL=5\([[:space:]]\)/LOGLEVEL=7\1/' "$c"
    [ "$(grep -c '^LOGLEVEL=7[[:space:]]' "$c")" = 1 ] || bbfatal "busybox: LOGLEVEL=7 nu e pus o singura data"
    # crond (0.7.4): applet-urile in binar, cu dosarul stiut, si scriptul nostru in locul celui din stratul comun
    grep -q '^CONFIG_CROND=y$' ${B}/.config || bbfatal "busybox: CONFIG_CROND nu e pus (hds-crond.cfg)"
    grep -q '^CONFIG_CRONTAB=y$' ${B}/.config || bbfatal "busybox: CONFIG_CRONTAB nu e pus (hds-crond.cfg)"
    grep -q '^CONFIG_FEATURE_CROND_DIR="/var/spool/cron"$' ${B}/.config || bbfatal "busybox: dosarul crond nu e /var/spool/cron"
    cat ${D}${sysconfdir}/busybox.links* | grep -qx '/usr/sbin/crond' || bbfatal "busybox: crond lipseste din busybox.links"
    cat ${D}${sysconfdir}/busybox.links* | grep -qx '/usr/bin/crontab' || bbfatal "busybox: crontab lipseste din busybox.links"
    rm -f ${D}${sysconfdir}/init.d/busybox-cron
    install -m 0755 ${UNPACKDIR}/hds-crond ${D}${sysconfdir}/init.d/crond
    ln -s crond ${D}${sysconfdir}/init.d/busybox-cron
    if grep -q "$(printf '\r')" ${D}${sysconfdir}/init.d/crond; then
        bbfatal "busybox: /etc/init.d/crond are sfarsit de rand CRLF"
    fi
    # .hds7: crond porneste mereu, cu tabelul root; fara conditia veche "numai cu sarcini"
    grep -q '^tabel_root() {$' ${D}${sysconfdir}/init.d/crond || bbfatal "busybox: /etc/init.d/crond fara tabelul root (.hds7)"
    grep -q 'are_sarcini' ${D}${sysconfdir}/init.d/crond && bbfatal "busybox: /etc/init.d/crond porneste iar numai cu sarcini (.hds6)"
    grep -q '^pid_crond() {$' ${D}${sysconfdir}/init.d/crond || bbfatal "busybox: /etc/init.d/crond cauta crond dupa nume (se gasea pe sine)"
    grep -v '^[[:space:]]*#' ${D}${sysconfdir}/init.d/crond | grep -q 'start-stop-daemon' && bbfatal "busybox: /etc/init.d/crond foloseste iar start-stop-daemon -n crond"
    [ "$(readlink ${D}${sysconfdir}/init.d/busybox-cron)" = crond ] || bbfatal "busybox: /etc/init.d/busybox-cron nu trimite la crond"
    install -d -m 0700 ${D}${sysconfdir}/cron/crontabs
    # klogd fara potop (0.7.5): klogd e cel din busybox, peticit, cu klogctl
    grep -q '^CONFIG_KLOGD=y$' ${B}/.config || bbfatal "busybox: CONFIG_KLOGD nu e pus (peticul klogd n-ar ajunge in imagine)"
    grep -q '^CONFIG_FEATURE_KLOGD_KLOGCTL=y$' ${B}/.config || bbfatal "busybox: klogd fara klogctl"
    cat ${D}${sysconfdir}/busybox.links* | grep -qx '/sbin/klogd' || bbfatal "busybox: klogd lipseste din busybox.links"
    grep -q 'hds_lasa(priority, start)' ${S}/sysklogd/klogd.c || bbfatal "busybox: peticul klogd (randuri repetate) nu e aplicat"
    true
}
