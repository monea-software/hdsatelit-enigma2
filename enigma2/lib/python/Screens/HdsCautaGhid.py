# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Cautare in ghid, cu rezultatul ales deschis in ghidul propriu."""
from enigma import eTimer
from ServiceReference import ServiceReference
from Screens.HdsGhidGrafic import HdsGhidGrafic


class HdsCautaGhid(HdsGhidGrafic):
	_cautarePornita = True
	_cautareInchisa = True

	def __init__(self, session, text=None):
		HdsGhidGrafic.__init__(self, session, [], zapFunc=self._comuta)
		self.setTitle(_("Caută în ghid"))
		self._cautareText = text if isinstance(text, str) and text.strip() else None
		self._cautarePornita = False
		self._cautareInchisa = False
		self._ceasCautare = eTimer()
		self._ceasCautare.callback.append(self._cautaAcum)
		self.onShown.append(self._pregatesteCautarea)
		self.onClose.append(self._opresteCautarea)

	def _pregatesteCautarea(self):
		if not self._cautarePornita and not self._cautareInchisa:
			self._ceasCautare.start(0, True)

	def _cautaAcum(self):
		if self._cautarePornita or self._cautareInchisa or not self.execing or self.session.current_dialog is not self:
			return
		self._cautarePornita = True
		if self._cautareText is not None:
			self._cautaText(self._cautareText)
		else:
			self.cauta()

	def _opresteCautarea(self):
		self._cautareInchisa = True
		ceas = getattr(self, '_ceasCautare', None)
		if ceas is not None:
			ceas.stop()
			ceas.callback[:] = []

	def cauta(self):
		if self._cautareInchisa:
			return
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		eveniment = self.emisiuneAleasa() if self.randuri else None
		self.session.openWithCallback(self._cautaText, VirtualKeyBoard,
			title=_("Caută în ghid după titlu"), text=eveniment[3] if eveniment is not None else "")

	def _cautaText(self, text):
		if not self._cautareInchisa:
			return HdsGhidGrafic._cautaText(self, text)

	def _cautaAles(self, ales):
		if not ales or self._cautareInchisa:
			return
		if isinstance(ales, (tuple, list)) and len(ales) > 1 and isinstance(ales[1], (tuple, list)) and \
				len(ales[1]) == 5 and isinstance(ales[1][0], str) and ales[1][0]:
			self._seteazaRanduri([ServiceReference(ales[1][0])])
			self["grila"].l.setList([(0,)])
		return HdsGhidGrafic._cautaAles(self, ales)

	def _comuta(self, serviciu):
		if not self._cautareInchisa:
			rezultat = self.session.nav.playService(getattr(serviciu, 'ref', serviciu))
			if rezultat in (None, 0):
				self.close(True)

	def timereSchimbate(self):
		if not self._cautareInchisa:
			return HdsGhidGrafic.timereSchimbate(self)
