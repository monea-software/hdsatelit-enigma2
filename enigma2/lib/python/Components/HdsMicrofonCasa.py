# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Server opțional pentru rețeaua locală, compatibil cu HdsVorbireCasa."""
import io
import json
import select
import socket
import struct
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer

from Components import HdsVorbireCasa as V

LIMBI = "ro en fr de it es pt ru uk tr hu pl cs el bg sr hr sl sk nl da sv no fi ar he fa hi ja ko zh ca id vi th ms lt lv et sq mk bs az ka cy eu gl af is be bn ta ur sw".split()
CALE = "/api/hds-vorbire"


def dns(nume):
	return b"".join(bytes([len(s)]) + s.encode("ascii") for s in nume.split(".")) + b"\0"


def raspuns(cerere, ip, port):
	if len(cerere) < 12 or cerere[2] & 128 or cerere[4:6] != b"\0\1":
		return
	if cerere[12:][:len(dns(V.SERVICIU)) + 2].lower() != dns(V.SERVICIU) + b"\0\x0c":
		return
	nume = "hds-" + ip.replace(".", "-")
	instanta = nume + "." + V.SERVICIU
	gazda = nume + ".local"
	def rr(n, t, date):
		return dns(n) + struct.pack("!HHIH", t, 1, 60, len(date)) + date
	return (cerere[:2] + struct.pack("!5H", 0x8400, 0, 1, 0, 2)
		+ rr(V.SERVICIU, 12, dns(instanta))
		+ rr(instanta, 33, struct.pack("!3H", 0, 0, port) + dns(gazda))
		+ rr(gazda, 1, socket.inet_aton(ip)))


def pcm(date):
	"""The samples of a 16 kHz, mono, 16 bit WAV of at most 8 s, as HdsVorbireCasa sends them."""
	with wave.open(io.BytesIO(date), "rb") as w:
		if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (16000, 1, 2):
			raise ValueError("format")
		raw = w.readframes(128001)
	if not raw or len(raw) > 256000:
		raise ValueError("format")
	return raw


class Cerere(BaseHTTPRequestHandler):
	def log_message(self, *args):
		pass

	def trimite(self, date):
		b = json.dumps(date).encode()
		self.send_response(200)
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(b)))
		self.end_headers()
		self.wfile.write(b)

	def do_GET(self):
		if self.path != CALE:
			return self.send_error(404)
		self.trimite({"protocol": 1, "languages": LIMBI})

	def do_POST(self):
		if self.path != CALE:
			return self.send_error(404)
		limba = self.headers.get("X-HDS-Language")
		try:
			n = int(self.headers.get("Content-Length", "0"))
			if not 44 < n <= 256044 or limba not in LIMBI or self.headers.get_content_type() != "audio/wav":
				raise ValueError
			date = self.rfile.read(n)
			if len(date) != n:
				raise ValueError
			raw = pcm(date)
			if not any(raw):
				raise ValueError
		except Exception:
			return self.send_error(400)
		try:
			from Components.HdsVorbire import wavPcm
			text = self.server.motor(wavPcm(raw, 16000, 1), limba, self.server.model, self.server.stop)
		except Exception:
			return self.send_error(503)
		self.trimite({"language": limba, "text": text[:1200]})


class Server(HTTPServer):
	def verify_request(self, request, client_address):
		request.settimeout(4)
		return V.inCasa(client_address[0])


def ruleaza(model, stop, gata=None, adresa=""):
	from Components.HdsMicrofonMotor import local
	with Server((adresa, 0), Cerere) as http, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
		http.model, http.stop, http.motor = model, stop, local
		udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
		udp.bind(("", 5353))
		udp.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton("224.0.0.251") + socket.inet_aton(adresa or "0.0.0.0"))
		if gata:
			gata(http.server_port)
		while not stop.is_set():
			for s in select.select([http, udp], [], [], .25)[0]:
				if s is http:
					http.handle_request()
				else:
					b, peer = udp.recvfrom(1024)
					if not V.inCasa(peer[0]) or dns(V.SERVICIU) not in b.lower():
						continue
					try:
						with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as ruta:
							ruta.connect(peer)
							r = raspuns(b, ruta.getsockname()[0], http.server_port)
						if r:
							udp.sendto(r, peer)
					except OSError:
						continue
