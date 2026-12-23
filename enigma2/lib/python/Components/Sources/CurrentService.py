# Modified by moneasoftware.com and hdsatelit.com, 2026
import sys
from Components.PerServiceDisplay import PerServiceBase
from enigma import iPlayableService
from .Source import Source
from Components.Element import cached
from time import monotonic as _ceas

# GTV1812A (forum 683 #9781, SF8008 0.8.0, 18.12.2026): an internet stream (Gorj TV, AWS IVS) sent an info event at every
# HLS segment (~1.5 s), and the converters of the bar took 0.7-7 s per event (the HbbTV flag copied the whole DVB-I state of
# the online channel package, 441 channels): the interface thread never got free, no key and no watchdog heartbeat for 130 s,
# so the watchdog restarted the interface again and again. Now a slow refresh spaces the next one of the same event: when
# changed() took at least LENT_S, the same event is passed on again only RAR_FACTOR times that long later (at most RAR_MAXIM_S),
# once, at the end of the wait, with the state of then. The converters then take at most about 1 / (1 + RAR_FACTOR) of the
# thread, whatever the stream sends. evStart and evEnd always pass at once and end the waits. Fast converters (the usual case)
# change nothing.
LENT_S = 0.5
RAR_FACTOR = 2.0
RAR_MAXIM_S = 10.0


class CurrentService(PerServiceBase, Source):
	def __init__(self, navcore):
		Source.__init__(self)
		evenimente = {
				iPlayableService.evStart: self.serviceEvent,
				iPlayableService.evEnd: self.serviceEvent,
				# FIXME: we should check 'interesting_events'
				# which is not always provided.
				iPlayableService.evUpdatedInfo: self.serviceEvent,
				iPlayableService.evUpdatedEventInfo: self.serviceEvent,
				iPlayableService.evCuesheetChanged: self.serviceEvent,
				iPlayableService.evVideoSizeChanged: self.serviceEvent
			}
		# AIT HbbTV read, changed or disappeared (lib/dvb/pmt.cpp): it comes AFTER evUpdatedInfo (the PMT), so converters that
		# depend on it (HdsInfo HbbtvRosu, red sign in the bar) must receive it, otherwise they remain in the state from the
		# PMT, when the AIT was not yet read. On cores without an event, nothing is added.
		ev_hbbtv = getattr(iPlayableService, "evHBBTVInfo", None)
		if ev_hbbtv is not None:
			evenimente[ev_hbbtv] = self.serviceEvent
		# Channel PMT read again (lib/service/servicedvb.cpp, after evUpdatedInfo, as in OE-Alliance): theme
		# converters made for OE-Alliance then re-read tuner data (MercPliExtraInfo: updateFEdata).
		# Negative numbers put by HdsEnigmaCompat on kernels without event never come: not added.
		ev_pmt = getattr(iPlayableService, "evNewProgramInfo", None)
		if ev_pmt is not None and ev_pmt >= 0:
			evenimente[ev_pmt] = self.serviceEvent
		# Gamma can be found after video size; the bar must then re-read sGamma.
		ev_gamma = getattr(iPlayableService, "evVideoGammaChanged", None)
		if ev_gamma is not None and ev_gamma >= 0:
			evenimente[ev_gamma] = self.serviceEvent
		# GTV1812A, before PerServiceBase.__init__, which already sends a simulated evEnd
		self._hdsRarUrmator = {}    # event -> monotonic time before which the same event waits
		self._hdsRarCeasuri = {}    # event -> eTimer of the waiting event
		name_event = getattr(iPlayableService, "evServiceNameChanged", None)
		if name_event is not None and name_event >= 0:
			evenimente[name_event] = self.serviceEvent
		PerServiceBase.__init__(self, navcore, evenimente, with_event=True)
		self.navcore = navcore

	def serviceEvent(self, event):
		if event in (iPlayableService.evStart, iPlayableService.evEnd):
			self._hdsRarGata()
			self._hdsSpune(event)
			return
		urmator = self._hdsRarUrmator.get(event)
		if urmator is not None:
			ramas = urmator - _ceas()
			if ramas > 0:
				self._hdsRarAsteapta(event, ramas)
				return
		self._hdsRarTrimite(event)

	def _hdsSpune(self, event):
		"""VIT2212A: the converters of our themes share one Reader for as long as this event is being sent (HdsCommon.event_begin)."""
		what = (self.CHANGED_SPECIFIC, event)
		comun = sys.modules.get("Components.Converter.HdsCommon")
		incepe = getattr(comun, "event_begin", None)
		if incepe is None:
			self.changed(what)
			return
		inainte = incepe(what)
		try:
			self.changed(what)
		finally:
			comun.event_end(inainte)

	def _hdsRarTrimite(self, event):
		# sent now, with the state of now: a copy still waiting for this event is not sent again
		ceas = self._hdsRarCeasuri.get(event)
		if ceas is not None:
			ceas.stop()
		inceput = _ceas()
		try:
			self._hdsSpune(event)
		finally:
			durata = _ceas() - inceput
			if durata >= LENT_S:
				self._hdsRarUrmator[event] = _ceas() + min(RAR_MAXIM_S, durata * RAR_FACTOR)
			else:
				self._hdsRarUrmator.pop(event, None)

	def _hdsRarAsteapta(self, event, ramas):
		"""The same event comes back at the end of the wait (one, with the state of then); later copies are dropped."""
		ceas = self._hdsRarCeasuri.get(event)
		if ceas is not None and ceas.isActive():
			return
		try:
			if ceas is None:
				from enigma import eTimer
				ceas = eTimer()
				ceas.callback.append(lambda: self._hdsRarDupa(event))
				self._hdsRarCeasuri[event] = ceas
			ceas.start(max(1, int(ramas * 1000)), True)
		except Exception as e:
			print("[CurrentService] evenimentul amanat: %r" % (e,))
			self._hdsRarTrimite(event)

	def _hdsRarDupa(self, event):
		self._hdsRarUrmator.pop(event, None)
		self._hdsRarTrimite(event)

	def _hdsRarGata(self):
		"""Another service (or none): the waits of the old one end, its waiting events are not sent any more."""
		self._hdsRarUrmator.clear()
		for ceas in self._hdsRarCeasuri.values():
			ceas.stop()

	@cached
	def getCurrentService(self):
		return self.navcore.getCurrentService()

	service = property(getCurrentService)

	@cached
	def getCurrentServiceRef(self):
		"""Reference of the requested channel (with its number from the list, getChannelNum), as in OE-Alliance: themes and
		converters made for OE-Alliance read session.CurrentService.serviceref (channel number before name, ServiceNumber,
		VfdDisplay). Without it, the number was missing from the theme (darog69, forum 1455, TCN 15.11.2026)."""
		citeste = getattr(self.navcore, "getCurrentServiceReferenceOriginal", None) or getattr(self.navcore, "getCurrentlyPlayingServiceReference", None)
		return citeste() if citeste is not None else None

	serviceref = property(getCurrentServiceRef)

	def destroy(self):
		self._hdsRarGata()
		PerServiceBase.destroy(self)
		Source.destroy(self)

