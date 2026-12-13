# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Ferestre Python de 1 ms la pornire si cel mult 2 ms dupa prima interfata."""
import sys

INTERVAL_S = 0.001
INTERVAL_ULTERIOR_S = 0.002
DURATA_S = 180
_timer = None
_vechi = None


def opreste():
	global _timer, _vechi
	timer, vechi = _timer, _vechi
	_timer, _vechi = None, None
	if timer is not None:
		timer.stop()
	if vechi is not None:
		# O extensie poate alege intre timp propriul interval.
		if sys.getswitchinterval() == INTERVAL_S:
			sys.setswitchinterval(min(vechi, INTERVAL_ULTERIOR_S))
		print("[HdsPornirePython] final interval_ms=%.3f" % (sys.getswitchinterval() * 1000))


def porneste(fabricaTimer):
	"""Pe interfata, o singura data; niciun fir sau acces la disc."""
	global _timer, _vechi
	try:
		from Tools.HdsRaspunsTaste import porneste as leagaTaste
		leagaTaste()
	except (ImportError, AttributeError):
		pass  # Mediile de proba fara eActionMap pastreaza masurarea intervalului.
	if _timer is not None:
		return
	vechi = sys.getswitchinterval()
	if vechi <= INTERVAL_S:
		return
	timer = fabricaTimer()
	timer.callback.append(opreste)
	_vechi, _timer = vechi, timer
	try:
		sys.setswitchinterval(INTERVAL_S)
		timer.startLongTimer(DURATA_S)
	except Exception:
		opreste()
		if sys.getswitchinterval() == min(vechi, INTERVAL_ULTERIOR_S):
			sys.setswitchinterval(vechi)
		raise
	print("[HdsPornirePython] inceput interval_ms=%.3f anterior_ms=%.3f durata_s=%d" % (
		INTERVAL_S * 1000, vechi * 1000, DURATA_S))
