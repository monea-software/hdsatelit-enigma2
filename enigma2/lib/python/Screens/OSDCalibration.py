# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# OSDCalibration: "Screen edges" (overscan). Full screen: the test frame (four thick lines, chosen side in amber),
# the area where menu windows stay (thin line) and, in the middle, the window with the chosen side, edges, help
# and keys. OK selects the side (all, top, right, bottom, left), arrows move it, Green saves, Yellow sets factory
# edges (0), Red cancels and restores the previous state. Logic (edges,
# limits, writing to driver) is in Components/HdsMargini.py, same as the web page /margini-ecran. When the receiver has
# the driver (/proc/stb/fb/dst_left), the display shrinks on the spot and the frame is drawn at the screen
# edge (the driver moves it); without the driver (other receivers, emulator) the frame is drawn between the edges,
# to see where it would reach.
#
# Skin: HdsMarginiEcran from skin.xml; on another skin, the reserve below, written on 1280 and scaled to screen.

from enigma import ePoint, eSize, gRGB, getDesktop

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components import HdsMargini as M
from Tools.ScaledSkin import scaledSkin


def initConfigOSDCalibration():
	M.initConfig()


def aplicaCalibrarea():
	"""Saved margins, written to driver (if the receiver has it)."""
	latime, inaltime = M.marimeEcran()
	return M.aplica(M.citeste(latime, inaltime), latime, inaltime)


def InitOSDCalibration():
	"""Apply saved margins once after video setup, including required defaults."""
	from os.path import isfile
	M.initConfig()
	# On platform-util, fb/dst_* can already read 720x576 while the numeric
	# dimensions used by vmpeg are zero. Seed them even with zero margins,
	# or the driver subtracts a full screen from the preview and wraps.
	if isfile("/usr/share/platform/dvb_init"):
		aplicaCalibrarea()
		return
	latime, inaltime = M.marimeEcran()
	M.aplica(M.citeste(latime, inaltime), latime, inaltime, la_pornire=True)


# Reserve on 1280 (1920 x 2/3 dimensions), skin colors HDSatelit written as numbers.
SKIN_REZERVA = """
<screen name="HdsMarginiEcran" position="0,0" size="1280,720" backgroundColor="#0010162A" flags="wfNoBorder" title="Marginile ecranului">
	<eLabel position="48,27" size="1184,1" backgroundColor="#009FB4FF" zPosition="1" />
	<eLabel position="48,692" size="1184,1" backgroundColor="#009FB4FF" zPosition="1" />
	<eLabel position="48,27" size="1,666" backgroundColor="#009FB4FF" zPosition="1" />
	<eLabel position="1231,27" size="1,666" backgroundColor="#009FB4FF" zPosition="1" />
	<widget name="zona_text" position="59,32" size="533,24" font="Regular;16" foregroundColor="#009FB4FF" backgroundColor="#0010162A" transparent="1" valign="center" noWrap="1" zPosition="1" />
	<widget name="linie_sus" position="0,0" size="1280,4" backgroundColor="#00F2F4F8" zPosition="3" />
	<widget name="linie_dreapta" position="1276,0" size="4,720" backgroundColor="#00F2F4F8" zPosition="3" />
	<widget name="linie_jos" position="0,716" size="1280,4" backgroundColor="#00F2F4F8" zPosition="3" />
	<widget name="linie_stanga" position="0,0" size="4,720" backgroundColor="#00F2F4F8" zPosition="3" />
	<eLabel position="273,147" size="734,427" backgroundColor="#00282D3F" zPosition="2" />
	<eLabel position="273,147" size="734,1" backgroundColor="#99FFFFFF" zPosition="3" />
	<widget source="Title" render="Label" position="295,157" size="691,37" font="Bold;24" foregroundColor="#00F2F4F8" backgroundColor="#00282D3F" transparent="1" valign="center" noWrap="1" zPosition="3" />
	<eLabel position="295,200" size="691,1" backgroundColor="#D9FFFFFF" zPosition="3" />
	<widget name="latura" position="295,211" size="691,32" font="Bold;21" foregroundColor="#00F5B83D" backgroundColor="#00282D3F" transparent="1" valign="center" noWrap="1" zPosition="3" />
	<widget name="valori" position="295,245" size="691,29" font="Regular;19" foregroundColor="#00F2F4F8" backgroundColor="#00282D3F" transparent="1" valign="center" noWrap="1" zPosition="3" />
	<widget name="ajutor" position="295,280" size="691,176" font="Regular;19" foregroundColor="#00C9D2E3" backgroundColor="#00282D3F" transparent="1" zPosition="3" />
	<widget name="stare" position="295,461" size="691,27" font="Regular;16" foregroundColor="#00AEB9CC" backgroundColor="#00282D3F" transparent="1" valign="center" noWrap="1" zPosition="3" />
	<eLabel position="295,496" size="691,1" backgroundColor="#D9FFFFFF" zPosition="3" />
	<eLabel position="295,515" size="4,21" backgroundColor="#00E5484D" zPosition="3" />
	<widget name="key_red" position="305,509" size="213,32" font="Regular;19" foregroundColor="#00F2F4F8" backgroundColor="#00282D3F" transparent="1" valign="center" noWrap="1" zPosition="3" />
	<eLabel position="529,515" size="4,21" backgroundColor="#0046B06A" zPosition="3" />
	<widget name="key_green" position="540,509" size="213,32" font="Regular;19" foregroundColor="#00F2F4F8" backgroundColor="#00282D3F" transparent="1" valign="center" noWrap="1" zPosition="3" />
	<eLabel position="764,515" size="4,21" backgroundColor="#00E8B93A" zPosition="3" />
	<widget name="key_yellow" position="775,509" size="213,32" font="Regular;19" foregroundColor="#00F2F4F8" backgroundColor="#00282D3F" transparent="1" valign="center" noWrap="1" zPosition="3" />
</screen>"""

# frame colors: from skin HDSatelit, otherwise the same as numbers (0xRRGGBB, opaque)
CULOARE_ALEASA = ("hdsAmber", 0xF5B83D)
CULOARE_LATURA = ("hdsText", 0xF2F4F8)
GROSIME = 6      # at 1920


def _culoare(nume, implicit):
	try:
		import skin
		c = skin.colorNames.get(nume)
		if c is not None:
			return c
	except Exception:
		pass
	return gRGB(implicit)


class OSDCalibration(Screen):
	"""Screen margins: OK chooses side, arrows move it, Green saves, Yellow = factory, Red cancels."""

	def __init__(self, session):
		self.skin = scaledSkin(SKIN_REZERVA)
		Screen.__init__(self, session)
		self.skinName = ["HdsMarginiEcran"]
		self.setTitle(_("Screen Margins / Overscan"))
		self.latime, self.inaltime = M.marimeEcran()
		self.inainte = M.citeste(self.latime, self.inaltime)
		self.margini = dict(self.inainte)
		self.latura = M.TOATE
		self.driver = M.areDriver()
		self.dinWeb = False
		self.proba = None
		self.timerProba = None

		for l in M.LATURI:
			self["linie_" + l] = Label("")
		self["zona_text"] = Label(_("Aici stau ferestrele meniului"))
		self["latura"] = Label("")
		self["valori"] = Label("")
		self["ajutor"] = Label(_("OK alege latura: toate, sus, dreapta, jos sau stânga. Săgeata spre margine duce latura "
			"aleasă spre marginea ecranului, săgeata opusă o aduce spre mijloc. La toate laturile, Sus și Dreapta măresc "
			"cadrul, Jos și Stânga îl micșorează. Potrivește cadrul până se vede întreg pe televizor."))
		self.notaManuala = (M.ajutorPotrivire("", _) if self.driver else
			_(M.stare(latime=self.latime, inaltime=self.inaltime)["nota"]))
		self["stare"] = Label(self.notaManuala)
		self["key_red"] = Label(_("Renunță"))
		self["key_green"] = Label(_("Salvează"))
		self["key_yellow"] = Label(_("Înapoi la implicite"))

		self.ajutorManual = self["ajutor"].getText()
		directii = {}
		for sageata in ("up", "down", "left", "right"):
			directii[sageata] = (lambda s=sageata: self.sageata(s))
			directii[sageata + "Repeated"] = (lambda s=sageata: self.sageata(s))
			directii[sageata + "Up"] = self.nimic      # button release: linked, so the log doesn't write "unknown action"
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], dict(directii, **{
			"ok": self.alegeLatura,
			"cancel": self.renunta,
			"red": self.renunta,
			"green": self.salveaza,
			"yellow": self.implicite,
			"blue": self.potriveste,
		}), -1)
		self.onLayoutFinish.append(self.pregateste)
		self.onHide.append(self._revino)
		self.onClose.append(self._revino)

	def pregateste(self):
		try:
			self.instance.move(ePoint(0, 0))
			self.instance.resize(eSize(self.latime, self.inaltime))
		except Exception as e:
			print("[OSDCalibration] marimea ecranului: %s" % e)
		self._stareMarita()
		self.arata()

	def _stareMarita(self):
		"""Enlarged text (Text size over 100 %): status note is a single line; from 125 % it exits the box ("...where
		margins would reach"). The font remains at the chosen size, and text that doesn't fit scrolls
		(lib/gui/elabel.h, eDerulare): nothing to do here."""
		return

	def arata(self):
		f = self.latime / 1920.0
		t = max(2, int(round(GROSIME * f)))
		if self.driver:
			x, y, w, h = 0, 0, self.latime, self.inaltime
		else:
			x, y, w, h = M.dreptunghi(self.margini, self.latime, self.inaltime)
		pozitii = {
			"sus": (x, y, w, t),
			"jos": (x, y + h - t, w, t),
			"stanga": (x, y, t, h),
			"dreapta": (x + w - t, y, t, h),
		}
		aleasa = _culoare(*CULOARE_ALEASA)
		obisnuita = _culoare(*CULOARE_LATURA)
		for l, (lx, ly, lw, lh) in pozitii.items():
			inst = self["linie_" + l].instance
			if inst is None:
				continue
			inst.move(ePoint(lx, ly))
			inst.resize(eSize(lw, lh))
			inst.setBackgroundColor(aleasa if self.latura in (M.TOATE, l) else obisnuita)
			inst.invalidate()
		nume = _(M.NUME[self.latura])
		if self.latura == M.TOATE:
			self["latura"].setText(nume)
		else:
			self["latura"].setText("%s: %d px" % (nume, self.margini[self.latura]))
		self["valori"].setText(M.textValori(self.margini, _))

	def potriveste(self):
		if self.proba or not self.driver:
			return
		from enigma import eTimer
		self.anterior = self.margini, self.latura
		self.proba = M.Potrivire(self.latime, self.inaltime)
		self.timerProba = eTimer()
		self.timerProba.callback.append(self._pasProba)
		self.latura = M.TOATE
		self["key_yellow"].setText("")
		self["key_green"].setText("")
		self["stare"].setText("")
		# Allow time to judge an uncropped display before the first step.
		self._previzualizare(3000)

	def _previzualizare(self, interval):
		self.margini = self.proba.margini
		if not M.aplica(self.margini, self.latime, self.inaltime):
			if self.dinWeb:
				self.renunta()
			else:
				self._revino()
				self["stare"].setText(M.ajutorPotrivire("error", _))
			return
		self.timerProba.start(interval, True)
		self["ajutor"].setText(M.ajutorPotrivire(self.proba.faza, _))
		self.arata()

	def _pasProba(self):
		if not self.proba:
			return
		if self.proba.faza != "scan":
			self.renunta()
			return
		self.proba.avanseaza()
		self._previzualizare(20000 if self.proba.faza == "limit" else 1000)

	def _opresteTimer(self):
		self.timerProba.stop()
		self.timerProba.callback.remove(self._pasProba)
		self.timerProba = self.proba = None

	def _revino(self):
		if not self.proba:
			return
		self._opresteTimer()
		self.margini, self.latura = self.anterior
		ok = M.aplica(self.margini, self.latime, self.inaltime)
		self["ajutor"].setText(self.ajutorManual)
		self["stare"].setText(self.notaManuala if ok else M.ajutorPotrivire("error", _))
		self["key_green"].setText(_("Salvează"))
		self["key_yellow"].setText(_("Înapoi la implicite"))
		self.arata()

	def nimic(self):
		pass

	def alegeLatura(self):
		if self.proba:
			if self.proba.faza != "confirm":
				self.proba.faza = "confirm"
				self.timerProba.start(20000, True)
				self["key_green"].setText(_("Salvează"))
				self["ajutor"].setText(M.ajutorPotrivire("confirm", _))
			return
		self.latura = M.urmatoarea(self.latura)
		self.arata()

	def sageata(self, sageata):
		if self.proba:
			return
		delta = M.delta_sageata(self.latura, sageata)
		if not delta:
			return
		noi = M.muta(self.margini, self.latura, delta, self.latime, self.inaltime)
		if noi != self.margini:
			self.margini = noi
			M.aplica(self.margini, self.latime, self.inaltime)
			self.arata()

	def implicite(self):
		if self.proba:
			return
		self.margini = M.implicite()
		M.aplica(self.margini, self.latime, self.inaltime)
		self.arata()

	def salveaza(self):
		if self.proba:
			if self.proba.faza != "confirm":
				return
			# The displayed frame is already applied. Commit only after visual confirmation.
			M.pune(self.margini, self.latime, self.inaltime, salveaza=True)
			self._opresteTimer()
			self.close(True)
			return
		M.pune(self.margini, self.latime, self.inaltime, salveaza=True)
		M.aplica(self.margini, self.latime, self.inaltime)
		self.close(True)

	def renunta(self):
		if self.proba:
			if not self.dinWeb:
				self._revino()
				return
			self._opresteTimer()
		M.aplica(self.inainte, self.latime, self.inaltime)
		self.close(False)
