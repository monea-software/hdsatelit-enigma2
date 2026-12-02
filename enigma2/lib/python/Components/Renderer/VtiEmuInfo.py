# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Numele modulului de acces, din backendul propriu al imaginii."""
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
