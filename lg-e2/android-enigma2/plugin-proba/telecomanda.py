# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The remote control of a television, while a channel is watched (the bar is the screen in front and nothing is over it); in every other screen the keys are Enigma2's.
  OK held     the menu: the short remotes of Google TV have no menu key
  Back        with nothing on the screen: asks whether the application is left (Enigma2 stays as when the house key is pressed, see Ecran.onStop)
What OK, (i) and LIST do is set with the image's own settings (seminte/settings), so the person can change it in the menus."""
from enigma import eActionMap, eTimer

OK, IESIRE, MENIU = 352, 174, 139
TINUT_MS = 550
DE_ORI = 3
PRIORITATE = -0x7FFFFFF0


def trimite(cod):
	for semn in (0, 1):
		eActionMap.getInstance().keyPressed("dreambox advanced remote control (native)", cod, semn)


class Taste:
	def __init__(self, session, bara, pleaca, intrebare, ok_tinut=True):
		self.session, self.bara, self.pleaca, self.intrebare, self.ok_tinut = session, bara, pleaca, intrebare, ok_tinut
		self.apasat = self.iesire = self.alMeu = False
		self.ceas = eTimer()
		self.ceas.callback.append(self.tinut)

	def priveste(self):
		b = self.bara
		return self.session.current_dialog is b and b.execing and not b._hdsSecondaVizibila()

	def gol(self):
		"""nothing that Back closes: no bar, no second bar, no small picture, no message about the channel"""
		b = self.bara
		negru = getattr(b, "hdsEcranNegru", None)
		return self.priveste() and not getattr(b, "shown", False) and not getattr(self.session, "pipshown", False) and not getattr(negru, "vizibil", False)

	def tasta(self, cod, semn):
		"""0 pressed, 1 released, 2 repeated, 3 long; -> 1: taken"""
		if self.alMeu:
			return 0
		if cod == OK and self.ok_tinut:
			if semn == 0 and self.priveste():
				self.apasat = True
				self.ceas.start(TINUT_MS, True)
				return 1
			if self.apasat:
				if semn == 1:
					self.apasat = False
					if self.ceas.isActive():		# released before: the usual OK
						self.ceas.stop()
						self.da(OK)
				return 1
		elif cod == IESIRE:
			if semn == 0:
				self.iesire = self.gol()
				if self.iesire:
					self.intreaba()
			if self.iesire:
				return 1
		return 0

	def tinut(self):
		if self.apasat and self.priveste():
			self.da(MENIU)

	def da(self, cod):
		self.alMeu = True
		try:
			trimite(cod)
		finally:
			self.alMeu = False

	def intreaba(self):
		from Screens.MessageBox import MessageBox
		self.session.openWithCallback(lambda da=False: self.pleaca() if da else None, MessageBox, self.intrebare(), MessageBox.TYPE_YESNO, default=False)


def leaga(session, bara, pleaca, intrebare):
	try:
		from Components import HdsComenziEcran		# 0.8.3 opens the list of all the commands with OK held, and the menu is its first row
		are = bool(getattr(HdsComenziEcran, "telecomandaScurta", lambda: False)())
	except ImportError:
		are = False
	t = leaga.taste = Taste(session, bara, pleaca, intrebare, not are)
	eActionMap.getInstance().bindAction("", PRIORITATE, t.tasta)
	return t


def banda(session, bara, numar, arata):
	"""At the first three starts: the keys, for a few seconds, once the bar of the channel has gone and nothing else is on the screen. The application draws them (Banda.java)."""
	if numar.value >= DE_ORI:
		return
	stare = {"ori": 0}

	def vezi():
		stare["ori"] += 1
		if stare["ori"] > 90:
			ceas.stop()
		elif session.current_dialog is bara and bara.execing and not getattr(bara, "shown", False) and stare["ori"] > 5:
			ceas.stop()
			numar.value += 1
			numar.save()
			arata("|".join(_(x) for x in ("Meniu", "Lista de canale", "Schimbă canalul", "Înapoi")))
	banda.ceas = ceas = eTimer()
	ceas.callback.append(vezi)
	ceas.start(1000)
