# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Access module name, from image's own backend."""
from Components.Renderer.Label import Label


class VtiEmuInfo(Label):
	def getVtiEmuInfo(self):
		from Components.Converter.HdsCommon import access_module_name
		self.text = access_module_name() or ""
		return self.text

	def changed(self, what):
		if what[0] == self.CHANGED_CLEAR:
			self.text = ""
		else:
			self.getVtiEmuInfo()
