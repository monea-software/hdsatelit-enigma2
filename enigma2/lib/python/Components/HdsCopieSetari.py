# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCopieSetari.py: copia setarilor receptorului pe un stick sau un disc si punerea ei la loc, de mana sau singura
# la prima pornire dupa scrierea unei imagini noi. O singura logica pentru ecranul „Copia setărilor”
# (Screens/HdsCopieSetari.py), pentru pagina web /settings-backup (Plugins/Extensions/HdsWebControl/copie_setari_web.py) si
# pentru tools/enigma2.sh.in, care ruleaza fisierul ca program („python3 ... HdsCopieSetari.py pornire”) inainte de
# enigma2. La incarcare nu se importa nimic din enigma2 (probele de pe PC si enigma2.sh il folosesc direct).
#
# Copia: dosarul <mediu>/hdsatelit/copii-setari/<AAAALLZZ-hhmmss>-<model>, scris intai ca .<nume>.part (sarit de
# import si de lista copiilor) si redenumit la sfarsit, dupa fsync pe fiecare fisier:
#   setari.tar.gz             tot etc/enigma2 (canalele, buchetele, fisierele hds_*, hdsatelit/ cu cheile de traducere
#                             criptate, locurile din retea si parolele lor criptate (retea-locuri.json, retea-parole.bin,
#                             Components/HdsStocareRetea.py), hdsdab/ si hdst2mi/ = listele DAB+ si DVB-T2, timers.xml,
#                             hds-motor-pozitie.json,
#                             hdswebcontrol-browsere.json, hdswebcontrol-aplicatii.json = parola pentru aplicatii) si
#                             etc/tuxbox/*.xml, cu excluderile lui copie-de-mana.sh
#                             (settings* la orice adancime, semnul garzii, fisierele .nou, SEMNE_PORNIRE = semnele
#                             unei porniri sau probe in curs, numele de module de acces conditionat: _nume_de_modul,
#                             afara de semnele imaginii cu felul in nume: SEMNE_ALEGERE_MODUL),
#                             fara legaturi; plus
#                             etc/enigma2/settings-fara-token: settings fara jetonul interfetei web si fara
#                             config.crash.enabledebug (importul il recunoaste), cu SETARI_FIXE scrise (vezi mai jos);
#                             plus etc/enigma2/hds-pachete-copie.json (PACHETE_COPIE, REI0712A): pachetele puse de om
#                             sau de actualizari, puse din nou din feed de HdsReinstalare.porneste_pachete;
#   retea.tar.gz              etc/network/interfaces, etc/resolv.conf, etc/wpa_supplicant.conf (cu parolele Wi-Fi),
#                             brute, cu drepturile lor (pe FAT drepturile nu se pastreaza, in arhiva da);
#   machine-id                /etc/machine-id (fisierul cheilor de traducere pus sub 0.1.9 e legat de el);
#   authorized_keys           /home/root/.ssh/authorized_keys;
#   chei-gazda-dropbear.tar.gz     cheile gazdei SSH (/etc/dropbear/dropbear_{rsa,ecdsa,ed25519}_host_key, 0600), puse la loc
#                             numai pe acelasi receptor, ca dupa o imagine noua clientii SSH sa nu vada "host key changed";
#   sistem.json             setarile omului din afara /etc/enigma2 (stare_sistem): regulile parolei pentru SSH si FTP,
#                             sursele de pachete adaugate de om (din Extensii si cele puse altfel: surse_alte), interfata
#                             implicita cand sunt doua configurate (/etc/default_gw); numai valori verificate, fara parole;
#                             scris cand e ceva;
#   parola-locala.json        alegerea parolei din casa si bifele; numai cand e pusa, textul si hash-ul root (0600).
#                             Numai pe acelasi receptor; restul lui /etc/shadow nu intra in copie;
#   profil-tester.json        id-ul inscrierii si cheia home/root/hds-beta/cheie (0600), numai pe acelasi receptor;
#                             perechea se verifica fata de settings, cheia se pune inaintea id-ului;
#   acces-conditionat.tar.gz  modulele de acces conditionat instalate, gasite dupa conventia pachetelor (fisiere in
#                             /usr/<fel>s sau un script /etc/init.d/<fel>.<x>, felurile dupa forma: feluri_acces):
#                             pachetul .ipk daca e pe receptor, altfel fisierele lui dupa lista opkg
#                             (info/<pachet>.list = „opkg files”), informatiile opkg ale pachetului, /etc/tuxbox/config
#                             si legaturile de pornire; in fisier nu e scris niciun nume de modul sau de fel; plus
#                             pachetele de care au nevoie modulele si care nu vin cu imaginea, numai ca .ipk
#                             (DEPENDINTELE MODULELOR, CPS0612A);
#   ciplus.tar.gz             certificatele CI+ ale aparatului puse de om in /etc/ciplus (param, root.pem, customer.pem,
#                             device.pem; 0600), fara autentificarile tinute minte (ci_auth_slot_N.bin, le reface modulul);
#                             puse la loc numai pe receptorul copiei si numai cele care lipsesc (nimic scris peste);
#   chei-module.tar.gz        cheile modulelor din dosarele comune (/usr/keys, /var/keys: SoftCam.Key si celelalte fisiere
#                             ale omului, ca cele din /etc/tuxbox/config), puse la loc numai pe receptorul copiei, dupa
#                             pachetele modulelor si inainte de pornirea lor; arhiva separata, ca o imagine mai veche sa
#                             nu refuze din cauza ei acces-conditionat.tar.gz (fisierul necunoscut e sarit acolo);
#   pluginuri.tar.gz          configurarile modificate si datele create in dosarele extensiilor puse de om,
#                             dupa .list si .conffiles; fara module de acces, legaturi, pyc sau __pycache__;
#                             cel mult 8 MiB pe fisier de date, cu limitele totale ale celorlalte arhive;
#                             si .ipk-ul versiunii instalate, daca a ramas pe stick sau in cache;
#   copie.txt                 formatul, data, felul (manuala / automata), modelul, amprenta receptorului (sha256 al
#                             adresei MAC a lui eth0, litere mici, fara sfarsit de rand, calculata aici ca in
#                             copie-de-mana.sh; adresa nu se scrie), versiunea imaginii si md5-ul fiecarui fisier.
# Valorile (jetonul, parolele, cheile, machine-id, setarile modulelor) nu se tiparesc si nu intra in jurnale.
#
# Punerea la loc (pune_la_loc), numai cu enigma2 oprit, aceleasi reguli ca trusa de dupa flash
# (scripturi/trusa-dupa-flash-021.sh, carligul enigma2_pre_start.sh):
#   - copia se verifica intreaga inainte de orice scriere: md5-urile din copie.txt, forma fiecarei arhive (numai
#     fisiere obisnuite si dosare sub caile permise, fara legaturi in afara celor de pornire ale modulelor, fara „..”,
#     limite de marime); orice abatere = nimic scris;
#   - canalele (tot etc/enigma2 din copie) pe orice receptor; setarile, reteaua, fisierele receptorului
#     (FISIERE_PROPRII: browserele asociate, parola pentru aplicatiile de telefon, pozitia si viteza motorului,
#     temporizatoarele, discul ales, treapta probata a procesorului si fisierele criptate cu identitatea receptorului:
#     cheile de traducere, conturile subtitrarilor; Niciunul ales la modulele de acces: SEMNE_ALEGERE_MODUL),
#     machine-id, cheile SSH, sistem.json, modulele de acces si cheile lor NUMAI pe receptorul copiei (aceeasi amprenta
#     si acelasi model); din sistem.json, „Fără parolă în rețeaua locală” oprita se pune numai cand e alegerea omului
#     (regula_ssh_aleasa: copia de la VERSIUNE_FARA_PAROLA_PORNITA incoace), iar repara_regula_ssh (din porneste)
#     porneste o data regula oprita numai cu dovada restaurarii si fara o alegere proprie;
#   - listele si conturile IPTV, radioul si datele necriptate ale pluginurilor urmeaza stickul si pe alt receptor;
#     hds_iptv ramane 0700, fisierele 0600, inclusiv cand copia e pe FAT; datele pluginurilor se pun dupa instalare;
#   - setarile se unesc ca in trusa: pleaca de la copie, pastreaza din setarile de acum PASTREZ si jetonul web, scot
#     SCOT; instantaneul settings.inainte-de-copie si semnul garzii (.hds-setari-din-copie, secundele din /proc/uptime
#     si id-ul pornirii) le foloseste garda de caderi din enigma2.sh;
#   - semnele trecerilor DAB+ o singura data (SEMNE_O_DATA, aceleasi nume ca SEMN_* din Hds/DabT2/imagine.py) se scot
#     dupa dezarhivare, ca trecerile sa ajunga si la buchetele copiei; FISIERE_NEPUSE (semnele placilor 2D si video,
#     oprirea lor automata, proba procesorului, lacatul de proba al motorului) nu se pun niciodata;
#   - reteaua: <nume>.nou langa tinta, cel facut de imagine pastrat o data ca <nume>.din-imagine, wpa_supplicant.conf
#     0600, resolv.conf fara „nameserver 0.0.0.0”; nimic nu reporneste reteaua: adresa din copie vine la pornirea
#     receptorului, pe care interfata o face singura o data (rezultat.json, „repornire”) cand un fisier s-a schimbat;
#   - semnul „gata” in /home/root/hds-restaurare (acelasi ca al trusei, in afara /etc/enigma2: o resetare la valorile
#     din fabrica nu aduce nimic inapoi); rezultatul in rezultat.json (numai nume si numere), pentru mesajul de pe
#     televizor; notele lui si netraduse (note_forma, vezi Nota), fiindca aici limba inca nu e incarcata;
#   - jurnalul (hds-restaurare.log) spune la sfarsit ce s-a pus si ce nu, cu motivul; serviciul si rezervele traducerii
#     din copie (sau ca lipsesc: atunci ramane valoarea din fabrica a imaginii); care SETARI_FIXE erau in copie; daca
#     fisierele criptate cu identitatea receptorului (cheile de traducere, conturile subtitrarilor) se pot citi acum,
#     dupa machine-id pus la loc (numai numele serviciilor care au cheie, niciodata o valoare).
#
# SETARI_FIXE: enigma2 scrie in settings numai valorile diferite de cea din fabrica (ConfigElement.save). Cand o versiune
# noua schimba valoarea din fabrica, o alegere egala cu vechea valoare dispare fara urma: dupa flash (copia, trusa) si la
# o actualizare fara flash. Setarile din lista primesc save_forced si sunt scrise o data cu valoarea de acum
# (fixeaza_setari): la pornirea interfetei (porneste; cele ale traducerii le scrie Components/HdsTraducereSubtitrari.py
# in legaNucleul, dupa verificarea cheilor, fiindca mutaServiciulVechi se uita la randul lipsa) si inainte de
# config.pickle() la copie. Ce nu e in copie si de ce: inventarul din test_copie_setari_audit_023.py.
# pornire() (din enigma2.sh) lucreaza numai daca exista o cerere (din meniu sau web) sau daca lipseste semnul primei
# porniri (prima-pornire); marcajul inceputa.json reia intai o restaurare intrerupta, chiar cu settings prezent.
# La prima pornire cauta o copie numai daca settings lipseste si „gata” nu exista: copia identificata in scriere.json,
# altfel cea mai noua a acestui receptor, altfel cea mai noua de acelasi model (canalele si conturile necriptate).
# Fara niciuna, numai semnul pentru copia altei imagini (Components/HdsImportAltaImagine.py): dupa pornirea sesiunii
# (porneste) se cauta copia unei alte imagini si se intreaba daca se aduce.
#
# Variabilele HDS_RADACINA, HDS_ETH0, HDS_BOXTYPE, HDS_BOOT_ID, HDS_UPTIME, HDS_OPKG si HDS_COPIE_MEDII sunt numai
# pentru probe (HDS_COPIE_MEDII: „<dosar>|<stick sau disc>|<eticheta>;...”, fiindca in emulator si pe PC un dosar
# legat nu apare ca /dev/sd* in /proc/mounts); init nu pune niciuna.

import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import tarfile
import threading
import time

FORMAT = 1
DOSAR_PE_MEDIU = "hdsatelit/copii-setari"
TIPAR_NUME = re.compile(r"^(\d{8})-(\d{6})-([A-Za-z0-9_.-]{0,32})(-\d{1,3})?$")
DESCRIERE = "copie.txt"
ARH_SETARI = "setari.tar.gz"
ARH_RETEA = "retea.tar.gz"
ARH_ACCES = "acces-conditionat.tar.gz"
ARH_PLUGINURI = "pluginuri.tar.gz"
META_PLUGINURI = "hds-pluginuri.json"
# semnul (in dosarul restaurarii) ca datele si .ipk-urile pluginurilor sunt dintr-o copie de pe alta baza a imaginii:
# programele si bibliotecile lor (ELF) nu se mai pun, iar pachetul se ia intai din feed (HdsReinstalare)
SEMN_PLUGINURI_ALTA_BAZA = "pluginuri-alta-baza"
MAX_FISIER_PLUGIN = 8 * 1024 * 1024
FIS_MASINA = "machine-id"
FIS_CHEI = "authorized_keys"
FIS_SISTEM = "sistem.json"
FIS_PAROLA = "parola-locala.json"
# Perechea inscrierii: id-ul din settings si cheia din afara /etc/enigma2.
FIS_PROFIL_TESTER = "profil-tester.json"
CHEIE_PROFIL_TESTER = "home/root/hds-beta/cheie"
ID_PROFIL_TESTER = "config.hds_beta.id"
MAX_PROFIL_TESTER = 1024
# Cheile gazdei SSH (TODO 09.11 05:05): actualizarile din feed le pastreaza (dropbear_%.bbappend, hdsatelit-ssh r5), dar o
# imagine noua (flash, alt loc de pornire) porneste cu /etc/dropbear gol si dropbear face chei noi; oricine intrase prin SSH
# primea "REMOTE HOST IDENTIFICATION HAS CHANGED". DSS nu: e scos din dropbear 2026. Valorile nu intra in jurnale.
ARH_CHEI_GAZDA = "chei-gazda-dropbear.tar.gz"
# Cheile modulelor de acces din dosarele comune, unde le cauta modulele dupa dosarul configurarii lor (ca
# Components/HdsCheiPublice.DOSARE_COMUNE, fara etc/tuxbox/config, care intra in acces-conditionat.tar.gz): SoftCam.Key adus
# cu un OK sau pus de om si celelalte fisiere de acolo. Inainte nu intrau in copie, iar dupa o imagine noua trebuiau aduse
# din nou. Un dosar care e o legatura (sau are una pe drum) se sare la copie: fisierele lui intra o data, prin dosarul
# adevarat. Arhiva e separata de acces-conditionat.tar.gz: _permis_acces al unei imagini mai vechi n-ar sti locul si ar
# refuza toata copia modulelor.
ARH_CHEI_MODULE = "chei-module.tar.gz"
DOSARE_CHEI_MODULE = ("usr/keys", "var/keys")
MAX_FISIER_CHEI = 4 * 1024 * 1024
MAX_FISIERE_CHEI = 500
CHEI_GAZDA = ("etc/dropbear/dropbear_rsa_host_key", "etc/dropbear/dropbear_ecdsa_host_key",
	"etc/dropbear/dropbear_ed25519_host_key")
# copia RSA tinuta de hds-ssh (hdsatelit-ssh r5) pentru postrm-ul vechi al lui dropbear: adusa la zi odata cu cheia
COPIE_RSA_GAZDA = "etc/dropbear/.dropbear_rsa_host_key.pastrata"
MAX_CHEIE_GAZDA = 16 * 1024
# Certificatele CI+ ale aparatului (TODO 25.11 00:34, asistenta: modulul CI+ nerecunoscut dupa o imagine noua): le pune
# omul (FTP sau pagina web Common Interface), imaginea nu le are, iar fara copie se pierdeau la fiecare imagine noua (copia
# facuta inainte de imaginea noua e tot fa_copia). Ca in copiile de setari ale altor imagini, care iau /etc/ciplus cand
# exista. ci_auth_slot_N.bin nu intra: e autentificarea tinuta minte a modulului, refacuta de el la introducere.
ARH_CIPLUS = "ciplus.tar.gz"
DOSAR_CIPLUS = "etc/ciplus"
FISIERE_CIPLUS = tuple(DOSAR_CIPLUS + "/" + n for n in ("param", "root.pem", "customer.pem", "device.pem"))
MAX_FISIER_CIPLUS = 64 * 1024
# o imagine mai veche sare randul md5 al unui fisier pe care nu-l stie (citeste_descriere): copia ramane buna acolo
FISIERE_COPIE = (ARH_SETARI, ARH_RETEA, ARH_ACCES, ARH_PLUGINURI, FIS_MASINA, FIS_CHEI, FIS_SISTEM, FIS_PAROLA,
	ARH_CHEI_GAZDA, ARH_CHEI_MODULE, ARH_CIPLUS, FIS_PROFIL_TESTER)
SETTINGS_COPIE = "etc/enigma2/settings-fara-token"
# lista pachetelor puse de om sau de actualizari (REI0712A, 07.12.2026; acelasi nume ca HdsReinstalare.PACHETE_COPIE):
# membru al lui setari.tar.gz, ca o punere la loc mai veche (imaginea 0.8.0 din 27.11) s-o scrie in /etc/enigma2 ca pe
# orice fisier de acolo; o citeste HdsReinstalare.porneste_pachete. Cea de pe disc nu intra in copie (se scrie din nou).
PACHETE_COPIE = "etc/enigma2/hds-pachete-copie.json"

DOSAR_RESTAURARE = "home/root/hds-restaurare"
SEMN_GATA = "gata"
SEMN_PRIMA = "prima-pornire"
CERERE = "cerere"
REZULTAT = "rezultat.json"
SEMN_INCEPUT = "inceputa.json"

JETON = "config.plugins.hdswebcontrol.token"
# ca in trusa: din setarile de acum raman modul video ales dupa flash si versiunea vazuta in „Ce e nou”; nu trec din
# copie depanarea si comutatorul accelerarii 2D (accelerarea porneste dupa flash, oprirea automata ramane), nici setarea
# IPv6 (urmeaza semnul /etc/hds-ipv6-pornit al receptorului, Components/HdsIpv6.py; dupa flash IPv6 e oprit)
PASTREZ = ("config.av.hds_videomode", "config.hdsatelit.jurnal.ultimaVazuta", "config.usage.hds_import_copii")
SCOT = ("config.crash.enabledebug", "config.usage.hds_accel_2d", "config.usage.hds_ipv6")
CHEI_SCOASE_DIN_COPIE = (JETON, "config.crash.enabledebug")
# semnele trecerilor o singura data ale lui Hds/DabT2/imagine.py (SEMN_PORT, SEMN_PORT_FORMA, SEMN_MARCAJE), sub
# etc/enigma2; un test compara numele cu cele de acolo
SEMNE_O_DATA = ("hdsdab/port-8898", "hdsdab/port-8898-ts", "hdsdab/marcaje-mux", "hdst2mi/marcaje-mux")
# fisierele receptorului (caile sub etc/enigma2): numai pe receptorul copiei. Cele criptate cu identitatea receptorului
# (cheile de traducere, conturile subtitrarilor, parolele locurilor din retea) nu se pot citi pe altul: puse acolo i-ar
# lua locul fisierului lui (la o cerere din meniu) si ar cere cheile din nou; discul ales (UUID), treapta probata a procesorului si viteza masurata a
# motorului sunt ale aparatului. Parola pentru aplicatiile de telefon si aplicatiile vazute (hdswebcontrol-aplicatii.json,
# Plugins/Extensions/HdsWebControl/aplicatii_web.py, 0600) raman dupa o versiune noua pe acelasi receptor (aplicatiile
# din afara casei nu trebuie scrise din nou), dar nu trec pe altul.
FISIERE_PROPRII = ("hdswebcontrol-browsere.json", "hdswebcontrol-aplicatii.json", "hds-motor-pozitie.json",
	"hds-youtube-account.json", "hds-youtube-oauth-client.json", "hds-forum-cont.json", "traducere-aparat",
	"timers.xml", "hdsatelit/traducere-chei.bin", "hdsatelit/subtitrari-conturi.bin", "hds-disc-hdd",
	"hds-procesor.probat", "hds-motor-viteza.json", "hdsatelit/retea-parole.bin")
# semnele imaginii care au in nume felul unui modul de acces conditionat: Niciunul ales de om pentru un fel
# (Components/HdsModuleAcces.py, SEMN_NICIUNUL + fel, tinut minte peste reporniri, ca paza sa nu aleaga singura un modul nou).
# Felul (softcam) are forma numelor de module (_nume_de_modul), dar numele intreg PREFIX + fel e al imaginii, nu al unui
# modul: intra in copie si se pune la loc, numai pe receptorul copiei, ca modulele si alegerea lor (acces-conditionat.tar.gz);
# pe alt receptor ar opri alegerea singura a unui modul nou fara ca omul de acolo sa fi ales Niciunul. Un test compara
# prefixul cu cel din HdsModuleAcces.
SEMNE_ALEGERE_MODUL = (".hds-modul-niciunul.",)
# buchetele omului (userbouquet.<nume>.tv/.radio, subbouquet.*), direct in etc/enigma2: numele vine din ce a scris omul
# (Webcams, Live cam), deci poate avea forma numelor de module, dar fisierul e o lista de canale, nu al unui modul
TIPAR_BUCHET = re.compile(r"^(?:userbouquet|subbouquet)\.[A-Za-z0-9_.+-]{1,200}\.(?:tv|radio)$")
# semnele unei porniri sau probe in curs: placa 2D (hds-accel.*), placa video (hds-gpu.pornire, lib/gdi/hdsgpu.cpp: ramas
# = „pornirea de data trecuta nu s-a terminat”), proba procesorului (hds-procesor.proba cu boot_id: alt boot_id = o
# pornire cazuta cu procesorul accelerat, Components/HdsProcesor.py); nu intra in copie
# semnul de pornire al memoriei Dreambox prin ION (hds-dreambox-ion.pornire, Components/HdsDreamboxIon.py)
SEMNE_PORNIRE = ("hds-accel.pornire", "hds-accel.lucru", "hds-gpu.pornire", "hds-procesor.proba",
	"hds-dreambox-ion.pornire")
# pe niciun receptor (nici din copiile mai vechi): SEMNE_PORNIRE, oprirea automata a placilor (hds-fara-accel,
# hds-fara-gpu), vechiul comutator al accelerarii, lacatul de proba al motorului (hds-fara-motor,
# Components/HdsMotorTuner.py) si evenimentul paznicului (hds-paznic.eveniment, aratat o data la pornirea sesiunii,
# Hds/DabT2/bataie.py): spun ce s-a intamplat pe imaginea veche, nu ce a ales omul. La fel amprentele listelor feedului
# (hds-indexuri-semnate.json, Components/HdsActualizari.tine_minte_indexurile): sunt ale canalului si bazei de atunci;
# puse la loc pe alta baza, paza listelor stergea toate listele HD Satelit dupa fiecare opkg update (Wlad, Amiko V10,
# 11.11.2026). Fara ele, prima paza sau prima cautare le ia din nou din stare.json semnat.
FISIERE_NEPUSE = SEMNE_PORNIRE + ("hds-fara-accel", "hds-cu-accel", "hds-fara-gpu", "hds-fara-motor",
	"hds-paznic.eveniment", "hds-indexuri-semnate.json",
	# PRN0712A (REV-PRN0712A G4): lista fisierelor pornirii (Tools/HdsPreincarcare.py) e a imaginii si a modelului care a scris-o
	"hds-pornire-fisiere.txt")
FISIERE_RETEA = ("etc/network/interfaces", "etc/resolv.conf", "etc/wpa_supplicant.conf")
# setarile omului din afara /etc/enigma2 (sistem.json): regula „Fără parolă în rețeaua locală” (Components/HdsAccesSsh.py),
# sursele de pachete adaugate (Components/HdsPachete.py), interfata implicita (Screens/NetworkSetup.py, fara rand nou)
FIS_REGULA_SSH = "etc/security/hds-ssh-retea-locala.conf"
FIS_REGULA_FTP = "etc/security/hds-ftp-retea-locala.conf"
DOSAR_PAROLA = "etc/hdsatelit-ssh"
FIS_ALEGERE_PAROLA = DOSAR_PAROLA + "/parola-locala.json"
FIS_PLUGINURI_PAROLA = DOSAR_PAROLA + "/parola-locala-pluginuri.json"
MAX_PAROLA_COPIE = 64 * 1024
TIPAR_HASH_PAROLA = re.compile(r"^\$6\$(?:rounds=[0-9]{1,9}\$)?[A-Za-z0-9./]{1,16}\$[A-Za-z0-9./]{86}$")
# „Fără parolă în rețeaua locală” oprita se crede numai din copiile facute de aceasta versiune incoace. Pana la 0.6.18
# oprita era cea din fabrica (nealeasa de om); de la 0.6.19 (pachetul hdsatelit-ssh r3) regula vine pornita, dar
# punerea la loc de pana la 0.7.0 o scria oprita dintr-o copie veche, iar copiile facute apoi (si cele automate, zilnice)
# o duceau mai departe. Oprita intr-o copie mai veche nu se pune la loc: ramane cea a imaginii (pornita).
# Pe receptorul actualizat, repararea unei reguli existente pastreaza alegerea omului sau orice urma nesigura.
# Din copiile de la aceasta versiune incoace se pune.
VERSIUNE_FARA_PAROLA_PORNITA = (0, 7, 1)
# semnul (in DOSAR_RESTAURARE) verificarii facute o singura data dupa actualizare: regula oprita pusa la loc dintr-o
# copie veche de o imagine care inca o punea (repara_regula_ssh)
SEMN_REGULA_SSH = "regula-ssh-verificata"
# Sursele adaugate de om din Extensii > Surse (sistem.json, surse_pachete). La punere lista copiei se UNESTE cu cea de acum
# (pune_surse_pachete): sursele de acum raman toate; din copie se adauga numai cele al caror nume si adresa nu sunt deja in
# etc/opkg si care nu sunt un feed pus singur de imagine (sursa_feed_imagine). Pana in 0.7.7 lista copiei inlocuia fisierul:
# pusa la loc din meniu, o copie mai veche stergea sursele adaugate dupa ea (forum 1267).
FIS_SURSE = "etc/opkg/hds-surse-utilizator.conf"
# Sursele de pachete puse de om altfel decat din Extensii (scriptul de instalare al autorului unui plugin, sau de mana): un
# fisier etc/opkg/<nume>.conf care nu e al niciunui pachet instalat si nu e scris de imagine (FISIERE_SURSE_IMAGINII si
# numele care incep cu hds: hds-surse-utilizator.conf, hds-pluginuri-externe.conf, hdsatelit-*.conf). Dupa o imagine noua se
# pierdeau, iar pluginurile din ele nu se mai puteau pune din nou din feed. In sistem.json (surse_alte) intra numai
# randurile src / src/gz cu nume si adresa verificate (fara parola sau parametri in adresa, fara alte optiuni, fara sursele
# imaginii: GAZDE_IMAGINII); se pun la loc cu acelasi nume de fisier, numai pe receptorul copiei, numai cand imaginea nu are
# fisierul si numai sursele al caror nume si adresa nu sunt deja in etc/opkg (opkg nu primeste doua surse cu acelasi nume).
DOSAR_SURSE = "etc/opkg"
FISIERE_SURSE_IMAGINII = ("opkg.conf", "arch.conf", "all-feed.conf")
# domeniile surselor imaginii (Components/HdsPachete.DOMENIU_HDS, Components/HdsPluginuriExterne.GAZDA; un test le compara)
GAZDE_IMAGINII = ("hdsatelit.com", "moneasoftware.com")
TIPAR_FISIER_SURSE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}\.conf\Z")
TIPAR_NUME_SURSA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}\Z")
TIPAR_ADRESA_SURSA = re.compile(r"^https?://([A-Za-z0-9][A-Za-z0-9.-]{0,252})(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~%/+-]*)?\Z")
MAX_FISIERE_SURSE = 20
ANTET_SURSE_ALTE = "# Pus la loc din copia setarilor: sursele de pachete de dinainte de imaginea noua."
FIS_POARTA = "etc/default_gw"
TIPAR_INTERFATA = re.compile(r"^[A-Za-z0-9._-]{1,15}\n?\Z")
MAX_SURSE = 50

MAX_DESCRIERE = 64 * 1024
MAX_ARHIVA = 64 * 1024 * 1024
MAX_MEMBRI = 5000
MAX_DECOMPRIMAT = 256 * 1024 * 1024
MAX_RETEA = 1024 * 1024
MAX_CHEI = 64 * 1024
MAX_SISTEM = 64 * 1024
REZERVA_SPATIU = 2 * 1024 * 1024
PASTRATE_IMPLICIT = 5
PASTRATE_MAXIM = 10
ASTEPTARE_MEDII_S = 20     # cat asteapta prima pornire stickurile inca nemontate
UPTIME_MEDII_S = 30        # sub atatea secunde de la pornire se mai asteapta un stick care nu a aparut inca
ZI_S = 24 * 3600
TOLERANTA_ZI_S = 1800

# modulele de acces conditionat (conventia OE-A, ca in Components/HdsModuleAcces.py), fara niciun nume scris aici:
# felurile se afla dupa forma pe receptor (feluri_acces: in etc/init.d un nume N cu locul gol N.None sau cu legatura N
# spre un script N.<x>, aceeasi regula ca HdsInterfeteCam.feluri_din_nume, scrisa si aici fiindca modulul ruleaza si
# singur la pornire); pentru fiecare fel: programele in usr/<fel>s/, scripturile etc/init.d/<fel>.<x>, legatura aleasa
# etc/init.d/<fel> si legaturile rc spre ea; setarile in etc/tuxbox/config
DOSAR_CONFIG_ACCES = "etc/tuxbox/config/"
SUFIX_GOL_ACCES = "None"
_FEL = r"[A-Za-z][A-Za-z0-9_-]{0,31}"
_NUME_FEL_ACCES = re.compile(r"^%s$" % _FEL)
TIPAR_FEL_PRINCIPAL = re.compile(r"cam$", re.I)
TIPAR_SCRIPT_ACCES = re.compile(r"^etc/init\.d/(%s)\.([A-Za-z0-9][A-Za-z0-9._+-]{0,63})$" % _FEL)
TIPAR_LEGATURA_ALEASA = re.compile(r"^etc/init\.d/(%s)$" % _FEL)
TIPAR_LEGATURA_RC = re.compile(r"^etc/rc[0-6S]\.d/[SK][0-9]{2}(%s)$" % _FEL)
TIPAR_CUVANT_ACCES = re.compile(r"cams?d?[0-9]*$")   # vezi _nume_de_modul
TIPAR_PACHET = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,99}$")
SUFIXE_INFO_OPKG = ("control", "list", "conffiles", "postinst", "prerm", "postrm", "preinst", "md5sums")
DOSARE_PACHET_PERMISE = ("usr/bin/", "usr/lib/", "usr/share/", "usr/sbin/")
DOSARE_PACHET_OPRITE = ("usr/lib/enigma2/",)
DOSARE_IPK = ("var/cache/opkg", "home/root", "tmp")
# Pachetul refacut (0.7.4). Un plugin pus de om dintr-un fisier .ipk, care nu e in niciun feed si al carui .ipk nu mai e pe
# stick sau in cache, nu se putea pune la loc dupa o imagine noua: HdsReinstalare il trecea la "nu exista" (09.11.2026,
# darog69, Ustym 4K PRO: pluginurile lui nu erau in feedurile imaginii, iar dupa imaginea noua nu au revenit). Copia facuta
# chiar inainte de scrierea unei imagini (fa_copia cu reface_pachete, din Components/HdsImagineOnline.py si
# Screens/HdsSoftwareUpdate.py) face atunci pachetul din ce a pus opkg: controlul (info/<nume>.control sau strofa din
# status), scripturile opkg si fisierele din info/<nume>.list, cum sunt acum pe receptor. El intra in pluginuri.tar.gz ca
# un .ipk gasit (hds-ipk/), deci punerea la loc il instaleaza la fel (ipk_din_copie). Copiile zilnice si cele de mana nu-l
# fac (timpul procesorului). Limitele: MAX_IPK_REFACUT pe plugin; BUGET_IPK pentru toate .ipk-urile copiei, fiindca
# pluginuri.tar.gz intreaga trece de MAX_ARHIVA = copie cazuta, iar fara copie imaginea nu se scrie.
FA_COPIA_REFACE_PACHETE = True
DOSAR_IPK_REFACUTE = ".ipk-refacute"
MAX_IPK_REFACUT = 48 * 1024 * 1024
BUGET_IPK = 40 * 1024 * 1024
CAMPURI_CONTROL = ("Package", "Version", "Architecture", "Maintainer", "Depends", "Pre-Depends", "Recommends", "Suggests",
	"Provides", "Conflicts", "Replaces", "Section", "Priority", "Source", "License", "Homepage", "Description")
SCRIPTURI_OPKG = ("preinst", "postinst", "prerm", "postrm")
META_ACCES = "hds-copie/"
PACHETE_ACCES = META_ACCES + "pachete.json"
# DEPENDINTELE MODULELOR (CPS0612A, 06.12.2026): vezi _dependinte_module
CAMPURI_DEPENDINTE = ("Depends", "Pre-Depends")
DOSARE_BIBLIOTECI = ("lib/", "usr/lib/")
MAX_DEPENDINTE = 20
BUGET_IPK_DEPENDINTE = 8 * 1024 * 1024
DOSAR_PANOURI = "etc/hdsatelit/module-panou.d/"
PANOURI_MAXIM = 32
TIPAR_PROGRAM_PANOU = re.compile(r"usr/(?:bin|sbin|softcams|cams)/[A-Za-z0-9_.+-]{1,80}")
PROGRAME_SISTEM_PANOU = ("busybox", "enigma2", "python", "python3", "sh", "bash", "opkg", "init")
SCRIPTURI_SISTEM_PANOU = ("rc", "rcS", "enigma2", "networking", "mountall", "reboot", "halt", "bootmisc")
# HOT0212A (TDN0112S nr 196, b): manifestul scris de imagine pentru un modul pornit de alt program, gasit dupa proces
# (_module_din_procese). Se deosebeste prin id; validatorul nu primeste campuri noi, ca o copie noua sa se poata pune si
# pe o imagine cu motorul TDR6 de pana acum.
PREFIX_PANOU_IMAGINE = "imagine-"
MAX_SCRIPT_PROCES = 64 * 1024
MAX_CONFIG_PANOU = 128


def _manifest_panou(date):
	"""A panel declares its complete installation without exposing configuration contents."""
	if len(date) > 16384:
		raise ValueError("panel manifest size")
	p = json.loads(date.decode("utf-8"))
	if not isinstance(p, dict) or set(p) - {"format", "id", "program", "script", "config", "porneste"}:
		raise ValueError("panel manifest fields")
	if p.get("format") != 1 or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", str(p.get("id", ""))):
		raise ValueError("panel identity")
	program, script, config = p.get("program"), p.get("script"), p.get("config", [])
	if not isinstance(program, str) or not TIPAR_PROGRAM_PANOU.fullmatch(program):
		raise ValueError("panel program")
	if os.path.basename(program) in PROGRAME_SISTEM_PANOU:
		raise ValueError("panel program kind")
	if p["id"] in ("ssh", "dropbear", "enigma2", "network", "init.d", "hdsatelit", "opkg"):
		raise ValueError("panel reserved identity")
	if not isinstance(script, str) or not re.fullmatch(r"etc/init\.d/[A-Za-z0-9][A-Za-z0-9_.+-]{0,79}", script):
		raise ValueError("panel service")
	if os.path.basename(script) in SCRIPTURI_SISTEM_PANOU:
		raise ValueError("panel system service")
	# HOT0212A (Regula 0): lista poate fi goala (modulul fara „-c”, sau toate fisierele declarate lipsesc acum): fisierele din
	# etc/tuxbox/config intra oricum in copie, iar programul si scriptul se pun la loc impreuna
	if not isinstance(config, list) or len(config) > MAX_CONFIG_PANOU or len(set(config)) != len(config):
		raise ValueError("panel configuration list")
	for name in config:
		if not isinstance(name, str) or _normalizat(name) != name or not name.startswith((DOSAR_CONFIG_ACCES, "etc/" + p["id"] + "/", "usr/keys/", "var/keys/")):
			raise ValueError("panel configuration path")
	if type(p.get("porneste", False)) is not bool:
		raise ValueError("panel start choice")
	return dict(p, config=config, porneste=p.get("porneste", False))


def _fisiere_panou(p):
	return [DOSAR_PANOURI + p["id"] + ".json", p["program"], p["script"]] + p["config"]


def _text_manifest(p):
	"""Manifestul panoului ca octeti (forma 1), cu cheile in aceeasi ordine mereu."""
	return json.dumps({"format": 1, "id": p["id"], "program": p["program"], "script": p["script"],
		"config": list(p["config"]), "porneste": bool(p.get("porneste", False))}, sort_keys=True).encode("utf-8")


def _fisier_panou_bun(rad, rel):
	file = _c(rad, rel)
	return os.path.isfile(file) and os.path.realpath(file) == os.path.abspath(file)


def _panouri_copie(rad, manifeste=None):
	"""The panel installations on disk. Discovery never runs a panel.
	HOT0212A (Regula 0, TDN0112S nr 196 c): a wrong or incomplete manifest no longer stops the whole backup. A manifest
	that cannot be read is skipped, a panel whose program or start script is missing is skipped, and a declared
	configuration file that is missing is left out; each case is logged. A panel kept with a shorter list gets its
	corrected manifest in `manifeste` ({rel: bytes}), so the archive declares exactly the files it holds."""
	d = _c(rad, DOSAR_PANOURI.rstrip("/"))
	if not os.path.isdir(d):
		return []
	panouri = []
	for name in sorted(os.listdir(d)):
		if not name.endswith(".json"):
			continue
		if len(panouri) >= PANOURI_MAXIM:
			_jurnal("panel manifests: only the first %d are backed up" % PANOURI_MAXIM)
			break
		try:
			p = _manifest_panou(_citeste_mic(os.path.join(d, name), 16384) or b"")
		except (ValueError, TypeError, UnicodeDecodeError) as eroare:
			_jurnal("panel manifest %s skipped: %s" % (name, eroare))
			continue
		if name != p["id"] + ".json":
			_jurnal("panel manifest %s skipped: the file name is not its id" % name)
			continue
		if not _fisier_panou_bun(rad, p["program"]) or not _fisier_panou_bun(rad, p["script"]):
			_jurnal("panel %s skipped: its program or start script is missing" % p["id"])
			continue
		config = [rel for rel in p["config"] if _fisier_panou_bun(rad, rel)]
		if config != p["config"]:
			_jurnal("panel %s: %d declared configuration files are missing and stay out of the backup"
				% (p["id"], len(p["config"]) - len(config)))
			p = dict(p, config=config)
			if manifeste is not None:
				manifeste[DOSAR_PANOURI + p["id"] + ".json"] = _text_manifest(p)
		panouri.append(p)
	return panouri


def _panouri_arhiva(membri):
	panouri = []
	files = {n: (m, data) for n, m, data in membri}
	for name, m, data in membri:
		if name.startswith(DOSAR_PANOURI) and not m.isdir():
			if not m.isreg() or data is None:
				raise ValueError("panel manifest type")
			p = _manifest_panou(data)
			if name != DOSAR_PANOURI + p["id"] + ".json" or len(panouri) >= 32:
				raise ValueError("panel manifest filename")
			for rel in _fisiere_panou(p):
				if rel not in files or not files[rel][0].isreg() or files[rel][1] is None:
					raise ValueError("incomplete panel archive")
			panouri.append(p)
	return panouri

ANTET_LAMEDB = "eDVB services /4/"


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsCopieSetari] %s" % text)


def ngettext(unu, multe, n):
	try:
		from Components.HdsImportSurse import ngettext as ng
	except ImportError:
		return unu if n == 1 else multe
	return ng(unu, multe, n)


# ---------------------------------------------------------------- notele punerii la loc, traduse la afisare

# 0.7.7 (asistenta 594572, SF8008 in italiana: fereastra "Copia setărilor" arata doua note in romana, desi it.po le are
# traduse). pune_la_loc ruleaza din enigma2.sh, inainte de enigma2: limba nu e incarcata, deci _() si ngettext() intorc
# textul romanesc. Notele (si motivele din paranteza lor) se tin de aceea si netraduse: textul romanesc de baza,
# argumentele si numarul pluralului (Nota.forma, "note_forma" in rezultat.json), iar textul se face abia la afisare
# (texte_note: fereastra de pe televizor, randul din "Copia setărilor" si pagina web), in limba interfetei de atunci.
MAX_ADANCIME_NOTA = 4


def _forma_argument(a):
	"""Un argument al unei note, cum intra in rezultat.json: forma unei Nota (motivul din paranteza, tradus si el la
	afisare), un numar ca numar, altfel textul lui (nume de fisiere, nume de erori: raman cum sunt)."""
	if isinstance(a, Nota):
		return a.forma
	if isinstance(a, (int, float)) and not isinstance(a, bool):
		return a
	return str(a)


class Nota(str):
	"""Textul unei note sau al unui motiv, cu forma lui netradusa (ca Components/HdsPlural.Forma). Valoarea e traducerea
	de acum, deci cine o foloseste ca text vede ce vedea si pana acum (din enigma2.sh: romana); .forma = {"t": textul
	romanesc, "a": [argumentele], "p": pluralul, "n": numarul} se scrie in rezultat.json si se traduce la afisare
	(text_nota). Se fac numai prin Nota.N_ si Nota.ngettext: numele sunt cuvintele cheie ale lui xgettext (N_ din
	po/Makefile.am si ngettext, recunoscute si dupa punct), deci textele raman in enigma2.pot cu traducerile lor."""

	def __new__(cls, text, forma):
		o = str.__new__(cls, text)
		o.forma = forma
		return o

	def __reduce__(self):
		# copy si pickle: textul si forma (al lui str ar da numai textul, iar __new__ cere si forma)
		return (Nota, (str(self), self.forma))

	@staticmethod
	def N_(text, *argumente):
		forma = {"t": text}
		if argumente:
			forma["a"] = [_forma_argument(a) for a in argumente]
		try:
			sablon = _(text)
			valoare = sablon % argumente if argumente else sablon
		except (TypeError, ValueError, KeyError):
			valoare = text % argumente if argumente else text
		return Nota(valoare, forma)

	@staticmethod
	def ngettext(unu, multe, n):
		forma = {"t": unu, "p": multe, "n": int(n)}
		try:
			valoare = ngettext(unu, multe, n) % n
		except (TypeError, ValueError, KeyError):
			valoare = (unu if n == 1 else multe) % n
		return Nota(valoare, forma)


def _text_nota(forma, adancime):
	if isinstance(forma, str):
		return _(forma)
	if adancime > MAX_ADANCIME_NOTA or not isinstance(forma, dict) or not isinstance(forma.get("t"), str):
		raise ValueError("forma notei")
	argumente = tuple(_text_nota(a, adancime + 1) if isinstance(a, dict) else a for a in forma.get("a") or ())
	if isinstance(forma.get("p"), str):
		n = forma.get("n")
		if type(n) is not int:
			raise ValueError("numarul notei")
		return ngettext(forma["t"], forma["p"], n) % (argumente or (n,))
	sablon = _(forma["t"])
	return sablon % argumente if argumente else sablon


def text_nota(forma, rezerva=""):
	"""Textul unei note in limba de acum, din forma ei (Nota.forma; un element din note_forma). Un text simplu se traduce
	cand e chiar un text romanesc al imaginii (nota cozii reinstalarii, notele unui rezultat.json de dinainte de 0.7.7).
	La o forma stricata sau la o traducere care nu primeste argumentele: `rezerva` (textul scris la punere)."""
	try:
		return _text_nota(forma, 0)
	except Exception:
		return rezerva


def texte_note(rez):
	"""Notele rezultatului unei puneri la loc, in limba de acum: din note_forma cand e cate una pentru fiecare nota,
	altfel din note (Nota tinuta in memorie, sau textul unui rezultat.json de dinainte de 0.7.7: tradus numai cand e
	un text intreg al imaginii; cele cu numere sau motive raman cum au fost scrise)."""
	note = rez.get("note") or []
	forme = rez.get("note_forma")
	if not isinstance(forme, list) or len(forme) != len(note):
		forme = None
	texte = []
	for i, n in enumerate(note):
		rezerva = n if isinstance(n, str) else ""
		if forme is not None:
			forma = forme[i]
		elif isinstance(n, Nota):
			forma = n.forma
		else:
			forma = rezerva
		t = text_nota(forma, rezerva)
		if t:
			texte.append(t)
	return texte


# ---------------------------------------------------------------- caile

def radacina(rad=None):
	if rad:
		return rad
	return os.environ.get("HDS_RADACINA") or "/"


def _c(rad, rel):
	return os.path.join(rad, *rel.split("/"))


def mediu_asistenta():
	"""Copia facuta de Asistenta de la distanta cand intra echipa („Pune înapoi cum era”, 0.6.21) apare si in lista
	copiilor de aici (omul o vede, o pune la loc sau o sterge), dar nu ca loc pe care se face o copie noua (memoria
	interna nu se umple cu copii facute de mana). Locul si numele vin din Components/HdsAsistenta.mediuCopie (o singura
	sursa). -> mediul (pentru copii(), sterge_copia, cere_punerea) sau None fara copie."""
	try:
		from Components import HdsAsistenta
		m = HdsAsistenta.mediuCopie()
	except Exception:
		return None
	return m if os.path.isdir(m.get("punct") or "") else None


def dosar_restaurare(rad=None):
	return _c(radacina(rad), DOSAR_RESTAURARE)


def cale_jurnal(rad=None):
	return _c(radacina(rad), "home/root/logs/hds-restaurare.log")


def _citeste_mic(cale, maxim=4096):
	try:
		with open(cale, "rb") as f:
			return f.read(maxim)
	except (OSError, IOError):
		return None


def _scrie_atomic(cale, date, mod=None):
	"""Scrie `date` (octeti) langa tinta (.nou), fsync, apoi os.replace; drepturile `mod` puse inainte de mutare."""
	nou = cale + ".nou"
	fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		if mod is not None:
			os.chmod(nou, mod)
		os.replace(nou, cale)
	except Exception:
		try:
			os.remove(nou)
		except OSError:
			pass
		raise


def _sincronizeaza():
	try:
		os.sync()
	except AttributeError:
		pass


def _md5(cale):
	h = hashlib.md5()
	with open(cale, "rb") as f:
		for bucata in iter(lambda: f.read(65536), b""):
			h.update(bucata)
	return h.hexdigest()


# ---------------------------------------------------------------- receptorul

def amprenta_aici(rad=None):
	"""sha256 al adresei MAC a lui eth0 (litere mici, fara sfarsit de rand), ca in copie-de-mana.sh; „” fara eth0."""
	rad = radacina(rad)
	cale = os.environ.get("HDS_ETH0") or _c(rad, "sys/class/net/eth0/address")
	date = _citeste_mic(cale, 256)
	if not date:
		return ""
	adresa = date.split(b"\n", 1)[0].replace(b"\r", b"").strip().lower()
	if not adresa:
		return ""
	return hashlib.sha256(adresa).hexdigest()


def model_aici(rad=None):
	rad = radacina(rad)
	cale = os.environ.get("HDS_BOXTYPE") or _c(rad, "proc/stb/info/boxtype")
	date = _citeste_mic(cale, 128)
	if not date:
		return ""
	rand = date.split(b"\n", 1)[0].decode("ascii", "ignore")
	return re.sub(r"[^A-Za-z0-9_.-]", "", rand)[:32]


def versiune_imagine(rad=None):
	"""(randul version= din /etc/image-version, versiunea scrisa "0.2.1"), ca in HdsCommon.image_version_text: 16
	cifre, sau 19 cand o parte a versiunii are doua cifre ("0.3.10", fiecare parte pe doua cifre)."""
	date = _citeste_mic(_c(radacina(rad), "etc/image-version"), 4096) or b""
	for rand in date.decode("ascii", "ignore").splitlines():
		if rand.startswith("version="):
			v = re.sub(r"[^0-9]", "", rand[8:])
			if len(v) == 19:
				return v, ("%d.%d.%d" % (int(v[1:3]), int(v[3:5]), int(v[5:7]))) if v[0] == "0" else v[7:15]
			v = v[:16]
			if len(v) == 16:
				return v, ("%s.%s.%s" % (v[1], v[2], v[3])) if v[0] == "0" else v[4:12]
			return v, v
	return "", ""


def baza_versiunii(versiune):
	"""Baza imaginii unei versiuni vazute de om: primele doua parti ("0.7.0" -> "0.7"). O baza noua (alt OpenEmbedded,
	alt Python, alt OpenSSL) vine numai cu alta versiune de mijloc (0.6.x pe Python 3.13 si libssl.so.3, 0.7.x pe
	Python 3.14 si OpenSSL 4): binarele unei copii de pe alta baza nu merg aici. "" cand nu se stie."""
	m = re.match(r"^(\d{1,3})\.(\d{1,3})\.\d{1,3}$", versiune or "")
	return "%d.%d" % (int(m.group(1)), int(m.group(2))) if m else ""


def versiune_tuplu(versiune):
	"""(0, 6, 19) din "0.6.19"; None cand versiunea nu are aceasta forma."""
	m = re.match(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})$", versiune or "")
	return tuple(int(x) for x in m.groups()) if m else None


def regula_ssh_aleasa(versiune, pornita):
	"""True cand „Fără parolă în rețeaua locală” din copie (pornita sau nu) e alegerea omului si se pune la loc: pornita
	oricand; oprita numai intr-o copie de la VERSIUNE_FARA_PAROLA_PORNITA incoace (inainte oprita putea fi cea din
	fabrica sau una mostenita de la o punere la loc). O copie fara versiune buna: oprita nu se pune (ramane cea a
	imaginii)."""
	if pornita:
		return True
	v = versiune_tuplu(versiune)
	return v is not None and v >= VERSIUNE_FARA_PAROLA_PORNITA


def alta_baza(d, rad=None):
	"""True cand copia (descrierea ei) e de pe alta baza a imaginii decat cea de acum; o copie fara versiune buna
	trece drept alta baza (nu se stie pe ce s-a facut); fara versiunea de acum (probe), aceeasi baza."""
	acum = baza_versiunii(versiune_imagine(rad)[1])
	return bool(acum) and baza_versiunii(d.get("versiune", "")) != acum


def _uptime():
	u = os.environ.get("HDS_UPTIME")
	if u:
		try:
			return int(float(u))
		except ValueError:
			pass
	try:
		with open("/proc/uptime", "r", encoding="ascii") as f:
			return int(float(f.read().split()[0]))
	except (OSError, ValueError, IndexError):
		return int(time.time())


def _boot_id(rad):
	cale = os.environ.get("HDS_BOOT_ID") or _c(rad, "proc/sys/kernel/random/boot_id")
	date = _citeste_mic(cale, 128) or b""
	return re.sub(r"[^0-9a-f-]", "", date.split(b"\n", 1)[0].decode("ascii", "ignore"))[:40]


def _data_text(t):
	try:
		return time.strftime("%d.%m.%Y %H:%M", time.localtime(int(t)))
	except (ValueError, OverflowError, OSError):
		return ""


# ---------------------------------------------------------------- mediile

def _dosar_recuperare(rad):
	"""Dosarele in care Maintenance Mode cauta imaginea pe stick (Components/HdsRecuperare.py, calculul lui
	showiframe), de exemplu [„amiko/viper4kv20/”, „dinobot/u57/”]; [] cand nu se stie."""
	try:
		from Components import HdsRecuperare
	except ImportError:
		return []
	try:
		return HdsRecuperare.dosarePeStick(HdsRecuperare.calculeaza(rad))
	except Exception:
		return []


def este_stick_de_actualizare(punct, dosar_recuperare=""):
	"""Stickul de pe care se scrie imaginea: are unul din dosarele lui Maintenance Mode sau e2/update/ (ecranul de
	actualizare din meniu)."""
	dosare = [dosar_recuperare] if isinstance(dosar_recuperare, str) else (dosar_recuperare or [])
	for dosar in dosare:
		if dosar and os.path.isdir(os.path.join(punct, *dosar.strip("/").split("/"))):
			return True
	return os.path.isdir(os.path.join(punct, "e2", "update"))


def _medii_de_proba():
	rez = []
	for parte in (os.environ.get("HDS_COPIE_MEDII") or "").split(";"):
		if not parte.strip():
			continue
		bucati = parte.split("|")
		punct = bucati[0]
		fel = bucati[1] if len(bucati) > 1 and bucati[1] in ("stick", "disc") else "stick"
		eticheta = bucati[2] if len(bucati) > 2 else os.path.basename(punct.rstrip("/\\"))
		rez.append({"punct": punct, "dispozitiv": "", "fel": fel, "eticheta": eticheta})
	return rez


def nume_mediu(mediu):
	fel = mediu.get("fel")
	if fel == "intern":
		# MIG0312A: locul intern al scrierii fara stick (partitia userdata, in afara locului scris)
		return _("Memoria receptorului (copia de la instalarea fără stick)")
	nume = mediu.get("eticheta") or mediu.get("punct") or ""
	try:
		from Components.Harddisk import storagePathName
		place = mediu.get("punct") or ""
		text = storagePathName(place)
		if text != place:
			nume = text
	except ImportError:
		pass
	if fel == "disc":
		text = _("Disc „%s”") % nume
	elif (mediu.get("dispozitiv") or "").startswith("/dev/mmcblk"):
		text = _("Card de memorie „%s”") % nume
	else:
		text = _("Stick USB „%s”") % nume
	if mediu.get("actualizare"):
		text += " " + _("(stickul de actualizare)")
	return text


# LOCUL INTERN (MIG0312A, 03.12.2026): „Imagine nouă” fara stick pune copia si scriere.json in partitia userdata a memoriei,
# in afara locului scris (Tools/MediuImagine, LOCUL INTERN), montata intreaga in punctul ei (/media/hds-loc-intern). La
# prima pornire a imaginii scrise copia se cauta si acolo: pornire() monteaza locul cand e nevoie (prima pornire, sau o
# cerere ori o restaurare intrerupta care arata acolo), iar medii() il da, la coada, cat e montat. Fara scriere.json acolo,
# locul nu ramane montat dupa pornire(), ca o copie mai veche din memorie sa nu fie aleasa singura. HDS_LOC_INTERN (numai
# probele): punctul fals sub HDS_RADACINA conteaza montat cand exista, iar montarea si demontarea nu ruleaza.

def _mediu_imagine():
	try:
		from Tools import MediuImagine as M
	except ImportError:
		return None
	return M if hasattr(M, "locIntern") and hasattr(M, "monteazaLocIntern") else None


def punct_intern(rad=None):
	"""Punctul locului intern (sub radacina probelor, cand e alta), sau None fara MediuImagine nou."""
	M = _mediu_imagine()
	if M is None:
		return None
	rad = radacina(rad)
	return M.PUNCT_LOC_INTERN if rad == "/" else _c(rad, M.PUNCT_LOC_INTERN.lstrip("/"))


def loc_intern_montat(rad=None):
	"""Punctul locului intern daca e montat acum, altfel None."""
	p = punct_intern(rad)
	if not p:
		return None
	if os.environ.get("HDS_LOC_INTERN"):
		return p if os.path.isdir(p) else None
	try:
		with open("/proc/mounts", "r", encoding="utf-8", errors="surrogateescape") as f:
			for rand in f:
				c = rand.split()
				if len(c) >= 2 and c[1].replace("\\040", " ") == p:
					return p
	except (OSError, IOError):
		pass
	return None


def _are_scriere(punct):
	return bool(punct) and os.path.isfile(os.path.join(punct, "hdsatelit", "imagine-noua", "scriere.json"))


def monteaza_loc_intern(rad=None):
	"""Monteaza locul intern, cand receptorul il are; punctul sau None. Nu arunca."""
	rad = radacina(rad)
	M = _mediu_imagine()
	if M is None:
		return None
	if os.environ.get("HDS_LOC_INTERN"):
		return loc_intern_montat(rad)
	try:
		cmdline = (_citeste_mic(_c(rad, "proc/cmdline"), 8192) or b"").decode("utf-8", "surrogateescape")
		li = M.locIntern(cmdline=cmdline, sysBlock=_c(rad, "sys/class/block"))
		if not li:
			return None
		punct, motiv = M.monteazaLocIntern(li, punct=punct_intern(rad))
		if not punct:
			_jurnal("locul intern din memorie nu s-a montat: %s" % motiv)
		return punct
	except Exception as eroare:
		_jurnal("locul intern din memorie: %s" % eroare.__class__.__name__)
		return None


def demonteaza_loc_intern(rad=None):
	"""Scoate montarea locului intern (numai a noastra). Nu arunca."""
	M = _mediu_imagine()
	if M is None or os.environ.get("HDS_LOC_INTERN"):
		return
	try:
		M.demonteazaLocIntern(punct=punct_intern(rad))
	except Exception as eroare:
		_jurnal("demontarea locului intern: %s" % eroare.__class__.__name__)


def medii(rad=None, cale_mounts=None):
	"""Unde se poate face o copie: stickurile si discurile montate (HdsImportSurse.medii: dupa /proc/mounts), fara
	memoria interna. Stickul de actualizare intai, apoi celelalte stickuri, apoi discurile. Fiecare:
	{"id" (punctul de montare), "punct", "fel", "eticheta", "actualizare", "nume"}. La coada, cat e montat, locul intern
	al scrierii fara stick (MIG0312A, fel „intern”)."""
	rad = radacina(rad)
	lista = _medii_de_proba()
	if not lista and not os.environ.get("HDS_COPIE_MEDII"):
		try:
			from Components import HdsImportSurse
			# AS366: si partitia intreaga a stickului sau discului de pe care porneste imaginea (locul Vu+ de pe stick)
			lista = HdsImportSurse.medii(cale_mounts or HdsImportSurse.CALE_MOUNTS, discul_pornirii=True)
		except Exception as eroare:
			_jurnal("mediile: %s" % eroare.__class__.__name__)
			lista = []
	dosar = _dosar_recuperare(rad)
	rez = []
	for m in lista:
		if m.get("fel") not in ("stick", "disc") or not os.path.isdir(m.get("punct", "")):
			continue
		m = dict(m)
		m["actualizare"] = m["fel"] == "stick" and este_stick_de_actualizare(m["punct"], dosar)
		m["id"] = m["punct"]
		m["nume"] = nume_mediu(m)
		rez.append(m)
	rez.sort(key=lambda m: (0 if m["actualizare"] else 1, 0 if m["fel"] == "stick" else 1))
	intern = loc_intern_montat(rad)
	if intern and os.path.isdir(intern) and intern not in [m["punct"] for m in rez]:
		m = {"punct": intern, "dispozitiv": "", "fel": "intern", "eticheta": "", "actualizare": False, "id": intern}
		m["nume"] = nume_mediu(m)
		rez.append(m)
	return rez


def mediu_dupa_id(id_mediu, lista):
	for m in lista:
		if m["id"] == id_mediu:
			return m
	return None


def mediu_implicit(lista):
	"""Stickul de actualizare daca e bagat (de pe el se face flash-ul), altfel primul stick, altfel discul. Niciodata locul
	intern al scrierii fara stick (MIG0312A): e montat numai cat tine scrierea sau prima pornire."""
	for m in lista or []:
		if m.get("fel") != "intern":
			return m
	return None


# ---------------------------------------------------------------- facerea copiei

def _nume_de_modul(nume):
	"""Un cuvant din `nume` (impartit la orice semn care nu e litera sau cifra) are forma numelor modulelor de acces
	conditionat: se termina in cam, cams sau camd, cu cifre la coada sau nu. Fara lista de nume; aceeasi regula
	ca in Components/HdsImportSurse.py (_nume_de_modul), scrisa si aici ca modulul sa mearga si singur (pornire)."""
	return any(TIPAR_CUVANT_ACCES.search(c) for c in re.split(r"[^a-z0-9]+", nume.lower()))


def semn_alegere_modul(rel):
	"""`rel` (cale sub etc/enigma2) e chiar unul din SEMNE_ALEGERE_MODUL: prefixul si un fel, direct in etc/enigma2."""
	for prefix in SEMNE_ALEGERE_MODUL:
		if rel.startswith(prefix) and _NUME_FEL_ACCES.match(rel[len(prefix):]):
			return True
	return False


# AS556 (06.12.2026, Lanus, SF8008): memoria siglelor pluginului nostru DVB-I independent (HdsDvbIIndependent, CacheSigle
# in /etc/enigma2/hds-dvbi-independent-picon: 266 MB, 2933 de poze) se reface singura si nu e o setare. Cu ea in copie,
# setari.tar.gz trecea de MAX_ARHIVA, copia cadea si „Imagine nouă de pe internet” se oprea de fiecare data (T_FARA_COPIE).
DOSARE_MEMORIE_SIGLE = ("hds-dvbi-independent-picon",)
# Orice alt dosar mare de sigle sau de memorie (cache) din etc/enigma2, al altui plugin (_memorii_mari): peste
# PRAG_MEMORIE_MARE si cu numele de memorie sau aproape numai poze. Cel cu „cache” in nume se sare mereu (se reface);
# siglele (picon, logo, poze) se sar numai cand, cu ele, copia ar trece de limitele ei (adica ar cadea oricum), cele mai
# mari intai: setari.tar.gz estimat peste BUGET_SETARI (siglele intregi, fiindca pozele nu se comprima, restul la o treime;
# limita adevarata e MAX_ARHIVA comprimat), octetii bruti peste MAX_DECOMPRIMAT sau intrarile peste BUGET_MEMBRI. Altfel
# intra ca pana acum. Fiecare dosar sarit are un rand in jurnal.
PRAG_MEMORIE_MARE = 16 * 1024 * 1024
BUGET_SETARI = 48 * 1024 * 1024
BUGET_MEMBRI = MAX_MEMBRI - 1000
TIPAR_NUME_CACHE = re.compile(r"cache", re.I)
TIPAR_NUME_SIGLE = re.compile(r"picon|logo", re.I)
SUFIXE_POZE = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp")


def _exclus_setari(rel):
	"""Membrii lui etc/enigma2 care nu intra in copie, pe fiecare nume din cale (ca --exclude din copie-de-mana.sh, dar
	numele de module se recunosc dupa regula generala _nume_de_modul, mai larga decat cele doua nume ale scriptului).
	Semnele imaginii cu felul in nume (SEMNE_ALEGERE_MODUL) si buchetele omului (TIPAR_BUCHET) intra."""
	if rel.startswith(".hds-google-") and "/" not in rel:
		return True
	if rel.split("/", 1)[0] in DOSARE_MEMORIE_SIGLE:
		return True
	if semn_alegere_modul(rel) or TIPAR_BUCHET.match(rel):
		return False
	for nume in rel.split("/"):
		if nume.startswith("settings") or nume in (".hds-setari-din-copie", ".hds-fat-referinte"):
			return True
		if nume.endswith(".nou") or re.search(r"\.nou\.[0-9]+$", nume):
			return True
		if nume in SEMNE_PORNIRE:
			return True
		if _nume_de_modul(nume):
			return True
	return False


def _info_tar(nume, st, fel=tarfile.REGTYPE):
	ti = tarfile.TarInfo(nume)
	ti.type = fel
	ti.mode = stat.S_IMODE(st.st_mode) if st is not None else 0o644
	ti.mtime = int(st.st_mtime) if st is not None else int(time.time())
	ti.uid = ti.gid = 0
	ti.uname = ti.gname = "root"
	if nume == "etc/enigma2/hds_iptv" or nume.startswith("etc/enigma2/hds_iptv/"):
		ti.mode = 0o700 if fel == tarfile.DIRTYPE else 0o600
	return ti


def _adauga_fisier(tf, cale, nume, st=None, maxim=None):
	st = st or os.lstat(cale)
	ti = _info_tar(nume, st)
	with open(cale, "rb") as f:
		date = f.read() if maxim is None else f.read(maxim + 1)
	if maxim is not None and len(date) > maxim:
		raise LimitaCopie("fisier prea mare")
	ti.size = len(date)
	tf.addfile(ti, io.BytesIO(date))
	return len(date)


def _adauga_date(tf, nume, date, mod=0o644):
	ti = _info_tar(nume, None)
	ti.mode = mod
	ti.size = len(date)
	tf.addfile(ti, io.BytesIO(date))


def _adauga_dosar(tf, nume, st=None):
	ti = _info_tar(nume, st, tarfile.DIRTYPE)
	if st is None:
		ti.mode = 0o755
	tf.addfile(ti)


def _deschide_tar_scriere(cale):
	f = open(cale, "wb")
	tf = tarfile.open(fileobj=f, mode="w:gz", format=tarfile.GNU_FORMAT, compresslevel=6)
	return f, tf


def _inchide_tar_scriere(f, tf):
	tf.close()
	f.flush()
	os.fsync(f.fileno())
	f.close()


def _marime_dosar(cale):
	"""(octeti, octeti in poze) ai fisierelor obisnuite din dosar, fara sa urmeze legaturile."""
	total = poze = 0
	for dosar, _dosare, fisiere in os.walk(cale):
		for n in fisiere:
			try:
				st = os.lstat(os.path.join(dosar, n))
			except OSError:
				continue
			if stat.S_ISREG(st.st_mode):
				total += st.st_size
				if n.lower().endswith(SUFIXE_POZE):
					poze += st.st_size
	return total, poze


def _memorie(cale, rel, sus):
	"""None pentru un dosar obisnuit din etc/enigma2. "cache": memorie mare (peste PRAG_MEMORIE_MARE) cu „cache” in nume,
	sarita de copie (pluginul o reface). (octeti, rel): dosar mare de sigle (numele cu picon/logo sau, direct in
	etc/enigma2, cel putin 80% din octeti in poze), sarit numai daca altfel copia n-ar incapea (_fara_sigle_mari)."""
	nume = rel.rsplit("/", 1)[-1]
	cache = bool(TIPAR_NUME_CACHE.search(nume))
	sigle = bool(TIPAR_NUME_SIGLE.search(nume))
	if not (cache or sigle or sus):
		return None
	total, poze = _marime_dosar(cale)
	if total <= PRAG_MEMORIE_MARE:
		return None
	if cache:
		_jurnal("copia sare etc/enigma2/%s: memorie (cache) de %d MB, se reface singura" % (rel, total >> 20))
		return "cache"
	if sigle or poze * 5 >= total * 4:
		return (total, rel)
	return None


def _fara_sigle_mari(rez, sigle):
	"""Scoate din lista copiei dosarele mari de sigle, cele mai mari intai, numai cat timp copia ar trece de limitele ei
	(cu ele ar cadea oricum, iar fara copie imaginea noua nu se scrie): marimea comprimata estimata (siglele ramase intregi,
	restul la o treime) peste BUGET_SETARI, octetii bruti peste MAX_DECOMPRIMAT fara o rezerva, sau intrarile peste
	BUGET_MEMBRI."""
	if not sigle:
		return rez
	marimi = {}
	for c, n, este_dosar in rez:
		if not este_dosar:
			try:
				marimi[n] = os.lstat(c).st_size
			except OSError:
				marimi[n] = 0
	def in_sigle(n):
		return any(n == "etc/enigma2/" + r or n.startswith("etc/enigma2/" + r + "/") for _o, r in sigle)

	def incape():
		total = sum(marimi.values())
		poze = sum(v for n, v in marimi.items() if in_sigle(n))
		return (poze + (total - poze) // 3 <= BUGET_SETARI and total <= MAX_DECOMPRIMAT - 16 * 1024 * 1024
			and len(rez) <= BUGET_MEMBRI)

	for _octeti, rel in sorted(sigle, reverse=True):
		if incape():
			break
		prefix = "etc/enigma2/" + rel
		scos = [x for x in rez if x[1] == prefix or x[1].startswith(prefix + "/")]
		if not scos:
			continue
		rez = [x for x in rez if not (x[1] == prefix or x[1].startswith(prefix + "/"))]
		octeti = sum(marimi.pop(x[1], 0) for x in scos if not x[2])
		_jurnal("copia sare etc/enigma2/%s: %d MB de sigle (%d intrari); cu ele copia setarilor nu incapea"
			% (rel, octeti >> 20, len(scos)))
	return rez


def _fisiere_setari(rad):
	"""[(cale, nume in arhiva, este_dosar)]: tot etc/enigma2 (fara excluderi, legaturi si memoriile mari de sigle sau
	cache ale pluginurilor, _memorie) si etc/tuxbox/*.xml."""
	rez = []
	sigle = []
	e2 = _c(rad, "etc/enigma2")
	if os.path.isdir(e2) and not os.path.islink(e2):
		rez.append((e2, "etc/enigma2", True))
		for dosar, dosare, fisiere in os.walk(e2):
			rel_dosar = os.path.relpath(dosar, e2).replace("\\", "/")
			rel_dosar = "" if rel_dosar == "." else rel_dosar + "/"
			pastrate = []
			for d in sorted(dosare):
				cale = os.path.join(dosar, d)
				if os.path.islink(cale) or _exclus_setari(rel_dosar + d):
					continue
				fel = _memorie(cale, rel_dosar + d, rel_dosar == "")
				if fel == "cache":
					continue
				if fel:
					sigle.append(fel)
				pastrate.append(d)
				rez.append((cale, "etc/enigma2/" + rel_dosar + d, True))
			dosare[:] = pastrate
			for n in sorted(fisiere):
				cale = os.path.join(dosar, n)
				if _exclus_setari(rel_dosar + n) or "etc/enigma2/" + rel_dosar + n == PACHETE_COPIE:
					continue
				try:
					st = os.lstat(cale)
				except OSError:
					continue
				if stat.S_ISREG(st.st_mode):
					rez.append((cale, "etc/enigma2/" + rel_dosar + n, False))
		rez = _fara_sigle_mari(rez, sigle)
	tux = _c(rad, "etc/tuxbox")
	if os.path.isdir(tux) and not os.path.islink(tux):
		xml = []
		for n in sorted(os.listdir(tux)):
			cale = os.path.join(tux, n)
			if n.endswith(".xml") and os.path.isfile(cale) and not os.path.islink(cale):
				xml.append((cale, "etc/tuxbox/" + n, False))
		if xml:
			rez.append((tux, "etc/tuxbox", True))
			rez.extend(xml)
	return rez


def text_settings_fara_token(text):
	"""settings fara jetonul interfetei web si fara config.crash.enabledebug, fara CR."""
	randuri = []
	for rand in (text or "").splitlines():
		rand = rand.rstrip("\r")
		if rand.split("=", 1)[0].strip() in CHEI_SCOASE_DIN_COPIE:
			continue
		randuri.append(rand)
	return "\n".join(randuri) + ("\n" if randuri else "")


def _text_settings_de_pe_disc(rad):
	date = _citeste_mic(_c(rad, "etc/enigma2/settings"), 4 * 1024 * 1024)
	return None if date is None else date.decode("utf-8", "surrogateescape")


def curata_resolv(text):
	"""resolv.conf fara „nameserver 0.0.0.0” (scris de udhcpc) si fara „nameserver” gol; randurile goale: niciunul la
	inceput si la sfarsit, cel mult unul intre doua randuri (ca curata_resolv din copie-de-mana.sh). None daca nu
	ramane niciun nameserver."""
	iesire = []
	gol = False
	for rand in (text or "").splitlines():
		r = rand.rstrip("\r")
		if re.match(r"^\s*nameserver\s+0\.0\.0\.0\s*$", r) or re.match(r"^\s*nameserver\s*$", r):
			continue
		if not r.strip():
			gol = True
			continue
		if gol and iesire:
			iesire.append("")
		gol = False
		iesire.append(r)
	if not any(re.match(r"^\s*nameserver\s", r) for r in iesire):
		return None
	return "\n".join(iesire) + "\n"


def _lista_opkg(cale):
	"""Caile din info/<pachet>.list (ce arata „opkg files”), relative la radacina, fara „..”."""
	rez = []
	date = _citeste_mic(cale, 1024 * 1024) or b""
	for rand in date.decode("utf-8", "replace").splitlines()[:MAX_MEMBRI]:
		cale_fisier = rand.split("\t", 1)[0].strip()
		if not cale_fisier.startswith("/"):
			continue
		norm = _normalizat(cale_fisier.lstrip("/"))
		if norm:
			rez.append(norm)
	return rez


def _strofe_status(rad):
	"""{pachet: strofa din /var/lib/opkg/status}."""
	rez = {}
	date = _citeste_mic(_c(rad, "var/lib/opkg/status"), 8 * 1024 * 1024) or b""
	for strofa in re.split(r"\n\s*\n", date.decode("utf-8", "replace")):
		m = re.search(r"^Package:\s*(\S+)", strofa, re.M)
		if m:
			rez[m.group(1)] = strofa.strip("\n") + "\n"
	return rez


def _camp(strofa, nume):
	m = re.search(r"^%s:\s*(.*)$" % re.escape(nume), strofa or "", re.M)
	return m.group(1).strip() if m else ""


def feluri_din_nume_acces(nume, legatura):
	"""Felurile modulelor de acces din numele aflate in etc/init.d (aceeasi regula ca HdsInterfeteCam.feluri_din_nume):
	un nume N cu locul gol N.None sau cu legatura N spre un script N.<x>; felul terminat in "cam" primul.
	`legatura(n)`: tinta legaturii n sau None."""
	toate = set(nume)
	candidati = set()
	for n in toate:
		c = n.split(".", 1)[0]       # prefixul unui script N.<x> sau legatura N insasi
		if _NUME_FEL_ACCES.match(c):
			candidati.add(c)
	rez = []
	for c in candidati:
		if c + "." + SUFIX_GOL_ACCES in toate:
			rez.append(c)
			continue
		t = legatura(c)
		if t:
			b = os.path.basename(t)
			if b.startswith(c + ".") and len(b) > len(c) + 1:
				rez.append(c)
	rez.sort(key=lambda f: (not TIPAR_FEL_PRINCIPAL.search(f), f.lower(), f))
	return rez


def feluri_acces(rad=None):
	"""Felurile modulelor de acces de pe receptorul din `rad` (etc/init.d); [] cand dosarul nu se citeste."""
	initd = _c(radacina(rad), "etc/init.d")
	try:
		nume = os.listdir(initd)
	except OSError:
		return []
	return feluri_din_nume_acces(nume, lambda n: _citeste_legatura(os.path.join(initd, n)))


def _dosare_programe(feluri):
	"""usr/<fel>s/ pentru fiecare fel: dosarele in care pachetele isi pun programele (conventia OE-A)"""
	return tuple("usr/%ss/" % f for f in feluri)


def _e_fisier_de_acces(rel, feluri):
	"""un program din dosarul programelor unui fel sau un script <fel>.<x> (altul decat locul gol)"""
	if feluri and rel.startswith(_dosare_programe(feluri)):
		return True
	m = TIPAR_SCRIPT_ACCES.match(rel)
	return bool(m and m.group(1) in feluri and m.group(2) != SUFIX_GOL_ACCES)


def module_acces(rad=None, sistem=None):
	"""Ce intra in copia modulelor de acces conditionat: {"pachete": [{"nume", "versiune", "arhitectura", "fisiere",
	"info", "strofa", "ipk"}], "libere": [rel], "config": [rel], "legaturi": [rel], "feluri": [fel],
	"manifeste": {rel: octeti}}. "manifeste" = manifestele de panou scrise de imagine numai in arhiva (HOT0212A: ale
	modulelor pornite de alt program si cele potrivite fisierelor gasite). `sistem`: citirea lui /proc (probele dau unul
	fals); fara el, HdsModuleAcces.SistemAcces pe radacina `rad`. Numai citire."""
	rad = radacina(rad)
	feluri = feluri_acces(rad)
	rez = {"pachete": [], "libere": [], "config": [], "legaturi": [], "feluri": feluri, "manifeste": {}}
	info = _c(rad, "var/lib/opkg/info")
	strofe = _strofe_status(rad)
	ale_pachetelor = set()
	toate_pachetele = set()
	al_cui = {}   # calea unei biblioteci (lib/, usr/lib/) -> pachetul care o are (_dependinte_module)
	try:
		liste = sorted(n for n in os.listdir(info) if n.endswith(".list"))
	except OSError:
		liste = []
	for n in liste:
		pachet = n[:-5]
		if not TIPAR_PACHET.match(pachet):
			continue
		fisiere = _lista_opkg(os.path.join(info, n))
		toate_pachetele.update(fisiere)
		for f in fisiere:
			if f.startswith(DOSARE_BIBLIOTECI):
				al_cui.setdefault(f, pachet)
		if not any(_e_fisier_de_acces(f, feluri) for f in fisiere):
			continue
		strofa = strofe.get(pachet, "")
		p = {
			"nume": pachet,
			"versiune": _camp(strofa, "Version"),
			"arhitectura": _camp(strofa, "Architecture"),
			"fisiere": [f for f in fisiere if os.path.lexists(_c(rad, f))],
			"info": [],
			"strofa": strofa,
			"ipk": None,
		}
		for sufix in SUFIXE_INFO_OPKG:
			rel = "var/lib/opkg/info/%s.%s" % (pachet, sufix)
			if os.path.isfile(_c(rad, rel)) and not os.path.islink(_c(rad, rel)):
				p["info"].append(rel)
		p["ipk"] = _gaseste_ipk(rad, p)
		ale_pachetelor.update(fisiere)
		rez["pachete"].append(p)
	# programele si scripturile puse fara opkg
	for dosar_programe in _dosare_programe(feluri):
		prog = _c(rad, dosar_programe.rstrip("/"))
		if os.path.isdir(prog) and not os.path.islink(prog):
			for n in sorted(os.listdir(prog)):
				rel = dosar_programe + n
				if rel not in ale_pachetelor and os.path.isfile(_c(rad, rel)) and not os.path.islink(_c(rad, rel)):
					rez["libere"].append(rel)
	initd = _c(rad, "etc/init.d")
	try:
		scripturi = sorted(os.listdir(initd))
	except OSError:
		scripturi = []
	for n in scripturi:
		rel = "etc/init.d/" + n
		cale = _c(rad, rel)
		if _e_fisier_de_acces(rel, feluri) and rel not in ale_pachetelor and os.path.isfile(cale) \
				and not os.path.islink(cale):
			rez["libere"].append(rel)
		elif TIPAR_LEGATURA_ALEASA.match(rel) and _legatura_buna(rel, _citeste_legatura(cale), feluri):
			rez["legaturi"].append(rel)
	for nivel in "0123456S":
		d = _c(rad, "etc/rc%s.d" % nivel)
		try:
			nume = sorted(os.listdir(d))
		except OSError:
			continue
		for n in nume:
			rel = "etc/rc%s.d/%s" % (nivel, n)
			if TIPAR_LEGATURA_RC.match(rel) and _legatura_buna(rel, _citeste_legatura(_c(rad, rel)), feluri):
				rez["legaturi"].append(rel)
	cfg = _c(rad, DOSAR_CONFIG_ACCES.rstrip("/"))
	if os.path.isdir(cfg) and not os.path.islink(cfg):
		for dosar, dosare, fisiere in os.walk(cfg):
			dosare[:] = sorted(d for d in dosare if not os.path.islink(os.path.join(dosar, d)))
			rel_dosar = os.path.relpath(dosar, _c(rad, "")).replace("\\", "/")
			for n in sorted(fisiere):
				cale = os.path.join(dosar, n)
				if os.path.isfile(cale) and not os.path.islink(cale):
					rez["config"].append(rel_dosar + "/" + n)
	for panel in _panouri_copie(rad, rez["manifeste"]):
		rez["libere"].extend(n for n in _fisiere_panou(panel) if n not in rez["libere"] and n not in rez["config"])
	_module_din_procese(rad, rez, toate_pachetele, sistem)
	rez["pachete"] = _dependinte_module(rad, rez, strofe, al_cui) + rez["pachete"]
	return rez


# ---------------------------------------------------------------- dependintele modulelor (CPS0612A, 06.12.2026)
# Proba de pe .122 (Amiko Viper 4K V20, 06.12, IMN0512A): dupa treapta (imaginea 0.8.0 scrisa din „Imagine nouă”, copia pusa la
# loc pe aceeasi baza) oscam, ncam, oscam-emu si oscam-smod nu porneau: „libpcsclite.so.1: cannot open shared object file”.
# Copia punea la loc fisierele modulelor si strofele lor opkg, dar nu si pachetele de care au nevoie (pcsc-lite-lib nu e in
# imaginea 0.8.0 din 27.11). Acum copia ia si dependintele modulelor care nu vin cu imaginea: inchiderea campurilor Depends si
# Pre-Depends ale pachetelor modulelor (cu Provides) si pachetele care dau bibliotecile cerute de programele modulelor
# (DT_NEEDED, citit cu HdsBibliotecaLipsa.citesteElf; si pentru programele puse fara opkg), fara cele de care au nevoie si
# pachetele venite cu imaginea (ora de instalare a imaginii, ca HdsReinstalare.pluginuri_puse_de_om): libc, OpenSSL si celelalte
# vin si cu imaginea noua. Fiecare intra in pachete.json cu "dependinta": true si "biblioteci" (ce da din DT_NEEDED), NUMAI cu
# .ipk-ul ei (din memoria opkg sau refacut din fisierele instalate: _ipk_dependinte), fara fisiere, fara informatii opkg si fara
# strofa. Asa orice punere la loc a acestui format (si cea a imaginii 0.8.0 din 27.11, care nu stie de camp) face „opkg install”
# pe .ipk, fara retea (opkg nu coboara o versiune si nu reinstaleaza una egala, deci nimic nu se scrie peste imagine), iar daca
# nu merge pachetul ramane neinstalat si intra in coada reinstalarii din feed (_coada_module_lipsa), fara o strofa care sa spuna
# ca e instalat. Dependintele stau inaintea modulelor in lista: un modul cu .ipk le gaseste instalate.

def _nume_din_camp(text):
	"""Numele de pachete dintr-un camp Depends, Pre-Depends sau Provides („a (>= 1), b | c”), fara versiuni; la „a | b”
	amandoua."""
	rez = []
	for parte in re.split(r"[,|]", text or ""):
		n = re.split(r"[\s(]", parte.strip(), 1)[0]
		if TIPAR_PACHET.match(n):
			rez.append(n)
	return rez


def _strofa_instalata(strofa):
	stare = _camp(strofa, "Status").split()
	return "installed" in stare and "not-installed" not in stare


def _hbl():
	try:
		from Components import HdsBibliotecaLipsa as BL
	except ImportError:  # probe pe PC: modulul incarcat singur, din dosarul Components
		import HdsBibliotecaLipsa as BL
	return BL


def _biblioteci_cerute(rad, rel):
	"""Bibliotecile DT_NEEDED ale fisierului `rel` cand e un ELF dinamic (al procesorului acestui receptor, pe radacina
	adevarata); [] altfel. Numai antetul, nimic rulat."""
	cale = _c(rad, rel)
	try:
		if not os.path.isfile(cale) or os.path.islink(cale) or os.path.getsize(cale) > MAX_ARHIVA:
			return []
		BL = _hbl()
		elf = BL.citesteElf(open(cale, "rb"))
		if not elf:
			return []
		noi = BL.masinaNoastra() if rad == "/" else None
		if noi is not None and elf[0] != noi:
			return []
		return [b for b in elf[2] if b and "/" not in b]
	except Exception:
		return []


def _dependinte_module(rad, rez, strofe, al_cui):
	"""Intrarile "dependinta" pentru rez["pachete"] (rezultatul lui module_acces), vezi sus. `strofe`: _strofe_status;
	`al_cui`: {calea bibliotecii: pachetul}. Numai citire; nu arunca."""
	try:
		module = set(p["nume"] for p in rez["pachete"])
		if not module and not rez["libere"]:
			return []
		instalate = dict((n, s) for n, s in strofe.items() if _strofa_instalata(s))
		ofera = {}
		for n, s in instalate.items():
			ofera.setdefault(n, set()).add(n)
			for v in _nume_din_camp(_camp(s, "Provides")):
				ofera.setdefault(v, set()).add(n)

		def cerute(n):
			gasite = set()
			for camp in CAMPURI_DEPENDINTE:
				for d in _nume_din_camp(_camp(instalate.get(n, ""), camp)):
					gasite.update(ofera.get(d, ()))
			return gasite

		directe = set()
		biblioteci = {}
		for rel in [f for p in rez["pachete"] for f in p["fisiere"]] + list(rez["libere"]):
			if not rel.startswith(("usr/", "bin/", "sbin/")):
				continue
			for b in _biblioteci_cerute(rad, rel):
				for d in DOSARE_BIBLIOTECI:
					n = al_cui.get(d + b)
					if n in instalate:
						directe.add(n)
						biblioteci.setdefault(n, set()).add(b)
						break
		for n in module:
			directe |= cerute(n)
		candidati = set()
		coada = sorted(directe - module)
		while coada:
			n = coada.pop()
			if n in candidati or n in module:
				continue
			candidati.add(n)
			coada.extend(sorted(cerute(n) - candidati - module))
		if not candidati:
			return []
		# ce cer pachetele venite cu imaginea (toate au ora constructiei: cea mai des intalnita) vine si cu imaginea noua
		ore = {}
		for s in instalate.values():
			t = _camp(s, "Installed-Time")
			ore[t] = ore.get(t, 0) + 1
		ora = max(sorted(ore), key=lambda t: ore[t]) if ore else ""
		imagine = set(n for n, s in instalate.items() if not ora or _camp(s, "Installed-Time") == ora)
		necesare = set()
		coada = sorted(imagine - module - candidati)
		while coada:
			for d in cerute(coada.pop()):
				if d not in necesare:
					necesare.add(d)
					coada.append(d)
		intrari = []
		for n in sorted(candidati - necesare)[:MAX_DEPENDINTE]:
			s = instalate[n]
			p = {"nume": n, "versiune": _camp(s, "Version"), "arhitectura": _camp(s, "Architecture"), "fisiere": [],
				"info": [], "strofa": "", "ipk": None, "dependinta": True, "biblioteci": sorted(biblioteci.get(n, ()))}
			p["ipk"] = _gaseste_ipk(rad, p)
			intrari.append(p)
		if intrari:
			_jurnal("dependintele modulelor de acces care nu vin cu imaginea: %s" % ", ".join(p["nume"] for p in intrari))
		return intrari
	except Exception as eroare:
		_jurnal("dependintele modulelor de acces: %s" % eroare.__class__.__name__)
		return []


def _ipk_dependinte(rad, module, punct):
	""".ipk-ul fiecarei dependinte a modulelor (module_acces) care nu l-are in memoria opkg, refacut din fisierele instalate
	(_ipk_refacut) in dosarul pachetelor refacute de pe mediu (fa_copia il sterge la sfarsit); cel mult BUGET_IPK_DEPENDINTE
	pentru toate. Una fara .ipk ramane in lista: punerea la loc o cere atunci din feed. Nu arunca."""
	total = 0
	for p in module.get("pachete") or []:
		if not p.get("dependinta"):
			continue
		try:
			if not p.get("ipk"):
				p["ipk"] = _ipk_refacut(rad, p["nume"], dosar_ipk_refacute(punct))
			if p["ipk"]:
				marime = os.path.getsize(p["ipk"])
				if total + marime > BUGET_IPK_DEPENDINTE:
					_jurnal("dependinta %s fara .ipk in copie (peste %d KiB); se pune din feed" % (p["nume"],
						BUGET_IPK_DEPENDINTE // 1024))
					p["ipk"] = None
				else:
					total += marime
		except Exception as eroare:
			_jurnal("dependinta %s: %s" % (p["nume"], eroare.__class__.__name__))
			p["ipk"] = None


# ---------------------------------------------------------------- modulul pornit de alt program (HOT0212A, nr 196 b)
# Un panou poate pune un modul fara opkg si fara manifest: programul in /usr/bin, scriptul din /etc/init.d cu orice nume,
# configurarea intr-un dosar dat cu „-c”. Cat modulul ruleaza, imaginea il recunoaste dupa proces (acelasi semn ca ecranul
# Module de acces: HdsModuleAcces.pornite_de_alt_program) si scrie pentru el un manifest de panou NUMAI in arhiva copiei
# (id „imagine-<program>”), nu pe receptor. Punerea la loc il trateaza ca pe orice panou (motorul TDR6): programul,
# scriptul, configurarea si manifestul impreuna, pe aceeasi baza; pornirea cu alegerea existenta. Nimic nu se porneste,
# nu se opreste si nu se trimite procesului; se citesc numai /proc/<pid>/exe si /proc/<pid>/cmdline.

def _hm():
	try:
		from Components import HdsModuleAcces as M
	except ImportError:  # probe pe PC: modulul incarcat singur, din dosarul Components
		import HdsModuleAcces as M
	return M


def _dosar_din_argumente(argumente):
	"""Dosarul configurarii din linia de comanda (-c DOSAR, -cDOSAR, --config-dir DOSAR, --config-dir=DOSAR), relativ
	la radacina, sau „”."""
	dosar = ""
	for i, a in enumerate(argumente):
		if a in ("-c", "--config-dir") and i + 1 < len(argumente):
			dosar = argumente[i + 1]
		elif a.startswith("--config-dir="):
			dosar = a.split("=", 1)[1]
		elif a.startswith("-c") and not a.startswith("--") and len(a) > 2:
			dosar = a[2:]
	if not dosar.startswith("/"):
		return ""
	return _normalizat(dosar.strip().strip("/")) or ""


def _script_care_porneste(rad, exe, ocupate):
	"""Scriptul din etc/init.d care porneste programul `exe`: intai unul care scrie calea intreaga, apoi unul care scrie
	numele programului ca un cuvant. Legaturile, scripturile deja in copie si cele ale sistemului nu intra. „” fara."""
	initd = _c(rad, "etc/init.d")
	try:
		nume = sorted(os.listdir(initd))
	except OSError:
		return ""
	cuvant = re.compile(r"(?<![\w.-])%s(?![\w.-])" % re.escape(exe.rsplit("/", 1)[-1]))
	dupa_nume = ""
	for n in nume:
		rel = "etc/init.d/" + n
		cale = _c(rad, rel)
		if rel in ocupate or n in SCRIPTURI_SISTEM_PANOU or os.path.islink(cale) or not os.path.isfile(cale):
			continue
		if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,79}", n):
			continue
		text = (_citeste_mic(cale, MAX_SCRIPT_PROCES) or b"").decode("utf-8", "replace")
		if exe in text:
			return rel
		if not dupa_nume and cuvant.search(text):
			dupa_nume = rel
	return dupa_nume


def _fisiere_config_proces(rad, dosar):
	"""Fisierele obisnuite din dosarul configurarii (fara legaturi), cel mult MAX_CONFIG_PANOU, numai in locurile pe care
	manifestul de panou le primeste (etc/tuxbox/config, usr/keys, var/keys)."""
	rez = []
	if not dosar or not (dosar + "/").startswith((DOSAR_CONFIG_ACCES, "usr/keys/", "var/keys/")):
		if dosar:
			_jurnal("module started by another program: configuration directory /%s is not backed up with it" % dosar)
		return rez
	baza = _c(rad, dosar)
	if not os.path.isdir(baza) or os.path.islink(baza):
		return rez
	for d, dosare, fisiere in os.walk(baza):
		dosare[:] = sorted(x for x in dosare if not os.path.islink(os.path.join(d, x)))
		for n in sorted(fisiere):
			cale = os.path.join(d, n)
			rel = _normalizat(os.path.relpath(cale, _c(rad, "")).replace("\\", "/"))
			if rel and os.path.isfile(cale) and not os.path.islink(cale):
				rez.append(rel)
				if len(rez) >= MAX_CONFIG_PANOU:
					return sorted(rez)
	return sorted(rez)


def _module_din_procese(rad, rez, toate_pachetele, sistem=None):
	"""Adauga in `rez` (rezultatul lui module_acces) modulele pornite de alt program, cu programul pe receptor si nepus
	de opkg: fisierele in rez["libere"], manifestul facut de imagine in rez["manifeste"]. Nu arunca."""
	try:
		M = _hm()
		sistem = sistem or M.SistemAcces(radacina=rad)
		alte = M.pornite_de_alt_program(sistem, M.feluri_de_aratat(sistem, pregateste=False), descriptori=False)
	except Exception as eroare:
		_jurnal("modules started by another program: %s" % textEroare(eroare))
		return
	iduri = set(n.rsplit("/", 1)[-1][:-5] for n in rez["manifeste"])
	d = _c(rad, DOSAR_PANOURI.rstrip("/"))
	try:
		iduri.update(n[:-5] for n in os.listdir(d) if n.endswith(".json"))
	except OSError:
		pass
	for a in alte:
		try:
			exe = sistem.legatura("/proc/%d/exe" % a["pids"][0])
			text = sistem.citeste("/proc/%d/cmdline" % a["pids"][0], 8192)
		except (OSError, IOError, ValueError, IndexError):
			continue
		program = _normalizat(exe.lstrip("/")) or ""
		if exe.endswith(" (deleted)") or not program:
			continue
		if program in toate_pachetele or program in rez["libere"]:
			continue
		if not TIPAR_PROGRAM_PANOU.fullmatch(program) or program.rsplit("/", 1)[-1] in PROGRAME_SISTEM_PANOU \
				or not _fisier_panou_bun(rad, program):
			_jurnal("module started by another program: %s is not backed up (not a program file in /usr/bin, /usr/sbin, "
				"/usr/softcams or /usr/cams of the receiver)" % exe)
			continue
		script = _script_care_porneste(rad, exe, set(rez["libere"]))
		if not script:
			_jurnal("module started by another program: no script in /etc/init.d starts %s" % exe)
			continue
		baza = re.sub(r"[^a-z0-9_-]+", "-", program.rsplit("/", 1)[-1].lower()).strip("-_") or "modul"
		ident = (PREFIX_PANOU_IMAGINE + baza)[:44]
		nr = 1
		while ident in iduri:
			nr += 1
			ident = "%s-%d" % ((PREFIX_PANOU_IMAGINE + baza)[:40], nr)
		p = {"id": ident, "program": program, "script": script, "porneste": True,
			"config": _fisiere_config_proces(rad, _dosar_din_argumente([x for x in text.split("\x00") if x]))}
		date = _text_manifest(p)
		try:
			_manifest_panou(date)
		except (ValueError, TypeError) as eroare:
			_jurnal("module started by another program: %s not backed up: %s" % (exe, eroare))
			continue
		iduri.add(ident)
		rel = DOSAR_PANOURI + ident + ".json"
		rez["manifeste"][rel] = date
		rez["libere"].extend(n for n in _fisiere_panou(p) if n != rel and n not in rez["libere"] and n not in rez["config"])
		_jurnal("module started by another program backed up as panel %s: %s, %s, %d configuration files"
			% (ident, program, script, len(p["config"])))


def _citeste_legatura(cale):
	try:
		return os.readlink(cale) if os.path.islink(cale) else None
	except OSError:
		return None


def _legatura_buna(rel, tinta, feluri):
	"""Legaturile de pornire ale modulelor, numai pentru felurile date: etc/init.d/<fel> spre un script <fel>.<x> din
	acelasi dosar, legaturile rc ale felului spre ../init.d/<fel>."""
	if not tinta:
		return False
	m = TIPAR_LEGATURA_ALEASA.match(rel)
	if m:
		return m.group(1) in feluri and bool(re.match(r"^%s\.[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$" % re.escape(m.group(1)),
			tinta))
	m = TIPAR_LEGATURA_RC.match(rel)
	if m:
		return m.group(1) in feluri and tinta in ("../init.d/%s" % m.group(1), "/etc/init.d/%s" % m.group(1))
	return False


def _gaseste_ipk(rad, p):
	"""Pachetul .ipk al versiunii instalate, daca a ramas pe receptor (memoria opkg, /home/root, /tmp)."""
	if not p["versiune"]:
		return None
	versiune = p["versiune"].split(":", 1)[-1]
	nume = "%s_%s_%s.ipk" % (p["nume"], versiune, p["arhitectura"]) if p["arhitectura"] else None
	for d in DOSARE_IPK:
		dosar = _c(rad, d)
		try:
			fisiere = os.listdir(dosar)
		except OSError:
			continue
		for n in fisiere:
			if (n == nume or (n.startswith("%s_%s_" % (p["nume"], versiune)) and n.endswith(".ipk"))):
				cale = os.path.join(dosar, n)
				if os.path.isfile(cale) and not os.path.islink(cale) and os.path.getsize(cale) <= MAX_ARHIVA:
					return cale
	return None


def _scrie_acces(rad, cale, module):
	"""acces-conditionat.tar.gz: (numarul fisierelor, numarul pachetelor) sau (0, 0) daca nu e nimic de pus."""
	if not (module["pachete"] or module["libere"] or module["config"] or module.get("manifeste")):
		return 0, 0
	feluri = module["feluri"] if "feluri" in module else feluri_acces(rad)
	f, tf = _deschide_tar_scriere(cale)
	n = 0
	vazute = set()
	try:
		meta = []
		for p in module["pachete"]:
			intrare = {"nume": p["nume"], "versiune": p["versiune"], "arhitectura": p["arhitectura"],
				"strofa": p["strofa"], "ipk": None}
			if p["ipk"]:
				intrare["ipk"] = META_ACCES + "ipk/" + os.path.basename(p["ipk"])
				_adauga_fisier(tf, p["ipk"], intrare["ipk"])
				n += 1
			if p.get("dependinta"):
				# CPS0612A: o imagine mai veche nu stie campurile; strofa goala = nicio stare opkg scrisa fara .ipk instalat
				intrare["dependinta"] = True
				intrare["biblioteci"] = list(p.get("biblioteci") or [])
			meta.append(intrare)
		_adauga_date(tf, PACHETE_ACCES, json.dumps(meta, ensure_ascii=True, indent=1).encode("ascii"))
		# HOT0212A: manifestele de panou scrise de imagine (module_acces) intra din memorie, in locul celor de pe disc
		for rel in sorted(module.get("manifeste") or {}):
			_adauga_date(tf, rel, module["manifeste"][rel])
			vazute.add(rel)
			n += 1
		toate = []
		for p in module["pachete"]:
			toate.extend(p["fisiere"])
			toate.extend(p["info"])
		toate.extend(module["libere"])
		toate.extend(module["config"])
		toate.extend(module["legaturi"])
		for rel in toate:
			if rel in vazute:
				continue
			vazute.add(rel)
			c = _c(rad, rel)
			try:
				st = os.lstat(c)
			except OSError:
				continue
			if stat.S_ISREG(st.st_mode):
				_adauga_fisier(tf, c, rel, st)
				n += 1
			elif stat.S_ISLNK(st.st_mode) and _legatura_buna(rel, _citeste_legatura(c), feluri):
				ti = _info_tar(rel, st, tarfile.SYMTYPE)
				ti.linkname = _citeste_legatura(c)
				tf.addfile(ti)
				n += 1
	finally:
		_inchide_tar_scriere(f, tf)
	return n, len([p for p in module["pachete"] if not p.get("dependinta")])


def _spatiu_liber(dosar):
	try:
		st = os.statvfs(dosar)
		return st.f_bavail * st.f_frsize
	except (AttributeError, OSError):
		return None


def _nume_copie(dosar_copii, acum, model):
	baza = time.strftime("%Y%m%d-%H%M%S", time.localtime(acum)) + "-" + (model or "receptor")
	nume = baza
	nr = 1
	while os.path.exists(os.path.join(dosar_copii, nume)) or os.path.exists(os.path.join(dosar_copii, "." + nume + ".part")):
		nr += 1
		nume = "%s-%d" % (baza, nr)
	return nume


def _reinstalare():
	try:
		from Components import HdsReinstalare as R
	except ImportError:  # probe pe PC: modulul incarcat singur, din dosarul Components
		import HdsReinstalare as R
	return R


def text_ultima_punere(rad=None):
	"""Ultima punere la loc: ce s-a pus din copie si, dupa el, ce a facut reinstalarea pluginurilor (sau ca inca lucreaza),
	ca text; "" fara nicio punere la loc. Acelasi text pe televizor (randul din Screens/HdsCopieSetari.py) si in pagina web
	(copie_setari_web.py): dupa o imagine noua omul vede si dupa ce s-au inchis ferestrele de 20 s ce a revenit."""
	try:
		rez = citeste_rezultat(rad)
	except Exception:
		rez = None
	return "\n".join(t for t in (mesaj_rezultat(rez) if rez else "", mesaj_reinstalare(rad)) if t)


def mesaj_reinstalare(rad=None):
	"""Mesajul ultimei reinstalari a pachetelor din copie (Components/HdsReinstalare.py), pentru pagina web; „” fara."""
	try:
		R = _reinstalare()
		rez = R._citeste_json(os.path.join(R.dosar(radacina(rad)), R.REZULTAT))
		return R.mesaj(rez) if rez else ""
	except Exception:
		return ""


def _pluginuri_de_pus(rad, module):
	"""Numele pluginurilor puse de om (fara pachetele modulelor de acces, care au arhiva lor); [] la o eroare."""
	try:
		return [n for n in _reinstalare().pluginuri_puse_de_om(rad, exclus=set(p["nume"] for p in module["pachete"]))
			if not _nume_de_modul(n)]
	except Exception as eroare:
		_jurnal("lista pluginurilor: %s" % eroare.__class__.__name__)
		return []


def _lista_pachete(rad, pluginuri, module, acum=None):
	"""Continutul lui PACHETE_COPIE (HdsReinstalare.lista_pachete_copie), fara pluginurile copiei si fara pachetele
	modulelor de acces (au coada lor), cu ora copiei; None fara pachete sau la o eroare (copia merge mai departe fara
	lista)."""
	try:
		exclus = set(pluginuri) | set(p["nume"] for p in module["pachete"])
		return _reinstalare().lista_pachete_copie(rad, model_aici(rad), amprenta_aici(rad), exclus, acum)
	except Exception as eroare:
		_jurnal("lista pachetelor: %s" % textEroare(eroare))
		return None


# ---------------------------------------------------------------- datele pluginurilor

def _cale_plugin(rel):
	"""Numai locuri de date ale extensiilor, fara identitatea si pornirea sistemului."""
	if _normalizat(rel) != rel or ":" in rel:
		return False
	parti = rel.split("/")
	if any(p == "__pycache__" or p.endswith(".pyc") or _nume_de_modul(p) for p in parti):
		return False
	if rel.startswith("usr/lib/enigma2/python/Plugins/"):
		return len(parti) >= 8 and all(re.match(r"^[A-Za-z0-9_.+-]+$", p) for p in parti[5:7])
	if rel.startswith("etc/") and len(parti) >= 2:
		oprite = ("enigma2", "tuxbox", "opkg", "ssh", "ssl", "pki", "dropbear", "security", "pam.d", "init.d",
			"network", "default", "systemd", "udev", "cron.d", "cron.daily", "cron.hourly", "cron.weekly", "cron.monthly",
			"crontabs", "modules-load.d", "modprobe.d", "rcS.d", "passwd", "shadow", "group", "gshadow", "sudoers",
			"sudoers.d", "machine-id", "fstab", "mtab", "hostname", "hosts", "resolv.conf", "wpa_supplicant.conf",
			"profile", "profile.d", "environment", "inittab", "ld.so.conf", "ld.so.conf.d", "ld.so.preload",
			"image-version", "os-release", "hdsatelit-model", "default_gw", "hdsatelit-ssh")
		return parti[1] not in oprite and not re.match(r"^rc[0-6S]\.d$", parti[1]) and (
			len(parti) > 2 or parti[1].endswith((".conf", ".json", ".xml", ".ini", ".cfg")))
	if rel.startswith("home/root/") and len(parti) >= 3:
		return parti[2] not in (".ssh", ".gnupg", "hds-restaurare", "logs", ".profile", ".bashrc", ".bash_profile",
			".bash_history", ".ash_history", ".netrc")
	return False


def _radacina_plugin(rel):
	parti = rel.split("/")
	if rel.startswith("usr/lib/enigma2/python/Plugins/") and len(parti) >= 7:
		return "/".join(parti[:7])
	if rel.startswith("etc/") and len(parti) >= 2 and _cale_plugin(rel if len(parti) > 2 else rel + "/.date"):
		return "/".join(parti[:2])
	if rel.startswith("home/root/") and _cale_plugin(rel):
		n = 4 if parti[2] in (".config", ".cache") else 5 if parti[2:4] == [".local", "share"] else 3
		return "/".join(parti[:n]) if len(parti) >= n else None
	return None


def _fara_legaturi(rad, rel):
	cale = rad
	for p in rel.split("/"):
		cale = os.path.join(cale, p)
		if os.path.islink(cale):
			return False
	return True


def _configurari_plugin(rad, nume):
	"""Caile declarate configurare si md5-ul original, cand opkg l-a pastrat."""
	date = _citeste_mic(_c(rad, "var/lib/opkg/info/%s.conffiles" % nume), 1024 * 1024) or b""
	strofa = _strofe_status(rad).get(nume, "")
	m = re.search(r"^Conffiles:\s*\n((?:[ \t].*\n?)*)", strofa, re.M)
	text = date.decode("utf-8", "replace") + "\n" + (m.group(1) if m else "")
	rez = {}
	for linie in text.splitlines()[:MAX_MEMBRI]:
		p = linie.split()
		if p and p[0].startswith("/"):
			rel = _normalizat(p[0][1:])
			if rel and _cale_plugin(rel):
				rez[rel] = p[1].lower() if len(p) > 1 and re.match(r"^[a-fA-F0-9]{32}$", p[1]) else None
	# Unele versiuni tin suma numai in md5sums.
	date = _citeste_mic(_c(rad, "var/lib/opkg/info/%s.md5sums" % nume), 1024 * 1024) or b""
	for linie in date.decode("utf-8", "replace").splitlines()[:MAX_MEMBRI]:
		p = linie.split()
		if len(p) == 2 and re.match(r"^[a-fA-F0-9]{32}$", p[0]):
			rel = p[1].lstrip("/*")
			if rel in rez and rez[rel] is None:
				rez[rel] = p[0].lower()
	return rez


def _index_ipk(rad, punct):
	"""{nume.ipk: cale} din locurile in care se cauta pachetele pluginurilor (DOSARE_IPK, mediul copiei, apoi mediile
	montate), fiecare loc parcurs O SINGURA DATA pe copie, cu regulile cautarii de dinainte: pana la adancimea 5, fara
	copii-setari, dosare cu punct si legaturi, cel mult 10000 de intrari pe loc; la acelasi nume castiga primul gasit (locul
	dinainte, apoi ordinea parcurgerii), numai fisiere obisnuite de cel mult MAX_ARHIVA. ASI7 (22.11.2026, asistenta 190608,
	stick cu 25 de sloturi montate): pana acum fiecare plugin parcurgea din nou toate locurile, iar copia de la intrarea
	echipei tinea minute (pe PC, 30 de pluginuri si 25 de medii mici: 83 s, 99% aici)."""
	index = {}
	dosare = [_c(rad, d) for d in DOSARE_IPK] + [punct]
	dosare += [m["punct"] for m in medii(rad)]
	for baza in dict.fromkeys(dosare):
		if not os.path.isdir(baza) or os.path.islink(baza):
			continue
		vazute = 0
		for d, sub, fisiere in os.walk(baza, followlinks=False):
			adancime = os.path.relpath(d, baza).replace("\\", "/").count("/")
			sub[:] = sorted(n for n in sub if n != "copii-setari" and not n.startswith(".")
				and not os.path.islink(os.path.join(d, n))) if adancime < 5 else []
			vazute += len(fisiere) + len(sub)
			if vazute > 10000:
				break
			for f in fisiere:
				if not f.endswith(".ipk") or f in index:
					continue
				cale = os.path.join(d, f)
				if not os.path.islink(cale) and os.path.isfile(cale) and os.path.getsize(cale) <= MAX_ARHIVA:
					index[f] = cale
	return index


def _ipk_plugin(rad, nume, punct, index=None, strofe=None):
	"""Pachetul .ipk al pluginului (numele, versiunea si arhitectura din status), sau None. index (_index_ipk) si strofe
	(_strofe_status) se dau de _date_pluginuri, facute o data pe copie; fara ele se fac aici, pentru un singur plugin."""
	strofa = (strofe if strofe is not None else _strofe_status(rad)).get(nume, "")
	versiune = _camp(strofa, "Version").split(":", 1)[-1]
	arh = _camp(strofa, "Architecture")
	if not versiune or not arh or not re.match(r"^[A-Za-z0-9.+_~-]+$", versiune + arh):
		return None
	cautat = "%s_%s_%s.ipk" % (nume, versiune, arh)
	if index is None:
		index = _index_ipk(rad, punct)
	return index.get(cautat)


def dosar_ipk_refacute(punct):
	"""Unde se fac pachetele refacute, pe mediul copiei, in dosarul copiilor (numele cu punct nu apare in lista copiilor);
	fa_copia il sterge la sfarsit."""
	return os.path.join(punct, *(DOSAR_PE_MEDIU.split("/") + [DOSAR_IPK_REFACUTE]))


def _campuri_strofa(text):
	"""[[camp, valoare]] dintr-o strofa opkg, cu randurile de continuare (cele care incep cu spatiu) lipite de camp."""
	rez = []
	for rand in text.splitlines():
		if rand[:1] in (" ", "\t"):
			if rez:
				rez[-1][1] += "\n" + rand
			continue
		k, doua, v = rand.partition(":")
		if doua and k.strip():
			rez.append([k.strip(), v.strip()])
	return rez


def _control_refacut(rad, nume, strofa):
	"""Textul fisierului control al pachetului refacut: info/<nume>.control cand e al lui, altfel campurile pachetului din
	strofa status-ului (fara Status, Installed-Time, Auto-Installed, Conffiles). None fara Package, Version si
	Architecture bune."""
	campuri = None
	date = _citeste_mic(_c(rad, "var/lib/opkg/info/%s.control" % nume), MAX_DESCRIERE + 1)
	if date and len(date) <= MAX_DESCRIERE:
		c = _campuri_strofa(date.decode("utf-8", "replace"))
		if dict((k, v) for k, v in c).get("Package") == nume:
			campuri = c
	if campuri is None:
		campuri = [x for x in _campuri_strofa(strofa) if x[0] in CAMPURI_CONTROL]
	d = dict((k, v) for k, v in campuri)
	if d.get("Package") != nume or not re.match(r"^[A-Za-z0-9.+_~:-]+$", d.get("Version", "")) or \
			not re.match(r"^[A-Za-z0-9_-]+$", d.get("Architecture", "")):
		return None
	if "Description" not in d:
		campuri.append(["Description", nume])
	return "".join("%s: %s\n" % (k, v) for k, v in campuri)


def _membru_ar(nume, marime):
	"""Antetul unui membru al arhivei ar (ca in .ipk-urile OE: nume/, data 0, root, 644)."""
	return ("%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (nume + "/", 0, 0, 0, "644", marime)).encode("ascii")


def _ipk_refacut(rad, nume, dosar_tmp):
	"""Pachetul .ipk al unui plugin instalat, facut din ce a pus opkg pe receptor (vezi FA_COPIA_REFACE_PACHETE), in
	dosar_tmp; calea lui sau None (lipsesc informatiile opkg, fisierele trec de MAX_IPK_REFACUT, unul nu se poate citi).
	Nu arunca: un pachet care nu iese nu opreste copia."""
	cale_ipk = None
	try:
		control = _control_refacut(rad, nume, _strofe_status(rad).get(nume, ""))
		if control is None:
			return None
		d = dict((k, v) for k, v in _campuri_strofa(control))
		versiune = d["Version"].split(":", 1)[-1]
		if not re.match(r"^[A-Za-z0-9.+_~-]+$", versiune + d["Architecture"]):
			return None
		membri, total = [], 0
		for rel in _lista_opkg(_c(rad, "var/lib/opkg/info/%s.list" % nume)):
			cale = _c(rad, rel)
			parinte = os.path.dirname(rel)
			if parinte and not _fara_legaturi(rad, parinte):
				continue
			try:
				st = os.lstat(cale)
			except OSError:
				continue
			if stat.S_ISREG(st.st_mode):
				total += st.st_size
			elif not (stat.S_ISLNK(st.st_mode) or stat.S_ISDIR(st.st_mode)):
				continue
			membri.append((rel, cale, st))
		if not any(stat.S_ISREG(st.st_mode) for _r, _c2, st in membri) or total > MAX_IPK_REFACUT:
			return None
		os.makedirs(dosar_tmp, exist_ok=True)
		cale_ipk = os.path.join(dosar_tmp, "%s_%s_%s.ipk" % (nume, versiune, d["Architecture"]))
		cale_date = cale_ipk + ".date"
		with open(cale_date, "wb") as f:
			with tarfile.open(fileobj=f, mode="w:gz", format=tarfile.GNU_FORMAT, compresslevel=6) as tf:
				for rel, cale, st in membri:
					if stat.S_ISREG(st.st_mode):
						ti = _info_tar("./" + rel, st)
						ti.size = st.st_size
						with open(cale, "rb") as sursa:
							tf.addfile(ti, sursa)
					elif stat.S_ISLNK(st.st_mode):
						ti = _info_tar("./" + rel, st, tarfile.SYMTYPE)
						ti.linkname = os.readlink(cale)
						tf.addfile(ti)
					else:
						tf.addfile(_info_tar("./" + rel, st, tarfile.DIRTYPE))
		ctl = io.BytesIO()
		with tarfile.open(fileobj=ctl, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
			_adauga_date(tf, "./control", control.encode("utf-8"), 0o644)
			conffiles = _citeste_mic(_c(rad, "var/lib/opkg/info/%s.conffiles" % nume), 1024 * 1024)
			if conffiles:
				_adauga_date(tf, "./conffiles", conffiles, 0o644)
			for s in SCRIPTURI_OPKG:
				script = _citeste_mic(_c(rad, "var/lib/opkg/info/%s.%s" % (nume, s)), 1024 * 1024)
				if script:
					_adauga_date(tf, "./" + s, script, 0o755)
		ctl = ctl.getvalue()
		marime_date = os.path.getsize(cale_date)
		with open(cale_ipk, "wb") as f:
			f.write(b"!<arch>\n" + _membru_ar("debian-binary", 4) + b"2.0\n")
			f.write(_membru_ar("control.tar.gz", len(ctl)) + ctl + (b"\n" if len(ctl) % 2 else b""))
			f.write(_membru_ar("data.tar.gz", marime_date))
			with open(cale_date, "rb") as sursa:
				shutil.copyfileobj(sursa, f, 1024 * 1024)
			if marime_date % 2:
				f.write(b"\n")
			f.flush()
			os.fsync(f.fileno())
		os.remove(cale_date)
		if os.path.getsize(cale_ipk) > MAX_ARHIVA:
			raise IOError("pachet prea mare")
		_jurnal("pachetul extensiei %s refacut din fisierele instalate (%d fisiere, %d KiB)" % (nume, len(membri),
			os.path.getsize(cale_ipk) // 1024))
		return cale_ipk
	except Exception as eroare:
		_jurnal("pachetul extensiei %s nu s-a putut reface: %s" % (nume, eroare.__class__.__name__))
		for cale in (cale_ipk, (cale_ipk or "") + ".date"):
			if cale:
				try:
					os.remove(cale)
				except OSError:
					pass
		return None


def _scoate_refacute(meta, surse, punct):
	"""Scoate din inventarul pluginurilor pachetele refacute (cele din dosar_ipk_refacute); le trece la "sarite".
	Intoarce cate a scos."""
	dosar = os.path.normcase(os.path.abspath(dosar_ipk_refacute(punct)))
	scoase = 0
	for rel, sursa in list(surse.items()):
		if rel.startswith("hds-ipk/") and isinstance(sursa, str) and \
				os.path.normcase(os.path.dirname(os.path.abspath(sursa))) == dosar:
			del surse[rel]
			scoase += 1
			for p in meta:
				if p.get("ipk") == rel:
					p["ipk"] = None
					p["sarite"] = p.get("sarite", 0) + 1
	return scoase


def _date_pluginuri(rad, nume_pluginuri, punct, reface_pachete=False):
	"""Inventar fara continut: lista opkg, configurari, fisiere create ulterior, ipk ramas. Cu reface_pachete (copia
	dinaintea unei imagini noi), un plugin fara .ipk gasit si care nu e in listele feedurilor primeste pachetul refacut
	(_ipk_refacut). Toate .ipk-urile impreuna raman sub BUGET_IPK; cele peste se trec la "sarite"."""
	meta, surse = [], {}
	total = 0
	total_ipk = 0
	in_feeduri = set()
	# o singura citire a status si o singura parcurgere a locurilor .ipk pe copie (ASI7, _index_ipk)
	strofe = _strofe_status(rad) if nume_pluginuri else {}
	index_ipk = None
	if reface_pachete and nume_pluginuri:
		try:
			in_feeduri = set(_reinstalare()._in_liste(rad))
		except Exception as eroare:
			_jurnal("listele feedurilor: %s" % eroare.__class__.__name__)
	for nume in nume_pluginuri:
		# 0.7.7 (asistenta 321045, TODO 15.11 17:52): o greseala la o singura extensie (un fisier sters chiar atunci, o
		# lista opkg stricata, un .ipk necitit) nu mai opreste toata copia ("inventarul pluginurilor: OSError" si copia
		# de la intrarea echipei lipsea): extensia ramane in inventar fara fisiere (se pune din nou din feed), ce adunase
		# ea se scoate, iar jurnalul spune eroarea intreaga, cu fisierul
		inainte = (total, total_ipk, set(surse))
		try:
			lista = _c(rad, "var/lib/opkg/info/%s.list" % nume)
			livrate = set(_lista_opkg(lista))
			config = _configurari_plugin(rad, nume)
			candidati = set(config)
			radacini = set(filter(None, (_radacina_plugin(p) for p in livrate)))
			for rel in sorted(radacini):
				cale = _c(rad, rel)
				if not _fara_legaturi(rad, rel) or not os.path.isdir(cale):
					continue
				for d, sub, fisiere in os.walk(cale, followlinks=False):
					sub[:] = sorted(n for n in sub if n != "__pycache__" and not _nume_de_modul(n)
						and not os.path.islink(os.path.join(d, n)))
					for f in sorted(fisiere):
						r = os.path.relpath(os.path.join(d, f), rad).replace("\\", "/")
						if r not in livrate and _cale_plugin(r):
							candidati.add(r)
					if len(candidati) > MAX_MEMBRI:
						break
				if len(candidati) > MAX_MEMBRI:
					break
			intrare = {"nume": nume, "fisiere": [], "ipk": None, "fara_lista": not bool(livrate), "sarite": 0}
			if len(candidati) > MAX_MEMBRI:
				# 14.11.2026 (asistenta 423813, IPTVPlayer): o extensie care si-a scris singura mii de fisiere nu mai opreste
				# toata copia; fisierele ei se sar (mesajul "fisiere sarite"), iar extensia ramane in lista de pus din nou
				_jurnal("extensia %s: peste %d fisiere scrise dupa instalare; copia le sare" % (nume, MAX_MEMBRI))
				intrare["sarite"] = len(candidati)
				candidati = set()
			for rel in sorted(candidati):
				cale = _c(rad, rel)
				if not _fara_legaturi(rad, rel):
					continue
				try:
					st = os.lstat(cale)
				except OSError:
					continue
				if not stat.S_ISREG(st.st_mode):
					continue
				if st.st_size > MAX_FISIER_PLUGIN or total + st.st_size > MAX_DECOMPRIMAT - MAX_DESCRIERE \
						or len(surse) >= MAX_MEMBRI - 2:
					intrare["sarite"] += 1
					continue
				if config.get(rel) and _md5(cale) == config[rel]:
					continue
				intrare["fisiere"].append(rel)
				if rel not in surse:
					surse[rel] = cale
					total += st.st_size
			if index_ipk is None:
				index_ipk = _index_ipk(rad, punct)
			ipk = _ipk_plugin(rad, nume, punct, index_ipk, strofe)
			refacut = False
			if not ipk and reface_pachete and nume not in in_feeduri and not intrare["fara_lista"]:
				ipk = _ipk_refacut(rad, nume, dosar_ipk_refacute(punct))
				refacut = bool(ipk)
			if ipk:
				rel = "hds-ipk/" + os.path.basename(ipk)
				marime = os.path.getsize(ipk)
				# BUGET_IPK numai cand se refac pachete: o copie de mana sau zilnica ramane cum era
				if total + marime <= MAX_DECOMPRIMAT - MAX_DESCRIERE and len(surse) < MAX_MEMBRI - 2 and \
						(not reface_pachete or total_ipk + marime <= BUGET_IPK):
					intrare["ipk"] = rel
					surse[rel] = ipk
					total += marime
					total_ipk += marime
				else:
					intrare["sarite"] += 1
					if refacut:
						_jurnal("pachetul refacut al extensiei %s nu mai incape in copie" % nume)
						try:
							os.remove(ipk)
						except OSError:
							pass
		except Exception as eroare:
			total, total_ipk, chei = inainte
			for rel in [r for r in surse if r not in chei]:
				del surse[rel]
			_jurnal("extensia %s: %s; copia merge fara fisierele ei" % (nume, textEroare(eroare)))
			intrare = {"nume": nume, "fisiere": [], "ipk": None, "fara_lista": False, "sarite": 0}
		meta.append(intrare)
	return meta, surse


def textEroare(eroare):
	"""Eroarea intreaga pentru jurnal: numele ei si textul (la OSError si fisierul), nu numai "OSError" (asistenta
	321045, 15.11.2026: jurnalul spunea numai clasa si nu se putea afla ce fisier)."""
	try:
		text = str(eroare)
	except Exception:
		text = ""
	return "%s: %s" % (eroare.__class__.__name__, text) if text else eroare.__class__.__name__


class LimitaCopie(IOError):
	"""O limita a copiei, fara errno (str = motivul, pentru jurnal; textMotiv da textul pentru om). Pana pe 14.11.2026
	erau IOError simple: omul vedea numai "(OSError)" (asistenta 423813)."""


def textMotiv(eroare):
	"""Motivul unei erori de scriere a copiei, pentru om: textul limitei, strerror, altfel numele erorii."""
	motiv = str(eroare) if isinstance(eroare, LimitaCopie) else ""
	if motiv in ("inventar prea mare", "arhiva prea mare", "limitele arhivei pluginurilor"):
		return _("pluginurile au prea multe fișiere pentru copie")
	if motiv == "fisier schimbat in timpul copiei":
		return _("un fișier s-a schimbat în timpul copiei")
	if motiv == "fisier prea mare":
		return _("un fișier e prea mare pentru copie")
	return getattr(eroare, "strerror", None) or motiv or eroare.__class__.__name__


def _scrie_pluginuri(cale, meta, surse):
	if not meta:
		return
	date = json.dumps({"format": 1, "pluginuri": meta}, ensure_ascii=True).encode("ascii")
	if len(date) > MAX_DESCRIERE:
		# limita citirii (_permis_pluginuri, si pe imaginile mai vechi): nu se mareste, se scot fisiere (_scoate_cel_mai_mare)
		raise LimitaCopie("inventar prea mare")
	f, tf = _deschide_tar_scriere(cale)
	try:
		_adauga_date(tf, META_PLUGINURI, date, 0o600)
		for rel, sursa in sorted(surse.items()):
			limita = MAX_ARHIVA if rel.startswith("hds-ipk/") else MAX_FISIER_PLUGIN
			st = os.lstat(sursa)
			if not stat.S_ISREG(st.st_mode) or st.st_size > limita:
				raise LimitaCopie("fisier schimbat in timpul copiei")
			_adauga_fisier(tf, sursa, rel, st, limita)
	finally:
		_inchide_tar_scriere(f, tf)
	if os.path.getsize(cale) > MAX_ARHIVA:
		raise LimitaCopie("arhiva prea mare")
	if _parcurge(cale, _permis_pluginuri):
		raise LimitaCopie("limitele arhivei pluginurilor")


def _scoate_cel_mai_mare(meta, surse):
	"""Arhiva pluginurilor trece de o limita: scoate fisierele extensiei cu cele mai multe fisiere (sau, cand nu mai are
	nimeni fisiere, pachetul .ipk cel mai mare). Extensia ramane in inventar si in randul pluginuri= (se pune din nou din
	feed), iar fisierele scoase se numara la "sarite". Intoarce numele ei, sau None cand nu mai e nimic de scos."""
	cu_fisiere = [p for p in meta if p.get("fisiere")]
	if cu_fisiere:
		p = max(cu_fisiere, key=lambda x: len(x["fisiere"]))
		folosite = set(r for q in meta if q is not p for r in (q.get("fisiere") or ()))
		for rel in p["fisiere"]:
			if rel not in folosite:
				surse.pop(rel, None)
		p["sarite"] = p.get("sarite", 0) + len(p["fisiere"])
		p["fisiere"] = []
		return p["nume"]

	def marime(p):
		try:
			return os.path.getsize(surse[p["ipk"]])
		except (OSError, TypeError):
			return 0
	cu_ipk = [p for p in meta if p.get("ipk") and p["ipk"] in surse]
	if cu_ipk:
		p = max(cu_ipk, key=marime)
		surse.pop(p["ipk"], None)
		p["ipk"] = None
		p["sarite"] = p.get("sarite", 0) + 1
		return p["nume"]
	return None


def _permis_pluginuri(nume, m):
	if not m.isreg():
		return False
	if nume == META_PLUGINURI:
		return m.size <= MAX_DESCRIERE
	if re.match(r"^hds-ipk/enigma2-plugin-[a-z0-9+.-]+_[A-Za-z0-9.+_~-]+\.ipk$", nume):
		return m.size <= MAX_ARHIVA
	return _cale_plugin(nume) and m.size <= MAX_FISIER_PLUGIN


def _citeste_pluginuri(cale, nume_pluginuri=None):
	if os.path.islink(cale) or os.path.getsize(cale) > MAX_ARHIVA:
		return None, None, Nota.N_("Arhiva pluginurilor e prea mare sau nu e un fișier obișnuit.")
	membri, eroare = _citeste_arhiva(cale, _permis_pluginuri, MAX_DECOMPRIMAT)
	if membri is None:
		return None, None, eroare
	try:
		date = dict((n, (m, d)) for n, m, d in membri)
		if len(date) != len(membri):
			raise ValueError()
		meta = json.loads(date[META_PLUGINURI][1].decode("ascii"))
		if meta.get("format") != 1 or not isinstance(meta.get("pluginuri"), list) or len(meta["pluginuri"]) > 200:
			raise ValueError()
		vazute, folosite = set(), {META_PLUGINURI}
		for p in meta["pluginuri"]:
			n = p["nume"]
			if not isinstance(n, str) or not n.startswith("enigma2-plugin-") or not TIPAR_PACHET.fullmatch(n) or _nume_de_modul(n) or n in vazute \
					or (nume_pluginuri is not None and n not in nume_pluginuri):
				raise ValueError()
			vazute.add(n)
			if not isinstance(p["fisiere"], list) or len(p["fisiere"]) != len(set(p["fisiere"])):
				raise ValueError()
			for rel in p["fisiere"]:
				if not isinstance(rel, str) or not _cale_plugin(rel) or rel not in date:
					raise ValueError()
				folosite.add(rel)
			ipk = p.get("ipk")
			if ipk is not None:
				if not isinstance(ipk, str) or not ipk.startswith("hds-ipk/" + n + "_") or ipk not in date:
					raise ValueError()
				folosite.add(ipk)
		if folosite != set(date):
			raise ValueError()
		return meta["pluginuri"], date, None
	except (ValueError, KeyError, TypeError, AttributeError, UnicodeError):
		return None, None, Nota.N_("Lista datelor pluginurilor nu e bună.")


def pregateste_pluginuri(dosar, rad, baza_alta=False):
	tinta = os.path.join(dosar_restaurare(rad), ARH_PLUGINURI)
	os.makedirs(os.path.dirname(tinta), exist_ok=True)
	semn = os.path.join(dosar_restaurare(rad), SEMN_PLUGINURI_ALTA_BAZA)
	if baza_alta:
		_scrie_atomic(semn, b"1\n", 0o600)
	elif os.path.exists(semn):
		os.remove(semn)
	sursa = os.path.join(dosar, ARH_PLUGINURI)
	if os.path.isfile(sursa):
		date = _citeste_mic(sursa, MAX_ARHIVA + 1)
		if date is None or len(date) > MAX_ARHIVA:
			raise IOError("arhiva pluginurilor")
		_scrie_atomic(tinta, date, 0o600)
	elif os.path.exists(tinta):
		os.remove(tinta)


def pluginuri_de_pe_alta_baza(rad=None):
	"""True cand datele pluginurilor de pus sunt dintr-o copie de pe alta baza a imaginii (semnul lui pregateste_pluginuri)."""
	return os.path.isfile(os.path.join(dosar_restaurare(rad), SEMN_PLUGINURI_ALTA_BAZA))


def _modul_vecin(nume):
	"""Un modul din Components, si cand fisierul ruleaza ca program (enigma2.sh: python3 HdsCopieSetari.py pornire)."""
	try:
		return __import__("Components." + nume, fromlist=[nume])
	except ImportError:
		pass
	try:
		return __import__(nume)
	except ImportError:
		return None


def _modul_alt_python():
	return _modul_vecin("HdsAltPython")


def fisier_de_sarit(date, baza_alta):
	"""De ce un fisier din datele unui plugin nu se pune inapoi, sau "" (se pune): un program sau o biblioteca (ELF)
	dintr-o copie de pe alta baza a imaginii (facut pentru alte biblioteci, ca modulele de acces), ori unul legat de alt
	Python decat al imaginii (un modul .so pentru Python 3.7 face enigma2 sa cada, raportul 919342)."""
	if date[:4] != b"\x7fELF":
		return ""
	if baza_alta:
		return "alta baza"
	A = _modul_alt_python()
	try:
		v = A.altPythonOcteti(date) if A is not None else None
	except Exception:
		v = None
	return ("Python %s" % v) if v else ""


def ipk_de_sarit(cale, baza_alta):
	"""De ce .ipk-ul salvat in copie nu se instaleaza, sau "": are un modul .so legat de alt Python, ori (copie de pe
	alta baza) programe sau biblioteci facute pentru baza aceea. Un .ipk care nu se poate citi trece, ca inainte."""
	HdsPython2 = _modul_vecin("HdsPython2")
	if HdsPython2 is None:
		return ""
	try:
		v = HdsPython2.din_ipk(cale, cu_control=False)
	except Exception:
		return ""
	if getattr(v, "altpy", None):
		return "Python %s in %s" % (v.altpy[1], v.altpy[0])
	if baza_alta and getattr(v, "nativ", ""):
		return "alta baza, %s" % v.nativ
	return ""


def ipk_din_copie(rad, nume):
	cale = os.path.join(dosar_restaurare(rad), ARH_PLUGINURI)
	if not os.path.isfile(cale):
		return None
	meta, date, eroare = _citeste_pluginuri(cale)
	if eroare:
		raise IOError("arhiva pluginurilor")
	for p in meta:
		if p["nume"] == nume and p.get("ipk"):
			d = os.path.join(dosar_restaurare(rad), "ipk-pluginuri")
			os.makedirs(d, mode=0o700, exist_ok=True)
			tinta = os.path.join(d, os.path.basename(p["ipk"]))
			_scrie_atomic(tinta, date[p["ipk"]][1], 0o600)
			motiv = ipk_de_sarit(tinta, pluginuri_de_pe_alta_baza(rad))
			if motiv:
				_jurnal("pachetul salvat al extensiei %s nu se instaleaza (%s)" % (nume, motiv))
				try:
					os.remove(tinta)
				except OSError:
					pass
				return None
			return tinta
	return None


def pune_date_plugin(rad, nume):
	cale = os.path.join(dosar_restaurare(rad), ARH_PLUGINURI)
	if not os.path.isfile(cale):
		return 0
	meta, date, eroare = _citeste_pluginuri(cale)
	if eroare:
		raise IOError("arhiva pluginurilor")
	fisiere = next((p["fisiere"] for p in meta if p["nume"] == nume), [])
	baza_alta = pluginuri_de_pe_alta_baza(rad)
	sarite, de_pus = {}, []
	for rel in fisiere:
		motiv = fisier_de_sarit(date[rel][1], baza_alta)
		if motiv:
			sarite[motiv] = sarite.get(motiv, 0) + 1
		else:
			de_pus.append(rel)
	if sarite:
		fisiere = de_pus
		_jurnal("datele extensiei %s: %d programe sau biblioteci nepuse (%s)" % (nume, sum(sarite.values()),
			", ".join("%s: %d" % m for m in sorted(sarite.items()))))
	# Toate tintele se verifica inainte de prima scriere.
	for rel in fisiere:
		if not _fara_legaturi(rad, rel) or not _fara_legaturi(rad, rel + ".hds-nou") or os.path.isdir(_c(rad, rel)):
			raise IOError("tinta pluginului")
	preg = _Pregatire()
	try:
		for rel in fisiere:
			m, continut = date[rel]
			preg.scrie(_c(rad, rel), continut, _mod_fisier(m, 0o600))
		return preg.muta()
	except Exception:
		preg.curata()
		raise


def fa_copia(punct, text_setari=None, fel="manuala", rad=None, acum=None, reface_pachete=False):
	"""Copia setarilor (_fa_copia). reface_pachete: copia facuta chiar inainte de scrierea unei imagini noi; pluginurile
	puse de om din fisiere, care nu sunt in feeduri, primesc pachetul refacut (FA_COPIA_REFACE_PACHETE). Dosarul de lucru
	al pachetelor refacute se sterge la sfarsit, si dupa o eroare."""
	try:
		return _fa_copia(punct, text_setari, fel, rad, acum, reface_pachete)
	finally:
		# si pachetele refacute ale dependintelor modulelor (_ipk_dependinte), la orice copie
		shutil.rmtree(dosar_ipk_refacute(punct), ignore_errors=True)


def _fa_copia(punct, text_setari=None, fel="manuala", rad=None, acum=None, reface_pachete=False):
	"""Copia setarilor pe mediul montat in `punct`. `text_setari`: settings de acum (config.pickle() pe firul enigma2);
	fara el, fisierul de pe disc. Intoarce {"ok", "mesaje", "cale", "nume", "marime", "are"}. Ruleaza pe un fir
	separat (stickul poate fi lent); pe receptor nu scrie nimic."""
	rad = radacina(rad)
	acum = int(time.time() if acum is None else acum)
	mesaje = []
	rez = {"ok": False, "mesaje": mesaje, "cale": None, "nume": None, "marime": 0, "are": []}
	if not os.path.isdir(punct):
		mesaje.append(_("Mediul ales nu mai este montat."))
		return rez
	try:
		parola = _parola_locala_de_pe_disc(rad)
	except (ValueError, UnicodeError):
		mesaje.append(_("Parola din rețeaua de acasă nu s-a putut copia. Pune parola din nou, apoi fă copia."))
		return rez
	dosar_copii = os.path.join(punct, *DOSAR_PE_MEDIU.split("/"))
	fisiere = _fisiere_setari(rad)
	module = module_acces(rad)
	_ipk_dependinte(rad, module, punct)
	chei_module = fisiere_chei_module(rad)
	pluginuri = _pluginuri_de_pus(rad, module)
	lista_pachete = _lista_pachete(rad, pluginuri, module, acum)
	try:
		from Components.HdsPluginPolicy import snapshot, option
	except ImportError:
		from HdsPluginPolicy import snapshot, option
	pluginuri_exacte = None
	if option("hds_pluginuri_exacte", rad):
		try:
			pluginuri_exacte = snapshot(rad, _reinstalare().instalate(rad))
		except Exception as error:
			_jurnal("exact plugin snapshot: %s" % error)
			mesaje.append(_("The exact plugin selection could not be saved. The backup was not created."))
			return rez
	try:
		meta_pluginuri, surse_pluginuri = _date_pluginuri(rad, pluginuri, punct, reface_pachete)
	except Exception as eroare:
		_jurnal("inventarul pluginurilor: %s" % textEroare(eroare))
		mesaje.append(_("Datele pluginurilor nu s-au putut copia. Încearcă din nou."))
		return rez
	necesar = REZERVA_SPATIU
	marimi = [cale for cale, _n, este_dosar in fisiere if not este_dosar]
	marimi.extend(surse_pluginuri.values())
	for p in module["pachete"]:
		marimi.extend(_c(rad, rel) for rel in p["fisiere"])
		if p["ipk"]:
			marimi.append(p["ipk"])
	marimi.extend(_c(rad, rel) for rel in chei_module)
	for cale in marimi:
		try:
			necesar += os.path.getsize(cale)
		except OSError:
			pass
	liber = _spatiu_liber(punct)
	if liber is not None and liber < necesar:
		mesaje.append(_("Pe mediul ales nu e destul loc (trebuie cam %d MB).") % (necesar // (1024 * 1024) + 1))
		return rez
	model = model_aici(rad)
	amprenta = amprenta_aici(rad)
	imagine, versiune = versiune_imagine(rad)
	try:
		os.makedirs(dosar_copii, exist_ok=True)
	except OSError as eroare:
		mesaje.append(_("Dosarul copiilor nu s-a putut face pe mediu (%s).") % (eroare.strerror or eroare))
		return rez
	nume = _nume_copie(dosar_copii, acum, model)
	part = os.path.join(dosar_copii, "." + nume + ".part")
	are = []
	md5 = []
	try:
		os.makedirs(part)
		# canalele, listele, fisierele hds si settings fara jeton
		if text_setari is None:
			text_setari = _text_settings_de_pe_disc(rad)
		profil_tester = _profil_tester_de_pe_disc(rad, text_setari)
		if profil_tester is not None:
			_scrie_atomic(os.path.join(part, FIS_PROFIL_TESTER),
				json.dumps(profil_tester, ensure_ascii=True).encode("ascii"), 0o600)
		cale = os.path.join(part, ARH_SETARI)
		f, tf = _deschide_tar_scriere(cale)
		nr = 0
		try:
			for c, n, este_dosar in fisiere:
				if este_dosar:
					_adauga_dosar(tf, n, os.lstat(c))
				else:
					_adauga_fisier(tf, c, n)
					nr += 1
			if text_setari is not None:
				if not any(n == "etc/enigma2" for _c2, n, _d in fisiere):
					_adauga_dosar(tf, "etc/enigma2")
				_adauga_date(tf, SETTINGS_COPIE, text_settings_fara_token(text_setari).encode("utf-8", "surrogateescape"),
					0o600)
			if lista_pachete:
				if text_setari is None and not any(n == "etc/enigma2" for _c2, n, _d in fisiere):
					_adauga_dosar(tf, "etc/enigma2")
				_adauga_date(tf, PACHETE_COPIE, lista_pachete, 0o644)
		finally:
			_inchide_tar_scriere(f, tf)
		are.append("setari")
		lamedb = _c(rad, "etc/enigma2/lamedb")
		if os.path.isfile(lamedb):
			from_lamedb = _citeste_mic(lamedb, 64) or b""
			if not from_lamedb.startswith(ANTET_LAMEDB.encode("ascii")):
				mesaje.append(_("Lista de canale de acum nu are forma obișnuită; a intrat în copie așa cum e."))
		# reteaua si Wi-Fi: numai fisierele obisnuite, negoale
		retea = [rel for rel in FISIERE_RETEA if os.path.isfile(_c(rad, rel)) and not os.path.islink(_c(rad, rel))
			and os.path.getsize(_c(rad, rel)) > 0]
		if retea:
			f, tf = _deschide_tar_scriere(os.path.join(part, ARH_RETEA))
			try:
				for rel in retea:
					_adauga_fisier(tf, _c(rad, rel), rel)
			finally:
				_inchide_tar_scriere(f, tf)
			are.append("retea")
		# machine-id: 32 de semne hex mici si un rand nou
		mid = _citeste_mic(_c(rad, "etc/machine-id"), 64)
		if mid is not None and re.match(rb"^[0-9a-f]{32}\n$", mid):
			_scrie_atomic(os.path.join(part, FIS_MASINA), mid)
			are.append("masina")
		chei = _citeste_mic(_c(rad, "home/root/.ssh/authorized_keys"), MAX_CHEI + 1)
		if chei and len(chei) <= MAX_CHEI and chei_bune(chei):
			_scrie_atomic(os.path.join(part, FIS_CHEI), chei)
			are.append("chei")
		if _scrie_chei_gazda(rad, os.path.join(part, ARH_CHEI_GAZDA)) and "chei" not in are:
			are.append("chei")
		if _scrie_ciplus(rad, os.path.join(part, ARH_CIPLUS)):
			are.append("ciplus")
		nr_acces, nr_pachete = _scrie_acces(rad, os.path.join(part, ARH_ACCES), module)
		if nr_acces:
			are.append("acces")
		elif os.path.exists(os.path.join(part, ARH_ACCES)):
			os.remove(os.path.join(part, ARH_ACCES))
		# cheile din /usr/keys si /var/keys tin de modulele de acces: pe ecran apar sub acelasi rand al modulelor
		if _scrie_chei_module(rad, os.path.join(part, ARH_CHEI_MODULE), chei_module) and "acces" not in are:
			are.append("acces")
		while True:
			try:
				_scrie_pluginuri(os.path.join(part, ARH_PLUGINURI), meta_pluginuri, surse_pluginuri)
				break
			except Exception as eroare:
				# 0.7.4: cu pachetele refacute arhiva pluginurilor a trecut de limite; fara ele copia iese cum ar fi iesit
				# inainte (o copie cazuta ar opri scrierea imaginii)
				if _scoate_refacute(meta_pluginuri, surse_pluginuri, punct):
					_jurnal("arhiva pluginurilor (%s) prea mare cu pachetele refacute; o scriu fara ele" % eroare)
					continue
				# 14.11.2026 (asistenta 423813): o extensie cu mii de fisiere (IPTVPlayer) trecea de limita inventarului si
				# toata copia cadea cu "OSError"; acum iese fara fisierele ei (mesajul "fisiere sarite" de mai jos)
				nume_scos = _scoate_cel_mai_mare(meta_pluginuri, surse_pluginuri) \
					if isinstance(eroare, LimitaCopie) else None
				if not nume_scos:
					raise
				_jurnal("arhiva pluginurilor: %s; o scriu fara fisierele extensiei %s" % (eroare, nume_scos))
		if meta_pluginuri:
			are.append("pluginuri")
			for p in meta_pluginuri:
				if p["fara_lista"]:
					mesaje.append(_("%s: lipsesc informațiile extensiei; s-au copiat doar configurările declarate.")
						% _reinstalare()._scurt(p["nume"]))
				if p["sarite"]:
					mesaje.append(_("%s: %d fișiere depășesc limitele copiei și au fost sărite.")
						% (_reinstalare()._scurt(p["nume"]), p["sarite"]))
		# setarile omului din afara /etc/enigma2
		if parola is not None:
			_scrie_atomic(os.path.join(part, FIS_PAROLA), json.dumps(parola, ensure_ascii=True,
				sort_keys=True).encode("ascii"), 0o600)
		sistem = stare_sistem(rad)
		from Components import HdsLimbaRestaurare
		sistem["limba"] = HdsLimbaRestaurare.stare(rad, text_setari)
		if sistem:
			_scrie_atomic(os.path.join(part, FIS_SISTEM), json.dumps(sistem, ensure_ascii=True, sort_keys=True,
				indent=1).encode("ascii"))
			are.append("sistem")
		for n in FISIERE_COPIE:
			if os.path.isfile(os.path.join(part, n)):
				md5.append((n, _md5(os.path.join(part, n))))
		randuri = [
			"# Copia setarilor receptorului HD Satelit. Are parolele Wi-Fi si setarile modulelor de acces conditionat:",
			"# tine stickul la tine.",
			"format=%d" % FORMAT,
			"data=%d" % acum,
			"data_text=%s" % _data_text(acum),
			"fel=%s" % ("automata" if fel == "automata" else "manuala"),
			"model=%s" % model,
			"amprenta=%s" % amprenta,
			"imagine=%s" % imagine,
			"versiune=%s" % versiune,
			"are=%s" % ",".join(are),
			"pachete_acces=%d" % nr_pachete,
			# pluginurile puse de om, ca dupa o imagine noua sa fie puse din nou din feeduri (Components/HdsReinstalare.py)
			"pluginuri=%s" % ",".join(pluginuri),
		]
		if pluginuri_exacte is not None:
			randuri.append("pluginuri_exacte=" + ",".join(pluginuri_exacte))
		randuri += ["md5 %s %s" % (n, h) for n, h in md5]
		_scrie_atomic(os.path.join(part, DESCRIERE), ("\n".join(randuri) + "\n").encode("ascii", "replace"))
		_sincronizeaza()
		final = os.path.join(dosar_copii, nume)
		os.rename(part, final)
		_sincronizeaza()
	except Exception as eroare:
		shutil.rmtree(part, ignore_errors=True)
		# motivul intreg in jurnal (limita copiei sau errno cu fisierul), nu numai numele erorii (asistenta 423813)
		_jurnal("copia: %s: %s" % (eroare.__class__.__name__, str(eroare)[:300]))
		mesaje.append(_("Copia nu s-a putut scrie pe mediu (%s). Pe receptor nu s-a schimbat nimic.")
			% textMotiv(eroare))
		return rez
	marime = 0
	for n, _h in md5:
		try:
			marime += os.path.getsize(os.path.join(final, n))
		except OSError:
			pass
	rez.update(ok=True, cale=final, nume=nume, marime=marime, are=are)
	mesaje.insert(0, _("Copia e gata: %s.") % _data_text(acum))
	return rez


def _scrie_chei_gazda(rad, cale):
	"""Arhiva cheilor gazdei SSH: numai fisierele obisnuite care exista, nu sunt goale si au cel mult MAX_CHEIE_GAZDA
	(fara legaturi), 0600 in arhiva. Intoarce cate chei au intrat; fara nicio cheie arhiva nu se scrie."""
	gasite = []
	for rel in CHEI_GAZDA:
		try:
			st = os.lstat(_c(rad, rel))
		except OSError:
			continue
		if stat.S_ISREG(st.st_mode) and 0 < st.st_size <= MAX_CHEIE_GAZDA:
			gasite.append((rel, st))
	if not gasite:
		return 0
	n = 0
	f, tf = _deschide_tar_scriere(cale)
	try:
		for rel, _st in gasite:
			with open(_c(rad, rel), "rb") as fc:
				date = fc.read(MAX_CHEIE_GAZDA + 1)
			if date and len(date) <= MAX_CHEIE_GAZDA:
				_adauga_date(tf, rel, date, 0o600)
				n += 1
	finally:
		_inchide_tar_scriere(f, tf)
	if not n:
		os.remove(cale)
	return n


def _permis_chei_gazda(nume, m):
	return m.isreg() and nume in CHEI_GAZDA and 0 < m.size <= MAX_CHEIE_GAZDA


def _scrie_ciplus(rad, cale):
	"""Arhiva certificatelor CI+ din /etc/ciplus: numai cele patru fisiere obisnuite (fara legaturi), negoale, de cel mult
	MAX_FISIER_CIPLUS, 0600 in arhiva. Intoarce cate au intrat; fara niciunul arhiva nu se scrie."""
	date_gasite = []
	for rel in FISIERE_CIPLUS:
		try:
			st = os.lstat(_c(rad, rel))
		except OSError:
			continue
		if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= MAX_FISIER_CIPLUS:
			continue
		try:
			with open(_c(rad, rel), "rb") as fc:
				date = fc.read(MAX_FISIER_CIPLUS + 1)
		except (IOError, OSError):
			continue
		if date and len(date) <= MAX_FISIER_CIPLUS:
			date_gasite.append((rel, date))
	if not date_gasite:
		return 0
	f, tf = _deschide_tar_scriere(cale)
	try:
		for rel, date in date_gasite:
			_adauga_date(tf, rel, date, 0o600)
	finally:
		_inchide_tar_scriere(f, tf)
	return len(date_gasite)


def _permis_ciplus(nume, m):
	return m.isreg() and nume in FISIERE_CIPLUS and 0 < m.size <= MAX_FISIER_CIPLUS


def _reporneste_ssh(rad):
	"""Dupa cheile gazdei puse la loc: dropbear pornise deja cu cheile proaspete ale imaginii; restartul il face sa le
	citeasca pe cele puse (sesiunile deschise raman: dropbear tine un proces pe legatura). Numai pe receptor."""
	script = "/etc/init.d/dropbear"
	if rad != "/" or not os.path.isfile(script):
		return False
	try:
		import subprocess
		subprocess.run([script, "restart"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
		return True
	except Exception as eroare:
		_jurnal("SSH: restartul lui dropbear: %s" % eroare.__class__.__name__)
		return False


# ---------------------------------------------------------------- cheile modulelor (chei-module.tar.gz)

def fisiere_chei_module(rad=None):
	"""Fisierele din DOSARE_CHEI_MODULE care intra in copie: [rel], numai fisiere obisnuite de cel mult MAX_FISIER_CHEI,
	fara legaturi; un dosar care e legatura sau are una pe drum se sare (fisierele lui intra prin dosarul adevarat).
	Continutul nu se citeste. Numai citire."""
	rad = radacina(rad)
	rez = []
	sarite = 0
	for rel_d in DOSARE_CHEI_MODULE:
		d = _c(rad, rel_d)
		if not _fara_legaturi(rad, rel_d) or not os.path.isdir(d):
			continue
		for dosar, dosare, fisiere in os.walk(d):
			dosare[:] = sorted(x for x in dosare if not os.path.islink(os.path.join(dosar, x)))
			rel_dosar = os.path.relpath(dosar, _c(rad, "")).replace("\\", "/")
			for n in sorted(fisiere):
				try:
					st = os.lstat(os.path.join(dosar, n))
				except OSError:
					continue
				if not stat.S_ISREG(st.st_mode):
					continue
				if st.st_size > MAX_FISIER_CHEI or len(rez) >= MAX_FISIERE_CHEI:
					sarite += 1
					continue
				rez.append(rel_dosar + "/" + n)
	if sarite:
		_jurnal("cheile modulelor: %d fisiere sarite (peste %d MiB sau peste %d fisiere)" % (sarite,
			MAX_FISIER_CHEI // (1024 * 1024), MAX_FISIERE_CHEI))
	return rez


def _scrie_chei_module(rad, cale, gasite=None):
	"""chei-module.tar.gz: fisierele `gasite` (implicit fisiere_chei_module), octet cu octet, cu drepturile lor. Intoarce
	cate au intrat; fara niciunul arhiva nu se scrie. Un fisier care nu se mai poate citi sau a crescut peste limita se
	sare."""
	if gasite is None:
		gasite = fisiere_chei_module(rad)
	if not gasite:
		return 0
	n = 0
	f, tf = _deschide_tar_scriere(cale)
	try:
		for rel in gasite:
			c = _c(rad, rel)
			try:
				st = os.lstat(c)
				if stat.S_ISREG(st.st_mode):
					_adauga_fisier(tf, c, rel, st, MAX_FISIER_CHEI)
					n += 1
			except (OSError, LimitaCopie) as eroare:
				_jurnal("cheile modulelor: un fisier sarit (%s)" % eroare.__class__.__name__)
	finally:
		_inchide_tar_scriere(f, tf)
	if not n:
		os.remove(cale)
	return n


def _permis_chei_module(nume, m):
	"""Locurile permise in chei-module.tar.gz: numai fisiere obisnuite (si dosarele lor) sub DOSARE_CHEI_MODULE."""
	if m.isdir():
		return nume in ("usr", "var") or any(nume == d or nume.startswith(d + "/") for d in DOSARE_CHEI_MODULE)
	return m.isreg() and m.size <= MAX_FISIER_CHEI and any(nume.startswith(d + "/") for d in DOSARE_CHEI_MODULE)


def _dosar_chei_bun(rad, rel):
	"""Dosarul fisierului `rel` din chei-module.tar.gz se poate scrie: fara legaturi pe drum, sau cu o legatura care duce
	tot intr-un dosar al cheilor sau in dosarul configurarii modulelor, sub aceeasi radacina si existent (o imagine cu
	/var/keys legat spre /usr/keys primeste cheile acolo, unde le cauta modulele)."""
	dosar = rel.rsplit("/", 1)[0]
	if _fara_legaturi(rad, dosar):
		return True
	try:
		baza = os.path.realpath(_c(rad, ""))
		real = os.path.realpath(_c(rad, dosar))
		if not os.path.isdir(real):
			return False
		rel_real = os.path.relpath(real, baza).replace("\\", "/")
	except (OSError, ValueError):
		return False
	if rel_real == ".." or rel_real.startswith("../"):
		return False
	locuri = DOSARE_CHEI_MODULE + (DOSAR_CONFIG_ACCES.rstrip("/"),)
	return any(rel_real == d or rel_real.startswith(d + "/") for d in locuri)


def _pune_chei_module(rad, membri):
	"""Cheile modulelor din copie puse la loc peste cele de acum, octet cu octet (ca etc/tuxbox/config), cu drepturile
	lor. Intoarce (puse, sarite); se sare un fisier al carui loc e o legatura sau un dosar, sau al carui dosar duce in
	afara locurilor cheilor (_dosar_chei_bun)."""
	pus = sarite = 0
	for nume, m, date in membri:
		if not m.isreg() or date is None:
			continue
		tinta = _c(rad, nume)
		if not _dosar_chei_bun(rad, nume) or os.path.islink(tinta) or os.path.isdir(tinta):
			sarite += 1
			continue
		d = os.path.dirname(tinta)
		if not os.path.isdir(d):
			os.makedirs(d)
		_scrie_atomic(tinta, date, _mod_fisier(m, 0o644))
		pus += 1
	return pus, sarite


def chei_bune(date):
	"""authorized_keys: text, fara cheie privata, fiecare rand negol o cheie publica (cu sau fara optiuni)."""
	try:
		text = date.decode("ascii")
	except UnicodeDecodeError:
		return False
	if "PRIVATE KEY" in text:
		return False
	randuri = [r for r in text.splitlines() if r.strip() and not r.lstrip().startswith("#")]
	if not randuri:
		return False
	tipar = re.compile(r"(^|\s)(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|"
		r"sk-ecdsa-sha2-nistp256@openssh\.com) [A-Za-z0-9+/]+=*")
	return all(tipar.search(r) for r in randuri)


# ---------------------------------------------------------------- setarile din afara /etc/enigma2 (sistem.json)

def _modul_imagine(nume):
	"""Un modul al imaginii (de ex. „Components.HdsPachete”) sau None. Modulele folosite aici nu importa enigma2 la
	incarcare: merg si din enigma2.sh, cand motorul ruleaza ca program."""
	try:
		return __import__(nume, fromlist=[nume.rsplit(".", 1)[-1]])
	except Exception as eroare:
		_jurnal("%s nu se poate incarca: %s" % (nume, eroare.__class__.__name__))
		return None


def fisier_surse_al_imaginii(nume):
	"""Numele unui fisier din etc/opkg scris de imagine (sau de opkg), nu de om: FISIERE_SURSE_IMAGINII si cele care incep
	cu hds."""
	return nume in FISIERE_SURSE_IMAGINII or nume.lower().startswith("hds")


def sursa_imaginii(adresa):
	"""Adresa unei surse a imaginii (GAZDE_IMAGINII si subdomeniile lor): pe acelea le pune imaginea noua singura."""
	m = TIPAR_ADRESA_SURSA.match(adresa or "")
	gazda = m.group(1).lower().rstrip(".") if m else ""
	return any(gazda == g or gazda.endswith("." + g) for g in GAZDE_IMAGINII)


def sursa_alta_buna(s):
	"""[tip, nume, adresa] are forma unei surse puse de om: src sau src/gz, numele si adresa dupa tipare (fara spatii,
	fara parola sau parametri in adresa), nu e o sursa a imaginii."""
	return (isinstance(s, list) and len(s) == 3 and all(isinstance(x, str) for x in s) and s[0] in ("src", "src/gz")
		and bool(TIPAR_NUME_SURSA.match(s[1])) and len(s[2]) <= 300 and bool(TIPAR_ADRESA_SURSA.match(s[2]))
		and not sursa_imaginii(s[2]))


def randuri_surse(text):
	"""[[tip, nume, adresa]] din textul unui fisier de surse opkg: numai randurile src / src/gz cu trei cuvinte care trec
	sursa_alta_buna; comentariile, optiunile (arch, option, dest) si randurile rele raman afara."""
	rez = []
	for rand in (text or "").splitlines():
		parti = rand.split()
		if len(parti) == 3 and sursa_alta_buna(parti):
			rez.append(parti)
	return rez


def _cai_ale_pachetelor(rad, cai):
	"""Care dintre caile `cai` (relative la radacina) sunt in lista vreunui pachet instalat (var/lib/opkg/info/*.list)."""
	cautate = set(cai)
	gasite = set()
	info = _c(rad, "var/lib/opkg/info")
	try:
		liste = sorted(n for n in os.listdir(info) if n.endswith(".list"))
	except OSError:
		return gasite
	for n in liste:
		for rel in _lista_opkg(os.path.join(info, n)):
			if rel in cautate:
				gasite.add(rel)
		if gasite == cautate:
			break
	return gasite


def surse_alte(rad=None):
	"""Sursele de pachete puse de om altfel decat din Extensii (vezi DOSAR_SURSE): [[fisier, [[tip, nume, adresa]]]], in
	ordinea numelor; cel mult MAX_FISIERE_SURSE fisiere si MAX_SURSE surse; [] cand nu e niciuna. Numai citire."""
	rad = radacina(rad)
	if not _fara_legaturi(rad, DOSAR_SURSE):
		return []
	dosar = _c(rad, DOSAR_SURSE)
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return []
	candidati = []
	for n in nume:
		cale = os.path.join(dosar, n)
		if TIPAR_FISIER_SURSE.match(n) and not fisier_surse_al_imaginii(n) and os.path.isfile(cale) \
				and not os.path.islink(cale):
			candidati.append(n)
	if not candidati:
		return []
	ale_pachetelor = _cai_ale_pachetelor(rad, [DOSAR_SURSE + "/" + n for n in candidati])
	rez = []
	total = 0
	for n in candidati:
		if DOSAR_SURSE + "/" + n in ale_pachetelor or len(rez) >= MAX_FISIERE_SURSE:
			continue
		date = _citeste_mic(os.path.join(dosar, n), 64 * 1024)
		randuri = randuri_surse(date.decode("utf-8", "replace") if date else "")[:MAX_SURSE - total]
		if randuri:
			rez.append([n, randuri])
			total += len(randuri)
	return rez


def pune_surse_alte(rad, alte):
	"""Pune la loc fisierele surselor puse altfel de om (sistem.json, surse_alte), cu acelasi nume, numai cand imaginea nu
	are fisierul (nici ca legatura) si numai sursele al caror nume si adresa nu sunt deja in etc/opkg (si nici mai sus in
	copie). Intoarce (fisiere puse, surse puse, surse sarite)."""
	P = _modul_imagine("Components.HdsPachete")
	toate = sum(len(r) for _f, r in alte)
	if P is None or not _fara_legaturi(rad, DOSAR_SURSE):
		return 0, 0, toate
	conf = P.citeste_configurarea(rad)
	nume_acum = set(n for n, _a in conf.surse)
	adrese_acum = set(a.rstrip("/") for _n, a in conf.surse)
	dosar = _c(rad, DOSAR_SURSE)
	fisiere = puse = 0
	for fisier, randuri in alte:
		tinta = os.path.join(dosar, fisier)
		if os.path.lexists(tinta):
			continue
		de_scris = []
		for tip, nume, adresa in randuri:
			if nume in nume_acum or adresa.rstrip("/") in adrese_acum:
				continue
			nume_acum.add(nume)
			adrese_acum.add(adresa.rstrip("/"))
			de_scris.append("%s %s %s" % (tip, nume, adresa))
		if not de_scris:
			continue
		os.makedirs(dosar, exist_ok=True)
		_scrie_atomic(tinta, ("\n".join([ANTET_SURSE_ALTE] + de_scris) + "\n").encode("ascii"), 0o644)
		fisiere += 1
		puse += len(de_scris)
	return fisiere, puse, toate - puse


def sursa_feed_imagine(adresa):
	"""Adresa unui feed pe care imaginea il pune singura, in fisierul ei: feedul actualizarilor
	(https://stb.hdsatelit.com/feed/<canal>/<baza>/<arh>, Components/HdsActualizari) si feedul pluginurilor externe, si cu
	adresa de pana in 0.7.7 si cu a bazelor 0.6.x (Components/HdsPluginuriExterne). Scrisa de mana in Surse si adusa dintr-o
	copie de pe alta baza, o asemenea sursa ar tine actualizarea din meniu si Extensii pe pachetele altei baze."""
	A = _modul_imagine("Components.HdsActualizari")
	tipar = getattr(A, "_ADRESA_FEED", None)
	if tipar is not None and tipar.match(adresa or ""):
		return True
	E = _modul_imagine("Components.HdsPluginuriExterne")
	return E is not None and bool(E.e_feed_extern(adresa) or E.e_feed_extern_vechi(adresa))


def pune_surse_pachete(rad, din_copie):
	"""Pune sursele adaugate de om din Extensii (sistem.json, surse_pachete) PESTE cele de acum (vezi FIS_SURSE): cele de
	acum raman toate, in ordinea lor; din copie se adauga dupa ele numai sursele al caror nume si adresa nu sunt deja in
	vreun fisier din etc/opkg (opkg nu primeste doua surse cu acelasi nume) si care nu sunt un feed al imaginii
	(sursa_feed_imagine), cel mult MAX_SURSE in total. Fara nimic de adaugat, fisierul nu se scrie.
	Intoarce (puse, sarite) sau None cand fisierul nu s-a putut scrie."""
	P = _modul_imagine("Components.HdsPachete")
	if P is None:
		return None
	acum = list(P.citeste_surse_utilizator(rad))
	conf = P.citeste_configurarea(rad)
	nume_acum = set(n for n, _a in conf.surse)
	adrese_acum = set(a.rstrip("/") for _n, a in conf.surse)
	noi = []
	for nume, adresa in din_copie:
		if nume in nume_acum or adresa.rstrip("/") in adrese_acum or len(acum) + len(noi) >= MAX_SURSE \
				or sursa_feed_imagine(adresa):
			continue
		nume_acum.add(nume)
		adrese_acum.add(adresa.rstrip("/"))
		noi.append((nume, adresa))
	if noi and P.scrie_surse_utilizator(acum + noi, rad) is not None:
		return None
	return len(noi), len(din_copie) - len(noi)


def stare_sistem(rad=None):
	"""Setarile omului din afara /etc/enigma2, pentru sistem.json; {} cand nu e nimic de pus. Numai citire.
	  ssh_fara_parola, ftp_fara_parola: cand fisierul regulii exista, True = o regula - (fara parola in casa);
	  surse_pachete     [[nume, adresa]]: sursele adaugate de om, numai randurile care trec verificarea
						(citeste_surse_utilizator din Components/HdsPachete.py: fara spatii, fara parole in adresa);
	  surse_alte        [[fisier, [[tip, nume, adresa]]]]: sursele puse de om altfel decat din Extensii (surse_alte);
	  poarta_implicita  interfata din /etc/default_gw, octet cu octet (Screens/NetworkSetup.py o scrie fara rand nou)."""
	rad = radacina(rad)
	rez = {}
	for nume, cale in (("ssh_fara_parola", FIS_REGULA_SSH), ("ftp_fara_parola", FIS_REGULA_FTP)):
		regula = _citeste_mic(_c(rad, cale), 64 * 1024)
		if regula is not None and not os.path.islink(_c(rad, cale)):
			rez[nume] = any(r.startswith("-") for r in regula.decode("utf-8", "replace").splitlines())
	if os.path.isfile(_c(rad, FIS_SURSE)):
		pachete = _modul_imagine("Components.HdsPachete")
		if pachete is not None:
			surse = [[n, a] for n, a in pachete.citeste_surse_utilizator(rad)][:MAX_SURSE]
			if surse:
				rez["surse_pachete"] = surse
	alte = surse_alte(rad)
	if alte:
		rez["surse_alte"] = alte
	poarta = _citeste_mic(_c(rad, FIS_POARTA), 64)
	if poarta is not None:
		text = poarta.decode("ascii", "replace")
		if TIPAR_INTERFATA.match(text):
			rez["poarta_implicita"] = text
	return rez


def _sistem_din_copie(dosar):
	"""(stare, None) din sistem.json, fiecare valoare verificata din nou ca la citirea de pe receptor; (None, motiv)
	cand fisierul nu e bun. Cheile necunoscute (de la o versiune mai noua) se lasa deoparte."""
	date = _citeste_mic(os.path.join(dosar, FIS_SISTEM), MAX_SISTEM + 1)
	if not date or len(date) > MAX_SISTEM:
		return None, "lipseste sau e prea mare"
	try:
		d = json.loads(date.decode("ascii"))
	except (ValueError, UnicodeDecodeError):
		return None, "nu e JSON"
	if not isinstance(d, dict):
		return None, "nu e un obiect JSON"
	rez = {}
	if "limba" in d:
		try:
			from Components import HdsLimbaRestaurare
			rez["limba"] = HdsLimbaRestaurare.verifica(d["limba"])
		except (ValueError, ImportError):
			return None, "limba si pachetele ei nu au o forma buna"
	for nume in ("ssh_fara_parola", "ftp_fara_parola"):
		if nume in d:
			if not isinstance(d[nume], bool):
				return None, "%s nu e da / nu" % nume
			rez[nume] = d[nume]
	if "poarta_implicita" in d:
		if not isinstance(d["poarta_implicita"], str) or not TIPAR_INTERFATA.match(d["poarta_implicita"]):
			return None, "interfata implicita nu are forma unui nume de interfata"
		rez["poarta_implicita"] = d["poarta_implicita"]
	if "surse_pachete" in d:
		surse = d["surse_pachete"]
		if not isinstance(surse, list) or len(surse) > MAX_SURSE:
			return None, "sursele de pachete nu sunt o lista buna"
		pachete = _modul_imagine("Components.HdsPachete")
		if pachete is not None:
			vazute = []
			for s in surse:
				if (not isinstance(s, list) or len(s) != 2 or not all(isinstance(x, str) for x in s)
						or pachete.verifica_sursa(s[0], s[1], vazute) is not None):
					return None, "o sursa de pachete nu trece verificarea"
				vazute.append(s[0])
			rez["surse_pachete"] = [list(s) for s in surse]
	if "surse_alte" in d:
		alte = d["surse_alte"]
		if not isinstance(alte, list) or len(alte) > MAX_FISIERE_SURSE:
			return None, "sursele puse altfel nu sunt o lista buna"
		bune = []
		for x in alte:
			if (not isinstance(x, list) or len(x) != 2 or not isinstance(x[0], str) or not TIPAR_FISIER_SURSE.match(x[0])
					or fisier_surse_al_imaginii(x[0]) or x[0] in [f for f, _r in bune] or not isinstance(x[1], list)
					or not x[1] or not all(sursa_alta_buna(s) for s in x[1])):
				return None, "o sursa pusa altfel nu trece verificarea"
			bune.append([x[0], [list(s) for s in x[1]]])
		if sum(len(r) for _f, r in bune) > MAX_SURSE:
			return None, "sursele puse altfel sunt prea multe"
		rez["surse_alte"] = bune
	return rez, None


def _verifica_parola_locala(d):
	"""Alegerea si, numai cand e pusa, parola omului si hash-ul ei. Fara valori in erori sau jurnal."""
	from Components.HdsParolaLocala import SERVICII, MAX_PAROLA
	if not isinstance(d, dict) or not isinstance(d.get("pusa"), bool):
		raise ValueError("alegerea parolei")
	unde = d.get("unde")
	if (not isinstance(unde, list) or len(unde) > len(SERVICII)
			or any(not isinstance(s, str) or s not in SERVICII for s in unde) or len(set(unde)) != len(unde)):
		raise ValueError("locurile parolei")
	rez = {"pusa": d["pusa"], "unde": [s for s in SERVICII if s in unde]}
	if "pluginuri" in d:
		pluginuri = d["pluginuri"]
		if (not isinstance(pluginuri, list) or len(pluginuri) > 256
				or any(not isinstance(n, str) or not re.fullmatch(r"[A-Z][A-Za-z0-9_]{0,99}", n) for n in pluginuri)):
			raise ValueError("pluginurile parolei")
		rez["pluginuri"] = sorted(set(pluginuri))
	if d["pusa"]:
		parola, amprenta = d.get("parola"), d.get("hash")
		if (not isinstance(parola, str) or not parola or len(parola.encode("utf-8")) > MAX_PAROLA
				or any(c in parola for c in ("\n", "\r", "\x00"))
				or not isinstance(amprenta, str) or not TIPAR_HASH_PAROLA.fullmatch(amprenta)):
			raise ValueError("parola incompleta")
		rez.update(parola=parola, hash=amprenta)
	return rez


def _shadow_parola(rad, amprenta=None):
	"""Citeste numai hash-ul root sau pregateste acel camp, pastrand tot restul fisierului octet cu octet."""
	cale = _c(rad, "etc/shadow")
	date = _citeste_mic(cale, 64 * 1024 + 1)
	if os.path.islink(cale) or not date or len(date) > 64 * 1024:
		raise ValueError("fisierul parolelor")
	randuri = date.splitlines(keepends=True)
	gasite = [i for i, r in enumerate(randuri) if r.startswith(b"root:")]
	if len(gasite) != 1:
		raise ValueError("contul root")
	i = gasite[0]
	campuri = randuri[i].split(b":")
	if len(campuri) != 9:
		raise ValueError("contul root")
	if amprenta is None:
		return campuri[1].decode("ascii")
	campuri[1] = amprenta.encode("ascii")
	randuri[i] = b":".join(campuri)
	return b"".join(randuri)


def _parola_locala_de_pe_disc(rad):
	"""Nicio parola facuta de imagine la intamplare: numai alegerea salvata de om si parola inca valabila."""
	cale = _c(rad, FIS_ALEGERE_PAROLA)
	if not os.path.lexists(cale):
		return None
	if os.path.islink(_c(rad, DOSAR_PAROLA)) or os.path.islink(cale):
		raise ValueError("legatura la parola")
	date = _citeste_mic(cale, MAX_PAROLA_COPIE + 1)
	if not date or len(date) > MAX_PAROLA_COPIE:
		raise ValueError("alegerea parolei")
	d = json.loads(date.decode("utf-8"))
	if isinstance(d, dict) and os.path.lexists(_c(rad, FIS_PLUGINURI_PAROLA)):
		cale_pluginuri = _c(rad, FIS_PLUGINURI_PAROLA)
		date_pluginuri = _citeste_mic(cale_pluginuri, MAX_PAROLA_COPIE + 1)
		if os.path.islink(cale_pluginuri) or not date_pluginuri or len(date_pluginuri) > MAX_PAROLA_COPIE:
			raise ValueError("pluginurile parolei")
		d["pluginuri"] = json.loads(date_pluginuri.decode("utf-8"))
	if isinstance(d, dict) and d.get("pusa") is True:
		for nume in ("parola", "hash"):
			if os.path.islink(_c(rad, DOSAR_PAROLA + "/" + nume)):
				raise ValueError("legatura la parola")
		text = _citeste_mic(_c(rad, DOSAR_PAROLA + "/parola"), MAX_PAROLA_COPIE + 1)
		tinut = _citeste_mic(_c(rad, DOSAR_PAROLA + "/hash"), 512)
		d["parola"] = text.decode("utf-8").rstrip("\r\n") if text is not None else None
		d["hash"] = _shadow_parola(rad)
		if tinut is not None and tinut.decode("ascii").strip() != d["hash"]:
			raise ValueError("parola schimbata pe alta cale")
		# Ajutorul schimba intai shadow, apoi textul si hash-ul: nu amestecam doua parole daca lucreaza in acelasi timp.
		if text != _citeste_mic(_c(rad, DOSAR_PAROLA + "/parola"), MAX_PAROLA_COPIE + 1):
			raise ValueError("parola schimbata in timpul copiei")
	return _verifica_parola_locala(d)


def _parola_locala_din_copie(dosar):
	date = _citeste_mic(os.path.join(dosar, FIS_PAROLA), MAX_PAROLA_COPIE + 1)
	if not date or len(date) > MAX_PAROLA_COPIE:
		raise ValueError("alegerea parolei")
	return _verifica_parola_locala(json.loads(date.decode("ascii")))


def _pregateste_parola_locala(rad, parola, pregatire):
	"""Aceeasi parola dupa imagine noua. Nu se copiaza restul conturilor sau al campurilor din shadow."""
	from Components import HdsParolaLocala as P
	dosar = _c(rad, DOSAR_PAROLA)
	if os.path.islink(dosar):
		raise ValueError("legatura la parola")
	for rel in (FIS_ALEGERE_PAROLA, FIS_PLUGINURI_PAROLA, DOSAR_PAROLA + "/parola", DOSAR_PAROLA + "/hash",
			DOSAR_PAROLA + "/facuta", FIS_REGULA_SSH, FIS_REGULA_FTP):
		if os.path.islink(_c(rad, rel)):
			raise ValueError("legatura la parola")
	os.makedirs(dosar, mode=0o700, exist_ok=True)
	os.chmod(dosar, 0o700)
	if parola["pusa"]:
		shadow = _c(rad, "etc/shadow")
		pregatire.scrie(shadow, _shadow_parola(rad, parola["hash"]), stat.S_IMODE(os.stat(shadow).st_mode))
		pregatire.scrie(_c(rad, DOSAR_PAROLA + "/parola"), (parola["parola"] + "\n").encode("utf-8"), 0o600)
		pregatire.scrie(_c(rad, DOSAR_PAROLA + "/hash"), (parola["hash"] + "\n").encode("ascii"), 0o600)
		pregatire.scrie(_c(rad, DOSAR_PAROLA + "/facuta"), b"", 0o600)
	alegere = {"pusa": parola["pusa"], "unde": parola["unde"]}
	pregatire.scrie(_c(rad, FIS_ALEGERE_PAROLA), (json.dumps(alegere, sort_keys=True) + "\n").encode("ascii"), 0o600)
	# Lista spune ce bife de parola ale pluginurilor am pornit noi; scoaterea bifei trebuie sa mearga si dupa flash.
	pregatire.scrie(_c(rad, FIS_PLUGINURI_PAROLA), (json.dumps(parola.get("pluginuri", [])) + "\n").encode("ascii"), 0o600)
	for serviciu, cale, nume in ((P.SSH, FIS_REGULA_SSH, "SSH, SFTP si Telnet"), (P.FTP, FIS_REGULA_FTP, "FTP")):
		liber = not (parola["pusa"] and serviciu in parola["unde"])
		pregatire.scrie(_c(rad, cale), P.textRegula(liber, nume).encode("utf-8"), 0o644)


# ---------------------------------------------------------------- copiile gasite

def citeste_descriere(dosar):
	"""Campurile din copie.txt ({"format", "data", ..., "md5": {fisier: hex}}), sau None daca nu e o copie buna."""
	date = _citeste_mic(os.path.join(dosar, DESCRIERE), MAX_DESCRIERE + 1)
	if not date or len(date) > MAX_DESCRIERE:
		return None
	d = {"md5": {}}
	for rand in date.decode("ascii", "replace").splitlines():
		if rand.startswith("#"):
			continue
		if rand.startswith("md5 "):
			parti = rand.split()
			if len(parti) == 3 and parti[1] in FISIERE_COPIE and re.match(r"^[0-9a-f]{32}$", parti[2]):
				d["md5"][parti[1]] = parti[2]
			continue
		k, egal, v = rand.partition("=")
		if egal:
			d[k.strip()] = v.strip()
	try:
		if int(d.get("format", "0")) != FORMAT:
			return None
		d["data"] = int(d.get("data", "0"))
	except ValueError:
		return None
	if ARH_SETARI not in d["md5"]:
		return None
	if not re.match(r"^([0-9a-f]{64})?$", d.get("amprenta", "")):
		return None
	d["model"] = re.sub(r"[^A-Za-z0-9_.-]", "", d.get("model", ""))[:32]
	d["versiune"] = re.sub(r"[^0-9A-Za-z.]", "", d.get("versiune", ""))[:16]
	d["fel"] = "automata" if d.get("fel") == "automata" else "manuala"
	d["are"] = [a for a in d.get("are", "").split(",") if a]
	if 'pluginuri_exacte' in d:
		try:
			from Components.HdsPluginPolicy import removable
		except ImportError:
			from HdsPluginPolicy import removable
		names = d['pluginuri_exacte'].split(',') if d['pluginuri_exacte'] else []
		if len(names) > 200 or not all(removable(n) for n in names):
			return None
		d['pluginuri_exacte'] = sorted(set(names))
	d["pluginuri"] = [n for n in d.get("pluginuri", "").split(",") if TIPAR_PACHET.match(n)
		and n.startswith("enigma2-plugin-")][:200]
	return d


def _e_acest_receptor(d, amprenta, model):
	return bool(amprenta) and d.get("amprenta") == amprenta and d.get("model", "") == model


def copii(lista_medii=None, rad=None):
	"""Copiile de pe mediile montate, cele mai noi intai: [{"id" (calea dosarului), "nume", "mediu", "mediu_nume",
	"data", "data_text", "versiune", "model", "acest", "fel", "are", "marime"}]. Numai citire."""
	rad = radacina(rad)
	lista_medii = medii(rad) if lista_medii is None else lista_medii
	amprenta = amprenta_aici(rad)
	model = model_aici(rad)
	rez = []
	for m in lista_medii:
		dosar_copii = os.path.join(m["punct"], *DOSAR_PE_MEDIU.split("/"))
		try:
			nume = os.listdir(dosar_copii)
		except OSError:
			continue
		for n in nume:
			cale = os.path.join(dosar_copii, n)
			if not TIPAR_NUME.match(n) or os.path.islink(cale) or not os.path.isdir(cale):
				continue
			d = citeste_descriere(cale)
			if d is None:
				continue
			marime = 0
			for f in d["md5"]:
				try:
					marime += os.path.getsize(os.path.join(cale, f))
				except OSError:
					pass
			rez.append({
				"id": cale, "nume": n, "mediu": m["id"], "mediu_nume": m.get("nume") or nume_mediu(m),
				"data": d["data"], "data_text": d.get("data_text") or _data_text(d["data"]),
				"versiune": d["versiune"], "model": d["model"], "acest": _e_acest_receptor(d, amprenta, model),
				"fel": d["fel"], "are": d["are"], "marime": marime,
			})
	rez.sort(key=lambda c: (-c["data"], c["id"]))
	return rez


def copie_dupa_id(id_copie, lista):
	for c in lista:
		if c["id"] == id_copie:
			return c
	return None


def sterge_copia(id_copie, lista=None, rad=None):
	"""Sterge numai un dosar de copie care e in lista copiilor gasite acum. (ok, mesaj)."""
	lista = copii(rad=rad) if lista is None else lista
	c = copie_dupa_id(id_copie, lista)
	if c is None:
		return False, _("Copia nu mai este pe mediu.")
	try:
		shutil.rmtree(c["id"])
		_sincronizeaza()
	except OSError as eroare:
		return False, _("Copia nu s-a putut șterge (%s).") % (eroare.strerror or eroare.__class__.__name__)
	return True, _("Copia din %s a fost ștearsă.") % c["data_text"]


def curata_automate(punct, pastrate, rad=None):
	"""Pastreaza pe mediul `punct` numai cele mai noi `pastrate` copii automate ale acestui receptor; cele facute de
	mana raman. Intoarce cate s-au sters."""
	rad = radacina(rad)
	m = {"punct": punct, "id": punct, "fel": "stick", "eticheta": ""}
	automate = [c for c in copii([m], rad) if c["fel"] == "automata" and c["acest"]]
	sterse = 0
	for c in automate[max(1, int(pastrate)):]:
		try:
			shutil.rmtree(c["id"])
			sterse += 1
		except OSError:
			pass
	if sterse:
		_sincronizeaza()
	return sterse


def descriere_copie(c):
	"""Textul de sub lista pentru copia aleasa: de unde, de cand, ce are, al cui receptor."""
	parti = []
	are = c.get("are") or []
	if "setari" in are:
		parti.append(_("canalele, buchetele, listele DAB+ și DVB-T2, setările"))
	if "retea" in are:
		parti.append(_("rețeaua și Wi-Fi"))
	if "acces" in are:
		parti.append(_("modulele de acces condiționat"))
	if "chei" in are:
		parti.append(_("cheile SSH"))
	if "ciplus" in are:
		parti.append(_("certificatele CI+"))
	receptor = _("acest receptor") if c.get("acest") else _("alt receptor (se pun la loc numai canalele)")
	fel = _("automată") if c.get("fel") == "automata" else _("făcută de mână")
	return _("%s, copia din %s (%s, imaginea %s), %s.\nAre: %s.") % (c.get("mediu_nume", ""), c.get("data_text", ""),
		fel, c.get("versiune") or "?", receptor, "; ".join(parti) or _("nimic"))


def text_avertisment():
	return _("Copia poate avea parole și chei: ține stickul la tine.")


def text_intrebare_punere(c):
	"""Intrebarea dinaintea punerii la loc (televizor si web; raspunsul ales e „Nu”). Caseta de mesaj are loc pentru
	trei randuri, deci textul e scurt."""
	if c.get("acest"):
		return _("Pui la loc copia din %s? Interfața repornește și o pune la loc. Dacă rețeaua din copie e alta, "
			"receptorul mai repornește o dată, singur.") % c.get("data_text", "")
	return _("Copia din %s e de pe alt receptor. Se mută canalele, ghidul și preferințele aplicațiilor. "
		"Modulul de acces se reinstalează pentru acest model. Interfața repornește acum. Continui?") % c.get("data_text", "")


def text_intrebare_stergere(c):
	return _("Ștergi copia din %s de pe %s? Nu se mai poate aduce înapoi.") % (c.get("data_text", ""),
		c.get("mediu_nume", ""))


def cerere_in_asteptare(rad=None):
	"""O copie aleasa asteapta repornirea interfetei (cererea scrisa, enigma2.sh inca nu a pus-o la loc)."""
	return os.path.isfile(os.path.join(dosar_restaurare(rad), CERERE))


# ---------------------------------------------------------------- verificarea copiei

def _profil_tester_valid(profil):
	return (isinstance(profil, dict) and set(profil) == {"id", "cheie"} and
		isinstance(profil["id"], str) and re.fullmatch(r"[0-9a-f]{32}", profil["id"]) and
		isinstance(profil["cheie"], str) and re.fullmatch(r"[0-9a-f]{64}", profil["cheie"]))


def _profil_tester_de_pe_disc(rad, settings):
	identificator = dict(_perechi(settings or "")).get(ID_PROFIL_TESTER, "")
	if not re.fullmatch(r"[0-9a-f]{32}", identificator):
		return None
	cale = _c(rad, CHEIE_PROFIL_TESTER)
	if not os.path.lexists(cale):
		# Copiile vechi pot avea deja un id fara cheie. Nu inventam una in timpul copiei.
		return None
	if not _fara_legaturi(rad, CHEIE_PROFIL_TESTER) or not os.path.isfile(cale):
		raise ValueError("profile key path")
	date = _citeste_mic(cale, 130)
	if date is None or len(date) > 129:
		raise IOError("profile key read")
	profil = {"id": identificator, "cheie": date.decode("ascii").strip()}
	if not _profil_tester_valid(profil):
		raise ValueError("profile key format")
	return profil


def _profil_tester_din_copie(dosar, d):
	if FIS_PROFIL_TESTER not in d["md5"]:
		return None
	date = _citeste_mic(os.path.join(dosar, FIS_PROFIL_TESTER), MAX_PROFIL_TESTER + 1)
	try:
		profil = json.loads(date.decode("ascii")) if date else None
	except (ValueError, UnicodeError):
		profil = None
	if not _profil_tester_valid(profil):
		raise ValueError("profile backup format")
	settings = []
	def citeste(nume, membru, date):
		if nume == SETTINGS_COPIE and membru.isreg():
			settings.append(date.decode("utf-8", "surrogateescape"))
	eroare = _parcurge(os.path.join(dosar, ARH_SETARI), _permis_setari, citeste)
	if eroare or len(settings) != 1 or dict(_perechi(settings[0])).get(ID_PROFIL_TESTER) != profil["id"]:
		raise ValueError("profile backup identity")
	return profil


def _normalizat(nume):
	if not nume or nume.startswith("/") or "\\" in nume or any(ord(ch) < 32 for ch in nume):
		return None
	parti = [p for p in nume.split("/") if p not in ("", ".")]
	if not parti or ".." in parti:
		return None
	return "/".join(parti)


def verifica_copia(dosar, d=None):
	"""None daca fisierele copiei sunt intregi (md5 din copie.txt), altfel motivul."""
	d = d or citeste_descriere(dosar)
	if d is None:
		return Nota.N_("copia nu are o descriere bună (copie.txt)")
	for n, h in d["md5"].items():
		cale = os.path.join(dosar, n)
		if not os.path.isfile(cale) or os.path.islink(cale):
			return Nota.N_("lipsește %s din copie", n)
		maxim = {ARH_RETEA: MAX_RETEA, FIS_MASINA: 64, FIS_CHEI: MAX_CHEI, FIS_SISTEM: MAX_SISTEM,
			FIS_PAROLA: MAX_PAROLA_COPIE, FIS_PROFIL_TESTER: MAX_PROFIL_TESTER, ARH_CHEI_GAZDA: 8 * MAX_CHEIE_GAZDA,
			ARH_CIPLUS: 8 * MAX_FISIER_CIPLUS}.get(n, MAX_ARHIVA)
		if os.path.getsize(cale) > maxim:
			return Nota.N_("%s e prea mare", n)
		if _md5(cale) != h:
			return Nota.N_("%s nu mai e cum a fost scris (md5)", n)
	return None


def verifica_punerea(dosar, d=None):
	"""None daca punerea la loc (pune_la_loc) ar primi copia: aceleasi citiri, fara nicio scriere. Pentru copia facuta
	chiar inainte de o imagine noua (Components/HdsImagineOnline.py): md5-ul singur nu spune ca la prima pornire arhiva
	canalelor trece de limitele si de locurile permise (_parcurge), iar o copie refuzata atunci inseamna setari pierdute.
	Altfel motivul, ca la pune_la_loc."""
	d = d or citeste_descriere(dosar)
	motiv = verifica_copia(dosar, d)
	if motiv:
		return motiv
	try:
		_profil_tester_din_copie(dosar, d)
	except (ValueError, UnicodeError):
		return Nota.N_("Profilul de tester din copie nu corespunde înscrierii.")
	eroare = _parcurge(os.path.join(dosar, ARH_SETARI), _permis_setari)
	if eroare:
		return eroare
	if ARH_PLUGINURI in d["md5"]:
		_meta, _date, eroare = _citeste_pluginuri(os.path.join(dosar, ARH_PLUGINURI), d["pluginuri"] or None)
		del _date
		if eroare:
			return eroare
	if ARH_RETEA in d["md5"]:
		retea, eroare = _citeste_arhiva(os.path.join(dosar, ARH_RETEA), _permis_retea, MAX_RETEA * 4)
		if retea is None:
			return eroare
	return None


def _parcurge(cale, permis, functie=None, max_decomprimat=MAX_DECOMPRIMAT, omite=None):
	"""O trecere prin arhiva: fiecare membru verificat (cale curata, fel permis: fisier, dosar sau legatura, loc
	permis de `permis(nume, ti)`, limitele); `functie(nume, ti, date)` primeste membrii in ordine, cu continutul
	fisierelor (None la dosare si legaturi). Intoarce None daca a mers, altfel motivul; un singur membru rau = toata
	arhiva refuzata. Fara extractall si fara cai luate din arhiva."""
	total = 0
	try:
		with tarfile.open(cale, "r:gz") as t:
			for i, m in enumerate(t):
				if i >= MAX_MEMBRI:
					return Nota.N_("arhiva are prea multe fișiere")
				nume = _normalizat(m.name)
				if nume is None:
					return Nota.N_("arhiva are o cale nepermisă")
				if not (m.isreg() or m.isdir() or m.issym()):
					return Nota.N_("arhiva are un fișier de un fel nepermis")
				if not permis(nume, m):
					return Nota.N_("arhiva are un fișier în afara locurilor permise")
				date = None
				if m.isreg():
					total += max(0, m.size)
					if total > max_decomprimat:
						return Nota.N_("arhiva e prea mare după decomprimare")
					if omite is not None and omite(nume):
						continue
					if functie is not None:
						f = t.extractfile(m)
						date = f.read() if f is not None else b""
						if len(date) != m.size:
							return Nota.N_("arhiva e tăiată")
				if functie is not None:
					functie(nume, m, date)
	except Exception as eroare:  # tarfile.TarError, EOFError, OSError, zlib.error
		return Nota.N_("arhiva nu se poate citi (%s)", eroare.__class__.__name__)
	return None


def _citeste_arhiva(cale, permis, max_decomprimat=MAX_DECOMPRIMAT):
	"""Toti membrii unei arhive mici (reteaua, modulele), cu continutul: ([(nume, ti, date)], None) sau (None, motiv)."""
	membri = []
	motiv = _parcurge(cale, permis, lambda n, m, date: membri.append((n, m, date)), max_decomprimat)
	return (None, motiv) if motiv else (membri, None)


def _permis_setari(nume, m):
	if m.issym():
		return False
	if nume in ("etc", "etc/enigma2", "etc/tuxbox"):
		return m.isdir()
	if nume.startswith("etc/enigma2/"):
		return True
	return bool(re.match(r"^etc/tuxbox/[^/]+\.xml$", nume)) and m.isreg()


def _permis_retea(nume, m):
	return (m.isreg() and nume in FISIERE_RETEA) or (m.isdir() and nume in ("etc", "etc/network"))


def _pachete_din_meta(membri):
	for nume, _m, date in membri:
		if nume == PACHETE_ACCES and date is not None:
			try:
				lista = json.loads(date.decode("ascii"))
			except (ValueError, UnicodeDecodeError):
				return None
			if not isinstance(lista, list):
				return None
			bune = []
			for p in lista:
				if not isinstance(p, dict) or not TIPAR_PACHET.match(str(p.get("nume", ""))):
					return None
				bune.append(p)
			return bune
	return []


def _permis_acces(feluri):
	"""Locurile permise in copia modulelor (pachetele se verifica apoi dupa lista lor, in _verifica_acces), pentru
	felurile receptorului pe care se pune copia (feluri_acces): o copie nu poate aduce scripturi sau legaturi de
	pornire ale altor programe. Intoarce functia (nume, membru) -> bool pentru _citeste_arhiva."""
	feluri = tuple(feluri)
	programe = _dosare_programe(feluri)

	def permis(nume, m):
		if m.isdir():
			return True
		if m.issym():
			return _legatura_buna(nume, m.linkname, feluri)
		s = TIPAR_SCRIPT_ACCES.match(nume)
		return ((bool(programe) and nume.startswith(programe)) or nume.startswith(DOSAR_CONFIG_ACCES)
			or nume.startswith(("etc/", "usr/keys/", "var/keys/"))
			or (s is not None and s.group(1) in feluri) or nume.startswith(META_ACCES)
			or nume.startswith("var/lib/opkg/info/")
			or (nume.startswith(DOSARE_PACHET_PERMISE) and not nume.startswith(DOSARE_PACHET_OPRITE)))
	return permis


def _fisierele_pachetelor(membri, nume_pachete):
	"""{cale: pachet} din listele opkg (info/<pachet>.list) aflate in copie, numai pentru pachetele din lista."""
	rez = {}
	for nume, _m, date in membri:
		mm = re.match(r"^var/lib/opkg/info/(.+)\.list$", nume)
		if mm and mm.group(1) in nume_pachete and date is not None:
			for rand in date.decode("utf-8", "replace").splitlines():
				norm = _normalizat(rand.split("\t", 1)[0].strip().lstrip("/"))
				if norm:
					rez[norm] = mm.group(1)
	return rez


def _verifica_acces(membri):
	"""(pachetele, None) daca fiecare membru e la locul lui: informatiile opkg numai ale pachetelor din lista, programele
	din usr/ numai daca sunt in lista opkg a acelui pachet; altfel (None, motiv)."""
	pachete = _pachete_din_meta(membri)
	if pachete is None:
		return None, Nota.N_("lista pachetelor din copie nu e bună")
	try:
		panouri = _panouri_arhiva(membri)
	except (ValueError, TypeError, UnicodeDecodeError):
		return None, Nota.N_("copia modulelor are un fișier necunoscut")
	de_panou = set(n for p in panouri for n in _fisiere_panou(p))
	nume_pachete = set(p["nume"] for p in pachete)
	ale_pachetelor = _fisierele_pachetelor(membri, nume_pachete)
	for nume, m, _date in membri:
		if m.isdir():
			continue
		if nume in de_panou:
			continue
		if (nume.startswith("etc/") and not nume.startswith(DOSAR_CONFIG_ACCES) and not TIPAR_SCRIPT_ACCES.match(nume) and not m.issym()) or nume.startswith(("usr/keys/", "var/keys/")):
			return None, Nota.N_("copia modulelor are un fișier necunoscut")
		mm = re.match(r"^var/lib/opkg/info/(.+)\.([a-z0-9]+)$", nume)
		if nume.startswith("var/lib/opkg/info/"):
			if not mm or mm.group(1) not in nume_pachete or mm.group(2) not in SUFIXE_INFO_OPKG:
				return None, Nota.N_("copia modulelor are informații opkg străine")
		elif nume.startswith(META_ACCES):
			if nume != PACHETE_ACCES and not re.match(r"^hds-copie/ipk/[A-Za-z0-9][A-Za-z0-9.+_~-]*\.ipk$", nume):
				return None, Nota.N_("copia modulelor are un fișier necunoscut")
		elif nume.startswith(DOSARE_PACHET_PERMISE) and nume not in ale_pachetelor:
			return None, Nota.N_("copia modulelor are un program care nu e al niciunui pachet")
	for p in pachete:
		if p.get("ipk") and not any(n == p["ipk"] for n, _m, _d in membri):
			return None, Nota.N_("lista pachetelor din copie nu e bună")
	return pachete, None


# ---------------------------------------------------------------- punerea la loc

def _perechi(text):
	for rand in (text or "").splitlines():
		rand = rand.rstrip("\r")
		i = rand.find("=")
		if i < 1:
			continue
		yield rand[:i], rand[i + 1:]


def setari_portabile(text):
	"""Preferinte fara dependenta de placa, folosite la o mutare ceruta manual."""
	prefixe = ("config.epg.", "config.epgselection.", "config.autolanguage.",
		"config.plugins.hdsaplicatii.", "config.plugins.hdsiptv.", "config.plugins.epgimport.")
	return "".join("%s=%s\n" % (k, v) for k, v in _perechi(text)
		if k == "config.osd.language" or k.startswith(prefixe))


def unire_setari(acum_text, copie_text):
	"""Setarile unite ca in trusa (awk-ul din enigma2_pre_start.sh): cheile din copie, in ordinea lor, cu valorile
	copiei, afara de PASTREZ (valoarea de acum, daca exista) si de SCOT si jeton (sarite); apoi cheile de acum care nu
	erau in copie (jetonul web de acum ramane), fara SCOT. Randurile fara „=” sau cu cheie goala se sar; CR scos."""
	acum = {}
	ordine = []
	for k, v in _perechi(acum_text):
		if k not in acum:
			ordine.append(k)
		acum[k] = v
	iesire = []
	vazute = set()
	for k, v in _perechi(copie_text):
		if k in SCOT or k in vazute or k == JETON:
			continue
		if k in PASTREZ and k in acum:
			v = acum[k]
		iesire.append("%s=%s" % (k, v))
		vazute.add(k)
	for k in ordine:
		if k not in vazute and k not in SCOT:
			iesire.append("%s=%s" % (k, acum[k]))
			vazute.add(k)
	return "".join(r + "\n" for r in iesire)


class _Pregatire(object):
	"""Fisierele scrise langa tinte (<tinta>.hds-nou), verificate dupa scriere, inaintea oricarei mutari; muta() le
	pune peste tinte (redenumire in acelasi dosar), curata() le sterge pe toate."""

	def __init__(self):
		self.de_mutat = []

	def scrie(self, tinta, date, mod):
		d = os.path.dirname(tinta)
		if not os.path.isdir(d):
			os.makedirs(d)
		nou = tinta + ".hds-nou"
		self.de_mutat.append((nou, tinta))
		fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
		with os.fdopen(fd, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.chmod(nou, mod)
		if _citeste_mic(nou, len(date) + 1) != date:
			raise IOError("scriere nepotrivita")

	def muta(self):
		n = 0
		for nou, tinta in self.de_mutat:
			os.replace(nou, tinta)
			n += 1
		self.de_mutat = []
		return n

	def curata(self):
		for nou, _tinta in self.de_mutat:
			try:
				os.remove(nou)
			except OSError:
				pass
		self.de_mutat = []


def _mod_fisier(m, implicit=0o644):
	return (m.mode & 0o755) if m is not None and m.mode else implicit


def _forma_retea(nume, date):
	if not date:
		return False
	text = date.decode("utf-8", "replace")
	if nume.endswith("interfaces"):
		return re.search(r"^iface ", text, re.M) is not None
	if nume.endswith("resolv.conf"):
		return re.search(r"^\s*nameserver\s", text, re.M) is not None
	return re.search(r"^(ctrl_interface=|\s*network=)", text, re.M) is not None


def _rezultat_gol(motiv):
	return {"ok": False, "acest": False, "pus": [], "note": [], "repornire": "nu", "aratat": False, "motiv": motiv,
		"cand": int(time.time()), "copie": {}}


def _fisier_iptv(rel):
	return (rel.split("/")[0] in ("hds_iptv", "iptv.txt") or
		rel.startswith(("userbouquet.hdsiptv.", "subbouquet.hdsiptv_")) or
		rel.lower().endswith((".m3u", ".m3u8")))


def _fara_iptv(rel, date, eliminate=()):
	"""Keep DVB services and markers, including those in mixed bouquets."""
	if _fisier_iptv(rel) or rel in eliminate:
		return None
	if not rel.endswith((".tv", ".radio")) or not date:
		return date
	out = bytearray()
	skip = False
	for line in date.splitlines(True):
		if line.startswith(b"#SERVICE"):
			ref = line[8:].lstrip(b" :").lower()
			skip = (b'userbouquet.hdsiptv.' in ref or b'subbouquet.hdsiptv_' in ref or
				re.search(rb":(?:https?|rtmps?|rtsp|udp|rtp|srt)(?:%3a|:)(?:/|%2f){2}", ref) is not None)
			if not skip and eliminate and b'from bouquet "' in ref:
				target = line.split(b'"', 2)[1].decode("utf-8", "surrogateescape")
				skip = target in eliminate
			if skip:
				continue
		elif skip and line.startswith(b"#DESCRIPTION"):
			continue
		out.extend(line)
	return bytes(out)


def _citeste_cerere(cale):
	# A legacy request contains only the path and never implies IPTV consent.
	path, _, option = (_citeste_mic(cale, 4096) or b"").decode("utf-8", "surrogateescape").partition("\n")
	return path.strip(), option.strip() == "IPTV"


def pune_la_loc(dosar, rad=None, motiv="cerere", porneste_modulele=None, cu_iptv=False):
	"""Pune la loc copia din `dosar`, cu enigma2 oprit (enigma2.sh). Ordinea ca in carligul trusei: totul pregatit si
	verificat langa tinte, apoi canalele, semnul garzii si setarile, apoi reteaua, machine-id si cheile; modulele de
	acces conditionat la sfarsit. Intoarce {"ok", "acest", "pus", "note", "repornire" (ceruta / nu), "copie", ...};
	jurnalul (pe iesirea standard, in hds-restaurare.log) are numai nume de fisiere si numere."""
	rad = radacina(rad)
	if porneste_modulele is None:
		porneste_modulele = rad == "/"
	rez = _rezultat_gol(motiv)
	note = rez["note"]
	pus = rez["pus"]
	d = citeste_descriere(dosar)
	if d is None:
		_jurnal("copia nu are copie.txt bun, nu scriu nimic")
		note.append(Nota.N_("Copia nu are o descriere bună; nu s-a pus nimic la loc."))
		return rez
	rez["copie"] = {"nume": os.path.basename(dosar.rstrip("/\\")), "data_text": d.get("data_text") or _data_text(d["data"]),
		"versiune": d["versiune"]}
	motiv_rau = verifica_copia(dosar, d)
	if motiv_rau:
		_jurnal("copia nu e intreaga, nu scriu nimic")
		note.append(Nota.N_("Copia nu e întreagă (%s); nu s-a pus nimic la loc.", motiv_rau))
		return rez
	acest = _e_acest_receptor(d, amprenta_aici(rad), model_aici(rad))
	rez["acest"] = acest
	portabil = not acest and motiv == "cerere"
	rez["portabil"] = portabil
	try:
		profil_tester = _profil_tester_din_copie(dosar, d) if acest else None
	except (ValueError, UnicodeError):
		note.append(Nota.N_("Profilul de tester din copie nu corespunde înscrierii."))
		return rez
	if not acest:
		_jurnal("copia e de pe alt receptor: mutare portabila ceruta" if portabil else
			"copia e de pe alt receptor: numai canalele la restaurarea automata")
	arh_setari = os.path.join(dosar, ARH_SETARI)
	# Detect stream-only bouquets before writing their parents, in any archive order.
	eliminate = set()
	def fara_date(nume):
		return _fisier_iptv(nume.removeprefix("etc/enigma2/"))
	def verifica_buchet(nume, m, date):
		if not date:
			return
		rel = nume.removeprefix("etc/enigma2/")
		if rel in ("bouquets.tv", "bouquets.radio"):
			return
		rest = _fara_iptv(rel, date)
		if rest != date and rest is not None and not re.search(rb"^#SERVICE\s+\d+:(?!64:|832:)", rest, re.M):
			eliminate.add(rel)
	if cu_iptv:
		eroare = _parcurge(arh_setari, _permis_setari)
	else:
		eroare = _parcurge(arh_setari, _permis_setari, verifica_buchet,
			omite=lambda name: not name.endswith((".tv", ".radio")) or fara_date(name))
	if eroare:
		_jurnal("arhiva canalelor refuzata, nu scriu nimic")
		note.append(Nota.N_("Arhiva canalelor din copie nu e bună (%s); nu s-a pus nimic la loc.", eroare))
		return rez
	from Components import HdsImportCopii as copii
	filtrate = {}
	if copii.activ(rad):
		try:
			filtrate = copii.arhiva(arh_setari)
		except (OSError, ValueError, tarfile.TarError) as e:
			_jurnal("filtrul importului: %s" % type(e).__name__)
			note.append(Nota.N_("The channel list could not be filtered. Nothing was restored."))
			return rez
	meta_pluginuri = []
	if ARH_PLUGINURI in d["md5"]:
		# o arhiva a pluginurilor cu cai sau legaturi nepermise e semnul unei copii stricate sau facute de altcineva: nu se
		# pune nimic (test_copie_pluginuri_070). Copia facuta inainte de o imagine noua trece prin aceeasi citire inainte
		# de scriere (verifica_punerea), deci acolo omul afla inainte sa piarda ceva.
		meta_pluginuri, _date_plugin, eroare = _citeste_pluginuri(os.path.join(dosar, ARH_PLUGINURI), d["pluginuri"] or None)
		if eroare:
			_jurnal("datele pluginurilor refuzate, nu scriu nimic")
			note.append(Nota.N_("Datele pluginurilor din copie nu sunt bune (%s); nu s-a pus nimic la loc.", eroare))
			return rez
		del _date_plugin
	retea = None
	if acest and ARH_RETEA in d["md5"]:
		retea, eroare = _citeste_arhiva(os.path.join(dosar, ARH_RETEA), _permis_retea, MAX_RETEA * 4)
		if retea is None:
			_jurnal("arhiva retelei refuzata, nu scriu nimic")
			note.append(Nota.N_("Arhiva rețelei din copie nu e bună (%s); nu s-a pus nimic la loc.", eroare))
			return rez
	acces = None
	pachete = []
	if (acest or portabil) and ARH_ACCES in d["md5"]:
		acces, eroare = _citeste_arhiva(os.path.join(dosar, ARH_ACCES), _permis_acces(feluri_acces(rad)))
		if acces is not None:
			pachete, eroare = _verifica_acces(acces)
			if pachete is None:
				acces = None
		if acces is None:
			_jurnal("copia modulelor de acces conditionat refuzata; restul se pune")
			note.append(Nota.N_("Copia modulelor de acces condiționat nu e bună (%s); nu s-a pus la loc.", eroare))
	chei_module = None
	if acest and ARH_CHEI_MODULE in d["md5"]:
		chei_module, eroare = _citeste_arhiva(os.path.join(dosar, ARH_CHEI_MODULE), _permis_chei_module)
		if chei_module is None:
			_jurnal("copia cheilor modulelor refuzata; restul se pune")
			note.append(Nota.N_("Copia modulelor de acces condiționat nu e bună (%s); nu s-a pus la loc.", eroare))
	sistem = None
	sistem_refuzat = False
	if acest and FIS_SISTEM in d["md5"]:
		sistem, eroare = _sistem_din_copie(dosar)
		if sistem is None:
			sistem_refuzat = True
			_jurnal("sistem.json refuzat (%s); restul se pune" % eroare)
	parola_locala = None
	if acest and FIS_PAROLA in d["md5"]:
		try:
			parola_locala = _parola_locala_din_copie(dosar)
		except (ValueError, UnicodeError):
			_jurnal("parola locala din copie nu are o forma buna; nu scriu nimic")
			note.append(Nota.N_("Parola din copia setărilor nu e întreagă; nu s-a pus nimic la loc."))
			return rez
	E = _c(rad, "etc/enigma2")
	S = os.path.join(E, "settings")
	canale = _Pregatire()     # etc/enigma2 si instantaneul setarilor
	rest = _Pregatire()       # reteaua, machine-id, cheile: mutate dupa setari
	profil = _Pregatire()     # cheia profilului trebuie sa ajunga inaintea id-ului
	stare_canale = {"n": 0, "settings": None}
	retea_puse = []
	masina = False
	chei_noi = 0
	gazda_puse = 0
	ciplus_puse = 0
	nou_settings = None
	sistem_puse = []
	# ce nu s-a pus, pentru rezumatul din jurnal: etc/tuxbox (ca trusa, raman cele din imagine), semnele, fisierele
	# receptorului pe alt receptor
	nepus = {"tuxbox": 0, "semne": 0, "proprii": 0}
	# Marcajul ajunge pe disc inainte de settings sau de orice mutare.
	try:
		os.makedirs(dosar_restaurare(rad), exist_ok=True)
		_scrie_atomic(os.path.join(dosar_restaurare(rad), SEMN_INCEPUT), json.dumps({
			"copie": os.path.abspath(dosar), "descriere": _md5(os.path.join(dosar, DESCRIERE)),
			"motiv": rez["motiv"], "cu_iptv": cu_iptv}, ensure_ascii=True).encode("ascii"), 0o600)
		_sincronizeaza()
	except OSError:
		note.append(Nota.N_("Restaurarea nu a putut începe. Se reia la pornirea următoare."))
		rez["reincearca"] = True
		return rez

	def pune_membru(nume, m, date):
		rel_filtru = nume.removeprefix("etc/enigma2/")
		if rel_filtru in filtrate:
			date = filtrate[rel_filtru]
			if date is None:
				return
		if not cu_iptv and nume.startswith("etc/enigma2/"):
			if m.isdir():
				if rel_filtru.split("/")[0] == "hds_iptv":
					return
			else:
				date = _fara_iptv(rel_filtru, date, eliminate)
				if date is None:
					return
		if m.isdir():
			if nume.startswith("etc/enigma2/") and not _exclus_setari(nume[len("etc/enigma2/"):]):
				if not _fara_legaturi(rad, nume):
					raise IOError("legatura in tinta")
				tinta = _c(rad, nume)
				os.makedirs(tinta, exist_ok=True)
				os.chmod(tinta, 0o700 if nume == "etc/enigma2/hds_iptv" or nume.startswith("etc/enigma2/hds_iptv/")
					else _mod_fisier(m, 0o755))
			return
		if nume.startswith("etc/tuxbox/"):
			nepus["tuxbox"] += 1
			return
		if not nume.startswith("etc/enigma2/"):
			return
		rel = nume[len("etc/enigma2/"):]
		if nume == SETTINGS_COPIE:
			stare_canale["settings"] = date.decode("utf-8", "surrogateescape")
			return
		if _exclus_setari(rel) or rel.split("/")[-1] in FISIERE_NEPUSE:
			nepus["semne"] += 1
			return
		if not acest and (rel in FISIERE_PROPRII or semn_alegere_modul(rel)):
			nepus["proprii"] += 1
			return
		if rel == "lamedb" and not date.startswith(ANTET_LAMEDB.encode("ascii")):
			note.append(Nota.N_("Lista de canale din copie nu are forma obișnuită; a rămas cea de acum."))
			return
		tinta = os.path.join(E, *rel.split("/"))
		if os.path.islink(tinta) or os.path.isdir(tinta):
			return
		if rel.startswith("hds_iptv/"):
			if not _fara_legaturi(rad, nume):
				raise IOError("legatura in tinta")
			os.makedirs(os.path.dirname(tinta), mode=0o700, exist_ok=True)
			os.chmod(_c(rad, "etc/enigma2/hds_iptv"), 0o700)
		canale.scrie(tinta, date, 0o600 if rel.startswith("hds_iptv/") else _mod_fisier(m))
		stare_canale["n"] += 1

	try:
		os.makedirs(E, exist_ok=True)
		# 1. fisierele din etc/enigma2, langa tinte (a doua trecere prin arhiva, membru cu membru)
		eroare = _parcurge(arh_setari, _permis_setari, pune_membru, omite=None if cu_iptv else fara_date)
		if eroare:
			raise IOError(eroare)
		# 2. setarile unite (numai pe acest receptor), cu instantaneul celor de acum pentru garda de caderi
		settings_copie = stare_canale["settings"]
		if (acest or portabil) and settings_copie is not None:
			if not cu_iptv:
				settings_copie = "".join("%s=%s\n" % (k, v) for k, v in _perechi(settings_copie)
					if not k.startswith(("config.plugins.hdsiptv.", "config.plugins.hds_iptv."))
					and not (k.startswith(("config.tv.", "config.radio.")) and
						("hdsiptv" in v or re.search(r"(?:https?|rtsp)(?:%3a|:)//", v, re.I))))
			if portabil:
				settings_copie = setari_portabile(settings_copie)
			acum_text = _text_settings_de_pe_disc(rad)
			unit = unire_setari(acum_text, settings_copie)
			if profil_tester is not None:
				if dict(_perechi(unit)).get(ID_PROFIL_TESTER) != profil_tester["id"]:
					raise ValueError("profile restore identity")
				if not _fara_legaturi(rad, CHEIE_PROFIL_TESTER) or not _fara_legaturi(rad, CHEIE_PROFIL_TESTER + ".hds-nou"):
					raise IOError("profile key target")
				tinta = _c(rad, CHEIE_PROFIL_TESTER)
				os.makedirs(os.path.dirname(tinta), mode=0o700, exist_ok=True)
				os.chmod(os.path.dirname(tinta), 0o700)
				profil.scrie(tinta, profil_tester["cheie"].encode("ascii"), 0o600)
			asteptate = len(set(k for k, _v in _perechi(settings_copie) if k not in SCOT and k != JETON))
			nn = unit.count("\n")
			if nn < asteptate:
				raise IOError("unire prea scurta")
			nou_settings = unit.encode("utf-8", "surrogateescape")
			_jurnal("chei: in copie %d, dupa unire %d" % (asteptate, nn))
			_jurnal_setari(settings_copie, acum_text)
			if acum_text is not None and not os.path.exists(os.path.join(E, ".hds-setari-din-copie")):
				canale.scrie(os.path.join(E, "settings.inainte-de-copie"), _citeste_mic(S, 8 * 1024 * 1024), 0o600)
		# 3. reteaua: una la fel cu cea din imagine sau o legatura in imagine nu se atinge; cea din imagine pastrata o
		# data ca <nume>.din-imagine
		for nume, m, date in retea or []:
			if m.isdir():
				continue
			if nume == "etc/resolv.conf":
				curat = curata_resolv(date.decode("utf-8", "replace"))
				if curat is None:
					_jurnal("reteaua: resolv.conf fara nameserver real, ramane cel al imaginii")
					continue
				date = curat.encode("utf-8")
			if not _forma_retea(nume, date):
				raise IOError("forma retelei")
			tinta = _c(rad, nume)
			if os.path.islink(tinta):
				_jurnal("reteaua: %s e o legatura in imagine, nu il schimb" % nume)
				continue
			if os.path.isfile(tinta) and _citeste_mic(tinta, MAX_RETEA) == date:
				_jurnal("reteaua: %s e la fel ca in copie" % nume)
				continue
			if os.path.isfile(tinta) and not os.path.exists(tinta + ".din-imagine"):
				shutil.copy2(tinta, tinta + ".din-imagine")
				if _citeste_mic(tinta, MAX_RETEA) != _citeste_mic(tinta + ".din-imagine", MAX_RETEA):
					raise IOError("copia din imagine")
			rest.scrie(tinta, date, 0o600 if nume.endswith("wpa_supplicant.conf") else 0o644)
			retea_puse.append(nume)
		# 4. machine-id si cheile SSH (numai pe acest receptor)
		if acest and FIS_MASINA in d["md5"]:
			mid = _citeste_mic(os.path.join(dosar, FIS_MASINA), 64)
			tinta = _c(rad, "etc/machine-id")
			if mid and re.match(rb"^[0-9a-f]{32}\n$", mid) and _citeste_mic(tinta, 64) != mid:
				# drepturile celui facut de imagine (0644 pe receptor), 0444 daca lipseste
				try:
					mod = stat.S_IMODE(os.stat(tinta).st_mode)
				except OSError:
					mod = 0o444
				rest.scrie(tinta, mid, mod)
				masina = True
		if acest and FIS_CHEI in d["md5"]:
			chei = _citeste_mic(os.path.join(dosar, FIS_CHEI), MAX_CHEI + 1)
			if chei and len(chei) <= MAX_CHEI and chei_bune(chei):
				tinta = _c(rad, "home/root/.ssh/authorized_keys")
				vechi = [r for r in (_citeste_mic(tinta, MAX_CHEI) or b"").decode("ascii", "replace").splitlines() if r.strip()]
				noi = [r for r in chei.decode("ascii").splitlines() if r.strip() and not r.startswith("#") and r not in vechi]
				if noi:
					ssh = os.path.dirname(tinta)
					if not os.path.isdir(ssh):
						os.makedirs(ssh)
					os.chmod(ssh, 0o700)
					rest.scrie(tinta, "".join(r + "\n" for r in vechi + noi).encode("ascii"), 0o600)
					chei_noi = len(noi)
			else:
				note.append(Nota.N_("Cheile SSH din copie nu au forma obișnuită; nu s-au pus la loc."))
		# cheile gazdei SSH: o arhiva rea nu opreste restul (cheile proaspete ale imaginii raman)
		if acest and ARH_CHEI_GAZDA in d["md5"]:
			gazda, eroare = _citeste_arhiva(os.path.join(dosar, ARH_CHEI_GAZDA), _permis_chei_gazda,
				8 * MAX_CHEIE_GAZDA)
			if gazda is None:
				_jurnal("cheile gazdei SSH din copie nu se pot citi; raman cele ale imaginii")
				note.append(Nota.N_("Cheile SSH din copie nu au forma obișnuită; nu s-au pus la loc."))
			else:
				for nume, _m, date in gazda:
					tinta = _c(rad, nume)
					if not date or len(date) > MAX_CHEIE_GAZDA or os.path.islink(tinta):
						continue
					if _citeste_mic(tinta, MAX_CHEIE_GAZDA + 1) != date:
						rest.scrie(tinta, date, 0o600)
						gazda_puse += 1
					copie_rsa = _c(rad, COPIE_RSA_GAZDA)
					if nume == CHEI_GAZDA[0] and os.path.isfile(copie_rsa) and not os.path.islink(copie_rsa) 							and _citeste_mic(copie_rsa, MAX_CHEIE_GAZDA + 1) != date:
						rest.scrie(copie_rsa, date, 0o600)
		# certificatele CI+: numai cele care lipsesc acum (cele puse de om dupa imaginea noua raman); o arhiva rea nu
		# opreste restul
		if acest and ARH_CIPLUS in d["md5"]:
			ciplus, eroare = _citeste_arhiva(os.path.join(dosar, ARH_CIPLUS), _permis_ciplus, 8 * MAX_FISIER_CIPLUS)
			if ciplus is None:
				_jurnal("certificatele CI+ din copie nu se pot citi; nu le pun la loc")
				note.append(Nota.N_("Certificatele CI+ din copie nu au forma obișnuită; nu s-au pus la loc."))
			else:
				for nume, _m, date in ciplus:
					tinta = _c(rad, nume)
					if not date or len(date) > MAX_FISIER_CIPLUS or os.path.lexists(tinta):
						continue
					rest.scrie(tinta, date, 0o600)
					ciplus_puse += 1
		# 5. setarile omului din afara /etc/enigma2 (numai pe acest receptor; sursele de pachete dupa mutare, prin
		# scrierea lui HdsPachete)
		if parola_locala is not None:
			_pregateste_parola_locala(rad, parola_locala, rest)
			sistem_puse.append("parola")
		elif sistem and "ssh_fara_parola" in sistem and not regula_ssh_aleasa(d.get("versiune"), sistem["ssh_fara_parola"]):
			_jurnal("SSH: regula 'Fara parola in reteaua locala' oprita in copia %s, mai veche decat %s (nealeasa sigur de "
				"om): ramane cea a imaginii" % (d.get("versiune") or "?", ".".join(str(x) for x in VERSIUNE_FARA_PAROLA_PORNITA)))
		elif sistem and "ssh_fara_parola" in sistem:
			ssh = _modul_imagine("Components.HdsAccesSsh")
			tinta = _c(rad, FIS_REGULA_SSH)
			if ssh is not None and not os.path.islink(tinta):
				date = ssh.textRegula(sistem["ssh_fara_parola"]).encode("utf-8")
				vechi = _citeste_mic(tinta, 64 * 1024)
				# fara fisier PAM cere parola: la fel ca regula oprita
				if vechi != date and not (vechi is None and not sistem["ssh_fara_parola"]):
					rest.scrie(tinta, date, 0o644)
					sistem_puse.append("ssh")
		if parola_locala is None and sistem and "ftp_fara_parola" in sistem:
			P = _modul_imagine("Components.HdsParolaLocala")
			tinta = _c(rad, FIS_REGULA_FTP)
			if P is not None and not os.path.islink(tinta):
				date = P.textRegula(sistem["ftp_fara_parola"], "FTP").encode("utf-8")
				if _citeste_mic(tinta, 64 * 1024) != date:
					rest.scrie(tinta, date, 0o644)
					sistem_puse.append("ftp")
		if sistem and "poarta_implicita" in sistem:
			tinta = _c(rad, FIS_POARTA)
			date = sistem["poarta_implicita"].encode("ascii")
			if not os.path.islink(tinta) and _citeste_mic(tinta, 64) != date:
				rest.scrie(tinta, date, 0o644)
				sistem_puse.append("poarta")
	except Exception as eroare:
		canale.curata()
		rest.curata()
		profil.curata()
		_jurnal("pregatirea a cazut (%s), nu scriu nimic" % eroare.__class__.__name__)
		note.append(Nota.N_("Copia nu s-a putut pregăti pe receptor (memoria plină sau copia stricată); nu s-a pus nimic "
			"la loc."))
		return rez
	try:
		# canalele (si instantaneul), apoi semnele DAB+ ale trecerilor o singura data
		canale.muta()
		_jurnal("lista de canale si fisierele din etc/enigma2 scoase din copie: %d" % stare_canale["n"])
		if stare_canale["n"]:
			pus.append("canale")
		for s in SEMNE_O_DATA:
			cale = os.path.join(E, *s.split("/"))
			if os.path.exists(cale):
				os.remove(cale)
				_jurnal("DAB+: semnul %s scos; trecerea lui se face din nou la pornirea care urmeaza, si peste buchetele "
					"copiei" % s)
		if nou_settings is not None:
			# Enigma2 e oprit; intentia durabila reia perechea dupa o intrerupere.
			profil.muta()
			_sincronizeaza()
			# semnul garzii inaintea setarilor: o cadere de curent intre ele nu lasa setari unite fara garda
			A = _uptime()
			B = _boot_id(rad)
			semn = os.path.join(E, ".hds-setari-din-copie")
			_scrie_atomic(semn, ("%d\n%s\n" % (A, B) if B else "%d\n" % A).encode("ascii"), 0o644)
			if (_citeste_mic(semn, 64) or b"").split(b"\n", 1)[0] != str(A).encode("ascii"):
				raise IOError("semnul garzii")
			_sincronizeaza()
			_scrie_atomic(S, nou_settings, 0o644)
			pus.append("setari")
			_jurnal("setarile puse")
		rest.muta()
		if parola_locala is not None:
			for nume in (("eroare",) if parola_locala["pusa"] else ("parola", "hash")):
				cale = _c(rad, DOSAR_PAROLA + "/" + nume)
				if os.path.isfile(cale) and not os.path.islink(cale):
					os.remove(cale)
			from Components import HdsParolaLocala
			HdsParolaLocala.uitaAlegerea()
			_jurnal("parola din reteaua de acasa si bifele puse la loc")
		if retea_puse:
			pus.append("retea")
			rez["repornire"] = "ceruta"
			_jurnal("reteaua: %d fisiere puse la loc; adresa din copie vine la repornirea receptorului (nimic repornit "
				"acum)" % len(retea_puse))
		if masina:
			pus.append("masina")
			_jurnal("machine-id pus la loc")
		if chei_noi:
			pus.append("chei")
			_jurnal("cheile SSH: %d puse la loc" % chei_noi)
		if gazda_puse:
			if "chei" not in pus:
				pus.append("chei")
			_jurnal("cheile gazdei SSH: %d puse la loc (acelasi receptor)" % gazda_puse)
			if _reporneste_ssh(rad):
				_jurnal("SSH: dropbear repornit cu cheile din copie")
		if ciplus_puse:
			try:
				os.chmod(_c(rad, DOSAR_CIPLUS), 0o700)
			except OSError:
				pass
			pus.append("ciplus")
			_jurnal("certificatele CI+: %d puse la loc in /etc/ciplus (acelasi receptor)" % ciplus_puse)
		if "ssh" in sistem_puse:
			_jurnal("SSH: regula 'Fara parola in reteaua locala' pusa la loc: %s" % ("PORNITA (din reteaua de acasa se intra "
				"ca root fara parola)" if sistem["ssh_fara_parola"] else "oprita"))
		if "ftp" in sistem_puse:
			_jurnal("FTP: regula parolei din reteaua de acasa pusa la loc")
		if "poarta" in sistem_puse:
			_jurnal("reteaua: interfata implicita pusa la loc (/etc/default_gw)")
		if sistem and sistem.get("surse_pachete"):
			# unite cu cele de acum: o sursa adaugata dupa copie ramane (forum 1267)
			try:
				rez_surse = pune_surse_pachete(rad, [tuple(s) for s in sistem["surse_pachete"]])
			except Exception as eroare:
				rez_surse = None
				_jurnal("sursele de pachete adaugate de om: %s" % eroare.__class__.__name__)
			if rez_surse is None:
				_jurnal("sursele de pachete nu s-au scris")
			else:
				if rez_surse[0]:
					sistem_puse.append("surse")
				_jurnal("sursele de pachete adaugate de om: %d puse la loc, %d sarite (numele sau adresa exista deja, "
					"sau e un feed pus de imagine)" % rez_surse)
		if sistem and sistem.get("surse_alte"):
			try:
				fisiere_surse, surse_puse, surse_sarite = pune_surse_alte(rad, sistem["surse_alte"])
				if surse_puse and "surse" not in sistem_puse:
					sistem_puse.append("surse")
				_jurnal("sursele de pachete puse altfel de om: %d surse puse la loc in %d fisiere, %d sarite (fisierul, "
					"numele sau adresa exista deja)" % (surse_puse, fisiere_surse, surse_sarite))
			except Exception as eroare:
				_jurnal("sursele de pachete puse altfel de om nu s-au scris (%s)" % eroare.__class__.__name__)
		if sistem_puse:
			pus.append("sistem")
	except Exception as eroare:
		canale.curata()
		rest.curata()
		_jurnal("mutarea s-a oprit (%s)" % eroare.__class__.__name__)
		profil.curata()
		note.append(Nota.N_("Punerea la loc s-a întrerupt. Se reia la pornirea următoare."))
		return rez
	if (acest or portabil) and stare_canale["settings"] is not None:
		try:
			from Components import HdsLimbaRestaurare
			date_limba = dict((sistem or {}).get("limba") or
				HdsLimbaRestaurare.stare(rad, stare_canale["settings"]))
			date_limba["limba"] = HdsLimbaRestaurare._limba(rad, stare_canale["settings"])
			HdsLimbaRestaurare.pregateste(rad, date_limba)
		except Exception as eroare:
			# limba se poate alege si din meniu: o pregatire cazuta nu mai opreste modulele si pluginurile (inainte
			# punerea la loc ramanea neincheiata si se relua la fiecare pornire)
			_jurnal("pregatirea limbii: %s; restul merge mai departe" % eroare.__class__.__name__)
	# modulele de acces conditionat, la sfarsit (opkg poate dura); de pe alta baza a imaginii numai configurarile si
	# legaturile, pachetele intra in coada reinstalarii
	baza_alta = portabil or alta_baza(d, rad)
	if baza_alta:
		_jurnal("copia e de pe alta baza a imaginii (%s, acum %s): binarele ei nu se copiaza, pachetele se pun din nou "
			"din feeduri" % (d.get("versiune") or "?", versiune_imagine(rad)[1] or "?"))
	# modulul se porneste dupa cheile lui (chei-module.tar.gz), ca sa le citeasca de la prima pornire
	if acces:
		try:
			n, motive = _pune_acces(rad, acces, pachete, False, baza_alta)
			if n:
				pus.append("acces")
				_jurnal("modulele de acces conditionat: %d fisiere puse la loc" % n)
			note.extend(motive)
		except Exception as eroare:
			_jurnal("modulele de acces conditionat: %s" % eroare.__class__.__name__)
			note.append(Nota.N_("Modulele de acces condiționat nu s-au putut pune la loc."))
			return rez
	if chei_module:
		try:
			n, sarite = _pune_chei_module(rad, chei_module)
			if n and "acces" not in pus:
				pus.append("acces")
			_jurnal("cheile modulelor (/usr/keys, /var/keys): %d fisiere puse la loc, %d sarite" % (n, sarite))
		except Exception as eroare:
			_jurnal("cheile modulelor nu s-au pus la loc (%s); restul merge mai departe" % eroare.__class__.__name__)
	if acces and porneste_modulele and not baza_alta:
		_porneste_modulul(rad)
	# Datele necriptate si conturile pluginurilor urmeaza stickul.
	if d.get("pluginuri") and (acest or any(p["fisiere"] for p in meta_pluginuri)):
		try:
			pregateste_pluginuri(dosar, rad, baza_alta)
			n = _reinstalare().adauga(rad, [(p, "plugin") for p in d["pluginuri"]])
			pus.append("pluginuri")
			_jurnal("pluginurile din copie: %d, in coada reinstalarii: %d" % (len(d["pluginuri"]), n))
		except Exception as eroare:
			_jurnal("coada pluginurilor: %s" % eroare.__class__.__name__)
			note.append(Nota.N_("Pluginurile nu au putut fi pregătite. Se reia la pornirea următoare."))
			return rez
	if d.get('pluginuri_exacte') is not None:
		_reinstalare().adauga_exacta(rad, d['pluginuri_exacte'])
	try:
		nota = _reinstalare().nota_coada(rad)
		if nota:
			note.insert(0, nota)
	except Exception:
		pass
	_sincronizeaza()
	rez["ok"] = bool(pus)
	rez["incheiata"] = True
	try:
		from Components import HdsBluetoothRestaurare
		HdsBluetoothRestaurare.importa(rad or "/", fortat=True)
	except ImportError:
		pass
	_jurnal("randuri lamedb: %d; chei settings: %d" % (_numara_randuri(os.path.join(E, "lamedb")), _numara_chei(S)))
	try:
		if acest:
			_jurnal_criptate(rad)
		rez["nepus"] = _jurnal_rezumat(pus, nepus, acest, d, stare_canale["settings"], acces, sistem_refuzat, portabil)
	except Exception as eroare:
		_jurnal("rezumatul: %s" % eroare.__class__.__name__)
	return rez


def _curat_jurnal(valoare):
	"""O valoare de setare care nu e secreta (un cod de serviciu, o lista de coduri), fara semne ciudate, pentru jurnal."""
	return re.sub(r"[^A-Za-z0-9,_.-]", "", valoare or "")[:80]


def _jurnal_setari(copie_text, acum_text):
	"""In jurnal: serviciul si rezervele traducerii din setarile copiei (lipsa = ramane valoarea din fabrica a imaginii
	de acum), care SETARI_FIXE au rand in copie si ce PASTREZ ramane din setarile de acum. Numai coduri si nume."""
	valori = dict(_perechi(copie_text))
	serviciu = valori.get("config.hds_traducere.serviciu")
	if serviciu is None:
		T = _modul_imagine("Components.HdsTraducereSubtitrari")
		_jurnal("traducerea: serviciul nu e in copie, ramane cel din fabrica al imaginii (%s)"
			% _curat_jurnal(getattr(T, "SERVICIU_IMPLICIT", "?")))
	else:
		_jurnal("traducerea: serviciul din copie: %s" % _curat_jurnal(serviciu))
	if "config.hds_traducere.rezerve" in valori:
		_jurnal("traducerea: rezervele din copie: %s" % (_curat_jurnal(valori["config.hds_traducere.rezerve"]) or "niciuna"))
	lipsa = [c for c, _m in SETARI_FIXE if c not in valori]
	_jurnal("setarile scrise mereu: %d din %d in copie%s" % (len(SETARI_FIXE) - len(lipsa), len(SETARI_FIXE),
		(" (fara rand, raman cele din fabrica ale imaginii: %s)" % ", ".join(lipsa)) if lipsa else ""))
	acum = dict(_perechi(acum_text))
	pastrate = [k for k in PASTREZ if k in acum]
	if pastrate:
		_jurnal("din setarile de acum raman: %s" % ", ".join(pastrate))


def _jurnal_criptate(rad):
	"""In jurnal: daca fisierele criptate cu identitatea receptorului se pot citi acum, dupa machine-id pus la loc:
	cheile de traducere (versiunea plicului si serviciile care au cheie) si conturile subtitrarilor (cate campuri).
	Niciodata o valoare sau identitatea."""
	retea = _c(rad, "sys/class/net")
	cale = _c(rad, "etc/enigma2/hdsatelit/traducere-chei.bin")
	if not os.path.isfile(cale):
		_jurnal("cheile de traducere: nu sunt pe receptor")
	else:
		T = _modul_imagine("Components.HdsTraducereSubtitrari")
		if T is not None:
			chei = T.Chei(cale=cale, identitate=T.identitateAparat(retea, _c(rad, "sys/bus/mmc/devices")),
				identitate_veche=T.identitateVeche(retea, _c(rad, "etc/machine-id")))
			v = T.versiunePlic(_citeste_mic(cale, 64 * 1024) or b"")
			plic = ("plicul v%d" % v) if v else "fisierul nu e un plic al cheilor"
			servicii = sorted(chei.citeste())
			if servicii:
				_jurnal("cheile de traducere: se citesc pe acest receptor (%s); au cheie: %s" % (plic, ", ".join(servicii)))
			else:
				_jurnal("cheile de traducere: NU se citesc pe acest receptor (%s): la pornire se pun deoparte si trebuie "
					"puse din nou" % plic)
	cale = _c(rad, "etc/enigma2/hdsatelit/subtitrari-conturi.bin")
	if os.path.isfile(cale):
		K = _modul_imagine("Components.HdsSubtitrariInternet.conturi")
		if K is not None:
			campuri = K.Conturi(cale=cale, identitate=K.identitateAparat(retea, _c(rad, "etc/machine-id"))).citeste()
			_jurnal("conturile subtitrarilor: %s" % ("se citesc (%d campuri)" % len(campuri) if campuri
				else "NU se citesc pe acest receptor"))
	cale = _c(rad, "etc/enigma2/hdsatelit/retea-parole.bin")
	if os.path.isfile(cale):
		S = _modul_imagine("Components.HdsStocareRetea")
		T = _modul_imagine("Components.HdsTraducereSubtitrari")
		if S is not None and T is not None:
			ident = T.identitateAparat(retea, _c(rad, "sys/bus/mmc/devices"))
			n = len(S.Parole(cale=cale, identitate=(S.ETICHETA_PAROLE + ident) if ident else "").citeste())
			_jurnal("parolele locurilor din retea: %s" % ("se citesc (%d)" % n if n else "NU se citesc pe acest receptor: "
				"se scriu din nou la Locuri din retea"))


def _jurnal_rezumat(pus, nepus, acest, d, settings_copie, acces, sistem_refuzat, portabil=False):
	"""Rezumatul punerii la loc in jurnal: ce s-a pus si ce nu, cu motivul. Intoarce codurile celor nepuse (rezultat.json:
	numai nume)."""
	_jurnal("pus la loc: %s" % (", ".join(pus) or "nimic"))
	coduri = []
	randuri = []
	if nepus["tuxbox"]:
		coduri.append("tuxbox")
		randuri.append("etc/tuxbox: %d fisiere xml in copie, raman cele din imagine (ca trusa)" % nepus["tuxbox"])
	if nepus["semne"]:
		coduri.append("semne")
		randuri.append("%d semne ale imaginii vechi (porniri, probe, opriri automate)" % nepus["semne"])
	if not acest:
		coduri.append("alt-receptor")
		if portabil:
			randuri.append("mutare portabila: raman reteaua, identitatea, setarile hardware si cheile legate de receptor")
		else:
			randuri.append("copia e de pe alt receptor: setarile, reteaua, machine-id, cheile SSH, sistem.json, modulele de "
				"acces conditionat si %d fisiere ale receptorului" % nepus["proprii"])
	scoase = [k for k in SCOT if k in dict(_perechi(settings_copie))]
	if acest and scoase:
		coduri.append("setari-scoase")
		randuri.append("din setari: %s" % ", ".join(scoase))
	if acest and ARH_ACCES in d["md5"] and not acces:
		coduri.append("acces")
		randuri.append("modulele de acces conditionat (copia lor refuzata)")
	if sistem_refuzat:
		coduri.append("sistem")
		randuri.append("sistem.json (refuzat)")
	_jurnal("nepus: %s" % ("; ".join(randuri) or "nimic"))
	return coduri


def _numara_randuri(cale):
	date = _citeste_mic(cale, 64 * 1024 * 1024)
	return date.count(b"\n") if date else 0


def _numara_chei(cale):
	date = _citeste_mic(cale, 8 * 1024 * 1024)
	return sum(1 for r in (date or b"").splitlines() if b"=" in r)


def _pune_acces(rad, membri, pachete, porneste_modulele, baza_alta=False):
	"""Pune la loc modulele de acces conditionat. Intoarce (numarul fisierelor puse, notele pentru ecran).
	baza_alta: copia e de pe alta baza a imaginii; atunci se pun numai configurarile modulelor (octet cu octet, fara sa
	fie citite) si legaturile de pornire, iar numele pachetelor intra in coada reinstalarii (Components/HdsReinstalare.py);
	nici .ipk-ul vechi, nici programele, scripturile sau informatiile opkg ale lui nu se pun."""
	if baza_alta:
		return _pune_acces_alta_baza(rad, membri, pachete)
	panouri = _panouri_arhiva(membri)
	de_panou = set(n for p in panouri for n in _fisiere_panou(p))
	for name in de_panou:
		if os.path.realpath(_c(rad, name)) != os.path.abspath(_c(rad, name)):
			raise ValueError("panel restore symlink")
	note = []
	pus = 0
	feluri = feluri_acces(rad)
	programe = _dosare_programe(feluri)
	opkg = os.environ.get("HDS_OPKG") or (_c(rad, "usr/bin/opkg") if rad == "/" else "")
	instalate = set()
	date_dupa_nume = dict((n, (m, date)) for n, m, date in membri)
	# CPS0612A: dependintele modulelor (numai .ipk) pe care imaginea noua le are deja nu se ating
	dependinte = [p for p in pachete if p.get("dependinta")]
	module_copie = [p for p in pachete if not p.get("dependinta")]
	deja = set()
	if dependinte:
		try:
			deja = _reinstalare().instalate(rad) & set(p["nume"] for p in dependinte)
		except Exception as eroare:
			_jurnal("dependintele modulelor: starea opkg: %s" % eroare.__class__.__name__)
	for p in pachete:
		ipk = p.get("ipk")
		if p["nume"] in deja:
			continue
		if ipk and ipk in date_dupa_nume and opkg and os.path.isfile(opkg):
			d = os.path.join(dosar_restaurare(rad), "ipk")
			os.makedirs(d, exist_ok=True)
			cale = os.path.join(d, os.path.basename(ipk))
			_scrie_atomic(cale, date_dupa_nume[ipk][1], 0o600)
			try:
				import subprocess
				r = subprocess.run([opkg, "install", cale], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
					timeout=180)
				if r.returncode == 0:
					instalate.add(p["nume"])
			except Exception:
				pass
			try:
				os.remove(cale)
			except OSError:
				pass
	# fisierele pachetelor neinstalate prin opkg: numai unde imaginea nu are deja un fisier (afara de programele si
	# scripturile modulelor si de informatiile opkg ale pachetului)
	pachet_al = {}
	for nume, _m, date in membri:
		mm = re.match(r"^var/lib/opkg/info/(.+)\.list$", nume)
		if mm and date is not None:
			for rand in date.decode("utf-8", "replace").splitlines():
				norm = _normalizat(rand.split("\t", 1)[0].strip().lstrip("/"))
				if norm:
					pachet_al[norm] = mm.group(1)
	sarite = 0
	for nume, m, date in membri:
		if nume.startswith(META_ACCES):
			continue
		pachet = pachet_al.get(nume)
		mm = re.match(r"^var/lib/opkg/info/(.+)\.[a-z0-9]+$", nume)
		if mm:
			pachet = mm.group(1)
		if pachet in instalate and not nume.startswith(DOSAR_CONFIG_ACCES):
			continue
		tinta = _c(rad, nume)
		if m.isdir():
			if not os.path.isdir(tinta) and not os.path.lexists(tinta):
				os.makedirs(tinta)
			continue
		if m.issym():
			if os.path.lexists(tinta) and not os.path.islink(tinta):
				continue
			d = os.path.dirname(tinta)
			if not os.path.isdir(d):
				os.makedirs(d)
			nou = tinta + ".hds-nou"
			try:
				os.remove(nou)
			except OSError:
				pass
			os.symlink(m.linkname, nou)
			os.replace(nou, tinta)
			pus += 1
			continue
		e_program = bool(programe) and nume.startswith(programe)
		s = TIPAR_SCRIPT_ACCES.match(nume)
		# Instalarea declarata de panou revine intreaga la copia verificata, inclusiv programul si scriptul.
		suprascrie = (e_program or nume in de_panou or nume.startswith(DOSAR_CONFIG_ACCES)
			or (s is not None and s.group(1) in feluri) or nume.startswith("var/lib/opkg/info/"))
		if os.path.lexists(tinta) and (not suprascrie or os.path.islink(tinta) or os.path.isdir(tinta)):
			sarite += 1
			continue
		d = os.path.dirname(tinta)
		if not os.path.isdir(d):
			os.makedirs(d)
		_scrie_atomic(tinta, date, _mod_fisier(m, 0o755 if e_program else 0o644))
		pus += 1
	if sarite:
		note.append(Nota.ngettext("%d fișier al modulelor exista deja în imagine și a rămas al imaginii.",
			"%d fișiere ale modulelor existau deja în imagine și au rămas ale imaginii.", sarite))
	# pachetele puse din fisiere: trecute in starea opkg, ca opkg sa stie de ele
	status = _c(rad, "var/lib/opkg/status")
	if os.path.isdir(os.path.dirname(status)):
		vechi = (_citeste_mic(status, 8 * 1024 * 1024) or b"").decode("utf-8", "replace")
		adaugat = vechi
		for p in pachete:
			if p["nume"] in instalate or not p.get("strofa"):
				continue
			if re.search(r"^Package:\s*%s\s*$" % re.escape(p["nume"]), adaugat, re.M):
				continue
			adaugat = adaugat.rstrip("\n") + ("\n\n" if adaugat.strip() else "") + str(p["strofa"]).strip("\n") + "\n"
		if adaugat != vechi:
			_scrie_atomic(status, adaugat.encode("utf-8"), 0o644)
	# programele sau scripturile modulelor puse din copie (module puse fara opkg): modulul e pe receptor, nu se intreaba
	are_programe = any(_e_fisier_de_acces(n, feluri) for n, m, _d in membri if not m.isdir())
	_coada_module_lipsa(rad, membri, module_copie, [p["nume"] for p in module_copie], intrebari=not are_programe)
	if dependinte:
		_jurnal("dependintele modulelor din copie: %s; deja in imagine: %s; puse acum din copie: %s" % (
			", ".join(p["nume"] for p in dependinte), ", ".join(sorted(deja)) or "-",
			", ".join(sorted(instalate & set(p["nume"] for p in dependinte))) or "-"))
	_verifica_dependinte(rad, membri, pachete)
	if porneste_modulele:
		_porneste_modulul(rad)
	return pus, note


def _harta_biblioteci(rad):
	"""{biblioteca: pachet} fara retea: harta imaginii (campul "biblioteci" din HdsModuleLipsa.HARTA, facuta la constructie
	din pachetele feedului) si HdsModuleLipsa.BIBLIOTECI peste ea. {} cand nu se poate citi."""
	h = {}
	try:
		try:
			from Components import HdsModuleLipsa as M
		except ImportError:  # probe pe PC
			import HdsModuleLipsa as M
		date = json.loads((_citeste_mic(_c(rad, M.HARTA.lstrip("/")), 1024 * 1024) or b"{}").decode("utf-8"))
		if isinstance(date, dict) and isinstance(date.get("biblioteci"), dict):
			h.update((b, p) for b, p in date["biblioteci"].items()
				if isinstance(b, str) and isinstance(p, str) and TIPAR_PACHET.match(p))
		h.update(M.BIBLIOTECI)
	except Exception as eroare:
		_jurnal("harta bibliotecilor: %s" % eroare.__class__.__name__)
	return h


def _verifica_dependinte(rad, membri, pachete):
	"""CPS0612A: dupa punerea la loc pe aceeasi baza, programele si bibliotecile modulelor din copie (fisierele ELF din usr/
	ale arhivei, numai antetul, nimic rulat) au tot ce cer (DT_NEEDED, in lib/ sau usr/lib/)? Fiecare biblioteca lipsa se
	spune in jurnal; pachetul care o da (dependinta din copie, harta imaginii, HdsModuleLipsa.BIBLIOTECI) intra in coada
	reinstalarii ca HdsReinstalare.FEL_DEPENDINTA: dupa pornirea interfetei se pune din feed, apoi modulul ales porneste.
	Fara retea atunci, se reincearca la pornirile urmatoare (HdsReinstalare). Nimic aratat pe ecran in plus. Intoarce
	numele puse in coada; nu arunca."""
	try:
		lipsa = {}
		for nume, m, _d in membri:
			if not m.isreg() or nume.startswith(META_ACCES) or not nume.startswith("usr/"):
				continue
			for b in _biblioteci_cerute(rad, nume):
				if not any(os.path.exists(_c(rad, d + b)) for d in DOSARE_BIBLIOTECI):
					lipsa.setdefault(b, []).append(nume)
		if not lipsa:
			if any(p.get("dependinta") for p in pachete):
				_jurnal("modulele de acces din copie au toate bibliotecile")
			return []
		harta = _harta_biblioteci(rad)
		for p in pachete:
			if p.get("dependinta") and TIPAR_PACHET.match(p.get("nume") or ""):
				for b in p.get("biblioteci") or []:
					if isinstance(b, str):
						harta[b] = p["nume"]
		R = _reinstalare()
		acum = R.instalate(rad)
		de_pus = []
		for b in sorted(lipsa):
			p = harta.get(b)
			cine = ", ".join("/" + n for n in sorted(lipsa[b])[:4])
			if not p:
				_jurnal("modulele de acces din copie: lipseste biblioteca %s (cerut de %s); nu stiu ce pachet o da" % (b, cine))
			elif p in acum:
				_jurnal("modulele de acces din copie: lipseste biblioteca %s (cerut de %s), desi pachetul %s e instalat"
					% (b, cine, p))
			else:
				_jurnal("modulele de acces din copie: lipseste biblioteca %s (cerut de %s); pachetul %s se pune din feed"
					% (b, cine, p))
				if p not in de_pus:
					de_pus.append(p)
		if de_pus:
			R.adauga(rad, [(p, R.FEL_DEPENDINTA) for p in de_pus])
		return de_pus
	except Exception as eroare:
		_jurnal("verificarea bibliotecilor modulelor: %s" % eroare.__class__.__name__)
		return []


def _legaturi_alese(membri):
	"""{rel: tinta} pentru legaturile de pornire ale modulelor din copie (etc/init.d/<fel>, etc/rcN.d)."""
	return dict((n, m.linkname) for n, m, _d in membri
		if m.issym() and (TIPAR_LEGATURA_ALEASA.match(n) or TIPAR_LEGATURA_RC.match(n)))


def _coada_module_lipsa(rad, membri, pachete, de_verificat, intrebari=True):
	"""0.7.6 (RSC, asistenta 430032: 23 de fisiere ale modulelor puse la loc, dar niciun modul instalat). Dupa punere:
	pachetele copiei din `de_verificat` care tot nu sunt instalate (copie fara strofa sau fara .ipk, opkg cazut) intra
	in coada reinstalarii (din feed, si sub numele nostru: HdsReinstalare.tinta_acces); modulele pe care copia le are
	numai prin configurari (etc/tuxbox/config/<modul>.conf ..., fara niciun pachet de modul in copie; de pilda puse de
	un panou) intra numai la intrebare (Da pe televizor si in pagina web), daca feedul le are si niciun pachet al
	aceluiasi modul nu e instalat. Cand copia are pachete de module, ele sunt modulele omului: configurarile altor
	module raman numai fisiere. intrebari=False: copia a adus programele modulelor (puse fara opkg, aceeasi baza), deci
	modulul e pe receptor si nu se intreaba nimic. Intoarce cate nume au intrat."""
	try:
		R = _reinstalare()
		acum = R.instalate(rad)
		lipsa = [n for n in de_verificat if TIPAR_PACHET.match(n or "") and n not in acum]
		familii_instalate = set(R.familie_modul(n) for n in acum)
		familii = set()
		for nume, m, _d in ([] if pachete or not intrebari else membri):
			# fisierele de chei (*.key) sunt ale tuturor modulelor, nu spun care modul era folosit
			if nume.startswith(DOSAR_CONFIG_ACCES) and not m.isdir() and not m.issym() \
					and not nume.lower().endswith(".key"):
				f = R.familie_modul(os.path.basename(nume))
				if f and f not in familii_instalate:
					familii.add(f)
		# numai numele modulului: HdsReinstalare.pachet_din_feed afla pachetul lui din feed
		de_intrebat = [f for f in sorted(familii) if TIPAR_PACHET.match(f)]
		if not lipsa and not de_intrebat:
			return 0
		n = R.adauga(rad, [(x, R.FEL_ACCES) for x in lipsa] + [(x, R.FEL_ACCES_INTREBARE) for x in de_intrebat],
			_legaturi_alese(membri))
		_jurnal("modulele de acces din copie: %d pachete neinstalate dupa punere, %d module numai cu configurari (%s); "
			"in coada reinstalarii: %d" % (len(lipsa), len(de_intrebat), ", ".join(sorted(familii)) or "-", n))
		return n
	except Exception as eroare:
		_jurnal("coada modulelor de acces: %s" % eroare.__class__.__name__)
		return 0


def _pune_acces_alta_baza(rad, membri, pachete):
	"""_pune_acces pentru o copie de pe alta baza a imaginii: configurarile (etc/tuxbox/config) scrise ca atare,
	legaturile alese si numele pachetelor in coada reinstalarii. Intoarce (fisiere de configurare puse, note)."""
	pus = 0
	legaturi = {}
	sarite = 0
	for nume, m, date in membri:
		if nume.startswith(META_ACCES) or m.isdir():
			continue
		if m.issym():
			if TIPAR_LEGATURA_ALEASA.match(nume) or TIPAR_LEGATURA_RC.match(nume):
				legaturi[nume] = m.linkname
			continue
		if not nume.startswith(DOSAR_CONFIG_ACCES) or date is None:
			sarite += 1
			continue
		tinta = _c(rad, nume)
		if os.path.islink(tinta) or os.path.isdir(tinta):
			continue
		d = os.path.dirname(tinta)
		if not os.path.isdir(d):
			os.makedirs(d)
		_scrie_atomic(tinta, date, _mod_fisier(m, 0o644))
		pus += 1
	# CPS0612A: dependintele modulelor nu intra ca module; instalarea modulului din feed le aduce pe cele potrivite bazei
	nume_pachete = [p["nume"] for p in pachete if TIPAR_PACHET.match(p.get("nume") or "") and not p.get("dependinta")]
	n = _reinstalare().adauga(rad, [(p, "acces") for p in nume_pachete], legaturi)
	_jurnal("modulele de acces de pe alta baza: %d fisiere de configurare puse ca atare, %d fisiere ale pachetelor "
		"lasate (binarele bazei vechi), %d pachete in coada reinstalarii" % (pus, sarite, n))
	_coada_module_lipsa(rad, membri, [p for p in pachete if not p.get("dependinta")], [])
	return pus, []


def _porneste_modulul(rad):
	"""Scriptul ales al fiecarui fel (/etc/init.d/<fel>, felurile in ordinea lui feluri_acces: intai al modulelor
	obisnuite), pornit direct cu "start", fara interpretor de comenzi, cu termen; numai daca legatura arata spre un
	script <fel>.<x> care nu e cel gol."""
	import subprocess
	feluri = feluri_acces(rad)
	pornite = set()
	for fel in feluri:
		legatura = _c(rad, "etc/init.d/" + fel)
		tinta = _citeste_legatura(legatura)
		if not tinta or not _legatura_buna("etc/init.d/" + fel, tinta, feluri) or tinta.endswith("." + SUFIX_GOL_ACCES):
			continue
		script = _c(rad, "etc/init.d/" + tinta)
		if os.path.isfile(script) and os.access(script, os.X_OK):
			pornite.add("etc/init.d/" + tinta)
			try:
				subprocess.run([script, "start"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
					start_new_session=True)
			except Exception:
				pass

	for p in _panouri_copie(rad):
		if not p["porneste"] or p["script"] in pornite:
			continue
		pornite.add(p["script"])
		try:
			subprocess.run([_c(rad, p["script"]), "start"], timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
		except (OSError, subprocess.SubprocessError) as error:
			_jurnal("panel start: %s" % type(error).__name__)


# ---------------------------------------------------------------- pornirea (din enigma2.sh)

def _scrie_rezultat(rad, rez):
	note = rez.get("note")
	if isinstance(note, list) and any(isinstance(n, Nota) for n in note):
		# langa textul notelor si forma lor netradusa, cate una pentru fiecare (texte_note); o rescriere a rezultatului
		# citit de pe disc (note simple, ca in _arata_rezultatul) pastreaza note_forma de atunci
		rez = dict(rez, note_forma=[n.forma if isinstance(n, Nota) else str(n) for n in note])
	d = dosar_restaurare(rad)
	os.makedirs(d, exist_ok=True)
	_scrie_atomic(os.path.join(d, REZULTAT), json.dumps(rez, ensure_ascii=True, sort_keys=True).encode("ascii"), 0o600)


def citeste_rezultat(rad=None):
	date = _citeste_mic(os.path.join(dosar_restaurare(rad), REZULTAT), 64 * 1024)
	if not date:
		return None
	try:
		rez = json.loads(date.decode("ascii"))
	except (ValueError, UnicodeDecodeError):
		return None
	return rez if isinstance(rez, dict) else None


def _atinge(cale):
	with open(cale, "ab"):
		pass


def cere_punerea(id_copie, lista=None, rad=None, cu_iptv=False):
	"""Cererea de punere la loc, facuta la urmatoarea pornire a interfetei (enigma2.sh). (ok, mesaj)."""
	rad = radacina(rad)
	lista = copii(rad=rad) if lista is None else lista
	c = copie_dupa_id(id_copie, lista)
	if c is None or citeste_descriere(c["id"]) is None:
		return False, _("Copia nu mai este pe mediu.")
	d = dosar_restaurare(rad)
	try:
		os.makedirs(d, exist_ok=True)
		_scrie_atomic(os.path.join(d, CERERE), (c["id"] + ("\nIPTV\n" if cu_iptv else "\n")).encode("utf-8", "surrogateescape"), 0o600)
	except OSError as eroare:
		return False, _("Cererea nu s-a putut scrie (%s).") % (eroare.strerror or eroare.__class__.__name__)
	return True, _("Copia se pune la loc la repornirea interfeței.")


def anuleaza_cererea(rad=None):
	try:
		os.remove(os.path.join(dosar_restaurare(rad), CERERE))
	except OSError:
		pass


def _blocuri_nemontate():
	"""Discurile USB (sd*) vazute de nucleu care nu au inca nicio partitie montata."""
	try:
		discuri = [n for n in os.listdir("/sys/block") if n.startswith("sd")]
	except OSError:
		return False
	try:
		with open("/proc/mounts", "r", encoding="utf-8", errors="replace") as f:
			montate = f.read()
	except OSError:
		montate = ""
	for disc in discuri:
		if "/dev/" + disc not in montate:
			return True
	return False


def _cea_mai_noua(rad):
	"""Copia scrierii online, altfel regula veche: acest receptor, apoi acelasi model. Copia numita intr-un scriere.json
	(facuta chiar inainte de scrierea imaginii) vine cu "din_scriere": True: numai ea opreste asteptarea stickurilor la
	prima pornire (pornire)."""
	toate = copii(rad=rad)
	model = model_aici(rad)
	versiune = versiune_imagine(rad)[1]
	# La actualizarea online data ceasului nu alege copia: identitatea din scriere.json o face.
	scrieri = []
	for m in medii(rad):
		date = _citeste_mic(os.path.join(m["punct"], "hdsatelit", "imagine-noua", "scriere.json"), MAX_DESCRIERE + 1)
		try:
			s = json.loads(date.decode("utf-8")) if date and len(date) <= MAX_DESCRIERE else {}
			if isinstance(s, dict) and isinstance(s.get("copie"), dict) and isinstance(s.get("cand"), int) \
					and (not versiune or s.get("versiune") == versiune):
				scrieri.append(s)
		except (ValueError, UnicodeError):
			pass
	for s in sorted(scrieri, key=lambda s: s["cand"], reverse=True):
		for c in toate:
			try:
				if c["acest"] and identitate_copie(c["id"]) == s["copie"]:
					return dict(c, din_scriere=True), toate
			except (OSError, ValueError):
				continue
	for c in toate:
		if c["acest"]:
			return c, toate
	for c in toate:
		if c["model"] == model:
			return c, toate
	return None, toate


def identitate_copie(dosar):
	d = citeste_descriere(dosar)
	if d is None:
		raise ValueError("copie fara descriere")
	return {"nume": os.path.basename(dosar.rstrip("/\\")), "descriere": _md5(os.path.join(dosar, DESCRIERE)),
		"amprenta": d["amprenta"], "model": d["model"]}


def _incheie_restaurarea(rad, rez):
	_scrie_rezultat(rad, rez)
	if not rez.get("incheiata"):
		return
	d = dosar_restaurare(rad)
	_atinge(os.path.join(d, SEMN_GATA))
	_atinge(os.path.join(d, SEMN_PRIMA))
	_sincronizeaza()
	try:
		os.remove(os.path.join(d, SEMN_INCEPUT))
	except FileNotFoundError:
		pass
	_sincronizeaza()


def _reia_restaurarea(rad, asteapta):
	cale = os.path.join(dosar_restaurare(rad), SEMN_INCEPUT)
	if not os.path.exists(cale):
		return False
	try:
		date = _citeste_mic(cale, MAX_DESCRIERE) or b""
		semn = json.loads(date.decode("ascii"))
		if not isinstance(semn, dict) or not isinstance(semn.get("copie"), str) or not re.fullmatch(r"[0-9a-f]{32}", semn.get("descriere", "")):
			raise ValueError()
	except (ValueError, TypeError, UnicodeError):
		_jurnal("marcajul restaurarii nu e bun; ramane pentru verificare")
		return True
	inceput = time.time()
	while True:
		candidati = [semn["copie"]] + [c["id"] for c in copii(rad=rad)]
		for dosar in dict.fromkeys(candidati):
			if os.path.isfile(os.path.join(dosar, DESCRIERE)) and _md5(os.path.join(dosar, DESCRIERE)) == semn["descriere"]:
				_jurnal("reiau restaurarea intrerupta inainte de scurtatura settings")
				rez = pune_la_loc(dosar, rad, semn.get("motiv", "automat"), cu_iptv=semn.get("cu_iptv") is True)
				_incheie_restaurarea(rad, rez)
				cerere = os.path.join(dosar_restaurare(rad), CERERE)
				if rez.get("incheiata") and _citeste_cerere(cerere)[0] == semn["copie"]:
					anuleaza_cererea(rad)
				return True
		if not asteapta or time.time() - inceput >= ASTEPTARE_MEDII_S:
			_jurnal("copia restaurarii intrerupte nu e pe mediu; reiau cand revine")
			return True
		time.sleep(1)


def _marcheaza_alta_imagine(rad):
	"""Prima pornire fara copie HD Satelit: dupa pornirea sesiunii se cauta copia altei imagini
	si se intreaba daca se aduce (Components/HdsImportAltaImagine.py). Aici numai semnul, fara alta cautare,
	ca pornirea sa nu se lungeasca."""
	try:
		from Components import HdsImportAltaImagine
		if HdsImportAltaImagine.marcheaza_cautarea(rad):
			_jurnal("dupa pornirea interfetei se cauta o copie a altei imagini")
	except Exception as eroare:
		_jurnal("semnul copiei altei imagini: %s" % eroare.__class__.__name__)


_TIPAR_OPRITA = "SSH: regula 'Fara parola in reteaua locala' pusa la loc: oprita"
_TIPAR_BAZA = re.compile(r"copia e de pe alta baza a imaginii \((\d{1,3}\.\d{1,3}\.\d{1,3}),")


def _parola_ssh_automata(rad, ssh):
	"""True numai fara parola pusa sau cu dovada parolei facute la prima pornire."""
	shadow = _citeste_mic(_c(rad, ssh.CALE_SHADOW.lstrip("/")), 64 * 1024)
	if shadow is None:
		return False
	for rand in shadow.decode("utf-8", "replace").splitlines():
		parti = rand.split(":")
		if parti[0] == "root" and len(parti) > 1:
			hash_root = parti[1]
			break
	else:
		return False
	if hash_root in ("", "*"):
		return True
	# Un hash blocat poate fi tot parola aleasa de om.
	if hash_root[:1] in ("!", "*"):
		return False
	tinut = _citeste_mic(_c(rad, ssh.CALE_HASH.lstrip("/")), 512)
	if tinut is None or tinut.decode("utf-8", "replace").strip() != hash_root:
		return False
	try:
		with open(_c(rad, ssh.CALE_JURNAL.lstrip("/")), "rb") as f:
			f.seek(0, 2)
			f.seek(max(0, f.tell() - 1024 * 1024))
			jurnal = f.read().decode("utf-8", "replace")
	except (OSError, IOError):
		return False
	prima = jurnal.rfind("parola lui root facuta la prima pornire (era:")
	aleasa = max(jurnal.rfind("parola lui root schimbata ("),
		jurnal.rfind("root are deja o parola; nu fac alta"))
	return prima >= 0 and prima > aleasa


def repara_regula_ssh(rad=None):
	"""Repara o singura data numai regula dovedita ca fiind scrisa de ultima restaurare veche.
	O alegere din televizor sau web, o parola proprie sau o urma nesigura pastreaza regula oprita.
	Dupa semnul SEMN_REGULA_SSH face numai un stat. Intoarce True cand a pornit regula; nu arunca."""
	rad = radacina(rad)
	semn = os.path.join(dosar_restaurare(rad), SEMN_REGULA_SSH)
	if os.path.exists(semn):
		return False
	pornita = False
	try:
		jurnal = ""
		try:
			with open(cale_jurnal(rad), "rb") as f:
				f.seek(0, 2)
				f.seek(max(0, f.tell() - 1024 * 1024))
				jurnal = f.read().decode("utf-8", "replace")
		except (OSError, IOError):
			pass
		poz = jurnal.rfind(_TIPAR_OPRITA)
		if poz >= 0:
			inceput = jurnal.rfind("=== ", 0, poz)
			sfarsit = jurnal.find("=== ", poz)
			bloc = jurnal[max(inceput, 0):sfarsit if sfarsit >= 0 else len(jurnal)]
			rezultat = citeste_rezultat(rad) or {}
			m = _TIPAR_BAZA.search(bloc)
			if m:
				versiune = m.group(1)
			else:
				versiune = str((rezultat.get("copie") or {}).get("versiune") or "")
			ssh = _modul_imagine("Components.HdsAccesSsh")
			tinta = _c(rad, FIS_REGULA_SSH)
			# Un bloc ulterior poate sa nu fi atins SSH. Textul singur nu dovedeste cine l-a scris.
			dovada_scrierii = False
			if sfarsit < 0 and inceput >= 0 and rezultat.get("incheiata") is True:
				try:
					cale_rezultat = os.path.join(dosar_restaurare(rad), REZULTAT)
					dovada_scrierii = (not os.path.islink(cale_rezultat)
						and os.stat(tinta).st_mtime_ns < os.stat(cale_rezultat).st_mtime_ns)
				except OSError:
					pass
			if (versiune_tuplu(versiune) is not None and not regula_ssh_aleasa(versiune, False)
					and ssh is not None and not os.path.islink(tinta)
					and dovada_scrierii and not os.path.lexists(_c(rad, ssh.CALE_ALEGERE.lstrip("/")))
					and _parola_ssh_automata(rad, ssh)
					and _citeste_mic(tinta, 64 * 1024) == ssh.textRegula(False).encode("utf-8")):
				_scrie_atomic(tinta, ssh.textRegula(True).encode("utf-8"), 0o644)
				pornita = True
				_jurnal("SSH: regula 'Fara parola in reteaua locala' oprita la punerea copiei %s (nealeasa sigur de om): "
					"PORNITA, ca in imagine" % (_curat_jurnal(versiune) or "?"))
		os.makedirs(os.path.dirname(semn), exist_ok=True)
		_atinge(semn)
	except Exception as eroare:
		_jurnal("regula SSH: %s" % eroare.__class__.__name__)
	return pornita


def _arata_spre_intern(rad, d):
	"""True cand o cerere sau o restaurare intrerupta arata o copie din locul intern (MIG0312A)."""
	p = punct_intern(rad)
	if not p:
		return False
	for nume in (CERERE, SEMN_INCEPUT):
		date = (_citeste_mic(os.path.join(d, nume), MAX_DESCRIERE) or b"").decode("utf-8", "surrogateescape")
		if p + "/" in date:
			return True
	return False


def _cere_locul_intern(rad, d):
	"""True cand pornire() are nevoie de locul intern (MIG0312A): prima pornire a imaginii (semnul ei lipseste), sau o
	cerere ori o restaurare intrerupta care arata o copie de acolo."""
	if not punct_intern(rad):
		return False
	return not os.path.exists(os.path.join(d, SEMN_PRIMA)) or _arata_spre_intern(rad, d)


def pornire(rad=None, asteapta=True):
	"""Chemata din enigma2.sh inainte de enigma2: cererea din meniu sau web, altfel prima pornire a imaginii.
	Intoarce 0 mereu (pornirea receptorului nu depinde de copie). Locul intern al scrierii fara stick (MIG0312A) se
	monteaza numai cand e nevoie si ramane montat numai cand are un scriere.json (il verifica interfata, HdsImagineOnline)."""
	rad = radacina(rad)
	d = dosar_restaurare(rad)
	try:
		os.makedirs(d, exist_ok=True)
	except OSError:
		return 0
	intern = None
	try:
		if _cere_locul_intern(rad, d):
			intern = monteaza_loc_intern(rad)
			if intern and not _are_scriere(intern) and not _arata_spre_intern(rad, d):
				# nicio scriere fara stick de verificat: o copie mai veche de acolo nu se alege singura la prima pornire
				demonteaza_loc_intern(rad)
				intern = None
			elif intern:
				_jurnal("locul intern din memorie montat in %s (scrierea fara stick)" % intern)
	except Exception as eroare:
		_jurnal("locul intern din memorie: %s" % eroare.__class__.__name__)
	try:
		return _pornire(rad, d, asteapta)
	finally:
		if intern and not _are_scriere(intern):
			demonteaza_loc_intern(rad)


def _pornire(rad, d, asteapta):
	if _reia_restaurarea(rad, asteapta):
		return 0
	cerere = os.path.join(d, CERERE)
	if os.path.isfile(cerere):
		dosar, cu_iptv = _citeste_cerere(cerere)
		if not os.path.isfile(os.path.join(dosar, DESCRIERE)):
			anuleaza_cererea(rad)
			_jurnal("cererea arata spre o copie care nu mai e pe mediu, nu scriu nimic")
			_scrie_rezultat(rad, {"ok": False, "pus": [], "note": [Nota.N_("Copia aleasă nu mai era pe mediu la repornire; "
				"nu s-a pus nimic la loc.")], "repornire": "nu", "aratat": False, "motiv": "cerere",
				"cand": int(time.time()), "copie": {}})
			return 0
		_jurnal("=== %s, cererea din meniu sau web" % time.strftime("%Y-%m-%d %H:%M:%S"))
		rez = pune_la_loc(dosar, rad, "cerere", cu_iptv=cu_iptv)
		_incheie_restaurarea(rad, rez)
		if rez.get("incheiata"):
			anuleaza_cererea(rad)
		return 0
	prima = os.path.join(d, SEMN_PRIMA)
	if os.path.exists(prima):
		return 0
	gata = os.path.join(d, SEMN_GATA)
	if os.path.exists(gata) or os.path.exists(_c(rad, "etc/enigma2/settings")):
		_atinge(prima)
		return 0
	_jurnal("=== %s, prima pornire a imaginii, caut o copie a setarilor" % time.strftime("%Y-%m-%d %H:%M:%S"))
	reincearca = False
	try:
		inceput = time.time()
		anuntat = False
		while True:
			aleasa, toate = _cea_mai_noua(rad)
			# numai copia facuta chiar inainte de scrierea imaginii (scriere.json) opreste asteptarea pe loc. O alta copie a
			# receptorului, mai veche, de pe un disc montat mai repede, nu: stickul cu scriere.json poate veni dupa ea, iar o
			# copie veche pusa acum ar ramane (09.11.2026, darog69: un disc USB cu multe partitii si un stick)
			if aleasa is not None and (aleasa.get("din_scriere") or not asteapta):
				break
			if not asteapta:
				break
			if time.time() - inceput >= ASTEPTARE_MEDII_S:
				break
			if not _blocuri_nemontate() and _uptime() >= UPTIME_MEDII_S:
				break
			if aleasa is not None and not anuntat:
				anuntat = True
				_jurnal("am gasit copia %s; astept si stickurile inca nemontate, poate e acolo copia facuta inainte de "
					"instalare" % os.path.basename(aleasa["id"]))
			time.sleep(1)
		if aleasa is None:
			_jurnal("nicio copie a acestui model pe mediile montate (%d copii gasite)" % len(toate))
			_marcheaza_alta_imagine(rad)
			return 0
		_jurnal("copia aleasa: %s (%s%s)" % (os.path.basename(aleasa["id"]), "acest receptor" if aleasa["acest"]
			else "alt receptor", ", facuta inainte de instalarea imaginii" if aleasa.get("din_scriere") else ""))
		rez = pune_la_loc(aleasa["id"], rad, "automat")
		reincearca = rez.get("reincearca", False)
		_incheie_restaurarea(rad, rez)
		return 0
	finally:
		# semnul primei porniri se scrie si dupa o eroare neprinsa (un stick sau o copie ciudata): altfel cautarea s-ar
		# relua la fiecare pornire
		try:
			if not reincearca and not os.path.exists(os.path.join(d, SEMN_INCEPUT)):
				_atinge(prima)
		except OSError:
			pass


# ---------------------------------------------------------------- textele rezultatului

def texte_puse(pus):
	nume = {
		"canale": _("canalele, buchetele și listele DAB+ și DVB-T2"),
		"setari": _("setările"),
		"retea": _("rețeaua și Wi-Fi"),
		"masina": _("cheile de traducere ale receptorului"),
		"chei": _("cheile SSH"),
		"acces": _("modulele de acces condiționat"),
		"pluginuri": _("pluginurile, pregătite pentru reinstalare"),
		"ciplus": _("certificatele CI+"),
	}
	return [nume[p] for p in pus if p in nume]


def parti_rezultat(rez):
	"""Rezultatul punerii la loc, pe bucati: (fraza de deasupra, ce s-a pus, cu litera mare, notele). Fraza vine din traducerea
	textului intreg, taiata la locul listei, ca sa ramana aceeasi in toate limbile."""
	c = rez.get("copie") or {}
	puse = [t[:1].upper() + t[1:] for t in texte_puse(rez.get("pus") or [])]
	if puse:
		semn = "\x01"
		fraza = _("Am pus la loc din copia din %s (imaginea %s): %s.") % (c.get("data_text", ""), c.get("versiune") or "?", semn)
		sus = fraza.split(semn)[0].rstrip() or fraza.replace(semn, "").strip()
	else:
		sus = _("Copia setărilor nu s-a pus la loc.")
	note = []
	if rez.get("pus") and rez.get("portabil"):
		note.append(_("Mutare pe alt receptor: canale, IPTV, ghid și preferințe portabile; modulul de acces vine din feedul modelului nou."))
	elif rez.get("pus") and not rez.get("acest"):
		note.append(_("Copia era de pe alt receptor, deci numai canalele."))
	# notele scrise inainte sa fie incarcata limba (enigma2.sh), traduse acum (texte_note)
	note.extend(texte_note(rez)[:3])
	return sus, puse, note


def mesaj_rezultat(rez):
	"""Mesajul de dupa o punere la loc, ca text: fraza, apoi cate un lucru pe rand, apoi notele (pagina web si skinurile fara
	locul randurilor)."""
	sus, puse, note = parti_rezultat(rez)
	return "\n".join([sus] + ["\u2022 " + t for t in puse] + note)


def fereastra_rezultat(rez, nota=None):
	"""Ce primeste MessageBox pentru rezultatul punerii la loc, pe televizor: fraza, lista cu ce s-a pus, notele sub ea.
	nota: inca un rand la capatul notelor."""
	sus, puse, note = parti_rezultat(rez)
	puncte = list(puse) + [("nota", n) for n in note + ([nota] if nota else [])]
	return {"text": sus, "titlu": _("Copia setărilor"), "fel": "succes" if puse else "avertisment", "puncte": puncte}


# ---------------------------------------------------------------- pe receptor: setarile, starea comuna, ceasul

def config_copie():
	"""config.hds_copie_setari: automat (oprita / zilnic), pastrate (copii automate pe mediu), ultima (secunde)."""
	from Components.config import config, ConfigSubsection, ConfigSelection, ConfigInteger
	# hasattr(config, ...) nu merge: ConfigSubsection.__getattr__ arunca KeyError pentru o cheie lipsa, iar hasattr()
	# prinde numai AttributeError; se cauta in content.items, ca in Components/HdsJurnalVersiuni.py
	if "hds_copie_setari" not in config.content.items:
		config.hds_copie_setari = ConfigSubsection()
		c = config.hds_copie_setari
		c.automat = ConfigSelection(default="oprita", choices=[("oprita", _("Oprită")), ("zilnic", _("Zilnic"))])
		c.pastrate = ConfigSelection(default=str(PASTRATE_IMPLICIT),
			choices=[(str(i), str(i)) for i in range(1, PASTRATE_MAXIM + 1)])
		c.ultima = ConfigInteger(default=0)
	return config.hds_copie_setari


def seteaza_automat(automat=None, pastrate=None):
	"""Schimba copia automata (ecranul si web). (ok, mesaj)."""
	c = config_copie()
	if automat is not None:
		if automat not in ("oprita", "zilnic"):
			return False, _("Alegere necunoscută.")
		c.automat.value = automat
	if pastrate is not None:
		try:
			n = int(pastrate)
		except (TypeError, ValueError):
			return False, _("Numărul copiilor păstrate trebuie să fie între 1 și %d.") % PASTRATE_MAXIM
		if not 1 <= n <= PASTRATE_MAXIM:
			return False, _("Numărul copiilor păstrate trebuie să fie între 1 și %d.") % PASTRATE_MAXIM
		c.pastrate.value = str(n)
	c.save()
	from Components.config import configfile
	configfile.save()
	return True, text_automat()


def text_automat():
	c = config_copie()
	if c.automat.value != "zilnic":
		return _("Copia automată e oprită.")
	text = _("Copia automată se face zilnic; se păstrează ultimele %s pe mediu.") % c.pastrate.value
	if c.ultima.value:
		text += " " + _("Ultima: %s.") % _data_text(c.ultima.value)
	return text


# Setarile scrise mereu in settings (save_forced), cu motivul: valoarea lor din fabrica s-a schimbat intre versiunile
# publicate (de la 0.1.0) sau e
# alegerea cea mai vizibila. Nu intra: modelul Gemini (urmeaza valoarea din fabrica, schimbata cand Google scoate un
# model), accelerarea 2D (SCOT, o hotaraste imaginea), locul antenei din Nims (schimbat inainte de 0.1.0, si
# creat pe tuner), semnele asistentului de pornire (stare, nu alegere).
SETARI_FIXE = (
	("config.hds_traducere.serviciu", "0.1.9: azure in locul lui gemini"),
	("config.hds_traducere.rezerve", "lantul rezervelor, ales impreuna cu serviciul (din 0.1.9)"),
	("config.osd.language", "17.09.2026: ro_RO in locul lui en_EN; limba meniului"),
	("config.usage.infobar_timeout", "0.1.5: 8 secunde in locul lui 5"),
	("config.av.aspectratio", "23.09.2026: 16_9_always in locul lui 4_3_letterbox"),
	("config.plugins.hdswebcontrol.port", "0.1.6: 80 in locul lui 8080"),
)
PREFIX_TRADUCERE = "config.hds_traducere."


def _element_config(cale, radacina_config):
	"""Elementul de configurare de la `cale` („config.a.b”) din arborele `radacina_config`, sau None daca nu exista
	(inca). Fara getattr pe ConfigSubsection: __getattr__ arunca KeyError pentru o cheie lipsa."""
	obiect = radacina_config
	for nume in cale.split(".")[1:]:
		try:
			copii = obiect.dict()
		except AttributeError:
			return None
		if nume not in copii:
			return None
		obiect = copii[nume]
	return obiect


def fixeaza_setari(prefix=None, fara=None, radacina_config=None):
	"""save_forced pe SETARI_FIXE care exista acum (cele cu `prefix`, fara cele cu `fara`) si save() o data pe cele fara
	rand in settings (saved_value None): valoarea de acum intra in config.pickle() (copia) si in settings la urmatoarea
	salvare (orice setare schimbata, iesirea din enigma2). Fara configfile.save() aici. Sare elementele care nu sunt
	setari (ConfigNothing, sectiuni). -> numele scrise acum."""
	if radacina_config is None:
		from Components.config import config as radacina_config
	scrise = []
	for cale, _motiv in SETARI_FIXE:
		if (prefix and not cale.startswith(prefix)) or (fara and cale.startswith(fara)):
			continue
		el = _element_config(cale, radacina_config)
		if el is None or not hasattr(el, "save_forced") or el.__class__.__name__ == "ConfigNothing":
			continue
		el.save_forced = True
		if el.saved_value is None:
			el.save()
			scrise.append(cale)
	if scrise:
		_jurnal("setarile scrise mereu, randul pus acum: %s" % ", ".join(scrise))
	return scrise


_STARE = {"cauta": False, "lucreaza": None, "medii": [], "copii": [], "cand": 0, "ultimul": None}
_ZAVOR = threading.Lock()
_VII = []


def semn_medii():
	"""Identitatea listei managerului, numai din memorie, fara citirea discurilor."""
	try:
		from Components.Harddisk import harddiskmanager
		return tuple((id(p), p.mountpoint, getattr(p, "device", None))
			for p in harddiskmanager.partitions)
	except (ImportError, AttributeError):
		return ()


def medii_schimbate():
	return _STARE.get("semn_medii") != semn_medii()


def stare():
	return _STARE


def ocupat():
	return bool(_STARE["lucreaza"])


def _porneste_lucrare(functie, la_sfarsit):
	from Components.HdsImportSurse import Lucrare
	lucrare = []
	terminat = []

	def _gata(rez, eroare):
		terminat.append(True)
		for l in lucrare:
			if l in _VII:
				_VII.remove(l)
		la_sfarsit(rez, eroare)

	l = Lucrare(functie, _gata)
	if not terminat:
		lucrare.append(l)
		_VII.append(l)
	return l


def porneste_cautarea(la_sfarsit=None):
	"""Mediile si copiile, citite pe un fir separat; rezultatul in starea comuna (ecran si web)."""
	with _ZAVOR:
		if _STARE["cauta"]:
			return False
		_STARE["cauta"] = True
	semn = semn_medii()

	def lucru():
		m = medii()
		# copia de asistenta numai in lista copiilor, nu si in lista mediilor pe care se face o copie
		asistenta = mediu_asistenta()
		return m, copii(m + ([asistenta] if asistenta else []))

	def gata(rez, eroare):
		if eroare or not rez:
			_jurnal("cautarea copiilor: %s" % eroare)
			rez = ([], [])
		_STARE.update(medii=rez[0], copii=rez[1], cauta=False, cand=time.time(), semn_medii=semn)
		if la_sfarsit is not None:
			la_sfarsit()

	try:
		_porneste_lucrare(lucru, gata)
	except Exception:
		_STARE["cauta"] = False
		raise
	return True


def text_setari_acum():
	"""settings de acum, din arborele config (ce ar scrie enigma2 la iesire), pe firul enigma2; intai SETARI_FIXE puse
	cu valoarea de acum (fixeaza_setari), ca o alegere egala cu valoarea din fabrica sa intre si ea in copie."""
	modul = sys.modules.get("Components.config")
	if modul is not None:
		try:
			fixeaza_setari(radacina_config=modul.config)
		except Exception as eroare:
			_jurnal("setarile scrise mereu: %s" % eroare.__class__.__name__)
		try:
			text = modul.config.pickle()
			if text:
				return text
		except Exception as eroare:
			_jurnal("config.pickle: %s" % eroare.__class__.__name__)
	return None


def porneste_copia(id_mediu, fel="manuala", la_sfarsit=None):
	"""Pe firul enigma2: ia setarile de acum si porneste copia pe un fir separat. (pornit, mesaj)."""
	with _ZAVOR:
		if _STARE["lucreaza"]:
			return False, _("O copie se face deja. Așteaptă să se termine.")
		_STARE["lucreaza"] = "copie"
	m = mediu_dupa_id(id_mediu, _STARE["medii"] or [])
	if m is None or not os.path.isdir(m.get("punct") or ""):
		# R10 (analiza "cat mai simplu", 09.11.2026): un stick bagat dupa ultima cautare nu mai cere "Caută din nou";
		# lista locurilor se reface aici, din /proc/mounts (fara citirea copiilor), iar fara loc ales (id gol) sau cu
		# unul care nu mai e montat copia merge pe locul implicit
		lista = medii()
		_STARE["medii"] = lista
		m = mediu_dupa_id(id_mediu, lista) or mediu_implicit(lista)
	if m is None:
		_STARE["lucreaza"] = None
		return False, _("Bagă un stick sau un disc și apasă din nou „Fă copia”.")
	text = text_setari_acum()

	def lucru():
		rez = fa_copia(m["punct"], text, fel)
		if rez.get("ok") and fel == "automata":
			try:
				sterse = curata_automate(m["punct"], int(config_copie().pastrate.value))
				if sterse:
					rez["mesaje"].append(ngettext("%d copie automată veche ștearsă.", "%d copii automate vechi șterse.",
						sterse) % sterse)
			except Exception as eroare:
				_jurnal("curatarea copiilor automate: %s" % eroare.__class__.__name__)
		return rez

	def gata(rez, eroare):
		if not isinstance(rez, dict):
			rez = {"ok": False, "mesaje": [_("Copia s-a oprit: %s.") % (eroare or "?")]}
		_STARE["lucreaza"] = None
		_STARE["ultimul"] = rez
		if rez.get("ok") and fel == "automata":
			try:
				c = config_copie()
				c.ultima.value = int(time.time())
				c.ultima.save()
				from Components.config import configfile
				configfile.save()
			except Exception as e:
				_jurnal("ultima copie automata: %s" % e.__class__.__name__)
		porneste_cautarea()
		if la_sfarsit is not None:
			la_sfarsit(rez)

	try:
		_porneste_lucrare(lucru, gata)
	except Exception:
		_STARE["lucreaza"] = None
		raise
	return True, _("Se face copia pe %s…") % m["nume"]


class _Ceas(object):
	"""Copia automata zilnica: o verificare la 15 minute (prima la 10 minute dupa pornire)."""

	def __init__(self):
		from enigma import eTimer
		self.t = eTimer()
		try:
			self._legatura = self.t.timeout.connect(self.verifica)
		except AttributeError:
			self.t.callback.append(self.verifica)
		self.t.start(10 * 60 * 1000, True)

	def verifica(self):
		try:
			self._verifica()
		finally:
			self.t.start(15 * 60 * 1000, True)

	def _verifica(self):
		c = config_copie()
		acum = int(time.time())
		if c.automat.value != "zilnic" or acum < 1704067200 or ocupat():
			return
		if c.ultima.value and acum - int(c.ultima.value) < ZI_S - TOLERANTA_ZI_S:
			return
		lista = medii()
		m = mediu_implicit(lista)
		if m is None:
			return
		_STARE["medii"] = lista
		porneste_copia(m["id"], "automata")


_CEAS = []


def porneste(session):
	"""Din mytest.py, dupa pornirea sesiunii: SETARI_FIXE (fara cele ale traducerii), mesajul de dupa punerea la loc (cu
	repornirea receptorului o data, cand reteaua din copie intra numai la pornire) si ceasul copiei automate. Nu
	arunca."""
	try:
		config_copie()
	except Exception as eroare:
		_jurnal("setarile copiei: %s" % eroare.__class__.__name__)
	# o singura data: regula SSH oprita pusa la loc dintr-o copie veche (pe un receptor actualizat din feed enigma2.sh
	# nu mai cheama pornire(), deci verificarea se face aici; repara_regula_ssh nu arunca)
	repara_regula_ssh()
	try:
		# cele ale traducerii le scrie legaNucleul, dupa verificarea cheilor (Components/HdsTraducereSubtitrari.py)
		fixeaza_setari(fara=PREFIX_TRADUCERE)
	except Exception as eroare:
		_jurnal("setarile scrise mereu: %s" % eroare.__class__.__name__)
	rez_copie = None
	try:
		rez_copie = citeste_rezultat()
		_arata_rezultatul(session)
	except Exception as eroare:
		_jurnal("mesajul punerii la loc: %s" % eroare.__class__.__name__)
	try:
		from Components import HdsLimbaRestaurare
		HdsLimbaRestaurare.porneste(session, rez_copie)
	except Exception as eroare:
		_jurnal("refacerea limbii: %s" % eroare.__class__.__name__)
	try:
		# pluginurile si modulele de acces din copie, din feeduri (nu inainte de repornirea ceruta pentru retea)
		_reinstalare().porneste(session, rez_copie)
	except Exception as eroare:
		_jurnal("reinstalarea pachetelor: %s" % eroare.__class__.__name__)
	try:
		# pachetele puse de om sau de actualizari, din lista copiei (REI0712A), dupa coada pluginurilor; si cand punerea
		# la loc a facut-o o imagine mai veche, care a lasat lista in /etc/enigma2
		_reinstalare().porneste_pachete(session, rez_copie, amprenta_aici(), model_aici())
	except Exception as eroare:
		_jurnal("pachetele din copie: %s" % eroare.__class__.__name__)
	try:
		# prima pornire fara copie HD Satelit: copia altei imagini, cu intrebare (semnul l-a pus pornire())
		from Components import HdsImportAltaImagine
		HdsImportAltaImagine.porneste(session)
	except Exception as eroare:
		_jurnal("copia altei imagini: %s" % eroare.__class__.__name__)
	try:
		if not _CEAS:
			_CEAS.append(_Ceas())
	except Exception as eroare:
		_jurnal("ceasul copiei automate: %s" % eroare.__class__.__name__)


def _arata_rezultatul(session):
	rez = citeste_rezultat()
	if not rez:
		return
	from Tools import Notifications
	from Screens.MessageBox import MessageBox
	if rez.get("repornire") == "ceruta":
		rez["repornire"] = "facuta"
		_scrie_rezultat(radacina(), rez)
		fereastra = fereastra_rezultat(rez, _("Receptorul repornește o dată acum, ca să intre rețeaua din copie."))

		def reporneste(*_a):
			from Screens.Standby import TryQuitMainloop
			session.open(TryQuitMainloop, 2)
		Notifications.AddNotificationWithCallback(reporneste, MessageBox, fereastra.pop("text"), type=MessageBox.TYPE_INFO, timeout=15, **fereastra)
		return
	if not rez.get("aratat"):
		rez["aratat"] = True
		_scrie_rezultat(radacina(), rez)
		fereastra = fereastra_rezultat(rez)
		Notifications.AddPopup(fereastra.pop("text"), MessageBox.TYPE_INFO, 20, "HdsCopieSetari", **fereastra)


if __name__ == "__main__":
	# din enigma2.sh: python3 -E -s -B .../Components/HdsCopieSetari.py pornire
	sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
	if len(sys.argv) > 1 and sys.argv[1] == "pornire":
		try:
			pornire()
		except Exception as eroare:
			_jurnal("pornirea s-a oprit: %s" % eroare.__class__.__name__)
	sys.exit(0)
