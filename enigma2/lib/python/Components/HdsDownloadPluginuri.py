# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Verified requests without GUI in the background; the original method applies results only to the UI."""
import hashlib
import sys
import threading
import types
import weakref

PROFILE = {
	'Plugins.Extensions.XStreamity.menu': ('XStreamity_Menu', frozenset((
		'e8073935137fa1685e41b733d5a8bb729ea92896db103e60a2316b68e7bb20ab',
		'2e968b5ecce8389d7437888c2ad807d4b6f789791ae7b32d0c1053856b05340e')),
		('clean_names', 'normalize_superscripts')),
	'Plugins.Extensions.XStreamity.playlists': ('XStreamity_Playlists', frozenset((
		'68395fbf1a0f8a1863dea1eb8cb72fcc5b12ceadfa2c1015963ed1cd7bd3070a',
		'b470d2dfc5bc1f08b623a81604979b9dfb7cf196abdd61bd8631d6fc6cf3e95e')), ()),
	'Plugins.Extensions.BouquetMakerXtream.playlists': ('BmxPlaylists', frozenset((
		'd5293e8169aa5c161c0053bac78572c0d8a22c7f092ec4c6350ecfca9de15e46',
		'82af23ac72c0bc52abf77db88ca442e2018e1ddaf943c35a9be7b328390e4226')), ()),
}
_stari = {}
_vazute = set()


def _cod(c):
	def const(v):
		if isinstance(v, types.CodeType):
			return ('cod', _cod(v))
		if isinstance(v, tuple):
			return ('tuplu', tuple(const(x) for x in v))
		if isinstance(v, frozenset):
			return ('multime', tuple(sorted(repr(const(x)) for x in v)))
		return v
	return (c.co_code, c.co_names, tuple(const(x) for x in c.co_consts), c.co_varnames,
		c.co_argcount, c.co_kwonlyargcount, c.co_posonlyargcount, c.co_flags, c.co_freevars,
		c.co_cellvars, c.co_exceptiontable)


def amprenta(modul, clasa, ajutoare=()):
	try:
		functii = [getattr(clasa.process_downloads, '_hdsDownloadOriginal', clasa.process_downloads), clasa.download_url]
		functii += [getattr(modul, n) for n in ajutoare]
		date = (sys.version_info[:2], tuple(_cod(f.__code__) for f in functii))
		return hashlib.sha256(repr(date).encode('utf-8')).hexdigest()
	except (AttributeError, TypeError):
		return None


def _adrese(ecran):
	date = ecran.url_list
	if not isinstance(date, (list, tuple)) or len(date) > 256:
		return None
	if not all(isinstance(v, (list, tuple)) and len(v) == 2 and type(v[0]) is str and type(v[1]) is int for v in date):
		return None
	return tuple(tuple(v) for v in date)


def _identitate(ecran, modul):
	return (id(getattr(ecran, 'playlists_all', None)), id(getattr(getattr(modul, 'glob', None), 'active_playlist', None)))


def _culege(cerere):
	w, adrese, identitate, download, original, modul = cerere
	rezultate = {}
	def citeste(url):
		e = w()
		if e is None or getattr(e, '_hdsDownloadInchis', False):
			return url[1], None
		del e
		return download(None, url)
	if adrese:
		from concurrent.futures import ThreadPoolExecutor
		with ThreadPoolExecutor(max_workers=min(4, len(adrese))) as executor:
			for url, rezultat in zip(adrese, executor.map(citeste, adrese)):
				rezultate[url] = rezultat
	return cerere, rezultate


def _aplica(cheie, date, eroare):
	stare = _stari[cheie]
	if date is None:
		if eroare is None:
			stare['ultima'] = None
			return
		cerere = stare['ultima']
		date = (cerere, {url: (url[1], None) for url in cerere[1]})
		print('[HdsDownloadPluginuri] cererea nu a reusit: %s' % eroare)
	cerere, rezultate = date
	w, adrese, identitate, download, original, modul = cerere
	e = w()
	if e is None or getattr(e, '_hdsDownloadInchis', False) or _identitate(e, modul) != identitate:
		return
	if _adrese(e) != adrese:
		e.process_downloads()
		return
	# The original body keeps all data and GUI updates; no downloading here.
	lipsa = object()
	vechi = e.__dict__.get('download_url', lipsa)
	flaguri = [(n, getattr(modul, n, lipsa)) for n in ('hasConcurrent', 'hasMultiprocessing')]
	try:
		e.download_url = lambda url: rezultate[tuple(url)]
		for n, v in flaguri:
			setattr(modul, n, False)
		original(e)
	finally:
		if vechi is lipsa:
			e.__dict__.pop('download_url', None)
		else:
			e.download_url = vechi
		for n, v in flaguri:
			if v is lipsa:
				delattr(modul, n)
			else:
				setattr(modul, n, v)
		if stare['ultima'] is cerere:
			stare['ultima'] = None


def leaga(nume, modul):
	profil = PROFILE.get(nume)
	if profil is None:
		return False
	nume_clasa, acceptate, ajutoare = profil
	clasa = getattr(modul, nume_clasa, None)
	if clasa is None or getattr(getattr(clasa, 'process_downloads', None), '_hdsDownloadOriginal', None) is not None:
		return False
	semn = amprenta(modul, clasa, ajutoare)
	if semn not in acceptate:
		if (nume, semn) not in _vazute:
			_vazute.add((nume, semn))
			print('[HdsDownloadPluginuri] %s: contract neverificat %s' % (nume, semn or 'lipsa'))
		return False
	original, download = clasa.process_downloads, clasa.download_url
	cheie = nume.rpartition('.')[0]
	def intrare(ecran):
		if threading.get_ident() != threading.main_thread().ident:
			return original(ecran)
		adrese = _adrese(ecran)
		if adrese is None or not hasattr(ecran, 'onClose'):
			return original(ecran)
		if cheie not in _stari:
			from Components.HdsDateFundal import Citire
			_stari[cheie] = {'citire': Citire(_culege, lambda d, e: _aplica(cheie, d, e)), 'ultima': None}
		w = weakref.ref(ecran)
		if not hasattr(ecran, '_hdsDownloadInchis'):
			ecran._hdsDownloadInchis = False
			def inchis():
				e = w()
				if e is not None:
					e._hdsDownloadInchis = True
			ecran.onClose.append(inchis)
		if ecran._hdsDownloadInchis:
			return
		cerere = (w, adrese, _identitate(ecran, modul), download, original, modul)
		_stari[cheie]['ultima'] = cerere
		_stari[cheie]['citire'].cere(cerere)
	intrare._hdsDownloadOriginal = original
	intrare.__name__ = original.__name__
	intrare.__doc__ = original.__doc__
	clasa.process_downloads = intrare
	print('[HdsDownloadPluginuri] %s: cereri pe lucrator, rezultate pe UI' % nume)
	return True
