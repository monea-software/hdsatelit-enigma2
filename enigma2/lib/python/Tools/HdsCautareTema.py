# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Rezultate de cautare valabile numai cat se construieste un ecran."""
import sys
from contextvars import ContextVar
from functools import wraps
from _thread import get_ident
from collections import OrderedDict
from os import stat as _stat
from weakref import WeakKeyDictionary

_cautari = ContextVar("hds_cautari_tema", default=None)
MAX_INTRARI = 2048
_generatie = 0
_pixmaps = OrderedDict()
_firPixmap = get_ident()
_octetiPixmap = 0
MAX_PIXMAP_OCTETI = 12 * 1024 * 1024
MAX_PIXMAPURI = 128
_indiciNativi = WeakKeyDictionary()


class _Fotografie(dict):
	def __init__(self):
		self.fir = get_ident()
		self.generatie = _generatie


def invalideaza():
	"""Instalarea invalideaza si fotografiile ecranelor deja in constructie."""
	global _generatie, _octetiPixmap
	_generatie += 1
	_pixmaps.clear()
	_indiciNativi.clear()
	_octetiPixmap = 0


def peEcran(functie):
	@wraps(functie)
	def apel(*args, **kwargs):
		# Inclusiv un ecran deschis din constructorul altuia are fotografia lui.
		semn = _cautari.set(_Fotografie())
		try:
			semnOcupat = getattr(sys.modules.get("Components.HdsPaznic"), "lucruLung", None)
			return (semnOcupat(functie) if semnOcupat else functie)(*args, **kwargs)
		finally:
			_cautari.reset(semn)
	return apel


def peEtape(iteratie):
	"""Pastreaza fotografia lucrarii fara a o lasa activa intre doua ticuri GUI."""
	memorie = _Fotografie()
	try:
		while True:
			semn = _cautari.set(memorie)
			try:
				try:
					semnOcupat = getattr(sys.modules.get("Components.HdsPaznic"), "lucruLung", None)
					valoare = (semnOcupat(next) if semnOcupat else next)(iteratie)
				except StopIteration:
					return
			finally:
				_cautari.reset(semn)
			yield valoare
	finally:
		iteratie.close()


def retine(fel, cheie, functie, *args):
	global _octetiPixmap
	memorie = _cautari.get()
	if memorie is None or memorie.fir != get_ident():
		return functie(*args)
	if memorie.generatie != _generatie:
		memorie.clear()
		memorie.generatie = _generatie
	cheie = (fel, cheie)
	if cheie in memorie:
		return memorie[cheie]
	persistent = fel == "pixmap" and memorie.fir == _firPixmap
	semn = None
	if persistent:
		try:
			st = _stat(cheie[1][0].partition("#")[0])
			semn = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
		except (OSError, TypeError, AttributeError, IndexError):
			pass
		vechi = _pixmaps.get(cheie)
		if vechi is not None:
			if vechi[2] == semn:
				_pixmaps.move_to_end(cheie)
				if len(memorie) < MAX_INTRARI:
					memorie[cheie] = vechi[0]
				return vechi[0]
			_octetiPixmap -= _pixmaps.pop(cheie)[1]
	rezultat = functie(*args)
	if persistent and rezultat is not None:
		# Numai PNG-urile statice ale temei ajung aici, nu coperti sau /tmp.
		# Plafon in octeti, nu doar in numar: un fundal 4K nu umple memoria.
		try:
			marime = rezultat.size()
			octeti = marime.width() * marime.height() * 4
			if 0 < octeti <= MAX_PIXMAP_OCTETI:
				while _pixmaps and (_octetiPixmap + octeti > MAX_PIXMAP_OCTETI or len(_pixmaps) >= MAX_PIXMAPURI):
					_vechi, (_ptr, cost, _semn) = _pixmaps.popitem(last=False)
					_octetiPixmap -= cost
				_pixmaps[cheie] = (rezultat, octeti, semn)
				_octetiPixmap += octeti
		except (AttributeError, TypeError):
			pass
	if len(memorie) < MAX_INTRARI:
		memorie[cheie] = rezultat
	return rezultat


def ecraneNumite(radacina, nume, stabil=False):
	memorie = _cautari.get()
	if (memorie is None or memorie.fir != get_ident()) and not (stabil and get_ident() == _firPixmap):
		return radacina.findall("screen")
	if stabil:
		# Numai XML-ul propriu incarcat prin skin; temele externe raman
		# cu fotografia unui singur ecran. Reincarcarea temei invalideaza tot.
		try:
			cheie = (len(radacina), _generatie)
			vechi = _indiciNativi.get(radacina)
			if vechi is None or vechi[0] != cheie:
				vechi = (cheie, _IndexEcrane(radacina))
				_indiciNativi[radacina] = vechi
			return vechi[1].cauta(nume)
		except TypeError:
			pass
	return retine("ecrane_numite", radacina, _IndexEcrane, radacina).cauta(nume)


class _IndexEcrane:
	"""Citeste XML-ul numai pana la candidatul cerut, in ordinea originala."""
	def __init__(self, radacina):
		citeste = getattr(radacina, "iterfind", radacina.findall)
		self.ramase = iter(citeste("screen"))
		self.numite = {}

	def cauta(self, nume):
		iteratie = self._cauta(nume)
		def indexTema():
			return next(iteratie)
		semn = getattr(sys.modules.get("Components.HdsPaznic"), "lucruLung", None)
		urmator = semn(indexTema) if semn else indexTema
		try:
			while True:
				try:
					ecran = urmator()
				except StopIteration:
					return
				yield ecran
		finally:
			iteratie.close()

	def _cauta(self, nume):
		pozitie = 0
		while True:
			gasite = self.numite.get(nume, ())
			if pozitie < len(gasite):
				ecran = gasite[pozitie]
				pozitie += 1
				yield ecran
				continue
			# Alt iterator poate fi avansat cat consumatorul prelucreaza
			# candidatul anterior; fiecare cautare isi pastreaza cursorul.
			try:
				ecran = next(self.ramase)
			except StopIteration:
				return
			cheie = ecran.attrib.get("name", "")
			self.numite.setdefault(cheie, []).append(ecran)
