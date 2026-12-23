# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Satfinder.py - "Signal finder" screen (MENU > Antenna setup and orientation > Signal finder).
#
# The screen is thin: list of fields, keys and display. Everything related to the tuner (grabbing it, stopping and
# putting back the channel, DVB-S / DVB-S2 tuning, motor wait, signal reading, verdict, texts) is in
# Components/HdsGasireSemnal.py, which the web page also uses. The class and skinName remain "Satfinder", so
# data/menu.xml and the skin do not change.
#
# Boot: opens by measuring the transponder of the channel on screen (read before any stop), so "Signal locked" appears
# from the start if the antenna is okay. The channel stops only if it holds the tuner and restarts upon exit. The green
# button takes the transponder to the satellite scanner (Screens/ScanerSatelit.py, "manual" type). The motor is
# not controlled from here: commands stay in "Antenna rotation" (a single trip to a location). While the screen is
# open, the automatic motor panel stays hidden, so it does not cover the list, bars and questions.
#
# GST7: terrestrial (DVB-T/T2) and cable (DVB-C) tuners too. On them, instead of the Satelit and Transponder rows, there
# is a single row, "Frequency", with the region or provider list from Tuner settings (HdsGasireSemnal.frecvente_tc)
# and "Manual entry"; green takes the frequency to the terrestrial or cable scanner, "manual" type. A receiver with
# only satellite tuners sees the screen as before.
#
# The screen tells the module who="screen" at every request; any other caller (web page) receives a refusal while the
# screen is open (Measurement, in Components/HdsGasireSemnal.py).
#
# GSW2 (Eduard 27.11.2026): on the current program's transponder, the measurement reads the program's tuner and does
# not stop it (mode A, in mode); first row, "Current channel transponder", selects the satellite and transponder of the program
# with OK and starts the measurement; without a satellite program (IPTV), the screen starts on the satellite where the dish
# is (HdsGasireSemnal.pozitie_implicita), not the first in the list; a satellite outside the motor range, too low or below
# the horizon, tunes directly, and the reason is in a row below the list (HdsGasireSemnal.text_departe; ANT0712A, request: "On
# the receiver, no dish moves without a 'Yes'. Move what you want").

from Screens.Screen import Screen
from Components.ConfigList import ConfigListScreen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Sources.StaticText import StaticText
from Components.Sources.Source import Source
from Components.config import config, ConfigSelection, ConfigNumber, getConfigListEntry
from Components import HdsGasireSemnal
from enigma import eTimer

MANUAL = "manual"
PRAG_ALEGERE = 6              # longer lists are chosen from a window (OK), as in the scanner
INTARZIERE_ACORD_MS = 400     # repeated presses on left/right do not perform ten tunings


class SursaSemnal(Source):
	"""Source of bars in skin: converter FrontendInfo reads snr, snr_db, agc, ber, lock, frontend_type,
	slot_number. It fills from the measurement state, without a second frontend read. Each screen makes its
	own instance: upon closing, enigma2 calls destroy(), and Source.destroy() clears the object."""

	def __init__(self):
		Source.__init__(self)
		self.snr = self.snr_db = self.agc = self.ber = self.lock = None
		self.frontend_type = "DVB-S"
		self.slot_number = None

	def pune(self, stare):
		self.snr = stare.get("calitate_bruta")
		self.agc = stare.get("nivel_brut")
		self.ber = stare.get("ber")
		self.lock = bool(stare.get("blocat"))
		self.snr_db = None
		# GST7: for terrestrial and cable, tuner type and quality in dB when the tuner provides it (hundredths, like FrontendInfo)
		self.frontend_type = {"T": "DVB-T", "C": "DVB-C"}.get(stare.get("fel"), "DVB-S")
		if stare.get("calitate_db_tc") is not None:
			self.snr_db = int(round(stare["calitate_db_tc"] * 100))
		elif stare.get("calitate_db") is not None:
			self.snr_db = int(round(stare["calitate_db"] * 100))
		self.slot_number = stare.get("slot")
		self.changed((self.CHANGED_ALL,))


def _panouMotor(ascuns):
	"""Automatic motor panel (Screens/HdsDishMotor.py, placed over the program by InfoBar) would come out over the list, over
	the bars, and over the exit question while the dish rotates. While the screen is open, we request it hidden
	via Components/HdsMotorStare.py (panou_automat_oprit), which the panel reads at every beat; the request is ours
	("gasire_semnal"), so it doesn't touch the "Antenna setup" screen's request. The import is guarded: with a
	HdsMotorStare without function, the screen continues, only with the panel over it."""
	try:
		from Components.HdsMotorStare import panou_automat_oprit
	except ImportError:
		return
	panou_automat_oprit("gasire_semnal", ascuns)


class Satfinder(ConfigListScreen, Screen):
	skinName = ["Satfinder"]

	def __init__(self, session):
		Screen.__init__(self, session)
		self.masurare = HdsGasireSemnal.masurare()
		self.tunere = HdsGasireSemnal.tunere()
		self.cTuner = self.cSatelit = self.cTransponder = None
		self.cListaTC = None          # GST7: "Frequency" row of a terrestrial or cable tuner
		self._frecventeTC = []
		self._transpondere = []
		self._sarite = 0
		self._tpAles = None
		self._numericSchimbat = False
		self._inAlegere = None
		from Components.HdsSemnalAfisaj import Bip
		from Components.Sources.CanvasSource import CanvasSource
		self._bip = Bip()
		self["instrument"] = CanvasSource()
		self._afisat = {}
		self._valori = {}
		self._fereastraCanale = None
		self._textCanale = None
		self._program = None          # GSW2: current program (read at opening, before any stop)
		self.cProgram = None
		self._motorDeschis = False

		if self.tunere:
			self._creeazaCampurile()
		# „areSateliti”: a tuner on which one can measure (satellite with satellites, or terrestrial, or cable)
		areSateliti = any(t["sateliti"] or t.get("fel", "S") != "S" for t in self.tunere)

		self["header"] = Label("")
		self["description"] = Label("")
		# Label, not StaticText: panel HdsCadru1776 shows the text of a StaticText only on screens with ScreenPath. Green
		# and yellow exist when at least one tuner has satellites; on a tuner without satellites chosen from the Tuner row,
		# I say why I do nothing (_faraSateliti).
		self["key_red"] = Label(_("Închide"))
		if areSateliti:
			self["key_green"] = Label(_("Caută canale"))
			self["key_yellow"] = Label(_("Acordează din nou"))
			# TRL6: channels on the locked transponder (PAT and SDT), without scanning and without saving
			self["key_blue"] = Label(_("Canalele de aici"))
		if areSateliti:
			# without a satellite tuner set, the bars do not appear at all (conditional="Frontend" in skin), so neither does "N/A"
			self["Frontend"] = SursaSemnal()
		self["postext"] = StaticText(_("Antena:"))
		self["pos"] = StaticText("")
		self["tsidtext"] = StaticText(_("TS ID:"))
		self["tsid"] = StaticText("")
		self["onidtext"] = StaticText(_("ON ID:"))
		self["onid"] = StaticText("")

		# Any action from maps has a function, otherwise the log writes "unknown action" (blue: channels on
		# transponder, TRL6; motor is controlled from "Antenna setup").
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.keyOk,
			"cancel": self.keyCancel,
			"red": self.keyCancel,
			"green": self.keyGo,
			"yellow": self.keyYellow,
			"blue": self.keyBlue,
		}, -2)
		self["motorActions"] = ActionMap(["MenuActions"], {"menu": self.keyMotor}, -2)

		self.list = []
		ConfigListScreen.__init__(self, self.list, session=session, on_change=self.changedConfig)
		self._ceasAcord = eTimer()
		self._ceasAcord.callback.append(self._acordeazaCampurile)
		self._construiesteLista()
		self["config"].onSelectionChanged.append(self._randSchimbat)

		self.masurare.ecran_deschis = True
		self.masurare.asculta(self._laStare)
		self.onLayoutFinish.append(self._laAsezare)
		self.onClose.append(self._laInchidere)
		self.onHide.append(lambda: self._bip.actualizeaza({}, False))
		self.onShow.append(lambda: self._laStare(self.masurare.stare()))

	# ---------------------------------------------------------------- fields
	def _creeazaCampurile(self):
		# channel transponder from the screen, read now, before the measurement stops anything
		tpInitial, tunerInitial = None, self.tunere[0]
		try:
			self._program = HdsGasireSemnal.program_acum(self.tunere)
		except Exception as e:
			print("[Satfinder] programul de acum: %r" % (e,))
			self._program = None
		for t in self.tunere:
			if self._program is not None and t["slot"] == self._program["slot"]:
				tpInitial, tunerInitial = self._program["tp"], t
				break
		pozInitiala = None
		if tpInitial is not None:
			self.cProgram = ConfigSelection(choices=[("program", HdsGasireSemnal.text_transponder(tpInitial))], default="program")
		else:
			for t in self.tunere:
				if t.get("fel", "S") == "S" and t["sateliti"]:
					tunerInitial, pozInitiala = t, HdsGasireSemnal.pozitie_implicita(t)
					break
		self.cTuner = ConfigSelection(choices=[(str(t["slot"]), t["nume"]) for t in self.tunere],
			default=str(tunerInitial["slot"]))
		self._creeazaManual()
		self._pregatesteTuner(tpInitial, pozInitiala)

	def _tunerCurent(self):
		for t in self.tunere:
			if str(t["slot"]) == self.cTuner.value:
				return t
		return self.tunere[0]

	def _creeazaManual(self):
		def alegeri(lista):
			return [(str(cod), nume) for cod, nume in lista]
		# numbers are written as in image settings (ConfigNumber): upon entering the row, the whole number is selected, the first
		# digit typed starts a new number, without leading zeros (2200 over 22000: "2200", not Left of 5 times and "02200");
		# Left / Right moves the cursor for a single digit. Zero and rate that the tuner does not accept are refused by
		# HdsGasireSemnal.transponder_din_campuri, with its text. The screen does not have HelpWindow and VKeyIcon, so
		# ConfigListScreen.handleInputHelpers does not look for the letter window (which ConfigNumber does not make).
		self.cFrecventa = ConfigNumber(default=11766)
		self.cRata = ConfigNumber(default=27500)
		self.cPol = ConfigSelection(choices=alegeri(HdsGasireSemnal.polarizari()), default="0")
		self.cSistem = ConfigSelection(choices=alegeri(HdsGasireSemnal.sisteme(True)), default="0")
		self.cFecS = ConfigSelection(choices=alegeri(HdsGasireSemnal.fec_dvbs()), default="0")
		self.cMod = ConfigSelection(choices=alegeri(HdsGasireSemnal.modulatii_dvbs2()), default="2")
		self.cFecS2 = ConfigSelection(choices=alegeri(HdsGasireSemnal.fec_dvbs2()), default="3")
		self.cRolloff = ConfigSelection(choices=alegeri(HdsGasireSemnal.rolloffuri()), default="0")
		self.cPilot = ConfigSelection(choices=alegeri(HdsGasireSemnal.piloti()), default="2")
		# stream of a multistream transponder (DVB-S2, only on a tuner that can select it): same rows and texts as
		# searching with manually entered data (Screens/ScanerSatelit.py); empty stream = PLS code only
		from Screens import ScanerSatelit as S
		self.cMultistream = ConfigSelection(choices=list(S.DA_NU), default="0")
		self.cIsi = ConfigSelection(choices=[("", "-")] + [(str(i), str(i)) for i in range(S.ISI_MAX + 1)], default="")
		self.cPlsMod = ConfigSelection(choices=alegeri(S.PLS_MODURI), default="1")
		self.cPlsCod = ConfigNumber(default=0)
		self.cT2mi = ConfigSelection(choices=list(S.DA_NU), default="0")
		self.cT2miPlp = ConfigNumber(default=0)
		self.cT2miPid = ConfigNumber(default=4096)
		# GST7: manually entered terrestrial or cable frequency (MHz), bandwidth and system (automatic PLP), rate and QAM
		self.cFrecventaTC = ConfigNumber(default=474)
		self.cLatime = ConfigSelection(choices=alegeri(HdsGasireSemnal.latimi()), default="0")
		self.cSistemT = ConfigSelection(choices=alegeri(HdsGasireSemnal.sisteme_terestre()), default="1")
		self.cRataC = ConfigNumber(default=6900)
		self.cModC = ConfigSelection(choices=alegeri(HdsGasireSemnal.modulatii_cablu()), default="0")

	def _pregatesteTuner(self, tpInitial=None, pozInitiala=None):
		t = self._tunerCurent()
		# DVB-S2 can be chosen only if the tuner has it
		self.cSistem.setChoices([(str(c), n) for c, n in HdsGasireSemnal.sisteme(t["s2"])], default="0")
		self.cListaTC = None
		if t.get("fel", "S") != "S":
			self.cSatelit = self.cTransponder = None
			self._pregatesteTC(tpInitial)
			return
		if not t["sateliti"]:
			self.cSatelit = self.cTransponder = None
			return
		pozitii = [str(s["poz"]) for s in t["sateliti"]]
		if tpInitial is not None:
			implicit = str(tpInitial["orbital_position"])
		elif pozInitiala is not None:
			implicit = str(pozInitiala)
		else:
			implicit = pozitii[0]
		self.cSatelit = ConfigSelection(choices=[(str(s["poz"]), HdsGasireSemnal.text_satelit(s))
			for s in t["sateliti"]], default=implicit if implicit in pozitii else pozitii[0])
		self._pregatesteSatelit(tpInitial)

	def _pregatesteSatelit(self, tpInitial=None):
		self.cProbaLnb = ConfigSelection(choices=HdsGasireSemnal.probe_lnb(), default="")
		t = self._tunerCurent()
		poz = int(self.cSatelit.value)
		self._transpondere, self._sarite = HdsGasireSemnal.transpondere(poz, t["s2"], t.get("ms", True))
		alegeri = [(str(i), HdsGasireSemnal.text_transponder(e["tp"])) for i, e in enumerate(self._transpondere)]
		alegeri.append((MANUAL, _("Introdus de mână")))
		implicit = "0" if self._transpondere else MANUAL
		if tpInitial is not None:
			i = HdsGasireSemnal.potriveste(tpInitial, self._transpondere)
			implicit = str(i) if i >= 0 else MANUAL
			self._tpAles = tpInitial
		elif self._transpondere:
			self._tpAles = self._transpondere[0]["tp"]
		elif self._tpAles is not None:
			self._tpAles = dict(self._tpAles, orbital_position=poz)
		self.cTransponder = ConfigSelection(choices=alegeri, default=implicit)
		if implicit == MANUAL and self._tpAles is not None:
			self._umpleManual(self._tpAles)

	def _pregatesteTC(self, tpInitial=None):
		"""Frequency row for terrestrial or cable tuner: list from Tuner settings, then "Manual entry"."""
		t = self._tunerCurent()
		self._frecventeTC, _nume = HdsGasireSemnal.frecvente_tc(t["slot"], t["fel"])
		alegeri = [(str(i), e["text"]) for i, e in enumerate(self._frecventeTC)]
		alegeri.append((MANUAL, _("Introdus de mână")))
		implicit = "0" if self._frecventeTC else MANUAL
		if tpInitial is not None and HdsGasireSemnal.fel_tp(tpInitial) == t["fel"]:
			i = HdsGasireSemnal.potriveste_tc(tpInitial, self._frecventeTC)
			implicit = str(i) if i >= 0 else MANUAL
			self._tpAles = tpInitial
		elif self._frecventeTC:
			self._tpAles = self._frecventeTC[0]["tp"]
		self.cFrecventaTC.value = 474 if t["fel"] == HdsGasireSemnal.FEL_TERESTRU else 346
		self.cListaTC = ConfigSelection(choices=alegeri, default=implicit)
		if implicit == MANUAL and self._tpAles is not None:
			self._umpleManualTC(self._tpAles)

	def _umpleManualTC(self, tp):
		fel = HdsGasireSemnal.fel_tp(tp)
		if fel != self._tunerCurent().get("fel"):
			return
		if fel == HdsGasireSemnal.FEL_TERESTRU:
			self.cFrecventaTC.value = int(round(tp["frequency"] / 1000000.0))
			self.cLatime.value = str(tp["bandwidth"])
			self.cSistemT.value = str(tp["system"]) if tp.get("system") in (0, 1) else "1"
		else:
			self.cFrecventaTC.value = int(round(tp["frequency"] / 1000.0))
			self.cRataC.value = tp["symbol_rate"] // 1000
			self.cModC.value = str(tp["modulation"])

	def _umpleManual(self, tp):
		self.cFrecventa.value = tp["frequency"] // 1000
		self.cRata.value = tp["symbol_rate"] // 1000
		self.cPol.value = str(tp["polarisation"])
		self.cSistem.value = str(tp["system"])
		if tp["system"] == HdsGasireSemnal.SISTEM_DVB_S2:
			self.cMod.value = str(tp["modulation"])
			self.cFecS2.value = str(tp["fec"])
			self.cRolloff.value = str(tp["rolloff"])
			self.cPilot.value = str(tp["pilot"])
		else:
			self.cFecS.value = str(tp["fec"])
		ms = HdsGasireSemnal.flux_tp(tp)
		self.cMultistream.value = "1" if ms else "0"
		if ms:
			self.cIsi.value = str(ms["is_id"]) if 0 <= ms["is_id"] <= 255 else ""
			self.cPlsMod.value = str(ms["pls_mode"])
			self.cPlsCod.value = ms["pls_code"]
		t2mi = HdsGasireSemnal.t2mi_tp(tp)
		plp = t2mi.get("t2mi_plp_id", -1)
		self.cT2mi.value = "1" if plp >= 0 else "0"
		self.cT2miPlp.value = plp if plp >= 0 else 0
		self.cT2miPid.value = t2mi.get("t2mi_pid", 4096)

	def _randuriFlux(self, lista):
		"""Stream rows, under Pilot: only for DVB-S2 and on a tuner capable of stream selection."""
		if not self._tunerCurent().get("ms"):
			return
		lista.append(getConfigListEntry(_("Multistream"), self.cMultistream))
		if self.cMultistream.value == "1":
			lista.append(getConfigListEntry(_("Fluxul (ISI, 0-255)"), self.cIsi))
			lista.append(getConfigListEntry(_("Secvența PLS"), self.cPlsMod))
			lista.append(getConfigListEntry(_("Codul PLS"), self.cPlsCod))

	def _construiesteLista(self):
		lista = []
		if self.tunere:
			if self.cProgram is not None:
				lista.append(getConfigListEntry(_("Transponderul canalului de acum"), self.cProgram))
			if len(self.tunere) > 1:
				lista.append(getConfigListEntry(_("Tuner"), self.cTuner))
			if self.cListaTC is not None:
				lista.append(getConfigListEntry(_("Frecvența"), self.cListaTC))
				if self.cListaTC.value == MANUAL:
					lista.append(getConfigListEntry(_("Frecvența (MHz)"), self.cFrecventaTC))
					if self._tunerCurent().get("fel") == HdsGasireSemnal.FEL_TERESTRU:
						lista.append(getConfigListEntry(_("Lățimea de bandă"), self.cLatime))
						lista.append(getConfigListEntry(_("Sistem"), self.cSistemT))
					else:
						lista.append(getConfigListEntry(_("Rata de simbol (kSymb/s)"), self.cRataC))
						lista.append(getConfigListEntry(_("Modulație"), self.cModC))
			elif self.cSatelit is not None:
				lista.append(getConfigListEntry(_("Satelit"), self.cSatelit))
				lista.append(getConfigListEntry(_("Transponder"), self.cTransponder))
				lista.append(getConfigListEntry(_("Probă LNB"), self.cProbaLnb))
				if self.cTransponder.value == MANUAL:
					# same texts as in the scanner that the green button leads to (Screens/ScanerSatelit.py)
					lista.append(getConfigListEntry(_("Frecvența (MHz)"), self.cFrecventa))
					lista.append(getConfigListEntry(_("Rata de simbol (kSymb/s)"), self.cRata))
					lista.append(getConfigListEntry(_("Polarizare"), self.cPol))
					lista.append(getConfigListEntry(_("Sistem"), self.cSistem))
					if self.cSistem.value == str(HdsGasireSemnal.SISTEM_DVB_S2):
						lista.append(getConfigListEntry(_("Modulație"), self.cMod))
						lista.append(getConfigListEntry("FEC", self.cFecS2))
						lista.append(getConfigListEntry("Roll-off", self.cRolloff))
						lista.append(getConfigListEntry(_("Pilot"), self.cPilot))
						self._randuriFlux(lista)
						lista.append(getConfigListEntry(_("T2-MI"), self.cT2mi))
						if self.cT2mi.value == "1":
							lista.append(getConfigListEntry(_("T2-MI PLP (0-255)"), self.cT2miPlp))
							lista.append(getConfigListEntry(_("T2-MI PID (32-8190)"), self.cT2miPid))
					else:
						lista.append(getConfigListEntry("FEC", self.cFecS))
		if self.tunere:
			lista.extend(getConfigListEntry(_(text), getattr(config.usage, cheie)) for cheie, text in (("hds_finder_ac", "Instrument cu ac la găsirea semnalului"), ("hds_finder_led", "Bare cu LED-uri la găsirea semnalului"), ("hds_finder_bip", "Bip progresiv la găsirea semnalului")))
		self.list = lista
		self["config"].list = lista
		self._tineMinteValorile()

	def _tpDinCampuri(self):
		"""(tp, extra, error) from fields: the transponder chosen from the list or the one entered manually, exactly as entered."""
		t = self._tunerCurent()
		if self.cListaTC is not None:
			extra = {"tsid": -1, "onid": -1, "sarite": 0, "fara_lista": False}
			if self.cListaTC.value != MANUAL:
				return self._frecventeTC[int(self.cListaTC.value)]["tp"], extra, ""
			valori = {"frecventa": self.cFrecventaTC.value, "latime": self.cLatime.value, "sistem": self.cSistemT.value,
				"sr": self.cRataC.value, "mod": self.cModC.value}
			tp, eroare = HdsGasireSemnal.transponder_din_campuri_tc(valori, t["fel"])
			return tp, extra, eroare
		poz = int(self.cSatelit.value)
		if self.cTransponder.value != MANUAL:
			e = self._transpondere[int(self.cTransponder.value)]
			return e["tp"], {"proba_lnb": self.cProbaLnb.value, "tsid": e["tsid"], "onid": e["onid"], "sarite": self._sarite, "fara_lista": False}, \
				HdsGasireSemnal.refuz_t2mi(e["tp"], t["slot"])
		s2 = self.cSistem.value == str(HdsGasireSemnal.SISTEM_DVB_S2)
		valori = {"frecventa": self.cFrecventa.value, "sr": self.cRata.value, "pol": self.cPol.value,
			"sistem": self.cSistem.value, "fec": self.cFecS2.value if s2 else self.cFecS.value,
			"mod": self.cMod.value, "rolloff": self.cRolloff.value, "pilot": self.cPilot.value}
		if s2 and t.get("ms"):
			valori.update(multistream=self.cMultistream.value, is_id=self.cIsi.value, pls_mod=self.cPlsMod.value,
				pls_cod=self.cPlsCod.value)
		if s2:
			valori.update(t2mi=self.cT2mi.value, t2mi_plp=self.cT2miPlp.value, t2mi_pid=self.cT2miPid.value)
		tp, eroare = HdsGasireSemnal.transponder_din_campuri(valori, poz, t["s2"], t.get("ms", True))
		if not eroare:
			eroare = HdsGasireSemnal.refuz_t2mi(tp, t["slot"])
		return tp, {"proba_lnb": self.cProbaLnb.value, "tsid": -1, "onid": -1, "sarite": self._sarite, "fara_lista": not self._transpondere}, eroare

	# ---------------------------------------------------------------- measurement
	def _pornesteMasurarea(self):
		if not self.tunere:
			self.masurare.porneste(None, None, "ecran", self.session)
			return
		t = self._tunerCurent()
		if self.cSatelit is None and self.cListaTC is None:
			self.masurare.porneste(t["slot"], None, "ecran", self.session, s2=t["s2"])
			return
		tp, extra, eroare = self._tpDinCampuri()
		if eroare:
			self.masurare.arata_refuz(eroare, t["slot"], cine="ecran")
			return
		self._tpAles = tp
		# GSW2 D without prompt (ANT0712A): for a distant satellite the command is sent directly; the module keeps the reason and shows
		# it under the list (Measurement.details)
		self.masurare.porneste(t["slot"], tp, "ecran", self.session, extra, t["s2"])

	def _laProgram(self):
		"""GSW2 B: OK on "Current channel transponder": the tuner, satellite and transponder of the program, then
		measurement (on its transponder, without stopping the program)."""
		p = self._program
		if p is None:
			return
		self._ceasAcord.stop()
		self._numericSchimbat = False
		self.cTuner.value = str(p["slot"])
		self._valori[id(self.cTuner)] = self.cTuner.value
		self._pregatesteTuner(p["tp"])
		self._construiesteLista()
		self._pornesteMasurarea()

	def _programeazaAcord(self):
		self._ceasAcord.start(INTARZIERE_ACORD_MS, True)

	def _acordeazaCampurile(self):
		self._ceasAcord.stop()
		self._numericSchimbat = False
		if self.cSatelit is None and self.cListaTC is None:
			return
		tp, extra, eroare = self._tpDinCampuri()
		if eroare:
			self.masurare.arata_refuz(eroare, self._tunerCurent()["slot"], cine="ecran")
			return
		self._tpAles = tp
		if self.masurare.aceeasi_masurare(tp, extra) and self.masurare.faza not in ("oprita", "refuzat"):
			return
		self.masurare.schimba(tp, extra, cine="ecran")

	def _laStare(self, stare):
		"""Measurement listener: only changes are updated on the screen."""
		detalii = "\n".join(stare["detalii"])
		if self.tunere and self.cTuner is not None and self._tunerCurent().get("motor"):
			detalii += "\n" + _("MENU: Rotirea antenei")
		valori = {
			"header": stare["verdict"],
			"description": detalii,
			"pos": stare["pozitie_text"],
			"tsid": stare["tsid_text"],
			"onid": stare["onid_text"],
		}
		for cheie, text in valori.items():
			if self._afisat.get(cheie) != text:
				self._afisat[cheie] = text
				self[cheie].setText(text)
		if "Frontend" in self:
			self["Frontend"].pune(stare)
		self._puneCanalele(stare)
		from Components.HdsSemnalAfisaj import deseneaza
		inst = self["instrument"]._instantaGui() if hasattr(self["instrument"], "_instantaGui") else None
		# Canvas geometry is supplied by the renderer after skin scaling.
		for renderer in self["instrument"].downstream_elements:
			if getattr(renderer, "instance", None) is not None:
				inst = renderer.instance
		if inst is not None:
			size = inst.size()
			deseneaza(self["instrument"], stare, size.width(), size.height(), config.usage.hds_finder_ac.value, config.usage.hds_finder_led.value)
		from enigma import eDVBVolumecontrol
		mut = eDVBVolumecontrol.getInstance().isMuted()
		self._bip.actualizeaza(stare, config.usage.hds_finder_bip.value and not mut)
		if self._bip.eroare and config.usage.hds_finder_bip.value:
			self["description"].setText(_("Sunetul finderului nu s-a pornit. Bipul este disponibil și în pagina web Găsire semnal.") + "\n" + detalii)

	# ---------------------------------------------------------------- keys and changes
	def _tineMinteValorile(self):
		self._valori = dict((id(x[1]), x[1].value) for x in self["config"].list)

	def changedConfig(self):
		"""ConfigListScreen calls it after any key on the row (even those that change nothing: arrow
		inside a number, a letter on the keyboard). It only works if the value has actually changed."""
		cur = self["config"].getCurrent()
		if cur is None:
			return
		obiect = cur[1]
		if self._valori.get(id(obiect)) == obiect.value:
			return
		self._valori[id(obiect)] = obiect.value
		self._laSchimbare(obiect)

	def _laSchimbare(self, obiect):
		if any(obiect is getattr(config.usage, k) for k in ("hds_finder_ac", "hds_finder_led", "hds_finder_bip")):
			obiect.save()
			from Components.config import configfile
			configfile.save()
			self._laStare(self.masurare.stare())
			return
		if obiect is self.cTuner:
			self._pregatesteTuner()
			self._construiesteLista()
			self._pornesteMasurarea()
			return
		if obiect is self.cSatelit:
			self._pregatesteSatelit()
			self._construiesteLista()
			self._programeazaAcord()
			return
		if obiect is self.cTransponder:
			self.cProbaLnb.value = ""
			if self.cTransponder.value == MANUAL and self._tpAles is not None:
				self._umpleManual(self._tpAles)
			self._construiesteLista()
			self._programeazaAcord()
			return
		if obiect is self.cListaTC:
			if self.cListaTC.value == MANUAL and self._tpAles is not None:
				self._umpleManualTC(self._tpAles)
			self._construiesteLista()
			self._programeazaAcord()
			return
		if obiect is self.cFrecventaTC or obiect is self.cRataC:
			self._numericSchimbat = True
			return
		if obiect in (self.cPlsCod, self.cT2miPlp, self.cT2miPid):
			self._numericSchimbat = True
			return
		if obiect is self.cFrecventa or obiect is self.cRata:
			# digits are entered one by one: it does not tune at every digit (21494 MHz on the way to 11494), but upon
			# exiting the row or pressing OK
			self._numericSchimbat = True
			return
		if obiect is self.cSistem or obiect is self.cMultistream or obiect is self.cT2mi:
			self._construiesteLista()
		self._programeazaAcord()

	def _randSchimbat(self):
		if self._numericSchimbat:
			cur = self["config"].getCurrent()
			if cur is None or cur[1] not in (self.cFrecventa, self.cRata, self.cFrecventaTC, self.cRataC, self.cPlsCod,
					self.cT2miPlp, self.cT2miPid):
				self._programeazaAcord()

	def keyOk(self):
		cur = self["config"].getCurrent()
		if cur is None:
			return
		obiect = cur[1]
		if obiect is self.cProgram:
			self._laProgram()
			return
		if isinstance(obiect, ConfigSelection) and (obiect is self.cSatelit or obiect is self.cTransponder
				or obiect is self.cListaTC or obiect is getattr(self, "cProbaLnb", None) or len(obiect.choices) > PRAG_ALEGERE):
			self._alege(cur[0], obiect)
			return
		self.keyYellow()

	def _alege(self, titlu, obiect):
		intrari, selectie = [], 0
		for i, x in enumerate(obiect.choices.choices):
			cheie, text = x if isinstance(x, tuple) else (x, x)
			intrari.append((text, cheie))
			if cheie == obiect.value:
				selectie = i
		self._inAlegere = obiect
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(self._dupaAlegere, ChoiceBox, title=titlu, list=intrari, selection=selectie)

	def _dupaAlegere(self, rezultat=None):
		obiect, self._inAlegere = self._inAlegere, None
		if obiect is None or not rezultat:
			return
		if rezultat[1] == obiect.value:
			return
		obiect.value = rezultat[1]
		self._valori[id(obiect)] = obiect.value
		self["config"].invalidateCurrent()
		self._laSchimbare(obiect)

	def _faraSateliti(self):
		"""True when the chosen tuner has no satellite (with multiple tuners, one can choose an unset one from the Tuner
		row): green and yellow have nothing to do and say why, instead of being silent under their labels."""
		if self.cSatelit is not None or self.cListaTC is not None:
			return False
		if "key_green" in self:
			self.masurare.spune_scurt(_("Pe acest tuner nu se poate acorda și nici căuta canale. Alege alt tuner din rândul „Tuner”."))
		return True

	def keyYellow(self):
		"""Retune: changed fields are now tuned; otherwise the same transponder, once more."""
		if self._faraSateliti():
			return
		tp, extra, eroare = self._tpDinCampuri()
		self._ceasAcord.stop()
		self._numericSchimbat = False
		if eroare:
			self.masurare.arata_refuz(eroare, self._tunerCurent()["slot"], cine="ecran")
			return
		self._tpAles = tp
		if not self.masurare.aceeasi_masurare(tp, extra):
			self.masurare.schimba(tp, extra, cine="ecran")
		else:
			self.masurare.reacordeaza(cine="ecran")

	def keyBlue(self):
		"""Blue: channels on the locked transponder (name, TV or radio, free or encrypted), read from PAT and SDT,
		in a window; the receiver's channel list does not change."""
		if self._faraSateliti():
			return
		reusit, text = self.masurare.cere_canale(cine="ecran")
		if not reusit:
			self.masurare.spune_scurt(text)
			return
		from Screens.TextBox import TextBox
		self._textCanale = HdsGasireSemnal.text_canale(self.masurare.stare())
		self._fereastraCanale = self.session.openWithCallback(self._dupaCanale, TextBox, self._textCanale,
			title=_("Canalele de aici"))

	def _puneCanalele(self, stare):
		f = self._fereastraCanale
		if f is None:
			return
		text = HdsGasireSemnal.text_canale(stare)
		if text != self._textCanale:
			self._textCanale = text
			try:
				f["text"].setText(text)
			except Exception as e:
				print("[Satfinder] fereastra canalelor: %s" % e)

	def _dupaCanale(self, *argumente):
		self._fereastraCanale = None
		self._textCanale = None

	def keyGo(self):
		"""Green: takes the transponder from here into the satellite scanner, with all values, "manual"
		mode. The tuner is released beforehand (otherwise the scan finds no free tuner); the channel remains
		stopped and restarts upon exiting Signal Finder."""
		if self._faraSateliti():
			return
		tp, extra, eroare = self._tpDinCampuri()
		if eroare:
			self.masurare.arata_refuz(eroare, self._tunerCurent()["slot"], cine="ecran")
			return
		self._ceasAcord.stop()
		if self.cListaTC is not None:
			self._scanerTC(tp)
			return
		config_initial = {
			"pozitie": str(tp["orbital_position"]),
			"frecventa": tp["frequency"] // 1000,
			"sr": tp["symbol_rate"] // 1000,
			"pol": str(tp["polarisation"]),
			"sistem": str(tp["system"]),
			"fec": str(tp["fec"]),
			"mod": str(tp["modulation"]),
			"rolloff": str(tp["rolloff"]),
			"pilot": str(tp["pilot"]),
			"inversare": str(tp["inversion"]),
			"tip": "1",    # a single transponder, the one from here (scanner's "manual" mode)
			"multistream": "0", "is_id": "", "pls_mod": "1", "pls_cod": "0",
		}
		ms = HdsGasireSemnal.flux_tp(tp)
		if ms:
			# the stream also goes into the scanner, otherwise it would search for the carrier without a filter (different stream, different channels)
			config_initial.update({"multistream": "1", "is_id": str(ms["is_id"]) if 0 <= ms["is_id"] <= 255 else "",
				"pls_mod": str(ms["pls_mode"]), "pls_cod": str(ms["pls_code"])})
		t2mi = HdsGasireSemnal.t2mi_tp(tp)
		plp = t2mi.get("t2mi_plp_id", -1)
		config_initial.update(t2mi="1" if plp >= 0 else "0", t2mi_plp=str(plp if plp >= 0 else 0),
			t2mi_pid=str(t2mi.get("t2mi_pid", 4096)), tuner=self.cTuner.value)
		if self.cTransponder.value == MANUAL and plp < 0:
			config_initial["t2mi_plp"] = str(self.cT2miPlp.value)
		self.masurare.opreste(reda_canalul=False, cine="ecran")
		from Screens.ScanerSatelit import ScanerSatelit
		self.session.openWithCallback(self._dupaScaner, ScanerSatelit, config_initial=config_initial)

	def _scanerTC(self, tp):
		"""Green on a terrestrial or cable tuner: frequency from here into its scanner, "manual" mode (same keys as scanner
		settings: frequency in MHz). For terrestrial without a system in the list, the currently attempted system is used."""
		L = HdsGasireSemnal._liste()
		if HdsGasireSemnal.fel_tp(tp) == HdsGasireSemnal.FEL_TERESTRU:
			sistem = tp.get("system")
			if sistem not in (0, 1):
				sistem = self.masurare._sistem_acordat if self.masurare._sistem_acordat in (0, 1) else 1
			config_initial = {"frecventa": L.mhz(tp["frequency"]), "sistem": str(sistem), "banda": str(tp["bandwidth"]),
				"mod": str(tp["modulation"]), "plp": ""}
			from Screens.ScanerTerestru import ScanerTerestru as Scaner
		else:
			config_initial = {"frecventa": L.mhz(tp["frequency"] * 1000), "sr": str(tp["symbol_rate"] // 1000),
				"mod": str(tp["modulation"])}
			from Screens.ScanerCablu import ScanerCablu as Scaner
		self.masurare.opreste(reda_canalul=False, cine="ecran")
		self.session.openWithCallback(self._dupaScaner, Scaner, fel="manual", config_initial=config_initial)

	def _dupaScaner(self, *argumente):
		"""Back from scanner: the tuner is taken again and measurement continues (the initial channel remains the one to be
		restored on exit)."""
		self._pornesteMasurarea()

	def keyMotor(self):
		"""Measurement releases the tuner before opening motor commands."""
		if self._motorDeschis or not self.tunere or self.cTuner is None or not self._tunerCurent().get("motor"):
			return
		from Screens.HdsDishMotor import HdsDishMotorEcran
		self._ceasAcord.stop()
		self._bip.opreste()
		self.masurare.opreste(reda_canalul=False, cine="ecran")
		self.masurare.ecran_deschis = False
		self._motorDeschis = True
		try:
			self.session.openWithCallback(self._dupaMotor, HdsDishMotorEcran)
		except Exception:
			self._dupaMotor()
			raise

	def _dupaMotor(self, *argumente):
		if not self._motorDeschis:
			return
		self._motorDeschis = False
		self.masurare.ecran_deschis = True
		self._pornesteMasurarea()

	def keyCancel(self):
		# ANT0712A (request): EXIT exits directly; when the antenna was moving, a short row says what is happening with it
		if self.masurare.iesirea_opreste_antena():
			try:
				from Tools import Notifications
				from Screens.MessageBox import MessageBox
				# over the screen after exit (menu), not just upon returning to the program
				Notifications.AddPopupAcum(self.session, _(HdsGasireSemnal.TEXT_OPRITA_DIN_DRUM), MessageBox.TYPE_INFO, 6)
			except Exception as e:
				print("[Satfinder] randul de la iesire: %r" % (e,))
		self.close()

	# ---------------------------------------------------------------- open, close
	def _laAsezare(self):
		self.setTitle(_("Găsire semnal"))
		_panouMotor(True)
		self._pornesteMasurarea()

	def _laInchidere(self):
		self._motorDeschis = False
		self._bip.opreste()
		self._ceasAcord.stop()
		self.masurare.nu_mai_asculta(self._laStare)
		self.masurare.ecran_deschis = False
		self.masurare.opreste(reda_canalul=True, cine="ecran")
		_panouMotor(False)
