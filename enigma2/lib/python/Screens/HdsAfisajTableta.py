# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Direct association with the color display, including on models without an LCD."""
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.config import ConfigSelection, getConfigListEntry
from Components.Label import Label
from Components.Sources.CanvasSource import CanvasSource
from Components import HdsAfisajTableta as T
from Components import HdsAfisaj as A
from Components import HdsAfisajPagini as P


class HdsAfisajTableta(Screen, ConfigListScreen):
	skin = """<screen name="HdsAfisajTableta" resolution="1280,720" position="center,center" size="1200,650" title="Afișaj pe telefon sau tabletă">
	<widget name="nota" position="35,30" size="640,170" font="Regular;27" />
	<widget name="stare" position="35,220" size="640,50" font="Regular;27" />
	<widget name="adresa" position="35,290" size="640,90" font="Regular;23" />
	<widget name="config" position="35,395" size="670,110" itemHeight="54" font="Regular;25" secondfont="Regular;23" scrollbarMode="showOnDemand" />
	<widget source="qr" render="Canvas" position="730,90" size="420,420" />
	<widget name="key_red" position="35,560" size="190,50" font="Regular;24" />
	<widget name="key_green" position="230,560" size="220,50" font="Regular;24" />
	<widget name="key_yellow" position="460,560" size="270,50" font="Regular;24" />
	<widget name="key_blue" position="750,560" size="400,50" font="Regular;24" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_(T.TEXTE["titlu"]))
		self["nota"] = Label(_(T.TEXTE["scaneaza"]))
		self["stare"] = Label("")
		self["adresa"] = Label("")
		self["qr"] = CanvasSource()
		self["qr"].hdsSecret = True
		self["key_red"] = Label(_("Înapoi"))
		self["key_green"] = Label(_(T.TEXTE["porneste"]))
		self["key_yellow"] = Label(_(T.TEXTE["refa"]))
		self["key_blue"] = Label(_(P.TITLU))
		# AFC1512A: the tablet shows the color screens of the display (same theme and icon as the LCD, when present);
		# left/right switches on the fly, without separate saving
		self.tema = ConfigSelection(default=A.temaColor(), choices=A.alegeriColorTema())
		self.picon = ConfigSelection(default=getattr(getattr(A._cfg(), "color_picon", None), "value", "langa_nume"),
			choices=A.alegeriColorPicon())
		ConfigListScreen.__init__(self, [getConfigListEntry(_("Tema afișajului"), self.tema),
			getConfigListEntry(_("Pictograma canalului"), self.picon)], session=session, on_change=self._schimbat)
		# the choice is applied after a moment without presses: left/right remain immediate, settings written once
		from enigma import eTimer
		self.amanare = eTimer()
		self.amanare.callback.append(self._alegere)
		self.deAplicat = False
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"cancel": self.close, "red": self.close, "ok": self.comuta, "green": self.comuta,
			"yellow": lambda: self.cod(True), "blue": self.editor}, -2)
		self.inchis, self.ocupat = False, False
		self.onLayoutFinish.append(self.cod)
		self.onShown.append(self.cod)
		self.onClose.append(self._inchide)

	def _inchide(self):
		self.inchis = True
		if self.deAplicat:
			# the choice made just before exit is not lost
			self.amanare.stop()
			self._alegere()

	def _schimbat(self):
		self.deAplicat = True
		self.amanare.start(700, True)

	def _alegere(self):
		"""Theme and icon, applied on the fly on the tablet (and on the color LCD, when present): same path as the
		display screen and web page (A.set)."""
		self.deAplicat = False
		alese = {}
		if self.tema.value != A.temaColor():
			alese["color_tema"] = self.tema.value
		if self.picon.value != getattr(getattr(A._cfg(), "color_picon", None), "value", "langa_nume"):
			alese["color_picon"] = self.picon.value
		if not alese:
			return
		try:
			reusit, mesaj = A.seteaza(**alese)
		except Exception as e:
			A._jurnal("tema tabletei: %s" % type(e).__name__)
			reusit, mesaj = False, _("Salvarea nu a reușit.")
		if not self.inchis:
			self["stare"].setText(mesaj)
		if not reusit:
			self.tema.value = A.temaColor()
			self.picon.value = getattr(getattr(A._cfg(), "color_picon", None), "value", "langa_nume")
			self["config"].invalidateCurrent()

	def editor(self):
		if not self._webActiv():
			from Screens.HdsWebControlSetup import HdsWebControlSetup
			self.session.open(HdsWebControlSetup)
			return
		from Screens.HdsAfisaj import HdsAfisaj
		self.session.open(HdsAfisaj)

	def _webActiv(self):
		from Components.config import config
		web = getattr(getattr(config, "plugins", None), "hdswebcontrol", None)
		activ = getattr(web, "activ", None)
		return activ is None or bool(activ.value)

	def comuta(self):
		if self.ocupat:
			return
		if not self._webActiv():
			self.editor()
			return
		v = P.setari(A._cfg())["panou_ecran_browser"]
		self._salveaza("nu" if v == "da" else "da")

	def _salveaza(self, valoare):
		from twisted.internet import threads
		self.ocupat = True
		# Configuration is validated in the interface; writing to disk remains on the worker.
		def lucru():
			c = A._cfg().panou_ecran_browser
			c.value = valoare
			c.save()
			from Components.config import configfile
			configfile.save()
		def gata(_):
			self.ocupat = False
			from Components.SystemInfo import SystemInfo
			SystemInfo["HdsAfisaj"] = A.afisajConfigurabil()
			T.actualizeaza()
			if not self.inchis:
				self._stare()
		def esec(failure):
			self.ocupat = False
			if not self.inchis:
				self["stare"].setText(_("Salvarea nu a reușit."))
		threads.deferToThread(lucru).addCallbacks(gata, esec)

	def _stare(self):
		v = P.setari(A._cfg())["panou_ecran_browser"] == "da"
		self["stare"].setText(_("Activat") + ": " + (_("Yes") if v else _("No")))
		self["key_green"].setText(_("Oprește") if v else _(T.TEXTE["porneste"]))

	def cod(self, refa=False):
		if self.ocupat:
			return
		from Plugins.Extensions.HdsWebControl import plugin as W
		from Plugins.Extensions.HdsWebControl import https_web as H
		from twisted.internet import threads
		if not self._webActiv():
			self["stare"].setText(_("Enable the web interface"))
			self["key_blue"].setText(_("Web interface"))
			return
		self["key_blue"].setText(_(P.TITLU))
		https = H.stare()
		base = https["adresa"].rsplit("/", 1)[0] if https["pornit"] else W.adresaWeb()
		self._stare()
		if not base:
			self["stare"].setText(_("Fără rețea"))
			return
		self["adresa"].setText(base + "/display?panou=ecran")
		self.ocupat = True
		def lucru():
			from Components.HdsQr import matrice
			return matrice(base + "/display?panou=ecran#hds-display=" + T.legatura(refa))
		def gata(m):
			self.ocupat = False
			if refa and T._serviciu is not None:
				T._serviciu.revoca()
			if self.inchis:
				return
			c = self["qr"]
			w = h = 420
			for r in getattr(self, "renderer", []):
				if getattr(r, "source", None) is c and r.instance is not None:
					w, h = r.instance.size().width(), r.instance.size().height()
			c.clear();c.fill(0, 0, w, h, 0x00ffffff)
			pas = min(w, h) // (len(m) + 8)
			mx, my = (w-len(m)*pas)//2, (h-len(m)*pas)//2
			for y, rand in enumerate(m):
				for x, v in enumerate(rand):
					if v:
						c.fill(mx+x*pas, my+y*pas, pas, pas, 0)
			c.flush()
		def esec(raison):
			self.ocupat = False
			if not self.inchis:
				self["stare"].setText(_("Codul nu s-a putut face."))
		threads.deferToThread(lucru).addCallbacks(gata, esec)
