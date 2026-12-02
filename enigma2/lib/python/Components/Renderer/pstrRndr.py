# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Afisul furnizat de convertor, independent pentru fiecare emisiune si fereastra."""
import os
from Components.Renderer.Renderer import Renderer
from enigma import ePixmap
from Tools.LoadPixmap import LoadPixmap


class pstrRndr(Renderer):
	GUI_WIDGET = ePixmap

	def __init__(self):
		Renderer.__init__(self)
		self._semn = None

	def postWidgetCreate(self, instance):
		instance.setScale(1)
		instance.hide()
		self.changed((self.CHANGED_DEFAULT,))

	def onShow(self):
		Renderer.onShow(self)
		self.changed((self.CHANGED_DEFAULT,))

	def onHide(self):
		Renderer.onHide(self)
		if self.instance is not None:
			self.instance.hide()
		self._semn = None

	def changed(self, what):
		if self.instance is None:
			return
		cale = getattr(self.source, "text", "") if what[0] != self.CHANGED_CLEAR and not self.suspended else ""
		try:
			stat = os.stat(cale) if isinstance(cale, str) and cale else None
			semn = (cale, stat.st_mtime_ns, stat.st_size) if stat is not None else None
		except (ValueError, OSError):
			semn = None
		if semn is None:
			self._semn = None
			self.instance.hide()
			return
		if semn != self._semn:
			poza = LoadPixmap(cale, cached=False)
			if poza is None:
				self._semn = None
				self.instance.hide()
				return
			self.instance.setPixmap(poza)
			self._semn = semn
		self.instance.show()

	def preWidgetRemove(self, instance):
		self._semn = None
