# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Fereastra grilelor proprii: bara proportionala si semnele continutului ascuns.

Calculele nu cer Enigma2. Componenta nativa se creeaza numai pe firul interfetei,
are ciclul de viata GUIComponent si nu foloseste ceasuri sau imagini externe.
"""


def stare(total, vizibile, inceput=0):
	total, vizibile = max(0, int(total)), max(1, int(vizibile))
	# Grilele native pot avea o ultima pagina incompleta.
	inceput = max(0, min(int(inceput), max(0, total - 1)))
	if total <= vizibile:
		inceput = 0
	capat = min(total, inceput + vizibile)
	return dict(total=total, vizibile=vizibile, inceput=inceput, capat=capat,
		multe=total > vizibile, sus=inceput, jos=max(0, total - capat))


def puneBara(bara, s):
	if bara is not None and s['multe']:
		bara.setRange(0, s['total'])
		bara.setStartEnd(s['inceput'], s['capat'])


def componenta():
	from Components.GUIComponent import GUIComponent
	from enigma import eWidget, eSlider, eLabel, ePoint, eSize, gFont, gRGB

	class Indicator(GUIComponent):
		GUI_WIDGET = eWidget

		def __init__(self):
			GUIComponent.__init__(self)
			self.stare = stare(0, 1)

		def postWidgetCreate(self, instance):
			instance.setTransparent(1)
			instance.setZPosition(20)
			self.bara = eSlider(instance)
			self.bara.setOrientation(eSlider.orVertical)
			self.bara.setBorderWidth(0)
			self.sus, self.jos = eLabel(instance), eLabel(instance)
			for label, text in ((self.sus, u'▲'), (self.jos, u'▼')):
				label.setText(text)
				label.setTransparent(1)
				label.setHAlign(eLabel.alignCenter)
				label.setVAlign(eLabel.alignCenter)
			instance.hide()

		def applySkin(self, desktop, parent):
			# Geometria vine din grila masurata, inclusiv sub o tema cu alt ecran.
			return True

		def actualizeaza(self, total, vizibile, inceput, zona, activ=True):
			self.stare = s = stare(total, vizibile, inceput)
			if self.instance is None:
				return s
			if not activ or not s['multe']:
				self.hide()
				return s
			x, y, w, h = [int(v) for v in zona]
			w, h = max(12, w), max(48, h)
			semn = min(w, h // 4)
			self.instance.move(ePoint(x, y))
			self.instance.resize(eSize(w, h))
			grosime = max(3, w // 5)
			self.bara.move(ePoint((w - grosime) // 2, semn))
			self.bara.resize(eSize(grosime, h - 2 * semn))
			import skin
			def culoare(nume, rezerva):
				return skin.colors.get(nume, gRGB(rezerva))
			self.bara.setBackgroundColor(culoare('hdsTrack', 0x293449))
			self.bara.setForegroundColor(culoare('hdsBrandLight', 0xf5b83d))
			for label, ly, vizibil in ((self.sus, 0, s['sus']), (self.jos, h - semn, s['jos'])):
				label.move(ePoint(0, ly))
				label.resize(eSize(w, semn))
				label.setFont(gFont('Regular', max(12, int(semn * 0.75))))
				label.setForegroundColor(culoare('hdsText', 0xf2f4f8))
				(label.show if vizibil else label.hide)()
			puneBara(self.bara, s)
			self.bara.show()
			self.show()
			return s

		def preWidgetRemove(self, instance):
			self.sus = self.jos = self.bara = None

	return Indicator()


def zonaLanga(instanta, latime):
	"""Banda din dreapta listei, in coordonatele ecranului parinte."""
	p, s = instanta.position(), instanta.size()
	return p.x() + s.width(), p.y(), int(latime), s.height()
