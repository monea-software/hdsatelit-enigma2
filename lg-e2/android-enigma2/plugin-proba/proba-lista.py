# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The first list of a new installation in a whole Enigma2 (HDS_PROBA = this file): DW plays, the channels of the country come by themselves, one of them is started from the list.
   HDS_CANALE=1 HDS_TARA=RO PROBA=proba-lista.py bash sistem/proba-enigma2.sh WORK"""
import json
import os
import time

from enigma import eServiceCenter, eServiceReference, eTimer
from Screens.InfoBar import InfoBar

nav, rez, t0 = session.nav, [0, 0], time.monotonic()
FAV = '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.favourites.tv" ORDER BY bouquet'


def spune(t):
	print("[canal] %s" % t)


def e(ce, cond, spus=""):
	rez[0 if cond else 1] += 1
	spune("%s %s %s" % ("   ok" if cond else "WRONG", ce, spus))


def canale(ref):
	l = eServiceCenter.getInstance().list(eServiceReference(ref))
	return l.getContent("SN", True) if l else []


def pozitie():
	s = nav.getCurrentService()
	k = s and s.seek()
	p = k and k.getPlayPosition()
	return p[1] / 90000.0 if p and not p[0] else -1


inceput = len(canale(FAV))


def asteapta():
	if os.path.exists("/etc/enigma2/hdsandroid-canale.json") or time.monotonic() - t0 > 90:
		pasi.pop(0)
	ceas.start(1000, True)


def vazute():
	s = json.load(open("/etc/enigma2/hdsandroid-canale.json"))
	c = canale(FAV)
	e("the channels of the country have come by themselves", s["canale"] > 30 and len(c) == inceput + s["canale"], "%d after %d, %r, %.0f s after the first window" % (len(c), inceput, s["tara"], time.monotonic() - t0))
	e("DW still plays, and is the first", pozitie() > 0 and "DW" in c[0][1], "%s, %.1f s" % (c[0][1], pozitie()))
	e("all the countries in the second list", len(canale(FAV.replace("favourites", "legal_online_tv"))) > 500)
	spune("PHOTO mesaj-canale")


def deschide():
	InfoBar.instance.openServiceList()


def lista():
	d = session.current_dialog
	e("the list on the screen has them", type(d).__name__ == "ChannelSelection" and len(d.servicelist.getList() or []) > 30, type(d).__name__)
	spune("PHOTO lista-canale")


def randuri():
	d = session.current_dialog
	return [(x[0] if isinstance(x, tuple) else x) for x in d.servicelist.getList() or []]


def sateliti():
	"""the row "IPTV" in the list of the satellites: what is in it, and what OK on it opens"""
	d = session.current_dialog
	d.showSatellites()


def numeste(r):
	return r.getName() or r.getPath()[:60]


def iptv():
	d = session.current_dialog
	l = randuri()
	spune("the list of the satellites: %r" % [numeste(x) for x in l][:12])
	h = d.hdsAntetIptv()
	d.servicelist.setCurrent(h)
	c = d.servicelist.getCurrent()
	e("the row IPTV is there", c is not None and "hdsiptv" in c.getPath(), "%s; channels %d" % (c and numeste(c), d.hdsNumarIptv()))
	spune("PHOTO sateliti")
	d.channelSelected()


def dupaOk():
	l = randuri()
	spune("after OK on it: %s, %d rows: %r" % (type(session.current_dialog).__name__, len(l), [numeste(x) for x in l][:12]))
	e("OK on IPTV shows the internet bouquets", any("userbouquet.legal_online_tv.tv" in x.getPath() for x in l))
	spune("PHOTO dupa-iptv")


def canal():
	d = session.current_dialog
	d.setModeTv() if hasattr(d, "setModeTv") else None
	d.cancel()
	c = canale(FAV)[inceput + 1]
	spune("started: " + c[1])
	nav.playService(eServiceReference(c[0]))


pasi = [asteapta, (1, vazute), (4, deschide), (4, lista), (2, sateliti), (4, iptv), (4, dupaOk), (4, canal), (14, lambda: e("one of them plays", pozitie() > 2, "%.1f s" % pozitie())), (0, lambda: spune("%d of %d" % (rez[0], sum(rez)))), (0, lambda: spune("DONE"))]


def urmatorul():
	if pasi[0] is asteapta:
		return asteapta()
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
