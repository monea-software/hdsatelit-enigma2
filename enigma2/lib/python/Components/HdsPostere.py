# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Small, bounded programme-poster cache shared by the TV interface and web guide."""
import re
import threading
import os
import time
import unicodedata
from collections import OrderedDict


def _importaJpeg(D, cale):
	"""Convert a local JPEG to the same bounded thumbnail served by the web guide."""
	import os
	from Components.HdsPostereCompat import _imagine
	if not os.path.isfile(cale) or not _imagine(cale):
		return ""
	stat = os.stat(cale)

	def citeste(_):
		with open(cale, "rb") as fd:
			return 200, {}, fd.read(D.MAX_AFIS_OCTETI)

	return D.aduAfis("poster:%s:%d:%d" % (cale, stat.st_mtime_ns, stat.st_size), cerere=citeste)


def _numeTema(titlu):
	try:
		from Components.Renderer.Luka_lib import build_search_title, clean_search_title, smart_capitalize_title
		try:
			nume = build_search_title(titlu, "", "")
		except Exception:
			nume = clean_search_title(titlu)
		return smart_capitalize_title(nume)
	except Exception:
		return titlu


_ratariTema = OrderedDict()


def _afisTema(D, titluri, an):
	"""Optional installed renderer API. Read its cache but never download into it."""
	import os
	from Components.Renderer.Luka_Utils import POSTER_FOLDER
	import tempfile
	nume = []
	for titlu in titluri:
		t = _numeTema(titlu)
		if not isinstance(t, str) or not t or t in nume or any(c in t for c in "/\\:\0") or t in (".", ".."):
			continue
		nume.append(t)
		try:
			local = _importaJpeg(D, os.path.join(POSTER_FOLDER, t + ".jpg"))
		except OSError:
			continue
		if local:
			return local
	if not nume:
		return ""
	k = (nume[0], an)
	if time.monotonic() - _ratariTema.get(k, -3601) < 3600:
		return ""
	from Components.Renderer.LukapDownloadThread import LukapDownloadThread
	from Plugins.Extensions.Luka.api_config import ApiKeyManager
	config = ApiKeyManager()
	active = config.get_active_providers()
	client = LukapDownloadThread()
	# Provider calls are synchronous. Stop starting new ones after the budget expires.
	termen = time.monotonic() + 40
	metode = {"thetvdb": "tvdb", "programmetv": "programmetv_google", "molotov": "molotov_google"}
	with tempfile.TemporaryDirectory(prefix="hds-poster-") as dosar:
		for sursa in ("tmdb", "fanart", "thetvdb", "elcinema", "google", "omdb", "imdb", "programmetv", "molotov"):
			if time.monotonic() >= termen:
				break
			if not active.get(sursa):
				continue
			try:
				cheie = config.get_api_key(sursa)
				if not cheie and sursa in config.API_CONFIG:
					continue
				metoda = metode.get(sursa, sursa)
				tinta = os.path.join(dosar, sursa + ".jpg")
				getattr(client, "search_" + metoda)(title=nume[0], dwn_poster=tinta,
					shortdesc="", fulldesc="", channel=None, api_key=cheie)
				afis = _importaJpeg(D, tinta)
				if afis:
					return afis
			except Exception:
				continue
	_ratariTema[k] = time.monotonic()
	_ratariTema.move_to_end(k)
	if len(_ratariTema) > MAX_INTRARI:
		_ratariTema.popitem(last=False)
	return ""


def _elCinema(date):
	"""Pair each thumbnail with the title link for the same work, ignoring people and ads."""
	import re
	from html import unescape
	poze = {}
	for cod, continut in re.findall(r'href="/(?:en/)?work/(\d+)/">([^<]+|<img [^>]+>)</a>', date.decode("utf-8", "replace")):
		if continut.startswith("<img "):
			poza = re.search(r'data-src="(https://media\d+\.elcinema\.com/uploads/[^"]+)"', continut)
			if poza:
				poze[cod] = unescape(poza.group(1))
		else:
			yield unescape(continut), "", poze.get(cod, "")


def _rezultate(sursa, date):
	import json
	if sursa == "elCinema":
		yield from _elCinema(date)
	elif sursa == "TVmaze":
		for item in json.loads(date):
			serial = item["show"]
			imagine = serial.get("image") or {}
			url = imagine.get("medium") or imagine.get("original") or ""
			yield serial["name"], (serial.get("premiered") or "")[:4], url if url.startswith("https://static.tvmaze.com/uploads/") else ""
	else:
		for item in json.loads(date)["d"]:
			url = (item.get("i") or {}).get("imageUrl") or ""
			if item.get("id", "").startswith("tt"):
				yield item["l"], item.get("y"), url if url.startswith("https://m.media-amazon.com/images/") else ""


def _tmdbActiv():
	try:
		from Components.config import config
		return bool(config.usage.hds_postere_tmdb.value)
	except (ImportError, AttributeError):
		return False


def _afisTmdb(D, titluri, an, cheie, cere):
	"""Search both series and films. An equally plausible match without art counts too."""
	def cerere(metoda, url, antete, parametri):
		return cere(url, 512 * 1024, antete, parametri)

	for titlu in titluri:
		nume = D.I.normalizeaza(titlu)
		if not nume:
			continue
		parametri = {"query": titlu, "language": D.limbaMeniului(), "include_adult": "false"}
		cod, date = D._tmdb("/search/multi", parametri, cheie, cerere=cerere)
		if cod != 200 or not date or date.get("total_pages", 1) > 1:
			return ""
		potriviri = {}
		for item in date.get("results") or ():
			fel = item.get("media_type")
			if fel not in ("tv", "movie") or item.get("adult") or not isinstance(item.get("id"), int):
				continue
			camp, data = ("name", "first_air_date") if fel == "tv" else ("title", "release_date")
			if an and (item.get(data) or "")[:4] != str(an):
				continue
			if any(D.I.normalizeaza(item.get(c) or "") == nume for c in (camp, "original_" + camp)):
				potriviri[fel, item["id"]] = item
		if potriviri:
			if len(potriviri) != 1:
				return ""
			url = D._afisTmdb(next(iter(potriviri.values())))
			return D.aduAfis(url, cerere=lambda a: cere(a, D.MAX_AFIS_OCTETI)) if url else ""
	return ""


def _dinCataloage(D, titluri, an, cheie):
	"""A single exact title match per catalog, with a shared time budget for all requests."""
	from urllib.parse import quote
	from Components.HdsSubtitrariInternet import retea
	termen = time.monotonic() + 8

	def cere(url, maxim, antete=None, parametri=None):
		ramas = termen - time.monotonic()
		if ramas <= 0:
			return 0, {}, b""
		return retea.cerere("GET", url, antete, parametri, maxim=maxim, timp=min(3, ramas))

	if cheie:
		try:
			cale = _afisTmdb(D, titluri, an, cheie, cere)
			if cale:
				return cale, "TMDB"
		except Exception:
			# A rejected key or a malformed response must leave the other catalogs available.
			pass

	for titlu in titluri:
		nume = D.I.normalizeaza(titlu)
		if not nume or titlu in (".", ".."):
			continue
		q = quote(titlu, safe="")
		limba = "" if any("\u0600" <= c <= "\u06ff" for c in titlu) else "en/"
		for sursa, url in (
			("TVmaze", "https://api.tvmaze.com/search/shows?q=" + q),
			("elCinema", "https://elcinema.com/%ssearch/?q=%s" % (limba, q)),
			("IMDb", "https://v3.sg.media-imdb.com/suggestion/%s/%s.json" % (quote(nume[0]), q)),
		):
			try:
				cod, _, date = cere(url, 512 * 1024)
				if cod != 200:
					continue
				potriviri = [poza for numeGasit, anGasit, poza in _rezultate(sursa, date)
					if D.I.normalizeaza(numeGasit) == nume and (not an or not anGasit or str(anGasit) == str(an))]
				if len(potriviri) == 1 and potriviri[0]:
					cale = D.aduAfis(potriviri[0], cerere=lambda a: cere(a, D.MAX_AFIS_OCTETI))
					if cale:
						return cale, sursa
			except Exception:
				continue
	return "", ""


def _rezerva(D, info, cheie):
	titluri = list(dict.fromkeys(t.strip() for t in (info["titlu"], info.get("original")) if t and t.strip()))
	try:
		cale = _afisTema(D, titluri, info.get("an"))
		if cale:
			return cale, "Luka"
	except Exception:
		# Missing or incompatible optional renderer. Independent sources still work.
		pass
	return _dinCataloage(D, titluri, info.get("an"), cheie)


_lacat = threading.Lock()
_lucru = threading.Lock()
_cache = OrderedDict()
MAX_INTRARI = 60
VALABIL_S = 600
_imaginiEpg = OrderedDict()
MAX_IMAGINI_EPG = 2048


def memoreazaEpg(inceput, durata, eid, adresa, acum=None):
	"""Keep only programme icon references, never fetch anything during XMLTV import."""
	k = (inceput, durata, eid)
	with _lacat:
		_imaginiEpg[k] = adresa
		# A long schedule for the last channel must not displace live programmes.
		_imaginiEpg.move_to_end(k, last=acum is None or inceput <= acum + 7200)
		while len(_imaginiEpg) > MAX_IMAGINI_EPG:
			_imaginiEpg.popitem(last=False)


def _cereEpg(adresa, salturi=2):
	"""Resolve each HTTP(S) hop independently, never use a URL supplied by the web client."""
	import http.client
	import ipaddress
	import socket
	from urllib.parse import urljoin, urlsplit
	from Components.HdsDespreFilm import MAX_AFIS_OCTETI
	u = urlsplit(adresa)
	port = {"http": 80, "https": 443}.get(u.scheme)
	if not port or not u.hostname or u.username is not None or u.port not in (None, port):
		return 0, {}, b""
	# Connect to the checked address, keeping the original hostname for TLS and Host.
	for _, _, _, _, addr in socket.getaddrinfo(u.hostname, port, type=socket.SOCK_STREAM):
		ip = ipaddress.ip_address(addr[0])
		if ip.is_global and not ip.is_multicast:
			break
	else:
		return 0, {}, b""
	client = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
	conn = client(u.hostname, port, timeout=3)
	conn._create_connection = lambda *a, **k: socket.create_connection((addr[0], port), timeout=3)
	try:
		conn.request("GET", (u.path or "/") + ("?" + u.query if u.query else ""), headers={"User-Agent": "HDSatelit"})
		with conn.getresponse() as r:
			if r.status == 200:
				if r.length is not None and r.length > MAX_AFIS_OCTETI:
					return 0, {}, b""
				data = r.read(MAX_AFIS_OCTETI + 1)
				return r.status, {}, data if len(data) <= MAX_AFIS_OCTETI else b""
			if not salturi or r.status not in (301, 302, 303, 307, 308) or not r.getheader("Location"):
				return r.status, {}, b""
			dest = urljoin(adresa, r.getheader("Location"))
	finally:
		conn.close()
	if u.scheme == "https" and urlsplit(dest).scheme != "https":
		return 0, {}, b""
	return _cereEpg(dest, salturi - 1)


_SPORT = (
	(r"nhl|нхл|national hockey league|национална хокейна лига",
	 "en/thumb/3/3a/05_NHL_Shield.svg/250px-05_NHL_Shield.svg.png"),
	(r"nascar|наскар", "commons/thumb/6/67/NASCAR_logo_2017.svg/330px-NASCAR_logo_2017.svg.png"),
	(r"atp|атп|атр", "commons/thumb/3/3f/ATP_Tour_logo.svg/250px-ATP_Tour_logo.svg.png"),
	(r"vnl|volleyball nations league|волейбол.*лига на нациите|лига на нациите.*волейбол",
	 "en/thumb/1/1c/FIVB_Volleyball_Nations_League_logo.jpg/250px-FIVB_Volleyball_Nations_League_logo.jpg"),
	(r"волейбол|volleyball|volei|pallavolo|voleibol|volley-ball",
	 "commons/thumb/c/ca/Volleyball_%28indoor%29_pictogram.svg/250px-Volleyball_%28indoor%29_pictogram.svg.png"),
)


def _surseProgram(info):
	with _lacat:
		icon = _imaginiEpg.get((info.get("inceput"), info.get("durata"), info.get("eid")))
	titlu = (info["titlu"] + " " + (info.get("original") or "")).casefold()
	for expresie, cale in _SPORT:
		if re.search(r"\b(?:" + expresie + r")\b", titlu):
			return icon, "https://thumb.wikimedia.org/wikipedia/" + cale
	return icon, None


def _dinProgram(D, info, icon, sport):
	for adresa, sursa, cerere in ((icon, "EPG", _cereEpg), (sport, "Wikimedia", None)):
		if adresa:
			cale = D.aduAfis(adresa, cerere=cerere, intreg=True)
			if cale:
				return {"cale": cale, "surse": sursa, "titlu": info["titlu"]}
	return {}


def _formaTitlu(titlu):
	text = unicodedata.normalize("NFD", (titlu or "").casefold())
	text = "".join(c for c in text if not unicodedata.combining(c))
	return " ".join(re.findall(r"[^\W_]+", text))


_FARA_INFORMATII = frozenset(_formaTitlu(t) for t in (
	"No information", "No info", "No event", "No EPG", "No EPG data", "N/A", "NA",
	"Fără informații", "Nicio informație", "Nu există informații", "Keine Informationen",
	"Keine Information", "Pas d'information", "Aucune information", "Sin información",
	"Nessuna informazione", "Geen informatie", "Bilgi yok", "Brak informacji",
	"Sem informação", "Sem informações", "Нет информации", "Няма информация",
	"Нема информација", "Немає інформації", "لا توجد معلومات", "لا معلومات",
))


def titluFaraInformatii(titlu):
	"""Match complete EPG placeholders, never fragments of real programme titles."""
	forma = _formaTitlu(titlu)
	return not forma or forma in _FARA_INFORMATII


def candidatExact(info, candidati):
	"""Resolve a sequel list only when a single work has the exact EPG title."""
	titluri = {_formaTitlu(info.get(k)) for k in ("titlu", "original")} - {""}
	ales = None
	for c in candidati:
		if not any(_formaTitlu(c.get(k)) in titluri for k in ("titlu", "original")):
			continue
		# The keyless film resolver needs a Wikidata ID. A second work is ambiguous.
		if not c.get("qid") or (ales and ales["qid"] != c["qid"]):
			return None
		if info.get("an") and c.get("an") and str(info["an"]) != str(c["an"]):
			return None
		ales = c
	return ales


def activ():
	try:
		from Components.config import config
		return bool(config.usage.hds_postere.value)
	except (ImportError, AttributeError):
		return False


def activSigla():
	"""Title logo beside the poster (FAE1612R); off by default, the poster alone as before."""
	try:
		from Components.config import config
		return bool(config.usage.hds_postere_sigla.value)
	except (ImportError, AttributeError):
		return False


# Luka-FHD keeps the logos it downloaded in LOGO_FOLDER, named like its posters; read only, never written.
_LUKA_UTILS = "/usr/lib/enigma2/python/Components/Renderer/Luka_Utils"


def _titluLuka(titlu):
	from Components.Renderer.Luka_lib import build_search_title, clean_search_title, smart_capitalize_title
	try:
		return smart_capitalize_title(build_search_title(titlu, "", ""))
	except Exception:
		return smart_capitalize_title(clean_search_title(titlu))


def _siglaTema(info):
	"""Worker only. A logo another installed skin already downloaded (no network), or ""."""
	if not any(os.path.exists(_LUKA_UTILS + e) for e in (".py", ".pyc")):
		return ""
	try:
		from Components.Renderer.Luka_Utils import LOGO_FOLDER
		nume = []
		for brut in (info.get("titlu"), info.get("original")):
			t = _titluLuka(brut) if brut else ""
			if t and "/" not in t and t not in nume:
				nume.append(t)
	except Exception:
		return ""
	from Components import HdsDespreFilm as D
	for t in nume:
		cale = os.path.join(LOGO_FOLDER, t + ".png")
		try:
			if os.path.islink(cale) or not 0 < os.path.getsize(cale) <= D.MAX_SIGLA_OCTETI:
				continue
			semn = "tema:%s:%d" % (cale, int(os.path.getmtime(cale)))
		except OSError:
			continue

		def citeste(_adresa, cale=cale):
			with open(cale, "rb") as fd:
				return 200, {}, fd.read(D.MAX_SIGLA_OCTETI + 1)
		gasit = D.aduSigla(semn, cerere=citeste)
		if gasit:
			return gasit
	return ""


def _sigla(info, f):
	"""Worker only. Logo sources in order: another skin's cache, Wikidata/Commons (P154), TMDB with the user's key."""
	from Components import HdsDespreFilm as D
	cale = _siglaTema(info)
	if cale:
		return cale
	adresa = f.get("sigla_adresa") or ""
	if not adresa:
		cheie = D.cheieTmdb()
		adresa = D.siglaTmdb(f, cheie) if cheie else ""
	return D.aduSigla(adresa) if adresa else ""


def aspect():
	"""An enabled poster lookup alone never selects a different layout."""
	if activ():
		from Components.config import config
		value = getattr(getattr(config.usage, "hds_aspect_postere", None), "value", None)
		if value in ("acum_urmeaza", "lateral"):
			return value
	return "standard"


def lateral(lista=False):
	"""An explicit list layout takes priority over the shared preset."""
	return panouri(lista) == "lateral"


def panouri(lista=False):
	"""Resolve the shared preset without overriding a separate channel list choice."""
	mode = aspect()
	if mode == "standard":
		return None
	from Components.config import config
	from Components import HdsTemaTv
	extra = getattr(HdsTemaTv, "optiuneAdaugiri", lambda: None)()
	if extra is not None and not extra.value:
		return None
	if lista and getattr(getattr(config.usage, "hds_lista_postere", None), "value", "0") != "0":
		return None
	return mode


def cauta(info):
	"""Worker only. None means busy, an empty dict means no poster."""
	if not activ() or not info or titluFaraInformatii(info.get("titlu")):
		return {}
	from Components import HdsDespreFilm as D
	sigla = activSigla()
	# the key only grows with the logo option, so cached posters stay as they were without it; the disk copy
	# (FAQ1712A) uses the key without it (_disc_cheie), so both find the saved poster
	k = (info.get("titlu"), info.get("an"), D.limbaMeniului()) + (("sigla",) if sigla else ())
	cheie = D.cheieTmdb() if _tmdbActiv() else ""
	if cheie:
		# the disk record keeps the plain key; only the memory cache tells the two searches apart
		k += ("tmdb", info.get("original"))
	elif info.get("original"):
		k += (info["original"],)
	# the picture of this broadcast (XMLTV icon) or the competition logo comes before the title search
	icon, sport = _surseProgram(info)
	if icon or sport:
		k += (icon, sport)
	local = _local(k, D)
	# A poster read back from the disk has no title logo; with the logo option, look the logo up again.
	if local is not None and (not local or not sigla or "sigla" in local):
		return local
	if not _lucru.acquire(False):
		return None
	try:
		f = {}
		rez = _dinProgram(D, info, icon, sport)
		if not rez:
			r = D.cauta(info, cheie="")
			if r.get("stare") == "alege":
				candidat = candidatExact(info, r.get("candidati") or ())
				if candidat:
					r = D.deschide(candidat, cheie="")
			f = r.get("fisa") or {} if r.get("stare") == "gata" else {}
			cale = D.aduAfis(f.get("afis_adresa")) if f.get("afis_adresa") else ""
			if not cale and r.get("stare") != "alege":
				cale, sursa = _rezerva(D, info, cheie)
				if cale:
					f = dict(f, surse=[sursa], titlu=info["titlu"])
			rez = {"cale": cale, "surse": " / ".join(f.get("surse") or []), "titlu": f.get("titlu") or ""} if cale else {}
		cale = rez.get("cale", "")
		if not rez and local:
			# The lookup found nothing now: keep the saved poster, without a logo, and do not ask again.
			local["sigla"] = ""
			return _memoreaza(k, local, True)
		if rez and sigla:
			try:
				rez["sigla"] = _sigla(info, f)
			except Exception as e:
				print("[HdsPostere] title logo: %s" % type(e).__name__)
				rez["sigla"] = ""
		pe_disc = _peDisc()
		if cale and pe_disc:
			with _disc_lacat:
				pe_disc = _salveaza(_disc_cheie(k), rez)
		return _memoreaza(k, rez, pe_disc)
	finally:
		_lucru.release()


MAX_DISC = 64 * 1024 * 1024
MAX_FISIERE = 1024
MAX_AFIS = 1024 * 1024
VALABIL_DISC = 30 * 86400
_disc_lacat = threading.Lock()


def _peDisc():
	try:
		from Components.config import config
		return bool(config.usage.hds_postere_disc.value)
	except (ImportError, AttributeError):
		return False


def _disc():
	"""Use a mounted local disk, never a bare mount directory or a network share."""
	from Components.HdsStocare import _montari, FS_IN_MEMORIE, esteStick
	montari = _montari()
	for loc, fs, dev in sorted(montari, key=lambda m: m[0] != "/media/hdd"):
		if (os.path.dirname(loc) != "/media" or not dev.startswith("/dev/") or
				fs in FS_IN_MEMORIE or dev.startswith(("/dev/root", "/dev/mtd", "/dev/loop"))):
			continue
		try:
			if dev.startswith("/dev/mmcblk") and not esteStick(loc, montari):
				continue
			if os.path.ismount(loc) and os.stat(loc).st_dev != os.stat("/").st_dev:
				return loc
		except OSError:
			continue
	return ""


def _fisier(k, loc, creare=False):
	import hashlib
	if not loc:
		return ""
	dosar = loc
	device = os.stat(loc).st_dev
	for parte in ("hdsatelit", "cache", "postere"):
		dosar = os.path.join(dosar, parte)
		if os.path.islink(dosar):
			return ""
		if creare and not os.path.isdir(dosar):
			os.mkdir(dosar)
		if not os.path.isdir(dosar) or os.stat(dosar).st_dev != device:
			return ""
	nume = hashlib.sha256(repr(k).encode("utf-8", "replace")).hexdigest()
	return os.path.join(dosar, "p1-" + nume + ".hds")


def _scrie(cale, date):
	import tempfile
	f = tempfile.NamedTemporaryFile(dir=os.path.dirname(cale), delete=False)
	try:
		with f:
			f.write(date)
		os.replace(f.name, cale)
	finally:
		if os.path.exists(f.name):
			os.unlink(f.name)


def _salveaza(k, rez):
	import json
	fd = None
	try:
		loc = _disc()
		if not loc:
			return False
		# Pin the mount during writes, including lazy unmounts while pruning.
		if hasattr(os, "O_DIRECTORY"):
			fd = os.open(loc, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
			if not os.path.ismount(loc) or os.fstat(fd).st_dev != os.stat(loc).st_dev:
				return False
			loc = "/proc/self/fd/%d" % fd
		with open(rez["cale"], "rb") as f:
			jpeg = f.read(MAX_AFIS + 1)
		if len(jpeg) > MAX_AFIS or not jpeg.startswith(b"\xff\xd8\xff") or not jpeg.endswith(b"\xff\xd9"):
			return
		# Keep attribution and image in a single atomic record.
		antet = json.dumps([rez["titlu"], rez["surse"]], ensure_ascii=False).encode("utf-8") + b"\n"
		if len(antet) > 4096:
			return
		return _punePeDisc(k, loc, antet + jpeg)
	except (OSError, ValueError):
		return False
	finally:
		if fd is not None:
			os.close(fd)


def _punePeDisc(k, loc, date):
	import re
	import shutil
	cale = _fisier(k, loc, True)
	if not cale:
		return
	dosar = os.path.dirname(cale)
	if shutil.disk_usage(dosar).free < 128 * 1024 * 1024:
		return
	unitate = os.statvfs(dosar).f_frsize if hasattr(os, "statvfs") else 4096
	total = ((len(date) + unitate - 1) // unitate) * unitate
	if total > MAX_DISC:
		return
	vechi = []
	with os.scandir(dosar) as intrari:
		for e in intrari:
			if not re.fullmatch(r"p1-[a-f0-9]{64}\.hds", e.name) or not e.is_file(follow_symlinks=False):
				continue
			s = e.stat(follow_symlinks=False)
			marime = max(s.st_size, getattr(s, "st_blocks", 0) * 512)
			total += marime
			vechi.append((s.st_mtime, e.path, marime))
	if total > MAX_DISC or len(vechi) >= MAX_FISIERE:
		vechi.sort()
	for i, (_, nume, marime) in enumerate(vechi):
		if total <= MAX_DISC and len(vechi) - i < MAX_FISIERE:
			break
		os.unlink(nume)
		total -= marime
	_scrie(cale, date)
	return True


def _citeste(k, D):
	import json
	try:
		cale = _fisier(k, _disc())
		if not cale or os.path.islink(cale) or not os.path.isfile(cale) or time.time() - os.path.getmtime(cale) > VALABIL_DISC:
			return
		with open(cale, "rb") as f:
			meta = json.loads(f.readline(4096))
			jpeg = f.read(MAX_AFIS + 1)
		if not isinstance(meta, list) or len(meta) != 2 or not all(isinstance(v, str) for v in meta):
			return
		if len(jpeg) > MAX_AFIS or not jpeg.endswith(b"\xff\xd9"):
			return
		import io
		from PIL import Image
		with Image.open(io.BytesIO(jpeg), formats=["JPEG"]) as poza:
			if poza.size != (D.AFIS_LATIME, D.AFIS_INALTIME):
				return
			poza.load()
		# Web and TV both use the same bounded temporary JPEG directory.
		tmp = D.caleAfis(os.path.basename(cale))
		os.makedirs(D.DOSAR, exist_ok=True)
		D._curata()
		_scrie(tmp, jpeg)
		return {"cale": tmp, "titlu": meta[0], "surse": meta[1]}
	except Exception:
		# A broken image or a removed disk must never suppress the online lookup.
		return None


def _memoreaza(k, rez, pe_disc):
	with _lacat:
		_cache[k] = (time.monotonic(), rez, pe_disc)
		_cache.move_to_end(k)
		while len(_cache) > MAX_INTRARI:
			_cache.popitem(last=False)
	return dict(rez)


def _disc_cheie(k):
	"""The disk record never depends on the title logo option (FAE1612R adds \"sigla\" to the memory key)."""
	return k[:3]


def _local(k, D):
	pe_disc = _peDisc()
	with _lacat:
		c = _cache.get(k)
		if c and time.monotonic() - c[0] < VALABIL_S:
			_cache.move_to_end(k)
		else:
			c = None
	if not pe_disc or (c and not c[1]):
		return dict(c[1]) if c else None
	if c and os.path.isfile(c[1]["cale"]):
		if not c[2]:
			with _disc_lacat:
				if _salveaza(_disc_cheie(k), c[1]):
					return _memoreaza(k, c[1], True)
		return dict(c[1])
	with _disc_lacat:
		rez = _citeste(_disc_cheie(k), D)
	if rez:
		return _memoreaza(k, rez, True)
	return None


def cautaLocal(info):
	"""Worker-only first pass for a row of posters. Never wait for the online worker."""
	# Same generic-title filter as cauta (FAY1612M), for the local pass of FAQ1712A/FAY1712A too.
	if not activ() or not info or not info.get("titlu") or titluFaraInformatii(info.get("titlu")):
		return {}
	from Components import HdsDespreFilm as D
	k = (info["titlu"], info.get("an"), D.limbaMeniului())
	# With the title logo option on (FAE1612R), cauta keeps the poster in memory under the key with "sigla".
	cheie = D.cheieTmdb() if _tmdbActiv() else ""
	tmdb = ("tmdb", info.get("original")) if cheie else (info["original"],) if info.get("original") else ()
	if tmdb:
		rez = _local(k + (("sigla",) if activSigla() else ()) + tmdb, D)
		if rez:
			return rez
	if activSigla():
		rez = _local(k + ("sigla",), D)
		if rez:
			return rez
	return _local(k, D) or {}
