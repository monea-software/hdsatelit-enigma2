# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsGhidGrila: graphic TV guide logic (channel x hours grid), same for the TV screen
# (Screens/HdsGhidGrafic.py) and for the web page (HdsWebControl/ghid_web.py, /guide?view=grid). Written from scratch
# (Eduard's decision, 26.11.2026: what belonged to Dream plugins is rewritten, nothing copied).
#
# How it remains fast on weak receivers (ZGEMMA H8, Vu+ Solo SE):
#   - the guide is read from the image EPG cache (eEPGCache) with a SINGLE lookupEvent call for all requested
#     channels and a time window (C++: startTimeQuery on each channel, only broadcasts in the window);
#   - only the channels that are visible (one page of rows) and a window twice as wide as the visible area are requested; the next
#     page is read after rendering, from the screen clock (citesteInAvans), not on a thread;
#   - what has been read is remembered (Memory): scrolling inside the window requests nothing from the cache;
#   - the blocks of a row are calculated from memory when drawing the row (blocks), without any search.
#
# The module does not import anything from enigma2 on load: PC tests provide a simulated cache (lookupEvent).

import time

PAS = 30 * 60                 # ruler and window alignment step: half an hour
VEDERE_IMPLICITA = 120 * 60   # what is visible on screen: two hours
ZI = 86400
ZILE = 7                      # how far the guide goes (cache usually holds 7 days)
MAX_RANDURI_MEMORIE = 400     # remembered channels (one window per channel)
DURATA_MINIMA = 60            # a broadcast with duration 0 from EIT is drawn as one minute
FORMAT = "RIBDT"


def aliniaza(t, pas=PAS):
	"""Start of the half hour (according to local clock) in which t falls: the ruler starts at :00 or :30 and in countries
	with time offset by 30 or 45 minutes relative to UTC."""
	t = int(t)
	lt = time.localtime(t)
	sec = (lt.tm_min * 60 + lt.tm_sec) % pas
	return t - sec


def cheie(ref):
	"""Channel key: reference without the trailing name (toCompareString), as text."""
	if ref is None:
		return ""
	if not isinstance(ref, str):
		if hasattr(ref, "ref"):
			ref = ref.ref
		if hasattr(ref, "toCompareString"):
			return ref.toCompareString()
		ref = str(ref)
	return ref


def cheieDvb(ref):
	"""Service without its type, path and name: SID:TSID:ONID:space (fields 3-6), in uppercase. Guide search
	returns the channel reference as the cache holds it (e.g. without the bouquet stream relay path), so the row
	is found by it."""
	campuri = cheie(ref).split(":")
	if len(campuri) < 7:
		return ""
	rez = ":".join(c.upper().lstrip("0") or "0" for c in campuri[3:7])
	return "" if rez == "0:0:0:0" else rez


def citeste(epg, refs, inceput, sfarsit):
	"""{ref: [(id, start, duration, title), ...]} for given channels, broadcasts visible in [start, end).
	SINGLE cache call for all channels. Channels with nothing receive an empty list."""
	rez = dict((r, []) for r in refs)
	if not refs or epg is None:
		return rez
	minute = max(1, (int(sfarsit) - int(inceput) + 59) // 60)
	cerere = [FORMAT]
	cerere.extend((r, 0, int(inceput), minute) for r in refs)
	try:
		randuri = epg.lookupEvent(cerere) or []
	except Exception as e:
		print("[HdsGhidGrila] lookupEvent: %s" % e)
		return rez
	for rand in randuri:
		try:
			r, eid, b, d, t = rand
		except (TypeError, ValueError):
			continue
		if eid is None or b is None:
			continue
		lista = rez.get(r)
		if lista is None:
			# subservice sent to parent channel: its key, so it lands on the requested row
			lista = rez.setdefault(r, [])
		lista.append((int(eid), int(b), max(int(d or 0), 0), t or ""))
	for lista in rez.values():
		lista.sort(key=lambda x: x[1])
	return rez


class Memorie(object):
	"""What was read from the cache, per channel: window [a, b) and its broadcasts. Call count is tracked for measurement."""

	def __init__(self, epg, maxim=MAX_RANDURI_MEMORIE):
		self.epg = epg
		self.maxim = maxim
		self.date = {}         # ref -> (a, b, emisiuni)
		self.ordine = []
		self.apeluri = 0       # number of lookupEvent calls (measurement)
		self.canale_cerute = 0

	def uita(self):
		self.date.clear()
		del self.ordine[:]

	def are(self, ref, a, b):
		e = self.date.get(ref)
		return e is not None and e[0] <= a and e[1] >= b

	def emisiuni(self, ref):
		e = self.date.get(ref)
		return e[2] if e is not None else None

	def acopera(self, ref):
		e = self.date.get(ref)
		return (e[0], e[1]) if e is not None else None

	def cere(self, refs, a, b, b_citire=None):
		"""Channels lacking [a, b) are read in a single call over [a, b_citire) (further than visible, so subsequent
		window moves won't request again). Returns how many channels were requested (0 = nothing from cache)."""
		lipsa = [r for r in refs if r and not self.are(r, a, b)]
		if not lipsa:
			return 0
		b_citire = max(b, b_citire or b)
		citite = citeste(self.epg, lipsa, a, b_citire)
		self.apeluri += 1
		self.canale_cerute += len(lipsa)
		for r in lipsa:
			self._pune(r, a, b_citire, citite.get(r, []))
		return len(lipsa)

	def extinde(self, ref, b_nou):
		"""Channel window moved further, up to b_nou (right arrow after last read broadcast)."""
		e = self.date.get(ref)
		if e is None or e[1] >= b_nou:
			return False
		a, b, vechi = e
		noi = citeste(self.epg, [ref], b, b_nou).get(ref, [])
		self.apeluri += 1
		self.canale_cerute += 1
		vazute = set(x[0] for x in vechi)
		lista = list(vechi) + [x for x in noi if x[0] not in vazute]
		lista.sort(key=lambda x: x[1])
		self.date[ref] = (a, b_nou, lista)
		return True

	def extindeInapoi(self, ref, a_nou):
		e = self.date.get(ref)
		if e is None or e[0] <= a_nou:
			return False
		a, b, vechi = e
		noi = citeste(self.epg, [ref], a_nou, a).get(ref, [])
		self.apeluri += 1
		self.canale_cerute += 1
		vazute = set(x[0] for x in vechi)
		lista = [x for x in noi if x[0] not in vazute] + list(vechi)
		lista.sort(key=lambda x: x[1])
		self.date[ref] = (a_nou, b, lista)
		return True

	def _pune(self, ref, a, b, lista):
		if ref not in self.date:
			self.ordine.append(ref)
			while len(self.ordine) > self.maxim:
				self.date.pop(self.ordine.pop(0), None)
		self.date[ref] = (a, b, lista)


def sfarsitul(ev):
	return ev[1] + max(ev[2], DURATA_MINIMA)


def vizibile(emisiuni, t0, t1):
	"""Broadcasts visible in [t0, t1), in order."""
	if not emisiuni:
		return []
	return [e for e in emisiuni if e[1] < t1 and sfarsitul(e) > t0]


def blocuri(emisiuni, t0, t1, x0, latime, spatiu=2, minim=3):
	"""[(x, width, broadcast)] for the row starting at x0 and having `latime` pixels for [t0, t1). Ends cut
	at the window edge; `spatiu` free pixels between blocks; blocks narrower than `minim` are not drawn."""
	rez = []
	if latime <= 0 or t1 <= t0:
		return rez
	pe_sec = float(latime) / (t1 - t0)
	for e in vizibile(emisiuni, t0, t1):
		a = max(e[1], t0)
		b = min(sfarsitul(e), t1)
		x = x0 + int(round((a - t0) * pe_sec))
		xb = x0 + int(round((b - t0) * pe_sec))
		w = xb - x - (spatiu if b < t1 else 0)
		if w >= minim:
			rez.append((x, w, e))
	return rez


def xTimp(t, t0, t1, x0, latime):
	"""Horizontal position of moment t, or None outside the window."""
	if t < t0 or t >= t1 or t1 <= t0:
		return None
	return x0 + int((t - t0) * float(latime) / (t1 - t0))


def laTimp(emisiuni, t):
	"""Index of the broadcast active at moment t; otherwise the first starting after t; otherwise the last before; -1 if none."""
	if not emisiuni:
		return -1
	dupa = -1
	for i, e in enumerate(emisiuni):
		if e[1] <= t < sfarsitul(e):
			return i
		if e[1] > t and dupa < 0:
			dupa = i
	if dupa >= 0:
		return dupa
	return len(emisiuni) - 1


def indexDupaId(emisiuni, eid):
	if emisiuni:
		for i, e in enumerate(emisiuni):
			if e[0] == eid:
				return i
	return -1


def fereastraPentru(ev, t0, vedere, minim):
	"""New window start so the chosen broadcast is visible: remains t0 if already visible; otherwise
	window moves by half a view each (aligned), no earlier than `minim`."""
	t1 = t0 + vedere
	b = sfarsitul(ev)
	if ev[1] < t1 and b > t0:
		return t0
	jumatate = max(PAS, (vedere // 2) // PAS * PAS)
	if ev[1] >= t1:
		while ev[1] >= t0 + vedere:
			t0 += jumatate
	else:
		while b <= t0 and t0 - jumatate >= minim:
			t0 -= jumatate
		if b <= t0:
			t0 = minim
	return t0


def ore(t0, t1, pas=PAS):
	"""Ruler markers: [(t, "HH:MM")] every half hour."""
	rez = []
	t = aliniaza(t0, pas)
	if t < t0:
		t += pas
	while t < t1:
		lt = time.localtime(t)
		rez.append((t, "%02d:%02d" % (lt.tm_hour, lt.tm_min)))
		t += pas
	return rez


def marcajeTemporizatoare(timere, refs_set=None):
	"""From the timer list (RecordTimer.timer_list): {ref: [(start, end, eit, justplay)]}. Done once
	per window (and when a timer changes), not on every drawn block."""
	rez = {}
	for t in timere or []:
		try:
			ref = cheie(t.service_ref)
			if refs_set is not None and ref not in refs_set:
				continue
			if getattr(t, "disabled", False):
				continue
			rez.setdefault(ref, []).append((int(t.begin), int(t.end), getattr(t, "eit", None),
				bool(getattr(t, "justplay", False))))
		except Exception:
			continue
	return rez


def felTemporizator(marcaje, ref, ev):
	"""'recording', 'switch' or '' for a broadcast: same eit, or timer covers its middle."""
	lista = marcaje.get(ref) if marcaje else None
	if not lista:
		return ""
	mijloc = ev[1] + max(ev[2], DURATA_MINIMA) // 2
	for b, e, eit, jp in lista:
		if (eit is not None and eit == ev[0]) or (b <= mijloc < e and b < sfarsitul(ev) and e > ev[1]):
			return "comutare" if jp else "inregistrare"
	return ""


def ziua(t, acum, numeZile, azi, maine):
	"""'Today', 'Tomorrow' or weekday name, with date: 'Thu 26.11'."""
	a = time.localtime(acum)
	b = time.localtime(t)
	import datetime
	d = (datetime.date(b.tm_year, b.tm_mon, b.tm_mday) - datetime.date(a.tm_year, a.tm_mon, a.tm_mday)).days
	if d == 0:
		nume = azi
	elif d == 1:
		nume = maine
	else:
		nume = numeZile[b.tm_wday]
	return "%s %d.%02d" % (nume, b.tm_mday, b.tm_mon)


def hhmm(t):
	lt = time.localtime(t)
	return "%02d:%02d" % (lt.tm_hour, lt.tm_min)
