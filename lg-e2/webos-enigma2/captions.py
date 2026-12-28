# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The subtitles of an internet channel (WebVTT of an HLS address), for the translation and for the voice that reads them.

The image reads them (Components/HdsIptvSubtitrari.py, all the rules are there: the clock of the player, the end of a live list, the lines cut by the border of the pieces) for the
lists of the person, whose channels pass through its relay; a channel with an address of its own does not. While Enigma2 has something to read in such a channel (webos.helped), the
player gets its lists from here, and the pieces until the first one was seen: it ties the place in the list to a clock. The other pieces go straight from the internet to the player.
17 of the 491 HLS addresses in the lists of the image had such tracks on 28.12.2026 (Arte, the regional channels of ARD, DW, RTVE); the others have nothing to read without the
recognition of speech."""
import itertools
import re
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urljoin, urlsplit

LIST = "application/vnd.apple.mpegurl"
NEAR = 12		# the last pieces of a live list: a player begins with one of them


def target(path):
	"""(address, headers) of a channel with lists of its own on the internet, or None"""
	address, _mark, headers = path.partition("#")
	p = urlsplit(address)
	if p.scheme not in ("http", "https") or not p.hostname or p.username or "|" in path or p.hostname in ("127.0.0.1", "localhost"):
		return None
	if not p.path.lower().endswith(".m3u8") or headers and any(k.partition("=")[0].lower() not in ("user-agent", "referer") for k in headers.split("&")):
		return None
	return address, headers


class Channel(object):
	"""One channel that is played; Navigation keeps it as the owner of the local address (ref, opreste)."""
	numbers = itertools.count(1)

	def __init__(self, address, headers):
		self.address, self.tracks, self.start, self.over = address, [], None, False
		self.headers = {"User-Agent": "Mozilla/5.0"}
		self.headers.update(parse_qsl(headers, keep_blank_values=True))
		self.number, self.known, self.places, self.lock = next(self.numbers), [], {}, threading.Lock()

	def local(self, url):
		with self.lock:
			if url not in self.places:
				self.places[url] = len(self.known)
				self.known.append(url)
			return "http://127.0.0.1:%d/%d/%d" % (Relay.port, self.number, self.places[url])

	def open(self, url):
		return urllib.request.urlopen(urllib.request.Request(url, headers=self.headers), timeout=10)

	def bring(self, url, limit):
		"""for the reader of the subtitles: a list, or a piece as it is written in the list read before"""
		if "://" in url:
			with self.open(url) as f:
				self.base, text = f.geturl(), f.read(limit)
		else:
			with self.open(urljoin(self.base, url)) as f:
				text = f.read(limit)
		return text.decode("utf-8", "replace")

	def rewritten(self, text, base, address):
		"""A list for the player, with addresses in full. Through here go the other lists, and the last pieces until the first one was seen."""
		from Components import HdsIptvSubtitrari as S
		main = "#EXT-X-STREAM-INF" in text
		if main:
			self.tracks = [dict(t, uri=urljoin(base, t["uri"])) for t in S.pisteDinLista(text)]
			text = S.faraPiste(text)
		lines, out = text.splitlines(), []
		waited = not main and (self.start is None or self.start.ceas is None)
		near = [i for i, l in enumerate(lines) if l.strip() and l[0] != "#"][-NEAR:] if waited else ()

		def full(m):
			url = urljoin(base, m.group(1))
			return 'URI="%s"' % (self.local(url) if main else url)
		for i, l in enumerate(lines):
			if l.startswith("#"):
				l = re.sub(r'URI="([^"]+)"', full, l)
			elif l.strip():
				url = urljoin(base, l.strip())
				l = self.local(url) if main or i in near else url
			out.append(l)
		text = "\n".join(out) + "\n"
		if main:
			self.start = S.InceputRedare(text)
		elif waited and self.start is not None:
			self.start.lista(self.local(address), text)
		return text

	def opreste(self):
		self.over = True
		Relay.channels.pop(self.number, None)


class Request(BaseHTTPRequestHandler):
	protocol_version = "HTTP/1.1"
	begun = False

	def log_message(self, *a):
		pass

	def answer(self, code, kind="text/plain", size=0):
		self.begun = self.close_connection = True
		self.send_response(code)
		self.send_header("Content-Type", kind)
		if size is not None:
			self.send_header("Content-Length", str(size))
		self.send_header("Connection", "close")
		self.end_headers()

	def do_HEAD(self):
		self.answer(200, LIST, None)

	def do_GET(self):
		m = re.match(r"/(\d+)/(\d+)$", self.path.partition("?")[0])
		c = Relay.channels.get(int(m.group(1))) if m else None
		if c is None or int(m.group(2)) >= len(c.known):
			self.answer(404)
			return
		try:
			address = c.known[int(m.group(2))]
			with c.open(address) as f:
				d = f.read(65536)
				if d.startswith(b"#EXTM3U"):
					text = c.rewritten((d + f.read(8 << 20)).decode("utf-8", "replace"), f.geturl(), address).encode()
					self.answer(200, LIST, len(text))
					self.wfile.write(text)
					return
				self.answer(200, f.headers.get("Content-Type") or "video/mp2t", f.headers.get("Content-Length"))
				if c.start is not None:
					c.start.bucata(c.local(address), d, True)
				while d and not c.over:
					self.wfile.write(d)
					d = f.read(65536)
		except (OSError, ValueError) as e:
			if not c.over:
				print("[HdsAndroid] a list or a piece of the channel: %s" % type(e).__name__)
			if not self.begun:
				self.answer(502)


class Relay(object):
	port, channels = 0, {}

	@classmethod
	def play(cls, address, headers):
		"""-> the channel and its local address"""
		if not cls.port:
			server = ThreadingHTTPServer(("127.0.0.1", 0), Request)
			server.daemon_threads = True
			cls.port = server.server_port
			threading.Thread(target=server.serve_forever, name="HdsCaptions", daemon=True).start()
		c = Channel(address, headers)
		cls.channels[c.number] = c
		return c, c.local(address)


class Captions(object):
	"""The tracks of one channel in the menu of the subtitles, and the lines of the one that is chosen."""

	def __init__(self, channel):
		self.channel, self.reader = channel, None
		self.lines, self.waiting = (None, []), None		# (track, its lines) that Enigma2 has, and the newer ones

	def shown(self, service, new):
		"""ms until the line on screen ends, when it is in the new list too; else 0. The Enigma2 of 0.8.2 takes the line away and puts it back at every new list, and the voice reads
		it again (repaired in servicemp3.cpp for 0.8.3: then this goes)."""
		seek = service.seek()
		at = seek.getPlayPosition() if seek and self.lines[0] == new[0] else (1, 0)
		now, same = at[1] // 90, set((x[0], x[2]) for x in new[1])
		return 0 if at[0] else max([0] + [x[1] - now + 10 for x in self.lines[1] if x[0] <= now < x[1] and (x[0], x[2]) in same])

	def step(self, service, infobar):
		"""Twice a second, on the thread of the interface. -> ms after which it wants to be called again, or 0"""
		from Components import HdsIptvSubtitrari as S
		c = self.channel
		sub = service and service.subtitle()
		if not c.tracks or c.start is None or c.start.ceas is None or not sub:
			return 0
		if self.reader is None:
			self.reader = S.Urmaritor(c.tracks, c.bring)
			self.reader.pts0 = c.start.ceas
			self.reader.start()
			sub.setExternalSubtitles([(t["nume"], t["limba"], S.TIP_WEBVTT, 0) for t in c.tracks])
			print("[HdsAndroid] subtitles of the channel: %s" % ", ".join(t["limba"] for t in c.tracks))
		chosen = getattr(infobar, "selected_subtitle", None)
		self.reader.ales = chosen[1] - 100 if chosen and chosen[0] == 2 and chosen[1] >= 100 else None
		self.waiting = self.reader.noi() or self.waiting
		if self.waiting is None:
			return 0
		wait = self.shown(service, self.waiting)
		if not wait:
			sub.setExternalSubtitleCues(*self.waiting)
			self.lines, self.waiting = self.waiting, None
		return wait

	def end(self):
		if self.reader is not None:
			self.reader.opreste()
			self.reader = None


def start(session, wanted):
	"""wanted(address): Enigma2 has something to read in this channel. Navigation asks HdsIptvAdrese.pregatesteXtream for the reference that the player gets, and keeps its own."""
	from enigma import eServiceReference, eTimer
	from Components import HdsIptvAdrese
	from Screens.InfoBar import InfoBar
	usual, now = HdsIptvAdrese.pregatesteXtream, [None]

	def pregatesteXtream(ref, *more):
		t = target(ref.getPath()) if ref.type == 4097 and wanted(ref.getPath()) else None
		if t is None:
			return usual(ref, *more)
		c, local = Relay.play(*t)
		c.ref = eServiceReference(ref.toString())
		c.ref.setPath(local + ("#" + t[1] if t[1] else ""))
		return c.ref, c
	HdsIptvAdrese.pregatesteXtream = pregatesteXtream

	def look():
		c = getattr(session.nav, "_hdsXtream", None)
		if now[0] is not None and now[0].channel is not c:
			now[0].end()
			now[0] = None
		if not isinstance(c, Channel):
			return
		if now[0] is None:
			now[0] = Captions(c)
		try:
			wait = now[0].step(session.nav.getCurrentService(), InfoBar.instance)
			if 0 < wait < 500:
				soon.start(wait, True)
		except Exception as e:
			print("[HdsAndroid] the subtitles of the channel: %r" % (e,))
			c.tracks = []		# told once, not twice a second
	timer, soon = session.hds_captions_timers = eTimer(), eTimer()
	for t in (timer, soon):
		t.callback.append(look)
	timer.start(500, False)
