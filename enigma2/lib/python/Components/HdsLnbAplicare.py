# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLnbAplicare.py - everything touching tuner settings and the core for "LNB configuration", in one
# place, for the TV screen (Screens/ConfigLNB.py) and for the web page.
#
# How it is applied (same as "Tuner settings", Screens/Satconfig.py:223-235, with two differences required for safety):
#   1. new values are placed only in the `value` of elements in config.Nims[n], and the core receives them via
#      nimmanager.sec.update() (NimManager.py:134-250 and 252-480 read only `.value`);
#   2. `saved_value` remains the old one until confirmation. configfile.save() writes only saved_value
#      (config.py:1611-1640), so any writing of settings in the 60 seconds, including the one at program shutdown
#      (mytest.py:601-602), puts the previous settings on disk. If the receiver shuts down, crashes, or is
#      turned off by the watchdog before confirmation, it starts by itself on what was there: no hook is needed at
#      boot and no unconfirmed setting can remain on disk. One single
#      exception, without consequences in the core: when switching from simple to advanced mode, the
#      `advanced.lnb.N` / `advanced.sat.X` leftovers in settings that nothing uses (no satellite to LNB N, satellite that
#      is no longer in the list) are no longer written, because ConfigSubDict writes only created children
#      (config.py:1516-1522); the same happens when the tuner switches to advanced from "Tuner settings". Upon return,
#      the same ConfigNothing object from before is put back, with its entire dict, so the next write puts the
#      leftovers back too: after return, settings are as before;
#   3. on "Keep" save() is performed on changed fields and configfile.save(); on "No", EXIT or after 60 seconds
#      the previous values are put back into `value` (newly created fields take their value from creation
#      again, load()), then sec.update() again.
#
# No exception exits the module towards enigma2: apply(), keep(), revert() and every step on eTimer guard themselves.
# A crash ends with a return to the previous state, a true message for the user, and a line in the log; otherwise,
# the exception would reach ePython::call, which calls bsodFatal (lib/python/python.cpp:201-209, main/bsod.cpp) and
# stops enigma2.
#
# Signal test: after sec.update() the running program is NOT retuned. And its immediate restart is not enough: the
# same program takes the kept channel for another 3 s after last use (lib/dvb/dvb.cpp:597-612, 664-686), so without
# a new tune and without the new settings, and the test would show signal with the OLD settings. That is why the
# program stops, waits 3,5 s on eTimer and only then starts again. Nothing waits in the main loop: every step
# is on eTimer (the watchdog stops enigma2 after 60 s of silence). The
# signal is believed only if it is the same program and it started on a tuner that uses the changed LNBs: at
# startup, the core chooses the tuner again (allocateFrontend by score canTune, dvb.cpp:358-389), so when the new LNB
# can no longer tune the channel, it may end up on another tuner, with its unchanged LNB.

import copy
import json
import os
import time
import traceback

from Components import HdsLnb

CALE_INAINTE = "/etc/enigma2/hds-lnb-inainte.json"
# old screen file, written and read by no one; it is deleted once, at the first saved change
CALE_FISIER_VECHI = "/etc/enigma2/hdsconfig_lnb.conf"

SECUNDE_CONFIRMARE = 60
SECUNDE_PROBA = 20
MS_ELIBERARE_CANAL = 3500
MS_PROBA = 500
# the window in which the tuner can have the unconfirmed setting lasts at most 3.5 + 20 + 60 + 3.5s; a scheduled
# recording that would prepare in it would tune with the unconfirmed setting, so then nothing is applied
SECUNDE_FARA_INREGISTRARE = 120

LIBER = "liber"
PROBA = "proba"
CONFIRMARE = "confirmare"
REVENIRE = "revenire"

# screens that hold the tuner or its settings; as long as one is open, nothing from the web page is applied
ECRANE_OCUPATE = ("NimSetup", "ServiceScan", "ScanSetup", "ScanerSatelit", "ScanerMaiMultiSateliti", "Satfinder",
	"HdsDishMotorEcran", "PositionerSetup", "HdsPositionerSetup", "DiseqcTester", "HdsDabPrincipal",
	"HdsT2miPrincipal", "ConfigLNB")
NUME_COORDONATOR = "hdsatelit_hds_coordonator"


def _jurnal(text):
	print("[HdsLnbAplicare] %s" % text)


def _descrie(eroare):
	"""the exception in a single line, with the place where it crashed (the log does not receive a full "Traceback")"""
	loc = ""
	try:
		cadru = traceback.extract_tb(eroare.__traceback__)[-1]
		loc = " la %s:%d" % (os.path.basename(cadru.filename), cadru.lineno)
	except Exception:
		pass
	return "%s: %s%s" % (type(eroare).__name__, eroare, loc)


def _nimmanager():
	from Components.NimManager import nimmanager
	return nimmanager


def _navigatie():
	try:
		import NavigationInstance
		return NavigationInstance.instance
	except Exception:
		return None


def _standby():
	"""the Standby screen while the receiver is in standby (Screens/Standby.py:81-84), otherwise None"""
	try:
		from Screens.Standby import inStandby
	except Exception:
		return None
	return inStandby


def _pipDeschis():
	try:
		from Screens.InfoBar import InfoBar
		bara = InfoBar.instance
		return bool(bara is not None and getattr(bara.session, "pipshown", False))
	except Exception:
		return False


def _referinta(ref):
	"""the text of a program reference, so that two references can be compared (on the receiver they are eServiceReference)"""
	if ref is None:
		return None
	try:
		return ref.toString()
	except Exception:
		return str(ref)


def _ceas(functie):
	from enigma import eTimer
	t = eTimer()
	try:
		t.callback.append(functie)
		legatura = None
	except AttributeError:
		legatura = t.timeout.connect(functie)
	return t, legatura


def _scrieAtomic(cale, text):
	"""in .new, fsync, then os.replace (with retries); the real file is never opened with "w" """
	nou = cale + ".nou"
	with open(nou, "w", encoding="utf-8") as f:
		f.write(text)
		f.flush()
		try:
			os.fsync(f.fileno())
		except OSError:
			pass
	ultima = None
	for _i in range(5):
		try:
			os.replace(nou, cale)
			return
		except OSError as eroare:
			ultima = eroare
	raise ultima


def _ordonate(perechi):
	"""the order in which notifications in NimManager do what is needed: configMode makes `advanced` (1347-1379),
	sat.*.lnb makes LNB sections (1306-1345), lnb.*.lof and lnb.*.diseqcMode make their fields (1208-1304)"""
	def rang(pereche):
		cale = pereche[0]
		if cale == "configMode":
			return 0
		if cale.startswith("advanced.sat.") and cale.endswith(".lnb"):
			return 1
		if cale.startswith("advanced.lnb.") and cale.endswith(".lof"):
			return 2
		if cale.startswith("advanced.lnb.") and cale.endswith(".diseqcMode"):
			return 3
		return 4
	return sorted(perechi, key=rang)


def instantaneu(cfg):
	"""(leaves, sleeping): the text value of each leaf of the tuner and, for `advanced` when it is ConfigNothing, the
	old values from settings that it keeps in saved_value (config.py:1558-1571), put on paths"""
	frunze = {}
	adormite = {}
	for cale, el in HdsLnb.frunze(cfg):
		if HdsLnb._esteNimic(el):
			if isinstance(el.saved_value, dict):
				_aplatizeaza(el.saved_value, cale, adormite)
			continue
		try:
			frunze[cale] = HdsLnb.textElement(el)
		except Exception:
			pass
	return frunze, adormite


def _aplatizeaza(dictionar, prefix, rez):
	for cheie, valoare in dictionar.items():
		cale = "%s.%s" % (prefix, cheie)
		if isinstance(valoare, dict):
			_aplatizeaza(valoare, cale, rez)
		else:
			rez[cale] = valoare


def _pastreazaNimic(cfg):
	"""in simple mode: (the ConfigNothing object of `advanced`, a deep copy of the dict from saved_value), taken
	before any write; otherwise None"""
	el = HdsLnb.element(cfg, "advanced")
	if el is None or not HdsLnb._esteNimic(el):
		return None
	return el, copy.deepcopy(el.saved_value)


def _punLaLocNimic(cfg, nimic):
	"""upon return, the same ConfigNothing in place of the `advanced` section made by conversion
	(NimManager.configModeChanged), so that settings receives the entire dict again, with the leftovers that the section does
	not write. Order matters: the assignment puts into saved_value what the parent section keeps (config.py:1545-1551), and after
	a configfile.save() in the window the dict without leftovers is already there; that is why the good copy is put AFTER. A
	later conversion makes `advanced` again from it, like at boot."""
	if nimic is None:
		return
	obiect, dictionar = nimic
	try:
		if HdsLnb._valoare(cfg, "configMode") == "advanced":
			# the mode did not return: without a section, updateAdvanced would crash
			return
		if HdsLnb.element(cfg, "advanced") is not obiect:
			cfg.advanced = obiect
		obiect.saved_value = copy.deepcopy(dictionar)
	except Exception as eroare:
		_jurnal("punerea la loc a lui advanced (%s)" % _descrie(eroare))


class EroareScriere(Exception):
	pass


def scrieValori(cfg, perechi):
	"""Sets values only in `value`, in the correct order, then rereads; any field that does not receive the exact requested
	text (missing element, unknown choice) stops everything with EroareScriere."""
	for cale, text in _ordonate(perechi):
		el = HdsLnb.element(cfg, cale)
		if el is None or HdsLnb._esteNimic(el):
			raise EroareScriere(cale)
		if HdsLnb.textElement(el) != text:
			el.value = el.fromstring(text)
	for cale, text in perechi:
		el = HdsLnb.element(cfg, cale)
		if el is None or HdsLnb.textElement(el) != text:
			raise EroareScriere(cale)


def restaureaza(cfg, frunze):
	"""previous values back in `value`: leaves that existed take the text from the snapshot, newly created ones take
	their value from creation (load(): saved_value or default). saved_value is not touched. Returns the list of
	paths that did not match upon reread (it is written to the log, not retried)."""
	perechi = []
	noi = []
	for cale, el in HdsLnb.frunze(cfg):
		if HdsLnb._esteNimic(el):
			continue
		if cale in frunze:
			perechi.append((cale, frunze[cale]))
		else:
			noi.append((cale, el))
	for cale, text in _ordonate(perechi):
		el = HdsLnb.element(cfg, cale)
		if el is not None and HdsLnb.textElement(el) != text:
			try:
				el.value = el.fromstring(text)
			except Exception as eroare:
				_jurnal("intoarcerea campului %s: %s" % (cale, eroare))
	for cale, el in noi:
		try:
			el.load()
		except Exception as eroare:
			_jurnal("campul nou %s: %s" % (cale, eroare))
	rele = []
	for cale, text in frunze.items():
		el = HdsLnb.element(cfg, cale)
		if el is None or HdsLnb._esteNimic(el) or HdsLnb.textElement(el) != text:
			rele.append(cale)
	return rele


def _schimbateDupa(date, cfg):
	"""paths that changed since saving (from "Tuner settings", "Antenna rotation" or elsewhere): current value versus
	the one written in the copy at saving, on paths that exist both now and then. Paths that no longer exist
	(e.g., `advanced` after a reboot in simple mode) do not change anything of what the return does."""
	dupa = date.get("dupa") or {}
	acum = instantaneu(cfg)[0]
	return sorted(cale for cale, text in acum.items() if cale in dupa and dupa[cale] != text)


def serviciulCurent():
	"""the running program, if it is a satellite one: tuner, orbital, frequency (kHz), polarization and reference"""
	nav = _navigatie()
	if nav is None:
		return None
	try:
		serviciu = nav.getCurrentService()
		info = serviciu and serviciu.frontendInfo()
		if info is None:
			return None
		date = info.getFrontendData() or {}
		tp = info.getTransponderData(True) or {}
		if tp.get("tuner_type") != "DVB-S":
			return None
		return {"slot": int(date.get("tuner_number", -1)), "orbital": int(tp.get("orbital_position", -1)),
			"frecventa": int(tp.get("frequency", 0)), "polarizare": int(tp.get("polarization", 0)),
			"ref": nav.getCurrentlyPlayingServiceReference()}
	except Exception as eroare:
		_jurnal("programul care ruleaza: %s" % eroare)
		return None


def citesteSemnal():
	"""(locked, calitate_procent, tuner): signal of the running program and the tuner the kernel put it on (tuner_number
	from getFrontendData, frontend.cpp:1483; missing while the channel does not yet have a tuner). getFrontendStatus()
	WITHOUT argument returns the dictionary (lib/service/iservice.h:452, servicedvb.cpp:2061-2076). Quality is on the
	0-65536 scale only when the kernel knows how to calculate it in dB (frontend.cpp:960-966); otherwise it is raw
	SNR, with a different scale, and no percentage is shown. None in place of what is unknown."""
	nav = _navigatie()
	try:
		serviciu = nav and nav.getCurrentService()
		info = serviciu and serviciu.frontendInfo()
		stare = info.getFrontendStatus() if info is not None else None
		date = info.getFrontendData() if info is not None else None
	except Exception:
		return None, None, None
	tuner = None
	if isinstance(date, dict) and date.get("tuner_number") is not None:
		try:
			tuner = int(date.get("tuner_number"))
		except (TypeError, ValueError):
			tuner = None
	if not isinstance(stare, dict) or "tuner_locked" not in stare:
		return None, None, tuner
	prins = bool(stare.get("tuner_locked"))
	calitate = None
	if prins and stare.get("tuner_signal_quality_db") is not None:
		try:
			calitate = max(0, min(100, int(stare.get("tuner_signal_quality", 0)) * 100 // 65536))
		except (TypeError, ValueError):
			calitate = None
	return prins, calitate, tuner


def _motivInregistrare(nav):
	"""why it cannot be applied now due to recordings, or None"""
	if nav is None:
		return None
	try:
		inregistrari = nav.getRecordings()
	except Exception:
		inregistrari = None
	if inregistrari:
		return _("Se înregistrează acum. Schimbă LNB-ul după ce se termină înregistrarea.")
	try:
		# next preparation of a recording, like Navigation.py:36 (-1: none)
		urmatoarea = float(nav.RecordTimer.getNextRecordingTime())
	except Exception:
		return None
	if 0 <= urmatoarea and urmatoarea - time.time() <= SECUNDE_FARA_INREGISTRARE:
		return _("În mai puțin de două minute pornește o înregistrare programată. Schimbă LNB-ul după ce se termină.")
	return None


def _neprimite():
	return _("Setările de dinainte sunt puse la loc, dar tunerul nu le-a primit acum. Repornește receptorul.")


class _Aplicare(object):
	def __init__(self):
		self.faza = LIBER
		self.plan = None
		self.slot = -1
		self.frunze = None
		self.adormite = None
		self.nimic = None
		self.legate = set()
		self.ascultatori = []
		self.secunde = 0
		self.mesaj = ""
		self.ref = None
		self.proba = {}
		self.de_unde = ""
		self._pas = None
		self._ceasObj = None
		self._legatura = None
		self._inceput_proba = 0.0

	# ------------------------------------------------------------ clock and listeners

	def _porneste(self, ms, pas):
		if self._ceasObj is None:
			self._ceasObj, self._legatura = _ceas(self._bate)
		self._pas = pas
		self._ceasObj.start(ms, True)

	def _opreste(self):
		self._pas = None
		if self._ceasObj is not None:
			self._ceasObj.stop()

	def _bate(self):
		pas = self._pas
		self._pas = None
		if pas is None:
			return
		try:
			pas()
		except Exception as eroare:
			_jurnal("pasul %s a cazut (%s)" % (getattr(pas, "__name__", "?"), _descrie(eroare)))
			self._dupaCadere()

	def _dupaCadere(self):
		"""after an exception: back to what was there; the phase reaches FREE or has a clock started, so it does not remain stuck on
		the unconfirmed setting, without expiration"""
		if self.faza in (PROBA, CONFIRMARE):
			try:
				self.revino("eroare")
			except Exception as eroare:
				_jurnal("intoarcerea dupa cadere (%s)" % _descrie(eroare))
		if self.faza != LIBER and self._pas is None:
			self.faza = LIBER
			self.ref = None
			self._anunta()

	def _anunta(self):
		for f in list(self.ascultatori):
			try:
				f()
			except Exception as eroare:
				_jurnal("ascultator: %s" % eroare)

	# ------------------------------------------------------------ state

	def stare(self):
		return {"faza": self.faza, "slot": self.slot, "secunde": self.secunde, "mesaj": self.mesaj,
			"proba": dict(self.proba), "intrebare": self.intrebare() if self.faza == CONFIRMARE else "",
			"rezumat": list(self.plan["rezumat"]) if self.plan else [], "de_unde": self.de_unde}

	def textProba(self):
		p = self.proba
		if self.faza == PROBA:
			return _("Verific semnalul pe %s") % p.get("satelit", "")
		if not p.get("facuta"):
			return p.get("motiv", "")
		if p.get("prins"):
			if p.get("calitate") is not None:
				return _("Semnal recepționat pe %s, calitate %d %%.") % (p.get("satelit", ""), p["calitate"])
			return _("Semnal recepționat pe %s.") % p.get("satelit", "")
		return _("Nu recepționez semnal pe %s cu noile setări.") % p.get("satelit", "")

	def intrebare(self):
		return "%s\n%s %s" % (self.textProba(), _("Păstrezi noile setări?"),
			_("Dacă nu răspunzi, revin singur la ce era. Secunde rămase: %d.") % max(0, self.secunde))

	def raspunsImplicit(self):
		"""question cursor: on "Yes" only when signal was locked (revision, M6)"""
		return bool(self.proba.get("prins"))

	def _motivFaza(self):
		if self.faza == REVENIRE:
			return _("Receptorul pornește din nou programul. Încearcă peste câteva secunde.")
		return _("O altă schimbare de LNB așteaptă confirmarea.")

	# ------------------------------------------------------------ applying

	def _actualizeazaNucleul(self, nm):
		"""sec.update() guarded: (True, ms) or (False, ms), with the crash written in the log"""
		t0 = time.time()
		try:
			nm.sec.update()
		except Exception as eroare:
			_jurnal("sec.update() a cazut (%s)" % _descrie(eroare))
			return False, int((time.time() - t0) * 1000)
		return True, int((time.time() - t0) * 1000)

	def _intoarce(self, nm, cfg, frunze, nimic, nucleu=True):
		"""the only way back, for any crash and for "No": previous values (restore), `advanced` put back when it was
		ConfigNothing, then sec.update() (only if the core had received something). True when the core has the previous
		settings again. Does not throw."""
		try:
			rele = restaureaza(cfg, frunze)
			if rele:
				_jurnal("la intoarcere %d campuri nu s-au potrivit (primul: %s); nu reiau" % (len(rele), rele[0]))
		except Exception as eroare:
			_jurnal("intoarcerea valorilor a cazut (%s)" % _descrie(eroare))
		_punLaLocNimic(cfg, nimic)
		if not nucleu:
			return True
		return self._actualizeazaNucleul(nm)[0]

	def aplica(self, plan, de_unde="televizor", nm=None):
		"""(True, "") if it was applied and the test started, otherwise (False, reason). Does not throw."""
		nm = nm or _nimmanager()
		if self.faza != LIBER:
			return False, self._motivFaza()
		if plan.get("oprire"):
			return False, plan["oprire"]
		if plan.get("schimbare_satelit") or plan.get("adaugati") or plan.get("eliminati"):
			from Components import HdsCautareOarba
			if HdsCautareOarba.cautare().in_curs():
				return False, _("O căutare oarbă e în curs. Oprește-o înainte de a schimba satelitul.")
		if not plan.get("tinta") or not plan.get("schimbari"):
			return False, _("Nu ai schimbat nimic.")
		motiv = _motivInregistrare(_navigatie())
		if motiv:
			return False, motiv
		litera = chr(ord("A") + plan["slot"])
		try:
			cfg = nm.getNimConfig(plan["slot"])
			if HdsLnb.amprenta(cfg) != plan.get("amprenta"):
				return False, _("Setările tunerului s-au schimbat între timp. Verifică din nou.")
			serviciu = serviciulCurent()
			frunze, adormite = instantaneu(cfg)
			nimic = _pastreazaNimic(cfg)
		except Exception as eroare:
			# nothing written yet: the tuner is as it was
			_jurnal("citirea tunerului %s inainte de aplicare a cazut (%s)" % (litera, _descrie(eroare)))
			return False, _("Nu am putut aplica setările (%s). Am revenit la ce era.") % _("eroare internă, scrisă în jurnal")
		# from here to the test everything is guarded: an exception from a NimManager notifier (at `el.value = ...`)
		# or from sec.update() ends with a return to what was there, not with enigma2's error screen
		cauza = None
		nucleu = False
		durata = 0
		try:
			inainte = set(nm.getConfiguredSats() or ())
			asteptati = set(inainte)
			eliminati = set(plan.get("eliminati", ()))
			asteptati.update(plan.get("adaugati", ()))
			if plan.get("schimbare_satelit"):
				din, spre = plan["schimbare_satelit"]
				eliminati.add(din)
				asteptati.add(spre)
			if eliminati:
				legate = HdsLnb.tunereCuAcelasiLnb(nm, plan["slot"])
				altele = set(p[0] for n in nm.nim_slots if n.slot not in legate
					for p in nm.getSatListForNim(n.slot))
				asteptati.difference_update(eliminati - altele)
			scrieValori(cfg, plan["tinta"])
			nucleu = True
			t0 = time.time()
			nm.sec.update()
			durata = int((time.time() - t0) * 1000)
			dupa = set(nm.getConfiguredSats() or ())
			if dupa != asteptati:
				cauza = _("alți sateliți")
				_jurnal("satelitii configurati s-au schimbat (%d inainte, %d dupa); intorc la ce era" % (len(inainte),
					len(dupa)))
		except EroareScriere as eroare:
			cauza = str(eroare)
			_jurnal("campul %s nu a primit valoarea ceruta; intorc la ce era" % eroare)
		except Exception as eroare:
			cauza = _("eroare internă, scrisă în jurnal")
			_jurnal("aplicarea pe tunerul %s a cazut (%s); intorc la ce era" % (litera, _descrie(eroare)))
		if cauza is not None:
			if self._intoarce(nm, cfg, frunze, nimic, nucleu):
				return False, _("Nu am putut aplica setările (%s). Am revenit la ce era.") % cauza
			return False, "%s %s" % (_("Nu am putut aplica setările."), _neprimite())
		self.faza = PROBA
		self.plan = plan
		self.slot = plan["slot"]
		self.frunze = frunze
		self.adormite = adormite
		self.nimic = nimic
		self.legate = HdsLnb.tunereCuAcelasiLnb(nm, self.slot, plan.get("motor_schimbat", plan.get("motor")))
		self.de_unde = de_unde
		self.mesaj = ""
		self.ref = None
		self.proba = {"facuta": False, "prins": None, "calitate": None, "satelit": "", "motiv": ""}
		_jurnal("tunerul %s: %d campuri schimbate, sec.update() %d ms, din %s" % (litera, len(plan["schimbari"]),
			durata, de_unde))
		try:
			self._pornesteProba(serviciu, nm)
		except Exception as eroare:
			_jurnal("pornirea probei a cazut (%s)" % _descrie(eroare))
			self._dupaCadere()
			return False, self.mesaj
		self._anunta()
		return True, ""

	def _pornesteProba(self, serviciu, nm):
		if serviciu is None or serviciu.get("slot") not in self.legate:
			self.proba["motiv"] = _("Nu am putut verifica semnalul: nu rula niciun canal de satelit pe acest tuner.")
			self._intraInConfirmare()
			return
		if serviciu.get("orbital") not in self.plan.get("sateliti", ()):
			self.proba["motiv"] = _("Canalul care rula e pe alt LNB decât cel schimbat, deci nu am ce verifica.")
			self._intraInConfirmare()
			return
		if _pipDeschis():
			# channel shared with picture-in-picture is not retuned (dvb.cpp:615-624): the test would show the signal locked
			# with the old settings, so it is not done
			self.proba["motiv"] = _("Nu am putut verifica semnalul: imaginea în imagine (PiP) ține canalul deschis.")
			self._intraInConfirmare()
			return
		nav = _navigatie()
		self.ref = serviciu.get("ref")
		self.proba["satelit"] = HdsLnb._numeSatelit(nm, serviciu["orbital"])
		try:
			nav.stopService()
		except Exception as eroare:
			_jurnal("oprirea programului pentru proba: %s" % eroare)
		self._porneste(MS_ELIBERARE_CANAL, self._reacordeazaPentruProba)

	def _reacordeaza(self):
		"""starts the stopped program again; True only if it started now. In standby nothing starts: it gives it to the
		Standby screen, which starts it upon wake-up (Standby.py:73-75). Standby remembers the program only when it stopped
		it (52-58); here the program was already stopped by us, so without this the screen remained black upon wake-up."""
		nav = _navigatie()
		if nav is None or self.ref is None:
			return False
		standby = _standby()
		if standby is not None:
			try:
				if getattr(standby, "prev_running_service", None) is None and \
						getattr(standby, "paused_service", None) is None:
					standby.prev_running_service = self.ref
					_jurnal("in standby: programul porneste la trezire")
			except Exception as eroare:
				_jurnal("programul pentru trezire (%s)" % _descrie(eroare))
			return False
		try:
			nav.playService(self.ref, checkParentalControl=False, forceRestart=True)
		except Exception as eroare:
			_jurnal("pornirea programului (%s)" % _descrie(eroare))
			return False
		return True

	def _reacordeazaPentruProba(self):
		if not self._reacordeaza():
			if _standby() is not None:
				self._probaNefacuta(_("Nu am putut verifica semnalul: receptorul a intrat în standby."), "standby")
			else:
				self._probaNefacuta(_("Nu am putut verifica semnalul: programul nu a pornit din nou."),
					"programul nu a pornit")
			return
		self._inceput_proba = time.time()
		self._porneste(MS_PROBA, self._bataieProba)

	def _refCurenta(self):
		nav = _navigatie()
		try:
			return _referinta(nav.getCurrentlyPlayingServiceReference()) if nav is not None else None
		except Exception:
			return None

	def _probaNefacuta(self, motiv, pentru_jurnal):
		self.proba.update({"facuta": False, "prins": None, "calitate": None, "motiv": motiv})
		_jurnal("proba nefacuta: %s" % pentru_jurnal)
		self._intraInConfirmare()

	def _bataieProba(self):
		prins, calitate, tuner = citesteSemnal()
		trecut = time.time() - self._inceput_proba
		acum = self._refCurenta()
		if acum is not None and acum != _referinta(self.ref):
			# switching timer, web page or other screen: the signal would be of another program
			self._probaNefacuta(_("Nu am putut verifica semnalul: între timp a pornit alt canal."), "alt canal")
			return
		if tuner is not None and tuner not in self.legate:
			self._probaNefacuta(_("Nu am putut verifica semnalul: canalul a pornit pe tunerul %s, care nu folosește "
				"acest LNB.") % chr(ord("A") + tuner), "canalul pe tunerul %s" % chr(ord("A") + tuner))
			return
		if prins and tuner is not None:
			self.proba.update({"facuta": True, "prins": True, "calitate": calitate})
			_jurnal("proba: semnal prins in %.1f s" % trecut)
			self._intraInConfirmare()
			return
		if trecut >= SECUNDE_PROBA:
			if prins:
				# locked, but the core did not say on which tuner: it cannot be known if it is the changed LNB
				self._probaNefacuta(_("Nu am putut verifica semnalul: nu știu pe ce tuner a pornit canalul."),
					"tuner necunoscut")
				return
			self.proba.update({"facuta": True, "prins": False, "calitate": None})
			_jurnal("proba: fara semnal dupa %d s" % SECUNDE_PROBA)
			self._intraInConfirmare()
			return
		self._anunta()
		self._porneste(MS_PROBA, self._bataieProba)

	def _intraInConfirmare(self):
		self.faza = CONFIRMARE
		self.secunde = SECUNDE_CONFIRMARE
		self._anunta()
		self._porneste(1000, self._secunda)

	def _secunda(self):
		if self.faza != CONFIRMARE:
			return
		self.secunde -= 1
		if self.secunde <= 0:
			self.revino("expirat")
			return
		self._anunta()
		self._porneste(1000, self._secunda)

	# ------------------------------------------------------------ saving and restoring

	def pastreaza(self, nm=None):
		"""does not throw: if saving crashes, saved_value is put back and the tuner returns to what was there"""
		if self.faza not in (PROBA, CONFIRMARE):
			return None
		# saved right in the 3.5s of channel release: the program starts only after them, without test
		asteapta_program = self._pas == self._reacordeazaPentruProba
		self._opreste()
		salvate = []
		try:
			nm = nm or _nimmanager()
			cfg = nm.getNimConfig(self.slot)
			for cale, _text in self.plan["tinta"]:
				el = HdsLnb.element(cfg, cale)
				if el is not None and not HdsLnb._esteNimic(el):
					salvate.append((el, el.saved_value))
					el.save()
		except Exception as eroare:
			# otherwise the next configfile.save() would write a half-new state
			for el, vechi in reversed(salvate):
				try:
					el.saved_value = vechi
				except Exception:
					pass
			_jurnal("pastrarea a cazut (%s); intorc la ce era" % _descrie(eroare))
			self.revino("eroare", nm)
			return self.mesaj
		try:
			from Components.config import configfile
			configfile.save()
		except Exception as eroare:
			_jurnal("scrierea setarilor (%s)" % _descrie(eroare))
		try:
			# "after" = state at saving: "What was before" is used only as long as the tuner remained like that (m2)
			_scrieAtomic(CALE_INAINTE, json.dumps({"slot": self.slot, "cand": time.strftime("%d.%m.%Y %H:%M"),
				"frunze": self.frunze, "adormite": self.adormite, "rezumat": self.plan.get("rezumat", []),
				"schimbare_satelit": self.plan.get("schimbare_satelit"),
				"adaugati": self.plan.get("adaugati", []), "eliminati": self.plan.get("eliminati", []),
				"dupa": instantaneu(cfg)[0]}, ensure_ascii=False, indent=1, sort_keys=True))
		except Exception as eroare:
			_jurnal("copia de dinainte (%s): %s" % (CALE_INAINTE, eroare))
		self._stergeFisierulVechi()
		_jurnal("tunerul %s: setarile noi pastrate" % chr(ord("A") + self.slot))
		self.mesaj = _("Am păstrat noile setări.")
		self.nimic = None
		self.faza = LIBER
		if asteapta_program:
			self.faza = REVENIRE
			try:
				self._porneste(MS_ELIBERARE_CANAL, self._reiaProgramul)
			except Exception as eroare:
				_jurnal("ceasul pentru program (%s)" % _descrie(eroare))
				self.faza = LIBER
		if self.faza == LIBER:
			self.ref = None
		self._anunta()
		return self.mesaj

	def _stergeFisierulVechi(self):
		try:
			if os.path.isfile(CALE_FISIER_VECHI):
				os.remove(CALE_FISIER_VECHI)
				_jurnal("sters %s: il scria ecranul vechi si nu il citea nimic" % CALE_FISIER_VECHI)
		except OSError as eroare:
			_jurnal("stergerea %s: %s" % (CALE_FISIER_VECHI, eroare))

	def _inregistrariAtinse(self):
		"""how many recordings are running now on a tuner with the changed LNB and on one of its satellites. At application there
		were none (aplica() refuses otherwise), so they started in the window, tuned with the new settings; sec.update() does not
		retune them."""
		nav = _navigatie()
		try:
			inregistrari = list(nav.getRecordings() or []) if nav is not None else []
		except Exception:
			return 0
		sateliti = set(self.plan.get("sateliti", ())) if self.plan else set()
		n = 0
		for inregistrare in inregistrari:
			try:
				info = inregistrare.frontendInfo()
				date = info.getFrontendData() or {}
				tp = info.getTransponderData(True) or {}
				if int(date.get("tuner_number", -1)) in self.legate and int(tp.get("orbital_position", -1)) in sateliti:
					n += 1
			except Exception:
				continue
		return n

	def revino(self, motiv="om", nm=None):
		"""idempotent: a second call (e.g., the answer to an already closed question) does nothing more. Does not throw: the
		phase reaches RETURN (with clock) or FREE, either way sec.update() would run."""
		if self.faza not in (PROBA, CONFIRMARE):
			return None
		self._opreste()
		primit = False
		try:
			nm = nm or _nimmanager()
			primit = self._intoarce(nm, nm.getNimConfig(self.slot), self.frunze, self.nimic)
		except Exception as eroare:
			_jurnal("intoarcerea a cazut (%s)" % _descrie(eroare))
		self.nimic = None
		_jurnal("tunerul %s: intors la setarile de dinainte (%s)%s" % (chr(ord("A") + self.slot), motiv,
			"" if primit else "; nucleul nu le-a primit"))
		if not primit:
			self.mesaj = _neprimite()
		elif motiv == "eroare":
			self.mesaj = _("A apărut o eroare (scrisă în jurnal), deci am revenit la setările de dinainte.")
		else:
			self.mesaj = _("Am revenit la setările de dinainte.")
		atinse = self._inregistrariAtinse()
		if atinse:
			_jurnal("%d inregistrari pornite in fereastra pe LNB-ul schimbat" % atinse)
			self.mesaj = "%s %s" % (self.mesaj, _("În timpul probei a pornit o înregistrare pe acest LNB, acordată cu "
				"setările noi. Verifică înregistrarea."))
		self.faza = LIBER
		if self.ref is not None:
			# the program ran with the new settings: it too must be retuned, with the same waiting for the kept channel
			self.faza = REVENIRE
			nav = _navigatie()
			try:
				nav.stopService()
			except Exception as eroare:
				_jurnal("oprirea programului la intoarcere: %s" % eroare)
			try:
				self._porneste(MS_ELIBERARE_CANAL, self._reiaProgramul)
			except Exception as eroare:
				_jurnal("ceasul pentru program (%s)" % _descrie(eroare))
				self.faza = LIBER
				self.ref = None
		self._anunta()
		return self.mesaj

	def _reiaProgramul(self):
		self._reacordeaza()
		self.ref = None
		self.faza = LIBER
		self._anunta()

	# ------------------------------------------------------------ "What was before"

	def copiaDeDinainte(self, slot):
		"""the copy written at the last save on this tuner, or None. A copy without the state after saving (written
		by an older version of the screen) is not used: it cannot be known if the tuner changed since then."""
		try:
			with open(CALE_INAINTE, encoding="utf-8") as f:
				date = json.load(f)
		except (OSError, ValueError):
			return None
		if not isinstance(date, dict) or date.get("slot") != slot or not isinstance(date.get("frunze"), dict) or \
				not isinstance(date.get("dupa"), dict):
			return None
		return date

	def copieFolosibila(self, slot, nm=None):
		"""the copy, only if the tuner is still as the saving left it (otherwise "What was before" would also cancel what changed
		in the meantime from elsewhere)"""
		date = self.copiaDeDinainte(slot)
		if date is None:
			return None
		try:
			nm = nm or _nimmanager()
			return None if _schimbateDupa(date, nm.getNimConfig(slot)) else date
		except Exception as eroare:
			_jurnal("copia de dinainte (%s)" % _descrie(eroare))
			return None

	def planCeEraInainte(self, slot, nm=None):
		"""the plan that takes the tuner back to the settings from before the last saved change; it goes through the
		same test and confirmation as any change. After saving, the copy becomes the current state, so two returns in a
		row lead back to the starting point. If the tuner also changed from elsewhere after saving, the plan has a
		stop (not applied), with the changed paths stated."""
		nm = nm or _nimmanager()
		date = self.copiaDeDinainte(slot)
		if date is None:
			return None
		cfg = nm.getNimConfig(slot)
		frunze = date["frunze"]
		adormite = date.get("adormite") or {}
		tinta = []
		for cale, el in HdsLnb.frunze(cfg):
			if HdsLnb._esteNimic(el):
				continue
			if cale in frunze:
				tinta.append((cale, frunze[cale]))
			elif cale in adormite:
				tinta.append((cale, adormite[cale]))
			else:
				tinta.append((cale, el.tostring(el.default)))
		plan = {"slot": slot, "tinta": [], "schimbari": [], "rezumat": [], "avertismente": [], "oprire": "",
			"trece_in_avansat": False, "amprenta": HdsLnb.amprenta(cfg), "sateliti": [], "lnb_schimbate": [],
			"motor": False, "motor_schimbat": False, "fel": "inainte"}
		for dest, src in (("adaugati", "eliminati"), ("eliminati", "adaugati")):
			pozitii = date.get(src)
			if isinstance(pozitii, list) and all(type(p) is int and 0 <= p < 3600 for p in pozitii):
				plan[dest] = pozitii
		pereche = date.get("schimbare_satelit")
		if isinstance(pereche, list) and len(pereche) == 2 and all(type(p) is int and 0 <= p < 3600 for p in pereche):
			plan["schimbare_satelit"] = (pereche[1], pereche[0])
		for cale, text in _ordonate(tinta):
			el = HdsLnb.element(cfg, cale)
			acum = HdsLnb.textElement(el)
			if acum != text:
				plan["tinta"].append((cale, text))
				plan["schimbari"].append((cale, acum, text))
		model = HdsLnb.citeste(slot, nm)
		plan["motor"] = bool(model.get("motor"))
		# it is not known which LNB returns: the motor's second cable is also counted (signal test)
		plan["motor_schimbat"] = plan["motor"]
		# test only on satellites whose path the return changes (touched LNBs, after lnbPentruSatelit), not on all: a
		# satellite with its own specific LNB, untouched, would give "Signal locked" for "all satellites"
		plan["sateliti"] = HdsLnb.satelitiAtinsi(model, [cale for cale, _acum, _text in plan["schimbari"]])
		plan["rezumat"].append(_("Revin la setările de dinainte de %s?") % date.get("cand", ""))
		for rand in date.get("rezumat") or []:
			plan["rezumat"].append(_("Anulez: %s") % rand)
		schimbate_dupa = _schimbateDupa(date, cfg)
		if schimbate_dupa:
			plan["oprire"] = _("După ultima schimbare de LNB, setările tunerului s-au schimbat și din alt loc (de "
				"exemplu din Setări tuner), deci nu mai pot reveni sigur la ce era.")
			cai = ", ".join(schimbate_dupa[:3])
			if len(schimbate_dupa) > 3:
				cai = _("%s și încă %d") % (cai, len(schimbate_dupa) - 3)
			plan["avertismente"].append(_("Schimbate din alt loc: %s.") % cai)
		elif not plan["schimbari"]:
			plan["oprire"] = _("Nu ai schimbat nimic.")
		elif HdsLnb.receptorCuMotor(nm, model):
			plan["avertismente"].append(HdsLnb.avertismentMotor())
		return plan

	# ------------------------------------------------------------ who else holds the tuner

	def motivOcupat(self, sesiune=None, eu=None):
		"""Why it cannot be applied now, or None; `eu` is the screen that asks (not counted on it)."""
		if self.faza != LIBER:
			return self._motivFaza()
		motiv = _motivInregistrare(_navigatie())
		if motiv:
			return motiv
		import sys
		modul = sys.modules.get(NUME_COORDONATOR)
		coordonator = getattr(modul, "coordonator", None) if modul is not None else None
		detinator = getattr(coordonator, "detinator", None) if coordonator is not None else None
		if detinator is not None:
			return _("Tunerul e folosit acum de %s. Oprește-l, apoi încearcă din nou.") % getattr(detinator, "nume", "?")
		if sesiune is not None:
			dialoguri = [sesiune.current_dialog] + [x[0] for x in getattr(sesiune, "dialog_stack", [])]
			for d in dialoguri:
				if d is None or d is eu:
					continue
				if d.__class__.__name__ in ECRANE_OCUPATE:
					try:
						titlu = d.getTitle() or d.__class__.__name__
					except Exception:
						titlu = d.__class__.__name__
					return _("Pe televizor e deschis ecranul „%s”. Închide-l, apoi încearcă din nou.") % titlu
		return None


APLICARE = _Aplicare()


# ------------------------------------------------------------------ module interface

def stare():
	return APLICARE.stare()


def laSchimbare(functie):
	if functie not in APLICARE.ascultatori:
		APLICARE.ascultatori.append(functie)


def faraAscultator(functie):
	if functie in APLICARE.ascultatori:
		APLICARE.ascultatori.remove(functie)


def aplica(plan, de_unde="televizor", nm=None):
	return APLICARE.aplica(plan, de_unde, nm)


def pastreaza(nm=None):
	return APLICARE.pastreaza(nm)


def revino(motiv="om", nm=None):
	return APLICARE.revino(motiv, nm)


def planCeEraInainte(slot, nm=None):
	return APLICARE.planCeEraInainte(slot, nm)


def areCopieDeDinainte(slot, nm=None):
	"""yellow key "What was before" is shown only when the copy can be used"""
	return APLICARE.copieFolosibila(slot, nm) is not None


def motivOcupat(sesiune=None, eu=None):
	return APLICARE.motivOcupat(sesiune, eu)
