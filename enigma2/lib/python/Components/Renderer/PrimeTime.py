# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from Components.Renderer.Label import Label


class PrimeTime(Label):
	"""Actual title from guide at evening time; public name requested by theme."""
	def changed(self, what):
		from Components.HdsGhidTema import textSeara
		self.text = "" if what[0] == self.CHANGED_CLEAR else textSeara(self.source)
