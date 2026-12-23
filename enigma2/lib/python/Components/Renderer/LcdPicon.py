# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Plugins require the renderer for the small screen and logo paths; we use Picon and the same folders.
from .Picon import Picon
from Tools.PiconResolver import getPiconPath, resetPiconPath, searchPaths


class LcdPicon(Picon):
	pass


resetLcdPiconPath = resetPiconPath
