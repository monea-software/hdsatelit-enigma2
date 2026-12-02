# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from enigma import eTimer
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Label import Label
from Components import HdsVpnNord as N


class HdsVpnNord(Screen):
	skin = '''<screen resolution="1920,1080" position="center,center" size="1100,640" title="NordVPN">
		<widget name="list" position="20,20" size="1060,480" font="Regular;24" itemHeight="36" scrollbarMode="showOnDemand" />
		<widget name="status" position="20,510" size="1060,70" font="Regular;22" />
		<widget name="help" position="20,590" size="1060,35" font="Regular;22" />
	</screen>'''

	def __init__(self, session):
		Screen.__init__(self, session)
		self.country = ""
		self.closed = False
		self["list"] = MenuList([])
		self["status"] = Label("")
		self["help"] = Label(_("OK: Choose   YELLOW: Account   BLUE: Refresh   EXIT: Back"))
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {"ok": self.choose,
			"cancel": self.back, "blue": self.refresh, "yellow": self.account, "up": self["list"].up, "down": self["list"].down,
			"left": self["list"].pageUp, "right": self["list"].pageDown}, -1)
		self.timer = eTimer()
		self.timer.callback.append(self.update)
		self.onClose.append(self.finish)
		self.onShown.append(self.opened)
		self.previous = None

	def opened(self):
		N.opened()
		self.update()
		self.timer.start(1000, False)

	def update(self):
		if self.closed:
			return
		s = N.state(self.country)
		rows = [(_("Refresh recommended servers on opening: %s") % (_("Yes") if s["automatic"] else _("No")), "automatic"),
			(_("Sort servers by load: %s") % (_("Yes") if s["load"] else _("No")), "load")]
		if self.country:
			rows += [("%s  (%s%%)" % (x["host"], x["load"]), x["host"]) for x in s["servers"]]
		else:
			rows += [(x["name"], x["code"]) for x in s["countries"]]
		if rows != self.previous:
			index = self["list"].getSelectedIndex()
			self["list"].setList(rows)
			self["list"].moveToIndex(min(index, max(0, len(rows) - 1)))
			self.previous = rows
		self["status"].setText(_("Refreshing in the background...") if s["busy"] else s["error"] or s["message"] or
			_("Choose a country, then a recommended server. Imported configuration files remain available."))

	def refresh(self):
		N.refresh(self.country)
		self.update()

	def account(self):
		from Screens.HdsVpnFurnizor import HdsVpnFurnizor
		self.session.open(HdsVpnFurnizor, "nordvpn")

	def choose(self):
		row = self["list"].getCurrent()
		if not row:
			return
		key = row[1]
		if key in ("automatic", "load"):
			s = N.settings()
			s[key] = not s[key]
			N.save(s["automatic"], s["load"])
			if s["automatic"]:
				N.opened()
		elif not self.country:
			self.country = key
			self.refresh()
		else:
			job = N.choose(self.country, key)
			self["status"].setText(_("Preparing the selected VPN profile...") if job else _("Wait for the current VPN operation to finish."))
		self.update()

	def back(self):
		if self.country:
			self.country = ""
			self.update()
		else:
			self.close()

	def finish(self):
		self.closed = True
		self.timer.stop()
		self.timer.callback.remove(self.update)
