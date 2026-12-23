# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# 0.3.0.2: subtitle download settings (accounts and OpenSubtitles keys, subs.ro, SubDL) open from the menu, next to
# other subtitle entries (data/menu.xml, entryID hds_descarcare_subtitrari), not from the plugin list. From
# 0.3.2, the download is part of the image (Components/HdsSubtitrariInternet, previously a separate plugin
# HdsSubtitleDownloader), so the entry is always visible. The screen is in Components/HdsSubtitrariInternet/ecrane.py: here
# it is only named, for <screen module=...> from menu.xml.
from Components.HdsSubtitrariInternet.ecrane import HdsDescarcareSetari

__all__ = ["HdsDescarcareSetari"]
