# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# 0.2.6: "Import channels and settings" opens from menu, Scan (data/menu.xml, entryID
# hds_import_setari). <screen module=...> from menu.xml searches for the screen in Screens, and the screen stays
# in Plugins/Extensions/HdsImportSetari/plugin.py: here it is only named, as in Screens/SkinSelector.py.
from Plugins.Extensions.HdsImportSetari.plugin import HdsImportSetariScreen

__all__ = ["HdsImportSetariScreen"]
