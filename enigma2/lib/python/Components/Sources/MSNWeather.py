# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Old name of the theme MSN weather source (session.MSNWeather, Screens/SessionGlobals.py).

HOT0312A (03.12.2026, found by AS383 at Wlad): image source resides in Components/Sources/HdsMSNWeather.py. A theme package
(Fury-FHD) overwrites this file with its source; upon theme deletion, the file leaves with it, and SessionGlobals crashed at EVERY
boot, like OAWeather (TEH0212B). Now SessionGlobals takes the image source from HdsMSNWeather.py then. Without the theme
package, this name leads to the image source.
"""
from Components.Sources.HdsMSNWeather import MSNWeather  # noqa: F401
