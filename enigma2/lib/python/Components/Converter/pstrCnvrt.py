# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Calea afisului emisiunii, prin cache-ul si cautarea proprii ale imaginii."""
import os
import re
from Components.Converter.Converter import Converter
from Components.Converter.Poll import Poll
from Components.Element import cached


class pstrCnvrt(Poll, Converter):
	def __init__(self, token):
		if token not in ("POSTER", ""):
			raise ValueError("Tip de afis necunoscut: %s" % token)
		Converter.__init__(self, token)
		Poll.__init__(self)
		self.poll_interval = 3000
		self._activ = False
		self._gol = False
		self._actualizez = False
		self._cale = ""
		self._hds_media_cerut = self._hds_afis_cerut = None

	@cached
	def getText(self):
		return self._cale

	text = property(getText)

	def _anuleaza(self):
		self._hds_media_cerut = self._hds_afis_cerut = None
		self._cale = ""

	def _actualizeaza(self):
		if self._actualizez or not self._activ or self._gol:
			return
		from Components import HdsMediaTema as M, HdsAfiseTema as A
		self._actualizez = True
		try:
			A.proceseaza()
			cheie = A.descriere(self.source)
			date = None
			if cheie is not None:
				date = M.solicita(cheie[0], self)
				if date is not None and not date.get("poze", {}).get("poster"):
					date = A.solicita(cheie, self)
				else:
					self._hds_afis_cerut = None
			else:
				self._anuleaza()
			cale = (date or {}).get("poze", {}).get("poster", "")
			self._cale = str(cale) if cale and os.path.isfile(cale) else ""
		finally:
			self._actualizez = False

	def hdsMediaActualizata(self):
		if self._activ and not self._gol and not self._actualizez:
			self._actualizeaza()
			Converter.changed(self, (self.CHANGED_POLL,))

	def searchPoster(self, isSeries):
		self._actualizeaza()
		return self._cale

	def sessionEpisode(self, event):
		try:
			text = " ".join(str(v or "") for v in (event.getEventName(), event.getShortDescription(), event.getExtendedDescription()))
		except AttributeError:
			text = str(event or "")
		for model in (
			r"\bS\s*(\d{1,3})\s*E\s*(\d{1,3})\b",
			r"\b(\d{1,3})\s*\.\s*Staffel\s*,?\s*Folge\s*(\d{1,3})\b",
			r"\b(?:Season|Sezon(?:ul)?|Staffel|Temporada)\s*(\d{1,3})\D{1,30}(?:Episode|Episod(?:ul|io)?|Folge|Ep\.?)\s*(\d{1,3})\b"):
			m = re.search(model, text[:10000], re.I)
			if m:
				return "S%02dE%02d" % (int(m[1]), int(m[2]))
		return ""

	def changed(self, what):
		if what[0] != self.CHANGED_POLL:
			self._gol = what[0] == self.CHANGED_CLEAR
			self._anuleaza()
		self._actualizeaza()
		Converter.changed(self, what)

	def doSuspend(self, suspended):
		self._activ = not suspended
		self.poll_enabled = self._activ
		if suspended:
			self._anuleaza()
		else:
			self.changed((self.CHANGED_DEFAULT,))

	def destroy(self):
		self._activ = False
		self._anuleaza()
		Poll.destroy(self)
