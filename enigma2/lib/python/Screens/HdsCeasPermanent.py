# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Optional clock while watching TV; no input map and no work while disabled."""

import time
from Tools.HdsFormatOra import ora12, textOra

from enigma import eTimer, getDesktop
from Components.Label import Label
from Components.config import config
from Screens.Screen import Screen


class HdsCeasPermanent(Screen):

	def __init__(self, session):
		size = getDesktop(0).size()
		width, height = size.width(), size.height()
		w, h = max(80, width * (220 if ora12() else 136) // 1920), max(28, height * 52 // 1080)
		x, y = width - w - width * 48 // 1920, height * 36 // 1080
		font = max(16, height * 32 // 1080)
		self.skin = ('<screen position="%d,%d" size="%d,%d" flags="wfNoBorder" '
			'backgroundColor="#ff000000" zPosition="5">'
			'<widget name="ceas" position="0,0" size="%d,%d" font="Regular;%d" '
			'halign="center" valign="center" foregroundColor="#ffffff" '
			'backgroundColor="#70000000" transparent="0" /></screen>') % (x, y, w, h, w, h, font)
		Screen.__init__(self, session)
		self["ceas"] = Label()


class LegaturaCeas(object):

	def __init__(self, bara):
		self.bara = bara
		self.ecran = None
		self.ceas = eTimer()
		self.ceas.callback.append(self.actualizeaza)
		self.optiune = config.usage.hds_ceas_permanent
		bara.onShown.append(self.actualizeaza)
		bara.onExecEnd.append(self.ascunde)
		bara.onClose.append(self.inchide)
		self.optiune.addNotifier(self.actualizeaza)

	def ascunde(self):
		self.ceas.stop()
		if self.ecran is not None:
			self.ecran.hide()

	def actualizeaza(self, element=None):
		self.ascunde()
		b = self.bara
		if b is None or not self.optiune.value or not b.execing or b.session.current_dialog is not b:
			return
		try:
			if self.ecran is None:
				self.ecran = b.session.instantiateDialog(HdsCeasPermanent)
			now = time.time()
			self.ecran["ceas"].setText(textOra("%H:%M", time.localtime(now)))
			self.ecran.show()
			self.ceas.start(max(1, int((60 - now % 60) * 1000)), True)
		except Exception as error:
			self.ascunde()
			print("[HdsCeasPermanent] display: %s" % error)

	def inchide(self):
		if self.bara is None:
			return
		self.ascunde()
		self.optiune.removeNotifier(self.actualizeaza)
		if self.ecran is not None:
			self.bara.session.deleteDialog(self.ecran)
			self.ecran = None
		self.ceas.callback.remove(self.actualizeaza)
		self.bara = None
