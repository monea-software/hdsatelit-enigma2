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



def coordonateCeas(width, height, w, h, x, y):
	mx, my = width * 48 // 1920, height * 36 // 1080
	sx, sy = max(0, width - w - 2 * mx), max(0, height - h - 2 * my)
	return (mx + sx * max(0, min(10000, int(x))) // 10000,
		my + sy * max(0, min(10000, int(y))) // 10000)

class HdsCeasPermanent(Screen):

	def __init__(self, session):
		size = getDesktop(0).size()
		width, height = size.width(), size.height()
		w, h = max(80, width * (220 if ora12() else 136) // 1920), max(28, height * 52 // 1080)
		self._geo = (width, height, w, h)
		x, y = coordonateCeas(width, height, w, h,
			getattr(getattr(config.usage, "hds_ceas_x", None), "value", 10000),
			getattr(getattr(config.usage, "hds_ceas_y", None), "value", 0))
		font = max(16, height * 32 // 1080)
		self.skin = ('<screen position="%d,%d" size="%d,%d" flags="wfNoBorder" '
			'backgroundColor="#ff000000" zPosition="5">'
			'<widget name="ceas" position="0,0" size="%d,%d" font="Regular;%d" '
			'halign="center" valign="center" foregroundColor="#ffffff" '
			'backgroundColor="#70000000" transparent="0" /></screen>') % (x, y, w, h, w, h, font)
		Screen.__init__(self, session)
		self["ceas"] = Label()
		self.onLayoutFinish.append(self.aplicaPozitie)

	def aplicaPozitie(self, x=None, y=None):
		if x is None:
			x = getattr(getattr(config.usage, "hds_ceas_x", None), "value", 10000)
		if y is None:
			y = getattr(getattr(config.usage, "hds_ceas_y", None), "value", 0)
		if self.instance is not None:
			px, py = coordonateCeas(*self._geo, x, y)
			from enigma import ePoint
			self.instance.move(ePoint(px, py))



class LegaturaCeas(object):

	def __init__(self, bara):
		self.bara = bara
		self.ecran = None
		self.asezare = None
		self.ceas = eTimer()
		self.ceas.callback.append(self.actualizeaza)
		self.optiune = config.usage.hds_ceas_permanent
		bara.onShown.append(self.actualizeaza)
		bara.onExecEnd.append(self.ascunde)
		bara.onClose.append(self.inchide)
		self.optiune.addNotifier(self.actualizeaza)
		self.pozitii = []
		for nume in ("hds_ceas_x", "hds_ceas_y"):
			element = getattr(config.usage, nume, None)
			if element is not None:
				element.addNotifier(self.actualizeaza, initial_call=False)
				self.pozitii.append(element)
		# BTS1212H AS673 (unit NEU1212A): formatul de 12 ore schimba latimea ceasului: se reface ecranul
		ora_12 = getattr(getattr(config, "hds_time", None), "ora_12", None)
		if ora_12 is not None:
			ora_12.addNotifier(self.actualizeaza, initial_call=False)
			self.pozitii.append(ora_12)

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
			asezare = ora12()
			if self.ecran is not None and self.asezare != asezare:
				b.session.deleteDialog(self.ecran)
				self.ecran = None
			if self.ecran is None:
				self.ecran = b.session.instantiateDialog(HdsCeasPermanent)
				self.asezare = asezare
			now = time.time()
			self.ecran["ceas"].setText(textOra("%H:%M", time.localtime(now)))
			self.ecran.aplicaPozitie()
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
		for element in self.pozitii:
			element.removeNotifier(self.actualizeaza)
		self.pozitii = []
		if self.ecran is not None:
			self.bara.session.deleteDialog(self.ecran)
			self.ecran = None
		self.ceas.callback.remove(self.actualizeaza)
		self.bara = None


class HdsCeasPozitie(Screen):
	"""Previzualizare peste TV. Numai Verde/OK scrie pozitia; EXIT renunta."""

	def __init__(self, session):
		size = getDesktop(0).size()
		width, height = size.width(), size.height()
		font = max(16, height * 28 // 1080)
		self.skin = ('<screen position="0,0" size="%d,%d" flags="wfNoBorder" '
			'backgroundColor="#ff000000" zPosition="2">'
			'<widget name="ajutor" position="%d,%d" size="%d,%d" font="Regular;%d" '
			'halign="center" valign="center" foregroundColor="#ffffff" '
			'backgroundColor="#30000000" transparent="0" /></screen>') % (
			width, height, width // 8, height * 3 // 4, width * 3 // 4, height // 6, font)
		Screen.__init__(self, session)
		self.setTitle(_("Permanent clock while watching TV"))
		from Components.ActionMap import ActionMap
		self.ajutor = _("Muți ceasul cu săgețile\nOK sau Verde: salvează  |  EXIT sau Roșu: renunță\nGalben: dreapta sus  |  Albastru: ascunde ajutorul")
		self["ajutor"] = Label(self.ajutor)
		self.x = config.usage.hds_ceas_x.value
		self.y = config.usage.hds_ceas_y.value
		self.preview = None
		self._inchis = False
		self.ceas = eTimer()
		self.ceas.callback.append(self.arata)
		actions = {"ok": self.salveaza, "green": self.salveaza,
			"cancel": self.renunta, "red": self.renunta,
			"yellow": self.implicite, "blue": self.ajutorComuta}
		for key, dx, dy in (("left", -50, 0), ("right", 50, 0), ("up", 0, -50), ("down", 0, 50)):
			for suffix in ("", "Repeated"):
				actions[key + suffix] = lambda dx=dx, dy=dy: self.muta(dx, dy)
			actions[key + "Up"] = lambda: None
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], actions, -1)
		self.onLayoutFinish.append(self.arata)
		self.onExecBegin.append(self.arata)
		self.onExecEnd.append(self.ascunde)
		self.onClose.append(self.curata)

	def arata(self):
		if self._inchis:
			return
		if self.preview is None:
			self.preview = self.session.instantiateDialog(HdsCeasPermanent)
		self.preview["ceas"].setText(textOra("%H:%M", time.localtime()))
		self.preview.aplicaPozitie(self.x, self.y)
		self.preview.show()
		self.ceas.start(60000, True)

	def ascunde(self):
		self.ceas.stop()
		if self.preview is not None:
			self.preview.hide()

	def muta(self, dx, dy):
		self.x = max(0, min(10000, self.x + dx))
		self.y = max(0, min(10000, self.y + dy))
		self.arata()

	def implicite(self):
		self.x, self.y = 10000, 0
		self.arata()

	def ajutorComuta(self):
		self["ajutor"].setText("" if self["ajutor"].getText() else self.ajutor)

	def salveaza(self):
		if self._inchis:
			return
		config.usage.hds_ceas_x.value = self.x
		config.usage.hds_ceas_y.value = self.y
		config.usage.hds_ceas_x.save()
		config.usage.hds_ceas_y.save()
		from Components.config import configfile
		configfile.save()
		print("[HdsCeasPozitie] salvat x=%d y=%d" % (self.x, self.y))
		self.close(True)

	def renunta(self):
		self.close(False)

	def curata(self):
		self._inchis = True
		self.ascunde()
		if self.arata in self.ceas.callback:
			self.ceas.callback.remove(self.arata)
		if self.preview is not None:
			self.session.deleteDialog(self.preview)
			self.preview = None
