# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# The plugin compares the subgenre name; without a dedicated table we do not assign categories.


class _Genuri:
	def getGenreLevelTwoText(self, level1, level2, country=None):
		# The image only has main genre names, not country-specific subgenres.
		return ""


genres = _Genuri()
