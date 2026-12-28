# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""TNR2512A: a pretended Enigma2 receiver of the house, for the tests of the network tuners: recordings of broadcasts sent as live channels, at their own speed (by the PCR), as
the stream server of a receiver does.
    python3 receptor-fals.py FOLDER_OF_TS [port 18001]        GET /NAME.ts or /1:0:TYPE:SID:TSID:ONID:NS:0:0:0:  (the first file whose PAT has that service)
On the same port its web interface, as much as another receiver asks (/web/getservices, /web/epgnow, epgnext, epgservice, /api/deviceinfo), with the XML of OpenWebif: two TV lists
with a marker, an internet channel and one of a relay inside it, a radio list, an empty one.
What a viewer of a receiver gets when its tuner is taken: 503 (?ocupat, or for all after /web/proba?ocupat=1). When the recording ends it begins again, with its times moved on, so
that a channel never ends."""
import http.server
import json
import os
import socketserver
import sys
import threading
import time
import urllib.parse
import xml.sax.saxutils

D, PORT = os.path.abspath(sys.argv[1]), int((sys.argv + ["", "18001"])[2] or 18001)
BUC = 188 * 7
B = '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet'
C = {"bbc": "1:0:1:189D:7FD:2:11A0000:0:0:0:", "br": "1:0:19:2855:401:1:C00000:0:0:0:", "arte": "1:0:19:201:2:20FA:EEEE0000:0:0:0:", "r": "1:0:2:6D66:445:1:C00000:0:0:0:"}
LISTE = {"": [(B % "userbouquet.favourites.tv", "Favorite & altele"), (B % "userbouquet.hd.tv", "HD"), (B % "userbouquet.gol.tv", "Gol")],
	"bouquets.radio": [(B % "userbouquet.favourites.radio", "Radio")],
	"userbouquet.favourites.tv": [(C["bbc"], "BBC 1 London"), ("1:64:1:0:0:0:0:0:0:0:", "Germania"), (C["br"], "BR Süd HD"), ("4097:0:1:1:1:1:0:0:0:0:http%3a//example.org/a.m3u8:Net", "Net"),
		("1:0:1:5:5:5:0:0:0:0:http%3a//127.0.0.1%3a9999/x:Releu", "Releu")],
	"userbouquet.hd.tv": [(C["br"], "BR Süd HD"), (C["arte"], "ARTE")], "userbouquet.gol.tv": [], "userbouquet.favourites.radio": [(C["r"], "Radio Unu")]}


def pcr(p):
	if p[3] & 0x20 and p[4] >= 7 and p[5] & 0x10:
		return (p[1] & 31) << 8 | p[2], p[6] << 25 | p[7] << 17 | p[8] << 9 | p[9] << 1 | p[10] >> 7


def muta(b, k, cu):
	"""the times of the packet at k (PCR, PTS, DTS) later by `cu` ticks of 90 kHz"""
	i = k + 4
	if b[k + 3] & 0x20:
		if b[k + 4] >= 7 and b[k + 5] & 0x10:
			v = (b[k + 6] << 25 | b[k + 7] << 17 | b[k + 8] << 9 | b[k + 9] << 1 | b[k + 10] >> 7) + cu & 0x1FFFFFFFF
			b[k + 6:k + 10] = (v >> 1).to_bytes(4, "big")
			b[k + 10] = (v & 1) << 7 | b[k + 10] & 0x7F
		i += 1 + b[k + 4]
	if b[k + 1] & 0x40 and b[k + 3] & 0x10 and i + 19 <= k + 188 and b[i:i + 3] == b"\0\0\1" and b[i + 3] >= 0xBD and b[i + 3] != 0xBE and b[i + 3] < 0xF0:
		for j, da in ((i + 9, b[i + 7] & 0x80), (i + 14, b[i + 7] & 0xC0 == 0xC0)):
			if da:
				v = ((b[j] >> 1 & 7) << 30 | b[j + 1] << 22 | b[j + 2] >> 1 << 15 | b[j + 3] << 7 | b[j + 4] >> 1) + cu & 0x1FFFFFFFF
				b[j] = b[j] & 0xF1 | v >> 29 & 14
				b[j + 1], b[j + 2], b[j + 3], b[j + 4] = v >> 22 & 255, v >> 14 & 254 | 1, v >> 7 & 255, v << 1 & 254 | 1


def servicii(cale):
	with open(cale, "rb") as f:
		b = f.read(4 << 20)
	k = b.find(b"\x47")
	while 0 <= k and k + 188 <= len(b):
		p = b[k:k + 188]
		if p[0] == 0x47 and p[1] & 0x5F == 0x40 and p[2] == 0:
			s = p[5 + p[4]:]
			n = (s[1] & 15) << 8 | s[2]
			return {s[i] << 8 | s[i + 1] for i in range(8, min(n - 1, len(s) - 4), 4)}, s[3] << 8 | s[4]
		k += 188
	return set(), 0


class R(http.server.BaseHTTPRequestHandler):
	ocupat = False

	def log_message(self, *a):
		print("[receptor-fals] %.1f %s" % (time.time(), a[0] % a[1:]), flush=True)

	def do_GET(self):
		cale, _q, ce = self.path.lstrip("/").partition("?")
		if cale.startswith(("web/", "api/")):
			return self.web(cale, {k: v[0] for k, v in urllib.parse.parse_qs(ce).items()})
		cale = urllib.parse.unquote(cale)
		f = os.path.join(D, os.path.basename(cale)) if cale.endswith(".ts") else ""
		if cale.count(":") >= 9:
			sid = int(cale.split(":")[3], 16)
			f = next((os.path.join(D, x) for x in sorted(os.listdir(D)) if x.endswith(".ts") and sid in servicii(os.path.join(D, x))[0]), "")
		if ce == "ocupat" or R.ocupat:
			return self.send_error(503)
		if not os.path.isfile(f):
			return self.send_error(404)
		self.send_response(200)
		self.send_header("Content-Type", "video/mp2t")
		self.end_headers()
		try:
			self.trimite(f)
		except OSError:
			pass
		self.log_message("%s left", f)

	def web(self, cale, q):
		x, acum = xml.sax.saxutils.escape, int(time.time())
		ref = q.get("sRef") or q.get("bRef") or ""
		lista = LISTE.get(next((k for k in LISTE if k and k in ref), "")) if ref else LISTE[""]

		def ev(r, n, k, zi=1800):
			return ("<e2event><e2eventid>%d</e2eventid><e2eventstart>%d</e2eventstart><e2eventduration>%d</e2eventduration><e2eventcurrenttime>%d</e2eventcurrenttime><e2eventtitle>%s</e2eventtitle>"
				"<e2eventdescription>%s</e2eventdescription><e2eventdescriptionextended>None</e2eventdescriptionextended><e2eventservicereference>%s</e2eventservicereference></e2event>" % (
				k, acum - 600 + k * zi, zi, acum, x("Emisiunea %d & %s" % (k, n)), "scurt", x(r)))
		if cale == "api/deviceinfo":
			b, fel = json.dumps({"brand": "Fals", "model": "Unu 4K", "tuners": [{"name": "Tuner A", "type": "DVB-S2"}, {"name": "Tuner B", "type": "DVB-S2"}, {"name": "Tuner C", "type": "DVB-C"}]}), "application/json"
		elif cale == "web/getservices":
			b, fel = "<e2servicelist>%s</e2servicelist>" % "".join("<e2service><e2servicereference>%s</e2servicereference><e2servicename>%s</e2servicename></e2service>" % (x(r), x(n)) for r, n in lista), "text/xml"
		elif cale in ("web/epgnow", "web/epgnext"):
			b, fel = "<e2eventlist>%s</e2eventlist>" % "".join(ev(r, n, int(cale.endswith("next"))) for r, n in lista if r.startswith("1:0:")), "text/xml"
		elif cale == "web/epgservice":
			b, fel = "<e2eventlist>%s</e2eventlist>" % "".join(ev(ref, "canal", k) for k in range(40)), "text/xml"
		elif cale == "web/proba":
			R.ocupat = q.get("ocupat") == "1"
			b, fel = str(R.ocupat), "text/plain"
		else:
			return self.send_error(404)
		b = ('<?xml version="1.0" encoding="UTF-8"?>\n' + b if fel == "text/xml" else b).encode()
		self.send_response(200)
		self.send_header("Content-Type", fel)
		self.send_header("Content-Length", str(len(b)))
		self.end_headers()
		self.wfile.write(b)

	def trimite(self, cale):
		t0, baza, cu, pid, ultim, prim = time.monotonic(), None, 0, None, 0, None
		while True:
			with open(cale, "rb") as f:
				inc = f.read(2000)
				f.seek(next(i for i in range(188) if inc[i] == 0x47 and inc[i + 188] == 0x47 and inc[i + 376] == 0x47))
				prim = None
				while b := bytearray(f.read(BUC)):
					for k in range(0, len(b) - 187, 188):
						x = pcr(b[k:k + 12])
						if x and pid in (None, x[0]):
							pid = x[0]
							if prim is None:
								prim = x[1]
								if baza is not None:		# goes on 40 ms after the last time of the round before
									cu = ultim + 3600 - prim
								else:
									baza = prim
							ultim = x[1] + cu
							w = ((ultim - baza) & 0x1FFFFFFFF) / 90000 - (time.monotonic() - t0) - 0.3
							if 0 < w < 5:
								time.sleep(w)
						if cu:
							muta(b, k, cu)
					self.wfile.write(b)


class S(socketserver.ThreadingMixIn, http.server.HTTPServer):
	daemon_threads = allow_reuse_address = True


if __name__ == "__main__":
	threading.stack_size(256 * 1024)
	# Enigma2 refuses its own loopback address as a fallback tuner. Keep this test local on a second address.
	S(("127.0.0.2" if sys.argv[3:] == ["second"] else "127.0.0.1", PORT), R).serve_forever()
