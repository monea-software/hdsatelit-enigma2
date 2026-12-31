# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
from .Screen import Screen
from Components.Label import Label
from enigma import eTimer, getDesktop


class HdsIptvIncarcare(Screen):
	"""Eight dots in the bottom right corner of the information bar."""

	def __init__(self, session):
		size = getDesktop(0).size()
		w, h = size.width(), size.height()
		d = max(24, h * 42 // 1080)
		# Scale the corner inset with the desktop.
		widgets = []
		for i, (x, y) in enumerate(((50, 16), (74, 26), (84, 50), (74, 74),
				(50, 84), (26, 74), (16, 50), (26, 26))):
			widgets.append('<widget name="p%d" position="%d,%d" size="%d,%d" font="Regular;%d" '
				'halign="center" valign="center" transparent="1" foregroundColor="#005ee9ba" />' %
				(i, d*x//100-d//6, d*y//100-d//6, d//3, d//3, d//3))
		self.skin = ('<screen position="%d,%d" size="%d,%d" backgroundColor="#30141a30" '
			'flags="wfNoBorder" zPosition="8">%s</screen>') % (w-w//20-d, h-h//16-d, d, d, "".join(widgets))
		# RBX2212A: the HDSatelit skin still has the window of before 0.8.2 under the class name (text, microphone, bar): it won over the
		# drawing above and an empty box stood on the screen while a channel loaded. No skin has this name.
		Screen.__init__(self, session)
		self.skinName = "HdsIptvIncarcarePuncte"
		self.puncte = [Label("•") for i in range(8)]
		for i, punct in enumerate(self.puncte):
			self["p%d" % i] = punct
		self.vizibil = False
		self.pas = 0
		self.ceas = eTimer()
		self.ceas.callback.append(self._roteste)
		self.onClose.append(self.ceas.stop)

	def _roteste(self):
		self.pas = (self.pas + 1) % 8
		for i, punct in enumerate(self.puncte):
			punct.setText("•" if (self.pas-i) % 8 < 5 else "")

	def arata(self, text=None, procent=None, mic=None):
		if not self.vizibil:
			self.vizibil = True
			self.show()
			self._roteste()
			self.ceas.start(110, False)

	def ascunde(self):
		if self.vizibil:
			self.vizibil = False
			self.ceas.stop()
			self.hide()
