# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Indexul de nume al radioului extern, pe o fotografie fara obiecte GUI."""
import hashlib
import threading
import builtins
from types import SimpleNamespace
from time import monotonic

SHA_NEORADIO = 'd4af76c0da2318ed4a238495ca1101f425ffc5cf7eaa33302f0dbcf37a080855'


def _(text):
	traducere = getattr(builtins, '_', None)
	return traducere(text) if callable(traducere) else text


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
	from Tools.HdsFirFundal import FirFundal, CoadaPornire
	if fir is None:
		fir = lambda f: FirFundal(f, 'HdsRadioBuchete')
	principal = threading.get_ident()
	activ = [None]
	revizie = [0]
	stari = []
	chei = ('bouquet_picon_name_map', 'bouquet_service_map')
	# O singura fotografie pentru toate ecranele; asteptarea pornirii este
	# finita (5 s), cu cel mult o incercare la 100 ms si un singur fir activ.
	# Timerul cozii si publicarea folosesc aceeasi alarma, inclusiv la esec.
	timer = ceas()
	alarma = SimpleNamespace(callback=[], start=timer.start, stop=timer.stop)
	coada = CoadaPornire(1, 1, .1, 5., fabrica_ceas=lambda: alarma)

	def curent(s):
		owner = s['owner']
		return owner is not None and all(getattr(owner, k, None) is s['gol'][i] for i, k in enumerate(chei))

	def esec(s, eroare):
		s['job'] = None
		s['stare'] = 'esec'
		s['eroare'] = eroare
		if curent(s):
			# Pastreaza dictionarele disponibile inaintea cererii. Valorile
			# goale raman un substitut pentru apelant, nu un index reusit.
			for i, k in enumerate(chei):
				if s['vechi'][i] is not None:
					setattr(s['owner'], k, s['vechi'][i])
		print('[HdsBuchetePlugin] %s: %s' % (_('Indexul radioului nu a putut fi pregătit'), type(eroare).__name__))

	def abandonat(job):
		return not any(s['job'] is job and curent(s) and s['generatie'] == g for s, g in job['clienti'])

	def refuz(job, eroare):
		job['eroare'] = eroare
		job['gata'] = True
		for s, g in job['clienti']:
			if s['job'] is job and s['generatie'] == g:
				esec(s, eroare)
		if activ[0] is job:
			activ[0] = None

	def desprinde(s):
		job, s['job'] = s['job'], None
		if job is not None and abandonat(job):
			job['anulat'] = True
			coada.anuleaza(job['fir'])

	def inchide(s):
		if s['owner'] is None:
			return
		s['owner'] = None
		s['stare'] = 'inchis'
		desprinde(s)
		stari.remove(s)
		# Un fir deja pornit nu este asteptat sau ucis de interfata.
		if not stari and activ[0] is None:
			try:
				timer.stop()
			except Exception as e:
				print('[HdsBuchetePlugin] timer: %s' % type(e).__name__)

	def pregateste(s):
		job = activ[0]
		if job is not None and (job['anulat'] or job['revizie'] != revizie[0]):
			return
		if job is None:
			job = {'foto': SimpleNamespace(), 'gata': False, 'anulat': False, 'clienti': [], 'revizie': revizie[0]}
			activ[0] = job
			s['job'] = job
			job['clienti'].append((s, s['generatie']))
			def lucru():
				try:
					if not job['anulat']:
						original(job['foto'])
				except Exception as e:
					job['eroare'] = e
				finally:
					job['gata'] = True
			try:
				job['fir'] = fir(lucru)
				job['fir'].start(amanator=coada, la_esec=lambda f, e: refuz(job, e))
			except Exception as e:
				refuz(job, e)
		else:
			s['job'] = job
			job['clienti'].append((s, s['generatie']))

	def publica():
		job = activ[0]
		if job is not None:
			for s, g in job['clienti']:
				if s['job'] is job and not curent(s):
					s['job'] = None
					s['stare'] = 'invalidat'
			if abandonat(job):
				job['anulat'] = True
				coada.anuleaza(job['fir'])
			# Fotografia poate fi gata chiar inainte de finally-ul FEP.
			# Eliberarea locului se confirma inaintea urmatoarei admiteri.
			if job['gata'] and not job['fir'].is_alive():
				activ[0] = None
				for s, g in job['clienti']:
					if s['job'] is not job or s['generatie'] != g or not curent(s):
						continue
					if 'eroare' in job:
						esec(s, job['eroare'])
					else:
						owner = s['owner']
						s['job'] = None
						s['stare'] = 'gata'
						for k in chei:
							setattr(owner, k, getattr(job['foto'], k))
						owner.picon_cache = {}
						try:
							owner.update_picon(owner.get_picon_station())
						except Exception as e:
							print('[HdsBuchetePlugin] picon: %s' % type(e).__name__)
			else:
				for s, g in job['clienti']:
					if s['job'] is job and s['generatie'] == g:
						s['stare'] = 'asteptare' if job['fir'].in_asteptare else 'activ'
		for s in stari:
			if s['stare'] == 'asteptare' and s['job'] is None and curent(s):
				if monotonic() >= s['termen']:
					esec(s, TimeoutError(_('Indexul radioului nu a putut fi pregătit')))
				else:
					pregateste(s)

	def pas():
		try:
			# Anularile/invaliderile sunt vazute inaintea urmatoarei admiteri.
			publica()
			for callback in alarma.callback:
				callback()
			publica()
		except Exception as e:
			job = activ[0]
			if job is not None:
				job['anulat'] = True
				refuz(job, e)
				coada.anuleaza(job['fir'])
			for s in stari:
				if s['stare'] == 'asteptare':
					esec(s, e)
	if hasattr(timer, 'callback'):
		timer.callback.append(pas)
	else:
		alarma.legatura = timer.timeout.connect(pas)

	def citeste(self):
		if threading.get_ident() != principal:
			return original(self)
		s = getattr(self, '_hdsBuchete', None)
		if s is not None and s['owner'] is None:
			return
		if all(getattr(self, k, None) is not None for k in chei):
			return
		if s is None:
			s = {'owner': self, 'ceas': timer, 'generatie': 0, 'job': None}
			self._hdsBuchete = s
			stari.append(s)
			self.onClose.append(lambda: inchide(s))
		else:
			revizie[0] += 1
			desprinde(s)
		s['vechi'] = tuple(getattr(self, k, None) for k in chei)
		s['gol'] = ({}, {})
		s['generatie'] += 1
		s['stare'] = 'asteptare'
		s['termen'] = monotonic() + 5.
		s['eroare'] = None
		for i, k in enumerate(chei):
			setattr(self, k, s['gol'][i])
		pregateste(s)

	cls.scan_bouquet_service_refs = citeste
	cls._hdsIndexBuchete = True
	return True
