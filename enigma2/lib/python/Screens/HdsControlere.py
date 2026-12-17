# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Tastele controlerului de jocuri (PlayStation, Xbox, alte controlere), pe cablu USB si prin Bluetooth (BTF1512A).

Fiecare rand: o tasta a telecomenzii si butoanele controlerului care o dau. OK pe un rand: „Apasa pe controler butonul pe
care il vrei” (ca la jocuri): butonul apasat primeste tasta randului (si nu mai da ce dadea inainte). GALBEN: profilul din fabrica. STANGA/DREAPTA: alta
familie de controlere. Datele si logica: Components/HdsControlere.py; aceeasi pagina in web: /bluetooth.
"""
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components import HdsControlere as H
from enigma import eTimer


class HdsControlere(Screen):
	skin = """<screen resolution="1920,1080" position="center,center" size="1100,760" title="Controlere de jocuri">
		<widget name="nota" position="25,15" size="1050,100" font="Regular;22" />
		<widget name="lista" position="25,120" size="1050,500" font="Regular;24" itemHeight="36" scrollbarMode="showOnDemand" />
		<widget name="stare" position="25,625" size="1050,80" font="Regular;24" />
		<widget name="taste" position="25,710" size="1050,35" font="Regular;22" />
	</screen>"""

	def __init__(self, session, familie=None):
		Screen.__init__(self, session)
		self.m = H.manager()
		H.porneste()
		self.familie = familie or self.m.familie_implicita()
		# BTF1512A 19:16: acelasi ecran e si „Invata telecomanda” pentru receptorul IR pe USB
		self.setTitle(_("Învață telecomanda (receptor IR pe USB)") if self.familie == "ir_usb" else _("Controlere de jocuri"))
		self.alege = None               # actiunea aleasa cu OK, pentru care se invata butonul
		self["nota"] = Label("")
		self["lista"] = MenuList([])
		self["stare"] = Label("")
		self["taste"] = Label(_("OK: alege butonul   GALBEN: profilul din fabrică   STÂNGA/DREAPTA: alt controler   EXIT: închide"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"cancel": self.iesi, "red": self.iesi, "ok": self.ok, "yellow": self.fabrica,
			"left": self.familiaAnterioara, "right": self.familiaUrmatoare,
			"up": self.sus, "down": self.jos}, -2)
		self.ceas = eTimer()
		self.ceas.callback.append(self.actualizeaza)
		self.onClose.append(self.ceas.stop)
		self.onClose.append(self.m.renunta)
		self.ultim = None
		self.onLayoutFinish.append(self.porneste)

	def porneste(self):
		self.arata()
		self.ceas.start(250)

	def sus(self):
		if self.alege is None:
			self["lista"].up()

	def jos(self):
		if self.alege is None:
			self["lista"].down()

	def _familii(self):
		return [f[0] for f in H.FAMILII]

	def familiaAnterioara(self):
		self._schimbaFamilia(-1)

	def familiaUrmatoare(self):
		self._schimbaFamilia(1)

	def _schimbaFamilia(self, pas):
		if self.alege is not None:
			return
		f = self._familii()
		self.familie = f[(f.index(self.familie) + pas) % len(f)] if self.familie in f else f[0]
		self.ultim = None
		self.arata()

	def arata(self):
		randuri = []
		for actiune, eticheta, butoane in self.m.tabel_actiuni(self.familie):
			randuri.append(("%s:  %s" % (eticheta, ", ".join(butoane) if butoane else _("niciun buton")), actiune))
		if randuri != self.ultim:
			index = self["lista"].getSelectedIndex() if self.ultim else 0
			self["lista"].setList(randuri)
			if randuri:
				self["lista"].moveToIndex(min(index, len(randuri) - 1))
			self.ultim = randuri
		nume = dict(H.FAMILII).get(self.familie, self.familie)
		conectate = self.m.lista()
		if conectate:
			text = _("Conectat: %s.") % ", ".join("%s (%s, %s)" % (c["nume"], _(dict(H.FAMILII).get(c["familie"], "")),
				_("Bluetooth") if c["legatura"] == "bluetooth" else _("cablu USB")) for c in conectate)
		else:
			text = _("Niciun receptor IR pe USB găsit. Bagă receptorul IR (MCE, iMON sau altul) în portul USB.") if self.familie == "ir_usb" else \
				_("Niciun controler conectat. Leagă-l cu cablul USB sau asociază-l prin Bluetooth (Meniu > Bluetooth).")
		profil = _("profil schimbat de tine") if self.m.profiluri.schimbat(self.familie) else _("profilul din fabrică")
		self["nota"].setText(_("Tastele pentru: %s (%s).") % (_(nume), profil) + "\n" + text)

	def ok(self):
		if self.alege is not None:
			return
		cur = self["lista"].getCurrent()
		if cur:
			self.alege = cur[1]
			self.m.invata(self.familie, cur[1])
			self.actualizeaza()

	def fabrica(self):
		if self.alege is None:
			self.m.profiluri.fabrica(self.familie)
			self["stare"].setText(_("Am pus la loc profilul din fabrică."))
			self.ultim = None
			self.arata()

	def actualizeaza(self):
		if self.alege is not None:
			s = self.m.stare_invatare()
			eticheta = H.eticheta_actiune(self.alege)
			if s["invata"]:
				if self.familie == "ir_usb":
					self["stare"].setText(_("Apasă pe telecomanda nouă tasta pe care o vrei pentru %s (încă %d s). EXIT pe telecomanda receptorului: renunți.")
						% (eticheta, s["secunde"]))
				else:
					self["stare"].setText(_("Apasă pe controler butonul pe care îl vrei pentru %s (încă %d s). EXIT pe telecomandă: renunți.")
						% (eticheta, s["secunde"]))
				return
			self.alege = None
			r = s.get("rezultat")
			if r:
				self.familie = r["familie"]
				self["stare"].setText(_("Gata: %s face acum %s.") % (H.eticheta_buton(r["familie"], r["buton"]), eticheta))
			else:
				self["stare"].setText(_("N-a venit niciun buton. Am lăsat tastele cum erau."))
			self.ultim = None
		self.arata()

	def iesi(self):
		if self.alege is not None:
			self.m.renunta()
			self.alege = None
			self["stare"].setText(_("Am renunțat. Tastele au rămas cum erau."))
			return
		self.close()
