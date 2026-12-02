# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Timpul sursei ca pozitie 0..59 pentru un singur ac analogic."""
import time
from Components.Converter.Converter import Converter
from Components.Element import cached


class EGAnalogic(Converter):
	def __init__(self, token):
		if token not in ("Hours", "Minutes", "Seconds"):
			raise ValueError("Tip de ac necunoscut: %s" % token)
		Converter.__init__(self, token)
		self._fel = token

	@cached
	def getValue(self):
		stamp = getattr(self.source, "time", None)
		if stamp is None:
			return 0
		try:
			data = time.localtime(stamp)
			if self._fel == "Seconds":
				return data.tm_sec
			if self._fel == "Minutes":
				return data.tm_min
			return (data.tm_hour % 12) * 5 + data.tm_min // 12
		except (ValueError, TypeError, OverflowError, OSError):
			return 0

	value = property(getValue)
