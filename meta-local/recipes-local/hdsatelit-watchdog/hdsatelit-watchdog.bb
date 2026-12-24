SUMMARY = "Paznic HDSatelit pentru pornirea nativa (watchdog hardware, independent de enigma2)"
DESCRIPTION = "Proces propriu, supravegheat direct de init (linie 'respawn' separata in /etc/inittab, \
vezi sysvinit-inittab bbappend din acest strat), care hraneste watchdogul hardware (/dev/watchdog, \
driver sp805-wdt) cat timp enigma2 e sanatos si opreste hranirea la un blocaj CONFIRMAT (acelasi fir \
in stare D, acelasi wchan, minute la rand -- semnatura cunoscuta a bug-ului de kernel de la scanare). \
Daca enigma2 sau chiar tot sistemul ingheata complet, contorul hardware forteaza oricum o repornire \
dura, garantat, independent de orice software. Pazeste si ruta blackhole spre 117.78.33.205 pusa de \
hdsatelit-netguard: o verifica la 3 minute, o pune la loc daca lipseste si scrie starea in \
/var/run/hds-netguard.stare. Reporneste curat receptorul, cel mult o data pe ora, cand decodorul video nu mai \
porneste din lipsa de memorie in nucleu, si spune (fara repornire) cand demonul platformei nu si-a putut mapa \
memoria pozelor si a filmelor. Monea Software pentru HD Satelit. Detalii si dovada testarii izolate: \
STADIU-PROIECT-IMAGINE.md, sectiunea 21.09.2026; paza rutei: securitate-showiframe/REPARARE.md (L1, L3)."
LICENSE = "CLOSED"
PV = "0.1.0"
# JRK1012A: rapoartele fatale cu simbolul DVB sunt recunoscute si cand modulul placii are alt nume.
PR:append = ".jrk1012a1"
# r1 (24.09.2026): nivelul 4, paza rutei hds-netguard (securitate-showiframe/urmari-paza-progres.md)
# r2: nivelul 3 nu mai reporneste interfata numai pe tacerea web: bataia enigma2
# (Components/HdsPaznic.py, /var/run/hds-paznic.bataie, ceas monoton) si semnul „ocupat” (scanare, citirea pistelor,
# rotirea antenei), setarile config.hds_paznic.*, starea in /var/run/hds-paznic.stare, SIGKILL daca SIGTERM nu ajunge,
# nivelul 2 cu prag de ~5 min cat tine semnul „ocupat”; jurnalele de cadere in /home/root/logs (ultimele 5), nu in
# /media/hdd. Aceleasi module Python ca inainte (fara importuri noi), deci RDEPENDS neschimbat.
# r3 (05.10.2026, lotul paza-cadere-023): nivelul 5, decodorul video fara memorie: jurnalul nucleului (/dev/kmsg, altfel
# /home/root/logs/messages), decodoarele (/proc/msp/vdecNN), bataia enigma2 cu redare= si inregistrare=; o singura
# repornire curata (/sbin/reboot, nu sysrq), cel mult o data pe ora (semnul /home/root/logs/hds-paznic-decodor.repornire),
# cu motivul si in /home/root/logs/hds-caderi.log. Semnul /tmp/hds-paznic.oprire inainte de SIGTERM si SIGKILL, citit de
# enigma2.sh: oprirea ceruta de paznic nu se mai socoteste placii 2D. Tot fara importuri noi (subprocess era folosit),
# deci RDEPENDS neschimbat.
# r4 (05.10.2026): inainte de repornirea dura (sysrq 'b'), sysrq 'w' si copia jurnalului nucleului in
# /home/root/logs/hds-blocaj-*.txt (ultimele 5): stivele firelor blocate, cu numele functiilor; cat ruleaza programul de
# noapte al culegerii (/tmp/hds-culegere.pid), pragul nivelului 2 e cel lung (~5 min), ca la scanare. Import nou: errno
# (din python3-core, RDEPENDS neschimbat).
# r5 (14.10.2026, lotul cadere-radio-2): anuntul memoriei pozelor si a filmelor: cand demonul platformei (showiframe) nu
# si-a putut mapa memoria de 34611200 o (jurnalul nucleului, aceleasi citiri ca nivelul 5, sau /proc/vmallocinfo cel mult
# o data pe minut), memorie_es=lipsa in /var/run/hds-paznic.stare si o linie in jurnal; enigma2 arata mesajul. Nicio
# repornire. Fara importuri noi, deci RDEPENDS neschimbat.
# r6 (lotul cod-0425): nivelul 2 nu mai socoteste blocat un fir care nu e firul principal si care se trezeste intre
# verificari (schimbarile de context din /proc/PID/task/TID/status cresc): pe HiSilicon firul enigma2 care impinge in
# dvr un fisier redat (timeshift, inregistrare) sta in msleep in driver cat tamponul TS e plin, deci in D la fiecare
# verificare, si paznicul repornea dur receptorul dupa ~1 minut de pauza. Firul principal si firele fara numaratori
# citite raman cu regula veche. Fara importuri noi, deci RDEPENDS neschimbat.
# r7 (lotul memorie-0509): lipsa maparii de 33 MB a demonului platformei (fara randurile de esec din jurnalul nucleului)
# se crede numai cu un canal TV sau radio pornit de cel putin 30 s (bataia enigma2, redare=tv sau radio): demonul isi
# face maparea abia cand enigma2 foloseste decodorul, iar dupa o pornire direct in standby paznicul scria
# memorie_es=lipsa si enigma2 0.5.8 arata la trezire mesajul de memorie. Enigma2 nu mai arata niciun mesaj de memorie. Fara importuri noi, deci RDEPENDS neschimbat.
# r8 (versiunea 0.6.7): nivelul 6, serviciile de sistem: D-Bus (dbus-daemon), avahi-daemon si hds-nume-local pornite din
# nou, tacut, cand cad (cel mult de 3 ori pe ora fiecare, numai cele pornite la pornirea receptorului, numai dupa 3 minute
# de la pornire), cu o linie in jurnalul paznicului si starea servicii= in /var/run/hds-paznic.stare. Cel mult o pornire
# la o trecere (dbus, apoi avahi, apoi numele, la verificarile urmatoare), scriptul cu 10 s si asteptare marginita dupa
# kill(), fara sleep: o trecere ramane mult sub pragul de 60 s al watchdogului HW. Import nou: socket
# (il aduce deja python3-netclient, pentru http.client), deci RDEPENDS neschimbat.
# r9 (02.11.2026, dupa 0.6.24): nivelul 2 nu mai socoteste blocat un fir care nu e firul principal si sta in D cu wchan
# hdmicec_* (WCHAN_FIRE_LASATE_DEOPARTE): enigma2 lasa deoparte firul CEC blocat in driverul hi_hdmicec (SF8008 din
# 2024), dar paznicul repornea dur receptorul la ~1 minut dupa fiecare pornire. Fara importuri noi, deci RDEPENDS
# neschimbat.
# r10 (02.11.2026, tot 0.6.25): actualizarea din meniu reporneste numai interfata, deci paznicul vechi ar fi rulat pana
# la repornirea receptorului (pe un SF8008 V3, inca o repornire dura). pkg_postinst il opreste curat la instalare
# (SIGTERM: on_sigterm dezarmeaza watchdogul HW cu 'V' si iese), iar init il porneste din nou din inittab
# (wdg:3:respawn) cu scriptul nou. Fara importuri noi, deci RDEPENDS neschimbat.
# r11 (02.11.2026, tot 0.6.25): firul CEC se iarta numai cat firul principal al enigma2 e viu;
# cand interfata iese si firul ramas in D o tine „Z” (zombie), init nu mai porneste alta interfata, iar paznicul il
# socoteste din nou blocaj (repornirea dura), altfel ecranul ar ramane negru. Fara importuri noi, deci RDEPENDS neschimbat.
# r12 (04.11.2026, raportul 481062): firul principal al enigma2 mort intr-un Oops, cu celelalte fire vii: repornirea dura
# r13 (06.11.2026, 071): cate un rand la iesirea enigma2 (codul corelat cu parintele si pornirea din /proc), durata si
# prima bataie; o prima bataie peste 90 s se anunta separat. Fara nicio bataie: numai stive la 180 si 600 s, cel mult
# doua copii pe proces; nicio hotarare noua de repornire. Fara importuri noi, deci RDEPENDS neschimbat.
# r14 (11.11.2026, 0.7.4, LinuxSat 164125 #969426): cat ruleaza un proces opkg (actualizarea din meniu sau web,
# Extensii, SSH, reparatia de la pornire) bataia se socoteste „ocupat” cu motivul actualizare: nivelul 3 nu opreste
# enigma2, nivelul 5 nu reporneste receptorul, nivelul 2 are pragul lung; cel mult o ora pe proces. O iesire a enigma2
# in timpul unei instalari din interfata oprea opkg la jumatate (fisiere amestecate, interfata care nu mai porneste).
# Tot in r14: „memoria pozelor lipseste” citita din vmallocinfo se crede numai dupa doua citiri la rand fara mapare (o
# citire falsa noaptea, V20, dadea anuntul si putea cere o repornire in standby de prisos). Tot cu r14 ajunge pe receptoare
# si paznicul care merge fara /dev/watchdog (56a30f81a, ramas pe r13). Fara importuri noi, deci RDEPENDS neschimbat.
# r16 (15.11.2026, 0.7.6, asistenta 430032): nivelul 6 nu mai porneste avahi sau numele local in paralel cu cine le
# porneste deja: cat ruleaza /etc/init.d/rc sau rcS (cel mult 15 minute de la pornire) nimic nu e cazut, iar avahi si
# numele local sunt cazute numai cand lipsesc la doua verificari la rand (interfata le opreste si le porneste singura
# la schimbarea retelei). Fara importuri noi, deci RDEPENDS neschimbat.
# Tot in r16 (RFU, asistenta 430032): force_hard_reboot scrie intai un rand in /home/root/logs/hds-caderi.log (fsync),
# apoi stivele si sysrq. Tot in r16 (WDG, asistenta 430032, G1): pas_iesire_ceruta opreste enigma2 care nu iese in 45 s
# de la semnul iesirii cerute (SIGTERM, SIGKILL dupa 5 s), cu rand in hds-caderi.log. Fara importuri noi.
# r17 (15.11.2026, 0.7.6, MIB, asistenta 430032): cand avahi sau numele local e socotit cazut, o data pe cadere, randul
# "de ce" in jurnalul paznicului si in hds-servicii.log (uptime, fisierul pid ramas sau lipsa, ultimele randuri din
# messages); randul de pornire al paznicului spune uptime-ul si daca ceasul e inca ora salvata (fake-hwclock). Fara
# importuri noi (data salvata socotita fara calendar), deci RDEPENDS neschimbat.
# r18 (16.11.2026, 0.7.7, UPD, dorinelu forum 795 #2668): iesirea ceruta care nu se termina e oprita si la repornirea
# sau oprirea receptorului, afisaj si Kodi (codurile 1, 2, 4, 15; enigma2.sh face apoi ce s-a cerut). Fara importuri noi.
# r19 (0.7.7, STV, stivele de pe receptorul de proba): stivele enigma2 se cer intai firului de stive al imaginii, pe teava
# /tmp/hds-stive-<pid>.cerere (toate firele citite din Python, sigur); faulthandler numai daca firul nu raspunde in 2 s:
# inaintea opririi SIGRTMIN+9 (toate firele), la pornirea fara bataie SIGRTMIN+7 (numai firul principal); un enigma2
# mai vechi (fara SIGRTMIN+9) primeste ca pana acum SIGRTMIN+7 numai inaintea opririi. Fara importuri noi.
# SGK1: record the reason before SIGKILL, without changing recovery deadlines.
# r21 (25.11.2026, 0.8.0, WDG0, gol gasit de JHD9): o tema straina in proba (/tmp/hds-skin-proba) care nu ajunge la prima
# bataie in 360 s de la incarcare e oprita ca un blocaj moale (semnul paznicului), iar la pornirea urmatoare tema e
# refuzata si revine HD Satelit. Fara importuri noi.
# r27: pastreaza protectia scripturilor opkg si a copiilor ramasi dupa parinte;
# identitate PID + starttime si acelasi termen maxim al instalarii, fara prelungire pe fiecare copil.
# r28 (01.12.2026, TDN1811, TODO 18.11 10:20): un rand in jurnalul paznicului cand intre doua hraniri ale ceasului de garda
# trec peste 30 s (cel mult unul la 10 minute, restul numarat). Nicio hotarare noua de repornire. Fara importuri noi.
# r28 (01.12.2026, AVH0112A, asistenta AS348, Vu+ Zero 4K 0.8.0): (1) paza opririi: /etc/init.d/hds-oprire-paza, legat
# K00 in rc0.d si rc6.d (legaturi puse aici, fara update-rc.d, ca nicio instalare sa nu-l cheme cu "stop"), porneste un ceas
# in sesiunea lui rc care, daca oprirea sau repornirea nu s-a terminat in 120 s (rc 6 omorat de un script de oprire, cum
# facea K19avahi-daemon cu pid-ul gol), face reboot -f / poweroff -f, apoi sysrq; asteapta cat ruleaza ofgwrite sau opkg;
# setarea config.hds_paznic.repornire_fortata (implicit Da), pe ecran si in web. (2) curata_pid_serviciu si pentru dbus:
# pid-ul /run/dbus/pid fara dbus-daemon --system viu se sterge inainte de `dbus-1 start` (init-ul OE-Alliance de pe
# receptoarele actualizate lua pid-ul gol drept dbus viu). Fara importuri noi, deci RDEPENDS neschimbat.
# r28.hr1.avh1 (02.12.2026, UNI0212A, unirea rundei 5): ambele r28 de mai sus impreuna (randul de hranire intarziata al
# lui TDN1811 si paza opririi a lui AVH0112A); PR peste amandoua (r28.hr1 si r28), ca pachetul sa ajunga si unde a fost pus
# unul din ele la proba.
# r29 (02.12.2026, PRF0212A, masurat pe ZGEMMA H8.2H Plus .129): paznicul lua 3,7-9 % dintr-un nucleu in repaus (treceri
# de 0,4-1,3 s de procesor la 15 s), aproape tot in open() pe /proc (~1 ms pe fisier acolo, os.read 0,12-0,2 ms).
# /proc se citeste cu os.read; o singura trecere stat pe verificare pentru enigma2 si instalare (_TABEL), cmdline-ul unui
# proces o data pe (pid, inceput, nume); starea firelor din stat, wchan numai pentru D; setarile despartite numai cand
# textul se schimba. Aceleasi hotarari. Fara importuri noi, deci RDEPENDS neschimbat. (r28 = AVH0112A, alta ramura: la
# unire PR-ul cel mai mare, cu ambele schimbari.)
# r29.prf0212a.avh1 (02.12.2026, UNI0212B, unirea rundei 6): r29 PRF0212A peste r28.hr1.avh1 (TDN1811 + AVH0112A),
# toate schimbarile impreuna; PR peste r29.prf0212a si peste r28.hr1.avh1.
# r30 (02.12.2026, TDN0212F, din peticul FX2/03, AS219 ozgurc67 Vu+ Solo SE; hotararea coordonatorului 02.12 07:32): dupa
# un oops in driverul dvb (raportul numeste un modul [dvb...]), nivelul 2 confirma firul blocat in D dupa 2 verificari, nu 4,
# iar cand aceeasi interfata care batea inainte de oops tace 60 s receptorul reporneste dur; o interfata noua ramane la
# nivelul 2; nimic cat enigma2 e ocupat, cat ruleaza opkg sau culegerea de noapte. r30 sorteaza peste r27.cpu1, r28.* si
# r29.prf0212a ale ramurilor de unit. Fara importuri noi.
# r30.tdn0212f.prf1 (02.12.2026, UNI0212B, unirea rundei 6): r30 TDN0212F peste r29.prf0212a.avh1 (PRF0212A, TDN1811,
# AVH0112A), toate schimbarile impreuna; PR peste r30.tdn0212f si peste r29.prf0212a.avh1.
# r31 (02.12.2026, 0.8.0, TEH0212B, TODO 15.11 nr 98): tema straina fara bataie in 360 s nu mai e oprita si nu mai e
# refuzata; paznicul scrie o data pe proces randul cu tema si stivele firelor Python (hotararea coordonatorului 10:10).
# Fara importuri noi.
# r31.teh1.tdn1 (02.12.2026, UNI0212B, unirea rundei 6): r31 TEH0212B peste r30.tdn0212f.prf1 (TDN0212F, PRF0212A, TDN1811,
# AVH0112A), toate schimbarile impreuna; PR peste r31.teh1 si peste r30.tdn0212f.prf1.
# r32 (04.12.2026, RBT0412A, AS436 SF8008 Italia: top arata paznicul la 73% intr-o clipa; media masurata 2,1-3,2 %, un pas
# ~0,3-0,5 s de procesor la 15 s): firele nucleului (parintele 2) nu se mai citesc la fiecare verificare in _tabel_proc,
# in cautarea instalarii si in cautarile dupa nume: tinute minte dupa (pid, inode-ul dosarului din /proc, din readdir);
# un pid refolosit are alt inode si se citeste din nou; procesele obisnuite se citesc ca inainte. Aceleasi hotarari.
# Fara importuri noi. r32 sorteaza peste r31.teh1.tdn1.
# r32 (15.12.2026, USB1512A, gobi2000 forum 948, Viper 4K V10): la pornire paznicul pune kernel.panic=10 cand nucleul il
# are 0 (CONFIG_PANIC_TIMEOUT=0 pe viper4k si u57), ca o panica (fir agatat, softlockup, hung task) sa reporneasca singura
# placa in 10 s, nu s-o lase oprita pana la ceasul de garda sau pana la priza. Probat pe .122: sysrq c -> inapoi in ~17 s.
# Si: cand paznicul porneste din nou fara repornirea placii (actualizarea pachetului, schimbarea nivelului init), timeout-ul
# lasat de oprirea curata (3600 s cerut, 358 s pe sp805) se pune inapoi la cel de dinainte, tinut minte la oprire in
# /var/run/hds-paznic.timeout-placa; fara fisier numai 358 s -> 60 s (pe .122 ramanea 358 s pana la pornire).
# Si: un fir al paznicului scrie in /home/root/logs/hds-nucleu.log (cu fsync, cel mult 256 KB + .1) randurile nucleului
# care spun ceva la o blocare (erori, USB/xhci, lockup, hung task, Oops, stiva de dupa o eroare), fiindca nucleele nu au
# pstore si syslog nu face fsync (gobi2000: nicio blocare n-a lasat vreun rand al nucleului); fara dubluri cand paznicul
# porneste din nou (secventa in /var/run/hds-paznic.nucleu-secv). Pe .122 ca paznic adevarat: ~0,9% dintr-un nucleu,
# zgomotul dvb lasat afara. Fara importuri noi.
# r33 (15.12.2026, NEU1212A): unirea pentru 0.8.1 a celor doua r32 de mai sus (RBT0412A spf1 + USB1512A), ambele miscari pastrate.
# r33 (NEU1212A grup E): si sufixul .bts1212i1 al paznicului bts1212i (bts1212i-strat) unit peste r33.
# PZR1212A: pornire adaptata RAM-ului, fereastra activa si limita persistenta de recuperari GUI.
# r33 (NEU1212A, 15.12): si sufixul .pzr1 al PZR1212A (pornirea adaptata RAM-ului) unit peste r33.
# r34: feed before slow logging and after a long healthy pass, track plugin progress.
# r35: FLH2112A, the sample kept for an unclean stop is written on flash only when it says something or every 15 minutes (it
#     was every 60 s); the interface log rows still in RAM are put in the file when the interface is silent and before a
#     hard restart (test: teste/test_flh2112a_paznic.py)
# r36: a main thread found in D is not hung when its own heartbeat moved since the last check (reset of a paused receiver, 22.12.2026).
# r37: PUB2112A, the preinst and the line of opkg.conf below; the program is the one of r36.
PR = "r37"

SRC_URI = "file://hds-watchdog.py file://hds-servicii-pregateste file://hds-oprire-paza"
S = "${UNPACKDIR}"

inherit allarch

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${bindir}
    install -m 0755 ${S}/hds-watchdog.py ${D}${bindir}/hds-watchdog.py
    install -m 0755 ${S}/hds-servicii-pregateste ${D}${bindir}/hds-servicii-pregateste
    sh -n ${D}${bindir}/hds-servicii-pregateste || bbfatal "hds-servicii-pregateste: eroare de sintaxa"
    install -d ${D}${sysconfdir}/init.d ${D}${sysconfdir}/rc0.d ${D}${sysconfdir}/rc6.d
    install -m 0755 ${S}/hds-oprire-paza ${D}${sysconfdir}/init.d/hds-oprire-paza
    sh -n ${D}${sysconfdir}/init.d/hds-oprire-paza || bbfatal "hds-oprire-paza: eroare de sintaxa"
    if grep -q "$(printf '\r')" ${D}${sysconfdir}/init.d/hds-oprire-paza; then
        bbfatal "hds-oprire-paza: sfarsit de rand CRLF, nu ar rula pe receptor"
    fi
    ln -sf ../init.d/hds-oprire-paza ${D}${sysconfdir}/rc0.d/K00hds-oprire-paza
    ln -sf ../init.d/hds-oprire-paza ${D}${sysconfdir}/rc6.d/K00hds-oprire-paza
    # paza: scriptul instalat trebuie sa fie Python valid, cu sfarsit de rand LF si cu adresa pazita;
    # altfel constructia se opreste (un paznic care nu porneste nu mai hraneste nici watchdogul HW)
    if grep -q "$(printf '\r')" ${D}${bindir}/hds-watchdog.py; then
        bbfatal "hds-watchdog.py: sfarsit de rand CRLF, nu ar porni pe receptor"
    fi
    grep -q '^NETGUARD_IP = "117\.78\.33\.205"$' ${D}${bindir}/hds-watchdog.py || \
        bbfatal "hds-watchdog.py: lipseste NETGUARD_IP = 117.78.33.205"
    python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' \
        ${D}${bindir}/hds-watchdog.py || bbfatal "hds-watchdog.py: eroare de sintaxa Python"
}

FILES:${PN} = "${bindir}/hds-watchdog.py ${bindir}/hds-servicii-pregateste ${sysconfdir}/init.d/hds-oprire-paza \
    ${sysconfdir}/rc0.d/K00hds-oprire-paza ${sysconfdir}/rc6.d/K00hds-oprire-paza"

# python3-core: struct/signal/os/sys (module built-in, verificat ca NU au reteta separata in
# python3-manifest.json -- vin cu core). python3-fcntl: verificat DIRECT in python3-manifest.json
# (openembedded-core/meta/recipes-devtools/python/python3/python3-manifest.json, linia ~592) -- "fcntl"
# e subpachet SEPARAT (extensie .so proprie), NU vine automat cu core. python3-netclient (adaugat
# 21.09.2026, pentru sondarea HdsWebControl la blocaj moale): verificat DIRECT in acelasi manifest,
# linia ~829 -- pachetul "netclient" contine "${libdir}/python.../http" (deci http.client), separat de
# core, indiferent de ce alte pachete mai sunt instalate pe imagine.
# python3-misc (24.09.2026, verificarea adversariala a pazei): manifestul pune os/struct/signal/subprocess/
# selectors/threading in "core", dar imaginea noastra are numai .pyc (fara .py) pe primul nivel, care nu se
# potrivesc tiparelor lui core si cad in python3-misc. Dovada e pkgdata din build, nu manifestul:
# tmp/pkgdata/u57/runtime/python3-misc (FILES_INFO) are os.pyc, struct.pyc, signal.pyc, subprocess.pyc,
# selectors.pyc, threading.pyc; python3-core are numai _posixsubprocess, select si fcntl (.so).
# iproute2-ip: /sbin/ip.iproute2 (stie "blackhole" si "show exact"), acelasi ca in hdsatelit-netguard.
RDEPENDS:${PN} = "python3-core python3-misc python3-fcntl python3-netclient iproute2-ip shadow"

# Paznicul care merge se opreste curat dupa instalare, ca init sa-l porneasca din nou cu scriptul nou (r10). Numai pe
# receptor ($D gol): la construirea imaginii nu ruleaza nimic, iar o imagine noua n-are un paznic vechi. Procesul se
# gaseste dupa linia de comanda din /proc, nu dupa nume (pidof din busybox vede python3). Numai SIGTERM, niciodata
# SIGKILL: fara 'V' (magic close), watchdogul HW ar reporni receptorul in 60 s.
# PUB2112A (22.12.2026): what must happen BEFORE the update from 0.7.x or 0.8.0 changes the interface. It stands here because this package is
# on every receiver since 0.7.0, is in every update and is among its first packages (hdsatelit-feed, also early, never goes in an update);
# hdsatelit-skin-2k, enigma2-hdsatelit-afisaj-tableta and the boot screens, with files that moved, depend on this version, so it comes before.
# 1. The update is stopped when it cannot end: a full memory in the middle leaves half an interface. The code on those receivers checks
#    neither the internal memory (only when stare.json has the installed sizes, no feed does) nor the RAM, where the packages of the update
#    and those opkg downloads by itself all stay. MB that must be free, only on receivers with little, measured one by one.
#    Internal memory 110 = 73 taken by the update on H8.2H SE (145 -> 72 MB free on the receiver; on H8.2H Plus the files grow by the same
#    117 MB before the compression of ubifs) + 11 kept by ubifs for the 16 MB not written yet (point 3) + 25 to spare.
#    "only have ... available" are the words that code knows: the user reads "Nu mai este loc in memoria receptorului". opkg is stopped by
#    a signal, not by "exit 1": after a failed preinst it writes this package as half-installed with the new version, and the next try would
#    not look at the memory again. Stopped, it has written nothing in its status: the next try is the whole one.
#    With too little RAM the update is not given up: the mark of the update stays, so at the next start of the interface the program of
#    point 2 does it before enigma2 starts, with the memory enigma2 had. If that is not enough either, the mark and the line of opkg.conf go
#    away, after that program has written the mark again: one try, then the old interface starts as before.
# 2. Power lost from here on: the update is finished at the next start by /usr/bin/hds-actualizare-intrerupta.py, the one of the OLD
#    interface until the new one is written. It installs without --force-overwrite and stops at the files that moved between our
#    packages ("hdsatelit-skin-2k: file already provided by hdsatelit-skin"), but it takes the options of opkg.conf. The line goes away
#    with the first of: the postinst below or that of enigma2-hdsatelit (opkg runs them at the end of the transaction), the next start of
#    the new interface (enigma2.sh).
# 3. On ubifs, in every update that brings this package: while opkg works, the kernel leaves at most 16 MB unwritten. ubifs keeps room for
#    what is not written yet as if it could not be compressed, and opkg writes the interface faster than the flash takes it: on H8.2H SE
#    (22.12.2026) / went from 145 MB free to 4 MB with 132 MB unwritten, and back to 72 MB once written. Measured with 50 MB written there:
#    lowest 15 MB free as it was, 15 with a `sync` every 2 s, 36 with this limit, 47 at the end each time, in the same 12 s in all. Put
#    back when opkg has ended, after 15 minutes at most, or by any restart.
pkg_preinst:${PN}() {
    [ -n "$D" ] && exit 0
    if grep -q ' / ubifs ' /proc/mounts 2>/dev/null; then
        o=$PPID
        while [ "$o" -gt 1 ] 2>/dev/null && [ "$(cat /proc/$o/comm 2>/dev/null)" != opkg ]; do
            o=$(sed -n 's/^PPid:[^0-9]*//p' /proc/$o/status 2>/dev/null)
        done
        (
            set +e
            cd /proc/sys/vm || exit 0
            r=$(cat dirty_ratio)
            b=$(cat dirty_background_ratio)
            [ "${o:-1}" -gt 1 ] && [ "$r" -gt 0 ] && [ "$b" -gt 0 ] || exit 0
            echo 4194304 > dirty_background_bytes
            echo 16777216 > dirty_bytes
            n=0
            while [ "$(cat /proc/$o/comm)" = opkg ] && [ $n -lt 450 ]; do
                sleep 2
                n=$((n + 1))
            done
            echo $r > dirty_ratio
            echo $b > dirty_background_ratio
        ) > /dev/null 2>&1 < /dev/null &
    fi
    case "$(sed -n 's/^Version: //p' /var/lib/opkg/info/enigma2-hdsatelit.control 2>/dev/null | head -n 1)" in
        0.7.*|0.8.0*) ;;
        *) exit 0 ;;
    esac
    opreste() {
        echo "$1"
        sleep 1
        p=$PPID
        while [ "$p" -gt 1 ] 2>/dev/null; do
            [ "$(cat /proc/$p/comm)" != opkg ] || kill -9 "$p"
            p=$(sed -n 's/^PPid:[^0-9]*//p' /proc/$p/status)
        done
        exit 1
    }
    loc=0
    ram=0
    case "$(sed -n 's/^machinebuild=//p' /etc/hdsatelit-model 2>/dev/null | head -n 1)" in
        zgemmah8se) loc=110 ;;
        zgemmah82hplus) loc=110; ram=70 ;;
    esac
    l=$(df -kP / 2>/dev/null | tail -n 1 | awk '{ print int($4 / 1024) }')
    r=$(awk '/^(MemAvailable|SwapFree):/ { s += $2 } END { print int(s / 1024) }' /proc/meminfo 2>/dev/null)
    if [ "${l:-$loc}" -lt "$loc" ]; then
        rm -rf /etc/enigma2/hds-actualizare.in-curs /tmp/hds-actualizare
        opreste "hdsatelit: only have $l MB available in the internal memory, the update needs $loc MB. Stopped before the interface was changed."
    fi
    f=/etc/opkg/opkg.conf
    if [ -f "$f" ] && ! grep -q '^option force_overwrite ' "$f"; then
        if { cat "$f"; echo "option force_overwrite 1"; } > "$f.hds-nou"; then
            mv -f "$f.hds-nou" "$f"
            sync
        fi
        rm -f "$f.hds-nou"
    fi
    if [ "${r:-$ram}" -lt "$ram" ]; then
        if grep -q -x enigma2 /proc/[0-9]*/comm 2>/dev/null; then
            opreste "hdsatelit: only have $r MB available in RAM, the update needs $ram MB. It goes on by itself at the next start of the interface."
        fi
        ( sleep 30; rm -f /etc/enigma2/hds-actualizare.in-curs; sed -i '/^option force_overwrite 1$/d' "$f" ) > /dev/null 2>&1 < /dev/null &
        opreste "hdsatelit: only have $r MB available in RAM even without the interface, the update needs $ram MB. Stopped before the interface was changed."
    fi
    exit 0
}

pkg_postinst:${PN}() {
    [ -n "$D" ] && exit 0
    # the line of the preinst; kept while the interface is still the old one (the transaction ended half way, the next start goes on)
    case "$(sed -n 's/^Version: //p' /var/lib/opkg/info/enigma2-hdsatelit.control 2>/dev/null | head -n 1)" in
        0.7.*|0.8.0*) ;;
        *) sed -i '/^option force_overwrite 1$/d' /etc/opkg/opkg.conf 2>/dev/null || true ;;
    esac
    for p in /proc/[0-9]*; do
        c=$(tr '\0' ' ' 2>/dev/null < "$p/cmdline") || continue
        case "$c" in
            *python3*/usr/bin/hds-watchdog.py*) kill -TERM "${p#/proc/}" 2>/dev/null || true ;;
        esac
    done
    exit 0
}
