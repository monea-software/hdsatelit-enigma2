# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Pregateste octetii modulelor folosite tarziu, fara sa execute codul lor.

Incarcatorul obisnuit valideaza si executa modulul pe firul apelantului.
Cache-ul inlocuieste numai citirea unui fisier local neschimbat.
"""
import os
import sys
from _thread import allocate_lock

MAX_TOTAL = 4 * 1024 * 1024
MAX_FISIER = 512 * 1024
MODULE = (
	'Tools.HdsFirFundal',
	'Components.HdsCulegereCanale', 'Components.HdsHbbtv', 'Components.HdsIstoricSemnal',
	'Components.HdsTransmisie', 'Components.HdsPorturi', 'Components.HdsProcesor',
	'Components.HdsEcm', 'Components.HdsServiceListSablon', 'Components.Converter.XmlMultiContent',
	'Components.HdsParolaLocala', 'Components.HdsMeniuOrdine', 'Components.MohammedMatch',
	'Screens.HdsVremea', 'Screens.HdsCautareCanale', 'Screens.SubtitleDisplay',
	'Components.HdsSubtitrariAspect', 'Components.HdsOcrSubtitrari', 'Components.HdsTraducereSubtitrari',
	'Hds.DabT2.lamedb',
	'Plugins.Extensions.HdsWebControl.meniu_web',
	'Plugins.Extensions.IPTVPlayer.iptvdm.wgetdownloader',
	'Plugins.Extensions.IPTVPlayer.components.ihost', 'Plugins.Extensions.IPTVPlayer.components.iptvlist',
	'Plugins.Extensions.IPTVPlayer.components.captcha_helper', 'Plugins.Extensions.IPTVPlayer.libs.m3u8.__init__',
	'Plugins.Extensions.GTIPTVPlayerPro.browser_player', 'Plugins.Extensions.UltraStalker.ui',
	'Plugins.Extensions.YouTube.YouTubeVideoUrl', 'Plugins.Extensions.RadioOnline.ecran_lista',
	'Screens.HdsEcranNegru', 'Components.HdsPlatforma', 'Components.HdsIptvAdrese',
	'Components.HdsJurnalSistem', 'Components.HdsMotorComenzi', 'Components.HdsVremea',
	'Components.HdsAfisajScena', 'Plugins.Extensions.HdsWebControl.traducere_pagini',
	'Plugins.Extensions.vavoo.ui_player', 'Plugins.Extensions.RaiPlay.plugin',
	'Plugins.Extensions.TiviMateE2.TiviMateSubtitles.parsers.__init__',
	'Plugins.Extensions.GTIPTVPlayerPro.browser_categories',
	'Plugins.Extensions.BouquetMakerXtream.plugin', 'Plugins.Extensions.IPTVPlayer.libs.urlparser',
	'Plugins.Extensions.TiviMateE2._ui_parts.05_search_home_continue',
	'Components.HdsDecodorWeb', 'Components.HdsAlimentare', 'Components.HdsAfisajColor',
	'Tools.PiconResolver', 'Components.HdsIptvSigle', 'Components.Renderer.Picon',
	'Plugins.Extensions.IPTVPlayer.components.iptvplayerwidget',
	'Plugins.Extensions.GTIPTVPlayerPro.main', 'Plugins.Extensions.GTIPTVPlayerPro.backup',
	'Plugins.Extensions.GTIPTVPlayerPro.subtitle_resume',
	'Plugins.Extensions.GTIPTVPlayerPro.subtitle_settings',
	'Plugins.Extensions.GTIPTVPlayerPro.subssupport_bridge',
	'Plugins.Extensions.EnhancedMovieCenter.EMCCoverSearch',
	'Plugins.Extensions.ElieSatPanel.assets.common.News',
	'Cryptodome.Cipher.AES', 'Crypto.Cipher.AES',
	'Cryptodome.Cipher.__init__', 'Crypto.Cipher.__init__',
	'Cryptodome.Util._raw_api', 'Crypto.Util._raw_api',
	'Plugins.Extensions.XStreamity.liveplayer',
	# JRZ0112C, 0.8.0: importuri tarzii pe firul interfetei, cu disc lent (get_data in stiva paznicului): skin._Tema
	# (4ab77a83, 7.2 s), Converter numarCanal (0db9869d, 4.7 s), InfoBarGenerics._hdsAjutorSageata (f48363a8),
	# Ipkg._golesteCacheOpkg (2fee246b, iowait 37%), HdsModuleAcces.semn_scripturi (0aff1d91, 12.5 s, iowait 56%)
	'Components.HdsTemaExterna', 'Components.Converter.HdsInfo', 'Components.HdsSageti',
	'Components.HdsCuratenie', 'Components.HdsAdaptorModule',
)
# bytecode-ul se scrie aici, pe firul de pregatire, nu la primul import pe firul interfetei: pachetul GT IPTV Player Pro
# vine fara .pyc, iar primul import al modulelor lui scria __pycache__ pe firul principal (3-4 s pe SF8008,
# grupurile 36f1f6e9 si 105a7cc7 din 29.11; TODO 15.11 11:33 FRY)
_COMPILA = frozenset(('Plugins.Extensions.ElieSatPanel.assets.common.News',) +
	tuple(n for n in MODULE if n.startswith('Plugins.Extensions.GTIPTVPlayerPro.')))
_cache = {}
_octeti = 0
_original = None
_originalFaraSursa = None
_pornit = False
_pregatireAmanata = False
_generatie = 0
_lacat_cache = allocate_lock()
_codPregatit = None
_invalidare = None
_lacatInstalare = allocate_lock()


def invalideaza():
	global _generatie, _octeti
	cache_python = sys.modules.get('Tools.HdsCachePython')
	if cache_python is not None:
		cache_python.invalideaza()
	with _lacat_cache:
		_generatie += 1
		_cache.clear()
		_octeti = 0


class _Invalidare:
	def find_spec(self, fullname, path=None, target=None):
		return None

	def invalidate_caches(self):
		invalideaza()


def _pregatesteDirectoare(radacina):
	from importlib.machinery import FileFinder
	radacina = os.path.normcase(os.path.abspath(radacina))
	for finder in tuple(sys.path_importer_cache.values()):
		if type(finder) is not FileFinder:
			continue
		cale = os.path.normcase(os.path.abspath(finder.path))
		if cale != radacina and not cale.startswith(radacina + os.sep):
			continue
		try:
			# FileFinder doar cauta o specificatie; niciun modul nu este executat.
			finder.find_spec('__hds_pregatire_import__')
		except OSError:
			pass


def _semn(path):
	s = os.stat(path)
	return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def _citesteCu(loader, path, original):
	paznic = sys.modules.get("Components.HdsPaznic")
	semn = getattr(paznic, "lucruLung", None)
	return (semn(_citesteCuSemn) if semn else _citesteCuSemn)(loader, path, original)


def _citesteCuSemn(loader, path, original):
	global _octeti
	with _lacat_cache:
		r = _cache.pop(path, None)
		if r is not None:
			_octeti = max(0, _octeti - len(r[1]))
	if r is not None:
		try:
			if len(r) > 2:
				acelasi = r[2] is not None and _codPregatit is not None and _codPregatit._proaspat(r[2])
			else:
				# Compatibilitate cu intrarile vechi din aceeasi sesiune Python.
				acelasi = _semn(path) == r[0]
			if acelasi:
				return r[1]
		except OSError:
			pass
	return original(loader, path)


def _citeste(loader, path):
	return _citesteCu(loader, path, _original)


def _citesteFaraSursa(loader, path):
	return _citesteCu(loader, path, _originalFaraSursa)


def _pregateste(radacina, generatie):
	global _cache, _octeti, _codPregatit
	from importlib.util import cache_from_source
	try:
		import py_compile
	except ModuleNotFoundError as exc:
		if exc.name != 'py_compile':
			raise
		# Compilarea anticipata este optionala; sursele se pot pregati si fara ea.
		py_compile = None
	try:
		from Components import HdsCodPregatit
		_codPregatit = HdsCodPregatit
	except ImportError:
		pass
	cache, octeti, module_fisiere = {}, 0, {}
	for nume in MODULE:
		modul = nume[:-9] if nume.endswith('.__init__') else nume
		if modul in sys.modules:
			continue
		py = os.path.join(radacina, *nume.split('.')) + '.py'
		if nume.startswith(('Crypto.', 'Cryptodome.')) and not os.path.isfile(py):
			for baza in tuple(sys.path)[:64]:
				if not isinstance(baza, str) or not os.path.isabs(baza):
					continue
				candidat = os.path.join(baza, *nume.split('.')) + '.py'
				if os.path.isfile(candidat):
					py = candidat
					break
		if nume in _COMPILA and py_compile is not None:
			try:
				if 0 < _semn(py)[2] <= MAX_FISIER:
					py_compile.compile(py, doraise=True)
			except (OSError, ValueError, py_compile.PyCompileError):
				pass
		# Cu sursa prezenta, incarcatorul Python foloseste __pycache__, nu bytecode-ul legacy de langa ea.
		cai = (cache_from_source(py), py) if os.path.isfile(py) else (py + "c",)
		for path in cai:
			if generatie != _generatie:
				return
			try:
				jeton = _codPregatit._paza((path,)) if _codPregatit is not None else None
				semn = _semn(path)
				if not 0 < semn[2] <= min(MAX_FISIER, MAX_TOTAL-octeti):
					continue
				with open(path, 'rb') as f:
					date = f.read(MAX_FISIER+1)
				if len(date) != semn[2] or _semn(path) != semn:
					continue
				if jeton is not None and not _codPregatit._proaspat(jeton):
					continue
				if modul in sys.modules:
					break
				cache[path] = (semn, date, jeton)
				module_fisiere[path] = modul
				octeti += len(date)
				# Bytecode-ul valid evita citirea sursei; o singura forma pregatita este suficienta.
				break
			except (OSError, ValueError):
				continue
	if generatie == _generatie:
		with _lacat_cache:
			if generatie == _generatie:
				_cache = {p: v for p, v in cache.items() if module_fisiere[p] not in sys.modules}
				_octeti = sum(len(v[1]) for v in _cache.values())
		_pregatesteDirectoare(radacina)
		_pregatesteCod(radacina, generatie)


def _pregatesteCod(radacina, generatie):
	"""Aceiasi octeti devin cod pe lucrator; obiectele modulului se fac la import."""
	if generatie != _generatie:
		return
	try:
		from Components import HdsCodPregatit
	except ImportError:
		return
	cereri, vazute = [], set()
	for nume in MODULE:
		nume = nume[:-9] if nume.endswith('.__init__') else nume
		if nume in sys.modules or nume in vazute:
			continue
		vazute.add(nume)
		pachet = nume.rpartition('.')[0]
		cai = getattr(sys.modules.get(pachet), '__path__', None)
		if cai is None:
			cai = (os.path.join(radacina, *pachet.split('.')),)
		cereri.append((nume, tuple(cai)))
	# O singura lucrare, in firul deja pornit, fara importarea modulelor tinta.
	HdsCodPregatit.pregateste(cereri, peFir=False, verifica=True)


def pregateste(radacina=None):
	global _pornit
	if _pornit:
		return False
	_pornit = True
	if radacina is None:
		radacina = os.path.dirname(os.path.dirname(__file__))
	generatie = _generatie
	def lucru():
		global _pornit
		try:
			_pregateste(radacina, generatie)
		finally:
			_pornit = False
	try:
		import _thread
		_thread.start_new_thread(lucru, ())
	except Exception:
		_pornit = False
		return False
	return True


def instaleaza():
	global _original, _originalFaraSursa, _invalidare, _pregatireAmanata
	from Tools import HdsCachePython
	HdsCachePython.instaleaza()
	with _lacatInstalare:
		if _invalidare is None:
			_invalidare = _Invalidare()
			sys.meta_path.insert(0, _invalidare)
		if _original is None:
			from importlib.machinery import SourceFileLoader, SourcelessFileLoader
			_original = SourceFileLoader.get_data
			SourceFileLoader.get_data = _citeste
			_originalFaraSursa = SourcelessFileLoader.get_data
			SourcelessFileLoader.get_data = _citesteFaraSursa
	paznic = sys.modules.get("Components.HdsPaznic")
	if paznic is not None and paznic.memoriePutina():
		_pregatireAmanata = True
	else:
		pregateste()
