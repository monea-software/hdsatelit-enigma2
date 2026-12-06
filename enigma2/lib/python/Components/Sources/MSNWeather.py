# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Numele vechi al sursei meteo MSN a temelor (session.MSNWeather, Screens/SessionGlobals.py).

HOT0312A (03.12.2026, gasit de AS383 la Wlad): sursa imaginii sta in Components/Sources/HdsMSNWeather.py. Pachetul unei teme
(Fury-FHD) isi pune peste fisierul acesta sursa ei; la stergerea temei fisierul pleaca odata cu ea, iar SessionGlobals cadea la
FIECARE pornire, ca la OAWeather (TEH0212B). Acum SessionGlobals ia atunci sursa imaginii din HdsMSNWeather.py. Fara pachetul
temei, numele acesta duce la sursa imaginii.
"""
from Components.Sources.HdsMSNWeather import MSNWeather  # noqa: F401
