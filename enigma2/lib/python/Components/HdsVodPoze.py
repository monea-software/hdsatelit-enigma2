# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Posters and backgrounds of movies and series: brought when needed, on a single thread, resized to screen size and kept in
a cache with a limit. Never all at once: screen asks only for what is visible (and a few ahead), newest request first.

- image.tmdb.org: small size requested directly (w185/w342 for posters, w780 for background), so ~15-60 KB instead of hundreds.
- other hosts: at most MAX_OCTETI, then resize with PIL (JPEG with draft: decoding directly to small size).
- background darkens to the left and bottom right in the picture (text above is read without another layer), opaque JPEG.
- cache: on the stick or disk mounted in /media/hdd, when writable there (DOSAR_DISC, hidden folder, split into 256 subfolders
  by the first two signs of the name: on vfat thousands of long names in a single folder are hard to search), with a large
  limit (MAX_CACHE_DISC, at most a quarter of free space): posters remain across reboots and are not brought again. Without
  stick: /tmp/hds-vod-poze (memory: never on flash), MAX_CACHE (smaller on receivers with low memory), MAX_FISIERE.
  Old ones deleted first. What is in cache is kept in an index in memory, made by the picture thread: main thread
  no longer asks the disk for every poster (on a loaded receiver a single question held the main thread 5s). Stick
  removed during use: no error to user, posters switch to /tmp; no fsync on every picture.
- file names are sums, without addresses; addresses don't reach the log or the web page (only the sign goes there).
"""
import hashlib
import io
import os
import re
import shutil
import threading
import time
from collections import OrderedDict

DOSAR = "/tmp/hds-vod-poze"
MONTARE = "/media/hdd"
DOSAR_DISC = MONTARE + "/.hds-vod-poze"
MAX_OCTETI = 3 * 1024 * 1024
MAX_CACHE = 24 * 1024 * 1024
MAX_CACHE_MEMORIE_PUTINA = 8 * 1024 * 1024    # /tmp is memory: on a receiver below PRAG_MEMORIE it doesn't hold 24 MB of posters
PRAG_MEMORIE = 600 * 1024 * 1024
MAX_FISIERE = 900
MAX_CACHE_DISC = 256 * 1024 * 1024            # ~15.000 of posters or ~3.000 of backgrounds
MAX_FISIERE_DISC = 30000
MIN_CACHE_DISC = 16 * 1024 * 1024             # below this (stick almost full) posters remain in /tmp
MAX_COADA = 48
MAX_SEMNE = 4000
TERMEN_S = 8
REINCEARCA_S = 600
CALITATE = 82
_TMDB = re.compile(r"^(https?://image\.tmdb\.org/t/p/)[^/]+(/.+)$")
# Backgrounds: theme background (#0B1020) placed over the image, darker where text is placed (_darken). FSV (15.11.2026, LinuxSat 164155):
# old mask (left only, 0 after 62% width, and bottom from 38%) left title and description white over a bright image (snow, smoke) with
# almost no contrast (1.2..2.8:1 in the worst spot). Now every text in the three screens has at least 3:1 even over a completely white
# image (tests/test_fsv_contrast_filme_076.py), and labels also have shadows (Screens/HdsFilmeSeriale.py). (darkening
# to the left, at X1, to the right, X1 of width, where it starts downwards, where it ends downwards, how far down)
MASTI = {
	"fundal": (0.92, 0.75, 0.58, 0.72, 0.30, 0.75, 0.92),          # home and series page: text is aligned left and top
	"fundal_pagina": (0.92, 0.80, 0.72, 0.72, 0.30, 0.75, 0.92),   # movie page: text reaches almost to the right edge
}
VERSIUNE_MASCA = 2      # enters filename: a background created with the old mask (in /tmp, over an interface restart) does not persist
_lacat = threading.Lock()
_coada = OrderedDict()           # name -> (address, width, height, type)
_ratate = {}                     # name -> time
_semne = OrderedDict()           # public sign -> address (for web page)
_fir = None
_generatie = 0
_loc = None                      # {"folder", "max", "files", "disk"}: where images are stored now (chosen by image thread)
_index = {}                      # name -> [time, size]: what is in cache (read once, then kept up to date by image thread)
_total = [0]


def generatie():
	"""Increases when a new image is ready; screen redraws visible rows."""
	return _generatie


def marimeTmdb(adresa, latime, fel):
	m = _TMDB.match(adresa or "")
	if not m:
		return adresa
	if fel in MASTI:
		marime = "w780" if latime <= 1000 else "w1280"
	else:
		marime = "w185" if latime <= 190 else ("w342" if latime <= 350 else "w500")
	return m.group(1) + marime + m.group(2)


def _nume(adresa, latime, inaltime, fel):
	text = "%s|%d|%d|%s" % (adresa, latime, inaltime, fel)
	if fel in MASTI:
		text += "|m%d" % VERSIUNE_MASCA
	return hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:24]


def _caleFisier(loc, nume):
	if loc["disc"]:
		return os.path.join(loc["dosar"], nume[:2], nume + ".jpg")
	return os.path.join(loc["dosar"], nume + ".jpg")


_preferat = ""


def prefera(point):
	global _preferat
	_preferat = point


def _locBun(loc):
	if loc is None or loc.get("preferred", "") != _preferat:
		return False
	return loc["dosar"] == (loc.get("extern", DOSAR_DISC) if loc["disc"] else DOSAR)


def cale(adresa, latime, inaltime, fel="poster"):
	"""File ready (JPEG at requested size) or "" if not yet; does not access network or query disk (memory index)."""
	loc = _loc
	if not adresa or not _locBun(loc):
		return ""
	n = _nume(adresa, latime, inaltime, fel)
	return _caleFisier(loc, n) if n in _index else ""


def lipsa(cale_fisier):
	"""Screen could not read file (stick removed, file truncated by power outage): exits index, so it is fetched again
	and overwritten; image thread checks at next image if stick folder still exists (only then recreates location)."""
	global _loc
	nume = os.path.basename(cale_fisier or "")[:-4]
	if _index.pop(nume, None) is not None and _loc is not None and _loc["disc"]:
		_loc = dict(_loc, verifica=True)


def cere(adresa, latime, inaltime, fel="poster"):
	"""File if ready, otherwise "" and image enters queue (newest request processed first)."""
	global _fir
	latime, inaltime = int(latime), int(inaltime)
	from Components.HdsVod import activ
	if not activ("poze"):
		return ""
	if not adresa or not (16 <= latime <= 1920 and 16 <= inaltime <= 1080):
		return ""
	gata = cale(adresa, latime, inaltime, fel)
	if gata:
		return gata
	n = _nume(adresa, latime, inaltime, fel)
	with _lacat:
		if time.monotonic() - _ratate.get(n, -REINCEARCA_S) < REINCEARCA_S:
			return ""
		_coada.pop(n, None)
		_coada[n] = (adresa, latime, inaltime, fel)
		while len(_coada) > MAX_COADA:
			_coada.popitem(last=False)
		if _fir is None:
			_fir = threading.Thread(target=_bucla, name="HdsVodPoze")
			_fir.daemon = True
			_fir.start()
	return ""


def uita():
	"""Screen closed: what has not started is no longer fetched."""
	with _lacat:
		_coada.clear()


def semn(adresa):
	"""Public sign of an image (for web page), without address inside."""
	if not adresa:
		return ""
	s = hashlib.sha1(adresa.encode("utf-8", "replace")).hexdigest()[:20]
	with _lacat:
		_semne[s] = adresa
		_semne.move_to_end(s)
		while len(_semne) > MAX_SEMNE:
			_semne.popitem(last=False)
	return s


def adresaSemn(s):
	with _lacat:
		return _semne.get(s or "")


def _memoriePutina():
	try:
		with open("/proc/meminfo") as f:
			for rand in f:
				if rand.startswith("MemTotal:"):
					return int(rand.split()[1]) * 1024 < PRAG_MEMORIE
	except (IOError, OSError, ValueError, IndexError):
		pass
	return False


def _locTmp():
	return {"dosar": DOSAR, "max": MAX_CACHE_MEMORIE_PUTINA if _memoriePutina() else MAX_CACHE, "fisiere": MAX_FISIERE,
		"disc": False, "preferred": _preferat}


def _montat(cale):
	return os.path.ismount(cale)


def _alegeLoc():
	"""Use the storage chosen by the user first (prefera), then the configured disk, then an attached USB disk,
	never an empty mount point."""
	import tempfile
	locuri = [(_preferat, _preferat + "/.hds-vod-poze")] if _preferat else []
	locuri += [(MONTARE, DOSAR_DISC), ("/media/usb", "/media/usb/hdsatelit/cache/vod")]
	for root, folder in locuri:
		try:
			mount = os.path.realpath(root)
			if mount == "/" or not _montat(mount):
				continue
			if os.path.commonpath((mount, os.path.realpath(folder))) != mount:
				continue
			os.makedirs(folder, exist_ok=True)
			with tempfile.TemporaryFile(dir=folder) as probe:
				probe.write(b"1")
			return {"dosar": folder, "extern": folder, "montare": mount, "max": MAX_CACHE_DISC,
				"fisiere": MAX_FISIERE_DISC, "disc": True, "preferred": _preferat, "liber": shutil.disk_usage(folder).free}
		except (OSError, ValueError):
			continue
	return _locTmp()


def _citesteIndex(loc):
	"""name -> [time, size] for everything in the chosen folder (once, on image thread)."""
	index = {}
	dosare = [loc["dosar"]]
	if loc["disc"]:
		try:
			dosare = [e.path for e in os.scandir(loc["dosar"]) if len(e.name) == 2 and e.is_dir(follow_symlinks=False)]
		except OSError:
			dosare = []
	for d in dosare:
		try:
			for f in os.scandir(d):
				if f.name.endswith(".jpg") and f.is_file(follow_symlinks=False):
					st = f.stat(follow_symlinks=False)
					if st.st_size > 0:              # an empty image (half-written, without fsync) is fetched again
						index[f.name[:-4]] = [st.st_mtime, st.st_size]
		except OSError:
			pass
	return index


def _schimbaLoc(loc):
	global _loc, _index, _generatie
	index = _citesteIndex(loc)
	_index, _total[0], _loc = index, sum(m for _o, m in index.values()), loc
	_generatie += 1
	if _total[0] > loc["max"] or len(_index) > loc["fisiere"]:
		_curataIndex()
	return loc


def _pregateste(forteaza=False):
	"""On image thread: location and its index, when not yet present (or location changed, or stick removed)."""
	if not forteaza and _locBun(_loc):
		if not _loc.get("verifica"):
			return _loc
		if _loc["disc"] and _montat(_loc.get("montare", os.path.realpath(_preferat or MONTARE))) and os.path.isdir(_loc["dosar"]):
			# stick is still there: only that image was corrupted (cere() fetches it again), index remains
			_loc.pop("verifica", None)
			return _loc
	loc = _alegeLoc()
	if loc["disc"]:
		index = _citesteIndex(loc)
		total = sum(m for _o, m in index.values())
		# one quarter of free space (including what we already hold), but not below MIN_CACHE_DISC: an almost full stick remains the user's
		loc["max"] = min(MAX_CACHE_DISC, (loc.pop("liber") + total) // 4)
		if loc["max"] >= MIN_CACHE_DISC:
			return _schimbaLoc(loc)
		loc = _locTmp()
	return _schimbaLoc(loc)


def _bucla():
	global _fir, _generatie
	while True:
		with _lacat:
			if not _coada:
				_fir = None
				return
			n, (adresa, latime, inaltime, fel) = _coada.popitem(last=True)
		try:
			_pregateste()
			if not cale(adresa, latime, inaltime, fel):
				_faInCache(adresa, latime, inaltime, fel, n)
				_generatie += 1
		except Exception as e:
			with _lacat:
				_ratate[n] = time.monotonic()
				if len(_ratate) > 2000:
					_ratate.clear()
			print("[HdsVodPoze] %s: %s" % (fel, type(e).__name__))


# Movies on disk (Components/HdsVodDisc): an image next to the movie ('/media/hdd/movie/x.jpg') or a frame from the movie
# ('frame:/media/hdd/movie/x.mkv', extracted with ffmpeg on image thread, only for what is visible).
LOCALE = ("/media/", "/hdd/", "/tmp/hds-vod-")


def _local(cale):
	return cale.startswith(LOCALE) and "/../" not in cale and os.path.isfile(cale)


def _citeste(adresa):
	if adresa.startswith("cadru:"):
		from Components import HdsVodDisc
		cale = adresa[6:].split("#", 1)[0]
		if not _local(cale):
			raise ValueError("cale")
		return HdsVodDisc.cadru(cale)
	if adresa.startswith("/"):
		if not _local(adresa) or os.path.getsize(adresa) > MAX_OCTETI:
			raise ValueError("cale")
		with open(adresa, "rb") as f:
			return f.read(MAX_OCTETI)
	from Components import HdsIptvClient as C
	inceput = time.monotonic()
	with C.deschide(adresa, termen=TERMEN_S) as r:
		lung = r.headers.get("Content-Length")
		if lung and lung.isdigit() and int(lung) > MAX_OCTETI:
			raise ValueError("marime")
		bucati, n = [], 0
		citire = getattr(r, "read1", r.read)
		while True:
			b = citire(65536)
			if not b:
				return b"".join(bucati)
			n += len(b)
			if n > MAX_OCTETI or time.monotonic() - inceput > 2 * TERMEN_S:
				raise ValueError("marime")
			bucati.append(b)


def micsoreaza(date, latime, inaltime, fel):
	"""Image bytes -> JPEG at width x height (cropped at center, no black bars); background darkened towards left and bottom."""
	from PIL import Image
	Image.MAX_IMAGE_PIXELS = 40 * 1000 * 1000
	img = Image.open(io.BytesIO(date))
	if img.format == "JPEG":
		img.draft("RGB", (latime, inaltime))
	img = img.convert("RGB")
	l, h = img.size
	scara = max(float(latime) / l, float(inaltime) / h)
	nl, nh = max(latime, int(l * scara + 0.5)), max(inaltime, int(h * scara + 0.5))
	img = img.resize((nl, nh), Image.BILINEAR)
	x, y = (nl - latime) // 2, (nh - inaltime) // 4 if fel in MASTI else (nh - inaltime) // 2
	img = img.crop((x, y, x + latime, y + inaltime))
	if fel in MASTI:
		img = _intuneca(img, MASTI[fel])
	iesire = io.BytesIO()
	img.save(iesire, "JPEG", quality=CALITATE, optimize=False)
	return iesire.getvalue()


def intunecare(fx, fy, masca=None):
	"""How much background is placed over the image at point (fx, fy), as part of width and height (0..1): the greater of darkening
	towards left (decreases linearly to X1, then to right edge) and towards bottom (increases linearly from Y0 to Y1)."""
	stanga, la_x1, dreapta, x1, y0, y1, jos = masca or MASTI["fundal"]
	a = stanga - (stanga - la_x1) * fx / x1 if fx <= x1 else la_x1 - (la_x1 - dreapta) * (fx - x1) / (1.0 - x1)
	b = 0.0 if fy <= y0 else min(jos, jos * (fy - y0) / (y1 - y0))
	return min(1.0, max(a, b))


def _intuneca(img, masca=None):
	"""Theme background (#0B1020) over image after darken(), so title, description, and poster rows are readable regardless of
	image brightness."""
	from PIL import Image
	l, h = img.size
	ml, mh = 64, 36             # small mask, then enlarged: on receiver a loop on every pixel would take a second
	m = Image.new("L", (ml, mh), 0)
	px = m.load()
	for xx in range(ml):
		for yy in range(mh):
			px[xx, yy] = int(255 * intunecare(xx / (ml - 1.0), yy / (mh - 1.0), masca) + 0.5)
	m = m.resize((l, h), Image.BILINEAR)
	fond = Image.new("RGB", (l, h), (0x0B, 0x10, 0x20))
	return Image.composite(fond, img, m)


def _fa(adresa, latime, inaltime, fel, tinta):
	date = _citeste(marimeTmdb(adresa, latime, fel))
	jpeg = micsoreaza(date, latime, inaltime, fel)
	_scrie(tinta, jpeg)
	return jpeg


def _scrie(tinta, jpeg):
	"""No fsync (on stick it would be a synchronous write for every poster); .tmp + rename, so a truncated image does not keep
	the good name even on vfat."""
	dosar = os.path.dirname(tinta)
	if not os.path.isdir(dosar):
		os.makedirs(dosar, mode=0o700)
	tmp = tinta + ".tmp"
	with open(tmp, "wb") as f:
		f.write(jpeg)
	os.replace(tmp, tinta)


def _faInCache(adresa, latime, inaltime, fel, n):
	"""Image in chosen location; if stick no longer accepts (removed, full, read-only), location switches to /tmp and image is written there."""
	loc = _loc
	jpeg = micsoreaza(_citeste(marimeTmdb(adresa, latime, fel)), latime, inaltime, fel)
	try:
		# The storage of this place (chosen by the user, configured disk or USB) must still be mounted.
		if loc["disc"] and not _montat(loc.get("montare") or loc.get("preferred") or os.path.realpath(MONTARE)):
			raise OSError("storage disconnected")
		_scrie(_caleFisier(loc, n), jpeg)
	except (IOError, OSError):
		if not loc["disc"]:
			raise
		print("[HdsVodPoze] stickul nu mai primeste posterele: trec pe /tmp")
		loc = _schimbaLoc(_locTmp())
		_scrie(_caleFisier(loc, n), jpeg)
	vechi = _index.get(n)
	_index[n] = [time.time(), len(jpeg)]
	_total[0] += len(jpeg) - (vechi[1] if vechi else 0)
	if _total[0] > loc["max"] or len(_index) > loc["fisiere"]:
		_curataIndex()


def _curataIndex():
	"""Oldest until below 90% of ceiling (files and bytes), by memory index: without reading the whole folder."""
	loc = _loc
	if loc is None:
		return
	tinta_octeti, tinta_fisiere = loc["max"] * 9 // 10, loc["fisiere"] * 9 // 10
	for nume, (_ora, marime) in sorted(_index.items(), key=lambda x: x[1][0]):
		if _total[0] <= tinta_octeti and len(_index) <= tinta_fisiere:
			break
		try:
			os.unlink(_caleFisier(loc, nume))
		except OSError:
			pass
		_index.pop(nume, None)
		_total[0] -= marime


def _curata():
	"""Full cleanup of /tmp folder, by number of files and bytes (new ones remain); index is rebuilt."""
	try:
		fisiere = []
		for f in os.scandir(DOSAR):
			if f.is_file(follow_symlinks=False) and f.name.endswith(".jpg"):
				st = f.stat(follow_symlinks=False)
				fisiere.append((st.st_mtime, st.st_size, f.path))
	except OSError:
		return
	fisiere.sort(reverse=True)
	total = 0
	for i, (_ora, marime, p) in enumerate(fisiere):
		total += marime
		if i >= MAX_FISIERE or total > MAX_CACHE:
			try:
				os.unlink(p)
			except OSError:
				pass
	if _locBun(_loc) and not _loc["disc"]:
		_schimbaLoc(_loc)
