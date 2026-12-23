# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsNavigatorWeb.py: "Web browser" entry from the menu (data/menu.xml requests screens from Screens.<module>). The
# real screen is in the plugin Plugins/Extensions/HdsNavigator; here only the name for the menu and for "Open
# on TV" from the web interface (meniu_web.py), with nothing loaded until opening.

from Plugins.Extensions.HdsNavigator.ecrane import HdsNavigatorEcran, HdsNavigatorSetari


class HdsNavigatorWeb(HdsNavigatorEcran):
	"""Standard browser, with homepage from settings."""

	def __init__(self, session, *argumente):
		HdsNavigatorEcran.__init__(self, session)
		self.skinName = "HdsNavigatorEcran"


class HdsNavigatorWebSetari(HdsNavigatorSetari):
	"""Browser settings, directly from the menu."""

	def __init__(self, session, *argumente):
		HdsNavigatorSetari.__init__(self, session)
		self.skinName = "HdsNavigatorSetari"

	def close(self, *rezultat):
		"""From the menu the screen closes without result: True (saved) would close all menus (Screens/Menu.py,
		menuClosed). The open browser, which receives True, uses the base screen."""
		HdsNavigatorSetari.close(self)
