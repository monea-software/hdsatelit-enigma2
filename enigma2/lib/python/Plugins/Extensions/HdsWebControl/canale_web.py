# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# canale_web.py: lista de canale in interfata web (HdsWebControl): alegerea si pornirea canalului pe televizor.
#
# Aceeasi pagina pe telefon, tableta si calculator: asezarea se schimba numai dupa latimea ecranului.
#
# Ce arata si de unde:
# - filele TV / Radio si lista aleasa: buchetele utilizatorului, cu aceleasi radacini ca lista de pe televizor
#   (Screens/ChannelSelection.py, recallBouquetMode: bouquets.tv|radio cand „mai multe buchete” e pornit, altfel numai
#   userbouquet.favourites), si „Toate canalele” (indexul cautarii de pe televizor, Screens/HdsCautareCanale.py);
# - continutul unui buchet: exact lista de pe televizor (eServiceCenter.list(buchet).getContent("SN", False), ordinea
#   din fisier), cu marcajele ca titluri de sectiune;
# - numarul canalului: cel la care duc cifrele telecomenzii (InfoBarGenerics.zapToNumber: se numara numai canalele,
#   fara marcaje si dosare, buchet dupa buchet; semnele numerotate de la Fast Scan nu se arata, dar se numara, ca pe
#   televizor); in „Toate canalele” nu exista numar;
# - emisiunea de acum (cu progresul) si cea urmatoare: eEPGCache.lookupEvent, cel mult MAX_EPG canale pe cerere; cu
#   „Tradu EPG” titlul vine tradus NUMAI daca traducerea e deja in memorie (Components/HdsTraducereEpg.dinMemorie):
#   lista de canale (pana la 100 de titluri pe cerere) nu porneste traduceri noi, ca sa nu consume cota;
# - sigla: numai daca fisierul exista in caile lui Tools/PiconResolver.py, cu acelasi nume;
# - cautarea dupa nume si filtrele: aceleasi grupe si aceleasi reguli ca pe televizor (Components/HdsIndexCanale.py:
#   SAU in grup, SI intre grupe), aplicate listei alese; numerele de langa optiuni se numara pe lista aleasa.
#
# Pornirea unui canal merge pe drumul listei de pe televizor, ca istoricul, „ultimul canal” si locul din lista sa fie
# aceleasi ca dupa OK in lista: dintr-un buchet ca zapToNumber (clearPath, enterPath, setCurrentSelection, zap), din
# „Toate canalele” ca rezultatul cautarii de pe televizor (hdsPunePeLista, zap). Selectia se verifica inainte de zap():
# setCurrent pe un canal care lipseste din lista muta cursorul la capatul ei. Radio cu „mod radio separat” oprit: lista
# TV porneste postul numai cu playService (ChannelSelection.hdsLaCanal); daca lista radio e deschisa pe televizor,
# postul se pune in ea ca la OK acolo.
#
# Rute (poarta comuna a HdsJsonResource: reteaua locala, apoi ?token= sau cookie-ul browserului asociat; pornirea cere,
# cu cookie, POST, aceeasi origine si antetul CSRF al panoului):
#   GET  /api/channels-bouquets?fila=tv|radio         listele de ales si lista pe care sta televizorul
#   GET  /api/channels-list?fila=&buchet=&text=&<grup>=v1,v2&de_la=&cate=  randurile (pe pagini), grupele de filtre
#        (numerele lor: cate canale ar ramane cu optiunea bifata, gen_fatete)
#   GET  /api/channels-list?fila=&buchet=toate&grupe=1      „Toate canalele” pe grupe: antetele (locul, numele, numarul)
#        si grupa canalului de pe televizor (numai fara text si fara filtre)
#   GET  /api/channels-list?fila=&buchet=toate&grupa=<cheie>&de_la=&cate=  randurile unei grupe (pagini pana la
#        MAX_PAGINA_GRUPA)
#   GET  /api/channels-list|canale-buchete?...&progres=1  202 cat se pregateste raspunsul, apoi raspunsul complet;
#        browserul intreaba din nou dupa dupa_ms, fara sa reporneasca lucrul sau sa tina o conexiune lunga
#   GET  /api/channels-epg?refs=r1,r2,...             emisiunea de acum si urmatoarea, cel mult MAX_EPG canale
#   GET  /api/channels-now                           canalul de pe televizor
#   GET  /api/channels-history                        canalele vazute de curand (Components/HdsIstoricCanale.py), ca pe televizor
#   POST /api/channels-history-start?cheie=        porneste un canal din istoric, ca OK in fereastra Canale recente
#   POST /api/channels-export?fila=&buchet=&text=&<grup>=v1,v2  playlistul intregii selectii, pregatit pe felii si fir
#   POST /api/channels-start?fila=&buchet=&ref=[&varianta=1]  porneste canalul pe televizor (varianta=1: aleasa la
#        "Alte variante", ramane cea aratata)
#   POST /api/channels-favourite?fila=&buchet=&ref=&vrea=1|0  canalul in Favorite (1) sau scos (0): steluta randului
#   POST /api/channels-startup?fila=&buchet=&ref=&vrea=1|0  receptorul porneste pe acest canal (1) sau pe ultimul canal
#                                                   urmarit (0): butonul Pornire al randului, ca MENU > Pornește pe acest
#                                                   canal pe televizor (0.7.5, LCS; Components/HdsListaSetari.py)
#   POST /api/channels-rename-bouquet?fila=&buchet=<fisier>&nume=  numele nou al buchetului ales (butonul
#        "Redenumește buchetul" de sus, ca MENU > Redenumește buchetul in lista buchetelor; 0.7.6, RBC); salvarea merge pe
#        un fir: 202, apoi POST ?stare=1 pana la "gata" sau "eroare" (GET numai cu ?token=, ca celelalte)
#   POST /api/channels-stream-relay?fila=&buchet=&ref=&vrea=1|0  canalul trece prin Stream Relay (1) sau nu (0): butonul SR
#        al randului (0.7.0, Components/HdsStreamRelay.py; aceeasi lista ca meniul listei de pe televizor)
#   GET  /api/channels-window-iptv                 fereastra pasilor la canalele IPTV (fi=1|0), config.usage.hds_iptv_fereastra
#   GET  /api/channels-satellite-direct            alegerea intrarii directe in satelit
#   GET  /api/channels-network-lists                listele retelelor, inclusiv cele ascunse
#   POST /api/channels-network-lists-change?cheie=&vrea=1|0  Ascunde lista (1) / Arata lista (0), ca in meniu
#   POST /api/channels-satellite-direct-change?vrea=1|0  aceeasi alegere ca in meniul listei
#   POST /api/channels-window-iptv-change?vrea=1|0  fereastra pornita (1) sau oprita (0), casuta de sus a paginii; aceeasi
#        setare ca pe televizor (Functiile televiziunii prin internet); numai fereastra, playerul ramane neschimbat
#   GET  /api/channels-logo?p=<nume>                 sigla (PNG), numai un nume gasit pe disc
#   GET  /channels                                    pagina
#
# VEZI LIVE SI PLAYLISTURI: fiecare canal are, langa stea si "Ghid", butonul "Vezi live": un dialog in
# pagina (nu o fereastra noua) cu playerul comun /tv/player.js (imaginea, stratul receptorului peste ea, butoanele sub
# ea, ecran intreg, inchidere si cu Esc). Fereastra, butonul si descarcarea playlistului sunt codul comun cu pagina
# /search (vezi_live_web.py, pus in pagina de vezi_live_web.inPagina); aici raman numai mutaTv (televizorul trece pe
# canal prin /api/channels-start) si strangerea listei. Playerul verifica intai canalul (/api/tv-check) si, daca nu
# se poate reda acum in browser, arata motivul fara sa porneasca nimic; "Descarca playlist (M3U)" ramane (VLC reda si
# MPEG-2). "Exporta playlist (M3U)" trimite selectia la POST /api/channels-export; receptorul parcurge intreaga lista
# pe felii si formateaza fisierul pe un fir: adresele au cheia playlistului, nu jetonul API. Pagina are
# politica continutului paginii /tv (tv_web.CSP_TV): scripturile de pe receptor si redarea prin MediaSource (blob:).
# "Adresa fixa pentru un aparat" (aparate_web.py): lista si filtrele de acum devin sursa unui aparat din casa (cheie
# fara termen, playlist citit din nou la fiecare cerere, ghid XMLTV); fereastra, stilul, scriptul comun (si deschiderea
# ferestrei, aparatDeschide, comuna cu /search) si textele traduse vin din aparate_web.inPagina. Siglele aparatelor se
# citesc prin cere_sigla, ca /api/channels-logo.
# RANDURILE CARE ARATA LA FEL (acelasi nume si aceleasi semne, de pilda acelasi canal pe trei SID-uri ale aceluiasi
# transponder): langa semne vine ce le deosebeste ("d" in rand: pozitia, frecventa si polarizarea, furnizorul sau
# SID-ul; HdsIndexCanale.deosebiri_treptat), socotit pe toate randurile gasite, nu numai pe pagina ceruta.
# Fila se trimite ca „fila”, nu ca „tip”: „tip” e numele unei grupe de filtre (TV, Radio, DAB+, T2, Internet).
# VARIANTELE ACELUIASI CANAL PE ACELASI SATELIT (Components/HdsVarianteCanal.py, ca lista de pe televizor): in "Toate
# canalele" fara text si fara filtre (lista pe grupe, ca "Sateliți" pe televizor) se arata o singura varianta, cu
# butonul "Alte variante (N)" ("v" in rand: referinta si textul fiecareia); alegerea porneste pe televizor
# (/api/channels-start cu varianta=1) si ramane cea aratata, ca la MENU pe televizor. Cautarea si filtrele arata toate
# variantele (ca ecranul de cautare de pe televizor); buchetele raman cum le-a facut omul.
#
# FAVORITE: fiecare rand are steluta lui („f”: 1 cand canalul e in Favorite-le filei,
# userbouquet.favourites.tv|radio). Steluta trimite starea ceruta (vrea=1|0), nu „schimba”: o stare deja buna (de
# pilda schimbata intre timp de pe televizor) nu se intoarce. Pune si scoate aceeasi functie ca tasta FAV de pe
# televizor (Components/HdsFavorite.py), pe referinta DIN LISTA aleasa, ca pornirea. Dupa schimbare listele din memorie
# se uita pe loc (semnatura fisierelor poate prinde o schimbare in aceeasi clipa abia la cererea urmatoare), iar lista
# de pe televizor se citeste din nou daca sta pe Favorite (ascultatorul din ChannelSelection).
#
# FIRUL: construirea listelor si numararea filtrelor ruleaza pe firul enigma2 in felii de cel mult BUGET_S (generatoare
# care cedeaza dupa cel mult UNITATE intrari), iar raspunsul pleaca la sfarsit (NOT_DONE_YET). Toate lucrarile au UN
# singur planificator cu UN singur eTimer: o bataie ruleaza o singura felie, apoi ceasul se pune din nou la cel putin
# PAUZA_MS. Motivul: lib/base/ebase.cpp (processOneEvent) ruleaza intr-un while toate ceasurile scadente inainte de
# poll(), iar un eTimer pornit cu 0 ms e scadent pe loc; felii legate prin ceasuri de 0 ms (sau ceasuri separate pentru
# doua lucrari) ar tine firul fara ca tastele si soclurile sa fie citite. Cu un singur ceas pus la 1 ms dupa felie,
# poll() ruleaza intre oricare doua felii, oricate lucrari ar fi. Bariere: cel mult o constructie in curs pe fel (a doua
# cerere asteapta rezultatul primei); termen TERMEN_S (504), cel mult MAX_LUCRARI in lucru (503).
# Browserul foloseste progres=1: cel mult MAX_PREGATIRI lucrari continua intre cereri scurte (202), cu termenul
# TERMEN_PREGATIRE_S. O cautare inlocuita nu mai intreaba dupa raspuns si cedeaza locul sub presiune; 503 se reincearca
# numai cat cititorul mai este activ. Raspunsul terminat se consuma o data, iar listele si cautarile raman in memorie.
# Cautarea siglelor pe disc si citirea lor ruleaza pe doua fire separate, cu termen pe fiecare lucrare, iar rezultatul
# se preda firului enigma2 printr-un eTimer (reactor.callLater nu trezeste bucla enigma2).
# Indexul cautarii (memoria comuna a modulului HdsIndexCanale, pe care o schimba si ecranul de cautare) se ia ca la
# ecranul de cautare, fara sa tina firul enigma2 (gen_index): cel din memorie, facut din fisierele de acum; cand nu e
# la zi, pregatirea unuia nou porneste in fundal (fisierele pe un fir, masuratorile si pistele in felii scurte), iar
# cand nu exista niciunul pentru fisierele de acum, cererea il asteapta cu pauze. Inainte se incarca dintr-o bucata
# (index_cu_piste), iar prima cerere dupa o schimbare a pistelor sau a masuratorilor tinea firul secunde intregi.
# Fisierul nu importa nimic din enigma2 la incarcare: probele de pe PC dau un furnizor fals (M).

import os
import re
import time
import hashlib
import hmac

TOATE = "toate"
TIPURI = ("tv", "radio")
MAX_EPG = 50
MAX_PAGINA = 200
MAX_PAGINA_GRUPA = 500    # limita API pentru grupa=; browserul cere numai 100 de randuri o data
IMPLICIT_PAGINA = 100
MAX_TEXT = 40
MAX_NUME = 128
MAX_TITLU = 256
MAX_REF = 600
MAX_SIGLA = 256 * 1024
BUGET_S = 0.008
ASTEAPTA_INDEX_MS = 100   # pauza intre doua priviri dupa indexul pregatit in fundal
JURNAL_FELIE_S = 0.050
PAUZA_MS = 1              # intre doua felii (vezi FIRUL: un ceas de 0 ms nu lasa poll() sa ruleze)
UNITATE = 50              # intrari (randuri, canale) pe un pas de generator
TERMEN_S = 10             # o cerere pe felii care nu termina in atat primeste 504
TERMEN_PREGATIRE_S = 120  # pregatire ceruta cu progres=1; fiecare raspuns HTTP ramane scurt
MAX_PREGATIRI = 4         # lucrari independente de conexiunea HTTP; polling-ul nu ocupa un loc
MAX_LUCRARI = 8           # cereri pe felii in lucru deodata; peste: 503
ASTEAPTA_BARIERA_MS = 10  # cat doarme o cerere care asteapta constructia aceleiasi liste
VIATA_LISTA_S = 60
VIATA_EPG_S = 30
VIATA_SIGLE_S = 600
ASTEAPTA_SIGLE_S = 3
TERMEN_CITIRE_S = 5       # citirea unei sigle pe fir
TERMEN_CAUTARE_S = 60     # cautarea siglelor pe disc (un disc USB adormit se trezeste in cateva secunde)
MAX_LISTE = 8
MAX_SIGLE_MEMORIE = 200

MARCAJ = 64          # eServiceReference.isMarker
DOSAR = 1            # eServiceReference.isDirectory
SEMN_NUMEROTAT = 256 # eServiceReference.isNumberedMarker: randul „-” pus de Fast Scan in locul unui numar nefolosit

_REF = re.compile(r"^\d{1,4}:\d{1,5}(:[0-9A-Fa-f]{1,8}){8}:")
_NUME_SIGLA = re.compile(r"(?:[0-9A-Fa-f]{1,8}(?:_[0-9A-Fa-f]{1,8}){9}|[a-z0-9]+)\Z")
_FISIER_BUCHET = re.compile(r'FROM BOUQUET "([^"]{1,250})"')
# 0.7.7 (UTF): id-ul unui buchet in pagina e numele fisierului lui, judecat dupa ce nu are voie sa aiba, ca in editorul
# de canale (Components/HdsEditorCanaleDate._NUME_FISIER; scrisa si aici: fisierul nu importa alte module la incarcare):
# / si \ (cai), ghilimelele, : si %, caracterele de control (si C1), LS si PS, octetii care nu sunt UTF-8, punctul la
# inceput (., ..); cel mult 250 de octeti UTF-8. Tiparul vechi, numai ASCII, dadea buchetelor cu diacritice, spatiu
# sau & in nume (Türksat 42E) un id b<loc>, fara redenumire si fara locul lor in alegerea buchetului.
MAX_OCTETI_BUCHET = 250
_TIPAR_ID_BUCHET = re.compile('^[^.\\x00-\\x1f\\x7f-\\x9f/\\\\":%\\u2028\\u2029\\ud800-\\udfff]'
	'[^\\x00-\\x1f\\x7f-\\x9f/\\\\":%\\u2028\\u2029\\ud800-\\udfff]*\\Z')


class _IdBuchet(object):
	"""_ID_BUCHET: match(id) ca la un tipar re (None sau potrivirea), cu lungimea numarata in octeti UTF-8."""

	def match(self, id_):
		if not isinstance(id_, str):
			return None
		m = _TIPAR_ID_BUCHET.match(id_)
		if m is None or len(id_.encode("utf-8")) > MAX_OCTETI_BUCHET:
			return None
		return m


_ID_BUCHET = _IdBuchet()
_ADRESA_IN_TEXT = re.compile(r"(?i)[a-z][a-z0-9+.-]*(?::|%3a)//")
_CONTROL = re.compile(u"[\u0000-\u001f\u007f-\u009f\ud800-\udfff]")
_SECRET_REF = os.urandom(32)
_REF_PUBLIC = re.compile(r"^canal-[0-9a-f]{32}$")


def ref_publica(ref, c=False):
	"""Referintele cu o cale raman numai pe receptor; identificatorul nu permite recuperarea adresei.
	Se calculeaza din flux fara numele de la coada si cu campurile scrise la fel (hex mic), ca acelasi canal din buchet si
	de pe televizor (care il poate scrie cu alt nume) sa aiba acelasi identificator, deci sa fie marcat in lista.
	`c`: campurile deja citite cu _campuri(ref) (Rand le citeste o singura data pentru toate trei)."""
	if c is False:
		c = _campuri(ref)
	if c is not None and c[1]:
		flux = "%d:%d:%x:%x:%x:%x:%x:%x:%x:%x:%s" % (tuple(c[0]) + (c[1],))
		return "canal-" + hmac.new(_SECRET_REF, flux.encode("utf-8"), hashlib.sha256).hexdigest()[:32]
	return ref


def cheie_publica(ref, cheie):
	p = ref_publica(ref)
	return p if p != ref else cheie


def _t(text):
	"""Traducerea enigma2 (functia _ din builtins), sau textul insusi daca nu exista (pe PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def ngettext(unu, multe, n, X):
	"""Pluralul tradus prin HdsIndexCanale.ngettext (formele din Plural-Forms ale limbii; netradus, regula romaneasca:
	msgid-urile sunt in romana). Chemat cu numele simplu, ca xgettext sa vada textul (ngettext e cuvant-cheie implicit)."""
	return X.ngettext(unu, multe, n)


def _jurnal(text):
	print("[HdsWebControl] canale: %s" % _CONTROL.sub("?", str(text)))


def curat(text, maxim=MAX_NUME):
	"""Text venit din satelit (nume, titluri EPG): fara caractere de control si surogate, taiat la `maxim`."""
	if text is None:
		return ""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	text = _CONTROL.sub("", str(text)).strip()
	# o adresa are mereu „//”; fara el cautarea nu mai ruleaza (pe receptorul de probe era o treime din curatarea a 36 846 de nume)
	if "//" in text and _ADRESA_IN_TEXT.search(text):
		return "?"
	return text[:maxim]


# ---------------------------------------------------------------- referintele

def ref_buna(text):
	"""O referinta de serviciu cu forma enigma2 (tip:steaguri:8 campuri hex:...), fara caractere de control."""
	return bool(text) and (bool(_REF_PUBLIC.fullmatch(text)) or
		(len(text) <= MAX_REF and _REF.match(text) is not None and _CONTROL.search(text) is None))


def _campuri(ref):
	parti = (ref or "").split(":")
	if len(parti) < 11:
		return None
	try:
		return [int(parti[0]), int(parti[1])] + [int(p or "0", 16) for p in parti[2:10]], parti[10]
	except ValueError:
		return None


def steaguri(ref):
	c = _campuri(ref)
	return c[0][1] if c else 0


# Canalele de internet (Components/HdsIptvSurse.refCanal): 4097 cu calea releului local; ghidul lor sta in acelasi cache, sub SID/TSID/ONID
_CALE_IPTV = "http%3a//127.0.0.1%3a8897/tv/"


def _eIptv(campuri, cale):
	return campuri[0] == 4097 and (not cale or cale.lower().startswith(_CALE_IPTV))


def ref_epg(ref, c=False):
	"""Referinta DVB fara nume si fara cale, cu hex mare (cum o scrie toString), pentru EPG; la un canal de internet, 4097 fara
	cale (ghidul lui adus de Components/HdsIptvEpg); None la celelalte fluxuri."""
	if c is False:
		c = _campuri(ref)
	if c is None:
		return None
	campuri, cale = c
	if campuri[1] & (MARCAJ | DOSAR):
		return None
	if campuri[0] == 1 and not cale:
		return "1:0:" + ":".join("%X" % v for v in campuri[2:10]) + ":"
	if _eIptv(campuri, cale):
		return "4097:0:" + ":".join("%X" % v for v in campuri[2:10]) + ":"
	return None


def cheie_epg(c):
	"""Aceeasi conditie ca ref_epg, dar ca un singur numar intreg (cele 8 campuri hex, fiecare sub 2**32 dupa _REF, puse
	unul dupa altul; exact, fara formatarea textului si cat un text in memorie): ce tine lista minte pentru
	/api/channels-epg (_refCunoscut). `c` = _campuri(ref)."""
	if c is None:
		return None
	campuri, cale = c
	if campuri[1] & (MARCAJ | DOSAR):
		return None
	iptv = _eIptv(campuri, cale)
	if not iptv and (campuri[0] != 1 or cale):
		return None
	v = 1 if iptv else 0   # canalele de internet au cheia lor, chiar daca numerele ar semana cu ale unui canal DVB
	for x in campuri[2:10]:
		v = (v << 32) | (x & 0xFFFFFFFF)
	return v


def sigle_pornite():
	"""Setarea "Siglele canalelor (piconuri)" (config.usage.hds_piconuri); fara ea (probele de pe PC) sau la orice
	eroare: da."""
	try:
		import sys
		return bool(sys.modules["Components.config"].config.usage.hds_piconuri.value)
	except Exception:
		return True


def sursa_pornita():
	"""Setarea "Semnele din lista de canale" (config.usage.hds_semne_lista) cere sursa canalului (ambele, sursa); fara
	ea (probele de pe PC) sau la orice eroare: da, ca implicitul."""
	try:
		import sys
		return sys.modules["Components.config"].config.usage.hds_semne_lista.value in ("ambele", "sursa")
	except Exception:
		return True


# sursa canalului, ca pe televizor (Components/ServiceList.py, hdsSemne): pozitia din index -> textul
SURSE = {"cablu": "Cablu", "terestru": "Terestru"}


def _modSursaPictograme():
	# Setarea este deja creata de componenta comuna la pornire; randul nu incarca module.
	try:
		import sys
		return bool(sys.modules["Components.config"].config.usage.hds_lista_sursa_pictograme.value)
	except (KeyError, AttributeError):
		return False


def _sursaPictograma(c):
	"""Transportul din baza nativa in memorie, fara ghicire dupa namespace sau nume."""
	if c is None or getattr(c, "tip", None) not in ("tv", "radio"):
		return ""
	fields = _campuri(getattr(c, "ref", ""))
	if fields is None:
		return ""
	date, cale = fields
	if date[0] != 1 or date[1] & (MARCAJ | DOSAR | 128) or not 0 < date[3] <= 0xFFFF or cale:
		return ""
	try:
		from enigma import eListboxServiceContent, eServiceReference
		ref = eServiceReference(c.ref)
		return {1: "satelit", 2: "cablu", 3: "terestru"}.get(eListboxServiceContent.serviceSource(ref), "")
	except (ImportError, AttributeError, TypeError, ValueError):
		return ""


def _sursa(c):
	"""Satelit, Cablu sau Terestru pentru un canal DVB (pozitia lui din index), Online pentru un post al unui loc adaugat de o extensie,
	"" pentru celelalte fluxuri si fara pozitie."""
	poz = getattr(c, "poz", None)
	if getattr(c, "tip", None) == "online":
		return _eticheta_loc(c)
	if getattr(c, "tip", None) not in ("tv", "radio") or poz is None or poz == "":
		return ""
	return _t(SURSE.get(poz, "Satelit")) if isinstance(poz, str) else _t("Satelit")


def nume_sigla(ref, c=False):
	"""Numele local ca in Tools/PiconResolver.py, pentru DVB si referinte radio audio HTTP(S)."""
	if c is False:
		c = _campuri(ref)
	if c is None:
		return None
	campuri, cale = c
	if campuri[1] & (MARCAJ | DOSAR):
		return None
	if cale or campuri[0] != 1:
		if (campuri[0] not in (1, 4097, 5001, 5002, 5003, 8193, 8739) or campuri[1] != 0
				or campuri[2] not in (2, 10) or not ref_buna(ref)):
			return None
		from urllib.parse import unquote, urlsplit
		adresa = unquote(cale)
		if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in adresa) or "\\" in adresa:
			return None
		try:
			u = urlsplit(adresa)
			if u.scheme.lower() not in ("http", "https") or not u.hostname or u.username is not None or u.password is not None:
				return None
			if u.port is not None and not 0 < u.port < 65536:
				return None
		except ValueError:
			return None
	nume = "%d_%d_" % (campuri[0], campuri[1]) + "_".join("%X" % v for v in campuri[2:10])
	return nume if _NUME_SIGLA.match(nume) else None


def fisier_buchet(ref):
	m = _FISIER_BUCHET.search(ref or "")
	return m.group(1) if m and _ID_BUCHET.match(m.group(1)) else None


def fara_mod(nume):
	"""Numele buchetului fara „ (TV)” / „ (Radio)” (ChannelSelection.removeModeStr)."""
	for coada in (" (TV)", " (Radio)"):
		if nume.endswith(coada):
			return nume[:-len(coada)]
	return nume


# ---------------------------------------------------------------- furnizorul adevarat (numai pe receptor)

def _legaCeas(ceas, functie):
	try:
		ceas.callback.append(functie)
		return None
	except AttributeError:
		return ceas.timeout.connect(functie)


class FirAgatat(Exception):
	"""Firul sta de prea mult timp la o lucrare (de exemplu o montare moarta sub /media): nu se mai pune nimic in coada."""


class TermenDepasit(Exception):
	"""Lucrarea de pe fir nu a terminat la termen; rezultatul ei intarziat se arunca."""


class _Fir(object):
	"""Un fir pentru fisiere, cu o coada. Rezultatele se predau pe firul enigma2 de un eTimer care bate numai cat asteapta
	cineva un rezultat. Fiecare lucrare are un termen: la depasire se preda TermenDepasit, iar rezultatul intarziat se
	arunca. Cat timp firul sta la o lucrare mai mult decat termenul lucrarii noi, aceasta primeste FirAgatat la prima
	bataie, fara sa intre in coada (un fir nu se poate opri din afara)."""

	def __init__(self, nume):
		import collections
		import queue
		self.nume = nume
		self.coada = queue.Queue()
		self.gata = collections.deque()
		self.fir = None
		self.asteapta = {}
		self.numar = 0
		self.curent = None
		self.ceas = None
		self.legatura = None

	def trimite(self, functie, dupa, termen_s):
		import threading
		self.numar += 1
		nr = self.numar
		acum = time.monotonic()
		self.asteapta[nr] = (dupa, acum + termen_s)
		curent = self.curent
		if curent is not None and acum - curent > termen_s:
			self.gata.append((nr, None, FirAgatat(self.nume)))
		else:
			self.coada.put((nr, functie))
			if self.fir is None or not self.fir.is_alive():
				self.fir = threading.Thread(target=self._lucreaza, name="HdsWebCanale-" + self.nume, daemon=True)
				self.fir.start()
		if self.ceas is None:
			from enigma import eTimer
			self.ceas = eTimer()
			self.legatura = _legaCeas(self.ceas, self._verifica)
		if not self.ceas.isActive():
			self.ceas.start(40, False)

	def _lucreaza(self):
		while True:
			nr, functie = self.coada.get()
			self.curent = time.monotonic()
			try:
				rezultat, eroare = functie(), None
			except Exception as e:
				rezultat, eroare = None, e
			self.curent = None
			self.gata.append((nr, rezultat, eroare))

	def _preda(self, dupa, rezultat, eroare):
		try:
			dupa(rezultat, eroare)
		except Exception as e:
			_jurnal("predarea unei lucrari: %s" % type(e).__name__)

	def _verifica(self):
		while self.gata:
			nr, rezultat, eroare = self.gata.popleft()
			x = self.asteapta.pop(nr, None)
			if x is not None:
				self._preda(x[0], rezultat, eroare)
		acum = time.monotonic()
		for nr in [n for n, (_d, termen) in self.asteapta.items() if termen <= acum]:
			dupa, _termen = self.asteapta.pop(nr)
			_jurnal("firul %s: o lucrare a depasit termenul" % self.nume)
			self._preda(dupa, None, TermenDepasit(self.nume))
		if not self.asteapta:
			self.ceas.stop()


class _Ceasuri(object):
	"""eTimer-e de o bataie; fara referinta pastrata, un eTimer e cules de GC si nu mai bate."""

	def __init__(self):
		self.vii = []

	def mai_tarziu(self, functie, ms=0):
		from enigma import eTimer
		ceas = eTimer()
		intrare = [ceas, None]

		def _bate():
			try:
				self.vii.remove(intrare)
			except ValueError:
				pass
			functie()

		intrare[1] = _legaCeas(ceas, _bate)
		self.vii.append(intrare)
		ceas.start(int(ms), True)


class _Furnizor(object):
	"""Modulele imaginii, importate abia la prima cerere."""

	def __init__(self):
		self._fire = {}
		self._ceasuri = _Ceasuri()
		self.planificator_felii = None

	@property
	def X(self):
		from Components import HdsIndexCanale
		return HdsIndexCanale

	def index(self):
		from Screens import HdsCautareCanale
		return HdsCautareCanale.index_cu_piste()

	def index_gata(self):
		"""Indexul de folosit acum, fara lucru pe firul enigma2: cel la zi; altfel porneste pregatirea in fundal (una
		singura odata, ca la ecranul de cautare) si da indexul din memorie daca e facut din fisierele de acum (lamedb,
		buchetele: canalele sunt aceleasi, numai masuratorile sau pistele sunt mai vechi). None cat nu exista niciunul."""
		from Screens import HdsCautareCanale as H
		if not getattr(H, "IN_FUNDAL", False):
			return H.index_cu_piste()
		index = H.index_la_zi()
		if index is not None:
			return index
		H.porneste_pregatirea()
		X = self.X
		return X.din_memorie(X.semnatura(X.DIRECTOR, H._pozitii_feed()))

	def multibuchet(self):
		from Components.config import config
		return bool(config.usage.multibouquet.value)

	def numere_locale(self):
		from Components.config import config
		return bool(config.usage.alternative_number_mode.value)

	def dosare_in_buchete(self):
		"""0.7.7 (OBU): "Afișează IPTV și alte liste în Buchete" (Components/HdsListaSetari.py); Da daca lipseste."""
		from Components.config import config
		setare = getattr(config.usage, "hds_lista_dosare_buchete", None)
		return setare is None or bool(setare.value)

	def radio_separat(self):
		from Components.config import config
		return bool(config.usage.e1like_radio_mode.value)

	def tipuri_servicii(self, tip):
		from Screens.ChannelSelection import service_types_tv, service_types_radio
		return service_types_radio if tip == "radio" else service_types_tv

	def continut(self, ref):
		from enigma import eServiceCenter, eServiceReference
		lista = eServiceCenter.getInstance().list(eServiceReference(ref))
		if lista is None:
			return []
		randuri = lista.getContent("SN", False) or []
		# serviciile fara nume din lamedb (nucleul le numeste „(...)”) nu se arata, ca in lista Sateliti de pe televizor
		if "FROM BOUQUET" not in ref:
			randuri = [r for r in randuri if r[1] != "(...)"]
		return randuri

	def nume(self, ref):
		from enigma import eServiceCenter, eServiceReference
		r = eServiceReference(ref)
		info = eServiceCenter.getInstance().info(r)
		return info.getName(r) if info else ""

	def director(self):
		return self.X.DIRECTOR

	def debite_radio(self):
		from Components import HdsBazaCanale as B
		b = B.baza_existenta()
		return b, b.versiune_grupe(("br",)) if b is not None else None

	def acum(self):
		return time.time()

	def epg(self, refs):
		from enigma import eEPGCache
		cerere = ["RIBDTX"]
		for r in refs:
			cerere.append((r, 0, -1))
			cerere.append((r, 1, -1))
		return eEPGCache.getInstance().lookupEvent(cerere) or []

	def ref_acum(self):
		import NavigationInstance
		nav = NavigationInstance.instance
		if nav is None:
			return None
		ref = nav.getCurrentlyPlayingServiceReference()
		return ref.toString() if ref is not None else None

	def nume_serviciu(self, ref):
		from ServiceReference import ServiceReference
		from enigma import eServiceReference
		return ServiceReference(eServiceReference(ref)).getServiceName()

	def in_standby(self):
		import Screens.Standby
		return Screens.Standby.inStandby is not None

	def lista_tv(self, tip):
		"""Radacina pe care sta acum lista de pe televizor, daca e in modul filei (altfel None)."""
		from Screens.InfoBar import InfoBar
		from Screens.ChannelSelection import MODE_RADIO
		ib = InfoBar.instance
		sl = getattr(ib, "servicelist", None) if ib is not None else None
		if sl is None or not sl.servicePath:
			return None
		if (sl.mode == MODE_RADIO) != (tip == "radio"):
			return None
		return sl.servicePath[-1].toString()

	def zap(self, ref_text, tip, ref_buchet, canal):
		"""Porneste canalul prin lista de pe televizor. -> (True, None) sau (False, motivul)."""
		from enigma import eServiceReference
		from Screens.InfoBar import InfoBar
		from Screens import ChannelSelection as CS
		ib = InfoBar.instance
		sl = getattr(ib, "servicelist", None) if ib is not None else None
		if sl is None:
			return False, _t("Lista de canale a receptorului nu e gata încă.")
		ref = eServiceReference(ref_text)
		if not ref.valid():
			return False, _t("Canalul nu are o referință bună.")
		radio = tip == "radio"
		if radio and not self.radio_separat():
			dlg = getattr(ib.session, "current_dialog", None)
			if isinstance(dlg, CS.ChannelSelectionRadio):
				return self._inListaRadio(dlg, ref, ref_buchet, canal)
			joaca = ib.session.nav.getCurrentlyPlayingServiceReference()
			if joaca is None or joaca != ref:
				ib.session.nav.playService(ref)
			return True, None
		if sl.movemode or sl.bouquet_mark_edit != CS.OFF:
			return False, _t("Lista de canale e în editare pe televizor. Închide editarea, apoi încearcă din nou.")
		if radio:
			if sl.mode != CS.MODE_RADIO:
				sl.setModeRadio()
		elif sl.mode != CS.MODE_TV:
			sl.setModeTv()
		if not self._punePeLista(sl, ref, ref_buchet, canal):
			return False, _t("Canalul nu s-a găsit în lista de pe televizor.")
		sl.zap()
		return True, None

	def _punePeLista(self, sl, ref, ref_buchet, canal):
		from enigma import eServiceReference
		if ref_buchet is None:
			if canal is None:
				return False
			sl.hdsPunePeLista(ref, canal)
		else:
			buchet = eServiceReference(ref_buchet)
			radacina = sl.getRoot()
			if radacina is None or radacina != buchet:
				sl.clearPath()
				if sl.bouquet_root != buchet:
					sl.enterPath(sl.bouquet_root)
				sl.enterPath(buchet)
			sl.setCurrentSelection(ref)
		ales = sl.getCurrentSelection()
		return ales is not None and ales.valid() and ales == ref

	def _inListaRadio(self, dlg, ref, ref_buchet, canal):
		"""Lista radio deschisa pe televizor: postul se pune in ea si porneste, ca la OK acolo."""
		from Components.config import config
		if dlg.movemode:
			return False, _t("Lista de canale e în editare pe televizor. Închide editarea, apoi încearcă din nou.")
		if not self._punePeLista(dlg, ref, ref_buchet, canal):
			return False, _t("Canalul nu s-a găsit în lista de pe televizor.")
		joaca = dlg.session.nav.getCurrentlyPlayingServiceReference()
		if joaca is None or joaca != ref:
			dlg.session.nav.playService(ref)
			config.radio.lastservice.value = ref.toString()
			config.radio.lastservice.save()
		dlg.saveRoot()
		return True, None

	def favorite(self):
		from Components import HdsFavorite
		return HdsFavorite

	def chei_favorite(self, tip):
		"""Cheile canalelor din Favorite-le filei (steluta plina)."""
		F = self.favorite()
		return F.chei(F.ref_favorite(tip))

	def pune_favorit(self, ref, tip, vrea, nume):
		"""Canalul in Favorite (vrea True) sau scos de acolo -> HdsFavorite.Rezultat."""
		return self.favorite().pune(ref, vrea, tip=tip, nume=nume)

	def stream_relay(self):
		from Components import HdsStreamRelay
		return HdsStreamRelay

	def chei_stream_relay(self):
		"""(functia cheii, canalele care trec prin Stream Relay): randurile DVB au butonul SR, plin pentru cele care trec
		prin releu, din lista sau singure (0.7.4, canalele cu ICAM), ca meniul listei de pe televizor."""
		R = self.stream_relay()
		return R.cheie, R.releu().instantaneu()

	def pune_stream_relay(self, ref, vrea):
		"""Canalul trece prin Stream Relay (vrea True) sau nu mai trece (un canal trecut singur ajunge la exceptii,
		HdsStreamRelay.Releu.pune); canalul de pe televizor porneste din nou, ca schimbarea sa se vada (ca in meniul
		listei). -> (reusit, trece_acum)"""
		R = self.stream_relay()
		ok, in_lista = R.releu().pune(ref, vrea)
		if ok:
			try:
				from Screens.InfoBar import InfoBar
				ib = InfoBar.instance
				nav = ib.session.nav if ib is not None else None
				acum = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
				if acum is not None and R.cheie(acum) == R.cheie(ref):
					nav.playService(acum, forceRestart=True)
			except Exception as e:
				_jurnal("Stream Relay: canalul de pe televizor nu a pornit din nou: %s" % type(e).__name__)
		return ok, in_lista

	def lista_in_editare(self):
		"""Lista de pe televizor e in mutare sau in editarea buchetelor (tine un buchet deschis)."""
		from Screens.InfoBar import InfoBar
		from Screens import ChannelSelection as CS
		ib = InfoBar.instance
		sl = getattr(ib, "servicelist", None) if ib is not None else None
		return sl is not None and (bool(sl.movemode) or sl.bouquet_mark_edit != CS.OFF)

	def cai_sigle(self):
		"""Pe fir: aceleasi dosare ca pe televizor, inclusiv discurile montate."""
		from Tools.PiconResolver import dosare_sigle
		cai = tuple(dosare_sigle())
		try:
			from Components.HdsLocuriLista import dosareSigle
			cai += tuple(dosareSigle())
		except Exception:
			pass
		return cai

	def generatie_sigle(self):
		from Tools.PiconResolver import generatie_sigle
		return generatie_sigle()

	def mai_tarziu(self, functie, ms=0):
		self._ceasuri.mai_tarziu(functie, ms)

	def in_fir(self, functie, dupa, fel="citire", termen_s=TERMEN_CITIRE_S):
		"""Pe firul `fel` (cautarea siglelor si citirea lor au fire separate: o cautare agatata nu opreste citirile)."""
		fir = self._fire.get(fel)
		if fir is None:
			fir = self._fire[fel] = _Fir(fel)
		fir.trimite(functie, dupa, termen_s)


_FURNIZOR = []


def _m(M=None):
	if M is not None:
		return M
	if not _FURNIZOR:
		_FURNIZOR.append(_Furnizor())
	return _FURNIZOR[0]


# ---------------------------------------------------------------- memoria

_MEMORIE = {"buchete": {}, "liste": {}, "numarari": {}, "fatete": {}, "epg": {}, "sigle": None, "sigle_ora": 0.0,
	"sigle_in_curs": False, "sigle_pornit": 0.0, "sigle_octeti": {}, "sigle_generatie": None,
	"canale_index": (None, None), "pregatiri": {}}
MAX_FATETE = 16


def uita():
	"""Goleste toata memoria (probele)."""
	_uita_pregatiri()
	_MEMORIE.update({"buchete": {}, "liste": {}, "numarari": {}, "fatete": {}, "epg": {}, "sigle": None, "sigle_ora": 0.0,
		"sigle_in_curs": False, "sigle_pornit": 0.0, "sigle_octeti": {}, "sigle_generatie": None,
		"canale_index": (None, None), "pregatiri": {}})
	_IN_CURS.clear()


def uita_listele():
	"""Buchetele, listele si numararile din memorie (dupa o schimbare facuta de aici in buchete)."""
	_uita_pregatiri()
	_MEMORIE.update({"buchete": {}, "liste": {}, "numarari": {}, "fatete": {}})


def _uita_pregatiri():
	for stare in _MEMORIE["pregatiri"].values():
		if stare["lucru"].viu():
			stare["lucru"].opreste()
	_MEMORIE["pregatiri"].clear()


def semnatura(director):
	"""Data si marimea fisierelor listelor (lamedb, bouquets.*, userbouquet.*): o lista refacuta cand se schimba."""
	rez = []
	try:
		nume = sorted(os.listdir(director))
	except OSError:
		return ()
	for n in nume:
		if n == "lamedb" or n.startswith(("bouquets.", "userbouquet.", "subbouquet.")):
			try:
				st = os.stat(os.path.join(director, n))
				rez.append((n, st.st_mtime, st.st_size))
			except OSError:
				pass
	return tuple(rez)


def _proaspat(vechi, sem, acum, viata):
	"""O intrare din memorie e buna: aceeasi semnatura si, daca `viata` nu e None, mai noua de `viata` secunde."""
	return vechi is not None and vechi[0] == sem and (viata is None or acum - vechi[1] < viata)


def gen_index(M):
	"""Indexul cautarii pentru o cerere, fara sa tina firul enigma2 cat se face (M.index_gata): pe loc cand exista unul
	pentru fisierele de acum, altfel dupa pregatirea in fundal, asteptata cu pauze de ASTEAPTA_INDEX_MS (termenul
	cererii ramane TERMEN_S). Furnizorii falsi ai probelor de pe PC au numai index()."""
	gata = getattr(M, "index_gata", None)
	if gata is None:
		index = M.index()
		yield
		return index
	while True:
		index = gata()
		if index is not None:
			return index
		yield ASTEAPTA_INDEX_MS


def gen_canale_index(index):
	"""({cheie: Canal}, {"tv": n, "radio": n}) din indexul cautarii, facute o data pe index, pe pasi."""
	vechi_index, rez = _MEMORIE["canale_index"]
	if vechi_index is index and rez is not None:
		return rez

	def fa():
		harta = {}
		numar = {"tv": 0, "radio": 0}
		for i, c in enumerate(index.canale):
			if i % UNITATE == UNITATE - 1:
				yield
			k = c.cheie_mas or c.ref
			if k not in harta:
				harta[k] = c
			if ref_publica(c.ref) != c.ref:
				harta[ref_publica(c.ref)] = c
			numar["radio" if c.radio else "tv"] += 1
		_MEMORIE["canale_index"] = (index, (harta, numar))
		return harta, numar

	return (yield from gen_unul_pe_fel(("index", id(index)), fa))


# ---------------------------------------------------------------- construirea listelor (generatoare, pe felii)
# Fiecare bucla peste randuri cedeaza dupa cel mult UNITATE intrari: o felie se opreste la BUGET_S, dar un singur pas
# nu se poate taia (pe receptor Python e de cateva ori mai incet decat pe PC).

_NEFACUT = object()


class Rand(object):
	"""Un rand al listei. Referinta se citeste o singura data (_campuri) pentru EPG si identificatorul public; numele
	siglei se face abia cand e cerut (numai randurile aratate in pagina, playlisturile, aparatele): la 36 846 de canale
	pe receptorul de probe, constructia „Toate canalele” tinea enigma2 ocupat 18 s, din care o treime erau aceste trei citiri."""
	__slots__ = ("k", "ref", "nume", "cheie_nume", "n", "marcaj", "canal", "pub", "ek", "_sigla", "_epg")

	def __init__(self, k, ref, nume, X, n=None, marcaj=False, canal=None):
		self.k = k
		self.ref = ref
		self.nume = nume
		self.cheie_nume = X.normalizeaza(nume)
		self.n = n
		self.marcaj = marcaj
		self.canal = canal
		if marcaj:
			self.pub = self.ek = self._sigla = self._epg = None
		else:
			c = _campuri(ref)
			self.pub = ref_publica(ref, c)
			self.ek = cheie_epg(c)
			self._sigla = self._epg = _NEFACUT

	# textul EPG si numele siglei numai pentru randurile cerute: referinta se citeste din nou (campurile nu se tin minte pe
	# rand, ar fi ~8 MB in plus la 36 846 de canale)
	@property
	def epg(self):
		if self._epg is _NEFACUT:
			self._epg = ref_epg(self.ref)
		return self._epg

	@property
	def sigla(self):
		if self._sigla is _NEFACUT:
			self._sigla = nume_sigla(self.ref)
		return self._sigla


class Lista(object):
	"""O lista aleasa (un buchet sau TOATE), construita rand cu rand (adauga), cu cautarile ei gata facute."""

	def __init__(self, tip, id_, nume, ref_buchet, index):
		self.tip = tip
		self.id = id_
		self.nume = nume
		self.ref_buchet = ref_buchet
		self.index = index
		self.randuri = []
		self.dupa_ref = {}
		self.dupa_public = {}
		self.dupa_cheie = {}
		self.poz_cheie = {}
		self.canale = 0
		self.refs_epg = set()   # cheie_epg (numar) a fiecarui canal cu EPG
		self.grupe = None       # [(cheia grupei, numele, [randuri])], facute o data (gen_grupe)
		self.poz_grupe = {}     # cheia canalului -> (grupa, pozitia); salt direct la canalul de pe televizor
		self.cautari = {}        # rezultate complete, comune tuturor paginilor aceleiasi cautari
		self.deosebiri = {}      # deosebirile tuturor rezultatelor, calculate o data pe cautare/grupa
		self.parinti_grupe = {}
		self.radio_valori = {}
		self.radio_versiune = None
		# variantele aceluiasi canal (numai TOATE, _gen_variante): referintele ascunse in lista pe grupe, randul aratat
		# (cheia) in locul fiecareia, celelalte variante ale randului aratat [[ref, text]] si lista fara cele ascunse
		self.ascunse = frozenset()
		self.arata_k = {}
		self.variante = {}
		self.unice = None

	def adauga(self, r):
		if not r.marcaj:
			self.dupa_ref.setdefault(r.ref, r)
			self.dupa_public.setdefault(r.pub, r)
			self.dupa_cheie.setdefault(r.k, r)
			self.poz_cheie.setdefault(r.k, len(self.randuri))
			self.canale += 1
			if r.ek is not None:
				self.refs_epg.add(r.ek)
		self.randuri.append(r)


def _radacina(M, tip):
	if M.multibuchet():
		return '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.%s" ORDER BY bouquet' % tip
	return '%s FROM BOUQUET "userbouquet.favourites.%s" ORDER BY bouquet' % (M.tipuri_servicii(tip), tip)


def id_buchet(ref, loc):
	"""Id-ul unui buchet in pagina: fisierul lui, sau „b<locul in radacina>” pentru unul fara fisier."""
	return fisier_buchet(ref) or ("b%d" % loc)


def gen_surse(M, tip):
	"""Buchetele filei ca pe televizor, [(ref, nume)]: cu „mai multe buchete”, dosarele din bouquets.tv|radio; altfel
	numai radacina cu Favorite."""
	radacina = _radacina(M, tip)
	if not M.multibuchet():
		# ca pe televizor, unde „Sateliți” are dosarele lor: buchetele DAB+ (Radio) / DVB-T2 (TV) din satelit, cand
		# exista si sunt trecute in bouquets.* (HdsIndexCanale.buchete_fluxuri)
		surse = [(radacina, M.nume(radacina))]
		for ref, nume in surse_fluxuri(M, tip):
			surse.append((ref, nume))
		return surse
	surse = []
	for i, (ref, nume) in enumerate(M.continut(radacina)):
		if i % UNITATE == UNITATE - 1:
			yield
		if steaguri(ref) & DOSAR:
			surse.append((ref, nume))
	return surse


def surse_fluxuri(M, tip):
	"""[(ref, nume)] ale buchetelor DAB+ / DVB-T2 din satelit care se pot deschide in fila `tip`."""
	X = M.X
	f = getattr(X, "buchete_fluxuri", None)
	if f is None:
		return []
	try:
		return [(X.ref_buchet_flux(fisier), X.nume_buchet_flux(fel)) for fel, fisier in f(tip, M.director())]
	except Exception as e:
		_jurnal("buchetele DAB+ / DVB-T2: %s" % type(e).__name__)
		return []


def fel_buchet_gol(M, lista):
	"""'dab' / 't2' cand lista aleasa e buchetul DAB+ / DVB-T2 din satelit si nu are niciun post, altfel None."""
	if lista is None or lista.canale or not lista.ref_buchet:
		return None
	f = getattr(M.X, "fel_buchet_flux", None)
	return f(lista.ref_buchet) if f is not None else None


def gen_buchete(M, tip, viata=VIATA_LISTA_S):
	"""Buchetele filei, cu continutul si numerele lor, ca lista de pe televizor. Memorie pana se schimba fisierele si,
	daca `viata` nu e None, cel mult `viata` secunde (o lista editata pe televizor e in memorie inainte sa fie scrisa)."""
	sem = (semnatura(M.director()), M.multibuchet(), dosare_in_buchete(M), numere_locale(M))
	vechi = _MEMORIE["buchete"].get(tip)
	if _proaspat(vechi, sem, M.acum(), viata):
		return vechi[2]
	return (yield from gen_unul_pe_fel(("buchete", tip), lambda: _gen_construieste_buchete(M, tip, sem)))


def _gen_construieste_buchete(M, tip, sem):
	surse = yield from gen_surse(M, tip)
	yield
	buchete = []
	numar = 0
	for i, (ref, nume) in enumerate(surse):
		if sem[3]:
			numar = 0
		if fisier_buchet(ref) == buchet_iptv(M):
			# Grupele online vin din indexul citit pe fir, niciodata prin getContent pe toate fluxurile.
			index = yield from gen_index(M)
			numar += getattr(index, "numar_radacina_online", 0)
			# 0.7.7 (M3U): lista "IPTV" in caseta, ca dosarul ei din lista buchetelor de pe televizor; randurile le face
			# _gen_construieste_lista din index (aici numai numarul, fara intrari). Numai cu "Afișează IPTV și alte liste
			# în Buchete" = Da, ca pe televizor (OBU, dosare_in_buchete)
			if tip == "tv" and sem[2]:
				randuri = yield from _gen_randuri_iptv(M, index)
				canale = sum(1 for _k, c, _n in randuri if c is not None)
				if canale:
					buchete.append({"id": buchet_iptv(M), "nume": "IPTV", "ref": ref, "intrari": [], "numar": canale})
			continue
		intrari = []
		canale = 0
		dosare = 0
		for j, (r, n) in enumerate(M.continut(ref)):
			if j % UNITATE == UNITATE - 1:
				yield
			f = steaguri(r)
			if f & DOSAR and not f & MARCAJ:
				dosare += 1
				continue
			marcaj = bool(f & MARCAJ)
			if marcaj and f & SEMN_NUMEROTAT:
				# ca pe televizor (OE-Alliance): semnul numerotat nu se vede in lista, dar tine locul unui numar
				numar += 1
				continue
			if not marcaj:
				numar += 1
				canale += 1
			intrari.append((r, curat(n) or "?", None if marcaj else numar, marcaj))
		if dosare and not canale:
			# numai dosare (radacina unui loc adaugat de o extensie, radacina IPTV): pagina n-are ce arata in lista asta, ar ramane goala.
			# Posturile se vad in „Toate canalele”, pe grupa lor. Un buchet gol facut de om ramane.
			continue
		id_ = id_buchet(ref, i)
		nume_b = nume_buchet(ref, nume)
		buchete.append({"id": id_, "nume": nume_b or id_, "ref": ref, "intrari": intrari, "numar": canale})
		yield
	_MEMORIE["buchete"][tip] = (sem, M.acum(), buchete)
	return buchete


def nume_buchet(ref, nume):
	"""Acelasi nume de sistem ca pe televizor; numele personalizat ramane al utilizatorului."""
	nume = curat(fara_mod(curat(nume)))
	try:
		from Components.HdsFavorite import nume_buchet as nume_comun
	except ImportError:
		# Pe PC modulul poate fi incarcat singur, fara pachetul Components.
		nume_comun = None
	text = nume_comun(ref, nume) if nume_comun is not None else nume
	return curat(text)


def gen_lista(M, tip, id_, viata=VIATA_LISTA_S):
	"""Lista aleasa (un buchet sau TOATE) -> Lista, sau None daca nu exista in fila. `viata` None: lista din memorie
	oricat de veche, cat timp fisierele nu s-au schimbat (paginile urmatoare ale aceleiasi liste)."""
	index = yield from gen_index(M)
	sem = (semnatura(M.director()), M.multibuchet(), id(index), versiune_variante(M) if id_ == TOATE else None, numere_locale(M))
	if id_ == TOATE or (tip == "radio" and id_ in RADIO_LISTE) or e_lista_iptv(M, tip, id_):
		# facuta numai din index (legat de fisiere prin id(index)) si din variante, ambele in semnatura: aceeasi lista cat
		# timp nu se schimba nimic, oricat de veche. Limita de VIATA_LISTA_S ramane la buchete (editate pe televizor
		# inainte sa fie scrise). Pe receptorul de probe, cu 35 552 de canale, refacerea la fiecare deschidere dupa un minut costa ~18 s.
		sem = sem + (_limba(),)
		viata = None
	vechi = _MEMORIE["liste"].get((tip, id_))
	if _proaspat(vechi, sem, M.acum(), viata):
		return vechi[2]
	return (yield from gen_unul_pe_fel(("lista", tip, id_),
		lambda: _gen_construieste_lista(M, tip, id_, index, sem, viata)))


def _limba():
	"""Limba interfetei (numele „Fără nume · ...” din index e tradus la constructia listei)."""
	try:
		from .traducere_pagini import limba
	except ImportError:
		return None
	return limba()


def _nume_lista_radio(id_):
	return {"radio_satelit": _t("Radio prin satelit"), "radio_cablu": _t("Radio prin cablu"),
		"radio_online": _t("Radio online")}[id_]


RADIO_LISTE = ("radio_satelit", "radio_cablu", "radio_online")


def sursa_radio(c):
	if c.tip == "dab":
		return "dab"
	if c.tip == "t2":
		return "satelit"
	if c.tip in ("iptv", "online", "internet"):
		return "online"
	if c.poz == "cablu":
		return "cablu"
	if c.poz == "terestru":
		return "terestru"
	return "satelit" if c.poz is not None else ""


def buchet_iptv(M):
	"""Fisierul radacinii IPTV (Components/HdsIptvSurse.BUCHET_RADACINA, acelasi in indexul cautarii)."""
	return getattr(M.X, "BUCHET_IPTV", "userbouquet.hdsiptv.tv")


def dosare_in_buchete(M):
	"""0.7.7 (OBU): setarea "Afișează IPTV și alte liste în Buchete" (perechea lui Screens/ChannelSelection
	.hdsArataDosareleInBuchete): Da (din fabrica) = lista "IPTV" in caseta listelor, Nu = fara ea. Furnizorii falsi ai
	probelor fara metoda: Da."""
	f = getattr(M, "dosare_in_buchete", None)
	return True if f is None else bool(f())


def numere_locale(M):
	f = getattr(M, "numere_locale", None)
	return bool(f()) if f is not None else False


def e_lista_iptv(M, tip, id_):
	"""0.7.7 (M3U): lista "IPTV" din caseta listelor, perechea dosarului IPTV din lista buchetelor de pe televizor
	(Screens/ChannelSelection.hdsBucheteAscunse nu il mai ascunde). Se face din indexul cautarii, ca "Toate canalele"."""
	return tip == "tv" and id_ == buchet_iptv(M)


def _grupe_iptv(M, index):
	"""Grupele surselor IPTV, in ordinea radacinii: [(numele grupei, [cheile canalelor])]. Numai structura deja citita in index
	(HdsIndexCanale._grupe_online / grupe_online_canale); locurile extensiilor raman in fila lor. Cu mai multe surse, grupa
	poarta si numele sursei, ca marcajele surselor din radacina de pe televizor."""
	radacina = buchet_iptv(M)
	grupe = [g for g in getattr(index, "grupe_online", ()) if g[0] == radacina or str(g[0]).startswith("subbouquet.hdsiptv_")]
	surse = set(g[1] for g in grupe)
	canale = getattr(index, "grupe_online_canale", {})
	rez = []
	for fisier, sursa, nume_sursa, nume in grupe:
		titlu = curat(nume) or curat(nume_sursa) or "IPTV"
		if len(surse) > 1 and curat(nume_sursa):
			titlu = "%s · %s" % (curat(nume_sursa), titlu)
		rez.append((titlu, list(canale.get(fisier, ()))))
	return rez


def _gen_randuri_iptv(M, index):
	"""Randurile listei "IPTV": [(cheie, None, titlu) pentru marcaj | (cheie, canal, nume)], fara radio si fara chei lipsa din index."""
	harta, _numar = yield from gen_canale_index(index)
	rez = []
	for titlu, chei in _grupe_iptv(M, index):
		yield
		canale = []
		for i, k in enumerate(chei):
			if i % UNITATE == UNITATE - 1:
				yield
			c = harta.get(k)
			if c is None or c.radio:
				continue
			canale.append((k, c, curat(c.nume_afisat() if hasattr(c, "nume_afisat") else c.nume) or "?"))
		if canale:
			rez.append(("", None, titlu))
			rez.extend(canale)
	return rez


def _gen_construieste_lista(M, tip, id_, index, sem, viata):
	X = M.X
	virtual = tip == "radio" and id_ in RADIO_LISTE
	if e_lista_iptv(M, tip, id_):
		# fara ref_buchet: canalul porneste ca rezultatul cautarii de pe televizor (hdsPunePeLista), in grupa lui
		lista = Lista(tip, id_, "IPTV", None, index)
		randuri = yield from _gen_randuri_iptv(M, index)
		for i, (k, c, nume) in enumerate(randuri):
			if i % UNITATE == UNITATE - 1:
				yield
			if c is None:
				lista.adauga(Rand("", "", nume, X, marcaj=True))
			else:
				lista.adauga(Rand(k, c.ref, nume, X, canal=c))
		if not lista.canale:
			return None
	elif id_ == TOATE or virtual:
		lista = Lista(tip, id_, _nume_lista_radio(id_) if virtual else _t("Toate canalele"), None, index)
		radio = tip == "radio"
		for i, c in enumerate(index.canale):
			if i % UNITATE == UNITATE - 1:
				yield
			if bool(c.radio) == radio and (not virtual or sursa_radio(c) == id_[6:]):
				lista.adauga(Rand(c.cheie_mas or c.ref, c.ref, curat(c.nume_afisat() if hasattr(c, "nume_afisat") else c.nume) or "?", X, canal=c))
		if id_ == TOATE:
			yield from _gen_variante(M, lista)
	else:
		buchete = yield from gen_buchete(M, tip, viata)
		gasit = None
		for b in buchete:
			if b["id"] == id_:
				gasit = b
				break
		if gasit is None:
			return None
		harta, _numar = yield from gen_canale_index(index)
		lista = Lista(tip, id_, gasit["nume"], gasit["ref"], index)
		for i, (ref, nume, n, marcaj) in enumerate(gasit["intrari"]):
			if i % UNITATE == UNITATE - 1:
				yield
			if marcaj:
				lista.adauga(Rand("", ref, nume, X, marcaj=True))
			else:
				k = X.cheie_din_ref(ref) or ref
				lista.adauga(Rand(k, ref, nume, X, n=n, canal=harta.get(k)))
	liste = _MEMORIE["liste"]
	liste[(tip, id_)] = (sem, M.acum(), lista)
	while len(liste) > MAX_LISTE:
		cea_mai_veche = min(liste, key=lambda k: liste[k][1])
		del liste[cea_mai_veche]
	return lista


def _modul_variante(M):
	"""Components/HdsVarianteCanal (furnizorii falsi ai probelor il pot da ca M.V), sau None."""
	V = getattr(M, "V", None)
	if V is not None:
		return V
	try:
		from Components import HdsVarianteCanal
		return HdsVarianteCanal
	except Exception:
		return None


def _gen_variante(M, lista):
	"""TOATE: variantele aceluiasi canal pe acelasi satelit (lamedb-ul din M.director()), pentru lista pe grupe."""
	V = _modul_variante(M)
	if V is None:
		return
	try:
		v = V.variante(M.director())
	except Exception as e:
		_jurnal("variantele: %s" % e)
		return
	refs = [r.ref for r in lista.randuri if not r.marcaj]
	yield
	ascunse = v.ascunse(refs)
	if not ascunse:
		return
	lista.ascunse = frozenset(ascunse)
	for i, (h, a) in enumerate(ascunse.items()):
		if i % UNITATE == UNITATE - 1:
			yield
		rh, ra = lista.dupa_ref.get(h), lista.dupa_ref.get(a)
		if rh is not None and ra is not None:
			lista.arata_k[rh.k] = ra.k
	for i, a in enumerate(set(ascunse.values())):
		if i % UNITATE == UNITATE - 1:
			yield
		lista.variante[a] = [[x.ref, V.text_varianta(x)] for x in v.alternative(a) if x.ref in lista.ascunse]


def versiune_variante(M):
	"""Versiunea alegerilor si notelor variantelor (o alegere facuta pe televizor reface lista "Toate canalele")."""
	V = _modul_variante(M)
	try:
		return V.stare().versiune if V is not None else None
	except Exception:
		return None


def unice(lista):
	"""Randurile listei fara variantele ascunse (lista pe grupe), facute o data pe lista."""
	if not lista.ascunse:
		return lista.randuri
	if lista.unice is None:
		lista.unice = [r for r in lista.randuri if r.marcaj or r.ref not in lista.ascunse]
	return lista.unice


def gen_numarare(M, lista):
	"""Grupele de filtre ale listei alese: optiunile indexului, cu numarul de canale DIN LISTA (fix, ca pe televizor:
	nu depinde de ce e ales). Grupele cu o singura optiune nu se arata (cele ale pistelor de la una)."""
	X = M.X
	index = lista.index
	baza, versiune = M.debite_radio() if lista.tip == "radio" and hasattr(M, "debite_radio") else (None, None)
	if lista.tip == "radio" and (not lista.radio_valori or lista.radio_versiune != versiune):
		valori = {}
		for i, r in enumerate(lista.randuri):
			if i % UNITATE == UNITATE - 1:
				yield
			if r.canal is None:
				continue
			d = baza.cauta(r.ref) if baza is not None else None
			br = d.get("br") if isinstance(d, dict) else None
			debit = br[2] if isinstance(br, (list, tuple)) and len(br) > 2 else None
			debit = str(int(debit)) if isinstance(debit, (int, float)) and 0 < debit < 100000 else ""
			valori[id(r.canal)] = {"sursa": sursa_radio(r.canal), "debit": debit}
		lista.radio_valori, lista.radio_versiune = valori, versiune
	cheie = (lista.tip, lista.id, id(index), index.masurari_marcaj[1], index.piste_aplicate, versiune)
	vechi = _MEMORIE["numarari"].get((lista.tip, lista.id))
	if vechi is not None and vechi[0] == cheie and vechi[1] is lista:
		return vechi[2]
	return (yield from gen_unul_pe_fel(("numarare", lista.tip, lista.id, id(lista)),
		lambda: _gen_numara(X, lista, cheie)))


def _gen_numara(X, lista, cheie):
	index = lista.index
	pe_masca = [{} for _g in X.GRUPURI]
	grupe = range(len(X.GRUPURI))
	vazute = set()
	for j, r in enumerate(lista.randuri):
		if j % UNITATE == UNITATE - 1:
			yield
		c = r.canal
		if c is None or id(c) in vazute:
			continue
		vazute.add(id(c))
		masti = c.masti
		for i in grupe:
			m = masti[i]
			if m:
				d = pe_masca[i]
				d[m] = d.get(m, 0) + 1
	grupuri = []
	for i, g in enumerate(X.GRUPURI):
		if lista.tip == "radio" and g not in ("acces", "poz", "fsunet", "msunet", "psunet", "lsunet"):
			continue
		optiuni = []
		for v, eticheta, _n in index.optiuni.get(g, ()):
			bit = index.biti[g].get(v, 0)
			n = sum(k for m, k in pe_masca[i].items() if m & bit)
			if n:
				optiuni.append((v, eticheta, n))
		prag = 1 if g in X.GRUPURI_PISTE else 2
		if len(optiuni) >= prag:
			titlu = X.semnPiste(X.titlu(g)) if g in X.GRUPURI_PISTE else X.titlu(g)
			grupuri.append((g, titlu, optiuni))
		yield
	if lista.tip == "radio":
		for g, titlu in (("sursa", _t("Sursă")), ("debit", _t("Debit sunet"))):
			numere = {}
			for i, v in enumerate(lista.radio_valori.values()):
				if i % UNITATE == UNITATE - 1:
					yield
				if v[g]:
					numere[v[g]] = numere.get(v[g], 0) + 1
			etichete = {"satelit": _t("Satelit"), "cablu": _t("Cablu"), "dab": "DAB+", "online": _t("Online"), "terestru": _t("Terestru")}
			optiuni = [(v, etichete[v] if g == "sursa" else v + " kbit/s", n) for v, n in sorted(numere.items())]
			if optiuni:
				grupuri.append((g, titlu, optiuni))
	_MEMORIE["numarari"][(lista.tip, lista.id)] = (cheie, lista, grupuri)
	return grupuri


def gen_fatete(M, lista, grupuri, sel, text="", X=None):
	"""Numerele optiunilor cu filtrele alese (numaratoarea „fatetata”, HdsIndexCanale.Index.numara_fatetat_treptat):
	optiunea X din grupa G = canalele listei care au X si trec de toate celelalte grupe alese (in G insasi optiunile se
	aduna cu „sau”), adica cate canale ar ramane cu X bifat; cu un nume cautat, numai printre canalele listei care se
	potrivesc cu el (aceeasi regula ca gen_filtreaza); fara nimic bifat si fara text, numerele de pe toata lista.
	Optiunile si grupele raman cele ale listei (o optiune cu 0 se vede, estompata in pagina). Memorie pe (lista,
	selectie, text)."""
	q = X.normalizeaza(text or "") if X is not None else ""
	if not sel and not q:
		return grupuri
	if lista.tip == "radio":
		return (yield from gen_fatete_radio(lista, grupuri, sel, q, M.X))
	index = lista.index
	cheie = (id(lista), index.masurari_marcaj[1], index.piste_aplicate, q,
		tuple(sorted((g, tuple(sorted(map(str, v)))) for g, v in sel.items())))
	mem = _MEMORIE["fatete"]
	vechi = mem.get(cheie)
	if vechi is not None and vechi[0] is lista:
		return vechi[1]
	canale = getattr(lista, "canale_unice", None) if not q else None
	if q:
		# canalele listei care se potrivesc cu numele cautat (randurile, ca gen_filtreaza), fiecare o data
		canale, vazute = [], set()
		for j, r in enumerate(lista.randuri):
			if j % UNITATE == UNITATE - 1:
				yield
			c = r.canal
			if c is None or r.marcaj or id(c) in vazute:
				continue
			if q in r.cheie_nume or (getattr(c, "alte", None) and c.se_potriveste(q)):
				vazute.add(id(c))
				canale.append(c)
	elif canale is None:
		canale, vazute = [], set()
		for j, r in enumerate(lista.randuri):
			if j % UNITATE == UNITATE - 1:
				yield
			c = r.canal
			if c is not None and id(c) not in vazute:
				vazute.add(id(c))
				canale.append(c)
		lista.canale_unice = canale
	numere = yield from index.numara_fatetat_treptat(canale, sel, UNITATE)
	rez = [(g, titlu, [(v, e, numere.get(g, {}).get(v, 0)) for v, e, _n in optiuni]) for g, titlu, optiuni in grupuri]
	mem[cheie] = (lista, rez)
	while len(mem) > MAX_FATETE:
		del mem[next(iter(mem))]
	return rez


def _trece_radio(lista, c, sel, omite=None):
	v = lista.radio_valori.get(id(c), {})
	return all(g == omite or not sel.get(g) or v.get(g) in sel[g] for g in ("sursa", "debit"))


def gen_fatete_radio(lista, grupuri, sel, q, X):
	"""Numaratoare pe intreaga selectie radio; filtrele de sursa/debit folosesc aceleasi reguli SAU/SI."""
	index = lista.index
	standard = {g: v for g, v in sel.items() if g in X.GRUPURI}
	conditii = {g: index.conditii({k: v for k, v in standard.items() if k != g}) for g, _t, _o in grupuri}
	numere = {g: {v: 0 for v, _e, _n in o} for g, _t, o in grupuri}
	for i, r in enumerate(lista.randuri):
		if i % UNITATE == UNITATE - 1:
			yield
		c = r.canal
		if c is None or r.marcaj or (q and q not in r.cheie_nume and not c.se_potriveste(q)):
			continue
		for g, _titlu, optiuni in grupuri:
			if not _trece_radio(lista, c, sel, g) or not all(index.masca(c, j, fel) & m for j, m, fel in conditii[g]):
				continue
			for v, _e, _n in optiuni:
				if g in ("sursa", "debit"):
					trece = lista.radio_valori.get(id(c), {}).get(g) == v
				else:
					trece = bool(c.masti[X.GRUPURI.index(g)] & index.biti[g].get(v, 0))
				if trece:
					numere[g][v] += 1
	return [(g, titlu, [(v, e, numere[g][v]) for v, e, _n in o]) for g, titlu, o in grupuri]


def selectie(argumente_, grupuri):
	"""{grup: set(valori)} numai cu valorile care exista in grupele listei (o valoare necunoscuta se ignora)."""
	sel = {}
	for g, _titlu, optiuni in grupuri:
		text = argumente_.get(g)
		if not text:
			continue
		existente = dict((str(v), v) for v, _e, _n in optiuni)
		for bucata in text.split(",")[:64]:
			v = existente.get(bucata.strip())
			if v is not None:
				sel.setdefault(g, set()).add(v)
	return sel


def gen_filtreaza(lista, text, sel, X, cheie_acum=None):
	"""-> (randurile care se potrivesc, cate canale sunt intre ele, locul primului rand cu `cheie_acum` sau -1).
	Fara text si filtre: toata lista, cu marcajele. Numele se cauta in numele aratat in rand (fara diacritice, spatii,
	semne): intai cele care incep cu textul, apoi celelalte, fiecare in ordinea listei. Filtrele: prin indexul cautarii
	(aceleasi reguli ca pe televizor); un rand fara canal in index nu trece de filtre."""
	q = X.normalizeaza(text or "")
	if not q and not sel:
		return lista.randuri, lista.canale, (lista.poz_cheie.get(cheie_acum, -1) if cheie_acum else -1)
	cheie = (q, tuple(sorted((g, tuple(sorted(map(str, v)))) for g, v in sel.items())), cheie_acum,
		lista.index.masurari_marcaj[1], lista.index.piste_aplicate, lista.radio_versiune)
	vechi = lista.cautari.get(cheie)
	if vechi is not None:
		return vechi
	# Aceleasi conditii ca Index.filtreaza, aplicate aici in pasi scurti; apelul sau sincron ar parcurge
	# intregul index intr-un singur pas al generatorului, inainte ca planificatorul sa poata ceda firul.
	standard = {g: v for g, v in sel.items() if g in X.GRUPURI}
	conditii = lista.index.conditii(standard) if standard else ()
	inceput, rest = [], []
	acum_inceput = acum_rest = -1
	for poz, r in enumerate(lista.randuri):
		if poz % UNITATE == UNITATE - 1:
			yield
		if r.marcaj:
			continue
		if lista.tip == "radio" and not _trece_radio(lista, r.canal, sel):
			continue
		if conditii and (r.canal is None or not all(lista.index.masca(r.canal, i, fel) & m for i, m, fel in conditii)):
			continue
		if q:
			if q in r.cheie_nume:
				unde = inceput if r.cheie_nume.startswith(q) else rest
			else:
				# posturile DAB+ / DVB-T2 din satelit se gasesc si dupa fel („DAB+”, „DVB-T2”) si dupa ansamblu, ca pe
				# televizor (HdsIndexCanale.Canal.rang)
				alte = getattr(r.canal, "alte", None) if r.canal is not None else None
				if not alte or not r.canal.se_potriveste(q):
					continue
				unde = inceput if [a for a in alte if a.startswith(q)] else rest
		else:
			unde = inceput
		if cheie_acum and r.k == cheie_acum:
			if unde is inceput and acum_inceput < 0:
				acum_inceput = len(inceput)
			elif unde is rest and acum_rest < 0:
				acum_rest = len(rest)
		unde.append(r)
	gasite = inceput + rest
	if acum_inceput >= 0:
		acum_poz = acum_inceput
	elif acum_rest >= 0:
		acum_poz = len(inceput) + acum_rest
	else:
		acum_poz = -1
	rez = gasite, len(gasite), acum_poz
	lista.cautari[cheie] = rez
	while len(lista.cautari) > 8:
		del lista.cautari[next(iter(lista.cautari))]
	return rez


# ---------------------------------------------------------------- „Toate canalele” pe grupe, ca lista de pe televizor
# Fara text si fara filtre, „Toate canalele” se arata ca lista „Sateliți” de pe televizor (Screens/ChannelSelection.py,
# hdsUmpleSateliti): un rand-antet pe loc (cablul, terestrul, apoi satelitii de la vest la est), deschis sau inchis, cu
# numarul de canale; dupa ele posturile DVB-T2 / DAB+ din satelit (pe televizor: dosarele lor, dupa sateliti) si, la
# urma, ce nu are loc (fluxurile de internet). Posturile unui loc adaugat de o extensie (Components/HdsLocuriLista.py) au grupa lor,
# dupa cablu si terestru, ca randul lor de pe televizor. Cererea grupe=1 da antetele; grupa=<cheie> da randurile unei grupe, pe
# pagini. Toate grupele pornesc inchise; butonul canalului curent cere direct pagina lui.
GRUPA_ALTE = "alte"
GRUPA_ONLINE = "online"


def cheie_grupa(c):
	"""Grupa unui canal din indexul cautarii: locul lui ("cablu", "terestru" sau pozitia satelitului, ca text),
	"dab" / "t2" pentru posturile din satelit ale releelor, GRUPA_ONLINE pentru posturile unui loc adaugat de o extensie, GRUPA_ALTE pentru
	restul."""
	if c is None:
		return GRUPA_ALTE
	tip = getattr(c, "tip", None)
	if tip in ("dab", "t2"):
		return tip
	if tip == "online":
		return _grupa_loc(c)
	if tip in ("internet", "iptv"):
		return GRUPA_ONLINE
	poz = getattr(c, "poz", None)
	if poz is None or poz == "":
		return GRUPA_ALTE
	return str(poz)


def ordine_grupa(cheie, X):
	"""Locul grupei in pagina: cablul, terestrul, locurile adaugate de extensii, satelitii de la vest la est (ca pe televizor), DVB-T2, DAB+,
	restul."""
	if cheie == X.POZ_CABLU:
		return (0, 0)
	if cheie == X.POZ_TERESTRU:
		return (1, 0)
	if cheie == GRUPA_ONLINE:
		return (1, 1)
	if str(cheie).startswith(GRUPA_ONLINE + ":"):
		return (1, 2)
	if cheie == "t2":
		return (3, 0)
	if cheie == "dab":
		return (4, 0)
	try:
		poz = int(cheie)
	except (TypeError, ValueError):
		return (5, 0)
	return (2, poz - 3600 if poz > 1800 else poz)


def nume_grupa(cheie, c, X):
	if cheie in ("dab", "t2"):
		return X.nume_buchet_flux(cheie)
	if cheie == GRUPA_ALTE or c is None:
		return _t("Alte canale")
	if cheie == GRUPA_ONLINE or str(cheie).startswith(GRUPA_ONLINE + ":"):
		return _nume_loc(c)
	return X.text_pozitie(c.poz) or cheie


def _loc(c):
	"""Locul adaugat de o extensie caruia ii apartine un post, sau None."""
	try:
		from Components import HdsLocuriLista as L
		return L.locCanal(getattr(c, "ref", ""))
	except Exception as e:
		_jurnal("locul canalului: %s" % type(e).__name__)
		return None


def _nume_loc(c):
	"""Numele locului unui post, ca randul lui din lista de pe televizor; registrul il tine in limba interfetei."""
	d = _loc(c)
	return d["nume"] if d else "Online"


def _eticheta_loc(c):
	"""Sursa unui post al unui loc, ca eticheta din dreapta randului de pe televizor (Online, DAB+ USB)."""
	d = _loc(c)
	return d.get("eticheta") or "Online" if d else "Online"


def _grupa_loc(c):
	"""Grupa din pagina: fiecare loc are grupa lui, ca randul lui de pe televizor; Radio online ramane pe cheia veche."""
	d = _loc(c)
	return GRUPA_ONLINE if d is None or d.get("id") == "radioonline" else "%s:%s" % (GRUPA_ONLINE, d["id"])


class VedereGrupe(list):
	"""Grupele si hartile lor apartin aceleiasi publicari complete."""

	def __init__(self, randuri, semn, poz, parinti, parinte, nume):
		super().__init__(randuri)
		self.semn_om = semn
		self.versiune = _versiune_om(semn)
		self.poz_grupe = poz
		self.parinti_grupe = parinti
		self.parinte_grupa = parinte
		self.nume_grupe = nume


def _versiune_om(semn):
	"""Semn opac pentru pagina, fara nume de fisiere sau datele canalelor."""
	return hashlib.sha256(repr(semn).encode("utf-8")).hexdigest()


def gen_grupe(lista, X):
	"""Grupele listei (numai „Toate canalele”), facute o data pe lista: [(cheie, nume, [randuri])], in ordinea paginii."""
	semn_om = _semn_om()
	if lista.grupe is not None and getattr(lista, "semn_om", None) == semn_om:
		return lista.grupe
	return (yield from gen_unul_pe_fel(("grupe", id(lista)), lambda: _gen_grupe(lista, X)))


def _semn_om():
	"""Semnul vederii complete din fundal, fara citiri pe firul paginii."""
	try:
		from Components import HdsIptvSurse as I
		return I.semnaturaOm()
	except Exception:
		return None


def _harta_om():
	"""{calea decodata: (fisier, numele buchetului)} pentru canalele din buchetele de internet ale omului, aratate pe televizor sub
	"IPTV" in fila Sateliti (Components/HdsIptvSurse.harteOm); {} fara ele sau la orice eroare."""
	try:
		from Components import HdsIptvSurse as I
		return I.harteOm()
	except Exception as e:
		_jurnal("buchetele de internet ale omului: %s" % type(e).__name__)
		return {}


def _cale_ref(ref):
	"""Calea decodata a unei referinte scrise ca text ("" fara cale)."""
	parti = (ref or "").split(":")
	if len(parti) < 11 or not parti[10]:
		return ""
	try:
		from urllib.parse import unquote
		return unquote(parti[10])
	except Exception:
		return parti[10]


def _gen_grupe(lista, X):
	# Pregatirea ramane privata pana la ultima instructiune, inclusiv dupa o intrerupere.
	semn_om = _semn_om()
	om = _harta_om()
	parinti_grupe = {}
	poz_grupe = {}
	pe_cheie = {}
	primul = {}
	online = {}
	for i, (fisier, identitate, furnizor, nume) in enumerate(getattr(lista.index, "grupe_online", ())):
		if i % UNITATE == UNITATE - 1:
			yield
		p = "p-" + hashlib.sha256(identitate.encode("utf-8")).hexdigest()[:24]
		k = "g-" + hashlib.sha256(fisier.encode("utf-8")).hexdigest()[:24]
		online[fisier] = (k, curat(nume), p)
		parinti_grupe.setdefault(p, {"g": p, "nume": curat(furnizor), "n": 0})
	parinte_grupa = {}
	nume_grupe = {}
	apartenente = {}
	for fisier, refs in getattr(lista.index, "grupe_online_canale", {}).items():
		meta = online.get(fisier)
		if meta is not None:
			for i, ref in enumerate(refs):
				if i % UNITATE == UNITATE - 1:
					yield
				apartenente.setdefault(ref, []).append(meta)
	for i, r in enumerate(lista.randuri):
		if i % UNITATE == UNITATE - 1:
			yield
		if r.marcaj or r.ref in lista.ascunse:
			continue
		c = r.canal
		meta = online.get(getattr(c, "buchet", None))
		metadate = apartenente.get(r.k, [meta] if meta is not None else ())
		if metadate:
			for j, (k, nume, p) in enumerate(metadate):
				if j % UNITATE == UNITATE - 1:
					yield
				parinte_grupa[k] = p
				nume_grupe[k] = nume
				parinti_grupe[p]["n"] += 1
				randuri = pe_cheie.setdefault(k, [])
				poz_grupe.setdefault(r.k, (k, len(randuri)))
				randuri.append(r)
				primul.setdefault(k, c)
			continue
		else:
			k = cheie_grupa(c)
			if getattr(c, "tip", None) == "iptv":
				# O lista veche fara metadate ramane online; numele grupei este cel din buchet.
				k = "g-" + hashlib.sha256((c.buchet or c.ansamblu or "iptv").encode("utf-8")).hexdigest()[:24]
				nume_grupe[k] = curat(c.ansamblu) or _t("Online")
			elif om and k in (GRUPA_ALTE, GRUPA_ONLINE):
				# un canal din buchetele de internet ale omului: grupa cu numele buchetului, ca pe televizor sub "IPTV"
				b = om.get(_cale_ref(r.ref))
				if b is not None:
					k = "b-" + hashlib.sha256(b[0].encode("utf-8")).hexdigest()[:24]
					nume_grupe[k] = curat(b[1]) or b[0]
		randuri = pe_cheie.setdefault(k, [])
		poz_grupe.setdefault(r.k, (k, len(randuri)))
		randuri.append(r)
		primul.setdefault(k, r.canal)
	# In grupele existente se pastreaza inclusiv ordinea si repetarile din buchetul receptorului.
	for fisier, refs in getattr(lista.index, "grupe_online_canale", {}).items():
		meta = online.get(fisier)
		if meta is None or meta[0] not in pe_cheie:
			continue
		k = meta[0]
		randuri, vazute = [], set()
		for i, ref in enumerate(refs):
			if i % UNITATE == UNITATE - 1:
				yield
			r = lista.dupa_cheie.get(ref)
			if r is not None:
				if r.k not in vazute and poz_grupe.get(r.k, (None,))[0] == k:
					poz_grupe[r.k] = (k, len(randuri))
				vazute.add(r.k)
				randuri.append(r)
		pe_cheie[k] = randuri
	ordine_online = {m[0]: i for i, m in enumerate(online.values())}
	def ordine(k):
		return (1, 1, ordine_online[k]) if k in ordine_online else ordine_grupa(k, X)
	grupe = VedereGrupe([(k, nume_grupe.get(k) or nume_grupa(k, primul[k], X), pe_cheie[k])
		for k in sorted(pe_cheie, key=ordine)], semn_om, poz_grupe, parinti_grupe, parinte_grupa, nume_grupe)
	# Aliasurile vechi raman pentru cititorii sincroni. Cererile pastreaza obiectul grupe.
	lista.poz_grupe, lista.parinti_grupe = poz_grupe, parinti_grupe
	lista.parinte_grupa, lista.nume_grupe = parinte_grupa, nume_grupe
	lista.semn_om = semn_om
	lista.grupe = grupe
	return grupe


def filtreaza(lista, text, sel, X):
	"""Randurile care se potrivesc (gen_filtreaza), fara pauze."""
	return ruleaza_tot(gen_filtreaza(lista, text, sel, X))[0]


# ---------------------------------------------------------------- cererile

def argumente(request):
	"""Argumentele cererii ca text: {cheie: text}, fara token."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie == "token":
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def _tip(argumente_):
	tip = argumente_.get("fila") or "tv"
	return tip if tip in TIPURI else None


def _intreg(text, implicit, minim, maxim):
	try:
		return max(minim, min(maxim, int(text)))
	except (TypeError, ValueError):
		return implicit


def _ora(t):
	try:
		from Tools.HdsFormatOra import textOra
		return textOra("%H:%M", time.localtime(int(t)))
	except (TypeError, ValueError, OverflowError, OSError):
		return ""


def _dinMemorieEpg(titlu):
	"""titlul tradus de traducerea ghidului, numai din memorie (nicio cerere noua), sau titlul"""
	try:
		from Components import HdsTraducereEpg
		return curat(HdsTraducereEpg.dinMemorie("titlu", titlu), MAX_TITLU) or titlu
	except Exception:
		return titlu


def _emisiune(tupla):
	"""(R, I, B, D, T) din lookupEvent -> {"t", "i", "d", "o"} sau None."""
	if not tupla or len(tupla) < 5 or tupla[2] is None or tupla[3] is None:
		return None
	titlu = curat(tupla[4], MAX_TITLU)
	if not titlu:
		return None
	return {"t": _dinMemorieEpg(titlu), "i": int(tupla[2]), "d": int(tupla[3]), "o": _ora(tupla[2])}


def _acum(M):
	"""Canalul de pe televizor: cheia lui (ca randurile) si numele."""
	ref = None
	try:
		ref = M.ref_acum()
	except Exception as e:
		_jurnal("canalul de acum: %s" % type(e).__name__)
	if not ref:
		return {"ref": None, "cheie": None, "nume": ""}
	try:
		nume = curat(M.nume_serviciu(ref))
	except Exception:
		nume = ""
	return {"ref": ref_publica(ref), "cheie": cheie_publica(ref, M.X.cheie_din_ref(ref) or ref), "nume": nume}


def _transmise(M):
	"""Cheile (ca ale randurilor) canalelor transmise acum in retea, spre un browser sau un player extern
	(Components/HdsTransmisie.py, Manager.transmise: aceleasi inregistrari care cedeaza la zap, deci acelasi semn ca
	in lista de pe televizor). [] cand nu se poate afla."""
	try:
		from Components import HdsTransmisie
		refs = HdsTransmisie.manager().transmise()
	except Exception:
		return []
	rez = set()
	for r in refs:
		try:
			rez.add(cheie_publica(r, M.X.cheie_din_ref(r) or r))
		except Exception:
			rez.add(ref_publica(r))
	return sorted(rez)


def _cautaSigle(cai):
	"""Pe fir: siglele dupa referinta sau nume; prima cale castiga, apoi PNG inainte de JPEG."""
	gasite = {}
	for d in cai:
		try:
			nume = os.listdir(d)
		except OSError:
			continue
		for n in sorted(nume, key=lambda n: not n.endswith(".png")):
			if n.endswith((".png", ".jpg")) and _NUME_SIGLA.match(n[:-4]) and n[:-4] not in gasite:
				gasite[n[:-4]] = os.path.join(d, n)
	return gasite


def _generatie_sigle(M):
	"""Uita indexul si octetii dupa montarea sau scoaterea unui disc; fara I/O aici."""
	functie = getattr(M, "generatie_sigle", None)
	generatie = functie() if functie is not None else 0
	if generatie != _MEMORIE["sigle_generatie"]:
		_MEMORIE.update({"sigle": None, "sigle_ora": 0.0, "sigle_octeti": {}, "sigle_generatie": generatie})
	return generatie


def porneste_cautarea_siglelor(M):
	"""Cauta siglele pe disc pe firul „cautare”, cel mult o cautare deodata. O cautare cazuta sau peste termen lasa
	siglele de dinainte (sau niciuna); se reincearca dupa VIATA_SIGLE_S."""
	generatie = _generatie_sigle(M)
	if _MEMORIE["sigle_in_curs"]:
		return
	_MEMORIE["sigle_in_curs"] = True
	_MEMORIE["sigle_pornit"] = time.monotonic()

	def gata(rezultat, eroare):
		_MEMORIE["sigle_in_curs"] = False
		if generatie != _generatie_sigle(M):
			return
		if eroare is not None:
			_jurnal("cautarea siglelor: %s" % type(eroare).__name__)
			rezultat = _MEMORIE["sigle"]
		else:
			_MEMORIE["sigle_octeti"] = {}
		_MEMORIE["sigle"] = rezultat or {}
		_MEMORIE["sigle_ora"] = M.acum()

	M.in_fir(lambda: _cautaSigle(M.cai_sigle()), gata, fel="cautare", termen_s=TERMEN_CAUTARE_S)


def gen_sigle(M):
	"""Siglele stiute. Se asteapta numai prima cautare, cel mult ASTEAPTA_SIGLE_S de la pornirea ei; dupa aceea cererile
	merg fara sigle pana vine rezultatul (o montare moarta nu mai intarzie fiecare cerere). O reimprospatare dupa
	VIATA_SIGLE_S nu se asteapta: raman siglele de dinainte."""
	_generatie_sigle(M)
	if _MEMORIE["sigle"] is None or M.acum() - _MEMORIE["sigle_ora"] >= VIATA_SIGLE_S:
		porneste_cautarea_siglelor(M)
	while (_MEMORIE["sigle"] is None and _MEMORIE["sigle_in_curs"]
			and time.monotonic() - _MEMORIE["sigle_pornit"] < ASTEAPTA_SIGLE_S):
		yield 50
		_generatie_sigle(M)
		if _MEMORIE["sigle"] is None and not _MEMORIE["sigle_in_curs"]:
			porneste_cautarea_siglelor(M)
	return _MEMORIE["sigle"] or {}


LA_FIR = object()


def cere_sigla(M, nume, dupa):
	"""Octetii siglei `nume` (una gasita de cautare). -> octetii pe loc (din memorie), None (necunoscuta), sau LA_FIR:
	citirea merge pe firul "citire" si raspunsul vine prin dupa(octeti sau None), pe firul enigma2."""
	generatie = _generatie_sigle(M)
	sigle = _MEMORIE["sigle"] or {}
	if not _NUME_SIGLA.match(nume or "") or nume not in sigle:
		return None
	octeti = _MEMORIE["sigle_octeti"].get(nume)
	if octeti is not None:
		return octeti
	cale = sigle[nume]

	def citeste():
		with open(cale, "rb") as f:
			return f.read(MAX_SIGLA + 1)

	def gata(rezultat, eroare):
		if (generatie != _generatie_sigle(M) or sigle is not _MEMORIE["sigle"]
				or eroare is not None or not rezultat or len(rezultat) > MAX_SIGLA):
			dupa(None)
			return
		memorie = _MEMORIE["sigle_octeti"]
		if len(memorie) >= MAX_SIGLE_MEMORIE:
			memorie.pop(next(iter(memorie)))
		memorie[nume] = rezultat
		dupa(rezultat)

	M.in_fir(citeste, gata, fel="citire", termen_s=TERMEN_CITIRE_S)
	return LA_FIR


def _mesajReparatieBuchete():
	try:
		from Components import HdsReparaBuchete
		return HdsReparaBuchete.mesaj_web()
	except ImportError:
		return ""


def gen_buchete_raspuns(argumente_, M=None):
	"""GET /api/channels-bouquets -> (cod, corp)."""
	M = _m(M)
	tip = _tip(argumente_)
	if tip is None:
		return 400, {"result": False, "message": _t("Fila se alege cu tv sau radio.")}
	buchete = yield from gen_buchete(M, tip)
	index = yield from gen_index(M)
	harta, numar = yield from gen_canale_index(index)
	toate = numar[tip]
	acum = _acum(M)
	# satelitul canalului de pe televizor (valoarea lui din grupa "poz" a filtrelor): pagina deschide "Toate canalele" pe
	# el, ca prima pagina sa vina repede, iar restul listei se cere in fundal
	c_acum = harta.get(acum["cheie"]) if acum["cheie"] else None
	poz_acum = getattr(c_acum, "poz", None) if c_acum is not None and bool(c_acum.radio) == (tip == "radio") else None
	ales = None
	try:
		pe_tv = M.lista_tv(tip)
	except Exception as e:
		_jurnal("lista de pe televizor: %s" % type(e).__name__)
		pe_tv = None
	if pe_tv:
		fisier = fisier_buchet(pe_tv)
		for b in buchete:
			if fisier and fisier_buchet(b["ref"]) == fisier:
				ales = b["id"]
				break
		if ales is None and pe_tv.startswith(M.tipuri_servicii(tip) + " ORDER BY name"):
			ales = TOATE       # lista „Toate” de pe televizor (ChannelSelection.showAllServices)
	if ales is None and acum["cheie"]:
		X = M.X
		for b in buchete:
			for j, x in enumerate(b["intrari"]):
				if j % UNITATE == UNITATE - 1:
					yield
				if not x[3] and (X.cheie_din_ref(x[0]) or x[0]) == acum["cheie"]:
					ales = b["id"]
					break
			if ales is not None:
				break
			yield
	if ales is None:
		# canalul de pe televizor nu e in niciun buchet: lista intreaga, prima din pagina (ordineWeb)
		ales = TOATE
	lista = ordineWeb([{"id": b["id"], "nume": b["nume"], "numar": b["numar"]} for b in buchete], toate)
	if tip == "radio":
		numere = {k: 0 for k in RADIO_LISTE}
		for i, c in enumerate(index.canale):
			if i % UNITATE == UNITATE - 1:
				yield
			k = "radio_" + sursa_radio(c)
			if c.radio and k in numere:
				numere[k] += 1
		virtuale = [{"id": k, "nume": _nume_lista_radio(k), "numar": n} for k, n in numere.items() if n]
		lista = lista[:1] + virtuale + lista[1:]
		lista = [b for b in lista if b["numar"] > 0]
	return 200, {"result": True, "tip": tip, "buchete": lista, "ales": ales, "multibuchet": bool(M.multibuchet()),
		"poz_acum": str(poz_acum) if poz_acum not in (None, "") else None,
		"reparatie_buchete": _mesajReparatieBuchete()}


# ordinea listelor in caseta de alegere a paginii: DVB-T2 din satelit dupa canalele obisnuite, fiindca
# se folosesc mai rar; Favorite la urma; la fel la radio:
# "Toate canalele", buchetele omului, posturile din satelit ale releelor (DVB-T2, DAB+), Favorite. Numai ordinea din
# pagina: bouquets.tv / bouquets.radio raman neatinse, deci numerele telecomenzii de pe televizor nu se schimba.
BUCHETE_RELEE = ("userbouquet.hds_t2.tv", "userbouquet.hds_abertis.tv", "userbouquet.hds_dab.radio")


def ordineWeb(buchete, toate):
	def loc(b):
		if b["id"] in BUCHETE_RELEE:
			return 2
		if b["id"].startswith("userbouquet.favourites."):
			return 3
		return 1
	return [{"id": TOATE, "nume": _t("Toate canalele"), "numar": toate}] + sorted(buchete, key=loc)


def _cheiFavorite(M, tip):
	"""Cheile canalelor din Favorite-le filei; fara ele (o eroare) niciun rand nu are steluta plina."""
	try:
		return M.chei_favorite(tip)
	except Exception as e:
		_jurnal("Favorite: %s" % type(e).__name__)
		return set()


def _semne(c, X):
	"""Semnele randului (rezolutia, accesul, sursa dupa setare, felul, ansamblul), ca text; "" pentru un rand fara
	canal in index."""
	if c is None:
		return ""
	fel = X.ETICHETA_TIP.get(c.tip, "") if c.tip not in ("tv", "radio") else ""
	# la posturile DAB+ / DVB-T2 din satelit si ansamblul (numele marcajului din buchet), ca in cautarea de pe TV
	sursa = _sursa(c) if sursa_pornita() else ""
	if _modSursaPictograme() and getattr(c, "tip", None) in ("tv", "radio"):
		sursa = ""
	if sursa == fel:
		fel = ""
	return " · ".join(curat(x) for x in ("" if c.radio else c.rez_eticheta, c.eticheta_acces(), sursa, fel, getattr(c, "ansamblu", "")) if x)


def _transponder_rand(c, X):
	"""Pozitia si transponderul canalului (de pilda 19,2°E · 11538 H, Cablu · 346 MHz), din indexul canalelor (lamedb),
	fara nicio citire in plus; perechea randului de sub lista de pe televizor (LCF 0.7.5, sursa hdsTpAles). "" pentru
	randurile fara canal in index (internet, marcaje) sau fara transponder."""
	if c is None or not getattr(c, "tp", ""):
		return ""
	try:
		poz = X.text_pozitie(c.poz) if c.poz is not None else ""
	except Exception:
		poz = ""
	return curat(" · ".join(x for x in (poz, c.tp) if x))


def _cheiReleu(M):
	"""(functia cheii, cheile) din lista Stream Relay, sau None (o eroare: randurile fara butonul SR)."""
	try:
		return M.chei_stream_relay()
	except Exception as e:
		_jurnal("Stream Relay: %s" % type(e).__name__)
		return None


def _sigla_rand(r, sigle):
	"""Aceeasi ordine ca pe televizor, cautata numai in indexul din memorie."""
	if not sigle:
		return None
	try:
		from Tools.PiconResolver import nume_sigle, nume_cautate_canal
	except ImportError:
		candidate = (r.sigla,)  # Fara motorul de afisare ramane referinta exacta.
	else:
		candidate = tuple(nume_sigle(r.ref)) + tuple(nume_cautate_canal(r.nume))
	return next((nume for nume in candidate if nume in sigle), None)


def _rand_json(r, sigle, X, favorite=None, deosebire="", releu=None, variante=None):
	if r.marcaj:
		return {"m": 1, "nume": r.nume}
	d = {"k": r.pub if r.pub != r.ref else r.k, "ref": r.pub, "nume": r.nume}
	if favorite and r.k in favorite:
		d["f"] = 1
	if releu is not None:
		# Stream Relay (0.7.0): "srp" = canalul poate intra (DVB), "sr" = trece prin releu (din lista sau singur, 0.7.4)
		k_releu = releu[0](r.ref)
		if k_releu:
			d["srp"] = 1
			if k_releu in releu[1]:
				d["sr"] = 1
	if r.n is not None:
		d["n"] = r.n
	if r.epg:
		d["e"] = r.epg
	sigla = _sigla_rand(r, sigle)
	if sigla:
		d["s"] = sigla
	if _modSursaPictograme() and sursa_pornita():
		sursa = _sursaPictograma(r.canal)
		if sursa:
			d["sursa_icon"] = sursa
			d["sursa_text"] = _t({"satelit": "Satelit", "cablu": "Cablu", "terestru": "Terestru"}[sursa])
	semne = _semne(r.canal, X)
	if semne:
		d["semne"] = semne
	if deosebire:
		d["d"] = curat(deosebire)
	tp = _transponder_rand(r.canal, X)
	if tp:
		d["tp"] = tp
		# 0.7.7 (SRF, tfrc LinuxSat 164118 #970941): si referinta canalului (din care se fac numele siglelor), ca randul
		# de sub lista de pe televizor; in 0.7.5 (LCS) era SID-ul. Camp separat, ca pagina s-o puna pe randul ei
		rf = _referinta_rand(r.ref)
		if rf:
			d["rf"] = rf
			d["pf"] = _t("Picon filename: %s") % (rf.rstrip(":").replace(":", "_") + ".png")
	if _e_pornire(r.ref):
		d["pn"] = 1
	dvbi = _eticheta_dvbi(r.ref)
	if dvbi:
		d["dvbi"] = dvbi
	iptv = eticheta_iptv(r.ref)
	if iptv:
		d["iptv"], d["iptv_rau"] = iptv
	if variante:
		d["v"] = variante
	return d


def N_(text):
	"""Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect: textele se traduc la folosire, cu _t."""
	return text


_ETICHETE_DVBI = {"oprit_tara": N_("oprit în țara ta"), "adresa_moarta": N_("adresă moartă"), "nu_raspunde": N_("nu "
	"răspunde"), "drm": N_("protejat (DRM)")}


_IPTV_DATE = [0.0, None]
VIATA_IPTV_S = 2.0


def _date_iptv():
	"""(HdsIptvSurse, HdsIptv4K, semnele, porniri sau None, rezultatele 4K) citite o data la VIATA_IPTV_S (lista are mii de randuri)."""
	acum = time.monotonic()
	if _IPTV_DATE[1] is not None and acum - _IPTV_DATE[0] < VIATA_IPTV_S:
		return _IPTV_DATE[1]
	try:
		from Components import HdsIptvSurse as I
		from Components import HdsIptv4K as K
		date = (I, K, I.nefunctionale(), I.porniri() if I.optiune("timp_pornire") else None, K.rezultate())
	except Exception:
		date = (None, None, {}, None, {})
	_IPTV_DATE[0], _IPTV_DATE[1] = acum, date
	return date


def eticheta_iptv(ref):
	"""(text, rau) pentru un canal de internet al imaginii, ca in lista de pe televizor (Components/ServiceList.py): „n-a pornit:
	<motivul>” (rau = 1) pana porneste din nou; altfel ce trimite canalul „4K” verificat si timpul mediu de pornire. None altfel."""
	if not ref or not ref.startswith("4097:") or "8897" not in ref:   # numai canalele releului local (HdsIptvSurse.PORT)
		return None
	I, K, semne, porniri, rez4k = _date_iptv()
	if I is None:
		return None
	sid, cheie = I.desparteCale(ref)
	if sid is None:
		return None
	k = "%s/%s" % (sid, cheie)
	if k in semne:
		motiv, codec = I.motivNefunctional(ref)
		text = (_t("n-a pornit: %s") % _t(I.MOTIVE[motiv])) if motiv else _t("IPTV: n-a pornit")
		return (text + (" (%s)" % codec if codec else ""), 1)
	parti = []
	if rez4k and k in rez4k:
		e = K.eticheta4k(rez4k[k])
		if e:
			parti.append(e)
	if porniri and k in porniri:
		tp = I.timpPornire(ref)
		if tp is not None:
			parti.append(_t("~%s s") % ("%.1f" % tp).replace(".", ","))
	return (" · ".join(parti), 0) if parti else None


def _eticheta_dvbi(ref):
	"""Eticheta DVB-I a randului, ca in lista de pe televizor (Components/ServiceList.hdsEticheteDvbI):
	"DVB-I" la canalul de satelit care are si varianta de internet; la canalul DVB-I, starea incercarii din casa cand nu
	merge. "" altfel."""
	if not ref:
		return ""
	try:
		from Components import HdsDvbIDate as DD
	except Exception:
		return ""
	if DD.legaturaRef(ref) is not None:
		return "DVB-I"
	url = DD.urlDinRef(ref)
	if url and DD.canalUrl(url) is not None:
		# DVI2: oprit pentru tara, cu tara listei cand se stie, ca in lista de pe televizor
		st, cod_http, _ora = DD.stareUrl(url)
		if DD.accesRefuzat(url, cod_http):
			return _t(DD.T_ACCES_REFUZAT)
		tara = DD.doarIn(url, stare=st, cod=cod_http) if st == "oprit_tara" and hasattr(DD, "doarIn") else ""
		if tara:
			return _t(DD.T_DOAR_IN) % tara
		return _t(_ETICHETE_DVBI.get(st, ""))
	return ""


def gen_deosebiri(randuri, X, lista=None):
	"""Ce deosebeste randurile care arata la fel (acelasi nume si aceleasi semne; pozitia nu se vede in rand, deci intra
	printre deosebiri): HdsIndexCanale.deosebiri_treptat pe toate randurile gasite, in pasi de UNITATE. -> {id(rand):
	text}."""
	f = getattr(X, "deosebiri_treptat", None)
	if f is None:
		return {}
	cheie = (id(randuri), sursa_pornita(), _modSursaPictograme(), lista.index.masurari_marcaj[1], lista.index.piste_aplicate) if lista else None
	if lista is not None and cheie in lista.deosebiri:
		return lista.deosebiri[cheie][1]

	def fa():
		rez = yield from f(randuri, nume=lambda r: r.cheie_nume, vizibil=lambda r: (r.nume, _semne(r.canal, X)),
			canal=lambda r: None if r.marcaj else r.canal, pas=UNITATE)
		if lista is not None:
			lista.deosebiri[cheie] = (randuri, rez)
			while len(lista.deosebiri) > 8:
				del lista.deosebiri[next(iter(lista.deosebiri))]
		return rez

	return (yield from gen_unul_pe_fel(("deosebiri", id(lista), id(randuri), cheie), fa))


def gen_lista_raspuns(argumente_, M=None):
	"""GET /api/channels-list -> (cod, corp)."""
	M = _m(M)
	X = M.X
	tip = _tip(argumente_)
	if tip is None:
		return 400, {"result": False, "message": _t("Fila se alege cu tv sau radio.")}
	id_ = argumente_.get("buchet") or TOATE
	if X.normalizeaza((argumente_.get("text") or "")[:MAX_TEXT]):
		id_ = TOATE
	if id_ != TOATE and not _ID_BUCHET.match(id_):
		return 400, {"result": False, "message": _t("Lista aleasă nu există pe receptor."), "camp": "buchet"}
	de_la = _intreg(argumente_.get("de_la"), 0, 0, 1000000)
	grupa = argumente_.get("grupa") or None
	cate = _intreg(argumente_.get("cate"), IMPLICIT_PAGINA, 1, MAX_PAGINA_GRUPA if grupa else MAX_PAGINA)
	# prima pagina: lista proaspata (cel mult VIATA_LISTA_S); paginile urmatoare si randurile unei grupe: aceeasi lista
	# cat timp fisierele nu s-au schimbat, oricat de veche (derularea si deschiderea grupelor nu refac lista)
	lista = yield from gen_lista(M, tip, id_, VIATA_LISTA_S if de_la == 0 and not grupa else None)
	if lista is None:
		return 404, {"result": False, "message": _t("Lista aleasă nu există pe receptor. Reîncarcă pagina."),
			"camp": "buchet"}
	grupuri = yield from gen_numarare(M, lista)
	text = (argumente_.get("text") or "")[:MAX_TEXT]
	sel = selectie(argumente_, grupuri)
	acum = _acum(M)
	r_acum = lista.dupa_public.get(acum["ref"])
	cheie_acum = r_acum.k if r_acum is not None else acum["cheie"]
	pe_grupe = lista.id == TOATE and not X.normalizeaza(text) and not sel
	if pe_grupe and argumente_.get("grupe") == "1":
		return 200, (yield from gen_antete(M, X, lista, tip, acum, grupuri, sel))
	# Antetele nu au sigle si vin fara cautarea lor. Numai prima pagina de randuri asteapta cautarea initiala,
	# pe fir separat si cel mult ASTEAPTA_SIGLE_S; urmatoarele pagini refolosesc rezultatul.
	sigle = (yield from gen_sigle(M)) if sigle_pornite() else {}
	if de_la == 0 and not grupa:
		# numerele din pagina: cate canale ar ramane cu fiecare optiune bifata, tinand cont de celelalte grupe alese
		grupuri = yield from gen_fatete(M, lista, grupuri, sel, text, X)
	if grupa is not None:
		if not pe_grupe:
			return 400, {"result": False, "message": _t("Grupele sunt numai în Toate canalele, fără căutare și fără filtre."),
				"camp": "grupa"}
		grupe = yield from gen_grupe(lista, X)
		gasite = next((randuri for k, _n, randuri in grupe if k == grupa), [])
		canale = len(gasite)
		# canalul de pe televizor ascuns ca varianta: cursorul pe randul aratat in locul lui
		loc = grupe.poz_grupe.get(lista.arata_k.get(cheie_acum, cheie_acum))
		acum_poz = loc[1] if loc is not None and loc[0] == grupa else -1
	elif pe_grupe and lista.ascunse:
		# lista plata a paginii, fara text si fara filtre: o singura varianta a fiecarui canal, ca pe grupe (playlisturile
		# si aparatele iau lista intreaga, prin gen_filtreaza)
		gasite = unice(lista)
		canale = lista.canale - len(lista.ascunse)
		k_acum = lista.arata_k.get(cheie_acum, cheie_acum)
		acum_poz = next((i for i, r in enumerate(gasite) if k_acum and r.k == k_acum), -1)
	else:
		gasite, canale, acum_poz = yield from gen_filtreaza(lista, text, sel, X, cheie_acum)
	bucata = gasite[de_la:de_la + cate]
	favorite = _cheiFavorite(M, tip)
	releu = _cheiReleu(M)
	deosebiri = yield from gen_deosebiri(gasite, X, lista)
	randuri = []
	cu_variante = pe_grupe and bool(lista.variante)
	for i, r in enumerate(bucata):
		if i % UNITATE == UNITATE - 1:
			yield
		variante = lista.variante.get(r.ref) if cu_variante else None
		if variante:
			variante = [[ref_publica(x[0]), x[1]] for x in variante]
		randuri.append(_rand_json(r, sigle, X, favorite, deosebiri.get(id(r), ""), releu, variante))
	if canale == 0:
		text_gasite = _t("Niciun canal găsit")
	else:
		# un singur text cu plural (formele fiecarei limbi), nu numarul lipit de un cuvant tradus separat
		text_gasite = ngettext("%d canal găsit", "%d canale găsite", canale, X) % canale
	corp = {
		"result": True,
		"tip": tip,
		"buchet": lista.id,
		"nume": lista.nume,
		"total": len(gasite),
		"canale": canale,
		"numar": X.text_numar(canale),
		"gasite": text_gasite,
		"de_la": de_la,
		"randuri": randuri,
		"gata": de_la + len(bucata) >= len(gasite),
		"acum": acum,
		"acum_poz": acum_poz,
		"transmise": _transmise(M),
		"ora": int(M.acum()),
	}
	if grupa is not None:
		corp["grupa"] = grupa
		corp["versiune_grupe"] = grupe.versiune
		return 200, corp
	gol = fel_buchet_gol(M, lista) if de_la == 0 else None
	if gol is not None:
		# buchetul DAB+ / DVB-T2 din satelit gol: ce e, cum se umple si drumul spre cautare (pagina de scanare); buchetul
		# DVB-I gol: butonul cauta acum cele mai noi liste (POST /api/dvb-i-search), iar pentru o tara fara liste duce
		# la pagina DVB-I (alta tara)
		corp["gol_text"] = X.text_buchet_gol(gol, cuOk=False)
		corp["gol_legatura"] = "/scan/satelit/dab" if gol == "dab" else "/scan/satelit/dvbt2"
		if gol == "dvbi":
			corp["gol_legatura"] = "/dvb-i"
			if _dvbi_fara_liste(X):
				corp["gol_buton"] = _t("Alege altă țară")
			else:
				corp["gol_buton"] = _t("Caută acum")
				corp["gol_cauta"] = "/api/dvb-i-search"
	if de_la == 0:
		corp["grupuri"] = _grupuri_json(grupuri, sel, X)
		if lista.id != TOATE and X.normalizeaza(text):
			toate = yield from gen_lista(M, tip, TOATE)
			if toate is not None:
				_gasite, corp["in_toate"], _poz = yield from gen_filtreaza(toate, text, sel, X)
	return 200, corp


def _grupuri_json(grupuri, sel, X):
	return [{"g": g, "titlu": titlu, "piste": g in X.GRUPURI_PISTE,
		"optiuni": [{"v": str(v), "eticheta": e, "n": n, "ales": v in sel.get(g, ())} for v, e, n in optiuni]}
		for g, titlu, optiuni in grupuri]


def grupe_neprinse(chei):
	"""Cheile grupelor de satelit (pozitia ca text) aduse din alta lista pe care acest receptor n-a receptionat niciodata
	semnal (Components/HdsIstoricSemnal.aduse_fara_semnal), ca semnul de pe antetul din lista Sateliti de pe televizor
	(Screens/ChannelSelection.hds_text_antet). Pozitiile scanate aici sau cu originea nestiuta nu au semn."""
	try:
		from Components import HdsIstoricSemnal
	except Exception:
		return set()
	pozitii = {}
	for k in chei:
		try:
			pozitii[int(k)] = k
		except (TypeError, ValueError):
			continue
	return set(pozitii[p] for p in HdsIstoricSemnal.aduse_fara_semnal(list(pozitii)))


def _text_grupa(X, n, neprins):
	"""Numarul de canale al antetului, cu semnul pozitiei aduse din alta lista, fara semnal aici (acelasi text ca pe
	televizor)."""
	text = X.text_numar(n)
	return text + u" · " + _t("din altă listă, fără semnal aici") if neprins else text


def gen_numai_radio(M, X, grupe):
	"""Fila TV: pozitiile de satelit numai cu radio, ca randul lor din lista de pe televizor (Screens/ChannelSelection.py,
	hds_locuri_numai_radio): [{"g", "text", "n", "inainte_de": cheia grupei TV dinaintea careia sta sau None}]. Fila TV nu le
	are in grupe, deci altfel pozitia n-ar aparea nicaieri; clicul trece pe fila Radio."""
	index = yield from gen_index(M)
	tv = set(k for k, _nume, _randuri in grupe)
	numere, primul = {}, {}
	for i, c in enumerate(index.canale):
		if i % UNITATE == UNITATE - 1:
			yield
		if c.radio:
			k = cheie_grupa(c)
			if k.isdigit() and k not in tv:
				numere[k] = numere.get(k, 0) + 1
				primul.setdefault(k, c)
	rez = []
	for k in sorted(numere, key=lambda k: ordine_grupa(k, X)):
		urmatoarea = next((g for g, _nume, _randuri in grupe if ordine_grupa(g, X) > ordine_grupa(k, X)), None)
		rez.append({"g": k, "n": numere[k], "inainte_de": urmatoarea, "text": _t("%(loc)s · numai radio, %(numar)s") % {
			"loc": nume_grupa(k, primul[k], X), "numar": X.ngettext("%d post", "%d posturi", numere[k]) % numere[k]}})
	return rez


def gen_antete(M, X, lista, tip, acum, grupuri, sel):
	"""GET /api/channels-list cu grupe=1 („Toate canalele” fara text si fara filtre): antetele grupelor, cu numarul de
	canale, si grupa canalului de pe televizor (pagina o deschide pe ea)."""
	grupe = yield from gen_grupe(lista, X)
	numai_radio = (yield from gen_numai_radio(M, X, grupe)) if tip == "tv" else []
	neprinse = grupe_neprinse([k for k, _nume, _randuri in grupe])
	acum_grupa = None
	if acum["cheie"]:
		r = lista.dupa_public.get(acum["ref"]) or lista.dupa_cheie.get(acum["cheie"])
		if r is not None:
			# canalul de pe televizor ascuns ca varianta: grupa randului aratat in locul lui
			r = lista.dupa_cheie.get(lista.arata_k.get(r.k), r)
			acum_grupa = grupe.poz_grupe.get(r.k, (None, -1))[0]
	parinti = [dict(p, nt=X.text_numar(p["n"])) for p in grupe.parinti_grupe.values() if p["n"]]
	return {
		"result": True,
		"tip": tip,
		"buchet": lista.id,
		"nume": lista.nume,
		"total": lista.canale - len(lista.ascunse),
		"canale": lista.canale - len(lista.ascunse),
		"numar": X.text_numar(lista.canale - len(lista.ascunse)),
		"gasite": X.text_numar(lista.canale - len(lista.ascunse)),
		"de_la": 0,
		"randuri": [],
		"gata": True,
		"acum": acum,
		"acum_poz": -1,
		"acum_grupa": acum_grupa,
		"acum_grupa_poz": grupe.poz_grupe.get(r.k, (None, -1))[1] if acum_grupa else -1,
		"versiune_grupe": grupe.versiune,
		"parinti": parinti,
		"grupe": [{"g": k, "nume": nume, "n": len(randuri), "nt": _text_grupa(X, len(randuri), k in neprinse),
			"neprins": k in neprinse, "p": grupe.parinte_grupa.get(k)} for k, nume, randuri in grupe],
		"numai_radio": numai_radio,
		"grupuri": _grupuri_json(grupuri, sel, X),
		"ora": int(M.acum()),
	}


def _refCunoscut(ref):
	"""Referinta EPG apare intr-o lista data de server (cele din memorie)."""
	e = cheie_epg(_campuri(ref))
	if e is None:
		return False
	for _sem, _ora_, lista in _MEMORIE["liste"].values():
		if e in lista.refs_epg:
			return True
	return False


def epg(argumente_, M=None):
	"""GET /api/channels-epg -> (cod, corp): emisiunea de acum si urmatoarea, numai pentru canale din listele date de
	server; memorie VIATA_EPG_S, iar o emisiune terminata se cere din nou."""
	M = _m(M)
	cerute = []
	for r in (argumente_.get("refs") or "").split(","):
		r = r.strip()
		if r and r not in cerute:
			cerute.append(r)
	if not cerute:
		return 400, {"result": False, "message": _t("Nu s-a cerut niciun canal."), "camp": "refs"}
	if len(cerute) > MAX_EPG:
		return 400, {"result": False, "message": _t("Cel mult %d de canale pe cerere.") % MAX_EPG, "camp": "refs"}
	cerute = [r for r in cerute if _refCunoscut(r)]
	acum = M.acum()
	memorie = _MEMORIE["epg"]
	rez = {}
	lipsa = []
	for r in cerute:
		v = memorie.get(r)
		if v is not None and acum - v[0] < VIATA_EPG_S and (v[1] is None or v[1]["i"] + v[1]["d"] > acum):
			rez[r] = {"acum": v[1], "urm": v[2]}
		else:
			lipsa.append(r)
	if lipsa:
		perechi = {}
		try:
			for tupla in M.epg(lipsa):
				if tupla:
					perechi.setdefault(tupla[0], []).append(tupla)
		except Exception as e:
			_jurnal("EPG: %s" % type(e).__name__)
		for r in lipsa:
			doua = perechi.get(r, [])
			e_acum = _emisiune(doua[0]) if len(doua) > 0 else None
			e_urm = _emisiune(doua[1]) if len(doua) > 1 else None
			memorie[r] = (acum, e_acum, e_urm)
			rez[r] = {"acum": e_acum, "urm": e_urm}
		if len(memorie) > 5000:
			for k in [k for k, v in memorie.items() if acum - v[0] >= VIATA_EPG_S]:
				del memorie[k]
	return 200, {"result": True, "ora": int(acum), "epg": rez}


def stare_acum(M=None):
	"""GET /api/channels-now -> (cod, corp): canalul de pe televizor, emisiunea lui si standby-ul."""
	M = _m(M)
	a = _acum(M)
	emisiune = None
	r = ref_epg(a["ref"]) if a["ref"] else None
	if r:
		try:
			for tupla in M.epg([r]):
				emisiune = _emisiune(tupla)
				break
		except Exception as e:
			_jurnal("EPG acum: %s" % type(e).__name__)
	try:
		standby = bool(M.in_standby())
	except Exception:
		standby = False
	a.update({"result": True, "emisiune": emisiune, "standby": standby, "ora": int(M.acum()),
		"transmise": _transmise(M), "progres_colorat": progres_colorat(), "versiune_grupe": _versiune_om(_semn_om())})
	return 200, a


def stare_istoric():
	"""GET /api/channels-history -> (cod, corp): randurile ferestrei Canale recente (cel mai nou intai), aceleasi ca pe
	televizor (Components/HdsIstoricCanale.randuri); cheia e referinta canalului, pentru canale-istoric-porneste."""
	from Components import HdsIstoricCanale as I
	randuri = []
	for r in I.randuri():
		randuri.append({"cheie": r["cheie"], "nume": curat(r.get("nume") or u""), "emisiune": curat(r.get("emisiune") or u""),
			"acum": bool(r.get("acum"))})
	return 200, {"result": True, "randuri": randuri}


def porneste_istoric(argumente_):
	"""POST /api/channels-history-start?cheie= -> (cod, corp): canalul ales din istoric, ca un zap nou (alege)."""
	cheie = argumente_.get("cheie") or ""
	if not ref_buna(cheie):
		return 400, {"result": False, "message": _t("Canalul nu e bun.")}
	from Components import HdsIstoricCanale as I
	if not I.porneste(cheie):
		return 404, {"result": False, "message": _t("Canalul nu mai e în istoric.")}
	return 200, {"result": True}


def gen_porneste(argumente_, M=None):
	"""POST /api/channels-start -> (cod, corp). Canalul trebuie sa fie in lista din care a fost ales."""
	M = _m(M)
	tip = _tip(argumente_)
	if tip is None:
		return 400, {"result": False, "message": _t("Fila se alege cu tv sau radio.")}
	ref = argumente_.get("ref") or ""
	if not ref_buna(ref):
		return 400, {"result": False, "message": _t("Canalul nu are o referință bună."), "camp": "ref"}
	id_ = argumente_.get("buchet") or TOATE
	if id_ != TOATE and not _ID_BUCHET.match(id_):
		return 400, {"result": False, "message": _t("Lista aleasă nu există pe receptor."), "camp": "buchet"}
	gasit = yield from gen_gaseste(M, tip, id_, ref)
	if gasit is None:
		return 404, {"result": False, "message": _t("Lista aleasă nu există pe receptor. Reîncarcă pagina."),
			"camp": "buchet"}
	if not gasit:
		return 400, {"result": False, "message": _t("Canalul nu e în lista aleasă. Reîncarcă pagina."), "camp": "ref"}
	ref_lista, nume, ref_buchet, canal = gasit
	if M.in_standby():
		return 409, {"result": False, "message": _t("Receptorul e în standby. Pornește-l, apoi alege canalul.")}
	varianta = argumente_.get("varianta") == "1" and id_ == TOATE
	if varianta:
		# "Alte variante": varianta aleasa se arata de acum in liste (si pe televizor) si rezerva nu o inlocuieste
		alege_varianta(M, ref_lista)
	ok, motiv = M.zap(ref_lista, tip, ref_buchet, canal)
	if not ok:
		return 409, {"result": False, "message": motiv or _t("Canalul nu a pornit.")}
	if varianta:
		uita_listele()
	_jurnal("pornit din web")
	return 200, {"result": True, "message": _t("Pornește pe receptor: %s") % nume, "acum": _acum(M)}


def _dvbi_fara_liste(X):
	"""Tara DVB-I de acum n-are liste in registre (Components/HdsDvbISetari.faraListe; probele dau X.dvbi_fara_liste)."""
	fara = getattr(X, "dvbi_fara_liste", None)
	if fara is None:
		try:
			from Components.HdsDvbISetari import faraListe as fara
		except Exception:
			return False
	try:
		return bool(fara()[0])
	except Exception as e:
		_jurnal("DVB-I fara liste: %s" % e)
		return False


def alege_varianta(M, ref):
	"""Varianta aleasa de om (Components/HdsVarianteCanal.alege) si pastrata de rezerva pana la urmatorul zap."""
	V = _modul_variante(M)
	try:
		if V is not None:
			V.alege(ref)
		import sys
		R = sys.modules.get("Components.HdsDvbIRezerva")
		if R is not None:
			R.alesDeOm(ref)
	except Exception as e:
		_jurnal("varianta aleasa: %s" % e)


def _referinta_rand(ref):
	"""Referinta unui canal DVB in forma din care se fac numele siglelor, primele 10 campuri si ":" la capat
	("1:0:19:2B66:3F6:1:C00000:0:0:0:", ca HdsCommon.referinta_scurta pe televizor); "" pentru restul (canale de
	internet, inregistrari, dosare). 0.7.7 (SRF): in locul SID-ului din 0.7.5 (LCS)."""
	campuri = (ref or "").split(":")
	if len(campuri) < 10 or campuri[0] != "1" or campuri[10:] and campuri[10] or not all(campuri[:10]):
		return ""
	return ":".join(campuri[:10]) + ":"


def _e_pornire(ref):
	"""Canalul randului e canalul de pornire ales (Components/HdsListaSetari.py)."""
	try:
		from Components.HdsListaSetari import e_canal_pornire
	except ImportError:
		return False
	return e_canal_pornire(ref or "")


def gen_pornire(argumente_, M=None):
	"""POST /api/channels-startup -> (cod, corp): receptorul porneste de acum pe canalul randului (vrea=1) sau pe ultimul
	canal urmarit (vrea=0), ca MENU > Pornește pe acest canal pe televizor. Canalul trebuie sa fie in lista din care a
	fost ales; se foloseste referinta DIN LISTA, nu textul primit."""
	M = _m(M)
	tip = _tip(argumente_)
	if tip is None:
		return 400, {"result": False, "message": _t("Fila se alege cu tv sau radio.")}
	ref = argumente_.get("ref") or ""
	if not ref_buna(ref):
		return 400, {"result": False, "message": _t("Canalul nu are o referință bună."), "camp": "ref"}
	id_ = argumente_.get("buchet") or TOATE
	if id_ != TOATE and not _ID_BUCHET.match(id_):
		return 400, {"result": False, "message": _t("Lista aleasă nu există pe receptor."), "camp": "buchet"}
	vrea = argumente_.get("vrea")
	if vrea not in ("0", "1"):
		return 400, {"result": False, "message": _t("Nu s-a cerut ce să se facă."), "camp": "vrea"}
	gasit = yield from gen_gaseste(M, tip, id_, ref)
	if gasit is None:
		return 404, {"result": False, "message": _t("Lista aleasă nu există pe receptor. Reîncarcă pagina."),
			"camp": "buchet"}
	if not gasit:
		return 400, {"result": False, "message": _t("Canalul nu e în lista aleasă. Reîncarcă pagina."), "camp": "ref"}
	ref_lista = gasit[0]
	text = ref_lista.toString() if hasattr(ref_lista, "toString") else str(ref_lista)
	try:
		from Components.HdsListaSetari import alege_canal_pornire
	except ImportError:
		return 409, {"result": False, "message": _t("Canalul de pornire nu se poate alege pe acest receptor.")}
	alege_canal_pornire(text if vrea == "1" else "")
	uita_listele()
	_jurnal("canalul de pornire din web: %s" % ("ales" if vrea == "1" else "ultimul urmarit"))
	if vrea == "1":
		return 200, {"result": True, "pn": 1, "message": _t("Receptorul va porni pe acest canal după o repornire.")}
	return 200, {"result": True, "pn": 0, "message": _t("Receptorul va porni pe ultimul canal urmărit.")}


def liste_retele(argumente_=None):
	"""Dosarele virtuale si aceeasi alegere Ascunde lista ca in meniul listei de canale."""
	from Components import HdsRetele as R
	R.generatie()
	if argumente_ is not None:
		cheie, vrea = argumente_.get("cheie"), argumente_.get("vrea")
		if vrea not in ("0", "1") or R.retea(cheie) is None:
			return 400, {"result": False, "message": _t("Nu s-a cerut ce să se facă.")}
		if not R.ascunde_lista(cheie, vrea == "1"):
			return 500, {"result": False, "message": _t("Lista nu a putut fi ascunsă.")}
		from Components.HdsListaSetari import reface_transponderul
		reface_transponderul()
	ascunse = R.liste_ascunse()
	return 200, {"result": True, "liste": [{"cheie": r["cheie"], "nume": r.get("nume") or r["cheie"],
		"ascunsa": r["cheie"] in ascunse} for r in R.retele() if R.are_lista(r)]}


def satelit_direct(argumente_=None):
	"""Aceeasi alegere locala ca in meniul listei, fara zap sau invalidarea listelor."""
	from Screens.ChannelSelection import hdsSetareSatelitDirect
	el = hdsSetareSatelitDirect()
	if argumente_ is not None:
		vrea = argumente_.get("vrea")
		if vrea not in ("0", "1"):
			return 400, {"result": False, "message": _t("Nu s-a cerut ce să se facă.")}
		el.value = vrea == "1"
		el.save()
	return 200, {"result": True, "direct": bool(el.value)}


def _setare_fereastra_iptv(C=None):
	"""config.usage.hds_iptv_fereastra (CX6, Components/UsageConfig.py; on TV in Functiile televiziunii prin internet),
	or None on an image without it."""
	if C is None:
		from Components.config import config as C
	return getattr(getattr(C, "usage", None), "hds_iptv_fereastra", None)


def fereastra_iptv(argumente_=None, C=None):
	"""GET /api/channels-window-iptv, POST /api/channels-window-iptv-change?vrea=1|0 -> (cod, corp): the loading
	window of the IPTV channels (the steps connecting / loading / starting) shown (1) or not (0), the same setting as on
	TV. Only the window: the player, the
	buffers, the real error messages and the times in the log stay as they are. The value is saved like Green in a
	setup screen (el.save(), in memory); the file is written by the heartbeat of Components/HdsPaznic.py
	(configfile.salveazaSchimbarile), so no disk write here, on the main loop."""
	el = _setare_fereastra_iptv(C)
	if el is None:
		return 409, {"result": False, "message": _t("Fereastra pașilor IPTV nu se poate alege pe acest receptor.")}
	vrea = (argumente_ or {}).get("vrea")
	if vrea is None:
		return 200, {"result": True, "fi": 1 if el.value else 0}
	if vrea not in ("0", "1"):
		return 400, {"result": False, "message": _t("Nu s-a cerut ce să se facă."), "camp": "vrea"}
	nou = vrea == "1"
	if bool(el.value) != nou:
		el.value = nou
	el.save()
	_jurnal("fereastra pasilor IPTV din web: %s" % ("da" if nou else "nu"))
	if nou:
		return 200, {"result": True, "fi": 1, "message": _t("Fereastra cu pașii se arată la pornirea canalelor IPTV.")}
	return 200, {"result": True, "fi": 0, "message": _t("Canalele IPTV pornesc fără fereastra cu pașii.")}


def _redenumire(R=None):
	"""Components/HdsRedenumireBuchet (probele dau unul fals), sau None cand lipseste."""
	if R is not None:
		return R
	try:
		from Components import HdsRedenumireBuchet as R
	except ImportError:
		return None
	return R


def redenumeste_buchet(argumente_, R=None):
	"""POST /api/channels-rename-bouquet?fila=&buchet=<fisier>&nume= -> (cod, corp): numele nou al buchetului, ca
	MENU > Redenumește buchetul in lista buchetelor de pe televizor (0.7.6, RBC; aceeasi functie ca editorul de canale,
	Components/HdsRedenumireBuchet.redenumeste). Salvarea merge pe un fir: 202 cu "lucreaza", apoi pagina intreaba
	cu stare=1 (tot POST: din browser poarta cere POST) pana e "gata" sau "eroare"."""
	R = _redenumire(R)
	if R is None:
		return 409, {"result": False, "message": _t("Buchetul nu s-a putut schimba.")}
	if argumente_.get("stare") == "1":
		st = dict(R.STARE)
		return 200, {"result": st.get("fel") != "eroare", "fel": st.get("fel") or "", "buchet": st.get("buchet") or "",
			"nume": st.get("nume") or "", "message": st.get("mesaj") or ""}
	fisier = argumente_.get("buchet") or ""
	if not fisier or R.fisier_din_ref('FROM BOUQUET "%s"' % fisier) != fisier:
		return 400, {"result": False, "message": _t("Buchetul nu e bun."), "camp": "buchet"}
	automat = R.automat(fisier)
	if automat:
		return 409, {"result": False, "message": automat, "camp": "buchet"}
	nume = (argumente_.get("nume") or "").strip()
	if not nume:
		return 400, {"result": False, "message": _t("Numele nu poate fi gol."), "camp": "nume"}
	if not R.redenumeste(fisier, nume):
		return 409, {"result": False, "message": R.STARE.get("mesaj") or _t("Buchetul nu s-a putut schimba.")}
	_jurnal("buchet redenumit din web: %s" % fisier)
	st = R.STARE
	if st.get("fel") == "gata":
		return 200, {"result": True, "fel": "gata", "nume": st.get("nume") or nume, "message": ""}
	if st.get("fel") == "eroare":
		return 409, {"result": False, "fel": "eroare", "message": st.get("mesaj") or _t("Buchetul nu s-a putut schimba.")}
	return 202, {"result": True, "fel": "lucreaza", "dupa_ms": 400}


def gen_favorit(argumente_, M=None):
	"""POST /api/channels-favourite -> (cod, corp): canalul in Favorite-le filei (vrea=1) sau scos de acolo (vrea=0), prin
	aceeasi functie ca tasta FAV de pe televizor. Canalul trebuie sa fie in lista din care a fost ales; se foloseste
	referinta DIN LISTA, nu textul primit."""
	M = _m(M)
	tip = _tip(argumente_)
	if tip is None:
		return 400, {"result": False, "message": _t("Fila se alege cu tv sau radio.")}
	ref = argumente_.get("ref") or ""
	if not ref_buna(ref):
		return 400, {"result": False, "message": _t("Canalul nu are o referință bună."), "camp": "ref"}
	id_ = argumente_.get("buchet") or TOATE
	if id_ != TOATE and not _ID_BUCHET.match(id_):
		return 400, {"result": False, "message": _t("Lista aleasă nu există pe receptor."), "camp": "buchet"}
	vrea = argumente_.get("vrea")
	if vrea not in ("0", "1"):
		return 400, {"result": False, "message": _t("Nu s-a cerut ce să se facă."), "camp": "vrea"}
	gasit = yield from gen_gaseste(M, tip, id_, ref)
	if gasit is None:
		return 404, {"result": False, "message": _t("Lista aleasă nu există pe receptor. Reîncarcă pagina."),
			"camp": "buchet"}
	if not gasit:
		return 400, {"result": False, "message": _t("Canalul nu e în lista aleasă. Reîncarcă pagina."), "camp": "ref"}
	ref_lista, nume, _ref_buchet, _canal = gasit
	try:
		in_editare = M.lista_in_editare()
	except Exception as e:
		_jurnal("lista de pe televizor: %s" % type(e).__name__)
		in_editare = False
	if in_editare:
		return 409, {"result": False,
			"message": _t("Lista de canale e în editare pe televizor. Închide editarea, apoi încearcă din nou.")}
	rez = M.pune_favorit(ref_lista, tip, vrea == "1", nume)
	mesaj = rez.mesaj()   # tradus in Components/HdsFavorite.py (_t), acelasi text ca pe televizor
	if not rez.ok:
		return 409, {"result": False, "message": mesaj}
	uita_listele()
	_jurnal("Favorite din web: %s" % rez.fapta)
	return 200, {"result": True, "f": 1 if rez.in_buchet else 0, "message": mesaj}


def gen_stream_relay(argumente_, M=None):
	"""POST /api/channels-stream-relay -> (cod, corp): canalul in Stream Relay (vrea=1) sau scos (vrea=0), prin aceeasi
	lista ca meniul listei de pe televizor (Components/HdsStreamRelay.py). Canalul trebuie sa fie in lista din care a
	fost ales si sa fie un canal DVB; se foloseste referinta DIN LISTA, nu textul primit."""
	M = _m(M)
	tip = _tip(argumente_)
	if tip is None:
		return 400, {"result": False, "message": _t("Fila se alege cu tv sau radio.")}
	ref = argumente_.get("ref") or ""
	if not ref_buna(ref):
		return 400, {"result": False, "message": _t("Canalul nu are o referință bună."), "camp": "ref"}
	id_ = argumente_.get("buchet") or TOATE
	if id_ != TOATE and not _ID_BUCHET.match(id_):
		return 400, {"result": False, "message": _t("Lista aleasă nu există pe receptor."), "camp": "buchet"}
	vrea = argumente_.get("vrea")
	if vrea not in ("0", "1"):
		return 400, {"result": False, "message": _t("Nu s-a cerut ce să se facă."), "camp": "vrea"}
	gasit = yield from gen_gaseste(M, tip, id_, ref)
	if gasit is None:
		return 404, {"result": False, "message": _t("Lista aleasă nu există pe receptor. Reîncarcă pagina."),
			"camp": "buchet"}
	if not gasit:
		return 400, {"result": False, "message": _t("Canalul nu e în lista aleasă. Reîncarcă pagina."), "camp": "ref"}
	ref_lista, nume, _ref_buchet, _canal = gasit
	try:
		cheie_releu = M.stream_relay().cheie(ref_lista)
	except Exception as e:
		_jurnal("Stream Relay: %s" % type(e).__name__)
		cheie_releu = None
	if not cheie_releu:
		return 400, {"result": False, "message": _t("Numai canalele din satelit, cablu sau terestru pot intra în Stream Relay."),
			"camp": "ref"}
	ok, in_lista = M.pune_stream_relay(ref_lista, vrea == "1")
	if not ok:
		return 409, {"result": False, "message": _t("Lista Stream Relay nu s-a putut schimba.")}
	_jurnal("Stream Relay din web: %s" % ("pus" if in_lista else "scos"))
	mesaj = (_t("%s este acum în Stream Relay.") if in_lista else _t("%s nu mai este în Stream Relay.")) % nume
	return 200, {"result": True, "sr": 1 if in_lista else 0, "message": mesaj}


def gen_gaseste(M, tip, id_, ref):
	"""Canalul de pornit din lista aleasa, fara sa refaca lista intreaga -> (ref din lista, nume, ref_buchet, canal);
	None daca lista nu exista, False daca canalul nu e in ea. Se porneste referinta DIN LISTA, nu textul primit.
	Lista din memorie se foloseste cat timp fisierele nu s-au schimbat, oricat de veche (selectia se verifica oricum pe
	lista de pe televizor inainte de zap); altfel se citeste numai buchetul ales, sau harta indexului la TOATE.
	`canal` (din index) numai la TOATE: il cere drumul cautarii de pe televizor; dintr-un buchet drumul e al lui
	zapToNumber si nu il foloseste."""
	X = M.X
	if e_lista_iptv(M, tip, id_):
		# lista "IPTV" (0.7.7, M3U) e facuta din index: canalul vine cu locul lui din index, ca din "Toate canalele"
		lista = yield from gen_lista(M, tip, id_, None)
		if lista is None:
			return None
		rand = lista.dupa_public.get(ref) or lista.dupa_ref.get(ref) or lista.dupa_cheie.get(X.cheie_din_ref(ref) or ref)
		if rand is None:
			return False
		return rand.ref, rand.nume, None, rand.canal
	if _REF_PUBLIC.fullmatch(ref) or (tip == "radio" and id_ in RADIO_LISTE):
		lista = yield from gen_lista(M, tip, id_, None)
		if lista is None:
			return None
		rand = lista.dupa_public.get(ref)
		if rand is None:
			return False
		return rand.ref, rand.nume, lista.ref_buchet, rand.canal if lista.ref_buchet is None else None
	k = X.cheie_din_ref(ref) or ref
	vechi = _MEMORIE["liste"].get((tip, id_))
	if vechi is not None and vechi[0][:2] == (semnatura(M.director()), M.multibuchet()):
		lista = vechi[2]
		rand = lista.dupa_ref.get(ref) or lista.dupa_cheie.get(k)
		if rand is None:
			return False
		return rand.ref, rand.nume, lista.ref_buchet, (rand.canal if lista.ref_buchet is None else None)
	yield
	if id_ == TOATE:
		index = yield from gen_index(M)
		harta, _numar = yield from gen_canale_index(index)
		c = harta.get(k)
		if c is None or bool(c.radio) != (tip == "radio"):
			return False
		return c.ref, curat(c.nume_afisat() if hasattr(c, "nume_afisat") else c.nume) or "?", None, c
	surse = yield from gen_surse(M, tip)
	ref_buchet = None
	for i, (r, _n) in enumerate(surse):
		if id_buchet(r, i) == id_:
			ref_buchet = r
			break
	if ref_buchet is None:
		return None
	yield
	dupa_cheie = None
	for j, (r, n) in enumerate(M.continut(ref_buchet)):
		if j % UNITATE == UNITATE - 1:
			yield
		if steaguri(r) & (MARCAJ | DOSAR):
			continue
		if r == ref:
			return r, curat(n) or "?", ref_buchet, None
		if dupa_cheie is None and (X.cheie_din_ref(r) or r) == k:
			dupa_cheie = (r, curat(n) or "?", ref_buchet, None)
	return dupa_cheie or False


# ---------------------------------------------------------------- executorul pe felii

def gen_exporta(argumente_, M=None, H=None, A=None):
	"""Referintele si numele intregii selectii, in pasi scurti. Nici paginarea browserului, nici limita vechiului
	POST cu referinte nu taie lista; se pastreaza regulile referintelor exportabile din tv_web.m3u."""
	if H is None:
		from Components import HdsTransmisie as H
	if A is None:
		from . import acces_extern as A
	M = _m(M)
	tip = _tip(argumente_)
	if tip is None:
		return 400, {"result": False, "message": _t("Fila se alege cu tv sau radio.")}
	id_ = argumente_.get("buchet") or TOATE
	if id_ != TOATE and not _ID_BUCHET.match(id_):
		return 400, {"result": False, "message": _t("Lista aleasă nu există pe receptor."), "camp": "buchet"}
	lista = yield from gen_lista(M, tip, id_)
	if lista is None:
		return 404, {"result": False, "message": _t("Lista aleasă nu există pe receptor. Reîncarcă pagina.")}
	grupuri = yield from gen_numarare(M, lista)
	sel = selectie(argumente_, grupuri)
	gasite, _numar, _poz = yield from gen_filtreaza(lista, (argumente_.get("text") or "")[:MAX_TEXT], sel, M.X)
	refs, canale, vazute = [], [], set()
	for i, r in enumerate(gasite):
		if i % UNITATE == UNITATE - 1:
			yield
		ref = H.refCurata(r.ref) if not r.marcaj else None
		if ref is None or ref in vazute:
			continue
		if len(refs) >= A.MAX_CANALE:
			return 413, {"result": False, "message": _t("Lista are prea multe canale pentru un singur playlist. Alege o listă sau un filtru mai restrâns.")}
		vazute.add(ref)
		refs.append(ref)
		canale.append((ref, r.nume))
	if not canale:
		return 400, {"result": False, "message": _t("Alege un canal din listă.")}
	return 200, (refs, canale)

class _Planificator(object):
	"""Lucrarile pe felii ale unui furnizor, cu un singur ceas. O bataie ruleaza o singura felie (a primei lucrari
	treze; lucrarea trece apoi la coada, deci lucrarile merg pe rand), apoi ceasul se pune din nou la cel putin PAUZA_MS
	sau la trezirea celei mai apropiate lucrari care doarme. Un ceas pus mai devreme il inlocuieste pe cel vechi: bataia
	veche gaseste alt numar si nu face nimic, deci doua felii nu ruleaza niciodata in aceeasi trecere prin ceasuri."""

	def __init__(self, M):
		self.M = M
		self.lucrari = []
		self.bataie = 0
		self.la = None

	def numar(self):
		return sum(1 for l in self.lucrari if l.viu())

	def adauga(self, lucru, primul=False):
		if primul:
			self.lucrari.insert(0, lucru)
		else:
			self.lucrari.append(lucru)
		self._pune(0)

	def _pune(self, peste_s):
		ms = max(PAUZA_MS, int(peste_s * 1000 + 0.999))
		la = time.monotonic() + ms / 1000.0
		if self.la is not None and self.la <= la:
			return              # un ceas la fel de devreme e deja pus
		self.bataie += 1
		bataie = self.bataie
		self.la = la
		self.M.mai_tarziu(lambda: self._bate(bataie), ms)

	def _bate(self, bataie):
		if bataie != self.bataie:
			return              # inlocuit de un ceas pus mai devreme
		self.la = None
		self.lucrari = [l for l in self.lucrari if l.viu()]
		acum = time.monotonic()
		for l in self.lucrari:
			if l.treaza_la <= acum:
				self.lucrari.remove(l)
				self.lucrari.append(l)
				l.felie()
				break
		self.lucrari = [l for l in self.lucrari if l.viu()]
		if self.lucrari:
			self._pune(min(l.treaza_la for l in self.lucrari) - time.monotonic())


def _planificator(M):
	p = getattr(M, "planificator_felii", None)
	if p is None:
		p = _Planificator(M)
		M.planificator_felii = p
	return p


_IN_CURS = {}


def gen_unul_pe_fel(cheie, fabrica):
	"""Bariera: cel mult o constructie in curs pe `cheie`; o a doua cerere de acelasi fel asteapta rezultatul primei
	(acelasi raspuns). Daca prima e abandonata (browserul a plecat, termen), urmatoarea o ia de la capat."""
	while True:
		stare = _IN_CURS.get(cheie)
		if stare is None:
			break
		while not stare["gata"] and _IN_CURS.get(cheie) is stare:
			yield ASTEAPTA_BARIERA_MS
		if stare["gata"]:
			return stare["rez"]
	stare = {"gata": False, "rez": None}
	_IN_CURS[cheie] = stare
	try:
		rez = yield from fabrica()
		stare["rez"] = rez
		stare["gata"] = True
		return rez
	finally:
		if _IN_CURS.get(cheie) is stare:
			del _IN_CURS[cheie]


class PeBucati(object):
	"""Ruleaza un generator pe firul enigma2 in felii de cel mult BUGET_S, prin planificatorul furnizorului (intre doua
	felii bucla ajunge la poll()). Un pas care da un numar cere o pauza de atatea ms (asteapta un fir sau o bariera).
	Dupa termen_s: 504, iar generatorul se inchide. La sfarsit: gata(cod, corp)."""

	def __init__(self, gen, gata, M, termen_s=TERMEN_S, primul=False):
		self.gen = gen
		self.gata = gata
		self.M = M
		self.termen_s = termen_s
		self.primul = primul
		self.oprit = False
		self.terminat = False
		self.treaza_la = 0.0
		self.inceput = time.monotonic()
		self.felii = 0
		self.maxim_s = 0.0

	def viu(self):
		return not self.oprit and not self.terminat

	def porneste(self):
		_planificator(self.M).adauga(self, self.primul)

	def opreste(self, *_a):
		self.oprit = True
		self._inchide()

	def _inchide(self):
		try:
			self.gen.close()
		except Exception:
			pass

	def felie(self):
		if not self.viu():
			return
		inceput = time.monotonic()
		if inceput - self.inceput > self.termen_s:
			self._inchide()
			_jurnal("o cerere a depasit %d s" % self.termen_s)
			self._termina(504, {"result": False, "message": _t("Receptorul nu a terminat la timp. Încearcă din nou.")})
			return
		self.treaza_la = 0.0
		try:
			while True:
				pas = next(self.gen)
				if pas:
					self.treaza_la = time.monotonic() + pas / 1000.0
					break
				if time.monotonic() - inceput >= BUGET_S:
					break
		except StopIteration as sfarsit:
			self._masoara(inceput)
			rezultat = sfarsit.value if sfarsit.value is not None else (500, {"result": False})
			self._termina(rezultat[0], rezultat[1])
			return
		except Exception as e:
			self._masoara(inceput)
			_jurnal("eroare: %s" % type(e).__name__)
			self._termina(500, {"result": False, "message": _t("Eroare pe receptor.")})
			return
		self._masoara(inceput)

	def _masoara(self, inceput):
		durata = time.monotonic() - inceput
		self.felii += 1
		self.maxim_s = max(self.maxim_s, durata)
		if durata > JURNAL_FELIE_S:
			_jurnal("o felie a tinut %d ms" % int(durata * 1000))

	def _termina(self, cod, corp):
		if not self.viu():
			return
		self.terminat = True
		if isinstance(corp, dict):
			corp["lucru"] = {"felii": self.felii, "felie_max_ms": round(self.maxim_s * 1000, 1)}
		self.gata(cod, corp)


def _masoaraDirect(nume, inceput):
	"""O cerere facuta dintr-o bucata (EPG, canalul de acum) care a tinut firul enigma2 peste JURNAL_FELIE_S."""
	durata = time.monotonic() - inceput
	if durata > JURNAL_FELIE_S:
		_jurnal("cererea %s a tinut %d ms" % (nume, int(durata * 1000)))


def ruleaza_tot(gen):
	"""Generatorul pana la capat, fara pauze (probele de pe PC)."""
	try:
		while True:
			next(gen)
	except StopIteration as sfarsit:
		return sfarsit.value


def lista_progres(argumente_, M=None, buchete=False):
	"""O bucata a listei, pregatita independent de durata conexiunii HTTP. 202 inseamna ca browserul poate
	intreba din nou: lucrul deja facut ramane pe planificator, nu se ia de la capat dupa termenul unei cereri.
	Cel mult MAX_PREGATIRI lucrari; raspunsurile terminate se consuma la prima citire, fara un ceas permanent.
	Cele fara cititor se opresc la urmatoarea cerere dupa 30 s, ori la TERMEN_PREGATIRE_S chiar fara alte cereri."""
	M = _m(M)
	acum = time.monotonic()
	mem = _MEMORIE["pregatiri"]
	sem = (semnatura(M.director()), M.multibuchet())
	for k, stare in list(mem.items()):
		vechi = (acum - stare["terminat"] > 2) if stare["rez"] is not None else (acum - stare["vazut"] > 30)
		if stare["sem"] != sem or vechi:
			if stare["lucru"].viu():
				stare["lucru"].opreste()
			del mem[k]
	a = dict((k, v) for k, v in argumente_.items() if k != "progres")
	cheie = ("buchete" if buchete else "lista", tuple(sorted(a.items())))
	stare = mem.get(cheie)
	if stare is None:
		# O cautare inlocuita in browser nu mai intreaba dupa rezultatul ei. Sub presiune eliberam mai intai
		# cea mai veche asemenea lucrare; cititorii activi intreaba la 200 ms si isi pastreaza locul.
		active = [(k, s) for k, s in mem.items() if s["lucru"].viu()]
		if len(active) >= MAX_PREGATIRI:
			k_vechi, veche = min(active, key=lambda intrare: intrare[1]["vazut"])
			if acum - veche["vazut"] >= 0.5:
				veche["lucru"].opreste()
				del mem[k_vechi]
		if sum(1 for s in mem.values() if s["lucru"].viu()) >= MAX_PREGATIRI or _planificator(M).numar() >= MAX_LUCRARI:
			return 503, {"result": False, "ocupat": True, "dupa_ms": 400,
				"message": _t("Receptorul are prea multe cereri în lucru. Încearcă din nou.")}
		stare = {"sem": sem, "vazut": acum, "rez": None, "lucru": None, "terminat": 0}

		def gata(cod, corp):
			stare["rez"] = (cod, corp)
			stare["terminat"] = time.monotonic()

		gen = gen_buchete_raspuns(a, M) if buchete else gen_lista_raspuns(a, M)
		stare["lucru"] = PeBucati(gen, gata, M, termen_s=TERMEN_PREGATIRE_S)
		mem[cheie] = stare
		stare["lucru"].porneste()
		# Pagini terminate, nu lucrari: o limita separata tine memoria marginita chiar la derulare indelungata.
		for k in list(mem):
			if len(mem) <= 32:
				break
			if k != cheie and not mem[k]["lucru"].viu():
				del mem[k]
	stare["vazut"] = acum
	if stare["rez"] is not None:
		del mem[cheie]
		return stare["rez"]
	lucru = stare["lucru"]
	return 202, {"result": True, "pregatire": True, "dupa_ms": 200,
		"lucru": {"felii": lucru.felii, "felie_max_ms": round(lucru.maxim_s * 1000, 1)}}


# ---------------------------------------------------------------- resursele

def rute(baza, resource, NOT_DONE_YET=None, M=None):
	"""Resursele: ({nume: resursa de sub /api}, resursa paginii). `baza` e HdsJsonResource din plugin.py."""

	def _trimite(obiect, request, cod, corp):
		try:
			date = obiect._raspunde(request, corp, cod)
			request.write(date)
			request.finish()
		except Exception as e:
			_jurnal("raspunsul nu a plecat (browser plecat?): %s" % type(e).__name__)

	class _PeFelii(baza):
		"""Raspunsul se face pe felii; browserul care inchide conexiunea opreste lucrul."""
		primul = False

		def fa(self, a, Mx):
			raise NotImplementedError

		def _porneste(self, request):
			Mx = _m(M)
			if _planificator(Mx).numar() >= MAX_LUCRARI:
				return self._eroare(request, _t("Receptorul are prea multe cereri în lucru. Încearcă din nou."), 503)
			lucru = PeBucati(self.fa(argumente(request), Mx), lambda cod, corp: _trimite(self, request, cod, corp), Mx,
				primul=self.primul)
			try:
				request.notifyFinish().addErrback(lucru.opreste)
			except Exception:
				pass
			lucru.porneste()
			return NOT_DONE_YET

	class BucheteResource(_PeFelii):
		"""GET /api/channels-bouquets: numai citire."""

		def fa(self, a, Mx):
			return gen_buchete_raspuns(a, Mx)

		def render_GET(self, request):
			a = argumente(request)
			if a.get("progres") == "1":
				cod, corp = lista_progres(a, M, buchete=True)
				return self._raspunde(request, corp, cod)
			return self._porneste(request)

	class ListaResource(_PeFelii):
		"""GET /api/channels-list: numai citire."""

		def fa(self, a, Mx):
			return gen_lista_raspuns(a, Mx)

		def render_GET(self, request):
			a = argumente(request)
			if a.get("progres") == "1":
				cod, corp = lista_progres(a, M)
				return self._raspunde(request, corp, cod)
			return self._porneste(request)

	class ReparaBucheteResource(baza):
		"""POST: aceeasi recuperare ca pe TV, cu poarta comuna a scrierilor."""
		schimbaCeva = True

		def render_POST(self, request):
			from Components import HdsReparaBuchete as R
			if R._LUCRU is None and not R.cerere(la_gata=lambda rez: None):
				return self._eroare(request, _t("Lista de canale este în lucru. Încearcă din nou peste câteva secunde."), 409)
			return self._raspunde(request, R.stare_web(), 202)

	class StareReparatieBucheteResource(baza):
		"""GET: numai starea din memorie, fara pornire sau scriere."""
		def render_GET(self, request):
			from Components import HdsReparaBuchete as R
			return self._raspunde(request, R.stare_web())

	class PornesteResource(_PeFelii):
		"""POST /api/channels-start: schimba canalul pe televizor; trece inaintea listelor in lucru."""
		schimbaCeva = True
		primul = True

		def fa(self, a, Mx):
			return gen_porneste(a, Mx)

		def render_POST(self, request):
			return self._porneste(request)

		def render_GET(self, request):
			return self._porneste(request)   # numai cu ?token= (scripturi); din browser poarta cere POST

	class ExportaResource(baza):
		"""POST cu selectia, nu cu zeci de mii de referinte. Numele vin din lista pregatita, fara apeluri Enigma
		pentru fiecare canal; serializarea, persistenta mare si textul M3U ruleaza pe fire separate."""
		schimbaCeva = True

		def render_POST(self, request):
			from . import acces_extern as A, aparate_web as AW, tv_web as TV, plugin as P
			Mx = _m(M)
			if _planificator(Mx).numar() >= MAX_LUCRARI:
				return self._eroare(request, _t("Receptorul are prea multe cereri în lucru. Încearcă din nou."), 503)
			gazda = P._antet(request, b"host") or ""
			if not A.gazdaBuna(gazda):
				return self._eroare(request, _t("Adresa receptorului din cerere nu e bună."), 400)
			a = argumente(request)
			_s, browser = P._sesiuneDinCerere(request)
			adresa = P._adresaClient(request) or ""
			cine = TV.cineDinBrowser(browser, adresa)
			nume_browser = (browser or {}).get("nume") or adresa
			eticheta = curat(a.get("nume") or "canale", 80)
			grup = curat(a.get("grup") or "", 80)
			raspuns_inceput = [False]

			def gen():
				cod, rezultat = yield from gen_exporta(a, Mx)
				if cod != 200:
					return cod, rezultat
				refs, canale = rezultat
				magazin = A.magazin()
				cheie, _c = magazin.creeaza("lista", refs, cine, nume_browser, eticheta)
				generatie = magazin._generatie_salvare
				while magazin.stare_salvare(generatie) is None:
					yield 50
				if not magazin.stare_salvare(generatie):
					return 503, {"result": False, "message": _t("Playlistul nu s-a putut salva pe receptor. Încearcă din nou.")}
				if magazin._chei.get(_c.id) is not _c:
					return 409, {"result": False, "message": _t("Playlistul a fost revocat între timp. Descarcă-l din nou.")}
				octeti = yield from AW.gen_pe_fir(Mx,
					lambda: A.textM3u(gazda, cheie, canale, grup).encode("utf-8", "replace"), fel="export")
				fisier = A.numeFisier(["hdsatelit", eticheta])
				raspuns_inceput[0] = True
				request.setResponseCode(200)
				request.setHeader(b"content-type", b"audio/x-mpegurl; charset=utf-8")
				request.setHeader(b"cache-control", b"no-store")
				request.setHeader(b"x-content-type-options", b"nosniff")
				request.setHeader(b"content-disposition", ('attachment; filename="%s"' % fisier).encode("ascii"))
				request.setHeader(b"content-length", str(len(octeti)).encode("ascii"))
				yield from AW.gen_scrie(request, (octeti[i:i + 65536] for i in range(0, len(octeti), 65536)))
				return None, None

			def gata(cod, corp):
				try:
					if cod is not None and raspuns_inceput[0]:
						request.transport.loseConnection()
						return  # un M3U deja inceput nu primeste niciodata un corp JSON de eroare
					if cod is not None:
						request.write(self._raspunde(request, corp, cod))
					request.finish()
				except Exception:
					pass

			lucru = PeBucati(gen(), gata, Mx, termen_s=TERMEN_PREGATIRE_S)
			try:
				request.notifyFinish().addErrback(lucru.opreste)
			except Exception:
				pass
			lucru.porneste()
			return NOT_DONE_YET

	class FavoritResource(_PeFelii):
		"""POST /api/channels-favourite: schimba Favorite pe receptor; trece inaintea listelor in lucru."""
		schimbaCeva = True
		primul = True

		def fa(self, a, Mx):
			return gen_favorit(a, Mx)

		def render_POST(self, request):
			return self._porneste(request)

		def render_GET(self, request):
			return self._porneste(request)   # numai cu ?token= (scripturi); din browser poarta cere POST

	class PornireResource(_PeFelii):
		"""POST /api/channels-startup: canalul de pornire (0.7.5, LCS)."""
		schimbaCeva = True
		primul = True

		def fa(self, a, Mx):
			return gen_pornire(a, Mx)

		def render_POST(self, request):
			return self._porneste(request)

		def render_GET(self, request):
			return self._porneste(request)   # numai cu ?token= (scripturi); din browser poarta cere POST

	class RedenumesteBuchetResource(baza):
		"""POST /api/channels-rename-bouquet: numele nou al unui buchet (0.7.6, RBC); cu stare=1: cum a mers."""
		schimbaCeva = True

		def render_POST(self, request):
			try:
				cod, corp = redenumeste_buchet(argumente(request))
				return self._raspunde(request, corp, cod)
			except Exception as e:
				_jurnal("redenumirea buchetului: %s" % type(e).__name__)
				return self._eroare(request, _t("Eroare pe receptor."), 500)

		def render_GET(self, request):
			return self.render_POST(request)   # numai cu ?token= (scripturi); din browser poarta cere POST

	class FereastraIptvResource(baza):
		"""GET /api/channels-window-iptv: numai citire, setarea ferestrei pasilor IPTV."""

		def render_GET(self, request):
			try:
				cod, corp = fereastra_iptv()
				return self._raspunde(request, corp, cod)
			except Exception as e:
				_jurnal("fereastra IPTV: %s" % type(e).__name__)
				return self._eroare(request, _t("Eroare pe receptor."), 500)

	class FereastraIptvSchimbaResource(baza):
		"""POST /api/channels-window-iptv-change?vrea=1|0: fereastra pasilor IPTV pornita sau oprita, ca pe televizor."""
		schimbaCeva = True

		def render_POST(self, request):
			a = argumente(request)
			if a.get("vrea") is None:
				a["vrea"] = ""
			try:
				cod, corp = fereastra_iptv(a)
				return self._raspunde(request, corp, cod)
			except Exception as e:
				_jurnal("fereastra IPTV: %s" % type(e).__name__)
				return self._eroare(request, _t("Eroare pe receptor."), 500)

		def render_GET(self, request):
			return self.render_POST(request)   # numai cu ?token= (scripturi); din browser poarta cere POST

	class SatelitDirectResource(baza):
		def render_GET(self, request):
			cod, corp = satelit_direct()
			return self._raspunde(request, corp, cod)

	class ListeReteleResource(baza):
		def render_GET(self, request):
			cod, corp = liste_retele()
			return self._raspunde(request, corp, cod)

	class ListeReteleSchimbaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			cod, corp = liste_retele(argumente(request))
			return self._raspunde(request, corp, cod)

	class SatelitDirectSchimbaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			cod, corp = satelit_direct(argumente(request))
			return self._raspunde(request, corp, cod)

	class StreamRelayResource(_PeFelii):
		"""POST /api/channels-stream-relay: schimba lista Stream Relay pe receptor; trece inaintea listelor in lucru."""
		schimbaCeva = True
		primul = True

		def fa(self, a, Mx):
			return gen_stream_relay(a, Mx)

		def render_POST(self, request):
			return self._porneste(request)

		def render_GET(self, request):
			return self._porneste(request)   # numai cu ?token= (scripturi); din browser poarta cere POST

	class EpgResource(baza):
		"""GET /api/channels-epg: numai citire; un singur apel lookupEvent de cel mult MAX_EPG canale."""

		def render_GET(self, request):
			inceput = time.monotonic()
			try:
				cod, corp = epg(argumente(request), M)
				return self._raspunde(request, corp, cod)
			except Exception as e:
				_jurnal("EPG: %s" % type(e).__name__)
				return self._eroare(request, _t("Eroare pe receptor."), 500)
			finally:
				_masoaraDirect("EPG", inceput)

	class AcumResource(baza):
		"""GET /api/channels-now: numai citire."""

		def render_GET(self, request):
			inceput = time.monotonic()
			try:
				cod, corp = stare_acum(M)
				return self._raspunde(request, corp, cod)
			except Exception as e:
				_jurnal("acum: %s" % type(e).__name__)
				return self._eroare(request, _t("Eroare pe receptor."), 500)
			finally:
				_masoaraDirect("acum", inceput)

	class IstoricResource(baza):
		"""GET /api/channels-history: numai citire."""

		def render_GET(self, request):
			try:
				cod, corp = stare_istoric()
				return self._raspunde(request, corp, cod)
			except Exception as e:
				_jurnal("istoric: %s" % type(e).__name__)
				return self._eroare(request, _t("Eroare pe receptor."), 500)

	class IstoricPornesteResource(baza):
		"""POST /api/channels-history-start: schimba canalul pe televizor."""
		schimbaCeva = True

		def render_POST(self, request):
			try:
				cod, corp = porneste_istoric(argumente(request))
				return self._raspunde(request, corp, cod)
			except Exception as e:
				_jurnal("istoric porneste: %s" % type(e).__name__)
				return self._eroare(request, _t("Eroare pe receptor."), 500)

	class SiglaResource(baza):
		"""GET /api/channels-logo?p=<nume>: PNG-ul unei sigle gasite pe disc; citirea pe fir."""

		def render_GET(self, request):
			Mx = _m(M)
			nume = argumente(request).get("p") or ""

			def dupa(rezultat):
				try:
					if rezultat is None:
						request.write(self._eroare(request, _t("Sigla nu există pe receptor."), 404))
					else:
						request.write(self._png(request, rezultat))
					request.finish()
				except Exception as e:
					_jurnal("sigla nu a plecat (browser plecat?): %s" % type(e).__name__)

			octeti = cere_sigla(Mx, nume, dupa)
			if octeti is LA_FIR:
				return NOT_DONE_YET
			if octeti is None:
				return self._eroare(request, _t("Sigla nu există pe receptor."), 404)
			return self._png(request, octeti)

		def _png(self, request, octeti):
			if octeti.startswith(b"\x89PNG\r\n\x1a\n"):
				fel = b"image/png"
			elif octeti.startswith(b"\xff\xd8\xff"):
				fel = b"image/jpeg"
			else:
				return self._eroare(request, _t("Sigla nu există pe receptor."), 404)
			request.setResponseCode(200)
			request.setHeader(b"content-type", fel)
			request.setHeader(b"cache-control", b"private, max-age=86400")
			request.setHeader(b"x-content-type-options", b"nosniff")
			return octeti

	class PaginaResource(resource.Resource):
		"""GET /channels: pagina „Canale”."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"channels-bouquets": BucheteResource(),
		b"channels-repair-bouquets": ReparaBucheteResource(),
		b"channels-bouquet-repair-status": StareReparatieBucheteResource(),
		b"channels-list": ListaResource(),
		b"channels-epg": EpgResource(),
		b"channels-now": AcumResource(),
		b"channels-history": IstoricResource(),
		b"channels-history-start": IstoricPornesteResource(),
		b"channels-start": PornesteResource(),
		b"channels-export": ExportaResource(),
		b"channels-favourite": FavoritResource(),
		b"channels-startup": PornireResource(),
		b"channels-rename-bouquet": RedenumesteBuchetResource(),
		b"channels-stream-relay": StreamRelayResource(),
		b"channels-window-iptv": FereastraIptvResource(),
		b"channels-window-iptv-change": FereastraIptvSchimbaResource(),
		b"channels-satellite-direct": SatelitDirectResource(),
		b"channels-network-lists": ListeReteleResource(),
		b"channels-network-lists-change": ListeReteleSchimbaResource(),
		b"channels-satellite-direct-change": SatelitDirectSchimbaResource(),
		b"channels-logo": SiglaResource(),
	}
	class TrisStareResource(baza):
		def render_GET(self, request):
			from Components import HdsTrisRezerva as R
			return self._raspunde(request, R.stare())

	class TrisSchimbaResource(baza):
		schimbaCeva = True
		def render_POST(self, request):
			from Components import HdsTrisRezerva as R
			a = argumente(request)
			if not R.pentruSetare(a.get("ref")):
				return self._eroare(request, _t("Canalul nu are rezervă TRIS."), 400)
			act = a.get("actiune")
			if act == "dvb":
				R.inapoi()
			elif act in ("da", "nu"):
				R.seteaza(act == "da")
			else:
				return self._eroare(request, _t("Alege Da sau Nu."), 400)
			return self._raspunde(request, R.stare())

	api.update({b"channels-tris": TrisStareResource(), b"channels-tris-change": TrisSchimbaResource()})
	return api, PaginaResource()


def pagina(request, sablon=None):
	"""Aceeasi poarta ca /search: reteaua locala, apoi ?token= sau cookie-ul browserului asociat; un browser
	neconectat primeste pagina de asociere. Pagina porneste canale, deci cu cookie primeste tokenul CSRF."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	# playerul "Vezi live": aceeasi politica a continutului ca pagina /tv (scripturi de pe receptor, MediaSource)
	try:
		from . import tv_web
		request.setHeader(b"content-security-policy", tv_web.CSP_TV)
	except Exception as eroare:
		print("[HdsWebControl] canale: politica playerului: %s" % eroare)
	if sablon is None:
		from Components.HdsIptvClasic import activ
		from Screens.InfoBar import InfoBar
		bara = InfoBar.instance
		ref = bara.session.nav.getCurrentlyPlayingServiceReference() if bara is not None else None
		if activ(ref=ref):
			from .iptv_clasic_web import pagina_text as sablon
	return (sablon or pagina_text)(P._STIL_COMUN, config_pagina).encode("utf-8", "replace")


def _aparate():
	"""aparate_web (fereastra aparatelor); pe PC, cand fisierul e incarcat singur, din acelasi dosar."""
	try:
		from . import aparate_web
		return aparate_web
	except ImportError:
		import importlib.util
		import sys
		if "aparate_web" in sys.modules:
			return sys.modules["aparate_web"]
		spec = importlib.util.spec_from_file_location("aparate_web",
			os.path.join(os.path.dirname(os.path.abspath(__file__)), "aparate_web.py"))
		modul = importlib.util.module_from_spec(spec)
		sys.modules["aparate_web"] = modul
		spec.loader.exec_module(modul)
		return modul


def _vezi_live():
	"""vezi_live_web (fereastra "Vezi live" si playlisturile, comune cu /search); pe PC, din acelasi dosar."""
	try:
		from . import vezi_live_web
		return vezi_live_web
	except ImportError:
		import importlib.util
		import sys
		if "vezi_live_web" in sys.modules:
			return sys.modules["vezi_live_web"]
		spec = importlib.util.spec_from_file_location("vezi_live_web",
			os.path.join(os.path.dirname(os.path.abspath(__file__)), "vezi_live_web.py"))
		modul = importlib.util.module_from_spec(spec)
		sys.modules["vezi_live_web"] = modul
		spec.loader.exec_module(modul)
		return modul


def progres_colorat():
	"""Aceeasi alegere ca pe televizor, citita si de fila deja deschisa."""
	try:
		from Components.config import config
		return bool(config.skin.progres_colorat.value)
	except (ImportError, AttributeError, KeyError):
		return True


def _stilProgres():
	return "" if progres_colorat() else ".progres i{background:var(--atentie-plin,#f5b83d);}"


def pagina_text(stil, config_pagina):
	return _vezi_live().inPagina(_aparate().inPagina(_traducePagina(PAGINA))).replace("__STIL_COMUN__",
		stil).replace("__CONFIG__",
		config_pagina).replace("__STIL_PROGRES__", _stilProgres())


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Canale</title>
<style>__STIL_COMUN__
  body{font-size:16px;}
  main{max-width:1200px;margin:0 auto;}
  .sus{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 16px;margin:0 0 12px;}
  h1{font-size:1.25rem;margin:0;}
  .leg-editor{margin-left:auto;color:#7fb8ff;min-height:44px;display:inline-flex;align-items:center;}
  button.leg-editor{background:none;border:0;padding:0;font:inherit;cursor:pointer;}
  button.leg-editor[hidden]{display:none;}
  .fereastra-iptv{display:inline-flex;align-items:center;gap:6px;min-height:44px;cursor:pointer;}
  .fereastra-iptv[hidden]{display:none;}
  .fereastra-iptv input{width:20px;height:20px;margin:0;}
  .recente{flex:1 1 100%;font-size:.92rem;}
  .recente summary{cursor:pointer;color:var(--text-slab);}
  .recente ol{list-style:none;margin:.4rem 0 0;padding:0;display:flex;flex-wrap:wrap;gap:.4rem;}
  .recente button{font:inherit;text-align:left;cursor:pointer;border-radius:8px;padding:.35rem .6rem;max-width:22rem;}
  .recente button small{display:block;opacity:.75;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
  .pe-tv{flex:1 1 260px;min-width:0;color:var(--text-slab);font-size:.92rem;line-height:1.4;overflow-wrap:anywhere;}
  .pe-tv b{color:var(--text);}
  /* bara de sus (filele, lista, cautarea, „Filtre” si randul filtrelor deschis) ramane lipita sub antetul cadrului
     cand se deruleaza canalele; --canale-sus = inaltimea antetului, masurata din script */
  .bara-sus{position:sticky;top:var(--canale-sus,0px);z-index:40;margin:0 -16px 10px calc(-1 * var(--st,16px));padding:8px 16px 2px var(--st,16px);background:var(--fundal,#10141a);box-shadow:0 8px 10px -8px rgba(0,0,0,.55);}
  .comenzi{display:grid;grid-template-columns:1fr;gap:8px;margin:0 0 8px;}
  .file{display:grid;grid-template-columns:1fr 1fr;border:1px solid var(--bordura);border-radius:10px;overflow:hidden;}
  .file button{min-height:44px;background:#0f1216;color:var(--text);border:0;font:inherit;cursor:pointer;}
  .file button[aria-selected=true]{background:var(--albastru);color:#fff;font-weight:bold;}
  select,input[type=search]{min-height:44px;width:100%;padding:8px 12px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;}
  .cauta{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px;}
  .buton{min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  .buton[aria-expanded=true]{border-color:#f5b83d;}
  .nrf{display:inline-block;min-width:1.4em;margin-left:6px;padding:0 5px;border-radius:9px;background:#f5b83d;color:#10162a;font-size:.8rem;font-weight:bold;}
  .nrf:empty{display:none;}
  .bara{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;justify-content:space-between;margin:0 0 8px;}
  .numar{color:#f5b83d;font-weight:bold;}
  .asezare{display:block;}
  #panouFiltre{display:none;background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:12px;margin:0 0 8px;overflow-y:auto;}
  #panouFiltre.deschis{display:block;}
  #grupuri{display:flex;flex-wrap:wrap;gap:10px 12px;margin:0 0 10px;}
  .grup{position:relative;flex:1 1 170px;min-width:150px;max-width:260px;}
  .grup summary{list-style:none;display:flex;flex-direction:column;gap:2px;min-height:44px;padding:6px 30px 6px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);cursor:pointer;position:relative;}
  .grup summary::-webkit-details-marker{display:none;}
  .grup summary::after{content:"";position:absolute;right:12px;top:50%;width:7px;height:7px;margin-top:-6px;border-right:2px solid var(--text-slab);border-bottom:2px solid var(--text-slab);transform:rotate(45deg);}
  .grup[open] summary::after{margin-top:-2px;transform:rotate(-135deg);}
  .grup .titlu{font-size:.75rem;color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;}
  .grup .valoare{font-size:.92rem;white-space:nowrap;overflow:hidden;}
  .grup.ales summary{border-color:#f5b83d;box-shadow:0 0 0 1px #f5b83d inset;}
  /* lista unei grupe: peste continut, asezata din script sub grupa (sau deasupra ei, cand jos nu e loc), in ecran */
  .grup .optiuni{position:fixed;left:0;top:0;z-index:45;max-height:320px;overflow:auto;padding:4px;background:var(--panou);border:1px solid var(--bordura);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.45);min-width:220px;}
  .grup .optiuni label.zero{opacity:.45;}
  .grup .optiuni label{position:relative;display:flex;align-items:center;gap:10px;min-height:44px;padding:4px 8px;border-radius:6px;cursor:pointer;}
  /* casuta adevarata acopera tot randul (tinta de 44 px), cea desenata are 20 px */
  .grup .optiuni input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer;}
  .grup .optiuni .casuta{flex:0 0 auto;width:20px;height:20px;border:2px solid var(--text-slab);border-radius:5px;box-sizing:border-box;}
  .grup .optiuni input:checked+.casuta{background:#f5b83d;border-color:#f5b83d;box-shadow:inset 0 0 0 3px var(--panou);}
  .grup .optiuni small{color:var(--text-slab);margin-left:auto;}
  @media (pointer:coarse){ #grupuri{gap:12px 14px;} .grup summary{min-height:48px;} }
  @media (max-width:599px){ .grup{max-width:none;flex-basis:100%;} }
  .lista{list-style:none;margin:0;padding:0;}
  .lista li{margin:0 0 6px;}
.lista li.cu-ghid{display:flex;gap:6px;align-items:stretch;}
.lista li.cu-ghid .canal{flex:1;min-width:0;}
.stea{display:flex;align-items:center;justify-content:center;min-width:52px;min-height:44px;padding:0 10px;border:1px solid var(--bordura);border-radius:10px;background:#242a33;color:var(--text-slab);font:inherit;font-size:1.5rem;line-height:1;cursor:pointer;}
.stea[aria-pressed=true]{color:#f5b83d;border-color:#f5b83d;}
.stea.pornire{font-size:.85rem;}
.stea.pornire[aria-pressed=true]{color:#7fd88a;border-color:#7fd88a;}
.variante{min-height:44px;padding:0 12px;border:1px solid var(--bordura);border-radius:10px;background:#242a33;color:var(--text);font:inherit;font-size:.9rem;cursor:pointer;}
.variante:focus-visible,.varianta:focus-visible{outline:2px solid #7fb8ff;outline-offset:2px;}
.lista-variante{display:flex;flex-direction:column;gap:4px;flex:1 1 100%;}
.lista-variante.ascuns{display:none;}
.varianta{min-height:44px;padding:8px 12px;border:1px solid var(--bordura);border-radius:10px;background:var(--panou);color:var(--text);font:inherit;text-align:left;cursor:pointer;overflow-wrap:anywhere;}
.lista li.cu-ghid{flex-wrap:wrap;}
.stea:disabled{opacity:.5;cursor:wait;}
.stea:focus-visible{outline:2px solid #7fb8ff;outline-offset:2px;}
.sr{display:flex;align-items:center;justify-content:center;min-width:52px;min-height:44px;padding:0 10px;border:1px solid var(--bordura);border-radius:10px;background:#242a33;color:var(--text-slab);font:inherit;font-size:.85rem;font-weight:bold;line-height:1;cursor:pointer;}
.sr[aria-pressed=true]{color:#7fd17f;border-color:#7fd17f;}
.sr:disabled{opacity:.5;cursor:wait;}
.sr:focus-visible{outline:2px solid #7fb8ff;outline-offset:2px;}
  /* in telefon (sub 600 px) steaua, "Ghid" si "Vezi live" trec pe un rand sub canal: langa el luau doua treimi din
     rand si numele ramanea intr-o coloana ingusta, rupt in mijlocul cuvintelor; mai mult loc intre canale decat intre
     canal si butoanele lui, ca sa se vada al cui e randul de butoane */
  @media (max-width:599px){
    .lista li.cu-ghid{flex-wrap:wrap;gap:4px;margin-bottom:14px;}
    .lista li.cu-ghid .canal{flex:1 1 100%;}
    .lista li.cu-ghid .stea{flex:0 0 auto;}
    .lista li.cu-ghid .sr{flex:0 0 auto;}
    .lista li.cu-ghid .ghid{flex:1 1 0;min-width:0;}
  }
  .marcaj{padding:12px 4px 4px;color:var(--text-slab);font-size:.85rem;text-transform:uppercase;letter-spacing:.04em;overflow-wrap:anywhere;}
  .canal{display:flex;gap:10px;align-items:flex-start;width:100%;min-height:56px;padding:10px 12px;background:var(--panou);border:1px solid var(--bordura);border-radius:10px;color:var(--text);font:inherit;text-align:left;cursor:pointer;}
  .canal:focus-visible,.buton:focus-visible,.grup summary:focus-visible,.grup .optiuni input:focus-visible+.casuta,.file button:focus-visible{outline:2px solid #7fb8ff;outline-offset:2px;}
  .canal.pornit{border-color:var(--verde);box-shadow:inset 4px 0 0 var(--verde);}
  .canal.trimis{opacity:.6;}
  .nr{flex:0 0 auto;min-width:1.9em;text-align:right;color:var(--text-slab);font-variant-numeric:tabular-nums;padding-top:1px;}
  .sigla{flex:0 0 auto;width:56px;height:34px;object-fit:contain;background:#0f1216;border-radius:4px;}
  .corp{flex:1 1 auto;min-width:0;display:block;}
  .linie{display:flex;flex-wrap:wrap;gap:2px 8px;align-items:baseline;min-width:0;}
  /* numele se rupe numai intre cuvinte; un singur cuvant mai lung decat tot randul se rupe ca ultima scapare */
  .nume{flex:1 1 100%;font-weight:bold;min-width:0;overflow-wrap:break-word;}
  .sursa-icon{width:1.2em;height:1.2em;flex:none;vertical-align:middle;fill:currentColor;}
  .semne{color:var(--text-slab);font-size:.8rem;white-space:nowrap;}
  .semne.deosebire{color:#f5b83d;font-weight:bold;}
  /* transponderul canalului (LCF 0.7.5), ca randul de sub lista de pe televizor: mic si gri, ca celelalte semne, pe
     fiecare rand (nimic numai la trecerea mouse-ului, telefonul nu are cursor) */
  .semne.tp{font-variant-numeric:tabular-nums;}
.semne.ref{font-variant-numeric:tabular-nums;white-space:normal;overflow-wrap:anywhere;}
  .eticheta{background:var(--verde);color:#fff;border-radius:6px;padding:1px 7px;font-size:.78rem;white-space:nowrap;}
  .eticheta.transmis{background:#46cee2;color:#0b1020;font-weight:bold;}
  .eticheta.dvbi{background:#374ea1;color:#fff;}
  .eticheta.iptv{background:#2a3350;color:#e6ebf5;}
  .eticheta.iptv.rau{background:#9f1313;color:#fff;}
  .eticheta.transmis::before{content:"";display:inline-block;width:1.15em;height:1.15em;margin-right:4px;vertical-align:-.2em;background:linear-gradient(to bottom,#46cee2 0 30%,transparent 30% 70%,#46cee2 70%),radial-gradient(circle closest-side,#0b1020 0 22%,transparent 24% 44%,#0b1020 46% 60%,transparent 62% 78%,#0b1020 80% 94%,transparent 96%);}
  .em{display:flex;gap:8px;min-width:0;font-size:.9rem;line-height:1.35;margin-top:3px;}
  .em.urm{color:var(--text-slab);}
  .em .o{flex:0 0 auto;font-variant-numeric:tabular-nums;color:var(--text-slab);}
  .em .t{min-width:0;overflow:hidden;white-space:nowrap;}
  .progres{display:block;height:4px;background:#2a2f38;border-radius:2px;margin:5px 0 1px;overflow:hidden;}
  .progres i{display:block;height:100%;width:0;border-radius:inherit;
    background:linear-gradient(90deg,var(--bine-plin,#4fd18b),
      var(--atentie-plin,#f1c40f),var(--rosu,#e5484d));}
  .nota{color:var(--text-slab);font-size:.85rem;margin:8px 0 0;line-height:1.45;}
  #capat{height:1px;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none !important;}
  .gol-flux{margin:12px 0;padding:14px 16px;border:1px solid var(--bordura);border-radius:8px;background:#1b2029;}
  .gol-flux p{margin:0 0 12px;white-space:pre-line;line-height:1.45;}
  .gol-flux a.buton{display:inline-flex;align-items:center;text-decoration:none;}
  .lista li.grupa{margin:0 0 8px;}
  .toate-grupele{margin:0 0 8px;}
  .toate-grupele .buton{width:100%;text-align:left;}
  .antet{display:flex;align-items:center;gap:12px;width:100%;min-height:52px;padding:8px 14px;background:#1b2029;border:1px solid var(--bordura);border-radius:10px;color:var(--text);font:inherit;font-weight:bold;text-align:left;cursor:pointer;}
  .antet .semn{flex:0 0 auto;width:9px;height:9px;margin:0 4px 0 2px;border-right:2px solid #f5b83d;border-bottom:2px solid #f5b83d;transform:rotate(-45deg);}
  .antet[aria-expanded=true]{border-color:#f5b83d;}
  .antet[aria-expanded=true] .semn{transform:rotate(45deg);margin-top:-5px;}
  .antet .nume-grupa{flex:1 1 auto;min-width:0;overflow-wrap:anywhere;}
  .antet .nr-grupa{flex:0 0 auto;color:var(--text-slab);font-weight:normal;font-size:.88rem;}
  .antet:focus-visible{outline:2px solid #7fb8ff;outline-offset:2px;}
  #lista [hidden],#satelitInapoi[hidden]{display:none;}
  .grupa-canale{margin:6px 0 0 12px;}
  .grupa-incarca{color:var(--text-slab);font-size:.85rem;padding:6px 4px;}
  #mesaj{position:fixed;left:calc(16px + var(--cadru-stanga,0px));right:16px;bottom:calc(16px + var(--cadru-jos,0px));max-width:560px;margin:0 auto;background:#242a33;border:1px solid var(--bordura);border-radius:10px;padding:12px 14px;line-height:1.4;box-shadow:0 6px 24px rgba(0,0,0,.4);z-index:5;}
  @media (min-width:600px){
    .nume{flex:0 1 auto;}
    .eticheta{margin-left:auto;}
    .eticheta.transmis:not(.ascuns) + .eticheta{margin-left:0;}
    .nr{min-width:2.6em;}
    .comenzi{grid-template-columns:220px minmax(0,1fr);}
    .cauta{grid-column:1 / -1;}
  }
  @media (min-width:900px){
    .comenzi{grid-template-columns:200px minmax(0,1fr) minmax(0,1.3fr);}
    .cauta{grid-column:auto;}
  }
__APARATE_STIL__
__LIVE_STIL__
</style>
<style id="stilProgres">__STIL_PROGRES__</style>
</head>
<body>
<main>
<div class="sus">
  <h1>Canale</h1>
  <p id="reparatie-buchete" role="status" hidden></p>
  <div class="pe-tv" id="peTv" aria-live="polite"></div>
  <details class="recente" id="recente"><summary>Canale recente</summary><ol id="recenteLista"></ol></details>
  <details class="recente" id="reteleListe"><summary>Listele rețelelor</summary><ol id="reteleListeRanduri"></ol></details>
  <button type="button" class="leg-editor" id="redenumesteBuchet" hidden>Redenumește buchetul</button>
  <a class="leg-editor" href="/channel-editor#buchet-nou">Creează buchet nou</a>
  <a class="leg-editor" href="/channel-editor">Editează lista de canale</a>
  <label class="fereastra-iptv" id="fereastraIptvEt" hidden><input type="checkbox" id="fereastraIptv"><span>Fereastra de încărcare la canalele IPTV</span></label>
  <label class="fereastra-iptv"><span>Deschide direct canalele satelitului</span><select id="satelitDirect"><option value="0">Nu</option><option value="1">Da</option></select></label>
</div>
<div class="bara-sus" id="baraSus">
<div class="comenzi">
  <div class="file" role="tablist" aria-label="Felul canalelor">
    <button type="button" role="tab" id="filaTv" aria-selected="true">TV</button>
    <button type="button" role="tab" id="filaRadio" aria-selected="false">Radio</button>
  </div>
  <select id="buchet" aria-label="Lista de canale"></select>
  <div class="cauta">
    <input id="text" type="search" maxlength="40" placeholder="Caută după nume" autocomplete="off" aria-label="Caută după nume">
    <button type="button" class="buton" id="butonFiltre" aria-expanded="false" aria-controls="panouFiltre">Filtre<span class="nrf" id="nrFiltre"></span></button>
  </div>
</div>
<aside id="panouFiltre" aria-label="Filtre">
  <div id="grupuri"></div>
  <button type="button" class="buton" id="stergeFiltre">Șterge filtrele</button>
  <p class="nota">În aceeași grupă opțiunile bifate se adună cu «sau», între grupe cu «și». Numărul arată câte canale ar rămâne cu opțiunea bifată.</p>
</aside>
</div>
<div class="asezare">
  <section>
    <div class="bara">
      <button type="button" class="buton" id="satelitInapoi" hidden>Înapoi la sateliți</button>
      <span class="numar" id="numar">Se citește lista...</span>
      <span>
        <button type="button" class="buton ascuns" id="inToate"></button>
        <button type="button" class="buton ascuns" id="laAcum">Canalul de pe televizor</button>
        <button type="button" class="buton" id="exportM3u" title="Lista așa cum e aleasă și filtrată acum, pentru VLC, Kodi sau alt player din casă">__L_exporta__</button>
        <button type="button" class="buton" id="aparatFix">__A_din_canale__</button>
        <a class="buton" id="laPlaylisturi" href="/playlists">__A_playlisturi__</a>
      </span>
    </div>
    <div class="gol-flux ascuns" id="golFlux"><p id="golFluxText"></p><a class="buton" id="golFluxLeg" href="/scan">Caută acum</a></div>
    <ol class="lista" id="lista"></ol>
    <div id="capat"></div>
    <p class="nota" id="subsol"></p>
  </section>
</div>
</main>
<div id="mesaj" class="ascuns" role="status" aria-live="polite"></div>
__LIVE_DIALOG__
__APARATE_DIALOG__
<script src="/tv/player.js"></script>
<script>
var CFG = __CONFIG__;
var PAGINA = 100, PAGINA_GRUPA = 100;
var S = {transmise: [], tip: "tv", buchet: null, text: "", ales: {}, randuri: [], gata: true, urm: 0, gen: 0, incarca: false,
  filtreEl: {}, semnFiltre: null,
  epg: {}, el: {}, coada: [], epgInCurs: false, ofset: 0, acum: null, acumPoz: -1, pornire: false, grupuri: [],
  fundal: 0, grupat: false, grupe: [], deschise: {}, grupaAcum: null, elGrupe: {}, spreAcum: false, coadaGrupe: [],
  grupaInCurs: false, grupaAcumPoz: -1, bucheteGen: 0, versiuneGrupe: null};
// emisiunile se cer numai pentru randurile care ajung aproape de ecran (o grupa inchisa sau toate grupele deschise nu
// cer sute de canale deodata)
var VEDERE = window.IntersectionObserver ? new IntersectionObserver(function(intrari){
  var cer = [];
  intrari.forEach(function(x){
    if(!x.isIntersecting){ return; }
    VEDERE.unobserve(x.target);
    var e = x.target.getAttribute("data-e");
    if(e && !S.epg.hasOwnProperty(e)){ cer.push(e); }
  });
  cereEpg(cer);
}, {rootMargin: "600px"}) : null;
// paginile listei tinute minte in browser (cheia = cererea), ca trecerea la toata lista sa nu mai astepte receptorul
var MEMORIE = {}, MEMORIE_MS = 15000;
function dinMemorie(q){ var x = MEMORIE[q]; return (x && Date.now() - x.t < MEMORIE_MS) ? x.d : null; }
function tineMinte(q, d){
  if(d && d.result && !d.pregatire){
    MEMORIE[q] = {t: Date.now(), d: d};
    while(Object.keys(MEMORIE).length > 16){ delete MEMORIE[Object.keys(MEMORIE)[0]]; }
  }
}
var ceasText = null, ceasMesaj = null, ceasFiltre = null;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda, date){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
// Fiecare raspuns vine imediat. Pregatirea intreaga ramane pe receptor intre doua intrebari, chiar la index rece;
// un raspuns vechi nu poate porni alta intrebare dupa schimbarea cautarii, filei sau listei.
// dupa 5 s de pregatire (prima deschidere dupa repornirea receptorului: indexul celor zeci de mii de canale se face o data,
// ~40 s pe receptorul de probe cu 35 552 de canale), randul de sus spune ce se intampla si cat a trecut; la sfarsit revine textul de dinainte
var PREGATIRE_LUNGA = "Receptorul pregătește lista de canale (%s s). Prima dată după o repornire durează mai mult; după aceea lista se deschide în câteva secunde.";
function cerereLista(cale, activ){
  cale += (cale.indexOf("?") === -1 ? "?" : "&") + "progres=1";
  var inceput = Date.now(), vechi = null, scris = "";
  function inapoi(){
    var n = $("numar");
    if(vechi !== null && n && n.textContent === scris){ n.textContent = vechi; }
    vechi = null;
  }
  function pas(){
    if(activ && !activ()){ inapoi(); return Promise.resolve(null); }
    return cerere(cale).then(function(d){
      if(activ && !activ()){ inapoi(); return null; }
      if(!d.pregatire && !d.ocupat){ inapoi(); return d; }
      var sec = Math.round((Date.now() - inceput) / 1000), n = $("numar");
      if(d.pregatire && sec >= 5 && n){
        if(vechi === null){ vechi = n.textContent; }
        scris = PREGATIRE_LUNGA.replace("%s", sec);
        n.textContent = scris;
      }
      return new Promise(function(resolve){ setTimeout(resolve, Math.max(100, Math.min(1000, d.dupa_ms || 200))); }).then(pas);
    }, function(e){ inapoi(); throw e; });
  }
  return pas();
}
function el(tag, clasa, text){
  var e = document.createElement(tag);
  if(clasa){ e.className = clasa; }
  if(text !== undefined && text !== null){ e.textContent = text; }
  return e;
}
function gol(e){ while(e.firstChild){ e.removeChild(e.firstChild); } }
function acumReceptor(){ return Date.now() / 1000 + S.ofset; }
function potriveste(ora){ if(ora){ S.ofset = ora - Date.now() / 1000; } }
function mesaj(text, eroare){
  var m = $("mesaj");
  m.textContent = text || "";
  m.classList.toggle("eroare", !!eroare);
  m.classList.toggle("ascuns", !text);
  if(ceasMesaj){ clearTimeout(ceasMesaj); }
  if(text){ ceasMesaj = setTimeout(function(){ m.classList.add("ascuns"); }, 4000); }
}
function buchetActiv(){ return S.text ? "toate" : (S.buchet || "toate"); }
function parametri(de_la){
  var q = new URLSearchParams();
  q.set("fila", S.tip);
  q.set("buchet", buchetActiv());
  if(S.text){ q.set("text", S.text); }
  Object.keys(S.ales).forEach(function(g){ if(S.ales[g].length){ q.set(g, S.ales[g].join(",")); } });
  q.set("de_la", de_la);
  q.set("cate", PAGINA);
  return q;
}
function numarFiltre(){
  var n = 0;
  Object.keys(S.ales).forEach(function(g){ n += S.ales[g].length; });
  $("nrFiltre").textContent = n ? String(n) : "";
}
function arataFila(){
  $("filaTv").setAttribute("aria-selected", S.tip === "tv" ? "true" : "false");
  $("filaRadio").setAttribute("aria-selected", S.tip === "radio" ? "true" : "false");
}
function incarcaBuchete(doarCitire, pastreaza){
  var gen = ++S.bucheteGen, tip = S.tip;
  S.gen += 1; S.fundal += 1;
  arataFila();
  $("numar").textContent = "Se citește lista...";
  return cerereLista("/api/channels-bouquets?fila=" + tip, function(){ return gen === S.bucheteGen && tip === S.tip; }).then(function(d){
    if(!d || gen !== S.bucheteGen){ return; }
    if(!d.result){ $("numar").textContent = d.message || "Listele nu s-au putut citi."; return; }
    $("reparatie-buchete").textContent = d.reparatie_buchete || "";
    $("reparatie-buchete").hidden = !d.reparatie_buchete;
    var s = $("buchet"); gol(s);
    d.buchete.forEach(function(b){
      var o = el("option", "", b.nume + " (" + b.numar + ")"); o.value = b.id; o.dataset.nume = b.nume; s.appendChild(o);
    });
    // Initial vin numai antetele din lista receptorului. Randurile se cer cand omul deschide grupa.
    var ales = pastreaza && d.buchete.some(function(b){ return b.id === S.buchet; }) ? S.buchet : "toate";
    S.buchet = ales;
    s.value = ales;
    incarcaLista();
    if(!doarCitire){ reparaBuchetele(); }
  }).catch(function(){ if(gen === S.bucheteGen){ $("numar").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; } });
}
function reparaBuchetele(){
  if(S.reparatieInceputa){ return; }
  S.reparatieInceputa = true;
  var inceput = Date.now();
  function arata(text){
    $("reparatie-buchete").textContent = text || "";
    $("reparatie-buchete").hidden = !text;
  }
  function pas(d){
    if(!d.result){ arata(d.reparatie_buchete || d.message); return; }
    if(d.ocupat){
      if(Date.now() - inceput > 60000){ arata("Verificarea buchetelor continuă pe receptor. Reîncarcă pagina mai târziu."); return; }
      return new Promise(function(gata){ setTimeout(gata, 250); }).then(function(){
        return cerere("/api/channels-bouquet-repair-status").then(pas);
      });
    }
    MEMORIE = {};
    return incarcaBuchete(true, true);
  }
  return cerere("/api/channels-repair-bouquets", "POST").then(pas).catch(function(){
    arata("Nu am putut afla rezultatul verificării buchetelor. Reîncarcă pagina.");
  });
}
function cuFiltre(){ return Object.keys(S.ales).some(function(g){ return S.ales[g].length; }); }
// "Toate canalele" fara text si fara filtre = pe grupe; altfel lista plata, peste toate canalele listei alese
function eGrupat(){ return S.buchet === "toate" && !S.text && !cuFiltre(); }
function incarcaLista(){
  inapoiSatelit(false);
  arataRedenumire();
  S.gen += 1;
  S.fundal += 1;
  S.inceput = 0; S.inainteEl = null;
  S.randuri = []; S.gata = false; S.urm = 0; S.el = {}; S.coada = []; S.elGrupe = {}; S.coadaGrupe = [];
  S.grupaInCurs = false;
  if(VEDERE){ VEDERE.disconnect(); }
  gol($("lista"));
  $("subsol").textContent = "";
  $("numar").textContent = "Se citește lista...";
  S.grupat = eGrupat();
  if(S.grupat){ incarcaGrupele(S.gen); } else { pagina(0, S.gen); }
}
function incarcaGrupele(gen){
  S.incarca = true;
  var q = new URLSearchParams();
  q.set("fila", S.tip); q.set("buchet", "toate"); q.set("grupe", "1");
  return cerereLista("/api/channels-list?" + q.toString(), function(){ return gen === S.gen; }).then(function(d){
    if(!d || gen !== S.gen){ return; }
    S.incarca = false;
    S.gata = true;
    if(!d.result){ $("numar").textContent = d.message || "Lista nu s-a putut citi."; return; }
    potriveste(d.ora);
    primaPagina(d);
    S.grupe = d.grupe || [];
    S.versiuneGrupe = d.versiune_grupe;
    S.numaiRadio = d.numai_radio || [];
    S.grupaAcum = d.acum_grupa || null;
    S.grupaAcumPoz = typeof d.acum_grupa_poz === "number" ? d.acum_grupa_poz : -1;
    $("laAcum").classList.toggle("ascuns", !S.grupaAcum);
    S.parinti = d.parinti || [];
    deseneazaGrupele();
    if(S.spreAcum && S.grupaAcum){ S.deschise[S.grupaAcum] = true; }
    S.grupe.forEach(function(g){ if(S.deschise[g.g]){ deschideGrupa(g.g); } });
    arataToate();
  }).catch(function(){
    if(gen !== S.gen){ return; }
    S.incarca = false;
    $("numar").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.";
  });
}
function deseneazaGrupele(){
  var l = $("lista");
  gol(l);
  S.elGrupe = {};
  if(S.grupe.length > 1){
    var li = el("li", "toate-grupele");
    var b = el("button", "buton"); b.type = "button"; b.id = "toateGrupele";
    b.addEventListener("click", comutaToate);
    li.appendChild(b);
    l.appendChild(li);
  }
  // pozitiile numai cu radio, fiecare la locul ei intre sateliti; clicul duce pe fila Radio, ca OK pe randul de pe televizor
  function randuriRadio(inainte){
    (S.numaiRadio || []).forEach(function(r){
      if(r.inainte_de !== inainte){ return; }
      var li = el("li", "grupa numai-radio");
      var b = el("button", "antet"); b.type = "button";
      b.appendChild(el("span", "nume-grupa", r.text));
      b.addEventListener("click", function(){ $("filaRadio").click(); });
      li.appendChild(b); l.appendChild(li);
    });
  }
  var parinti = {};
  (S.parinti || []).forEach(function(p){
    var li = el("li", "grupa furnizor"), b = el("button", "antet"); b.type = "button";
    b.setAttribute("aria-expanded", "false");
    b.appendChild(el("span", "semn")); b.appendChild(el("span", "nume-grupa", p.nume));
    b.appendChild(el("span", "nr-grupa", p.nt || String(p.n)));
    var ol = el("ol", "lista grupa-canale ascuns");
    b.addEventListener("click", function(){
      var deschis = b.getAttribute("aria-expanded") !== "true";
      b.setAttribute("aria-expanded", deschis ? "true" : "false"); ol.classList.toggle("ascuns", !deschis);
      if(!deschis){ S.grupe.forEach(function(g){ if(g.p === p.g){ inchideGrupa(g.g); } }); arataToate(); }
    });
    li.appendChild(b); li.appendChild(ol); parinti[p.g] = {li: li, b: b, ol: ol};
  });
  S.grupe.forEach(function(g){
    randuriRadio(g.g);
    var parinte = parinti[g.p], tinta = parinte ? parinte.ol : l;
    if(parinte && !parinte.li.parentNode){ l.appendChild(parinte.li); }
    var li = el("li", "grupa");
    var b = el("button", "antet"); b.type = "button"; b.setAttribute("aria-expanded", "false");
    b.appendChild(el("span", "semn"));
    b.appendChild(el("span", "nume-grupa", g.nume));
    b.appendChild(el("span", "nr-grupa", g.nt || String(g.n)));
    var ol = el("ol", "lista grupa-canale ascuns");
    b.addEventListener("click", function(){ comutaGrupa(g.g); });
    li.appendChild(b); li.appendChild(ol); tinta.appendChild(li);
    var start = g.g === S.grupaAcum && S.grupaAcumPoz >= 0 ? Math.floor(S.grupaAcumPoz / PAGINA_GRUPA) * PAGINA_GRUPA : 0;
    S.elGrupe[g.g] = {g: g, b: b, ol: ol, parinte: parinte, incarcat: false, cerut: false, deLa: start, urm: start, gata: false};
  });
  randuriRadio(null);
  arataToate();
}
function toateDeschise(){ return S.grupe.length > 0 && S.grupe.every(function(g){ return S.deschise[g.g]; }); }
function arataToate(){
  var b = $("toateGrupele");
  if(b){ b.textContent = toateDeschise() ? "Închide ceilalți sateliți" : "Deschide toate canalele pe toți sateliții"; }
}
function comutaGrupa(k){
  if($("satelitDirect").value === "1" && /^[0-9]+$/.test(k) && Number(k) < 3600){
    deschideSatelit(k); return;
  }
  if(S.deschise[k]){ inchideGrupa(k); } else { deschideGrupa(k); }
  arataToate();
}
function deschideSatelit(k){
  var o = S.elGrupe[k];
  if(!o || S.satelitDeschis){ return; }
  S.satelitDeschis = {k:k, deschis:!!S.deschise[k], scroll:window.scrollY, numar:$("numar").textContent};
  $("numar").textContent = o.g.nume + " · " + (o.g.nt || String(o.g.n));
  Array.from($("lista").children).forEach(function(li){ li.hidden = li !== o.b.parentNode; });
  o.b.hidden = true;
  $("satelitInapoi").hidden = false;
  deschideGrupa(k);
  $("satelitInapoi").focus();
}
function inapoiSatelit(focus){
  var v = S.satelitDeschis;
  if(!v){ return; }
  var o = S.elGrupe[v.k];
  Array.from($("lista").children).forEach(function(li){ li.hidden = false; });
  if(o){ o.b.hidden = false; if(!v.deschis){ inchideGrupa(v.k); } }
  $("satelitInapoi").hidden = true;
  $("numar").textContent = v.numar;
  S.satelitDeschis = null;
  arataToate();
  if(focus && o){ o.b.focus(); window.scrollTo(0, v.scroll); }
}
$("satelitInapoi").addEventListener("click", function(){ inapoiSatelit(true); });
document.addEventListener("keydown", function(e){
  if(e.key === "Escape" && S.satelitDeschis){ e.preventDefault(); inapoiSatelit(true); }
});
// butonul de sus: deschide toate grupele (fiecare isi cere prima pagina, pe rand, prin coada grupelor) sau le inchide pe toate
// afara de grupa canalului de pe televizor
function comutaToate(){
  if(toateDeschise()){
    S.grupe.forEach(function(g){ if(g.g !== S.grupaAcum){ inchideGrupa(g.g); } });
  } else {
    S.grupe.forEach(function(g){ if(!S.deschise[g.g]){ deschideGrupa(g.g); } });
  }
  arataToate();
}
function inchideGrupa(k){
  var o = S.elGrupe[k];
  S.deschise[k] = false;
  if(!o){ return; }
  o.b.setAttribute("aria-expanded", "false");
  o.ol.classList.add("ascuns");
}
function deschideGrupa(k){
  var o = S.elGrupe[k];
  S.deschise[k] = true;
  if(!o){ return; }
  if(o.parinte){ o.parinte.b.setAttribute("aria-expanded", "true"); o.parinte.ol.classList.remove("ascuns"); }
  o.b.setAttribute("aria-expanded", "true");
  o.ol.classList.remove("ascuns");
  if(o.incarcat){ if(k === S.grupaAcum && S.spreAcum){ aduAcum(); } return; }
  cereGrupaPagina(k, false);
}
// randurile unei grupe, pagina cu pagina, o grupa odata (receptorul primeste cel mult o cerere de grupa deodata);
// fiecare deschidere cere o singura pagina; continuarea se cere prin butoanele de la capetele paginii
function cerereGrupa(tip, k, de_la, gen){
  var q = new URLSearchParams();
  q.set("fila", tip); q.set("buchet", "toate"); q.set("grupa", k); q.set("de_la", de_la); q.set("cate", PAGINA_GRUPA);
  q.set("versiune_grupe", S.versiuneGrupe || "");
  var cheie = q.toString(), m = dinMemorie(cheie);
  return (m ? Promise.resolve(m) : cerereLista("/api/channels-list?" + cheie, function(){ return gen === S.gen && S.deschise[k]; })).then(function(d){
    if(!m && gen === S.gen){ tineMinte(cheie, d); }
    return d;
  });
}
function cereGrupaPagina(k, inainte){
  var o = S.elGrupe[k];
  if(!o || o.cerut){ return; }
  o.cerut = true;
  o.incarcare = el("li", "grupa-incarca", "Se citesc canalele...");
  o.ol.appendChild(o.incarcare);
  S.coadaGrupe.push({k: k, deLa: inainte ? Math.max(0, o.deLa - PAGINA_GRUPA) : o.urm, inainte: inainte});
  pompaGrupe();
}
function butoaneGrupa(k, o){
  [o.inainte, o.mai].forEach(function(b){ if(b && b.parentNode){ b.parentNode.removeChild(b); } });
  o.inainte = o.mai = null;
  function buton(text, inainte){
      var li = el("li", "grupa-incarca"), b = el("button", "buton hds-derulant", text); b.type = "button";
    b.addEventListener("click", function(){ cereGrupaPagina(k, inainte); }); li.appendChild(b); return li;
  }
  if(o.deLa > 0){ o.inainte = buton("Canalele anterioare", true); o.ol.insertBefore(o.inainte, o.ol.firstChild); }
  if(!o.gata){ o.mai = buton("Mai multe canale", false); o.ol.appendChild(o.mai); }
}
function pompaGrupe(){
  if(S.grupaInCurs || !S.coadaGrupe.length){ return; }
  var lucru = S.coadaGrupe.shift(), k = lucru.k, o = S.elGrupe[k], gen = S.gen, de_la = lucru.deLa;
  if(!o || !S.deschise[k]){ if(o){ o.cerut = false; if(o.incarcare){ o.incarcare.remove(); } } pompaGrupe(); return; }
  S.grupaInCurs = true;
  function gata(){ S.grupaInCurs = false; pompaGrupe(); }
  cerereGrupa(S.tip, k, de_la, gen).then(function(d){
      if(gen !== S.gen){ return; }
      if(!d){ o.cerut = false; if(o.incarcare){ o.incarcare.remove(); } gata(); return; }
      if(d.result && d.versiune_grupe !== S.versiuneGrupe){ incarcaLista(); return; }
      if(o.incarcare && o.incarcare.parentNode){ o.incarcare.parentNode.removeChild(o.incarcare); }
      o.cerut = false;
      if(!d.result){
        mesaj(d.message || "Grupa nu s-a putut citi.", true);
        butoaneGrupa(k, o); gata(); return;
      }
      potriveste(d.ora);
      var fragment = document.createDocumentFragment();
      deseneaza(d.randuri, fragment);
      if(lucru.inainte){ o.ol.insertBefore(fragment, o.ol.firstChild); o.deLa = de_la; }
      else { o.ol.appendChild(fragment); o.urm = de_la + d.randuri.length; o.gata = d.gata || !d.randuri.length; }
      o.incarcat = true;
      butoaneGrupa(k, o);
      if(k === S.grupaAcum && S.spreAcum && S.deschise[k]){ aduAcum(); }
      gata();
    }).catch(function(){
      if(gen !== S.gen){ return; }
      o.cerut = false;
      if(o.incarcare && o.incarcare.parentNode){ o.incarcare.parentNode.removeChild(o.incarcare); }
      mesaj("Receptorul nu răspunde.", true); butoaneGrupa(k, o);
      gata();
    });
}
function aduAcum(){
  S.spreAcum = false;
  var o = S.acum && S.el[S.acum] && S.el[S.acum].filter(function(x){ return x.b.offsetParent !== null; })[0];
  if(o){ o.b.scrollIntoView({block: "center"}); o.b.focus({preventScroll: true}); }
}
function pagina(de_la, gen, inainte){
  S.incarca = true;
  var q = parametri(de_la).toString(), m = dinMemorie(q);
  return (m ? Promise.resolve(m) : cerereLista("/api/channels-list?" + q, function(){ return gen === S.gen; })).then(function(d){
    if(!m && gen === S.gen){ tineMinte(q, d); }
    if(!d || gen !== S.gen){ return; }
    S.incarca = false;
    if(!d.result){ $("numar").textContent = d.message || "Lista nu s-a putut citi."; S.gata = true; return; }
    potriveste(d.ora);
    if(de_la === 0){ primaPagina(d); }
    var fragment = document.createDocumentFragment();
    deseneaza(d.randuri, fragment);
    if(inainte){ $("lista").insertBefore(fragment, $("lista").firstChild); S.inceput = de_la; }
    else { $("lista").appendChild(fragment); S.urm = de_la + d.randuri.length; S.gata = d.gata; }
    if(S.inainteEl && S.inainteEl.parentNode){ S.inainteEl.parentNode.removeChild(S.inainteEl); }
    S.inainteEl = null;
    if(S.inceput > 0){
      var li = el("li", "grupa-incarca"), b = el("button", "buton", "Canalele anterioare"); b.type = "button";
      b.addEventListener("click", function(){ if(!S.incarca){ pagina(Math.max(0, S.inceput - PAGINA), S.gen, true); } });
      li.appendChild(b); $("lista").insertBefore(li, $("lista").firstChild); S.inainteEl = li;
    }
    if(S.gata){ $("subsol").textContent = d.canale ? "Sfârșitul listei." : ""; }
    butonMaiMulte();
  }).catch(function(){
    if(gen !== S.gen){ return; }
    S.incarca = false;
    $("numar").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.";
    butonMaiMulte();
  });
}
function cautaListeDvbi(adresa){
  var leg = $("golFluxLeg");
  leg.textContent = "…";
  cerere(adresa, "POST").then(function(r){
    if(r && r.message){ $("golFluxText").textContent = r.message; }
    setTimeout(function(){ MEMORIE = {}; incarcaLista(); }, 25000);
  }).catch(function(){ $("golFluxText").textContent = "Receptorul nu răspunde."; });
}
function primaPagina(d){
  S.numarLista = d.canale || 0;
  $("numar").textContent = (S.text || Object.keys(S.ales).some(function(g){ return S.ales[g].length; })) ? d.gasite : d.numar;
  if(d.grupuri){ S.grupuri = d.grupuri; construiesteGrupuri(d.grupuri); }
  var b = $("inToate");
  if(d.in_toate !== undefined && d.buchet !== "toate"){
    b.textContent = "Caută în toate canalele (" + d.in_toate + ")";
    b.classList.remove("ascuns");
  } else { b.classList.add("ascuns"); }
  S.acumPoz = d.acum_poz;
  $("laAcum").classList.toggle("ascuns", !(d.acum_poz >= 0));
  $("golFlux").classList.toggle("ascuns", !d.gol_text);
  if(d.gol_text){
    $("golFluxText").textContent = d.gol_text;
    var leg = $("golFluxLeg");
    leg.href = d.gol_legatura;
    if(d.gol_buton){ leg.textContent = d.gol_buton; }
    // DVB-I: cautarea pornita chiar de aici; lista se cere din nou dupa ce receptorul a terminat
    leg.onclick = d.gol_cauta ? function(ev){ ev.preventDefault(); cautaListeDvbi(d.gol_cauta); } : null;
  }
  if(d.acum){ marcheaza(d.acum.cheie); }
  if(d.transmise){ marcheazaTransmise(d.transmise); }
}
function maiDeparte(){
  // Continuarea este ceruta explicit, inclusiv la cautare.
}
function butonMaiMulte(){
  var vechi = $("lista").querySelectorAll(".mai-lista");
  Array.prototype.forEach.call(vechi, function(e){ e.remove(); });
  if(S.gata){ return; }
  var li = el("li", "grupa-incarca mai-lista"), b = el("button", "buton hds-derulant", "Mai multe canale"); b.type = "button";
  b.addEventListener("click", function(){ if(!S.incarca){ b.disabled = true; pagina(S.urm, S.gen); } });
  li.appendChild(b); $("lista").appendChild(li);
}
// aceleasi grupe si optiuni ca pe ecran (s-au schimbat numai numerele, dupa o bifa): numerele se pun pe loc, iar lista
// deschisa ramane deschisa
function semnFiltre(grupuri){ return grupuri.map(function(g){ return g.g + ":" + g.optiuni.map(function(x){ return x.v; }).join(","); }).join("|"); }
function construiesteGrupuri(grupuri){
  var semn = semnFiltre(grupuri);
  if(semn === S.semnFiltre && $("grupuri").childNodes.length){
    // bifele vin tot de la receptor (si „Șterge filtrele” le scoate pe toate)
    var alese = {};
    grupuri.forEach(function(g){
      alese[g.g] = [];
      g.optiuni.forEach(function(x){
        if(x.ales){ alese[g.g].push(x.v); }
        var f = S.filtreEl[g.g + "|" + x.v];
        if(!f){ return; }
        f.cb.checked = !!x.ales;
        f.nr.textContent = String(x.n);
        f.l.classList.toggle("zero", x.n === 0 && !x.ales);
      });
    });
    S.ales = alese;
    grupuri.forEach(function(g){ if(S.filtreEl[g.g]){ S.filtreEl[g.g](); } });
    numarFiltre();
    $("stergeFiltre").disabled = !Object.keys(alese).some(function(k){ return alese[k].length; });
    return;
  }
  S.semnFiltre = semn;
  S.filtreEl = {};
  var c = $("grupuri"); gol(c);
  var ales = {};
  // o grupa = o lista derulanta cu casute: in grupa "sau" (mai multe bifate), intre grupe "si"
  grupuri.forEach(function(g){
    var d = el("details", "grup");
    var sum = el("summary");
    sum.appendChild(el("span", "titlu", g.titlu));
    var val = el("span", "valoare hds-derulant", "Selectează...");
    sum.appendChild(val);
    d.appendChild(sum);
    var o = el("div", "optiuni");
    function arata(){
      var l = S.ales[g.g] || [], nume = [];
      g.optiuni.forEach(function(x){ if(l.indexOf(x.v) !== -1){ nume.push(x.eticheta); } });
      val.textContent = !nume.length ? "Selectează..." : (nume.length <= 2 ? nume.join(", ") : nume.length + " alese");
      d.classList.toggle("ales", nume.length > 0);
    }
    g.optiuni.forEach(function(x){
      if(x.ales){ (ales[g.g] = ales[g.g] || []).push(x.v); }
      var l = el("label");
      var cb = el("input"); cb.type = "checkbox"; cb.checked = !!x.ales;
      l.appendChild(cb);
      l.appendChild(el("span", "casuta"));
      l.appendChild(el("span", "", x.eticheta));
      var nr = el("small", "", String(x.n));
      l.appendChild(nr);
      // o optiune cu 0 (nu ar ramane niciun canal) se vede, estompata
      l.classList.toggle("zero", x.n === 0 && !x.ales);
      S.filtreEl[g.g + "|" + x.v] = {l: l, nr: nr, cb: cb};
      cb.addEventListener("change", function(){
        var lista = S.ales[g.g] = S.ales[g.g] || [];
        var i = lista.indexOf(x.v);
        if(cb.checked && i === -1){ lista.push(x.v); }
        if(!cb.checked && i !== -1){ lista.splice(i, 1); }
        arata();
        numarFiltre();
        $("stergeFiltre").disabled = !Object.keys(S.ales).some(function(k){ return S.ales[k].length; });
        if(ceasFiltre){ clearTimeout(ceasFiltre); }
        ceasFiltre = setTimeout(incarcaLista, 400);
      });
      o.appendChild(l);
    });
    d.appendChild(o);
    S.filtreEl[g.g] = arata;
    // o singura lista deschisa odata
    d.addEventListener("toggle", function(){
      if(!d.open){ return; }
      Array.prototype.forEach.call(c.querySelectorAll("details.grup[open]"), function(x){ if(x !== d){ x.open = false; } });
      aseazaLista(sum, o);
    });
    c.appendChild(d);
    S.ales[g.g] = ales[g.g] || [];
    arata();
  });
  S.ales = ales;
  numarFiltre();
  $("stergeFiltre").disabled = !Object.keys(ales).length;
  if(!grupuri.length){ c.appendChild(el("p", "nota", "Lista aleasă nu are ce filtra.")); }
}
function cadruJos(){ return parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--cadru-jos")) || 0; }
// lista unei grupe peste continut: sub grupa, sau deasupra ei cand jos nu e loc; niciodata in afara ecranului (nici sub
// bara de jos a telefonului din teme)
function aseazaLista(sum, o){
  var r = sum.getBoundingClientRect(), H = window.innerHeight - cadruJos(), W = window.innerWidth;
  var lat = Math.min(Math.max(r.width, 220), W - 16);
  o.style.width = lat + "px";
  o.style.left = Math.max(8, Math.min(r.left, W - lat - 8)) + "px";
  var jos = H - r.bottom - 12, sus = r.top - 12;
  if(jos >= 200 || jos >= sus){
    o.style.top = (r.bottom + 4) + "px"; o.style.bottom = "auto"; o.style.maxHeight = Math.max(120, Math.min(320, jos)) + "px";
  } else {
    o.style.top = "auto"; o.style.bottom = (window.innerHeight - r.top + 4) + "px"; o.style.maxHeight = Math.max(120, Math.min(320, sus)) + "px";
  }
}
function inchideListeleFiltrelor(){
  Array.prototype.forEach.call(document.querySelectorAll("details.grup[open]"), function(x){ x.open = false; });
}
// randul filtrelor deschis nu iese din ecran: se deruleaza in el
function aseazaPanoul(){
  var p = $("panouFiltre");
  if(!p.classList.contains("deschis")){ return; }
  var r = p.getBoundingClientRect();
  p.style.maxHeight = Math.max(160, window.innerHeight - cadruJos() - r.top - 8) + "px";
}
// bara de sus se lipeste sub antetul cadrului (inaltimea lui difera dupa tema si latime)
function aseazaBara(){
  var a = document.querySelector(".hds-antet");
  var h = a ? Math.round(a.getBoundingClientRect().height) : 0;
  document.documentElement.style.setProperty("--canale-sus", h + "px");
  aseazaPanoul();
}
window.addEventListener("scroll", inchideListeleFiltrelor, {passive: true});
window.addEventListener("resize", function(){ inchideListeleFiltrelor(); aseazaBara(); });
$("panouFiltre").addEventListener("scroll", inchideListeleFiltrelor, {passive: true});
// un clic in afara listelor de filtre le inchide
document.addEventListener("click", function(e){
  Array.prototype.forEach.call(document.querySelectorAll("details.grup[open]"), function(x){ if(!x.contains(e.target)){ x.open = false; } });
});
// ---------------------------------------------------------------- Vezi live si playlisturile M3U (vezi_live_web.py)
__LIVE_JS__
// "Vezi live" pe un canal pe care transmisia nu-l poate lua fara televizor (receptor cu motor sau cu un singur tuner de
// satelit, canal de pe alta frecventa): televizorul trece pe el ca la clic pe rand (/api/channels-start, din lista
// aleasa; antena se poate roti, ca la orice zap), apoi imaginea urmeaza televizorul (player.js)
function mutaTv(ref){
  var q = new URLSearchParams();
  q.set("fila", S.tip); q.set("buchet", buchetActiv()); q.set("ref", ref);
  return cerere("/api/channels-start", "POST", q).then(function(d){
    if(d.result && d.acum){ MEMORIE = {}; marcheaza(d.acum.cheie); arataAcum(d.acum, null); setTimeout(citesteAcum, 1500); }
    return d;
  });
}
function textAles(){
  // numele listei alese si filtrele bifate, pentru numele fisierului si grupul din playlist
  var s = $("buchet"), parti = [];
  var b = s && s.selectedIndex >= 0 ? s.options[s.selectedIndex].textContent : "", k = b.lastIndexOf(" (");
  if(S.text && s && s.options){
    Array.prototype.forEach.call(s.options, function(o){ if(o.value === "toate"){ b = o.textContent; } });
    k = b.lastIndexOf(" (");
  }
  if(k > 0){ b = b.slice(0, k); }
  S.grupuri.forEach(function(g){
    (g.optiuni || []).forEach(function(x){ if((S.ales[g.g] || []).indexOf(x.v) !== -1){ parti.push(x.eticheta); } });
  });
  if(S.text){ parti.push(S.text); }
  return {lista: b, filtre: parti};
}
function exportaPlaylist(){
  var buton = $("exportM3u");
  buton.disabled = true;
  mesaj(TL.se_strange);
  // Receptorul parcurge selectia intreaga in felii. Corpul cererii ramane mic, indiferent cate canale sunt,
  // iar schimbarea cautarii intre timp nu schimba selectia deja trimisa pentru acest export.
  var q = parametri(0), t = textAles();
  q.delete("de_la"); q.delete("cate");
  q.set("grup", (t.lista || "HD Satelit").slice(0, 80));
  q.set("nume", ([t.lista].concat(t.filtre).filter(Boolean).join(" ") || "canale").slice(0, 80));
  Promise.resolve().then(function(){
    if(!window.HdsPlayer){ throw new Error(TL.fara_player); }
    return window.HdsPlayer.descarcaPlaylist(q, CFG.csrf, "/api/channels-export");
  }).then(function(fisier){ mesaj(TL.descarcat.replace("%s", fisier)); })
    .catch(function(e){ mesaj(e.message || TL.nu_s_a_facut, true); })
    .then(function(){ buton.disabled = false; });
}
$("exportM3u").addEventListener("click", exportaPlaylist);
// ---------------------------------------------------------------- adresa fixa pentru un aparat (aparate_web.py)
// lista si filtrele de acum devin sursa unui aparat din casa; adresele (cu cheia) se arata o singura data
var TA = __APARATE_TEXTE__, MAX_CANALE_APARAT = __APARATE_MAX__;
__APARATE_JS__
function deschideAparat(){
  if(S.tip !== "tv"){ mesaj(TA.numai_tv, true); return; }
  var t = textAles();
  aparatDeschide({eticheta: [t.lista].concat(t.filtre).filter(Boolean).join(", "), numar: S.numarLista,
    inapoi: $("aparatFix"), campuri: function(){
      var filtre = {};
      Object.keys(S.ales).forEach(function(g){ if(S.ales[g].length){ filtre[g] = S.ales[g]; } });
      return {sursa: "filtru", buchet: buchetActiv(), text: S.text || "", filtre: JSON.stringify(filtre)};
    }});
}
$("aparatFix").addEventListener("click", deschideAparat);
function randEmisiune(clasa){
  var d = el("span", "em " + clasa + " ascuns");
  d.appendChild(el("span", "o"));
  // titlul emisiunii care nu incape se deruleaza (hds-derulant, cadru_web.py): la randul de pe televizor, cu mouse-ul
  // sau cu focusul (butonul canalului are hds-derulant-rand)
  d.appendChild(el("span", "t hds-derulant"));
  return d;
}
function deseneaza(randuri, tinta){
  var l = tinta || $("lista");
  var cer = [];
  randuri.forEach(function(r){
    var i = S.randuri.length;
    S.randuri.push(r);
    var li = el("li");
    if(r.m){ li.className = "marcaj"; li.textContent = r.nume; l.appendChild(li); return; }
    var b = el("button", "canal hds-derulant-rand"); b.type = "button";
    b.appendChild(el("span", "nr", r.n ? String(r.n) : ""));
    if(r.s){
      var img = el("img", "sigla"); img.alt = ""; img.loading = "lazy"; img.decoding = "async";
      img.src = adresa("/api/channels-logo?p=" + encodeURIComponent(r.s));
      img.addEventListener("error", function(){ img.remove(); });
      b.appendChild(img);
    }
    var corp = el("span", "corp");
    var linie = el("span", "linie");
    linie.appendChild(el("span", "nume", r.nume));
    if(r.sursa_icon){
      var forme={satelit:"M3 5L11 13A8 8 0 0 1 3 5M8 9L13 3M11 2H15V5H11ZM7 12V15M4 15H11",cablu:"M6 3H10L13 6V10L10 13H6L3 10V6ZM6 1V3M10 13V15",terestru:"M8 1V15M1 4H15M3 7H13M5 10H11M5 15H11"};
      if(forme[r.sursa_icon]){
        var svg=document.createElementNS("http://www.w3.org/2000/svg","svg");svg.setAttribute("viewBox","0 0 16 16");svg.setAttribute("class","sursa-icon");svg.setAttribute("role","img");svg.setAttribute("aria-label",r.sursa_text||"");
        var path=document.createElementNS(svg.namespaceURI,"path");path.setAttribute("d",forme[r.sursa_icon]);path.setAttribute("fill","none");path.setAttribute("stroke","currentColor");path.setAttribute("stroke-width","1.5");svg.appendChild(path);linie.appendChild(svg);
      }
    }
    if(r.semne){ linie.appendChild(el("span", "semne", r.semne)); }
    // ce il deosebeste de randurile care arata la fel (frecventa si polarizarea, furnizorul sau SID-ul)
    if(r.d){ linie.appendChild(el("span", "semne deosebire", r.d)); }
    // transponderul (pozitia, frecventa si polarizarea), ca randul de sub lista de pe televizor
    if(r.tp){ linie.appendChild(el("span", "semne tp", r.tp)); b.title = r.tp; }
    // referinta canalului (0.7.7, SRF), din care se fac numele siglelor; pe un ecran ingust trece pe randul ei
    if(r.rf){ linie.appendChild(el("span", "semne ref", r.rf)); b.title = (b.title ? b.title + " · " : "") + r.rf; }
    if(r.pf){ linie.appendChild(el("span", "semne ref", r.pf)); }
    // semnul canalelor transmise acum in retea (TV in browser, player extern), ca in lista de pe televizor
    var tr = el("span", "eticheta transmis ascuns", "În rețea");
    tr.title = "Canalul e transmis acum în rețea (TV în browser sau un player extern)";
    linie.appendChild(tr);
    // DVB-I: canalul de satelit are si varianta de internet; la un canal DVB-I, starea lui din casa
    if(r.dvbi){ linie.appendChild(el("span", "eticheta dvbi", r.dvbi)); }
    if(r.iptv){ linie.appendChild(el("span", r.iptv_rau ? "eticheta iptv rau" : "eticheta iptv", r.iptv)); }
    var et = el("span", "eticheta ascuns", "Pe televizor");
    linie.appendChild(et);
    corp.appendChild(linie);
    var acum = randEmisiune("acum");
    var progres = el("span", "progres ascuns"); var umplut = el("i"); progres.appendChild(umplut);
    var urm = randEmisiune("urm");
    corp.appendChild(acum); corp.appendChild(progres); corp.appendChild(urm);
    b.appendChild(corp);
    b.addEventListener("click", function(){ porneste(r, b); });
    li.appendChild(b);
    var st = null, sr = null;
    if(r.ref){
      // steluta: canalul in Favorite sau scos de acolo (aceeasi functie ca tasta FAV de pe televizor)
      st = el("button", "stea"); st.type = "button";
      st.addEventListener("click", function(){ favorit(r, st, li); });
      li.appendChild(st);
      // canalul de pornire (0.7.5): ca MENU > Pornește pe acest canal pe televizor
      var pn = el("button", "stea pornire", "Pornire"); pn.type = "button";
      puneButonPornire(pn, r);
      pn.addEventListener("click", function(){ pornire(r, pn); });
      li.appendChild(pn);
      // Stream Relay (0.7.0): numai la canalele DVB; aceeasi lista ca meniul listei de pe televizor
      if(r.srp){
        sr = el("button", "sr", "SR"); sr.type = "button";
        sr.addEventListener("click", function(){ streamRelay(r, sr); });
        li.appendChild(sr);
      }
      // ghidul canalului (ghid_web.py): emisiunile si inregistrarea lor, pentru canalul acestui rand
      var g = el("a", "ghid", "Ghid");
      g.href = adresa("/guide?ref=" + encodeURIComponent(r.ref));
      g.setAttribute("aria-label", "Ghidul canalului " + (r.nume || ""));
      li.className = "cu-ghid";
      li.appendChild(g);
      // imaginea live a acestui canal, in fereastra de pe pagina (playerul comun, vezi_live_web.py); in titlul ferestrei
      // si ce il deosebeste de randurile care arata la fel
      li.appendChild(liveButon({ref: r.ref, nume: r.d ? r.nume + " (" + r.d + ")" : r.nume}, {mutaTv: mutaTv, radio: S.tip === "radio"}));
    }
    if(/^(1|4097):0:16:66:a000:217c:eeee0000:0:0:0:/i.test(r.ref || "")){
      var tris = el("button", "variante", "TRIS: rezervă de internet"); tris.type = "button";
      var tp = el("span", "lista-variante ascuns");
      var ts = el("span", "", ""); tp.appendChild(ts);
      [["Rezervă de internet: Da", "da"], ["Rezervă de internet: Nu", "nu"], ["Înapoi la DVB", "dvb"]].forEach(function(x){
        var bt = el("button", "varianta", x[0]); bt.type = "button";
        bt.addEventListener("click", function(){
          var q = new URLSearchParams(); q.set("ref", r.ref); q.set("actiune", x[1]);
          bt.disabled = true;
          cerere("/api/channels-tris-change", "POST", q).then(function(d){
            ts.textContent = d.activ ? "Rezervă de internet: Da" : "Rezervă de internet: Nu";
          }).catch(function(){ mesaj("Receptorul nu răspunde.", true); }).then(function(){ bt.disabled = false; });
        });
        tp.appendChild(bt);
      });
      var pg = el("a", "ghid", "Programul public TRIS"); pg.href = "https://www.teletris.it/palinsesto/";
      pg.target = "_blank"; pg.rel = "noopener"; tp.appendChild(pg);
      tris.addEventListener("click", function(){
        tp.classList.toggle("ascuns");
        cerere("/api/channels-tris").then(function(d){ ts.textContent = d.activ ? "Rezervă de internet: Da" : "Rezervă de internet: Nu"; }).catch(function(){});
      });
      li.appendChild(tris); li.appendChild(tp);
    }
    if(r.v && r.v.length){
      // celelalte variante ale canalului pe acelasi satelit, ascunse in lista: alegerea porneste pe televizor si ramane
      // cea aratata (ca MENU, "Alte variante", pe televizor)
      var va = el("button", "variante", "Alte variante (" + r.v.length + ")"); va.type = "button";
      va.setAttribute("aria-expanded", "false");
      var lv = el("span", "lista-variante ascuns");
      r.v.forEach(function(x){
        var bv = el("button", "varianta", x[1]); bv.type = "button";
        bv.addEventListener("click", function(){ porneste({ref: x[0]}, bv, true); });
        lv.appendChild(bv);
      });
      va.addEventListener("click", function(){
        var deschis = lv.classList.toggle("ascuns") === false;
        va.setAttribute("aria-expanded", deschis ? "true" : "false");
      });
      li.className = "cu-ghid";
      li.appendChild(va); li.appendChild(lv);
    }
    l.appendChild(li);
    var obiect = {b: b, et: et, tr: tr, acum: acum, urm: urm, progres: progres, umplut: umplut, r: r, i: i, st: st, sr: sr, li: li};
    if(st){ puneStea(obiect, r.f); }
    if(sr){ puneSr(obiect, r.sr); }
    (S.el[r.k] = S.el[r.k] || []).push(obiect);
    if(S.acum && r.k === S.acum){ marcheazaUnul(obiect, true); }
    if(S.transmise.indexOf(r.k) !== -1){ tr.classList.remove("ascuns"); }
    if(r.e){
      if(S.epg.hasOwnProperty(r.e)){ arataEpg(obiect); }
      else if(VEDERE){ li.setAttribute("data-e", r.e); VEDERE.observe(li); }
      else { cer.push(r.e); }
    }
  });
  cereEpg(cer);
}
function marcheazaUnul(o, da){
  o.b.classList.toggle("pornit", da);
  o.et.classList.toggle("ascuns", !da);
  if(da){ o.b.setAttribute("aria-current", "true"); } else { o.b.removeAttribute("aria-current"); }
}
function marcheaza(cheie){
  if(S.acum === cheie){ return; }
  if(S.acum && S.el[S.acum]){ S.el[S.acum].forEach(function(o){ marcheazaUnul(o, false); }); }
  S.acum = cheie;
  if(cheie && S.el[cheie]){ S.el[cheie].forEach(function(o){ marcheazaUnul(o, true); }); }
}
function marcheazaTransmise(l){
  l = l || [];
  if(l.join("|") === S.transmise.join("|")){ return; }
  S.transmise = l;
  Object.keys(S.el).forEach(function(k){
    var da = l.indexOf(k) !== -1;
    S.el[k].forEach(function(o){ if(o.tr){ o.tr.classList.toggle("ascuns", !da); } });
  });
}
function puneEmisiune(nod, e){
  if(!e){ nod.classList.add("ascuns"); return; }
  nod.firstChild.textContent = e.o;
  // acelasi titlu nu se pune din nou (ghidul se reciteste la 30 s): derularea lui nu porneste iar de la capat
  if(nod.lastChild.textContent !== e.t){ nod.lastChild.textContent = e.t; }
  nod.classList.remove("ascuns");
}
function procent(e){
  if(!e || !e.d){ return -1; }
  var p = (acumReceptor() - e.i) / e.d;
  return Math.max(0, Math.min(1, p));
}
function arataEpg(o){
  var d = S.epg[o.r.e];
  var a = d ? d.acum : null;
  puneEmisiune(o.acum, a);
  puneEmisiune(o.urm, d ? d.urm : null);
  var p = procent(a);
  o.progres.classList.toggle("ascuns", p < 0);
  if(p >= 0){
    o.umplut.style.width = (p * 100).toFixed(1) + "%";
    // degradeul intins pe toata bara, nu strans in partea umpluta (ca pe televizor)
    o.umplut.style.backgroundSize = p > 0 ? (100 / p).toFixed(2) + "% 100%" : "";
  }
}
function cereEpg(refs){
  refs.forEach(function(r){ if(S.coada.indexOf(r) === -1){ S.coada.push(r); } });
  pompaEpg();
}
function pompaEpg(){
  if(S.epgInCurs || !S.coada.length){ return; }
  var grupa = S.coada.splice(0, 50);
  var gen = S.gen;
  S.epgInCurs = true;
  cerere("/api/channels-epg?refs=" + encodeURIComponent(grupa.join(","))).then(function(d){
    if(!d.result){ return; }
    potriveste(d.ora);
    grupa.forEach(function(r){ S.epg[r] = d.epg[r] || null; });
    if(gen !== S.gen){ return; }
    Object.keys(S.el).forEach(function(k){
      S.el[k].forEach(function(o){ if(o.r.e && grupa.indexOf(o.r.e) !== -1){ arataEpg(o); } });
    });
  }).catch(function(){}).then(function(){ S.epgInCurs = false; pompaEpg(); });
}
function reimprospateazaEpg(){
  if(document.visibilityState !== "visible"){ return; }
  var acum = acumReceptor(), cer = [];
  Object.keys(S.el).forEach(function(k){
    S.el[k].forEach(function(o){
      if(!o.r.e){ return; }
      var d = S.epg[o.r.e];
      if(d && d.acum && d.acum.i + d.acum.d <= acum && cer.indexOf(o.r.e) === -1 && cer.length < 200){
        delete S.epg[o.r.e]; cer.push(o.r.e);
      }
      if(S.epg.hasOwnProperty(o.r.e)){ arataEpg(o); }
    });
  });
  cereEpg(cer);
}
function porneste(r, b, varianta){
  if(S.pornire){ return; }
  S.pornire = true;
  b.classList.add("trimis");
  var q = new URLSearchParams();
  q.set("fila", S.tip); q.set("buchet", buchetActiv()); q.set("ref", r.ref);
  if(varianta){ q.set("varianta", "1"); }
  cerere("/api/channels-start", "POST", q).then(function(d){
    mesaj(d.message || (d.result ? "Pornește pe receptor." : "Canalul nu a pornit."), !d.result);
    if(d.result && varianta){ MEMORIE = {}; incarcaLista(); }
    if(d.result && d.acum){ MEMORIE = {}; marcheaza(d.acum.cheie); arataAcum(d.acum, null); setTimeout(citesteAcum, 1500); }
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); })
    .then(function(){ S.pornire = false; b.classList.remove("trimis"); });
}
function puneButonPornire(pn, r){
  pn.setAttribute("aria-pressed", r.pn ? "true" : "false");
  pn.title = r.pn ? "Receptorul pornește pe acest canal. Apasă ca să pornească pe ultimul canal urmărit." : "Pornește pe acest canal după o repornire";
  pn.setAttribute("aria-label", (r.pn ? "Canalul de pornire: " : "Pornește pe acest canal: ") + (r.nume || ""));
}
function pornire(r, pn){
  if(pn.disabled){ return; }
  var vrea = r.pn ? 0 : 1;
  pn.disabled = true;
  var q = new URLSearchParams();
  q.set("fila", S.tip); q.set("buchet", buchetActiv()); q.set("ref", r.ref); q.set("vrea", String(vrea));
  cerere("/api/channels-startup", "POST", q).then(function(d){
    mesaj(d.message || (d.result ? "Gata." : "Canalul de pornire nu s-a schimbat."), !d.result);
    if(!d.result){ return; }
    // un singur canal de pornire: butoanele celorlalte randuri se sting
    MEMORIE = {};
    Array.prototype.forEach.call(document.querySelectorAll(".stea.pornire[aria-pressed=true]"), function(b){
      b.setAttribute("aria-pressed", "false");
    });
    Object.keys(S.el).forEach(function(k){ (S.el[k] || []).forEach(function(o){ if(o.r){ o.r.pn = 0; } }); });
    r.pn = d.pn ? 1 : 0;
    puneButonPornire(pn, r);
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); })
    .then(function(){ pn.disabled = false; });
}
function puneStea(o, f){
  o.r.f = f ? 1 : 0;
  o.st.textContent = f ? "\\u2605" : "\\u2606";
  o.st.setAttribute("aria-pressed", f ? "true" : "false");
  o.st.title = f ? "Scoate din Favorite" : "Adaugă la Favorite";
  o.st.setAttribute("aria-label", (f ? "Scoate din Favorite: " : "Adaugă la Favorite: ") + (o.r.nume || ""));
}
function favorit(r, st, li){
  if(st.disabled){ return; }
  var vrea = r.f ? 0 : 1;
  if(!vrea && !window.confirm("Scoți " + (r.nume || "canalul") + " din Favorite?")){ return; }
  st.disabled = true;
  var q = new URLSearchParams();
  q.set("fila", S.tip); q.set("buchet", buchetActiv()); q.set("ref", r.ref); q.set("vrea", String(vrea));
  cerere("/api/channels-favourite", "POST", q).then(function(d){
    mesaj(d.message || (d.result ? "Gata." : "Favorite nu s-au schimbat."), !d.result);
    if(!d.result){ return; }
    // acelasi canal poate sta de doua ori in lista: toate stelutele lui
    MEMORIE = {};
    (S.el[r.k] || []).forEach(function(o){ if(o.st){ puneStea(o, d.f); } });
    if(!d.f && !S.text && S.buchet === "userbouquet.favourites." + S.tip){
      // in lista Favorite randul scos dispare
      (S.el[r.k] || []).forEach(function(o){ if(o.li && o.li.parentNode){ o.li.parentNode.removeChild(o.li); } });
    }
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); })
    .then(function(){ st.disabled = false; });
}
function puneSr(o, v){
  o.r.sr = v ? 1 : 0;
  o.sr.setAttribute("aria-pressed", v ? "true" : "false");
  o.sr.title = v ? "Scoate din Stream Relay" : "Adaugă la Stream Relay";
  o.sr.setAttribute("aria-label", (v ? "Scoate din Stream Relay: " : "Adaugă la Stream Relay: ") + (o.r.nume || ""));
}
function streamRelay(r, b){
  if(b.disabled){ return; }
  var vrea = r.sr ? 0 : 1;
  b.disabled = true;
  var q = new URLSearchParams();
  q.set("fila", S.tip); q.set("buchet", buchetActiv()); q.set("ref", r.ref); q.set("vrea", String(vrea));
  cerere("/api/channels-stream-relay", "POST", q).then(function(d){
    mesaj(d.message || (d.result ? "Gata." : "Stream Relay nu s-a schimbat."), !d.result);
    if(!d.result){ return; }
    // acelasi canal poate sta de doua ori in lista: toate butoanele lui
    MEMORIE = {};
    (S.el[r.k] || []).forEach(function(o){ if(o.sr){ puneSr(o, d.sr); } });
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); })
    .then(function(){ b.disabled = false; });
}
function arataAcum(a, emisiune){
  var p = $("peTv"); gol(p);
  if(!a || !a.nume){ return; }
  p.appendChild(document.createTextNode("Pe televizor: "));
  p.appendChild(el("b", "", a.nume));
  if(emisiune){ p.appendChild(document.createTextNode(" · " + emisiune.o + " " + emisiune.t)); }
  if(a.standby){ p.appendChild(document.createTextNode(" · în standby")); }
}
function puneStilProgres(colorat){
  if(typeof colorat !== "boolean"){ return; }
  var stil = $("stilProgres");
  var text = colorat ? "" : ".progres i{background:var(--atentie-plin,#f5b83d);}";
  if(stil && stil.textContent !== text){ stil.textContent = text; }
}
// Canale recente: aceeasi lista ca fereastra de pe televizor (< tinut apasat); se citeste cand caseta e deschisa
function citesteRecente(){
  var cutie = $("recente");
  if(!cutie || !cutie.open){ return Promise.resolve(); }
  return cerere("/api/channels-history").then(function(d){
    var ol = $("recenteLista"); gol(ol);
    if(!d.result){ return; }
    if(!d.randuri.length){ ol.appendChild(el("li", "", "Încă nu ai schimbat canalul. Canalele văzute apar aici.")); return; }
    d.randuri.forEach(function(r){
      var li = el("li", ""), b = el("button", "", r.nume + (r.acum ? " (acum)" : ""));
      b.type = "button"; b.disabled = r.acum;
      if(r.emisiune){ b.appendChild(el("small", "", r.emisiune)); }
      b.addEventListener("click", function(){
        var q = new URLSearchParams(); q.set("cheie", r.cheie);
        cerere("/api/channels-history-start", "POST", q).then(function(){ citesteAcum(); citesteRecente(); }).catch(function(){});
      });
      li.appendChild(b); ol.appendChild(li);
    });
  }).catch(function(){});
}
function citesteAcum(){
  var gen = S.gen;
  return cerere("/api/channels-now").then(function(d){
    if(!d.result){ return; }
    puneStilProgres(d.progres_colorat);
    potriveste(d.ora);
    arataAcum(d, d.emisiune);
    marcheaza(d.cheie);
    marcheazaTransmise(d.transmise);
    if(gen === S.gen && S.grupat && !S.incarca && S.versiuneGrupe !== null && d.versiune_grupe !== S.versiuneGrupe){ incarcaLista(); }
  }).catch(function(){});
}
function laAcum(){
  inapoiSatelit(false);
  var vazut = S.acum && S.el[S.acum] && S.el[S.acum][0];
  if(vazut){
    if(S.grupat){
      Object.keys(S.elGrupe).forEach(function(k){ if(S.elGrupe[k].ol.contains(vazut.li)){ deschideGrupa(k); } });
      arataToate();
    }
    vazut.b.scrollIntoView({block: "center"}); vazut.b.focus({preventScroll: true}); return;
  }
  if(S.grupat){
    // Canalul se poate schimba intre timp de pe televizor. Antetele proaspete dau grupa si pagina lui exacta.
    S.deschise = {}; if(S.grupaAcum){ S.deschise[S.grupaAcum] = true; } S.spreAcum = true; incarcaLista();
    return;
  }
  if(S.acumPoz < 0){ return; }
  var gen = ++S.gen, start = Math.floor(S.acumPoz / PAGINA) * PAGINA;
  if(VEDERE){ VEDERE.disconnect(); }
  gol($("lista")); S.el = {}; S.randuri = []; S.coada = []; S.inceput = start; S.inainteEl = null;
  S.gata = false; S.urm = start;
  pagina(start, gen).then(function(){
    if(gen !== S.gen){ return; }
    var o = S.acum && S.el[S.acum] && S.el[S.acum][0];
    if(o){ o.b.scrollIntoView({block: "center"}); o.b.focus({preventScroll: true}); }
  });
}
$("filaTv").addEventListener("click", function(){ if(S.tip !== "tv"){ S.tip = "tv"; S.ales = {}; S.deschise = {}; S.fundal += 1; incarcaBuchete(); } });
$("filaRadio").addEventListener("click", function(){ if(S.tip !== "radio"){ S.tip = "radio"; S.ales = {}; S.deschise = {}; S.fundal += 1; incarcaBuchete(); } });
$("buchet").addEventListener("change", function(){ S.buchet = $("buchet").value; incarcaLista(); });
// 0.7.6 (RBC): "Redenumește buchetul" pentru buchetul ales, ca MENU > Redenumește buchetul pe televizor; numai la
// buchetele omului (fisiere userbouquet), nu la "Toate canalele" si nici la listele puse de imagine; 0.7.7 (M3U): nici la lista
// IPTV (radacina ei se rescrie la fiecare improspatare a surselor, deci numele nou s-ar pierde)
// 0.7.7 (UTF): si numele cu diacritice, spatiu sau &; numele intreg il judeca serverul (_ID_BUCHET)
var BUCHET_REDENUMIT = /^(?!userbouquet\\.hdsiptv\\.tv$)userbouquet\\..+\\.(tv|radio)$/;
function arataRedenumire(){ $("redenumesteBuchet").hidden = !BUCHET_REDENUMIT.test(S.buchet || ""); }
function redenumesteBuchet(){
  var bid = S.buchet, o = $("buchet").selectedOptions[0];
  if(!BUCHET_REDENUMIT.test(bid || "")){ return; }
  var vechi = o && o.dataset.nume || "";
  var nume = window.prompt("Numele nou", vechi);
  if(nume === null){ return; }
  nume = nume.trim();
  if(!nume || nume === vechi){ return; }
  var b = $("redenumesteBuchet"), pana = Date.now() + 30000;
  b.disabled = true;
  function gata(d){
    b.disabled = false;
    if(!d.result){ mesaj(d.message || "Buchetul nu s-a putut schimba.", true); return; }
    mesaj("Gata.", false);
    incarcaBuchete().then(function(){
      var s = $("buchet");
      if(Array.prototype.some.call(s.options, function(x){ return x.value === bid; })){ s.value = bid; S.buchet = bid; incarcaLista(); }
    });
  }
  function intreaba(){
    var st = new URLSearchParams();
    st.set("stare", "1");
    cerere("/api/channels-rename-bouquet", "POST", st).then(function(d){
      // starea e una pe receptor: alta redenumire (televizorul, alt browser) nu e a noastra
      if(d.buchet && d.buchet !== bid){ gata({result: false}); return; }
      if(d.fel === "lucreaza" && Date.now() < pana){ setTimeout(intreaba, 400); return; }
      gata(d.fel === "lucreaza" ? {result: false} : d);
    }).catch(function(){ gata({result: false, message: "Receptorul nu răspunde."}); });
  }
  var q = new URLSearchParams();
  q.set("fila", S.tip); q.set("buchet", bid); q.set("nume", nume);
  cerere("/api/channels-rename-bouquet", "POST", q).then(function(d){
    if(d.fel === "lucreaza"){ setTimeout(intreaba, d.dupa_ms || 400); return; }
    gata(d);
  }).catch(function(){ gata({result: false, message: "Receptorul nu răspunde."}); });
}
$("redenumesteBuchet").addEventListener("click", redenumesteBuchet);
$("text").addEventListener("input", function(){
  if(ceasText){ clearTimeout(ceasText); }
  ceasText = setTimeout(function(){ var t = $("text").value.trim(); if(t !== S.text){ S.text = t; incarcaLista(); } }, 250);
});
$("butonFiltre").addEventListener("click", function(){
  var p = $("panouFiltre"), deschis = !p.classList.contains("deschis");
  try { localStorage.setItem("hds_canale_filtre", deschis ? "1" : "0"); } catch(e) {}
  inchideListeleFiltrelor();
  p.classList.toggle("deschis", deschis);
  $("butonFiltre").setAttribute("aria-expanded", deschis ? "true" : "false");
  aseazaPanoul();
});
$("stergeFiltre").addEventListener("click", function(){ S.ales = {}; numarFiltre(); incarcaLista(); });
$("inToate").addEventListener("click", function(){ S.buchet = "toate"; $("buchet").value = "toate"; incarcaLista(); });
$("laAcum").addEventListener("click", laAcum);
window.addEventListener("scroll", maiDeparte, {passive: true});
window.addEventListener("resize", maiDeparte);
if(window.IntersectionObserver){
  new IntersectionObserver(function(e){ if(e[0].isIntersecting){ maiDeparte(); } }, {rootMargin: "800px"}).observe($("capat"));
}
document.addEventListener("visibilitychange", function(){ if(document.visibilityState === "visible"){ citesteAcum(); reimprospateazaEpg(); } });
setInterval(function(){ if(document.visibilityState === "visible"){ citesteAcum(); } }, 5000);
setInterval(reimprospateazaEpg, 30000);
// randul filtrelor: inchis implicit, pe toate latimile; deschis sau inchis cum l-a lasat omul (in browser)
(function(){
  var deschis = false;
  try { deschis = localStorage.getItem("hds_canale_filtre") === "1"; } catch(e) {}
  $("panouFiltre").classList.toggle("deschis", deschis);
  $("butonFiltre").setAttribute("aria-expanded", deschis ? "true" : "false");
})();
aseazaBara();
if(window.ResizeObserver && document.querySelector(".hds-antet")){ new ResizeObserver(aseazaBara).observe(document.querySelector(".hds-antet")); }
// fereastra pasilor la canalele IPTV (config.usage.hds_iptv_fereastra): aceeasi setare ca pe televizor; casuta apare
// numai cand receptorul o are
function citesteFereastraIptv(){
  cerere("/api/channels-window-iptv").then(function(d){
    if(!d.result){ return; }
    $("fereastraIptv").checked = !!d.fi;
    $("fereastraIptvEt").hidden = false;
  }).catch(function(){});
}
$("fereastraIptv").addEventListener("change", function(){
  var c = $("fereastraIptv"), vrea = c.checked ? 1 : 0;
  c.disabled = true;
  var q = new URLSearchParams();
  q.set("vrea", String(vrea));
  cerere("/api/channels-window-iptv-change", "POST", q).then(function(d){
    mesaj(d.message || "Gata.", !d.result);
    c.checked = d.result ? !!d.fi : !vrea;
  }).catch(function(){ c.checked = !vrea; mesaj("Receptorul nu răspunde.", true); })
    .then(function(){ c.disabled = false; });
});
$("satelitDirect").addEventListener("change", function(){
  var c = $("satelitDirect"), v = c.value, q = new URLSearchParams();
  c.disabled = true; q.set("vrea", v);
  cerere("/api/channels-satellite-direct-change", "POST", q).then(function(d){
    if(!d.result){ throw new Error(); }
    c.value = d.direct ? "1" : "0";
    if(!d.direct){ inapoiSatelit(true); }
  }).catch(function(){ c.value = v === "1" ? "0" : "1"; mesaj("Receptorul nu răspunde.", true); })
    .then(function(){ c.disabled = false; });
});
cerere("/api/channels-satellite-direct").then(function(d){
  if(d.result){ $("satelitDirect").value = d.direct ? "1" : "0"; }
}).catch(function(){});
function arataListeRetele(d){
  var ol = $("reteleListeRanduri"); gol(ol);
  (d.liste || []).forEach(function(r){
    var li = document.createElement("li"), b = document.createElement("button");
    b.type = "button";
    b.textContent = r.nume + " · " + (r.ascunsa ? "Arată lista" : "Ascunde lista");
    b.addEventListener("click", function(){
      b.disabled = true;
      var q = new URLSearchParams(); q.set("cheie", r.cheie); q.set("vrea", r.ascunsa ? "0" : "1");
      cerere("/api/channels-network-lists-change", "POST", q).then(function(d){
        if(!d.result){ throw new Error(d.message); }
        arataListeRetele(d);
      }).catch(function(e){ b.disabled = false; mesaj(e.message || "Receptorul nu răspunde.", true); });
    });
    li.appendChild(b); ol.appendChild(li);
  });
}
$("reteleListe").addEventListener("toggle", function(){
  if(this.open){ cerere("/api/channels-network-lists").then(arataListeRetele).catch(function(){
    mesaj("Receptorul nu răspunde.", true);
  }); }
});
incarcaBuchete();
citesteAcum();
citesteFereastraIptv();
if($("recente")){ $("recente").addEventListener("toggle", citesteRecente); }
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- traducerea paginilor
# Textele sabloanelor de mai sus, traduse la cerere in limba receptorului (traducere_pagini.py). Un text
# nou sau schimbat in sablon se scrie si aici (proba textelor paginilor web il cere).
TEXTE_PAGINA = {
	"html": (
		N_("Listele rețelelor"),
		N_("TRIS: rezervă de internet"), N_("Rezervă de internet: Da"), N_("Rezervă de internet: Nu"),
		N_("Înapoi la DVB"), N_("Programul public TRIS"),
		N_("Canale"),
		N_("Deschide direct canalele satelitului"),
		N_("Înapoi la sateliți"),
		N_("Da"),
		N_("Nu"),
		N_("Editează lista de canale"),
		N_("Creează buchet nou"),
		N_("Redenumește buchetul"),
		N_("Fereastra de încărcare la canalele IPTV"),
		N_("Radio"),
		N_("Filtre<span class=\"nrf\" id=\"nrFiltre\"></span>"),
		N_("Șterge filtrele"),
		N_("În aceeași grupă opțiunile bifate se adună cu «sau», între grupe cu «și». Numărul arată câte "
			"canale ar rămâne cu opțiunea bifată."),
		N_("Se citește lista..."),
		N_("Canalul de pe televizor"),
		N_("Caută acum"),
		N_("Felul canalelor"),
		N_("Lista de canale"),
		N_("Caută după nume"),
		N_("Filtre"),
		N_("Lista așa cum e aleasă și filtrată acum, pentru VLC, Kodi sau alt player din casă"),
		# 0.7.5 (PRB, 14.11.2026): textele sablonului care lipseau din lista
		N_("TV"),
		# 0.7.5 (TRD, 14.11.2026): caseta Canale recente (UXP)
		N_("Canale recente"),
	),
	"js": (
		N_("Arată lista"), N_("Ascunde lista"),
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Se citește lista..."),
		N_("Receptorul pregătește lista de canale (%s s). Prima dată după o repornire durează mai mult; după aceea lista se deschide în câteva secunde."),
		N_("Listele nu s-au putut citi."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Lista nu s-a putut citi."),
		N_("Închide ceilalți sateliți"),
		N_("Deschide toate canalele pe toți sateliții"),
		N_("Se citesc canalele..."),
		N_("Canalele anterioare"),
		N_("Mai multe canale"),
		N_("Grupa nu s-a putut citi."),
		N_("Receptorul nu răspunde."),
		N_("Sfârșitul listei."),
		N_("Caută în toate canalele ("),
		N_("Selectează..."),
		N_("alese"),
		N_("Lista aleasă nu are ce filtra."),
		N_("În rețea"),
		N_("Canalul e transmis acum în rețea (TV în browser sau un player extern)"),
		N_("Pe televizor"),
		N_("Ghid"),
		N_("Ghidul canalului"),
		N_("Alte variante ("),
		N_("Pornește pe receptor."),
		N_("Canalul nu a pornit."),
		N_("Scoate din Favorite"),
		N_("Adaugă la Favorite"),
		N_("Scoate din Favorite:"),
		N_("Adaugă la Favorite:"),
		N_("Scoți"),
		N_("din Favorite?"),
		N_("Gata."),
		N_("Favorite nu s-au schimbat."),
		N_("Scoate din Stream Relay"),
		N_("Adaugă la Stream Relay"),
		N_("Scoate din Stream Relay:"),
		N_("Adaugă la Stream Relay:"),
		N_("Stream Relay nu s-a schimbat."),
		N_("Pornire"),
		N_("Receptorul pornește pe acest canal. Apasă ca să pornească pe ultimul canal urmărit."),
		N_("Pornește pe acest canal după o repornire"),
		N_("Canalul de pornire:"),
		N_("Pornește pe acest canal:"),
		N_("Canalul de pornire nu s-a schimbat."),
		N_("Numele nou"),
		N_("Buchetul nu s-a putut schimba."),
		N_("Pe televizor:"),
		N_("· în standby"),
		N_("Încă nu ai schimbat canalul. Canalele văzute apar aici."),
		N_("Verificarea buchetelor continuă pe receptor. Reîncarcă pagina mai târziu."),
		N_("Nu am putut afla rezultatul verificării buchetelor. Reîncarcă pagina."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Sablonul in limba receptorului; fara pachetul HdsWebControl (probele de pe PC), sablonul ca atare."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- sfarsitul traducerii paginilor
