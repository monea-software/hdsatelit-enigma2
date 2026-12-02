# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Componenta GUI cu text configurabil si cod QR generat de imagine."""
from Components.GUIComponent import GUIComponent
from Components.HdsQrCanvas import CodQrCanvas

__all__ = ("QRCode",)


class QRCode(CodQrCanvas, GUIComponent):
	def __init__(self, text=""):
		GUIComponent.__init__(self)
		self._initQR(text)
