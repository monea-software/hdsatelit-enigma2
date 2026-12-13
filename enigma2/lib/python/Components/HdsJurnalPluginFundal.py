# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Jurnal cu argumente: admitere marginita, un scriitor, fara I/O pe apelant.

La presiune refuzam randul nou, cu contor si avertizare; nu blocam si nu
suprascriem randuri acceptate. O scriere incerta nu se repeta: ar dubla date.
Oprirea dreneaza randurile acceptate, fara join pe interfata. Nu garanteaza
persistenta la oprirea fortata a procesului sau la defectarea discului.
"""
import builtins
import hashlib
import os
import sys
import threading
import time
import types
from collections import deque

MODUL = 'Plugins.Extensions.vavoo.vUtils'
# Original local verificat; amprentele codului incarcat nu cer citirea discului.
SHA_ORIGINAL = '2819a9919ff8c59131c67c41e9b20eeeee8cd880d73df5196c53ca200f6a7566'
AMPRENTE = frozenset((
	('4f91cc2a41b49300a6c3fc71466db3b83e00d14e2257324319aec87845250b89',
	 '1f3d49af7407fb1f356985a601b169bdb626bf52da3dcbc259d5dd5f289ac160'),
	('ad6c06e9af9ab4f64cf8e7e8da3519b8bf5ec60a29755b5841969e885866824c',
	 'edbfc1a8671f21f543685c7319b550cbe801b6435dc95686d820d15abd7111d5'),
))


def _semn(functie):
	if type(functie) is not types.FunctionType:
		return None
	def cod(c):
		return (c.co_code, c.co_names, tuple(cod(v) if type(v) is types.CodeType else v for v in c.co_consts),
			c.co_varnames, c.co_argcount, c.co_kwonlyargcount, c.co_posonlyargcount,
			c.co_flags, c.co_freevars, c.co_cellvars, c.co_exceptiontable)
	return hashlib.sha256(repr((sys.version_info[:2], cod(functie.__code__))).encode('utf-8')).hexdigest()


class JurnalFundal:
	def __init__(self, modul, capacitate=256, caractere=16384, porneste=None):
		self.modul = modul
		self.capacitate, self.caractere = capacitate, caractere
		self._append = modul._append_to_log
		self._rotate = modul._rotate_log_if_needed
		self._coada = deque()
		self._lacat = threading.Lock()
		self._fir = False
		self._oprit = False
		self._inExecutie = 0
		self._secventa = 0
		self._maxim = 0
		self._urmatoarea = 0.
		self._porneste = porneste or self._pornire
		self._numere = dict.fromkeys(('refuzate', 'erori', 'refuz_fir'), 0)
		self.ultima_eroare = None
		self.scrise = 0
		self.terminate = threading.Event()
		self.terminate.set()
		self._avertizate = (0, 0, 0)
		self._avertizare_la = 0.

	@staticmethod
	def _pornire(tinta):
		import _thread
		_thread.start_new_thread(tinta, ())

	def _eroare(self, fel, detaliu):
		# CPython 3.12/3.14 cu GIL: operatia pe dict/str/int exacte nu contine
		# apel Python, salt inapoi sau eliberare GIL. Nu asteapta alt lacat.
		# Varianta fara GIL este refuzata la activare.
		self._numere[fel] += 1
		self.ultima_eroare = (fel, detaliu)

	def _contoare(self):
		return self._numere.copy()

	def cere(self, line=None, rotire=False):
		if (not rotire and (type(line) is not str or len(line) > self.caractere)):
			self._eroare('refuzate', 'argument')
			return None
		cale, maxim = self.modul.LOG_FILE, self.modul.LOG_MAX_BYTES
		if type(cale) is not str or len(cale) > 4096 or type(maxim) is not int:
			self._eroare('refuzate', 'configuratie')
			return None
		if not self._lacat.acquire(False):
			self._eroare('refuzate', 'lacat')
			return None
		try:
			if self._oprit or len(self._coada) + self._inExecutie >= self.capacitate:
				self._eroare('refuzate', 'oprit' if self._oprit else 'coada plina')
				return None
			self._secventa += 1
			self._coada.append((self._secventa, line, cale, maxim, rotire))
			self._maxim = max(self._maxim, len(self._coada) + self._inExecutie)
			self.terminate.clear()
		finally:
			self._lacat.release()
		return None

	def stare(self):
		return dict(self._contoare(), acceptate=self._secventa, scrise=self.scrise,
			backlog=len(self._coada) + self._inExecutie, maxim=self._maxim,
			oprit=self._oprit, fir=self._fir, ultima_eroare=self.ultima_eroare)

	def opreste(self):
		# Nu elibereaza/demonteaza adaptorul: nicio scriere sincrona nu poate
		# depasi coada in curs de drenare. Apelurile ulterioare sunt raportate.
		self._oprit = True

	def pas(self, acum=None):
		acum = time.monotonic() if acum is None else acum
		if acum < self._urmatoarea or not self._lacat.acquire(False):
			return
		try:
			if self._fir or not self._coada:
				return
			self._fir = True
		finally:
			self._lacat.release()
		try:
			self._porneste(self._ruleaza)
		except Exception as e:
			self._fir = False
			self._urmatoarea = acum + 1.
			self._eroare('refuz_fir', type(e).__name__)

	def _scrie(self, cerere):
		_, line, cale, maxim, rotire = cerere
		erori = []
		def observa(fn):
			def apel(*a, **k):
				try:
					return fn(*a, **k)
				except Exception as e:
					erori.append((type(e).__name__, getattr(e, 'errno', None)))
					raise
			return apel
		class Fisier:
			def __init__(self, f): self.f = f
			def __enter__(self):
				observa(self.f.__enter__)()
				return self
			def __exit__(self, *a): return observa(self.f.__exit__)(*a)
			def write(self, text):
				n = observa(self.f.write)(text)
				if n is not None and n != len(text):
					erori.append(('scriere partiala', None))
				return n
		def deschide(*a, **k):
			return Fisier(observa(builtins.open)(*a, **k))
		def importa(nume, *a, **k):
			if nume == 'os':
				return types.SimpleNamespace(rename=observa(os.rename))
			return builtins.__import__(nume, *a, **k)
		globale = dict(self._append.__globals__)
		globale.update(LOG_FILE=cale, LOG_MAX_BYTES=maxim, PY2=False,
			open=deschide, isfile=observa(os.path.isfile), getsize=observa(os.path.getsize),
			remove=observa(os.remove), __builtins__=dict(vars(builtins), __import__=importa))
		r = types.FunctionType(self._rotate.__code__, globale, self._rotate.__name__)
		globale['_rotate_log_if_needed'] = r
		f = types.FunctionType(self._append.__code__, globale, self._append.__name__)
		try:
			r() if rotire else f(line)
		except Exception as e:
			erori.append((type(e).__name__, getattr(e, 'errno', None)))
		if erori:
			self._eroare('erori', erori[-1])
		else:
			self.scrise += 1

	def _ruleaza(self):
		try:
			while True:
				with self._lacat:
					if not self._coada:
						return
					cerere = self._coada.popleft()
					self._inExecutie = 1
				try:
					self._scrie(cerere)
				except Exception as e:
					self._eroare('erori', type(e).__name__)
				finally:
					with self._lacat:
						self._inExecutie = 0
		finally:
			# Nici exceptiile interne nu lasa un fir fictiv care opreste revenirea.
			with self._lacat:
				self._fir = False
				if not self._coada:
					self.terminate.set()

	def avertizare(self):
		"""Citire pe UI, fara continutul liniilor sau cai in mesaj."""
		contoare = self._contoare()
		c = tuple(contoare[n] for n in ('refuzate', 'erori', 'refuz_fir'))
		acum = time.monotonic()
		if c == self._avertizate or acum < self._avertizare_la:
			return None
		self._avertizate, self._avertizare_la = c, acum + 30.
		return c


def adapteaza(modul, fa_ceas, anunta):
	if getattr(modul, '_hds_jurnal', None) is not None:
		return modul._hds_jurnal
	if getattr(modul, '__name__', None) != MODUL or getattr(modul, 'PY2', None) is not False:
		return None
	if sys.implementation.name != 'cpython' or not getattr(sys, '_is_gil_enabled', lambda: True)():
		return None
	functii = tuple(getattr(modul, n, None) for n in ('_append_to_log', '_rotate_log_if_needed'))
	if tuple(_semn(f) for f in functii) not in AMPRENTE:
		return None
	if (any(f.__globals__ is not modul.__dict__ for f in functii)
			or getattr(modul, 'open', builtins.open) is not builtins.open
			or any(getattr(modul, n, None) is not f for n, f in (
				('isfile', os.path.isfile), ('getsize', os.path.getsize), ('remove', os.remove)))):
		return None
	j = JurnalFundal(modul)
	def tic():
		j.pas()
		avertizare = j.avertizare()
		if avertizare is not None:
			try:
				anunta(avertizare)
			except Exception:
				# Refacem semnalizarea la urmatorul tic, fara pierdere tacuta.
				j._avertizate = (-1, -1, -1)
				j._avertizare_la = time.monotonic() + 1.
		ceas.start(1000, True)
	ceas, legatura = fa_ceas(tic)
	ceas.start(1000, True)
	def append(line): return j.cere(line)
	def rotate(): return j.cere(rotire=True)
	for nou, original in ((append, functii[0]), (rotate, functii[1])):
		nou.__name__, nou.__doc__, nou.__module__ = original.__name__, original.__doc__, original.__module__
	j.ceas, j.legatura = ceas, legatura
	modul._append_to_log, modul._rotate_log_if_needed = append, rotate
	modul._hds_jurnal = j
	return j
