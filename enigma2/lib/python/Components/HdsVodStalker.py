# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Filmele si serialele unui portal Stalker (MAC) in 'Filme si seriale' si in aplicatia IPTV (VOD0112A, dupa asistenta AS346 din
01.12.2026: pana atunci un portal dadea numai canalele, iar filmele lui nu se vedeau nicaieri).

Doua forme de portal, recunoscute dupa comanda (cmd) titlurilor, o data pe portal:
- emularea Stalker a panourilor Xtream (forma probata pe receptorul utilizatorului la AS346): filmele in type=vod, serialele in
  type=series; cmd e base64 dintr-un JSON ({"type": "movie", "stream_id", "target_container"} la film, {"type": "series",
  "series_id", "season_num"} la sezon). Un serial are id-ul "N:N"; sezoanele vin din get_ordered_list cu movie_id, fiecare cu
  numerele episoadelor in "series". Redarea: create_link type=vod cu cmd (si series=N la episod).
- portalul clasic (Ministra): totul in type=vod, cmd "/media/<id>.mpg". Un serial e un titlu cu numerele episoadelor in "series"
  (create_link cu acelasi cmd si series=N) sau, la Ministra 5, un titlu cu is_series=1 ale carui sezoane, episoade si fisiere se cer
  cu movie_id, season_id, episode_id (create_link cu cmd "/media/file_<id>.mpg"). create_link poate da si o lista (o reclama
  inaintea filmului): se ia fluxul, nu reclama. Serialele au aceleasi categorii ca filmele.

Sursa din 'Filme si seriale' are alt id decat portalul (idStalker): HdsIptvAdrese.antete ia ALTE_SURSE inaintea canalelor vii, iar
canalele portalului raman neatinse. Vorbeste cu portalul prin aceeasi stare ca ele (jetonul, C._starePortal), deci nu cere alt
jeton. Cheile de redare: v<id>.<ext> film, e<serial>s<sezon>e<n> episod (la Ministra 5: e<titlu>s<id sezon>e<id episod>; la un
serial clasic fara sezoane: s0). Comanda se tine numai in memorie; dupa o repornire (Continua, Favorite) se reface din cheie (AS346:
fara stream_source merge, numai cu id nu). Nicio adresa, niciun MAC nu se scrie pe disc sau in jurnal."""
import base64
import json
import re
import threading
import time
from collections import OrderedDict

try:
	from urllib.parse import urljoin
except ImportError:  # Python 2
	from urlparse import urljoin

from Components import HdsIptvSurse as I
from Components import HdsIptvClient as C
from Components import HdsVod as V

FILME, SERIALE = V.FILME, V.SERIALE
XTREAM, CLASIC = "xtream", "clasic"
PAGINI_RAND = 25          # 14 titluri pe pagina la portalurile probate
PAGINI_RECENTE = 5
PAGINI_CAUTARE = 8
PAGINI_SEZOANE = 10
TERMEN_RAND_S = 40
LINK_S = 30               # acelasi link de la create_link a slujit trei cereri Range (AS346)
MAX_COMENZI = 8000
MAX_INFO = 1500
_ID = re.compile(r"^[0-9]{1,12}(x[0-9]{1,12})?$")
_FILM = re.compile(r"^v([0-9]{1,12})\.([A-Za-z0-9]{1,5})$")
_EPISOD = re.compile(r"^e([0-9]{1,12})s([0-9]{1,12})e([0-9]{1,12})$")
_MEDIA = re.compile(r"/media/([0-9]{1,12})\.mpg")
_RECLAME = ("advert", "vclub_ad")
_CAMPURI = ("name", "description", "genres_str", "director", "actors", "rating_imdb", "rating_kinopoisk", "year", "screenshot_uri",
	"age", "time", "country", "series", "is_series", "has_files")

_lacat = threading.Lock()
_comenzi = OrderedDict()  # cheia de redare -> (cmd, series), numai in memorie
_info = OrderedDict()     # (sid, tip, id) -> campurile titlului din lista
_linkuri = {}             # cheia de redare -> (ora, adresa), numai in memorie
_fel = {}                 # sid -> XTREAM sau CLASIC (forma portalului)
_rezerva = {}             # sid -> ora (monoton) la care forma n-a putut fi aflata: CLASIC pana la REZERVA_S, fara cereri noi
REZERVA_S = 300


def _tine(dep, k, v, maxim):
	with _lacat:
		dep[k] = v
		dep.move_to_end(k)
		while len(dep) > maxim:
			dep.popitem(last=False)


def _json64(cmd):
	try:
		d = json.loads(base64.b64decode(cmd + "=" * (-len(cmd) % 4)).decode("utf-8"))
		return d if isinstance(d, dict) else {}
	except Exception:
		return {}


def felComanda(cmd):
	"""Forma portalului dupa comanda unui titlu: XTREAM (base64 JSON cu type), CLASIC (/media/... sau o adresa), None (nu se stie)."""
	if not isinstance(cmd, str) or not cmd.strip():
		return None
	if "/media/" in cmd or "://" in cmd:
		return CLASIC
	return XTREAM if _json64(cmd.strip()).get("type") else None


def _ext(cmd):
	"""Extensia fisierului din comanda unui film: target_container (emularea Xtream); la portalul clasic mpg."""
	d = _json64(cmd or "")
	if not d:
		return "mpg"
	t = d.get("target_container")
	if isinstance(t, str):
		try:
			t = json.loads(t)
		except ValueError:
			t = [t]
	e = str(t[0] if isinstance(t, list) and t else "mp4").lower()
	return e if V._EXT.match(e) else "mp4"


def _ora(v):
	n = V._numar(v)
	if n:
		return int(n)
	try:
		return int(time.mktime(time.strptime(str(v)[:19], "%Y-%m-%d %H:%M:%S")))
	except (ValueError, OverflowError):
		return 0


def _numere(v):
	"""Numerele episoadelor din campul "series" (lista de numere sau de texte), in ordine, fara dubluri."""
	rez = []
	for n in v if isinstance(v, list) else ():
		n = V._numar(n)
		if n and n not in rez:
			rez.append(n)
	return rez


def _esteSerial(f):
	return str(f.get("is_series") or "0") in ("1", "true", "True") or bool(_numere(f.get("series")))


def _legatura(js):
	"""Adresa fluxului din raspunsul create_link: un dict cu cmd sau o lista in care reclama vine inaintea filmului."""
	if isinstance(js, list):
		js = next((x for x in reversed(js) if isinstance(x, dict) and x.get("cmd") and x.get("media_type") not in _RECLAME), None)
	return C._adresaDinComanda(js.get("cmd") if isinstance(js, dict) else None)


class SursaStalker(V.Sursa):
	fel = "stalker"

	def __init__(self, s):
		V.Sursa.__init__(self, s)
		self.portal = self.id
		self.id = V.idStalker(self.portal)
		try:
			from Components import HdsIptvAdrese as A
			A.ALTE_SURSE[self.id] = self
		except ImportError:
			pass

	def idBun(self, x):
		return bool(_ID.match(str(x or "")))

	# ---------------------------------------------------------------- cererile la portal

	def _api(self, par):
		"""O cerere la portal cu jetonul tinut (al canalelor); un jeton refuzat se cere din nou o singura data."""
		stare = C._starePortal(self.s)
		for incercare in (1, 2):
			with stare["lacat"]:
				if stare["sesiune"] is None:
					stare["sesiune"] = C._conecteazaPortal(self.s, C.TERMEN_S)
				baza, api, jeton = stare["sesiune"]
			try:
				return C._cerePortal(self.s, api, baza, par, jeton)
			except C.EroareIptv as e:
				if e.dupa or incercare == 2 or not (e.cod in (401, 403) or (not e.cod and e.mesaj == C.E_NU_E_PORTAL)):
					raise
				with stare["lacat"]:
					stare["sesiune"] = None

	def _baza(self):
		ses = C._starePortal(self.s).get("sesiune")
		return ses[0] if ses else (self.s.get("baza") or "")

	def felPortal(self):
		"""XTREAM sau CLASIC; o singura cerere (primul film al listei), tinut minte cat ruleaza interfata."""
		with _lacat:
			fel = _fel.get(self.id)
			rezerva = _rezerva.get(self.id)
		if fel:
			return fel
		if rezerva is not None and time.monotonic() - rezerva < REZERVA_S:
			return CLASIC              # aflat de curand ca nu se stie: fara doua cereri la fiecare titlu
		r = self._api({"type": "vod", "action": "get_ordered_list", "category": "*", "genre": "*", "sortby": "added", "p": 1,
			"fav": "0", "hd": "0"})
		data = r.get("data") if isinstance(r, dict) else None
		for f in data if isinstance(data, list) else ():
			fel = felComanda(f.get("cmd") if isinstance(f, dict) else None)
			if fel:
				break
		if not fel:
			# fara filme cu comenzi cunoscute (un portal emulat numai cu seriale): type=series are categorii numai la emulare
			try:
				js = self._api({"type": "series", "action": "get_categories"})
			except C.EroareIptv:
				js = None
			if not any(isinstance(c, dict) and V._numar(c.get("id")) for c in (js if isinstance(js, list) else ())):
				with _lacat:
					_rezerva[self.id] = time.monotonic()
				return CLASIC          # clasic acum, tinut minte numai REZERVA_S: apoi se uita din nou
			fel = XTREAM
		with _lacat:
			_fel[self.id] = fel
		return fel

	def _vazut(self, cmd):
		fel = felComanda(cmd)
		if fel:
			with _lacat:
				_fel.setdefault(self.id, fel)

	def _tip(self, tip):
		"""Felul cererii pentru filme sau seriale: la portalul clasic serialele stau tot in vod."""
		return "series" if tip == SERIALE and self.felPortal() == XTREAM else "vod"

	def _pagini(self, tip, pagini, termen=600, **extra):
		par = {"type": self._tip(tip), "action": "get_ordered_list", "sortby": "added", "fav": "0", "hd": "0", "genre": "*"}
		par.update(extra)
		sfarsit = time.monotonic() + termen
		p = 1
		while p <= pagini:
			r = self._api(dict(par, p=p))
			data = r.get("data") if isinstance(r, dict) else None
			if not isinstance(data, list) or not data:
				return
			for f in data:
				yield f
			try:
				total, pe = int(r.get("total_items") or 0), int(r.get("max_page_items") or len(data))
			except (TypeError, ValueError):
				return
			if p * max(pe, 1) >= total or time.monotonic() > sfarsit:
				return
			p += 1

	def _poza(self, v):
		if isinstance(v, list):
			v = v[0] if v else ""
		v = str(v or "").strip()
		if v.startswith("/") and not v.startswith("//"):
			v = urljoin(self._baza().rstrip("/") + "/", v)     # o cale de la radacina gazdei portalului
		return V._poza(v)

	# ---------------------------------------------------------------- titlurile

	def _titlu(self, tip, f):
		if not isinstance(f, dict):
			return None
		self._vazut(f.get("cmd"))
		serial = _esteSerial(f)
		if self.felPortal() == XTREAM:
			if tip == FILME and serial:
				return None
		elif serial != (tip == SERIALE):
			return None
		nume = V.numeCurat(f.get("name"))
		rid = str(f.get("id") or "").replace(":", "x")
		if not nume or not _ID.match(rid):
			return None
		cheie = ""
		if tip == FILME:
			cmd = f.get("cmd")
			if not V._numar(rid) or not isinstance(cmd, str) or not cmd or len(cmd) > I.MAX_ADRESA:
				return None
			cheie = "v%s.%s" % (rid, _ext(cmd))
			_tine(_comenzi, cheie, (cmd, ""), MAX_COMENZI)
		info = dict((k, f.get(k)) for k in _CAMPURI)
		info["description"] = V._text(info.get("description"), 800)
		info["cmd"] = f.get("cmd") if isinstance(f.get("cmd"), str) and len(f.get("cmd")) <= I.MAX_ADRESA else ""
		_tine(_info, (self.id, tip, rid), info, MAX_INFO)
		return {"id": rid, "cheie": cheie, "nume": nume, "poza": self._poza(f.get("screenshot_uri")),
			"nota": V._nota(f.get("rating_imdb") or f.get("rating_kinopoisk")), "an": V._an(f.get("year"), nume),
			"adaugat": _ora(f.get("added"))}

	def categorii(self, tip):
		js = self._api({"type": self._tip(tip), "action": "get_categories"})
		rez = []
		for c in js if isinstance(js, list) else ():
			if isinstance(c, dict) and V._numar(c.get("id")):
				rez.append((V._numar(c.get("id")), I.numeCurat(c.get("title")) or "?"))
			if len(rez) >= I.MAX_GRUPE:
				break
		return rez

	def _lista(self, tip, pagini, termen, maxim, **extra):
		rez = []
		for f in self._pagini(tip, pagini, termen, **extra):
			t = self._titlu(tip, f)
			if t:
				rez.append(t)
				if len(rez) >= maxim:
					break
		return rez

	def rand(self, tip, categorie):
		return self._lista(tip, PAGINI_RAND, TERMEN_RAND_S, V.MAX_RAND, category=categorie)

	def toate(self, tip):
		for f in self._pagini(tip, PAGINI_RECENTE, category="*"):
			t = self._titlu(tip, f)
			if t:
				yield t

	def recenteNoi(self, tip, maxim=V.MAX_RECENTE):
		return self._lista(tip, PAGINI_RECENTE, 120, maxim, category="*")

	def cautaServer(self, tip, text):
		text = V._text(text, 60)
		return self._lista(tip, PAGINI_CAUTARE, 60, V.MAX_CAUTARE, category="*", search=text) if text else []

	def _forma(self, tip, titlu_id, f):
		nume = V.numeCurat(f.get("name") or "")
		return {"id": titlu_id, "tip": tip, "nume": V._numeFaraAn(nume), "descriere": V._text(f.get("description"), 1500),
			"gen": V._text(f.get("genres_str"), 120), "tara": V._text(f.get("country"), 60), "regia": V._text(f.get("director"), 120),
			"actori": V._text(f.get("actors"), 300), "nota": V._nota(f.get("rating_imdb") or f.get("rating_kinopoisk")),
			"an": V._an(f.get("year"), nume), "poster": self._poza(f.get("screenshot_uri")), "fundal": "", "trailer": "",
			"varsta": V._text(f.get("age"), 10), "durata": V._durata(int(V._numar(f.get("time")) or 0) * 60), "video": "", "audio": ""}

	def _dinDisc(self, tip, titlu_id):
		"""Titlul care nu e in memorie (Adaugate recent din fisier, Continua, Favorite dupa o repornire): numele de pe disc, apoi o
		cautare pe server dupa nume, ca sa vina celelalte campuri. -> (cheia filmului sau "", numele)"""
		cheie, nume = "", ""
		for t in V.recenteDinDisc(self.id, tip)[1]:
			if str(t.get("id")) == titlu_id:
				cheie, nume = t.get("cheie") or "", t.get("nume") or ""
		try:
			from Components import HdsVodPozitii as Z
			d = Z._incarca()
			for camp in ("poz", "fav"):
				for k, x in d.get(camp, {}).items():
					x = x if isinstance(x, dict) else {}
					if tip == FILME and not cheie and k.startswith("%s/v%s." % (self.id, titlu_id)):
						cheie, nume = k.split("/", 1)[1], x.get("nume") or nume
					elif tip == SERIALE and not nume and k == "%s/s%s" % (self.id, titlu_id):
						nume = x.get("nume") or ""                  # serialul din Favorite
					elif tip == SERIALE and not nume and k.startswith(self.id + "/") and str(x.get("serial") or "") == titlu_id:
						nume = x.get("serial_nume") or ""           # un episod din Continua
		except Exception:
			pass
		if nume:
			try:
				for f in self._pagini(tip, 2, 30, category="*", search=V._text(V._numeFaraAn(nume), 60)):
					if str(f.get("id") or "").replace(":", "x") == titlu_id:
						self._titlu(tip, f)
			except C.EroareIptv:
				pass
		if tip == FILME and cheie and (self.id, FILME, titlu_id) not in _info:
			_tine(_info, (self.id, FILME, titlu_id), {"name": nume}, MAX_INFO)
		return (cheie if cheie and _FILM.match(cheie) else ""), nume

	def detalii(self, tip, titlu_id):
		with _lacat:
			f = dict(_info.get((self.id, tip, titlu_id)) or {})
		if tip == FILME:
			with _lacat:
				cheie = next((k for k in reversed(_comenzi) if k.startswith("v%s." % titlu_id)), None)
			if not cheie or not f:
				cheie = cheie or self._dinDisc(tip, titlu_id)[0]
				with _lacat:
					f = dict(_info.get((self.id, tip, titlu_id)) or {})
			if not cheie or not f:
				raise C.EroareIptv(V.E_LIPSA)
			rez = self._forma(tip, titlu_id, f)
			rez["cheie"] = cheie
			return rez
		if self.felPortal() == XTREAM:
			sezoane, prima = self._sezoaneXtream(titlu_id)
		else:
			if not f:
				self._dinDisc(tip, titlu_id)
				with _lacat:
					f = dict(_info.get((self.id, tip, titlu_id)) or {})
			sezoane, prima = self._sezoaneClasic(titlu_id, f)
		if not sezoane:
			raise C.EroareIptv(V.E_LIPSA)
		rez = self._forma(tip, titlu_id, f or prima or {})
		rez["sezoane"] = sorted(sezoane, key=lambda x: int(x["numar"]))[:V.MAX_SEZOANE]
		return rez

	def _episod(self, cheie, cmd, serie, n, poza, nume=None):
		_tine(_comenzi, cheie, (cmd, serie), MAX_COMENZI)
		return {"id": cheie[1:], "cheie": cheie, "numar": n, "nume": nume or (V._tradus(V.N_("Episodul %s")) % n), "descriere": "",
			"durata": 0, "poza": poza}

	def _sezoaneXtream(self, titlu_id):
		sezoane, total, prima = [], 0, None
		for z in self._pagini(SERIALE, PAGINI_SEZOANE, 60, movie_id=titlu_id.replace("x", ":"), season_id="0", episode_id="0"):
			if not isinstance(z, dict) or not isinstance(z.get("cmd"), str) or not z.get("cmd"):
				continue
			prima = prima or z
			d = _json64(z["cmd"])
			nr = V._numar(d.get("season_num")) or V._numar(str(z.get("id") or "").split(":")[-1])
			ser = V._numar(d.get("series_id")) or titlu_id.split("x")[0]
			lista = []
			for n in _numere(z.get("series")):
				if not nr or total >= V.MAX_EPISOADE:
					break
				lista.append(self._episod("e%ss%se%s" % (ser, nr, n), z["cmd"], n, n, self._poza(z.get("screenshot_uri"))))
				total += 1
			if lista:
				sezoane.append({"numar": nr, "episoade": lista})
		return sezoane, prima

	def _sezoaneClasic(self, titlu_id, f):
		"""Serialul unui portal clasic: numerele episoadelor din titlu (un singur sezon, cheia cu s0) sau, la Ministra 5, sezoanele si
		episoadele cerute cu movie_id si season_id (redarea cere fisierul episodului abia la pornire)."""
		poza = self._poza(f.get("screenshot_uri"))
		numere = _numere(f.get("series"))
		if numere and V._numar(titlu_id):
			cmd = f.get("cmd") or "/media/%s.mpg" % titlu_id
			lista = [self._episod("e%ss0e%s" % (titlu_id, n), cmd, n, n, poza) for n in numere[:V.MAX_EPISOADE]]
			return [{"numar": "1", "episoade": lista}], None
		if not V._numar(titlu_id):
			return [], None
		sezoane, total = [], 0
		for z in self._pagini(SERIALE, PAGINI_SEZOANE, 60, movie_id=titlu_id, season_id="0", episode_id="0"):
			if not isinstance(z, dict) or not z.get("is_season") or not V._numar(z.get("id")):
				continue
			sez = V._numar(z.get("id"))
			nr = V._numar(z.get("season_number")) or V._numar(V._text(z.get("name"), 40).split(" ")[-1].split(".")[0]) or sez
			lista = []
			for e in self._pagini(SERIALE, PAGINI_SEZOANE, 60, movie_id=titlu_id, season_id=sez, episode_id="0"):
				if not isinstance(e, dict) or not V._numar(e.get("id")) or total >= V.MAX_EPISOADE:
					continue
				n = V._numar(e.get("series_number")) or str(len(lista) + 1)
				nume = V.numeCurat(e.get("name")) or None
				lista.append(self._episod("e%ss%se%s" % (titlu_id, sez, e["id"]), "", "", n, poza, nume))
				total += 1
			if lista:
				sezoane.append({"numar": nr, "episoade": lista})
		return sezoane, None

	# ---------------------------------------------------------------- redarea

	def _comanda(self, cheie):
		"""(cmd, series) pentru create_link: din memorie sau refacute din cheie (dupa o repornire)."""
		with _lacat:
			v = _comenzi.get(cheie)
		if v and v[0]:
			return v
		m = _FILM.match(cheie)
		if m:
			if self.felPortal() == CLASIC:
				return "/media/%s.mpg" % m.group(1), ""
			return base64.b64encode(json.dumps({"type": "movie", "stream_id": m.group(1),
				"target_container": json.dumps([m.group(2)])}).encode()).decode(), ""
		m = _EPISOD.match(cheie)
		if not m:
			return None
		if self.felPortal() == XTREAM:
			return base64.b64encode(json.dumps({"type": "series", "series_id": int(m.group(1)),
				"season_num": int(m.group(2))}).encode()).decode(), m.group(3)
		if m.group(2) == "0":
			return "/media/%s.mpg" % m.group(1), m.group(3)
		# Ministra 5: fisierul episodului (movie_id, season_id, episode_id)
		for x in self._pagini(SERIALE, 1, 30, movie_id=m.group(1), season_id=m.group(2), episode_id=m.group(3)):
			cmd = x.get("cmd") if isinstance(x, dict) else None
			if isinstance(cmd, str) and cmd and len(cmd) <= I.MAX_ADRESA:
				_tine(_comenzi, cheie, (cmd, ""), MAX_COMENZI)
				return cmd, ""
		return None

	def referinta(self, cheie):
		if not (_FILM.match(cheie or "") or _EPISOD.match(cheie or "")):
			return None
		from Components import HdsIptvAdrese as A
		A.ALTE_SURSE[self.id] = self
		A.porneste()
		cale = "http://127.0.0.1:%d/media/%s/%s" % (I.PORT, self.id, cheie)
		sid, tsid, onid, ns = I.numereCanal(self.id, cheie)
		# acelasi player ca filmele contului Xtream si ale serverelor de acasa (servicemp3, cu salturi si Range): probat la AS346
		return "4097:0:1:%X:%X:%X:%X:0:0:0:%s:" % (sid, tsid, onid, ns, cale.replace(":", "%3a"))

	def adresaFlux(self, cheie):
		"""Releul (HdsIptvAdrese /media/), pe firul lui: adresa de la create_link; nu se scrie nicaieri."""
		acum = time.monotonic()
		with _lacat:
			v = _linkuri.get(cheie)
		if v and acum - v[0] < LINK_S:
			return v[1]
		c = self._comanda(cheie)
		if not c:
			return None
		if felComanda(c[0]) == CLASIC and "/media/" not in c[0]:
			adr = C._adresaDinComanda(c[0])           # o adresa a furnizorului data direct in lista (rtsp_url)
		else:
			adr = _legatura(self._api({"type": "vod", "action": "create_link", "cmd": c[0], "series": c[1], "forced_storage": "0",
				"disable_ad": "0", "download": "0"}))
		with _lacat:
			for k in [k for k, x in _linkuri.items() if acum - x[0] > LINK_S]:
				del _linkuri[k]
			if adr:
				_linkuri[cheie] = (acum, adr)
		return adr

	def anteteFlux(self, cheie):
		return C._antetePortal(self.s, self._baza())


# in "Filme si seriale" de la incarcare, si cand modulul acesta e importat inaintea lui HdsVod
V._CLASE["stalker"] = SursaStalker
