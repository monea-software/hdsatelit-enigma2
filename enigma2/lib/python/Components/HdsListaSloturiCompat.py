# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Listarea externa a sloturilor: program pe lucrator, ecran original pe UI."""
import hashlib
import subprocess
import threading
import time
import types

MODUL = 'Plugins.Extensions.MultiBootSelector.plugin'
AMPRENTA = '37c082a7b6c56ca6852a058f69637d3a98bfe23a0512bd89a4473f27d3924252'


def _eroare():
	import builtins
	return getattr(builtins, '_', lambda t: t)('Programul de listare nu a răspuns. Încearcă din nou.')


def adapteaza(modul):
	clasa = getattr(modul, 'Scripts', None)
	original = getattr(clasa, 'reload_list', None)
	if not isinstance(original, types.FunctionType) or original.__globals__ is not vars(modul):
		return False
	if getattr(original, '_hdsSloturiFundal', False):
		return True
	try:
		with open(modul.__file__, 'rb') as f:
			date = f.read(65537).replace(b'\r\n', b'\n')
		if len(date) > 65536 or hashlib.sha256(date).hexdigest() != AMPRENTA:
			return False
	except (OSError, TypeError):
		return False
	pop, cale = getattr(modul, 'Popen', None), getattr(modul, 'path', None)
	program = getattr(modul, 'slotCmd', None)
	if not callable(pop) or cale is None or program != '/usr/bin/multiboot-selector.sh':
		return False
	cache = {'rezultat': None, 'cand': 0.0, 'generatie': 0}
	ascultatori = []
	observator = []

	def schimbat(*args):
		# Observatorul nu retine ecrane inchise. Ramane activ si intre doua
		# deschideri, ca un USB schimbat atunci sa nu reapara din cache.
		cache['generatie'] += 1
		cache['rezultat'] = None
		for asculta in ascultatori[:]:
			asculta()

	def citeste(stop):
		if stop.is_set():
			return None
		if not cale.isfile(program):
			return False, ''
		if stop.is_set():
			return None
		p = pop([program, 'list'], stdout=modul.PIPE, universal_newlines=True, start_new_session=True)
		def opreste_procesul():
			# Pe lucrator: si comenzile copil ale enumeratorului trebuie eliberate.
			import os
			import signal
			try:
				os.killpg(p.pid, signal.SIGKILL)
			except (AttributeError, OSError):
				try:
					p.kill()
				except OSError:
					pass  # Procesul se poate termina intre anulare si semnal.
			p.communicate(timeout=1)
		try:
			termen = time.monotonic() + 8
			while not stop.is_set():
				ramas = termen - time.monotonic()
				if ramas <= 0:
					raise subprocess.TimeoutExpired(program, 8)
				try:
					return True, p.communicate(timeout=min(.1, ramas))[0]
				except subprocess.TimeoutExpired:
					continue
			opreste_procesul()
			return None
		except Exception:
			try:
				opreste_procesul()
			except Exception:
				pass
			raise

	def reincarca(self):
		if threading.current_thread() is not threading.main_thread():
			return original(self)
		stare = getattr(self, '_hdsSlotStare', None)
		if stare is None:
			if not isinstance(getattr(self, 'onClose', None), list):
				return original(self)
			stare = {'ocupat': False, 'inchis': False, 'lucrare': None, 'generatie': 0, 'stop': None}
			self._hdsSlotStare = stare
			def reia():
				reincarca(self)
			ascultatori.append(reia)
			try:
				if not observator:
					from Components.Harddisk import harddiskmanager
					harddiskmanager.on_partition_list_change.append(schimbat)
					observator.append(schimbat)
			except (ImportError, AttributeError):
				pass
			def inchide():
				stare['inchis'] = True
				stare['generatie'] += 1
				if stare['stop'] is not None:
					stare['stop'].set()
				if stare['lucrare'] is not None:
					stare['lucrare'].opreste()
				if reia in ascultatori:
					ascultatori.remove(reia)
			self.onClose.append(inchide)
		if stare['inchis']:
			return
		stare['generatie'] += 1
		if stare['ocupat']:
			stare['stop'].set()
			return
		stare['ocupat'] = True
		generatie, suport = stare['generatie'], cache['generatie']
		stop = stare['stop'] = threading.Event()

		def lucru():
			return citeste(stop)

		def aplica(rezultat, eroare):
			# Cursorul se fotografiaza acum, nu la pornirea citirii: utilizatorul
			# poate alege alt rand cat timp discul lucreaza.
			ales = None
			eticheta_goala = None
			try:
				lista = self['list']
				cursor = lista.getSelectedIndex() if hasattr(lista, 'getSelectedIndex') else self.currentIndex
				ales = self.slist[cursor].index
				if str(ales) == '-1':
					eticheta_goala = self.slist[cursor].label
			except (KeyError, AttributeError, IndexError, TypeError):
				pass
			exista, text = rezultat if rezultat is not None else (True, '')
			class Cale:
				def isfile(self, p):
					return exista if p == program else cale.isfile(p)
				def __getattr__(self, nume):
					return getattr(cale, nume)
			class Raspuns:
				def communicate(self, *args, **kwargs):
					return text, None
			def pregatit(args, **kwargs):
				if threading.current_thread() is not threading.main_thread() or args != [program, 'list']:
					return pop(args, **kwargs)
				if eroare:
					raise OSError(_eroare())
				return Raspuns()
			mediu = vars(modul)
			vechi = mediu['Popen'], mediu['path']
			mediu['Popen'], mediu['path'] = pregatit, Cale()
			try:
				original(self)
			finally:
				mediu['Popen'], mediu['path'] = vechi
			try:
				if ales is not None:
					for i, element in enumerate(self.slist):
						if element.index == ales and (eticheta_goala is None or element.label == eticheta_goala):
							self.currentIndex = i
							break
				self['list'].setList([e.label for e in self.slist])
				self['list'].moveToIndex(self.currentIndex)
			except (KeyError, AttributeError):
				pass

		def gata(rezultat, eroare):
			stare['ocupat'], stare['lucrare'] = False, None
			if stare['inchis']:
				return
			if generatie != stare['generatie'] or suport != cache['generatie']:
				reincarca(self)
				return
			if not eroare and rezultat and rezultat[0]:
				cache.update(rezultat=rezultat, cand=time.monotonic())
			aplica(rezultat, eroare)

		# O redeschidere poate desena ultima lista completa imediat. Validarea
		# ramane pe lucrator; hotplug elimina fotografia inaintea altui desen.
		if cache['rezultat'] is not None and time.monotonic() - cache['cand'] < 2:
			aplica(cache['rezultat'], None)
		from Components.HdsPazaModel import LucrareFundal
		try:
			stare['lucrare'] = LucrareFundal(lucru, gata)
		except Exception as e:
			gata(None, type(e).__name__)

	reincarca._hdsSloturiFundal = True
	clasa.reload_list = reincarca
	return True
