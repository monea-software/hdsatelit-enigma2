# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Bluetooth remote pairing without stopping the current channel (remotes, keyboards, headsets, game controllers)."""
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.HdsBluetooth import manager
from Components.HdsBluetoothSunet import sunet, poate
from enigma import eTimer


class HdsBluetooth(Screen):
	skin = """<screen resolution="1920,1080" position="center,center" size="1000,600" title="Bluetooth">
		<widget name="nota" position="25,20" size="950,90" font="Regular;24" />
		<widget name="lista" position="25,120" size="950,240" />
		<widget name="sunet" position="25,365" size="950,90" font="Regular;22" />
		<widget name="stare" position="25,458" size="950,85" font="Regular;22" />
		<widget name="taste" position="25,550" size="950,35" font="Regular;23" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Bluetooth"))
		self.tip = None
		self["nota"] = Label(_("Vu+ BLE: ține AUDIO + MENU apăsate 5 secunde, apoi apasă GALBEN. Pentru alte telecomenzi, folosește modul lor de asociere."))
		self["lista"] = MenuList([])
		self["stare"] = Label("")
		# the film and IPTV sound in a headset: one row, only where an adapter exists (Components/HdsBluetoothSunet.py)
		self["sunet"] = Label("")
		self.ultimSunet = None
		self.managerOcupat = False
		self.areAdaptor = False
		self["taste"] = Label("")
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions", "MenuActions"], {
			"cancel": self.close, "red": self.close, "yellow": self.cauta, "ok": self.asociaza,
			"green": self.asociaza, "blue": self.schimbaSunetul,
			"menu": self.alegeTip, "up": self.sus, "down": self.jos,
			"left": self.intarziereMinus, "right": self.intarziereaPlus}, -2)
		self.timer = eTimer()
		self.timer.callback.append(self.actualizeaza)
		self.timer.callback.append(self.actualizeazaSunetul)
		self.onClose.append(self.timer.stop)
		self.last = None
		self.onFirstExecBegin.append(self.alegeTip)

	def sus(self):
		self["lista"].up()

	def jos(self):
		self["lista"].down()

	def alegeTip(self):
		self.tip = None
		self.last = None
		self.ultimSunet = None
		self["lista"].setList([(_("Telecomandă Bluetooth"), "telecomanda"),
			(_("Tastatură Bluetooth"), "tastatura"), (_("Căști și boxe Bluetooth"), "casti"),
			(_("Controler de jocuri (PlayStation 4/5, Xbox)"), "controler")])
		self["nota"].setText(_("Alege ce vrei să asociezi prin Bluetooth."))
		self["taste"].setText(_("ROȘU: închide   OK: alege"))
		self["stare"].setText("")
		self["sunet"].setText("")

	def dezasociaza(self):
		cur = self["lista"].getCurrent()
		if self.tip in ("telecomanda", "tastatura", "controler") and cur:
			manager.porneste("dezasociaza", cur[1])
			self.actualizeaza()

	def incepe(self):
		manager.porneste("citeste", "", self.tip)
		self.areAdaptor = poate()
		if self.areAdaptor:
			sunet.porneste()
			sunet.citeste()
		self.actualizeaza()
		self.timer.start(500)

	def _intarziere(self, pas):
		if self.areAdaptor:
			from Components.HdsBluetoothSunet import INTARZIERE_PAS
			sunet.intarziere(sunet.stare().get("intarziere", 0) + pas * INTARZIERE_PAS)
			self.actualizeazaSunetul()

	def intarziereMinus(self):
		self._intarziere(-1)

	def intarziereaPlus(self):
		self._intarziere(1)

	def schimbaSunetul(self):
		if self.tip == "controler":
			# Controller profile and button learning.
			from Screens.HdsControlere import HdsControlere
			self.session.open(HdsControlere)
			return
		if self.areAdaptor:
			sunet.alege(sunet.urmatorul())
			self.actualizeazaSunetul()

	def cauta(self):
		if self.tip is None:
			return
		manager.porneste("cauta", "", self.tip)
		self.actualizeaza()

	def asociaza(self):
		cur = self["lista"].getCurrent()
		if cur:
			if self.tip is None:
				self.tip = cur[1]
				self.last = None
				if self.tip == "telecomanda":
					self["nota"].setText(_("Vu+ BLE: ține AUDIO + MENU apăsate 5 secunde, apoi apasă GALBEN. Pentru alte telecomenzi, folosește modul lor de asociere."))
				elif self.tip == "controler":
					# BTF1512A: controller pairing, step by step; on USB cable it works without pairing
					self["nota"].setText(_("1. Pune controlerul în modul de asociere (pașii de mai jos).  2. Apasă GALBEN.  3. Alege controlerul și apasă OK. Pe cablu USB merge fără asociere."))
					self["sunet"].setText(_("PS4: ține apăsate SHARE și PS până clipește repede lumina. PS5: ține apăsate CREATE și PS până clipește lumina din jurul touchpad-ului. Xbox: ține apăsat butonul mic de asociere de sus până clipește repede sigla."))
				else:
					self["nota"].setText(_("Pune dispozitivul în modul de asociere, apoi apasă GALBEN."))
				if self.tip == "casti":
					self["taste"].setText(_("GALBEN: caută   OK: asociază   MENU: categorii"))
				elif self.tip == "controler":
					self["taste"].setText(_("GALBEN: caută   OK: asociază   ALBASTRU: tastele controlerului   0: dezasociază"))
				else:
					self["taste"].setText(_("GALBEN: caută   OK: asociază   MENU: categorii   0: dezasociază"))
				self["actiuniSterge"] = ActionMap(["NumberActions"], {"0": self.dezasociaza}, -2)
				self.incepe()
				return
			if self.tip == "casti":
				sunet.alege(cur[1])
			else:
				manager.porneste("asociaza", cur[1], self.tip)
			self.actualizeaza()

	def actualizeaza(self):
		tip = getattr(self, "tip", "telecomanda")
		if tip is None:
			return
		s = sunet.stare() if tip == "casti" else manager.stare()
		rows = []
		for r in s["dispozitive"]:
			if r["conectata"]:
				status = _("legătură Bluetooth activă")
			elif r.get("fara_nume"):
				status = _("asociat") if r["asociata"] else _("nou")
			else:
				status = _("asociată") if r["asociata"] else _("nouă")
			rows.append((r["nume"] + " - " + status, r["id"]))
		if rows != self.last:
			from Components.HdsCursorLista import pune_randurile
			pune_randurile(self["lista"], rows, cheie=1)
			self.last = rows
		self["stare"].setText(s["message"])

	def actualizeazaSunetul(self):
		if not self.areAdaptor or self.tip != "casti":
			return
		ocupat = manager.stare()["ocupat"]
		# a search for remotes also finds the headsets: they are read again when it ends
		if self.managerOcupat and not ocupat:
			sunet.citeste()
		self.managerOcupat = ocupat
		s = sunet.stare()
		text = sunet.eticheta() + "   " + _("ALBASTRU: schimbă") + "\n" + \
			_("Întârzierea sunetului în cască: %d ms   STÂNGA/DREAPTA: schimbă") % s.get("intarziere", 0) + "\n" + s["message"]
		if text != self.ultimSunet:
			self["sunet"].setText(text)
			self.ultimSunet = text
