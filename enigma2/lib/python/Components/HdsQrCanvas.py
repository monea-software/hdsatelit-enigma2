# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Codul QR propriu pe canvas nativ, comun componentelor GUI si randatoarelor."""
from enigma import eCanvas, eRect, eSize, gRGB
from Components.GUIComponent import GUIComponent
from Components import HdsQr as Q


class _Canvas:
	def __init__(self, instance, fond):
		self.instance, self.fond = instance, fond

	def clear(self):
		self.instance.clear(gRGB(self.fond))

	def fill(self, x, y, latime, inaltime, culoare):
		self.instance.fillRect(eRect(x, y, latime, inaltime), gRGB(culoare))


class CodQrCanvas:
	GUI_WIDGET = eCanvas

	def _initQR(self, text=""):
		self._qr_text = text if isinstance(text, (str, bytes)) else str(text or "")
		self._qr_key = None
		self._qr_pas = 0
		self._qr_fond, self._qr_cerneala = 0xffffff, 0
		self._qr_margine = 4

	def setText(self, text):
		self._qr_text = text if isinstance(text, (str, bytes)) else str(text or "")
		self.deseneaza()

	def getText(self):
		return self._qr_text

	text = property(getText, setText)

	def postWidgetCreate(self, instance):
		self._qr_key = None
		self.deseneaza()

	def preWidgetRemove(self, instance):
		self._qr_key = None

	def deseneaza(self):
		instance = getattr(self, "instance", None)
		if instance is None:
			return
		if not self._qr_text or not self.visible or getattr(self, "suspended", False):
			instance.hide()
			return
		size = instance.size()
		w, h = size.width(), size.height()
		if not 0 < w <= 2048 or not 0 < h <= 2048 or w * h > 1024 * 1024 or len(self._qr_text) > 666:
			instance.hide()
			return
		cheie = self._qr_text, w, h, self._qr_fond, self._qr_cerneala, self._qr_margine
		if cheie != self._qr_key:
			self._qr_key, self._qr_pas = cheie, 0
			octeti = self._qr_text.encode("utf-8") if isinstance(self._qr_text, str) else self._qr_text
			versiune = Q.versiunea_pentru(len(octeti))
			if versiune is not None and min(w, h) >= 17 + 4 * versiune + 2 * self._qr_margine:
				instance.setSize(eSize(w, h))
				self._qr_pas = Q.deseneaza(_Canvas(instance, self._qr_fond), self._qr_text, w, h,
					self._qr_cerneala, self._qr_fond, self._qr_margine)
		instance.show() if self._qr_pas else instance.hide()

	def updateVisibility(self, instance):
		if instance is self.instance:
			self.deseneaza()

	def applySkin(self, desktop, parent):
		rest = []
		for nume, valoare in self.skinAttributes or ():
			if nume in ("foregroundColor", "backgroundColor"):
				from skin import parseColor
				culoare = parseColor(valoare).argb()
				if nume == "foregroundColor":
					self._qr_cerneala = culoare
				else:
					self._qr_fond = culoare
			elif nume == "margin":
				self._qr_margine = max(4, min(16, int(valoare)))
			else:
				rest.append((nume, valoare))
		self.skinAttributes = rest
		rez = GUIComponent.applySkin(self, desktop, parent)
		self.deseneaza()
		return rez

	def resize(self, *args):
		GUIComponent.resize(self, *args)
		self.deseneaza()

	def show(self):
		GUIComponent.show(self)
		if hasattr(self, "_qr_text"):
			self.deseneaza()
