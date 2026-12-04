# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Indexul de nume al radioului extern, pe o fotografie fara obiecte GUI."""
import hashlib
import threading
from types import SimpleNamespace

SHA_NEORADIO = 'd4af76c0da2318ed4a238495ca1101f425ffc5cf7eaa33302f0dbcf37a080855'


def adapteaza(modul, ceas=None, fir=None):
	if modul.__name__ != 'Plugins.Extensions.NeoRadio.plugin':
		return False
	cls = getattr(modul, 'NeoRadioMain', None)
	if cls is None or getattr(cls, '_hdsIndexBuchete', False):
		return False
	try:
		cale = modul.__file__
		if cale.endswith('.pyc'):
			cale = cale[:-1]
		with open(cale, 'rb') as f:
			date = f.read(2 * 1024 * 1024 + 1)
		if hashlib.sha256(date).hexdigest() != SHA_NEORADIO:
			return False
		original = cls.scan_bouquet_service_refs
	except (AttributeError, OSError, TypeError):
		return False
	if ceas is None:
		from enigma import eTimer
		ceas = eTimer
	if fir is None:
		from Tools.HdsFirFundal import FirFundal
		fir = lambda f: FirFundal(f, 'HdsRadioBuchete').start()
	principal = threading.get_ident()
	activ = [None]
	chei = ('bouquet_picon_name_map', 'bouquet_service_map')

	def inchide(s):
		s['owner'] = None
		s['ceas'].stop()

	def pas(s):
		owner = s['owner']
		if owner is None:
			return
		job = s.get('job')
		if job is not None and job['gata']:
			s['job'] = None
			# O golire explicita a cache-ului invalideaza fotografia veche.
			if job['generatie'] == s['generatie'] and all(getattr(owner, k, None) is s['gol'][i] for i, k in enumerate(chei)):
				if 'eroare' in job:
					print('[HdsBuchetePlugin] citirea: %s' % type(job['eroare']).__name__)
				else:
					for k in chei:
						setattr(owner, k, getattr(job['foto'], k))
					owner.picon_cache = {}
					owner.update_picon(owner.get_picon_station())
				return
			job = None
		if job is None and activ[0] is None:
			if not all(getattr(owner, k, None) is s['gol'][i] for i, k in enumerate(chei)):
				return
			job = {'foto': SimpleNamespace(), 'gata': False, 'generatie': s['generatie']}
			s['job'] = activ[0] = job
			def lucru():
				try:
					original(job['foto'])
				except Exception as e:
					job['eroare'] = e
				finally:
					job['gata'] = True
					activ[0] = None
			try:
				fir(lucru)
			except Exception:
				s['job'] = activ[0] = None
				print('[HdsBuchetePlugin] lucratorul nu a pornit')
				return
		s['ceas'].start(50, True)

	def citeste(self):
		if threading.get_ident() != principal:
			return original(self)
		if all(getattr(self, k, None) is not None for k in chei):
			return
		s = getattr(self, '_hdsBuchete', None)
		if s is None:
			s = {'owner': self, 'ceas': ceas(), 'generatie': 0}
			self._hdsBuchete = s
			s['ceas'].callback.append(lambda: pas(s))
			self.onClose.append(lambda: inchide(s))
		s['gol'] = ({}, {})
		s['generatie'] += 1
		for i, k in enumerate(chei):
			setattr(self, k, s['gol'][i])
		pas(s)

	cls.scan_bouquet_service_refs = citeste
	cls._hdsIndexBuchete = True
	return True
