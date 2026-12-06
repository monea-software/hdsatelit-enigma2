# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Listele prezinta randurile OSD inainte de micsorarea planului video."""
from enigma import eTimer


class ListaCuVideo:
	def show(self):
		if (self.shown and self.already_shown) or not self.instance:
			return
		from enigma import eVideoWidget, fbClass, getDesktop
		# Lista este umpluta inainte de show. Planul video hardware reactioneaza la
		# show imediat, inainte de onShow si de desenul OSD. Il lasam ascuns pana
		# cand randurile au trecut efectiv prin coada grafica, cu Pig si VideoWindow.
		self.hdsVideoLista = []
		for val in list(self.values()) + self.renderer:
			inst = getattr(val, "instance", None)
			if isinstance(inst, eVideoWidget) and getattr(val, "visible", False):
				self.hdsVideoLista.append((val, inst))
				inst.hide()
		if self.hdsVideoLista:
			self.hdsVideoListaFB = fbClass.getInstance()
			self.hdsVideoListaBlocat = bool(self.hdsVideoListaFB and self.hdsVideoListaFB.islocked())
		super().show()
		if self.hdsVideoLista:
			self.hdsVideoListaDesktop = getDesktop(0)
			# show nativ a invalidat deja fereastra. Nu fortam aici paint sincron
			# pe tot desktopul. Dupa un framebuffer blocat trebuie refacut desenul.
			self.hdsVideoListaBlocat |= bool(self.hdsVideoListaFB and self.hdsVideoListaFB.islocked())
			if getattr(self, "hdsVideoListaCeas", None) is None:
				self.hdsVideoListaCeas = eTimer()
				self.hdsVideoListaCeas.callback.append(self.hdsVideoDupaLista)
			self.hdsVideoListaCeas.start(10, True)

	def hdsVideoDupaLista(self):
		if not self.shown:
			return
		desk = self.hdsVideoListaDesktop
		if self.hdsVideoListaFB and self.hdsVideoListaFB.islocked():
			self.hdsVideoListaBlocat = True
		elif self.hdsVideoListaBlocat:
			self.hdsVideoListaBlocat = not desk.requestCaptureRedraw()
		if not self.hdsVideoListaBlocat and desk.captureReady():
			self.hdsRestabilesteVideo()
		else:
			self.hdsVideoListaCeas.start(10, True)

	def hdsRestabilesteVideo(self):
		video = getattr(self, "hdsVideoLista", ())
		self.hdsVideoLista = []
		for val, inst in video:
			if getattr(val, "instance", None) is inst and getattr(val, "visible", False):
				inst.show()

	def hide(self):
		ceas = getattr(self, "hdsVideoListaCeas", None)
		if ceas is not None:
			ceas.stop()
		super().hide()
		# Restabilim copiii numai sub parintele ascuns, inclusiv la EXIT rapid.
		self.hdsRestabilesteVideo()
