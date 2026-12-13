# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Semn pregatit o singura data pentru tastele cu doua gesturi."""
from Screens.Screen import Screen
from Components.Label import Label


class HdsSemnTasta(Screen):
	skin = '<screen position="center,40" size="280,56" flags="wfNoBorder" zPosition="20" backgroundColor="#202630"><widget name="tasta" position="8,4" size="264,48" font="Regular;28" halign="center" valign="center" foregroundColor="#ffffff" backgroundColor="#202630" /></screen>'


	def __init__(self, session):
		Screen.__init__(self, session)
		self["tasta"] = Label("")


	def semn(self, tasta):
		if tasta is None:
			self.hide()
		else:
			self["tasta"].setText(tasta.replace("number_", "").upper())
			self.show()
