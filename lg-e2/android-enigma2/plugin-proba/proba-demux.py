# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""TNR2512A: a channel of another receiver (type 1 with an http address) through our own demultiplexer (tuner.so), done by the Enigma2 of the application itself: picture, both
sounds, guide from the stream, subtitle, teletext, pause and way back. Run by HDS_PROBA (proba-enigma2.sh, TUNER=1); every line begins with [canal]."""
import time

from enigma import eEPGCache, eServiceReference, eTimer, iPlayableService, iServiceInformation as I
from Components.config import config
from Screens.InfoBar import InfoBar

ADR = "http%3a//127.0.0.1%3a18001/"
nav, rez, vazute = session.nav, [0, 0], []
nume = {getattr(iPlayableService, n): n for n in dir(iPlayableService) if n.startswith("ev") and isinstance(getattr(iPlayableService, n), int) and n != "evUser"}


def spune(t):
	print("[canal] %s" % t)


def e(ce, cond, spus=""):
	rez[0 if cond else 1] += 1
	spune("%s %s %s" % ("   ok" if cond else "WRONG", ce, spus))


def eveniment(ev):
	n = nume.get(ev, str(ev))
	vazute.append(n)
	if n not in ("evUpdatedInfo", "evUpdatedEventInfo"):
		spune("event " + n)


nav.event.append(eveniment)


def ref(sid, tsid, onid, n, tip=1):
	k = "1:0:%X:%X:%X:%X:11A0000:0:0:0:" % (tip, sid, tsid, onid)
	return eServiceReference("%s%s%s:%s" % (k, ADR, k.replace(":", "%3a"), n))


def pozitie():
	s = nav.getCurrentService()
	k = s and s.seek()
	p = k and k.getPlayPosition()
	return p[1] / 90000.0 if p and not p[0] else -1


def stare(ce, piste):
	s = nav.getCurrentService()
	i = s and s.info()
	a = s and s.audioTracks()
	x = i and (i.getName(), i.getInfo(I.sVideoWidth), i.getInfo(I.sVideoPID), i.getInfo(I.sAudioPID), i.getInfo(I.sPCRPID), i.getInfo(I.sTXTPID), a.getNumberOfTracks() if a else 0)
	e(ce + ": the picture, its size, the sounds", bool(x) and x[1] > 0 and x[6] >= piste, repr(x))
	if a:
		spune("sounds: %r" % ([(a.getTrackInfo(k).getDescription(), a.getTrackInfo(k).getLanguage()) for k in range(a.getNumberOfTracks())],))


def ghid(ce):
	s = nav.getCurrentService()
	i = s and s.info()
	v = [i.getEvent(k) for k in (0, 1)] if i else []
	e(ce + ": now and next from the stream", len(v) == 2 and all(v), repr([x and x.getEventName() for x in v]))


def titrare(fel, ce):
	b = InfoBar.instance
	s = b.getCurrentServiceSubtitle()
	l = s and s.getSubtitleList() or []
	spune("subtitles: %r" % (l,))
	x = next((x for x in l if x[0] == fel), None)
	e(ce + " is in the list", x is not None)
	if x:
		b.setSelectedSubtitle(x)
		b.setSubtitlesEnable(True)


tine = {}


def pornit(k):
	tine[k] = (time.monotonic(), pozitie())


def merge(k, ce, jos=0.85, sus=1.15):
	t, p = tine[k]
	v = (pozitie() - p) / (time.monotonic() - t)
	e(ce, p >= 0 and jos < v < sus, "%.2f -> %.2f s, x%.2f" % (p, pozitie(), v))


def derulare(ce):
	s = nav.getCurrentService()
	t = s and s.timeshift()
	if not t:
		return e("time shift is offered", False, repr(t))
	if ce == "start":
		e("time shift starts", not t.startTimeshift(), t.getTimeshiftFilename())
	elif ce == "pauza":
		t.activateTimeshift()
		spune("in pause: %s, file %s" % (t.isTimeshiftActive(), t.getTimeshiftFilename()))


def pauza(da):
	p = nav.getCurrentService().pause()
	return p.pause() if da else p.unpause()


pasi = [
	(1, lambda: spune("demux: %r" % (__import__("os").path.exists("/dev/dvb/adapter0/demux0"),))),
	(0, lambda: nav.playService(ref(6301, TSID, ONID, "BBC 1"))),
	(14, lambda: stare("an SD channel", 2)),
	(0, lambda: ghid("an SD channel")),
	(0, lambda: titrare(0, "a DVB subtitle")),
	(12, lambda: spune("PHOTO subtitrare")),
	(0, lambda: titrare(1, "teletext")),
	(12, lambda: spune("PHOTO teletext")),
	(0, lambda: InfoBar.instance.setSubtitlesEnable(False)),
	(0, lambda: spune("second sound: %r" % (nav.getCurrentService().audioTracks().selectTrack(1),))),
	(5, lambda: e("the second sound is the current one", nav.getCurrentService().audioTracks().getCurrentTrack() == 1)),
	(0, lambda: derulare("start")),
	(8, lambda: derulare("pauza")),
	(6, lambda: pauza(False)),
	(3, lambda: pornit("derulat")),
	(5, lambda: merge("derulat", "goes on after 6 s of pause, from the buffer")),
	(0, lambda: spune("PHOTO derulat")),
	(0, lambda: spune("seek -5 s: %r" % (nav.getCurrentService().seek().seekRelative(-1, 5 * 90000),))),
	(3, lambda: pornit("inapoi")),
	(5, lambda: merge("inapoi", "runs after the way back")),
	(0, lambda: nav.stopService()),
	(2, lambda: nav.playService(ref(10325, 1201, 1, "BR", 25))),
	(14, lambda: stare("an HD channel", 3)),
	(0, lambda: ghid("an HD channel")),
	(1, lambda: spune("%d good, %d wrong" % tuple(rez))),
	(0, lambda: spune("DONE")),
]
TSID, ONID = 2045, 2


def urmator():
	if not pasi:
		return
	d, f = pasi.pop(0)

	def fa():
		try:
			f()
		except Exception as x:
			e("a step", False, repr(x))
		urmator()
	ceas.callback[:] = [fa]
	ceas.start(max(10, int(d * 1000)), True)


ceas = eTimer()
session.probaDemux = (ceas, urmator)
urmator()
