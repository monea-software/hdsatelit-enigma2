# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Effective version of image engine, without reading another system's brand."""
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
