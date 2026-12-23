# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDvbIIncercare: tests the internet stream of a DVB-I channel from the user's home and reports what happened, so the
# list can show "works from here", "blocked for your country" (then VPN helps) or "address no longer exists". Only the
# beginning of the stream is requested (DASH manifest or HLS list), following redirects, with a short timeout. Measured
# on real German lists: without VPN they respond 403 after a 307 redirect, with a German address 200; a dead address
# from the list responds 404. No texts for the user here: screens choose the message based on status.
#
# EPG2 (0.7.7, support 058499): only channels that can work enter the bouquet (DVB-I plugin). felScos says by address
# what is not a channel at all: "Freeview Australia" list from registers gives Vimeo clips of 30 s - 2
# min (player.vimeo.com/external/<nr>.mpd, static MPD with length: they start, finish, image stays still), and several
# lists give the DASH-IF test image (livesim.dashif.org). hidden says what test status keeps the channel out of the
# bouquet until the next successful test; an untested channel enters.
#
# DRM1 (0.8.0, support 327835, AS229, SF8008 Italy): 29 from 33 of channels of the Greek list AnixeTV
# (spark3.smart-tv-data.com) are encrypted DASH (ContentProtection cenc + Widevine + PlayReady in manifest); server responds
# 206, but GStreamer lacks a decryptor (stream-error domain=1761 code=1), so they entered the bouquet as good. Now the
# beginning of the manifest is read: an MPD with ContentProtection (any scheme: urn:mpeg:dash:mp4protection:2011 "cenc" alone
# means all encrypted content, key comes only via a DRM system) or an HLS list with EXT-X-KEY / EXT-X-SESSION-KEY
# METHOD=SAMPLE-AES(-CTR) and KEYFORMAT of DRM (Widevine, PlayReady, FairPlay, urn:uuid:) gives the DRM status, hidden from
# the bouquet like other statuses that don't work (the channel remains in DVB-I status and on the web page, with the reason).
# AES-128 (HLS with simple key) works with GStreamer: remains WORKS. What cannot be read remains WORKS. For HLS,
# the media list of the first variant is also read, without video segments or keys.
from __future__ import absolute_import, unicode_literals

import re
import socket
import ssl
import time
import zlib

try:
	from urllib.request import Request, urlopen
	from urllib.error import HTTPError, URLError
	from urllib.parse import urlsplit, urljoin
except ImportError:  # Python 2
	from urllib2 import Request, urlopen, HTTPError, URLError
	from urlparse import urlsplit, urljoin

MERGE = "merge"
OPRIT_TARA = "oprit_tara"
ADRESA_MOARTA = "adresa_moarta"
NU_RASPUNDE = "nu_raspunde"
DRM = "drm"    # DRM1: stream responds but is DRM encrypted (receiver lacks decryptor)

# 403 and 451 = denied for the request origin (geo-blocking); 401 requires an account, so also "not from here"
CODURI_TARA = (401, 403, 451)
CODURI_MOARTA = (404, 410)
# states that keep the channel out of the bouquet (EPG2). DVI2 (0.8.0, Eduard 26.11.2026 17:34-17:36, "don't hide anything"):
# "disabled for country" NO longer hides the channel, because the user can start it with a VPN; it remains in the bouquet with
# its label ("disabled in your country" or "works only in <list country>": Components/ServiceList, web page). Same for DRM: the
# channel remains, with the label "protected (DRM)" and the message at startup (DRM1, HdsFilmRedare "Protected channel
# (DRM)"); their license is PlayReady (DRM2): paid and only for receiver manufacturers, so the image cannot play them (DRL0412A,
# the message says why: HdsFilmRedare.TXT_DRM_LICENTA).
STARI_ASCUNSE = (ADRESA_MOARTA, NU_RASPUNDE)
# addresses that are not channels (EPG2)
CLIP = "clip"
PROBA = "proba"
# start of a manifest (DRM1: 16 KB, to ensure ContentProtection is caught after a long header); stream is not downloaded
CITITI = 16384

# DRM1: a ContentProtection element (with or without namespace prefix) in an MPD
_MPD = re.compile(r"<(?:[A-Za-z_][\w.-]*:)?MPD[\s>]")
_PROTECTIE_DASH = re.compile(r"<(?:[A-Za-z_][\w.-]*:)?ContentProtection[\s/>]")
# HLS: keys with SAMPLE-AES (FairPlay, Widevine, PlayReady); AES-128 is a simple key, which GStreamer decrypts
_CHEIE_HLS = re.compile(r"^#EXT-X-(?:SESSION-)?KEY:(.*)$", re.M)
_METODA = re.compile(r"(?:^|,)\s*METHOD\s*=\s*\"?([A-Za-z0-9-]+)", re.I)
_FORMAT_CHEIE = re.compile(r"(?:^|,)\s*KEYFORMAT\s*=\s*\"([^\"]*)\"", re.I)
FORMATE_DRM_HLS = ("com.widevine", "com.microsoft.playready", "com.apple.streamingkeydelivery", "urn:uuid:")


def stareDinCod(cod):
	"""status for a final HTTP code (after redirects)"""
	if 200 <= cod < 300:
		return MERGE
	if cod in CODURI_TARA:
		return OPRIT_TARA
	if cod in CODURI_MOARTA:
		return ADRESA_MOARTA
	return NU_RASPUNDE


def felScos(url):
	"""CLIP (timed clip, not a channel), TEST (DASH-IF test pattern), or "" (channel), only by address"""
	try:
		parti = urlsplit(url or "")
		gazda = (parti.hostname or "").lower()
	except (ValueError, AttributeError):
		return ""
	cale = parti.path or ""
	if gazda == "player.vimeo.com" and cale.startswith("/external/"):
		return CLIP
	if (gazda == "dashif.org" or gazda.endswith(".dashif.org")) and "livesim" in (gazda + cale).lower():
		return PROBA
	return ""


def ascunsa(stare):
	"""True when the channel with this test status is excluded from the bouquet (failed home test)"""
	return stare in STARI_ASCUNSE


def _text(octeti):
	if isinstance(octeti, bytes):
		return octeti.decode("utf-8", "replace")
	return octeti or ""


def protejat(octeti):
	"""DRM1: True when the stream start indicates DRM: an MPD with ContentProtection or an HLS list with a SAMPLE-AES /
	SAMPLE-AES-CTR key and DRM KEYFORMAT (FORMATE_DRM_HLS). Anything else (other type of response, AES-128, simple "identity"
	key, unread text): False, meaning the stream remains as the HTTP code says."""
	try:
		text = _text(octeti)
	except Exception:
		return False
	inceput = text.lstrip(u"﻿ \t\r\n")
	if _MPD.search(text) and _PROTECTIE_DASH.search(text):
		# A prefix can end inside a tag. Read actual start events, ignoring
		# comments, CDATA and embedded examples in non-MPD documents.
		if "<!DOCTYPE" in inceput:
			return False
		from xml.etree import ElementTree as ET
		try:
			parser = ET.XMLPullParser(events=("start",))
			parser.feed(inceput)
			events = parser.read_events()
			root = next(events)[1].tag
			if root.rsplit("}", 1)[-1] != "MPD":
				return False
			return any(node.tag == root[:-3] + "ContentProtection" for _, node in events)
		except (ET.ParseError, StopIteration, ValueError):
			return False
	if inceput.startswith("#EXTM3U"):
		for m in _CHEIE_HLS.finditer(text):
			atribute = m.group(1)
			metoda = _METODA.search(atribute)
			if metoda is None or not metoda.group(1).upper().startswith("SAMPLE-AES"):
				continue
			fmt = _FORMAT_CHEIE.search(atribute)
			fmt = (fmt.group(1) if fmt else "").strip().lower()
			if fmt.startswith(FORMATE_DRM_HLS):
				return True
	return False


def _listaMedia(octeti, baza):
	"""First HLS variant, relative to the URL after redirect; None for media playlist."""
	text = _text(octeti).lstrip(u"\ufeff \t\r\n")
	if not text.startswith("#EXTM3U"):
		return None
	asteapta = False
	for rand in text.splitlines():
		rand = rand.strip()
		if rand.startswith("#EXT-X-STREAM-INF:"):
			asteapta = True
		elif asteapta and rand and not rand.startswith("#"):
			adresa = urljoin(baza, rand)
			return adresa if urlsplit(adresa).scheme.lower() in ("http", "https") else ""
	return "" if asteapta else None


def _initializari(data, origin):
	"""Resolve the first video initialization on at most two alternative CDNs."""
	from xml.etree import ElementTree as ET
	text = _text(data)
	if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
		return []
	try:
		root = ET.fromstring(text)
	except ET.ParseError:
		return []
	for element in root.iter():
		element.tag = element.tag.rsplit("}", 1)[-1]
	if root.tag != "MPD":
		return []
	for period in root.findall("Period"):
		for group in period.findall("AdaptationSet"):
			for rep in group.findall("Representation"):
				mime = rep.get("mimeType", group.get("mimeType", ""))
				if group.get("contentType") != "video" and not mime.startswith("video/") and not rep.get("width"):
					continue
				bases, init = [origin], ""
				for node in (root, period, group, rep):
					paths = [(b.text or "").strip() for b in node.findall("BaseURL")]
					if paths:
						if len(paths) * len(bases) > 2:
							return []
						bases = [urljoin(base, path) for base in bases for path in paths]
					template = node.find("SegmentTemplate")
					if template is not None:
						init = template.get("initialization", init)
				for key, field in (("$RepresentationID$", "id"), ("$Bandwidth$", "bandwidth")):
					if rep.get(field):
						init = init.replace(key, rep.get(field))
				if not init or "$" in init:
					return []
				urls = [urljoin(base, init) for base in bases]
				return urls if all(urlsplit(u).scheme in ("http", "https") for u in urls) else []
	return []


def _refuzDash(data, origin, deadline, deschide):
	"""Only explicit refusals on every sampled origin override a successful MPD."""
	try:
		code = 0
		for url in _initializari(data, origin):
			remaining = deadline - time.monotonic()
			if remaining <= 0:
				return 0
			try:
				response = deschide(Request(url, headers={"User-Agent": "HDSatelit"}), timeout=remaining)
			except HTTPError as error:
				response = error
			try:
				code = response.getcode()
			finally:
				response.close()
			if code not in CODURI_TARA:
				return 0
		return code
	except Exception:
		# An incomplete MPD or an inconclusive request must not suppress playback.
		return 0


def _motivRetea(eroare):
	motiv = getattr(eroare, 'reason', eroare)
	if isinstance(motiv, socket.timeout):
		return 'timeout'
	if isinstance(motiv, socket.gaierror):
		return 'dns'
	if isinstance(motiv, ssl.SSLError):
		return 'tls'
	if isinstance(motiv, ValueError):
		return 'invalid'
	return 'network'


def incearca(url, termen=8, deschide=None, diagnostic=None, destinatie=None, verifica_init=True):
	"""(status, code) for the stream address; code 0 when no HTTP response received. 'open' replaces urlopen
	in tests. Do not raise."""
	inceput_proba = time.monotonic()
	def raspunde(stare, cod, motiv):
		if isinstance(diagnostic, dict):
			diagnostic.clear()
			diagnostic.update(motiv=motiv, ms=max(0, min(86400000, int((time.monotonic() - inceput_proba) * 1000))))
		return stare, cod
	if not url or not (url.startswith("http://") or url.startswith("https://")):
		return raspunde(NU_RASPUNDE, 0, 'url')
	deschide = deschide or urlopen
	try:
		pana = time.monotonic() + max(0, float(termen))
		vazute = set()
		for _nivel in range(3):
			ramas = pana - time.monotonic()
			if url in vazute or ramas <= 0:
				return raspunde(NU_RASPUNDE, 0, 'loop' if url in vazute else 'deadline')
			vazute.add(url)
			headers = {"User-Agent": "HDSatelit", "Accept-Encoding": "identity"}
			if destinatie is None:
				headers["Range"] = "bytes=0-%d" % (CITITI - 1)
			cerere = Request(url, headers=headers)
			r = deschide(cerere, timeout=ramas)
			try:
				cod = int(getattr(r, "status", None) or r.getcode())
				if stareDinCod(cod) != MERGE:
					return raspunde(stareDinCod(cod), cod, 'http')
				inceput = r.read(CITITI)
				headere = getattr(r, "headers", {})
				compresie = (headere.get("Content-Encoding", "") or "").strip().lower()
				if compresie in ("gzip", "x-gzip", "deflate"):
					try:
						inceput = zlib.decompressobj(31 if compresie != "deflate" else 15).decompress(inceput, CITITI)
					except zlib.error:
						return raspunde(NU_RASPUNDE, cod, 'compression')
					if not inceput:
						return raspunde(NU_RASPUNDE, cod, 'compression')
				elif compresie not in ("", "identity"):
					return raspunde(NU_RASPUNDE, cod, 'compression')
				baza = r.geturl() if hasattr(r, "geturl") else url
			finally:
				r.close()
			stare = stareDinCod(cod)
			if stare != MERGE:
				return raspunde(stare, cod, 'http')
			if protejat(inceput):
				return raspunde(DRM, cod, 'drm')
			if not _nivel and _MPD.search(_text(inceput)) and urlsplit(baza).scheme in ("http", "https"):
				refuz = verifica_init and _refuzDash(inceput, baza, pana, deschide)
				if refuz:
					return raspunde(OPRIT_TARA, refuz, 'http')
				if destinatie is not None and baza != url:
					destinatie.append(baza)
			urmatoarea = _listaMedia(inceput, baza)
			if urmatoarea is None:
				return raspunde(stare, cod, 'ok')
			if not urmatoarea:
				return raspunde(NU_RASPUNDE, 0, 'manifest')
			url = urmatoarea
		return raspunde(NU_RASPUNDE, 0, 'depth')
	except HTTPError as e:
		e.close()
		return raspunde(stareDinCod(int(e.code)), int(e.code), 'http')
	except (URLError, IOError, ValueError, OSError) as e:
		return raspunde(NU_RASPUNDE, 0, _motivRetea(e))
	except Exception:
		return raspunde(NU_RASPUNDE, 0, 'internal')


def incearcaDetaliat(url, termen=8, deschide=None, verifica_init=True):
	"""Same verdict, with finite reason and duration, without address or exception text."""
	diagnostic = {}
	stare, cod = incearca(url, termen=termen, deschide=deschide, diagnostic=diagnostic, verifica_init=verifica_init)
	return stare, cod, diagnostic


class Zap:
	"""One receiver-side probe per selected channel, on the channel resolver thread."""
	def __init__(self, url):
		self.url = url
		self.refuz = None
		self.destinatie = None

	def __call__(self, service, **kwargs):
		from Components import HdsDvbIDate as D
		channel = D.canalUrl(self.url)
		if not channel:
			return None, None
		target = []
		state, code = incearca(self.url, termen=4, destinatie=target)
		# The runner's service proxy raises on a cancelled request.
		service.getPath()
		if state == OPRIT_TARA:
			self.refuz = (channel.get("nume") or "DVB-I", code)
		if state in (MERGE, OPRIT_TARA, DRM) and (D.stareUrl(self.url)[:2] != (state, code) or D.incercareVeche(self.url)):
			D.noteazaIncercari({self.url: (state, code)})
		self.destinatie = target[0] if target else None
		return self.destinatie, None


def textDiagnostic(pozitie, stare, cod, diagnostic):
	"""Position in the local list identifies the test without sending URL, name, or identifiers."""
	stare = stare if stare in (MERGE, OPRIT_TARA, ADRESA_MOARTA, NU_RASPUNDE, DRM) else NU_RASPUNDE
	motiv = diagnostic.get('motiv') if isinstance(diagnostic, dict) else None
	motiv = motiv if motiv in ('ok', 'url', 'http', 'drm', 'timeout', 'dns', 'tls', 'network', 'invalid',
		'loop', 'deadline', 'compression', 'manifest', 'depth', 'internal') else 'other'
	try:
		cod = max(0, min(599, int(cod)))
		pozitie = max(0, min(1000000, int(pozitie)))
		ms = max(0, min(86400000, int(diagnostic.get('ms', 0))))
	except (AttributeError, TypeError, ValueError, OverflowError):
		cod, pozitie, ms = 0, 0, 0
	return '[HdsDvbI] proba canal_in_lista=%d stare=%s http=%d motiv=%s ms=%d' % (pozitie, stare, cod, motiv, ms)


def incearcaToate(servicii, termen=8, deschide=None, opreste=None):
	"""services = [(id, name, url, type)] as from DVB-I parser; returns {id: (status, code)}. 'stop' (function without
	arguments) interrupts the sequence between two channels, e.g., on screen exit."""
	rez = {}
	for s in servicii:
		if opreste is not None and opreste():
			break
		rez[s[0]] = incearca(s[2], termen=termen, deschide=deschide)
	return rez


def numara(rezultate):
	"""{status: count} for a screen summary"""
	n = {MERGE: 0, OPRIT_TARA: 0, ADRESA_MOARTA: 0, NU_RASPUNDE: 0}
	for stare, _cod in rezultate.values():
		n[stare] = n.get(stare, 0) + 1
	return n
