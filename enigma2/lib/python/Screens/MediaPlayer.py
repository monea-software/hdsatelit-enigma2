# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# 0.2.6: file player opens from menu, Media > Media player (data/menu.xml,
# entryID media_player), and with Mplay key (Screens/InfoBar.py). The screen stays in
# Plugins/Extensions/MediaPlayer/plugin.py: here it is only named, for <screen module=...> from menu.xml.
from Plugins.Extensions.MediaPlayer.plugin import MediaPlayer

__all__ = ["MediaPlayer"]
