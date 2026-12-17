# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Scrierea cache-ului de import pe lucrator; codul modulului se executa pe apelant.

CPython valideaza in continuare continutul .pyc si face scrierea atomica.
Numai cache-ul optional este amanat, nu salvarile aplicatiei sau py_compile.
"""
import _thread

MAX_OCTETI = 4 * 1024 * 1024
MAX_CERERI = 256
_zavor = _thread.allocate_lock()
_cereri = {}
_octeti = 0
_generatie = 0
_pornit = False
_original = None
_interfata = None
_clasa = None


def invalideaza():
	global _generatie, _octeti
	with _zavor:
		_generatie += 1
		_cereri.clear()
		_octeti = 0


def _lucreaza():
	global _pornit, _octeti
	while True:
		with _zavor:
			if not _cereri:
				_pornit = False
				return
			cale = next(iter(_cereri))
			loader, sursa, date, generatie = _cereri.pop(cale)
			_octeti -= len(date)
		try:
			if generatie == _generatie:
				_original(loader, sursa, cale, date)
		except Exception as e:
			# Cache-ul poate lipsi fara sa schimbe rezultatul importului.
			print("[HdsCachePython] scriere cache: %s" % type(e).__name__)


def _scrie(loader, sursa, cale, date):
	global _pornit, _octeti
	if type(loader) is not _clasa or _thread.get_ident() != _interfata:
		return _original(loader, sursa, cale, date)
	marime = len(date)
	if marime > MAX_OCTETI:
		return
	with _zavor:
		veche = _cereri.get(cale)
		octeti = _octeti - (len(veche[2]) if veche else 0) + marime
		if octeti > MAX_OCTETI or (veche is None and len(_cereri) >= MAX_CERERI):
			return
		_cereri[cale] = (loader, sursa, date, _generatie)
		_octeti = octeti
		if not _pornit:
			_pornit = True
			try:
				_thread.start_new_thread(_lucreaza, ())
			except Exception:
				_pornit = False
				_cereri.clear()
				_octeti = 0


def instaleaza():
	global _original, _interfata, _clasa
	if _original is not None:
		return False
	from importlib.machinery import SourceFileLoader
	_clasa = SourceFileLoader
	_original = SourceFileLoader._cache_bytecode
	_interfata = _thread.get_ident()
	SourceFileLoader._cache_bytecode = _scrie
	return True
