# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsStreamRelay.py: Stream Relay (0.7.0). DE LA 12.11.2026 NUMAI LA CERERE SI NUMAI PE TELEVIZOR: receptorul descifreaza
# singur toate canalele (cele CSA-ALT / ICAM cu SoftCSA, Components/HdsSoftCsa.py), pe televizor si in fluxul catre
# browser si playerele externe; trecerea singura e oprita din fabrica, iar browserul si serverul de flux nu mai trimit
# niciun canal la releu. Lista omului (mai jos) ramane si se respecta pe televizor (cele ICAM tot direct, cu SoftCSA gata).
#
# Canalele alese de om se redau prin releul de flux: un serviciu de pe
# receptor care cere canalul serverului de flux al imaginii (Hds/DabT2/server8001.py, 127.0.0.1:8001), il decodeaza si
# il da mai departe pe portul lui (17999 din fabrica). Televizorul reda atunci fluxul releului, ca un canal (sursa
# eHdsFluxHttp a serviciului DVB, lib/service/hdsfluxhttp.h), cu teletextul, subtitrarile si pistele lui.
#
# LISTA: FISIER (/etc/enigma2/whitelist_streamrelay, numele obisnuit, pe care il citesc si pluginurile si interfetele
# web scrise pentru alte imagini), un canal pe rand, referinta fara nume si fara cale (1:0:19:283D:3FB:1:C00000:0:0:0:).
# Intra numai canalele DVB (tipul 1, fara cale, fara dosar si fara marcaj). Fisierul se citeste la prima cerere si din
# nou cand se schimba (marime, mtime, inod), se scrie dintr-o miscare (temporar + fsync + rename). Un fisier care nu se
# poate citi (alta eroare decat lipsa lui) nu se scrie niciodata peste: lista ramane cea din memorie, numai citire.
# Se pune si se scoate din meniul listei de canale (Adaugă la Stream Relay / Scoate din Stream Relay,
# Screens/ChannelSelection.py) si din lista de canale din web (canale_web.py, butonul de langa stea).
#
# SETARILE (config.misc.acces_streamrelay_*, Components/UsageConfig.py; Meniu > Acces condiționat > Stream Relay, in web
# /settings?id=hds_stream_relay): adresa releului (din ea se ia numai gazda), portul (17999) si intarzierea la trecerea de
# la un canal prin releu la altul (ms). Serverul de flux al imaginii asculta numai pe 127.0.0.1, deci releul trebuie sa
# ruleze pe receptor: o adresa din afara (alt aparat din retea) nu se foloseste, canalul porneste direct (un rand in
# jurnal). Exceptia (0.7.0): cu setarea "Fluxuri pentru alte aparate din rețeaua de acasă"
# (config.misc.hds_fluxuri_retea_acasa) pornita, serverul de flux primeste si adresele private, deci si un releu de pe
# alt aparat din reteaua de acasa (adresa privata, releuInRetea) se foloseste.
#
# IN BROWSER (TV in browser, "Vezi live", playerele externe VLC / Kodi): de la 12.11.2026 fluxul vine mereu de la tuner,
# descifrat de receptor (Components/HdsTransmisie.adresaReleu da None); pana atunci canalele din lista veneau de la releu.
#
# ZAP (cost zero fara lista si fara trecerea singura): legatura la Navigation.playServiceExtensions se pune numai cat lista
# are canale sau trecerea singura (mai jos) e pornita (la pornire: mytest.py, numai daca fisierul exista sau setarea e
# pornita; la schimbarea setarii: notificatorul din Components/UsageConfig.py). NVC0812A: si cand binarul stie SoftCSA
# (mytest.py, legaZap), pentru trecerea fara SoftCSA de mai jos; cu SoftCSA gata zap-ul costa atunci doua citiri ale
# starii din nucleu si un stat al listei, nimic altceva (lamedb nu). Pentru un canal din lista:
#  - daca nimic nu asculta la adresa releului (releul oprit), canalul porneste direct, ca fara Stream Relay, iar pe
#    televizor apare de ce (motivReleu, mai jos);
#  - altfel playerul primeste referinta releului (aceeasi, cu spatiul de nume + 1, ca serverul de flux, la care releul
#    cere canalul adevarat, sa nu ia redarea drept acelasi serviciu; calea http://<gazda>:<port>/<referinta>), iar
#    referinta din navigatie ramane cea a canalului: bara, ghidul, sigla si lista de canale vad canalul obisnuit;
#  - de la un canal prin releu la altul, playerul porneste dupa intarzierea din setari (releul elibereaza canalul vechi).
# GRUPURILE DE ALTERNATIVE (0.7.7): odata cu laZap se pune laGrup in Navigation.grupFaraTuner; cand niciuna dintre
# alternative n-are tuner, sesiunea 8001 a releului televizorului se opreste pe loc, ca la plecarea pe alt transponder
# (Releu._peGrup).
# Serverul de flux (Hds/DabT2/server8001.py) da oricui, si releului, fluxul inscris la modulul de acces ca orice flux,
# descifrat de receptor unde poate (12.11.2026; pana atunci un releu din retea primea fluxul criptat, cu PID-urile ECM).
#
# TRECEREA SINGURA (0.7.4, cererea de pe forum, subiectul 1025: canalele Sky Deutschland cu ICAM, CAID 098C / 098D,
# se decodeaza numai prin releu, iar omul le punea in lista unul cate unul). Setarea config.misc.hds_streamrelay_icam
# (Nu din fabrica de la 12.11.2026; Meniu > Acces condiționat > Stream Relay, in web /settings?id=hds_stream_relay) si sistemele ei,
# config.misc.hds_streamrelay_icam_caid ("098C,098D"; gol sau gresit = cele din fabrica). Un canal din afara listei
# trece singur prin releu cand:
#  - lamedb ii stie CAID-urile (C:xxxx, din scanare) si toate sunt din familia sistemelor alese (octetul de sus, 0x09 =
#    Videoguard): prin releu de la primul zap. lamedb se citeste o data, intr-o multime din memorie, si din nou cand se
#    schimba (verificat cel mult o data la VERIFICARE_AUTOMAT_S); la zap, o cautare in multime;
#  - altfel la redare: canalul porneste direct, iar cand PMT-ul arata (sCAIDs, la evUpdatedInfo, cel mult
#    FEREASTRA_ZAP_S dupa zap) un CAID ales si toate CAID-urile din familia aleasa, canalul se tine minte si porneste
#    din nou prin releu (din ceas, cu releul care asculta). Un raspuns "nu" nu incheie ascultarea: cu PID-urile tinute
#    minte, primul evUpdatedInfo vine inaintea PMT-ului, cu CAID-urile numai din lamedb. (Listele din fabrica si cele
#    din pachete nu au CAID-uri la canalele Sky; de aceea invatarea la redare e drumul de baza.)
#  - canalele cu alte sisteme alaturi (simulcrypt: HD+, ORF, Viaccess) nu trec singure: se pot vedea si direct (cartela
#    lor, CI), iar un canal care se vede direct nu se muta. Trecerea lor dupa ASTEAPTA_IMAGINE_MS fara imagine e scrisa
#    si probata pe PC, dar OPRITA (SIMULCRYPT_FARA_IMAGINE) pana la proba semnalului de imagine pe un Vu+ 4K.
# Canalele tinute minte si cele scoase de om stau in FISIER_AUTOMAT ("+cheie" / "-cheie", cheia scurta
# SID:TSID:ONID:NS, fara tipul serviciului); whitelist_streamrelay ramane numai lista omului (o citesc si pluginurile
# altora). Releul care nu raspunde: canalul automat porneste direct FARA mesaj (098C / 098D sunt si pe canale cu
# simulcrypt, la care omul fara releu nu trebuie deranjat). Meniul listei si butonul SR din web: aceleasi doua texte;
# "Scoate din Stream Relay" pe un canal automat il pune la exceptii, "Adaugă la Stream Relay" il scoate de acolo.
# Setarea oprita: totul ca inainte de 0.7.4 (lista singura; fisierul automat si lamedb nu se citesc).
# SOFTCSA NEGATA (NVC0812A, 08.12.2026, AS586 / AS645, cererea lui Eduard din 08.12 07:49): cu setarea oprita, trecerea
# singura merge totusi cat SoftCSA e in binar, dar nu e gata acum (starea din nucleu: „receptor” 1, „gata” 0), adica
# modulul pornit nu da cheile CSA-ALT receptorului (nu e legat pe /tmp/.listen.camd.socket cu protocolul 3 si cuvintele
# extinse: modulele care asculta pe /tmp/camd.socket, ca programul adus de activarea unui plugin de abonament). Atunci
# un canal ICAM pus direct ar ramane negru, iar releul modulului (daca raspunde pe portul din setari) il descifreaza:
# canalul trece singur prin releu, fara niciun pas pentru om. Cu SoftCSA gata (modulele de acces ale imaginii)
# nimic nu se schimba: trecerea singura ramane oprita cum a ales omul. Releul care nu raspunde: canalul porneste direct,
# ca inainte, fara mesaj. Numai dupa stare, fara niciun nume de modul in cod. Legatura la zap se pune de aceea la
# pornire si cand binarul stie SoftCSA (mytest.py), iar ascultatorul PMT-ului numai pe zap, cat trecerea e pornita.
# Intrarile releului facute de altii (buchete cu http://127.0.0.1:17999/...) nu sunt canale DVB: raman neatinse.
# In negare (setarea oprita): trec numai canalele invatate la redare (PMT-ul cu sistemele alese), lamedb nu se citeste;
# dupa pornirea prin releu, daca un modul se leaga cu cheile CSA-ALT in TRECERE_TARZIE_S (repornirea modulului imaginii
# cu releul lui pornit), canalul porneste o data direct. Un canal numai cu 098C/098D care s-ar vedea direct (modul CI
# plus un modul de acces cu releu, fara cheile CSA-ALT) se muta ca la setarea pornita: semnalul imaginii nu e probat pe
# receptor (ca SIMULCRYPT_FARA_IMAGINE), iar omul il scoate cu „Scoate din Stream Relay”. Ecranul setarilor si web-ul arata trecerea singura numai dupa setare; canalele invatate in
# negare apar cu randul lor. Exceptiile omului (Scoate din Stream Relay) raman si aici.
#
# SOFTCSA (0.7.4, Components/HdsSoftCsa.py): cand nucleul poate descifra singur CSA-ALT (libdvbcsa si modulul de acces
# legat cu protocolul 3, „pmt_mode = 6” si „extended_cw_api = 1”), canalele CSA-ALT pornesc direct, nu prin releu: cele
# trecute singur (ICAM) si cele din lista care sunt ICAM (tinute minte, din lamedb cu sistemele alese, sau vazute CSA-ALT
# de nucleu de la pornire). Un modul care raspunde cu protocolul 3 nu da neaparat cuvintele CSA-ALT, deci releul se lasa
# deoparte de-a binelea numai dupa ce au venit cuvinte prin soclu (pe canal, sau de la modul pe legatura de acum). Pana
# atunci canalul porneste direct o data pe legatura, ca incercare: fara niciun cuvant in INCERCARE_SOFTCSA_S (si cu
# ECM-ul care nu spune „nu e CSA-ALT”), canalul porneste din nou prin releu, iar urmatoarele zapuri merg prin releu pana
# se leaga din nou modulul. Invatarea la redare nu mai muta canalul pe releu cand modulul a dat cuvinte. Un rand in jurnal
# la fiecare hotarare. Fara SoftCSA gata (modul vechi, modul fara protocolul 3), releul merge ca inainte.
# PRIMUL ZAP DUPA PORNIRE (WCR, 13.11.2026, Octagon SF8008): modulul de acces deja pornit se leaga la soclul enigma2-ului nou
# la 0-1 s DUPA ce startupService a pornit canalul; un canal ICAM din lista pleca atunci prin releu (SoftCSA inca negata) si
# ramanea pe releu pana la urmatorul zap. Cat releul da un canal, modulul ii trimite cuvintele numai lui, nu si receptorului
# (fara masca tipului de serviciu in CA PMT: set_dvbapi_cw = !stream_write_cw), deci pagina web /tv vedea canalul criptat.
# De aceea, la primul zap dupa pornire (niciun modul legat inca, conexiune 0, SoftCSA in binar, releul local asculta, deci
# modulul ruleaza), un canal ICAM asteapta legarea modulului cel mult ASTEPTARE_MODUL_S, o singura data pe pornire, apoi
# merge pe drumul SoftCSA de mai sus. Modul nelegat in acest timp: prin releu, ca inainte; daca se leaga in TRECERE_TARZIE_S,
# canalul trece o data singur pe direct (o repornire scurta). Un rand in jurnal la fiecare pas.
#
# Pentru pluginurile scrise pentru alte imagini, Screens/InfoBarGenerics.streamrelay da acelasi obiect (releu()):
# checkService(ref) (din lista sau trecut singur), streamrelayChecker(ref) -> (ref, prin_releu), reload(),
# toggle(nav, ref), data (numai lista omului).
#
# DE CE NU RASPUNDE RELEUL (motivReleu, 0.7.1): pe receptor releul il da modulul de acces; cand nu raspunde, textul spune
# cauza vazuta de om, dupa modulele citite ca in ecranul „Module de acces condiționat” (Components/HdsModuleAcces.py,
# toate felurile, fara niciun nume de modul in cod): niciun modul ales; modulul ales nu ruleaza; modulul ruleaza, dar nu
# da releul pe port; altfel (releu pe alt aparat, citire cazuta) adresa si portul. La zap, un canal din lista cu releul
# care nu raspunde porneste direct, ca inainte, iar pe televizor apare o data motivul (mesaj scurt, care se inchide
# singur; acelasi motiv iar numai dupa REPETARE_MESAJ_S). STAREA (stare(), liniiStare()): cate canale are lista, de
# unde se adauga, daca releul raspunde si de ce nu; o arata ecranul setarilor Stream Relay (atributul hdsStare al
# setarilor, Screens/Setup.py), aceeasi pagina in web (setari_web.py) si pagina Acces condiționat din web
# (acces_conditionat_web.py).
#
# Partea de sus a fisierului nu importa nimic din enigma2 (probele de pe PC); legaturile cu enigma2 au importuri tarzii.

import errno
import os
import re
import socket
import sys
from functools import lru_cache
import threading
import time

FISIER = "/etc/enigma2/whitelist_streamrelay"
# trecerea singura (0.7.4): canalele tinute minte ("+cheie") si cele scoase de om ("-cheie"); lista de canale
FISIER_AUTOMAT = "/etc/enigma2/hds_streamrelay_automat"
LAMEDB = "/etc/enigma2/lamedb"
CAID_FABRICA = "098C,098D"          # Sky Deutschland (Videoguard V14 / V15), ICAM
VERIFICARE_AUTOMAT_S = 30.0         # cat de des se verifica la zap daca lamedb sau fisierul automat s-au schimbat
ASTEAPTA_IMAGINE_MS = 6000          # simulcrypt: cat se asteapta imaginea directa inainte de releu
# Simulcrypt (un CAID ales si alte sisteme alaturi: HD+, ORF, Viaccess) trecut singur dupa ASTEAPTA_IMAGINE_MS fara
# imagine. OPRIT: semnalul imaginii pe receptoarele fara contorul de cadre (evVideoSizeChanged, sVideoHeight) e socotit
# nesigur pe unele drivere (Components/HdsEcranNegru.py), iar un canal care se vede direct nu trebuie mutat. Se
# porneste (True) numai dupa proba pe un Vu+ 4K; atunci descrierea setarii din data/setup.xml se schimba si ea.
SIMULCRYPT_FARA_IMAGINE = False
FEREASTRA_ZAP_S = 20.0              # cat dupa zap se mai asculta PMT-ul canalului pornit direct
INCERCARE_SOFTCSA_S = 10            # SoftCSA gata, modulul fara niciun cuvant inca: cat se incearca un canal direct
ASTEPTARE_MODUL_S = 4.0             # primul zap dupa pornire: cat asteapta canalul ICAM legarea modulului (masurat 0-1 s)
TRECERE_TARZIE_S = 60.0             # ... apoi, pornit prin releu, cat se mai asteapta modulul ca sa treaca o data pe direct
PAS_MODUL_MS = 200                  # cat de des se intreaba starea SoftCSA cat canalul asteapta modulul
PAS_TRECERE_MS = 1000               # ... si cat canalul merge prin releu
# PAZA BUCLEI SoftCSA (SCB0112A, 01.12.2026, Vu+ Duo 4K Lite, asistenta AS345): cheile veneau bune, dar bucla SoftCSA a
# televizorului nu scria nimic in dvr-ul demuxului de redare (/tmp/hds-inregistrare-<fir>.stat: writes=0, loop_full egal cu
# reads), iar decodorul ramanea pe ultimul cadru al canalului de dinainte; fluxul 8001 al aceluiasi canal iesea descifrat
# si mergea redat cu 4097. Dupa fiecare zap pe un canal DVB, paza citeste .stat-ul buclei: daca dvr-ul n-a luat nimic in
# primele PAZA_REFUZ_S ale buclei (varsta ei din .stat, nu de la zap: bucla poate porni tarziu, dupa primul ECM, dupa
# trezire sau dupa legarea tarzie a modulului), cu cel putin PAZA_REFUZURI secunde intregi refuzate, canalul trece singur
# pe fluxul local (4097 spre 127.0.0.1:8001/<referinta>), ca ocolirea pusa de mana la AS345; pe receptorul pe care s-a
# intamplat o data, urmatoarele canale trec la prima citire a .stat-ului (~2 s). Setarea config.misc.hds_softcsa_flux_local,
# Da din fabrica.
PAZA_PAS_MS = 1000                  # cat de des se citeste .stat-ul buclei in primele PAZA_PAS_RAR_DUPA_S de la zap
PAZA_PAS_RAR_DUPA_S = 15.0          # ... apoi mai rar, cat mai poate porni bucla tarziu
PAZA_PAS_RAR_MS = 3000
PAZA_REFUZ_S = 7.0                  # cat se asteapta scrierile (bucla noua din nucleu mai incearca o data sursa dvr-ului)
PAZA_REFUZURI = 4                   # ... si cate secunde intregi refuzate (loop_full) trebuie sa fie in .stat
PAZA_MAX_S = 120.0                  # fara bucla pana atunci, sau cu bucla care nu s-a hotarat, paza zap-ului se opreste
DOSAR_STAT = "/tmp"                 # /tmp/hds-inregistrare-<fir>.stat (lib/base/filepush.cpp); probele dau altul
FLUX_LOCAL_PORT = 8001              # serverul de flux al imaginii (Hds/DabT2/server8001.py, PORT)
MAX_LAMEDB_OCTETI = 32 * 1024 * 1024
_CHEIE_SCURTA = re.compile(r"^[0-9A-F]{1,8}:[0-9A-F]{1,8}:[0-9A-F]{1,8}:[0-9A-F]{1,8}$")
PORT_IMPLICIT = 17999
GAZDE_LOCALE = ("127.0.0.1", "localhost")
TERMEN_VERIFICARE_S = 0.3        # cat asteapta verificarea ca releul asculta (pe 127.0.0.1 raspunsul e pe loc)
MAX_CANALE = 2000
MAX_OCTETI = 256 * 1024
# steagurile referintei care nu sunt canale: dosar, coborare, marcaj (eServiceReference)
_FARA_CANAL = 1 | 2 | 64
# mesajul de pe televizor cand releul nu raspunde la zap: cat sta (s) si dupa cat se arata iar acelasi motiv (s)
TIMP_MESAJ_S = 8
REPETARE_MESAJ_S = 600


def N_(text):
	"""Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect: textele se traduc la folosire."""
	return text


def _t(text):
	"""Traducerea enigma2 (functia _ din builtins), sau textul insusi pe PC."""
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def ngettext(unu, multe, n):
	"""Pluralul tradus (Components/HdsPlural.ngettext: o Forma, al carei % merge si cand forma pentru 1 n-are numarul,
	in romana „un canal”, „2 canale”); pe PC, forma romaneasca fara traducere."""
	try:
		from Components.HdsPlural import ngettext as plural
		return plural(unu, multe, n)
	except Exception:
		return unu if n == 1 else multe


# acelasi text ca HdsTransmisie.TEXT_RELEU_OPRIT (TV in browser): adresa si portul
TEXT_RELEU_OPRIT = N_("Stream Relay nu răspunde la %s:%d. Verifică adresa și portul din setările Stream Relay.")
TEXT_RELEU_FARA_MODUL = N_("Modulul de acces %s nu rulează, de aceea Stream Relay nu răspunde. Pornește-l din Meniu > Acces condiționat sau din pagina Module de acces condiționat.")
TEXT_RELEU_NICIUN_MODUL = N_("Niciun modul de acces nu e pornit, de aceea Stream Relay nu răspunde. Alege unul în Meniu > Acces condiționat.")
TEXT_RELEU_MODUL_FARA_RELEU = N_("Modulul de acces %s rulează, dar nu dă Stream Relay pe portul %d. Pornește Stream Relay în setările modulului sau pune portul lui în setările Stream Relay.")
TEXT_PORNESTE_DIRECT = N_("Canalul pornește fără Stream Relay.")
TEXT_RELEU_MERGE = N_("Stream Relay răspunde la %s:%d.")
TEXT_LISTA = N_("Lista Stream Relay: %s.")
TEXT_LISTA_GOALA = N_("Lista Stream Relay e goală, deci niciun canal nu trece prin releu.")
TEXT_DE_UNDE = N_("Canalele se adaugă din lista de canale (MENU pe canal > Adaugă la Stream Relay) sau din pagina Canale a interfeței web (butonul SR).")
TEXT_NUMAI_CITIRE = N_("Lista Stream Relay nu se poate citi; rămâne cea de dinainte.")
# trecerea singura (0.7.4): %s = sistemele ("098C, 098D"), apoi numarul canalelor (ngettext "%d canal" / "%d canale")
TEXT_AUTOMAT = N_("Canalele cu ICAM (%s) trec singure prin releu.")
TEXT_AUTOMAT_CANALE = N_("Trec singure prin releu: %s.")


def _jurnal(text):
	print("[HdsStreamRelay] %s" % text)


# ------------------------------------------------------------------ referintele (fara enigma2)

def cheie(ref):
	"""Cheia de lista a unui canal DVB: "1:<steaguri>:<8 campuri hex>:" (hex cu litere mari, fara zerouri in fata),
	sau None pentru ce nu poate intra in Stream Relay (alt tip, cale, dosar, marcaj, referinta stricata). `ref` e o
	eServiceReference sau textul ei."""
	if ref is None:
		return None
	text = ref if isinstance(ref, str) else ref.toString()
	parti = text.split(":")
	if len(parti) < 10:
		return None
	try:
		tip = int(parti[0])
		steaguri = int(parti[1])
		date = [int(x or "0", 16) for x in parti[2:10]]
	except ValueError:
		return None
	if tip != 1 or steaguri & _FARA_CANAL:
		return None
	if len(parti) > 10 and parti[10].strip():
		return None
	if not date[1]:  # fara numarul serviciului (SID) nu e un canal
		return None
	return "1:%d:%s:" % (steaguri, ":".join("%X" % x for x in date))


def gazdaDinAdresa(adresa):
	"""Gazda din adresa scrisa in setari ("http://127.0.0.1:17999", "127.0.0.1", "localhost:17999"); "" daca nu e."""
	a = (adresa or "").strip()
	if "://" in a:
		a = a.split("://", 1)[1]
	a = a.split("/", 1)[0]
	if a.startswith("["):
		return ""
	return a.rsplit(":", 1)[0] if ":" in a else a


def releuInRetea(gazda):
	"""Un releu de pe alt aparat din reteaua de acasa (adresa IPv4 privata), numai cu setarea "Fluxuri pentru alte aparate
	din rețeaua de acasă" pornita (Hds/DabT2/server8001.py: atunci serverul de flux il primeste)."""
	try:
		from Hds.DabT2 import server8001
		return server8001.retea_pornita() and server8001.adresa_privata(gazda)
	except Exception:
		return False


def releuPermis(gazda):
	"""Gazda releului se poate folosi: pe receptor (127.0.0.1, localhost) sau in reteaua de acasa permisa."""
	return gazda in GAZDE_LOCALE or releuInRetea(gazda)


def textReleu(cheie_canal, gazda, port, nume=""):
	"""Textul referintei redate prin releu pentru un canal din lista: spatiul de nume + 1 (camp 7), calea
	http://gazda:port/<cheie> (cu ':' scrise %3a, ca in orice referinta), apoi numele."""
	parti = cheie_canal.split(":")
	parti[6] = "%X" % ((int(parti[6], 16) + 1) & 0xFFFFFFFF)
	cale = "http://%s:%d/%s" % (gazda, port, cheie_canal)
	nume = (nume or "").replace(":", " ").replace("\n", " ")
	return "%s%s:%s" % (":".join(parti[:10]) + ":", cale.replace(":", "%3a"), nume)


# ------------------------------------------------------------------ trecerea singura (0.7.4, fara enigma2)

_CAID_MEMORIE = {}


def _caidBucati(text):
	caids = set()
	for bucata in re.split(r"[\s,;]+", (text or "").strip()):
		b = bucata.lower()
		if b.startswith("0x"):
			b = b[2:]
		if not 1 <= len(b) <= 4:
			continue
		try:
			v = int(b, 16)
		except ValueError:
			continue
		if v:
			caids.add(v)
	return caids


def caidDinText(text):
	"""Multimea CAID-urilor din textul setarii ("098C,098D", "98c 98d", "0x098C;0x098D"). Un text gol sau fara niciun cod
	bun da multimea din fabrica: o greseala de scriere nu opreste trecerea singura (pentru asta e setarea Da / Nu)."""
	text = text if isinstance(text, str) else ""
	m = _CAID_MEMORIE.get(text)
	if m is None:
		m = frozenset(_caidBucati(text) or _caidBucati(CAID_FABRICA))
		if len(_CAID_MEMORIE) > 16:
			_CAID_MEMORIE.clear()
		_CAID_MEMORIE[text] = m
	return m


def textCaid(caids):
	"""Sistemele pentru om: "098C, 098D"."""
	return ", ".join("%04X" % c for c in sorted(caids))


def cheieScurta(ref):
	"""Cheia trecerii singure, "SID:TSID:ONID:NS" (hex cu litere mari, fara zerouri in fata), din referinta sau din
	cheia de lista; None pentru ce nu poate intra in Stream Relay. Fara tipul serviciului si fara steaguri: canalul din
	lamedb, din alt buchet sau cu alt tip in referinta are aceeasi cheie."""
	k = cheie(ref)
	if not k:
		return None
	p = k.split(":")
	return "%s:%s:%s:%s" % (p[3], p[4], p[5], p[6])


@lru_cache(maxsize=128)
def _familiiCaid(alese):
	return frozenset(c >> 8 for c in alese)


def potrivireCaid(caids, alese):
	"""0: niciun CAID din `alese`; 1: are unul si toate CAID-urile canalului sunt din familiile lor (octetul de sus:
	098C, 098D, 09F0 = 0x09, Videoguard), deci canalul nu se vede altfel; 2: are unul, dar si sisteme din alta familie
	(simulcrypt: HD+ 18xx, ORF 06xx / 0Dxx, Viaccess 0500), deci se poate vedea si direct."""
	cs = set(int(c) & 0xFFFF for c in caids if c)
	if not cs or not (cs & alese):
		return 0
	familii = _familiiCaid(frozenset(alese))
	return 1 if all((c >> 8) in familii for c in cs) else 2


def citesteLamedb(cale, alese, maxim=MAX_LAMEDB_OCTETI):
	"""Cheile scurte ale canalelor din lamedb (formatul 3 / 4 scris de eDVBDB::saveServicelist) ale caror CAID-uri scrise
	("C:xxxx", din scanare) se potrivesc singure (potrivireCaid == 1). Numai citire; un fisier lipsa, prea mare sau
	stricat da multimea goala. Listele fara CAID-uri (cele din fabrica, cele din pachete) dau multimea goala: canalele
	lor se invata la redare."""
	try:
		if os.path.getsize(cale) > maxim:
			_jurnal("lamedb e prea mare, nu se citeste pentru trecerea singura")
			return frozenset()
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			text = f.read()
	except (IOError, OSError):
		return frozenset()
	if "\r" in text:
		text = text.replace("\r", "")
	i = text.find("\nservices\n")
	if i < 0:
		return frozenset()
	randuri = text[i + 10:].split("\n")
	rez = set()
	j, n = 0, len(randuri)
	while j + 2 < n:
		r, date = randuri[j], randuri[j + 2]
		if r.startswith("end"):
			break
		j += 3
		if "C:" not in date:
			continue
		caids = []
		for b in date.split(","):
			if b.startswith("C:"):
				try:
					caids.append(int(b[2:6], 16))
				except ValueError:
					pass
		if potrivireCaid(caids, alese) != 1:
			continue
		p = r.split(":")
		if len(p) < 4:
			continue
		try:
			sid, ns, tsid, onid = [int(x, 16) for x in p[:4]]
		except ValueError:
			continue
		if sid:
			rez.add("%X:%X:%X:%X" % (sid, tsid, onid, ns))
	return frozenset(rez)


# ------------------------------------------------------------------ de ce nu raspunde releul (0.7.1)

_IPV4_ORICARE = socket.inet_ntoa(b"\x00\x00\x00\x00")


def _diagnosticNecunoscut():
	return {"cauza": "necunoscut", "asculta": None, "pornire": None,
		"text": _t("Nu s-a putut verifica modulul de acces sau portul Stream Relay.")}


def _raspunsDiagnostic(gazda, port):
	"""Probe TCP acceptance only; never send a channel request."""
	s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
	s.settimeout(TERMEN_VERIFICARE_S)
	try:
		s.connect((gazda, port))
		return True
	except OSError:
		return False
	finally:
		s.close()


def citesteDiagnostic(gazda, port, H, sonda=None):
	"""Read-only worker: modules and socket ownership, no account files."""
	rez = {"cauza": "necunoscut", "text": _t(TEXT_RELEU_OPRIT) % (gazda, port),
		"pornire": None, "asculta": None}
	if gazda not in ("127.0.0.1", "localhost", "::1"):
		# A remote relay has no local module or socket owner to inspect.
		asculta = (sonda or _raspunsDiagnostic)(gazda, port)
		rez.update(cauza="asculta" if asculta else "fara_raspuns", asculta=asculta)
		if asculta:
			rez["text"] = _t("Stream Relay la %s:%d acceptă conexiuni. Răspunsul fluxului se verifică la redarea canalului.") % (gazda, port)
		return rez
	sistem = H.SistemAcces()
	if hasattr(H, "SistemCuMemorie"):
		sistem = H.SistemCuMemorie(sistem)
	stari = H.feluri_de_aratat(sistem, pregateste=False)
	alese = [(st.fel, e) for st in stari for e in st.emulatoare if e.ales]
	if not alese:
		rez.update(cauza="niciun_modul", asculta=False,
			text=_t("Niciun modul de acces nu este ales. Alege unul din Meniu > Acces condiționat."))
		return rez
	if len(alese) != 1:
		rez.update(cauza="mai_multe", text=_t("Sunt alese mai multe module de acces. Nu se poate stabili care oferă Stream Relay."))
		return rez
	fel, e = alese[0]
	if not e.pids:
		if not getattr(e, "verificabil", True):
			return _diagnosticNecunoscut()
		rez.update(cauza="modul_oprit", text=_t(TEXT_RELEU_FARA_MODUL) % e.sufix, asculta=False,
			pornire={"fel": fel, "sufix": e.sufix, "text": _t("Pornește %s") % e.sufix})
		return rez
	if hasattr(sistem, "citeste"):
		try:
			sistem.citeste("/proc/net/tcp")
		except OSError:
			return _diagnosticNecunoscut()
		try:
			sistem.citeste("/proc/net/tcp6")
		except OSError as err:
			if err.errno != errno.ENOENT:
				return _diagnosticNecunoscut()
	ascultare = H.porturi_in_ascultare(sistem)
	locale = {i: (a, p) for i, (a, p) in ascultare.items()
		if p == port and a in (gazda, "::", "::ffff:" + gazda, _IPV4_ORICARE)}
	port_ocupat = bool(locale)
	proprii = H.porturi_procese(sistem, e.pids, ascultare=locale)
	if port_ocupat and port not in proprii:
		# Absence from a partial fd scan is not proof of another owner.
		if hasattr(sistem, "listeaza"):
			try:
				for pid in e.pids:
					baza = "/proc/%d/fd" % pid
					for fd in sistem.listeaza(baza):
						tinta = sistem.legatura(baza + "/" + fd)
						if tinta.startswith("socket:[") and int(tinta[8:-1]) in locale:
							return _diagnosticNecunoscut()
			except (OSError, ValueError):
				return _diagnosticNecunoscut()
		rez.update(cauza="alt_proces", asculta=False,
			text=_t("Portul Stream Relay %d este ocupat de alt proces, nu de modulul ales %s.") % (port, e.sufix))
	elif not port_ocupat:
		rez.update(cauza="port_neascultat", asculta=False,
			text=_t("Modulul de acces %s rulează, dar nu ascultă pe portul Stream Relay %d. Verifică portul din setările Stream Relay și ale modulului.") % (e.sufix, port))
	elif (sonda or _raspunsDiagnostic)(gazda, port):
		rez.update(cauza="asculta", asculta=True,
			text=_t("Modulul de acces %s ascultă pe portul %d și acceptă conexiuni. Răspunsul fluxului Stream Relay se verifică la redarea canalului.") % (e.sufix, port))
	else:
		rez.update(cauza="fara_raspuns", asculta=False,
			text=_t("Modulul de acces %s are un ascultător pe portul %d, dar acesta nu acceptă conexiunea de verificare. Răspunsul fluxului Stream Relay se verifică la redarea canalului.") % (e.sufix, port))
	return rez


class DiagnosticReleu(object):
	"""Demand-driven cache; worker results are published on the UI thread."""
	def __init__(self, H=None, cititor=None, ceas=time.monotonic):
		if H is None:
			from Components import HdsModuleAcces as H
		self.H, self.cititor, self.ceas = H, cititor, ceas
		self.cheie, self.rezultat, self.cand = None, None, 0
		self.generatie = 0

	def opreste(self):
		self.generatie += 1
		self.cheie, self.rezultat = None, None
		if self.cititor is not None:
			self.cititor.opreste()
			self.cititor = None

	def stare(self, gazda, port):
		H = self.H
		local = gazda in ("127.0.0.1", "localhost", "::1")
		o = H.in_curs() if local and hasattr(H, "in_curs") else None
		g = H.generatie() if local and hasattr(H, "generatie") else 0
		cheie = (gazda, port, g, id(o) if o is not None else None)
		if o is not None:
			self.opreste()
			pornire = getattr(o, "cerere", "") in ("porneste", "reporneste")
			return {"cauza": "pornire" if pornire else "comanda", "asculta": None, "pornire": None,
				"text": _t("Modulul de acces este în curs de pornire. Așteaptă terminarea operației.") if pornire
				else _t("Așteaptă să se termine comanda de acum.")}
		if cheie != self.cheie:
			if self.cheie is not None:
				self.opreste()
			self.cheie = cheie
		acum = self.ceas()
		if self.rezultat is not None and acum - self.cand < STARE_RECENTA_S:
			return dict(self.rezultat)
		if self.cititor is None:
			try:
				self.cititor = H.CitirePeFir()
			except Exception:
				self.rezultat, self.cand = _diagnosticNecunoscut(), acum
				return dict(self.rezultat)
		if not self.cititor.in_curs():
			semn = self.generatie

			def gata(rez, eroare):
				if semn != self.generatie or cheie != self.cheie:
					return
				if local and (H.generatie() != g or H.in_curs() is not None):
					return
				self.rezultat = rez if eroare is None else _diagnosticNecunoscut()
				self.cand = self.ceas()

			try:
				pornita = self.cititor.porneste(lambda: citesteDiagnostic(gazda, port, H), gata)
			except Exception:
				pornita = False
			if not pornita:
				self.rezultat, self.cand = _diagnosticNecunoscut(), acum
		return dict(self.rezultat) if self.rezultat is not None else {
			"cauza": "verificare", "text": _t("Se verifică modulul de acces și portul Stream Relay..."),
			"asculta": None, "pornire": None}


_DIAGNOSTIC = None
_IMPORT_DIAGNOSTIC = {"pornit": False, "H": None, "eroare": False}


def diagnosticReleu(gazda, port, H=None):
	"""Shared receiver status, independent of a browser request or a screen."""
	global _DIAGNOSTIC
	# Injected read-only models on PC have no worker. ModuleCitite is a UI
	# snapshot; its diagnostic still uses the shared receiver worker.
	if H is not None and not hasattr(H, "CitirePeFir") and not hasattr(H, "stari"):
		return citesteDiagnostic(gazda, port, H)
	if _DIAGNOSTIC is None:
		Hm = H if H is not None and hasattr(H, "CitirePeFir") else (
			sys.modules.get("Components.HdsModuleAcces") or sys.modules.get("HdsModuleAcces") or _IMPORT_DIAGNOSTIC["H"])
		if Hm is None or not hasattr(Hm, "CitirePeFir"):
			if not _IMPORT_DIAGNOSTIC["pornit"]:
				_IMPORT_DIAGNOSTIC["pornit"] = True

				def incarca():
					try:
						from Components import HdsModuleAcces
						_IMPORT_DIAGNOSTIC["H"] = HdsModuleAcces
					except Exception:
						_IMPORT_DIAGNOSTIC["eroare"] = True

				t = threading.Thread(target=incarca, name="HdsRelayImport")
				t.daemon = True
				try:
					t.start()
				except Exception:
					_IMPORT_DIAGNOSTIC["eroare"] = True
			return {"cauza": "necunoscut" if _IMPORT_DIAGNOSTIC["eroare"] else "verificare",
				"text": _t("Nu s-a putut verifica modulul de acces sau portul Stream Relay.") if _IMPORT_DIAGNOSTIC["eroare"]
				else _t("Se verifică modulul de acces și portul Stream Relay..."), "asculta": None, "pornire": None}
		_DIAGNOSTIC = DiagnosticReleu(Hm)
	return _DIAGNOSTIC.stare(gazda, port)


def _moduleAcces(H=None):
	"""Modulele de acces de pe receptor, ca in ecranul „Module de acces condiționat” (toate felurile):
	{"ruleaza": [sufixele celor care ruleaza], "alese": [sufixele celor alese care nu ruleaza]}, sau None cand nu se
	pot citi sau receptorul n-are niciun fel de module (nu se stie nimic despre ele). `H` e Components.HdsModuleAcces
	(probele dau unul fals)."""
	try:
		if H is None:
			from Components import HdsModuleAcces as H
		ruleaza, alese = [], []
		stari = H.feluri_de_aratat(H.SistemAcces())
		if not stari:
			return None
		for st in stari:
			for e in st.emulatoare:
				if e.pids:
					ruleaza.append(e.sufix)
				elif e.ales:
					alese.append(e.sufix)
		return {"ruleaza": ruleaza, "alese": alese}
	except Exception as e:
		_jurnal("modulele de acces nu se pot citi: %r" % (e,))
		return None


def motivReleu(gazda, port, H=None):
	"""Textul pentru releul care nu raspunde, cu cauza vazuta de om. Pe receptor (127.0.0.1) releul il da modulul de
	acces: niciun modul ales, modulul ales oprit, modulul care ruleaza fara releu pe port; altfel (alt aparat, citire
	cazuta) adresa si portul."""
	if gazda in ("127.0.0.1", "localhost", "::1"):
		m = _moduleAcces(H)
		if m is not None:
			if m["ruleaza"]:
				return _t(TEXT_RELEU_MODUL_FARA_RELEU) % (m["ruleaza"][0], port)
			if m["alese"]:
				return _t(TEXT_RELEU_FARA_MODUL) % m["alese"][0]
			return _t(TEXT_RELEU_NICIUN_MODUL)
	return _t(TEXT_RELEU_OPRIT) % (gazda, port)


def stare(r=None, H=None, cu_diagnostic=True):
	"""Starea Stream Relay pentru ecranul setarilor si web: {"canale": numarul canalelor din lista, "numai_citire",
	"automat" (trecerea singura pornita), "automate" (cate canale trec singure acum: tinute minte sau stiute din lamedb,
	fara cele scoase de om), "gazda", "port", "permis" (adresa se foloseste), "asculta" (releul raspunde; None cand nu
	e niciun canal de trecut: nu se verifica), "motiv" (de ce nu raspunde, "" altfel), "linii": randurile pentru om}."""
	r = r or releu()
	H = H or getattr(r, "_module", None)
	chei = r.chei()
	# NVC0812A: „automat” si randul lui numai din setare (alegerea omului); in negarea SoftCSA canalele invatate apar
	# numai cu randul lor (TEXT_AUTOMAT_CANALE)
	# (un model fara _setareaAutomat, ca in probele vechi, da numai automat())
	pornit, alese = getattr(r, "_setareaAutomat", r.automat)()
	automate = r.numarAutomate() if r.automat()[0] else 0
	gazda, port, _intarziere = r.configurare()
	gazda = "127.0.0.1" if gazda == "localhost" else gazda
	rez = {"canale": len(chei), "numai_citire": r.numaiCitire, "automat": pornit, "automate": automate, "gazda": gazda,
		"port": port, "permis": gazda in GAZDE_LOCALE or releuInRetea(gazda), "asculta": None, "motiv": ""}
	linii = []
	if r.numaiCitire:
		linii.append(_t(TEXT_NUMAI_CITIRE))
	if chei:
		linii.append(_t(TEXT_LISTA) % (ngettext("%d canal", "%d canale", len(chei)) % len(chei)))
	if pornit:
		linii.append(_t(TEXT_AUTOMAT) % textCaid(alese))
	if automate:
		linii.append(_t(TEXT_AUTOMAT_CANALE) % (ngettext("%d canal", "%d canale", automate) % automate))
	if not chei and not automate and not pornit:
		linii.append(_t(TEXT_LISTA_GOALA))
	# One-shot settings consumers keep the existing complete status. The new
	# asynchronous diagnostic is delivered only to the polling access page.
	# Also preserve the original dependency interface for read-only models.
	if not cu_diagnostic or (H is not None and not any(hasattr(H, x) for x in ("CitirePeFir", "porturi_in_ascultare", "stari"))):
		if chei or automate:
			rez["asculta"] = r.asculta(gazda, port)
			rez["motiv"] = "" if rez["asculta"] else motivReleu(gazda, port, H)
			linii.append(_t(TEXT_RELEU_MERGE) % (gazda, port) if rez["asculta"] else rez["motiv"])
		linii.append(_t(TEXT_DE_UNDE))
		rez["linii"] = linii
		return rez
	diagnostic = diagnosticReleu(gazda, port, H)
	# CAM0612A (AS543, Vu+ Solo2): cu lista goala si fara trecerea singura releul nu e folosit, deci starea portului lui nu
	# se mai arata (randul „rulează, dar nu ascultă pe portul Stream Relay” speria degeaba); ramane randul listei goale
	folosit = bool(chei or automate or pornit)
	rez.update(cauza=diagnostic["cauza"], pornire=diagnostic["pornire"] if folosit else None)
	if chei or automate:
		rez["asculta"] = diagnostic["asculta"]
	rez["motiv"] = "" if diagnostic["asculta"] or not folosit else diagnostic["text"]
	if folosit:
		linii.append(diagnostic["text"])
	linii.append(_t(TEXT_DE_UNDE))
	rez["linii"] = linii
	return rez


# ultima stare ceruta de ecranul setarilor: (ora, randurile); ecranul o cere la fiecare rand ales si la 3 s, iar un releu
# pe alt aparat care nu raspunde ar tine firul enigma2 TERMEN_VERIFICARE_S la fiecare cerere
_STARE_RECENTA = [None, []]
STARE_RECENTA_S = 2.5


def liniiStare(ceas=time.time):
	"""Randurile starii pentru ecranul setarilor Stream Relay (atributul hdsStare al setarilor, Screens/Setup.py) si
	pagina lui web; aceleasi randuri cel mult STARE_RECENTA_S."""
	acum = ceas()
	cand, linii = _STARE_RECENTA
	if cand is not None and 0 <= acum - cand < STARE_RECENTA_S:
		return list(linii)
	try:
		linii = stare(cu_diagnostic=False)["linii"]
	except Exception as e:
		_jurnal("starea: %r" % (e,))
		linii = []
	_STARE_RECENTA[0], _STARE_RECENTA[1] = acum, list(linii)
	return linii


def _anuntaPeTelevizor(text):
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text, MessageBox.TYPE_INFO, TIMP_MESAJ_S, "HdsStreamRelay")
	except Exception as e:
		_jurnal("mesajul de pe televizor: %r" % (e,))


# ------------------------------------------------------------------ lista

class Releu(object):
	"""Lista canalelor, trecerea singura si legatura la zap. Un singur obiect pe proces (releu())."""

	def __init__(self, fisier=FISIER, extensii=None, configurare=None, anunta=None, module=None, ceas=None,
			automat=None, fisier_automat=FISIER_AUTOMAT, lamedb=LAMEDB, monoton=None, softcsa=None, extensii_grup=None):
		# trecerea singura (0.7.4): `automat` = (pornita, multimea CAID) pentru probe, altfel din config
		self._automatConf = automat
		# SoftCSA (0.7.4): (stare(), canalCsaAlt(ref)) pentru probe, altfel Components.HdsSoftCsa
		self._softcsa = softcsa
		self._incercareSoft = None      # (nav, cheie, legatura): canal pornit direct pe incercare
		self._softEsuate = set()
		self._softImagine = False
		self._softFaraCuvinte = None    # legatura modulului pe care incercarea n-a adus cuvinte
		self._softNecunoscuteEsuate = {}  # channel -> connection, bounded; never disables known CSA-ALT channels
		self._ceasSoft = None
		# primul zap dupa pornire (WCR): [nav, playref, cheie, fel, termen asteptare, termen trecere, pe releu]
		self._asteptareModul = None
		self._modulAsteptat = False     # asteptarea s-a facut o data de la pornire (nu se mai face)
		self._ceasModul = None
		self.fisierAutomat = fisier_automat
		self.lamedb = lamedb
		self._monoton = monoton or time.monotonic
		self._invatate = set()          # cheile scurte tinute minte la redare
		self._exceptii = set()          # cheile scurte scoase de om din trecerea singura
		self._amprentaAutomat = None
		self._cititAutomat = False
		self.automatNumaiCitire = False
		self._dinLamedb = frozenset()   # cheile scurte potrivite singure din lamedb
		self._lamedbPentru = None       # (amprenta lamedb, multimea CAID) pentru care e facuta _dinLamedb
		self._lamedbLucrare = None
		self._zapLamedb = None
		self._ceasLamedb = None
		self._verificatAutomat = None   # ora (monoton) ultimei verificari a celor doua fisiere
		self._urmarit = None            # [nav, cheie, cheie scurta, ora zap-ului, fel]: canal pornit direct, ascultat
		self._areImagine = False        # a venit imagine de la zap-ul urmarit (evVideoSizeChanged si celelalte)
		self._ceasIcam = None
		self._navEv = None              # lista nav.event in care sta ascultatorul
		self.fisier = fisier
		self._extensii = extensii      # lista Navigation.playServiceExtensions (probele dau una a lor)
		# lista Navigation.grupFaraTuner; cand probele dau `extensii`, numai cea data aici (None = fara legare pe grup)
		self._extensiiGrup = extensii_grup
		self._configurare = configurare  # (gazda, port, intarziere_ms) pentru probe; altfel din config
		self._anunta = anunta or _anuntaPeTelevizor   # mesajul de pe televizor (probele dau o functie a lor)
		self._module = module          # Components.HdsModuleAcces (probele dau unul fals)
		self._ceasMesaj = ceas or time.time
		self._ultimulMesaj = (None, 0.0)  # (textul, ora) ultimului mesaj despre releul care nu raspunde
		self._chei = []
		self._amprenta = None
		self._citit = False
		self.numaiCitire = False
		self._lacat = threading.Lock()
		self._prinReleu = False         # serviciul pornit de ultimul zap a mers prin releu
		self._refReleu = None           # ... si cheia canalului lui (sesiunea 8001 a releului e pe transponderul lui)
		self._ceas = None
		self._asteapta = None           # (nav, playref, text releu, cheia releului vechi, fel): pornirea dupa intarziere
		self._eliberare = None          # (nav, playref, cheia releului vechi, ora limita): pornire directa amanata
		self._ceasEliberare = None

	# ---- fisierul
	def _amprentaFisier(self):
		try:
			s = os.stat(self.fisier)
		except OSError as e:
			if e.errno in (errno.ENOENT, errno.ENOTDIR):
				return "lipseste"
			return None
		return (s.st_size, s.st_mtime_ns, s.st_ino)

	def _citeste(self, fortat=False):
		amprenta = self._amprentaFisier()
		if self._citit and not fortat and amprenta == self._amprenta:
			return
		if amprenta == "lipseste":
			self._chei, self._amprenta, self._citit, self.numaiCitire = [], amprenta, True, False
			return
		try:
			if amprenta is None or amprenta[0] > MAX_OCTETI:
				raise IOError("fisierul nu se poate citi sau e prea mare")
			with open(self.fisier, "r", encoding="utf-8", errors="replace") as f:
				randuri = f.read().splitlines()
		except (IOError, OSError) as e:
			# numai citire: nu se scrie peste un fisier necitit (lista din memorie ramane)
			_jurnal("lista nu se poate citi (%s): ramane cea de dinainte, fara scriere" % e)
			self.numaiCitire, self._citit = True, True
			self._amprenta = amprenta
			return
		chei = []
		vazute = set()
		for r in randuri:
			k = cheie(r.strip())
			if k and k not in vazute and len(chei) < MAX_CANALE:
				vazute.add(k)
				chei.append(k)
		self._chei, self._amprenta, self._citit, self.numaiCitire = chei, amprenta, True, False

	def _scrie(self, chei):
		if self.numaiCitire:
			return False
		nou = self.fisier + ".nou"
		try:
			if not chei:
				try:
					os.remove(self.fisier)
				except OSError as e:
					if e.errno != errno.ENOENT:
						raise
			else:
				with open(nou, "w", encoding="utf-8") as f:
					f.write("".join(k + "\n" for k in chei))
					f.flush()
					os.fsync(f.fileno())
				os.replace(nou, self.fisier)
		except (IOError, OSError) as e:
			_jurnal("lista nu s-a scris: %s" % e)
			try:
				os.remove(nou)
			except OSError:
				pass
			return False
		self._chei = list(chei)
		self._amprenta = self._amprentaFisier()
		return True

	# ---- citirea listei
	def chei(self):
		with self._lacat:
			self._citeste()
			return list(self._chei)

	@property
	def data(self):
		return self.chei()

	def getData(self):
		return self.chei()

	def checkService(self, ref):
		"""True daca canalul trece prin releu: din lista omului sau singur (trecerea singura, 0.7.4)."""
		k = cheie(ref)
		return bool(k) and self.fel(k) is not None

	def fel(self, k):
		"""Cum trece prin releu canalul cu cheia de lista `k`: "lista", "automat" sau None."""
		with self._lacat:
			self._citeste()
			if k in self._chei:
				return "lista"
			pornit, alese = self.automat()
			if pornit and self._automatFaraLacat(k, alese):
				return "automat"
		return None

	def reload(self):
		with self._lacat:
			self._citeste(fortat=True)
			self._verificatAutomat = None
			gol = not self._chei
		self.actualizeazaLegatura(gol)

	# ---- trecerea singura (0.7.4)
	def _setareaAutomat(self):
		"""(pornita, multimea CAID) numai din setare (alegerea omului); (False, multime goala) fara setari (probele de pe
		PC, pornirea)."""
		if self._automatConf is not None:
			return self._automatConf
		try:
			from Components.config import config
			m = config.misc
			return bool(m.hds_streamrelay_icam.value), caidDinText(m.hds_streamrelay_icam_caid.value)
		except Exception:
			return False, frozenset()

	def automat(self):
		"""(pornita, multimea CAID): din setare; pornita si cu setarea oprita cat SoftCSA e negata (_faraSoftCsa,
		NVC0812A), cu sistemele din setare (gol = cele din fabrica). In negare trec numai canalele invatate la redare
		(_cuLamedb: lamedb nu se citeste in calea zap-ului)."""
		pornit, alese = self._setareaAutomat()
		if not pornit and self._faraSoftCsa():
			return True, alese or caidDinText(CAID_FABRICA)
		return pornit, alese

	def _numaiNegare(self):
		"""Trecerea singura vine numai din negarea SoftCSA (setarea oprita): fara lamedb, cu intoarcerea pe direct cand SoftCSA
		devine gata."""
		return not self._setareaAutomat()[0] and self._faraSoftCsa()

	def _softCsaInBinar(self):
		"""Nucleul stie SoftCSA pe acest receptor (starea are „receptor” 1). Fara stare (binar vechi, probele de pe PC fara
		stare data): False, deci totul ca inainte."""
		return bool(self._softCsaStare().get("receptor"))

	def _faraSoftCsa(self):
		"""NVC0812A: SoftCSA e in binar, dar nu e gata acum (niciun modul nu da cheile CSA-ALT prin soclu): canalele ICAM
		trec singure prin releul modulului, ca sa nu ramana negre."""
		s = self._softCsaStare()
		return bool(s.get("receptor")) and not s.get("gata")

	def _amprentaDe(self, cale):
		try:
			s = os.stat(cale)
		except OSError as e:
			return "lipseste" if e.errno in (errno.ENOENT, errno.ENOTDIR) else None
		return (s.st_size, s.st_mtime_ns, s.st_ino)

	def _improspateazaAutomat(self, alese, fortat=False):
		"""Fisierul automat si lamedb citite din nou numai cand s-au schimbat, verificate cel mult o data la
		VERIFICARE_AUTOMAT_S (si pe loc cand s-au schimbat sistemele alese). Sub lacat."""
		acum = self._monoton()
		lucrare = self._lamedbLucrare
		if lucrare is not None:
			if not lucrare['gata'].is_set():
				return
			self._lamedbLucrare = None
			if lucrare['cheie'][1] == alese and lucrare.get('valid'):
				self._dinLamedb = lucrare['date']
				self._lamedbPentru = lucrare['cheie']
			else:
				fortat = True
		if self._lamedbPentru is None or self._lamedbPentru[1] != alese:
			fortat = True
		if not fortat and self._verificatAutomat is not None and 0 <= acum - self._verificatAutomat < VERIFICARE_AUTOMAT_S:
			return
		self._verificatAutomat = acum
		self._citesteAutomat()
		amprenta = self._amprentaDe(self.lamedb)
		if self._lamedbPentru != (amprenta, alese):
			if self._lamedbPentru is not None and self._lamedbPentru[1] != alese:
				self._dinLamedb = frozenset()
			if amprenta in ('lipseste', None):
				self._dinLamedb = frozenset()
				self._lamedbPentru = (amprenta, alese)
				return
			lucrare = {'cheie': (amprenta, alese), 'gata': threading.Event(),
				'date': self._dinLamedb, 'valid': True}
			self._lamedbLucrare = lucrare
			cale = self.lamedb

			def citeste():
				t = time.monotonic()
				try:
					lucrare['date'] = citesteLamedb(cale, alese)
					lucrare['valid'] = self._amprentaDe(cale) == amprenta
					_jurnal('lamedb: %d canale cu %s citite pe lucrator (%.0f ms)' % (
						len(lucrare['date']), textCaid(alese), (time.monotonic() - t) * 1000))
				except Exception as e:
					_jurnal('citirea lamedb: %s' % type(e).__name__)
				finally:
					lucrare['gata'].set()
			try:
				threading.Thread(target=citeste, name='hds-releu-lamedb', daemon=True).start()
			except Exception:
				self._lamedbLucrare = None
				self._verificatAutomat = None
				raise
			# Pe liste mici fotografia ajunge imediat; pe flash lent UI asteapta cel mult 5 ms.
			if lucrare['gata'].wait(0.005) and lucrare.get('valid'):
				self._dinLamedb = lucrare['date']
				self._lamedbPentru = lucrare['cheie']
				self._lamedbLucrare = None

	def _citesteAutomat(self):
		amprenta = self._amprentaDe(self.fisierAutomat)
		if self._cititAutomat and amprenta == self._amprentaAutomat:
			return
		if amprenta == "lipseste":
			self._invatate, self._exceptii, self._amprentaAutomat = set(), set(), amprenta
			self._cititAutomat, self.automatNumaiCitire = True, False
			return
		try:
			if amprenta is None or amprenta[0] > MAX_OCTETI:
				raise IOError("fisierul nu se poate citi sau e prea mare")
			with open(self.fisierAutomat, "r", encoding="utf-8", errors="replace") as f:
				randuri = f.read().splitlines()
		except (IOError, OSError) as e:
			# ca la lista: un fisier necitit nu se scrie niciodata peste
			_jurnal("canalele trecute singur nu se pot citi (%s): raman cele de dinainte, fara scriere" % e)
			self._cititAutomat, self.automatNumaiCitire, self._amprentaAutomat = True, True, amprenta
			return
		invatate, exceptii = set(), set()
		for r in randuri:
			r = r.strip().upper()
			if len(r) > 1 and r[0] in "+-" and _CHEIE_SCURTA.match(r[1:]):
				tinta = invatate if r[0] == "+" else exceptii
				if len(tinta) < MAX_CANALE:
					tinta.add(r[1:])
		self._invatate, self._exceptii, self._amprentaAutomat = invatate, exceptii, amprenta
		self._cititAutomat, self.automatNumaiCitire = True, False

	def _scrieAutomat(self, invatate, exceptii):
		"""Fisierul automat dintr-o miscare (temporar + fsync + rename); gol = sters. Sub lacat."""
		if self.automatNumaiCitire:
			return False
		nou = self.fisierAutomat + ".nou"
		try:
			if not invatate and not exceptii:
				try:
					os.remove(self.fisierAutomat)
				except OSError as e:
					if e.errno != errno.ENOENT:
						raise
			else:
				with open(nou, "w", encoding="utf-8") as f:
					f.write("# Stream Relay, trecerea singura: + canal tinut minte, - canal scos de om (SID:TSID:ONID:NS)\n")
					f.write("".join("+%s\n" % k for k in sorted(invatate)))
					f.write("".join("-%s\n" % k for k in sorted(exceptii)))
					f.flush()
					os.fsync(f.fileno())
				os.replace(nou, self.fisierAutomat)
		except (IOError, OSError) as e:
			_jurnal("canalele trecute singur nu s-au scris: %s" % e)
			try:
				os.remove(nou)
			except OSError:
				pass
			return False
		self._invatate, self._exceptii = set(invatate), set(exceptii)
		self._amprentaAutomat = self._amprentaDe(self.fisierAutomat)
		return True

	def _trecSingure(self, alese):
		"""Cheile scurte care trec singure acum, fara cele scoase de om. Sub lacat. NVC0812A: cand trecerea vine numai din
		negarea SoftCSA (setarea oprita), numai canalele invatate la redare: lamedb nu se citeste in calea zap-ului (zap-ul
		de pornire, cand modulul nu s-a legat inca, si receptoarele fara modul)."""
		if self._numaiNegare():
			self._citesteAutomat()
			return self._invatate - self._exceptii
		self._improspateazaAutomat(alese)
		return (self._invatate | self._dinLamedb) - self._exceptii

	def _automatFaraLacat(self, k, alese):
		"""Canalul (cheia de lista) trece singur: tinut minte sau stiut din lamedb (in negare numai tinut minte), si
		nescos de om. Sub lacat."""
		ks = cheieScurta(k)
		if not ks:
			return False
		return ks in self._trecSingure(alese)

	def numarAutomate(self):
		"""Cate canale trec singure acum (tinute minte sau din lamedb, fara cele scoase de om)."""
		pornit, alese = self.automat()
		if not pornit:
			return 0
		with self._lacat:
			return len(self._trecSingure(alese))

	def instantaneu(self):
		"""Multimea canalelor care trec prin releu acum (lista + trecerea singura), pentru multe intrebari la rand (web:
		`cheie in instantaneu()`), fara sa verifice fisierele la fiecare canal."""
		with self._lacat:
			self._citeste()
			pornit, alese = self.automat()
			if pornit:
				return _Instantaneu(self._chei, self._trecSingure(alese))
			return _Instantaneu(self._chei, ())

	def _invata(self, ks):
		"""Canalul se tine minte (inainte de repornire, ca un alt evUpdatedInfo sa nu-l ia din nou). -> True daca trece."""
		with self._lacat:
			pornit, alese = self.automat()
			if not pornit:
				return False
			self._trecSingure(alese)     # fisierul automat la zi (si lamedb, numai cu setarea pornita)
			if ks in self._exceptii:
				return False
			if ks in self._invatate:
				return True
			if len(self._invatate) >= MAX_CANALE:
				return False
			if not self._scrieAutomat(self._invatate | set([ks]), self._exceptii):
				self._invatate.add(ks)      # nu s-a scris: tinut minte cat ruleaza enigma2
			return True

	# ---- schimbarea listei
	def pune(self, ref, vrea):
		"""Canalul trece prin releu (vrea=True) sau nu mai trece. -> (reusit, trece_acum). Nu atinge redarea.
		Fara trecerea singura: pus in lista sau scos de acolo, ca pana in 0.7.4. Cu ea: vrea=False scoate canalul din
		lista si, daca ar trece tot singur, il pune la exceptii; vrea=True il scoate din exceptii si, daca tot nu trece,
		il pune in lista. Fisierul listei ramane numai al omului."""
		k = cheie(ref)
		if not k:
			return False, False
		with self._lacat:
			self._citeste()
			pornit, alese = self.automat()
			ks = cheieScurta(k)
			automat = pornit and self._automatFaraLacat(k, alese)
			in_lista = k in self._chei
			if vrea == (in_lista or automat):
				return True, vrea
			chei = list(self._chei)
			if vrea:
				if pornit and ks in self._exceptii:
					if not self._scrieAutomat(self._invatate, self._exceptii - set([ks])):
						return False, False
					automat = self._automatFaraLacat(k, alese)
				if not automat and not in_lista:
					if len(chei) >= MAX_CANALE:
						return False, False
					chei.append(k)
					if not self._scrie(chei):
						return False, False
			else:
				if in_lista:
					chei.remove(k)
					if not self._scrie(chei):
						return False, True
				if automat:
					if not self._scrieAutomat(self._invatate, self._exceptii | set([ks])):
						return False, True
			trece = k in self._chei or (pornit and self._automatFaraLacat(k, alese))
			gol = not self._chei
		self.actualizeazaLegatura(gol)
		return True, trece

	def toggle(self, nav, service):
		"""Pune sau scoate canalul; daca ruleaza acum pe televizor, il porneste din nou, ca schimbarea sa se vada."""
		ok, in_lista = self.pune(service, not self.checkService(service))
		if ok and nav is not None:
			try:
				acum = nav.getCurrentlyPlayingServiceReference()
				if acum is not None and cheie(acum) == cheie(service):
					nav.playService(acum, forceRestart=True)
			except Exception as e:
				_jurnal("canalul nu s-a pornit din nou: %s" % e)
		return ok, in_lista

	# ---- setarile
	def configurare(self):
		"""(gazda, port, intarziere_ms) din setari."""
		if self._configurare is not None:
			return self._configurare
		try:
			from Components.config import config
			m = config.misc
			gazda = gazdaDinAdresa(m.acces_streamrelay_url.value) or "127.0.0.1"
			port = int(m.acces_streamrelay_port.value or PORT_IMPLICIT)
			intarziere = max(0, int(m.acces_streamrelay_delay.value or 0))
		except Exception as e:
			_jurnal("setarile: %s" % e)
			return "127.0.0.1", PORT_IMPLICIT, 0
		if not 0 < port < 65536:
			port = PORT_IMPLICIT
		return gazda, port, min(intarziere, 5000)

	def asculta(self, gazda, port):
		"""True daca un program asculta la gazda:port (releul pornit)."""
		s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
		s.settimeout(TERMEN_VERIFICARE_S)
		try:
			s.connect((gazda, port))
			return True
		except (OSError, socket.timeout):
			return False
		finally:
			s.close()

	def textRedare(self, ref, nume=None):
		"""Textul referintei releului pentru un canal care trece prin releu (din lista sau singur), sau None (nu trece,
		releul nu e pe receptor)."""
		k = cheie(ref)
		if not k or self.fel(k) is None:
			return None
		return self._textPentru(k, ref, nume)

	def _textPentru(self, k, ref, nume=None):
		gazda, port, _intarziere = self.configurare()
		if gazda not in GAZDE_LOCALE and not releuInRetea(gazda):
			_jurnal("adresa releului %s nu e pe receptor (nici in reteaua de acasa permisa): canalul porneste direct" % gazda)
			return None
		if nume is None:
			nume = _numeCanal(ref)
		return textReleu(k, "127.0.0.1" if gazda == "localhost" else gazda, port, nume)

	def streamrelayChecker(self, playref):
		"""Pentru pluginuri: (referinta releului, True) pentru un canal care trece prin releu (din lista sau singur), altfel
		(playref, False)."""
		text = self.textRedare(playref)
		if text is None:
			return playref, False
		from enigma import eServiceReference
		return eServiceReference(text), True

	# ---- legatura la zap
	def _lista(self):
		if self._extensii is not None:
			return self._extensii
		try:
			from Navigation import Navigation
		except Exception:
			return None
		return Navigation.playServiceExtensions

	def _listaGrup(self):
		if self._extensii is not None:
			return self._extensiiGrup
		try:
			from Navigation import Navigation
		except Exception:
			return None
		return getattr(Navigation, "grupFaraTuner", None)

	def actualizeazaLegatura(self, gol=None):
		"""Legatura la zap numai cat lista are canale, trecerea singura e pornita sau binarul stie SoftCSA (NVC0812A: cat
		SoftCSA e negata, trecerea singura porneste fara setare, iar starea se schimba fara nicio chemare de aici, cand se
		leaga sau pleaca modulul); ascultatorul PMT-ului numai cu trecerea singura pornita. Se cheama si de notificatorul
		setarii (Components/UsageConfig.py). Odata cu laZap se pune si se scoate laGrup (Navigation.grupFaraTuner, la
		inceputul listei)."""
		lista = self._lista()
		if not isinstance(lista, list):
			return
		grup = self._listaGrup()
		if gol is None:
			gol = not self.chei()
		pornit = self.automat()[0]
		if gol and not pornit and not self._softCsaInBinar():
			while laZap in lista:
				lista.remove(laZap)
			while isinstance(grup, list) and laGrup in grup:
				grup.remove(laGrup)
			self._prinReleu = False
		else:
			if laZap not in lista:
				lista.append(laZap)
			if isinstance(grup, list) and laGrup not in grup:
				grup.insert(0, laGrup)
		if not pornit:
			self._opresteUrmarirea()
			self._dezleagaAscultator()

	def _peZap(self, nav, playref):
		"""Extensia de zap: (playref, asincron) sau playref neschimbat."""
		vechi, self._prinReleu = self._prinReleu, False
		vechiRef, self._refReleu = self._refReleu, None
		self._asteapta = None
		self._eliberare = None
		self._asteptareModul = None     # un zap nou: asteptarea modulului pentru canalul vechi nu mai conteaza
		self._zapLamedb = None
		self._opresteUrmarirea()
		k = cheie(playref)
		fel = self.fel(k) if k else None
		if k and self._lamedbLucrare is not None:
			# Aceeasi decizie de releu dupa citire, fara a tine tastele pe loc.
			self._zapLamedb = (nav, playref, getattr(nav, 'hdsGeneratieZap', None), vechi, vechiRef, self._monoton())
			if self._ceasLamedb is None:
				from enigma import eTimer
				self._ceasLamedb = eTimer()
				self._ceasLamedb.callback.append(self._pasLamedb)
			self._ceasLamedb.start(20, True)
			return playref, True
		if fel is None:
			if k:
				self._urmaresteZap(nav, k)
			return self._direct(nav, playref, vechi, vechiRef)
		if self._directPrinSoftCsa(nav, k, fel, playref):
			return self._direct(nav, playref, vechi, vechiRef)
		if not vechi and self._asteaptaModulul(nav, playref, k, fel):
			return playref, True
		text = self._textPentru(k, playref)
		if text is None:
			return self._direct(nav, playref, vechi, vechiRef)
		gazda, port, intarziere = self.configurare()
		if not self.asculta("127.0.0.1" if gazda == "localhost" else gazda, port):
			_jurnal("releul nu raspunde la %s:%d: canalul porneste direct" % (gazda, port))
			# canalele trecute singur pornesc direct fara mesaj (098C / 098D sunt si pe canale cu simulcrypt)
			if fel == "lista":
				self._mesajReleuOprit("127.0.0.1" if gazda == "localhost" else gazda, port)
			return self._direct(nav, playref, vechi, vechiRef)
		if vechi and intarziere > 0:
			self._asteapta = (nav, playref, text, vechiRef, fel)
			self._pornesteCeas(intarziere)
			return playref, True
		if self._reda(nav, text):
			self._prinReleu, self._refReleu = True, k
			self._urmaresteIntoarcerea(nav, playref, k, fel)
			return playref, True
		return self._direct(nav, playref, vechi, vechiRef)

	def _pasLamedb(self):
		asteptare = self._zapLamedb
		if asteptare is None:
			return
		nav, ref, generatie, vechi, vechiRef, inceput = asteptare
		if (getattr(nav, 'hdsGeneratieZap', None) != generatie or
				cheie(nav.getCurrentlyPlayingServiceReference()) != cheie(ref)):
			self._zapLamedb = None
			return
		with self._lacat:
			self._improspateazaAutomat(self.automat()[1])
		if self._lamedbLucrare is not None:
			if self._monoton() - inceput >= 10:
				self._zapLamedb = None
				_jurnal('lamedb inca se citeste: canalul porneste direct, urmarirea PMT ramane activa')
				self._urmaresteZap(nav, cheie(ref))
				continuare = self._direct(nav, ref, vechi, vechiRef)
				if not isinstance(continuare, tuple):
					_pornesteDirect(nav, continuare)
				return
			self._ceasLamedb.start(20, True)
			return
		self._zapLamedb = None
		self._prinReleu, self._refReleu = vechi, vechiRef
		nav.playService(ref, checkParentalControl=False, forceRestart=True)

	def _direct(self, nav, playref, vechi, vechiRef):
		"""Canalul porneste direct (pe tuner). Daca zap-ul vine de pe un canal redat prin releu, sesiunea 8001 a releului
		inca tine tunerul cateva clipe: releul afla abia acum ca playerul a plecat si isi inchide cererea dupa aceea, iar
		serviciul nou ar gasi tunerul ocupat („Tunerul este ocupat”, receptorul de probe SF8008 cu un singur tuner de satelit, 11.11.2026). Pe alt
		transponder, pornirea se amana pana cand sesiunea il lasa (verificat la ELIBERARE_PAS_MS, cel mult ELIBERARE_MAX_S),
		ca la plecarea de pe canalele DAB/T2 (Hds/DabT2/pornire.py). -> playref sau (playref, True) cand se amana."""
		if not vechi or not vechiRef or _acelasiTransponder(cheie(playref) or "", vechiRef):
			return playref
		if not _sesiuni8001(vechiRef):
			return playref
		# playerul a plecat deja de pe releu (stopService inainte de extensii): sesiunea veche nu mai are cui da fluxul,
		# deci se opreste pe loc; daca serverul tot o mai tine (alt client pe acelasi canal), se asteapta
		_opreste8001(vechiRef)
		if not _sesiuni8001(vechiRef):
			return playref
		_jurnal("astept ca releul sa lase tunerul (%s) inainte de %s" % (vechiRef, cheie(playref)))
		self._eliberare = (nav, playref, vechiRef, time.time() + ELIBERARE_MAX_S)
		if self._ceasEliberare is None:
			from enigma import eTimer
			self._ceasEliberare = eTimer()
			self._ceasEliberare.callback.append(self._pasEliberare)
		self._ceasEliberare.start(ELIBERARE_PAS_MS, True)
		return playref, True

	def _pasEliberare(self):
		e = self._eliberare
		if e is None:
			return
		nav, playref, vechiRef, pana = e
		try:
			acum = nav.getCurrentlyPlayingServiceReference()
		except Exception:
			acum = None
		if acum is None or cheie(acum) != cheie(playref):
			self._eliberare = None      # alt zap intre timp: el are grija de tuner
			return
		if _sesiuni8001(vechiRef) and time.time() < pana:
			self._ceasEliberare.start(ELIBERARE_PAS_MS, True)
			return
		self._eliberare = None
		_pornesteDirect(nav, playref)

	def _releuTelevizorului(self):
		"""Cheia canalului a carui sesiune 8001 a releului e inca a televizorului: canalul redat acum prin releu, sau, in
		fereastra de dupa plecarea de pe el (pornirea amanata: _eliberare, _asteapta), canalul vechi. None altfel."""
		if self._prinReleu and self._refReleu:
			return self._refReleu
		for a, i in ((self._eliberare, 2), (self._asteapta, 3)):
			if a is not None and len(a) > i and a[i]:
				return a[i]
		return None

	def _peGrup(self, nav, grup, inregistrare):
		"""Extensia grupului de alternative fara alternativa libera (Navigation.grupFaraTuner). De obicei zap-ul pe grup
		trece si fara ea: canalul de pe televizor e cel ignorat la alegere, iar tunerul tinut numai de sesiunea releului
		conteaza liber (lib/dvb/dvb.cpp, hdscedare::liveOnly); apoi _peZap / _direct opresc sesiunea. Nu trece cand
		acelasi canal il cere prin releu si un aparat din casa (mai multe sesiuni de pe receptor, pe care
		server8001.la_grup nu le atinge) sau in fereastra de dupa plecarea de pe un canal prin releu (navigatia e deja pe
		canalul nou). Aceeasi regula ca in _direct: la zap, cand o alternativa DVB e pe alt transponder, sesiunile 8001 ale
		canalului releului se opresc pe loc. La o inregistrare nimic: canalul prin releu e televizorul, care isi tine
		tunerul, ca pe orice canal. -> True daca s-a oprit ceva."""
		if inregistrare:
			return False
		vechiRef = self._releuTelevizorului()
		if not vechiRef or not _sesiuni8001(vechiRef):
			return False
		alternative = [k for k in (cheie(t) for t in nav.alternativeDvb(grup)) if k]
		if not any(not _acelasiTransponder(k, vechiRef) for k in alternative):
			return False
		_jurnal("televizorul cere grupul de alternative (%s): opresc sesiunea 8001 a releului (%s)" % (
			", ".join(alternative)[:300], vechiRef))
		_opreste8001(vechiRef)
		return True

	def _mesajReleuOprit(self, gazda, port):
		"""Pe televizor, de ce canalul din lista porneste fara releu (motivReleu); acelasi motiv se arata din nou numai
		dupa REPETARE_MESAJ_S, ca zap-urile prin lista sa nu-l aduca la fiecare canal. Nicio eroare nu opreste zap-ul."""
		try:
			motiv = motivReleu(gazda, port, self._module)
			acum = self._ceasMesaj()
			vechi, cand = self._ultimulMesaj
			if motiv == vechi and 0 <= acum - cand < REPETARE_MESAJ_S:
				return
			self._ultimulMesaj = (motiv, acum)
			self._anunta(motiv + " " + _t(TEXT_PORNESTE_DIRECT))
		except Exception as e:
			_jurnal("mesajul releului: %r" % (e,))

	def _reda(self, nav, text):
		from enigma import eServiceReference
		pnav = getattr(nav, "pnav", None)
		if pnav is None:
			return False
		rez = pnav.playService(eServiceReference(text))
		if rez:
			_jurnal("playerul nu porneste prin releu (%s): canalul porneste direct" % rez)
			return False
		return True

	def _pornesteCeas(self, ms):
		if self._ceas is None:
			from enigma import eTimer
			self._ceas = eTimer()
			self._ceas.callback.append(self._dupaIntarziere)
		self._ceas.start(ms, True)

	def _dupaIntarziere(self):
		a, self._asteapta = self._asteapta, None
		if a is None:
			return
		nav, playref, text = a[:3]
		# alt zap intre timp: nimic
		acum = nav.getCurrentlyPlayingServiceReference()
		if acum is None or cheie(acum) != cheie(playref):
			return
		if self._reda(nav, text):
			self._prinReleu, self._refReleu = True, cheie(playref)
			self._urmaresteIntoarcerea(nav, playref, cheie(playref), a[4] if len(a) > 4 else None)
		else:
			_pornesteDirect(nav, playref)

	# ---- SoftCSA (0.7.4): canalele CSA-ALT direct, fara releu
	def _softCsaStare(self):
		"""Starea din nucleu (Components/HdsSoftCsa.stare); {} cand citirea cade. Nicio eroare nu opreste zap-ul."""
		try:
			if self._softcsa is not None:
				return dict(self._softcsa[0]() or {})
			from Components import HdsSoftCsa
			return HdsSoftCsa.stare()
		except Exception as e:
			_jurnal("starea SoftCSA: %r" % (e,))
			return {}

	def _stareServiciu(self, ref):
		try:
			if self._softcsa is not None and len(self._softcsa) > 2:
				return dict(self._softcsa[2](ref) or {})
			from Components import HdsSoftCsa
			return HdsSoftCsa.serviciu(ref)
		except Exception:
			return {}

	def _peServiciu(self):
		if self._softcsa is not None:
			return len(self._softcsa) > 2
		try:
			from Components.HdsSoftCsa import optimizare
			from enigma import hdsAccesServiciu
			return optimizare("hds_acces_releu_serviciu") and callable(hdsAccesServiciu)
		except ImportError:
			return False

	def _softCsaDovedit(self, ref=None):
		"""Dovada pentru canalul cerut; modul vechi ramane ales prin setare."""
		s = self._softCsaStare()
		if self._peServiciu():
			d = self._stareServiciu(ref)
			return bool(s.get("gata") and d.get("pes_bune", 0) and d.get("pachete", 0)
				and 0 <= d.get("cw_varsta_ms", -1) < 20000)
		return bool(s.get("gata") and s.get("dovedit"))

	def _csaAltNucleu(self, ref):
		"""Ce stie nucleul despre canal: 2 au venit cuvinte, 1 CSA-ALT, 0 nu, -1 necunoscut."""
		try:
			if self._softcsa is not None:
				return int(self._softcsa[1](ref))
			from Components import HdsSoftCsa
			return HdsSoftCsa.canalCsaAlt(ref)
		except Exception:
			return -1

	def _esteIcam(self, k):
		"""Canalul din lista e ICAM: tinut minte de trecerea singura sau din lamedb cu sistemele alese (din fabrica
		098C, 098D cand setarea e oprita). Nu se uita la exceptiile omului: ele spun numai „nu singur”."""
		ks = cheieScurta(k)
		if not ks:
			return False
		pornit, alese = self.automat()
		if not alese:
			alese = caidDinText(CAID_FABRICA)
		with self._lacat:
			self._improspateazaAutomat(alese)
			return ks in self._invatate or ks in self._dinLamedb

	def _incearcaNecunoscut(self, canal):
		if canal != -1:
			return False
		try:
			from Components.config import config
			return bool(config.misc.hds_streamrelay_necunoscute.value)
		except (ImportError, AttributeError, KeyError):
			return False

	def _directPrinSoftCsa(self, nav, k, fel, playref):
		"""Hotararea SoftCSA de mai jos; cand canalul porneste direct, paza buclei (PazaBuclei) urmareste daca bucla scrie
		in decodor si, daca nu, il trece pe fluxul local 8001."""
		direct = self._directPrinSoftCsaFaraPaza(nav, k, fel, playref)
		if direct:
			try:
				pazaBuclei().armeaza(nav, playref, self)
			except Exception as e:
				_jurnal("paza buclei SoftCSA: %r" % (e,))
		return direct

	def _directPrinSoftCsaFaraPaza(self, nav, k, fel, playref):
		"""Zap-ul ocoleste releul: SoftCSA gata si canalul CSA-ALT (trecut singur, deci ICAM; din lista, numai daca e ICAM
		sau nucleul l-a vazut CSA-ALT), iar cuvintele au venit (pe canal sau de la modul) sau incercarea directa de pe
		legatura de acum n-a fost facuta inca. Un rand in jurnal."""
		if self._peServiciu():
			return self._directDupaProgres(nav, k, fel, playref)
		s = self._softCsaStare()
		if not s.get("gata"):
			return False
		canal = self._csaAltNucleu(playref)
		necunoscut = fel == "lista" and self._incearcaNecunoscut(canal) and not self._esteIcam(k)
		if fel == "lista" and canal < 1 and not self._esteIcam(k) and not necunoscut:
			return False
		ks = cheieScurta(k) or k
		if canal == 2 or (s.get("dovedit") and not necunoscut):
			_jurnal("SoftCSA: canalul %s (%s) porneste direct, fara releu (%s)" % (ks, fel,
				"au venit cuvinte pentru el" if canal == 2 else "modulul da cuvintele CSA-ALT"))
			return True
		legatura = s.get("conexiune")
		if necunoscut and k in self._softNecunoscuteEsuate and self._softNecunoscuteEsuate[k] == legatura:
			return False
		if legatura == self._softFaraCuvinte:
			return False                # incercarea de pe legatura de acum n-a adus cuvinte: releul, ca inainte
		self._incercareSoft = (nav, k, legatura)
		if self._ceasSoft is None:
			from enigma import eTimer
			self._ceasSoft = eTimer()
			self._ceasSoft.callback.append(self._verificaIncercareSoft)
		self._ceasSoft.start(INCERCARE_SOFTCSA_S * 1000, True)
		_jurnal("SoftCSA: canalul %s (%s) porneste direct, incercare de %d s: modulul n-a dat inca niciun cuvant" % (ks,
			fel, INCERCARE_SOFTCSA_S))
		return True

	def _directDupaProgres(self, nav, k, fel, ref):
		s = self._softCsaStare()
		if not s.get("gata"):
			return False
		if fel == "lista" and self._csaAltNucleu(ref) < 1 and not self._esteIcam(k):
			return False
		d = self._stareServiciu(ref)
		legatura = d.get("conexiune")
		if (k, legatura) in self._softEsuate:
			return False
		self._softImagine = False
		self._incercareSoft = {"nav": nav, "k": k, "legatura": legatura, "t": self._monoton(),
			"inceput": d, "primul_cw": None}
		self._leagaAscultator(nav)
		if self._ceasSoft is None:
			from enigma import eTimer
			self._ceasSoft = eTimer()
			self._ceasSoft.callback.append(self._verificaIncercareSoft)
		self._ceasSoft.start(500, True)
		return True

	def _verificaProgresSoft(self, i):
		nav, k = i["nav"], i["k"]
		ref = nav.getCurrentlyPlayingServiceReference()
		if ref is None or cheie(ref) != k or self._prinReleu or _timeshiftActiv(nav):
			return
		try:
			if nav.getRecordings():
				return
		except AttributeError:
			pass
		except Exception:
			return
		try:
			from Screens.InfoBar import InfoBar
			if getattr(getattr(InfoBar.instance, "session", None), "pipshown", False):
				return
		except (ImportError, AttributeError):
			pass
		try:
			from enigma import eStreamServer
			if eStreamServer.getInstance().getConnectedClients():
				return
		except (ImportError, AttributeError):
			pass
		except Exception:
			return
		s = self._softCsaStare()
		d = self._stareServiciu(ref)
		if d.get("conexiune"):
			if i["legatura"] is None:
				i["legatura"] = d["conexiune"]
			elif d["conexiune"] != i["legatura"]:
				return
		first = i["inceput"]
		if self._softImagine or (d.get("pes_bune", 0) > first.get("pes_bune", 0)
				and d.get("pachete", 0) > first.get("pachete", 0)):
			return
		acum = self._monoton()
		if 0 <= d.get("cw_varsta_ms", -1) < 20000 and d.get("cuvinte", 0) > first.get("cuvinte", 0):
			if i["primul_cw"] is None:
				i["primul_cw"] = acum
		# A relay cannot supply a control word that the module has not supplied.
		# With fresh words, give local decoding a budget derived from this service's ECM time.
		buget = max(3.0, min(12.0, d.get("ecm_ms", 0) / 1000.0 * 3 + 2.0))
		fara_progres = i["primul_cw"] is not None and acum - i["primul_cw"] >= buget
		if not fara_progres:
			if acum - i["t"] < 20 and s.get("gata"):
				self._incercareSoft = i
				self._ceasSoft.start(500, True)
			return
		# Every attempted route change concerns one service and one connection only.
		if self._csaAltNucleu(ref) == 0:
			return
		gazda, port, _ = self.configurare()
		gazda = "127.0.0.1" if gazda == "localhost" else gazda
		if not releuPermis(gazda) or not self.asculta(gazda, port):
			return
		if len(self._softEsuate) >= 64:
			self._softEsuate.clear()
		self._softEsuate.add((k, i["legatura"]))
		try:
			nav.playService(ref, checkParentalControl=False, forceRestart=True)
		except Exception as e:
			_jurnal("trecerea dupa progres: %s" % e)

	def _verificaIncercareSoft(self):
		"""Dupa INCERCARE_SOFTCSA_S de la pornirea directa pe incercare: fara niciun cuvant (nici pe canal, nici de la
		modul) si cu ECM-ul care nu spune „nu e CSA-ALT”, canalul porneste din nou prin releu, iar legatura se tine minte."""
		i, self._incercareSoft = self._incercareSoft, None
		if isinstance(i, dict):
			return self._verificaProgresSoft(i)
		if i is None:
			return
		nav, k, legatura = i
		acum = nav.getCurrentlyPlayingServiceReference()
		if acum is None or cheie(acum) != k or self._prinReleu or _timeshiftActiv(nav):
			return
		s = self._softCsaStare()
		canal = self._csaAltNucleu(acum)
		necunoscut = self._incearcaNecunoscut(canal) and not self._esteIcam(k)
		if (s.get("dovedit") and not necunoscut) or canal in (0, 2) or s.get("conexiune") != legatura:
			return                      # cuvintele au venit, canalul nu e CSA-ALT (merge pe placa) sau alt modul legat
		if necunoscut:
			if len(self._softNecunoscuteEsuate) >= 256:
				self._softNecunoscuteEsuate.pop(next(iter(self._softNecunoscuteEsuate)))
			self._softNecunoscuteEsuate[k] = legatura
		else:
			self._softFaraCuvinte = legatura
		ks = cheieScurta(k) or k
		gazda, port, _intarziere = self.configurare()
		gazda = "127.0.0.1" if gazda == "localhost" else gazda
		if not releuPermis(gazda) or not self.asculta(gazda, port):
			_jurnal("SoftCSA: niciun cuvant CSA-ALT in %d s pe %s, iar releul nu raspunde: canalul ramane direct" % (
				INCERCARE_SOFTCSA_S, ks))
			return
		_jurnal("SoftCSA: niciun cuvant CSA-ALT in %d s pe %s: canalul trece prin releu" % (INCERCARE_SOFTCSA_S, ks))
		try:
			nav.playService(acum, checkParentalControl=False, forceRestart=True)
		except Exception as e:
			_jurnal("canalul nu s-a pornit din nou prin releu: %s" % e)

	# ---- primul zap dupa pornire: modulul inca nelegat (WCR, PRIMUL ZAP DUPA PORNIRE, sus)
	def _asteaptaModulul(self, nav, playref, k, fel):
		"""SoftCSA e in binar, dar niciun modul nu s-a legat inca de la pornire (conexiune 0), iar releul local asculta, deci
		modulul ruleaza si se leaga in clipa urmatoare: canalul ICAM nu porneste acum prin releu, ci asteapta legarea cel mult
		ASTEPTARE_MODUL_S (o singura data pe pornire). -> True cand asteapta (zap-ul e asincron)."""
		if self._modulAsteptat:
			return False
		s = self._softCsaStare()
		if s.get("gata") or not s.get("receptor") or not s.get("biblioteca") or s.get("client"):
			return False
		try:
			if int(s.get("conexiune") or 0):
				return False            # un modul s-a mai legat de la pornire: nu e pornirea
		except (TypeError, ValueError):
			return False
		canal = self._csaAltNucleu(playref)
		if fel == "lista" and canal < 1 and not self._esteIcam(k) and not self._incearcaNecunoscut(canal):
			return False
		gazda, port, _intarziere = self.configurare()
		gazda = "127.0.0.1" if gazda == "localhost" else gazda
		if not releuPermis(gazda) or not self.asculta(gazda, port):
			return False                # fara releu care asculta nu ruleaza niciun modul: nimic de asteptat
		self._modulAsteptat = True
		acum = self._monoton()
		self._asteptareModul = [nav, playref, k, fel, acum + ASTEPTARE_MODUL_S, acum + TRECERE_TARZIE_S, False]
		self._pornesteCeasModul(PAS_MODUL_MS)
		_jurnal("SoftCSA: canalul %s (%s) asteapta legarea modulului de acces, cel mult %d s, inainte de releu" % (
			cheieScurta(k) or k, fel, ASTEPTARE_MODUL_S))
		return True

	def _urmaresteIntoarcerea(self, nav, playref, k, fel):
		"""NVC0812A: canalul a pornit prin releu numai din negarea SoftCSA (setarea oprita, nu din lista). Daca un modul se
		leaga cu cheile CSA-ALT in TRECERE_TARZIE_S (repornirea modulului imaginii, cu releul lui deja pornit), canalul
		porneste o data direct, ca la trecerea tarzie de la pornire (_pasModul, pe releu)."""
		if fel != "automat" or self._asteptareModul is not None or not self._numaiNegare():
			return
		acum = self._monoton()
		self._asteptareModul = [nav, playref, k, fel, acum, acum + TRECERE_TARZIE_S, True]
		self._pornesteCeasModul(PAS_TRECERE_MS)

	def _pornesteCeasModul(self, ms):
		if self._ceasModul is None:
			from enigma import eTimer
			self._ceasModul = eTimer()
			self._ceasModul.callback.append(self._pasModul)
		self._ceasModul.start(ms, True)

	def _pasModul(self):
		"""Ceasul asteptarii: modulul legat -> drumul SoftCSA (direct); termenul trecut -> prin releu, ca inainte, apoi, daca
		modulul se leaga pana la TRECERE_TARZIE_S, canalul porneste o data din nou (trece direct prin _peZap). Alt zap,
		timeshift sau canalul plecat de pe releu: nimic."""
		a = self._asteptareModul
		if a is None:
			return
		nav, playref, k, fel, termen, termen_trecere, pe_releu = a
		try:
			acum_ref = nav.getCurrentlyPlayingServiceReference()
		except Exception:
			acum_ref = None
		if acum_ref is None or cheie(acum_ref) != k:
			self._asteptareModul = None
			return
		ks = cheieScurta(k) or k
		s = self._softCsaStare()
		gata = bool(s.get("gata"))
		if not pe_releu:
			if gata:
				self._asteptareModul = None
				_jurnal("SoftCSA: modulul s-a legat, canalul %s nu mai trece prin releu" % ks)
				if self._directPrinSoftCsa(nav, k, fel, playref):
					_pornesteDirect(nav, playref)
				else:
					self._pornestePrinReleu(nav, playref, k, fel)
				return
			if s.get("client"):
				# legat, dar fara protocolul 3 si cuvintele extinse: SoftCSA nu va fi gata, releul pe loc, fara trecerea tarzie
				self._asteptareModul = None
				_jurnal("SoftCSA: modulul s-a legat fara protocolul 3 si cuvintele extinse: canalul %s porneste prin releu" % ks)
				self._pornestePrinReleu(nav, playref, k, fel)
				return
			if self._monoton() < termen:
				self._pornesteCeasModul(PAS_MODUL_MS)
				return
			_jurnal("SoftCSA: modulul nu s-a legat in %d s: canalul %s porneste prin releu" % (ASTEPTARE_MODUL_S, ks))
			if self._pornestePrinReleu(nav, playref, k, fel):
				a[6] = True
				self._pornesteCeasModul(PAS_TRECERE_MS)
			else:
				self._asteptareModul = None
			return
		if not self._prinReleu or self._refReleu != k or _timeshiftActiv(nav):
			self._asteptareModul = None
			return
		if gata:
			self._asteptareModul = None
			_jurnal("SoftCSA: modulul s-a legat tarziu: canalul %s trece direct, fara releu" % ks)
			try:
				nav.playService(acum_ref, checkParentalControl=False, forceRestart=True)
			except Exception as e:
				_jurnal("canalul nu s-a pornit din nou direct: %s" % e)
			return
		if self._monoton() >= termen_trecere:
			self._asteptareModul = None
			return
		self._pornesteCeasModul(PAS_TRECERE_MS)

	def _pornestePrinReleu(self, nav, playref, k, fel):
		"""Partea releului din _peZap, pentru o pornire amanata: prin releu daca se poate, altfel direct (playerul de baza).
		-> True cand canalul merge acum prin releu."""
		text = self._textPentru(k, playref)
		if text is None:
			_pornesteDirect(nav, playref)
			return False
		gazda, port, _intarziere = self.configurare()
		gazda = "127.0.0.1" if gazda == "localhost" else gazda
		if not self.asculta(gazda, port):
			_jurnal("releul nu raspunde la %s:%d: canalul porneste direct" % (gazda, port))
			if fel == "lista":
				self._mesajReleuOprit(gazda, port)
			_pornesteDirect(nav, playref)
			return False
		if self._reda(nav, text):
			self._prinReleu, self._refReleu = True, k
			return True
		_pornesteDirect(nav, playref)
		return False

	# ---- trecerea singura: invatarea la redare (0.7.4)
	def _urmaresteZap(self, nav, k):
		"""Dupa un zap direct, cu trecerea singura pornita: ascultatorul afla din PMT CAID-urile canalului (o singura data
		pe zap, cel mult FEREASTRA_ZAP_S). Fara soclu si fara fisiere aici: zap-urile obisnuite nu costa nimic."""
		if not self.automat()[0]:
			return
		ks = cheieScurta(k)
		if not ks or ks in self._exceptii:
			return
		if self._softCsaDovedit(k):
			return                      # SoftCSA: canalul ICAM ramane direct, nu se muta pe releu
		if not self._leagaAscultator(nav):
			return
		self._areImagine = False
		self._urmarit = [nav, k, ks, self._monoton(), 0]

	def _opresteUrmarirea(self):
		self._urmarit = None
		if self._ceasIcam is not None:
			self._ceasIcam.stop()

	def _leagaAscultator(self, nav):
		ev = getattr(nav, "event", None)
		if not isinstance(ev, list):
			return False
		if self._navEv is not None and self._navEv is not ev:
			self._dezleagaAscultator()
		if self._laEveniment not in ev:
			ev.append(self._laEveniment)
		self._navEv = ev
		return True

	def _dezleagaAscultator(self):
		ev, self._navEv = self._navEv, None
		if ev is not None:
			while self._laEveniment in ev:
				ev.remove(self._laEveniment)

	def _laEveniment(self, ev):
		"""nav.event: imaginea venita si PMT-ul citit al canalului pornit direct. Repornirea nu se face de aici (lista
		evenimentelor se parcurge acum), ci din ceasul _hotaraste."""
		if isinstance(self._incercareSoft, dict):
			try:
				from enigma import iPlayableService as P
				i = self._incercareSoft
				if (ev in _evenimenteImagine(P)
						and cheie(i["nav"].getCurrentlyPlayingServiceReference()) == i["k"]):
					self._softImagine = True
			except (ImportError, AttributeError):
				pass
		u = self._urmarit
		if u is None:
			return
		try:
			from enigma import iPlayableService as P
		except ImportError:
			return
		if ev in _evenimenteImagine(P):
			self._areImagine = True
			return
		if ev != P.evUpdatedInfo or u[4]:
			return
		nav, k, ks = u[0], u[1], u[2]
		if not 0 <= self._monoton() - u[3] < FEREASTRA_ZAP_S or cheie(nav.getCurrentlyPlayingServiceReference()) != k:
			self._urmarit = None
			return
		# Un raspuns "nu" nu incheie urmarirea (numai o hotarare sau sfarsitul ferestrei): cu PID-urile tinute minte,
		# primul evUpdatedInfo vine inaintea PMT-ului, cu CAID-urile numai din lamedb (lib/dvb/pmt.cpp, getProgramInfo:
		# programul din memorie), deci un canal Sky fara C: pare liber pana soseste PMT-ul adevarat.
		_criptat, caids, video = _caidServiciu(nav)
		if not caids:
			return
		pornit, alese = self.automat()
		potrivire = potrivireCaid(caids, alese) if pornit else 0
		if not potrivire or video <= 0:
			return                      # alt sistem sau radio (deocamdata): se mai asculta pana la sfarsitul ferestrei
		if potrivire == 2 and (not SIMULCRYPT_FARA_IMAGINE or self._areImagine):
			self._urmarit = None        # simulcrypt: ramane direct (sau se vede deja direct)
			return
		u[4] = potrivire
		self._pornesteCeasIcam(0 if potrivire == 1 else ASTEAPTA_IMAGINE_MS)

	def _pornesteCeasIcam(self, ms):
		if self._ceasIcam is None:
			from enigma import eTimer
			self._ceasIcam = eTimer()
			self._ceasIcam.callback.append(self._hotaraste)
		self._ceasIcam.start(ms, True)

	def _hotaraste(self):
		"""Canalul urmarit trece prin releu: tinut minte, apoi pornit din nou (Navigation.playService -> _peZap il vede
		acum ca automat). Nimic daca intre timp a venit imagine (simulcrypt), alt zap, timeshift, sau releul nu asculta."""
		u = self._urmarit
		if u is None or not u[4]:
			return                      # ceas ramas de la alt zap: urmarirea de acum n-a hotarat nimic
		self._urmarit = None
		nav, k, ks, _ora, potrivire = u
		if potrivire == 2 and (self._areImagine or _inaltimeVideo(nav) > 0):
			return
		acum = nav.getCurrentlyPlayingServiceReference()
		if acum is None or cheie(acum) != k or self._prinReleu or _timeshiftActiv(nav):
			return
		if isinstance(self._incercareSoft, dict) and self._incercareSoft.get("k") == k:
			return
		if self._softCsaDovedit(acum):
			_jurnal("SoftCSA: canalul %s ramane direct, nu trece prin releu" % ks)
			return
		gazda, port, _intarziere = self.configurare()
		gazda = "127.0.0.1" if gazda == "localhost" else gazda
		if not releuPermis(gazda) or not self.asculta(gazda, port):
			return
		if not self._invata(ks):
			return
		_jurnal("canalul %s (%s) trece singur prin releu de acum" % (ks, "ICAM" if potrivire == 1 else "fara imagine directa"))
		try:
			# canalul ruleaza deja: fara a doua intrebare a codului pentru parinti
			nav.playService(acum, checkParentalControl=False, forceRestart=True)
		except Exception as e:
			_jurnal("canalul nu s-a pornit din nou prin releu: %s" % e)


class _Instantaneu(object):
	"""Canalele care trec prin releu la un moment dat (lista + trecerea singura), pentru `cheie in ...` fara fisiere."""

	def __init__(self, chei, automate):
		self._chei = frozenset(chei)
		self._automate = frozenset(automate)

	def __contains__(self, k):
		if k in self._chei:
			return True
		return bool(self._automate) and cheieScurta(k) in self._automate

	def __len__(self):
		return len(self._chei) + len(self._automate)


def _evenimenteImagine(P):
	"""Evenimentele care spun ca decodorul da imagine (ca in Components/HdsCulegereCanale.py)."""
	return tuple(x for x in (getattr(P, n, None) for n in ("evVideoSizeChanged", "evVideoProgressiveChanged",
		"evVideoFramerateChanged", "evVideoGammaChanged")) if x is not None)


def _caidServiciu(nav):
	"""(sIsCrypted, CAID-urile, PID-ul video) ale serviciului redat acum, din PMT; (-1, [], -1) cat nu se stiu."""
	try:
		from enigma import iServiceInformation as I
		s = nav.getCurrentService()
		info = s and s.info()
		if info is None:
			return -1, [], -1
		obiect = info.getInfoObject(I.sCAIDs)
		caids = [int(v) & 0xFFFF for v in obiect] if isinstance(obiect, (list, tuple)) else []
		return info.getInfo(I.sIsCrypted), [c for c in caids if c], info.getInfo(I.sVideoPID)
	except Exception as e:
		_jurnal("CAID-urile canalului: %r" % (e,))
		return -1, [], -1


def _inaltimeVideo(nav):
	"""Inaltimea imaginii din decodor (sVideoHeight), 0 cand nu se stie; a doua dovada de imagine, ca in
	Components/HdsEcranNegru.py pe receptoarele fara contorul de cadre."""
	try:
		from enigma import iServiceInformation as I
		s = nav.getCurrentService()
		info = s and s.info()
		return int(info.getInfo(I.sVideoHeight)) if info is not None else 0
	except Exception:
		return 0


def _timeshiftActiv(nav):
	try:
		s = nav.getCurrentService()
		ts = s and s.timeshift()
		return bool(ts and ts.isTimeshiftActive())
	except Exception:
		return False


ELIBERARE_PAS_MS = 100          # plecarea de pe un canal prin releu: cat de des se intreaba daca sesiunea 8001 a plecat
ELIBERARE_MAX_S = 3.0           # ... cel mult atat; apoi canalul porneste oricum


def _sesiuni8001(ref):
	"""Cate sesiuni ale serverului de flux al imaginii (Hds/DabT2/server8001.py) mai tin canalul `ref`; 0 cand nu se
	poate afla (fara server: nimic de asteptat)."""
	try:
		from Hds.DabT2 import server8001
		return int(server8001.sesiuni_deschise(ref) or 0)
	except Exception:
		return 0


def _opreste8001(ref):
	"""Sesiunile serverului de flux de pe canalul `ref` oprite pe loc (server8001.opreste_sesiunile). Nu arunca."""
	try:
		from Hds.DabT2 import server8001
		return server8001.opreste_sesiunile(ref)
	except Exception as e:
		_jurnal("oprirea sesiunii 8001 a releului: %r" % (e,))
		return 0


def _acelasiTransponder(a, b):
	"""Doua chei de canal DVB pe acelasi transponder (TSID, ONID, spatiul de nume): tunerul se imparte, nimic de asteptat."""
	pa, pb = str(a or "").split(":"), str(b or "").split(":")
	if len(pa) < 7 or len(pb) < 7:
		return False
	try:
		return all(int(pa[i] or "0", 16) == int(pb[i] or "0", 16) for i in (4, 5, 6))
	except ValueError:
		return False


def _pornesteDirect(nav, playref):
	"""Dupa o pornire prin releu cazuta: canalul direct, fara extensii (playerul de baza)."""
	try:
		nav.pnav.playService(playref)
	except Exception as e:
		_jurnal("canalul nu a pornit: %s" % e)


def _numeCanal(ref):
	try:
		from ServiceReference import ServiceReference
		return ServiceReference(ref).getServiceName() or ""
	except Exception:
		return ""


# ------------------------------------------------------------------ paza buclei SoftCSA (SCB0112A)

def _numar(text):
	try:
		return float(text)
	except (TypeError, ValueError):
		return None


def citesteStatBucle(dosar=None):
	"""Buclele SoftCSA care ruleaza acum: fisierele <dosar>/hds-inregistrare-<fir>.stat (lib/base/filepush.cpp) cu
	target=dvr si running=1, ca dictionare cu valorile numerice. Fara ultima.stat (bucla oprita) si fara .tmp."""
	dosar = dosar or DOSAR_STAT
	rez = []
	try:
		nume = os.listdir(dosar)
	except OSError:
		return rez
	for n in nume:
		if not n.startswith("hds-inregistrare-") or not n.endswith(".stat") or n == "hds-inregistrare-ultima.stat":
			continue
		try:
			with open(os.path.join(dosar, n), "r") as f:
				text = f.read(4096)
		except (IOError, OSError, UnicodeDecodeError):
			continue
		d = {}
		for rand in text.split("\n"):
			if "=" in rand:
				c, v = rand.split("=", 1)
				d[c.strip()] = v.strip()
		if d.get("target") != "dvr" or d.get("running") != "1":
			continue
		s = {"fisier": n, "generic": d.get("path") == "generic"}
		for c in ("seconds", "reads", "writes", "loop_full", "bytes"):
			s[c] = _numar(d.get(c))
		rez.append(s)
	return rez


def progresBucla(stari, varsta_max_s):
	"""Bucla zap-ului de acum (cea mai noua, pornita de cel mult varsta_max_s): (citiri, scrieri luate de dvr, secunde
	intregi refuzate, varsta buclei in secunde) sau None. Pe drumul obisnuit writes sunt chiar scrierile luate; pe HiSilicon writes numara si
	incercarile refuzate (EAGAIN = loop_full), deci se scad."""
	alese = [s for s in stari if s.get("seconds") is not None and s["seconds"] <= varsta_max_s
		and s.get("reads") is not None and s.get("writes") is not None]
	if not alese:
		return None
	s = min(alese, key=lambda x: x["seconds"])
	refuzate = int(s.get("loop_full") or 0)
	scrieri = int(s["writes"]) if s["generic"] else max(0, int(s["writes"]) - refuzate)
	return int(s["reads"]), scrieri, refuzate, float(s["seconds"])


def hotarareBucla(progres, scurs_s, stiuta):
	"""Ce face paza la o citire: "flux" (canalul trece pe fluxul local), "merge" (dvr-ul ia), "gata" (nu e bucla sau a
	trecut timpul), "asteapta". `stiuta`: pe acest receptor bucla n-a scris nici data trecuta. Timpul hotararii e varsta
	buclei, nu timpul de la zap: bucla poate porni oricand in PAZA_MAX_S."""
	if progres is None:
		return "gata" if scurs_s >= PAZA_MAX_S else "asteapta"
	citiri, scrieri, refuzate, varsta = progres
	if scrieri > 0:
		return "merge"
	if citiri > 0 and ((stiuta and refuzate >= 1) or (varsta >= PAZA_REFUZ_S and refuzate >= PAZA_REFUZURI)):
		return "flux"
	return "gata" if scurs_s >= PAZA_MAX_S else "asteapta"


def referintaFluxLocal(ref, nume="", port=None):
	"""Referinta 4097 care reda canalul DVB `ref` din serverul de flux al imaginii (127.0.0.1:8001/<referinta>), in
	forma pusa de mana la AS345; None pentru ce nu e canal DVB."""
	text = ref if isinstance(ref, str) else ref.toString()
	p = text.split(":")
	if cheie(text) is None:
		return None
	baza = ":".join(p[:10]) + ":"
	url = "http%%3a//127.0.0.1%%3a%d/%s" % (port or FLUX_LOCAL_PORT, baza.replace(":", "%3a"))
	nume = (nume or "").replace(":", " ").replace("\n", " ").strip()
	return "4097:0:%s:%s:%s:%s:%s:0:0:0:%s:%s" % (p[2], p[3], p[4], p[5], p[6], url, nume)


def optiuneFluxLocal():
	"""config.misc.hds_softcsa_flux_local (Components/UsageConfig.py); Da cand setarea lipseste (fisierul copiat singur
	pe un receptor mai vechi)."""
	try:
		from Components.config import config
		return bool(config.misc.hds_softcsa_flux_local.value)
	except (ImportError, AttributeError, KeyError):
		return True


_BUCLA_NU_SCRIE = [False]           # pe acest receptor bucla n-a scris in decodor (pana la repornirea interfetei)


class PazaBuclei(object):
	"""Dupa zap, cel mult PAZA_MAX_S (la 1 s, apoi la 3 s): daca bucla SoftCSA a canalului nu scrie nimic in decodor, canalul trece pe fluxul
	local 8001. Un singur obiect pe proces (pazaBuclei()); ascultatorul sta in nav.event."""

	def __init__(self, monoton=None, dosar=None, reda=None):
		self._monoton = monoton or time.monotonic
		self._dosar = dosar
		self._redaFunc = reda           # probele dau o functie a lor
		self._nav = None
		self._ev = None
		self._ceas = None
		self._armat = None              # [nav, referinta, cheie, ora zap-ului, releu]
		self._dupaFlux = None           # cheia trecuta pe fluxul local (evStart-ul redarii ei nu se pazeste)

	def leaga(self, nav):
		ev = getattr(nav, "event", None)
		if not isinstance(ev, list):
			return False
		if self._ev is not None and self._ev is not ev:
			while self.laEveniment in self._ev:
				self._ev.remove(self.laEveniment)
		if self.laEveniment not in ev:
			ev.append(self.laEveniment)
		self._ev, self._nav = ev, nav
		return True

	def armeaza(self, nav, ref, releu_=None):
		"""Zap pe un canal DVB: paza incepe (acelasi canal deja pazit: ramane ora de la zap)."""
		self.leaga(nav)
		k = cheie(ref)
		if k is None or not optiuneFluxLocal():
			self._armat = None
			return False
		if k == self._dupaFlux:
			return False
		a = self._armat
		if a is not None and a[2] == k and 0 <= self._monoton() - a[3] < PAZA_PAS_RAR_DUPA_S:
			if releu_ is not None:
				a[4] = releu_
			return True
		self._dupaFlux = None
		self._armat = [nav, ref, k, self._monoton(), releu_]
		self._pornesteCeas(PAZA_PAS_MS)
		return True

	def laEveniment(self, ev):
		try:
			from enigma import iPlayableService as P
		except ImportError:
			return
		if ev != getattr(P, "evStart", None):
			return
		nav = self._nav
		try:
			ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
		except Exception:
			ref = None
		k = cheie(ref) if ref is not None else None
		if k is None:
			self._armat = None
			return
		if k == self._dupaFlux:
			return                      # pornirea fluxului local pentru acelasi canal
		self.armeaza(nav, ref)

	def _pornesteCeas(self, ms):
		if self._ceas is None:
			from enigma import eTimer
			self._ceas = eTimer()
			self._ceas.callback.append(self.pas)
		self._ceas.start(ms, True)

	def pas(self):
		a = self._armat
		if a is None:
			return
		nav, ref, k, ora, releu_ = a
		try:
			acum = nav.getCurrentlyPlayingServiceReference()
		except Exception:
			acum = None
		if acum is None or cheie(acum) != k or _timeshiftActiv(nav):
			self._armat = None
			return
		scurs = self._monoton() - ora
		progres = progresBucla(citesteStatBucle(self._dosar), scurs + 2.0)
		h = hotarareBucla(progres, scurs, _BUCLA_NU_SCRIE[0])
		if h == "asteapta":
			self._pornesteCeas(PAZA_PAS_MS if scurs < PAZA_PAS_RAR_DUPA_S else PAZA_PAS_RAR_MS)
			return
		self._armat = None
		if h == "merge":
			if _BUCLA_NU_SCRIE[0]:
				_BUCLA_NU_SCRIE[0] = False
				_jurnal("SoftCSA: bucla scrie iar in decodor pe %s" % (cheieScurta(k) or k))
			return
		if h != "flux" or not optiuneFluxLocal():
			return
		citiri, _scrieri, refuzate, _varsta = progres
		text = referintaFluxLocal(acum, _numeCanal(acum))
		if text is None:
			return
		_jurnal("SoftCSA: bucla nu scrie in decodor pe %s dupa %.1f s (citiri %d, scrieri 0, secunde refuzate %d): "
			"canalul trece pe fluxul local %d" % (cheieScurta(k) or k, scurs, citiri, refuzate, FLUX_LOCAL_PORT))
		_BUCLA_NU_SCRIE[0] = True
		self._dupaFlux = k
		if not self._reda(nav, text):
			self._dupaFlux = None
			_jurnal("SoftCSA: fluxul local nu porneste, canalul ramane direct")
			return
		if releu_ is not None:
			releu_._prinReleu, releu_._refReleu = True, k   # la zap-ul urmator _direct elibereaza sesiunea 8001

	def _reda(self, nav, text):
		if self._redaFunc is not None:
			return self._redaFunc(nav, text)
		try:
			from enigma import eServiceReference
			pnav = getattr(nav, "pnav", None)
			if pnav is None:
				return False
			return not pnav.playService(eServiceReference(text))
		except Exception as e:
			_jurnal("fluxul local: %r" % (e,))
			return False


_PAZA = []


def pazaBuclei():
	if not _PAZA:
		_PAZA.append(PazaBuclei())
	return _PAZA[0]


_RELEU = []


def releu():
	"""Obiectul unic al listei (facut la prima cerere)."""
	if not _RELEU:
		_RELEU.append(Releu())
	return _RELEU[0]


def laZap(nav, playref, event, infobar):
	"""Navigation.playServiceExtensions: pusa numai cat lista are canale sau trecerea singura e pornita."""
	return releu()._peZap(nav, playref)


def laGrup(nav, grup, liber, inregistrare=False, *rest):
	"""Navigation.grupFaraTuner: pusa si scoasa odata cu laZap (Releu._peGrup). Nicio eroare nu opreste zap-ul."""
	try:
		releu()._peGrup(nav, grup, inregistrare)
	except Exception as e:
		_jurnal("grupul de alternative: %r" % (e,))


def porneste():
	"""Din mytest.py, numai cand fisierul listei exista sau trecerea singura e pornita: legatura la zap, si paza buclei
	SoftCSA (ascultatorul ei pe nav.event, pentru zap-urile de oriunde)."""
	releu().actualizeazaLegatura()
	pornestePaza()


def legaZap():
	"""NVC0812A, din mytest.py cand binarul stie SoftCSA, fara lista si cu setarea oprita: numai legatura la zap (pentru
	trecerea fara SoftCSA, Releu._faraSoftCsa), fara paza buclei (care ramane cum o hotaraste mytest.py). Nicio eroare
	nu opreste pornirea."""
	try:
		releu().actualizeazaLegatura()
	except Exception as e:
		_jurnal("legatura la zap: %r" % (e,))


def pornestePaza(nav=None):
	"""Paza buclei SoftCSA singura (mytest.py, pe receptoarele fara HiSilicon cand releul nu e pornit), sau dupa porneste().
	Nicio eroare nu opreste pornirea."""
	try:
		if nav is None:
			import NavigationInstance
			nav = NavigationInstance.instance
		if nav is not None:
			pazaBuclei().leaga(nav)
	except Exception as e:
		_jurnal("paza buclei SoftCSA: %r" % (e,))


def setareSchimbata(_el=None):
	"""Notificatorul setarii trecerii singure (Components/UsageConfig.py): legatura la zap si ascultatorul se pun sau se
	scot pe loc; starea din ecranul setarilor se reface."""
	try:
		_STARE_RECENTA[0] = None
		releu().actualizeazaLegatura()
	except Exception as e:
		_jurnal("setarea trecerii singure: %r" % (e,))


def potrivit(ref):
	"""True daca `ref` e un canal care poate intra in Stream Relay (meniul listei, web)."""
	return cheie(ref) is not None
