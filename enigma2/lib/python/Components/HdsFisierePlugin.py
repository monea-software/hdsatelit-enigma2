# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Citiri repetate ale resurselor locale, numai pentru apelantii observati."""
import codecs
import io
import os
import sys
import threading
import time

_isfileOriginal = getattr(os.path.isfile, '_hdsOriginalFisier', os.path.isfile)
_codecsOriginal = getattr(codecs.open, '_hdsOriginalFisier', codecs.open)
_statCache = {}
_texte = {}
_ocupat = False


def _apelant(modul, functie):
	if threading.get_ident() != threading.main_thread().ident:
		return False
	cadru = sys._getframe(1)
	try:
		for _ in range(16):
			if cadru is None:
				break
			if cadru.f_globals.get('__name__') == modul and cadru.f_code.co_name == functie:
				return True
			cadru = cadru.f_back
	finally:
		del cadru
	return False


def _isfile(cale):
	if not isinstance(cale, str) or not cale.lower().endswith('.png') or not _apelant('Components.Renderer.g17RefTV', 'findPicon'):
		return _isfileOriginal(cale)
	resolver = sys.modules.get('Tools.PiconResolver')
	if resolver is not None and hasattr(resolver, 'fisier_memorat') and resolver.fisier_memorat(cale):
		return True
	acum = time.monotonic()
	v = _statCache.get(cale)
	if v is not None and 0 <= acum - v[0] < 2.0:
		return v[1]
	rez = _isfileOriginal(cale)
	if len(_statCache) >= 512:
		_statCache.clear()
	_statCache[cale] = (time.monotonic(), rez)
	return rez


def _semn(cale):
	s = os.stat(cale)
	return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def _deschide(filename, mode='r', encoding=None, errors='strict', buffering=-1):
	if (mode in ('r', 'rt') and encoding == 'utf-8' and errors == 'strict'
		and _apelant('Plugins.Extensions.LinuxsatPanel.plugin', '__init__')):
		v = _texte.get(filename)
		if v is not None:
			try:
				if _semn(filename) == v[0]:
					return io.StringIO(v[1])
			except OSError:
				pass
	return _codecsOriginal(filename, mode, encoding, errors, buffering)


def pregateste(modul, fir=None):
	global _ocupat
	if modul.__name__ != 'Plugins.Extensions.LinuxsatPanel.plugin' or _ocupat:
		return False
	try:
		radacina = os.path.abspath(os.path.dirname(modul.__file__))
		cale = os.path.abspath(os.path.join(modul.skin_path, 'AboutLSS.xml'))
		if os.path.commonpath((radacina, cale)) != radacina:
			return False
	except (AttributeError, TypeError, ValueError):
		return False
	_ocupat = True
	def citeste():
		global _ocupat
		try:
			semn = _semn(cale)
			if semn[2] > 512 * 1024:
				return
			with open(cale, 'rb') as f:
				date = f.read(512 * 1024 + 1)
			if len(date) == semn[2] and _semn(cale) == semn:
				if len(_texte) >= 4:
					_texte.clear()
				_texte[cale] = (semn, date.decode('utf-8'))
		except (OSError, UnicodeError):
			pass
		finally:
			_ocupat = False
	try:
		if fir is None:
			import _thread
			fir = lambda f: _thread.start_new_thread(f, ())
		fir(citeste)
	except Exception:
		_ocupat = False
		return False
	return True


def instaleaza(modul=None):
	if not getattr(os.path.isfile, '_hdsOriginalFisier', None):
		_isfile._hdsOriginalFisier = _isfileOriginal
		os.path.isfile = _isfile
	if not getattr(codecs.open, '_hdsOriginalFisier', None):
		_deschide._hdsOriginalFisier = _codecsOriginal
		codecs.open = _deschide
	if modul is not None:
		# Acopera si aliasul importat inaintea instalarii, fara alte schimbari in modul.
		for nume, valoare in tuple(vars(modul).items()):
			if valoare is _isfileOriginal:
				setattr(modul, nume, _isfile)
