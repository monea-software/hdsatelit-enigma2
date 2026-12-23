# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# "Web interface on phone": a large QR code with the simple address of the web interface (http://<IP>/), the same every
# time, so the phone can scan it anytime and the user can bookmark it, plus addresses to write manually: http://<IP> and
# the .local name, only when avahi publishes it now.
#
# Why: the hdsatelit.local name does not open on every phone (Android without .local resolution in system, VPN, mobile data)
# nor when the receiver is booted in another image. The code has the IP address, so the phone no longer needs the name and the
# user writes nothing. It opens with the yellow key from Menu > Information > Network (Screens/Information.py,
# HdsNetworkInfo), the screen where the user looks for the receiver address.
#
# In the home network, the web interface asks for nothing (no code, no token, no password), so the code has nothing extra compared to
# the address. Only when the user set a password themselves and checked the web interface, the page asks for their password, once.
#
# Web counterpart: the web interface itself. The addresses above appear in /information/network too (same text as Network screen).

from enigma import getDesktop

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Sources.StaticText import StaticText
from Components.Sources.CanvasSource import CanvasSource

DESTINATIE = "/"
FUNDAL_PANOU = 0x10141a22		# panel color (#10141a22), for the code slot when there is no code


def _scala(latime, inaltime):
	x = lambda v: int(round(v * latime / 1920.0))
	y = lambda v: int(round(v * inaltime / 1080.0))
	f = lambda v: max(12, int(round(v * inaltime / 1080.0)))
	return x, y, f


def _skin(latime, inaltime):
	x, y, f = _scala(latime, inaltime)
	panou = "#10141a22"
	q = y(620)
	return """
	<screen name="HdsWebTelefon" position="0,0" size="%(l)d,%(h)d" flags="wfNoBorder" backgroundColor="#ff000000" title="Interfața web pe telefon">
		<eLabel position="%(px)d,%(py)d" size="%(pl)d,%(ph)d" backgroundColor="%(panou)s" zPosition="1" />
		<widget source="Title" render="Label" position="%(cx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" foregroundColor="#00ffffff" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="2" />
		<widget source="qr" render="Canvas" position="%(cx)d,%(qy)d" size="%(q)d,%(q)d" zPosition="2" />
		<widget source="pasi" render="Label" position="%(rx)d,%(qy)d" size="%(rl)d,%(pph)d" font="Regular;%(pf)d" foregroundColor="#00e8eef4" backgroundColor="%(panou)s" transparent="1" valign="top" zPosition="2" />
		<widget source="stare" render="Label" position="%(rx)d,%(sy)d" size="%(rl)d,%(sh)d" font="Regular;%(sf)d" foregroundColor="#00f5d76e" backgroundColor="%(panou)s" transparent="1" valign="top" zPosition="2" />
		<widget source="adresa" render="Label" position="%(cx)d,%(ay)d" size="%(cl)d,%(ah)d" font="Regular;%(af)d" foregroundColor="#00ffffff" backgroundColor="%(panou)s" transparent="1" valign="top" zPosition="2" />
		<widget source="jos" render="Label" position="%(cx)d,%(jy)d" size="%(cl)d,%(jh)d" font="Regular;%(jf)d" foregroundColor="#00a8b4c0" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="2" />
	</screen>""" % {
		"l": latime, "h": inaltime, "panou": panou,
		"px": x(120), "py": y(40), "pl": x(1680), "ph": y(1000),
		"cx": x(170), "cl": x(1580), "ty": y(56), "th": y(64), "tf": f(38),
		"q": q, "qy": y(140), "rx": x(170) + q + x(60), "rl": x(1750) - (x(170) + q + x(60)),
		"pph": y(300), "pf": f(29), "sy": y(450), "sh": y(320), "sf": f(30),
		"ay": y(785), "ah": y(140), "af": f(28), "jy": y(950), "jh": y(50), "jf": f(22),
	}


def adresaWeb():
	"""http://<receiver IP>[:port] (HdsWebControl.adresaWeb), or None without network"""
	try:
		from Plugins.Extensions.HdsWebControl.plugin import adresaWeb as adresa
		return adresa()
	except Exception as e:
		print("[HdsWebTelefon] adresa interfetei web: %r" % (e,))
		return None


def numeLocal():
	"""The .local name published NOW by avahi (hdsatelit.local, hdsatelit2.local), or "" (not written on screen: a name that does not
	respond would send the user exactly where it does not work)"""
	try:
		from Components.HdsComutareRetea import nume_local_stiut
		return nume_local_stiut()
	except Exception as e:
		print("[HdsWebTelefon] numele .local: %r" % (e,))
		return ""


def textCod(baza):
	"""What is written in the QR code: simple interface address, http://<IP>[:port]/, with nothing extra (good for bookmarks)."""
	return baza + DESTINATIE


def adreseScrise(baza, nume):
	"""Text under the code: IP address first (works on any phone in the house), then the .local name when published."""
	if nume:
		gazda = baza.split("//", 1)[-1]
		port = gazda[gazda.index(":"):] if ":" in gazda else u""
		return _("Sau scrie în browser: %s\nsau %s") % (baza, "http://" + nume + port)
	return _("Deschide în browser adresa %s.") % baza


def deseneazaQr(ecran, sursa, text, fundal=FUNDAL_PANOU):
	"""QR code of the text on CanvasSource's `sursa` (size from widget), or empty space. -> True if drawn"""
	c = ecran[sursa]
	latime = inaltime = 0
	for r in getattr(ecran, "renderer", []) or []:
		if getattr(r, "source", None) is c and r.instance is not None:
			latime, inaltime = r.instance.size().width(), r.instance.size().height()
	if not latime:
		return False
	try:
		if text:
			from Components.HdsQr import deseneaza
			deseneaza(c, text, latime, inaltime)
		else:
			c.clear()
			c.fill(0, 0, latime, inaltime, fundal)
		c.flush()
		return True
	except Exception as e:
		print("[HdsWebTelefon] codul QR: %r" % (e,))
		return False


class HdsWebTelefon(Screen):
	"""QR code with the web interface address (the same every time) and the addresses written below."""

	def __init__(self, session, destination="/"):
		self.destination = destination if destination.startswith("/") and not destination.startswith("//") else "/"
		marime = getDesktop(0).size()
		self.skin = _skin(marime.width(), marime.height())
		Screen.__init__(self, session)
		self.setTitle(_("Interfața web pe telefon"))
		self["qr"] = CanvasSource()
		self["pasi"] = StaticText(_("Scanează codul cu camera telefonului, în aceeași rețea cu receptorul. Se deschide "
			"interfața web, deja conectată, fără să scrii adresa."))
		self["stare"] = StaticText(u"")
		self["adresa"] = StaticText(u"")
		self["jos"] = StaticText(_("OK sau Ieșire închide."))
		self["actiuni"] = ActionMap(["OkCancelActions"], {"ok": self.close, "cancel": self.close}, -1)
		self.onLayoutFinish.append(self._arata)

	def _arata(self):
		destination = getattr(self, "destination", DESTINATIE)
		if not isinstance(destination, str):
			destination = DESTINATIE
		baza = adresaWeb()
		if not baza:
			deseneazaQr(self, "qr", u"")
			self["stare"].setText(_("Receptorul nu are legătură în rețea, deci pagina nu se poate deschide nici pe "
				"telefon."))
			self["adresa"].setText(u"")
			return
		deseneazaQr(self, "qr", baza.rstrip("/") + destination)
		self["stare"].setText(u"")
		self["adresa"].setText(adreseScrise(baza, numeLocal()) if destination == "/" else
			baza.rstrip("/") + destination)
