# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Campurile meteo cu nume ale unui ecran vechi, alimentate de sursa proprie."""
from Components.Element import Element
from Components.Label import Label
# HOT0312A: sursa imaginii, nu numele vechi (o tema il poate scrie peste sau il poate sterge odata cu ea)
from Components.Sources.HdsMSNWeather import MSNWeather


CAMPURI = {
	"WindSpeed": ("getWindSpeed", ()), "WindArrow": ("getWindDirSign", ()),
	"WindDisplay": ("getWinddisplay", ()), "Feelslike": ("getFeelslike", ()),
	"Humidity": ("getHumidity", ()), "Observationtime": ("getObservationTime", ())}
for _zi in range(2, 6):
	CAMPURI["ShortDay_%d" % _zi] = "getWeekday", (_zi, True)
	CAMPURI["MaxTemp_%d" % _zi] = "getMaxTemp", (_zi,)
	CAMPURI["MinTemp_%d" % _zi] = "getMinTemp", (_zi,)


class Campuri(Element):
	def __init__(self, ecran):
		Element.__init__(self)
		self._inchis = False
		self.campuri = {}
		self.vreme = MSNWeather()
		self.connect(self.vreme)
		ecran.onShow.append(self.arata)
		ecran.onHide.append(self.ascunde)
		ecran.onClose.append(self.inchide)

	def changed(self, what):
		if self._inchis:
			return
		for nume, label in self.campuri.items():
			metoda, args = CAMPURI[nume]
			text = getattr(self.vreme, metoda)(*args)
			if nume == "WindArrow" and text:
				text = str(text).split()[0]
			label.setText("" if text in (None, "") else str(text))

	def arata(self):
		if not self._inchis:
			self.suspended = False
			self.changed((self.CHANGED_ALL,))

	def ascunde(self):
		if not self._inchis:
			self.suspended = True

	def inchide(self):
		if self._inchis:
			return
		self.ascunde()
		self._inchis = True
		self.vreme.disconnectDownstream(self)
		self.vreme.destroy()
		self.vreme = self.source = None
		self.sources = []
		self.campuri.clear()


def pregateste(ecran, nume):
	"""Numai campurile cerute si absente; obiectele date de plugin raman ale lui."""
	cerute = set(nume).intersection(CAMPURI)
	legatura = getattr(ecran, "_hdsCampuriMeteo", None)
	if legatura is None and not cerute:
		return
	if legatura is None:
		legatura = ecran._hdsCampuriMeteo = Campuri(ecran)
	for cheie, label in list(legatura.campuri.items()):
		if cheie not in cerute or ecran.get(cheie) is not label:
			if label.instance is not None:
				label.GUIdelete()
			label.destroy()
			if ecran.get(cheie) is label:
				del ecran[cheie]
			del legatura.campuri[cheie]
	for cheie in cerute:
		if cheie not in ecran:
			ecran[cheie] = legatura.campuri[cheie] = Label("")
	if not legatura.campuri:
		legatura.inchide()
		for nume_lista, callback in (("onShow", legatura.arata), ("onHide", legatura.ascunde), ("onClose", legatura.inchide)):
			lista = getattr(ecran, nume_lista)
			if callback in lista:
				lista.remove(callback)
		del ecran._hdsCampuriMeteo
	else:
		legatura.changed((legatura.CHANGED_ALL,))
