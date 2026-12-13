# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Fire daemon fara confirmare asteptata pe interfata.

start() ramane strict: un refuz nativ lasa obiectul nepornit si reutilizabil.
Pentru lucrari finite care suporta amanarea, start(amanator=..., la_esec=...)
rezerva explicit un loc in CoadaPornire. is_alive() descrie numai firul nativ;
in_asteptare descrie rezervarea, iar join() asteapta terminarea rezervarii.
Apelantul trebuie sa trateze esecul asincron prin la_esec(fir, exceptie).
Nu activam amanarea dupa numele firului: buclele persistente si apelantii care
publica rezultatul numai din target au contracte diferite.
"""
import _thread
import builtins
import threading
import math
import time


def _(text):
	traducere = getattr(builtins, '_', None)
	return traducere(text) if callable(traducere) else text


class PornireAnulata(RuntimeError):
	"""Lucrarea rezervata a fost anulata inainte de pornirea nativa."""


class FirFundal:
	def __init__(self, target, name):
		self.target = target
		self.name = name
		self.ident = self.native_id = None
		self._pornit = False
		self._acceptat = False
		self._gata = threading.Event()
		self._zavor = threading.Lock()
		self.eroare = None
		self._amanator = None
		if not callable(target):
			raise TypeError(_("Lucrarea trebuie să fie apelabilă"))

	@property
	def daemon(self):
		return True

	@daemon.setter
	def daemon(self, valoare):
		if valoare is not True:
			raise ValueError(_("FirFundal acceptă numai fire daemon"))

	@property
	def in_asteptare(self):
		with self._zavor:
			return self._acceptat and not self._pornit and not self._gata.is_set()

	def start(self, amanator=None, la_esec=None):
		with self._zavor:
			if self._acceptat:
				raise RuntimeError("Firul a fost deja pornit")
			if amanator is not None:
				amanator._pune(self, la_esec)
			else:
				self._lanseaza()

	def _lanseaza(self):
		# Apelat cu zavorul tinut. Copilul il ia inainte sa publice ident/gata,
		# deci poate termina imediat fara sa inverseze starea publicata de start.
		_thread.start_new_thread(self._ruleaza, ())
		self._acceptat = self._pornit = True

	def _ruleaza(self):
		try:
			with self._zavor:
				self.ident = threading.get_ident()
				self.native_id = threading.get_native_id()
			# RSP1012A: cedeaza intai interfetei; fara modulul (incarcare izolata) lucrarea porneste oricum (FEP1012A).
			try:
				from Tools.HdsFereastraZap import cedeaza
			except ImportError:
				cedeaza = None
			if cedeaza is not None:
				cedeaza()
			self.target()
		finally:
			with self._zavor:
				self.target = None
				self._gata.set()

	def is_alive(self):
		with self._zavor:
			return self._pornit and not self._gata.is_set()

	def join(self, timeout=None):
		with self._zavor:
			if not self._acceptat or (not self._gata.is_set() and self.ident == threading.get_ident()):
				raise RuntimeError("Asteptare nevalida a firului")
		self._gata.wait(timeout)


class CoadaPornire:
	"""Admitere explicita pentru lucrari finite, administrata numai de UI.

	Toate limitele sunt ale apelantului, dupa durata si utilitatea lucrarilor,
	nu limite ale sistemului: capacitate include asteptarea SI firele active;
	paralelism limiteaza firele, interval_s distanteaza incercarile native,
	termen_s limiteaza asteptarea pana la lansare. Un tick incearca cel mult
	o pornire, chiar dupa revenirea resurselor. Nu exista fir de supraveghere.

	la_esec este obligatoriu: la termen/anulare callbackul primeste eroarea,
	target nu este executat, iar join este eliberat. La coada plina/inchisa
	start ridica sincron si firul ramane reutilizabil. Exceptiile targetului
	raman vizibile prin mecanismul nativ _thread, ca la start strict.
	opreste anuleaza asteptarea; firele deja lansate se termina cooperativ,
	prin contractul targetului, fara asteptare sau ucidere din UI.
	"""

	def __init__(self, capacitate, paralelism, interval_s, termen_s, fabrica_ceas=None, ceas=time.monotonic):
		if threading.get_ident() != threading.main_thread().ident:
			raise RuntimeError(_("Coada de pornire se creează pe firul principal"))
		if type(capacitate) is not int or type(paralelism) is not int or not 1 <= paralelism <= capacitate:
			raise ValueError(_("Limite nevalide pentru coada de pornire"))
		if not all(math.isfinite(x) and x > 0 for x in (interval_s, termen_s)):
			raise ValueError(_("Intervalele trebuie să fie pozitive și finite"))
		if fabrica_ceas is None:
			from enigma import eTimer
			fabrica_ceas = eTimer
		self.capacitate, self.paralelism = capacitate, paralelism
		self.interval_s, self.termen_s = interval_s, termen_s
		self._ceas = ceas
		self._principal = threading.get_ident()
		self._asteapta = []
		self._active = []
		self._inchis = False
		self._urmatoarea = ceas()
		self._timer = fabrica_ceas()
		if hasattr(self._timer, 'callback'):
			self._timer.callback.append(self._pas)
			self._legatura = None
		else:
			self._legatura = self._timer.timeout.connect(self._pas)

	def _pePrincipal(self):
		if threading.get_ident() != self._principal:
			raise RuntimeError(_("Coada de pornire se administrează pe firul principal"))

	def _curataActive(self):
		self._active[:] = [f for f in self._active if not f._gata.is_set()]

	def _armeaza(self):
		if not self._inchis and (self._asteapta or self._active):
			self._timer.start(max(1, math.ceil(self.interval_s * 1000)), True)

	def _pune(self, fir, la_esec):
		self._pePrincipal()
		if not callable(la_esec):
			raise TypeError(_("Amânarea cere un callback de eșec"))
		self._curataActive()
		if self._inchis or len(self._asteapta) + len(self._active) >= self.capacitate:
			raise RuntimeError(_("Coada de pornire este închisă sau plină"))
		intrare = (fir, self._ceas() + self.termen_s, la_esec)
		self._asteapta.append(intrare)
		try:
			self._armeaza()
		except BaseException:
			self._asteapta.remove(intrare)
			raise
		fir._acceptat = True
		fir._amanator = self

	def _incheie(self, intrare, eroare):
		fir, _, callback = intrare
		with fir._zavor:
			fir.eroare = eroare
			fir.target = None
			fir._amanator = None
			fir._gata.set()
		callback(fir, eroare)

	def _pas(self):
		self._pePrincipal()
		if self._inchis:
			return
		try:
			self._curataActive()
			acum = self._ceas()
			# Scoatem toate expiratele inaintea callbackurilor, care pot reintra.
			expirate = [x for x in self._asteapta if x[1] <= acum]
			self._asteapta[:] = [x for x in self._asteapta if x[1] > acum]
			self._notifica(expirate, TimeoutError(_("Termenul pornirii în fundal a expirat")))
			acum = self._ceas()
			if self._inchis or not self._asteapta or len(self._active) >= self.paralelism or acum < self._urmatoarea:
				return
			intrare = self._asteapta[0]
			# Un callback anterior poate dura sau reintra. Nu lansam cu ora
			# veche si nici nu repetam nelimitat callbackuri in acelasi tick.
			if intrare[1] <= acum:
				self._asteapta.remove(intrare)
				self._incheie(intrare, TimeoutError(_("Termenul pornirii în fundal a expirat")))
				return
			fir = intrare[0]
			self._urmatoarea = acum + self.interval_s
			try:
				with fir._zavor:
					fir._lanseaza()
			except RuntimeError as e:
				if str(e) == "can't start new thread":
					return
				self._asteapta.remove(intrare)
				self._incheie(intrare, e)
				raise
			except BaseException as e:
				self._asteapta.remove(intrare)
				self._incheie(intrare, e)
				raise
			self._asteapta.remove(intrare)
			fir._amanator = None
			self._active.append(fir)
		finally:
			try:
				self._armeaza()
			except BaseException as e:
				# Fara timer nu promitem reluarea lucrarilor ramase.
				ramase, self._asteapta = self._asteapta, []
				self._notifica(ramase, e)
				raise

	def _notifica(self, intrari, eroare):
		erori = []
		for intrare in intrari:
			try:
				self._incheie(intrare, eroare)
			except BaseException as e:
				erori.append(e)
		if len(erori) == 1:
			raise erori[0]
		if erori:
			raise BaseExceptionGroup(_("Erori la notificarea lucrărilor de fundal"), erori)

	def anuleaza(self, fir):
		self._pePrincipal()
		for intrare in self._asteapta:
			if intrare[0] is fir:
				self._asteapta.remove(intrare)
				self._incheie(intrare, PornireAnulata(_("Pornirea în fundal a fost anulată")))
				return True
		return False

	def opreste(self):
		self._pePrincipal()
		self._inchis = True
		ramase, self._asteapta = self._asteapta, []
		self._active = []
		try:
			self._timer.stop()
		finally:
			self._notifica(ramase, PornireAnulata(_("Coada de pornire a fost oprită")))
