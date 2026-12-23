# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Read without widgets on a worker, result published only by the interface clock.

PRF0312A (03.12.2026): and the startup gate. Measured on ZGEMMA H8.2H Plus. 129: web socket listens from ~28 s, but API responded
only at 78-104 s, because after RunReactor background threads (DVB-I, base signs, module order, module reading, ECM check,
imports) held the Python lock and the main thread remained with 11-20 % of the CPU; and the InfoBar was done slower for the same
reason. Startups that are not required for the first screen wait for the gate (dupaPornire, on the
interface thread, in request order, one at a time at PAS_COADA_MS)
or wait for it on their own thread (asteaptaPornirea). The gate opens when the channel bar exists, a channel is ready
(evUpdatedInfo, not just the reference requested at zap, or the receiver is in standby) and the clock arrives in time LA_RAND
times in a row (same rule as PRF0212A's DVB-I guard), but at the latest at PORNIRE_MAX_S (first startup assistant,
receiver without channels). Without loop (tools,
probes) the gate is open: nothing waits."""
import _thread
import threading
import time

# Activated by application, after interface initialization. Tools without loop remain synchronous.
interfataPornita = False

PAS_S = 2
INTARZIERE_MAX_S = 0.5
LA_RAND = 5
PORNIRE_MAX_S = 300
PAS_COADA_MS = 1500
# VDU1412A (15.12.2026): after the "Preparing interface" stage (Components/HdsEtapaPornire.py) the interface thread is free
# immediately, so the LA_RAND time beats came at ~25 s after the interface appeared (in 0.8.0 at ~53 s, because InfoBar did
# its work after showing): deferred starts and waiting threads fell over the user's first keys (Zgemma H8.2H Plus .133: list
# down/up 2,2-2,9 s at 13-17 s after the gate, same as in 0.8.0 at 41-45 s after it). Only when the stage has run, the
# gate waits and LINISTE_DUPA_ETAPA_S from the first beat with the interface ready (channel prepared); without the stage
# (wizard, safe mode, tools, probes) as before. The PORNIRE_MAX_S term remains.
LINISTE_DUPA_ETAPA_S = 45

_poarta = threading.Event()
_coada = []
_stare = {"paza": None, "coada": None, "deschisa_la": None, "motiv": None, "pornita": False, "oprita": False, "oprire": None}


def pornireGata():
	"""True after the gate (or when guard did not start: tools, probes, plugins loaded without interface)."""
	return _poarta.is_set() or not _stare["pornita"]


def asteaptaPornirea(secunde=PORNIRE_MAX_S):
	"""On a background thread, before heavy work: wait for the gate (at most `secunde`). Without guard enabled, it does not wait."""
	if not _stare["pornita"]:
		return True
	return _poarta.wait(secunde)


class PornirePregatita:
	"""Explicit preparation without GUI objects; application remains on the interface thread."""
	def __init__(self, pregateste, aplica):
		self.pregateste, self.aplica = pregateste, aplica
		self.pornita = self.gata = False
		self.rezultat = self.eroare = None

	def _lucru(self):
		try:
			# Only this thread, never process/interface priority.
			import os
			if hasattr(os, "setpriority"):
				try:
					os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
				except OSError:
					pass
			self.rezultat = self.pregateste()
		except Exception as eroare:
			self.eroare = type(eroare).__name__
		finally:
			self.gata = True

	def incepe(self):
		self.pornita = True
		try:
			_thread.start_new_thread(self._lucru, ())
		except Exception as eroare:
			self.eroare = type(eroare).__name__
			self.gata = True

	def __call__(self):
		if not self.pornita:
			# Tools without loop/guard: we keep direct execution, without waiting on thread.
			return self.aplica(self.pregateste())
		if not self.gata:
			raise RuntimeError("Pregatirea nu s-a terminat")
		if self.eroare is not None:
			raise RuntimeError(self.eroare)
		rezultat, self.rezultat = self.rezultat, None
		return self.aplica(rezultat)


def _armeazaCoada(ms=PAS_COADA_MS, timer=None):
	if _stare["coada"] is None:
		if timer is None:
			from enigma import eTimer
			timer = eTimer()
		timer.callback.append(_pasCoada)
		_stare["coada"] = timer
	_stare["coada"].start(ms, False)


def dupaPornire(functie, nume=None):
	"""On the interface thread. Without guard enabled or with the gate open and queue empty: function() now, as before. Otherwise in line
	after the gate, one at a time at PAS_COADA_MS; an error remains in the log and does not stop the queue."""
	if _stare["oprita"]:
		return False
	if pornireGata() and not _coada and (not _stare["pornita"] or not isinstance(functie, PornirePregatita)):
		functie()
		return False
	_coada.append((nume or getattr(functie, "__name__", "?"), functie))
	if _poarta.is_set() and len(_coada) == 1:
		_armeazaCoada()
	return True


def _pasCoada():
	if _stare["oprita"]:
		return
	if not _coada:
		if _stare["coada"] is not None:
			_stare["coada"].stop()
		return
	nume, functie = _coada[0]
	if isinstance(functie, PornirePregatita):
		if not functie.pornita:
			functie.incepe()
		if not functie.gata:
			_armeazaCoada(20)
			return
	_coada.pop(0)
	t0 = time.monotonic()
	try:
		functie()
	except Exception as eroare:
		print("[HdsDateFundal] pornirea amanata %s: %s" % (nume, type(eroare).__name__))
	durata = time.monotonic() - t0
	if durata >= 0.1:
		print("[HdsDateFundal] pornirea amanata %s: %.0f ms" % (nume, durata * 1000))
	if not _coada and _stare["coada"] is not None:
		_stare["coada"].stop()
	elif _coada:
		_armeazaCoada()


def deschidePoarta(motiv="", timer=None):
	"""Once: open the gate (waiting threads start) and start the queue, one at a time at PAS_COADA_MS."""
	if _stare["oprita"] or _poarta.is_set():
		return False
	_stare["deschisa_la"] = time.monotonic()
	_stare["motiv"] = motiv
	_poarta.set()
	print("[HdsDateFundal] pornirea s-a terminat (%s); porniri amanate: %d" % (motiv, len(_coada)))
	if _coada:
		_armeazaCoada(timer=timer)
	return True


class PazaPornirii(object):
	"""On the interface thread, at PAS_S: the gate opens after LA_RAND consecutive timely beats (neither late, nor in a
	burst after a freeze) with the channel bar made and channel program ready or standby; at the latest at PORNIRE_MAX_S."""

	def __init__(self, session, ceas=None, gata=None, timer=None, timerCoada=None):
		self.session = session
		self.ceas = ceas or time.monotonic
		self.gata = gata or self._gataImplicit
		self.la_rand = 0
		self.ultima = None
		self.inceput = None
		self.serviciuGata = False
		self.serviciuEsuat = False
		self.evenimente = None
		self.gata_la = None
		if timer is None:
			from enigma import eTimer
			timer = eTimer()
		self.timer = timer
		self.timerCoada = timerCoada
		self.timer.callback.append(self.tic)

	def porneste(self):
		# Current reference already exists at zap request. Only the received program
		# confirms that the first tuning passed SEC and the decoder can start.
		if self.session is not None:
			self.evenimente = self.session.nav.event
			# Before plugins: if one changes the channel even in evUpdatedInfo,
			# evStart of the new channel must remain the last sign seen here.
			self.evenimente.insert(0, self.eveniment)
		_stare["pornita"] = True
		_stare["paza"] = self
		self.inceput = self.ultima = self.ceas()
		self.timer.start(int(PAS_S * 1000), False)
		return self

	def eveniment(self, ev):
		from enigma import iPlayableService as P
		if ev in (P.evStart, P.evEnd):
			self.serviciuGata = False
			self.serviciuEsuat = False
			self.la_rand = 0
		elif ev == P.evTuneFailed or ev == getattr(P, "evUser", -256) + 16:
			# IPTV player also fails (e.g., HTTP403), without evUpdatedInfo.
			# Channel remains failed; only the wait for deferred work ends.
			self.serviciuGata = False
			self.serviciuEsuat = True
			self.la_rand = 0
		elif ev == P.evUpdatedInfo:
			self.serviciuGata = True
			self.serviciuEsuat = False

	def opreste(self):
		self.timer.stop()
		if self.evenimente is not None:
			if self.eveniment in self.evenimente:
				self.evenimente.remove(self.eveniment)
			self.evenimente = None

	def _gataImplicit(self):
		try:
			from Screens.InfoBar import InfoBar
			if InfoBar.instance is None:
				return False
		except Exception:
			return False
		try:
			from Screens import Standby
			if Standby.inStandby is not None:
				return True
		except Exception:
			pass
		try:
			if self.serviciuEsuat:
				return self.session.nav.getCurrentlyPlayingServiceReference() is not None
			return self.serviciuGata and self.session.nav.getCurrentService() is not None
		except Exception:
			return False

	def _linisteGata(self, acum):
		"""After the startup stage: at least LINISTE_DUPA_ETAPA_S from the first beat with the interface ready; otherwise true."""
		if not _etapaFacuta():
			return True
		return self.gata_la is not None and acum - self.gata_la >= LINISTE_DUPA_ETAPA_S

	def tic(self):
		if _stare["oprita"]:
			self.opreste()
			return
		acum = self.ceas()
		pas = acum - self.ultima if self.ultima is not None else None
		la_timp = pas is not None and (PAS_S - INTARZIERE_MAX_S <= pas <= PAS_S + INTARZIERE_MAX_S)
		self.ultima = acum
		if _poarta.is_set():
			self.opreste()
			return
		if la_timp and self.gata():
			self.la_rand += 1
			if self.gata_la is None:
				self.gata_la = acum
		else:
			self.la_rand = 0
		if self.la_rand >= LA_RAND and self._linisteGata(acum):
			self.opreste()
			deschidePoarta("interfata gata la %.1f s" % (acum - self.inceput), self.timerCoada)
		elif acum - self.inceput >= PORNIRE_MAX_S:
			self.opreste()
			deschidePoarta("termenul de %d s" % PORNIRE_MAX_S, self.timerCoada)


def _etapaFacuta():
	"""True when "Preparing interface" stage ran before InfoBar showing (VDU1412A)."""
	try:
		import sys
		E = sys.modules.get("Components.HdsEtapaPornire")
		return bool(E is not None and E._stare.get("facuta"))
	except Exception:
		return False


def oprestePorniri():
	"""Shutdown GUI: no delayed result starts services or timers anymore."""
	_stare["oprita"] = True
	if _stare["paza"] is not None:
		_stare["paza"].opreste()
	_coada[:] = []
	if _stare["coada"] is not None:
		_stare["coada"].stop()


def pornestePaza(session):
	"""From mytest.py, after Session and before deferred boots. Any error opens the gate (nothing remains stopped)."""
	try:
		if _stare["oprire"] is None:
			from twisted.internet import reactor
			_stare["oprire"] = reactor.addSystemEventTrigger("before", "shutdown", oprestePorniri)
		if _stare["paza"] is None and not _poarta.is_set():
			PazaPornirii(session).porneste()
	except Exception as eroare:
		print("[HdsDateFundal] paza pornirii: %s" % type(eroare).__name__)
		_stare["pornita"] = True
		deschidePoarta("eroare la paza")


class Citire:
	def __init__(self, citeste, publica, timer=None):
		if timer is None:
			from enigma import eTimer
			timer = eTimer()
		self.timer = timer
		self.timer.callback.append(self.preia)
		self.citeste = citeste
		self.publica = publica
		self.cerere = None
		self.ultima = None
		self.generatie = 0
		self.inchis = False

	def cere(self, *argumente):
		if self.inchis:
			return False
		self.generatie += 1
		self.ultima = (self.generatie, argumente)
		if self.cerere is None:
			self._porneste()
		return True

	def _porneste(self):
		generatie, argumente = self.ultima
		self.ultima = None
		cerere = {"gata": False, "generatie": generatie}
		self.cerere = cerere
		def lucru():
			try:
				cerere["date"] = self.citeste(*argumente)
			except Exception as eroare:
				cerere["eroare"] = type(eroare).__name__
			finally:
				cerere["gata"] = True
		try:
			_thread.start_new_thread(lucru, ())
		except Exception as eroare:
			cerere["eroare"] = type(eroare).__name__
			cerere["gata"] = True
		self.timer.start(50, False)

	def preia(self):
		cerere = self.cerere
		if self.inchis or cerere is None or not cerere["gata"]:
			return
		self.cerere = None
		self.timer.stop()
		if self.ultima is not None:
			self._porneste()
			return
		self.publica(cerere.get("date"), cerere.get("eroare"))

	def inchide(self):
		self.inchis = True
		self.ultima = None
		self.timer.stop()
		# Result of an already started I/O is abandoned; thread is not waited for.
		self.publica = lambda date, eroare: None
