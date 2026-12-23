# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The small pictures of a movie, shown over the winding bar (Components/HdsDerulare.py), when the home server made them (FLM2112B,
Eduard 21.12.2026 11:23). Nothing is made here and nothing is asked twice: Emby keeps them in one BIF file, read by pieces (the index,
then only the picture that is looked at); Jellyfin 10.9+ in sheets of several pictures. All requests run on one thread that serves
the last place asked; the screen gets paths of JPEG files in /tmp. A server without such pictures: la() always says "" ."""
import io
import json
import os
import struct
import threading

DOSAR = "/tmp/hds-derulare"
LATIME = 320
MAX_POZE = 4000                  # 11 hours at one in 10 s
SEMN_BIF = b"\x89BIF\r\n\x1a\n"


def indexBif(b):
	"""(count, milliseconds between pictures) from the first 64 bytes, or None."""
	if len(b) < 64 or b[:8] != SEMN_BIF:
		return None
	n, ms = struct.unpack("<II", b[12:20])
	return (n, ms or 1000) if 0 < n <= MAX_POZE else None


def randuriBif(b, n, ms):
	"""[(second, offset, length)] from the index that follows the header: n entries and the end one."""
	v = struct.unpack("<%dI" % (2 * (n + 1)), b[:8 * (n + 1)])
	return [(v[2 * i] * ms / 1000.0, v[2 * i + 1], v[2 * i + 3] - v[2 * i + 1]) for i in range(n)]


class Poze(object):
	"""For one movie. `citeste(path, range or None)` -> bytes, runs on the thread of this object."""

	def __init__(self, citeste):
		self._citeste = citeste
		self._lacat = threading.Condition()
		self._cerut = None           # the last second asked
		self._gata = {}              # number of the picture -> path
		self._ora = None             # second -> number of the picture, once the index is known
		self._inchis = False
		self._fir = threading.Thread(target=self._bucla, name="HdsDerularePoze")
		self._fir.daemon = True
		self._fir.start()

	# ---------------------------------------------------- from the screen
	def la(self, secunde):
		"""The path of the picture for this place, "" while it is not here (it is brought, for the last place asked)."""
		with self._lacat:
			if self._ora is not None:
				cale = self._gata.get(self._ora(secunde))
				if cale is not None:
					return cale
			if self._cerut != secunde:
				self._cerut = secunde
				self._lacat.notify()
			return ""

	def inchide(self):
		with self._lacat:
			self._inchis = True
			self._lacat.notify()

	# ---------------------------------------------------- on the thread
	def _pregateste(self):
		"""-> (second -> number, number -> bytes of a JPEG) or None"""
		raise NotImplementedError

	def _bucla(self):
		try:
			d = self._pregateste()
			if not d:
				return
			ora, poza = d
			with self._lacat:
				self._ora = ora
			facute = 0
			while True:
				with self._lacat:
					while self._cerut is None and not self._inchis:
						self._lacat.wait()
					if self._inchis:
						break
					k, self._cerut = ora(self._cerut), None
					if k in self._gata:
						continue
				b = poza(k)
				if not os.path.isdir(DOSAR):
					os.makedirs(DOSAR)
				cale = os.path.join(DOSAR, "%x-%d.jpg" % (id(self), k)) if b else ""
				if b:
					with open(cale + ".tmp", "wb") as f:
						f.write(b)
					os.rename(cale + ".tmp", cale)
				with self._lacat:
					self._gata[k] = cale
				facute += 1
		except Exception as e:
			print("[HdsDerularePoze] %s" % type(e).__name__)
		finally:
			with self._lacat:
				self._ora, gata, self._gata = None, self._gata, {}
			for cale in gata.values():
				try:
					if cale:
						os.unlink(cale)
				except OSError:
					pass


class PozeEmby(Poze):
	def __init__(self, citeste, cale):
		self._cale = cale
		Poze.__init__(self, citeste)

	def _pregateste(self):
		cap = indexBif(self._citeste(self._cale, (0, 63)))
		if cap is None:
			return None
		n, ms = cap
		randuri = randuriBif(self._citeste(self._cale, (64, 64 + 8 * (n + 1) - 1)), n, ms)

		def ora(s):
			k = max(0, min(n - 1, int(s * 1000 // ms)))
			while k and randuri[k][0] > s:
				k -= 1
			return k

		def poza(k):
			_s, de_la, lungime = randuri[k]
			return self._citeste(self._cale, (de_la, de_la + lungime - 1)) if 0 < lungime < 1024 * 1024 else b""
		return ora, poza


class PozeJellyfin(Poze):
	"""`trickplay`: () -> the "Trickplay" of the title: {media source: {"320": {Width, Height, TileWidth, TileHeight, ThumbnailCount, Interval}}}"""

	def __init__(self, citeste, trickplay, iid):
		self._trickplay, self._iid = trickplay, iid
		self._foaie = (None, None)
		Poze.__init__(self, citeste)

	def _pregateste(self):
		t = self._trickplay() or {}
		msid = self._iid if self._iid in t else next(iter(t), None)
		marimi = t.get(msid) or {}
		if not marimi:
			return None
		lat = min(marimi, key=lambda x: abs(int(x) - LATIME))
		d = marimi[lat]
		n, coloane, randuri, pas = int(d["ThumbnailCount"]), int(d["TileWidth"]), int(d["TileHeight"]), max(1, int(d["Interval"]))
		if n <= 0:
			return None

		def poza(k):
			from PIL import Image
			foaie = k // (coloane * randuri)
			if self._foaie[0] != foaie:
				b = self._citeste("/Videos/%s/Trickplay/%s/%d.jpg?MediaSourceId=%s" % (self._iid, lat, foaie, msid), None)
				self._foaie = (foaie, Image.open(io.BytesIO(b)).convert("RGB"))
			i = k % (coloane * randuri)
			l, h = int(d["Width"]), int(d["Height"])
			x, y = i % coloane * l, i // coloane * h
			o = io.BytesIO()
			self._foaie[1].crop((x, y, x + l, y + h)).save(o, "JPEG", quality=85)
			return o.getvalue()
		return (lambda s: max(0, min(n - 1, int(s * 1000 // pas)))), poza


def pentruServer(src, cheie):
	"""Poze for a title of an Emby or Jellyfin server (Components/HdsVodServere.SursaServer)."""
	iid = cheie[1:]

	def citeste(cale, bucata):
		antete = src.anteteFlux(cheie)
		if bucata:
			antete["Range"] = "bytes=%d-%d" % bucata
		cod, date = src._cerere("GET", src.adresa + cale, antete, None)
		if cod == 200 and bucata:
			return date[bucata[0]:bucata[1] + 1]
		return date if cod in (200, 206) else b""
	if src.fel == "jellyfin":
		def trickplay():
			b = citeste("/Items/%s?%s" % (iid, src._q(userId=src.s.get("uid", ""), Fields="Trickplay")), None)
			return json.loads(b.decode("utf-8")).get("Trickplay") if b else None
		return PozeJellyfin(citeste, trickplay, iid)
	return PozeEmby(citeste, "/Videos/%s/index.bif?%s" % (iid, src._q(Width=LATIME, MediaSourceId=src.sursaRedata(cheie))))
