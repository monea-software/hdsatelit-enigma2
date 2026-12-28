# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Films from a home server in a whole Enigma2 (HDS_PROBA = this file), as a person starts them, with the client of the image and a pretended server (emby-fals.py):
does the subtitle in the language of the menus come by itself, and is it on the screen?   PROBA=proba-emby.py bash sistem/proba-enigma2.sh WORK"""
import time

from enigma import eTimer
from Components import HdsPisteLimbi as L, HdsVodServere as S
from Screens import HdsFilmeSeriale as F
from Screens.InfoBar import InfoBar

nav, rez, bara = session.nav, [0, 0], InfoBar.instance
FILME = (("101", "a file on the server"), ("102", "SubRip inside the film"), ("103", "ASS inside the film"))


def spune(t):
	print("[canal] %s" % t)


def e(ce, cond, spus=""):
	rez[0 if cond else 1] += 1
	spune("%s %s %s" % ("   ok" if cond else "WRONG", ce, spus))


def pozitie():
	s = nav.getCurrentService()
	k = s and s.seek()
	p = k and k.getPlayPosition()
	return p[1] / 90000.0 if p and not p[0] else -1


def intra():
	ok, mesaj, _id = S.adauga("emby", "http://127.0.0.1:18096", "proba", "")
	e("the server is added", ok, mesaj)


def reda(i):
	F.reda(session, S.surse()[0], "v" + i, {"nume": "Film " + i})


def listata():
	s = nav.getCurrentService()
	s = s and s.subtitle()
	return s and s.getSubtitleList() or []


def vezi(i, ce):
	p, l = L.subtitrare_pornita(L.infobarActiv(session)), listata()
	e("%s: the film plays" % ce, pozitie() > 2, "%.1f s" % pozitie())
	e("%s: it is in the list" % ce, any("ro" in str(x[4]).lower() or "rum" in str(x[4]).lower() for x in l if len(x) > 4), repr(l))
	e("%s: started by itself" % ce, bool(p), repr(p))
	spune("PHOTO emby%s" % i)


def deMana(i, ce):
	"""chosen by hand when it did not start: is it drawn at all?"""
	l, b = listata(), L.infobarActiv(session)
	if l and not L.subtitrare_pornita(b):
		b.enableSubtitle(l[-1])
		spune("chosen by hand: %r" % (l[-1],))


def inchide():
	d = session.current_dialog
	if d is not bara:
		(getattr(d, "leavePlayerConfirmed", None) or d.close)(*(((True, "quit"),) if hasattr(d, "leavePlayerConfirmed") else ()))


pasi = [(0, intra)]
for i, ce in FILME:
	pasi += [(2, lambda i=i: reda(i)), (22, lambda i=i, ce=ce: vezi(i, ce)), (1, lambda i=i, ce=ce: deMana(i, ce)), (7, lambda i=i: spune("PHOTO mana%s" % i)), (1, inchide)]
pasi += [(3, lambda: spune("%d of %d" % (rez[0], sum(rez)))), (0, lambda: spune("DONE"))]


def urmatorul():
	_s, f = pasi.pop(0)
	try:
		f()
	except Exception as x:
		import traceback
		traceback.print_exc()
		e("step", False, repr(x))
	if pasi:
		ceas.start(max(50, int(pasi[0][0] * 1000)), True)


ceas = session.hdsProbaCeas = eTimer()
ceas.callback.append(urmatorul)
ceas.start(3000, True)
