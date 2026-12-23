# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""External catalog opens only after receiving data and the actual selection."""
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


def _listeVpn():
	from Components import HdsVpn
	HdsVpn.listePentruPanou()


def _categorieVpn(ecran, selectie, original, args, kwargs):
	# Serialize the index refresh with the panel's own opkg install.
	# Re-check the screen and selection after the asynchronous operation.
	from twisted.internet.threads import deferToThread
	if getattr(ecran, "_hdsListeVpn", False):
		return
	document = ecran.xmlparse

	def inchis():
		ecran._hdsListeVpn = False

	def gata(rezultat):
		if not ecran._hdsListeVpn:
			return
		inchis()
		if inchis in ecran.onClose:
			ecran.onClose.remove(inchis)
		if (getattr(ecran, "xmlparse", None) is document and getattr(ecran, "_hdsCatalogPregatit", True)
				and _selectie(ecran) and ecran["list"].getCurrent() == selectie):
			original(ecran, *args, **kwargs)

	ecran.onClose.append(inchis)
	ecran._hdsListeVpn = True
	_mesaj(ecran)
	try:
		deferToThread(_listeVpn).addBoth(gata)
	except Exception:
		ecran.onClose.remove(inchis)
		raise


def _deschidere(original):
	@wraps(original)
	def deschide(self, *args, **kwargs):
		if getattr(self, "_hdsCatalogInCurs", False):
			_mesaj(self)
			return None
		if getattr(self, "_hdsCatalogPregatit", True) and _selectie(self):
			selectie = self["list"].getCurrent()
			if "vpn" in selectie.lower() and isinstance(getattr(self, "onClose", None), list):
				try:
					return _categorieVpn(self, selectie, original, args, kwargs)
				except Exception as eroare:
					self._hdsListeVpn = False
					print("[HdsCatalogPlugin] VPN:", type(eroare).__name__)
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
