# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from .Label import Label


class RollerCharLCDLong(Label):
	"""LCD text on one line; eLabel scrolls natively when text does not fit."""

	def applySkin(self, desktop, parent):
		self.skinAttributes = [(n, v) for n, v in (self.skinAttributes or []) if n != "noWrap"]
		self.skinAttributes.append(("noWrap", "1"))
		return Label.applySkin(self, desktop, parent)
