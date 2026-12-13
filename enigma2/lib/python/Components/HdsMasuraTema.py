# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Durata fazelor temei la pornire, fara citirea atributelor sau variabilelor utilizatorului."""
from functools import wraps
from time import monotonic as _ceas
try:
	from time import thread_time as _cpu
except ImportError:
	_cpu = None

PRAG_S = 0.5
PORNIRE_S = 180.0
MAX_RANDURI = 30
_pornitLa = _ceas()
_fereastra = _pornitLa
_randuri = 0
_sarite = 0
_oprit = False


def _timpCpu():
	try:
		return _cpu() if _cpu is not None else None
	except Exception:
		return None


def masoaraTema(functie, nume=None):
	"""Doar codul nativ si crearea obiectelor raman pe firul care le-a cerut."""
	# Atributele si widgeturile sunt deja cuprinse in readSkin/applySkin.
	# Ceasul CPU pe fiecare atribut costa mai mult decat multe atribute.
	if functie.__module__ == "skin" and functie.__name__ != "readSkin":
		return functie
	nume = nume or "%s.%s" % (functie.__module__, functie.__qualname__)

	@wraps(functie)
	def apel(*args, **kwargs):
		global _oprit, _fereastra, _randuri, _sarite
		if _oprit:
			return functie(*args, **kwargs)
		inceput = _ceas()
		if inceput - _pornitLa >= PORNIRE_S:
			_oprit = True
			return functie(*args, **kwargs)
		cpu = _timpCpu()
		reusit = False
		try:
			rezultat = functie(*args, **kwargs)
			reusit = True
			return rezultat
		finally:
			final = _ceas()
			durata = final - inceput
			if durata >= PRAG_S:
				try:
					cpu_final = _timpCpu()
					cpu_ms = "%.1f" % ((cpu_final - cpu) * 1000) if cpu is not None and cpu_final is not None else "necunoscut"
					if final - _fereastra >= 60:
						_fereastra, _randuri = final, 0
					if _randuri >= MAX_RANDURI:
						_sarite += 1
					else:
						_randuri += 1
						obiect = type(args[0]) if args else None
						clasa = "%s.%s" % (obiect.__module__, obiect.__qualname__) if obiect else "-"
						print("[HdsTemaTimp] functie=%s obiect=%s total_ms=%.1f cpu_fir_ms=%s rezultat=%s sarite=%d" % (
							nume, clasa, durata * 1000, cpu_ms, "ok" if reusit else "exceptie", _sarite))
						_sarite = 0
				except Exception:
					pass
	return apel


def importaLaPornire(nume):
	from Tools.Import import my_import
	return masoaraTema(my_import, "import." + nume)(nume)


def instaleazaMasuratori(spatiu, nume):
	"""Leaga numai functii Python deja definite, fara importuri de servicii sau widgeturi."""
	for cale in nume:
		parti = cale.split('.')
		dictionar = spatiu
		for parte in parti[:-1]:
			obiect = dictionar.get(parte)
			if not isinstance(obiect, type):
				break
			dictionar = vars(obiect)
		else:
			functie = dictionar.get(parti[-1])
			if not hasattr(functie, '__code__') or getattr(functie, '_hdsMasuraPornire', False):
				continue
			# Masuram ecranul intreg. Convertoarele, parsarea, setterele si
			# incarcatoarele sunt chemate de mii de ori in aceeasi faza.
			modul = functie.__module__
			if not (modul.startswith("Screens.") and parti[-1] == "__init__" or
					modul == "Components.GUISkin" or
					modul in ("mytest", "__main__") and parti[-1] == "doInstantiateDialog"):
				continue
			masurata = masoaraTema(functie)
			masurata._hdsMasuraPornire = True
			if len(parti) == 1:
				spatiu[parti[-1]] = masurata
			else:
				setattr(obiect, parti[-1], masurata)
