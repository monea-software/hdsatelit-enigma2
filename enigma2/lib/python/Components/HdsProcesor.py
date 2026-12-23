# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsProcesor.py: processor operating mode (frequency ceiling), thermal guard and reads for the "Processor"
# screen (Screens/HdsProcesor.py), web page /cpu (HdsWebControl/procesor_web.py), "Information" and bar.
#
# What changes: only scaling_max_freq from the cpufreq policy (a single policy for all cores on Hi3798MV200). The governor
# (interactive, with values set by the manufacturer script) remains as is: it chooses the step based on load, under the
# ceiling. Steps are read from scaling_available_frequencies, not written in code.
#
# Modes (config.hds_procesor.mod): normal
#   manufacturer ceiling ("echo N > .../scaling_max_freq" row from /lib/modules/*/extra/load); below 95 °C nothing is
#                written as long as nothing has been written in this receiver boot; cool at most 800 MHz;
#   performance highest step tested
#   while T < PERF_COBORARE (85 °C); at T >= 85 it drops directly to the lowest processor step (from scaling_available_frequencies)
#                and climbs back all at once, only after T has stayed PERF_RACIRE_S (60 s) at PERF_URCARE (78 °C) or
#                below it; automatic scale up / manufacturer / cool: drop at 80 and 88 °C,
#   climb one step at threshold - 6 °C, after 60 s. Steps above the manufacturer ceiling are used only up to the
#                step written
# in TESTED (/etc/enigma2), the mark placed after the thermal test on the receiver. Without mark: performance does not
# exist, automatic starts from the manufacturer ceiling. Common guard (all modes, and normal): at T >= 95 °C the ceiling
# drops to 600 MHz; returns after 60 s at T <= 88 °C. In performance, the thermal step is lower anyway, so the common
# guard changes nothing there. Dropping requires 2 consecutive reads above the threshold (an
# isolated read peak does not count); climbing is slow. Without valid temperature 15 s, the ceiling does not exceed
# the manufacturer's (in performance and another URCARE_DUPA_S after the temperature returns). As long as the
# driver guard ("Temp Control is ..." from pm_cpu) is not in the normal state, it does not climb. Thresholds
# of performance are grouped in PERF_*, so they can be easily moved after the thermal test; the others are provisional.
#
# Application: the "hds-procesor" thread reads every PERIOADA_S seconds (pm_cpu and scaling_max_freq, ~1,2 ms)
# and writes the ceiling only when the decision changes. If the read ceiling differs from the last written one
# (another program or the driver guard changed it), it does not rewrite for ALTCINEVA_S seconds. Writes to sysfs are in
# RAM. Also at each step, a read from /proc/stat: processor used between two steps (folositRecent), for "CPU Load"
# on opening. FABRICANT_RAM (/var/run, tmpfs) keeps the ceiling found at the first module start in this receiver boot
# and the "I wrote" mark, so an interface restart does not take our value as the manufacturer's.
# On clean exit of enigma2 (laOprire) the manufacturer ceiling is restored, only if something was written.
#
# Safe boot (modes that can exceed the manufacturer ceiling): for the first PORNIRE_SIGURA_S seconds the ceiling remains the
# manufacturer's. When the ceiling exceeds the manufacturer's for the first time, TEST (/etc/enigma2) receives boot_id and
# a counter; on clean exit it is deleted. At boot, a TEST with a different boot_id means a receiver boot ended uncleanly with
# the processor accelerated; at OPRIRI_NECURATE in a row the saved accelerated mode switches to normal. Switching to a mode that
# does not accelerate deletes TEST (the boot no longer ends with the processor accelerated).
#
# Setting choices are made once, at interface boot, after the receiver (cpufreq, steps, test mark, sensor); the screen,
# web page and seteazaMod use the same choices. Sensor lost after boot is handled by the guard (fara_temp).
# A saved mode that is not among the choices remains saved until the user changes it (ConfigModProcesor).
#
# The thread calls nothing from enigma2: it reads and writes files. Screen messages pass through a queue emptied
# by a eTimer from the main thread. The file imports nothing from enigma2 on load: PC tests use it directly, with
# ROOT pointing to a fake tree.
#
# Screen messages: "warmed up" at entry into common guard or performance thermal step, at most once per MESAJ_PAUZA_S
# (a receiver that climbs and drops often on the threshold does not fill the screen); "cooled down" at ceiling
# return, only after a "warmed up" shown. The thermal interval opens and closes even when the ceiling is already the
# decided one (a crashed enigma2 process left it or another program set it), not only on a write. "Processor"
# screen and web page say "cooled down" for another RACIT_ARATAT_S after return. The last message clock stays
# in FABRICANT_RAM (the monotonic clock is the system's, so it persists across an interface restart). In the screen
# message queue, "cooled down" removes an unshown "warmed up" (the episode ended); in standby nothing is shown.
#
# History for graph ("Processor" screen and web page): at each step, the thread puts temperature, frequency and
# mode in History, a circular buffer with at most ISTORIC_MINUTE completed minutes and the current minute (highest
# temperature of the minute, its average, frequency average, if the processor was slowed by heat and the mode). At each
# completed minute the thread writes the minutes to ISTORIC_RAM (/var/run, tmpfs, nothing on eMMC); prepare() reads
# them back when boot_id is the same, so the time remains across an interface restart and starts again only at
# receiver reboot. istoricGrafic() gives the points, time chunks of each mode with their thresholds, scale,
# threshold lines and times below the graph; desenGrafic() performs drawing operations for eCanvas (TV); the web page
# draws them in SVG.

import glob
import io
import math
import os
import re
import sys
import threading
import time
from collections import deque

RADACINA = os.environ.get("HDS_PROCESOR_RADACINA", "/")

CPUFREQ = "/sys/devices/system/cpu/cpu0/cpufreq"
PM_CPU = ("/proc/msp/pm_cpu", "/proc/hisi/msp/pm_cpu")
PM_TEMP = ("/proc/msp/pm_temp", "/proc/hisi/msp/pm_temp")
TERMICE = ("/sys/class/thermal/thermal_zone0/temp", "/sys/devices/virtual/thermal/thermal_zone0/temp")
TEMPERATURA_PLACA = "/proc/stb/fp/temp_sensor"
SCRIPT_LOAD = "/lib/modules/*/extra/load"
STAT = "/proc/stat"
BOOT_ID = "/proc/sys/kernel/random/boot_id"
FABRICANT_RAM = "/var/run/hds-procesor.fabricant"
ISTORIC_RAM = "/var/run/hds-procesor.istoric"   # completed graph minutes (tmpfs), across an interface restart
PROBA = "/etc/enigma2/hds-procesor.proba"
PROBAT = "/etc/enigma2/hds-procesor.probat"     # highest step heat-tested, in kHz (read-only)
JURNAL = "/home/root/logs/hds-procesor.log"
JURNAL_RANDURI = 200
JURNAL_TAIERE_OCTETI = 24 * 1024
JURNAL_PE_PORNIRE = 50          # rows written to disk by an enigma2 process, so a receiver at the limit does not write often

MODURI = ("automat", "racoros", "normal", "performanta")
MODURI_ACCELERATE = ("automat", "performanta")
IMPLICIT = "normal"

PERIOADA_S = 5
PORNIRE_SIGURA_S = 180
URCARE_DUPA_S = 60
FARA_TEMP_S = 15
ALTCINEVA_S = 300
CITIRI_COBORARE = 2
OPRIRI_NECURATE = 2
TEMP_MIN = 1
TEMP_MAX = 125

# performance: thresholds (°C) and how long it must stay cooled, from heat test on Hi3798MV200: at 1600 MHz
# under 4-core load 95 °C in ~80 s; in normal use (HD and 4K channels, channel changes) 71-76 °C; cooling at 400
# MHz stops on a 75 °C plateau. Rising is therefore above what the receiver reaches in normal use.
PERF_COBORARE = 85          # from here the limit drops to the lowest processor step
PERF_URCARE = 78            # and rises back, to the highest tested step, only after cooling down to here
PERF_RACIRE_S = 60          # consecutive seconds at PERF_URCARE or below it

# other thresholds (°C), provisional until heat test
RACOROS_KHZ = 800000
PAZA_KHZ = 600000
AUTO_COBORARE = (80, 88)
HISTEREZIS = {"automat": 6}     # automaton rise: step threshold minus that much
PAZA_COBORARE = 95
PAZA_URCARE = 88
TEMP_GALBEN = 80

MESAJ_PAUZA_S = 300         # between two "heated up" messages on screen (under load drops come every ~5-7 minutes)
RACIT_ARATAT_S = 300        # how long the screen and page say "cooled down" after limit return

# the graph: history from RAM and its choices
ISTORIC_MINUTE = 60         # completed minutes kept in buffer (graph shows at most the last hour)
GRAFIC_MINUTE = (60, 30)    # graph choices, in minutes; the first is the default
GRAFIC_JOS = 50             # scale starts from 50 °C, lower only if temperature drops there
GRAFIC_SUS_MAX = 130
CEAS_POTRIVIT = 1577836800  # 2020-01-01: below it the receiver clock is not set yet (below graph: "X min" instead of time)
MOTIVE_CALDURA = ("paza", "caldura", "driver")   # ceiling kept low by heat (yellow frequency bar)

# reasons for the current limit; order gives priority in case of a tie
MOTIVE = ("paza", "fara_temp", "caldura", "pornire_sigura", "altcineva", "driver", "")


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: text is translated at display."""
	return text


NUME = {
	"automat": N_("Automat"),
	"racoros": N_("Răcoros"),
	"normal": N_("Normal (ca de la fabricant)"),
	"performanta": N_("Performanță"),
}

NUME_SCURT = {
	"automat": N_("Automat"),
	"racoros": N_("Răcoros"),
	"normal": N_("Normal"),
	"performanta": N_("Performanță"),
}


def monotonic():
	return time.monotonic()


def _jurnal(text):
	print("[HdsProcesor] %s" % text)


# ---------------------------------------------------------------- files

def cale(c):
	"""True path: exactly as on the receiver, or under ROOT (fake tree for tests and emulator)."""
	if not RADACINA or RADACINA == "/":
		return c
	return os.path.join(RADACINA, c.lstrip("/"))


def _procFundal(functie, *argumente):
	# driver files (/proc/msp, /proc/hisi), read from the main thread: via background thread
	# (Components/HdsProcFundal.py); without module (PC tests), directly.
	try:
		from Components import HdsProcFundal
	except Exception:
		return functie(*argumente)
	return HdsProcFundal.citeste(functie, *argumente)


def _citeste_direct(c, maxim=16384):
	try:
		with io.open(cale(c), "r", encoding="utf-8", errors="replace") as f:
			return f.read(maxim)
	except (IOError, OSError):
		return None


def _citeste(c, maxim=16384):
	"""As _citeste_direct; driver files (/proc/msp, /proc/hisi) are read on the background thread."""
	return _procFundal(_citeste_direct, c, maxim)


def _intreg(valoare, implicit=0):
	try:
		return int(str(valoare).strip())
	except (TypeError, ValueError):
		return implicit


def _scrieAtomic(c, text):
	"""Writes to c.new and moves over c; returns True if successful."""
	real = cale(c)
	nou = real + ".nou"
	try:
		with io.open(nou, "w", encoding="utf-8") as f:
			f.write(text)
		os.replace(nou, real)
		return True
	except (IOError, OSError):
		try:
			os.remove(nou)
		except OSError:
			pass
		return False


def _sterge(c):
	try:
		os.remove(cale(c))
		return True
	except OSError:
		return False


def citesteCheiValori(c):
	text = _citeste(c, 4096)
	if text is None:
		return None
	d = {}
	for rand in text.splitlines():
		cheie, semn, valoare = rand.partition("=")
		if semn:
			d[cheie.strip()] = valoare.strip()
	return d


def textCheiValori(d):
	return "".join("%s=%s\n" % (k, d[k]) for k in sorted(d))


# ---------------------------------------------------------------- reading texts (functions without side effects)

_RE_TEMP = re.compile(r"temperature\s*=\s*(-?\d+)", re.I)
_RE_VOLT = re.compile(r"current\s+volt\s*=\s*(\d+)", re.I)
_RE_FREQ = re.compile(r"freq\s*=\s*(\d+)\s*\(khz\)", re.I)
_RE_STARE = re.compile(r"Temp\s+Control\s+is\s+([^\r\n]+)")
_RE_PAZA = {
	"coborare": re.compile(r"down\s+threshold:\s*(\d+)", re.I),
	"revenire": re.compile(r"up\s+threshold:\s*(\d+)", re.I),
	"repornire": re.compile(r"reboot\s+threshold:\s*(\d+)", re.I),
}
_RE_PAZA_PORNITA = re.compile(r"control\s+is\s+(on|off)", re.I)
_RE_LOAD = re.compile(r"^\s*echo\s+(\d+)\s*>\s*\S*/scaling_max_freq\s*$")


def parsePmCpu(text):
	"""/proc/msp/pm_cpu: frequency seen by driver, voltage, temperature, and driver guard state."""
	rez = {"frecventa_khz": None, "tensiune_mv": None, "temperatura": None, "stare_driver": None}
	if not text:
		return rez
	m = _RE_FREQ.search(text)
	if m:
		rez["frecventa_khz"] = int(m.group(1))
	m = _RE_VOLT.search(text)
	if m:
		rez["tensiune_mv"] = int(m.group(1))
	m = _RE_TEMP.search(text)
	if m:
		rez["temperatura"] = int(m.group(1))
	m = _RE_STARE.search(text)
	if m:
		rez["stare_driver"] = m.group(1).strip()
	return rez


def parsePmTemp(text):
	"""/proc/msp/pm_temp: driver guard thresholds, or None if missing."""
	if not text:
		return None
	rez = {}
	for cheie, rx in _RE_PAZA.items():
		m = rx.search(text)
		if not m:
			return None
		rez[cheie] = int(m.group(1))
	m = _RE_PAZA_PORNITA.search(text)
	rez["pornita"] = bool(m) and m.group(1).lower() == "on"
	return rez


def parseTrepte(text):
	"""scaling_available_frequencies: steps in kHz, ascending, no duplicates."""
	if not text:
		return []
	trepte = set()
	for parte in text.split():
		v = _intreg(parte, 0)
		if v > 0:
			trepte.add(v)
	return sorted(trepte)


def parseTimeInState(text):
	"""stats/time_in_state: [(khz, seconds)], ascending by frequency. Kernel units are 10 ms."""
	rez = []
	if not text:
		return rez
	for rand in text.splitlines():
		parti = rand.split()
		if len(parti) != 2:
			continue
		khz = _intreg(parti[0], 0)
		unitati = _intreg(parti[1], -1)
		if khz > 0 and unitati >= 0:
			rez.append((khz, unitati / 100.0))
	rez.sort()
	return rez


def plafonDinLoad(text):
	"""Ceiling set by the manufacturer's script: last uncommented line "echo N > .../scaling_max_freq"."""
	if not text:
		return None
	gasit = None
	for rand in text.splitlines():
		if rand.lstrip().startswith("#"):
			continue
		m = _RE_LOAD.match(rand)
		if m and int(m.group(1)) > 0:
			gasit = int(m.group(1))
	return gasit


def parseStat(text):
	"""First row from /proc/stat: (total, idle) in clock units; None if missing."""
	if not text:
		return None
	for rand in text.splitlines():
		if rand.startswith("cpu "):
			valori = [_intreg(x, 0) for x in rand.split()[1:9]]
			if len(valori) < 5:
				return None
			return sum(valori), valori[3] + valori[4]
	return None


def procentFolosit(inainte, acum):
	"""Percentage of time the processor worked between two reads from /proc/stat (before None = from boot)."""
	if acum is None:
		return None
	total, inactiv = acum
	if inainte is not None:
		total -= inainte[0]
		inactiv -= inainte[1]
	if total <= 0:
		return None
	return max(0, min(100, int(round(100.0 * (total - inactiv) / total))))


def temperaturaValida(t):
	return t is not None and TEMP_MIN <= t <= TEMP_MAX


def driverNormal(stare_driver):
	"""Rising gate: an unknown state does not allow overclocking."""
	stare = (stare_driver or "").strip().lower()
	return not stare or "normal" in stare


def driverIncalzit(pm, frecventa_ceruta, paza):
	"""Heat confirmed by driver threshold or measured frequency."""
	temp = pm.get("temperatura")
	if paza and paza.get("pornita") and temperaturaValida(temp):
		if temp >= paza["coborare"]:
			return True
	# A low step chosen by the governor is not a heat limitation.
	masurata = pm.get("frecventa_khz")
	stare = (pm.get("stare_driver") or "").strip().lower()
	return (stare != "quit" and not driverNormal(stare) and
		bool(masurata and frecventa_ceruta and 0 < masurata < frecventa_ceruta))


# ---------------------------------------------------------------- steps and decision (functions without side effects)

def treaptaCelMult(trepte, khz):
	"""Highest step <= khz; if none, the lowest step."""
	if not trepte:
		return None
	potrivite = [t for t in trepte if t <= khz]
	return max(potrivite) if potrivite else min(trepte)


def plafoane(trepte, fabricant):
	"""Limits used, in kHz, from real steps: top, manufacturer, cool, guard, and bottom (lowest step,
	of performance at heat)."""
	if not trepte:
		return None
	sus = max(trepte)
	fab = treaptaCelMult(trepte, fabricant) if fabricant else sus
	return {
		"sus": sus,
		"fabricant": fab,
		"jos": min(trepte),
		"racoros": min(treaptaCelMult(trepte, RACOROS_KHZ), fab),
		"paza": min(treaptaCelMult(trepte, PAZA_KHZ), fab),
	}


def trepteFolosite(trepte, fabricant, probat=None):
	"""Steps the guard can use: all up to the manufacturer's limit, and above it only up to the tested step (PROBAT
	mark). Without the mark, the manufacturer's limit is not exceeded."""
	if not trepte:
		return []
	fab = treaptaCelMult(trepte, fabricant) if fabricant else max(trepte)
	limita = max(fab, probat or 0)
	return [t for t in trepte if t <= limita]


def scara(mod, pl):
	"""Mode steps, from top to bottom: [(khz, threshold)]; threshold = temperature from which it drops to this
	step (None for the first). A step equal to the one above is skipped (e.g., no step above manufacturer's limit).
	Performance has two steps: top and, from PERF_COBORARE, directly the lowest step."""
	if mod == "racoros":
		niveluri = [(pl["racoros"], None)]
	elif mod == "performanta":
		niveluri = [(pl["sus"], None), (pl["jos"], PERF_COBORARE)]
	elif mod == "automat":
		niveluri = [(pl["sus"], None), (pl["fabricant"], AUTO_COBORARE[0]), (pl["racoros"], AUTO_COBORARE[1])]
	else:
		niveluri = [(pl["fabricant"], None)]
	rez = []
	for khz, prag in niveluri:
		if rez and khz >= rez[-1][0]:
			continue
		rez.append((khz, prag if rez else None))
	return rez


def _nivelPentru(niveluri, temp):
	nivel = 0
	for i, (khz, prag) in enumerate(niveluri):
		if prag is not None and temp >= prag:
			nivel = i
	return nivel


def pragUrcare(mod, prag):
	"""Temperature until which it must drop for the ceiling to rise from the lowered step to `prag`: in performance PERF_URCARE,
	in automatic the threshold minus HYSTERESIS."""
	if mod == "performanta":
		return PERF_URCARE
	return prag - HISTEREZIS.get(mod, 6)


def _primulSubFabricant(niveluri, fab):
	for i, (khz, prag) in enumerate(niveluri):
		if khz <= fab:
			return i
	return len(niveluri) - 1


def hotarare(mod, temp, acum, stare, trepte, plafon_fabricant,
		stare_driver=None, caldura_driver=False):
	"""Guard decision, without side effects: (plafon_khz, stare_noua, reason).

	state is the dictionary returned last time ({} at the beginning); the "pornit_la" key (monotonic clock at interface
	startup) is set by the caller. reason is one of MOTIVES.
	caldura_driver requires confirmation via the thermal threshold or measured frequency."""
	s = dict(stare or {})
	pl = plafoane(trepte, plafon_fabricant)
	if pl is None:
		s["plafon"], s["motiv"] = None, ""
		return None, s, ""
	if mod not in MODURI:
		mod = IMPLICIT
	fab = pl["fabricant"]
	niveluri = scara(mod, pl)
	valida = temperaturaValida(temp)
	driver_ok = driverNormal(stare_driver) and not caldura_driver

	mod_nou = s.get("mod") != mod or s.get("scara") != niveluri
	if mod_nou:
		# new mode (or other steps): starts from the step suitable for the current temperature
		s["mod"] = mod
		s["scara"] = niveluri
		s["fara_temp_ultima"] = None
		if valida:
			s["nivel"] = _nivelPentru(niveluri, temp)
		elif mod == "performanta":
			# scale jumps from top directly to the lowest step: without temperature the step stays up, and the limit is held
			# by the manufacturer (the candidate below)
			s["nivel"], s["fara_temp_ultima"] = 0, acum
		else:
			s["nivel"] = _primulSubFabricant(niveluri, fab)
		s["nivel_caldura"] = valida     # step dropped by heat (not by lack of temperature)
		s["de_la"] = acum
		s["peste"] = 0
		s["rece_de_la"] = None

	fara_temp = False
	if not valida:
		s["rece_de_la"] = None      # performance cooling is counted only on read temperatures
		if s.get("fara_temp_de_la") is None:
			s["fara_temp_de_la"] = acum
		if acum - s["fara_temp_de_la"] >= FARA_TEMP_S:
			fara_temp = True
			if mod == "performanta":
				s["fara_temp_ultima"] = acum    # step remains; limit is held by the manufacturer (the candidate below)
			else:
				n = max(s["nivel"], _primulSubFabricant(niveluri, fab))
				if n != s["nivel"]:
					s["nivel"], s["de_la"], s["nivel_caldura"] = n, acum, False
		elif s.get("plafon") is not None and not mod_nou:
			# a missing or corrupted, short read: nothing changes
			return s["plafon"], s, s.get("motiv", "")
	else:
		s["fara_temp_de_la"] = None
		# common guard
		if temp >= PAZA_COBORARE:
			s["paza_peste"] = s.get("paza_peste", 0) + 1
			s["paza_rece_de_la"] = None
			if not s.get("paza") and s["paza_peste"] >= CITIRI_COBORARE:
				s["paza"] = True
		else:
			s["paza_peste"] = 0
			if s.get("paza"):
				if temp <= PAZA_URCARE:
					if s.get("paza_rece_de_la") is None:
						s["paza_rece_de_la"] = acum
					if driver_ok and acum - s["paza_rece_de_la"] >= URCARE_DUPA_S:
						s["paza"] = False
						s["paza_rece_de_la"] = None
				else:
					s["paza_rece_de_la"] = None
		# mode steps: lowering after CITIRI_COBORARE reads, raising by one step after URCARE_DUPA_S; performance rises
		# only after PERF_RACIRE_S consecutive seconds at PERF_URCARE or below it (rece_de_la)
		tinta = _nivelPentru(niveluri, temp)
		n = s["nivel"]
		rece = n > 0 and temp <= pragUrcare(mod, niveluri[n][1])
		if not rece:
			s["rece_de_la"] = None
		elif s.get("rece_de_la") is None:
			s["rece_de_la"] = acum
		if tinta > n:
			s["peste"] = s.get("peste", 0) + 1
			if s["peste"] >= CITIRI_COBORARE:
				s["nivel"], s["de_la"], s["peste"], s["nivel_caldura"] = tinta, acum, 0, True
				s["rece_de_la"] = None
		else:
			s["peste"] = 0
			if rece and driver_ok and acum - s["de_la"] >= URCARE_DUPA_S and (
					mod != "performanta" or acum - s["rece_de_la"] >= PERF_RACIRE_S):
				s["nivel"], s["de_la"], s["rece_de_la"] = n - 1, acum, None

	accelerat = niveluri[0][0] > fab
	khz_mod = niveluri[s["nivel"]][0]
	candidati = [(khz_mod, "caldura" if s["nivel"] > 0 and s.get("nivel_caldura", True) else "")]
	if s.get("paza"):
		candidati.append((pl["paza"], "paza"))
	if accelerat and fara_temp:
		candidati.append((fab, "fara_temp"))
	elif accelerat and s.get("fara_temp_ultima") is not None and acum - s["fara_temp_ultima"] < URCARE_DUPA_S:
		candidati.append((fab, ""))     # performance: temperature not yet read or just returned
	pornit_la = s.get("pornit_la")
	if accelerat and pornit_la is not None and acum - pornit_la < PORNIRE_SIGURA_S:
		candidati.append((fab, "pornire_sigura"))
	plafon = min(k for k, m in candidati)
	motiv = sorted((m for k, m in candidati if k == plafon), key=MOTIVE.index)[0]
	if not motiv and caldura_driver:
		motiv = "driver"
	s["plafon"], s["motiv"] = plafon, motiv
	return plafon, s, motiv


def _laRacire(mod, stare, motiv, temp):
	"""Limit is low due to heat, but temperature has already dropped to the rising threshold: only wait the
	URCARE_DUPA_S seconds (screen phrase no longer says "heated up" with current temperature)."""
	if temp is None or not stare:
		return False
	if motiv == "paza":
		return stare.get("paza_rece_de_la") is not None
	if motiv != "caldura":
		return False
	niveluri = stare.get("scara") or []
	n = stare.get("nivel", 0)
	if n <= 0 or n >= len(niveluri) or niveluri[n][1] is None:
		return False
	return temp <= pragUrcare(mod, niveluri[n][1])


# ---------------------------------------------------------------- what is read from the receiver

def trepteReceptor():
	return parseTrepte(_citeste(CPUFREQ + "/scaling_available_frequencies"))


def disponibil():
	"""cpufreq with at least two steps and writable limit."""
	return len(trepteReceptor()) >= 2 and os.access(cale(CPUFREQ + "/scaling_max_freq"), os.W_OK)


def citestePmCpu():
	for c in PM_CPU:
		text = _citeste(c)
		if text:
			return parsePmCpu(text)
	return parsePmCpu(None)


def citesteTemperatura():
	"""(temperature °C or None, dictionary from pm_cpu). Reserve: thermal zone 0 (other receivers)."""
	pm = citestePmCpu()
	t = pm.get("temperatura")
	if t is None:
		for c in TERMICE:
			v = _intreg(_citeste(c, 64), None)
			if v is not None:
				t = int(round(v / 1000.0)) if v > 1000 else v
				break
	return (t if temperaturaValida(t) else None), pm


def _senzorInformativ(c, divizor):
	"""Information only, called by the citireFundal worker, never by the guard."""
	rez = {"sursa": c, "unitate": "°C", "valoare": None, "stare": "lipsa"}
	try:
		with io.open(cale(c), "r", encoding="utf-8", errors="replace") as f:
			text = f.read(65)
	except FileNotFoundError:
		return rez
	except OSError:
		rez["stare"] = "eroare"
		return rez
	text = text.strip() if len(text) <= 64 else "?"
	if not text:
		rez["stare"] = "gol"
	elif re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", text):
		valoare = float(text) / divizor
		if math.isfinite(valoare):
			rez.update(stare="ok", valoare=valoare)
		else:
			rez["stare"] = "invalid"
	else:
		rez["stare"] = "invalid"
	return rez


def citesteSenzoriInformativi():
	"""HDS contract: fp in °C; ABI thermal in m°C. Physical position fp is not identified as SoC."""
	fp = _senzorInformativ(TEMPERATURA_PLACA, 1.0)
	fp["fel"] = "placa"
	termic = None
	for c in TERMICE:
		d = _senzorInformativ(c, 1000.0)
		if termic is None or d["stare"] != "lipsa":
			termic = d
		if d["stare"] != "lipsa":
			break
	termic["fel"] = "termic"
	return [fp, termic]


def areSenzor():
	return citesteTemperatura()[0] is not None


def plafonProbat():
	"""Heat test mark: highest tested step, in kHz, or None (file missing or corrupted)."""
	v = _intreg(_citeste(PROBAT, 64), None)
	return v if v is not None and v > 0 else None


_paza_driver = []


def pazaDriver():
	"""Driver guard thresholds (pm_temp), read only once."""
	if not _paza_driver:
		rez = None
		for c in PM_TEMP:
			rez = parsePmTemp(_citeste(c))
			if rez:
				break
		_paza_driver.append(rez)
	return _paza_driver[0]


def textLoad():
	try:
		fisiere = sorted(glob.glob(cale(SCRIPT_LOAD)))
	except Exception:
		fisiere = []
	for f in fisiere:
		try:
			with io.open(f, "r", encoding="utf-8", errors="replace") as h:
				return h.read(65536)
		except (IOError, OSError):
			continue
	return None


def jurnalDisc(text):
	"""Rare events (heat, return to normal, other program) in LOG, at most JURNAL_RANDURI rows."""
	c = cale(JURNAL)
	if not os.path.isdir(os.path.dirname(c)):
		return
	try:
		with io.open(c, "a", encoding="utf-8") as f:
			f.write(u"%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
		if os.path.getsize(c) > JURNAL_TAIERE_OCTETI:
			with io.open(c, "r", encoding="utf-8", errors="replace") as f:
				randuri = f.readlines()[-JURNAL_RANDURI:]
			nou = c + ".nou"
			with io.open(nou, "w", encoding="utf-8") as f:
				f.writelines(randuri)
			os.replace(nou, c)
	except (IOError, OSError) as e:
		_jurnal("jurnalul %s: %s" % (c, e))


# ---------------------------------------------------------------- history for the graph

class Istoric(object):
	"""Temperature, frequency, and mode of each minute: at most `minutes` completed minutes (fixed-size circular buffer)
	and the current minute. Minutes are counted on the monotonic clock from the first step (start), so a receiver
	clock adjustment does not move them. Written by the guard thread (adds, at each step); read by the main thread
	(instantaneous: a copy of at most minutes + 1 rows, under its own lock, without any file reading). Completed
	minutes are kept in ISTORIC_RAM (text, save/load), so an interface restart does not lose the time.

	One minute: [index, highest temperature, sum of temperatures, count, sum of frequencies in kHz, count, heat,
	mode]."""

	def __init__(self, minute=ISTORIC_MINUTE):
		self.gata = deque(maxlen=minute)
		self.curent = None
		self.inceput = None
		self.esantioane = 0
		self.inchise = 0            # completed minutes since boot (increases when a minute ends)
		self.zavor = threading.Lock()

	def adauga(self, acum, temp, frecventa_khz=None, caldura=False, mod=None):
		"""A step read: temperature (None = unread), current frequency in kHz, if the limit is held low by heat,
		and the applied mode. A read with a clock older than the current minute is ignored; a clock that does
		not match the loaded minutes (different monotonic clock) starts the history over."""
		with self.zavor:
			if self.inceput is None or acum < self.inceput:
				self.gata.clear()
				self.curent = None
				self.inceput = acum
			i = int((acum - self.inceput) // 60)
			c = self.curent
			if c is not None and i < c[0]:
				return
			if c is None and self.gata and i <= self.gata[-1][0]:
				self.gata.clear()
				self.inceput = acum
				i = 0
			if c is None or i != c[0]:
				if c is not None:
					self.gata.append(tuple(c))
					self.inchise += 1
				c = self.curent = [i, None, 0, 0, 0, 0, False, None]
			if temperaturaValida(temp):
				c[1] = temp if c[1] is None else max(c[1], temp)
				c[2] += temp
				c[3] += 1
			if frecventa_khz and frecventa_khz > 0:
				c[4] += frecventa_khz
				c[5] += 1
			if caldura:
				c[6] = True
			if mod in MODURI:
				c[7] = mod
			self.esantioane += 1

	def instantaneu(self):
		"""(start, [minutes, oldest first, then current], number of reads)."""
		with self.zavor:
			minute = list(self.gata)
			if self.curent is not None:
				minute.append(tuple(self.curent))
			return self.inceput, minute, self.esantioane

	def semnatura(self):
		"""What is seen from history on the graph: changes at a new minute and when the current minute changes its
		highest temperature, average (rounded to 1 °C), average frequency (rounded to 100 MHz), heat, or mode. Between
		two changes the graph is not redrawn (time axis moves by at most one minute)."""
		with self.zavor:
			c = self.curent
			if c is None:
				return (self.inceput, len(self.gata))
			tmed = int(round(float(c[2]) / c[3])) if c[3] else None
			fmed = int(round(float(c[4]) / c[5] / 100000.0)) if c[5] else None
			return (self.inceput, c[0], c[1], tmed, fmed, c[6], c[7])

	def textSalvare(self, boot_id):
		"""Completed minutes as text for ISTORIC_RAM (None if nothing to keep)."""
		with self.zavor:
			if self.inceput is None or not self.gata:
				return None
			randuri = ["boot_id=%s" % boot_id, "inceput=%.3f" % self.inceput]
			for r in self.gata:
				randuri.append("%d %s %d %d %d %d %d %s" % (r[0], "-" if r[1] is None else "%d" % r[1], r[2], r[3], r[4],
					r[5], 1 if r[6] else 0, r[7] or "-"))
			return "\n".join(randuri) + "\n"

	def incarca(self, text, boot_id):
		"""Minutes from ISTORIC_RAM, only if they are from the same receiver boot (boot_id); a corrupted file or from
		another boot leaves the history empty. Returns how many minutes were loaded."""
		if not text or not boot_id:
			return 0
		randuri = text.splitlines()
		if len(randuri) < 3 or randuri[0] != "boot_id=%s" % boot_id or not randuri[1].startswith("inceput="):
			return 0
		try:
			inceput = float(randuri[1].partition("=")[2])
			minute = []
			for rand in randuri[2:]:
				p = rand.split()
				if len(p) != 8:
					raise ValueError(rand)
				tmax = None if p[1] == "-" else int(p[1])
				minute.append((int(p[0]), tmax, int(p[2]), int(p[3]), int(p[4]), int(p[5]), p[6] == "1",
					p[7] if p[7] in MODURI else None))
		except ValueError:
			return 0
		indici = [m[0] for m in minute]
		if indici != sorted(set(indici)) or (indici and indici[0] < 0):
			return 0
		with self.zavor:
			self.gata.clear()
			self.gata.extend(minute[-self.gata.maxlen:])
			self.curent = None
			self.inceput = inceput
			return len(self.gata)


# ---------------------------------------------------------------- guard (thread) and application

class Procesor(object):
	"""Guard state and limit writing. A single object per process (processor())."""

	def __init__(self, ceas=None):
		self.ceas = ceas or monotonic
		self.mod = IMPLICIT
		self.stare = {}
		self.trepte = []                # all receiver steps (and for time on steps)
		self.trepte_folosite = []       # guard steps: above manufacturer's limit only those tested (PROBAT)
		self.probat = None
		self.fabricant = None           # manufacturer's limit, in kHz (before matching to steps)
		self.racire = False             # limit stays low after heat, but temperature is already below rising threshold
		self.scris = None               # last value written by this process
		self.atins = False              # something was written in this receiver boot (FABRICANT_RAM)
		self.mesaj_la = None            # clock of last "heated up" message (also in FABRICANT_RAM)
		self.in_caldura = False         # last write was due to heat (common guard or performance step)
		self.racire_de_anuntat = False  # "heated up" was shown: on return "cooled down" is also shown
		self.racit_la = None            # clock of limit return after heat ("cooled down" phrase)
		self.altcineva_pana = 0.0
		self.reia = False
		self.plafon_hotarat = None
		self.motiv = ""
		self.temperatura = None
		self.frecventa = None           # current frequency of the last step, in kHz (for history)
		self.driver_redus = 0          # consecutive reads with frequency below the requested one
		self.stat = None                # /proc/stat at the last step (total, idle)
		self.folosit = None             # processor used between last two steps, in %
		self.folosit_la = None          # clock of the step that measured it
		self.istoric = Istoric()
		self.istoric_salvat = 0         # completed minutes last written to ISTORIC_RAM
		self.boot_id = ""
		self.proba_numar = 0
		self.proba_scrisa = False
		self.eroare_scriere = False
		self.altcineva_de = 0
		self.ultim_motiv_scris = ""
		self.randuri_disc = 0
		self.mesaje = deque()
		self.zavor = threading.RLock()
		self.gata = threading.Event()
		self.fir = None
		self.pornit = False

	# ---- preparation ----

	def fabricantTreapta(self):
		pl = plafoane(self.trepte, self.fabricant)
		return pl["fabricant"] if pl else None

	def pregateste(self):
		"""Once at interface startup: steps, manufacturer's limit, RAM marks, and boot_id."""
		self.trepte = trepteReceptor()
		ram = citesteCheiValori(FABRICANT_RAM)
		cpuinfo = _intreg(_citeste(CPUFREQ + "/cpuinfo_max_freq"), None)
		if ram is None:
			fab_ram = _intreg(_citeste(CPUFREQ + "/scaling_max_freq"), None)
			self.atins = False
			self.mesaj_la = None
			self._fabricant_ram = fab_ram
			self._scrieRam()
		else:
			fab_ram = _intreg(ram.get("fabricant"), None)
			self._fabricant_ram = fab_ram
			self.atins = ram.get("atins") == "1"
			self.mesaj_la = _intreg(ram.get("mesaj_la"), None)
		self.fabricant = plafonDinLoad(textLoad()) or fab_ram or cpuinfo or (max(self.trepte) if self.trepte else None)
		self.probat = plafonProbat()
		self.trepte_folosite = trepteFolosite(self.trepte, self.fabricant, self.probat)
		self.boot_id = (_citeste(BOOT_ID, 128) or "").strip()
		# graph time from before an interface restart (same receiver boot)
		self.istoric.incarca(_citeste(ISTORIC_RAM, 16384), self.boot_id)
		self.istoric_salvat = self.istoric.inchise

	def _salveazaIstoric(self):
		"""From guard thread, at each completed minute: minutes to ISTORIC_RAM (tmpfs, a few KB)."""
		if self.istoric.inchise == self.istoric_salvat or not self.boot_id:
			return
		self.istoric_salvat = self.istoric.inchise
		text = self.istoric.textSalvare(self.boot_id)
		if text:
			_scrieAtomic(ISTORIC_RAM, text)

	def _scrieRam(self):
		_scrieAtomic(FABRICANT_RAM, textCheiValori({
			"fabricant": getattr(self, "_fabricant_ram", None) or "",
			"atins": "1" if self.atins else "0",
			"mesaj_la": "" if self.mesaj_la is None else "%d" % self.mesaj_la,
		}))

	def verificaProba(self):
		"""At boot: True if receiver boots with overclocked processor ended uncleanly for
		OPRIRI_NECURATE times in a row (then mode must switch to normal). Same boot_id = enigma2 crashed
		in the same receiver boot: not counted here."""
		d = citesteCheiValori(PROBA)
		self.proba_numar = 0
		self.proba_scrisa = False
		if d is None:
			return False
		numar = _intreg(d.get("numar"), 0)
		boot_vechi = d.get("boot_id", "")
		if boot_vechi and self.boot_id and boot_vechi == self.boot_id:
			self.proba_numar = numar
			self.proba_scrisa = True
			return False
		if boot_vechi and self.boot_id:
			numar += 1
		if numar >= OPRIRI_NECURATE:
			_sterge(PROBA)
			return True
		self.proba_numar = numar
		return False

	def _scrieProba(self):
		if self.proba_scrisa or not self.boot_id:
			return
		if _scrieAtomic(PROBA, textCheiValori({"boot_id": self.boot_id, "numar": self.proba_numar})):
			self.proba_scrisa = True

	# ---- guard step ----

	def pas(self, acum=None):
		"""One step: read, decide, write only on change, then put read into history (and completed minutes into
		ISTORIC_RAM). Never discard."""
		with self.zavor:
			try:
				acum = self.ceas() if acum is None else acum
				self._pas(acum)
				self.istoric.adauga(acum, self.temperatura, self.frecventa, self.motiv in MOTIVE_CALDURA, self.mod)
				self._salveazaIstoric()
			except Exception as e:
				_jurnal("pasul pazei: %r" % (e,))
			try:
				self._folosit(acum)
			except Exception as e:
				_jurnal("procesorul folosit: %r" % (e,))

	def _folosit(self, acum):
		"""Processor used between two steps (PERIOADA_S): "CPU Load" box opened just now shows it from first display,
		until it has its own difference (Converter/HdsCommon.cpu_load). A small read from /proc/stat per step."""
		stat = parseStat(_citeste(STAT, 2048))
		if stat is None:
			return
		if self.stat is not None:
			v = procentFolosit(self.stat, stat)
			if v is not None:
				self.folosit, self.folosit_la = v, (self.ceas() if acum is None else acum)
		self.stat = stat

	def _pas(self, acum):
		temp, pm = citesteTemperatura()
		self.temperatura = temp
		# current frequency: from pm_cpu (same read); scaling_cur_freq only on receivers without pm_cpu
		ceruta = _intreg(_citeste(CPUFREQ + "/scaling_cur_freq", 64), None)
		self.frecventa = pm.get("frecventa_khz") or ceruta
		redus = driverIncalzit(pm, ceruta, None)
		self.driver_redus = self.driver_redus + 1 if redus else 0
		cald = driverIncalzit(pm, None, pazaDriver()) or self.driver_redus >= CITIRI_COBORARE
		plafon, self.stare, motiv = hotarare(self.mod, temp, acum, self.stare, self.trepte_folosite, self.fabricant,
			pm.get("stare_driver"), cald)
		self.plafon_hotarat = plafon
		self.racire = _laRacire(self.mod, self.stare, motiv, temp)
		if plafon is None:
			self.motiv = motiv
			return
		actual = _intreg(_citeste(CPUFREQ + "/scaling_max_freq", 64), None)
		neatins = self.mod == IMPLICIT and not self.atins
		if actual is None:
			pass    # limit cannot be read: do not write blindly
		elif actual == plafon:
			self.reia = False
			self.altcineva_pana = 0.0
			if not neatins:
				self.scris = plafon
			# The ceiling is already decided (left over from a crashed enigma2 process or set by another program):
			# the heat interval opens or closes as if after a write (_messages does nothing if nothing has changed)
			self._mesaje(motiv, temp, acum)
		elif acum < self.altcineva_pana and not (motiv == "paza" and actual > plafon):
			motiv = "altcineva"   # pause; only common guard (lowering at high heat) overrides it
		elif self.scris is not None and actual != self.scris and not self.reia and motiv != "paza":
			self.altcineva_pana = acum + ALTCINEVA_S
			self.reia = True
			motiv = "altcineva"
			self._altcineva(actual)
		else:
			self.reia = False
			if not (neatins and plafon == self.fabricantTreapta()):
				# normal and untouched in this receiver boot: nothing is written
				self._scrie(plafon, actual, motiv, temp, acum)
		self.motiv = motiv

	def _altcineva(self, actual):
		self.altcineva_de += 1
		_jurnal("plafonul e %d kHz, nu %d kHz cat am scris: nu il rescriu %d s" % (actual, self.scris, ALTCINEVA_S))
		if self.altcineva_de <= 3:
			jurnalDisc("plafon schimbat de alt program: %d kHz (scris %d kHz); pauza %d s" % (
				actual, self.scris, ALTCINEVA_S))

	def _scrie(self, khz, actual, motiv, temp, acum=0.0):
		try:
			with io.open(cale(CPUFREQ + "/scaling_max_freq"), "w") as f:
				f.write(u"%d" % khz)
		except (IOError, OSError) as e:
			if not self.eroare_scriere:
				_jurnal("nu pot scrie plafonul %d kHz: %s" % (khz, e))
			self.eroare_scriere = True
			return False
		self.eroare_scriere = False
		self.scris = khz
		if not self.atins:
			self.atins = True
			self._scrieRam()
		fab = self.fabricantTreapta()
		if fab is not None and khz > fab and self.mod in MODURI_ACCELERATE:
			self._scrieProba()
		text = "plafon %s -> %d MHz (%s, %s, %s)" % ("?" if actual is None else "%d" % (actual // 1000), khz // 1000,
			self.mod, "fara temperatura" if temp is None else "%d C" % temp, motiv or "-")
		_jurnal(text)
		# on disk only heat events (entry and exit), not the usual Auto mode scale
		de_notat = ("paza", "fara_temp") if self.mod != "performanta" else ("paza", "fara_temp", "caldura")
		if (motiv in de_notat or self.ultim_motiv_scris in de_notat) and self.randuri_disc < JURNAL_PE_PORNIRE:
			self.randuri_disc += 1
			jurnalDisc(text)
		self.ultim_motiv_scris = motiv
		self._mesaje(motiv, temp, acum)
		return True

	def _mesaje(self, motiv, temp, acum):
		"""After a ceiling write: "warmed up" when entering heat (common guard or performance step), at most
		once every MESAJ_PAUZA_S; "cooled down" on return (empty reason), only after a "warmed up" shown.
		Other reasons (no temperature, automatic heat) do not open and close the heat interval."""
		if motiv == "paza" or (motiv == "caldura" and self.mod == "performanta"):
			if self.in_caldura:
				return
			self.in_caldura = True
			self.racit_la = None
			if self.mesaj_la is None or acum - self.mesaj_la >= MESAJ_PAUZA_S:
				self.mesaj_la = acum
				self.racire_de_anuntat = True
				self._scrieRam()
				self.mesaje.append(textMotiv(motiv, temp))
		elif not motiv and self.in_caldura:
			self.in_caldura = False
			self.racit_la = acum
			if self.racire_de_anuntat:
				self.racire_de_anuntat = False
				self.mesaje.append(textRacit())

	def schimbaMod(self, mod):
		"""New mode, applied immediately (main thread); a user choice lifts the "other program" pause. A mode that does not
		overclock clears the PROBE: an unclean shutdown is no longer "with overclocked processor"."""
		if mod not in MODURI:
			mod = IMPLICIT
		with self.zavor:
			if mod == self.mod:
				return
			_jurnal("modul %s -> %s" % (self.mod, mod))
			self.mod = mod
			self.altcineva_pana = 0.0
			self.reia = True
			# other mode: a ceiling return now no longer means "cooled down"
			self.in_caldura = False
			self.racire_de_anuntat = False
			self.racit_la = None
			if mod not in MODURI_ACCELERATE:
				# and the sign left from a past boot: the sequence of overclocked boots has broken
				_sterge(PROBA)
				self.proba_scrisa = False
			if self.pornit:
				try:
					self._pas(self.ceas())
				except Exception as e:
					_jurnal("aplicarea modului: %r" % (e,))

	# ---- thread ----

	def porneste(self):
		if self.fir is not None:
			return
		self.stare["pornit_la"] = self.ceas()
		self.gata.clear()
		self.pornit = True
		from Tools.HdsFirFundal import FirFundal
		fir = FirFundal(target=self._bucla, name="hds-procesor")
		self.fir = fir
		try:
			fir.start()
		except Exception:
			self.fir = None
			self.pornit = False
			raise

	def _bucla(self):
		self.pas()
		while not self.gata.wait(PERIOADA_S):
			self.pas()

	def opreste(self, asteptare_s=3.0):
		self.gata.set()
		fir, self.fir = self.fir, None
		if fir is not None and fir is not threading.current_thread():
			fir.join(asteptare_s)

	def laOprire(self):
		"""Clean enigma2 exit: thread stops, manufacturer ceiling is restored (only if something
		was written in this receiver boot), probe file is deleted."""
		self.opreste()
		with self.zavor:
			self.pornit = False
			if self.atins:
				fab = self.fabricantTreapta()
				actual = _intreg(_citeste(CPUFREQ + "/scaling_max_freq", 64), None)
				reusit = True
				if fab is not None and actual != fab:
					try:
						with io.open(cale(CPUFREQ + "/scaling_max_freq"), "w") as f:
							f.write(u"%d" % fab)
						_jurnal("la oprire: plafonul fabricantului pus la loc (%d MHz)" % (fab // 1000))
					except (IOError, OSError) as e:
						reusit = False
						_jurnal("la oprire: nu pot pune plafonul fabricantului: %s" % e)
				if reusit:
					self.atins = False
					self.scris = None
					self._scrieRam()
			_sterge(PROBA)
			self.proba_scrisa = False


_unic = [None]


def procesor():
	if _unic[0] is None:
		_unic[0] = Procesor()
	return _unic[0]


# ---------------------------------------------------------------- texts

def numeMod(mod, scurt=False):
	return _((NUME_SCURT if scurt else NUME).get(mod, NUME[IMPLICIT]))


def _mhz(khz):
	return int(khz) // 1000


DESCRIERI = {
	"automat": N_("Receptorul alege singur: lucrează repede cât e răcoros și încetinește când se încălzește."),
	"racoros": N_("Procesorul lucrează mai încet, deci receptorul se încălzește mai puțin când are mult de lucru. "
		"Meniurile și schimbarea canalelor pot fi puțin mai lente."),
	"normal": N_("Procesorul lucrează cât l-a reglat fabricantul. Recomandat dacă nu știi ce să alegi."),
	# %d: PERF_COBORARE, then PERF_URCARE
	"performanta": N_("Procesorul lucrează cât poate de repede. Când receptorul ajunge la %d °C, procesorul merge "
		"încet până se răcește la %d °C."),
}


def _format(text, original, valori):
	"""text % values; a translation with other formatting signs does not throw: the original text is used."""
	try:
		return text % valori
	except (TypeError, ValueError):
		return original % valori


def descriereMod(mod):
	if mod not in DESCRIERI:
		return ""
	if mod == "performanta":
		return _format(_(DESCRIERI[mod]), DESCRIERI[mod], (PERF_COBORARE, PERF_URCARE))
	return _(DESCRIERI[mod])


def _treptePlafon():
	"""(all steps, steps used by guard, manufacturer ceiling): from guard if ready, otherwise read."""
	p = procesor()
	trepte = p.trepte or trepteReceptor()
	fab = p.fabricant or _plafonFabricantCitit()
	folosite = p.trepte_folosite if (p.trepte and p.trepte_folosite) else trepteFolosite(trepte, fab, plafonProbat())
	return trepte, folosite, fab


def detaliuMod(mod, pl=None):
	"""Technical row, smaller: mode ceilings and thresholds, from the used steps."""
	if pl is None:
		trepte, folosite, fab = _treptePlafon()
		pl = plafoane(folosite, fab)
	if not pl:
		return ""
	n = scara(mod, pl)
	if mod == "automat":
		if len(n) >= 3:
			return _("Cel mult %d MHz sub %d °C, apoi %d MHz și %d MHz.") % (_mhz(n[0][0]), n[1][1], _mhz(n[1][0]),
				_mhz(n[2][0]))
		if len(n) == 2:
			return _("Cel mult %d MHz sub %d °C, apoi %d MHz.") % (_mhz(n[0][0]), n[1][1], _mhz(n[1][0]))
		return _("Cel mult %d MHz.") % _mhz(n[0][0])
	if mod == "racoros":
		trepte = procesor().trepte or trepteReceptor() or [n[0][0]]
		text = _("Cel mult %d MHz. De obicei procesorul stă oricum pe %d MHz.")
		return text % (_mhz(n[0][0]), _mhz(min(trepte)))
	if mod == "performanta" and len(n) >= 2:
		text = N_("Cel mult %d MHz. De la %d °C: %d MHz, până stă %s la cel mult %d °C.")
		return _format(_(text), text, (_mhz(n[0][0]), n[1][1], _mhz(n[1][0]), textDurata(PERF_RACIRE_S), PERF_URCARE))
	return _("Cel mult %d MHz.") % _mhz(n[0][0])


RACIRE_TEMP = N_("Receptorul se răcește (%d °C). Procesorul revine la viteza obișnuită după %s.")
RACIRE = N_("Receptorul se răcește. Procesorul revine la viteza obișnuită după %s.")


def _asteptareRacire(motiv, mod=None):
	"""How long the ceiling stays low after the temperature has dropped to the rise threshold: common guard and automatic
	steps URCARE_DUPA_S, performance PERF_RACIRE_S in a row (and at least URCARE_DUPA_S from the drop)."""
	if motiv == "caldura" and mod == "performanta":
		return max(PERF_RACIRE_S, URCARE_DUPA_S)
	return URCARE_DUPA_S


def textMotiv(motiv, temp=None, racire=False, mod=None):
	"""Phrase for screen and web about what the ceiling holds now (empty when there is nothing to say). cooling: temperature has
	already dropped below the raising threshold, and the ceiling is only waiting for the minute after cooling (mode: applied mode, for
	how long it waits). At heat, the phrase also says that image and sound are working (decoding is in hardware)."""
	if motiv in ("paza", "caldura"):
		if racire:
			durata = textDurata(_asteptareRacire(motiv, mod))
			if temp is None:
				return _format(_(RACIRE), RACIRE, (durata,))
			return _format(_(RACIRE_TEMP), RACIRE_TEMP, (temp, durata))
		if temp is None:
			text = _("Receptorul s-a încălzit. Procesorul lucrează mai încet până se răcește.")
		else:
			cald = N_("Receptorul s-a încălzit (%d °C). Procesorul lucrează mai încet până se răcește.")
			text = _format(_(cald), cald, (temp,))
		return text + " " + _("Imaginea și sunetul nu sunt afectate.")
	if motiv == "fara_temp":
		return _("Temperatura nu se poate citi acum. Din siguranță, procesorul lucrează ca la fabricant.")
	if motiv == "pornire_sigura":
		return _("În primele 3 minute după pornire procesorul lucrează ca la fabricant.")
	if motiv == "altcineva":
		return _("Frecvența maximă a fost schimbată de alt program. O lăsăm așa câteva minute.")
	if motiv == "driver":
		return _("Receptorul s-a încălzit și își încetinește singur procesorul.")
	return ""


def textRacit():
	"""After the ceiling returns: the message on screen and the phrase from the "Processor" screen and from the web (RACIT_ARATAT_S)."""
	return _("Receptorul s-a răcit. Procesorul lucrează din nou la viteza obișnuită.")


def textIndisponibil():
	return _("Pe acest receptor frecvența procesorului nu se poate citi sau schimba.")


def textRevenireNormal():
	return _("Receptorul s-a oprit neașteptat de două ori cu procesorul accelerat. Am trecut înapoi pe modul Normal.")


def textPazaDriver(pd=None):
	pd = pazaDriver() if pd is None else pd
	if not pd or not pd.get("pornita"):
		return ""
	return _("Receptorul se apără singur de căldură: încetinește la %d °C.") % pd["coborare"]


# %s: short name of Performance mode, %d: highest processor step, in MHz
PERFORMANTA_ASCUNSA = N_("Modul %s (%d MHz) apare după ce receptorul trece proba de căldură.")


def textPerformantaAscunsa():
	"""Without the Performance heat probe sign it is not offered: phrase says that the mode exists and when it appears (receiver
	has a step above manufacturer ceiling, but it is not probed). Empty with probed step or without step above manufacturer."""
	try:
		trepte, folosite, fab = _treptePlafon()
		toate = plafoane(trepte, fab)
		pl = plafoane(folosite, fab)
	except Exception:
		return ""
	if not toate or not pl or toate["sus"] <= toate["fabricant"] or pl["sus"] > pl["fabricant"]:
		return ""
	return _format(_(PERFORMANTA_ASCUNSA), PERFORMANTA_ASCUNSA, (numeMod("performanta", scurt=True), _mhz(toate["sus"])))


def textNotaEcran(pd=None, disp=True):
	"""Gray note in "Processor" screen (below readings, when there is nothing to say about ceiling): driver guard and, without
	probe sign, when Performance appears."""
	parti = [textPazaDriver(pd)]
	if disp:
		parti.append(textPerformantaAscunsa())
	return " ".join(x for x in parti if x)


def textNotaIncarcare():
	return _("Numărul mare nu înseamnă procesor ocupat: include firele driverelor care așteaptă.")


def _plafonFabricantCitit():
	return plafonDinLoad(textLoad()) or _intreg(_citeste(CPUFREQ + "/cpuinfo_max_freq"), None)


# ---------------------------------------------------------------- modes and setting

def _moduriPosibile(cu_senzor=True):
	"""Which modes make sense now on the receiver: Automatic and Performance require the temperature sensor, Performance and a
	step used above the manufacturer's ceiling (probe sign), Automatic at least two steps in the scale, Cool one step below
	the manufacturer's ceiling. cu_senzor=False: without sensor reading (when "available" comes from setting choices)."""
	trepte, folosite, fab = _treptePlafon()
	disp = len(trepte) >= 2 and disponibil()
	pl = plafoane(folosite, fab) if disp else None
	senzor = disp and cu_senzor and areSenzor()
	rez = []
	for mod in MODURI:
		if not disp:
			poate = mod == IMPLICIT
		elif mod == "racoros":
			poate = pl["racoros"] < pl["fabricant"]
		elif mod == "performanta":
			poate = senzor and pl["sus"] > pl["fabricant"]
		elif mod == "automat":
			poate = senzor and len(scara("automat", pl)) >= 2
		else:
			poate = True
		rez.append({"id": mod, "nume": numeMod(mod), "descriere": descriereMod(mod),
			"detaliu": detaliuMod(mod, pl) if pl else "", "disponibil": bool(poate)})
	return rez


def _alegeriSetare():
	"""IDs of config.hds_procesor.mod choices (fixed at interface boot), or None without setting."""
	try:
		from Components.config import config
		if "hds_procesor" not in config.content.items:
			return None
		return [x[0] if isinstance(x, tuple) else x for x in config.hds_procesor.mod.choices.choices]
	except Exception:
		return None


def moduri():
	"""[{id, name, description, detail, available}] in the order from MODES. After initConfig, "available" means
	"among the setting choices": the TV, web page and seteazaMod offer exactly the same modes."""
	alese = _alegeriSetare()
	rez = _moduriPosibile(cu_senzor=alese is None)
	if alese is not None:
		for m in rez:
			m["disponibil"] = m["id"] in alese
	return rez


def alegeriMod():
	"""Choices for config.hds_procesor.mod: only modes that make sense on this receiver (untranslated texts,
	ConfigSelection translates them on display)."""
	return [(m["id"], NUME[m["id"]]) for m in _moduriPosibile() if m["disponibil"]]


def _laSchimbareMod(element):
	"""Setting notification: applies only after save or cancel (value equal to saved one), not at every
	left/right press in screen."""
	try:
		if element.isChanged():
			return
		p = procesor()
		if p.pornit:
			p.schimbaMod(element.value)
		else:
			p.mod = element.value if element.value in MODURI else IMPLICIT
	except Exception as e:
		_jurnal("aplicarea modului: %r" % (e,))


_clasa = []


def _clasaSetare():
	"""ConfigModProcesor, created at first call (file does not import config.py on load)."""
	if _clasa:
		return _clasa[0]
	from Components.config import ConfigSelection

	class ConfigModProcesor(ConfigSelection):
		"""ConfigSelection that does not lose the saved mode when it is missing from the choices of this startup (sensor not
		read, probe sign missing): the row shows the default mode (reserve), and save() keeps the saved value as long as
		no one has chosen anything else ("Personalization" screen saves all rows). In this state isChanged() is
		false, otherwise "Personalization" would ask for save on exit without any change. "chosen" is set by seteazaMod:
		the human's choice on the "Processor" screen or in the web is always written."""
		ales = False

		def _rezerva(self):
			sv = self.saved_value
			return sv is not None and sv not in self.choices and self.value == self.default and not self.ales

		def save(self):
			if self._rezerva():
				if self.callNotifiersOnSaveAndCancel:
					self.changed()
				return
			self.ales = False
			ConfigSelection.save(self)

		def isChanged(self):
			if self._rezerva():
				return False
			return ConfigSelection.isChanged(self)

	_clasa.append(ConfigModProcesor)
	return ConfigModProcesor


def initConfig(alegeri=None, disp=None):
	"""config.hds_procesor.mod and SystemInfo["HdsProcesor"] (row from setup.xml and menu entry)."""
	from Components.config import config
	if "hds_procesor" in config.content.items:
		return
	from Components.config import ConfigSubsection
	config.hds_procesor = ConfigSubsection()
	config.hds_procesor.mod = _clasaSetare()(default=IMPLICIT, choices=alegeriMod() if alegeri is None else alegeri)
	element = config.hds_procesor.mod
	element.callNotifiersOnSaveAndCancel = True
	element.addNotifier(_laSchimbareMod, initial_call=False)
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo["HdsProcesor"] = disponibil() if disp is None else disp
	except Exception as e:
		_jurnal("SystemInfo: %r" % (e,))


def _salveazaAles(element, mod):
	"""User choice: value is saved even over the mode kept by reserve."""
	element.value = mod
	element.ales = True
	element.save()


def seteazaMod(mod):
	"""For screen and web: saves the mode and applies it immediately. Returns (success, message). Only setting choices
	(like TV); without any change the settings file (eMMC) is not rewritten."""
	initConfig()
	from Components.config import config, configfile
	element = config.hds_procesor.mod
	if not disponibil():
		return False, textIndisponibil()
	if mod not in (_alegeriSetare() or []):
		return False, _("Modul ales nu există pe acest receptor.")
	asteptat = None if mod == element.default else mod
	if element.value == mod and element.saved_value == asteptat:
		_laSchimbareMod(element)        # guard up to date; nothing to write
		return True, _("Salvat. Modul se aplică pe loc.")
	_salveazaAles(element, mod)
	if element.value != mod:
		element.cancel()
		return False, _("Modul ales nu există pe acest receptor.")
	configfile.save()
	_citire["d"] = None     # web response and screen show immediately the new mode ceiling, not the memorized reading
	return True, _("Salvat. Modul se aplică pe loc.")


# ---------------------------------------------------------------- reads for screen, web, bar and Information

_citire = {"t": None, "d": None, "stat": None}
_zavor_citire = threading.Lock()
_placa_minut = deque(maxlen=60)


def _intervalPlaca(d, acum):
	"""Track only observed board readings under the existing snapshot lock."""
	s = next((s for s in d.get("senzori_temperatura", ()) if s["fel"] == "placa"), None)
	if not s or s["stare"] != "ok":
		_placa_minut.clear()
		return
	# Record both extremes per second even when multiple clients force a refresh.
	secunda = int(acum)
	if _placa_minut and secunda < _placa_minut[-1][0]:
		_placa_minut.clear()
	while _placa_minut and secunda - _placa_minut[0][0] >= 60:
		_placa_minut.popleft()
	jos = sus = s["valoare"]
	if _placa_minut and secunda == _placa_minut[-1][0]:
		_, minim, maxim = _placa_minut.pop()
		jos, sus = min(jos, minim), max(sus, maxim)
	_placa_minut.append((secunda, jos, sus))
	# A cached snapshot may be shown before the next background refresh.
	s["istoric"] = tuple(_placa_minut)


def folositRecent(max_varsta=15.0):
	"""(percentage, age in seconds): processor used between the last two guard steps, or None (guard stopped, not yet
	two steps, or step older than max_varsta). Without new reads: only what the guard thread measured."""
	p = _unic[0]
	if p is None or not p.pornit or p.folosit is None or p.folosit_la is None:
		return None
	varsta = p.ceas() - p.folosit_la
	if not 0.0 <= varsta <= max_varsta:
		return None
	return p.folosit, varsta


def citire(max_varsta=1.0):
	"""A read for screen, web and bar; no matter how many request it, it is done at most once every max_varsta seconds."""
	acum = monotonic()
	with _zavor_citire:
		if _citire["d"] is not None and acum - _citire["t"] < max_varsta:
			return _citire["d"]
		stat = parseStat(_citeste(STAT, 2048))
		d = citireNoua(_citire["stat"], stat)
		_intervalPlaca(d, acum)
		_citire.update({"t": acum, "d": d, "stat": stat})
		return d


_citireFundalLacat = threading.Lock()
_citireFundalOcupat = False


def citireFundal(max_varsta=1.0):
	"""Indicators receive the last measurement; disk and /proc remain on worker."""
	global _citireFundalOcupat
	acum = monotonic()
	val = _citire["d"]
	if val is not None and 0 <= acum - _citire["t"] < max_varsta:
		return val
	with _citireFundalLacat:
		porneste = not _citireFundalOcupat
		if porneste:
			_citireFundalOcupat = True
	if porneste:
		def lucru():
			global _citireFundalOcupat
			try:
				citire(0)
			except Exception as e:
				_jurnal("citirea pe fir: %s" % type(e).__name__)
			finally:
				with _citireFundalLacat:
					_citireFundalOcupat = False
		try:
			import _thread
			_thread.start_new_thread(lucru, ())
		except Exception:
			with _citireFundalLacat:
				_citireFundalOcupat = False
	return val if val is not None else {"mod": procesor().mod, "disponibil": None, "se_citeste": True}


def citireNoua(stat_inainte=None, stat_acum=None):
	p = procesor()
	trepte, folosite, fab = _treptePlafon()
	disp = len(trepte) >= 2 and disponibil()
	temp, pm = citesteTemperatura()
	cur = _intreg(_citeste(CPUFREQ + "/scaling_cur_freq", 64), None) or pm.get("frecventa_khz")
	maxim = _intreg(_citeste(CPUFREQ + "/scaling_max_freq", 64), None)
	pl = plafoane(folosite, fab) if folosite else None
	# between two readings; if nothing was counted between them (readings too close), from boot
	folosit = procentFolosit(stat_inainte, stat_acum)
	if folosit is None:
		folosit = procentFolosit(None, stat_acum)
	return {
		"disponibil": disp,
		"mod": p.mod,
		"plafon_mod_khz": scara(p.mod, pl)[0][0] if pl else None,
		"plafon_fabricant_khz": pl["fabricant"] if pl else None,
		"plafon_khz": maxim,
		"plafon_hotarat_khz": p.plafon_hotarat,
		"motiv": p.motiv if p.pornit else "",
		"racire": bool(p.racire) if p.pornit else False,
		"racit": _racitDeCurand(p),
		"frecventa_khz": cur,
		"temperatura": temp,
		"temperatura_pm": pm.get("temperatura"),
		"senzori_temperatura": citesteSenzoriInformativi(),
		"tensiune_mv": pm.get("tensiune_mv"),
		"stare_driver": pm.get("stare_driver"),
		"trepte": parseTimeInState(_citeste(CPUFREQ + "/stats/time_in_state", 4096)),
		"folosit_procent": folosit,
		"paza_driver": pazaDriver(),
		"paza_ruleaza": p.pornit,
	}


def _racitDeCurand(p):
	"""The ceiling returned after heat at most RACIT_ARATAT_S seconds ago, it is on the top step of the mode and nothing
	else holds it down (after sensor loss, performance stays one minute on the manufacturer's ceiling without reason:
	then it is not said that it is working at normal speed again)."""
	if not p.pornit or p.motiv or p.racit_la is None:
		return False
	try:
		pl = plafoane(p.trepte_folosite, p.fabricant)
		if pl and p.plafon_hotarat is not None and p.plafon_hotarat < scara(p.mod, pl)[0][0]:
			return False
		return p.ceas() - p.racit_la < RACIT_ARATAT_S
	except Exception:
		return False


SETATA_CALD = N_("cel mult %d MHz (%s, s-a încălzit)")


def textFrecventaSetata(d, cu_motiv=False):
	""""at most 1600 MHz (Performance)"; cu_motiv ("Information", technical display): when the ceiling is held
	down by heat, "at most 400 MHz (Performance, warmed up)"."""
	if d.get("plafon_khz"):
		valori = (_mhz(d["plafon_khz"]), numeMod(d.get("mod"), scurt=True))
		if cu_motiv and d.get("motiv") in ("paza", "caldura"):
			return _format(_(SETATA_CALD), SETATA_CALD, valori)
		return _("cel mult %d MHz (%s)") % valori
	return numeMod(d.get("mod"), scurt=True)


def textFrecventaSetataScurt(d):
	"""On "Processor" screen, where mode is on top row: "at most 1600 MHz"."""
	if d.get("plafon_khz"):
		return _("cel mult %d MHz") % _mhz(d["plafon_khz"])
	return _("nu se poate citi")


def textMotivCitire(d):
	"""Reason phrase for a read (screen, web): empty on a receiver without cpufreq; after ceiling return,
	RACIT_ARATAT_S seconds, "cooled down"."""
	if not d.get("disponibil"):
		return ""
	text = textMotiv(d.get("motiv"), d.get("temperatura"), d.get("racire", False), d.get("mod"))
	if not text and d.get("racit"):
		return textRacit()
	return text


def racitCitire(d):
	"""Reading phrase is "cooled down" (good news: on screen and in web with different color than warnings)."""
	return bool(d.get("disponibil") and d.get("racit")
		and not textMotiv(d.get("motiv"), d.get("temperatura"), d.get("racire", False), d.get("mod")))


# units (MHz, °C, mV) are the same in all languages: only "cannot read" is translated

def textFrecventa(khz):
	return "%d MHz" % _mhz(khz) if khz else _("nu se poate citi")


def textTemperatura(t):
	return u"%d °C" % t if t is not None else _("nu se poate citi")


def textTensiune(mv):
	return "%d mV" % mv if mv else _("nu se poate citi")


def textDurata(secunde):
	"""How long: "45 s", "32 min", "5 h 29 min" (forms already exist in image translations)."""
	s = max(0, int(secunde or 0))
	if s < 60:
		return _("%d s") % s
	m = s // 60
	if m < 60:
		return _("%d min") % m
	return _("%d h %d min") % (m // 60, m % 60)


def trepteProcent(d):
	"""Time on each step from boot: [(khz, percent, seconds)]; empty without cpufreq or without counted time."""
	trepte = (d.get("trepte") or []) if d.get("disponibil") else []
	total = sum(s for k, s in trepte)
	if total <= 0:
		return []
	return [(k, int(round(100.0 * s / total)), s) for k, s in trepte]


def textTreapta(procent, secunde):
	""""89%, 32 min": percent and how long the processor stayed on the step."""
	return u"%d%%, %s" % (procent, textDurata(secunde))


def textScurt(d=None):
	"""All reads on one row, for technical display: "at most 1600 MHz (Performance); now 400 MHz; 72 °C;
	980 mV"; empty if nothing can be read. In pieces: campuriBara()."""
	c = campuriBara(d)
	return u"; ".join(x for x in (c["setata"], c["acum"], c["temperatura"], c["tensiune"]) if x)


def campuriBara(d=None):
	"""Readings by fields, for technical display (second bar, receiver page): set (mode and ceiling, with
	"heated up" when heat holds it low), now, temperature, voltage, steps (percent on each step, on one
	row) and temperature color. Fields that cannot be read are empty."""
	d = d or citire(2.0)
	cur = d.get("frecventa_khz")
	t = d.get("temperatura")
	return {
		"setata": textFrecventaSetata(d, True) if d.get("disponibil") and d.get("plafon_khz") else "",
		"acum": _("acum %d MHz") % _mhz(cur) if cur else "",
		"temperatura": u"%d °C" % t if t is not None else "",
		"temperatura_culoare": temperaturaCuloare(t),
		"tensiune": textTensiune(d.get("tensiune_mv")) if d.get("tensiune_mv") else "",
		"trepte": u" · ".join(u"%d: %d%%" % (_mhz(k), pr) for k, pr, s in trepteProcent(d)),
	}


def randuriInformatii(d=None):
	"""Rows for "Information" (Screens/Information.py and informatii_web.py): [(label, value)]; with time
	on each step ("Step 400 MHz: 89%, 32 min") and reason when heat holds ceiling low."""
	d = d or citire(1.0)
	rez = []
	if d.get("disponibil"):
		rez.append((_("Modul procesorului"), numeMod(d.get("mod"))))
		rez.append((_("Frecvența setată"), textFrecventaSetata(d, True)))
		rez.append((_("Frecvența de acum"), textFrecventa(d.get("frecventa_khz"))))
	if "senzori_temperatura" in d:
		rez.extend(randuriTemperaturi(d))
	elif d.get("temperatura") is not None:
		rez.append((_("Temperatura"), textTemperatura(d["temperatura"])))
	if d.get("tensiune_mv"):
		rez.append((_("Tensiunea"), textTensiune(d.get("tensiune_mv"))))
	if d.get("folosit_procent") is not None:
		rez.append((_("Procesor folosit"), "%d%%" % d["folosit_procent"]))
	for khz, procent, secunde in trepteProcent(d):
		rez.append((_("Treapta %d MHz") % _mhz(khz), textTreapta(procent, secunde)))
	return rez


CEAS_INFORMATII_MS = 2000
LATIME_ETICHETA = 26


def _grade(v):
	return ("%.3f" % v).rstrip("0").rstrip(".")


def randuriTemperaturi(d):
	"""Keep the CPU chart reference separate from the independent board sensor."""
	rez = []
	if temperaturaValida(d.get("temperatura_pm")):
		rez.append((_("Temperatura"), textTemperatura(d["temperatura_pm"])))
		rez.append((_("Grafic CPU, zona normală"), _("sub %d °C") % TEMP_GALBEN))
	for s in d.get("senzori_temperatura", ()):
		if s["fel"] == "placa":
			eticheta, sursa = _("Temperatura plăcii"), _("Senzor placă")
		else:
			eticheta, sursa = _("Temperatura zonei termice"), _("Senzor termic")
		stare = s["stare"]
		if stare == "ok":
			valoare = "%s °C" % _grade(s["valoare"])
		else:
			texte = {"lipsa": _("senzor lipsă"), "gol": _("fișier gol"),
				"invalid": _("valoare invalidă"), "eroare": _("eroare de citire")}
			valoare = "%s (°C)" % texte.get(stare, _("se citește"))
		rez.append((eticheta, valoare))
		if stare == "ok" and s.get("istoric"):
			acum = int(monotonic())
			recent = [r for r in s["istoric"] if 0 <= acum - r[0] < 60]
			if recent:
				jos, sus = _grade(min(r[1] for r in recent)), _grade(max(r[2] for r in recent))
				if jos != sus:
					rez.append((_("Placa în ultimul minut"), "%s–%s °C" % (jos, sus)))
		rez.append((sursa, s["sursa"]))
	return rez


def randuriTextInformatii(d=None, numai_temperaturi=False):
	"""randuriInformatii as text rows aligned as in "Information" (" Label: value")."""
	import sys
	if sys.platform == 'win32':
		return []
	if d is None:
		d = citireFundal()
	randuri = randuriTemperaturi(d) if numai_temperaturi else randuriInformatii(d)
	if d.get("se_citeste"):
		randuri.append((_("Temperatura plăcii"), _("se citește")))
	return [u"  %s%s" % ((e + ":").ljust(max(LATIME_ETICHETA, len(e) + 3)), v) for e, v in randuri]


def textInformatii(inainte, dupa, d=None, numai_temperaturi=False):
	""""Information" text: given rows, processor ones, then the rest."""
	return u"\n".join(list(inainte) + randuriTextInformatii(d, numai_temperaturi) + list(dupa))


def textFaraSalt(eticheta, text):
	"""ScrollLabel.setText moves text to beginning; on a live refresh the position scrolled by user is restored."""
	lung = getattr(eticheta, "long_text", None)
	poz = None
	if lung is not None:
		try:
			poz = lung.position()
		except Exception:
			poz = None
	eticheta.setText(text)
	if poz is None or poz.y() >= 0:
		return
	try:
		lung.move(poz)
		if getattr(eticheta, "total", None):
			eticheta.updateScrollbar()
	except Exception as e:
		_jurnal("pozitia textului: %r" % (e,))


class InformatiiVii(object):
	"""Processor rows from a screen with scrollable text (HdsReceiverInfo from "Information"), rewritten at
	CEAS_INFORMATII_MS only while the screen is visible: the clock starts in onShown and stops in onHide and onClose.
	populate() gives the rows before and after once (text()); the clock reuses only the processor read (HdsProcesor.read,
	a few ms), does not redo the whole screen, and does not move the scrolled text (textFaraSalt)."""

	def __init__(self, ecran, ms=CEAS_INFORMATII_MS, nume_text="text", numai_temperaturi=False):
		from enigma import eTimer
		self.ecran = ecran
		self.nume_text = nume_text
		self.ms = ms
		self.numai_temperaturi = numai_temperaturi
		self.inainte = []
		self.dupa = []
		self.gata = False
		self.activ = False
		self.ceas = eTimer()
		self.ceas.callback.append(self.improspateaza)
		ecran.onShown.append(self.porneste)
		ecran.onHide.append(self.opreste)
		ecran.onClose.append(self.opreste)

	def porneste(self):
		self.activ = True
		self.ceas.start(self.ms, False)

	def opreste(self):
		self.activ = False
		self.ceas.stop()

	def text(self, inainte, dupa, d=None):
		"""From populate(): keeps other rows and returns full text."""
		self.inainte, self.dupa, self.gata = list(inainte), list(dupa), True
		return textInformatii(self.inainte, self.dupa, citireFundal() if d is None else d, self.numai_temperaturi)

	def improspateaza(self):
		if not self.gata or not self.activ:
			return
		try:
			textFaraSalt(self.ecran[self.nume_text], textInformatii(self.inainte, self.dupa, citireFundal(1.0), self.numai_temperaturi))
		except Exception as e:
			_jurnal("informatiile: %r" % (e,))


def textEcranInformatii(ecran, inainte, dupa, numai_temperaturi=False):
	"""From populate() of the "Information" screen: the entire text, with processor rows between `inainte` and `dupa`.
	The actual screen has screen.procesorVii (InformatiiVii, live refresh); the fake screen of the web page
	(informatii_web._textEcran) does not have it and receives a fresh read at each request."""
	import sys
	if sys.platform == 'win32':
		return '\n'.join(list(inainte) + list(dupa))
	vii = getattr(ecran, "procesorVii", None)
	if vii is not None:
		return vii.text(inainte, dupa)
	return textInformatii(inainte, dupa, citireFundal(), numai_temperaturi)


def temperaturaCuloare(t):
	""""normal", "yellow" (80-94 °C) or "red" (from 95 °C)."""
	if t is None or t < TEMP_GALBEN:
		return "normal"
	if t < PAZA_COBORARE:
		return "galben"
	return "rosu"


# ---------------------------------------------------------------- graph (the "Processor" screen and web page)

NUME_GRAFIC = {
	60: N_("Ultima oră"),
	30: N_("Ultimele 30 de minute"),
}

TITLU_GRAFIC = {
	60: N_("Temperatura în ultima oră"),
	30: N_("Temperatura în ultimele 30 de minute"),
}

# %d: TEMP_GALBEN, then PAZA_COBORARE
LEGENDA_GRAFIC = N_("Linia colorată: temperatura cea mai mare din fiecare minut, galbenă de la %d °C, roșie de la %d °C. "
	"Barele de jos: viteza procesorului, galbene când a încetinit de căldură. Liniile drepte: unde încetinește procesorul "
	"(întreruptă: unde revine).")
ISTORIC_DE_LA = N_("Istoricul începe de la %s.")
ISTORIC_ACUM = N_("Istoricul începe acum %s.")

# drawing colors on TV, 0xAARRGGBB like at eCanvas (AA = transparency, 0 = opaque), those of the HDSatelit skin;
# culoriGrafic() takes them from the active skin when it has them. All are opaque (fill does not mix).
CULORI_GRAFIC = {
	"fundal": 0x0010162A,               # hdsPanelDialog, without transparency
	"grila": 0x002A3350,                # hdsTrack
	"eticheta": 0x00AEB9CC,             # hdsLabel: scale, hours, mode names, mode change lines
	"normal": 0x009FB4FF,               # hdsBrandLight: temperatura sub TEMP_GALBEN
	"galben": 0x00F1C40F,               # hdsWarn: from TEMP_GALBEN
	"rosu": 0x00FF6B5E,                 # hdsBad: from PAZA_COBORARE
	"frecventa": 0x005F6D9F,            # hdsBrandLight blended 55% with background (contrast 3.6 against background)
	"frecventa_caldura": 0x00F5B83D,    # hdsAmber
	"prag_mod": 0x00F5B83D,             # hdsAmber: mode heat steps and return (dashed)
	"prag_paza": 0x00FF6B5E,            # hdsBad
	"prag_driver": 0x00FF6B5E,          # hdsBad
	"inceput": 0x00667085,              # hdsDisabled
}

# color from drawing -> color name from skin (culoriGrafic)
CULORI_SKIN_GRAFIC = {
	"fundal": "hdsPanelDialog",
	"grila": "hdsTrack",
	"eticheta": "hdsLabel",
	"normal": "hdsBrandLight",
	"galben": "hdsWarn",
	"rosu": "hdsBad",
	"frecventa_caldura": "hdsAmber",
	"prag_mod": "hdsAmber",
	"prag_paza": "hdsBad",
	"prag_driver": "hdsBad",
	"inceput": "hdsDisabled",
}


def _amestec(a, b, parte):
	"""Color a blended with b (part = how much of a), without transparency."""
	rez = 0
	for deplasare in (16, 8, 0):
		ca, cb = (a >> deplasare) & 0xFF, (b >> deplasare) & 0xFF
		rez |= int(round(cb + (ca - cb) * parte)) << deplasare
	return rez


def culoriGrafic(colorNames=None):
	"""CULORI_GRAFIC, with active skin colors (skin.colorNames: name -> gRGB) where it has them. All are opaque;
	frequency is the "normal" color mixed with the background."""
	rez = dict(CULORI_GRAFIC)
	if colorNames is None or not hasattr(colorNames, "get"):
		return rez
	for cheie, nume in CULORI_SKIN_GRAFIC.items():
		c = colorNames.get(nume)
		if c is None:
			continue
		try:
			rez[cheie] = c.argb() & 0xFFFFFF
		except Exception:
			pass
	rez["frecventa"] = _amestec(rez["normal"], rez["fundal"], 0.55)
	return rez


def numeGrafic(minute):
	return _(NUME_GRAFIC.get(minute, NUME_GRAFIC[GRAFIC_MINUTE[0]]))


def titluGrafic(minute):
	return _(TITLU_GRAFIC.get(minute, TITLU_GRAFIC[GRAFIC_MINUTE[0]]))


def textLegendaGrafic():
	return _format(_(LEGENDA_GRAFIC), LEGENDA_GRAFIC, (TEMP_GALBEN, PAZA_COBORARE))


def textIstoricMemorie():
	"""Where history stays (without keys: same phrase on TV and in web)."""
	return _("Istoricul se ține numai în memorie și începe din nou când repornește receptorul.")


def textDescriereGrafic():
	"""Description of "Graph" row from "Processor" screen."""
	return _("Alege cu stânga, dreapta sau OK cât timp arată graficul.") + " " + textIstoricMemorie()


def textIstoric(g):
	""""History starts from 14:05." when history is shorter than graph; otherwise empty. A translation with other formatting
	signs does not throw (_format)."""
	u = g.get("inceput_in_urma")
	if u is None or u >= g.get("minute", GRAFIC_MINUTE[0]):
		return ""
	if g.get("inceput_ora"):
		return _format(_(ISTORIC_DE_LA), ISTORIC_DE_LA, (g["inceput_ora"],))
	return _format(_(ISTORIC_ACUM), ISTORIC_ACUM, (textDurata(u * 60),))


def praguriMod(mod, pl):
	"""Lines of a mode: [(°C, type)]. "mode": heat steps (from scale: Performance PERF_COBORARE, Automatic
	AUTO_COBORARE); "return": Performance rises back only below PERF_URCARE (dashed line). Normal and Cool do not have
	their own lines."""
	rez = []
	if not pl:
		return rez
	sc = scara(mod, pl)
	for khz, prag in sc[1:]:
		rez.append((prag, "mod"))
	if mod == "performanta" and len(sc) > 1:
		rez.append((PERF_URCARE, "revenire"))
	return rez


def praguriGrafic(mod, pl=None, pd=None):
	"""Threshold lines reaching the right side of the graph: [(°C, short mode name or "", type)]. "mode" and "return"
	type: mode-specific (praguriMod); "guard": common guard, in any mode; "driver": driver guard (pm_temp), only
	when enabled."""
	nume = numeMod(mod, scurt=True)
	rez = [(t, nume, fel) for t, fel in praguriMod(mod, pl)]
	rez.append((PAZA_COBORARE, "", "paza"))
	if pd and pd.get("pornita") and pd.get("coborare"):
		rez.append((pd["coborare"], "", "driver"))
	return rez


def _ora(perete):
	lt = time.localtime(perete)
	return "%02d:%02d" % (lt.tm_hour, lt.tm_min)


def _oreGrafic(minute, perete, pas=5):
	"""Marks below the graph at every `pas` round minutes of the clock, at most `minute` back:
	[(minutes ago, "14:10", every ten)]. With receiver clock unset: "10 min", "20 min" ... "60 min" (how far
	back, same short format until the end)."""
	rez = []
	if perete >= CEAS_POTRIVIT:
		t = time.localtime(perete)
		prim = perete - (t.tm_min % pas) * 60 - t.tm_sec
		for k in range(minute // pas + 2):
			x = prim - k * pas * 60
			in_urma = (perete - x) / 60.0
			if in_urma > minute:
				break
			lt = time.localtime(x)
			rez.append((round(in_urma, 3), "%02d:%02d" % (lt.tm_hour, lt.tm_min), lt.tm_min % 10 == 0))
	else:
		for m in range(pas, minute + 1, pas):
			rez.append((float(m), _("%d min") % m, m % 10 == 0))
	return rez


def istoricGrafic(minute=None, p=None, acum=None, perete=None):
	"""Graph data for the last `minute` minutes (screen and web page): {"minutes", "running", "version", "points",
	"segments", "bottom", "top", "ftop", "thresholds", "hours", "inceput_in_urma", "inceput_ora"}.

	points, oldest first: [{"in_urma", "duration", "tmax", "tmed", "fmhz", "heat", "linked", "mode"}]; the minute
	ends now in_urma minutes ago (current minute: 0) and lasted duration minutes (current minute: how much has
	passed of it); tmax and tmed in °C (None if no temperature), fmhz frequency average; linked: the previous minute
	is also in the graph; mode: the mode applied in that minute. segments: time chunks of each mode, [{"mod",
	"name", "de_la", "pana_la", "thresholds"}] (de_la/pana_la in minutes ago; first starts at the left edge, last ends
	now), with mode lines (praguriMod). thresholds: lines reaching the right (current mode, common guard, driver
	guard only when temperature exceeded 100 °C). bottom/top: scale in °C, every ten, with data and lines
	inside and 5 °C above; ftop: highest step, in MHz. A small copy of the history and simple calculations, without
	file reads (except driver thresholds, read once): can be called from the main thread."""
	p = p or procesor()
	minute = minute if minute in GRAFIC_MINUTE else GRAFIC_MINUTE[0]
	acum = p.ceas() if acum is None else acum
	perete = time.time() if perete is None else perete
	inceput, randuri, versiune = p.istoric.instantaneu()
	puncte = []
	anterior = None
	mod_ant = None
	for r in randuri:
		i, tmax, tsuma, tnumar, fsuma, fnumar, caldura = r[:7]
		mod = r[7] if len(r) > 7 and r[7] in MODURI else None
		start = inceput + i * 60.0
		sfarsit = min(start + 60.0, acum)
		in_urma = max(0.0, acum - sfarsit) / 60.0
		if in_urma >= minute:
			mod_ant = mod or mod_ant
			continue
		mod = mod or mod_ant or p.mod
		mod_ant = mod
		puncte.append({
			"in_urma": round(in_urma, 3),
			"durata": round(max(0.0, sfarsit - start) / 60.0, 3),
			"tmax": tmax,
			"tmed": round(float(tsuma) / tnumar, 1) if tnumar else None,
			"fmhz": int(round(float(fsuma) / fnumar / 1000.0)) if fnumar else None,
			"caldura": bool(caldura),
			"legat": anterior is not None and i == anterior + 1,
			"mod": mod,
		})
		anterior = i
	if p.trepte:
		trepte, folosite, fab = p.trepte, p.trepte_folosite or p.trepte, p.fabricant
	else:
		try:
			trepte, folosite, fab = _treptePlafon()
		except Exception:
			trepte, folosite, fab = [], [], None
	pl = plafoane(folosite, fab) if folosite else None
	segmente = []
	for x in puncte:
		if segmente and segmente[-1]["mod"] == x["mod"]:
			continue
		stanga = float(minute) if not segmente else min(float(minute), x["in_urma"] + x["durata"])
		if segmente:
			segmente[-1]["pana_la"] = stanga
		segmente.append({"mod": x["mod"], "de_la": stanga, "pana_la": 0.0})
	if not segmente:
		segmente.append({"mod": p.mod, "de_la": float(minute), "pana_la": 0.0})
	for s in segmente:
		s["nume"] = numeMod(s["mod"], scurt=True)
		s["praguri"] = praguriMod(s["mod"], pl)
	temperaturi = [x["tmax"] for x in puncte if x["tmax"] is not None]
	pd = pazaDriver()
	if not temperaturi or max(temperaturi) <= 100:
		pd = None       # driver line only when temperature passed 100 °C (otherwise it is in screen note)
	praguri = praguriGrafic(segmente[-1]["mod"], pl, pd)
	jos = GRAFIC_JOS
	if temperaturi:
		jos = min(jos, int(math.floor((min(temperaturi) - 5) / 10.0)) * 10)
	jos = max(0, jos)
	linii = [t for s in segmente for t, fel in s["praguri"]] + [t for t, nume, fel in praguri]
	sus = max(temperaturi + linii + [PAZA_COBORARE]) + 5
	sus = min(GRAFIC_SUS_MAX, int(math.ceil(sus / 10.0)) * 10)
	frecvente = [x["fmhz"] for x in puncte if x["fmhz"]]
	fsus = max([max(trepte) // 1000 if trepte else 0] + frecvente)
	return {
		"minute": minute,
		"ruleaza": bool(p.pornit),
		"versiune": versiune,
		"puncte": puncte,
		"segmente": segmente,
		"jos": jos,
		"sus": sus,
		"fsus": fsus,
		"praguri": praguri,
		"ore": _oreGrafic(minute, perete),
		"inceput_in_urma": None if inceput is None else round(max(0.0, acum - inceput) / 60.0, 3),
		"inceput_ora": _ora(perete - (acum - inceput)) if inceput is not None and perete >= CEAS_POTRIVIT else "",
	}


def fontGrafic(inaltime):
	"""Text size in graph (scale, hours, threshold values, modes), by canvas height."""
	return max(14, min(21, int(round(inaltime * 0.073))))


def _pozitiiEtichete(etichete, rand, f, sus_lim, jos_lim):
	"""Text boxes in the right column: {°C: y}. Lines stop before the column, so each text sits exactly aligned
	with its line (like on a scale); when two lines are too close, texts move apart as needed so the letters
	(about 0,73 of font size, centered in the box) do not touch, in the same order as the lines. Boxes
	remain between sus_lim and jos_lim."""
	departe = 0.84 * f + 2
	lo, hi = sus_lim + rand / 2.0, jos_lim - rand / 2.0
	ordine = sorted(etichete, key=lambda e: e[1])
	centre = [min(max(y, lo), hi) for t, y in ordine]
	for i in range(1, len(centre)):
		centre[i] = max(centre[i], centre[i - 1] + departe)
	if centre and centre[-1] > hi:
		centre[-1] = hi
		for i in range(len(centre) - 2, -1, -1):
			centre[i] = min(centre[i], centre[i + 1] - departe)
	return dict((t, int(round(c - rand / 2.0))) for (t, y), c in zip(ordine, centre))


def _latimeText(text, f):
	"""Width of a text in px, with a margin (Hds fonts: at most ~0.62 of font size per letter)."""
	return int(len(text) * f * 0.62) + 4


def desenGrafic(g, latime, inaltime, culori=None, font=None):
	"""Graph as drawing operations on a canvas width x height (Screens/HdsProcesor.py gives them to a CanvasSource):
	("fill", x, y, l, h, color), ("line", x0, y0, x1, y1, thickness, color), ("circle", x, y, radius,
	color), ("text", x, y, l, h, color, text, alignment), alignment "left", "right" or "center". Fills and texts
	have integer coordinates. font: text size (fontGrafic, enlarged by "Font size" if applicable).

	Layout: on the left the scale in °C (from 10 to 10); in the middle temperature, below the frequency band (one bar per
	minute, yellow when the ceiling was kept low by heat), at the bottom the hours; on the right a narrow column with
	the value of each line reaching there ("85 °C", in its color, aligned with the line, spaced as needed to not overlap)
	and the top step of the band ("1600"). Lines stop before the column, and data never crosses through texts. Mode lines are drawn only on their mode's time
	chunk; when there are multiple modes in the graph, a vertical line separates the chunks and each mode's name sits
	at the top, above its chunk. Highest temperature of the minute: line colored like the temperature on screen
	(normal, yellow from TEMP_GALBEN, red from PAZA_COBORARE). Two minutes are linked only if they are consecutive (a
	history gap leaves a blank); a single minute and the current minute have a point."""
	c = dict(CULORI_GRAFIC)
	c.update(culori or {})
	latime, inaltime = int(latime), int(inaltime)
	if latime < 160 or inaltime < 100:
		return [("fill", 0, 0, max(0, latime), max(0, inaltime), c["fundal"])]
	minute = g.get("minute") or GRAFIC_MINUTE[0]
	f = int(font or fontGrafic(inaltime))
	rand = int(round(f * 1.35))
	st = int(round(f * 3.7))                   # "100 °C" on the left
	col = int(round(f * 3.4))                  # "115 °C", "1600" on the right
	x0, x1 = st, latime - col - 8
	pw = float(x1 - x0)
	segmente = [s for s in (g.get("segmente") or ()) if s.get("de_la", 0) > s.get("pana_la", 0)]
	fasie = rand if len(segmente) > 1 else 0   # sus: mode names, only when there are multiple
	sus_y = fasie + rand // 2 + 2
	jos_ore = inaltime - rand - 2              # band baseline; times below it
	banda = max(20, int(round(inaltime * 0.11)))
	sus_banda = jos_ore - banda
	jos_grafic = sus_banda - max(8, rand // 3)
	ph = float(jos_grafic - sus_y)
	tj, ts = g["jos"], g["sus"]
	if ts <= tj:
		ts = tj + 10

	def X(u):
		return x1 - min(float(minute), max(0.0, u)) * pw / minute

	def Y(t):
		return jos_grafic - (t - tj) * ph / (ts - tj)

	ops = [("fill", 0, 0, latime, inaltime, c["fundal"])]
	for t in range(tj, ts + 1, 10):
		y = int(round(Y(t)))
		ops.append(("fill", x0, y, x1 - x0, 1, c["grila"]))
		ops.append(("text", 0, y - rand // 2, st - 10, rand, c["eticheta"], u"%d °C" % t, "dreapta"))
	# hours: at one hour every 10 to 10 minutes, at 30 minutes from 5 to 5; with clock unset the text ("60 min") is longer,
	# and if it doesn't fit between two marks it is written only every second one (grid line remains on all)
	ore = [(u, text) for u, text, zece in g.get("ore") or () if u <= minute and (minute <= 30 or zece)]
	lt = max([int(round(f * 3.4))] + [_latimeText(text, f) for u, text in ore])
	sari = 2 if lt > pw * (10.0 if minute > 30 else 5.0) / minute - 4 else 1
	for k, (u, text) in enumerate(ore):
		x = int(round(X(u)))
		ops.append(("fill", x, sus_y, 1, jos_ore - sus_y, c["grila"]))
		if k % sari == 0:
			ops.append(("text", min(max(0, x - lt // 2), latime - lt), jos_ore + 2, lt, rand, c["eticheta"], text,
				"centru"))
	u = g.get("inceput_in_urma")
	if u is not None and u < minute:
		ops.append(("fill", int(round(X(u))), sus_y, 2, jos_ore - sus_y, c["inceput"]))
	# frequency band: "MHz" on the left, top step on the right
	fsus = g.get("fsus") or 0
	ops.append(("text", 0, sus_banda, st - 10, banda, c["eticheta"], "MHz", "dreapta"))
	if fsus > 0:
		ops.append(("text", x1 + 6, sus_banda, latime - x1 - 6, banda, c["eticheta"], "%d" % fsus, "stanga"))
	ops.append(("fill", x0, jos_ore, x1 - x0, 1, c["grila"]))
	for x in g["puncte"]:
		if not x.get("fmhz") or fsus <= 0:
			continue
		dr = int(round(X(x["in_urma"]))) - 1
		stg = max(x0, int(round(X(x["in_urma"] + x["durata"]))) + 1)
		if dr - stg < 1:
			continue
		h = max(2, int(round(banda * min(1.0, float(x["fmhz"]) / fsus))))
		ops.append(("fill", stg, jos_ore - h, dr - stg, h, c["frecventa_caldura"] if x.get("caldura") else c["frecventa"]))

	# threshold lines: for modes on their time slice (interrupted for return), guard across the full width
	def linie(t, fel, xa, xb):
		if not tj <= t <= ts or xb - xa < 2:
			return
		y = int(round(Y(t)))
		culoare = c.get("prag_" + ("mod" if fel == "revenire" else fel), c["prag_paza"])
		if fel != "revenire":
			ops.append(("fill", int(round(xa)), y - 1, int(round(xb - xa)), 2, culoare))
			return
		pas = max(14, int(round((xb - xa) / 20.0)))
		x = xa
		while x < xb - 2:
			ops.append(("fill", int(round(x)), y - 1, int(min(pas * 0.6, xb - x)), 2, culoare))
			x += pas

	praguri = g.get("praguri") or ()
	if segmente:
		for s in segmente:
			for t, fel in s.get("praguri") or ():
				linie(t, fel, X(s["de_la"]), X(s["pana_la"]))
		for t, nume, fel in praguri:
			if fel in ("paza", "driver"):
				linie(t, fel, x0, x1)
	else:
		for t, nume, fel in praguri:
			linie(t, fel, x0, x1)
	# mode segments: vertical change line and mode name at the top
	if fasie:
		for n, s in enumerate(segmente):
			xa, xb = X(s["de_la"]), X(s["pana_la"])
			if n > 0:
				ops.append(("fill", int(round(xa)) - 1, 0, 2, jos_ore - 0, c["eticheta"]))
			nume = s.get("nume") or ""
			if nume and xb - xa - 12 >= _latimeText(nume, f):
				ops.append(("text", int(round(xa)) + 6, 0, int(round(xb - xa)) - 12, fasie, c["eticheta"], nume, "stanga"))
	# data: highest temperature of each minute (colored)
	gros = max(3.0, round(inaltime / 90.0, 1))

	def centru(x):
		return x["in_urma"] + x["durata"] / 2.0

	vazute = []     # points in order; None = minute outside the graph (does not connect across it)
	for x in g["puncte"]:
		vazute.append(x if centru(x) <= minute else None)
	ultim = len(vazute) - 1
	for n, x in enumerate(vazute):
		if x is None or x["tmax"] is None:
			continue
		a = vazute[n - 1] if n > 0 and x.get("legat") else None
		if a is not None and a["tmax"] is not None:
			culoare = c[temperaturaCuloare(max(a["tmax"], x["tmax"]))]
			ops.append(("linie", X(centru(a)), Y(a["tmax"]), X(centru(x)), Y(x["tmax"]), gros, culoare))
		else:
			a = None
		urm = vazute[n + 1] if n < ultim else None
		urm_legat = urm is not None and urm.get("legat") and urm["tmax"] is not None
		if n == ultim:
			ops.append(("cerc", X(centru(x)), Y(x["tmax"]), gros * 1.4, c[temperaturaCuloare(x["tmax"])]))
		elif a is None and not urm_legat:
			ops.append(("cerc", X(centru(x)), Y(x["tmax"]), gros, c[temperaturaCuloare(x["tmax"])]))
	# right column: value of lines reaching here, outside the data
	etichete = [(t, Y(t)) for t, nume, fel in praguri if tj <= t <= ts]
	pozitii = _pozitiiEtichete(etichete, rand, f, fasie, jos_grafic)
	for t, nume, fel in praguri:
		if t not in pozitii:
			continue
		culoare = c.get("prag_" + ("mod" if fel == "revenire" else fel), c["prag_paza"])
		ops.append(("text", x1 + 6, pozitii[t], latime - x1 - 6, rand, culoare, u"%d °C" % t, "stanga"))
	return ops


# ---------------------------------------------------------------- start and stop (from mytest.py)

_ceas_mesaje = []


def _golesteMesaje():
	p = procesor()
	while p.mesaje:
		_arataMesaj(p.mesaje.popleft())


def _incalzitInAsteptare(Notifications):
	"""Messages "warmed up" not yet shown from the screen queue (user was in a menu): [queue entries]."""
	rez = []
	for x in list(getattr(Notifications, "notifications", None) or ()):
		try:
			if x[4] == "HdsProcesor" and x[3].get("text") not in (textRacit(), textRevenireNormal()):
				rez.append(x)
		except (IndexError, AttributeError, TypeError):
			continue
	return rez


def _arataMesaj(text):
	"""Short screen message, only from the main thread (appears over channel, or after exiting menu). Nothing shown
	in standby (would be stale upon wakeup). "cooled down" with a "warmed up" still unshown in queue:
	episode ended before user saw it, so it is removed and nothing is shown (the "Processor" screen and web page
	say it cooled down anyway)."""
	try:
		standby = sys.modules.get("Screens.Standby")
		if standby is not None and getattr(standby, "inStandby", None) is not None:
			return
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		if text == textRacit():
			vechi = _incalzitInAsteptare(Notifications)
			if vechi:
				for x in vechi:
					try:
						Notifications.notifications.remove(x)
					except ValueError:
						pass
				return
		Notifications.AddPopup(text, MessageBox.TYPE_INFO, 15, "HdsProcesor")
	except Exception as e:
		_jurnal("mesajul: %r" % (e,))


_pornireFundal = None


def _pregatestePornire():
	global _pornireFundal
	if _pornireFundal is not None or procesor().pornit:
		return
	from enigma import eTimer
	job = {"gata": False, "p": procesor(), "ceas": eTimer()}
	_pornireFundal = job
	def gata():
		global _pornireFundal
		if _pornireFundal is not job:
			return
		if not job["gata"]:
			job["ceas"].start(100, True)
			return
		_pornireFundal = None
		if "eroare" in job:
			_jurnal("pregatirea pazei: %s" % type(job["eroare"]).__name__)
			return
		initConfig(alegeri=job["alegeri"], disp=job["disp"])
		if job["disp"]:
			_pornestePregatit(job["p"], job["necurat"])
	def lucru():
		try:
			job["disp"] = disponibil()
			job["necurat"] = False
			if job["disp"]:
				job["p"].pregateste()
				job["necurat"] = job["p"].verificaProba()
			job["alegeri"] = alegeriMod()
		except Exception as e:
			job["eroare"] = e
		finally:
			job["gata"] = True
	job["ceas"].callback.append(gata)
	try:
		import _thread
		_thread.start_new_thread(lucru, ())
	except Exception as e:
		_pornireFundal = None
		_jurnal("pornirea pregatirii: %s" % type(e).__name__)
		return
	job["ceas"].start(100, True)


def porneste(pe_fir=False):
	"""From mytest.py: preparing readings on worker, then configuration and clock on the interface."""
	if pe_fir:
		return _pregatestePornire()
	initConfig()
	if not disponibil():
		_jurnal("cpufreq lipseste sau nu se poate scrie: nimic de pazit")
		return
	p = procesor()
	p.pregateste()
	_pornestePregatit(p, p.verificaProba())


def _pornestePregatit(p, necurat):
	from Components.config import config
	element = config.hds_procesor.mod
	salvat = element.saved_value if element.saved_value is not None else element.value
	if necurat and salvat in MODURI_ACCELERATE:
		# only a mode that accelerates switches to normal; a mode chosen afterwards (cool, normal) remains the user's choice
		_jurnal("doua porniri la rand incheiate necurat cu procesorul accelerat: modul trece pe normal")
		jurnalDisc("doua porniri incheiate necurat cu procesorul accelerat: modul trece pe normal")
		_salveazaAles(element, IMPLICIT)
		try:
			from Components.config import configfile
			configfile.save()
		except Exception as e:
			_jurnal("salvarea setarii: %r" % (e,))
		_arataMesaj(textRevenireNormal())
	valoare = config.hds_procesor.mod.value
	p.mod = valoare if valoare in MODURI else IMPLICIT
	p.porneste()
	_jurnal("paza pornita (modul %s, fabricant %s kHz, trepte %s)" % (p.mod, p.fabricant, p.trepte))
	try:
		from enigma import eTimer
		ceas = eTimer()
		ceas.callback.append(_golesteMesaje)
		ceas.start(10000, False)
		_ceas_mesaje.append(ceas)
	except Exception as e:
		_jurnal("ceasul mesajelor: %r" % (e,))


def laOprire():
	"""From mytest.py, at enigma2 exit."""
	global _pornireFundal
	job, _pornireFundal = _pornireFundal, None
	if job is not None:
		job["ceas"].stop()
	for ceas in _ceas_mesaje:
		try:
			ceas.stop()
		except Exception:
			pass
	del _ceas_mesaje[:]
	if _unic[0] is not None and _unic[0].pornit:
		_unic[0].laOprire()

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['_citeste_direct'])
