# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Prepares bytes of modules used late, without executing their code.

The regular loader validates and executes the module on the caller's thread.
The cache replaces only the reading of an unchanged local file.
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
	# JRZ0112C, 0.8.0: late imports on the interface thread, with slow disk (get_data in guard stack): skin._Theme
	# (4ab77a83, 7.2 s), Converter numarCanal (0db9869d, 4.7 s), InfoBarGenerics._hdsArrowHelp (f48363a8),
	# Ipkg._clearOpkgCache (2fee246b, iowait 37%), HdsModuleAcces.semn_scripturi (0aff1d91, 12.5 s, iowait 56%)
	'Components.HdsTemaExterna', 'Components.Converter.HdsInfo', 'Components.HdsSageti',
	'Components.HdsCuratenie', 'Components.HdsAdaptorModule',
)
# bytecode is written here, on the preparation thread, not at the first import on the interface thread: the GT IPTV Player Pro
# package comes without .pyc, and the first import of its modules wrote __pycache__ on the main thread (3-4 s on
# SF8008, groups 36f1f6e9 and 105a7cc7 from 29.11; TODO 15.11 11:33 FRY)
_COMPILA = frozenset(('Plugins.Extensions.ElieSatPanel.assets.common.News',) +
	tuple(n for n in MODULE if n.startswith('Plugins.Extensions.GTIPTVPlayerPro.')))
_cache = {}
_octeti = 0
_original = None
_originalFaraSursa = None
_creeazaOriginal = None
_codOriginal = None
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
			# FileFinder only searches for a specification; no module is executed.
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
				# Compatibility with old entries from the same Python session.
				acelasi = _semn(path) == r[0]
			if acelasi:
				return r[1]
		except OSError:
			pass
	return original(loader, path)


def _codCuSursa(loader, fullname):
	try:
		return _codOriginal(loader, fullname)
	except (ValueError, EOFError, ImportError) as exc:
		# A valid header may hide a damaged marshal payload. Only retry
		# decoding failures in the standard loader, never module execution.
		from importlib import _bootstrap_external, machinery
		tb = exc.__traceback__
		while tb.tb_next:
			tb = tb.tb_next
		decode = getattr(_bootstrap_external, "_compile_bytecode", None)
		if type(loader) is not machinery.SourceFileLoader or tb.tb_frame.f_code is not getattr(decode, "__code__", None):
			raise
		print("[HdsImportPregatit] %s: %s, .pyc -> .py" % (fullname, type(exc).__name__))
	return loader.source_to_code(loader.get_data(loader.path), loader.path)


def _citeste(loader, path):
	return _citesteCu(loader, path, _original)


def _citesteFaraSursa(loader, path):
	return _citesteCu(loader, path, _originalFaraSursa)


def _creeazaExtensia(loader, spec):
	"""LOT2212J (RAJ1412C): a binary module for another processor never loads. A package had put a 64-bit
	Components/VariableText.so beside our VariableText.py, Python prefers the .so, and on 32-bit receivers the interface
	did not start at all. The Python module with the same name, in the same folder, is loaded in its place; the file
	stays where it is. Only an import that failed pays for the check."""
	try:
		return _creeazaOriginal(loader, spec)
	except ImportError:
		from importlib import machinery
		from Tools.Import import _antetELF
		cale = spec.origin or ""
		proces = _antetELF("/proc/self/exe")
		if not cale.endswith(".so") or proces is None or _antetELF(cale) == proces:
			raise
		baza = os.path.join(os.path.dirname(cale), spec.name.rpartition(".")[2])
		for sufixe, clasa in ((machinery.SOURCE_SUFFIXES, machinery.SourceFileLoader),
				(machinery.BYTECODE_SUFFIXES, machinery.SourcelessFileLoader)):
			for sufix in sufixe:
				if os.path.isfile(baza + sufix):
					print("[HdsImportPregatit] %s: %s is for another processor, using %s" % (
						spec.name, os.path.basename(cale), os.path.basename(baza + sufix)))
					# importlib reads the loader again after this step, so the rest is the import of that file
					spec.loader, spec.origin, spec.cached = clasa(spec.name, baza + sufix), baza + sufix, None
					return spec.loader.create_module(spec)
		raise


def _pregateste(radacina, generatie):
	global _cache, _octeti, _codPregatit
	from importlib.util import cache_from_source
	try:
		import py_compile
	except ModuleNotFoundError as exc:
		if exc.name != 'py_compile':
			raise
		# Pre-compilation is optional; sources can be prepared without it.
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
		# With source present, the Python loader uses __pycache__, not the legacy bytecode next to it.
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
				# Valid bytecode avoids reading the source; a single prepared form is sufficient.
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
	"""The same bytes become code on the worker; module objects are made at import."""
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
	# A single job, in the already started thread, without importing target modules.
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
	global _original, _originalFaraSursa, _codOriginal, _creeazaOriginal, _invalidare, _pregatireAmanata
	from Tools import HdsCachePython
	HdsCachePython.instaleaza()
	with _lacatInstalare:
		if _invalidare is None:
			_invalidare = _Invalidare()
			sys.meta_path.insert(0, _invalidare)
		if _original is None:
			from importlib.machinery import ExtensionFileLoader, SourceFileLoader, SourcelessFileLoader
			_creeazaOriginal = ExtensionFileLoader.create_module
			ExtensionFileLoader.create_module = _creeazaExtensia
			_codOriginal = SourceFileLoader.get_code
			SourceFileLoader.get_code = _codCuSursa
			_original = SourceFileLoader.get_data
			SourceFileLoader.get_data = _citeste
			_originalFaraSursa = SourcelessFileLoader.get_data
			SourcelessFileLoader.get_data = _citesteFaraSursa
	paznic = sys.modules.get("Components.HdsPaznic")
	if paznic is not None and paznic.memoriePutina():
		_pregatireAmanata = True
	else:
		pregateste()
