# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Acul ceasului 0..59, desenat de imagine pe canvasul nativ."""
import math
from enigma import eCanvas, eRect, eSize, gRGB
from Components.Renderer.Renderer import Renderer


class EGclock(Renderer):
	GUI_WIDGET = eCanvas

	def __init__(self):
		Renderer.__init__(self)
		self._valoare = 0
		self._activ = True
		self._grosime = 2
		self._lungime = None
		self._culoare = gRGB(0xffffff)
		self._fond = gRGB(0xff000000)
		self._ultima = None

	def setValue(self, value):
		try:
			self._valoare = int(value) % 60
		except (TypeError, ValueError, OverflowError):
			self._valoare = 0
		self._activ = True
		self._deseneaza()

	def getValue(self):
		return self._valoare

	value = property(getValue, setValue)

	def applySkin(self, desktop, parent):
		import skin
		atribute = []
		for a, v in self.skinAttributes or ():
			if a in ("foregroundColor", "fColor", "backgroundColor", "bColor"):
				try:
					culoare = skin.parseColor(v)
					setattr(self, "_fond" if a in ("backgroundColor", "bColor") else "_culoare", culoare)
				except (ValueError, TypeError):
					pass
			elif a in ("linewidth", "linesize"):
				try:
					n = int(v)
					if a == "linewidth":
						self._grosime = max(1, min(16, n))
					elif 0 < n <= 2048:
						self._lungime = n
				except (ValueError, TypeError):
					pass
			else:
				atribute.append((a, v))
		self.skinAttributes = atribute
		rezultat = Renderer.applySkin(self, desktop, parent)
		self._ultima = None
		self._deseneaza()
		return rezultat

	def postWidgetCreate(self, instance):
		self._ultima = None
		self._deseneaza()

	def preWidgetRemove(self, instance):
		self._ultima = None

	def changed(self, what):
		if what[0] == self.CHANGED_CLEAR:
			self._activ = False
			self._ultima = None
			if self.instance is not None:
				self.instance.clear(self._fond)
				self.instance.hide()
		else:
			self.setValue(getattr(self.source, "value", 0))

	def _deseneaza(self):
		if self.instance is None or not self._activ:
			return
		marime = self.instance.size()
		w, h = marime.width(), marime.height()
		if w <= 0 or h <= 0 or w > 2048 or h > 2048 or w * h > 1024 * 1024:
			return
		cheie = self._valoare, w, h, self._grosime, self._lungime
		if cheie == self._ultima:
			return
		self._ultima = cheie
		self.instance.setSize(eSize(w, h))
		self.instance.clear(self._fond)
		cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
		raza = max(0, min(cx, cy) - self._grosime)
		if self._lungime is not None:
			raza = min(raza, self._lungime)
		unghi = self._valoare * math.pi / 30
		x, y = cx + raza * math.sin(unghi), cy - raza * math.cos(unghi)
		try:
			self.instance.drawLine(cx, cy, x, y, float(self._grosime), self._culoare)
		except AttributeError:
			# Canvasul mai vechi: aceeasi dreapta, in cel mult 2049 de puncte.
			pasi = max(1, math.ceil(max(abs(x - cx), abs(y - cy))))
			for i in range(pasi + 1):
				px, py = round(cx + (x - cx) * i / pasi), round(cy + (y - cy) * i / pasi)
				self.instance.fillRect(eRect(px, py, self._grosime, self._grosime), self._culoare)
		self.instance.show()
