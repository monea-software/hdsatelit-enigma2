# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Filme si seriale (VOD) din televiziunea prin internet: stratul de sursa.

Ecranele (Screens/HdsFilmeSeriale.py) si pagina web (HdsWebControl/filme_seriale_web.py) vorbesc NUMAI cu functiile de aici,
asa ca o alta sursa (portal Stalker, o biblioteca media de acasa cu API asemanator) intra cu o clasa noua, fara ecrane noi.
Nicio adresa de flux, niciun utilizator si nicio parola nu ies din strat: titlurile poarta numai id-ul, numele, nota, anul si
adresa posterului (care merge la HdsVodPoze, nu la pagina web).

Masurat pe 13.11.2026 cu un cont Xtream real (145.656 de filme, 44.127 de seriale): lista intreaga a filmelor cere 44 s, o
categorie 0,5 s, pagina unui film 0,3 s. Deci randurile se cer pe categorie, la nevoie; lista intreaga se citeste numai pentru
„Adăugate recent” (o data pe zi, in fundal, se tin minte primele 60) si pentru cautare (din mers, primele 100 gasite).

„Adăugate recent” nu mai trece fiecare titlu prin json: pe un receptor ARMv7 cu 2 nuclee lista de 146.075 de filme (49,8 MB) cerea
~207 s de procesor (0,34 ms json + 1,08 ms _titlu pe titlu), trecea de termenul citirii si nu se scria niciodata, iar fiecare
deschidere a ecranului o lua de la capat cu un nucleu plin. Acum data adaugarii se cauta cu o expresie pe octeti (C) si numai
cele cateva zeci de titluri din frunte se citesc cu json, la sfarsit (_fruntea): pe acelasi receptor lista intreaga vine in 32-43 s
(reteaua) cu ~13 s de procesor pe firul ei, iar o tasta apasata intre timp raspunde in 0,1-1,4 s. Lista din disc se arata pe loc
(0,7 s), iar improspatarea merge pe coada ei, fara sa intarzie cautarea sau randurile categoriilor.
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


def N_(text):
	return text


def _tradus(text):
	try:
		return _(text)
	except NameError:  # probele de pe PC
		return text


def descriereTradusa(text, cine=None):
	"""Aceeasi optiune Tradu EPG si aceeasi limba tinta pentru detaliile VOD.
	Originalul ramane in model; rezultatul intarziat redeseneaza numai pagina vie.
	"""
	from Components import HdsTraducereEpg as E
	return E.traducere("lunga", text, cine=cine)


FILME, SERIALE = "filme", "seriale"


def _memorieMica():
	"""Receptoarele cu mai putin de 600 MB (ZGEMMA H8.2H: 334 MB vazuti de sistem) tin mai putine randuri in memorie."""
	try:
		with open("/proc/meminfo") as f:
			for rand in f:
				if rand.startswith("MemTotal:"):
					return int(rand.split()[1]) < 600 * 1024
	except (IOError, OSError, ValueError, IndexError):
		pass
	return False


MAX_RAND = 3000                 # titluri tinute dintr-o categorie (cea mai mare la furnizorul probat: 2.408)
MAX_RANDURI = 6 if _memorieMica() else 16   # categorii tinute in memorie (o categorie de 3.000 de titluri: ~1,6 MB pe PC)
PASTREAZA_S = 3600
MAX_RECENTE = 60
RECENTE_S = 24 * 3600
RECENTE_PAUZA_S = 3600          # dupa o citire cazuta, urmatoarea incercare peste o ora, nu la fiecare deschidere a ecranului
MAX_LISTA_INTREAGA = 512 * 1024 * 1024   # lista intreaga trece prin memorie numai pe bucati: plafonul e numai pentru un server stricat
TERMEN_LISTA_S = 20 * 60        # lista intreaga pe o legatura lenta (50 MB la 1 Mbit/s = ~7 min); o cerere care tace cade dupa C.TERMEN_S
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
	"""Numele de afisat al unui titlu, fara prefixul de tara al furnizorului („|DE| Der Pate (1972)” -> „Der Pate (1972)”)."""
	n = I.numeCurat(nume)
	return _PREFIX_TITLU.sub("", n).strip() or n


def _numeFaraAn(nume):
	return _AN.sub("", nume).strip() or nume


def textDurata(secunde):
	"""1 h 52 min / 48 min; gol la 0."""
	if not secunde:
		return ""
	m = (int(secunde) + 30) // 60
	return (_tradus(N_("%d h %02d min")) % (m // 60, m % 60)) if m >= 60 else (_tradus(N_("%d min")) % m)


def prefixLimba(nume):
	m = _PREFIX.match(nume or "")
	return m.group(1).upper() if m else ""


# Prefixele de tara/limba pe care furnizorii le pun in numele categoriilor („|DE| KINO”, „AT | SPORT”), dupa limba interfetei:
# o limba vorbita in mai multe tari aduce toate tarile ei (germana: DE, AT, CH). Tara din limba aleasa (de_AT) vine prima.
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
	"""„de_AT” -> ("AT", "DE", "GER", "CH"); „ro_RO” -> ("RO", "MD"); o limba necunoscuta -> codul ei."""
	limba = (limba or "").replace("-", "_")
	cod, _s, tara = limba.partition("_")
	cod, tara = cod.lower()[:3], tara.upper()[:3]
	rez = list(PREFIXE_LIMBA.get(cod, (cod.upper(),) if cod else ()))
	if tara and tara in rez:
		rez.remove(tara)
	return tuple(([tara] if tara else []) + rez)


def ordoneazaCategorii(categorii, limba):
	"""Categoriile tarii (dupa limba interfetei) intai, apoi cele pentru toate limbile, apoi engleza, apoi restul, in ordinea
	furnizorului. Cu „Categoriile țării mele primele” = Nu, ordinea furnizorului neatinsa."""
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
	"""Setarile Da/Nu din „Funcțiile televiziunii prin internet”: poze, continua, recente, tara (Da cand nu exista config, pe PC)."""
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
	"""Pista audio sau video din raspunsul furnizorului (un dict ffprobe) -> text scurt."""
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


# Randul de sus al ecranului: felurile de surse, in ordine (Components/HdsVodDisc, Components/HdsVodServere).
GRUPE = (("iptv", N_("Furnizor IPTV")), ("disc", N_("Pe disc")), ("emby", N_("Emby")), ("jellyfin", N_("Jellyfin")))


class Sursa(object):
	"""Forma comuna a unei surse de filme si seriale. Toate functiile ruleaza pe firul de lucru (au retea)."""
	fel = ""
	grupa = "iptv"
	continuaPeServer = False     # randul 'Continuă' vine de la server (pozitia tinuta acolo), nu din fisierul local
	cu_recente_locale = False    # recente(tip) da singura 'Adăugate recent' (fara lista intreaga scrisa pe flash)

	def __init__(self, s):
		self.s = s
		self.id = s.get("id") or ""
		self.nume = _text(s.get("nume") or s.get("name"), 80) or self.id

	def categorii(self, tip):
		raise NotImplementedError

	def rand(self, tip, categorie):
		raise NotImplementedError

	def toate(self, tip):
		"""Toate titlurile, din mers (generator); numai pentru recente si cautare."""
		raise NotImplementedError

	def detalii(self, tip, titlu_id):
		raise NotImplementedError

	def referinta(self, cheie):
		"""Referinta de redare (prin releul local, fara date de acces in ea)."""
		return I.refCanal(self.id, cheie) if I.cheieBuna(cheie) else None

	def idBun(self, x):
		"""Un id de categorie sau de titlu al acestei surse (Xtream: numere)."""
		return bool(_numar(x))

	def recente(self, tip):
		return []

	def cautaServer(self, tip, text):
		"""Cautarea facuta de server (None = cautarea noastra prin toate titlurile)."""
		return None

	def pozitieServer(self, cheie):
		"""Pozitia tinuta pe server (secunde) sau None."""
		return None

	def inRedare(self, cheie, pozitie, durata):
		"""Playerul, la 30 s (pe firul principal: fara retea aici)."""

	def progres(self, cheie, pozitie, durata, fel):
		"""Playerul: fel = "start" | "progres" | "oprit" (serverele media tin pozitia; trimis pe un fir)."""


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
		"""Primele `maxim` titluri dupa data adaugarii, din lista intreaga citita ca octeti (_fruntea)."""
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
	"""0.7.7 (FLM2, Eduard 16.11 11:01): filmele unui playlist M3U, din fisierul lor (HdsIptvSurse.filmeSursa, scris la citirea
	listei; nu mai sunt in lista de canale). Categoriile sunt grupele listei (id = numarul grupei), titlul e cheia filmului;
	fara retea, fara seriale (un playlist nu le deosebeste de filme), fara 'Adăugate recent' (lista nu are date)."""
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


# Alte surse: filmele de pe disc (Components/HdsVodDisc) si serverele Emby / Jellyfin (Components/HdsVodServere) se adauga in
# surse(). Cheile sunt I.FELURI_CATALOG: felurile ale caror filme nu stau in lista de canale. Portalul Stalker (VOD0112A, dupa
# asistenta AS346 din 01.12.2026) vine din Components/HdsVodStalker, care importa modulul acesta: se pune singur in _CLASE cand se
# incarca (de la coada acestui fisier sau importat primul), iar _clasa il cere la nevoie daca inca lipseste.
_CLASE = {"xtream": SursaXtream, "m3u": SursaM3U}


def _clasa(fel):
	if fel == "stalker" and fel not in _CLASE:
		try:
			from Components import HdsVodStalker
			_CLASE[fel] = HdsVodStalker.SursaStalker
		except Exception as e:
			# un modul lipsa sau stricat lasa numai portalul fara filme; Xtream si playlisturile merg mai departe
			print("[HdsVod] Stalker: %s" % type(e).__name__)
			return None
	return _CLASE.get(fel)


def idStalker(portal_id):
	"""Id-ul filmelor unui portal Stalker in 'Filme si seriale': altul decat al portalului (releul, HdsIptvAdrese.antete, ia
	ALTE_SURSE inaintea canalelor vii), acelasi la orice pornire (pozitiile si favoritele il folosesc)."""
	return hashlib.sha1(("vod-stalker:" + (portal_id or "")).encode("utf-8")).hexdigest()[:8]


def idSursaVod(p):
	"""Id-ul din 'Filme si seriale' al unei surse IPTV (randul ei din surse.json sau cel public): la portalul Stalker idStalker, la
	celelalte acelasi id. Il folosesc aplicatia IPTV (Screens/IptvSetup.IptvCont) si pagina web /iptv."""
	p = p or {}
	return idStalker(p.get("id")) if p.get("fel") == "stalker" and p.get("id") else (p.get("id") or "")


def surse():
	"""Sursele care au filme si seriale, in ordinea din IPTV (un playlist numai cand are filme)."""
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
	return [dict({"id": x.id, "nume": x.nume, "fel": x.fel, "grupa": x.grupa}, **{k: getattr(x, "s", {}).get(k, "") for k in ("adresa", "utilizator", "parola", "jeton")}) for x in surse()]


# ------------------------------------------------------------------ memoria (randuri, categorii, recente)

_lacatDate = threading.Lock()
_randuri = OrderedDict()        # (sid, tip, categorie) -> (ora, [titluri])
_categorii = {}                 # (sid, tip) -> (ora, [(id, nume)])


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


def golesteMemoria():
	with _lacatDate:
		_randuri.clear()
		_categorii.clear()


def _caleRecente(sid, tip):
	return os.path.join(I.DOSAR, "vod-recente-%s-%s.json" % (sid, tip))


def recenteDinDisc(sid, tip):
	"""(ora, titluri) din ultima citire a listei intregi, sau (0, [])."""
	try:
		with open(_caleRecente(sid, tip), encoding="utf-8") as f:
			d = json.load(f)
		if isinstance(d, dict) and isinstance(d.get("titluri"), list):
			return float(d.get("ora") or 0), [t for t in d["titluri"] if isinstance(t, dict)][:MAX_RECENTE]
	except (IOError, OSError, ValueError):
		pass
	return 0, []


# Campul cu data adaugarii in lista intreaga (get_vod_streams / get_series). In JSON valid ghilimelele dintr-un nume sunt scrise
# \", deci expresia nu poate prinde un text din interiorul unui nume, numai cheia.
_CAMP_DATA = {FILME: "added", SERIALE: "last_modified"}
_DATA = dict((tip, re.compile(b'"' + camp.encode("ascii") + b'"\\s*:\\s*"?([0-9]{1,12})')) for tip, camp in _CAMP_DATA.items())
_FRUNTE_INAPOI = 16384          # cat se tine din urma: un titlu intreg (~360 de octeti la filme, cativa KB la seriale) incape oricum
_FRUNTE_POTRIVIRE = 48          # cel mai lung camp de data cu valoarea lui ("last_modified" : "123456789012")


def _bucati(raspuns, maxim=None, termen=None):
	"""Octetii unui raspuns, pe bucati de 64 KB, cu plafon de marime si de timp (fiecare citire are si termenul ei, C.TERMEN_S)."""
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
	"""Titlul (obiectul JSON din lista) care tine campul de data gasit la octetul p, prin `titlu` (_titlu), sau None. Inceputul e
	una din acoladele de dinainte: prima de la care se citeste un obiect care trece de p, cu aceeasi data si cu un id bun (o
	acolada dintr-un nume nu da JSON valid; un obiect dinauntru n-are id, deci se cauta mai departe)."""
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
					continue            # taiat de felie: inca o data, cu felia mare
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
	"""Din octetii listei intregi (bucati: un iterator), titlurile cu cea mai mare data de adaugare, cele mai noi intai; la date
	egale, ordinea din lista (ca heapq.nlargest). Data fiecarui titlu se cauta cu o expresie (C), fara json; o fereastra in care
	nicio data nu bate fruntea de acum se sare cu totul. Pentru cele care intra in frunte se tine numai locul (tamponul de atunci si
	pozitia, fara copie), iar json se face la sfarsit, numai pentru cele `maxim` ramase. Memoria: tamponul (~100 KB) si cel mult
	`maxim` tampoane vechi tinute de frunte."""
	expr, camp = _DATA[tip], _CAMP_DATA[tip]
	cheie = b'"' + camp.encode("ascii") + b'"'
	gramada = []                # (data, -al catelea, tamponul, pozitia)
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
				# un camp taiat de capatul ferestrei (cheia sau numai valoarea) ramane intreg pentru fereastra urmatoare: ultima cheie
				# care incepe inainte de capat, daca n-are loc toata pana la el, muta capatul la inceputul ei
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


_esecRecente = {}               # (sid, tip) -> ora (monoton) ultimei citiri cazute


def _ascii(text):
	"""Textul unei erori fara diacritice, pentru jurnalul interfetei."""
	import unicodedata
	return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")


def recenteInPauza(sid, tip):
	return time.monotonic() - _esecRecente.get((sid, tip), -RECENTE_PAUZA_S) < RECENTE_PAUZA_S


def _recenteNoi(src, tip):
	"""Citeste lista intreaga si scrie primele MAX_RECENTE pe disc. -> titlurile, sau None daca citirea a cazut (se incearca din
	nou abia dupa RECENTE_PAUZA_S; lista veche de pe disc ramane)."""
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
		# exceptiile HTTP pot avea adresa cu parola in ele: numai felul lor ajunge in jurnal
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
	"""Titlurile al caror nume contine textul (fara diferenta de litere mari), primele MAX_CAUTARE. gasite: lista in care se pun
	pe masura ce se gasesc (ecranul le arata din mers)."""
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


# ------------------------------------------------------------------ lucrarile (pe doua fire: scurte si lungi)

def lucreaza(fel, sid, tip="", arg="", gasite=None):
	"""Un raspuns public (fara adrese de flux sau date de acces). Ruleaza pe firul de lucru."""
	src = sursa(sid)
	if src is None:
		return {"result": False, "message": E_FARA_SURSA}
	if tip not in (FILME, SERIALE):
		return {"result": False, "message": E_LIPSA}
	try:
		if fel == "categorii":
			v = _dinMemorie(_categorii, (sid, tip))
			if v is None:
				v = _inMemorie(_categorii, (sid, tip), ordoneazaCategorii(src.categorii(tip), _limbaReceptor()))
			return {"result": True, "categorii": [{"id": a, "nume": b} for a, b in v]}
		if fel == "rand":
			if not src.idBun(arg):
				return {"result": False, "message": E_LIPSA}
			v = _dinMemorie(_randuri, (sid, tip, arg))
			if v is None:
				v = _inMemorie(_randuri, (sid, tip, arg), src.rand(tip, arg), MAX_RANDURI)
			return {"result": True, "titluri": v}
		if fel == "recente":
			if not activ("recente") or getattr(src, "fara_recente", False):
				return {"result": True, "titluri": [], "oprit": True}
			if src.cu_recente_locale:
				return {"result": True, "titluri": src.recente(tip)}
			if arg == "aduce":
				# coada ei („recente”): lista intreaga, apoi fisierul; o citire cazuta lasa lista veche
				nou = _recenteNoi(src, tip)
				return {"result": True, "titluri": nou if nou is not None else recenteDinDisc(sid, tip)[1]}
			# coada scurta: numai fisierul, pe loc; cand e vechi sau lipseste, improspatarea porneste pe coada ei, iar cine
			# vrea lista noua (ecranul, cand n-are niciuna) asteapta lucrarea din „aduce”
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
		return {"result": False, "message": e.mesaj}
	except Exception as e:
		# exceptiile HTTP pot avea adresa cu parola in ele: nu ies nici in pagina, nici in jurnal
		print("[HdsVod] %s: %s" % (fel, type(e).__name__))
		return {"result": False, "message": E_NU_RASPUNDE}
	return {"result": False, "message": E_LIPSA}


_lacat = threading.Lock()
_lucrari = OrderedDict()
# scurt: categoriile, randurile, pagina titlului si „Adăugate recent” din fisier; lung: cautarea; recente: lista intreaga pentru
# „Adăugate recent” (zeci de secunde pe un receptor slab), pe firul ei, ca sa nu intarzie nici randurile, nici cautarea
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
			cheie = _cozi[coada].pop()        # cea mai noua intai: omul a mers mai departe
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
	"""Cheia lucrarii, imediat (rezultatul il citeste ecranul cu rezultat(cheie)); gol = prea multe lucrari."""
	argumente = (fel, sid, tip, _text(arg, 80))
	coada = _coada(fel, argumente[3])
	with _lacat:
		_curata()
		for cheie, l in _lucrari.items():
			if l["argumente"] == argumente and not (l.get("gata") and fel == "recente" and arg == "aduce"):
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


def rezultat(cheie):
	with _lacat:
		l = _lucrari.get(cheie)
		if l is None:
			return {"result": False, "lucreaza": False, "message": E_EXPIRAT}
		if not l.get("gata"):
			return {"result": True, "lucreaza": True, "titluri": list(l["gasite"])}
		return dict(l["rezultat"], lucreaza=False)


def renunta(cheie):
	"""Ecranul nu mai vrea rezultatul: o lucrare care n-a inceput iese din coada."""
	with _lacat:
		for coada in _cozi.values():
			if cheie in coada:
				coada.remove(cheie)
				_lucrari.pop(cheie, None)

# VOD0112A: clasa portalului Stalker in _CLASE de la incarcare (aceleasi chei ca I.FELURI_CATALOG); un modul lipsa sau stricat lasa
# numai portalul fara filme. Cand HdsVodStalker e importat primul, el se pune singur la sfarsitul lui.
try:
	from Components import HdsVodStalker as _HdsVodStalker
	if hasattr(_HdsVodStalker, "SursaStalker"):
		_CLASE["stalker"] = _HdsVodStalker.SursaStalker
except Exception as _e:
	print("[HdsVod] Stalker: %s" % type(_e).__name__)
