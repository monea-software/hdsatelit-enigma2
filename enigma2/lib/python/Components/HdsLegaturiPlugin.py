# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Scripturile externe existente raman utilizabile la refacerea legaturilor lor."""
from functools import wraps
from importlib import import_module
import os
import re
import stat


def adapteaza(modul):
	original = getattr(modul, "build_symlink", None)
	radacina = getattr(modul, "pluginpath", None)
	fisier = getattr(modul, "__file__", None)
	if not callable(original) or not isinstance(radacina, str) or not isinstance(fisier, str):
		return False
	if os.path.basename(os.path.normpath(radacina)) != "s4aUpdater" or os.path.realpath(os.path.dirname(fisier)) != os.path.realpath(radacina):
		return False
	if getattr(original, "hdsLegaturiPlugin", False):
		return False

	@wraps(original)
	def asigura(nume):
		cale = None
		if isinstance(nume, str) and re.fullmatch(r"[A-Za-z0-9_+-]{1,100}", nume):
			cale = os.path.join(radacina, "addons", nume + ".sh")
			try:
				date = os.stat(cale, follow_symlinks=False)
			except FileNotFoundError:
				pass
			else:
				if stat.S_ISREG(date.st_mode) and date.st_size > 0 and os.access(cale, os.R_OK):
					return None
		try:
			return original(nume)
		except FileExistsError as eroare:
			if cale is not None:
				try:
					date = os.stat(cale, follow_symlinks=False)
				except OSError:
					pass
				else:
					tip = "director" if stat.S_ISDIR(date.st_mode) else "fisier" if stat.S_ISREG(date.st_mode) else "alta intrare"
					eroare.add_note("Calea scriptului este ocupata: %s, %d octeti: %s" % (tip, date.st_size, cale))
			raise

	asigura.hdsLegaturiPlugin = True
	modul.build_symlink = asigura
	return True


def pregateste():
	return adapteaza(import_module("Plugins.Extensions.s4aUpdater.s4afunctions"))
