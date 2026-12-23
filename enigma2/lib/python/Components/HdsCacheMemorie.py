# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""One background worker for scheduled and manual memory cache clearing."""
import subprocess
import threading

_lock = threading.Lock()
_ocupat = False
_mesaj = ""
_ceas = None
_interval = 0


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
	"""sync before drop_caches=3; no user file is deleted."""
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
	if not permis():
		return False, OPRIT
	return _pornesteFir()


def programeaza(element):
	"""Apply the interval on startup and on changes from either settings screen."""
	global _ceas, _interval
	minute = int(element.value)
	if minute == _interval:
		return
	if _ceas is not None:
		_ceas.stop()
	if minute:
		if _ceas is None:
			from enigma import eTimer
			_ceas = eTimer()
			_ceas.callback.append(_laInterval)
		_ceas.start(minute * 60000, False)
	_interval = minute


def _laInterval():
	if _interval:
		_pornesteFir()


def _pornesteFir():
	global _ocupat, _mesaj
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
