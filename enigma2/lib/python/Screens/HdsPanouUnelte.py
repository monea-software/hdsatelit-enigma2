# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""A paged tools panel using the same entries and callbacks as the blue menu."""
from enigma import getDesktop
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label


def geometrie(latime, inaltime):
	f = min(latime / 1920.0, inaltime / 1080.0)
	return [(int((90 + c * 580) * f), int((180 + r * 220) * f), int(550 * f), int(190 * f))
		for r in range(3) for c in range(3)]


def pagina(index, total):
	return max(0, min(index, max(0, total - 1))) // 9


class HdsPanouUnelte(Screen):
	def __init__(self, session, lista):
		size = getDesktop(0).size()
		f = min(size.width() / 1920.0, size.height() / 1080.0)
		widgets = ['<widget name="titlu" position="%d,%d" size="%d,%d" font="Regular;%d" />' %
			(int(90*f), int(55*f), int(1700*f), int(70*f), int(42*f))]
		for n, (x, y, w, h) in enumerate(geometrie(size.width(), size.height())):
			widgets.append('<widget name="card%d" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" backgroundColor="#002a3448" />' % (n, x, y, w, h, int(30*f)))
		widgets.append('<widget name="taste" position="%d,%d" size="%d,%d" font="Regular;%d" />' %
			(int(90*f), int(900*f), int(1700*f), int(80*f), int(26*f)))
		self.skin = '<screen name="HdsPanouUnelte" position="0,0" size="%d,%d" flags="wfNoBorder" backgroundColor="#00101828">%s</screen>' % (size.width(), size.height(), ''.join(widgets))
		Screen.__init__(self, session)
		self.setTitle(_("Tools panel"))
		self.lista = list(lista)
		self.index = 0
		self["titlu"] = Label(_("Tools panel"))
		self["taste"] = Label(_("Arrows: choose    OK: open    EXIT: back"))
		for n in range(9):
			self["card%d" % n] = Label("")
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"cancel": lambda: self.close(None), "ok": self.alege,
			"left": lambda: self.muta(-1), "right": lambda: self.muta(1),
			"up": lambda: self.muta(-3), "down": lambda: self.muta(3)}, -1)
		self.onLayoutFinish.append(self.arata)

	def muta(self, pas):
		if self.lista:
			self.index = max(0, min(len(self.lista) - 1, self.index + pas))
			self.arata()

	def arata(self):
		inceput = pagina(self.index, len(self.lista)) * 9
		for n in range(9):
			i = inceput + n
			card = self["card%d" % n]
			if i >= len(self.lista):
				card.hide()
				continue
			card.show()
			card.setText(("> " if i == self.index else "") + str(self.lista[i][0]))
			if card.instance:
				from enigma import gRGB
				card.instance.setBackgroundColor(gRGB(0x374ea1 if i == self.index else 0x2a3448))
		self["titlu"].setText(_("Tools panel") + "  %d / %d" % (pagina(self.index, len(self.lista)) + 1, max(1, (len(self.lista) + 8) // 9)))

	def alege(self):
		if self.lista:
			self.close(self.lista[self.index])
