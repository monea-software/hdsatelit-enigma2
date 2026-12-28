# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""What a person does with channels, done by Enigma2 itself in the trial application (HDS_PROBA = this file, session = its session), with the service it has on every
receiver: another channel, the sound tracks, the subtitle, pause, a jump, the list with the small picture, a codec that is refused. Every line begins with [canal]."""
import os
import time

from enigma import eServiceReference, eTimer, iPlayableService, iServiceInformation as I
from Screens.InfoBar import InfoBar

B = "http%3a//127.0.0.1%3a18099/"		# canale-proba.py on the PC, brought here with: adb reverse tcp:18099 tcp:18099
nav, pasi, rez = session.nav, [], [0, 0]
nume = {getattr(iPlayableService, n): n for n in dir(iPlayableService) if n.startswith("ev") and isinstance(getattr(iPlayableService, n), int) and n != "evUser"}
vazute = []


def spune(t):
	print("[canal] %s" % t)


def e(ce, cond, spus=""):
	rez[0 if cond else 1] += 1
	spune("%s %s %s" % ("   ok" if cond else "WRONG", ce, spus))


def eveniment(ev):
	n = nume.get(ev) or ("evUser+%d" % (ev - iPlayableService.evUser) if ev >= iPlayableService.evUser else str(ev))
	if n not in ("evBuffering", "evUpdatedInfo", "evUpdatedEventInfo"):
		s = nav.getCurrentService()
		i = s and s.info()
		vazute.append(n)
		spune("event %s%s" % (n, " " + i.getInfoString(I.sUser + 15) if i and n in ("evUser+10", "evUser+11", "evUser+12", "evUser+16") else ""))


nav.event.append(eveniment)


def ref(url, n):
	return eServiceReference("4097:0:1:E2A9:1:1:0:0:0:0:%s:%s" % (url, n))


def pozitie():
	s = nav.getCurrentService()
	k = s and s.seek()
	p = k and k.getPlayPosition()
	return p[1] / 90000.0 if p and not p[0] else -1


def stare(ce, lat=(1280,), piste=1):
	"""lat: the widths it may have. In the PC test they are the ones of televizor-proba.py, always 1280: there this row says only that the picture has reached the
	television, that the channel has its sound tracks and that its clock has begun."""
	s = nav.getCurrentService()
	i = s and s.info()
	if not i:
		e(ce, False, "no service")
		return
	a = s.audioTracks()
	x = (i.getName(), i.getInfo(I.sVideoWidth), i.getInfo(I.sVideoHeight), i.getInfo(I.sFrameRate), a.getNumberOfTracks() if a else 0, pozitie())
	e(ce + ": size, tracks, clock", x[1] in lat and x[4] == piste and x[5] > 0, "%s %dx%d %d, %d sound tracks, at %.1f s" % x)


tine = {}
def pornit(k): tine[k] = (time.monotonic(), pozitie())
def merge(k, ce, jos=0.9, sus=1.1):
	t, p = tine[k]
	v = (pozitie() - p) / (time.monotonic() - t)
	e(ce, p > 0 and jos < v < sus, "%.2f -> %.2f s, x%.2f" % (p, pozitie(), v))


def sunet(n):
	a = nav.getCurrentService().audioTracks()
	r = a.selectTrack(n)
	spune("track %d chosen: %r, now %d, %s" % (n, r, a.getCurrentTrack(), a.getTrackInfo(n).getDescription() + " " + a.getTrackInfo(n).getLanguage()))


def subtitrare():
	b = InfoBar.instance
	s = b.getCurrentServiceSubtitle()
	l = s and s.getSubtitleList() or []
	spune("subtitles: %r" % (l,))
	e("the film has a subtitle in its list", len(l) == 1 and "ro" in repr(l))
	if l:
		b.setSelectedSubtitle(l[0])
		b.setSubtitlesEnable(True)


def lista(da):
	if da:
		InfoBar.instance.openServiceList()
	elif session.current_dialog is not InfoBar.instance:
		session.current_dialog.cancel()


def primul():
	"""an internet channel, with whatever size the network gives now"""
	s = nav.getCurrentService()
	lat = s and s.info() and s.info().getInfo(I.sVideoWidth) or -1
	e("the first channel plays", lat > 0 and pozitie() > 0, "%d wide, at %.1f s" % (lat, pozitie()))


def mpeg2():
	"""plays where the television has the decoder, is refused with its name where it does not"""
	refuzat = any(x in ("evUser+10", "evUser+11", "evUser+12") for x in vazute[-8:])
	e("MPEG-2: %s" % ("refused with its name" if refuzat else "plays"), refuzat or 2 < pozitie() < 8, "%.1f s, %r" % (pozitie(), vazute[-6:]))


pasi[:] = [
	(1, lambda: spune("begin, the first channel of the list")),
	(8, primul),
	(0, lambda: nav.playService(ref(B + "viu.m3u8", "Viu"))),
	(7, lambda: stare("a live channel")),
	(0, lambda: pornit("viu")),
	(4, lambda: merge("viu", "the live channel runs")),
	(0, lambda: lista(True)),
	(3, lambda: spune("PHOTO lista")),
	(4, lambda: lista(False)),
	(2, lambda: nav.playService(ref(B + "cinci/cinci.m3u8", "Cinci"))),
	(9, lambda: stare("five qualities", (640, 960, 1280, 1920))),
	(0, lambda: pornit("cinci")),
	(15, lambda: merge("cinci", "runs over the change of quality")),
	(0, lambda: spune("PHOTO cinci")),
	(2, lambda: nav.playService(ref(B + "film.mkv", "Film"))),
	(6, lambda: stare("a film", piste=2)),
	(0, lambda: subtitrare()),
	(3, lambda: spune("PHOTO subtitrare")),
	(3, lambda: sunet(1)),
	(2, lambda: pornit("pista")),		# the image jumps to the same place, so that the other sound is heard at once
	(4, lambda: merge("pista", "the picture goes on under the other sound")),
	(0, lambda: e("the other track is the current one", nav.getCurrentService().audioTracks().getCurrentTrack() == 1)),
	(0, lambda: nav.getCurrentService().pause().pause()),
	(1, lambda: pornit("pauza")),
	(2, lambda: merge("pauza", "pause", -0.05, 0.05)),
	(0, lambda: nav.getCurrentService().pause().unpause()),
	(2, lambda: pornit("reluat")),
	(3, lambda: merge("reluat", "goes on after the pause")),
	(0, lambda: nav.getCurrentService().seek().seekTo(40 * 90000)),
	(4, lambda: e("a jump to 40 s", 40 < pozitie() < 47, "%.1f" % pozitie())),
	(0, lambda: pornit("salt")),
	(3, lambda: merge("salt", "runs after the jump")),
	(0, lambda: nav.playService(ref(B + "hevc_eac3.ts", "HEVC"))),
	(6, lambda: e("HEVC and E-AC-3 plays, or is refused with its name", 3 < pozitie() < 9 or any(x in ("evUser+10", "evUser+11", "evUser+12") for x in vazute[-8:]),
		"%.1f s, %r" % (pozitie(), vazute[-6:]))),
	(0, lambda: spune("PHOTO hevc")),
	(1, lambda: nav.playService(ref(B + "intretesut.ts", "1080i"))),
	(7, lambda: stare("1080i with AC-3 5.1", (1280 if os.environ.get("HDS_TELEVIZOR_FALS") else 1920,))),		# televizor-proba.py says one size for all
	(0, lambda: spune("PHOTO intretesut")),
	(3, lambda: nav.playService(ref(B + "mpeg2_mp2.ts", "MPEG-2"))),
	(5, mpeg2),
	(1, lambda: spune("PHOTO mpeg2")),
	(3, lambda: nav.playService(ref(B + "viu.m3u8", "Viu"))),
	(6, lambda: pornit("dupa")),
	(3, lambda: merge("dupa", "a good channel plays after the refused one")),
	(0, lambda: spune("%d of %d" % (rez[0], sum(rez)))),
	(0, lambda: spune("DONE")),
]


def urmatorul():
	if not pasi:
		return
	_s, f = pasi.pop(0)
	try:
		f()
	except Exception as x:
		e("step", False, repr(x))
	if pasi:
		ceas.start(max(50, int(pasi[0][0] * 1000)), True)


ceas = session.hdsProbaCeas = eTimer()
ceas.callback.append(urmatorul)
ceas.start(1000, True)
