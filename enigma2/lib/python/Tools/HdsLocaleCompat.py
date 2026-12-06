# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Catalog absent intr-un plugin cunoscut: textele sursa raman utilizabile."""
import gettext
import os
import sys
from collections import OrderedDict
from copy import copy
from errno import ENOENT
from hashlib import sha256
from threading import RLock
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


def invalideaza():
	"""O recitire ceruta explicit nu poate fi anulata de un I/O deja pornit."""
	global _generatie
	with _lacat:
		_generatie += 1
		_cataloage.clear()


def _context(domain, args, kwargs):
	# Argumentele neobisnuite raman la original, inclusiv codeset (scos din Python modern).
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
	# Directorul relativ depinde de cwd; find si open primesc aceeasi cale absoluta.
	if not os.path.isabs(directory):
		directory = os.path.join(os.getcwd(), directory)
	return (domain, directory, tuple(languages), cls), fallback


def _copie(catalog):
	"""Fiecare apel isi poate modifica propriul lant de rezerva, ca in gettext."""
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
	acum = monotonic()
	with _lacat:
		gasit = _cataloage.get(cheie)
		if gasit is not None and acum < gasit[0]:
			_cataloage.move_to_end(cheie)
			catalog = gasit[1]
			generatie = None
		else:
			_cataloage.pop(cheie, None)
			gasit = None
			generatie = _generatie
	if generatie is None:
		return _copie(catalog)
	domain, directory, languages, cls = cheie
	cai = gettext.find(domain, directory, languages, all=True)
	# Nu folosim memoria privata gettext: aceasta nu observa un MO inlocuit pe aceeasi cale.
	catalog = None
	for cale in cai:
		nou = _copie(_fisier(cale, cls, generatie))
		if catalog is None:
			catalog = nou
		else:
			catalog.add_fallback(nou)
	termen = monotonic() + _TERMEN
	with _lacat:
		if generatie == _generatie and _cataloage.get(cheie) is gasit:
			_cataloage[cheie] = (termen, catalog)
			_cataloage.move_to_end(cheie)
			while len(_cataloage) > _MAX_CATALOAGE:
				_cataloage.popitem(last=False)
	return _copie(catalog)


def _fisier(cale, cls, generatie):
	"""Acelasi MO imparte dictionarul verificat intre contexte, fara reparsare la termen."""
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
				return original(domain, *args, **kwargs)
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
