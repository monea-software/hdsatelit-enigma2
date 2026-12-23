# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRadioDesen.py: radio screen visualizers, drawn with eCanvas (Sources/CanvasSource + Renderer/Canvas).
#
# Data comes only from the analyzer (Components/HdsRadioAnaliza.py): the level of each subband of fs/64 from the station
# frames, on any audio format (MPEG scale factors or the lib/dvb/hdsspectru.cpp kernel), therefore the station's
# true audio. Where there is no data, nothing moving is drawn.
#
# From subbands to bars: the left bars take one subband each (750 Hz to 48 kHz), the right ones aggregate several,
# with increasing widths (grupe()). There are no more bars than subbands with data: a stream with 8 subbands
# (low bitrate) has at most 8 bars, wider.
#
# The drawing is incremental: the canvas (eCanvas's pixmap) keeps what was drawn, and at each frame only the fills that
# change something are sent: the part by which each bar grew or shrank, the old peak erased and the new one drawn.
# At most a few fills per bar, without clearing the entire area. The color of a row depends only on its height
# (three zones), so the added pieces match what was there. Large fills and copies are handled by the 2D board when
# acceleration is on, otherwise the CPU: the reserve belongs to the drawing layer, not this file. The
# circle uses smooth lines from the kernel (drawLine, drawRing) and is erased in its square at each frame.
#
# The file imports nothing from enigma2 on load (PC tests).

import math

# radio window background; same as backgroundColor from the skin's HdsEcranRadio block.
FUNDAL = 0x0A0F1A
FUNDAL_ODIHNA = 0x0A0F1A

# 0 dB = full signal; below DB_JOS the bar is empty. 27 steps of 2 dB of scale factors.
DB_JOS = -54.0
# left / right level: 20 dB scale of level indicators. Measured on MP2 encoded music (40 s, 3-frame windows as on screen):
# peak is between -14 dB (5% of time lower) and -2 dB (5% higher), so the indicator runs between 0.3 and 0.9; on the
# 54 dB scale of the bars it would have always stayed between 0.75 and 0.96.
DB_NIVEL_JOS = -20.0
# minimum color contrast of bars against background (graphic elements: 3:1).
CONTRAST_BARE = 3.0
ZONA_MIJLOC = 0.62
ZONA_SUS = 0.86
CADERE = 1.5                 # how much a bar drops per second (1.0 = full height).
VARF_TINUT = 0.35            # how long the peak stays up before falling.
VARF_CADERE = 0.45
NIVEL_CADERE = 1.2
NIVEL_VARF_TINUT = 1.5
GROSIME_VARF = 4
SUBBENZI_20KHZ = 27          # at 48 kHz: 27 x 750 Hz = 20.25 kHz

# (bottom, middle, top, peak); without pure white (screen burn-in).
TEME = {
	"skin": (0x374EA1, 0x9FB4FF, 0xF5B83D, 0xD8E0F0),
	"clasic": (0x2FB84F, 0xE8C53A, 0xE5484D, 0xD9DDE3),
	"albastru": (0x1E4FA8, 0x3A7BD5, 0x7FB8FF, 0xC9DDF5),
	"foc": (0x8B1A00, 0xE8590C, 0xFFC53D, 0xF2E3B3),
	"discret": (0x394150, 0x566072, 0x7A8394, 0x98A0AE),
}
# skin colors searched for the "skin" theme (skin.colorNames), in order (bottom, middle, top, peak).
CULORI_SKIN = ("hdsBrand", "hdsBrandLight", "hdsAmber", "hdsText2")


def _luminanta(c):
	def canal(v):
		v = v / 255.0
		return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
	return 0.2126 * canal((c >> 16) & 255) + 0.7152 * canal((c >> 8) & 255) + 0.0722 * canal(c & 255)


def contrast(a, b):
	"""WCAG contrast ratio between two 0xRRGGBB colors."""
	la, lb = _luminanta(a), _luminanta(b)
	return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def amestec(a, b, parte):
	"""Color a mixed with b (part = how much of b)."""
	rez = 0
	for deplasare in (16, 8, 0):
		x = (a >> deplasare) & 255
		y = (b >> deplasare) & 255
		rez |= int(round(x + (y - x) * parte)) << deplasare
	return rez


def cu_contrast(culoare, spre, fundal=FUNDAL, minim=CONTRAST_BARE):
	"""Color, lightened step by step towards `spre` until it has `minim` contrast against background (bar base stays
	on screen most of the time, so it must be visible)."""
	c = culoare
	for pas in range(1, 11):
		if contrast(c, fundal) >= minim:
			return c
		c = amestec(culoare, spre, pas / 10.0)
	return c


_TEME_GATA = {}


def tema(nume, colorNames=None):
	"""Theme colors. "skin": skin colors used, if available, otherwise fallback ones. The bottom color of the bars
	has at least CONTRAST_BARE against the background (lightens towards the middle color when it doesn't).
	Called at each frame: without colorNames provided, the result is remembered (skin colors do not change while
	enigma2 runs)."""
	if colorNames is None and nume in _TEME_GATA:
		return _TEME_GATA[nume]
	rez = _tema(nume, colorNames)
	if colorNames is None:
		_TEME_GATA[nume] = rez
	return rez


def _tema(nume, colorNames=None):
	baza = TEME.get(nume, TEME["skin"])
	rez = list(baza)
	if nume == "skin":
		if colorNames is None:
			try:
				from skin import colorNames
			except Exception:
				colorNames = None
		if colorNames is not None:
			for i, cheie in enumerate(CULORI_SKIN):
				c = colorNames.get(cheie) if hasattr(colorNames, "get") else None
				try:
					rez[i] = c.argb() & 0xFFFFFF if c is not None else baza[i]
				except Exception:
					rez[i] = baza[i]
	rez[0] = cu_contrast(rez[0], rez[1])
	return tuple(rez)


def intunecat(culoare, parte=0.5):
	"""Darker color (for rest screen)."""
	r = int(((culoare >> 16) & 255) * parte)
	g = int(((culoare >> 8) & 255) * parte)
	b = int((culoare & 255) * parte)
	return (r << 16) | (g << 8) | b


def grupe(bare, subbenzi):
	"""[(first subband, after last)] for each bar; widths increase to the right. At most one bar per
	subband."""
	subbenzi = max(1, subbenzi)
	n = max(1, min(bare, subbenzi))
	margini = [0]
	for j in range(1, n + 1):
		e = int(round(subbenzi * (float(j) / n) ** 1.6))
		e = max(e, margini[-1] + 1)
		e = min(e, subbenzi - (n - j))
		margini.append(e)
	margini[-1] = subbenzi
	return [(margini[k], margini[k + 1]) for k in range(n)]


def subbenzi_utile(subbenzi, esantionare):
	"""Displayed subbands: at 44.1 and 48 kHz up to 20 kHz, otherwise all with data."""
	if esantionare and esantionare >= 44100:
		return min(subbenzi, SUBBENZI_20KHZ)
	return subbenzi


def db_din_factor(indice):
	if indice >= 63:
		return -120.0
	return 6.02 - 2.0069 * indice


def normat(db):
	v = (db - DB_JOS) / -DB_JOS
	return 0.0 if v < 0 else (1.0 if v > 1 else v)


def tinte_bare(nivele, bare, esantionare=48000):
	"""From (subbands, f0, f1) of the analyzer: target height (0..1) of each bar, with the peak from both
	channels. -> list, or [] without data."""
	if not nivele:
		return []
	subbenzi, f0, f1 = nivele
	s = subbenzi_utile(subbenzi, esantionare)
	rez = []
	for a, b in grupe(bare, s):
		m = min(f0[a:b])
		if f1 is not None:
			m = min(m, min(f1[a:b]))
		rez.append(normat(db_din_factor(m)))
	return rez


def normat_nivel(db):
	v = (db - DB_NIVEL_JOS) / -DB_NIVEL_JOS
	return 0.0 if v < 0 else (1.0 if v > 1 else v)


def niveluri_canale(nivele):
	"""(left, right) between 0 and 1: peak of each channel on all subbands, on the 20 dB scale of level
	indicators (DB_NIVEL_JOS). Mono: same in both."""
	if not nivele:
		return (0.0, 0.0)
	subbenzi, f0, f1 = nivele
	st = normat_nivel(db_din_factor(min(f0)))
	dr = normat_nivel(db_din_factor(min(f1))) if f1 is not None else st
	return (st, dr)


class Dinamica(object):
	"""Bars rise on the spot and drop smoothly; peaks stay up briefly and fall slowly."""

	def __init__(self, cadere=CADERE, varf_tinut=VARF_TINUT, varf_cadere=VARF_CADERE):
		self.cadere = cadere
		self.varf_tinut = varf_tinut
		self.varf_cadere = varf_cadere
		self.v = []
		self.varf = []
		self.pana_la = []
		self.t = None

	def reset(self, n=0):
		self.v = [0.0] * n
		self.varf = [0.0] * n
		self.pana_la = [0.0] * n
		self.t = None

	def pas(self, tinte, acum):
		n = len(tinte)
		if n != len(self.v):
			self.reset(n)
		dt = 0.05 if self.t is None else max(0.0, min(0.5, acum - self.t))
		self.t = acum
		for i in range(n):
			v = self.v[i] - self.cadere * dt
			if tinte[i] > v:
				v = tinte[i]
			if v < 0:
				v = 0.0
			self.v[i] = v
			if v >= self.varf[i]:
				self.varf[i] = v
				self.pana_la[i] = acum + self.varf_tinut
			elif acum > self.pana_la[i]:
				p = self.varf[i] - self.varf_cadere * dt
				self.varf[i] = p if p > v else v
		return self.v, self.varf


class Panza(object):
	"""Drawn state of a visualizer and fills from one frame to another. Operations: ("f",
	x, y, l, i, color), ("l", x0, y0, x1, y1, thickness, color), ("r", cx, cy, radius, thickness, color), ("t",
	x, y, l, i, color, background, font, text)."""

	def __init__(self, latime, inaltime, fel="varfuri", culori=None, fundal=FUNDAL):
		self.L = int(latime)
		self.I = int(inaltime)
		self.fel = fel
		self.culori = culori or TEME["skin"]
		self.fundal = fundal
		self.curata = True          # at the first frame and after a change: entire area once.
		self.desenat = []           # inaltimea desenata a fiecarei bare (pixeli)
		self.varf_desenat = []      # drawn position of the peak (pixels from base) or None.
		self.coloane = []           # (x, width) for each bar.
		self.din = Dinamica()
		self.nivel = Dinamica(cadere=NIVEL_CADERE, varf_tinut=NIVEL_VARF_TINUT, varf_cadere=2.0)

	def schimba(self, fel=None, culori=None):
		if fel is not None and fel != self.fel:
			self.fel = fel
			self.curata = True
		if culori is not None and tuple(culori) != tuple(self.culori):
			self.culori = tuple(culori)
			self.curata = True

	def goleste(self):
		"""Empty zone (no data): a single fill, then nothing until data arrives."""
		self.curata = True
		self.desenat = []
		self.varf_desenat = []
		self.din.reset()
		self.nivel.reset()
		return [("f", 0, 0, self.L, self.I, self.fundal)]

	# ---- helpers

	def _culoare(self, parte):
		c = self.culori
		if parte < ZONA_MIJLOC:
			return c[0]
		if parte < ZONA_SUS:
			return c[1]
		return c[2]

	def _randuri(self, a, b, maxim):
		"""Pieces [a, b) (pixels from base) cut at zone boundaries: [(a, b, color)]."""
		if b <= a:
			return []
		z1 = int(maxim * ZONA_MIJLOC)
		z2 = int(maxim * ZONA_SUS)
		rez = []
		for lo, hi, c in ((0, z1, self.culori[0]), (z1, z2, self.culori[1]), (z2, maxim + 1, self.culori[2])):
			x0 = max(a, lo)
			x1 = min(b, hi)
			if x1 > x0:
				rez.append((x0, x1, c))
		return rez

	def _coloane(self, n, latime):
		spatiu = max(2, int(latime / float(n) * 0.18))
		l = (latime - spatiu * (n - 1)) / float(n)
		self.coloane = []
		for i in range(n):
			x0 = int(round(i * (l + spatiu)))
			x1 = int(round(i * (l + spatiu) + l))
			self.coloane.append((x0, max(1, x1 - x0)))

	# ---- bars (up or mirrored)

	def _bare(self, tinte, acum, oglinda=False, cu_varfuri=True):
		ops = []
		n = len(tinte)
		if self.curata or len(self.desenat) != n:
			ops.append(("f", 0, 0, self.L, self.I, self.fundal))
			self._coloane(n, self.L)
			self.desenat = [0] * n
			self.varf_desenat = [None] * n
			self.curata = False
		v, varf = self.din.pas(tinte, acum)
		if oglinda:
			maxim = self.I // 2
			baza = self.I // 2
		else:
			maxim = self.I - GROSIME_VARF - 1
			baza = self.I
		for i in range(n):
			x, l = self.coloane[i]
			h = int(round(v[i] * maxim))
			h0 = self.desenat[i]
			if h > h0:
				for a, b, c in self._randuri(h0, h, maxim):
					ops.extend(self._dreptunghi(x, l, a, b, c, baza, oglinda))
			elif h < h0:
				ops.extend(self._dreptunghi(x, l, h, h0, self.fundal, baza, oglinda))
			self.desenat[i] = h
			if not cu_varfuri or oglinda:
				continue
			p = int(round(varf[i] * maxim))
			if p < h:
				p = h
			p0 = self.varf_desenat[i]
			if p0 == p and h <= p:
				continue
			if p0 is not None and p0 != p:
				# old peak: what is underneath is put back (bar or background).
				lo, hi = p0, p0 + GROSIME_VARF
				if hi > h:
					ops.extend(self._dreptunghi(x, l, max(lo, h), hi, self.fundal, baza, False))
			if p > 0 or h > 0:
				ops.append(("f", x, baza - p - GROSIME_VARF, l, GROSIME_VARF, self.culori[3]))
				self.varf_desenat[i] = p
			else:
				self.varf_desenat[i] = None
		return ops

	def _dreptunghi(self, x, l, a, b, c, baza, oglinda):
		"""Rows [a, b) from the base, as fills; mirrored, symmetric to the middle."""
		if b <= a:
			return []
		if oglinda:
			return [("f", x, baza - b, l, b - a, c), ("f", x, baza + a, l, b - a, c)]
		return [("f", x, baza - b, l, b - a, c)]

	# ---- circle

	def _cerc(self, tinte, acum):
		"""Mirrored circle: bass at the bottom, high frequencies at the top, same bands on the left and right side (no radius
		stays fixed at 12 o'clock). The ring takes one-fifth of the height, radii the rest."""
		ops = []
		n = len(tinte)
		cx = self.L / 2.0
		cy = self.I / 2.0
		r0 = self.I * 0.2
		lung = self.I * 0.5 - r0 - 4
		latura = int(2 * (r0 + lung + 8))
		if self.curata or len(self.desenat) != n:
			ops.append(("f", 0, 0, self.L, self.I, self.fundal))
			self.desenat = [0] * n
			self.curata = False
		v, varf = self.din.pas(tinte, acum)
		ops.append(("f", int(cx - latura / 2), max(0, int(cy - latura / 2)), latura, min(self.I, latura), self.fundal))
		ops.append(("r", cx, cy, r0 - 4, 2.0, self.culori[0]))
		grosime = max(3.0, min(14.0, math.pi * r0 / n * 0.55))
		for i in range(n):
			abatere = 180.0 * (i + 0.5) / n
			d = 4 + v[i] * lung
			culoare = self._culoare(v[i])
			for grade in (90.0 - abatere, 90.0 + abatere):
				unghi = math.radians(grade)
				c = math.cos(unghi)
				s = math.sin(unghi)
				ops.append(("l", cx + r0 * c, cy + r0 * s, cx + (r0 + d) * c, cy + (r0 + d) * s, grosime, culoare))
		return ops

	# ---- left / right level

	def _nivel(self, canale, acum, font=None):
		ops = []
		eticheta = 60 if font is not None else 0
		latime = self.L - eticheta
		inalt = int(self.I * 0.28)
		rand = ((self.I // 2 - inalt - 8), (self.I // 2 + 8))
		if self.curata or len(self.desenat) != 2:
			ops.append(("f", 0, 0, self.L, self.I, self.fundal))
			self.desenat = [0, 0]
			self.varf_desenat = [None, None]
			self.curata = False
			for k, text in enumerate(("S", "D")):
				if font is not None:
					ops.append(("t", 0, rand[k], eticheta - 12, inalt, self.culori[3], self.fundal, font, text))
			# gradation: a mark every 5 dB, below each row.
			for k in range(2):
				for pas in range(0, int(-DB_NIVEL_JOS) + 1, 5):
					x = eticheta + int(latime * (1.0 - pas / -DB_NIVEL_JOS)) - 1
					ops.append(("f", max(eticheta, x), rand[k] + inalt + 2, 2, 6, self.culori[0]))
		v, varf = self.nivel.pas(list(canale), acum)
		# bar has space up to width - GROSIME_VARF - 1, so the peak mark always fits after it.
		maxim = latime - GROSIME_VARF - 1
		for k in range(2):
			w = int(round(v[k] * maxim))
			w0 = self.desenat[k]
			y = rand[k]
			if w > w0:
				for a, b, c in self._randuri(w0, w, maxim):
					ops.append(("f", eticheta + a, y, b - a, inalt, c))
			elif w < w0:
				ops.append(("f", eticheta + w, y, w0 - w, inalt, self.fundal))
			self.desenat[k] = w
			p = max(w, int(round(varf[k] * maxim)))
			p0 = self.varf_desenat[k]
			if p0 != p:
				if p0 is not None and p0 + GROSIME_VARF > w:
					a = max(p0, w)
					ops.append(("f", eticheta + a, y, p0 + GROSIME_VARF - a, inalt, self.fundal))
				if p > 0:
					ops.append(("f", eticheta + p, y, GROSIME_VARF, inalt, self.culori[3]))
					self.varf_desenat[k] = p
				else:
					self.varf_desenat[k] = None
		return ops

	# ---- a frame

	def cadru(self, nivele, bare, acum, esantionare=48000, font=None):
		"""Drawing operations of a frame for `nivele` (from analyzer). Without levels: frame changes nothing
		(area remains as is; screen clears it with clear() when data stops)."""
		if self.fel == "oprit" or not nivele:
			return []
		if self.fel == "nivel":
			return self._nivel(niveluri_canale(nivele), acum, font)
		tinte = tinte_bare(nivele, bare, esantionare)
		if not tinte:
			return []
		if self.fel == "cerc":
			return self._cerc(tinte, acum)
		return self._bare(tinte, acum, oglinda=(self.fel == "oglinda"), cu_varfuri=(self.fel == "varfuri"))


def aplica(sursa, ops):
	"""Operations on a CanvasSource: a new drawing list (clear), fills, then flush. The list does not grow from
	one frame to another: Renderer/Canvas draws it all when its sequence changes."""
	sursa.clear()
	for op in ops:
		fel = op[0]
		if fel == "f":
			sursa.fill(int(op[1]), int(op[2]), int(op[3]), int(op[4]), op[5])
		elif fel == "l":
			sursa.drawLine(op[1], op[2], op[3], op[4], op[5], op[6])
		elif fel == "r":
			sursa.drawRing(op[1], op[2], op[3], op[4], op[5])
		elif fel == "t":
			sursa.writeText(int(op[1]), int(op[2]), int(op[3]), int(op[4]), op[5], op[6], op[7], op[8], 1 | 8)   # RT_HALIGN_RIGHT | RT_VALIGN_CENTER
	sursa.flush()
