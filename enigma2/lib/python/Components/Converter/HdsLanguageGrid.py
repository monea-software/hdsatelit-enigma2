# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from Components.Converter.TemplatedMultiContent import TemplatedMultiContent


def geometrie(numar, latime, inaltime, rand, font):
	rand = max(1, rand)
	randuri = max(1, inaltime // rand)
	coloane = 3 if numar > max(40, 2 * randuri) and latime // 3 >= 12 * font else 2
	return coloane, max(1, (latime - 20) // coloane), randuri * rand


class HdsLanguageGrid(TemplatedMultiContent):
	def _fitRows(self):
		if not self.content or not self.source:
			return
		from enigma import eListbox, eSize, RT_HALIGN_LEFT, RT_VALIGN_CENTER, RT_WRAP
		from Components.MultiContent import MultiContentEntryText, MultiContentEntryPixmapAlphaBlend
		for renderer in self.downstream_elements:
			instance = getattr(renderer, "instance", None)
			if instance is None:
				continue
			size = instance.size()
			rand = self.content.getItemSize().height()
			font = self.template["fonts"][0].pointSize * self._textPercent // 100
			coloane, celula, inaltime = geometrie(len(self.source.list), size.width(), size.height(), rand, font)
			steag = max(18, rand // 2)
			self.content.setTemplate([
				MultiContentEntryPixmapAlphaBlend(pos=(8, (rand - steag) // 2), size=(steag * 3 // 2, steag), png=2),
				MultiContentEntryText(pos=(steag * 3 // 2 + 16, 0), size=(celula - steag * 3 // 2 - 24, rand),
					font=0, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER | RT_WRAP, text=1)])
			self.content.setItemWidth(celula)
			instance.setOrientation(eListbox.orGrid)
			instance.setItemWidth(celula)
			if inaltime != size.height():
				instance.resize(eSize(size.width(), inaltime))
