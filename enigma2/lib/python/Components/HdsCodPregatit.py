# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Pregateste codul modulelor pe lucrator; executia si obiectele native raman la importul obisnuit."""
import _thread
import sys
import time
from importlib import machinery

MAX_MODULE = 96
MAX_OCTETI = 8 * 1024 * 1024
EXPIRA_S = 180.0
_cod = {}
_generatie = 0
_cautator = None
_pornit = False
_pana = 0.0
_pluginPregatit = None

# Numai module observate la construirea primelor ecrane; nimic nu este executat de lucrator.
MODULE = (
	'Components.Converter.HdsCommon', 'Components.Converter.HdsInfo',
	'Components.Converter.HdsConvertoareStraine', 'Components.Converter.HdsLang',
	'Components.Converter.HdsTransmis', 'Components.HdsTransmisie', 'Components.HdsEcm',
	'Components.HdsPiconBare', 'Components.HdsPictogramaBare', 'Components.HdsMarireText',
	'Components.HdsNumeStandard', 'Components.HdsCanalTinut', 'Components.HdsTasteRapide',
	'Components.Sources.HbbtvApplication', 'Components.Sources.RdsDecoder',
	'Screens.SecondInfoBar', 'Screens.HdsVremea', 'Screens.HdsVpnBara', 'Screens.HdsCeasPermanent',
	'Components.Renderer.Picon', 'Tools.PiconResolver',
	'Components.HdsServiceListSablon', 'Components.HdsAspectLista', 'Screens.HdsCautareCanale',
	'Components.HdsAfisajColor', 'Components.HdsAfisajDate', 'Components.HdsAfisajCompat',
)


class _Incarcator:
	def __init__(self, original, cod):
		self.original, self.cod = original, cod

	def create_module(self, spec):
		return self.original.create_module(spec)

	def exec_module(self, modul):
		cod, self.cod = self.cod, None
		exec(cod, modul.__dict__)

	def __getattr__(self, nume):
		return getattr(self.original, nume)


def specificatie(nume, cai):
	"""Numai memorie pe UI; o singura folosire, cu aceeasi ordine a cailor."""
	if time.monotonic() >= _pana:
		_cod.clear()
		return None
	valoare = _cod.pop(nume, None)
	if valoare is None:
		return None
	if valoare[0] != tuple(cai or ()):
		# Pastram intrarea pentru locul ei, fara sa inlocuim o pregatire mai noua.
		_cod.setdefault(nume, valoare)
		return None
	return valoare[1]


class _Cautator:
	def find_spec(self, nume, path=None, target=None):
		return specificatie(nume, path) if target is None else None

	def invalidate_caches(self):
		global _generatie
		_generatie += 1
		_cod.clear()


def pregateste(cereri, peFir=True, dependinte=None):
	"""Citeste si valideaza bytecode-ul pe un singur lucrator, fara importuri de module tinta."""
	global _cautator, _pana
	if _cautator is None:
		_cautator = _Cautator()
		sys.meta_path.insert(0, _cautator)
	_pana = time.monotonic() + EXPIRA_S
	generatie = _generatie
	stare = {"gata": False, "module": 0}
	def lucru():
		octeti = 0
		try:
			coada = [(nume, cai, 0) for nume, cai in cereri[:MAX_MODULE]]
			vazute = set()
			while coada and len(vazute) < MAX_MODULE:
				nume, cai, nivel = coada.pop(0)
				if nume in vazute:
					continue
				vazute.add(nume)
				if generatie != _generatie or time.monotonic() >= _pana:
					break
				if nume in sys.modules:
					continue
				try:
					spec = machinery.PathFinder.find_spec(nume, list(cai) if cai is not None else None)
					if spec is None or type(spec.loader) is not machinery.SourceFileLoader:
						continue
					stats = spec.loader.path_stats(spec.origin)
					marime = stats['size']
					if marime > 1024 * 1024 or octeti + marime > MAX_OCTETI:
						continue
					cod = spec.loader.get_code(nume)
					if cod is None or spec.loader.path_stats(spec.origin) != stats:
						continue
					if dependinte and nivel < 2:
						for alt in _dependinte(spec.loader.get_source(nume), nume, bool(spec.submodule_search_locations)):
							if alt.startswith(dependinte) and len(coada) < MAX_MODULE * 3:
								coada.extend((n, c, nivel + 1) for n, c in cereriPentru(alt))
					spec.loader = _Incarcator(spec.loader, cod)
					if generatie == _generatie and nume not in sys.modules:
						while _cod and (len(_cod) >= MAX_MODULE or
								sum(v[2] for v in tuple(_cod.values())) + marime > MAX_OCTETI):
							_cod.pop(next(iter(_cod), None), None)
						_cod[nume] = (tuple(cai or ()), spec, marime)
						octeti += marime
						stare['module'] += 1
				except Exception:
					# Sintaxa sau bytecode-ul strain raman la incarcatorul lor obisnuit.
					continue
		finally:
			stare['gata'] = True
	if peFir:
		try:
			_thread.start_new_thread(lucru, ())
		except Exception:
			stare['gata'] = True
	else:
		lucru()
	return stare


def cereriPentru(nume):
	"""Cai derivate fara import si fara citire de disc; parintii se executa apoi pe UI."""
	import os
	cereri = []
	parti = nume.split('.')
	for i in range(1, len(parti) + 1):
		modul = '.'.join(parti[:i])
		if modul in sys.modules:
			continue
		cai = None
		if i > 1:
			for j in range(i - 1, 0, -1):
				baza = getattr(sys.modules.get('.'.join(parti[:j])), '__path__', None)
				if baza is not None:
					cai = [os.path.join(c, *parti[j:i - 1]) for c in baza]
					break
			if cai is None:
				cai = [os.path.join(c, *parti[:i - 1]) for c in sys.path if isinstance(c, str)]
		cereri.append((modul, cai))
	return cereri


def _dependinte(sursa, nume, pachet=False):
	import ast
	from importlib.util import resolve_name
	if sursa is None:
		return ()
	gasite = set()
	for i, nod in enumerate(ast.walk(ast.parse(sursa))):
		if i >= 4096:
			break
		if isinstance(nod, ast.Import):
			gasite.update(a.name for a in nod.names)
		elif isinstance(nod, ast.ImportFrom):
			baza = nod.module or ''
			if nod.level:
				try:
					baza = resolve_name('.' * nod.level + baza, nume if pachet else nume.rpartition('.')[0])
				except (ImportError, ValueError):
					continue
			gasite.add(baza)
			gasite.update(baza + '.' + a.name for a in nod.names if a.name != '*')
	return sorted(gasite)


def pregatestePlugin(plugin):
	"""Pornita la selectia extensiei; nu asteapta si nu apeleaza nicio functie din plugin."""
	global _pluginPregatit
	nume = getattr(getattr(plugin, 'fnc', None), '__module__', '')
	if not isinstance(nume, str) or not nume.startswith('Plugins.Extensions.IPTVPlayer.'):
		return None
	acum = time.monotonic()
	if _pluginPregatit is not None:
		stare, pornit, generatie = _pluginPregatit
		if not stare['gata'] or (generatie == _generatie and acum - pornit < 30):
			return stare
	prefix = 'Plugins.Extensions.IPTVPlayer.'
	cereri = []
	for modul in ('libs.pCommon', 'hosts.hostxxx', 'components.iptvplayerwidget', 'components.iconmenager', 'components.cover'):
		cereri.extend(cereriPentru(prefix + modul))
	stare = pregateste(cereri, dependinte=prefix)
	_pluginPregatit = (stare, acum, _generatie)
	return stare


def porneste(teme=()):
	global _pornit
	if _pornit:
		return
	_pornit = True
	nume = list(MODULE)
	try:
		raw = sys.modules['Components.config'].config.osd.language.value.lower().replace('-', '_')
		for cod in (raw, raw.split('_')[0]):
			if cod.isidentifier() and len(cod) <= 16 and cod != 'en':
				nume.append('Components.Converter.HdsLang_' + cod)
	except (KeyError, AttributeError, TypeError):
		pass
	vazute = 0
	for _cale, dom in teme:
		for element in dom.iter():
			vazute += 1
			clasa = element.get('type') if element.tag == 'convert' else element.get('render')
			if clasa and clasa.isidentifier():
				modul = 'Components.%s.%s' % ('Converter' if element.tag == 'convert' else 'Renderer', clasa)
				if modul not in nume:
					nume.append(modul)
			if len(nume) >= MAX_MODULE or vazute >= 4096:
				break
		if len(nume) >= MAX_MODULE or vazute >= 4096:
			break
	cereri = []
	for modul in nume:
		pachet, _, _clasa = modul.rpartition('.')
		cai = getattr(sys.modules.get(pachet), '__path__', None)
		if cai is None:
			import os
			parti = pachet.split('.')
			for i in range(len(parti) - 1, 0, -1):
				baza = getattr(sys.modules.get('.'.join(parti[:i])), '__path__', None)
				if baza is not None:
					cai = [os.path.join(c, *parti[i:]) for c in baza]
					break
		if cai is not None:
			cereri.append((modul, tuple(cai)))
	pregateste(cereri)
