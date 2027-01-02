# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMotorComenzi.py - antenna motor DiSEqC 1.2 commands, in one place.
#
# "Antenna rotation" screen (Screens/HdsDishMotor.py) and web page call the same functions, with the same questions
# and the same time limits. No command bypasses the module. All public functions return immediately; waiting
# (tone off, voltage, motor movement) is done only with eTimer, without sleep and without loops: the main loop
# never stops (hds-watchdog stops enigma2 after 60 s of silence).
#
# Bytes come from Components/DishMath.py (Eutelsat DiSEqC 1.2 specification), sent only if they
# pass DishMath.isAllowed; with the /etc/enigma2/hds-fara-motor test lock only limit stop and start pass.
#
# Safety, in short:
#   - every movement has a time limit; at the limit, stop is sent (E0 31 60 twice, at 50 ms, like sec.cpp:764-767);
#   - while the motor is moving, any new command just stops it (except for another step in the same direction);
#   - no command of ours while a kernel sequence runs on our tuner (revision M1): after each tune of ours
#     we wait for no more "TUNING", at most ASTEPTARE_SECVENTA_S;
#   - stopping a movement started by the kernel ("Go to satellite"): first reference tune (clears sequence with 6E,
#     frontend.cpp:2441), then tone off and double stop;
#   - with limits disabled, no "go to" command leaves (revision M2), and continuous movement lasts at most 10 s; the
#     /etc/enigma2/hds-motor-limite-oprite flag enables them at first use if enigma2 crashed in the meantime (M3);
#   - on screen exit, at standby, on tuner release, and on any error: stop, limits enabled, program
#     back.
import json
import os
import sys
import time
import threading

from Components import DishMath
try:
	from Components import HdsGrade
except ImportError:  # on PC, in tests, Components is actually the module folder.
	import HdsGrade
from Components import HdsMotorTuner as T
from Components import HdsSemnalDetalii as SignalDetails

# step sizes (Up / Down in screen)
PASI = (1, 2, 5, 10, 20)
# limits (adjusted after motor test)
PAS_BAZA_S = 1.5
PAS_PE_PAS_S = 0.3
PAS_MAX_S = 10.0
CONTINUU_S = 30
CONTINUU_FARA_LIMITE_S = 10
POZITIE_MAX_S = 180
# how much we wait beyond the maximum time calculated by the kernel for "Go to satellite" (sec.cpp:857-863)
NUCLEU_REZERVA_S = 8
# maximum we wait for the kernel sequence after our tune (without motor command) to pass voltage and tone:
# with values from config.sec (NimManager.py:1003-1064) it is under 1 s without DiSEqC switches
ASTEPTARE_SECVENTA_S = 1.5
# interval between the two stops (sec.cpp:766)
INTRE_OPRIRI_MS = 50
# pause between two DiSEqC messages sent by us one after another (66 then 6A 00)
INTRE_MESAJE_MS = 120
# web page: continuous movement guard and tuner returned when page is silent
WEB_MENTINE_S = 5
WEB_LIBER_S = 120
# recordings: refusal under one minute, warning under 10 minutes, stop one minute before
INREGISTRARE_REFUZ_S = 60
INREGISTRARE_AVERTISMENT_S = 600
# how long we wait, when taking the tuner, for a kernel movement started before (a zap right then)
ASTEPTARE_NUCLEU_PAS_MS = 500
# how many satellites we try as reference when the kernel refuses the tune (e.g., C-band via universal LNB)
REFERINTA_INCERCARI = 10
FISIER_LIMITE_OPRITE = "/etc/enigma2/hds-motor-limite-oprite"

_unic = None


def comenzi():
	"""unique process object (created at first request)"""
	global _unic
	if _unic is None:
		_unic = ComenziMotor()
	return _unic


def unghiManualPermis():
	try:
		from Components.config import config
		return bool(config.usage.hds_motor_unghi_manual.value)
	except (AttributeError, ImportError):
		return False


def _cfg(nume, implicit):
	"""a delay from config.sec (same values as kernel, NimManager.py:1003-1064)"""
	try:
		from Components.config import config
		return int(getattr(config.sec, nume).value)
	except Exception:
		return implicit


def gradeScurt(orbital):
	"""19.2°E / 5.0°W from kernel position (0..3599), in menu language ("5.0°W" in English, Components/HdsGrade.py);
	for display only"""
	if orbital is None or orbital < 0:
		return ""
	return HdsGrade.pozitie(DishMath.orbitalToDegrees(orbital))


def satelitText(orbital):
	nume = T.numeSatelit(orbital)
	return "%s %s" % (gradeScurt(orbital), nume) if nume else gradeScurt(orbital)


def _scrieSemn(cale):
	nou = cale + ".nou"
	with open(nou, "w", encoding="utf-8") as f:
		f.write("limitele motorului au fost oprite din Rotirea antenei\n")
	os.replace(nou, cale)


def _stergeSemn(cale):
	try:
		os.remove(cale)
	except OSError:
		pass


def N_(text):
	"""marker for xgettext (--keyword=N_), no effect; text is translated at use"""
	return text


# ------------------------------------------------------------------ what the receiver sent about limits
#
# Motor DiSEqC 1.2 does not respond (commands go in one direction, limits stay in the motor), so the limit state cannot be
# read from it. The receiver remembers what it sent: the last command about limits (with time and, at individual
# startups, why) and when it set the east and west limit (with antenna position, when it knows it). The file is written
# only on a limit command (rarely), in .nou and then os.replace; it is read once, at the first request.
FISIER_LIMITE = "/etc/enigma2/hds-motor-limite.json"
# below this time (1.1.2020) the receiver clock is not set yet: time is not stored
ORA_VALIDA_DE_LA = 1577836800
# commands remembered; all except limite_oprite leave limits enabled (memorization and east/west limits enable
# them: specification DiSEqC 1.2 and 6A 00 sent by us after them)
COMENZI_LIMITE = ("limite_pornite", "limite_oprite", "limita_est", "limita_vest", "memoreaza")
CAUZE_LIMITE = ("", "iesire", "ramase_oprite", "cedare")
_COMANDA_TEXT = {
	"limite_pornite": N_("Pornește limitele"),
	"limite_oprite": N_("Oprește limitele"),
	"limita_est": N_("Limita de est este aici"),
	"limita_vest": N_("Limita de vest este aici"),
	"memoreaza": N_("Memorează aici poziția"),
}
_CAUZA_TEXT = {
	"iesire": N_("trimisă singură la ieșire"),
	"ramase_oprite": N_("trimisă singură: rămăseseră oprite"),
	"cedare": N_("trimisă singură la cedarea tunerului"),
}

_limite = None
_limiteInCurs = False


def _oraValida(ora):
	try:
		ora = int(ora)
	except (TypeError, ValueError):
		return None
	return ora if ora >= ORA_VALIDA_DE_LA else None


def _curataLimite(v):
	r = {}
	u = v.get("ultima")
	if isinstance(u, dict) and u.get("comanda") in COMENZI_LIMITE:
		r["ultima"] = {"comanda": u["comanda"], "cauza": u.get("cauza") if u.get("cauza") in CAUZE_LIMITE else "",
			"ora": _oraValida(u.get("ora"))}
	for parte in ("est", "vest"):
		p = v.get(parte)
		if isinstance(p, dict):
			try:
				orbital = int(p.get("orbital", -1))
			except (TypeError, ValueError):
				orbital = -1
			r[parte] = {"ora": _oraValida(p.get("ora")), "orbital": orbital if 0 <= orbital < 3600 else -1}
	return r


def _citesteLimite():
	rezultat = {}
	try:
		with open(FISIER_LIMITE, encoding="utf-8") as f:
			date = json.load(f)
		for cheie, v in (date.get("sloturi") or {}).items():
			if isinstance(v, dict):
				rezultat[str(cheie)] = _curataLimite(v)
	except (IOError, OSError):
		pass
	except Exception as e:
		T.jurnal("jurnalul limitelor e stricat, il ignor: %r" % (e,))
	return rezultat


def limiteCitite():
	"""Full history for commands; does not publish a temporary dictionary while reading."""
	global _limite
	if _limite is None:
		date = _citesteLimite()
		# Another read might be ready already, and a command might have updated the history in the meantime.
		if _limite is None:
			_limite = date
	return _limite


def _limitePentruInfo():
	"""The indicator does not wait for the first disk read; commands use limiteCitite."""
	global _limiteInCurs
	if _limite is not None:
		return _limite
	if threading.current_thread() is not threading.main_thread():
		return limiteCitite()
	if not _limiteInCurs:
		_limiteInCurs = True
		def citeste():
			global _limiteInCurs
			try:
				limiteCitite()
			finally:
				_limiteInCurs = False
		try:
			import _thread
			_thread.start_new_thread(citeste, ())
		except Exception as e:
			_limiteInCurs = False
			T.jurnal("citirea istoricului limitelor: %s" % type(e).__name__)
	return _limite if _limite is not None else {}


def _scrieLimite():
	nou = FISIER_LIMITE + ".nou"
	try:
		with open(nou, "w", encoding="utf-8") as f:
			json.dump({"versiune": 1, "sloturi": limiteCitite()}, f, sort_keys=True)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, FISIER_LIMITE)
		return True
	except Exception as e:
		T.jurnal("jurnalul limitelor nu a putut fi scris: %r" % (e,))
		try:
			os.remove(nou)
		except OSError:
			pass
		return False


def noteazaLimite(slot, comanda, cauza="", orbital=None):
	"""a limit command that left for the motor; `orbital` = antenna position when a limit is set (None =
	unknown). Returns True if written to disk. An error here does not reach the command."""
	if comanda not in COMENZI_LIMITE:
		return False
	try:
		ora = _oraValida(T.acumPerete())
		r = limiteCitite().setdefault(str(slot if slot is not None else -1), {})
		r["ultima"] = {"comanda": comanda, "cauza": cauza if cauza in CAUZE_LIMITE else "", "ora": ora}
		if comanda in ("limita_est", "limita_vest"):
			r["est" if comanda == "limita_est" else "vest"] = {"ora": ora,
				"orbital": orbital if orbital is not None and 0 <= orbital < 3600 else -1}
		T.jurnal("limite: %s%s" % (comanda, (" (%s)" % cauza) if cauza else ""))
		return _scrieLimite()
	except Exception as e:
		T.jurnal("jurnalul limitelor: %r" % (e,))
		return False


_semnLimiteLacat = threading.Lock()
_semnLimiteCitit = {"cale": None, "cand": None, "valoare": None, "ocupat": False}


def _semnLimiteInfo():
	# Only the indicator uses this photo. Command guard reads the flag directly.
	cale = FISIER_LIMITE_OPRITE
	if threading.current_thread() is not threading.main_thread():
		return os.path.exists(cale)
	with _semnLimiteLacat:
		m = _semnLimiteCitit
		valoare = m["valoare"] if m["cale"] == cale else None
		if m["cale"] == cale and m["cand"] is not None and 0 <= time.monotonic() - m["cand"] < 1.0:
			return valoare
		if not m["ocupat"]:
			m["ocupat"] = True
			def citeste():
				try:
					v = os.path.exists(cale)
				except Exception:
					v = None
				with _semnLimiteLacat:
					m.update(cale=cale, cand=time.monotonic(), valoare=v, ocupat=False)
			try:
				import _thread
				_thread.start_new_thread(citeste, ())
			except Exception:
				m["ocupat"] = False
		return valoare


def limiteInfo(slot=None, stare="necunoscut"):
	"""What the receiver knows about the motor limits on `slot` (None or -1: the motor with the newest remembered
	command). `stare` = status from this interface startup (ComenziMotor.limits); when "unknown", the status comes from
	the last remembered command. Returns {"status", "last", "cause", "time", "east", "west"}; east/west = {time, orbital}
	or None (not set by this receiver)."""
	toate = _limitePentruInfo()
	if slot is not None and slot >= 0:
		# only this tuner's motor: another motor's limits are not its own
		r = toate.get(str(slot))
	else:
		r = max(toate.values(), key=lambda v: (v.get("ultima") or {}).get("ora") or 0) if toate else None
	r = r or {}
	u = r.get("ultima") or {}
	if stare not in ("pornite", "oprite"):
		semn = _semnLimiteInfo()
		if semn is True:
			# M3 flag is written before command 63, log after it: a crash between them leaves limits disabled
			stare = "oprite"
		elif semn is False and u.get("comanda"):
			stare = "oprite" if u["comanda"] == "limite_oprite" else "pornite"
	return {"stare": stare if stare in ("pornite", "oprite") else "necunoscut", "ultima": u.get("comanda") or "",
		"cauza": u.get("cauza") or "", "ora": u.get("ora"), "est": r.get("est"), "vest": r.get("vest")}


def oraText(ora):
	"""dd.mm.yyyy hh:mm (day, month, year, local time); without set time (receiver clock not set then): "unknown time\""""
	if not ora:
		return _("ora necunoscută")
	return time.strftime("%d.%m.%Y %H:%M", time.localtime(ora))


def limiteTexte(info):
	"""Limit texts, same on TV and web: {"short" (band on TV), "status", "east", "west",
	"note"}."""
	comanda = _(_COMANDA_TEXT[info["ultima"]]) if info["ultima"] in _COMANDA_TEXT else ""
	if comanda and info["cauza"] in _CAUZA_TEXT:
		comanda = "%s (%s)" % (comanda, _(_CAUZA_TEXT[info["cauza"]]))
	ora = oraText(info["ora"])
	if info["stare"] == "oprite":
		scurt = _("Limitele sunt oprite. Pornesc singure la ieșire.")
		stare = _("Limitele: oprite. Ultima comandă trimisă de acest receptor: %s, %s. Pornesc singure la ieșire.") % (
			comanda or _("Oprește limitele"), ora)
	elif info["stare"] == "pornite" and comanda:
		scurt = _("Limite: pornite, ultima comandă %s") % (time.strftime("%d.%m %H:%M", time.localtime(info["ora"]))
			if info["ora"] else _("ora necunoscută"))
		stare = _("Limitele: pornite. Ultima comandă trimisă de acest receptor: %s, %s.") % (comanda, ora)
	elif info["stare"] == "pornite":
		scurt = _("Limite: pornite")
		stare = _("Limitele: pornite.")
	else:
		scurt = _("Limite: nu se știe")
		stare = _("Limitele: nu se știe. Acest receptor nu a trimis încă nicio comandă despre limite.")
	rez = {"scurt": scurt, "stare": stare,
		"nota": _("Motorul nu poate spune receptorului dacă limitele sunt pornite: aici e ce a trimis acest receptor.")}
	# short rows on TV ("Limits" window): East: set <dd.mm.yyyy hh:mm>, antenna at 30.0°E
	for parte, eticheta in (("est", N_("Est: %s")), ("vest", N_("Vest: %s"))):
		p = info.get(parte)
		if not p:
			valoare = _("nepusă de acest receptor")
		elif p.get("orbital", -1) >= 0:
			valoare = _("pusă %s, antena pe %s") % (oraText(p.get("ora")), gradeScurt(p["orbital"]))
		else:
			valoare = _("pusă %s") % oraText(p.get("ora"))
		rez[parte + "_scurt"] = _(eticheta) % valoare
	for parte, fara, cu, cu_loc in (
			("est", N_("Limita de est: nepusă de acest receptor."), N_("Limita de est: pusă de acest receptor, %s."),
				N_("Limita de est: pusă de acest receptor, %s, cu antena pe %s.")),
			("vest", N_("Limita de vest: nepusă de acest receptor."), N_("Limita de vest: pusă de acest receptor, %s."),
				N_("Limita de vest: pusă de acest receptor, %s, cu antena pe %s."))):
		p = info.get(parte)
		if not p:
			rez[parte] = _(fara)
		elif p.get("orbital", -1) >= 0:
			rez[parte] = _(cu_loc) % (oraText(p.get("ora")), gradeScurt(p["orbital"]))
		else:
			rez[parte] = _(cu) % oraText(p.get("ora"))
	return rez


def satelitiAliniere(slot):
	"""Suggest the strongest previously received USALS position. Never move on a suggestion."""
	from Components import HdsLocul, HdsIstoricSemnal
	sats = [(o, name) for o, name in T.satelitiPrimiti(slot) if HdsLocul.cereLoc(slot, o)]
	history = HdsIstoricSemnal.istoric()
	best, score = None, (-1, -1, -1)
	for orbital, name in sats:
		entry = history.pozitie(orbital)
		if entry and (entry[3] >= 0 or entry[4] >= 0):
			quality = (entry[3], entry[4], entry[1])
			if quality > score:
				best, score = orbital, quality
	return sats, best


class ComenziMotor(object):
	def __init__(self):
		self.stare = "liber"
		self.slot = None
		self.stapan = None
		self.tuner = None
		self.limite = "necunoscut"
		self.pas_index = 0
		self.pozitie_stiuta = None
		self.pozitie_estimata = None
		self._amprenta_pozitiei = None
		self.referinta = None
		self.miscare = None
		self.ultima_miscare = None
		self.mesaj = ""
		self.mesaj_la = 0.0
		self.eroare = False
		self._nucleu_pana = 0.0
		self._tensiune_motor = False
		self._t_secv = None
		self._dupa = None
		self._t_plafon = None
		self._t_reacord = None
		self._t_paza = None
		self._t_nucleu = None
		self._t_asteptare = None
		self._asteapta = None
		self._dupa_oprire = None
		self._la_standby = False
		self._mesaj_eliberare = None
		self._mesaj_dupa_oprire = None
		self._erori_la_rand = 0
		self._trebuie_update = False
		self._web_mentine = 0.0
		self._web_ultima = 0.0
		self._semnal = None
		self._semnal_la = -10.0
		self._signal_history = SignalDetails.History()
		self._signal_tp = None
		self._masca_legata = None
		self._standby_legat = False
		self._asteptare_pana = 0.0
		# program stopped by us, left ownerless after a release and its guard
		self._program_datorat = None
		self._t_datorat = None
		# motor trace: who requested the current command and what ("screen"/"web", action), told to kernel right
		# before each command (_announce); _what_stop = why the stop leaves (a key, limit, silent page, release)
		self._cerere = None
		self._ce_oprire = "oprire"
		# automatic fine tuning (Components/HdsMotorReglajFin.py, key 5): search in progress, its text (progress
		# or result, kept until next command) and successful tunes, after which the search knows a step
		# finished with the reference tune back
		self._reglaj = None
		self.reglaj_text = ""
		self.reglaj_eroare = False
		# Only an improved result in opt-in mode can offer a numbered store action.
		self.reglaj_propune = None
		self._propuneri = 0
		self._reper_apoi = None
		self._aliniere = None
		self._acorduri_reusite = 0
		self._leagaStandby()

	# ------------------------------------------------------------------ messages and status

	def _spune(self, text, eroare=False):
		self.mesaj = text
		self.mesaj_la = T.acum()
		self.eroare = eroare
		if text:
			T.jurnal(text if not eroare else "eroare: %s" % text)

	def seMisca(self):
		return self.stare in ("misca_manual", "misca_nucleu")

	def ocupat(self):
		return self.stare in ("pregatire", "trimite", "oprire", "eliberare")

	def alegeSlot(self, slot):
		"""tuner with chosen motor (when there are several); only while not taken"""
		if self.tuner is not None:
			return False
		if slot in [s for s, _n in T.tunereCuMotor()]:
			self.slot = slot
			return True
		return False

	def _slotAles(self):
		cu_motor = [s for s, _n in T.tunereCuMotor()]
		if self.slot in cu_motor:
			return self.slot
		return cu_motor[0] if cu_motor else None

	def pasCurent(self):
		return PASI[self.pas_index]

	# ------------------------------------------------------------------ cronometre

	def _dupaMs(self, ms, functie):
		"""next step of the sequence, on a single eTimer"""
		self._dupa = functie
		if self._t_secv is None:
			self._t_secv = T.cronometru(self._bateSecv)
		self._t_secv.start(max(1, int(ms)), True)

	def _bateSecv(self):
		functie, self._dupa = self._dupa, None
		if functie is not None:
			self._sigur(functie)

	def _anuleazaNit(self):
		proba = getattr(self, "_nit", None)
		if proba is not None:
			self._nit = None
			proba.anuleaza()

	def _anuleazaSecv(self):
		self._anuleazaNit()
		self._dupa = None
		if self._t_secv is not None:
			self._t_secv.stop()

	def _sigur(self, functie):
		"""any exception in the sequence: stop attempted, text on screen, nothing exited from mode"""
		try:
			functie()
		except Exception as e:
			T.jurnal("exceptie in secventa: %r" % (e,))
			self._laEroare(None)

	def _pornestePlafon(self, secunde):
		if self._t_plafon is None:
			self._t_plafon = T.cronometru(self._laPlafon)
		self._t_plafon.start(max(1, int(secunde * 1000)), True)

	def _opresteCronometre(self):
		self._anuleazaSecv()
		for t in (self._t_plafon, self._t_nucleu, self._t_asteptare):
			if t is not None:
				t.stop()
		self._anuleazaReacord()

	def _anuleazaReacord(self):
		self._tinta_reacord = None
		if self._t_reacord is not None:
			self._t_reacord.stop()

	# ------------------------------------------------------------------ frontend

	def _fe(self):
		return self.tuner.frontend if self.tuner is not None else None

	def _tonOprit(self):
		from enigma import iDVBFrontend
		self._fe().setTone(iDVBFrontend.toneOff)

	def _tensiuneaMotorului(self):
		"""18 V when kernel rotates this tuner's motor on 18 V (without current measurement, without Unicable;
		lib/dvb/hdsrotire.h), otherwise 13 V, like branch with measurement and like an image without hdsRotireLa18V function"""
		from enigma import iDVBFrontend
		try:
			if int(T.controlSec().hdsRotireLa18V(self.slot)) == 1:
				return iDVBFrontend.voltage18
		except Exception:
			pass
		return iDVBFrontend.voltage13

	def _puneTensiuneaMotorului(self):
		self._fe().setVoltage(self._tensiuneaMotorului())

	def _anunta(self, ce=None):
		"""Motor trace (lib/dvb/hdsurmamotor.cpp): kernel finds out who requests the command leaving now, "<who>:
		motor <action>" (who = screen or web, the one who requested it; action given or last requested)."""
		stapan, cerut = self._cerere or (None, "comanda")
		T.anuntaCererea("%s: motor %s" % (stapan or self.stapan or "ecran", ce or cerut))

	def _trimiteOcteti(self, octeti, ce=None):
		"""a DiSEqC message; returns 0 if driver received it. `what` = action told to motor trace (default is the requested
		one, _request)"""
		if not DishMath.isAllowed(octeti):
			T.jurnal("comanda refuzata de paza: %s" % DishMath.toHex(octeti))
			return -1000
		if T.lacatProba() and not DishMath.isSafeOnly(octeti):
			T.jurnal("lacatul de proba a oprit comanda %s" % DishMath.toHex(octeti))
			return -1001
		self._anunta(ce)
		from enigma import eDVBDiseqcCommand
		cmd = eDVBDiseqcCommand()
		cmd.setCommandString(DishMath.toHex(octeti))
		rez = self._fe().sendDiseqc(cmd)
		try:
			rez = int(rez or 0)
		except Exception:
			rez = -1
		T.jurnal("DiSEqC %s pe tunerul %s: %s" % (DishMath.toHex(octeti), T.numeTuner(self.slot), "primita" if rez == 0 else "cod %d" % rez))
		return rez

	def _nucleulLucreaza(self):
		"""True while it is possible the kernel sequence started by one of our tunes is still running (revision M1)"""
		if T.acum() >= self._nucleu_pana:
			return False
		if self.tuner is not None and self.tuner.stareAcord() not in ("TUNING", ""):
			self._nucleu_pana = 0.0
			return False
		return True

	def _candNucleulLiber(self, functie):
		if not self._nucleulLucreaza():
			functie()
			return
		self._dupaMs(100, lambda: self._candNucleulLiber(functie))

	def _acorda(self, tp, fara_motor):
		if getattr(self, "_nit", None) is not None:
			self._anuleazaNit()
		if self._signal_tp != tp:
			self._signal_history.reset()
			self._varf_semnal_db = None
			self._signal_tp = dict(tp) if tp is not None else None
		ok = self.tuner.acorda(tp, fara_motor)
		self._tensiune_motor = False
		self._nucleu_pana = T.acum() + ASTEPTARE_SECVENTA_S
		self._semnal = None
		if ok:
			self._acorduri_reusite += 1
		return ok

	def _verificaNit(self, tinta, dupa):
		# Never keep a demux or an Enigma object on the reader thread.
		self._anuleazaNit()
		if tinta is None or not self._receptieConfirmata():
			self.pozitie_stiuta = None
			dupa(False, None)
			return
		tuner, slot, ref = self.tuner, self.slot, self.referinta
		proba = self._nit = T.CitireOrbital(T.demuxMotor(tuner.luare))

		def verifica():
			if self._nit is not proba:
				return
			if self.tuner is not tuner or self.slot != slot or self.referinta is not ref:
				self._anuleazaNit()
				return
			locked = self._receptieConfirmata()
			if locked and not proba.gata:
				self._dupaMs(150, verifica)
				return
			self._anuleazaNit()
			real = proba.orbital if locked else None
			if real is not None and real != tinta:
				# Here nothing confirms but the tables of the very position (a stored position is written in the motor); not clear = not confirmed, not forgotten.
				from Components.HdsMotorPozitie import pozitieDinTabele
				citit, real = real, pozitieDinTabele(real, tinta, ref if (ref or {}).get("orbital_position") == tinta else None, False)
				if real is None:
					T.jurnal("motor NIT: tuner=%s target=%s tables=%s: not clear, the position stays" % (slot, tinta, citit))
			self.pozitie_stiuta = tinta if real == tinta else None
			self._amprenta_pozitiei = T.amprentaReferinte(slot) if real == tinta else None
			if real is not None and real != tinta:
				self._uitaPozitia()
			T.jurnal("motor NIT: tuner=%s target=%s received=%s" % (slot, tinta, real))
			dupa(locked, real)

		verifica()

	def _motivNit(self, tinta, real):
		if real is None:
			return _("NIT nu confirmă poziția antenei.")
		return _("Ai ales %(tinta)s, dar semnalul primit este de la %(real)s.") % {
			"tinta": satelitText(tinta), "real": satelitText(real)}

	def _comanda(self, octeti, porneste_motorul, apoi, ce=None, tinta=None):
		"""tone off, 25 ms (spec 4.2 p. 8, sec.cpp:740-745), motor voltage and 500 ms only for commands starting
		the motor (like branch without current measurement from sec.cpp: 18 V when kernel rotates motor on 18 V, otherwise
		13 V), then the message. Voltage remains until reference tune after stop. Called only with kernel free."""
		self._anuleazaReacord()
		self._anuleazaNit()
		self.stare = "trimite"
		store = len(octeti) == 4 and list(octeti[:3]) == [0xE0, 0x31, 0x6A] and octeti[3] != 0

		def trimite():
			# Recheck the frontend after the tone delay. 6A00 only enables limits.
			if store and not self._receptieConfirmata():
				self.pozitie_stiuta = None
				self._spune(_("Poziția nu a fost memorată. Așteaptă recepția stabilă pe satelitul ales."), eroare=True)
				self._laSfarsitDeComanda(reacord=True)
				return
			rez = self._trimiteOcteti(octeti, ce)
			if rez != 0:
				self._laEroare(rez)
				return
			if porneste_motorul:
				try:
					from Components import HdsAfisaj
					HdsAfisaj.motorPornit()
				except Exception:
					pass
			apoi()

		def dupa_ton():
			if porneste_motorul and not self._tensiune_motor:
				self._puneTensiuneaMotorului()
				self._tensiune_motor = True
				self._dupaMs(_cfg("delay_after_voltage_change_before_motor_command", 500), trimite)
			else:
				trimite()

		def continua(locked, real):
			if store and (real is None or real != tinta):
				motiv = self._motivNit(tinta, real) if locked else _("Așteaptă recepția stabilă pe satelitul ales.")
				self._spune(_("Poziția nu a fost memorată. %s") % motiv, eroare=True)
				self._laSfarsitDeComanda(reacord=True)
				return
			self._tonOprit()
			self._dupaMs(_cfg("delay_after_continuous_tone_disable_before_diseqc", 25), dupa_ton)

		if store:
			# Read before disabling 22 kHz, otherwise high-band tables disappear.
			if tinta is None:
				tinta = (getattr(self, "referinta", None) or {}).get("orbital_position")
			self._verificaNit(tinta, continua)
		else:
			continua(False, None)

	# ------------------------------------------------------------------ available / tuner acquisition

	def motivIndisponibil(self):
		motiv = T.motivIndisponibil()
		if motiv:
			return motiv
		slot = self._slotAles()
		if self.tuner is None and slot is not None and T.inregistrarePeAntena(slot):
			return _("O înregistrare folosește acum antena. Comenzile pornesc după ce se termină.")
		return None

	def _cere(self, stapan, lucru, ce="comanda", pastreaza_reglaj=False):
		"""starts `lucru` (a chain of commands) when the tuner is acquired and the kernel is free; `ce` = action, for
		motor tracking; `pastreaza_reglaj`: fine-tuning text remains (the single memorization at its end)"""
		self._reper_apoi = None
		motiv = self.motivIndisponibil()
		if motiv:
			self._spune(motiv)
			return False, motiv
		if self._aliniere:
			SignalDetails.tone(0, False)
			self._aliniere = None
		self._cerere = (stapan or "ecran", ce)
		self.reglaj_propune = None
		if ce != "reglaj fin" and not pastreaza_reglaj:
			self.reglaj_text = ""
		if stapan == "web":
			self._web_ultima = T.acum()
		if self.stapan is None:
			self.stapan = stapan
		self.eroare = False
		self._asteapta = lucru
		if self.tuner is None:
			if self.stare == "pregatire":
				return True, ""
			return self._ia()
		if self.stare == "pregatire":
			# tuner or kernel sequence is awaited: new command replaces the deferred one
			return True, ""
		self._anuleazaReacord()
		if self._nucleulLucreaza():
			self.stare = "pregatire"
		self._candNucleulLiber(self._ruleazaAmanata)
		return True, ""

	def _ruleazaAmanata(self):
		"""starts deferred command; each chain sets its own status (send, move_...)"""
		lucru, self._asteapta = self._asteapta, None
		self.stare = "gata"
		self._erori_la_rand = 0
		if lucru is not None:
			self._sigur(lucru)

	def _tastaInMiscare(self, pas_est=None, stapan=None):
		"""(True, result) if key was used for stop or ignored. While motor moves or command leaves, any
		command key just stops; only exception is another step in same direction. While stop is sent
		or tuner returned, command keys do nothing (new command given after stop). While automatic
		fine tune runs, any command stops it (and motor, if on a step)."""
		self._reper_apoi = None
		if self.reglajInCurs():
			self._cerere = (stapan or "ecran", "oprire")
			return True, self._opresteReglaj()
		if self.stare in ("oprire", "eliberare"):
			return True, (True, "")
		if self.seMisca():
			m = self.miscare or {}
			if pas_est is not None and self.stare == "misca_manual" and m.get("tip") == "pas" and m.get("est") == bool(pas_est):
				self._cerere = (stapan or "ecran", "pas")
				return True, self._incaUnPas(pas_est)
			self._cerere = (stapan or "ecran", "oprire")
			return True, self._opresteLaTasta()
		if self.stare == "trimite":
			self._cerere = (stapan or "ecran", "oprire")
			return True, self._opresteLaTasta()
		return False, None

	def ia(self, stapan):
		"""taking tuner without any command (web page, after confirmation)"""
		if self.tuner is not None:
			return True, ""
		return self._cere(stapan, lambda: None)

	def _ia(self):
		slot = self._slotAles()
		secunde = T.secundePanaLaInregistrare()
		if secunde is not None and secunde <= INREGISTRARE_REFUZ_S:
			text = _("Peste mai puțin de un minut pornește o înregistrare. Comenzile motorului nu pornesc acum.")
			self._asteapta = None
			self.stapan = None
			self._spune(text)
			return False, text
		self.slot = slot
		self.stare = "pregatire"
		# User command takes precedence, as in OE-Alliance: rotation started automatically for the current channel (zap,
		# automatic restore) no longer delays it. Previously, it waited for the full kernel time (without signal 360 s, resumed at
		# every zap and every restore attempt), and the user only saw "Antenna still moving to..." (assistance 866218, Ustym 4K PRO,
		# DiSEqC 1.2, 14.11.2026). Tuner acquisition stops the channel, and our tuning without a motor command replaces the kernel
		# sequence (frontend.cpp tune(): setRotorMoving(false), new sequence); the user command then goes to the motor.
		sec = T.controlSec()
		try:
			miscand = sec is not None and sec.hdsRotorMovingSlot() == slot
		except Exception:
			miscand = False
		if miscand:
			try:
				tinta = sec.hdsRotorToOrbital(slot)
			except Exception:
				tinta = -1
			T.jurnal("comanda data de om opreste rotirea pornita pentru program (spre %s)" % (satelitText(tinta) or "?"))
		self._iaAcum()
		return True, ""

	def _iaAcum(self):
		self.pozitie_estimata = None
		slot = self.slot
		# program transponder is read before LuareTuner stops it
		tp_program, semnal = T.programPeTuner(slot)
		self.pozitie_stiuta = None
		if tp_program is not None and semnal:
			from Components.HdsMotorPozitie import orbitalReceptionat
			self.pozitie_stiuta = orbitalReceptionat(slot)
			if self.pozitie_stiuta is None:
				self.pozitie_estimata = dict(slot=slot, origine=tp_program["orbital_position"],
					pasi=0, manual_s=0.0, amprenta=T.amprentaReferinte(slot))
		self._amprenta_pozitiei = T.amprentaReferinte(slot) if self.pozitie_stiuta is not None else None
		if self.referinta is None:
			self.referinta = tp_program
		self.tuner = T.TunerMotor(slot, la_cedare=self.cedeaza)
		self._predaProgramulDatorat()
		secunde = T.secundePanaLaInregistrare()
		if secunde is not None and secunde <= INREGISTRARE_AVERTISMENT_S:
			self._spune(_("Peste %d minute pornește o înregistrare. Comenzile se opresc atunci singure.") % max(1, int(secunde // 60)))
		self.tuner.ia(lambda ok, motiv: self._sigur(lambda: self._tunerLuat(ok, motiv)))

	def _tunerLuat(self, ok, motiv=""):
		if self.tuner is None:
			return
		if not ok:
			# LuareTuner has already put the program back
			self._asteapta = None
			self._elibereazaTot(pune_programul=False)
			if motiv == "inregistrare":
				self._spune(_("O înregistrare folosește acum antena. Comenzile pornesc după ce se termină."))
			else:
				self._spune(_("Tunerul cu motor e folosit de altcineva (o transmisie în rețea sau o extensie)."))
			return
		T.jurnal("tunerul %s luat pentru comenzile motorului" % T.numeTuner(self.slot))
		self._leagaMasca()
		self._pornestePaza()
		# text is chosen before release: _releaseAll clears the reference, and after it, the text "no transponder"
		# always remained, even when the kernel refused tuning (assistance 457322, GigaBlue Quad 4K Pro, 15.11.2026)
		if self.referinta is not None:
			text = None if self._acorda(self.referinta, True) else \
				_("Tunerul nu a putut fi pregătit pe %s.") % satelitText(self.referinta["orbital_position"])
		else:
			self.referinta, text = self._pregatesteReferinta()
		if text is not None:
			self._asteapta = None
			self._elibereazaTot(pune_programul=True)
			self._spune(text, eroare=True)
			return
		self._candNucleulLiber(self._dupaLuare)

	def _candidatiReferinta(self):
		"""orbitals from which reference is chosen when program was not on tuner with motor: last kernel target,
		position known by kernel, then tuner satellites in order from satellites.xml"""
		sec = T.controlSec()
		candidati = []
		for nume in ("hdsRotorToOrbital", "hdsKnownRotorPosition"):
			try:
				valoare = int(getattr(sec, nume)(self.slot))
				if valoare >= 0:
					candidati.append(valoare)
			except Exception:
				continue
		return candidati + [o for o, _n in T.sateliti(self.slot)]

	def _pregatesteReferinta(self):
		"""(transponder, None) with tuning without motor enabled on reference, or (None, text for user). Reference is the first
		candidate the kernel has (T.primitDeNucleu), with a good transponder, on which the kernel receives tuning; upon refusal,
		it moves to the next, at most REFERINTA_INCERCARI. Assistance 457322 (UK, 15.11.2026): the first satellite in
		satellites.xml was 180,0E C-band, below the horizon (from d45ed988b the kernel no longer has it) and, with a universal
		LNB, with intermediate frequency outside the tuner (sec.cpp canTune, 900-2200 MHz); tuning was refused, neither
		voltage nor DiSEqC left, so LEFT and RIGHT did not move the motor when tuner A was not running a program. A refused
		tuning does not touch the tuner (kernel responds immediately)."""
		refuzat = None
		incercari = 0
		vazute = set()
		for orbital in self._candidatiReferinta():
			if orbital in vazute or not T.primitDeNucleu(self.slot, orbital):
				continue
			vazute.add(orbital)
			tp = T.alegeTransponder(T.transpondereBune(orbital, self.slot))
			if not tp:
				continue
			if self._acorda(tp, True):
				return tp, None
			if refuzat is None:
				refuzat = orbital
			incercari += 1
			if incercari >= REFERINTA_INCERCARI:
				break
		if refuzat is not None:
			return None, _("Tunerul nu a putut fi pregătit pe %s.") % satelitText(refuzat)
		return None, self._textFaraReferinta()

	def _textFaraReferinta(self):
		"""why reference does not exist: when kernel has none of the tuner's satellites (USALS, all below horizon or antenna
		location not established), location reason (existing text of "Go to satellite", HdsLocul.refuzUsals);
		otherwise lack of transponders"""
		candidati = self._candidatiReferinta()
		if candidati and not any(T.primitDeNucleu(self.slot, o) for o in candidati):
			refuz = T.refuzFaraLoc(self.slot, candidati[0])
			if refuz:
				return refuz
		return _("Pentru satelitul ales nu există niciun transponder în lista de sateliți, deci receptorul nu are ce acorda.")

	def _dupaLuare(self):
		self.stare = "gata"
		if os.path.exists(FISIER_LIMITE_OPRITE):
			# M3: limits remained disabled (enigma2 crashed or power lost between 63 and 6A 00)
			def gata():
				_stergeSemn(FISIER_LIMITE_OPRITE)
				self.limite = "pornite"
				noteazaLimite(self.slot, "limite_pornite", "ramase_oprite")
				self._spune(_("Limitele au rămas oprite la ultima folosire; le-am pornit."))
				self._laSfarsitDeComanda(reacord=True)
			self._comanda(DishMath.limitsOn(), False, gata, ce="limite pornite (ramase oprite)")
			return
		self._laSfarsitDeComanda(reacord=False)

	def _laSfarsitDeComanda(self, reacord):
		"""command finished (without movement): deferred command, if any, otherwise tune back (tone was turned off)"""
		self.stare = "gata"
		if self._asteapta is not None:
			self._candNucleulLiber(self._ruleazaAmanata)
			return
		if reacord:
			self._programeazaReacord()
		elif self._dupa_oprire is not None:
			urmatorul, self._dupa_oprire = self._dupa_oprire, None
			urmatorul()

	def _programeazaReacord(self):
		"""reference tune back, so the read signal is true (tone and voltage were ours). Any new
		command cancels it (revision M1)."""
		if self._dupa_oprire is not None:
			urmatorul, self._dupa_oprire = self._dupa_oprire, None
			urmatorul()
			return
		if self._t_reacord is None:
			self._t_reacord = T.cronometru(lambda: self._sigur(self._reacordeaza))
		self._t_reacord.start(_cfg("delay_after_motor_stop_command", 500), True)

	def _reacordeaza(self):
		if self.tuner is None or self.stare != "gata" or self.referinta is None:
			return
		if not self._acorda(self.referinta, True):
			self._spune(_("Tunerul nu a putut fi pregătit pe %s.") % satelitText(self.referinta["orbital_position"]), eroare=True)
		else:
			self._erori_la_rand = 0
			tinta = getattr(self, "_tinta_reacord", None)
			if tinta is not None and tinta >= 0:
				self._asteaptaPozitie(tinta, T.acum() + 8)

	def _asteaptaPozitie(self, tinta, termen):
		if self._tinta_reacord != tinta or self.tuner is None or self.stare != "gata":
			return
		if self.tuner.stareAcord() == "TUNING" and T.acum() < termen:
			self._dupaMs(200, lambda: self._asteaptaPozitie(tinta, termen))
			return
		self._tinta_reacord = None
		self._verificaNit(tinta, lambda locked, real: self._sosireNit(tinta, locked, real))

	# ------------------------------------------------------------------ manual movements

	def _pornesteMiscare(self, tip, est, octeti, plafon_s, la=-1, cmd=-1, pozitie=None, stapan=None):
		anterioara = getattr(self, "pozitie_estimata", None)
		amprenta = T.amprentaReferinte(self.slot)
		if self.pozitie_stiuta is not None and getattr(self, "_amprenta_pozitiei", amprenta) == amprenta:
			anterioara = {"slot": self.slot, "origine": self.pozitie_stiuta, "pasi": 0, "manual_s": 0.0, "amprenta": amprenta}
		if anterioara and anterioara.get("amprenta") != amprenta:
			anterioara = None
		if tip not in ("pas", "continuu") or (anterioara and anterioara.get("slot") != self.slot):
			anterioara = None
		self.pozitie_estimata = None
		if self.tuner is not None:
			# The signal prior to movement is no longer valid (slow read pause, HdsMotorTuner.TunerMotor.signal)
			self.tuner._ultimul_semnal = None
		sec = T.controlSec()
		de_la = self.pozitie_stiuta if self.pozitie_stiuta is not None else -1
		self._uitaPozitia()
		try:
			# hdsNoteRotorMovement before setRotorMoving: otherwise the timer for an old movement resumes (sec.cpp:1528-1538)
			sec.hdsNoteRotorMovement(self.slot, de_la, la, cmd, 0, int(plafon_s + 0.999))
			sec.setRotorMoving(self.slot, True)
		except Exception as e:
			T.jurnal("starea miscarii nu a putut fi notata: %r" % (e,))
		self.pozitie_stiuta = None
		if self.mesaj and T.acum() - self.mesaj_la > 1.0:
			# An old message ("Motor stopped") would be misleading while a new movement is in progress; the current one (under a
			# second, e.g., limits enabled upon tuner acquisition) remains
			self._spune("")
		self.miscare = {"tip": tip, "est": est, "octeti": list(octeti), "pornit": T.acum(), "plafon_s": float(plafon_s),
			"la": la, "pozitie": pozitie, "stapan": stapan or self.stapan,
			"estimare_inainte": dict(anterioara) if anterioara else None,
			"pasi": (256 - octeti[-1]) * (1 if est else -1) if tip == "pas" else 0}
		self.stare = "misca_manual"
		self._pornestePlafon(plafon_s)

	def _uitaPozitia(self):
		"""After a manual movement, the core no longer knows the antenna position (sec.cpp:735): we forget it so that the next
		tune command is resent. Without the core function (old image): sec.update() only once, on exit (revision m5f)."""
		sec = T.controlSec()
		try:
			sec.hdsForgetRotorPosition(self.slot)
		except AttributeError:
			self._trebuie_update = True
		except Exception as e:
			T.jurnal("pozitia nu a putut fi uitata: %r" % (e,))
			self._trebuie_update = True

	def _laPlafon(self):
		if self.seMisca():
			pas = self._reper_apoi
			if pas is not None and self.miscare.get("tip") == "referinta":
				self._opreste(apoi=lambda: self._dupaReper(pas), ce="oprire dupa drumul spre reperul 0")
				return
			T.jurnal("plafonul de timp al miscarii a trecut; opresc motorul")
			self._opreste(ce="oprire la plafonul de timp")

	def _plafonPas(self, pasi):
		return min(PAS_MAX_S, PAS_BAZA_S + PAS_PE_PAS_S * pasi)

	def pas(self, est, stapan="ecran"):
		"""A step (of the chosen size) east or west; during a step in the same direction, another step"""
		live = self._pasCuProgram(est, stapan)
		if live is not None:
			return live
		oprit, rez = self._tastaInMiscare(pas_est=est, stapan=stapan)
		if oprit:
			return rez
		refuz = self._refuzLacat()
		if refuz:
			return False, refuz
		pasi = self.pasCurent()
		octeti = DishMath.drive(bool(est), steps=pasi)

		def lucru():
			self._comanda(octeti, True, lambda: self._pornesteMiscare("pas", bool(est), octeti, self._plafonPas(pasi), stapan=stapan))
		return self._cere(stapan, lucru, "pas")

	def _pasCuProgram(self, est, stapan):
		if not SignalDetails.enabled("hds_motor_pas_program_viu") or self.tuner is not None:
			return None
		slot = self._slotAles()
		if slot is None or T.programPeTuner(slot)[0] is None:
			return None
		motiv = self.motivIndisponibil() or self._refuzLacat()
		if motiv:
			return False, motiv
		sec = T.controlSec()
		pas = getattr(sec, "hdsMotorPasViu", None)
		if pas is None:
			return False, _("Actualizează imaginea pentru această comandă.")
		T.anuntaCererea("%s: motor pas cu programul pornit" % (stapan or "ecran"))
		if not pas(slot, bool(est), self.pasCurent()):
			return False, _("Tunerul încă lucrează. Încearcă pasul din nou.")
		self._spune(_("Pas trimis fără oprirea programului."))
		return True, ""

	def _incaUnPas(self, est):
		pasi = self.pasCurent()
		octeti = DishMath.drive(bool(est), steps=pasi)
		self._t_plafon.stop()

		def dupa():
			self.stare = "misca_manual"
			self.miscare["pasi"] = self.miscare.get("pasi", 0) + pasi * (1 if est else -1)
			self.miscare["octeti"] = list(octeti)
			self.miscare["plafon_s"] = (T.acum() - self.miscare["pornit"]) + self._plafonPas(pasi)
			self._pornestePlafon(self._plafonPas(pasi))
		self._comanda(octeti, True, dupa)
		return True, ""

	def continuu(self, est, stapan="ecran"):
		"""Continuous movement until the second press or until the limit; the time is also sent in the command (68 1E = 30
		s) so that motors supporting it stop automatically if enigma2 stops sending the stop command"""
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez
		refuz = self._refuzLacat()
		if refuz:
			return False, refuz
		secunde = CONTINUU_FARA_LIMITE_S if self.limite == "oprite" else CONTINUU_S
		octeti = DishMath.drive(bool(est), seconds=secunde)
		if stapan == "web":
			self._web_mentine = T.acum()

		def lucru():
			self._comanda(octeti, True, lambda: self._pornesteMiscare("continuu", bool(est), octeti, secunde, stapan=stapan))
		return self._cere(stapan, lucru, "continuu")

	def laPozitie(self, pozitie, stapan="ecran"):
		"""E0 31 6B nn: motor moves autonomously to memorized position N (1..255)"""
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez
		try:
			pozitie = int(pozitie)
		except Exception:
			pozitie = -1
		if not 1 <= pozitie <= 255:
			return False, _("Poziția trebuie să fie un număr între 1 și 255.")
		return self._mergiLa(pozitie, stapan)

	def laReferinta(self, stapan="ecran"):
		"""E0 31 6B 00: motor reference position"""
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez
		return self._mergiLa(0, stapan)

	def reperApoiSatelit(self, orbital, stapan="ecran"):
		"""Mechanical 0 reference, stop, then normal tuning to the satellite.
		Without a position sensor, the path to the reference uses the existing position 0 time;
		reception at the end, not the expiration of this time, confirms the satellite.
		"""
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez
		try:
			orbital = int(orbital)
		except (TypeError, ValueError):
			orbital = -1
		slot = self._slotAles()
		if orbital not in [o for o, _n in T.sateliti(slot)] or not T.alegeTransponder(T.transpondereBune(orbital, slot)):
			return False, _("Pentru satelitul ales nu există niciun transponder în lista de sateliți, deci receptorul nu are ce acorda.")
		refuz = T.refuzFaraLoc(slot, orbital)
		if refuz:
			return False, refuz
		rez = self.laReferinta(stapan)
		if self.eroare:
			return False, self.mesaj
		if rez[0]:
			self._reper_apoi = {"orbital": orbital, "slot": slot, "stapan": stapan}
			self._spune(_("Antena merge întâi la reperul 0, apoi spre %s. Poți opri readucerea oricând.") % satelitText(orbital))
		return rez

	def _dupaReper(self, pas):
		if self._reper_apoi is not pas or self.slot != pas["slot"] or self.tuner is None:
			return
		self._reper_apoi = None
		self.laSatelit(pas["orbital"], pas["stapan"])

	def _mergiLa(self, pozitie, stapan):
		refuz = self._refuzLacat() or self._refuzFaraLimite()
		if refuz:
			return False, refuz
		octeti = DishMath.gotoStored(pozitie)
		slot = self._slotAles()
		la = T.pozitieLegata(slot, pozitie) if pozitie else -1
		plafon = float(POZITIE_MAX_S)
		if la >= 0 and self.pozitie_stiuta is not None:
			# As per the core (sec.cpp:857-863): 0.5 degrees per second plus buffer
			distanta = abs(la - self.pozitie_stiuta) % 3600
			distanta = min(distanta, 3600 - distanta) / 10.0
			plafon = min(plafon, distanta / 0.5 + 5)

		def lucru():
			if la >= 0:
				tp = T.alegeTransponder(T.transpondereBune(la, slot))
				if tp:
					self.referinta = tp   # M4: the signal is now read on the selected satellite
			self._comanda(octeti, True, lambda: self._pornesteMiscare("referinta" if pozitie == 0 else "pozitie", None, octeti,
				plafon, la=la, cmd=pozitie, pozitie=pozitie, stapan=stapan))
		return self._cere(stapan, lucru, "la_referinta" if pozitie == 0 else "la_pozitie")

	# ------------------------------------------------------------------ go to satellite (kernel calculates USALS)
	def laUnghi(self, grade, stapan="ecran"):
		"""Manual GotoX uses the same ownership, limits, stop and timeout as stored positions."""
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez
		if not unghiManualPermis():
			return False, _("Enable manual motor angles in General settings first.")
		refuz = self._refuzLacat() or self._refuzFaraLimite()
		if refuz:
			return False, refuz
		try:
			octeti = DishMath.gotoMotorAngle(grade)
		except (TypeError, ValueError, OverflowError):
			return False, _("Enter a motor angle from -90 to 90 degrees (east +, west -).")
		def lucru():
			self._comanda(octeti, True, lambda: self._pornesteMiscare("unghi", None, octeti,
				POZITIE_MAX_S, stapan=stapan))
		return self._cere(stapan, lucru, "la_unghi")

	def _maximDupaPasi(self, orbital):
		"""The origin and manual time extend the path; a step is not arbitrarily converted into degrees."""
		poz = getattr(self, "pozitie_estimata", None)
		if not poz or poz.get("slot") != self.slot:
			return None
		if not poz.get("amprenta") or poz["amprenta"] != T.amprentaReferinte(self.slot):
			return None
		from Components import HdsMotorViteza as V
		grade, directie, _unghiuri = V.drumMotor(poz["origine"], orbital, T.coordonateUsalsNumere(self.slot))
		calibrare = V.calibrare()
		p = calibrare.prezice(self.slot, grade, directie)
		if not p["invatata"]:
			return None
		# The entire manual time, including the pause until STOP, remains within the
		# margin. This is an estimated limit; the position in the core remains unknown.
		viteza_manuala = max(calibrare.prezice(self.slot, 0, sens)["viteza"] for sens in ("est", "vest"))
		probabila = p["T"] + poz["manual_s"] * viteza_manuala / p["viteza"]
		return {"origine": poz["origine"], "pasi": poz["pasi"], "manual_s": poz["manual_s"],
			"probabila_s": probabila, "maxima_s": max(6.0, 2.0 * probabila + 3.0)}

	def laSatelit(self, orbital, stapan="ecran", aliniere=False):
		"""Tune to a transponder of the satellite with the motor command left to the core: it calculates the USALS angle
		(sec.cpp:497-548), sends the double stop and 6E, waits for the signal, and notes the movement (sec.cpp:852-921)"""
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez
		refuz = self._refuzLacat() or self._refuzFaraLimite()
		if refuz:
			return False, refuz
		try:
			orbital = int(orbital)
		except Exception:
			orbital = -1
		slot = self._slotAles()
		if orbital not in [o for o, _n in T.sateliti(slot)]:
			return False, _("Pentru satelitul ales nu există niciun transponder în lista de sateliți, deci receptorul nu are ce acorda.")
		# USALS calculation requires the antenna location (Components/HdsLocul.py); without it, the core does not even have the satellite
		refuz = T.refuzFaraLoc(slot, orbital)
		if refuz:
			return False, refuz
		if aliniere:
			from Components import HdsLocul
			if not HdsLocul.cereLoc(slot, orbital) or not T.primitDeNucleu(slot, orbital):
				return False, _("Alege un satelit cu USALS disponibil din locul antenei.")
			reper = (self._aliniere or {}).get("reper")
		tp = T.alegeTransponder(T.transpondereBune(orbital, slot))
		if tp is None:
			return False, _("Pentru satelitul ales nu există niciun transponder în lista de sateliți, deci receptorul nu are ce acorda.")

		def lucru():
			self.referinta = tp   # M4
			# The mount has moved. A cached match must not suppress the USALS command.
			if aliniere:
				self._uitaPozitia()
			estimare = None if aliniere else self._maximDupaPasi(orbital)
			self.pozitie_estimata = None
			# The motor command is sent by the core during tuning: the trace finds out beforehand who requested it
			self._anunta()
			if not self._acorda(tp, False):
				self.stare = "gata"
				self._spune(_("Tunerul nu a putut fi pregătit pe %s.") % satelitText(orbital), eroare=True)
				return
			if aliniere:
				self._aliniere = {"reper": reper, "tinta": orbital, "retry": 0}
			self._uitaPozitia()
			sec = T.controlSec()
			try:
				secunde = int(sec.hdsRotorSeconds(self.slot))
			except Exception:
				secunde = _cfg("motor_running_timeout", 360)
			if secunde <= 0:
				secunde = _cfg("motor_running_timeout", 360)
			self.pozitie_stiuta = None
			self.pozitie_estimata = None
			self.miscare = {"tip": "satelit", "est": None, "octeti": [], "pornit": T.acum(),
				"plafon_s": float(secunde + NUCLEU_REZERVA_S), "la": orbital, "pozitie": None, "vazut": False,
				"stapan": stapan, "estimare_durata": estimare}
			if estimare:
				self.miscare["plafon_s"] = min(self.miscare["plafon_s"], estimare["maxima_s"])
				T.jurnal("plafon dupa pasi: origine=%s pasi=%s manual_s=%.2f maxim_estimat_s=%.2f; pozitie neconfirmata" % (
					estimare["origine"], estimare["pasi"], estimare["manual_s"], self.miscare["plafon_s"]))
			self.stare = "misca_nucleu"
			self._spune(_("Receptorul așteaptă semnal pe %s ca să știe că antena a ajuns.") % transponderText(tp))
			self._urmaresteNucleul()
		return self._cere(stapan, lucru, "la_satelit")

	def _urmaresteNucleul(self):
		if self.stare != "misca_nucleu" or self.miscare is None:
			return
		sec = T.controlSec()
		try:
			miscand = sec.hdsRotorMovingSlot() == self.slot
		except Exception:
			miscand = False
		trecut = T.acum() - self.miscare["pornit"]
		if miscand:
			self.miscare["vazut"] = True
		elif self.miscare["vazut"] or (trecut > 5 and self.tuner.stareAcord() != "TUNING"):
			self._nucleulAAjuns()
			return
		if trecut >= self.miscare["plafon_s"]:
			T.jurnal("timpul maxim al motorului a trecut fara semnal; opresc motorul")
			# After an automatic stop the guide still needs to listen for the first lock.
			self._opreste(ce="oprire, timpul maxim trecut fara semnal", keep_guide=True)
			return
		if self._t_nucleu is None:
			self._t_nucleu = T.cronometru(lambda: self._sigur(self._urmaresteNucleul))
		self._t_nucleu.start(500, True)

	def _receptieConfirmata(self):
		if self.tuner is None or self.tuner.stareAcord() != "LOCKED":
			return False
		semnal = self.tuner.semnal()
		return bool(semnal.get("citit") and semnal.get("prins") and self.tuner.stareAcord() == "LOCKED")

	def _nucleulAAjuns(self):
		if self.miscare is None:
			return
		orbital = self.miscare["la"]
		self.ultima_miscare = dict(self.miscare, oprit_la=T.acum(), oprita_de_noi=False)
		self.miscare = None
		self.stare = "trimite"
		self._tensiune_motor = False
		self.pozitie_stiuta = None
		self._verificaNit(orbital, lambda locked, real: self._sosireNit(orbital, locked, real))

	def _sosireNit(self, orbital, locked, real):
		if self._aliniere:
			self._aliniere["retry"] = T.acum() + 4
		elif not locked:
			self._spune(_("Secvența motorului s-a terminat fără recepție pe %s. Poziția antenei nu este confirmată.") % satelitText(orbital))
		elif real != orbital:
			self._spune(self._motivNit(orbital, real), eroare=True)
		else:
			self._spune(_("Antena a ajuns pe %s, semnal recepționat.") % satelitText(orbital))
		self._laSfarsitDeComanda(reacord=False)

	def _ghidAliniere(self, semnal):
		guide = self._aliniere
		target = guide["tinta"]
		check = guide["reper"] is not None and guide["reper"] != target
		locked = bool(semnal and semnal.get("citit") and semnal.get("prins"))
		if self.stare != "gata":
			text = _("Așteaptă oprirea motorului. Verifică dacă stâlpul e vertical.")
		elif locked:
			if check:
				text = _("LOCK. Verifică și un satelit din cealaltă parte a arcului.")
			else:
				guide["reper"] = target
				text = _("LOCK. Caută semnalul maxim, fixează suportul și verifică alt satelit.")
		elif semnal and not semnal.get("citit"):
			text = _("Semnalul nu se poate citi pe acest tuner.")
		elif check:
			text = _("Fără LOCK. Lasă suportul fix și verifică alt satelit.")
		else:
			text = _("Rotește încet suportul, cu pauze. Unele tunere arată 0% până la LOCK.")
		return {"text": text, "lock": locked, "verificare": check, "reper": guide["reper"], "tinta": target}

	# ------------------------------------------------------------------ stop

	def _opresteLaTasta(self):
		self._opreste()
		return True, ""

	def opreste(self, stapan="ecran"):
		"""Stop. As long as nothing is moving and the tuner is not acquired, it does nothing (an accidental press does not stop the program)."""
		self._reper_apoi = None
		if self._aliniere:
			SignalDetails.tone(0, False)
			self._aliniere = None
		self._cerere = (stapan or "ecran", "oprire")
		if self.reglajInCurs():
			return self._opresteReglaj()
		if self.seMisca() or (self.stare == "trimite" and self.miscare is not None):
			self._opreste()
			return True, ""
		if self.stare == "trimite":
			# A movement command may already be on the way (tone off, motor voltage): an extra stop does no harm
			self._opreste()
			return True, ""
		if self.stare == "pregatire":
			self._asteapta = None
			if self.tuner is None or self.tuner.frontend is None:
				self._elibereazaTot(pune_programul=True)
				self._spune(_("Comanda a fost anulată."))
				return True, ""
			self._spune(_("Comanda a fost anulată."))
			return True, ""
		return True, ""

	def _opreste(self, apoi=None, ce="oprire", keep_guide=False):
		if not keep_guide:
			self._aliniere = None
		self._ce_oprire = ce
		if apoi is not None:
			self._dupa_oprire = apoi
		if self.tuner is None or self.tuner.frontend is None:
			if apoi is not None:
				self._dupa_oprire = None
				apoi()
			return
		self._opresteCronometre()
		self._asteapta = None
		tip = self.miscare["tip"] if self.miscare else ""
		self.stare = "oprire"
		if tip == "satelit":
			# M1: first the reference tune, which clears the core sequence (with 6E and final tone), then the stop
			if not self._acorda(self.referinta, True):
				T.jurnal("acordul de oprire nu a mers; trimit oprirea direct")
				self._nucleu_pana = 0.0
			self._candNucleulLiber(self._oprireDubla)
			return
		self._oprireDubla()

	def _oprireDubla(self):
		self.stare = "oprire"
		self._tonOprit()
		rezultate = []

		def a_doua():
			rezultate.append(self._trimiteOcteti(DishMath.halt(), self._ce_oprire))
			self._dupaOprireDubla(rezultate)

		def prima():
			rezultate.append(self._trimiteOcteti(DishMath.halt(), self._ce_oprire))
			self._dupaMs(INTRE_OPRIRI_MS, a_doua)

		self._dupaMs(_cfg("delay_after_continuous_tone_disable_before_diseqc", 25), prima)

	def _dupaOprireDubla(self, rezultate):
		# A manual goto ends with a stop and a fresh tune, unlike a SEC goto.
		if self.miscare and self.miscare.get("tip") == "pozitie" and any(r == 0 for r in rezultate):
			self._tinta_reacord = self.miscare.get("la", -1)
		sec = T.controlSec()
		try:
			sec.setRotorMoving(self.slot, False)
		except Exception:
			pass
		if self.miscare is not None:
			anterioara = self.miscare.get("estimare_inainte")
			self.pozitie_estimata = None
			if anterioara and any(r == 0 for r in rezultate):
				self.pozitie_estimata = dict(anterioara,
					pasi=anterioara["pasi"] + self.miscare.get("pasi", 0),
					manual_s=anterioara["manual_s"] + max(0.0, T.acum() - self.miscare["pornit"]))
			# The antenna stopped somewhere along the way: neither we nor the core know where
			self._uitaPozitia()
			self.ultima_miscare = dict(self.miscare, oprit_la=T.acum(), oprita_de_noi=True)
			self.miscare = None
			self.pozitie_stiuta = None
		mesaj, self._mesaj_dupa_oprire = self._mesaj_dupa_oprire, None
		if all(r != 0 for r in rezultate):
			self._aliniere = None
			self._reper_apoi = None
			self._spune(_("Nici oprirea nu a putut fi trimisă. Dacă antena încă se mișcă, oprește receptorul din buton."), eroare=True)
		else:
			if self._aliniere:
				self._aliniere["retry"] = T.acum() + 4
			self._spune(mesaj or _("Motorul s-a oprit"))
		self.stare = "gata"
		self._programeazaReacord()

	def _laEroare(self, cod):
		"""Command refused by driver or an exception: stop attempted on the spot, text on screen"""
		self.pozitie_estimata = None
		if self.miscare is not None:
			self.miscare.pop("estimare_inainte", None)
		self._reper_apoi = None
		self._reglajMoare()
		self._opresteCronometre()
		self._asteapta = None
		rez = -1
		if self._fe() is not None:
			try:
				self._tonOprit()
				rez = self._trimiteOcteti(DishMath.halt(), "oprire dupa eroare")
			except Exception:
				rez = -1
			try:
				T.controlSec().setRotorMoving(self.slot, False)
			except Exception:
				pass
		if self.miscare is not None:
			self._uitaPozitia()
			self.ultima_miscare = dict(self.miscare, oprit_la=T.acum(), oprita_de_noi=True)
			self.miscare = None
		self.stare = "gata" if self.tuner is not None else "liber"
		if rez != 0:
			self._spune(_("Nici oprirea nu a putut fi trimisă. Dacă antena încă se mișcă, oprește receptorul din buton."), eroare=True)
		elif cod is None:
			self._spune(_("Comanda nu a putut fi trimisă din cauza unei erori în receptor. Am trimis oprirea."), eroare=True)
		elif cod in (-1000, -1001):
			self._spune(_("Mod de probă: se pot trimite numai oprirea și pornirea limitelor."), eroare=True)
		else:
			self._spune(_("Tunerul nu a acceptat comanda (cod %d). Am trimis oprirea.") % cod, eroare=True)
		# A repeating error (e.g., right at the tune-to-position) must not trigger a loop of stops and tunes: after the
		# second consecutive one, the tune-to-position is no longer scheduled; the user's next command resumes it
		self._erori_la_rand += 1
		if self.tuner is not None and self._erori_la_rand <= 1:
			self._programeazaReacord()

	# ------------------------------------------------------------------ limits and memorization

	def infoPozitieFolosita(self, pozitie, orbital_propriu=None):
		"""Information row from storage (ANT0712A): "In tuner settings, position N is used for S." when the number is
		linked in Tuner Settings to a satellite other than `orbital_propriu`, otherwise """""
		try:
			orbital = T.pozitieLegata(self._slotAles(), int(pozitie))
		except Exception:
			return ""
		if orbital < 0 or (orbital_propriu is not None and orbital == orbital_propriu):
			return ""
		return _("În setările tunerului, poziția %d e folosită pentru %s.") % (int(pozitie), satelitText(orbital))

	def confirmare(self, actiune, pozitie=None):
		"""Old question text (until 0.8.0 A7). ANT0712A (request: "No antenna moves on the
		receiver without a «Yes». Move what you want"): no command returns it and no screen displays it;
		it remains only for old cached web pages and tests that compare it."""
		if actiune == "memoreaza":
			text = _("Poziția %d din memoria motorului se înlocuiește cu poziția de acum. Continui?") % int(pozitie)
			orbital = T.pozitieLegata(self._slotAles(), int(pozitie))
			if orbital >= 0:
				text = "%s\n%s" % (_("În setările tunerului, poziția %d e folosită pentru %s.") % (int(pozitie), satelitText(orbital)), text)
			return text
		if actiune == "limita_est":
			return _("Limita de est se mută în poziția de acum a antenei. Continui?")
		if actiune == "limita_vest":
			return _("Limita de vest se mută în poziția de acum a antenei. Continui?")
		if actiune == "limite_oprite":
			return _("Fără limite, motorul poate duce antena în opritor și rupe cablul. Oprește-le numai ca să pui limite noi, cu ochii pe antenă. Pornesc singure la ieșire. Le oprești?")
		return None

	def _refuzLacat(self):
		if T.lacatProba():
			return _("Mod de probă: se pot trimite numai oprirea și pornirea limitelor.")
		return None

	def _refuzFaraLimite(self):
		if self.limite == "oprite":
			return _("Pornește întâi limitele: fără ele, antena poate merge până în opritor.")
		return None

	def memoreaza(self, pozitie, confirmat=True, stapan="ecran", dupa_reglaj=False, text_reglaj=None):
		"""E0 31 6A nn: current antenna position in motor position N. ANT0712A: without prompt (`confirmat` remains only
		for old callers and no longer changes anything); if N is linked in Tuner settings to a satellite other than the
		one being listened to, the message at the end states it. `dupa_reglaj`: single memorization at the end of fine-tuning,
		which keeps its text; with `text_reglaj`, at the end, the tuning text becomes its result plus memorization
		(screen and page show tuning text before the usual message)."""
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez
		try:
			pozitie = int(pozitie)
		except Exception:
			pozitie = -1
		if not 1 <= pozitie <= 255:
			return False, _("Poziția trebuie să fie un număr între 1 și 255.")
		refuz = self._refuzLacat()
		if refuz:
			return False, refuz
		folosita = "" if dupa_reglaj else self.infoPozitieFolosita(pozitie,
			orbital_propriu=self.referinta["orbital_position"] if self.referinta else None)

		def gata():
			# spec 4.2 p. 20: after storage, limits are enabled
			self.limite = "pornite"
			_stergeSemn(FISIER_LIMITE_OPRITE)
			noteazaLimite(self.slot, "memoreaza")
			text = _("Poziția %d a fost memorată în motor. Limitele sunt pornite.") % pozitie
			self._spune("%s %s" % (text, folosita) if folosita else text)
			if dupa_reglaj and text_reglaj:
				self.reglaj_text = "%s %s" % (text_reglaj, text)
			self._laSfarsitDeComanda(reacord=True)

		return self._cere(stapan, lambda: self._comanda(DishMath.store(pozitie), False, gata), "memoreaza",
			pastreaza_reglaj=dupa_reglaj)

	# ------------------------------------------------------------------ the listened satellite and the position kept for it
	#
	# AS535 request (06.12.2026, Novaler 4K PRO, Algeria): the man put the motor on USALS and the antenna left 7W; with USALS
	# angles it wasn't catching anything. To find his satellite manually he needs two things on the same screen: the signal measured
	# on the searched satellite WITHOUT the receiver moving the antenna (after "Go to position 0" or after steps), and, when he found
	# it, the position kept for that satellite, so a zap on it would take the antenna there (position stored in the motor and, in
	# Tuner settings, the satellite linked to it, without USALS). Otherwise he had to go into Tuner settings, advanced mode.

	def orbitalCurent(self):
		"""Where the antenna is known to be now, for the chosen row from the "Go to satellite" and "Measure signal on" lists:
		listened satellite, position confirmed with signal, position known by core, then the program's satellite on the motor tuner;
		None if unknown. Test on .110 (06.12.2026): after exit, the list started with the first satellite (53.0V), although
		the antenna was at 19.2E."""
		if self.referinta:
			return int(self.referinta["orbital_position"])
		if self.pozitie_stiuta is not None:
			return self.pozitie_stiuta
		slot = self._slotAles()
		if slot is None:
			return None
		try:
			v = int(T.controlSec().hdsKnownRotorPosition(slot))
			if v >= 0:
				return v
		except Exception:
			pass
		try:
			tp, _semnal = T.programPeTuner(slot)
			if tp:
				return int(tp["orbital_position"])
		except Exception:
			pass
		return None

	def satelitiAscultare(self):
		"""[(orbital, name)] on which the signal can be measured: same as in "Go to satellite" (those received by
		the core)"""
		slot = self._slotAles()
		if slot is None:
			return []
		return T.satelitiPrimiti(slot)

	def asculta(self, orbital, stapan="ecran", transponder=None):
		"""Signal is now measured on the `orbital` satellite: a tune without a motor command on a good transponder of it. The
		antenna does not move. While the motor is moving, the key only stops (module rule)."""
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez
		try:
			orbital = int(orbital)
		except Exception:
			orbital = -1
		fara_tp = _("Pentru satelitul ales nu există niciun transponder în lista de sateliți, deci receptorul nu are ce acorda.")
		if orbital not in [o for o, _n in self.satelitiAscultare()]:
			return False, fara_tp
		tp = (T.transponderReferinta(transponder, orbital, self._slotAles()) if transponder is not None else
			T.alegeTransponder(T.transpondereBune(orbital, self._slotAles())))
		if tp is None:
			return False, fara_tp

		def lucru():
			self.referinta = tp
			if not self._acorda(tp, True):
				self.stare = "gata"
				self._spune(_("Tunerul nu a putut fi pregătit pe %s.") % satelitText(orbital), eroare=True)
				return
			self._spune(_("Semnalul se măsoară acum pe %s. Antena nu s-a mișcat.") % satelitText(orbital))
			self._laSfarsitDeComanda(reacord=False)
		return self._cere(stapan, lucru, "asculta")

	def _satelitInSetari(self, slot, orbital):
		"""(satellite entry from Tuner Settings, reason) for linking a stored position: tuner in advanced mode and
		satellite on an LNB with DiSEqC 1.2"""
		try:
			nim = T._nims()[slot]
			if nim.configMode.value != "advanced":
				return None, _("Poziția se leagă de satelit numai cu tunerul în modul avansat (Setări tuner). Poziția din motor se poate memora oricum, din „Memorează aici poziția”.")
			sat = nim.advanced.sat[int(orbital)]
			numar = int(sat.lnb.value)
			if not numar:
				# Motor set to "All satellites" (3601..3604, NimManager.SecConfigure: an LNB 33..36 with USALS for all): there the
				# position is not on the satellite, so it states how it is done
				for x in range(3601, 3605):
					try:
						if int(nim.advanced.sat[x].lnb.value):
							return None, _("În Setări tuner, motorul e pus pe „Toți sateliții” (USALS). Ca poziția să fie a lui %s, pune satelitul pe un LNB al lui, cu DiSEqC 1.2; poziția din motor se poate memora oricum, din „Memorează aici poziția”.") % satelitText(orbital)
					except (KeyError, AttributeError, TypeError, ValueError):
						continue
			if not numar or nim.advanced.lnb[numar].diseqcMode.value != "1_2":
				return None, _("În Setări tuner, %s nu e pe un LNB cu motor (DiSEqC 1.2).") % satelitText(orbital)
			return sat, None
		except Exception as e:
			T.jurnal("setarile satelitului %s nu se pot citi: %r" % (orbital, e))
			return None, _("În Setări tuner, %s nu e pe un LNB cu motor (DiSEqC 1.2).") % satelitText(orbital)

	def pastrarePropusa(self):
		"""(orbital, proposed position, reason) for "Keep position here for satellite": listened satellite (reference) and its number
		from Tuner Settings if it already has one without USALS, otherwise the first number unused by another satellite"""
		if self.referinta is None:
			return None, None, _("Alege întâi satelitul pe care îl cauți („Măsoară semnalul pe” sau „Mergi la satelit”), apoi mută antena cu pașii până apare semnalul.")
		orbital = int(self.referinta["orbital_position"])
		slot = self.slot if self.slot is not None else self._slotAles()
		sat, motiv = self._satelitInSetari(slot, orbital)
		if sat is None:
			return orbital, None, motiv
		try:
			if not sat.usals.value:
				return orbital, int(sat.rotorposition.value), None
		except Exception:
			pass
		folosite = set()
		try:
			for o, s in list(T._nims()[slot].advanced.sat.items()):
				try:
					if int(o) != orbital and int(s.lnb.value) and not s.usals.value:
						folosite.add(int(s.rotorposition.value))
				except Exception:
					continue
		except Exception:
			pass
		for numar in range(1, 256):
			if numar not in folosite:
				return orbital, numar, None
		return orbital, 1, None

	def confirmarePastrare(self, pozitie):
		"""Old keep-position question text; ANT0712A: nothing displays it anymore (like for confirmation)"""
		orbital = self.referinta["orbital_position"] if self.referinta else -1
		text = _("Poziția %(n)d din memoria motorului se înlocuiește cu poziția de acum, iar %(sat)s merge de acum la poziția %(n)d (fără USALS). Continui?") % {
			"n": int(pozitie), "sat": satelitText(orbital)}
		alt = T.pozitieLegata(self._slotAles(), int(pozitie))
		if alt >= 0 and alt != orbital:
			text = "%s\n%s" % (_("În setările tunerului, poziția %d e folosită pentru %s.") % (int(pozitie), satelitText(alt)), text)
		return text

	def _leagaInSetari(self, slot, orbital, pozitie):
		"""Satellite linked to the stored position in Tuner Settings (USALS No, position N), written to disk and given to the core.
		Returns True if successful."""
		sat, motiv = self._satelitInSetari(slot, orbital)
		if sat is None:
			T.jurnal("pozitia %d nu s-a legat de %s: %s" % (pozitie, orbital, motiv))
			return False
		try:
			# Twin on the same position (e.g., 7.0V Ku band and 7.0V Ka band for the user in AS535, 3530 and 3528), on
			# the same LNB with motor: same antenna, so same stored position, otherwise a channel on it would send USALS again
			sateliti = [sat]
			try:
				nim = T._nims()[slot]
				for o, s in list(nim.advanced.sat.items()):
					try:
						if int(o) != int(orbital) and abs(int(o) - int(orbital)) <= 3 and int(o) < 3600 and \
								int(s.lnb.value) == int(sat.lnb.value):
							sateliti.append(s)
					except Exception:
						continue
			except Exception:
				pass
			for s in sateliti:
				s.usals.value = False
				s.rotorposition.value = int(pozitie)
				for camp in (s.usals, s.rotorposition):
					salveaza = getattr(camp, "save", None)
					if salveaza is not None:
						salveaza()
			try:
				from Components.config import configfile
				configfile.save()
			except Exception as e:
				T.jurnal("setarile nu s-au scris pe disc: %r" % (e,))
			try:
				T._nimmanager().sec.update()
			except Exception as e:
				T.jurnal("nucleul nu a primit setarile noi: %r" % (e,))
			T.jurnal("%s legat de pozitia memorata %d in Setari tuner (fara USALS)" % (satelitText(orbital), pozitie))
			return True
		except Exception as e:
			T.jurnal("pozitia %d nu s-a legat de %s: %r" % (pozitie, orbital, e))
			return False

	def pastreaza(self, pozitie, confirmat=True, stapan="ecran"):
		"""Memorize here, in motor position N, plus linking the listened satellite to N in Tuner settings (USALS No): a zap to that
		satellite now moves the antenna to the position found by the user. ANT0712A: without prompt; `confirmat` no longer
		changes anything, and the number used by another satellite is stated in the message at the end."""
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez
		orbital, _propusa, motiv = self.pastrarePropusa()
		if motiv:
			return False, motiv
		try:
			pozitie = int(pozitie)
		except Exception:
			pozitie = -1
		if not 1 <= pozitie <= 255:
			return False, _("Poziția trebuie să fie un număr între 1 și 255.")
		refuz = self._refuzLacat()
		if refuz:
			return False, refuz
		folosita = self.infoPozitieFolosita(pozitie, orbital_propriu=orbital)

		# Previous signal: after the command, the tone is off until retuning, so the reading then would say "no signal"
		prins_inainte = bool((self._semnal or {}).get("prins"))

		def gata():
			self.limite = "pornite"
			_stergeSemn(FISIER_LIMITE_OPRITE)
			noteazaLimite(self.slot, "memoreaza")
			if self._leagaInSetari(self.slot, orbital, pozitie):
				if prins_inainte:
					self.pozitie_stiuta = orbital
					self._amprenta_pozitiei = T.amprentaReferinte(self.slot)
				text = _("Poziția %(n)d e memorată în motor, iar %(sat)s merge de acum la ea.") % {"n": pozitie, "sat": satelitText(orbital)}
				self._spune("%s %s" % (text, folosita) if folosita else text)
			else:
				self._spune(_("Poziția %d a fost memorată în motor, dar Setări tuner nu s-au putut schimba.") % pozitie, eroare=True)
			self._laSfarsitDeComanda(reacord=True)

		return self._cere(stapan, lambda: self._comanda(DishMath.store(pozitie), False, gata, tinta=orbital), "pastreaza")

	def _limita(self, est, confirmat, stapan):
		"""east or west limit in current position; ANT0712A: without prompt (`confirmat` no longer changes anything)"""
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez
		refuz = self._refuzLacat()
		if refuz:
			return False, refuz

		def porneste_limitele():
			self._dupaMs(INTRE_MESAJE_MS, lambda: self._comanda(DishMath.limitsOn(), False, gata))

		# Antenna position when setting the limit (None after steps or continuous movement: unknown), taken on request
		orbital = self.pozitie_stiuta

		def gata():
			# 66/67 start limits only as "recommended" (spec); 6A 00 sent by us makes the state true
			self.limite = "pornite"
			_stergeSemn(FISIER_LIMITE_OPRITE)
			noteazaLimite(self.slot, "limita_est" if est else "limita_vest", orbital=orbital)
			if est:
				self._spune(_("Limita de est a fost pusă aici. Limitele sunt pornite."))
			else:
				self._spune(_("Limita de vest a fost pusă aici. Limitele sunt pornite."))
			self._laSfarsitDeComanda(reacord=True)

		octeti = DishMath.limitEast() if est else DishMath.limitWest()
		return self._cere(stapan, lambda: self._comanda(octeti, False, porneste_limitele), "limita_est" if est else "limita_vest")

	def limitaEst(self, confirmat=True, stapan="ecran"):
		return self._limita(True, confirmat, stapan)

	def limitaVest(self, confirmat=True, stapan="ecran"):
		return self._limita(False, confirmat, stapan)

	def limitePornite(self, stapan="ecran"):
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez

		def gata():
			self.limite = "pornite"
			_stergeSemn(FISIER_LIMITE_OPRITE)
			noteazaLimite(self.slot, "limite_pornite")
			self._spune(_("Limite: pornite"))
			self._laSfarsitDeComanda(reacord=True)
		return self._cere(stapan, lambda: self._comanda(DishMath.limitsOn(), False, gata), "limite_pornite")

	def limiteOprite(self, confirmat=True, stapan="ecran"):
		"""63 (Limits Off). Why it exists: soft limits are extended only by passing by the old ones, and without
		63, those who set them too tight cannot move them (project B, H-M4). While off: continuous movement 10
		s, no "go to" command, red in band, 6A 00 on exit and first use (M3). ANT0712A (request):
		no question; the previous warning (stopper, cable) is now a row in the final message."""
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez
		refuz = self._refuzLacat()
		if refuz:
			return False, refuz

		def trimite():
			try:
				_scrieSemn(FISIER_LIMITE_OPRITE)
			except Exception as e:
				T.jurnal("semnul limitelor oprite nu a putut fi scris: %r" % (e,))
				self.stare = "gata"
				self._spune(_("Limitele nu au fost oprite: receptorul nu a putut ține minte asta pe disc."), eroare=True)
				return

			def gata():
				self.limite = "oprite"
				noteazaLimite(self.slot, "limite_oprite")
				self._spune("%s %s" % (_("Limitele sunt oprite. Pornesc singure la ieșire."),
					_("Fără limite, motorul poate duce antena în opritor: mut-o cu ochii pe ea.")))
				self._laSfarsitDeComanda(reacord=True)
			self._comanda(DishMath.limitsOff(), False, gata)
		return self._cere(stapan, trimite, "limite_oprite")

	def marimePas(self, delta):
		self.pas_index = max(0, min(len(PASI) - 1, self.pas_index + (1 if delta > 0 else -1)))
		return True, _("Pas: %d") % self.pasCurent()

	# ------------------------------------------------------------------ automatic fine-tuning (key 5, web "reglaj_fin")

	def reglajInCurs(self):
		return self._reglaj is not None and self._reglaj.activ

	def reglajFin(self, stapan="ecran"):
		"""Starts automatic fine-tuning on the reference satellite (Components/HdsMotorReglajFin.py); a second press
		stops it. Does not start with limits off or with the test lock."""
		if self.reglajInCurs():
			self._cerere = (stapan or "ecran", "oprire")
			return self._opresteReglaj()
		oprit, rez = self._tastaInMiscare(stapan=stapan)
		if oprit:
			return rez
		refuz = self._refuzLacat() or self._refuzFaraLimite()
		if refuz:
			return False, refuz

		def lucru():
			if self.referinta is None:
				self.stare = "gata"
				self._spune(_("Alege întâi satelitul pe care îl cauți („Măsoară semnalul pe” sau „Mergi la satelit”), apoi mută antena cu pașii până apare semnalul."), eroare=True)
				return
			from Components import HdsMotorReglajFin
			self.reglaj_eroare = False
			self._reglaj = HdsMotorReglajFin.ReglajFin(self, sys.modules[__name__], stapan)
			self._reglaj.porneste()
		return self._cere(stapan, lucru, "reglaj fin")

	def _opresteReglaj(self):
		"""Stop requested by user (key, OK, web): search stops, and the motor, if on a step, receives the stop"""
		r = self._reglaj
		if r is not None:
			r.oprit_de_om()
		# Also in the window before the command (tone off, voltage, ~525 ms; movement not yet noted): stop cancels the queued
		# step, otherwise it would depart after OK
		if self.seMisca() or self.stare == "trimite":
			self._opreste(ce="oprire reglaj fin")
		return True, ""

	def _reglajMoare(self):
		"""Tuner is taken back, standby, surrender, error: search stops without any command from it"""
		self.reglaj_propune = None
		if self.reglajInCurs():
			self._reglaj.moare()

	def _pasReglaj(self, est, pasi, stapan):
		"""Fine-tuning steps: same command as Left/Right key (drive with number of steps, step limit, double
		stop, reference tune back), without the chosen step size and without "another step\""""
		octeti = DishMath.drive(bool(est), steps=int(pasi))
		self._cerere = (stapan or "ecran", "reglaj fin")

		def lucru():
			if not self.reglajInCurs() or self.tuner is None or self.stare != "gata":
				return
			self._comanda(octeti, True, lambda: self._pornesteMiscare("pas", bool(est), octeti, self._plafonPas(pasi),
				stapan=stapan), ce="reglaj fin")
		self._candNucleulLiber(lucru)

	def _textReglaj(self, text):
		self.reglaj_text = text or ""

	def _memoreazaDupaReglaj(self, pozitie, stapan, text_reglaj=None):
		"""Append the store result to the completed measurement, in either mode."""
		self.reglaj_propune = None
		return self.memoreaza(int(pozitie), True, stapan or "ecran", dupa_reglaj=True, text_reglaj=text_reglaj)

	def propuneReglaj(self, pozitie, stapan):
		if not 1 <= pozitie <= 255:
			return
		self._propuneri += 1
		self.reglaj_propune = {"id": self._propuneri, "pozitie": pozitie, "stapan": stapan,
			"slot": self.slot, "text": _("Memorează poziția %d") % pozitie}

	def pozitieReglata(self, stapan):
		p = self.reglaj_propune
		return p if p and p["stapan"] == stapan else None

	def confirmaReglaj(self, pozitie, identificator, stapan):
		"""Store only the displayed result, once, on the original tuner and satellite."""
		p = self.pozitieReglata(stapan)
		expirat = _("Rezultatul reglajului nu mai este valabil. Verifică satelitul și numărul poziției.")
		if not p or str(p["id"]) != str(identificator) or str(p["pozitie"]) != str(pozitie):
			return False, expirat
		self.reglaj_propune = None
		r = self._reglaj
		if (self.tuner is None or self.stare != "gata" or self.slot != p["slot"] or not self.referinta
				or self.referinta["orbital_position"] != r.orbital or r._pozitieLegata() != p["pozitie"]):
			ok, text = False, expirat
		else:
			ok, text = self._memoreazaDupaReglaj(p["pozitie"], stapan, self.reglaj_text)
		if not ok:
			self._textReglaj(text)
			self.reglaj_eroare = True
		return ok, text

	def _reglajTerminat(self, eroare):
		self.reglaj_eroare = bool(eroare)
		if self.stapan == "web":
			self._web_ultima = T.acum()

	# ------------------------------------------------------------------ web

	def mentine(self, stapan="web"):
		"""web page is still open; without this, continuous movement started from web stops after WEB_MENTINE_S"""
		self._web_mentine = T.acum()
		self._web_ultima = T.acum()
		return True, ""

	# ------------------------------------------------------------------ returning the tuner

	def elibereaza(self, stapan=None, la_standby=False, mesaj=None):
		"""Stop if moving, limits enabled if they remained disabled, forgetting position, tuner returned, program back (or
		sent to Standby screen). The chain ends even after the screen has closed: it stays here, not in the screen.
		`mesaj` is shown at the end (why the tuner was returned)."""
		self._reper_apoi = None
		if stapan is not None and self.stapan is not None and stapan != self.stapan and not la_standby:
			return False, ""
		self._aliniere = None
		self._reglajMoare()
		self._la_standby = self._la_standby or la_standby
		if mesaj:
			self._mesaj_eliberare = mesaj
			self._spune(mesaj)
		if self.tuner is None or self.tuner.frontend is None:
			if self.stare == "pregatire" or self.tuner is not None:
				self._opresteCronometre()
				self._elibereazaTot(pune_programul=True)
			# After a surrender, the tuner is no longer ours, but the program stopped by us gives (G3): it starts now if the tuner is
			# free, otherwise when it is released
			self._pazaDatorat()
			return True, ""
		if self.stare == "eliberare":
			return True, ""
		self._asteapta = None
		if self.seMisca() or self.stare in ("trimite", "oprire"):
			self._opreste(apoi=self._eliberareLimite, ce="oprire la eliberarea tunerului")
			return True, ""
		self._opresteCronometre()
		self._candNucleulLiber(self._eliberareLimite)
		return True, ""

	def _eliberareLimite(self):
		self._anuleazaReacord()
		if self.limite == "oprite" or os.path.exists(FISIER_LIMITE_OPRITE):
			self.stare = "eliberare"

			def gata():
				self.limite = "pornite"
				_stergeSemn(FISIER_LIMITE_OPRITE)
				noteazaLimite(self.slot, "limite_pornite", "iesire")
				self._eliberareFinal()

			def trimite():
				self._comanda(DishMath.limitsOn(), False, gata, ce="limite pornite la eliberarea tunerului")
				self.stare = "eliberare"
			self._candNucleulLiber(trimite)
			return
		self._eliberareFinal()

	def _eliberareFinal(self):
		pastreaza = SignalDetails.enabled("hds_motor_pastreaza_antena") and not self._la_standby
		self._elibereazaTot(pune_programul=not pastreaza)

	def _elibereazaTot(self, pune_programul):
		self._aliniere = None
		self.pozitie_estimata = None
		self._reper_apoi = None
		self._reglajMoare()
		self.reglaj_text = ""
		self.reglaj_propune = None
		self._opresteCronometre()
		self._opresteDupaLuare()
		if self._trebuie_update and self.miscare is None:
			self._actualizeazaSec()
		la_standby, self._la_standby = self._la_standby, False
		if self.tuner is not None:
			self.tuner.elibereaza(reda_canalul=pune_programul, la_standby=la_standby)
		self.tuner = None
		self.stare = "liber"
		SignalDetails.tone(0, False)
		self.stapan = None
		self.miscare = None
		self.referinta = None
		self.pozitie_stiuta = None
		self._varf_semnal_db = None
		self._tensiune_motor = False
		self._nucleu_pana = 0.0
		self._dupa_oprire = None
		self._semnal = None
		T.jurnal("tunerul dat inapoi, programul %s" % ("dat ecranului Standby" if la_standby else
			("pus la loc" if pune_programul else "neatins de noi")))
		mesaj, self._mesaj_eliberare = self._mesaj_eliberare, None
		if mesaj:
			self._spune(mesaj)

	def _actualizeazaSec(self):
		"""Buffer from H-M2 for an image without hdsForgetRotorPosition: sec.update() forgets the position on ALL tuners
		(sec.cpp:1000-1035), so only on exit, with the motor stopped and no recording in progress (revision m5f)"""
		try:
			import NavigationInstance
			if NavigationInstance.instance is not None and NavigationInstance.instance.getRecordings():
				T.jurnal("pozitia motorului nu a fost uitata: o inregistrare e in curs")
				return
			from Components.NimManager import nimmanager
			nimmanager.sec.update()
			self._trebuie_update = False
			T.jurnal("pozitia motorului uitata prin sec.update() (nucleul nu are hdsForgetRotorPosition)")
		except Exception as e:
			T.jurnal("sec.update() a dat eroare: %r" % (e,))

	# ------------------------------------------------------------------ guard: standby, recordings, web, linked tuners

	def _leagaStandby(self):
		if self._standby_legat:
			return
		try:
			from Components.config import config
			config.misc.standbyCounter.addNotifier(self._laStandby, initial_call=False)
			self._standby_legat = True
		except Exception:
			pass

	def _laStandby(self, element=None):
		if self.tuner is not None or self.stare == "pregatire":
			T.jurnal("standby: opresc motorul si dau tunerul inapoi")
			self.elibereaza(None, la_standby=True)

	def _pornestePaza(self):
		if self._t_paza is None:
			self._t_paza = T.cronometru(lambda: self._sigur(self._paza))
		self._t_paza.start(1000, True)

	def _paza(self):
		if self.tuner is None:
			return
		acum = T.acum()
		m = self.miscare
		if m is not None and m.get("stapan") == "web" and m.get("tip") == "continuu" and acum - self._web_mentine > WEB_MENTINE_S:
			self._opreste(ce="oprire, pagina nu mai raspunde")
			self._mesaj_dupa_oprire = _("Mișcarea s-a oprit: pagina nu a mai răspuns.")
		elif (self.stapan == "web" and not self.seMisca() and not self.ocupat() and not self.reglajInCurs() and
				acum - self._web_ultima > WEB_LIBER_S):
			# fine-tuning search runs to the end even with hidden page (phone off after 30 s); at its end, the page
			# has WEB_LIBER_S again to see the result (_tuningFinished)
			self.elibereaza("web")
			return
		secunde = T.secundePanaLaInregistrare()
		if (secunde is not None and secunde <= INREGISTRARE_REFUZ_S) or T.inregistrarePeAntena(self.slot):
			if self.stare != "eliberare":
				self.elibereaza(None, mesaj=_("Pornește o înregistrare. Motorul s-a oprit și programul a revenit."))
			return
		# Some demodulators need a fresh tune to acquire after a failed attempt.
		# Reuse the existing timer and never send a second motor command.
		guide = self._aliniere
		if guide and self.stare == "gata" and acum >= guide["retry"] and not self._nucleulLucreaza():
			guide["retry"] = acum + 4
			if self.tuner.stareAcord() in ("FAILED", "LOSTLOCK", "IDLE", "TUNING"):
				self._reacordeaza()
				if self.eroare:
					self._aliniere = None
		self._t_paza.start(1000, True)

	def _opresteDupaLuare(self):
		if self._t_paza is not None:
			self._t_paza.stop()
		self._dezleagaMasca()

	def _leagaMasca(self):
		try:
			from enigma import eDVBResourceManager
			semnal = eDVBResourceManager.getInstance().frontendUseMaskChanged
			semnal.get().append(self._laMasca)
			self._masca_legata = semnal
		except Exception:
			self._masca_legata = None

	def _dezleagaMasca(self):
		if self._masca_legata is not None:
			try:
				self._masca_legata.get().remove(self._laMasca)
			except Exception:
				pass
		self._masca_legata = None

	def _laMasca(self, masca):
		"""A tuner linked to the antenna has started working (a recording, a zap on it): the motor stops"""
		try:
			if self.tuner is None:
				return
			for legat in T.tunereLegate(self.slot):
				if masca & (1 << legat):
					self.elibereaza(None, mesaj=_("Un alt tuner legat de antenă a început să lucreze. Motorul s-a oprit."))
					return
		except Exception as e:
			T.jurnal("masca tunerelor: %r" % (e,))

	# ------------------------------------------------------------------ common coordinator (HdsDab, HdsT2mi)

	def cedeaza(self, motiv=""):
		"""Called SYNCHRONOUSLY via LuareTuner.yield when coordinator HdsComun gives the tuner to another extension (revision
		m5g.2, coordonator.py:34-42): stop and limits are sent now, once, without eTimer, on the frontend held by us, then the
		tuner is given (program is not set: it starts what the extension that requested it wants)."""
		self.pozitie_estimata = None
		self._reper_apoi = None
		if self.tuner is None or self.tuner.frontend is None:
			return
		T.jurnal("tunerul e cerut de altcineva (%s); opresc motorul" % motiv)
		self._reglajMoare()
		self._opresteCronometre()
		try:
			self._tonOprit()
			if self.seMisca() or self.stare in ("trimite", "oprire"):
				self._trimiteOcteti(DishMath.halt(), "oprire la cedarea tunerului")
				self._trimiteOcteti(DishMath.halt(), "oprire la cedarea tunerului")
				try:
					T.controlSec().setRotorMoving(self.slot, False)
				except Exception:
					pass
				self._uitaPozitia()
			if self.limite == "oprite" and self._trimiteOcteti(DishMath.limitsOn(), "limite pornite la cedarea tunerului") == 0:
				self.limite = "pornite"
				_stergeSemn(FISIER_LIMITE_OPRITE)
				noteazaLimite(self.slot, "limite_pornite", "cedare")
		except Exception as e:
			T.jurnal("oprirea la cedare: %r" % (e,))
		if self.miscare is not None:
			self.ultima_miscare = dict(self.miscare, oprit_la=T.acum(), oprita_de_noi=True)
		self.miscare = None
		# The program stopped by us is no longer discarded. Whoever requested the tuner did not stop it
		# (found it stopped), so they do not put it back: Signal finding from web, for example, does not start anything at the
		# end. We keep it here and start it when the tuner is released, only if nothing is running then: an extension's program
		# (DAB+, T2-MI) or a zap done in the meantime remain (_dueProgram).
		datorat = None
		try:
			datorat = self.tuner.luare.uita_canalul()
		except Exception as e:
			T.jurnal("programul oprit la cedare: %r" % (e,))
		self._elibereazaTot(pune_programul=False)
		if datorat is not None:
			self._program_datorat = datorat
			self._pornestePazaDatorat()
			self._spune(_("Tunerul a fost cerut de altă funcție a receptorului. Motorul s-a oprit, iar programul revine când tunerul se eliberează."))
		else:
			self._spune(_("Tunerul a fost cerut de altă funcție a receptorului. Motorul s-a oprit."))

	# ------------------------------------------------------------------ program stopped at a yield (G3)

	def _pornestePazaDatorat(self):
		if self._t_datorat is None:
			self._t_datorat = T.cronometru(self._pazaDatorat)
		self._t_datorat.start(1000, True)

	def _pazaDatorat(self):
		"""Once per second as long as there is a due program; it stops itself when the debt is cleared"""
		try:
			gata = self._programulDatorat()
		except Exception as e:
			# Current program cannot be read: the safe part is not to start anything over it
			T.jurnal("programul oprit la cedare: %r" % (e,))
			self._program_datorat = None
			gata = True
		if gata:
			if self._t_datorat is not None:
				self._t_datorat.stop()
		else:
			self._pornestePazaDatorat()

	def _programulDatorat(self):
		"""Program stopped by us and left without an owner after a surrender. Starts only "quietly": tuner is not held by
		anyone through the coordinator, no program is running, Standby screen is not open, and no motor command is waiting for
		the tuner. If another program started in the meantime, that choice remains and the debt is cleared; in standby,
		the program is received by the Standby screen, which starts it upon wake-up (Standby.py:71-74). True = debt cleared."""
		ref = self._program_datorat
		if ref is None:
			return True
		if self.tuner is not None or self.stare == "pregatire":
			return False
		if T.programCurent() is not None:
			self._program_datorat = None
			T.jurnal("programul oprit la cedare ramane oprit: intre timp a pornit alt program")
			return True
		standby = T.ecranStandby()
		if standby is not None:
			self._program_datorat = None
			if getattr(standby, "prev_running_service", None) is None:
				standby.prev_running_service = ref
				T.jurnal("programul oprit la cedare e dat ecranului Standby")
			return True
		if T.tunerLaAltcineva():
			return False
		self._program_datorat = None
		T.jurnal("tunerul s-a eliberat; programul oprit la cedare porneste din nou")
		T.pornesteProgramul(ref)
		return True

	def _predaProgramulDatorat(self):
		"""a new command takes the tuner before the due program starts: the new acquisition takes it (TunerMotor.
		tineMinteProgramul) and puts it back on exit, like any program stopped by it; if another program started in the
		meantime, that one remains"""
		ref, self._program_datorat = self._program_datorat, None
		if self._t_datorat is not None:
			self._t_datorat.stop()
		if ref is None:
			return
		try:
			if T.programCurent() is None:
				self.tuner.tineMinteProgramul(ref)
		except Exception as e:
			T.jurnal("programul oprit la cedare: %r" % (e,))

	# ------------------------------------------------------------------ signal

	def semnal(self):
		"""Signal on the reference transponder, read at most once per second and only with the tuner free from the core
		sequence (otherwise the reading would be misleading)"""
		if self.tuner is None or self.stare != "gata" or self._nucleulLucreaza():
			SignalDetails.tone(0, False)
			return None
		acum = T.acum()
		if self._semnal is None or acum - self._semnal_la >= 1.0:
			self._semnal = self.tuner.semnal()
			self._semnal_la = acum
			if (self._semnal or {}).get("pauza"):
				# Pause after a slow reading, without a current tune value: the signal row remains empty for a few
				# seconds (TV and web), does not show an old value nor "cannot be read"
				self._semnal = None
				SignalDetails.tone(0, False)
				return None
			value = (self._semnal or {}).get("calitate")
			snr = (self._semnal or {}).get("snr_db")
			if (self._semnal or {}).get("prins") and isinstance(snr, (int, float)) and 0 < snr < 100:
				self._varf_semnal_db = max(getattr(self, "_varf_semnal_db", None) or snr, snr)
				self._semnal["varf_db"] = self._varf_semnal_db
				self._semnal["diferenta_db"] = round(snr - self._varf_semnal_db, 2)
				self._semnal["varf_text"] = _("Vârf: %s dB  |  Diferență: %s dB") % (
					HdsGrade.numar(self._varf_semnal_db, 1), HdsGrade.numar(snr - self._varf_semnal_db, 1))
			self._signal_history.sample(acum, value)
			if getattr(self, "_aliniere", None):
				locked = self.stapan == "ecran" and self._semnal.get("citit") and self._semnal.get("prins")
				SignalDetails.tone(value, locked, alignment=True)
			else:
				SignalDetails.tone(value, self.stapan == "ecran")
			if self._semnal is not None and SignalDetails.enabled("hds_semnal_istoric"):
				self._semnal["istoric_text"] = _("Last minute: %s; peak: %s%%") % (
					self._signal_history.graph(acum), self._signal_history.peak if self._signal_history.peak is not None else "?")
		return self._semnal

	# ------------------------------------------------------------------ status, for screen, web and HdsMotorStare

	def pozitieAntena(self, slot):
		"""Only the confirmed position or the selected rotor's SEC reading, never the listening transponder."""
		poz = self.pozitie_stiuta
		if poz is None and slot is not None and slot >= 0:
			try:
				poz = int(T.controlSec().hdsKnownRotorPosition(slot))
			except (AttributeError, TypeError, ValueError, RuntimeError):
				return None
		return poz if poz is not None and 0 <= poz < 3600 else None

	def satelitCurentText(self):
		slot = self._slotAles()
		poz = self.pozitieAntena(slot)
		if poz is None and self.tuner is None:
			from Components.HdsMotorPozitie import orbitalReceptionat
			poz = orbitalReceptionat(slot)
		if poz is not None and 0 <= poz < 3600:
			return _("Satelit curent: %s") % satelitText(poz)
		return ""

	def stareDict(self):
		acum = T.acum()
		m = self.miscare
		slot = self.slot if self.slot is not None else self._slotAles()
		d = {
			"stare": self.stare,
			"slot": slot if slot is not None else -1,
			"tuner": T.numeTuner(slot) if slot is not None else "",
			"stapan": self.stapan or "",
			"limite": self.limite,
			"pas": self.pasCurent(),
			"pozitie_stiuta": self.pozitie_stiuta if self.pozitie_stiuta is not None else -1,
			"pozitie_estimata": dict(self.pozitie_estimata) if getattr(self, "pozitie_estimata", None) else None,
			"estimare_durata": dict(m["estimare_durata"], maxima_s=m["plafon_s"],
				trecute_s=max(0.0, acum - m["pornit"])) if m and m.get("estimare_durata") else None,
			"eroare": bool(self.eroare),
			"motiv": self.mesaj,
			"motiv_de_acum_s": round(acum - self.mesaj_la, 1) if self.mesaj else None,
			"lacat_proba": T.lacatProba(),
			"tuner_luat": self.tuner is not None and self.tuner.frontend is not None,
			"manual": bool(m is not None and m["tip"] != "satelit" and self.stare in ("misca_manual", "trimite", "oprire")),
			"actiune": m["tip"] if m is not None else "",
			"directie": "",
			"comanda": "",
			"octeti": "",
			"pozitie": m.get("pozitie") if m is not None else None,
			"oprire_automata_s": None,
			"ultima_manuala_ms": -1,
			"ultima_oprire_ms": -1,
			"ultima_actiune": "",
			"referinta": transponderText(self.referinta) if self.referinta else "",
			"referinta_satelit": satelitText(self.referinta["orbital_position"]) if self.referinta else "",
			"referinta_scurt": referintaScurt(self.referinta),
			"satelit_curent_text": self.satelitCurentText(),
			"semnal": None,
			"bare_semnal": SignalDetails.enabled("hds_motor_bare_semnal"),
			"pas_program_viu": SignalDetails.enabled("hds_motor_pas_program_viu"),
			"tone_yes": _("Phone signal tone: Yes"),
			"tone_no": _("Phone signal tone: No"),
			# Automatic fine-tuning: in progress, its text (progress or result, until the next command)
			"reglaj": self.reglajInCurs(),
			"reglaj_text": self.reglaj_text,
			"reglaj_eroare": bool(self.reglaj_eroare and self.reglaj_text),
			"reglaj_propune": dict(self.reglaj_propune) if self.reglaj_propune else None,
		}
		info = limiteInfo(slot, self.limite)
		d["limite_stare"] = info["stare"]
		d["limite_texte"] = limiteTexte(info)
		if m is not None:
			if m.get("est") is not None:
				d["directie"] = "est" if m["est"] else "vest"
			if m.get("octeti"):
				d["octeti"] = " ".join("%02X" % b for b in m["octeti"])
				d["comanda"] = "%02X" % m["octeti"][2]
			d["oprire_automata_s"] = max(0, int(round(m["plafon_s"] - (acum - m["pornit"]))))
		u = self.ultima_miscare
		if m is None and u is not None and u.get("tip") != "satelit" and u.get("oprit_la") is not None:
			d["ultima_manuala_ms"] = int((acum - u["oprit_la"]) * 1000)
		if m is None and u is not None and u.get("oprita_de_noi") and u.get("oprit_la") is not None:
			# Any movement stopped by us, and "Go to satellite" stopped along the way: the antenna
			# did not reach any known place, and the core's "reached" (setRotorMoving(false) set by reference
			# tune, frontend.cpp:2471-2472) must not reach the screen
			d["ultima_oprire_ms"] = int((acum - u["oprit_la"]) * 1000)
			d["ultima_actiune"] = u.get("tip") or ""
		semnal = self.semnal()
		if self._aliniere:
			d["aliniere"] = self._ghidAliniere(semnal)
			d["satelit_curent_text"] = ""
		if semnal is not None:
			d["semnal"] = dict(semnal)
			d["semnal"]["detalii_text"] = semnalDetalii(semnal)
		return d


def stareComenzi():
	"""Command state as a simple dictionary (no enigma objects); never throws. Without the unique object (no one
	has given a command yet) returns the idle state, without creating anything."""
	gol = {"stare": "liber", "slot": -1, "tuner": "", "stapan": "", "limite": "necunoscut", "pas": PASI[0],
		"pozitie_stiuta": -1, "eroare": False, "motiv": "", "motiv_de_acum_s": None, "lacat_proba": False,
		"tuner_luat": False, "manual": False, "actiune": "", "directie": "", "comanda": "", "octeti": "", "pozitie": None,
		"oprire_automata_s": None, "ultima_manuala_ms": -1, "ultima_oprire_ms": -1, "ultima_actiune": "", "referinta": "",
		"referinta_satelit": "", "semnal": None, "reglaj": False, "reglaj_text": "", "reglaj_eroare": False, "reglaj_propune": None,
		"bare_semnal": SignalDetails.enabled("hds_motor_bare_semnal")}
	try:
		if _unic is None:
			info = limiteInfo(None, "necunoscut")
			gol["limite_stare"] = info["stare"]
			gol["limite_texte"] = limiteTexte(info)
			return gol
		return _unic.stareDict()
	except Exception as e:
		T.jurnal("starea comenzilor: %r" % (e,))
		return gol


def transponderText(tp):
	return T.transponderText(tp)


def transponderAscultare(orbital, slot, valori):
	"""List or manual fields, same contract for dialog and motor page."""
	try:
		orbital = int(orbital)
		if valori.get("tp") == "manual":
			return T._gasire().transponder_din_campuri(valori, orbital, s2=T._s2(slot))
		lista = T.transpondereBune(orbital, slot)
		if valori.get("tp") in (None, ""):
			tp = T.alegeTransponder(lista)
		else:
			idx = int(valori["tp"])
			tp = lista[idx] if 0 <= idx < len(lista) else None
		if tp is not None:
			return dict(tp), ""
	except (TypeError, ValueError, KeyError):
		pass
	return None, _("Alege un transponder din listă sau introdu frecvența și rata de simbol.")


def referintaScurt(tp):
	""""7.0°V 11680 H": listened satellite in short (degrees, frequency, and polarization), so the signal row fits
	with SNR and power; "" without reference"""
	if not tp:
		return ""
	try:
		text = gradeScurt(int(tp["orbital_position"]))
		frecventa = int(tp.get("frequency", 0)) // 1000
		if frecventa > 0:
			text = "%s %d %s" % (text, frecventa, "HVLR"[int(tp.get("polarisation", tp.get("polarization", 0))) % 4])
		return text
	except Exception:
		return ""


def semnalDetalii(semnal):
	"""Signal row queue, same on TV and web: SNR in dB (only with signal) and power (AGC), which rises even without
	lock when the antenna approaches the satellite (AS535 request, 06.12.2026); "" when nothing is known"""
	if not semnal:
		return ""
	bucati = []
	snr = semnal.get("snr_db")
	if snr is not None:
		bucati.append("SNR %s dB" % HdsGrade.numar(snr, 1))
	putere = semnal.get("putere")
	# 0 with signal caught = driver does not report power (AS535 support, Novaler with avl62x1: 0% level even with antenna on 7W); then
	# we do not write it, so the user does not think they have no signal
	if putere is not None and not (semnal.get("prins") and int(putere) == 0):
		bucati.append("%s %d %%" % (_("Putere"), int(putere)))
	return "".join("  |  " + b for b in bucati)
