# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""A selection missing from the file manager returns to a real directory."""
import errno
import os
import stat
from functools import wraps

ALIASE = {"/hdd": "/media"}


def _normal(cale):
	return os.path.normcase(os.path.abspath(os.fsdecode(cale)))


def _director(cale):
	return isinstance(cale, str) and os.path.isabs(cale) and os.path.isdir(cale)


def _locActual(curent, selectie):
	alias = ALIASE.get(_normal(selectie))
	if _director(alias):
		return alias
	if _director(curent):
		return curent
	cale = os.path.dirname(selectie)
	for unused in range(128):
		if _director(cale):
			return cale
		parinte = os.path.dirname(cale)
		if parinte == cale:
			break
		cale = parinte
	return None


def _anunta(ecran):
	try:
		from Screens.HdsAnuntRetea import arata
		arata(ecran.session, _("Ținta aleasă nu mai este disponibilă. Lista a fost reîmprospătată."),
			"hds-dreamexplorer-lista", durata_ms=4000)
	except Exception as exc:
		print("[HdsDosarPlugin] Mesajul nu este disponibil: %s" % type(exc).__name__)


def _reface(ecran, lista, curent, selectie):
	loc = _locActual(curent, selectie)
	if loc is None:
		return False
	lista.changeDir(os.path.join(loc, ""))
	ecran.updateLocationInfo()
	print("[HdsDosarPlugin] DreamExplorer: selectie disparuta sau schimbata, director real reimprospatat.")
	_anunta(ecran)
	return True


def _eroareDirecta(eroare, original):
	cadru = eroare.__traceback__
	while cadru is not None and cadru.tb_next is not None:
		cadru = cadru.tb_next
	return cadru is not None and cadru.tb_frame.f_code is getattr(original, "__code__", None)


def adapteaza(modul):
	cls = getattr(modul, "DreamExplorerII", None)
	original = getattr(cls, "ok", None)
	if not isinstance(cls, type) or not callable(original) or not callable(getattr(cls, "updateLocationInfo", None)) \
			or getattr(original, "hdsDosarActual", False):
		return False

	@wraps(original)
	def ok(self, *args, **kwargs):
		try:
			lista = self["filelist"]
			ales, curent = lista.getFilename(), lista.getCurrentDirectory()
			dosar = bool(lista.canDescent())
		except (AttributeError, KeyError, TypeError):
			return original(self, *args, **kwargs)
		if ales in (None, ""):
			return original(self, *args, **kwargs) if dosar else None
		try:
			ales = os.fsdecode(ales)
			cale = ales if os.path.isabs(ales) else os.path.join(curent, ales)
			if not os.path.isabs(cale):
				return original(self, *args, **kwargs)
		except (TypeError, ValueError):
			return original(self, *args, **kwargs)
		try:
			info = os.stat(cale)
		except OSError as exc:
			if exc.errno in (errno.ENOENT, errno.ENOTDIR) and _reface(self, lista, curent, cale):
				return None
			return original(self, *args, **kwargs)
		if stat.S_ISDIR(info.st_mode) and not dosar:
			lista.changeDir(os.path.join(cale, ""), select=curent)
			self.updateLocationInfo()
			return None
		if dosar and not stat.S_ISDIR(info.st_mode) and _reface(self, lista, curent, cale):
			return None
		try:
			return original(self, *args, **kwargs)
		except OSError as exc:
			# A disappearance between check and original call: rebuilds only the list, does not repeat the action.
			if exc.errno in (errno.ENOENT, errno.ENOTDIR) and _eroareDirecta(exc, original) and isinstance(exc.filename, (str, bytes)) and \
					_normal(exc.filename) == _normal(cale) and _reface(self, lista, curent, cale):
				return None
			raise

	ok.hdsDosarActual = True
	cls.ok = ok
	return True
