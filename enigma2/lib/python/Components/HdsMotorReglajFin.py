# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMotorReglajFin.py - automatic fine-tuning of the antenna with motor ("Antenna rotation", 5 key; /motor web page).
#
# Forum request (829, ZGEMMA H9.2H SE): the antenna reaches the satellite, but not quite at the signal peak; the man wants the
# receiver to search by itself, with small steps, for the place with the best signal and stop there.
#
# How it works (our code):
#   1. measures the signal on the screen's reference satellite (the one being listened to), with the antenna in place: it must be locked in
#      at least 3/4 of the readings and the tuner must provide quality (or SNR in dB); otherwise it refuses, without any movement;
#   2. moves step by step west (one step DiSEqC per command), with a short measurement after each, until it passes the peak
#      and signal drops below threshold (or is lost) or until PASI_MAX steps from start;
#   3. from there it moves step by step east and measures fully at each step, until it passes the peak and signal drops below
#      threshold or until PASI_MAX steps east from start. All points from which the center is calculated are measured in
#      the same direction of travel, so the gear backlash doesn't mix them up;
#   4. center = average of peak positions, weighted by how much each passes PRAG_PONDERI (center function, without enigma);
#   5. final approach also to the east: passes BACKLASH steps west of the center, then BACKLASH steps east; measures again;
#   6. if the signal at the end is weaker than at the start, it moves the antenna back to the start (the same way, with the approach to
#      the east) and reports this;
#   7. Upon success, it tells the kernel that the antenna is on the satellite, using its motor command (the previous one, if known, otherwise
#      calculated as in sec.cpp: the stored position linked to the satellite or the USALS angle from the location written in Tuner settings).
#      Without this, every step forgets the position, and upon exit, the program's tuning would send the motor command again, causing the
#      antenna to move away from the found location. When changing satellites, the command is sent anyway; to ensure the adjustment remains
#      afterwards, the position is saved (Yellow), as the text at the end states.
#
# Rules: only eTimer, no waiting in the main thread (the watchdog stops enigma2 after 60 s of silence); steps run
# through the same functions as keys (ComenziMotor: tone, voltage, timeout, double stop, reference tuning
# to location); signal is read only with the motor stopped, after reference tuning and after locking (the first
# reading after locking is discarded). Any command key, OK, Red, web page, standby, a recording, tuner handover, or
# any error stops the search (ComenziMotor calls oprit_de_om or dies).
#
# The module imports nothing from enigma: ComenziMotor gives it its object and the HdsMotorComenzi module (T,
# HdsGrade, satelitText), so that PC tests can set the clock and fake objects.
from Components import DishMath

PASI_MAX = 16
# extra steps on the return, so the last approach is to the east, like the measurements (gear backlash).
JOC = 3
MASURI_SCURT = 3
MASURI = 6
INTERVAL_MS = 250
# a slow reading (the driver holds the loop for a long time): between readings at least that many times its duration.
RARIRE = 4
BLOCARE_MAX_MS = 3000
ASTEAPTA_MS = 100
# how long we wait for the reference tuning after the step's time ceiling.
PAS_REZERVA_S = 6.0
# how long a measurement can wait for readings (very slow readings): then calculates with what it has.
MASURARE_MAX_S = 15.0
PRINS_PORNIRE = 0.75
PRINS_MARGINE = 0.5
TOLERANTA = {"snr": 0.2, "calitate": 1.0}


def N_(text):
	return text


# ------------------------------------------------------------------ calculation, without enigma (tests call it directly)

def prag(cel_mai_bun, scara):
	"""below it the signal is "low": peak edge (SNR: 3 dB below the best; quality: half)."""
	return cel_mai_bun - 3.0 if scara == "snr" else cel_mai_bun * 0.5


def pragPonderi(cel_mai_bun, scara):
	"""above it a point enters the center, with weight = how much it exceeds (SNR: 1.5 dB below the best; quality: 70 %)."""
	return cel_mai_bun - 1.5 if scara == "snr" else cel_mai_bun * 0.7


def centru(puncte, scara):
	"""Peak center position: points = [(x, value)], value None = no signal. Only the peak around the best point is taken
	(neighboring points, without gap, over pragPonderi), average of positions weighted by how much each passes
	threshold. A flat peak (quality in whole percentages) gives its middle. None if no point with signal."""
	bune = sorted((x, v) for x, v in puncte if v is not None)
	if not bune:
		return None
	maxim = max(v for _x, v in bune)
	# middle of the best (flat peak): index from which the peak extends.
	locuri = [i for i, (_x, v) in enumerate(bune) if v == maxim]
	i0 = locuri[len(locuri) // 2]
	p = pragPonderi(maxim, scara)
	st = dr = i0
	while st > 0 and bune[st - 1][1] > p and bune[st - 1][0] == bune[st][0] - 1:
		st -= 1
	while dr < len(bune) - 1 and bune[dr + 1][1] > p and bune[dr + 1][0] == bune[dr][0] + 1:
		dr += 1
	suma = ponderi = 0.0
	for x, v in bune[st:dr + 1]:
		w = v - p
		if w > 0:
			suma += x * w
			ponderi += w
	if ponderi <= 0:
		return float(bune[i0][0])
	return suma / ponderi


def esteMargine(valoare, prinse, cel_mai_bun, dincolo_de_varf, scara):
	"""peak edge: signal lost (locked in less than half of the readings) or, after the peak, below threshold."""
	if prinse < PRINS_MARGINE or valoare is None:
		return True
	return dincolo_de_varf and cel_mai_bun is not None and valoare < prag(cel_mai_bun, scara)


# ------------------------------------------------------------------ search

class ReglajFin(object):
	def __init__(self, comenzi, modul, stapan="ecran"):
		self.c = comenzi
		self.M = modul
		self.T = modul.T
		self.stapan = stapan or "ecran"
		# Keep the chosen mode for the entire sweep, even if settings change from the web.
		self.confirma = modul.SignalDetails.enabled("hds_motor_confirma_reglaj")
		self.activ = False
		self._t = None
		self._urmator = None
		self.x = 0
		self.scara = None
		self.m0 = None
		self.faza = ""
		self.x_inceput_est = 0
		# each phase stopped on a true edge (signal dropped or lost) or at PASI_MAX
		self.margine_vest = False
		self.margine_est = False
		self.puncte = []
		self.cel_mai_bun = None
		self.x_cel_mai_bun = None
		self.orbital = None
		self.cmd_pornire = None
		self._acorduri = 0
		self._termen = 0.0
		self._masurare = None
		# how long the last check that read the tuner status lasted: waits become rarer after it (slow driver).
		self._durata = 0.0

	# ---------------------------------------------------------------- own timer

	def _dupa(self, ms, functie):
		self._urmator = functie
		if self._t is None:
			self._t = self.T.cronometru(self._bate)
		self._t.start(max(1, int(ms)), True)

	def _bate(self):
		functie, self._urmator = self._urmator, None
		if not self.activ or functie is None:
			return
		try:
			functie()
		except Exception as e:
			self.T.jurnal("reglajul fin: exceptie %r" % (e,))
			self._sfarsit(_("Reglajul fin automat s-a oprit din cauza unei erori în receptor."), eroare=True)
			# a command could remain halfway (tone off, "sending" state): stop and reset state, as with any error.
			try:
				self.c._laEroare(None)
			except Exception:
				pass

	def _pauza(self, minim=ASTEAPTA_MS):
		"""pause until the next check: at least `minimum`, and RARE_FACTOR times how long the last tuner reading lasted."""
		return max(minim, int(self._durata * 1000 * RARIRE))

	def _cronometrat(self, functie):
		"""a check that can read the tuner status (ioctl), with its duration remembered."""
		inceput = self.T.acum()
		try:
			return functie()
		finally:
			self._durata = max(0.0, self.T.acum() - inceput)

	def _opresteCeasul(self):
		self._urmator = None
		if self._t is not None:
			self._t.stop()

	# ---------------------------------------------------------------- texts

	def _valoare(self, v):
		if v is None:
			return _("fără semnal")
		if self.scara == "snr":
			return "%s dB" % self.M.HdsGrade.numar(v, 1)
		return "%d %%" % int(round(v))

	def _sat(self):
		return self.M.satelitText(self.orbital)

	def _text(self, text):
		self.c._textReglaj(text)

	def _progres(self):
		"""phase step out of how many it can take at most, last measurement and the best one."""
		if self.faza == "vest":
			text = _("Reglaj fin, spre vest %(n)d/%(max)d: %(v)s (cel mai bun %(b)s). OK oprește.")
			n, maxim = -self.x, PASI_MAX
		else:
			text = _("Reglaj fin, spre est %(n)d/%(max)d: %(v)s (cel mai bun %(b)s). OK oprește.")
			n, maxim = self.x - self.x_inceput_est, PASI_MAX - self.x_inceput_est
		ultim = self.puncte[-1][1] if self.puncte else self.m0
		self._text(text % {"n": n, "max": maxim, "v": self._valoare(ultim), "b": self._valoare(self.cel_mai_bun)})

	# ---------------------------------------------------------------- boot

	def porneste(self):
		"""called by ComenziMotor with tuner taken, reference tune started and core free"""
		c = self.c
		self.activ = True
		self.orbital = int(c.referinta["orbital_position"])
		# the core's motor command for this satellite, while it still knows it (the first step forgets it): upon success we give it back.
		sec = self.T.controlSec()
		try:
			if int(sec.hdsKnownRotorPosition(c.slot)) == self.orbital and int(sec.hdsKnownRotorCmd(c.slot)) != -1:
				self.cmd_pornire = int(sec.hdsKnownRotorCmd(c.slot))
		except Exception:
			pass
		if self.cmd_pornire is None:
			try:
				if int(sec.hdsRotorToOrbital(c.slot)) == self.orbital and int(sec.hdsRotorCmd(c.slot)) != -1:
					self.cmd_pornire = int(sec.hdsRotorCmd(c.slot))
			except Exception:
				pass
		self.T.jurnal("reglajul fin porneste pe %s (comanda nucleului %s)" % (self.orbital,
			"%04x" % (self.cmd_pornire & 0xFFFF) if self.cmd_pornire is not None else "nestiuta"))
		self._text(_("Reglaj fin pe %s: măsor semnalul, apoi caut cu pași mici spre vest și spre est (1-5 minute). OK oprește.") % self._sat())
		self._masoara(MASURI, self._dupaPornire)

	def _dupaPornire(self, r):
		if not r["citit"]:
			self._sfarsit(_("Semnalul nu se poate citi pe acest tuner."), eroare=True)
			return
		if r["prinse"] < PRINS_PORNIRE:
			self._sfarsit(_("Pe %s nu e semnal stabil. Adu întâi antena pe satelit (Mergi la satelit sau pași), apoi pornește din nou reglajul fin.") % self._sat(), eroare=True)
			return
		if r["valoare"] is None or (self.scara == "calitate" and r["valoare"] <= 0):
			# without quality, it does not search by power (AGC): power can increase even when the antenna moves away from the satellite.
			self._sfarsit(_("Tunerul nu dă calitatea semnalului, deci reglajul fin automat nu are după ce se ghida."), eroare=True)
			return
		self.m0 = r["valoare"]
		self.cel_mai_bun, self.x_cel_mai_bun = self.m0, 0
		self.faza = "vest"
		self._progres()
		self._pas(False, 1, self._dupaPasVest)

	# ---------------------------------------------------------------- west phase: west edge, with short measurements

	def _dupaPasVest(self):
		self._masoara(MASURI_SCURT, self._dupaMasuraVest)

	def _dupaMasuraVest(self, r):
		if not r["citit"]:
			self._inapoiSiOpreste(_("Semnalul nu s-a mai putut citi; am dus antena înapoi la pornire și am oprit reglajul fin."))
			return
		v = r["valoare"]
		self.puncte.append((self.x, v))
		if v is not None and r["prinse"] >= PRINS_MARGINE and v > self.cel_mai_bun:
			self.cel_mai_bun, self.x_cel_mai_bun = v, self.x
		self._progres()
		dincolo = self.x < self.x_cel_mai_bun
		self.margine_vest = esteMargine(v, r["prinse"], self.cel_mai_bun, dincolo, self.scara)
		if self.margine_vest or self.x <= -PASI_MAX:
			self._incepeEst()
			return
		self._pas(False, 1, self._dupaPasVest)

	# ---------------------------------------------------------------- east phase: center points, all towards east

	def _incepeEst(self):
		self.faza = "est"
		self.x_inceput_est = self.x
		self.puncte = []
		self.cel_mai_bun, self.x_cel_mai_bun = None, None
		self._pas(True, 1, self._dupaPasEst)

	def _dupaPasEst(self):
		self._masoara(MASURI, self._dupaMasuraEst)

	def _dupaMasuraEst(self, r):
		if not r["citit"]:
			self._inapoiSiOpreste(_("Semnalul nu s-a mai putut citi; am dus antena înapoi la pornire și am oprit reglajul fin."))
			return
		v = r["valoare"] if r["prinse"] >= PRINS_MARGINE else None
		self.puncte.append((self.x, v))
		if v is not None and (self.cel_mai_bun is None or v > self.cel_mai_bun):
			self.cel_mai_bun, self.x_cel_mai_bun = v, self.x
		self._progres()
		# the east edge counts only after signal has been seen in this phase (at the beginning the antenna may still be in the west
		# gap).
		if self.cel_mai_bun is not None and esteMargine(v, r["prinse"], self.cel_mai_bun, self.x > self.x_cel_mai_bun, self.scara):
			self.margine_est = True
			self._gataCautarea()
			return
		if self.x >= PASI_MAX:
			self._gataCautarea()
			return
		self._pas(True, 1, self._dupaPasEst)

	def _plat(self):
		"""quality the same in all points with signal (tuners that show 100% as it locks, forum 829)."""
		bune = [b for _x, b in self.puncte if b is not None]
		return self.scara == "calitate" and len(bune) >= 2 and min(bune) == max(bune)

	def _gataCautarea(self):
		xc = centru(self.puncte, self.scara)
		if xc is None:
			self._inapoiSiOpreste(_("Semnalul s-a pierdut în timpul căutării; am dus antena înapoi la pornire."))
			return
		if self._plat() and not (self.margine_vest and self.margine_est):
			# quality is the same everywhere, and the signal zone goes beyond the search end: its middle is not seen, so the
			# antenna does not move to an imaginary middle; it returns to the start, without the store prompt.
			self.T.jurnal("reglajul fin: calitatea %r peste tot, zona mai lata decat cautarea (vest %s, est %s)" % (
				self.cel_mai_bun, self.margine_vest, self.margine_est))
			self._text(_("Reglaj fin: duc antena înapoi la pornire."))
			text = _("Reglaj fin: tunerul arată %s în toată zona căutată, deci nu se vede unde e mijlocul ei; antena e din nou la pornire.") % self._valoare(self.cel_mai_bun)
			self._mergiLa(0, lambda: self._masoara(MASURI, lambda r: self._dupaInapoi(r, text)))
			return
		tinta = int(round(xc))
		self.T.jurnal("reglajul fin: centrul la %.2f pasi de pornire, puncte %r" % (xc, self.puncte))
		self._text(_("Reglaj fin: duc antena pe locul cel mai bun."))
		self._mergiLa(tinta, lambda: self._masoara(MASURI, self._dupaMasuraFinala))

	def _dupaMasuraFinala(self, r):
		if not r["citit"]:
			self._inapoiSiOpreste(_("Semnalul nu s-a mai putut citi; am dus antena înapoi la pornire și am oprit reglajul fin."))
			return
		v = r["valoare"] if r["prinse"] >= PRINS_PORNIRE else None
		toleranta = TOLERANTA[self.scara]
		if v is None or v < self.m0 - toleranta or (self.confirma and v <= self.m0 + toleranta):
			self.T.jurnal("reglajul fin: la capat %r, la pornire %r; inapoi la pornire" % (v, self.m0))
			self._text(_("Reglaj fin: duc antena înapoi la pornire."))
			self._mergiLa(0, lambda: self._masoara(MASURI, self._dupaInapoi))
			return
		self._reusita(v)

	def _dupaInapoi(self, r, text_bun=None):
		v = r["valoare"] if r["citit"] and r["prinse"] >= PRINS_PORNIRE else None
		if v is not None and v >= self.m0 - TOLERANTA[self.scara]:
			self._pastreazaInNucleu()
			self._sfarsit(text_bun or _("Reglaj fin: nu am găsit un loc mai bun; antena e din nou la pornire (%s).") % self._valoare(v))
		else:
			self._sfarsit(_("Reglaj fin: antena s-a întors la pornire, dar semnalul e mai slab (%(acum)s, înainte %(inainte)s). Folosește Mergi la satelit.") % {
				"acum": self._valoare(v), "inainte": self._valoare(self.m0)}, eroare=True)

	def _reusita(self, v):
		pastrat = self._pastreazaInNucleu()
		mutata = True
		if not self.confirma and self._plat():
			text = _("Reglaj fin gata: tunerul arată %s în toată zona cu semnal, deci am dus antena în mijlocul ei.") % self._valoare(v)
		elif v <= self.m0 + TOLERANTA[self.scara]:
			mutata = False
			text = _("Reglaj fin gata: antena era deja pe locul cel mai bun (%s).") % self._valoare(v)
		else:
			# without the satellite name (it is on the signal row): the text and the keep advice fit on two lines.
			text = _("Reglaj fin gata: de la %(inainte)s la %(acum)s.") % {
				"inainte": self._valoare(self.m0), "acum": self._valoare(v)}
		numar = self._pozitieLegata() if pastrat and mutata else None
		if pastrat:
			text_ramane = text + " " + _("Rămâne așa până schimbi satelitul.")
			sfat = self._sfatPastrare()
			if sfat:
				text_ramane += " " + sfat
		else:
			text_ramane = text + " " + _("La ieșire receptorul trimite din nou comanda motorului; ca să rămână, memorează poziția (Galben).")
		if numar is None:
			self._sfarsit(text_ramane)
			return
		if self.confirma:
			self._sfarsit(text)
			self.c.propuneReglaj(numar, self.stapan)
			return
		# Default mode stores the linked position as soon as the sweep finishes.
		self._sfarsit(text + " " + _("Memorez poziția %d în motor, ca să rămână și după ce schimbi satelitul.") % numar)
		try:
			ok, _motiv = self.c._memoreazaDupaReglaj(numar, self.stapan, text_reglaj=text)
		except Exception as e:
			self.T.jurnal("reglajul fin: memorarea pozitiei %d: %r" % (numar, e))
			ok = False
		if not ok:
			self.c._textReglaj(text_ramane)

	def _pozitieLegata(self):
		"""number of the stored position to which Tuner settings links the satellite (advanced mode, LNB with DiSEqC 1.2, without USALS),
		otherwise None."""
		try:
			nim = self.T._nims()[self.c.slot]
			if nim.configMode.value == "advanced":
				sat = nim.advanced.sat[self.orbital]
				numar = int(sat.lnb.value)
				if numar and nim.advanced.lnb[numar].diseqcMode.value == "1_2" and not sat.usals.value:
					return int(sat.rotorposition.value)
		except Exception:
			pass
		return None

	def _sfatPastrare(self):
		"""how the adjustment remains even after a satellite change: stored position linked to the satellite (Store position here,
		its number) or, in advanced mode with USALS, Keep position here; otherwise nothing."""
		numar = self._pozitieLegata()
		if numar is not None:
			return _("Ca să rămână și după: Galben, Memorează aici poziția, numărul %d.") % numar
		try:
			_o, _n, motiv = self.c.pastrarePropusa()
			if not motiv:
				return _("Ca să rămână și după: Galben, Păstrează aici poziția.")
		except Exception:
			pass
		return ""

	# ---------------------------------------------------------------- kernel detects that the antenna is on the satellite

	def _comandaCalculata(self):
		"""motor command that the core sends for the satellite (sec.cpp:589-641): stored position from Tuner settings (without USALS),
		otherwise the USALS angle from the location written there; None if it cannot be calculated."""
		numar = self._pozitieLegata()
		if numar is not None:
			return numar
		loc = self.T.coordonateUsalsNumere(self.c.slot)
		if loc is None:
			return None
		try:
			return DishMath.gotoAngleValue(DishMath.orbitalToDegrees(self.orbital), loc[0], loc[1])
		except Exception:
			return None

	def _pastreazaInNucleu(self):
		cmd = self.cmd_pornire if self.cmd_pornire is not None else self._comandaCalculata()
		sec = self.T.controlSec()
		pune = getattr(sec, "hdsRestoreRotorPosition", None) if sec is not None else None
		if cmd is None or pune is None:
			self.T.jurnal("reglajul fin: pozitia nu se poate da nucleului (comanda %r)" % (cmd,))
			return False
		try:
			ok = bool(pune(self.c.slot, self.orbital, int(cmd)))
		except Exception as e:
			self.T.jurnal("reglajul fin: hdsRestoreRotorPosition %r" % (e,))
			return False
		if ok:
			self.c.pozitie_stiuta = self.orbital
		return ok

	# ---------------------------------------------------------------- steps

	def _pas(self, est, pasi, apoi):
		"""DiSEqC steps in a command, via ComenziMotor; then() after stop and reference tuning back in place"""
		c = self.c
		self._acorduri = c._acorduri_reusite
		self._termen = self.T.acum() + c._plafonPas(pasi) + PAS_REZERVA_S
		self.x += pasi if est else -pasi
		c._pasReglaj(bool(est), pasi, self.stapan)
		self._dupa(ASTEAPTA_MS, lambda: self._asteaptaPas(apoi))

	def _asteaptaPas(self, apoi):
		c = self.c
		if c.tuner is None:
			self._sfarsit(_("Reglajul fin automat s-a oprit."))
			return
		# cheap checks first; _coreWorking reads the tuner status only in 1.5 s after a tuning.
		gata = (c.stare == "gata" and c.miscare is None and c._acorduri_reusite > self._acorduri and
			not self._cronometrat(c._nucleulLucreaza))
		if gata:
			apoi()
			return
		if self.T.acum() > self._termen:
			self.T.jurnal("reglajul fin: acordul de referinta nu a venit dupa pas (stare %s)" % c.stare)
			self._sfarsit(_("Tunerul nu a putut fi pregătit după un pas, deci reglajul fin s-a oprit."), eroare=True)
			return
		self._dupa(self._pauza(), lambda: self._asteaptaPas(apoi))

	def _mergiLa(self, tinta, apoi):
		"""antenna at position `tinta` (steps from start), with last approach to the east: more JOC steps to the west, then
		JOC to the east"""
		d = tinta - self.x
		if d > 0:
			self._pas(True, d, apoi)
		elif d < 0:
			self._pas(False, -d + JOC, lambda: self._pas(True, JOC, apoi))
		else:
			apoi()

	def _inapoiSiOpreste(self, text):
		self._text(_("Reglaj fin: duc antena înapoi la pornire."))
		self._mergiLa(0, lambda: self._sfarsit(text, eroare=True))

	# ---------------------------------------------------------------- measurement

	def _masoara(self, n, apoi):
		"""n reference signal readings, with motor stopped, after lock (or after BLOCARE_MAX_MS without lock);
		then(result) with {"read", "caught" (0..1), "value" (average, None without signal)}"""
		self._masurare = {"n": n, "apoi": apoi, "citiri": [], "inceput": self.T.acum(), "aruncat": False,
			"citit": True}
		self._asteaptaBlocarea()

	def _asteaptaBlocarea(self):
		c, m = self.c, self._masurare
		if c.tuner is None:
			self._sfarsit(_("Reglajul fin automat s-a oprit."))
			return
		if c.stare != "gata" or c.miscare is not None or self._cronometrat(c._nucleulLucreaza):
			self._dupa(self._pauza(), self._asteaptaBlocarea)
			return
		stare = self._cronometrat(c.tuner.stareAcord)
		if stare == "TUNING" and (self.T.acum() - m["inceput"]) * 1000 < BLOCARE_MAX_MS:
			self._dupa(self._pauza(), self._asteaptaBlocarea)
			return
		self._dupa(self._pauza(1), self._citeste)

	def _citeste(self):
		c, m = self.c, self._masurare
		if c.tuner is None:
			self._sfarsit(_("Reglajul fin automat s-a oprit."))
			return
		semnal, self._durata = c.tuner.semnalProaspat()
		pauza = self._pauza(INTERVAL_MS)
		if not semnal.get("citit"):
			m["citit"] = False
			self._gataMasurarea()
			return
		if semnal.get("prins") and not m["aruncat"]:
			# the first reading after locking can still be of the tuning just caught.
			m["aruncat"] = True
		else:
			m["citiri"].append(semnal)
		if len(m["citiri"]) >= m["n"] or self.T.acum() - m["inceput"] > MASURARE_MAX_S:
			self._gataMasurarea()
			return
		self._dupa(pauza, self._citeste)

	def _gataMasurarea(self):
		m, self._masurare = self._masurare, None
		citiri = m["citiri"]
		rez = {"citit": m["citit"] and bool(citiri), "prinse": 0.0, "valoare": None}
		if rez["citit"]:
			prinse = [s for s in citiri if s.get("prins")]
			rez["prinse"] = float(len(prinse)) / len(citiri)
			if self.scara is None and prinse:
				# scale is chosen once, at startup: SNR in dB if the tuner provides it at each locked reading (finer
				# than whole quality percentages), otherwise quality.
				self.scara = "snr" if all(s.get("snr_db") is not None for s in prinse) else "calitate"
			cheie = "snr_db" if self.scara == "snr" else "calitate"
			valori = [float(s[cheie]) for s in prinse if s.get(cheie) is not None]
			if valori:
				rez["valoare"] = sum(valori) / len(valori)
		m["apoi"](rez)

	# ---------------------------------------------------------------- end

	def _sfarsit(self, text, eroare=False):
		self._opresteCeasul()
		self._masurare = None
		if not self.activ:
			return
		self.activ = False
		self.T.jurnal("reglajul fin s-a terminat: %s" % text)
		self._text(text)
		self.c._reglajTerminat(eroare)

	def oprit_de_om(self):
		"""a key, OK, Red, or web stop: the search stops where the antenna is."""
		if not self.activ:
			return
		if self.x == 0:
			text = _("Reglajul fin automat s-a oprit; antena e la pornire.")
		elif self.x > 0:
			text = _("Reglajul fin automat s-a oprit; antena e mutată spre est față de pornire (pași: %d).") % self.x
		else:
			text = _("Reglajul fin automat s-a oprit; antena e mutată spre vest față de pornire (pași: %d).") % -self.x
		self._sfarsit(text)

	def moare(self):
		"""tuner rolls back, standby, yielding, error: no command from here, stop is sent by ComenziMotor"""
		if self.activ:
			self._sfarsit(_("Reglajul fin automat s-a oprit."))
