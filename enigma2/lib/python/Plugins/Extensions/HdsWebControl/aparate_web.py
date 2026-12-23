# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# aparate_web.py: home devices that maintain a long-term channel list (Kodi with PVR IPTV Simple,
# Emby, Jellyfin, Plex, VLC, TVs with IPTV apps) use the receiver as a source for channels and EPG.
# Each device has its own key (acces_extern.py, type "device", human-readable name, no
# expiration, revocable) and static
#   addresses: GET|HEAD /tv-external/<key>/channels.m3u playlist: TV channels of the source, re-read on every
#   GET|HEAD request /tv-external/<key>/guide.xml XMLTV guide for the same channels (gzip if the client accepts
#   it) GET|HEAD /tv-external/<key>/logo/<name>.png channel logo (only those found on disk by canale_web)
#   GET|HEAD /tv-external/<key>/<channel>.ts stream (tv_web.fluxExtern, same rules as playlists) The routes
# above are linked by tv_web.ruteExterne (local network only, key in address, no API token); page API
# (tv_web.routes, common gate; changes require POST, same origin and CSRF header, not ?token=):
#   POST /api/tv-device-add name=&source=all|bouquet|group|filter&id=&bouquet=&text=&filters=&label=
#   POST /api/tv-device-rename id=&name=
#   GET /api/tv-access playlists and devices (no keys); revocation: POST /api/tv-access-revoke?id=
#
# LIST SOURCE (key.source): {"type": "all"} all TV channels, by satellite (group-title = satellite); {"type":
# "bouquet", "id": bouquet file} a list from the TV, e.g., Favorites (group-title = list name); {"type": "group",
# "id": "192"} a satellite from "All channels"; {"type": "filter", "bouquet": .., "text": .., "filters": {group:
# [values]}} list and filters from /channels; {"type": "selection", "filters": {group: [values]}, "provider": ..,
# "group": ..} a category from the /playlists page (playlisturi_web.py): index features (same rules as TV filters,
# Index.conditions), channel provider and/or satellite. "all", "group" and "selection" are taken directly from the
# channel index (gen_brute), grouped in ordineAparat: TV channel satellite first, then others by orbital position,
# cable and terrestrial last; "bouquet" and "filter" from /channels page lists (canale_web.gen_lista,
# gen_filtreaza). "label" is the
# human-readable name. A deleted bouquet results in an empty playlist, not an error.
#
# PLAYLIST: tvg-id = channel code from the stream address (acces_extern.codCanal on cleaned reference), same as channel
# ID in XMLTV; tvg-name, tvg-chno (remote control number, for bouquets), tvg-logo only for logos found on disk, group-title
# (decimal comma of position becomes a dot: some players cut the line at the comma). Header EXTM3U contains the
# #guide address (x-tvg-url, url-tvg). Max MAX_CANALE_APARAT channels; a truncated list has a comment after the header
# "# HD Satelit: Channels in list: N of M...", and the /tv page shows it in the device row. MEMORY (measured
# on receiver: 10-11 s per request, list construction, not channel count): a source's playlist is
# kept as text with BASE instead of the address (ListaAparat, _LISTS), max VIATA_PLAYLIST_S and only as long as
# channel list files (lamedb, bouquets.*, userbouquet.*) remain the same; a memory request performs an os.stat on
# files and a str.replace. Creation: on thread enigma2 only the index copy (or /channels lists) and logos, while cleaning,
# grouping and text on the provider's "devices" thread (gen_pe_fir): the interface does not hang. Headers
# X-HDS-List (memory / new), X-HDS-Channels (N/M) and X-HDS-Ms provide measurements without logging.
#
# GUIDE: from eEPGCache (lookupEvent, one request per channel, ZILE_GHID days from now), title, subtitle (short description),
# description, times "YYYYMMDDhhmmss +hhmm" with receiver timezone. Processed in slices on thread enigma2 (scheduler in
# canale_web: a single eTimer, slices of BUGET_S, poll() between them), compressed as needed (zlib, gzip) and kept only
# compressed. ONLY ONE generator at a time (other sources wait in queue); the work continues even if the requesting player
# leaves. Memory: max MAX_GHIDURI guides; one newer than VIATA_GHID_S is served immediately; up to VIATA_MAXIMA_S the old
# one is served while a new one is made in the background. Limits: MAX_EMISIUNI_CANAL events per channel, MAX_OCTETI_XML
# uncompressed bytes (above: remaining channels without events, written to log). Without gzip in Accept-Encoding, the guide is
# decompressed in slices. The response is sent in chunks, at the connection speed (Rate, request.registerProducer): a
# slow-reading player does not keep the entire text in the connection memory.
#
# PAGES: "Home devices" card in /tv (adding, list with last use, renaming, revocation with prompt, player
# help) and "Fixed address for a device" window in /channels (current list and filters) and /search (current
# search, when matching "filter" source: cautare_web.aparat_din); opening it and adding are in the common
# script (aparatDeschide). Their texts are translated upon serving (TEXTS, N_). On TV:
# Screens/HdsTransmisie.py, YELLOW button.
#
# THREAD: everything on the enigma2 thread; lists and guide in slices (canale_web.PeBucati), logos read on the /channels
# page reading thread. The file imports nothing from enigma2 on load: PC probes provide their provider (F), canale_web
# module (C), acces_extern (A) and plugin.py (P).

import calendar
import collections
import html
import json
import re
import time
import zlib


def N_(text):
	"""marks text for xgettext (po/Makefile.am --keyword=N_); translation is done at use, with _t"""
	return text


def _t(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


# ZILE_GHID: guide window, from now. eEPGCache keeps everything satellites send (usually 7-8 days, some programs
# more) and has no days setting; the window covers them all, so the guide has as many days as the receiver has.
# MAX_EMISIUNI_CANAL is enough for ZILE_GHID days with 30-minute programs.
ZILE_GHID = 14
VIATA_GHID_S = 300
VIATA_MAXIMA_S = 3600
MAX_GHIDURI = 2
TERMEN_GHID_S = 240           # the job that makes a guide (in slices)
ASTEAPTA_GHID_S = 90          # how long a request waits for a guide in progress; then 503 with Retry-After
REVINO_GHID_S = 30
TERMEN_LISTA_S = 30
# PLAYLIST IN MEMORY (measured on receiver: 10-11s per request, any number of channels): at most
# MAX_LISTE_APARAT playlists, each at most VIATA_PLAYLIST_S and only as long as list files have not changed
VIATA_PLAYLIST_S = 300
MAX_LISTE_APARAT = 4
TERMEN_FIR_S = 60             # the thread-side part of a playlist (index copy -> text)
PAS_INDEX = 500               # channels from index read on enigma2 thread between two
# yields. Protection ceiling for large lists. Index copy is segmented, and sorting, M3U, and address application
# run on the worker thread. Memory remains limited to MAX_LISTE_APARAT playlists and MAX_GHIDURI gzip guides;
# guide keeps all list channels, but programs remain limited by MAX_OCTETI_XML.
MAX_CANALE_APARAT = 50000
MAX_EMISIUNI_CANAL = 700
MAX_TITLU = 200
MAX_SUBTITLU = 200
MAX_DESC = 1500
MAX_OCTETI_XML = 40 * 1024 * 1024
PAS_EMISIUNI = 40             # programs formatted between two thread yields
PAS_CANALE = 50
BUCATA_GZ = 64 * 1024         # how much of the compressed form is given at once to decompression (without gzip in Accept-Encoding)
BUCATA_IESIRE = 256 * 1024    # at most this much decompressed text per step
BUCATA_SCRIERE = 128 * 1024   # compressed form is written in chunks this large, at link pace
TERMEN_TRIMITERE_S = 600      # how long sending the guide to a slowly reading player can take
MAX_TEXT_SURSA = 40
MAX_ETICHETA = 80
MAX_FILTRE = 12
MAX_VALORI = 64
FELURI_SURSA = ("toate", "buchet", "grupa", "filtru", "selectie")
MAX_FURNIZOR = 80
RUTE = ("channels.m3u", "guide.xml", "logo")
_RE_GRUPA = re.compile(r"^[A-Za-z0-9_.-]{1,16}$")
_RE_GRUP_FILTRU = re.compile(r"^[a-z_]{1,12}$")
# XML 1.0 does not accept control characters (except tab and newline), surrogates, and U+FFFE / U+FFFF; C1 codes
# also come from DVB EPG (0x86 / 0x87 underline, 0x8A newline)
_XML_RAU = re.compile(u"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\ud800-\udfff￾￿]")

TEXTE = {
	"titlu": N_("Aparate din casă"),
	"intro": N_("Un aparat din casă (un player cu listă de canale, un server media sau un televizor cu aplicație IPTV) primește două adrese care nu expiră: lista de canale (M3U) și ghidul TV (XMLTV). Lista se citește din nou la fiecare cerere, deci canalele noi apar singure. Adresele merg numai din rețeaua de acasă, cu aceleași limite ca transmisia în browser."),
	"nume": N_("Numele aparatului"),
	"nume_exemplu": N_("de pildă Kodi sufragerie"),
	"canale": N_("Canalele"),
	"toate": N_("Toate canalele TV, pe sateliți"),
	"liste": N_("Liste"),
	"sateliti": N_("Sateliți"),
	"adauga": N_("Adaugă aparatul"),
	"se_adauga": N_("Se adaugă aparatul..."),
	"o_data": N_("Copiază acum cele două adrese în aparat: se arată numai o dată. Dacă le pierzi, adaugi aparatul din nou și îl revoci pe cel vechi."),
	"adresa_m3u": N_("Lista de canale (M3U)"),
	"adresa_ghid": N_("Ghidul TV (XMLTV)"),
	"copiaza": N_("Copiază"),
	"copiat": N_("Copiat."),
	"copiaza_manual": N_("Selectează adresa și copiaz-o cu Ctrl+C."),
	"gata": N_("Gata"),
	"niciunul": N_("Niciun aparat adăugat."),
	"taiat": N_("Canale în listă: %s din %s. Alege un satelit sau o listă."),
	"rand_canale": N_("Canale: %s."),
	"rand_adaugat": N_("Adăugat %s."),
	"rand_folosit": N_("Folosit ultima dată %s."),
	"rand_nefolosit": N_("Încă nefolosit."),
	"redenumeste": N_("Redenumește"),
	"salveaza": N_("Salvează"),
	"renunta": N_("Renunță"),
	"revoca": N_("Revocă"),
	"intrebare_revoca": N_("Revoci aparatul %s? Nu mai primește canalele și ghidul TV, iar adresele lui nu mai merg niciodată. Dacă îl vrei din nou, îl adaugi din nou."),
	"nu": N_("Nu"),
	"da_revoca": N_("Da, revocă"),
	"ajutor": N_("Cum pui adresele în aparat"),
	"ajutor_kodi": N_("Kodi: instalează extensia PVR IPTV Simple Client. În setările ei alege pentru listă locația Remote path (Internet address) și pune adresa listei de canale la M3U Play List URL; la EPG alege tot Remote path și pune adresa ghidului la XMLTV URL. Apoi repornește Kodi."),
	"ajutor_emby": N_("Emby și Jellyfin: la Live TV adaugă un tuner de tipul M3U cu adresa listei de canale, apoi un furnizor de ghid TV de tipul XMLTV cu adresa ghidului. Pune 1 la numărul de fluxuri odată. Canalele se potrivesc singure cu ghidul."),
	"ajutor_vlc": N_("VLC: Media, Deschide flux din rețea, apoi adresa listei de canale (fără ghid)."),
	"ajutor_limite": N_("Un aparat primește o singură transmisie: când schimbi canalul în el, transmisia veche se oprește. Pe receptoarele cu antenă cu motor sau cu un singur tuner de satelit merg numai canalele de pe frecvența televizorului."),
	"din_canale": N_("Adresă fixă pentru un aparat"),
	"din_canale_text": N_("Lista aleasă și filtrată acum devine lista unui aparat din casă. Se citește din nou la fiecare cerere, deci canalele noi care se potrivesc apar singure."),
	"numai_tv": N_("Numai canalele TV se pot da unui aparat. Alege fila TV."),
	"vezi_tv": N_("Aparatele se văd, se redenumesc și se revocă în pagina TV în browser."),
	"nu_raspunde": N_("Receptorul nu răspunde."),
	"inchide": N_("Închide"),
	"playlisturi": N_("Playlisturi"),
}


def texte():
	"""{key: text translated in interface language}"""
	return dict((k, _t(v)) for k, v in TEXTE.items())


def _c(C=None):
	if C is not None:
		return C
	from . import canale_web
	return canale_web


def _a(A=None):
	if A is not None:
		return A
	from . import acces_extern
	return acces_extern


def _p(P=None):
	if P is not None:
		return P
	from . import plugin
	return plugin


def _h(H=None):
	if H is not None:
		return H
	from Components import HdsTransmisie
	return HdsTransmisie


def _jurnal(text):
	print("[HdsWebControl] aparate: %s" % text)


# ---------------------------------------------------------------- list source

def curataEticheta(text, maxim=MAX_ETICHETA):
	text = "".join(ch for ch in str(text or "") if ch >= " " and not ("\x7f" <= ch <= "\x9f"))
	return " ".join(text.split())[:maxim].strip()


def _filtre(text):
	"""filters= (JSON {group: [values]}, from /channels page) -> {group: [text values]}; what does not have the right form is left as is."""
	try:
		d = json.loads(text or "{}")
	except ValueError:
		return {}
	rez = {}
	if not isinstance(d, dict):
		return rez
	for g, valori in list(d.items())[:MAX_FILTRE]:
		if not isinstance(g, str) or not _RE_GRUP_FILTRU.match(g) or not isinstance(valori, list):
			continue
		v = [str(x)[:32] for x in valori[:MAX_VALORI] if isinstance(x, (str, int)) and str(x)]
		if v:
			rez[g] = v
	return rez


def sursaDin(campuri, C=None):
	"""Request fields -> (source, None) or (None, reason). Filter without text and without filters becomes its list."""
	C = _c(C)
	fel = campuri.get("sursa") or ""
	eticheta = curataEticheta(campuri.get("eticheta"))
	if fel == "filtru":
		buchet = campuri.get("buchet") or C.TOATE
		if buchet != C.TOATE and not C._ID_BUCHET.match(buchet):
			return None, _t("Lista aleasă nu există pe receptor.")
		text = C.curat(campuri.get("text") or "", MAX_TEXT_SURSA)
		filtre = _filtre(campuri.get("filtre"))
		if text or filtre:
			s = {"fel": "filtru", "buchet": buchet, "text": text, "filtre": filtre}
		elif buchet == C.TOATE:
			s = {"fel": "toate"}
		else:
			s = {"fel": "buchet", "id": buchet}
	elif fel == "toate":
		s = {"fel": "toate"}
	elif fel == "buchet":
		id_ = campuri.get("id") or ""
		if id_ == C.TOATE:
			s = {"fel": "toate"}
		elif C._ID_BUCHET.match(id_):
			s = {"fel": "buchet", "id": id_}
		else:
			return None, _t("Lista aleasă nu există pe receptor.")
	elif fel == "grupa":
		id_ = campuri.get("id") or ""
		if not _RE_GRUPA.match(id_):
			return None, _t("Lista aleasă nu există pe receptor.")
		s = {"fel": "grupa", "id": id_}
	elif fel == "selectie":
		filtre = _filtre(campuri.get("filtre"))
		furnizor = curataEticheta(campuri.get("furnizor"), MAX_FURNIZOR)
		grupa = campuri.get("grupa") or ""
		if grupa and not _RE_GRUPA.match(grupa):
			return None, _t("Lista aleasă nu există pe receptor.")
		if not filtre and not furnizor:
			s = {"fel": "grupa", "id": grupa} if grupa else {"fel": "toate"}
		else:
			s = {"fel": "selectie", "filtre": filtre, "furnizor": furnizor, "grupa": grupa}
	else:
		return None, _t("Alege canalele aparatului.")
	if not eticheta:
		baza = _t("Toate canalele TV") if C.TOATE in (s.get("buchet"), s["fel"]) or s["fel"] == "toate" else (
			s.get("id") or s.get("buchet") or s.get("furnizor") or s.get("grupa") or "")
		eticheta = curataEticheta(" ".join(x for x in (baza, s.get("text") or "") if x))
	s["eticheta"] = eticheta
	return s, None


def semnSursa(sursa):
	"""What distinguishes two lists (without label): the guide key in memory."""
	return json.dumps(dict((k, v) for k, v in (sursa or {}).items() if k != "eticheta"), sort_keys=True,
		ensure_ascii=True)


def textGrup(text, A=None):
	"""group-title: decimal comma of position ("19,2°E") becomes a dot; no quotes and control characters."""
	return _a(A)._curataText((text or "").replace(",", "."), 80)


class ListaAparat(object):
	"""A source's playlist, kept in memory (_LISTE): channels [(clean ref, name, group, logo, number)], how many TV channels
	the source had (`total`; more than channels = list truncated to MAX_CANALE_APARAT), M3U text with BASE instead of address
	(a request puts its address with a single str.replace) and how long its creation took."""
	__slots__ = ("semn", "sem", "ora", "canale", "total", "sablon", "ms", "nr")

	def __init__(self, semn, sem, canale, total, sablon, ms):
		self.semn = semn
		self.sem = sem
		self.ora = time.monotonic()
		self.canale = canale
		self.total = total
		self.sablon = sablon
		self.ms = ms
		_NUMAR[0] += 1
		self.nr = _NUMAR[0]       # which playlist number created (a request finds out this way if it created it or it was in memory)

	def taiata(self):
		return self.total > len(self.canale)


_LISTE = collections.OrderedDict()
_NUMAR = [0]


def uita_listele():
	"""Clears playlists from memory (tests)."""
	_LISTE.clear()


def ordineAparat(cheie, tv_poz, X):
	"""Location of a group from "All channels" in the device playlist: channel's satellite from TV first (EPG is gathered
	on it and transmission goes on it on receivers with motor), then other satellites by orbital position (west to east,
	like Satellites list on TV), then cable, terrestrial, DVB-T2 / DAB+ stations from satellite and the rest. This way,
	when the list is truncated to MAX_CANALE_APARAT, what is far from the current antenna leaves first."""
	if tv_poz is not None and cheie == str(tv_poz):
		return (0, 0)
	try:
		poz = int(cheie)
	except (TypeError, ValueError):
		poz = None
	if poz is not None:
		return (1, poz - 3600 if poz > 1800 else poz)
	for i, k in enumerate((X.POZ_CABLU, X.POZ_TERESTRU, "t2", "dab")):
		if cheie == k:
			return (2 + i, 0)
	return (6, 0)


def pozitieTv(F, H):
	"""Satellite position of the channel from TV (tenths of a degree, as in reference), or None (cable, terrestrial, nothing)."""
	try:
		ref = F.ref_acum()
		return H.pozitieSatelit(ref) if ref else None
	except Exception:
		return None


def semnaturaListelor(F, C):
	"""What changes channel lists: their files (lamedb, bouquets.*, userbouquet.*: date and size) and "more
	bouquets" selection. A few os.stat, on every request."""
	return (C.semnatura(F.director()), bool(F.multibuchet()))


def gen_pe_fir(F, functie, fel="aparate"):
	"""Generator: function() on the provider's `fel` thread; thread enigma2 does not wait (steps of 20 ms until
	result arrives). -> result; thread error is raised here."""
	cutie = {}
	F.in_fir(functie, lambda r, e: cutie.update(r=r, e=e), fel=fel, termen_s=TERMEN_FIR_S)
	while not cutie:
		yield 20
	if cutie["e"] is not None:
		raise cutie["e"]
	return cutie["r"]


def gen_brute(sursa, F, C, tv_poz):
	"""Generator (on enigma2 thread, short steps): -> function without arguments that gives, on thread, source channels
	in playlist order [(ref, name, group, logo or None, number)], not yet cleaned. "all" and "group": directly
	from channel index, without /channels page list (on receiver, over 8000 channels, building it took seconds): on
	enigma2 thread only copy of index list and group names; "bouquet" and "filter": /channels page lists."""
	X = F.X
	fel = (sursa or {}).get("fel")
	if fel in ("toate", "grupa", "selectie"):
		index = yield from C.gen_index(F)
		canale = []
		for inceput in range(0, len(index.canale), PAS_INDEX):
			canale.extend(index.canale[inceput:inceput + PAS_INDEX])
			yield
		nume = {}
		for i, c in enumerate(canale):
			if i % PAS_INDEX == PAS_INDEX - 1:
				yield
			if c.radio:
				continue
			k = C.cheie_grupa(c)
			if k not in nume:
				nume[k] = C.nume_grupa(k, c, X)
		if fel == "selectie":
			# conditions are made here, on enigma2 thread (index bits); on thread only channel masks
			cond = conditiiSelectie(index, sursa.get("filtre"))
			grupa, furnizor = sursa.get("grupa") or None, sursa.get("furnizor") or ""
			return lambda: bruteIndex(canale, nume, grupa, tv_poz, C, X, cond=cond, masca=index.masca,
				furnizor=furnizor)
		grupa = sursa.get("id") if fel == "grupa" else None
		return lambda: bruteIndex(canale, nume, grupa, tv_poz, C, X)
	rez = []
	if fel == "buchet":
		lista = yield from C.gen_lista(F, "tv", sursa.get("id") or "")
		if lista is not None:
			for i, r in enumerate(lista.randuri):
				if i % C.UNITATE == C.UNITATE - 1:
					yield
				if not r.marcaj:
					rez.append((r.ref, r.nume, lista.nume, r.sigla, r.n))
	elif fel == "filtru":
		lista = yield from C.gen_lista(F, "tv", sursa.get("buchet") or C.TOATE)
		if lista is not None:
			grupuri = yield from C.gen_numarare(F, lista)
			sel = C.selectie(dict((g, ",".join(v)) for g, v in (sursa.get("filtre") or {}).items()), grupuri)
			gasite, _n, _poz = yield from C.gen_filtreaza(lista, sursa.get("text") or "", sel, X)
			pe_sateliti = lista.id == C.TOATE
			nume = {}
			for i, r in enumerate(gasite):
				if i % C.UNITATE == C.UNITATE - 1:
					yield
				if pe_sateliti:
					k = C.cheie_grupa(r.canal)
					if k not in nume:
						nume[k] = C.nume_grupa(k, r.canal, X)
					grup = nume[k]
				else:
					grup = lista.nume
				rez.append((r.ref, r.nume, grup, r.sigla, r.n))
	return lambda: rez


def conditiiSelectie(index, filtre):
	"""filters {group: [text values]} (source "selection") -> index conditions (Index.conditions: OR within groups, AND
	between groups); None if a group or all its values are missing from the index (no match: playlist is empty, not the
	whole list)."""
	sel = {}
	for g, valori in (filtre or {}).items():
		biti = (getattr(index, "biti", None) or {}).get(g)
		if not biti:
			return None
		existente = dict((str(v), v) for v in biti)
		alese = set(existente[v] for v in valori if v in existente)
		if not alese:
			return None
		sel[g] = alese
	return index.conditii(sel)


def numeFurnizor(c):
	"""Channel provider (from SDT, lamedb), cleaned: "provider" category key from /playlists."""
	return curataEticheta(getattr(c, "furnizor", "") or "", MAX_FURNIZOR)


def potrivesteSelectia(c, cond, masca, furnizor):
	if cond is None:
		return False
	if furnizor and numeFurnizor(c) != furnizor:
		return False
	return all(masca(c, i, fel) & m for i, m, fel in cond)


def bruteIndex(canale, nume_grupe, grupa, tv_poz, C, X, cond=(), masca=None, furnizor=""):
	"""On thread: TV channels from the index copy, grouped in ordineAparat (or only `grupa`), in index order within
	each group -> [(ref, name, group, None, None)]. "selection" source: only channels that pass `cond` conditions
	(conditiiSelectie; None = none) and have provider `furnizor`."""
	selectie = cond is None or bool(cond) or bool(furnizor)
	pe_grupe = {}
	for c in canale:
		if c.radio:
			continue
		k = C.cheie_grupa(c)
		if grupa is not None and k != grupa:
			continue
		if selectie and not potrivesteSelectia(c, cond, masca, furnizor):
			continue
		pe_grupe.setdefault(k, []).append(c)
	rez = []
	for k in sorted(pe_grupe, key=lambda k: ordineAparat(k, tv_poz, X)):
		g = nume_grupe.get(k) or k
		for c in pe_grupe[k]:
			rez.append((c.ref, C.curat(c.nume_afisat() if hasattr(c, "nume_afisat") else c.nume) or "?", g, None, None))
	return rez


def faLista(brute, sigle, A, H, C, limita=None):
	"""On thread (text and new objects only): DVB channels, each once, at most `limita` (MAX_CANALE_APARAT) -> (channels,
	how many there were, template M3U)."""
	limita = limita or MAX_CANALE_APARAT
	canale, vazute, total, grupe = [], set(), 0, {}
	for ref, nume, grup, sigla, numar in brute:
		# DVB services only (no internet streams or markers); service type remains as in the TV list (and UHD /
		# HEVC with new types, which an external player plays).
		curata = H.refCurata(ref)
		if curata is None or curata in vazute:
			continue
		vazute.add(curata)
		total += 1
		if len(canale) < limita:
			g = grupe.get(grup)
			if g is None:
				g = grupe[grup] = textGrup(grup, A)
			canale.append((curata, nume, g, sigla or C.nume_sigla(curata), numar))
	return canale, total, sablonM3u(canale, sigle, A, total)


def gen_lista_aparat(sursa, F, C=None, H=None, A=None):
	"""Generator (on slices): source playlist (ListaAparat) from memory, as long as channel list files have not changed and
	it is not older than VIATA_PLAYLIST_S; otherwise rebuilt, one construction per source at a time (second request waits
	for the first). For "all", the order depends on the TV satellite, therefore so does the memory."""
	C = _c(C)
	H = _h(H)
	A = _a(A)
	sursa = sursa or {}
	pe_grupe = sursa.get("fel") in ("toate", "selectie")
	tv_poz = pozitieTv(F, H) if pe_grupe else None
	semn = semnSursa(sursa) + ("|tv=%s" % tv_poz if pe_grupe else "")
	sem = semnaturaListelor(F, C)
	tinuta = _LISTE.get(semn)
	if tinuta is not None and tinuta.sem == sem and time.monotonic() - tinuta.ora < VIATA_PLAYLIST_S:
		_LISTE.move_to_end(semn)
		return tinuta
	return (yield from C.gen_unul_pe_fel(("aparat-lista", semn),
		lambda: _gen_fa_lista(sursa, F, C, H, A, semn, sem, tv_poz)))


def _gen_fa_lista(sursa, F, C, H, A, semn, sem, tv_poz):
	inceput = time.monotonic()
	brute = yield from gen_brute(sursa, F, C, tv_poz)
	sigle = yield from C.gen_sigle(F)
	canale, total, sablon = yield from gen_pe_fir(F, lambda: faLista(brute(), frozenset(sigle or ()), A, H, C))
	lista = ListaAparat(semn, sem, canale, total, sablon, int((time.monotonic() - inceput) * 1000))
	_LISTE.pop(semn, None)
	_LISTE[semn] = lista
	while len(_LISTE) > MAX_LISTE_APARAT:
		_LISTE.popitem(last=False)
	_jurnal("playlist facut: %d canale din %d, %d ms" % (len(canale), total, lista.ms))
	return lista


def gen_canale(sursa, F, C=None, H=None, A=None):
	"""Generator (on slices): source playlist channels [(clean ref, name, group, logo, number)] (gen_lista_aparat)."""
	lista = yield from gen_lista_aparat(sursa, F, C, H, A)
	return lista.canale


def starePlaylist(sursa):
	"""(channels in playlist, channels in source) from the newest source playlist in memory, or None."""
	semn = semnSursa(sursa)
	for k in reversed(_LISTE):
		if k == semn or k.startswith(semn + "|"):
			lista = _LISTE[k]
			return len(lista.canale), lista.total
	return None


# ---------------------------------------------------------------- the playlist

BAZA = "\x00"     # location of http://<host>/tv-external/<key>/ address in template (_cleanText removes any < " " from names).


def sablonM3u(canale, sigle, A=None, total=None):
	"""#EXTM3U with guide address (and a comment when the list is truncated), then for each channel #EXTINF (tvg-id,
	tvg-name, tvg-chno, tvg-logo, group-title) and stream address; BASE replacing the start of addresses."""
	A = _a(A)
	randuri = ['#EXTM3U x-tvg-url="%sguide.xml" url-tvg="%sguide.xml"' % (BAZA, BAZA)]
	if total is not None and total > len(canale):
		randuri.append("# HD Satelit: " + _t("Canale în listă: %s din %s. Alege un satelit sau o listă.") % (
			len(canale), total))
	for ref, nume, grup, sigla, numar in canale:
		cod = A.codCanal(ref)
		nume = A._curataText(nume) or cod
		semne = ['tvg-id="%s"' % cod, 'tvg-name="%s"' % nume]
		if numar:
			semne.append('tvg-chno="%d"' % int(numar))
		if sigla and sigle and sigla in sigle:
			semne.append('tvg-logo="%slogo/%s.png"' % (BAZA, sigla))
		if grup:
			semne.append('group-title="%s"' % grup)
		randuri.append("#EXTINF:-1 %s,%s" % (" ".join(semne), nume))
		randuri.append(BAZA + cod + ".ts")
	return "\n".join(randuri) + "\n"


def aplicaSablon(sablon, gazda, cheie_text):
	return sablon.replace(BAZA, "http://%s/tv-external/%s/" % (gazda, cheie_text))


def textM3u(gazda, cheie_text, canale, sigle, A=None, total=None):
	"""The entire playlist for a request (sablonM3u with its address)."""
	return aplicaSablon(sablonM3u(canale, sigle, A, total), gazda, cheie_text)


# ---------------------------------------------------------------- the guide (XMLTV)

def oraXmltv(t):
	"""Unix seconds -> "YYYYMMDDhhmmss +hhmm" in receiver time, with its timezone (tm_gmtoff; without it, from UTC offset).
	Not strftime("%z"), which returns timezone names on some systems."""
	t = int(t)
	lt = time.localtime(t)
	dif = getattr(lt, "tm_gmtoff", None)
	if dif is None:
		dif = calendar.timegm(lt) - t
	semn = "+" if dif >= 0 else "-"
	dif = abs(int(dif)) // 60
	return "%04d%02d%02d%02d%02d%02d %s%02d%02d" % (lt.tm_year, lt.tm_mon, lt.tm_mday, lt.tm_hour, lt.tm_min, lt.tm_sec,
		semn, dif // 60, dif % 60)


def curatXml(text, maxim):
	"""Text from EPG for XML: DVB new line (0x8A) becomes a new line, without characters that XML 1.0 does not accept,
	truncated to `maxim` signs (before escape)."""
	if text is None:
		return ""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	text = str(text).replace("\x8a", "\n").replace("\r\n", "\n").replace("\r", "\n")
	return _XML_RAU.sub("", text).strip()[:maxim]


def _x(text):
	return html.escape(text, quote=False)


def _xa(text):
	return html.escape(text, quote=True)


def textEmisiune(ev, cod):
	"""lookupEvent "IBDTSE" tuple -> <programme> or "" (without start, duration, or title)."""
	if not ev or len(ev) < 6:
		return ""
	_id, inceput, durata, titlu, scurta, lunga = ev[:6]
	if inceput is None or durata is None:
		return ""
	titlu = curatXml(titlu, MAX_TITLU)
	if not titlu:
		return ""
	try:
		inceput = int(inceput)
		sfarsit = inceput + max(0, int(durata))
	except (TypeError, ValueError):
		return ""
	scurta = curatXml(scurta, MAX_DESC)
	lunga = curatXml(lunga, MAX_DESC)
	rez = ['  <programme start="%s" stop="%s" channel="%s">\n    <title>%s</title>\n' % (oraXmltv(inceput),
		oraXmltv(sfarsit), _xa(cod), _x(titlu))]
	desc = lunga
	if scurta and scurta != titlu and scurta != lunga:
		if len(scurta) <= MAX_SUBTITLU and "\n" not in scurta:
			rez.append("    <sub-title>%s</sub-title>\n" % _x(scurta))
		elif not lunga:
			desc = scurta
		elif not lunga.startswith(scurta):
			desc = (scurta + "\n" + lunga)[:MAX_DESC]
	if desc:
		rez.append("    <desc>%s</desc>\n" % _x(desc))
	rez.append("  </programme>\n")
	return "".join(rez)


def epgReceptor(ref, acum, minute):
	"""Programs of channel `ref` from `acum` (including current one) for `minute` minutes: [(I, B, D, T, S, E)]."""
	from enigma import eEPGCache
	return eEPGCache.getInstance().lookupEvent(["IBDTSE", (ref, 0, int(acum), int(minute))]) or []


def gen_xmltv(canale, epg, acum, zile=ZILE_GHID, maxim=MAX_OCTETI_XML, A=None):
	"""Generator (sliced): XMLTV guide for channels, compressed (gzip). First all <channel> tags, then
	<programme> channel by channel (DTD order). -> (gzip bytes, XML bytes, programs, channels with programs)."""
	A = _a(A)
	z = zlib.compressobj(6, zlib.DEFLATED, 31)
	bucati = []
	stare = {"octeti": 0}

	def pune(text):
		b = text.encode("utf-8")
		stare["octeti"] += len(b)
		iesit = z.compress(b)
		if iesit:
			bucati.append(iesit)

	pune('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE tv SYSTEM "xmltv.dtd">\n'
		'<tv generator-info-name="HD Satelit" source-info-name="DVB EPG">\n')
	for i, (ref, nume, _g, _s, _n) in enumerate(canale):
		if i % PAS_CANALE == PAS_CANALE - 1:
			yield
		cod = A.codCanal(ref)
		pune('  <channel id="%s">\n    <display-name>%s</display-name>\n  </channel>\n' % (_xa(cod),
			_x(curatXml(nume, 120) or cod)))
	emisiuni = 0
	cu_emisiuni = 0
	minute = int(zile) * 1440
	for i, (ref, _nume, _g, _s, _n) in enumerate(canale):
		try:
			evenimente = epg(ref, acum, minute) or []
		except Exception as e:
			_jurnal("ghidul: EPG-ul canalului %s: %r" % (ref, e))
			evenimente = []
		yield
		if not evenimente:
			continue
		cod = A.codCanal(ref)
		parti = []
		for j, ev in enumerate(evenimente[:MAX_EMISIUNI_CANAL]):
			text = textEmisiune(ev, cod)
			if text:
				parti.append(text)
			if j % PAS_EMISIUNI == PAS_EMISIUNI - 1:
				yield
		if not parti:
			continue
		bloc = "".join(parti)
		if stare["octeti"] + len(bloc) * 2 > maxim:
			_jurnal("ghidul a ajuns la %d octeti: %d canale fara emisiuni" % (stare["octeti"], len(canale) - i))
			break
		pune(bloc)
		emisiuni += len(parti)
		cu_emisiuni += 1
	pune("</tv>\n")
	bucati.append(z.flush())
	return b"".join(bucati), stare["octeti"], emisiuni, cu_emisiuni


class Ghid(object):
	__slots__ = ("semn", "ora", "gz", "octeti", "canale", "emisiuni", "etag")

	def __init__(self, semn, gz, octeti, canale, emisiuni):
		self.semn = semn
		self.ora = time.monotonic()
		self.gz = gz
		self.octeti = octeti
		self.canale = canale
		self.emisiuni = emisiuni
		self.etag = '"g%x-%x-%x"' % (int(time.time()), len(gz), octeti)


_GHID = {"memorie": collections.OrderedDict(), "curent": None, "coada": collections.OrderedDict(), "esec": {}}


def uita():
	"""Clear guide memory, guide queue, and in-memory playlists (probes)."""
	_LISTE.clear()
	_GHID["memorie"].clear()
	_GHID["coada"].clear()
	_GHID["esec"].clear()
	_GHID["curent"] = None


def _gen_lucru(sursa, F, C, H, A, epg):
	canale = yield from gen_canale(sursa, F, C, H, A)
	yield
	rez = yield from gen_xmltv(canale, epg, int(F.acum()), A=A)
	return 200, (rez, len(canale))


def _cere(semn, sursa, F, C, H, A):
	if _GHID["curent"] == semn or semn in _GHID["coada"]:
		return
	_GHID["coada"][semn] = sursa
	_urmatorul(F, C, H, A)


def _urmatorul(F, C, H, A):
	"""Start next job in queue if none is currently running (one generator at a time)."""
	if _GHID["curent"] is not None or not _GHID["coada"]:
		return
	semn, sursa = _GHID["coada"].popitem(last=False)
	_GHID["curent"] = semn
	epg = getattr(F, "epg_interval", None) or epgReceptor
	inceput = time.monotonic()

	def gata(cod, corp):
		_GHID["curent"] = None
		if cod == 200:
			(gz, octeti, emisiuni, cu_emisiuni), numar = corp
			mem = _GHID["memorie"]
			mem.pop(semn, None)
			mem[semn] = Ghid(semn, gz, octeti, numar, emisiuni)
			while len(mem) > MAX_GHIDURI:
				mem.popitem(last=False)
			_GHID["esec"].pop(semn, None)
			_jurnal("ghid facut: %d canale (%d cu emisiuni), %d emisiuni, %d KB (%d KB comprimat), %.1f s" % (numar,
				cu_emisiuni, emisiuni, octeti // 1024, len(gz) // 1024, time.monotonic() - inceput))
		else:
			_GHID["esec"][semn] = time.monotonic()
			_jurnal("ghidul nu s-a facut (%s): %s" % (cod, (corp or {}).get("message") if isinstance(corp, dict) else corp))
		_urmatorul(F, C, H, A)

	C.PeBucati(_gen_lucru(sursa, F, C, H, A, epg), gata, F, termen_s=TERMEN_GHID_S).porneste()


def gen_ghid(sursa, F, C=None, H=None, A=None):
	"""Generator (on slices) for a request: source guide from memory, or after its work (waited at most
	ASTEAPTA_GHID_S). -> Guide or None (work failed or did not finish in time)."""
	C = _c(C)
	H = _h(H)
	A = _a(A)
	semn = semnSursa(sursa)
	inceput = time.monotonic()
	while True:
		acum = time.monotonic()
		g = _GHID["memorie"].get(semn)
		if g is not None:
			varsta = acum - g.ora
			if varsta < VIATA_GHID_S:
				return g
			if varsta < VIATA_MAXIMA_S:
				_cere(semn, sursa, F, C, H, A)   # the old one now, another in the background
				return g
		esec = _GHID["esec"].get(semn)
		if esec is not None and esec >= inceput:
			return None
		_cere(semn, sursa, F, C, H, A)
		if acum - inceput >= ASTEAPTA_GHID_S:
			return None
		yield 200


# ---------------------------------------------------------------- responses /tv-external/<key>/...

def scrieText(request, cod, text, cap=False):
	request.setResponseCode(cod)
	request.setHeader(b"content-type", b"text/plain; charset=utf-8")
	request.setHeader(b"cache-control", b"no-store")
	if cod == 503:
		request.setHeader(b"retry-after", str(int(getattr(request, "hds_retry", 2) or 2)).encode("ascii"))
	return b"" if cap else (text + "\n").encode("utf-8")


def _rest(request):
	return [p.decode("ascii", "replace") if isinstance(p, bytes) else p for p in (getattr(request, "postpath", None) or [])
		if p]


def esteRutaAparat(request):
	rest = _rest(request)
	return len(rest) >= 2 and rest[1] in RUTE


def acceptaGzip(antet):
	"""Accept-Encoding with gzip (no q=0)."""
	for parte in (antet or "").lower().split(","):
		bucati = [b.strip() for b in parte.split(";")]
		if bucati[0] in ("gzip", "x-gzip", "*"):
			return not any(b.replace(" ", "") in ("q=0", "q=0.0", "q=0.00", "q=0.000") for b in bucati[1:])
	return False


def raspundeExtern(request, amanat, cap=False, F=None, C=None, A=None, P=None, H=None):
	"""GET / HEAD on /tv-external/<key>/channels.m3u | guide.xml | logo/<name>.png. Same checks for HEAD and
	GET; HEAD does nothing and does not log usage. 403 from outside local network and for any key that is not a
	device key (wrong, invented, revoked, playlist: same response), 404 for a wrong address."""
	P = _p(P)
	A = _a(A)
	adresa = P._adresaClient(request) or ""
	if not P._esteAdresaLocala(adresa):
		return scrieText(request, 403, _t("Acces permis doar din rețeaua locală."), cap)
	rest = _rest(request)
	if len(rest) < 2:
		return scrieText(request, 404, _t("Adresa nu e bună."), cap)
	cheie, motiv = A.magazin().verificaAparat(rest[0], noteaza=not cap)
	if cheie is None:
		return scrieText(request, 403, motiv, cap)
	if rest[1] == "channels.m3u" and len(rest) == 2:
		return _m3u(request, amanat, rest[0], cheie, cap, F, C, A, P, H)
	if rest[1] == "guide.xml" and len(rest) == 2:
		return _ghid(request, amanat, cheie, cap, F, C, A, P, H)
	if rest[1] == "logo" and len(rest) == 3:
		return _sigla(request, amanat, rest[2], cap, F, C)
	return scrieText(request, 404, _t("Adresa nu e bună."), cap)


def _porneste(request, gen, gata, F, C, termen_s):
	"""A sliced response; the player that leaves stops only its request (guide job continues)."""
	Fx = C._m(F)
	if C._planificator(Fx).numar() >= C.MAX_LUCRARI:
		request.hds_retry = 5
		return scrieText(request, 503, _t("Receptorul are prea multe cereri în lucru. Încearcă din nou."))
	lucru = C.PeBucati(gen, gata, Fx, termen_s=termen_s)
	try:
		request.notifyFinish().addErrback(lucru.opreste)
	except Exception:
		pass
	lucru.porneste()
	return None


def _scrieSiTermina(request, corp):
	try:
		if corp:
			request.write(corp)
		request.finish()
	except Exception as e:
		_jurnal("raspunsul nu a plecat (player plecat?): %r" % (e,))


def _gataText(request):
	"""done(code, body) of PeBucati for a response that has already written (code None) or a text refusal."""
	def gata(cod, corp):
		if cod is None:
			_scrieSiTermina(request, b"")
			return
		if isinstance(corp, dict):
			corp = corp.get("message") or _t("Eroare pe receptor.")
		_scrieSiTermina(request, scrieText(request, cod, corp))
	return gata


def _m3u(request, amanat, cheie_text, cheie, cap, F, C, A, P, H):
	gazda = P._antet(request, b"host") or ""
	if not A.gazdaBuna(gazda):
		return scrieText(request, 400, _t("Adresa receptorului din cerere nu e bună."), cap)
	if cap:
		request.setResponseCode(200)
		request.setHeader(b"content-type", b"audio/x-mpegurl; charset=utf-8")
		request.setHeader(b"cache-control", b"no-store")
		return b""
	C = _c(C)
	Fx = C._m(F)

	def gen():
		inceput = time.monotonic()
		facute = _NUMAR[0]
		lista = yield from gen_lista_aparat(cheie.sursa or {}, Fx, C, H, A)
		text = yield from gen_pe_fir(Fx, lambda: aplicaSablon(lista.sablon, gazda, cheie_text).encode("utf-8", "replace"))
		request.setResponseCode(200)
		request.setHeader(b"content-type", b"audio/x-mpegurl; charset=utf-8")
		request.setHeader(b"cache-control", b"no-store")
		request.setHeader(b"x-content-type-options", b"nosniff")
		request.setHeader(b"content-disposition", b'inline; filename="channels.m3u"')
		request.setHeader(b"content-length", str(len(text)).encode("ascii"))
		# for measurements (curl -D -): from memory or built now, how many channels out of how many, how long it took on the receiver.
		request.setHeader(b"x-hds-lista", b"noua" if lista.nr > facute else b"memorie")
		request.setHeader(b"x-hds-canale", ("%d/%d" % (len(lista.canale), lista.total)).encode("ascii"))
		request.setHeader(b"x-hds-ms", str(int((time.monotonic() - inceput) * 1000)).encode("ascii"))
		yield from gen_scrie(request, (text[i:i + BUCATA_SCRIERE] for i in range(0, len(text), BUCATA_SCRIERE)))
		return None, None

	refuz = _porneste(request, gen(), _gataText(request), Fx, C, TERMEN_LISTA_S + TERMEN_FIR_S)
	return refuz if refuz is not None else amanat


def _anteteGhid(request, g):
	request.setHeader(b"content-type", b"application/xml; charset=utf-8")
	request.setHeader(b"cache-control", b"private, max-age=%d" % VIATA_GHID_S)
	request.setHeader(b"vary", b"Accept-Encoding")
	request.setHeader(b"x-content-type-options", b"nosniff")
	if g is not None:
		request.setHeader(b"etag", g.etag.encode("ascii"))


def _ghid(request, amanat, cheie, cap, F, C, A, P, H):
	if cap:
		request.setResponseCode(200)
		_anteteGhid(request, None)
		return b""
	C = _c(C)
	Fx = C._m(F)
	gz = acceptaGzip(P._antet(request, b"accept-encoding"))
	etag = P._antet(request, b"if-none-match") or ""

	def gen():
		g = yield from gen_ghid(cheie.sursa or {}, Fx, C, H, A)
		if g is None:
			request.hds_retry = REVINO_GHID_S
			return 503, _t("Ghidul TV se pregătește. Mai încearcă peste puțin timp.")
		_anteteGhid(request, g)
		if etag and etag == g.etag:
			request.setResponseCode(304)
			return None, None
		request.setResponseCode(200)
		if gz:
			request.setHeader(b"content-encoding", b"gzip")
			request.setHeader(b"content-length", str(len(g.gz)).encode("ascii"))
			bucati = (g.gz[i:i + BUCATA_SCRIERE] for i in range(0, len(g.gz), BUCATA_SCRIERE))
		else:
			request.setHeader(b"content-length", str(g.octeti).encode("ascii"))
			bucati = bucatiDezarhivate(g.gz)
		yield from gen_scrie(request, bucati)
		return None, None

	refuz = _porneste(request, gen(), _gataText(request), Fx, C, ASTEAPTA_GHID_S + TERMEN_TRIMITERE_S)
	return refuz if refuz is not None else amanat


class Ritm(object):
	"""Response producer (IPushProducer for request.registerProducer): Twisted calls pauseProducing when the link
	buffer is full and resumeProducing when it's empty; writing waits between them, so a large guide doesn't
	stay entirely in link memory when the player reads slowly."""

	def __init__(self):
		self.oprit = False
		self.plecat = False

	def pauseProducing(self):
		self.oprit = True

	def resumeProducing(self):
		self.oprit = False

	def stopProducing(self):
		self.plecat = True


def bucatiDezarhivate(gz):
	"""Guide text from compressed form, in chunks of at most BUCATA_IESIRE bytes (no gzip in Accept-Encoding)."""
	d = zlib.decompressobj(31)
	for i in range(0, len(gz), BUCATA_GZ):
		rest = gz[i:i + BUCATA_GZ]
		while rest:
			iesit = d.decompress(rest, BUCATA_IESIRE)
			rest = d.unconsumed_tail
			if iesit:
				yield iesit
	iesit = d.flush()
	if iesit:
		yield iesit


def gen_scrie(request, bucati):
	"""Generator (sliced): writes chunks to response, one per step, at link speed (Rate). -> True if all
	written, False if player left."""
	ritm = Ritm()
	inregistrat = False
	try:
		request.registerProducer(ritm, True)
		inregistrat = True
	except Exception:
		pass
	try:
		for bucata in bucati:
			while ritm.oprit and not ritm.plecat:
				yield 50
			if ritm.plecat:
				return False
			request.write(bucata)
			yield
		return True
	finally:
		if inregistrat:
			try:
				request.unregisterProducer()
			except Exception:
				pass


def _sigla(request, amanat, fisier, cap, F, C):
	C = _c(C)
	Fx = C._m(F)
	nume = fisier[:-4] if fisier.endswith(".png") else ""
	if not nume or not C._NUME_SIGLA.match(nume):
		return scrieText(request, 404, _t("Sigla nu există pe receptor."), cap)
	sigle = C._MEMORIE["sigle"]
	if sigle is None:
		C.porneste_cautarea_siglelor(Fx)
		request.hds_retry = 3
		return scrieText(request, 503, _t("Sigla nu există pe receptor."), cap)
	if nume not in sigle:
		return scrieText(request, 404, _t("Sigla nu există pe receptor."), cap)

	def png(octeti):
		request.setResponseCode(200)
		request.setHeader(b"content-type", b"image/png")
		request.setHeader(b"cache-control", b"private, max-age=86400")
		request.setHeader(b"x-content-type-options", b"nosniff")
		return octeti

	if cap:
		return png(b"")

	def dupa(octeti):
		if octeti is None:
			_scrieSiTermina(request, scrieText(request, 404, _t("Sigla nu există pe receptor.")))
		else:
			_scrieSiTermina(request, png(octeti))

	rez = C.cere_sigla(Fx, nume, dupa)
	if rez is C.LA_FIR:
		return amanat
	if rez is None:
		return scrieText(request, 404, _t("Sigla nu există pe receptor."))
	return png(rez)


# ---------------------------------------------------------------- Page API

def campuriCerere(request):
	"""POST fields /api/tv-aparat-*, taken directly from request.args, each with its limit."""
	rez = {}
	for cheie, maxim in ((b"nume", 200), (b"sursa", 16), (b"id", 128), (b"buchet", 128), (b"text", 120),
			(b"filtre", 8 * 1024), (b"eticheta", 300), (b"furnizor", 300), (b"grupa", 32)):
		v = (getattr(request, "args", None) or {}).get(cheie)
		if v:
			x = v[0]
			rez[cheie.decode("ascii")] = (x.decode("utf-8", "replace") if isinstance(x, bytes) else str(x))[:maxim]
	return rez


def adresePentru(gazda, cheie_text):
	baza = "http://%s/tv-external/%s/" % (gazda, cheie_text)
	return baza + "channels.m3u", baza + "guide.xml"


def adauga(campuri, cine, browser_nume, gazda, A=None, C=None):
	"""POST /api/tv-device-add -> (code, response). Addresses (with key) are provided only now."""
	A = _a(A)
	if not A.gazdaBuna(gazda):
		return 400, {"result": False, "message": _t("Adresa receptorului din cerere nu e bună.")}
	sursa, motiv = sursaDin(campuri, C)
	if sursa is None:
		return 400, {"result": False, "message": motiv}
	text, c, motiv = A.magazin().creeazaAparat(campuri.get("nume"), sursa, cine or "", browser_nume or "")
	if text is None:
		return 400, {"result": False, "message": motiv}
	m3u, ghid = adresePentru(gazda, text)
	_jurnal("aparat adaugat %s (%s)" % (c.id, sursa.get("fel")))
	return 200, {"result": True, "id": c.id, "nume": c.nume, "m3u": m3u, "ghid": ghid,
		"message": _t("Aparatul %s a fost adăugat.") % c.nume}


def redenumeste(campuri, A=None):
	A = _a(A)
	ok, motiv = A.magazin().redenumeste((campuri.get("id") or "")[:16], campuri.get("nume"))
	if not ok:
		return 400, {"result": False, "message": motiv}
	return 200, {"result": True, "message": _t("Aparatul a fost redenumit.")}


# ---------------------------------------------------------------- page chunks

def _inlocuieste(sablon, valori):
	for k, v in valori.items():
		sablon = sablon.replace("__A_%s__" % k, html.escape(v, quote=True))
	return sablon


def texteJs():
	"""Script texts, as safe JSON in <script>."""
	text = json.dumps(texte(), ensure_ascii=False)
	return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def inPagina(pagina):
	"""Page chunks (/tv: __DEVICE_CARD__, /channels: __DEVICE_DIALOG__; both: __DEVICE_STYLE__,
	__DEVICE_JS__, __DEVICE_TEXTS__, __DEVICE_MAX__) and __A_<key>__ texts, translated to interface language.
	Called before user data (page config), so a browser name cannot be mistaken for a text location."""
	pagina = (pagina.replace("__APARATE_STIL__", STIL).replace("__APARATE_CARD__", CARD)
		.replace("__APARATE_DIALOG__", DIALOG).replace("__APARATE_JS__", JS).replace("__APARATE_TEXTE__", texteJs())
		.replace("__APARATE_MAX__", str(int(MAX_CANALE_APARAT))))
	return _inlocuieste(pagina, texte())


ADRESE = """<div class="aparat-adrese ascuns" role="status">
	<p class="aparat-mesaj"></p>
	<label>__A_adresa_m3u__<span class="copiere"><input type="text" readonly class="adresa-m3u"><button type="button" class="copiaza">__A_copiaza__</button></span></label>
	<label>__A_adresa_ghid__<span class="copiere"><input type="text" readonly class="adresa-ghid"><button type="button" class="copiaza">__A_copiaza__</button></span></label>
	<p class="nota">__A_o_data__</p>
  </div>"""

STIL = """
  .aparat-form{display:grid;grid-template-columns:1fr;gap:8px;margin:12px 0 0;}
  .aparat-form label,.aparat-adrese label{display:grid;gap:4px;font-size:.92rem;}
  .aparat-form input,.aparat-form select,.aparat-adrese input,.aparat-rand input{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;width:100%;box-sizing:border-box;}
  .aparat-form button,.aparat-adrese button,.aparat-rand button{min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:var(--panou);color:var(--text);font:inherit;cursor:pointer;}
  .aparat-form button.principal{background:var(--accent,#2f6fd6);color:#fff;border-color:transparent;justify-self:start;}
  .aparat-form button:disabled{opacity:.5;cursor:default;}
  .aparat-adrese{margin:12px 0 0;padding:12px;border:1px solid var(--accent,#2f6fd6);border-radius:8px;display:grid;gap:10px;}
  .aparat-adrese p{margin:0;line-height:1.45;}
  .copiere{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px;}
  .aparat-rand .butoane-rand{display:flex;flex-wrap:wrap;gap:8px;}
  .aparat-rand .redenumire{grid-column:1 / -1;display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:8px;}
  .ajutor-aparate{margin:12px 0 0;}
  .ajutor-aparate ul{margin:6px 0 0;padding-left:20px;line-height:1.5;font-size:.92rem;}
  .ajutor-aparate li{margin:0 0 6px;}
  .aparat-stare{margin:8px 0 0;line-height:1.45;font-size:.92rem;}
  .aparat-stare:empty{display:none;}
  .aparat-stare.eroare{color:#ffb4a8;}
  .aparat-marime{margin:8px 0 0;}
  .aparat-marime:empty{display:none;}
  .aparat-rand .taiat{display:block;color:var(--galben,#c9a227);font-size:.8rem;margin-top:2px;line-height:1.35;}
  .ascuns{display:none !important;}
  #dialogAparat .dialog-cutie{max-width:760px;}
  #laPlaylisturi{display:inline-flex;align-items:center;text-decoration:none;vertical-align:middle;box-sizing:border-box;}
  @media (min-width:700px){ .aparat-form{grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto;align-items:end;} }
  @media (max-width:560px){ .aparat-rand .redenumire{grid-template-columns:1fr;} }
"""

CARD = """<section class="card" id="cardAparate">
  <h2>__A_titlu__</h2>
  <p class="nota">__A_intro__</p>
  <ul class="lista" id="aparate"></ul>
  <form class="aparat-form" id="formAparat" autocomplete="off">
	<label>__A_nume__<input type="text" id="aparatNume" maxlength="40" placeholder="__A_nume_exemplu__" required></label>
	<label>__A_canale__<select id="aparatSursa"><option value="toate">__A_toate__</option></select></label>
	<button type="submit" class="principal" id="aparatAdauga">__A_adauga__</button>
  </form>
  <p class="nota aparat-marime" id="aparatMarime"></p>
  <p class="aparat-stare" role="status"></p>
  """ + ADRESE + """
  <details class="ajutor-aparate"><summary>__A_ajutor__</summary>
	<ul><li>__A_ajutor_kodi__</li><li>__A_ajutor_emby__</li><li>__A_ajutor_vlc__</li></ul>
	<p class="nota">__A_ajutor_limite__</p>
  </details>
</section>"""

DIALOG = """<div id="dialogAparat" class="dialog-live ascuns" role="dialog" aria-modal="true" aria-labelledby="dialogAparatTitlu">
  <div class="dialog-cutie">
	<div class="dialog-antet"><h2 id="dialogAparatTitlu">__A_din_canale__</h2><button type="button" id="dialogAparatInchide" aria-label="__A_inchide__">&#10005;</button></div>
	<p class="nota" id="dialogAparatLista"></p>
	<p class="nota">__A_din_canale_text__</p>
	<form class="aparat-form" id="formAparatCanale" autocomplete="off">
	  <label>__A_nume__<input type="text" id="aparatNumeCanale" maxlength="40" placeholder="__A_nume_exemplu__" required></label>
	  <button type="submit" class="principal" id="aparatAdaugaCanale">__A_adauga__</button>
	</form>
	<p class="aparat-stare" role="status"></p>
	""" + ADRESE + """
	<p class="nota"><a href="/tv#cardAparate">__A_vezi_tv__</a></p>
  </div>
</div>"""

# Common script for both pages: add request and address box (copying works even without HTTPS, where navigator.clipboard
# is missing: text is selected and copied with execCommand; otherwise the user copies it manually).
JS = """
function aparatStare(radacina, text, eroare){
  var e = radacina.querySelector(".aparat-stare");
  e.textContent = text || "";
  e.classList.toggle("eroare", !!eroare);
}
function aparatAdrese(cutie, d){
  cutie.querySelector(".aparat-mesaj").textContent = d.message || "";
  cutie.querySelector(".adresa-m3u").value = d.m3u || "";
  cutie.querySelector(".adresa-ghid").value = d.ghid || "";
  cutie.classList.remove("ascuns");
  Array.prototype.forEach.call(cutie.querySelectorAll(".copiaza"), function(b){
	b.onclick = function(){
	  var camp = b.parentNode.querySelector("input");
	  camp.focus(); camp.select();
	  var ok = false;
	  try { ok = document.execCommand("copy"); } catch(e) { ok = false; }
	  b.textContent = ok ? TA.copiat : TA.copiaza;
	  if(!ok){ cutie.querySelector(".aparat-mesaj").textContent = TA.copiaza_manual; }
	};
  });
  cutie.querySelector(".adresa-m3u").focus();
}
function aparatAdauga(campuri, buton, cutie, laFinal){
  buton.disabled = true;
  var p = new URLSearchParams();
  Object.keys(campuri).forEach(function(k){ if(campuri[k] !== undefined && campuri[k] !== null){ p.set(k, campuri[k]); } });
  cutie.classList.add("ascuns");
  return cerere("/api/tv-device-add", "POST", p).then(function(d){
	buton.disabled = false;
	if(!d.result){ throw new Error(d.message || TA.nu_raspunde); }
	aparatAdrese(cutie, d);
	if(laFinal){ laFinal(d); }
	return d;
  }, function(e){ buton.disabled = false; throw e; });
}
// fereastra "Adresa fixa pentru un aparat" (/channels si /search); o = {eticheta: lista si filtrele, pentru om; numar:
// cate canale are lista; campuri(): sursa, buchet, text si filtre (aparate_web.sursaDin); inapoi: butonul care a
// deschis-o}. Pagina da MAX_CANALE_APARAT si, pentru adaugare, cerere(cale, metoda, date).
var APARAT = {o: null};
function aparatDeschide(o){
  var d = document.getElementById("dialogAparat");
  APARAT.o = o;
  document.getElementById("dialogAparatLista").textContent = o.eticheta || "";
  d.querySelector(".aparat-adrese").classList.add("ascuns");
  // lista e mai mare decat primeste un aparat: se spune dinainte (playlistul pune intai satelitul televizorului)
  aparatStare(d, o.numar > MAX_CANALE_APARAT ? TA.taiat.replace("%s", MAX_CANALE_APARAT).replace("%s", o.numar) : "");
  document.getElementById("formAparatCanale").classList.remove("ascuns");
  d.classList.remove("ascuns");
  document.getElementById("aparatNumeCanale").focus();
}
function aparatInchide(){
  document.getElementById("dialogAparat").classList.add("ascuns");
  if(APARAT.o && APARAT.o.inapoi){ try { APARAT.o.inapoi.focus(); } catch(e) {} }
}
if(document.getElementById("dialogAparat")){
  document.getElementById("dialogAparatInchide").addEventListener("click", aparatInchide);
  document.getElementById("dialogAparat").addEventListener("click", function(e){
	if(e.target === document.getElementById("dialogAparat")){ aparatInchide(); }
  });
  document.addEventListener("keydown", function(e){
	if(e.key === "Escape" && !document.getElementById("dialogAparat").classList.contains("ascuns")){ aparatInchide(); }
  });
  document.getElementById("formAparatCanale").addEventListener("submit", function(e){
	e.preventDefault();
	var d = document.getElementById("dialogAparat"), c = APARAT.o.campuri();
	c.nume = document.getElementById("aparatNumeCanale").value;
	c.eticheta = APARAT.o.eticheta || "";
	aparatStare(d, TA.se_adauga);
	aparatAdauga(c, document.getElementById("aparatAdaugaCanale"), d.querySelector(".aparat-adrese"), function(){
	  aparatStare(d, "");
	  document.getElementById("formAparatCanale").classList.add("ascuns");
	  document.getElementById("aparatNumeCanale").value = "";
	}).catch(function(err){ aparatStare(d, err.message || TA.nu_raspunde, true); });
  });
}
"""
