# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Numele aplicatiei HbbTV din sursa, pentru eticheta temei. Implementare proprie."""
from Components.Converter.Converter import Converter


class HbbtvApplicationInfo(Converter):
	def __init__(self, token):
		Converter.__init__(self, token)
		self._camp = {"Name": "name"}.get(token)

	@property
	def text(self):
		if self._camp is None:
			return ""
		valoare = getattr(self.source, self._camp, "")
		return str(valoare) if valoare is not None else ""
