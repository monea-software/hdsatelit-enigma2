# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Aplicatia HbbTV a canalului redat, pornita la tasta ROSIE, cu obiectele OIPF/HbbTV
din pagina.

ROSU in bara (Screens/InfoBar.py, actiunea „hbbtvRosu” din HdsInfobarActions, data/keymap.xml) cheama apasaRosu(bara):
  - canalul nu are in AIT o aplicatie de pornit: intoarce 0, tasta merge mai departe ca inainte (nimic nou);
  - imediat dupa un zap, PMT-ul are PID-ul AIT dar tabelul nu e citit inca (ait_in_asteptare): ROSU e tinut minte si
    hotararea de mai sus se ia cand vine AIT-ul (_asteaptaAit, cel mult ROSU_ASTEAPTA_AIT_MS); inainte tasta se pierdea
    cu "Tasta nefolosita", iar omul trebuia sa apese din nou;
  - timeshift pornit: un mesaj, aplicatia nu porneste (in timeshift HbbTV se opreste, hotararea C3 a planului);
  - aplicatia are numai carusel DSM-CC (fara adresa HTTP): caruselul se citeste din semnal, apoi navigatorul porneste la
    adresa locala a aplicatiei (vezi CARUSELUL mai jos);
  - altfel navigatorul web porneste in modul HbbTV (Plugins/Extensions/HdsNavigator/lansator.py, MOD_HBBTV) cu adresa
    intreaga a aplicatiei (HdsHbbtv.url_complet). O aplicatie AUTOSTART primeste un ROSU (VK_RED), ca sa treaca din
    semnul ei in meniu (cu stratul H3: numai daca masca ei de taste are ROSU), o singura data, abia cand e gata: la
    ROSU_DUPA_ARATA_MS dupa Application.show() sau, daca nu se arata singura, la ROSU_FARA_ARATA_MS dupa prima pagina
    (0.2.8: trimis la 1 s dupa prima pagina se pierdea la aplicatiile lente, de pilda ProSieben si SAT.1, care cereau
    a doua apasare); cu aplicatia pe ecran, urmarit (ROSU-UL URMARIT mai jos) si trimis inca o data daca s-a pierdut;
  - inregistrare (OPRESTE_LA_INREGISTRARE): un mesaj, nu porneste; memoria (cu swap) sub MEMORIE_ROSU_KB: porneste oricum,
    cu anuntul pentru stick (NAV10).
Memoria: cat ruleaza, o verificare la VERIFICARE_MS: sub MEMORIE_OPRIRE_KB (cu swap) aplicatia se inchide cu un mesaj scurt.
Cache-ul aplicatiilor (DOSAR_CACHE, in memorie) peste CACHE_MAXIM_KB se goleste la pornirea urmatoarei (curata_cache).

CE S-A REPARAT DUPA PARCURGEREA TUTUROR SATELITILOR:
  - VK_RED trimis de receptor care inchide aplicatia: daca ea cere inchiderea (destroyApplication, window.close) la cel
    mult INCHISA_DUPA_ROSU_S dupa el, se incarca din nou o data, fara el (_reiaFaraRosu; REIA_FARA_ROSU);
  - mesajul la inchidere spune ce s-a intamplat: "nu a pornit" numai fara prima pagina, "s-a inchis" dupa ea (cu
    motivul), "s-a inchis singura, inainte sa se arate" la destroyApplication fara nicio aratare; "nu s-a aratat pe
    ecran" (TERMEN_ARATA_MS) nu mai cere al doilea ROSU: aplicatiile fara show() sunt de obicei numai de fundal.

ROSU-UL URMARIT (VK_RED trimis de receptor cu stratul, aplicatia pe ecran si ecranul citibil, Mediu.semn_ecran):
  - unele aplicatii cheama show() inainte sa fie gata de ROSU: SUPER RTL isi arata semnul de ROSU (coltul din dreapta
    jos) la 2-4 s dupa show() si pana atunci ignora tasta, deci omul vedea semnul si trebuia sa apese ROSU a doua oara.
    Altele (sixx si celelalte de pe redbutton.de) nu deseneaza nimic pana la ROSU, dar sunt gata de la show(), iar ARD
    isi are semnul pe ecran chiar la show(). De aceea VK_RED pleaca tot la ROSU_DUPA_ARATA_MS, apoi se urmareste ce
    face ecranul, la ROSU_PAS_MS, dupa cum era in clipa trimiterii (urmare_rosu):
      cu ceva pe ecran: o reactie e ecranul schimbat; nimic schimbat in ROSU_REACTIE_MS -> inca un VK_RED;
      ecranul gol: o reactie e un continut mare (ROSU_SEMN_MARE din ecran: un meniu, un portal); un continut mic
                   (semnul aplicatiei, macar ROSU_DESEN_MINIM puncte) vazut de doua ori la rand -> inca un VK_RED, acum
                   ca aplicatia s-a aratat gata; nimic in ROSU_SEMN_MAXIM_MS -> inca un VK_RED (aplicatia s-a aratat
                   inainte sa-si puna ascultatorii de taste si a pierdut primul VK_RED: masurat pe receptor, o
                   aplicatie a raspuns abia la a doua apasare, la 6 s si la 9 s dupa prima); cat tot nu e nimic
                   desenat, tasta pleaca din nou la fiecare ROSU_SEMN_MAXIM_MS, de cel mult ROSU_GOL_REPETARI ori
                   (masurat pe receptor: o aplicatie raspunde la a doua tasta abia la 4-9 s dupa show(), pana
                   atunci tasta se pierde); o masca noua pe ecranul gol nu e reactie (o aplicatie isi pune
                   tastele la ~2 s dupa VK_RED si nu deseneaza nimic), e numai tinuta minte: masca noua urmata de
                   un semn mic e reactia (bara aplicatiei), fara alta tasta;
    oricand, reactii sunt si o pagina noua (lansatorul spune INCARCARE: laIncarcare), alta masca de taste cu ceva pe
    ecran (ARD trece din 13 in 63 la ROSU), arata, ascunde, distruge, aplicatie, canal, urmator, anterior. Legarea
    video/broadcast, fereastra si o masca pusa din nou cu aceeasi valoare vin si singure, cat aplicatia se pregateste,
    deci nu sunt reactii. Cu ceva pe ecran al doilea VK_RED pleaca o singura data; orice tasta trimisa aplicatiei de
    om opreste urmarirea;
  - tasta de pornire: aplicatiile care se deschid cu ALBASTRU (HdsHbbtvAplicatii.tasta_pornire, lista "albastru")
    primesc VK_BLUE in locul lui VK_RED, cu aceleasi reguli (masca, urmarirea, trimiterile din nou);
  - ecranul: pagina afisata a /dev/fb0 (cat aplicatia e pe ecran numai navigatorul deseneaza acolo, enigma2 are
    lacatul), un rand din SEMN_PAS si un punct din SEMN_PAS pe rand (alfa > 0) si crc32 al randurilor citite
    (semn_ecran, ca stratul web Plugins/Extensions/HdsWebControl/osd_strat.py; ~14 ms pe Amiko Viper 4K V20);
  - fara ecran citibil (emulatorul, Mediile de proba fara semn_ecran) totul e ca inainte: un singur VK_RED, neurmarit;
  - receptorul LENT (JavaScript pe interpretor: ARM fara NEON, ZGEMMA H8.2H Plus, sau interpretorul de rezerva dupa caderi
    ale JIT-ului, procesor_lent): ZDF primeste primul VK_RED, dar isi deseneaza bara abia la 8-15 s dupa el, iar ROSU e
    comutator la ZDF. VK_RED trimis din nou la 8 s (sau la primul semn mic, care pe H8 e bara pe jumatate desenata)
    inchidea bara: cu doua VK_RED ecranul ramanea gol (ZDF 3 din 6, 27.11.2026). Pe receptorul lent: semnul mic nu mai
    aduce alt VK_RED si receptorul NU mai trimite tasta a doua oara: urmarirea se lasa dupa ROSU_SEMN_MAXIM_LENT_MS (ecranul
    gol) sau ROSU_REACTIE_LENT_MS (cu ceva pe ecran); pe .129 bara a venit si la 9-16 s dupa VK_RED (27.11.2026).

COMPATIBILITATEA SI MOTIVUL (Components/HdsHbbtvAplicatii.py):
  - partea HbbTV a User-Agent-ului si localSystem vin din Mediu.agent_pentru(adresa) (compatibilitate cu aplicatiile
    din lista);
  - cand aplicatia nu a pornit (fara prima pagina), s-a inchis singura inainte sa se arate sau nu s-a aratat in
    TERMEN_ARATA_MS, mesajul spune motivul adevarat cand se afla (HdsHbbtvAplicatii.motiv): cercetarea adresei pe un
    fir separat (Mediu.cercetare), asteptata cel mult MOTIV_ASTEPTARE_S, plus listele din fisierul de date si canalul
    criptat; altfel mesajul de pana acum. Motivul ramane si pentru web (ultima(), /api/browser) si in jurnalul
    erorilor navigatorului. Un Mediu fara cercetare (probele vechi) da mesajul de pana acum, pe loc.

STRATUL H3 (hds-hbbtv.js, pus de lansator in pagina; "HDS-NAV HBBTV strat 1"): obiectele OIPF vorbesc cu acest
controlor prin randurile "HBBTV <comanda> ..." (Controlor.laHbbtv), iar controlorul le raspunde cu partile starii
(app, canal, config, lista, programe, taste: Navigator.hbbtvParte) si cu evenimente (Navigator.hbbtvEv):
  - Application.show()/hide(): aplicatia porneste ASCUNSA (ETSI TS 102 796 cap. 6.2.2.4) si ia ecranul abia la
    show(); fara show() in TERMEN_ARATA_MS dupa prima pagina un mesaj scurt, iar aplicatia ramane pornita, ascunsa
    (urmatorul ROSU ajunge la ea; pana se arata o data primeste numai culorile). hide(): lansatorul goleste ce a
    desenat, enigma2 ia fb0 inapoi (bara si meniurile merg), aplicatia ramane pornita;
  - Keyset.setValue: masca de taste; enigma2 trimite paginii NUMAI tastele din masca (Tabelul 12 al standardului,
    bitii din OIPF DAE 7.2.5; fara setValue: toate cele sustinute, ca in DAE), vezi fel_tasta;
  - video/broadcast: canalul de acum (ccid cu spatiul de nume, ca referinta sa se poata reface), EIT acum/urmeaza,
    setChannel / nextChannel / prevChannel prin zap in enigma2, stop / release (canalul oprit si pornit din nou),
    setFullScreen si pozitia/marimea ferestrei (numai tinute minte aici; imaginea o muta partea de fereastra video);
  - createApplication: dvb://current.ait/<org>.<app> (o aplicatie din AIT-ul canalului) sau http(s) (aplicatie
    independenta de canal: canalul se opreste, cap. 6.2.2.6); destroyApplication si window.close() = EXIT;
  - setChannel(null): aplicatia devine independenta de canal (canalul se opreste).
Fara strat (fisierul scriptului lipseste) totul merge ca in H2: aplicatia se arata la prima pagina, toate tastele
aplicatiei merg la ea.

CAT RULEAZA APLICATIA:
  - navigatorul ruleaza ca utilizatorul fara root UTILIZATOR (facut de reteta hds-navigator), daca exista: lansatorul
    deschide /dev/fb0 ca root, apoi coboara pe el (--utilizator); dosarele lui le face si i le da Mediu.dosare;
  - canalul ramane pornit; navigatorul deseneaza pe /dev/fb0 cu fundal transparent (zonele fara continut lasa canalul
    sa se vada), cu lacatul fbClass ca navigatorul obisnuit; telecomanda ramane a enigma2 (fara eRCInput.lock si fara
    EVIOCGRAB): o legatura pe toate tastele (eActionMap, prioritatea cea mai mare) le imparte dupa fel_tasta:
      aplicatie  tastele din masca (fara strat: sagetile, OK, culorile, cifrele, BACK): trimise navigatorului;
      receptor   volumul, MUTE, P+/P-, POWER: merg mai departe la enigma2 (P+/P- schimba canalul, iar schimbarea
                 facuta de om inchide aplicatia; bara de volum nu se vede cat aplicatia e pe ecran);
      inchide    EXIT: aplicatia se inchide, canalul ramane, telecomanda e libera pe loc (nu a fost apucata);
      nimic      restul (MENU, INFO, EPG ... din afara mastii): nicio urmare cat aplicatia e pe ecran (enigma2 nu poate
                 desena peste ea).
    Cat se incarca (pana la prima pagina si pana la show()) EXIT e al aplicatiei (renunta), iar culorile nu mai ajung
    la enigma2 (tasta_la_incarcare: ALBASTRU deschidea lista extensiilor si fereastra inchidea aplicatia): cele din
    masca merg la aplicatie dupa prima pagina, tasta de pornire si restul se tin; celelalte taste merg la enigma2 ca
    inainte. Cat aplicatia e ascunsa (hide()), tastele din masca ajung la ea numai cand pe ecran e bara
    (televizorul), nu un meniu; EXIT o inchide si merge si la enigma2.
  - se inchide singura la: schimbarea canalului facuta de om (evStart / evEnd), standby, timeshift pornit, memorie
    putina, caderea navigatorului, o schimbare de canal ceruta de aplicatie spre un canal in care aplicatia nu e
    semnalata (AUTOSTART/PRESENT cu acelasi org/app, cap. 6.2.2.2). Dupa inchidere o fereastra transparenta pe tot
    ecranul se arata si se ascunde, ca enigma2 sa-si redeseneze ecranul peste ce a lasat pagina; un canal oprit de
    aplicatie porneste din nou.

TRADUCEREA ("Tradu HbbTV", Components/HdsTraducereTexte.py): la fiecare pornire o cheie noua (secrets); cand setarea
e pornita, partea "config" trimisa pe stdin (_trimite, dupa "HBBTV strat 1") are si "traducere": {port, cheie} (port 0
cand interfata web nu asculta), pentru scriptul din pagina (hds-hbbtv.js). Cu hds-navigator 0.7.0 scriptul cere
traducerile prin puntea lansatorului: randul "HBBTV tradu <id> <base64>" (lansatorul a verificat id-ul, semnele si
debitul), raspunsul pleaca inapoi ca eveniment {"ev": "traducere", "id", "result", "t" | "oprit"} (raspuns_traducere,
acelasi ca la interfata web), deci merge si in paginile https. Cu un lansator mai vechi scriptul cere traducerile la
HdsWebControl/traducere_hbbtv_web.py; acolo cheia se verifica (cheieTraducere). Linia de comanda (starea de pornire)
nu are niciodata cheia. O setare a traducerii schimbata trimite din nou "config" (pornita: textele se traduc; oprita:
originalele se pun la loc).

FEREASTRA VIDEO: video/broadcast legat trimite pozitia si marimea lui ("fereastra x y l i", puncte CSS ale
paginii de 1280x720) si setFullScreen ("ecran-intreg"). Cat aplicatia e pe ecran, imaginea canalului se muta in acel
dreptunghi prin /proc/stb/vmpeg/0/dst_left|top|width|height (hex, 720x576, ca lib/gui/evideo.cpp) + dst_apply
(fereastra_vmpeg, scrie_fereastra_video; masurat pe receptor: driverul o tine si dupa zap). Ecranul intreg se scrie ca
dreptunghiul plin ECRAN_INTREG = 0/0/720/576 (YTV0412A, din AS435), nu 0/0/0/0: pe HiSilicon latimea sau inaltimea 0
inseamna ecran intreg (masurat pe receptorul de proba), dar pe Broadcom 4K (Vu+ Solo4K, filmul paginii pe dvbvideosink) 0/0/0/0 lasa
filmul la marimea lui (720p mic, sus-stanga); 0/0/720/576 e tot ecranul pe toate familiile (sistemul de coordonate al
driverelor, acelasi pe care il scrie evideo.cpp pentru o fereastra Pig cat tot ecranul). Imaginea revine OBLIGATORIU pe
tot ecranul la: ascunderea aplicatiei, release(), setChannel(null),
un obiect ascuns sau prea mic, orice inchidere (EXIT, zap, cadere, standby, memorie, laOprit) si la pornirea enigma2,
daca a ramas mica dupa o cadere a interfetei (porneste -> video_intreg_la_pornire).

SETAREA PRINCIPALA HbbTV (config.plugins.hdsnavigator.hbbtv, 0.2.8, PORNITA din fabrica din 0.7.3; omul o poate opri
de tot, daca i se pare ca ingreuneaza receptorul): oprita, ROSU si Portal nu pornesc nimic
(rosu() intoarce 0), pornirea automata nu se face, o aplicatie deschisa se inchide pe loc (laSetareaHbbtv), semnul rosu
nu se arata (HdsHbbtv.arata_semn) si nucleul nu mai cere filtrul AIT (lib/service/servicedvb.cpp, la urmatorul zap).

PORNIREA AUTOMATA (setarea config.plugins.hdsnavigator.hbbtv_autostart, „Pornirea automată a aplicațiilor
HbbTV”, oprita din fabrica; ascultarea canalului o pune porneste(session), din mytest.py):
  - cu setarea pornita, la AIT-ul canalului redat aplicatia AUTOSTART (cu adresa HTTP) porneste singura, ASCUNSA
    (ETSI TS 102 796 cap. 6.2.2.4): fara fereastra „se porneste”, fara taste (telecomanda ramane toata a enigma2),
    pagina facuta nevazuta pentru WebKit ("vizibil 0": nu deseneaza), show() tinut minte. ROSU o arata pe loc (si ii
    trimite VK_RED, daca masca ei are ROSU); de acolo e ca o aplicatie pornita de om;
  - zap facut de om: aplicatia legata de canal ramane pornita (ascunsa) pana vine AIT-ul canalului nou si ramane numai
    daca e semnalata acolo (acelasi org_id si app_id, AUTOSTART sau PRESENT); altfel se inchide, iar aplicatia
    AUTOSTART a canalului nou porneste ascunsa; pe un canal fara HbbTV nu ramane nimic;
  - paza: nu porneste si se opreste (fara mesaj cat e nevazuta) in standby, in timeshift, cat ruleaza o inregistrare
    (OPRESTE_LA_INREGISTRARE) sau cu MemAvailable sub MEMORIE_AUTOSTART_KB (pornirea) / MEMORIE_FUNDAL_KB (cat e
    nevazuta); dupa o cadere sau o oprire de paza nu se mai incearca pe acelasi canal pana la urmatorul zap;
  - ROSU apasat de om cand paza opreste pornirea: un mesaj limpede (inregistrarea, memoria, timeshift-ul);
  - navigatorul obisnuit, interfata camului si „Șterge datele HbbTV” iau locul unei aplicatii nevazute (cedeaza: oprire
    pe loc), nu se refuza;
  - cu setarea oprita totul e ca in H3 (pornire numai la ROSU, inchidere la zap).

CARUSELUL (aplicatiile care vin numai prin caruselul DSM-CC al canalului, Components/HdsCaruselServer.py): la ROSU,
dupa aceeasi paza (inregistrarea, memoria), Mediu.carusel da sesiunea caruselului (cititorul pe demux-ul televizorului,
numai filtre de sectiuni, si serverul HTTP local, numai pe 127.0.0.1). Cat se incarca, fereastra mica spune ca
aplicatia se incarca din satelit, cu partile venite; EXIT renunta, un zap o opreste. La CARUSEL_PAS_MS,
_verificaCarusel se uita la stare: fisierul de pornire (calea initiala din AIT) pe disc si caruselul intreg (sau
TERMEN_CARUSEL_S trecut) -> navigatorul porneste la adresa locala, iar pagina primeste in config "carusel"
(hds-hbbtv.js rescrie spre server adresele dvb:// ale caruselului); altfel un mesaj: pista fara date (criptata sau fara
semnal), semnal slab, carusel prea mare, fara fisierul de pornire, caruselul pe alt serviciu (CARUSEL). Cat ruleaza
aplicatia, cititorul tine caruselul la zi; la orice inchidere (laOprit), la zap si la renuntare, cititorul si serverul se
opresc si dosarul se sterge (si la pornirea enigma2, porneste). O aplicatie din carusel nu ramane dupa un zap (nici dupa
unul cerut de ea), pornirea automata nu o porneste, iar o pornire cazuta nu se cerceteaza pe internet.

Partea de sus (hotarare_rosu, ait_in_asteptare, fel_tasta, taste_din_masca, canal_hbbtv, programe_hbbtv, config_hbbtv,
adresa_dvb, fereastra_valida, fereastra_vmpeg, text_mesaj, text_carusel, semn_ecran, urmare_rosu) nu importa enigma2, iar Controlor
primeste totul printr-un Mediu, deci se probeaza pe PC (test_hbbtv_h2.py, test_hbbtv_h3.py, test_hbbtv_h4_h6.py,
test_hbbtv_rosu_auto.py)."""

from __future__ import absolute_import

import json
import os
from Components.HdsResursePC import pePC
import re
import secrets
import shutil
import sys
import time
import zlib
from threading import Lock

PORNESTE, NIMIC, TIMESHIFT, CARUSEL, FARA_ADRESA = "porneste", "nimic", "timeshift", "carusel", "fara_adresa"
APLICATIE, RECEPTOR, INCHIDE = "aplicatie", "receptor", "inchide"

# codurile tastelor (linux/input-event-codes.h), asa cum le da enigma2 legaturilor eActionMap
KEY_1, KEY_0, KEY_ENTER = 2, 11, 28
KEY_UP, KEY_PAGEUP, KEY_LEFT, KEY_RIGHT, KEY_DOWN, KEY_PAGEDOWN = 103, 104, 105, 106, 108, 109
KEY_MUTE, KEY_VOLUMEDOWN, KEY_VOLUMEUP, KEY_POWER = 113, 114, 115, 116
KEY_PAUSE, KEY_STOP, KEY_PLAYPAUSE, KEY_REWIND, KEY_PLAY, KEY_FASTFORWARD = 119, 128, 164, 168, 207, 208
KEY_BACK, KEY_EXIT, KEY_OK, KEY_SELECT, KEY_INFO = 158, 174, 352, 353, 358
KEY_RED, KEY_GREEN, KEY_YELLOW, KEY_BLUE = 398, 399, 400, 401
KEY_CHANNELUP, KEY_CHANNELDOWN, KEY_NEXT, KEY_PREVIOUS = 402, 403, 407, 412

TASTE_APLICATIE = frozenset([KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_OK, KEY_ENTER, KEY_SELECT, KEY_RED, KEY_GREEN,
	KEY_YELLOW, KEY_BLUE, KEY_BACK] + list(range(KEY_1, KEY_0 + 1)))
TASTE_RECEPTOR = frozenset([KEY_MUTE, KEY_VOLUMEDOWN, KEY_VOLUMEUP, KEY_POWER, KEY_CHANNELUP, KEY_CHANNELDOWN])
TASTE_CULORI = frozenset([KEY_RED, KEY_GREEN, KEY_YELLOW, KEY_BLUE])

# Keyset (OIPF DAE 7.2.5.1): bitii mastii si tastele telecomenzii fiecaruia. ALPHA (0x200) nu are taste pe
# telecomanda, OTHER (0x400) nu e in HbbTV 1.5 (anexa A): masca cea mai mare e 0x1FF.
MASCA_RED, MASCA_GREEN, MASCA_YELLOW, MASCA_BLUE = 0x1, 0x2, 0x4, 0x8
MASCA_NAVIGATION, MASCA_VCR, MASCA_SCROLL, MASCA_INFO, MASCA_NUMERIC = 0x10, 0x20, 0x40, 0x80, 0x100
MASCA_MAXIM = 0x1FF
TASTE_PE_BIT = {
	MASCA_RED: (KEY_RED,),
	MASCA_GREEN: (KEY_GREEN,),
	MASCA_YELLOW: (KEY_YELLOW,),
	MASCA_BLUE: (KEY_BLUE,),
	# VK_UP, VK_DOWN, VK_LEFT, VK_RIGHT, VK_ENTER, VK_BACK
	MASCA_NAVIGATION: (KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_OK, KEY_ENTER, KEY_SELECT, KEY_BACK),
	# VK_PLAY, VK_PAUSE, VK_STOP, VK_NEXT, VK_PREV, VK_FAST_FWD, VK_REWIND, VK_PLAY_PAUSE
	MASCA_VCR: (KEY_PLAY, KEY_PAUSE, KEY_STOP, KEY_NEXT, KEY_PREVIOUS, KEY_FASTFORWARD, KEY_REWIND, KEY_PLAYPAUSE),
	MASCA_SCROLL: (KEY_PAGEUP, KEY_PAGEDOWN),
	MASCA_INFO: (KEY_INFO,),
	MASCA_NUMERIC: tuple(range(KEY_1, KEY_0 + 1)),
}

# flagurile enigma2 (apasare, ridicare, repetare) -> valoarea evdev trimisa navigatorului; lunga si ASCII nu se trimit
VALOARE_TASTA = {0: 1, 1: 0, 2: 2}
PRIORITATE_TASTE = -0x7FFFFFFF

VERIFICARE_MS = 2000
MEMORIE_OPRIRE_KB = 50 * 1024
ROSU_DUPA_MS = 1000         # fara strat (H2): VK_RED la atat dupa ce aplicatia e pe ecran
# AUTOSTART cu stratul: VK_RED abia cand aplicatia e gata, adica la ROSU_DUPA_ARATA_MS dupa Application.show() (ARD si
# ZDF cheama show() dupa ce si-au citit configurarea si si-au pus Keyset-ul; un VK_RED mai devreme se pierde, masurat
# pe receptor cu ProSieben si SAT.1), sau, daca aplicatia asteapta ROSU ca sa se arate, la ROSU_FARA_ARATA_MS dupa prima
# pagina. O singura data: ARD comuta ascuns/aratat la fiecare ROSU.
ROSU_DUPA_ARATA_MS = 500
ROSU_FARA_ARATA_MS = 6000
# ROSU apasat imediat dupa un zap, cat PMT-ul canalului are PID-ul AIT, dar tabelul AIT nu e citit inca (ait_in_asteptare):
# tasta e tinuta minte si aplicatia porneste cand vine AIT-ul, uitandu-ne la ROSU_AIT_PAS_MS, cel mult ROSU_ASTEAPTA_AIT_MS
# (masurat pe Octagon SF8008: AIT-ul ajunge la ~2 s dupa zap; ROSU apasat la 1 s dadea "Tasta nefolosita" si nimic). Daca
# AIT-ul nu vine, pe acel canal tasta nu se mai tine (merge mai departe ca inainte) pana cand AIT-ul lui e citit o data;
# cu alta fereastra deschisa intre timp peste bara (MENU, OK...) tasta tinuta minte se lasa.
ROSU_ASTEAPTA_AIT_MS = 4000
ROSU_AIT_PAS_MS = 250
# Unele aplicatii se deschid direct cu tot ecranul si iau ROSU drept "inchide" (Anixe LinearToVOD: Anixe+ s-a aratat si
# s-a inchis singura la ROSU-ul de mai sus). Daca aplicatia se inchide singura (destroyApplication, window.close) la cel
# mult INCHISA_DUPA_ROSU_S dupa VK_RED trimis de receptor, se incarca din nou, o singura data, fara el.
REIA_FARA_ROSU = True
INCHISA_DUPA_ROSU_S = 3
# ROSU-ul urmarit (vezi sus): masurat pe receptor, semnul SUPER RTL = 272 de puncte din 32400 (0,8%), semnul ARD 11%,
# Startleiste ARD, ghidul SUPER RTL si portalul sixx 72-100%
ROSU_PAS_MS = 250            # cat de des se citeste ecranul dupa VK_RED trimis de receptor
ROSU_DESEN_MINIM = 20        # puncte opace (din esantion) de la care pe ecran "e ceva"
ROSU_SEMN_MARE = 0.25        # de atat din ecran incolo e un meniu deschis (o reactie), nu semnul de ROSU
ROSU_REACTIE_MS = 2500       # ecranul avea ceva: neschimbat atat dupa VK_RED -> inca un VK_RED
ROSU_SEMN_MAXIM_MS = 8000    # ecranul era gol: cat se asteapta semnul aplicatiei, apoi inca un VK_RED
# ecranul gol si nimic desenat: de cate ori se mai trimite tasta de pornire, la fiecare ROSU_SEMN_MAXIM_MS (masurat pe
# receptor: o aplicatie raspunde la a doua tasta abia la 4-9 s dupa show(); cu trei repetari tasta pleaca pana la ~25 s)
ROSU_GOL_REPETARI = 3
# receptorul lent (procesor_lent): ZDF a desenat bara la 2-15 s dupa primul VK_RED pe ZGEMMA H8.2H Plus (27.11.2026)
ROSU_SEMN_MAXIM_LENT_MS = 25000
ROSU_REACTIE_LENT_MS = 12000
CPUINFO = "/proc/cpuinfo"
FISIER_JIT_CADERI = "/etc/enigma2/hds-navigator-jit-cazut"
SEMN_PAS = 8                 # semn_ecran: un rand din atatea si un punct din atatea pe rand
CURAT_MS = 150
TERMEN_ARATA_MS = 10000      # de la prima pagina pana la Application.show()
TERMEN_ZAP_S = 8             # dupa un zap cerut de aplicatie: pana la AIT-ul canalului nou
IGNORA_ZAP_S = 3             # evenimentele canalului dupa un stop/start/zap cerut de aplicatie nu o inchid
DISTRUGE_DUPA_APLICATIE_S = 5  # destroyApplication() al documentului vechi, imediat dupa createApplication() acceptat
LISTA_MAXIM = 500            # canalele buchetului de acum date paginii (ChannelConfig.channelList)

# pornirea automata si paza ei
AUTOMAT_DUPA_MS = 1500       # dupa AIT-ul canalului (sau o inchidere): verificarea pornirii automate
# inchiderile date de canal, dupa care o aplicatie pornita automat (nevazuta) se poate porni din nou
INCHIDERI_DE_CANAL = ("canalul schimbat", "nesemnalata in canalul nou", "fara AIT in canalul nou",
	"nesemnalata in canalul cerut de ea", "fara AIT in canalul cerut de ea")
MEMORIE_AUTOSTART_KB = 250 * 1024   # pornirea automata numai cu atata memorie libera (o aplicatie ia ~110-200 MB)
MEMORIE_FUNDAL_KB = 120 * 1024      # aplicatia nevazuta se opreste sub atat (lasa memoria, inainte de MEMORIE_OPRIRE_KB)
MEMORIE_ROSU_KB = 150 * 1024        # ROSU apasat de om: sub atat (cu swap) porneste oricum, cu anuntul pentru stick
# NAV10 (0.8.0, receptoarele slabe): ROSU si caruselul nu mai refuza din lipsa memoriei; pragul
# se socoteste cu swap-ul (Mediu.memorie_cu_swap_kb) si sub el omul afla o data ca un stick ii da memoria de schimb
# (lansator.anuntaMemoriePutina). Paza aplicatiei vazute (MEMORIE_OPRIRE_KB) numara si ea swap-ul: cu swap pe stick nu se
# mai inchide la 50 MB de memorie reala, ci numai cand se termina si swap-ul. Pornirea automata (MEMORIE_AUTOSTART_KB) si
# aplicatia nevazuta (MEMORIE_FUNDAL_KB) raman pe memoria reala: pe un receptor de 334 MB o aplicatie pornita singura la
# fiecare canal ar umple swap-ul cat omul se uita la televizor.
OPRESTE_LA_INREGISTRARE = True      # cat ruleaza o inregistrare HbbTV nu porneste si se opreste
# NAV10: motivele lansatorului cand hds-navigator lipseste (Solo SE pe NAND): mesajul lor direct, fara cercetare
MOTIVE_NAVIGATOR_LIPSA = ("lipsa", "se-instaleaza")

# caruselul DSM-CC (aplicatiile numai prin carusel)
TERMEN_CARUSEL_S = 30        # de la ROSU: cat se asteapta caruselul intreg (apoi porneste cu ce e, daca are pornirea)
CARUSEL_PAS_MS = 400         # verificarea caruselului cat se incarca
ADRESA_LOCALA = "http://127.0.0.1:"   # adresele serverului local al caruselului

# fereastra video (coordonatele aplicatiilor HbbTV si nodurile decodorului 0)
VIDEO_LATIME_CSS, VIDEO_INALTIME_CSS = 1280, 720
VIDEO_MINIM_CSS = 32         # un dreptunghi mai mic (sau ascuns, 0x0) = imaginea pe tot ecranul
VMPEG = "/proc/stb/vmpeg/0"
# La inchiderea unei aplicatii cu fereastra video: dupa ce imaginea canalului s-a pus pe tot ecranul, navigatorul isi
# goleste stratul abia dupa atatea ms. Decodorul schimba fereastra la o imagine urmatoare (la 50 de imagini pe secunda,
# 20 ms una), iar stratul golit se vede pe loc; fara asteptare imaginea mica ar putea ramane la vedere o imagine-doua.
INCHIDERE_ASTEAPTA_MS = 60

# filmele aplicatiilor (obiectul A/V, OIPF DAE 7.14): starile playState si codurile error ale obiectului
AV_OPRIT, AV_REDA, AV_PAUZA, AV_CONECTARE, AV_ASTEAPTA, AV_GATA, AV_EROARE = 0, 1, 2, 3, 4, 5, 6
AV_ACTIV = (AV_REDA, AV_PAUZA, AV_CONECTARE, AV_ASTEAPTA)
AV_E_FORMAT, AV_E_LEGATURA, AV_E_NESTIUTA, AV_E_RESURSE = 0, 1, 2, 3
# tipurile de film primite (atributul type al obiectului); playerul receptorului (serviciul 4097) le reda pe toate
AV_TIPURI = frozenset(["video/mp4", "audio/mp4", "video/mpeg", "audio/mpeg", "audio/mp3", "application/dash+xml",
	"application/vnd.apple.mpegurl", "application/x-mpegurl"])
AV_TIP_SERVICIU = 4097
# HBB0612A (AS555, missile, SF8008): marcajul din data[7] al referintei care cere playerul receptorului (servicemp3, cu
# decodorul placii; lib/service/hdssoftwarevideomode.h HDS_NATIVE_PLAYER). Cu ServiceApp pus sa "inlocuiasca servicemp3",
# serviciul 4097 e al lui ServiceApp, care nu cauta intr-un DASH viu (Restart din RaiPlay pornea de la marginea live);
# alegerea omului ramane pentru canalele IPTV, filmele aplicatiilor merg mereu pe playerul receptorului.
AV_PLAYER_NATIV = 0x48445355
AV_ADRESA_MAXIM = 2048
AV_PAS_MS = 500              # cat de des se citesc pozitia si starea playerului cat merge filmul
AV_POZITIE_PAS_MS = 1000     # pozitia trimisa paginii cel mult o data pe atat (o stare noua pleaca pe loc)
AV_TERMEN_CONECTARE_S = 30   # filmul care nu a inceput in atat: eroarea "nu se poate lega"
# Cautarea refuzata temporar ramane pana o primeste playerul, cel mult AV_TERMEN_CONECTARE_S.
# Dupa acceptare nu se repeta: playerul nativ pastreaza deja saltul pana la preroll.
# cea mai mare pozitie ceruta de pagina: DASH viu numara de la availabilityStartTime (Rai: ~2,8 miliarde de ms, peste
# 2^31); GStreamer primeste ns semnate pe 64 de biti (AS404). Indicii pistelor raman sub 2^31.
AV_CAUTA_MAXIM_MS = 9223372036854
AV_BLOCAT_S = 2              # AS191: filmul pornit trece in asteptare (4) abia cand pozitia sta pe loc atat
AV_BUFER_GATA = 100          # procentul tamponului de la care filmul merge din nou (evBuffering)
AV_PISTE_MAXIM = 16

UTILIZATOR = "hdsnav"
DOSAR_ACASA = "/var/lib/hds-navigator"
DOSAR_DATE = "/var/lib/hds-navigator/hbbtv"
DOSAR_CACHE = "/tmp/hds-hbbtv-cache"
# cache-ul WebKit al aplicatiilor sta in /tmp (tmpfs, adica in memoria receptorului) si creste cu fiecare aplicatie
# (82 MB dupa ~400 de aplicatii la parcurgerea satelitilor pe receptor): la pornirea unei aplicatii, peste atat se goleste
CACHE_MAXIM_KB = 32 * 1024
# HBQ0312A (PRB0212C, ZGEMMA H8.2H SE: o sesiune Rai 1 de ~4 minute a lasat 4,9 MB in DOSAR_DATE, pe flash, din care
# 3,8 MB WAL-ul stocarii locale): datele aplicatiilor au plafon. La pornirea unei aplicatii, numai cu posesorul datelor
# oprit (niciun proces cu `--date DOSAR_DATE` in linia de comanda), pe lucrator: WAL-urile mari se trec in bazele lor
# (checkpoint SQLite, nimic sters); peste plafon, pe UI, dupa reverificarea navigatorului, intrarile cele mai mari se
# desprind atomic (redenumire) si se sterg in fundal. Cookie-urile raman mereu (conectarile si acordurile aplicatiilor).
DATE_MAXIM_KB = 8 * 1024
DATE_MINIM_KB = 1024
DATE_PARTE_DIN_LIBER = 10          # plafonul nu trece de a zecea parte din locul liber al partitiei (flash mic)
WAL_MAXIM_KB = 256                 # WAL-urile mai mari se trec in baza la pornirea urmatoare
DATE_NUMAR_MAXIM = 20000           # cel mult atatea fisiere socotite (lstat, fara a urma legaturile)
DATE_PASTRATE = ("cookies.sqlite", "cookies.sqlite-wal", "cookies.sqlite-shm", "cookies.sqlite-journal")
PRODUCATOR = "HD Satelit"


def N_(text):
	return text


def _(text):
	"""Traducerea imaginii (builtins._ pus de Components/Language.py); pe PC, textul asa cum e."""
	try:
		import builtins
		f = builtins.__dict__.get("_")
	except Exception:
		f = None
	if f is None or f is _:
		return text
	return f(text)


TEXTE = {
	TIMESHIFT: N_("Aplicațiile HbbTV nu pornesc cât timeshift-ul e pornit."),
	CARUSEL: N_("Aplicația HbbTV a acestui canal vine din semnalul altui canal și receptorul nu o poate încărca de aici."),
	# caruselul DSM-CC: cat se incarca (fereastra mica) si de ce nu a pornit
	"carusel-incarca": N_("HbbTV: se încarcă aplicația din satelit..."),
	"carusel-progres": N_("HbbTV: se încarcă aplicația din satelit (%(gata)d din %(toate)d părți)..."),
	"carusel-criptat": N_("Aplicația HbbTV a acestui canal nu vine din satelit: pista ei e criptată sau semnalul lipsește."),
	"carusel-semnal": N_("Aplicația HbbTV a acestui canal nu s-a încărcat întreagă din satelit: semnalul e prea slab."),
	"carusel-prea-mare": N_("Aplicația HbbTV a acestui canal e prea mare pentru memoria receptorului."),
	"carusel-fara-pornire": N_("Aplicația HbbTV din satelit nu are pagina de pornire anunțată de canal."),
	"carusel-eroare": N_("Aplicația HbbTV din satelit nu se poate citi acum din semnalul canalului."),
	FARA_ADRESA: N_("Aplicația HbbTV a acestui canal nu are o adresă pe internet."),
	"memorie-oprire": N_("Memoria liberă a receptorului a scăzut, așa că aplicația HbbTV s-a închis."),
	"drm-refuzat": N_("Programul cere un sistem DRM pe care această cale de redare nu îl are încă. Apasă EXIT ca să revii la canal. Lucrez la redarea protejată în imagine. :)"),
	# HBL1 (Lanus, TRIS pe DVB-T): PMT-ul anunta AIT-ul, dar pe PID-ul lui nu vine nimic in ROSU_ASTEAPTA_AIT_MS
	"ait-lipsa": N_("Canalul anunță o aplicație HbbTV, dar nu o trimite în semnal, așa că nu are ce porni. Nu e de la receptorul tău."),
	# HBL1 (Lanus, Video Regione): filmul pornit de aplicatie a cazut inainte de prima imagine (in pagina, aplicatia ramane deschisa)
	"film-sursa": N_("Filmul aplicației nu a pornit: fluxul lui nu vine de la serverul postului (poate lipsește acum la post). Încearcă mai târziu."),
	"film-format": N_("Filmul aplicației nu a pornit: receptorul nu poate reda formatul lui."),
	"film-nepornit": N_("Filmul aplicației nu a pornit: nu a venit nicio imagine. Încearcă mai târziu."),
	# AS136: decodorul e al filmului din pagina, dar imaginea nu a venit inca (poate dura pana la o jumatate de minut)
	"film-incarca": N_("Se încarcă filmul, poate dura până la jumătate de minut..."),
	"nu-a-pornit": N_("Aplicația HbbTV nu a pornit."),
	# aplicatia pornise (prima pagina venise, de obicei se si vedea) si navigatorul s-a oprit dupa: nu "nu a pornit"
	"s-a-inchis": N_("Aplicația HbbTV s-a închis."),
	# destroyApplication sau window.close() inainte de prima aratare (Anixe, Aristo TV pe 19,2E)
	"s-a-inchis-singura": N_("Aplicația HbbTV a canalului s-a închis singură, înainte să se arate."),
	"ocupat": N_("Navigatorul web e deschis. Închide-l, apoi apasă din nou ROȘU."),
	# parcurgerea tuturor satelitilor (51 de canale): aplicatiile care nu cheama show() sunt de obicei numai de fundal
	# (masurare de audienta) sau pagini goale la post; al doilea ROSU nu le arata
	"nu-s-a-aratat": N_("Aplicația HbbTV a canalului nu s-a arătat pe ecran. Unele aplicații lucrează numai în fundal, fără nimic de arătat."),
	# paza pornirii automate
	"inregistrare": N_("Aplicațiile HbbTV nu pornesc cât rulează o înregistrare."),
	"inregistrare-oprire": N_("A început o înregistrare, așa că aplicația HbbTV s-a închis."),
	"memorie-pornire": N_("Memoria liberă a receptorului nu ajunge acum pentru aplicația HbbTV."),
	# motivul (Components/HdsHbbtvAplicatii.motiv), "motiv-" + cod
	"motiv-audienta": N_("Aplicația HbbTV a acestui canal e folosită numai pentru măsurarea audienței și nu are nimic de arătat pe ecran."),
	"motiv-pagina-goala": N_("Aplicația HbbTV a acestui canal e o pagină goală: postul nu a pus nimic în ea."),
	"motiv-pagina-mutata": N_("Aplicația HbbTV a acestui canal nu mai este la adresa anunțată de post: pagina a fost mutată sau ștearsă."),
	"motiv-adresa-inexistenta": N_("Adresa aplicației HbbTV a acestui canal nu mai există pe internet."),
	"motiv-fara-internet": N_("Receptorul nu are acces la internet, iar aplicațiile HbbTV vin de pe internet."),
	"motiv-numai-televizoare": N_("Aplicația HbbTV a acestui canal se deschide numai pe anumite televizoare și nu a primit receptorul."),
	"motiv-albastru": N_("Aplicația HbbTV a acestui canal pornește cu tasta ALBASTRU. Apasă ALBASTRU."),
	"motiv-consimtamant": N_("Aplicația HbbTV a acestui canal începe cu o întrebare de consimțământ care nu se vede pe ecran. De obicei trece singură în jumătate de minut."),
	"motiv-criptat": N_("Canalul e criptat și receptorul nu îl poate decripta acum, iar aplicația lui HbbTV nu s-a deschis."),
	"motiv-certificat-expirat": N_("Certificatul de securitate al aplicației HbbTV a acestui canal a expirat, deci pagina nu se poate deschide în siguranță. Postul trebuie să îl reînnoiască; televizoarele o refuză la fel."),
	"motiv-certificat": N_("Certificatul de securitate al aplicației HbbTV a acestui canal nu este valid, deci pagina nu se poate deschide în siguranță. Postul trebuie să îl repare."),
}

# cat asteapta mesajul cercetarea motivului (pe firul ei); apoi se arata ce se stie, iar restul ajunge numai in web
MOTIV_ASTEPTARE_S = 4.0
MOTIV_TOTAL_S = 25.0
MOTIV_PAS_MS = 250


def _jurnal(text):
	print("[HdsHbbtvPornire] %s" % text)


def hotarare_rosu(rez, timeshift=False):
	"""Ce face ROSU pe canalul redat, dupa HdsHbbtv.rezumat(): (PORNESTE, adresa), (NIMIC, "") cand nu e nicio
	aplicatie de pornit (ROSU ramane cum era), (TIMESHIFT, ""), (CARUSEL, "") cand aplicatia vine numai prin carusel
	(sau are o adresa dvb://: Controlor.rosu porneste atunci caruselul, daca e pe acest serviciu), (FARA_ADRESA, "")."""
	if not rez or rez.get("are_hbbtv") is not True or rez.get("aleasa") is None:
		return NIMIC, ""
	if timeshift:
		return TIMESHIFT, ""
	url = rez.get("url") or ""
	if rez.get("numai_carusel") or url.lower().startswith("dvb:"):
		return CARUSEL, ""
	if not url.lower().startswith(("http://", "https://")):
		return FARA_ADRESA, ""
	return PORNESTE, url


def ait_in_asteptare(rez):
	"""PMT-ul canalului redat are PID-ul AIT, dar tabelul AIT nu e citit inca (rezumatul HdsHbbtv cu are_hbbtv None si
	pid > 0): ROSU apasat acum se tine minte pana vine AIT-ul (Controlor.rosu). Fara PID (un flux de internet, PMT-ul
	necitit) sau fara AIT in PMT (pid 0): False, tasta merge mai departe ca inainte."""
	if not rez or rez.get("are_hbbtv") is not None:
		return False
	return _intreg(rez.get("pid"), -1) > 0


def taste_din_masca(masca):
	"""Tastele telecomenzii (coduri evdev) pe care masca Keyset le da aplicatiei."""
	rez = set()
	for bit, taste in TASTE_PE_BIT.items():
		if masca & bit:
			rez.update(taste)
	return frozenset(rez)


def fel_tasta(cod, aratat, masca=None, ascunsa=False):
	"""Unde merge o tasta cat aplicatia e deschisa: APLICATIE, RECEPTOR, INCHIDE sau NIMIC (vezi antetul).
	masca None (fara stratul H3): tastele aplicatiei din H2 (TASTE_APLICATIE); altfel numai tastele din masca.
	aratat: aplicatia e pe ecran; ascunsa: aplicatia ruleaza ascunsa (dupa hide()): tastele din masca merg la ea,
	restul la enigma2. Cat se incarca (nici aratata, nici ascunsa) numai EXIT e al aplicatiei."""
	if cod == KEY_EXIT:
		return INCHIDE
	if cod in TASTE_RECEPTOR:
		return RECEPTOR
	if masca is None:
		if not aratat:
			return RECEPTOR
		return APLICATIE if cod in TASTE_APLICATIE else NIMIC
	if cod in taste_din_masca(masca):
		return APLICATIE if (aratat or ascunsa) else RECEPTOR
	return NIMIC if aratat else RECEPTOR


def cod_inapoi(cod, aratat, masca=None, inapoi=True):
	"""Aplicatia vizibila primeste acelasi Back pentru EXIT si Inapoi.
	Fara tasta de navigare revendicata, revenirea apartine receptorului.
	Aplicatia care o revendica isi cere singura iesirea prin destroyApplication.
	"""
	if not aratat or cod not in (KEY_EXIT, KEY_BACK):
		return cod
	if cod == KEY_EXIT and not inapoi:
		return KEY_EXIT
	return KEY_BACK if masca is None or KEY_BACK in taste_din_masca(masca) else KEY_EXIT


def tasta_la_incarcare(cod, masca=None, pornita=False, tasta_pornire=KEY_RED):
	"""O tasta colorata apasata cat aplicatia pornita de om se incarca (de la ROSU pana la show() sau pana la
	TERMEN_ARATA_MS): None pentru celelalte taste (merg mai departe dupa fel_tasta); APLICATIE cand prima pagina a venit
	si masca ei o are; NIMIC altfel: tasta e tinuta, nu mai ajunge la enigma2. Masurat pe receptor: ALBASTRU apasat in
	primele secunde deschidea lista extensiilor, iar fereastra deschisa peste bara inchidea aplicatia. Tasta de pornire
	(ROSU sau ALBASTRU) e tinuta mereu: receptorul o trimite singur cand aplicatia e gata (vezi ROSU-UL URMARIT)."""
	if cod not in TASTE_CULORI:
		return None
	if cod != tasta_pornire and pornita and masca is not None and cod in taste_din_masca(masca):
		return APLICATIE
	return NIMIC


def text_mesaj(fel, traducere=None):
	t = traducere or (lambda s: s)
	return t(TEXTE[fel]) if fel in TEXTE else ""


def text_carusel(gata, toate, traducere=None):
	"""Fereastra mica cat se incarca aplicatia din carusel: partile (modulele) venite din cate, cand se stie cate sunt,
	apoi "EXIT: renunta"."""
	t = traducere or (lambda s: s)
	x = t(TEXTE["carusel-incarca"])
	if isinstance(toate, int) and toate > 0 and isinstance(gata, int):
		valori = {"gata": min(max(gata, 0), toate), "toate": toate}
		try:
			x = t(TEXTE["carusel-progres"]) % valori
		except (TypeError, ValueError, KeyError):
			x = TEXTE["carusel-progres"] % valori
	return x + "\n" + t("EXIT: renunță")


def text_motiv(fel, cod, baza="", traducere=None, text=None):
	"""Mesajul cu motivul: fel "nu-s-a-aratat" = numai motivul (sau textul de pana acum); "nu-a-pornit" si
	"s-a-inchis-singura" = fraza lor, apoi motivul (sau `baza`, textul erorii navigatorului, deja tradus). `text`: textul
	motivului dat deja tradus (ceasul receptorului, din Components/HdsCeasHttps), in locul celui din TEXTE."""
	t = traducere or (lambda s: s)
	motiv = text or (text_mesaj("motiv-" + cod, t) if cod else "")
	if fel == "nu-s-a-aratat":
		return motiv or text_mesaj(fel, t)
	inceput = text_mesaj(fel, t)
	rest = motiv or baza
	return inceput + ("\n\n" + rest if rest else "")


# ---------------------------------------------------------------- starea data paginii (curat, fara enigma2)

# OIPF DAE 7.13.11.1: Channel.idType si channelType
ID_DVB_C, ID_DVB_S, ID_DVB_T = 10, 11, 12
TYPE_TV, TYPE_RADIO = 0, 1
TIPURI_RADIO = frozenset([0x02, 0x0A])
TIPURI_HD = frozenset([0x11, 0x19, 0x1F, 0x20])
ID_DVB_EVENT = 1

LIMBA_3 = {"ro": "ron", "en": "eng", "de": "deu", "fr": "fra", "it": "ita", "es": "spa", "pt": "por", "hu": "hun",
	"cs": "ces", "pl": "pol", "nl": "nld", "ru": "rus", "tr": "tur", "bg": "bul", "el": "ell", "uk": "ukr", "sk": "slk",
	"sr": "srp", "hr": "hrv", "sl": "slv", "sv": "swe", "da": "dan", "fi": "fin", "no": "nor", "ar": "ara",
	"ca": "cat", "et": "est", "fy": "fry", "is": "isl", "lt": "lit", "lv": "lav"}
TARA_3 = {"RO": "ROU", "MD": "MDA", "DE": "DEU", "AT": "AUT", "CH": "CHE", "GB": "GBR", "IE": "IRL", "FR": "FRA",
	"BE": "BEL", "IT": "ITA", "ES": "ESP", "PT": "PRT", "HU": "HUN", "CZ": "CZE", "SK": "SVK", "PL": "POL", "NL": "NLD",
	"RU": "RUS", "TR": "TUR", "BG": "BGR", "GR": "GRC", "UA": "UKR", "US": "USA",
	"RS": "SRB", "HR": "HRV", "SI": "SVN", "SE": "SWE", "DK": "DNK", "FI": "FIN", "NO": "NOR", "EE": "EST", "LT": "LTU",
	"LV": "LVA", "IS": "ISL", "AD": "AND", "AE": "ARE"}
# Tara dupa limba meniului, cand limba nu vine cu o tara stiuta (in TARA_3), pentru toate limbile imaginii (po/). Tara e
# cea din Components/Language.py (ar_AE, ca_AD), afara de sarba (acolo YU, tara care nu mai exista: Serbia) si frizona
# (x-FY: Olanda). O limba lipsa de aici ar da paginilor HbbTV tara Romania.
TARA_LIMBII = {"ro": "RO", "en": "GB", "de": "DE", "fr": "FR", "it": "IT", "es": "ES", "pt": "PT", "hu": "HU",
	"cs": "CZ", "pl": "PL", "nl": "NL", "ru": "RU", "tr": "TR",
	"bg": "BG", "el": "GR", "uk": "UA", "sk": "SK", "sr": "RS", "hr": "HR", "sl": "SI", "sv": "SE", "da": "DK",
	"fi": "FI", "no": "NO", "et": "EE", "lt": "LT", "lv": "LV", "is": "IS", "ca": "AD", "fy": "NL", "ar": "AE"}


def parte_ref(ref):
	"""Referinta unui canal DVB ("1:0:19:283D:3FB:1:C00000:0:0:0:") -> {"tip", "sid", "tsid", "onid", "ns"}, sau None
	pentru orice altceva (dosare, marcaje, fluxuri din retea, fisiere)."""
	p = (ref or "").split(":")
	if len(p) < 10 or p[0] != "1":
		return None
	try:
		v = [int(x or "0", 16) for x in p[1:7]]
	except ValueError:
		return None
	steaguri, tip, sid, tsid, onid, ns = v
	if steaguri & (0x07 | 0x40 | 0x80) or not sid or (len(p) > 10 and p[10]):
		return None
	return {"tip": tip, "sid": sid, "tsid": tsid, "onid": onid, "ns": ns}


def ccid_ref(ref):
	"""ccid-ul unui canal (Channel.ccid): spatiul de nume, onid, tsid, sid in hex, ca referinta sa se poata reface."""
	r = parte_ref(ref)
	return "ccid:%x.%x.%x.%x" % (r["ns"], r["onid"], r["tsid"], r["sid"]) if r else None


def canal_hbbtv(ref, nume="", numar=None):
	"""Canalul pentru pagina (proprietatile Channel din OIPF DAE 7.13.11), sau None pentru ce nu e canal DVB."""
	r = parte_ref(ref)
	if r is None:
		return None
	sus = r["ns"] >> 16
	c = {"channelType": TYPE_RADIO if r["tip"] in TIPURI_RADIO else TYPE_TV,
		"idType": ID_DVB_C if sus == 0xFFFF else ID_DVB_T if sus == 0xEEEE else ID_DVB_S,
		"ccid": ccid_ref(ref), "onid": r["onid"], "tsid": r["tsid"], "sid": r["sid"],
		"name": str(nume or "")[:80], "isHD": r["tip"] in TIPURI_HD}
	if isinstance(numar, int) and numar > 0:
		c["majorChannel"] = numar
	return c


def programe_hbbtv(evenimente, ref):
	"""EIT acum/urmeaza (dictionare {"nume", "scurt", "lung", "inceput", "durata", "id", "varsta"}) -> Programme
	(OIPF DAE 7.16.2: programmeIDType ID_DVB_EVENT, programmeID = dvb://onid.tsid.sid;event in hex)."""
	r = parte_ref(ref)
	rez = []
	for e in evenimente or ():
		if not isinstance(e, dict) or not e.get("nume"):
			continue
		p = {"name": str(e.get("nume"))[:200], "description": str(e.get("scurt") or "")[:500],
			"longDescription": str(e.get("lung") or "")[:2000], "programmeIDType": ID_DVB_EVENT,
			"channelID": ccid_ref(ref), "varsta": e.get("varsta") if isinstance(e.get("varsta"), int) else 0}
		for k, d in (("inceput", "startTime"), ("durata", "duration")):
			if isinstance(e.get(k), int):
				p[d] = e[k]
		if r is not None and isinstance(e.get("id"), int):
			p["programmeID"] = "dvb://%x.%x.%x;%x" % (r["onid"], r["tsid"], r["sid"], e["id"])
		rez.append(p)
	return rez[:2]


def limbi_preferate(preferinte, limba3):
	"""Preferintele de sunet/subtitrare (Components/HdsPisteLimbi: coduri ISO 639-2, "receptor", "canal", "nimic")
	-> "ron,eng" (OIPF DAE 7.3.2: lista de coduri ISO 639-2 despartite prin virgula)."""
	rez = []
	for p in preferinte or ():
		cod = limba3 if p == "receptor" else p
		if isinstance(cod, str) and re.match(r"^[a-z]{3}$", cod) and cod not in rez:
			rez.append(cod)
	return ",".join(rez)


def config_hbbtv(limba, audio=(), subtitrari=(), model="", versiune="", memorie_kb=None, livrare=("DVB_S",),
		producator=PRODUCATOR):
	"""Configuration si LocalSystem pentru pagina: limbile preferate, tara (ISO 3166 alfa-3), producatorul, modelul,
	versiunea, memoria libera (getFreeMem, octeti), sistemele de receptie (ui_profile din xmlCapabilities)."""
	limba = str(limba or "ro")
	lb = limba.split("_")[0].lower()[:2]
	tara2 = limba.split("_")[1].upper() if "_" in limba else ""
	if tara2 not in TARA_3:
		tara2 = TARA_LIMBII.get(lb, "RO")
	limba3 = LIMBA_3.get(lb, "eng")
	return {"preferredAudioLanguage": limbi_preferate(audio, limba3) or limba3,
		"preferredSubtitleLanguage": limbi_preferate(subtitrari, limba3) or limba3,
		"preferredUILanguage": limba3, "countryId": TARA_3[tara2], "tara2": tara2,
		"vendorName": producator, "familyName": producator, "modelName": str(model or "")[:40],
		"softwareVersion": str(versiune or "")[:40], "hardwareVersion": "",
		"memorie": int(memorie_kb) * 1024 if isinstance(memorie_kb, int) and memorie_kb > 0 else 0,
		"livrare": [x for x in livrare if x in ("DVB_S", "DVB_C", "DVB_T")] or ["DVB_S"]}


def lipeste_url(baza, interogare, fragment):
	"""ETSI TS 102 796 cap. 9.2: interogarea din dvb:// se lipeste cu "&" la cea din AIT (sau o inlocuieste cand AIT-ul
	nu are), fragmentul din dvb:// il inlocuieste pe cel din AIT."""
	baza, _d, frag_ait = baza.partition("#")
	if interogare:
		baza += ("&" if "?" in baza else "?") + interogare
	f = fragment if fragment else frag_ait
	return baza + ("#" + f if f else "")


# dosarul caruselului (acelasi cu HdsCaruselServer.DOSAR_CARUSEL; proba test_fz2_hbbtv_pornire_075 le compara), aici ca
# porneste() sa nu importe serverul numai ca sa vada daca a ramas ceva de la o cadere
DOSAR_CARUSEL_RAMAS = "/tmp/hds-carusel"


def _server():
	try:
		from Components import HdsCaruselServer as S
	except ImportError:  # pe PC, in teste, Components e chiar dosarul modulului
		import HdsCaruselServer as S
	return S


def adresa_dvb(url, aplicatii, carusel=None):
	"""createApplication("dvb://current.ait/<org>.<app>[?q][#f]", numere hex): (adresa HTTP a aplicatiei din AIT-ul
	canalului, cu interogarea si fragmentul lipite, aplicatia) sau (None, None) daca nu e in AIT, nu se poate porni
	(KILL, DISABLED) sau vine numai prin carusel. carusel: info() al caruselului servit acum (aplicatia de acum vine din
	el): o aplicatie numai prin acelasi carusel da adresa ei locala, iar o adresa dvb:// intreaga a caruselului
	(dvb://<onid>.<tsid>.<sid>.<tag>/<cale>) da (adresa locala, None)."""
	m = re.match(r"^dvb://current\.ait/([0-9a-fA-F]{1,8})\.([0-9a-fA-F]{1,4})(?:\?([^#]*))?(?:#(.*))?$", url or "", re.I)
	if not m:
		local = _server().din_dvb(url, carusel) if carusel else None
		return (local, None) if local else (None, None)
	org, app = int(m.group(1), 16), int(m.group(2), 16)
	try:
		from Components import HdsHbbtv as H
	except ImportError:
		import HdsHbbtv as H
	for a in aplicatii or ():
		if a.get("org") == org and a.get("id") == app and a.get("cod") in (H.COD_AUTOSTART, H.COD_PRESENT):
			baza = H.url_complet(a)
			if not baza.lower().startswith(("http://", "https://")):
				baza = _server().adresa_aplicatie(a, carusel) if carusel else None
				if not baza:
					return None, None
			return lipeste_url(baza, m.group(3), m.group(4)), a
	return None, None


def de_pornit_prin_dvb(aplicatii, carusel=None):
	"""[[org, app], ...] ale aplicatiilor din AIT pe care createApplication("dvb://current.ait/<org>.<app>") le poate
	porni acum (aceeasi regula ca adresa_dvb), pentru stratul JS (app.ait): o adresa dvb spre o aplicatie care lipseste
	de aici primeste null pe loc, ca pe televizor, iar aplicatia trece singura pe adresa ei http (bara ARD de pe Das
	Erste porneste mediateca cu "dvb://current.ait/13.14?...", aplicatie care nu e in AIT-ul canalului). None cand AIT-ul
	nu are nicio aplicatie de pornit (atunci stratul JS lasa raspunsul pe seama lui adresa_dvb, ca inainte)."""
	lista = []
	for a in aplicatii or ():
		org, app = a.get("org"), a.get("id")
		if not isinstance(org, int) or not isinstance(app, int) or [org, app] in lista:
			continue
		if adresa_dvb("dvb://current.ait/%x.%x" % (org, app), aplicatii, carusel)[0]:
			lista.append([org, app])
	return lista or None


def semnalata(stare_ait, aplicatie):
	"""Aplicatia (org, id) e in AIT-ul citit cu AUTOSTART sau PRESENT (cap. 6.2.2.2/6.2.2.3: numai org si app conteaza)."""
	if not aplicatie:
		return False
	return any(a.get("org") == aplicatie[0] and a.get("id") == aplicatie[1] and a.get("cod") in (0x01, 0x02)
		for a in (stare_ait or {}).get("aplicatii") or ())


def cauta_in_lista(lista, onid, tsid, sid):
	"""Referinta canalului cu onid/sid (si tsid, daca e dat, >= 0) din lista [(referinta, nume)], sau None."""
	for ref, _nume in lista or ():
		r = parte_ref(ref)
		if r and r["onid"] == onid and r["sid"] == sid and (tsid < 0 or r["tsid"] == tsid):
			return ref
	return None


# ---------------------------------------------------------------- fereastra video (curat, fara enigma2)

def fereastra_valida(argumente):
	"""Argumentele comenzii paginii "fereastra x y l i" -> (x, y, l, i) numere intregi (puncte CSS ale paginii de
	1280x720), sau None daca nu sunt exact 4 numere intregi in limite (x, y intre -1 si 2 ecrane, l, i intre 0 si 2
	ecrane). Nimic altceva din pagina nu ajunge la decodor."""
	if not argumente or len(argumente) != 4:
		return None
	v = []
	for a in argumente:
		if not isinstance(a, str) or not re.match(r"^-?[0-9]{1,5}$", a):
			return None
		v.append(int(a))
	x, y, l, i = v
	w, h = VIDEO_LATIME_CSS, VIDEO_INALTIME_CSS
	if not (-w <= x <= 2 * w and -h <= y <= 2 * h and 0 <= l <= 2 * w and 0 <= i <= 2 * h):
		return None
	return x, y, l, i


def fereastra_vmpeg(fereastra):
	"""(x, y, l, i) in puncte CSS 1280x720 -> (left, top, width, height) in 720x576 pentru /proc/stb/vmpeg/0/dst_*, cu
	rotunjirea din lib/gui/evideo.cpp (marginile la punctul cel mai apropiat), taiat la ecran. None = imaginea pe tot
	ecranul: fara fereastra, partea de pe ecran mai mica de VIDEO_MINIM_CSS, sau cat tot ecranul. Latimea si inaltimea nu
	ies niciodata 0 (pentru driver, 0 inseamna ecran intreg)."""
	if not fereastra:
		return None
	x, y, l, i = fereastra
	w, h = VIDEO_LATIME_CSS, VIDEO_INALTIME_CSS
	x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + l, w), min(y + i, h)
	if x1 - x0 < VIDEO_MINIM_CSS or y1 - y0 < VIDEO_MINIM_CSS:
		return None
	left, top = (x0 * 720 + w // 2) // w, (y0 * 576 + h // 2) // h
	right, bottom = (x1 * 720 + w // 2) // w, (y1 * 576 + h // 2) // h
	if left <= 0 and top <= 0 and right >= 720 and bottom >= 576:
		return None
	return left, top, max(1, right - left), max(1, bottom - top)


# YTV0412A (AS435, Vu+ Solo4K 0.8.0, YouTube pentru televizor): ecranul intreg ca dreptunghi plin in coordonatele 720x576,
# nu 0/0/0/0. Pe Broadcom 4K filmul paginii (dvbvideosink, 1280x720) statea cu 0/0/0/0 la marimea lui, sus-stanga; cu
# 0/0/2d0/240 a umplut ecranul (confirmat de om). Pe HiSilicon (dst_apply -> showiframe, dreptunghiul scalat la ecranul
# virtual) si pe MIPS (driverul aplica la scriere) 0/0/720/576 e tot ecranul, ca orice fereastra Pig plina din evideo.cpp.
ECRAN_INTREG = (0, 0, 720, 576)


def scrie_fereastra_video(f, cale=VMPEG):
	"""(left, top, width, height) in 720x576, sau None = ecran intreg (ECRAN_INTREG, 0 0 720 576), in
	cale/dst_left|top|width|height (hex, "%08x", ca lib/gui/evideo.cpp), apoi cale/dst_apply. False fara noduri (emulatorul)
	sau cand scrierea cade."""
	if not os.path.isdir(cale):
		return False
	try:
		for nume, x in zip(("left", "top", "width", "height"), f or ECRAN_INTREG):
			with open(os.path.join(cale, "dst_" + nume), "w", encoding="utf-8") as fisier:
				fisier.write("%08x\n" % x)
		with open(os.path.join(cale, "dst_apply"), "w", encoding="utf-8") as fisier:
			fisier.write("%08x\n" % 1)
		return True
	except (IOError, OSError) as e:
		_jurnal("fereastra video: %s" % e)
		return False


def decodor_cu_imagine(cale=VMPEG):
	"""AS136: decodorul video are deja cadre (xres/yres citite de nucleu, hex ca in /proc/stb/vmpeg/0/xres)? True/False,
	sau None cand nodul lipseste ori nu se poate citi (emulatorul, alte driver-e): atunci anuntul nu se opreste pe imagine."""
	try:
		valori = []
		for nume in ("xres", "yres"):
			with open(os.path.join(cale, nume), encoding="utf-8") as fisier:
				valori.append(int(fisier.read().strip() or "0", 16))
	except (IOError, OSError, ValueError):
		return None
	return all(v > 0 for v in valori)


def video_intreg_la_pornire(cale=VMPEG):
	"""La pornirea enigma2: o fereastra video lasata mica (o aplicatie HbbTV deschisa la o cadere a interfetei; driverul
	o tine si peste repornirea enigma2) se pune pe tot ecranul. True daca a fost nevoie. 0/0 (scris de evideo.cpp) si
	720x576 (ECRAN_INTREG, scris de noi) sunt deja ecran intreg."""
	try:
		marimi = []
		for nume in ("width", "height"):
			with open(os.path.join(cale, "dst_" + nume), encoding="utf-8") as fisier:
				marimi.append(int(fisier.read().strip() or "0", 16))
	except (IOError, OSError, ValueError):
		return False
	if not any(marimi) or tuple(marimi) == ECRAN_INTREG[2:]:
		return False
	_jurnal("fereastra video ramasa mica (%dx%d din 720x576) pusa pe tot ecranul" % tuple(marimi))
	return scrie_fereastra_video(None, cale)


# ---------------------------------------------------------------- filmele aplicatiilor (curat, fara enigma2)

_AV_ADRESA = re.compile(r"^https?://[^\s/?#@]+(?:[/?#]\S*)?$", re.I)


def av_adresa_buna(url):
	"""Adresa unui film cerut de pagina: http sau https, cel mult AV_ADRESA_MAXIM semne, fara spatii, semne de control
	sau nume si parola in gazda."""
	if not url or len(url) > AV_ADRESA_MAXIM or not _AV_ADRESA.match(url):
		return False
	return not any(ord(c) < 0x21 or ord(c) == 0x7F for c in url)


def av_tip(tip):
	"""Tipul filmului (atributul type al obiectului A/V), daca playerul il reda; altfel None."""
	t = (tip or "").strip().lower()
	return t if t in AV_TIPURI else None


# HBL1: felurile motivului playerului (HdsFilmRedare.desparte, sUser+15) care inseamna un format pe care receptorul nu il
# reda; "fisier" la un flux = serverul nu da fluxul (404, legatura taiata); altfel (fara motiv, termenul) nicio imagine
FELURI_FORMAT = frozenset(["lipsa", "componenta", "video", "sunet", "negociere", "format", "nimic"])
ANUNT_FILM_MS = 2500     # cat se asteapta dupa caderea filmului, ca o reclama sau o reluare a aplicatiei sa-l anuleze
ANUNT_PAGINA_MS = 8000   # cat sta anuntul in pagina
# AS136 (Giallo, SF8008, TODO 23.11 09:48): filmul HbbTV poate sta pana la 30 s fara imagine (omul a iesit cu EXIT la 31 s).
# Cat decodorul e imprumutat navigatorului si nu are inca imagine, pagina primeste un anunt scurt (se incarca filmul).
FILM_INCARCA_MS = 4000       # cat se asteapta dupa imprumutul decodorului, inainte de primul anunt
FILM_INCARCA_PAS_MS = 7000   # intre anunturi (anuntul sta ANUNT_FILM_INCARCA_MS in pagina, mai putin decat pasul)
ANUNT_FILM_INCARCA_MS = 6500
FILM_INCARCA_MAXIM = 5       # cate anunturi cel mult (~32 s), apoi numai jurnalul


def av_cheie_anunt(eroare, fel_player):
	"""Cheia din TEXTE pentru filmul aplicatiei cazut inainte de prima imagine (HBL1)."""
	if eroare == AV_E_FORMAT or fel_player in FELURI_FORMAT:
		return "film-format"
	if fel_player == "fisier":
		return "film-sursa"
	return "film-nepornit"


def av_eroare(cod_player, pornit):
	"""Codul error al obiectului A/V dupa eroarea playerului (evUser+10/+11: codec refuzat, +12: element lipsa, +16:
	orice alta eroare) si dupa cum filmul incepuse sau nu."""
	if cod_player in (10, 11, 12):
		return AV_E_FORMAT
	return AV_E_NESTIUTA if pornit else AV_E_LEGATURA


_AV_DESCRIERE_AD = re.compile(r"audiodes|audio ?descr|deskription|\bAD\b|\bqad\b", re.I)


def av_piste_pagina(piste):
	"""Pistele de sunet ale filmului pentru pagina (AVAudioComponent): [{index, limba, ad, canale, cod, activa}]; limba
	ca in pista (de obicei codul ISO 639-2), descrierea audio dupa limba "qad" sau dupa descriere."""
	rez = []
	for p in (piste or [])[:AV_PISTE_MAXIM]:
		try:
			i = int(p.get("index"))
		except (TypeError, ValueError, AttributeError):
			continue
		limba = re.sub(r"[^A-Za-z-]", "", str(p.get("limba") or ""))[:8].lower()
		descriere = str(p.get("descriere") or "")[:40]
		cod = re.sub(r"[^A-Za-z0-9 .+-]", "", descriere)[:16]
		ad = limba == "qad" or bool(_AV_DESCRIERE_AD.search(descriere))
		canale = 6 if re.search(r"5\.1|6ch|ac-?3|e-?ac-?3|dts", descriere, re.I) else 2
		rez.append({"index": i, "limba": limba, "ad": ad, "canale": canale, "cod": cod, "activa": bool(p.get("activa"))})
	return rez


def av_comanda(a):
	"""Argumentele comenzii paginii "av <sub> ..." -> (sub, argumente curate) sau None. sub: porneste <id> <base64>
	<tip>, viteza <0|1>, cauta <ms>, opreste, fereastra <x> <y> <l> <i>, ecran-intreg <0|1>, pista <index>."""
	if not a:
		return None
	sub = a[0]
	if sub == "porneste" and len(a) == 4:
		ident = _intreg(a[1])
		return (sub, [ident, a[2], a[3]]) if ident is not None and ident >= 0 else None
	if sub in ("viteza", "ecran-intreg") and len(a) == 2 and a[1] in ("0", "1"):
		return sub, [int(a[1])]
	if sub in ("calitate", "text") and len(a) == 3:
		ident, index = _intreg(a[1]), _intreg(a[2])
		return (sub, [ident, index]) if ident is not None and ident >= 0 and index is not None and -1 <= index < 256 else None
	if sub in ("cauta", "pista") and len(a) == 2:
		v = _intreg(a[1])
		maxim = AV_CAUTA_MAXIM_MS if sub == "cauta" else 0x7FFFFFFF
		return (sub, [v]) if v is not None and 0 <= v <= maxim else None
	if sub == "opreste" and len(a) == 1:
		return sub, []
	if sub == "fereastra" and len(a) == 5:
		v = fereastra_valida(a[1:])
		return (sub, [v]) if v is not None else None
	return None


def semn_ecran(fb, geometrie, pas=SEMN_PAS):
	"""Ce arata ecranul, pe scurt, pentru ROSU-ul urmarit: (puncte opace, crc32, puncte) pe pagina afisata a
	framebufferului, un rand din `pas` si pe fiecare rand un punct din `pas` (alfa > 0); crc32 peste randurile citite
	intregi, deci se schimba la orice schimbare din ele. `geometrie` = (latime, inaltime, stride, biti, y_pagina), ca
	osd_strat.geometrieDinSys; `fb.rand(y, stride, octeti)` ca osd_strat.Framebuffer. None fara geometrie, la alt format
	decat 32 de biti (BGRA) sau la un rand citit pe jumatate."""
	if not geometrie or pas < 1:
		return None
	latime, inaltime, stride, biti, y_pagina = geometrie
	if biti != 32 or latime <= 0 or inaltime <= 0 or stride < latime * 4:
		return None
	opaci = puncte = crc = 0
	for y in range(0, inaltime, pas):
		rand = fb.rand(y_pagina + y, stride, latime * 4)
		if len(rand) < latime * 4:
			return None
		alfa = rand[3::4 * pas]
		puncte += len(alfa)
		opaci += len(alfa) - alfa.count(0)
		crc = zlib.crc32(rand, crc)
	return (opaci, crc, puncte)


# ce urmeaza dupa un pas al ROSU-lui urmarit
ASTEAPTA, REACTIE, REPETA, RENUNTA = "asteapta", "reactie", "repeta", "renunta"
# cererile paginii care arata ca aplicatia a primit VK_RED (alta vizibilitate, inchiderea, alta aplicatie, alt canal);
# masca de taste numai cand isi schimba valoarea. Nu: leaga, elibereaza, opreste, fereastra, ecran-intreg, tradu (vin si
# singure, cat aplicatia se pregateste).
REACTII_ROSU = ("arata", "ascunde", "distruge", "aplicatie", "canal", "urmator", "anterior")
# cererile paginii dupa care filmul aplicatiei se opreste (canalul sau alta aplicatie iau decodorul)
AV_OPRIT_DE = ("leaga", "canal", "urmator", "anterior", "aplicatie")


def urmare_rosu(gol, semn0, semn, vazut, trecut_ms, lent=False):
	"""Un pas al ROSU-lui urmarit (vezi ROSU-UL URMARIT): (fapta, vazut). gol: ecranul nu avea nimic la trimitere; semn0,
	semn: semn_ecran atunci si acum; vazut: de cate ori la rand s-a vazut deja semnul aplicatiei (pe ecranul gol);
	trecut_ms: de la trimitere; lent: receptorul lent (procesor_lent). Fapta: ASTEAPTA, REACTIE (aplicatia a primit tasta),
	REPETA (inca un VK_RED) sau RENUNTA. Pagina noua, masca si cererile paginii le vede controlorul, nu aceasta functie."""
	if semn is None or semn0 is None:
		return RENUNTA, vazut
	if not gol:
		if semn[:2] != semn0[:2]:
			return REACTIE, 0
		if lent:
			return (RENUNTA if trecut_ms >= ROSU_REACTIE_LENT_MS else ASTEAPTA), 0
		return (REPETA if trecut_ms >= ROSU_REACTIE_MS else ASTEAPTA), 0
	opaci, puncte = semn[0], semn[2]
	if puncte and opaci >= puncte * ROSU_SEMN_MARE:
		return REACTIE, 0
	vazut = vazut + 1 if opaci >= ROSU_DESEN_MINIM else 0
	if lent:
		# pe receptorul lent semnul mic poate fi chiar raspunsul, desenat pe jumatate, iar bara poate veni si la 13 s:
		# alt VK_RED ar inchide-o. Nu se mai trimite nimic; dupa ROSU_SEMN_MAXIM_LENT_MS urmarirea se lasa (omul are ROSU)
		return (RENUNTA if trecut_ms >= ROSU_SEMN_MAXIM_LENT_MS else ASTEAPTA), vazut
	if vazut >= 2:
		return REPETA, vazut
	if trecut_ms >= ROSU_SEMN_MAXIM_MS:
		return REPETA, vazut
	return ASTEAPTA, vazut


_procesor_fara_neon = {}


def procesor_lent(cpuinfo=CPUINFO, fisier_jit=FISIER_JIT_CADERI):
	"""True cand JavaScript-ul navigatorului merge pe interpretor: ARM fara NEON (ZGEMMA H8.2H Plus: hds-navigator porneste
	atunci cu JSC_useJIT=0) sau interpretorul de rezerva (prima cifra 2 in FISIER_JIT_CADERI, vezi hds-navigator.c).
	Procesorul se citeste o data; fisierul de rezerva la fiecare cerere (o cifra, se schimba dupa caderi)."""
	if cpuinfo not in _procesor_fara_neon:
		fara = False
		try:
			with open(cpuinfo) as f:
				for rand in f:
					if rand.lower().startswith("features"):
						steaguri = rand.split(":", 1)[-1].split()
						fara = "vfp" in steaguri and "neon" not in steaguri and "asimd" not in steaguri
						break
		except (IOError, OSError, ValueError):
			fara = False
		_procesor_fara_neon[cpuinfo] = fara
	if _procesor_fara_neon[cpuinfo]:
		return True
	try:
		with open(fisier_jit) as f:
			return f.read(1) == "2"
	except (IOError, OSError, ValueError):
		return False


_cacheDesprinse = []
_cacheFir = None
_cacheActiv = False
_cacheLacat = Lock()


def _cereStergereaCache(cale=None):
	global _cacheFir, _cacheActiv
	with _cacheLacat:
		if cale is not None:
			_cacheDesprinse.append(cale)
		if not _cacheDesprinse or _cacheActiv:
			return
		_cacheActiv = True
	def sterge():
		global _cacheActiv
		esuate = []
		while True:
			with _cacheLacat:
				if not _cacheDesprinse:
					_cacheDesprinse.extend(esuate)
					_cacheActiv = False
					return
				cale = _cacheDesprinse.pop(0)
			try:
				if os.path.islink(cale):
					os.unlink(cale)
				else:
					shutil.rmtree(cale)
			except FileNotFoundError:
				pass
			except OSError:
				esuate.append(cale)
	from Tools.HdsFirScurt import FirScurt
	try:
		_cacheFir = FirScurt(sterge, nume='HdsHbbtvCache')
	except Exception:
		_cacheFir = None
		with _cacheLacat:
			_cacheActiv = False


def curata_cache(dosar=DOSAR_CACHE, maxim_kb=CACHE_MAXIM_KB, sterge=True):
	"""Cache-ul aplicatiilor HbbTV peste maxim_kb (fisierele socotite cu lstat, fara a urma legaturi) se goleste de tot;
	dosarul ramane, cu proprietarul lui. Se cheama numai cand niciun navigator nu ruleaza (Controlor._porneste, dupa
	verificarea lui activ()). Legaturile simbolice se sterg ca legaturi. -> kB socotiti pana la depasire (cel putin
	maxim_kb), sau 0 daca nu a fost nevoie."""
	try:
		intrari = os.listdir(dosar)
	except OSError:
		return 0
	# numaratoarea se opreste la prima depasire (firul enigma2, la ROSU: nu tot cache-ul de fiecare data)
	total, prag = 0, maxim_kb * 1024
	for radacina, _dosare, fisiere in os.walk(dosar):
		for nume in fisiere:
			try:
				total += os.lstat(os.path.join(radacina, nume)).st_size
			except OSError:
				pass
			if total > prag:
				break
		if total > prag:
			break
	if total <= prag:
		return 0
	if not sterge:
		return (total + 1023) // 1024
	for nume in intrari:
		cale = os.path.join(dosar, nume)
		try:
			if os.path.isdir(cale) and not os.path.islink(cale):
				shutil.rmtree(cale, ignore_errors=True)
			else:
				os.unlink(cale)
		except OSError:
			pass
	_jurnal("cache-ul aplicatiilor HbbTV golit (peste %d kB)" % maxim_kb)
	return total // 1024


def plafonDate(liber_kb, maxim_kb=None, minim_kb=None):
	"""plafonul datelor aplicatiilor, in kB: DATE_MAXIM_KB, dar nu peste a DATE_PARTE_DIN_LIBER-a parte din locul liber
	al partitiei (flash mic) si nu sub DATE_MINIM_KB; locul liber necunoscut -> DATE_MAXIM_KB"""
	maxim_kb = DATE_MAXIM_KB if maxim_kb is None else maxim_kb
	minim_kb = DATE_MINIM_KB if minim_kb is None else minim_kb
	if liber_kb is None:
		return maxim_kb
	return max(minim_kb, min(maxim_kb, int(liber_kb) // DATE_PARTE_DIN_LIBER))


def locLiberKb(cale):
	"""locul liber (kB) al partitiei pe care sta `cale` (sau primul ei parinte care exista), None daca nu se stie"""
	while cale and not os.path.exists(cale) and os.path.dirname(cale) != cale:
		cale = os.path.dirname(cale)
	try:
		s = os.statvfs(cale)
	except (OSError, AttributeError):
		return None
	return s.f_bavail * s.f_frsize // 1024


def marimiDate(dosar, limita=None, copii=False):
	"""{intrarea de sus a dosarului: octeti}, socotiti cu lstat (o legatura simbolica e cat legatura, nu cat tinta ei,
	si nu se intra in ea), cel mult `limita` fisiere (peste, restul nu se mai socoteste). copii=True: intrarile
	dosarelor de sus apar fiecare, ca "dosar/intrare" (de pilda originile din storage), ca sa se desprinda numai cele
	mari, nu toata stocarea. Pe lucrator."""
	limita = DATE_NUMAR_MAXIM if limita is None else limita
	if copii:
		rez = {}
		for nume, marime in marimiDate(dosar, limita).items():
			cale = os.path.join(dosar, nume)
			if os.path.isdir(cale) and not os.path.islink(cale):
				interior = marimiDate(cale, limita)
				rez.update((nume + "/" + c, m) for c, m in interior.items())
				if not interior:
					rez[nume] = marime
			else:
				rez[nume] = marime
		return rez
	rez, numar = {}, 0
	try:
		intrari = sorted(os.listdir(dosar))
	except OSError:
		return rez
	for nume in intrari:
		cale = os.path.join(dosar, nume)
		try:
			st = os.lstat(cale)
		except OSError:
			continue
		total = st.st_size
		if os.path.isdir(cale) and not os.path.islink(cale):
			total = 0
			for radacina, _dosare, fisiere in os.walk(cale):
				for f in fisiere:
					numar += 1
					if numar > limita:
						break
					try:
						total += os.lstat(os.path.join(radacina, f)).st_size
					except OSError:
						pass
				if numar > limita:
					break
		rez[nume] = total
		if numar > limita:
			break
	return rez


# procesele motorului WPE care tin bazele deschise, fara `--date` in linia lor (procesul de retea scrie cookie-urile si
# stocarea locala): cat traieste vreunul, datele nu se ating
PROCESE_MOTOR = (b"WPENetworkProcess", b"WPEWebProcess", b"WPEGPUProcess")


def posesorViu(dosar, proc="/proc"):
	"""True cand un proces are in linia de comanda `--date <dosar>` (sau `--date=<dosar>`, cu sau fara / la coada):
	navigatorul care tine bazele SQLite deschise, si cel care inca se inchide; sau cand traieste un proces al motorului
	WPE (PROCESE_MOTOR), care tine bazele fara sa aiba dosarul in linie. Fara /proc nu se poate sti: True, deci nimic nu
	se atinge."""
	dosar = dosar.rstrip("/") or "/"
	tinte = [b"\0--date\0" + d.encode("utf-8") + b"\0" for d in (dosar, dosar + "/")]
	tinte += [b"\0--date=" + d.encode("utf-8") + b"\0" for d in (dosar, dosar + "/")]
	try:
		pids = [p for p in os.listdir(proc) if p.isdigit()]
	except OSError:
		return True
	for pid in pids:
		try:
			with open(os.path.join(proc, pid, "cmdline"), "rb") as f:
				linie = b"\0" + f.read(65536)
		except (IOError, OSError):
			continue
		if any(t in linie for t in tinte):
			return True
		program = os.path.basename(linie[1:].split(b"\0", 1)[0])
		if program.startswith(PROCESE_MOTOR):
			return True
	return False


def treceWal(dosar, posesor=None, maxim_kb=None):
	"""WAL-urile mai mari de `maxim_kb` din dosar trecute in bazele lor (PRAGMA wal_checkpoint(TRUNCATE)): datele raman,
	WAL-ul se goleste. Numai cu posesorul oprit (verificat inainte de fiecare baza); fara legaturi simbolice. Pe lucrator,
	niciodata pe UI. -> cate baze s-au trecut"""
	posesor = posesorViu if posesor is None else posesor
	maxim_kb = WAL_MAXIM_KB if maxim_kb is None else maxim_kb
	try:
		import sqlite3
	except ImportError:
		return 0
	trecute = 0
	for radacina, _dosare, fisiere in os.walk(dosar):
		for nume in sorted(fisiere):
			if not nume.endswith("-wal"):
				continue
			wal, baza = os.path.join(radacina, nume), os.path.join(radacina, nume[:-4])
			try:
				if os.path.islink(wal) or os.path.islink(baza) or not os.path.isfile(baza) or \
						os.lstat(wal).st_size <= maxim_kb * 1024:
					continue
			except OSError:
				continue
			if posesor(dosar):
				return trecute
			try:
				c = sqlite3.connect(baza, timeout=1.0, isolation_level=None)
				try:
					# (busy, pagini in WAL, pagini trecute): busy != 0 = alta conexiune o tine, nu s-a trecut
					rand = c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
				finally:
					c.close()
				if rand and rand[0] == 0:
					trecute += 1
				else:
					_jurnal("WAL-ul %s e tinut de alta conexiune, ramane" % nume)
			except Exception as e:
				_jurnal("WAL-ul %s nu s-a trecut in baza: %s" % (nume, type(e).__name__))
	return trecute


def pregatesteDate(dosar=None, posesor=None, liber_kb=None):
	"""Pe lucrator, inaintea pornirii unei aplicatii: (kB acum, plafon kB, [intrari de desprins]). Cu posesorul viu nu se
	face nimic. WAL-urile mari se trec in baze; peste plafon se aleg intrarile cele mai mari (fisierele de sus si intrarile
	dosarelor de sus, de pilda cate o origine din stocare; niciodata DATE_PASTRATE), pana sub plafon. Desprinderea o face
	desprindeDate, pe UI, dupa reverificarea navigatorului."""
	dosar = DOSAR_DATE if dosar is None else dosar
	posesor = posesorViu if posesor is None else posesor
	marimi = marimiDate(dosar, copii=True)
	plafon = plafonDate(locLiberKb(dosar) if liber_kb is None else liber_kb)
	if not marimi or posesor(dosar):
		return (sum(marimi.values()) // 1024, plafon, [])
	if treceWal(dosar, posesor):
		marimi = marimiDate(dosar, copii=True)
	total = sum(marimi.values())
	de_desprins = []
	for nume, marime in sorted(marimi.items(), key=lambda x: (-x[1], x[0])):
		if total <= plafon * 1024:
			break
		if nume in DATE_PASTRATE or nume.split("/", 1)[0] in DATE_PASTRATE:
			continue
		de_desprins.append(nume)
		total -= marime
	return (sum(marimi.values()) // 1024, plafon, de_desprins)


def desprindeDate(dosar, nume, acasa=None):
	"""Pe UI, cu navigatorul verificat oprit: intrarile `nume` din dosar ("x" sau "dosar/x") se muta (redenumire
	atomica) intr-un dosar ascuns langa dosarul real (aceeasi partitie, si cand dosarul e o legatura spre alt suport),
	sters in fundal ca si cache-ul vechi (legaturile ca legaturi, fara a le urma). Numai nume simple, cel mult o treapta;
	DATE_PASTRATE niciodata. -> cate s-au mutat"""
	def bun(n):
		parti = n.split("/") if n else []
		return (0 < len(parti) <= 2 and all(p and p not in (".", "..") for p in parti) and
			parti[0] not in DATE_PASTRATE and n not in DATE_PASTRATE)
	nume = [n for n in nume if bun(n)]
	if not nume:
		return 0
	import tempfile
	vechi = tempfile.mkdtemp(prefix=".hds-hbbtv-date-", dir=acasa or os.path.dirname(os.path.realpath(dosar)))
	mutate = 0
	for i, n in enumerate(nume):
		try:
			os.replace(os.path.join(dosar, n), os.path.join(vechi, "%d-%s" % (i, n.replace("/", "_"))))
			mutate += 1
		except OSError as e:
			_jurnal("datele aplicatiilor HbbTV: %s nu s-a desprins: %s" % (n, type(e).__name__))
	_cereStergereaCache(vechi)
	if mutate:
		_jurnal("datele aplicatiilor HbbTV peste plafon: %d intrari desprinse, se sterg in fundal" % mutate)
	return mutate


def _textCeas(cod, rez):
	"""Motivul "ceas": textul ajutorului comun (Components/HdsCeasHttps), deja tradus, din cercetare; altfel None."""
	return (rez or {}).get("ceas") if cod == "ceas" else None


def _aplicatii():
	try:
		from Components import HdsHbbtvAplicatii as A
	except ImportError:  # pe PC, in teste, Components e chiar dosarul modulului
		import HdsHbbtvAplicatii as A
	return A


def _hbbtv():
	try:
		from Components import HdsHbbtv as H
	except ImportError:  # pe PC, in teste, Components e chiar dosarul modulului
		import HdsHbbtv as H
	return H


class Mediu(object):
	"""Legatura cu enigma2 (sesiunea, serviciul, ecranele); la probele de pe PC se inlocuieste."""

	def __init__(self, session):
		self.session = session
		# Numai cheile native, fara a tine playerii in viata prin proxy-uri SWIG.
		self._inregistrari = None
		self._inregistrari_necunoscute = True
		self._inregistrari_sesiune = None
		self._inregistrari_nav = None
		self._inregistrari_callback = None
		self._inregistrari_generatie = None
		self._inregistrari_delta = None
		self._inregistrari_delta_eroare = False
		self._inregistrari_ceas = None

	def lansator(self):
		from Plugins.Extensions.HdsNavigator import lansator
		return lansator

	def setari_navigator(self):
		"""Desenul ales in setarile navigatorului (placa video sau numai procesorul) si setarea "HbbTV clar"."""
		try:
			from Plugins.Extensions.HdsNavigator import setari as S
			c = S.initConfig()
			return {"desen": c.desen.value, "hbbtv_clar": bool(c.hbbtv_clar.value),
				"bara_fara_animatie": bool(c.bara_fara_animatie.value), "hbbtv_cadre_reduse": bool(c.hbbtv_cadre_reduse.value)}
		except Exception:
			return {}

	def rezumat_canal(self):
		"""(rezumatul AIT al canalului redat, referinta lui ca text)."""
		H = _hbbtv()
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		return H.rezumat(self.stare_ait()), (ref.toString() if ref is not None else "")

	def stare_ait(self):
		"""Starea AIT a canalului redat (HdsHbbtv.din_info): pid, versiune, aplicatii."""
		from enigma import iServiceInformation
		service = self.session.nav.getCurrentService()
		return _hbbtv().din_info(service.info() if service is not None else None, iServiceInformation)

	def ref_curent(self):
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		return ref.toString() if ref is not None else ""

	def canal_virtual(self):
		from Plugins.Extensions.HdsNavigator import setari as S
		if not S.initConfig().hbbtv_virtual.value:
			return False
		service = self.session.nav.getCurrentService()
		info = service.info() if service is not None else None
		nume = info.getName() if info is not None else ""
		return "".join(str(nume).replace("\x86", "").replace("\x87", "").upper().split()) in ("TVPABC2", "TVPHISTORIA2", "TVPKULTURA2")

	def timp(self):
		return time.time()

	def in_timeshift(self, bara=None):
		if bara is None:
			from Screens.InfoBar import InfoBar
			bara = InfoBar.instance
		return bool(getattr(bara, "timeshift_enabled", 0))

	def in_standby(self):
		try:
			from Screens import Standby
			return Standby.inStandby is not None
		except Exception:
			return False

	def bara_libera(self):
		"""Bara e fereastra de sus (nicio alta fereastra deschisa intre timp peste ea)."""
		try:
			cadru = getattr(self, "_cadru_extern", None)
			fereastra = cadru() if cadru is not None else None
			if fereastra is not None and fereastra is self.session.current_dialog:
				return True
			from Screens.InfoBar import InfoBar
			return InfoBar.instance is not None and self.session.current_dialog is InfoBar.instance
		except Exception:
			return False

	def ascunde_bara(self):
		try:
			from Screens.InfoBar import InfoBar
			if InfoBar.instance is not None:
				InfoBar.instance.hide()
		except Exception as e:
			_jurnal("bara: %s" % e)

	def agent(self):
		H = _hbbtv()
		model = versiune = ""
		try:
			from Components.About import about
			model = about.getModel()
			versiune = about.getImageVersionString()
		except Exception:
			pass
		return H.agent_hbbtv(PRODUCATOR, model, versiune)

	def date_aplicatii(self):
		return _aplicatii().citeste_date()

	def tasta_pornire(self, url):
		"""HdsHbbtvAplicatii.TASTA_ROSU sau TASTA_ALBASTRU: tasta trimisa aplicatiei de la url la ROSU-ul omului."""
		A = _aplicatii()
		return A.tasta_pornire(url, A.citeste_date())

	def agent_pentru(self, url):
		"""(partea HbbTV a User-Agent-ului, profilul sau None) pentru aplicatia de la url."""
		A = _aplicatii()
		return A.alege_agent(url, self.agent(), A.citeste_date())

	def cercetare(self, url, agent):
		"""Cercetarea motivului, pe firul ei (Components/HdsHbbtvAplicatii.Cercetare), cu agentul intreg al navigatorului."""
		A = _aplicatii()
		return A.Cercetare(url, A.PREFIX_WEBKIT + " " + agent)

	def canal_criptat(self):
		"""Canalul redat e criptat si nu se vede (verdictul ecranului negru, Components/HdsEcranNegru.py)."""
		try:
			from Components import HdsEcranNegru as E
			v = (E.ultima_stare() or {}).get("verdict") or {}
			return v.get("cod") == E.CRIPTAT
		except Exception:
			return False

	def jurnal_motiv(self, rand):
		"""Un rand in jurnalul erorilor navigatorului (/home/root/logs/hds-navigator.log)."""
		try:
			return self.lansator().Mediu().jurnal_erori(rand + "\n")
		except Exception as e:
			_jurnal("jurnalul erorilor: %s" % e.__class__.__name__)
			return False

	def ceas(self, functie):
		from enigma import eTimer
		t = eTimer()
		t.callback.append(functie)
		return t

	def harta_taste(self):
		from enigma import eActionMap
		return eActionMap.getInstance()

	def evenimente(self):
		from enigma import iPlayableService
		return tuple(x for x in (getattr(iPlayableService, n, None) for n in ("evStart", "evEnd")) if x is not None)

	def evenimente_info(self):
		"""(evenimentele dupa care se reciteste AIT-ul, evenimentele EIT acum/urmeaza)."""
		from enigma import iPlayableService
		ait = tuple(x for x in (getattr(iPlayableService, n, None) for n in ("evUpdatedInfo", "evHBBTVInfo"))
			if x is not None)
		eit = tuple(x for x in (getattr(iPlayableService, "evUpdatedEventInfo", None),) if x is not None)
		return ait, eit

	def asculta_nav(self, functie, da):
		lista = self.session.nav.event
		if da and functie not in lista:
			lista.append(functie)
		elif not da and functie in lista:
			lista.remove(functie)

	def memorie_libera_kb(self):
		return self.lansator().Mediu().memorie_libera_kb()

	def memorie_cu_swap_kb(self):
		"""NAV10: MemAvailable + SwapFree (kB), None fara MemAvailable."""
		return self.lansator().Mediu().memorie_cu_swap_kb()

	def anunta_memorie_putina(self):
		"""NAV10: anuntul pentru stick, o data pe pornirea interfetei (lansator.anuntaMemoriePutina)."""
		self.lansator().anuntaMemoriePutina()

	# ------------------------------------------------ etapele H4 si H6

	def fereastra_video(self, f):
		"""Fereastra video a decodorului 0 ((left, top, width, height) in 720x576; None: ecran intreg)."""
		return scrie_fereastra_video(f)

	def asteapta_ms(self, ms):
		"""O asteptare scurta pe firul enigma2 (inchiderea cu fereastra video, INCHIDERE_ASTEAPTA_MS)."""
		time.sleep(ms / 1000.0)

	def semn_ecran(self):
		"""Ecranul pe scurt pentru ROSU-ul urmarit (semn_ecran), din /dev/fb0 cu cititorul stratului web (osd_strat: numai
		citire, marimea si pagina afisata din /sys); None fara framebuffer (emulatorul)."""
		from Plugins.Extensions.HdsWebControl import osd_strat as O
		fb = O.Framebuffer()
		try:
			return semn_ecran(fb, O.geometrieDinSys())
		finally:
			fb.inchide()

	def cere_semn_ecran(self, gata):
		"""Citirea cadrului pe un singur lucrator; dupa termen renuntam la repetarea automata."""
		vechi = getattr(self, "_semnCerere", None)
		if vechi is not None and not vechi["gata"]:
			return False
		job = {"gata": False, "callback": gata, "inceput": time.monotonic()}
		self._semnCerere = job
		def preia():
			if job["gata"] or time.monotonic() - job["inceput"] >= 1.5:
				callback, job["callback"] = job["callback"], None
				if callback is not None:
					callback(job.get("rezultat"))
				return
			job["ceas"].start(30, True)
		job["ceas"] = self.ceas(preia)
		def lucru():
			try:
				job["rezultat"] = self.semn_ecran()
			except Exception:
				job["rezultat"] = None
			finally:
				job["gata"] = True
		try:
			import _thread
			_thread.start_new_thread(lucru, ())
		except Exception:
			job["gata"] = True
			job["callback"] = None
			return False
		job["ceas"].start(30, True)
		return True

	# ------------------------------------------------ filmele aplicatiilor (obiectul A/V)

	def _serviciu(self):
		return self.session.nav.getCurrentService()

	def av_reda(self, url):
		"""Filmul de la url pe playerul receptorului (serviciul 4097, GStreamer: MP4, TS, DASH, HLS), in locul canalului,
		pe acelasi decodor si in aceeasi fereastra video. -> referinta lui ca text ("" daca nu a pornit)."""
		from enigma import eServiceReference
		self.av_text_stop()
		previous = getattr(self, "_hbb_hls_public", None)
		self._hbb_hls_public = None
		if previous is not None:
			previous.close()
		from Components import HdsHlsPublic as H
		if H.activ() and H.candidat(url):
			try:
				self._hbb_hls_public = H.Bridge(url)
				url = self._hbb_hls_public.link()
			except (OSError, ValueError, RuntimeError, MemoryError) as error:
				if self._hbb_hls_public is not None:
					self._hbb_hls_public.close()
					self._hbb_hls_public = None
				_jurnal("public HLS unavailable: %s" % type(error).__name__)
		r = eServiceReference(AV_TIP_SERVICIU, 0, url)
		r.setData(7, AV_PLAYER_NATIV)          # HBB0612A: playerul receptorului si cand ServiceApp il inlocuieste
		r.setName("HbbTV")
		self.session.nav.playService(r, checkParentalControl=False)
		cur = self.session.nav.getCurrentlyPlayingServiceReference()
		if cur is not None and cur.type == AV_TIP_SERVICIU:
			return cur.toString()
		# HBT2 (0.8.0): cu un plugin care asculta schimbarea canalului (WHERE_CHANNEL_ZAP: StreamlinkWrapper, YTDLPWrapper)
		# playService numai cere pornirea, iar playerul porneste cand pluginurile au raspuns (pe alt fir, Navigation.
		# _pluginuriChannelZap). Cererea in asteptare e chiar filmul: e pornit, nu cazut (inainte: "film cazut (3)" si
		# canalul pornit la loc peste film, la orice aplicatie, pe orice receptor cu un astfel de plugin)
		if getattr(self.session.nav, "_hdsChannelZapCerere", None) == r:
			return r.toString()
		return ""

	def av_text(self):
		s = self._serviciu()
		sub = s.subtitle() if s is not None else None
		tracks = (sub.getSubtitleList() or []) if sub is not None else []
		selected = getattr(self, "_hbb_text", None)
		ref = self.ref_curent()
		return [{"index": i, "limba": str(track[4] or "und")[:40],
			"activa": bool(selected and selected[0] == ref and selected[2] == tuple(track))}
			for i, track in enumerate(tracks[:AV_PISTE_MAXIM]) if len(track) >= 5 and track[0] == 2]

	def av_text_select(self, index):
		if index == -1:
			self.av_text_stop()
			return True
		s = self._serviciu()
		sub = s.subtitle() if s is not None else None
		tracks = (sub.getSubtitleList() or []) if sub is not None else []
		if not 0 <= index < min(len(tracks), AV_PISTE_MAXIM) or len(tracks[index]) < 5 or tracks[index][0] != 2:
			return False
		track = tuple(tracks[index])
		previous = getattr(self, "_hbb_text", None)
		if previous and previous[0] != self.ref_curent():
			self.av_text_stop()
			previous = None
		if previous and previous[2] == track:
			return True
		from Screens.SubtitleDisplay import SubtitleDisplay
		window = previous[1] if previous else self.session.instantiateDialog(SubtitleDisplay)
		try:
			if sub.enableSubtitles(window.instance, track) != 0:
				if not previous:
					self.session.deleteDialog(window)
				return False
			self._hbb_text = (self.ref_curent(), window, track)
			window.show()
			return True
		except Exception:
			self._hbb_text = (self.ref_curent(), window, track)
			self.av_text_stop()
			raise

	def av_text_stop(self):
		previous = getattr(self, "_hbb_text", None)
		self._hbb_text = None
		if previous is None:
			return
		try:
			if previous[0] == self.ref_curent():
				s = self._serviciu()
				sub = s.subtitle() if s is not None else None
				if sub is not None:
					sub.disableSubtitles(previous[1].instance)
		except Exception as e:
			_jurnal("HbbTV subtitles: %s" % e.__class__.__name__)
		finally:
			try:
				try:
					previous[1].hide()
				finally:
					self.session.deleteDialog(previous[1])
			except Exception as e:
				_jurnal("HbbTV subtitle window: %s" % e.__class__.__name__)

	def av_dash(self, url):
		from Components.HdsDashChoices import Choices
		from Components.HdsHlsPublic import activ
		if activ():
			return Choices(url, prefer_hls=True)
		return Choices(url)

	def av_video(self):
		from enigma import iServiceInformation as I
		s = self._serviciu()
		info = s.info() if s is not None else None
		return (info.getInfo(I.sVideoWidth), info.getInfo(I.sVideoHeight)) if info is not None else (0, 0)

	def av_in_asteptare(self, ref):
		"""HBT2: filmul cu referinta data e cerut si inca nepornit (pluginurile care asculta schimbarea canalului nu au
		raspuns inca; vezi av_reda)."""
		c = getattr(self.session.nav, "_hdsChannelZapCerere", None)
		return bool(ref) and c is not None and c.toString() == ref

	def av_opreste(self):
		self.av_text_stop()
		previous = getattr(self, "_hbb_hls_public", None)
		if previous is not None:
			previous.close()
			self._hbb_hls_public = None
		self.session.nav.stopService()

	def av_software(self, ales):
		from Components import HdsFilmRedare, HdsSoftwareVideo
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		service = self._serviciu()
		info = service and service.info()
		if ref is None or info is None:
			return False
		verdict = HdsFilmRedare.verdictDinInfo(info, ref.getPath(), canal=True)
		return HdsSoftwareVideo.propose(self.session, ref, info, verdict, on_choice=ales)

	def av_pozitie(self):
		"""(pozitia, lungimea) filmului redat, in ms (lungimea 0 cand nu se stie, de pilda un flux viu), sau None."""
		s = self._serviciu()
		seek = s.seek() if s is not None else None
		if seek is None:
			return None
		p, l = seek.getPlayPosition(), seek.getLength()
		if not p or p[0]:
			return None
		lung = l[1] // 90 if l and not l[0] and l[1] > 0 else 0
		return max(0, int(p[1] // 90)), max(0, int(lung))

	def av_pauza(self, da):
		s = self._serviciu()
		p = s.pause() if s is not None else None
		if p is None:
			return False
		return (p.pause() if da else p.unpause()) == 0

	def av_cauta(self, ms):
		s = self._serviciu()
		seek = s.seek() if s is not None else None
		if seek is None or not seek.isCurrentlySeekable():
			return False
		return seek.seekTo(int(ms) * 90) == 0

	def av_bufer(self):
		"""Cat la suta din tampon e plin (evBuffering), sau None."""
		s = self._serviciu()
		st = s.streamed() if s is not None else None
		try:
			return int(st.getBufferCharge()[0]) if st is not None else None
		except Exception:
			return None

	def av_piste(self):
		"""Pistele de sunet ale filmului: [{index, limba, descriere, activa}]."""
		s = self._serviciu()
		a = s.audioTracks() if s is not None else None
		if a is None:
			return []
		rez, cur = [], a.getCurrentTrack()
		for i in range(min(a.getNumberOfTracks(), AV_PISTE_MAXIM)):
			info = a.getTrackInfo(i)
			rez.append({"index": i, "limba": info.getLanguage() or "", "descriere": info.getDescription() or "",
				"activa": i == cur})
		return rez

	def av_alege_pista(self, i):
		s = self._serviciu()
		a = s.audioTracks() if s is not None else None
		if a is None or not 0 <= i < a.getNumberOfTracks():
			return False
		return a.selectTrack(i) == 0

	def broadcast_componente(self):
		"""Read live service tracks only; omit metadata not exposed by the service API."""
		s = self._serviciu()
		if s is None:
			return None
		from enigma import iServiceInformation as I
		from Screens.InfoBar import InfoBar
		bara = InfoBar.instance
		info = s.info()
		def stiut(nume):
			cod = getattr(I, nume, None)
			v = info.getInfo(cod) if info is not None and cod is not None else -1
			return v if isinstance(v, int) and v >= 0 else None
		def limba(v):
			v = str(v or "").split("/")[0].lower()
			return v if re.fullmatch("[a-z]{3}", v) else "und"
		rez = []
		criptat = stiut("sIsCrypted")
		vpid = stiut("sVideoPID")
		if vpid is not None and 0 < vpid < 8191:
			p = {"id": "v", "type": 0, "pid": vpid, "active": True}
			vtype = stiut("sVideoType")
			if vtype in (0, 6):
				p["encoding"] = "video/mpeg"
			elif vtype in (1, 4, 7):
				p["encoding"] = "video/mp4"
			rez.append(p)
		a = s.audioTracks()
		if a is not None:
			cur = a.getCurrentTrack()
			formate = {"MPEG": "audio/mpeg", "AC3": "audio/ac3", "AC3+": "audio/eac3",
				"AAC": "audio/mp4", "AAC-HE": "audio/mp4", "DTS": "audio/vnd.dts", "DTS-HD": "audio/vnd.dts.hd"}
			for i in range(min(a.getNumberOfTracks(), AV_PISTE_MAXIM)):
				t = a.getTrackInfo(i)
				p = {"id": "a%d" % i, "type": 1, "language": limba(t.getLanguage()), "active": i == cur}
				pid = t.getPID()
				if 0 < pid < 8191:
					p["pid"] = pid
				codec = str(t.getDescription() or "").split(" ")[0]
				if codec in formate:
					p["encoding"] = formate[codec]
				rez.append(p)
		sub = s.subtitle()
		selectata = getattr(bara, "selected_subtitle", None) if bara is not None else None
		pornita = bool(getattr(bara, "subtitles_enabled", False))
		for i, t in enumerate((sub.getSubtitleList() if sub is not None else []) or []):
			if i >= AV_PISTE_MAXIM:
				break
			if len(t) < 5 or t[0] not in (0, 1):
				continue
			p = {"id": "s%d" % i, "type": 2, "language": limba(t[4]),
				"encoding": "DVB-SUBT" if t[0] == 0 else "EBU-SUBT",
				"active": pornita and bool(selectata) and tuple(selectata[:4]) == tuple(t[:4])}
			if 0 < t[1] < 8191:
				p["pid"] = t[1]
			rez.append(p)
		for p in rez:
			if criptat is not None:
				p["encrypted"] = bool(criptat)
		return rez if rez else None

	def av_evenimente(self):
		"""Evenimentele playerului: {"eof", "bufer", "info", "erori": {eveniment: cod}} (erorile: evUser+10/11/12/16)."""
		from enigma import iPlayableService as E
		u = getattr(E, "evUser", None)
		erori = dict((u + c, c) for c in (10, 11, 12, 16)) if u is not None else {}
		return {"eof": getattr(E, "evEOF", None), "bufer": getattr(E, "evBuffering", None),
			"info": getattr(E, "evUpdatedInfo", None), "erori": erori}

	def av_motiv(self):
		"""Felul motivului dat de player pentru filmul de acum (sUser+15, HdsFilmRedare.desparte: "fisier", "format"...),
		sau "" (HBL1: motivul filmului aplicatiei cazut inainte de prima imagine)."""
		try:
			from enigma import iServiceInformation
			from Components import HdsFilmRedare
			s = self.session.nav.getCurrentService()
			info = s and s.info()
			if info is None:
				return ""
			return HdsFilmRedare.desparte(info.getInfoString(iServiceInformation.sUser + 15))[0]
		except Exception as e:
			_jurnal("motivul filmului: %s" % e.__class__.__name__)
			return ""

	def hbbtv_pornit(self):
		"""Setarea principala „HbbTV” (config.plugins.hdsnavigator.hbbtv; HdsHbbtv.hbbtv_pornit)."""
		return _hbbtv().hbbtv_pornit()

	def autostart_pornit(self):
		"""Setarea „Pornirea automată a aplicațiilor HbbTV” (config.plugins.hdsnavigator.hbbtv_autostart)."""
		try:
			from Plugins.Extensions.HdsNavigator import setari as S
			return bool(S.initConfig().hbbtv_autostart.value)
		except Exception:
			return False

	def inregistrare_pornita(self):
		if self._inregistrari_sesiune is not self.session or self._inregistrari_nav is not self.session.nav:
			self._leagaInregistrari()
		return self._inregistrari_necunoscute or bool(self._inregistrari)

	def _leagaInregistrari(self):
		# Sesiunea noua nu mosteneste starea si callback-urile celei vechi.
		generatie = object()
		self._inregistrari_generatie = generatie
		if self._inregistrari_ceas is not None:
			self._inregistrari_ceas.stop()
			self._inregistrari_ceas = None
		if self._inregistrari_callback is not None:
			try:
				self._inregistrari_nav.record_event.remove(self._inregistrari_callback)
			except (AttributeError, ValueError):
				pass
		sesiune, nav = self.session, self.session.nav
		self._inregistrari_sesiune, self._inregistrari_nav = sesiune, nav
		self._inregistrari_callback = None
		self._inregistrari = set()
		self._inregistrari_necunoscute = True
		self._inregistrari_delta = None
		if nav is None:
			return

		def laInregistrare(serviciu, eveniment):
			if (self._inregistrari_generatie is generatie and self.session is sesiune and
					self.session.nav is nav):
				self._laInregistrare(serviciu, eveniment)

		self._inregistrari_callback = laInregistrare
		nav.record_event.append(laInregistrare)
		self._citesteInregistrari()

	def _citesteInregistrari(self):
		# Evenimentele reentrante se aplica DUPA instantaneul nativ, fara recitire.
		if self._inregistrari_nav is None or self._inregistrari_delta is not None:
			return
		generatie = self._inregistrari_generatie
		delta = {}
		self._inregistrari_delta = delta
		self._inregistrari_delta_eroare = False
		try:
			stare = set(s.getPtrString() for s in (self._inregistrari_nav.getRecordings() or ()))
			necunoscute = False
		except Exception:
			stare = set(self._inregistrari)
			necunoscute = True
		if self._inregistrari_generatie is not generatie:
			return
		if self._inregistrari_sesiune is not self.session or self._inregistrari_nav is not self.session.nav:
			self._leagaInregistrari()
			return
		for cheie, prezenta in delta.items():
			if prezenta:
				stare.add(cheie)
			else:
				stare.discard(cheie)
		self._inregistrari = stare
		self._inregistrari_necunoscute = necunoscute or self._inregistrari_delta_eroare
		self._inregistrari_delta = None
		if self._inregistrari_necunoscute:
			self._reiaInregistrari()
		elif self._inregistrari_ceas is not None:
			self._inregistrari_ceas.stop()
			self._inregistrari_ceas = None

	def _reiaInregistrari(self):
		# Numai dupa eroare: o recitire rara pe firul interfetei, nu la fiecare tic HbbTV.
		if self._inregistrari_ceas is None:
			generatie = self._inregistrari_generatie
			sesiune, nav = self._inregistrari_sesiune, self._inregistrari_nav

			def reia():
				if (self._inregistrari_ceas is ceas and self._inregistrari_generatie is generatie and self.session is sesiune and
						self.session.nav is nav and self._inregistrari_necunoscute):
					self._citesteInregistrari()

			ceas = self.ceas(reia)
			self._inregistrari_ceas = ceas
		self._inregistrari_ceas.start(5000, True)

	def _laInregistrare(self, serviciu, eveniment):
		# Navigation trimite numai serviciile reale. evEnd vine dupa scoaterea din lista;
		# celelalte evenimente vin cat serviciul inca ocupa tunerul, inclusiv dupa stop().
		if self._inregistrari is None:
			return
		try:
			from enigma import iRecordableService
			cheie = serviciu.getPtrString()
			if self._inregistrari_delta is not None:
				self._inregistrari_delta[cheie] = eveniment != iRecordableService.evEnd
				return
			if eveniment == iRecordableService.evEnd:
				self._inregistrari.discard(cheie)
			else:
				self._inregistrari.add(cheie)
			if self._inregistrari_necunoscute:
				self._citesteInregistrari()
		except Exception:
			self._inregistrari_necunoscute = True
			if self._inregistrari_delta is not None:
				self._inregistrari_delta_eroare = True
			else:
				self._reiaInregistrari()

	def utilizator(self):
		"""(nume, uid, gid) al utilizatorului fara root, sau None daca imaginea nu il are."""
		try:
			import pwd
			p = pwd.getpwnam(UTILIZATOR)
		except (ImportError, KeyError):
			return None
		return (UTILIZATOR, p.pw_uid, p.pw_gid) if p.pw_uid != 0 else None

	def dosare(self, utilizator=None, curata=True):
		"""Dosarul de date (cookie-urile si datele aplicatiilor, pe disc) si cache-ul (in memorie), facute la nevoie si
		date utilizatorului fara root, daca e. Cache-ul peste CACHE_MAXIM_KB se goleste (niciun navigator nu ruleaza
		acum: Controlor._porneste a verificat)."""
		if curata:
			curata_cache(DOSAR_CACHE)
		for d in (DOSAR_ACASA, DOSAR_DATE, DOSAR_CACHE):
			try:
				if not os.path.isdir(d):
					os.makedirs(d, 0o700)
				if utilizator is not None:
					os.chown(d, utilizator[1], utilizator[2])
			except OSError as e:
				_jurnal("dosarul %s: %s" % (d, e))
		return DOSAR_DATE, DOSAR_CACHE

	def datePornire(self):
		"""Numai citiri de sistem pe lucrator; cache-ul activ nu se sterge aici. HBQ0312A: tot aici se masoara datele
		aplicatiilor si, cu navigatorul oprit, WAL-urile mari se trec in baze; ce trebuie desprins asteapta UI-ul."""
		self._dateWalGeneratie = None
		try:
			self._datePeste = pregatesteDate(DOSAR_DATE)
		except Exception as e:
			_jurnal("datele aplicatiilor HbbTV nu s-au masurat: %s" % type(e).__name__)
			self._datePeste = None
		return self.utilizator(), curata_cache(DOSAR_CACHE, CACHE_MAXIM_KB, sterge=False)

	def dateOprire(self):
		"""Trece WAL-urile ramase dupa iesire, inclusiv cea fortata, fara lucru SQLite pe interfata."""
		from Tools.HdsFirScurt import FirScurt
		generatie = self._dateWalGeneratie = object()
		dosar = DOSAR_DATE

		def ocupat(cale):
			return self._dateWalGeneratie is not generatie or posesorViu(cale)

		def lucru():
			try:
				if not ocupat(dosar):
					treceWal(dosar, posesor=ocupat, maxim_kb=0)
			except Exception as e:
				_jurnal("WAL HbbTV dupa iesire: %s" % type(e).__name__)

		try:
			self._dateWalFir = FirScurt(lucru, nume="HdsHbbtvWal")
		except Exception as e:
			_jurnal("WAL HbbTV lucrator: %s" % type(e).__name__)

	def dosarePornire(self, utilizator, marime):
		"""Pe UI, dupa reverificarea navigatorului: desprinde cache-ul vechi atomic."""
		_cereStergereaCache()
		if marime > CACHE_MAXIM_KB and os.path.isdir(DOSAR_CACHE):
			with _cacheLacat:
				if len(_cacheDesprinse) >= 2:
					raise OSError('curatarea anterioara a cache-ului nu s-a terminat')
			import tempfile
			vechi = tempfile.mkdtemp(prefix='.hds-hbbtv-cache-', dir=os.path.dirname(DOSAR_CACHE))
			try:
				os.rmdir(vechi)
				os.replace(DOSAR_CACHE, vechi)
			except OSError:
				if os.path.isdir(vechi):
					os.rmdir(vechi)
				raise
			_cereStergereaCache(vechi)
		# HBQ0312A: datele peste plafon, alese pe lucrator; aici navigatorul tocmai a fost reverificat oprit
		peste, self._datePeste = getattr(self, "_datePeste", None), None
		if peste and peste[2]:
			try:
				desprindeDate(DOSAR_DATE, peste[2])
			except OSError as e:
				_jurnal("datele aplicatiilor HbbTV: %s" % type(e).__name__)
		return self.dosare(utilizator, curata=False)

	# ------------------------------------------------ starea pentru stratul H3

	def canal_curent(self):
		"""(referinta canalului redat ca text, numele lui) sau ("", "")."""
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None:
			return "", ""
		nume = ""
		try:
			from enigma import eServiceCenter
			info = eServiceCenter.getInstance().info(ref)
			nume = info.getName(ref) if info is not None else ""
		except Exception:
			pass
		return ref.toString(), (nume or "").replace("\x86", "").replace("\x87", "")

	def lista_canale(self, limita=LISTA_MAXIM):
		"""Canalele buchetului de acum din lista de canale ([(referinta, nume)]), fara dosare si marcaje."""
		rez = []
		try:
			from enigma import eServiceCenter
			from Screens.InfoBar import InfoBar
			sl = getattr(InfoBar.instance, "servicelist", None) if InfoBar.instance is not None else None
			root = sl.getRoot() if sl is not None else None
			lst = eServiceCenter.getInstance().list(root) if root is not None else None
			for ref, nume in (lst.getContent("SN", True) if lst is not None else None) or ():
				if parte_ref(ref) is not None:
					rez.append((ref, nume or ""))
					if len(rez) >= limita:
						break
		except Exception as e:
			_jurnal("lista canalelor: %s" % e)
		return rez

	def programe_canal(self):
		"""EIT acum si urmeaza pentru canalul redat."""
		rez = []
		try:
			service = self.session.nav.getCurrentService()
			info = service.info() if service is not None else None
			for i in (0, 1):
				ev = info.getEvent(i) if info is not None else None
				if ev is None:
					continue
				varsta = 0
				try:
					p = ev.getParentalData()
					r = p.getRating() if p is not None else 0
					varsta = r + 3 if 0 < r <= 0x0F else 0
				except Exception:
					pass
				rez.append({"nume": ev.getEventName() or "", "scurt": ev.getShortDescription() or "",
					"lung": ev.getExtendedDescription() or "", "inceput": int(ev.getBeginTime()),
					"durata": int(ev.getDuration()), "id": int(ev.getEventId()), "varsta": varsta})
		except Exception as e:
			_jurnal("EIT: %s" % e)
		return rez

	def config_hbbtv(self):
		limba, audio, sub, model, versiune = "ro_RO", (), (), "", ""
		try:
			from Components.Language import language
			limba = language.getLanguage() or limba
		except Exception:
			pass
		try:
			from Components import HdsPisteLimbi as PL
			audio, sub = PL.preferinteAudio(), PL.preferinteSubtitrare()
		except Exception:
			pass
		try:
			from Components.About import about
			model, versiune = about.getModel(), about.getImageVersionString()
		except Exception:
			pass
		livrare = ["DVB_S"]
		try:
			from Components.NimManager import nimmanager
			for tip, nume in (("DVB-C", "DVB_C"), ("DVB-T", "DVB_T")):
				if nimmanager.hasNimType(tip):
					livrare.append(nume)
		except Exception:
			pass
		return config_hbbtv(limba, audio, sub, model, versiune, self.memorie_libera_kb(), livrare)

	def zap_la(self, ref):
		"""Canalul cerut de aplicatie, prin lista de canale (ca ultimul canal si istoria sa ramana la zi) cand e in ea."""
		from enigma import eServiceReference
		r = eServiceReference(ref)
		try:
			from Screens.InfoBar import InfoBar
			sl = getattr(InfoBar.instance, "servicelist", None) if InfoBar.instance is not None else None
			if sl is not None:
				sl.setCurrentSelection(r)
				ales = sl.getCurrentSelection()
				if ales is not None and ales.toString() == r.toString():
					sl.zap()
					return True
		except Exception as e:
			_jurnal("zap prin lista: %s" % e)
		self.session.nav.playService(r)
		return True

	def zap_urmator(self, inainte=True):
		"""nextChannel/prevChannel: ca P+/P- in bara (canalul urmator/anterior din buchet)."""
		from Screens.InfoBar import InfoBar
		if InfoBar.instance is None:
			return False
		if inainte:
			InfoBar.instance.zapDown()
		else:
			InfoBar.instance.zapUp()
		return True

	# ------------------------------------------------ <video> HTML5: imprumutul decodorului (Components/HdsDecodorWeb.py)

	def _notificator(self, fd, functie):
		from enigma import eSocketNotifier
		n = eSocketNotifier(fd, 1)       # POLLIN
		n.callback.append(lambda *_: functie())
		return n

	def decodor_porneste(self, asculta):
		"""Serverul imprumutului -> calea socketului, sau None (imaginea fara hdsnav sau serverul nu porneste)."""
		self.decodor_opreste()
		u = self.utilizator()
		if u is None:
			return None
		from Components import HdsDecodorWeb as D
		if D.webkit_cu_video(numai_stiut=True) is False:
			return None                  # WebKit-ul fara video (sau fara /usr/bin/env): navigatorul porneste ca pana acum
		# None (cautarea de la pornire inca merge): serverul porneste; pe un WebKit fara video nu-l cere nimeni
		s = D.Server(asculta, self._notificator, u[1], u[2])
		cale = s.porneste()
		self._decodor = s if cale else None
		return cale

	def decodor_citeste_ramase(self):
		server = getattr(self, "_decodor", None)
		if server is not None:
			server.citeste_ramase()

	def decodor_cere_oprire(self):
		server = getattr(self, "_decodor", None)
		return server.cere_oprire() if server is not None else False

	def decodor_opreste(self):
		"""Serverul oprit, dispozitivele inapoi la root, procesele hdsnav ramase cu ele deschise oprite."""
		s, self._decodor = getattr(self, "_decodor", None), None
		if s is not None:
			s.opreste()
		from Components import HdsDecodorWeb as D
		u = self.utilizator()
		D.ia_inapoi(u[1] if u else None)

	def decodor_drept(self, da):
		u = self.utilizator()
		if u is None:
			return False
		from Components import HdsDecodorWeb as D
		if da:
			return D.da_drept(True, u[2])
		D.ia_inapoi(u[1])
		return True

	def decodor_memorie_ok(self):
		"""Pe placile HiSilicon cu showiframe (lib/dvb/hdspazavideo.h): False numai cand vmallocinfo arata ca lipseste
		maparea memoriei ES (prima scriere in video0/audio0 ar fi un Oops). Pe celelalte placi: True."""
		if not os.path.isdir("/proc/hisi/msp"):        # HdsEcranNegru.HISI_DIR: nu e HiSilicon
			return True
		from Components import HdsPlatforma, HdsMemorieDriver
		if not HdsPlatforma.cuMemorieEs() or HdsPlatforma.familiaLibreader():
			return True               # familia libreader (SF8008 si celelalte) n-are maparea lui showiframe Dinobot
		return HdsMemorieDriver.mapareEs() != 0

	def decodor_cu_imagine(self):
		"""AS136: decodorul are cadre? True/False sau None (nod necitibil); vezi decodor_cu_imagine de mai sus."""
		return decodor_cu_imagine()

	def decodor_la_pornire(self):
		"""La pornirea enigma2 (dupa o cadere a interfetei): video0/audio0 inapoi la root; WebKit-ul cu video se cauta pe
		un fir separat (~0,9 s), ca la prima aplicatie raspunsul sa fie gata."""
		from Components import HdsDecodorWeb as D
		u = self.utilizator()
		D.recupereazaLaPornire(u[1] if u else None)

	def decodor_pregatit(self):
		from Components import HdsDecodorWeb as D
		return D.recuperareGata()

	def opreste_serviciu(self):
		"""video/broadcast stop(), setChannel(null), o aplicatie independenta de canal: canalul se opreste. -> referinta."""
		ref = self.ref_curent()
		if ref:
			self.session.nav.stopService()
		return ref

	def porneste_serviciu(self, ref):
		from enigma import eServiceReference
		self.session.nav.playService(eServiceReference(ref))

	def mesaj(self, text):
		from Screens.MessageBox import MessageBox
		try:
			self.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=6)
		except Exception as e:
			_jurnal("mesaj: %s; queued after the current dialog" % e.__class__.__name__)
			try:
				from Tools import Notifications
				Notifications.AddPopup(text, MessageBox.TYPE_INFO, 6, id="hds-hbbtv-status")
			except Exception as pending:
				_jurnal("queued HbbTV message: %s" % pending.__class__.__name__)

	def arata_incarcare(self, da, text=None):
		"""Fereastra mica "se porneste aplicatia" (nemodala: bara si tastele ei raman active); text: altul
		(caruselul care se incarca), None = cel obisnuit."""
		if da:
			if getattr(self, "_incarcare", None) is None:
				self._incarcare = self.session.instantiateDialog(_ecrane()[0])
			try:
				self._incarcare["text"].setText(text or (_("HbbTV: se pornește aplicația canalului...") + "\n" +
					_("EXIT: renunță")))
			except Exception as e:
				_jurnal("fereastra mica: %s" % e)
			self._incarcare.show()
		elif getattr(self, "_incarcare", None) is not None:
			d, self._incarcare = self._incarcare, None
			d.hide()
			self.session.deleteDialog(d)

	def text_incarcare(self, text):
		"""Fereastra mica cu textul dat (caruselul care se incarca)."""
		self.arata_incarcare(True, text)

	def carusel(self, aplicatie, ref):
		"""Sesiunea caruselului aplicatiei pe canalul redat (Components/HdsCaruselServer.SesiuneCarusel, nepornita):
		demux-ul si PID-ul PMT ale serviciului redat (HdsAnalizaFlux.parametri), onid/tsid/sid din referinta."""
		from Components import HdsAnalizaFlux as AF
		r = parte_ref(ref)
		if r is None:
			return None
		p = AF.parametri(self.session.nav.getCurrentService(), ref)
		return _server().SesiuneCarusel(p.get("demux"), p.get("pmt_pid"), r["onid"], r["tsid"], r["sid"], aplicatie)

	def redeseneaza(self):
		"""Dupa ce enigma2 a luat inapoi fb0: o fereastra transparenta pe tot ecranul, aratata si ascunsa dupa CURAT_MS
		(doua desenari, deci amandoua paginile ecranului), ca nimic din pagina sa nu ramana pe ecran. O fereastra de
		la o redesenare de dinainte, inca aratata, se ascunde intai."""
		if getattr(self, "_curat", (None, None))[0] is not None:
			self._curat[1].stop()
			self._dupaCurat()
		try:
			d = self.session.instantiateDialog(_ecrane()[1])
			d.show()
		except Exception as e:
			_jurnal("redesenare: %s" % e)
			return
		# ceasul si fereastra raman tinute aici pana la ascundere (un eTimer fara referinta s-ar sterge inainte)
		self._curat = (d, self.ceas(self._dupaCurat))
		self._curat[1].start(CURAT_MS, True)

	def _dupaCurat(self):
		d = getattr(self, "_curat", (None, None))[0]
		try:
			if d is not None:
				d.hide()
				self.session.deleteDialog(d)
		except Exception as e:
			_jurnal("redesenare: %s" % e)
		self._curat = (None, None)


_ECRANE = []


def _ecrane():
	"""Ferestrele (facute o data, la prima folosire): HdsHbbtvIncarcare (mica, sus in dreapta) si HdsHbbtvCurat
	(transparenta, pe tot ecranul). Skinul le poate da; altfel cele de aici, dupa marimea ecranului."""
	if _ECRANE:
		return _ECRANE
	from enigma import getDesktop
	from Screens.Screen import Screen
	from Components.Label import Label
	s = getDesktop(0).size()
	latime, inaltime = s.width(), s.height()
	k = latime / 1920.0
	lw, lh = int(820 * k), int(140 * k)

	class HdsHbbtvIncarcare(Screen):
		skin = """<screen name="HdsHbbtvIncarcare" position="%d,%d" size="%d,%d" backgroundColor="#20101820" flags="wfNoBorder">
			<widget name="text" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00f0f0f0" transparent="1" valign="center" />
		</screen>""" % (latime - lw - int(60 * k), int(50 * k), lw, lh, int(20 * k), int(10 * k), lw - int(40 * k),
			lh - int(20 * k), int(28 * k))

		def __init__(self, session):
			Screen.__init__(self, session)
			self["text"] = Label(_("HbbTV: se pornește aplicația canalului...") + "\n" + _("EXIT: renunță"))

	class HdsHbbtvCurat(Screen):
		skin = """<screen name="HdsHbbtvCurat" position="0,0" size="%d,%d" backgroundColor="#ff000000" flags="wfNoBorder" />""" % (
			latime, inaltime)

	_ECRANE[:] = [HdsHbbtvIncarcare, HdsHbbtvCurat]
	return _ECRANE


def _intreg(text, implicit=None):
	try:
		return int(text)
	except (TypeError, ValueError):
		return implicit


class Controlor(object):
	"""Aplicatia HbbTV pornita la ROSU (una singura). Este si ascultatorul navigatorului (lansator.Ascultator)."""

	def __init__(self, mediu):
		self.m = mediu
		self.nav = None
		self.ref = ""
		self.autostart = False
		self.aratat = False
		self._taste = False
		self._mesaj = None
		self._ceas = mediu.ceas(self._verifica)
		self._recuperareCeruta = None
		self._ceas_recuperare = mediu.ceas(self._verificaRecuperare)
		self._ceas_rosu = mediu.ceas(self._trimiteRosu)
		self._ceas_rosu_urma = mediu.ceas(self._urmaresteRosu)   # ROSU-ul urmarit, la ROSU_PAS_MS
		self._ceas_arata = mediu.ceas(self._termenArata)
		self._ceas_automat = mediu.ceas(self._verificaAutomat)
		# ROSU apasat inainte de AIT-ul canalului (ait_in_asteptare): {"ref", "la", "bara"} cat se asteapta; canalele pe care
		# AIT-ul n-a venit in ROSU_ASTEAPTA_AIT_MS (acolo tasta nu se mai tine pana cand AIT-ul lor e citit o data)
		self._rosu_ait = None
		self._ait_lipsa = set()
		self._ceas_rosu_ait = mediu.ceas(self._verificaRosuAit)
		self._rosu_dupa_oprire = None
		self._ceas_rosu_oprire = mediu.ceas(self._verificaRosuDupaOprire)
		self._ev_canal = mediu.evenimente()
		self._ev_ait, self._ev_eit = self._din_mediu("evenimente_info", ((), ()))
		self._video_pus = None            # fereastra video scrisa de noi (720x576); None = ecran intreg
		self._automat_refuzat = None      # canalul pe care pornirea automata nu se mai incearca (pana la urmatorul zap)
		self._ascultare_automata = False
		self._desen_procesor = False      # GL a cazut o data: urmatoarele aplicatii pornesc direct pe procesor
		# motivul: cercetarea pe firul ei, mesajul care o asteapta, ultimul motiv (web)
		self._diag = None
		self._motiv_asteapta = None
		self._ceas_motiv = mediu.ceas(self._verificaMotiv)
		self._ultima = None
		# caruselul (aplicatia numai prin DSM-CC): sesiunea tine cat se incarca si cat ruleaza aplicatia (nu e in _gol)
		self._car = None
		self._car_asteapta = None      # {"rez", "ref", "inceput"} cat se asteapta fisierul de pornire
		self._pregatirePornire = None
		self._car_text = None
		self._ceas_carusel = mediu.ceas(self._verificaCarusel)
		# filmele aplicatiilor (obiectul A/V): ceasul pozitiei si evenimentele playerului
		self._ceas_av = mediu.ceas(self._avPas)
		self._av_ev = self._din_mediu("av_evenimente", {}) or {}
		self._ceas_anunt = mediu.ceas(self._anuntFilm)   # HBL1: motivul filmului cazut, in pagina, dupa ANUNT_FILM_MS
		self._ceas_incarca = mediu.ceas(self._filmSeIncarca)   # AS136: se incarca filmul, cat decodorul n-are imagine
		self._film_anunturi = 0
		self._gol()

	def _gol(self):
		"""Starea stratului H3 (aplicatia, masca, canalul oprit de ea, zap-ul cerut de ea)."""
		self.strat = False             # stratul JS e in pagina ("HBBTV strat 1")
		self._bc_stare = None
		self.masca = None              # masca Keyset (None: fara strat, tastele ca in H2)
		self.pornita = False           # prima pagina a venit
		self._refuz_decodor_spus = None  # HBW1: ultimul refuz al decodorului scris in jurnal (_refuzDecodor)
		self._asteapta_arata = False   # prima pagina a venit ascunsa, se asteapta show()
		self._arata_cerut = False      # show() venit inainte de prima pagina sau cat bara nu era libera
		self._rosu_in_asteptare = False
		self._rosu_de_trimis = False    # AUTOSTART: VK_RED inca de trimis (o data)
		self._aratata_vreodata = False  # a chemat show() macar o data (altfel, ascunsa, primeste numai culorile)
		self.aplicatie = None          # (org, id) din AIT; None la o aplicatie independenta pornita din http
		self.legata = True             # legata de canal (broadcast-related)
		self.serviciu_oprit = None     # referinta canalului oprit de aplicatie
		self._zap = None               # zap cerut de aplicatie, in asteptarea AIT-ului canalului nou
		self._ignora_pana = 0
		self.fereastra = None          # pozitia si marimea video/broadcast (puncte CSS 1280x720)
		self.ecran_intreg = False
		self._inchidere = False        # inchide() cerut: imaginea pe tot ecranul, inainte de golirea stratului
		self.video_legat = False       # video/broadcast legat de canal (bindToCurrentChannel / setChannel), fara release
		self.fundal = False            # pornita automat, inca nevazuta (fara taste, fara ecran, show() tinut minte)
		self._zap_om = None            # zap facut de om cu aplicatia pastrata, in asteptarea AIT-ului canalului nou
		self._programe = None
		self._ccid = {}
		self._url = ""                 # adresa de pornire (pentru incarcarea din nou fara VK_RED)
		self._tasta_pornire, self._masca_tasta = KEY_RED, MASCA_RED   # tasta de pornire trimisa de receptor (tasta_pornire)
		self._rosu_trimis_la = None    # cand a plecat VK_RED trimis de receptor (nu de om)
		self._aplicatie_noua_la = None # cand a pornit createApplication() o aplicatie noua, pana la documentul ei
		self._reluata = False         # incarcata din nou fara VK_RED (o singura data)
		self._rosu_urmarit = None      # VK_RED trimis de receptor, urmarit pe ecran: {gol, semn, pasi, vazut}
		self._agent = ""               # partea HbbTV a User-Agent-ului aplicatiei de acum
		self._profil = None            # profilul (HdsHbbtvAplicatii.alege_agent), sau None
		self._cheie_trad = None        # cheia pornirii pentru traducerea textelor (traducere_hbbtv_web.py)
		self._av = None                # filmul pornit de aplicatie (obiectul A/V), vezi _avPorneste
		self._av_fereastra = None      # pozitia si marimea obiectului A/V (puncte CSS 1280x720)
		self._av_ecran_intreg = False
		self._av_piste = None          # ultimele piste de sunet trimise paginii
		# <video> HTML5 (HVA-075): decodorul dat cu imprumut lui WebKit, vezi laDecodorCere
		self._decodor_imprumutat = False
		self._dec_fereastra = None     # dreptunghiul elementului <video> (puncte CSS 1280x720)
		self._canal_dupa_decodor = False  # release() venit cat <video> tinea decodorul: canalul porneste la "gata"
		self._anunt_film = None        # HBL1: {"cheie", "url"} motivul filmului cazut inainte de prima imagine, de anuntat
		self._anuntate = set()         # adresele filmelor al caror motiv s-a anuntat (o data pe adresa, cat tine aplicatia)

	def _din_mediu(self, nume, implicit, *argumente):
		"""O metoda a Mediului care poate lipsi (Mediile de proba din H2 nu au partea H3)."""
		f = getattr(self.m, nume, None)
		if f is None:
			return implicit
		try:
			return f(*argumente)
		except Exception as e:
			_jurnal("%s: %s" % (nume, e))
			return implicit

	def _timp(self):
		return self._din_mediu("timp", time.time())

	def _agentPentru(self, url):
		"""(partea HbbTV a User-Agent-ului, profilul sau None); Mediile de proba vechi: agentul receptorului."""
		r = self._din_mediu("agent_pentru", None, url)
		if isinstance(r, tuple) and len(r) == 2 and r[0]:
			return r[0], r[1]
		return self.m.agent(), None

	def _config(self):
		"""Configuration/LocalSystem pentru pagina (cu valorile profilului, daca e)."""
		c = self._din_mediu("config_hbbtv", {})
		c = _aplicatii().config_cu_profil(c, self._profil) if self._profil else c
		info = self._infoCarusel()
		c = dict(c, broadcast=self._broadcast())
		return dict(c, carusel=info) if info else c

	def _configPagina(self):
		"""_config, cu "traducere" ({port, cheie}) cand "Tradu HbbTV" e pornita; numai pentru stdin (_trimite)"""
		c = self._config()
		t = traducere_pagina(self._cheie_trad)
		return dict(c, traducere=t) if t else c

	def _laTraducere(self, element=None):
		"""o setare a traducerii s-a schimbat (Components/HdsTraducereTexte.ascultaSchimbarile): config din nou"""
		if self.nav is not None and self.strat:
			self._trimite("config")

	# ------------------------------------------------ ROSU

	def pornesteAdresa(self, adresa, ecran):
		"""Aplicatie ceruta de un plugin prin URL, pe acelasi motor HbbTV al imaginii."""
		from urllib.parse import urlsplit
		import weakref
		if not isinstance(adresa, str) or not adresa or len(adresa) > 8192 or any(ord(c) < 32 for c in adresa):
			self.m.mesaj(_("Adresa aplicației HbbTV nu este validă."))
			return None
		try:
			url = urlsplit(adresa)
			buna = url.scheme.lower() in ("http", "https") and bool(url.hostname) and url.port != 0
		except ValueError:
			buna = False
		if not buna:
			self.m.mesaj(_("Adresa aplicației HbbTV nu este validă."))
			return None
		if not self._din_mediu("hbbtv_pornit", True):
			self.m.mesaj(_("HbbTV este oprit din setările navigatorului."))
			return None
		if self._din_mediu("in_standby", False):
			return None
		if self.nav is not None or self._car_asteapta is not None or self._rosu_ait is not None or self.m.lansator().activ() is not None:
			self.m.mesaj(_("Navigatorul web e deschis. Închide-l, apoi deschide din nou aplicația."))
			return None
		if self.m.in_timeshift():
			self.m.mesaj(text_mesaj(TIMESHIFT, _))
			return None
		motiv = self._pazaRosu()
		if motiv:
			self.m.mesaj(text_mesaj(motiv, _))
			return None
		self.m._cadru_extern = weakref.ref(ecran)
		try:
			self._porneste(adresa, {"autostart": False}, self._din_mediu("ref_curent", ""))
		except Exception:
			if self.nav is not None:
				self.inchide(motiv="pornire externa esuata")
			else:
				self.laOprit("pornire")
			raise
		return self.nav

	def rosu(self, bara=None):
		"""Tasta ROSIE pe televizorul live: 1 daca a facut ceva (porneste, arata aplicatia pornita automat sau spune de ce
		nu), 0 altfel. Cu HbbTV oprit din setari: 0 (tasta merge mai departe, nimic nu porneste)."""
		if not self._din_mediu("hbbtv_pornit", True):
			return 0
		if self._pregatirePornire is not None:
			return 1
		if self._car_asteapta is not None:
			return 1                               # aplicatia se incarca deja din carusel
		if self._rosu_ait is not None:
			return 1                               # ROSU tinut minte pana vine AIT-ul canalului
		if self.nav is not None:
			if self._inchidere:
				if self._rosu_dupa_oprire is None:
					ref = self._din_mediu("ref_curent", "")
					if ref:
						self._rosu_dupa_oprire = {"ref": ref, "la": self._timp(), "bara": bara}
						self._ceas_rosu_oprire.start(ROSU_AIT_PAS_MS, False)
						_jurnal("ROSU asteapta inchiderea navigatorului anterior")
			elif self.fundal:
				self._dezvaluie()
			elif self.strat and self.pornita and not self.aratat and not self._asteapta_arata:
				# aplicatia ascunsa (nu s-a aratat sau a chemat hide()) cu masca fara ROSU: ROSU-ul omului tot la ea
				self._rosu_trimis_la = None
				self.nav.tasta(KEY_RED, 1)
				self.nav.tasta(KEY_RED, 0)
			return 1
		try:
			rez, ref = self.m.rezumat_canal()
		except Exception as e:
			_jurnal("AIT-ul canalului: %s" % e)
			return 0
		if self._asteaptaAit(rez, ref, bara):
			return 1
		fel, url = hotarare_rosu(rez, self.m.in_timeshift(bara))
		if fel == NIMIC:
			return 0
		if fel in (PORNESTE, CARUSEL):
			fel = self._pazaRosu() or fel
		if fel == CARUSEL:
			fel = self._pornesteCarusel(rez, ref)
			if fel is None:
				return 1                           # caruselul se incarca; navigatorul porneste din _verificaCarusel
		if fel != PORNESTE:
			_jurnal("ROSU: %s" % fel)
			self.m.mesaj(text_mesaj(fel, _))
			if fel == CARUSEL or fel.startswith("carusel-"):
				self._noteazaUltima(fel, TEXTE[fel])
			return 1
		self._porneste(url, rez, ref)
		return 1

	def _asteaptaAit(self, rez, ref, bara):
		"""ROSU apasat cat AIT-ul canalului redat nu e citit inca (ait_in_asteptare): tasta e tinuta minte si
		_verificaRosuAit porneste aplicatia cand vine AIT-ul. False (ca inainte) in timeshift si pe canalul pe care AIT-ul
		nu a venit data trecuta in ROSU_ASTEAPTA_AIT_MS (pana il citeste o data)."""
		if not ait_in_asteptare(rez):
			self._ait_lipsa.discard(ref)           # AIT-ul a venit pana la urma: data viitoare tasta se tine din nou
			return False
		if not ref or ref in self._ait_lipsa or self.m.in_timeshift(bara):
			return False
		self._rosu_ait = {"ref": ref, "la": self._timp(), "bara": bara}
		_jurnal("ROSU inainte de AIT-ul canalului (PID %s): tinut minte" % rez.get("pid"))
		self._ceas_rosu_ait.start(ROSU_AIT_PAS_MS, False)
		return True

	def _verificaRosuAit(self):
		"""La ROSU_AIT_PAS_MS cat ROSU e tinut minte: AIT-ul citit -> rosu() din nou (porneste aplicatia, sau o arata pe
		cea pornita automat); alt canal, standby, HbbTV oprit sau alta fereastra deschisa peste bara (omul a apasat intre
		timp MENU, OK...) -> renunta; ROSU_ASTEAPTA_AIT_MS trecut fara AIT -> renunta, iar pe acest canal tasta nu se mai
		tine pana cand AIT-ul lui e citit o data."""
		w = self._rosu_ait
		if w is None:
			self._ceas_rosu_ait.stop()
			return
		motiv = None
		if self._din_mediu("ref_curent", w["ref"]) != w["ref"]:
			motiv = "canalul schimbat"
		elif self._din_mediu("in_standby", False):
			motiv = "standby"
		elif not self._din_mediu("hbbtv_pornit", True):
			motiv = "HbbTV oprit din setari"
		elif not self._din_mediu("bara_libera", True):
			motiv = "alta fereastra peste bara"
		rez = None
		if motiv is None:
			try:
				rez = self.m.rezumat_canal()[0]
			except Exception as e:
				_jurnal("AIT-ul canalului: %s" % e)
				motiv = "eroare"
		trecut = self._timp() - w["la"]
		if motiv is None and ait_in_asteptare(rez):
			if trecut * 1000 < ROSU_ASTEAPTA_AIT_MS:
				return
			self._ait_lipsa.add(w["ref"])
			motiv = "AIT-ul nu a venit in %d s" % (ROSU_ASTEAPTA_AIT_MS // 1000)
		self._ceas_rosu_ait.stop()
		self._rosu_ait = None
		if motiv is not None:
			_jurnal("ROSU tinut minte: renuntat (%s)" % motiv)
			if w["ref"] in self._ait_lipsa and motiv.startswith("AIT-ul"):
				# HBL1: PMT-ul (citit, deci semnalul vine) anunta aplicatia, dar AIT-ul nu vine; omul afla de ce
				self.m.mesaj(text_mesaj("ait-lipsa", _))
				self._noteazaUltima("ait-lipsa", TEXTE["ait-lipsa"])
			return
		_jurnal("AIT-ul canalului citit dupa %.1f s: ROSU-ul tinut minte merge mai departe" % trecut)
		self.rosu(w["bara"])

	def _anuleazaRosuDupaOprire(self):
		self._ceas_rosu_oprire.stop()
		self._rosu_dupa_oprire = None

	def _verificaRosuDupaOprire(self):
		"""O singura apasare, cel mult patru secunde; porneste numai dupa eliberarea navigatorului vechi."""
		w = self._rosu_dupa_oprire
		if w is None:
			self._ceas_rosu_oprire.stop()
			return
		motiv = None
		if self._din_mediu("ref_curent", "") != w["ref"]:
			motiv = "canalul schimbat"
		elif self._din_mediu("in_standby", False) or self._din_mediu("in_timeshift", False):
			motiv = "standby sau timeshift"
		elif not self._din_mediu("hbbtv_pornit", True):
			motiv = "HbbTV oprit din setari"
		elif not self._din_mediu("bara_libera", True):
			motiv = "alta fereastra peste bara"
		elif not 0 <= self._timp() - w["la"] < 4:
			motiv = "termenul inchiderii depasit"
		if motiv is None and self.nav is not None and self._inchidere:
			return
		self._anuleazaRosuDupaOprire()
		if motiv is not None:
			_jurnal("ROSU dupa inchidere: renuntat (%s)" % motiv)
			return
		self.rosu(w["bara"])

	def _pazaRosu(self):
		"""ROSU apasat de om: inregistrarea care ruleaza sau memoria prea putina opresc pornirea cu un mesaj
		limpede (timeshift-ul il spune hotarare_rosu). None: se poate porni."""
		if OPRESTE_LA_INREGISTRARE and self._din_mediu("inregistrare_pornita", False):
			return "inregistrare"
		self._memoriePutina()
		return None

	def _memoriePutina(self):
		"""NAV10: sub MEMORIE_ROSU_KB (cu swap) aplicatia porneste oricum; numai anuntul pentru stick."""
		if pePC():
			return
		mem = self._din_mediu("memorie_cu_swap_kb", None)
		if mem is None:
			mem = self._din_mediu("memorie_libera_kb", None)
		if isinstance(mem, int) and mem < MEMORIE_ROSU_KB:
			_jurnal("memorie %d kB (cu swap), sub pragul de pornire: porneste oricum" % mem)
			self._din_mediu("anunta_memorie_putina", None)

	# ------------------------------------------------ caruselul DSM-CC

	def _infoCarusel(self):
		""""carusel" pentru configurarea paginii (HdsCaruselServer.SesiuneCarusel.info), sau None."""
		car = getattr(self, "_car", None)
		if car is None:
			return None
		try:
			return car.info()
		except Exception as e:
			_jurnal("caruselul: %s" % e)
			return None

	def _pornesteCarusel(self, rez, ref):
		"""ROSU pe o aplicatie numai prin carusel: sesiunea caruselului porneste (cititorul si serverul), fereastra mica
		spune ca se incarca, EXIT si zap-ul renunta; _verificaCarusel porneste navigatorul. -> None cand a pornit, altfel
		cheia mesajului (CARUSEL: caruselul e pe alt serviciu sau aplicatia nu are transport prin carusel)."""
		if self.m.lansator().activ() is not None:
			return "ocupat"
		a = rez.get("aleasa") or {}
		t = ([x for x in a.get("transporturi") or () if x.get("protocol") == _hbbtv().PROTOCOL_CARUSEL] or [None])[0]
		if t is None or t.get("la_distanta"):
			return CARUSEL
		car = self._din_mediu("carusel", None, a, ref)
		if car is None:
			return "carusel-eroare"
		try:
			car.porneste()
		except Exception as e:
			_jurnal("caruselul nu a pornit: %s" % e)
			return "carusel-eroare"
		self._car = car
		self._car_asteapta = {"rez": rez, "ref": ref, "inceput": self._timp()}
		self._car_text = None
		_jurnal("ROSU: aplicatia se incarca din carusel")
		self._legaTaste(True)                  # EXIT renunta
		self.m.asculta_nav(self._evenimentCanal, True)
		self._textCarusel({})
		self._ceas_carusel.start(CARUSEL_PAS_MS, False)
		return None

	def _textCarusel(self, st):
		text = text_carusel(st.get("module_gata"), st.get("module"), _)
		if text != self._car_text:
			self._car_text = text
			self._din_mediu("text_incarcare", None, text)

	def _verificaCarusel(self):
		"""La CARUSEL_PAS_MS cat se incarca aplicatia din carusel (firul enigma2): textul cu partile venite; fisierul de
		pornire gata -> navigatorul; altfel, la ce nu merge, un mesaj si caruselul se opreste."""
		w = self._car_asteapta
		if w is None or self._car is None:
			self._ceas_carusel.stop()
			return
		try:
			r = self._pasCarusel(w)
		except Exception as e:
			_jurnal("caruselul: %s" % e)
			r = ("carusel-eroare", "eroare")
		if r is None:
			return
		self._ceas_carusel.stop()
		if r != PORNESTE:
			self._anuleazaCarusel(r[0], r[1])
			return
		if self.m.lansator().activ() is not None:
			self._anuleazaCarusel("ocupat", "alt navigator deschis")
			return
		self._car_asteapta = None
		_jurnal("caruselul are pornirea (%.1f s); navigatorul porneste" % (self._timp() - w["inceput"]))
		self._porneste(self._car.adresa(), w["rez"], w["ref"])

	def _pasCarusel(self, w):
		"""Un pas al asteptarii: None (se asteapta), PORNESTE, sau (cheia mesajului sau None, motivul din jurnal)."""
		if self._din_mediu("ref_curent", w["ref"]) != w["ref"]:
			return None, "canalul schimbat"
		if self._din_mediu("in_standby", False) or self._din_mediu("in_timeshift", False):
			return None, "standby sau timeshift"
		if not self._din_mediu("hbbtv_pornit", True):
			return None, "HbbTV oprit din setari"
		if OPRESTE_LA_INREGISTRARE and self._din_mediu("inregistrare_pornita", False):
			return "inregistrare", "inregistrare"
		st = self._car.stare() or {}
		trecut = self._timp() - w["inceput"]
		nu_vine = "carusel-semnal" if st.get("sectiuni") else "carusel-criptat"
		if st.get("faza") == "eroare":
			return "carusel-eroare", "eroare la citire"
		if st.get("prea_mare"):
			return "carusel-prea-mare", "prea mare"
		if st.get("faza") == "fara_carusel":
			if st.get("motiv") in ("pmt", "pista"):
				return "carusel-eroare", "fara " + st.get("motiv")
			return nu_vine, "fara DSI"
		if st.get("pornire") and (st.get("complet") or trecut >= TERMEN_CARUSEL_S):
			return PORNESTE
		if st.get("complet"):
			return "carusel-fara-pornire", "fara fisierul de pornire"
		if trecut >= TERMEN_CARUSEL_S:
			return nu_vine, "termen"
		self._textCarusel(st)
		return None

	def _anuleazaCarusel(self, mesaj=None, motiv=""):
		"""Incarcarea din carusel se opreste inainte de navigator: sesiunea (cititorul, serverul, dosarul), tastele,
		ascultarea canalului, fereastra mica; mesajul (cheie din TEXTE) se arata si ramane pentru web."""
		self._ceas_carusel.stop()
		self._car_asteapta = None
		self._opresteCarusel()
		if self.nav is None:
			self._legaTaste(False)
			self.m.asculta_nav(self._evenimentCanal, False)
			self.m.arata_incarcare(False)
		_jurnal("caruselul oprit inainte de pornire (%s)" % (motiv or mesaj or "-"))
		if mesaj:
			self.m.mesaj(text_mesaj(mesaj, _))
			self._noteazaUltima(mesaj, TEXTE.get(mesaj, ""))

	def _opresteCarusel(self):
		car, self._car = self._car, None
		self._car_text = None
		if car is not None:
			try:
				car.opreste()
			except Exception as e:
				_jurnal("oprirea caruselului: %s" % e)

	def _anuleazaPregatirea(self):
		stare, self._pregatirePornire = self._pregatirePornire, None
		if stare is not None:
			if stare.get('lucrare') is not None:
				stare['lucrare'].opreste()
			self.m.asculta_nav(self._evenimentCanal, False)
			self._legaTaste(False)
			self.m.arata_incarcare(False)

	def _porneste(self, url, rez, ref, automat=False):
		if not self._din_mediu("decodor_pregatit", True):
			self._recuperareCeruta = (url, rez, ref, automat, self._timp())
			self._ceas_recuperare.start(100, True)
			if not automat:
				self.m.arata_incarcare(True)
				self._legaTaste(True)
			return
		prepara = getattr(self.m, 'datePornire', None)
		if not callable(prepara):
			return self._pornestePregatit(url, rez, ref, automat)
		if self._pregatirePornire is not None:
			return
		if self.m.lansator().activ() is not None:
			return self._pornestePregatit(url, rez, ref, automat)
		from Components.HdsPazaModel import LucrareFundal
		stare = self._pregatirePornire = {}
		def gata(date, eroare):
			if self._pregatirePornire is not stare:
				return
			self._anuleazaPregatirea()
			if eroare:
				if not automat:
					self.m.mesaj(_("Nu am putut pregăti fișierele aplicației HbbTV. Încearcă din nou."))
				return
			if (self.m.lansator().activ() is not None or self._din_mediu('ref_curent', '') != ref or
					not self._din_mediu('hbbtv_pornit', True) or self._din_mediu('in_standby', False)):
				return
			try:
				u, marime = date
				dosare = self.m.dosarePornire(u, marime)
				self._pornestePregatit(url, rez, ref, automat, (u,) + tuple(dosare))
			except Exception as e:
				_jurnal('pregatirea HbbTV: %s' % type(e).__name__)
				if not automat:
					self.m.mesaj(_("Nu am putut pregăti fișierele aplicației HbbTV. Încearcă din nou."))
		try:
			if not automat:
				self._legaTaste(True)
				self.m.arata_incarcare(True)
			self.m.asculta_nav(self._evenimentCanal, True)
			stare['lucrare'] = LucrareFundal(prepara, gata)
		except Exception as e:
			gata(None, type(e).__name__)

	def _pornestePregatit(self, url, rez, ref, automat=False, pregatite=None):
		if not self._din_mediu("decodor_pregatit", True):
			self._recuperareCeruta = (url, rez, ref, automat, self._timp())
			self._ceas_recuperare.start(100, True)
			if not automat:
				self.m.arata_incarcare(True)
				self._legaTaste(True)
			return
		L = self.m.lansator()
		if L.activ() is not None:
			if not automat:
				self.m.mesaj(text_mesaj("ocupat", _))
			return
		if pregatite is None:
			utilizator = self.m.utilizator()
			date, cache = self.m.dosare(utilizator)
		else:
			utilizator, date, cache = pregatite
		self._gol()
		if self._motiv_asteapta is not None:
			self._motiv_asteapta["arata"] = False   # mesajul aplicatiei de dinainte nu mai apare peste cea noua
		self.fundal = bool(automat)
		self.ref = ref
		self._url = url
		self._cheie_trad = secrets.token_urlsafe(18)
		_asculta_traducerea(self)
		self._agent, self._profil = self._agentPentru(url)
		albastru = self._din_mediu("tasta_pornire", "rosu", url) == "albastru"
		self._tasta_pornire, self._masca_tasta = (KEY_BLUE, MASCA_BLUE) if albastru else (KEY_RED, MASCA_RED)
		self.autostart = bool(rez.get("autostart"))
		self.aratat = False
		self._mesaj = None
		a = rez.get("aleasa") or {}
		self.aplicatie = (a.get("org"), a.get("id")) if a else None
		self._nume = a.get("nume") or ""
		setari = dict(self.m.setari_navigator() or {})
		if self._desen_procesor:
			setari["desen"] = "procesor"   # GL a cazut la o aplicatie de dinainte (P1c h4-h6): direct pe procesor
		hbbtv = {"agent": self._agent, "utilizator": utilizator[0] if utilizator else ""}
		if setari.pop("hbbtv_clar", False):
			# "HbbTV clar": WebKit deseneaza la marimea intreaga, fara marirea la copiere; oprita, nimic nu se schimba
			# (lansatorul ramane la HBBTV_MARIRE_LA_COPIERE)
			hbbtv["marire_copiere"] = False
		cale_decodor = self._decodorPorneste()
		if cale_decodor:
			hbbtv["decodor"] = cale_decodor   # <video> pe placa (HVA-075): calea serverului, in mediul navigatorului
		self.nav = L.Navigator(self, L.MOD_HBBTV, url, setari=setari, dosar_date=date,
			dosar_cache=cache, hbbtv=hbbtv, stare_hbbtv=self._parti(lista=False))
		_jurnal("pornire (%s%s, prioritatea %s)" % ("AUTOSTART" if self.autostart else "PRESENT",
			", automata, ascunsa" if automat else "", a.get("prioritate", "-")))
		if not automat:
			self._legaTaste(True)   # pornita automat: telecomanda ramane toata a enigma2 pana la ROSU
		self.m.asculta_nav(self._evenimentCanal, True)
		self._ceas.start(VERIFICARE_MS, False)
		nav = self.nav
		if not nav.porneste() and self.nav is nav:
			# porneste() a refuzat fara laOprit (de exemplu alt navigator deschis intre timp)
			self.laOprit("pornire")

	def _verificaRecuperare(self):
		cerere = self._recuperareCeruta
		if cerere is None:
			return
		url, rez, ref, automat, inceput = cerere
		anulat = self._din_mediu("ref_curent", ref) != ref or not self._din_mediu("hbbtv_pornit", True)
		anulat = anulat or self._din_mediu("in_standby", False)
		gata = self._din_mediu("decodor_pregatit", True)
		termen = self._timp() - inceput >= 10.0
		if not anulat and not gata and not termen:
			self._ceas_recuperare.start(100, True)
			return
		self._recuperareCeruta = None
		if not automat:
			self.m.arata_incarcare(False)
			self._legaTaste(False)
		if anulat:
			return
		if not gata:
			_jurnal("decodorul nu a terminat recuperarea la pornire")
			if not automat:
				self.m.mesaj(text_mesaj("ocupat", _))
			return
		self._porneste(url, rez, ref, automat)

	# ------------------------------------------------ pornirea automata

	def porneste_ascultarea(self):
		"""O singura data, la pornirea enigma2 (porneste): evenimentele canalului redat pentru pornirea automata."""
		if not self._ascultare_automata:
			self._ascultare_automata = True
			self.m.asculta_nav(self._evenimentAutomat, True)

	def _evenimentAutomat(self, ev):
		# chemat din Navigation.dispatchEvent: nicio exceptie nu iese
		try:
			if ev in self._ev_canal:
				self._automat_refuzat = None   # canal nou: pornirea automata se incearca din nou
				self._ceas_automat.stop()
			elif ev in self._ev_ait:
				self._ceas_automat.start(AUTOMAT_DUPA_MS, True)
		except Exception as e:
			_jurnal("pornirea automata: %s" % e)

	def laSetareaHbbtv(self, pornita):
		"""Setarea principala „HbbTV” schimbata: oprita -> orice aplicatie HbbTV se inchide pe loc; pornita -> pornirea
		automata (daca e pornita si ea) se verifica pe canalul de acum."""
		if not pornita:
			self._anuleazaPregatirea()
			self._ceas_automat.stop()
			if self._car_asteapta is not None:
				self._anuleazaCarusel(motiv="HbbTV oprit din setari")
			if self.nav is not None:
				self.inchide(motiv="HbbTV oprit din setari")
		else:
			self._automat_refuzat = None
			self._ceas_automat.start(AUTOMAT_DUPA_MS, True)

	def laSetareaAutomata(self, pornita):
		"""Setarea schimbata (pe televizor sau din web): pornita -> verificarea pe canalul de acum; oprita -> aplicatia
		pornita automat si inca nevazuta se inchide."""
		if pornita:
			self._automat_refuzat = None
			self._ceas_automat.start(AUTOMAT_DUPA_MS, True)
		elif self.nav is not None and self.fundal:
			self.inchide(motiv="pornirea automata oprita din setari")

	def _paza(self):
		"""De ce nu poate porni (sau ramane) o aplicatie nevazuta: "standby", "timeshift", "inregistrare", "memorie", sau
		None. Pragul memoriei: MEMORIE_AUTOSTART_KB la pornire, MEMORIE_FUNDAL_KB cat ruleaza nevazuta."""
		if self._din_mediu("in_standby", False):
			return "standby"
		if self._din_mediu("in_timeshift", False):
			return "timeshift"
		if OPRESTE_LA_INREGISTRARE and self._din_mediu("inregistrare_pornita", False):
			return "inregistrare"
		mem = self._din_mediu("memorie_libera_kb", None)
		prag = MEMORIE_FUNDAL_KB if self.nav is not None else MEMORIE_AUTOSTART_KB
		if not pePC() and isinstance(mem, int) and mem < prag:
			return "memorie"
		return None

	def _verificaAutomat(self):
		"""Canalul redat are in AIT o aplicatie AUTOSTART cu adresa HTTP si setarea e pornita: porneste ascunsa."""
		try:
			if self._pregatirePornire is not None:
				return
			virtual = self._din_mediu("canal_virtual", False)
			if self.nav is not None or not (virtual or self._din_mediu("autostart_pornit", False)):
				return
			if not self._din_mediu("hbbtv_pornit", True):
				return
			if self.m.lansator().activ() is not None:
				return                          # navigatorul obisnuit sau interfata camului e deschisa
			rez, ref = self.m.rezumat_canal()
			if not ref or ref == self._automat_refuzat or not (rez or {}).get("autostart"):
				return
			fel, url = hotarare_rosu(rez, False)
			if fel != PORNESTE:
				return
			motiv = self._paza()
			if motiv:
				_jurnal("pornirea automata nu se face (%s)" % motiv)
				return
			if virtual:
				self._automat_refuzat = ref  # one visible launch per zap; EXIT keeps the application closed
			self._porneste(url, rez, ref, automat=not virtual)
		except Exception as e:
			_jurnal("pornirea automata: %s" % e)

	def _vizibil(self, da):
		f = getattr(self.nav, "vizibil", None) if self.nav is not None else None
		if f is not None:
			f(da)

	def _dezvaluie(self):
		"""ROSU pe o aplicatie pornita automat: se arata pe loc (daca a chemat show()) si primeste VK_RED; de aici e ca o
		aplicatie pornita de om (tastele, termenul de show(), inchiderea)."""
		self.fundal = False
		self._automat_refuzat = None
		self._legaTaste(True)
		self._vizibil(True)
		_jurnal("ROSU: aplicatia pornita automat se arata")
		if not self.pornita:
			# inca se incarca: ca la o pornire facuta de om, laPrimaPaginaAscunsa face restul (si ROSU dupa 1 s)
			self.autostart = True
			self.m.arata_incarcare(True)
			return
		self._rosu_de_trimis = True
		if self._arata_cerut:
			self._cereArata()                  # VK_RED la ROSU_DUPA_ARATA_MS dupa aratare
		else:
			self._asteapta_arata = True        # aplicatia se arata singura la ROSU (show()), altfel se inchide cu mesaj
			self._ceas_arata.start(TERMEN_ARATA_MS, True)
			self._trimiteRosu()

	def _treciInFundal(self):
		"""Zap facut de om cu pornirea automata pornita: aplicatia se ascunde (enigma2 ia ecranul si telecomanda inapoi,
		imaginea pe tot ecranul) si ramane pornita, nevazuta, pana la AIT-ul canalului nou."""
		if self.aratat:
			self.aratat = False
			self._arata_cerut = True           # la ROSU se arata din nou cum era
			self.nav.ascunde()
			self._trimite("app")
			self._ev({"ev": "vizibil", "v": False})
		self.fundal = True
		self._asteapta_arata = False
		self._rosu_in_asteptare = False
		self._rosu_de_trimis = False
		self._ceas_arata.stop()
		self._ceas_rosu.stop()
		self._opresteUrmarirea()
		self._legaTaste(False)
		self.m.arata_incarcare(False)
		self._vizibil(False)
		self._aplicaFereastra()

	def _pastreazaLaZap(self):
		"""Zap facut de om: True daca aplicatia ramane pornita pana la AIT-ul canalului nou (pornirea automata pornita,
		aplicatie legata de canal, din AIT, deja incarcata)."""
		if not (self.legata and self.aplicatie and self.pornita and not self.serviciu_oprit):
			return False
		if self._car is not None:
			return False                       # caruselul e al canalului de dinainte
		if not self._din_mediu("autostart_pornit", False):
			return False
		if self._zap_om is None:
			_jurnal("zap facut de om: aplicatia ramane ascunsa pana la AIT-ul canalului nou")
		self._zap_om = {"inceput": self._timp()}
		self._treciInFundal()
		return True

	def _verificaZapOm(self):
		if self._zap_om is None or self.nav is None:
			return
		st = self._din_mediu("stare_ait", {}) or {}
		pid, versiune = st.get("pid", -1), st.get("versiune", -1)
		if pid == 0 or (versiune >= 0 and not semnalata(st, self.aplicatie)):
			self._zap_om = None
			self.inchide(motiv="nesemnalata in canalul nou")
			return
		if versiune >= 0:
			self._zap_om = None
			self.ref = self._din_mediu("ref_curent", self.ref)
			self._automat_refuzat = None
			_jurnal("aplicatia ramane pe canalul nou (semnalata in AIT)")
			self._trimite("app", "canal", "programe")
			self._ev({"ev": "canal-reusit"})
			return
		if self._timp() - self._zap_om["inceput"] > TERMEN_ZAP_S:
			self._zap_om = None
			self.inchide(motiv="fara AIT in canalul nou")

	def _verificaAitAcum(self):
		"""Un AIT nou pe acelasi canal (alta versiune): aplicatia legata de canal care nu mai e semnalata (KILL, scoasa)
		se inchide (ETSI TS 102 796 cap. 6.2.2.3)."""
		if self.nav is None or not self.legata or not self.aplicatie or self.serviciu_oprit:
			return
		st = self._din_mediu("stare_ait", {}) or {}
		if st.get("pid", -1) > 0 and st.get("versiune", -1) >= 0 and not semnalata(st, self.aplicatie):
			self.inchide(motiv="oprita de AIT (nu mai e semnalata)")

	def cedeaza(self):
		"""Navigatorul obisnuit, interfata camului sau „Șterge datele HbbTV” vor locul (lansator.cedeaza): aplicatia
		pornita automat si inca nevazuta se opreste pe loc. True daca locul e liber."""
		if self.nav is None or not self.fundal:
			return self.nav is None
		f = getattr(self.nav, "opresteAcum", None)
		self._automat_refuzat = self.ref       # nu porneste din nou pe acelasi canal pana la urmatorul zap
		self._motiv = "loc pentru alt navigator"
		if f is None:
			self.nav.opreste()
			return False
		f()
		return self.nav is None

	# ------------------------------------------------ filmele aplicatiilor (obiectul A/V)
	#
	# Pagina cere filmul prin obiectul A/V (hds-hbbtv.js, numai cu un lansator care lasa comanda "av"): "av porneste <id>
	# <base64 adresa> <tip>". Filmul merge pe playerul receptorului (Mediu.av_reda: serviciul 4097, GStreamer), pe
	# acelasi decodor ca si canalul: canalul se opreste ca la video/broadcast stop() (serviciu_oprit) si porneste din nou la
	# bindToCurrentChannel, release, la zap-ul cerut de aplicatie sau la iesirea ei. Pozitia si starea se citesc la
	# AV_PAS_MS si pleaca spre pagina ca eveniment {"ev": "av", "id", "joc", "poz", "lung", "viteza", "eroare"?};
	# pistele de sunet ca {"ev": "av-piste", "id", "piste"}. Evenimentele serviciului cat merge filmul (inceputul,
	# sfarsitul, tamponul, erorile, AIT-ul care lipseste) sunt ale filmului, nu un zap; un alt serviciu pornit peste el
	# (zap facut de om) inchide aplicatia ca pana acum, fara sa mai porneasca vechiul canal.

	def _avActiv(self):
		return self._av is not None and self._av["joc"] in AV_ACTIV

	def _avStare(self, **k):
		"""Starea filmului spre pagina, cu id-ul cererii ei (pagina nu amesteca filmele vechi cu cel de acum)."""
		a = self._av
		if a is None:
			return
		ev = {"ev": "av", "id": a["id"], "joc": a["joc"], "poz": a["poz"], "lung": a["lung"], "viteza": a["viteza"]}
		if a["joc"] == AV_EROARE:
			ev["eroare"] = a["eroare"]
		ev.update(k)
		a["trimis_poz"], a["trimis_la"] = a["poz"], self._timp()
		self._ev(ev)

	def _laAv(self, a):
		c = av_comanda(a)
		if c is None:
			_jurnal("cererea av gresita, nefolosita")
			return
		sub, v = c
		if sub == "porneste":
			self._avPorneste(v[0], self.m.lansator().din_b64(v[1]) if v[1] != "-" else "", v[2])
		elif sub == "viteza":
			self._avViteza(v[0])
		elif sub == "cauta":
			self._avCauta(v[0])
		elif sub == "opreste":
			self._avOpreste(anunta=True)
		elif sub == "pista":
			self._avPista(v[0])
		elif sub == "calitate":
			self._avQuality(v[0], v[1])
		elif sub == "text":
			self._avText(v[0], v[1])
		elif sub == "fereastra":
			# fereastra vine de la obiectul activ si tine seama de setFullScreen lui (pe tot ecranul: 0 0 1280 720)
			if v[0] != self._av_fereastra or self._av_ecran_intreg:
				self._av_fereastra, self._av_ecran_intreg = v[0], False
				self._aplicaFereastra()
		elif sub == "ecran-intreg":
			self._av_ecran_intreg = bool(v[0])
			self._aplicaFereastra()

	def _avPorneste(self, ident, url, tip):
		if self._decodor_imprumutat:
			# ETSI TS 102 796 A.2.1: decodorul e al elementului <video>, deci obiectul A/V primeste playState 6, error 3
			_jurnal("film cerut prin obiectul A/V cat <video> tine decodorul: refuzat")
			self._ev({"ev": "av", "id": ident, "joc": AV_EROARE, "eroare": AV_E_RESURSE, "poz": 0, "lung": 0, "viteza": 0})
			return
		t = av_tip(tip)
		if self._avActiv():
			self._avOpreste(anunta=True)
		if t is None or not av_adresa_buna(url):
			_jurnal("film cerut de aplicatie: %s" % ("tip nesustinut" if t is None else "adresa nefolosibila"))
			self._ev({"ev": "av", "id": ident, "joc": AV_EROARE, "eroare": AV_E_FORMAT, "poz": 0, "lung": 0, "viteza": 0})
			return
		oprit_acum = not self.serviciu_oprit
		self._opresteServiciu()                # un singur decodor: canalul se opreste, ca la video/broadcast stop()
		self._av = {"id": ident, "tip": t, "joc": AV_CONECTARE, "eroare": None, "poz": 0, "lung": 0, "viteza": 1,
			"ref": "", "inceput": self._timp(), "pornit": False, "trimis_poz": 0, "trimis_la": 0, "url": url}
		self._anunt_film = None                # un film nou cerut: motivul celui de dinainte nu se mai anunta
		self._av_piste = None
		self._ignora_pana = self._timp() + IGNORA_ZAP_S
		ref = self._din_mediu("av_reda", "", url)
		if self._av is None:
			return                             # oprit intre timp (un eveniment al serviciului)
		if not ref:
			self._avGata(AV_EROARE, AV_E_RESURSE)
			if oprit_acum:
				self._pornesteServiciu()       # playerul nu a pornit deloc: canalul oprit acum porneste la loc
			return
		self._av["ref"] = ref
		if t == "application/dash+xml":
			self._av["dash"] = self._din_mediu("av_dash", None, url)
		_jurnal("film pornit de aplicatie (%s)" % t)
		self._avStare()
		self._ceas_av.start(AV_PAS_MS, False)
		self._aplicaFereastra()

	def _avGata(self, joc, eroare=None, anunta=True):
		"""Filmul s-a terminat (AV_GATA), a cazut (AV_EROARE) sau a fost oprit (AV_OPRIT): playerul se opreste (decodorul
		e liber), pagina afla starea; canalul porneste din nou abia la bindToCurrentChannel, release sau la iesire."""
		a = self._av
		if a is None:
			return
		self._ceas_av.stop()
		if a.get("dash") is not None:
			a["dash"].close()
		self._din_mediu("av_text_stop", None)
		if joc == AV_EROARE and not a["pornit"]:
			# HBL1: motivul se citeste inainte de oprirea playerului (dupa ea, informatia serviciului s-a dus)
			self._pregatesteAnunt(a, eroare)
		# HBT2: si filmul a carui pornire inca asteapta (av_in_asteptare) se opreste; altfel ar porni dupa ce a fost oprit
		if a["ref"] and (self._din_mediu("ref_curent", "") == a["ref"] or self._din_mediu("av_in_asteptare", False, a["ref"])):
			self._ignora_pana = self._timp() + IGNORA_ZAP_S
			self._din_mediu("av_opreste", None)
		a["joc"], a["eroare"] = joc, eroare
		if anunta:
			self._avStare()
		self._av = None
		self._av_fereastra = None
		self._av_ecran_intreg = False
		self._aplicaFereastra()
		_jurnal("film %s" % ("terminat" if joc == AV_GATA else "oprit" if joc == AV_OPRIT else "cazut (%s)" % eroare))

	def _avOpreste(self, anunta=False):
		if self._av is not None:
			self._avGata(AV_OPRIT, anunta=anunta)

	# HBL1 (0.8.0; Lanus, Video Regione HD): filmul cerut de aplicatie cade inainte de prima imagine (fluxul lipsea la sursa:
	# lista principala venea, variantele dadeau 404), aplicatia se intoarce la canal si omul nu afla de ce. Motivul se
	# anunta in pagina (ev "anunt", hds-hbbtv.js anuntPagina; o fereastra enigma2 peste navigator l-ar ascunde si i-ar lua
	# tastele), dupa ANUNT_FILM_MS, numai daca intre timp aplicatia n-a cerut alt film (reclama, reluare), o data pe adresa.

	def _pregatesteAnunt(self, a, eroare):
		url = a.get("url") or ""
		if not url or url in self._anuntate or self.nav is None or not self.strat or self.fundal:
			return
		if eroare == AV_E_RESURSE:
			return                                 # playerul nu a pornit deloc (av_reda ""): nu e despre fluxul postului
		cheie = av_cheie_anunt(eroare, self._din_mediu("av_motiv", ""))
		self._anunt_film = {"cheie": cheie, "url": url}
		self._ceas_anunt.start(ANUNT_FILM_MS, True)

	def _anuntFilm(self):
		w, self._anunt_film = self._anunt_film, None
		if w is None or self.nav is None or not self.strat or self._av is not None:
			return
		self._anuntate.add(w["url"])
		text = text_mesaj(w["cheie"], _)
		_jurnal("motivul filmului cazut, anuntat in pagina (%s)" % w["cheie"])
		self._noteazaUltima(w["cheie"], TEXTE[w["cheie"]])
		self._ev({"ev": "anunt", "text": text, "ms": ANUNT_PAGINA_MS})

	def _avViteza(self, v):
		a = self._av
		if not self._avActiv():
			return
		accepted = v == a["viteza"]
		if v != a["viteza"] and self._din_mediu("av_pauza", False, v == 0):
			accepted = True
			a["viteza"] = v
			a["joc"] = AV_PAUZA if v == 0 else AV_REDA if a["pornit"] else AV_CONECTARE
			if v and not a["pornit"]:
				a["inceput"] = self._timp()
			# HBB9: la reluare ceasul blocarii porneste de la capat; altfel, dupa o pauza mai lunga de AV_BLOCAT_S, pasul
			# urmator (pozitia inca pe loc) l-ar pune pe loc in asteptare (2 -> 1 -> 4 spre pagina), ca la tamponul plin
			a["poz_miscat"] = self._timp()
		if accepted and a.get("quality_restore"):
			a["quality_restore"]["paused"] = False
			a["quality_restore"].get("checkpoint", {})["paused"] = v == 0
		self._avStare()

	def _avCauta(self, ms):
		a = self._av
		if self._inchidere or not self._avActiv():
			return
		a.pop("cauta_amanat", None)          # ultima cerere o inlocuieste pe cea veche, inclusiv currentTime = 0
		ok = bool(self._din_mediu("av_cauta", False, ms))
		if self._av is not a:
			return
		if not ok and ms > 0:
			# AS555: nici prima pozitie citita nu garanteaza ca serviciul primeste deja salturi.
			# Acelasi mecanism acopera obiectul A/V si <video>, fara un al doilea salt dupa succes.
			a["cauta_amanat"] = {"ms": ms, "pana": self._timp() + AV_TERMEN_CONECTARE_S}
			_jurnal("cautare amanata pana cand playerul e gata")
			return
		if ok:
			self._avCautat(a, ms)
		self._avStare(cautat=ok)

	def _avCautat(self, a, ms):
		a["poz"] = min(ms, a["lung"]) if a["lung"] else ms
		if a.get("quality_restore"):
			a["quality_restore"]["position"] = 0
			a["quality_restore"].get("checkpoint", {})["position"] = a["poz"]

	def _avText(self, ident, index):
		a = self._av
		if not self._avActiv() or a["id"] != ident:
			return
		if self._din_mediu("av_text_select", False, index):
			if a.get("quality_restore"):
				a["quality_restore"].pop("text", None)
				checkpoint = a["quality_restore"].get("checkpoint", {})
				selected = [t for t in (self._din_mediu("av_text", []) or []) if t.get("index") == index]
				if selected:
					checkpoint["text"] = dict(selected[0])
				else:
					checkpoint.pop("text", None)
			self._avTextSent()

	def _avTextSent(self):
		a = self._av
		tracks = self._din_mediu("av_text", None)
		if tracks is None or a.get("text_sent") == tracks:
			return
		a["text_sent"] = tracks
		self._ev({"ev": "av-text", "id": a["id"], "piste": tracks})

	def _avQuality(self, ident, index):
		a = self._av
		if not self._avActiv() or a["id"] != ident or a.get("dash") is None:
			return
		if a.get("quality", -1) == index:
			return
		try:
			url = a["url"] if index == -1 else a["dash"].link(index)
		except ValueError:
			return
		pending = a.get("quality_restore")
		checkpoint = dict(pending["checkpoint"]) if pending and "checkpoint" in pending else None
		if checkpoint is None:
			checkpoint = {"position": a["poz"] if a["lung"] and not a.get("dash_info", {}).get("dynamic") else 0,
				"paused": a["viteza"] == 0}
			selected_text = [t for t in (self._din_mediu("av_text", []) or []) if t.get("activa")]
			if selected_text:
				checkpoint["text"] = dict(selected_text[0])
			selected_audio = [t for t in (self._din_mediu("av_piste", []) or []) if t.get("activa")]
			if selected_audio:
				checkpoint["audio"] = dict(selected_audio[0])
		restore = dict(checkpoint, checkpoint=dict(checkpoint), deadline=self._timp() + 15)
		a["switching"] = True
		self._ignora_pana = self._timp() + IGNORA_ZAP_S
		try:
			ref = self._din_mediu("av_reda", "", url)
		finally:
			a["switching"] = False
		if self._av is not a:
			return
		if not ref:
			self._avGata(AV_EROARE, AV_E_RESURSE)
			return
		a.pop("cauta_amanat", None)            # HBB0612A: tinta veche nu mai cere salturi dupa schimbarea calitatii
		a.update(ref=ref, quality=index, quality_restore=restore, pornit=False,
			joc=AV_CONECTARE, inceput=self._timp(), poz=0, trimis_poz=0, viteza=1)
		self._av_piste = None
		self._avStare()

	def _avDashPoll(self):
		a = self._av
		choices = a.get("dash")
		if choices is None:
			return
		result = choices.poll()
		if result is not None:
			a["dash_info"] = result
			if result.get("unavailable"):
				status = result.get("http_status")
				why = "HTTP %d" % status if isinstance(status, int) and 100 <= status <= 599 else result.get("error", "unknown")
				cause = result.get("http_cause")
				if cause in ("session-invalid", "origin-parameters"):
					why += "; " + cause
				_jurnal("DASH track metadata unavailable (%s); native playback continues" % why)
		info = a.get("dash_info")
		if info is None:
			return
		width, height = self._din_mediu("av_video", (0, 0))
		items = info.get("items", [])
		matches = [i for i, item in enumerate(items) if item["width"] == width and item["height"] == height and height > 0]
		selected = a.get("quality", -1)
		current = selected if selected in matches else matches[0] if len(matches) == 1 else -1
		signature = (id(info), current)
		if a.get("dash_sent") != signature:
			a["dash_sent"] = signature
			self._ev(dict(info, ev="av-dash", id=a["id"], current=current))

	def _avQualityRestore(self, a, position=None):
		restore = a.get("quality_restore")
		if not restore:
			return
		if self._timp() > restore["deadline"]:
			a.pop("quality_restore", None)
			_jurnal("DASH quality: resume deadline reached")
			return
		if restore["position"]:
			if not self._din_mediu("av_cauta", False, restore["position"]):
				return
			restore["position"] = 0
		if restore["paused"]:
			if not self._din_mediu("av_pauza", False, True):
				return
			restore["paused"] = False
			a["viteza"], a["joc"] = 0, AV_PAUZA
			self._avStare()
		audio = restore.get("audio")
		if audio:
			tracks = self._din_mediu("av_piste", []) or []
			matching = [t for t in tracks if t.get("index") == audio.get("index") and t.get("limba") == audio.get("limba")]
			if not matching or not self._din_mediu("av_alege_pista", False, matching[0]["index"]):
				return
			restore.pop("audio", None)
		text = restore.get("text")
		if text:
			tracks = self._din_mediu("av_text", []) or []
			matching = [t for t in tracks if t.get("index") == text.get("index") and t.get("limba") == text.get("limba")]
			if not matching or not self._din_mediu("av_text_select", False, matching[0]["index"]):
				return
		target = restore.get("checkpoint", {}).get("position", 0)
		if target and abs((a["poz"] if position is None else position) - target) > 3000:
			return
		a.pop("quality_restore", None)

	def _avPista(self, i):
		if self._avActiv() and self._din_mediu("av_alege_pista", False, i):
			a = self._av
			if a.get("quality_restore"):
				a["quality_restore"].pop("audio", None)
				checkpoint = a["quality_restore"].get("checkpoint", {})
				selected = [t for t in (self._din_mediu("av_piste", []) or []) if t.get("index") == i]
				if selected:
					checkpoint["audio"] = dict(selected[0])
				else:
					checkpoint.pop("audio", None)
			self._avPisteTrimise(mereu=True)

	def _avPisteTrimise(self, mereu=False):
		if self._av is None:
			return
		p = av_piste_pagina(self._din_mediu("av_piste", []) or [])
		if mereu or p != self._av_piste:
			self._av_piste = p
			self._ev({"ev": "av-piste", "id": self._av["id"], "piste": p})

	def _avPas(self):
		"""La AV_PAS_MS cat merge filmul: pozitia, inceputul (prima pozitie peste 0), termenul de legare."""
		a = self._av
		if a is None or self.nav is None or a["joc"] not in AV_ACTIV:
			self._ceas_av.stop()
			return
		if a.get("software_waiting"):
			return
		try:
			acum = self._timp()
			self._avDashPoll()
			self._avTextSent()
			p = self._din_mediu("av_pozitie", None)
			if self._avCautaAmanata(a, acum, p):
				return
			if p is not None:
				self._avQualityRestore(a, p[0])
				if a["pornit"] and a["joc"] in (AV_REDA, AV_ASTEAPTA):
					# AS191: asteptarea (4) numai cand pozitia sta pe loc cel putin AV_BLOCAT_S; inapoi la 1 cand merge
					if p[0] != a["poz"]:
						a["poz_miscat"] = acum
						if a["joc"] == AV_ASTEAPTA:
							a["poz"], a["lung"] = p
							a["joc"] = AV_REDA
							self._avStare()
							return
					elif a["joc"] == AV_REDA and acum - a.get("poz_miscat", acum) >= AV_BLOCAT_S:
						a["joc"] = AV_ASTEAPTA
						self._avStare()
				a["poz"], a["lung"] = p
				if p[0] > 0 and not a["pornit"]:
					a["pornit"] = True
					a["poz_miscat"] = acum
					if a["joc"] == AV_CONECTARE:
						a["joc"] = AV_REDA
					_jurnal("filmul aplicatiei a inceput (%d s de la cerere)" % int(acum - a["inceput"]))
					self._avStare()
					self._avPisteTrimise()
					return
			if not a["pornit"] and a["viteza"] != 0 and acum - a["inceput"] > AV_TERMEN_CONECTARE_S:
				if self._avReincearcaTimeout(a):
					return
				self._avGata(AV_EROARE, AV_E_LEGATURA)
				return
			if a["joc"] == AV_REDA and a["poz"] != a["trimis_poz"] and (acum - a["trimis_la"]) * 1000 >= AV_POZITIE_PAS_MS:
				self._avStare()
		except Exception as e:
			_jurnal("film: %s" % e.__class__.__name__)
			# Nici un callback de metadate sau pozitie cazut nu prelungeste legarea la nesfarsit.
			if self._av is a and not a["pornit"] and a["viteza"] != 0 and self._timp() - a["inceput"] > AV_TERMEN_CONECTARE_S:
				self._avGata(AV_EROARE, AV_E_LEGATURA)

	def _avReincearcaTimeout(self, a):
		"""TVP: one fresh connection before reporting the initial no-data timeout."""
		from urllib.parse import urlsplit
		try:
			host = (urlsplit(self._url).hostname or "").lower()
		except ValueError:
			return False
		if not (host == "tvp.pl" or host.endswith(".tvp.pl")) or a.get("timeout_retried") or \
				a.get("pornit") or a.get("viteza") == 0 or self._av is not a:
			return False
		current = self._din_mediu("ref_curent", "")
		if current and current != a["ref"]:
			return False
		a["timeout_retried"] = True
		a["switching"] = True
		self._ignora_pana = self._timp() + IGNORA_ZAP_S
		try:
			self._din_mediu("av_opreste", None)
			if self._av is not a:
				return True
			ref = self._din_mediu("av_reda", "", a["url"])
		finally:
			a["switching"] = False
		if self._av is not a:
			return True
		if not ref:
			self._avGata(AV_EROARE, AV_E_RESURSE)
			return True
		a.update(ref=ref, inceput=self._timp(), joc=AV_CONECTARE)
		self._avStare()
		_jurnal("TVP: reiau o data conexiunea filmului fara date")
		return True

	def _avCautaAmanata(self, a, acum, p):
		"""Ultima tinta refuzata temporar; dupa primul succes se uita, chiar daca pozitia citita e inca veche."""
		c = a.get("cauta_amanat")
		if c is None:
			return False
		if acum >= c["pana"]:
			a.pop("cauta_amanat", None)
			_jurnal("termenul cautarii amanate a expirat")
			self._avStare(cautat=False)
			return True
		ok = bool(self._din_mediu("av_cauta", False, c["ms"]))
		if self._av is not a or a.get("cauta_amanat") is not c:
			return True
		if not ok:
			return False
		a.pop("cauta_amanat", None)
		self._avCautat(a, c["ms"])
		a["poz_miscat"] = acum
		_jurnal("cautarea amanata a fost primita de player")
		self._avStare(cautat=True)
		return True

	def _avSoftware(self):
		a = self._av
		if a is None:
			return False
		if a.get("software_waiting"):
			return True
		def ales(action, ref):
			if self._av is not a:
				return False
			a["software_waiting"] = False
			if ref is None:
				self._avGata(AV_OPRIT)
			else:
				a["ref"] = ref.toString()
				a["inceput"] = self._timp()
				self._ignora_pana = self._timp() + IGNORA_ZAP_S
			return True
		a["software_waiting"] = True
		try:
			if self._din_mediu("av_software", False, ales):
				return True
		except Exception as error:
			_jurnal("redarea prin procesor: %s" % type(error).__name__)
		a["software_waiting"] = False
		return False

	def _avEveniment(self, ev):
		"""Un eveniment al serviciului cat merge un film al aplicatiei. True: e al filmului (nu un zap). Un alt serviciu
		pornit peste film (zap facut de om, temporizator): filmul s-a dus, canalul oprit de aplicatie nu mai porneste (omul
		a ales altul); False, ca paza obisnuita sa inchida aplicatia."""
		a, e = self._av, self._av_ev
		if a.get("switching"):
			return True
		if ev in self._ev_canal:
			ref = self._din_mediu("ref_curent", "")
			if not a["ref"] or ref in ("", a["ref"]) or self._timp() < self._ignora_pana:
				return True
			_jurnal("alt serviciu pornit peste filmul aplicatiei")
			self._ceas_av.stop()
			a["joc"] = AV_OPRIT
			self._avStare()
			if a.get("dash") is not None:
				a["dash"].close()
			self._din_mediu("av_text_stop", None)
			self._av = None
			self.serviciu_oprit = None
			return False
		if a["joc"] not in AV_ACTIV:
			return True
		if ev is not None and ev == e.get("eof"):
			self._avGata(AV_GATA)
		elif ev in (e.get("erori") or {}):
			if self._avSoftware():
				return True
			error = av_eroare(e["erori"][ev], a["pornit"])
			if error == AV_E_LEGATURA and self._timp() - a["inceput"] >= AV_TERMEN_CONECTARE_S and \
					self._avReincearcaTimeout(a):
				return True
			self._avGata(AV_EROARE, error)
		elif ev is not None and ev == e.get("bufer") and a["joc"] == AV_ASTEAPTA:
			# AS191: tamponul plin scoate filmul din asteptare; golirea lui singura NU il pune in asteptare (GStreamer
			# trimite evBuffering sub 100% si cand filmul merge, iar aplicatiile ca Persidera jump pornesc filmul din nou
			# la orice stare diferita de 1 dupa ce au vazut 1): starea 4 vine din _avPas, cand pozitia sta pe loc
			b = self._din_mediu("av_bufer", None)
			if b is not None and b >= AV_BUFER_GATA:
				a["joc"] = AV_REDA
				# VOL9: ceasul blocarii porneste de la capat; altfel pasul urmator, cu pozitia inca pe loc (playerul abia
				# porneste dupa tampon), vede blocarea de dinainte si il pune iar in asteptare (4 -> 1 -> 4 spre pagina)
				a["poz_miscat"] = self._timp()
				self._avStare()
		elif ev is not None and ev == e.get("info") and a["pornit"]:
			self._avPisteTrimise()
		return True                            # AIT-ul si EIT-ul serviciului filmului nu sunt ale aplicatiei

	# ------------------------------------------------ <video> HTML5: decodorul dat cu imprumut lui WebKit (HVA-075)
	#
	# Components/HdsDecodorWeb.py: serverul imprumutului porneste odata cu aplicatia (calea lui merge in mediul navigatorului,
	# lansator.py) si se opreste la iesirea ei. La "cere" (WebKit creeaza primul sink al placii): filmul obiectului A/V se
	# opreste, canalul se opreste (ca la obiectul A/V), dreptul pe video0/audio0 se da, "ok". Cat tine imprumutul (ETSI TS 102
	# 796 A.2.1): bindToCurrentChannel, setChannel si zap-ul cerut de aplicatie primesc onChannelChangeError 11, obiectul A/V
	# playState 6 cu error 3. La "gata" (sau legatura inchisa): dreptul inapoi; canalul NU porneste singur (hotararea
	# video HTML5), ci la un release() venit intre timp, la bindToCurrentChannel sau la iesire. Abatere stiuta: A.2.1 nu
	# lasa <video> sa ia decodorul cat ruleaza canalul; aici il ia si opreste canalul, ca obiectul A/V si ca televizoarele.

	def _decodorPorneste(self):
		"""Serverul imprumutului pentru aplicatia de acum -> calea socketului (pentru mediul navigatorului) sau None."""
		self._decodorOpreste()
		return self._din_mediu("decodor_porneste", None, self)

	def _decodorOpreste(self):
		self._din_mediu("decodor_opreste", None)
		self._ceas_incarca.stop()
		self._decodor_imprumutat = False
		self._dec_fereastra = None
		self._canal_dupa_decodor = False

	def _decodorLaCanal(self):
		"""Canalul cerut de aplicatie cat <video> tine decodorul: onChannelChangeError 11 (A.2.1). True = refuzat."""
		if not self._decodor_imprumutat:
			return False
		_jurnal("canal cerut de aplicatie cat <video> tine decodorul: refuzat (11)")
		self._ev({"ev": "canal-eroare", "cod": 11})
		return True

	def _refuzDecodor(self, motiv, text):
		"""HBW1 (AS244, Lanus): refuzul decodorului pentru <video> se scrie in jurnal, o data pe motiv schimbat (o pagina
		care cere in bucla nu umple jurnalul). Inainte nu lasa niciun rand si nu se vedea de ce dash.js primea
		MEDIA_ERR_DECODE ("The receiver decoder is not available"). -> motivul."""
		if getattr(self, "_refuz_decodor_spus", None) != motiv:
			self._refuz_decodor_spus = motiv
			_jurnal("<video>: decodorul refuzat (%s): %s" % (motiv, text))
		return motiv

	def laDecodorCere(self):
		"""HdsDecodorWeb.Ascultator: True (decodorul e al navigatorului) sau motivul refuzului (un cuvant)."""
		if self._inchidere:
			return self._refuzDecodor("aplicatie", "navigatorul se inchide")
		if self.nav is None or not self.pornita:
			return self._refuzDecodor("aplicatie", "aplicatia n-a trimis inca prima pagina" if self.nav is not None
				else "navigatorul nu e pornit")
		if self._decodor_imprumutat:
			return self._refuzDecodor("ocupat", "alt element <video> tine decodorul")
		if not self._din_mediu("decodor_memorie_ok", True):
			_jurnal("<video>: memoria decodorului lipseste (pozele si filmele), refuzat")
			return "memorie"
		inceput = self._timp()
		self._avOpreste(anunta=True)
		durata = self._timp() - inceput
		if durata >= 0.25:
			_jurnal("decoder prepare player-stop: %d ms" % int(durata * 1000))
		oprit_acum = not self.serviciu_oprit
		inceput = self._timp()
		self._opresteServiciu()
		durata = self._timp() - inceput
		if durata >= 0.25:
			_jurnal("decoder prepare channel-stop: %d ms" % int(durata * 1000))
		inceput = self._timp()
		drept = self._din_mediu("decodor_drept", False, True)
		durata = self._timp() - inceput
		if durata >= 0.25:
			_jurnal("decoder prepare device-permissions: %d ms" % int(durata * 1000))
		if not drept:
			_jurnal("<video>: dreptul pe decodor nu s-a putut da")
			if oprit_acum:
				self._pornesteServiciu()
			return "drept"
		self._decodor_imprumutat = True
		self._refuz_decodor_spus = None
		self._dec_fereastra = None
		self._aplicaFereastra()
		_jurnal("decodorul dat navigatorului (<video>)")
		self._filmIncarcaPorneste()
		return True

	def _filmIncarcaPorneste(self):
		self._film_anunturi = 0
		self._ceas_incarca.start(FILM_INCARCA_MS, True)

	def _filmSeIncarca(self):
		"""AS136: decodorul e al navigatorului de FILM_INCARCA_MS si inca n-are imagine: un anunt scurt in pagina (se incarca filmul), repetat din
		FILM_INCARCA_PAS_MS in FILM_INCARCA_PAS_MS (anuntul dispare singur) pana vine imaginea, se inchide filmul sau se
		ajunge la FILM_INCARCA_MAXIM anunturi. Fara anunt cand pagina n-are strat sau aplicatia e in fundal."""
		if not self._decodor_imprumutat or self.nav is None:
			return
		if self._din_mediu("decodor_cu_imagine", None) is True:
			self._film_anunturi = 0
			return
		if self.strat and not self.fundal:
			self._ev({"ev": "anunt", "text": text_mesaj("film-incarca", _), "ms": ANUNT_FILM_INCARCA_MS})
		self._film_anunturi += 1
		_jurnal("filmul din pagina nu are imagine (anunt %d)" % self._film_anunturi)
		if self._film_anunturi < FILM_INCARCA_MAXIM:
			self._ceas_incarca.start(FILM_INCARCA_PAS_MS, True)

	def laDecodorFereastra(self, argumente):
		v = fereastra_valida(list(argumente))
		if v is None or not self._decodor_imprumutat or v == self._dec_fereastra:
			return
		self._dec_fereastra = v
		self._aplicaFereastra()

	def laDecodorOpreste(self):
		return self._din_mediu("decodor_cere_oprire", False)

	def laDecodorTinut(self):
		"""The launcher waits for the page to release the decoder before signalling it."""
		self._din_mediu("decodor_citeste_ramase", None)
		return self._decodor_imprumutat

	def laDecodorGata(self):
		if not self._decodor_imprumutat:
			return
		self._decodor_imprumutat = False
		self._dec_fereastra = None
		self._ceas_incarca.stop()
		eliberat = getattr(self.nav, "decodorEliberat", None)
		if eliberat is not None:
			eliberat()
		self._din_mediu("decodor_drept", False, False)
		_jurnal("decodorul inapoi de la navigator")
		if self._canal_dupa_decodor:
			self._canal_dupa_decodor = False
			self._pornesteServiciu()
		self._aplicaFereastra()

	# ------------------------------------------------ fereastra video

	def _fereastraDorita(self):
		"""Fereastra video de acum (720x576) sau None = tot ecranul: numai cu aplicatia pe ecran, video/broadcast legat,
		fara setFullScreen si fara canal oprit de aplicatie. Cat merge un film al aplicatiei: fereastra obiectului A/V."""
		if self.nav is None or self._inchidere or not self.aratat or self.fundal:
			return None
		if self._decodor_imprumutat:
			return fereastra_vmpeg(self._dec_fereastra) if self._dec_fereastra else None
		if self._avActiv():
			return None if self._av_ecran_intreg else fereastra_vmpeg(self._av_fereastra)
		if self.ecran_intreg:
			return None
		if not self.video_legat or self.serviciu_oprit or not self.legata:
			return None
		return fereastra_vmpeg(self.fereastra)

	def _aplicaFereastra(self, mereu=False):
		f = self._fereastraDorita()
		if f == self._video_pus and not mereu:
			return
		if self._din_mediu("fereastra_video", False, f) is False and f is not None:
			return
		self._video_pus = f
		if f is None:
			_jurnal("imaginea canalului pe tot ecranul")
		else:
			_jurnal("imaginea canalului in fereastra %d,%d %dx%d (720x576)" % f)

	# ------------------------------------------------ starea pentru pagina (stratul H3)

	def _canal(self):
		ref, nume = self._din_mediu("canal_curent", ("", ""))
		c = canal_hbbtv(ref, nume) if self.legata and not self.serviciu_oprit else None
		if c:
			try:
				from Components import HdsRetele
				retea = HdsRetele.pentru_ref(ref)
				if retea and retea.get("lcn"):
					c["hdsLcn"] = int(retea["lcn"])
			except (ImportError, ValueError, TypeError, OSError):
				pass
			self._ccid[c["ccid"]] = ref
		return c

	def _broadcast(self):
		"""Read a snapshot only while the application owns the current broadcast service."""
		ref = self._din_mediu("ref_curent", "")
		p = None
		if self.legata and not self.serviciu_oprit and not self._avActiv() and not self._decodor_imprumutat and not self._zap and not self._zap_om and ref == self.ref:
			p = self._din_mediu("broadcast_componente", None)
		return {"piste": p}

	def _broadcastTrimite(self):
		if self.nav is None or not self.strat:
			return
		if not callable(getattr(self.m, "broadcast_componente", None)):
			return
		p = self._broadcast()
		if p != self._bc_stare:
			self._bc_stare = p
			self._ev(dict(p, ev="broadcast"))

	def _lista(self):
		rez = []
		for i, (ref, nume) in enumerate(self._din_mediu("lista_canale", [], LISTA_MAXIM) or []):
			c = canal_hbbtv(ref, nume, i + 1)
			if c:
				self._ccid[c["ccid"]] = ref
				rez.append(c)
		return rez

	def _programe_acum(self):
		ref = self._din_mediu("ref_curent", "")
		return programe_hbbtv(self._din_mediu("programe_canal", []), ref) if self.legata else []

	def _app(self):
		org, ident = self.aplicatie if self.aplicatie else (None, None)
		p = {"org": org, "id": ident, "legat": self.legata, "vizibil": self.aratat, "nume": str(getattr(self, "_nume", "") or "")[:40]}
		try:
			ait = de_pornit_prin_dvb((self._din_mediu("stare_ait", {}) or {}).get("aplicatii"), self._infoCarusel())
		except Exception as e:
			_jurnal("lista aplicatiilor din AIT: %s" % e.__class__.__name__)
			ait = None
		if ait:
			p["ait"] = ait
		return p

	def _parti(self, lista=True):
		p = {"app": self._app(), "canal": self._canal(), "config": self._config(),
			"programe": self._programe_acum(), "taste": {"value": MASCA_MAXIM if self.masca is None else self.masca}}
		self._programe = p["programe"]
		if lista:
			p["lista"] = self._lista()
		return p

	def _trimite(self, *chei):
		if self.nav is None or not self.strat:
			return
		for cheie in chei:
			if cheie == "app":
				self.nav.hbbtvParte("app", self._app())
			elif cheie == "canal":
				self.nav.hbbtvParte("canal", self._canal())
			elif cheie == "programe":
				self._programe = self._programe_acum()
				self.nav.hbbtvParte("programe", self._programe)
			elif cheie == "taste":
				self.nav.hbbtvParte("taste", {"value": MASCA_MAXIM if self.masca is None else self.masca})
			elif cheie == "lista":
				self.nav.hbbtvParte("lista", self._lista())
			elif cheie == "config":
				self.nav.hbbtvParte("config", self._configPagina())

	def _ev(self, ev):
		if self.nav is not None and self.strat:
			self.nav.hbbtvEv(ev)

	# ------------------------------------------------ cererile paginii (lansator.Ascultator.laHbbtv)

	def laHbbtv(self, comanda, argumente):
		# Transportul poate livra comenzi ramase in coada dupa EXIT, pana iese procesul web.
		if self.nav is None or self._inchidere:
			return
		try:
			self._laHbbtv(comanda, argumente)
		except Exception as e:
			_jurnal("cererea %s: %s" % (comanda, e.__class__.__name__))

	def _laHbbtv(self, comanda, a):
		if comanda == "strat":
			self.strat = bool(a) and a[0] == "1"
			self._drm_anuntat = False
			self._aplicatie_noua_la = None     # de aici, destroyApplication vine de la aplicatia noua
			self._avOpreste()                  # documentul nou nu mai are obiectul A/V care l-a pornit
			if self.strat:
				if self.masca is None:
					self.masca = MASCA_MAXIM
				# la pornire si dupa o repornire a lansatorului (pe procesor): toata starea, si lista canalelor
				self._trimite("app", "canal", "config", "programe", "taste", "lista")
				if self.fundal and self.pornita:
					self._vizibil(False)       # lansatorul repornit e iar vizibil pentru WebKit
			return
		if comanda == "eroare-incarcare":
			_jurnal("aplicatia pornita din alta nu s-a incarcat")
			self.inchide("nu-a-pornit")
			return
		if not self.strat:
			return
		if comanda == "drm-refuzat":
			if len(a) != 1 or not a[0].isdigit() or not 0 <= int(a[0]) <= 65535:
				return
			if not getattr(self, "_drm_anuntat", False):
				self._drm_anuntat = True
				_jurnal("DRM indisponibil, sistem=%d; explicatia anuntata in pagina" % int(a[0]))
				self._noteazaUltima("drm-refuzat", TEXTE["drm-refuzat"])
				self._ev({"ev": "anunt", "text": text_mesaj("drm-refuzat", _), "ms": 15000})
			return
		if comanda == "distruge" and self._aplicatie_noua_la is not None and \
				self._timp() - self._aplicatie_noua_la < DISTRUGE_DUPA_APLICATIE_S:
			# "if (app.createApplication(url, false)) app.destroyApplication()": aplicatia de dinainte se inchide pe
			# ea, nu navigatorul, altfel aplicatia noua (mediateca ARD, clipurile RTL) nu mai apuca sa porneasca
			_jurnal("destroyApplication al aplicatiei de dinainte, dupa pornirea celei noi: lasat")
			return
		if comanda in REACTII_ROSU:
			self._reactieRosu(comanda)
		if comanda == "av":
			self._laAv(a)
			return
		if comanda in AV_OPRIT_DE and not (comanda == "canal" and a == ["-"]):
			# un singur decodor: canalul cerut din nou (sau alta aplicatie) ia locul filmului; setChannel(null) nu
			self._avOpreste(anunta=True)
		if comanda == "arata":
			self._cereArata()
		elif comanda == "ascunde":
			self._cereAscunde()
		elif comanda == "taste":
			v = _intreg(a[0] if a else None)
			if v is not None:
				if (v & MASCA_MAXIM) != self.masca:
					u = self._rosu_urmarit
					if u is not None and u["gol"]:
						# pe ecranul gol masca noua poate fi numai pregatirea aplicatiei (o aplicatie isi pune tastele la
						# ~2 s dupa VK_RED si tot nu deseneaza nimic): tinuta minte, vezi _urmaresteRosu
						u["masca"] = True
					else:
						self._reactieRosu("masca")
				self.masca = v & MASCA_MAXIM
				self._trimite("taste")
				if self._rosu_in_asteptare and self.masca & self._masca_tasta:
					self._rosu_in_asteptare = False
					self._trimiteRosu()
		elif comanda == "distruge":
			if self._reiaFaraRosu():
				return
			self.inchide(motiv="destroyApplication")
		elif comanda == "aplicatie":
			self._aplicatieNoua(self.m.lansator().din_b64(a[0]) if a else "")
		elif comanda == "leaga":
			self.video_legat = True
			if self._decodorLaCanal():
				return
			self._pornesteServiciu()
			self._aplicaFereastra()
		elif comanda == "elibereaza":
			self.video_legat = False
			if self._avActiv():
				return                         # release() pe video/broadcast nu opreste filmul (canalul porneste dupa el)
			if self._decodor_imprumutat:
				self._canal_dupa_decodor = True   # canalul porneste cand <video> da decodorul inapoi
				return
			self._pornesteServiciu()
			self._aplicaFereastra()
		elif comanda == "opreste":
			if not self._avActiv():            # canalul e deja oprit cat merge filmul
				self._opresteServiciu()
		elif comanda == "canal":
			if a and a[0] != "-" or len(a) > 1:
				self.video_legat = True        # setChannel(canal) leaga obiectul (DAE 7.13.1)
			self._cereCanal(a)
			self._aplicaFereastra()
		elif comanda in ("urmator", "anterior"):
			inainte = comanda == "urmator"
			self._zapAplicatie(lambda: self._din_mediu("zap_urmator", False, inainte))
		elif comanda == "ecran-intreg":
			self.ecran_intreg = bool(a) and a[0] == "1"
			_jurnal("video pe tot ecranul: %s" % ("da" if self.ecran_intreg else "nu"))
			self._aplicaFereastra()
		elif comanda == "tradu":
			self._tradu(a)
		elif comanda == "fereastra":
			v = fereastra_valida(a)
			if v is None:
				_jurnal("fereastra video ceruta gresit, nefolosita")
			elif v != self.fereastra or self.ecran_intreg:
				self.fereastra = v
				self.video_legat = True        # pagina trimite fereastra numai pentru obiectul legat
				# fereastra vine de la obiectul activ si tine deja seama de setFullScreen lui (pe tot ecranul trimite
				# 0 0 1280 720); un "ecran-intreg 1" ramas de la alt obiect (ProSieben face un al doilea video/broadcast
				# pentru meniu, masurat pe receptor) nu o mai acopera
				self.ecran_intreg = False
				_jurnal("fereastra video ceruta %d,%d %dx%d (puncte CSS)" % v)
				self._aplicaFereastra()

	def _tradu(self, a):
		"""cererea de traducere a paginii prin punte ("tradu <id> <base64 al {t: [texte]}>"): raspunsul pleaca inapoi ca
		eveniment "traducere" cu acelasi id"""
		if len(a) != 2 or not TRADU_ID.match(a[0] or ""):
			return
		try:
			cerere = json.loads(self.m.lansator().din_b64(a[1]))
		except ValueError:
			cerere = None
		r = raspuns_traducere(cerere)
		r.update(ev="traducere", id=a[0])
		self._ev(r)

	def _cereArata(self):
		if self.nav is None or self.aratat:
			return
		if self.fundal:
			self._arata_cerut = True           # pornita automat: se arata abia la ROSU (_dezvaluie)
			return
		if not self.pornita:
			self._arata_cerut = True       # show() inainte de prima pagina: se face la prima pagina
			return
		if not self.m.bara_libera():
			if self._asteapta_arata:
				# ca in H2: alta fereastra a enigma2 peste bara, aplicatia nu se arata
				self.inchide(motiv="alta fereastra peste bara")
				return
			self._arata_cerut = True       # se arata cand bara e din nou libera (_verifica)
			self._ev({"ev": "vizibil", "v": False})
			return
		self._arata_cerut = False
		self._aratata_vreodata = True
		self.m.arata_incarcare(False)
		self.m.ascunde_bara()
		self._asteapta_arata = False
		self._ceas_arata.stop()
		self.aratat = True
		self.nav.reia()
		self._trimite("app")
		self._ev({"ev": "vizibil", "v": True})
		self._aplicaFereastra()
		if self._rosu_de_trimis:
			self._ceas_rosu.start(ROSU_DUPA_ARATA_MS, True)   # aplicatia e gata: acum primeste ROSU-ul omului

	def _cereAscunde(self):
		self._arata_cerut = False
		if self.nav is None or not self.aratat:
			return
		self.aratat = False
		self.nav.ascunde()
		self._trimite("app")
		self._ev({"ev": "vizibil", "v": False})
		self._aplicaFereastra()                # aplicatia ascunsa: imaginea canalului pe tot ecranul

	def _termenArata(self):
		"""Aplicatia nu s-a aratat in TERMEN_ARATA_MS: un mesaj scurt, dar ramane pornita, ascunsa (ETSI TS 102 796 cap.
		6.2.2.4: o aplicatie legata de canal poate sta ascunsa); urmatorul ROSU ajunge la ea, zap-ul sau EXIT o inchid."""
		if self.nav is not None and self._asteapta_arata:
			_jurnal("aplicatia nu a chemat show() in %d s; ramane pornita, ascunsa" % (TERMEN_ARATA_MS // 1000))
			self._asteapta_arata = False
			self.m.arata_incarcare(False)
			if not self._spuneMotivul("nu-s-a-aratat", self._url, self._agent, nav=self.nav):
				self.m.mesaj(text_mesaj("nu-s-a-aratat", _))

	# ------------------------------------------------ motivul

	def _spuneMotivul(self, fel, url, agent, baza="", nav=None):
		"""Mesajul cu motivul adevarat (HdsHbbtvAplicatii.motiv): cercetarea porneste pe firul ei, iar mesajul il arata
		_verificaMotiv cand ea s-a terminat sau dupa MOTIV_ASTEPTARE_S. False cand Mediul nu stie (probele vechi): atunci
		cel care cheama arata mesajul de pana acum."""
		date = self._din_mediu("date_aplicatii", None)
		if date is None or not url or url.startswith(ADRESA_LOCALA):
			return False                       # aplicatia din carusel: nimic de cercetat pe internet
		if self._motiv_asteapta is not None:
			self._inchideMotivul()
		self._diag = self._din_mediu("cercetare", None, url, agent)
		acum = self._timp()
		self._motiv_asteapta = {"fel": fel, "url": url, "baza": baza, "date": date, "nav": nav, "arata": True,
			"ref": self._din_mediu("ref_curent", ""), "pana_la": acum + MOTIV_ASTEPTARE_S, "capat": acum + MOTIV_TOTAL_S}
		self._ceas_motiv.start(MOTIV_PAS_MS, False)
		self._verificaMotiv()
		return True

	def _verificaMotiv(self):
		a = self._motiv_asteapta
		if a is None:
			self._ceas_motiv.stop()
			return
		c = self._diag
		gata = c is None or bool(c.gata())
		acum = self._timp()
		if not gata and acum < a["pana_la"]:
			return
		inchide = gata or acum >= a["capat"]
		if not a["arata"] and not inchide:
			return                                 # mesajul s-a aratat; se asteapta numai sfarsitul cercetarii
		rez = c.rezultat() if c is not None and gata else None
		cod = _aplicatii().motiv(a["fel"], a["url"], rez, a["date"], bool(self._din_mediu("canal_criptat", False)))
		if a["arata"]:
			a["arata"] = False
			self._arataMotivul(a, cod, rez)
		if inchide:
			self._inchideMotivul(cod)

	def _arataMotivul(self, a, cod, rez=None):
		"""Mesajul pe televizor, numai daca nu s-a schimbat nimic intre timp: aceeasi aplicatie (sau niciuna), acelasi
		canal, iar aplicatia care nu se aratase tot nu s-a aratat."""
		if self.nav is not None and self.nav is not a["nav"]:
			return
		if a["fel"] == "nu-s-a-aratat" and (self.aratat or self.nav is None):
			return
		if a["ref"] and self._din_mediu("ref_curent", a["ref"]) != a["ref"]:
			return
		self.m.mesaj(text_motiv(a["fel"], cod, a["baza"], _, text=_textCeas(cod, rez)))

	def _inchideMotivul(self, cod=None):
		"""Cercetarea s-a terminat (sau a trecut prea mult): motivul ramane pentru web si intra in jurnalul erorilor."""
		a, self._motiv_asteapta = self._motiv_asteapta, None
		self._ceas_motiv.stop()
		c, self._diag = self._diag, None
		if a is None:
			return
		rez = c.rezultat() if c is not None and c.gata() else None
		if cod is None:
			cod = _aplicatii().motiv(a["fel"], a["url"], rez, a["date"], False)
		text = _textCeas(cod, rez) or (TEXTE["motiv-" + cod] if cod else TEXTE.get(a["fel"], ""))
		self._noteazaUltima(cod or a["fel"], text)
		self._din_mediu("jurnal_motiv", False, _aplicatii().rand_jurnal(a["fel"], a["url"], cod, rez))

	def _noteazaUltima(self, motiv, text):
		self._ultima = {"motiv": motiv, "text": text, "ora": time.strftime("%H:%M")}

	def _reiaFaraRosu(self):
		"""Aplicatia cere sa se inchida (destroyApplication, window.close) la cel mult INCHISA_DUPA_ROSU_S dupa VK_RED
		trimis de receptor: ROSU-ul nostru a inchis-o (vezi REIA_FARA_ROSU). Se ascunde si se incarca din nou de la
		adresa de pornire, o singura data, fara VK_RED; daca nu se arata, termenul si mesajul obisnuit. True daca s-a
		facut (atunci aplicatia nu se inchide)."""
		la = self._rosu_trimis_la
		if not REIA_FARA_ROSU or la is None or self._reluata or not self._url or self.nav is None:
			return False
		if self._timp() - la > INCHISA_DUPA_ROSU_S:
			return False
		self._reluata = True
		self._rosu_trimis_la = None
		self._rosu_de_trimis = self._rosu_in_asteptare = False
		self._ceas_rosu.stop()
		_jurnal("aplicatia s-a inchis la ROSU-ul trimis de receptor; se incarca din nou, fara el")
		if self.aratat:
			self._cereAscunde()
		self._arata_cerut = False
		self.masca = MASCA_MAXIM
		self.video_legat, self.fereastra, self.ecran_intreg = False, None, False
		self._refuz_decodor_spus = None  # HBW1: refuzul decodorului se scrie iar la aplicatia urmatoare
		self._aplicaFereastra()
		self._trimite("app", "taste")
		self._asteapta_arata = True
		self._ceas_arata.start(TERMEN_ARATA_MS, True)
		if not self.fundal:
			self.m.arata_incarcare(True)
		self.nav.url(self._url)
		return True

	def _opresteServiciu(self):
		if self.serviciu_oprit:
			return
		self._ignora_pana = self._timp() + IGNORA_ZAP_S
		self.serviciu_oprit = self._din_mediu("opreste_serviciu", "") or None
		if self.serviciu_oprit:
			_jurnal("canalul oprit de aplicatie")

	def _pornesteServiciu(self):
		ref, self.serviciu_oprit = self.serviciu_oprit, None
		if ref:
			self._ignora_pana = self._timp() + IGNORA_ZAP_S
			self._din_mediu("porneste_serviciu", None, ref)
			self.ref = ref
			_jurnal("canalul pornit din nou")

	def _cereCanal(self, a):
		if not a:
			return
		if a[0] == "-" and len(a) == 1:
			# setChannel(null): aplicatia devine independenta de canal (cap. 6.2.2.6); cat merge un film, canalul e deja
			# oprit
			self.legata = False
			if not self._avActiv():
				self._opresteServiciu()
			self._trimite("app", "canal", "programe")
			return
		ref = self._ccid.get(a[0]) if a[0] != "-" else None
		if ref is None and len(a) >= 5:
			onid, tsid, sid = _intreg(a[2], -1), _intreg(a[3], -1), _intreg(a[4], -1)
			if onid >= 0 and sid > 0:
				ref = cauta_in_lista(self._din_mediu("lista_canale", [], LISTA_MAXIM), onid, tsid, sid)
		if ref is None:
			self._ev({"ev": "canal-eroare", "cod": 5})
			return
		self._zapAplicatie(lambda: self._din_mediu("zap_la", False, ref))

	def _zapAplicatie(self, functie):
		"""Zap cerut de aplicatie: nu o inchide; ramane numai daca e semnalata in canalul nou (_verificaZap)."""
		if self.nav is None:
			return
		if self._decodorLaCanal():
			return
		self.serviciu_oprit = None
		self._zap = {"inceput": self._timp()}
		self._ignora_pana = self._timp() + IGNORA_ZAP_S
		ok = False
		try:
			ok = functie()
		except Exception as e:
			_jurnal("zap: %s" % e)
		if not ok:
			self._zap = None
			self._ev({"ev": "canal-eroare", "cod": 100})
			return
		self.ref = self._din_mediu("ref_curent", self.ref)
		if self._car is not None:
			# pistele caruselului sunt ale canalului de dinainte: aplicatia din carusel se inchide dupa zap
			self._zap = None
			self.inchide(motiv="zap cerut de aplicatia din carusel")
			return
		self._verificaZap()

	def _verificaZap(self):
		if self._zap is None or self.nav is None:
			return
		st = self._din_mediu("stare_ait", {}) or {}
		pid, versiune = st.get("pid", -1), st.get("versiune", -1)
		if pid == 0 or (versiune >= 0 and not semnalata(st, self.aplicatie)):
			self._zap = None
			self.inchide(motiv="nesemnalata in canalul cerut de ea")
			return
		if versiune >= 0:
			self._zap = None
			self.legata = True
			self._trimite("app", "canal", "programe")
			self._ev({"ev": "canal-reusit"})
			return
		if self._timp() - self._zap["inceput"] > TERMEN_ZAP_S:
			self._zap = None
			self.inchide(motiv="fara AIT in canalul cerut de ea")

	def _aplicatieNoua(self, url):
		url = (url or "").strip()
		low = url.lower()
		if low.startswith("dvb:"):
			adresa, a = adresa_dvb(url, (self._din_mediu("stare_ait", {}) or {}).get("aplicatii"), self._infoCarusel())
			if not adresa:
				self._ev({"ev": "aplicatie-eroare"})
				return
			self._pornesteServiciu()
			if a is not None:
				self.aplicatie, self._nume = (a.get("org"), a.get("id")), a.get("nume") or ""
			self.legata = True
			if self.aratat:
				self._cereAscunde()       # aplicatia noua, legata de canal, porneste ascunsa (cap. 6.2.2.4)
			self._asteapta_arata = True
			self._ceas_arata.start(TERMEN_ARATA_MS, True)
		elif low.startswith(("http://", "https://")) and len(url) <= 2048 and not any(c in url for c in "\r\n "):
			adresa = url
			self.aplicatie, self.legata, self._nume = None, False, ""
			self._opresteServiciu()        # independenta de canal: canalul nu mai e ales (cap. 6.2.2.6)
		else:
			self._ev({"ev": "aplicatie-eroare"})
			return
		_jurnal("aplicatie noua din cea de acum (%s)" % ("din AIT" if self.legata else "independenta de canal"))
		self._rosu_trimis_la = None        # o inchidere a aplicatiei noi nu tine de VK_RED trimis celei de dinainte
		self.masca = MASCA_MAXIM
		# documentul nou incepe cu video/broadcast nelegat: imaginea pe tot ecranul pana cere altceva
		self.video_legat, self.fereastra, self.ecran_intreg = False, None, False
		self._refuz_decodor_spus = None  # HBW1: refuzul decodorului se scrie iar la aplicatia urmatoare
		self._aplicaFereastra()
		self._trimite("app", "canal", "programe", "taste")
		self.nav.url(adresa)
		self._aplicatie_noua_la = self._timp()
		if not self.legata and not self.aratat:
			self._cereArata()              # aplicatiile independente se vad fara show() (cap. 6.2.2.4)

	# ------------------------------------------------ tastele

	def _legaTaste(self, da):
		if da == self._taste:
			return
		try:
			h = self.m.harta_taste()
			if da:
				h.bindAction("", PRIORITATE_TASTE, self._tasta)
			else:
				h.unbindAction("", self._tasta)
			self._taste = da
		except Exception as e:
			_jurnal("legarea tastelor: %s" % e)

	def _ascunsa(self):
		return self.strat and self.pornita and not self.aratat and not self._asteapta_arata

	def _tasta(self, cod, flag):
		if cod in (KEY_EXIT, KEY_BACK):
			apasare = getattr(self, "_inapoiApasat", None)
			if flag == 0:
				self._inapoiApasat = None
				apasare = None
			if flag not in (0, 1) and (self.aratat or apasare is not None):
				return 1
			if flag == 1 and apasare is not None and apasare[0] == cod:
				self._inapoiApasat = None
				if apasare[1] == KEY_BACK and self.nav is apasare[2] and self.nav is not None:
					self.nav.tasta(KEY_BACK, 0)
				return 1
		if cod == KEY_BACK and not self.aratat and not self.fundal and not self._ascunsa():
			cod = KEY_EXIT  # aceeasi renuntare la pornirea in curs
		if self.nav is None:
			if self._recuperareCeruta is not None:
				if cod == KEY_EXIT and flag == 0:
					self.inchide(motiv="EXIT")
				return 1
			if self._pregatirePornire is not None and cod == KEY_EXIT:
				if flag == 0:
					self.inchide(motiv="EXIT")
				return 1
			if self._car_asteapta is not None:
				if cod == KEY_EXIT:
					if flag == 0:
						self._anuleazaCarusel(motiv="EXIT")
					return 1                       # caruselul se incarca: EXIT renunta
				if tasta_la_incarcare(cod) == NIMIC:
					return 1
			return 0
		ascunsa = self._ascunsa()
		if self.aratat and cod in (KEY_EXIT, KEY_BACK):
			if flag == 1:
				return 1
			from Components.HdsAplicatii import exitInapoi
			original = cod
			cod = cod_inapoi(cod, True, self.masca if self.strat else None, exitInapoi())
			self._inapoiApasat = (original, cod, self.nav)
		if not self.aratat and not ascunsa and not self.fundal:
			# se incarca (pana la show() sau TERMEN_ARATA_MS): culorile nu deschid ecrane enigma2 peste aplicatie
			fel = tasta_la_incarcare(cod, self.masca if self.strat else None, self.pornita, self._tasta_pornire)
			if fel == APLICATIE:
				v = VALOARE_TASTA.get(flag)
				if v is not None:
					self.nav.tasta(cod, v)
				return 1
			if fel == NIMIC:
				if flag == 0:
					_jurnal("tasta %d tinuta: aplicatia se incarca" % cod)
				return 1
		fel = fel_tasta(cod, self.aratat, self.masca if self.strat else None, ascunsa)
		if fel == RECEPTOR:
			return 0
		if fel == INCHIDE:
			if flag == 0:
				self.inchide(motiv="EXIT")
			return 0 if ascunsa else 1
		if fel == APLICATIE:
			if ascunsa and not self.m.bara_libera():
				return 0
			if ascunsa and not self._aratata_vreodata and cod not in (KEY_RED, KEY_GREEN, KEY_YELLOW, KEY_BLUE):
				return 0                       # nevazuta inca: OK, sagetile si cifrele raman ale enigma2
			v = VALOARE_TASTA.get(flag)
			if v is not None:
				if cod == KEY_RED:
					self._rosu_trimis_la = None   # ROSU-ul omului: o inchidere dupa el e voita
				self._reactieRosu("tasta omului")    # omul are telecomanda: fara VK_RED repetat de receptor
				self.nav.tasta(cod, v)
		return 1

	def _filmPeEcran(self):
		film = getattr(self, "_av", None)
		return self.aratat and (getattr(self, "_decodor_imprumutat", False) or
			film is not None and film.get("joc") in (AV_REDA, AV_PAUZA))

	def _trimiteRosu(self, _semn=None, _pregatit=False):
		if self.nav is None:
			return
		if self.strat and self._filmPeEcran():
			self._rosu_de_trimis = self._rosu_in_asteptare = False
			self._opresteUrmarirea()
			_jurnal("filmul aplicatiei este pe ecran: fara tasta automata")
			return
		if self.strat:
			if not self.pornita or not self._rosu_de_trimis:
				return
			if not (self.masca or 0) & self._masca_tasta:
				self._rosu_in_asteptare = True   # trimis cand aplicatia isi pune tasta in masca
				return
		elif not self.aratat:
			return
		# AS281: aplicatia a pornit deja filmul; ROSU sintetic ar schimba pagina sau ar deschide VOD.
		if self.strat and self.aratat and self._avActiv():
			self._rosu_in_asteptare = False
			self._opresteUrmarirea()
			_jurnal("AS281: aplicatia reda deja filmul; fara ROSU automat")
			return
		cere = getattr(self.m, "cere_semn_ecran", None)
		if not _pregatit and cere is not None and self.strat and self.aratat:
			if getattr(self, "_rosuCerereSemn", None) is not None:
				return
			token, nav, url = object(), self.nav, self._url
			self._rosuCerereSemn = token
			def gata(semn):
				if (getattr(self, "_rosuCerereSemn", None) is token and self.nav is nav
					and self._url == url and self.aratat and not self._inchidere):
					self._rosuCerereSemn = None
					self._trimiteRosu(semn, True)
			if cere(gata):
				return
			self._rosuCerereSemn = None
			_pregatit = True
		if self.strat:
			self._rosu_de_trimis = False
		semn = _semn if _pregatit else (self._din_mediu("semn_ecran", None) if self.strat and self.aratat else None)
		self._rosu_trimis_la = self._timp()
		self.nav.tasta(self._tasta_pornire, 1)
		self.nav.tasta(self._tasta_pornire, 0)
		if semn is not None:
			# ROSU-ul urmarit: o aplicatie care inca nu era gata il primeste din nou (o data), vezi urmare_rosu
			gol = semn[0] < ROSU_DESEN_MINIM
			lent = procesor_lent()
			self._rosu_urmarit = {"gol": gol, "semn": semn, "pasi": 0, "vazut": 0, "lent": lent}
			self._ceas_rosu_urma.start(ROSU_PAS_MS, False)
			_jurnal("%s trimis, urmarit (ecranul %s%s)" % ("VK_BLUE" if self._tasta_pornire == KEY_BLUE else "VK_RED",
				"gol" if gol else "cu ceva", ", receptor lent" if lent else ""))

	def _opresteUrmarirea(self):
		self._rosuCerereSemn = None
		self._rosu_urmarit = None
		self._ceas_rosu_urma.stop()

	def _reactieRosu(self, motiv):
		"""Aplicatia a facut ceva care arata ca a primit VK_RED (sau omul a luat telecomanda): fara repetare."""
		self._rosuCerereSemn = None
		if self._rosu_urmarit is not None:
			_jurnal("VK_RED primit de aplicatie (%s)" % motiv)
			self._opresteUrmarirea()

	def _urmaresteRosu(self):
		u = self._rosu_urmarit
		if u is None or self.nav is None or not self.aratat or self.fundal:
			self._opresteUrmarirea()
			return
		if self._filmPeEcran():
			self._reactieRosu("filmul aplicatiei")
			return
		cere = getattr(self.m, "cere_semn_ecran", None)
		if cere is not None:
			if u.get("citire"):
				return
			u["citire"] = True
			def gata(semn):
				u["citire"] = False
				self._dupaSemnRosu(u, semn)
			if not cere(gata):
				u["citire"] = False
			return
		self._dupaSemnRosu(u, self._din_mediu("semn_ecran", None))

	def _dupaSemnRosu(self, u, semn):
		if u is not self._rosu_urmarit or self.nav is None or not self.aratat or self.fundal or self._inchidere:
			return
		if self._filmPeEcran():
			self._reactieRosu("filmul aplicatiei")
			return
		u["pasi"] += 1
		fapta, u["vazut"] = urmare_rosu(u["gol"], u["semn"], semn, u["vazut"],
			u["pasi"] * ROSU_PAS_MS, u.get("lent", False))
		if fapta == ASTEAPTA:
			return
		self._opresteUrmarirea()
		if fapta == RENUNTA and u.get("lent"):
			_jurnal("receptor lent: nicio reactie vazuta in %d ms; VK_RED nu se mai trimite (ar inchide bara aplicatiei)" %
				(u["pasi"] * ROSU_PAS_MS))
			return
		nimic = u["gol"] and u["vazut"] < 2
		if fapta == REACTIE:
			_jurnal("VK_RED primit de aplicatie (ecranul)")
		elif fapta == REPETA and u["gol"] and not nimic and u.get("masca"):
			# masca noua, apoi semnul ei mic: aplicatia a primit tasta si a raspuns (o bara mica), fara alta tasta
			_jurnal("VK_RED primit de aplicatie (masca, apoi semnul ei)")
		elif fapta == REPETA:
			u["repetari"] = u.get("repetari", 0) + 1
			_jurnal("%s trimis din nou dupa %d ms (%s)" % ("VK_BLUE" if self._tasta_pornire == KEY_BLUE else "VK_RED",
				u["pasi"] * ROSU_PAS_MS, ("semnul aplicatiei aparut" if not nimic else "nimic desenat, a %d-a oara" %
				u["repetari"]) if u["gol"] else "ecranul neschimbat"))
			self._rosu_trimis_la = self._timp()
			self.nav.tasta(self._tasta_pornire, 1)
			self.nav.tasta(self._tasta_pornire, 0)
			if nimic and u["repetari"] < ROSU_GOL_REPETARI:
				# tot nimic pe ecran: aplicatia inca nu-si asculta tastele (uneori 4-9 s dupa show()); se urmareste
				# mai departe si tasta pleaca din nou peste ROSU_SEMN_MAXIM_MS, pana la desen, tasta omului sau capat
				u["pasi"], u["vazut"] = 0, 0
				self._rosu_urmarit = u
				self._ceas_rosu_urma.start(ROSU_PAS_MS, False)

	def laIncarcare(self):
		"""Lansatorul incepe o pagina noua (INCARCARE): dupa VK_RED, aplicatia l-a primit si merge mai departe. Filmul
		pornit de pagina de dinainte se opreste (obiectul A/V pleaca odata cu ea)."""
		self._reactieRosu("pagina noua")
		self._avOpreste()

	# ------------------------------------------------ paza

	def _evenimentCanal(self, ev):
		# chemat din Navigation.dispatchEvent: nicio exceptie nu iese
		try:
			if self.nav is None:
				if self._pregatirePornire is not None and ev in self._ev_canal:
					self._anuleazaPregatirea()
				if self._car_asteapta is not None and ev in self._ev_canal:
					self._anuleazaCarusel(motiv="canalul schimbat")
				return
			self._broadcastTrimite()
			if self._av is not None and self._avEveniment(ev):
				return
			if ev in self._ev_canal:
				if self._zap is not None or self._timp() < self._ignora_pana:
					return                     # schimbarea ceruta de aplicatie (setChannel, stop, release)
				if self._pastreazaLaZap():
					return                     # ramane (ascunsa) daca e semnalata si in canalul nou
				if self.serviciu_oprit and self._din_mediu("ref_curent", "") not in ("", self.serviciu_oprit):
					self.serviciu_oprit = None     # omul a ales alt canal: cel oprit de aplicatie nu mai porneste
				self.inchide(motiv="canalul schimbat")
			elif ev in self._ev_ait:
				if self._zap is not None:
					self._verificaZap()
				elif self._zap_om is not None:
					self._verificaZapOm()
				else:
					self._verificaAitAcum()
					self._trimite("app")           # app.ait (de pornit prin dvb://current.ait) dupa AIT-ul nou
			elif ev in self._ev_eit and self.strat and self.legata and self._zap is None and self._zap_om is None:
				p = self._programe_acum()
				if p != self._programe:
					self._programe = p
					self.nav.hbbtvParte("programe", p)
					self._ev({"ev": "programe"})
		except Exception as e:
			_jurnal("eveniment: %s" % e)

	def _verifica(self):
		if self.nav is None:
			self._ceas.stop()
			return
		try:
			self._broadcastTrimite()
			if self.m.in_standby() or self.m.in_timeshift():
				self.inchide(motiv="standby sau timeshift")
				return
			if OPRESTE_LA_INREGISTRARE and self._din_mediu("inregistrare_pornita", False):
				# inregistrarea are intaietate (nevazuta: fara mesaj)
				self.inchide(None if self.fundal else "inregistrare-oprire", motiv="inregistrare")
				return
			if self.fundal and not self._din_mediu("autostart_pornit", False):
				self.inchide(motiv="pornirea automata oprita din setari")
				return
			if not self._din_mediu("hbbtv_pornit", True):
				self.inchide(motiv="HbbTV oprit din setari")
				return
			if self._zap is not None:
				self._verificaZap()
			elif self._zap_om is not None:
				self._verificaZapOm()
			elif (not self.serviciu_oprit and self._av is None and self._timp() >= self._ignora_pana and
					self.m.ref_curent() != self.ref):
				if not self._pastreazaLaZap():
					self.inchide(motiv="canalul schimbat")
					return
			if self.nav is None:
				return
			if self._arata_cerut and self.pornita and not self._asteapta_arata and not self.fundal and self.m.bara_libera():
				self._cereArata()
			# NAV10: aplicatia vazuta cu swap-ul socotit; cea nevazuta pe memoria reala
			mem = self.m.memorie_libera_kb() if self.fundal else self._din_mediu(
				"memorie_cu_swap_kb", None) or self.m.memorie_libera_kb()
			prag = MEMORIE_FUNDAL_KB if self.fundal else MEMORIE_OPRIRE_KB
			if not pePC() and mem is not None and mem < prag:
				if not self.fundal:
					self._din_mediu("anunta_memorie_putina", None)
				_jurnal("memorie libera %d kB, aplicatia se inchide" % mem)
				self.inchide(None if self.fundal else "memorie-oprire", motiv="memorie")
		except Exception as e:
			_jurnal("verificare: %s" % e)

	def inchide(self, mesaj=None, motiv=None):
		if self._recuperareCeruta is not None:
			self._recuperareCeruta = None
			self._ceas_recuperare.stop()
			self.m.arata_incarcare(False)
			self._legaTaste(False)
		self._anuleazaPregatirea()
		"""Aplicatia se inchide (canalul ramane); `mesaj` (cheie din TEXTE) se arata dupa; `motiv` numai in jurnal."""
		if motiv != "canalul schimbat":
			self._anuleazaRosuDupaOprire()
		if self.nav is None:
			return
		if mesaj and not self._mesaj:
			self._mesaj = mesaj
		if motiv and not getattr(self, "_motiv", None):
			self._motiv = motiv
		# imaginea canalului pe tot ecranul INAINTE ca navigatorul sa-si goleasca stratul: altfel, intre golire si
		# laOprit (oprirea WebKit, iesirea procesului), se vede o clipa imaginea mica din fereastra aplicatiei (masurat pe
		# receptor: 200 ms)
		mica = self._video_pus is not None
		self._inchidere = True
		if self._av is not None:
			self._av.pop("cauta_amanat", None)
		self._aplicaFereastra()
		if mica and self._video_pus is None:
			self._din_mediu("asteapta_ms", None, INCHIDERE_ASTEAPTA_MS)
		self.nav.opreste()

	# ------------------------------------------------ lansator.Ascultator

	def laPas(self, pas, procent):
		if self.nav is not None and pas == "pornire" and not self.fundal:
			self.m.arata_incarcare(True)

	def poateArata(self):
		"""Fara strat (H2): prima pagina se arata pe loc, daca bara e libera. O aplicatie pornita automat nu se poate
		tine ascunsa fara strat: se opreste (si nu se mai incearca pe acest canal)."""
		self.m.arata_incarcare(False)
		if self.fundal:
			_jurnal("pornirea automata cere stratul HbbTV; aplicatia se opreste")
			self._automat_refuzat = self.ref
			return False
		if not self.m.bara_libera():
			_jurnal("alta fereastra peste bara; aplicatia nu se arata")
			return False
		self.m.ascunde_bara()
		return True

	def laPrimaPaginaAscunsa(self):
		"""Cu strat: prima pagina a venit, aplicatia ramane ascunsa pana la show() (fereastra mica ramane). Pornita automat
		: ramane nevazuta (fara cadre) pana la ROSU, fara termen si fara VK_RED."""
		if self.nav is None:
			return
		self.pornita = True
		self._verificaDesenul()
		if self.fundal:
			self._vizibil(False)
			_jurnal("aplicatia pornita automat e gata, ascunsa (ROSU o arata)")
			return
		self._asteapta_arata = True
		self._ceas_arata.start(TERMEN_ARATA_MS, True)
		if self.autostart:
			self._rosu_de_trimis = True
			self._ceas_rosu.start(ROSU_FARA_ARATA_MS, True)   # rezerva: aplicatia care se arata abia la ROSU
		if self._arata_cerut:
			self._cereArata()

	def laAratat(self):
		self.aratat = True
		self.pornita = True
		_jurnal("aplicatia e pe ecran")
		if self.autostart and not self.strat:
			self._ceas_rosu.start(ROSU_DUPA_MS, True)

	def laEcranInapoi(self):
		self.m.redeseneaza()

	def laCerere(self, fel, date):
		if self.nav is not None:
			self.nav.reia()

	def laFavorit(self, adresa, titlu):
		pass

	def _verificaDesenul(self):
		"""GL a cazut in procesul web (randul "REZERVA procesor proces-web-cazut": Skia nu merge pe Mali-450):
		aplicatiile urmatoare pornesc direct pe procesor, fara pornirea pierduta (pana la repornirea enigma2)."""
		rezerva = str(getattr(self.nav, "rezerva", "") or "")
		if "proces-web-cazut" in rezerva and not self._desen_procesor:
			self._desen_procesor = True
			_jurnal("GL a cazut: aplicatiile urmatoare pornesc direct pe procesor")

	def laOprit(self, motiv):
		self._verificaDesenul()
		self._legaTaste(False)
		self._ceas.stop()
		self._ceas_rosu.stop()
		self._ceas_rosu_urma.stop()
		self._ceas_arata.stop()
		self._ceas_anunt.stop()
		self._ceas_incarca.stop()
		self.m.asculta_nav(self._evenimentCanal, False)
		self.m.arata_incarcare(False)
		# caruselul aplicatiei (daca a venit din el): cititorul, serverul si dosarul pleaca la orice inchidere
		self._ceas_carusel.stop()
		self._car_asteapta = None
		self._opresteCarusel()
		nav, self.nav = self.nav, None
		# inainte de _gol(): aplicatia pornise (prima pagina venise) sau se vazuse pe ecran macar o data
		pornita, vazuta = self.pornita, self.aratat or self._aratata_vreodata
		self.aratat = False
		nevazuta, ref = self.fundal, self.ref
		mesaj, self._mesaj = self._mesaj, None
		motiv_jurnal, self._motiv = getattr(self, "_motiv", None), None
		url, agent = self._url, self._agent
		self._avOpreste()                      # filmul aplicatiei se opreste odata cu ea
		self._decodorOpreste()                 # <video>: dreptul pe decodor inapoi, procesele ramase cu el oprite
		self._aplicaFereastra()                # imaginea canalului pe tot ecranul la orice inchidere (si la cadere)
		self._pornesteServiciu()
		self._gol()
		if nav is not None:
			curata = getattr(self.m, "dateOprire", None)
			if curata is not None:
				curata()
		_jurnal("inchisa (%s%s)" % (motiv or mesaj or motiv_jurnal or "de om", ", era nevazuta" if nevazuta else ""))
		if nevazuta:
			# pornita automat si nevazuta: niciun mesaj; se reporneste numai dupa o inchidere data de canal (zap); orice
			# alta (destroyApplication, eroare, paza, cadere, locul cedat) o opreste pe acest canal pana la urmatorul zap
			if motiv is not None or mesaj or motiv_jurnal not in INCHIDERI_DE_CANAL:
				self._automat_refuzat = ref
		elif mesaj:
			self.m.mesaj(text_mesaj(mesaj, _))
		elif motiv is not None and nav is not None:
			# "nu a pornit" numai cand chiar nu a pornit; o aplicatie care a pornit (SAT.1 Gold: pe ecran 7 s, apoi
			# caderea navigatorului) "s-a inchis"
			L = self.m.lansator()
			eroare = L.textEroare(motiv, _)
			# fara prima pagina: motivul adevarat, daca se afla (adresa inexistenta, pagina mutata, fara internet ...);
			# NAV10: navigatorul care lipseste sau se instaleaza acum are motivul stiut, fara cercetare pe internet
			if pornita or motiv in MOTIVE_NAVIGATOR_LIPSA or not self._spuneMotivul("nu-a-pornit", url, agent, baza=eroare):
				self.m.mesaj(text_mesaj("s-a-inchis" if pornita else "nu-a-pornit", _) + "\n\n" + eroare)
		elif motiv_jurnal == "destroyApplication" and not vazuta and nav is not None:
			# aplicatia s-a inchis singura inainte sa se arate: altfel omul vede numai fereastra "se porneste" disparand
			if not self._spuneMotivul("s-a-inchis-singura", url, agent):
				self.m.mesaj(text_mesaj("s-a-inchis-singura", _))
		if self._ascultare_automata:
			# ETSI TS 102 796 cap. 6.2.2.3: dupa iesirea aplicatiei porneste din nou cea AUTOSTART (aici ascunsa); dupa un
			# zap, cea a canalului nou
			self._ceas_automat.start(AUTOMAT_DUPA_MS, True)


_CONTROLOR = []


def stareAsistenta():
	"""Fotografia de acum, pe firul enigma2; citirea nu porneste aplicatia sau controlorul."""
	if not _CONTROLOR:
		return {"controlor": False, "navigator": False}
	c = _CONTROLOR[0]
	u = c._rosu_urmarit or {}
	return {"controlor": True, "navigator": c.nav is not None,
		"aratata": bool(c.aratat), "pagina_pornita": bool(c.pornita),
		"strat": bool(c.strat), "fundal": bool(c.fundal), "taste": bool(c._taste),
		"masca_taste": c.masca, "asteapta_arata": bool(c._asteapta_arata),
		"rosu_trimis_la": c._rosu_trimis_la, "rosu_de_trimis": bool(c._rosu_de_trimis),
		"rosu_in_asteptare": bool(c._rosu_in_asteptare), "rosu_repetari": u.get("repetari", 0),
		"decodor_imprumutat": bool(c._decodor_imprumutat), "film_av": c._av is not None}
_ASCULTA_TRADUCEREA = []


def traducere_pagina(cheie):
	""""traducere" pentru config-ul paginii: {port, cheie} cand "Tradu HbbTV" e pornita (port 0 cand interfata web nu
	asculta: atunci scriptul paginii traduce numai prin puntea lansatorului 0.7.0), altfel None (fara cheie sau fara
	modulul traducerii: nimic)"""
	if not cheie:
		return None
	try:
		from Components import HdsTraducereTexte
		if not HdsTraducereTexte.poartaDeschisa("hbbtv"):
			return None
		web = sys.modules.get("Plugins.Extensions.HdsWebControl.plugin")
		port = int(web.portFolosit()) if web is not None else 0
	except Exception as e:
		_jurnal("traducerea: %s" % e.__class__.__name__)
		return None
	if not 0 < port < 65536:
		port = 0
	return {"port": port, "cheie": cheie}


TRADU_ID = re.compile(r"^[0-9a-z]{1,16}$")
TRADU_MAX_TEXTE = 60          # ca la HdsWebControl/traducere_hbbtv_web.py
TRADU_MAX_TEXT = 1500


def raspuns_traducere(cerere, X=None):
	"""cererea paginii ({"t": [texte]}) -> raspunsul, ca la interfata web: {"result": True, "t": [traducerea | 0 | None]}
	(0 = ramane originalul, None = inca se traduce: pagina cere din nou mai tarziu), {"result": False, "oprit": True}
	cand setarea e oprita sau niciun serviciu nu e gata, {"result": False} pentru o cerere gresita. Nu arunca."""
	texte = cerere.get("t") if isinstance(cerere, dict) else None
	if not isinstance(texte, list) or len(texte) > TRADU_MAX_TEXTE or not all(isinstance(t, str) and len(t) <= TRADU_MAX_TEXT
			for t in texte):
		return {"result": False}
	try:
		if X is None:
			from Components import HdsTraducereTexte as X
		if not X.poartaDeschisa("hbbtv"):
			return {"result": False, "oprit": True}
		lista, stare = X.traduceri("hbbtv", texte)
	except Exception as e:
		_jurnal("traducerea: %s" % e.__class__.__name__)
		return {"result": False, "oprit": True}
	if stare == X.STARE_OPRIT:
		return {"result": False, "oprit": True}
	rez = []
	for t, v in zip(texte, lista):
		if v is None:
			rez.append(None)
		elif v == t or not v:
			rez.append(0)
		else:
			rez.append(v)
	return {"result": True, "t": rez}


def _asculta_traducerea(c):
	"""o singura data: controlorul afla cand se schimba setarile traducerii (config trimis din nou)"""
	if _ASCULTA_TRADUCEREA:
		return
	try:
		from Components import HdsTraducereTexte
		HdsTraducereTexte.ascultaSchimbarile(c._laTraducere)
		_ASCULTA_TRADUCEREA.append(True)
	except Exception as e:
		_jurnal("traducerea: %s" % e.__class__.__name__)


def cheieTraducere():
	"""cheia aplicatiei HbbTV de acum pentru traducerea textelor (HdsWebControl/traducere_hbbtv_web.py), sau None
	cand nu ruleaza nicio aplicatie"""
	if not _CONTROLOR or _CONTROLOR[0].nav is None:
		return None
	return _CONTROLOR[0]._cheie_trad


def controlor(session):
	if not _CONTROLOR:
		mediu = Mediu(session)
		c = Controlor(mediu)
		mediu.inregistrare_pornita()
		_CONTROLOR.append(c)
	elif _CONTROLOR[0].m.session is not session:
		c = _CONTROLOR[0]
		vechi = getattr(getattr(c.m.session, "nav", None), "event", ())
		nou = getattr(getattr(session, "nav", None), "event", None)
		if vechi is not nou:
			for functie in tuple(vechi):
				if getattr(functie, "__self__", None) is c:
					vechi.remove(functie)
					if nou is not None and functie not in nou:
						nou.append(functie)
		c.m.session = session
		c.m.inregistrare_pornita()
	return _CONTROLOR[0]


def porneste(session):
	"""O singura data, la pornirea enigma2 (mytest.py): fereastra video lasata mica de o aplicatie HbbTV inainte de o
	cadere a interfetei se pune pe tot ecranul, dosarul caruselului ramas se sterge, iar controlorul asculta canalul redat pentru pornirea automata
	(nu face nimic cat setarea e oprita)."""
	video_intreg_la_pornire()
	try:
		Mediu(session).decodor_la_pornire()   # <video> (HVA-075): dupa o cadere, video0/audio0 inapoi la root
	except Exception as e:
		_jurnal("decodorul la pornire: %s" % e)
	try:
		# caruselul ramas de la o cadere a interfetei. Modulul serverului (http.server, socketserver, demux-ul
		# caruselului) se importa numai cand chiar a ramas ceva: importul tinea firul interfetei 5-7 s la fiecare
		# pornire (randul paznicului get_data <- porneste, 0.7.5), ca sa nu gaseasca de obicei nimic de sters
		if os.path.lexists(DOSAR_CARUSEL_RAMAS):
			_server().curata(DOSAR_CARUSEL_RAMAS)
	except Exception as e:
		_jurnal("caruselul ramas: %s" % e)
	c = controlor(session)
	c.porneste_ascultarea()
	return c


def setari_salvate():
	"""Dupa salvarea setarilor navigatorului (televizorul: ecrane.HdsNavigatorSetari.salveaza; web:
	navigator_web.seteaza): HbbTV oprit -> orice aplicatie HbbTV se inchide pe loc; pornirea automata oprita -> cea
	nevazuta se inchide, pornita -> se verifica pe canalul de acum. Notificarile config nu ajung aici la salvare
	(changedFinal vine din onDeselect, iar din web deloc), de aceea chemarea e directa."""
	if not _CONTROLOR:
		return
	c = _CONTROLOR[0]
	if not c._din_mediu("hbbtv_pornit", True):
		c.laSetareaHbbtv(False)
		return
	c.laSetareaAutomata(c._din_mediu("autostart_pornit", False) or c._din_mediu("canal_virtual", False))


def apasaRosu(bara):
	"""Din Screens/InfoBar.py: 1 cand ROSU a facut ceva, 0 cand tasta trebuie sa mearga mai departe."""
	try:
		return controlor(bara.session).rosu(bara)
	except Exception as e:
		_jurnal("ROSU: %s" % e)
		return 0


def deschisa():
	"""Aplicatia HbbTV e deschisa (sau porneste) acum, pornita de om sau aratata cu ROSU (nu cea pornita automat si inca
	nevazuta)."""
	return bool(_CONTROLOR and _CONTROLOR[0].nav is not None and not _CONTROLOR[0].fundal)


def ultima():
	"""Pentru web (/api/browser): motivul ultimei aplicatii HbbTV care nu a pornit, s-a inchis singura sau nu s-a
	aratat: {"motiv", "text" (netradus, cheia din TEXTE), "ora"}, sau None. Fara adrese."""
	if not _CONTROLOR or not _CONTROLOR[0]._ultima:
		return None
	return dict(_CONTROLOR[0]._ultima)
