# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIstoricCanale.py: small "Recent channels" window, left of screen (image stays right): last viewed channels,
# newest on top, with current program; on-screen channel marked "now", cursor on previous. OK launches
# selected channel (as new zap, Components/HdsIstoricCanale.alege), EXIT closes, < and > (like arrows)
# move cursor. Opens from bar via long press on < (action channel_history from
# Components/HdsTasteRapide.py, remappable in Key Mapping). Theme: screen HdsIstoricCanale from HDSatelit/skin.xml
# and data/skin_default.xml. Web pair: HdsWebControl/canale_web.py.

from Components.ActionMap import ActionMap
from Components.Sources.List import List
from Components.Sources.StaticText import StaticText
from Components import HdsIstoricCanale as I
from Screens.Screen import Screen


class HdsIstoricCanale(Screen):
	def __init__(self, session, infobar=None):
		Screen.__init__(self, session)
		self.infobar = infobar
		self.setTitle(_("Canale recente"))
		self.randuri = []
		self.sigle = None
		self["list"] = List([])
		self["hint"] = StaticText(_("OK pornește canalul · EXIT închide"))
		self["gol"] = StaticText("")
		self["actions"] = ActionMap(["OkCancelActions", "InfobarChannelSelection"], {
			"ok": self.porneste,
			"cancel": self.close,
			# < goes down to older channels, > goes up to newer ones (like steps in the bar)
			"historyBack": self.maiVechi,
			"historyNext": self.maiNou,
		}, -1)
		self.onLayoutFinish.append(self.umple)

	def umple(self):
		try:
			self.randuri = I.randuri(self.infobar)
		except Exception as e:
			print("[HdsIstoricCanale] istoricul nu se poate citi: %s" % e)
			self.randuri = []
		if self.randuri and I.sigle_pornite():
			from Components.HdsSigleRand import SigleRand
			self.sigle = SigleRand(100, 60, self)
			self.onClose.append(self.sigle.opreste)
		acum = _("acum")
		lista = []
		for i, r in enumerate(self.randuri):
			# (key, number, name, program, "now" label, abbreviation)
			pix = self.sigle.pix(r["cheie"], r["nume"]) if self.sigle else None
			lista.append((r["cheie"], u"%d" % (i + 1), r["nume"], r["emisiune"], acum if r["acum"] else u"", pix))
		self["list"].setList(lista)
		if lista:
			self["list"].setIndex(I.rand_initial(self.randuri))
		else:
			self["gol"].setText(_("Încă nu ai schimbat canalul. Canalele văzute apar aici."))

	def invalidate(self):
		"""SigleRand signals upcoming abbreviations. Updates only images, without moving cursor."""
		lista = self["list"]
		for i, rand in enumerate(lista.list):
			pix = self.sigle.pix(rand[0], rand[2])
			if pix is not rand[5]:
				lista.modifyEntry(i, rand[:5] + (pix,))

	def maiVechi(self):
		self["list"].selectNext()

	def maiNou(self):
		self["list"].selectPrevious()

	def porneste(self):
		rand = self["list"].getCurrent()
		self.close()
		if rand:
			try:
				I.porneste(rand[0], self.infobar)
			except Exception as e:
				print("[HdsIstoricCanale] zap: %s" % e)
