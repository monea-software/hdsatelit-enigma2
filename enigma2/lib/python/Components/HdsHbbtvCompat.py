# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Historical names of HbbTV window, only when package does not exist on disk."""
import sys
from importlib.machinery import ModuleSpec

_PACHETE = frozenset(("Plugins.Extensions.HbbTV", "Plugins.Extensions.WebkitHbbTV"))


class _NumeHbbtv:
	@classmethod
	def find_spec(cls, fullname, path=None, target=None):
		if fullname in _PACHETE:
			return ModuleSpec(fullname, cls, is_package=True)
		if fullname.endswith(".hbbtv") and fullname[:-6] in _PACHETE:
			return ModuleSpec(fullname, cls)
		return None

	@classmethod
	def create_module(cls, spec):
		return None

	@classmethod
	def exec_module(cls, module):
		if module.__name__ not in _PACHETE:
			from Screens.HdsHbbtvExtern import HbbTVWindow
			module.HbbTVWindow = HbbTVWindow


def instaleaza():
	if _NumeHbbtv not in sys.meta_path:
		sys.meta_path.append(_NumeHbbtv)
