# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Sursa temei: aplicatia AIT a canalului, actualizata de navigatia imaginii."""
from Components.Sources.Source import Source


class HbbtvApplication(Source):
	def __init__(self, navcore=None):
		Source.__init__(self)
		self._nume = ""
		self._foloseste_ait = True
		self._nav = navcore
		if navcore is not None:
			navcore.event.append(self._serviceEvent)
			self._actualizeaza()

	def setApplicationName(self, name):
		nume = name or ""
		if nume != self._nume:
			self._nume = nume
			self.changed((self.CHANGED_ALL,))

	def _actualizeaza(self):
		nume = ""
		try:
			from Components import HdsHbbtv as H
			from enigma import iServiceInformation
			service = self._nav.getCurrentService() if self._nav is not None else None
			info = service.info() if service is not None else None
			if H.hbbtv_pornit():
				stare = H.din_info(info, iServiceInformation)
				app = H.aplicatie_rosu(stare.get("aplicatii"))
				if app:
					nume = app.get("nume") or "HbbTV"
		except Exception:
			pass
		self.setApplicationName(nume)

	def _serviceEvent(self, event):
		from enigma import iPlayableService as P
		if event == P.evEnd:
			self.setApplicationName("")
		elif event in (P.evStart, P.evUpdatedInfo, getattr(P, "evHBBTVInfo", None)):
			self._actualizeaza()

	def getUseAit(self):
		return self._foloseste_ait

	def getBoolean(self):
		return bool(self._nume)

	boolean = property(getBoolean)

	def getName(self):
		return self._nume

	name = property(getName)

	def destroy(self):
		if self._nav is not None and self._serviceEvent in self._nav.event:
			self._nav.event.remove(self._serviceEvent)
		Source.destroy(self)
