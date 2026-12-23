# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMotorViteza.py - how much the motor actually rotates and how long it takes, learned from its movements.
#
# Why: the rotation drawing reached about halfway when the antenna had arrived, it said there was about as much left, then it jumped to the end, and
# it learned nothing from the movements made. The causes, from the code:
#   - the screen assumed 0.5 degrees per second, i.e., the kernel ceiling (sec.cpp:864: "a very slow motor", so the
#     kernel doesn't give up too early), not the speed of a standard motor (~1-2 degrees per second);
#   - degrees were the difference in orbital positions; however, the motor rotates by the USALS hour angle (from the location's
#     latitude and longitude), which is larger (13.0E from a location in Romania: 13.1 orbital degrees, 14.7 motor degrees);
#   - the actual time of each movement was lost, so nothing was learned;
#   - upon arrival the percentage jumped to 100.
#
# What the module does:
#   - motor rotation angle between two satellites, from the tuner's USALS coordinates (the same ones the kernel uses to calculate
#     the 6E command, Components/DishMath.py). Without coordinates: orbital difference, stated as such in the state
#     (never an invented location);
#   - movement time model: T = t0 + A / v. `A` = motor degrees, `v` = speed per direction (east, west), `t0` =
#     non-travel time (startup and signal confirmation: frontend.cpp requests signal 5 times in a row, at 250 ms, one
#     second after the command), common to the motor. Fitted via least squares on the last movements, with two weak
#     assumptions (1.2 degrees per second and 2 s) that only matter until measurements are gathered;
#   - learning only from actual arrivals: the flag set by SET_ROTOR_STOPPED (sec.cpp, hdsRotorArrived), under the
#     kernel's maximum time, paths of at least GRADE_MIN_INVATARE; a stop from standby, from a zap during movement, or
#     from manual commands is not learned, nor is a movement resent by the arrival net (faraInvatare);
#   - the prediction is frozen at the beginning of each movement, so a new measurement does not move the drawing while in motion;
#     after arrival, the drawing and bar reach the end smoothly, in ALUNECARE_S, without jumping; when the signal is delayed,
#     it approaches the end slower and slower, without saying
# "done". Durations are measured only with the monotonic clock (hdsNowMs from sec.cpp is CLOCK_MONOTONIC, like time.monotonic): a
# time adjustment via NTP during a movement does not break
# anything. Storage: /etc/enigma2/hds-motor-viteza.json (settings folder, like hds-motor-pozitie.json), written only when a
# movement is learned, in .new and then os.replace. During import, nothing from enigma is touched.
#
# Motor on 18 V (lib/dvb/hdsrotire.h): on tuners that do not measure current, sec.cpp rotates the motor on 18 V; towards a target
# on 13 V it holds 18 V for the duration of the estimated movement (hdsRotorTinereMs) and only then applies the target
# voltage, so the signal cannot come before the end of the hold. Such an arrival, under hold + TINERE_PRAG_MS, does not indicate
# motor speed (it arrived somewhere during the hold) and is not learned; the displayed prediction is
# at least the hold + SEMNAL_DUPA_TINERE_S.
# Old learned movements were mostly on 13 V (slower); new ones, on 18 V, gradually replace them.
import json
import math
import os
import time

from Components import DishMath
try:
	from Components import HdsGrade
except ImportError:  # on PC, in tests, Components is actually the module folder.
	import HdsGrade

FISIER = "/etc/enigma2/hds-motor-viteza.json"
# assumptions before the first measured movement: a standard motor on 13 V and the non-travel time in a signal movement
VITEZA_PRESUPUSA = 1.2
T0_PRESUPUS = 2.0
# from SET_ROTOR_MOVING until the motor actually turns (DiSEqC command leaves immediately after, sec.cpp:879-880)
PORNIRE_S = 0.3
# how many movements are remembered per motor and how quickly old ones are forgotten (the newest has weight 1)
ESANTIOANE_MAX = 12
UITARE = 0.8
# short paths are not learned: there, the time is more about startup and signal confirmation than travel
GRADE_MIN_INVATARE = 3.0
VITEZA_MIN = 0.3
VITEZA_MAX = 6.0
T0_MAX = 6.0
# weight of assumptions (t0 as a measurement; speed as a ~3-degree movement) and the link between directions: a direction
# without measurements takes the speed of the other, not the assumption
GREUTATE_T0 = 1.0
GREUTATE_VITEZA = 10.0
GREUTATE_LEGATURA = 60.0
# Two observations anchor the fit. Only a consistent run of outliers can replace it.
ABATERE_MIN_S = 4.0
ABATERE_PARTE = 0.5
RESPINSE_PENTRU_RELUARE = 3
# display: up to PRAG_LINIAR it goes straight, then approaches the CEILING without touching it while the motor is running
PRAG_LINIAR = 0.9
PLAFON = 0.99
# duration of the smooth transition to the end after arrival
ALUNECARE_S = 1.2
# same movement: same key and start within at most this many milliseconds
POTRIVIRE_MS = 1500
# after the 18 V hold ends, target voltage, tone, tuning, and 5 good readings at 250 ms (~1.5 s);
# an arrival earlier than hold + TINERE_PRAG_MS was held by 18 V
SEMNAL_DUPA_TINERE_S = 1.5
TINERE_PRAG_MS = 3000
# movement resent by the arrival net (Components/HdsMotorPozitie.py, with proven departure) after one that didn't bring the signal:
# the antenna could have already been on its way (motor remained on 13 V), so its time doesn't indicate speed; it is remembered
# (target, time) on the slot and matched with the next movement towards the same target started within this many milliseconds
FARA_INVATARE_MS = 120000


def acumMs():
	"""monotonic clock, in milliseconds (same clock as hdsNowMs in sec.cpp). PC tests replace it."""
	return time.monotonic() * 1000.0


def jurnal(text):
	print("[HdsMotorViteza] %s" % text)


# ------------------------------------------------------------------ motor angle

def unghiMotor(sat_grade, lat, lon):
	"""motor hour angle (degrees, east positive) for the satellite at `sat_grade` (east positive), from the location
	(lat north positive, lon east positive); same formula as DishMath.gotoAngleValue, without rounding to tenths. None
	if it cannot be calculated (satellite below horizon, broken numbers)."""
	try:
		unghi_orar = DishMath.hourAngle(sat_grade % 360.0, float(lat), float(lon) % 360.0)
	except (ValueError, ZeroDivisionError, TypeError):
		return None
	if unghi_orar != unghi_orar or DishMath.elevation(sat_grade % 360.0, float(lat), float(lon) % 360.0) < -90:
		return None
	if lat >= 0:
		return 180.0 - unghi_orar
	return -unghi_orar if unghi_orar < 180 else 360.0 - unghi_orar


def diferentaScurta(de_la, la):
	"""shortest path between two orbital positions (tenths), signed: positive = towards east"""
	diferenta = (la - de_la) % 3600
	if diferenta > 1800:
		diferenta -= 3600
	return diferenta


def drumMotor(de_la, la, coordonate):
	"""(motor degrees, direction, angles) for move from orbital position `de_la` to `la` (tenths). With
	coordinates: real rotation angle, and `unghiuri` = (departure angle, target angle). Without coordinates:
	orbital difference, and `unghiuri` = None."""
	diferenta = diferentaScurta(de_la, la)
	de_la_grade = DishMath.orbitalToDegrees(de_la)
	if coordonate:
		lat, lon = coordonate
		a0 = unghiMotor(de_la_grade, lat, lon)
		a1 = unghiMotor(de_la_grade + diferenta / 10.0, lat, lon)
		if a0 is not None and a1 is not None:
			grade = abs(a1 - a0)
			directie = "" if grade < 1e-6 else ("est" if a1 > a0 else "vest")
			return grade, directie, (a0, a1)
	directie = "" if diferenta == 0 else ("est" if diferenta > 0 else "vest")
	return abs(diferenta) / 10.0, directie, None


def _normalizeaza(grade):
	grade = (grade + 180.0) % 360.0 - 180.0
	return 180.0 if grade == -180.0 else grade


def orbitalLa(de_la, la, coordonate, unghiuri, parte):
	"""where the antenna is pointed (orbital degrees, east positive) when `parte` was done from motor rotation. With
	angles: motor angle is divided linearly, and satellite it points to is found by halving (angle increases with
	longitude). Without: linear division in orbital degrees."""
	diferenta = diferentaScurta(de_la, la) / 10.0
	start = DishMath.orbitalToDegrees(de_la)
	if unghiuri is None or not coordonate or parte <= 0.0:
		return _normalizeaza(start + diferenta * max(0.0, parte))
	if parte >= 1.0:
		return _normalizeaza(start + diferenta)
	lat, lon = coordonate
	a0, a1 = unghiuri
	tinta = a0 + (a1 - a0) * parte
	jos, sus = (start, start + diferenta) if diferenta >= 0 else (start + diferenta, start)
	for _i in range(40):
		mijloc = (jos + sus) / 2.0
		unghi = unghiMotor(mijloc, lat, lon)
		if unghi is None:
			return _normalizeaza(start + diferenta * parte)
		if unghi < tinta:
			jos = mijloc
		else:
			sus = mijloc
	return _normalizeaza((jos + sus) / 2.0)


# ------------------------------------------------------------------ model and learning

def _rezolva(m, b):
	"""small linear system (Gaussian elimination with pivot); None if singular"""
	n = len(b)
	a = [list(m[i]) + [b[i]] for i in range(n)]
	for c in range(n):
		p = max(range(c, n), key=lambda r: abs(a[r][c]))
		if abs(a[p][c]) < 1e-12:
			return None
		a[c], a[p] = a[p], a[c]
		for r in range(n):
			if r != c:
				f = a[r][c] / a[c][c]
				for k in range(c, n + 1):
					a[r][k] -= f * a[c][k]
	return [a[i][n] / a[i][i] for i in range(n)]


def potriveste(esantioane):
	"""Model T = t0 + A / v from measured movements [(direction, degrees, seconds)], newest at the end. Unknowns are t0
	and 1/v for each direction; weak assumptions and the link between directions keep the system solvable even with a
	single measurement. Returns {"t0", "speed": {"east", "west"}, "measured": {"east", "west"}}."""
	k0 = 1.0 / VITEZA_PRESUPUSA
	m = [[0.0] * 3 for _i in range(3)]
	b = [0.0] * 3

	def adauga(rand, tinta, greutate):
		for i in range(3):
			b[i] += greutate * rand[i] * tinta
			for j in range(3):
				m[i][j] += greutate * rand[i] * rand[j]

	adauga((1.0, 0.0, 0.0), T0_PRESUPUS, GREUTATE_T0)
	adauga((0.0, 1.0, 0.0), k0, GREUTATE_VITEZA)
	adauga((0.0, 0.0, 1.0), k0, GREUTATE_VITEZA)
	adauga((0.0, 1.0, -1.0), 0.0, GREUTATE_LEGATURA)
	masurate = {"est": 0, "vest": 0}
	n = len(esantioane)
	for i, (directie, grade, secunde) in enumerate(esantioane):
		greutate = UITARE ** (n - 1 - i)
		rand = (1.0, grade, 0.0) if directie == "est" else (1.0, 0.0, grade)
		adauga(rand, secunde, greutate)
		masurate["est" if directie == "est" else "vest"] += 1
	x = _rezolva(m, b) or [T0_PRESUPUS, k0, k0]
	t0 = x[0]
	if not 0.0 <= t0 <= T0_MAX:
		# t0 outside bounds: fixed to the bound and only speeds are refitted
		t0 = min(T0_MAX, max(0.0, t0))
		m2 = [[m[1][1], m[1][2]], [m[2][1], m[2][2]]]
		b2 = [b[1] - m[1][0] * t0, b[2] - m[2][0] * t0]
		x = [t0] + (_rezolva(m2, b2) or [k0, k0])
	viteze = {}
	for i, directie in ((1, "est"), (2, "vest")):
		k = x[i]
		viteze[directie] = VITEZA_MAX if k <= 1.0 / VITEZA_MAX else min(VITEZA_MAX, max(VITEZA_MIN, 1.0 / k))
	return {"t0": t0, "viteza": viteze, "masurate": masurate}


class Calibrare(object):
	"""measured moves and model of each motor (key = tuner slot), kept in `fisier`"""

	def __init__(self, fisier=FISIER):
		self.fisier = fisier
		self.sloturi = self._citeste()
		self._modele = {}

	def _citeste(self):
		try:
			with open(self.fisier) as f:
				date = json.load(f)
		except (IOError, OSError):
			return {}
		except Exception as e:
			jurnal("fisierul vitezei motorului e stricat, il ignor: %r" % (e,))
			return {}
		if not isinstance(date, dict) or not isinstance(date.get("sloturi", {}), dict):
			jurnal("fisierul vitezei motorului are structura nepotrivita")
			return {}
		sloturi = {}
		for cheie, valoare in (date.get("sloturi") or {}).items():
			if isinstance(valoare, dict):
				# Replay older files before the first tune. They contain durations, not arrival flags.
				date_slot = {"esantioane": [], "respinse": []}
				for proba in self._curata(valoare.get("esantioane")):
					self._adauga(date_slot, proba)
				date_slot["respinse"] = self._curata(valoare.get("respinse"))[-(RESPINSE_PENTRU_RELUARE - 1):]
				sloturi[str(cheie)] = date_slot
		return sloturi

	@staticmethod
	def _curata(lista):
		bune = []
		if not isinstance(lista, (list, tuple)):
			return bune
		for e in lista or []:
			if not isinstance(e, (list, tuple)) or len(e) != 3:
				continue
			try:
				directie, grade, secunde = e[0], float(e[1]), float(e[2])
			except (TypeError, ValueError, IndexError, OverflowError):
				continue
			if (directie in ("est", "vest") and GRADE_MIN_INVATARE <= grade <= 180.0
					and grade / VITEZA_MAX <= secunde <= T0_MAX + grade / VITEZA_MIN):
				bune.append((directie, grade, secunde))
		return bune[-ESANTIOANE_MAX:]

	def _scrie(self):
		nou = self.fisier + ".nou"
		date = {"versiune": 1, "sloturi": dict((k, {"esantioane": [list(e) for e in v["esantioane"]],
			"respinse": [list(e) for e in v["respinse"]]}) for k, v in self.sloturi.items())}
		try:
			with open(nou, "w") as f:
				json.dump(date, f, sort_keys=True)
				f.flush()
				os.fsync(f.fileno())
			os.replace(nou, self.fisier)
			return True
		except Exception as e:
			jurnal("viteza motorului nu a putut fi scrisa: %r" % (e,))
			try:
				os.remove(nou)
			except OSError:
				pass
			return False

	def _slot(self, slot):
		return self.sloturi.setdefault(str(slot), {"esantioane": [], "respinse": []})

	def model(self, slot):
		cheie = str(slot)
		if cheie not in self._modele:
			self._modele[cheie] = potriveste(self.sloturi.get(cheie, {}).get("esantioane", []))
		return self._modele[cheie]

	def prezice(self, slot, grade, directie):
		"""expected duration of a movement, from the current model: {T, travel, startup, speed, t0, learned, measured}"""
		model = self.model(slot)
		directie = directie if directie in ("est", "vest") else "est"
		viteza = model["viteza"][directie]
		mers = max(0.0, grade) / viteza
		t0 = model["t0"]
		masurate = model["masurate"]
		return {"T": t0 + mers, "mers": mers, "pornire": min(PORNIRE_S, t0), "viteza": viteza, "t0": t0,
			"invatata": masurate["est"] + masurate["vest"] > 0, "masurate": masurate[directie], "directie": directie}

	@staticmethod
	def _adauga(date, proba):
		directie, grade, secunde = proba
		if len(date["esantioane"]) >= 2:
			model = potriveste(date["esantioane"])
			asteptat = model["t0"] + grade / model["viteza"][directie]
			if abs(secunde - asteptat) > max(ABATERE_MIN_S, ABATERE_PARTE * asteptat):
				respinse = (date["respinse"] + [proba])[-RESPINSE_PENTRU_RELUARE:]
				date["respinse"] = respinse
				if len(respinse) == RESPINSE_PENTRU_RELUARE:
					# Compare travel times per degree, not raw times on different arcs.
					ritm = [max(PORNIRE_S, s - T0_PRESUPUS) / g for _, g, s in respinse]
					if max(ritm) <= min(ritm) * (1.0 + ABATERE_PARTE):
						date["esantioane"], date["respinse"] = respinse, []
						return "reluata"
				return "respinsa"
		date["respinse"] = []
		date["esantioane"] = (date["esantioane"] + [proba])[-ESANTIOANE_MAX:]
		return "invatata"

	def invata(self, slot, directie, grade, secunde):
		curata = self._curata([(directie, grade, secunde)])
		if not curata:
			return "respinsa"
		rezultat = self._adauga(self._slot(slot), curata[0])
		self._modele.pop(str(slot), None)
		self._scrie()
		return rezultat


_calibrare = None


def calibrare():
	global _calibrare
	if _calibrare is None:
		_calibrare = Calibrare()
	return _calibrare


# ------------------------------------------------------------------ a move: frozen prediction and display

_miscari = {}
_fara_invatare = {}


def faraInvatare(slot, la):
	"""next movement towards `la` on the slot, started within FARA_INVATARE_MS from now, is not learned (net restart)"""
	_fara_invatare[slot] = (la, acumMs())


def miscare(slot, de_la, la, cmd, gotoxx, secunde_max, trecut_ms, oprit_de_ms, coordonate, tinere_ms=0):
	"""Current move entry of the slot, with prediction frozen at first sight. Same move = same departure/target/command
	pair and same start (monotonic clock minus how much passed). `coordonate` = function(slot) or None;
	called once per move. `tinere_ms` = how long kernel 18 V holds after command, 0 = not at
	all."""
	acum = acumMs()
	pornire = acum - max(0, trecut_ms) - (oprit_de_ms if oprit_de_ms is not None and oprit_de_ms >= 0 else 0)
	cheie = (de_la, la, cmd, gotoxx, secunde_max)
	e = _miscari.get(slot)
	if e is not None and e["cheie"] == cheie and abs(e["pornire_ms"] - pornire) <= POTRIVIRE_MS:
		return e
	loc = None
	if coordonate is not None:
		try:
			loc = coordonate(slot)
		except Exception:
			loc = None
	grade, directie, unghiuri = drumMotor(de_la, la, loc)
	prezis = calibrare().prezice(slot, grade, directie)
	tinere_ms = max(0, int(tinere_ms or 0))
	if tinere_ms > 0:
		# signal arrives only after the 18 V hold
		prezis = dict(prezis, T=max(prezis["T"], tinere_ms / 1000.0 + SEMNAL_DUPA_TINERE_S))
	f = _fara_invatare.get(slot)
	fara = f is not None and f[0] == la and f[1] - POTRIVIRE_MS <= pornire <= f[1] + FARA_INVATARE_MS
	if fara:
		del _fara_invatare[slot]
	e = {"cheie": cheie, "pornire_ms": pornire, "slot": slot, "de_la": de_la, "la": la, "grade": grade,
		"directie": directie, "unghiuri": unghiuri, "coordonate": loc, "prezis": prezis,
		"judecata": False, "rezultat": "", "tinere_ms": tinere_ms, "fara_invatare": fara}
	_miscari[slot] = e
	return e


def esteSosire(semn, trecut_ms, secunde_max, tinere_ms=0):
	"""A positive hold identifies the signal loop, never the current sensor.
	The loop timeout can precede its rounded-up deadline by almost a second."""
	if trecut_ms <= 0 or (secunde_max and secunde_max > 0 and trecut_ms >= secunde_max * 1000):
		return False
	return semn == 2 or (semn == 1 and not tinere_ms and secunde_max is not None and secunde_max > 0)


def judeca(e, semn, trecut_ms, secunde_max):
	"""once per movement, after stop: learn from it or not. Returns the reason, for log and tests."""
	if e["judecata"]:
		return e["rezultat"]
	e["judecata"] = True
	secunde = trecut_ms / 1000.0
	if e.get("fara_invatare"):
		# arrival net restart: antenna could have already been on its way, time doesn't indicate speed
		e["rezultat"] = "reluare dupa o mutare fara semnal"
	elif not (0 <= e["de_la"] < 3600 and 0 <= e["la"] < 3600) or not esteSosire(
			semn, trecut_ms, secunde_max, e.get("tinere_ms", 0)):
		e["rezultat"] = "nu e sosire"
	elif e.get("tinere_ms", 0) > 0 and trecut_ms < e["tinere_ms"] + TINERE_PRAG_MS:
		# arrived while 18 V was held: time belongs to the hold, not the motor
		e["rezultat"] = "tinuta pe 18 V"
	elif e["directie"] not in ("est", "vest") or e["grade"] < GRADE_MIN_INVATARE:
		e["rezultat"] = "drum scurt"
	else:
		e["rezultat"] = calibrare().invata(e["slot"], e["directie"], e["grade"], secunde)
		jurnal("mutare de %.1f grade spre %s in %.1f s: %s" % (e["grade"], e["directie"], secunde, e["rezultat"]))
	return e["rezultat"]


def _aproape(parte):
	"""straight up to PRAG_LINIAR, then slower towards CEILING, without touching it (continuous derivative)"""
	if parte <= PRAG_LINIAR:
		return max(0.0, parte)
	loc = PLAFON - PRAG_LINIAR
	return PRAG_LINIAR + loc * (1.0 - math.exp(-(parte - PRAG_LINIAR) / loc))


def _lin(pornire, parte):
	"""from `pornire` towards 1, slowing down at the end (without jump at start and without abrupt stop at end)"""
	g = min(1.0, max(0.0, parte))
	return pornire + (1.0 - pornire) * (1.0 - (1.0 - g) * (1.0 - g))


def parti(prezis, trecut_s, oprit_de_s=None):
	"""Display of a move after its frozen prediction. `trecut_s` = how much it moved (at stop: whole path), `oprit_de_s` =
	None while moving, otherwise since it stopped. Returns {path, time, secunde_ramase, delayed, sliding}: `drum`
	= how much of rotation was done (for antenna drawn and degrees remaining), `timp` = how much of waiting (bar);
	both under CEILING while motor moves and 1 at the end of sliding."""
	total = max(0.1, prezis["T"])
	mers = max(0.1, prezis["mers"])
	pornire = prezis.get("pornire", 0.0)
	timp = _aproape(trecut_s / total)
	drum = _aproape(max(0.0, trecut_s - pornire) / mers)
	if oprit_de_s is None:
		intarziat = trecut_s >= total
		return {"drum": drum, "timp": timp, "secunde_ramase": None if intarziat else total - trecut_s,
			"intarziat": intarziat, "alunecare": False}
	parte = oprit_de_s / ALUNECARE_S
	return {"drum": _lin(drum, parte), "timp": _lin(timp, parte), "secunde_ramase": 0.0, "intarziat": False,
		"alunecare": parte < 1.0}


def vitezaText(prezis):
	"""motor speed row, on screen and in web (same text)"""
	viteza = HdsGrade.numar(prezis["viteza"], 1)
	if not prezis["invatata"]:
		return _("Viteza motorului: %s grade/s, presupusă până la prima mutare măsurată") % viteza
	directie = _("spre est") if prezis["directie"] == "est" else _("spre vest")
	n = prezis["masurate"]
	if n <= 0:
		return _("Viteza motorului: %s grade/s %s, luată din mutările în cealaltă direcție") % (viteza, directie)
	try:
		from Components.HdsIndexCanale import ngettext
	except Exception:
		def ngettext(unu, multe, n):
			return unu if n == 1 else multe
	return _("Viteza motorului: %s grade/s %s, învățată din %s") % (viteza, directie,
		ngettext("%d mutare", "%d mutări", n) % n)
