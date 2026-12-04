# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Lucrul de fundal cedeaza scurt procesorul la pornirea unui canal."""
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
		if isinstance(pornit, bool) or not isinstance(pornit, (int, float)):
			return pauza
		acum = ceas()
		varsta = acum - pornit
		if not 0 <= varsta < FEREASTRA_S:
			return pauza
		dormi(min(PAS_S, FEREASTRA_S - varsta))
		pauza += max(0.0, ceas() - acum)
