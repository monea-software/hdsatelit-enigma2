# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Channel logo in list rows drawn in Python, with Simple theme (movies and recordings, timers), as in theme
layouts: on the left of the row a card with the channel logo or, without logo, with its initials.

Logo search is not done on the interface thread (Tools/PiconResolver.cauta_sigla_fundal), and scaled decoding is that
of the graphic guide (Screens/HdsGhidGrafic.Sigle: a single ePicLoad, one by one, only logos of drawn rows). When a
logo arrives or background search finds a new one, the list is redrawn. Classic and Pro do not use the module."""
from enigma import eListboxPythonMultiContent as M, eTimer, RT_HALIGN_CENTER, RT_VALIGN_CENTER


def esteSimplu():
	try:
		from Components.HdsTemaTv import esteSimplu as simplu
		return simplu()
	except Exception:
		return False


def initiale(nume):
	cuvinte = str(nume or "").split()
	return ("".join(c[:1] for c in cuvinte[:2]) or "TV").upper()


def masuri(inaltime_rand):
	"""(margin, width, height) of the logo card in a row `inaltime_rand` px high: 5:3 logo, two-thirds of the
	row, with equal margin top and bottom (row already comes scaled to screen)."""
	h = max(8, inaltime_rand * 2 // 3)
	return max(2, (inaltime_rand - h) // 2), h * 5 // 3, h


class SigleRand(object):
	"""Small logos of a list (list = eListboxPythonMultiContent). pix(ref, name) gives decoded logo or None;
	opreste() on list removal."""

	def __init__(self, latime, inaltime, lista):
		self.lista = lista
		self.latime, self.inaltime = latime, inaltime
		self.sigle = None
		try:
			from Screens.HdsGhidGrafic import Sigle
			from Tools.PiconResolver import cauta_sigla_fundal
			self.sigle = Sigle(latime, inaltime, self._venita)
			self.sigle.cauta = cauta_sigla_fundal
		except Exception as e:
			print("[HdsSigleRand] siglele: %s" % e)
		# Current generation of searches: a background search finished after the first row drawn (even before the first
		# clock tick) changes it, and paths are searched again.
		self.generatie = self._generatie()
		# Logos arriving one after another and resumed search are gathered into a single list redraw
		# (each redraw remakes all visible rows).
		self.ceasDesen = eTimer()
		self.ceasDesen.callback.append(self._redeseneaza)
		self.ceas = eTimer()
		self.ceas.callback.append(self._cauta)
		self.ceas.start(1000, False)
		self.culori = {}
		try:
			from skin import colors
			self.culori = dict((k, v.argb()) for k, v in colors.items() if k in ("hdsTrack", "hdsText2"))
		except Exception:
			pass

	def _venita(self, ref):
		if not self.ceasDesen.isActive():
			self.ceasDesen.start(150, True)

	def _redeseneaza(self):
		try:
			self.lista.invalidate()
		except Exception:
			pass

	@staticmethod
	def _generatie():
		try:
			from Tools.PiconResolver import generatie_sigle, revizie_fundal
			return (generatie_sigle(), revizie_fundal())
		except Exception:
			return None

	def _cauta(self):
		"""Logo folders changed: all paths searched again. Background search found new logos: only rows
		without logo are searched again (found ones remain, without extra redraw)."""
		g = self._generatie()
		if g is None or g == self.generatie:
			return
		vechi, self.generatie = self.generatie, g
		if self.sigle is None:
			return
		if vechi is None or vechi[0] != g[0]:
			self.sigle.cai.clear()
			self._venita(None)
			return
		lipsa = [ref for ref, cale in self.sigle.cai.items() if not cale]
		for ref in lipsa:
			del self.sigle.cai[ref]
		if lipsa:
			self._venita(None)

	def pix(self, ref, nume):
		if self.sigle is None or not ref:
			return None
		try:
			return self.sigle.sigla(ref, nume)
		except Exception:
			return None

	def card(self, x, y, ref, nume, font):
		"""MultiContent entries of the logo card at x, y (with dimensions given at creation): rounded background,
		logo or name initials written with the list's `font`."""
		w, h = self.latime, self.inaltime
		fond = self.culori.get("hdsTrack", 0x002A3350)
		rez = _rotunjit(x, y, w, h, fond, max(2, h // 8))
		pix = self.pix(ref, nume)
		if pix is not None:
			rez.append((M.TYPE_PIXMAP_ALPHABLEND, x, y, w, h, pix))
		else:
			culoare = self.culori.get("hdsText2", 0x00C8CEDA)
			rez.append((M.TYPE_TEXT, x, y, w, h, font, RT_HALIGN_CENTER | RT_VALIGN_CENTER, initiale(nume), culoare, culoare))
		return rez

	def opreste(self):
		self.ceas.stop()
		self.ceasDesen.stop()
		if self.sigle is not None:
			self.sigle.opreste()


def _rotunjit(x, y, w, h, c, r):
	"""A filled rectangle with rounded corners from 1 px strips (no images), like Components/HdsIptvAspect.Desen.card."""
	import math
	r = min(r, w // 2, h // 2)
	banda = lambda bx, by, bw, bh: (M.TYPE_TEXT, bx, by, max(1, bw), max(1, bh), 0, 0, "", None, None, c, c)
	rez = []
	for j in range(r):
		m = int(math.ceil(r - math.sqrt(max(0, r * r - (r - j - .5) ** 2))))
		rez.extend((banda(x + m, y + j, w - 2 * m, 1), banda(x + m, y + h - j - 1, w - 2 * m, 1)))
	rez.append(banda(x, y + r, w, h - 2 * r))
	return rez
