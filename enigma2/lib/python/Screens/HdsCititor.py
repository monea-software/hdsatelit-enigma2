# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from Components import HdsCititor as C
from Components.config import ConfigNothing, getConfigListEntry
from Screens.Setup import Setup


class HdsCititor(Setup):
	def refill(self, lista):
		self.setup_title = _("Cititor de ecran")
		self.voce = ConfigNothing()
		lista.append(getConfigListEntry(self.setup_title, C.setare()))
		lista.append(getConfigListEntry(_("Voce, viteză și mostră (OK)"), self.voce))
		self.descriptions[id(C.setare())] = C.indiciu()
		self.descriptions[id(self.voce)] = _("Vocea și viteza se folosesc și la dublajul subtitrărilor.")

	def keySelect(self):
		if self.getCurrentItem() is self.voce:
			from Screens.HdsDublaj import HdsDublaj
			self.session.open(HdsDublaj)
		else:
			self.keyRight()
