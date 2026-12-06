# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Citire fara widgeturi pe un lucrator, rezultat publicat numai de ceasul interfetei.

PRF0312A (03.12.2026): si poarta pornirii. Masurat pe ZGEMMA H8.2H Plus .129: socketul web asculta de la ~28 s, dar API-ul
raspundea abia la 78-104 s, fiindca dupa RunReactor firele de fundal (DVB-I, semnele bazei, ordinea modulelor, citirea
modulelor, verificarea ECM, importuri) luau lacatul Python si firul principal ramanea cu 11-20 % din procesor; si InfoBar-ul
se facea mai incet din acelasi motiv. Pornirile care nu trebuie la primul ecran asteapta poarta
(dupaPornire, pe firul interfetei, in ordinea cererii, cate una la
PAS_COADA_MS) sau o asteapta pe firul lor (asteaptaPornirea). Poarta se deschide cand bara canalului exista, un canal e
pregatit (evUpdatedInfo, nu doar referinta ceruta la zap, sau receptorul e in standby) si ceasul vine la timp de LA_RAND
ori la rand (aceeasi regula ca paza DVB-I a lui PRF0212A), dar cel tarziu la PORNIRE_MAX_S (asistentul primei porniri,
receptor fara canale). Fara bucla (unelte, probe)
poarta e deschisa: nimic nu asteapta."""
import _thread
import threading
import time

# Activat de aplicatie, dupa initializarea interfetei. Uneltele fara bucla raman sincrone.
interfataPornita = False

PAS_S = 2
INTARZIERE_MAX_S = 0.5
LA_RAND = 5
PORNIRE_MAX_S = 300
PAS_COADA_MS = 1500

_poarta = threading.Event()
_coada = []
_stare = {"paza": None, "coada": None, "deschisa_la": None, "motiv": None, "pornita": False}


def pornireGata():
	"""Adevarat dupa poarta (sau cand nu s-a pornit paza: unelte, probe, pluginuri incarcate fara interfata)."""
	return _poarta.is_set() or not _stare["pornita"]


def asteaptaPornirea(secunde=PORNIRE_MAX_S):
	"""Pe un fir de fundal, inaintea muncii grele: asteapta poarta (cel mult `secunde`). Fara paza pornita nu asteapta."""
	if not _stare["pornita"]:
		return True
	return _poarta.wait(secunde)


def dupaPornire(functie, nume=None):
	"""Pe firul interfetei. Fara paza pornita sau cu poarta deschisa si coada goala: functie() acum, ca inainte. Altfel la
	rand dupa poarta, cate una la PAS_COADA_MS; o eroare ramane in jurnal si nu opreste coada."""
	if pornireGata() and not _coada:
		functie()
		return False
	_coada.append((nume or getattr(functie, "__name__", "?"), functie))
	return True


def _pasCoada():
	if not _coada:
		if _stare["coada"] is not None:
			_stare["coada"].stop()
		return
	nume, functie = _coada.pop(0)
	t0 = time.monotonic()
	try:
		functie()
	except Exception as eroare:
		print("[HdsDateFundal] pornirea amanata %s: %s" % (nume, type(eroare).__name__))
	durata = time.monotonic() - t0
	if durata >= 0.2:
		print("[HdsDateFundal] pornirea amanata %s: %.0f ms" % (nume, durata * 1000))
	if not _coada and _stare["coada"] is not None:
		_stare["coada"].stop()


def deschidePoarta(motiv="", timer=None):
	"""O singura data: deschide poarta (firele care asteapta pornesc) si porneste coada, cate una la PAS_COADA_MS."""
	if _poarta.is_set():
		return False
	_stare["deschisa_la"] = time.monotonic()
	_stare["motiv"] = motiv
	_poarta.set()
	print("[HdsDateFundal] pornirea s-a terminat (%s); porniri amanate: %d" % (motiv, len(_coada)))
	if _coada:
		if timer is None:
			from enigma import eTimer
			timer = eTimer()
		timer.callback.append(_pasCoada)
		_stare["coada"] = timer
		timer.start(PAS_COADA_MS, False)
	return True


class PazaPornirii(object):
	"""Pe firul interfetei, la PAS_S: poarta se deschide dupa LA_RAND batai la rand venite la timp (nici tarziu, nici in
	rafala dupa un blocaj) cu bara canalului facuta si programul canalului pregatit sau standby; cel tarziu la PORNIRE_MAX_S."""

	def __init__(self, session, ceas=None, gata=None, timer=None, timerCoada=None):
		self.session = session
		self.ceas = ceas or time.monotonic
		self.gata = gata or self._gataImplicit
		self.la_rand = 0
		self.ultima = None
		self.inceput = None
		self.serviciuGata = False
		self.evenimente = None
		if timer is None:
			from enigma import eTimer
			timer = eTimer()
		self.timer = timer
		self.timerCoada = timerCoada
		self.timer.callback.append(self.tic)

	def porneste(self):
		# Referinta curenta exista deja la cererea zap-ului. Numai programul primit
		# confirma ca prima acordare a trecut de SEC si ca decodorul poate porni.
		if self.session is not None:
			self.evenimente = self.session.nav.event
			# Inaintea pluginurilor: daca unul schimba canalul chiar in evUpdatedInfo,
			# evStart al canalului nou trebuie sa ramana ultimul semn vazut aici.
			self.evenimente.insert(0, self.eveniment)
		_stare["pornita"] = True
		_stare["paza"] = self
		self.inceput = self.ultima = self.ceas()
		self.timer.start(int(PAS_S * 1000), False)
		return self

	def eveniment(self, ev):
		from enigma import iPlayableService as P
		if ev in (P.evStart, P.evEnd, P.evTuneFailed):
			self.serviciuGata = False
			self.la_rand = 0
		elif ev == P.evUpdatedInfo:
			self.serviciuGata = True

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
			return self.serviciuGata and self.session.nav.getCurrentService() is not None
		except Exception:
			return False

	def tic(self):
		acum = self.ceas()
		pas = acum - self.ultima if self.ultima is not None else None
		la_timp = pas is not None and (PAS_S - INTARZIERE_MAX_S <= pas <= PAS_S + INTARZIERE_MAX_S)
		self.ultima = acum
		if _poarta.is_set():
			self.opreste()
			return
		if la_timp and self.gata():
			self.la_rand += 1
		else:
			self.la_rand = 0
		if self.la_rand >= LA_RAND:
			self.opreste()
			deschidePoarta("interfata gata la %.1f s" % (acum - self.inceput), self.timerCoada)
		elif acum - self.inceput >= PORNIRE_MAX_S:
			self.opreste()
			deschidePoarta("termenul de %d s" % PORNIRE_MAX_S, self.timerCoada)


def pornestePaza(session):
	"""Din mytest.py, dupa Session si inaintea pornirilor amanate. Orice eroare deschide poarta (nimic nu ramane oprit)."""
	try:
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
		# Rezultatul unui I/O deja pornit este abandonat; firul nu este asteptat.
		self.publica = lambda date, eroare: None
