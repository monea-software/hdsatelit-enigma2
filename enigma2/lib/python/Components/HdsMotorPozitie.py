# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMotorPozitie.py - antenna position with motor, remembered between startups.
#
# Why: at startup the receiver sent the motor command every time, with "unknown position",
# even if the antenna was already on the last program's satellite. Cause: after startup the kernel doesn't know where the
# antenna is (frontend.cpp:477-478, sec.cpp:1020-1021), so the first tune passes the gate from sec.cpp:735 and sends 6E.
#
# Ce face:
#   - remembers, in /etc/enigma2/hds-motor-pozitie.json, the (position, command) pair of the core for each motor tuner,
#     only when the program on that tuner has a signal (M5 revision: the core treats the target as known even without
#     signal, upon timeout); a new pair seen without signal, a move in progress, or a forgotten position writes
#     "unknown". Written only upon change (rarely), to .new and then os.replace;
#   - at each write it puts a new mark (16 random hexadecimal digits) in the file and the same mark in FISIER_SEMN
#     (/home/root/hds-motor-pozitie.semn): outside /etc/enigma2, so it does not enter the settings copy (which takes the
#     whole folder), and on the image partition, so a flash deletes it. First the file, then the mark;
#   - at startup, once, it gives the pair back to the core (hdsRestoreRotorPosition) only if the two marks are equal (the file was
#     written by the previous startup itself), if the tuner settings have the same footprint, and if the core does not already know
#     the position. The first tune on the same satellite calculates the same command, so nothing leaves for the motor; on another
#     satellite the command leaves, but with a known departure;
#   - settings copy from 04:33 had 13,0E, antenna was moved to 19,2E before
#     flash, and after flash the copy put back gave the kernel 13,0E: Magic TV started without command, so without signal.
#     A copy is old by its nature, and the antenna can move between the copy and putting it back. Now a file coming from
#     a copy (after flash, from menu, with PC kit) has the mark from the copy time, and after flash the mark from /home/root
#     is missing: position is not restored and the first tuning sends the command. Any crash between the two writes
#     leaves different marks: still "not restored", the safe part. Pairs of a foreign file are not trusted even after
#     the first write (they are written "unknown"); tuner entries remain (Components/HdsLocul.py, pozitiiExista);
#   - net: if the antenna was moved while the receiver was off (by hand, with another receiver), the restored position would
#     leave it without command. The program on the motor tuner that stays without signal PLASA_S seconds in a row (same
#     satellite; counting starts again at a program on another satellite and when the tuner is no longer the program's), as long
#     as the kernel has not moved the antenna, makes the restored position look and the program start again once:
#     stopped, ELIBERARE_CANAL_MS pause on eTimer, started. An immediate start of the same program would take the channel
#     kept by the kernel for another 3 s (lib/dvb/dvb.cpp:697-711, ReleaseUse/AddUse 1660-1680), without new tuning, so
#     without motor command: that is how it remained without signal (same trap, solved the same way, in Components/HdsLnbAplicare.py:32-35
#     and 55). Any movement of the kernel disarms the net (then the command left anyway); the signal confirms it; after one
#     use it does not re-arm until the next startup (no loops). Under a recording on the antenna, the program does not
#     stop (its channel remains the same): position is looked at, command leaves at the next tuning. A user zap in the
#     pause has precedence (net program does not start); standby in pause receives the program, to start it upon waking.
#   - after flash the first tune sent the command, and the antenna did not reach
#     19.2E; the screen stayed ~6 minutes on rotation (core's maximum time for unknown departure, 360 s), then remained without
#     signal. Two new things, in the same heartbeat:
#       * ceiling: the maximum time when the departure is unknown is calculated from the learned speed and the visible arc
#         (Components/HdsMotorPlafon.py); it is set at restore, before the first zap, and from the heartbeat when something
#         changes (a learned move, the location);
#       * arrival net: a core move finished without signal (hdsRotorArrived = 1: max time elapsed, or motor stopped
#         after current), after which the program on the same tuner and same satellite still has no signal at SOSIRE_ASTEPTARE_MS
#         from stop: position is forgotten, and the program stops and starts again after ELIBERARE_CANAL_MS (same
#         path as the net above), so the command is sent once more. At most once per move: the move started by this
#         retry has no retry. A user zap takes precedence (different satellite, different program in pause); nothing is
#         done under a recording on the antenna, with the tuner taken by another screen or motor commands. Also applies
#         to the first move after boot or flash. A confirmed lock seen after stop (at least SOSIRE_SEMNAL_MARJA_S),
#         even if lost until judgment (weak transponder), says the antenna has arrived: the command is no longer sent.
#         When the antenna was on the departure satellite at the start of the move (lock confirmed there with
#         at most PLECARE_DOVEDITA_S before; command not followed by motor or motor left on the way), the position is not
#         forgotten, but set to departure with command -1: the core sends stops and the command with the known path
#         (e.g., 8, 4 degrees and ~6 s on 18 V), not the longest path (84 degrees, 43 s on 18 V towards a vertical
#         transponder, which cannot be caught on 18 V); this move does not enter speed learning
#         (HdsMotorViteza.faraInvatare: antenna could already be on the way). Without this proof (position played at start,
#         tuner free for a long time) the position is forgotten, as before; if signal still doesn't come, the recovery
#         below sends the command with the longest path.
#   - motorized antenna was moved away from the channel satellite by something other
#     than the receiver (three times in one evening; no command following the motor), and the kernel, which still
#     thought it was there, retuned upon signal loss without a motor command (goto_omis, sec.cpp). Recovery: the motorized
#     tuner without signal for READUCERE_S seconds in a row, with the motor stopped and the position thought to be
#     equal to the channel satellite (of the program on TV or of a recording on that tuner, and in standby): the position
#     is forgotten and the tuner tunes again to the same channel (eDVBSatelliteEquipmentControl.hdsReaduceAntena, like
#     the kernel retuning after loss), so the same sequence as a zap starts (two stops, then command to the same satellite),
#     without stopping the program or recording. A command to the position the motor already has does not move it.
#     No signal after attempt: the next one after READUCERE_PASI_S, after how many consecutive attempts did not bring
#     the signal (2 min, 2 min, 10 min, then at 30 min), never in a tight loop; signal held READUCERE_STABIL_S after
#     a recovery makes the next loss start again from
#     READUCERE_S (antenna left again a few minutes after a successful recovery). Not done: on tuners without a
#     motor, while the motor is moving, with the motor screens or page, Signal finder, scanning, LNB test, test lock,
#     in standby without anything running, while one of the above nets is working. Nothing is said on TV (the automatic
#     panel stays hidden while the recovery move runs, the black screen remains at No signal); the status is visible
#     only on the antenna web page and in /api/motor (stareReaducere), and each step enters the motor log (row
#     "recovery": started, semnal_revenit with time until signal and how long the motor ran, fara_semnal with next attempt,
#     finished, refused). The recovery move does not have the arrival net retry (it has its own steps).
#   - Motor follow-up: attempt 2 sent a single command to 19.2E (two stops and 6E), at 18V, using
#     the longest path (88.7 degrees) and 107s kernel wait, but the dish did not move; the next attempt would have
#     occurred only after 10 min (second step, because the signal brought by attempt 1 lasted only ~55s). The
#     same command sent again brought the signal twice (09:45, 20:19), and manual return via 13.0E
#     worked. Without powerMeasurement, DiSEqC has no feedback: it is unclear if the motor received the command
#     or is moving; the only sign is the signal not appearing even after the longest path. Therefore, after an
#     attempt without signal, the next one comes after 2 min (not 10) and, when possible, it uses a different
#     position (detour): the TV program stops (screen is black anyway), the tuner is taken as in Signal Finder
#     (HdsGasireSemnal.LuareTuner, with the extension coordinator) and tunes to a transponder of the tuner's
#     satellite closest to the channel's, at least OCOLIRE_MIN_GRADE degrees from the motor and above the horizon
#     (on the test receiver 13.0E), first a horizontal one (18V all the way), with the position forgotten: two stops,
#     command, and 18V for the longest path (lib/dvb/hdsrotire.h). Upon signal there, when movement stops in the
#     kernel or after the longest path to it (_drumMaximS, same calculation as HdsMotorPlafon) plus
#     OCOLIRE_PRINDERE_S, the position is forgotten again and the program starts
#     (skipping parental control as it already passed), so the command to the channel's satellite also leaves
#     with unknown position, 18V for the longest path; from here, the attempt is judged like a direct one.
#     Detour is performed only for the TV program, with nothing else on the tuner: not during a recording (it would
#     stop it), not with a network stream or stream server client, not in standby, not with a recording starting
#     within OCOLIRE_INREGISTRARE_S; otherwise, the attempt is direct, as before. Attempt 1 is always direct, and
#     until signal, at most OCOLIRE_MAX detours are performed (a turned-off transponder, with the dish in place,
#     looks the same as a moved dish; after these, direct attempts remain, at 10 and 30 min, which do not move the
#     motor if it is already there). The detour stops on user zap (program starts), standby (program receives
#     Standby screen), recording, dish or motor command screen (program restarts, position forgotten), or tuner
#     request by an extension (program starts when tuner is released). Motor follow-up: rows "ocolire", "ocolire_semnal"
#     / "ocolire_fara_semnal" (end of detour path, then back), "ocolire_refuzata" (with code; attempt goes
#     direct), "ocolire_oprita"; the request announced to the kernel names the position ("ocolire prin 13,0E",
#     "inapoi pe 19,2E"), thus showing it in motor commands follow-up. In /api/motor: "ocolire" and "esecuri".
#   - Before a recovery move, try up to REFERINTE_MAX other carriers on the target satellite
#     without moving the dish. Exclude known twins, then require a unique lamedb identity even
#     for learned and XML references. A lock starts the PAT/SDT check. Only a match proves
#     the dish is in place and allows playback to resume without a motor command.
#     The same check applies after a move and when verifying the position restored at startup.
#     Never interrupt a recording or stream. Skip verification during standby, near a scheduled
#     recording, or without usable references. Keep the existing limits on recovery detours.
#     The motor trace and /api/motor expose the verification and its result.
#   - Zaps on the SAME satellite while signal is missing no longer postpone the return: 8s zaps, all on the channel's
#     satellite and all without signal, used to make a new sequence each zap (READUCERE_S counted again from zap)
#     and stopped the check, so the command to the motor came only after zaps stopped. Now a zap on the same satellite
#     (same orbital position, program on the same tuner) keeps the sequence: the loss is counted from its beginning,
#     checks, attempts, steps, and detours remain, only the sequence program changes (_zapAcelasiSatelit). The new
#     program has ZAP_PRINDERE_S to lock by itself before a check or attempt takes its tuner (zaps more frequent than
#     that still postpone, but only while they last). After the check showed the dish in place or after signal
#     returned, there is no return to postpone: the first zap starts a new sequence, as before, and subsequent
#     ones keep it (new program check comes at READUCERE_S from the first zap, not the last). Zap on the same
#     satellite during the check no longer stops it: the requested program cannot tune while the tuner belongs
#     to the check, so it stops and starts at its end, instead of the stopped one (with position known when dish is
#     in place, with position forgotten, so with command to the same satellite, when it is not); "verificare_zap" row
#     in follow-up (_zapInVerificare). Same for the position net played at startup: a zap on the same satellite does
#     not restart it. Zap on another satellite or tuner, standby, motor commands (screen, web, menu), dish screens,
#     a recording continue to stop the check and return, as before. While an attempt move is running, a zap on the
#     same satellite (position is forgotten) makes the kernel send the command to the same target again: the move
#     is still the return's (it judges it, not the arrival net). The detour also stops on a zap, as before; on the channel's
#     satellite, the zap's tuning (position is forgotten by detour) brings the dish back and is judged as the
#     detour's return, so steps and limits remain, and the arrival net no longer sends the command again.
#   - The return had endless steps (every 30 min all night, each with check and motor at 18V for 68-98s),
#     even when the dish caught nothing anywhere (support 737979, Octagon SF8008, DiSEqC 1.2 motor). OE-Alliance
#     no longer moves the dish by itself after a move without signal (target position remains known, so re-tuning
#     from loss does not send the command). Now the return performs at most READUCERE_INCERCARI_MAX attempts per
#     loss (at 15s, then after READUCERE_PASI_S), then stops: "oprita" row in motor follow-up, "oprita"
#     in /api/motor, and a single message on TV (Tools.Notifications, with ID, closes itself) that the dish
#     catches no signal on that satellite, with what the user can check. It is not a safety limit, it is the end
#     of a loop. The return starts again, from zero, at another satellite, when signal returns and
#     when the user opens a dish or motor command screen (Rotate dish, Signal finder, tuner configuration); a
#     check showing the dish in place also counts attempts from zero, as before.
import json
import os
import sys

from Components import HdsMotorTuner as T

FISIER = "/etc/enigma2/hds-motor-pozitie.json"
FISIER_SEMN = "/home/root/hds-motor-pozitie.semn"
BATAIE_MS = 2000
PLASA_S = 15
# The last used channel remains kept for 3s after stop (dvb.cpp:774-790); with 3.5s the program takes a new channel.
ELIBERARE_CANAL_MS = 3500
# Arrival net: after stop without signal, the kernel tunes one more time (SET_FRONTEND, sec.cpp:907-909), and signal
# may come then; only after so many milliseconds without signal is the command sent again.
SOSIRE_ASTEPTARE_MS = 8000
# A stop older than that (seen only now) is no longer judged.
SOSIRE_VECHE_MS = 60000
# Same move: same target, same command, and startup within at most so many milliseconds (like HdsMotorViteza).
POTRIVIRE_MS = 1500
# Resume move: the one starting on the same tuner, to the same target, within so many milliseconds from the
# program start by resume.
RELUARE_VALABILA_MS = 30000
# Arrival net: a confirmed lock (motor stopped, believed position = channel satellite) seen at least so many
# seconds after stop says the dish has arrived, even if at judgment the signal was lost again (margin: at
# stop the kernel tunes again, and the state read right then may be from the previous tuning).
SOSIRE_SEMNAL_MARJA_S = 1.0
# Move departure is proven by signal when the program had a confirmed lock on the departure satellite at most
# so many seconds before the move start (beat is 2s; zap comes immediately after).
PLECARE_DOVEDITA_S = 10
# Return: so many seconds without signal, with motor stopped and dish believed on satellite.
READUCERE_S = 15
# After an attempt without signal, the next one after 2 min, then after 5 min (from attempt start), after how many
# consecutive attempts brought no signal: the second command comes quickly (motor follow-up: same command sent again brought
# the dish), the third more rarely.
READUCERE_PASI_S = (120, 300)
# So many consecutive attempts without signal on a loss, then the return stops (message on TV, once) until another
# channel, another satellite, signal, or a dish screen.
READUCERE_INCERCARI_MAX = 3
# Stop message: notification ID (replaces one still shown) and how long it stays on screen.
MESAJ_OPRITA_ID = "HdsReaducereOprita"
MESAJ_OPRITA_S = 30
# Signal held for so many seconds after a return: the next loss starts again from READUCERE_S; a shorter
# return (signal that locks and loses) continues the steps.
READUCERE_STABIL_S = 60
# An attempt without move seen in the kernel, or with motor running for so long, is judged anyway (guard).
READUCERE_JUDECATA_MAX_S = 600
# The dish returns from afar in ~55-60s (measured: 50-58s until signal at each manual return): an attempt
# is not counted as without signal earlier than that from its start.
READUCERE_JUDECATA_MIN_S = 120
# signal received during movement: row waits for motor stop (how long it ran) at most this many seconds
READUCERE_OPRIRE_MAX_S = 10
# Automatic panel shows a move still stopped HdsMotorStare.MILISECUNDE_DUPA_SOSIRE: after return it remains hidden for that
# long, plus margin.
READUCERE_PANOU_MARJA_MS = 1000
CERERE_READUCERE = "readucere: incercarea %d"
# Detour: its satellite is at least so many motor degrees from the channel's (motor must truly move, and
# the channel satellite beam is no longer caught there).
OCOLIRE_MIN_GRADE = 5.0
# At most so many detours per dish departure (after them the dish no longer wanders, direct attempts remain, rare); a
# check showing the dish in place (or another program) counts them from zero again.
OCOLIRE_MAX = 1
# No detour when a recording starts within so many seconds (tuner would be taken by us), stopped at less than that.
OCOLIRE_INREGISTRARE_S = 300
OCOLIRE_INREGISTRARE_OPRIRE_S = 60
# Tuner must come within so many seconds (LuareTuner retries 3s after program stop).
OCOLIRE_LUARE_MAX_S = 10
# Kernel move to detour not seen after so many seconds and tuning exited from TUNING: it finished without movement.
OCOLIRE_PORNIRE_S = 5
# Path to detour when it cannot be calculated as the longest (location or speed unknown).
OCOLIRE_DRUM_IMPLICIT_S = 120
# Beyond the longest path to detour: signal lock there (and, on a vertical transponder, the end of holding at 18V,
# calculated by kernel with its margin; test on receiver: holding 64.4s, calculated path ~61s).
OCOLIRE_PRINDERE_S = 10
NUME_OCOLIRE = "Readucerea antenei"
# Reference check: how many transponders of the same satellite are tried, how many are remembered on the satellite.
REFERINTE_MAX = 2
REFERINTE_TINUTE = 4
# Zap from a channel with signal: last confirmed lock of the previous channel is at most so many seconds before the first
# beat without signal on the new channel (two BATAIE_MS beats and margin).
DUPA_ZAP_S = 5
# Zap on the same satellite while signal is missing: the program chosen by the user has so many seconds to lock by itself
# (how long the black screen waits until "No signal") before a check, attempt, or net takes its tuner; loss counting
# does not start again at zap.
ZAP_PRINDERE_S = 4
# Start reading at the first lock to catch short reception windows on weak signals.
VERIFICARE_TABELE_S = 4
VERIFICARE_PRINDERI = 1
# Re-tuning without motor (MOT1) lasts so many seconds: during them, the loss that continues switches to return.
REACORDARE_VALABILA_S = 90
# A brief lock during startup or a fade is not proof of stable reception.
POZITIE_STABILA_S = 30
# Reference never locked, signal lost across many checks, no further attempts (on .129: 10921 H on
# 19.2E no carrier in all 5 checks on 26.11, while 11171 H locked twice); one ever locked remains.
REFERINTA_ESECURI_MOARTA = 2
# Legacy simulations can still exercise recovery without the initial quiet retune.
READUCERE_MOT1 = True
# MOT1: a reference left without signal in a check where another reference of the same satellite locked is dead
# (transponder no longer broadcasting: 10921 H on 19.2E); no further attempts until interface
# reboot. Antenna found in place: next check (still without rotation) in 10 min, then 30 min.
VERIFICARE_PASI_S = (600, 1800)
# Waiting for lock on a reference when kernel time cannot be read.
VERIFICARE_PRINDERE_S = 8
# Two transponders are the same at the same polarization and frequency within at most this many kHz.
VERIFICARE_TOLERANTA_KHZ = 2000
# The twin of a reference on another satellite: same polarization and rate, frequency within at most this many kHz
# (demodulator lock margin, over the few kHz differences between lists).
VERIFICARE_GEAMAN_KHZ = 3000
CERERE_VERIFICARE = "readucere: verificarea %d, transponderul %d din %d: %s"
CERERE_VERIFICARE_PRINS = "readucere: verificarea %d, receptionat %s: antena la locul ei"
CERERE_VERIFICARE_FARA = "readucere: verificarea %d, fara semnal pe %s"
CERERE_VERIFICARE_REFUZATA = "readucere: verificarea %d refuzata: %s"
CERERE_VERIFICARE_OPRITA = "readucere: verificarea %d oprita: %s"
CERERE_VERIFICARE_ZAP = "readucere: verificarea %d continua dupa zap pe acelasi satelit"
CERERE_OCOLIRE = "readucere: incercarea %d, ocolire prin %s"
CERERE_INAPOI = "readucere: incercarea %d, inapoi pe %s"
CERERE_OCOLIRE_OPRITA = "readucere: incercarea %d, ocolirea oprita: %s"
# row codes "ocolire_refuzata"
OCOLIRE_COD_TUNER = -11      # Tuner could not be taken (a transmission, an extension): program was put back.
OCOLIRE_COD_ACORD = -12      # Kernel refused tuning on the bypass transponder.
MOTIV_ZAP = "zap"
MOTIV_STANDBY = "standby"
# Screens holding the tuner or antenna settings (same as Components/HdsLnbAplicare.ECRANE_OCUPATE).
ECRANE_ANTENA = ("NimSetup", "ServiceScan", "ScanSetup", "ScanerSatelit", "ScanerMaiMultiSateliti", "Satfinder",
	"HdsDishMotorEcran", "PositionerSetup", "HdsPositionerSetup", "DiseqcTester", "HdsDabPrincipal",
	"HdsT2miPrincipal", "ConfigLNB")

_unic = None


def pozitie():
	global _unic
	if _unic is None:
		_unic = PozitieMotor()
	return _unic


def orbitalReceptionat(slot):
	"""Never return the last service's proof after a zap or a new movement."""
	if _unic is None:
		return None
	entry = _unic._nit.get(slot)
	if entry and entry[0] == _unic._programCurent():
		probe = entry[1]
		if probe.gata and _unic._aceeasiMiscare(T.controlSec(), slot, entry[2]):
			nav = T._navigatie()
			if nav and T.demuxProgram(nav.getCurrentService()) == entry[3]:
				return _unic._pozitiaPrimita(T.controlSec(), slot, entry)
	return None


def _identitate(citite, cerute):
	"""(TSID, ONID) of the tables against those of the transponder asked for: True = the same, and numbers of its own; False = another transponder;
	None = not known, or numbers that say nothing (0, FFFF; 1 / 1 on both sides, as left by the encoder)."""
	try:
		citite, cerute = tuple(citite), tuple(cerute)
		if len(citite) != 2 or len(cerute) != 2 or not all(0 < n < 0xFFFF for n in citite + cerute):
			return None
	except TypeError:
		return None
	return False if citite != cerute else citite != (1, 1) or None


def _purtatoareAcolo(real, tinta, tp, baza=None):
	"""Is this carrier (polarization, frequency, symbol rate) in the lists of a satellite around the position `real`, other than `tinta`? One degree around,
	because the satellite that is really there may name its neighbour too (52.0E says 53.0E). False only when the lists (satellites.xml, lamedb) know the very
	position `real`, None when they do not: missing data is not a proof."""
	if tp is None:
		return None
	liste = []
	try:
		from Components.NimManager import nimmanager
		for s in nimmanager.getSatList():
			if T.satelitVecin(int(s[0]), real):
				liste.append((int(s[0]), [(int(x[3]), int(x[1]), int(x[2])) for x in nimmanager.getTransponders(int(s[0])) or () if x[0] == 0]))
	except Exception as e:
		T.jurnal("motor NIT: satellites.xml: %r" % (e,))
	if baza is None and _unic is not None:
		baza = _unic._locale.baza
	for orbital, randuri in list((baza or {}).items()):
		if T.satelitVecin(orbital, real):
			liste.append((orbital, [(int(x["polarisation"]), int(x["frequency"]), int(x["symbol_rate"])) for x in randuri]))
	vecine, stiut = {}, False
	for orbital, randuri in liste:
		if randuri and not T.acelasiSatelit(orbital, tinta):
			stiut = stiut or T.acelasiSatelit(orbital, real)
			for pol, frecventa, rata in randuri:
				vecine.setdefault((pol, frecventa // 1000), []).append((frecventa, rata))
	if vecine and _areGeaman(tp, vecine):
		return True
	return False if stiut else None


def pozitieDinTabele(real, tinta, tp, identitate, baza=None):
	"""What the position in the tables says about a dish sent to `tinta`, with a signal on the transponder `tp`:
	  tinta = confirmed; another position = the dish is there; None = not clear: nothing is forgotten, nothing is confirmed, nothing is written.
	Many transponders carry the tables of another place: the old position of the satellite, that of its neighbour (AS3465: 12303 V at 52.0E says
	53.0E), of the source of a feed. In 0.8.2 each of them made the receiver forget a good position, and the next channel turned the dish again.
	`identitate` (_identitate): are they the tables of the transponder asked for? A dish on 19.2E that was sent to 23.5E brings other numbers on the same
	12012 V (1080 / 1, not 3216 / 3), and 19.2E has that carrier in the lists: only the two together say that the dish is elsewhere."""
	if real is None or tinta is None:
		return None
	if real == tinta:
		return tinta
	if T.acelasiSatelit(real, tinta):
		return tinta if identitate else None
	acolo = _purtatoareAcolo(real, tinta, tp, baza)
	if identitate:
		return tinta if acolo is False else None
	return real if identitate is False and acolo else None


def restaureaza():
	"""called once, at InfoBar creation, before the first zap (ChannelSelection.py:1241-1243)"""
	try:
		pozitie().restaureaza()
	except Exception as e:
		T.jurnal("pozitia motorului nu a putut fi redata: %r" % (e,))


def inainteDeReconfigurare(sloturi):
	"""From SecConfigure.update(), before sec.clear(): pairs (position, command) now known by the kernel, {slot: pair}. clear()
	(sec.cpp) sets them to -1 without a trace, and the next zap left with unknown departure: command to the satellite where
	the antenna already was and "Antenna rotating" during the whole arc (17.10, after exiting the antenna menu)."""
	_reconfigurat()
	try:
		return pozitie().perechiNucleu(sloturi)
	except Exception as e:
		T.jurnal("pozitia motorului inainte de reconfigurarea tunerelor: %r" % (e,))
		return {}


def _reconfigurat():
	"""PRF0212C: ceiling, model, and transponder fingerprints (Components/HdsMotorPlafon) are redone only
	after a tuner reconfiguration, not on every beat."""
	try:
		from Components import HdsMotorPlafon
		HdsMotorPlafon.reconfigurat()
	except Exception as e:
		T.jurnal("plafonul motorului dupa reconfigurarea tunerelor: %r" % (e,))


def dupaReconfigurare(perechi):
	"""from SecConfigure.update(), at the end: pairs taken by inainteDeReconfigurare back into the core"""
	_reconfigurat()
	if not perechi:
		return
	try:
		pozitie().redaDupaReconfigurare(perechi)
	except Exception as e:
		T.jurnal("pozitia motorului dupa reconfigurarea tunerelor: %r" % (e,))


def _navigatie():
	try:
		import NavigationInstance
		return NavigationInstance.instance
	except Exception:
		return None


def _textProgram(ref):
	try:
		return ref.toString()
	except Exception:
		return str(ref)


# ---- internet switch (Components/HdsDvbIRezerva.py): as long as the image of a satellite channel without signal
# comes from the internet, the tuner is free, but the recovery still considers it the satellite program, without signal:
# reference check runs without stopping the internet, and a rotation asks for the satellite program back. No import: module
# is loaded by the DVB-I plugin; its absence leaves everything as before.
def _rezerva():
	return sys.modules.get("Components.HdsDvbIRezerva")


def _rezervaOrbital(slot):
	m = _rezerva()
	try:
		return m.programInlocuit(slot) if m is not None else None
	except Exception:
		return None


def _rezervaRefSatelit():
	m = _rezerva()
	try:
		return m.refSatelit() if m is not None else None
	except Exception:
		return None


def _rezervaEste(ref):
	m = _rezerva()
	try:
		return bool(m is not None and m.esteRefRezerva(_textProgram(ref)))
	except Exception:
		return False


def _rezervaProbaInCurs(slot):
	m = _rezerva()
	try:
		return bool(m is not None and m.probaInCurs(slot))
	except Exception:
		return False


def _rezervaPreda(slot, luare):
	m = _rezerva()
	try:
		return bool(m is not None and m.predaSatelitului(slot, luare))
	except Exception as e:
		T.jurnal("trecerea pe internet nu a predat programul: %r" % (e,))
		return False


def _pereche(intrare):
	"""(position, command) from a file entry; what is not a number = unknown."""
	try:
		return int(intrare.get("orbital", -1)), int(intrare.get("cmd", -1))
	except (TypeError, ValueError):
		return -1, -1


def _confirmat(intrare):
	"""Last position confirmed by signal from a file entry (0..3599), -1 when there is none."""
	try:
		orbital = int((intrare or {}).get("confirmat", -1))
	except (TypeError, ValueError):
		return -1
	return orbital if 0 <= orbital < 3600 else -1


def pozitieConfirmata(slot):
	"""Last antenna position locked with signal on the `slot` tuner (orbital position), remembered across reboots and
	across position forgetting by recovery; -1 when unknown (foreign file, copy put back, flash, no signal yet). Only
	for display (HdsMotorStare): not given to the kernel and does not decide any command. Without creating the object:
	before playback at startup the response is -1."""
	if _unic is None:
		return -1
	intrare = _unic.scris.get(str(slot))
	confirmat = _confirmat(intrare)
	if confirmat < 0:
		# File from before MOT1: a good pair was written only with signal.
		orbital, cmd = _pereche(intrare or {})
		if 0 <= orbital < 3600 and cmd >= 0:
			confirmat = orbital
	return confirmat


def _ultimaPozitieSalvata(orbital):
	"""config.misc.lastrotorposition = position confirmed by signal (0.7.7, M30). Until now only the DAB+/DVB-T2 relay
	(Hds/DabT2/tuner.py) wrote it, and returning the antenna through a normal zap (SEC) does not change it: on the test
	Octagon SF8008 it remained 3300 (30.0V) with antenna on 19.2E, so blind search without channel, motor bar, and
	plugins that read it (like in OE-Alliance) showed 30.0V (WLD). Only on change; save() writes it with the rest of the
	settings."""
	try:
		from Components.config import config
		c = config.misc.lastrotorposition
		if 0 <= orbital < 3600 and c.value != orbital:
			c.value = orbital
			c.save()
	except Exception as e:
		T.jurnal("ultima pozitie a motorului in setari: %r" % (e,))


def _scrieAtomic(cale, text):
	nou = cale + ".nou"
	with open(nou, "w", encoding="ascii") as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)


class PozitieMotor(object):
	def __init__(self, fisier=FISIER, fisier_semn=FISIER_SEMN):
		self.fisier = fisier
		self.fisier_semn = fisier_semn
		self.restaurat = False
		self.semn = None
		self.scris = self._citeste()
		# The file was written by the previous startup: only then are its pairs trusted.
		self.semn_bun = self.semn is not None and self.semn == self._citesteSemn()
		# Otherwise its pairs are ignored (tuner entries remain, with fingerprint): they are not given to the kernel and do not end up appearing
		# as ours when another tuner rewrites the file with the new sign.
		self.straine = []
		if not self.semn_bun:
			for slot, intrare in self.scris.items():
				orbital, cmd = _pereche(intrare)
				if orbital >= 0 and cmd >= 0:
					self.straine.append(slot)
				intrare["orbital"], intrare["cmd"] = -1, -1
				# Even the last confirmed position of a foreign file is not trusted (MOT1).
				intrare.pop("confirmat", None)
		self._nit = {}
		self._tabele_straine = {}   # last tables that name another satellite, per slot: (reading, lamedb, satellite asked for, answer)
		self.plasa = {}
		self._t = None
		self._fara_functii = False
		self._de_reluat = None
		self._t_reluare = None
		# arrival net: last move judged on each slot (target, command, start in ms) and ongoing retry ({"slot",
		# "la", "pornita_la"}: pornita_la = time the program was started by the retry, None while in pause)
		self._judecate = {}
		self._reluare = None
		# Last confirmed program lock on each slot: (time, orbital, program), only with motor stopped and
		# position believed by kernel equal to program satellite (in 18V hold the demodulator may still show
		# the previous transponder lock, new tuning comes after it).
		self._blocat = {}
		# Check references: transponders locked most recently on each satellite (orbital -> [tp], newest
		# first) and program noted last time on each slot (once per program).
		self._invatate = {}
		self._invatat_program = {}
		# Keep the diagnostic across the brief service stop during a motor-free retune.
		self._tp_dupa_zap = {}
		self._locale = T.ReferinteLocale(os.path.dirname(fisier) or ".")
		self._amprente_ref = {}
		# Recovery: current sequence on each slot, move started by the last attempt (target, time in ms), and stop
		# reason last stated in the log.
		self._readuceri = {}
		self._mutari_readucere = {}
		self._readucere_lipsa = False
		self._readucere_oprita = None
		# Automatic panel to be released on slot after recovery (_panouLaSfarsit).
		self._panou_pana = {}
		# Program stopped by bypass and left ownerless after handing the tuner to an extension (_datoratBate).
		self._datorat = None
		# Failed reference transponders (orbital position, polarization, MHz).
		self._moarte = set()
		# References locked at least once (alive) and how many times each remained without signal at a check.
		self._vii = set()
		self._esecuri_ref = {}
		self._la_loc_dovedit = {}
		self._blocare_de = {}  # First consecutive valid program lock per slot.
		# Last quiet retune per slot (orbital position, time).
		self._reacordat = {}

	# ------------------------------------------------------------------ files

	def _citeste(self):
		try:
			with open(self.fisier, encoding="utf-8") as f:
				date = json.load(f)
			sloturi = date.get("sloturi", {})
			semn = date.get("semn")
			self.semn = semn if isinstance(semn, str) and semn else None
			return dict((str(k), v) for k, v in sloturi.items() if isinstance(v, dict))
		except (IOError, OSError):
			return {}
		except Exception as e:
			T.jurnal("fisierul pozitiei motorului e stricat, il ignor: %r" % (e,))
			return {}

	def _citesteSemn(self):
		try:
			with open(self.fisier_semn, encoding="ascii") as f:
				return f.read(64).strip() or None
		except Exception:
			return None

	def _scrie(self):
		semn = os.urandom(8).hex()
		try:
			# First the file, then the sign: a crash between them leaves different signs, so at startup "not playing".
			_scrieAtomic(self.fisier, json.dumps({"semn": semn, "sloturi": self.scris}, sort_keys=True))
		except Exception as e:
			T.jurnal("pozitia motorului nu a putut fi scrisa: %r" % (e,))
			return
		self.semn = semn
		try:
			_scrieAtomic(self.fisier_semn, semn + "\n")
			self.semn_bun = True
		except Exception as e:
			self.semn_bun = False
			T.jurnal("semnul pozitiei motorului nu a putut fi scris (%r); la pornire pozitia nu se reda" % (e,))

	def _amprenta(self, slot):
		"""Settings on which the motor command depends: mode, coordinates, and orientations (NimManager.py:1457-1461)."""
		try:
			from Components.config import config
			nim = config.Nims[slot]
			mod = nim.configMode.value
			parti = [mod]
			if mod == "simple":
				surse = [nim]
				parti.append(nim.diseqcMode.value)
			else:
				surse = []
				for numar in sorted(set(int(s.lnb.value) for s in list(nim.advanced.sat.values()))):
					if numar and nim.advanced.lnb[numar].diseqcMode.value == "1_2":
						surse.append(nim.advanced.lnb[numar])
						parti.append("lnb%d" % numar)
			for s in surse:
				parti += ["%.3f" % s.latitude.float, s.latitudeOrientation.value, "%.3f" % s.longitude.float,
					s.longitudeOrientation.value]
			return "|".join(parti)
		except Exception:
			return ""

	# ------------------------------------------------------------------ playback

	def restaureaza(self):
		if self.restaurat:
			return
		self.restaurat = True
		# Waiting ceiling with unknown departure, before the first zap (first tuning after flash is exactly this case).
		self._plafon()
		sec = T.controlSec()
		for slot, nume in T.tunereCuMotor():
			if str(slot) in self.straine:
				T.jurnal("pozitia tinuta minte pe tunerul %s nu se reda: fisierul nu e scris de pornirea dinainte (o copie "
					"a setarilor pusa la loc sau un flash); primul acord trimite comanda de motor" % nume)
				continue
			intrare = self.scris.get(str(slot))
			if not intrare:
				continue
			orbital, cmd = _pereche(intrare)
			if orbital < 0 or cmd < 0:
				continue
			if intrare.get("amprenta") != self._amprenta(slot):
				T.jurnal("setarile tunerului %s s-au schimbat; pozitia tinuta minte nu se reda" % nume)
				continue
			try:
				if sec.hdsKnownRotorPosition(slot) != -1:
					continue
				sec.hdsRestoreRotorPosition(slot, orbital, cmd)
			except AttributeError:
				self._fara_functii = True
				T.jurnal("nucleul nu are hdsRestoreRotorPosition; pozitia nu se reda")
				return
			# Restore the SEC hint for fast startup. Only live reception can prove position.
			if not READUCERE_MOT1:
				self.plasa[slot] = {"pereche": (orbital, cmd), "vazut_la": None, "program": None}
			T.jurnal("pozitia antenei redata pe tunerul %s: %s (inaintea primului zap)" % (nume, orbital))
		# Timer starts only after playback: otherwise the first read (-1 after clear) would write "unknown" over the file.
		self._t = T.cronometru(self._bateSigur)
		self._t.start(BATAIE_MS, True)

	def perechiNucleu(self, sloturi):
		sec = T.controlSec()
		perechi = {}
		if sec is None or self._fara_functii:
			return perechi
		for slot in sloturi:
			try:
				pereche = (int(sec.hdsKnownRotorPosition(slot)), int(sec.hdsKnownRotorCmd(slot)))
			except AttributeError:
				return {}
			if pereche[0] >= 0 and pereche[1] >= 0:
				perechi[slot] = pereche
		return perechi

	def redaDupaReconfigurare(self, perechi):
		"""Pair from before clear() is given back only if settings on which the motor command depends are those with which the position was
		written (same fingerprint as at startup) and if the kernel hasn't learned another position in the meantime; with different coordinates
		or mode, the calculated command would be different, so the position remains forgotten and the first tuning sends the command."""
		sec = T.controlSec()
		if sec is None:
			return
		for slot, pereche in sorted(perechi.items()):
			nume = T.numeTuner(slot)
			intrare = self.scris.get(str(slot)) or {}
			if intrare.get("amprenta") != self._amprenta(slot):
				T.jurnal("setarile motorului de pe tunerul %s s-au schimbat; pozitia uitata la reconfigurare ramane uitata"
					% nume)
				continue
			if int(sec.hdsKnownRotorPosition(slot)) != -1:
				continue
			sec.hdsRestoreRotorPosition(slot, pereche[0], pereche[1])
			T.jurnal("pozitia antenei pastrata dupa reconfigurarea tunerelor pe %s: %s" % (nume, pereche[0]))

	# ------------------------------------------------------------------ the beat

	def _bateSigur(self):
		try:
			self._bate()
		except Exception as e:
			T.jurnal("pozitia motorului: %r" % (e,))
		if not self._fara_functii and self._t is not None:
			self._t.start(BATAIE_MS, True)

	@staticmethod
	def _oprire(sec, slot):
		try:
			if sec.hdsRotorMovingSlot() == slot:
				return False
			ms = sec.hdsRotorStoppedMs(slot)
			if ms >= 0:
				return T.acum() - ms / 1000.0
		except (AttributeError, TypeError, ValueError):
			pass
		return None

	def _aceeasiMiscare(self, sec, slot, ultima):
		acum = self._oprire(sec, slot)
		if acum is False:
			return False
		if ultima is None or acum is None:
			return ultima is acum
		return abs(ultima - acum) < 0.1

	def _verificaProgram(self, sec, slot, serviciu):
		program = self._programCurent() if serviciu is not None else None
		demux = T.demuxProgram(serviciu) if program else None
		entry = self._nit.get(slot)
		if entry and (not program or program != entry[0] or demux != entry[3] or not self._aceeasiMiscare(sec, slot, entry[2])):
			self._nit.pop(slot)[1].anuleaza()
			entry = None
		if not program:
			return None
		if not entry:
			oprire = self._oprire(sec, slot)
			if oprire is False:
				return None
			if demux is None:
				return None
			entry = self._nit[slot] = (program, T.CitireOrbital(demux), oprire, demux)
		return self._pozitiaPrimita(sec, slot, entry) if entry[1].gata else None

	def _transportulCerut(self, entry):
		"""Do the tables read now belong to the transponder of the channel asked for? True / False / None (_identitate)."""
		try:
			ref = T.programCurent()
			return _identitate(entry[1].transport, (ref.getUnsignedData(2), ref.getUnsignedData(3)))
		except (AttributeError, TypeError):
			return None

	@staticmethod
	def _purtatoarea(slot):
		"""The carrier of the program, also when its other parameters are not fit for a tuning of our own (modulation "auto" in lamedb)."""
		tp = T.programPeTuner(slot)[0]
		if tp is None:
			try:
				d = T._navigatie().getCurrentService().frontendInfo().getTransponderData(True) or {}
				tp = {"frequency": int(d["frequency"]), "symbol_rate": int(d["symbol_rate"]), "polarisation": int(d["polarization"])}
			except Exception:
				return None
		return tp

	def _pozitiaPrimita(self, sec, slot, entry):
		"""The satellite that the signal comes from, for a finished reading of the tables (pozitieDinTabele), or None. Judged once for each reading."""
		real, tinta = entry[1].orbital, _orbitalProgram()
		if real is None or real == tinta:
			return real
		baza, v = self._locale.baza, self._tabele_straine.get(slot)
		if v is None or v[0] is not entry or v[1] is not baza or v[2] != tinta:
			v = (entry, baza, tinta, pozitieDinTabele(real, tinta, self._purtatoarea(slot), self._transportulCerut(entry), baza))
			self._tabele_straine[slot] = v
			if v[3] != real:
				T.jurnal("motor NIT: tuner=%s target=%s tables=%s: %s" % (slot, tinta, real, "not clear, the position stays" if v[3] is None else
					"the same transponder, the position stays"))
		return v[3]

	def _tabeleNeclare(self, slot):
		"""Were the tables of this program read, without a clear answer (_pozitiaPrimita)? The signal is there all the same."""
		entry = self._nit.get(slot)
		return entry is not None and entry[1].gata and entry[1].orbital is not None

	def _bate(self):
		self._locale.cere()
		sec = T.controlSec()
		if sec is None:
			return
		self._plafon()
		self._datoratBate()
		for slot, _nume in T.tunereCuMotor():
			try:
				pereche = (int(sec.hdsKnownRotorPosition(slot)), int(sec.hdsKnownRotorCmd(slot)))
			except AttributeError:
				self._fara_functii = True
				return
			pe_slot, semnal = T.programulCurentPeSlot(slot)
			if semnal:
				# LOCK may remain from the previous tuning while the driver prepares the target.
				# Neither history nor nets consider that reading a reception.
				try:
					serviciu = T._navigatie().getCurrentService()
					info = serviciu.frontendInfo()
					stare = T._stareServiciu(info)
					semnal = (info.getFrontendData().get("tuner_number", -1) == slot
						and stare.get("tuner_state") == "LOCKED" and bool(stare.get("tuner_locked")))
				except Exception:
					semnal = False
			# Missing tables are not signal loss. Never trigger a motor retry just
			# because identification is pending or unavailable.
			real = self._verificaProgram(sec, slot, serviciu if pe_slot and semnal else None)
			tinta = _orbitalProgram() if real is not None else None
			confirmat = real is not None and real == pereche[0] and real == tinta
			if tinta is not None and real != tinta:
				semnal = False
			if real is not None and real != pereche[0] and pereche[0] >= 0 and T.satelitPrinMotor(slot, tinta):
				T.jurnal("motor NIT: tuner=%s target=%s received=%s cmd=%s" % (slot, pereche[0], real, pereche[1]))
				sec.hdsForgetRotorPosition(slot)
				pereche = (-1, -1)
				self._blocat.pop(slot, None)
				self._la_loc_dovedit.pop(slot, None)
			self._noteazaBlocarea(sec, slot, pereche, pe_slot, confirmat)
			if not semnal or confirmat:
				self._plasa(sec, slot, pereche, pe_slot, semnal)
				self._sosire(sec, slot, pe_slot, semnal)
			if not semnal or real is not None or self._tabeleNeclare(slot):
				self._readucereSigur(sec, slot, pe_slot, semnal)
			elif slot in self._readuceri:
				# signal, but no word from the tables: the seconds without signal are no longer in a row
				self._readuceri[slot]["fara_de"] = None
			self._tineMinte(slot, pereche, pe_slot, confirmat)

	def _noteazaBlocarea(self, sec, slot, pereche, pe_slot, semnal):
		"""Keep the last lock for travel estimates, but restart the stability
		window on every missing, moving or mismatched sample."""
		inceput = self._blocare_de.pop(slot, None)
		if not (pe_slot and semnal) or pereche[0] < 0:
			return
		try:
			if int(sec.hdsRotorMovingSlot()) == slot:
				return
		except (AttributeError, TypeError, ValueError):
			return
		orbital = _orbitalProgram()
		if orbital is not None and orbital == pereche[0]:
			program = self._programCurent()
			acum = T.acum()
			ultima = self._blocat.get(slot)
			self._blocat[slot] = (acum, orbital, program)
			self._invata(slot, orbital, program)
			if READUCERE_MOT1:
				if (inceput is None or ultima is None or ultima[1] != orbital or ultima[2] != program
						or acum - ultima[0] > 2 * BATAIE_MS / 1000.0):
					inceput = acum
				self._blocare_de[slot] = inceput
				if acum - inceput >= POZITIE_STABILA_S:
					self._la_loc_dovedit[slot] = orbital
					self._reacordat.pop(slot, None)

	def _invata(self, slot, orbital, program):
		"""Keep the locked carrier per tuner as well as in the shared satellite list."""
		if program is None or self._invatat_program.get(slot, (None, None))[0] == program:
			return
		self._invatat_program[slot] = (program, None)
		try:
			tp, _semnal = T.programPeTuner(slot)
		except Exception:
			return
		if tp and tp.get("orbital_position") == orbital:
			self._invataTp(orbital, tp, slot=slot)
			self._invatat_program[slot] = (program, tp)

	def _invataTp(self, orbital, tp, slot=None):
		if slot is not None:
			self._verificaAmprentaReferinte(slot)
		lista = [x for x in self._invatate.get(orbital, []) if not _acelasiTp(x, tp)]
		self._invatate[orbital] = ([dict(tp)] + lista)[:REFERINTE_TINUTE]
		# Callers arrive here only after lock: program locked with motor stopped, or check
		# locked. No position and no command enters the separate references file.
		if slot is not None:
			curat = T.transponderReferinta(tp, orbital, slot)
			semn = self._amprente_ref.get(slot)
			if curat and semn:
				self._locale.cere(referinta=dict(slot=slot,sat=orbital,tp=curat,ora=T.acumPerete(),amprenta=semn))

	def _verificaAmprentaReferinte(self, slot):
		semn = T.amprentaReferinte(slot)
		vechi = self._amprente_ref.get(slot)
		if vechi is not None and vechi != semn:
			self._invatate.clear()
			self._invatat_program.clear()
		self._amprente_ref[slot] = semn
		return semn

	def _referinte(self, slot, sat, tp_canal, cu_id=False):
		"""List recent then catalog carriers. Recovery needs an unambiguous transport ID as well."""
		if REFERINTE_MAX <= 0:
			return []
		semn = self._verificaAmprentaReferinte(slot)
		self._locale.cere()
		baza_locala = self._locale.baza
		# Index only the requested satellite. Apply the same check to learned, XML and local
		# candidates before the reference limit, so an unknown carrier cannot crowd out a known one.
		indice = {}
		if cu_id:
			for x in baza_locala.get(sat, ()):
				indice.setdefault(x["frequency"] // 1000, []).append(x)
			if not indice:
				return []
			g = _gasire()
			marja = (g.TOLERANTA_FRECVENTA_KHZ + 999) // 1000
		# A transponder that has a twin on another motor satellite (same polarization, frequency, and rate) would
		# lock even with the antenna stopped there: it proves nothing, so it is not a reference. Lists of other
		# satellites are read once, only when a transponder is actually to be judged (main loop must not stall).
		vecini = []

		def bun(tp, alese):
			if tp.get("orbital_position") != sat:
				return False
			if (tp_canal and _acelasiTp(tp, tp_canal)) or any(_acelasiTp(tp, x) for x in alese):
				return False
			cheie = _cheieTp(sat, tp)
			if READUCERE_MOT1 and (cheie in self._moarte or (cheie not in self._vii and
					self._esecuri_ref.get(cheie, 0) >= REFERINTA_ESECURI_MOARTA)):
				return False
			if not vecini:
				vecine = _transpondereVecine(slot, sat)
				# Even the neighbor catalog can be empty: a twin from lamedb remains ambiguous.
				for orbital, _nume in T.sateliti(slot):
					if orbital == sat:
						continue
					for x in baza_locala.get(orbital, ()):
						try:
							vecine.setdefault((int(x["polarisation"]), int(x["frequency"])//1000), []).append(
								(int(x["frequency"]), int(x["symbol_rate"])))
						except (KeyError,TypeError,ValueError):
							continue
				vecini.append(vecine)
			if _areGeaman(tp, vecini[0]):
				return False
			if cu_id:
				mhz = tp["frequency"] // 1000
				ids = {(x["tsid"], x["onid"]) for f in range(mhz - marja, mhz + marja + 1)
					for x in indice.get(f, ()) if g.acelasi_transponder(tp, x)}
				if len(ids) != 1:
					return False
				tsid, onid = ids.pop()
				if not (0 < tsid < 0xffff and 0 < onid < 0xffff):
					return False
				tp["tsid"], tp["onid"] = tsid, onid
			return True
		alese = []
		for x in self._invatate.get(sat, []):
			tp = T.transponderReferinta(x, sat, slot)
			if tp and bun(tp, alese):
				alese.append(tp)
				if len(alese) >= REFERINTE_MAX:
					return alese
		for r in self._locale.invatate:
			if r["slot"] != slot or r["sat"] != sat or not semn or r["amprenta"] != semn or not 0 <= T.acumPerete() - r["ora"] <= T.REFERINTE_VARSTA_S:
				continue
			tp = T.transponderReferinta(r["tp"], sat, slot)
			if tp and bun(tp, alese):
				alese.append(tp)
				if len(alese) >= REFERINTE_MAX:
					return alese
		for x in sorted(T.transpondereBune(sat, slot) or [], key=_ordineReferinta):
			tp = T.transponderReferinta(x, sat, slot)
			if tp and bun(tp, alese):
				alese.append(tp)
				if len(alese) >= REFERINTE_MAX:
					break
		if len(alese) < REFERINTE_MAX:
			for x in sorted(baza_locala.get(sat, ()), key=_ordineReferinta):
				tp = T.transponderReferinta(x, sat, slot)
				if tp and bun(tp, alese):
					alese.append(tp)
					if len(alese) >= REFERINTE_MAX:
						break
		return alese

	def _asteaptaReferinte(self):
		# First disk read does not mean empty catalog. Retried at the usual beat, at most as long as a
		# reference lock; a blocked disk does not suspend recovery indefinitely.
		return REFERINTE_MAX > 0 and self._locale.pregatire and T.acum() - self._locale.pornita_la < VERIFICARE_PRINDERE_S

	def _dupaZap(self, slot, orbital, program, acum):
		"""True when loss starts at a zap without antenna move, from a channel locked on the same satellite: last
		confirmed lock is of another program, on the same satellite, at most DUPA_ZAP_S ago."""
		b = self._blocat.get(slot)
		if program is None or b is None or len(b) < 3 or b[2] is None:
			return False
		return b[1] == orbital and b[2] != program and acum - b[0] <= DUPA_ZAP_S

	def _referintaDupaZap(self, slot, orbital, program):
		# Another service can share the same carrier. Never use a saved position
		# or a reference learned on another tuner as proof of recent reception.
		sursa, tp = self._invatat_program.get(slot, (None, None))
		if not tp or sursa != self._blocat[slot][2] or tp.get("orbital_position") != orbital:
			return
		canal, prins = T.programPeTuner(slot)
		if canal and not prins and canal.get("orbital_position") == orbital and not _acelasiTp(tp, canal):
			self._tp_dupa_zap[slot] = (program, _tpText(tp))

	def _blocatDupa(self, slot, orbital, de_la):
		"""True if program on slot had confirmed lock on `orbital` at time `de_la` or later."""
		b = self._blocat.get(slot)
		return b is not None and b[1] == orbital and b[0] >= de_la

	def _plecareDovedita(self, slot, de_la, la, pornire_ms):
		"""Move departure (de_la), if proven by signal: confirmed lock on it at most PLECARE_DOVEDITA_S before move
		start; otherwise None (position played at startup, tuner free for a long time: antenna could have left)."""
		if de_la is None or de_la < 0 or de_la == la:
			return None
		b = self._blocat.get(slot)
		if b is None or b[1] != de_la:
			return None
		pornire_s = pornire_ms / 1000.0
		if b[0] < pornire_s - PLECARE_DOVEDITA_S or b[0] > pornire_s + POTRIVIRE_MS / 1000.0:
			return None
		return de_la

	def _plafon(self):
		"""Components/HdsMotorPlafon: maximum kernel time when antenna departure is unknown (do not throw)."""
		try:
			from Components import HdsMotorPlafon
		except Exception as e:
			if not getattr(self, "_plafon_lipsa", False):
				self._plafon_lipsa = True
				T.jurnal("plafonul motorului nu se poate incarca: %r" % (e,))
			return
		HdsMotorPlafon.aplica()

	def _tineMinte(self, slot, pereche, pe_slot, semnal):
		intrare = self.scris.get(str(slot)) or {}
		# Pairs of a foreign file are (-1, -1) in memory (__init__), so the first pair with signal is written, with the new
		# sign, even if it is the same as in the copy: otherwise every startup would send the command again.
		vechi = _pereche(intrare)
		confirmat_vechi = _confirmat(intrare)
		if confirmat_vechi < 0 and vechi[0] >= 0 and vechi[1] >= 0:
			# A good pair from the file was written only with signal (file from before MOT1, no field): it is confirmed.
			confirmat_vechi = vechi[0]
		confirmat = confirmat_vechi
		if pereche[0] < 0 or pereche[1] < 0:
			nou = (-1, -1)
		elif pe_slot and semnal:
			nou = pereche
			confirmat = pereche[0]
			_ultimaPozitieSalvata(pereche[0])
		elif pereche == vechi:
			return
		else:
			nou = (-1, -1)
		if nou == vechi and intrare and confirmat == confirmat_vechi:
			return
		# "Confirmed" (MOT1, 26.11): last position locked with signal. Remains even when the pair becomes "unknown" (recovery,
		# net, move in progress), is never given to the kernel and is used only by the motor panel (HdsMotorStare): target
		# equal to it = safety move without window; other target = estimated departure, with animated path.
		self.scris[str(slot)] = {"orbital": nou[0], "cmd": nou[1], "amprenta": self._amprenta(slot), "confirmat": confirmat}
		self._scrie()

	# ------------------------------------------------------------------ plasa

	def _plasa(self, sec, slot, pereche, pe_slot, semnal):
		p = self.plasa.get(slot)
		if p is None:
			return
		try:
			miscare = sec.hdsRotorMovingSlot() == slot
		except Exception:
			miscare = False
		if miscare or pereche != p["pereche"]:
			# Kernel sent a command (or position was forgotten): net is pointless.
			del self.plasa[slot]
			return
		if not pe_slot:
			# Tuner is not the program's (standby, other tuner, a screen that took it): counting starts again.
			p["vazut_la"] = None
			p["program"] = None
			return
		if semnal:
			del self.plasa[slot]
			T.jurnal("pozitia redata pe tunerul %s e confirmata de semnal" % T.numeTuner(slot))
			return
		program = self._programCurent()
		acum = T.acum()
		if p["vazut_la"] is None or (program != p["program"] and _orbitalProgram() != p["pereche"][0]):
			p["vazut_la"] = acum
			p["program"] = program
			p["zap_la"] = None
			return
		if program != p["program"]:
			# Zap on same satellite: counting continues, new program has ZAP_PRINDERE_S to lock by itself.
			p["program"] = program
			p["zap_la"] = acum
		if acum - p["vazut_la"] < PLASA_S:
			return
		if p.get("zap_la") is not None and acum - p["zap_la"] < ZAP_PRINDERE_S:
			return
		if self._asteaptaReferinte():
			return
		del self.plasa[slot]
		if self._plasaLaVerificare(sec, slot):
			return
		T.jurnal("programul de pe tunerul %s e fara semnal de %d s cu pozitia redata: pozitia se uita, programul se "
			"opreste si porneste din nou peste %.1f s, ca nucleul sa trimita comanda de motor"
			% (T.numeTuner(slot), PLASA_S, ELIBERARE_CANAL_MS / 1000.0))
		sec.hdsForgetRotorPosition(slot)
		self._acordaDinNou(slot)

	def _plasaLaVerificare(self, sec, slot):
		"""Position played at startup, program without signal: first check on references. Locked = position is good
		and channel transponder is not broadcasting (no command); otherwise recovery attempt forgets position and starts
		program again, so command leaves same as from net. True if check started."""
		e = self._readuceri.get(slot)
		if e is None or e["fel"] != "televizor" or e.get("verificare") is not None or e.get("ocolire") is not None:
			return False
		referinte, motiv = self._alegeVerificarea(sec, slot, e)
		if not referinte:
			T.jurnal("tunerul %s: pozitia redata fara semnal; plasa merge fara verificarea pe referinte: %s" % (
				T.numeTuner(slot), motiv))
			return False
		T.jurnal("programul de pe tunerul %s e fara semnal de %d s cu pozitia redata: intai verificarea pe alt transponder "
			"al satelitului, fara comanda de motor" % (T.numeTuner(slot), PLASA_S))
		self._pornesteVerificarea(sec, slot, e, T.acum(), referinte)
		return True

	def _programCurent(self):
		try:
			ref = T.programCurent()
		except Exception:
			return None
		# Satellite channel replaced by internet remains the sequence program (no "other program" on switch).
		sat = _rezervaRefSatelit()
		if sat is not None:
			return sat
		return _textProgram(ref) if ref is not None else None

	# ------------------------------------------------------------------ arrival net

	def _sosire(self, sec, slot, pe_slot, semnal):
		"""A kernel move finished without signal is judged once, at SOSIRE_ASTEPTARE_MS from stop: if
		program still has no signal, command is sent again (_reiaComanda). Move started by retry has no
		retry (no loops)."""
		try:
			if not sec.hdsRotorInfoValid(slot):
				return
			oprit_de = int(sec.hdsRotorStoppedMs(slot))
			if oprit_de < 0:
				return   # Moving, or command noted and motor not yet started.
			trecut = int(sec.hdsRotorElapsedMs(slot))
			la = int(sec.hdsRotorToOrbital(slot))
			cmd = int(sec.hdsRotorCmd(slot))
			sosire = int(sec.hdsRotorArrived(slot))
		except (AttributeError, TypeError, ValueError):
			return
		try:
			de_la = int(sec.hdsRotorFromOrbital(slot))
		except (AttributeError, TypeError, ValueError):
			de_la = -1
		pornire = T.acum() * 1000.0 - max(0, trecut) - oprit_de
		vechi = self._judecate.get(slot)
		if vechi is not None and vechi[0] == la and vechi[1] == cmd and abs(vechi[2] - pornire) <= POTRIVIRE_MS:
			return   # Already judged.
		if sosire == 1 and oprit_de < SOSIRE_ASTEPTARE_MS:
			return   # Signal may still come (kernel tunes again after stop); judged later.
		if sosire == 1 and not (pe_slot and semnal) and self._asteaptaReferinte():
			return
		self._judecate[slot] = (la, cmd, pornire)
		r = self._reluare
		a_reluarii = r is not None and r["slot"] == slot and r["la"] == la and r["pornita_la"] is not None and \
			r["pornita_la"] - POTRIVIRE_MS <= pornire <= r["pornita_la"] + RELUARE_VALABILA_MS
		if a_reluarii or (r is not None and r["slot"] == slot and r["pornita_la"] is not None and
				pornire > r["pornita_la"] + RELUARE_VALABILA_MS):
			# Retry move finished (or passed long ago without it): retry ended.
			self._reluare = None
		if sosire != 1 or oprit_de > SOSIRE_VECHE_MS:
			return   # Arrival with signal, a stop that is not arrival (zap while moving, standby, manual commands) or old.
		if self._aReaducerii(slot, la, pornire):
			return   # Move started by recovery: recovery judges it, with its steps (without stopping program).
		if pe_slot and semnal:
			return   # Signal came after stop.
		if self._blocatDupa(slot, la, T.acum() - oprit_de / 1000.0 + SOSIRE_SEMNAL_MARJA_S):
			# Lock came after stop and was lost until judgment: antenna arrived (weak transponder); a longer loss
			# is judged by recovery, with READUCERE_S in a row.
			T.jurnal("dupa mutarea spre %s semnalul a venit si s-a pierdut din nou: antena a ajuns, comanda nu se trimite "
				"din nou" % _gradeText(la))
			return
		if a_reluarii:
			T.jurnal("comanda trimisa din nou spre %s a ajuns tot fara semnal; nu se mai trimite" % _gradeText(la))
			return
		self._reiaComanda(sec, slot, la, pe_slot, de_la, pornire)

	def _reiaComanda(self, sec, slot, la, pe_slot, de_la=-1, pornire=0.0):
		nume = T.numeTuner(slot)
		if not pe_slot:
			return   # Program is not on this tuner (standby, other tuner, a screen that took it).
		if self._de_reluat is not None or self._reluare is not None:
			return   # A pause is already in progress.
		if _orbitalProgram() != la:
			return   # Current program is on another satellite: user's zap has priority.
		if T.inregistrarePeAntena(slot):
			T.jurnal("fara semnal dupa mutarea spre %s, dar o inregistrare foloseste antena: comanda nu se trimite din "
				"nou" % _gradeText(la))
			return
		if T.tunerLaAltcineva() or _comenziMotorActive():
			T.jurnal("fara semnal dupa mutarea spre %s, dar tunerul e luat de alt ecran: comanda nu se trimite din nou"
				% _gradeText(la))
			return
		if self._verificaInainteDeReluare(sec, slot, la, de_la, pornire):
			return   # Check on another target transponder decides if command is sent again.
		self._pozitieReluare(sec, slot, la, de_la, pornire, "programul se opreste si porneste din nou peste %.1f s" % (
			ELIBERARE_CANAL_MS / 1000.0))
		self._reluare = {"slot": slot, "la": la, "pornita_la": None}
		if not self._acordaDinNou(slot):
			self._reluare = None

	def _pozitieReluare(self, sec, slot, la, de_la, pornire, cum):
		"""Position before command sent again: departure, when proven by signal (known path), otherwise forgotten
		(longest path); `cum` says in log how program starts again."""
		nume = T.numeTuner(slot)
		plecare = self._plecareDovedita(slot, de_la, la, pornire)
		pune = getattr(sec, "hdsRestoreRotorPosition", None)
		if plecare is not None and pune is not None:
			# Antenna was on departure satellite at move start (signal shows it) and didn't arrive: it is between
			# departure and target. Believed position = departure, with command -1 (unvalidated): kernel sends stops
			# and command, with known path (18V hold and max time for these degrees), not longest path.
			T.jurnal("tunerul %s: mutarea spre %s s-a terminat fara semnal; antena era pe %s la pornire, deci pozitia se pune "
				"acolo, %s, ca nucleul sa trimita comanda de motor inca o data, cu drumul stiut" % (nume, _gradeText(la),
				_gradeText(plecare), cum))
			pune(slot, plecare, -1)
			# With known departure move would seem a good measurement, but antenna could have been already on the way: not learned.
			try:
				from Components import HdsMotorViteza as V
				V.faraInvatare(slot, la)
			except Exception as ex:
				T.jurnal("reluarea nu s-a putut scoate din invatarea vitezei: %r" % (ex,))
		else:
			T.jurnal("tunerul %s: mutarea spre %s s-a terminat fara semnal; pozitia se uita, %s, ca nucleul sa trimita "
				"comanda de motor inca o data" % (nume, _gradeText(la), cum))
			sec.hdsForgetRotorPosition(slot)

	def _verificaInainteDeReluare(self, sec, slot, la, de_la, pornire):
		"""Before command sent again: check on another target transponder, without motor command. Locked = antenna
		arrived, and channel transponder is not broadcasting: no command. Otherwise command leaves from
		end of check (_reiaCuTunerul). True if check started."""
		e = self._readuceri.get(slot)
		if e is None or e["sat"] != la or e.get("verificare") is not None or e.get("ocolire") is not None:
			return False
		referinte, motiv = self._alegeVerificarea(sec, slot, e)
		if not referinte:
			T.jurnal("tunerul %s: comanda spre %s se trimite din nou fara verificarea pe referinte: %s" % (
				T.numeTuner(slot), _gradeText(la), motiv))
			return False
		e["dupa_sosire"] = {"de_la": de_la, "pornire": pornire}
		self._pornesteVerificarea(sec, slot, e, T.acum(), referinte)
		return True

	def _reiaCuTunerul(self, sec, slot, e, acum, luare, ds):
		"""Check after move finished without signal locked nothing: command is sent again, like at arrival net,
		with tuner taken by check: position set, tuner given back, program started again (its move is the
		retry's, so it doesn't retry)."""
		la = e["sat"]
		self._pozitieReluare(sec, slot, la, ds["de_la"], ds["pornire"], "programul porneste iar")
		ref = luare.uita_canalul() if luare is not None else None
		if luare is not None:
			luare.elibereaza(reda_canalul=False)
		if ref is None:
			return
		self._reluare = {"slot": slot, "la": la, "pornita_la": acum * 1000.0}
		_pornesteProgramul(ref)

	def _acordaDinNou(self, slot):
		"""Program stops now and starts only after ELIBERARE_CANAL_MS, on a new channel, so with new tuning and motor
		command (started immediately it would take channel kept by kernel, without tuning). True if stopped."""
		nav = _navigatie()
		if nav is None:
			return False
		ref = nav.getCurrentlyPlayingServiceReference()
		if ref is None:
			return False
		if T.inregistrarePeAntena(slot):
			T.jurnal("o inregistrare foloseste antena: programul nu se opreste; comanda pleaca la urmatorul acord")
			return False
		if T.tunerLaAltcineva():
			T.jurnal("tunerul e luat de alt ecran: programul nu se opreste; comanda pleaca la urmatorul acord")
			return False
		nav.stopService()
		self._de_reluat = ref
		if self._t_reluare is None:
			self._t_reluare = T.cronometru(self._reiaSigur)
		self._t_reluare.start(ELIBERARE_CANAL_MS, True)
		return True

	# ------------------------------------------------------------------ restoring

	def _aReaducerii(self, slot, la, pornire):
		"""True if move (target, start in ms) is the one started by last recovery attempt on slot."""
		for tinta, ms in self._mutari_readucere.get(slot) or ():
			if tinta == la and ms - POTRIVIRE_MS <= pornire <= ms + RELUARE_VALABILA_MS:
				return True
		return False

	def _readucereSigur(self, sec, slot, pe_slot=None, semnal=False):
		if self._readucere_lipsa:
			return
		if self._la_loc_dovedit.get(slot) is not None:
			# Antenna proof in place (MOT1) is forgotten at any motor move on tuner and at an antenna screen.
			try:
				misca = int(sec.hdsRotorMovingSlot()) == slot
			except (AttributeError, TypeError, ValueError):
				misca = False
			if misca or _omulLaAntena():
				self._tp_dupa_zap.pop(slot, None)
				del self._la_loc_dovedit[slot]
		try:
			self._readucere(sec, slot, pe_slot, semnal)
			self._panouLaSfarsit(sec, slot)
		except Exception as e:
			# A mistake here must not leave automatic panel and rotation message hidden forever, nor tuner
			# taken by bypass and program stopped.
			self._ocolireDeUrgenta(slot)
			self._panou_pana.pop(slot, None)
			_panouAscuns(False)
			T.jurnal("readucerea antenei: %r" % (e,))

	def _panouLaSfarsit(self, sec, slot):
		"""After recovery automatic panel remains hidden even while it would show stopped move (HdsMotorStare,
		MILISECUNDE_DUPA_SOSIRE); otherwise "Antenna arrived" would appear on TV after every recovery."""
		if not self._panou_pana.get(slot):
			return
		try:
			if int(sec.hdsRotorMovingSlot()) == slot:
				return
			oprit_de = int(sec.hdsRotorStoppedMs(slot))
		except (AttributeError, TypeError, ValueError):
			oprit_de = -1
		if 0 <= oprit_de <= _dupaSosireMs() + READUCERE_PANOU_MARJA_MS:
			return
		del self._panou_pana[slot]
		_panouAscuns(False)

	def _readucere(self, sec, slot, pe_slot=None, semnal=False):
		acum = T.acum()
		e = self._readuceri.get(slot)
		if e is not None and e.get("ocolire") is not None:
			# Program is stopped by bypass: tuner is ours until return.
			self._ocolireBate(sec, slot, e, acum)
			return
		if e is not None and e.get("verificare") is not None:
			# Program is stopped by reference check: tuner is ours until its end.
			self._verificareBate(sec, slot, e, acum)
			return
		u = _utilizator(slot, pe_slot, semnal)
		if u is None:
			if self._de_reluat is None:
				self._tp_dupa_zap.pop(slot, None)
			self._incheie(sec, slot, "tunerul nu mai e folosit de program sau de o inregistrare")
			return
		fel, semnal, orbital = u
		program = self._programCurent() if fel == "televizor" else None
		ref = self._tp_dupa_zap.get(slot)
		if ref and (semnal or ref[0] != program or self._la_loc_dovedit.get(slot) != orbital):
			del self._tp_dupa_zap[slot]
		if self._la_loc_dovedit.get(slot) not in (None, orbital):
			del self._la_loc_dovedit[slot]   # alt satelit: dovada era a celuilalt
		if e is not None and e["sat"] != orbital:
			self._incheie(sec, slot, "alt satelit")
			e = None
		elif e is not None and e.get("program") is not None and program is not None and program != e["program"]:
			if e.get("la_loc") is not None or e["revenit_la"] is not None:
				# Zap on same satellite after check showed antenna in place or after signal returned: no
				# recovery to postpone; new sequence for new program (subsequent zaps
				# keep it).
				self._incheie(sec, slot, "alt program")
				e = None
			else:
				# Zap on same satellite while recovery is open: sequence remains (loss is counted from its beginning).
				self._zapAcelasiSatelit(slot, e, program, semnal, acum)
		if semnal:
			if e is not None:
				self._cuSemnal(sec, slot, e, acum)
			return
		if e is None:
			e = {"sat": orbital, "fel": fel, "pierdut_la": acum, "fara_de": None, "incercari": 0,
				"urmatoarea_la": None, "incercarea": None, "ultima_la": None, "revenit_la": None, "ultima": None,
				"esecuri": 0, "ocolire": None, "ocolire_refuz": None, "ocoliri": 0, "program": program,
				"dupa_zap": self._dupaZap(slot, orbital, program, acum), "verificare": None, "verificari": 0,
				"verificare_refuz": None, "la_loc": None, "la_loc_n": 0}
			self._readuceri[slot] = e
			if e["dupa_zap"] and self._la_loc_dovedit.get(slot) == orbital:
				self._referintaDupaZap(slot, orbital, program)
		e["fel"] = fel
		if e.get("oprita") is not None:
			# Recovery stopped after READUCERE_INCERCARI_MAX attempts: another channel on same satellite does not change
			# result of the three attempts; retry on another satellite, signal,
			# or until user opens an antenna screen (then new sequence, from zero).
			if _omulLaAntena():
				del self._readuceri[slot]
				T.jurnal("tunerul %s: un ecran al antenei e deschis; readucerea spre %s porneste din nou de la zero" % (
					T.numeTuner(slot), _gradeText(e["sat"])))
			return
		if e["revenit_la"] is not None:
			# the brought signal lasted less than READUCERE_STABIL_S: steps continue
			e["revenit_la"] = None
			e["pierdut_la"] = acum
			e["fara_de"] = None
		inc = e["incercarea"]
		if inc is not None and not inc["judecata"]:
			self._judeca(sec, slot, e, acum)
			return
		try:
			miscare = int(sec.hdsRotorMovingSlot()) == slot
			crezuta = int(sec.hdsKnownRotorPosition(slot))
		except (AttributeError, TypeError, ValueError):
			return
		if miscare or crezuta != orbital:
			# Motor is moving (waiting for stop), or kernel doesn't believe antenna is on this satellite
			# (next tune sends command anyway): counter restarts
			e["fara_de"] = None
			return
		motiv = self._opritaDe(slot, fel)
		if motiv:
			# Counter restarts after the process that stopped it finishes (screen closed, tuner set back)
			if motiv != self._readucere_oprita:
				T.jurnal("tunerul %s fara semnal pe %s; readucerea asteapta: %s" % (T.numeTuner(slot), _gradeText(orbital),
					motiv))
			self._readucere_oprita = motiv
			e["fara_de"] = None
			return
		self._readucere_oprita = None
		if e["fara_de"] is None:
			e["fara_de"] = acum
			return
		if acum - e["fara_de"] < READUCERE_S:
			return
		if e["urmatoarea_la"] is not None and acum < e["urmatoarea_la"]:
			return
		if e.get("zap_la") is not None and acum - e["zap_la"] < ZAP_PRINDERE_S:
			return   # User-selected program just tuned: has a few seconds to lock on its own
		if e["fel"] == "televizor" and self._reacordeazaIntai(slot, e, acum):
			return
		if self._la_loc_dovedit.get(slot) == e["sat"]:
			return   # A recording or relay on antenna proven in place: no verification, no motor command
		self._incearca(sec, slot, e, acum)

	def _reacordeazaIntai(self, slot, e, acum):
		"""Try one quiet retune before checking independent transponders.
		A previously good position must not suppress recovery indefinitely."""
		if not READUCERE_MOT1:
			return False
		r = self._reacordat.get(slot)
		if e["incercari"] or e.get("verificari") or (r is not None and r[0] == e["sat"] and
				acum - r[1] < REACORDARE_VALABILA_S):
			# The quiet retune can destroy the previous recovery state while
			# the service is stopped. Decide here, once it is playing again.
			if self._la_loc_dovedit.get(slot) == e["sat"] or _pereche(self.scris.get(str(slot), {}))[0] == e["sat"]:
				e["doar_direct"] = True
			self._la_loc_dovedit.pop(slot, None)
			return False
		e["fara_de"] = None
		self._reacordeaza(slot, e, acum, "intai fara comanda de motor")
		return True

	def _noteazaReferintele(self, sat, v, cate):
		"""Count matches and missing locks. A foreign or unreadable stream proves neither."""
		for j in range(min(cate, len(v["refs"]))):
			cheie = _cheieTp(sat, v["refs"][j])
			if j in v.get("neconfirmate", ()):
				continue
			if j in v.get("blocate", ()):
				self._vii.add(cheie)
				self._moarte.discard(cheie)
			else:
				self._esecuri_ref[cheie] = self._esecuri_ref.get(cheie, 0) + 1

	def _reacordeaza(self, slot, e, acum, motiv):
		self._reacordat[slot] = (e["sat"], acum)
		T.jurnal("tunerul %s: fara semnal de %d s pe %s: programul se acordeaza din nou pe acelasi transponder, fara comanda de "
			"motor (%s)" % (T.numeTuner(slot), int(acum - e["pierdut_la"]), _gradeText(e["sat"]), motiv))
		self._acordaDinNou(slot)

	def _zapAcelasiSatelit(self, slot, e, program, semnal, acum):
		"""zap on the same satellite while signal has not returned, including after stopping the
		recovery: the thread remains (count, verifications, attempts, steps and bypasses), only its program changes; the new
		program has ZAP_PRINDERE_S to catch by itself before a verification or attempt takes its tuner"""
		e["program"] = program
		e["zap_la"] = acum
		inc = e["incercarea"]
		if inc is not None and not inc["judecata"]:
			# Position is forgotten by attempt: zap tune sends command to the same target again; its movement is still
			# the restore's (it judges it, not the arrival net). Zap came at most one beat before
			self._mutari_readucere.setdefault(slot, []).append((e["sat"], acum * 1000.0 - BATAIE_MS))
		T.jurnal("tunerul %s: zap pe acelasi satelit (%s) cat lipseste semnalul; readucerea merge mai departe (pierdere "
			"de %d s, %s)" % (T.numeTuner(slot), _gradeText(e["sat"]), int(acum - e["pierdut_la"]),
			"cu semnal acum" if semnal else "programul are %d s sa prinda" % ZAP_PRINDERE_S))

	def _opritaDe(self, slot, fel):
		"""Why restore is not done now, or None"""
		if T.lacatProba():
			return "lacatul probei (fara comenzi de motor)"
		if _comenziMotorActive() or _stapanComenzi():
			return "comenzile motorului (ecranul sau pagina antenei)"
		if _alteEcraneAscund():
			return "un ecran al antenei (Rotirea antenei sau Gasire semnal)"
		if T.tunerLaAltcineva():
			return "tunerul e luat de alt ecran"
		if _rezervaProbaInCurs(slot):
			return "incercarea transponderului canalului, cat imaginea vine de pe internet"
		if _probaLnb():
			return "proba LNB-ului"
		ecran = _ecranAntena()
		if ecran:
			return "ecranul %s" % ecran
		if self._de_reluat is not None or self._reluare is not None:
			return "programul porneste din nou (plasa)"
		if fel == "televizor" and slot in self.plasa:
			return "plasa pozitiei redate la pornire"
		return None

	def _incearca(self, sec, slot, e, acum):
		if e["fel"] == "televizor" and self._asteaptaReferinte():
			return
		if getattr(sec, "hdsReaduceAntena", None) is None:
			self._readucere_lipsa = True
			T.jurnal("nucleul nu are hdsReaduceAntena; antena nu se readuce dupa pierderea semnalului")
			return
		# Before any movement: verification on another transponder of the same satellite, without motor command
		referinte, motiv = self._alegeVerificarea(sec, slot, e)
		if referinte:
			e["verificare_refuz"] = None
			self._pornesteVerificarea(sec, slot, e, acum, referinte)
			return
		if motiv != e.get("verificare_refuz"):
			e["verificare_refuz"] = motiv
			T.jurnal("tunerul %s: fara semnal pe %s; readucerea merge fara verificarea pe referinte: %s" % (
				T.numeTuner(slot), _gradeText(e["sat"]), motiv))
		self._incercare(sec, slot, e, acum)

	def _incercare(self, sec, slot, e, acum, luare=None):
		"""a recovery attempt (direct or via bypass); `luare` = tuner held by the no-signal verification"""
		readuce = getattr(sec, "hdsReaduceAntena", None)
		n = e["incercari"] + 1
		e["incercari"] = n
		e["ultima_la"] = acum
		# Step until next: after how many consecutive attempts without signal, with this one
		e["urmatoarea_la"] = acum + READUCERE_PASI_S[min(e["esecuri"] + 1, len(READUCERE_PASI_S)) - 1]
		e["fara_de"] = None
		fara_ms = int((acum - e["pierdut_la"]) * 1000)
		if e["esecuri"]:
			# Previous attempt didn't bring signal: this one goes through another position, if possible
			alegere, motiv = self._alegeOcolirea(sec, slot, e, cu_tunerul=luare is not None)
			if alegere is not None:
				e["ocolire_refuz"] = None
				self._pornesteOcolirea(sec, slot, e, acum, n, alegere, fara_ms, luare=luare)
				return
			if motiv != e["ocolire_refuz"]:
				e["ocolire_refuz"] = motiv
				T.jurnal("tunerul %s: incercarea %d spre %s merge direct, fara ocolire: %s" % (T.numeTuner(slot), n,
					_gradeText(e["sat"]), motiv))
		ref = None
		if luare is not None:
			# Tuner belongs to verification: it is given back; program stopped by it starts again with forgotten position, so
			# its tune sends command to satellite (like return from bypass)
			ref = luare.uita_canalul()
			luare.elibereaza(reda_canalul=False)
		# Request enters kernel queues (forgotten position, stops, command); then start queue
		T.anuntaCererea(CERERE_READUCERE % n)
		self._rand(sec, slot, "pornita", n, e["sat"], fara_ms=fara_ms)
		if ref is not None:
			sec.hdsForgetRotorPosition(slot)
			e["incercarea"] = {"la": acum, "n": n, "judecata": False, "semnal_la": None, "prin": None}
			self._mutari_readucere[slot] = [(e["sat"], acum * 1000.0)]
			self._panou_pana.pop(slot, None)
			_panouAscuns(True)
			T.jurnal("tunerul %s: fara semnal de %d s pe %s, iar verificarea nu a prins nimic: pozitia se uita si programul "
				"porneste iar (incercarea %d), ca nucleul sa trimita comanda de motor" % (T.numeTuner(slot),
				fara_ms // 1000, _gradeText(e["sat"]), n))
			_pornesteProgramul(ref)
			return
		try:
			cod = int(readuce(slot, e["sat"]))
		except Exception as ex:
			T.jurnal("readucerea antenei a dat eroare: %r" % (ex,))
			cod = -9
		if cod == 0 and e["fel"] == "transmisie" and _transmisieDinNou(sec, slot):
			# Relay tuner is free now (kernel: m_inuse 0, between two requests or in channel pause): position is
			# forgotten, and next relay request tunes on the spot and sends command; judged the same way
			T.jurnal("tunerul %s: releul modulului de acces fara semnal pe %s: pozitia se uita, acordul cererii lui "
				"urmatoare trimite comanda de motor (incercarea %d)" % (T.numeTuner(slot), _gradeText(e["sat"]), n))
			cod = 1
		urmatoarea = int(round(e["urmatoarea_la"] - acum))
		if cod != 1:
			# Kernel refusal (no movement) is also counted towards stop: otherwise "refused" queue would come at 2
			# min all night
			e["refuzate"] = e.get("refuzate", 0) + 1
			oprita = _faraSemnalLaRand(e) >= READUCERE_INCERCARI_MAX
			e["ultima"] = {"faza": "refuzata", "cod": cod}
			self._rand(sec, slot, "refuzata", n, e["sat"], fara_ms=fara_ms, urmatoarea_s=-1 if oprita else urmatoarea,
				cod=cod)
			if oprita:
				self._opreste(sec, slot, e, acum)
				return
			T.jurnal("tunerul %s: readucerea spre %s nu a pornit (cod %d); urmatoarea incercare peste %d s" % (
				T.numeTuner(slot), _gradeText(e["sat"]), cod, urmatoarea))
			return
		e["incercarea"] = {"la": acum, "n": n, "judecata": False, "semnal_la": None, "prin": None}
		self._mutari_readucere[slot] = [(e["sat"], acum * 1000.0)]
		self._panou_pana.pop(slot, None)
		_panouAscuns(True)
		T.jurnal("tunerul %s: fara semnal de %d s pe %s, cu antena crezuta acolo: pozitia se uita si tunerul se acordeaza "
			"din nou pe acelasi canal (incercarea %d), ca nucleul sa trimita comanda de motor" % (T.numeTuner(slot),
			fara_ms // 1000, _gradeText(e["sat"]), n))

	def _mutarea(self, sec, slot, e):
		"""(oprit_de_ms, mers_ms, arrival) for the move started by the last attempt (oprit_de_ms = -1 while running), or None while
		the core does not show one (target = thread satellite, started after attempt)"""
		inc = e["incercarea"]
		if inc is None:
			return None
		try:
			if not sec.hdsRotorInfoValid(slot):
				return None
			trecut = int(sec.hdsRotorElapsedMs(slot))
			oprit_de = int(sec.hdsRotorStoppedMs(slot))
			la = int(sec.hdsRotorToOrbital(slot))
			sosire = int(sec.hdsRotorArrived(slot))
		except (AttributeError, TypeError, ValueError):
			return None
		if trecut < 0 or la != e["sat"]:
			return None
		pornire = T.acum() * 1000.0 - trecut - max(0, oprit_de)
		if pornire < inc["la"] * 1000.0 - POTRIVIRE_MS:
			return None
		return oprit_de, trecut, sosire

	def _judeca(self, sec, slot, e, acum):
		"""no-signal attempt: judged at the earliest at READUCERE_JUDECATA_MIN_S from start, after motor
		stop and SOSIRE_ASTEPTARE_MS (core tunes once more after stop), or after READUCERE_JUDECATA_MAX_S
		if the core shows no stop"""
		inc = e["incercarea"]
		if acum - inc["la"] < READUCERE_JUDECATA_MIN_S:
			return
		m = self._mutarea(sec, slot, e)
		if acum - inc["la"] < READUCERE_JUDECATA_MAX_S:
			if m is None or m[0] < 0 or m[0] < SOSIRE_ASTEPTARE_MS:
				return
		inc["judecata"] = True
		e["esecuri"] += 1
		self._panou_pana[slot] = True
		# no signal from attempt: next one comes at its step, without another READUCERE_S to count
		e["fara_de"] = acum - READUCERE_S
		dupa_ms = int((acum - inc["la"]) * 1000)
		mers_ms = m[1] if m is not None and m[0] >= 0 else -1
		oprita = _faraSemnalLaRand(e) >= READUCERE_INCERCARI_MAX
		urmatoarea = -1 if oprita else max(0, int(round(e["urmatoarea_la"] - acum)))
		e["ultima"] = {"faza": "fara_semnal", "dupa_ms": dupa_ms, "mers_ms": mers_ms, "prin": inc.get("prin")}
		self._rand(sec, slot, "fara_semnal", inc["n"], e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000),
			dupa_ms=dupa_ms, mers_ms=mers_ms, urmatoarea_s=urmatoarea)
		if oprita:
			self._opreste(sec, slot, e, acum)
			return
		T.jurnal("tunerul %s: tot fara semnal dupa readucerea spre %s (incercarea %d); urmatoarea peste %d s" % (
			T.numeTuner(slot), _gradeText(e["sat"]), inc["n"], urmatoarea))

	def _opreste(self, sec, slot, e, acum):
		"""READUCERE_INCERCARI_MAX consecutive no-signal attempts: recovery stops (no verification, no command)
		until another satellite, signal or an antenna screen; on TV a single message"""
		e["oprita"] = {"la": acum}
		e["urmatoarea_la"] = None
		e["fara_de"] = None
		fara_ms = int((acum - e["pierdut_la"]) * 1000)
		n = _faraSemnalLaRand(e)
		self._rand(sec, slot, "oprita", n, e["sat"], fara_ms=fara_ms)
		T.jurnal("tunerul %s: tot fara semnal pe %s dupa %d incercari de readucere (%d s fara semnal): readucerea se "
			"opreste; porneste din nou la alt satelit, semnal sau un ecran al antenei" % (T.numeTuner(slot),
			_gradeText(e["sat"]), n, fara_ms // 1000))
		_arataOprirea(e["sat"], n)

	def _cuSemnal(self, sec, slot, e, acum):
		e["fara_de"] = None
		inc = e["incercarea"]
		if e.get("la_loc") is not None and (inc is None or inc["judecata"]):
			# Antenna was in place (verification), and channel transponder is broadcasting again
			del self._readuceri[slot]
			T.jurnal("tunerul %s: semnalul a revenit pe %s fara nicio rotire (transponderul canalului emite iar)" % (
				T.numeTuner(slot), _gradeText(e["sat"])))
			return
		if inc is not None and not inc["judecata"]:
			if inc["semnal_la"] is None:
				inc["semnal_la"] = acum
			m = self._mutarea(sec, slot, e)
			if m is not None and m[0] < 0 and acum - inc["semnal_la"] < READUCERE_OPRIRE_MAX_S:
				return   # Motor stops at signal (sec.cpp, IF_TUNER_LOCKED_GOTO): queue waits as long as it moved
			inc["judecata"] = True
			self._panou_pana[slot] = True
			dupa_ms = int((inc["semnal_la"] - inc["la"]) * 1000)
			mers_ms = m[1] if m is not None and m[0] >= 0 else -1
			self._revenit(sec, slot, e, acum, inc["n"], dupa_ms, mers_ms)
			return
		if e["revenit_la"] is None:
			if not e["incercari"]:
				del self._readuceri[slot]   # Signal came on its own, without any attempt
				return
			# Signal came after an attempt judged without signal (later, or brought by user)
			self._revenit(sec, slot, e, acum, e["incercari"], int((acum - e["ultima_la"]) * 1000), -1)
			return
		if acum - e["revenit_la"] >= READUCERE_STABIL_S:
			del self._readuceri[slot]   # signal held: next loss starts again from READUCERE_S

	def _revenit(self, sec, slot, e, acum, n, dupa_ms, mers_ms):
		e["revenit_la"] = acum
		e["incercarea"] = None
		e.pop("oprita", None)
		e["refuzate"] = 0
		# Signal came: next loss (and a short return) starts again with direct attempts and short steps
		e["esecuri"] = 0
		e["ocoliri"] = 0
		e["ultima"] = {"faza": "semnal_revenit", "dupa_ms": dupa_ms, "mers_ms": mers_ms}
		self._rand(sec, slot, "semnal_revenit", n, e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000),
			dupa_ms=dupa_ms, mers_ms=mers_ms)
		T.jurnal("tunerul %s: semnalul a revenit pe %s dupa readucere (incercarea %d, la %.1f s; motorul a mers %s)" % (
			T.numeTuner(slot), _gradeText(e["sat"]), n, dupa_ms / 1000.0,
			"%.1f s" % (mers_ms / 1000.0) if mers_ms >= 0 else "?"))

	def _incheie(self, sec, slot, motiv):
		self._ocolireDeUrgenta(slot)
		e = self._readuceri.pop(slot, None)
		if e is None:
			return
		inc = e["incercarea"]
		# Zap on another satellite or standby: user movement is seen on the spot, as before
		if self._panou_pana.pop(slot, None) or (inc is not None and not inc["judecata"]):
			_panouAscuns(False)
		if e["incercari"] and e["revenit_la"] is None:
			self._rand(sec, slot, "incheiata", e["incercari"], e["sat"],
				fara_ms=int((T.acum() - e["pierdut_la"]) * 1000))
			T.jurnal("tunerul %s: readucerea spre %s s-a incheiat fara semnal: %s" % (T.numeTuner(slot),
				_gradeText(e["sat"]), motiv))

	def _rand(self, sec, slot, faza, n, orbital, fara_ms=-1, dupa_ms=-1, mers_ms=-1, urmatoarea_s=-1, cod=0):
		""""restore" queue from motor backend (lib/dvb/hdsurmamotor.cpp); on an image without it, nothing"""
		scrie_rand = getattr(sec, "hdsMotorReaducere", None)
		if scrie_rand is None:
			return
		try:
			scrie_rand(int(slot), str(faza), int(n), int(orbital), int(fara_ms), int(dupa_ms), int(mers_ms),
				int(urmatoarea_s), int(cod))
		except Exception as ex:
			T.jurnal("randul readucerii nu s-a scris: %r" % (ex,))

	def stareReaducere(self):
		"""Current restore, numbers only (antenna web page and /api/motor); active = at least one attempt"""
		acum = T.acum()
		for slot in sorted(self._readuceri):
			e = self._readuceri[slot]
			if not e["incercari"] and not e.get("verificari"):
				continue
			inc = e["incercarea"]
			o = e.get("ocolire")
			in_curs = o is not None or (inc is not None and not inc["judecata"])
			asteapta = e["revenit_la"] is None and e["urmatoarea_la"] is not None
			# Bypass of current attempt: path to it ("take", "towards") or return to channel satellite
			ocolire = None
			if o is not None:
				ocolire = {"prin": o["prin"], "faza": o["faza"], "secunde": int(acum - o["pornita_la"])}
			elif inc is not None and not inc["judecata"] and inc.get("prin") is not None:
				ocolire = {"prin": inc["prin"], "faza": "inapoi", "secunde": int(acum - inc["la"])}
			if ocolire is not None:
				text = _gradeTextWeb(ocolire["prin"])
				if text:
					ocolire["prin_text"] = text
			# Verification on references in progress (transponder currently attempted) and antenna found in place
			verificare = None
			v = e.get("verificare")
			if v is not None:
				tp = v["refs"][min(v["i"], len(v["refs"]) - 1)] if v["refs"] else None
				verificare = {"n": v["n"], "faza": v["faza"], "tp_text": _tpText(tp) if tp else "",
					"referinta": min(v["i"], len(v["refs"]) - 1) + 1, "referinte": len(v["refs"]),
					"secunde": int(acum - v["pornita_la"])}
			l = e.get("la_loc")
			la_loc = {"tp_text": l["tp_text"], "secunde": int(acum - l["la"])} if l is not None else None
			return {"activa": True, "slot": slot, "sat": e["sat"], "fel": e["fel"], "incercari": e["incercari"],
				"in_curs": in_curs, "semnal_revenit": e["revenit_la"] is not None,
				"fara_semnal_s": int(acum - e["pierdut_la"]) if e["revenit_la"] is None else 0,
				"urmatoarea_s": max(0, int(round(e["urmatoarea_la"] - acum))) if asteapta else None,
				"ultima": dict(e["ultima"]) if e["ultima"] else None, "esecuri": e.get("esecuri", 0), "ocolire": ocolire,
				"verificari": e.get("verificari", 0), "verificare": verificare, "la_loc": la_loc,
				"oprita": e.get("oprita") is not None}
		return {"activa": False}

	# ------------------------------------------------------------------ bypassing

	def _alegeOcolirea(self, sec, slot, e, cu_tunerul=False):
		"""((orbital, transponder, seconds), "") for bypass, or (None, reason): only for the TV program, with
		nothing else on the tuner, with the core having the functions and another suitable satellite.
		`cu_tunerul`: tuner is already taken by verification (program stopped by us)."""
		if e.get("doar_direct"):
			return None, "revenire numai pe satelitul programului"
		if e.get("dupa_zap"):
			return None, ("pierderea a inceput la un zap de pe un canal cu semnal pe acelasi satelit, fara mutarea "
				"antenei: fara ocolire")
		if e["ocoliri"] >= OCOLIRE_MAX:
			return None, "ocolirea s-a facut deja de la plecarea antenei (cel mult %d pe o plecare)" % OCOLIRE_MAX
		if e["fel"] != "televizor":
			return None, "tunerul e al unei inregistrari (ocolirea ar opri-o)"
		if T.ecranStandby() is not None:
			return None, "standby"
		if T.inregistrarePeAntena(slot):
			return None, "o inregistrare foloseste antena"
		secunde = T.secundePanaLaInregistrare()
		if secunde is not None and secunde <= OCOLIRE_INREGISTRARE_S:
			return None, "o inregistrare porneste peste %d s" % max(0, int(secunde))
		if _transmisieInRetea():
			return None, "o transmisie in retea foloseste tunerul"
		if _transmisiePeSlot(slot):
			return None, "releul modulului de acces (serverul de flux) foloseste tunerul"
		for nume in ("hdsForgetRotorPosition", "hdsRotorMovingSlot", "hdsRotorArrived"):
			if not hasattr(sec, nume):
				return None, "nucleul nu are %s" % nume
		try:
			_gasire()
		except Exception as ex:
			return None, "luarea tunerului nu se poate incarca (%r)" % (ex,)
		if not cu_tunerul:
			try:
				if T.programCurent() is None:
					return None, "niciun program pe televizor"
			except Exception:
				return None, "programul de pe televizor nu se poate citi"
		alegere = _satelitOcolire(slot, e["sat"])
		if alegere is None:
			return None, ("niciun alt satelit al tunerului, deasupra orizontului, la cel putin %.0f grade de motor si cu "
				"transpondere" % OCOLIRE_MIN_GRADE)
		orbital, tp = alegere
		return (orbital, tp, (_drumMaximS(slot, orbital) or OCOLIRE_DRUM_IMPLICIT_S) + OCOLIRE_PRINDERE_S), ""

	def _pornesteOcolirea(self, sec, slot, e, acum, n, alegere, fara_ms, luare=None):
		orbital, tp, max_s = alegere
		o = {"n": n, "prin": orbital, "tp": tp, "max_s": float(max_s), "faza": "luare", "pornita_la": acum, "la": acum,
			"vazut": False, "luare": None}
		e["ocolire"] = o
		e["ocoliri"] += 1
		e["incercarea"] = None
		self._mutari_readucere[slot] = []
		self._panou_pana.pop(slot, None)
		_panouAscuns(True)
		T.anuntaCererea(CERERE_OCOLIRE % (n, _gradeText(orbital)))
		self._rand(sec, slot, "ocolire", n, e["sat"], fara_ms=fara_ms)
		T.jurnal("tunerul %s: fara semnal de %d s pe %s, incercarea de dinainte fara semnal: incercarea %d trece prin %s "
			"(programul se opreste, tunerul se acordeaza acolo cu pozitia uitata, cel mult %d s, apoi programul porneste "
			"iar)" % (T.numeTuner(slot), fara_ms // 1000, _gradeText(e["sat"]), n, _gradeText(orbital), int(max_s)))
		if luare is not None:
			# Tuner comes from no-signal verification (program is already stopped): bypass tune on the spot
			luare.la_cedare = lambda motiv, s=slot: self._ocolireSigur(s, lambda: self._ocolireCedata(s, motiv))
			o["luare"] = luare
			sec.hdsForgetRotorPosition(slot)
			self._ocolireLuata(slot, True, "")
			return
		luare = _gasire().LuareTuner(NUME_OCOLIRE,
			la_cedare=lambda motiv, s=slot: self._ocolireSigur(s, lambda: self._ocolireCedata(s, motiv)))
		o["luare"] = luare
		# Position forgotten before take: if tuner doesn't come, restored program sends command to satellite anyway
		sec.hdsForgetRotorPosition(slot)
		luare.ia(slot, lambda ok, motiv, s=slot: self._ocolireSigur(s, lambda: self._ocolireLuata(s, ok, motiv)),
			T.sesiuneInfoBar())

	def _ocolireSigur(self, slot, functie):
		try:
			functie()
		except Exception as ex:
			T.jurnal("ocolirea antenei: %r" % (ex,))
			self._ocolireDeUrgenta(slot)

	def _ocolireLuata(self, slot, ok, motiv):
		e = self._readuceri.get(slot)
		o = e.get("ocolire") if e is not None else None
		if o is None or o["faza"] != "luare":
			return
		sec = T.controlSec()
		acum = T.acum()
		if not ok:
			# LuareTuner put the program back; with position forgotten, its tune sends the command to the channel satellite
			self._ocolireRefuzata(sec, slot, e, acum, OCOLIRE_COD_TUNER, "tunerul nu s-a putut lua (%s)" % motiv, True)
			return
		sec.hdsForgetRotorPosition(slot)
		T.anuntaCererea(CERERE_OCOLIRE % (o["n"], _gradeText(o["prin"])))
		try:
			cod = int(_gasire().acordeaza(o["luare"].frontend, o["tp"]))
		except Exception as ex:
			T.jurnal("acordul ocolirii a dat eroare: %r" % (ex,))
			cod = -1
		if cod != 0:
			self._ocolireRefuzata(sec, slot, e, acum, OCOLIRE_COD_ACORD, "nucleul a refuzat acordul (cod %d)" % cod, False)
			return
		o["faza"] = "spre"
		o["la"] = acum
		self._mutari_readucere.setdefault(slot, []).append((o["prin"], acum * 1000.0))

	def _ocolireBate(self, sec, slot, e, acum):
		"""At every beat while program is stopped by bypass: stop requested by something else, then end of path
		to bypass (signal there, movement stopped in kernel or longest path passed)"""
		o = e["ocolire"]
		motiv = _ocolireOpritaDe(slot)
		if motiv:
			self._ocolireOprita(sec, slot, e, acum, motiv)
			return
		if o["faza"] == "luare":
			if acum - o["la"] > OCOLIRE_LUARE_MAX_S:
				self._ocolireOprita(sec, slot, e, acum, "tunerul nu a venit in %d s" % OCOLIRE_LUARE_MAX_S)
			return
		try:
			misca = int(sec.hdsRotorMovingSlot()) == slot
		except (AttributeError, TypeError, ValueError):
			misca = False
		if misca:
			o["vazut"] = True
		blocat, stare = _stareFrontend(o["luare"].frontend)
		trecut = acum - o["la"]
		if blocat and not misca:
			gata = True
		elif o["vazut"] and not misca:
			gata = _sosireCuSemnal(sec, slot)
		elif not o["vazut"] and trecut >= OCOLIRE_PORNIRE_S and stare != "TUNING":
			gata = False
		elif trecut >= o["max_s"]:
			gata = False
		else:
			return
		self._ocolireInapoi(sec, slot, e, acum, gata)

	def _ocolireInapoi(self, sec, slot, e, acum, semnal):
		o = e["ocolire"]
		dupa_ms = int((acum - o["pornita_la"]) * 1000)
		mers_ms = _mersSpre(sec, slot, o["prin"], o["la"])
		faza = "ocolire_semnal" if semnal else "ocolire_fara_semnal"
		e["ultima"] = {"faza": faza, "prin": o["prin"], "dupa_ms": dupa_ms, "mers_ms": mers_ms}
		# Queue also says bypass position (request from start expired in the meantime)
		T.anuntaCererea(CERERE_OCOLIRE % (o["n"], _gradeText(o["prin"])))
		self._rand(sec, slot, faza, o["n"], e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000), dupa_ms=dupa_ms,
			mers_ms=mers_ms)
		T.jurnal("tunerul %s: ocolirea prin %s %s dupa %.1f s; acum inapoi spre %s, cu pozitia uitata (incercarea %d)" % (
			T.numeTuner(slot), _gradeText(o["prin"]), "a prins semnal" if semnal else "fara semnal", dupa_ms / 1000.0,
			_gradeText(e["sat"]), o["n"]))
		self._inapoi(sec, slot, e, acum, o, o["prin"])

	def _inapoi(self, sec, slot, e, acum, o, prin):
		"""Tuner given back and program started again with forgotten position: command to channel satellite leaves
		at its tune, with 18 V as the longest path; attempt is judged from here as a direct one"""
		e["ocolire"] = None
		luare = o["luare"]
		ref = luare.uita_canalul() if luare is not None else None
		if luare is not None:
			luare.elibereaza(reda_canalul=False)
		sec.hdsForgetRotorPosition(slot)
		T.anuntaCererea(CERERE_INAPOI % (o["n"], _gradeText(e["sat"])) if prin is not None else CERERE_READUCERE % o["n"])
		e["incercarea"] = {"la": acum, "n": o["n"], "judecata": False, "semnal_la": None, "prin": prin}
		self._mutari_readucere.setdefault(slot, []).append((e["sat"], acum * 1000.0))
		if ref is not None:
			_pornesteProgramul(ref)

	def _ocolireRefuzata(self, sec, slot, e, acum, cod, motiv, program_pus):
		o = e["ocolire"]
		self._rand(sec, slot, "ocolire_refuzata", o["n"], e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000),
			dupa_ms=int((acum - o["pornita_la"]) * 1000), cod=cod)
		e["ultima"] = {"faza": "ocolire_refuzata", "prin": o["prin"], "cod": cod}
		T.jurnal("tunerul %s: ocolirea prin %s nu a pornit: %s; incercarea %d merge direct spre %s" % (T.numeTuner(slot),
			_gradeText(o["prin"]), motiv, o["n"], _gradeText(e["sat"])))
		if program_pus:
			# program already started (LuareTuner), with position forgotten: its move is the attempt's
			e["ocolire"] = None
			e["incercarea"] = {"la": acum, "n": o["n"], "judecata": False, "semnal_la": None, "prin": None}
			self._mutari_readucere.setdefault(slot, []).append((e["sat"], acum * 1000.0))
			return
		self._inapoi(sec, slot, e, acum, o, None)

	def _ocolireOprita(self, sec, slot, e, acum, motiv):
		"""Something else has priority: user zap (its program starts), standby (program receives Standby screen),
		otherwise program starts again, with forgotten position (attempt goes direct)"""
		o = e["ocolire"]
		T.anuntaCererea(CERERE_OCOLIRE_OPRITA % (o["n"], motiv))
		self._rand(sec, slot, "ocolire_oprita", o["n"], e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000),
			dupa_ms=int((acum - o["pornita_la"]) * 1000))
		e["ultima"] = {"faza": "ocolire_oprita", "prin": o["prin"]}
		T.jurnal("tunerul %s: ocolirea prin %s s-a oprit: %s" % (T.numeTuner(slot), _gradeText(o["prin"]), motiv))
		luare = o["luare"]
		if motiv == MOTIV_ZAP:
			# User zap wins: its program (which couldn't tune while we held the tuner) starts now
			acelasi = _orbitalProgram() == e["sat"]
			e["ocolire"] = None
			if luare is not None:
				luare.elibereaza(reda_canalul=True)
			if acelasi:
				# Zap on channel satellite: its tune, with position forgotten by bypass, sends command back to
				# satellite, i.e., bypass return. Attempt is judged from here as a direct one (like _back), so
				# steps remain; zap movement (started at most one beat before) is no longer judged by arrival net
				e["incercarea"] = {"la": acum, "n": o["n"], "judecata": False, "semnal_la": None, "prin": o["prin"]}
				self._mutari_readucere.setdefault(slot, []).append((e["sat"], acum * 1000.0 - BATAIE_MS))
				return
			self._panou_pana.pop(slot, None)
			_panouAscuns(False)
			return
		if motiv == MOTIV_STANDBY:
			e["ocolire"] = None
			ref = luare.uita_canalul() if luare is not None else None
			if luare is not None:
				luare.elibereaza(reda_canalul=False)
			if ref is not None:
				_daStandbyului(T.ecranStandby(), ref)
			self._panou_pana.pop(slot, None)
			_panouAscuns(False)
			return
		self._inapoi(sec, slot, e, acum, o, None)

	def _ocolireCedata(self, slot, motiv):
		"""called SYNCHRONOUS through LuareTuner.yields when the coordinator gives the tuner to an extension: tuner is already
		given; program stopped by us starts when the tuner is released (_datoratBate)"""
		e = self._readuceri.get(slot)
		o = e.get("ocolire") if e is not None else None
		if o is None:
			return
		e["ocolire"] = None
		sec = T.controlSec()
		acum = T.acum()
		T.anuntaCererea(CERERE_OCOLIRE_OPRITA % (o["n"], "tunerul cerut de alta functie"))
		self._rand(sec, slot, "ocolire_oprita", o["n"], e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000),
			dupa_ms=int((acum - o["pornita_la"]) * 1000))
		e["ultima"] = {"faza": "ocolire_oprita", "prin": o["prin"]}
		T.jurnal("tunerul %s: ocolirea prin %s s-a oprit: %s; programul porneste cand tunerul se elibereaza" % (
			T.numeTuner(slot), _gradeText(o["prin"]), motiv))
		luare = o["luare"]
		ref = luare.uita_canalul() if luare is not None else None
		if ref is not None:
			self._datorat = ref
		self._panou_pana.pop(slot, None)
		_panouAscuns(False)

	def _ocolireDeUrgenta(self, slot):
		"""An error or end of restore with bypass (or verification) in progress: tuner given back and program
		started (no queue)"""
		e = self._readuceri.get(slot)
		v = e.get("verificare") if e is not None else None
		if v is not None:
			_inchideTransport(v)
			e["verificare"] = None
			self._anuleazaReper(v)
			e.pop("dupa_sosire", None)
			try:
				luare = v.get("luare")
				ref = luare.uita_canalul() if luare is not None else None
				if luare is not None:
					luare.elibereaza(reda_canalul=False)
				standby = T.ecranStandby()
				if ref is not None and standby is not None:
					_daStandbyului(standby, ref)
				elif ref is not None and T.programCurent() is None:
					_pornesteProgramul(ref)
			except Exception as ex:
				T.jurnal("verificarea nu a putut da tunerul inapoi: %r" % (ex,))
		o = e.get("ocolire") if e is not None else None
		if o is None:
			return
		e["ocolire"] = None
		try:
			luare = o.get("luare")
			ref = luare.uita_canalul() if luare is not None else None
			if luare is not None:
				luare.elibereaza(reda_canalul=False)
			standby = T.ecranStandby()
			if ref is not None and standby is not None:
				_daStandbyului(standby, ref)
			elif ref is not None and T.programCurent() is None:
				_pornesteProgramul(ref)
			elif standby is None and T.programCurent() is not None:
				# Program wasn't stopped, but position was forgotten: without a new tune nothing sends the command anymore
				sec = T.controlSec()
				if sec is not None and int(sec.hdsKnownRotorPosition(slot)) < 0:
					sec.hdsReaduceAntena(slot, e["sat"])
		except Exception as ex:
			T.jurnal("ocolirea nu a putut da tunerul inapoi: %r" % (ex,))

	# ------------------------------------------------------------------ reference verification

	def _alegeVerificarea(self, sec, slot, e):
		"""([transponders], "") for verification, or (None, reason): only for TV program, with nothing
		else on tuner (a recording never stops for verification) and with at least one reference"""
		if e["fel"] != "televizor":
			return None, "tunerul e al unei inregistrari (verificarea ar opri-o)"
		if T.ecranStandby() is not None:
			return None, "standby"
		if T.inregistrarePeAntena(slot):
			return None, "o inregistrare foloseste antena"
		secunde = T.secundePanaLaInregistrare()
		if secunde is not None and secunde <= OCOLIRE_INREGISTRARE_S:
			return None, "o inregistrare porneste peste %d s" % max(0, int(secunde))
		if _transmisieInRetea():
			return None, "o transmisie in retea foloseste tunerul"
		if _transmisiePeSlot(slot):
			return None, "releul modulului de acces (serverul de flux) foloseste tunerul"
		try:
			_gasire()
		except Exception as ex:
			return None, "luarea tunerului nu se poate incarca (%r)" % (ex,)
		try:
			if T.programCurent() is None:
				return None, "niciun program pe televizor"
		except Exception:
			return None, "programul de pe televizor nu se poate citi"
		tp_canal, _semnal = T.programPeTuner(slot)
		referinte = self._referinte(slot, e["sat"], tp_canal, cu_id=True)
		if not referinte:
			return None, "niciun alt transponder al satelitului de incercat cu TSID/ONID in lamedb"
		return referinte, ""

	def _pornesteVerificarea(self, sec, slot, e, acum, referinte):
		e["verificari"] = e.get("verificari", 0) + 1
		e["fara_de"] = None
		v = {"n": e["verificari"], "refs": list(referinte), "i": 0, "faza": "luare", "pornita_la": acum, "la": acum,
			"prinderi": 0, "refuzate": 0, "luare": None}
		e["verificare"] = v
		T.jurnal("tunerul %s: fara semnal de %d s pe %s: inaintea oricarei mutari, verificarea %d pe %s (alt transponder al "
			"aceluiasi satelit, fara comanda de motor; programul se opreste cat tine)" % (T.numeTuner(slot),
			int(acum - e["pierdut_la"]), _gradeText(e["sat"]), v["n"], ", ".join(_tpScurt(tp) for tp in v["refs"])))
		luare = _gasire().LuareTuner(NUME_OCOLIRE,
			la_cedare=lambda motiv, s=slot: self._ocolireSigur(s, lambda: self._verificareCedata(s, motiv)))
		v["luare"] = luare
		luare.ia(slot, lambda ok, motiv, s=slot: self._ocolireSigur(s, lambda: self._verificareLuata(s, ok, motiv)),
			T.sesiuneInfoBar())

	def _verificareLuata(self, slot, ok, motiv):
		e = self._readuceri.get(slot)
		v = e.get("verificare") if e is not None else None
		if v is None or v["faza"] != "luare":
			return
		sec = T.controlSec()
		acum = T.acum()
		if not ok:
			# LuareTuner put the program back: recovery runs as before
			self._verificareRefuzata(sec, slot, e, acum, OCOLIRE_COD_TUNER, "tunerul nu s-a putut lua (%s)" % motiv, True)
			return
		self._verificareAcord(sec, slot, e, v, acum)

	def _verificareAcord(self, sec, slot, e, v, acum):
		"""Tune without motor command on reference v["i"] (or on the next one, if kernel refuses it)"""
		self._anuleazaReper(v)
		for i in range(v["i"], len(v["refs"])):
			v["i"] = i
			tp = v["refs"][i]
			T.anuntaCererea(CERERE_VERIFICARE % (v["n"], i + 1, len(v["refs"]), _tpText(tp)))
			self._rand(sec, slot, "verificare", v["n"], e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000),
				dupa_ms=int((acum - v["pornita_la"]) * 1000))
			cod = T.acordFaraMotor(v["luare"].frontend, tp)
			if cod == 0:
				v["faza"] = "acord"
				v["la"] = acum
				v["prinderi"] = 0
				return
			T.jurnal("tunerul %s: verificarea pe %s: nucleul a refuzat acordul (cod %d)" % (T.numeTuner(slot),
				_tpScurt(tp), cod))
			v["refuzate"] += 1
		v["i"] = len(v["refs"]) - 1
		if v["refuzate"] >= len(v["refs"]):
			self._verificareRefuzata(sec, slot, e, acum, OCOLIRE_COD_ACORD, "nucleul a refuzat acordul", False)
			return
		self._verificareFaraSemnal(sec, slot, e, acum)

	@staticmethod
	def _anuleazaReper(v):
		proba = v.pop("nit", None)
		if proba is not None:
			proba.anuleaza()

	def _reperConfirmat(self, sec, slot, e, acum):
		"""Accept a reference only after verifying its actual orbital descriptor."""
		v = e["verificare"]
		if "nit" not in v:
			v["nit"] = T.CitireOrbital(T.demuxMotor(v["luare"]))
		proba = v["nit"]
		if not proba.gata:
			return False
		# The numbers of this very reading: the one of _verificaTransport came before it, on filters closed since then.
		tp = v["refs"][v["i"]]
		identitate = _identitate(getattr(proba, "transport", None), (tp.get("tsid"), tp.get("onid")))
		if identitate is not False and e["sat"] == pozitieDinTabele(proba.orbital, e["sat"], tp, identitate, self._locale.baza):
			return True
		v.get("blocate", set()).discard(v["i"])
		v.setdefault("neconfirmate", set()).add(v["i"])
		T.jurnal("motor reference NIT: tuner=%s target=%s received=%s" % (slot, e["sat"], proba.orbital))
		v["i"] += 1
		if v["i"] < len(v["refs"]):
			self._verificareAcord(sec, slot, e, v, acum)
		else:
			self._verificareFaraSemnal(sec, slot, e, acum)
		return False

	def _verificareBate(self, sec, slot, e, acum):
		"""Honor preemption before polling the current carrier and its transport ID."""
		v = e["verificare"]
		motiv = _ocolireOpritaDe(slot)
		if motiv == MOTIV_ZAP and self._zapInVerificare(sec, slot, e, acum):
			motiv = _ocolireOpritaDe(slot)
		if motiv:
			self._verificareOprita(sec, slot, e, acum, motiv)
			return
		if v["faza"] == "luare":
			if acum - v["la"] > OCOLIRE_LUARE_MAX_S:
				self._verificareOprita(sec, slot, e, acum, "tunerul nu a venit in %d s" % OCOLIRE_LUARE_MAX_S)
			return
		if "nit" in v:
			locked, state = _stareFrontend(v["luare"].frontend)
			if locked and state == "LOCKED":
				self._verificarePrinsa(sec, slot, e, acum)
				return
			self._anuleazaReper(v)
			v.get("blocate", set()).discard(v["i"])
		blocat, stare = _stareFrontend(v["luare"].frontend)
		tp = v["refs"][v["i"]]
		if blocat and stare == "LOCKED":
			v["prinderi"] += 1
			if v["prinderi"] < VERIFICARE_PRINDERI:
				return
			# A lock on a different satellite must never become evidence, even for MOT1.
			v.setdefault("neconfirmate", set()).add(v["i"])
			rezultat = _verificaTransport(v, tp, acum)
			if rezultat is None:
				return
			if rezultat:
				v["neconfirmate"].discard(v["i"])
				v.setdefault("blocate", set()).add(v["i"])
				self._verificarePrinsa(sec, slot, e, acum)
				return
		else:
			_inchideTransport(v)
			v["prinderi"] = 0
			if acum - v["la"] < _asteptarePrindere(tp):
				return
		v["i"] += 1
		if v["i"] < len(v["refs"]):
			self._verificareAcord(sec, slot, e, v, acum)
			return
		self._verificareFaraSemnal(sec, slot, e, acum)

	def _zapInVerificare(self, sec, slot, e, acum):
		"""user zap while verification holds the tuner. On the same satellite, with the requested program without tuner (could not
		tune while tuner is the verification's), verification continues: the requested program stops and starts itself at the end
		of it, in place of the one stopped by verification (LuareTuner.preia_canalul_cerut). True if zap was taken over; otherwise
		(different satellite, different tuner, tuner not yet taken, cannot read) zap wins, as before."""
		v = e["verificare"]
		luare = v.get("luare")
		if luare is None or not luare.are_tuner() or e["fel"] != "televizor":
			return False
		if _orbitalProgram() != e["sat"] or _tunerProgram() != -1:
			return False
		ref = luare.preia_canalul_cerut()
		if ref is None:
			return False
		e["program"] = _textProgram(ref)
		e["zap_la"] = acum
		dupa_ms = int((acum - v["pornita_la"]) * 1000)
		T.anuntaCererea(CERERE_VERIFICARE_ZAP % v["n"])
		self._rand(sec, slot, "verificare_zap", v["n"], e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000),
			dupa_ms=dupa_ms)
		T.jurnal("tunerul %s: zap pe acelasi satelit (%s) in timpul verificarii %d: verificarea merge mai departe, programul "
			"ales porneste la capatul ei" % (T.numeTuner(slot), _gradeText(e["sat"]), v["n"]))
		return True

	def _verificarePrinsa(self, sec, slot, e, acum):
		"""The transport matches lamedb. Restart playback without a motor command."""
		v = e["verificare"]
		if not self._reperConfirmat(sec, slot, e, acum):
			return
		e["verificare"] = None
		tp = v["refs"][v["i"]]
		text = _tpText(tp)
		dupa_ms = int((acum - v["pornita_la"]) * 1000)
		T.anuntaCererea(CERERE_VERIFICARE_PRINS % (v["n"], text))
		self._rand(sec, slot, "verificare_prins", v["n"], e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000),
			dupa_ms=dupa_ms)
		e["la_loc"] = {"la": acum, "tp_text": text, "program": e.get("program")}
		e["la_loc_n"] = e.get("la_loc_n", 0) + 1
		# Independent evidence is valid until the next scheduled check.
		if READUCERE_MOT1:
			self._la_loc_dovedit[slot] = e["sat"]
		self._noteazaReferintele(e["sat"], v, v["i"] + 1)
		for j in range(v["i"] if READUCERE_MOT1 else 0):
			if j not in v.get("blocate", ()) and j not in v.get("neconfirmate", ()):
				self._moarte.add(_cheieTp(e["sat"], v["refs"][j]))
				T.jurnal("tunerul %s: %s pe %s nu emite (fara semnal, iar alt transponder al satelitului s-a prins); nu se mai "
					"incearca la verificari" % (T.numeTuner(slot), _tpScurt(v["refs"][j]), _gradeText(e["sat"])))
		# Antenna proven in place: a departure after is a new departure (direct attempt first, then a bypass)
		e["ocoliri"] = 0
		e["esecuri"] = 0
		e["refuzate"] = 0
		e["dupa_zap"] = False
		e["fara_de"] = None
		pas = VERIFICARE_PASI_S[min(e["la_loc_n"], len(VERIFICARE_PASI_S)) - 1]
		e["urmatoarea_la"] = acum + pas
		e["ultima"] = {"faza": "verificare_prins", "tp_text": text, "dupa_ms": dupa_ms}
		e.pop("dupa_sosire", None)
		self._invataTp(e["sat"], _gasire().copie_tp(tp), slot=slot)
		T.jurnal("tunerul %s: verificarea %d a prins %s dupa %.1f s: antena e pe %s, transponderul canalului nu emite acum; "
			"nicio rotire, programul porneste iar; urmatoarea verificare peste %d s" % (T.numeTuner(slot), v["n"], text,
			dupa_ms / 1000.0, _gradeText(e["sat"]), pas))
		luare = v["luare"]
		ref = luare.uita_canalul() if luare is not None else None
		if luare is not None:
			luare.elibereaza(reda_canalul=False)
		if ref is not None:
			_pornesteProgramul(ref)

	def _verificareFaraSemnal(self, sec, slot, e, acum):
		"""No matching reference. Resume recovery with the tuner still allocated."""
		v = e["verificare"]
		e["verificare"] = None
		self._noteazaReferintele(e["sat"], v, len(v["refs"]))
		texte = ", ".join(_tpScurt(tp) for tp in v["refs"])
		dupa_ms = int((acum - v["pornita_la"]) * 1000)
		T.anuntaCererea(CERERE_VERIFICARE_FARA % (v["n"], texte))
		self._rand(sec, slot, "verificare_fara_semnal", v["n"], e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000),
			dupa_ms=dupa_ms)
		e["la_loc"] = None
		e["la_loc_n"] = 0
		e["ultima"] = {"faza": "verificare_fara_semnal", "tp_text": texte, "dupa_ms": dupa_ms}
		ds = e.pop("dupa_sosire", None)
		if _rezervaPreda(slot, v["luare"]):
			T.jurnal("tunerul %s: imaginea venea de pe internet; programul de satelit se pune la loc de tunerul verificarii"
				% T.numeTuner(slot))
		T.jurnal("tunerul %s: verificarea %d fara semnal pe %s dupa %.1f s: antena nu e pe %s, urmeaza %s" % (
			T.numeTuner(slot), v["n"], texte, dupa_ms / 1000.0, _gradeText(e["sat"]),
			"comanda trimisa din nou" if ds is not None else "readucerea"))
		if ds is not None:
			self._reiaCuTunerul(sec, slot, e, acum, v["luare"], ds)
			return
		self._incercare(sec, slot, e, acum, luare=v["luare"])

	def _verificareRefuzata(self, sec, slot, e, acum, cod, motiv, program_pus):
		v = e["verificare"]
		e["verificare"] = None
		T.anuntaCererea(CERERE_VERIFICARE_REFUZATA % (v["n"], motiv))
		self._rand(sec, slot, "verificare_refuzata", v["n"], e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000),
			dupa_ms=int((acum - v["pornita_la"]) * 1000), cod=cod)
		e["ultima"] = {"faza": "verificare_refuzata", "cod": cod}
		T.jurnal("tunerul %s: verificarea %d nu a pornit: %s; readucerea merge ca inainte" % (T.numeTuner(slot), v["n"],
			motiv))
		ds = e.pop("dupa_sosire", None)
		if ds is not None and not program_pus:
			self._reiaCuTunerul(sec, slot, e, acum, v["luare"], ds)
			return
		if ds is not None:
			# program put back by LuareTuner: command sent again as before (stopped, pause, started)
			self._pozitieReluare(sec, slot, e["sat"], ds["de_la"], ds["pornire"],
				"programul se opreste si porneste din nou peste %.1f s" % (ELIBERARE_CANAL_MS / 1000.0))
			self._reluare = {"slot": slot, "la": e["sat"], "pornita_la": None}
			if not self._acordaDinNou(slot):
				self._reluare = None
			return
		self._incercare(sec, slot, e, acum, luare=None if program_pus else v["luare"])

	def _verificareOprita(self, sec, slot, e, acum, motiv):
		"""Something else has priority: user zap (its program starts), standby (program receives Standby screen),
		otherwise program starts again, with known position (no command); attempt is not done now"""
		v = e["verificare"]
		_inchideTransport(v)
		e["verificare"] = None
		self._anuleazaReper(v)
		e["fara_de"] = None
		e.pop("dupa_sosire", None)
		T.anuntaCererea(CERERE_VERIFICARE_OPRITA % (v["n"], motiv))
		self._rand(sec, slot, "verificare_oprita", v["n"], e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000),
			dupa_ms=int((acum - v["pornita_la"]) * 1000))
		e["ultima"] = {"faza": "verificare_oprita"}
		T.jurnal("tunerul %s: verificarea %d s-a oprit: %s" % (T.numeTuner(slot), v["n"], motiv))
		luare = v["luare"]
		if motiv == MOTIV_ZAP:
			if luare is not None:
				luare.elibereaza(reda_canalul=True)
			return
		ref = luare.uita_canalul() if luare is not None else None
		if luare is not None:
			luare.elibereaza(reda_canalul=False)
		if ref is None:
			return
		if motiv == MOTIV_STANDBY:
			_daStandbyului(T.ecranStandby(), ref)
			return
		_pornesteProgramul(ref)

	def _verificareCedata(self, slot, motiv):
		"""called SYNCHRONOUS through LuareTuner.yields when the coordinator gives the tuner to an extension: program stopped
		by verification starts when the tuner is released (_datoratBate)"""
		e = self._readuceri.get(slot)
		v = e.get("verificare") if e is not None else None
		if v is None:
			return
		_inchideTransport(v)
		e["verificare"] = None
		self._anuleazaReper(v)
		e["fara_de"] = None
		e.pop("dupa_sosire", None)
		sec = T.controlSec()
		acum = T.acum()
		T.anuntaCererea(CERERE_VERIFICARE_OPRITA % (v["n"], "tunerul cerut de alta functie"))
		self._rand(sec, slot, "verificare_oprita", v["n"], e["sat"], fara_ms=int((acum - e["pierdut_la"]) * 1000),
			dupa_ms=int((acum - v["pornita_la"]) * 1000))
		e["ultima"] = {"faza": "verificare_oprita"}
		T.jurnal("tunerul %s: verificarea %d s-a oprit: %s; programul porneste cand tunerul se elibereaza" % (
			T.numeTuner(slot), v["n"], motiv))
		ref = v["luare"].uita_canalul() if v["luare"] is not None else None
		if ref is not None:
			self._datorat = ref

	def _datoratBate(self):
		"""Program stopped by bypass and left without owner after a yield: starts when tuner is no longer held by anyone and
		no program is running; in standby it receives Standby screen; a program started in the meantime remains"""
		ref = self._datorat
		if ref is None:
			return
		try:
			if T.programCurent() is not None:
				self._datorat = None
				T.jurnal("programul oprit de ocolire ramane oprit: intre timp a pornit alt program")
				return
		except Exception:
			self._datorat = None
			return
		standby = T.ecranStandby()
		if standby is not None:
			self._datorat = None
			_daStandbyului(standby, ref)
			return
		if T.tunerLaAltcineva():
			return
		self._datorat = None
		T.jurnal("tunerul s-a eliberat; programul oprit de ocolire porneste din nou")
		_pornesteProgramul(ref)

	def _reiaSigur(self):
		try:
			self._reia()
		except Exception as e:
			self._reluare = None
			T.jurnal("programul nu a putut porni din nou: %r" % (e,))

	def _reia(self):
		ref, self._de_reluat = self._de_reluat, None
		reluare, self._reluare = self._reluare, None
		if ref is None:
			return
		nav = _navigatie()
		if nav is None:
			return
		if nav.getCurrentlyPlayingServiceReference() is not None:
			# User zap: its movement is its own (it has the right to resume it), not ours
			T.jurnal("in pauza a pornit alt program; plasa nu il schimba")
			return
		standby = T.ecranStandby()
		# A Screen is also a dict (Screen.py): one without components would be "false", hence comparison with None
		if standby is not None:
			# Standby starts at wake-up only the program stopped by it (Standby.py:64-92); we stopped this one, so we give it
			# to it (like Components/HdsLnbAplicare.py, _reacordeaza), otherwise at wake-up the screen would remain black
			try:
				if getattr(standby, "prev_running_service", None) is None and \
						getattr(standby, "paused_service", None) is None:
					standby.prev_running_service = ref
			except Exception as e:
				T.jurnal("programul pentru trezire: %r" % (e,))
			T.jurnal("receptorul a intrat in standby in pauza; programul porneste la trezire")
			return
		if reluare is not None:
			# Movement starting now is a resume: if it ends all without signal, nothing is sent anymore
			reluare["pornita_la"] = T.acum() * 1000.0
			self._reluare = reluare
		# Same program that was running (already passed parental control), now on a new channel
		nav.playService(ref, checkParentalControl=False)


def _gradeText(orbital):
	"""19.2E / 5.0V for log (no translation); position remains in kernel format, only text changes"""
	if orbital is None or orbital < 0:
		return "?"
	from Components.DishMath import orbitalToDegrees
	grade = orbitalToDegrees(orbital)
	return ("%.1f" % abs(grade)).replace(".", ",") + ("E" if grade >= 0 else "V")


def _orbitalProgram():
	"""Orbital position (0..3599) of the program running now, from its reference, or None"""
	try:
		ref = T.programCurent()
	except Exception:
		return None
	if ref is None:
		return None
	try:
		from Components import HdsLocul
		return HdsLocul.orbitalDinReferinta(ref)
	except Exception:
		return None


def _tunerProgram():
	"""Tuner on which current program tuned (tuner_number from frontendInfo), -1 when it has none (couldn't tune,
	e.g., while tuner is held by verification), None when it cannot be read"""
	nav = _navigatie()
	if nav is None:
		return None
	try:
		serviciu = nav.getCurrentService()
		info = serviciu.frontendInfo() if serviciu is not None else None
		date = (info.getFrontendData() if info else None) or {}
		return int(date.get("tuner_number", -1))
	except Exception:
		return None


def stareReaducere():
	"""current antenna recovery, for Components/HdsMotorStare.stareJson; no import"""
	p = _unic
	if p is None:
		return {"activa": False}
	return p.stareReaducere()


def semnalSlab():
	"""Report weak signal while a recent position is still credible."""
	p = _unic
	if p is None:
		return False
	if not READUCERE_MOT1:
		return False
	try:
		# Black screen asks only when program is without signal; here: antenna is proven on its satellite
		dovedite = set(p._la_loc_dovedit.values())
		if not dovedite:
			return False
		acum = T.acum()
		sateliti = {_orbitalProgram()}
		sateliti.update(e.get("sat") for e in list(p._readuceri.values()))
		sateliti.update(r[0] for r in list(p._reacordat.values()) if acum - r[1] < READUCERE_PASI_S[0] + 10)
		return bool(dovedite & sateliti)
	except Exception:
		return False


def transponderNuEmite():
	"""Return a different carrier locked by verification or just before the failed zap."""
	p = _unic
	if p is None:
		return ""
	try:
		program = p._programCurent()
		for slot, e in list(p._readuceri.items()):
			if program is None or e.get("verificare") is not None:
				continue
			l = e.get("la_loc")
			if l is not None and l.get("program") == program:
				return l.get("tp_text") or ""
			ref = p._tp_dupa_zap.get(slot)
			if ref and ref[0] == program == e.get("program") and p._la_loc_dovedit.get(slot) == e["sat"]:
				return ref[1]
	except Exception:
		return ""
	return ""


def _inchideTransport(v):
	"""Close both filters before retuning or handing back the raw channel."""
	lectura = v.pop("transport", None)
	if lectura:
		for fd in lectura["filtre"]:
			lectura["sursa"].inchide(fd)


def _citesteIdentitate(sursa, fd, tabel, rest):
	"""One current, CRC-checked section suffices for the table identity."""
	from Components.HdsAnalizaFlux import imparte
	for _i in range(4):
		buf = sursa.citeste(fd)
		if not buf:
			return b"" if buf == b"" else rest
		sectiuni, rest = imparte(buf, rest)
		for s in sectiuni:
			if s[1] & 0x80:
				tabel.primeste(s)
			if tabel.cheie is not None:
				return b""
	return rest


def _verificaTransport(v, tp, acum):
	"""Poll current PAT and actual SDT on the existing motor tick. None means still pending."""
	try:
		from Components.HdsAnalizaFlux import SursaDemux
		g = _gasire()
		if "transport" not in v:
			demux = v["luare"].canal.reserveDemux()
			if isinstance(demux, (tuple, list)):
				demux = demux[0]
			if demux < 0:
				raise ValueError("demux indisponibil")
			sursa = SursaDemux(demux)
			lectura = v["transport"] = {"sursa": sursa, "filtre": {}, "start": acum}
			for pid, tid in ((g.PID_PAT, g.TID_PAT), (g.PID_SDT, g.TID_SDT)):
				fd = sursa.sectiuni(pid, tid, crc=True)
				lectura["filtre"][fd] = g.TabelCanale(tid), b""
		lectura = v["transport"]
		gata = True
		for fd, (tabel, rest) in lectura["filtre"].items():
			if tabel.cheie is None:
				rest = _citesteIdentitate(lectura["sursa"], fd, tabel, rest)
				lectura["filtre"][fd] = tabel, rest
			if tabel.cheie is None:
				gata = False
				continue
			tsid, _versiune, _ultima, onid = tabel.cheie
			if tsid != tp["tsid"] or (tabel.tid == g.TID_SDT and onid != tp["onid"]):
				T.jurnal("%s: TSID/ONID %s/%s, lamedb %s/%s" % (
					_tpScurt(tp), tsid, onid, tp["tsid"], tp["onid"]))
				_inchideTransport(v)
				return False
		if not gata and acum - lectura["start"] < VERIFICARE_TABELE_S:
			return None
		if not gata:
			T.jurnal("%s: PAT/SDT incomplete" % _tpScurt(tp))
	except Exception as ex:
		T.jurnal("%s: citirea PAT/SDT a esuat: %r" % (_tpScurt(tp), ex))
		gata = False
	_inchideTransport(v)
	return gata


def _cheieTp(sat, tp):
	"""Key of a dead reference (MOT1): satellite, polarization and frequency in MHz"""
	try:
		return (int(sat), tp.get("polarisation"), int(tp.get("frequency", 0)) // 1000)
	except (AttributeError, TypeError, ValueError):
		return (sat, None, None)


def _acelasiTp(a, b):
	"""True when two transponders are the same: same polarization, frequency at most VERIFICARE_TOLERANTA_KHZ"""
	try:
		return a.get("polarisation") == b.get("polarisation") and \
			abs(int(a.get("frequency", 0)) - int(b.get("frequency", 0))) <= VERIFICARE_TOLERANTA_KHZ
	except (AttributeError, TypeError, ValueError):
		return False


def _transpondereVecine(slot, sat):
	"""Transponders of other motor satellites, from satellites.xml as NimManager has it (no scan filtering: a twin
	is searched in everything broadcasting there), sorted by (polarization, frequency in MHz) -> [(frequency,
	rate)], so a search hits only a few MHz; {} if they cannot be read"""
	try:
		from Components.NimManager import nimmanager
	except Exception:
		return {}
	vecine = {}
	for orbital, _nume in T.sateliti(slot):
		if orbital == sat:
			continue
		try:
			for x in nimmanager.getTransponders(orbital) or []:
				if x[0] == 0:
					vecine.setdefault((int(x[3]), int(x[1]) // 1000), []).append((int(x[1]), int(x[2])))
		except Exception:
			continue
	return vecine


def _areGeaman(tp, vecine):
	"""True when on another satellite (neighbors: _transpondereVecine) there is a transponder with the same polarization, frequency
	at most VERIFICARE_GEAMAN_KHZ and same symbol rate (at 1 %): tuner would catch it even with the antenna there"""
	try:
		f = int(tp.get("frequency", 0))
		sr = int(tp.get("symbol_rate", 0))
		pol = int(tp.get("polarisation"))
	except (AttributeError, TypeError, ValueError):
		return True
	marja = max(1000, sr // 100)
	mhz = VERIFICARE_GEAMAN_KHZ // 1000 + 1
	for m in range(f // 1000 - mhz, f // 1000 + mhz + 1):
		for vf, vsr in vecine.get((pol, m), ()):
			if abs(vf - f) <= VERIFICARE_GEAMAN_KHZ and abs(vsr - sr) <= marja:
				return True
	return False


def _ordineReferinta(tp):
	"""Order of references from satellite list, as for bypass: horizontal first, among them DVB-S with high rate"""
	return (tp.get("polarisation") != 0, not (tp.get("system") == 0 and tp.get("symbol_rate", 0) >= 20000000))


def _tpScurt(tp):
	"""11494 H (frequency in MHz and polarization), for log and for backend request"""
	try:
		pol = "HVLR"[tp["polarisation"]] if 0 <= tp["polarisation"] <= 3 else "?"
		return "%d %s" % (int(tp["frequency"]) // 1000, pol)
	except (KeyError, TypeError, ValueError):
		return "?"


def _tpText(tp):
	"""11494 H 22000 DVB-S2 8PSK 2/3 (as in Find signal), or short form"""
	return T.transponderText(tp) or _tpScurt(tp)


def _asteptarePrindere(tp):
	"""How long to wait for lock on a reference: kernel time by symbol rate plus margin (Find signal)"""
	try:
		return float(_gasire().interval_incercare_s(tp))
	except Exception:
		return float(VERIFICARE_PRINDERE_S)


def _utilizator(slot, pe_slot=None, semnal=False):
	"""Return the motor tuner's current user, confirmed RF and requested orbit.
	Reuse the live service sample from this tick when available."""
	if pe_slot is None:
		pe_slot, semnal = T.programulCurentPeSlot(slot)
	if pe_slot:
		orbital = _orbitalProgram()
		return ("televizor", semnal, orbital) if orbital is not None else None
	nav = _navigatie()
	if nav is None:
		return None
	try:
		inregistrari = nav.getRecordings() or []
	except Exception:
		return None
	for rec in inregistrari:
		try:
			info = rec.frontendInfo()
			if not info or (info.getFrontendData() or {}).get("tuner_number", -1) != slot:
				continue
			orbital = int((info.getTransponderData(True) or {}).get("orbital_position", -1))
			if orbital < 0:
				continue
			return "inregistrare", T.semnalConfirmat(T._stareServiciu(info)), orbital
		except Exception:
			continue
	# Image stream server sessions (Hds/DabT2/server8001.py, eServiceCenter.record, so not in getRecordings): access
	# module relay holds motor tuner like this when TV program didn't receive tuner (tune failed); and channel
	# without data that relay still requests, in pause between two requests (no recording now)
	for t in _tunereServer8001():
		try:
			if int(t.get("slot", -1)) == slot and int(t.get("orbital", -1)) >= 0:
				return "transmisie", bool(t.get("blocat")), int(t["orbital"])
		except (TypeError, ValueError):
			continue
	# satellite channel without signal, now replaced by internet (HdsDvbIRezerva): entire TV program
	orbital = _rezervaOrbital(slot)
	if orbital is not None:
		return "televizor", False, orbital
	return None


def _tunereServer8001():
	"""Tuners of the image stream server sessions (Hds/DabT2/server8001.tuners): [{'slot', 'orbital', 'locked',
	'ref', 'in_pauza'}]. No import (module loaded by image at boot); [] if missing or cannot read."""
	m = sys.modules.get("Hds.DabT2.server8001")
	f = getattr(m, "tunere", None) if m is not None else None
	if f is None:
		return []
	try:
		return list(f() or [])
	except Exception:
		return []


def _transmisiePeSlot(slot):
	"""True while a stream server session (access module relay) holds or requests `slot` tuner"""
	for t in _tunereServer8001():
		try:
			if int(t.get("slot", -1)) == slot:
				return True
		except (TypeError, ValueError):
			continue
	return False


def _transmisieDinNou(sec, slot):
	"""Restore for access module relay when tuner is free between two of its requests (channel pause without data):
	position is forgotten, and channel pause is cleared, so next request tune sends motor command. -> True
	if position was forgotten."""
	uita = getattr(sec, "hdsForgetRotorPosition", None)
	if uita is None:
		return False
	try:
		uita(slot)
	except Exception as ex:
		T.jurnal("readucerea releului: pozitia nu s-a uitat (%r)" % (ex,))
		return False
	m = sys.modules.get("Hds.DabT2.server8001")
	fara = getattr(m, "fara_pauza", None) if m is not None else None
	for t in _tunereServer8001():
		try:
			if fara is not None and int(t.get("slot", -1)) == slot:
				fara(t.get("ref"))
		except Exception:
			continue
	return True


def _gasire():
	"""Components/HdsGasireSemnal: tuner taking (LuareTuner) and tuning (acordeaza), written only once there"""
	from Components import HdsGasireSemnal
	return HdsGasireSemnal


def _pornesteProgramul(ref):
	"""Program stopped by bypass starts again; already passed parental control (like net, _resume)"""
	nav = _navigatie()
	if nav is not None:
		nav.playService(ref, checkParentalControl=False)


def _daStandbyului(standby, ref):
	"""Standby starts at wake-up only the program stopped by it (Standby.py:64-92): we give it the one stopped by us"""
	try:
		if standby is not None and getattr(standby, "prev_running_service", None) is None and \
				getattr(standby, "paused_service", None) is None:
			standby.prev_running_service = ref
			T.jurnal("programul oprit de ocolire porneste la trezire")
	except Exception as e:
		T.jurnal("programul pentru trezire: %r" % (e,))


def _transmisieInRetea():
	"""True while a network stream (Components/HdsTransmisie.py, TV in browser) or an enigma2 stream server
	client holds a channel: on a motorized receiver they only work from the TV's transponder, so bypassing
	them would take the tuner. No import; if it cannot be read, True (safe side)."""
	m = sys.modules.get("Components.HdsTransmisie")
	manageri = getattr(m, "_MANAGER", None) if m is not None else None
	if manageri:
		try:
			if manageri[0].transmise():
				return True
		except Exception:
			return True
	try:
		from enigma import eStreamServer
	except ImportError:
		return False
	try:
		return bool(eStreamServer.getInstance().getConnectedClients())
	except Exception:
		return True


def _satelitOcolire(slot, sat):
	"""(orbital, transponder) for bypass: among tuner satellites above horizon, at least
	OCOLIRE_MIN_GRADE degrees of motor (USALS angle, like core at command 6E) from channel satellite, the closest
	one that has a good transponder (T.alegeTransponder); None if none or location unknown"""
	loc = T.coordonateUsalsNumere(slot)
	if loc is None:
		return None
	from Components import HdsMotorPlafon as PL
	from Components import HdsMotorViteza as V
	from Components.DishMath import orbitalToDegrees
	u_sat = V.unghiMotor(orbitalToDegrees(sat), loc[0], loc[1])
	if u_sat is None:
		return None
	candidati = []
	for orbital, _nume in T.sateliti(slot):
		if orbital == sat:
			continue
		grade = orbitalToDegrees(orbital)
		if not PL.vizibil(grade, loc[0], loc[1]):
			continue
		u = V.unghiMotor(grade, loc[0], loc[1])
		if u is None or abs(u - u_sat) < OCOLIRE_MIN_GRADE:
			continue
		candidati.append((abs(u - u_sat), orbital))
	for _d, orbital in sorted(candidati):
		tp = _transponderOcolire(T.transpondereBune(orbital, slot))
		if tp:
			return orbital, tp
	return None


def _transponderOcolire(bune):
	"""bypass transponder: first a horizontal one (18 V all the way: motor runs on 18 V and signal comes when antenna
	arrives; on a vertical one core holds 18 V while longest path, then switches to 13 V), DVB-S with high rate when
	possible (T.alegeTransponder); no horizontals, chosen like Go to satellite"""
	orizontale = T._ListaTp(tp for tp in bune or [] if tp.get("polarisation") == 0)
	orizontale.prinse = sum(1 for tp in list(bune or [])[:getattr(bune, "prinse", 0)] if tp.get("polarisation") == 0)
	return T.alegeTransponder(orizontale) or T.alegeTransponder(bune)


def _drumMaximS(slot, orbital):
	"""seconds for the longest possible path to `orbital` (from the furthest edge of the visible arc), with learned
	speed and ceiling margin (Components/HdsMotorPlafon.seconds); None if the location or model is unknown."""
	try:
		from Components import HdsMotorPlafon as PL
		from Components import HdsMotorViteza as V
		from Components.DishMath import orbitalToDegrees
		loc = T.coordonateUsalsNumere(slot)
		if loc is None:
			return None
		arc = PL.arcMaxim(loc[0], loc[1], [orbitalToDegrees(orbital)])
		if arc is None:
			return None
		model = V.calibrare().model(slot)
		viteza = min(model["viteza"]["est"], model["viteza"]["vest"])
		return PL.secunde(arc, viteza, model["t0"])
	except Exception as e:
		T.jurnal("drumul cel mai lung spre %s nu se poate socoti: %r" % (_gradeText(orbital), e))
		return None


def _stareFrontend(fe):
	"""(locked, tuning state) for the frontend taken by the bypass; (False, "") if it cannot be read."""
	if fe is None:
		return False, ""
	try:
		d = {}
		fe.getFrontendStatus(d)
		return T.semnalConfirmat(d), str(d.get("tuner_state", ""))
	except Exception:
		return False, ""


def _sosireCuSemnal(sec, slot):
	"""True if the last core move to the slot stopped with signal (sec.cpp, hdsRotorArrived = 2)."""
	try:
		return int(sec.hdsRotorArrived(slot)) == 2
	except (AttributeError, TypeError, ValueError):
		return False


def _mersSpre(sec, slot, la, dupa):
	"""how long (ms) the kernel move towards `la` started after `dupa` (seconds, T.now) took, or -1"""
	try:
		if not sec.hdsRotorInfoValid(slot) or int(sec.hdsRotorToOrbital(slot)) != la:
			return -1
		trecut = int(sec.hdsRotorElapsedMs(slot))
		oprit_de = int(sec.hdsRotorStoppedMs(slot))
	except (AttributeError, TypeError, ValueError):
		return -1
	if trecut < 0:
		return -1
	if T.acum() * 1000.0 - trecut - max(0, oprit_de) < dupa * 1000.0 - POTRIVIRE_MS:
		return -1
	return trecut


def _ocolireOpritaDe(slot):
	"""why the ongoing bypass is stopping, or None; the tuner belongs to the bypass, so the coordinator does not ask
	(an extension requesting it reaches _bypassCeded)."""
	if T.ecranStandby() is not None:
		return MOTIV_STANDBY
	try:
		curent = T.programCurent()
		# internet image of the channel without signal (HdsDvbIRezerva) is not a user zap
		if curent is not None and not _rezervaEste(curent):
			return MOTIV_ZAP
	except Exception:
		return "programul de pe televizor nu se poate citi"
	if T.inregistrarePeAntena(slot):
		return "o inregistrare foloseste antena"
	secunde = T.secundePanaLaInregistrare()
	if secunde is not None and secunde <= OCOLIRE_INREGISTRARE_OPRIRE_S:
		return "o inregistrare porneste"
	if T.lacatProba():
		return "lacatul probei"
	if _comenziMotorActive() or _stapanComenzi():
		return "comenzile motorului"
	if _alteEcraneAscund():
		return "un ecran al antenei"
	if _probaLnb():
		return "proba LNB-ului"
	ecran = _ecranAntena()
	if ecran:
		return "ecranul %s" % ecran
	return None


def _gradeTextWeb(orbital):
	"""19.2 degrees East as in /api/motor (Components/HdsMotorStare.gradeText, already loaded when status is requested); no
	import."""
	m = sys.modules.get("Components.HdsMotorStare")
	f = getattr(m, "gradeText", None) if m is not None else None
	if f is None:
		return ""
	try:
		from Components.DishMath import orbitalToDegrees
		return f(orbitalToDegrees(orbital))
	except Exception:
		return ""


def _panouAscuns(da):
	"""automatic rotation panel (Screens/HdsDishMotor.py) stays hidden while the return movement runs"""
	try:
		from Components.HdsMotorStare import panou_automat_oprit
		panou_automat_oprit("readucere", da)
	except Exception as e:
		T.jurnal("panoul automat: %r" % (e,))


def _dupaSosireMs():
	"""how long the automatic panel shows a stopped movement (Components/HdsMotorStare.MILISECUNDE_DUPA_SOSIRE)"""
	m = sys.modules.get("Components.HdsMotorStare")
	try:
		return int(getattr(m, "MILISECUNDE_DUPA_SOSIRE", 6000))
	except (TypeError, ValueError):
		return 6000


def _alteEcraneAscund():
	"""True while Antenna rotation or Signal finding keeps the panel automatically hidden (Components/HdsMotorStare._hidden_by)."""
	m = sys.modules.get("Components.HdsMotorStare")
	cine = getattr(m, "_ascuns_de", None) if m is not None else None
	return bool(cine) and bool(set(cine) - set(["readucere"]))


def _stapanComenzi():
	"""True while the screen or motor page (screen/web master in Components/HdsMotorComenzi.py) has the commands."""
	m = sys.modules.get("Components.HdsMotorComenzi")
	c = getattr(m, "_unic", None) if m is not None else None
	return c is not None and getattr(c, "stapan", None) is not None


def _probaLnb():
	"""True while LNB configuration has a change in test or unconfirmed (Components/HdsLnbAplicare.py)."""
	m = sys.modules.get("Components.HdsLnbAplicare")
	a = getattr(m, "APLICARE", None) if m is not None else None
	return a is not None and getattr(a, "faza", "liber") != "liber"


def _ecranAntena():
	"""the name of the antenna, scan, or tuner settings screen open on the TV, or None."""
	sesiune = T.sesiuneInfoBar()
	if not sesiune:
		return None
	try:
		dialoguri = [sesiune.current_dialog] + [x[0] for x in getattr(sesiune, "dialog_stack", [])]
	except Exception:
		return None
	for d in dialoguri:
		if d is not None and d.__class__.__name__ in ECRANE_ANTENA:
			return d.__class__.__name__
	return None


def _comenziMotorActive():
	"""True while "Antenna rotation" screen (Components/HdsMotorComenzi.py) holds the tuner or has a command in progress:
	waiting and stopping are done there (laSatelit, _urmaresteNucleul). No import: if module is not loaded, it is not."""
	m = sys.modules.get("Components.HdsMotorComenzi")
	c = getattr(m, "_unic", None) if m is not None else None
	if c is None:
		return False
	return getattr(c, "tuner", None) is not None or getattr(c, "stare", "liber") not in ("liber", "gata")


def _faraSemnalLaRand(e):
	"""the sequence's consecutive attempts without signal: judged as no signal plus refused by the core."""
	return e.get("esecuri", 0) + e.get("refuzate", 0)


def _omulLaAntena():
	"""True when the user has an antenna or motor command screen open (Antenna rotation, Signal finding, tuner
	configuration, scanning): after stopping the return, the new sequence starts here."""
	try:
		return bool(_comenziMotorActive() or _stapanComenzi() or _alteEcraneAscund() or _ecranAntena())
	except Exception:
		return False


def _arataOprirea(orbital, incercari):
	"""the message on the TV when stopping the return, once: one already shown or pending, with the same ID, is removed first
	(RemovePopup); in standby it waits for wake-up."""
	try:
		import builtins
		_ = getattr(builtins, "_", None) or (lambda text: text)
		text = _("Antena nu prinde semnal pe %s nici după %d încercări de readucere, așa că receptorul nu o mai mișcă. "
			"Verifică antena, LNB-ul și cablul. Pentru o nouă încercare, deschide Găsire semnal sau Rotirea antenei. "
			"În Rotirea antenei, la Poziții memorate, poți alege reperul 0, apoi satelitul.") % (_gradeText(orbital), incercari)
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.RemovePopup(MESAJ_OPRITA_ID)
		Notifications.AddNotificationWithID(MESAJ_OPRITA_ID, MessageBox, text, MessageBox.TYPE_INFO,
			timeout=MESAJ_OPRITA_S)
	except Exception as ex:
		T.jurnal("mesajul opririi readucerii: %r" % (ex,))
