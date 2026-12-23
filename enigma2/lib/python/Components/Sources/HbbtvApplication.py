# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Theme source: channel's AIT application, updated by image navigation."""
from Components.Sources.Source import Source


class HbbtvApplication(Source):
	def __init__(self, navcore=None):
		Source.__init__(self)
		self._nume = ""
		self._foloseste_ait = True
		self._nav = navcore
		self._pending = navcore is not None
		if navcore is not None:
			navcore.event.append(self._serviceEvent)

	def setApplicationName(self, name):
		self._pending = False
		nume = name or ""
		if nume != self._nume:
			self._nume = nume
			self.changed((self.CHANGED_ALL,))

	def _actualizeaza(self, notify=True):
		nume = ""
		try:
			from Components import HdsHbbtv as H
			if H.hbbtv_pornit():
				# Most skins never request this source. Keep no service object across a zap.
				if notify and not self.downstream_elements and not self.onChanged:
					self._pending = True
					return
				from enigma import iServiceInformation
				service = self._nav.getCurrentService()
				info = service.info() if service is not None else None
				stare = H.din_info(info, iServiceInformation)
				app = H.aplicatie_rosu(stare.get("aplicatii"))
				if app:
					nume = app.get("nume") or "HbbTV"
		except Exception:
			pass
		if notify:
			self.setApplicationName(nume)
		else:
			# A pull during renderer setup must not re-enter the change notification chain.
			self._pending = False
			self._nume = nume

	def _serviceEvent(self, event):
		from enigma import iPlayableService as P
		if event == P.evEnd:
			self.setApplicationName("")
		elif event in (P.evStart, P.evUpdatedInfo, getattr(P, "evHBBTVInfo", None)):
			self._actualizeaza()

	def getUseAit(self):
		return self._foloseste_ait

	def getBoolean(self):
		return bool(self.getName())

	boolean = property(getBoolean)

	def getName(self):
		if self._pending:
			self._actualizeaza(notify=False)
		return self._nume

	name = property(getName)

	def destroy(self):
		if self._nav is not None and self._serviceEvent in self._nav.event:
			self._nav.event.remove(self._serviceEvent)
		Source.destroy(self)
