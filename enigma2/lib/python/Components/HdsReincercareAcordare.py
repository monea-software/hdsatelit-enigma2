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


def _orbital(ref):
	"""Pozitia orbitala (0..3599) a unui serviciu DVB-S din referinta (namespace >> 16), sau None (cablu, terestru, alt fel)."""
	try:
		ns = int(ref.toString().split(":")[6], 16)
	except Exception:
		return None
	orbital = (ns >> 16) & 0xFFFF
	return None if orbital in (0xEEEE, 0xFFFF) or orbital >= 3600 else orbital


def _satelit_nesetat(nav):
	"""VSZ1412A (14.12.2026, Vu+ Solo2 0.8.0, receptorul f3638297): la „configurare gresita” (eventMisconfiguration,
	allocateChannel -7 = errNoSourceFound) pozitia satelitului canalului nu e la niciun LNB din nucleu (lib/dvb/sec.cpp,
	isOrbitalPositionConfigured): satelitul nu e setat pe niciun tuner sau, cu motor USALS, locul antenei nu e stabilit
	ori satelitul e sub orizont. O reluare peste 5 s nu schimba nimic; ecranul spune deja de ce (HdsEcranNegru)."""
	try:
		orbital = _orbital(nav.originalPlayingServiceReference)
		if orbital is None:
			return None
		from enigma import eDVBSatelliteEquipmentControl
		sec = eDVBSatelliteEquipmentControl.getInstance()
		verifica = getattr(sec, "isOrbitalPositionConfigured", None)
		if verifica is None:
			return None
		return None if verifica(orbital) else orbital
	except Exception:
		return None


def _ocupanti(nav):
	"""Cine tine tunerele la „fara resurse” (eventNoResources), pentru jurnal: canalele active ale managerului de tunere
	(eDVBResourceManager.getChannelUseCounts: namespace, tsid, onid, folosiri, cedabile, cache) si cate inregistrari merg.
	VSZ1412A: pe Vu+ Solo2 cu tunerul B nesetat, „fara resurse” din 08.12 nu spunea cine luase tunerul A."""
	parti = []
	try:
		from enigma import eDVBResourceManager
		citire = getattr(eDVBResourceManager.getInstance(), "getChannelUseCounts", None)
		for c in (citire() if citire is not None else ())[:6]:
			parti.append("%X:%X:%X folosiri=%d cedabile=%d%s" % (c[2], c[0], c[1], c[3], c[4], " cache" if c[5] else ""))
	except Exception as e:
		parti.append("canalele active nu se pot citi (%s)" % type(e).__name__)
	try:
		parti.append("inregistrari=%d" % len(nav.getRecordings() or ()))
	except Exception:
		pass
	# Canalele brute (allocateRawChannel: cautarea, TuneTest, gasirea semnalului, proba tunerului B, DAB/T2) nu sunt in
	# lista de mai sus (nu trec prin setChannel/addChannel); masca tunerelor ocupate (TunerInfo, frontendUseMaskChanged)
	# si ecranul deschis le arata. Numai module deja incarcate: nimic nou importat pe firul interfetei.
	try:
		import sys
		bara = getattr(sys.modules.get("Screens.InfoBar"), "InfoBar", None)
		sesiune = getattr(getattr(bara, "instance", None), "session", None)
		if sesiune is not None:
			info = sesiune.screen["TunerInfo"] if getattr(sesiune, "screen", None) is not None else None
			masca = info.getTunerUseMask() if info is not None else None
			if masca is not None:
				parti.append("sloturi ocupate=%s" % (",".join(chr(65 + i) for i in range(26) if masca & (1 << i)) or "niciunul"))
			dialog = getattr(sesiune, "current_dialog", None)
			if dialog is not None:
				parti.append("ecran=%s" % dialog.__class__.__name__)
	except Exception as e:
		parti.append("tunerele ocupate nu se pot citi (%s)" % type(e).__name__)
	return "; ".join(parti) if parti else "niciun canal activ"


class Paza:
	def __init__(self, nav, timer, stare=_stare, oprit=_oprit, jurnal=_jurnal, cpp=_gestioneaza_cpp,
			nesetat=_satelit_nesetat, ocupanti=_ocupanti):
		self.nav, self.timer, self.stare, self.oprit, self.jurnal = nav, timer, stare, oprit, jurnal
		self.cpp = cpp
		self.nesetat, self.ocupanti = nesetat, ocupanti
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
		if stare == E.eventNoPATEntry:
			# AS595: canalul din buchet lipsa din PAT se noteaza pentru cautarea urmatoare; nu opreste paza
			try:
				from Components import HdsCanaleMutate
				HdsCanaleMutate.dinServiciu(self.nav)
			except ImportError:
				pass
		if stare not in (E.eventNoResources, E.eventNoPAT, E.eventNoPMT, E.eventNoPATEntry, E.eventMisconfiguration, E.eventTuneFailed):
			return
		if stare == E.eventTuneFailed and self.cpp(self.nav):
			return
		generatie = getattr(self.nav, "hdsGeneratieZap", 0)
		if not self.in_reluare and (ref != self.ref or generatie != self.generatie):
			self.incercari = 0
		self.ref, self.generatie = ref, generatie
		if stare == E.eventMisconfiguration and not self.timer.isActive():
			orbital = self.nesetat(self.nav)
			if orbital is not None:
				self.anuleaza()
				self.jurnal("satelitul canalului (pozitia %d) nu e in configurarea tunerelor; nu reiau serviciul" % orbital)
				return
		# O lista cu SID mutat ori parametri nepotriviti nu se reia la nesfarsit.
		if stare != E.eventNoResources and self.incercari:
			self.anuleaza()
			self.jurnal("tabelele sau configurarea nu s-au refacut dupa reluare; diagnosticul ramane pe ecran")
			return
		if not self.timer.isActive():
			ms = PAUZE_MS[min(self.incercari, len(PAUZE_MS)-1)]
			self.asteptare_s = ms // 1000
			self.timer.start(ms, True)
			if stare == E.eventNoResources:
				self.jurnal("stare DVB=%s; reiau serviciul peste %d s; tunere ocupate de: %s" % (
					stare, self.asteptare_s, self.ocupanti(self.nav)))
			else:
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
