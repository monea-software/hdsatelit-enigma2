# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Movies and series (VOD) from internet television: source layer.

Screens (Screens/HdsFilmeSeriale.py) and web page (HdsWebControl/filme_seriale_web.py) talk ONLY to functions here,
so another source (Stalker portal, home media library with similar API) enters with a new class, without new screens.
No stream address, no user, and no password leave the layer: titles carry only id, name, rating, year, and poster
address (which goes to HdsVodPoze, not to the web page).

Measured on 13.11.2026 with a real Xtream account (145.656 for movies, 44.127 for series): the entire movie list requires 44
s, a category 0,5 s, a movie page 0,3 s. So rows are requested by category, as needed; the entire list is read only for "Recently
added" (once a day, in the background, the first 60 are remembered) and for search (on the fly, the first 100 found).

"Recently added" no longer passes every title through json: on a ARMv7 receiver with 2 cores, a list of 146.075 movies (49,8 MB)
required ~207 s of CPU (0,34 ms json + 1,08 ms _title per title), exceeded the read timeout and was never written, and every
screen opening started it over with a full core. Now the addition date is searched with a byte expression (C) and only the
few dozen titles at the top are read with json, at the end (_top): on the same receiver the entire list comes in 32-43 s (network)
with ~13 s of CPU on its thread, and a key pressed in the meantime responds in 0,1-1,4 s. The list from disk is shown instantly
(0,7 s), and the refresh runs on its queue, without delaying the search or category rows.
"""
import hashlib
import heapq
import json
import os
import re
import threading
import time
import uuid
from collections import OrderedDict

from Components import HdsIptvSurse as I
from Components import HdsIptvClient as C
from Components import HdsVodBiblioteca as B


def N_(text):
	return text


def _tradus(text):
	try:
		return _(text)
	except NameError:  # PC tests
		return text


def descriereTradusa(text, cine=None):
	"""Same 'Translate EPG' option and target language for VOD details. The
	original remains in the model; the delayed result redraws only the live page.
	"""
	from Components import HdsTraducereEpg as E
	return E.traducere("lunga", text, cine=cine)


FILME, SERIALE = "filme", "seriale"


def _memorieMica():
	"""Receivers with less than 600 MB (ZGEMMA H8.2H: 334 MB system-visible) keep fewer rows in memory."""
	try:
		with open("/proc/meminfo") as f:
			for rand in f:
				if rand.startswith("MemTotal:"):
					return int(rand.split()[1]) < 600 * 1024
	except (IOError, OSError, ValueError, IndexError):
		pass
	return False


RAND_ACASA = 30                 # titles of a row on the home page; the last tile opens all of them in the grid
MAX_RAND = 3000                 # titles kept from a category (the largest at the tested provider: 2.408)
MAX_RANDURI = 6 if _memorieMica() else 16   # categories kept in memory (a category of 3.000 titles: ~1,6 MB on PC)
PASTREAZA_S = 3600
MAX_RECENTE = 60
RECENTE_S = 24 * 3600
RECENTE_PAUZA_S = 3600          # after a failed read, next attempt in one hour, not on every screen opening
MAX_LISTA_INTREAGA = 512 * 1024 * 1024   # the full list passes through memory only in chunks: the limit is only for a broken server
TERMEN_LISTA_S = 20 * 60        # full list on a slow link (50 MB at 1 Mbit/s = ~7 min); a silent request drops after C.TERMEN_S
MAX_CAUTARE = 100
TERMEN_CAUTARE_S = 90
MAX_EPISOADE = 3000
MAX_SEZOANE = 200
MAX_LUCRARI = 48
_NUMAR = re.compile(r"^[0-9]{1,12}$")
_EXT = re.compile(r"^[A-Za-z0-9]{1,5}$")
_PREFIX = re.compile(r"^[\s|\[\(]*([A-Za-z]{2,5})[\s|\]\):\-]")
_AN = re.compile(r"\((19[0-9]{2}|20[0-9]{2})\)\s*$")

E_FARA_SURSA = N_("Nu ai niciun cont IPTV cu filme. Apasă OK ca să adaugi contul primit de la furnizor. Îl găsești și în Meniu > Setări > Surse de pe internet > IPTV.")
E_NU_RASPUNDE = N_("Serverul furnizorului nu răspunde. Încearcă din nou peste câteva clipe.")
E_LIPSA = N_("Titlul nu mai este la furnizor.")
E_OCUPAT = N_("Se încarcă alte pagini. Încearcă din nou peste câteva clipe.")
E_EXPIRAT = N_("Pagina a expirat. Deschide-o din nou.")


def _numar(v):
	v = str(v if v is not None else "").strip()
	return v if _NUMAR.fullmatch(v) else ""


def _text(v, maxim=2000):
	if not isinstance(v, (str, int, float)):
		return ""
	return " ".join("".join(c if ord(c) >= 32 and ord(c) != 127 else " " for c in str(v)).split())[:maxim]


def _poza(v):
	if isinstance(v, list):
		v = v[0] if v else ""
	v = str(v or "").strip()
	return v[:I.MAX_ADRESA] if v.lower().startswith(("http://", "https://")) and " " not in v else ""


def _nota(v):
	try:
		n = float(str(v).replace(",", "."))
	except (TypeError, ValueError):
		return ""
	return "%.1f" % n if 0 < n <= 10 else ""


_AN_ORIUNDE = re.compile(r"(19[0-9]{2}|20[0-9]{2})")


def _an(*valori):
	for v in valori:
		m = _AN_ORIUNDE.search(str(v or ""))
		if m:
			return m.group(1)
	return ""


def _durata(secunde, text=""):
	try:
		s = int(float(secunde))
	except (TypeError, ValueError):
		s = 0
	if s <= 0:
		m = re.match(r"^(\d{1,2}):(\d{2}):(\d{2})$", str(text or "").strip())
		if m:
			s = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
		else:
			m = re.match(r"^(\d{1,4})\s*(min)?", str(text or "").strip())
			s = int(m.group(1)) * 60 if m else 0
	return s if 0 < s < 48 * 3600 else 0


_PREFIX_TITLU = re.compile(r"^\s*[|\[(]\s*[A-Za-z]{2,5}\s*[|\])]\s*[-:]?\s*")


def numeCurat(nume):
	"""A title's display name, without the provider's country prefix ("|DE| Der Pate (1972)" -> "Der Pate (1972)")."""
	n = I.numeCurat(nume)
	return _PREFIX_TITLU.sub("", n).strip() or n


def _numeFaraAn(nume):
	return _AN.sub("", nume).strip() or nume


def textDurata(secunde):
	"""1 h 52 min / 48 min; empty at 0."""
	if not secunde:
		return ""
	m = (int(secunde) + 30) // 60
	return (_tradus(N_("%d h %02d min")) % (m // 60, m % 60)) if m >= 60 else (_tradus(N_("%d min")) % m)


def prefixLimba(nume):
	m = _PREFIX.match(nume or "")
	return m.group(1).upper() if m else ""


# Country/language prefixes that providers put in category names ("|DE| KINO", "AT | SPORT"), based on interface language: a language spoken
# in multiple countries brings all its countries (German: DE, AT, CH). The country from the chosen language (de_AT) comes first.
PREFIXE_LIMBA = {
	"ro": ("RO", "MD"), "de": ("DE", "GER", "AT", "CH"), "en": ("EN", "ENG", "UK", "GB", "US", "IE", "CA", "AU"),
	"fr": ("FR", "BE", "CH", "CA"), "it": ("IT", "ITA", "CH"), "es": ("ES", "SPA", "LAT", "MX", "AR"), "pt": ("PT", "BR"),
	"nl": ("NL", "BE"), "pl": ("PL", "POL"), "tr": ("TR", "TUR"), "hu": ("HU", "HUN"), "cs": ("CZ", "CS", "SK"),
	"sk": ("SK", "CZ"), "bg": ("BG", "BUL"), "el": ("GR", "GRE", "CY"), "ru": ("RU", "RUS"), "uk": ("UA", "UKR"),
	"sr": ("RS", "SRB", "EXYU", "YU"), "hr": ("HR", "CRO", "EXYU", "YU"), "sl": ("SI", "SLO", "EXYU"), "bs": ("BA", "EXYU"),
	"mk": ("MK", "EXYU"), "sq": ("AL", "ALB", "XK"), "ar": ("AR", "ARB", "ARAB"), "fa": ("IR", "PER"), "sv": ("SE", "SWE"),
	"da": ("DK", "DAN"), "nb": ("NO", "NOR"), "no": ("NO", "NOR"), "fi": ("FI", "FIN"), "lt": ("LT",), "lv": ("LV",),
	"et": ("EE", "EST"), "he": ("IL", "ISR"), "hi": ("IN", "IND"), "ja": ("JP",), "ko": ("KR",), "zh": ("CN", "CHN", "TW", "HK"),
}


def prefixeTara(limba):
	""""de_AT" -> ("AT", "DE", "GER", "CH"); "ro_RO" -> ("RO", "MD"); unknown language -> its code."""
	limba = (limba or "").replace("-", "_")
	cod, _s, tara = limba.partition("_")
	cod, tara = cod.lower()[:3], tara.upper()[:3]
	rez = list(PREFIXE_LIMBA.get(cod, (cod.upper(),) if cod else ()))
	if tara and tara in rez:
		rez.remove(tara)
	return tuple(([tara] if tara else []) + rez)


def ordoneazaCategorii(categorii, limba):
	"""Country categories (by interface language) first, then those for all languages, then English, then the rest, in
	provider order. With 'My country categories first' = No, provider order is untouched."""
	if not activ("tara"):
		return list(categorii)
	tari = prefixeTara(limba)
	engleza = PREFIXE_LIMBA["en"]
	def loc(c):
		p = prefixLimba(c[1])
		if p and p in tari:
			return tari.index(p) * 0.01
		if p in ("MULTI", "MULT", "ALL", "INT"):
			return 1
		if p in engleza:
			return 2
		return 3
	return [c for _i, c in sorted(enumerate(categorii), key=lambda x: (loc(x[1]), x[0]))]


def activ(functie):
	"""Yes/No settings in 'Internet TV functions': pictures, continue, recent, country (Yes when no config exists, on PC)."""
	try:
		from Components.config import config
		return bool(getattr(config.usage, "hds_vod_" + functie).value)
	except Exception:
		return functie != "postere_mari"


def _limbaReceptor():
	try:
		from Components.config import config
		return config.osd.language.value or "ro_RO"
	except Exception:
		return "ro"


def _pista(d, fel):
	"""Audio or video track from provider response (an ffprobe dict) -> short text."""
	if not isinstance(d, dict):
		return ""
	codec = _text(d.get("codec_name"), 20).upper().replace("EAC3", "E-AC-3").replace("AC3", "AC-3")
	if fel == "video":
		try:
			l, h = int(d.get("width") or 0), int(d.get("height") or 0)
		except (TypeError, ValueError):
			l, h = 0, 0
		parti = []
		if h >= 2000 or l >= 3800:
			parti.append("4K")
		elif h >= 1000 or l >= 1900:
			parti.append("1080p")
		elif h >= 700:
			parti.append("720p")
		elif h:
			parti.append("%dp" % h)
		if codec:
			parti.append(codec)
		tr = str(d.get("color_transfer") or "")
		if tr == "smpte2084":
			parti.append("HDR10")
		elif tr == "arib-std-b67":
			parti.append("HLG")
		return " ".join(parti)
	tags = d.get("tags") if isinstance(d.get("tags"), dict) else {}
	limba = _text(tags.get("language"), 8)
	try:
		canale = int(d.get("channels") or 0)
	except (TypeError, ValueError):
		canale = 0
	parti = [x for x in (limba.upper() if limba and limba != "und" else "", {6: "5.1", 8: "7.1", 2: "2.0", 1: "1.0"}.get(canale, ""), codec) if x]
	return " ".join(parti)


# Top row of the screen: source types, in order (Components/HdsVodDisc, Components/HdsVodServere).
GRUPE = (("iptv", N_("Furnizor IPTV")), ("disc", N_("Pe disc")), ("emby", N_("Emby")), ("jellyfin", N_("Jellyfin")))


T_CONT_IPTV = N_("contul IPTV (%s)")


def numeSursa(src):
	"""The source as said to the person, with its own name: "Emby (Living room)", "contul IPTV (My account)"."""
	grupa = _tradus(dict(GRUPE).get(src.grupa, ""))
	if src.grupa == "iptv":
		return _tradus(T_CONT_IPTV) % src.nume
	return "%s (%s)" % (grupa, src.nume) if src.nume and src.nume != grupa else grupa


class Sursa(object):
	"""Common form of a movie and series source. All functions run on the worker thread (they have network)."""
	fel = ""
	grupa = "iptv"
	continuaPeServer = False     # 'Continue' row comes from the server (position kept there), not from the local file
	cu_recente_locale = False    # recent(type) provides the only 'Recently added' (without the full list written to flash)

	def __init__(self, s):
		self.s = s
		self.id = s.get("id") or ""
		self.nume = _text(s.get("nume") or s.get("name"), 80) or self.id

	def categorii(self, tip):
		raise NotImplementedError

	def rand(self, tip, categorie):
		raise NotImplementedError

	def toate(self, tip):
		"""All titles, on the fly (generator); only for recent and search."""
		raise NotImplementedError

	def detalii(self, tip, titlu_id):
		raise NotImplementedError

	def referinta(self, cheie):
		"""Playback reference (via local relay, without access data in it)."""
		return I.refCanal(self.id, cheie) if I.cheieBuna(cheie) else None

	# ---- the whole library, page by page (Components/HdsVodBiblioteca.py)

	def file(self):
		"""[(tab, request)] of the library, after "Home": here the categories of the provider, as tiles; each opens its titles."""
		return [(tip, B.cerere(fel="categorii", tip=tip)) for tip in (FILME, SERIALE)]

	def listaGrila(self, c):
		"""All titles of a request, for a source whose list is on the receiver."""
		if c.get("fel") == "categorii":
			return [{"id": a, "nume": b, "dosar": B.cerere(fel="titluri", tip=c.get("tip"), **{"in": a})} for a, b in
				categoriiTinute(self, c.get("tip") or FILME)]
		return randTinut(self, c.get("tip") or FILME, c.get("in") or "") if c.get("in") and self.idBun(c["in"]) else []

	def _ordonata(self, c):
		"""The list of a request in its order; kept for the next pieces of the same grid."""
		text, acum = B.scrie(c), time.monotonic()
		tinuta = getattr(self, "_grilaTinuta", None)
		if tinuta is None or tinuta[0] != text or acum - tinuta[1] > 120:
			lista = self.listaGrila(c)
			if c.get("fel") != "categorii":          # the provider's order of the categories stays
				from Components import HdsVodPozitii as Z

				def k(t):
					return Z.cheie(self.id, t.get("cheie") or "s" + str(t.get("id") or ""))
				lista = B.ordoneaza(lista, c, lambda t: Z.progres(k(t)) >= 1, lambda t: Z.favorit(k(t)))
			tinuta = self._grilaTinuta = (text, acum, lista)
		return tinuta[2]

	def uitaGrila(self):
		self._grilaTinuta = None

	def pagina(self, c, de_la, cate):
		"""-> (total, titles de_la..de_la+cate) of a request."""
		lista = self._ordonata(c)
		return len(lista), [dict(t, tip=t.get("tip") or c.get("tip") or FILME) for t in lista[de_la:de_la + cate]]

	def litera(self, c, litera):
		"""Where the titles with this first letter start, in the order by name (HdsVodBiblioteca.loculLiterei)."""
		lista = self._ordonata(c)
		if c.get("fel") == "categorii":          # in the order of the provider: the first one with this letter, else -1 (no move)
			nume = [B.numeSortat(re.sub(r"^(\W*\w{2,5}\s*[|:\]])?\W*", "", t["nume"])) for t in lista]
			return {"dosare": 0, "loc_dosare": 0, "loc": next((i for i, x in enumerate(nume) if x.startswith(litera.casefold())), -1)}
		return B.loculLiterei(lista, litera, bool(c.get("invers")))

	def optiuni(self, c):
		"""What the order and filters button offers: {"sortari": [...], "genuri": [(id, name)], "ani": [...]}"""
		lista = self.listaGrila(c)
		return {"sortari": [s for s in B.SORTARI if s != "nota" or any(t.get("nota") for t in lista)], "genuri": [],
			"ani": sorted(set(str(t.get("an")) for t in lista if t.get("an")), reverse=True)}

	def randAcasa(self, tip, categorie):
		"""A row of the home page: -> (first titles, how many there are)."""
		lista = randTinut(self, tip, categorie)
		return lista[:RAND_ACASA], len(lista)

	def idBun(self, x):
		"""A category or title ID of this source (Xtream: numbers)."""
		return bool(_numar(x))

	def recente(self, tip):
		return []

	def cate(self, tip):
		"""How many movies or series the source has; 0 = it does not know without reading everything."""
		return 0

	def cautaServer(self, tip, text):
		"""Search performed by server (None = our search through all titles)."""
		return None

	def pozitieServer(self, cheie):
		"""Position kept on server (seconds) or None."""
		return None

	def inRedare(self, cheie, pozitie, durata):
		"""Player, at 30s (on main thread: no network here)."""

	def progres(self, cheie, pozitie, durata, fel):
		"""Player: type = "start" | "progress" | "stopped" (media servers keep position; sent on a thread)."""


class SursaXtream(Sursa):
	fel = "xtream"
	_ACTIUNI = {FILME: ("get_vod_categories", "get_vod_streams", "get_vod_info", "vod_id"),
		SERIALE: ("get_series_categories", "get_series", "get_series_info", "series_id")}

	def _lista(self, actiune, parametri=None):
		return C.listaXtream(self.s, actiune, parametri)

	def categorii(self, tip):
		rez = []
		for c in self._lista(self._ACTIUNI[tip][0]):
			if isinstance(c, dict) and _numar(c.get("category_id")):
				rez.append((_numar(c.get("category_id")), I.numeCurat(c.get("category_name")) or "?"))
			if len(rez) >= I.MAX_GRUPE:
				break
		return rez

	def _titlu(self, tip, f):
		if not isinstance(f, dict):
			return None
		if tip == FILME:
			tid = _numar(f.get("stream_id"))
			ext = str(f.get("container_extension") or "mp4").lower()
			if not tid or not _EXT.fullmatch(ext):
				return None
			nume = numeCurat(f.get("name"))
			return {"id": tid, "cheie": "v%s.%s" % (tid, ext), "nume": nume, "poza": _poza(f.get("stream_icon")),
				"nota": _nota(f.get("rating")), "an": _an(f.get("year"), nume), "adaugat": int(_numar(f.get("added")) or 0)} if nume else None
		tid = _numar(f.get("series_id"))
		nume = numeCurat(f.get("name"))
		if not tid or not nume:
			return None
		return {"id": tid, "cheie": "", "nume": nume, "poza": _poza(f.get("cover")), "nota": _nota(f.get("rating")),
			"an": _an(f.get("releaseDate"), f.get("release_date"), nume), "adaugat": int(_numar(f.get("last_modified")) or 0)}

	def rand(self, tip, categorie):
		rez = []
		lista = self._lista(self._ACTIUNI[tip][1], {"category_id": categorie})
		try:
			for f in lista:
				t = self._titlu(tip, f)
				if t:
					rez.append(t)
					if len(rez) >= MAX_RAND:
						break
		finally:
			inchide = getattr(lista, "close", None)
			if inchide:
				inchide()
		return rez

	def toate(self, tip):
		lista = self._lista(self._ACTIUNI[tip][1])
		try:
			for f in lista:
				t = self._titlu(tip, f)
				if t:
					yield t
		finally:
			inchide = getattr(lista, "close", None)
			if inchide:
				inchide()

	def recenteNoi(self, tip, maxim=MAX_RECENTE):
		"""First `maximum` titles by added date, from the full list read as bytes (_fruntea)."""
		with C.fluxXtream(self.s, self._ACTIUNI[tip][1]) as r:
			return _fruntea(_bucati(r), tip, maxim, lambda o: self._titlu(tip, o))

	def detalii(self, tip, titlu_id):
		actiune, cheie = self._ACTIUNI[tip][2], self._ACTIUNI[tip][3]
		d = C.dateXtream(self.s, actiune, {cheie: titlu_id})
		if not isinstance(d, dict):
			raise C.EroareIptv(E_LIPSA)
		info = d.get("info") if isinstance(d.get("info"), dict) else {}
		rez = {"id": titlu_id, "tip": tip,
			"nume": _numeFaraAn(numeCurat(info.get("name") or (d.get("movie_data") or {}).get("name") or "")),
			"descriere": _text(info.get("plot") or info.get("description"), 1500),
			"gen": _text(info.get("genre"), 120), "tara": _text(info.get("country"), 60),
			"regia": _text(info.get("director"), 120), "actori": _text(info.get("cast") or info.get("actors"), 300),
			"nota": _nota(info.get("rating")),
			"an": _an(info.get("releasedate"), info.get("release_date"), info.get("releaseDate"), info.get("name")),
			"poster": _poza(info.get("cover_big") or info.get("movie_image") or info.get("cover")),
			"fundal": _poza(info.get("backdrop_path")),
			"trailer": _text(info.get("youtube_trailer"), 20) if re.fullmatch(r"[A-Za-z0-9_\-]{6,20}", str(info.get("youtube_trailer") or "")) else "",
			"varsta": _text(info.get("age") or info.get("mpaa_rating"), 10)}
		if tip == FILME:
			md = d.get("movie_data") if isinstance(d.get("movie_data"), dict) else {}
			ext = str(md.get("container_extension") or "mp4").lower()
			if not _EXT.fullmatch(ext):
				raise C.EroareIptv(E_LIPSA)
			rez["cheie"] = "v%s.%s" % (titlu_id, ext)
			rez["durata"] = _durata(info.get("duration_secs"), info.get("duration"))
			rez["video"] = _pista(info.get("video"), "video")
			rez["audio"] = _pista(info.get("audio"), "audio")
			return rez
		rez["durata"] = _durata(0, info.get("episode_run_time"))
		episoade = d.get("episodes") if isinstance(d.get("episodes"), dict) else {}
		sezoane, total = [], 0
		for numar in sorted((k for k in episoade if _numar(k)), key=int)[:MAX_SEZOANE]:
			lista = []
			for e in episoade[numar] if isinstance(episoade[numar], list) else ():
				if total >= MAX_EPISOADE or not isinstance(e, dict):
					break
				eid = _numar(e.get("id"))
				ext = str(e.get("container_extension") or "mp4").lower()
				if not eid or not _EXT.fullmatch(ext):
					continue
				ei = e.get("info") if isinstance(e.get("info"), dict) else {}
				lista.append({"id": eid, "cheie": "e%s.%s" % (eid, ext), "numar": _text(e.get("episode_num"), 6),
					"nume": I.numeCurat(e.get("title")) or eid, "descriere": _text(ei.get("plot"), 600),
					"durata": _durata(ei.get("duration_secs"), ei.get("duration")), "poza": _poza(ei.get("movie_image"))})
				total += 1
			if lista:
				sezoane.append({"numar": numar, "episoade": lista})
		rez["sezoane"] = sezoane
		return rez


class SursaM3U(Sursa):
	"""0.7.7 (FLM2, Eduard 16.11 11:01): movies from an M3U playlist, from their file (HdsIptvSurse.filmeSursa, written when reading
	the list; no longer in the channel list). Categories are playlist groups (id = group number), title is the movie key; no
	network, no series (a playlist doesn't distinguish them from movies), no 'Recently added' (list has no dates)."""
	fel = "m3u"
	cu_recente_locale = True
	fara_recente = True

	def _grupe(self):
		return I.grupeFilme(self.id)

	def categorii(self, tip):
		if tip != FILME:
			return []
		return [(str(i), I.numeCurat(g) or self.nume) for i, (g, _n) in enumerate(self._grupe()[:I.MAX_GRUPE])]

	def idBun(self, x):
		return bool(_numar(x)) or I.cheieBuna(x)

	def _titlu(self, r):
		meta = r[4] if len(r) > 4 and isinstance(r[4], dict) else {}
		nume = numeCurat(r[1])
		return {"id": r[0], "cheie": r[0], "nume": nume, "poza": _poza(meta.get("logo")), "nota": "", "an": _an(nume), "adaugat": 0}

	def rand(self, tip, categorie):
		grupe = self._grupe()
		if tip != FILME or not _numar(categorie) or int(categorie) >= len(grupe):
			return []
		return [self._titlu(r) for r in I.filmeSursa(self.id, grupe[int(categorie)][0], MAX_RAND)]

	def toate(self, tip):
		if tip != FILME:
			return
		for r in I.filmeSursa(self.id):
			yield self._titlu(r)

	def detalii(self, tip, titlu_id):
		r = I.filmDupaCheie(self.id, titlu_id) if tip == FILME else None
		if not r:
			raise C.EroareIptv(E_LIPSA)
		t = self._titlu(r)
		return {"id": t["id"], "tip": FILME, "cheie": t["cheie"], "nume": _numeFaraAn(t["nume"]), "descriere": "", "gen": "", "tara": "",
			"regia": "", "actori": "", "nota": "", "an": t["an"], "poster": t["poza"], "fundal": "", "trailer": "", "varsta": "",
			"durata": 0, "video": "", "audio": ""}

	def recente(self, tip):
		return []


# Other sources: movies from disk (Components/HdsVodDisc) and Emby / Jellyfin servers (Components/HdsVodServere) are added
# to sources(). Keys are I.FELURI_CATALOG: types whose movies don't stay in the channel list. Stalker portal (VOD0112A, per
# AS346 support from 01.12.2026) comes from Components/HdsVodStalker, which imports this module: it adds itself to _CLASE when
# loaded (from the end of this file or imported first), and _class requests it when needed if still missing.
_CLASE = {"xtream": SursaXtream, "m3u": SursaM3U}


def _clasa(fel):
	if fel == "stalker" and fel not in _CLASE:
		try:
			from Components import HdsVodStalker
			_CLASE[fel] = HdsVodStalker.SursaStalker
		except Exception as e:
			# a missing or broken module leaves only the portal without movies; Xtream and playlists continue
			print("[HdsVod] Stalker: %s" % type(e).__name__)
			return None
	return _CLASE.get(fel)


def idStalker(portal_id):
	"""ID of a Stalker portal's movies in 'Movies and series': different from the portal's (the relay, HdsIptvAdrese.antete,
	takes ALTE_SURSE before live channels), same on every boot (positions and favorites use it)."""
	return hashlib.sha1(("vod-stalker:" + (portal_id or "")).encode("utf-8")).hexdigest()[:8]


def idSursaVod(p):
	"""ID in 'Movies and series' of an IPTV source (its row from surse.json or the public one): for Stalker portal idStalker, for
	others the same ID. Used by the IPTV application (Screens/IptvSetup.IptvCont) and the /iptv web page."""
	p = p or {}
	return idStalker(p.get("id")) if p.get("fel") == "stalker" and p.get("id") else (p.get("id") or "")


def surse():
	"""Sources that have movies and series, in the order from IPTV (a playlist only when it has movies)."""
	rez = []
	for s in I.citesteSurse():
		cls = _clasa(s.get("fel"))
		if cls is SursaM3U and not I.areFilme(s):
			continue
		if cls is not None:
			rez.append(cls(s))
	try:
		from Components import HdsVodDisc
		rez.append(HdsVodDisc.sursa())
	except ImportError:
		pass
	try:
		from Components import HdsVodServere
		rez.extend(HdsVodServere.surse())
	except ImportError:
		pass
	return rez


def surseGrupa(grupa, toate=None):
	return [x for x in (surse() if toate is None else toate) if x.grupa == grupa]


def sursa(sursa_id):
	for x in surse():
		if x.id == sursa_id:
			return x
	return None


def publicSurse():
	return [dict({"id": x.id, "nume": x.nume, "fel": x.fel, "grupa": x.grupa, "afisat": numeSursa(x)}, **{k: getattr(x, "s", {}).get(k, "") for k in ("adresa", "utilizator", "parola", "jeton")}) for x in surse()]


# ------------------------------------------------------------------ memory (rows, categories, recent)

_lacatDate = threading.Lock()
_randuri = OrderedDict()        # (sid, type, category) -> (time, [titles])
_categorii = {}                 # (sid, type) -> (time, [(id, name)])


def _dinMemorie(depozit, cheie, maxim=None):
	with _lacatDate:
		v = depozit.get(cheie)
		if v and time.monotonic() - v[0] < PASTREAZA_S:
			if isinstance(depozit, OrderedDict):
				depozit.move_to_end(cheie)
			return v[1]
	return None


def _inMemorie(depozit, cheie, valoare, maxim=None):
	with _lacatDate:
		depozit[cheie] = (time.monotonic(), valoare)
		if maxim and isinstance(depozit, OrderedDict):
			while len(depozit) > maxim:
				depozit.popitem(last=False)
	return valoare


def categoriiTinute(src, tip):
	v = _dinMemorie(_categorii, (src.id, tip))
	return v if v is not None else _inMemorie(_categorii, (src.id, tip), ordoneazaCategorii(src.categorii(tip), _limbaReceptor()))


def randTinut(src, tip, categorie):
	v = _dinMemorie(_randuri, (src.id, tip, categorie))
	return v if v is not None else _inMemorie(_randuri, (src.id, tip, categorie), src.rand(tip, categorie), MAX_RANDURI)


def golesteMemoria():
	with _lacatDate:
		_randuri.clear()
		_categorii.clear()


def _caleRecente(sid, tip):
	return os.path.join(I.DOSAR, "vod-recente-%s-%s.json" % (sid, tip))


def recenteDinDisc(sid, tip):
	"""(time, titles) from the last full list read, or (0, [])."""
	try:
		with open(_caleRecente(sid, tip), encoding="utf-8") as f:
			d = json.load(f)
		if isinstance(d, dict) and isinstance(d.get("titluri"), list):
			return float(d.get("ora") or 0), [t for t in d["titluri"] if isinstance(t, dict)][:MAX_RECENTE]
	except (IOError, OSError, ValueError):
		pass
	return 0, []


# Added date field in the full list (get_vod_streams / get_series). In valid JSON, quotes inside a name are written
# \", so the expression cannot catch text inside a name, only the key.
_CAMP_DATA = {FILME: "added", SERIALE: "last_modified"}
_DATA = dict((tip, re.compile(b'"' + camp.encode("ascii") + b'"\\s*:\\s*"?([0-9]{1,12})')) for tip, camp in _CAMP_DATA.items())
_FRUNTE_INAPOI = 16384          # how much is kept from behind: a whole title (~360 bytes for movies, a few KB for series) fits anyway
_FRUNTE_POTRIVIRE = 48          # the longest date field with its value ("last_modified" : "123456789012")


def _bucati(raspuns, maxim=None, termen=None):
	"""Bytes of a response, in 64 KB chunks, with size and time limits (each read also has its own timeout, C.TERMEN_S)."""
	maxim = MAX_LISTA_INTREAGA if maxim is None else maxim
	sfarsit = time.monotonic() + (TERMEN_LISTA_S if termen is None else termen)
	citire = getattr(raspuns, "read1", raspuns.read)
	n = 0
	while True:
		b = citire(65536)
		if not b:
			return
		n += len(b)
		if n > maxim or time.monotonic() > sfarsit:
			raise C.EroareIptv(E_NU_RASPUNDE)
		yield b


def _titluLa(tampon, p, camp, valoare, dec, titlu):
	"""The title (JSON object in the list) that holds the date field found at byte p, via `title` (_titlu), or None. The beginning is
	one of the preceding braces: the first one from which an object is read that passes p, with the same date and a good ID (a
	brace inside a name doesn't yield valid JSON; an inner object has no ID, so it searches further)."""
	capat = p
	jos = max(0, p - _FRUNTE_INAPOI)
	for _incercare in range(16):
		s = tampon.rfind(b"{", jos, capat)
		if s < 0:
			return None
		capat = s
		for lung in (4096, 2 * _FRUNTE_INAPOI):
			text = tampon[s:s + lung].decode("utf-8", "ignore")
			try:
				obj, gata = dec.raw_decode(text)
			except ValueError as e:
				if getattr(e, "pos", 0) >= len(text) - 2 and lung < 2 * _FRUNTE_INAPOI:
					continue            # cut by slice: once more, with the large slice
				break
			if not isinstance(obj, dict) or s + len(text[:gata].encode("utf-8")) <= p:
				break
			if _numar(obj.get(camp)) and int(_numar(obj.get(camp))) == valoare:
				t = titlu(obj)
				if t:
					return t
			break
	return None


def _fruntea(bucati, tip, maxim, titlu):
	"""From the bytes of the full list (chunks: an iterator), titles with the highest added date, newest first; for equal
	dates, list order (like heapq.nlargest). Each title's date is searched with an expression (C), without JSON; a window
	where no date beats the current top is skipped entirely. For those that enter the top, only the location is kept (buffer and
	position, no copy), and JSON is done at the end, only for the remaining `maximum`. Memory: buffer (~100 KB) and at most
	`maximum` old buffers kept by the top."""
	expr, camp = _DATA[tip], _CAMP_DATA[tip]
	cheie = b'"' + camp.encode("ascii") + b'"'
	gramada = []                # (date, which one, buffer, position)
	tampon, baza, de_la, n = b"", 0, 0, 0
	inceput = False
	bucati = iter(bucati)
	while True:
		b = next(bucati, None)
		if b:
			tampon += b
			if not inceput:
				primul = tampon.lstrip(b"\xef\xbb\xbf \t\r\n")[:1]
				if not primul:
					continue
				if primul != b"[":
					raise C.EroareIptv(C.E_NU_E_CONT)
				inceput = True
		limita = len(tampon) if b is None else len(tampon) - _FRUNTE_INAPOI
		poz = max(0, de_la - baza)
		if limita > poz:
			if b is not None:
				# a field cut by the window end (key or just value) remains whole for the next window: the last key that starts
				# before the end, if it doesn't fit entirely until it, moves the end to its beginning
				ultim = tampon.rfind(cheie, poz, limita + len(cheie) - 1)
				if ultim >= 0 and ultim + _FRUNTE_POTRIVIRE > limita:
					limita = ultim
			valori = expr.findall(tampon, poz, limita)
			if valori and (len(gramada) < maxim or max(map(int, valori)) > gramada[0][0]):
				for k, m in enumerate(expr.finditer(tampon, poz, limita)):
					v = int(m.group(1))
					if len(gramada) < maxim:
						heapq.heappush(gramada, (v, -(n + k), tampon, m.start()))
					elif v > gramada[0][0]:
						heapq.heapreplace(gramada, (v, -(n + k), tampon, m.start()))
			n += len(valori)
			de_la = baza + limita
		if b is None:
			break
		taie = max(0, de_la - baza - _FRUNTE_INAPOI)
		if taie:
			tampon, baza = tampon[taie:], baza + taie
	if not inceput:
		raise C.EroareIptv(C.E_NU_E_CONT)
	dec = json.JSONDecoder()
	rez = []
	for v, _n, t, p in sorted(gramada, key=lambda x: (x[0], x[1]), reverse=True):
		x = _titluLa(t, p, camp, v, dec, titlu)
		if x:
			rez.append(x)
	return rez


_esecRecente = {}               # (sid, type) -> time (monotonic) of the last failed read


def _ascii(text):
	"""Text of an error without diacritics, for the interface log."""
	import unicodedata
	return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")


def recenteInPauza(sid, tip):
	return time.monotonic() - _esecRecente.get((sid, tip), -RECENTE_PAUZA_S) < RECENTE_PAUZA_S


def _recenteNoi(src, tip):
	"""Reads the full list and writes the first MAX_RECENTE to disk. -> titles, or None if read failed (retried
	only after RECENTE_PAUZA_S; old list on disk remains)."""
	cheie = (src.id, tip)
	if recenteInPauza(src.id, tip):
		return None
	inceput = time.monotonic()
	try:
		if hasattr(src, "recenteNoi"):
			cele = src.recenteNoi(tip)
		else:
			cele = heapq.nlargest(MAX_RECENTE, src.toate(tip), key=lambda t: t.get("adaugat") or 0)
	except C.EroareIptv as e:
		_esecRecente[cheie] = time.monotonic()
		print("[HdsVod] recente %s: %s (cod %s), dupa %d s" % (tip, _ascii(e.mesaj), e.cod or "-", time.monotonic() - inceput))
		return None
	except Exception as e:
		# HTTP exceptions can have the address with password in them: only their type reaches the log
		_esecRecente[cheie] = time.monotonic()
		print("[HdsVod] recente %s: %s, dupa %d s" % (tip, type(e).__name__, time.monotonic() - inceput))
		return None
	_esecRecente.pop(cheie, None)
	print("[HdsVod] recente %s: %d titluri in %d s" % (tip, len(cele), time.monotonic() - inceput))
	try:
		os.makedirs(I.DOSAR, mode=0o700, exist_ok=True)
		I._scrie(_caleRecente(src.id, tip), json.dumps({"ora": time.time(), "titluri": cele}, ensure_ascii=False).encode("utf-8"), 0o600)
	except (IOError, OSError) as e:
		print("[HdsVod] recente %s: nu pot scrie (%s)" % (tip, type(e).__name__))
	return cele


def recenteDeAdus(sid, tip):
	ora, _t = recenteDinDisc(sid, tip)
	return not (0 <= time.time() - ora < RECENTE_S)


def cauta(src, tip, text, gasite=None):
	"""Titles whose name contains the text (case-insensitive), first MAX_CAUTARE found: list where they are put as
	they are found (screen shows them on the fly)."""
	text = (text or "").casefold().strip()
	rez = gasite if gasite is not None else []
	if not text:
		return rez
	inceput = time.monotonic()
	for t in src.toate(tip):
		if text in t["nume"].casefold():
			t["tip"] = tip
			rez.append(t)
			if len(rez) >= MAX_CAUTARE:
				break
		if time.monotonic() - inceput > TERMEN_CAUTARE_S:
			break
	return rez


# ------------------------------------------------------------------ jobs (on two threads: short and long)

def lucreaza(fel, sid, tip="", arg="", gasite=None):
	"""A public response (no stream addresses or access data). Runs on the worker thread."""
	src = sursa(sid)
	if src is None:
		return {"result": False, "message": E_FARA_SURSA}
	if tip not in (FILME, SERIALE):
		return {"result": False, "message": E_LIPSA}
	try:
		if fel == "categorii":
			return {"result": True, "categorii": [{"id": a, "nume": b} for a, b in categoriiTinute(src, tip)]}
		if fel == "rand":
			if not src.idBun(arg):
				return {"result": False, "message": E_LIPSA}
			return {"result": True, "titluri": randTinut(src, tip, arg)}
		if fel == "randacasa":
			if not src.idBun(arg):
				return {"result": False, "message": E_LIPSA}
			v, total = src.randAcasa(tip, arg)
			return {"result": True, "titluri": v, "total": total}
		if fel == "file":
			return {"result": True, "file": [{"id": a, "cerere": b} for a, b in src.file()]}
		if fel in ("pagina", "litera", "optiuni"):
			de_la, _s, text = arg.partition("|") if fel != "optiuni" else ("", "", arg)
			c = B.citeste(text)
			if not c.get("fel"):
				return {"result": False, "message": E_LIPSA}
			if fel == "pagina":
				total, v = src.pagina(c, max(0, int(de_la or 0)), B.BUCATA)
				return {"result": True, "titluri": v, "total": total}
			if fel == "litera":
				return dict(src.litera(c, de_la[:1] or "#"), result=True)
			return dict(src.optiuni(c), result=True)
		if fel == "recente":
			if not activ("recente") or getattr(src, "fara_recente", False):
				return {"result": True, "titluri": [], "oprit": True}
			if src.cu_recente_locale:
				return {"result": True, "titluri": src.recente(tip), "total": src.cate(tip)}
			if arg == "aduce":
				# its queue ('recent'): full list, then file; a failed read leaves the old list
				nou = _recenteNoi(src, tip)
				return {"result": True, "titluri": nou if nou is not None else recenteDinDisc(sid, tip)[1]}
			# short queue: only the file, instantly; when old or missing, refresh starts on its queue, and whoever
			# wants the new list (screen, when it has none) waits for the 'fetch' job
			ora, v = recenteDinDisc(sid, tip)
			rez = {"result": True, "titluri": v}
			if not (0 <= time.time() - ora < RECENTE_S) and not recenteInPauza(sid, tip):
				rez["aduce"] = cere("recente", sid, tip, "aduce")
			return rez
		if fel == "detalii":
			if not src.idBun(arg):
				return {"result": False, "message": E_LIPSA}
			return {"result": True, "detalii": src.detalii(tip, arg)}
		if fel == "cauta":
			gasit = src.cautaServer(tip, arg)
			if gasit is not None:
				for t in gasit:
					t["tip"] = tip
				return {"result": True, "titluri": gasit}
			return {"result": True, "titluri": cauta(src, tip, arg, gasite)}
	except C.EroareIptv as e:
		return {"result": False, "message": e.mesaj, "trecator": getattr(e, "trecator", e.mesaj in (C.E_NU_RASPUNDE, C.E_NUME_SERVER))}
	except Exception as e:
		# HTTP exceptions can have the address with password in them: they don't exit to the page or the log
		print("[HdsVod] %s: %s" % (fel, type(e).__name__))
		return {"result": False, "message": E_NU_RASPUNDE, "trecator": True}
	return {"result": False, "message": E_LIPSA}


_lacat = threading.Lock()
_lucrari = OrderedDict()
# short: categories, rows, title page and 'Recently added' from file; long: search; recent: full list for
# 'Recently added' (tens of seconds on a weak receiver), on its thread, so it doesn't delay rows or search
_cozi = {"scurt": [], "lung": [], "recente": []}
_fire = {}
LUNGI = ("cauta",)


def _coada(fel, arg):
	if fel == "recente" and arg == "aduce":
		return "recente"
	return "lung" if fel in LUNGI else "scurt"


def _bucla(coada):
	while True:
		with _lacat:
			if not _cozi[coada]:
				_fire.pop(coada, None)
				return
			cheie = _cozi[coada].pop()        # newest first: the user moved on
			lucrare = _lucrari.get(cheie)
		if lucrare is None:
			continue
		rez = lucreaza(*lucrare["argumente"], gasite=lucrare["gasite"])
		with _lacat:
			lucrare["rezultat"] = rez
			lucrare["gata"] = time.monotonic()


def _curata():
	acum = time.monotonic()
	for cheie, l in list(_lucrari.items()):
		if l.get("gata") and acum - l["gata"] > 300:
			del _lucrari[cheie]


def cere(fel, sid, tip="", arg=""):
	"""Job key, immediately (result is read by screen with result(key)); empty = too many jobs."""
	argumente = (fel, sid, tip, _text(arg, 1200 if fel in ("pagina", "litera", "optiuni") else 80))
	coada = _coada(fel, argumente[3])
	with _lacat:
		_curata()
		for cheie, l in _lucrari.items():
			if l["argumente"] == argumente and not (l.get("gata") and (fel == "recente" and arg == "aduce" or
					not l["rezultat"].get("result"))):          # a failed answer is asked again, not given for 5 minutes
				if not l.get("gata") and cheie in _cozi[coada]:
					_cozi[coada].remove(cheie)
					_cozi[coada].append(cheie)
				return cheie
		if len(_lucrari) >= MAX_LUCRARI:
			gata = [k for k, l in _lucrari.items() if l.get("gata")]
			if not gata:
				return ""
			del _lucrari[gata[0]]
		cheie = uuid.uuid4().hex
		_lucrari[cheie] = {"argumente": argumente, "gasite": []}
		_cozi[coada].append(cheie)
		if coada not in _fire:
			fir = threading.Thread(target=_bucla, args=(coada,), name="HdsVod-" + coada)
			fir.daemon = True
			_fire[coada] = fir
			fir.start()
	return cheie


def uitaPagini(sid):
	"""A movie was played or the list changed: the answers kept for a while (what is seen, how many there are) are asked again."""
	src = sursa(sid)
	if src is not None:
		src.uitaGrila()
	with _lacat:
		for cheie, l in list(_lucrari.items()):
			if l.get("gata") and l["argumente"][1] == sid and l["argumente"][0] in ("pagina", "randacasa", "litera"):
				del _lucrari[cheie]


def rezultat(cheie):
	with _lacat:
		l = _lucrari.get(cheie)
		if l is None:
			return {"result": False, "lucreaza": False, "message": E_EXPIRAT}
		if not l.get("gata"):
			return {"result": True, "lucreaza": True, "titluri": list(l["gasite"])}
		return dict(l["rezultat"], lucreaza=False)


def renunta(cheie):
	"""Screen no longer wants the result: a job that hasn't started exits the queue."""
	with _lacat:
		for coada in _cozi.values():
			if cheie in coada:
				coada.remove(cheie)
				_lucrari.pop(cheie, None)

# VOD0112A: Stalker portal class in _CLASE from loading (same keys as I.FELURI_CATALOG); a missing or broken module leaves
# only the portal without movies. When HdsVodStalker is imported first, it puts itself at the end.
try:
	from Components import HdsVodStalker as _HdsVodStalker
	if hasattr(_HdsVodStalker, "SursaStalker"):
		_CLASE["stalker"] = _HdsVodStalker.SursaStalker
except Exception as _e:
	print("[HdsVod] Stalker: %s" % type(_e).__name__)
