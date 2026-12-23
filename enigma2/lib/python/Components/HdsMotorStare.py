# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMotorStare.py - antenna motor rotation state, in a single place.
#
# The same dictionary is used by the TV screen (Screens/HdsDishMotor.py) and the web interface route
# (Plugins/Extensions/HdsWebControl), so there are no two truths about the same motor.
#
# Where each figure comes from (nothing is invented):
#   - moving / not moving eDVBSatelliteEquipmentControl.isRotorMoving() (lib/dvb/sec.cpp:1503)
#   - slot that is moving hdsRotorMovingSlot() (added by us in sec.cpp)
#   - start position hdsRotorFromOrbital() = curRotorPos from sec.cpp:366 (ROTOR_POS,
#                                   last CONFIRMED position; -1 when none has been confirmed yet)
#   - target position hdsRotorToOrbital() = sat.orbital_position from sec.cpp:913
#   - command on the wire hdsRotorCmd() + hdsRotorUsesGotoxx() (6E angle / 6B stored position)
#   - maximum motor time hdsRotorSeconds() = mrt from sec.cpp:854-863
#   - time elapsed since start hdsRotorElapsedMs() (clock starts at SET_ROTOR_MOVING)
#   - satellite names nimmanager.getSatName() (satellites.xml)
#   - signal upon arrival frontendInfo().getFrontendStatus() of the current service
#   - manual commands Components/HdsMotorComenzi.stareComenzi() (step, movement, stored position): direction, bytes
#                                   put on the wire, and automatic stop come from there, because for these, the
#                                   kernel knows neither the target nor the bytes.
#
# What CANNOT be known: the position during movement. The motor does not report it (status command 64 requires a return
# channel that receivers do not read). Therefore, the current position is ESTIMATED between departure and arrival,
# and the `estimat` field is true: on screen and in web it is written as "estimated", never as a fact.

#
# Time and
# distance no longer come from 0, 5 degrees per second (kernel ceiling, sec.cpp:864, not motor speed) and from the
# difference in orbital positions, but from Components/HdsMotorViteza.py: actual rotation angle (USALS, from tuner
# coordinates), speed learned from actual motor movements, prediction frozen on movement, and smooth sliding upon arrival.
# The kernel ceiling (mrt) remains untouched: only what is shown changes.
#
# after flash the screen wrote ~6 minutes "Antenna is rotating", with unknown
# departure, then "Antenna arrived, still no signal"; nothing measured said the antenna was moving or had arrived. Now:
#   - unknown departure (`plecare_nestiuta`): state what is known: command sent to motor, where the antenna leaves
#     from is unknown, and time is an estimate (at most until the kernel's maximum time, hdsRotorSeconds; it puts
#     Components/HdsMotorPlafon.py from learned speed);
#   - maximum time passed without signal (`asteptare_trecuta`: hdsRotorArrived = 1 and all maximum time passed): only
#     measured facts (how long we waited, that the signal did not come), no "arrived", no antenna drawn on target;
#   - `ramas_text`: the line below the bar, identical on TV and web, when standard digits cannot be displayed.
#   - MOT1 (0.8.0, 26.11 22:29: window after reboot "looks like error"): the title calmly says "Antenna moving
#     to 19.2°E", and the bottom line "Previous position unknown; move may take up to ...". Last position with signal
#     (HdsMotorPozitie.pozitieConfirmata, remembered even when reset forgets position) yields: target equals it =
#     silent move (`tacut`, no automatic panel); otherwise = estimated departure, with antenna animated by speed;
#     without it, bar by time (`procent_estimat`). Old keys remain "unknown" (-1 / null).
# CABLE: motor command has no response, so without cable the antenna appears to rotate, while the core waits in
# vain for signal (~90 s). When the full maximum time passes without signal (`asteptare_trecuta`; power-off
# means motor responds, so cable is fine), the panel title (same on TV and web) says once per channel
# to check the cable (`indemn_cablu`), and the panel remains MILISECUNDE_INDEMN_CABLU so it can be read.

import os
import sys
import time
import threading

from Components.DishMath import orbitalToDegrees
from Components import HdsMotorViteza as V
try:
	from Components import HdsGrade
except ImportError:  # on PC, in tests, Components is actually the module folder.
	import HdsGrade

# how long the screen remains after the motor stops, so the user can see it has arrived
MILISECUNDE_DUPA_SOSIRE = 6000
# how long the panel remains after a move finished without signal, when it says to check the cable (once per channel)
MILISECUNDE_INDEMN_CABLU = 15000
# the same move, read multiple times: the stop time (now - since it stopped) moves by at most this much
MARJA_INDEMN_MS = 2000
# the channel (or, without channel, the tuner and position) -> the stop time of the move where the cable was mentioned
_INDEMNURI = {}
# how long the stop can be noted in the core after the stop sent by commands and still be its own (setRotorMoving(false) is
# called just before the stop time kept by commands; two clocks, hence a margin)
MARJA_OPRIRE_MS = 200

# Who requested that the automatic panel (HdsDishMotor, placed over the InfoBar program) stay hidden: "Antenna rotating" screen
# (otherwise the same drawing would appear twice, one over the other) and "Finding signal" (signal revision 4.5).
_ascuns_de = set()


def panou_automat_oprit(cine, da_nu):
	"""`cine` (a name) requests the automatic panel to stay hidden (da_nu=True) or cancels the request (False)"""
	if da_nu:
		_ascuns_de.add(cine)
	else:
		_ascuns_de.discard(cine)


def panouAutomatAscuns():
	return bool(_ascuns_de)


def readucereInCurs():
	"""True while the move started by the antenna reset is running (Components/HdsMotorPozitie.py):
	nothing is said about it on TV"""
	return "readucere" in _ascuns_de


def _readucere():
	"""reset state (Components/HdsMotorPozitie.stareReaducere) for /api/motor; without import"""
	m = sys.modules.get("Components.HdsMotorPozitie")
	f = getattr(m, "stareReaducere", None) if m is not None else None
	if f is None:
		return {"activa": False}
	try:
		return f()
	except Exception:
		return {"activa": False}


def _sec():
	try:
		from enigma import eDVBSatelliteEquipmentControl
		return eDVBSatelliteEquipmentControl.getInstance()
	except Exception:
		return None


def _numeSatelit(orbital):
	if orbital is None or orbital < 0:
		return ""
	try:
		from Components.NimManager import nimmanager
		nume = nimmanager.getSatName(orbital)
	except Exception:
		return ""
	return nume if nume and nume != "N/A" else ""


def gradeText(grade):
	"""13.0 -> "13.0 degrees East"; -5.0 -> "5.0 degrees West"; None -> "unknown"; decimal separator of the menu language
	("13.0 degrees East" in English, Components/HdsGrade.py)"""
	if grade is None:
		return _("necunoscut")
	# “degrees” is also translated
	return _("%s grade %s") % (HdsGrade.numar(abs(grade), 1), _("Est") if grade >= 0 else _("Vest"))


_diferentaScurta = V.diferentaScurta


def _semnalPrins():
	"""Return (RF lock, known) for the live service, without allocating a tuner."""
	try:
		import NavigationInstance
		from Components import HdsMotorTuner as T
		nav = NavigationInstance.instance
		serviciu = nav and nav.getCurrentService()
		info = serviciu and serviciu.frontendInfo()
		if info is None:
			return False, False
		referinta = nav.getCurrentlyPlayingServiceReference()
		try:
			stare = info.getFrontendStatus() or {}
		except TypeError:
			stare = {}
			info.getFrontendStatus(stare)
			# Some older output-parameter APIs supply only the hardware bit.
			if "tuner_state" not in stare and not hasattr(info, "getFrontendData") and stare.get("tuner_locked") in (0, 1):
				return bool(stare["tuner_locked"]), True
		lock = stare.get("tuner_locked")
		if not isinstance(lock, int) or lock not in (0, 1) or referinta != nav.getCurrentlyPlayingServiceReference():
			return False, False
		if not T.semnalConfirmat(stare):
			return False, stare.get("tuner_state") in ("FAILED", "LOSTLOCK", "IDLE", "LOCKED")
		return True, True
	except Exception:
		return False, False


def _serviciuPeTinta(slot, tinta):
	"""Reject RF from another tuner or a service requested on a different orbit."""
	try:
		import NavigationInstance
		info = NavigationInstance.instance.getCurrentService().frontendInfo()
		if (info.getFrontendData() or {}).get("tuner_number") != slot:
			return False
		orbital = (info.getTransponderData(True) or {}).get("orbital_position")
		return tinta < 0 or orbital is None or orbital == tinta
	except Exception:
		return False


# list of satellites for the tuner with motor, for points on the arc (screen and web page); remembered on the tuner
SATELITI_TINUTI_S = 30.0
_sateliti_tinuti = {}


def desenDinSpate():
	"""(from_behind, south) for the rotation drawing (Screens/HdsDishMotor.py and /motor web page): setting
	config.usage.hds_motor_din_spate (Yes, as the 0.7.7 default, when it cannot be read) and the longitude of the antenna location in degrees (Components/HdsLocul.py;
	None when location is not set: then the drawing is only mirrored, without south at the top)"""
	try:
		from Components.config import config
		din_spate = bool(config.usage.hds_motor_din_spate.value)
	except Exception:
		din_spate = True
	sud = None
	if din_spate:
		try:
			from Components import HdsLocul
			loc = HdsLocul.locul()
			if loc is not None:
				sud = loc[1] / 1000.0
		except Exception:
			sud = None
	return din_spate, sud


# ------------------------------------------------------------------ entire arc (dorinelu, forum 795, 14.11.2026) With
# the antenna location established, the rotation drawing (TV and web) shows the entire arc seen from the location: the ends are the
# horizon in the west and east, the south of the location (motor angle 0, "position 0" USALS) is at the peak of the curve, and the points
# are based on the motor angle (Components/HdsMotorViteza.unghiMotor), meaning how the antenna rotates. Edges come from
# Components/HdsMotorPlafon.margins (same calculation as the kernel, DishMath). A motor limit set from "Antenna rotation", with known
# position (HdsMotorComenzi, limits log), is marked on the arc; satellites beyond it or below the horizon are "outside".
CALE_LAMEDB = "/etc/enigma2/lamedb"
class _PozitiiLamedb:
	"""A single file reader, without access to enigma or interface objects.

	GUI requests verification and receives the latest immutable snapshot. No disk
	operations and no waiting for the reader are performed in cere(), except
	for the exact request (wait > 0) of scan lists, which waits for a
	verification started after it, at most waits seconds (FSD0412A).
	"""
	def __init__(self, interval=1.0):
		self._conditie = threading.Condition()
		self._fir = None
		self._inchis = False
		self._cale = None
		self._generatie = 0
		self._cerut = False
		self._ocupat = False
		self._urmatoarea = 0.0
		self._interval = interval
		self._cheie = None
		self._pozitii = frozenset()
		# exact requests: number of the last request and the last one covered by a finished verification
		self._exacte = 0
		self._acoperite = 0

	def cere(self, cale, asteapta=0):
		with self._conditie:
			if self._inchis:
				return frozenset()
			if cale != self._cale:
				self._cale = cale
				self._generatie += 1
				self._cheie = None
				self._pozitii = frozenset()
				self._cerut = True
			elif not self._ocupat and time.monotonic() >= self._urmatoarea:
				self._cerut = True
			numar = None
			if asteapta and asteapta > 0:
				# Scan list wants the current file: a new verification, even if the current one started
				# before the request, without the interval between verifications.
				self._exacte += 1
				numar = self._exacte
				self._cerut = True
			if self._fir is None:
				self._fir = threading.Thread(target=self._lucreaza, name="hds-pozitii-lamedb", daemon=True)
				self._fir.start()
			if self._cerut:
				# Exact requests also wait on the same condition: notify() could wake one of them
				# instead of the worker.
				self._conditie.notify_all()
			if numar is not None:
				termen = time.monotonic() + asteapta
				while self._acoperite < numar and not self._inchis:
					ramas = termen - time.monotonic()
					if ramas <= 0:
						break
					self._conditie.wait(ramas)
				if self._inchis:
					return frozenset()
			return self._pozitii

	def close(self):
		"""Cancels the publication of a late result, without join on the GUI thread."""
		with self._conditie:
			self._inchis = True
			self._generatie += 1
			self._conditie.notify_all()

	@staticmethod
	def _amprenta(st):
		# Atomic replacement can keep date and size. Identity and ctime
		# distinguish the new file; nanoseconds catch even rapid changes.
		return (st.st_dev, st.st_ino, st.st_size,
			getattr(st, "st_mtime_ns", st.st_mtime),
			getattr(st, "st_ctime_ns", st.st_ctime))

	def _citeste(self, cale, cheie):
		inainte = self._amprenta(os.stat(cale))
		if inainte == cheie:
			return cheie, None
		pozitii = set()
		with open(cale, encoding="utf-8", errors="replace") as f:
			deschis = self._amprenta(os.fstat(f.fileno()))
			# Compare ctime on the same source: stat and fstat may use
			# different semantics for it on the PC test platform.
			if deschis[:-1] != inainte[:-1]:
				raise OSError("lamedb schimbat la deschidere")
			in_transpondere = False
			for numar, rand in enumerate(f):
				# Periodically yields the GIL and checks for cancellation, including on
				# large lists. Does not hold the lock during reading or traversal.
				if numar % 128 == 0:
					time.sleep(0)
					with self._conditie:
						if self._inchis or cale != self._cale:
							raise OSError("citire lamedb anulata")
				rand = rand.strip()
				if rand == "transponders":
					in_transpondere = True
					continue
				if rand in ("end", "services"):
					in_transpondere = False
				if rand.startswith("t:"):
					rand, in_transpondere = rand[2:], True
				if not in_transpondere or len(rand) < 8 or rand[8:9] != ":":
					continue
				try:
					orbital = int(rand[:8], 16) >> 16
				except ValueError:
					continue
				if 0 <= orbital < 3600:
					pozitii.add(orbital)
			if self._amprenta(os.fstat(f.fileno())) != deschis:
				raise OSError("lamedb schimbat la citire")
		if self._amprenta(os.stat(cale)) != inainte:
			raise OSError("lamedb inlocuit la citire")
		return inainte, frozenset(pozitii)

	def _lucreaza(self):
		while True:
			with self._conditie:
				while not self._cerut and not self._inchis:
					self._conditie.wait()
				if self._inchis:
					return
				cale, generatie, cheie = self._cale, self._generatie, self._cheie
				acopera = self._exacte
				self._cerut = False
				self._ocupat = True
			try:
				noua_cheie, pozitii = self._citeste(cale, cheie)
			except (IOError, OSError):
				# Keeps the last good result, but do not store failure as a
				# valid empty list. The next request will retry automatically.
				noua_cheie, pozitii = None, None
			with self._conditie:
				self._ocupat = False
				if not self._inchis and generatie == self._generatie:
					self._cheie = noua_cheie
					if pozitii is not None and pozitii != self._pozitii:
						self._pozitii = pozitii
					self._urmatoarea = time.monotonic() + self._interval
					# A read error also responds to the exact request: receives the last good result
					# (or nothing, for a missing file), as before.
					if acopera > self._acoperite:
						self._acoperite = acopera
						self._conditie.notify_all()


_pozitii_lamedb = _PozitiiLamedb()


def pozitiiCuCanale(cale=None, asteapta=0):
	"""Immutable snapshot of positions with transponders (lamedb 4/5).

	Verification and reading are prepared in a single worker. Until the first
	read, a temporary empty snapshot is returned; subsequent calls receive the
	last complete generation. Native objects remain on the caller's thread.
	The rotation drawing (TV, web) never waits: it redraws itself when the
	snapshot arrives. wait > 0 (only scan lists, which tick once, at opening):
	the result of a verification started after the request, at most waits
	seconds; otherwise the last good snapshot.
	"""
	return _pozitii_lamedb.cere(cale or CALE_LAMEDB, asteapta)


# Practical limits (0.7.7, SCN; dorinelu, forum 795 #2676, Berlin, 90 cm antenna: "catches up to 56E and 30V"): with setting
# config.usage.hds_motor_elevatie_min (Minimum elevation in rotation drawing, 0-30 degrees) the arc ends are where satellites
# reach that elevation, not the geometric horizon; from Berlin 18 degrees give ~56E and ~30V (DishMath). 0 = horizon, as before.
# Only the drawing (TV and web): rotation, kernel time ceiling and scan lists remain on the horizon (Components/HdsMotorPlafon.py
# untouched). Satellites between the end and the horizon are drawn "outside", like those below the horizon.
ELEVATIE_DESEN_MAX = 30


def elevatieDesen():
	"""Minimum elevation of the rotation drawing, in degrees (0..ELEVATIE_DESEN_MAX); 0 when the setting cannot be read."""
	try:
		from Components.config import config
		return max(0.0, min(float(ELEVATIE_DESEN_MAX), float(config.usage.hds_motor_elevatie_min.value)))
	except Exception:
		return 0.0


def _vizibilDesen(grade, lat, lon, elevatie=0.0):
	"""Satellite from `grade` (east positive) is in the drawing: above the horizon (elevation 0, HdsMotorPlafon.visible) or
	at least at `elevatie` degrees above it"""
	from Components import HdsMotorPlafon as P
	if elevatie <= 0.0:
		return P.vizibil(grade, lat, lon)
	try:
		from Components import DishMath
		return DishMath.elevation(grade % 360.0, float(lat), float(lon) % 360.0) >= elevatie
	except (ValueError, ZeroDivisionError, TypeError):
		return False


def _capeteGrade(lat, lon, elevatie=0.0):
	"""(degrees of the satellite at the west end, at the east end), east positive, from the location (lat, lon): horizon (elevation 0) or
	given elevation; None without arc"""
	if not _vizibilDesen(lon, lat, lon, elevatie):
		return None
	capete = []
	for semn in (-1.0, 1.0):
		jos, sus = 0.0, 90.0
		for _i in range(40):
			mijloc = (jos + sus) / 2.0
			if _vizibilDesen(lon + semn * mijloc, lat, lon, elevatie):
				jos = mijloc
			else:
				sus = mijloc
		g = lon + semn * jos
		capete.append(((g + 180.0) % 360.0) - 180.0)
	return capete[0], capete[1]


def _marginiDesen(lat, lon, elevatie):
	"""(motor angle at the west end, at the east end) of the arc at the given elevation; at 0 exactly
	HdsMotorPlafon.margini (horizon). None without arc."""
	from Components import HdsMotorPlafon as P
	if elevatie <= 0.0:
		return P.margini(lat, lon)
	capete = _capeteGrade(lat, lon, elevatie)
	if capete is None:
		return None
	unghiuri = [V.unghiMotor(g, lat, lon) for g in capete]
	if None in unghiuri:
		return None
	return min(unghiuri), max(unghiuri)


def boltaVizibila(slot=None):
	"""Entire arc for the established location, or None (location not established, nothing visible, error): {"a": motor angle
	at the farthest end (drawing scale), "unghi_vest", "unghi_est", "grade_vest", "grade_est" (satellite at the end: horizon
	or chosen minimum elevation, elevatieDesen), "elevation" (the one used), "south" (location longitude = south satellite),
	"lat", "limita_vest", "limita_est" (motor angle of the set limit, or None)}. When no satellite from the location reaches
	the chosen elevation (e.g. 30 degrees from northern Scandinavia), the ends remain at the horizon."""
	try:
		from Components import HdsLocul
		loc = HdsLocul.locul() if HdsLocul.stabilit() else None
		if loc is None:
			return None
		lat, lon = loc[0] / 1000.0, loc[1] / 1000.0
		elevatie = elevatieDesen()
		margini = _marginiDesen(lat, lon, elevatie)
		capete = _capeteGrade(lat, lon, elevatie)
		if elevatie > 0.0 and (margini is None or capete is None):
			elevatie = 0.0
			margini = _marginiDesen(lat, lon, elevatie)
			capete = _capeteGrade(lat, lon, elevatie)
		if margini is None or capete is None:
			return None
	except Exception:
		return None
	b = {"a": max(abs(margini[0]), abs(margini[1]), 1.0), "unghi_vest": margini[0], "unghi_est": margini[1],
		"grade_vest": capete[0], "grade_est": capete[1], "elevatie": elevatie, "sud": lon, "lat": lat, "limita_vest": None,
		"limita_est": None}
	try:
		from Components import HdsMotorComenzi as C
		info = C.limiteInfo(slot)
		if info.get("stare") != "oprite":
			for parte in ("vest", "est"):
				orbital = (info.get(parte) or {}).get("orbital", -1)
				if orbital is not None and 0 <= int(orbital) < 3600:
					b["limita_" + parte] = V.unghiMotor(orbitalToDegrees(int(orbital)), lat, lon)
	except Exception:
		pass
	return b


def unghiPeBolta(grade, bolta):
	"""(motor angle, in_afara) for the satellite from `grade` (east positive): in_afara = below horizon, below drawing
	minimum elevation (arc["elevation"]) or beyond a motor limit. Far below horizon (no angle in formula) the angle
	is placed beyond the arc end, on its side."""
	unghi = V.unghiMotor(grade, bolta["lat"], bolta["sud"])
	afara = unghi is None or not _vizibilDesen(grade, bolta["lat"], bolta["sud"], bolta.get("elevatie", 0.0))
	if unghi is None:
		# far below horizon (formula gives no angle): beyond the arc end, on its side, so it is still marked
		diferenta = ((grade - bolta["sud"] + 540.0) % 360.0) - 180.0
		unghi = (bolta["a"] + 30.0) * (1.0 if diferenta >= 0 else -1.0)
	if unghi is not None:
		if bolta.get("limita_vest") is not None and unghi < bolta["limita_vest"] - 0.05:
			afara = True
		if bolta.get("limita_est") is not None and unghi > bolta["limita_est"] + 0.05:
			afara = True
	return unghi, afara


def satelitiPeArc(slot):
	"""[(orbital, degrees)] for satellites in the tuner's motor list (Components/HdsMotorTuner.sateliti: tuner settings
	and satellites.xml), as points on the arc in the rotation screen and web page. Requested by module (not by imported
	function), so the list can be replaced during tests. Remembered for SATELITI_TINUTI_S seconds on the tuner,
	so the web page does not request it again on every read. Empty if it cannot be read (no tuner, old image)."""
	if slot is None or slot < 0:
		return []
	acum = time.monotonic()
	tinut = _sateliti_tinuti.get(slot)
	if tinut is not None and 0 <= acum - tinut[0] < SATELITI_TINUTI_S:
		return tinut[1]
	try:
		from Components import HdsMotorTuner
		lista = [(int(orbital), orbitalToDegrees(int(orbital))) for orbital, _nume in HdsMotorTuner.sateliti(slot)]
	except Exception:
		lista = []
	_sateliti_tinuti[slot] = (acum, lista)
	return lista


def stareMotor():
	"""complete rotation dictionary. `active` says if it is worth showing anything."""
	stare = _suprapuneComenzile(_stareNucleu())
	# a_ajuns is the end of the SEC sequence, also used to stop the animation.
	if stare["a_ajuns"] and not stare.get("manual") and stare["la_orbital"] >= 0:
		slot = stare["slot"]
		c = stare.get("comenzi") or {}
		if c.get("slot") == slot and c.get("stare") != "liber":
			real = c.get("pozitie_stiuta", -1)
		else:
			m = sys.modules.get("Components.HdsMotorPozitie")
			real = getattr(m, "orbitalReceptionat", lambda slot: None)(slot)
		stare["pozitie_confirmata"] = real == stare["la_orbital"]
		if not stare["pozitie_confirmata"] and not stare.get("fara_semnal_la_sosire"):
			text = _("Motorul s-a oprit. Poziția antenei nu este confirmată.")
			if real is not None and real >= 0:
				text = _("Ai ales %(tinta)s, dar semnalul primit este de la %(real)s.") % {
					"tinta": gradeText(stare["la_grade"]), "real": gradeText(orbitalToDegrees(real))}
			stare["stare_text"] = stare["ramas_text"] = text
			stare["pozitie_grade"] = None
			stare["curent_text"] = _("Poziția antenei nu se știe")
	return stare


def seMisca():
	"""PRF0212C: `se_misca` from stareMotor(), without texts and without the rest of the state when nothing moves: kernel
	says motor is stopped and motor commands are free (then stareMotor() surely gives se_misca False: command overlap sets
	True only when stopping "Go to satellite", with commands in progress). HdsIstoricSemnal requests it every 2 s;
	stareMotor() also did limit texts (gettext) and searched for the last stopped slot."""
	sec = _sec()
	if sec is None:
		return False
	try:
		if not sec.isRotorMoving() and not _comenziInLucru():
			return False
	except Exception:
		pass
	return bool(stareMotor().get("se_misca"))


def repaus():
	"""PRF0212C: True when stareMotor() would definitely give the idle state (nothing to show: not moving, no stop in the
	last max(MILISECUNDE_DUPA_SOSIRE, MILISECUNDE_INDEMN_CABLU) ms, motor commands free), without texts and the rest
	of the state. Automatic panel (Screens/HdsDishMotor) asks it every second before stareMotor(). At any uncertainty
	(old core, error): False, so stareMotor() as before."""
	sec = _sec()
	if sec is None:
		return False
	try:
		if sec.isRotorMoving() or int(sec.hdsRotorMovingSlot()) >= 0 or _comenziInLucru():
			return False
		slot = _ultimulSlot(sec)
		if slot < 0:
			return True
		de_cand = int(sec.hdsRotorStoppedMs(slot))
		return de_cand < 0 or de_cand > max(MILISECUNDE_DUPA_SOSIRE, MILISECUNDE_INDEMN_CABLU)
	except Exception:
		return False


def _comenziInLucru():
	try:
		from Components import HdsMotorComenzi as C
	except Exception:
		return True
	u = getattr(C, "_unic", None)
	return u is not None and getattr(u, "stare", "liber") != "liber"


def _suprapuneComenzile(stare):
	"""During a manual movement (step, movement without stop, memorized position) the kernel only knows the motor is
	moving: target is missing, and for step and movement it doesn't even have the bytes. Direction, bytes, auto-stop and
	text then come from commands. New keys (`manual`, `actiune`, `oprire_automata_s`, `comenzi`, `curent_text`) are always
	present; nothing old is removed or renamed (path /api/motor and test_motor_web.py remain the same)."""
	try:
		from Components.HdsMotorComenzi import stareComenzi
		c = stareComenzi()
	except Exception:
		c = None
	if not c:
		return stare
	stare["comenzi"] = c
	if stare["slot"] < 0 or c.get("slot") != stare["slot"]:
		return stare
	if c.get("actiune") == "satelit" and c.get("stare") == "oprire":
		# "Go to satellite" stopped, while the stop is being sent: reference agreement (HdsMotorComenzi._opreste, revision
		# M1) already put setRotorMoving(false) in the core (frontend.cpp:2471-2472), so the core says "arrived",
		# with target position and full bar. In fact, the motor runs until the double stop leaves (at most ~1.6 s), and no
		# one knows where it stops.
		stare["se_misca"] = True
		stare["a_ajuns"] = False
		stare["actiune"] = "satelit"
		stare["oprire_automata_s"] = None
		_faraFapteleNucleului(stare)
		stare["stare_text"] = _("Antena se oprește")
		_pozitiaNestiuta(stare, _("Poziția nu se știe"))
	elif c.get("manual") and stare["se_misca"]:
		stare["manual"] = True
		_faraFapteleNucleului(stare)
		stare["actiune"] = c.get("actiune") or ""
		stare["oprire_automata_s"] = c.get("oprire_automata_s")
		if c.get("directie"):
			stare["directie"] = c["directie"]
		if c.get("octeti") and stare["actiune"] in ("pas", "continuu"):
			stare["comanda"] = c.get("comanda") or ""
			stare["comanda_text"] = c["octeti"]
		if stare["pozitie_grade"] is None:
			stare["curent_text"] = _("Poziția nu se știe după o mișcare manuală")
		pozitie = c.get("pozitie")
		if stare["actiune"] == "referinta":
			stare["stare_text"] = _("Antena merge spre poziția de referință a motorului")
		elif stare["actiune"] == "pozitie" and pozitie is not None:
			if stare["la_nume"]:
				stare["stare_text"] = _("Antena merge spre poziția %d (%s)") % (pozitie, stare["la_nume"])
			else:
				stare["stare_text"] = _("Antena merge spre poziția %d") % pozitie
		else:
			stare["stare_text"] = _textStare(stare)
		if c.get("stare") == "oprire":
			stare["stare_text"] = _("Antena se oprește")
	elif c.get("actiune") == "satelit" and stare["se_misca"]:
		stare["actiune"] = "satelit"
		stare["oprire_automata_s"] = c.get("oprire_automata_s")
		estimare = c.get("estimare_durata")
		if estimare:
			stare["secunde_maxime"] = estimare["maxima_s"]
			ramas = secundeText(max(0.0, estimare["maxima_s"] - estimare["trecute_s"]))
			if estimare["trecute_s"] >= estimare["probabila_s"]:
				stare["ramas_text"] = _("Maxim estimat: %s. Probabil a ajuns; așteaptă semnalul.") % ramas
			else:
				stare["ramas_text"] = _("Maxim estimat: %s; se așteaptă semnalul.") % ramas
	elif stare["a_ajuns"] and _opritaDeComenzi(stare, c):
		# a movement stopped by us (OK, ceiling, an error, tuner yielding; manual or "Go to satellite"): "arrived" would be
		# a lie, the antenna stopped where the command stopped it. `a_ajuns` remains true (movement finished, and web page
		# then writes stare_text), `manual` says that what is shown comes from commands, not from the kernel: screen no longer
		# writes "Path finished at" and no longer draws antenna on target
		stare["manual"] = True
		_faraFapteleNucleului(stare)
		stare["stare_text"] = _("Motorul s-a oprit")
		if c.get("ultima_actiune") == "satelit":
			_pozitiaNestiuta(stare, _("Poziția nu se știe după oprire"))
		else:
			_pozitiaNestiuta(stare, _("Poziția nu se știe după o mișcare manuală"))
	return stare


def _opritaDeComenzi(stare, c):
	"""True if the stop shown by the core is the one sent by commands. The core notes it at the latest with
	them (at "Go to satellite" even earlier, at the reference agreement); a stop noted later belongs to a
	new core move (e.g., program put back on exit), which truly arrived and remains "arrived"."""
	oprire_ms = c.get("ultima_oprire_ms", -1)
	if not 0 <= oprire_ms <= MILISECUNDE_DUPA_SOSIRE + 1000:
		return False
	try:
		nucleu_ms = int(_sec().hdsRotorStoppedMs(stare["slot"]))
	except Exception:
		return True
	return nucleu_ms < 0 or nucleu_ms + MARJA_OPRIRE_MS >= oprire_ms


def _pozitiaNestiuta(stare, text):
	"""Position no longer results from departure and target (motor was stopped or moved by hand): no estimated position,
	no percentage, no degrees and seconds remaining; `curent_text` says why, and screen and page write "unknown"."""
	stare["pozitie_grade"] = None
	stare["procent"] = -1
	stare["grade_ramase"] = None
	stare["secunde_ramase"] = None
	stare["intarziat"] = False
	stare["alunecare"] = False
	stare["curent_text"] = text


def _stareNucleu():
	stare = {
		"activ": False,
		"se_misca": False,
		"a_ajuns": False,
		"slot": -1,
		"estimat": True,
		"de_la_orbital": -1,
		"la_orbital": -1,
		"de_la_grade": None,
		"la_grade": None,
		"de_la_nume": "",
		"la_nume": "",
		"pozitie_grade": None,
		"directie": "",
		"grade_total": None,
		"grade_ramase": None,
		"procent": -1,
		"secunde_trecute": 0,
		"secunde_estimate": None,
		"secunde_ramase": None,
		"comanda": "",
		"comanda_text": "",
		"unghi_motor": None,
		"semnal_prins": False,
		"semnal_stiut": False,
		"stare_text": "",
		"manual": False,
		"actiune": "",
		"oprire_automata_s": None,
		"comenzi": {},
		"curent_text": "",
		# where degrees and time come from
		"unghi_real": False,          # True = motor degrees (USALS, from tuner coordinates); False = orbital
		"grade_orbitale": None,       # difference of orbital positions, for comparison
		"unghi_motor_de_la": None,    # motor angle at departure (degrees, east positive), when known
		"viteza": None,               # motor degrees per second used for this move
		"viteza_invatata": False,     # False = assumed (no move measured yet on this motor)
		"mutari_masurate": 0,         # how many movements measured in the direction of this movement
		"viteza_text": "",
		"intarziat": False,           # predicted time has passed and signal has not yet arrived
		"alunecare": False,           # after arrival, how the bar and antenna smoothly reach the end (screen beats more often)
		"sosire": "",                 # “signal”, “no signal”, “other” (stop that is not arrival) or “” (unknown)
		# unknown departure and core waiting
		"plecare_nestiuta": False,    # target is known, departure is not (after startup, flash, a forgotten position)
		"secunde_maxime": None,       # core's maximum time for this move (mrt), when known
		"fara_semnal_la_sosire": False,  # stopped without signal (hdsRotorArrived = 1) and signal is still not there
		"asteptare_trecuta": False,   # core waited the full maximum time and signal did not arrive
		"ramas_text": "",             # line below the bar, when degrees and seconds remaining cannot be said
		# unknown departure, estimated (MOT1, 0.8.0): keys above remain -1 / null ("unknown"), and the drawing and bar
		# use these, marked as estimated
		"plecare_estimata_orbital": -1,  # last position caught with signal (HdsMotorPozitie.pozitieConfirmata), -1 = none
		"plecare_estimata_grade": None,
		"pozitie_estimata_grade": None,  # position on the path, from estimated departure to target, by motor speed
		"procent_estimat": -1,           # bar: from estimated path or, without departure, from time (at most maximum time)
		"tacut": False,                  # target = last confirmed position: safety move, no automatic panel
	}
	sec = _sec()
	if sec is None:
		return stare

	try:
		se_misca = bool(sec.isRotorMoving())
	except Exception:
		return stare

	try:
		slot = int(sec.hdsRotorMovingSlot())
	except Exception:
		# old image motor, without our functions: we show at least that it is moving
		stare["se_misca"] = se_misca
		stare["activ"] = se_misca
		stare["stare_text"] = _("Antena se roteste") if se_misca else ""
		return stare

	de_cand = -1
	if slot < 0:
		# not moving now: we show the last move for a few more seconds, so it can be seen that it arrived
		slot = _ultimulSlot(sec)
		if slot < 0:
			return stare
		try:
			de_cand = int(sec.hdsRotorStoppedMs(slot))
		except Exception:
			return stare
		if de_cand < 0 or de_cand > max(MILISECUNDE_DUPA_SOSIRE, MILISECUNDE_INDEMN_CABLU):
			return stare
		stare["a_ajuns"] = True

	stare["slot"] = slot
	stare["se_misca"] = se_misca and not stare["a_ajuns"]
	stare["activ"] = True

	try:
		de_la = int(sec.hdsRotorFromOrbital(slot))
		la = int(sec.hdsRotorToOrbital(slot))
		comanda = int(sec.hdsRotorCmd(slot))
		gotoxx = bool(sec.hdsRotorUsesGotoxx(slot))
		trecut_ms = int(sec.hdsRotorElapsedMs(slot))
	except Exception:
		stare["stare_text"] = _("Antena se roteste")
		return stare

	stare["de_la_orbital"] = de_la
	stare["la_orbital"] = la
	stare["secunde_trecute"] = max(0, trecut_ms) / 1000.0 if trecut_ms >= 0 else 0.0

	if la >= 0:
		stare["la_grade"] = orbitalToDegrees(la)
		stare["la_nume"] = _numeSatelit(la)
	if de_la >= 0:
		stare["de_la_grade"] = orbitalToDegrees(de_la)
		stare["de_la_nume"] = _numeSatelit(de_la)

	if comanda >= 0:
		if gotoxx:
			stare["comanda"] = "6E"
			stare["comanda_text"] = "E0 31 6E %02X %02X" % ((comanda >> 8) & 0xFF, comanda & 0xFF)
			stare["unghi_motor"] = _unghiDinComanda(comanda)
		else:
			stare["comanda"] = "6B"
			stare["comanda_text"] = "E0 31 6B %02X" % (comanda & 0xFF)

	secunde_max = _secundeMaxime(sec, slot)
	stare["secunde_maxime"] = secunde_max if secunde_max > 0 else None
	if de_la >= 0 and la >= 0:
		_miscareCunoscuta(sec, stare, slot, de_la, la, comanda, gotoxx, trecut_ms, de_cand)
	elif la >= 0:
		# departure is not known (after receiver startup, after flash, after a forgotten position): we do not draw between two points,
		# we do not invent a percentage and we do not say the antenna is rotating
		stare["pozitie_grade"] = None
		stare["plecare_nestiuta"] = True
		if stare["a_ajuns"]:
			stare["sosire"] = {0: "alta", 1: "fara semnal", 2: "semnal"}.get(_semnSosire(sec, slot), "")

	stare["semnal_prins"], stare["semnal_stiut"] = _semnalPrins()
	if stare["semnal_prins"] and not _serviciuPeTinta(slot, la):
		stare["semnal_prins"], stare["semnal_stiut"] = False, False

	_faptele(stare, trecut_ms)
	if stare["plecare_nestiuta"]:
		_plecareEstimata(stare, slot)
	stare["stare_text"] = _textStare(stare)
	indemnCablu(stare, de_cand)
	if stare["a_ajuns"] and de_cand > MILISECUNDE_DUPA_SOSIRE and not stare["indemn_cablu"]:
		stare["activ"] = False
	return stare


def _canalTv():
	try:
		import NavigationInstance
		ref = NavigationInstance.instance.getCurrentlyPlayingServiceOrGroup()
		return ref.toString() if ref else None
	except Exception:
		return None


def indemnCablu(stare, de_cand, acum_ms=None, canal=None):
	"""CABLE (top): after full maximum time without signal, once per channel, the title says to check the
	cable (`indemn_cablu` = True). The same move read again (TV and web page) keeps the reminder."""
	stare["indemn_cablu"] = False
	if not (stare.get("a_ajuns") and stare.get("asteptare_trecuta")) or de_cand is None or de_cand < 0:
		return
	acum = int(time.monotonic() * 1000) if acum_ms is None else acum_ms
	oprita = acum - de_cand
	cheie = canal if canal is not None else _canalTv()
	if not cheie:
		cheie = "%s:%s" % (stare.get("slot"), stare.get("la_orbital"))
	vazut = _INDEMNURI.get(cheie)
	if vazut is None:
		_INDEMNURI[cheie] = oprita
	elif abs(vazut - oprita) > MARJA_INDEMN_MS:
		return
	stare["indemn_cablu"] = True
	stare["stare_text"] = _("Fără semnal: verifică cablul antenei")


def _faptele(stare, trecut_ms):
	"""What can be said without assumptions:
	- stopped without signal (hdsRotorArrived = 1) and signal is still not there: where the antenna is is unknown; if the full
	  core maximum time has passed, `asteptare_trecuta`. No percentage, no antenna drawn, only how long it waited;
	- moving with unknown departure: command has left, departure is unknown, so neither is how long it takes (percentage
	  -1, time None); only the ceiling is said: at most how much is left until the core's maximum time (calculated from learned
	  speed, Components/HdsMotorPlafon.py)."""
	maxim = stare["secunde_maxime"]
	if stare["a_ajuns"]:
		if stare["sosire"] == "alta":
			# A zap or standby interrupted the move. No timeout or cable warning.
			stare["semnal_prins"], stare["semnal_stiut"] = False, False
			stare["fara_semnal_la_sosire"] = True
			_pozitiaNestiuta(stare, _("Poziția nu se știe după oprire"))
		elif stare["sosire"] == "fara semnal" and not (stare["semnal_stiut"] and stare["semnal_prins"]):
			stare["fara_semnal_la_sosire"] = True
			stare["asteptare_trecuta"] = maxim is not None and trecut_ms >= maxim * 1000
			_pozitiaNestiuta(stare, _("Poziția antenei nu se știe"))
			stare["ramas_text"] = _("Fără semnal după %s de așteptare") % secundeText(max(0, trecut_ms) / 1000.0)
		return
	if stare["plecare_nestiuta"]:
		# without departure there is no path: no percentage, no estimated time and no position on the path, however it might
		# have arrived here (/api/motor must say "unknown", -1 / null)
		stare["procent"] = -1
		stare["secunde_estimate"] = None
		stare["secunde_ramase"] = None
		stare["grade_ramase"] = None
		stare["pozitie_grade"] = None
	if stare["plecare_nestiuta"] and stare["se_misca"]:
		# a single calm sentence (MOT1, 26.11 22:29: "looks like error"); the "Now" line is filled by the estimated departure, if any
		ramase = None if maxim is None else maxim - stare["secunde_trecute"]
		# how long it takes is unknown; only the core ceiling (maximum move time) is said, when it has it
		if ramase is not None and ramase >= 1:
			stare["ramas_text"] = _("Poziția de dinainte nu e cunoscută; mutarea poate dura până la %s") % secundeText(ramase)
		else:
			stare["ramas_text"] = _("Poziția de dinainte nu e cunoscută; se așteaptă semnalul")


# target equals last confirmed position: move is silent until the end (on .129, 26.11, signal arrived 15-77 s after
# commands to the position where the antenna already was); if it ends without signal, the usual message (cable) appears


def _pozitieConfirmata(slot):
	"""HdsMotorPozitie.pozitieConfirmata without import (module is loaded by automatic panel); -1 when missing"""
	m = sys.modules.get("Components.HdsMotorPozitie")
	f = getattr(m, "pozitieConfirmata", None) if m is not None else None
	try:
		return int(f(slot)) if f is not None else -1
	except Exception:
		return -1


def _plecareEstimata(stare, slot):
	"""Unknown departure (MOT1): old keys remain "unknown"; here we put what can be estimated, marked as estimated.
	- target = last position caught with signal: safety move, `tacut` the whole move (and upon arrival with signal);
	- another confirmed position: estimated departure from there, position on the path and bar based on motor speed
	  (HdsMotorViteza: drumMotor, predicts, parts; without learning, the move does not enter speed);
	- nothing known (or assumption failed): bar based on time, from kernel maximum time (secunde_maxime)."""
	la = stare["la_orbital"]
	trecut = stare["secunde_trecute"]
	confirmat = _pozitieConfirmata(slot)
	if confirmat >= 0 and confirmat == la:
		if not stare.get("fara_semnal_la_sosire"):
			stare["tacut"] = True
		confirmat = -1   # departure = target yields no path to draw
	if confirmat >= 0 and stare["se_misca"]:
		try:
			loc = _coordonate(slot)
		except Exception:
			loc = None
		try:
			grade, directie, unghiuri = V.drumMotor(confirmat, la, loc)
			prezis = V.calibrare().prezice(slot, grade, directie)
			p = V.parti(prezis, trecut)
			stare["plecare_estimata_orbital"] = confirmat
			stare["plecare_estimata_grade"] = orbitalToDegrees(confirmat)
			stare["pozitie_estimata_grade"] = round(V.orbitalLa(confirmat, la, loc, unghiuri, p["drum"]), 3)
			stare["procent_estimat"] = max(0, min(99, int(round(p["timp"] * 100))))
			return
		except Exception:
			pass
	maxim = stare["secunde_maxime"]
	if stare["se_misca"] and maxim:
		stare["procent_estimat"] = max(0, min(99, int(round(100.0 * trecut / maxim))))


def _faraFapteleNucleului(stare):
	"""a command movement (step, stop, memorized position): the texts above were those of the last kernel movement"""
	stare["plecare_nestiuta"] = False
	stare["tacut"] = False
	stare["plecare_estimata_orbital"] = -1
	stare["plecare_estimata_grade"] = None
	stare["pozitie_estimata_grade"] = None
	stare["procent_estimat"] = -1
	stare["fara_semnal_la_sosire"] = False
	stare["asteptare_trecuta"] = False
	stare["ramas_text"] = ""


def _secundeMaxime(sec, slot):
	"""kernel maximum time for slot movement (mrt, sec.cpp:852-866), -1 if unknown"""
	try:
		return int(sec.hdsRotorSeconds(slot))
	except Exception:
		return -1


def _tinereMs(sec, slot):
	"""how long the kernel keeps 18 V after command (target on 13 V), 0 = none or an image without function"""
	try:
		return max(0, int(sec.hdsRotorTinereMs(slot)))
	except Exception:
		return 0


def _semnSosire(sec, slot):
	"""hdsRotorArrived: 2 = stopped after signal, 1 = stopped by sequence without signal, 0 =
	stopped otherwise (standby, zap in progress, our stop, including manual commands from "Antenna rotation", which stop via
	setRotorMoving); None on an image without this function (then nothing is learned)"""
	try:
		return int(sec.hdsRotorArrived(slot))
	except Exception:
		return None


def _coordonate(slot):
	from Components import HdsMotorTuner
	return HdsMotorTuner.coordonateUsalsNumere(slot)


def _miscareCunoscuta(sec, stare, slot, de_la, la, comanda, gotoxx, trecut_ms, oprit_ms):
	"""Departure and target are known: path in motor degrees, frozen prediction of the move (HdsMotorViteza.movement),
	learning once after stop (HdsMotorViteza.judge) and what is shown: percentage of time, position in path, remaining,
	smooth sliding after arrival. The same figures reach the screen and the web."""
	secunde_max = _secundeMaxime(sec, slot)
	oprit = stare["a_ajuns"]
	tinere_ms = _tinereMs(sec, slot)
	e = V.miscare(slot, de_la, la, comanda, 1 if gotoxx else 0, secunde_max, trecut_ms, oprit_ms if oprit else -1,
		_coordonate, tinere_ms)
	stare["tinere_18v_ms"] = tinere_ms
	if oprit:
		semn = _semnSosire(sec, slot)
		stare["sosire"] = {0: "alta", 1: "fara semnal", 2: "semnal"}.get(semn, "")
		V.judeca(e, semn, max(0, trecut_ms), secunde_max)
	prezis = e["prezis"]
	diferenta = _diferentaScurta(de_la, la)
	stare["directie"] = "" if diferenta == 0 else ("est" if diferenta > 0 else "vest")
	stare["grade_orbitale"] = abs(diferenta) / 10.0
	stare["grade_total"] = round(e["grade"], 2)
	stare["unghi_real"] = e["unghiuri"] is not None
	if e["unghiuri"] is not None:
		stare["unghi_motor_de_la"] = round(e["unghiuri"][0], 2)
	stare["secunde_estimate"] = prezis["T"]
	stare["viteza"] = prezis["viteza"]
	stare["viteza_invatata"] = prezis["invatata"]
	stare["mutari_masurate"] = prezis["masurate"]
	stare["viteza_text"] = V.vitezaText(prezis)
	p = V.parti(prezis, stare["secunde_trecute"], oprit_ms / 1000.0 if oprit else None)
	procent = int(round(p["timp"] * 100))
	if stare["se_misca"]:
		procent = min(procent, 99)   # while the motor is moving we never say "ready"
	stare["procent"] = max(0, min(100, procent))
	stare["pozitie_grade"] = round(V.orbitalLa(de_la, la, e["coordonate"], e["unghiuri"], p["drum"]), 3)
	stare["grade_ramase"] = round(e["grade"] * (1.0 - p["drum"]), 1)
	stare["secunde_ramase"] = p["secunde_ramase"]
	stare["intarziat"] = p["intarziat"]
	stare["alunecare"] = p["alunecare"]


def _ultimulSlot(sec):
	"""the slot that moved most recently (shortest time since stop)"""
	gasit, cel_mai_recent = -1, None
	for slot in range(_numarSloturi()):
		try:
			if not sec.hdsRotorInfoValid(slot):
				continue
			de_cand = int(sec.hdsRotorStoppedMs(slot))
		except Exception:
			return -1
		if de_cand < 0:
			continue
		if cel_mai_recent is None or de_cand < cel_mai_recent:
			cel_mai_recent, gasit = de_cand, slot
	return gasit


def _numarSloturi():
	"""PRF0212C: receiver tuners (NimManager.nim_slots); kernel keeps motor state only for them. Until now
	_lastSlot asked kernel 32 times (two calls per slot) at every stareMotor() without movement; without
	NimManager, 32 as before."""
	try:
		from Components.NimManager import nimmanager
		n = len(nimmanager.nim_slots)
		return n if 0 < n <= 32 else 32
	except Exception:
		return 32


def _unghiDinComanda(valoare):
	"""motor angle from command 6E value, with the table from sec.cpp (tenths in sixteenths)"""
	from Components.DishMath import GOTOX_TABLE
	intreg = (valoare >> 4) & 0xFF
	jos = valoare & 0x0F
	zecime = GOTOX_TABLE.index(jos) if jos in GOTOX_TABLE else 0
	grade = intreg + zecime / 10.0
	return grade if (valoare & 0xF000) == 0xE000 else -grade


def _textStare(stare):
	if stare["a_ajuns"]:
		if stare.get("sosire") == "alta":
			return _("Motorul s-a oprit")
		if stare.get("fara_semnal_la_sosire"):
			# only what was measured: the kernel waited the entire maximum time (or the motor stopped due to current) and the signal did not
			# arrive; whether the antenna reached it is unknown
			if stare.get("asteptare_trecuta"):
				return _("Timpul de așteptare a trecut, fără semnal")
			return _("Motorul s-a oprit, fără semnal")
		if stare["semnal_stiut"]:
			return _("Antena a ajuns, semnal recepționat") if stare["semnal_prins"] else _("Antena a ajuns, inca fara semnal")
		return _("Antena a ajuns")
	if stare.get("plecare_nestiuta"):
		# departure is unknown: we calmly state where the antenna is going (MOT1), without "command" and without "unknown"
		if stare.get("la_grade") is not None:
			return _("Antena se mută pe %s") % HdsGrade.pozitie(stare["la_grade"])
		return _("Antena se mută")
	if stare["directie"] == "est":
		return _("Antena se roteste spre est")
	if stare["directie"] == "vest":
		return _("Antena se roteste spre vest")
	return _("Antena se roteste")


def secundeText(secunde):
	if secunde is None:
		return _("necunoscut")
	secunde = int(round(secunde))
	if secunde < 60:
		return _("%d s") % secunde
	return _("%d min %d s") % (secunde // 60, secunde % 60)


def istoricTinta(stare):
	"""Last signal caught by this receiver on the position the antenna is moving towards (Components/HdsIstoricSemnal.py), for
	the motor screen and antenna page; u"" when the position is unknown or history is empty."""
	grade = stare.get("la_grade")
	if grade is None:
		grade = stare.get("pozitie_grade")
	if grade is None:
		return u""
	try:
		from Components import HdsIstoricSemnal as I
		poz = int(round(float(grade) * 10)) % 3600
		ist = I.istoric()
		if not ist.stiut():
			return u""
		return u"%s: %s" % (HdsGrade.pozitie(grade), I.text_istoric(ist.pozitie(poz)))
	except Exception:
		return u""


def boltaJson(stare):
	"""entire arc for the /motor web page, or None: scale, ends (angle and label), south, limits and angles of departure,
	target, current position and satellites with channels (with "outside")"""
	b = boltaVizibila(stare.get("slot"))
	if b is None:
		return None

	def unghi(grade):
		if grade is None:
			return None
		u, _afara = unghiPeBolta(grade, b)
		return round(u, 2) if u is not None else None

	cu_canale = pozitiiCuCanale()
	sateliti = []
	for orbital, grade in satelitiPeArc(stare.get("slot")):
		if orbital not in cu_canale or orbital in (stare.get("de_la_orbital"), stare.get("la_orbital")):
			continue
		u, afara = unghiPeBolta(grade, b)
		if u is not None:
			sateliti.append({"orbital": orbital, "unghi": round(u, 2), "afara": bool(afara)})
	return {"a": round(b["a"], 2), "unghi_vest": round(b["unghi_vest"], 2), "unghi_est": round(b["unghi_est"], 2),
		"vest_scurt": HdsGrade.pozitie(b["grade_vest"]), "est_scurt": HdsGrade.pozitie(b["grade_est"]),
		"sud_scurt": HdsGrade.pozitie(b["sud"]),
		"limita_vest": round(b["limita_vest"], 2) if b["limita_vest"] is not None else None,
		"limita_est": round(b["limita_est"], 2) if b["limita_est"] is not None else None,
		"de_la": unghi(stare.get("de_la_grade")), "la": unghi(stare.get("la_grade")), "acum": unghi(stare.get("pozitie_grade")),
		# unknown departure: estimated departure and position (MOT1), for the page's animation
		"de_la_estimat": unghi(stare.get("plecare_estimata_grade")), "acum_estimat": unghi(stare.get("pozitie_estimata_grade")),
		"sateliti": sateliti}


# Keep just one static frame, shared by the menu and web polls. No bitmap or timer.
_repaus_desen = None


def desenRepaus():
	"""Read the selected motor even before the first command. Keep live movement fields untouched."""
	global _repaus_desen
	from Components import HdsLocul, HdsMotorComenzi as C
	c = C.comenzi()
	slot = c._slotAles()
	poz = c.pozitieAntena(slot)
	info = C.limiteInfo(slot, c.limite) if slot is not None else {}
	limite = tuple((info.get(k) or {}).get("orbital") if info.get("stare") == "pornite" else None
		for k in ("vest", "est"))
	loc = HdsLocul.locul()
	spate = desenDinSpate()[0]
	lista = satelitiPeArc(slot)
	canale = pozitiiCuCanale()
	cheie = (slot, poz, limite, loc, spate, elevatieDesen(), lista, canale)
	if _repaus_desen is not None and _repaus_desen[0] == cheie:
		return _repaus_desen[1]

	# Without site coordinates use orbital longitude, not a fictional USALS site.
	b = boltaVizibila(slot) if loc is not None else None
	def unghi(grade):
		return unghiPeBolta(grade, b) if b else (grade, False)

	grade = orbitalToDegrees(poz) if poz is not None else None
	acum = unghi(grade)[0] if grade is not None else None
	sateliti = []
	for orbital, g in lista:
		if orbital == poz or (canale and orbital not in canale):
			continue
		u, afara = unghi(g)
		if u is not None:
			sateliti.append({"orbital": orbital, "unghi": round(u, 2), "afara": afara})
	bolta = {"a": b["a"] if b else 180.0, "acum": acum, "sateliti": sateliti}
	for parte, orbital in zip(("vest", "est"), limite):
		limita = "limita_" + parte
		bolta[limita] = None
		if orbital is not None and 0 <= orbital < 3600:
			g = orbitalToDegrees(orbital)
			bolta[limita] = unghi(g)[0]
			bolta[limita + "_scurt"] = HdsGrade.pozitie(g)
		if b:
			bolta[parte + "_scurt"] = HdsGrade.pozitie(b["grade_" + parte])
	if b:
		bolta["sud_scurt"] = HdsGrade.pozitie(b["sud"])
	desen = {"slot": slot, "pozitie_grade": grade, "din_spate": spate, "bolta": bolta,
		"la_scurt": HdsGrade.pozitie(grade) if grade is not None else "",
		"sat_text": _("Satelit curent: %s") % C.satelitText(poz) if poz is not None else ""}
	_repaus_desen = cheie, desen
	return desen


def stareJson():
	"""same state, with simple numbers, for the web interface (no enigma objects)"""
	stare = stareMotor()
	iesire = {}
	for cheie, valoare in stare.items():
		if isinstance(valoare, float):
			iesire[cheie] = round(valoare, 2)
		else:
			iesire[cheie] = valoare
	iesire["de_la_text"] = gradeText(stare["de_la_grade"])
	iesire["la_text"] = gradeText(stare["la_grade"])
	iesire["pozitie_text"] = gradeText(stare["pozitie_grade"])
	# labels next to points on the arc, same as on TV (Screens/HdsDishMotor.py, gradeScurt): page no longer
	# writes them alone
	iesire["de_la_scurt"] = HdsGrade.pozitie(stare["de_la_grade"]) if stare["de_la_grade"] is not None else ""
	iesire["la_scurt"] = HdsGrade.pozitie(stare["la_grade"]) if stare["la_grade"] is not None else ""
	# unknown departure, estimated (MOT1): ready-made texts, as on the TV
	pe = stare.get("plecare_estimata_grade")
	iesire["plecare_estimata_text"] = gradeText(pe) if pe is not None else ""
	iesire["plecare_estimata_scurt"] = HdsGrade.pozitie(pe) if pe is not None else ""
	ae = stare.get("pozitie_estimata_grade")
	iesire["pozitie_estimata_text"] = gradeText(ae) if ae is not None else ""
	# tuner satellites, for the points on the arc in the page drawing (digits only, no names)
	iesire["sateliti"] = [{"orbital": o, "grade": g} for o, g in satelitiPeArc(stare["slot"])] if stare["activ"] else []
	# drawing seen from behind the antenna (same setting as on the TV) and south (location longitude) for the curve peak
	iesire["din_spate"], iesire["sud_grade"] = desenDinSpate()
	# entire arc (same as on the TV, Screens/HdsDishMotor.py): motor angles, pre-calculated, so the page does not
	# repeat USALS formulas
	iesire["bolta"] = boltaJson(stare) if stare.get("activ") else None
	if not stare.get("activ"):
		iesire["repaus"] = desenRepaus()
	# only here (antenna web page), not in stareMotor (TV)
	iesire["readucere"] = _readucere()
	# signal history on the target position, same row as on the TV (Screens/HdsDishMotor.py)
	iesire["istoric_text"] = istoricTinta(stare) if stare.get("activ") else u""
	if iesire["readucere"].get("activa"):
		iesire["readucere"]["sat_text"] = gradeText(orbitalToDegrees(iesire["readucere"]["sat"]))
	return iesire
