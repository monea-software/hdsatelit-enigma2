# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Clipul decorativ optional nu impiedica meniul unui plugin sa porneasca."""
import builtins
import errno
import os
import sys
import threading

_PLUGIN = "Plugins.Extensions.XKlass.plugin"
_MENIU = "Plugins.Extensions.XKlass.startmenu"
_cautator = [None]


def _aceeasiCale(a, b):
	try:
		return os.path.normcase(os.path.abspath(os.fsdecode(a))) == os.path.normcase(os.path.abspath(os.fsdecode(b)))
	except (TypeError, ValueError):
		return False


class _OsLocal:
	def __init__(self, original, video):
		self.original, self.video = original, video

	def __getattr__(self, nume):
		return getattr(self.original, nume)

	def listdir(self, cale="."):
		try:
			return self.original.listdir(cale)
		except OSError as exc:
			if exc.errno not in (errno.ENOENT, errno.ENOTDIR, errno.EACCES, errno.EPERM) or not _aceeasiCale(cale, self.video):
				raise
			print("[HdsIntroPlugin] XKlass: dosarul clipurilor de introducere nu este disponibil.")
			return []


def _clipExistent(cale, video):
	try:
		cale = os.fspath(cale)
		return isinstance(cale, str) and _aceeasiCale(os.path.dirname(cale), video) and \
			os.path.splitext(cale)[1] in (".mp4", ".avi", ".mkv") and os.path.isfile(cale) and \
			os.path.getsize(cale) > 0 and os.access(cale, os.R_OK)
	except (OSError, TypeError, ValueError):
		return False


class _IntroLocal:
	def __init__(self, cfg, video):
		self.cfg, self.video, self.notificat = cfg, video, False
		self.selectie, self.posibil = object(), False

	@property
	def value(self):
		cerut = bool(self.cfg.introvideo.value)
		if cerut:
			selectie = self.cfg.introvideoselection.value
			if selectie != self.selectie:
				self.selectie, self.posibil = selectie, _clipExistent(selectie, self.video)
		# Dupa pornirea clipului, stergerea fisierului nu anuleaza ramura care revine la canal.
		# O alta selectie sau un nou import al meniului verifica din nou disponibilitatea.
		if cerut and not self.posibil and not self.notificat:
			print("[HdsIntroPlugin] XKlass: clip indisponibil; meniul ramane activ, setarea este pastrata.")
		self.notificat = cerut and not self.posibil
		return cerut and self.posibil

	@value.setter
	def value(self, valoare):
		self.cfg.introvideo.value = valoare

	def __getattr__(self, nume):
		return getattr(self.cfg.introvideo, nume)


class _CfgLocal:
	def __init__(self, cfg, video):
		object.__setattr__(self, "_cfg", cfg)
		object.__setattr__(self, "_intro", _IntroLocal(cfg, video))

	def __getattr__(self, nume):
		return self._intro if nume == "introvideo" else getattr(self._cfg, nume)

	def __setattr__(self, nume, valoare):
		setattr(self._cfg, nume, valoare)


def _adapteazaMeniu(modul, video):
	cfg = getattr(modul, "cfg", None)
	if cfg is None or isinstance(cfg, _CfgLocal):
		return
	if hasattr(getattr(cfg, "introvideo", None), "value") and hasattr(getattr(cfg, "introvideoselection", None), "value"):
		modul.cfg = _CfgLocal(cfg, video)


class _Incarcator:
	def __init__(self, original, nume, video):
		self.original, self.nume, self.video = original, nume, video

	def __getattr__(self, nume):
		return getattr(self.original, nume)

	def create_module(self, spec):
		return self.original.create_module(spec) if hasattr(self.original, "create_module") else None

	def exec_module(self, modul):
		if self.nume == _PLUGIN:
			existent = modul.__dict__.get("__builtins__", builtins)
			valori = dict(existent if isinstance(existent, dict) else vars(existent))
			importa = valori.get("__import__", builtins.__import__)
			importa = getattr(importa, "hdsIntroOriginal", importa)
			proxy = _OsLocal(os, self.video)

			def importLocal(nume, globals=None, locals=None, fromlist=(), level=0):
				rezultat = importa(nume, globals, locals, fromlist, level)
				if nume == "os" and level == 0 and (globals or {}).get("__name__") == _PLUGIN:
					return proxy
				return rezultat

			importLocal.hdsIntroOriginal = importa
			valori["__import__"] = importLocal
			modul.__dict__["__builtins__"] = valori
		self.original.exec_module(modul)
		if self.nume == _MENIU:
			_adapteazaMeniu(modul, self.video)


class _Cautator:
	def __init__(self, radacina):
		self.radacina, self.local = radacina, threading.local()

	def find_spec(self, nume, cale=None, tinta=None):
		if nume not in (_PLUGIN, _MENIU) or getattr(self.local, "activ", False):
			return None
		self.local.activ = True
		try:
			for finder in tuple(sys.meta_path):
				if finder is self or not hasattr(finder, "find_spec"):
					continue
				spec = finder.find_spec(nume, cale, tinta)
				if spec is not None:
					origin = getattr(spec, "origin", None)
					loader = getattr(spec, "loader", None)
					if isinstance(origin, str) and origin.endswith((".py", ".pyc")) and \
							os.path.realpath(os.path.dirname(origin)) == os.path.realpath(self.radacina) and \
							loader is not None and hasattr(loader, "exec_module") and hasattr(loader, "get_code"):
						spec.loader = _Incarcator(loader, nume, os.path.join(self.radacina, "video"))
					return spec
		finally:
			self.local.activ = False
		return None


def pregateste(categorie, nume, cale):
	if (categorie, nume) != ("Extensions", "XKlass") or not isinstance(cale, str) or not os.path.isabs(cale) or \
			not str(cale).replace("\\", "/").rstrip("/").endswith("/Plugins/Extensions/XKlass"):
		return False
	if _cautator[0] is None:
		_cautator[0] = _Cautator(cale)
	else:
		_cautator[0].radacina = cale
	if _cautator[0] not in sys.meta_path:
		sys.meta_path.insert(0, _cautator[0])
	meniu = sys.modules.get(_MENIU)
	if meniu is not None and os.path.realpath(os.path.dirname(getattr(meniu, "__file__", ""))) == os.path.realpath(cale):
		_adapteazaMeniu(meniu, os.path.join(cale, "video"))
	return True
