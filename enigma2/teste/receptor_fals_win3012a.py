# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""WIN3012A: a receiver of the home network that exists only inside this computer (127.0.0.1; started alone, 127.0.0.2, because the program does not
take itself, 127.0.0.1, as fallback receiver), for the tests of "Import channels" on a computer: OpenWebif's /file (names and files of /etc/enigma2),
/web/about, and the stream server, which plays a .ts file for any channel asked for and writes down which one.
    py -3.12 receptor_fals_win3012a.py [--parola] [WEB PORT] [STREAM PORT] [file.ts]        prints every request; ends with Ctrl+C or when its parent closes it"""
import base64
import http.server
import json
import os
import sys
import threading
import time
import urllib.parse

BUCHET = "userbouquet.hotbird_13e.tv"


def lista():
	"""{name: bytes}: a small, correct list with 13.0E (three transponders, five channels), one bouquet and the indexes."""
	tp = [("00820000", "012c", "013e", "s 11785000:29900000:1:4:130:2:0:1:2:0:2"), ("00820000", "1518", "013e", "s 12149000:27500000:1:3:130:2:0:1:1:0:2"),
		("00820000", "2134", "013e", "s 11566000:29900000:0:4:130:2:0:1:2:0:2")]
	sv = [("0d49", "00820000", "012c", "013e", 25, "Proba Unu HD", "Hotbird"), ("0d4a", "00820000", "012c", "013e", 25, "Proba Doi HD", "Hotbird"),
		("1f41", "00820000", "1518", "013e", 1, "Proba Trei", "Hotbird"), ("0b1a", "00820000", "2134", "013e", 1, "Proba Patru", "Hotbird"),
		("0b1b", "00820000", "2134", "013e", 2, "Proba Radio", "Hotbird")]
	l = ["eDVB services /4/", "transponders"]
	for ns, tsid, onid, p in tp:
		l += ["%s:%s:%s" % (ns, tsid, onid), "\t" + p, "/"]
	l += ["end", "services"]
	for sid, ns, tsid, onid, tip, nume, furnizor in sv:
		l += ["%s:%s:%s:%s:%d:0" % (sid, ns, tsid, onid, tip), nume, "p:%s" % furnizor]
	l += ["end", "Have a lot of bugs!", ""]
	b = ["#NAME Hotbird 13E"]
	for sid, ns, tsid, onid, tip, _nume, _f in sv[:4]:
		b.append("#SERVICE 1:0:%X:%X:%X:%X:%X:0:0:0:" % (tip, int(sid, 16), int(tsid, 16), int(onid, 16), int(ns, 16)))
	index = '#NAME Bouquets (TV)\n#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet\n' % BUCHET
	return {"lamedb": "\n".join(l).encode(), BUCHET: ("\n".join(b) + "\n").encode(), "bouquets.tv": index.encode(), "bouquets.radio": b"#NAME Bouquets (Radio)\n",
		"settings": b"config.misc.secret=nu se cere\n", "satellites.xml": b"<satellites/>", "timers.xml": b"<timers/>"}


class Receptor(object):
	def __init__(self, fisiere=None, parola="", web=0, flux=0, film="", ip="127.0.0.1"):
		self.fisiere, self.parola, self.film = lista() if fisiere is None else fisiere, parola, film
		self.cereri, self.canale = [], []
		eu = self

		class Web(http.server.BaseHTTPRequestHandler):
			protocol_version = "HTTP/1.0"

			def log_message(self, *a):
				pass

			def da(self, cod, corp, tip="application/json"):
				self.send_response(cod); self.send_header("Content-Type", tip); self.send_header("Content-Length", str(len(corp)))
				if cod == 401:
					self.send_header("WWW-Authenticate", 'Basic realm="OpenWebif"')
				self.end_headers(); self.wfile.write(corp)

			def do_GET(self):
				u = urllib.parse.urlsplit(self.path); q = dict(urllib.parse.parse_qsl(u.query))
				eu.cereri.append(self.path)
				if eu.parola and self.headers.get("Authorization") != "Basic " + base64.b64encode(eu.parola.encode()).decode():
					return self.da(401, b"401 Authentication required", "text/html")
				if u.path == "/file" and "dir" in q:
					return self.da(200, json.dumps({"result": True, "dirs": [], "files": ["/etc/enigma2/" + n for n in sorted(eu.fisiere)]}).encode())
				if u.path == "/file" and "file" in q:
					n = q["file"].rsplit("/", 1)[-1]
					if n in eu.fisiere:
						return self.da(200, eu.fisiere[n], "application/octet-stream")
					return self.da(200, ("File '%s' not found" % q["file"]).encode(), "text/html")
				if u.path == "/web/about":
					return self.da(200, b"<e2abouts><e2about><e2enigmaversion>2026</e2enigmaversion><e2model>Receptor de proba</e2model></e2about></e2abouts>", "text/xml")
				return self.da(404, b"nimic", "text/html")

		class Flux(http.server.BaseHTTPRequestHandler):
			def log_message(self, *a):
				pass

			def do_GET(self):
				eu.canale.append(urllib.parse.unquote(self.path))
				if not eu.film:
					self.send_response(503); self.end_headers(); return
				self.send_response(200); self.send_header("Content-Type", "video/mpeg"); self.end_headers()
				try:
					marime, t0, trimis = os.path.getsize(eu.film), time.time(), 0
					with open(eu.film, "rb") as f:
						while True:
							b = f.read(188 * 350)
							if not b:
								f.seek(0); continue
							self.wfile.write(b); trimis += len(b)
							time.sleep(max(0.0, trimis / 900000.0 - (time.time() - t0) - 1.0))    # about 7 Mbit/s, like a channel
				except OSError:
					pass
		self.web = http.server.ThreadingHTTPServer((ip, web), Web)
		self.flux = http.server.ThreadingHTTPServer((ip, flux), Flux)
		for s in (self.web, self.flux):
			s.daemon_threads = True
			threading.Thread(target=s.serve_forever, daemon=True).start()

	@property
	def adresa(self):
		return "%s:%d:%d" % (self.web.server_address[0], self.web.server_address[1], self.flux.server_address[1])

	def opreste(self):
		for s in (self.web, self.flux):
			s.shutdown(); s.server_close()


if __name__ == "__main__":
	a = [x for x in sys.argv[1:] if x != "--parola"]
	fis = lista()      # and Favourites, as every receiver has
	fis["userbouquet.favourites.tv"] = b"#NAME Favourites (TV)\n#SERVICE 1:0:19:D49:12C:13E:820000:0:0:0:\n"
	fis["bouquets.tv"] = fis["bouquets.tv"].rstrip(b"\n") + b'\n#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.favourites.tv" ORDER BY bouquet\n'
	r = Receptor(fisiere=fis, parola="root:proba" if "--parola" in sys.argv else "", web=int(a[0]) if a else 0, flux=int(a[1]) if len(a) > 1 else 0, film=a[2] if len(a) > 2 else "", ip="127.0.0.2")
	print("HDS_RECEPTOARE_PROBA=%s:Receptor de proba" % r.adresa, flush=True)
	n = m = 0
	while True:
		time.sleep(0.3)
		for c in r.cereri[n:]:
			print("web  ", c, flush=True)
		for c in r.canale[m:]:
			print("flux ", c, flush=True)
		n, m = len(r.cereri), len(r.canale)
