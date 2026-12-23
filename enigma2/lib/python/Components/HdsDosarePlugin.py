# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Reading the folders of the verified extension, with the result published on the interface."""
import hashlib
import threading

SHA_SCREEN2 = '20dd773fce91b93316483c41d69676af934f657e4fa9e3f4c9b6381bf429166a'


def adapteaza(modul, ceas=None, fir=None):
	if modul.__name__ != 'Plugins.Extensions.E2iPTVLab.screen2':
		return False
	cls = getattr(modul, 'Screen2', None)
	if cls is None or getattr(cls, '_hdsDosareFundal', False):
		return False
	try:
		with open(modul.__file__, 'rb') as f:
			date = f.read(2 * 1024 * 1024 + 1)
		if hashlib.sha256(date).hexdigest() != SHA_SCREEN2:
			return False
		incarca = cls._b10_load
		afisari = {n: getattr(cls, n) for n in ('_show_b10', '_b10_refresh')}
		ascunde = cls._hide_b10
	except (AttributeError, OSError, TypeError):
		return False
	if ceas is None:
		from enigma import eTimer
		ceas = eTimer
	if fir is None:
		import _thread
		fir = lambda f: _thread.start_new_thread(f, ())
	principal = threading.get_ident()
	activ = [None]

	def stare(self):
		s = getattr(self, '_hdsDosareStare', None)
		if s is None:
			s = {'owner': self, 'cerut': None, 'lucru': None, 'arata': None, 'generatie': 0}
			timer = ceas()
			s['ceas'] = timer
			timer.callback.append(lambda: pas(s))
			self._hdsDosareStare = s
			self.onClose.append(lambda: anuleaza(s))
		return s

	def anuleaza(s):
		s['generatie'] += 1
		s.update(owner=None, cerut=None, arata=None)
		s['ceas'].stop()

	def pas(s):
		if s['owner'] is None:
			return
		job = s['lucru']
		if job is not None and job['gata']:
			s['lucru'] = None
			if job['cerut'] == s['cerut'] and job['generatie'] == s['generatie']:
				self = s['owner']
				s['cerut'] = None
				if 'eroare' in job:
					raise job['eroare']
				for n in ('_b10_entries', '_b10_sel', '_b10_scroll'):
					setattr(self, n, getattr(job['foto'], n))
				arata, s['arata'] = s['arata'], None
				if arata is not None:
					f, a, k = arata
					f(self, *a, **k)
		if s['cerut'] is None:
			return
		if s['lucru'] is None and activ[0] is None:
			from types import SimpleNamespace
			job = {'cerut': s['cerut'], 'generatie': s['generatie'], 'foto': SimpleNamespace(), 'gata': False}
			s['lucru'] = activ[0] = job
			def lucru():
				try:
					incarca(job['foto'], job['cerut'])
				except Exception as e:
					job['eroare'] = e
				finally:
					job['gata'] = True
					activ[0] = None
			try:
				fir(lucru)
			except Exception:
				s['lucru'] = activ[0] = None
		s['ceas'].start(50, True)

	def load(self, path):
		if threading.get_ident() != principal:
			return incarca(self, path)
		s = stare(self)
		s.update(owner=self, cerut=path)
		s['generatie'] += 1
		pas(s)

	def wrap(f):
		def show(self, *a, **k):
			s = getattr(self, '_hdsDosareStare', None)
			if s is not None and s['cerut'] is not None:
				s['arata'] = (f, a, k)
				return None
			return f(self, *a, **k)
		return show

	def hide(self, *a, **k):
		s = getattr(self, '_hdsDosareStare', None)
		if s is not None:
			anuleaza(s)
		return ascunde(self, *a, **k)

	cls._b10_load = load
	for n, f in afisari.items():
		setattr(cls, n, wrap(f))
	cls._hide_b10 = hide
	cls._hdsDosareFundal = True
	return True
