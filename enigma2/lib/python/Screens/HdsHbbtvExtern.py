# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Fereastra de compatibilitate pentru pluginurile care deschid o aplicatie HbbTV prin URL."""
from enigma import eTimer, getDesktop
from Screens.Screen import Screen
from Components.ActionMap import ActionMap


class HbbTVWindow(Screen):
	def __init__(self, session, url, title=None):
		Screen.__init__(self, session)
		marime = getDesktop(0).size()
		self.skin = '<screen position="0,0" size="%d,%d" flags="wfNoBorder" backgroundColor="transparent" />' % (marime.width(), marime.height())
		self.skinName = "HdsHbbtvExtern"
		self.setTitle(title or "HbbTV")
		self._adresa = url
		self._controlor = None
		self._nav = None
		self._inceput = False
		self._inchis = False
		self._ceas = eTimer()
		self._ceas.callback.append(self._urmareste)
		self["actions"] = ActionMap(["OkCancelActions"], {"cancel": self._renunta}, -1)
		self.onShown.append(self._porneste)
		self.onClose.append(self._elibereaza)

	def _porneste(self):
		if self._inceput or self._inchis:
			return
		self._inceput = True
		from Components.HdsHbbtvPornire import controlor
		self._controlor = controlor(self.session)
		try:
			self._nav = self._controlor.pornesteAdresa(self._adresa, self)
		except Exception as eroare:
			print("[HdsHbbtvExtern] pornire: %s" % type(eroare).__name__)
			self._controlor.m.mesaj(_("Aplicația HbbTV nu a pornit."))
		# Inclusiv un refuz se inchide dupa onShown, fara a intrerupe iteratia lui.
		self._ceas.start(250, False)

	def _urmareste(self):
		if self._inchis:
			return
		if self._nav is None or self._controlor.nav is not self._nav:
			self._ceas.stop()
			self.close()

	def _renunta(self):
		if self._controlor is not None and self._nav is not None and self._controlor.nav is self._nav:
			self._controlor.inchide(motiv="plugin inchis")
		else:
			self.close()

	def _elibereaza(self):
		self._inchis = True
		self._ceas.stop()
		if self._urmareste in self._ceas.callback:
			self._ceas.callback.remove(self._urmareste)
		if self._controlor is not None:
			if self._nav is not None and self._controlor.nav is self._nav:
				self._controlor.inchide(motiv="ecran inchis")
			cadru = getattr(self._controlor.m, "_cadru_extern", None)
			if cadru is not None and cadru() is self:
				self._controlor.m._cadru_extern = None
		self._nav = None
		self._controlor = None
