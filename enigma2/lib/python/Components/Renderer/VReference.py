# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""The source's actual channel reference, displayed as text."""
from Components.Renderer.Label import Label
from Components.HdsGhidTema import referinta


class VReference(Label):
	def changed(self, what):
		self.text = "" if what[0] == self.CHANGED_CLEAR else referinta(self.source)
