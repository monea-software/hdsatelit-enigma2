# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""One channel left on for minutes, as a person does (HDS_PROBA = this file): the first channel of the list, or HDS_CANAL. Every 5 s: does the clock go, at its speed?
   PROBA=proba-minute.py HDS_MINUTE=5 bash sistem/proba-enigma2.sh WORK"""
import ctypes
import os
import sys
import time

from enigma import eServiceReference, eTimer, iPlayableService

nav, minute = session.nav, float(os.environ.get("HDS_MINUTE") or 5)
nume = {getattr(iPlayableService, n): n for n in dir(iPlayableService) if n.startswith("ev") and isinstance(getattr(iPlayableService, n), int) and n != "evUser"}
s = {"t0": None, "t": 0, "p": -1, "stat": 0, "cel": 0, "rand": 0}


def spune(t):
	print("[canal] %s" % t)


def eveniment(ev):
	n = nume.get(ev, str(ev))
	if n in ("evEOF", "evSOF", "evTuneFailed", "evStopped", "evEnd") or ev >= iPlayableService.evUser:
		spune("event %s" % n if ev < iPlayableService.evUser else "event evUser+%d" % (ev - iPlayableService.evUser))


def pozitie():
	x = nav.getCurrentService()
	k = x and x.seek()
	p = k and k.getPlayPosition()
	return p[1] / 90000.0 if p and not p[0] else -1


def memorie():
	return " ".join("%s %d" % (l.split(":")[0], int(l.split()[1]) >> 10) for l in open("/proc/self/status") if l.startswith(("VmRSS", "RssAnon")))


class Mallinfo2(ctypes.Structure):
	_fields_ = [(n, ctypes.c_size_t) for n in ("arena", "ordblks", "smblks", "hblks", "hblkhd", "usmblks", "fsmblks", "uordblks", "fordblks", "keepcost")]


def inauntru():
	"""what the program itself holds: C memory in use, C memory kept free, blocks of Python, threads, open files"""
	f = ctypes.CDLL(None).mallinfo2
	f.restype = Mallinfo2
	m = f()
	return "C in use %.1f + %.1f big, kept free %.1f MB, Python %d blocks, %d threads, %d files" % (m.uordblks / 2 ** 20, m.hblkhd / 2 ** 20, m.fordblks / 2 ** 20,
		sys.getallocatedblocks(), len(os.listdir("/proc/self/task")), len(os.listdir("/proc/self/fd")))


def vezi():
	t, p = time.monotonic(), pozitie()
	if s["t0"] is None:
		if p > 0:
			s.update(t0=t, t=t, p=p)
			spune("the channel runs, at %.1f s; %s MB" % (p, memorie()))
		elif t - inceput > 60:
			spune("WRONG the channel has not started in 60 s")
			return spune("DONE")
		return ceas.start(1000, True)
	v = (p - s["p"]) / (t - s["t"])
	if not 0.9 < v < 1.1:
		s["stat"] += t - s["t"]
		s["cel"] = max(s["cel"], (t - s["t"]) * (1 - v))
		spune("at %.0f s: x%.2f, %.1f -> %.1f s" % (t - s["t0"], v, s["p"], p))
	s.update(t=t, p=p)
	s["rand"] += 1
	if s["rand"] % 12 == 0:
		spune("minute %d: at %.1f s; %s MB; %s" % (s["rand"] // 12, p, memorie(), inauntru()))
	if t - s["t0"] > minute * 60:
		tot = t - s["t0"]
		spune("%s %.0f s on the channel, %.0f s of them not at speed, the longest break %.1f s" % ("   ok" if s["stat"] == 0 else "WRONG", tot, s["stat"], s["cel"]))
		return spune("DONE")
	ceas.start(5000, True)


nav.event.append(eveniment)
if os.environ.get("HDS_CANAL"):
	nav.playService(eServiceReference(os.environ["HDS_CANAL"]))
else:		# started before the network was asked for the first time: once more, as a person who presses OK
	r = nav.getCurrentlyPlayingServiceReference()
	nav.playService(r, forceRestart=True) if r else None
inceput, ceas = time.monotonic(), eTimer()
session.hdsProbaCeas = ceas
ceas.callback.append(vezi)
ceas.start(1000, True)
