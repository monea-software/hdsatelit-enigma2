# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIptvFullHd: 4K internet channels on receivers that play at most 1080p (ZGEMMA H8.2H Plus, Vu+ Solo SE, Zero...).
# Three pieces, with nothing from enigma2 (PC tests use them as is):
# - placaFullHd(): the receiver plays at most 1080p. The sign: driver video modes (/proc/stb/video/videomode_choices) have
#   1080 and lack 2160. Vu+ Duo 4K Lite is removed: its driver list is wrong (Components/HdsPlacaVuplus.py). No file (emulator,
#   a broken state): no, so the behavior remains that of 4K receivers.
# - filtreazaVariante(): main HLS list without variants larger than 1920x1080 (and without their I-frames). If all are larger, the
#   smallest one remains; variants without RESOLUTION remain. The relay (Components/HdsIptvAdrese._listaHls) requests it only on placaFullHd.
# - perecheHd(): same provider channel without 4K in the name, from the same group (WARNER BROS 1 4k -> WARNER BROS 1, MBC 2 4K
#   -> MBC 2 HD), the best by quality in the name: FHD/1080 before HD/720, then without sign; SD/576/480 never. Names with other words
#   (MBC 2 USA, Jawwy MBC 2 HD, MBC 2 -6 HOUR) are not the same channel.
# - alegere(): what the relay (Components/HdsIptvAdrese.inlocuireFullHd) does with a requested channel on a Full HD receiver: brings the pair instead
#   of the 4K channel (reference, list and guide remain of the chosen channel; the on-screen window briefly says what started), or says that a
#   measured 4K channel has no pair (the message comes quickly, not after 30 s of waiting). A channel measured below 4K ("actually 1080p")
#   runs as is.

import os
import re
import unicodedata

LATIME_MAX = 1920
INALTIME_MAX = 1080
LATIME_4K = 3200         # As in Components/HdsIptv4K.py: 3840x1600 (wide film) is also 4K.
FISIER_MODURI = "proc/stb/video/videomode_choices"
FISIERE_VUMODEL = ("proc/stb/info/vumodel",)
VU_LISTA_GRESITA = ("vuduo4klite", "duo4klite")

_4K = re.compile(r"(?<![a-z0-9])(?:4k|8k|uhd|ultra\s?hd|2160[pi]?|3840[pi]?)(?![a-z0-9])")
_FHD = re.compile(r"(?<![a-z0-9])(?:fhd|full\s?hd|1080[pi]?)(?![a-z0-9])")
_HD = re.compile(r"(?<![a-z0-9])(?:hd|720[pi]?)(?![a-z0-9])")
_SD = re.compile(r"(?<![a-z0-9])(?:sd|576[pi]?|480[pi]?)(?![a-z0-9])")
# Quality and format signs removed from the name so that the channel itself remains.
_CALITATE = re.compile(r"(?<![a-z0-9])(?:4k|8k|uhd|ultra\s?hd|2160[pi]?|3840[pi]?|fhd|full\s?hd|hd|sd|1080[pi]?|720[pi]?|576[pi]?|"
	r"480[pi]?|hevc|h\.?26[45]|hdr(?:10)?\+?|dolby\s?vision|dv|\d{2,3}\s?fps)(?![a-z0-9])")
_SEMNE = re.compile(r"[^a-z0-9|+]+")      # + Remains: V Sport+ is not V Sport, Channel 4 +1 is not Channel 4.

_cache = {}


def _cale(radacina, rel):
	return os.path.join(radacina or os.environ.get("HDS_PAZA_RADACINA") or "/", rel)


def _citeste(cale, maxim=4096):
	try:
		with open(cale, "rb") as f:
			return f.read(maxim).decode("ascii", "replace").strip().lower()
	except (IOError, OSError, ValueError):
		return ""


def placaFullHd(radacina=None):
	"""True when the receiver plays at most 1080p (see file header). Read once."""
	cheie = radacina or ""
	if cheie not in _cache:
		moduri = _citeste(_cale(radacina, FISIER_MODURI)).split()
		vu = " ".join(_citeste(_cale(radacina, f), 64) for f in FISIERE_VUMODEL)
		_cache[cheie] = bool(moduri) and any(m.startswith("1080") for m in moduri) and not any("2160" in m for m in moduri) \
			and vu.strip() not in VU_LISTA_GRESITA
	return _cache[cheie]


def uita():
	"""Forget read values (only for PC tests)."""
	_cache.clear()


# ------------------------------------------------------------------ HLS variants

_REZ = re.compile(r'RESOLUTION=(\d+)x(\d+)', re.I)


def _rezolutie(rand):
	m = _REZ.search(rand)
	return (int(m.group(1)), int(m.group(2))) if m else None


def _preaMare(rez, latime_max, inaltime_max):
	return rez is not None and (rez[0] > latime_max or rez[1] > inaltime_max)


def filtreazaVariante(text, latime_max=LATIME_MAX, inaltime_max=INALTIME_MAX):
	"""Main HLS list without variants larger than latime_max x inaltime_max (see file header). -> text (same when there is nothing
	to remove or it is not a main list)."""
	if "#EXT-X-STREAM-INF" not in text:
		return text
	randuri = text.splitlines()
	# variants: (row index #EXT-X-STREAM-INF, address index, resolution)
	variante = []
	i = 0
	while i < len(randuri):
		if randuri[i].startswith("#EXT-X-STREAM-INF"):
			j = i + 1
			while j < len(randuri) and (not randuri[j].strip() or randuri[j].startswith("#")):
				j += 1
			variante.append((i, j if j < len(randuri) else None, _rezolutie(randuri[i])))
			i = j + 1
			continue
		i += 1
	mari = [v for v in variante if _preaMare(v[2], latime_max, inaltime_max)]
	if not mari:
		return text
	if len(mari) == len(variante):
		# All are larger: the smallest one remains (better something than an empty list).
		pastrata = min(mari, key=lambda v: v[2][0] * v[2][1])
		mari = [v for v in mari if v is not pastrata]
	scoase = set()
	for a, b, _r in mari:
		scoase.add(a)
		if b is not None:
			scoase.add(b)
	rez = []
	for k, rand in enumerate(randuri):
		if k in scoase:
			continue
		if rand.startswith("#EXT-X-I-FRAME-STREAM-INF") and _preaMare(_rezolutie(rand), latime_max, inaltime_max):
			continue
		rez.append(rand)
	return "\n".join(rez) + ("\n" if text.endswith("\n") else "")


# ------------------------------------------------------------------ same channel in HD

def _ascii(text):
	t = (text or "")[:256]
	if not t.isascii():
		# NFKD turns small signs of some lists (ᴴᴰ, ᵁᴴᴰ, ⁴ᴷ) into their letters.
		t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode("ascii")
	return t.casefold()


def este4K(nume):
	"""The name says 4K, UHD, 2160p..."""
	return bool(_4K.search(_ascii(nume)))


def cheieCanal(nume):
	"""Name without quality signs and without signs: "|AR| WARNER BROS 1 4k" and "|AR| WARNER BROS 1" give the same key."""
	t = _CALITATE.sub(" ", _ascii(nume))
	return _SEMNE.sub("", t)


def calitate(nume):
	"""3 FHD/1080, 2 HD/720, 1 without sign, 0 SD/576/480, -1 4K."""
	t = _ascii(nume)
	if _4K.search(t):
		return -1
	if _FHD.search(t):
		return 3
	if _HD.search(t):
		return 2
	if _SD.search(t):
		return 0
	return 1


def perecheHd(nume, grupa, canale, masurate=None, numai_masurate=False):
	"""Key of the same channel without 4K from the same group, or None. channels: [(key, name, group), ...] (in list order);
	measured: {key: width} from 4K channel search (a measured pair 4K is not good); numai_masurate: only one pair measured under 4K
	(name is not enough: on .129 |AR| WARNER BROS 1 sends all 3840x2160, as |AR| WARNER BROS 1 4k)."""
	if not este4K(nume):
		return None
	baza = cheieCanal(nume)
	if not baza:
		return None
	cea_buna, rang = None, 0
	for c in canale:
		if len(c) < 3 or c[2] != grupa or not c[1]:
			continue
		r = calitate(c[1])
		if r <= rang or cheieCanal(c[1]) != baza:
			continue
		w = (masurate or {}).get(c[0]) or 0
		if w >= LATIME_4K or (numai_masurate and not w):
			continue
		cea_buna, rang = c[0], r
	return cea_buna


def alegere(nume, grupa, canale, latime=None, masurate=None):
	"""What the relay brings for a channel requested on a Full HD receiver. width: the one measured by the 4K channel search (Components/HdsIptv4K.py),
	or None; measured: {key: width} of measured channels and pairs. -> ("pair", key) when the channel is 4K (measured, or with 4K in the name and
	unmeasured) and the provider has the same channel without 4K in the same group, MEASURED below 4K; ("4k", None) when it is measured 4K and has
	no such pair; (None, None) otherwise (requested channel, as before)."""
	if latime and latime < LATIME_4K:
		return None, None      # Measured: actually 1080p or less, runs as is.
	masurat_4k = bool(latime and latime >= LATIME_4K)
	if not masurat_4k and not este4K(nume):
		return None, None
	p = perecheHd(nume, grupa, canale, masurate, numai_masurate=True)
	if p:
		return "pereche", p
	return ("4k", None) if masurat_4k else (None, None)


def perechiDeMasurat(intrari):
	"""For 4K channel search on a Full HD receiver: entries (key, name, group, ...) without 4K in name that can be the pair of a channel
	with 4K in name from the same group (same cheieCanal, not SD). -> their list, in received order, each once."""
	baze = set((x[2], cheieCanal(x[1])) for x in intrari if len(x) > 2 and x[1] and este4K(x[1]))
	rez, vazute = [], set()
	for x in intrari:
		if len(x) < 3 or not x[1] or x[0] in vazute or calitate(x[1]) < 1:
			continue
		if (x[2], cheieCanal(x[1])) in baze:
			vazute.add(x[0])
			rez.append(x)
	return rez
