# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Textul sursei ca QR real, cu codarea proprie a imaginii."""
from Components.Renderer.Renderer import Renderer
from Components.HdsQrCanvas import CodQrCanvas


class QRCode(CodQrCanvas, Renderer):
	def __init__(self):
		Renderer.__init__(self)
		self._initQR()

	def changed(self, what):
		self.setText("" if what[0] == self.CHANGED_CLEAR else getattr(self.source, "text", "") or "")

	def onShow(self):
		Renderer.onShow(self)
		self.deseneaza()

	def onHide(self):
		Renderer.onHide(self)
		if self.instance is not None:
			self.instance.hide()
