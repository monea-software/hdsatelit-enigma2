# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTunerB.py - the second satellite tuner (tuner B) starts by itself, if it has a signal.
#
# Why it is disabled by default (Components/NimManager.py, primul_satelit): a tuner without a cable, if enabled, would be chosen for
# recordings and would catch nothing. So that the user with two cables is not left with B disabled without knowing, the receiver
# probes it itself, in the background, without any window on the TV:
#
# Only read the locked transponder before standby. Both probes change global SEC state and must wait for idle
# standby. A failed probe is final across restarts unless the user requests another attempt on screen or online.
#
# Probe 2 (receiver in standby, unused): a single caught transponder does not prove that B has its own cable (a
# splitter on A's cable also passes the 1 probe, but then the voltage and tone of the two tuners clash). First A probes T2
# alone, another transponder on the same satellite, on a different band and different polarization (so that a dead transponder
# is not blamed on B); then A stays on T1 and B on T2 at the same time: if both hold the signal, B has its own cable
# and starts fully (written to settings). If not, B remains disabled: "automatic configuration failed".
#
# The user's choice is sacred: tuner B saved manually (tuner screen, even "unconfigured"), or an old setting with its mode
# written in settings, is no longer probed and no longer changed. The state (config.Nims[B].hdsAuto) is visible in Tuner
# Settings (Screens/Satconfig.py) and on the web page (HdsWebControl/scanare_web.py).
#
# Everything on eTimer, on the enigma2 thread; no waiting. The selection logic is in functions without enigma (probed on PC).

import time

PROBA_S = 10                  # cat tries B on a transponder
PAS_MS = 250                  # reading frontends
PRINDERI_LA_RAND = 2          # "caught" = locked on 2 consecutive reads
TINE_S = 2                    # probe 2: both hold the signal for 2s after catching it
REINCERCARE_S = 60            # conditions not met: check again
DUPA_STANDBY_S = 60
FARA_INREGISTRARE_S = 300     # no probe with a scheduled recording earlier than this
CANDIDATI_T2 = 3
BANDA_INALTA_KHZ = 11700000   # Universal LNB: above 11.7 GHz 22 kHz tone

# config.Nims[x].hdsAuto
NEPROBAT, JUMATATE, PORNIT, ESUAT = "", "jumatate", "pornit", "esuat"
CHEIE_RAND = "hds_tuner_b"    # row in Tuner Settings (Screens/Satconfig.py)

_proba = None                 # probe currently running
_sesiune = None
_ceas = None
_motiv = ""                   # why the last probe requested by the user did not start (text for screen and web)
_cerere = None                # (source, target, mode, locked transponder or None while awaiting lock)
_ascultatori = []


def _jurnal(text):
	print("[HdsTunerB] %s" % text)


def _nm():
	from Components.NimManager import nimmanager
	return nimmanager


def _cfg(slot):
	from Components.config import config
	return config.Nims[slot]


def litera(slot):
	return chr(ord("A") + int(slot))


# ---------------------------------------------------------------- rules (no enigma)
def _fbc(slot):
	try:
		return bool(slot.isFBCLink())
	except Exception:
		return False


def perechea(nim_slots):
	"""(A, B): first and second satellite tuner (slots), or None with fewer than two. Extra tuners are not
	probed: internal FBC links are not cables."""
	sat = [s.slot for s in nim_slots if s.isCompatible("DVB-S") and not _fbc(s)]
	return (sat[0], sat[1]) if len(sat) >= 2 else None


def ales_de_om(cfg):
	"""True if the user chose something for the tuner: saved from its screen (hdsAlesDeOm), or mode written in settings by an
	old version or copy, without the probe having started it (an already used receiver, with B untouched, does not have B's
	mode written: the default "nothing" is not written)."""
	if "hdsAlesDeOm" in cfg.content.items and cfg.hdsAlesDeOm.value:
		return True
	stare = cfg.hdsAuto.value if "hdsAuto" in cfg.content.items else NEPROBAT
	if stare == PORNIT:
		return False
	return "configMode" in cfg.content.stored_values


def are_motor(cfg_a):
	"""A has motor: simple mode with positioner, or advanced with an LNB on USALS / positions (3601-3604)."""
	mod = cfg_a.configMode.value
	if mod == "simple":
		return cfg_a.diseqcMode.value == "positioner"
	if mod == "advanced":
		try:
			for x in range(3601, 3605):
				if int(cfg_a.advanced.sat[x].lnb.value) != 0:
					return True
		except Exception:
			pass
		# Individual satellites can have an LNB1.2 without any of the general positions.
		for sat in cfg_a.advanced.sat.values():
			try:
				lnb = int(sat.lnb.value)
				if lnb and cfg_a.advanced.lnb[lnb].diseqcMode.value == "1_2":
					return True
			except (AttributeError, KeyError, TypeError, ValueError):
				continue
	return False


def mod_pentru_b(cfg_a):
	"""B's mode when it starts: "second cable" if A has motor, otherwise "same as A". None if A is not
	configured independently (simple or advanced)."""
	if cfg_a.configMode.value not in ("simple", "advanced"):
		return None
	return "satposdepends" if are_motor(cfg_a) else "equal"


def banda(tp):
	return 1 if tp["frequency"] >= BANDA_INALTA_KHZ else 0


def alege_t2(lista, t1, maxim=CANDIDATI_T2):
	"""Transponders for probe 2, from the satellite list of T1 (the "tp" dicts in HdsGasireSemnal.transpondere): first those on
	a different band AND different polarization, then on a different polarization, then on a different band; never T1. In each
	group, those closest to the middle of their band remain in line following the order in the list."""
	grupe = ([], [], [])
	for tp in lista:
		if tp.get("orbital_position") != t1.get("orbital_position"):
			continue
		alta_pol = tp["polarisation"] != t1["polarisation"]
		alta_banda = banda(tp) != banda(t1)
		if alta_pol and alta_banda:
			grupe[0].append(tp)
		elif alta_pol:
			grupe[1].append(tp)
		elif alta_banda:
			grupe[2].append(tp)
	return (grupe[0] + grupe[1] + grupe[2])[:maxim]


def motiv_fara_proba(inregistrari, transmisii, pip, inregistrare_curand, ecran_tuner):
	"""Text for the user on why the probe cannot start now, or "" if it can."""
	if inregistrari or inregistrare_curand:
		return _("Se înregistrează sau urmează o înregistrare. Proba se face după aceea.")
	if transmisii:
		return _("Un canal se trimite acum în rețea. Proba se face după aceea.")
	if pip:
		return _("Închide imaginea în imagine, apoi încearcă din nou.")
	if ecran_tuner:
		return _("Ecranul tunerului e deschis.")
	return ""


def text_stare(stare, slot_b, slot_a, motiv="", acum=False, web=False, fara_semnal=False):
	"""(row text, what OK does: "probe" | "manual"). Same texts on TV and web; in web without "OK: ..." (there is
	the button). fara_semnal: B failed probe 1 (no lock on A's transponder), usually no cable on input B."""
	b, a = litera(slot_b), litera(slot_a)
	if acum:
		return _("Tuner %s: se probează...") % b, None
	if stare == PORNIT:
		return _("Tuner %s: pornit singur: a găsit semnal") % b, "manual"
	if stare == JUMATATE:
		# short, without asking the user anything
		return _("Tuner %s: verificare automată în așteptare") % b, "manual"
	if stare == ESUAT and fara_semnal:
		text = _("Tuner %s: fără semnal; e normal dacă ai un singur cablu.") % b
		if not web:
			text += " " + _("OK: încearcă din nou")
	elif stare == ESUAT:
		text = _("Tuner %s: configurarea automată n-a reușit.") % b
		if not web:
			text += " " + _("OK: încearcă din nou")
	else:
		text = _("Tuner %s: se verifică în standby după ce urmărești un canal de satelit pe tunerul %s.") % (b, a)
	if motiv:
		# on TV (NimSelection, two rows with RT_WRAP) the reason continues the paragraph: on a new row it would go to the
		# third row, cut off, in languages with the base text longer than one row (measured: masoara_tuner_b_070.py)
		text += ("\n" if web else " ") + motiv
	return text, "proba"


# ---------------------------------------------------------------- status on receiver
def tunerul_b():
	"""(A, B): first and second satellite tuner of the receiver, or None."""
	try:
		return perechea(_nm().nim_slots)
	except Exception:
		return None


def stare():
	"""For screen and web: None (receiver with one satellite tuner, or B chosen by user and not started by probe), otherwise
	{"slot", "letter", "state", "text", "ok"}."""
	pereche = tunerul_b()
	if pereche is None:
		return None
	a, b = pereche
	try:
		cfg = _cfg(b)
	except Exception:
		return None
	st = cfg.hdsAuto.value if "hdsAuto" in cfg.content.items else NEPROBAT
	if ales_de_om(cfg):
		return None
	if st != PORNIT and mod_pentru_b(_cfg(a)) is None:
		return None                  # A is not configured: nothing to probe
	acum = _proba is not None    # during the probe, B's mode is set in memory to same as A
	if not acum and st != PORNIT and cfg.configMode.value != "nothing":
		return None
	if _cerere is not None and not acum:
		text = _("Tuner %s: verificarea va începe în standby.") % litera(b)
		return {"slot": b, "litera": litera(b), "stare": st, "text": text, "text_web": text,
			"ok": "manual", "acum": False}
	# probe 1 stores the transponder only when B locked it; an empty value after "esuat" means probe 1 failed
	fara_semnal = st == ESUAT and not (cfg.hdsTpProba.value if "hdsTpProba" in cfg.content.items else "")
	text, ok = text_stare(st, b, a, _motiv, acum, fara_semnal=fara_semnal)
	text_web = text_stare(st, b, a, _motiv, acum, web=True, fara_semnal=fara_semnal)[0]
	return {"slot": b, "litera": litera(b), "stare": st, "text": text, "text_web": text_web, "ok": ok,
		"acum": acum}


def _scrie(cfg, stare_noua):
	cfg.hdsAuto.value = stare_noua
	cfg.hdsAuto.save()
	try:
		from Components.config import configfile
		configfile.save()
	except Exception as e:
		_jurnal("settings: %r" % (e,))


def asculta(functie):
	if functie not in _ascultatori:
		_ascultatori.append(functie)


def nu_mai_asculta(functie):
	if functie in _ascultatori:
		_ascultatori.remove(functie)


def _anunta():
	for f in list(_ascultatori):
		try:
			f()
		except Exception as e:
			_jurnal("ascultator: %r" % (e,))


def ales_acum_de_om(slot):
	"""From the tuner screen (Satconfig.NimSetup.keySave) and from web: the user saved something for the tuner. From now on, the probe no
	longer touches the tuner."""
	opreste_proba()
	try:
		cfg = _cfg(slot)
		if "hdsAlesDeOm" in cfg.content.items and not cfg.hdsAlesDeOm.value:
			cfg.hdsAlesDeOm.value = True
			cfg.hdsAlesDeOm.save()
	except Exception as e:
		_jurnal("ales de om: %r" % (e,))


# ---------------------------------------------------------------- links with enigma2
def _nav():
	import NavigationInstance
	return NavigationInstance.instance


def _ecran_standby():
	import sys
	modul = sys.modules.get("Screens.Standby")
	return getattr(modul, "inStandby", None) if modul is not None else None


def _ecran_tuner_deschis():
	s = _sesiune
	try:
		dialog = s.current_dialog if s is not None else None
	except Exception:
		dialog = None
	return dialog is not None and dialog.__class__.__name__ == "NimSetup"


def _motiv_acum():
	from Components import HdsGasireSemnal as G
	inceput = G.urmatoarea_inregistrare()
	curand = inceput is not None and inceput - time.time() < FARA_INREGISTRARE_S
	try:
		inregistrari = bool(_nav().getRecordings())
	except Exception:
		inregistrari = False
	transmisii = bool(G._adrese_transmisie())
	pip = bool(getattr(_sesiune, "pipshown", False))
	return motiv_fara_proba(inregistrari, transmisii, pip, curand, _ecran_tuner_deschis())


def _semnal_confirmat(stare):
	# A frontend can still report the previous lock while changing satellite.
	return bool(stare and stare.get("tuner_locked") and stare.get("tuner_state", "LOCKED") == "LOCKED")


def _t1_de_pe_a(a):
	"""The transponder of the channel on A, if A holds it caught now, or None."""
	from Components import HdsGasireSemnal as G
	serviciu = _nav().getCurrentService()
	if serviciu is None:
		return None
	info = serviciu.frontendInfo()
	date = info.getFrontendData() if info is not None else None
	if not date or date.get("tuner_number") != a:
		return None
	st = info.getFrontendStatus() if hasattr(info, "getFrontendStatus") else None
	if not _semnal_confirmat(st):
		return None
	pozitii = [int(x[0]) for x in _nm().getSatListForNim(a)]
	tp = G.transponder_din_serviciu(serviciu, pozitii)
	if tp is None or not _semnal_confirmat(info.getFrontendStatus()):
		return None
	if (info.getFrontendData() or {}).get("tuner_number") != a:
		return None
	return tp


class Proba(object):
	"""A probe (phase 1 or 2). Temporarily puts B in A's mode, takes raw channels, tunes, reads, and at the end puts everything
	back (or writes B as enabled). la_sfarsit(result): "caught" | "not_caught" | "yielded"."""

	def __init__(self, faza, a, b, mod, t1, candidati, la_sfarsit, doar_standby=False):
		self.faza, self.a, self.b, self.mod = faza, a, b, mod
		self.t1, self.candidati = t1, list(candidati)
		self.la_sfarsit = la_sfarsit
		self.canale = {}
		self.pas = ""
		self.termen = 0.0
		self.prinderi = {}
		self.tine_pana = None
		self.vechi = None
		self.ceas = None
		self.standby = None
		self.doar_standby = doar_standby or faza == 2
		self.extensii = None

	# ---- boot
	def porneste(self):
		from enigma import eTimer
		if self.doar_standby:
			ecran = _ecran_standby()
			if ecran is None or _nav().getCurrentService() is not None:
				return self._termina("cedat")
			ecran.onClose.insert(0, self._trezire)
			self.standby = ecran
			# A web zap may start playback without closing the standby screen.
			self.extensii = getattr(_nav(), "playServiceExtensions", None)
			if self.extensii is not None:
				self.extensii.insert(0, self._zap)
		cfg = _cfg(self.b)
		self.vechi = (cfg.configMode.value, cfg.connectedTo.value)
		cfg.connectedTo.value = str(self.a)
		cfg.configMode.value = self.mod
		_nm().sec.update()
		self.ceas = eTimer()
		self.ceas.callback.append(self._pas)
		if self.faza == 1:
			if not self._acord(self.b, self.t1):
				return self._termina("cedat")
			self._incepe_pas("b_t1", (self.b,))
		else:
			self._urmatorul_t2()
		return None

	def _acord(self, slot, tp):
		from enigma import eDVBResourceManager
		from Components import HdsGasireSemnal as G
		canal = self.canale.get(slot)
		if canal is None:
			canal = eDVBResourceManager.getInstance().allocateRawChannel(slot)
			if canal is None:
				_jurnal("tunerul %s nu e liber" % litera(slot))
				return False
			self.canale[slot] = canal
		fe = canal.getFrontend()
		if fe is None:
			return False
		if self.mod == "satposdepends":
			# Both stages test the current position. SEC rejects fixed LNBs with
			# this flag, so check the specific satellite on mixed installations.
			if any(s[0] == tp["orbital_position"] for s in _nm().getRotorSatListForNim(self.a)):
				tp = dict(tp, no_rotor_command_on_tune=True)
			if slot == self.a:
				G.anunta_motorul("tuner B: proba automata")
		cod = G.acordeaza(fe, tp)
		if cod != 0:
			_jurnal("acord refuzat pe %s: %s" % (litera(slot), cod))
			return False
		return True

	def _incepe_pas(self, pas, sloturi):
		self.pas = pas
		self.prinderi = dict((s, 0) for s in sloturi)
		self.tine_pana = None
		self.termen = time.monotonic() + PROBA_S
		self.ceas.start(PAS_MS, False)

	def _urmatorul_t2(self):
		if not self.candidati:
			return self._termina("nehotarat")
		self.t2 = self.candidati.pop(0)
		if not self._acord(self.a, self.t2):
			return self._termina("cedat")
		self._incepe_pas("a_t2", (self.a,))

	# ---- reading
	def _blocat(self, slot):
		canal = self.canale.get(slot)
		fe = canal.getFrontend() if canal is not None else None
		if fe is None:
			return False
		d = {}
		fe.getFrontendStatus(d)
		return _semnal_confirmat(d)

	def _pas(self):
		if self.la_sfarsit is None:
			return
		if _motiv_acum():
			return self._termina("cedat")
		if self.doar_standby and (_ecran_standby() is not self.standby or _nav().getCurrentService() is not None):
			return self._termina("cedat")
		acum = time.monotonic()
		toti = True
		for s in self.prinderi:
			if self._blocat(s):
				self.prinderi[s] += 1
			else:
				self.prinderi[s] = 0
				if self.pas == "ambii" and self.tine_pana is not None:
					return self._termina("neprins")      # someone lost the signal: cable is shared
			if self.prinderi[s] < PRINDERI_LA_RAND:
				toti = False
		if toti:
			if self.pas == "b_t1":
				return self._termina("prins")
			if self.pas == "a_t2":
				# T2 runs on A: now A on T1 and B on T2, at the same time
				if not (self._acord(self.a, self.t1) and self._acord(self.b, self.t2)):
					return self._termina("cedat")
				return self._incepe_pas("ambii", (self.a, self.b))
			if self.tine_pana is None:
				self.tine_pana = acum + TINE_S
			elif acum >= self.tine_pana:
				return self._termina("prins")
			return None
		if acum >= self.termen:
			if self.pas == "a_t2":
				return self._urmatorul_t2()          # the transponder does not work on A either: next
			return self._termina("neprins")
		return None

	# ---- end
	def _zap(self, nav, ref, event, infobar):
		self.opreste()
		return ref

	def _trezire(self):
		# Screen.doClose iterates the actual list. Removing this item would skip service restart.
		self.standby = None
		self._termina("cedat")

	def opreste(self):
		self._termina("cedat")

	def _termina(self, rezultat):
		if self.ceas is not None:
			self.ceas.stop()
		if self.extensii is not None:
			if self._zap in self.extensii:
				self.extensii.remove(self._zap)
			self.extensii = None
		if self.standby is not None:
			try:
				self.standby.onClose.remove(self._trezire)
			except ValueError:
				pass
			self.standby = None
		# raw channels are released: the frontend closes itself after 3s if no one takes it (lib/dvb/dvb.h)
		self.canale = {}
		cfg = _cfg(self.b)
		pornit = rezultat == "prins" and self.faza == 2
		if pornit:
			cfg.configMode.save()
			cfg.connectedTo.save()
		elif self.vechi is not None:
			cfg.configMode.value, cfg.connectedTo.value = self.vechi[0], self.vechi[1]
			try:
				_nm().sec.update()
			except Exception as e:
				_jurnal("sec: %r" % (e,))
		self.vechi = None
		la_sfarsit, self.la_sfarsit = self.la_sfarsit, None
		if la_sfarsit is not None:
			la_sfarsit(rezultat)
		return None


# ---------------------------------------------------------------- starting tests
def _poate():
	"""(A, B, cfg_b, mode) if B can be probed now, otherwise None (no text)."""
	pereche = tunerul_b()
	if pereche is None:
		return None
	a, b = pereche
	cfg_b = _cfg(b)
	if ales_de_om(cfg_b) or cfg_b.configMode.value != "nothing":
		return None
	if cfg_b.hdsAuto.value == PORNIT:
		return None
	mod = mod_pentru_b(_cfg(a))
	if mod is None:
		return None
	return a, b, cfg_b, mod


def incearca_proba1(de_om=False):
	"""Capture only. The standby timer owns all changes to B and SEC."""
	global _cerere, _motiv
	if _proba is not None:
		return ""
	p = _poate()
	if p is None:
		return ""
	a, b, cfg_b, mod = p
	# A queued request may refresh its lock after a channel change, even after a previous failure.
	if cfg_b.hdsAuto.value == JUMATATE or (cfg_b.hdsAuto.value == ESUAT and not de_om and _cerere is None):
		return ""
	if _ecran_standby() is not None:
		return _("Receptorul e în standby.")
	motiv = _motiv_acum() if de_om else ""
	if not motiv:
		try:
			t1 = _t1_de_pe_a(a)
		except Exception as e:
			_jurnal("canalul de pe A: %r" % (e,))
			t1 = None
		if t1 is None:
			# Preserve a manual retry, but never probe the previous satellite.
			if mod == "satposdepends" and _cerere is not None:
				_cerere = (a, b, mod, None) if cfg_b.hdsAuto.value == ESUAT else None
			motiv = _("Pornește un canal de satelit pe tunerul %s, apoi încearcă din nou.") % litera(a)
	if motiv:
		if de_om:
			_motiv = motiv
			_anunta()
		return motiv
	_motiv = ""
	_cerere = (a, b, mod, t1)
	if de_om:
		_anunta()
	return ""


def _porneste_proba1(a, b, cfg_b, mod, t1):
	global _proba

	def gata(rezultat):
		global _proba
		_proba = None
		_jurnal("proba 1 pe %s: %s" % (litera(b), rezultat))
		if rezultat == "prins":
			cfg_b.hdsTpProba.value = _tp_text(t1)
			cfg_b.hdsTpProba.save()
			_scrie(cfg_b, JUMATATE)
			if _ceas is not None:
				_ceas.start(1000, True)
		elif rezultat == "neprins":
			# no transponder kept: stare() tells the person B has no signal (most often no cable on B)
			cfg_b.hdsTpProba.value = ""
			cfg_b.hdsTpProba.save()
			_scrie(cfg_b, ESUAT)
		_anunta()

	_proba = Proba(1, a, b, mod, t1, (), gata, doar_standby=True)
	_anunta()
	try:
		_proba.porneste()
	except Exception as e:
		_jurnal("proba 1: %r" % (e,))
		if _proba is not None:
			_proba._termina("cedat")


# the stream of a multistream transponder (HdsGasireSemnal.CAMPURI_FLUX): the transponders in HdsGasireSemnal.transpondere
# have it only when requested, so it is written here only then, after the 10 core fields
_CAMPURI_FLUX = ("is_id", "pls_mode", "pls_code")


def _tp_text(tp):
	"""The probe's transponder in settings: the 10 core fields and, for a multistream transponder, the stream (13
	numbers); a regular transponder is written as before."""
	from Components import HdsGasireSemnal as G
	campuri = G.CAMPURI_NUCLEU + (_CAMPURI_FLUX if all(tp.get(k) is not None for k in _CAMPURI_FLUX) else ())
	return ",".join(str(int(tp[k])) for k in campuri)


def _tp_din_text(text):
	from Components import HdsGasireSemnal as G
	try:
		valori = [int(x) for x in (text or "").split(",")]
	except ValueError:
		return None
	for campuri in (G.CAMPURI_NUCLEU, G.CAMPURI_NUCLEU + _CAMPURI_FLUX):
		if len(valori) == len(campuri):
			return dict(zip(campuri, valori))
	return None


def incearca_proba2():
	"""Probe 2, in standby. False only if it must be tried again later (recording, transmission)."""
	global _proba
	if _proba is not None or _ecran_standby() is None:
		return True
	p = _poate()
	if p is None:
		return True
	a, b, cfg_b, mod = p
	if cfg_b.hdsAuto.value != JUMATATE:
		return True
	if _nav().getCurrentService() is not None or _motiv_acum():
		return False
	t1 = _tp_din_text(cfg_b.hdsTpProba.value)
	if t1 is None:
		_scrie(cfg_b, NEPROBAT)
		return True
	from Components import HdsGasireSemnal as G
	lista, _sarite = G.transpondere(t1["orbital_position"], _nm().getNimListOfType("DVB-S2").count(b) > 0)
	candidati = alege_t2([x["tp"] for x in lista], t1)
	if not candidati:
		_jurnal("proba 2: niciun alt transponder pe alta banda sau polarizare; B ramane cum e")
		return True

	def gata(rezultat):
		global _proba
		_proba = None
		_jurnal("proba 2 pe %s: %s" % (litera(b), rezultat))
		if rezultat == "prins":
			_scrie(cfg_b, PORNIT)
		elif rezultat == "neprins":
			_scrie(cfg_b, ESUAT)
		_anunta()

	_proba = Proba(2, a, b, mod, t1, candidati, gata)
	try:
		_proba.porneste()
	except Exception as e:
		_jurnal("proba 2: %r" % (e,))
		if _proba is not None:
			_proba._termina("cedat")
	return True


def opreste_proba():
	global _cerere
	_cerere = None
	if _proba is not None:
		_proba.opreste()


def ok_din_ecran(session, inapoi):
	"""OK on the row in Tuner Settings: probe again or tuner B screen (manual configuration)."""
	st = stare()
	if st is None:
		return
	if st["ok"] == "proba":
		incearca_proba1(de_om=True)
		inapoi()
		return
	from Screens.Satconfig import NimSetup
	session.openWithCallback(inapoi, NimSetup, st["slot"])


def _bataie():
	"""Run once per standby stage. Retry only while the receiver is busy."""
	global _cerere
	if _ecran_standby() is None or _proba is not None:
		return
	p = _poate()
	if p is None:
		_cerere = None
		return
	a, b, cfg_b, mod = p
	if cfg_b.hdsAuto.value == JUMATATE:
		if incearca_proba2():
			return
	elif _cerere is None or _cerere[:3] != (a, b, mod):
		_cerere = None
		return
	elif _cerere[3] is None:
		return
	elif _nav().getCurrentService() is None and not _motiv_acum():
		t1, _cerere = _cerere[3], None
		_porneste_proba1(a, b, cfg_b, mod, t1)
		return
	if _ceas is not None:
		_ceas.start(REINCERCARE_S * 1000, True)


def _la_standby(element):
	p = _poate()
	if _ceas is not None and p is not None and ((_cerere is not None and _cerere[3] is not None)
			or p[2].hdsAuto.value == JUMATATE):
		_ceas.start(DUPA_STANDBY_S * 1000, True)


def porneste(session):
	"""Listen for standby, including manual retries after a previous failure."""
	global _sesiune, _ceas
	_sesiune = session
	if tunerul_b() is None:
		return
	from enigma import eTimer
	from Components.config import config
	_ceas = eTimer()
	_ceas.callback.append(_bataie)
	config.misc.standbyCounter.addNotifier(_la_standby, initial_call=False)
