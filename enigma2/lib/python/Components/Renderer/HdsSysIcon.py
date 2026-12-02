# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""A fixed system icon, visible only while its measured value is available."""
from Components.Renderer.Renderer import Renderer
from enigma import ePixmap


class HdsSysIcon(Renderer):
	GUI_WIDGET = ePixmap

	def __init__(self):
		Renderer.__init__(self)
		self._picture = None

	def applySkin(self, desktop, parent):
		from Tools.Directories import resolveFilename, SCOPE_SKIN
		from Tools.LoadPixmap import LoadPixmap
		attributes = []
		for name, value in self.skinAttributes:
			if name == "hdsIcon":
				if value in ("cpu", "mem", "temp"):
					self._picture = LoadPixmap(resolveFilename(SCOPE_SKIN, "HDSatelit/icons/sys-%s.png" % value), cached=True)
			else:
				attributes.append((name, value))
		self.skinAttributes = attributes
		result = Renderer.applySkin(self, desktop, parent)
		if self.instance:
			self.instance.setPixmap(self._picture)
		self.changed((self.CHANGED_DEFAULT,))
		return result

	def changed(self, what):
		if self.instance:
			if what[0] != self.CHANGED_CLEAR and self._picture and self.source and self.source.text:
				self.instance.show()
			else:
				self.instance.hide()

	def onShow(self):
		Renderer.onShow(self)
		self.changed((self.CHANGED_DEFAULT,))
