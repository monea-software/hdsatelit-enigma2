# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Where the time of one start goes: the gaps between two lines of the journal of the trial application (logcat -v time, tags E2A and E2).

  py -3.12 -I goluri.py JOURNAL [smallest gap in seconds, 0.35]

Seconds are counted from "Pornesc Enigma2"; it stops at "INTERFACE UP"."""
import re
import sys

prag = float(sys.argv[2]) if len(sys.argv) > 2 else 0.35
t0 = inainte = None
for rand in open(sys.argv[1], encoding="utf-8", errors="replace"):
	m = re.match(r"\d\d-\d\d (\d+):(\d+):(\d+\.\d+) \S+\s*\(\s*\d+\): (.*)", rand)
	if not m or "MEMORY" in rand or " MAP " in rand:
		continue
	t, text = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]), m[4][:80]
	if "Pornesc Enigma2" in rand:
		t0 = t
	if t0 is None:
		continue
	if inainte and t - inainte[0] >= prag:
		print("%5.1f s  +%.2f s   %-80s -> %s" % (inainte[0] - t0, t - inainte[0], inainte[1], text))
	inainte = (t, text)
	if "INTERFACE UP" in rand:
		print("%5.1f s  %s" % (t - t0, text))
		break
