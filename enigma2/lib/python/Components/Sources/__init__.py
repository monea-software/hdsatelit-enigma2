# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Names of the weather sources that themes and plugins import, offered by the image without a file of that name (like the converters
# and renderers of Components/Converter/__init__.py).
#
# CAN2212A (22.12.2026): Components/Sources/OAWeather.py was our file AND a file of the OAWeather plugin, so the package that had
# ours (enigma2-hdsatelit-oaweather-compat) and the plugin declared a conflict. After a new image the plugin of the user was not
# put back, because the plan of opkg removed a package of the image. Now only the plugin has the file. The finder is the last in
# sys.meta_path: the real file, brought by a plugin or by a theme, always comes first; after the plugin is removed, the name leads
# to the source of the image again.
import sys

_SURSE = {"Components.Sources.OAWeather": ("Components.Sources.HdsOAWeather", "OAWeather"),
	"Components.Sources.MSNWeather": ("Components.Sources.HdsMSNWeather", "MSNWeather")}


class NumeSurse(object):
	@classmethod
	def find_spec(cls, name, path=None, target=None):
		if name not in _SURSE:
			return None
		from importlib.machinery import ModuleSpec
		return ModuleSpec(name, cls)

	@classmethod
	def create_module(cls, spec):
		return None

	@classmethod
	def exec_module(cls, modul):
		import importlib
		sursa, nume = _SURSE[modul.__name__]
		setattr(modul, nume, getattr(importlib.import_module(sursa), nume))


if NumeSurse not in sys.meta_path:
	sys.meta_path.append(NumeSurse)
