# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIptvSubtitrari: WebVTT tracks from an HLS channel. The HLS demuxer in the current player doesn't open them, so a thread here reads them,
# via relay (Components/HdsIptvAdrese.py), only the one chosen by the user, and the lines go to the player like a subtitle file
# (setExternalSubtitles / setExternalSubtitleCues): they appear in the normal subtitle menu and go through existing translation.
#
# Time: a line has the time from its file, linked to the image clock via X-TIMESTAMP-MAP. The player does not count from its first picture but
# from the start of the first list it got: a live channel starts near the end of that list, two hours in at Arte or NDR. InceputRedare, fed by
# the relay, finds the clock that stands at the zero of the player ("pts0" below).
#
# The top part does not require enigma2: it is tested on PC.

import itertools
import re
import threading
import time

from Components import HdsIptvSurse as I

MAX_OCTETI_LISTA = 1024 * 1024
MAX_OCTETI_SEGMENT = 256 * 1024
MAX_REPLICI = 5000
INAINTE_MS = 60000       # how much is fetched before the image, for a movie
BUCATI_CAPAT = 256       # of the list of a live track the relay gives only this many segments, the last ones
INAPOI_MS = 15000        # and how much behind it, for a line that has begun already
CAPAT_MS = 60000         # a live channel: only the end of its list, at least this much (the player starts three or four segments before the end)
LIPITE_MS = 150          # the two halves of a line cut at the border of its segments are not further apart than this
PE_TURA = 8              # segments per turn, so the thread does not keep the relay busy
PTS_CERC = 1 << 33
CERC_MS = PTS_CERC // 90
CAP_OCTETI = 512 * 1024  # the first clock of a segment is looked for in this much of it
CAP_JUDECAT = 2048       # with less than this the player does not say yet what kind of segment it is
RAGAZ_S = 0.05           # between the first segment and the first one of the other list
TIP_WEBVTT = 7           # stWebVTT from lib/service/servicemp3.h

_ATRIBUT = re.compile(r'([A-Z0-9\-]+)=("[^"]*"|[^,]*)')
_HARTA = re.compile(r"X-TIMESTAMP-MAP=([^\r\n]+)")
_MPEGTS = re.compile(r"MPEGTS:(\d+)")
_CEAS_ID3 = b"com.apple.streaming.transportStreamTimestamp\0"
_DURATA = re.compile(r"^#EXTINF:\s*([0-9.]+)", re.M)
_BUCATA = re.compile(r"^[^#\s].*", re.M)
_LOCAL = re.compile(r"LOCAL:(\d+):(\d+):(\d+)[.,](\d+)")


def pisteDinLista(text):
	"""Subtitle tracks from the main HLS list: [{"name", "language", "uri"}]."""
	rez = []
	for rand in text.splitlines():
		if not rand.startswith("#EXT-X-MEDIA:"):
			continue
		a = dict((m.group(1), m.group(2).strip('"')) for m in _ATRIBUT.finditer(rand[13:]))
		if a.get("TYPE") == "SUBTITLES" and a.get("URI"):
			rez.append({"nume": a.get("NAME") or a.get("LANGUAGE") or "", "limba": (a.get("LANGUAGE") or "und").lower(), "uri": a["URI"]})
	return rez


def citesteLista(text):
	"""List of a track: (number of the first segment, [(duration in seconds, address)], the list is complete)."""
	secventa, segmente, durata = 0, [], 0.0
	for rand in text.splitlines():
		rand = rand.strip()
		if rand.startswith("#EXT-X-MEDIA-SEQUENCE:"):
			try:
				secventa = int(rand[22:])
			except ValueError:
				pass
		elif rand.startswith("#EXTINF:"):
			try:
				durata = float(rand[8:].split(",", 1)[0])
			except ValueError:
				durata = 0.0
		elif rand and not rand.startswith("#"):
			segmente.append((durata, rand))
	return secventa, segmente, "#EXT-X-ENDLIST" in text


def capatLista(text):
	"""The end of the live list of a track, all that Pista reads of it: 3,600 segments at Arte, asked for again every 2 s."""
	if "#EXT-X-ENDLIST" in text or text.count("#EXTINF:") <= BUCATI_CAPAT:
		return text
	# not line by line: 0.13 s of a receiver
	inainte, *capat = text.rsplit("#EXTINF:", BUCATI_CAPAT)
	return "#EXTM3U\n#EXT-X-MEDIA-SEQUENCE:%d\n#EXTINF:%s" % (citesteLista(inainte.partition("#EXTINF:")[0])[0] + inainte.count("#EXTINF:"), "#EXTINF:".join(capat))


def faraPiste(text):
	"""The main list for the player, without its subtitle tracks. The player opens them too, but gives a line the time written in the file, not moved
	by X-TIMESTAMP-MAP (NDR: 10723 s, the picture at 7185): it never comes, and the automatic choice took that track before the one brought here."""
	rez = []
	for rand in text.splitlines():
		if rand.startswith("#EXT-X-MEDIA:") and "TYPE=SUBTITLES" in rand:
			continue
		if rand.startswith("#EXT-X-STREAM-INF:"):
			rand = re.sub(r'([:,])\s*SUBTITLES="[^"]*"(,?)', lambda m: m.group(1) if m.group(2) or m.group(1) == ":" else "", rand)
		rez.append(rand)
	return "\n".join(rez) + "\n"


class InceputRedare(object):
	"""The clock (90 kHz) that stands at the zero of the player, from what the player gets through the relay.

	The rule is that of the hlsdemux of the image (its patches "time renditions against one reference" and "one time reference per discontinuity
	sequence"), checked with it on Arte, NDR, BR, RTVE, DW and a film (LGW2812A, 28.12.2026): the piece that comes first ties a place to a clock. The
	place is the sum of the durations before it in its list; the clock is its first PCR, or the time in the ID3 tag of packed sound. A piece of a
	list next to the picture (sound of its own) is put one second later. Sound or picture first: a second of difference on the same channel.
	Not known: fMP4, encrypted pieces, what comes after an EXT-X-DISCONTINUITY."""

	def __init__(self, principala=""):
		self.alaturi = set(m.group(1) for m in re.finditer(r'^#EXT-X-MEDIA:.*?URI="([^"]+)"', principala, re.M))
		self.locuri = {}
		self.ceas = self.la = None
		self.lacat = threading.Lock()

	def lista(self, adresa, text):
		"""a list of pieces given to the player"""
		durate, bucati = list(map(float, _DURATA.findall(text))), _BUCATA.findall(text)
		if len(durate) != len(bucati):
			durate, bucati = [list(x) for x in zip(*citesteLista(text)[1])] or ([], [])
		mutat = 1.0 if adresa in self.alaturi else 0.0
		veche = next((i for i, b in enumerate(bucati) if b in self.locuri), None) if self.locuri else None
		if veche is not None:
			mutat = self.locuri[bucati[veche]] - sum(durate[:veche])		# read again before the first piece: it goes on from the one before
		with self.lacat:
			# backwards: of the parts of one file the first one stays
			noi = dict(zip(bucati[::-1], list(itertools.accumulate(durate, initial=mutat))[-2::-1]))
			noi.update(self.locuri)
			self.locuri = noi

	def bucata(self, adresa, cap, gata=False):
		"""cap: the beginning of a piece, before it goes to the player; gata: that is all of it -> True when no more of it is needed"""
		if self.ceas is None and len(cap) < CAP_JUDECAT and not gata:
			return False		# the player does not look at less either
		ceas = None
		if self.ceas is None and adresa in self.locuri:
			if cap[:3] == b"ID3":
				i = cap.find(_CEAS_ID3)
				ceas = int.from_bytes(cap[i + len(_CEAS_ID3):][:8], "big") if i >= 0 else None
			elif cap[:1] == b"\x47":
				from Components.HdsTimpFilm import primulPcr
				ceas = primulPcr(cap)
				if ceas is None and len(cap) < CAP_OCTETI and not gata:
					return False
		with self.lacat:
			if self.ceas is None and ceas is not None:
				self.ceas, self.la = zeroRedare(ceas, self.locuri[adresa] * 1000), time.monotonic()
				# one row per channel; with the one of HdsIptvRedare it shows on any receiver whether the player really counts so
				print("[HdsIptvSubtitrari] the player begins at %.1f s of the list" % self.locuri[adresa])
				return True
			rest = 0 if self.la is None else self.la + RAGAZ_S - time.monotonic()
		if rest > 0 and cap[:1] in b"I\x47":
			time.sleep(rest)		# the player has to see them in the same order
		return True


def zeroRedare(ceas, pozitie_ms):
	"""the clock at the zero of a player that shows `ceas` (90 kHz) at pozitie_ms"""
	return (ceas - int(round(pozitie_ms * 90))) % PTS_CERC


def decalajMs(text, pts0):
	"""How much to add to the file time to reach the player position. Without a map or image PTS: nothing."""
	m = _HARTA.search(text)
	if not m or pts0 is None:
		return 0
	ts = _MPEGTS.search(m.group(1))
	loc = _LOCAL.search(m.group(1))
	if not ts:
		return 0
	local = 0
	if loc:
		o, mn, s, ms = loc.groups()
		local = (int(o) * 3600 + int(mn) * 60 + int(s)) * 1000 + int(ms[:3].ljust(3, "0"))
	dif = (int(ts.group(1)) - pts0) % PTS_CERC
	if dif > PTS_CERC // 2:
		dif -= PTS_CERC
	return dif // 90 - local


def repliciSegment(text, pts0):
	"""Replicas of a segment, on the player's position: [(inceput_ms, sfarsit_ms, text, up)]. pts0: the clock at the zero of the player."""
	from Components import HdsSubtitrariFilm as F
	dec = decalajMs(text, pts0)
	rez = []
	for a, b, t, sus in F.pentruNucleu(F.citesteVtt(text)):
		a, b = a + dec, b + dec
		if dec:
			# the clock goes round in 26.5 h, the hours of the text do not (Arte: 429 h)
			ture = (a + CERC_MS // 2) // CERC_MS * PTS_CERC // 90
			a, b = a - ture, b - ture
		if b > 0:
			rez.append((max(0, a), b, t, sus))
	return rez


def intregi(replici):
	"""[(line, number of its segment)], sorted -> the lines. One that lasts over the border of the segments comes in both, cut there (Arte, NDR, WDR):
	it is one line, shown and read once. So is one that goes on without a pause in the same segment (Newsmax). The same words said again stay two lines."""
	rez = []
	for (a, b, t, sus), nr in replici:
		for x in rez[:-4:-1]:
			if x[2] == t and x[3] == sus and a <= x[1] + (LIPITE_MS if x[4] != nr else 10):
				x[1], x[4] = max(x[1], b), nr
				break
		else:
			rez.append([a, b, t, sus, nr])
	return [tuple(x[:4]) for x in rez]


def _aduce(uri, maxim):
	"""Only via relay: the real address does not reach here."""
	from urllib.request import ProxyHandler, Request, build_opener
	o = build_opener(ProxyHandler({}))
	with o.open(Request("http://127.0.0.1:%d%s" % (I.PORT, uri)), timeout=8) as f:
		return f.read(maxim).decode("utf-8", "replace")


class Pista(object):
	"""A track: what has been fetched from it and its cues."""

	def __init__(self, uri, aduce=None):
		self.uri = uri
		self.aduce = aduce or _aduce
		self.vazute = set()
		self.replici = {}
		self.schimbat = False
		self.pas_s = 4.0

	def tura(self, pts0, pozitie_ms=None):
		"""Read the list and new segments, how many PE_TURA. -> True if there are more to bring now."""
		secventa, segmente, intreaga = citesteLista(self.aduce(self.uri, MAX_OCTETI_LISTA))
		if segmente:
			self.pas_s = max(2.0, min(10.0, segmente[-1][0] or 4.0))
		adusi = 0
		timp = 0.0
		if intreaga:
			de_la = (pozitie_ms or 0) - INAPOI_MS
		else:
			# the past of a live list (3,600 segments at Arte) is never shown: read first, it kept the lines of now away for minutes
			durate = [d for d, _adresa in segmente]
			de_la = sum(durate) * 1000 - max([CAPAT_MS] + [4000 * d for d in durate])
		for i, (durata, adresa) in enumerate(segmente):
			nr = secventa + i
			inceput_ms = timp * 1000
			timp += durata
			# not noted as seen: a film may go back to it
			if nr in self.vazute or timp * 1000 <= de_la:
				continue
			# for a movie, only what follows soon is fetched; for a live stream, everything to the end of the list
			if intreaga and pozitie_ms is not None and inceput_ms > pozitie_ms + INAINTE_MS:
				break
			if adusi >= PE_TURA:
				return True
			adusi += 1
			self.vazute.add(nr)
			for r in repliciSegment(self.aduce(adresa, MAX_OCTETI_SEGMENT), pts0):
				self.replici[(r[0], r[2])] = r, nr
				self.schimbat = True
		if len(self.replici) > MAX_REPLICI:
			for k in sorted(self.replici)[:len(self.replici) - MAX_REPLICI]:
				del self.replici[k]
		return False

	def lista(self):
		self.schimbat = False
		return intregi([self.replici[k] for k in sorted(self.replici)])


class Urmaritor(threading.Thread):
	"""The thread that brings the chosen track. What thread enigma2 writes: chosen (track index or None), pts0, pozitie_ms. It also takes the replicas, with new()."""

	def __init__(self, piste, aduce=None):
		threading.Thread.__init__(self, name="HdsIptvSubtitrari")
		self.daemon = True
		self.piste = [Pista(p["uri"], aduce) for p in piste]
		self.ales = None
		self.pts0 = None
		self.pozitie_ms = None
		self.oprit = threading.Event()

	def opreste(self):
		self.oprit.set()

	def noi(self):
		"""(index, cues) when the chosen track has new cues, otherwise None."""
		i = self.ales
		if i is None or not 0 <= i < len(self.piste) or not self.piste[i].schimbat:
			return None
		return i, self.piste[i].lista()

	def run(self):
		while not self.oprit.is_set():
			i = self.ales
			asteapta = 1.0
			if i is not None and 0 <= i < len(self.piste):
				p = self.piste[i]
				try:
					if not p.tura(self.pts0, self.pozitie_ms):
						asteapta = p.pas_s
					else:
						asteapta = 0.2
				except Exception as e:
					# only the error type
					print("[HdsIptvSubtitrari] %s" % type(e).__name__)
					asteapta = 5.0
			self.oprit.wait(asteapta)
