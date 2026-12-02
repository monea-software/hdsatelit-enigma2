# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Expose a GUI text component to renderers, including its empty state."""
from Components.Sources.Source import Source
from Components.VariableText import _textEticheta


class HdsComponentText(Source):
	def __init__(self, component):
		Source.__init__(self)
		self.component = component
		component.onTextChanged.append(self._changed)

	def _changed(self):
		self.changed((self.CHANGED_ALL,))

	def getText(self):
		return _textEticheta(self.component.getText())

	text = property(getText)
	boolean = property(lambda self: bool(self.text))

	def destroy(self):
		callbacks = getattr(self.component, "onTextChanged", [])
		if self._changed in callbacks:
			callbacks.remove(self._changed)
		Source.destroy(self)
