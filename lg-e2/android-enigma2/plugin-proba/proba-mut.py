# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""In a whole Enigma2 (HDS_PROBA = this file): four kinds of dead channels say it on the screen in time and as long as they are black, one that is slow but alive says
nothing; then the keys of a television remote.   PROBA=proba-mut.py bash sistem/proba-enigma2.sh WORK"""
import os
import socket
import threading
import time

from enigma import eActionMap, eServiceReference, eTimer
from Screens.InfoBar import InfoBar

nav, rez, bara = session.nav, [0, 0], InfoBar.instance
VIU = "http%3a//127.0.0.1%3a18099/viu.m3u8"		# canale-proba.py on this PC


def spune(t):
	print("[canal] %s" % t)


def e(ce, cond, spus=""):
	rez[0 if cond else 1] += 1
	spune("%s %s %s" % ("   ok" if cond else "WRONG", ce, spus))


def adresa():
	"""of this computer in its own network: 127.0.0.1 has a meaning of its own for the image (its relay, its extensions)"""
	s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
	s.connect(("192.0.2.1", 9))
	return s.getsockname()[0]


def tacut(s, intarzie):
	"""takes the call and says nothing; with intarzie: after so many seconds sends the player to the good channel; -1: at once, that there is no such thing"""
	while True:
		c, _a = s.accept()
		tinute.append(c)
		if intarzie:
			def raspunde(c=c):
				time.sleep(max(0, intarzie))
				try:
					c.recv(4096)
					c.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n" if intarzie < 0 else b"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1:18099/viu.m3u8\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
					c.close()
				except OSError:
					pass
			threading.Thread(target=raspunde, daemon=True).start()


tinute = []
porturi = {}
for n, d in (("tacut", 0), ("incet", 5), ("lipsa", -1)):
	s = socket.socket()
	s.bind(("0.0.0.0", 0))
	s.listen(8)
	porturi[n] = s.getsockname()[1]
	threading.Thread(target=tacut, args=(s, d), daemon=True).start()
s = socket.socket()
s.bind(("0.0.0.0", 0))
porturi["inchis"] = s.getsockname()[1]
s.close()
IP = adresa()
MOARTE = (("a name that does not exist", "http%3a//nu-exista.hdsatelit.invalid/index.m3u8"), ("a closed door", "http%3a//" + IP + "%3a" + str(porturi["inchis"]) + "/index.m3u8"),
	("an address that is no longer there", "http%3a//" + IP + "%3a" + str(porturi["lipsa"]) + "/index.m3u8"), ("a server that says nothing", "http%3a//" + IP + "%3a" + str(porturi["tacut"]) + "/index.m3u8"))
acum = {}


def reda(nume, adr):
	acum.clear()
	nav.playService(eServiceReference("4097:0:1:E2A9:1:1:0:0:0:0:%s:%s" % (adr, nume)))
	acum.update(nume=nume, t=time.monotonic(), scris=[], rand=None)
	e("%s: nothing of the channel before is on the screen" % nume, "MESSAGE" not in vede(), vede())


def vede():
	"""what stands on the screen now: the message in the middle, the loading window, a window in front"""
	leg, f = bara.hdsEcranNegru, getattr(bara.hdsIptvRedare[0], "ecran", None)
	r = []
	if leg.vizibil:
		r.append("MESSAGE %s | %s" % (leg.ecran["titlu"].getText(), leg.ecran["text"].getText()))
	if f is not None and f.vizibil:
		r.append("LOADING")
	if session.current_dialog is not bara:
		r.append("WINDOW %s %s" % (type(session.current_dialog).__name__, str(getattr(session.current_dialog, "text", ""))[:120]))
	if getattr(bara, "shown", False):
		r.append("BAR")
	return " + ".join(r).replace("\n", " / ") or "NOTHING"


def bate():
	"""four times a second: when what is on the screen changes"""
	if acum:
		x = vede()
		if x != acum["rand"]:
			acum["rand"] = x
			acum["scris"].append((time.monotonic() - acum["t"], x))
			spune("%s, %.1f s: %s" % (acum["nume"], time.monotonic() - acum["t"], x))


def judeca(nume, cat):
	m = [t for t, x in acum["scris"] if "MESSAGE" in x]
	e("%s: said on the screen" % nume, m and m[0] <= cat and "MESSAGE" in vede(), "%s; now %s" % (m[:1], vede()))
	if not m:
		from Plugins.SystemPlugins.HdsAndroid import mut
		spune("%r %r" % (mut._stare, getattr(bara.hdsEcranNegru.urm, "_ultima", None)))


def curata():
	d = session.current_dialog
	if d is not bara:
		d.close()


def tasta(cod, *semne):
	for s in semne:
		eActionMap.getInstance().keyPressed("dreambox advanced remote control (native)", cod, s)


def fata(ce, clasa):
	d = type(session.current_dialog).__name__
	e(ce, d in clasa.split("|"), d)


def pornirea():
	pasi_ = open("/run/hds-bara-pornire/pasi").read().split("\n")
	e("Enigma2 has written its steps for the bar of the start", len(pasi_) > 20 and any("HdsEtapa:" in x for x in pasi_), "%d" % len(pasi_))
	e("and the sign of its first window", os.path.exists("/run/hds-primul-ecran"))


def raspunde(da):
	if type(session.current_dialog).__name__ == "MessageBox":		# never close the bar itself: Enigma2 would end
		session.current_dialog.close(da)


def intreaba():
	d = session.current_dialog
	e("Back with nothing on the screen asks", type(d).__name__ == "MessageBox" and "HD Satelit" in str(d.text), "%s %s" % (type(d).__name__, getattr(d, "text", "")))
	spune("PHOTO intrebare")


pasi = [(0, pornirea)]
for i, (n, a) in enumerate(MOARTE):
	pasi += [(1, lambda n=n, a=a: reda(n, a)), (13, lambda n=n: judeca(n, 11.5)), (0, lambda i=i: spune("PHOTO mut%d" % i))]
pasi += [(45, lambda: judeca("the last one, after a minute", 11.5)), (0, curata), (1, lambda: reda("Viu", VIU)), (9, lambda: e("a good channel after it: no message", "MESSAGE" not in vede(), vede())),
	(0, lambda: reda("slow but alive", "http%3a//" + IP + "%3a" + str(porturi["incet"]) + "/index.m3u8")),
	(16, lambda: e("slow but alive: never a message", not any("MESSAGE" in x for _t, x in acum["scris"]), "%r" % acum["scris"])), (0, acum.clear)]
pasi += [(8, lambda: tasta(352, 0, 1)), (3, lambda: fata("OK opens the list", "ChannelSelection")), (0, curata), (2, lambda: tasta(352, 0)), (1, lambda: tasta(352, 2, 2, 1)),
	(3, lambda: fata("OK held opens the menu", "MainMenu|Menu")), (0, lambda: spune("PHOTO meniu")), (1, curata), (2, lambda: tasta(395, 0, 1)), (3, lambda: fata("LIST opens the list", "ChannelSelection")), (0, curata),
	(9, lambda: tasta(358, 0, 1)), (1, lambda: e("(i) shows the bar", session.current_dialog is bara and bara.shown, vede())), (9, lambda: tasta(358, 0, 2, 2, 3, 1)),
	(4, lambda: e("(i) held opens the guide", session.current_dialog is not bara, vede())), (0, lambda: spune("PHOTO ghid")), (0, curata), (2, lambda: tasta(174, 0, 1)), (3, lambda: e("Back hides the bar that (i) has fixed, without a question", vede() == "NOTHING", vede())), (0, lambda: tasta(174, 0, 1)), (2, intreaba),
	(1, lambda: raspunde(False)), (2, lambda: tasta(174, 0, 1)), (2, lambda: raspunde(True)), (2, lambda: e("the bar is in front again", session.current_dialog is bara))]
pasi += [(0, lambda: spune("%d of %d" % (rez[0], sum(rez)))), (0, lambda: spune("DONE"))]


def urmatorul():
	_s, f = pasi.pop(0)
	try:
		f()
	except Exception as x:
		e("step", False, repr(x))
	if pasi:
		ceas.start(max(50, int(pasi[0][0] * 1000)), True)


ceas, ochi = eTimer(), eTimer()
session.hdsProbaCeas = (ceas, ochi)
ceas.callback.append(urmatorul)
ochi.callback.append(bate)
ochi.start(250)
ceas.start(6000, True)
