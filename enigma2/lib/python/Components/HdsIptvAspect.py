# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Desen compact pentru lista clasica, fara decodari sau retea in randuri."""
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
		"""Inaltimea unui rand de text in fontul nr (distanta dintre doua randuri)."""
		if nr not in self.pasi:
			f = self.fontul(nr)
			def inalt(t):
				return eLabel.calculateTextSize(f, t, eSize(32767, self.px(400)), False).height()
			self.pasi[nr] = max(1, inalt("Ăg\nĂg") - inalt("Ăg"))
		return self.pasi[nr]

	def linii(self, text, nr, w):
		"""Randuri intregi care incap in w, rupte intre cuvinte; un cuvant mai lung decat randul se rupe pe litere.
		Numarul de cuvinte al unui rand se cauta prin dublare, apoi binar: se masoara numai bucati cat un rand sau
		doua, nu tot restul textului."""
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
		"""Masurare in fontul desenat; nu lasam jumatati de litere sau semne compuse."""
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
				# Derularea randului ales (lib/gui/elabel.cpp, eDerulare::drawLine) numara drept depasire si cerneala
				# primei litere care iese putin in stanga originii ei (J la fonturile imaginii): un titlu care incape
				# era mutat cu cativa pixeli si J-ul taiat. Cu un spatiu in fata, prima litera ramane in dreptunghi;
				# dreptunghiul porneste cu latimea spatiului mai la stanga, deci textul se vede in acelasi loc.
				text, x, w = " " + text, x - s, w + s
		steaguri = RT_VALIGN_CENTER | RT_HALIGN_CENTER
		if not centru:
			# Acelasi rand de baza in toate celulele: randul fontului e centrat, nu conturul literelor (altfel
			# "Actualitate…" sta mai jos decat "Povești și călătorii", care are virgule sub litere).
			steaguri, rand = 0, self.pas(nr)
			if rand < h:
				dy = (h - rand) // 2
				y, h = y + dy, h - dy
		return (M.TYPE_TEXT, x, y, max(1, w), h, nr, steaguri, text, culoare, culoare, None, None)

	def drept(self, x, y, w, h, c):
		return (M.TYPE_TEXT, x, y, max(1, w), max(1, h), 0, 0, "", None, None, c, c)

	def card(self, x, y, w, h, c, chenar=None):
		"""Benzi native cu colturi rotunde. Fara fisiere temporare sau pixmapi mari."""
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
			# ePicLoad a pastrat raportul imaginii in patratul cerut.
			rez.append((M.TYPE_PIXMAP_ALPHABLEND, x, y, l, l, pix))
		else:
			rez.append(self.text(x, y, l, l, initiale(nume), 2, activ=True, centru=True))
		return rez
