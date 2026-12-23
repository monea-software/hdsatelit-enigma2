# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Weather code icon from theme, then real forecast image from source."""
import os
import re
from Components.Renderer.HdsRandatoareStraine import NitroPiconUni
from Tools.Directories import fileExists


class YWeatherPicon(NitroPiconUni):
	# Path attribute from theme; empty = folder from 0.8.0. A relative path is searched first in the
	# current theme, then in places where themes and weather plugins put icons until 0.8.0 (plugins, stick, disk).
	DOSAR_IMPLICIT = "piconYWeather"
	LOCURI_VECHI = (
		"/usr/lib/enigma2/python/Plugins/Extensions/iSkin/Weather",
		"/usr/lib/enigma2/python/Plugins/Extensions/YahooWeather",
		"/usr/share/enigma2",
		"/media/cf",
		"/media/sda1",
		"/media/usb",
		"/media/hdd",
	)

	def __init__(self):
		NitroPiconUni.__init__(self)
		self._icon_folder = ""

	def applySkin(self, desktop, parent):
		# NitroPiconUni removes path attribute from list; we keep it first, as written in the theme.
		for a, v in self.skinAttributes or []:
			if a == "path":
				self._icon_folder = v
		return NitroPiconUni.applySkin(self, desktop, parent)

	def findPicon(self, serviceName):
		cod = str("" if serviceName is None else serviceName).strip()
		if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", cod):
			return ""
		dosar = self._icon_folder or self.DOSAR_IMPLICIT
		if os.path.isabs(dosar):
			cai = [os.path.join(dosar, cod + ".png")]
		else:
			cai = []
			try:
				from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN
				cai.append(os.path.join(resolveFilename(SCOPE_CURRENT_SKIN, dosar), cod + ".png"))
			except Exception:
				# without current theme, old places remain; renderer must not throw in changed().
				pass
			cai.extend("%s/%s/%s.png" % (loc, dosar, cod) for loc in self.LOCURI_VECHI)
		for cale in cai:
			if fileExists(cale):
				return cale
		return ""

	def _filename(self):
		cale = self.findPicon(getattr(self.source, "text", ""))
		if cale:
			return cale
		cale = getattr(self.source, "iconfilename", "") or ""
		return cale if isinstance(cale, str) and os.path.isfile(cale) else ""
