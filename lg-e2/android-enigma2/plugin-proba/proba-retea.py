# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""TNR2512A: what a person does with a receiver of the house, done by the Enigma2 of the application itself (HDS_PROBA, TUNER=1 in proba-enigma2.sh): Tuner settings, OK on the
receiver, its channels play, the list and the guide are there, the receiver is busy, its address changes. The receiver is receptor-fals.py; only the search in the network is
pretended (there is no mDNS in the test). Every line begins with [canal]."""
import time
from urllib.request import urlopen

from enigma import eEPGCache, eServiceCenter, eServiceReference, eTimer, iServiceInformation as I
from Components.config import config
from Plugins.SystemPlugins.HdsAndroid import retea
from Screens.InfoBar import InfoBar

ADR = "127.0.0.2:8001"
nav, rez = session.nav, [0, 0]
BBC, BR, ARTE = "1:0:1:189D:7FD:2:11A0000:0:0:0:", "1:0:19:2855:401:1:C00000:0:0:0:", "1:0:19:201:2:20FA:EEEE0000:0:0:0:"
retea.caut = lambda: (time.sleep(1), [{"nume": "Receptorul din sufragerie", "ip": "127.0.0.2", "web": ADR, "url": "http://" + ADR, "model": "Fals Unu 4K", "tunere": [{"tip": "DVB-S2"}, {"tip": "DVB-C"}]}])[1]


def spune(t):
	print("[canal] %s" % t)


def e(ce, cond, spus=""):
	rez[0 if cond else 1] += 1
	spune("%s %s %s" % ("   ok" if cond else "WRONG", ce, spus))


r, ecran = retea.leaga.retea, {}


def deschide():
	from Screens.Satconfig import NimSelection
	from Screens.Menu import Menu
	Menu._runScreenGata.__globals__["listaTunerelor"]()		# as the menu does before this screen
	r.cand = None
	ecran["d"] = session.open(NimSelection)
	spune("rows while it searches: %r" % ([x[:3] for x in ecran["d"].list],))


def randuri():
	l = ecran["d"].list
	x = [x for x in l if x[0] == "hds_retea"]
	e("Tuner settings shows the receiver by its name, with its tuners", len(x) == 1 and x[0][1] == "Receptorul din sufragerie" and "DVB-S2, DVB-C" in x[0][2], repr([x[:3] for x in l]))


def ok():
	d = ecran["d"]
	d["nimlist"].setIndex(next(k for k, x in enumerate(d.list) if x[0] == "hds_retea"))
	d.okbuttonClick()


def mesaj():
	d = session.current_dialog
	t = getattr(d, "text", "")
	e("one OK brings the channels, and it says how many", type(d).__name__ == "MessageBox" and " 4 " in " %s " % t, repr(t))


def inchide():
	for _k in range(4):
		if session.current_dialog is not InfoBar.instance:
			session.current_dialog.close()


def canal(ref, ce, inalt=0):
	s = nav.getCurrentService()
	i = s and s.info()
	acum = nav.getCurrentlyPlayingServiceReference()
	x = i and (i.getName(), i.getInfo(I.sVideoWidth), i.getInfo(I.sVideoPID), i.getInfoString(I.sServiceref))
	e(ce, bool(x) and x[1] > 0 and acum and acum.toString().startswith(ref), "%r, %s" % (x, acum and acum.toString()))


def lista():
	c = eServiceCenter.getInstance()
	b = c.list(eServiceReference('1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.tv" ORDER BY bouquet')).getContent("SN", True)
	e("its lists are first, the person's own stay", [x[1] for x in b][:2] == ["Favorite & altele", "HD"] and len(b) >= 3, repr([x[1] for x in b]))
	x = c.list(eServiceReference(b[0][0])).getContent("SN", True)
	e("the channels have their names", [n for _r, n in x][:3] == ["BBC 1 London", "Germania", "BR Süd HD"], repr(x))
	e("the setting of the image has it: every channel without a tuner comes from there", config.usage.hds_tuner_rezerva.value == "http://" + ADR, config.usage.hds_tuner_rezerva.value)


def ghid(ref, ce, cat):
	v = eEPGCache.getInstance().lookupEvent(["TBD", (ref, 0, -1, 1200)]) or []
	e(ce, len([x for x in v if x and x[0]]) >= cat, "%d, %r" % (len(v), v[:2]))


def ocupat(da):
	urlopen("http://%s/web/proba?ocupat=%d" % (ADR, da), timeout=5).read()


def refuz():
	from Components import HdsTunerRezerva as Z
	t = Z.diagnostic(BR and nav.getCurrentlyPlayingServiceReference(), nav.getCurrentService())
	e("a busy receiver is told in the image's own words", bool(t), repr(t))


def mutat():
	r.ales.update(ip="127.0.0.9", url="http://127.0.0.9:1")
	r.rezerva("http://127.0.0.9:1")
	r.verifica()


pasi = [
	(1, deschide),
	(3, randuri),
	(0, lambda: spune("PHOTO tunere")),
	(1, ok),
	(4, mesaj),
	(0, lambda: spune("PHOTO adus")),
	(1, inchide),
	(12, lambda: canal(BBC, "its first channel plays by itself")),
	(0, lista),
	(0, lambda: ghid(ARTE, "now and next of a channel of the list that was not opened yet", 2)),
	(0, lambda: ghid(BBC, "all the guide of the channel that is watched", 10)),
	(0, lambda: InfoBar.instance.openServiceList()),
	(2, lambda: e("OK opens the imported bouquet on screen", "userbouquet.hdsretea.00.tv" in session.current_dialog.getRoot().getPath())),
	(0, lambda: spune("PHOTO lista")),
	(1, inchide),
	(0, lambda: nav.playService(eServiceReference(BR))),
	(12, lambda: canal(BR, "another channel, of another frequency")),
	(0, lambda: spune("PHOTO canal")),

	(0, lambda: ocupat(1)),
	(1, lambda: nav.playService(eServiceReference(BBC))),
	(8, refuz),
	(0, lambda: ocupat(0)),
	(0, mutat),
	(5, lambda: e("another address of the same receiver is found by itself", r.ales["ip"] == "127.0.0.2" and config.usage.hds_tuner_rezerva.value == "http://" + ADR, repr(r.ales.get("url")))),
	(0, lambda: nav.playService(eServiceReference(BBC))),
	(12, lambda: canal(BBC, "and the channels play again")),
	(1, lambda: spune("%d good, %d wrong" % tuple(rez))),
	(0, lambda: spune("DONE")),
]


def urmator():
	if not pasi:
		return
	d, f = pasi.pop(0)

	def fa():
		try:
			f()
		except Exception as x:
			import traceback
			e("a step", False, repr(x) + traceback.format_exc().replace("\n", " | ")[-400:])
		urmator()
	ceas.callback[:] = [fa]
	ceas.start(max(10, int(d * 1000)), True)


ceas = eTimer()
session.probaRetea = (ceas, urmator)
urmator()
