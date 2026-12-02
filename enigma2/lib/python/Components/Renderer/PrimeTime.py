# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from Components.Renderer.Label import Label


class PrimeTime(Label):
	"""Titlul real din ghid la ora de seara; numele public cerut de tema."""
	def changed(self, what):
		from Components.HdsGhidTema import textSeara
		self.text = "" if what[0] == self.CHANGED_CLEAR else textSeara(self.source)
