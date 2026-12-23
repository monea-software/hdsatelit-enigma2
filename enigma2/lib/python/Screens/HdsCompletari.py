# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""CAN2112B: "Completările imaginii" (Menu > Settings > Software & Firmware), on receivers whose image keeps some packages for the
stick. On each row a part of the image, in words, and where it is now; below, what happens to the free space for the row under the
cursor. Green puts it on the stick, Yellow in internal memory; answers are written in the same place, without windows. The first
setup wizard, or once the main menu, opens the same screen when there is no stick. Web pair: /image-additions."""
from enigma import eListboxPythonMultiContent, eTimer, RT_HALIGN_LEFT, RT_HALIGN_RIGHT, RT_VALIGN_CENTER

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText
from Components import HdsCompletariAutomate as C
from Components import HdsMarireText as MT
from Tools.ScaledSkin import scaledSkin

SKIN = """
<screen name="HdsCompletari" position="center,center" size="1100,620" backgroundColor="hdsPanelDialog" title="Completările imaginii">
	<widget name="intro" position="24,12" size="1052,60" font="HdsRegular;22" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" />
	<widget name="memorie" position="24,76" size="520,30" font="HdsRegular;20" foregroundColor="hdsText2" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" />
	<widget name="stick" position="556,76" size="520,30" font="HdsRegular;20" foregroundColor="hdsText2" backgroundColor="hdsPanelDialog" transparent="1" halign="right" valign="center" noWrap="1" />
	<eLabel position="24,112" size="1052,1" backgroundColor="hdsLine" />
	<widget name="lista" position="24,120" size="1052,308" itemHeight="44" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" backgroundColorSelected="hdsBrand" foregroundColorSelected="white" transparent="1" scrollbarMode="showOnDemand" />
	<eLabel position="24,436" size="1052,1" backgroundColor="hdsLine" />
	<widget name="nota" position="24,444" size="1052,112" font="HdsRegular;20" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" />
	<eLabel position="24,564" size="1052,1" backgroundColor="hdsLine" />
	<eLabel position="24,578" size="4,24" backgroundColor="#00E5484D" />
	<widget name="key_red" position="36,572" size="230,36" font="HdsRegular;21" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" />
	<widget name="bara_green" position="280,578" size="4,24" backgroundColor="#0046B06A" />
	<widget name="key_green" position="292,572" size="330,36" font="HdsRegular;21" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" />
	<widget name="bara_yellow" position="636,578" size="4,24" backgroundColor="#00E8B93A" />
	<widget name="key_yellow" position="648,572" size="428,36" font="HdsRegular;21" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" valign="center" noWrap="1" />
</screen>"""


class HdsCompletari(Screen):
	def __init__(self, session, grupa=""):
		self.skin = scaledSkin(SKIN)
		Screen.__init__(self, session)
		self.skinName = ["HdsCompletari"]
		self.setTitle(_("Completările imaginii"))
		C.vazut()
		self.tinta = grupa
		self.randuri = []
		self.semn = None
		self.lucreaza = False
		self.mesaj = self.ultimul_mesaj = ""
		self.pe_rand = None
		self["lista"] = MenuList([], content=eListboxPythonMultiContent)
		self["intro"] = Label(_("Se citesc datele..."))
		for nume in ("memorie", "stick", "nota", "key_green", "key_yellow", "bara_green", "bara_yellow"):
			self[nume] = Label("")
		self["key_red"] = Label(_("Închide"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": lambda: self.pune("stick"),
			"green": lambda: self.pune("stick"),
			"yellow": lambda: self.pune("intern"),
			"cancel": self.close,
			"red": self.close,
		}, -1)
		self["lista"].onSelectionChanged.append(self.altRand)
		self.ceas = eTimer()
		self.ceas.callback.append(self.urmareste)
		self.onClose.append(self.ceas.stop)
		self.onLayoutFinish.append(self.pregateste)

	def pregateste(self):
		lista = self["lista"]
		self.scara = lista.instance.size().width() / 1052.0
		self.inaltime = MT.inaltimeCod(int(44 * self.scara))
		lista.l.setFont(0, MT.fontCod("Regular", int(24 * self.scara)))
		lista.l.setFont(1, MT.fontCod("Regular", int(21 * self.scara)))
		lista.l.setItemHeight(self.inaltime)
		MT.randuriCod(lista, self.inaltime)
		C.manager.cere()
		self.urmareste()
		self.ceas.start(500, False)

	def urmareste(self):
		C.manager.proaspat()
		if self.semn != C.manager.semn:
			self.deseneaza()

	def _rand(self, r):
		latime, margine = int(1052 * self.scara), int(12 * self.scara)
		stanga = int(latime * 0.6)
		# the scroll bar of a long list stays clear of the text
		dreapta = int(28 * self.scara)
		return [r["id"],
			MultiContentEntryText(pos=(margine, 0), size=(stanga - margine, self.inaltime), font=0,
				flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=r["nume"]),
			MultiContentEntryText(pos=(stanga, 0), size=(latime - stanga - dreapta, self.inaltime), font=1,
				flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER, text=r["stare"]),
		]

	def deseneaza(self):
		self.semn = C.manager.semn
		v = C.vedere(C.manager.date)
		if not v["gata"]:
			return
		ales = self._ales()
		tinta = ales["id"] if ales else self.tinta
		self.lucreaza = v["lucreaza"]
		for nume in ("intro", "memorie", "stick"):
			self[nume].setText(v[nume])
		if v["randuri"] != self.randuri:
			self.randuri = v["randuri"]
			self["lista"].setList([self._rand(r) for r in self.randuri])
			self["lista"].moveToIndex(next((i for i, r in enumerate(self.randuri) if r["id"] == tinta), 0))
		if v["mesaj"] != self.ultimul_mesaj:
			self.mesaj = self.ultimul_mesaj = v["mesaj"]
		self.arata()

	def _ales(self):
		i = self["lista"].getSelectionIndex() if self.randuri else None
		return self.randuri[i] if i is not None and 0 <= i < len(self.randuri) else None

	def altRand(self):
		# The answer to the last key stays until the user moves the cursor; refilling the list does not count.
		r = self._ales()
		if r is not None and r["id"] != self.pe_rand:
			self.pe_rand = r["id"]
			self.mesaj = ""
			self.arata()

	def arata(self):
		r = self._ales()
		if r is None:
			return
		alege = r["alege"] and not self.lucreaza
		self["nota"].setText(self.mesaj or r["detalii"])
		for culoare, text in (("green", _("Pune pe stick")), ("yellow", _("Pune în memoria internă"))):
			self["key_" + culoare].setText(text if alege else "")
			self["bara_" + culoare].setVisible(alege)

	def pune(self, unde):
		r = self._ales()
		if r is not None and r["alege"] and C.manager.cere(unde, r["id"]):
			self.deseneaza()
