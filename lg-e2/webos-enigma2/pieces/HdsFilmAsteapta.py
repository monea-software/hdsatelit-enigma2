# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""AST2512A (Eduard 25.12.2026: "in every situation perfectly in step, the text and the voice, whatever their source"): a film, a recording,
the timeshift of the person. Nothing has to be delayed there: the lines are known ahead (HdsFilmAvans, HdsVorbireAvans, the subtitle pages
that the demux reads in front of the picture). Only when the translation or the voice of a line is not ready when the film gets to it, at the
start, after a jump, or with a service that answers late, the film stands for a moment before that line, instead of showing it late.

The live channels have their own way (Components/HdsImagineIntarziata.py), and a stream that cannot stand (a live channel of the internet)
is never stopped. Main loop only."""
import sys
import time
from collections import deque

OPRIRE_S = 0.35		# the film stops this long before the line that is not ready
REIA_S = 1.0		# and goes on when so much is ready in front of it
ASTEAPTA_MAX_S = 20.0	# one line is not waited for longer; it is not tried again
MESAJ_S = 1.5		# a stop shorter than this is shown without the message
# A service that hangs must not make a film of three seconds and stops of twenty: after two lines given up within RENUNTATE_S, or when the film
# stood for a quarter of the last two minutes, it is not stopped for ODIHNA_S; then one line is tried again, and given up it means another rest
RENUNTATE, RENUNTATE_S = 2, 180.0
STAT_DIN_S, STAT_MAX_S = 120.0, 30.0
ODIHNA_S = 300.0
SALT_S = 3.0		# the place of the film moved by more than this against the clock: a jump of the person, whose wait is another one
PAS_MS = 100


def _jurnal(text):
	print("[HdsFilmAsteapta] %s" % text)


class Oprire(object):
	"""the stop of one player: pas() at every step, with the place of the film and the first line in front of it that is not ready"""

	def __init__(self, owner, ceas=time.monotonic, fereastra=None):
		self.owner, self.ceas = owner, ceas
		self.fereastra_clasa, self.fereastra = fereastra, None
		self.oprit = False		# the film stands, by our order
		self.de_la = 0.0
		self.lasate = deque(maxlen=20)		# lines that were waited for ASTEAPTA_MAX_S
		self.opriri = []		# how long the last ones were
		self.renuntate = deque(maxlen=RENUNTATE)		# when lines were given up, since the last wait that ended well
		self.incercare = False		# and the film was left to play since then
		self.stat = deque()		# (from, to) of the last stops
		self.liber_pana = 0.0		# the film is not stopped until then
		self.loc = None		# (time, place) at the last step

	def _omul(self):
		"""the person has the film paused or winding: nothing is done over that"""
		stare = getattr(self.owner, "seekstate", None)
		return isinstance(stare, tuple) and tuple(stare[:3]) != (0, 0, 0) or bool(getattr(self.owner, "pe_pauza", False))

	def _statDin(self, acum):
		"""the seconds the film stood in the last STAT_DIN_S"""
		while self.stat and self.stat[0][1] <= acum - STAT_DIN_S:
			self.stat.popleft()
		return sum(b - max(a, acum - STAT_DIN_S) for a, b in self.stat) + (acum - self.de_la if self.oprit else 0.0)

	def _odihna(self, acum, motiv):
		self.liber_pana, self.incercare = acum + ODIHNA_S, True
		_jurnal("%s: the film is not stopped for its lines for %d minutes" % (motiv, ODIHNA_S // 60))

	def pas(self, service, poz, negata):
		"""negata: where the line begins (None: everything in front is ready) -> True while the film stands"""
		acum, vechi = self.ceas(), self.loc
		self.loc = acum, poz
		if vechi and not self.oprit and abs(poz - vechi[1] - (acum - vechi[0])) > SALT_S:
			self.stat.clear()
		if self.oprit:
			trecut = acum - self.de_la
			if self._omul():
				self._gata(trecut)		# PAUSE of the person: the film stays as they left it
				return False
			negata = negata if negata is not None and negata - poz < REIA_S else None
			stat = self._statDin(acum)
			if negata is not None and trecut < ASTEAPTA_MAX_S and stat < STAT_MAX_S and negata not in self.lasate:
				self._arata(trecut)
				return True
			self._comanda(service, False)
			self._gata(trecut)
			_jurnal("the film goes on from %.1f after %.1f s%s" % (poz, trecut, "" if negata is None else ", the line is still not ready"))
			if negata is None:
				self.renuntate.clear()
				self.incercare = False
				return False
			self.lasate.append(negata)
			self.renuntate.append(acum)
			if stat >= STAT_MAX_S:
				self._odihna(acum, "it stood for %d s of the last %d" % (stat, STAT_DIN_S))
			elif self.incercare or len(self.renuntate) == RENUNTATE and acum - self.renuntate[0] <= RENUNTATE_S:
				self._odihna(acum, "its lines are not ready in time")
			return False
		if negata is None or negata in self.lasate or acum < self.liber_pana or not -0.3 <= negata - poz < OPRIRE_S or self._omul() or \
				not self._comanda(service, True):
			return False
		self.oprit, self.de_la = True, acum
		_jurnal("the film waits at %.1f for the line of %.1f" % (poz, negata))
		return True

	def _comanda(self, service, sta):
		try:
			p = service.pause()
			if p is None:
				return False
			return not (p.pause() if sta else p.unpause())
		except AttributeError:
			return False

	def _arata(self, trecut):
		if trecut < MESAJ_S:
			return
		if self.fereastra is None and self.fereastra_clasa is not None:
			self.fereastra = self.fereastra_clasa(self.owner)
		if self.fereastra is not None:
			self.fereastra.arata(max(1.0, ASTEAPTA_MAX_S / 4 - trecut), ASTEAPTA_MAX_S / 4)

	def _gata(self, trecut):
		self.oprit = False
		self.stat.append((self.de_la, self.de_la + trecut))
		self.opriri.append(round(trecut, 1))
		del self.opriri[:-40]
		if self.fereastra is not None:
			self.fereastra.ascunde()

	def inchide(self):
		"""the film ends or its subtitle goes: nothing is left standing"""
		if self.oprit:
			nav = getattr(getattr(self.owner, "session", None), "nav", None)
			service = nav.getCurrentService() if nav is not None else None
			if service is not None and not self._omul():
				self._comanda(service, False)
			self._gata(self.ceas() - self.de_la)


def pentru(owner):
	o = getattr(owner, "hdsOprire", None)
	if o is None:
		try:
			from Screens.HdsPregatireTraducere import Pregatire
		except ImportError:
			Pregatire = None
		o = owner.hdsOprire = Oprire(owner, fereastra=Pregatire)
	return o


def dorita():
	"""the person did not choose "No delay" (the setting of the live channels, HdsImagineIntarziata)"""
	from Components.HdsImagineIntarziata import sincronizat
	return sincronizat()


def sta(owner):
	"""the film of this screen stands by our order (the seek state stays "play")"""
	return bool(getattr(getattr(owner, "hdsOprire", None), "oprit", False))


# ------------------------------------------------------------------ the pages of a recording and of the timeshift

class Pagini(object):
	"""the subtitle pages (DVB, teletext) of a file, announced by the kernel before their time: their translation and voice are waited for"""

	def __init__(self, owner, timer=None):
		self.owner = owner
		self.pagini = deque(maxlen=60)		# [second, texts, number of the picture still being read]
		if timer is None:
			from enigma import eTimer
			timer = eTimer()
			timer.callback.append(self.pasSigur)
		self.timer = timer

	def _pozitie(self, service):
		try:
			eroare, p = service.seek().getPlayPosition()
			return None if eroare or not isinstance(p, int) or p < 0 else p / 90000.0
		except AttributeError:
			return None

	def _serviciu(self):
		"""the service, while it plays from a file: a recording, or the timeshift of the person"""
		nav = self.owner.session.nav
		ref, service = nav.getCurrentlyPlayingServiceReference(), nav.getCurrentService()
		if ref is None or service is None or not ref.toString().startswith("1:"):
			return None
		if ref.getPath().startswith("/"):
			return service
		ts = service.timeshift()
		return service if ts is not None and ts.isTimeshiftActive() else None

	def anuntata(self, texte, ms, poza=None):
		service = self._serviciu()
		poz = self._pozitie(service) if service is not None else None
		if poz is None or ms <= 0:
			return
		if not self.pagini:
			self.timer.start(PAS_MS, False)
		self.pagini.append([poz + ms / 1000.0, texte, poza])

	def pozaCitita(self, poza, texte):
		for p in self.pagini:
			if p[2] == poza:
				p[1], p[2] = texte or (), None

	def pasSigur(self):
		try:
			self.pas()
		except Exception as e:
			_jurnal("step: %s: %s" % (type(e).__name__, str(e)[:120]))
			self.goleste()

	def pas(self):
		from Components.HdsImagineIntarziata import primaNegata
		service = self._serviciu()
		poz = self._pozitie(service) if service is not None else None
		if poz is None:
			self.goleste()
			return
		while self.pagini and self.pagini[0][0] > poz + 200.0:
			self.pagini.popleft()		# a jump back
		sta_acum = pentru(self.owner).pas(service, poz, primaNegata(self.pagini, poz))
		if not self.pagini and not sta_acum:
			self.timer.stop()

	def goleste(self):
		self.pagini.clear()
		self.timer.stop()
		o = getattr(self.owner, "hdsOprire", None)
		if o is not None:
			o.inchide()


def paginile(owner):
	p = getattr(owner, "hdsPaginiFilm", None)
	if p is None:
		p = owner.hdsPaginiFilm = Pagini(owner)
	return p


# ------------------------------------------------------------------ the lines of a film

def replicaNegata(depozit, poz, traducere=None, voce=None):
	"""where the first line begins that the film reaches in the next second without its translation, or without its voice; None: all are
	ready, or what is missing will not come"""
	negata = None
	if traducere is not None and not traducere.oprit and not traducere.esecuri:
		with depozit.lacat:
			negata = next((r[0] for r in depozit.replici if poz - 0.3 <= r[0] < poz + REIA_S and r[2] and not r[3]), None)
	if voce is not None and not voce.oprit:
		for u in voce.unitati:
			if u.s >= poz + REIA_S:
				break
			if u.s >= poz - 0.3 and not u.spusa and u.stare != "gata" and not (u.stare == "esec" and u.rezerva and not u.ramase):
				return u.s if negata is None else min(u.s, negata)
	return negata


def vorbireNegata(film, poz):
	"""a film whose speech is written down ahead (HdsVorbireAvans): where the part begins that is not written down yet; None while there is
	enough in front of the picture, at the end of the film, or when no text comes at all (no key, quota, no sound)"""
	d = film.depozit
	if d is None or film.oprit or film.motiv:
		return None
	pana = d.acoperit(max(0.0, poz))
	if pana - poz >= REIA_S or film.sfarsit is not None and pana >= film.sfarsit - 1.0:
		return None
	return max(pana, poz)
