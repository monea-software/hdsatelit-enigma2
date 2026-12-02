# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Pictograma codului meteo din tema, apoi imaginea reala a prognozei sursei."""
import os
import re
from Components.Renderer.HdsRandatoareStraine import NitroPiconUni
from Tools.Directories import fileExists


class YWeatherPicon(NitroPiconUni):
	# Atributul path din tema; gol = dosarul din 0.8.0. O cale relativa se cauta intai in tema curenta, apoi in
	# locurile in care temele si pluginurile de vreme au pus pictogramele pana la 0.8.0 (pluginurile, stickul, discul).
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
		# NitroPiconUni scoate atributul path din lista; il pastram intai, asa cum e scris in tema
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
				# fara tema curenta raman locurile vechi; randatorul nu are voie sa arunce in changed()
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
