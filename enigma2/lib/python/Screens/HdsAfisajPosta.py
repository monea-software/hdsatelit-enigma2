# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from Screens.Screen import Screen
from Components.ConfigList import ConfigListScreen
from Components.config import ConfigText, ConfigPassword, ConfigInteger, getConfigListEntry
from Components.ActionMap import ActionMap
from Components.Label import Label


class HdsAfisajPosta(Screen, ConfigListScreen):
	skin = """<screen name="HdsAfisajPosta" position="center,center" size="900,480" title="">
	<widget name="config" position="20,30" size="860,300" scrollbarMode="showOnDemand" />
	<widget name="key_red" position="20,410" size="400,40" font="Regular;24" />
	<widget name="key_green" position="460,410" size="400,40" font="Regular;24" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		from Components.HdsAfisajPagini import CAMPURI
		self.setTitle(_(dict(CAMPURI)["cont_posta"]))
		self.server = ConfigText(default="", fixed_size=False)
		self.utilizator = ConfigText(default="", fixed_size=False)
		self.parola = ConfigPassword(default="", fixed_size=False)
		self.port = ConfigInteger(default=993, limits=(1, 65535))
		ConfigListScreen.__init__(self, [getConfigListEntry(_(n), c) for n, c in
			(("Server", self.server), ("Utilizator", self.utilizator), ("Parolă", self.parola), ("Port", self.port))], session=session)
		self["key_red"] = Label(_("Cancel"));self["key_green"] = Label(_("Save"))
		self["actions"] = ActionMap(["ColorActions", "OkCancelActions"], {"red":self.renunta,"cancel":self.renunta,"green":self.salveaza}, -2)
		self.ocupat = False
		self.inchis = False
		self.onClose.append(self._inchis)

	def _inchis(self):
		self.inchis = True

	def renunta(self):
		if not self.ocupat:
			self.close(None)

	def salveaza(self):
		if self.ocupat:
			return
		from twisted.internet import threads
		from Components.HdsAfisajSurse import salveazaPosta
		self.ocupat = True
		self["key_green"].setText(_("Please wait..."))
		def gata(cale):
			self.parola.value = ""
			if not self.inchis:
				self.close(cale)
		def eroare(f):
			self.ocupat = False
			if not self.inchis:
				self["key_green"].setText(_("Save"))
				from Screens.MessageBox import MessageBox
				self.session.open(MessageBox, _("Salvarea nu a reușit."), type=MessageBox.TYPE_ERROR)
		threads.deferToThread(salveazaPosta, self.server.value.strip(), self.utilizator.value.strip(), self.parola.value, self.port.value).addCallbacks(gata, eroare)
