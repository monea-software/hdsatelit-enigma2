# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Versiunea efectiva a motorului imaginii, fara citirea marcii altui sistem."""
from Components.Renderer.Label import Label


class VtiImageVersion(Label):
	def imageVersion(self):
		from enigma import getEnigmaVersionString
		self.text = str(getEnigmaVersionString() or "")
		return self.text

	def changed(self, what):
		if what[0] == self.CHANGED_CLEAR:
			self.text = ""
		else:
			self.imageVersion()
