# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsNavigator: web browser on TV (WPE WebKit, hds-navigator package, which comes with the image).
#
# This file is imported at receiver boot, like all plugins, so it only holds settings
# (config.plugins.hdsnavigator, nothing on disk) and opening functions. Screens and browser startup
# (ecrane.py, lansator.py) are imported only at the first call; the browser process does not exist until
# then and stops completely at shutdown.
#
# The browser is an image function: it opens only from the menu and web interface, not from the extensions list.
# Who opens:
#   - menu: Media > "Web navigator" and Settings > Internet Sources > "Web navigator settings" (data/menu.xml, via
#     Screens/HdsNavigatorWeb.py): deschideNavigator, deschideSetari;
#   - button in the cam screen (Blue): deschideInterfataCam;
#   - web interface (HdsWebControl/navigator_web.py, /browser): "Open on TV";
#   - "Applications" menu (Screens/HdsAplicatii.py) and web page /tv-apps: deschideAplicatie (0.7.5).

from . import setari as S

S.initConfig()


def deschideNavigator(session, adresa=None, **kwargs):
	"""Standard navigator: `adresa`, otherwise the homepage from settings."""
	from .ecrane import HdsNavigatorEcran
	from . import lansator as L
	return session.open(HdsNavigatorEcran, L.MOD_OBISNUIT, adresa)


def deschideInterfataCam(session, port=None, **kwargs):
	"""Web interface of the running CAM, found at runtime (no names, ports or passwords written in the image); `port`
	chooses one of the interfaces when there are several (button on its card in the web interface)."""
	from .ecrane import HdsNavigatorEcran
	from . import lansator as L
	return session.open(HdsNavigatorEcran, L.MOD_CAM, None, port)


def deschideAplicatie(session, aplicatie, **kwargs):
	"""An application from the "Applications" menu (shortcut in Components/HdsAplicatii), full screen; EXIT returns the
	screen from where it was opened."""
	from .ecrane import HdsNavigatorEcran
	from . import lansator as L
	return session.open(HdsNavigatorEcran, L.MOD_APLICATIE, aplicatie["url"], None, aplicatie)


def deschideSetari(session, **kwargs):
	from .ecrane import HdsNavigatorSetari
	return session.open(HdsNavigatorSetari)


def Plugins(**kwargs):
	"""No descriptors: the browser does not appear in the extensions list nor at the blue key. The file is loaded at
	startup (settings above), so the web interface and Search settings can find them."""
	return []
