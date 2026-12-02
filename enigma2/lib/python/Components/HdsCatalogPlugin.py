# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Catalogul extern se deschide numai dupa primirea datelor si a selectiei reale."""
from functools import wraps


def _mesaj(ecran):
	try:
		ecran["info"].setText(_("Se incarca lista de categorii. Asteptati."))
	except (KeyError, AttributeError):
		pass


def _catalog(ecran):
	document = getattr(ecran, "xmlparse", None)
	return (getattr(document, "documentElement", None) is not None
		and callable(getattr(document, "getElementsByTagName", None))
		and bool(getattr(ecran, "names", ())))


def _selectie(ecran):
	if not _catalog(ecran):
		return False
	curent = ecran["list"].getCurrent()
	return isinstance(curent, str) and curent in getattr(ecran, "names", ())


def _descarcare(original):
	@wraps(original)
	def incarca(self, *args, **kwargs):
		if getattr(self, "_hdsCatalogInCurs", False):
			return None
		self._hdsCatalogInCurs = True
		self._hdsCatalogPregatit = False
		try:
			return original(self, *args, **kwargs)
		except BaseException:
			self._hdsCatalogInCurs = False
			raise
	return incarca


def _raspuns(original, bun):
	@wraps(original)
	def raspuns(self, *args, **kwargs):
		self._hdsCatalogPregatit = False
		try:
			rezultat = original(self, *args, **kwargs)
			if bun:
				self._hdsCatalogPregatit = _catalog(self)
			return rezultat
		finally:
			self._hdsCatalogInCurs = False
	return raspuns


def _deschidere(original):
	@wraps(original)
	def deschide(self, *args, **kwargs):
		if getattr(self, "_hdsCatalogInCurs", False):
			_mesaj(self)
			return None
		if getattr(self, "_hdsCatalogPregatit", True) and _selectie(self):
			return original(self, *args, **kwargs)
		_mesaj(self)
		return self.downloadxmlpage()
	return deschide


def adapteaza(modul):
	clasa = getattr(modul, "AddonsGroups", None)
	nume = ("downloadxmlpage", "_gotPageLoad", "errorLoad", "okClicked")
	if not isinstance(clasa, type) or not all(callable(getattr(clasa, cheie, None)) for cheie in nume):
		return False
	if getattr(clasa.okClicked, "hdsCatalogPlugin", False):
		return False
	clasa.downloadxmlpage = _descarcare(clasa.downloadxmlpage)
	clasa._gotPageLoad = _raspuns(clasa._gotPageLoad, True)
	clasa.errorLoad = _raspuns(clasa.errorLoad, False)
	clasa.okClicked = _deschidere(clasa.okClicked)
	clasa.okClicked.hdsCatalogPlugin = True
	return True
