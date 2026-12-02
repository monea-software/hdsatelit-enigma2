# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com. GPL-2.0-only.
"""Reluarea serviciului DVB care nu a putut lua tunerul sau citi tabelele.

Lipsa prinderii se recupereaza in canalul C++; aici nu se dubleaza acordarea.
Un serviciu esuat pe un canal partajat fara ceas C++ are o singura reluare.
Nu se modifica liste, configurari ori consumatorii altor servicii.
"""

PAUZE_MS = (5000, 15000, 30000, 60000)


def _stare(nav):
	from enigma import iServiceInformation
	service = nav.getCurrentService()
	info = service and service.info()
	return info.getInfo(iServiceInformation.sDVBState) if info else None


def _oprit(nav):
	from Screens import Standby
	if Standby.inStandby or Standby.inTryQuitMainloop or nav.pnav is None:
		return True
	service = nav.getCurrentService()
	functie = getattr(service, "timeshift", None)
	shift = functie() if functie is not None else None
	return bool(shift and shift.isTimeshiftEnabled())


def _jurnal(text):
	from Components.HdsJurnal import info
	info("tuner", "recuperare-serviciu", text)


def _gestioneaza_cpp(nav):
	service = nav.getCurrentService()
	fe = service and service.frontendInfo()
	stare = fe.getFrontendStatus() if fe else None
	if not isinstance(stare, dict):
		return False
	return bool(stare.get("hds_reincercare_s") or stare.get("hds_comanda_refuzata") or stare.get("tuner_state") == "TUNING")


class Paza:
	def __init__(self, nav, timer, stare=_stare, oprit=_oprit, jurnal=_jurnal, cpp=_gestioneaza_cpp):
		self.nav, self.timer, self.stare, self.oprit, self.jurnal = nav, timer, stare, oprit, jurnal
		self.cpp = cpp
		self.timer.callback.append(self.reia)
		self.ref = None
		self.generatie = None
		self.incercari = 0
		self.in_reluare = False
		self.asteptare_s = 0

	def anuleaza(self):
		self.timer.stop()
		self.asteptare_s = 0

	def eveniment(self, event):
		from enigma import iPlayableService as P, eDVBServicePMTHandler as E
		if event == P.evUpdatedInfo and self.stare(self.nav) == E.eventNewProgramInfo:
			self.anuleaza()
			return
		if event == P.evEnd:
			if not self.in_reluare:
				self.anuleaza()
			return
		if event != P.evTuneFailed:
			return
		ref = self.nav.originalPlayingServiceReference
		if ref is None or ref.type != 1 or ref.getPath():
			return
		stare = self.stare(self.nav)
		if stare not in (E.eventNoResources, E.eventNoPAT, E.eventNoPMT, E.eventNoPATEntry, E.eventMisconfiguration, E.eventTuneFailed):
			return
		if stare == E.eventTuneFailed and self.cpp(self.nav):
			return
		generatie = getattr(self.nav, "hdsGeneratieZap", 0)
		if not self.in_reluare and (ref != self.ref or generatie != self.generatie):
			self.incercari = 0
		self.ref, self.generatie = ref, generatie
		# O lista cu SID mutat ori parametri nepotriviti nu se reia la nesfarsit.
		if stare != E.eventNoResources and self.incercari:
			self.anuleaza()
			self.jurnal("tabelele sau configurarea nu s-au refacut dupa reluare; diagnosticul ramane pe ecran")
			return
		if not self.timer.isActive():
			ms = PAUZE_MS[min(self.incercari, len(PAUZE_MS)-1)]
			self.asteptare_s = ms // 1000
			self.timer.start(ms, True)
			self.jurnal("stare DVB=%s; reiau serviciul peste %d s" % (stare, self.asteptare_s))

	def reia(self):
		try:
			self._reia()
		except Exception as e:
			self.anuleaza()
			self.jurnal("reluarea a fost oprita: starea serviciului nu se poate verifica (%s)" % type(e).__name__)

	def _reia(self):
		from enigma import eDVBServicePMTHandler as E
		self.asteptare_s = 0
		nav = self.nav
		if self.ref is None or self.generatie != getattr(nav, "hdsGeneratieZap", 0) or nav.originalPlayingServiceReference != self.ref:
			return
		stare = self.stare(nav)
		if stare not in (E.eventNoResources, E.eventNoPAT, E.eventNoPMT, E.eventNoPATEntry, E.eventMisconfiguration, E.eventTuneFailed):
			return
		if stare == E.eventTuneFailed and self.cpp(nav):
			return
		if self.oprit(nav):
			self.asteptare_s = 60
			self.timer.start(60000, True)
			return
		self.incercari = min(self.incercari+1, len(PAUZE_MS)-1)
		self.in_reluare = True
		try:
			self.jurnal("reiau serviciul DVB dupa esec, cu verificarile obisnuite ale tunerului si controlului parental")
			nav.playService(self.ref, forceRestart=True)
		finally:
			self.in_reluare = False
			self.generatie = getattr(nav, "hdsGeneratieZap", 0)


def eveniment(nav, event):
	from enigma import iPlayableService, eTimer
	paza = getattr(nav, "hdsReincercareAcordare", None)
	if paza is None and event == iPlayableService.evTuneFailed:
		paza = nav.hdsReincercareAcordare = Paza(nav, eTimer())
	if paza is not None:
		paza.eveniment(event)
