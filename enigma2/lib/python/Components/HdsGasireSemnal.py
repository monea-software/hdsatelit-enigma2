# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsGasireSemnal.py - logic for "Signal Finder": tuners, satellites, transponders, taking the tuner,
# stopping and replacing the channel, tuning (DVB-S and DVB-S2; from GST7 and DVB-T/T2 and DVB-C), motor
# waiting, signal reading, verdict, and texts. The TV screen (Screens/Satfinder.py) and the web page read the same dictionary
# (Measurement.state()), so there aren't two truths.
#
# Tuning is done in one place: LuareTuner and tune() from here are
# also used by the motor screen, they are not written a second time.
#
# What the kernel receives is not decided here: the rules (motiv_refuz, FEC lists, modulations, roll-off,
# transpondere_satelit, in_parametri) are written once in Screens/ScanerSatelit.py and are taken from there,
# lazily (_rules function), without loading any screen.
#
# The main loop never stops: everything runs on eTimer (allocation with retry at 150 ms, reading at 250 ms,
# watchdog at 5 s, channel due after a failure at 1 s). No waiting, no sleep, no thread.
#
# Positions remain raw everywhere (0..3599; 5,0° west = 3550). The kernel does USALS itself from them; a translation to -50
# would send the antenna towards 5,0° EAST (sec.cpp: SatLon = abs(orbital_position) / 10).

import os
import sys
import time

from Components.HdsMotorStare import stareMotor, secundeText
from Components import HdsSemnalDetalii as SignalDetails

# ---------------------------------------------------------------- constants
# Fields of the eDVBFrontendParametersSatellite structure (lib/dvb/frontendparms.h). Only they reach the kernel.
CAMPURI_NUCLEU = ("frequency", "symbol_rate", "polarisation", "fec", "inversion", "orbital_position",
	"system", "modulation", "rolloff", "pilot")
# DVB-S2 multistream transponder stream (same structure; lib/dvb/hdsmultistream.h): stream (ISI), PLS sequence and its
# code. They go to the core only when the transponder requests them (ScanerSatelit.are_multistream); a regular
# transponder keeps the 10 fields above, as before. Default values are those of the structure: no filter, Gold 0.
CAMPURI_FLUX = ("is_id", "pls_mode", "pls_code")
CAMPURI_T2MI = ("t2mi_plp_id", "t2mi_pid")
FLUX_IMPLICIT = {"is_id": -1, "pls_mode": 1, "pls_code": 0}

SISTEM_DVB_S, SISTEM_DVB_S2 = 0, 1

PAS_CITIRE_MS = 250           # frontend reading
PAS_ALOCARE_MS = 150          # retry allocation after stopping the channel
ALOCARE_MAXIM_S = 3.0         # stream 8001 releases the tuner only when the loop processes the closure
PAS_PAZA_MS = 5000            # scheduled recordings and web page
WEB_FARA_CERERE_S = 30        # web page closed: measurement stops by itself
PAS_DATORIE_MS = 1000         # channel stopped by measurement and left orphaned after a yield: starts when the tuner is free
INREGISTRARE_OPRIRE_S = 90    # measurement gives the tuner back 90 s before a recording starts
INREGISTRARE_ANUNT_S = 600    # under 10 minutes it is announced beforehand
PRINDERI_LA_RAND = 2          # "Signal locked" = locked for 2 readings in a row, with the motor stopped
MARJA_PRINDERE_S = 3          # above the core lock time (calcLockTimeout)
VARF_S = 10                   # quality peak, for alignment
TOLERANTA_FRECVENTA_KHZ = 2000
DETALII_MAXIM = 2             # how many messages fit under the list (skin: 1000 x 168, HdsRegular 28)
MESAJ_SCURT_S = 6
# The highest level the tuner driver can output: GetSignalStrength (hi_tuner.ko) keeps the percentage made from AGC between 3 and
# 98, and FE_READ_SIGNAL_STRENGTH outputs it multiplied by 655 (la_suta(98 * 655) = 97). The RF tuner dBm scale is missing
# (its datasheet is not public), so 'too strong' has no dBm threshold: the sign is the level held at this ceiling for at least
# VARF_S seconds, with the tuner failing to lock the transponder or having lost it. With the signal locked nothing is said:
# quality is also capped at 98, and a threshold below which it would be bad is not measured.
NIVEL_PLAFON = 98 * 655

# Ideal Es/N0, normal FECFRAME: ETSI EN 302 307-1 V1.4.1, table 13.
# Selected parameters and measured MODCOD use the same DVB-S2 reference table.
SNR_REFERINTA = SignalDetails.IDEAL


def referinta_db(tp):
	"""Ideal reference for an explicit DVB-S2 modulation and FEC; never inferred from SNR or Auto."""
	if not tp or tp.get("system") != 1 or fel_tp(tp) != FEL_SATELIT:
		return None
	return SNR_REFERINTA.get(tp.get("modulation"), {}).get(tp.get("fec", tp.get("fec_inner")))


def text_referinta(tp):
	try:
		from Components.config import config
		activ = config.usage.hds_semnal_referinta.value
	except (ImportError, AttributeError, KeyError):
		activ = False
	db = referinta_db(tp) if activ else None
	return _("DVB-S2 reference Es/N0 (selected parameters): %.2f dB.") % db if db is not None else ""

# TRL6 (dnevnik, forum 683 #3576): list of channels on the locked transponder, read from current PAT and SDT (ETSI EN 300
# 468), without scanning and without any writing to the channel list. Two section filters on the raw channel demux
# (SursaDemux from Components/HdsAnalizaFlux.py, opened without blocking); an eTimer at PAS_CANALE_MS takes what has been
# gathered, at most CANALE_CITIRI_PE_PAS readings per filter, without any waiting (like the rest of the module: no thread, no
# sleep). Each filter closes when its table is complete; everything closes at CANALE_TERMEN_S, on a new transponder,
# on stop and on yield.
CANALE_TERMEN_S = 6.0         # current SDT repeats at least once every 2 s, PAT several times per second
PAS_CANALE_MS = 100
CANALE_CITIRI_PE_PAS = 16
PID_PAT, PID_SDT = 0x0000, 0x0011
TID_PAT, TID_SDT = 0x00, 0x42
# service_type from descriptor 0x48 (EN 300 468, table 87)
TIPURI_TV = (0x01, 0x11, 0x16, 0x19, 0x1F, 0x20)
TIPURI_RADIO = (0x02, 0x0A)

# GSW2 (Eduard 27.11.2026 16:07-16:36):
# - A: the requested transponder is actually that of the current program, on the same tuner: the measurement DOES NOT take the
#   tuner and DOES NOT stop the program; it reads level, quality, BER and lock from the frontend of the running service (getFrontendStatus
#   on the current service, like the info bar and "Channel information" page). The tuner is taken only for another transponder.
# - C: lock on the requested satellite ends the motor wait on the spot (our program reading, or the signal of
#   the current program on the same satellite, as seen on .129 at 16:01: the TV had locked in 8 s).
# - D: satellites outside USALS motor travel range (motor angle above UNGHI_MOTOR_MAXIM) or below ELEVATIE_MINIMA of the
#   antenna location are marked (Octagon .134, 53.0°W: mergi_la_unghi -82.1 and no movement); from ANT0712A the command
#   leaves without asking, and the reason is one row below the measurement (Masurare._departe, details).
UNGHI_MOTOR_MAXIM = 75.0
ELEVATIE_MINIMA = 5.0
SOSIRE_DUPA_ACORD_S = 3.0     # lock read earlier may be that of the previous transponder (before SET_FRONTEND)
PROGRAM_LIPSA_S = 3.0         # mode A: program stopped (zap in progress) this long before its measurement stops
PROGRAM_VERIFICARE_S = 1.0    # mode A: how often to check if the program is still on the measured transponder
CANAL_PROGRAM = object()      # mode A: channels on the transponder come from the program demux
PROGRAM_FARA_SEMNAL_S = 15    # mode A: program without signal for this long -> measurement takes the tuner, so it can tune

# timer.py:9-10 (TimerEntry.StateWaiting, StatePrepared)
TIMER_ASTEPTARE, TIMER_PREGATIT = 0, 1

# Measurement phases (stare()["faza"])
FAZE = ("oprita", "fara_tuner", "fara_sateliti", "alocare", "ocupat", "inregistrare", "inregistrare_programata",
	"refuzat", "acord", "motor", "prins", "fara_semnal", "pierdut", "standby")
FAZE_CU_CITIRE = ("acord", "motor", "prins", "fara_semnal", "pierdut")

# Value names, for display. FEC Auto is translated upon use.
NUME_FEC = {1: "1/2", 2: "2/3", 3: "3/4", 4: "5/6", 5: "7/8", 6: "8/9", 7: "3/5", 8: "4/5", 9: "9/10"}
NUME_MODULATIE = {1: "QPSK", 2: "8PSK", 4: "16APSK", 5: "32APSK"}
NUME_ROLLOFF = {0: "0,35", 1: "0,25", 2: "0,20"}

# GST7 (Tolek7, Satedu, 22.11.2026): terrestrial (DVB-T/T2) and cable (DVB-C) tuners too, built-in or USB. The tuner list
# takes the system the tuner is currently set to: the type chosen in Tuner settings for tuners with multiple types
# (NimManager sets slot.type), and for the combined DVB-T2/C tuner what is connected to it (config.Nims[n].hds_fel).
# Their transponder is in core units, created by Components/HdsListeCabluTerestru.py (tp_terestru: frequency in Hz; tp_cablu:
# frequency in kHz, symbol rate/s), with the fields of eDVBFrontendParametersTerrestrial and ...Cable structures. The type is
# visible from the fields (fel_tp), so the satellite transponder remains exactly as it was, without any extra key. The 5 V
# power supply of the terrestrial antenna is applied by the core upon tuning, from Tuner settings (frontend.cpp,
# config.Nims.N.terrestrial_5V); here it only states how it is set.
FEL_SATELIT, FEL_TERESTRU, FEL_CABLU = "S", "T", "C"
SECUNDE_PRINDERE_TC = 5       # frontend.cpp, calcLockTimeout: 5 s on cable and terrestrial
SR_CABLU_LISTA_GOALA = 6900000  # most used rate in Europe, for provider-less cable raster
NUME_LATIME = {0: "8 MHz", 1: "7 MHz", 2: "6 MHz", 4: "5 MHz", 5: "1,712 MHz", 6: "10 MHz"}
NUME_QAM_CABLU = {1: "QAM16", 2: "QAM32", 3: "QAM64", 4: "QAM128", 5: "QAM256"}


def _reguli():
	"""Core rules, written once in Screens/ScanerSatelit.py (screenless functions only)."""
	from Screens import ScanerSatelit
	return ScanerSatelit


def _nim():
	from Components.NimManager import nimmanager
	return nimmanager


def _liste():
	"""Cable and terrestrial lists and rules (frequencies, what the core receives), written once."""
	from Components import HdsListeCabluTerestru
	return HdsListeCabluTerestru


def fel_tp(tp):
	"""S (satellite), T (terrestrial) or C (cable), according to the transponder fields."""
	if tp and "bandwidth" in tp:
		return FEL_TERESTRU
	if tp and "fec_inner" in tp:
		return FEL_CABLU
	return FEL_SATELIT


def campuri_tp(tp):
	"""Core structure fields for the transponder type (for satellite and stream, which may be missing)."""
	fel = fel_tp(tp)
	if fel == FEL_TERESTRU:
		return _liste().CAMPURI_TERESTRU + _liste().CAMPURI_DVBT2
	if fel == FEL_CABLU:
		return _liste().CAMPURI_CABLU
	return CAMPURI_NUCLEU + CAMPURI_FLUX + CAMPURI_T2MI


def _intreg(v, implicit):
	try:
		return int(v)
	except (TypeError, ValueError):
		return implicit


def flux_tp(tp):
	"""{"is_id", "pls_mode", "pls_code"} when the transponder requests a stream or a PLS sequence, otherwise {} (regular
	transponder, nothing extra for the core). Missing items take the structure default value."""
	if not tp or not any(tp.get(k) is not None for k in CAMPURI_FLUX):
		return {}
	ms = dict((k, _intreg(tp.get(k), FLUX_IMPLICIT[k])) for k in CAMPURI_FLUX)
	return ms if _reguli().are_multistream(ms) else {}


def cheie_flux(tp):
	"""Stream as a comparable pair: (ISI or -1, (sequence, code) or None for default sequence). Stream 0 with default
	sequence (tail ":0:0:1" of lists made on other images) is the same transponder as the one without stream, as in the
	core when choosing the tuner (hdsmultistream.h, cereTunerMultistream)."""
	ms = flux_tp(tp)
	if not ms or not _reguli().cere_tuner_multistream(ms):
		return (-1, None)
	isi = ms["is_id"] if 0 <= ms["is_id"] <= 255 else -1
	pls = None if _reguli()._pls_implicit(ms["pls_mode"], ms["pls_code"]) else (ms["pls_mode"], ms["pls_code"])
	return (isi, pls)


def t2mi_tp(tp):
	"""PID and PLP distinct from ISI/PLS. PLP 0 is active; -1 stops decapsulation."""
	if not tp or not any(tp.get(k) is not None for k in CAMPURI_T2MI):
		return {}
	return {"t2mi_plp_id": _intreg(tp.get("t2mi_plp_id"), -1),
		"t2mi_pid": _intreg(tp.get("t2mi_pid"), 4096)}


def cheie_t2mi(tp):
	t = t2mi_tp(tp)
	return (t["t2mi_plp_id"], t["t2mi_pid"]) if t.get("t2mi_plp_id", -1) >= 0 else None


def suporta_t2mi(slot):
	"""Native tuning on the chosen DVB frontend, not on the slot number. The finder does not start the relay."""
	try:
		s = next(s for s in _nim().nim_slots if s.slot == slot)
		fe = s.frontend_id
		from enigma import eDVBFrontendParametersSatellite
		return (s.isCompatible("DVB-S2") and fe is not None and int(fe) >= 0
			and hasattr(eDVBFrontendParametersSatellite(), "t2mi_plp_id")
			and os.path.exists("/proc/stb/frontend/%d/t2mi" % int(fe)))
	except (AttributeError, TypeError, ValueError, StopIteration):
		return False


def refuz_t2mi(tp, slot=None):
	"""Same manual range as in the scanner. Without active PLP, native support is not requested."""
	t = t2mi_tp(tp)
	plp = t.get("t2mi_plp_id", -1)
	if plp == -1:
		return ""
	if tp.get("system") != SISTEM_DVB_S2 or not 0 <= plp <= 255 or not 32 <= t["t2mi_pid"] <= 8190:
		return _("T2-MI cere DVB-S2, un PLP între 0 și 255 și un PID între 32 și 8190.")
	if slot is not None and not suporta_t2mi(slot):
		return _("Tunerul ales nu are decapsulare T2-MI nativă. Alege un tuner cu suport T2-MI.")
	return ""


def copie_tp(tp):
	"""Core fields only. For satellite all 10 must be present (as before), and the stream is added only when the
	transponder requests it (flux_tp); explicit PID/PLP are kept including with PLP=-1. For
	terrestrial system and plp_id may be missing (None = unknown)."""
	if fel_tp(tp) == FEL_SATELIT:
		rez = dict((k, tp[k]) for k in CAMPURI_NUCLEU)
		rez.update(flux_tp(tp))
		rez.update(t2mi_tp(tp))
		return rez
	return dict((k, tp.get(k)) for k in campuri_tp(tp))


def _nav():
	import NavigationInstance
	return NavigationInstance.instance


def _coordonator():
	"""DAB+ / DVB-T2 coordinator from satellite, if loaded: Hds/DabT2/coordonator.py holds the object in
	sys.modules under this name. Without it, None."""
	m = sys.modules.get("hdsatelit_hds_coordonator")
	return getattr(m, "coordonator", None) if m is not None else None


def _ecran_standby():
	"""Standby screen currently open, or None. Screens.Standby is loaded from startup (mytest.py), so it is not imported
	here: it is taken from modules."""
	modul = sys.modules.get("Screens.Standby")
	return getattr(modul, "inStandby", None) if modul is not None else None


# ---------------------------------------------------------------- lists for screen and web
def polarizari():
	return [(0, _("Orizontală")), (1, _("Verticală")), (2, _("Circulară stânga")), (3, _("Circulară dreapta"))]


def sisteme(s2=True):
	return [(SISTEM_DVB_S, "DVB-S"), (SISTEM_DVB_S2, "DVB-S2")] if s2 else [(SISTEM_DVB_S, "DVB-S")]


def fec_dvbs():
	"""DVB-S FECs: those received by the core (FEC_DVBS), without "None" (15), which does not describe a transponder."""
	return [(f, _("Auto") if f == 0 else NUME_FEC[f]) for f in _reguli().FEC_DVBS if f in NUME_FEC or f == 0]


def fec_dvbs2():
	"""DVB-S2 FEC choices: exactly FEC_DVBS2. Since 0d96c3788 (TUR1212C) the list starts with 0 = Auto (prepare_sat
	accepts FEC Auto on DVB API 5), so 0 is shown as "Auto", like in fec_dvbs(); NUME_FEC has no key 0 (KeyError: 0
	broke the Signal finder screen and the web antenna page)."""
	return [(f, _("Auto") if f == 0 else NUME_FEC.get(f, str(f))) for f in _reguli().FEC_DVBS2]


def modulatii_dvbs2():
	return [(m, NUME_MODULATIE[m]) for m in _reguli().MOD_DVBS2]


def rolloffuri():
	return [(r, NUME_ROLLOFF[r]) for r in _reguli().ROLLOFF_VALIDE]


def piloti():
	return [(2, _("Auto")), (0, _("Oprit")), (1, _("Pornit"))]


# ---------------------------------------------------------------- small texts
def text_pozitie(poz):
	"""192 -> "19.2°E"; 3550 -> "5.0°W", written as in the scanner (Screens/ScanerSatelit.py, text_pozitie), so the same
	position does not appear in two ways. For display only, the core receives the raw position."""
	return _reguli().text_pozitie(poz)


def text_transponder(tp):
	""""11766 V 27500 DVB-S2 8PSK 3/4" or "10758 V 22000 DVB-S 3/4" (digits and abbreviations)."""
	if fel_tp(tp) != FEL_SATELIT:
		return text_tc(tp)
	pol = "HVLR"[tp["polarisation"]] if 0 <= tp["polarisation"] <= 3 else "?"
	fec = _("Auto") if tp["fec"] == 0 else NUME_FEC.get(tp["fec"], str(tp["fec"]))
	if tp["system"] == SISTEM_DVB_S2:
		text = "%d %s %d DVB-S2 %s %s" % (tp["frequency"] // 1000, pol, tp["symbol_rate"] // 1000,
			NUME_MODULATIE.get(tp["modulation"], "?"), fec)
		# streams of the same carrier are distinguished in the list: "stream 4", "PLS Root 8" (ScanerSatelit.text_multistream)
		ms = flux_tp(tp)
		if ms:
			text += " " + _reguli().text_multistream(ms)
		if cheie_t2mi(tp) is not None:
			text += " " + _("T2-MI PLP %d, PID %d.") % cheie_t2mi(tp)
		return text
	return "%d %s %d DVB-S %s" % (tp["frequency"] // 1000, pol, tp["symbol_rate"] // 1000, fec)


def text_tc(tp):
	"""Terrestrial: "474 MHz, channel 21, 8 MHz, DVB-T2" (without known system: "DVB-T2/T"); cable: "346 MHz, 6900 kSymb/s,
	QAM256"."""
	L = _liste()
	if fel_tp(tp) == FEL_TERESTRU:
		parti = ["%s MHz" % L.mhz(tp.get("frequency", 0))]
		canal = L.canal_din_frecventa(tp.get("frequency", 0))
		if canal is not None:
			parti.append(_("canalul %d") % canal)
		parti.append(NUME_LATIME.get(tp.get("bandwidth"), _("lățime Auto")))
		sistem = tp.get("system")
		parti.append({L.SISTEM_DVBT: "DVB-T", L.SISTEM_DVBT2: "DVB-T2"}.get(sistem, "DVB-T2/T"))
		return ", ".join(parti)
	return "%s MHz, %d kSymb/s, %s" % (L.mhz(tp.get("frequency", 0) * 1000), tp.get("symbol_rate", 0) // 1000,
		NUME_QAM_CABLU.get(tp.get("modulation"), _("modulație Auto")))


def latimi():
	"""Terrestrial bandwidths received by the core (like the terrestrial scanner: 8, 7, 6 MHz and Auto)."""
	return [(0, "8 MHz"), (1, "7 MHz"), (2, "6 MHz"), (3, _("Auto"))]


def sisteme_terestre():
	return [(1, "DVB-T2"), (0, "DVB-T")]


def modulatii_cablu():
	return [(0, _("Auto"))] + sorted(NUME_QAM_CABLU.items())


def timp_prindere_s(tp):
	"""How long the core waits for lock, according to symbol rate (lib/dvb/frontend.cpp, calcLockTimeout)."""
	if fel_tp(tp) != FEL_SATELIT:
		return SECUNDE_PRINDERE_TC
	sr = tp.get("symbol_rate", 0) if tp else 0
	if sr > 20000000:
		return 5
	if sr > 10000000:
		return 10
	return 20


def interval_incercare_s(tp):
	return timp_prindere_s(tp) + MARJA_PRINDERE_S


def plafon_din(din, nivel, acum):
	"""Since when the level has been at the driver ceiling (NIVEL_PLAFON), on the monotonic clock; None when the level is below it or
	unknown."""
	try:
		if nivel is None or int(nivel) < NIVEL_PLAFON:
			return None
	except (TypeError, ValueError):
		return None
	return acum if din is None else din


def intrare_prea_puternica(faza, din, acum):
	"""incoming signal may be too strong (or interference): the tuner fails to lock the transponder or has lost
	it, and the level stays at the driver ceiling for at least VARF_S seconds."""
	return faza in ("fara_semnal", "pierdut") and din is not None and acum - din >= VARF_S


def la_suta(valoare):
	"""0..65535 -> 0..100 (like FrontendInfo), None remains None."""
	if valoare is None:
		return None
	try:
		return max(0, min(100, int(valoare) * 100 // 65536))
	except (TypeError, ValueError):
		return None


def _text_sarite(n):
	"""How many satellite transponders are missing from the list, with Romanian phrasing: singular with letters, plural without
	"de" ("20 transpondere")."""
	if n == 1:
		return _("Un transponder al satelitului nu apare aici, fiindcă imaginea nu îl poate acorda încă.")
	return _("%d transpondere ale satelitului nu apar aici, fiindcă imaginea nu le poate acorda încă.") % n


# ---------------------------------------------------------------- tuners, satellites, transponders
def _loc_antena(slot):
	"""(latitude, longitude) of the motorized antenna in simple mode (config.Nims, north and east positive), or None.
	In advanced mode coordinates are on the LNB and we do not use them here. With antenna location unset
	(Components/HdsLocul.py) also None: the horizon cannot be guessed from a neutral copy."""
	try:
		from Components import HdsLocul
		if not HdsLocul.stabilit():
			return None
	except Exception:
		return None
	try:
		from Components.config import config
		n = config.Nims[slot]
		if n.configMode.value != "simple" or n.diseqcMode.value != "positioner":
			return None
		lat, lon = float(n.latitude.float), float(n.longitude.float)
		if n.latitudeOrientation.value == "south":
			lat = -lat
		if n.longitudeOrientation.value == "west":
			lon = -lon
		return lat, lon
	except (AttributeError, IndexError, KeyError, TypeError, ValueError):
		return None


def _sub_orizont(poz, loc):
	if loc is None:
		return False
	from Components.DishMath import elevation, orbitalToDegrees
	return elevation(orbitalToDegrees(poz), loc[0], loc[1]) < 0


def unghi_si_elevatie(poz, loc):
	"""(USALS motor angle in degrees, east positive; elevation in degrees) for the raw orbital position, from the antenna
	location; (None, None) without location. The angle is the one sent by the core (DishMath.motorAngle, like sec.cpp); below the
	horizon the angle is not calculated (None)."""
	if loc is None:
		return None, None
	from Components.DishMath import elevation, motorAngle, orbitalToDegrees
	grade = orbitalToDegrees(poz)
	try:
		el = elevation(grade, loc[0], loc[1])
	except (ValueError, ZeroDivisionError):
		return None, None
	if el < 0:
		return None, el
	try:
		return motorAngle(grade, loc[0], loc[1]), el
	except (ValueError, ZeroDivisionError):
		return None, el


def N_(text):
	"""text marked for translation (xgettext), translated only upon display with _()"""
	return text


# EXIT (TV) or "Stop" (web) with the antenna in motion and no channel to restore: exit goes directly (ANT0712A), and
# this row states what happens to the antenna (until then the question was "Exit?" / "Stop measurement?")
TEXT_OPRITA_DIN_DRUM = N_("Antena s-a oprit din drum; merge unde trebuie la următorul canal de satelit.")


def motiv_departe(poz, loc):
	"""Why the satellite is far for the motor: "sub_orizont", "jos" (below ELEVATIE_MINIMA), "cursa" (motor angle above
	UNGHI_MOTOR_MAXIM) or "" (fine, or antenna location unknown). From ANT0712A the command leaves anyway; the reason remains
	a row of information (text_departe)."""
	unghi, el = unghi_si_elevatie(poz, loc)
	if el is None:
		return ""
	if el < 0:
		return "sub_orizont"
	if unghi is not None and abs(unghi) > UNGHI_MOTOR_MAXIM:
		return "cursa"
	if el < ELEVATIE_MINIMA:
		return "jos"
	return ""


def _grade_text(x):
	return ("%.1f" % x).replace(".", ",") + "°"


def text_departe(sat):
	"""Info line for a distant satellite (sat: an element from tuners()["satellites"]), or "". Before ANT0712A, there was a
	prompt before the command, with the same text followed by a question; the request: "No antenna moves on the receiver
	without a 'Yes'. Move what you want", so the command executes directly, and the reason is stated below the measurement."""
	motiv = sat.get("departe") or ""
	nume = _reguli().nume_satelit(sat["poz"], sat["nume"])
	if motiv == "cursa":
		return _("%s cere motorului unghiul %s, dincolo de cursa obișnuită a motoarelor (cel mult aproximativ %d°): de "
			"obicei motorul nu se mișcă deloc spre el.") % (nume, _grade_text(sat.get("unghi") or 0), int(UNGHI_MOTOR_MAXIM))
	if motiv == "jos":
		return _("%s stă la numai %s deasupra orizontului din locul antenei: semnalul ajunge greu, iar motorul merge până "
			"aproape de capăt.") % (nume, _grade_text(sat.get("elevatie") or 0))
	if motiv == "sub_orizont":
		return _("%s e sub orizont în locul antenei, deci nu se poate recepționa.") % nume
	return ""


def departe_tp(slot, tp):
	"""(reason, info line) for the transponder `tp` satellite on the motor tuner `slot` (ANT0712A: instead of the question),
	or ("", "") when the satellite is good, the antenna position is unknown, or the tp is not a satellite one. Do not discard."""
	try:
		if tp is None or fel_tp(tp) != FEL_SATELIT:
			return "", ""
		loc = _loc_antena(slot)
		if loc is None:
			return "", ""
		poz = int(tp["orbital_position"])
		motiv = motiv_departe(poz, loc)
		if not motiv:
			return "", ""
		unghi, el = unghi_si_elevatie(poz, loc)
		nume = ""
		try:
			for x in _nim().getSatListForNim(slot):
				if int(x[0]) == poz:
					nume = x[1]
					break
		except Exception:
			pass
		sat = {"poz": poz, "nume": nume, "departe": motiv, "unghi": round(unghi, 1) if unghi is not None else None,
			"elevatie": round(el, 1) if el is not None else None}
		return motiv, text_departe(sat)
	except Exception:
		return "", ""


def satelit_din(tuner, poz):
	for s in (tuner or {}).get("sateliti") or []:
		if s["poz"] == poz:
			return s
	return None


def tunere():
	"""Satellite tuners: [{"slot", "name", "s2", "motor", "satellites": [{"pos", "name", "visible", "far", "angle", "elevation"}]}],
	first those with configured satellites. An unset tuner ("nothing") remains in the list, without satellites, so the screen
	says it needs configuration, not that it does not exist. With motor, the list has all satellites (NimManager.getSatListForNim);
	those outside the motor range or too low (GSW2, motiv_departe) go after the good ones, and those below the local
	horizon at the end, marked, because the motor would move to the end in vain."""
	nim = _nim()
	rez = []
	for s in nim.nim_slots:
		if not s.isCompatible("DVB-S"):
			fel = _fel_tuner(s)
			if fel is not None:
				rez.append({"slot": s.slot, "nume": s.friendly_full_description, "fel": fel, "s2": False,
					"motor": False, "sateliti": []})
			continue
		motor = bool(nim.getRotorSatListForNim(s.slot))
		loc = _loc_antena(s.slot) if motor else None
		vazuti, departe, nevazuti = [], [], []
		for x in nim.getSatListForNim(s.slot):
			poz = int(x[0])
			motiv = motiv_departe(poz, loc)
			unghi, el = unghi_si_elevatie(poz, loc)
			sat = {"poz": poz, "nume": x[1], "vizibil": motiv != "sub_orizont", "departe": motiv,
				"unghi": round(unghi, 1) if unghi is not None else None, "elevatie": round(el, 1) if el is not None else None}
			(nevazuti if motiv == "sub_orizont" else departe if motiv else vazuti).append(sat)
		rez.append({"slot": s.slot, "nume": s.friendly_full_description, "fel": FEL_SATELIT,
			"s2": s.isCompatible("DVB-S2"), "ms": _poate_flux(nim, s.slot), "t2mi": suporta_t2mi(s.slot), "motor": motor,
			"sateliti": vazuti + departe + nevazuti})
	return sorted(rez, key=lambda t: not t["sateliti"])


def _poate_flux(nim, slot):
	"""The tuner can select the stream of a multistream transponder (ScanerSatelit.tuner_multistream). Do not discard."""
	try:
		return bool(_reguli().tuner_multistream(nim, slot))
	except Exception:
		return False


def pozitie_implicita(tuner):
	"""The satellite from which the page and screen start when the current program is not on a satellite tuner (IPTV, file,
	nothing playing; GSW2 D): the last position captured with signal (HdsMotorPozitie.pozitieConfirmata),
	then config.misc.lastrotorposition, then the first satellite in the motor range. Never a distant one (53.0°W on .134)."""
	sateliti = (tuner or {}).get("sateliti") or []
	buni = [s["poz"] for s in sateliti if not s.get("departe")]
	candidati = []
	m = sys.modules.get("Components.HdsMotorPozitie")
	f = getattr(m, "pozitieConfirmata", None) if m is not None else None
	if f is not None:
		try:
			candidati.append(int(f(tuner["slot"])))
		except Exception:
			pass
	try:
		from Components.config import config
		candidati.append(int(config.misc.lastrotorposition.value))
	except Exception:
		pass
	for poz in candidati:
		if poz in buni:
			return poz
	if buni:
		return buni[0]
	return sateliti[0]["poz"] if sateliti else None


def _fel_tuner(s):
	"""T, C or None for a non-satellite tuner. isCompatible follows the currently selected type (NimManager sets slot.type
	after Tuner settings); the combined DVB-T2/C tuner ("DVB-C/T" type) is set to what the user indicated is connected to it."""
	t, c = s.isCompatible("DVB-T"), s.isCompatible("DVB-C")
	if t and c:
		try:
			from Components.config import config
			ales = config.Nims[s.slot].hds_fel.value
		except (AttributeError, IndexError, KeyError, TypeError):
			ales = "terestru"
		return FEL_CABLU if ales == "cablu" else FEL_TERESTRU
	if t:
		return FEL_TERESTRU
	if c:
		return FEL_CABLU
	return None


def alimentare_5v(slot):
	"""True / False: 5V power for the terrestrial antenna, as in Tuner settings (the kernel sets it upon tuning); None when
	the tuner lacks the setting."""
	try:
		from Components.config import config
		return bool(config.Nims[slot].terrestrial_5V.value)
	except (AttributeError, IndexError, KeyError, TypeError):
		return None


def _unic(lista):
	vazute, rez = set(), []
	for tp in lista:
		cheie = tuple(sorted(tp.items()))
		if cheie not in vazute:
			vazute.add(cheie)
			rez.append(tp)
	return rez


def frecvente_tc(slot, fel):
	"""Frequencies to choose for a terrestrial or cable tuner: ([{"tp", "text"}], list name). Terrestrial:
	region chosen in Tuner settings (terrestrial.xml); without it, the channel table (VHF III 5-12, UHF 21-69, or 21-48 in
	countries where the 700 MHz band is for mobile telephony, as "Full band"). Cable: provider
	chosen in Tuner settings (cables.xml, when search type is "Provider"); otherwise the first list from the receiver's
	country; otherwise the 8 MHz raster
	from 122 to 858 MHz, with 6900 kSymb/s and Auto modulation."""
	L = _liste()
	nim = _nim()
	try:
		from Components.config import config
		n = config.Nims[slot]
		if fel == FEL_TERESTRU:
			nume = nim.terrestrialsList[n.terrestrial.index][0]
		elif n.cable.scan_type.value == "provider":
			# like NimManager.getTranspondersCable: the provider only matters when selected in "Search type"
			nume = nim.cablesList[n.cable.scan_provider.index][0]
		else:
			nume = ""
	except (AttributeError, IndexError, KeyError, TypeError, ValueError):
		nume = ""
	try:
		toate = L.liste_terestre() if fel == FEL_TERESTRU else L.liste_cablu()
	except Exception as e:
		print("[HdsGasireSemnal] listele de frecvente: %s" % e)
		toate = []
	gasita = next((x for x in toate if nume and x.get("nume") == nume and x.get("transpondere")), None)
	if gasita is None and fel == FEL_CABLU:
		try:
			tara = L.tara_alfa3()
		except Exception:
			tara = None
		gasita = next((x for x in toate if tara and x.get("tara") == tara and x.get("transpondere")), None)
	if gasita is not None:
		lista, nume = list(gasita["transpondere"]), gasita.get("nume", nume)
	elif fel == FEL_TERESTRU:
		# UHF1: without region, same table as "Full band" (UHF9): up to channel 48 in countries where the 700 MHz
		# band is for mobile telephony, otherwise up to 69 (receiver's country, based on menu language)
		tara = L.tara_utilizatorului()
		lista = L.maturare_terestru(True, tara=tara)
		if L.ultimul_canal_uhf(tara) == L.ULTIMUL_CANAL_FARA_700:
			nume = _("canalele terestre (VHF 5-12, UHF 21-48)")
		else:
			nume = _("canalele terestre (VHF 5-12, UHF 21-69)")
	else:
		lista = [L.tp_cablu(f * 1000, SR_CABLU_LISTA_GOALA, L.CAB_MOD_AUTO) for f in L.FRECVENTE_CABLU_MHZ]
		nume = _("frecvențele de cablu 122-858 MHz")
	lista = [copie_tp(tp) for tp in _unic(lista) if fel_tp(tp) == fel]
	return [{"tp": tp, "text": text_transponder(tp)} for tp in lista], nume


def potriveste_tc(tp, lista):
	"""Frequency index from the list that matches the tp (at 1 MHz), or -1; for cable and same rate."""
	if tp is None:
		return -1
	fel = fel_tp(tp)
	unitate = 1000000 if fel == FEL_TERESTRU else 1000
	for i, e in enumerate(lista):
		t = e["tp"]
		if fel_tp(t) != fel or abs(t.get("frequency", 0) - tp.get("frequency", 0)) > unitate:
			continue
		if fel == FEL_CABLU and abs(t.get("symbol_rate", 0) - tp.get("symbol_rate", 0)) > 1000:
			continue
		return i
	return -1


def transponder_din_campuri_tc(valori, fel):
	"""Manually entered frequency: (tp, "") or (None, text for user). Terrestrial: frequency (MHz, with comma or dot),
	bandwidth, system (0 DVB-T, 1 DVB-T2), auto PLP. Cable: frequency (MHz), sr (kSymb/s), mod."""
	L = _liste()
	hz = L.hz_din_mhz(valori.get("frecventa"))
	if fel == FEL_TERESTRU:
		if not hz:
			return None, _("Introdu frecvența în MHz, de exemplu 474.")
		sistem = _int(valori.get("sistem"))
		latime = _int(valori.get("latime"))
		tp = L.tp_terestru(hz, latime if latime is not None else L.TER_BW_8,
			sistem=sistem if sistem in (0, 1) else L.SISTEM_DVBT2)
		motiv = L.motiv_refuz_terestru(tp)
	else:
		sr = _int(valori.get("sr"))
		if not hz or not sr or sr <= 0:
			return None, _("Introdu frecvența (MHz) și rata de simbol (kSymb/s).")
		mod = _int(valori.get("mod"))
		tp = L.tp_cablu(hz // 1000, sr * 1000, mod if mod is not None else L.CAB_MOD_AUTO)
		motiv = L.motiv_refuz_cablu(tp)
	if motiv:
		return None, _("Frecvență pe care tunerul nu o poate acorda: %s") % motiv
	return copie_tp(tp), ""


def transponder_din_serviciu_tc(serviciu, fel, slot):
	"""Frequency of the terrestrial or cable channel running on this tuner, read before it was stopped, or None
	(keys: frontend.cpp, PutTerrestrialDataToDict / PutCableDataToDict)."""
	if serviciu is None:
		return None
	info = serviciu.frontendInfo()
	if info is None:
		return None
	d = info.getTransponderData(True)
	if not d or d.get("tuner_type") != ("DVB-T" if fel == FEL_TERESTRU else "DVB-C"):
		return None
	try:
		fe = info.getFrontendData() or {}
	except Exception:
		fe = {}
	if fe.get("tuner_number") not in (None, slot):
		return None
	L = _liste()
	if fel == FEL_TERESTRU:
		sistem = d.get("system")
		plp = d.get("plp_id")
		tp = L.tp_terestru(d.get("frequency", 0), d.get("bandwidth", L.TER_BW_AUTO),
			d.get("constellation", L.TER_MOD_AUTO), sistem=sistem if sistem in (0, 1) else None,
			plp=plp if sistem == L.SISTEM_DVBT2 and isinstance(plp, int) and 0 <= plp <= 255 else None)
		if tp["bandwidth"] not in L.TER_BENZI:
			tp["bandwidth"] = L.TER_BW_AUTO
		if tp["modulation"] not in L.TER_MODULATII:
			tp["modulation"] = L.TER_MOD_AUTO
		motiv = L.motiv_refuz_terestru(tp)
	else:
		tp = L.tp_cablu(d.get("frequency", 0), d.get("symbol_rate", 0), d.get("modulation", L.CAB_MOD_AUTO))
		if tp["modulation"] not in L.CAB_MODULATII:
			tp["modulation"] = L.CAB_MOD_AUTO
		motiv = L.motiv_refuz_cablu(tp)
	return None if motiv else copie_tp(tp)


def text_satelit(sat):
	"""Satellite name with the position written as in the scanner and as in the "Antenna:" line: "13.0E Hot Bird 13F/13G"
	from satellites.xml becomes "13.0°E Hot Bird 13F/13G" (ScanerSatelit.nume_satelit)."""
	nume = _reguli().nume_satelit(sat["poz"], sat["nume"])
	if not sat.get("vizibil", True):
		return "%s (%s)" % (nume, _("sub orizont"))
	if sat.get("departe") == "cursa":
		return "%s (%s)" % (nume, _("în afara cursei motorului"))
	if sat.get("departe") == "jos":
		return "%s (%s)" % (nume, _("prea jos pe cer"))
	return nume


def transpondere(poz, s2=True, multistream=True):
	"""Transponders of the satellite that the tuner can tune: ([{"tp", "tsid", "onid"}], câte_sarite). "tp"
	has the 10 kernel fields and, for a multistream transponder, the stream (copie_tp); tsid/onid (-1 = unknown)
	come from satellites.xml and stay separate, so they do not end up on the kernel structure. multistream=False
	(tuner cannot choose the stream): those requiring a multistream tuner are skipped (ScanerSatelit)."""
	r = _reguli()
	lista_xml = _nim().getTransponders(poz) or []
	rez, nr_sarite = [], 0
	for x in lista_xml:
		# Keep the link to the XML row, including when the same carrier has different PID/PLP and different IDs.
		bune, sarite = r.transpondere_satelit(poz, [x], multistream)
		nr_sarite += len(sarite)
		for tp in bune:
			if len(x) > 16 and x[15] >= 0:
				tp.update(t2mi_plp_id=x[15], t2mi_pid=x[16])
			if (tp["system"] == SISTEM_DVB_S2 and not s2) or refuz_t2mi(tp):
				nr_sarite += 1
				continue
			tsid, onid = (x[10], x[11]) if len(x) > 11 else (-1, -1)
			rez.append({"tp": copie_tp(tp), "tsid": tsid, "onid": onid})
	return rez, nr_sarite


def potriveste(tp, lista):
	"""Index of the transponder in the list that is the same as the tp (same polarization, frequency within ±2 MHz, rate
	within ±1%, same stream for multistream), the closest one, or -1. lamedb and satellites.xml may differ by a few kHz; streams
	of the same carrier are different transponders (different TSID, different channels)."""
	gasit, dif_min = -1, None
	flux = cheie_flux(tp)
	for i, e in enumerate(lista):
		t = e["tp"]
		if t["polarisation"] != tp["polarisation"]:
			continue
		if cheie_flux(t) != flux or cheie_t2mi(t) != cheie_t2mi(tp):
			continue
		dif = abs(t["frequency"] - tp["frequency"])
		if dif > TOLERANTA_FRECVENTA_KHZ:
			continue
		if abs(t["symbol_rate"] - tp["symbol_rate"]) > max(1000, t["symbol_rate"] // 100):
			continue
		if dif_min is None or dif < dif_min:
			gasit, dif_min = i, dif
	return gasit


def _int(v):
	try:
		return int(v)
	except (TypeError, ValueError):
		return None


def _flux_din_campuri(multistream, is_id, pls_mod, pls_cod):
	"""Manually entered stream ({"is_id", "pls_mode", "pls_code"} or {}, with error text): "multistream" on Yes,
	"is_id" empty = only PLS code. Same rules and texts as for search with manually entered data
	(ScanerSatelit.transponder_manual)."""
	r = _reguli()
	if not r._da(multistream):
		return {}, ""
	text_isi = str(is_id if is_id is not None else "").strip()
	isi = _intreg(text_isi, -2) if text_isi else -1
	if not -1 <= isi <= r.ISI_MAX:
		return {}, _("Fluxul (ISI) e un număr între 0 și %d. Lasă-l gol dacă știi numai codul PLS.") % r.ISI_MAX
	mod = _intreg(pls_mod, 1)
	if mod not in (0, 1, 2):
		mod = 1
	cod = _intreg(pls_cod, 0)
	if not 0 <= cod <= r.PLS_COD_MAX:
		return {}, _("Codul PLS e un număr între 0 și %d.") % r.PLS_COD_MAX
	return flux_tp({"is_id": isi, "pls_mode": mod, "pls_code": cod}), ""


def transponder_din_campuri(valori, poz, s2=True, multistream=True):
	"""Manually entered transponder, EXACTLY as entered: (tp, "") or (None, text for user). values:
	frequency (MHz), sr (kSymb/s), pol, system, fec, mod, rolloff, pilot; for a multistream transponder and
	multistream (Yes/No), is_id, pls_mod, pls_cod. Nothing is replaced from satellites.xml (revision, point 5): what
	is tuned is what the fields show."""
	r = _reguli()
	frecventa, sr = _int(valori.get("frecventa")), _int(valori.get("sr"))
	if not frecventa or not sr or frecventa <= 0 or sr <= 0:
		return None, _("Introdu frecvența (MHz) și rata de simbol (kSymb/s) ale transponderului.")
	sistem = _int(valori.get("sistem"))
	if sistem == SISTEM_DVB_S2 and not s2:
		return None, _("Tunerul nu are DVB-S2. Alege un transponder DVB-S.")
	pol, fec = _int(valori.get("pol")), _int(valori.get("fec"))
	tp = {"frequency": frecventa * 1000, "symbol_rate": sr * 1000, "polarisation": pol, "fec": fec,
		"inversion": 2, "orbital_position": _int(poz), "system": sistem, "modulation": 1, "rolloff": 0, "pilot": 2}
	if sistem == SISTEM_DVB_S:
		if fec not in r.FEC_DVBS:
			return None, _("Transponder pe care imaginea nu îl poate acorda: %s") % _("FEC pe care nucleul nu îl are")
	elif sistem == SISTEM_DVB_S2:
		tp["modulation"] = _int(valori.get("mod"))
		tp["rolloff"] = _int(valori.get("rolloff"))
		tp["pilot"] = _int(valori.get("pilot"))
		if tp["rolloff"] not in r.ROLLOFF_VALIDE:
			return None, _("Transponder pe care imaginea nu îl poate acorda: %s") % _("roll-off pe care nucleul nu îl are")
		if tp["pilot"] not in (0, 1, 2):
			return None, _("Transponder pe care imaginea nu îl poate acorda: %s") % _("pilot necunoscut")
	if tp["orbital_position"] is None:
		return None, _("Transponder pe care imaginea nu îl poate acorda: %s") % _("satelit necunoscut")
	ms, eroare = _flux_din_campuri(valori.get("multistream"), valori.get("is_id"), valori.get("pls_mod"),
		valori.get("pls_cod"))
	if eroare:
		return None, eroare
	if ms:
		if not multistream and r.cere_tuner_multistream(ms):
			return None, _("Transponder pe care imaginea nu îl poate acorda: %s") % _(
				"multistream, iar tunerul nu poate alege fluxul")
		tp.update(ms)
	if valori.get("t2mi") is not None:
		if r._da(valori.get("t2mi")):
			plp, pid = _int(valori.get("t2mi_plp")), _int(valori.get("t2mi_pid"))
			if (sistem != SISTEM_DVB_S2 or plp is None or pid is None
					or not 0 <= plp <= 255 or not 32 <= pid <= 8190):
				return None, _("T2-MI cere DVB-S2, un PLP între 0 și 255 și un PID între 32 și 8190.")
			tp.update(t2mi_plp_id=plp, t2mi_pid=pid)
		else:
			pid = _intreg(valori.get("t2mi_pid"), 4096)
			# Without an active option, the default structure values maintain the standard ten-field tuning.
			if pid != 4096:
				tp.update(t2mi_plp_id=-1, t2mi_pid=pid)
	motiv = r.motiv_refuz(tp)
	if motiv:
		return None, _("Transponder pe care imaginea nu îl poate acorda: %s") % motiv
	return tp, ""


def transponder_din_serviciu(serviciu, pozitii):
	"""Transponder of the running channel, read BEFORE it was stopped, or None. Only a satellite channel from
	one of the tuner's satellites (keys: lib/dvb/frontend.cpp, PutSatelliteDataToDict; "polarization" with z,
	rolloff and pilot only for DVB-S2)."""
	if serviciu is None:
		return None
	info = serviciu.frontendInfo()
	if info is None:
		return None
	d = info.getTransponderData(True)
	if not d or d.get("tuner_type") != "DVB-S":
		return None
	tp = {"frequency": d.get("frequency", 0), "symbol_rate": d.get("symbol_rate", 0),
		"polarisation": d.get("polarization", -1), "fec": d.get("fec_inner", 0), "inversion": d.get("inversion", 2),
		"orbital_position": d.get("orbital_position"), "system": d.get("system", SISTEM_DVB_S),
		"modulation": d.get("modulation", 1), "rolloff": d.get("rolloff", 0), "pilot": d.get("pilot", 2)}
	if tp["orbital_position"] not in pozitii:
		return None
	if tp["inversion"] not in (0, 1, 2):
		tp["inversion"] = 2
	if tp["system"] == SISTEM_DVB_S:
		tp["rolloff"], tp["pilot"] = 0, 2
	# channel stream (frontend.cpp, PutSatelliteDataToDict: is_id, pls_mode, pls_code), so the tuning picks the same stream
	tp.update(flux_tp(d))
	if cheie_t2mi(d) is not None:
		tp.update(t2mi_tp(d))
	if _reguli().motiv_refuz(tp):
		return None
	return tp


# ---------------------------------------------------------------- current program (GSW2)
def _date_transponder(serviciu):
	"""getTransponderData(True) of the running service, or None (read before it was stopped)."""
	try:
		info = serviciu.frontendInfo() if serviciu is not None else None
		return dict(info.getTransponderData(True) or {}) if info is not None else None
	except Exception:
		return None


class _InfoOprit(object):
	"""frontendInfo() for the program stopped by measurement: transponder read before stopping (or from the channel
	list), without a known tuner."""

	def __init__(self, date):
		self.date = dict(date or {})

	def getTransponderData(self, original):
		return dict(self.date)

	def getFrontendData(self):
		return {}


class _ServiciuOprit(object):
	def __init__(self, date):
		self._info = _InfoOprit(date)

	def frontendInfo(self):
		return self._info


def _date_din_lista(ref):
	"""Transponder of a program by its reference, from the channel list (when not read before stopping)."""
	try:
		from enigma import eServiceCenter, iServiceInformation
		info = eServiceCenter.getInstance().info(ref)
		return info.getInfoObject(ref, iServiceInformation.sTransponderData) if info is not None else None
	except Exception:
		return None


def program_acum(lista_tunere=None, oprit=None, date_oprit=None):
	"""Current program and its transponder: {"slot", "tp", "ref", "merge", "slot_serviciu"} or None.
	merge=True: the program is running, so the signal is read from its frontend; merge=False: measurement stopped
	it (stopped = its reference, date_oprit = transponder read before stopping). The program's tuner (tuner_number)
	is tried first, as on receivers with multiple slots on the same cable (FBC)."""
	nav = _nav()
	serviciu = nav.getCurrentService() if nav is not None else None
	ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
	merge = serviciu is not None
	if serviciu is None:
		if oprit is None:
			return None
		date = date_oprit or _date_din_lista(oprit)
		if not date:
			return None
		serviciu, ref = _ServiciuOprit(date), oprit
	slot_serviciu = None
	try:
		slot_serviciu = (serviciu.frontendInfo().getFrontendData() or {}).get("tuner_number")
	except Exception:
		pass
	lista = lista_tunere if lista_tunere is not None else tunere()
	for t in sorted(lista, key=lambda x: x["slot"] != slot_serviciu):
		try:
			if t.get("fel", FEL_SATELIT) != FEL_SATELIT:
				tp = transponder_din_serviciu_tc(serviciu, t["fel"], t["slot"])
			else:
				tp = transponder_din_serviciu(serviciu, [s["poz"] for s in t["sateliti"]])
		except Exception as e:
			print("[HdsGasireSemnal] transponderul programului: %r" % (e,))
			tp = None
		if tp is not None:
			return {"slot": t["slot"], "tp": tp, "ref": ref, "merge": merge, "slot_serviciu": slot_serviciu}
	return None


def acelasi_transponder(a, b):
	"""True when a and b are the same transponder (satellite: same position, polarization, frequency at ±2 MHz, rate at ±1
	%; terrestrial and cable: potriveste_tc)."""
	if not a or not b or fel_tp(a) != fel_tp(b):
		return False
	if fel_tp(a) == FEL_SATELIT:
		return a.get("orbital_position") == b.get("orbital_position") and potriveste(a, [{"tp": b}]) == 0
	return potriveste_tc(a, [{"tp": b}]) == 0


def stare_program():
	"""getFrontendStatus of the running program (kernel dictionary, like in the info bar), or None if no program on
	the tuner. For a service, the function has no argument (servicedvb.cpp); the old form, with the dictionary to
	fill, remains for old images."""
	nav = _nav()
	serviciu = nav.getCurrentService() if nav is not None else None
	info = serviciu.frontendInfo() if serviciu is not None else None
	if info is None:
		return None
	try:
		d = info.getFrontendStatus()
	except TypeError:
		d = {}
		info.getFrontendStatus(d)
	return dict(d or {})


def _program_blocat():
	try:
		from Components.HdsMotorTuner import semnalConfirmat
		return semnalConfirmat(stare_program() or {})
	except Exception:
		return False


def demux_program():
	"""Demux of the running program (getStreamingData), for channels on the transponder in mode A, or -1."""
	try:
		s = _nav().getCurrentService()
		date = s.stream().getStreamingData() if s is not None and s.stream() is not None else None
		d = (date or {}).get("demux", -1)
		return int(d) if d is not None else -1
	except Exception:
		return -1


PROBE_LNB = {"13-0": (13, False), "13-1": (13, True), "18-0": (18, False), "18-1": (18, True)}


def text_proba_lnb(key):
	if not key:
		return _("Automat")
	volts, tone = PROBE_LNB[key]
	return (_("%d V cu 22 kHz") if tone else _("%d V fără 22 kHz")) % volts


def probe_lnb():
	return [(key, text_proba_lnb(key)) for key in ("", *PROBE_LNB)]


def acordeaza(frontend, tp, proba_lnb=""):
	"""Tune a raw frontend through SEC. Probe commands belong to this request only."""
	if fel_tp(tp) != FEL_SATELIT:
		return acordeaza_tc(frontend, tp)
	from enigma import eDVBFrontendParametersSatellite, eDVBFrontendParameters
	parm = _reguli().in_parametri(eDVBFrontendParametersSatellite, copie_tp(tp))
	fp = eDVBFrontendParameters()
	fp.setDVBS(parm, tp.get("no_rotor_command_on_tune") is True)
	if proba_lnb:
		if proba_lnb not in PROBE_LNB or not hasattr(fp, "setLnbProbe") or fp.setLnbProbe(*PROBE_LNB[proba_lnb]):
			return -1
	cod = frontend.tune(fp)
	return 0 if cod is None else int(cod)


def acordeaza_tc(frontend, tp):
	"""Terrestrial (setDVBT) or cable (setDVBC) tuning on the raw channel, with the structure created by
	HdsListeCabluTerestru.in_parametri. For terrestrial, tp always has the system (Measurement chooses it when the list doesn't
	state it); PLP without a value remains the structure's default (No_PLP_Id)."""
	from enigma import eDVBFrontendParameters
	L = _liste()
	t = copie_tp(tp)
	fp = eDVBFrontendParameters()
	if fel_tp(tp) == FEL_TERESTRU:
		from enigma import eDVBFrontendParametersTerrestrial
		if t.get("system") not in (L.SISTEM_DVBT, L.SISTEM_DVBT2):
			t["system"] = L.SISTEM_DVBT2
		if t["system"] != L.SISTEM_DVBT2:
			t["plp_id"] = None
		parm, _nepuse = L.in_parametri(eDVBFrontendParametersTerrestrial, t)
		fp.setDVBT(parm)
	else:
		from enigma import eDVBFrontendParametersCable
		parm, _nepuse = L.in_parametri(eDVBFrontendParametersCable, t)
		fp.setDVBC(parm)
	cod = frontend.tune(fp)
	return 0 if cod is None else int(cod)


# ---------------------------------------------------------------- channels on transponder (TRL6)
class TabelCanale(object):
	"""Sections of a table (PAT or current SDT) from a transport: same extension, same version, current_next
	1; a new version starts over. intreg() = all section numbers up to last_section_number."""

	def __init__(self, tid):
		self.tid = tid
		self.cheie = None
		self.ultima = None
		self.sectiuni = {}

	def primeste(self, date):
		from Components.HdsAnalizaFlux import antet, sectiune
		s = sectiune(date)
		if s is None or s[0] != self.tid or len(s) < 12 or not s[5] & 1:
			return
		_tid, ext, ver, nr, ultima = antet(s)
		onid = ((s[8] << 8) | s[9]) if self.tid == TID_SDT and len(s) >= 15 else None
		if nr > ultima:
			return
		if (ext, ver, ultima, onid) != self.cheie:
			self.cheie, self.ultima, self.sectiuni = (ext, ver, ultima, onid), ultima, {}
		self.sectiuni[nr] = s

	def intreg(self):
		return self.ultima is not None and all(k in self.sectiuni for k in range(self.ultima + 1))

	def lista(self):
		return [self.sectiuni[k] for k in sorted(self.sectiuni)]


def servicii_sdt(sectiuni):
	"""Current SDT sections -> {sid: {"name", "provider", "type", "encrypted"}}. "encrypted" is free_CA_mode from the
	service loop (1 = at least one component is encrypted)."""
	from Components.HdsAnalizaFlux import descriptori, sectiune, text_dvb
	rez = {}
	for date in sectiuni or []:
		s = sectiune(date)
		if s is None or s[0] != TID_SDT or len(s) < 15:
			continue
		i, sfarsit = 11, len(s) - 4
		for _pas in range(len(s)):
			if i + 5 > sfarsit:
				break
			sid = (s[i] << 8) | s[i + 1]
			n = ((s[i + 3] & 0x0F) << 8) | s[i + 4]
			rec = {"nume": u"", "furnizor": u"", "tip": None, "codat": bool(s[i + 3] & 0x10)}
			for tag, c in descriptori(s, i + 5, min(i + 5 + n, sfarsit)):
				if tag == 0x48 and len(c) >= 2:
					rec["tip"] = c[0]
					np = c[1]
					rec["furnizor"] = text_dvb(c[2:2 + np], 60)
					j = 2 + np
					if j < len(c):
						rec["nume"] = text_dvb(c[j + 1:j + 1 + c[j]], 60)
			rez[sid] = rec
			i += 5 + n
	return rez


def programe_pat(sectiuni):
	"""PAT sections -> (tsid, [program_number]) without program 0 (NIT); (None, []) without PAT."""
	from Components.HdsAnalizaFlux import citeste_pat
	tsid, programe = None, set()
	for date in sectiuni or []:
		d = citeste_pat(date)
		if d is None:
			continue
		tsid = d["tsid"]
		programe.update(d["programe"])
	return tsid, sorted(programe)


def fel_serviciu(tip):
	if tip in TIPURI_TV:
		return "tv"
	if tip in TIPURI_RADIO:
		return "radio"
	return "date" if tip is not None else ""


def lista_canale(programe, servicii, are_sdt):
	"""List rows: services from PAT (what is actually broadcast) and those from current SDT, once each. With SDT, by
	name (no name at the end); without SDT only numbers from PAT, encryption unknown (None)."""
	rez = []
	for sid in sorted(set(programe or []) | set(servicii or {})):
		s = (servicii or {}).get(sid) or {}
		rez.append({"sid": sid, "nume": s.get("nume") or u"", "furnizor": s.get("furnizor") or u"",
			"fel": fel_serviciu(s.get("tip")), "codat": s.get("codat") if are_sdt and s else None,
			"in_pat": sid in (programe or [])})
	rez.sort(key=lambda r: (not r["nume"], r["nume"].lower(), r["sid"]))
	return rez


def rezultat_canale(pat, sdt):
	"""The two merged tables (TabelCanale) -> {"channels", "tsid", "onid", "pat", "sdt", "sdt_intreg"}."""
	tsid, programe = programe_pat(pat.lista())
	are_sdt = bool(sdt.sectiuni)
	cheie = sdt.cheie or (None, None, None, None)
	return {"canale": lista_canale(programe, servicii_sdt(sdt.lista()), are_sdt),
		"tsid": tsid if tsid is not None else cheie[0], "onid": cheie[3], "pat": bool(pat.sectiuni), "sdt": are_sdt,
		"sdt_intreg": sdt.intreg()}


def text_canal(c):
	"""A list row: name (or service number), type, and encryption."""
	nume = c["nume"] or (_("Serviciul %d") % c["sid"])
	semne = []
	if c["fel"] == "tv":
		semne.append(_("TV"))
	elif c["fel"] == "radio":
		semne.append(_("radio"))
	elif c["fel"] == "date":
		semne.append(_("date"))
	if c["codat"] is True:
		semne.append(_("codat"))
	elif c["codat"] is False:
		semne.append(_("liber"))
	return "%s (%s)" % (nume, ", ".join(semne)) if semne else nume


def text_canale(stare):
	"""Text of the "Channels here" window on the TV, from Masurare.stare(): reading status, then the list."""
	cs = stare.get("canale_stare") or ""
	if cs == "se_citeste":
		return _("Se citesc canalele de pe transponder...")
	if cs == "necitit":
		return stare.get("canale_mesaj") or _("Canalele nu s-au putut citi.")
	if cs != "citit":
		return _("Canalele se citesc după ce semnalul e recepționat.")
	randuri = [stare.get("canale_rezumat") or ""]
	randuri += [text_canal(c) for c in stare.get("canale") or []]
	randuri.append("")
	randuri.append(_("Nimic nu s-a salvat în lista de canale. Ca să le adaugi, apasă verde (Caută canale)."))
	return "\n".join(randuri)


def rezumat_canale(rez):
	canale = rez.get("canale") or []
	if not canale:
		return _("Transponderul nu anunță niciun canal.")
	if not rez.get("sdt"):
		return _("Servicii pe transponder: %d. Numele lipsesc: transponderul nu trimite tabelul SDT, se văd numai "
			"numerele din PAT.") % len(canale)
	codate = len([c for c in canale if c["codat"] is True])
	return _("Canale pe transponder: %d (libere: %d, codate: %d).") % (len(canale), len(canale) - codate, codate)


def anunta_motorul(text):
	"""Motor trace (lib/dvb/hdsurmamotor.cpp, hds-motor.log): before a measurement tune, which may move the antenna via
	USALS, the kernel finds out who is requesting it ("screen: finding signal", "web: finding signal"); same function as
	for motor commands (Components/HdsMotorTuner.anuntaCererea). Without it (PC, old image): nothing."""
	try:
		from Components import HdsMotorTuner
		return HdsMotorTuner.anuntaCererea(text)
	except Exception:
		return False


def urmatoarea_inregistrare():
	"""START time of the nearest scheduled recording (seconds, like time()), or None. Only
	pending or prepared timers, not "switch only" and not disabled ones. Do not use getNextRecordingTime():
	it returns -1 without timers and the END of a running recording (revision, point 6)."""
	try:
		lista = _nav().RecordTimer.timer_list
	except AttributeError:
		return None
	cel_mai_devreme = None
	for t in lista:
		if getattr(t, "justplay", False) or getattr(t, "disabled", False):
			continue
		if getattr(t, "state", None) not in (TIMER_ASTEPTARE, TIMER_PREGATIT):
			continue
		if cel_mai_devreme is None or t.begin < cel_mai_devreme:
			cel_mai_devreme = t.begin
	return cel_mai_devreme


def _inregistrare_pe_tuner(slot):
	"""True if a running recording uses the tuner (or it's unknown which tuner it's on)."""
	try:
		inregistrari = _nav().getRecordings() or []
	except AttributeError:
		return False
	for rec in inregistrari:
		info = rec.frontendInfo()
		date = info.getFrontendData() if info is not None else None
		if not date or date.get("tuner_number") in (None, slot):
			return True
	return False


def _adrese_transmisie():
	"""Addresses of devices currently receiving a channel through the receiver (network transmission, port 8001): sessions
	of the image's local server (Hds/DabT2/server8001.py), otherwise the enigma2 streamserver list. None if it cannot be
	determined; [] if there is no transmission. A local address (127.0.0.1, ::1) is the receiver itself (the /tv page in the
	web panel goes through it)."""
	adrese = None
	try:
		from Hds.DabT2 import server8001
		server = server8001.obtine()
	except Exception:
		server = None
	if server is not None:
		adrese = []
		for ses in list(getattr(server, "sesiuni", None) or []):
			if getattr(ses, "eroare", None):
				continue
			a = getattr(ses, "adresa", None)
			adrese.append(str(a[0] if isinstance(a, (list, tuple)) and a else a or ""))
	if not adrese:
		try:
			from enigma import eStreamServer
			lista = eStreamServer.getInstance().getConnectedClients()
		except Exception:
			lista = None
		if isinstance(lista, (list, tuple)):
			adrese = (adrese or []) + [str(c[0]) if isinstance(c, (list, tuple)) and c else "" for c in lista]
	return adrese


def _local(adresa):
	a = (adresa or "").lower()
	if a.startswith("::ffff:"):
		a = a[7:]
	return a in ("", "::1", "localhost") or a.startswith("127.")


def mesaj_tuner_ocupat(adrese):
	"""Text below the list when the tuner is held by a network transmission: why and what you can do. "" without transmission
	(then the usual text remains, with the transmission or extension)."""
	if not adrese:
		return ""
	afara = []
	for a in adrese:
		a = a[7:] if a.lower().startswith("::ffff:") else a
		if not _local(a) and a not in afara:
			afara.append(a)
	text = _("Un canal se trimite acum în rețea (spre un telefon, un calculator sau pagina /tv a panoului web) și ține "
		"tunerul. Oprește redarea acolo, apoi apasă galben.")
	if afara:
		text += " " + _("Primește canalul: %s.") % ", ".join(afara[:3])
	return text


def _ora(t):
	return time.strftime("%H:%M", time.localtime(t))


# ---------------------------------------------------------------- taking the tuner
def nucleu_cazut(cale="/proc/sys/kernel/tainted"):
	"""Bit D signals an Oops/BUG in the current boot; P/O/W does not mean a crash.
	Read only the kernel counter, without ioctl, log, or driver nodes. After an
	Oops, allocation synchronized with the driver may wait indefinitely for a mutex.
	"""
	try:
		with open(cale, "r") as f:
			return bool(int(f.read(32).strip()) & 128)
	except (IOError, OSError, ValueError):
		return False


def text_nucleu_cazut():
	return _("Nucleul receptorului a raportat o eroare internă. Am oprit măsurarea pentru a evita blocarea interfeței. "
		"După terminarea înregistrărilor, repornește receptorul complet din meniu, apoi revino aici.")


class LuareTuner(object):
	"""A satellite tuner taken for direct tuning (raw channel), with stopping and restoring the channel.

	Order from Components/TuneTest.py:51-59: tried first; the channel is stopped ONLY if the allocation is
	refused (a cable or network channel is not blacked out in vain); then retried at 150 ms, at most 3 s. A
	recording is never stopped. The stopped channel is remembered only once (not overwritten after
	scanner) and restored upon release. If someone requested another channel in the meantime (from web or
	remote), that one starts, not the old one.

	Used by Measurement (here) and the motor screen."""

	def __init__(self, nume, la_cedare=None):
		self.nume = nume              # read by the HdsComun coordinator
		self.la_cedare = la_cedare
		self.slot = -1
		self.canal = None
		self.frontend = None
		self.oldref = None
		self.date_oprit = None        # GSW2: transponder of the stopped channel, read before stopping
		self.blocat_oprit = False     # GSW2: the stopped channel had signal when I stopped it (mode A starts it back up)
		self.am_oprit_canalul = False
		self._la_gata = None
		self._termen = 0.0
		self._sesiune = None
		self._ceas = None
		self._cerere = 0
		self._coordonator_luat = None
		self._generatie_oprire = None

	def are_tuner(self):
		return self.frontend is not None

	def asteapta(self):
		return self._la_gata is not None

	def _timer(self):
		if self._ceas is None:
			from enigma import eTimer
			self._ceas = eTimer()
			self._ceas.callback.append(self._reincearca)
		return self._ceas

	def ia(self, slot, la_gata, sesiune=None):
		"""Request the tuner. la_gata(True, "") or la_gata(False, "busy" | "recording"); on the spot or from eTimer."""
		if self._refuza_nucleu(la_gata):
			return
		if self.frontend is not None and self.slot == slot:
			la_gata(True, "")
			return
		if self.frontend is not None:
			self._da_drumul()
		self._anuleaza_asteptarea()
		self.slot, self._la_gata, self._sesiune = slot, la_gata, sesiune
		coord = _coordonator()
		if coord is not None:
			self._coordonator_luat = coord
			coord.cere_tuner(self)      # DAB+ / T2-MI yields now, synchronously
		if self._incearca():
			return
		if self._refuza_nucleu(self._la_gata):
			return
		if _inregistrare_pe_tuner(slot) or (sesiune is not None and getattr(sesiune, "pipshown", False)):
			motiv = "inregistrare" if _inregistrare_pe_tuner(slot) else "ocupat"
			self.elibereaza()
			la_gata(False, motiv)
			return
		try:
			self._opreste_canalul()
		except Exception as e:
			print("[HdsGasireSemnal] oprirea canalului a esuat: %r" % (e,))
			self.elibereaza()
			la_gata(False, "ocupat")
			return
		self._termen = time.monotonic() + ALOCARE_MAXIM_S
		self._timer().start(PAS_ALOCARE_MS, True)

	def _incearca(self):
		cerere = self._cerere
		if self._la_gata is None:
			return True
		from enigma import eDVBResourceManager
		canal = eDVBResourceManager.getInstance().allocateRawChannel(self.slot)
		if cerere != self._cerere:
			return True
		if canal is None:
			return False
		frontend = canal.getFrontend()
		if cerere != self._cerere:
			return True
		if frontend is None:
			return False
		self.canal, self.frontend = canal, frontend
		# The callback can close immediately: even our stack no longer holds the raw reservation upon restoration.
		frontend = None
		canal = None
		la_gata, self._la_gata = self._la_gata, None
		if la_gata is not None:
			la_gata(True, "")
		return True

	def _reincearca(self):
		if self._la_gata is None:
			return
		if self._refuza_nucleu(self._la_gata):
			return
		if self._incearca():
			return
		if time.monotonic() < self._termen:
			self._timer().start(PAS_ALOCARE_MS, True)
			return
		# still refused: the channel starts back up immediately, it doesn't remain stopped in vain
		motiv = "inregistrare" if _inregistrare_pe_tuner(self.slot) else "ocupat"
		la_gata, self._la_gata = self._la_gata, None
		self._elibereaza_la_coordonator()
		self.pune_canalul_la_loc()
		la_gata(False, motiv)

	def _refuza_nucleu(self, la_gata):
		if not nucleu_cazut():
			return False
		astepta = self._la_gata is not None
		self._la_gata = None
		if self._ceas is not None:
			self._ceas.stop()
		if astepta:
			self._elibereaza_la_coordonator()
		print("[HdsGasireSemnal] nucleul a raportat Oops/BUG; nu realoc tunerul")
		la_gata(False, "nucleu")
		return True

	def _opreste_canalul(self):
		nav = _nav()
		if not self.am_oprit_canalul:
			# the channel to be restored is remembered only at the FIRST stop: after the scanner (which starts a channel
			# by itself upon exit) what is running then is stopped, but at the end the original channel starts
			self.oldref = nav.getCurrentlyPlayingServiceReference()
			# GSW2: its transponder, read before stopping ("Current channel transponder" button)
			self.date_oprit = _date_transponder(nav.getCurrentService())
			self.blocat_oprit = _program_blocat()
			self.am_oprit_canalul = True
		try:
			nav.stopService()
		finally:
			self._generatie_oprire = getattr(nav, "hdsGeneratieZap", None)

	def _cererea_de_revenire(self, nav):
		acum = nav.getCurrentlyPlayingServiceReference()
		zap_nou = (self._generatie_oprire is not None and
			getattr(nav, "hdsGeneratieZap", None) != self._generatie_oprire)
		if acum is None and zap_nou:
			# After the player's refusal, Navigation can only delete the current reference.
			acum = getattr(nav, "originalPlayingServiceReference", None)
		return acum, zap_nou

	def pune_canalul_la_loc(self):
		if not self.am_oprit_canalul:
			return
		if nucleu_cazut():
			# Restarting the program would enter the driver that reported the Oops again.
			return
		nav = _nav()
		acum, zap_nou = self._cererea_de_revenire(nav)
		vechi = self.oldref
		self.am_oprit_canalul, self.oldref = False, None
		standby = _ecran_standby()
		if standby is not None:
			ref = acum if acum is not None else getattr(standby, "prev_running_service", None)
			if ref is None:
				ref = vechi
			if ref is not None:
				standby.prev_running_service = ref
			return
		if acum is not None:
			# after our stop the reference is None; if it's gone, another channel was requested in the meantime, which
			# couldn't tune while we held the tuner: that one starts again, not the old one (revision, point 9)
			nav.playService(acum, forceRestart=True)
		elif vechi is not None and not zap_nou:
			nav.playService(vechi)

	def uita_canalul(self):
		"""The channel stopped by us does not start from here: someone else starts it (Standby screen, upon wake-up).
		Returns its reference, or None."""
		vechi = self.oldref if self.am_oprit_canalul else None
		if self.am_oprit_canalul:
			acum, zap_nou = self._cererea_de_revenire(_nav())
			if zap_nou:
				standby = _ecran_standby()
				vechi = acum if acum is not None else (getattr(standby, "prev_running_service", None) or vechi
					if standby is not None else None)
		self.am_oprit_canalul, self.oldref = False, None
		return vechi

	def preia_canalul_cerut(self):
		"""The channel requested in the meantime (zap from web or remote), which couldn't tune while we hold the tuner,
		is stopped now and becomes the one restored upon release (or passed on by uita_canalul), instead of the one stopped
		by us. Only with the tuner in hand. Returns its reference, or None."""
		if self.frontend is None:
			return None
		acum = _nav().getCurrentlyPlayingServiceReference()
		if acum is None:
			return None
		self.oldref, self.am_oprit_canalul = acum, True
		self.date_oprit = _date_transponder(_nav().getCurrentService())
		self.blocat_oprit = _program_blocat()
		try:
			_nav().stopService()
		finally:
			self._generatie_oprire = getattr(_nav(), "hdsGeneratieZap", None)
		return acum

	def _elibereaza_la_coordonator(self):
		coord, self._coordonator_luat = self._coordonator_luat, None
		if coord is not None:
			try:
				coord.elibereaza_tuner(self)
			except Exception as e:
				print("[HdsGasireSemnal] restituirea la coordonator a esuat: %r" % (e,))

	def _anuleaza_asteptarea(self):
		self._cerere += 1
		self._la_gata = None
		if self._ceas is not None:
			try:
				self._ceas.stop()
			except Exception as e:
				print("[HdsGasireSemnal] oprirea reincercarii a esuat: %r" % (e,))

	def _da_drumul(self):
		# the raw channel is left: the frontend closes itself after 3 s if no one takes it (lib/dvb/dvb.h, dec_use)
		self.frontend = None
		self.canal = None
		self._sesiune = None
		self._elibereaza_la_coordonator()

	def elibereaza(self, reda_canalul=True):
		self._anuleaza_asteptarea()
		self._da_drumul()
		if reda_canalul:
			self.pune_canalul_la_loc()

	def cedeaza(self, motiv):
		"""Called by the HdsComun coordinator when an extension requests the tuner: we give it back on the spot."""
		self._anuleaza_asteptarea()
		self.frontend = None
		self.canal = None
		self._sesiune = None
		self._coordonator_luat = None
		if self.la_cedare is not None:
			self.la_cedare(motiv)


# ---------------------------------------------------------------- measurement
class Masurare(object):
	"""One measurement at a time (one tuner). The screen takes it over anytime; the web receives a refusal while the screen is open.

	Who requests: starts, changes, retunes, stops and arata_refuz receive `cine`. Only the screen on the TV says
	who="screen"; any other caller (web page, or whoever forgets to say) is treated like the web: as long as the screen
	is open it receives (False, motive), and the measurement on the TV remains untouched. All return (success, text)."""

	def __init__(self):
		self.tuner = LuareTuner("Găsire semnal", la_cedare=self._la_cedare)
		self.faza = "oprita"
		self.slot = -1
		self.s2 = True
		self.tp = None
		self.extra = {}
		self.cine = ""
		self.sesiune = None
		self.ecran_deschis = False
		self._ascultatori = []
		self._ceas_citire = None
		self._ceas_paza = None
		self._standby_legat = False
		self._pas_ms = PAS_CITIRE_MS
		self._durate = []
		self._lent_scris = False
		self._generatie_tp = 0
		# ANT0712A: the distant satellite (out of range, too low, below horizon) is tuned without a prompt; the reason remains a line
		# below the list (details), as long as the transponder remains the same: (reason, text)
		self._departe = ("", "")
		self.tsid = self.onid = None
		self.tsid_stare = ""           # "", "se_citeste", "read", "unread"
		self._tsid_in_asteptare = False
		# TRL6: channels on the transponder (cere_canale); _channels_token changes at any new transponder or stop
		self.canale = None
		self.canale_stare = ""         # "", "se_citeste", "read", "unread"
		self.canale_mesaj = ""
		self.canale_rezumat = ""
		self._canale_jeton = 0
		self._canale_lucru = None      # {"source", "fd": {fd: pid}, "rest", "tables", "started"}
		self._ceas_canale = None
		self.sursa_canale = None       # demux -> source (probes give a false one); default SursaDemux
		self._tp_dupa_motor = None
		self._mesaj = ""               # phase detail (refusal, standby, recording)
		self._mesaj_scurt = ("", 0.0)  # a row for a few seconds (yellow during motor movement)
		self._eveniment = ""           # for web: "taken by TV", "stopped: page no longer requests"
		self._motor_la_refuz = False
		self._motor = {}
		self._motor_era = False
		self._ultima_cerere_web = 0.0
		self._inregistrare_la = None
		self.incercari = 0
		self._t_acord = 0.0
		self._t_baza = 0.0
		self._blocate = 0
		self._varfuri = []
		self._signal_history = SignalDetails.History()
		self._signal_driver = {}
		self._signal_driver_at = 0
		self._signal_network = {}
		self._signal_network_reader = None
		self._signal_network_attempted = False
		self._in_driver = None         # (frontend, transponder) sent last time to the kernel
		self._varf_asteapta = False    # readings do not enter the peak until the kernel exits TUNING (see _tune) the
		# channel stopped by measurement and left without an owner after a yield, with its guard (final check, Medium A)
		self._program_datorat = None
		self._ceas_datorie = None
		self._sistem_acordat = None    # GST7: DVB-T or DVB-T2 sent last time, when the list does not state the
		# system; GSW2: mode A = current program's transponder, read from its frontend, without our tuner
		self.din_program = False
		self._program_ref = None
		self._program_lipsa_de = None
		self._program_verificat = 0.0
		self._program_la_tuner = False  # the program lost signal and the measurement took the tuner (text for human)
		self._motor_sosit = False       # C: locking on the requested satellite ended the motor wait for this tune
		self._blocate_sosire = 0
		self._goleste()

	# ---- ceasuri
	def _ceas(self, nume, functie):
		ceas = getattr(self, nume)
		if ceas is None:
			from enigma import eTimer
			ceas = eTimer()
			ceas.callback.append(functie)
			setattr(self, nume, ceas)
		return ceas

	def _porneste_citirea(self, ms=None):
		self._ceas("_ceas_citire", self._pas).start(self._pas_ms if ms is None else ms, True)

	def _opreste_citirea(self):
		SignalDetails.tone(0, False)
		if self._signal_network_reader is not None:
			self._signal_network_reader.stop()
			self._signal_network_reader = None
		self._signal_network_attempted = False
		if self._ceas_citire is not None:
			self._ceas_citire.stop()

	def _porneste_paza(self):
		self._ceas("_ceas_paza", self._pazeste).start(PAS_PAZA_MS, True)

	def _opreste_paza(self):
		if self._ceas_paza is not None:
			self._ceas_paza.stop()

	# ---- listeners
	def asculta(self, functie):
		if functie not in self._ascultatori:
			self._ascultatori.append(functie)

	def nu_mai_asculta(self, functie):
		if functie in self._ascultatori:
			self._ascultatori.remove(functie)

	def _notifica(self):
		if not self._ascultatori:
			return
		s = self.stare()
		for f in list(self._ascultatori):
			f(s)

	# ---- valori
	def _goleste(self, si_varful=True):
		self.nivel = None
		self.nivel_afisat = None
		self.calitate = None
		self.calitate_db = None
		self.ber = None
		self.blocat = False
		self.stare_tuner = ""
		self._blocate = 0
		if si_varful:
			self._varfuri = []
			self._signal_history.reset()
			self._signal_driver = {}
			self._signal_driver_at = 0
			self._signal_network = {}
			self._plafon_din = None

	def _seteaza_tp(self, tp, extra):
		nou = copie_tp(tp)
		schimbat = self.tp is None or fel_tp(self.tp) != fel_tp(tp) or any(self.tp.get(k) != nou.get(k)
			for k in campuri_tp(tp))
		if self.extra.get("proba_lnb", "") != (extra or {}).get("proba_lnb", ""):
			schimbat = True
			self._in_driver = None
		self.tp = nou
		self.extra = dict(extra or {})
		self._departe = departe_tp(self.slot, nou)
		if schimbat:
			self._generatie_tp += 1
			self.tsid = self.onid = None
			self.tsid_stare = ""
			self.uita_canalele()

	def _faza(self, faza):
		self.faza = faza

	def _verifica(self, tp):
		fel = fel_tp(tp)
		if fel != FEL_SATELIT:
			motiv = _liste().motiv_refuz_terestru(tp) if fel == FEL_TERESTRU else _liste().motiv_refuz_cablu(tp)
			return _("Frecvență pe care tunerul nu o poate acorda: %s") % motiv if motiv else ""
		if tp["system"] == SISTEM_DVB_S2 and not self.s2:
			return _("Tunerul nu are DVB-S2. Alege un transponder DVB-S.")
		motiv = refuz_t2mi(tp, self.slot)
		if motiv:
			return motiv
		motiv = _reguli().motiv_refuz(tp)
		if motiv:
			return _("Transponder pe care imaginea nu îl poate acorda: %s") % motiv
		return ""

	def _leaga_standby(self):
		if self._standby_legat:
			return
		from Components.config import config
		# initial_call=False: otherwise the tuner would back off right upon binding (like HdsDishMotor.py)
		config.misc.standbyCounter.addNotifier(self._la_standby, initial_call=False)
		self._standby_legat = True

	# ---- start, change, stop
	def _refuza_nucleu(self):
		"""Stops already active measurement too, not just a new tuner allocation."""
		if not nucleu_cazut():
			return False
		self._opreste_paza()
		for ceas in (self._ceas_canale, self._ceas_datorie):
			if ceas is not None:
				ceas.stop()
		self._generatie_tp += 1
		self._tsid_in_asteptare = False
		self._canale_jeton += 1
		self._tp_dupa_motor = None
		self._mesaj_scurt = ("", 0.0)
		self.canale = None
		self.canale_stare = "necitit"
		self.canale_mesaj = text_nucleu_cazut()
		self.canale_rezumat = ""
		self._refuz(text_nucleu_cazut())
		return True

	def _cine(self, cine):
		"""Only the screen says "screen"; anything else is the web."""
		return "ecran" if cine == "ecran" else "web"

	def _refuz_pentru(self, cine):
		"""Refusal reason for the requester, or "": while the screen is open, the web does not touch the measurement."""
		if cine != "ecran" and self.ecran_deschis:
			return _("Găsirea semnalului e deschisă pe televizor.")
		return ""

	def porneste(self, slot, tp, cine="web", sesiune=None, extra=None, s2=True):
		"""Starts measurement on slot, with transponder tp (the 10 fields). Returns (True, "") or (False, text)."""
		cine = self._cine(cine)
		refuz = self._refuz_pentru(cine)
		if refuz:
			return False, refuz
		if self._refuza_nucleu():
			return False, self._mesaj
		if cine == "web":
			self._ultima_cerere_web = time.monotonic()
		preluata = cine == "ecran" and self.cine == "web" and (self.tuner.are_tuner() or self.tuner.asteapta())
		self._eveniment = _("Măsurarea pornită din web a fost preluată de televizor.") if preluata else ""
		self.cine, self.sesiune, self.s2 = cine, sesiune, s2
		self._mesaj, self._motor_la_refuz, self._tp_dupa_motor = "", False, None
		self._mesaj_scurt = ("", 0.0)
		# each start measures again how long reading takes (measurement is singular per process)
		self._durate, self._pas_ms = [], PAS_CITIRE_MS
		self._opreste_citirea()
		self._goleste()
		self.din_program, self._program_la_tuner = False, False
		if (slot is None or slot < 0 or tp is None) and self.tuner.are_tuner():
			self.tuner.elibereaza(reda_canalul=False)
		if slot is None or slot < 0:
			self.slot, self.tp = -1, None
			self._faza("fara_tuner")
			self._notifica()
			return False, _("Receptorul nu are niciun tuner de satelit, deci aici nu se poate măsura semnalul.")
		if tp is None:
			self.slot, self.tp = slot, None
			self._faza("fara_sateliti")
			self._notifica()
			return False, _("Tunerul nu are niciun satelit configurat. Configurează antena în „Setări tuner”, apoi revino aici.")
		self._leaga_standby()
		if self.tuner.are_tuner() and self.tuner.slot != slot:
			self.tuner.elibereaza(reda_canalul=False)
		self.slot = slot
		self._seteaza_tp(tp, extra)
		self.incercari = 0
		eroare = self._verifica(self.tp)
		if eroare:
			self._refuz(eroare)
			return False, eroare
		# GSW2 A: current program's transponder, on the same tuner: without our tuner, the program goes on
		self._preia_datoria()
		prog = self._program_pentru(slot, self.tp)
		if prog is not None and self._porneste_din_program(prog):
			return True, ""
		if prog is not None and prog["merge"] and stare_program():
			# the program runs known without signal: measurement takes the tuner to tune, and when it catches its transponder
			# it hands it back to the program (_preda_programului); an empty state (old image) does not count
			self._program_la_tuner = True
		inceput = urmatoarea_inregistrare()
		if inceput is not None and inceput - time.time() <= INREGISTRARE_OPRIRE_S:
			if self.tuner.are_tuner() or self.tuner.am_oprit_canalul:
				self.tuner.elibereaza(reda_canalul=True)
			self._faza("inregistrare_programata")
			self._mesaj = _("La %s începe o înregistrare programată și are nevoie de tuner. Măsoară după ce se termină.") % _ora(inceput)
			self._notifica()
			return False, self._mesaj
		self._porneste_paza()
		if self.tuner.are_tuner():
			return self._acordeaza()
		self._faza("alocare")
		self._notifica()
		self.tuner.ia(slot, self._dupa_alocare, sesiune)
		return True, ""

	def _dupa_alocare(self, ok, motiv):
		if not ok:
			self._opreste_paza()
			self._goleste()
			if motiv == "nucleu":
				self._refuz(text_nucleu_cazut())
				self._notifica()
				return
			# tuner held by a network transmission: text says why and what you can do (verdict changes too)
			self._mesaj = mesaj_tuner_ocupat(_adrese_transmisie()) if motiv == "ocupat" else ""
			self._ocupat_transmisie = bool(self._mesaj)
			self._faza(motiv)
			self._notifica()
			return
		self._acordeaza()

	# ---- module A (GSW2): transponder of current program
	def _program_pentru(self, slot, tp):
		"""Current program, if tp is indeed its transponder on the same tuner, otherwise None. A program stopped by
		measurement (am_oprit_canalul) counts too: it starts back up, and measurement reads it."""
		if self.extra.get("proba_lnb"):
			return None
		oprit = self.tuner.oldref if self.tuner.am_oprit_canalul else None
		try:
			p = program_acum(oprit=oprit, date_oprit=getattr(self.tuner, "date_oprit", None) if oprit is not None else None)
		except Exception as e:
			print("[HdsGasireSemnal] programul de acum: %r" % (e,))
			return None
		if p is None or p["slot"] != slot or p.get("slot_serviciu") not in (None, slot):
			return None
		return p if acelasi_transponder(tp, p["tp"]) else None

	def _porneste_din_program(self, prog):
		"""Mode A. A program running without signal has no image to keep: then measurement takes the tuner, as
		before, to be able to tune again (False). A program stopped by us starts back up and is read."""
		if prog["merge"]:
			if not _program_blocat():
				return False
		elif not getattr(self.tuner, "blocat_oprit", False):
			# program stopped by us had no signal: has no image to put back, measurement keeps the tuner
			return False
		if self.tuner.are_tuner() or self.tuner.asteapta() or self.tuner.am_oprit_canalul:
			self.tuner.elibereaza(reda_canalul=True)
		self.din_program = True
		self._program_la_tuner = False
		self._program_ref = prog["ref"]
		self._program_lipsa_de = None
		self._program_verificat = time.monotonic()
		self._porneste_paza()
		self._tsid_din_program()
		self._in_driver = None
		# program put back now is still tuning: readings from TUNING do not enter the peak
		self._varf_asteapta = not prog["merge"]
		self._motor_sosit, self._blocate_sosire = False, 0
		self._mesaj = ""
		self.incercari = 1
		self._t_acord = self._t_baza = time.monotonic()
		self._faza("acord")
		self._notifica()
		self._porneste_citirea()
		return True

	def _tsid_din_program(self):
		"""TS ID and ON ID from program reference (1:0:type:SID:TSID:ONID:...): program is running, so they belong
		to the transponder the image comes from."""
		ref = self._program_ref
		try:
			tsid, onid = ref.getUnsignedData(2), ref.getUnsignedData(3)
		except AttributeError:
			try:
				parti = str(ref).split(":")
				tsid, onid = int(parti[4], 16), int(parti[5], 16)
			except (IndexError, ValueError):
				tsid = onid = None
		if tsid is None or onid is None:
			self.tsid_stare = "necitit"
		else:
			self.tsid, self.onid, self.tsid_stare = int(tsid), int(onid), "citit"

	def _citeste_program(self):
		"""Frontend state of the program (dict) or None when the step ended here (program is still missing for a bit, or its
		measurement stopped). Once per second it is also verified that the program is still on the measured transponder."""
		acum = time.monotonic()
		t0 = acum
		d = stare_program()
		if d is None:
			if self._program_lipsa_de is None:
				self._program_lipsa_de = acum
			if acum - self._program_lipsa_de >= PROGRAM_LIPSA_S:
				self._opreste_programul(_("Programul de acum s-a oprit, deci s-a oprit și măsurarea lui. Apasă "
					"„Pornește măsurarea” ca să măsori din nou."))
				return None
			self._notifica()
			self._porneste_citirea()
			return None
		self._masoara_pasul(time.monotonic() - t0)
		self._program_lipsa_de = None
		if acum - self._program_verificat >= PROGRAM_VERIFICARE_S:
			self._program_verificat = acum
			try:
				serviciu = _nav().getCurrentService()
				if fel_tp(self.tp) == FEL_SATELIT:
					date = _date_transponder(serviciu) or {}
					tp = transponder_din_serviciu(serviciu, [date.get("orbital_position")])
				else:
					tp = transponder_din_serviciu_tc(serviciu, fel_tp(self.tp), self.slot)
			except Exception:
				tp = None
			if tp is not None and not acelasi_transponder(self.tp, tp):
				self._opreste_programul(_("Programul de acum a trecut pe alt transponder, deci s-a oprit măsurarea "
					"celui de dinainte. Apasă „Transponderul canalului de acum” ca să-l măsori pe cel nou."))
				return None
		return d

	def _opreste_programul(self, text):
		self._opreste(reda_canalul=False)
		self._eveniment = text
		self._notifica()

	def _din_program_la_tuner(self):
		"""Program lost signal (image is gone anyway): measurement takes the tuner, so it can tune by itself again
		at each interval (retuning the program after loss is not reliable on every tuner). When it catches the program's
		transponder again, the tuner is handed back to the program (_preda_programului)."""
		self.din_program = False
		self._program_la_tuner = True
		self._opreste_citirea()
		self._goleste()
		self._faza("alocare")
		self._notifica()
		self.tuner.ia(self.slot, self._dupa_alocare, self.sesiune)

	def _preda_programului(self):
		"""Measurement caught the transponder of the program it stopped because it had no signal: the program starts
		back up (now with signal) and measurement continues in mode A. True if done."""
		if not self._program_la_tuner or not self.tuner.am_oprit_canalul:
			return False
		self.tuner.blocat_oprit = True
		prog = self._program_pentru(self.slot, self.tp)
		if prog is None:
			return False
		print("[HdsGasireSemnal] semnalul a revenit pe transponderul programului: tunerul se da inapoi programului")
		return self._porneste_din_program(prog)

	def aceeasi_masurare(self, tp, extra):
		# A pending rotor request may need to be replaced even when returning to Auto.
		return (self._tp_dupa_motor is None and self.tp == tp
			and self.extra.get("proba_lnb", "") == extra.get("proba_lnb", ""))

	def schimba(self, tp, extra=None, cine="web"):
		"""Another transponder on the same tuner (from screen or from web). Returns (success, text)."""
		cine = self._cine(cine)
		refuz = self._refuz_pentru(cine)
		if refuz:
			return False, refuz
		if self._refuza_nucleu():
			return False, self._mesaj
		if tp is None or self.slot < 0:
			return False, _("Măsurarea nu e pornită.")
		if cine == "web":
			self._ultima_cerere_web = time.monotonic()
		eroare = self._verifica(tp)
		if eroare:
			self._seteaza_tp(tp, extra)
			self._tp_dupa_motor = None
			self._refuz(eroare)
			return False, eroare
		if (self.faza == "motor" and self.tp is not None and self.tuner.are_tuner() and fel_tp(tp) == FEL_SATELIT
				and fel_tp(self.tp) == FEL_SATELIT and tp["orbital_position"] == self.tp["orbital_position"]):
			# same satellite while motor moves: a tune now would forget the starting position (estimation
			# disappears, maximum time becomes 6 minutes); tunes after stop (revision, point 4)
			self._tp_dupa_motor = (copie_tp(tp), dict(extra or {}))
			self._notifica()
			return True, ""
		self._tp_dupa_motor = None
		self._seteaza_tp(tp, extra)
		self.incercari = 0
		if self.tuner.are_tuner() and self._program_pentru(self.slot, self.tp) is not None:
			# GSW2 A: back on the transponder of the program stopped by us: starts it, puts it back and reads it
			return self.porneste(self.slot, self.tp, cine, self.sesiune, self.extra, self.s2)
		if not self.tuner.are_tuner() or self.tuner.slot != self.slot:
			# without tuner (after standby, after scanner) measurement starts again and belongs to the current requester: a
			# web request makes a web measurement with its 30 s guard, not a "screen" one left without guard. A tuner held
			# on a different slot than shown does not tune: starts it, gives it back and takes the shown slot.
			return self.porneste(self.slot, self.tp, cine, self.sesiune, self.extra, self.s2)
		return self._acordeaza()

	def reacordeaza(self, cine="web"):
		"""Same transponder, again (yellow button). Returns (success, text)."""
		cine = self._cine(cine)
		refuz = self._refuz_pentru(cine)
		if refuz:
			return False, refuz
		if self._refuza_nucleu():
			return False, self._mesaj
		if cine == "web":
			self._ultima_cerere_web = time.monotonic()
		if self.tp is None or self.slot < 0:
			return False, _("Măsurarea nu e pornită.")
		if self.faza == "motor":
			self._mesaj_scurt = (_("Antena se rotește: acordul din nou se face după ce se oprește."),
				time.monotonic() + MESAJ_SCURT_S)
			self._notifica()
			return False, self._mesaj_scurt[0]
		if not self.tuner.are_tuner() or self.tuner.slot != self.slot:
			return self.porneste(self.slot, self.tp, cine, self.sesiune, self.extra, self.s2)
		eroare = self._verifica(self.tp)
		if eroare:
			self._refuz(eroare)
			return False, eroare
		self.incercari = 0
		return self._acordeaza(ce="gasire semnal, reacordare")

	def opreste(self, reda_canalul=True, cine="web"):
		"""Gives the tuner back and, if requested, starts the channel stopped by us. Returns (success, text)."""
		refuz = self._refuz_pentru(self._cine(cine))
		if refuz:
			return False, refuz
		self._opreste(reda_canalul)
		return True, ""

	def _opreste(self, reda_canalul=True):
		"""Stopping: from opreste() and from mode (guard, standby). Listeners remain (screen removes itself
		upon close), so after scanner bars move again (revision, point 18)."""
		self._opreste_citirea()
		self._opreste_paza()
		self._generatie_tp += 1
		self._tsid_in_asteptare = False
		self._tp_dupa_motor = None
		if self.extra.pop("proba_lnb", None):
			# A different transport may have locked at the same IF.
			self._in_driver = None
			self.tsid = self.onid = None
			self.tsid_stare = ""
		if not reda_canalul:
			# whoever stops without channel (scanner started from green, standby) keeps the channel to put back: the channel owed
			# after a surrender passes back into LuareTuner, so debt guard does not start it over the scanner
			self._preia_datoria()
		self.tuner.elibereaza(reda_canalul)
		self._goleste()
		self.uita_canalele()
		self._motor, self._motor_era = {}, False
		self.din_program, self._program_la_tuner = False, False
		self._faza("oprita")
		self._notifica()

	def arata_refuz(self, text, slot=None, cine="web"):
		"""Fields do not describe a tunable transponder (for example missing frequency): nothing goes
		toward core, and screen says why. Returns (success, text)."""
		refuz = self._refuz_pentru(self._cine(cine))
		if refuz:
			return False, refuz
		if slot is not None and slot >= 0:
			if slot != self.tuner.slot and (self.tuner.are_tuner() or self.tuner.asteapta()):
				# held tuner belongs to another slot: given back, as at starts on another tuner (stopped channel remains to be
				# put back on stop). Otherwise screen and page would show the new slot, and the next tune would depart on the
				# old one's frontend (final verification, Environment 1)
				self.tuner.elibereaza(reda_canalul=False)
			self.slot = slot
		self._tp_dupa_motor = None
		self.din_program = False
		self._refuz(text)
		return True, ""

	def tine_viu(self):
		"""Web page calls it on each status request; without it for 30 s, measurement stops by itself."""
		self._ultima_cerere_web = time.monotonic()

	def spune_scurt(self, text):
		"""A short line above details (a button that currently has nothing to do says why). While reading runs, the line
		disappears after a few seconds; without reading it stays until next start."""
		self._mesaj_scurt = (text, time.monotonic() + MESAJ_SCURT_S)
		self._notifica()

	def iesirea_opreste_antena(self):
		"""True when motor moves and at exit no channel is put back: without channel, frontend closes after 3 s and
		cuts its power, so dish remains in the middle of the road (revision, point 1)."""
		if self.din_program:
			return False    # GSW2 A: frontend belongs to the program, which stays running
		in_mers = self.faza == "motor" or (self.faza == "refuzat" and self._motor_la_refuz)
		return in_mers and not (self.tuner.am_oprit_canalul and self.tuner.oldref is not None)

	# ---- tuning
	def _acordeaza(self, faza="acord", ce="gasire semnal"):
		if self._refuza_nucleu():
			return False, self._mesaj
		self._opreste_citirea()
		# on self-retuning of the same transponder the peak from the last 10 s remains (helps with alignment)
		self._goleste(si_varful=faza == "acord")
		m = self._stare_motor()
		se_misca = bool(m.get("se_misca"))
		if fel_tp(self.tp) != FEL_SATELIT:
			return self._acordeaza_tc(faza)
		anunta_motorul("%s: %s" % (self.cine or "web", ce))
		probe = self.extra.get("proba_lnb", "")
		cod = acordeaza(self.tuner.frontend, self.tp, probe)
		if cod != 0:
			self._motor_la_refuz = se_misca
			if probe:
				self._refuz(_("Tunerul a refuzat proba LNB. Folosește o intrare liberă, fără Unicable, sau alege Automat."))
				return False, self._mesaj
			self._refuz(_("Tunerul nu poate acorda %s: frecvența nu intră în banda LNB-ului sau satelitul lipsește din setările tunerului.") % text_transponder(self.tp))
			return False, self._mesaj
		in_driver = self._in_driver
		if in_driver is None or in_driver[0] is not self.tuner.frontend or in_driver[1] != self.tp:
			# other transponder (or other tuner): until SET_FRONTEND driver still shows the previous transponder,
			# with core in TUNING (frontend.cpp, tune; with motor, a few seconds: sec.cpp); until core exits
			# TUNING, readings do not enter quality peak
			self._varf_asteapta = True
		self._in_driver = (self.tuner.frontend, dict(self.tp))
		self._motor_la_refuz = False
		self._mesaj = ""
		self.incercari += 1
		self._t_acord = self._t_baza = time.monotonic()
		self._motor_sosit, self._blocate_sosire = False, 0
		self._faza(faza)
		self._notifica()
		self._porneste_citirea()
		return True, ""

	def _tp_acordat(self):
		"""Transponder as it last departed toward core: on terrestrial without system in list, with DVB-T2 or DVB-T
		the one tried now (for texts)."""
		if self.tp is None or self._sistem_acordat is None or fel_tp(self.tp) != FEL_TERESTRU:
			return self.tp
		return dict(self.tp, system=self._sistem_acordat)

	def _acordeaza_tc(self, faza):
		"""Terrestrial or cable tune (no motor, no LNB). When list does not state if DVB-T or DVB-T2, attempts take
		turns: first DVB-T2 (most current networks), then DVB-T, at each self-retuning. self.tp remains
		the chosen one (no system), so screen does not see a different transponder on each attempt."""
		L = _liste()
		tp = self.tp
		self._sistem_acordat = None
		if fel_tp(tp) == FEL_TERESTRU and tp.get("system") not in (L.SISTEM_DVBT, L.SISTEM_DVBT2):
			self._sistem_acordat = (L.SISTEM_DVBT2, L.SISTEM_DVBT)[self.incercari % 2]
			tp = dict(tp, system=self._sistem_acordat)
		cod = acordeaza(self.tuner.frontend, tp)
		if cod != 0:
			self._motor_la_refuz = False
			self._refuz(_("Tunerul nu poate acorda %s.") % text_transponder(tp))
			return False, self._mesaj
		self._varf_asteapta = True
		self._in_driver = (self.tuner.frontend, dict(tp))
		self._motor_la_refuz = False
		self._mesaj = ""
		self.incercari += 1
		self._t_acord = self._t_baza = time.monotonic()
		self._motor_sosit, self._blocate_sosire = False, 0
		self._faza(faza)
		self._notifica()
		self._porneste_citirea()
		return True, ""

	def _refuz(self, text):
		"""Refusal (from Python or from core): reading stops and figures empty out, so screen does not show signal of
		another transponder left in driver under "cannot tune" (revision, point 2)."""
		self._opreste_citirea()
		self._goleste()
		self._mesaj = text
		self._faza("refuzat")
		self._notifica()

	def _reacord_singur(self):
		"""Self-retuning in "no signal" and "signal lost": core only marks FAILED and we do not know if driver keeps
		searching after its timeout (frontend.cpp, timeout). In mode A program's frontend is not tuned: after
		PROGRAM_FARA_SEMNAL_S without signal measurement takes the tuner (_din_program_la_tuner)."""
		if self.din_program:
			self._din_program_la_tuner()
			return
		self._acordeaza(faza=self.faza, ce="gasire semnal, reacordare singura")

	def _interval_reacord(self):
		"""How long to wait without signal until self-retuning; in mode A longer (a raindrop does not stop the
		program): twice the interval, at least PROGRAM_FARA_SEMNAL_S."""
		interval = interval_incercare_s(self.tp)
		if self.din_program:
			return max(PROGRAM_FARA_SEMNAL_S, 2 * interval)
		return interval

	# ---- reading
	def _program_pe_satelit(self, poz):
		"""True when current program runs on same tuner, on satellite poz (its signal says dish is there)."""
		try:
			serviciu = _nav().getCurrentService()
			info = serviciu.frontendInfo() if serviciu is not None else None
			if info is None:
				return False
			d = info.getTransponderData(True) or {}
			slot = (info.getFrontendData() or {}).get("tuner_number")
		except Exception:
			return False
		return d.get("tuner_type") == "DVB-S" and d.get("orbital_position") == poz and slot in (None, self.slot)

	def _sosit_cu_semnal(self, d, acum):
		"""C (MOT1h): dish is on requested satellite when tuner is locked PRINDERI_LA_RAND consecutive readings,
		at the earliest at SOSIRE_DUPA_ACORD_S after tune (before, lock might be of previous transponder), or
		when current program, on same tuner and same satellite, has signal (infobar). Motor target, when known,
		must be the requested satellite. Once found, arrival remains until next tune."""
		if self.tp is None or fel_tp(self.tp) != FEL_SATELIT:
			return False
		poz = self.tp["orbital_position"]
		la = self._motor.get("la_orbital", -1)
		if la is not None and la >= 0 and la != poz:
			return False
		from Components.HdsMotorTuner import semnalConfirmat
		blocat = semnalConfirmat(d) and acum - self._t_acord >= SOSIRE_DUPA_ACORD_S
		program = bool(self._motor.get("semnal_prins")) and self._program_pe_satelit(poz)
		if self._motor_sosit:
			if blocat or program:
				return True
			# signal went away while core still says motor is running: back to wait, no tune on the fly
			self._motor_sosit, self._blocate_sosire = False, 0
			return False
		self._blocate_sosire = self._blocate_sosire + 1 if (blocat or program) else 0
		if self._blocate_sosire >= PRINDERI_LA_RAND:
			self._motor_sosit = True
			print("[HdsGasireSemnal] semnal prins pe %s: asteptarea motorului se termina (%s)" % (
				poz, "tunerul masurarii" if blocat else "programul de acum"))
			return True
		return False

	def _stare_motor(self):
		m = stareMotor()
		return m if m.get("slot") == self.slot else {}

	def _masoara_pasul(self, durata):
		"""Reading step after average of last 8 readings: 250 ms; 500 ms above 20 ms; 1 s above 60 ms. Drops back down
		when readings are fast again (a recording writing to disk slowly slows down reading only for a while)."""
		self._durate = (self._durate + [durata])[-8:]
		medie = sum(self._durate) / len(self._durate)
		if medie > 0.060:
			self._pas_ms = 1000
			if not self._lent_scris:
				print("[HdsGasireSemnal] citirea frontendului dureaza %d ms, citesc o data pe secunda" % int(medie * 1000))
				self._lent_scris = True
		elif medie > 0.020:
			self._pas_ms = 500
		else:
			self._pas_ms = PAS_CITIRE_MS

	def _pas(self):
		if self.faza not in FAZE_CU_CITIRE:
			return
		if self._refuza_nucleu():
			return
		if self.din_program:
			# GSW2 A: current program's frontend (tuner belongs to it), without tune from us
			d = self._citeste_program()
			if d is None:
				return
		else:
			fe = self.tuner.frontend
			if fe is None:
				return
			d = {}
			t0 = time.monotonic()
			fe.getFrontendStatus(d)
			self._masoara_pasul(time.monotonic() - t0)
		acum = time.monotonic()
		self.stare_tuner = d.get("tuner_state") or ""
		self._motor = self._stare_motor()
		# C: lock on requested satellite ends motor wait, even if core still says "moving"
		misca = bool(self._motor.get("se_misca"))
		if misca and self._sosit_cu_semnal(d, acum):
			misca = False
			self._motor = dict(self._motor, se_misca=False, sosit_cu_semnal=True)
		if self._motor.get("activ") or self.din_program or self._motor_era or self._motor_sosit:
			# Service RF can end the wait but cannot validate stale meter readings.
			from Components.HdsMotorTuner import semnalConfirmat
			self.blocat = semnalConfirmat(d)
		else:
			# Standalone alignment must still detect a late hardware lock after timeout.
			self.blocat = bool(d.get("tuner_locked")) and (self.stare_tuner != "TUNING" or self._motor_sosit)
		# SEM 0.7.5: frontend.cpp gives 0 to level and quality without caught signal; raw level (with unfound tuner)
		# remains only for too strong signal sign (plafon_din). On images without new key: level up to now.
		self.nivel_afisat = d.get("tuner_signal_power")
		self.nivel = d.get("tuner_signal_power_raw", self.nivel_afisat)
		self.calitate = d.get("tuner_signal_quality")
		self.calitate_db = d.get("tuner_signal_quality_db")
		self.ber = d.get("tuner_bit_error_rate")
		if fel_tp(self.tp) == FEL_SATELIT and not self.extra.get("proba_lnb"):
			from Components.HdsRezervaSemnal import store
			store().sample(("measure", id(self)), self.tp, d, moving=misca or self._varf_asteapta)
		if self.stare_tuner != "TUNING":
			# Service RF alone cannot release the meter's initial sample guard.
			self._varf_asteapta = False
		calitate = la_suta(self.calitate)
		if calitate is not None and not self._varf_asteapta and not misca:
			# peak receives only readings of the chosen transponder, with dish stopped
			self._varfuri.append((acum, calitate))
		self._varfuri = [(t, v) for t, v in self._varfuri if acum - t <= VARF_S]
		self._signal_history.sample(acum, calitate if not self._varf_asteapta and not misca else None)
		SignalDetails.tone(calitate if self.blocat else 0, self.cine == "ecran")
		if not self.blocat or misca or self._varf_asteapta:
			self._signal_driver = {}
		elif SignalDetails.enabled("hds_semnal_referinta") and acum - self._signal_driver_at >= 1:
			self._signal_driver_at = acum
			self._signal_driver = {}
			try:
				if self.din_program:
					self._signal_driver = dict(_nav().getCurrentService().frontendInfo().getTransponderData(False) or {})
				else:
					self.tuner.frontend.getTransponderData(self._signal_driver, False)
			except Exception:
				pass
		if misca or self._varf_asteapta:
			# while dish is moving or while driver still shows previous transponder, level is not of the chosen one
			self._plafon_din = None
		elif self.stare_tuner != "TUNING":
			# in TUNING (and at self-retuning of same transponder, at each interval_incercare_s, shorter than
			# VARF_S on high rates) reading is not believed: count remains as it was
			self._plafon_din = plafon_din(self._plafon_din, self.nivel, acum)
		if misca:
			# while dish moves: neither verdict nor new tune; figures are true readings from movement time
			self._motor_era = True
			self._blocate = 0
			self._faza("motor")
		else:
			if self._motor_era:
				self._motor_era = False
				self._t_baza = acum
				if self._tp_dupa_motor is not None:
					tp, extra = self._tp_dupa_motor
					self._tp_dupa_motor = None
					self._seteaza_tp(tp, extra)
					self.incercari = 0
					self._acordeaza(ce="gasire semnal, dupa motor")
					return
				if self.faza == "motor":
					self._faza("acord")
			if self.blocat:
				self._blocate += 1
				if self._blocate >= PRINDERI_LA_RAND and self.faza != "prins":
					self._faza("prins")
					self._mesaj = ""
					if self._preda_programului():
						return
					self._cere_tsid()
			else:
				self._blocate = 0
				if self.faza == "prins":
					self._faza("pierdut")
					self._t_baza = acum
				elif self.faza == "acord" and acum - self._t_baza >= self._interval_reacord():
					self._faza("fara_semnal")
					self._reacord_singur()
					return
				elif self.faza in ("fara_semnal", "pierdut") and acum - self._t_baza >= self._interval_reacord():
					self._reacord_singur()
					return
		if self.faza == "prins" and SignalDetails.enabled("hds_semnal_retea") and not self._signal_network_attempted:
			self._signal_network_attempted = True
			try:
				demux = demux_program() if self.din_program else self.tuner.canal.reserveDemux()
				if isinstance(demux, (tuple, list)):
					demux = demux[0]
				if isinstance(demux, int) and demux >= 0:
					self._signal_network_reader = SignalDetails.NetworkReader(demux, self._signal_network.update,
						lambda: (self.tsid, self.onid))
			except Exception as error:
				print("[HdsSignalNIT] %s" % error)
		self._notifica()
		self._porneste_citirea()

	# ---- TS ID / ON ID
	def _cere_tsid(self):
		if self._tsid_in_asteptare or self.tsid_stare == "citit" or self.tuner.canal is None:
			return
		generatie = self._generatie_tp
		self.tsid_stare = "se_citeste"
		cod = self.tuner.canal.requestTsidOnid(lambda tsid, onid: self._tsid_onid(generatie, tsid, onid))
		if cod is not None and cod != 0:
			# without free demux core refuses on the spot (lib/dvb/dvb.cpp, requestTsidOnid)
			self.tsid_stare = "necitit"
			return
		self._tsid_in_asteptare = True

	def _tsid_onid(self, generatie, tsid, onid):
		self._tsid_in_asteptare = False
		if generatie != self._generatie_tp:
			# response is for a previous transponder: discarded (revision, point 16)
			if self.faza == "prins":
				self._cere_tsid()
			return
		if tsid is None or onid is None:
			self.tsid_stare = "necitit"
		else:
			self.tsid, self.onid, self.tsid_stare = int(tsid), int(onid), "citit"
			if self._signal_network_reader is not None:
				self._signal_network.update(SignalDetails.network_info(self._signal_network_reader.sections.values(), self.tsid, self.onid))
		self._notifica()

	# ---- channels on transponder (TRL6)
	def cere_canale(self, cine="web"):
		"""Opens two filters (PAT, current SDT) on the raw channel demux; a eTimer reads them without waiting
		(_read_channels). The result comes in state() (channels, canale_stare) and to listeners. Nothing is written to
		the channel list. Returns (success, text)."""
		refuz = self._refuz_pentru(cine)
		if refuz:
			return False, refuz
		if self._refuza_nucleu():
			return False, self._mesaj
		if self.faza != "prins" or (self.tuner.canal is None and not self.din_program):
			return False, _("Canalele se citesc după ce semnalul e recepționat.")
		if self.canale_stare == "se_citeste":
			return True, ""
		self.uita_canalele()
		jeton = self._canale_jeton
		if self.din_program:
			# GSW2 A: tables come from current program's demux (extra section filters, program does not stop)
			demux = demux_program()
		else:
			try:
				demux = self.tuner.canal.reserveDemux()
				if isinstance(demux, (tuple, list)):
					demux = demux[0] if demux else -1
			except Exception as e:
				print("[HdsGasireSemnal] demuxul pentru canale: %s" % e)
				demux = -1
		if not isinstance(demux, int) or demux < 0:
			self._canale_gata(jeton, None, _("Nu am demux liber pentru citirea canalelor. Încearcă din nou."))
			return False, self.canale_mesaj
		lucru = {"sursa": None, "fd": {}, "rest": {}, "tabele": {PID_PAT: TabelCanale(TID_PAT),
			PID_SDT: TabelCanale(TID_SDT)}, "pornit": time.monotonic(), "canal": self._canal_canale()}
		try:
			if self.sursa_canale is not None:
				lucru["sursa"] = self.sursa_canale(demux)
			else:
				from Components.HdsAnalizaFlux import SursaDemux
				lucru["sursa"] = SursaDemux(demux)
			for pid, tid in ((PID_PAT, TID_PAT), (PID_SDT, TID_SDT)):
				fd = lucru["sursa"].sectiuni(pid, tid)
				lucru["fd"][fd], lucru["rest"][fd] = pid, b""
		except Exception as e:
			self._canale_lucru = lucru
			self.uita_canalele()
			self._canale_gata(self._canale_jeton, None, _("Canalele nu se pot citi: %s") % e)
			return False, self.canale_mesaj
		self._canale_lucru = lucru
		self.canale_stare = "se_citeste"
		self._ceas("_ceas_canale", self._citeste_canalele).start(PAS_CANALE_MS, True)
		self._notifica()
		return True, ""

	def _canal_canale(self):
		"""Where tables come from: measurement's raw channel, or current program (mode A, GSW2)."""
		return CANAL_PROGRAM if self.din_program else self.tuner.canal

	def _inchide_filtrele(self, lucru):
		for fd in list(lucru["fd"]):
			try:
				lucru["sursa"].inchide(fd)
			except Exception as e:
				print("[HdsGasireSemnal] filtrul canalelor: %s" % e)
		lucru["fd"].clear()

	def uita_canalele(self):
		"""New transponder, stop or surrender: filters close, previous list no longer belongs to this transponder."""
		lucru, self._canale_lucru = self._canale_lucru, None
		if lucru is not None:
			self._inchide_filtrele(lucru)
		if self._ceas_canale is not None:
			self._ceas_canale.stop()
		self._canale_jeton += 1
		self.canale = None
		self.canale_stare = ""
		self.canale_mesaj = self.canale_rezumat = ""

	def _citeste_canalele(self):
		"""From eTimer: a reading step (_citeste_canalele_pas). An unexpected error (odd data in imparte,
		TabelCanale.primeste, rezultat_canale) does not leave reading stuck in "se_citeste" with open filters:
		filters close, timer stops, and human sees they could not be read."""
		try:
			self._citeste_canalele_pas()
		except Exception as e:
			print("[HdsGasireSemnal] citirea canalelor: %r" % (e,))
			if self.canale_stare != "se_citeste":
				return  # result was already put (a listener dropped from _notifica): remains
			self.uita_canalele()
			self._canale_gata(self._canale_jeton, None, _("Canalele nu se pot citi: %s") % e)
			self._notifica()

	def _citeste_canalele_pas(self):
		"""What was gathered in filters, without waiting (filters are open without blocking), at most
		CANALE_CITIRI_PE_PAS readings per filter. Filter of an entire table closes on the spot."""
		if self._refuza_nucleu():
			return
		lucru = self._canale_lucru
		if lucru is None:
			return
		if self._canal_canale() is not lucru["canal"]:
			# tuner was given back or taken again through another path (other slot): tables no longer belong to it
			self.uita_canalele()
			self._notifica()
			return
		from Components.HdsAnalizaFlux import imparte
		eroare = ""
		for fd, pid in list(lucru["fd"].items()):
			tabel = lucru["tabele"][pid]
			for _i in range(CANALE_CITIRI_PE_PAS):
				try:
					buf = lucru["sursa"].citeste(fd)
				except Exception as e:
					eroare = str(e)
					buf = None
				if not buf:
					if buf == b"":
						lucru["rest"][fd] = b""          # filter buffer was exceeded: takes from next section
					break
				bucati, lucru["rest"][fd] = imparte(buf, lucru["rest"][fd])
				for s in bucati:
					tabel.primeste(s)
			if tabel.intreg() or eroare:
				try:
					lucru["sursa"].inchide(fd)
				except Exception:
					pass
				del lucru["fd"][fd]
		expirat = time.monotonic() - lucru["pornit"] >= CANALE_TERMEN_S
		if lucru["fd"] and not expirat:
			self._ceas("_ceas_canale", self._citeste_canalele).start(PAS_CANALE_MS, True)
			return
		self._inchide_filtrele(lucru)
		self._canale_lucru = None
		pat, sdt = lucru["tabele"][PID_PAT], lucru["tabele"][PID_SDT]
		if not pat.sectiuni and not sdt.sectiuni:
			mesaj = _("Canalele nu se pot citi: %s") % eroare if eroare else _("Nu a venit niciun tabel de pe transponder "
				"în %d s. Semnalul poate fi prea slab; încearcă din nou.") % int(CANALE_TERMEN_S)
			self._canale_gata(self._canale_jeton, None, mesaj)
		else:
			self._canale_gata(self._canale_jeton, rezultat_canale(pat, sdt), "")
		self._notifica()

	def _canale_gata(self, jeton, rez, mesaj):
		if jeton != self._canale_jeton:
			return
		if rez is None:
			self.canale, self.canale_stare, self.canale_mesaj, self.canale_rezumat = None, "necitit", mesaj, ""
			return
		self.canale = rez["canale"]
		self.canale_stare = "citit"
		self.canale_mesaj = ""
		self.canale_rezumat = rezumat_canale(rez)

	# ---- guard: recordings, web page
	def _pazeste(self):
		if self._refuza_nucleu():
			return
		acum = time.time()
		inceput = urmatoarea_inregistrare()
		self._inregistrare_la = None
		if inceput is not None and inceput - acum <= INREGISTRARE_OPRIRE_S:
			self._opreste(reda_canalul=True)
			self._mesaj = _("Înregistrarea programată la %s are nevoie de tuner. Măsurarea s-a oprit și canalul a pornit la loc.") % _ora(inceput)
			self._faza("inregistrare_programata")
			self._notifica()
			return
		if inceput is not None and inceput - acum <= INREGISTRARE_ANUNT_S:
			self._inregistrare_la = inceput
		if self.cine == "web" and time.monotonic() - self._ultima_cerere_web > WEB_FARA_CERERE_S:
			self._opreste(reda_canalul=True)
			self._eveniment = _("Măsurarea s-a oprit: pagina web nu mai cere starea.")
			self._notifica()
			return
		self._porneste_paza()

	# ---- standby, coordinator
	def _la_standby(self, *argumente):
		if self._program_datorat is not None and _ecran_standby() is not None:
			# channel owed after a surrender passes now to Standby screen, not just at guard's tick: a wakeup in less
			# than a second would lose it
			self._pazeste_datoria()
		if not (self.tuner.are_tuner() or self.tuner.asteapta() or self.tuner.am_oprit_canalul or self.din_program):
			return
		self._opreste(reda_canalul=False)
		self._preda_canalul_la_standby()
		self._mesaj = _("Receptorul a intrat în standby și tunerul a fost eliberat. Apasă galben ca să măsori din nou.")
		self._faza("standby")
		self._notifica()

	def _preda_canalul_la_standby(self):
		"""Standby.__init__ remembered the channel from back then, i.e. none, because measurement had stopped it
		(Screens/Standby.py:51-57), so upon wakeup nothing would start. Channel stopped by us passes to Standby screen, which
		starts it upon wakeup (__onClose), and measurement forgets it: otherwise, at next measurement, it would put it over the
		channel chosen after wakeup. If Standby remembers a different channel (started in the meantime), that
		one remains. Screens.Standby is loaded from start (mytest.py), so it is not imported here: taken from modules.
		Standby screen puts itself inStandby before counter calling us increases (Standby.py, __onFirstExecBegin)."""
		ecran = _ecran_standby()
		if ecran is None:
			return      # without Standby screen channel remains measurement's and starts upon its stop
		vechi = self.tuner.uita_canalul()
		if vechi is not None and not getattr(ecran, "prev_running_service", None):
			ecran.prev_running_service = vechi

	def _la_cedare(self, motiv):
		"""Tuner was taken by someone else via coordinator (screen or "Dish rotation" page, DAB+, T2-MI). Channel stopped
		by measurement no longer remains in LuareTuner: it would stay there indefinitely (guard stops here, so 30 s stop
		without page does not come either) and would start later, upon exit from another measurement, over the channel chosen
		in the meantime. Passes into measurement's debt and starts when tuner is freed (final verification, Environment
		A; like HdsMotorComenzi.cedeaza, G3)."""
		self._opreste_citirea()
		self._opreste_paza()
		self._goleste()
		self.uita_canalele()
		self._datoreaza(self.tuner.uita_canalul())
		self._mesaj = _("Tunerul a fost cerut de altă funcție a receptorului. Apasă galben ca să măsori din nou.")
		self._ocupat_transmisie = False
		self._faza("ocupat")
		self._notifica()

	# ---- channel due after a handover
	def _datoreaza(self, ref):
		if ref is None:
			return
		if self._program_datorat is None:
			self._program_datorat = ref
		self._ceas("_ceas_datorie", self._pazeste_datoria).start(PAS_DATORIE_MS, True)

	def _pazeste_datoria(self):
		"""Once per second while owed channel exists (like HdsMotorComenzi._programulDatorat). Starts only when
		tuner is held by no one through coordinator, no channel runs and Standby screen is not open. A channel
		started in the meantime remains and debt clears; in standby channel passes to Standby screen, which starts
		it upon wakeup (Screens/Standby.py, __onClose)."""
		if self._refuza_nucleu():
			return
		ref = self._program_datorat
		if ref is None:
			return
		nav = _nav()
		if nav is None:
			self._program_datorat = None
			return
		if nav.getCurrentlyPlayingServiceReference() is not None:
			self._program_datorat = None
			print("[HdsGasireSemnal] canalul oprit de masurare ramane oprit: intre timp a pornit alt canal")
			return
		ecran = _ecran_standby()
		if ecran is not None:
			self._program_datorat = None
			if not getattr(ecran, "prev_running_service", None):
				ecran.prev_running_service = ref
			return
		coord = _coordonator()
		if coord is not None and getattr(coord, "detinator", None) is not None:
			self._ceas_datorie.start(PAS_DATORIE_MS, True)
			return
		self._program_datorat = None
		print("[HdsGasireSemnal] tunerul s-a eliberat; canalul oprit de masurare porneste din nou")
		nav.playService(ref)

	def _preia_datoria(self):
		"""Measurement takes tuner again (or stops without channel) before owed channel starts: held by LuareTuner,
		which puts it back on stop like any channel stopped by it (like TunerMotor.tineMinteProgramul). If another
		channel runs in the meantime, that one remains."""
		ref, self._program_datorat = self._program_datorat, None
		if self._ceas_datorie is not None:
			self._ceas_datorie.stop()
		if ref is None or self.tuner.am_oprit_canalul:
			return
		nav = _nav()
		if nav is not None and nav.getCurrentlyPlayingServiceReference() is None:
			self.tuner.am_oprit_canalul, self.tuner.oldref = True, ref

	# ---- what is shown
	def _unghi_cerut(self):
		"""Angle sent to motor (from command 6E) or, without it, the one calculated from dish location for target."""
		m = self._motor
		if m.get("unghi_motor") is not None:
			return m["unghi_motor"]
		la = m.get("la_orbital", -1)
		if (la is None or la < 0) and self.tp is not None and fel_tp(self.tp) == FEL_SATELIT:
			la = self.tp["orbital_position"]
		if la is None or la < 0:
			return None
		return unghi_si_elevatie(la, _loc_antena(self.slot))[0]

	def _text_motor(self):
		m = self._motor
		unghi = self._unghi_cerut()
		if unghi is not None and abs(unghi) > UNGHI_MOTOR_MAXIM:
			# GSW2 D (Octagon .134, 53.0°V: -82.1 and no movement): we do not say "rotating" when it usually does not move
			return _("Motorul a primit unghiul %s, dincolo de cursa lui obișnuită (cel mult aproximativ %d°): de obicei "
				"antena nu se mișcă deloc. Alege un satelit din cursă sau oprește măsurarea.") % (_grade_text(unghi),
				int(UNGHI_MOTOR_MAXIM))
		if m.get("intarziat") or m.get("asteptare_trecuta"):
			return _("Timpul estimat al rotirii a trecut și semnalul nu a venit: se poate ca antena să nu se fi mișcat "
				"(motor fără curent, cablu, limită). Verifică motorul sau oprește măsurarea.")
		prima = {"est": _("Antena se rotește spre est."), "vest": _("Antena se rotește spre vest.")}.get(
			m.get("directie"), _("Antena se rotește."))
		if m.get("de_la_orbital", -1) >= 0 and m.get("secunde_ramase") is not None:
			return prima + " " + _("Mai are aproximativ %s (estimat).") % secundeText(m["secunde_ramase"])
		ramas = _timp_maxim_ramas(self.slot)
		if ramas is not None:
			return prima + " " + _("Poziția de plecare nu e cunoscută: mersul poate ține încă până la %s.") % secundeText(ramas)
		return prima

	def verdict(self):
		return {
			"oprita": _("Măsurare oprită"),
			"fara_tuner": _("Niciun tuner de satelit"),
			"fara_sateliti": _("Niciun satelit configurat"),
			"alocare": _("Se acordează"),
			"ocupat": _("Tunerul e folosit de o transmisie") if getattr(self, "_ocupat_transmisie", False) else
				_("Tunerul e ocupat"),
			"inregistrare": _("Tunerul înregistrează"),
			"inregistrare_programata": _("Urmează o înregistrare"),
			"refuzat": _("Nu se poate acorda"),
			"acord": _("Se acordează"),
			"motor": _("Aștept motorul"),
			"prins": _("Semnal recepționat"),
			"fara_semnal": _("Fără semnal"),
			"pierdut": _("Semnal pierdut"),
			"standby": _("Măsurare oprită"),
		}[self.faza]

	def _varf(self):
		return max(v for t, v in self._varfuri) if self._varfuri else None

	def detalii(self):
		"""Messages below list, most important first, at most DETALII_MAXIM (revision, point 7)."""
		f = self.faza
		lista = []
		scurt, pana_la = self._mesaj_scurt
		if scurt and time.monotonic() < pana_la:
			lista.append(scurt)
		scurt_aratat = bool(lista)
		canal_oprit = _("Canalul s-a oprit cât timp măsori și pornește la loc când ieși.") \
			if self.tuner.am_oprit_canalul and self.tuner.oldref is not None else ""
		if self.din_program:
			canal_oprit = _("Același transponder ca programul de acum: se citește tunerul lui, programul nu se oprește.")
		elif self._program_la_tuner and canal_oprit:
			canal_oprit = _("Programul de acum a rămas fără semnal, deci măsurarea a luat tunerul ca să acordeze din nou. "
				"Programul pornește la loc când oprești.")
		inregistrare = _("La %s începe o înregistrare programată. Măsurarea se oprește singură cu un minut și jumătate înainte.") % _ora(self._inregistrare_la) \
			if self._inregistrare_la is not None else ""
		varf = self._varf()
		text_varf = _("Cea mai bună calitate în ultimele 10 s: %d %%.") % varf if varf is not None else ""
		text_atenuator = _("Nivelul e la maximul tunerului, dar semnalul nu se recepționează: poate fi prea puternic sau o "
			"interferență. Încearcă un atenuator de linie.") if self.prea_puternic() else ""
		fara_lista = _("Satelitul nu are transpondere în lista lui: se măsoară valorile bătute de mână.") \
			if self.extra.get("fara_lista") else ""
		interval = interval_incercare_s(self.tp)
		fel = fel_tp(self.tp)
		if f == "fara_semnal" and fel != FEL_SATELIT:
			lista += [inregistrare, _("Niciun semnal în %d s. Se încearcă singur din nou la fiecare %d s (încercarea %d).") % (
				timp_prindere_s(self.tp), interval, max(1, self.incercari))]
			if self._sistem_acordat is not None:
				lista.append(_("Lista nu spune dacă frecvența e DVB-T sau DVB-T2: încerc pe rând amândouă."))
			if fel == FEL_TERESTRU and alimentare_5v(self.slot) is False:
				lista.append(_("Alimentarea antenei (5 V) e oprită în Setări tuner. O antenă cu amplificator are nevoie de ea."))
			lista.append(text_varf)
			return [x for x in lista if x][:DETALII_MAXIM]
		if f == "fara_tuner":
			lista.append(_("Receptorul nu are niciun tuner de satelit, deci aici nu se poate măsura semnalul."))
		elif f == "fara_sateliti":
			lista.append(_("Tunerul nu are niciun satelit configurat. Configurează antena în „Setări tuner”, apoi revino aici."))
		elif f == "ocupat" and fel != FEL_SATELIT:
			lista.append(self._mesaj or _("Tunerul e folosit de o transmisie în rețea sau de o extensie. Oprește-o, apoi apasă galben."))
		elif f == "inregistrare" and fel != FEL_SATELIT:
			lista.append(_("Tunerul înregistrează acum. Găsirea semnalului merge după terminarea înregistrării."))
		elif f == "ocupat":
			lista.append(self._mesaj or _("Tunerul de satelit e folosit de o transmisie în rețea sau de o extensie. Oprește-o, apoi apasă galben."))
		elif f == "inregistrare":
			lista.append(_("Tunerul de satelit înregistrează acum. Găsirea semnalului merge după terminarea înregistrării."))
		elif f in ("inregistrare_programata", "standby"):
			lista.append(self._mesaj)
		elif f == "refuzat":
			lista.append(self._mesaj)
			if self._motor_la_refuz:
				lista.append(_("Antena poate fi încă în mișcare spre satelitul de dinainte."))
		elif f == "alocare":
			lista.append(canal_oprit)
		elif f == "acord":
			lista += [inregistrare, fara_lista, canal_oprit]
			if self.extra.get("sarite"):
				lista.append(_text_sarite(self.extra["sarite"]))
		elif f == "motor":
			lista.append(self._text_motor())
			if self._tp_dupa_motor is not None:
				lista.append(_("Se acordează după ce antena se oprește."))
			else:
				lista.append(_("Cifrele sunt din timpul mersului. Verdictul vine după ce antena se oprește."))
		elif f == "prins":
			lista += [inregistrare, self._text_retea(), text_varf, canal_oprit]
		elif f == "fara_semnal":
			if self.din_program:
				lista += [inregistrare, text_atenuator, _("Programul de acum nu are semnal. Mișcă antena încet; dacă semnalul "
					"nu vine în %d s, măsurarea ia tunerul ca să acordeze din nou.") % self._interval_reacord(), text_varf]
			else:
				lista += [inregistrare, text_atenuator, fara_lista,
					_("Niciun semnal în %d s. Se încearcă singur din nou la fiecare %d s (încercarea %d). Mișcă antena încet.") % (
						timp_prindere_s(self.tp), interval, max(1, self.incercari)),
					text_varf]
		elif f == "pierdut":
			if self.din_program:
				pierdut = _("Programul de acum a pierdut semnalul. Mișcă antena încet; dacă semnalul nu revine în %d s, "
					"măsurarea ia tunerul ca să acordeze din nou.") % self._interval_reacord()
			else:
				pierdut = _("Semnalul s-a pierdut. Se încearcă din nou la fiecare %d s.") % self._interval_reacord()
			lista += [inregistrare, text_atenuator, pierdut, text_varf]
		if self.extra.get("proba_lnb") and f in ("acord", "prins", "fara_semnal", "pierdut"):
			probe = text_proba_lnb(self.extra["proba_lnb"])
			lista.insert(0, _("Ai cerut %s. Verifică TS ID și ON ID.") % probe)
		lista = [x for x in lista if x]
		motiv_departe_, text_departe_ = getattr(self, "_departe", ("", ""))
		# remote satellite, tuned without question (ANT0712A): why signal may be missing, at the spot after phase
		# main row (and after short row, as long as visible); in motor movement, for "run" _text_motor
		# already says same thing
		if (text_departe_ and f in ("acord", "motor", "fara_semnal")
				and not (f == "motor" and motiv_departe_ == "cursa") and fel_tp(self.tp) == FEL_SATELIT):
			lista.insert(min(len(lista), 2 if scurt_aratat else 1), text_departe_)
		rez = lista[:DETALII_MAXIM]
		extra = []
		referinta_afisata = False
		if SignalDetails.enabled("hds_semnal_referinta") and self.blocat:
			threshold = SignalDetails.reference(self._signal_driver)
			if threshold is not None:
				measured = self.calitate_db
				text = _("Ideal Es/N0: %.2f dB") % threshold
				if isinstance(measured, (int, float)) and 0 < measured < 10000:
					text = _("Measured SNR: %.2f dB; ") % (measured / 100.0) + text
					margin = self._rezerva().get("margin_db")
					if margin is not None:
						text += "; " + _("Margin above the ideal DVB-S2 threshold: %+.2f dB") % margin
				extra.append(text)
				referinta_afisata = True
		if SignalDetails.enabled("hds_semnal_istoric"):
			extra.append(_("Last minute: %s; peak: %s%%") %
				(self._signal_history.graph(time.monotonic()), self._signal_history.peak if self._signal_history.peak is not None else "?"))
		if SignalDetails.enabled("hds_semnal_retea") and self._signal_network:
			name = str(self._signal_network.get("name") or self._signal_network.get("network_id"))
			text = _("NIT: %s") % (name if len(name) <= 32 else name[:31] + "\u2026")
			if self._signal_network.get("orbital_position") is not None:
				text += "; " + text_pozitie(self._signal_network["orbital_position"])
			extra.append(text)
		if len(extra) > DETALII_MAXIM:
			extra = [extra[0] + "; " + "; ".join(extra[DETALII_MAXIM:])] + extra[1:DETALII_MAXIM]
		rezultat = rez[:max(0, DETALII_MAXIM - len(extra))] + extra
		if self.faza in ("prins", "pierdut") and fel_tp(self.tp) == FEL_SATELIT and not self.extra.get("proba_lnb"):
			rezerva = self._textRezerva(referinta_afisata)
			if rezultat:
				rezultat[0] += ". " + rezerva
			else:
				rezultat.append(rezerva)
		return rezultat

	def mod(self):
		if self.din_program and self.faza in FAZE_CU_CITIRE:
			return "program"
		if self.tuner.are_tuner() or self.tuner.asteapta():
			return "tuner"
		return ""

	def mod_text(self):
		mod = self.mod()
		if mod == "tuner" and self.extra.get("proba_lnb"):
			return _("Probă LNB temporară. Tensiunea și tonul sunt valori cerute, nu măsurate.")
		if mod == "program":
			return _("Transponderul programului de acum: măsurarea citește tunerul lui, iar imaginea și sunetul merg mai "
				"departe.")
		if mod == "tuner" and self.tuner.am_oprit_canalul and self.tuner.oldref is not None:
			if self._program_la_tuner:
				return _("Programul de acum a rămas fără semnal: măsurarea a luat tunerul ca să acordeze din nou, iar "
					"programul pornește la loc când oprești măsurarea.")
			return _("Alt transponder decât al programului de acum: măsurarea a luat tunerul, iar programul e oprit până "
				"oprești măsurarea.")
		if mod == "tuner":
			return _("Măsurarea are tunerul ei; programul de acum nu e oprit.")
		return ""

	def prea_puternic(self):
		"""Sign of too strong signal or interference (intrare_prea_puternica), for now."""
		return intrare_prea_puternica(self.faza, getattr(self, "_plafon_din", None), time.monotonic())

	def _calitate_db_tc(self):
		if fel_tp(self.tp) == FEL_SATELIT or not isinstance(self.calitate_db, int):
			return None
		return round(self.calitate_db / 100.0, 1)

	def _rezerva(self):
		from Components.HdsRezervaSemnal import native_db, store
		if not self.tp or fel_tp(self.tp) != FEL_SATELIT:
			return {}
		if self.extra.get("proba_lnb"):
			return {"db": native_db(self.calitate_db)}
		info = store().info(self.tp, la_suta(self.calitate), self.calitate_db)
		threshold = SignalDetails.reference(self._signal_driver) if self.blocat else None
		info["ideal_db"] = threshold
		info["margin_db"] = round(info["db"] - threshold, 2) if info.get("db") is not None and threshold is not None else None
		return info

	def _textRezerva(self, referinta_afisata=False):
		info = self._rezerva()
		parts = []
		if info.get("db") is not None and not referinta_afisata:
			parts.append(_("Signal quality: %.2f dB") % info["db"])
		if info.get("margin_db") is not None and not referinta_afisata and SignalDetails.enabled("hds_semnal_referinta"):
			parts.append(_("Margin above the ideal DVB-S2 threshold: %+.2f dB") % info["margin_db"])
		if info.get("last_loss_percent") is not None:
			parts.append(_("Last signal loss followed a reading of %d%%; current margin: %+d percentage points") %
				(info["last_loss_percent"], info["margin_percent"] or 0))
		parts.append(_("BER 0 means reception above the threshold, not maximum signal quality."))
		return ". ".join(parts)

	def _text_retea(self):
		if self.tsid_stare != "citit":
			return ""
		tsid_asteptat, onid_asteptat = self.extra.get("tsid", -1), self.extra.get("onid", -1)
		if onid_asteptat is None or onid_asteptat < 0:
			return ""
		if self.onid != onid_asteptat:
			return _("ON ID %d, iar în lista satelitului e %d. Antena poate fi pe alt satelit.") % (self.onid, onid_asteptat)
		if self.extra.get("proba_lnb") and tsid_asteptat is not None and tsid_asteptat >= 0 and self.tsid != tsid_asteptat:
			return _("TS ID diferit față de cel din listă.")
		if tsid_asteptat is None or tsid_asteptat < 0 or self.tsid != tsid_asteptat:
			return ""
		return _("Rețea confirmată: TS ID și ON ID sunt cele din lista satelitului.")

	def _text_id(self, valoare):
		if self.tsid_stare == "citit":
			return str(valoare)
		if self.tsid_stare == "se_citeste":
			return _("se citește")
		if self.tsid_stare == "necitit":
			return _("necitit")
		return ""

	def _text_antena(self):
		if self.tp is None:
			return ""
		if fel_tp(self.tp) == FEL_TERESTRU:
			return _("terestră (DVB-T/T2)")
		if fel_tp(self.tp) == FEL_CABLU:
			return _("cablu (DVB-C)")
		m = self._motor
		if self.faza == "motor" and m.get("la_orbital", -1) >= 0:
			return "%s %s" % (_("spre"), text_pozitie(m["la_orbital"]))
		if self.faza == "motor":
			return _("se rotește")
		return text_pozitie(self.tp["orbital_position"])

	def stare(self):
		"""State as simple dict (numbers and texts, nothing from enigma), for screen and for web."""
		citeste = self.faza in FAZE_CU_CITIRE
		varf = self._varf()
		motor = dict(self._motor) if self._motor else {}
		detalii = self.detalii()
		return {
			"faza": self.faza,
			"verdict": self.verdict(),
			"detalii": detalii,
			"eveniment": self._eveniment,
			"detinator": self.cine,
			"slot": self.slot,
			"tp": dict(self.tp) if self.tp else None,
			"proba_lnb": self.extra.get("proba_lnb", ""),
			"tp_text": text_transponder(self._tp_acordat()) if self.tp else "",
			# GST7: kind of measured tuner (S, T, C) and, on terrestrial, antenna power from Tuner settings
			"fel": fel_tp(self.tp) if self.tp else "",
			"alimentare_5v": alimentare_5v(self.slot) if self.tp and fel_tp(self.tp) == FEL_TERESTRU else None,
			"pozitie_text": self._text_antena(),
			# on screen and in web: 0 without caught signal, like in infobar (SEM 0.7.5)
			"nivel_brut": self.nivel_afisat if citeste else None,
			"calitate_bruta": self.calitate if citeste else None,
			"nivel_la_suta": la_suta(self.nivel_afisat) if citeste else None,
			"calitate_la_suta": la_suta(self.calitate) if citeste else None,
			"calitate_db": self._rezerva().get("db") if citeste else None,
			"rezerva_semnal": self._rezerva() if citeste else {},
			# GST7: on terrestrial and cable, quality in dB when tuner gives it (hundredths of dB from frontend.cpp); otherwise None
			"calitate_db_tc": self._calitate_db_tc() if citeste else None,
			"ber": self.ber if citeste else None,
			"blocat": bool(self.blocat) if citeste else False,
			"stare_tuner": self.stare_tuner if citeste else "",
			"varf_calitate_10s": varf,
			"istoric_60s": self._signal_history.values(time.monotonic()) if SignalDetails.enabled("hds_semnal_istoric") else [],
			"varf_sesiune": self._signal_history.peak if SignalDetails.enabled("hds_semnal_istoric") else None,
			"referinta_db": SignalDetails.reference(self._signal_driver) if SignalDetails.enabled("hds_semnal_referinta") else None,
			"retea_nit": dict(self._signal_network) if SignalDetails.enabled("hds_semnal_retea") else {},
			# level stays at driver ceiling and tuner does not catch: may be too strong (advice is in details)
			"prea_puternic": self.prea_puternic() if citeste else False,
			"incercari": self.incercari,
			"secunde": int(time.monotonic() - self._t_acord) if citeste else 0,
			"motor": motor,
			"motor_text": self._text_motor() if self.faza == "motor" else "",
			"acord_dupa_motor": self._tp_dupa_motor is not None,
			"tsid": self.tsid if self.tsid_stare == "citit" else None,
			"onid": self.onid if self.tsid_stare == "citit" else None,
			"tsid_text": self._text_id(self.tsid),
			"onid_text": self._text_id(self.onid),
			"tsid_asteptat": self.extra.get("tsid", -1),
			"onid_asteptat": self.extra.get("onid", -1),
			# TRL6: channels on transponder, read on demand (cere_canale)
			"canale": [dict(c) for c in self.canale] if self.canale is not None else None,
			"canale_stare": self.canale_stare,
			"canale_mesaj": self.canale_mesaj,
			"canale_rezumat": self.canale_rezumat,
			"canale_se_pot_citi": self.faza == "prins",
			"canal_oprit": bool(self.tuner.am_oprit_canalul),
			# GSW2: "program" = current program's transponder, read from its frontend (program runs); "tuner" = measurement
			# has its own tuner; "" = nothing (stopped, refusal)
			"mod": self.mod(),
			"mod_text": self.mod_text(),
			"canal_datorat": self._program_datorat is not None,
			"iesirea_opreste_antena": self.iesirea_opreste_antena(),
		}


def _timp_maxim_ramas(slot):
	"""How much longer motor can run after core (mrt from sec.cpp minus elapsed time), in seconds, or None."""
	try:
		from enigma import eDVBSatelliteEquipmentControl
		sec = eDVBSatelliteEquipmentControl.getInstance()
		maxim = int(sec.hdsRotorSeconds(slot))
		trecut = int(sec.hdsRotorElapsedMs(slot))
	except (ImportError, AttributeError):
		return None
	if maxim <= 0 or trecut < 0:
		return None
	return max(0, maxim - trecut // 1000)


_masurare = None


def masurare():
	"""Process's single measurement (screen and web share it)."""
	global _masurare
	if _masurare is None:
		_masurare = Masurare()
	return _masurare
