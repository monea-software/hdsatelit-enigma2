# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""PIL on worker, native decoding and drawing on the interface."""
import _thread
import hashlib
import os
import shutil
import sys
import tempfile
import threading
import types
import weakref

_lacat = threading.Lock()
_procesor = threading.Semaphore(1)
_active = 0
_principal = threading.main_thread().ident
AMPRENTE = {
	'Plugins.Extensions.GTIPTVPlayerPro.opaque_row_art': '42a6d12154b44f56b89b7c709c0ffa625dcdbab98cd14c5bb3c956dda426e5b7',
	'Plugins.Extensions.GTIPTVPlayerPro.native_live_category_list': '9871b9c328d21e167d3c1d2c78e259df88ee69ad6b333ce6bd37f906d2deb0ad',
}


class _Png:
	def __init__(self, cale):
		self.cale, self.imagine = cale, None


class _Scriitor:
	def __init__(self):
		self.dosar = tempfile.mkdtemp(prefix='hds-gt-art-')
		self.poze = []
		self.octeti = 0

	def _cale(self):
		if len(self.poze) >= 128:
			raise OSError('Prea multe imagini pentru un singur ecran')
		return os.path.join(self.dosar, '%d.png' % len(self.poze))

	def _retine(self, cale):
		self.octeti += os.path.getsize(cale)
		if self.octeti > 64 * 1024 * 1024:
			raise OSError('Imaginile ecranului depasesc limita')
		p = _Png(cale)
		self.poze.append(p)
		return p

	def imagine(self, imagine, _cale=None):
		cale = self._cale()
		imagine.convert('RGB').save(cale, format='PNG', compress_level=0)
		return self._retine(cale)

	def copiaza(self, sursa):
		cale = self._cale()
		with open(sursa, 'rb') as f:
			date = f.read(16 * 1024 * 1024 + 1)
		if len(date) > 16 * 1024 * 1024:
			raise OSError('Imagine prea mare')
		with open(cale, 'wb') as f:
			f.write(date)
		return self._retine(cale)


def _dateNative(v):
	if isinstance(v, _Png):
		return v.imagine
	if isinstance(v, (tuple, list)):
		return type(v)(_dateNative(x) for x in v)
	if isinstance(v, dict):
		return {k: _dateNative(x) for k, x in v.items()}
	return v


class _Lucrare:
	def __init__(self, lucru, publica):
		global _active
		self.publica, self.scriitor = publica, None
		self.inchis, self.gata = threading.Event(), threading.Event()
		self.eliberat = False
		self.pozitie = 0
		self.eroare = self.date = None
		from enigma import eTimer
		self.timer = eTimer()
		self.timer.callback.append(self.pas)
		with _lacat:
			if _active >= 2:
				raise OSError('Pregatirea imaginilor este ocupata')
			_active += 1
		def worker():
			try:
				with _procesor:
					if not self.inchis.is_set():
						self.scriitor = _Scriitor()
						self.date = lucru(self.scriitor)
			except Exception as e:
				self.eroare = type(e).__name__
			finally:
				self.gata.set()
				# The same worker cleans up files after they are consumed on the UI.
				self.inchis.wait()
				self._curata()
				self._elibereaza()
		try:
			self.timer.start(20, True)
			_thread.start_new_thread(worker, ())
		except Exception:
			self.timer.stop()
			self._elibereaza()
			raise

	def _elibereaza(self):
		global _active
		with _lacat:
			if not self.eliberat:
				self.eliberat = True
				_active -= 1

	def _curata(self):
		if self.scriitor is not None:
			# Exclusively the temporary folder created by this job.
			shutil.rmtree(self.scriitor.dosar, ignore_errors=True)
			self.scriitor.poze.clear()
		self.date = None

	def inchide(self):
		if self.inchis.is_set():
			return
		self.inchis.set()
		self.timer.stop()
		self.publica = None

	def pas(self):
		if self.inchis.is_set():
			return
		if not self.gata.is_set():
			self.timer.start(20, True)
			return
		if self.eroare or self.scriitor is None:
			self.inchide()
			return
		poze = self.scriitor.poze
		try:
			if self.pozitie < len(poze):
				from enigma import loadPNG
				p = poze[self.pozitie]
				p.imagine = loadPNG(p.cale)
				if p.imagine is None:
					raise OSError('Imaginea pregatita nu se poate decoda')
				self.pozitie += 1
				self.timer.start(20, True)
				return
			self.publica(_dateNative(self.date))
			self.inchide()
		except Exception as e:
			print('[HdsArtaGt] decodarea: %s' % type(e).__name__)
			self.inchide()


def _screen():
	c = sys._getframe(1)
	try:
		for _ in range(8):
			if c is None:
				break
			for nume in ('self', 'screen'):
				v = c.f_locals.get(nume)
				if v is not None and hasattr(v, 'onClose') and hasattr(v, 'skin'):
					return v
			c = c.f_back
	finally:
		del c
	return None


def _randuri(modul):
	original = modul.prepare_opaque_rows
	implicit = original.__kwdefaults__['loader']
	class Randuri:
		def __init__(self, owner):
			self.owner = weakref.ref(owner)
			self.gata = None
			self.ultime = {}
		def paint(self, screen, slot, present, state):
			if self.gata is not None:
				return self.gata.paint(screen, slot, present, state)
			self.ultime[slot] = (weakref.ref(screen), slot, present, state)
			return False
		def publica(self, date):
			owner = self.owner()
			if owner is None:
				return
			self.gata = modul.OpaqueRowArt(*date)
			for ref, slot, present, state in self.ultime.values():
				screen = ref()
				if screen is not None:
					self.gata.paint(screen, slot, present, state)
			self.ultime.clear()
	def cere(skin, panel_name, prefix, count, variants, *, loader=implicit, reuse_equal=False):
		if threading.get_ident() != _principal or loader is not implicit:
			return original(skin, panel_name, prefix, count, variants, loader=loader, reuse_equal=reuse_equal)
		owner = _screen()
		if owner is None:
			return original(skin, panel_name, prefix, count, variants, loader=loader, reuse_equal=reuse_equal)
		proxy = Randuri(owner)
		def lucru(writer):
			r = original(skin, panel_name, prefix, count, variants, loader=writer.imagine, reuse_equal=reuse_equal)
			if r is None:
				raise OSError('Pregatirea randurilor nu a reusit')
			return r.prefix, r.overlay_prefixes, r.pixmaps
		try:
			job = _Lucrare(lucru, proxy.publica)
		except Exception:
			return None
		owner.onClose.append(job.inchide)
		return proxy
	modul.prepare_opaque_rows = cere


def _categorii(modul):
	original = modul._prepare_artwork
	cls = modul.NativeLiveCategoryList
	sync, destroy = cls.sync, cls.destroy
	def sincronizeaza(self, screen, *a):
		self._hdsUltimSync = (weakref.ref(screen), a)
		return sync(self, screen, *a)
	def inchide(self, *a, **k):
		job = getattr(self, '_hdsArtaGt', None)
		if job is not None:
			job.inchide()
		self._hdsUltimSync = None
		return destroy(self, *a, **k)
	def pregateste(rect, row_height, icon_size):
		if threading.get_ident() != _principal:
			return original(rect, row_height, icon_size)
		owner = sys._getframe(1).f_locals.get('self')
		if not isinstance(owner, cls):
			return original(rect, row_height, icon_size)
		geometrie = {tuple(getattr(modul, n)): tuple(rect(getattr(modul, n)))
			for n in ('CATEGORY_PANEL_BOX', 'CATEGORY_LIST_BOX', 'CATEGORY_ROW_ART_BOX')}
		ref = weakref.ref(owner)
		def publica(date):
			owner = ref()
			if owner is None:
				return
			tiles, icons = date
			from Components.MultiContent import MultiContentEntryPixmapAlphaBlend
			for nume, png in icons.items():
				v = owner._icons[nume]
				owner._icons[nume] = MultiContentEntryPixmapAlphaBlend(pos=(v[1], v[2]), size=(v[3], v[4]), png=png)
			owner._tiles, owner._entries = tiles, None
			ultim = getattr(owner, '_hdsUltimSync', None)
			if ultim is not None and ultim[0]() is not None and owner.instance is not None:
				sync(owner, ultim[0](), *ultim[1])
		def lucru(writer):
			globale = dict(original.__globals__, enigma=types.SimpleNamespace(loadPNG=writer.copiaza))
			f = types.FunctionType(original.__code__, globale, original.__name__, original.__defaults__, original.__closure__)
			return f(lambda box: geometrie[tuple(box)], row_height, icon_size)
		try:
			owner._hdsArtaGt = _Lucrare(lucru, publica)
		except Exception:
			pass
		# The verified constructor already has the native fallback drawing.
		raise ImportError('Pregatirea randurilor continua pe lucrator')
	modul._prepare_artwork = pregateste
	cls.sync, cls.destroy = sincronizeaza, inchide


def adapteaza(modul):
	if getattr(modul, '_hdsArtaPregatita', False) or modul.__name__ not in AMPRENTE:
		return False
	try:
		cale = modul.__file__
		if cale.endswith('.pyc'):
			cale = cale[:-1]
		with open(cale, 'rb') as f:
			date = f.read(512 * 1024 + 1)
		if hashlib.sha256(date).hexdigest() != AMPRENTE[modul.__name__]:
			return False
		if modul.__name__.endswith('.opaque_row_art'):
			_randuri(modul)
		else:
			_categorii(modul)
	except (OSError, AttributeError, TypeError, KeyError):
		return False
	modul._hdsArtaPregatita = True
	return True
