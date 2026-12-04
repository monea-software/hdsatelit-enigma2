# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Listarea externa a sloturilor: program pe lucrator, ecran original pe UI."""
import hashlib
import threading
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

	def reincarca(self):
		if threading.current_thread() is not threading.main_thread():
			return original(self)
		stare = getattr(self, '_hdsSlotStare', None)
		if stare is None:
			if not isinstance(getattr(self, 'onClose', None), list):
				return original(self)
			stare = {'ocupat': False, 'inchis': False, 'lucrare': None}
			self._hdsSlotStare = stare
			def inchide():
				stare['inchis'] = True
				if stare['lucrare'] is not None:
					stare['lucrare'].opreste()
			self.onClose.append(inchide)
		if stare['inchis'] or stare['ocupat']:
			return
		stare['ocupat'] = True

		def lucru():
			exista = cale.isfile(program)
			if not exista:
				return False, ''
			p = pop([program, 'list'], stdout=modul.PIPE, universal_newlines=True)
			try:
				return True, p.communicate(timeout=8)[0]
			except Exception:
				try:
					p.kill()
					p.communicate(timeout=1)
				except Exception:
					pass
				raise

		def gata(rezultat, eroare):
			stare['ocupat'], stare['lucrare'] = False, None
			if stare['inchis']:
				return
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
				self['list'].setList([e.label for e in self.slist])
				self['list'].moveToIndex(self.currentIndex)
			except (KeyError, AttributeError):
				pass
		from Components.HdsPazaModel import LucrareFundal
		try:
			stare['lucrare'] = LucrareFundal(lucru, gata)
		except Exception as e:
			gata(None, type(e).__name__)

	reincarca._hdsSloturiFundal = True
	clasa.reload_list = reincarca
	return True
