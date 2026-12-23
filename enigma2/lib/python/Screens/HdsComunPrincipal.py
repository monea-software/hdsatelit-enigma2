# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""DAB+ and DVB-T2 satellite windows, opened from scanner (Screens/ScanerSatelit.py) or menu.

Main window (Hds/DabT2/ecrane.py, EcranPrincipal) requires the profile controller, not just the session. These two classes
get it from Hds/DabT2/imagine.py (the same object for the entire process, the one placed in zap extensions), so they open
with session.open like any screen. Class names remain those used by the scanner, Components/HdsLnbAplicare.py, and
probes.
"""
from Hds.DabT2.ecrane import EcranPrincipal


class HdsDabPrincipal(EcranPrincipal):
	def __init__(self, session):
		from Hds.DabT2 import imagine
		EcranPrincipal.__init__(self, session, imagine.controlor_dab())


class HdsT2miPrincipal(EcranPrincipal):
	def __init__(self, session):
		from Hds.DabT2 import imagine
		EcranPrincipal.__init__(self, session, imagine.controlor_t2())
