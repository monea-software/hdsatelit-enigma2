# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Fotografii ale cailor copertilor externe, fara asteptarea discului sau lacatului pe UI."""
import hashlib
import sys
import threading
import time
import weakref
from Components.HdsDownloadPluginuri import _cod

AMPRENTE = frozenset((
	'03a67cea5f8dc2ac61619a814d5e58b63dade84b7d9325458b7e80ea3be96e74',
	'441bdac632debc678e847e8cd83772af538723ff1ff640827c23f6af6b4e1b23',
))


def amprenta(modul):
	try:
		clasa = modul.IconMenager
		original = getattr(clasa.getIconPathFromAAueue, '_hdsIconOriginal', clasa.getIconPathFromAAueue)
		functii = (original, clasa._hashedName, clasa.setUpdateCallBack, modul.IconLogName)
		date = (sys.version_info[:2], tuple(_cod(f.__code__) for f in functii))
		return hashlib.sha256(repr(date).encode('utf-8')).hexdigest()
	except (AttributeError, TypeError):
		return None


class Fotografie:
	def __init__(self, manager, original):
		from Components.HdsDateFundal import Citire
		self.manager = weakref.ref(manager)
		self.original = original
		self.cache = {}
		self.coada = []
		self.asteptate = set()
		self.inchis = False
		self.citire = Citire(self._citeste, self._gata)

	def cale(self, item):
		manager = self.manager()
		cheie = (item, manager.currDownloadDir)
		vechi = self.cache.get(cheie)
		if vechi and 0 <= time.monotonic() - vechi[0] < 1:
			return vechi[1]
		if cheie not in self.asteptate and len(self.asteptate) < 64:
			self.asteptate.add(cheie)
			self.coada.append(cheie)
			self._cere()
		return vechi[1] if vechi else ''

	def _cere(self):
		if self.coada and self.citire.cerere is None and not self.inchis:
			cereri, self.coada = tuple(self.coada), []
			self.citire.cere(cereri)

	def _citeste(self, cereri):
		rez = []
		for cheie in cereri:
			manager = self.manager()
			if manager is None or not callable(getattr(manager, 'updateFun', None)):
				break
			if manager.currDownloadDir == cheie[1]:
				try:
					rez.append((cheie, self.original(manager, cheie[0])))
				except Exception:
					rez.append((cheie, ''))
		return cereri, rez

	def _gata(self, date, eroare):
		manager = self.manager()
		if manager is None or not callable(getattr(manager, 'updateFun', None)):
			self.inchis = True
			self.coada = []
			self.asteptate.clear()
			self.citire.inchide()
			return
		if date is None:
			self.asteptate.clear()
		else:
			cereri, rez = date
			self.asteptate.difference_update(cereri)
			for cheie, cale in rez:
				if manager.currDownloadDir != cheie[1]:
					continue
				if len(self.cache) >= 128:
					self.cache.pop(next(iter(self.cache)))
				self.cache[cheie] = (time.monotonic(), cale)
				if cale:
					try:
						manager.updateFun(cheie[0])
					except Exception as eroare:
						print('[HdsIconPluginuri] notificarea: %s' % type(eroare).__name__)
		self._cere()


def leaga(modul):
	clasa = getattr(modul, 'IconMenager', None)
	functie = getattr(clasa, 'getIconPathFromAAueue', None)
	if functie is None or getattr(functie, '_hdsIconOriginal', None):
		return False
	semn = amprenta(modul)
	if semn not in AMPRENTE:
		print('[HdsIconPluginuri] contract neverificat %s' % (semn or 'lipsa'))
		return False
	original = clasa.getIconPathFromAAueue
	def cale(manager, item):
		if (threading.current_thread() is not threading.main_thread() or not isinstance(item, str)
				or len(item) > 8192 or item.startswith('file://') or not callable(getattr(manager, 'updateFun', None))):
			return original(manager, item)
		stare = getattr(manager, '_hdsIconFoto', None)
		if stare is None or stare.inchis:
			stare = manager._hdsIconFoto = Fotografie(manager, original)
		return stare.cale(item)
	cale._hdsIconOriginal = original
	cale.__name__, cale.__doc__ = original.__name__, original.__doc__
	clasa.getIconPathFromAAueue = cale
	print('[HdsIconPluginuri] calea copertii se citeste pe lucrator')
	return True
