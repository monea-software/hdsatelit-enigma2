# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Compact design for classic list, no decoding or network in rows."""
import math
import unicodedata

from enigma import eLabel, eSize, gFont, eListboxPythonMultiContent as M, RT_VALIGN_CENTER, RT_HALIGN_CENTER


def initiale(nume):
	cuvinte = str(nume or "").split()
	return ("".join(c[:1] for c in cuvinte[:2]) or "TV").upper()


def progres(e, acum):
	return max(0, min(100, int((acum - e[1]) * 100 // e[2]))) if e and e[2] > 0 else 0


def _dreaptaStanga(text):
	return any(unicodedata.bidirectional(c) in ("R", "AL") for c in text[:12])


class Desen:
	def __init__(self, scara, font):
		self.scara, self.font = scara, font
		self.masuri = {}
		self.fonturi = {}
		self.spatii = {}
		self.pasi = {}
		self.randuri = {}
		try:
			from skin import colors
			self.culori = {k: v.argb() for k, v in colors.items() if k.startswith("hds")}
		except (ImportError, AttributeError):
			self.culori = {}

	def c(self, nume, implicit):
		return self.culori.get(nume, implicit)

	def px(self, n):
		return max(1, int(round(n * self.scara)))

	def fontul(self, nr):
		if nr not in self.fonturi:
			try:
				from skin import getFontScalePercent
				factor = getFontScalePercent() / 100.0
			except (ImportError, AttributeError):
				factor = 1.0
			self.fonturi[nr] = gFont(self.font, max(8, min(127, round(self.px((26, 26, 20, 28, 32)[nr]) * factor))))
		return self.fonturi[nr]

	def latime(self, text, nr):
		return eLabel.calculateTextSize(self.fontul(nr), text, eSize(32767, self.px(100)), True).width()

	def incape(self, text, nr, w):
		return self.latime(text, nr) <= w

	def spatiu(self, nr):
		if nr not in self.spatii:
			self.spatii[nr] = max(0, self.latime("x x", nr) - self.latime("xx", nr))
		return self.spatii[nr]

	def pas(self, nr):
		"""Height of a text row in font nr (distance between two rows)."""
		if nr not in self.pasi:
			f = self.fontul(nr)
			def inalt(t):
				return eLabel.calculateTextSize(f, t, eSize(32767, self.px(400)), False).height()
			self.pasi[nr] = max(1, inalt("Ăg\nĂg") - inalt("Ăg"))
		return self.pasi[nr]

	def linii(self, text, nr, w):
		"""Whole rows that fit in w, broken between words; a word longer than the row is broken by letters. Number
		of words in a row is searched by doubling, then binary: only chunks the size of a row or two are
		measured, not the whole text."""
		cheie = (text, nr, w)
		if cheie in self.randuri:
			return self.randuri[cheie]
		cuvinte, rez = str(text or "").split(), []
		while cuvinte:
			if not self.incape(cuvinte[0], nr, w):
				cuv = cuvinte.pop(0)
				a, b = 1, len(cuv) - 1
				while a < b:
					m = (a + b + 1) // 2
					if self.incape(cuv[:m], nr, w):
						a = m
					else:
						b = m - 1
				rez.append(cuv[:a])
				if cuv[a:]:
					cuvinte.insert(0, cuv[a:])
				continue
			a, b = 1, 2
			while b <= len(cuvinte) and self.incape(" ".join(cuvinte[:b]), nr, w):
				a, b = b, b * 2
			b = min(b - 1, len(cuvinte))
			while a < b:
				m = (a + b + 1) // 2
				if self.incape(" ".join(cuvinte[:m]), nr, w):
					a = m
				else:
					b = m - 1
			rez.append(" ".join(cuvinte[:a]))
			del cuvinte[:a]
		if len(self.randuri) >= 64:
			self.randuri.clear()
		self.randuri[cheie] = rez
		return rez

	def scurt(self, text, nr, w):
		"""Measurement in drawn font; we don't leave half-letters or compound signs."""
		cheie = (text, nr, w)
		if cheie in self.masuri:
			return self.masuri[cheie]
		if self.incape(text, nr, w):
			rez = text
		elif not self.incape("…", nr, w):
			rez = ""
		else:
			a, b = 0, len(text)
			while a < b:
				m = (a + b + 1) // 2
				if self.incape(text[:m] + "…", nr, w):
					a = m
				else:
					b = m - 1
			while a and a < len(text) and unicodedata.combining(text[a]):
				a -= 1
			rez = text[:a].rstrip() + "…"
		if len(self.masuri) >= 2048:
			self.masuri.clear()
		self.masuri[cheie] = rez
		return rez

	def text(self, x, y, w, h, text, nr=0, culoare=0x00F2F4F8, activ=False, centru=False):
		text = str(text or "").replace("\n", " ")
		if not activ:
			text = self.scurt(text, nr, max(0, w - self.px(4)))
		if text and not centru and not _dreaptaStanga(text):
			s = self.spatiu(nr)
			if 0 < s <= x:
				# Scrolling the selected row (lib/gui/elabel.cpp, eDerulare::drawLine) counts as overflow and the ink of the
				# first letter protruding slightly to the left of its origin (J in image fonts): a title that fits was shifted by
				# a few pixels and the J was cut. With a space in front, the first letter remains in the rectangle; the rectangle
				# starts with the width of the space further to the left, so the text is visible in the same place.
				text, x, w = " " + text, x - s, w + s
		steaguri = RT_VALIGN_CENTER | RT_HALIGN_CENTER
		if not centru:
			# Same baseline in all cells: the font row is centered, not the letter outline (otherwise
			# "Actualitate…" sits lower than "Povești și călătorii", which has commas below letters).
			steaguri, rand = 0, self.pas(nr)
			if rand < h:
				dy = (h - rand) // 2
				y, h = y + dy, h - dy
		return (M.TYPE_TEXT, x, y, max(1, w), h, nr, steaguri, text, culoare, culoare, None, None)

	def drept(self, x, y, w, h, c):
		return (M.TYPE_TEXT, x, y, max(1, w), max(1, h), 0, 0, "", None, None, c, c)

	def card(self, x, y, w, h, c, chenar=None):
		"""Native strips with rounded corners. No temporary files or large pixmaps."""
		if w < 4 or h < 4:
			return []
		r = min(self.px(8), w // 2, h // 2)
		rez = []
		for j in range(r):
			m = int(math.ceil(r - math.sqrt(max(0, r * r - (r - j - .5) ** 2))))
			rez.extend((self.drept(x + m, y + j, w - 2 * m, 1, c),
				self.drept(x + m, y + h - j - 1, w - 2 * m, 1, c)))
		rez.append(self.drept(x, y + r, w, h - 2 * r, c))
		if chenar is not None:
			b = 2
			rez.extend(self.card(x + b, y + b, w - 2 * b, h - 2 * b, chenar))
		return rez

	def bara(self, x, y, w, e, acum):
		return (M.TYPE_PROGRESS, x, y, w, self.px(4), progres(e, acum), 0,
			self.c("hdsBrandLight", 0x009FB4FF), self.c("hdsBrandLight", 0x009FB4FF), 0x00404555, 0x00404555)

	def sigla(self, x, y, l, pix, nume):
		rez = self.card(x, y, l, l, self.c("hdsTrack", 0x002A3350))
		if pix is not None:
			# ePicLoad kept the image aspect ratio in the required square.
			rez.append((M.TYPE_PIXMAP_ALPHABLEND, x, y, l, l, pix))
		else:
			rez.append(self.text(x, y, l, l, initiale(nume), 2, activ=True, centru=True))
		return rez
