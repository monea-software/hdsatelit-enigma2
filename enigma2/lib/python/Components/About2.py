# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Numele alternativ al inventarului receptorului, cerut de pluginuri."""
from Components.About import About, about


def __getattr__(name):
	from Components import About as inventory
	return getattr(inventory, name)
