# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Keep optional file inventories and temporary download caches usable."""
import builtins
import errno
import os
import sys
import threading

_MODUL = 'Plugins.Extensions.xtraEvent.xtra'
_DESCARCARE = 'Plugins.Extensions.xtraEvent.download'
_CACHE_XTRA = '/tmp/xtraEvent'
_DOSARE_XTRA = ('poster', 'backdrop', 'banner', 'infos', 'logo', 'casts',
	'noinfos', 'infosomdb', 'infossterne', 'infosomdbsterne', 'infosomdbrated')
_M3U = 'Plugins.Extensions.m2b.plugin'
_TINTE = {('Extensions', 'xtraEvent'): (_MODUL, _DESCARCARE), ('Extensions', 'm2b'): (_M3U,)}
_cautator = [None]


def _acelasiDirector(cale, globale, nume=_MODUL):
	try:
		if nume == _M3U:
			ales = globale['config'].plugins.m2b.path.value
			declarat = ales
		elif nume == _MODUL:
			ales = globale['config'].plugins.xtraEvent.EMCloc.value
			declarat = globale.get('pathMovie')
		else:
			return False
		if not isinstance(ales, str) or not isinstance(declarat, str) or not isinstance(cale, (str, bytes, os.PathLike)):
			return False
		cale = os.fsdecode(cale)
		if not all(os.path.isabs(x) for x in (cale, ales, declarat)):
			return False
		return len({os.path.normcase(os.path.abspath(x)) for x in (cale, ales, declarat)}) == 1
	except (AttributeError, KeyError, TypeError, ValueError):
		return False


def _refaceCacheXtra(cale):
	# The download worker can run before setup or after a temporary cache purge.
	parinte, dosar = os.path.split(os.fsdecode(cale).rstrip('/' + os.sep))
	if parinte != _CACHE_XTRA or dosar not in _DOSARE_XTRA:
		return False
	if os.mkdir not in os.supports_dir_fd:
		if os.path.islink(parinte):
			return False
		os.makedirs(os.path.join(parinte, dosar), exist_ok=True)
		return True
	# Bind creation to the actual cache directory even if its path changes.
	os.makedirs(parinte, exist_ok=True)
	fd = os.open(parinte, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
	try:
		os.mkdir(dosar, dir_fd=fd)
	except FileExistsError:
		pass  # Another worker may have created it. The caller lists it again.
	finally:
		os.close(fd)
	return True


class _OsLocal:
	def __init__(self, original, globale, nume=_MODUL):
		self.original, self.globale, self.nume = original, globale, nume

	def __getattr__(self, nume):
		return getattr(self.original, nume)

	def listdir(self, cale='.'):
		try:
			return self.original.listdir(cale)
		except OSError as exc:
			if exc.errno != errno.ENOENT:
				raise
			if self.nume == _DESCARCARE and _refaceCacheXtra(cale):
				return self.original.listdir(cale)
			if _acelasiDirector(cale, self.globale, self.nume):
				return []
			raise


def _dupaImport(modul, nume):
	if getattr(modul, 'os', None) is os:
		modul.os = _OsLocal(os, vars(modul), nume)
	if nume != _M3U:
		return
	try:
		cfg = modul.config.plugins.m2b
		camp = cfg.path
		if not callable(getattr(modul, 'get_m3u_name', None)) or not callable(getattr(camp, 'addNotifier', None)):
			return
	except AttributeError:
		return
	vechi = getattr(camp, '_hdsM3uLista', None)
	if getattr(vechi, 'hdsM3uModul', None) is modul:
		return
	if getattr(vechi, 'hdsM3uModul', None) is not None and callable(getattr(camp, 'removeNotifier', None)):
		camp.removeNotifier(vechi)

	def actualizeaza(element):
		# Screen constructor can replace the field, that is why we do not retain it here.
		lista = getattr(cfg, 'm3ufile', None)
		if callable(getattr(lista, 'setChoices', None)):
			try:
				alegeri = modul.get_m3u_name()
			except OSError:
				lista.setChoices([])
				raise
			lista.setChoices(alegeri)

	actualizeaza.hdsM3uModul = modul
	camp.addNotifier(actualizeaza, initial_call=False)
	camp._hdsM3uLista = actualizeaza


class _Incarcator:
	def __init__(self, original, nume):
		self.original, self.nume = original, nume

	def __getattr__(self, nume):
		return getattr(self.original, nume)

	def create_module(self, spec):
		return self.original.create_module(spec) if hasattr(self.original, 'create_module') else None

	def exec_module(self, modul):
		existent = modul.__dict__.get('__builtins__', builtins)
		valori = dict(existent if isinstance(existent, dict) else vars(existent))
		importa = valori.get('__import__', builtins.__import__)
		importa = getattr(importa, 'hdsFilmeOriginal', importa)
		proxy = _OsLocal(os, vars(modul), self.nume)

		def importLocal(nume, globals=None, locals=None, fromlist=(), level=0):
			rezultat = importa(nume, globals, locals, fromlist, level)
			if nume == 'os' and level == 0 and (globals or {}).get('__name__') == self.nume:
				return proxy
			return rezultat

		importLocal.hdsFilmeOriginal = importa
		valori['__import__'] = importLocal
		modul.__dict__['__builtins__'] = valori
		self.original.exec_module(modul)
		_dupaImport(modul, self.nume)


class _Cautator:
	def __init__(self):
		self.radacini, self.local = {}, threading.local()

	def find_spec(self, nume, cale=None, tinta=None):
		radacina = self.radacini.get(nume)
		if radacina is None or getattr(self.local, 'activ', False):
			return None
		self.local.activ = True
		try:
			for finder in tuple(sys.meta_path):
				if finder is self or not hasattr(finder, 'find_spec'):
					continue
				spec = finder.find_spec(nume, cale, tinta)
				if spec is not None:
					origin, loader = getattr(spec, 'origin', None), getattr(spec, 'loader', None)
					if isinstance(origin, str) and origin.endswith(('.py', '.pyc')) and \
							os.path.realpath(os.path.dirname(origin)) == os.path.realpath(radacina) and \
							loader is not None and hasattr(loader, 'exec_module') and hasattr(loader, 'get_code'):
						spec.loader = _Incarcator(loader, nume)
					return spec
		finally:
			self.local.activ = False
		return None


def pregateste(categorie, nume, cale):
	module = _TINTE.get((categorie, nume))
	if module is None or not isinstance(cale, str) or not os.path.isabs(cale) or \
			not cale.replace('\\', '/').rstrip('/').endswith('/Plugins/Extensions/' + nume):
		return False
	if _cautator[0] is None:
		_cautator[0] = _Cautator()
	for modulNume in module:
		_cautator[0].radacini[modulNume] = cale
	if _cautator[0] not in sys.meta_path:
		sys.meta_path.insert(0, _cautator[0])
	for modulNume in module:
		modul = sys.modules.get(modulNume)
		if modul is not None and os.path.realpath(os.path.dirname(getattr(modul, '__file__', ''))) == os.path.realpath(cale):
			_dupaImport(modul, modulNume)
	return True
