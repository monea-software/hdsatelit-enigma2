# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Meniu > Setari > Retea > Servere media (JLF1312A, 0.8.2): un rand pe server (DLNA, Muzica, Filme), OK porneste sau
# opreste, prima pornire aduce pachetul din feed singura. MENU: motorul DLNA (MiniDLNA / Gerbera) si dosarele. Logica si
# textele sunt in Components/HdsServereMedia.py, aceleasi ca in pagina web /media-servers.
from Components import HdsServereMedia as M
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Screens.ChoiceBox import ChoiceBox
from Screens.Screen import Screen
from enigma import eTimer


class HdsServereMedia(Screen):
	skin = """<screen name="HdsServereMedia" resolution="1920,1080" position="center,center" size="1240,720" title="Servere media">
		<widget name="lista" position="30,25" size="1180,330" font="Regular;30" itemHeight="55" scrollbarMode="showOnDemand" />
		<widget name="descriere" position="30,370" size="1180,150" font="Regular;26" />
		<widget name="nota" position="30,525" size="1180,110" font="Regular;26" foregroundColor="#00c0c0c0" />
		<widget name="key_red" position="30,650" size="260,45" font="Regular;24" />
		<widget name="key_green" position="310,650" size="400,45" font="Regular;24" />
		<widget name="key_menu" position="730,650" size="480,45" font="Regular;24" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Servere media"))
		self["lista"] = MenuList([])
		self["descriere"] = Label("")
		self["nota"] = Label("")
		self["key_red"] = Label(_("Înapoi"))
		self["key_green"] = Label("")
		self["key_menu"] = Label(_("MENU: motorul DLNA și dosarele"))
		self.randuri = []
		self.stari = None
		self._inchis = False
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "MenuActions", "DirectionActions"], {
			"ok": self.comuta, "green": self.comuta, "cancel": self.close, "red": self.close, "menu": self.meniu,
			"up": self._sus, "down": self._jos, "left": self._sus, "right": self._jos}, -1)
		self.ceas = eTimer()
		self.ceas.callback.append(self.citeste)
		self.onClose.append(self._inchide)
		self.onLayoutFinish.append(self.citeste)
		self.ceas.start(2000)

	def _inchide(self):
		self._inchis = True
		self.ceas.stop()

	def _sus(self):
		self["lista"].up()
		self.arataAles()

	def _jos(self):
		self["lista"].down()
		self.arataAles()

	def citeste(self):
		"""Starea vine de la hds-servere-media pe un fir (nu tine interfata), apoi arata()."""
		if self._inchis:
			return

		def gata(stari, eroare):
			if not self._inchis:
				self.stari = stari if eroare is None else None
				self.arata()
		M._fir(M.stareProgram, gata)

	def arata(self):
		if self._inchis:
			return
		self.randuri = M.randuri(stari=self.stari or {})
		ales = self["lista"].getSelectionIndex() if self["lista"].list else 0
		self["lista"].setList(["%s    %s" % (r["titlu"], r["text_stare"]) for r in self.randuri])
		if self.randuri:
			self["lista"].moveToIndex(min(ales, len(self.randuri) - 1))
		else:
			self["descriere"].setText(_(M.T_NIMIC))
			self["nota"].setText("")
			self["key_green"].setText("")
		self.arataAles()

	def _ales(self):
		i = self["lista"].getSelectionIndex() if self.randuri else -1
		return self.randuri[i] if 0 <= i < len(self.randuri) else None

	def arataAles(self):
		r = self._ales()
		if r is None:
			return
		self["descriere"].setText(r["descriere"])
		mesaj = M.lucrare.mesaj if M.lucrare.mesaj and (M.lucrare.ocupat == r["id"] or M.lucrare.eroare) else ""
		self["nota"].setText(mesaj or r["nota"])
		verde = {"pornit": _("Oprește"), "oprit": _("Pornește"), "cazut": _("Pornește"),
			"lipsa": _("Instalează și pornește")}.get(r["stare"], "")
		self["key_green"].setText(verde)

	def comuta(self):
		r = self._ales()
		if r is None or self._inchis:
			return
		_pornit, mesaj = M.comuta(r["id"], session=self.session, stari=self.stari)
		if mesaj:
			self["nota"].setText(mesaj)
		self.arata()

	def meniu(self):
		motor = M.motorDlna()
		alegeri = [
			(_("Motorul DLNA: MiniDLNA (mic, implicit)") + ("  ✓" if motor == "minidlna" else ""), ("motor", "minidlna")),
			(_("Motorul DLNA: Gerbera (mai multe funcții)") + ("  ✓" if motor == "gerbera" else ""), ("motor", "gerbera")),
			(_("Dosarul filmelor..."), ("dosar", "video")),
			(_("Dosarul muzicii..."), ("dosar", "muzica")),
			(_("Dosarul pozelor..."), ("dosar", "poze")),
			(_(M.T_DOSARE_SINGURE), ("singure", None)),
		]
		self.session.openWithCallback(self._dinMeniu, ChoiceBox, title=_("Servere media"), list=alegeri)

	def _dinMeniu(self, alegere):
		if not alegere or self._inchis:
			return
		fel, valoare = alegere[1]
		if fel == "motor":
			M.schimbaMotorDlna(valoare, stari=self.stari)
			self.citeste()
		elif fel == "singure":
			for f in M.FELURI_DOSARE:
				M.puneDosare(f, [])
			self._repornesteDlnaPornit()
		elif fel == "dosar":
			from Screens.LocationBox import LocationBox
			alese = M.dosareAlese(valoare)
			inceput = alese[0] if alese else "/media/hdd/"
			self.session.openWithCallback(lambda cale: self._dosarAles(valoare, cale), LocationBox,
				text=_("Alege dosarul"), currDir=inceput)

	def _dosarAles(self, fel, cale):
		if not cale or self._inchis:
			return
		M.puneDosare(fel, [cale])
		self._repornesteDlnaPornit()

	def _repornesteDlnaPornit(self):
		"""Dosarele noi se iau la pornire: serverele pornite se repornesc singure."""
		st = self.stari or {}
		for id_ in ("dlna", "muzica"):
			if st.get(id_, {}).get("stare") == "pornit" and not M.lucrare.ocupat:
				M.lucrare.comanda(id_, "restart")
				break
		self.citeste()
