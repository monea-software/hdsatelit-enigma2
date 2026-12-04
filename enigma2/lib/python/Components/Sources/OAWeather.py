# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Numele vechi al sursei meteo a temelor (session.OAWeather, Screens/SessionGlobals.py).

TEH0212B (02.12.2026, TODO 15.11 11:00 SAB): sursa imaginii sta in Components/Sources/HdsOAWeather.py. Pachetul pluginului
OAWeather isi pune peste fisierul acesta sursa lui, care importa pluginul chiar la incarcare; daca pluginul e stricat sau
scris peste de alt panou, SessionGlobals ia sursa imaginii din HdsOAWeather.py, iar pluginul se pune la loc din feed
(Components/HdsPluginDublu.py). Fara pachetul pluginului, numele acesta duce la sursa imaginii.
"""
from Components.Sources.HdsOAWeather import OAWeather  # noqa: F401
