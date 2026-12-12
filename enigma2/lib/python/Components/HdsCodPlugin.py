# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Identitatea codului extern deja incarcat; citeste numai metadatele fisierelor."""
import os
import sys
import weakref


def _extern(categorie, nume):
	try:
		from Components.HdsPluginExtern import pluginDinCale
		return pluginDinCale("/Plugins/%s/%s/plugin.py" % (categorie, nume)) is not None
	except (ImportError, AttributeError):
		return False


def _stare(cale):
	try:
		s = os.stat(cale)
		return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns
	except OSError:
		return None


class RegistruCodPlugin:
	"""Un modul inlocuit explicit nu este confundat cu obiectul vechi din memorie."""
	def __init__(self, extern=None, module=None):
		self.extern = _extern if extern is None else extern
		self.module = sys.modules if module is None else module
		self.incarcate = {}

	def retine(self, categorie, nume, modul, dosar):
		cheie = categorie + "/" + nume
		if not self.extern(categorie, nume):
			self.incarcate.pop(cheie, None)
			return
		prefix = "Plugins.%s.%s" % (categorie, nume)
		principal = prefix + ".plugin"
		try:
			referinta = weakref.ref(modul)
		except TypeError:
			return
		baza = os.path.normcase(os.path.realpath(dosar))
		fisiere = {}
		vechi = self.incarcate.get(cheie)
		if vechi is not None and vechi[0]() is modul:
			for identificator, intrare in vechi[1].items():
				obiect = intrare[0]()
				if obiect is not None and obiect is self.module.get(identificator):
					fisiere[identificator] = intrare
		candidati = [(principal, modul)] + sorted((n, m) for n, m in tuple(self.module.items())
			if n != principal and (n == prefix or n.startswith(prefix + ".")))[:255]
		for identificator, obiect in candidati:
			if identificator in fisiere or len(fisiere) >= 256:
				continue
			cale = getattr(obiect, "__file__", None)
			if not isinstance(cale, str):
				continue
			cale = os.path.normcase(os.path.realpath(cale))
			try:
				if os.path.commonpath((baza, cale)) != baza:
					continue
				ref = weakref.ref(obiect)
			except (TypeError, ValueError):
				continue
			stare = _stare(cale)
			if stare is not None:
				fisiere[identificator] = ref, cale, stare
		if fisiere:
			if len(self.incarcate) >= 1024 and cheie not in self.incarcate:
				self.incarcate.pop(next(iter(self.incarcate)))
			amanat = bool(vechi is not None and vechi[0]() is modul and len(vechi) > 2 and vechi[2])
			self.incarcate[cheie] = referinta, fisiere, amanat

	def amana(self, categorie, nume, modul):
		cheie = categorie + "/" + nume
		vechi = self.incarcate.get(cheie)
		principal = "Plugins.%s.%s.plugin" % (categorie, nume)
		if modul is None or vechi is None or vechi[0]() is not modul or self.module.get(principal) is not modul:
			return False
		self.incarcate[cheie] = vechi[0], vechi[1], True
		return True

	def schimbat(self, categorie, nume):
		vechi = self.incarcate.get(categorie + "/" + nume)
		principal = "Plugins.%s.%s.plugin" % (categorie, nume)
		if vechi is None or vechi[0]() is None or vechi[0]() is not self.module.get(principal):
			return False
		if len(vechi) > 2 and vechi[2]:
			return True
		for identificator, (referinta, cale, stare) in vechi[1].items():
			obiect = referinta()
			if obiect is not None and obiect is self.module.get(identificator):
				if _stare(cale) != stare:
					return True
		return False
