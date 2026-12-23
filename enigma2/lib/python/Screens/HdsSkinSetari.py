# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# 0.2.6: skin panel HDSatelit opens from menu, Settings > Interface and appearance
# (data/menu.xml, entryID hds_skin_setari, requires="HdsSkinSetari": entry visible only when hdsatelit-skin
# package is on receiver, Components/SystemInfo.py). Screen stays in skin package
# (Plugins/Extensions/HdsSkinSetari/ecrane.py): here it is only named, for <screen module=...> from menu.xml.
from Plugins.Extensions.HdsSkinSetari.ecrane import HdsSkinSetari

__all__ = ["HdsSkinSetari"]
