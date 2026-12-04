# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Sigla canalului in randurile listelor desenate in Python, cu tema Simplu (filmele si inregistrarile, temporizatoarele),
ca in machetele temei: in stanga randului un card cu sigla canalului sau, fara sigla, cu initialele lui.

Cautarea siglei nu se face pe firul interfetei (Tools/PiconResolver.cauta_sigla_fundal), iar decodarea micsorata e cea
a ghidului grafic (Screens/HdsGhidGrafic.Sigle: un singur ePicLoad, cate una, numai siglele randurilor desenate). Cand
vine o sigla sau cautarea din fundal gaseste una noua, lista se redeseneaza. Clasic si Pro nu folosesc modulul."""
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
	"""(margine, latime, inaltime) ale cardului siglei intr-un rand inalt de `inaltime_rand` px: sigla 5:3, cat doua
	treimi din rand, cu marginea egala sus si jos (randul vine deja la scara ecranului)."""
	h = max(8, inaltime_rand * 2 // 3)
	return max(2, (inaltime_rand - h) // 2), h * 5 // 3, h


class SigleRand(object):
	"""Siglele mici ale unei liste (lista = eListboxPythonMultiContent). pix(ref, nume) da sigla decodata sau None;
	opreste() la scoaterea listei."""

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
		# generatia de acum a cautarilor: o cautare din fundal terminata dupa primul rand desenat (chiar inainte de prima
		# bataie a ceasului) o schimba, iar caile se cauta din nou
		self.generatie = self._generatie()
		# siglele venite una dupa alta si cautarea reluata se strang intr-o singura redesenare a listei (fiecare
		# redesenare reface toate randurile vazute)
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
		"""S-au schimbat dosarele de sigle: toate caile se cauta din nou. Cautarea din fundal a gasit sigle noi: se
		cauta din nou numai randurile fara sigla (cele gasite raman, fara o redesenare in plus)."""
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
		"""Intrarile MultiContent ale cardului siglei la x, y (cu masurile date la facere): fond rotunjit, sigla sau
		initialele numelui scrise cu fontul `font` al listei."""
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
	"""Un dreptunghi plin cu colturi rotunde din benzi de 1 px (fara poze), ca Components/HdsIptvAspect.Desen.card."""
	import math
	r = min(r, w // 2, h // 2)
	banda = lambda bx, by, bw, bh: (M.TYPE_TEXT, bx, by, max(1, bw), max(1, bh), 0, 0, "", None, None, c, c)
	rez = []
	for j in range(r):
		m = int(math.ceil(r - math.sqrt(max(0, r * r - (r - j - .5) ** 2))))
		rez.extend((banda(x + m, y + j, w - 2 * m, 1), banda(x + m, y + h - j - 1, w - 2 * m, 1)))
	rez.append(banda(x, y + r, w, h - 2 * r))
	return rez
