# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""All the languages on one screen, without a scroll bar: the columns, the rows and the size of the letters come from
how many languages there are and from the place of the list on this screen, not from the theme. A bigger "Text size" makes the letters
bigger only as long as every name still fits."""
from Components.Converter.TemplatedMultiContent import TemplatedMultiContent

STEAG = 3.1          # the flag and the free places of a cell, in letters: 0.4 + the flag 1.8 + 0.5 + the name + 0.4
MASURA = 40          # the size of the font with which the names are measured


def geometrie(numar, latime, inaltime, lat, procent=100, etichete=False):
	"""(columns, width of a cell, height of a row, size of the letters): the arrangement with the largest letters. `lat` = the width of the widest
	name divided by the size of the font; etichete = some rows have a second, small line under the name."""
	numar, bun = max(1, numar), None
	for coloane in range(1, min(numar, 12) + 1):
		randuri = (numar + coloane - 1) // coloane
		celula, rand = max(1, latime // coloane), max(1, inaltime // randuri)
		litera = max(1, min(rand * 10 // (23 if etichete else 18), int(celula / (lat + STEAG)), inaltime * procent // 1700))
		if bun is None or litera > bun[3]:
			bun = (coloane, celula, rand, litera)
	return bun


def muta(index, directie, coloane, numar):
	"""The cell where an arrow leads: left and right as one reads, up and down in the same column; from an edge to the opposite one."""
	if directie in ("left", "right"):
		return (index + (1 if directie == "right" else -1)) % numar
	coloana = index % coloane
	randuri = (numar - coloana + coloane - 1) // coloane
	return (index // coloane + (1 if directie == "down" else -1)) % randuri * coloane + coloana


def latimeText(text, familie="Regular", marime=MASURA):
	"""The width of a text on one line."""
	from enigma import eLabel, eSize, gFont
	return eLabel.calculateTextSize(gFont(familie, marime), text, eSize(100 * marime, 2 * marime), True).width()


class HdsLanguageGrid(TemplatedMultiContent):
	"""Rows: (code, name with its label, flag, name alone, name over a label, label); a theme that has its own list uses only the first three."""
	coloane = 0          # 0 = not laid out yet
	_asezat = None

	def _fitRows(self):
		if not self.content or not self.source or not self.source.list:
			return
		from enigma import eListbox, gFont, RT_HALIGN_LEFT, BT_SCALE
		from Components.HdsMarireText import familieCod
		from Components.MultiContent import MultiContentEntryText, MultiContentEntryPixmapAlphaBlend
		randuri = self.source.list
		familie = familieCod(self.template["fonts"][0].family)
		for renderer in self.downstream_elements:
			instance = getattr(renderer, "instance", None)
			if instance is None:
				continue
			latime, inaltime = instance.size().width(), instance.size().height()
			cheie = (id(instance), latime, inaltime, self._textPercent, tuple(x[1] for x in randuri))
			if cheie == self._asezat:
				continue
			etichete = any(x[5] for x in randuri)
			lat = max(max(latimeText(x[3] or x[4], familie), latimeText(x[5], familie) // 2 if x[5] else 0) for x in randuri) / float(MASURA)
			self.coloane, celula, rand, litera = geometrie(len(randuri), latime, inaltime, lat, self._textPercent, etichete)
			steag = litera * 12 // 10
			x, lat_steag = litera * 4 // 10, litera * 18 // 10
			nume = x + lat_steag + litera // 2
			# from the top of the line, not centered on the drawn letters: the names of a row stand on the same line, with or without accents
			linie = litera * 136 // 100
			sus, doua = max(0, (rand - linie) // 2), max(0, (rand - linie * 3 // 2) // 2)
			self.content.setFont(0, gFont(familie, litera))
			self.content.setFont(1, gFont(familie, max(1, litera // 2)))
			self.content.setTemplate([MultiContentEntryPixmapAlphaBlend(pos=(x, (rand - steag) // 2), size=(lat_steag, steag), png=2, flags=BT_SCALE)] + [
				MultiContentEntryText(pos=(nume, y), size=(celula - nume, rand - y), font=font, flags=RT_HALIGN_LEFT, text=camp)
				for y, font, camp in ((sus, 0, 3), (doua, 0, 4), (doua + linie, 1, 5))])
			self.content.setItemHeight(rand)
			self.content.setItemWidth(celula)
			instance.setScrollbarMode(eListbox.showNever)
			instance.setOrientation(eListbox.orGrid)
			instance.setItemHeight(rand)
			instance.setItemWidth(celula)
			self._asezat = cheie
