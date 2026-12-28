# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""What is drawn after a key, and when (HDS_PROBA = this file): a channel plays, then the keys of a person, 4 s apart, pressed by televizor-proba.py, which tells every drawing.
HDS_FARA_ANIMATII=1: the same without the animation of the windows.   PROBA=proba-taste.py bash sistem/proba-enigma2.sh WORK"""
import os

from enigma import eServiceReference, eTimer
from Components.config import config

nav = session.nav


def spune(t):
	print("[canal] %s" % t)


def animatii():
	r = []
	for n in ("window_animation_default", "window_animation_speed", "listbox_animation_default"):
		e = config.misc.content.items.get(n)
		if e is not None:
			if os.environ.get("HDS_FARA_ANIMATII"):
				e.value = e.choices.choices[0][0] if hasattr(e, "choices") and "animation_default" in n else e.value
			r.append("%s=%s" % (n, e.value))
	spune("ANIMATIONS " + " ".join(r))


T = [("ok", 352), ("meniu", 139), ("sus", 103), ("sus2", 103), ("jos", 108), ("intra", 352), ("jos2", 108), ("iesi", 174), ("iesi2", 174), ("lista", 108), ("jos3", 108), ("iesi3", 174), ("ok2", 352)]
pasi = [(1, animatii), (0, lambda: nav.playService(eServiceReference("4097:0:1:E2A9:1:1:0:0:0:0:http%3a//127.0.0.1%3a18099/viu.m3u8:Viu"))), (12, lambda: spune("now the keys"))]
pasi += [(4, lambda n=n, c=c: spune("KEY %s %d" % (n, c))) for n, c in T] + [(4, lambda: spune("DONE"))]


def urmatorul():
	_s, f = pasi.pop(0)
	try:
		f()
	except Exception as x:
		spune("WRONG step %r" % (x,))
	if pasi:
		ceas.start(max(50, int(pasi[0][0] * 1000)), True)


ceas = session.hdsProbaCeas = eTimer()
ceas.callback.append(urmatorul)
ceas.start(1000, True)
