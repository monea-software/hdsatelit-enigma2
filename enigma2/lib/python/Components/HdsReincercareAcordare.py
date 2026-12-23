# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com. GPL-2.0-only.
"""Resuming DVB service that could not acquire tuner or read tables.

Missing lock is recovered in C++ channel; tuning is not duplicated here. A
failed service on a shared channel without C++ clock has a single retry.
Do not modify lists, configurations, or other service consumers.
"""

PAUZE_MS = (5000, 15000, 30000, 60000)
# FAC1612N (AS1029, 13.12.2026, Novaler 4K Pro, DiSEqC 1.0 port 3 + 1.1 port 15): a tuner released by the previous
# service is closed 3 s later (eDVBRegisteredFrontend::dec_use in lib/dvb/dvb.h): LNB power drops to 0 V and the
# remembered switch ports are cleared. A retry at 5 s therefore always tuned cold (18 V, DiSEqC reset, both ports
# again) and the cascade came up without signal, while a tune on the still powered tuner locked. After "no resources"
# the first two retries come before that close, on the powered tuner, then the usual steps follow.
INCHIDERE_TUNER_MS = 3000
PAUZE_RESURSE_MS = (2000, 2000) + PAUZE_MS


def _pauze(stare, E):
	return PAUZE_RESURSE_MS if stare == E.eventNoResources else PAUZE_MS
# FAN1612N (assistance 375683): after "no resources" the tuner is often freed a moment later (a plugin stops its capture
# of the old channel only after the failed allocation; a stopped recording object goes away at the next garbage
# collection). Besides the timed retry, the tuner is checked every RAPID_PAS_MS for RAPID_MAX_MS from the first failure
# of a zap (Python garbage collected once, at RAPID_GC_MS); as soon as the channel has a free tuner it is retried.
RAPID_PAS_MS = 250
RAPID_MAX_MS = 4000
RAPID_GC_MS = 750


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


def _tuner_liber(nav, ref):
	"""The resource manager can give `ref` a tuner now (canAllocateChannel), or False when it cannot be asked."""
	try:
		from enigma import eServiceCenter, eServiceReference
		info = eServiceCenter.getInstance().info(ref)
		return bool(info and info.isPlayable(ref, eServiceReference()))
	except Exception:
		return False


def _gestioneaza_cpp(nav):
	service = nav.getCurrentService()
	fe = service and service.frontendInfo()
	stare = fe.getFrontendStatus() if fe else None
	if not isinstance(stare, dict):
		return False
	return bool(stare.get("hds_reincercare_s") or stare.get("hds_reincercare_epuizata")
		or stare.get("hds_comanda_refuzata") or stare.get("tuner_state") == "TUNING")


def _orbital(ref):
	"""Orbital position (0..3599) of a DVB-S service from reference (namespace >> 16), or None (cable, terrestrial, other)."""
	try:
		ns = int(ref.toString().split(":")[6], 16)
	except Exception:
		return None
	orbital = (ns >> 16) & 0xFFFF
	return None if orbital in (0xEEEE, 0xFFFF) or orbital >= 3600 else orbital


def _satelit_nesetat(nav):
	"""VSZ1412A (14.12.2026, Vu+ Solo2 0.8.0, receiver f3638297): at "misconfiguration" (eventMisconfiguration,
	allocateChannel -7 = errNoSourceFound) the channel's satellite position is not at any LNB in the kernel (lib/dvb/sec.cpp,
	isOrbitalPositionConfigured): satellite not set on any tuner or, with USALS motor, antenna location not set or
	satellite below horizon. A retry after 5s changes nothing; screen already explains why (HdsEcranNegru)."""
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
	"""Who holds tuners at "no resources" (eventNoResources), for log: tuner manager active channels
	(eDVBResourceManager.getChannelUseCounts: namespace, tsid, onid, uses, yieldable, cache) and how many recordings are running.
	VSZ1412A: on Vu+ Solo2 with tuner B unset, "no resources" from 08.12 did not say who took tuner A."""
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
	# Raw channels (allocateRawChannel: search, TuneTest, signal finding, tuner B test, DAB/T2) are not in the list
	# above (do not pass through setChannel/addChannel); occupied tuner mask (TunerInfo, frontendUseMaskChanged) and
	# open screen show them. Only already loaded modules: nothing new imported on the interface thread.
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
			nesetat=_satelit_nesetat, ocupanti=_ocupanti, rapid=None, liber=_tuner_liber, gc=None):
		self.nav, self.timer, self.stare, self.oprit, self.jurnal = nav, timer, stare, oprit, jurnal
		self.cpp = cpp
		self.nesetat, self.ocupanti = nesetat, ocupanti
		self.timer.callback.append(self.reia)
		# FAN1612N: the quick check of the tuner after "no resources" (a second timer; without it, only the 5 s retry)
		self.rapid, self.liber, self.gc = rapid, liber, gc
		self.rapid_ms = 0
		if self.rapid is not None:
			self.rapid.callback.append(self.verificaRapid)
		self.ref = None
		self.generatie = None
		self.incercari = 0
		self.in_reluare = False
		self.asteptare_s = 0
		self.semnal_sec = None
		self.slot_sec = None

	def _ascultaSec(self):
		if self.semnal_sec is not None or self.incercari or self.in_reluare:
			return
		import enigma
		manager = getattr(enigma, "eDVBResourceManager", None)
		semnal = getattr(manager.getInstance(), "hdsSecRejected", None) if manager else None
		if semnal is not None:
			self.semnal_sec = semnal.get()
			self.semnal_sec.append(self._refuzSec)

	def _uitaSec(self):
		if self.semnal_sec is not None:
			self.semnal_sec.remove(self._refuzSec)
			self.semnal_sec = None
		self.slot_sec = None

	def _acelasiTuner(self, slot):
		service = self.nav.getCurrentService()
		fe = service and service.frontendInfo()
		return (fe and (fe.getFrontendData() or {}).get("tuner_number") == slot and
			(fe.getFrontendStatus() or {}).get("tuner_state") == "FAILED")

	def _refuzSec(self, slot):
		# Never stop playback inside the channel timer or for another tuner.
		try:
			if self.slot_sec is None and not self.incercari and self._acelasiTuner(slot):
				self.slot_sec = slot
				self.timer.start(0, True)
		except Exception as e:
			self.jurnal("verificarea tunerului după refuzul SEC a eșuat (%s)" % type(e).__name__)

	def anuleaza(self):
		self._uitaSec()
		self.timer.stop()
		self.asteptare_s = 0
		self.opresteRapid()

	def opresteRapid(self):
		if self.rapid is not None:
			self.rapid.stop()
		self.rapid_ms = 0

	def verificaRapid(self):
		"""Every RAPID_PAS_MS after "no resources": retry as soon as the channel has a free tuner."""
		try:
			from enigma import eDVBServicePMTHandler as E
			nav = self.nav
			if (self.ref is None or self.generatie != getattr(nav, "hdsGeneratieZap", 0)
					or nav.originalPlayingServiceReference != self.ref or self.stare(nav) != E.eventNoResources
					or self.oprit(nav)):
				self.opresteRapid()
				return
			trecut = self.rapid_ms + RAPID_PAS_MS
			if self.liber(nav, self.ref):
				self.anuleaza()
				self.jurnal("tunerul s-a eliberat la %d ms dupa \"fara resurse\"; reiau serviciul acum" % trecut)
				self._reia()
				return
			if self.rapid_ms < RAPID_GC_MS <= trecut and self.gc is not None:
				self.gc()
			if trecut >= RAPID_MAX_MS:
				self.opresteRapid()
				return
			self.rapid_ms = trecut
			self.rapid.start(RAPID_PAS_MS, True)
		except Exception as e:
			self.opresteRapid()
			self.jurnal("verificarea rapida a tunerului s-a oprit (%s)" % type(e).__name__)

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
			# AS595: channel from bouquet missing from PAT is noted for next search; does not stop guard.
			try:
				from Components import HdsCanaleMutate
				HdsCanaleMutate.dinServiciu(self.nav)
			except ImportError:
				pass
		if stare not in (E.eventNoResources, E.eventNoPAT, E.eventNoPMT, E.eventNoPATEntry, E.eventMisconfiguration, E.eventTuneFailed):
			return
		generatie = getattr(self.nav, "hdsGeneratieZap", 0)
		if not self.in_reluare and (ref != self.ref or generatie != self.generatie):
			self.anuleaza()
			self.incercari = 0
		self.ref, self.generatie = ref, generatie
		if stare == E.eventTuneFailed and self.cpp(self.nav):
			self._ascultaSec()
			return
		self._uitaSec()
		if stare == E.eventMisconfiguration and not self.timer.isActive():
			orbital = self.nesetat(self.nav)
			if orbital is not None:
				self.anuleaza()
				self.jurnal("satelitul canalului (pozitia %d) nu e in configurarea tunerelor; nu reiau serviciul" % orbital)
				return
		# A list with moved SID or unsuitable parameters is not retried indefinitely.
		if stare != E.eventNoResources and self.incercari:
			self.anuleaza()
			self.jurnal("tabelele sau configurarea nu s-au refacut dupa reluare; diagnosticul ramane pe ecran")
			return
		if not self.timer.isActive():
			pauze = _pauze(stare, E)
			ms = pauze[min(self.incercari, len(pauze)-1)]
			self.asteptare_s = ms // 1000
			self.timer.start(ms, True)
			if stare == E.eventNoResources:
				self.jurnal("stare DVB=%s; reiau serviciul peste %d s; tunere ocupate de: %s" % (
					stare, self.asteptare_s, self.ocupanti(self.nav)))
				if self.rapid is not None and not self.incercari and not self.in_reluare:
					self.rapid_ms = 0
					self.rapid.start(RAPID_PAS_MS, True)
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
			self._uitaSec()
			return
		stare = self.stare(nav)
		if stare not in (E.eventNoResources, E.eventNoPAT, E.eventNoPMT, E.eventNoPATEntry, E.eventMisconfiguration, E.eventTuneFailed):
			return
		if self.slot_sec is not None:
			if stare != E.eventTuneFailed or self.incercari or not self._acelasiTuner(self.slot_sec):
				self._uitaSec()
				return
		elif stare == E.eventTuneFailed and self.cpp(nav):
			return
		if self.oprit(nav):
			self.asteptare_s = 60
			self.timer.start(60000, True)
			return
		self.incercari = min(self.incercari+1, len(PAUZE_RESURSE_MS)-1)
		self.in_reluare = True
		try:
			self._uitaSec()
			self.jurnal("reiau serviciul DVB dupa esec, cu verificarile obisnuite ale tunerului si controlului parental")
			nav.playService(self.ref, forceRestart=True)
		finally:
			self.in_reluare = False
			self.generatie = getattr(nav, "hdsGeneratieZap", 0)


def eveniment(nav, event):
	from enigma import iPlayableService, eTimer
	paza = getattr(nav, "hdsReincercareAcordare", None)
	if paza is None and event == iPlayableService.evTuneFailed:
		from Components.HdsEtapaPornire import trecereIntreaga
		paza = nav.hdsReincercareAcordare = Paza(nav, eTimer(), rapid=eTimer(), gc=trecereIntreaga)
	if paza is not None:
		paza.eveniment(event)
