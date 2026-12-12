# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Catalog absent intr-un plugin cunoscut: textele sursa raman utilizabile."""
import gettext
import sys

_CATALOAGE = {"barryallen": "Plugins.Extensions.BarryAllen"}
_anuntate = set()


def instaleaza():
	if getattr(gettext.translation, "_hds_catalog", False) is True:
		return False
	original = gettext.translation

	def traducere(domain, *args, **kwargs):
		try:
			return original(domain, *args, **kwargs)
		except FileNotFoundError:
			prefix = _CATALOAGE.get(domain)
			apelant = sys._getframe(1).f_globals.get("__name__", "")
			if not prefix or not (apelant == prefix or apelant.startswith(prefix + ".")):
				raise
			if domain not in _anuntate:
				_anuntate.add(domain)
				print("[HdsLocaleCompat] Catalogul %s lipseste; se folosesc textele sursa." % domain)
			return gettext.NullTranslations()

	traducere._hds_catalog = True
	gettext.translation = traducere
	return True
