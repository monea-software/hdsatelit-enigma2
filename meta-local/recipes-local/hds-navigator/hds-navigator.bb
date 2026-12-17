SUMMARY = "HDSatelit: lansatorul navigatorului web pe receptor (WPE WebKit pe framebuffer)"
DESCRIPTION = "Program mic care porneste WPE WebKit cu o platforma WPE proprie pentru fbdev: cadrele paginii \
vin in memorie partajata si se copiaza pe /dev/fb0, telecomanda se citeste din evdev, comenzile vin pe \
intrarea standard (o comanda pe rand), starea iese pe iesirea standard (randuri HDS-NAV). Proces separat \
de enigma2, pornit la cerere; intra in imagine prin hdsatelit-base. Monea Software pentru HD Satelit."
LICENSE = "GPL-2.0-only & MIT"
LIC_FILES_CHKSUM = "file://hds-navigator.c;beginline=2;endline=3;md5=fb87bc14f85a0e8e73d2e038b3c2f7e1 \
                    file://hds-hbbtv.js;beginline=5324;endline=5342;md5=a27e35cdfe59b078f9273144a89e57db"
PV = "0.7.0"
# r1: la repornirea pe procesor (GL cazut) procesele WebKit ale incercarii cu GL se culeg inainte de execv (nu mai raman
# zombi pana la inchiderea aplicatiei)
# r2: comanda paginii "av" (filmele aplicatiilor HbbTV, obiectul A/V) trece spre enigma2, care le reda pe playerul
# receptorului; starea data paginii spune "av":1
# r3 (versiunea 0.6.7): SCRIPT_MENIURI, in afara modului HbbTV: meniurile paginilor care se deschid numai sub mouse
# (reguli CSS :hover, ca "other files" din interfata web a unui modul) se deschid si la focalizarea data de sageti
# (aceleasi reguli copiate cu :focus-within intr-o foaie a lansatorului)
# r4 (0.7.4, NB): EXIT inchide de pe orice pagina, Inapoi/RECALL (KEY_BACK, KEY_LAST) si Ă˘â‚¬Ĺľ<Ă˘â‚¬ĹĄ merg o pagina inapoi si
# ies de pe prima; marginile paginii (--margine-x/-y); pe procesor nice 10 (si, in afara HbbTV, un fir de pictura si
# 25 de cadre pe secunda)
# r5 (0.7.5, HBB): adaptarile pe situri in hds-hbbtv.js; hub-ul TVP cu sectiunea lipsa la post trece pe pagina
# lui principala (#mainpage) in loc sa ramana la "Trwa wczytywanie"
# r6 (0.7.5, CRM): scurtaturile meniului Aplicatii: --agent (User-Agent-ul intreg) si --script (harta tastelor
# aplicatiei, pusa in fiecare document); aceleasi argumente ca hds-chromium
# r7 (0.7.5, H20-AUTOPLAY): in modul HbbTV autoplay permis si cu sunet (website-policies), pentru <video> HTML5
# r8 (0.7.5, WAS): hds-hbbtv.js da aplicatiilor HbbTV WebAssembly scris in JavaScript (polywasm 0.2.0, MIT,
# https://github.com/evanw/polywasm) cand WebKit nu-l are (ARMv7); de aici si MIT in LICENSE
# r9 (0.7.5, HBX): functiile de eveniment puse pe <object> inainte de type ajung la evenimente (aplicatia TVP de pe
# DVB-T afla ca filmul merge si scoate "Trwa wczytywanie"); acelasi numar de randuri, nota MIT neatinsa.
# r10 (0.7.7, YTB): --autoplay: filmele aplicatiilor din meniul Aplicatii (YouTube pentru televizor) pornesc si cu sunet
# r11 (0.7.7, HB4): hds-hbbtv.js: aplicatia TVP a canalelor terestre (hbb-prod.tvp.pl/apps/manager) primeste starea
# filmului motorului Object asa cum o citeste (stateReady) si merge pe playerul receptorului (MediaSource ascuns numai
# acolo); altfel cadea la primul PlayStateChange si ramanea la "Trwa wczytywanie". Tot r11 (HB4 runda 2, neconstruit
# inca): pe virtual-channel o singura reincarcare cand pagina sta la incarcare 20 s fara film (alta greseala TVP).
# Nota MIT neschimbata, mutata cu randurile adaugate inaintea ei.
# r12 (0.7.7, HB4 runda 3): in afara modului HbbTV si CAM pagina se arata (PRIMA-PAGINA) si la primul cadru dupa
# angajare, cu progresul peste 50 % sau dupa 3 s, nu abia la sfarsitul incarcarii (paginile grele pe procesoarele slabe:
# Vu+ Solo SE, Viper 4K V10); randul PRIMUL-CADRU spune cand vine primul cadru.
# r13 (0.7.7, SRV): hds-hbbtv.js: cand desenul e pe procesor (fara compunere: rezerva pe Mali-450) animatiile CSS fara
# sfarsit ale paginilor HbbTV merg cu ~10 cadre pe secunda (oprite si mutate de strat), altfel tineau firul paginii ocupat si
# aplicatia ramanea pe ecranul de incarcare (ServusTV On). Nota MIT neschimbata, mutata cu randurile adaugate (+88).
# r14 (0.7.7, V1S): tasta tinuta pe procesor: o singura sageata sau P+/P- in zbor spre pagina; repetarile telecomenzii
# venite cat pagina n-a terminat tasta de dinainte (mesajul hdsnavtasta) se sar, ca sa nu se adune la coada (Viper 4K V10:
# pagina se tot muta secunde dupa eliberare); la eliberare randul TIMP repetari-sarite N. Nota MIT neatinsa.
# r15 (0.7.7, ERT): hds-hbbtv.js: gaura filmului se pune si cand obiectul A/V are pointer-events:none (al lui sau de la un
# parinte; aplicatia ERT de pe ERT World 39,0E): elementsFromPoint nu-l intorcea, deci scena aplicatiei ramanea opaca peste
# film (sunet, ecran negru); pe durata cautarii o regula a stratului face tinta orice element. Nota MIT neschimbata, mutata
# cu randurile adaugate (+45).
# r16 (0.7.8, CR2): hds-hbbtv.js: pe paginile aplicatiei TVP manager (hub-ul TVP GO al TVP 1 de pe satelit, in afara de
# virtual-channel) cand "Trwa wczytywanie" sta pe ecran 30 s fara film: un rand in jurnalul paginii cu cererile neterminate
# si o singura reincarcare (asistenta 764371, Vu+ Uno 4K SE). Nota MIT neschimbata, mutata cu randurile adaugate (+114).
# r19 (0.7.8, NAVJ4): JSC_useDFGJIT=0 impus si cand vine din mediu; JIT-ul de baza cerut (JSC_useJIT=1) cand WebKit-ul il are.
# r20 (dupa 0.7.8, JIT8): rezerva fara JIT in lansator: dupa doua porniri la rand cu procesul web cazut pe procesor (caderea cu
# GL nu se numara) navigatorul porneste pe interpretor; /etc/enigma2/hds-navigator-jit-cazut tine numarul (0, 1, 2), facut de
# root cu scriere pentru toti (modul HbbTV ruleaza fara root). Vine in feed impreuna cu WebKit-ul cu JIT (r0.video3.jit3).
# Tot r20: JSC_useRegExpJIT=1 langa JSC_useJIT=1 (pe 32 de biti JIT-ul expresiilor regulate e oprit din fabrica), 0 in rezerva.
# Tot r20: cand rezerva a pus pornirea pe interpretor si procesul web cade si acolo, numaratoarea se sterge (pagina cade si fara JIT).
# r21 (0.8.0, HBB9): copia de rezerva hds-hbbtv.js adusa la zi cu cea din enigma2 (era ramasa la r16; intre timp AS191 si
# altele): <video>/<audio> HTML5 cu sursa http(s) HLS/DASH/MP4/TS/MP3 pe playerul receptorului prin comenzile "av" (si
# sursa scrisa in HTML: src, <source>, autoplay), pause()/resume() pe obiectul A/V (ADN Play). Nota MIT neschimbata,
# mutata cu randurile adaugate (randurile 3368-3386).
# r22 (0.8.0, VLY0): comanda "volum <0-100> <0|1> <ms>": bara de volum desenata de lansator in strat, sus in dreapta, cat
# lansatorul tine ecranul (aplicatia YouTube si celelalte); enigma2 nu poate desena atunci (lacatul pe fb0).
# r23 (0.8.0, YTS0): --marire-la-copiere si in afara HbbTV cand desenul e pe procesor (aplicatiile pe Vu+ Solo SE si
# celelalte placi fara EGL folosibil: pagina desenata la 1280x720, nu 1920x1080); stratul isi ia zonele inapoi la scara copiei.
# r24 (0.8.0, LAN1): copia de rezerva hds-hbbtv.js adusa la zi: canPlayType pe <video>/<audio> spune "maybe" la tipurile
# playerului receptorului; hls.js si dash.js care nu pot reda aici (fara MediaSource cu decodor) primesc o punte mica spre
# <video>, deci spre playerul receptorului (Rubidia: Video Mediterraneo, Video Regione; wedo tv pe 13E). Nota MIT neschimbata,
# mutata cu randurile adaugate (randurile 3763-3781).
# r26 (JITD; r25 e pastrat pentru lotul WVN1): treapta rapida a compilatorului JavaScript (DFG) pornita pe ARMv7 (JSC_useDFGJIT=1; cere libwpewebkit ...jit4,
# cu peticul 0033; o biblioteca fara DFG compilat nu ia in seama variabila). Rezerva pe trepte: fisierul numaratorii tine doua
# cifre; doua porniri la rand cazute cu treapta rapida -> numai treapta de baza ("JIT-REZERVA baza"), inca doua -> interpretor.
# r27 (0.8.0, WVN1; r25 a fost numele de proba): Encrypted Media Extensions pornite in setarile paginii (webkit_settings_set_enable_encrypted_media): in WPE
# sunt oprite din fabrica, deci filmele protejate (Netflix si celelalte, prin libocdm) nu ar avea EME nici cu WebKit-ul cu EME.
# Tot r27 (WVN1): cererea de permisiune EME (WebKitMediaKeySystemPermissionRequest) acceptata; WebKit refuza implicit orice
# permisiune, deci requestMediaKeySystemAccess dadea NotSupportedError (vazut pe Octagon 25.11).
# r29 (0.8.0, HBL1): copia de rezerva hds-hbbtv.js adusa la zi cu reparatiile facute de mana la Lanus (Octagon SF8008,
# AS211, AS218): puntea hls.js / dash.js pusa mereu (si cu MediaSource cu decodorul imprumutat; filmele protejate raman la
# biblioteca), fundalul propriu al <video> transparent cat filmul merge pe playerul receptorului, bara ADN PLAY ascunsa cat
# filmul reda, anuntul receptorului in pagina (ev "anunt"), paginile XHTML cu greseli de XML citite iar ca HTML (AS220, CLUB TV).
# Nota MIT neschimbata, mutata cu randurile adaugate (4307-4325).
# r32 (0.8.0, HBW1): copia de rezerva hds-hbbtv.js adusa la zi cu reparatiile facute de mana la Lanus (AS244, wedo tv
# de pe 13E), facute generale: bindToCurrentChannel() urmat de stop() in acelasi pas cat un film al paginii tine playerul
# receptorului nu mai opreste filmul ("leaga" amanat pana la sfarsitul pasului, anulat de stop()); aplicatiile Lightning fara
# WebGL (desen pe procesor) au optiunile readPixels* false (altfel gl.readPixels cu gl null, rotita); plasa rotitei wedo
# numai pe hbbtv.amtecco.com. Nota MIT neschimbata, mutata cu randurile adaugate (4391-4409).
# r33 (0.8.0, WKT1): pe ARM fara NEON (ZGEMMA H8.2H Plus, vfpv3d16) navigatorul porneste direct pe interpretorul
# JavaScript (getauxval AT_HWCAP; bitii lipsa = JIT ca inainte): pe .129 DFG oprea procesul web (abort) la ZDF HbbTV, iar treapta de baza lasa
# aplicatia ZDF goala la 66%; pe interpretor ZDF si ARD merg. Nota de licenta neschimbata (randurile 2-3).
# r34 (0.8.0, HBL2): copia de rezerva hds-hbbtv.js adusa la zi cu reparatiile facute de mana la Lanus (AS267, Octagon
# SF8008): privateData, keyset si currentChannel si ca proprietati proprii (lansatorul Persidera, CANALE 237, cere
# hasOwnProperty); tipul filmului <video> si din parametrii adresei (TRIS: stream-proxy.php?file=...index.m3u8 -> HLS pe
# playerul receptorului); html si body transparente pe hbbtv.dorvan.it (ecranul alb al reclamei peste canal). Fundalul negru
# al <video> (Sicilia 242 ALTRE TV) era deja reparat general (HBL1). Nota MIT neschimbata, mutata (4413-4431).
# r35 (0.8.0, HBL3): peticul AS271 (Lanus, BABEL TV 244 si OnAir): src al copilului <source> tinut in data-hds-src,
# prin atribut si proprietate, ca WebKit sa nu ia decodorul. La load(), sursa scoasa numai daca venea din <source>;
# src direct + load (TRIS) ramane ca inainte. HBL1 si HBL2 pastrate. Nota MIT neschimbata, mutata (4439-4457).
# r36: masurarea tastelor asteapta primul cadru pana la termenul de trei secunde.
# r37: network/media diagnostics and console capture resume after their budget window.
# r38: optional persistent cache with a disk-space guard, off by default in the interface.
# r39: assistance messages on the page surface leave focus and keys with the application.
# r43: pagina de pornire MEGA merge direct la portalul aceluiasi post, cu parametrii pastrati.
# r37 (TD2B): native DASH choices and continuity; same bridge as enigma2, original MIT notice retained.
# r44.uni1: reuneste TD2 cu cache, redare si ASR1.
# Prima pagina HbbTV poate fi gata dupa show() si un cadru, inaintea resurselor lente.
# r50: bounded hidden application retention after media and decoder release.
# r51 (NAV0512A, 05.12.2026): PR compactat. Cu sufixele lipite lot dupa lot (baza r50.uni1... plus 24 de PR:append)
# versiunea ajunsese la 207 de semne si numele IPK la 252 (hds-navigator-dbg pe cortexa15hf-neon-vfpv4): peste ce primesc
# receptorul (HdsActualizari._FISIER_IPK: nume de fisier de cel mult 205 semne) si poarta aduna (feed_actualizare._VERSIUNE:
# versiune de cel mult 128). Un singur rand respins face receptorul sa refuze TOT planul de actualizare (PBA0412A, la A5).
# r51 iese la opkg mai nou decat 0.7.0-r50 (re-etichetarea A5 pe feed), decat orice 0.7.0-r50.* si decat 0.7.0-r49.*
# publicat (51 > 50 > 49 ca numere). DE AICI INAINTE un lot nou urca numarul (r52, r53, ...) si isi scrie fisa in
# comentariu, nu mai lipeste sufixe cu PR:append; poarta seriei r10 (poarta_a5.py) si test_nav0512a_lungime_080 opresc
# orice versiune peste 128 sau nume de fisier peste 205.
# Istoria PR-ului pana la r51 sta in randurile "# PR-ISTORIE:" (baza, apoi fiecare fost PR:append langa nota lui, in
# ordine); lipite dau versiunea veche intreaga, 0.7.0-r50.uni1.tdn0112l1.tdn0112m.tdn0112k.td8b1.codec1.drm1.health1.tdr2.tdr3.cod4b1.tdr7.spatial1.bara1.cadre1.acces1.tdr6.asi1.dsh1.fix3.yts0312a1.tdn8lcn1.tdn9nav1.tdn0212d1.lan0212b1.nov1.hbb0312a1.ytv1.
# Nu mai intra in versiune; probele le citesc ca istorie.
# r52 (WEB0512A, 05.12.2026; TODO 05.12 12:42, AS470/AS463): (1) erorile JavaScript ale paginii ("hds-navigator: pagina:")
# si in modul aplicatie, nu numai in HbbTV (Netflix si YouTube TV din meniu n-aveau jurnal JS), cu plafonul de mesaje pe
# secunda pus si in pagina; (2) optiunea --fara-abateri-site (webkit_settings_set_enable_site_specific_quirks oprit): cardul
# cu --agent isi pastreaza agentul si pe site-urile unde WebKit il schimba (www.netflix.com -> Firefox armv7l); fara optiune,
# ca pana acum; (3) scriptul cardului Netflix pe wpe, netflix-fara-vp9.js, in /usr/share/hds-navigator/aplicatii.
# r53 (AS540/AS541, 06.12.2026, asistentele 069577 si 482374, SF8008 0.8.0): postrm-ul facea "install -d /etc/enigma2", dar pe
# receptor nu exista comanda install (busybox fara appletul install, coreutils nu e in imagine); cu "set -e" pus de OE scriptul
# se oprea cu 127 inainte de touch, deci semnul hds-navigator-scos nu se scria, opkg dadea cod 255, iar NAV10
# (navigatorAutomat) punea navigatorul la loc la urmatoarea pornire a interfetei sau la primul zap. Acum "mkdir -p" (busybox).
# r54 (HBB0612A, 06.12.2026, AS555, missile, SF8008 0.8.0): copia de rezerva hds-hbbtv.js adusa la zi: currentTime pus de
# pagina inainte de pornirea filmului (loadedmetadata vine inaintea lui play/autoplay) se tinea pierdut; acum pleaca imediat
# dupa "av porneste" ("av cauta"), iar enigma2 il tine minte pana il primeste playerul. Nota MIT a lui polywasm la 5322-5340.
# PR-ISTORIE: r50.uni1.tdn0112l1.tdn0112m.tdn0112k
# r55 (YSN0812A, AS735 si AS521, Novaler 4K PRO / 4K pe 0.8.0; r54 e luat de HBB0612A): YouTube pentru televizor din meniul
# Aplicatii avea imagine fara sunet: pagina cerea opus, decodat in procesor si dat placii ca PCM, iar serverul media al
# placilor Novaler (/dev/exe, ca pe ZGEMMA H8) n-are drum pentru PCM. hds-video-fallback.js refuza acum pe paginile YouTube
# opus, vorbis, audio/webm si AAC HE (isTypeSupported, canPlayType, decodingInfo), fara lista lansatorului, deci pagina cere
# AAC LC, decodat de placa. In feedul 0.8.0 aceeasi schimbare a iesit ca 0.7.0-r53+ysn1 (pachetul r53 cu JS-ul nou).
# r57 (UNI1012A, Actualizarea 8): r54 al HBB0612A unit peste r55 (YSN0812A) si r56 (STR1012A); copia de rezerva hds-hbbtv.js
# = cea din enigma2 a Actualizarii 8 (HBB0612A + RAI1012A si celelalte), nota MIT a lui polywasm mutata la 5324-5342.
# r58: FF/REW ajung in paginile TV ca evenimente media CEA-2014, cu fazele apasare/eliberare.
# r62 (NEU1212A): unite r58.exb1, r57.btr1 (btr1212l), r58 (btr1212n), r58 (bts1212i) si r57.btsk1 (bts1212k).
PR = "r62"

SRC_URI = "file://hds-navigator.c file://hds-public-html.h file://hds-hbbtv.js file://hds-video-fallback.js \
           file://netflix-fara-vp9.js file://servicii-taste.js"
S = "${UNPACKDIR}"

# freetype: textele de ajutor desenate de lansator peste pagina (libfreetype6 e deja in imagine, a enigma2)
# libsoup: antetele raspunsurilor schemei dvb:// (biblioteca e deja in imagine, a WebKit-ului)
DEPENDS = "wpewebkit glib-2.0 freetype libsoup"

inherit pkgconfig useradd

# Utilizatorul fara root al aplicatiilor HbbTV (etapa H2): lansatorul deschide /dev/fb0 ca root, apoi coboara pe el
# (--utilizator hdsnav, cerut de enigma2 numai in modul HbbTV). Grupul video pentru placa video (/dev/mali), daca
# dispozitivul il cere; altfel desenul trece singur pe procesor (rezerva lansatorului). Dosarul lui, cu datele
# aplicatiilor HbbTV, il face enigma2 la prima pornire (Components/HdsHbbtvPornire.py).
USERADD_PACKAGES = "${PN}"
GROUPADD_PARAM:${PN} = "--system hdsnav"
USERADD_PARAM:${PN} = "--system --home-dir /var/lib/hds-navigator --no-create-home --shell /bin/false --gid hdsnav --groups video hdsnav"

do_configure[noexec] = "1"

do_compile() {
    if grep -q "$(printf '\r')" ${S}/hds-navigator.c ${S}/hds-hbbtv.js ${S}/netflix-fara-vp9.js; then
        bbfatal "hds-navigator: sursa are sfarsit de rand CRLF"
    fi
    ${CC} ${CFLAGS} ${LDFLAGS} -std=gnu11 -Wall -Wextra -Werror=implicit-function-declaration \
        -DHDS_NAV_VERSIUNE='"${PV}"' \
        -o ${B}/hds-navigator ${S}/hds-navigator.c $(pkg-config --cflags --libs wpe-webkit-2.0 wpe-platform-2.0 freetype2 libsoup-3.0)
}

# hds-hbbtv.js (etapa H3): obiectele OIPF/HbbTV puse de lansator in paginile aplicatiilor HbbTV (--hbbtv). enigma2 da
# lansatorului copia din pachetul lui (--hbbtv-js, se poate actualiza prin feed); aceasta e rezerva, folosita numai cand
# aceea lipseste, tinuta la fel cu cea din enigma2 de la constructia imaginii.
do_install() {
    install -d ${D}${bindir} ${D}${datadir}/hds-navigator
    install -m 0755 ${B}/hds-navigator ${D}${bindir}/hds-navigator
    install -m 0644 ${S}/hds-hbbtv.js ${D}${datadir}/hds-navigator/hds-hbbtv.js
    install -m 0644 ${S}/hds-video-fallback.js ${D}${datadir}/hds-navigator/hds-video-fallback.js
    # scripturile cardurilor din meniul Aplicatii (HdsAplicatii.DOSAR_SCRIPTURI)
    install -d ${D}${datadir}/hds-navigator/aplicatii
    install -m 0644 ${S}/netflix-fara-vp9.js ${D}${datadir}/hds-navigator/aplicatii/netflix-fara-vp9.js
    install -m 0644 ${S}/servicii-taste.js ${D}${datadir}/hds-navigator/aplicatii/servicii-taste.js
    cat ${S}/servicii-taste.js >> ${D}${datadir}/hds-navigator/aplicatii/netflix-fara-vp9.js
}

FILES:${PN} = "${bindir}/hds-navigator ${datadir}/hds-navigator"
# DejaVu Sans si Serif (meta-oe, ttf-dejavu): fonturile cerute de paginile obisnuite (sans-serif, serif) cu litere
# romanesti, grecesti si chirilice; pe receptor sunt numai fonturile enigma2. 4,5 MB instalate (masurat, 0.2.6).
RDEPENDS:${PN} = "wpewebkit ttf-dejavu-sans ttf-dejavu-serif"
RDEPENDS:${PN} += "gstreamer1.0-libav hds-software-video"

# Alegerea explicita de a scoate aplicatia ramane dupa repornire (NAV10). Pe receptor numai comenzi busybox: fara install
# (r53, AS540: "install: command not found" oprea scriptul inainte de semn).
pkg_postrm:${PN}() {
    if [ -z "$D" ] && [ "$1" = "remove" ]; then
        mkdir -p /etc/enigma2
        touch /etc/enigma2/hds-navigator-scos
    fi
}
pkg_postinst:${PN}:append() {
    if [ -z "$D" ]; then
        rm -f /etc/enigma2/hds-navigator-scos
    fi
}

# PR-ISTORIE: .td8b1
# PR-ISTORIE: .codec1

# PR-ISTORIE: .drm1
# PR-ISTORIE: .health1

# PR-ISTORIE: .tdr2

# PR-ISTORIE: .tdr3
# COD4B: software video stays in the page through the guarded local relay.
# PR-ISTORIE: .cod4b1

# TDR7: diagnosticulDRM si timpiiDASH, peste toate repararile unite.
# PR-ISTORIE: .tdr7
# PR-ISTORIE: .spatial1
# PR-ISTORIE: .bara1
# PR-ISTORIE: .cadre1
# PR-ISTORIE: .acces1

# TDR6: diagnosticul resurselor si textul nativ, peste toate completarile unite.
# PR-ISTORIE: .tdr6

# Reluarea HbbTV dupa eroarea de decodare, fara schimbarea setarilor.
# PR-ISTORIE: .asi1

# DASH first; the verified HLS source remains a fallback.
# PR-ISTORIE: .dsh1

# FIX3: pozitia si evenimentele paginii la reluarea dupa o eroare MSE.
# PR-ISTORIE: .fix3

# Pagina TV pe MIPS: desen redus si miscari reduse numai pe procesor.
# PR-ISTORIE: .yts0312a1

# LCN-ul real separa Social TV de corectia Caliente; nota MIT este neschimbata, mutata cu5randuri.
# PR-ISTORIE: .tdn8lcn1
# TDN9: rezerva sagetilor in hub-ul Nove/Giallo, fara a schimba navigarea care functioneaza.
# PR-ISTORIE: .tdn9nav1
# TDN0212D: puntea dash.js reia o singura data filmul cazut inainte de prima imagine; nota MIT neschimbata, mutata cu 32 de randuri.
# PR-ISTORIE: .tdn0212d1
# LAN0212B: reluarea MSE cand eroarea cod 3 vine inaintea raspunsului la manifestul HLS (RTL 102.5 JUMP / Caliente); nota MIT neschimbata, mutata cu 37 de randuri.
# PR-ISTORIE: .lan0212b1
# nov1 (NOV0212A): FBIOPAN_DISPLAY dupa desen pe driverul hifb fara /proc/msp/hifb0 (Novaler Multibox: televizorul
# ramanea pe ecranul de incarcare 50 %); pe celelalte drivere nimic schimbat; --pan-dupa-desen auto|da|nu.
# REV-UNI-R7 (03.12.2026): sufixul sta la coada, ca toate celelalte; pus in PR = "..." iesea ...tdn0112k.nov1.td8b1..., pe care
# opkg il compara MAI MIC decat ...tdn0112k.td8b1... din runda 6 ("nov" < "td"; test_rev_uni_r7_navigator_pr_080).
# PR-ISTORIE: .nov1

# Intrare neblocanta, repetari HbbTV confirmate de pagina si navigare Rai directa.
# PR-ISTORIE: .hbb0312a1
# YTV0412A (AS435, Vu+ Solo4K): hds-video-fallback.js refuza pe paginile YouTube codecurile din window.hdsCodecuriFaraPlaca
# (pus de lansator.py prin --script, dupa sablonul dvbvideosink: VP9 pe placile fara VP9, AV1 pe toate), ca filmul sa
# ceara H.264 (sau VP9 unde placa il are). Fara lista, nimic schimbat. Sufixul la coada (REV-UNI-R7).
# PR-ISTORIE: .ytv1
