# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIptvSubtitrari: WebVTT tracks from an HLS channel. The HLS demuxer in the current player doesn't open them, so a thread here reads them,
# via relay (Components/HdsIptvAdrese.py), only the one chosen by the user, and the lines go to the player like a subtitle file
# (setExternalSubtitles / setExternalSubtitleCues): they appear in the normal subtitle menu and go through existing translation.
#
# Time: a line has the time from its file, linked to the image clock via X-TIMESTAMP-MAP; the player position starts from the first video
# segment, whose first PTS the relay finds.
#
# The top part does not require enigma2: it is tested on PC.

import re
import threading
import time

from Components import HdsIptvSurse as I

MAX_OCTETI_LISTA = 1024 * 1024
MAX_OCTETI_SEGMENT = 256 * 1024
MAX_REPLICI = 5000
INAINTE_MS = 60000       # how much is fetched before the image, for a movie
PE_TURA = 8              # segments per turn, so the thread does not keep the relay busy
PTS_CERC = 1 << 33
TIP_WEBVTT = 7           # stWebVTT from lib/service/servicemp3.h

_ATRIBUT = re.compile(r'([A-Z0-9\-]+)=("[^"]*"|[^,]*)')
_HARTA = re.compile(r"X-TIMESTAMP-MAP=([^\r\n]+)")
_MPEGTS = re.compile(r"MPEGTS:(\d+)")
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
	"""Replicas of a segment, on the player's position: [(inceput_ms, sfarsit_ms, text, up)]."""
	from Components import HdsSubtitrariFilm as F
	dec = decalajMs(text, pts0)
	rez = []
	for a, b, t, sus in F.pentruNucleu(F.citesteVtt(text)):
		if b + dec > 0:
			rez.append((max(0, a + dec), b + dec, t, sus))
	return rez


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
		for i, (durata, adresa) in enumerate(segmente):
			nr = secventa + i
			inceput_ms = timp * 1000
			timp += durata
			if nr in self.vazute:
				continue
			# for a movie, only what follows soon is fetched; for a live stream, everything in the list
			if intreaga and pozitie_ms is not None and inceput_ms > pozitie_ms + INAINTE_MS:
				break
			if adusi >= PE_TURA:
				return True
			adusi += 1
			self.vazute.add(nr)
			for r in repliciSegment(self.aduce(adresa, MAX_OCTETI_SEGMENT), pts0):
				self.replici[(r[0], r[2])] = r
				self.schimbat = True
		if len(self.replici) > MAX_REPLICI:
			for k in sorted(self.replici)[:len(self.replici) - MAX_REPLICI]:
				del self.replici[k]
		return False

	def lista(self):
		self.schimbat = False
		return [self.replici[k] for k in sorted(self.replici)]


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
