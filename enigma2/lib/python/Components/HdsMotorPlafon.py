# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMotorPlafon.py - how long the kernel waits for the signal after a motor command when it doesn't know where the antenna is starting from.
#
# Why (first startup after 0.3.0 flash): antenna position is not restored after flash (Components/
# HdsMotorPozitie.py), so at the first tune the kernel doesn't know the departure (curRotorPos = -1). In the usual motor branch
# (lib/dvb/sec.cpp:855-910) the maximum time remains then config.sec.motor_running_timeout = 360 s (NimManager.py:1103), and the loop
# waits for the signal until then: the screen stayed ~6 minutes on rotation, without signal. With the departure known the kernel
# calculates the time by itself (0,5 degrees per second, sec.cpp:857-866) and the parameter doesn't matter.
#
# What it does: puts in the kernel (eDVBSatelliteEquipmentControl.setParam(MOTOR_RUNNING_TIMEOUT)) a calculated ceiling:
#   - arc: motor degrees (USALS hour angle, Components/HdsMotorViteza.unghiMotor) from the furthest edge of the visible
#     arc (elevation ELEVATIE_MIN) to the target, for the worst target in the tuner list. The parameter is one for
#     all tuners and all targets (target is found only in sec.cpp, at tuning), so the longest possible path is
#     taken; without visible satellites in the list, the whole visible arc;
#   - speed: the smallest of the two directions of the model learned from actual motor moves
#     (Components/HdsMotorViteza.Calibration); until the first measured move, the model gives its assumption (1,2 degrees
#     per second), which acts as a prudent value;
#   - ceiling = t0 (startup and signal confirmation, from the same model) + MARGIN * arc / speed + REZERVA_S, rounded up,
#     between PLAFON_MIN_S and the value in settings. A too short wait costs little: the motor finishes its path anyway (6E
#     command is a path to an angle), and Components/HdsMotorPozitie.py sends the command once again when the move
#     finished without signal. The branch with
# current measurement (sec.cpp:841) uses the same parameter at EVERY move, even with the departure known: that is why the
# ceiling covers the entire possible path, not an ordinary move.
#
# The man's setting: the ceiling is set only as long as config.sec.motor_running_timeout has the default value (360). If the man changed
# it, his value remains in the kernel (it is set by the notifier from NimManager.py:1104) and nothing is touched here. Without the
# location coordinates (antenna location not established, Components/HdsLocul.py) the arc cannot be calculated: the value from settings
# remains.
#
# When it is calculated: at startup, before the first zap (HdsMotorPozitie.restore) and from the 2 s beat of the same module;
# the calculation is redone only when the fingerprint changes (motors with tuners, coordinates, speed model), so also
# after each learned move and after changing the location. At import nothing from enigma is touched.
#
# Motor on 18 V (lib/dvb/hdsrotire.h): on tuners that do not measure motor current, sec.cpp rotates the motor on 18 V
# and, towards a target on 13 V, keeps 18 V for the duration of the estimated move. Also from here (same beat, same fingerprint)
# the kernel receives the learned speed of each motor on the two directions (hdsSetRotorModel) and the edges of the visible
# arc in motor angles (hdsSetRotorArc, for unknown departure), regardless of the maximum time setting.
#
# Signal test before command (lib/dvb/hdsrotire.h): with unknown departure and target on 13 V, the kernel first tries the target
# transponder with the antenna in place and, if it catches it, it doesn't send the command. A lock on the same transponder
# of another satellite would leave the antenna there with the wrong believed position, that is why the test is done only on a
# transponder without a twin on another motor satellite. The list of motor satellite transponders (satellites.xml, without satellites
# below the horizon when the location is known) is also put from here (hdsSetRotorTransponders), from the same beat, only when the motor
# satellites, the location or the list read by NimManager changes. Without the list the kernel does not perform the test.
import math

from Components import DishMath
from Components import HdsMotorTuner as T
from Components import HdsMotorViteza as V

# edge of the visible arc: satellite at the horizon (observed elevation, with refraction, as in DishMath)
ELEVATIE_MIN = 0.0
# how much to add over the travel at learned speed (measured on real moves, in the slowest direction)
MARJA = 1.1
REZERVA_S = 3.0
PLAFON_MIN_S = 30
# default config.sec.motor_running_timeout (NimManager.py:1103), when the setting cannot be read
IMPLICIT_S = 360


def jurnal(text):
	print("[HdsMotorPlafon] %s" % text)


# ------------------------------------------------------------------ geometry

def _elevatie(sat_grade, lat, lon):
	try:
		return DishMath.elevation(sat_grade % 360.0, float(lat), float(lon) % 360.0)
	except (ValueError, ZeroDivisionError, TypeError):
		return -99.0


def vizibil(sat_grade, lat, lon):
	"""True if the satellite at `sat_grade` (east positive) is above the horizon from the location (lat, lon)"""
	return _elevatie(sat_grade, lat, lon) >= ELEVATIE_MIN


def margini(lat, lon):
	"""(motor angle at the west edge, at the east edge) of the visible arc from the location (lat north positive, lon east
	positive), in motor degrees, east positive; None if no satellite is visible from this location"""
	if not vizibil(lon, lat, lon):
		return None
	unghiuri = []
	for semn in (-1.0, 1.0):
		jos, sus = 0.0, 90.0
		for _i in range(40):
			mijloc = (jos + sus) / 2.0
			if vizibil(lon + semn * mijloc, lat, lon):
				jos = mijloc
			else:
				sus = mijloc
		unghi = V.unghiMotor(lon + semn * jos, lat, lon)
		if unghi is None:
			return None
		unghiuri.append(unghi)
	return min(unghiuri), max(unghiuri)


def arcMaxim(lat, lon, tinte):
	"""motor degrees of the longest possible path when departure is unknown: from the furthest edge of the visible
	arc to the target, for the worst of `tinte` (degrees, east positive) located above the horizon; without any
	visible target, the whole arc. None if the location sees no satellite."""
	m = margini(lat, lon)
	if m is None:
		return None
	vest, est = m
	cel_mai_lung = None
	for tinta in tinte:
		if not vizibil(tinta, lat, lon):
			continue
		unghi = V.unghiMotor(tinta, lat, lon)
		if unghi is None:
			continue
		drum = max(unghi - vest, est - unghi)
		if cel_mai_lung is None or drum > cel_mai_lung:
			cel_mai_lung = drum
	return cel_mai_lung if cel_mai_lung is not None else est - vest


def secunde(arc, viteza, t0):
	"""ceiling in whole seconds (upwards) for path `arc` (motor degrees) at `viteza` (degrees per second)"""
	viteza = max(V.VITEZA_MIN, float(viteza))
	return int(math.ceil(max(0.0, t0) + MARJA * max(0.0, arc) / viteza + REZERVA_S))


def plafonSlot(slot):
	"""{"seconds", "arc", "speed", "t0", "learned"} for the motor tuner `slot`, or None when the location is unknown"""
	loc = T.coordonateUsalsNumere(slot)
	if loc is None:
		return None
	tinte = [DishMath.orbitalToDegrees(orbital) for orbital, _nume in T.sateliti(slot)]
	arc = arcMaxim(loc[0], loc[1], tinte)
	if arc is None:
		return None
	model = V.calibrare().model(slot)
	viteza = min(model["viteza"]["est"], model["viteza"]["vest"])
	masurate = model["masurate"]["est"] + model["masurate"]["vest"]
	return {"secunde": secunde(arc, viteza, model["t0"]), "arc": arc, "viteza": viteza, "t0": model["t0"],
		"invatata": masurate > 0}


def calculeaza():
	"""(seconds, {slot: details}) with the largest ceiling among motor tuners, or (None, {}) when not possible"""
	detalii = {}
	for slot, _nume in T.tunereCuMotor():
		try:
			d = plafonSlot(slot)
		except Exception as e:
			jurnal("plafonul tunerului %s nu se poate calcula: %r" % (T.numeTuner(slot), e))
			d = None
		if d is not None:
			detalii[slot] = d
	if not detalii:
		return None, {}
	return max(d["secunde"] for d in detalii.values()), detalii


# ------------------------------------------------------------------ putting into kernel

def _clasaSec():
	try:
		from enigma import eDVBSatelliteEquipmentControl
	except Exception:
		return None
	if not hasattr(eDVBSatelliteEquipmentControl, "setParam") or \
			not hasattr(eDVBSatelliteEquipmentControl, "MOTOR_RUNNING_TIMEOUT"):
		return None
	return eDVBSatelliteEquipmentControl


def setareOm():
	"""(value, default value) from config.sec.motor_running_timeout, or None when it cannot be read"""
	try:
		from Components.config import config
		element = config.sec.motor_running_timeout
		return int(element.value), int(getattr(element, "default", IMPLICIT_S))
	except Exception:
		return None


class Plafon(object):
	def __init__(self):
		self.amprenta = None
		self.calculat = None
		self.detalii = {}
		# what we put in the kernel (seconds), None = nothing
		self.aplicat = None
		self._lasat_omului = None

	def _amprenta(self):
		parti = []
		for slot, _orbitali, loc in _intrariMotor():
			model = V.calibrare().model(slot)
			parti.append((slot, loc, round(model["t0"], 2),
				round(model["viteza"]["est"], 3), round(model["viteza"]["vest"], 3)))
		return tuple(parti)

	def aplica(self):
		"""sets the ceiling in the core (or leaves the user's value); returns the seconds set by us, or None"""
		clasa = _clasaSec()
		setare = setareOm()
		if clasa is None or setare is None:
			return None
		valoare, implicita = setare
		if valoare != implicita:
			if self._lasat_omului != valoare:
				self._lasat_omului = valoare
				jurnal("timpul maxim al motorului e ales in setari (%d s); plafonul calculat nu se foloseste" % valoare)
			# user's value is already in the core: the notifier in NimManager.py:1104 set it upon change
			self.aplicat = None
			return None
		self._lasat_omului = None
		amprenta = self._amprenta()
		if amprenta != self.amprenta:
			self.amprenta = amprenta
			self.calculat, self.detalii = calculeaza()
		if self.calculat is None:
			if self.aplicat is not None:
				clasa.setParam(clasa.MOTOR_RUNNING_TIMEOUT, valoare)
				jurnal("locul antenei nu se mai stie; timpul maxim al motorului revine la %d s" % valoare)
			self.aplicat = None
			return None
		bun = max(PLAFON_MIN_S, min(valoare, self.calculat))
		# at every heartbeat: an assignment in the core; the setting notifier might have overwritten it in the meantime
		clasa.setParam(clasa.MOTOR_RUNNING_TIMEOUT, bun)
		if bun != self.aplicat:
			self.aplicat = bun
			for slot, d in sorted(self.detalii.items()):
				jurnal("tunerul %s: cel mai lung drum posibil %.1f grade de motor, viteza %.2f grade/s (%s), t0 %.1f s"
					% (T.numeTuner(slot), d["arc"], d["viteza"], "invatata" if d["invatata"] else "presupusa", d["t0"]))
			jurnal("timpul maxim al motorului cand plecarea antenei nu se stie: %d s (in loc de %d s)" % (bun, valoare))
		return bun


_unic = None
_ultima_eroare = [None]


def plafon():
	global _unic
	if _unic is None:
		_unic = Plafon()
	return _unic


# ------------------------------------------------------------------ motor model in kernel

_margini_cache = {}


def _marginiLoc(lat, lon):
	cheie = (round(float(lat), 4), round(float(lon), 4))
	if cheie not in _margini_cache:
		_margini_cache[cheie] = margini(lat, lon)
	return _margini_cache[cheie]


def _secCuModel():
	"""the core, if it knows the motor model (lib/dvb/hdsrotire.h); otherwise None (old image)"""
	sec = T.controlSec()
	if sec is None or not hasattr(sec, "hdsSetRotorModel") or not hasattr(sec, "hdsSetRotorArc"):
		return None
	return sec


def valoriModel():
	"""[(slot, speed east, speed west (thousandths of a motor degree per second), west edge, east edge
	(tenths of a motor degree; 0, 0 = location unknown))] for motor tuners"""
	valori = []
	for slot, _orbitali, loc in _intrariMotor():
		model = V.calibrare().model(slot)
		m = _marginiLoc(loc[0], loc[1]) if loc is not None else None
		arc = (int(round(m[0] * 10)), int(round(m[1] * 10))) if m is not None else (0, 0)
		valori.append((slot, int(round(model["viteza"]["est"] * 1000)), int(round(model["viteza"]["vest"] * 1000)),
			arc[0], arc[1]))
	return tuple(valori)


class ModelNucleu(object):
	"""sets the motor model in the core only when it changes (footprint = set values)"""

	def __init__(self):
		self.amprenta = None

	def aplica(self):
		sec = _secCuModel()
		if sec is None:
			return None
		valori = valoriModel()
		if valori == self.amprenta:
			return valori
		for slot, est, vest, arc_vest, arc_est in valori:
			sec.hdsSetRotorModel(slot, est, vest)
			sec.hdsSetRotorArc(slot, arc_vest, arc_est)
			jurnal("tunerul %s: nucleul roteste motorul pe 18 V cu viteza %.2f grade/s spre est, %.2f spre vest, arcul %s"
				% (T.numeTuner(slot), est / 1000.0, vest / 1000.0,
				"%.1f..%.1f" % (arc_vest / 10.0, arc_est / 10.0) if arc_vest < arc_est else "nestiut"))
		self.amprenta = valori
		return valori


_model_nucleu = None
_ultima_eroare_model = [None]


def modelNucleu():
	global _model_nucleu
	if _model_nucleu is None:
		_model_nucleu = ModelNucleu()
	return _model_nucleu


def aplicaModelul():
	"""motor model in the core (do not throw; the same error is written only once)"""
	try:
		rezultat = modelNucleu().aplica()
		_ultima_eroare_model[0] = None
		return rezultat
	except Exception as e:
		if repr(e) != _ultima_eroare_model[0]:
			_ultima_eroare_model[0] = repr(e)
			jurnal("modelul motorului nu a putut fi pus in nucleu: %r" % (e,))
		return None


# ------------------------------------------------------------------ motor transponders in kernel

def _nimmanager():
	try:
		from Components.NimManager import nimmanager
	except Exception:
		return None
	return nimmanager


def transpondereMotor(slot):
	"""[(orbital, polarization, frequency kHz, symbol rate/s)] of the motor satellites on `slot`, from satellites.xml
	as held by NimManager, excluding satellites below the horizon when the location is known"""
	nm = _nimmanager()
	if nm is None:
		return []
	loc = T.coordonateUsalsNumere(slot)
	lista = []
	for orbital, _nume in T.sateliti(slot):
		if loc is not None and not vizibil(DishMath.orbitalToDegrees(orbital), loc[0], loc[1]):
			continue
		try:
			tps = nm.getTransponders(orbital) or []
		except Exception:
			continue
		for x in tps:
			try:
				if x[0] != 0:
					continue
				frecventa, rata, polarizare = int(x[1]), int(x[2]), int(x[3])
			except (IndexError, TypeError, ValueError):
				continue
			if frecventa > 0 and rata > 0 and 0 <= polarizare <= 3:
				lista.append((int(orbital), polarizare, frecventa, rata))
	return lista


def textTranspondere(lista):
	"""list as text for hdsSetRotorTransponders: "orbital polarization frequency rate" separated by ';'"""
	return ";".join("%d %d %d %d" % x for x in lista)


def _amprentaTranspondere():
	"""what changes the list: motor tuners, satellites and the location of each, the list read by NimManager (different object upon
	re-reading satellites.xml)"""
	nm = _nimmanager()
	parti = [id(getattr(nm, "transponders", None)) if nm is not None else None]
	parti.extend(_intrariMotor())
	return tuple(parti)


# ------------------------------------------------------------------ footprint entries, kept between reconfigurations (PRF0212C)
# On .129 (main thread profile at rest) the 2 s beat of the motor position made the three footprints above from tuner
# settings every time: motor satellite list (NimManager.getRotorSatListForNim, which reads the LNB of each satellite from
# satellites.xml in advanced mode), tuners with motor and antenna location, i.e., ~60 % of the beat time. They change
# only when the kernel receives other settings: SecConfigure.update (after saving tuner settings, antenna location,
# LNB) announces reconfigured() through Components/HdsMotorPozitie, and satellites.xml reread gives another object
# NimManager.transponders. Key: generation of reconfigurations, that object and whether the location is established or not.
_generatie = [0]
_intrari = [None, ()]   # (key, entries)


def reconfigurat():
	"""from SecConfigure.update (Components/HdsMotorPozitie.inainteDeReconfigurare / dupaReconfigurare): tuner settings
	in the kernel have changed, footprint entries are made again at the next beat"""
	_generatie[0] += 1


def _intrariMotor():
	"""((slot, (motor satellite orbitals), (latitude, longitude) or None), ...) for motor tuners"""
	nm = _nimmanager()
	cheie = (_generatie[0], id(getattr(nm, "transponders", None)) if nm is not None else None, T._locStabilit())
	if _intrari[0] != cheie:
		_intrari[1] = tuple((slot, tuple(o for o, _n in T.sateliti(slot)), T.coordonateUsalsNumere(slot))
			for slot, _nume in T.tunereCuMotor())
		_intrari[0] = cheie
	return _intrari[1]


class TranspondereNucleu(object):
	"""sets the motor satellite transponders in the core only when the footprint changes"""

	def __init__(self):
		self.amprenta = None

	def aplica(self):
		sec = T.controlSec()
		if sec is None or not hasattr(sec, "hdsSetRotorTransponders"):
			return None
		amprenta = _amprentaTranspondere()
		if amprenta == self.amprenta:
			return False
		puse = {}
		for slot, _nume in T.tunereCuMotor():
			lista = transpondereMotor(slot)
			sec.hdsSetRotorTransponders(slot, textTranspondere(lista))
			puse[slot] = len(lista)
			jurnal("tunerul %s: %d transpondere ale satelitilor motorului in nucleu (paza probei de semnal dinaintea "
				"comenzii)" % (T.numeTuner(slot), len(lista)))
		self.amprenta = amprenta
		return puse


_transpondere_nucleu = None
_ultima_eroare_tp = [None]


def transpondereNucleu():
	global _transpondere_nucleu
	if _transpondere_nucleu is None:
		_transpondere_nucleu = TranspondereNucleu()
	return _transpondere_nucleu


def aplicaTranspondere():
	"""motor transponders in the core (do not throw; the same error is written only once)"""
	try:
		rezultat = transpondereNucleu().aplica()
		_ultima_eroare_tp[0] = None
		return rezultat
	except Exception as e:
		if repr(e) != _ultima_eroare_tp[0]:
			_ultima_eroare_tp[0] = repr(e)
			jurnal("transponderele motorului nu au putut fi puse in nucleu: %r" % (e,))
		return None


def aplica():
	"""called by Components/HdsMotorPozitie.py (playback and 2s heartbeat); do not throw, and the same error is written
	to the log only once (not at every heartbeat). Also sets the motor model and its transponders in the core."""
	aplicaModelul()
	aplicaTranspondere()
	try:
		rezultat = plafon().aplica()
		_ultima_eroare[0] = None
		return rezultat
	except Exception as e:
		if repr(e) != _ultima_eroare[0]:
			_ultima_eroare[0] = repr(e)
			jurnal("plafonul nu a putut fi pus: %r" % (e,))
		return None
