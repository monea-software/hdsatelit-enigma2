# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Screen-local lookups and bounded caches for packaged theme images."""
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
_imaginiNative = {}
_dosareNative = ("/usr/share/enigma2/HDSatelit/", "/usr/share/enigma2/skin_default/")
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
	"""Invalidate packaged images and any screens still under construction."""
	global _generatie, _octetiPixmap
	_generatie += 1
	_imaginiNative.clear()
	_pixmaps.clear()
	_indiciNativi.clear()
	_octetiPixmap = 0
	# Explicit cached=True loads also keep a separate path-only cache.
	imagini = getattr(sys.modules.get("Tools.LoadPixmap"), "pixmap_cache", {})
	for cale in tuple(imagini):
		if _pngNativ(cale):
			imagini.pop(cale, None)


def peEcran(functie):
	@wraps(functie)
	def apel(*args, **kwargs):
		# Including a screen opened from another's constructor has its snapshot.
		semn = _cautari.set(_Fotografie())
		try:
			semnOcupat = getattr(sys.modules.get("Components.HdsPaznic"), "lucruLung", None)
			return (semnOcupat(functie) if semnOcupat else functie)(*args, **kwargs)
		finally:
			_cautari.reset(semn)
	return apel


def peEtape(iteratie):
	"""Keep the work snapshot without leaving it active between two GUI ticks."""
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


def _pngNativ(cale):
	return (isinstance(cale, str) and cale.startswith(_dosareNative)
		and cale.endswith(".png") and "/../" not in cale)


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
	gui = memorie.fir == _firPixmap
	# Only packaged PNGs follow the theme generation. Overrides and plugin
	# files may appear or disappear between two screens.
	nativ = gui and ((fel == "exista" and _pngNativ(cheie[1])) or
		(fel == "imagine2k" and _pngNativ(cheie[1][1])))
	if nativ and cheie in _imaginiNative:
		return _imaginiNative[cheie]
	persistent = fel == "pixmap" and gui
	semn = None
	if persistent:
		try:
			cale = cheie[1][0].partition("#")[0]
			if not _pngNativ(cale):
				st = _stat(cale)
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
	# A nested lookup may already have moved the screen to the next generation.
	generatie = memorie.generatie
	rezultat = functie(*args)
	if generatie != _generatie:
		return rezultat
	if nativ and len(_imaginiNative) < MAX_INTRARI:
		_imaginiNative[cheie] = rezultat
	if persistent and rezultat is not None:
		# Only static theme PNGs reach here, not covers or /tmp. Byte
		# ceiling, not just count: a 4K background does not fill memory.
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
		# Only own XML loaded via skin; external themes remain with a
		# single screen snapshot. Reloading the theme invalidates everything.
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
	"""Read XML only up to the requested candidate, in original order."""
	def __init__(self, radacina):
		citeste = getattr(radacina, "iterfind", radacina.findall)
		self.ramase = iter(citeste("screen"))
		self.numite = {}

	def cauta(self, nume):
		# Each consumer owns its cursor. Another lookup may extend the index
		# between yields. Only scanning new XML needs a watchdog marker.
		pozitie = 0
		while True:
			gasite = self.numite.get(nume, ())
			if pozitie < len(gasite):
				ecran = gasite[pozitie]
				pozitie += 1
				yield ecran
				continue
			if self.ramase is None:
				return
			semn = getattr(sys.modules.get("Components.HdsPaznic"), "lucruLung", None)
			(semn(self.indexTema) if semn else self.indexTema)(nume)

	def indexTema(self, nume):
		for ecran in self.ramase:
			cheie = ecran.attrib.get("name", "")
			self.numite.setdefault(cheie, []).append(ecran)
			if cheie == nume:
				return
		self.ramase = None
