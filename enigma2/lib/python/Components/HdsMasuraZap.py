# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMasuraZap.py: how long, on the enigma2 thread, each Python step of a channel change on TV takes.
#
# At each Navigation.playService it is measured, for FEREASTRA_S seconds from the beginning:
# - zap steps: parental control, stopping the old service (with evEnd) and zap extensions, pnav.playService (everything
#   called synchronously: evStart, tuning, evTunedIn, starting the decoder from cached PIDs, evUpdatedInfo) and the
#   entire playService;
# - each service event listener: those in Navigation.event (dispatchEvent) and, separately, those in ServiceEventTracker
#   (screens), aggregated by event. After the window, the
# zap is written in a row in FILE (in /tmp, i.e., in memory; last SAVED zaps), with listeners that took at least
# PRAG_MS. This is how it is seen on the receiver, without profiling and without rebooting, which Python task sits between
# the key and the decoder startup. Clock:
# time.monotonic(); "t0" in the row links to /proc/uptime (same clock as long as not Deep standby), and through it
# to the decoder clock (/proc/msp/syncNN, Systime).
# Cost: two clock reads per listener, only in the window; writing, one per zap, after the window (eTimer).
# The module imports nothing from enigma on load (tests on PC).

import os
import time

FISIER = "/tmp/hds-zap-timpi.txt"
FEREASTRA_S = 3.0
PASTRATE = 120
PRAG_MS = 3.0
CEI_MAI_MULTI = 12

_ceas = time.monotonic


def _ms(s):
	return int(round(s * 1000.0))


def numeAscultator(f):
	"""Short name of a function or method: module:Class.method."""
	try:
		sine = getattr(f, "__self__", None)
		fn = getattr(f, "__func__", f)
		nume = getattr(fn, "__qualname__", None) or getattr(fn, "__name__", None) or type(f).__name__
		if sine is not None and not isinstance(sine, type):
			nume = "%s.%s" % (type(sine).__name__, getattr(fn, "__name__", nume))
		modul = (getattr(fn, "__module__", "") or "").rsplit(".", 1)[-1]
		return "%s:%s" % (modul, nume) if modul else nume
	except Exception:
		return "?"


_NUME_EV = {}


def numeEveniment(ev):
	if not _NUME_EV:
		try:
			from enigma import iPlayableService
			for n in dir(iPlayableService):
				if n.startswith("ev"):
					v = getattr(iPlayableService, n)
					if isinstance(v, int):
						_NUME_EV.setdefault(v, n)
		except Exception:
			pass
	return _NUME_EV.get(ev, "ev%s" % (ev,))


class Zap(object):
	"""Measurement of a zap: steps (name, start, duration) and listeners {(event, function): duration}."""

	def __init__(self, ref, t0):
		# Path and name may contain addresses with private parameters.
		parti = ref.split(":", 10)
		self.ref = ":".join(parti[:10]) + ":[cale]" if len(parti) > 10 and parti[10] else ref
		self.t0 = t0
		self.pasi = []
		self.nav = {}          # (ev, f) -> seconds, listeners from Navigation.event
		self.ecrane = {}       # (ev, f) -> seconds, listeners from ServiceEventTracker
		self.ev_total = {}     # ev -> seconds, entire event dispatchEvent
		self.ev_in = []        # (start, duration) of each dispatchEvent, for the Python in pnav.playService

	def rand(self):
		"""Row written to FILE."""
		parti = ["zap t0=%.3f ref=%s" % (self.t0, self.ref)]
		pasi = []
		for nume, inceput, durata in self.pasi:
			text = "%s %d" % (nume, _ms(durata))
			if nume == "pnav.playService":
				py = sum(d for i, d in self.ev_in if inceput <= i < inceput + durata)
				text += " (Python in el %d)" % _ms(py)
			pasi.append(text)
		parti.append(", ".join(pasi) or "-")
		parti.append(", ".join("%s %d" % (numeEveniment(ev), _ms(s)) for ev, s in sorted(self.ev_total.items(),
			key=lambda x: -x[1])) or "-")
		for eticheta, harta in (("nav", self.nav), ("ecrane", self.ecrane)):
			mari = sorted(((s, ev, f) for (ev, f), s in harta.items() if s * 1000.0 >= PRAG_MS), key=lambda x: -x[0])
			if mari:
				parti.append("%s: %s" % (eticheta, ", ".join("%s/%s %d" % (numeEveniment(ev), numeAscultator(f), _ms(s))
					for s, ev, f in mari[:CEI_MAI_MULTI])))
		return " | ".join(parti)


class Masura(object):
	def __init__(self, fisier=FISIER):
		self.fisier = fisier
		self.zap = None
		self.randuri = []
		self.timer = None

	def activ(self):
		z = self.zap
		return z is not None and _ceas() - z.t0 < FEREASTRA_S

	def incepe(self, ref):
		"""A new zap starts now (Navigation.playService); the previous one, if not written, is written now."""
		if self.zap is not None:
			self.scrie()
		self.zap = Zap(ref, _ceas())
		try:
			if self.timer is None:
				from enigma import eTimer
				self.timer = eTimer()
				self.timer.callback.append(self.scrie)
			self.timer.start(int(FEREASTRA_S * 1000) + 100, True)
		except Exception:
			self.timer = None

	def pas(self, nume, inceput, durata):
		if self.zap is not None:
			self.zap.pasi.append((nume, inceput, durata))

	def eveniment(self, ev, inceput, durata):
		z = self.zap
		if z is not None:
			z.ev_total[ev] = z.ev_total.get(ev, 0.0) + durata
			z.ev_in.append((inceput, durata))

	def ascultator(self, ev, f, durata, ecran=False):
		z = self.zap
		if z is not None:
			harta = z.ecrane if ecran else z.nav
			cheie = (ev, f)
			harta[cheie] = harta.get(cheie, 0.0) + durata

	def scrie(self):
		"""The current zap enters FILE (last SAVED rows, written in full: .new and os.replace). Do not discard."""
		z, self.zap = self.zap, None
		if z is None:
			return
		try:
			self.randuri.append(z.rand())
			del self.randuri[:-PASTRATE]
			nou = self.fisier + ".nou"
			with open(nou, "w", encoding="utf-8") as f:
				f.write("# timpii zap-urilor pe firul enigma2, ms (Components/HdsMasuraZap.py); cel mai nou la sfarsit\n")
				f.write("\n".join(self.randuri) + "\n")
			os.replace(nou, self.fisier)
		except Exception as e:
			print("[HdsMasuraZap] scrierea: %r" % (e,))


masura = Masura()
