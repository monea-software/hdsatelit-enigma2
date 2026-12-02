# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Golirea manuala a cache-ului Linux, pe un singur fir, comuna ecranului Memorie si paginii web."""
import subprocess
import threading

_lock = threading.Lock()
_ocupat = False
_mesaj = ""


def N_(text):
	return text


LUCRU = N_("Clearing the memory cache...")
GATA = N_("Memory cache cleared.")
EROARE = N_("The memory cache could not be cleared.")
OPRIT = N_("Manual memory cache clearing is disabled.")


def permis():
	try:
		from Components.config import config
		el = getattr(config.usage, "hds_cache_manual", None)
		return el is not None and bool(el.value)
	except (ImportError, AttributeError):
		return False


def goleste(cale="/proc/sys/vm/drop_caches", ruleaza=None):
	"""sync inainte de drop_caches=3; niciun fisier al utilizatorului nu se sterge."""
	(ruleaza or subprocess.run)(["sync"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
		timeout=10, check=True)
	with open(cale, "w") as f:
		f.write("3\n")


def _fir():
	global _ocupat, _mesaj
	try:
		goleste()
		mesaj = GATA
	except Exception as eroare:
		print("[HdsCacheMemorie] %s" % type(eroare).__name__)
		mesaj = EROARE
	with _lock:
		_ocupat, _mesaj = False, mesaj


def stare():
	with _lock:
		return {"ocupat": _ocupat, "mesaj": _mesaj}


def porneste():
	global _ocupat, _mesaj
	if not permis():
		return False, OPRIT
	with _lock:
		if _ocupat:
			return False, LUCRU
		_ocupat, _mesaj = True, LUCRU
		try:
			threading.Thread(target=_fir, name="hds-cache-memorie", daemon=True).start()
		except Exception:
			_ocupat, _mesaj = False, EROARE
			return False, EROARE
	return True, LUCRU
