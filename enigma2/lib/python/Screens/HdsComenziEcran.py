# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""TEL2312A: the windows of Components/HdsComenziEcran.py: the list of the commands of a screen, any key of a whole remote, digits, the hint."""
from Components import HdsComenziEcran as C
from Components.ChoiceList import ChoiceEntryComponent
from Components.Label import Label
from Screens.ChoiceBox import ChoiceBox
from Screens.Screen import Screen

_celule = {}      # text of a row -> how it is drawn (the theme gives the place and the font once)


def marimeText():
	from Components.ChoiceList import _percent
	return _percent()


def uita():
	_celule.clear()


def celule(randuri):
	"""The rows of the list as ChoiceList draws them."""
	rez = []
	for r in randuri:
		c = _celule.get(r.text)
		if c is None:
			model = _celule.get(None)
			if model is None:
				c = ChoiceEntryComponent("", (r.text, None))[1:]
				if len(c) == 1 and isinstance(c[0], tuple) and c[0][-1] == r.text:
					_celule[None] = c[0][:-1]      # one text, drawn the same way on every row
			else:
				c = [model + (r.text,)]
			_celule[r.text] = c
		rez.append([(r.text, r)] + c)
	return rez


class HdsListaComenzi(ChoiceBox):
	"""The rows (Components.HdsComenziEcran.Comanda); closes with the chosen one, or None. One window, kept: pune() fills it before it is shown."""

	def __init__(self, session, randuri=None):
		# made with a full list, so that with a larger text the window grows once for all (ChoiceBox.hdsRanduriMarite)
		ChoiceBox.__init__(self, session, title=" ", list=[(r.text, r) for r in randuri or [C.Comanda(" ")] * 12], keys=[],
			skin_name=["HdsListaComenzi"], windowTitle=_("Toate comenzile"), enableWrapAround=True)

	def pune(self, randuri, ecran=""):
		self["text"].setText(ecran if len(ecran) <= 60 else ecran[:59] + "…")
		self.list = celule(randuri)
		self.summarylist = [("", r.text) for r in randuri]
		self["list"].setList(self.list)
		self["list"].moveToIndex(0)
		self.updateSummary()

	def goEntry(self, entry):
		self._logChoice(entry)
		self.close(entry[1])


class HdsAltaTasta(HdsListaComenzi):
	"""Every key of a whole remote, then the ones that also do something when held."""
	TINUTE = ("red", "green", "yellow", "blue", "subtitle", "audio", "info", "epg", "text", "fav", "video", "rewind", "forward", "stop", "previous", "number_0")

	def __init__(self, session, randuri=None):
		randuri = [C.Comanda(_(nume), cod=cod) for cheie, cod, nume in C.TASTE if cheie not in ("pvr", "last", "playpause")]
		randuri += [C.Comanda("%s %s" % (_(C.NUME_TASTA[C.COD[c]]), _("(apăsare lungă)")), cod=C.COD[c], lung=True) for c in self.TINUTE]
		HdsListaComenzi.__init__(self, session, randuri)
		self.setTitle(_("Altă tastă"))


def cereCifrele(session, gata):
	"""The keyboard on the screen; gata("123") gets only the digits written."""
	from Screens.VirtualKeyBoard import VirtualKeyBoard

	def laInchidere(text=None):
		cifre = "".join(c for c in text or "" if c in "0123456789")
		if cifre:
			gata(cifre)
	session.openWithCallback(laInchidere, VirtualKeyBoard, title=_("Cifre"), text="")


class HdsIndiciuComenzi(Screen):
	skin = '''<screen name="HdsIndiciuComenzi" position="center,0" size="960,40" flags="wfNoBorder" zPosition="20" backgroundColor="#202630">
		<widget name="text" position="8,0" size="944,40" font="Regular;26" halign="center" valign="center" noWrap="1" foregroundColor="#ffffff" backgroundColor="#202630" />
	</screen>'''

	def __init__(self, session):
		Screen.__init__(self, session)
		self["text"] = Label("")

	def arata(self, text):
		self["text"].setText(text)
		self.show()
