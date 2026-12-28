# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The films in the application's own folder (filme-proba.py), in a whole Enigma2: they are in the list of films, and each one plays from it.
   PROBA=proba-filme.py bash sistem/proba-enigma2.sh WORK"""
import os

from enigma import eActionMap, eTimer
from Components import HdsPisteLimbi as L
from Screens.InfoBar import InfoBar

nav, rez, bara = session.nav, [0, 0], InfoBar.instance
D = "/media/hdd/movie/"
ALE = sorted(x for x in os.listdir(D) if x.endswith(".mkv"))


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


def lista():
	d = session.current_dialog
	e("the list of films opens", type(d).__name__ == "MovieSelection", type(d).__name__)
	nume = [os.path.basename(x[0].getPath()) for x in d["list"].list if x[0] is not None]		# the list goes through the link /hdd
	e("all of them are in it", all(x in nume for x in ALE) and len(ALE) == 4, "%d of %d, %r" % (sum(x in nume for x in ALE), len(ALE), nume[:8]))
	spune("PHOTO filme")


def alege(n):
	d = session.current_dialog
	for x in d["list"].list:
		if x[0] is not None and os.path.basename(x[0].getPath()) == n:
			d["list"].moveTo(x[0])
			for semn in (0, 1):
				eActionMap.getInstance().keyPressed("dreambox advanced remote control (native)", 352, semn)
			return
	e(n, False, "not in the list")


def vezi(n):
	s = nav.getCurrentService()
	i, a = s and s.info(), s and s.audioTracks()
	ref = nav.getCurrentlyPlayingServiceReference()
	e("%s is what plays" % n[:-4], ref is not None and os.path.basename(ref.getPath()) == n and type(session.current_dialog).__name__ != "MovieSelection", ref and ref.getPath()[-60:])
	e("%s plays" % n[:-4], 2 < pozitie() < 30, "%.1f s, %d sound tracks, %r" % (pozitie(), a.getNumberOfTracks() if a else 0, a and a.getTrackInfo(0).getDescription()))
	if "subtitrare" in n:
		e("its subtitle has started by itself", bool(L.subtitrare_pornita(L.infobarActiv(session))))
		spune("PHOTO film4")


def inapoi():
	d = session.current_dialog
	if hasattr(d, "leavePlayerConfirmed"):
		d.leavePlayerConfirmed((True, "movielist"))


def player():
	"""the way of a person whose remote has no key for the films: Menu, Media, Media player"""
	from Screens.MediaPlayer import MediaPlayer
	session.open(MediaPlayer)


def inPlayer():
	d = session.current_dialog
	nume = [str(d.filelist.list[k][0]) for k in range(len(d.filelist.list))] if type(d).__name__ == "MediaPlayer" else []
	e("the media player opens in the folder of the films", sum(x[:-4] in "".join(nume) or x in "".join(nume) for x in ALE) == 4, "%s, %r" % (type(d).__name__, nume[:6]))
	spune("PHOTO player")


def inchidePlayer():
	d = session.current_dialog
	(getattr(d, "exitCallback", None) or d.close)(*((True,) if hasattr(d, "exitCallback") else ()))


pasi = [(0, player), (6, inPlayer), (1, inchidePlayer), (3, lambda: bara.showMovies()), (8, lista)]
for n in ALE:
	pasi += [(1, lambda n=n: alege(n)), (9, lambda n=n: vezi(n)), (1, inapoi), (3, lambda: None)]
pasi += [(1, lambda: spune("%d of %d" % (rez[0], sum(rez)))), (0, lambda: spune("DONE"))]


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
