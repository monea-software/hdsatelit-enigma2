# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""mDNS discovery limited and transcription only on the home network."""
import http.client
import ipaddress
import json
import socket
import struct
import time

SERVICIU = "_hds-vorbire._tcp.local"
_ultim = {"la": 0, "server": None, "motiv": "casa_lipsa"}


def stare():
	return {"motiv": _ultim["motiv"]}


def mesaj():
	from Components.HdsVorbire import _t
	return _t("Nu am găsit calculatorul pentru recunoașterea vorbirii în rețeaua casei. Până atunci folosesc internetul.") \
		if _ultim["motiv"] else ""


def inCasa(adresa):
	try:
		v = ipaddress.ip_address(adresa)
		return v.version == 4 and any(v in ipaddress.ip_network(n) for n in
			("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "127.0.0.0/8"))
	except ValueError:
		return False


def _nume(b, poz, vazute=None):
	vazute = set() if vazute is None else set(vazute)
	if poz in vazute or len(vazute) > 16:
		raise ValueError("dns")
	vazute.add(poz)
	p = poz
	parti = []
	while p < len(b):
		n = b[p]
		p += 1
		if n == 0:
			return ".".join(parti).lower(), p
		if n & 0xc0 == 0xc0:
			if p >= len(b):
				raise ValueError("dns")
			next_ = ((n & 63) << 8) | b[p]
			x, _ = _nume(b, next_, vazute)
			return ".".join(parti + [x]).lower(), p+1
		if n > 63 or p+n > len(b) or len(parti) > 32:
			raise ValueError("dns")
		parti.append(b[p:p+n].decode("ascii"))
		p += n
	raise ValueError("dns")


def citesteDns(b):
	if len(b) < 12 or len(b) > 16384:
		raise ValueError("dns")
	_, flags, q, an, ns, ar = struct.unpack("!6H", b[:12])
	if not flags & 0x8000 or q > 32 or an+ns+ar > 128:
		raise ValueError("dns")
	p = 12
	for i in range(q):
		_, p = _nume(b, p)
		p += 4
	rez = []
	for i in range(an+ns+ar):
		nume, p = _nume(b, p)
		if p+10 > len(b):
			raise ValueError("dns")
		fel, clasa, ttl, n = struct.unpack("!HHIH", b[p:p+10])
		p += 10
		if p+n > len(b):
			raise ValueError("dns")
		if clasa & 0x7fff == 1 and ttl:
			if fel == 1 and n == 4:
				rez.append((nume, fel, socket.inet_ntoa(b[p:p+4])))
			elif fel == 12:
				rez.append((nume, fel, _nume(b, p)[0]))
			elif fel == 33 and n >= 7:
				rez.append((nume, fel, (struct.unpack("!H", b[p+4:p+6])[0], _nume(b, p+6)[0])))
		p += n
	return rez


def descopera(stop, termen=1.0):
	name = b"".join(bytes([len(x)]) + x.encode("ascii") for x in SERVICIU.split(".")) + b"\0"
	packet = struct.pack("!6H", 0, 0, 1, 0, 0, 0) + name + struct.pack("!HH", 12, 0x8001)
	records = []
	with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
		s.settimeout(0.05)
		s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
		s.sendto(packet, ("224.0.0.251", 5353))
		end = time.monotonic()+termen
		while not stop.is_set() and time.monotonic() < end:
			try:
				b, peer = s.recvfrom(16385)
				if inCasa(peer[0]):
					records = (records + citesteDns(b))[:512]
			except (ValueError, UnicodeError, socket.timeout):
				continue
	instances = {v for n, t, v in records if n == SERVICIU and t == 12}
	addresses = dict((n, v) for n, t, v in records if t == 1 and inCasa(v))
	return sorted({(addresses[v[1]], v[0]) for n, t, v in records if t == 33 and n in instances
		and v[1] in addresses and 0 < v[0] < 65536})[:4]


def _cerere(server, metoda, corp=None, limba="", termen=4.0):
	ip, port = server
	if not inCasa(ip) or not 0 < int(port) < 65536:
		raise ValueError("casa")
	c = http.client.HTTPConnection(ip, port, timeout=termen)
	try:
		c.request(metoda, "/api/hds-vorbire", body=corp,
			headers={"Content-Type": "audio/wav", "X-HDS-Language": limba} if corp is not None else {})
		r = c.getresponse()
		if r.status != 200:
			raise ValueError("server")
		b = r.read(65537)
		if len(b) > 65536:
			raise ValueError("raspuns")
		return json.loads(b)
	finally:
		c.close()


def recunoaste(date, limba, stop):
	if stop.is_set() or not date or len(date) > 256044 or limba not in ("ro", "en", "de"):
		raise ValueError("limba")
	if time.monotonic() - _ultim["la"] >= 60 or not _ultim["la"]:
		_ultim.update(la=time.monotonic(), server=None)
		for server in descopera(stop):
			if stop.is_set():
				raise ValueError("oprit")
			try:
				j = _cerere(server, "GET", termen=0.3)
				if j.get("protocol") == 1 and limba in j.get("languages", []):
					_ultim["server"] = server
					break
			except (ValueError, OSError, http.client.HTTPException):
				pass
	server = _ultim["server"]
	if not server or stop.is_set():
		_ultim["motiv"] = "casa_lipsa"
		raise ValueError("casa")
	try:
		j = _cerere(server, "POST", date, limba)
		if not isinstance(j.get("text"), str) or j.get("language") != limba or len(j["text"]) > 1200:
			raise ValueError("raspuns")
		if stop.is_set():
			raise ValueError("oprit")
		_ultim["motiv"] = ""
		return j["text"], limba, "casa"
	except (ValueError, OSError, http.client.HTTPException):
		_ultim["motiv"] = "casa_lipsa"
		raise ValueError("casa")
