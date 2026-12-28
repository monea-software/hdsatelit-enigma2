# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""What cannot start in an Android application is not offered in it: the cards of Applications and the packages of Extensions named, with the reason, in ascunse.json
(the rows of the menus: sistem/meniu.py, when the package is made). If something else does not start, the person reads that, not "reinstall it"."""
import json
import os


def ascunde(T):
	from Components import HdsAplicatii as A, HdsPachete as P
	with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ascunse.json"), encoding="utf-8") as f:
		d = json.load(f)
	stare, porneste, incarca = A.stareMagazin, A.porneste, P.incarca

	def stareMagazin(a, *x, **k):
		return None if a.get("id") in d["apps"] else stare(a, *x, **k)		# None: no card, on the television and in the web interface

	def pornesteCard(*x, **k):
		r = porneste(*x, **k)
		return T("nu_merge") if r == A.TEXT_NU_PORNESTE else r

	def incarcaCatalog(*x, **k):
		c = incarca(*x, **k)
		for n in d["packages"]:
			c.pachete.pop(n, None)
		return c
	A.stareMagazin, A.porneste, P.incarca = stareMagazin, pornesteCard, incarcaCatalog
