# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# 0.2.6: pictures open from menu, Media > Pictures (data/menu.xml, entryID
# hds_poze). The screen (picshow) stays in Plugins/Extensions/PicturePlayer/plugin.py: here it is only named, for
# <screen module=...> from menu.xml.
from Plugins.Extensions.PicturePlayer.plugin import picshow

__all__ = ["picshow"]
