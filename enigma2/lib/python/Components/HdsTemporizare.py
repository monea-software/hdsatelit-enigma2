# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTemporizare.py: timers and recordings set on a show from the guide, in a single place.
#
# Used by the second bar (Screens/SecondInfoBar.py, guide page: Green, Red, REC and menu on OK) and web
# interface (Plugins/Extensions/HdsWebControl/ghid_web.py). Same rules as the image guide
# (Screens/EpgSelection.py, timerAdd / finishedAdd): the timer receives margins from recording settings
# (parseEvent), preferred folder (preferredTimerPath) and, on overlap, it first tries shortening those that lengthen
# themselves (setAutoincreaseEnd), then reports the overlapped list.
#
# The show is given as a dictionary (Components/Converter/HdsCommon.ev_dict): id, begin, dur, name, short.
# Service as text reference. Nothing from here opens a screen, except pune_din_fereastra (TimerEntry,
# then overlay window); web uses only functions without windows. enigma2 imports are late, so the
# module loads also in PC tests (there RecordTimer and timer factory are given).

import time

REZULTAT_PUS = "pus"
REZULTAT_SUPRAPUS = "suprapus"
REZULTAT_EROARE = "eroare"


def _rt(rt=None):
	"""Navigation RecordTimer (NavigationInstance.instance.RecordTimer) or the one provided by tests."""
	if rt is not None:
		return rt
	import NavigationInstance
	return NavigationInstance.instance.RecordTimer


def _norm(sref):
	try:
		return ":".join(str(sref).strip().split(":")[:11]).lower()
	except Exception:
		return ""


def _ref_text(t):
	try:
		sr = getattr(t, "service_ref", None)
		ref = getattr(sr, "ref", sr)
		fn = getattr(ref, "toString", None)
		return _norm(fn() if fn is not None else ref)
	except Exception:
		return ""


# a zap timer has no duration: it belongs to the program starting at most that many seconds from it.
COMUTARE_S = 900


def cauta(sref, ev, rt=None):
	"""Timer set on event: same service and same id; when timer or event has no id, a recording whose
	interval covers the event middle or a switch starting near its beginning (COMUTARE_S).
	Repeated ones are not counted. None if not found."""
	me = _norm(sref)
	if not me or not ev:
		return None
	try:
		lista = list(_rt(rt).timer_list)
	except Exception:
		return None
	begin = int(ev.get("begin", 0))
	mijloc = begin + max(int(ev.get("dur", 0)), 0) // 2
	eid = ev.get("id", -1)
	for t in lista:
		try:
			if _ref_text(t) != me or getattr(t, "repeated", 0):
				continue
			teit = getattr(t, "eit", None)
			if teit is not None and eid is not None and int(eid) >= 0:
				# both have id: only the same id belongs to the program (times would also catch short neighbors).
				if int(teit) == int(eid):
					return t
				continue
			if getattr(t, "justplay", False):
				if abs(int(t.begin) - begin) <= COMUTARE_S:
					return t
			elif int(t.begin) <= mijloc <= int(t.end):
				return t
		except Exception:
			continue
	return None


def margini():
	"""(minutes before, minutes after) from recording settings; (0, 0) when missing."""
	try:
		from Components.config import config
		return int(config.recording.margin_before.value), int(config.recording.margin_after.value)
	except Exception:
		return 0, 0


def intrare(sref, ev, justplay=False, fabrica=None):
	"""New timer (not yet set) for program, with margins from settings and preferred folder. `fabrica`
	(probes) receives the same arguments as RecordTimerEntry."""
	inainte, dupa = margini()
	begin = int(ev["begin"]) - inainte * 60
	end = int(ev["begin"]) + max(int(ev.get("dur", 0)), 0) + dupa * 60
	nume = ev.get("name", "") or ""
	descriere = ev.get("short", "") or ""
	eid = ev.get("id", None)
	if eid is not None and int(eid) < 0:
		eid = None
	if fabrica is not None:
		return fabrica(sref, begin, end, nume, descriere, eid, justplay=justplay)
	from RecordTimer import RecordTimerEntry
	from ServiceReference import ServiceReference
	from Components.UsageConfig import preferredTimerPath
	return RecordTimerEntry(ServiceReference(sref), begin, end, nume, descriere, eid, justplay=justplay,
		checkOldTimers=True, dirname=preferredTimerPath())


def _anunta(r, t):
	"""RecordTimer.stateChanged: screens tracking timers via on_state_change (TV list, TimerEdit) are refreshed.
	record() and removeEntry() do not call it. Requested (anunta=True) by second bar and web guide; timer web
	page (temporizatoare_web.py) announces itself, so default remains there, without duplication."""
	try:
		r.stateChanged(t)
	except Exception as eroare:
		print("[HdsTemporizare] stateChanged: %s" % eroare)


def pune(intr, rt=None, anunta=False):
	"""Sets the timer. (REZULTAT_PUS, None) or (REZULTAT_SUPRAPUS, overlapping list); as in image guide, first
	shorten those that extend themselves."""
	r = _rt(rt)
	suprapuse = r.record(intr)
	if suprapuse is not None:
		for x in suprapuse:
			try:
				if x.setAutoincreaseEnd(intr):
					r.timeChanged(x)
			except Exception:
				continue
		suprapuse = r.record(intr)
	if suprapuse is not None:
		return REZULTAT_SUPRAPUS, suprapuse
	if anunta:
		_anunta(r, intr)
	return REZULTAT_PUS, None


def inregistreaza(sref, ev, justplay=False, rt=None, fabrica=None, anunta=True):
	"""Timer set directly, without window (Red on future event, web). (result, timer or list)."""
	try:
		intr = intrare(sref, ev, justplay=justplay, fabrica=fabrica)
		rez, suprapuse = pune(intr, rt, anunta=anunta)
	except Exception as eroare:
		print("[HdsTemporizare] nu s-a putut pune: %s" % eroare)
		return REZULTAT_EROARE, None
	if rez == REZULTAT_SUPRAPUS:
		return rez, suprapuse
	return rez, intr


def scoate(t, rt=None, anunta=False):
	"""Removes timer (like removeTimer from guide: no action at end). True if successful."""
	try:
		from RecordTimer import AFTEREVENT
		t.afterEvent = AFTEREVENT.NONE
	except Exception:
		pass
	try:
		r = _rt(rt)
		r.removeEntry(t)
	except Exception as eroare:
		print("[HdsTemporizare] nu s-a putut scoate: %s" % eroare)
		return False
	if anunta:
		_anunta(r, t)
	return True


def e_acum(ev, acum=None):
	"""Event is running now."""
	acum = time.time() if acum is None else acum
	try:
		return int(ev["begin"]) <= acum < int(ev["begin"]) + max(int(ev.get("dur", 0)), 1)
	except Exception:
		return False


def nume_scurt(t):
	"""Timer name for messages: event title and start time."""
	try:
		return "%s, %s" % (t.name, time.strftime("%H:%M", time.localtime(int(t.begin))))
	except Exception:
		return getattr(t, "name", "") or ""


def pune_din_fereastra(session, sref, ev, la_final):
	"""Green on guide: timer window (TimerEntry; choose recording or switch), then, on
	overlap, overlap window. `la_final(pus)` is called once, at the end."""
	from Screens.TimerEntry import TimerEntry
	from Screens.TimerEdit import TimerSanityConflict

	def dupa_suprapunere(raspuns):
		dupa_fereastra(raspuns)

	def dupa_fereastra(raspuns):
		if not raspuns or not raspuns[0]:
			la_final(False)
			return
		intr = raspuns[1]
		try:
			rez, suprapuse = pune(intr, anunta=True)
		except Exception as eroare:
			print("[HdsTemporizare] nu s-a putut pune: %s" % eroare)
			la_final(False)
			return
		if rez == REZULTAT_SUPRAPUS:
			session.openWithCallback(dupa_suprapunere, TimerSanityConflict, suprapuse)
			return
		la_final(True)

	session.openWithCallback(dupa_fereastra, TimerEntry, intrare(sref, ev))
