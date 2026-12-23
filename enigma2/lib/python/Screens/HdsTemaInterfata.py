# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTemaInterfata: "Interface theme" (Menu > Interface and appearance), TV menu theme: Classic (airy, as before),
# Pro (dense, following the Pro theme Stitch screens) or Simple (THM0112A: like a TV app, rounded cards and
# channel list in IPTV app style). Three preview cards; Left / Right switch to the adjacent theme, Green or OK
# applies now, Yellow keeps it for the next boot, Red or EXIT closes. Applying writes the setting
# (config.skin.tema_tv); Apply now restarts on the safe path (TryQuitMainloop 3, like
# "Restart interface" from the menu): the skin is read only at boot. Logic is in Components/HdsTemaTv.py,
# same as the /tv-theme web page. The theme here does NOT change the web interface theme (different setting).
#
# Skin: HdsTemaInterfata from skin.xml (Classic), skin_pro.xml (Pro) and skin_simplu.xml (Simple); on another skin, the fallback
# below, on 1280 (cards are made by _skinRezerva, one for each theme in HdsTemaTv.TEME). The theme belongs to the
# HDSatelit skin: with another skin selected, the message explains why it cannot be chosen (HdsTemaTv.textAltSkin).

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components import HdsTemaTv as T
from Tools.ScaledSkin import scaledSkin

def _cartonas(tema, x, w):
	"""A theme card in the reserve of 1280: selection border, name, status, short phrase, image and description."""
	h = 328
	rez = []
	for nume, pos, size in (("sus", (x, 109), (w, 3)), ("jos", (x, 109 + h - 3), (w, 3)), ("st", (x, 109), (3, h)),
			("dr", (x + w - 3, 109), (3, h))):
		rez.append('<widget name="chenar_%s_%s" position="%d,%d" size="%d,%d" backgroundColor="#009FB4FF" zPosition="3" />'
			% ((tema, nume) + pos + size))
	rez.append('<eLabel position="%d,109" size="%d,%d" backgroundColor="#00181D2E" cornerRadius="8" zPosition="1" />' % (x, w, h))
	rez.append('<widget name="nume_%s" position="%d,117" size="%d,40" font="Bold;27" foregroundColor="#00F2F4F8" '
		'backgroundColor="#00181D2E" transparent="1" valign="center" noWrap="1" zPosition="2" />' % (tema, x + 12, w // 2 - 12))
	rez.append('<widget name="stare_%s" position="%d,117" size="%d,40" font="Regular;16" foregroundColor="#004FD18B" '
		'backgroundColor="#00181D2E" transparent="1" halign="right" valign="center" noWrap="1" zPosition="2" />'
		% (tema, x + w // 2, w // 2 - 12))
	rez.append('<widget name="scurt_%s" position="%d,157" size="%d,27" font="Regular;17" foregroundColor="#00C9D2E3" '
		'backgroundColor="#00181D2E" transparent="1" valign="center" noWrap="1" zPosition="2" />' % (tema, x + 12, w - 24))
	pw = w - 24
	rez.append('<ePixmap pixmap="tema/%s.jpg" position="%d,189" size="%d,%d" scale="1" zPosition="2" />' % (tema, x + 12, pw, pw * 9 // 16))
	y = 189 + pw * 9 // 16 + 4
	rez.append('<widget name="descriere_%s" position="%d,%d" size="%d,%d" font="Regular;16" foregroundColor="#00C9D2E3" '
		'backgroundColor="#00181D2E" transparent="1" zPosition="2" />' % (tema, x + 12, y, pw, 109 + h - 6 - y))
	return rez


def _skinRezerva():
	n = len(T.TEME)
	spatiu = 10
	w = (1141 - spatiu * (n - 1)) // n
	rez = ['<screen name="HdsTemaInterfata" position="48,27" size="1184,666" backgroundColor="#0D10162A" flags="wfNoBorder" title="Tema interfeței">',
		'<eLabel position="0,0" size="1184,1" backgroundColor="#99FFFFFF" zPosition="1" />',
		'<widget source="Title" render="Label" position="21,12" size="1024,37" font="Bold;27" foregroundColor="#00F2F4F8" backgroundColor="#0D10162A" transparent="1" valign="center" noWrap="1" zPosition="1" />',
		'<widget source="global.CurrentTime" render="Label" position="1056,12" size="107,37" font="Bold;27" foregroundColor="#00F2F4F8" backgroundColor="#0D10162A" transparent="1" halign="right" valign="center" zPosition="1"><convert type="ClockToText">Format:%H:%M</convert></widget>',
		'<eLabel position="21,59" size="1141,1" backgroundColor="#D9FFFFFF" zPosition="1" />',
		'<widget name="subtitlu" position="21,69" size="700,32" font="Regular;21" foregroundColor="#00F2F4F8" backgroundColor="#0D10162A" transparent="1" valign="center" noWrap="1" zPosition="1" />',
		'<widget name="indiciu" position="730,69" size="432,32" font="Regular;17" foregroundColor="#00AEB9CC" backgroundColor="#0D10162A" transparent="1" halign="right" valign="center" noWrap="1" zPosition="1" />']
	for i, tema in enumerate(T.TEME):
		rez.extend(_cartonas(tema, 21 + i * (w + spatiu), w))
	rez.extend([
		'<widget name="nota" position="21,453" size="1141,53" font="Regular;17" foregroundColor="#00C9D2E3" backgroundColor="#0D10162A" transparent="1" zPosition="1" />',
		'<widget name="mesaj" position="21,509" size="1141,53" font="Regular;17" foregroundColor="#00F5B83D" backgroundColor="#0D10162A" transparent="1" zPosition="1" />',
		'<eLabel position="21,616" size="1141,1" backgroundColor="#D9FFFFFF" zPosition="1" />'])
	for i, (tasta, culoare) in enumerate((("red", "E5484D"), ("green", "46B06A"), ("yellow", "E8B93A"), ("blue", "3D7BE0"))):
		x = 21 + i * 285
		rez.append('<eLabel position="%d,629" size="4,21" backgroundColor="#00%s" zPosition="1" />' % (x, culoare))
		rez.append('<widget name="key_%s" position="%d,624" size="269,32" font="Regular;19" foregroundColor="#00F2F4F8" '
			'backgroundColor="#0D10162A" transparent="1" valign="center" noWrap="1" zPosition="1" />' % (tasta, x + 11))
	rez.append('</screen>')
	return "\n".join(rez)

CHENARE = ("sus", "jos", "st", "dr")


class HdsTemaInterfata(Screen):
	"""TV interface theme: Left / Right to choose, Green or OK to apply."""

	def __init__(self, session):
		self.skin = scaledSkin(_skinRezerva())
		Screen.__init__(self, session)
		self.skinName = ["HdsTemaInterfata"]
		self.setTitle(_("Tema interfeței"))
		self["subtitlu"] = Label(_("Alege cum arată meniurile pe televizor"))
		self["indiciu"] = Label(_("INFO: rând ECM compact"))
		for t in T.TEME:
			self["nume_" + t] = Label(_(T.NUME[t]))
			self["stare_" + t] = Label("")
			self["scurt_" + t] = Label(_(T.SCURT[t]))
			self["descriere_" + t] = Label(_(T.DESCRIERE[t]))
			for c in CHENARE:
				self["chenar_%s_%s" % (t, c)] = Label("")
		self["nota"] = Label(_("Tema de pe televizor e separată de tema interfeței web: aceea se alege în browser, la Setări, și rămâne cum e."))
		self["mesaj"] = Label("")
		self["key_red"] = Label(_("Închide"))
		self["key_green"] = Label(_("Aplică acum"))
		self["key_yellow"] = Label(_("La următoarea pornire"))
		self["key_blue"] = Label(_("Vremea"))
		actiuni = {
			"info": self.ecmCompact,
			"ok": self.aplica,
			"green": self.aplica,
			"cancel": self.close,
			"red": self.close,
			"yellow": self.laPornire,
			"menu": self.implicita,
			"blue": self.vremea,
			"left": self.stanga,
			"right": self.dreapta,
		}
		actiuni["up"] = lambda: self._varianta(-1)
		actiuni["down"] = lambda: self._varianta(1)
		for nume in ("upRepeated", "downRepeated", "leftRepeated", "rightRepeated", "upUp", "downUp",
				"leftUp", "rightUp"):
			actiuni[nume] = self.nimic
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions", "MenuActions", "InfoActions"], actiuni, -1)
		self.cursor = T.aleasa()
		self.varianta = T.varianta()
		self.onLayoutFinish.append(self.arata)
		getattr(self, "onLayoutFinish", []).append(self._descrieriMarite)

	def _descrieriMarite(self):
		"""Enlarged text (Text size over 100 %, Components/HdsMarireText): the description under each theme's image has
		room for two rows, between the image and the bottom border (at 115 % the third row, "key legend down.", was lost).
		The description font decreases by one pixel until it fits, but not below the size at 100 %, where it fits.
		At 100 % nothing changes."""
		try:
			from Components import HdsMarireText as MT
			if not MT.marit():
				return
			for t in T.NUME:
				w = self.get("descriere_" + t)
				if w is not None and w.instance is not None:
					MT.potrivesteFont(w.instance, w.instance.size().height(), MT.marimeFont(w.instance))
		except Exception as e:
			print("[HdsTemaInterfata] textul marit: %s" % e)

	def _varianta(self, pas):
		chei = tuple(T.VARIANTE)
		self.varianta = chei[(chei.index(self.varianta) + pas) % len(chei)]
		self.arata()

	def arata(self):
		self["subtitlu"].setText(_("Sus/jos pentru culori · %s") % _(T.VARIANTE[self.varianta]))
		s = T.stare(traducere=_)
		for tema in s["teme"]:
			t = tema["id"]
			if not tema["disponibila"]:
				text = _("Lipsește din skin")
			elif tema["activa"] and tema["aleasa"]:
				text = _("Tema de acum")
			elif tema["aleasa"]:
				text = _("Aleasă, după repornire")
			elif tema["activa"]:
				text = _("Pe ecran până la repornire")
			else:
				text = ""
			self["stare_" + t].setText(text)
			for c in CHENARE:
				w = self["chenar_%s_%s" % (t, c)]
				if t == self.cursor:
					w.show()
				else:
					w.hide()
		if not s["skin_imaginii"]:
			self["mesaj"].setText(s["nota_skin"])
		elif s["repornire"]:
			self["mesaj"].setText(_("Tema %s se vede după repornirea interfeței.") % _(T.NUME[s["aleasa"]]))
		elif s["lipsa"]:
			self["mesaj"].setText(s["nota_lipsa"])
		else:
			self["mesaj"].setText(_("Aplică acum repornește interfața. La următoarea pornire păstrează alegerea fără repornire."))

	def nimic(self):
		pass

	def vremea(self):
		from Screens.HdsVremea import HdsVremea
		self.session.open(HdsVremea)

	def ecmCompact(self):
		from Components import HdsEcmTema as E
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(self._ecmAles, ChoiceBox, title=_("Rând ECM compact"),
			list=[(_("Nu"), False), (_("Da"), True)], selection=1 if E.compact() else 0)

	def _ecmAles(self, alegere):
		if alegere is None:
			return
		from Components import HdsEcmTema as E
		try:
			E.alegeCompact(alegere[1])
		except Exception:
			self["mesaj"].setText(_("Alegerea ECM nu a putut fi salvată."))
			return
		self["mesaj"].setText(_("Rând ECM compact: %s. Punctele … indică informații păstrate în pagina Acces din a doua bară.")
			% (_("Da") if E.compact() else _("Nu")))

	def _muta(self, pas):
		"""neighboring theme (Left / Right), without wrapping from one end to the other"""
		try:
			i = T.TEME.index(self.cursor)
		except ValueError:
			i = 0
		self.cursor = T.TEME[max(0, min(len(T.TEME) - 1, i + pas))]
		self.arata()

	def stanga(self):
		self._muta(-1)

	def dreapta(self):
		self._muta(1)

	def implicita(self):
		self.cursor = T.IMPLICITA
		self.varianta = "standard"
		self.arata()

	def aplica(self, acum=True):
		tema = self.cursor
		if tema == T.aleasa() == T.activa() and self.varianta == T.varianta() == T.variantaActiva():
			self["mesaj"].setText(_("Tema este deja aplicată."))
			return
		bun, mesaj, schimbata = T.seteaza(tema, traducere=_, varianta=self.varianta)
		if not bun:
			self["mesaj"].setText(mesaj)
			return
		self.arata()
		if not schimbata:
			self["mesaj"].setText(mesaj)
			return
		if acum:
			self.reporneste(True)
		else:
			self["mesaj"].setText(_("Tema %s este păstrată pentru următoarea pornire a interfeței.") % _(T.NUME[tema]))

	def laPornire(self):
		self.aplica(acum=False)

	def reporneste(self, da=False):
		if da:
			from Screens.Standby import TryQuitMainloop
			self.session.open(TryQuitMainloop, 3)
		else:
			self.arata()
