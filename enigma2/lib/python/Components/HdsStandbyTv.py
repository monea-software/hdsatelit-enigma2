# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsStandbyTv.py: iesirea HDMI si televizorul cat receptorul e in standby (config.hds_standby).
#
# Iesirea HDMI: /proc/stb/hdmi/output primeste „off” / „on” (fara „\n”); se citeste gol, deci starea iesirii se ia din
# starea driverului HDMI, /proc/msp/hdmi0: PhyOutputEnable YES / NO (si RunStatus OPEN START / OPEN STOP).
#   - intrarea in standby (Screens/Standby.py, dupa ce inStandby e pus): intai CEC catre televizor (daca e ales), apoi
#     /proc/stb/power/vfd dupa afisajul din fata („1” = afisajul ramane cum e, „0” = afisajul se goleste si textele
#     urmatoare nu se mai arata pana la „on”), apoi „off”. Un semn in /tmp (tmpfs) spune ca iesirea e oprita de noi.
#   - paza: platforma reporneste singura iesirea la fiecare conectare a televizorului (aprinderea televizorului
#     coboara si urca HPD), fara sa tina seama de „off”. Cat standby-ul e deschis si numai dupa un „off” scris de noi,
#     un eTimer citeste hdmi0 la PAZA_MS; daca PhyOutputEnable e iar YES, scrie din nou vfd si „off”. Cel mult
#     PAZA_LIMITA rescrieri pe ora (un televizor care face HPD in bucla nu tine receptorul ocupat), cu un rand in
#     jurnal la depasire. Fara /proc/msp/hdmi0 (alt receptor) nu exista paza.
#   - iesirea din standby (Screens/Standby.py, inaintea pornirii canalului): paza oprita, „on” (numai daca „off” e al
#     nostru), semnul sters, apoi CEC (daca e ales si trezirea nu e de la un temporizator) si o privire HdmiColors
#     curand (Components/VideoOutput.py), ca o scriere YCbCr sa cada in aceleasi secunde cu pornirea iesirii.
#   - pornirea enigma2 (mytest.py): intentia actualizarii de revenire in standby intra devreme in coada existenta,
#     cu HDMI oprit. Fara aceasta intentie, iesirea ramasa oprita de instanta precedenta se reporneste.
#   - oprirea completa (Screens/Standby.py, TryQuitMainloop cu 1, chiar inainte de quitMainloop; nu la repornire): cu
#     „Stinge si televizorul (CEC)” aleasa, acelasi mesaj ca la intrarea in standby, apoi cel mult OPRIRE_ASTEAPTA_S
#     pana termina scrierea si OPRIRE_LINIE_S cat pleaca mesajul pe fir (la iesirea enigma2 nodul se inchide, iar
#     close() opreste CEC in driver). Din standby nimic: televizorul l-a primit la intrarea in standby.
#
# CEC, scris aici peste nodul driverului /dev/hdmi_cec (un singur deschizator: close() opreste CEC in driver oricine
# l-ar mai tine deschis, deci nimic altceva din imagine nu deschide nodul):
#   - open() porneste CEC in driverul HDMI: driverul isi cauta singur o adresa logica libera si anunta el insusi
#     <Report Physical Address> catre toti; close() opreste CEC;
#   - write(): [destinatia, lungimea (codul + parametrii), codul, parametrii...], sursa o pune driverul; intoarce 0 cand
#     CEC nu e gata (mesaj netrimis, fara eroare), altfel numarul de octeti, fara sa stie daca televizorul a confirmat;
#   - ioctl(fd, 0) goleste coada mesajelor primite; ioctl(fd, 1, 4 octeti) da [adresa logica, adresa fizica (doi
#     octeti), adresa logica];
#   - read(): un flux de octeti cu mesajele primite, inregistrari [destinatia, lungimea (codul + parametrii), codul,
#     parametrii...]; primul octet e destinatia (adresa noastra sau 0x0F), cine a trimis nu se afla; read() intoarce 0
#     cand nu e nimic (nu blocheaza). poll() nu e trezit cand vine un mesaj, deci mesajele se citesc cu un eTimer
#     (CITIRE_MS) cat nodul e deschis. Pe placile familiei libreader (V10, Octagon SF8008 si MINI: driverul hi_hdmicec
#     al SDK-ului producatorului) driverul se poarta altfel (masurat pe un Octagon SF8008 Supreme, 0.7.1):
#       - read() care cere mai mult decat un mesaj (read(fd, 256)) intoarce EFAULT, scrie in jurnalul nucleului
#         "hdmicec_read: no enough data to receive" (kern.warn) si lasa mesajul in coada: asa nu se primea nimic, coada
#         ramanea plina, poll(0) arata mereu un mesaj si citirea la 100 ms dadea 10 randuri pe secunda;
#       - read() pe coada goala asteapta un mesaj (nu tine seama de O_NONBLOCK; "hdmicec read: receive cmd error" cand
#         e intrerupt), iar open, poll, ioctl, write si close pe acelasi nod asteapta dupa el;
#       - poll(0) arata corect daca e un mesaj in coada (nimic pe coada goala, POLLIN|POLLPRI cu un mesaj);
#       - primul octet al mesajului e cel care l-a trimis (0 = televizorul), si la mesajele catre toti.
#     Acolo un mesaj se citeste numai cand poll(0) il arata, cate unul: antetul (2 octeti), apoi exact lungimea lui;
#     dupa fiecare mesaj iar poll(0). Fara citiri "de control" cand poll nu arata nimic: una ar astepta in driver.
#     Tot acolo firul principal nu face NICIUN apel in driver: pe firul principal o citire care asteapta oprea interfata.
#     Toate apelurile pe nod si citirea adresei din /proc/msp/hdmi0_sink le face, pe rand, firul de lucru CEC (FirCec);
#     firul principal pune cererile in coada si ia rezultatele gata la pasii citirii, asteptand cel mult
#     CITIRE_ASTEAPTA_S (pasul citirii nu asteapta: il ia un ceas dupa PRELUARE_MS). Un apel care nu se intoarce in
#     CITIRE_BLOCATA_S, cu firul de lucru chiar in driver, opreste CEC pana se intoarce
#     (nimic nu mai pleaca spre nod, nici ce era in coada; firul ramas in driver e de fundal si nu-l asteapta nimeni)
#     si apare in pagina web ca "nu raspunde". 0.7.5 CEZ (lordjedy, SF8008: CEC oprit dupa un zap greu, pana la
#     repornirea interfetei): starea firului de lucru se citeste din /proc/self/task/<tid>/wchan; in futex (GIL-ul tinut
#     de firul principal la zap, coada) sau ruland, CEC nu se opreste, numai un rand "lent" in jurnal; un apel intors,
#     oricat a durat, nu mai opreste CEC; iar CEC oprit se reia singur cand apelul din driver se intoarce (randul
#     "reluat" in jurnalul CEC, anuntul pleaca din nou). Adresa fizica se tine minte dupa prima citire buna.
# Numele: cel scris in setari (config.hds_standby.nume_tv) sau, gol, modelul citit pe receptor (model= din
# /etc/hdsatelit-model, altfel /usr/lib/enigma.info), simplificat: fara diacritice, numai ASCII, fara primele cuvinte
# (marca) cat e mai lung de NUME_MAX: "Amiko Viper 4K V20" -> "Viper 4K V20". /proc/stb/info/model nu se foloseste:
# driverul de aici da acolo un nume fals de compatibilitate. Pachetul HDMI SPD (numele sursei in infoframe) nu se
# trimite: driverul il trimite numai cu atributul pus de demonul platformei, care il tine oprit.
# Nodul e deschis tot timpul pe un receptor care il are: numele receptorului pe televizor (lista intrarilor HDMI) vine
# numai prin CEC. Partea pornita din fabrica e cea mai mica de care e nevoie pentru nume si nu schimba nimic pe
# televizor: dupa deschidere (ANUNT_MS) <Report Physical Address> 0x84 si <Set OSD Name> 0x47 (repetate la
# ANUNT_REPETA_MS cat CEC nu e gata), numele din nou la schimbarea setarii, si raspunsuri numai la intrebarile puse
# receptorului: <Give OSD Name> 0x46 -> numele, <Give Physical Address> 0x83 -> 0x84, <Give Device Power Status> 0x8F
# -> <Report Power Status> 0x90 (pornit sau standby), <Get CEC Version> 0x9F -> <CEC Version> 0x9E (1.3a),
# <Give Device Vendor ID> 0x8C -> <Feature Abort> (nu avem un cod de producator). Raspunsurile merg catre televizor
# (0), fiindca sursa intrebarii nu se afla. Mesajele catre toti si celelalte coduri nu primesc raspuns; din calea
# numelui nu pleaca niciodata <Standby>, <Image View On>, <Active Source> sau <Inactive Source>.
# Telecomanda televizorului (setarea "Comanda din telecomanda televizorului", config.hds_standby.cec_telecomanda, Da din
# fabrica): <User Control Pressed> / <User Control Released> de la televizor devin tastele telecomenzii receptorului
# (TASTE_CEC: codul CEC -> codul Linux al tastei Viper) pe calea obisnuita a tastelor (eRCMapper.inject), deci merg in
# toate ecranele si in aplicatia HbbTV; aceeasi tasta din nou = repetarea, iar fara repetare sau ridicare in ELIBERARE_MS
# tasta se ridica singura. OK scurt = OK; OK tinut OK_LUNG_MS = panoul "Mai multe taste" (ChoiceBox), cu tastele
# receptorului pe care telecomanda televizorului nu le are si tabelul tastelor (TextBox). Puterea si volumul de la
# televizor nu se trimit receptorului. <Menu Request> -> <Menu Status>; dupa fiecare <Active Source> al nostru,
# <Menu Status> "activat" (receptorul cere tastele). Versiunea CEC: 1.4. Compatibilitate cu televizorul: vezi
# COMPATIBILITATE_TV (codul de producator si legatura facuta prin comenzile proprii ale televizorului, cat tastele
# televizorului sunt pornite). Sursa activa se afla NUMAI din mesaje (Rsen din
# hdmi0 nu arata intrarea aleasa: ramane YES si cat televizorul e pe sursa lui), cu trei stari (Cec.activ): True = pe
# noi (<Set Stream Path> / <Routing Change> / <Routing Information> spre adresa noastra, o tasta de la televizor),
# False = stiut ca nu (<Active Source> al altcuiva, alta cale, <Standby> de la televizor, intrarea noastra in standby),
# None = nu se stie (la pornirea enigma2, pana vine un mesaj). Dupa primul anunt bun, o data, <Request Active Source>
# 0x85 catre toti: aparatul de pe ecran (sau televizorul, pe tunerul lui) raspunde cu <Active Source> si starea devine
# False; fara raspuns ramane None. <Active Source> numai cand televizorul arata intrarea noastra: la mesajele
# de mai sus, la <Request Active Source> daca suntem sursa, la trezirea facuta de om daca eram sursa la intrarea in
# standby si nimic nu a spus altfel intre timp; la pornire nimic. Nu aprinde si nu muta televizorul. Adresa logica o
# alege driverul (Viper 4K V20: 4, playback; Octagon SF8008: 3, tuner); tipul din <Report Physical Address> e cel al
# adresei (TIP_DUPA_LOGICA, ca OE-Alliance; 0.7.5 CEC2, inainte mereu playback). Cat setarea e pornita, mesajele se
# citesc la CITIRE_RAPIDA_MS.
# Setarile de standby (Stinge si televizorul, Porneste televizorul la trezire) folosesc acelasi nod: <Standby> 0x36
# catre televizor la intrarea in standby si la oprirea completa cand receptorul e pe ecran SAU nu se stie (0.7.5:
# inainte numai cand era stiut pe ecran, deci dupa o pornire fara nicio tasta a televizorului pleca numai <Inactive
# Source> si televizorul ramanea aprins, Wlad, forum 948); numai cand se stie ca televizorul arata altceva, doar
# <Inactive Source> 0x9D. <Image View On> 0x04 catre televizor si <Active Source> 0x82 catre toti la iesire. Adresa
# fizica: CECAddr din /proc/msp/hdmi0_sink (EDID-ul televizorului), altfel ioctl 1.
# Televizorul -> receptorul (0.7.5, cererea lui wlad-sat, forum 1209; ca handle_tv_standby / handle_tv_wakeup din
# OE-Alliance, fara setare noua):
#   - receptorul in standby si televizorul alege intrarea lui (<Set Stream Path> / <Routing Change> / <Routing
#     Information> spre adresa noastra, de pilda la aprinderea televizorului pe intrarea receptorului sau din lista
#     SIMPLINK / Anynet+): receptorul se trezeste, cat „Comanda din telecomanda televizorului” e Da (din fabrica);
#     0.8.0 CRW0: setarea "Porneste receptorul cand televizorul ii alege intrarea" (config.hds_standby.cec_trezire_cale,
#     Da din fabrica) o poate opri: pe Nu receptorul ramane in standby, cu randul "trezire_ignorata" in jurnalul CEC. La
#     orice iesire din standby, randul cu motivul (noteazaTrezirea: tasta POWER, CEC si mesajul, web, asistenta, temporizator)
#     in jurnalul interfetei, in jurnalul CEC, in hds-zap.log si hds-hdmi.log si in /api/standby-tv (ultima_trezire);
#   - televizorul se stinge (<Standby> de la televizor, catre toti sau catre noi) cand receptorul era pe ecran sau nu se
#     stie: receptorul intra si el in standby, numai cu „Stinge si televizorul (CEC)” aleasa (se sting impreuna). Nu
#     cat receptorul e deja in standby, se opreste sau tocmai s-a trezit (TREZIT_PAUZA_S: televizorul inca se stinge),
#     si nici cat se incearca aprinderea televizorului (cel mult APRINDERE_TERMEN_S; proba pe Viper 4K V20 + LG: LG-ul
#     care abia se stingea a trimis <Standby> la 23 s dupa trezire, iar receptorul trezit de om intra singur in standby).
#   - televizorul trece de pe receptor pe alta intrare sau pe o aplicatie a lui (Wlad, forum 948 #2214: YouTube pe
#     televizor; ca handle_tv_input + handle_tv_delaytime din OE-Alliance, dar o singura setare, Da/Nu, „Standby cand
#     televizorul trece pe alta sursa (CEC)”, config.hds_standby.cec_alta_sursa, Nu din fabrica): <Active Source> al
#     altcuiva, <Set Stream Path> / <Routing Change> / <Routing Information> spre alta adresa, cat receptorul era pe
#     ecran (activ True, un <Routing Change> care pleaca de la adresa noastra, sau activ None si mesajul nu e raspunsul
#     la intrebarea noastra <Request Active Source> din ultimele RASPUNS_SURSA_S). Receptorul intra in standby dupa
#     ALTA_SURSA_PAUZA_S, numai daca televizorul nu s-a intors intre timp pe receptor (activ tot False): o comutare
#     scurta nu-l opreste. La intrarea in standby pleaca numai <Inactive Source> (televizorul arata altceva, nu se
#     stinge). LG trimite la trecerea pe o aplicatie <Routing Change> 1.0.0.0 -> 0.0.0.0 si <Active Source> 0.0.0.0.
#   Pe familia libreader primul octet al mesajului e cel care l-a trimis, deci un mesaj catre toti nu are 0x0F:
#   <Standby> se trateaza la fel, oricare ar fi primul octet. Totul pe firul principal (_primit vine din _preia).
# Aprinderea televizorului (0.7.5 b, Wlad, forum 948 #2116/#2118, V10 + LG: „am pornit receptorul din oprit complet si
# televizorul nu s-a aprins”): cu „Porneste televizorul la trezire (CEC)” aleasa, la trezirea facuta de om SI la pornirea
# reala a receptorului (sistemul pornit de cel mult PORNIRE_UPTIME_S, nu repornirea interfetei, nu trezirea de la ceas,
# nu cand interfata porneste in standby; primul pas dupa PORNIRE_DUPA_MS), <Image View On> + <Active Source> se trimit din
# nou la APRINDERE_REPETA_MS (de la a doua oara si <Give Device Power Status>) pana cand: televizorul spune ca e pornit
# (<Report Power Status> pornit, o tasta a lui, alegerea intrarii noastre), sau HDMI e sus (Rsen YES), adresa fizica se
# stie si mesajul a plecat; ori pana trece APRINDERE_TERMEN_S, receptorul intra in standby sau televizorul arata alta
# intrare. Rsen YES (si cele doua trimiteri bune fara /proc/msp/hdmi0) nu opresc aprinderea daca televizorul a raspuns dupa
# inceput ca e in standby sau abia se aprinde (<Report Power Status> 01/02/03): pe LG-ul receptorului de probe Rsen ramane YES si cu
# televizorul stins (proba pe receptor), iar aprinderea se oprea dupa o trimitere, cu televizorul inca stins.
# La LG HPD cade ~5 s cand televizorul se aprinde (AS5): un singur mesaj trimis atunci se pierdea. Un rand in
# jurnal la inceput si unul la sfarsit (ce s-a trimis, de cate ori, de ce s-a oprit), si intrarea „aprindere” in jurnalul CEC.
# Codul televizorului (pentru legatura SIMPLINK): si fara intrebarea noastra, cand e sigur al televizorului (pe familia
# libreader primul octet 0) sau e un cod din COMPATIBILITATE_TV. Altfel, la LG (Wlad, AS5), televizorul isi trimitea codul
# primul, receptorul il arunca si raspundea la <Give Device Vendor ID> cu <Feature Abort>, iar LG dadea apoi numai
# tastele de baza (sageti, OK, inapoi).
#
# Toate scrierile si citirile sunt prinse; erorile merg in jurnal, cel mult JURNAL_PE_CHEIE randuri de acelasi fel.
# Jurnalul CEC (Cec.jurnalCec, in memorie, ultimele JURNAL_CEC_MAX intrari, citit prin jurnalCec() si
# /api/standby-tv?jurnal=1): fiecare mesaj primit si trimis si fiecare tasta data mai departe, cu ora; plus de cate ori
# coada driverului a fost golita dupa un inceput de neinteles (golite). Arata ce trimite televizorul la apasari repezi,
# cand ajung tastele si unde se pierd, fara un al doilea cititor al nodului (care ar fura mesajele).
# 0.7.5: acelasi jurnal (o stare pe un rand, apoi ultimele JURNAL_TMP_RANDURI intrari) si in /tmp/hds-cec.txt, scris
# cel mult o data la JURNAL_TMP_MS dupa o intrare noua (tmpfs). Asistenta il citeste cu operatia existenta „citeste”
# (/tmp e in tiparul ei), deci proba CEC se face la omul care are televizorul, fara web, fara SSH, fara operatie noua.
# 0.7.6 (CVZ): un anunt primit identic cu intrarea de dinainte (MESAJE_STRANSE: <Device Vendor ID>, <Report Physical
# Address>; acelasi mesaj, aceeasi destinatie, aceleasi date) nu face intrare noua: intrarea veche primeste repetat=N si
# ultima=ora ultimului. Un LG stins trimite catre toti <Device Vendor ID> la ~10 s fara oprire (Viper 4K V20, 15.11.2026),
# iar cele 200 de randuri ale fisierului se umpleau numai cu el in ~34 de minute. Nu e o intrebare pentru receptor (LG nu
# trimite <Give Device Vendor ID>, iar OE-Alliance nu raspunde la 0x87), deci nu se trimite nimic in plus.
# PRF0212B (repausul interfetei, 02.12.2026): pe .129 ceasul citirii batea de 10 ori pe secunda cat tastele
# televizorului sunt pornite (din fabrica), chiar fara niciun mesaj. Pe nodul obisnuit (nu familia libreader, unde
# firul principal nu atinge nodul) citirea vine acum si la cerere: un eSocketNotifier pe nod (poll, citire) cheama pasul
# citirii cand driverul are un mesaj. Antetul de mai sus spune ca poll() nu era trezit pe placa masurata atunci, deci
# notificatorul trebuie intai sa se dovedeasca: ceasul ramane la intervalul de pana acum (100 / 400 ms) pana cand
# notificatorul a adus singur EVENIMENT_PROBA mesaje, fara niciun mesaj ratat; abia apoi ceasul trece la
# CITIRE_LENTA_MS (plasa de siguranta) si tastele vin pe loc, fara ceas. Datele gasite de ceas reiau proba si intervalul
# rapid, fara oprirea notificatorului: cele 20 ms nu dovedesc o tura de poll intr-o bucla ocupata. Numai EVENIMENT_GOALE
# treziri la rand fara nimic de citit opresc notificatorul (un poll care arata mereu date ar invarti bucla).
# Caile se pot muta sub un dosar cu HDS_PROBA_STANDBY_TV (emulatorul si probele de pe PC). Fisierul nu importa nimic
# din enigma2 la incarcare: probele de pe PC il folosesc direct.

import errno
import io
import os
import re
import sys
import time
try:
	import unicodedata          # in imagine e in lib-dynload; fara el, numai diacriticele romanesti de mai jos
except ImportError:
	unicodedata = None

# literele romanesti (si s, t cu sedila, scrierea veche) fara semne, cand unicodedata lipseste
FARA_DIACRITICE = dict((ord(a), b) for a, b in zip(
	u"\u0103\u00e2\u00ee\u0219\u021b\u015f\u0163\u0102\u00c2\u00ce\u0218\u021a\u015e\u0162", u"aaiststAAISTST"))

IESIRE_REL = "/proc/stb/hdmi/output"
VFD_REL = "/proc/stb/power/vfd"
HDMI0_REL = "/proc/msp/hdmi0"
SINK_REL = "/proc/msp/hdmi0_sink"
CEC_REL = "/dev/hdmi_cec"
CEC_DREAM_REL = "/dev/misc/hdmi_cec0"   # Dreambox (DM900/DM920): alt nod, numai ioctl (NodCecDream, mai jos)
SEMN_REL = "/tmp/hds-hdmi-oprit"
MODEL_REL = "/etc/hdsatelit-model"
ENIGMA_INFO_REL = "/usr/lib/enigma.info"
JURNAL_TMP_REL = "/tmp/hds-cec.txt"     # jurnalul CEC si pentru asistenta (op „citeste”), in tmpfs

OPRIRE_ASTEAPTA_S = 0.5     # oprirea completa: cat asteapta scrierea CEC (firul de lucru CEC) inainte de quitMainloop
OPRIRE_LINIE_S = 0.35       # ... si apoi cat pleaca mesajele pe fir: 0.7.5 CEC4, doua <Standby> (catre televizor si catre
                            # toti), ~52 ms pe fir fiecare + 17 ms pauza, plus reincercari de ~60 ms; pe SF8008 write() se
                            # intoarce in 0-18 ms, inainte ca mesajul sa plece (masurat pe SF8008, ms= in randul "trimis")
TEXT_OPRIRE_S = 1.0         # 0.7.7 (OSD): „Receptorul se oprește...” (Screens/Standby.py) sta pe ecran macar atat inainte
                            # de „off” pe HDMI; timpul CEC de mai sus intra in el. CEC poate stinge televizorul mai devreme.
PAZA_MS = 2500
STANDBY_PORNIRE_VALABIL_S = 600  # vechimea maxima a intentiei tmpfs, nu o intarziere a pornirii
PAZA_LIMITA = 30            # rescrieri ale lui „off” pe ora
CULORI_DUPA_MS = 2000       # privirea HdmiColors dupa „on”
SURSA_DUPA_TREZIRE_MS = 6000  # dupa trezire: <Active Source> din nou (daca eram sursa), cand imaginea a pornit
NUME_DUPA_MS = 2000         # numele nou pleaca la televizor la atat dupa ultima schimbare a setarii
ANUNT_MS = 3000             # anuntul CEC dupa deschiderea nodului
ANUNT_REPETA_MS = 5000      # anuntul din nou cat CEC nu e gata (write = 0)
ANUNT_INCERCARI = 12
CITIRE_MS = 400             # citirea mesajelor primite, cat nodul e deschis
CITIRI_PE_PAS = 8
CITIRE_SIGURA_MS = 5000     # numai citirea pe firul principal cu poll (inFir=False, probele): o citire si cand poll(0) nu
                            # arata nimic; pe firul de lucru CEC (familia libreader) nu: acolo o citire pe coada goala
                            # asteapta in driver
CITIRE_ASTEAPTA_S = 0.01    # familia libreader: cat asteapta firul principal o cerere pusa firului de lucru CEC liber
                            # (scrierile, deschiderea, adresele: rezultatul lor merge la apelant)
PRELUARE_MS = 10            # familia libreader: pasul citirii nu asteapta; rezultatul lui il ia un ceas dupa atat
CITIRE_BLOCATA_S = 1.0      # familia libreader: un apel in driver care nu se intoarce in atat opreste CEC (numai cat firul
                            # de lucru e chiar in driver, dupa wchan; CEC se reia singur cand apelul se intoarce)
VERIFICA_FIR_S = 0.3        # cel mult o citire a starii firului de lucru (wchan) la atat, cat un apel e lung
FIR_STARE_REL = "/proc/self/task/%d/stat"
FIR_WCHAN_REL = "/proc/self/task/%d/wchan"
JURNAL_PE_CHEIE = 5
JURNAL_CEC_MAX = 500        # intrarile jurnalului CEC tinute in memorie (cele mai vechi ies)
JURNAL_TMP_MS = 2000        # jurnalul CEC in JURNAL_TMP_REL: cel mult o scriere la atat dupa o intrare noua
JURNAL_TMP_RANDURI = 200    # ultimele atatea intrari in fisier
MESAJE_STRANSE = ("device_vendor_id", "report_physical_address")   # anunturi repetate identic: o intrare, repetat=N

NUME_MAX = 14               # <Set OSD Name>: cel mult 14 caractere ASCII
NUME_REZERVA = "HD Satelit"

CEC_TV = 0x00
CEC_TOTI = 0x0F
CEC_LOGICA_IMPLICITA = 0x04  # Playback 1, adresa pe care o ia de obicei driverul
CEC_LUNGIME_MAX = 16         # codul + cel mult 14 parametri (un mesaj CEC are cel mult 16 octeti)
CEC_FEATURE_ABORT = 0x00
CEC_IMAGE_VIEW_ON = 0x04
CEC_STANDBY = 0x36
CEC_GIVE_OSD_NAME = 0x46
CEC_SET_OSD_NAME = 0x47
CEC_ACTIVE_SOURCE = 0x82
CEC_GIVE_PHYSICAL_ADDRESS = 0x83
CEC_REPORT_PHYSICAL_ADDRESS = 0x84
CEC_GIVE_DEVICE_VENDOR_ID = 0x8C
CEC_GIVE_DEVICE_POWER_STATUS = 0x8F
CEC_REPORT_POWER_STATUS = 0x90
CEC_INACTIVE_SOURCE = 0x9D
CEC_CEC_VERSION = 0x9E
CEC_GET_CEC_VERSION = 0x9F
CEC_TIP_PLAYBACK = 0x04
CEC_USER_CONTROL_PRESSED = 0x44
CEC_USER_CONTROL_RELEASED = 0x45
CEC_BARA_SUNET = 0x05        # Audio System
# volumul trimis prin CEC (setarea "Volumul și MUTE prin CEC", config.hds_standby.cec_volum, Nu din fabrica): tastele
# receptorului (KEY_VOLUMEUP, KEY_VOLUMEDOWN, KEY_MUTE) -> codul <User Control Pressed> (Volume Up, Volume Down, Mute),
# ca volume_forwarding din OE-Alliance; cu setarea pornita si CEC deschis, volumul receptorului nu se mai schimba
VOLUM_TASTE = {115: 0x41, 114: 0x42, 113: 0x43}
# tipul aparatului dupa adresa logica (standardul CEC: 1, 2, 9 inregistrare; 3, 6, 7, 10 tuner; 4, 8, 11 playback; 5 audio).
# CEC2: driverul alege singur adresa logica (pe Octagon SF8008: 3, adica tuner; pe Viper 4K V20: 4), iar <Report Physical
# Address> trimitea mereu tipul playback; OE-Alliance trimite tipul dat de driver, deci la ei adresa si tipul se potrivesc.
TIP_DUPA_LOGICA = {1: 0x01, 2: 0x01, 9: 0x01, 3: 0x03, 6: 0x03, 7: 0x03, 10: 0x03, 4: 0x04, 8: 0x04, 11: 0x04, 5: 0x05}
CEC_VERSIUNE_14 = 0x05
CEC_PORNIT = 0x00
CEC_IN_STANDBY = 0x01
CEC_SPRE_PORNIT = 0x02       # <Report Power Status>: in trecere spre pornit
CEC_MOTIV_COD_NECUNOSCUT = 0x00
CEC_GOLESTE = 0
CEC_ADRESA = 1
CEC_DEVICE_VENDOR_ID = 0x87
CEC_VENDOR_COMMAND = 0x89
CEC_VENDOR_COMMAND_WITH_ID = 0xA0
CEC_GIVE_DECK_STATUS = 0x1A
CEC_DECK_STATUS = 0x1B
CEC_CASETA_ALTA = 0x1F       # <Deck Status>: "alta stare"
CEC_STARE_CERUTA = (0x01, 0x03)   # <Give Deck Status>: "pornit", "o data" (la "oprit" nu se raspunde)

# Compatibilitate cu televizorul. Unele televizoare trimit tastele telecomenzii numai unui aparat cu care au facut
# legatura prin comenzile lor proprii (<Vendor Command>). Pentru ele: la <Give Device Vendor ID> raspundem cu codul
# televizorului, iar la comenzile lui cu raspunsurile de mai jos (probate pe un televizor real). Codul televizorului:
# primul <Device Vendor ID> venit cel mult COD_TV_ASTEPTARE_S dupa intrebarea noastra catre el.
# Legatura LG (SIMPLINK) numai cu setarea „Legătura LG SIMPLINK (toate tastele)” (config.hds_standby.cec_lg_simplink, Nu
# din fabrica): un LG care primeste codul lui de la receptor il trece in lista intrarilor ca aparat LG („LG Cititor DVD”,
# dispozitivul de telecomanda universala gasit singur, cu marca LG si tipul DVD) si nu mai arata numele receptorului
# (vazut in lista intrarilor LG-ului de langa receptorul de probe, HDMI 1; Octagonul fara legatura, pe HDMI 3, aparea cu numele lui).
# Fara setare: <Feature Abort> la <Give Device Vendor ID> si fara raspuns la comenzile LG, deci numele adevarat si
# tastele de baza ale telecomenzii LG (sagetile, OK, inapoi; restul din panoul „Mai multe taste”, OK tinut).
COMPATIBILITATE_TV = {
	b"\x00\xe0\x91": "lg",       # LG Electronics (registrul IEEE: 00-E0-91; trimis de televizor pe cablu)
}
TREZIT_PAUZA_S = 10.0        # dupa trezirea receptorului, un <Standby> de la televizor nu-l mai pune in standby
ALTA_SURSA_PAUZA_S = 60.0    # televizorul pe alta sursa atat timp: receptorul intra in standby (cec_alta_sursa)
RASPUNS_SURSA_S = 5.0        # un <Active Source> venit atat dupa <Request Active Source> al nostru e raspunsul, nu o comutare
# 0.7.5 CEC2 (tamiciav7, LinuxSat 164155, Octagon SF8008 + Samsung UE46F6500, Anynet+: televizorul ramanea aprins la standby):
SURSA_AMANATA_S = 30.0       # un mesaj de sursa (<Active Source>, <Set Stream Path>, <Routing ...>) venit cat adresa noastra
                             # fizica nu se stia inca se reia cand vine adresa, cel mult atat dupa; inainte, orice adresa parea
                             # "alta" (chiar a noastra), activ devenea False si la standby pleca numai <Inactive Source>
STANDBY_INAINTE_DE_HDMI_S = 0.5  # intrarea in standby: cat asteapta <Standby> (firul de lucru CEC) inainte de oprirea iesirii HDMI
COD_FARA_PRODUCATOR = b"\x00\x00\x00"  # <Device Vendor ID> ca in OE-Alliance, la televizoarele stiute care nu sunt in
                             # COMPATIBILITATE_TV (de pilda Samsung 00 00 f0); la LG si la codul nestiut ramane <Feature Abort>
COD_TV_ASTEPTARE_S = 2.0
APRINDERE_REPETA_MS = 3000   # aprinderea televizorului: pasul (Image View On + Active Source din nou)
APRINDERE_TERMEN_S = 45.0    # ... cel mult atat de la inceput
PORNIRE_DUPA_MS = 4000       # la pornirea receptorului, primul pas al aprinderii dupa atat (nodul CEC si adresa)
PORNIRE_UPTIME_S = 300.0     # „pornirea receptorului” = sistemul pornit de cel mult atat (nu repornirea interfetei)
COD_TV_REINTREBARE_S = 60.0
LEGATURA_INCEPUT, LEGATURA_CONFIRMARE, LEGATURA_PORNIRE, LEGATURA_CERERE, LEGATURA_MOD = 0x01, 0x02, 0x03, 0x04, 0x05
LEGATURA_RECONECTARE, LEGATURA_STARE = 0x0B, 0xA0
LEGATURA_TIP = 0x05          # in confirmarea inceputului legaturii

NUME_MESAJ = {CEC_STANDBY: "standby", CEC_INACTIVE_SOURCE: "inactive_source", CEC_IMAGE_VIEW_ON: "image_view_on",
	CEC_ACTIVE_SOURCE: "active_source", CEC_REPORT_PHYSICAL_ADDRESS: "report_physical_address",
	CEC_SET_OSD_NAME: "set_osd_name", CEC_GIVE_OSD_NAME: "give_osd_name",
	CEC_GIVE_PHYSICAL_ADDRESS: "give_physical_address", CEC_GIVE_DEVICE_VENDOR_ID: "give_device_vendor_id",
	CEC_GIVE_DEVICE_POWER_STATUS: "give_device_power_status", CEC_REPORT_POWER_STATUS: "report_power_status",
	CEC_GET_CEC_VERSION: "get_cec_version", CEC_CEC_VERSION: "cec_version", CEC_FEATURE_ABORT: "feature_abort",
	0x80: "routing_change", 0x85: "request_active_source", 0x86: "set_stream_path", 0x87: "device_vendor_id",
	0x44: "user_control_pressed", 0x45: "user_control_released", 0x81: "routing_information",
	0x8D: "menu_request", 0x8E: "menu_status", 0x89: "vendor_command", 0xA0: "vendor_command_with_id",
	0x1A: "give_deck_status", 0x1B: "deck_status"}

# ---------------------------------------------------------------- telecomanda televizorului prin CEC

CITIRE_RAPIDA_MS = 100      # citirea cat telecomanda televizorului e pornita (tastele raspund repede)
CITIRE_LENTA_MS = 2000      # PRF0212B: ceasul citirii cand driverul anunta mesajele (notificatorul s-a dovedit)
EVENIMENT_PROBA = 3         # PRF0212B: mesajele aduse de notificator, fara niciunul ratat, inainte ca ceasul sa se rareasca
EVENIMENT_GOALE = 5         # PRF0212B: trezirile la rand fara nimic de citit dupa care notificatorul se opreste
VERIFICARE_NOTIFICARE_MS = 20   # ragaz pentru notificator, apoi citire de rezerva chiar daca bucla a fost ocupata
ELIBERARE_MS = 600          # o tasta fara repetare sau ridicare atata timp se socoteste ridicata (standardul: 550 ms)
OK_LUNG_MS = 900            # OK tinut atat pe telecomanda televizorului deschide panoul "Mai multe taste"
STEAG_APASARE, STEAG_RIDICARE, STEAG_REPETARE = 0, 1, 2
CEC_USER_CONTROL_PRESSED = 0x44
CEC_USER_CONTROL_RELEASED = 0x45
CEC_ROUTING_CHANGE = 0x80
CEC_ROUTING_INFORMATION = 0x81
CEC_REQUEST_ACTIVE_SOURCE = 0x85
CEC_SET_STREAM_PATH = 0x86
CEC_MENU_REQUEST = 0x8D
CEC_MENU_STATUS = 0x8E
CEC_MENU_ACTIV = 0x00
CEC_MENU_INACTIV = 0x01
CEC_MENU_INTREBARE = 0x02
CEC_UI_SELECT = 0x00

# tastele telecomenzii receptorului (codurile Linux, ca in Components/HdsTelecomenziDate.BUTOANE_VIPER)
T_OK, T_SUS, T_JOS, T_STANGA, T_DREAPTA = 352, 103, 108, 105, 106
T_MENU, T_EXIT, T_EPG, T_INFO, T_AUDIO, T_TTX, T_SUBT, T_HELP, T_FAV = 139, 174, 365, 358, 392, 388, 370, 138, 364
T_CH_PLUS, T_CH_MINUS, T_ANTERIOR, T_URMATOR = 402, 403, 412, 407
T_ROSU, T_VERDE, T_GALBEN, T_ALBASTRU = 398, 399, 400, 401
T_REDARE, T_PAUZA, T_STOP, T_INREGISTRARE = 207, 119, 128, 167
T_DERULARE_INAPOI, T_DERULARE_INAINTE, T_SALT_INAPOI, T_SALT_INAINTE = 168, 208, 165, 163
T_EMC, T_MPLAY, T_PORTAL, T_TIMER, T_TV, T_RADIO = 393, 395, 150, 359, 377, 385
T_ECRAN1, T_ECRAN2, T_ECRAN3 = 373, 227, 438
T_CIFRE = (11, 2, 3, 4, 5, 6, 7, 8, 9, 10)          # 0, 1, ... 9

# codul din <User Control Pressed> (standardul HDMI-CEC 1.4, tabelul codurilor) -> tasta receptorului. Puterea,
# volumul si MUTE nu sunt aici: le face televizorul (sau bara de sunet), iar puterea nu pune receptorul in standby.
TASTE_CEC = {
	0x00: T_OK,             # Select
	0x01: T_SUS, 0x02: T_JOS, 0x03: T_STANGA, 0x04: T_DREAPTA,
	0x09: T_MENU,           # Root Menu
	0x0A: T_MENU,           # Setup Menu
	0x0B: T_EMC,            # Contents Menu: inregistrarile
	0x0C: T_FAV,            # Favorite Menu
	0x0D: T_EXIT,           # Exit (BACK pe telecomenzile televizoarelor)
	0x2B: T_OK,             # Enter
	0x30: T_CH_PLUS, 0x31: T_CH_MINUS,
	0x32: T_ANTERIOR,       # Previous Channel: canalul de dinainte
	0x33: T_AUDIO,          # Sound Select
	0x35: T_INFO,           # Display Information
	0x36: T_HELP,
	0x44: T_REDARE, 0x45: T_STOP, 0x46: T_PAUZA, 0x47: T_INREGISTRARE,
	0x48: T_DERULARE_INAPOI, 0x49: T_DERULARE_INAINTE,
	0x4B: T_SALT_INAINTE,   # Forward
	0x4C: T_SALT_INAPOI,    # Backward
	0x51: T_SUBT,           # Sub Picture
	0x53: T_EPG,            # Electronic Program Guide
	0x60: T_REDARE,         # Play Function
	0x61: T_PAUZA,          # Pause-Play Function
	0x62: T_INREGISTRARE,   # Record Function
	0x64: T_STOP,           # Stop Function
	0x71: T_ALBASTRU,       # F1 (Blue)
	0x72: T_ROSU,           # F2 (Red)
	0x73: T_VERDE,          # F3 (Green)
	0x74: T_GALBEN,         # F4 (Yellow)
	0x76: T_TTX,            # Data
}
for _i, _cod in enumerate(T_CIFRE):
	TASTE_CEC[0x20 + _i] = _cod

# panoul "Mai multe taste" (OK tinut pe telecomanda televizorului): toate tastele receptorului afara de cele pe care
# orice telecomanda de televizor le are (sagetile, OK, cifrele, CH+ / CH-) si de cele ale televizorului (POWER, VOL,
# MUTE), in ordinea de pe telecomanda receptorului
PANOU_TASTE = (T_MENU, T_EXIT, T_ECRAN1, T_ECRAN2, T_ECRAN3, T_ANTERIOR, T_URMATOR, T_EPG, T_INFO, T_AUDIO, T_TTX, T_SUBT,
	T_ROSU, T_VERDE, T_GALBEN, T_ALBASTRU, T_EMC, T_PORTAL, T_MPLAY, T_TIMER, T_SALT_INAPOI, T_DERULARE_INAPOI,
	T_DERULARE_INAINTE, T_SALT_INAINTE, T_PAUZA, T_STOP, T_REDARE, T_INREGISTRARE, T_TV, T_HELP, T_FAV, T_RADIO)
# tastele receptorului de care se ocupa televizorul (nu se trimit receptorului prin CEC)
TASTE_TELEVIZOR = (116, 113, 115, 114)          # POWER, MUTE, VOL+, VOL-

RADACINA = None
IESIRE = VFD = HDMI0 = SINK = CEC = SEMN = MODEL = ENIGMA_INFO = JURNAL_TMP = None


def folosesteRadacina(radacina=None):
	"""Caile driverului; `radacina` (sau HDS_PROBA_STANDBY_TV) muta toate caile sub un dosar."""
	global RADACINA, IESIRE, VFD, HDMI0, SINK, CEC, SEMN, MODEL, ENIGMA_INFO, JURNAL_TMP, CEC_DREAM
	if radacina is None:
		radacina = os.environ.get("HDS_PROBA_STANDBY_TV") or ""
	RADACINA = radacina.rstrip("/\\")
	if "_TV_STINS" in globals():
		_TV_STINS[:] = [None, False]

	def p(rel):
		return RADACINA + rel if RADACINA else rel
	IESIRE, VFD, HDMI0, SINK, CEC, SEMN = (p(IESIRE_REL), p(VFD_REL), p(HDMI0_REL), p(SINK_REL), p(CEC_REL),
		p(SEMN_REL))
	MODEL, ENIGMA_INFO, JURNAL_TMP = p(MODEL_REL), p(ENIGMA_INFO_REL), p(JURNAL_TMP_REL)
	# 0.8.0 (AS186, Maumixio DM920): fara /dev/hdmi_cec, nodul Dream; restul codului il vede prin NodCecDream ca pe cel
	# obisnuit (pana acum meniul CEC era ascuns pe Dreambox: SystemInfo HdsCec = False)
	CEC_DREAM = not os.path.exists(CEC) and os.path.exists(p(CEC_DREAM_REL))
	if CEC_DREAM:
		CEC = p(CEC_DREAM_REL)


folosesteRadacina()

_SPUSE = {}


def _jurnal(text, cheie=None):
	"""Un rand in jurnal (ASCII); cu `cheie`, cel mult JURNAL_PE_CHEIE randuri de acel fel la o pornire."""
	if cheie is not None:
		n = _SPUSE.get(cheie, 0) + 1
		_SPUSE[cheie] = n
		if n > JURNAL_PE_CHEIE:
			return
		if n == JURNAL_PE_CHEIE:
			text += " (mai departe nu se mai scrie)"
	try:
		print("[HdsStandbyTv] %s" % text)
	except Exception:
		pass


def _procFundal(functie, *argumente):
	# fisierele driverului (/proc/msp, /proc/hisi), citite de pe firul principal: prin firul de fundal
	# (Components/HdsProcFundal.py); fara modul (probele de pe PC), direct
	try:
		from Components import HdsProcFundal
	except Exception:
		return functie(*argumente)
	return HdsProcFundal.citeste(functie, *argumente)


def citeste_direct(cale):
	"""Textul unui fisier mic (/proc), sau None."""
	try:
		with io.open(cale, "r", encoding="latin-1") as f:
			return f.read()
	except (IOError, OSError, ValueError):
		return None


def citeste(cale):
	"""Ca citeste_direct; fisierele driverului (/proc/msp, /proc/hisi) le citeste pe firul de fundal."""
	return _procFundal(citeste_direct, cale)


def scrie(cale, valoare, cheie=None):
	"""Scrie `valoare` fara „\\n”; True daca a mers. Eroarea merge in jurnal (limitat dupa `cheie`)."""
	try:
		with io.open(cale, "w", encoding="ascii") as f:
			f.write(u"%s" % valoare)
		return True
	except (IOError, OSError, ValueError) as e:
		_jurnal("nu pot scrie %s in %s: %s" % (valoare, cale, e), cheie or ("scrie", cale))
		return False


def camp(text, cheie):
	"""Prima valoare a lui `cheie` intr-un text /proc/msp („Cheie   : valoare”, una sau doua perechi pe rand)."""
	if not text:
		return None
	m = re.search(r"(?:^|\s)%s\s*:\s*(\S+(?: (?:START|STOP))?)" % re.escape(cheie), text, re.M)
	return m.group(1) if m else None


def iesirePornita(text=None):
	"""True / False dupa PhyOutputEnable din hdmi0 (citit acum daca `text` e None); None fara fisier sau camp."""
	if text is None:
		if _mesonActiv():
			from Components import HdsIesireMeson
			return HdsIesireMeson.iesirePornita(RADACINA)
		text = citeste(HDMI0)
	v = camp(text, "PhyOutputEnable")
	if v is None:
		return None
	return v.upper() == "YES"


def tvPeIntrare(text=None):
	"""Rsen din hdmi0: True = televizorul tine terminatia pe legatura noastra (aprins); False = stins sau fara
	terminatie; None = nu se stie. NU arata intrarea aleasa (ramane YES si cat televizorul e pe sursa lui), deci nu se
	foloseste pentru sursa activa."""
	if text is None:
		text = citeste(HDMI0)
	v = camp(text, "Rsen")
	if v is None:
		return None
	return v.upper() == "YES"


# tvStins: hdmi0 citit cel mult o data la atatea secunde; (ora ultimei citiri pe ceasul monoton, raspunsul)
TV_STINS_S = 5.0
TV_CEC_EXPIRA_S = 90.0
TV_CEC_INTREABA_S = 30.0
_TV_STINS = [None, False]


def tvStins(acum=None):
	"""True numai cand driverul HDMI spune sigur ca televizorul nu tine legatura cu receptorul (Rsen NO: stins sau in
	standby, ori cablul scos); False cand e aprins sau cand nu se stie (fara fisier sau camp, de pilda in emulator).
	Pentru lucrul care nu foloseste nimanui cu ecranul stins (recunoasterea si traducerea subtitrarilor). Citit cel mult
	o data la TV_STINS_S secunde."""
	if acum is None:
		acum = time.monotonic()
	# CEC poate confirma standby chiar cu Rsen YES; unele placi nu au deloc MSP.
	# Folosim numai cititorul deja pornit, fara alt descriptor sau cerere din acest apel.
	stins = None
	cec = getattr(_tv, "cec", None)
	if cec is not None and getattr(cec, "radacinaPutereTv", None) == RADACINA:
		cec.putereTvConsumataLa = cec.ceasLucru()
		cand = getattr(cec, "putereTvLa", None)
		if cand is not None and 0 <= cec.ceasLucru() - cand < TV_CEC_EXPIRA_S:
			stins = getattr(cec, "putereTvStinsa", None)
	if _TV_STINS[0] is None or acum < _TV_STINS[0] or acum - _TV_STINS[0] >= TV_STINS_S:
		_TV_STINS[0] = acum
		_TV_STINS[1] = tvPeIntrare() is False
	return _TV_STINS[1] or stins is True


def contorHpd(text=None):
	"""Conectarile vazute de driver (coloana HPD din randul WR al tabelului de evenimente), sau None."""
	if text is None:
		text = citeste(HDMI0)
	if not text:
		return None
	cap = re.search(r"^\s*CNT\|(.*)$", text, re.M)
	wr = re.search(r"^\s*WR:\|(.*)$", text, re.M)
	if not cap or not wr:
		return None
	nume = [x.strip() for x in cap.group(1).split("|")]
	valori = [x.strip() for x in wr.group(1).split("|")]
	try:
		return int(valori[nume.index("HPD")])
	except (ValueError, IndexError):
		return None


def adresaDinSink(text=None):
	"""Adresa fizica a receptorului din EDID-ul televizorului (CECAddr „03.00.00.00” = 3.0.0.0), ca doi octeti, sau
	None (EDID nevalid, adresa 0.0.0.0, fisier lipsa)."""
	if text is None:
		text = citeste(SINK)
	valid = camp(text, "CECAddrIsValid")
	if valid is not None and valid.upper() != "YES":
		return None
	v = camp(text, "CECAddr")
	if not v:
		return None
	parti = v.split(".")
	try:
		cifre = [int(x, 16) for x in parti]
	except ValueError:
		return None
	if len(cifre) != 4 or any(c < 0 or c > 15 for c in cifre) or not any(cifre):
		return None
	return bytes(bytearray([(cifre[0] << 4) | cifre[1], (cifre[2] << 4) | cifre[3]]))


def textAdresa(adresa):
	if not adresa or len(adresa) != 2:
		return None
	a, b = bytearray(adresa)
	return "%d.%d.%d.%d" % (a >> 4, a & 15, b >> 4, b & 15)


def cadru(destinatie, cod, parametri=b""):
	"""Octetii pentru write(): [destinatia, lungimea (codul + parametrii), codul, parametrii...]."""
	parametri = bytes(bytearray(parametri))
	return bytes(bytearray([destinatie & 0x0F, 1 + len(parametri), cod & 0xFF])) + parametri


def hexa(date):
	return " ".join("%02x" % x for x in bytearray(date))


# ---------------------------------------------------------------- numele pe televizor

def textAscii(text):
	"""`text` fara diacritice, numai caractere ASCII tiparibile (altele devin spatiu), spatiile stranse."""
	if not text:
		return u""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	text = u"%s" % text
	if unicodedata is not None:
		text = u"".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
	else:
		text = text.translate(FARA_DIACRITICE)
	rez = [c if 0x20 <= ord(c) <= 0x7E else u" " for c in text]
	return u" ".join(u"".join(rez).split())


def simplificaModel(model, maxim=NUME_MAX):
	"""Modelul care incape in `maxim` caractere: fara diacritice, fara primele cuvinte (marca) cat e prea lung, apoi
	taiat. "Amiko Viper 4K V20" -> "Viper 4K V20"."""
	cuvinte = [c for c in textAscii(model).split(u" ") if c]
	while len(cuvinte) > 1 and len(u" ".join(cuvinte)) > maxim:
		cuvinte.pop(0)
	return u" ".join(cuvinte)[:maxim].strip()


def _valoareDin(text, chei):
	"""Prima valoare a uneia din `chei` (in ordinea lor) intr-un text cheie=valoare, fara ghilimele; "" daca lipseste."""
	gasite = {}
	for rand in (text or u"").splitlines():
		rand = rand.strip()
		if not rand or rand.startswith(u"#") or u"=" not in rand:
			continue
		k, v = rand.split(u"=", 1)
		k = k.strip().lower()
		if k in chei and k not in gasite:
			gasite[k] = v.strip().strip(u"'\"").strip()
	for k in chei:
		if gasite.get(k):
			return gasite[k]
	return u""


def areDate(fd):
	"""True cand driverul are un mesaj in coada (poll cu timpul 0), False cand nu, None cand poll() nu merge pe nod"""
	try:
		import select
		p = select.poll()
		p.register(fd, select.POLLIN | select.POLLPRI)
		r = p.poll(0)
		return bool(r) and any(ev & (select.POLLIN | select.POLLPRI) for _f, ev in r)
	except Exception:
		return None


def citireDupaPoll():
	"""True pe placile al caror driver CEC scrie in jurnalul nucleului la fiecare citire goala (familia libreader)"""
	try:
		try:
			from Components import HdsPlatforma
		except ImportError:  # probele de pe PC: modulul incarcat singur, din dosarul Components
			import HdsPlatforma
		return bool(HdsPlatforma.familiaLibreader())
	except Exception:
		return False


def modelReceptor():
	"""Modelul citit pe receptor: model= din /etc/hdsatelit-model (scris de reteta imaginii), altfel displaymodel sau
	model din /usr/lib/enigma.info; "" daca nu se stie."""
	for cale, chei in ((MODEL, ("model",)), (ENIGMA_INFO, ("displaymodel", "model"))):
		try:
			with io.open(cale, "r", encoding="utf-8", errors="replace") as f:
				text = f.read(16384)
		except (IOError, OSError, ValueError):
			continue
		v = _valoareDin(text, chei)
		if v:
			return v
	return u""


def numeImplicit():
	"""Numele cand setarea e goala: modelul simplificat, altfel "HD Satelit"."""
	return simplificaModel(modelReceptor()) or NUME_REZERVA


def numeAles(text):
	"""Numele scris de om, asa cum il primeste televizorul: fara diacritice, cel mult NUME_MAX; "" daca e gol."""
	return textAscii(text)[:NUME_MAX].strip()


def numeTv(text=None):
	"""Numele trimis televizorului: cel din setari sau, gol, numeImplicit()."""
	if text is None:
		try:
			text = _cfg().nume_tv.value
		except Exception:
			text = u""
	return numeAles(text) or numeImplicit()


def _inStandby():
	import sys
	m = sys.modules.get("Screens.Standby")
	return getattr(m, "inStandby", None) is not None


def _seOpreste():
	"""True cat fereastra de oprire / repornire (TryQuitMainloop) e deschisa."""
	import sys
	m = sys.modules.get("Screens.Standby")
	return bool(getattr(m, "inTryQuitMainloop", False))


def _uptime():
	"""Secundele de la pornirea sistemului (/proc/uptime), sau None."""
	if not RADACINA:
		try:
			return time.clock_gettime(time.CLOCK_BOOTTIME)
		except (AttributeError, OSError, ValueError):
			pass
	try:
		with io.open((RADACINA or "") + "/proc/uptime", "r", encoding="ascii") as f:
			return float(f.read(64).split()[0])
	except Exception:
		return None


def _trezitDeCeas():
	"""True cand receptorul a pornit singur, de la ceas (temporizator); citirea pastrata de Tools.StbHardware."""
	try:
		from Tools.StbHardware import getFPWasTimerWakeup
		return bool(getFPWasTimerWakeup())
	except Exception:
		return False


def _standbyReceptor():
	"""Receptorul in standby, ca la tasta POWER: prin coada notificarilor (o fereastra deschisa pe televizor nu e
	rupta; la trezire Screens/Standby.stergeStandbyDinCoada scoate o cerere ramasa)."""
	if _inStandby():
		return False
	from Tools import Notifications
	from Screens.Standby import Standby
	if any(n[1] is Standby for n in Notifications.notifications):
		return False
	Notifications.AddNotification(Standby)
	return True


def _trezesteReceptorul():
	"""Iesirea din standby, ca la tasta POWER pe ecranul de standby."""
	import sys
	m = sys.modules.get("Screens.Standby")
	ecran = getattr(m, "inStandby", None)
	if ecran is None:
		tv = _tv
		if tv is not None and tv._standbyPornire:
			tv.laIesire()
			return True
		return False
	ecran.Power()
	return True


def _faTimer(functie):
	from enigma import eTimer
	t = eTimer()
	t.callback.append(functie)
	return t


_POLLIN, _POLLPRI = 0x001, 0x002   # valorile Linux ale lui poll() (eSocketNotifier le da mai departe nucleului)


def _faNotificator(fd, functie):
	"""PRF0212B: functie(ce) pe firul principal cand nodul `fd` are ceva de citit (poll, POLLIN sau POLLPRI).
	Ambele evenimente raman pentru driverii diferiti; pe ZGEMMA H8.2H Plus mesajele trezesc POLLIN. O citire facuta de
	ceas inaintea notificatorului nu dovedeste ca driverul nu anunta mesajele."""
	from enigma import eSocketNotifier
	n = eSocketNotifier(fd, _POLLIN | _POLLPRI)
	n.callback.append(functie)
	return n


# ---------------------------------------------------------------- setarile

_disponibilitate = None
_disponibilitateCai = None
_disponibilitateDate = None
_disponibilitateLa = -1000.0


def _mesonActiv():
	try:
		from Components import HdsIesireMeson
	except ImportError:
		return False
	return HdsIesireMeson.activ(RADACINA or "")


def _areIesire():
	return os.path.exists(IESIRE) or _mesonActiv()


def _noduriDisponibile(cai):
	return cai, (os.path.exists(cai[0]) or _mesonActiv(), os.path.exists(cai[1]))


def _puneDisponibilitatea(date, eroare=None):
	global _disponibilitateDate
	if eroare is not None:
		_jurnal("detectarea nodurilor: %s" % eroare)
		return
	if date[0] != _disponibilitateCai:
		return
	_disponibilitateDate = date
	from Components.SystemInfo import SystemInfo
	a, b = date[1]
	SystemInfo.update(HdsHdmiStandby=a, HdsCec=b, HdsStandbyTv=a or b)


def _pregatesteDisponibilitatea():
	global _disponibilitate, _disponibilitateCai, _disponibilitateDate, _disponibilitateLa
	cai = (IESIRE, CEC)
	if _disponibilitateDate is not None and _disponibilitateDate[0] == cai:
		_puneDisponibilitatea(_disponibilitateDate)
		return
	if _disponibilitateCai != cai:
		if _disponibilitate is not None:
			_disponibilitate.inchide()
		_disponibilitate = None
		_disponibilitateCai = cai
		_disponibilitateLa = -1000.0
	if _disponibilitate is not None and _disponibilitate.cerere is not None:
		return
	if time.monotonic() - _disponibilitateLa < 1.0:
		return
	_disponibilitateLa = time.monotonic()
	try:
		if _disponibilitate is None:
			from Components.HdsDateFundal import Citire
			_disponibilitate = Citire(_noduriDisponibile, _puneDisponibilitatea)
	except (ImportError, AttributeError):
		# Uneltele fara bucla enigma2 isi pastreaza rezultatul sincron.
		_puneDisponibilitatea(_noduriDisponibile(cai))
		return
	_disponibilitate.cere(cai)

def initConfig():
	"""config.hds_standby si SystemInfo HdsHdmiStandby / HdsCec (randurile din setup.xml)."""
	from Components.config import config
	if "hds_standby" not in config.content.items:
		from Components.config import ConfigSubsection, ConfigYesNo, ConfigText
		c = ConfigSubsection()
		config.hds_standby = c
		c.hdmi_oprit = ConfigYesNo(default=True)      # „Oprește HDMI în standby”
		c.text_oprire_pana_iesire = ConfigYesNo(default=False)
		c.intreaba_dupa_recovery = ConfigYesNo(default=False)
		c.cec_stinge = ConfigYesNo(default=False)     # „Stinge și televizorul (CEC)”
		c.cec_porneste = ConfigYesNo(default=False)   # „Pornește televizorul la trezire (CEC)”
		c.cec_alta_sursa = ConfigYesNo(default=False)  # „Standby când televizorul trece pe altă sursă (CEC)”
		c.nume_tv = ConfigText(default="", fixed_size=False)   # "Numele receptorului pe televizor" (gol = modelul)
		c.cec_telecomanda = ConfigYesNo(default=True)  # "Comanda din telecomanda televizorului" (tastele prin CEC)
		# 0.8.0 CRW0: "Porneste receptorul cand televizorul ii alege intrarea" (Da din fabrica = purtarea de dinainte)
		c.cec_trezire_cale = ConfigYesNo(default=True)
		c.cec_lg_simplink = ConfigYesNo(default=False)  # „Legătura LG SIMPLINK (toate tastele)” (vezi COMPATIBILITATE_TV)
		from Components.config import ConfigSelection
		# "Volumul și MUTE prin CEC": nu (volumul receptorului), la televizor (0) sau la bara de sunet (5)
		c.cec_volum = ConfigSelection(default="nu", choices=[("nu", _t("Nu")), (str(CEC_TV), _t("la televizor")),
			(str(CEC_BARA_SUNET), _t("la bara de sunet"))])
		# pentru /settings (setari_web.py): textul se poate schimba si din web, cel mult NUME_MAX caractere; gol arata
		# numele implicit
		c.nume_tv.web_text_max = NUME_MAX
		c.nume_tv.web_text_gol = numeImplicit
		try:
			_migreaza(config, c)
		except Exception as e:
			_jurnal("setarile vechi CEC: %r" % (e,))
	if not hasattr(config.hds_standby, "cec_stinge_orice_sursa"):
		from Components.config import ConfigYesNo
		config.hds_standby.cec_stinge_orice_sursa = ConfigYesNo(default=False)
	if not hasattr(config.hds_standby, "cec_pornit"):
		# 0.8.2 IRS1312A (Emi2027, forum 683): "HDMI-CEC", Da din fabrica (purtarea de pana acum). Nu: nodul CEC nu se
		# deschide, deci enigma2 nu mai trimite si nu mai raspunde nimic, ca imaginile cu HDMI-CEC oprit. Pe Octagon SF8008
		# (.134) driverul arata si atunci CECEnable YES in /proc/msp/hdmi0 (pornit la pornire, nu de enigma2)
		from Components.config import ConfigYesNo
		config.hds_standby.cec_pornit = ConfigYesNo(default=True)
	try:
		from Components.SystemInfo import SystemInfo
		_pregatesteDisponibilitatea()
		# meniul „Standby și televizorul” (menu.xml): oricare din cele doua. Vu+ 4K n-au /proc/stb/hdmi/output, dar au
		# CEC (/dev/hdmi_cec); fara asta tot meniul era ascuns, cu randurile CEC cu tot (0.7.4)
		for nume in ("HdsHdmiStandby", "HdsCec", "HdsStandbyTv"):
			SystemInfo.setdefault(nume, False)
	except Exception as e:
		_jurnal("SystemInfo: %r" % (e,))


def stingeOriceSursa():
	try:
		return bool(_cfg().cec_stinge_orice_sursa.value)
	except AttributeError:
		return False


def _salvateVechi(config):
	"""Valorile salvate ale ecranului vechi de preferinte CEC (config.hds_hdmicec), ca text."""
	vechi = config.content.items.get("hds_hdmicec")
	if vechi is not None:
		rez = {}
		for nume in ("activ", "porneste_tv"):
			el = vechi.content.items.get(nume)
			if el is not None and el.saved_value is not None:
				rez[nume] = str(el.saved_value)
		return rez
	rez = {}
	for k, v in (config.content.stored_values.get("hds_hdmicec") or {}).items():
		if isinstance(v, tuple):
			v = v[0] if v else None
		if v is not None and not isinstance(v, dict):
			rez[k] = str(v)
	return rez


def _migreaza(config, c):
	"""Cine a pornit „Activează HDMI-CEC” cu „Pornește și TV-ul la ieșirea din standby” in ecranul vechi primeste
	„Pornește televizorul la trezire (CEC)”, pana salveaza altceva (nimic nu se scrie aici)."""
	if c.cec_porneste.saved_value is not None:
		return
	vechi = _salvateVechi(config)
	da = ("true", "1", "yes")
	if vechi.get("activ", "").strip().lower() in da and vechi.get("porneste_tv", "true").strip().lower() in da:
		c.cec_porneste.value = True


def _cfg():
	from Components.config import config
	initConfig()
	return config.hds_standby


def cecPornit():
	"""Setarea "HDMI-CEC" (IRS1312A): False = nodul CEC ramane inchis, receptorul nu trimite si nu raspunde nimic."""
	try:
		return bool(_cfg().cec_pornit.value)
	except Exception:
		return True


def telecomandaPornita():
	"""Setarea "Comanda din telecomanda televizorului" (tastele televizorului prin CEC)."""
	try:
		return bool(_cfg().cec_telecomanda.value)
	except Exception:
		return False


def tintaVolum():
	"""Adresa CEC care primeste volumul si MUTE (0 televizorul, 5 bara de sunet), sau None cu setarea pe Nu."""
	try:
		v = str(_cfg().cec_volum.value)
	except Exception:
		return None
	return int(v) if v in (str(CEC_TV), str(CEC_BARA_SUNET)) else None


def mesajVolum(cod, steag):
	"""(codul CEC, parametrii) pentru tasta de volum cod cu steagul enigma2 (0 apasare, 2 repetare, 1 ridicare), sau
	None (alta tasta, tasta lunga)."""
	if cod not in VOLUM_TASTE:
		return None
	if steag in (0, 2):
		return CEC_USER_CONTROL_PRESSED, bytes(bytearray([VOLUM_TASTE[cod]]))
	if steag == 1:
		return CEC_USER_CONTROL_RELEASED, b""
	return None


def _laTastaVolum(cod, steag):
	"""Legata in eActionMap inaintea tuturor ecranelor (StandbyTv.leaga): 1 = tasta luata (volumul a plecat prin CEC),
	0 = merge mai departe ca pana acum."""
	if cod not in VOLUM_TASTE or _tv is None:
		return 0
	try:
		return _tv.laTastaVolum(cod, steag)
	except Exception as e:
		_jurnal("volumul prin CEC: %r" % (e,), "cec-volum")
		return 0


def legaturaPornita(fel):
	"""Legatura proprie a televizorului (COMPATIBILITATE_TV) aleasa de om: la LG setarea „Legătura LG SIMPLINK (toate
	tastele)”, Nu din fabrica (cu ea LG arata receptorul ca aparat LG, nu cu numele lui)."""
	if fel != "lg":
		return True
	try:
		return bool(_cfg().cec_lg_simplink.value)
	except Exception:
		return False


def standbyLaAltaSursa():
	"""Setarea „Standby cand televizorul trece pe alta sursa (CEC)”."""
	try:
		return bool(_cfg().cec_alta_sursa.value)
	except Exception:
		return False


def trezireLaAlegere():
	"""0.8.0 CRW0: setarea "Porneste receptorul cand televizorul ii alege intrarea" (Da din fabrica)."""
	try:
		return bool(_cfg().cec_trezire_cale.value)
	except Exception:
		return True


# ---------------------------------------------------------------- motivul trezirii (0.8.0 CRW0)
# La fiecare iesire din standby un rand cu motivul: in jurnalul interfetei, in jurnalul CEC (intrarea "trezire_motiv"),
# in hds-zap.log si hds-hdmi.log (pachetele de jurnale ale testerilor) si in /api/standby-tv (ultima_trezire). Motivul
# il pune cine trezeste (CEC: alegerea intrarii; temporizatorul: trezitDeTemporizator; asistenta: tastaDeLaEchipa), altfel
# laPower() (din Screens/Standby.Power, chemata pe loc de cine trezeste) il afla din stiva apelului: tasta, web,
# asistenta. Un motiv pus mai vechi de MOTIV_VALABIL_S nu mai conteaza.

MOTIV_VALABIL_S = 5.0
_MOTIV = {"motiv": None, "cand": 0.0}


def motivTrezire(motiv):
	"""Motivul urmatoarei iesiri din standby (daca vine in MOTIV_VALABIL_S)."""
	_MOTIV["motiv"] = motiv
	_MOTIV["cand"] = time.monotonic()


def _motivCerut(acum=None):
	m = _MOTIV.get("motiv")
	if not m:
		return None
	acum = time.monotonic() if acum is None else acum
	if not 0 <= acum - _MOTIV.get("cand", 0.0) <= MOTIV_VALABIL_S:
		return None
	return m


def _uitaMotivul():
	_MOTIV["motiv"] = None
	_MOTIV["cand"] = 0.0


def motivDinStiva(cadre):
	"""Motivul trezirii dupa stiva apelului lui Standby.Power: `cadre` = [(fisier, functie)], de la cel mai vechi la cel
	mai nou (traceback.extract_stack). Se cauta de la cel mai nou spre cel mai vechi."""
	for fisier, functie in reversed(list(cadre)):
		nume = os.path.basename(fisier or "")
		if nume.startswith("Standby.") or (nume.startswith("HdsStandbyTv.") and functie == "laPower"):
			continue
		if nume.startswith("HdsStandbyTv."):
			return "CEC"
		if nume.startswith("HdsAsistenta") or "/HdsAsistenta" in (fisier or ""):
			return "asistenta"
		if "HdsWebControl" in (fisier or ""):
			return "interfata web (%s)" % nume
		if nume.startswith("ActionMap."):
			return "tasta POWER (telecomanda receptorului, tasta din fata sau telecomanda din web)"
		if nume.startswith(("Screen.", "GlobalActions.", "mytest.", "Notifications.")):
			continue
		return "alta cale: %s %s" % (nume, functie)
	return None


def _tastaDeLaAsistenta():
	"""True cat asistenta livreaza o tasta (HdsAsistentaControl.apasaTasta trece pe loc prin eActionMap, deci in stiva
	ActionMap e mai nou decat asistenta)."""
	m = sys.modules.get("Components.HdsAsistentaControl")
	try:
		return bool(m is not None and m.tastaDeLaEchipa())
	except Exception:
		return False


def laPower():
	"""Din Screens/Standby.Power, inainte de close: motivul trezirii, daca nu l-a pus deja cine trezeste."""
	if _motivCerut() is not None:
		return
	if _tastaDeLaAsistenta():
		motivTrezire("asistenta (tasta POWER trimisa de echipa)")
		return
	try:
		import traceback
		m = motivDinStiva([(c[0], c[2]) for c in traceback.extract_stack()])
	except Exception:
		m = None
	if m:
		motivTrezire(m)


def vfdDorit():
	"""„1” daca afisajul din fata arata ceva in standby (ora, ora si data, inregistrarea), „0” daca e ales „nimic”.
	Fara afisajul nostru: „1” (afisajul ramane cum l-a lasat driverul)."""
	try:
		from Components import HdsAfisaj
		if HdsAfisaj.tineCipAprins():
			return "1"
		return "1" if HdsAfisaj.arataInAsteptare() else "0"
	except Exception:
		return "1"


# ---------------------------------------------------------------- CEC

class CerereCec(object):
	"""O cerere pentru firul de lucru CEC: functie(*argumente) acolo, dupa(rezultat, eroare) pe firul principal. `ce`
	spune in jurnal ce a ramas in driver; pornit si durata sunt pe ceasul firului."""

	def __init__(self, ce, functie, argumente, dupa):
		self.ce, self.functie, self.argumente, self.dupa = ce, functie, argumente, dupa
		self.pornit = None
		self.durata = 0.0
		self.rezultat = self.eroare = self.raspuns = None
		self.sarita = False          # 0.7.5 CEZ: pusa inainte de oprirea CEC: firul de lucru n-o mai face
		self.lenta = False           # 0.7.5 CEZ: apelul a trecut de CITIRE_BLOCATA_S fara sa fie in driver (notat o data)
		self.verificatLa = None      # 0.7.5 CEZ: cand s-a citit ultima oara starea firului pentru ea
		import threading
		self.gata = threading.Event()


class CecNefacut(OSError):
	"""0.7.5 CEZ: cererea pusa inainte de oprirea CEC, sarita de firul de lucru (nu a ajuns in driver)."""


class FirCec(object):
	"""Familia libreader: firul de lucru CEC. Un singur fir de fundal (daemon) face, pe rand, cererile puse de Cec._cere:
	toate apelurile pe nodul CEC si citirea adresei din driverul HDMI. Un apel ramas in driver tine firul pe loc; Cec
	opreste atunci CEC (opreste(): cererile ramase nu se mai fac, dupa lor primeste CecNefacut), iar firul nu-l asteapta
	nimeni, nici la iesirea interfetei. Cand apelul se intoarce, Cec reia CEC (reia()). tid = numarul firului in nucleu
	(wchan-ul lui spune daca e in driver)."""

	def __init__(self, ceas):
		import queue
		self.ceas = ceas
		self.oprit = False
		self.coada = queue.Queue()
		from Tools.HdsFirFundal import FirFundal
		self.tid = None
		self.fir = FirFundal(target=self._lucreaza, name="HdsCecLucru")
		self.fir.start()

	def pune(self, cerere):
		self.coada.put(cerere)

	def opreste(self):
		self.oprit = True

	def reia(self):
		self.oprit = False

	def _lucreaza(self):
		import threading
		self.tid = threading.get_native_id()
		while True:
			c = self.coada.get()
			if not self.oprit and not c.sarita:
				c.pornit = self.ceas()
				try:
					c.rezultat = c.functie(*c.argumente)
				except Exception as e:
					c.eroare = e
				c.durata = self.ceas() - c.pornit
			else:
				c.eroare = CecNefacut(errno.EIO, "CEC oprit: cererea nu s-a facut")
			c.gata.set()


def stareFir(tid):
	"""0.7.5 CEZ: (starea, wchan) firului `tid` al interfetei, din /proc/self/task/<tid>/ (sub RADACINA in probe), sau
	None daca nu se poate citi."""
	if tid is None:
		return None
	try:
		with open(RADACINA + (FIR_WCHAN_REL % tid)) as f:
			wchan = f.read().strip()
	except (IOError, OSError, ValueError):
		return None
	stare = ""
	try:
		with open(RADACINA + (FIR_STARE_REL % tid)) as f:
			s = f.read()
		stare = s[s.rindex(")") + 1:].split()[0]
	except (IOError, OSError, ValueError, IndexError):
		pass
	return stare, wchan


stareFir_ = stareFir


def firInDriver(stare):
	"""0.7.5 CEZ (FR2, masurat pe Octagon: la 7 zap-uri cu motor firul de lucru a stat numai in futex): False numai cand
	e sigur ca firul de lucru NU asteapta driverul: ruleaza (R) sau asteapta in futex (GIL-ul tinut de firul principal la
	un zap greu, coada lui). In rest (hdmicec_*, poll, starea D, alt wchan, starea necitita) True: CEC se opreste, ca
	inainte, si se reia singur cand apelul se intoarce."""
	if not stare:
		return True
	s, wchan = stare
	return not (s == "R" or wchan.startswith("futex"))


# functiile de mai jos ruleaza pe firul de lucru CEC (in stivele interfetei numele lor spune unde a ramas firul)

def _deschideNodul(deschide, ioctl, cale):
	"""open() pe nod (porneste CEC in driver), apoi golirea cozii. Intoarce (fd, eroarea golirii sau None)."""
	fd = deschide(cale, os.O_RDWR | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0))
	try:
		ioctl(fd, CEC_GOLESTE, 0)
	except Exception as e:
		return fd, e
	return fd, None


def _scrieNodReincearca(scrie, fd, date, oprit):
	"""Numai pe firul CEC: cel mult cinci incercari, cu pauze intreruptibile de 40 ms (pe Dreambox 20, ~0,8 s: ioctl 3
	da EAGAIN cat driverul inca trimite mesajul dinainte, cu raspunsurile televizorului pe fir; masurat pe DM920, AS186:
	cu 5 incercari cadeau give_device_vendor_id si cec_version dupa ~230 ms)."""
	incercari = 20 if CEC_DREAM else 5
	for i in range(incercari):
		if oprit.is_set():
			return 0
		try:
			return scrie(fd, date)
		except OSError as e:
			if e.errno not in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR) or i == incercari - 1:
				raise
		if oprit.wait(0.040):
			return 0


def _adreseNod(ioctl, fd):
	"""Adresa fizica din EDID-ul televizorului (/proc/msp/hdmi0_sink, citit direct: nu e firul principal) si octetii
	lui ioctl 1 (sau eroarea lui)."""
	sink = adresaDinSink()
	buf = bytearray(4)
	try:
		ioctl(fd, CEC_ADRESA, buf)
	except Exception as e:
		return sink, e
	return sink, buf


def _citesteMesajNod(citeste, fd):
	"""Un mesaj din driverul familiei libreader: antetul (primul octet, lungimea), apoi exact lungimea lui (driverul da
	EFAULT si lasa mesajul in coada la o cerere mai mare decat mesajul). b"" daca nu e nimic."""
	antet = bytearray(citeste(fd, 2) or b"")
	if len(antet) < 2 or not 1 <= antet[1] <= CEC_LUNGIME_MAX:
		return bytes(antet)      # gol, sau un inceput de neinteles: _inregistrare goleste coada
	return bytes(antet) + bytes(bytearray(citeste(fd, antet[1]) or b""))


def _pasCitireNod(citeste, poll, ioctl, fd, cuPoll, adrese, fir):
	"""Un pas al citirii pe firul de lucru CEC (familia libreader). Cu cuPoll un mesaj se citeste numai cand poll(0) il
	arata, apoi iar poll(0) inaintea urmatorului: o citire pe coada goala asteapta in driver. Cel mult CITIRI_PE_PAS
	mesaje (_citesteMesajNod). Fara cuPoll sau cu un poll care nu merge (None), mesaj dupa mesaj pana la primul gol. Cu
	`adrese` si mesaje citite, si adresele (_adreseNod), ca raspunsurile la ele sa plece cu adresa logica buna. Intoarce
	(datele, eroarea lui read(), adresele)."""
	date = bytearray()
	eroare = None
	for _i in range(CITIRI_PE_PAS):
		if fir.oprit or (cuPoll and poll(fd) is False):
			break
		try:
			d = _citesteMesajNod(citeste, fd)
		except (IOError, OSError) as e:
			eroare = e
			break
		if not d:
			break
		date.extend(bytearray(d))
	if adrese and date and not fir.oprit:
		return bytes(date), eroare, _adreseNod(ioctl, fd)
	return bytes(date), eroare, None


class NodCecDream(object):
	"""Nodul CEC Dreambox (/dev/misc/hdmi_cec0, nucleul Dream 3.14), aratat restului codului ca nodul obisnuit
	(/dev/hdmi_cec). Driverul Dream nu are read()/write(), numai ioctl (ca ramura DREAMBOX din hdmi_cec.cpp OE-Alliance),
	masurat pe un DM920 (AS186, 24.11.2026, televizor Samsung):
	  - ioctl 4 (un int) dupa open() si dupa fiecare mesaj primit; intoarce in int adresa logica (03);
	  - ioctl 1 -> 3 octeti [adresa fizica (doi octeti), adresa logica] (30 00 03 = 3.0.0.0, tuner);
	  - ioctl 2 -> un mesaj primit, 19 octeti [sursa, destinatia, datele (16), lungimea]; pe coada goala EAGAIN pe loc;
	  - ioctl 3 <- un mesaj de trimis, 19 octeti [destinatia, datele (16), lungimea, 1]; sursa o pune driverul;
	  - poll() arata POLLIN cand e un mesaj in coada.
	Aici: ioctl CEC_GOLESTE = golirea cozii (ioctl 2 cat poll arata ceva), CEC_ADRESA = [logica, fizica, logica],
	scrie = cadrul [destinatia, lungimea, codul, parametrii] prin ioctl 3, citeste = inregistrari [destinatia, lungimea,
	codul, parametrii] (destinatia primul octet, ca la nodul obisnuit) numai cand poll(0) arata un mesaj."""

	MESAJ = 19
	PE_CITIRE = 8

	def __init__(self, ioctl=None, poll=None):
		self.ioctlFd = ioctl
		self.poll = poll or areDate

	def _io(self, fd, cerere, buf):
		if self.ioctlFd is not None:
			return self.ioctlFd(fd, cerere, buf)
		import fcntl
		return fcntl.ioctl(fd, cerere, buf, True)

	def _reactiveaza(self, fd):
		try:
			self._io(fd, 4, bytearray(4))
		except (IOError, OSError):
			pass

	def deschide(self, cale, steaguri):
		fd = os.open(cale, steaguri)
		self._reactiveaza(fd)
		return fd

	def _unMesaj(self, fd):
		"""(destinatia, datele) sau None (coada goala, EAGAIN)"""
		if self.poll(fd) is False:
			return None
		b = bytearray(self.MESAJ)
		try:
			self._io(fd, 2, b)
		except (IOError, OSError) as e:
			if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR):
				return None
			raise
		self._reactiveaza(fd)
		lung = b[18]
		if not 1 <= lung <= CEC_LUNGIME_MAX:
			return (b[1] & 0x0F, b"")
		return (b[1] & 0x0F, bytes(b[2:2 + lung]))

	def ioctl(self, fd, cerere, arg=0):
		if cerere == CEC_GOLESTE:
			for _i in range(64):
				if self._unMesaj(fd) is None:
					break
			return 0
		if cerere == CEC_ADRESA:
			b = bytearray(8)
			self._io(fd, 1, b)
			if isinstance(arg, bytearray) and len(arg) >= 4:
				arg[0], arg[1], arg[2], arg[3] = b[2], b[0], b[1], b[2]
			return 0
		return self._io(fd, cerere, arg)

	def scrie(self, fd, date):
		date = bytearray(date)
		if len(date) < 3:
			return 0
		corp = date[2:2 + date[1]]
		b = bytearray(self.MESAJ)
		b[0] = date[0] & 0x0F
		b[1:1 + len(corp)] = corp
		b[17] = len(corp)
		b[18] = 1
		self._io(fd, 3, b)
		return len(date)

	def citeste(self, fd, n):
		iesire = bytearray()
		for _i in range(self.PE_CITIRE):
			if len(iesire) + 2 + CEC_LUNGIME_MAX > max(n, 2 + CEC_LUNGIME_MAX):
				break
			m = self._unMesaj(fd)
			if m is None:
				break
			dest, corp = m
			if corp:
				iesire.extend(bytearray([dest, len(corp)]) + bytearray(corp))
		return bytes(iesire)


class Cec(object):
	"""Nodul CEC al driverului (deschis tot timpul pe un receptor care il are): numele pe televizor, raspunsurile la
	intrebarile televizorului, trimiterea si starea ultimului mesaj."""

	def __init__(self, deschide=None, scrieFd=None, inchide=None, ioctl=None, ceas=None, timer=None, citesteFd=None,
			nume=None, inStandby=None, telecomanda=None, injecteaza=None, panou=None, poll=None, dupaPoll=None,
			inFir=None, stareFir=None, notificator=None):
		# 0.8.0 (AS186): pe Dreambox nodul se citeste si se scrie prin NodCecDream (numai cand probele nu dau altele)
		dream = NodCecDream(ioctl=ioctl) if CEC_DREAM else None
		if dream is not None:
			deschide = deschide or dream.deschide
			scrieFd = scrieFd or dream.scrie
			citesteFd = citesteFd or dream.citeste
			ioctl = dream.ioctl
		self.deschideFd = deschide or os.open
		self.pollFd = poll or areDate
		self.dupaPoll = dupaPoll     # None = aflat la deschidere (citireDupaPoll); False dupa un poll care a mintit
		self.citireSigura = None     # cand s-a facut ultima citire de control (familia libreader)
		self.inFir = inFir           # None = ca dupaPoll, aflat o data: apelurile pe nod in firul de lucru CEC
		self.blocat = False          # un apel in driver nu s-a intors: CEC oprit pana se intoarce (0.7.5 CEZ: apoi se reia)
		self.stareFir = stareFir or stareFir_   # (starea, wchan) firului de lucru CEC; probele dau alta
		self._deInchis = None        # 0.7.5 CEZ: nodul inchis cat CEC era oprit; close() se face la reluare
		self._blocataLa = None       # 0.7.5 CEZ: cererea ramasa in driver cand s-a oprit CEC
		self.reluari = 0             # 0.7.5 CEZ: de cate ori s-a reluat CEC singur dupa oprire
		self._lucru = None           # firul de lucru CEC (FirCec), pornit la prima cerere
		self._cereri = []            # cererile puse firului de lucru, cu rezultatul neluat inca (in ordine)
		self._iau = False            # _iaRezultatele in curs (un dupa(...) care pune alta cerere nu o reia)
		self._citireInCoada = False  # un pas al citirii e la firul de lucru (cel mult unul)
		self._seDeschide = False     # deschiderea e la firul de lucru
		self.scrieFd = scrieFd or os.write
		self.inchideFd = inchide or os.close
		self.citesteFd = citesteFd or os.read
		self.ioctl = ioctl
		self.ceas = ceas or time.time
		self.ceasLucru = ceas or time.monotonic   # cat sta un apel in driver (un salt al orei nu opreste CEC)
		self.faceTimer = timer or _faTimer
		# PRF0212B: citirea la cerere (eSocketNotifier pe nod); numai cu ceasurile adevarate ale enigma2 sau cand proba
		# da un notificator fals; probele vechi (ceasul lor, fara notificator) merg ca inainte.
		# PRF0212C: StandbyTv da mereu un ceas (timer or _faTimer), deci „timer is None” nu era niciodata adevarat pe
		# receptor si notificatorul nu se facea (masurat pe .129: citirea la 100 ms, notificator False); ceasul adevarat
		# al enigma2 (_faTimer) primeste si el notificatorul
		self.faceNotificator = notificator if notificator is not None else (
			_faNotificator if (timer is None or timer is _faTimer) else None)
		self.notificator = None
		self.modCitire = "ceas"      # "ceas" (intervalul de pana acum) sau "eveniment" (notificatorul dovedit)
		self.octetiCititi = 0        # octetii cititi din nod pe firul principal (cine i-a luat: notificatorul sau ceasul)
		self.aduseNotificator = 0    # citirile cu date facute la trezirea notificatorului
		self.rateNotificator = 0     # citirile de rezerva cu date (nu dovedesc un defect al notificatorului)
		self.goaleNotificator = 0    # trezirile la rand fara nimic de citit
		self.notificatorRefuzat = None   # motivul pentru care notificatorul s-a oprit (pana la repornirea interfetei)
		self.timerVerificare = None
		self._verificaDeLa = None    # octetiCititi cand ceasul a vazut un mesaj (poll(0)) si l-a lasat notificatorului
		self.nume = nume or numeTv
		self.inStandby = inStandby or _inStandby
		self.fd = None
		import threading
		self._scriereOprita = threading.Event()
		self._jurnalLacat = threading.Lock()
		self._jurnalScriere = threading.Lock()
		self._jurnalUltim = None
		self._jurnalFir = False
		self._jurnalGeneratie = 0
		self._jurnalPublicat = 0
		self._deschidereRestanta = False
		self._redeschideDupa = False
		self.timerAnunt = None
		self.timerCitire = None
		self.incercariAnunt = 0
		self.tampon = bytearray()
		self.ultimul = None          # {"mesaj", "cand", "trimis"}
		self.raspunde = None         # True = ultimul write a trimis, False = a intors 0 sau a cazut
		self.adresa = None
		self.logica = None           # adresa logica data de driver (ioctl 1)
		self.primite = 0             # mesajele primite de la deschidere
		self.ultimaPrimire = None    # {"mesaj", "cand"}
		self.numeTrimis = None       # {"nume", "cand", "trimis"}
		self.numeCerut = None        # cand a cerut televizorul numele ultima oara (<Give OSD Name>)
		self.telecomanda = telecomanda or telecomandaPornita
		self.injecteaza = injecteaza or _injecteaza
		self.panou = panou or deschidePanou
		self._activ = None           # televizorul arata intrarea receptorului: True, False (stiut ca nu) sau None (nu se
		                             # stie: la pornire, pana vine un mesaj); din mesajele CEC sau din raspunsul nostru;
		                             # citit si scris prin proprietatea activ (fiecare schimbare, un rand in jurnalul CEC)
		self.sursaAmanata = None     # (mesajul de sursa, cand): venit cat adresa noastra fizica nu se stia (SURSA_AMANATA_S)
		self.codRefuzat = False      # am raspuns <Feature Abort> la <Give Device Vendor ID> cat codul televizorului nu se stia
		self.sursaIntrebata = False  # <Request Active Source> trimis dupa primul anunt bun (o data)
		self.trezitLa = None         # cand s-a trezit receptorul ultima oara (ceasul monoton; pauza la <Standby>)
		self.standbyTv = None        # functia care pune receptorul in standby (probele o inlocuiesc)
		self.trezesteReceptorul = None   # functia care trezeste receptorul (probele o inlocuiesc)
		self.activLaStandby = False  # eram sursa la intrarea in standby, si nimic nu a spus altfel intre timp
		self.meniuActiv = True       # <Menu Status> trimis televizorului
		self.codTv = None            # codul de producator al televizorului (3 octeti), cand se stie
		self.codTvIntrebat = None    # cand l-am intrebat ultima oara
		self.tastaTinuta = None      # tasta receptorului apasata acum de pe telecomanda televizorului
		self.tvRidica = False        # SMG1512A: televizorul a trimis macar o data <User Control Released> (apasare)
		self.okAsteapta = False      # OK apasat, inca nehotarat: scurt (OK) sau tinut (panoul)
		self.okLung = False
		self.timerOk = None
		self.timerEliberare = None
		self.ultimaTasta = None      # {"ui", "cod", "cand"}
		self.stareTv = None          # ultimul <Report Power Status> al televizorului (0 pornit, 1 standby, 2/3 in trecere)
		self.putereTvStinsa = None
		self.radacinaPutereTv = RADACINA
		self.putereTvLa = self.putereTvConsumataLa = self.putereTvIntrebataLa = None
		self.tvPornitLa = None       # ceasul monoton al ultimului semn ca televizorul e pornit (stare, tasta, alegerea noastra)
		self.tvNepornitLa = None     # ceasul monoton al ultimului <Report Power Status> „nu e pornit” (standby, in trecere)
		self.altaSursaLa = None      # ceasul monoton al ultimului mesaj care a spus ca televizorul arata altceva (sau s-a stins)
		self.aprindereActiva = False  # StandbyTv incearca acum sa aprinda televizorul (un <Standby> de la el nu ne stinge)
		self.sursaIntrebataLa = None  # ceasul monoton al ultimului <Request Active Source> trimis de noi
		self.altaSursaPlanificata = None  # {"cand", "motiv"}: standby-ul de dupa trecerea televizorului pe alta sursa
		self.timerAltaSursa = None
		self.jurnalCec = []          # jurnalul CEC, cel mult JURNAL_CEC_MAX intrari (cele mai vechi ies)
		self.golite = 0              # golirile cozii driverului dupa un inceput de neinteles
		self.timerJurnalTmp = None   # scrierea jurnalului CEC in JURNAL_TMP (asistenta), cel mult una la JURNAL_TMP_MS
		self.jurnalTmpAsteapta = False

	@property
	def activ(self):
		return self._activ

	@activ.setter
	def activ(self, valoare):
		"""Sursa activa (True / False / None); trecerea la False ("stiut ca televizorul arata altceva") se noteaza in jurnalul
		CEC ("activ din=... la=False"), langa mesajul care a facut-o: la asistenta se vede de ce la standby a plecat numai
		<Inactive Source>. Trecerile la True / None se vad din mesajele primite si trimise."""
		vechi = self._activ
		self._activ = valoare
		if valoare is False and vechi is not False:
			self._noteaza("activ", din=vechi, la=valoare)

	def _noteaza(self, fel, **campuri):
		"""O intrare in jurnalul CEC: ora, felul (primit, trimis, tasta, golit) si campurile date. Un anunt primit la fel
		ca intrarea de dinainte (MESAJE_STRANSE) mareste repetat si muta ultima pe intrarea veche."""
		try:
			acum = round(self.ceas(), 3)
			u = self.jurnalCec[-1] if self.jurnalCec else None
			if (fel == "primit" and campuri.get("mesaj") in MESAJE_STRANSE and u is not None and u.get("fel") == "primit"
					and all(u.get(k) == campuri.get(k) for k in ("dest", "mesaj", "date"))):
				u["repetat"] = u.get("repetat", 1) + 1
				u["ultima"] = acum
				self._jurnalTmpCurand()
				return
			campuri["t"] = acum
			campuri["fel"] = fel
			self.jurnalCec.append(campuri)
			if len(self.jurnalCec) > JURNAL_CEC_MAX:
				del self.jurnalCec[:len(self.jurnalCec) - JURNAL_CEC_MAX]
		except Exception:
			pass
		self._jurnalTmpCurand()

	def _jurnalTmpCurand(self):
		"""Jurnalul CEC in JURNAL_TMP la JURNAL_TMP_MS dupa prima intrare noua (o rafala de taste = o scriere)."""
		if self.jurnalTmpAsteapta:
			return
		try:
			if self.timerJurnalTmp is None:
				self.timerJurnalTmp = self.faceTimer(self.cereJurnalTmp)
			self.timerJurnalTmp.start(JURNAL_TMP_MS, True)
			self.jurnalTmpAsteapta = True
		except Exception as e:
			_jurnal("jurnalul CEC in %s: %r" % (JURNAL_TMP, e), "cec-jurnal-tmp")

	def fotografieJurnal(self):
		"""Starea si copiile randurilor, luate pe interfata; formatarea nu atinge obiectul CEC."""
		setari = {}
		try:
			c = _cfg()
			setari = {"stinge": bool(c.cec_stinge.value), "porneste": bool(c.cec_porneste.value),
				"telecomanda": bool(c.cec_telecomanda.value), "stinge_orice_sursa": stingeOriceSursa()}
			setari["hdmi_oprit"] = bool(c.hdmi_oprit.value)
			if hasattr(c, "cec_alta_sursa"):
				setari["alta_sursa"] = bool(c.cec_alta_sursa.value)
		except Exception:
			pass
		u = self.ultimul or {}
		stare = [("deschis", self.fd is not None), ("blocat", bool(self.blocat)), ("libreader", self.inFir),
			("logica", self.logica), ("adresa", textAdresa(self.adresaStiuta())),
			("activ", self.activ), ("cod_tv", hexa(bytearray(self.codTv)) if self.codTv else None),
			("primite", self.primite), ("golite", self.golite), ("raspunde", self.raspunde),
			("ultimul", ("%s/%s" % (u.get("mesaj"), "trimis" if u.get("trimis") else "netrimis")) if u else None),
			("pid", os.getpid())] + sorted(setari.items())
		# pid = procesul interfetei care a scris fisierul (0.7.5 ASY): un fisier ramas de la alt proces (o interfata
		# mai veche, fara scriitor, ori o proba cu fisiere legate) se vede dupa el (TODO 14.11 19:13)
		return self.ceas(), stare, [dict(x) for x in self.jurnalCec[-JURNAL_TMP_RANDURI:]]

	def textJurnal(self):
		"""API sincron explicit pentru citirea textului complet."""
		return self._textJurnalFotografie(self.fotografieJurnal())

	@staticmethod
	def _textJurnalFotografie(fotografie):
		acum, stare, jurnal = fotografie
		def ora(t):
			try:
				return time.strftime("%H:%M:%S", time.localtime(t)) + (".%03d" % int(round((t % 1) * 1000) % 1000))
			except Exception:
				return str(t)
		randuri = [u"# HD Satelit: jurnalul CEC (ultimele %d intrari), scris la %s" % (JURNAL_TMP_RANDURI, ora(acum)),
			u"stare: " + u" ".join(u"%s=%s" % (k, v) for k, v in stare)]
		for x in jurnal:
			campuri = u" ".join(u"%s=%s" % (k, ora(x[k]) if k == "ultima" else x[k]) for k in sorted(x) if k not in ("t", "fel"))
			randuri.append(u"%s %s %s" % (ora(x.get("t", 0)), x.get("fel", u"?"), campuri))
		return u"\n".join(randuri) + u"\n"

	def scrieJurnalTmp(self):
		"""API sincron explicit pentru unelte; interfata foloseste cereJurnalTmp."""
		self.jurnalTmpAsteapta = False
		try:
			text = self.textJurnal()
			with self._jurnalLacat:
				self._jurnalGeneratie += 1
				generatie = self._jurnalGeneratie
			return self._scrieJurnalText(generatie, text)
		except Exception as e:
			_jurnal("jurnalul CEC in %s: %r" % (JURNAL_TMP, e), "cec-jurnal-tmp")
			return False

	def _scrieJurnalText(self, generatie, text):
		try:
			with self._jurnalScriere:
				if generatie <= self._jurnalPublicat:
					return True
				nou = JURNAL_TMP + ".nou"
				with io.open(nou, "w", encoding="utf-8") as f:
					f.write(text)
				os.replace(nou, JURNAL_TMP)
				self._jurnalPublicat = generatie
			return True
		except Exception as e:
			_jurnal("jurnalul CEC in %s: %r" % (JURNAL_TMP, e), "cec-jurnal-tmp")
			return False

	def cereJurnalTmp(self):
		"""Fotografia pe interfata, formatarea si scrierea atomica pe lucratorul unic."""
		self.jurnalTmpAsteapta = False
		pornire = False
		try:
			fotografie = self.fotografieJurnal()
			with self._jurnalLacat:
				self._jurnalGeneratie += 1
				self._jurnalUltim = (self._jurnalGeneratie, fotografie)
				if self._jurnalFir:
					return True
				self._jurnalFir = True
				pornire = True
			import _thread
			_thread.start_new_thread(self._scrieJurnalInFir, ())
			return True
		except Exception as e:
			if pornire:
				with self._jurnalLacat:
					self._jurnalFir = False
			_jurnal("lucratorul jurnalului CEC: %r" % (e,), "cec-jurnal-tmp")
			return False

	def _scrieJurnalInFir(self):
		import threading
		threading.current_thread().name = "HdsCecJurnal"
		while True:
			with self._jurnalLacat:
				cerere, self._jurnalUltim = self._jurnalUltim, None
				if cerere is None:
					self._jurnalFir = False
					return
			try:
				self._scrieJurnalText(cerere[0], self._textJurnalFotografie(cerere[1]))
			except Exception as e:
				_jurnal("formatarea jurnalului CEC: %s" % type(e).__name__, "cec-jurnal-tmp")

	def _tasta(self, cod, steag):
		"""O tasta a receptorului data mai departe (injecteaza), trecuta si in jurnal."""
		self._noteaza("tasta", cod=cod, steag=steag)
		self.injecteaza(cod, steag)

	def _ioctlPe(self, fd, cerere, arg=0):
		if self.ioctl is not None:
			return self.ioctl(fd, cerere, arg)
		import fcntl
		return fcntl.ioctl(fd, cerere, arg)

	def _ioctl(self, cerere, arg=0):
		return self._ioctlPe(self.fd, cerere, arg)

	def deschis(self):
		return self.fd is not None

	def deschide(self, pe_fir=False):
		if self.fd is not None:
			return True
		if pe_fir:
			return self._deschideInFir()
		if not os.path.exists(CEC):
			return False
		# Redeschiderea asteapta si close-ul vechi pus dupa o scriere EAGAIN.
		if self._cuFir() or self._cereri or self.blocat or self._deInchis is not None:
			return self._deschideInFir()
		try:
			self.fd = self.deschideFd(CEC, os.O_RDWR | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0))
		except OSError as e:
			_jurnal("nu pot deschide %s: %s" % (CEC, e), "cec-deschide")
			self.fd = None
			return False
		_jurnal("CEC pornit (%s)" % CEC, "cec-pornit")
		import threading
		self._scriereOprita = threading.Event()
		self.tampon = bytearray()
		self.incercariAnunt = 0
		try:
			self._ioctl(CEC_GOLESTE)
		except Exception as e:
			_jurnal("golirea cozii CEC: %r" % (e,), "cec-goleste")
		self._pornesteAnuntul()
		self._pornesteNotificatorul()
		self._pornesteCitirea()
		# 0.7.5 ASY: fisierul ramas de la alt proces (o interfata fara scriitor, o proba cu fisiere legate) se rescrie acum,
		# nu abia la primul mesaj: doua randuri in tmpfs (TODO 14.11 19:13)
		self.cereJurnalTmp()
		return True

	def _deschideInFir(self):
		"""deschide() pe familia libreader: open() si golirea cozii le face firul de lucru CEC. Ceasul citirii porneste
		acum (pasii lui iau raspunsul, si opresc CEC daca open() ramane in driver), anuntul cand nodul e deschis.
		Intoarce True / False daca raspunsul a venit pe loc, altfel None."""
		if self._deschidereRestanta:
			# O deschidere anulata trebuie intai preluata si inchisa, apoi cea noua.
			if not self._seDeschide:
				self._redeschideDupa = True
			self._pornesteCitirea()
			return None
		if self._seDeschide or (self.blocat and not self._incearcaReluarea()):
			return None
		if self.fd is not None:
			return True              # 0.7.5 CEZ: nodul deschis chiar de cererea intoarsa la reluarea de mai sus
		self._seDeschide = True
		self._deschidereRestanta = True
		self._pornesteCitirea()
		return self._cere("deschiderea lui", _deschideNodul, (self.deschideFd, self._ioctlPe, CEC), self._deschisInFir, asteapta=False)

	def _deschisInFir(self, rezultat, eroare):
		self._deschidereRestanta = False
		if not self._seDeschide:
			# inchide() intre timp: nodul deschis acum se inchide la loc
			if eroare is None:
				self._cere("inchiderea lui", self.inchideFd, (rezultat[0],), self._inchis)
			if self._redeschideDupa:
				self._redeschideDupa = False
				return self._deschideInFir()
			return False
		self._seDeschide = False
		if isinstance(eroare, CecNefacut):
			return self._deschideInFir()     # 0.7.5 CEZ: sarita cat CEC era oprit: din nou, dupa reluare
		if eroare is not None:
			if getattr(eroare, "errno", None) not in (errno.ENOENT, errno.ENOTDIR):
				_jurnal("nu pot deschide %s: %s" % (CEC, eroare), "cec-deschide")
			self._opresteTimer(self.timerCitire)
			return False
		self.fd, eroareGolire = rezultat
		import threading
		self._scriereOprita = threading.Event()
		_jurnal("CEC pornit (%s)" % CEC, "cec-pornit")
		self.tampon = bytearray()
		self.incercariAnunt = 0
		if eroareGolire is not None:
			_jurnal("golirea cozii CEC: %r" % (eroareGolire,), "cec-goleste")
		self._pornesteAnuntul()
		if not self._cuFir():
			# PRF0212B: nodul obisnuit (deschis tot prin firul de lucru, apoi citit pe firul principal): citirea la cerere
			self._pornesteNotificatorul()
		self.cereJurnalTmp()
		return True

	def _pornesteAnuntul(self):
		try:
			if self.timerAnunt is None:
				self.timerAnunt = self.faceTimer(self.anunta)
			self.timerAnunt.start(ANUNT_MS, True)
		except Exception as e:
			_jurnal("anuntul CEC: %r" % (e,), "cec-anunt")

	def _pornesteCitirea(self):
		try:
			if self.timerCitire is None:
				self.timerCitire = self.faceTimer(self._pasCitire)
			self.timerCitire.start(self.intervalCitire(), False)
		except Exception as e:
			_jurnal("citirea CEC: %r" % (e,), "cec-citire-timer")

	def inchide(self):
		self.putereTvStinsa = None
		self.putereTvLa = self.putereTvConsumataLa = self.putereTvIntrebataLa = None
		self._scriereOprita.set()
		self._redeschideDupa = False
		self.opresteTastele()
		self._opresteNotificatorul()
		for t in (self.timerAnunt, self.timerCitire, self.timerVerificare):
			if t is not None:
				try:
					t.stop()
				except Exception:
					pass
		self.tampon = bytearray()
		self._seDeschide = False
		if self.fd is None:
			return
		fd, self.fd = self.fd, None
		if self._cuFir() or self._cereri:
			# familia libreader: close() il face firul de lucru CEC, dupa cererile din coada; nu-l asteapta nimeni (dupa
			# oprirea CEC nici nu se mai face: ar astepta acelasi driver; 0.7.5 CEZ: se face la reluarea CEC)
			if self.blocat:
				self._deInchis = fd
			else:
				self._cere("inchiderea lui", self.inchideFd, (fd,), self._inchis)
		else:
			try:
				self.inchideFd(fd)
			except OSError as e:
				_jurnal("inchiderea CEC: %s" % e, "cec-inchide")
		_jurnal("CEC oprit", "cec-oprit")

	def _inchis(self, rezultat, eroare):
		if eroare is not None:
			_jurnal("inchiderea CEC: %s" % eroare, "cec-inchide")

	def _dinIoctl(self, buf):
		"""Octetii lui ioctl 1: [adresa logica, adresa fizica (doi octeti), adresa logica]. Tine minte adresa logica;
		intoarce adresa fizica (doi octeti) sau None."""
		if 0x01 <= buf[0] <= 0x0E:     # 0 e televizorul, 0x0F nicio adresa: driverul inca nu si-a gasit una
			self.logica = buf[0]
		if (buf[1] or buf[2]) and not (buf[1] == 0xFF and buf[2] == 0xFF):     # 0.0.0.0 si f.f.f.f: nicio adresa
			return bytes(buf[1:3])
		return None

	def _adreseDinDriver(self):
		"""ioctl 1: tine minte adresa logica; intoarce adresa fizica (doi octeti) sau None. Pe familia libreader nimic
		aici: adresele le citeste firul de lucru CEC (la anunt si cu mesajele primite cat nu se stiu)."""
		if self.fd is None or self._cuFir():
			return None
		try:
			buf = bytearray(4)
			self._ioctl(CEC_ADRESA, buf)
		except Exception as e:
			_jurnal("adresa CEC din driver: %r" % (e,), "cec-adresa")
			return None
		return self._dinIoctl(buf)

	def _adreseVenite(self, adrese):
		"""(adresa din EDID, octetii lui ioctl 1 sau eroarea lui), de la firul de lucru: adresa logica si adresa fizica
		tinute minte. Intoarce adresa fizica stiuta."""
		a, buf = adrese
		if isinstance(buf, Exception):
			_jurnal("adresa CEC din driver: %r" % (buf,), "cec-adresa")
		elif buf is not None:
			dinDriver = self._dinIoctl(buf)
			if a is None:
				a = dinDriver
		if a is not None:
			self.adresa = a
			if self.sursaAmanata is not None:
				self._reiaSursaAmanata()      # un mesaj de sursa venit cat adresa nu se stia (CEC2)
		return self.adresa

	def _cereAdresele(self, dupa=None):
		"""Familia libreader: adresele citite de firul de lucru CEC; dupa(adresa fizica) cand vin. Intoarce ce intoarce
		dupa (fara dupa, adresa fizica) daca au venit pe loc, altfel None."""
		def venite(adrese, eroare):
			if eroare is not None:
				_jurnal("adresa CEC: %r" % (eroare,), "cec-adresa")
				a = self.adresa
			else:
				a = self._adreseVenite(adrese)
			return dupa(a) if dupa is not None else a
		return self._cere("citirea adreselor din", _adreseNod, (self._ioctlPe, self.fd), venite)

	def adresaFizica(self):
		"""Adresa fizica (doi octeti): din EDID-ul televizorului, altfel ioctl 1 al driverului; None daca nu se stie. Pe
		familia libreader, cea tinuta minte; pana la prima citire buna o cere firului de lucru (vine pe loc sau mai
		tarziu)."""
		if self._cuFir():
			if self.adresa is None and self.fd is not None and not self.blocat:
				return self._cereAdresele()
			return self.adresa
		a = adresaDinSink()
		if a is None:
			a = self._adreseDinDriver()
		if a is not None:
			self.adresa = a
			if self.sursaAmanata is not None:
				self._reiaSursaAmanata()
		return a

	def tipAparat(self):
		"""Tipul din <Report Physical Address>: cel care se potriveste cu adresa logica luata de driver (TIP_DUPA_LOGICA),
		playback cat adresa logica nu se stie."""
		return TIP_DUPA_LOGICA.get(self.logica, CEC_TIP_PLAYBACK)

	def _amanaSursa(self, mesaj):
		"""Un mesaj de sursa (fel, adresa, vechi) venit cat adresa noastra fizica nu se stie: fara concluzie acum (nu e
		"alta sursa"), reluat de _reiaSursaAmanata cand vine adresa. Ramane numai ultimul."""
		try:
			self.sursaAmanata = (mesaj, self.ceasLucru())
		except Exception:
			self.sursaAmanata = None
			return
		self._noteaza("sursa_amanata", motiv="adresa noastra nu se stie inca", adresa=textAdresa(mesaj[1]))

	def _reiaSursaAmanata(self):
		"""Adresa noastra a venit: mesajul de sursa amanat se judeca acum (daca nu e mai vechi de SURSA_AMANATA_S)."""
		p, self.sursaAmanata = self.sursaAmanata, None
		if p is None or self.adresa is None:
			return
		(fel, adresa, vechi), cand = p
		try:
			if self.ceasLucru() - cand > SURSA_AMANATA_S:
				self._noteaza("sursa_amanata_veche", adresa=textAdresa(adresa))
				return
			if fel == "sursa":
				if adresa != self.adresa and not self._raspunsVechi(adresa, cand):
					self._altaSursaActiva(adresa)
			else:
				self._caleNoua(adresa, vechi)
		except Exception as e:
			_jurnal("mesajul de sursa amanat: %r" % (e,), "cec-sursa-amanata")

	def adresaStiuta(self):
		"""Pentru pagina web: adresa fizica tinuta minte; pe celelalte familii, daca nu e, cea din EDID, citita acum."""
		if self.adresa is not None or self._cuFir():
			return self.adresa
		return adresaDinSink()

	def trimite(self, destinatie, cod, parametri=b"", dupa=None):
		"""Un mesaj; True daca driverul l-a trimis (write > 0). Coada mesajelor primite nu se goleste aici: o intrebare
		a televizorului venita intre doi pasi ai citirii trebuie sa primeasca raspuns. dupa(trimis), daca e dat, se
		cheama cu rezultatul (si cand nodul e inchis sau CEC oprit: False) si trimite intoarce ce intoarce el. Pe familia
		libreader scrierea o face firul de lucru CEC: cat e inca acolo, trimite intoarce None, iar rezultatul se noteaza
		(si dupa se cheama) la un pas urmator al citirii."""
		if self.fd is None or self._oprit():
			return dupa(False) if dupa is not None else False
		date = cadru(destinatie, cod, parametri)
		oprit = self._scriereOprita
		def rezultat(n, eroare):
			if oprit is not self._scriereOprita or oprit.is_set():
				return False
			return self._scris(destinatie, cod, date, n, eroare, dupa)
		if self._cuFir() or self._cereri:
			return self._cere("scrierea in", _scrieNodReincearca, (self.scrieFd, self.fd, date, oprit),
				rezultat)
		try:
			n, eroare = self.scrieFd(self.fd, date), None
		except OSError as e:
			if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR):
				return self._cere("scrierea in", _scrieNodReincearca, (self.scrieFd, self.fd, date, oprit),
					rezultat, asteapta=False)
			n, eroare = 0, e
		return self._scris(destinatie, cod, date, n, eroare, dupa)

	def _scris(self, destinatie, cod, date, n, eroare=None, dupa=None):
		"""Rezultatul scrierii unui mesaj (n octeti scrisi sau eroarea), notat in jurnal si in starea ultimului mesaj."""
		if eroare is not None:
			_jurnal("trimiterea CEC %s: %s" % (NUME_MESAJ.get(cod, hex(cod)), eroare), "cec-trimite")
			n = 0
		trimis = bool(n and n > 0)
		campuri = {}
		durata = getattr(self, "_durataCerere", None)
		if durata is not None:
			# familia libreader (0.7.5 CEC4): cat a stat write() in driver; arata daca driverul asteapta linia CEC
			campuri["ms"] = int(round(durata * 1000))
		self._noteaza("trimis", catre=destinatie & 0x0F, mesaj=NUME_MESAJ.get(cod, "%02x" % cod),
			date=hexa(bytearray(date)[2:]), ok=trimis, **campuri)
		self.ultimul = {"mesaj": NUME_MESAJ.get(cod, "%02x" % cod), "cand": self.ceas(), "trimis": trimis}
		self.raspunde = trimis
		if not trimis:
			motiv = "driverul a ramas ocupat" if getattr(eroare, "errno", None) in (
				errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR) else "televizorul nu raspunde la CEC"
			_jurnal("CEC: mesajul %s nu s-a trimis (%s)" % (self.ultimul["mesaj"], motiv),
				"cec-netrimis")
		return dupa(trimis) if dupa is not None else trimis

	def trimiteNumele(self, destinatie=CEC_TV, dupa=None):
		"""<Set OSD Name> cu numele de acum (numeTv: cel din setari sau modelul simplificat); dupa(trimis) ca la
		trimite."""
		try:
			nume = self.nume() or NUME_REZERVA
		except Exception as e:
			_jurnal("numele pe televizor: %r" % (e,), "cec-nume")
			nume = NUME_REZERVA
		nume = numeAles(nume) or NUME_REZERVA

		def trimis(ok):
			self.numeTrimis = {"nume": nume, "cand": self.ceas(), "trimis": ok}
			if ok:
				_jurnal("numele pe televizor: %s" % nume, "cec-nume-trimis")
			return dupa(ok) if dupa is not None else ok
		return self.trimite(destinatie, CEC_SET_OSD_NAME, nume.encode("ascii", "replace"), dupa=trimis)

	def anunta(self):
		"""Dupa deschidere: <Report Physical Address> catre toti si numele catre televizor; din nou la ANUNT_REPETA_MS
		cat CEC nu e gata (write = 0), de cel mult ANUNT_INCERCARI ori. Pe familia libreader adresele le citeste firul de
		lucru CEC, iar anuntul pleaca dupa ele."""
		if self.fd is None or self._oprit():
			return
		if self._cuFir():
			self._cereAdresele(self._anuntaLa)
			return
		self._adreseDinDriver()
		self._anuntaLa(self.adresaFizica())

	def _anuntaLa(self, a):
		"""Anuntul cu adresa fizica `a` (None: fara <Report Physical Address>); restul dupa scrierea numelui."""
		if a is not None:
			self.trimite(CEC_TOTI, CEC_REPORT_PHYSICAL_ADDRESS, a + bytes(bytearray([self.tipAparat()])))
		self.trimiteNumele(dupa=self._dupaAnunt)

	def _dupaAnunt(self, ok):
		"""Numele a plecat (ok) sau nu (CEC inca negata): anuntul din nou, apoi codul televizorului si sursa activa.
		Nimic dupa oprirea CEC sau inchiderea nodului (ceasul anuntului ramane oprit)."""
		if self.fd is None or self.blocat:
			return
		if not ok and self.incercariAnunt < ANUNT_INCERCARI:
			self.incercariAnunt += 1
			try:
				self.timerAnunt.start(ANUNT_REPETA_MS, True)
			except Exception as e:
				_jurnal("anuntul CEC: %r" % (e,), "cec-anunt")
			return
		try:
			if self.codTv is None and self.telecomanda():
				self.intreabaCodTv()        # televizorul poate sa nu mai intrebe el (si-a tinut minte aparatul)
		except Exception as e:
			_jurnal("codul televizorului: %r" % (e,), "cec-cod-tv")
		self.intreabaSursa()
		self.sursaDacaTvPeNoi()

	def intreabaSursa(self):
		"""O data, dupa primul anunt bun, cat nu se stie ce arata televizorul: <Request Active Source> catre toti. Aparatul
		de pe ecran (sau televizorul, pe tunerul lui) raspunde cu <Active Source>; o adresa care nu e a noastra spune ca
		televizorul arata altceva (activ = False), deci la standby si la oprire pleaca numai <Inactive Source>."""
		if self.sursaIntrebata or self.activ is not None or self.fd is None:
			return False
		self.sursaIntrebata = True
		try:
			self.sursaIntrebataLa = self.ceasLucru()
		except Exception:
			pass
		try:
			return self.trimite(CEC_TOTI, CEC_REQUEST_ACTIVE_SOURCE)
		except Exception as e:
			_jurnal("intrebarea sursei active: %r" % (e,), "cec-sursa")
			return False

	def sursaDacaTvPeNoi(self):
		"""<Active Source> numai cand mesajele spun ca televizorul e pe intrarea receptorului (sursa acum, sau la
		intrarea in standby fara alt mesaj de atunci) si tastele televizorului sunt pornite: televizorul afla cui
		trimite tastele, fara sa fie aprins sau mutat. La pornire, fara mesaje, nimic."""
		try:
			era = self.activ or self.activLaStandby
			self.activLaStandby = False
			if self.fd is not None and self.telecomanda() and not self.inStandby() and era:
				return self.anuntaSursaActiva()
		except Exception as e:
			_jurnal("sursa activa: %r" % (e,), "cec-sursa")
		return False

	# ---- mesajele primite

	def _pasCitire(self):
		try:
			# Doar cat protectia are consumatori. Acelasi nod si acelasi lucrator
			# confirma puterea; fara raspuns, observatia veche expira.
			acum = self.ceasLucru()
			if (self.fd is not None and self.putereTvConsumataLa is not None
				and 0 <= acum - self.putereTvConsumataLa < TV_CEC_INTREABA_S
				and (self.putereTvIntrebataLa is None or not 0 <= acum - self.putereTvIntrebataLa < TV_CEC_INTREABA_S)):
				self.putereTvIntrebataLa = acum
				self.trimite(CEC_TV, CEC_GIVE_DEVICE_POWER_STATUS)
			if self.notificator is not None and self.fd is not None:
				self._pasCuNotificator()
			else:
				self.citeste()
		except Exception as e:
			_jurnal("citirea CEC: %r" % (e,), "cec-citire")

	# ---- PRF0212B: citirea la cerere (notificatorul), cu ceasul ca plasa de siguranta

	def stareCitire(self):
		"""Cum se citesc mesajele primite: {"mod": "eveniment" / "ceas", "ms": intervalul ceasului, "aduse", "ratate",
		"refuzat": motivul opririi notificatorului sau None}."""
		return {"mod": self.modCitire if self.notificator is not None else "ceas", "ms": self.intervalCitire(),
			"notificator": self.notificator is not None, "aduse": self.aduseNotificator, "ratate": self.rateNotificator,
			"refuzat": self.notificatorRefuzat}

	def _pornesteNotificatorul(self):
		"""Notificatorul pe nodul deschis (nodul obisnuit, firul principal), la proba: ceasul ramane la intervalul de
		pana acum pana cand notificatorul aduce EVENIMENT_PROBA mesaje fara niciunul ratat."""
		if self.faceNotificator is None or self.notificatorRefuzat or self.fd is None or self.notificator is not None:
			return
		self.modCitire = "ceas"
		self.aduseNotificator = self.rateNotificator = self.goaleNotificator = 0
		self._verificaDeLa = None
		try:
			self.notificator = self.faceNotificator(self.fd, self._laNotificare)
		except Exception as e:
			self.notificator = None
			_jurnal("CEC: fara notificator pe nod (%r); citirea ramane la ceas" % (e,), "cec-eveniment")

	def _opresteNotificatorul(self):
		"""Notificatorul oprit (la inchiderea nodului sau dupa ce a ratat). Obiectul ramane tinut: se poate opri chiar din
		chemarea lui, iar enigma2 nu are voie sa-l stearga atunci."""
		n, self.notificator = self.notificator, None
		self.modCitire = "ceas"
		self._verificaDeLa = None
		self._opresteTimer(self.timerVerificare)
		if n is not None:
			try:
				n.stop()
			except Exception:
				pass
			self._notificatorOprit = n

	def _renuntaLaNotificator(self, motiv):
		aduse, ratate, era = self.aduseNotificator, self.rateNotificator, self.modCitire
		self.notificatorRefuzat = motiv
		self._opresteNotificatorul()
		self._repornesteCeasulCitirii()
		_jurnal("CEC: %s; notificatorul oprit, citirea ramane la ceas, %d ms (aduse de el %d, ratate %d, era %s)" % (
			motiv, self.intervalCitire(), aduse, ratate, era), "cec-eveniment")

	def _repornesteCeasulCitirii(self):
		if self.fd is not None and self.timerCitire is not None:
			try:
				self.timerCitire.start(self.intervalCitire(), False)
			except Exception as e:
				_jurnal("citirea CEC: %r" % (e,), "cec-citire-timer")

	def _laNotificare(self, _ce=None):
		"""Driverul are ceva de citit: pasul citirii acum. Dupa EVENIMENT_PROBA citiri cu date si niciun mesaj ratat,
		ceasul trece la CITIRE_LENTA_MS; EVENIMENT_GOALE treziri la rand fara date opresc notificatorul."""
		try:
			if self.notificator is None or self.fd is None:
				return
			inainte = self.octetiCititi
			self.citeste()
			if self.octetiCititi != inainte:
				self.goaleNotificator = 0
				self.aduseNotificator += 1
				if (self.modCitire != "eveniment" and self.aduseNotificator >= EVENIMENT_PROBA
						and self.notificator is not None):
					self.modCitire = "eveniment"
					self._repornesteCeasulCitirii()
					_jurnal("CEC: driverul anunta mesajele primite (%d aduse consecutiv); citirea la cerere, ceasul de "
						"siguranta la %d ms" % (self.aduseNotificator, CITIRE_LENTA_MS), "cec-eveniment")
			elif self.notificator is not None:
				self.goaleNotificator += 1
				if self.goaleNotificator >= EVENIMENT_GOALE:
					self._renuntaLaNotificator("poll() arata date de %d ori la rand fara nimic de citit" % self.goaleNotificator)
		except Exception as e:
			_jurnal("citirea CEC: %r" % (e,), "cec-citire")

	def _pasCuNotificator(self):
		"""Pasul ceasului cu notificatorul pornit. Un mesaj aratat de poll(0) se lasa notificatorului: _verificaNotificarea
		vine dupa VERIFICARE_NOTIFICARE_MS. Timerele sunt inainte de poll(), iar o bucla ocupata poate ajunge la verificare
		inaintea notificatorului. Citirea de rezerva nu il opreste: reia proba lui cu ceasul rapid. Fara mesaj aratat,
		citirea de pana acum ramane plasa de siguranta."""
		if self._verificaDeLa is not None:
			return
		if self.pollFd(self.fd) is True:
			self._verificaDeLa = self.octetiCititi
			try:
				if self.timerVerificare is None:
					self.timerVerificare = self.faceTimer(self._verificaNotificarea)
				self.timerVerificare.start(VERIFICARE_NOTIFICARE_MS, True)
				return
			except Exception as e:
				self._verificaDeLa = None
				_jurnal("citirea CEC: %r" % (e,), "cec-citire-timer")
		inainte = self.octetiCititi
		self.citeste()
		if self.octetiCititi != inainte:
			self._ratat("poll(0) nu a aratat un mesaj primit")

	def _verificaNotificarea(self):
		try:
			de_la, self._verificaDeLa = self._verificaDeLa, None
			if de_la is None or self.fd is None or self.notificator is None or self.octetiCititi != de_la:
				return       # notificatorul a luat mesajul intre timp (sau s-a oprit)
			self.citeste()
			if self.octetiCititi != de_la:
				self._ratat("poll() nu a trezit bucla la un mesaj primit")
		except Exception as e:
			_jurnal("citirea CEC: %r" % (e,), "cec-citire")

	def _ratat(self, motiv):
		"""Ceasul a citit date. Aceasta nu dovedeste un defect al notificatorului: poate nu a primit inca o tura.
		Driverul care nu trezeste ramane la ceasul rapid; unul bun poate dovedi din nou citirea la cerere."""
		self.rateNotificator += 1
		self.aduseNotificator = 0
		self.goaleNotificator = 0
		if self.modCitire != "ceas":
			self.modCitire = "ceas"
			self._repornesteCeasulCitirii()

	def citeste(self):
		"""Tot ce e acum in coada driverului, impartit in inregistrari; fiecare primeste raspunsul ei. Intoarce cate
		inregistrari s-au citit. Nu blocheaza: read() da 0 cand coada e goala (pe familia libreader citirea o face firul
		de lucru CEC, vezi _citesteInFir)."""
		if self.blocat and not self._incearcaReluarea():
			return 0
		if self._cereri or (self.fd is not None and self._cuFir()):
			return self._citesteInFir()
		if self.fd is None:
			return 0
		control = False
		if self.dupaPoll:
			are = self.pollFd(self.fd)
			if are is False:
				acum = self.ceas()
				if self.citireSigura is not None and 0 <= (acum - self.citireSigura) * 1000 < CITIRE_SIGURA_MS:
					return 0
				self.citireSigura = acum
				control = True
		inainte = len(self.tampon)
		for _i in range(CITIRI_PE_PAS):
			try:
				date = self.citesteFd(self.fd, 256)
			except (IOError, OSError) as e:
				if getattr(e, "errno", None) not in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR):
					_jurnal("citirea CEC: %s" % e, "cec-citeste")
				break
			if not date:
				break
			self.octetiCititi += len(date)
			self.tampon.extend(bytearray(date))
		if control and len(self.tampon) > inainte:
			self.dupaPoll = False
			_jurnal("CEC: poll() nu a aratat un mesaj primit; citirea revine la fiecare pas", "cec-poll")
		return self._imparte()

	def _imparte(self):
		"""Inregistrarile intregi din tampon, fiecare cu raspunsul ei; intoarce cate au fost."""
		n = 0
		while True:
			r = self._inregistrare()
			if r is None:
				break
			n += 1
			try:
				self._primit(*r)
			except Exception as e:
				_jurnal("raspunsul CEC: %r" % (e,), "cec-raspuns")
		return n

	def _citesteInFir(self):
		"""citeste() pe familia libreader. Pasul citirii (poll, read, adresele cat nu se stiu) il face firul de lucru CEC,
		cel mult unul odata; aici se iau rezultatele gata (si raspunsul deschiderii), se verifica daca un apel a ramas
		in driver si se impart inregistrarile. Firul principal nu atinge nodul."""
		self._iaRezultatele()
		if self._oprit():
			return 0
		if self.fd is not None and not self._citireInCoada:
			adrese = self.logica is None or self.adresa is None
			self._citireInCoada = True
			self._cere("citirea din", _pasCitireNod, (self.citesteFd, self.pollFd, self._ioctlPe, self.fd,
				bool(self.dupaPoll), adrese, self._firDeLucru()), self._citit, asteapta=False)
		return self._imparte()

	def _citit(self, rezultat, eroare):
		"""Rezultatul unui pas al citirii facut de firul de lucru CEC: datele in tampon, adresele."""
		self._citireInCoada = False
		if eroare is not None:
			_jurnal("citirea CEC: %r" % (eroare,), "cec-citire")
			return
		date, eroareCitire, adrese = rezultat
		if eroareCitire is not None and getattr(eroareCitire, "errno", None) not in (errno.EAGAIN, errno.EWOULDBLOCK,
				errno.EINTR):
			_jurnal("citirea CEC: %s" % eroareCitire, "cec-citeste")
		if adrese is not None:
			self._adreseVenite(adrese)
		if date and self.fd is not None:
			self.tampon.extend(bytearray(date))

	def _cuFir(self):
		"""Familia libreader: toate apelurile pe nod trec prin firul de lucru CEC (inFir, aflat o singura data, inainte
		de primul apel)."""
		if self.inFir is None:
			if self.dupaPoll is None:
				self.dupaPoll = citireDupaPoll()
			self.inFir = bool(self.dupaPoll)
		return self.inFir

	def _firDeLucru(self):
		if self._lucru is None:
			self._lucru = FirCec(self.ceasLucru)
		return self._lucru

	def _cere(self, ce, functie, argumente, dupa, asteapta=True):
		"""Familia libreader: functie(*argumente) pe firul de lucru CEC, dupa cererile puse inainte; dupa(rezultat,
		eroare) pe firul principal, cand s-a terminat. Cu firul liber, firul principal asteapta cel mult CITIRE_ASTEAPTA_S
		(un apel obisnuit ia sub o milisecunda); altfel rezultatul se ia la un pas urmator al citirii. Intoarce ce intoarce
		dupa, sau None cand cererea nu s-a terminat inca (ori CEC e oprit si nu s-a mai pus).
		Cu asteapta=False (pasul citirii, la CITIRE_MS, rezultatul nu merge la apelant) firul principal nu asteapta deloc:
		rezultatul il ia un ceas dupa PRELUARE_MS (_preia), deci mesajele primite (si tastele de pe telecomanda
		televizorului) vin tot in cateva milisecunde, nu la pasul urmator. Raportul 388460 (SF8008, procesorul plin de un
		plugin): asteptarea de 10 ms tinea firul principal 10-19 ms pe pas in medie, cu varfuri de 90-170 ms, fiindca dupa
		ea firul principal isi recapata GIL-ul tarziu (masurat pe Linux cu Python 3.14 si 1-3 fire ocupate)."""
		if self._oprit():
			return None
		c = CerereCec(ce, functie, argumente, dupa)
		liber = not self._cereri
		self._cereri.append(c)
		self._firDeLucru().pune(c)
		if liber and not self._iau:
			if asteapta or not self._preiaDupa(PRELUARE_MS):
				c.gata.wait(CITIRE_ASTEAPTA_S)
				self._iaRezultatele()
		return c.raspuns

	def _preiaDupa(self, ms):
		"""Ceasul (unul singur) care ia rezultatele firului de lucru CEC dupa `ms`. False daca nu se poate face un ceas
		(fara eTimer, probele vechi): atunci _cere asteapta ca inainte."""
		try:
			t = getattr(self, "timerPreluare", None)
			if t is None:
				t = self.timerPreluare = self.faceTimer(self._preia)
			if t is None:
				return False
			t.start(ms, True)
			return True
		except Exception as e:
			_jurnal("preluarea CEC: %r" % (e,), "cec-preluare")
			return False

	def _preia(self):
		"""Rezultatele gata ale firului de lucru CEC (pasul citirii) si inregistrarile venite cu ele, pe firul principal.
		Daca firul de lucru n-a terminat inca, rezultatul il ia pasul urmator al citirii (care verifica si apelurile
		ramase in driver)."""
		try:
			self._iaRezultatele()
			if not self._oprit():
				self._imparte()
				if self._cereri:
					self._preiaDupa(PRELUARE_MS)
		except Exception as e:
			_jurnal("citirea CEC: %r" % (e,), "cec-citire")

	def asteaptaScrierile(self, secunde):
		"""Oprirea completa: cel mult `secunde`, pana termina firul de lucru CEC cererile puse (familia libreader), apoi
		rezultatele lor. Pe celelalte placi scrierile sunt deja facute. Intoarce True daca nu mai e nimic in lucru."""
		termen = time.monotonic() + secunde
		for c in list(self._cereri):
			ramas = termen - time.monotonic()
			if ramas <= 0 or not c.gata.wait(ramas):
				break
		self._iaRezultatele()
		return not self._cereri

	def _iaRezultatele(self):
		"""Familia libreader: rezultatele cererilor terminate de firul de lucru CEC, in ordinea lor, pana la prima
		neterminata; dupa(...) al fiecareia, pe firul principal. 0.7.5 CEZ: un apel care a durat CITIRE_BLOCATA_S sau mai
		mult, dar s-a intors, NU mai opreste CEC (durata o masoara firul de lucru dupa ce isi ia inapoi GIL-ul, deci la un
		zap greu cuprinde si asteptarea dupa firul principal, lordjedy SF8008): numai un rand in jurnal."""
		if self._iau:
			return
		self._iau = True
		try:
			while self._cereri and self._cereri[0].gata.is_set() and not self.blocat:
				c = self._cereri.pop(0)
				if c.durata >= CITIRE_BLOCATA_S and not c.lenta:
					self._lent(c, c.durata, None, intors=True)
				self._durataCerere = c.durata     # 0.7.5 CEC4: cat a stat apelul in driver (randul "trimis", ms=)
				try:
					c.raspuns = c.dupa(c.rezultat, c.eroare)
				except Exception as e:
					_jurnal("CEC: %r" % (e,), "cec-rezultat")
				finally:
					self._durataCerere = None
		finally:
			self._iau = False

	def _oprit(self):
		"""True cand CEC e oprit; pe familia libreader il opreste acum daca apelul la care e firul de lucru nu s-a
		intors de CITIRE_BLOCATA_S si firul e chiar in driver (0.7.5 CEZ: wchan, firInDriver; in futex asteapta numai
		GIL-ul sau coada, la un zap greu: un rand in jurnal, CEC merge mai departe). CEC oprit se reia aici cand apelul
		ramas in driver s-a intors (_incearcaReluarea). Starea firului se citeste din /proc, nu de pe nodul CEC: firul
		principal tot nu atinge nodul."""
		if self.blocat:
			return not self._incearcaReluarea()
		for c in self._cereri:
			if c.gata.is_set():
				continue
			if c.pornit is not None:
				acum = self.ceasLucru()
				durata = acum - c.pornit
				if durata >= CITIRE_BLOCATA_S and (c.verificatLa is None or not 0 <= acum - c.verificatLa < VERIFICA_FIR_S):
					c.verificatLa = acum
					stare = None
					try:
						stare = self.stareFir(getattr(self._lucru, "tid", None))
					except Exception:
						pass
					if firInDriver(stare):
						self._blocheaza(c, durata, stare)
						return True
					if not c.lenta:
						self._lent(c, durata, stare)
			break
		return False

	def _lent(self, c, durata, stare, intors=False):
		"""0.7.5 CEZ: un apel care a trecut de CITIRE_BLOCATA_S fara sa fie in driver (sau intors intre timp): un rand in
		jurnalul interfetei si unul in jurnalul CEC (o data pe cerere); CEC nu se opreste."""
		c.lenta = True
		wchan = stare[1] if stare else ""
		campuri = {"ce": c.ce, "s": round(durata, 1)}
		if wchan:
			campuri["wchan"] = wchan
		if intors:
			campuri["intors"] = True
		self._noteaza("lent", **campuri)
		if intors:
			_jurnal("CEC: %s %s a durat %.1f s, dar s-a intors (firul de lucru a asteptat dupa firul principal); CEC "
				"merge mai departe" % (c.ce, CEC, durata), "cec-lent")
		else:
			_jurnal("CEC: %s %s dureaza de %.1f s, dar firul de lucru nu e in driver (%s); CEC merge mai departe" % (
				c.ce, CEC, durata, wchan or "ruleaza"), "cec-lent")

	def _blocheaza(self, c, durata, stare=None):
		"""Un apel in driver facut de firul de lucru CEC nu s-a intors in CITIRE_BLOCATA_S: CEC oprit pana se intoarce,
		fara alte apeluri, care ar astepta acelasi driver (cele din coada sunt sarite: dupa lor primeste CecNefacut);
		firul ramas in driver e de fundal si nu-l asteapta nimeni. Ceasul citirii ramane pornit: pasii lui vad intoarcerea
		apelului si reiau CEC (0.7.5 CEZ; inainte CEC ramanea oprit pana la repornirea interfetei)."""
		if self._lucru is not None:
			self._lucru.opreste()    # intai: un apel care se intoarce chiar acum nu mai ia urmatoarea cerere
		self.blocat = True
		self.raspunde = False
		self._blocataLa = c
		for alta in self._cereri:
			if alta is not c and alta.pornit is None:
				alta.sarita = True
		if self.timerAnunt is not None:
			try:
				self.timerAnunt.stop()
			except Exception:
				pass
		wchan = stare[1] if stare else ""
		campuri = {"ce": c.ce, "s": round(durata, 1)}
		if wchan:
			campuri["wchan"] = wchan
		self._noteaza("blocat", **campuri)
		_jurnal("CEC: %s %s nu s-a intors de %.1f s (driverul asteapta%s); CEC oprit pana se intoarce" % (
			c.ce, CEC, durata, (", " + wchan) if wchan else ""), "cec-blocat")

	def _incearcaReluarea(self):
		"""0.7.5 CEZ (lordjedy, TODO 13.11 20:00 si 21:05): CEC oprit se reia singur cand apelul ramas in driver s-a
		intors si firul de lucru a trecut de cererile sarite. Rezultatul apelului merge la dupa-ul lui (ca la orice
		cerere), cererile sarite primesc CecNefacut; nodul inchis intre timp se inchide acum; cu nodul deschis, anuntul
		(adresa si numele) pleaca din nou, iar citirea merge mai departe. True daca CEC merge acum."""
		if not self.blocat:
			return True
		if any(not x.gata.is_set() for x in self._cereri):
			return False
		c = self._blocataLa
		ce = c.ce if c is not None else "apelul"
		durata = c.durata if c is not None and c.pornit is not None else 0.0
		if c is not None:
			c.lenta = True               # randul "reluat" spune deja cat a durat
		self.blocat = False
		self._blocataLa = None
		self.reluari += 1
		if self._lucru is not None:
			self._lucru.reia()
		self._noteaza("reluat", ce=ce, s=round(durata, 1))
		_jurnal("CEC: %s %s s-a intors dupa %.1f s; CEC merge din nou" % (ce, CEC, durata), "cec-reluat")
		self._iaRezultatele()
		if self._deInchis is not None:
			fd, self._deInchis = self._deInchis, None
			self._cere("inchiderea lui", self.inchideFd, (fd,), self._inchis)
		if self.fd is not None:
			self.incercariAnunt = 0
			self._pornesteAnuntul()
			self._pornesteCitirea()
		return not self.blocat

	def _inregistrare(self):
		"""(destinatia, codul, parametrii) de la inceputul tamponului, sau None daca nu e una intreaga. Un inceput de
		neinteles goleste tamponul si coada driverului."""
		b = self.tampon
		if len(b) < 2:
			return None
		dest, lung = b[0], b[1]
		if dest > 0x0F or lung < 1 or lung > CEC_LUNGIME_MAX:
			_jurnal("CEC: mesaj de neinteles (%s), coada golita" % hexa(b[:4]), "cec-stricat")
			self.golite += 1
			self._noteaza("golit", date=hexa(b[:8]))
			self.tampon = bytearray()
			try:
				if self._cuFir():
					self._cere("golirea cozii din", self._ioctlPe, (self.fd, CEC_GOLESTE, 0), lambda r, e: None)
				else:
					self._ioctl(CEC_GOLESTE)
			except Exception:
				pass
			return None
		if len(b) < 2 + lung:
			return None
		cod = b[2]
		parametri = bytes(b[3:2 + lung])
		del b[:2 + lung]
		return dest, cod, parametri

	def _destinatieRaspuns(self, dest):
		"""Cui merge raspunsul: driverul da destinatia mesajului (noi), nu sursa, deci televizorului; daca primul octet
		nu e adresa noastra, e chiar cel care a intrebat."""
		noi = self.logica if self.logica is not None else CEC_LOGICA_IMPLICITA
		return CEC_TV if dest == noi else dest

	def _primit(self, dest, cod, parametri):
		self.primite += 1
		mesaj = NUME_MESAJ.get(cod, "%02x" % cod)
		self._noteaza("primit", dest=dest, mesaj=mesaj, date=hexa(bytearray([cod]) + bytearray(parametri)))
		self.ultimaPrimire = {"mesaj": mesaj, "cand": self.ceas()}
		_jurnal("CEC primit: %s (%s)" % (mesaj, hexa(bytearray([dest, cod]) + bytearray(parametri))), "cec-primit")
		if cod in (CEC_SET_STREAM_PATH, CEC_ROUTING_CHANGE, CEC_ROUTING_INFORMATION) and len(parametri) >= 2:
			# <Routing Change>: [adresa veche, adresa noua]; cea veche spune daca televizorul pleaca de la noi
			vechi = bytes(parametri[:2]) if cod == CEC_ROUTING_CHANGE and len(parametri) >= 4 else None
			self._caleNoua(bytes(parametri[-2:]), vechi, mesaj)
			return
		if cod == CEC_ACTIVE_SOURCE and len(parametri) >= 2:
			noi = self.adresaFizica()
			if noi is None:
				# adresa noastra nu se stie inca (familia libreader: primele secunde dupa deschidere): fara concluzie
				self._amanaSursa(("sursa", bytes(parametri[:2]), None))
			elif bytes(parametri[:2]) != noi and not self._raspunsVechi(bytes(parametri[:2])):
				self._altaSursaActiva(bytes(parametri[:2]))
			return
		if cod == CEC_REQUEST_ACTIVE_SOURCE:
			# raspunde numai cine e pe ecran: noi, numai daca asa spun mesajele (0.7.5 CEC2: si cu tastele televizorului
			# oprite, ca OE-Alliance; altfel televizorul nu afla niciodata ca receptorul e sursa activa)
			try:
				if not self.inStandby() and self.activ:
					self.anuntaSursaActiva()
			except Exception as e:
				_jurnal("sursa activa: %r" % (e,), "cec-sursa")
			return
		if cod == CEC_DEVICE_VENDOR_ID and len(parametri) >= 3:
			self._codPrimit(bytes(bytearray(parametri)[:3]), dest)
			return
		if cod == CEC_VENDOR_COMMAND_WITH_ID and len(parametri) >= 3 and self.inFir and dest == CEC_TV:
			# familia libreader: primul octet e cel care trimite, deci codul din comanda e sigur al televizorului (Samsung
			# isi trimite comenzile Anynet+ asa, cu 00 00 f0)
			self._codPrimit(bytes(bytearray(parametri)[:3]), dest)
			return
		if cod == CEC_REPORT_POWER_STATUS and parametri:
			if self.inFir and dest != CEC_TV:
				return
			# raspunsul televizorului la <Give Device Power Status> (catre noi; pe libreader primul octet e televizorul)
			self.stareTv = bytearray(parametri)[0]
			self.putereTvStinsa = self.stareTv in (CEC_IN_STANDBY, 0x03) if self.stareTv in (0, 1, 2, 3) else None
			self.putereTvLa = self.ceasLucru()
			if self.stareTv == CEC_PORNIT:
				self._tvPornit()
			else:
				# standby (01) sau in trecere (02, 03): Rsen YES nu mai inseamna ca aprinderea a reusit
				try:
					self.tvNepornitLa = self.ceasLucru()
				except Exception:
					pass
			return
		if cod == CEC_STANDBY:
			if self.inFir and dest != CEC_TV:
				return
			# televizorul se stinge: catre toti (V20: primul octet 0x0F) sau, pe familia libreader, cu primul octet al
			# celui care trimite (0); acelasi lucru si catre noi
			self._tvStins()
			return
		if dest == CEC_TOTI:
			return       # catre toti: fara raspuns
		if self.logica is None:
			self._adreseDinDriver()     # o intrebare venita inaintea anuntului: adresa noastra din driver
		catre = self._destinatieRaspuns(dest)
		if cod == CEC_GIVE_OSD_NAME:
			self.numeCerut = self.ceas()
			self.trimiteNumele(catre)
		elif cod == CEC_GIVE_PHYSICAL_ADDRESS:
			a = self.adresaFizica()
			if a is not None:
				self.trimite(CEC_TOTI, CEC_REPORT_PHYSICAL_ADDRESS, a + bytes(bytearray([self.tipAparat()])))
		elif cod == CEC_GIVE_DEVICE_POWER_STATUS:
			self.trimite(catre, CEC_REPORT_POWER_STATUS,
				bytes(bytearray([CEC_IN_STANDBY if self.inStandby() else CEC_PORNIT])))
		elif cod == CEC_GET_CEC_VERSION:
			self.trimite(catre, CEC_CEC_VERSION, bytes(bytearray([CEC_VERSIUNE_14])))
		elif cod == CEC_GIVE_DEVICE_VENDOR_ID:
			if self.felTv() is not None:
				self.trimite(CEC_TOTI, CEC_DEVICE_VENDOR_ID, self.codTv)
			elif self.codTv is not None and self.codTv not in COMPATIBILITATE_TV:
				# televizor stiut fara legatura proprie la noi (Samsung 00 00 f0 si altele): ca OE-Alliance, un cod
				# <Device Vendor ID> 00 00 00, nu <Feature Abort>
				self.trimite(CEC_TOTI, CEC_DEVICE_VENDOR_ID, COD_FARA_PRODUCATOR)
			else:
				self.codRefuzat = True
				self.trimite(catre, CEC_FEATURE_ABORT, bytes(bytearray([cod, CEC_MOTIV_COD_NECUNOSCUT])))
				if self.codTv is None and self.telecomanda():
					self.intreabaCodTv()
		elif cod == CEC_GIVE_DECK_STATUS and parametri:
			if bytearray(parametri)[0] in CEC_STARE_CERUTA:
				self.trimite(catre, CEC_DECK_STATUS, bytes(bytearray([CEC_CASETA_ALTA])))
		elif cod == CEC_VENDOR_COMMAND and parametri:
			if self.felTv() == "lg":
				self._legatura(catre, bytearray(parametri))
		elif cod == CEC_USER_CONTROL_PRESSED and parametri:
			self._tvPornit()
			if self.telecomanda():
				self.activ = True
				self.apasa(bytearray(parametri)[0])
		elif cod == CEC_USER_CONTROL_RELEASED:
			self.tvRidica = True
			if self.telecomanda():
				self.ridica()
		elif cod == CEC_MENU_REQUEST and parametri:
			if self.telecomanda():
				fel = bytearray(parametri)[0]
				if fel == CEC_MENU_ACTIV:
					self.meniuActiv = True
				elif fel == CEC_MENU_INACTIV:
					self.meniuActiv = False
				stare = CEC_MENU_ACTIV if self.meniuActiv and not self.inStandby() else CEC_MENU_INACTIV
				self.trimite(catre, CEC_MENU_STATUS, bytes(bytearray([stare])))

	# ---- telecomanda televizorului

	def intervalCitire(self):
		"""Citirea la 100 ms cat tastele televizorului sunt pornite (raspund repede), altfel la 400 ms. PRF0212B: cu
		notificatorul dovedit (mesajele vin la cerere), ceasul e numai plasa de siguranta, la CITIRE_LENTA_MS."""
		if self.modCitire == "eveniment" and self.notificator is not None:
			return CITIRE_LENTA_MS
		try:
			return CITIRE_RAPIDA_MS if self.telecomanda() else CITIRE_MS
		except Exception:
			return CITIRE_MS

	def potrivesteCitirea(self):
		"""Ceasul citirii dupa setarea tastelor; oprirea setarii ridica o tasta tinuta."""
		if self.fd is not None and self.timerCitire is not None:
			try:
				self.timerCitire.start(self.intervalCitire(), False)
			except Exception as e:
				_jurnal("citirea CEC: %r" % (e,), "cec-citire-timer")
		try:
			if not self.telecomanda():
				self.opresteTastele()
		except Exception as e:
			_jurnal("telecomanda televizorului: %r" % (e,), "cec-tasta")

	def opresteTastele(self):
		"""Nicio tasta ramasa apasata: la oprirea setarii, la intrarea in standby, la inchiderea nodului."""
		self._opresteTimer(self.timerOk)
		self.okAsteapta = False
		self.okLung = False
		self._elibereaza()

	def _opresteTimer(self, t):
		if t is not None:
			try:
				t.stop()
			except Exception:
				pass

	def _pornesteTimer(self, nume, functie, ms):
		t = getattr(self, nume)
		if t is None:
			t = self.faceTimer(functie)
			setattr(self, nume, t)
		t.start(ms, True)

	def anuntaSursaActiva(self):
		"""<Active Source> catre toti: receptorul e pe ecranul televizorului, deci tastele televizorului vin la el. Cu
		tastele televizorului pornite, dupa el <Menu Status> "activat" (televizorul afla ca receptorul vrea tastele) si,
		la trecerea pe noi, intrebarea starii televizorului."""
		a = self.adresaFizica()
		if a is None:
			return False
		era = self.activ
		self.activ = True
		ok = self.trimite(CEC_TOTI, CEC_ACTIVE_SOURCE, a)
		self._meniuActivat(intreabaStarea=not era)
		return ok

	def _meniuActivat(self, intreabaStarea=False):
		try:
			if not self.telecomanda():
				return
		except Exception:
			return
		self.meniuActiv = True
		self.trimite(CEC_TV, CEC_MENU_STATUS, bytes(bytearray([CEC_MENU_ACTIV])))
		if intreabaStarea:
			self.trimite(CEC_TV, CEC_GIVE_DEVICE_POWER_STATUS)

	# ---- compatibilitate cu televizorul

	def felTv(self):
		"""Felul televizorului din COMPATIBILITATE_TV, sau None (cod necunoscut, fara nevoi aparte, tastele oprite, sau
		legatura lui neleasa de om: la LG setarea „Legătura LG SIMPLINK”, vezi legaturaPornita)."""
		if self.codTv is None:
			return None
		try:
			if not self.telecomanda():
				return None
		except Exception:
			return None
		fel = COMPATIBILITATE_TV.get(self.codTv)
		if fel is not None and not legaturaPornita(fel):
			return None
		return fel

	def intreabaCodTv(self):
		"""<Give Device Vendor ID> catre televizor, cel mult o data la COD_TV_REINTREBARE_S."""
		acum = self.ceas()
		if self.codTvIntrebat is not None and acum - self.codTvIntrebat < COD_TV_REINTREBARE_S:
			return False
		self.codTvIntrebat = acum
		return self.trimite(CEC_TV, CEC_GIVE_DEVICE_VENDOR_ID)

	def _codPrimit(self, cod, dest=None):
		"""<Device Vendor ID> (catre toti): al televizorului daca e sigur al lui (familia libreader: primul octet 0 = cine
		l-a trimis), daca e un cod din COMPATIBILITATE_TV (televizorul isi trimite codul singur, de obicei primul, la
		aprindere) sau daca vine curand dupa intrebarea noastra catre el (V20: driverul nu spune cine l-a trimis)."""
		if self.codTv is not None:
			return
		sigur = (bool(self.inFir) and dest == CEC_TV) or cod in COMPATIBILITATE_TV
		if not sigur and (self.codTvIntrebat is None or self.ceas() - self.codTvIntrebat > COD_TV_ASTEPTARE_S):
			return
		self.codTv = cod
		_jurnal("codul televizorului: %s" % hexa(bytearray(cod)), "cec-cod-tv")
		if self.codRefuzat and cod not in COMPATIBILITATE_TV:
			# televizorul ne-a intrebat codul inainte sa-l stim pe al lui si a primit <Feature Abort>; acum, ca OE-Alliance,
			# <Device Vendor ID> 00 00 00 catre toti (un aparat il poate trimite oricand)
			self.codRefuzat = False
			self.trimite(CEC_TOTI, CEC_DEVICE_VENDOR_ID, COD_FARA_PRODUCATOR)

	def _tvPornit(self):
		"""Un semn ca televizorul e pornit (starea lui, o tasta, alegerea intrarii noastre): aprinderea se poate opri."""
		self.putereTvStinsa = False
		self.putereTvLa = self.ceasLucru()
		try:
			self.tvPornitLa = self.ceasLucru()
		except Exception:
			pass

	def _altaSursa(self):
		"""Un mesaj spune ca televizorul arata altceva sau s-a stins: o aprindere pornita inainte se opreste (omul a ales
		altceva); un „stiut ca nu” mai vechi decat aprinderea nu o opreste."""
		try:
			self.altaSursaLa = self.ceasLucru()
		except Exception:
			pass

	def _legatura(self, catre, p):
		"""Comenzile proprii ale televizorului pentru legatura cu aparatul (raspunsurile probate pe televizor)."""
		c = p[0]
		if c == LEGATURA_INCEPUT and len(p) == 1:
			self.trimite(catre, CEC_VENDOR_COMMAND, bytes(bytearray([LEGATURA_CONFIRMARE, LEGATURA_TIP])))
		elif c == LEGATURA_CERERE and len(p) == 2:
			# tipul nostru (Playback): cu el televizorul trimite tastele
			self.trimite(catre, CEC_VENDOR_COMMAND, bytes(bytearray([LEGATURA_MOD, CEC_TIP_PLAYBACK])))
			if self.activ:
				self._meniuActivat()
				self.trimite(catre, CEC_REPORT_POWER_STATUS, bytes(bytearray([CEC_PORNIT])))
		elif c in (LEGATURA_RECONECTARE, LEGATURA_STARE) and len(p) == 1:
			self.trimite(catre, CEC_REPORT_POWER_STATUS, bytes(bytearray([CEC_SPRE_PORNIT])))
			self.trimite(catre, CEC_REPORT_POWER_STATUS, bytes(bytearray([CEC_PORNIT])))
		# LEGATURA_PORNIRE si celelalte: fara raspuns (tastele vin si asa)

	def _caleNoua(self, adresa, vechi=None, mesaj=None):
		"""<Set Stream Path> / <Routing Change> / <Routing Information>: televizorul arata intrarea `adresa` (`vechi`: de
		unde a plecat, numai la <Routing Change>). Cat adresa noastra nu se stie, mesajul se amana (_amanaSursa): inainte
		orice adresa, chiar a noastra, parea "alta", iar standby-ul trimitea apoi numai <Inactive Source> (CEC2)."""
		noi = self.adresaFizica()
		if noi is None:
			self._amanaSursa(("cale", adresa, vechi))
			return
		if adresa == noi:
			self._opresteAltaSursa("televizorul a trecut din nou pe receptor")
			self._tvPornit()
			if self.telecomanda() and self.inStandby():
				# televizorul a ales intrarea receptorului (aprins pe ea sau din lista SIMPLINK / Anynet+): trezirea; la
				# iesirea din standby pleaca <Active Source> (laIesire). 0.8.0 CRW0: numai cu "Porneste receptorul cand
				# televizorul ii alege intrarea" pe Da (din fabrica); pe Nu ramane in standby, cu randul "ignorat".
				self.activ = True
				motiv = "CEC %s catre %s (televizorul a ales intrarea receptorului)" % (mesaj or "alegerea intrarii",
					textAdresa(adresa))
				if trezireLaAlegere():
					self._trezeste(motiv)
				else:
					self._noteaza("trezire_ignorata", motiv=motiv)
					_jurnal("CEC: %s; ignorat, receptorul ramane in standby (Porneste receptorul cand televizorul ii "
						"alege intrarea = Nu)" % motiv, "cec-trezire-ignorata")
			elif self.telecomanda() and not self.inStandby():
				self.anuntaSursaActiva()
			else:
				self.activ = True
		else:
			era = self.activ
			self.activ = False
			self._altaSursa()
			self.activLaStandby = False
			self.opresteTastele()
			deLaNoi = vechi is not None and vechi == noi
			self._planificaAltaSursa(era, "televizorul a trecut pe %s" % textAdresa(adresa), deLaNoi)

	def _altaSursaActiva(self, adresa):
		"""<Active Source> al altui aparat (sau al televizorului insusi), cu adresa noastra stiuta si diferita."""
		era = self.activ
		self.activ = False      # alt aparat (sau televizorul insusi) e pe ecran
		self._altaSursa()
		self.activLaStandby = False
		self.opresteTastele()
		self._planificaAltaSursa(era, "alt aparat e pe ecran (Active Source %s)" % textAdresa(adresa))

	def _raspunsVechi(self, adresa, cand=None):
		"""0.7.5 CEC3: True (si randul "raspuns_vechi" in jurnal) pentru un <Active Source> strain venit in RASPUNS_SURSA_S
		dupa <Request Active Source> al nostru cat aprindem televizorul (aprindereActiva). E raspunsul la intrebare, dat
		inainte ca televizorul sa treaca pe receptor; aprinderea ne face oricum sursa. Nu schimba activ si nu opreste
		aprinderea. Inainte (tamiciav7, Samsung, SF8008): la pornirea rece televizorul raspundea <Active Source> 0.0.0.0
		la ~0,1 s dupa inceputul aprinderii, aprinderea se oprea ("televizorul arata alta intrare"), activ ramanea False
		si la standby sau la oprire pleca numai <Inactive Source>: televizorul ramanea aprins. `cand`: ceasul la care a
		venit mesajul (mesajele amanate pana la adresa noastra), altfel acum."""
		try:
			if not self.aprindereActiva or self.sursaIntrebataLa is None:
				return False
			t = self.ceasLucru() if cand is None else cand
			if not 0 <= t - self.sursaIntrebataLa < RASPUNS_SURSA_S:
				return False
		except Exception:
			return False
		self._noteaza("raspuns_vechi", adresa=textAdresa(adresa),
			motiv="raspunsul la Request Active Source cat aprindem televizorul")
		_jurnal("CEC: raspuns_vechi: Active Source %s venit dupa intrebarea noastra, cat aprindem televizorul; nu schimba "
			"sursa activa si nu opreste aprinderea" % textAdresa(adresa), "cec-raspuns-vechi")
		return True

	# ---- televizorul pe alta sursa -> standby (cec_alta_sursa)

	def _raspunsLaIntrebare(self):
		"""True cat un mesaj poate fi raspunsul la <Request Active Source> al nostru (RASPUNS_SURSA_S)."""
		try:
			return self.sursaIntrebataLa is not None and self.ceasLucru() - self.sursaIntrebataLa < RASPUNS_SURSA_S
		except Exception:
			return False

	def _planificaAltaSursa(self, era, motiv, deLaNoi=False):
		"""Televizorul a trecut pe alta sursa: cu „Standby cand televizorul trece pe alta sursa (CEC)” aleasa si numai
		daca receptorul era pe ecran (era True, `deLaNoi`, sau era None fara sa fie raspunsul la intrebarea noastra),
		standby-ul vine dupa ALTA_SURSA_PAUZA_S (_standbyAltaSursa). Intoarce True daca l-a planificat acum."""
		try:
			if self.adresaFizica() is None:
				return False      # adresa noastra nu se stie inca: orice adresa ar parea „alta” (chiar a noastra)
			if not (era is True or deLaNoi or (era is None and not self._raspunsLaIntrebare())):
				return False
			if not standbyLaAltaSursa() or self.inStandby() or _seOpreste():
				return False
			if self.altaSursaPlanificata is not None:
				return False      # se numara deja de la prima trecere (LG: Routing Change, apoi Active Source)
			self.altaSursaPlanificata = {"cand": self.ceasLucru(), "motiv": motiv}
			_jurnal("CEC: %s; receptorul intra in standby peste %d s daca televizorul ramane acolo" % (
				motiv, ALTA_SURSA_PAUZA_S), "cec-alta-sursa")
			self._noteaza("standby_planificat", motiv=motiv, peste=ALTA_SURSA_PAUZA_S)
			self._pornesteTimer("timerAltaSursa", self._standbyAltaSursa, int(ALTA_SURSA_PAUZA_S * 1000))
			return True
		except Exception as e:
			_jurnal("standby la alta sursa: %r" % (e,), "cec-alta-sursa")
			return False

	def _opresteAltaSursa(self, motiv):
		"""Standby-ul planificat nu mai vine (televizorul s-a intors pe receptor, receptorul intra in standby)."""
		p, self.altaSursaPlanificata = self.altaSursaPlanificata, None
		self._opresteTimer(self.timerAltaSursa)
		if p is not None:
			_jurnal("CEC: standby-ul la alta sursa nu mai vine: %s" % motiv, "cec-alta-sursa-oprit")
			self._noteaza("standby_anulat", motiv=motiv)

	def standbyPeste(self):
		"""Secundele pana la standby-ul planificat (pagina web), sau None."""
		p = self.altaSursaPlanificata
		if p is None:
			return None
		try:
			return max(0, int(round(ALTA_SURSA_PAUZA_S - (self.ceasLucru() - p["cand"]))))
		except Exception:
			return None

	def _standbyAltaSursa(self):
		"""Pauza a trecut: standby numai daca televizorul arata tot altceva (activ False; o tasta a televizorului, alegerea
		intrarii noastre sau trezirea au schimbat starea), setarea e tot Da si nu se aprinde chiar acum televizorul."""
		p, self.altaSursaPlanificata = self.altaSursaPlanificata, None
		if p is None:
			return False
		try:
			if not standbyLaAltaSursa() or self.inStandby() or _seOpreste():
				return False
			if self.activ is not False or self.aprindereActiva:
				_jurnal("CEC: standby-ul la alta sursa nu mai vine: televizorul arata iar receptorul", "cec-alta-sursa-oprit")
				return False
			_jurnal("CEC: televizorul arata alta sursa de %d s, receptorul intra in standby" % ALTA_SURSA_PAUZA_S,
				"cec-alta-sursa-standby")
			self._noteaza("standby", motiv="televizorul a trecut pe alta sursa")
			(self.standbyTv or _standbyReceptor)()
			return True
		except Exception as e:
			_jurnal("standby la alta sursa: %r" % (e,), "cec-alta-sursa")
			return False

	def apasa(self, ui):
		"""<User Control Pressed>: tasta receptorului pe calea obisnuita a tastelor; OK scurt = OK, OK tinut = panoul
		"Mai multe taste"; aceeasi tasta din nou = repetarea (tasta tinuta)."""
		cod = TASTE_CEC.get(ui)
		self.ultimaTasta = {"ui": ui, "cod": cod, "cand": self.ceas()}
		if cod is None:
			_jurnal("telecomanda televizorului: codul CEC %02x nu are tasta pe receptor" % ui, "cec-tasta-fara")
			return
		if cod == T_OK:
			if self.okAsteapta:
				self._pornesteTimer("timerEliberare", self._laEliberare, ELIBERARE_MS)
				return
			self._elibereaza()
			self.okAsteapta = True
			self.okLung = False
			self._pornesteTimer("timerOk", self._laOkLung, OK_LUNG_MS)
			self._pornesteTimer("timerEliberare", self._laEliberare, ELIBERARE_MS)
			return
		if self.okAsteapta:
			self._okGata()
		if self.tastaTinuta == cod and cod in T_CIFRE and not self.tvRidica:
			# SMG1512A (forum 683): un televizor care nu trimite niciodata <User Control Released> trimite aceeasi cifra
			# de doua ori la rand (2-2-0, 7-3-3) exact ca o cifra tinuta; ca repetare NumberZap o arunca (cifrele merg
			# numai pe apasare), deci 220 ajungea 20. La el o cifra venita din nou e o apasare noua, ca in imaginile
			# OE-Alliance (acolo orice <User Control Pressed> e apasare) si ca libcec cand aparatul nu ridica tastele.
			# Televizoarele care trimit Released (tvRidica) raman ca inainte: aceeasi tasta fara Released = tinuta.
			_jurnal("telecomanda televizorului: cifra %02x din nou fara <User Control Released>: apasare noua" % ui,
				"cec-cifra-din-nou")
			self._elibereaza()
			self._tasta(cod, STEAG_APASARE)
			self.tastaTinuta = cod
		elif self.tastaTinuta == cod:
			self._tasta(cod, STEAG_REPETARE)
		else:
			self._elibereaza()
			self._tasta(cod, STEAG_APASARE)
			self.tastaTinuta = cod
		self._pornesteTimer("timerEliberare", self._laEliberare, ELIBERARE_MS)

	def ridica(self):
		"""<User Control Released>."""
		if self.okAsteapta:
			self._okGata()
		else:
			self._elibereaza()

	def _elibereaza(self):
		self._opresteTimer(self.timerEliberare)
		if self.tastaTinuta is not None:
			cod, self.tastaTinuta = self.tastaTinuta, None
			self._tasta(cod, STEAG_RIDICARE)

	def _okGata(self):
		"""OK ridicat: scurt = OK pe receptor; dupa panou, nimic."""
		self._opresteTimer(self.timerOk)
		self._opresteTimer(self.timerEliberare)
		self.okAsteapta = False
		if not self.okLung:
			self._tasta(T_OK, STEAG_APASARE)
			self._tasta(T_OK, STEAG_RIDICARE)
		self.okLung = False

	def _laOkLung(self):
		if self.okAsteapta and not self.okLung:
			self.okLung = True
			try:
				self.panou()
			except Exception as e:
				_jurnal("panoul Mai multe taste: %r" % (e,), "cec-panou")

	def _laEliberare(self):
		"""Nicio repetare si nicio ridicare in ELIBERARE_MS: tasta se socoteste ridicata."""
		if self.okAsteapta:
			self._okGata()
		else:
			self._elibereaza()

	# ---- televizorul -> receptorul

	def _tvStins(self):
		"""<Standby> de la televizor: tastele oprite; cu „Stinge si televizorul (CEC)” aleasa, receptorul intra si el in
		standby daca era pe ecran sau nu se stie (nu cand televizorul arata altceva), afara de cazurile din seStingeCuTv."""
		self.putereTvStinsa = True
		self.putereTvLa = self.ceasLucru()
		era = self.activ
		self.activ = False
		self._altaSursa()
		self.activLaStandby = False
		self.opresteTastele()
		try:
			if era is not False and self.seStingeCuTv():
				_jurnal("CEC: televizorul s-a stins, receptorul intra in standby", "cec-tv-stins")
				self._noteaza("standby", motiv="televizorul s-a stins")
				(self.standbyTv or _standbyReceptor)()
		except Exception as e:
			_jurnal("standby dupa televizor: %r" % (e,), "cec-tv-stins")

	def seStingeCuTv(self):
		"""True daca receptorul urmeaza televizorul in standby acum: setarea aleasa, receptorul pornit, nicio oprire sau
		repornire in curs, nicio trezire in ultimele TREZIT_PAUZA_S (televizorul care se stinge chiar atunci) si nicio
		aprindere a televizorului in curs (cel mult APRINDERE_TERMEN_S: televizorul care abia se stinge cand il aprindem)."""
		try:
			if not _cfg().cec_stinge.value:
				return False
		except Exception:
			return False
		if self.inStandby() or _seOpreste():
			return False
		if self.trezitLa is not None and self.ceasLucru() - self.trezitLa < TREZIT_PAUZA_S:
			return False
		if self.aprindereActiva:
			_jurnal("CEC: <Standby> de la televizor cat il aprindem; receptorul ramane pornit", "cec-tv-stins-aprindere")
			return False
		return True

	def _trezeste(self, motiv="televizorul a ales intrarea receptorului"):
		try:
			_jurnal("CEC: televizorul a ales intrarea receptorului, receptorul se trezeste", "cec-trezire")
			self._noteaza("trezire", motiv="televizorul a ales intrarea receptorului")
			motivTrezire(motiv)
			(self.trezesteReceptorul or _trezesteReceptorul)()
		except Exception as e:
			_jurnal("trezirea de la televizor: %r" % (e,), "cec-trezire")

	# ---- standby

	def stingeTv(self, peIntrare, dupa=None):
		"""Intrarea in standby: <Standby> catre televizor, sau numai <Inactive Source> cand se stie ca receptorul nu era
		sursa activa (peIntrare False: sa nu stingem televizorul cuiva care se uita la altceva). None (nu se stie) =
		<Standby>. dupa(trimis) ca la trimite."""
		if peIntrare is False:
			a = self.adresaFizica()
			if a is None:
				return dupa(False) if dupa is not None else False
			return self.trimite(CEC_TV, CEC_INACTIVE_SOURCE, a, dupa=dupa)
		return self.trimite(CEC_TV, CEC_STANDBY, dupa=dupa)

	def stingeToti(self, dupa=None):
		"""0.7.5 CEC4: <Standby> si catre toti (0x0F), chemat numai dupa <Standby>-ul catre televizor, ca OE-Alliance
		(HdmiCec.py: onEnterDeepStandby si messagesWithBroadcastStandby, "to ensure TV standby"). Samsungul lui tamiciav7
		se aprindea la <Image View On>, dar ramanea aprins dupa <Standby> catre adresa 0. Toate aparatele CEC care asculta
		intra in standby (bara de sunet, al doilea receptor), ca la OE-Alliance din fabrica. dupa(trimis) ca la trimite."""
		return self.trimite(CEC_TOTI, CEC_STANDBY, dupa=dupa)

	def pornesteTv(self):
		"""Iesirea din standby: <Image View On> catre televizor, apoi <Active Source> catre toti (intrarea noastra)."""
		ok = self.trimite(CEC_TV, CEC_IMAGE_VIEW_ON)
		a = self.adresaFizica()
		if a is None:
			_jurnal("CEC: adresa fizica nu se stie, fara Active Source", "cec-fara-adresa")
			return ok
		era = self.activ
		self.activ = True
		ok = self.trimite(CEC_TOTI, CEC_ACTIVE_SOURCE, a) and ok
		self._meniuActivat(intreabaStarea=not era)
		return ok


# ---------------------------------------------------------------- tastele televizorului: injectarea, panoul, tabelul

NUME_NATIV = "dreambox advanced remote control (native)"


def _injecteaza(cod, steag):
	"""O tasta pe calea obisnuita a tastelor, ca de pe telecomanda receptorului (eRCMapper.inject, ca telecomanda din
	web): merge in toate ecranele si in aplicatia HbbTV. Fara eRCMapper (binar vechi): eActionMap.keyPressed."""
	try:
		from enigma import eRCMapper
		m = eRCMapper.getInstance()
	except Exception:
		m = None
	if m is not None:
		m.inject(cod, steag)
		return
	from enigma import eActionMap
	eActionMap.getInstance().keyPressed(NUME_NATIV, cod, steag)


def _t(text):
	"""Traducerea enigma2 (functia _ din builtins), sau textul insusi pe PC."""
	try:
		import builtins
		return builtins.__dict__["_"](text) if "_" in builtins.__dict__ else text
	except Exception:
		return text


def N_(text):
	return text


# numele tastelor de pe telecomanda televizorului, dupa codul CEC pe care il trimite (cum sunt scrise de obicei pe
# telecomenzile televizoarelor); cele cu litere mici se traduc
NUME_TASTA_TV = {0x00: "OK", 0x01: N_("sus"), 0x02: N_("jos"), 0x03: N_("stânga"), 0x04: N_("dreapta"), 0x09: "MENU",
	0x0A: "SETTINGS", 0x0B: "LIST", 0x0C: "FAV", 0x0D: "BACK", 0x2B: "ENTER", 0x30: "CH +", 0x31: "CH -", 0x32: "FLASHBK",
	0x33: "AUDIO", 0x35: "INFO", 0x36: "HELP", 0x44: "PLAY", 0x45: "STOP", 0x46: "PAUSE", 0x47: "REC", 0x48: "REW",
	0x49: "FF", 0x4B: ">>|", 0x4C: "|<<", 0x51: "SUBTITLE", 0x53: "GUIDE", 0x60: "PLAY", 0x61: "PLAY/PAUSE", 0x62: "REC",
	0x64: "STOP", 0x71: N_("albastru"), 0x72: N_("roșu"), 0x73: N_("verde"), 0x74: N_("galben"), 0x76: "TEXT"}
for _i in range(10):
	NUME_TASTA_TV[0x20 + _i] = str(_i)

T_PANOU = N_("Mai multe taste")
T_TABELUL = N_("Ce tastă a televizorului face ce")
T_CALE_PANOU = N_("Mai multe taste (ține apăsat OK)")
T_CALE_TELEVIZOR = N_("o face televizorul")
T_OK_TINUT = N_("ține apăsat: Mai multe taste")


def etichetaTastei(cod):
	"""Numele tastei receptorului (eticheta de pe telecomanda Viper, tradusa)."""
	try:
		from Components import HdsTelecomenziDate as D
		b = D.DUPA_COD.get(cod)
		if b is not None:
			return _t(b[1])
	except Exception:
		pass
	return str(cod)


def tabelTaste():
	"""Tabelul tastelor receptorului: [(cod, eticheta, ce se apasa pe telecomanda televizorului)], in ordinea de pe
	telecomanda receptorului. Pentru ecran (TextBox din panou) si pentru pagina web /remote-tv."""
	try:
		from Components import HdsTelecomenziDate as D
		coduri = [b[2] for b in D.BUTOANE_VIPER]
	except Exception:
		coduri = list(dict.fromkeys(list(TASTE_CEC.values()) + list(PANOU_TASTE) + list(TASTE_TELEVIZOR)))
	rez = []
	for cod in coduri:
		tv = []
		for ui in sorted(TASTE_CEC):
			if TASTE_CEC[ui] == cod:
				n = _t(NUME_TASTA_TV.get(ui, "%02x" % ui))
				if n not in tv:
					tv.append(n)
		if cod in TASTE_TELEVIZOR:
			cale = _t(T_CALE_TELEVIZOR)
		elif tv:
			cale = " / ".join(tv)
			if cod == T_OK:
				cale += " (%s)" % _t(T_OK_TINUT)
			if cod in PANOU_TASTE:
				cale += "; " + _t(T_CALE_PANOU)
		else:
			cale = _t(T_CALE_PANOU)
		rez.append((cod, etichetaTastei(cod), cale))
	return rez


def textTabel():
	return "\n".join("%s:  %s" % (e, c) for _cod, e, c in tabelTaste())


_sesiune = None
_panouDeschis = [False]


def deschidePanou(session=None):
	"""Panoul "Mai multe taste" (lista ChoiceBox din skin): tastele receptorului fara pereche pe telecomanda
	televizorului; primul rand arata tabelul. Nimic in standby sau cat panoul e deja deschis."""
	s = session or _sesiune
	if s is None or _inStandby() or _panouDeschis[0]:
		return False
	from Screens.ChoiceBox import ChoiceBox
	lista = [(_t(T_TABELUL), "tabel")] + [(etichetaTastei(cod), cod) for cod in PANOU_TASTE]
	_panouDeschis[0] = True
	try:
		s.openWithCallback(_dinPanou, ChoiceBox, title=_t(T_PANOU), list=lista)
	except Exception:
		_panouDeschis[0] = False
		raise
	return True


_timerPanou = [None, None]


def _dinPanou(ales=None):
	_panouDeschis[0] = False
	if not ales:
		return
	if ales[1] == "tabel":
		if _sesiune is not None:
			from Screens.TextBox import TextBox
			dlg = _sesiune.open(TextBox, textTabel())
			try:
				dlg.setTitle(_t(T_TABELUL))
			except Exception:
				pass
		return
	# tasta pleaca dupa inchiderea panoului, ca sa ajunga la ecranul de sub el
	_timerPanou[1] = ales[1]
	if _timerPanou[0] is None:
		_timerPanou[0] = _faTimer(_tastaDinPanou)
	_timerPanou[0].start(150, True)


def _tastaDinPanou():
	cod = _timerPanou[1]
	if cod:
		_injecteaza(cod, STEAG_APASARE)
		_injecteaza(cod, STEAG_RIDICARE)



# ---------------------------------------------------------------- iesirea HDMI

class StandbyTv(object):
	"""Starea pentru un enigma2 pornit: iesirea oprita de noi, paza, CEC."""

	def __init__(self, ceas=None, timer=None, cec=None):
		self.ceas = ceas or time.time
		self.faceTimer = timer or _faTimer
		# Cec cu ceasul dat (probele) sau cu ale lui: ora pentru jurnal, ceasul monoton pentru apelurile ramase in driver
		self.cec = cec if cec is not None else Cec(ceas=ceas, timer=self.faceTimer)
		self.oprit = False                # „off” scris de noi in standby-ul de acum
		self.dormi = None                 # asteptarea scurta dupa mesajul CEC la standby (time.sleep; probele o inlocuiesc)
		self.timerPaza = None
		self.pazaPornita = False
		self.rescrieri = []               # momentele rescrierilor din paza (ultima ora)
		self.limitaSpusa = False
		self.ultimaRescriere = None
		self.trezitTemporizator = False
		self.ultimaTrezire = None          # 0.8.0 CRW0: {"motiv", "cand"} la ultima iesire din standby
		self.timerCulori = None
		self.timerNume = None
		self.timerSursa = None
		self.legat = False
		self.timerAprindere = None
		self.aprindere = None             # {"motiv", "inceput", "trimiteri", "ok" (trimiteri bune la rand)} cat se aprinde
		self._standbyPornire = False
		self._timerStandbyPornire = None
		self._semnStandbyRamas = None
		inStandbyCec = getattr(self.cec, "inStandby", _inStandby)
		self.cec.inStandby = lambda: self._standbyPornire or inStandbyCec()

	# ---- setarile

	def leaga(self):
		"""Notificatorii setarilor: numele nou pleaca la televizor la NUME_DUPA_MS dupa ultima schimbare (nu la fiecare
		litera; si dupa o anulare, care pune la loc numele salvat), iar "Nu" in standby porneste iesirea pe loc."""
		if self.legat:
			return
		c = _cfg()
		c.cec_stinge.addNotifier(self._laCec, initial_call=False)
		c.cec_porneste.addNotifier(self._laCec, initial_call=False)
		c.hdmi_oprit.addNotifier(self._laHdmi, initial_call=False)
		# literele scrise pe televizor (changed), parasirea randului si /settings din web (changedFinal), anularea si
		# salvarea (callNotifiersOnSaveAndCancel: anularea pune la loc numele salvat, care trebuie sa plece si el)
		c.nume_tv.addNotifier(self._laNume, initial_call=False)
		c.nume_tv.addNotifier(self._laNume, initial_call=False, immediate_feedback=False)
		c.nume_tv.callNotifiersOnSaveAndCancel = True
		c.cec_telecomanda.addNotifier(self._laTelecomanda, initial_call=False)
		c.cec_pornit.addNotifier(self._laCec, initial_call=False)
		# tastele de volum: inaintea tuturor ecranelor (dupa pazitorul tastelor din ActionMap, care le lasa sa treaca);
		# cu setarea pe Nu functia le lasa mai departe, deci volumul receptorului merge ca pana acum
		try:
			from enigma import eActionMap
			try:
				from Components.ActionMap import PRIORITATE_PAZITOR
			except ImportError:
				PRIORITATE_PAZITOR = -0x7FFFFFFF - 1
			eActionMap.getInstance().bindAction("", PRIORITATE_PAZITOR + 1, _laTastaVolum)
		except Exception as e:
			_jurnal("tastele de volum: %r" % (e,), "leaga-volum")
		self.legat = True

	def laTastaVolum(self, cod, steag):
		"""Volumul si MUTE spre televizor sau bara de sunet, cu setarea pornita si CEC deschis; 1 = tasta luata."""
		tinta = tintaVolum()
		# CEC oprit (firul de lucru ramas in driver, blocat): volumul receptorului, ca sa nu se piarda tasta
		if tinta is None or not self.cec.deschis() or getattr(self.cec, "blocat", False):
			return 0
		mesaj = mesajVolum(cod, steag)
		if mesaj is not None:
			self.cec.trimite(tinta, mesaj[0], mesaj[1])
		return 1

	def _laTelecomanda(self, element=None):
		try:
			self.cec.potrivesteCitirea()
		except Exception as e:
			_jurnal("telecomanda televizorului: %r" % (e,), "setare-telecomanda")

	def _laCec(self, element=None):
		self.potrivesteCec()

	def _laNume(self, element=None):
		try:
			if self.timerNume is None:
				self.timerNume = self.faceTimer(self.trimiteNumeleNou)
			self.timerNume.start(NUME_DUPA_MS, True)
		except Exception as e:
			_jurnal("numele pe televizor: %r" % (e,), "setare-nume")

	def trimiteNumeleNou(self):
		"""Numele de acum, numai daca difera de cel trimis ultima oara (sau acela nu a plecat)."""
		try:
			if not self.cec.deschis():
				return False
			u = self.cec.numeTrimis
			if u and u.get("trimis") and u.get("nume") == numeTv():
				return False
			return self.cec.trimiteNumele()
		except Exception as e:
			_jurnal("numele pe televizor: %r" % (e,), "setare-nume")
			return False

	def _laHdmi(self, element=None):
		try:
			if not _cfg().hdmi_oprit.value and self.oprit:
				self._opresteePaza()
				self._pornesteIesirea("setarea a trecut pe Nu")
		except Exception as e:
			_jurnal("setarea HDMI: %r" % (e,), "setare-hdmi")

	def potrivesteCec(self):
		"""Nodul CEC deschis pe orice receptor care il are, oricare ar fi setarile de standby: numele pe televizor vine
		numai prin CEC. Setarile de standby hotarasc numai daca se trimit <Standby> / <Image View On>.
		IRS1312A: cu "HDMI-CEC" pe Nu nodul se inchide (si nu se deschide): enigma2 nu mai trimite si nu raspunde nimic."""
		try:
			if not cecPornit():
				if self.cec.deschis() or getattr(self.cec, "_seDeschide", False) or getattr(self.cec, "_deschidereRestanta", False):
					self.cec.inchide()
					_jurnal("CEC oprit din setari (HDMI-CEC pe Nu)", "cec-oprit-setare")
				return
			self.cec.deschide(pe_fir=True) if isinstance(self.cec, Cec) else self.cec.deschide()
		except Exception as e:
			_jurnal("CEC: %r" % (e,), "cec-potriveste")

	# ---- scrierile

	def _opresteIesirea(self):
		"""vfd dupa afisaj, apoi „off”; True daca „off” a ajuns la driver."""
		if _mesonActiv():
			from Components import HdsIesireMeson
			return HdsIesireMeson.opreste(RADACINA)
		from Components.HdsAfisajCompat import permite
		vfd = os.path.exists(VFD) and permite("alimentare")
		if vfd:
			try:
				from Components.HdsFunctiiImagine import disponibil as functieImagine
			except ImportError:  # probele vechi incarca numai acest modul
				functieImagine = None
			if functieImagine is not None and functieImagine("afisaj"):
				# Afisajul producatorului isi pastreaza propriul mod de standby.
				vfd = False
		if vfd:
			scrie(VFD, vfdDorit(), "vfd")
		if not scrie(IESIRE, "off", "off"):
			if vfd:
				scrie(VFD, "1", "vfd")  # iesirea a ramas pornita: afisajul nu ramane gol
			return False
		try:
			with io.open(SEMN, "w", encoding="ascii") as f:
				f.write(u"off")
		except (IOError, OSError) as e:
			_jurnal("semnul %s: %s" % (SEMN, e), "semn")
		return True

	def _pornesteIesirea(self, motiv):
		if _mesonActiv():
			from Components import HdsIesireMeson
			ok = HdsIesireMeson.porneste(RADACINA)
			if ok:
				self.oprit = False
			return ok
		ok = scrie(IESIRE, "on", "on")
		try:
			if os.path.exists(SEMN):
				os.remove(SEMN)
		except OSError as e:
			_jurnal("semnul %s: %s" % (SEMN, e), "semn")
		self.oprit = False
		_jurnal("iesirea HDMI pornita (%s)" % motiv, "pornita")
		return ok

	# ---- standby

	def laIntrare(self):
		"""Din Screens/Standby.py, dupa ce inStandby e pus (canalul e deja oprit)."""
		self._anuleazaPornire()
		if self._semnStandbyRamas:
			self._stergeIntentiaStandby(self._semnStandbyRamas)
		self._incheieStandbyPornire()
		_uitaMotivul()      # un motiv pus inaintea standby-ului nu e al trezirii urmatoare
		eraActiv = False
		activMesaje = None
		try:
			activMesaje = self.cec.activ        # ce spun mesajele (pentru jurnal: Rsen NO sau un mesaj)
			eraActiv = self.peEcran()           # True, False sau None (nu se stie)
			self.cec._opresteAltaSursa("receptorul a intrat in standby")
			self.cec.sursaAmanata = None        # un mesaj de sursa amanat nu mai trezeste receptorul pus acum in standby
			self.cec.activLaStandby = eraActiv is True
			self.cec._activ = False             # fara rand "activ" in jurnal: nu l-a schimbat un mesaj
			self.cec.opresteTastele()
		except Exception as e:
			_jurnal("tastele la standby: %r" % (e,), "cec-tasta")
		self.trezitTemporizator = False
		self.oprit = False
		self.limitaSpusa = False
		if self.aprindere is not None:
			self._opresteAprinderea("receptorul a intrat in standby")
		c = _cfg()
		trimisCec = False
		mesaj = "nimic (Stinge si televizorul = Nu)"
		if c.cec_stinge.value:
			mesaj = self._noteazaStingerea(eraActiv, activMesaje)
		# 0.7.5 CEC3: in hds-interfata.log (ramane dupa oprire si repornire), nu numai in /tmp/hds-cec.txt
		_jurnal("CEC la standby: mesaj=%s activ=%s pe_ecran=%s" % (mesaj, activMesaje, eraActiv), "cec-standby-mesaj")
		if c.cec_stinge.value and self.cec.deschis():
			try:
				# <Standby> daca, dupa mesaje, receptorul era pe ecran sau nu se stie; numai <Inactive Source> cand se
				# stie ca televizorul arata altceva
				tinta = None if stingeOriceSursa() else eraActiv
				trimisCec = self.cec.stingeTv(tinta) is not False
				if tinta is not False:
					# 0.7.5 CEC4: dupa <Standby> catre televizor si catre toti, ca OE-Alliance (Samsung); niciodata dupa
					# <Inactive Source>
					trimisCec = (self.cec.stingeToti() is not False) or trimisCec
					self.cec.activLaStandby = False     # televizorul stins: la trezire nu mai e pe noi
			except Exception as e:
				_jurnal("CEC la standby: %r" % (e,), "cec-intrare")
		# afisajul de 4 cifre in standby (power4x7standby, SF8008 / Ustym 4K PRO) dupa alegerea „In asteptare”, si cand
		# iesirea HDMI ramane pornita: altfel driverul il tine stins (Components/HdsAfisaj.aplicaAfisajInAsteptare)
		try:
			from Components import HdsAfisaj
			HdsAfisaj.aplicaAfisajInAsteptare(forteaza=True)
		except Exception as e:
			_jurnal("afisajul in asteptare: %r" % (e,), "afisaj-asteptare")
		if not c.hdmi_oprit.value or not _areIesire():
			return
		if trimisCec:
			# 0.7.5 CEC2: iesirea HDMI se opreste numai dupa ce mesajul CEC a plecat (pe familia libreader il scrie firul
			# de lucru CEC, dupa firul principal), ca la oprirea completa; inainte "off" putea ajunge la driver inaintea lui
			try:
				self.cec.asteaptaScrierile(STANDBY_INAINTE_DE_HDMI_S)
				(self.dormi or time.sleep)(OPRIRE_LINIE_S)
			except Exception as e:
				_jurnal("CEC la standby: %r" % (e,), "cec-intrare")
		if self._opresteIesirea():
			self.oprit = True
			_jurnal("iesirea HDMI oprita in standby (vfd %s)" % vfdDorit(), "oprita")
			self._pornestePaza()

	def _noteazaStingerea(self, eraActiv, activMesaje=None, laOprire=False):
		"""Un rand in jurnalul CEC la intrarea in standby cu "Stinge si televizorul" aleasa: ce stie receptorul (pe ecran:
		True / False / None; activ = ce spuneau numai mesajele, deci pe_ecran False cu activ None = Rsen NO; adresele, Rsen,
		starea nodului; raspunde_inainte = rezultatul scrierii de dinainte, al acestui mesaj e randul "trimis" urmator) si ce trimite (<Standby>, <Inactive Source> sau nimic, cu
		motivul). Asistenta deosebeste asa: numai <Inactive Source> (receptorul credea ca televizorul arata altceva),
		<Standby> trimis dar televizorul aprins (televizorul nu l-a luat in seama), nimic trimis (CEC oprit sau negata).
		laOprire (0.7.5 CEC3): randul opririi complete (drum=oprire), unde pleaca mereu <Standby>. Intoarce mesajul."""
		mesaj = "nimic"
		try:
			cec = self.cec
			if not cec.deschis():
				mesaj, motiv = "nimic", "nodul CEC inchis"
			elif cec.blocat:
				mesaj, motiv = "nimic", "CEC oprit (driverul nu raspunde)"
			elif laOprire:
				mesaj, motiv = "standby", "oprirea completa: <Standby> mereu, ca OE-Alliance"
			elif stingeOriceSursa():
				mesaj, motiv = "standby", "optiunea de stingere indiferent de sursa raportata"
			elif eraActiv is False:
				mesaj, motiv = "inactive_source", "televizorul arata alta sursa (dupa mesajele CEC sau Rsen NO)"
			else:
				mesaj, motiv = "standby", "receptorul pe ecran" if eraActiv else "nu se stie ce arata televizorul"
			try:
				rsen = tvPeIntrare()
			except Exception:
				rsen = None
			cec._noteaza("standby_tv", pe_ecran=eraActiv, activ=activMesaje, mesaj=mesaj, motiv=motiv,
				adresa=textAdresa(cec.adresaStiuta()), logica=cec.logica, rsen=rsen, raspunde_inainte=cec.raspunde, cod_tv=hexa(bytearray(cec.codTv)) if cec.codTv else None,
				drum="oprire" if laOprire else "standby")
		except Exception as e:
			_jurnal("jurnalul CEC la standby: %r" % (e,), "cec-intrare")
		return mesaj

	def peEcran(self):
		"""Cec.activ (True, False, None = nu se stie); None devine False cand driverul HDMI spune sigur ca televizorul nu
		tine legatura (Rsen NO: stins, sau intrarea noastra neluata pe televizoarele care o lasa fara terminatie)."""
		a = self.cec.activ
		if a is None:
			try:
				if tvStins():
					return False
			except Exception:
				pass
		return a

	def laOprire(self, dormi=None, desenatLa=None, final=False):
		"""Din Screens/Standby.py, la oprirea completa (TryQuitMainloop 1), chiar inainte de quitMainloop; la repornire
		(2, 3 si celelalte) Standby.py nu o cheama. Din standby nimic (televizorul si iesirea au fost tratate la intrare).
		0.7.7 (OSD): desenatLa = ora (time.monotonic) la care Standby.py a desenat „Receptorul se oprește...”; „off” pe HDMI
		se scrie abia dupa TEXT_OPRIRE_S de la desen (se asteapta numai cat a ramas dupa CEC), ca textul sa se vada.
		0.7.5 CEC3, ca OE-Alliance (handle_deepstandby_events si tv_standby_notinputactive = Da din fabrica): cu "Stinge
		si televizorul (CEC)" aleasa pleaca MEREU <Standby>, oricare ar fi sursa activa dupa mesaje (inainte numai
		<Inactive Source> cand receptorul credea ca televizorul arata altceva: Samsungul lui tamiciav7 ramanea aprins),
		0.7.5 CEC4: apoi <Standby> si catre toti (OE-Alliance: onEnterDeepStandby), apoi asteptarea scurta ca mesajele sa
		plece. Apoi, cu "Opreste HDMI in standby" aleasa, "off" pe
		/proc/stb/hdmi/output pe placile care il au: televizorul nu mai arata ultimul cadru, inghetat, cat se opreste
		sistemul. In hds-interfata.log (ramane dupa oprire) randul cu mesajul plecat, activ si pe_ecran. Intoarce True
		daca a trimis un mesaj CEC."""
		if _inStandby():
			_jurnal("CEC la oprirea completa: mesaj=nimic (receptorul era in standby)", "cec-oprire-mesaj")
			return False
		c = _cfg()
		trimis = False
		if (not final and desenatLa is not None and _areIesire()
				and getattr(getattr(c, 'text_oprire_pana_iesire', None), 'value', False)):
			self._oprire_amanata = desenatLa
			return False
		activ = pe_ecran = None
		rezultat = {}          # rezultatul fiecarei scrieri in driver (si din firul de lucru CEC): "tv", "toti"

		def nota(cheie):
			def scris(ok):
				rezultat[cheie] = ok
				return ok
			return scris
		mesaj = "nimic (Stinge si televizorul = Nu)"
		try:
			activ = self.cec.activ
			pe_ecran = self.peEcran()
		except Exception:
			pass
		if c.cec_stinge.value:
			mesaj = self._noteazaStingerea(pe_ecran, activ, laOprire=True)
			if self.cec.deschis():
				try:
					self.cec.opresteTastele()
					# None = <Standby>, fara poarta sursei active; 0.7.5 CEC4: apoi si catre toti, ca OE-Alliance
					spreTv = self.cec.stingeTv(None, dupa=nota("tv"))
					spreToti = self.cec.stingeToti(dupa=nota("toti"))
					trimis = spreTv is not False or spreToti is not False
					self.cec.asteaptaScrierile(OPRIRE_ASTEAPTA_S)
					(dormi or time.sleep)(OPRIRE_LINIE_S)
				except Exception as e:
					_jurnal("CEC la oprirea completa: %r" % (e,), "cec-oprire")
		hdmi = "neatins"
		textul = "-"
		try:
			if c.hdmi_oprit.value and _areIesire():
				if desenatLa is not None:
					ramas = TEXT_OPRIRE_S - (time.monotonic() - desenatLa)
					if ramas > 0:
						(dormi or time.sleep)(min(ramas, TEXT_OPRIRE_S))
					textul = "%.2fs" % (time.monotonic() - desenatLa)
				hdmi = "off" if self._opresteIesirea() else "off nescris"
		except Exception as e:
			_jurnal("iesirea HDMI la oprirea completa: %r" % (e,), "cec-oprire")
		# scris = <Standby> catre televizor, difuzat = <Standby> catre toti (CEC4); None = scrierea nu s-a terminat la timp;
		# textul = cat a stat „Receptorul se oprește...” pe ecran inainte de „off” (0.7.7, OSD; "-" fara text sau fara off)
		_jurnal("CEC la oprirea completa: mesaj=%s %s scris=%s difuzat=%s activ=%s pe_ecran=%s hdmi=%s textul=%s" % (
			mesaj, "trimis" if trimis else "netrimis", rezultat.get("tv"), rezultat.get("toti"), activ, pe_ecran, hdmi,
			textul), "cec-oprire-mesaj")
		return trimis

	# ---- aprinderea televizorului (trezire si pornirea receptorului)

	def aprindeTv(self, motiv, intarziere=0):
		"""<Image View On> + <Active Source> acum (sau dupa `intarziere` ms) si din nou la APRINDERE_REPETA_MS, pana cand
		televizorul e pornit si a primit mesajul (vezi _pasAprindere). Intoarce True daca aprinderea a pornit."""
		if self.aprindere is not None:
			self._opresteAprinderea("inlocuita (%s)" % motiv)
		self.aprindere = {"motiv": motiv, "inceput": self.cec.ceasLucru(), "trimiteri": 0, "ok": 0}
		self.cec.aprindereActiva = True
		if self.timerAprindere is None:
			self.timerAprindere = self.faceTimer(self._pasAprindere)
		if intarziere:
			self.timerAprindere.start(intarziere, True)
		else:
			self._pasAprindere()
		return True

	def _opresteAprinderea(self, motiv):
		a, self.aprindere = self.aprindere, None
		self.cec.aprindereActiva = False
		if self.timerAprindere is not None:
			try:
				self.timerAprindere.stop()
			except Exception:
				pass
		if a is None:
			return
		_jurnal("CEC: aprinderea televizorului (%s) gata: %s; Image View On + Active Source trimise de %d ori" % (
			a["motiv"], motiv, a["trimiteri"]), "cec-aprindere-gata")
		self.cec._noteaza("aprindere", motiv=a["motiv"], rezultat=motiv, trimiteri=a["trimiteri"])

	def _pasAprindere(self):
		a = self.aprindere
		if a is None:
			return
		cec = self.cec
		try:
			if _inStandby() or self._standbyPornire:
				return self._opresteAprinderea("receptorul e in standby")
			if cec.altaSursaLa is not None and cec.altaSursaLa > a["inceput"]:
				# numai un mesaj venit dupa inceput: la pornire televizorul poate fi pe tunerul lui (raspunsul la
				# <Request Active Source>), si tocmai atunci trebuie mutat pe receptor
				return self._opresteAprinderea("televizorul arata alta intrare")
			if cec.tvPornitLa is not None and cec.tvPornitLa > a["inceput"]:
				return self._opresteAprinderea("televizorul a raspuns ca e pornit")
			if a["trimiteri"]:
				# rezultatul scrierilor de la pasul trecut (pe familia libreader trimite le face firul de lucru)
				ok = cec.raspunde is True and cec.adresaStiuta() is not None
				a["ok"] = a["ok"] + 1 if ok else 0
				rsen = tvPeIntrare()
				# televizorul a spus dupa inceput ca e in standby / abia se aprinde: Rsen YES (LG il tine si stins) si
				# trimiterile bune nu dovedesc ca s-a aprins; se repeta pana spune „pornit” sau trece termenul
				nepornit = cec.tvNepornitLa is not None and cec.tvNepornitLa >= a["inceput"]
				if ok and rsen is True and not nepornit:
					return self._opresteAprinderea("HDMI sus, adresa fizica luata, mesajul a plecat")
				if rsen is None and a["ok"] >= 2 and not nepornit:
					# fara /proc/msp/hdmi0 (de pilda Vu+ 4K) HDMI nu se vede: doua trimiteri bune la rand ajung
					return self._opresteAprinderea("mesajul a plecat de doua ori (HDMI nu se poate citi)")
			if cec.ceasLucru() - a["inceput"] >= APRINDERE_TERMEN_S:
				return self._opresteAprinderea("termenul de %d s a trecut fara raspunsul televizorului" % APRINDERE_TERMEN_S)
			if cec.deschis() and not cec.blocat:
				if not a["trimiteri"]:
					_jurnal("CEC: aprind televizorul (%s): Image View On + Active Source, din nou la %d s pana raspunde" % (
						a["motiv"], APRINDERE_REPETA_MS // 1000), "cec-aprindere")
				cec.pornesteTv()
				if a["trimiteri"]:
					cec.trimite(CEC_TV, CEC_GIVE_DEVICE_POWER_STATUS)
				a["trimiteri"] += 1
		except Exception as e:
			_jurnal("aprinderea televizorului: %r" % (e,), "cec-aprindere")
		if self.aprindere is a and self.timerAprindere is not None:
			self.timerAprindere.start(APRINDERE_REPETA_MS, True)

	def aprindeLaPornire(self):
		"""Din porneste (mytest.py): la pornirea reala a receptorului, cu „Porneste televizorul la trezire (CEC)” aleasa,
		televizorul se aprinde ca la trezire. Nu la repornirea interfetei (sistemul pornit de mai mult de
		PORNIRE_UPTIME_S), nu cand l-a pornit ceasul (temporizator), nu daca interfata e in standby."""
		try:
			if not _cfg().cec_porneste.value or _inStandby() or self._standbyPornire:
				return False
		except Exception:
			return False
		u = _uptime()
		if u is None or u > PORNIRE_UPTIME_S:
			return False
		if _trezitDeCeas():
			_jurnal("CEC: receptorul pornit de ceas, televizorul nu se aprinde", "cec-aprindere")
			return False
		return self.aprindeTv("pornirea receptorului", PORNIRE_DUPA_MS)

	def _pornestePaza(self):
		if not os.path.exists(HDMI0):
			return
		try:
			if self.timerPaza is None:
				self.timerPaza = self.faceTimer(self.pazeste)
			self.timerPaza.start(PAZA_MS, True)
			self.pazaPornita = True
		except Exception as e:
			_jurnal("paza: %r" % (e,), "paza-timer")

	def _opresteePaza(self):
		self.pazaPornita = False
		if self.timerPaza is not None:
			try:
				self.timerPaza.stop()
			except Exception:
				pass

	def pazeste(self):
		"""Un pas al pazei: iesirea pornita de platforma (o conectare a televizorului) se opreste din nou."""
		if not self.pazaPornita:
			return
		if not self.oprit or not (_inStandby() or self._standbyPornire):
			self._opresteePaza()
			return
		try:
			text = citeste(HDMI0)
			if text is None:
				self._opresteePaza()
				return
			if iesirePornita(text):
				acum = self.ceas()
				self.rescrieri = [t for t in self.rescrieri if acum - t < 3600]
				if len(self.rescrieri) >= PAZA_LIMITA:
					if not self.limitaSpusa:
						_jurnal("paza: %d reporniri ale iesirii intr-o ora, nu mai scriu off pana se rareste" %
							PAZA_LIMITA, "paza-limita")
						self.limitaSpusa = True
				else:
					self.rescrieri.append(acum)
					self.ultimaRescriere = acum
					self.limitaSpusa = False
					if self._opresteIesirea():
						_jurnal("paza: iesirea pornita de platforma (HPD %s), oprita din nou" % contorHpd(text),
							"paza-rescrie")
		except Exception as e:
			_jurnal("paza: %r" % (e,), "paza")
		if self.pazaPornita and self.timerPaza is not None:
			self.timerPaza.start(PAZA_MS, True)

	def laIesire(self):
		"""Din Screens/Standby.py, dupa inStandby = None si inaintea pornirii canalului."""
		self._anuleazaPornire()
		if self._semnStandbyRamas:
			self._stergeIntentiaStandby(self._semnStandbyRamas)
		if self._standbyPornire:
			from Screens.Standby import stergeStandbyDinCoada
			stergeStandbyDinCoada()
		self._incheieStandbyPornire()
		try:
			self.cec.trezitLa = self.cec.ceasLucru()    # un <Standby> de la televizor chiar acum nu-l mai stinge
			if self.cec.activ is False:
				# „stiut ca nu” era starea din standby (televizorul stins de noi sau pe altceva); dupa trezire omul poate
				# aprinde televizorul de mana pe receptor fara niciun mesaj CEC, deci iar nu se stie (altfel oprirea
				# completa de dupa trimitea numai <Inactive Source>, ca la Wlad). True (pus chiar acum de alegerea
				# intrarii de la televizor) ramane.
				self.cec.activ = None
				self.cec.sursaIntrebata = False
		except Exception:
			pass
		self._opresteePaza()
		if self.oprit:
			self._pornesteIesirea("iesirea din standby")
		temporizator = self.trezitTemporizator
		self.trezitTemporizator = False
		self.noteazaTrezirea(temporizator)
		try:
			# Modulul este pornit de mytest; trezirea nu citeste un modul de pe disc.
			oprire = sys.modules.get("Components.HdsOprireAutomata")
			if oprire is not None:
				oprire.laTrezire(temporizator)
		except Exception as e:
			_jurnal("oprirea automata la trezire: %r" % (e,), "oprire-auto-trezire")
		try:
			c = _cfg()
			if c.cec_porneste.value and not temporizator and self.cec.deschis():
				self.aprindeTv("trezire")      # primul pas pe loc (ca inainte), apoi din nou pana raspunde televizorul
			elif not temporizator and self.cec.deschis() and self.cec.telecomanda():
				# dupa cateva secunde, cand imaginea a pornit: <Active Source> din nou numai daca receptorul era sursa
				# la intrarea in standby si niciun mesaj nu a spus altfel (nu aprinde si nu muta televizorul)
				if self.timerSursa is None:
					self.timerSursa = self.faceTimer(self.cec.sursaDacaTvPeNoi)
				self.timerSursa.start(SURSA_DUPA_TREZIRE_MS, True)
			if self.cec.activ is None and not temporizator and not c.cec_porneste.value and \
					not self.cec.activLaStandby and self.cec.deschis():
				# trezit de om, fara „Porneste televizorul” si fara semn ca eram pe ecran: un televizor pe alta intrare
				# spune asta (<Active Source> al altcuiva); de la temporizator nimic, ca pana acum
				self.cec.intreabaSursa()
		except Exception as e:
			_jurnal("CEC la trezire: %r" % (e,), "cec-iesire")
		self._culoriCurand()

	def _culoriCurand(self):
		"""O privire HdmiColors dupa CULORI_DUPA_MS (nu dupa un minut)."""
		try:
			if self.timerCulori is None:
				self.timerCulori = self.faceTimer(_privesteCulorile)
			self.timerCulori.start(CULORI_DUPA_MS, True)
		except Exception as e:
			_jurnal("culorile HDMI: %r" % (e,), "culori")

	def _citestePornire(self):
		if not _areIesire():
			return None
		return (iesirePornita(), os.path.exists(SEMN))

	def _incheieStandbyPornire(self):
		self._standbyPornire = False
		if self._timerStandbyPornire is not None:
			self._timerStandbyPornire.stop()

	def _standbyInCoada(self):
		from Tools import Notifications
		from Screens.Standby import Standby
		return (any(n[1] is Standby for n in Notifications.notifications) or
			any(isinstance(n[1], Standby) for n in Notifications.current_notifications))

	def _verificaStandbyPornire(self):
		if not self._standbyPornire:
			return
		if _inStandby():
			self._incheieStandbyPornire()
		elif self._standbyInCoada():
			self._timerStandbyPornire.start(100, True)
		else:
			# Trezirea din web poate scoate cererea nedeschisa fara sa inchida un ecran Standby.
			motivTrezire("interfata web (anularea standby-ului de la pornire)")
			self.laIesire()

	def _preiaStandbyLaPornire(self):
		"""Acelasi semn scris de actualizare, consumat o data, prin coada obisnuita de standby."""
		if self._standbyPornire:
			return True
		try:
			from Components import HdsImagineOnline as I
			cale = os.path.join(I._rad(), I.STANDBY_DUPA_REPORNIRE.lstrip('/'))
			with io.open(cale, 'r', encoding='ascii') as f:
				text = f.read(16)
				vechime = self.ceas() - os.fstat(f.fileno()).st_mtime
		except (IOError, OSError, ImportError, AttributeError):
			return False
		except UnicodeError:
			text, vechime = '', -1
		if text != '1\n' or not 0 <= vechime <= STANDBY_PORNIRE_VALABIL_S:
			self._stergeIntentiaStandby(cale)
			_jurnal("intentia revenirii in standby este veche sau nevalida", "standby-pornire")
			return False
		self._standbyPornire = True
		try:
			_standbyReceptor()
			if not _inStandby() and not self._standbyInCoada():
				self._incheieStandbyPornire()
				return False
		except Exception:
			self._incheieStandbyPornire()
			raise
		# O cerere deja acceptata ramane standby si daca semnul a disparut intre citire si consum.
		self._stergeIntentiaStandby(cale)
		if self._standbyPornire:
			if _cfg().hdmi_oprit.value and _areIesire():
				self.oprit = self._opresteIesirea()
				if self.oprit:
					self._pornestePaza()
			if self._timerStandbyPornire is None:
				self._timerStandbyPornire = self.faceTimer(self._verificaStandbyPornire)
			self._timerStandbyPornire.start(100, True)
		_jurnal("revenirea in standby preluata la pornire", "standby-pornire")
		return True

	def _stergeIntentiaStandby(self, cale):
		try:
			os.remove(cale)
			self._semnStandbyRamas = None
		except OSError as e:
			if e.errno != errno.ENOENT:
				self._semnStandbyRamas = cale
				_jurnal("semnul revenirii in standby nu s-a sters: %s" % type(e).__name__, "standby-pornire")
			else:
				self._semnStandbyRamas = None

	def _pornirePeFir(self):
		if getattr(self, "_pornireCitire", None) is not None or _inStandby() or self._standbyPornire:
			return None
		job = {"gata": False}
		self._pornireCitire = job
		def gata():
			if self._pornireCitire is not job:
				return
			if not job["gata"]:
				job["ceas"].start(100, True)
				return
			self._pornireCitire = None
			date = job.get("date")
			if date is not None and not _inStandby() and not self._standbyPornire:
				pornita, semn = date
				if pornita is False or semn:
					motiv = "la pornire: %s" % ("iesirea era oprita" if pornita is False else "ramasa oprita de enigma2 de dinainte")
					self._pornesteIesirea(motiv)
		job["ceas"] = self.faceTimer(gata)
		def lucru():
			try:
				job["date"] = self._citestePornire()
			except Exception as e:
				_jurnal("citirea HDMI la pornire: %s" % type(e).__name__)
			finally:
				job["gata"] = True
		try:
			import _thread
			_thread.start_new_thread(lucru, ())
		except Exception:
			self._pornireCitire = None
			return False
		job["ceas"].start(100, True)
		return None

	def _anuleazaPornire(self):
		job = getattr(self, "_pornireCitire", None)
		self._pornireCitire = None
		if job is not None:
			job["ceas"].stop()

	def laPornire(self, pe_fir=False):
		"""La pornire: intentia actualizarii are prioritate fata de recuperarea iesirii HDMI."""
		if self._preiaStandbyLaPornire():
			return False
		if pe_fir:
			return self._pornirePeFir()
		if not _areIesire() or _inStandby():
			return False
		pornita = iesirePornita()
		semn = os.path.exists(SEMN)
		if pornita is False or semn:
			motiv = "la pornire: %s" % ("iesirea era oprita" if pornita is False else "ramasa oprita de enigma2 de dinainte")
			return self._pornesteIesirea(motiv)
		return False

	def noteazaTrezirea(self, temporizator=False):
		"""0.8.0 CRW0: randul cu motivul iesirii din standby (jurnalul interfetei, jurnalul CEC, hds-zap.log,
		hds-hdmi.log). Scrierea in fisiere trece prin HdsJurnal (firul jurnalelor, fara disc pe firul principal)."""
		motiv = _motivCerut()
		if temporizator:
			motiv = "temporizator (schimbarea canalului sau inregistrarea)"
		if not motiv:
			motiv = "necunoscut (nicio tasta, CEC, web sau temporizator stiut)"
		_uitaMotivul()
		try:
			self.ultimaTrezire = {"motiv": motiv, "cand": self.ceas()}
			self.cec._noteaza("trezire_motiv", motiv=motiv)
		except Exception:
			pass
		_jurnal("trezirea din standby: %s" % motiv)
		try:
			from Components import HdsJurnal
			for componenta in ("zap", "hdmi"):
				HdsJurnal.info(componenta, "standby", "trezirea din standby: %s" % motiv)
		except Exception as e:
			_jurnal("motivul trezirii in jurnale: %r" % (e,), "trezire-jurnal")
		return motiv

	def stare(self):
		"""Pentru pagina web (standby_tv_web.py)."""
		c = _cfg()
		acum = self.ceas()
		pornita = iesirePornita()
		return {
			"hdmi_disponibil": _areIesire(),
			"hdmi_setare": bool(c.hdmi_oprit.value),
			"in_standby": _inStandby(),
			"oprita_de_noi": bool(self.oprit),
			"iesire": None if pornita is None else ("pornita" if pornita else "oprita"),
			"paza": bool(self.pazaPornita),
			"paza_disponibila": os.path.exists(HDMI0),
			"rescrieri_ora": len([t for t in self.rescrieri if acum - t < 3600]),
			"ultima_rescriere": self.ultimaRescriere,
			"cec_disponibil": os.path.exists(CEC),
			"cec_stinge": bool(c.cec_stinge.value),
			"cec_stinge_orice_sursa": stingeOriceSursa(),
			"cec_porneste": bool(c.cec_porneste.value),
			"cec_alta_sursa": bool(c.cec_alta_sursa.value),
			"cec_standby_peste": self.cec.standbyPeste(),   # secundele pana la standby-ul la alta sursa, sau None
			"cec_deschis": self.cec.deschis(),
			"cec_raspunde": self.cec.raspunde,
			"cec_blocat": bool(self.cec.blocat),
			"cec_ultimul": dict(self.cec.ultimul) if self.cec.ultimul else None,
			"cec_primite": self.cec.primite,
			"cec_golite": self.cec.golite,
			"cec_citire": self.cec.stareCitire(),   # PRF0212B: la cerere (notificatorul) sau la ceas, si de ce
			"cec_ultima_primire": dict(self.cec.ultimaPrimire) if self.cec.ultimaPrimire else None,
			"nume_tv": numeTv(),
			"nume_implicit": numeImplicit(),
			"nume_trimis": dict(self.cec.numeTrimis) if self.cec.numeTrimis else None,
			"nume_cerut": self.cec.numeCerut,
			"cec_telecomanda": bool(c.cec_telecomanda.value),
			"cec_pornit": bool(getattr(c, "cec_pornit", None) is None or c.cec_pornit.value),
			"cec_trezire_cale": bool(c.cec_trezire_cale.value),
			"ultima_trezire": dict(self.ultimaTrezire) if self.ultimaTrezire else None,
			"cec_activ": self.cec.activ,          # True, False sau None (nu se stie)
			"cec_ultima_tasta": self._ultimaTasta(),
			"adresa_fizica": textAdresa(self.cec.adresaStiuta()),
		}

	def _ultimaTasta(self):
		u = self.cec.ultimaTasta
		if not u:
			return None
		return {"cod": u.get("cod"), "ui": u.get("ui"), "cand": u.get("cand"),
			"eticheta": etichetaTastei(u["cod"]) if u.get("cod") else None}


def _privesteCulorile():
	try:
		from Components import VideoOutput
		culori = VideoOutput.hdmiColors()
		if culori is not None:
			culori.afterStandby()
	except Exception as e:
		_jurnal("culorile HDMI: %r" % (e,), "culori")


# ---------------------------------------------------------------- legaturile din enigma2

_tv = None


def instanta():
	global _tv
	if _tv is None:
		_tv = StandbyTv()
	return _tv


def porneste(session=None):
	"""Din mytest.py (runScreenTest): setarile, siguranta la pornire, nodul CEC (numele pe televizor)."""
	global _sesiune
	initConfig()
	if session is not None:
		_sesiune = session
	tv = instanta()
	try:
		tv.leaga()
	except Exception as e:
		_jurnal("notificatorii: %r" % (e,), "leaga")
	try:
		tv.laPornire(pe_fir=True)
	except Exception as e:
		_jurnal("siguranta la pornire: %r" % (e,), "pornire")
	tv.potrivesteCec()
	try:
		tv.aprindeLaPornire()
	except Exception as e:
		_jurnal("aprinderea la pornire: %r" % (e,), "cec-aprindere")


def laIntrare():
	try:
		instanta().laIntrare()
	except Exception as e:
		_jurnal("intrarea in standby: %r" % (e,), "intrare")


def laIesire():
	try:
		instanta().laIesire()
	except Exception as e:
		_jurnal("iesirea din standby: %r" % (e,), "iesire")


def laOprire(desenatLa=None):
	"""Din Screens/Standby.py (TryQuitMainloop), numai la oprirea completa, chiar inainte de quitMainloop; desenatLa =
	ora desenului textului de oprire (0.7.7, OSD), vezi HdsStandbyTv.laOprire."""
	try:
		return instanta().laOprire(desenatLa=desenatLa)
	except Exception as e:
		_jurnal("oprirea completa: %r" % (e,), "oprire")
		return False


def ascundeCadrulLaRepornire():
	"""Inaintea demontarii OSD, opreste iesirea suportata de driver.

	Numai repornirea intregului receptor trece pe aici. Pornirea urmatoare
	restabileste iesirea prin laPornire, inclusiv fara un semn pastrat in /tmp.
	Nu trimite Standby prin CEC si nu schimba panoul frontal.
	"""
	if not IESIRE or not os.path.exists(IESIRE):
		return False
	ok = scrie(IESIRE, "off", "repornire")
	_jurnal("iesirea HDMI inaintea repornirii: %s" % ("off" if ok else "off nescris"), "hdmi-repornire")
	return ok


def incheieOprirea():
	"""After settings and timer saves: retain the original CEC then HDMI order."""
	try:
		from Screens.Standby import iesireCeruta
		if iesireCeruta == 2:
			return ascundeCadrulLaRepornire()
	except ImportError:
		pass
	if _tv is None:
		return False
	desenat = getattr(_tv, '_oprire_amanata', None)
	if desenat is None:
		return False
	_tv._oprire_amanata = None
	return _tv.laOprire(desenatLa=desenat, final=True)


def trezitDeTemporizator():
	"""Din RecordTimer.py, inaintea trezirii pentru un temporizator de schimbare a canalului: fara CEC la trezire."""
	instanta().trezitTemporizator = True


def stare():
	try:
		return instanta().stare()
	except Exception as e:
		_jurnal("starea: %r" % (e,), "stare")
		return {}


def jurnalCec():
	"""Jurnalul CEC (cele mai vechi intai): [{t, fel, ...}], pentru /api/standby-tv?jurnal=1."""
	try:
		return [dict(x) for x in instanta().cec.jurnalCec]
	except Exception as e:
		_jurnal("jurnalul CEC: %r" % (e,), "jurnal-cec")
		return []

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['initConfig', 'citireDupaPoll', 'Cec.trimite'])
