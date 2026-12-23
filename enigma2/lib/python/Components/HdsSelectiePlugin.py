# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Links the selector name to the functional class provided by the package."""
import os
import sys
import threading

_PLUGIN = 'Plugins.Extensions.NGsetting.plugin'
_SELECT = 'Plugins.Extensions.NGsetting.Moduli.Select'
_cautator = [None]


def _clasaValida(cls):
	return isinstance(cls, type) and cls.__module__ == _SELECT and all(
		callable(getattr(cls, nume, None)) for nume in ('Menu', 'MenuA', 'OkSelect', 'Uscita'))


def _adapteaza(modul, nume):
	if nume == _SELECT:
		if 'MenuSelectV' not in vars(modul) and _clasaValida(getattr(modul, 'MenuSelect', None)):
			modul.MenuSelectV = modul.MenuSelect
	elif nume == _PLUGIN:
		if 'MenuSelect' not in vars(modul) and _clasaValida(getattr(modul, 'MenuSelectV', None)):
			modul.MenuSelect = modul.MenuSelectV


class _Incarcator:
	def __init__(self, original, nume):
		self.original, self.nume = original, nume

	def __getattr__(self, nume):
		return getattr(self.original, nume)

	def create_module(self, spec):
		return self.original.create_module(spec) if hasattr(self.original, 'create_module') else None

	def exec_module(self, modul):
		self.original.exec_module(modul)
		_adapteaza(modul, self.nume)


class _Cautator:
	def __init__(self, radacina):
		self.radacina, self.local = radacina, threading.local()

	def valid(self, nume, origine):
		dosar = os.path.join(self.radacina, 'Moduli') if nume == _SELECT else self.radacina
		return isinstance(origine, str) and origine.endswith(('.py', '.pyc')) and \
			os.path.realpath(os.path.dirname(origine)) == os.path.realpath(dosar)

	def find_spec(self, nume, cale=None, tinta=None):
		if nume not in (_PLUGIN, _SELECT) or getattr(self.local, 'activ', False):
			return None
		self.local.activ = True
		try:
			for finder in tuple(sys.meta_path):
				if finder is self or not hasattr(finder, 'find_spec'):
					continue
				spec = finder.find_spec(nume, cale, tinta)
				if spec is not None:
					loader = getattr(spec, 'loader', None)
					if self.valid(nume, getattr(spec, 'origin', None)) and loader is not None and \
							hasattr(loader, 'exec_module') and hasattr(loader, 'get_code'):
						spec.loader = _Incarcator(loader, nume)
					return spec
		finally:
			self.local.activ = False
		return None


def pregateste(categorie, nume, cale):
	if (categorie, nume) != ('Extensions', 'NGsetting') or not isinstance(cale, str) or not os.path.isabs(cale) or \
			not cale.replace('\\', '/').rstrip('/').endswith('/Plugins/Extensions/NGsetting'):
		return False
	if _cautator[0] is None:
		_cautator[0] = _Cautator(cale)
	else:
		_cautator[0].radacina = cale
	if _cautator[0] not in sys.meta_path:
		sys.meta_path.insert(0, _cautator[0])
	for numeModul in (_SELECT, _PLUGIN):
		modul = sys.modules.get(numeModul)
		if modul is not None and _cautator[0].valid(numeModul, getattr(modul, '__file__', None)):
			_adapteaza(modul, numeModul)
	return True
