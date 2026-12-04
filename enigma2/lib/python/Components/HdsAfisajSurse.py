# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Surse independente pentru panou. Numai citire, limite de timp si marime."""
import datetime as dt
import io
import json
import math
import os
import re
import socket
import ssl
import tempfile
import time
from urllib.parse import urlsplit
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request


def descarca(adresa, tipuri, limita=262144, date=None, antete=None, trunchiaza=False):
	u = urlsplit(adresa)
	if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password or len(adresa) > 1024:
		raise ValueError("Adresa")
	class FaraRedirect(HTTPRedirectHandler):
		def redirect_request(self, *a, **k):
			return None
	try:
		raspuns = build_opener(FaraRedirect).open(Request(adresa, data=date, headers=antete or {}), timeout=3)
	except HTTPError as e:
		e.close()
		raise
	with raspuns as r:
		if r.headers.get_content_type() not in tipuri:
			raise ValueError("Tip continut")
		termen = time.monotonic() + 6
		b = bytearray()
		maxim = limita if trunchiaza else limita + 1
		citeste = getattr(r, "read1", r.read)
		while len(b) < maxim:
			if time.monotonic() > termen:
				raise TimeoutError("Termen HTTP")
			parte = citeste(min(65536, maxim - len(b)))
			if not parte:
				break
			b.extend(parte)
		if len(b) > limita:
			raise ValueError("Marime continut")
		return bytes(b)


def imagine(adresa, memo):
	from PIL import Image, ImageOps
	b = descarca(adresa, ("image/jpeg", "image/png"), 4 * 1024 * 1024)
	with Image.open(io.BytesIO(b)) as im:
		if im.width * im.height > 20000000:
			raise ValueError("Marime imagine")
		im.draft("RGB", (1920, 1080))
		im = ImageOps.contain(ImageOps.exif_transpose(im).convert("RGB"), (1920, 1080))
		dosar = memo.setdefault("dosar_imagini", tempfile.TemporaryDirectory(prefix="hds-afisaj-"))
		cale = os.path.join(dosar.name, "internet.png")
		im.save(cale + ".part", format="PNG")
		os.replace(cale + ".part", cale)
		return cale


def coperta(cale):
	from Components.HdsAfisajDate import calePanou
	cale = calePanou(cale)
	if not cale:
		return ""
	baza, _ = os.path.splitext(cale)
	for c in (baza + ".jpg", baza + ".png", os.path.join(os.path.dirname(cale), "cover.jpg"),
			os.path.join(os.path.dirname(cale), "folder.jpg")):
		if os.path.isfile(c) and os.path.getsize(c) <= 16 * 1024 * 1024:
			return c
	return ""


def luna(acum):
	# Aproximatie vizuala cu luna sinodica medie, epoca luna noua 06.01.2000 UTC.
	faza = ((acum - 947182440) / (29.53059 * 86400)) % 1
	return dict(faza=faza, iluminare=(1 - math.cos(2 * math.pi * faza)) / 2)


def agenda(sursa, acum):
	from icalendar import Calendar
	from dateutil.rrule import rrulestr, rruleset
	from Components.HdsAfisajDate import calePanou
	if sursa.startswith(("http://", "https://")):
		b = descarca(sursa, ("text/calendar", "text/plain", "application/ics"))
	else:
		cale = calePanou(sursa)
		if not cale or not cale.lower().endswith(".ics"):
			return []
		with open(cale, "rb") as f:
			b = f.read(262145)
		if len(b) > 262144:
			raise ValueError("Marime agenda")
	cal = Calendar.from_ical(b)
	utc = dt.timezone.utc
	azi = dt.datetime.fromtimestamp(acum, utc)
	limita = azi + dt.timedelta(days=31)
	def data(v):
		if not isinstance(v, dt.datetime):
			return dt.datetime.combine(v, dt.time()).astimezone()
		return v if v.tzinfo else v.astimezone()
	evenimente = cal.walk("VEVENT")
	if len(evenimente) > 500:
		raise ValueError("Prea multe evenimente")
	exceptii = {(str(e.get("UID", "")), data(e.decoded("RECURRENCE-ID")))
		for e in evenimente if e.get("RECURRENCE-ID")}
	rez = []
	for e in evenimente:
		if not e.get("DTSTART") or str(e.get("STATUS", "")) == "CANCELLED":
			continue
		start = data(e.decoded("DTSTART"))
		sfarsit = data(e.decoded("DTEND")) if e.get("DTEND") else start + e.decoded("DURATION", dt.timedelta(days=1) if type(e.decoded("DTSTART")) is dt.date else dt.timedelta())
		durata = max(dt.timedelta(), sfarsit - start)
		reguli = rruleset();reguli.rdate(start)
		if e.get("RRULE"):
			text = e["RRULE"].to_ical().decode("ascii")
			# Agendele au evenimente zilnice sau mai rare. O regula pe secunde poate consuma lucratorul nelimitat.
			if any("FREQ=" + n in text for n in ("SECONDLY", "MINUTELY", "HOURLY")) or start.year < azi.year - 20:
				continue
			reguli.rrule(rrulestr(text, dtstart=start))
		for nume, f in (("RDATE", reguli.rdate), ("EXDATE", reguli.exdate)):
			valori = e.get(nume, [])
			for v in valori if isinstance(valori, list) else [valori]:
				for d in getattr(v, "dts", []):
					f(data(d.dt))
		for moment in reguli.xafter(azi - durata, count=32, inc=True):
			if moment > limita:
				break
			if not e.get("RECURRENCE-ID") and (str(e.get("UID", "")), moment) in exceptii:
				continue
			rez.append(dict(ora=moment.timestamp(), titlu=str(e.get("SUMMARY", ""))[:160],
				zi=type(e.decoded("DTSTART")) is dt.date))
	return sorted(rez, key=lambda e:e["ora"])[:8]


def statie(adresa):
	# WeatherLink Live Local API: temperaturile senzorului ISS sunt Fahrenheit.
	d = json.loads(descarca(adresa.rstrip("/") + "/v1/current_conditions", ("application/json",)))
	rez = []
	for c in d.get("data", {}).get("conditions", []):
		if c.get("temp") is not None:
			rez.append("%.1f°C" % ((float(c["temp"]) - 32) * 5 / 9))
			if c.get("hum") is not None:
				rez.append("%d%%" % float(c["hum"]))
			if c.get("wind_speed_last") is not None:
				rez.append("%.1f km/h" % (float(c["wind_speed_last"]) * 1.609344))
			break
	return " · ".join(rez)


def gazda(text):
	# Gazda simpla, IPv4, IPv6 sau nume DNS. Fara cale, comenzi sau date de acces.
	if not isinstance(text, str) or not re.fullmatch(r"[a-zA-Z0-9.:%_-]{1,253}", text):
		raise ValueError("Gazda")
	return text


class Apeluri:
	def __init__(self, host, fel="fritz"):
		self.host = gazda(host)
		if fel not in ("fritz", "ncid"):
			raise ValueError("Protocol telefon")
		self.fel = fel
		self.sock = None
		self.tampon = b""
		self.urmator = 0
		self.text = ""
		self.expira = 0

	def inchide(self):
		if self.sock is not None:
			self.sock.close();self.sock = None

	def citeste(self, acum):
		if self.sock is None and acum >= self.urmator:
			self.urmator = acum + 60
			self.sock = socket.create_connection((self.host, 3333 if self.fel == "ncid" else 1012), timeout=2)
			self.sock.settimeout(.05)
		if self.sock is not None:
			try:
				b = self.sock.recv(8192)
				if not b:
					self.inchide()
				self.tampon = (self.tampon + b)[-16384:]
				while b"\n" in self.tampon:
					linie, self.tampon = self.tampon.split(b"\n", 1)
					text = linie.decode("utf-8", "replace").strip()
					if self.fel == "ncid":
						prefix, _, campuri = text.partition(":")
						parti = campuri.strip().strip("*").split("*")
						d = dict(zip(parti[::2], parti[1::2]))
						if prefix in ("CID", "CIDOUT"):
							self.text = " · ".join(d[k][:160] for k in ("NAME", "NMBR") if d.get(k) and d[k] not in ("NO NAME", "NO-NAME", "NO-NUMBER", "-"))
							self.expira = acum + 120
						elif prefix == "CIDINFO" and d.get("RING") == "0":
							self.expira = acum + 10
						continue
					p = text.split(";")
					if len(p) > 3 and p[1] in ("RING", "CALL", "CONNECT"):
						self.text = p[3 if p[1] == "RING" else 4] if len(p) > 4 else ""
						self.expira = acum + 120
					elif len(p) > 1 and p[1] == "DISCONNECT":
						self.expira = acum + 10
			except socket.timeout:
				pass
			except OSError:
				self.inchide()
		return self.text if acum < self.expira else ""


def posta(cale):
	import imaplib
	import stat
	from Components.HdsAfisajDate import calePanou
	cale = calePanou(cale)
	if not cale or not cale.lower().endswith(".json"):
		return ""
	fd = os.open(cale, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
	with os.fdopen(fd, "rb") as f:
		st = os.fstat(f.fileno())
		if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o077:
			raise ValueError("Permisiuni cont posta")
		c = json.loads(f.read(8192))
	with imaplib.IMAP4_SSL(gazda(c["server"]), port=int(c.get("port", 993)),
			ssl_context=ssl.create_default_context(), timeout=3) as client:
		client.login(c["utilizator"], c["parola"])
		tip, raspuns = client.status("INBOX", "(UNSEEN)")
		if tip != "OK":
			raise ValueError("Stare posta")
		m = re.search(rb"UNSEEN\s+(\d+)", b" ".join(raspuns))
		return m.group(1).decode("ascii") if m else ""


def salveazaPosta(server, utilizator, parola, port="993", dosar="/etc/enigma2/hds-afisaj"):
	"""Contul ramane local, separat de config si de raspunsurile web. Apel numai pe lucrator."""
	gazda(server)
	if not isinstance(utilizator, str) or not utilizator.strip() or len(utilizator) > 320 or any(ord(c) < 32 for c in utilizator):
		raise ValueError("Cont posta")
	if not isinstance(parola, str) or not parola or len(parola) > 1024 or "\x00" in parola:
		raise ValueError("Cont posta")
	port = int(port)
	if not 1 <= port <= 65535:
		raise ValueError("Port")
	os.makedirs(dosar, mode=0o700, exist_ok=True)
	if os.path.islink(dosar):
		raise ValueError("Dosar cont posta")
	os.chmod(dosar, 0o700)
	fd, temporar = tempfile.mkstemp(prefix=".posta-", dir=dosar)
	try:
		with os.fdopen(fd, "w", encoding="utf-8") as f:
			os.chmod(temporar, 0o600)
			json.dump(dict(server=server, utilizator=utilizator, parola=parola, port=port), f, ensure_ascii=False)
		os.replace(temporar, os.path.join(dosar, "posta.json"))
	finally:
		if os.path.exists(temporar):
			os.unlink(temporar)
	return os.path.join(dosar, "posta.json")


def audio(host, fel="sonos"):
	from xml.etree import ElementTree as ET
	host = gazda(host)
	if ":" in host:
		host = "[" + host + "]"
	if fel == "yamaha":
		d = json.loads(descarca("http://%s/YamahaExtendedControl/v1/netusb/getPlayInfo" % host, ("application/json",)))
		if d.get("response_code") != 0:
			raise ValueError("Stare MusicCast")
		if d.get("playback") == "stop":
			return ""
		return " · ".join(str(d[k])[:160] for k in ("artist", "track", "album") if d.get(k))
	if fel == "bluos":
		b = descarca("http://%s:11000/Status" % host, ("text/xml", "application/xml"))
		if b"<!DOCTYPE" in b.upper() or b"<!ENTITY" in b.upper():
			raise ValueError("XML")
		d = {e.tag:e.text for e in ET.fromstring(b)}
		if d.get("state") in ("stop", "idle"):
			return ""
		return " · ".join(d[k][:160] for k in ("title1", "title2", "title3") if d.get(k))
	if fel != "sonos":
		raise ValueError("Protocol audio")
	urn = "urn:schemas-upnp-org:service:AVTransport:1"
	corp = ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
		's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
		'<u:GetPositionInfo xmlns:u="%s"><InstanceID>0</InstanceID></u:GetPositionInfo>'
		'</s:Body></s:Envelope>' % urn).encode("utf-8")
	b = descarca("http://%s:1400/MediaRenderer/AVTransport/Control" % host,
		("text/xml", "application/xml"), date=corp,
		antete={"Content-Type":"text/xml; charset=utf-8", "SOAPACTION":'"%s#GetPositionInfo"' % urn})
	if b"<!DOCTYPE" in b.upper() or b"<!ENTITY" in b.upper():
		raise ValueError("XML")
	root = ET.fromstring(b)
	meta = next((e.text for e in root.iter() if e.tag.rsplit("}", 1)[-1] == "TrackMetaData"), "")
	if not meta or meta == "NOT_IMPLEMENTED":
		return ""
	if "<!DOCTYPE" in meta.upper() or "<!ENTITY" in meta.upper():
		raise ValueError("XML")
	d = ET.fromstring(meta)
	return " · ".join(e.text[:160] for e in d.iter() if e.tag.rsplit("}", 1)[-1] in ("title", "creator") and e.text)
