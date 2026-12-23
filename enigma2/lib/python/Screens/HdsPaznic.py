# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPaznic.py: "Receiver Guard" screen. Menu > System & Devices.
#
# Shows the guard status (hds-watchdog.py) and its two settings from Components/HdsPaznic.py:
#   - "Restart interface when it stops responding" (config.hds_paznic.interface, default Yes);
#   - "Wait before restart" (config.hds_paznic.wait, 1, 2 or 5 minutes, default 2);
#   - "Free decoder memory in standby" (config.hds_paznic.repornire_noapte, default Yes; restart unseen
#     in standby from Components/HdsMemorieDriver.py);
#   - "Force restart when shutdown hangs" (config.hds_paznic.repornire_fortata, default Yes; AVH0112A: if
#     receiver shutdown or restart doesn't finish in 2 minutes, /etc/init.d/hds-oprire-paza restarts or forces
# it off). Board guard (60 s) and shutdown on kernel block always remain on. During a scan, track
# reading or antenna rotation, the guard waits ("busy" sign). Same
# settings and status in web interface: /watchdog (HdsWebControl/paznic_web.py).

import time

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.Sources.StaticText import StaticText
from Components.config import config, configfile, getConfigListEntry
from Components import HdsPaznic as P
from Components import HdsMemorieDriver as M

P.initConfig()
M.initConfig()

# how many characters of a log row are shown (current ones have up to ~130: date, time, message, report path)
RAND_JURNAL_MAXIM = 240


def textEcran(s, randuri_jurnal):
	"""Text below settings: picture and movie memory (when missing), status, decoder memory, last crash from
	an external plugin (PZI0612A), what it's waiting for, last restart and last log rows. Information only."""
	randuri = [s.get("avertisment", ""), s.get("text", ""), (s.get("memorie_driver") or {}).get("text", ""),
		s.get("plugin_tinut", "")]
	if s.get("reporniri"):
		randuri.append(_("Reporniri ale interfeței de la pornirea receptorului: %d.") % s["reporniri"])
	if s.get("ultima_actiune_ora"):
		randuri.append(_("Ultima: %s.") % time.strftime("%d.%m %H:%M", time.localtime(s["ultima_actiune_ora"])))
	if randuri_jurnal:
		randuri.append(_("Jurnalul paznicului:"))
		# whole rows (a long row wraps to the next); only very long ones stop
		randuri.extend(r[:RAND_JURNAL_MAXIM] for r in randuri_jurnal)
	return "\n".join(r for r in randuri if r)


class HdsPaznic(Screen, ConfigListScreen):
	skin = """
	<screen name="HdsPaznic" resolution="1920,1080" position="center,center" size="1100,640" title="Paznicul receptorului">
		<widget name="config" position="30,25" size="1040,130" scrollbarMode="showOnDemand" font="Regular;22" secondfont="Regular;20" itemHeight="40" />
		<widget source="descriere" render="Label" position="30,165" size="1040,60" font="Regular;18" halign="left" valign="top" />
		<widget source="stare" render="Label" position="30,235" size="1040,340" font="Regular;18" halign="left" valign="top" />
		<widget source="key_red" render="Label" position="30,590" size="220,35" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget source="key_green" render="Label" position="270,590" size="220,35" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Paznicul receptorului"))
		self["key_red"] = StaticText(_("Cancel"))
		self["key_green"] = StaticText(_("Save"))
		self["descriere"] = StaticText(_("Paznicul repornește interfața numai când nu mai dă semn de viață și nici "
			"interfața web nu răspunde. În timpul unei scanări, al citirii pistelor sau al unei rotiri de antenă "
			"așteaptă. Paznicul plăcii rămâne mereu pornit."))
		self["stare"] = StaticText("")
		self.list = []
		ConfigListScreen.__init__(self, self.list, session=session)
		self["actions"] = ActionMap(["SetupActions", "ColorActions"], {
			"ok": self.keySave,
			"green": self.keySave,
			"cancel": self.keyCancel,
			"red": self.keyCancel,
		}, -2)
		from enigma import eTimer
		self.ceas = eTimer()
		self.ceas.callback.append(self.actualizeaza)
		self.onClose.append(self.ceas.stop)
		self.creeaza()
		self.actualizeaza()
		self.ceas.start(3000, False)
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
		self.list = [getConfigListEntry(_("Repornește interfața când nu mai răspunde"), config.hds_paznic.interfata)]
		if config.hds_paznic.interfata.value:
			self.list.append(getConfigListEntry(_("Așteaptă înainte de repornire"), config.hds_paznic.asteptare))
		self.list.append(getConfigListEntry(_("Eliberează memoria decodorului în standby"),
			config.hds_paznic.repornire_noapte))
		self.list.append(getConfigListEntry(_("Repornește forțat când oprirea se agață"),
			config.hds_paznic.repornire_fortata))
		self["config"].list = self.list
		self["config"].setList(self.list)

	def keyLeft(self):
		ConfigListScreen.keyLeft(self)
		self.creeaza()

	def keyRight(self):
		ConfigListScreen.keyRight(self)
		self.creeaza()

	def actualizeaza(self):
		try:
			self["stare"].setText(textEcran(P.stare(), P.ultimeleRanduriJurnal(randuri=6)))
		except Exception as e:
			print("[HdsPaznic] starea: %r" % (e,))

	def keySave(self):
		# all, even when the wait row is hidden; the guard reads them from settings, so disk saving matters
		config.hds_paznic.repornire_fortata.save()
		config.hds_paznic.repornire_noapte.save()
		config.hds_paznic.interfata.save()
		config.hds_paznic.asteptare.save()
		configfile.save()
		self.close()

	def keyCancel(self):
		config.hds_paznic.interfata.cancel()
		config.hds_paznic.asteptare.cancel()
		config.hds_paznic.repornire_noapte.cancel()
		config.hds_paznic.repornire_fortata.cancel()
		self.close()
