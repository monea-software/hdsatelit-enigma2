# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# osd_strat.py: receiver graphic layer (menus, info bar, subtitles, guide, everything enigma2 draws on screen)
# for the browser, as a separate layer, with transparency, over the live image (GET /api/tv-osd, tv_web.py).
#
# SOURCE: /dev/fb0 (hifb), read-only. Size from /sys/class/graphics/fb0 (mode, stride, bits_per_pixel) and displayed
# page from pan (enigma2 can have two pages, gFBDC::flip). Pixels: 32 bits, bytes B, G, R, A; alpha 0 where the
# channel image is visible. The image Python lacks mmap, so reading is done with os.pread, row by row.
#
# COST (measured on Amiko Viper 4K V20, with main menu open, processor time): reading
#   entire page (8 MB) 57-81 ms; crc32 on 8 MB 32 ms; one row from 8 (135 rows) + crc32 11 ms; deflate BGRA
#   960x540 29 ms (44 KB), 1920x1080 110 ms (134 KB); changing colors BGRA->RGBA for PNG would cost another 39 ms
#   at 960x540 and 154 ms at 1920x1080, which is why the browser receives raw BGRA (gzip compressed) and draws
#   it itself on a canvas. `grab -o -p` (capture tool) costs 1,1 s per frame, `-r 960` 0,45 s. Again
#   on 0.3.40 (entire encoding, median from 5): 960x540 129 ms (read 36, crc 19, one pixel out of
#   two + deflate 76; 43 KB), 1920x1080 248 ms (read 64, crc 35, deflate 143; 132 KB). zlib Z_RLE and Z_HUFFMAN_ONLY
#   are slower and larger; reading in one chunk only saves ~7 ms.
#
# SIZE: page requests layer at the width it displays (box width x devicePixelRatio). Over half the framebuffer
# width, the full width is sent (step 1, 1920x1080 on test receiver), and the browser shrinks it itself, with smoothing: text
# remains as clear as on TV. Step 2 (one pixel out of two) only for small screens (at most 960 pixels on test
# receiver), where 1920 would not be visible. Multiple clients: highest width requested in the last PAS_MARE_S seconds, for
# all (a single frame verified and encoded, so processor usage does not double). With the budget below, an animation
# (list scrolled with a key at 0,4 s, measured 12 s) takes ~21-22% of a core at 960 and 1920; at 1920 there are
# ~0,7 new frames per second compared to ~1,0 at 960. With the list open and stationary, checks take 5% (960)
# and 8% (1920) of a core.
#
# "CHANGED" FLAG: sent rows (all at step 1; one out of two at step 2) are divided into FAZE groups (row i
# enters phase i % FAZE). A check reads a single phase (one row out of 8 of those sent) and compares its crc32
# with the one from the last encoding; phases rotate. Any change higher than FAZE rows is seen at the first
# check, a smaller one in at most FAZE checks. Only upon a change are all rows read and the frame encoded.
#
# PROCESSOR: one check at most once every INTERVAL_MIN_S, regardless of how many clients request. After an E second
# encoding, the next check comes after at least FACTOR_BUGET * E: when something moves without stopping (an animation),
# encoding takes at most 1 / (1 + FACTOR_BUGET) of a core. Work runs on a separate thread (tv_web), not the enigma2 thread; os.pread,
# zlib.crc32 and compression release the GIL.
#
# IMAGE WINDOW: some screens shrink the channel image into a window (skin channel lists, with render="Pig"; HbbTV).
# lib/gui/evideo.cpp writes it to /proc/stb/vmpeg/0/dst_left|top|width|height (hex, in 720x576 coordinates; 0 0 0 0 = full
# screen). The layer response carries it to the page (x-hds-video header, percentage of screen), and player.js places
# the browser image in the same spot, under the layer. Reading costs 0,18 ms (4 nodes with os.read, measured on Amiko Viper
# 4K V20). When the window has changed, the layer is checked at the next request without waiting for INTERVAL_MIN_S
# or the encoding budget: the screen that shrunk the image has also drawn itself.
#
# The file imports nothing from enigma2: PC tests provide a fake framebuffer (a file or a class).

import array
import binascii
import os
import threading
import time
import zlib


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself if it doesn't exist (PC probes)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text

FAZE = 8
INTERVAL_MIN_S = 0.25
FACTOR_BUGET = 3.0
NIVEL_ZLIB = 1
LATIME_IMPLICITA = 960
PAS_MARE_S = 10.0            # after a full-width request, all clients receive full width for that many seconds
CALE_FB = "/dev/fb0"
CALE_SYS = "/sys/class/graphics/fb0"
CALE_VMPEG = "/proc/stb/vmpeg/0"


def _citesteText(cale):
	try:
		with open(cale, encoding="utf-8") as f:
			return f.read(128).strip()
	except (IOError, OSError):
		return ""


def geometrieDinSys(cale_sys=CALE_SYS):
	"""(width, height, stride, bits, y_pagina) from /sys, or None. `mode` shows as 'U:1920x1080p-0'."""
	mod = _citesteText(os.path.join(cale_sys, "mode"))
	l = h = 0
	try:
		parte = mod.split(":", 1)[-1]
		l_text, rest = parte.split("x", 1)
		h_text = ""
		for c in rest:
			if not c.isdigit():
				break
			h_text += c
		l, h = int(l_text), int(h_text)
	except (ValueError, IndexError):
		l = h = 0
	if l <= 0 or h <= 0:
		virt = _citesteText(os.path.join(cale_sys, "virtual_size"))
		try:
			l, hv = [int(x) for x in virt.split(",")[:2]]
			h = hv // 2 if hv >= 2 * 576 else hv
		except (ValueError, IndexError):
			return None
	try:
		stride = int(_citesteText(os.path.join(cale_sys, "stride")) or "0")
		biti = int(_citesteText(os.path.join(cale_sys, "bits_per_pixel")) or "0")
	except ValueError:
		return None
	y = 0
	pan = _citesteText(os.path.join(cale_sys, "pan"))
	try:
		y = int(pan.split(",")[1])
	except (ValueError, IndexError):
		y = 0
	if l <= 0 or h <= 0 or stride < l * 4:
		return None
	return (l, h, stride, biti, y)


def fereastraDin720(x, y, l, h):
	"""(x, y, w, h) from 720x576 (dst_*) -> (x, y, w, h) in screen percentages, with two decimals; full screen (0 0 0
	0, a zero width or height) = (0, 0, 100, 100). The rectangle is clipped to the screen edges."""
	if l <= 0 or h <= 0:
		return (0.0, 0.0, 100.0, 100.0)
	x0 = min(max(x, 0), 720)
	y0 = min(max(y, 0), 576)
	x1 = min(x0 + l, 720)
	y1 = min(y0 + h, 576)
	if x1 <= x0 or y1 <= y0:
		return (0.0, 0.0, 100.0, 100.0)
	return (round(x0 * 100.0 / 720, 2), round(y0 * 100.0 / 576, 2), round((x1 - x0) * 100.0 / 720, 2),
		round((y1 - y0) * 100.0 / 576, 2))


def fereastraVideo(cale=CALE_VMPEG):
	"""Image window on the TV (decoder 0), in percentages (fereastraDin720), or None when nodes are missing (PC, emulator,
	other driver). An empty node or one that is not a hex number = 0 (full screen)."""
	v = []
	for nume in ("dst_left", "dst_top", "dst_width", "dst_height"):
		try:
			fd = os.open(os.path.join(cale, nume), os.O_RDONLY)
		except OSError:
			return None
		try:
			text = os.read(fd, 32)
		except OSError:
			text = b""
		finally:
			os.close(fd)
		try:
			v.append(int(text.strip() or b"0", 16))
		except ValueError:
			v.append(0)
	return fereastraDin720(*v)


def textFereastra(f):
	"""x-hds-video header text: "x,y,w,h" in percentages, without trailing zeros ("61.25,13.37,33.33,33.33",
	full screen "0,0,100,100")."""
	return ",".join(("%.2f" % n).rstrip("0").rstrip(".") for n in f)


def _adauga(semn, crc_rand):
	"""Sign of a phase: crc32 over the row crc32s, in order (each row passes through crc32 only once, both
	at verification and at encoding)."""
	return zlib.crc32(crc_rand.to_bytes(4, "little"), semn)


class Framebuffer(object):
	"""Reading /dev/fb0 opened read-only. Tests provide a different path and geometry."""

	def __init__(self, cale=CALE_FB, cale_sys=CALE_SYS, geometrie=None):
		self._cale = cale
		self._cale_sys = cale_sys
		self._geometrie = geometrie
		self._fd = None

	def geometrie(self):
		if self._geometrie is not None:
			return self._geometrie()
		return geometrieDinSys(self._cale_sys)

	def rand(self, y_abs, stride, octeti):
		if self._fd is None:
			self._fd = os.open(self._cale, os.O_RDONLY)
		return os.pread(self._fd, octeti, y_abs * stride)

	def pagina(self):
		"""First row of the page shown now (osd_flux.py), or None."""
		try:
			return int(_citesteText(os.path.join(self._cale_sys, "pan")).split(",")[1])
		except (ValueError, IndexError):
			return None

	def inchide(self):
		fd, self._fd = self._fd, None
		if fd is not None:
			try:
				os.close(fd)
			except OSError:
				pass


class _Stare(object):
	"""What the layer knows for a step (1 = full width, 2 = half)."""

	def __init__(self):
		self.epoca = None
		self.cheie = None            # (w, h, stride, y_pagina): different key = frame is read again
		self.crc = [None] * FAZE     # crc32 of each phase at the last encoding
		self.faza = 0
		self.gen = 0
		self.date = None             # compressed frame (gzip)
		self.marime = (0, 0)
		self.gol = True              # the whole frame is transparent
		self.urmatoarea = 0.0        # no verification before this moment (monotonic clock)
		self.ultima_codare_s = 0.0
		self.grabit = False          # image window changed: verification does not wait for `urmatoarea`


class Strat(object):
	"""Layer frames, requested from separate route threads. A single lock: one verification at a time."""

	def __init__(self, fb=None, ceas=time.monotonic, semn=None, fereastra=None):
		self.fb = fb or Framebuffer()
		self._fereastra = fereastra or fereastraVideo
		self._fereastra_vazuta = None
		self._mare_pana = 0.0            # until then (monotonic clock) everyone receives full width (pasPentru)
		self._ceas = ceas
		self._semn = semn or binascii.hexlify(os.urandom(4)).decode("ascii")
		self._lacat = threading.Lock()
		self._stari = {}
		self.verificari = 0
		self.codari = 0

	def fereastra(self):
		"""Current image window (percentages) or None. When it differs from the one in the previous request, each step
		is verified at this request (hurriedly), not after INTERVAL_MIN_S: the channel list opened or closed, so the
		layer also changed. On thread enigma2; just an assignment, no lock."""
		try:
			f = self._fereastra()
		except Exception:
			f = None
		if f != self._fereastra_vazuta:
			self._fereastra_vazuta = f
			for st in list(self._stari.values()):
				st.grabit = True
		return f

	@staticmethod
	def pas(latime_ceruta, latime_fb):
		"""1 or 2: half width only when the client shows the layer on at most half of its width (and the layer is
		large); otherwise full width, which the browser shrinks with smoothing (text remains clear)."""
		try:
			latime_ceruta = int(latime_ceruta)
		except (TypeError, ValueError):
			latime_ceruta = LATIME_IMPLICITA
		if latime_fb >= 1280 and latime_ceruta * 2 <= latime_fb:
			return 2
		return 1

	def pasPentru(self, latime_ceruta, latime_fb):
		"""Step sent to this client: step(), but after a full-width request everyone receives full width for another
		PAS_MARE_S seconds (the largest width recently requested): a single frame is verified and encoded."""
		p = self.pas(latime_ceruta, latime_fb)
		acum = self._ceas()
		if p == 1:
			self._mare_pana = acum + PAS_MARE_S
		elif acum < self._mare_pana:
			p = 1
		return p

	def etag(self, pas, st):
		return '"%s-%d-%d-%d"' % (self._semn, pas, st.epoca, st.gen)

	def dinMemorie(self, latime_ceruta, etag_client=None, latime_fb=None):
		"""On thread enigma2, without reading anything: ready-made response if it is not time for a verification (or if another
		verification is in progress and a frame exists), otherwise None (then frame() is called on a thread)."""
		epoca = 0  # no barrier of screens with secrets, a single epoch
		if latime_fb is None:
			g = self.fb.geometrie()
			if g is None:
				return None
			latime_fb = g[0]
		p = self.pasPentru(latime_ceruta, latime_fb)
		st = self._stari.get(p)
		if st is not None and st.epoca != epoca:
			self._stari.pop(p, None)
			return None
		if st is None or st.date is None:
			return None
		if (self._ceas() < st.urmatoarea and not st.grabit) or self._lacat.locked():
			return self._raspuns(p, st, etag_client)
		return None

	def cadru(self, latime_ceruta, etag_client=None):
		"""On a separate thread: verify (and encode upon change) then provide the response. -> dict with 'code' (200, 304, 403, 503),
		'etag', 'data', 'size', 'empty'."""
		with self._lacat:
			epoca = 0
			g = self.fb.geometrie()
			if g is None:
				return {"cod": 503, "mesaj": _t("Stratul grafic nu se poate citi pe acest receptor.")}
			l, h, stride, biti, y0 = g
			if biti != 32:
				return {"cod": 503, "mesaj": _t("Stratul grafic nu are 32 de biti pe pixel (%d).") % biti}
			p = self.pasPentru(latime_ceruta, l)
			st = self._stari.get(p)
			if st is None or st.epoca != epoca:
				st = _Stare()
				st.epoca = epoca
				self._stari[p] = st
			acum = self._ceas()
			if st.date is None or acum >= st.urmatoarea or st.grabit:
				st.grabit = False
				self._verifica(st, p, g, acum)
			return self._raspuns(p, st, etag_client)

	def _raspuns(self, p, st, etag_client):
		e = self.etag(p, st)
		if etag_client and etag_client.strip() == e:
			return {"cod": 304, "etag": e}
		return {"cod": 200, "etag": e, "date": st.date, "marime": st.marime, "gol": st.gol}

	# ------------------------------------------------------------ reading
	@staticmethod
	def _randuri(h, p):
		return list(range(0, h, p))

	def _crcFaza(self, g, p, k):
		l, h, stride, _b, y0 = g
		octeti = l * 4
		c = 0
		ys = self._randuri(h, p)
		for i in range(k, len(ys), FAZE):
			c = _adauga(c, zlib.crc32(self.fb.rand(y0 + ys[i], stride, octeti)))
		return c

	def _verifica(self, st, p, g, acum):
		self.verificari += 1
		l, h, stride, _b, y0 = g
		cheie = (l, h, stride, y0)
		if st.date is not None and st.cheie == cheie:
			k = st.faza
			st.faza = (k + 1) % FAZE
			if self._crcFaza(g, p, k) == st.crc[k]:
				st.urmatoarea = acum + INTERVAL_MIN_S
				return
		inceput = self._ceas()
		self._codeaza(st, p, g)
		st.cheie = cheie
		durata = max(0.0, self._ceas() - inceput)
		st.ultima_codare_s = durata
		st.urmatoarea = self._ceas() + max(INTERVAL_MIN_S, FACTOR_BUGET * durata)

	def _codeaza(self, st, p, g):
		l, h, stride, _b, y0 = g
		octeti = l * 4
		ys = self._randuri(h, p)
		crc = [0] * FAZE
		bucati = []
		crc_gol = zlib.crc32(bytes(octeti))
		goale = 0
		for i, y in enumerate(ys):
			r = self.fb.rand(y0 + y, stride, octeti)
			if len(r) < octeti:
				r = r + bytes(octeti - len(r))
			c = zlib.crc32(r)
			if c == crc_gol:
				goale += 1
			crc[i % FAZE] = _adauga(crc[i % FAZE], c)
			bucati.append(r)
		if st.date is not None and crc == st.crc and st.marime == (len(range(0, l, p)), len(ys)):
			return  # change was only in columns that are not sent: same frame
		self.codari += 1
		brut = b"".join(bucati)
		latime = l
		if p > 1:
			# a pixel from p horizontally: array is the fastest path without numpy (measured: 31 ms vs 50 ms with
			# memoryview on rows, at 960x540)
			px = array.array("I")
			px.frombytes(brut)
			brut = px[::p].tobytes()
			latime = len(range(0, l, p))
		# all rows empty (zero, as enigma2 cleans): nothing drawn, the browser just clears the layer
		st.gol = goale == len(ys)
		c = zlib.compressobj(NIVEL_ZLIB, zlib.DEFLATED, 31)
		st.date = c.compress(brut) + c.flush()
		st.marime = (latime, len(ys))
		st.crc = crc
		st.gen += 1


_STRAT = []


def strat():
	if not _STRAT:
		_STRAT.append(Strat())
	return _STRAT[0]
