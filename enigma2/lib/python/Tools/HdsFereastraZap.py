# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Lucrul de fundal cedeaza la pornirea canalului si dupa fiecare tasta."""
import sys
import threading
import time

FEREASTRA_S = 3.0
PAS_S = 0.05


def cedeaza(cu_pauze=None, ceas=None, dormi=None, pe_interfata=None):
	"""Intoarce somnul adunat. Nu atinge servicii native si nu asteapta pe interfata."""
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
		modul = sys.modules.get("NavigationInstance")
		nav = getattr(modul, "instance", None)
		pornit = getattr(nav, "hdsServiciuPornitLa", None)
		acum = ceas()
		zap = 0.0
		if not isinstance(pornit, bool) and isinstance(pornit, (int, float)):
			varsta = acum - pornit
			if 0 <= varsta < FEREASTRA_S:
				zap = FEREASTRA_S - varsta
		taste = sys.modules.get("Tools.HdsRaspunsTaste")
		ramas = max(zap, taste.ramas_s(ceas) if taste is not None else 0.0)
		if not ramas:
			return pauza
		dormi(min(PAS_S, ramas))
		pauza += max(0.0, ceas() - acum)
