# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Background work yields on channel start and after every key press."""
import sys
import threading
import time

FEREASTRA_S = 3.0
PAS_S = 0.05


def ramas(ceas=None, de_la=None):
	"""As long as the zap window or last key remains (0.0 when none); no sleep, from any thread. FIR1512A:
	workers that measure their own wait (HdsPachete._yield) read it without sleeping. de_la (monotonic
	clock): the zap and previous key do not count; work requested by that very key (OK on Extensions) starts
	immediately, only subsequent keys and zaps stop it."""
	ceas = ceas or time.monotonic
	modul = sys.modules.get("NavigationInstance")
	nav = getattr(modul, "instance", None)
	pornit = getattr(nav, "hdsServiciuPornitLa", None)
	acum = ceas()
	zap = 0.0
	if not isinstance(pornit, bool) and isinstance(pornit, (int, float)) and (de_la is None or pornit > de_la):
		varsta = acum - pornit
		if 0 <= varsta < FEREASTRA_S:
			zap = FEREASTRA_S - varsta
	taste = sys.modules.get("Tools.HdsRaspunsTaste")
	tasta = 0.0
	if taste is not None:
		ultima = getattr(taste, "_ultima", None)
		if de_la is None or (ultima is not None and ultima > de_la):
			tasta = taste.ramas_s(ceas)
	return max(zap, tasta)


def cedeaza(cu_pauze=None, ceas=None, dormi=None, pe_interfata=None):
	"""Returns accumulated sleep. Does not touch native services and does not wait on the interface."""
	if pe_interfata is None:
		pe_interfata = threading.current_thread() is threading.main_thread()
	if pe_interfata:
		return 0.0
	ceas = ceas or time.monotonic
	dormi = dormi or time.sleep
	pauza = 0.0
	while True:
		if cu_pauze is not None and not cu_pauze():
			return pauza
		acum = ceas()
		r = ramas(ceas)
		if not r:
			return pauza
		dormi(min(PAS_S, r))
		pauza += max(0.0, ceas() - acum)
