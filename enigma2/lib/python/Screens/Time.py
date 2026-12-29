# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HD Satelit - Date, time and timezone
# 100% clean implementation based on upstream Dreambox.
#
# Settings and synchronization now reside in Components/HdsCeas.py and start with enigma2
# (mytest.py), not upon opening this screen. NTP actually works (ntpdate or ntpd from BusyBox, without stopping boot when there is
# no network), the transponder time adjusts the clock as long as the time is not confirmed (lib/dvb/dvbtime.cpp), and the time
# is saved periodically to fake-hwclock. "Manual" (which did nothing) has been removed; the default is "Internet, then
# transponder". Same settings and state in the web interface: /clock (HdsWebControl/ceas_web.py).

import time
import sys
from .Screen import Screen
from Components.ConfigList import ConfigListScreen
from Components.ActionMap import ActionMap
from Components.Sources.StaticText import StaticText
from Components.config import config, configfile, getConfigListEntry, ConfigSelection
from Components import HdsCeas
from Tools.HdsFormatOra import textOra

HdsCeas.initConfig()

# tm_wday: 0 = months. Day names have translations in all image languages; months do not, so the date is with digits, like in the
# web interface (/clock). %A and %B from strftime would come out in the system language (C), i.e., in English.
def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: names are translated upon use."""
	return text


_ZILE = (N_("Monday"), N_("Tuesday"), N_("Wednesday"), N_("Thursday"), N_("Friday"), N_("Saturday"), N_("Sunday"))


def textDataOra(t):
	""""Sunday, 27.12.2026, 03:22:10" from time.struct_time; without long line, date and time separated by comma."""
	return "%s, %s" % (_(_ZILE[t.tm_wday]), textOra("%d.%m.%Y, %H:%M:%S", t))


# Screen skin based on text size (config.osd.fontscale, skin.py scales the font, not the box): colored buttons widen
# and grow with the percentage (at 115 % "Sync now" would go to two lines and get cut off), and the receiver time row
# grows (letter tails were cut off). A text that fits at 100 % also fits when enlarged. Values in the list have
# secondfont set, so they also grow with the percentage: Regular 20, almost like the labels (22), as in the skin's settings
# lists (32 / 30); with Regular 16 (what C++ put without it) the values were much smaller than the labels.
SKIN_TIME = """
	<screen resolution="1920,1080" position="center,center" size="900,560" title="Data, ora și fusul orar">
		<widget name="config" position="30,30" size="840,270" scrollbarMode="showOnDemand" font="Regular;22" secondfont="Regular;20" itemHeight="38" />
		<widget source="current_time" render="Label" position="30,310" size="840,%(ora)d" font="Regular;22" halign="center" />
		<widget source="stare" render="Label" position="30,350" size="840,140" font="Regular;19" halign="left" valign="top" />
		<widget source="key_red" render="Label" position="30,500" size="%(lat)d,%(inalt)d" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget source="key_green" render="Label" position="%(x2)d,500" size="%(lat)d,%(inalt)d" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget source="key_yellow" render="Label" position="%(x3)d,500" size="%(lat)d,%(inalt)d" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#a08000" transparent="0" />
	</screen>
	"""


def skinTime(procent=None):
	"""Screen skin at the given text size (default is the chosen one); at 100 % (and below) the previous one."""
	if procent is None:
		try:
			import skin
			procent = int(skin.getFontScalePercent())
		except Exception:
			procent = 100
	k = max(100, int(procent))
	lat = 200 * k // 100
	return SKIN_TIME % {"ora": min(40, 32 * k // 100), "lat": lat, "inalt": 35 * k // 100, "x2": 30 + lat + 20,
		"x3": 30 + 2 * (lat + 20)}


class Time(Screen, ConfigListScreen):
	skin = skinTime(100)

	def __init__(self, session):
		self.skin = skinTime()
		Screen.__init__(self, session)
		self.setTitle(_("Data, ora și fusul orar"))

		self["key_red"] = StaticText(_("Cancel"))
		self["key_green"] = StaticText(_("Save"))
		self["key_yellow"] = StaticText(_("Sincronizează acum"))
		self["current_time"] = StaticText("")
		self["stare"] = StaticText("")
		self.mesaj = ""

		self.list = []
		ConfigListScreen.__init__(self, self.list, session=session)

		self["actions"] = ActionMap(["SetupActions", "ColorActions"],
		{
			"ok": self.keySave,
			"cancel": self.keyCancel,
			"green": self.keySave,
			"red": self.keyCancel,
			"yellow": self.syncNow
		}, -2)

		from enigma import eTimer
		self.ceas = eTimer()
		self.ceas.callback.append(self.updateCurrentTime)
		self.onClose.append(self.ceas.stop)

		self.createSetup()
		self.updateCurrentTime()
		self.ceas.start(1000, False)

	def createSetup(self):
		self.list = []
		if HdsCeas.fusSistem():
			self.list.append(getConfigListEntry(_("Fus orar"), ConfigSelection(choices=[HdsCeas.fusCurent()])))
		elif "timezone" in config.content.items:
			self.list.append(getConfigListEntry(_("Fus orar"), config.timezone.val))
			# Yes = timezone is found via internet at every boot; a timezone chosen here automatically switches it to No (Components/HdsFusTara.py)
			automat = config.timezone.content.items.get("automat")
			if automat is not None:
				self.list.append(getConfigListEntry(_("Fus orar după internet"), automat))
		self.list.append(getConfigListEntry(_("De unde se ia ora"), config.hds_time.sync_mode))
		self.list.append(getConfigListEntry(_("Ceas de 12 ore, cu AM/PM"), config.hds_time.ora_12))
		if config.hds_time.sync_mode.value in ("auto", "ntp"):
			self.list.append(getConfigListEntry(_("NTP server for my country"), config.hds_time.ntp_tara))
			self.list.append(getConfigListEntry(_("Server NTP"), config.hds_time.ntp_server))
		self["config"].list = self.list
		self["config"].setList(self.list)

	def updateCurrentTime(self):
		self["current_time"].setText(_("Ora receptorului: %s") % textDataOra(time.localtime()))
		try:
			s = HdsCeas.stare()
			randuri = [s["sursa_text"], s["ultima_text"]]
			randuri.append(HdsCeas.textFus())
			if s["in_curs"]:
				randuri.append(_("Se sincronizează acum prin Internet."))
		except Exception as e:
			print("[Time] starea ceasului: %r" % (e,))
			randuri = []
		if self.mesaj:
			randuri.append(self.mesaj)
		self["stare"].setText("\n".join(r for r in randuri if r))

	def _fusAlesPeLoc(self):
		"""user changed the timezone in the list: the "Timezone via internet" row switches immediately to No (visible before Save)"""
		if "timezone" not in config.content.items:
			return
		cur = self["config"].getCurrent()
		automat = config.timezone.content.items.get("automat")
		if cur is not None and cur[1] is config.timezone.val and automat is not None and automat.value:
			automat.value = False

	def keyLeft(self):
		ConfigListScreen.keyLeft(self)
		self._fusAlesPeLoc()
		self.createSetup()

	def keyRight(self):
		ConfigListScreen.keyRight(self)
		self._fusAlesPeLoc()
		self.createSetup()

	def syncNow(self):
		# server name is verified and passed to the NTP program as a single argument, without command
		# interpreter (Components/HdsCeas.py), outside the main thread, with a timeout
		for x in self["config"].list:
			x[1].save()
		configfile.save()
		pornit, self.mesaj = HdsCeas.sincronizeazaAcum()
		self.updateCurrentTime()

	def keySave(self):
		# timezone chosen by the user remains (config.timezone.automatic No); Yes set now starts finding via internet
		afla = False
		automat = config.timezone.content.items.get("automat") if "timezone" in config.content.items else None
		if automat is not None:
			afla = bool(automat.value) and automat.isChanged()
			if config.timezone.val.isChanged() and not afla:
				automat.value = False
		for x in self["config"].list:
			x[1].save()
		configfile.save()
		if afla:
			from Components import HdsFusTara
			HdsFusTara.porneste()
		if "timezone" in config.content.items:
			from Components.Timezones import timezones
			timezones.activateTimezone(config.timezone.val.index)
		self.close()

	def keyCancel(self):
		for x in self["config"].list:
			x[1].cancel()
		self.close()
