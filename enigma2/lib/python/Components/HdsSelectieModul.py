# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Actiunile managerului extern fara niciun modul selectat deschid configurarea lui."""
from functools import wraps


def _cuSelectie(original):
	@wraps(original)
	def actiune(self, *args, **kwargs):
		try:
			lista = self["list"]
			curent = lista.getCurrent()
		except (KeyError, AttributeError):
			return original(self, *args, **kwargs)
		if curent is None or (isinstance(curent, (tuple, list)) and not curent):
			return self.setup()
		return original(self, *args, **kwargs)
	actiune.hdsSelectieModul = True
	return actiune


def adapteaza(modul):
	clasa = getattr(modul, "AltCamManager", None)
	if not isinstance(clasa, type) or not all(callable(getattr(clasa, nume, None)) for nume in ("start", "ok", "setup")):
		return False
	modificat = False
	for nume in ("start", "ok"):
		functie = getattr(clasa, nume)
		if not getattr(functie, "hdsSelectieModul", False):
			setattr(clasa, nume, _cuSelectie(functie))
			modificat = True
	return modificat
