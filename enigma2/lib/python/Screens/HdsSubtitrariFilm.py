# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSubtitrariFilm.py (screen): select a subtitle file for the current movie via the SUB key ("Choose another
# file..."). The file browser starts in the movie folder and displays only folders and files with subtitle extensions
# supported by Components/HdsSubtitrariFilm.py; you can navigate to other devices (USB stick, network). The selected file
# is checked on a thread (Components/HdsSubtitrariFilm.adaugaFisier with `gata`): if it is not a subtitle, a message
# appears at the bottom and the browser remains open; otherwise, the file is added to the movie list and the screen
# returns (path, index in the service list). EXIT returns None. Only arrows and OK: OK enters a folder or selects the file.

from __future__ import absolute_import

import os

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.FileList import FileList
from Components.HdsNavigator import HdsPanouFisiere
from Components.Label import Label

from Components import HdsSubtitrariFilm as sf

TIPAR_SUBTITRARI = r"(?i)^.*\.(%s)$" % u"|".join(e[1:] for e in sf.EXTENSII)


class HdsAlegeSubtitrare(Screen):
	"""File browser, stopped at subtitles. Returns (path, index in the service list) or None."""

	skin = """
	<screen name="HdsAlegeSubtitrare" position="center,center" size="1240,900" title="Alege fișierul de subtitrare">
		<widget name="hds_cale" position="30,20" size="1180,44" font="Regular;30" foregroundColor="#00ffcc66" noWrap="1" />
		<widget name="lista" position="30,76" size="1180,594" itemHeight="54" scrollbarMode="showOnDemand" />
		<widget name="hds_stare" position="30,76" size="1180,594" font="Regular;30" halign="center" valign="center" transparent="1" zPosition="2" />
		<widget name="stare" position="30,690" size="1180,120" font="Regular;28" />
		<widget name="key_red" position="30,830" size="300,50" backgroundColor="#009f1313" font="Regular;28" halign="center" valign="center" />
		<widget name="key_green" position="350,830" size="300,50" backgroundColor="#001f771f" font="Regular;28" halign="center" valign="center" />
	</screen>"""

	def __init__(self, session, dosar=None):
		Screen.__init__(self, session)
		self.setTitle(_("Alege fișierul de subtitrare"))
		if dosar and not os.path.isdir(dosar):
			dosar = None
		self.lista = FileList(dosar and (dosar.rstrip("/") + "/"), matchingPattern=TIPAR_SUBTITRARI)
		self["lista"] = self.lista
		self.panou = HdsPanouFisiere(self, self.lista, details=False)
		self["stare"] = Label(_("Alege un fișier de subtitrare (srt, sub, ass, ssa, vtt, smi, txt; la DVD fișierul idx, la "
			"Blu-ray sup) și apasă OK. Rămâne în listă la filmul acesta."))
		self["key_red"] = Label(_("Înapoi"))
		self["key_green"] = Label(_("Alege"))
		self.inLucru = False
		self.inchis = False
		self.onClose.append(self._inchis)
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.alege,
			"green": self.alege,
			"cancel": self.inapoi,
			"red": self.inapoi,
		}, -1)
		getattr(self, "onLayoutFinish", []).append(self._textMarit)

	def _textMarit(self):
		"""Scaled text (Text size over 100 %, Components/HdsMarireText): the status row below the list (the longest
		is the opening prompt) grows upward as the text requires, and the file list shortens; from 125 % the
		last row was lost. At 100 % nothing changes."""
		try:
			from Components import HdsMarireText as MT
			if not MT.marit():
				return
			a = MT.Asezare(self)
			lista, stare = a.dinSkin(self["lista"].instance), self["stare"].instance
			if lista and stare is not None:
				a.creste(stare, MT.inaltimeText(stare), lista[1], sus=True, maxim=lista[3] // 3)
		except Exception as e:
			print("[HdsAlegeSubtitrare] textul marit: %s" % e)

	def _inchis(self):
		self.inchis = True

	def inapoi(self):
		self.close(None)

	def alege(self):
		if self.lista.canDescent():
			self.lista.descent()
			return
		dosar = self.lista.getCurrentDirectory() or ""
		nume = self.lista.getFilename() or ""
		if not nume:
			return
		cale = nume if os.path.isabs(nume) else os.path.join(dosar, nume)
		if os.path.splitext(cale)[1].lower() not in sf.EXTENSII:
			self["stare"].setText(_("Fișierul acesta nu este o subtitrare."))
			return
		if self.inLucru:
			return
		reusit, mesaj, numar = sf.adaugaFisier(cale, gata=lambda r, m, n: self._gata(cale, r, m, n))
		if not reusit:
			self["stare"].setText(mesaj)
			return
		self.inLucru = True
		self["stare"].setText(_("Se citește fișierul..."))

	def _gata(self, cale, reusit, mesaj, numar):
		"""On thread enigma2, after checking the file: close with the selected file or show why it does not work."""
		self.inLucru = False
		if self.inchis:
			return
		if not reusit or numar is None:
			self["stare"].setText(mesaj or _("Fișierul acesta nu este o subtitrare."))
			return
		self.close((cale, numar))
