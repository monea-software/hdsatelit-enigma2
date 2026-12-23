# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Boolean VPN contract of themes, calculated in the background by the image."""
from Components.Converter.Converter import Converter
from Components.Converter.Poll import Poll
from Components.Element import cached
from Components import HdsVpnSondaj


class HdsVpnStare(Poll, Converter):
	def __init__(self, argument):
		Converter.__init__(self, argument)
		Poll.__init__(self)
		self.fel = argument.strip().lower()
		self.poll_interval = 2000
		self.poll_enabled = False

	@cached
	def getBoolean(self):
		return HdsVpnSondaj.stare(self.fel)

	boolean = property(getBoolean)

	def doSuspend(self, suspended):
		self.poll_enabled = not suspended
		if not suspended:
			self.changed((self.CHANGED_ALL,))

	def destroy(self):
		self.poll_enabled = False
		Poll.destroy(self)
		Converter.destroy(self)
