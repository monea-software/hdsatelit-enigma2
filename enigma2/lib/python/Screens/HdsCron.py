# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Sarcinile periodice ale receptorului, fara executie la editare."""
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Components import HdsCron as C
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Label import Label


class HdsCron(Screen):
	skin = '''<screen name="HdsCron" position="center,center" size="1100,600" title="">
	<widget name="list" position="25,20" size="1050,390" scrollbarMode="showOnDemand" />
	<widget name="help" position="25,420" size="1050,80" font="Regular;25" />
	<widget name="keys" position="25,530" size="1050,45" font="Regular;24" />
	</screen>'''

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Sarcini periodice (Cron)"))
		self["list"] = MenuList([])
		self["help"] = Label(_("Scrie minutul, ora, ziua, luna, ziua săptămânii și comanda. Exemplu: */5 * * * * /usr/script/sarcina.sh"))
		self["keys"] = Label(_("Verde: adaugă   Galben/OK: schimbă   Roșu: șterge   EXIT: ieșire"))
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"cancel": self.close, "green": lambda: self.editeaza(True),
			"yellow": self.editeaza, "ok": self.editeaza, "red": self.sterge}, -1)
		self.activ = True
		self.onClose.append(self.inchide)
		self.reciteste()

	def inchide(self):
		self.activ = False

	def reciteste(self, stare=None):
		self.stare = stare if stare and "randuri" in stare else C.citeste()
		self["list"].setList([(row or " ", n) for n, row in enumerate(self.stare["randuri"])])

	def editeaza(self, nou=False):
		selected = self["list"].getCurrent()
		if not nou and selected is None:
			return
		index = -1 if nou else selected[1]
		revision = self.stare["revizie"]
		self.session.openWithCallback(lambda text: self.salveaza("adauga" if nou else "schimba", revision, index, text),
			VirtualKeyBoard, title=_("Rând cron"), text="*/5 * * * * " if nou else selected[0])

	def sterge(self):
		selected = self["list"].getCurrent()
		if selected is not None:
			self.salveaza("sterge", self.stare["revizie"], selected[1], "")

	def salveaza(self, action, revision, index, text):
		if not self.activ or text is None:
			return
		d = C.modifica(action, revision, index, text)
		self.reciteste(d)
		if not d["result"]:
			self.session.open(MessageBox, d["message"], MessageBox.TYPE_INFO)
