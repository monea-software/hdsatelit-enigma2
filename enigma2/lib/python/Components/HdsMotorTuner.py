# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMotorTuner.py - the tuner that has the motor: which one it is, who else uses it, taking and giving it back, tuning.
#
# It is used by motor commands (Components/HdsMotorComenzi.py) and position memory
# (Components/HdsMotorPozitie.py). During import, nothing from enigma is touched: `enigma`, `nimmanager`,
# `NavigationInstance` are taken only in functions, so that PC tests can set fake objects.
#
# Where each thing comes from (our lib/dvb and lib/python):
#   - tuners with motor config.Nims (NimManager.py:977-1001; simple "positioner" mode or advanced LNB "1_2")
#   - linked tuners configMode satposdepends / loopthrough / equal with connectedTo (NimManager.py:165-180)
#   - taking the tuner, Components/HdsGasireSemnal.py (LuareTuner, transponders, tune): a single module
#     for transponders, tuning for Signal Finder and for motor
#   - status and signal frontend.getFrontendStatus(dict) (frontend.cpp:1355-1400)
#   - program NavigationInstance (Navigation.py:53, :83, :103, :111)
import os
import sys
import time
import json
import hashlib
import tempfile
import threading

# after how long a signal reading is considered too long for the main loop; then readings pause for 5 s, then resume. Previously
# they stopped for the rest of the session (test MOT0612A on .110, hi3716: after a long reading, the person searching for their
# satellite was left without signal)
CITIRE_SEMNAL_MAX_S = 0.05
PAUZA_CITIRE_LENTA_S = 5
FISIER_LACAT_PROBA = "/etc/enigma2/hds-fara-motor"


def acum():
	"""clock for durations (seconds). PC tests replace it with one they move themselves."""
	return time.monotonic()


def acumPerete():
	"""true time (seconds since 1970), for recording timers"""
	return time.time()


def jurnal(text):
	"""a short row in the enigma2 log, only on changes (never on every clock tick)"""
	print("[HdsMotor] %s" % text)


def cronometru(functie):
	"""an eTimer linked to a function, on both types of linking in images (callback or timeout.connect)"""
	from enigma import eTimer
	t = eTimer()
	try:
		t.callback.append(functie)
	except AttributeError:
		t.legatura_hds = t.timeout.connect(functie)
	return t


def controlSec():
	try:
		from enigma import eDVBSatelliteEquipmentControl
		return eDVBSatelliteEquipmentControl.getInstance()
	except Exception:
		return None


# motor command trace (lib/dvb/hdsurmamotor.cpp, /home/root/logs/hds-motor.log): how long the request announced to
# the kernel remains valid; commands leave after tone off and 13 V (at most 500 ms) or after the kernel sequence
CERERE_MOTOR_MS = 8000


def anuntaCererea(text):
	"""Tell the kernel who requests the following motor commands ("screen: motor step", "web: signal finder"): the row
	behind the motor shows them at "request", valid CERERE_MOTOR_MS. True if kernel received it; on an image without trace
	or on PC it does nothing."""
	sec = controlSec()
	anunta = getattr(sec, "hdsMotorCerere", None) if sec is not None else None
	if anunta is None:
		return False
	try:
		anunta(str(text)[:90], CERERE_MOTOR_MS)
		return True
	except Exception:
		return False


def lacatProba():
	"""with /etc/enigma2/hds-fara-motor only limit stop and start can be sent (test on receiver)"""
	return os.path.exists(FISIER_LACAT_PROBA)


# ------------------------------------------------------------------ tuners

def _nimmanager():
	from Components.NimManager import nimmanager
	return nimmanager


def _nims():
	from Components.config import config
	return config.Nims


def numeTuner(slot):
	""""A", "B"... (that is what is written on the back of the receiver)"""
	return chr(ord("A") + int(slot))


def tunereSatelit():
	"""slots that can receive satellite and are not disabled in Tuner settings"""
	sloturi = []
	try:
		nm = _nimmanager()
		nims = _nims()
		for nim in nm.nim_slots:
			try:
				if nim.isCompatible("DVB-S") and nims[nim.slot].configMode.value != "nothing":
					sloturi.append(nim.slot)
			except Exception:
				continue
	except Exception:
		return []
	return sloturi


def areMotor(slot):
	"""True only if the tuner actually sends motor commands: simple mode with "positioner" (USALS), or an advanced LNB
	with DiSEqC 1.2. getRotorSatListForNim (NimManager.py:989-993) says "with motor" even for an LNB 3601-3604 without 1.2,
	so here the LNB mode is also checked (revision m5g.6)."""
	try:
		nim = _nims()[slot]
		mod = nim.configMode.value
		if mod == "simple":
			return nim.diseqcMode.value == "positioner"
		if mod != "advanced":
			return False
		for sat in list(nim.advanced.sat.values()):
			try:
				numar = int(sat.lnb.value)
				if numar and nim.advanced.lnb[numar].diseqcMode.value == "1_2":
					return True
			except Exception:
				continue
	except Exception:
		return False
	return False


def tunereCuMotor():
	"""[(slot, "A")] for satellite tuners that have a motor"""
	return [(slot, numeTuner(slot)) for slot in tunereSatelit() if areMotor(slot)]


def tunereLegate(slot):
	"""slots that use the same antenna through the tuner with motor (satposdepends, loopthrough, equal)"""
	legate = []
	try:
		nm = _nimmanager()
		nims = _nims()
		for nim in nm.nim_slots:
			if nim.slot == slot:
				continue
			try:
				c = nims[nim.slot]
				if c.configMode.value in ("satposdepends", "loopthrough", "equal") and int(c.connectedTo.value) == int(slot):
					legate.append(nim.slot)
			except Exception:
				continue
	except Exception:
		return []
	return legate


def sateliti(slot):
	"""[(orbital 0..3599, name)] for the tuner with motor, in the order from satellites.xml"""
	try:
		return [(int(x[0]), x[1]) for x in _nimmanager().getRotorSatListForNim(slot)]
	except Exception:
		return []


def primitDeNucleu(slot, orbital):
	"""True when the kernel has the satellite `orbital` on tuner `slot`, so a tune on it can set voltage and DiSEqC. From d45ed988b
	NimManager.SecConfigure does not give the kernel USALS satellites below the horizon from the antenna location (hdsSubOrizont),
	and with location unset no USALS satellite (hdsFaraLoc); the same rule applies to the refusal of "Go to satellite"
	(refuzFaraLoc, HdsLocul.refuzUsals). Memorized positions without USALS remain the kernel's."""
	try:
		sub = _nimmanager().sec.hdsSubOrizontSloturi.get(slot, ())
	except Exception:
		sub = ()
	if int(orbital) in sub:
		return False
	return refuzFaraLoc(slot, int(orbital)) is None


def satelitiPrimiti(slot):
	"""satellites(slot) excluding those the kernel does not have (primitDeNucleu): reference for motor commands and
	"Go to satellite" list (TV and web). Rotation drawing continues to use the full list (those below horizon stay below
	the horizon line)."""
	return [(o, n) for o, n in sateliti(slot) if primitDeNucleu(slot, o)]


def numeSatelit(orbital):
	try:
		nume = _nimmanager().getSatName(orbital)
	except Exception:
		return ""
	return nume if nume and nume != "N/A" else ""


def _legaturiPozitii(slot):
	"""Yield valid DiSEqC 1.2 memory numbers and their orbital positions in tuner order."""
	try:
		nim = _nims()[slot]
		if nim.configMode.value != "advanced":
			return
		for orbital, sat in list(nim.advanced.sat.items()):
			try:
				numar = int(sat.lnb.value)
				if not numar or not 0 <= int(orbital) < 3600 or sat.usals.value:
					continue
				n = int(sat.rotorposition.value)
				if 1 <= n <= 255 and nim.advanced.lnb[numar].diseqcMode.value == "1_2":
					yield n, int(orbital)
			except Exception:
				continue
	except Exception:
		return


def pozitieLegata(slot, pozitie):
	"""Return the first satellite bound to this memory, or -1."""
	try:
		pozitie = int(pozitie)
	except (TypeError, ValueError, OverflowError):
		return -1
	return next((o for n, o in _legaturiPozitii(slot) if n == pozitie), -1)


def pozitiiMemorate(slot, catalog=None):
	"""Use the same first binding as pozitieLegata, even with duplicate memory numbers."""
	legaturi = {}
	for n, orbital in _legaturiPozitii(slot):
		legaturi.setdefault(n, orbital)
	if not legaturi:
		return []
	nume = dict(sateliti(slot) if catalog is None else catalog)
	return [(n, o, nume[o]) for n, o in sorted(legaturi.items()) if o in nume]


def _locStabilit():
	"""antenna location (Components/HdsLocul.py): without it, copies in Tuner settings mean nothing (neutral default)"""
	try:
		from Components import HdsLocul
		return HdsLocul.stabilit()
	except Exception:
		return False


def refuzFaraLoc(slot, orbital=None):
	"""text of the refusal of a USALS move with location unset (Go to satellite), otherwise None"""
	try:
		from Components import HdsLocul
		return HdsLocul.refuzUsals(slot, orbital)
	except Exception as e:
		jurnal("locul antenei nu se poate citi: %r" % (e,))
		return None


def coordonateUsals(slot):
	"""("45,300 N", "23,270 E") from Tuner settings, in the menu language (Components/HdsGrade.py), so the screen says
	what USALS is working with; None if unknown or if antenna location is not set (then the kernel receives no USALS
	move)"""
	if not _locStabilit():
		return None
	try:
		nim = _nims()[slot]
		if nim.configMode.value == "simple":
			sursa = nim
		else:
			sursa = None
			for sat in list(nim.advanced.sat.values()):
				numar = int(sat.lnb.value)
				if numar and nim.advanced.lnb[numar].diseqcMode.value == "1_2":
					sursa = nim.advanced.lnb[numar]
					break
			if sursa is None:
				return None
		try:
			from Components import HdsGrade
		except ImportError:  # on PC, in tests, Components is actually the module folder.
			import HdsGrade
		lat = float(sursa.latitude.float)
		lon = float(sursa.longitude.float)
		if sursa.latitudeOrientation.value != "north":
			lat = -lat
		if sursa.longitudeOrientation.value != "east":
			lon = -lon
		return HdsGrade.latitudine(lat, 3), HdsGrade.longitudine(lon, 3)
	except Exception:
		return None


def coordonateUsalsNumere(slot):
	"""(latitude, longitude) in degrees, north and east positive, from the same settings as coordonateUsals, i.e., those
	with which the kernel calculates command 6E (sec.cpp:505-514); None if unknown. No invented value here: the real rotation
	angle (Components/HdsMotorViteza.py) is calculated only from what is written in Tuner settings. With antenna location
	unset: None."""
	if not _locStabilit():
		return None
	try:
		nim = _nims()[slot]
		if nim.configMode.value == "simple":
			sursa = nim
		else:
			sursa = None
			for sat in list(nim.advanced.sat.values()):
				numar = int(sat.lnb.value)
				if numar and nim.advanced.lnb[numar].diseqcMode.value == "1_2":
					sursa = nim.advanced.lnb[numar]
					break
			if sursa is None:
				return None
		lat = float(sursa.latitude.float)
		lon = float(sursa.longitude.float)
		if sursa.latitudeOrientation.value != "north":
			lat = -lat
		if sursa.longitudeOrientation.value != "east":
			lon = -lon
		return lat, lon
	except Exception:
		return None


# ------------------------------------------------------------------ who else uses the antenna

def _navigatie():
	try:
		import NavigationInstance
		return NavigationInstance.instance
	except Exception:
		return None


def inregistrarePeAntena(slot):
	"""True if a recording uses the tuner with motor or one linked to it. If the tuner of a recording cannot be read,
	the answer is True (safe side: we do not move the antenna during a recording)."""
	nav = _navigatie()
	if nav is None:
		return False
	try:
		inregistrari = nav.getRecordings() or []
	except Exception:
		return False
	folosite = set([slot] + tunereLegate(slot))
	for rec in inregistrari:
		try:
			date = rec.frontendInfo().getFrontendData()
			numar = date.get("tuner_number", -1) if date else -1
		except Exception:
			numar = -1
		if numar < 0 or numar in folosite:
			return True
	return False


def secundePanaLaInregistrare():
	"""How many seconds until the next recording or next channel change timer STARTS; None if nothing is
	scheduled. Recording start comes from HdsGasireSemnal.urmatoarea_inregistrare (only pending or
	prepared timers): getNextRecordingTime() returns -1 without timers and the END of a running recording
	(RecordTimer.py:700-707), which would stop the motor in vain. Channel change timers (getNextZapTime,
	RecordTimer.py:692-698) also take the tuner, so they are counted (revision m5c)."""
	nav = _navigatie()
	if nav is None:
		return None
	cele = []
	try:
		inceput = _gasire().urmatoarea_inregistrare()
		if inceput is not None and inceput > 0:
			cele.append(inceput)
	except Exception as e:
		jurnal("inregistrarile programate nu se pot citi: %r" % (e,))
	try:
		zap = nav.RecordTimer.getNextZapTime()
		if zap is not None and zap > 0:
			cele.append(zap)
	except Exception:
		pass
	if not cele:
		return None
	return min(cele) - acumPerete()


def motivIndisponibil():
	"""text stating why commands cannot be given, or None"""
	if not tunereSatelit():
		return _("Receptorul nu are niciun tuner de satelit, deci motorul nu se poate comanda de aici.")
	if not tunereCuMotor():
		return _("Niciun tuner nu e setat cu motor. Motorul se alege în Setări tuner (DiSEqC 1.2 sau USALS).")
	return None


# ------------------------------------------------------------------ transponders (from common module)

def _gasire():
	"""Components/HdsGasireSemnal: taking the tuner, transponders and tuning are written only once there
	(a single tuning module); imported here, in function, so that nothing loads on import"""
	from Components import HdsGasireSemnal
	return HdsGasireSemnal


def _s2(slot):
	try:
		return bool(_nimmanager().nim_slots[slot].isCompatible("DVB-S2"))
	except Exception:
		return False


class _ListaTp(list):
	"""Transponders of a satellite; `prinse` = how many of the first ones caught signal on this receiver."""
	prinse = 0


def _prinseDeAici(orbital):
	"""(tsid, onid) of the satellite transponders that caught signal on this receiver (signal history);
	empty set when history knows nothing."""
	try:
		from Components import HdsIstoricSemnal as I
		gasite = set()
		for cheie, _valoare in I.istoric().transpondere_pe_pozitie(orbital):
			_ns, tsid, onid = (int(x, 16) for x in cheie.split(":"))
			gasite.add((tsid, onid))
		return gasite
	except Exception as e:
		jurnal("istoricul semnalului pentru %s nu se poate citi: %r" % (orbital, e))
		return set()


def transpondereBune(orbital, slot=None):
	"""transponders of the satellite that the kernel receives (same filtering as for scan and Signal Finder); those
	that caught signal on this receiver stay first (list has `prinse` = how many there are)"""
	try:
		lista, _sarite = _gasire().transpondere(orbital, s2=_s2(slot) if slot is not None else True)
	except Exception as e:
		jurnal("transponderele pentru %s nu se pot citi: %r" % (orbital, e))
		return []
	prinse = _prinseDeAici(orbital)
	cu_semnal = [e["tp"] for e in lista if (e.get("tsid", -1), e.get("onid", -1)) in prinse]
	celelalte = [e["tp"] for e in lista if (e.get("tsid", -1), e.get("onid", -1)) not in prinse]
	rez = _ListaTp(cu_semnal + celelalte)
	rez.prinse = len(cu_semnal)
	return rez


# Local references are only candidates for tuning, never proof of antenna position.
REFERINTE_DISC_MAX = 256
REFERINTE_SAT_MAX = 64
REFERINTE_VARSTA_S = 90 * 86400
BAZA_MAX_OCTETI = 16 * 1024 * 1024
BAZA_MAX_TP = 16384


def transponderReferinta(tp, orbital, slot=None):
	"""Strict copy of parameters accepted by tuning; None for foreign/incompatible data."""
	try:
		campuri = ("frequency", "symbol_rate", "polarisation", "fec", "inversion", "orbital_position",
			"system", "modulation", "rolloff", "pilot")
		if not isinstance(tp, dict) or any(type(tp.get(k)) is not int for k in campuri):
			return None
		d = {k: tp[k] for k in campuri}
		if not 0 <= orbital < 3600 or d["orbital_position"] != orbital:
			return None
		if not 0 < d["frequency"] <= 100000000 or not 0 < d["symbol_rate"] <= 100000000:
			return None
		if d["inversion"] not in (0, 1, 2) or d["rolloff"] not in (0, 1, 2) or d["pilot"] not in (0, 1, 2):
			return None
		for k in ("is_id", "pls_mode", "pls_code"):
			if k in tp:
				if type(tp[k]) is not int:
					return None
				d[k] = tp[k]
		if not -1 <= d.get("is_id", -1) <= 255 or d.get("pls_mode", 1) not in (0, 1, 2) or not 0 <= d.get("pls_code", 0) <= 262143:
			return None
		r = _gasire()._reguli()
		if r.motiv_refuz(d):
			return None
		if slot is not None:
			if d["system"] != 0 and not _s2(slot):
				return None
			if r.cere_tuner_multistream(d) and not _gasire()._poate_flux(_nimmanager(), slot):
				return None
			from Components import HdsLimiteTuner
			minim, maxim = HdsLimiteTuner.limite_sr(slot, orbital)
			if (minim is not None and d["symbol_rate"] < minim) or (maxim is not None and d["symbol_rate"] > maxim):
				return None
		return d
	except Exception:
		return None


def amprentaReferinte(slot):
	"""Current tuner/LNB settings, without disk reading and without saving them to file."""
	def valori(c):
		if hasattr(c, "dict"):
			return {str(k): valori(v) for k, v in c.dict().items()}
		return c.value
	try:
		text = json.dumps([valori(_nims()[slot]), _s2(slot)], sort_keys=True, default=str)
		return hashlib.sha256(text.encode("utf-8")).hexdigest()
	except Exception:
		return ""


def _citesteLimitat(cale, limita):
	with open(cale, "r", encoding="utf-8", errors="replace") as f:
		text = f.read(limita + 1)
	if len(text) > limita:
		raise ValueError("fisier prea mare")
	return text


def _bazaReferinte(director):
	"""Dreambox lamedb /3/ and /4/ format (lib/dvb/hdsmultistream.h), only on worker.
	Bouquets prioritize the transponder of an existing service; a missing reference does not invent parameters.
	"""
	text = _citesteLimitat(os.path.join(director, "lamedb"), BAZA_MAX_OCTETI)
	randuri = text.splitlines()
	if not randuri or randuri[0].strip() not in ("eDVB services /3/", "eDVB services /4/"):
		return {}
	v3 = "/3/" in randuri[0]
	transpondere, servicii, preferate = {}, set(), set()
	sectiune, cheie, i = "", None, 1
	while i < len(randuri):
		s = randuri[i].strip()
		i += 1
		if s in ("transponders", "services", "end"):
			sectiune, cheie = s, None
			continue
		try:
			if sectiune == "transponders":
				if s == "/":
					cheie = None
				elif s.startswith("s ") and cheie is not None:
					a = [int(x) for x in s[2:].split(":")]
					if len(a) < 6 or len(a) > 16:
						continue
					if v3:
						a.insert(6, 0)
					orb = a[4] + 3600 if a[4] < 0 else a[4]
					if not 0 <= orb < 3600 or cheie[0] >> 16 != orb:
						continue
					tp = dict(zip(("frequency", "symbol_rate", "polarisation", "fec", "orbital_position", "inversion"), a[:6]))
					tp["orbital_position"] = orb
					for j, k, implicit in ((7,"system",0),(8,"modulation",1),(9,"rolloff",0),(10,"pilot",2)):
						tp[k] = a[j] if len(a) > j else implicit
					if len(a) >= 14:
						tp.update(is_id=a[11], pls_code=a[12], pls_mode=a[13])
					# T2-MI does not prove the satellite through simple carrier lock.
					if len(a) > 14 and a[14] >= 0:
						continue
					if len(transpondere) < BAZA_MAX_TP:
						transpondere[cheie] = tp
				else:
					v = tuple(int(x,16) for x in s.split(":"))
					cheie = v if len(v) == 3 else None
			elif sectiune == "services":
				a = s.split(":")
				if len(a) >= 5:
					servicii.add(tuple(int(x,16) for x in a[:4]))
					i += 2  # name and provider are not references
		except (ValueError, IndexError):
			cheie = None
	# Limits common to all bouquets, including large IPTV lists.
	buget = 4 * 1024 * 1024
	nr_fisiere = 0
	for nume in sorted(os.listdir(director)):
		if not (nume.startswith("userbouquet.") and nume.endswith((".tv", ".radio"))):
			continue
		if buget <= 0 or nr_fisiere >= 128:
			break
		nr_fisiere += 1
		limita = min(buget, 1024*1024)
		buget -= limita
		try:
			text_b = _citesteLimitat(os.path.join(director,nume), limita)
			buget += limita - len(text_b)
			for s in text_b.splitlines():
				if not s.startswith("#SERVICE "):
					continue
				a = s[9:].strip().split(":")
				if len(a) < 11 or a[0] != "1" or int(a[1],16) != 0 or any(a[10:]):
					continue
				v = tuple(int(a[j],16) for j in (3,6,4,5))
				if v in servicii:
					preferate.add(v[1:])
		except (OSError, ValueError):
			continue
	rez = {}
	for key, tp in sorted(transpondere.items(), key=lambda e: e[0] not in preferate):
		lista = rez.setdefault(tp["orbital_position"], [])
		if len(lista) < 512:
			# Keep the transport identity from the lamedb key in the local snapshot only.
			tp["tsid"], tp["onid"] = key[1:]
			lista.append(tp)
	return rez


class ReferinteLocale(object):
	"""A single worker for the local database and the separate file of references with
	lock. GUI reads atomically replaced photos; worker does not touch enigma, config or position objects.
	"""
	def __init__(self, director):
		self.director = director
		self.cale = os.path.join(director, "hds-motor-referinte.json")
		self.baza, self.invatate = {}, []
		self.ocupat, self.citit = False, False
		self.pregatire = True
		self.pornita_la = acum()
		self._lacat = threading.Lock()
		self._de_scris = []
		self._urmatoarea = 0
		self._stampilat = None
		self.cere(force=True)

	def cere(self, force=False, referinta=None):
		with self._lacat:
			if referinta is not None:
				self._de_scris.append(referinta)
				self._de_scris = self._de_scris[-REFERINTE_DISC_MAX:]
			if self.ocupat or (not force and referinta is None and acum() < self._urmatoarea):
				return
			self.ocupat = True
			self.pregatire = True
			self.pornita_la = acum()
			self._urmatoarea = acum() + 30
		threading.Thread(target=self._lucreaza, name="hds-motor-referinte", daemon=True).start()

	def _curate(self, randuri):
		acum_s, alese, numere, sateliti = acumPerete(), [], {}, set()
		for r in randuri[:REFERINTE_DISC_MAX * 2]:
			try:
				slot, sat, ora, semn, tp = (r[k] for k in ("slot","sat","ora","amprenta","tp"))
				if type(slot) is not int or not 0 <= slot < 32 or type(sat) is not int or not 0 <= sat < 3600:
					continue
				if type(ora) not in (int,float) or not 0 <= acum_s - ora <= REFERINTE_VARSTA_S:
					continue
				if not isinstance(semn,str) or len(semn) != 64 or any(c not in "0123456789abcdef" for c in semn):
					continue
				if not isinstance(tp,dict) or len(tp) > 13 or any(type(v) is not int for v in tp.values()):
					continue
				k = slot,sat
				if numere.get(k,0) >= 4 or (sat not in sateliti and len(sateliti) >= REFERINTE_SAT_MAX):
					continue
				if any(x["slot"] == slot and x["sat"] == sat and x["tp"] == tp for x in alese):
					continue
				numere[k] = numere.get(k,0)+1
				sateliti.add(sat)
				alese.append(dict(slot=slot,sat=sat,ora=ora,amprenta=semn,tp=dict(tp)))
				if len(alese) >= REFERINTE_DISC_MAX:
					break
			except (KeyError,TypeError,ValueError):
				continue
		return alese

	def _scrie(self, randuri):
		fd, nou = tempfile.mkstemp(prefix=".hds-motor-ref-", suffix=".nou", dir=self.director)
		try:
			with os.fdopen(fd,"w",encoding="utf-8") as f:
				json.dump({"versiune":1,"referinte":randuri},f,sort_keys=True)
				f.flush()
				os.fsync(f.fileno())
			os.replace(nou,self.cale)
		finally:
			if os.path.exists(nou):
				os.unlink(nou)

	def _stampila(self):
		cai = ["lamedb"] + sorted(n for n in os.listdir(self.director) if n.startswith("userbouquet.") and n.endswith((".tv",".radio")))[:128]
		stampila = []
		for nume in cai:
			try:
				s = os.stat(os.path.join(self.director,nume))
				stampila.append((nume,s.st_mtime_ns,s.st_size,s.st_ino))
			except OSError:
				stampila.append((nume,None))
		return stampila

	def _lucreaza(self):
		try:
			if not self.citit:
				try:
					d = json.loads(_citesteLimitat(self.cale,256*1024))
					if d.get("versiune") == 1 and isinstance(d.get("referinte"),list):
						self.invatate = self._curate(d["referinte"])
				except (OSError,ValueError,TypeError,AttributeError):
					pass
			try:
				stampila = self._stampila()
				if stampila != self._stampilat:
					baza = _bazaReferinte(self.director)
					if stampila == self._stampila():
						self.baza = baza
						self._stampilat = stampila
					else:
						self._urmatoarea = 0  # change during reading: retry on next beat
			except (OSError,ValueError):
				self.baza = {}
			self.citit = True
			self.pregatire = False
			while True:
				with self._lacat:
					randuri, self._de_scris = self._de_scris, []
					if not randuri:
						self.ocupat = False
						return
				self.invatate = self._curate(list(reversed(randuri)) + self.invatate)
				self._scrie(self.invatate)
		except Exception as e:
			jurnal("referintele motorului nu pot fi pastrate: %r" % (e,))
			self.pregatire = False
			with self._lacat:
				self.ocupat = False


def alegeTransponder(bune):
	"""reference transponder: first one that caught signal on this receiver (if history knows), then a DVB-S one with
	high rate (easiest to catch), otherwise the first one"""
	if not bune:
		return None
	candidati = list(bune)[:getattr(bune, "prinse", 0)] or bune
	for tp in candidati:
		if tp.get("system") == 0 and tp.get("symbol_rate", 0) >= 20000000:
			return tp
	return candidati[0]


def transponderText(tp):
	""""11362 H 22000 DVB-S 3/4" (same text as in Signal Finding)"""
	if not tp:
		return ""
	try:
		return _gasire().text_transponder(tp)
	except Exception:
		return ""


def semnalConfirmat(stare):
	"""RF only. FE_HAS_LOCK can still belong to the previous tune."""
	lock = stare.get("tuner_locked")
	return stare.get("tuner_state") == "LOCKED" and isinstance(lock, int) and lock == 1


def orbitalDinTabele(tabele):
	"""Only the actual TSID/ONID can identify the dish position."""
	from Components import HdsAsistentaFlux as flux
	tr = flux.compara_transport(tabele, {}).get("transport")
	d = (tr or {}).get("livrare") or {}
	poz = d.get("pozitie")
	if d.get("fel") == "satelit" and isinstance(poz, int) and 0 <= poz <= 1800:
		return poz if d["est"] else (-poz) % 3600
	return None


# tenths of a degree: the tables of a satellite often have its old position or that of its pair (26.0 for 26.1; 1.0W for 0.8W); under half a
# degree, as the scan compares them (HdsCautareTv.alti_sateliti)
ACELASI_SATELIT = 4
# Satellites that one dish position receives together: 7.0W, whose own tables say 7.3W or 8.0W; 52.0E, whose 12303 V says 53.0E
VECIN_SATELIT = 10


def distanta(a, b):
	return min((a - b) % 3600, (b - a) % 3600)


def acelasiSatelit(real, tinta):
	"""Is the position read from the tables the satellite asked for? (real None = no tables)"""
	if real is None or tinta is None or real < 0 or tinta < 0:
		return False
	return distanta(real, tinta) <= ACELASI_SATELIT


def satelitVecin(real, pozitie):
	"""At most one degree apart (see VECIN_SATELIT)."""
	if real is None or pozitie is None or real < 0 or pozitie < 0:
		return False
	return distanta(real, pozitie) <= VECIN_SATELIT


def satelitPrinMotor(slot, orbital):
	"""Does this satellite come through the motor? In the advanced mode another LNB of the same tuner may belong to a fixed dish; a satellite without
	an LNB of its own takes that of the entries for all satellites (3601-3604). False also when it cannot be told."""
	try:
		nim = _nims()[slot]
		if nim.configMode.value != "advanced":
			return True
		sateliti = nim.advanced.sat

		def cu_motor(cheie):
			numar = int(sateliti[cheie].lnb.value) if cheie in sateliti else 0
			return nim.advanced.lnb[numar].diseqcMode.value == "1_2" if numar else None
		propriu = cu_motor(orbital)
		return any(cu_motor(x) for x in range(3601, 3605)) if propriu is None else propriu
	except Exception:
		return False


def demuxProgram(serviciu):
	try:
		from enigma import iServiceInformation
		d = serviciu.info().getInfo(iServiceInformation.sUser + 46)
		if isinstance(d, int) and d >= 0:
			return d
	except (AttributeError, ImportError, TypeError, RuntimeError):
		pass
	return None


def demuxMotor(luare):
	try:
		d = luare.canal.hdsMotorDemux()
		if isinstance(d, (tuple, list)):
			d = d[-1]
		if isinstance(d, int) and d >= 0:
			return d
	except Exception as e:
		jurnal("motor demux: %r" % (e,))
	return None


class CitireOrbital:
	"""One bounded read per tune. Only the demux number crosses threads."""

	def __init__(self, demux):
		self.orbital = self.transport = None      # the position in the tables; (TSID, ONID) they belong to
		self.gata = demux is None
		self._stop = threading.Event()
		if not self.gata:
			try:
				threading.Thread(target=self._citeste, args=(demux,), daemon=True, name="MotorNIT").start()
			except RuntimeError:
				self.gata = True

	def _citeste(self, demux):
		try:
			from Components import HdsAsistentaFlux as flux
			if not self._stop.is_set():
				adapter, number = divmod(demux, 256)
				tabele = flux.citeste(flux.SursaDemux(number, adapter), anulat=self._stop.is_set, acordat=True)
				self.orbital = orbitalDinTabele(tabele)
				numere = [(tabele.get("sdt") or {}).get(k) for k in ("tsid", "onid")]
				if self.orbital is not None and all(isinstance(n, int) for n in numere):
					self.transport = tuple(numere)
		except Exception as e:
			jurnal("motor NIT: %r" % (e,))
		finally:
			self.gata = True

	def anuleaza(self):
		self._stop.set()


def programPeTuner(slot):
	"""(transponder, are_semnal) for the program currently running, read before stopping it, if it is on tuner `slot`;
	otherwise (None, False). Translation of keys from getTransponderData(True) ("polarization", "fec_inner",
	frontend.cpp:1065-1077; revision m5a) is done by HdsGasireSemnal.transponder_din_serviciu."""
	nav = _navigatie()
	try:
		serviciu = nav and nav.getCurrentService()
		info = serviciu and serviciu.frontendInfo()
		if not info:
			return None, False
		date = info.getFrontendData() or {}
		if date.get("tuner_number", -1) != slot:
			return None, False
		tp = _gasire().transponder_din_serviciu(serviciu, [o for o, _n in sateliti(slot)])
		if tp is None:
			return None, False
		return tp, semnalConfirmat(_stareServiciu(info))
	except Exception as e:
		jurnal("programul curent nu se poate citi: %r" % (e,))
		return None, False


def _stareServiciu(info):
	"""getFrontendStatus of the service has no argument and returns the dictionary (iservice.h:452); old images require
	a dictionary to be filled"""
	try:
		stare = info.getFrontendStatus()
	except TypeError:
		stare = {}
		info.getFrontendStatus(stare)
	return stare or {}


def programulCurentPeSlot(slot):
	"""(pe_slot, are_semnal) for the program currently running; used by HdsMotorPozitie"""
	nav = _navigatie()
	try:
		serviciu = nav and nav.getCurrentService()
		info = serviciu and serviciu.frontendInfo()
		if not info:
			return False, False
		date = info.getFrontendData() or {}
		if date.get("tuner_number", -1) != slot:
			return False, False
		return True, semnalConfirmat(_stareServiciu(info))
	except Exception:
		return False, False


def sesiuneInfoBar():
	"""session where PiP resides (revision m5g.1); from web we have no other"""
	try:
		from Screens.InfoBar import InfoBar
		return InfoBar.instance and InfoBar.instance.session
	except Exception:
		return None


def ecranStandby():
	try:
		from Screens import Standby
		return Standby.inStandby
	except Exception:
		return None


def programCurent():
	"""reference of the program currently running, or None when nothing is running. Throw if it cannot be read (whoever asks
	then chooses the safe side: do not start anything over)."""
	nav = _navigatie()
	if nav is None:
		raise RuntimeError("fara NavigationInstance")
	return nav.getCurrentlyPlayingServiceReference()


def pornesteProgramul(ref):
	nav = _navigatie()
	if nav is None:
		return False
	nav.playService(ref)
	return True


def tunerLaAltcineva():
	"""True while the unique tuner is held by someone through the HdsComun coordinator (Signal Finding, DAB+, T2-MI): the
	same object from sys.modules that they use (coordonator.py, obtain(); HdsGasireSemnal._coordonator)"""
	m = sys.modules.get("hdsatelit_hds_coordonator")
	coord = getattr(m, "coordonator", None) if m is not None else None
	return coord is not None and getattr(coord, "detinator", None) is not None


# ------------------------------------------------------------------ tuner taken

def _acordFaraMotor(frontend, tp):
	"""tuning on the frontend of a raw channel WITHOUT motor command: kernel sets switches, voltage and tone, but
	does not send motor command (setDVBS(parm, True), sec.cpp:497-498); same fields (HdsGasireSemnal.copie_tp:
	kernel's 10 ones and a multistream transponder stream) and same conversion (ScanerSatelit.in_parametri)
	as HdsGasireSemnal.tune. Returns kernel code (0 = started); throws
	on error."""
	from enigma import eDVBFrontendParametersSatellite, eDVBFrontendParameters
	from Screens.ScanerSatelit import in_parametri
	g = _gasire()
	parm = in_parametri(eDVBFrontendParametersSatellite, g.copie_tp(tp))
	fp = eDVBFrontendParameters()
	fp.setDVBS(parm, True)
	cod = frontend.tune(fp)
	return 0 if cod is None else int(cod)


def acordFaraMotor(frontend, tp):
	"""tuning without motor command (verification of return to another transponder of the same satellite,
	Components/HdsMotorPozitie.py): kernel code, -1 on error (does not throw)"""
	if frontend is None or not tp:
		return -1
	try:
		return _acordFaraMotor(frontend, tp)
	except Exception as e:
		jurnal("acordul fara motor a dat eroare: %r" % (e,))
		return -1


class TunerMotor(object):
	"""Motor tuner, taken via HdsGasireSemnal.LuareTuner (allocation with retries, extension coordinator,
	stopping program only if allocation is refused, PiP, putting program back, with zap done in the meantime
	as winner). Here only what the motor needs is added: tuning without motor command, tuning state,
	signal and handing over program to Standby screen."""

	def __init__(self, slot, la_cedare):
		self.slot = slot
		self.frontend = None
		self._cerere = 0
		def cedat(motiv):
			self._cerere += 1
			cerere = self._cerere
			try:
				# Surrender synchronously stops the motor through the borrowed frontend, then releases this alias too.
				if la_cedare is not None:
					la_cedare(motiv)
			finally:
				if cerere == self._cerere:
					self.frontend = None
		self.luare = _gasire().LuareTuner("Rotirea antenei", la_cedare=cedat)
		self._citire_lenta = False
		self._ultimul_semnal = None

	def ia(self, la_gata):
		"""la_gata(True, "") with frontend taken, or la_gata(False, "busy" | "recording"); can come on the spot"""
		self._cerere += 1
		cerere = self._cerere
		def gata(ok, motiv):
			if cerere != self._cerere:
				return
			if ok:
				self.frontend = self.luare.frontend
				self._citire_lenta = False
			la_gata(ok, motiv)
		self.luare.ia(self.slot, gata, sesiuneInfoBar())

	def programOprit(self):
		return bool(self.luare.am_oprit_canalul)

	def tineMinteProgramul(self, ref):
		"""program stopped at a previous yielding (HdsMotorComenzi, G3) switches to current taking: LuareTuner puts it back
		upon release like any program stopped by it (pune_canalul_la_loc), with zap done in the meantime as winner. Only if
		the taking has not already stopped a program (that one remains)."""
		l = self.luare
		if ref is not None and not l.am_oprit_canalul:
			l.am_oprit_canalul, l.oldref = True, ref

	def acorda(self, tp, fara_motor):
		"""Tuning with motor (fara_motor=False) is HdsGasireSemnal.tune. Variant without motor command (kernel
		sets switches, voltage and tone, but does not send motor command, sec.cpp:497-498) does not exist there; it
		is done here with same fields (copie_tp) and same conversion (ScanerSatelit.in_parametri), changing
		only setDVBS(parm, True). Returns True if kernel received tuning: on the right path tune() sets TUNING
		state on the spot (frontend.cpp:2529-2533); on error returns a code and state remains the previous one."""
		if self.frontend is None or not tp:
			return False
		# last signal value is from the previous tuning: no longer shown during slow reading pause
		self._ultimul_semnal = None
		try:
			g = _gasire()
			if not fara_motor:
				cod = g.acordeaza(self.frontend, tp)
			else:
				cod = _acordFaraMotor(self.frontend, tp)
		except Exception as e:
			jurnal("acordul pe tunerul %s a dat eroare: %r" % (numeTuner(self.slot), e))
			return False
		if cod != 0:
			jurnal("nucleul a refuzat acordul pe tunerul %s (cod %d)" % (numeTuner(self.slot), cod))
			return False
		return self.stareAcord() == "TUNING"

	def stareAcord(self):
		"""IDLE / TUNING / FAILED / LOCKED / LOSTLOCK, or "" if it cannot be read"""
		if self.frontend is None:
			return ""
		try:
			d = {}
			self.frontend.getFrontendStatus(d)
			return d.get("tuner_state", "")
		except Exception:
			return ""

	def semnal(self):
		"""Keep raw power available for alignment and report quality only on confirmed RF."""
		gol = {"prins": False, "calitate": None, "citit": False}
		if self.frontend is None:
			return gol
		# _citire_lenta: False or the timestamp until which readings are paused after a long read. During pause: the last
		# value of the same tuning without movement in between (acorda() and starting a movement clear it), otherwise "pause":
		# the signal row remains empty for a few seconds, showing neither an old value nor "cannot read".
		if self._citire_lenta and acum() < self._citire_lenta:
			ultimul = getattr(self, "_ultimul_semnal", None)
			return dict(ultimul) if ultimul else dict(gol, pauza=True)
		# A failed or partial read must not revive the previous lock during backoff.
		self._ultimul_semnal = None
		inceput = acum()
		try:
			d = {}
			self.frontend.getFrontendStatus(d)
		except Exception:
			return gol
		if acum() - inceput > CITIRE_SEMNAL_MAX_S:
			self._citire_lenta = acum() + PAUZA_CITIRE_LENTA_S
			jurnal("citirea semnalului a tinut peste 50 ms pe tunerul %s; urmatoarea peste %d s" % (numeTuner(self.slot), PAUZA_CITIRE_LENTA_S))
		if "tuner_locked" not in d:
			return {"prins": False, "calitate": None, "citit": False}
		try:
			# The frontend masks power before lock. Use the same sample's unmasked
			# level for alignment only, never as evidence of reception.
			nivel = d.get("tuner_signal_power")
			brut = d.get("tuner_signal_power_raw")
			if d["tuner_locked"] == 0 and type(brut) is int and 0 <= brut <= 65535:
				nivel = brut
			putere = _gasire().la_suta(nivel)
		except Exception:
			putere = None
		if not d["tuner_locked"] or not semnalConfirmat(d):
			self._ultimul_semnal = dict(gol, putere=putere, citit=True)
			return self._ultimul_semnal
		try:
			calitate = _gasire().la_suta(d.get("tuner_signal_quality"))
		except Exception:
			calitate = None
		rez = {"prins": True, "calitate": calitate, "putere": putere, "citit": True}
		try:
			v = int(d.get("tuner_signal_quality_db"))
			if 0 < v < 0x12345:
				rez["snr_db"] = v / 100.0
		except (TypeError, ValueError):
			pass
		self._ultimul_semnal = rez
		return rez

	def semnalProaspat(self):
		"""(signal, seconds): a new reading, without pause of slow display reading, with same keys as signal(). Used only
		by automatic fine adjustment (Components/HdsMotorReglajFin.py), which thins out its readings by itself based on how long
		one takes; `secunde` = how long it took. signal() remains whole (test PRM2 runs it alone)."""
		gol = {"prins": False, "calitate": None, "citit": False}
		if self.frontend is None:
			return gol, 0.0
		inceput = acum()
		try:
			d = {}
			self.frontend.getFrontendStatus(d)
		except Exception:
			return gol, acum() - inceput
		durata = acum() - inceput
		if "tuner_locked" not in d:
			return gol, durata
		prins = semnalConfirmat(d)
		try:
			calitate = _gasire().la_suta(d.get("tuner_signal_quality"))
		except Exception:
			calitate = None
		rez = {"prins": prins, "calitate": calitate if prins else None, "citit": True}
		try:
			v = int(d.get("tuner_signal_quality_db"))
			if prins and 0 < v < 0x12345:
				rez["snr_db"] = v / 100.0
		except (TypeError, ValueError):
			pass
		return rez, durata

	def elibereaza(self, reda_canalul=True, la_standby=False):
		"""Tuner released (kernel closes frontend after 3 s, dvb.h:41-47). While the Standby screen is open, the program does not
		start: it is received by the Standby screen, which starts it upon wake-up (Standby.py:71-74).

		`la_standby` without a Standby screen means the user woke the receiver before the motor stop finished
		(second POWER press, within the ~1.6 s wait for double stop): Standby.py:81-84 sets inStandby BEFORE
		standbyCounter += 1, so when the chain started, the screen existed. Upon closing, it started
		prev_running_service, which was None (we had stopped the program, Standby.py:53-56), so nothing started:
		the program sets LuareTuner here, as in a normal exit."""
		l = self.luare
		self._cerere += 1
		# The motor alias is released before any callback or program resume.
		self.frontend = None
		standby = ecranStandby()
		if reda_canalul and standby is not None:
			if l.am_oprit_canalul and standby is not None:
				nav = _navigatie()
				try:
					curent = nav.getCurrentlyPlayingServiceReference()
					if curent is None:
						curent = getattr(nav, "originalPlayingServiceReference", None)
				except Exception:
					curent = None
				ref = curent if curent is not None else getattr(standby, "prev_running_service", None)
				if ref is None:
					ref = l.oldref
				if ref is not None:
					standby.prev_running_service = ref
			l.am_oprit_canalul, l.oldref = False, None
			l.elibereaza(reda_canalul=False)
		else:
			l.elibereaza(reda_canalul=reda_canalul)
