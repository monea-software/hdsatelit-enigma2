# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Keep source strings usable for undecodable catalogs and known missing domains."""
import gettext
import os
import sys
from collections import OrderedDict
from copy import copy
from errno import ENOENT
from hashlib import sha256
from threading import Condition, Event, RLock, Thread, current_thread
from time import monotonic

_CATALOAGE = {"barryallen": "Plugins.Extensions.BarryAllen"}
_anuntate = set()
_cataloage = OrderedDict()
_fisiere = OrderedDict()
_lacat = RLock()
_generatie = 0
_TERMEN = 5.0
_MAX_CATALOAGE = 64
_PARAMETRI = ("localedir", "languages", "class_", "fallback")
_GNU_STANDARD = gettext.GNUTranslations
_conditie = Condition(_lacat)
_pregatiri = OrderedDict()
_erori = OrderedDict()
_inLucru = None
_fir = None


def invalideaza():
	"""An explicitly requested re-read cannot be canceled by an already started I/O."""
	global _generatie
	with _lacat:
		_generatie += 1
		_cataloage.clear()
		_erori.clear()
		for lucrare in _pregatiri.values():
			lucrare["gata"].set()
		_pregatiri.clear()
		_conditie.notify_all()


def pregateste(domain, *args, **kwargs):
	"""Schedules known context, without I/O on caller; Event signals end.

	An atypical context is not moved to another thread (None). Signal does not
	guarantee success: translation keeps exception, fallback, and caller verification.
	"""
	context = _context(domain, args, kwargs)
	if context is None or context[0][3] is not _GNU_STANDARD:
		return None
	return _programeaza(context[0], monotonic())


def _programeaza(cheie, cand, generatie=None):
	global _fir
	with _conditie:
		if generatie is not None and generatie != _generatie:
			return None
		if _inLucru is not None and _inLucru["cheie"] == cheie and _inLucru["generatie"] == _generatie:
			return _inLucru["gata"]
		lucrare = _pregatiri.get(cheie)
		if lucrare is None:
			lucrare = dict(cheie=cheie, generatie=_generatie, cand=cand, gata=Event())
			_pregatiri[cheie] = lucrare
		else:
			lucrare["cand"] = min(cand, lucrare["cand"])
			_pregatiri.move_to_end(cheie)
		while len(_pregatiri) > _MAX_CATALOAGE:
			_pregatiri.popitem(last=False)[1]["gata"].set()
		if _fir is None:
			_fir = Thread(target=_pregatesteFundal, name="HdsLocale", daemon=True)
			try:
				_fir.start()
			except (RuntimeError, OSError):
				_fir = None
				for asteapta in _pregatiri.values():
					asteapta["gata"].set()
				_pregatiri.clear()
				return None
		_conditie.notify_all()
		return lucrare["gata"]


def _pregatesteFundal():
	global _fir, _inLucru
	try:
		while True:
			with _conditie:
				if not _pregatiri:
					return
				cheie, lucrare = min(_pregatiri.items(), key=lambda item: item[1]["cand"])
				pauza = lucrare["cand"] - monotonic()
				if pauza > 0:
					_conditie.wait(pauza)
					continue
				_pregatiri.pop(cheie)
				_inLucru = lucrare
				gasit = _cataloage.get(cheie)
			try:
				_incarca(cheie, lucrare["generatie"], gasit)
			except Exception as eroare:
				# Preparation exception is delivered to caller, never expired catalog.
				with _conditie:
					if lucrare["generatie"] == _generatie and _cataloage.get(cheie) is gasit:
						_cataloage.pop(cheie, None)
						_erori[cheie] = (monotonic() + _TERMEN, eroare.with_traceback(None))
						while len(_erori) > _MAX_CATALOAGE:
							_erori.popitem(last=False)
			finally:
				with _conditie:
					_inLucru = None
					lucrare["gata"].set()
					_conditie.notify_all()
	finally:
		with _conditie:
			_fir = None
			# A request may arrive between the last check and thread exit.
			if _pregatiri:
				cheie, lucrare = next(iter(_pregatiri.items()))
				_programeaza(cheie, lucrare["cand"])


def _context(domain, args, kwargs):
	# Unusual arguments remain at original, including codeset (removed from modern Python).
	if type(domain) is not str or len(args) > len(_PARAMETRI):
		return None
	date = dict(zip(_PARAMETRI, (None, None, None, False)))
	for index, value in enumerate(args):
		date[_PARAMETRI[index]] = value
	for name, value in kwargs.items():
		if name not in date or name in _PARAMETRI[:len(args)]:
			return None
		date[name] = value
	directory, languages, cls, fallback = (date[n] for n in _PARAMETRI)
	if directory is None:
		directory = gettext._default_localedir
	if type(directory) is not str or type(fallback) is not bool:
		return None
	if languages is None:
		languages = []
		for name in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
			value = os.environ.get(name)
			if value:
				languages = value.split(":")
				break
		if "C" not in languages:
			languages.append("C")
	if type(languages) not in (list, tuple) or any(type(n) is not str for n in languages):
		return None
	if cls is None:
		cls = gettext.GNUTranslations
	if type(cls) is not type or not issubclass(cls, gettext.NullTranslations):
		return None
	# Relative directory depends on cwd; find and open receive the same absolute path.
	if not os.path.isabs(directory):
		directory = os.path.join(os.getcwd(), directory)
	return (domain, directory, tuple(languages), cls), fallback


def _copie(catalog):
	"""Each call can modify its own fallback chain, as in gettext."""
	if catalog is None:
		return None
	copii = {}
	nod = catalog
	while nod is not None and id(nod) not in copii:
		copii[id(nod)] = copy(nod)
		nod = nod._fallback
	nod = catalog
	legate = set()
	while nod is not None and id(nod) not in legate:
		legate.add(id(nod))
		urmator = nod._fallback
		copii[id(nod)]._fallback = copii[id(urmator)] if urmator is not None else None
		nod = urmator
	return copii[id(catalog)]


def _catalog(cheie):
	with _conditie:
		while True:
			acum = monotonic()
			gasit = _cataloage.get(cheie)
			if gasit is not None and acum < gasit[0]:
				_cataloage.move_to_end(cheie)
				catalog = gasit[1]
				generatie = None
				generatie_hit = _generatie
				break
			lucrare = _inLucru
			if (lucrare is not None and lucrare["cheie"] == cheie and
				lucrare["generatie"] == _generatie and current_thread() is not _fir):
				# If preparation did not finish by deadline, we do not serve the old result.
				_conditie.wait()
				continue
			_cataloage.pop(cheie, None)
			eroare = _erori.pop(cheie, None)
			if eroare is not None and acum < eroare[0]:
				raise eroare[1]
			gasit = None
			generatie = _generatie
			break
	if generatie is None:
		if cheie[3] is _GNU_STANDARD:
			_programeaza(cheie, gasit[0] - min(1.0, _TERMEN / 2), generatie_hit)
		return _copie(catalog)
	catalog = _incarca(cheie, generatie, gasit)
	with _lacat:
		actual = _cataloage.get(cheie)
		if generatie == _generatie and actual is not None and cheie[3] is _GNU_STANDARD:
			_programeaza(cheie, actual[0] - min(1.0, _TERMEN / 2))
	return _copie(catalog)


def _incarca(cheie, generatie, gasit):
	domain, directory, languages, cls = cheie
	cai = gettext.find(domain, directory, languages, all=True)
	# We do not use private gettext memory: it does not notice an MO replaced on the same path.
	catalog = None
	for cale in cai:
		try:
			nou = _copie(_fisier(cale, cls, generatie))
		except UnicodeDecodeError:
			# One broken MO must not discard the other requested languages.
			if cls is not _GNU_STANDARD:
				raise
			continue
		if catalog is None:
			catalog = nou
		else:
			catalog.add_fallback(nou)
	if cai and catalog is None:
		# Files were found but none decoded. Keep the missing-domain policy separate.
		catalog = gettext.NullTranslations()
	termen = monotonic() + _TERMEN
	with _lacat:
		if generatie == _generatie and _cataloage.get(cheie) is gasit:
			_erori.pop(cheie, None)
			_cataloage[cheie] = (termen, catalog)
			_cataloage.move_to_end(cheie)
			while len(_cataloage) > _MAX_CATALOAGE:
				_cataloage.popitem(last=False)
	return catalog


def _fisier(cale, cls, generatie):
	"""Same MO shares the verified dictionary between contexts, without re-parsing at deadline."""
	cheie = (cls, os.path.abspath(cale))
	with _lacat:
		inainte = _fisiere.get(cheie)
	with open(cale, "rb") as stream:
		amprenta = sha256(stream.read()).digest()
		if inainte is not None and inainte[0] == amprenta:
			catalog = inainte[1]
		else:
			stream.seek(0)
			catalog = cls(stream)
	with _lacat:
		if generatie == _generatie:
			actual = _fisiere.get(cheie)
			if actual is not None and actual[0] == amprenta:
				catalog = actual[1]
				_fisiere.move_to_end(cheie)
			elif actual is inainte:
				_fisiere[cheie] = (amprenta, catalog)
				_fisiere.move_to_end(cheie)
				while len(_fisiere) > _MAX_CATALOAGE:
					_fisiere.popitem(last=False)
	return catalog


def instaleaza():
	if getattr(gettext.translation, "_hds_catalog", False) is True:
		return False
	original = gettext.translation
	standard = (getattr(original, "__globals__", None) is vars(gettext) and
		getattr(original, "__name__", None) == "translation")
	invalideaza()

	def traducere(domain, *args, **kwargs):
		try:
			context = _context(domain, args, kwargs) if standard else None
			if context is None:
				try:
					return original(domain, *args, **kwargs)
				except UnicodeDecodeError:
					return gettext.NullTranslations()
			catalog = _catalog(context[0])
			if catalog is not None:
				return catalog
			if context[1]:
				return gettext.NullTranslations()
			raise FileNotFoundError(ENOENT, "No translation file found for domain", domain)
		except FileNotFoundError:
			prefix = _CATALOAGE.get(domain)
			apelant = sys._getframe(1).f_globals.get("__name__", "")
			if not prefix or not (apelant == prefix or apelant.startswith(prefix + ".")):
				raise
			if domain not in _anuntate:
				_anuntate.add(domain)
				print("[HdsLocaleCompat] Catalogul %s lipseste; se folosesc textele sursa." % domain)
			return gettext.NullTranslations()

	traducere._hds_catalog = True
	gettext.translation = traducere
	return True
