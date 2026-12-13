# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# "Contribuțiile mele la SatBase" (0.7.8): ce a trimis receptorul la SatBase si ce a intrat (transpondere noi, acceptate,
# corectate, XP-ul contului legat, pe sateliti), cu bifa "Trimit ce găsesc la SatBase" la indemana (Verde) si SatBase in
# navigator (Galben; fara navigator pe receptor, codul QR al adresei, pentru telefon). Se deschide din ecranul cautarii oarbe
# (Scanare > Satelit > Căutare oarbă). Datele le aduce Components/HdsSatbaseContributii pe un fir (serverul testerilor ->
# SatBase), tinute 10 minute. Perechea din web: pagina /oarba, cardul SatBase.

from enigma import getDesktop, eTimer

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components.Sources.CanvasSource import CanvasSource
from Components import HdsSatbaseContributii as C


def _skin(latime, inaltime):
	x = lambda v: int(round(v * latime / 1920.0))
	y = lambda v: int(round(v * inaltime / 1080.0))
	f = lambda v: max(12, int(round(v * inaltime / 1080.0)))
	panou = "#10141a22"
	return """
	<screen name="HdsSatbaseContributii" position="0,0" size="%(l)d,%(h)d" flags="wfNoBorder" backgroundColor="#ff000000" title="SatBase">
		<eLabel position="%(px)d,%(py)d" size="%(pl)d,%(ph)d" backgroundColor="%(panou)s" zPosition="1" />
		<widget source="Title" render="Label" position="%(cx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" foregroundColor="#00ffffff" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="2" />
		<widget name="text" position="%(cx)d,%(tx)d" size="%(tl)d,%(tfh)d" font="Regular;%(xf)d" foregroundColor="#00e8eef4" backgroundColor="%(panou)s" transparent="1" zPosition="2" />
		<widget source="qr" render="Canvas" position="%(qx)d,%(tx)d" size="%(q)d,%(q)d" zPosition="2" />
		<widget source="key_red" render="Label" position="%(cx)d,%(jy)d" size="%(bl)d,%(jh)d" font="Regular;%(jf)d" foregroundColor="#00ff6b6b" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="2" />
		<widget source="key_green" render="Label" position="%(gx)d,%(jy)d" size="%(bl2)d,%(jh)d" font="Regular;%(jf)d" foregroundColor="#005dde96" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="2" />
		<widget source="key_yellow" render="Label" position="%(yx)d,%(jy)d" size="%(bl)d,%(jh)d" font="Regular;%(jf)d" foregroundColor="#00f5d76e" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="2" />
		<widget source="key_blue" render="Label" position="%(cx)d,%(by)d" size="%(cl)d,%(jh)d" font="Regular;%(jf)d" foregroundColor="#006cbcff" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="2" />
	</screen>""" % {
		"l": latime, "h": inaltime, "panou": panou,
		"px": x(120), "py": y(40), "pl": x(1680), "ph": y(1000),
		"cx": x(170), "cl": x(1580), "ty": y(56), "th": y(64), "tf": f(38),
		"tx": y(140), "tl": x(1100), "tfh": y(730), "xf": f(28), "by": y(900),
		"qx": x(1330), "q": y(380),
		"jy": y(950), "jh": y(50), "jf": f(24), "bl": x(400), "gx": x(590), "bl2": x(600), "yx": x(1210),
	}


class HdsSatbaseContributii(Screen):

	def __init__(self, session, qr=False):
		marime = getDesktop(0).size()
		self.skin = _skin(marime.width(), marime.height())
		Screen.__init__(self, session)
		self.setTitle(_(C.TEXT_CONTRIBUTII))
		self["text"] = ScrollLabel(_(C.TEXT_SE_INCARCA))
		self["qr"] = CanvasSource()
		self["key_red"] = StaticText(_("Înapoi"))
		self["key_green"] = StaticText(u"")
		self["key_yellow"] = StaticText(_(C.TEXT_NAVIGATOR))
		self["key_blue"] = StaticText(_("Lista sateliților SatBase"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": self.close, "cancel": self.close, "red": self.close, "green": self.bifa, "yellow": self.navigator,
			"up": self["text"].pageUp, "down": self["text"].pageDown, "blue": self.lista,
		}, -1)
		self._qr = False
		self._cu_qr = bool(qr)            # deschis din SatBase in navigator, pe un receptor fara navigator
		self._ceas = eTimer()
		try:
			self._ceas.callback.append(self._arata)
		except AttributeError:
			self._legatura = self._ceas.timeout.connect(self._arata)
		self.onLayoutFinish.append(self._incepe)
		self.onClose.append(self._ceas.stop)

	def _incepe(self):
		from Screens.HdsWebTelefon import deseneazaQr
		deseneazaQr(self, "qr", u"")
		if self._cu_qr:
			self._qr = deseneazaQr(self, "qr", C.ADRESA_SATBASE)
		self._arata()

	def _arata(self):
		d, se_incarca = C.contributii()
		randuri = C.randuri_contributii(d)
		if se_incarca and d is None:
			randuri = [_(C.TEXT_SE_INCARCA)]
		elif d is None:
			randuri = [_(C.TEXT_FARA_RETEA)] + randuri
		randuri += ["", _(C.TEXT_EXPLICATIE), _(C.TEXT_NUME)]
		lista = C.stare_lista()
		randuri += ["", "%s: %s" % (_(C.TEXT_LISTA), _("Da") if lista["automat"] else _("Nu")),
			"%s: %s" % (_(C.TEXT_PERIOADA), _("Zilnic") if lista["perioada"] == "zilnic" else _("Săptămânal")),
			_(C.TEXT_LISTA_EXPLICATIE), lista["mesaj"]]
		if self._qr:
			randuri += ["", _("Scanează codul cu telefonul: %s") % C.ADRESA_SATBASE]
		self["text"].setText("\n".join(randuri))
		self["key_green"].setText("%s: %s" % (_(C.TEXT_BIFA), _("Da") if C.trimite_pornit() else _("Nu")))
		if se_incarca or lista["in_curs"]:
			self._ceas.start(1000, True)

	def lista(self):
		from Screens.ChoiceBox import ChoiceBox
		s = C.stare_lista()
		self.session.openWithCallback(self._listaAleasa, ChoiceBox, title=_("Lista sateliților SatBase"), list=[
			(_(C.TEXT_ACTUALIZEAZA), "acum"),
			("%s: %s" % (_(C.TEXT_LISTA), _("Da") if s["automat"] else _("Nu")), "automat"),
			("%s: %s" % (_(C.TEXT_PERIOADA), _("Zilnic") if s["perioada"] == "zilnic" else _("Săptămânal")), "perioada")])

	def _listaAleasa(self, ales):
		if not ales:
			return
		s = C.stare_lista()
		if ales[1] == "acum":
			C.actualizeaza_lista(fortat=True)
		elif ales[1] == "automat":
			C.pune_lista(not s["automat"], s["perioada"])
		elif ales[1] == "perioada":
			C.pune_lista(s["automat"], "zilnic" if s["perioada"] == "saptamanal" else "saptamanal")
		self._arata()

	def bifa(self):
		C.pune_trimite(not C.trimite_pornit())
		if C.trimite_pornit():
			C.trimite_pe_fir()
		self._arata()

	def navigator(self):
		r = C.deschide_navigator(self.session)
		if r == "qr":
			from Screens.HdsWebTelefon import deseneazaQr
			self._qr = deseneazaQr(self, "qr", C.ADRESA_SATBASE)
			self._arata()
		elif r:
			self["text"].setText(r)


def deschide(session):
	session.open(HdsSatbaseContributii)
