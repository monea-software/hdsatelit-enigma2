# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Serves the test clips (WORK/clipuri) on this PC, and one of them as a live channel: /viu.m3u8 always has the last six pieces of a clip that never ends.
  py -3.12 canale-proba.py WORK/clipuri [port 18099]          the television or the emulator sees it at http://127.0.0.1:18099/
                                                                 after: adb -s SERIAL reverse tcp:18099 tcp:18099 (nothing is opened in the house's network)"""
import functools
import http.server
import os
import sys
import time

D, PORT = os.path.abspath(sys.argv[1]), int((sys.argv + ["", "18099"])[2] or 18099)
N, LUNG, T0 = len([x for x in os.listdir(D + "/viu") if x.endswith(".ts")]), 2, time.time()


class R(http.server.SimpleHTTPRequestHandler):
	protocol_version = "HTTP/1.1"
	extensions_map = {"": "application/octet-stream", ".m3u8": "application/vnd.apple.mpegurl", ".ts": "video/mp2t", ".mkv": "video/x-matroska"}

	def do_GET(self):
		if self.path.split("?")[0] != "/viu.m3u8":
			return self.bucata() if self.headers.get("Range", "").startswith("bytes=") else super().do_GET()
		k = int((time.time() - T0) / LUNG)
		r = ["#EXTM3U", "#EXT-X-VERSION:3", "#EXT-X-TARGETDURATION:%d" % LUNG, "#EXT-X-MEDIA-SEQUENCE:%d" % k, "#EXT-X-DISCONTINUITY-SEQUENCE:%d" % ((k + N - 1) // N)]
		for i in range(k, k + 6):
			if i % N == 0 and i:
				r.append("#EXT-X-DISCONTINUITY")
			r += ["#EXTINF:%d.0," % LUNG, "viu/s%03d.ts" % (i % N)]
		b = ("\n".join(r) + "\n").encode()
		self.send_response(200)
		self.send_header("Content-Type", "application/vnd.apple.mpegurl")
		self.send_header("Content-Length", str(len(b)))
		self.end_headers()
		self.wfile.write(b)

	def bucata(self):
		"""a piece of a file: without it a film cannot be entered at another place"""
		try:
			f = open(self.translate_path(self.path), "rb")
		except OSError:
			return self.send_error(404)
		with f:
			tot = os.fstat(f.fileno()).st_size
			de, _m, la = self.headers["Range"][6:].partition("-")
			de, la = (max(0, tot - int(la)), tot - 1) if not de else (int(de), min(int(la), tot - 1) if la else tot - 1)
			if de >= tot:
				self.send_response(416)
				self.send_header("Content-Range", "bytes */%d" % tot)
				self.send_header("Content-Length", "0")
				return self.end_headers()
			self.send_response(206)
			self.send_header("Content-Type", self.guess_type(self.path))
			self.send_header("Content-Range", "bytes %d-%d/%d" % (de, la, tot))
			self.send_header("Accept-Ranges", "bytes")
			self.send_header("Content-Length", str(la - de + 1))
			self.end_headers()
			f.seek(de)
			r = la - de + 1
			while r > 0 and (b := f.read(min(65536, r))):
				self.wfile.write(b)
				r -= len(b)

	def end_headers(self):
		if self.command == "GET" and "Range" not in self.headers:
			self.send_header("Accept-Ranges", "bytes")
		super().end_headers()

	def log_message(self, *a): pass

	def handle(self):
		try:
			super().handle()
		except ConnectionError:
			pass		# another channel was chosen


print("%d pieces of %d s on port %d" % (N, LUNG, PORT), flush=True)
http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(R, directory=D)).serve_forever()
