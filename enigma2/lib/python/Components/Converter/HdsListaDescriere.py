# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Select the description or the key legend without rebuilding the channel list."""
from Components.Converter.Converter import Converter
from Components.Element import cached
from Components.config import config
from Components import HdsListaSetari


class HdsListaDescriere(Converter):
	def __init__(self, arg):
		Converter.__init__(self, arg)
		self.invert = (arg or "").strip() == "Legend"
		self.setting = config.usage.hds_lista_descriere_extinsa
		self.setting.addNotifier(self._changed, initial_call=False)

	def _changed(self, element):
		self.changed((self.CHANGED_ALL,))

	@cached
	def getBoolean(self):
		return bool(self.setting.value) != self.invert

	boolean = property(getBoolean)

	@cached
	def getText(self):
		return self.source.text

	text = property(getText)

	def destroy(self):
		self.setting.removeNotifier(self._changed)
		Converter.destroy(self)
