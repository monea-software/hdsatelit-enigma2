# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Satellite position from the service transponder, with the skin's short format."""
from Components.Converter.Converter import Converter
from Components.Converter.HdsConvertoareStraine import transponder
from Components.Element import cached


class VServiceOrbitalPosition(Converter):
	def __init__(self, token):
		Converter.__init__(self, token)
		self._scurt = token == "Short"
		self._gol = False

	@cached
	def getText(self):
		if self._gol:
			return ""
		date = transponder(self.source)
		if not date or not str(date.get("tuner_type", "DVB-S")).startswith("DVB-S"):
			return ""
		try:
			pozitie = int(date["orbital_position"])
		except (KeyError, ValueError, TypeError):
			return ""
		if not 0 <= pozitie <= 3600:
			return ""
		vest = pozitie > 1800
		grade = (3600 - pozitie if vest else pozitie) / 10.0
		return "%g%s%s" % (grade, "" if self._scurt else " ° ", "W" if vest else "E")

	text = property(getText)

	def changed(self, what):
		self._gol = what[0] == self.CHANGED_CLEAR
		Converter.changed(self, what)
