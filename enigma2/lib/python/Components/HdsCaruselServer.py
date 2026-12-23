# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCaruselServer.py: HbbTV application that comes only through the channel's DSM-CC carousel, given to the browser through
# a small receiver HTTP server. The browser does not know the dvb: scheme, so the address
# dvb://<onid>.<tsid>.<sid>.<component_tag>/<path> (ETSI TS 102 851, ETSI TS 102 796 ch. 9.2) becomes
# http://127.0.0.1:<port>/<path>: the server root is the carousel root, so relative page addresses and those starting with "/" work
# as in the carousel. Remaining full dvb:// addresses in the page are rewritten by the HbbTV script in the page
# (Plugins/Extensions/HdsNavigator/hds-hbbtv.js), according to "carousel" from the configuration given to the page (info()).
#
# SESSION (SesiuneCarusel): carousel reader (Components/HdsCaruselDemux.CititorCarusel, on its thread: PMT, then
# carousel tracks; tree written to DOSAR_CARUSEL/<onid>.<tsid>.<sid>.<tag> and kept up to date while running:
# new modules, new files) and the server, over the same folder. stop() stops both and deletes the folder; at
# startup enigma2 clean() deletes what remains. Size limits are those from HdsCarusel.
#
# SERVER (ServerCarusel): only on 127.0.0.1, only GET (any other method: 405); Host header must be 127.0.0.1:<port>
# or localhost:<port> (an internet page does not reach here through a name pointing to 127.0.0.1). The requested
# path is decoded, each piece passes through HdsCarusel.nume_sigur (no empty pieces, ".", "..", "/" or "\" encoded,
# control characters, names too long), the real path (no symbolic links on the way) must remain in the folder, and the
# file is opened with O_NOFOLLOW and sent only if it is a regular file. A folder gives the names inside separated
# by commas (ETSI TS 102 796 V1.2.1, Table 10). MIME type: content_type_descriptor of the file from the carousel
# (manifest, folder + ".json"), otherwise by extension (TYPES); an .html or .htm page without a descriptor is XHTML
# (application/vnd.hbbtv.xhtml+xml, like internet applications) only when declared as such (<?xml header or XHTML
# namespace), otherwise text/html. Each response has Cache-Control: no-store (carousel changes while the application
# runs) and X-Content-Type-Options: nosniff. A file that has not yet arrived is waited for at most ASTEPTARE_FISIER_S,
# only while the carousel is not complete. At most MAX_CERERI requests at once, each with a timeout.
#
# PORT: PORT_BAZA + crc32(carousel identity) % PORT_PLAJA, so the same carousel always has the same origin
# (browser application data remains from one startup to another), and two carousels have different origins, like
# dvb:// addresses on TVs; occupied: next PORT_INCERCARI ports, then one given by the system.
#
# Top part (identity, port_pentru, imparte_cale, adresa_in_baza, din_dvb, adresa_aplicatie, cale_pe_disc, tip_fisier)
# and ServerCarusel do not import enigma2; SesiuneCarusel receives the source and clock in tests.

from __future__ import absolute_import

import json
import os
import re
import shutil
import socket
import socketserver
import stat
import sys
import threading
import time
import zlib

from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import quote, unquote, urlsplit

try:
	from Components import HdsCarusel as C
	from Components import HdsCaruselDemux as D
except ImportError:  # on PC: module folder is in sys.path
	import HdsCarusel as C
	import HdsCaruselDemux as D

GAZDA = "127.0.0.1"
DOSAR_CARUSEL = "/tmp/hds-carusel"
PORT_BAZA, PORT_PLAJA, PORT_INCERCARI = 18100, 800, 8
ASTEPTARE_FISIER_S = 8.0      # request for a file that has not yet arrived, while the carousel is not complete
PAS_ASTEPTARE_S = 0.2
TERMEN_CERERE_S = 15          # a connection that sends nothing within this is closed
MAX_CERERI = 16
MAX_CALE = 2048
BUCATA = 64 * 1024
OPRIRE_FIR_S = 2.0

TIP_XHTML = "application/vnd.hbbtv.xhtml+xml"
TIPURI = {
	".html": "text/html", ".htm": "text/html", ".xhtml": TIP_XHTML, ".cehtml": TIP_XHTML,
	".js": "application/javascript", ".css": "text/css", ".json": "application/json", ".xml": "application/xml",
	".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".svg": "image/svg+xml",
	".bmp": "image/bmp", ".ico": "image/x-icon", ".webp": "image/webp", ".txt": "text/plain",
	".ttf": "font/ttf", ".otf": "font/otf", ".woff": "font/woff", ".woff2": "font/woff2",
	".mp3": "audio/mpeg", ".aac": "audio/aac", ".mp4": "video/mp4",
}
TIP_NECUNOSCUT = "application/octet-stream"
_TIP_BUN = re.compile(r"^[a-z0-9][a-z0-9.+-]{0,40}/[a-z0-9][a-z0-9.+-]{0,80}$")
_HEX = re.compile(r"^[0-9a-fA-F]{1,8}$")
# what remains unencoded from an AIT path (characters allowed in a URL path and "%" already placed)
_SIGURE = "/%:@!$&'()*+,;=-._~"


def _jurnal(text):
	print("[HdsCaruselServer] %s" % text)


# ---------------------------------------------------------------- addresses (clean)

def identitate(onid, tsid, sid, tag):
	"""Carousel origin in the format from ETSI TS 102 796 V1.4.1 ch. 6.3.2 (hex, lowercase): "onid.tsid.sid.tag"."""
	return "%x.%x.%x.%x" % (onid, tsid, sid, tag)


def port_pentru(ident):
	"""Preferred carousel port (see header): same for the same identity."""
	return PORT_BAZA + (zlib.crc32(ident.encode("ascii", "replace")) & 0xFFFFFFFF) % PORT_PLAJA


def imparte_cale(cale):
	"""Initial path from AIT (simple_application_location, e.g., "index.html?x=1#y", can start with "/")
	-> (file path without leading "/", rest "?...#..." as is)."""
	cale = (cale or u"").strip()
	m = re.match(r"^([^?#]*)(.*)$", cale, re.S)
	return m.group(1).lstrip(u"/"), m.group(2)


def _cod(text, sigure):
	"""Control characters and encoded spaces, rest as is (an already encoded address remains the same)."""
	return quote(re.sub(r"[\x00-\x1f\x7f]", u"", text), safe=sigure)


def adresa_in_baza(baza, cale):
	"""Initial path from AIT placed over the server base (http://127.0.0.1:<port>/)."""
	fisier, rest = imparte_cale(cale)
	return baza + _cod(fisier, _SIGURE) + _cod(rest, _SIGURE + "?#")


def fisier_pornire(cale):
	"""Disk path (in carousel, decoded) of the startup file from the initial AIT path."""
	return unquote(imparte_cale(cale)[0])


def din_dvb(url, carusel):
	"""A full dvb:// address of the served carousel (ETSI TS 102 851 Table 1: dvb://<onid>.[<tsid>].<sid>.<tag>
	[$<carousel_id>]<path>, numbers in hex, tsid can be missing) -> local address (base + path), or None for anything else:
	other carousel, other service, dvb://current.ait/..., a channel without component_tag. carousel = info() of the
	session: {"base", "onid", "tsid", "sid", "tag"}."""
	if not carusel or not isinstance(url, str):
		return None
	m = re.match(r"^\s*dvb://([^/?#]*)([/?#].*)?$", url, re.I | re.S)
	if not m:
		return None
	parti = m.group(1).split("$", 1)[0].split(".")
	if len(parti) != 4:
		return None
	for i, (p, cheie) in enumerate(zip(parti, ("onid", "tsid", "sid", "tag"))):
		if p == u"" and i == 1:
			continue
		if not _HEX.match(p) or int(p, 16) != carusel.get(cheie):
			return None
	rest = m.group(2) or u"/"
	return carusel["baza"] + (rest.lstrip(u"/") if rest.startswith(u"/") else rest)


def adresa_aplicatie(aplicatie, carusel):
	"""createApplication(dvb://current.ait/<org>.<app>) to an application of the same carousel -> local address (base + its initial
	path), or None when the application does not arrive via the served carousel (different component_tag, different service)."""
	t = C.transport_carusel(aplicatie)
	if not carusel or t is None or t.get("la_distanta") or t.get("tag") != carusel.get("tag"):
		return None
	return adresa_in_baza(carusel["baza"], (aplicatie or {}).get("cale") or u"")


# ---------------------------------------------------------------- paths and types (clean)

def cale_pe_disc(radacina, cale_url):
	"""Path part of the request (with %xx) -> (real path in root, names from carousel as tuple) or None when not
	allowed: empty parts (except "/" at the end), ".", "..", encoded "/" or "\\", control characters, names too long,
	a symbolic link on the way, a path that exits the root."""
	if not isinstance(cale_url, str) or not cale_url.startswith(u"/") or len(cale_url) > MAX_CALE:
		return None
	try:
		text = unquote(cale_url, errors="strict")
	except (UnicodeDecodeError, ValueError):
		return None
	parti = text[1:].split(u"/")
	if parti and parti[-1] == u"":
		parti.pop()
	nume = []
	for p in parti:
		n = C.nume_sigur(p.encode("utf-8"))
		if n is None or n != p:
			return None
		nume.append(n)
	baza = os.path.realpath(radacina)
	p = os.path.join(baza, *[C._pe_disc(x) for x in nume]) if nume else baza
	real = os.path.realpath(p)
	if os.path.normcase(real) != os.path.normcase(os.path.normpath(p)):
		return None
	if real != baza and not os.path.normcase(real).startswith(os.path.normcase(baza) + os.sep):
		return None
	return real, tuple(nume)


def _declarat_xhtml(inceput):
	cap = bytes(inceput or b"")[:4096].lstrip(b"\xef\xbb\xbf \t\r\n")
	return cap.startswith(b"<?xml") or b"http://www.w3.org/1999/xhtml" in cap


def tip_fisier(nume, descriptor=None, inceput=b""):
	"""MIME type of a file from the carousel: its content_type_descriptor, when it has a good format; otherwise
	by extension (TYPES, unknown: TIP_NECUNOSCUT); an .html or .htm page without a descriptor is XHTML only when its first
	bytes (start) declare it so."""
	d = (descriptor or u"").strip().lower() if isinstance(descriptor, str) else u""
	if d and _TIP_BUN.match(d):
		return d
	t = TIPURI.get(os.path.splitext(nume or u"")[1].lower(), TIP_NECUNOSCUT)
	if t == "text/html" and _declarat_xhtml(inceput):
		return TIP_XHTML
	return t


# ---------------------------------------------------------------- server

class _Server(ThreadingMixIn, HTTPServer):
	daemon_threads = True
	allow_reuse_address = os.name != "nt"     # on Windows it would leave two servers on the same port
	request_queue_size = 32                   # the browser opens multiple connections at once (5 from the base class)

	def __init__(self, adresa, cereri, carusel):
		self.carusel = carusel
		self._active = 0
		self._zavor_active = threading.Lock()
		HTTPServer.__init__(self, adresa, cereri)

	def server_bind(self):
		# without getfqdn() from HTTPServer.server_bind (a name lookup at startup)
		socketserver.TCPServer.server_bind(self)
		self.server_name, self.server_port = GAZDA, self.server_address[1]

	def handle_error(self, cerere, adresa):
		# a connection broken by the browser (page changed, application closed): a short row, without the full trace
		e = sys.exc_info()[1]
		if not isinstance(e, (BrokenPipeError, ConnectionResetError, socket.timeout)):
			_jurnal("cererea: %s" % e.__class__.__name__)

	def process_request(self, cerere, adresa):
		with self._zavor_active:
			if self._active >= MAX_CERERI:
				self.shutdown_request(cerere)
				return
			self._active += 1
		try:
			ThreadingMixIn.process_request(self, cerere, adresa)
		except Exception:
			with self._zavor_active:
				self._active -= 1
			self.shutdown_request(cerere)

	def process_request_thread(self, cerere, adresa):
		try:
			ThreadingMixIn.process_request_thread(self, cerere, adresa)
		finally:
			with self._zavor_active:
				self._active -= 1


class _Cereri(BaseHTTPRequestHandler):
	server_version = "HdsCarusel"
	sys_version = ""
	protocol_version = "HTTP/1.0"
	timeout = TERMEN_CERERE_S

	def log_message(self, *argumente):
		pass

	def _antete(self, cod, tip, lungime, antete=()):
		self.send_response(cod)
		self.send_header("Content-Type", tip)
		self.send_header("Content-Length", str(lungime))
		self.send_header("Cache-Control", "no-store")
		self.send_header("X-Content-Type-Options", "nosniff")
		for k, v in antete:
			self.send_header(k, v)
		self.end_headers()

	def _scurt(self, cod, corp=b"", antete=()):
		self._antete(cod, "text/plain; charset=utf-8", len(corp), antete)
		self.wfile.write(corp)

	def _refuza(self):
		self._scurt(405, b"", (("Allow", "GET"),))

	do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = do_TRACE = do_CONNECT = _refuza

	def do_GET(self):
		srv = self.server.carusel
		if not srv.gazda_buna(self.headers.get("Host")):
			self._scurt(403)
			return
		try:
			cale = urlsplit(self.path).path
		except ValueError:
			cale = None
		gasit = srv.gaseste(cale)
		if gasit is None:
			self._scurt(404)
			return
		real, nume = gasit
		if os.path.isdir(real):
			try:
				corp = u",".join(sorted(os.listdir(real))).encode("utf-8")
			except OSError:
				self._scurt(404)
				return
			self._scurt(200, corp)
			return
		try:
			fd = os.open(real, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
		except OSError:
			self._scurt(404)
			return
		with os.fdopen(fd, "rb") as f:
			st = os.fstat(f.fileno())
			if not stat.S_ISREG(st.st_mode):
				self._scurt(404)
				return
			inceput = f.read(4096)
			self._antete(200, srv.tip(nume, inceput), st.st_size)
			self.wfile.write(inceput)
			while True:
				b = f.read(BUCATA)
				if not b:
					break
				self.wfile.write(b)


class ServerCarusel(object):
	"""Local server over the carousel folder (see header). ports: those tried first (then one assigned by the system); complete:
	function with no arguments, True when the carousel is full (then a missing file is 404 immediately)."""

	def __init__(self, dosar, porturi=(), complet=None, asteptare_s=ASTEPTARE_FISIER_S):
		self.dosar = dosar
		self.porturi = [p for p in porturi if isinstance(p, int) and 0 < p < 65536]
		self.complet = complet
		self.asteptare_s = asteptare_s
		self.port = None
		self._srv = None
		self._fir = None
		self._oprit = threading.Event()
		self._zavor = threading.Lock()
		self._tipuri = (None, {})

	def porneste(self):
		"""Start listening on 127.0.0.1. -> port."""
		if self._srv is not None:
			return self.port
		srv, eroare = None, None
		for port in self.porturi + [0]:
			try:
				srv = _Server((GAZDA, port), _Cereri, self)
				break
			except (OSError, socket.error) as e:
				eroare = e
		if srv is None:
			raise eroare or OSError("niciun port")
		self._srv = srv
		self.port = srv.server_address[1]
		self._oprit.clear()
		self._fir = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, name="HdsCaruselServer")
		self._fir.daemon = True
		self._fir.start()
		_jurnal("asculta pe %s:%d" % (GAZDA, self.port))
		return self.port

	def opreste(self):
		"""Stop listening; requests waiting for a file end with 404."""
		self._oprit.set()
		srv, self._srv = self._srv, None
		if srv is None:
			return
		try:
			srv.shutdown()
		finally:
			srv.server_close()
		if self._fir is not None:
			self._fir.join(OPRIRE_FIR_S)
		_jurnal("oprit")

	def baza(self):
		return "http://%s:%d/" % (GAZDA, self.port) if self.port else None

	def gazda_buna(self, gazda):
		if not self.port or not isinstance(gazda, str):
			return False
		return gazda.strip().lower() in ("%s:%d" % (GAZDA, self.port), "localhost:%d" % self.port)

	def _complet(self):
		try:
			return bool(self.complet()) if self.complet is not None else False
		except Exception:
			return False

	def gaseste(self, cale):
		"""Requested path -> (real path, name) of a file or folder that exists, or None (refused or missing). A missing
		file is awaited at most asteptare_s while the carousel is not complete."""
		capat = time.time() + self.asteptare_s
		while True:
			r = cale_pe_disc(self.dosar, cale)
			if r is None:
				return None
			if os.path.isfile(r[0]) or os.path.isdir(r[0]):
				return r
			if self._oprit.is_set() or self._complet() or time.time() >= capat:
				return None
			self._oprit.wait(PAS_ASTEPTARE_S)

	def _descriptori(self):
		"""{path from carousel: content_type_descriptor} from manifest (read again only when changed)."""
		cale = self.dosar + ".json"
		try:
			cand = os.stat(cale).st_mtime
		except OSError:
			return {}
		with self._zavor:
			if self._tipuri[0] == cand:
				return self._tipuri[1]
		try:
			with open(cale, encoding="utf-8") as f:
				m = json.load(f)
			tipuri = {x.get("cale"): x.get("tip") for x in m.get("fisiere") or () if isinstance(x, dict) and x.get("tip")}
		except (OSError, ValueError, AttributeError):
			tipuri = {}
		with self._zavor:
			self._tipuri = (cand, tipuri)
		return tipuri

	def tip(self, nume, inceput=b""):
		return tip_fisier(nume[-1] if nume else u"", self._descriptori().get(u"/".join(nume)), inceput)


# ---------------------------------------------------------------- session

def _sterge(cale):
	try:
		if os.path.islink(cale) or os.path.isfile(cale):
			os.remove(cale)
		elif os.path.isdir(cale):
			shutil.rmtree(cale, ignore_errors=True)
	except OSError as e:
		_jurnal("stergerea %s: %s" % (cale, e))


def curata(radacina=DOSAR_CARUSEL):
	"""At enigma2 startup: leftovers from a previous session (an interface crash) are deleted."""
	if os.path.lexists(radacina):
		_sterge(radacina)


class SesiuneCarusel(object):
	"""Carousel of the application chosen on the played channel: reader (on its own thread) and server, over the same folder.

	demux, pid_pmt: of the played channel (HdsAnalizaFlux.parameters); onid, tsid, sid: from its reference; application: from
	AIT (HdsAnalizaFlux.citeste_ait form), with transport via carousel on this service. source, clock, ports: in tests. ValueError
	when the application does not have a carousel on this service or the demux or PMT are unknown."""

	def __init__(self, demux, pid_pmt, onid, tsid, sid, aplicatie, radacina=DOSAR_CARUSEL, sursa=None, ceas=None,
			porturi=None, asteptare_s=ASTEPTARE_FISIER_S):
		t = C.transport_carusel(aplicatie)
		if t is None or t.get("la_distanta") or not isinstance(t.get("tag"), int) or t["tag"] < 0:
			raise ValueError("aplicatia nu are carusel pe acest serviciu")
		if not isinstance(demux, int) or demux < 0 or not isinstance(pid_pmt, int) or not 0 < pid_pmt < 0x1FFF:
			raise ValueError("demux-ul sau PMT-ul canalului nu se stiu")
		self.onid, self.tsid, self.sid, self.tag = onid, tsid, sid, t["tag"]
		self.ident = identitate(onid, tsid, sid, self.tag)
		self.radacina = radacina
		self.dosar = os.path.join(radacina, self.ident)
		self.cale = (aplicatie or {}).get("cale") or u""
		self.fisier = fisier_pornire(self.cale)
		self.cititor = D.CititorCarusel(demux, None, self.dosar, sursa=sursa, ceas=ceas, pmt=(pid_pmt, sid, aplicatie))
		p = port_pentru(self.ident)
		self.server = ServerCarusel(self.dosar, range(p, p + PORT_INCERCARI) if porturi is None else porturi,
			complet=lambda: self.cititor.stare().get("complet"), asteptare_s=asteptare_s)
		self.pornita = False

	def _curata(self):
		for x in (self.dosar, self.dosar + ".json", self.dosar + ".json.nou", self.dosar + ".nou", self.dosar + ".vechi"):
			if os.path.lexists(x):
				_sterge(x)

	def porneste(self):
		"""Empty folder, server, then reader. An exception (port, thread) leaves everything stopped."""
		try:
			if not os.path.isdir(self.radacina):
				os.makedirs(self.radacina, 0o700)
			self._curata()
			self.server.porneste()
			self.cititor.porneste()
			self.pornita = True
		except Exception:
			self.opreste()
			raise
		_jurnal("caruselul %s pornit (pornirea: %s)" % (self.ident, self.fisier or "-"))
		return True

	def baza(self):
		return self.server.baza()

	def adresa(self):
		"""Start address for the browser (initial path from AIT over the local server)."""
		return adresa_in_baza(self.baza(), self.cale)

	def info(self):
		"""What the page receives in settings ("carousel", for hds-hbbtv.js)."""
		return {"baza": self.baza(), "onid": self.onid, "tsid": self.tsid, "sid": self.sid, "tag": self.tag}

	def are_pornirea(self):
		if not self.fisier:
			return False
		parti = self.fisier.split(u"/")
		if any(C.nume_sigur(x.encode("utf-8")) != x for x in parti):
			return False
		return os.path.isfile(os.path.join(self.dosar, *[C._pe_disc(x) for x in parti]))

	def stare(self):
		"""Reader state (HdsCaruselDemux.CititorCarusel.state) plus "startup" (startup file is on disk) and
		"port"."""
		st = self.cititor.stare()
		st["pornire"] = self.are_pornirea()
		st["port"] = self.server.port
		return st

	def opreste(self):
		"""Server and reader stop (filters close on its thread), folder is deleted."""
		try:
			self.server.opreste()
		except Exception as e:
			_jurnal("oprirea serverului: %s" % e)
		self.cititor.opreste(asteapta_s=OPRIRE_FIR_S)
		self._curata()
		if self.pornita:
			_jurnal("caruselul %s oprit" % self.ident)
		self.pornita = False
