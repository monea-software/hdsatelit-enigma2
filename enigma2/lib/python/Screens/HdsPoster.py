# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Optional poster beside the selected programme; lookup never blocks the UI."""
from enigma import eTimer, ePoint, eSize, getDesktop
from Screens.Screen import Screen
from Components.Pixmap import Pixmap
from Components.Label import Label
from Components import HdsDespreFilm as D, HdsPostere as P


class HdsPoster(Screen):
	def __init__(self, session):
		f = getDesktop(0).size().height() / 1080.0
		self.marime = (int(240*f), int(408*f))
		self.skin = '<screen name="HdsPoster" position="0,0" size="%d,%d" flags="wfNoBorder" zPosition="4" backgroundColor="#00101828"><widget name="afis" position="0,0" size="%d,%d" scale="1" alphatest="blend"/><widget name="sursa" position="0,%d" size="%d,%d" font="Regular;%d" halign="center"/></screen>' % (self.marime + (int(240*f), int(360*f), int(364*f), int(240*f), int(44*f), int(18*f)))
		Screen.__init__(self, session)
		self["afis"] = Pixmap()
		self["sursa"] = Label("")


class LeagaPoster:
	def __init__(self, ecran, eveniment, lista=None):
		self.ecran, self.eveniment, self.lista = ecran, eveniment, lista
		self.dialog = None
		self.viu = False
		self.in_lucru = False
		self.versiune = 0
		self.latime = None
		self.ceas = eTimer()
		self.ceas.callback.append(self._cauta)
		ecran.onShow.append(self.arata)
		getattr(ecran, "onShown", []).append(self.arata)
		getattr(ecran, "onExecEnd", []).append(self.ascunde)
		ecran.onHide.append(self.ascunde)
		ecran.onClose.append(self.inchide)
		self._optiune = None
		self._notificare = lambda _element: self.schimba()
		try:
			from Components.config import config
			self._optiune = config.usage.hds_postere
			self._optiune.addNotifier(self._notificare, initial_call=False)
		except (ImportError, AttributeError):
			self._optiune = None

	def arata(self):
		self.viu = True
		self.schimba()

	def schimba(self):
		self.versiune += 1
		self.ceas.stop()
		if self.dialog:
			self.dialog.hide()
		if self.viu and P.activ():
			self.ceas.start(600, True)
		elif self.lista and self.latime is not None:
			w = self.ecran[self.lista].instance
			if w:
				w.resize(eSize(self.latime, w.size().height()))

	def _cauta(self):
		if not self.viu or not P.activ():
			return
		if self.in_lucru:
			self.ceas.start(800, True)
			return
		info = D.dinEveniment(self.eveniment())
		if not info:
			return
		v = self.versiune
		self.in_lucru = True
		def gata(rez):
			self.in_lucru = False
			if not self.viu or v != self.versiune or not P.activ():
				return
			if rez is None:
				self.ceas.start(800, True)
			elif isinstance(rez, dict) and rez.get("cale"):
				self._afiseaza(rez)
		D.Cautare(gata).porneste(P.cauta, info)

	def _afiseaza(self, rez):
		if self.dialog is None:
			self.dialog = self.ecran.session.instantiateDialog(HdsPoster)
		from Tools.LoadPixmap import LoadPixmap
		px = LoadPixmap(rez["cale"])
		if px is None:
			return
		w, h = self.dialog.marime
		desktop = getDesktop(0).size()
		if self.lista and self.ecran[self.lista].instance:
			l = self.ecran[self.lista].instance
			if self.latime is None:
				self.latime = l.size().width()
			if self.latime < w + 400:
				return
			p, ep = l.position(), self.ecran.instance.position()
			x, y = ep.x() + p.x() + self.latime - w, ep.y() + p.y()
			l.resize(eSize(self.latime - w - 20, l.size().height()))
			recalc = getattr(self.ecran[self.lista], "recalcEntrySize", None)
			if recalc:
				recalc()
		else:
			x = desktop.width() - w - 72
			bara_y = self.ecran.instance.position().y()
			y = bara_y - h - 12 if bara_y >= h + 20 else bara_y + self.ecran.instance.size().height() + 12
		self.dialog.instance.move(ePoint(min(x, desktop.width()-w), min(y, desktop.height()-h)))
		self.dialog["afis"].instance.setPixmap(px)
		self.dialog["sursa"].setText(rez.get("surse", ""))
		self.dialog.show()

	def ascunde(self):
		self.viu = False
		self.versiune += 1
		self.ceas.stop()
		if self.dialog:
			self.dialog.hide()

	def inchide(self):
		self.ascunde()
		if self._optiune is not None:
			self._optiune.removeNotifier(self._notificare)
			self._optiune = None
		if self.dialog:
			self.ecran.session.deleteDialog(self.dialog)
			self.dialog = None
