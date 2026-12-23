# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Provider logos, on their own single thread, without network work on the TV thread.

request(source, channels) anticipates the first 24 of logos. cereReferinte(refs) brings
only the visible rows of the list (and the channel in the bar). Cache separate from
user's picons: hds_iptv/logos, any number of files (0.8.0, PCN9: the limit of 256 files / 16 MiB removed the logos of a
large bouquet); the oldest ones leave only when the disk remains below the HdsIptvClient.pragLiber threshold (internal memory
leaves room for lists and updates). The name is the
standard one, obtained from I.refCanal, so the same logo appears in Favorites. We
do not keep URLs in file names, in the index, or in the log. PNG and JPEG,
maximum 2 MiB, 512 x 512 and 262144 pixels; other formats keep the usual icon.
"""
import hashlib
import _thread
import json
import os
import re
import struct
import threading
import time
import zlib
from collections import OrderedDict
from itertools import islice
from urllib.parse import unquote

from Components import HdsIptvSurse as I
from Components import HdsIptvClient as C

# 25.11.2026 (AS206, on a user's receiver): a source's logos were PNG 512x512 of 272-350 KB; at 256 KiB, 108 channels
# remained without a logo. MAX_PIXELI allows 512x512, so some uncompressed PNGs slightly exceed 1 MiB.
MAX_OCTETI = 2 * 1024 * 1024
MAX_LATURA = 512
MAX_PIXELI = 262144
LIBER_OCTETI = None               # None: disk threshold HdsIptvClient.pragLiber (a test can set it manually)
MAX_ANTICIPATE = 24
MAX_COADA = 64
TERMEN_S = 4
TERMEN_TOTAL_S = 8
VALABIL_S = 7 * 24 * 3600
REINCEARCA_S = 3600
_PNG = b"\x89PNG\r\n\x1a\n"
_NUME = re.compile(r"^[0-9A-Fa-f_]{1,100}$")
_LOCAL = re.compile(r"^http://127[.]0[.]0[.]1:8897/tv/([0-9a-f]{8})/([A-Za-z0-9_.-]{1,64})$")
_lacat = threading.Lock()
_coada = OrderedDict()
_ratate = OrderedDict()
_fir = None
_generatie = 0
_catalog = None                 # Only the last source, without copies of stream addresses.
_samsung = None
_CATALOG_SAMSUNG = "https://i.mjh.nz/SamsungTVPlus/.channels.json.gz"
_locale = OrderedDict()         # name -> (monotonic clock, path, mtime); without addresses or headers.
LOCAL_S = 1.0
MAX_LOCALE = 512


def dosar():
	return os.path.join(I.DOSAR, "sigle")


def generatie():
	"""Counter read by UI; worker does not touch enigma2 widgets or timers."""
	return _generatie


def nume(ref):
	c = str(ref or "").split(":")[:10]
	if len(c) != 10 or c[0] not in ("4097", "1", "5001", "5002", "5003", "8193", "8739"):
		return ""
	n = "_".join(c).rstrip("_")
	return n if _NUME.match(n) else ""


def _public(ref):
	"""Read only the stream field, never the trailing display name."""
	text = str(ref or "")
	if not text.startswith(("4097:", "5001:", "5002:", "5003:", "8193:", "8739:")):
		return None
	c = text.split(":", 10)
	if len(c) != 11:
		return None
	url = unquote(re.split(r":(?!//|\d+/)", c[10], maxsplit=1)[0])
	m = re.match(r"pluto://([0-9a-f]{24})(?:[/?#]|$)", url, re.I)
	if m:
		return "pluto", m[1].lower()
	m = re.search(r"(?:^|[/=?&._-])stvp-([a-z0-9]{1,64})(?:[./?&#_-]|$)", url, re.I)
	if m:
		return "samsung", m[1].upper()


def _numeCache(ref):
	# Public bouquets often reuse the same ten fields for every channel.
	public = _public(ref)
	if public:
		return hashlib.sha256(":".join(public).encode("ascii")).hexdigest()
	# All three players share the source cache, without renaming local picons.
	if str(ref).split(":", 1)[0] in ("5001", "5002"):
		ref = "4097:" + str(ref).split(":", 1)[1]
	return nume(ref)


def cauta(ref):
	"""Only local file existence; no playlist reading, no network."""
	n = _numeCache(ref)
	if n:
		for ext in (".png", ".jpg"):
			cale = os.path.join(dosar(), n + ext)
			if os.path.isfile(cale):
				return cale
	return ""


def cautaFundal(ref):
	"""On UI, only local photo; file existence and date on the existing worker."""
	n = _numeCache(ref)
	if not n:
		return ""
	acum = time.monotonic()
	with _lacat:
		vechi = _locale.get(n)
		if vechi is not None and 0 <= acum - vechi[0] < LOCAL_S:
			return vechi[1]
		_locale[n] = (acum, vechi[1] if vechi else "", vechi[2] if vechi else 0)
		while len(_locale) > MAX_LOCALE:
			_locale.popitem(last=False)
	_pune(("local", n), ("local", str(ref)))
	return vechi[1] if vechi else ""


def _dimensiuni(w, h):
	if not (0 < w <= MAX_LATURA and 0 < h <= MAX_LATURA and w * h <= MAX_PIXELI):
		raise ValueError("dimensiuni")


def _png(date):
	poz, idat, cap, paleta = 8, [], None, False
	sfarsit_idat = False
	while poz + 12 <= len(date):
		lung = struct.unpack(">I", date[poz:poz + 4])[0]
		tip = date[poz + 4:poz + 8]
		sf = poz + 12 + lung
		if sf > len(date):
			raise ValueError("png trunchiat")
		b = date[poz + 8:sf - 4]
		if zlib.crc32(tip + b) & 0xffffffff != struct.unpack(">I", date[sf - 4:sf])[0]:
			raise ValueError("png crc")
		if cap is None:
			if tip != b"IHDR" or lung != 13:
				raise ValueError("png antet")
			w, h, biti, culoare, comp, filtru, interlace = struct.unpack(">IIBBBBB", b)
			_dimensiuni(w, h)
			permise = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
			if biti not in permise.get(culoare, ()) or comp or filtru or interlace not in (0, 1):
				raise ValueError("png format")
			cap = (w, h, biti, culoare)
		elif tip == b"IHDR":
			raise ValueError("png antet repetat")
		elif tip == b"PLTE":
			if idat or not lung or lung % 3 or lung > 768:
				raise ValueError("png paleta")
			paleta = True
		elif tip == b"IDAT":
			if sfarsit_idat:
				raise ValueError("png date")
			idat.append(b)
		elif tip == b"IEND":
			if lung or sf != len(date) or not idat or (cap[3] == 3 and not paleta):
				raise ValueError("png sfarsit")
			w, h, biti, culoare = cap
			canale = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[culoare]
			pasi = ((0, 0, 1, 1),) if not interlace else ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8),
				(2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))
			randuri = []
			for x, y, dx, dy in pasi:
				pw, ph = max(0, (w - x + dx - 1) // dx), max(0, (h - y + dy - 1) // dy)
				if pw and ph:
					randuri.extend([(pw * canale * biti + 7) // 8 + 1] * ph)
			maxim = sum(randuri)
			dec = zlib.decompressobj()
			brut = dec.decompress(b"".join(idat), maxim + 1)
			if len(brut) != maxim or not dec.eof or dec.unused_data or dec.unconsumed_tail:
				raise ValueError("png pixeli")
			p = 0
			for rand in randuri:
				if brut[p] > 4:
					raise ValueError("png filtru")
				p += rand
			return ".png"
		elif not (tip[0] & 32) and tip not in (b"PLTE",):
			raise ValueError("png extensie critica")
		if idat and tip != b"IDAT":
			sfarsit_idat = True
		poz = sf
	raise ValueError("png incomplet")


def _jpeg(date):
	"""Reads segments until scan; native decoder receives only small images."""
	poz, dim = 2, None
	while poz + 2 <= len(date):
		if date[poz] != 255:
			raise ValueError("jpeg marcaj")
		while poz < len(date) and date[poz] == 255:
			poz += 1
		if poz >= len(date):
			break
		marcaj = date[poz]
		poz += 1
		if marcaj in (0, 0xd8, 0xd9) or 0xd0 <= marcaj <= 0xd7:
			raise ValueError("jpeg ordine")
		if poz + 2 > len(date):
			break
		lung = struct.unpack(">H", date[poz:poz + 2])[0]
		if lung < 2 or poz + lung > len(date):
			break
		if marcaj in (0xc0, 0xc1, 0xc2):
			if dim is not None or lung < 11:
				raise ValueError("jpeg antet")
			biti, h, w, componente = struct.unpack(">BHHB", date[poz + 2:poz + 8])
			_dimensiuni(w, h)
			if biti != 8 or componente not in (1, 3) or lung != 8 + 3 * componente:
				raise ValueError("jpeg format")
			dim = (w, h)
		elif 0xc0 <= marcaj <= 0xcf and marcaj not in (0xc4, 0xc8, 0xcc):
			raise ValueError("jpeg format")
		elif marcaj == 0xda:
			if dim is None or not date.endswith(b"\xff\xd9"):
				raise ValueError("jpeg incomplet")
			return ".jpg"
		poz += lung
	raise ValueError("jpeg incomplet")


def verifica(date):
	"""Real verified extension, or ValueError; we do not rely on MIME or URL extension."""
	if not isinstance(date, bytes) or len(date) > MAX_OCTETI:
		raise ValueError("marime")
	if date.startswith(_PNG):
		return _png(date)
	if date.startswith(b"\xff\xd8"):
		return _jpeg(date)
	raise ValueError("format")


def _citeste(adresa, antete):
	start = time.monotonic()
	with C.deschide(adresa, antete=antete, termen=TERMEN_S) as raspuns:
		lung = raspuns.headers.get("Content-Length")
		if lung and int(lung) > MAX_OCTETI:
			raise ValueError("marime")
		bucati, n = [], 0
		citire = getattr(raspuns, "read1", raspuns.read)
		while True:
			b = citire(min(16384, MAX_OCTETI + 1 - n))
			if time.monotonic() - start > TERMEN_TOTAL_S:
				raise ValueError("termen")
			if not b:
				return b"".join(bucati)
			n += len(b)
			if n > MAX_OCTETI:
				raise ValueError("marime")
			bucati.append(b)


def _liber(cale):
	import shutil
	try:
		return shutil.disk_usage(cale).free
	except OSError:
		return None


def _curata():
	"""Only own cache files; we do not touch any user picon folder. The oldest ones leave only while the disk has less
	than threshold free."""
	liber = _liber(dosar())
	prag = LIBER_OCTETI if LIBER_OCTETI is not None else C.pragLiber(dosar())
	if liber is None or liber >= prag:
		return
	fisiere = []
	for f in os.scandir(dosar()):
		if f.is_file(follow_symlinks=False) and f.name.endswith((".png", ".jpg")) and _NUME.match(f.name[:-4]):
			st = f.stat(follow_symlinks=False)
			fisiere.append((st.st_mtime, st.st_size, f.path))
	fisiere.sort()
	for _ora, marime, cale in fisiere[:-1]:      # The newest one (current logo) remains.
		if liber >= prag:
			break
		os.unlink(cale)
		try:
			os.unlink(cale[:-4] + ".suma")
		except OSError:
			pass
		liber += marime


def descarcaSigla(s, adresa, antete=None):
	"""Same request for cache and picons: channel headers have priority."""
	return _citeste(adresa, dict(C.anteteSursa(s), **C.anteteCurate(antete)))


def _aduce(s, canal, ref=None):
	global _generatie
	if len(canal) < 5 or not isinstance(canal[4], dict):
		return
	adresa = canal[4].get("logo")
	if not isinstance(adresa, str) or not adresa.lower().startswith(("http://", "https://")):
		return
	ref = ref or I.refCanal(s["id"], canal[0])
	n = nume(ref)
	if not n:
		return
	antete = dict(C.anteteSursa(s), **C.anteteCurate(canal[4].get("antete")))
	suma = hashlib.sha256(json.dumps([adresa, antete], sort_keys=True).encode("utf-8")).hexdigest().encode("ascii")
	veche = cauta(ref)
	cale_suma = os.path.join(dosar(), n + ".suma")
	try:
		with open(cale_suma, "rb") as f:
			if veche and f.read(65) == suma and 0 <= time.time() - os.stat(veche).st_mtime < VALABIL_S:
				return True
	except OSError:
		pass
	date = descarcaSigla(s, adresa, canal[4].get("antete"))
	ext = verifica(date)
	if ext == ".png":
		from Components.HdsDvbISigle import comprimaPng
		date = comprimaPng(date)
	os.makedirs(dosar(), mode=0o700, exist_ok=True)
	os.chmod(dosar(), 0o700)
	cale = os.path.join(dosar(), n + ext)
	I._scrie(cale, date, 0o600)
	I._scrie(cale_suma, suma, 0o600)
	if veche and veche != cale:
		try:
			os.unlink(veche)
		except OSError:
			pass
	_curata()
	_generatie += 1
	return True


def _dinDisc(sid, cheie):
	global _catalog
	cale = os.path.join(I.DOSAR, "canale-%s.json" % sid)
	st = os.stat(cale)
	marca = (sid, st.st_mtime_ns, st.st_size)
	if _catalog is None or _catalog[0] != marca:
		s = I.sursa(sid)
		if s is None:
			return None
		# Only logo metadata is retained, without stream URLs and without playlist copies.
		catalog = {}
		for c in I.citesteCanale(sid)[:I.MAX_CANALE]:
			if isinstance(c, list) and len(c) > 4 and isinstance(c[4], dict) and c[4].get("logo"):
				catalog[c[0]] = [c[0], "", "", "", c[4]]
		_catalog = (marca, s, catalog)
	c = _catalog[2].get(cheie)
	return (_catalog[1], c) if c is not None else None


def _logoSamsung(ident):
	"""One bounded catalog per day, with a shorter retry after a failed fetch."""
	global _samsung
	acum = time.monotonic()
	if _samsung is None or acum >= _samsung[0]:
		import gzip
		import io
		_samsung = (acum + REINCEARCA_S, _samsung[1] if _samsung else {})
		date = C.descarca(_CATALOG_SAMSUNG, maxim=MAX_OCTETI, termen=TERMEN_S, total=TERMEN_TOTAL_S)
		with gzip.GzipFile(fileobj=io.BytesIO(date)) as f:
			date = f.read(8 * 1024 * 1024 + 1)
		if len(date) > 8 * 1024 * 1024:
			return None
		sigle = {}
		for regiune in json.loads(date).get("regions", {}).values():
			for cod, canal in regiune.get("channels", {}).items():
				url = canal.get("logo")
				if isinstance(url, str) and url.startswith("https://"):
					sigle[cod.upper()] = url
		_samsung = (acum + 86400, sigle)
	return _samsung[1].get(ident)


def _aducePublic(n, sursa, ident):
	"""Fit public artwork to the native list's 256 KiB and 512 px limits."""
	import io
	from PIL import Image
	url = ("https://images.pluto.tv/channels/%s/colorLogoPNG.png" % ident
		if sursa == "pluto" else _logoSamsung(ident))
	if not url:
		return False
	date = C.descarca(url, maxim=6 * 1024 * 1024, termen=TERMEN_S, total=TERMEN_TOTAL_S)
	with Image.open(io.BytesIO(date), formats=("PNG", "JPEG")) as img:
		if max(img.size) > 2048:
			return False
		mic = img.convert("RGBA")
		mic.thumbnail((240, 240))
		buf = io.BytesIO()
		mic.save(buf, format="PNG")
	date = buf.getvalue()
	cale = os.path.join(dosar(), n + verifica(date))
	os.makedirs(dosar(), mode=0o700, exist_ok=True)
	I._scrie(cale, date, 0o600)
	_curata()
	return True


def _bucla():
	global _fir, _generatie
	while True:
		with _lacat:
			if not _coada:
				_fir = None
				return
			cheie, lucrare = _coada.popitem(last=False)
		reusit = False
		try:
			if lucrare[0] in ("local", "public"):
				ref = lucrare[1]
				n = _numeCache(ref)
				public = _public(ref)
				if lucrare[0] == "public" and not (activ() and _aducePublic(n, *public)):
					continue
				cale = cauta(ref)
				mtime = os.stat(cale).st_mtime if cale else 0
				with _lacat:
					vechi = _locale.get(n)
					_locale[n] = (time.monotonic(), cale, mtime)
					while len(_locale) > MAX_LOCALE:
						_locale.popitem(last=False)
					if vechi is None or vechi[1] != cale or lucrare[0] == "public":
						_generatie += 1
				if public and lucrare[0] == "local" and activ() and (not cale or time.time() - mtime >= VALABIL_S):
					_pune(n, ("public", ref))
				reusit = True
			elif lucrare[0] == "dvbi":
				from Components import HdsDvbIDate as D
				ref = lucrare[1]
				canal = D.canalUrl(D.urlDinRef(ref))
				if canal and canal.get("logo"):
					reusit = bool(_aduce({}, [0, "", "", "", {"logo": canal["logo"]}], ref))
			else:
				date = _dinDisc(*lucrare[1:]) if lucrare[0] == "ref" else lucrare[1:]
				if date:
					reusit = bool(_aduce(*date))
		except Exception:
			# Neither URLs, nor headers or exceptions that may contain password in the log.
			pass
		finally:
			with _lacat:
				if not reusit and lucrare[0] != "local":
					_ratate[cheie] = time.monotonic()
				while len(_ratate) > 512:
					_ratate.popitem(last=False)


class _Fir:
	def __init__(self):
		self.gata = threading.Event()
		_thread.start_new_thread(self.ruleaza, ())

	def ruleaza(self):
		try:
			_bucla()
		finally:
			self.gata.set()

	def is_alive(self):
		return not self.gata.is_set()

	def join(self, termen=None):
		self.gata.wait(termen)


def _pune(cheie, lucrare):
	global _fir
	with _lacat:
		if cheie in _coada:
			if lucrare[0] == "canal":
				_coada[cheie] = lucrare  # A quickly edited source leaves the last address in the queue, not the old one.
			return
		if time.monotonic() - _ratate.get(cheie, -REINCEARCA_S) < REINCEARCA_S:
			return
		if len(_coada) >= MAX_COADA:
			_coada.popitem(last=False)
		_coada[cheie] = lucrare
		if _fir is None:
			try:
				_fir = _Fir()
			except Exception:
				_fir = None
				_coada.pop(cheie, None)


def activ():
	"""Yes/No config.usage.hds_iptv_sigle (0.7.5, IPI; setup.xml hds_iptv_functii). Off: no logos fetched from the
	internet, no thread started; existing logos remain in cache until replaced."""
	try:
		from Components.config import config
		return bool(config.usage.hds_iptv_sigle.value)
	except (AttributeError, KeyError, ImportError):
		return True


def cere(s, canale):
	"""Does not wait for the network. First logos are fetched sequentially; the list then requests the viewport."""
	if not activ():
		return
	if not isinstance(s, dict) or not re.match(r"^[0-9a-f]{8}$", str(s.get("id", ""))):
		return
	n = 0
	for c in canale:
		if isinstance(c, (list, tuple)) and len(c) > 4 and isinstance(c[4], dict) and c[4].get("logo"):
			cheie = nume(I.refCanal(s["id"], c[0]))
			with _lacat:
				_ratate.pop(cheie, None)
			_pune(cheie, ("canal", dict(s), list(c)))
			n += 1
			if n >= MAX_ANTICIPATE:
				break


def cereReferinte(refs):
	"""Maximum 64 visible rows; playlist is read only on the worker."""
	if not activ():
		return
	for ref in islice(refs, MAX_COADA):
		veche = cautaFundal(ref)
		with _lacat:
			date = _locale.get(_numeCache(ref))
		if veche and date and 0 <= time.time() - date[2] < VALABIL_S:
			continue
		parti = str(ref or "").split(":", 10)
		if len(parti) < 11:
			continue
		p = _LOCAL.match(unquote(parti[10]).rstrip(":"))
		if p:
			_pune(_numeCache(ref), ("ref", p.group(1), p.group(2)))
		elif parti[0] == "4097" and not _public(ref):
			_pune(_numeCache(ref), ("dvbi", str(ref)))
