# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Temperatura si turatia masurate, pentru etichetele temelor."""
import glob
import re
from Components.Converter.Converter import Converter
from Components.Converter.Poll import Poll
from Components.Converter import HdsCommon as C
from Components.Element import cached


class VtiTempFan(Poll, Converter):
	def __init__(self, token):
		if token not in ("FanInfo", "TempInfo"):
			raise ValueError("Masuratoare necunoscuta: %s" % token)
		Converter.__init__(self, token)
		Poll.__init__(self)
		self._fel = token
		self._gol = False
		self.poll_interval = 5000

	def fanfile(self):
		cai = ["/proc/stb/fp/fan_speed"] + sorted(glob.glob("/sys/class/hwmon/hwmon*/fan*_input"))[:32]
		for cale in cai:
			text = (C.read_small(cale, 64) or "").strip()
			potrivire = re.fullmatch(r"(\d+)\s*(?:rpm)?", text, re.I)
			if potrivire is not None and int(potrivire[1]) <= 100000:
				return "%d rpm" % int(potrivire[1])
		return ""

	def tempfile(self):
		valoare = C.procesor_temperatura()
		if valoare is None:
			valoare = C.temperature()
		return "%s°C" % valoare if valoare is not None else ""

	@cached
	def getText(self):
		if self._gol:
			return ""
		text = self.fanfile() if self._fel == "FanInfo" else self.tempfile()
		return (("FAN: " if self._fel == "FanInfo" else "TEMP: ") + text) if text else ""

	text = property(getText)

	def changed(self, what):
		if what[0] != self.CHANGED_POLL:
			self._gol = what[0] == self.CHANGED_CLEAR
		Converter.changed(self, what)

	def doSuspend(self, suspended):
		self.poll_enabled = not suspended
		if not suspended:
			self.poll()
