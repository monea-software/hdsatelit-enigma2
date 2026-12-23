# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTransmisie.py: "Network streaming" screen. Menu > Settings > Network & Connections (menu.xml: "Network &
# Internet").
#
# Channel streaming to browser (/tv web page, Components/HdsTransmisie.py): who is watching, which channel,
# since when, how much was sent; RED stops all streams. Settings: streaming allowed (default Yes), allowed
# in standby (default Yes, from 0.7.0), max streams at once (1 or 2, default 1), stop when no one is watching (10 s,
# 20 s, 1 minute; default 1 minute). Below: how many new channels can be opened until receiver reboot (video
# driver memory) and last finished streams, with reason. Same settings, same list and same button in the
# web interface: /tv (HdsWebControl/tv_web.py).
#
# YELLOW: household devices with fixed addresses (channel list and TV guide, HdsWebControl/aparate_web.py): name, channels,
# last used; selecting one asks if it should be revoked ("No" selected). Revoking also stops its current stream. Devices
# are added from the web interface (/tv page), where addresses are provided.

import time

from .Screen import Screen
from .ChoiceBox import ChoiceBox
from .MessageBox import MessageBox
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.Sources.StaticText import StaticText
from Components.config import config, configfile, getConfigListEntry
from Components import HdsTransmisie as T

T.initConfig()


def textOcteti(n):
	if n >= 1024 * 1024 * 1024:
		return "%.1f GB" % (n / 1073741824.0)
	if n >= 1024 * 1024:
		return "%d MB" % (n // 1048576)
	return "%d KB" % (n // 1024)


def textDurata(s):
	s = int(max(0, s))
	if s >= 3600:
		return _("%d h %d min") % (s // 3600, (s % 3600) // 60)
	if s >= 60:
		return _("%d min") % (s // 60)
	return _("%d s") % s


def textAdresa():
	"""Browser page address (http://<ip>/tv), or a text without address if unknown."""
	try:
		from Plugins.Extensions.HdsWebControl.plugin import adresaWeb
		a = adresaWeb()
	except Exception:
		a = None
	if a:
		return _("Din browser: %s/tv") % a
	return _("Din browser: pagina TV în browser a interfeței web (/tv).")


def _magazinAparate():
	"""External player keys (HdsWebControl/acces_extern.py: imports nothing from enigma2)."""
	from Plugins.Extensions.HdsWebControl import acces_extern
	return acces_extern.magazin()


def textData(t):
	return time.strftime("%d.%m.%Y %H:%M", time.localtime(t)) if t else ""


def textAparat(a):
	"""A row from the device list: name, channels and last use."""
	if a.get("folosit"):
		return _("%s (canale: %s; folosit ultima dată %s)") % (a.get("nume", ""), a.get("sursa") or "?",
			textData(a["folosit"]))
	return _("%s (canale: %s; încă nefolosit)") % (a.get("nume", ""), a.get("sursa") or "?")


def textEcran(st, adresa_text, aparate=0):
	"""Text under settings: transmissions, memory and last finished transmissions."""
	randuri = [adresa_text]
	if aparate:
		randuri.append(_("Aparate din casă cu adrese fixe: %d. Tasta galbenă: lista și revocarea.") % aparate)
	sesiuni = st.get("sesiuni") or []
	if sesiuni:
		randuri.append(_("Transmisii acum:"))
		for s in sesiuni:
			cine = s.get("browser") or s.get("adresa") or "?"
			if s.get("adresa") and s.get("adresa") != cine:
				cine = "%s (%s)" % (cine, s["adresa"])
			fara = "" if s.get("cu_spectator") else _(", fără spectator acum")
			randuri.append(_("  %s, spre %s, de %s, %s%s") % (s.get("nume", ""), cine, textDurata(s.get("secunde", 0)),
				textOcteti(s.get("octeti", 0)), fara))
	else:
		randuri.append(_("Nicio transmisie acum."))
	m = st.get("memorie")
	if m and m.get("ramase") is not None:
		if m["ramase"] > 0:
			randuri.append(_("Porniri noi în browser care se mai pot face până la repornirea receptorului: %d.") % m["ramase"])
		else:
			randuri.append(_("Memoria driverului video e pe sfârșite: transmisiile noi pornesc după repornirea receptorului."))
	jurnal = st.get("jurnal") or []
	if jurnal:
		randuri.append(_("Ultimele transmisii:"))
		for j in jurnal[:4]:
			randuri.append("  %s  %s, %s: %s" % (time.strftime("%H:%M", time.localtime(j.get("ora", 0))), j.get("canal", ""),
				textDurata(j.get("secunde", 0)), j.get("motiv", "")))
	return "\n".join(r for r in randuri if r)


class HdsTransmisie(Screen, ConfigListScreen):
	skin = """
	<screen name="HdsTransmisie" resolution="1920,1080" position="center,center" size="1100,660" title="Transmisie în rețea">
		<widget name="config" position="30,25" size="1040,170" scrollbarMode="showOnDemand" font="Regular;22" secondfont="Regular;16" itemHeight="40" />
		<widget source="descriere" render="Label" position="30,205" size="1040,80" font="Regular;18" halign="left" valign="top" />
		<widget source="stare" render="Label" position="30,290" size="1040,305" font="Regular;18" halign="left" valign="top" />
		<widget source="key_red" render="Label" position="30,610" size="260,35" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget source="key_green" render="Label" position="310,610" size="220,35" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget source="key_yellow" render="Label" position="550,610" size="260,35" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#a08500" transparent="0" />
	</screen>
	"""

	def __init__(self, session, manager=None):
		Screen.__init__(self, session)
		self.manager = manager or T.manager()
		self.setTitle(_("Transmisie în rețea"))
		self["key_red"] = StaticText(_("Oprește transmisiile"))
		self["key_green"] = StaticText(_("Save"))
		self["key_yellow"] = StaticText(_("Aparate din casă"))
		self["descriere"] = StaticText(_("Canalele se pot vedea într-un browser din rețeaua de acasă, fără recodare: "
			"merg cele cu imagine H.264 sau MPEG-2 (și HEVC, unde browserul îl redă). Televizorul și înregistrările au "
			"prioritate: "
			"o transmisie se oprește singură când au nevoie de tunerul ei."))
		self["stare"] = StaticText("")
		self.adresa = textAdresa()
		self.list = []
		ConfigListScreen.__init__(self, self.list, session=session)
		# left / right still here: map with SetupActions has priority over the list's, and an action missing from it
		# leaves "unknown action SetupActions/left" in the log
		self["actions"] = ActionMap(["SetupActions", "ColorActions"], {
			"ok": self.keySave,
			"green": self.keySave,
			"cancel": self.keyCancel,
			"yellow": self.aparate,
			"left": self.keyLeft,
			"right": self.keyRight,
		}, -2)
		# RED = "Stop transmissions", as per label. In data/keymap.xml SetupActions it returns KEY_RED -> "cancel" (in
		# all settings screens RED closes without saving), and eActionMap takes the links by priority, then in
		# context order: in the map above RED would be "cancel" (the screen closed, transmission continued; test from
		# 14.10). The map of RED therefore has priority before it; keymap.xml remains unchanged.
		self["actiuni_rosu"] = ActionMap(["ColorActions"], {
			"red": self.opresteToate,
		}, -3)
		from enigma import eTimer
		self.ceas = eTimer()
		self.ceas.callback.append(self.actualizeaza)
		self.onClose.append(self.ceas.stop)
		self.creeaza()
		self.actualizeaza()
		self.ceas.start(2000, False)
		getattr(self, "onLayoutFinish", []).append(self._textMarit)

	def _eticheta(self, nume):
		sursa = self.get(nume)
		for r in getattr(self, "renderer", ()):
			if getattr(r, "source", None) is sursa and getattr(r, "instance", None) is not None:
				return r.instance
		return None

	def _textMarit(self):
		"""Enlarged text (Text size over 100 %, Components/HdsMarireText): description below the list grows as the text
		requires, and the status below it moves down and shortens (its bottom edge remains above the keys); from 120
		% the last row of the description was lost. At 100 % nothing changes."""
		try:
			from Components import HdsMarireText as MT
			if not MT.marit():
				return
			a = MT.Asezare(self)
			desc, stare = self._eticheta("descriere"), self._eticheta("stare")
			sk = a.dinSkin(stare) if stare is not None else None
			if desc is None or sk is None:
				return
			a.creste(desc, MT.inaltimeText(desc), sk[1] + sk[3], maxim=sk[3] // 2)
		except Exception as e:
			print("[%s] textul marit: %s" % (self.__class__.__name__, e))

	def creeaza(self):
		c = config.hds_transmisie
		self.list = [getConfigListEntry(_("Permite transmisia în browser"), c.permis)]
		if c.permis.value:
			self.list.extend([
				getConfigListEntry(_("Permite transmisia în standby"), c.standby),
				getConfigListEntry(_("Cel mult transmisii odată"), c.sesiuni_max),
				getConfigListEntry(_("Oprire când nu se mai uită nimeni, după"), c.asteptare),
			])
		self["config"].list = self.list
		self["config"].setList(self.list)

	def keyLeft(self):
		ConfigListScreen.keyLeft(self)
		self.creeaza()

	def keyRight(self):
		ConfigListScreen.keyRight(self)
		self.creeaza()

	def numarAparate(self):
		try:
			return len(_magazinAparate().aparate())
		except Exception as e:
			print("[HdsTransmisie] aparatele: %r" % (e,))
			return 0

	def actualizeaza(self):
		try:
			self["stare"].setText(textEcran(self.manager.stare(), self.adresa, self.numarAparate()))
		except Exception as e:
			print("[HdsTransmisie] starea: %r" % (e,))
		# a setting changed from the web page (same config elements) is also visible here; rows hidden or shown
		# by "Allow" are rebuilt only when changed
		try:
			if (len(self.list) > 1) != bool(config.hds_transmisie.permis.value):
				self.creeaza()
			else:
				for e in self.list:
					self["config"].invalidate(e)
		except Exception as e:
			print("[HdsTransmisie] lista: %r" % (e,))

	def opresteToate(self):
		n = self.manager.opresteToate(_("Transmisia a fost oprită de pe televizor."))
		if n:
			self.actualizeaza()

	def aparate(self):
		"""YELLOW: list of devices in the house; a chosen one is revoked after confirmation."""
		try:
			lista = _magazinAparate().aparate()
		except Exception as e:
			print("[HdsTransmisie] aparatele: %r" % (e,))
			lista = []
		if not lista:
			self.session.open(MessageBox, _("Niciun aparat din casă nu are adrese fixe. Le adaugi din interfața web, în pagina TV în browser."), MessageBox.TYPE_INFO)
			return
		self.session.openWithCallback(self._aparatAles, ChoiceBox, title=_("Aparate din casă"),
			list=[(textAparat(a), a) for a in lista])

	def _aparatAles(self, ales):
		if not ales:
			return
		a = ales[1]
		self.session.openWithCallback(lambda da: self._revoca(a, da), MessageBox,
			_("Revoci aparatul %s? Nu mai primește canalele și ghidul TV, iar adresele lui nu mai merg niciodată. Dacă îl vrei din nou, îl adaugi din nou.") % a.get("nume", ""),
			MessageBox.TYPE_YESNO, default=False)

	def _revoca(self, a, da):
		if not da:
			return
		motiv = _("Aparatul a fost revocat. Adresele lui nu mai merg.")
		try:
			revocat = _magazinAparate().revoca(a.get("id"))
		except Exception as e:
			print("[HdsTransmisie] revocarea: %r" % (e,))
			revocat = False
		if revocat:
			ses = self.manager.sesiunePentru("x:%s" % a.get("id"))
			if ses is not None:
				self.manager.opreste(ses.id, motiv)
			self.session.open(MessageBox, motiv, MessageBox.TYPE_INFO, timeout=5)
		self.actualizeaza()

	def _elemente(self):
		c = config.hds_transmisie
		return (c.permis, c.standby, c.sesiuni_max, c.asteptare)

	def keySave(self):
		for e in self._elemente():
			e.save()
		configfile.save()
		self.close()

	def keyCancel(self):
		for e in self._elemente():
			e.cancel()
		self.close()
