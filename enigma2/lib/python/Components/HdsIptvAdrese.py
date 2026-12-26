# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIptvAdrese: local address of internet channels. A channel from the bouquet has the path http://127.0.0.1:8897/tv/<source>/<key>
# (Components/HdsIptvSurse.py). The relay sends the stream with the source headers. The password does not enter the
# reference. HLS lists also send segments through the relay; the portal may give a different address at each start.
#
# The relay follows provider redirects itself, however many there are (urllib, HdsIptvClient._Redirectionari), and the player never
# receives a 302: GStreamer was crashing with "Found" error at the second jump.
#
# CONNECTION: a subscription usually has a single connection. A new channel from the same source immediately closes the old link (the limit
# is given by the account, s["conexiuni"]), and if the server still counts it, it is retried a few times. Otherwise, fast channel switching
# ends with "too many connections".
#
# BUFFER: for a live stream (no length), a thread reads from the server into a buffer, and the request thread feeds it to the player. Before the first
# byte, it gathers a bit (PREUMPLERE_*), so playback doesn't stutter at start. When the server closes or goes silent, the thread reconnects automatically,
# and the player only sees a pause. Movies (with length and Range) and HLS segments go direct, without a buffer.
#
# METRICS: stareFlux() provides speed, server response time, and buffer status for the channel bar and list.
#
# ONLY on 127.0.0.1, on its own thread, each request on its own thread, so a slow portal doesn't hold up enigma2 (term
# in HdsIptvClient.TERMEN_ADRESA_S). Do not write the address to the log, not even on error. A request with a Host other than
# 127.0.0.1 is refused: a page opened in the receiver browser cannot reach the address via a name leading here. Starts only when
# sources exist (mytest.py and HdsIptvLucru): without sources, it costs nothing.
#
# The file imports nothing from enigma2: PC tests use it as is.

import collections
import hashlib
import os
import re
import socket
import threading
import time
from collections import OrderedDict
from urllib.parse import urljoin, urlsplit

try:
	# IncompleteRead (chunked stream broken by server or link closure) is HTTPException, not OSError
	from http.client import HTTPException
except ImportError:
	HTTPException = OSError
try:
	from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
except ImportError:  # Python 2: without this module nothing starts, streams remain without a local address
	BaseHTTPRequestHandler = object
	ThreadingHTTPServer = None

from Components import HdsIptvSurse as I
from Components import HdsIptvClient as C

_CALE = re.compile(r"^/(tv|proba)/([0-9a-f]{8})/([A-Za-z0-9_.\-]{1,64})$")   # /proba/: Components/HdsIptv4K (not the human)
_GAZDE = ("127.0.0.1:%d" % I.PORT, "localhost:%d" % I.PORT)

ASCULTARE_S = 5       # how long the loop waits between two requests: a request wakes it immediately, so it delays nothing
TAMPON_MAX = 16 * 1024 * 1024       # bytes kept at most for a live stream: reader waits longer than this
SCRIERE_MAX = 512 * 1024            # how much is written to the player at once (iaTot)
PREUMPLERE_OCTETI = 4 * 1024 * 1024  # reserve for sources that send in bursts and then go silent for 2-3 s
PREUMPLERE_S = 4.0                  # first-fill wait ceiling; end/cancel stop it immediately
# ZAP2412A (24.12.2026): this reserve is time every zap waits for, and only some sources need it. A live stream shows by itself how much: how far
# it falls behind its own clock (PCR) within a minute, as long as it is open (_Ceas). Remembered per source, in memory only (_urme): one that
# goes silent for 3 s gets its 3 s from the next channel on; a steady one, or one not known yet, starts as in 0.8.0. A bad channel counts at
# once, a good one only after MASURA_BUNA_S, and three good ones are needed to forget a bad one.
REZERVA_NOUA = (1500 * 1024, 1.5)   # bytes, seconds: whichever comes first
REZERVA_MIN_S = 1.5                 # no source starts with less
REZERVA_MARJA_S = 1.0               # over the silence itself: until the first key frame the player throws away part of the reserve
MASURA_CEAS_S = 60
MASURA_BUNA_S = 15                  # a shorter one cannot say that the source is steady (it can say that it is not)
TERMEN_RAPID_S = 4.0                # a normal 3 s pause should not close a good connection
TERMEN_CITIRE_S = 10                # server goes silent: link is re-established
REINCERCARI_CONEXIUNE = 4           # the server still counts the old connection: we try again, at PAUZA_CONEXIUNE_S
PAUZA_CONEXIUNE_S = 0.8
# FSV (15.11.2026, LinuxSat 164155, "Movies and series"): for a movie, each new request (search at remaining position, a seek, Range redone
# by GStreamer) closes the old link and opens another one immediately; on a subscription with one connection, the server still counts the old
# one for a few seconds and refuses (403, 458...). The "too many connections" window could appear over the movie without another device (the
# movie kept playing: the refused request was an extra one, e.g., ffmpeg's overlapping seek or a HEAD request). Now:
# - a refusal received at most INCHISA_DE_CURAND_S after a source link was closed is also ours, whoever closed it first (before: only
#   when the relay closed it right in the current request; when the player closed first, 403 reached the user immediately);
# - for a movie, episode, archive, or a request with Range, it waits until ASTEPTARE_FILM_S (a zap stays at 4 x 0,8 s): under the 15
#   s timeout of souphttpsrc (lib/service/servicemp3.cpp, HTTP_TIMEOUT), with room for the server response.
INCHISA_DE_CURAND_S = 15.0
ASTEPTARE_FILM_S = 10.0
PAUZA_FILM_S = 1.0
_FILM = re.compile(r"^[ve]\d{1,12}\.[A-Za-z0-9]{1,5}$")   # movies and episodes from Xtream (HdsIptvClient.xtreamAdresa)
RECONECTARI_MAX = 6                 # consecutive, no data between them
SANATOS_S = 30                      # after this many seconds with data, the reconnection counter resets
FEREASTRA_VITEZA_S = 2.0
TERMEN_SCRIERE_S = 120              # player that no longer reads home
# media server movies at all (/media/ and their segments): the first segment of a transcode waits for ffmpeg to start on the
# server (good seconds for 4K HEVC -> H.264 on a NAS); 10 s would stop the movie before it starts (EMT, 15.11.2026)
TERMEN_TRANSCODARE_S = 30

_lacat = threading.Lock()
_canale = {}          # source -> (file sign, {key: fourth column})
_surse = (None, [])   # (file sign, sources)
_server = None
_fir = None
_hls = OrderedDict()   # token -> (source, key, address, time): segments and keys from media lists.
# Sub-list tokens (variants and tracks from the main list) stay separate: a media list with a long window (EBS: 903
# segments; Canal Parlamento: 4800) put thousands of tokens at each refresh and pushed those of sub-lists out of _hls,
# and the player received 404 on the next refresh (channel stopped; DEM, 14.11.2026). Both are removed after use (a
# request moves the token to the end), not by insertion order.
_hlsListe = OrderedDict()
MAX_JETOANE = 8192
MAX_JETOANE_LISTE = 1024
_HLS = re.compile(r'^/hls/([0-9a-f]{8})/([A-Za-z0-9_.\-]{1,64})/([0-9a-f]{24})$')
# /media/: home media server movies (Emby, Jellyfin; Components/HdsVodServere). Server token goes in header, not
# in movie reference: neither bar nor log see it.
_MEDIA = re.compile(r"^/media/([0-9a-f]{8})/([A-Za-z0-9_.\-]{1,64})$")
# sid -> object with adresaFlux(key) -> address or None and anteteFlux(key) -> dict (recorded by HdsVodServere)
ALTE_SURSE = {}


def _semn(cale):
	try:
		st = os.stat(cale)
		return (st.st_mtime_ns, st.st_size, st.st_ino, st.st_ctime_ns)
	except OSError:
		return None


def _sursele():
	global _surse
	semn = _semn(os.path.join(I.DOSAR, "surse.json"))
	with _lacat:
		if _surse[0] == semn and semn is not None:
			return _surse[1]
	surse = I.citesteSurse() if semn is not None else []
	with _lacat:
		_surse = (semn, surse)
	return surse


class _ListaPeDisc:
	"""The relay reads one requested row. Only the explicit HD pairing scan iterates all rows."""
	def __init__(self, path):
		self.path = path
		self.recent = {}

	def values(self):
		import json
		decoder = json.JSONDecoder()
		try:
			with open(self.path, encoding="utf-8") as source:
				buf = source.read(65536).lstrip()
				if not buf.startswith("["):
					return
				pos = 1
				separator = re.compile(r"[\s,]*")
				while True:
					pos = separator.match(buf, pos).end()
					if pos < len(buf) and buf[pos] == "]":
						return
					try:
						row, pos = decoder.raw_decode(buf, pos)
					except ValueError:
						more = source.read(65536)
						if not more or len(buf) - pos > 1048576:
							return
						buf, pos = buf[pos:] + more, 0
						continue
					if isinstance(row, list) and len(row) >= 4:
						yield row
		except (OSError, UnicodeError):
			return

	def get(self, key, default=None):
		recent = self.recent
		if key in recent:
			return recent[key]
		if not I.cheieBuna(key):
			return default
		import mmap
		import json
		# The writer uses compact JSON and ASCII channel IDs. Older exports
		# may have whitespace. A match must decode as a complete channel row.
		pattern = rb'\[\s*"' + re.escape(key.encode("ascii")) + rb'"\s*,'
		try:
			with open(self.path, "rb") as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
				for match in re.finditer(pattern, data):
					start = match.start()
					for size in (2048, 16384, 131072, 1048576):
						try:
							row, _ = json.JSONDecoder().raw_decode(data[start:start+size].decode("utf-8", "replace"))
						except ValueError:
							continue
						if len(row) >= 4 and row[0] == key:
							self.recent = {key: row}
							return row
						break
		except (OSError, ValueError, ImportError, OverflowError):
			return next((r for r in self.values() if r[0] == key), default)
		return default

	def __getitem__(self, key):
		row = self.get(key)
		if row is None:
			raise KeyError(key)
		return row


def _coloane(sursa_id):
	"""Keep one recent row for large sources, and the complete mapping for small sources."""
	semn = _semn(os.path.join(I.DOSAR, "canale-%s.json" % sursa_id))
	with _lacat:
		v = _canale.get(sursa_id)
		if v is not None and v[0] == semn:
			return v[1]
	if semn is not None and semn[1] >= 512 * 1024:
		harta = _ListaPeDisc(I._caleCanale(sursa_id))
	else:
		harta = dict((c[0], c) for c in I.citesteCanale(sursa_id) if isinstance(c, list) and len(c) >= 4)
	with _lacat:
		_canale.clear()  # a single large source in memory
		_canale[sursa_id] = (semn, harta)
	return harta


def numeCanal(cale, nume):
	"""The real name, when `nume` is actually the channel key (it started without a name). Only from what is already read: the enigma2 thread does not read the list here."""
	sid, cheie = I.desparteCale(cale)
	if sid is None or nume != cheie:
		return nume
	with _lacat:
		v = _canale.get(sid)
	c = getattr(v[1], "recent", v[1]).get(cheie) if v else None
	return c[1] if c and len(c) > 1 and c[1] else nume


def adresa(sursa_id, cheie, activa=None):
	"""True address of the channel, or None. Result is not written anywhere."""
	s = I.sursa(sursa_id, _sursele())
	if s is None or not I.cheieBuna(cheie):
		return None
	fel = s.get("fel")
	if fel == "xtream":
		return C.xtreamAdresa(s, cheie)
	c = _coloane(sursa_id).get(cheie)
	if not c and fel == "m3u":
		# 0.7.7 (FLM2): playlist movies are no longer in its channels, but in the movie file (IPTV app, Movies and series)
		c = I.filmDupaCheie(sursa_id, cheie)
	if not c:
		return None
	valoare = c[3]
	if fel == "stalker":
		# a portal that provides no address does not mean a channel removed from the list
		rez = C.stalkerAdresa(s, valoare, activa=activa)
		if not rez:
			raise C.EroareIptv(C.E_NU_RASPUNDE)
		return rez
	return I.fluxBun(valoare)


def inlocuireFullHd(sid, cheie):
	"""On receivers playing at most 1080p (Components/HdsIptvFullHd.py): (type, key to fetch, pair name). type "pair": relay fetches
	provider's non-4K channel instead of requested 4K channel; "4k": channel measured as 4K without pair (key remains);
	None: requested channel, as before. On 4K receivers and on any error: (None, key, "")."""
	try:
		from Components import HdsIptvFullHd as F
		if not F.placaFullHd():
			return None, cheie, ""
		harta = _coloane(sid)
		c = harta.get(cheie)
		if not c or len(c) < 3:
			return None, cheie, ""
		from Components import HdsIptv4K as K
		rez = K.rezultate()
		v = rez.get("%s/%s" % (sid, cheie))
		latime = v[0] if v else None
		if not (latime and latime >= F.LATIME_4K) and not F.este4K(c[1]):
			return None, cheie, ""      # most channels: nothing to search
		pref = sid + "/"
		# pairs read by 4K search on Full HD receiver (HdsIptv4K.pairs) and its channels: a pair is fetched only if measured below 4K
		masurate = dict((k[len(pref):], w[0]) for k, w in list(rez.items()) + list(K.perechi().items()) if k.startswith(pref) and w)
		fel, p = F.alegere(c[1], c[2], harta.values(), latime, masurate)
		if fel == "pereche":
			return fel, p, harta[p][1]
		return fel, cheie, ""
	except Exception as e:
		print("[HdsIptvAdrese] Full HD: %s" % type(e).__name__)
		return None, cheie, ""


def antete(sursa_id, cheie):
	o = ALTE_SURSE.get(sursa_id)
	if o is not None:
		return dict(o.anteteFlux(cheie))
	s = I.sursa(sursa_id, _sursele()) or {}
	a = C.anteteSursa(s)
	if s.get("fel") == "stalker":
		a.update(C._antetePortal(s, s.get("baza") or ""))
	c = _coloane(sursa_id).get(cheie)
	if not c and s.get("fel") == "m3u":
		c = I.filmDupaCheie(sursa_id, cheie)      # 0.7.7 (FLM2): headers of a playlist movie
	if c and len(c) > 4 and isinstance(c[4], dict):
		a.update(C.anteteCurate(c[4].get("antete")))
	return a


def sursaOficiala(sid, cheie):
	"""Called only by the relay worker; disabled keeps the original source and imports untouched."""
	try:
		from Components.config import config
		if not config.usage.hds_iptv_surse_oficiale.value:
			return None
	except (ImportError, AttributeError):
		return None
	from Components import HdsSurseOficiale as P
	channel = _coloane(sid).get(cheie)
	url = P.rezolva(channel[1]) if channel and len(channel) > 1 else None
	return (url, P.antete()) if url else None


class _VideoTs:
	"""Read the first single-program PAT/PMT on the relay thread, without changing the stream."""
	_TYPES = {0x01: 6, 0x02: 0, 0x10: 4, 0x1B: 1, 0x24: 7, 0x42: 16}

	def __init__(self):
		self.left = 512 * 1024
		self.tail = b""
		self.pid = 0
		self.psi = None

	def observe(self, data, measure):
		try:
			kind = self.read(data)
		except Exception:
			# Optional metadata must never interrupt playback.
			self.left = 0
			return
		if kind is not None:
			measure.video_type = kind

	def read(self, data):
		data = data[:self.left]
		self.left -= len(data)
		data = self.tail + data
		if self.psi is None:
			# A live connection may start mid-packet. Look for PID 0 with
			# payload_unit_start, including a header split across reads.
			start = data.find(b"\x47\x40\x00")
			if start < 0:
				self.tail = data[-2:]
				return None
			data = data[start:]
			from Components.HdsTransmisie import SectiuniPsi
			self.psi = SectiuniPsi()
		end = len(data) // 188 * 188
		self.tail = data[end:]
		for pos in range(0, end, 188):
			if data[pos] != 0x47:
				self.left = 0
				break
			if ((data[pos + 1] & 31) << 8 | data[pos + 2]) != self.pid:
				continue
			for section, valid in self.psi.pune(data[pos:pos + 188]):
				if not valid or len(section) < 16 or not section[5] & 1:
					continue
				if self.pid == 0 and section[0] == 0:
					programs = [i for i in range(8, len(section) - 7, 4) if section[i] or section[i + 1]]
					if len(programs) != 1 or section[7]:
						self.left = 0
						return None
					i = programs[0]
					self.program = section[i:i + 2]
					self.pid = (section[i + 2] & 31) << 8 | section[i + 3]
					self.psi = type(self.psi)()
					break
				if self.pid and section[0] == 2 and section[3:5] == self.program:
					i = 12 + ((section[10] & 15) << 8) + section[11]
					while i + 5 <= len(section) - 4:
						kind = section[i]
						i += 5 + ((section[i + 3] & 15) << 8) + section[i + 4]
						if i <= len(section) - 4 and kind in self._TYPES:
							self.left = 0
							return self._TYPES[kind]
		return None


class _RitmTS:
	"""Compare the transport clock with arrival time, independent of resolution and player."""

	# TS sync, no transport error, adaptation field with PCR (reserved bits set),
	# then the next sync byte at offset 188. Never inspect unvalidated offsets.
	_pcr = re.compile(rb"\x47[\x00-\x7f].[\x20-\x3f][\x07-\xb7]"
		rb"[\x10-\x1f\x30-\x3f\x50-\x5f\x70-\x7f\x90-\x9f\xb0-\xbf\xd0-\xdf\xf0-\xff]"
		rb".{4}[\x7e\x7f\xfe\xff].{177}\x47", re.S)

	def __init__(self):
		self.ultima = self.baza = None
		self.lente = 0
		self.rest = b""

	def lent(self, acum):
		proba = self.ultima
		return self.lente >= 2 and proba is not None and 0 <= acum - proba[0] <= 3

	def citeste(self, b, acum):
		# Sample in the reader, never in the UI. Retain at most one split packet.
		if self.ultima and acum - self.ultima[0] < .25:
			return
		match = self._pcr.search(b)
		if not match:
			frontiera = self.rest + b[:188]
			match = self._pcr.search(frontiera)
			self.rest = b[-188:] if len(b) >= 188 else frontiera[-188:]
			if not match:
				return
			b = frontiera
		self.rest = b""
		i = match.start()
		pid = ((b[i + 1] & 31) << 8) | b[i + 2]
		if b[i + 5] & 128 or pid == 8191:
			self.baza = self.ultima = None
			self.lente = 0
			return
		# PCR base is a wrapping 33-bit clock at 90 kHz. Require two slow
		# windows on the same PID, excluding gaps, resets and duplicate clocks.
		pcr = int.from_bytes(b[i + 6:i + 11], "big") >> 7
		veche = self.ultima
		self.ultima = acum, pid, pcr
		if (not veche or veche[1] != pid or acum - veche[0] > 3 or
				not 0 < (pcr - veche[2]) % (1 << 33) <= 4 * 90000):
			self.baza = self.ultima
			self.lente = 0
			return
		durata = acum - self.baza[0]
		if durata >= 4:
			secunde = ((pcr - self.baza[2]) % (1 << 33)) / 90000.
			self.lente = min(2, self.lente + 1) if secunde < .7 * durata else 0
			self.baza = self.ultima


class _Ceas(object):
	"""ZAP2412A: a live TS against its own clock, as it comes from the server: `continut` = seconds of stream received so far, `urma` = how
	far behind the clock it fell at most within a minute, that is the reserve that would have kept the picture moving."""
	PAS_S = 0.1

	def __init__(self):
		self.t0 = self.ultim = None
		self.pid = self.pcr0 = self.sarituri = 0
		self.continut = self.urma = self.masurat = 0.0
		self.maxim = self.nivel = self.minut = 0.0      # the most it was behind since the start: now, and when this minute began
		self.gata = self.rupt = self.pauza = False

	def citeste(self, b, acum, pas=PAS_S):
		if self.gata or self.ultim is not None and acum - self.ultim < pas:
			return
		gasit = _RitmTS._pcr.search(b)
		if not gasit:
			return
		i = gasit.start()
		pid = ((b[i + 1] & 31) << 8) | b[i + 2]
		pcr = int.from_bytes(b[i + 6:i + 11], "big") >> 7
		if self.t0 is None:
			self.t0, self.ultim, self.pid, self.pcr0 = acum, acum, pid, pcr
			return
		if self.pauza:
			# the player did not read, so the relay did not either: that time is not the source's
			self.pauza, self.rupt = False, True
			self.t0 += acum - self.ultim
		if not self.rupt and pid != self.pid:
			return
		continut = ((pcr - self.pcr0) % (1 << 33)) / 90000.
		if self.rupt or b[i + 5] & 128 or not 0 <= continut - self.continut < 10:
			# opened again, or another clock (joined pieces): the stream goes on from where it was, late by the time without it
			self.sarituri += not self.rupt
			self.gata = self.sarituri > 5           # a clock that jumps all the time says nothing
			self.rupt = False
			continut = self.continut
			self.pid, self.pcr0 = pid, pcr - round(continut * 90000)
		self.ultim = acum
		self.continut = continut
		self.masurat = acum - self.t0
		self._urma(self.masurat - continut)
		if self.masurat - self.minut > MASURA_CEAS_S:
			self.minut, self.nivel, self.sarituri = self.masurat, self.maxim, 0

	def _urma(self, cat):
		self.maxim = max(self.maxim, cat)
		self.urma = max(self.urma, self.maxim - self.nivel)

	def tacere(self, acum):
		"""nothing has come until now: this silence counts too, even if the person leaves the channel before it ends"""
		if self.t0 is not None and not self.gata and not self.pauza:
			self._urma(acum - self.t0 - self.continut)


_urme = {}     # source -> the _Ceas of its last streams that said something about it


def _rezerva(sursa):
	"""(bytes, seconds of stream) to gather before the first byte, for a channel of this source."""
	urme = [ceas.urma for ceas in list(_urme.get(sursa, ()))]
	if not urme:
		return REZERVA_NOUA
	secunde = max(REZERVA_MIN_S, min(PREUMPLERE_S, max(urme) + REZERVA_MARJA_S))
	return (TAMPON_MAX // 2 if secunde > REZERVA_NOUA[1] else REZERVA_NOUA[0]), secunde


def _tineRezerva(sursa, ceas):
	urme = _urme.setdefault(sursa, collections.deque(maxlen=3))
	if ceas not in urme and (ceas.masurat >= MASURA_BUNA_S or ceas.urma > _rezerva(sursa)[1]):
		urme.append(ceas)


class _Masura(object):
	"""What is known about the current stream. Writes the stream thread; reads the enigma2 thread (simple values, no lock)."""

	def __init__(self, sid, cheie):
		self.sid, self.cheie = sid, cheie
		self.inceput = time.monotonic()
		self.raspuns_ms = None
		self.octeti = 0
		self.viteza = 0
		self._ferestra = (self.inceput, 0)
		self.ultim = self.inceput
		self.reconectari = 0
		self.dns = False
		self.tampon = None
		self.ritm = None
		self.ceas_ts = _Ceas()
		self.preumplere = 0
		self.trimis = False
		self.hls = False
		self.eroare_sursa = False
		self.http_sursa = 0
		self.motiv = ""            # why it didn't start, after the server response (motivEroare; HdsIptvSurse.MOTIVE)
		self.piste_hls = []
		self.pts0 = None
		self.video_type = None
		self.full_hd = None        # inlocuireFullHd: "pair" (the channel comes without 4K), "4k" (measured 4K, without pair) or None
		self.nume_full_hd = ""     # name of the pair fetched instead of the 4K channel

	def repetaDns(self, veche):
		"""Allow the longest retry (60 s) plus connection time between consecutive failures."""
		return bool(veche and veche.dns and veche.eroare_sursa
			and (veche.sid, veche.cheie) == (self.sid, self.cheie) and self.inceput - veche.inceput < 90)

	def tsLent(self, acum):
		ritm = self.ritm
		return bool(ritm and not self.eroare_sursa and not self.motiv and ritm.lent(acum))

	def adauga(self, n):
		self.octeti += n
		acum = time.monotonic()
		self.ultim = acum
		t0, o0 = self._ferestra
		if acum - t0 >= FEREASTRA_VITEZA_S:
			self.viteza = int((self.octeti - o0) * 8 / (acum - t0))
			self._ferestra = (acum, self.octeti)


_masura = None
PAUZA_HLS_S = 30
# how many user requests (/tv/, not /proba/) are currently open in the relay, and how much it connects, before the first byte: the 4K
# channel search (HdsIptv4K.omulSeUita) does not start a test over them (the account usually has a single connection)
_deschise_omului = 0


def motivEroare(e):
	"""The short code of the reason (HdsIptvSurse.MOTIVE) from a relay EroareIptv."""
	cod = getattr(e, "cod", 0) or 0
	mesaj = getattr(e, "mesaj", "")
	if mesaj == C.E_CONEXIUNI or cod in C.COD_CONEXIUNI:
		return "conexiuni"
	if cod in (401, 403, 407, 451) or mesaj == C.E_REFUZ:
		return "refuz"
	if cod in (404, 410):
		return "adresa"
	return "server"
ASTEPTARE_MAX_S = 8


def stareFlux(sid=None, cheie=None):
	"""Current stream: {"speed": bits/s, "raspuns_ms", "tampon_s", "prefill": percentage, "reconnects", "sent"}, or None. With sid and key, only
	if it is exactly that channel."""
	m = _masura
	if m is None or (sid is not None and (m.sid != sid or m.cheie != cheie)):
		return None
	acum = time.monotonic()
	# HLS comes in bursts, one segment every few seconds: speed remains between them
	viteza = m.viteza if acum - m.ultim < (PAUZA_HLS_S if m.hls else 2 * FEREASTRA_VITEZA_S) else 0
	# buffer only on live stream: a movie or HLS go direct, no buffer in relay
	tampon = m.tampon
	tampon_s = round(tampon.octeti * 8.0 / viteza, 1) if tampon is not None and viteza > 0 and m.trimis else None
	return {"viteza": viteza, "inceput": m.inceput, "raspuns_ms": m.raspuns_ms, "tampon_s": tampon_s, "hls": m.hls,
		"eroare_sursa": m.eroare_sursa, "dns": m.dns,
		"preumplere": m.preumplere, "reconectari": m.reconectari, "trimis": m.trimis, "octeti": m.octeti, "motiv": m.motiv,
		"full_hd": m.full_hd, "nume_full_hd": m.nume_full_hd, "video_type": m.video_type, "http_sursa": m.http_sursa, "ts_lent": m.tsLent(acum)}


def primulPts(b):
	"""PTS of the first PES packet in a TS segment, or None."""
	for i in range(0, min(len(b), 188 * 400) - 188 + 1, 188):
		if b[i] != 0x47:
			return None
		if not b[i + 1] & 0x40:
			continue
		adaptare = (b[i + 3] >> 4) & 3
		if adaptare == 2:
			continue
		p = i + 4 + (1 + b[i + 4] if adaptare == 3 else 0)
		if p + 14 > i + 188 or b[p:p + 3] != b"\x00\x00\x01" or b[p + 3] & 0xE0 not in (0xE0, 0xC0) or not b[p + 7] & 0x80:
			continue
		h = b[p + 9:p + 14]
		return ((h[0] & 0x0E) << 29) | (h[1] << 22) | ((h[2] & 0xFE) << 14) | (h[3] << 7) | (h[4] >> 1)
	return None


def pisteHls(sid, cheie):
	"""(subtitle tracks from the current channel's main list, PTS of the first segment)"""
	m = _masura
	if m is None or m.sid != sid or m.cheie != cheie:
		return [], None
	return m.piste_hls, m.pts0


def stareCale(cale):
	"""Current stream, if it is the channel with this path; for converters. {} for one of our channels that hasn't started yet; None for
	any other service."""
	sid, cheie = I.desparteCale(cale)
	if sid is None:
		return None
	return stareFlux(sid, cheie) or {}


class _Legatura(object):
	"""A stream open to the server. close() stops it from another thread: socket closes, so a blocked read also ends."""

	def __init__(self):
		self.inchisa = False
		self.raspuns = None
		self._lacat = threading.Lock()

	def pune(self, raspuns):
		with self._lacat:
			self.raspuns = raspuns
			if self.inchisa:
				_inchideRaspuns(raspuns)

	def inchide(self):
		with self._lacat:
			self.inchisa = True
			r = self.raspuns
		if r is not None:
			_inchideRaspuns(r)


def _inchideRaspuns(r):
	try:
		s = r.fp.raw._sock
		s.shutdown(socket.SHUT_RDWR)
	except (AttributeError, OSError):
		pass
	try:
		r.close()
	except Exception:
		pass


_legaturi = {}        # source -> [_Link]; newest at the end
_inchise = {}         # source -> time (time.monotonic) when its last link to the server closed


def _ocupa(s, sid):
	"""A new link for the source: old ones over the account limit are closed now. -> (link, the server can still count
	one of our links: one closed now or recently, INCHISA_DE_CURAND_S)."""
	try:
		limita = max(1, int(s.get("conexiuni") or 1))
	except (TypeError, ValueError):
		limita = 1
	noua = _Legatura()
	acum = time.monotonic()
	with _lacat:
		lista = _legaturi.setdefault(sid, [])
		de_inchis = lista[:max(0, len(lista) - limita + 1)]
		# The mark becomes visible before the new channel can start.
		for v in de_inchis:
			v.inchisa = True
		del lista[:len(de_inchis)]
		lista.append(noua)
		inchisa = _inchise.get(sid)
		if any(v.raspuns is not None for v in de_inchis):
			_inchise[sid] = acum
	for v in de_inchis:
		v.inchide()
	return noua, bool(de_inchis) or (inchisa is not None and acum - inchisa < INCHISA_DE_CURAND_S)


def _elibereaza(sid, legatura):
	with _lacat:
		lista = _legaturi.get(sid)
		if lista and legatura in lista:
			lista.remove(legatura)
			if legatura.raspuns is not None:
				# it was a true link (server responded): a refused request leaves nothing counted on the server
				_inchise[sid] = time.monotonic()


def esteFilm(cheie, cu_range=False):
	"""The request has an end and can be resumed from a position: movie or episode from Xtream, archive show, or any request with Range."""
	return bool(cu_range) or bool(_FILM.match(cheie or "")) or C.eArhiva(cheie or "")


class _Tampon(object):
	"""Queue of chunks between the thread reading from the server and the thread writing to the player, with byte limit."""

	def __init__(self, maxim=None):
		self.maxim = maxim or TAMPON_MAX
		self.bucati = collections.deque()
		self.octeti = 0
		self.sfarsit = False
		self.semnal = threading.Condition()

	def pune(self, b):
		"""-> False when closed (no one reads anymore)."""
		with self.semnal:
			while self.octeti >= self.maxim and not self.sfarsit:
				self.semnal.wait(1)
			if self.sfarsit:
				return False
			self.bucati.append(b)
			self.octeti += len(b)
			self.semnal.notify()     # a single thread waits on the other side (empty writer or full reader)
			return True

	def ia(self, termen=None):
		"""A chunk, or None at the end or when the term passes."""
		with self.semnal:
			limita = None if termen is None else time.monotonic() + termen
			while not self.bucati and not self.sfarsit:
				ramas = None if limita is None else limita - time.monotonic()
				if ramas is not None and ramas <= 0:
					return None
				self.semnal.wait(ramas if ramas is not None else 1)
			if not self.bucati:
				return None
			b = self.bucati.popleft()
			self.octeti -= len(b)
			self.semnal.notify_all()
			return b

	def iaTot(self, termen=None, maxim=SCRIERE_MAX):
		"""Everything collected (at most `maxim` bytes, but at least one piece), glued into a single piece, or None at the end or when
		the timeout passes. A single write to the player instead of one per piece: the socket to the player has no buffer, and
		the recv from the server gives small pieces (measured on Viper 4K V20, Sky 4K 16,7 Mb/s: relay ~32% of a core)."""
		with self.semnal:
			limita = None if termen is None else time.monotonic() + termen
			while not self.bucati and not self.sfarsit:
				ramas = None if limita is None else limita - time.monotonic()
				if ramas is not None and ramas <= 0:
					return None
				self.semnal.wait(ramas if ramas is not None else 1)
			if not self.bucati:
				return None
			luate = [self.bucati.popleft()]
			n = len(luate[0])
			while self.bucati and n + len(self.bucati[0]) <= maxim:
				b = self.bucati.popleft()
				luate.append(b)
				n += len(b)
			self.octeti -= n
			self.semnal.notify()
			return luate[0] if len(luate) == 1 else b"".join(luate)

	def inchide(self):
		with self.semnal:
			self.sfarsit = True
			self.semnal.notify_all()

	def asteapta(self, octeti, secunde, oprit):
		"""Until there are `octeti` in the buffer, `secunde` pass, or the stream has ended."""
		limita = time.monotonic() + secunde
		with self.semnal:
			while self.octeti < octeti and not self.sfarsit and not oprit():
				ramas = limita - time.monotonic()
				if ramas <= 0:
					return
				self.semnal.wait(min(ramas, 0.2))


def _deschideCuAsteptare(tinta_fn, a, legatura, metoda=None, a_inchis=False, film=False):
	"""Link to the server. If the server says it has too many connections (usually ours, just closed) it tries a few more times; for a
	movie after one of our links closed (movie=True, a_inchis=True), up to ASTEPTARE_FILM_S. -> the response. Throws EroareIptv."""
	incercari = REINCERCARI_CONEXIUNE
	termen = time.monotonic() + ASTEPTARE_FILM_S if film and a_inchis else None
	retea = 1
	if legatura.inchisa:
		raise C.EroareIptv(C.E_NU_RASPUNDE)
	# Resolve portal only once: stream retry does not repeat create_link and does not bypass API pause.
	tinta = tinta_fn()
	if not tinta:
		raise C.EroareIptv(C.E_CANAL_LIPSA)
	while True:
		if legatura.inchisa:
			raise C.EroareIptv(C.E_NU_RASPUNDE)
		try:
			if isinstance(legatura, _LegaturaXtream):
				return C.deschide(tinta, a, TERMEN_CITIRE_S, metoda, soclu=legatura.furnizor)
			return C.deschide(tinta, a, TERMEN_CITIRE_S, metoda)
		except C.EroareIptv as e:
			# a 403 after we just closed a link is still the old connection; otherwise it is a true refusal and we wait no longer. A server down for
			# a moment is retried, and network only once; Retry-After is respected, but a zap doesn't wait indefinitely.
			# Some single-slot providers briefly report 461 while releasing the last stream.
			conexiune = e.cod in C.COD_CONEXIUNI or (a_inchis and e.cod == 403) or (
				isinstance(legatura, _LegaturaXtream) and a_inchis and e.cod == 461)
			repeta = conexiune or e.cod in C.COD_TEMPORAR
			if not repeta and not e.cod and e.mesaj == C.E_NU_RASPUNDE and retea > 0:
				retea -= 1
				repeta = True
			if not repeta or legatura.inchisa or e.dupa > ASTEPTARE_MAX_S:
				raise
			if conexiune and termen is not None:
				# the movie: server forgets our old link in a few seconds; user waits anyway after a seek
				pauza = max(PAUZA_FILM_S, e.dupa)
				if time.monotonic() + pauza > termen:
					raise
			else:
				if incercari <= 0:
					raise
				incercari -= 1
				pauza = max(PAUZA_CONEXIUNE_S, e.dupa)
			time.sleep(pauza)


def _linieLenta():
	try:
		from Components.config import config
		return bool(config.usage.hds_iptv_linie_lenta.value)
	except (ImportError, AttributeError, KeyError):
		return False


def recuperareRapida():
	"""Opt-in for live TS only; existing streams keep their original behaviour."""
	try:
		from Components.config import config
		return bool(config.usage.hds_iptv_recuperare_rapida.value)
	except (ImportError, AttributeError, KeyError):
		return False


def _termenViu(raspuns, rapid):
	"""Change only the body read timeout, after live TS has been identified."""
	if rapid:
		try:
			raspuns.fp.raw._sock.settimeout(TERMEN_RAPID_S)
		except (AttributeError, OSError):
			pass


def _jurnalReleu(m, mesaj):
	try:
		from Components import HdsJurnal
		HdsJurnal.info("zap", "releu", "%s/%s: %s" % (m.sid, m.cheie, mesaj))
	except Exception:
		pass


def _iaViu(tampon, legatura, rapid):
	"""After an underrun, collect a bounded reserve without losing queued bytes."""
	b = tampon.iaTot(1.0)
	if b is None and rapid and not tampon.sfarsit and not legatura.inchisa:
		tampon.asteapta(PREUMPLERE_OCTETI, PREUMPLERE_S, lambda: legatura.inchisa)
		b = tampon.iaTot(0)
	return b


def _citesteViu(raspuns, tampon, legatura, tinta_fn, a, m, plecat):
	"""Buffer a live stream and reopen it on EOF or timeout while the player is still connected."""
	esecuri = 0
	octeti_buni = 0
	video = _VideoTs()
	ultima_buna = time.monotonic()
	rapid = recuperareRapida()
	_termenViu(raspuns, rapid)
	_jurnalReleu(m, "citire pornita: recuperare rapida %s, termen %s s" %
		("Da" if rapid else "Nu", str(TERMEN_RAPID_S) if rapid else str(TERMEN_CITIRE_S)))
	try:
		while not legatura.inchisa and not plecat():
			motiv = "EOF"
			try:
				b = raspuns.read1(65536)
			except (OSError, ValueError, AttributeError, HTTPException) as eroare:
				# 13.11.2026, on test receiver: IncompleteRead escaped and stopped the thread (without link re-establishment, with Traceback in log)
				# read1 already returns body bytes; partial may be HTTP chunk framing.
				b = b""
				motiv = type(eroare).__name__
			if b:
				if m.dns:
					m.dns = False
					_jurnalReleu(m, "date primite din nou dupa eroarea DNS")
				m.adauga(len(b))
				# Discard measurements during prefill and downstream backpressure.
				if not m.trimis or tampon.octeti >= SCRIERE_MAX:
					m.ritm = None
				else:
					if m.ritm is None:
						m.ritm = _RitmTS()
					m.ritm.citeste(b, m.ultim)
				octeti_buni += len(b)
				# the queue fills up when the player does not read (pause), and then nothing is read from the server either: not its silence
				if tampon.octeti * 4 >= tampon.maxim * 3:
					m.ceas_ts.pauza = True
				else:
					m.ceas_ts.citeste(b, m.ultim, _Ceas.PAS_S if m.trimis else 0)
				if not tampon.pune(b):
					return
				if video.left:
					video.observe(b, m)
				if esecuri and (octeti_buni >= 1024 * 1024 or time.monotonic() - ultima_buna > SANATOS_S):
					esecuri = 0
				if not esecuri:
					ultima_buna = time.monotonic()
				continue
			# server closed or silent: we re-establish link; player sees only a pause
			if legatura.inchisa or plecat():
				return
			m.ritm = None
			m.ceas_ts.rupt = True
			_jurnalReleu(m, "citire %s, fara octeti %.1f s, tampon %d B, partial %d B" %
				(motiv, time.monotonic() - m.ultim, tampon.octeti, len(b)))
			_inchideRaspuns(raspuns)
			while True:
				if legatura.inchisa or plecat():
					return
				esecuri += 1
				if esecuri > RECONECTARI_MAX:
					print("[HdsIptvAdrese] %s/%s: legatura nu s-a putut reface" % (m.sid, m.cheie))
					return
				time.sleep(min(0.5 * (2 ** (esecuri - 1)), 4.0))
				try:
					raspuns = _deschideCuAsteptare(tinta_fn, a, legatura)
				except C.EroareIptv as e:
					if e.dns and not m.dns:
						_jurnalReleu(m, "reconectare: numele serverului listei nu se gaseste (DNS)")
					m.dns = e.dns
					# Keep short outages transparent. On exhaustion, do not start a
					# second round of player retries for a missing channel.
					if esecuri == RECONECTARI_MAX and e.cod in (404, 410):
						m.motiv = motivEroare(e)
						_jurnalReleu(m, "reconectare: serverul listei a raspuns HTTP %d" % e.cod)
					continue
				legatura.pune(raspuns)
				_termenViu(raspuns, rapid)
				m.reconectari += 1
				video = _VideoTs()
				m.video_type = None
				_jurnalReleu(m, "reconectare %d, incercare %d, tampon %d B" %
					(m.reconectari, esecuri, tampon.octeti))
				ultima_buna = time.monotonic()
				octeti_buni = 0
				break
	finally:
		_inchideRaspuns(raspuns)
		tampon.inchide()


def _locHls(sid, cheie, url, sublista=False, public=False):
	if not I.fluxBun(url) or not url.lower().startswith(("http://", "https://")):
		raise C.EroareIptv(C.E_ADRESA)
	jeton = hashlib.sha256((sid + "/" + cheie + "|" + url + ("|public" if public else "")).encode("utf-8")).hexdigest()[:24]
	tabel, maxim = (_hlsListe, MAX_JETOANE_LISTE) if sublista else (_hls, MAX_JETOANE)
	with _lacat:
		tabel[jeton] = (sid, cheie, url, time.monotonic())
		if public:
			tabel[jeton] += (True,)
		tabel.move_to_end(jeton)
		while len(tabel) > maxim:
			tabel.popitem(last=False)
	return "/hls/%s/%s/%s" % (sid, cheie, jeton)


def _jetonHls(jeton):
	"""(source, key, address, time) of the token, moved to end (used now), or None. A used sub-list takes current time: a
	channel watched after 24 hours does not stop at token term."""
	with _lacat:
		for tabel in (_hlsListe, _hls):
			v = tabel.get(jeton)
			if v is not None:
				if tabel is _hlsListe and time.monotonic() - v[3] <= 24 * 3600:
					v = tabel[jeton] = v[:3] + (time.monotonic(),) + v[4:]
				tabel.move_to_end(jeton)
				return v
	return None


def _listaHls(text, baza, sid, cheie, public=False, linie_lenta=False):
	# main list (variants, tracks): its addresses are sub-lists, with their separate tokens
	principala = "#EXT-X-STREAM-INF" in text or "#EXT-X-MEDIA:" in text
	if principala:
		# Apply one limit and retain the smallest rendition if all exceed it.
		try:
			from Components import HdsIptvFullHd as F
			if linie_lenta:
				text = F.filtreazaVariante(text, 1280, 720)
			elif F.placaFullHd():
				text = F.filtreazaVariante(text)
		except Exception as e:
			print("[HdsIptvAdrese] variantele HLS: %s" % type(e).__name__)
	elif sid in ALTE_SURSE:
		# a movie from a home server: its true time is measured in the segments (Components/HdsTimpFilm.py)
		from Components import HdsTimpFilm
		HdsTimpFilm.lista(sid, cheie, text, [urljoin(baza, r.strip()) for r in text.splitlines() if r.strip() and not r.startswith("#")])
	rez = []
	for rand in text.splitlines():
		if rand.startswith("#"):
			rand = re.sub(r'URI="([^"\r\n]+)"', lambda m: 'URI="%s"' % _locHls(sid, cheie, urljoin(baza, m.group(1)), principala, public), rand)
		elif rand.strip():
			rand = _locHls(sid, cheie, urljoin(baza, rand.strip()), principala, public)
		rez.append(rand)
	return ("\n".join(rez) + "\n").encode("utf-8")


# Only the foreground player owns this short-lived route. A stale FFmpeg
# reconnect must never reopen the previous channel or take over the next one.
_xtream = None
_ultimaGazda = (None, 0)


def _intrerupe(soclu):
	if soclu is not None:
		try:
			soclu.shutdown(socket.SHUT_RDWR)
		except OSError:
			pass


class _LegaturaXtream(_Legatura):
	def __init__(self, player):
		super().__init__()
		self.player = player
		self.server = None

	def furnizor(self, soclu):
		with self._lacat:
			self.server = soclu
			cancelled = self.inchisa
		if cancelled:
			_intrerupe(soclu)

	def intrerupe(self):
		# Never wait for buffered file I/O on the UI thread.
		with self._lacat:
			self.inchisa = True
			server = self.server
		_intrerupe(server)
		_intrerupe(self.player)


class _Xtream:
	def __init__(self, ref, tinta, gazda, sufix):
		from enigma import eServiceReference
		self.tinta = tinta
		self.gazda = gazda
		self.recent = _ultimaGazda[0] == gazda and time.monotonic() - _ultimaGazda[1] < INCHISA_DE_CURAND_S
		self.cale = "/xtream/%s.ts" % os.urandom(16).hex()
		self.ref = eServiceReference(ref.toString())
		self.ref.setPath("http://127.0.0.1:%d%s%s" % (I.PORT, self.cale, sufix))
		if hasattr(ref, "getChannelNum"):
			self.ref.setChannelNum(ref.getChannelNum())
		self.legatura = self.masura = None

	def opreste(self):
		global _xtream, _ultimaGazda
		with _lacat:
			if _xtream is self:
				_xtream = None
				_ultimaGazda = (self.gazda, time.monotonic())
			legatura = self.legatura
		if legatura:
			legatura.intrerupe()


def pregatesteXtream(ref):
	"""Route plain external Xtream TS live channels through the bounded live relay."""
	global _xtream
	from Components.HdsIptvReconectare import eFluxDinAfara, redaServiceApp
	direct = ref, None
	if not redaServiceApp(ref.type, mod=ref.getData(7)):
		return direct
	if ref.type == 4097:
		from Components.config import config
		if config.plugins.serviceapp.servicemp3.player.value != "exteplayer3":
			return direct
	elif ref.type != 5002:
		return direct
	cale = ref.getPath()
	tinta, separator, antete = cale.partition("#")
	if "|" in cale or not eFluxDinAfara(tinta) or not I.adresaListaBuna(tinta):
		return direct
	p = urlsplit(tinta)
	if p.scheme not in ("http", "https") or p.username or "&suburi=" in tinta or "&cenc_decryption_key=" in tinta:
		return direct
	if p.path.lower().startswith(("/hls/", "/timeshift/", "/archive/")):
		return direct
	if not re.fullmatch(r"/(?:live/[^/]+/[^/]+/[0-9]+(?:\.ts)?|[^/]+/[^/]+/[0-9]+\.ts)", p.path, re.I):
		return direct
	if antete and any(k.partition("=")[0].lower() not in ("user-agent", "referer") for k in antete.split("&")):
		return direct
	if not porneste():
		return direct
	flux = _Xtream(ref, tinta, p.netloc, separator + antete)
	with _lacat:
		_xtream = flux
	return flux.ref, flux


class _Cerere(BaseHTTPRequestHandler):
	protocol_version = "HTTP/1.1"
	timeout = 15
	server_version = "HDSatelit"
	sys_version = ""

	def log_message(self, format, *args):  # noqa: A002 (name requested by BaseHTTPRequestHandler)
		pass  # path has source and key, not password; true address does not pass through log

	def _raspunde(self, cod, locatie=None):
		self.send_response(cod)
		if locatie:
			self.send_header("Location", locatie)
		self.send_header("Content-Length", "0")
		self.send_header("Cache-Control", "no-store")
		self.send_header("Connection", "close")
		self.end_headers()
		self.close_connection = True

	def _cere(self):
		global _masura
		if self.headers.get("Host", "") not in _GAZDE:
			self._raspunde(403)
			return
		cale = self.path.split("?", 1)[0]
		if cale.startswith("/xtream/"):
			return self._xtreamViu(cale)
		m = _CALE.match(cale)
		h = _HLS.match(cale)
		if h:
			v = _jetonHls(h.group(3))
			if not v or v[:2] != h.group(1, 2) or time.monotonic() - v[3] > 24 * 3600:
				self._raspunde(404)
				return
			if len(v) > 4 and v[4]:
				return self._direct(v[2], v[0], v[1], public=True)
			return self._direct(v[2], v[0], v[1])
		md = _MEDIA.match(cale) if m is None else None
		if md:
			o = ALTE_SURSE.get(md.group(1))
			tinta = o.adresaFlux(md.group(2)) if o is not None else None
			if not tinta:
				self._raspunde(404)
				return
			return self._direct(tinta, md.group(1), md.group(2))
		if m is None:
			self._raspunde(404)
			return
		self._canal(m.group(2), m.group(3), m.group(1) == "proba")

	def _xtreamViu(self, cale):
		# A metadata probe must not replace the live reader on a one-slot account.
		if self.command == "HEAD":
			flux = _xtream
			self._antete(200 if flux and flux.cale == cale else 410, "video/mp2t", {})
			self.close_connection = True
			return
		legatura = _LegaturaXtream(self.connection)
		with _lacat:
			flux = _xtream
			if flux is not None and flux.cale == cale:
				veche = flux.legatura
				flux.legatura = legatura
				m = flux.masura = _Masura("xtream", "live")
			else:
				flux = None
		if flux is None:
			return self._raspunde(410)
		if veche:
			veche.intrerupe()
		try:
			a = C.anteteCurate(dict(self.headers))
			# FFmpeg probes live TS with Range: bytes=0-. Request a continuous stream.
			f = _deschideCuAsteptare(lambda: flux.tinta, a, legatura, a_inchis=flux.recent or veche is not None)
			legatura.pune(f)
			if not legatura.inchisa:
				m.raspuns_ms = int((time.monotonic() - m.inceput) * 1000)
				self._trimite(f, m.sid, m.cheie, a, lambda: flux.tinta, legatura, m)
		except C.EroareIptv as e:
			m.eroare_sursa = True
			if not legatura.inchisa and not self._trimis:
				self._raspunde(e.cod if e.cod and 400 <= e.cod < 600 else 503)
		except (OSError, HTTPException, ValueError) as e:
			if not legatura.inchisa:
				_jurnalReleu(m, type(e).__name__)
		finally:
			legatura.inchide()
			self.close_connection = True

	def _anunta(self, sid, e):
		m = getattr(self, "_masurare", _masura)
		s = I.sursa(sid, _sursele()) or {}
		mesaj, al_sursei = C.mesajEroareRedare(s, e) if isinstance(e, C.EroareIptv) else (C.mesajRedare(s, C.E_NU_RASPUNDE), True)
		# Source checks may finish after another request has taken over.
		if m is not _masura:
			return
		if m is not None and m.sid == sid:
			if isinstance(e, C.EroareIptv):
				m.dns = e.dns
				m.motiv = motivEroare(e)
				# 0.8.0 FX3: the real cause in hds-zap.log (HTTP code of the provider, or the name not found)
				if getattr(e, "cod", 0):
					_jurnalReleu(m, "serverul listei a raspuns HTTP %d" % e.cod)
				elif getattr(e, "dns", False):
					_jurnalReleu(m, "numele serverului listei nu se gaseste (DNS)")
			if al_sursei:
				m.eroare_sursa = True
			if m.dns and getattr(self, "_dns_repetat", False):
				return
		from Components import HdsIptvLucru as L
		L.eroareRedare(sid, mesaj, al_sursei)

	def _canal(self, sid, cheie, proba=False):
		"""Channel request: new link, old source link closes, then live stream through buffer or direct (movie, HLS list)."""
		global _masura, _deschise_omului
		s = I.sursa(sid, _sursele())
		if s is None and I.cheieBuna(cheie) and not proba and self.command != "HEAD":
			_masura = _Masura(sid, cheie)
			_masura.motiv = "adresa"
			_masura.eroare_sursa = True
			from Components import HdsIptvLucru as L
			L.eroareRedare(sid, I.T_SURSA_LIPSA, al_sursei=False)
		if s is None or not I.cheieBuna(cheie):
			self._raspunde(404)
			return
		cap = self.command == "HEAD"
		# on a Full HD receiver, a 4K channel with pair comes from provider's non-4K channel; a test (4K search) measures the channel itself
		fel_hd, cheie_flux, nume_hd = (None, cheie, "") if proba else inlocuireFullHd(sid, cheie)
		if cap:
			legatura, a_inchis = _Legatura(), False
		else:
			legatura, a_inchis = _ocupa(s, sid)
			m = _Masura(sid, cheie)
			m.full_hd, m.nume_full_hd = fel_hd, nume_hd
			if not proba:
				# Only playback owns the current measurement. Avoid repeating a
				# notification and a source file write on every automatic retry.
				self._dns_repetat = m.repetaDns(_masura)
				self._masurare = _masura = m
				with _lacat:
					_deschise_omului += 1
				if fel_hd:
					_jurnalReleu(m, "receptor Full HD, canal 4K: %s" % (("aduc perechea %s" % cheie_flux) if fel_hd == "pereche"
						else "fara pereche fara 4K"))
		raspuns = None
		try:
			a = antete(sid, cheie_flux)
			public_url = None
			self._public = False
			if not proba:
				alternative = sursaOficiala(sid, cheie_flux)
				if alternative:
					public_url, a = alternative
					self._public = True
					if not cap:
						_jurnalReleu(m, "public-source-ready action24")
			if self.headers.get("Range"):
				a["Range"] = self.headers["Range"][:128]

			def tinta_fn():
				return public_url or adresa(sid, cheie_flux, activa=lambda: not legatura.inchisa)
			inceput = time.monotonic()
			raspuns = _deschideCuAsteptare(tinta_fn, a, legatura, "HEAD" if cap else None, a_inchis,
				film=not cap and esteFilm(cheie_flux, "Range" in a))
			legatura.pune(raspuns)
			if not cap:
				m.raspuns_ms = int((time.monotonic() - inceput) * 1000)
				# A live server may ignore the player's initial bytes=0- probe.
				self._linie_lenta = (not proba and _linieLenta() and raspuns.status == 200
					and a.get("Range", "") in ("", "bytes=0-") and not esteFilm(cheie_flux))
			self._trimite(raspuns, sid, cheie, a, tinta_fn, legatura, None if cap else m)
		except (ConnectionError, socket.timeout):
			pass
		except C.EroareIptv as e:
			# HEAD is not user playback (does not occupy link, does not close started stream): a refusal of it does not open
			# window over movie. A request older than current player (IPT8: restarting a channel that hasn't started yet, on a
			# multi-connection account where old link doesn't close) says nothing: new request responds.
			if not proba and not cap and not legatura.inchisa and _masura is m:
				self._anunta(sid, e)
				# Keep the upstream status on this request only. The player sees our local 503.
				if not m.trimis and type(e.cod) is int and 400 <= e.cod <= 599:
					m.http_sursa = e.cod
			self._raspunde(503)
		except Exception as e:
			# only error type: its text might contain the address
			print("[HdsIptvAdrese] %s/%s: %s" % (sid, cheie, type(e).__name__))
			if not proba and not cap and not legatura.inchisa and _masura is m:
				# a failed test (4K search, dead channel) is not the user's: no window on screen, no error on source card
				self._anunta(sid, e)
			if not self._trimis:
				self._raspunde(503)
		finally:
			# and the response of a HEAD request closes now (before it remained open to server until Python collected it), and the
			# server may count it for a few seconds like any link
			legatura.inchide()
			if cap:
				if legatura.raspuns is not None:
					with _lacat:
						_inchise[sid] = time.monotonic()
			else:
				_elibereaza(sid, legatura)
				if not proba:
					with _lacat:
						_deschise_omului -= 1
			self.close_connection = True

	def _trimite(self, f, sid, cheie, a, tinta_fn, legatura, m):
		"""Rewrite HLS, pass finite responses through and buffer live streams."""
		tip = f.headers.get("Content-Type", "application/octet-stream")
		cale = f.geturl().split("?", 1)[0].lower()
		lista = "mpegurl" in tip.lower() or cale.endswith(".m3u8")
		dash = "application/dash+xml" in tip.lower() or cale.endswith(".mpd")
		if lista and self.command != "HEAD":
			corp = self._listaDin(f, sid, cheie, m)
			self._antete(f.status, tip, {"Content-Length": str(len(corp))})
			self.wfile.write(corp)
			if m is not None:
				m.hls = True
				m.preumplere = 100
				m.trimis = True
				from Components.HdsIptvSubtitrari import pisteDinLista
				m.piste_hls = pisteDinLista(corp.decode("utf-8", "replace"))
			return
		# an archive show (key a..., 0.7.5 IPI) has an end, like a movie: at end, link is not re-established (would start from beginning)
		viu = not dash and m is not None and not f.headers.get("Content-Length") and f.status == 200 and not C.eArhiva(cheie)
		self._antete(f.status, tip, dict((k, f.headers[k]) for k in ("Content-Length", "Content-Range", "Accept-Ranges") if f.headers.get(k)))
		if self.command == "HEAD":
			return
		self.connection.settimeout(TERMEN_SCRIERE_S)
		if not viu:
			if m is not None:
				if dash:
					# A chunked MPD also ends normally. Inspect the same bytes
					# the player receives, without another request or a redirect.
					from Components.HdsDvbIIncercare import CITITI, protejat
					from Components.HdsIptvCitire import CuInceput
					inceput = f.read(CITITI)
					if protejat(inceput):
						m.motiv = "drm"
					f = CuInceput(inceput, f)
				m.preumplere = 100
				m.trimis = True
			self._copiaza(f, m)
			return
		tampon = _Tampon()
		m.tampon = tampon
		plecat = threading.Event()
		fir = threading.Thread(target=_citesteViu, args=(f, tampon, legatura, tinta_fn, a, m, plecat.is_set), name="HdsIptvCitire")
		fir.daemon = True
		fir.start()
		rapid = recuperareRapida()
		sursa = m.sid if m.sid != "xtream" else urlsplit(tinta_fn() or "").netloc
		# Double the initial reserve, not the queue capacity or the reconnect timeout.
		dublu = (PREUMPLERE_OCTETI * 2, PREUMPLERE_S * 2) if getattr(self, "_linie_lenta", False) else None
		try:
			inceput = time.monotonic()

			def oprit():
				# asked again while it waits: the channel left behind may only now show how long its silence is
				octeti, secunde = dublu or _rezerva(sursa)
				# a server that sends the last seconds at once has already given the reserve
				strans = max(time.monotonic() - inceput, m.ceas_ts.continut)
				m.preumplere = min(100, max(int(tampon.octeti * 100 / octeti), int(strans * 100 / secunde)))
				return legatura.inchisa or m.preumplere >= 100
			tampon.asteapta(TAMPON_MAX, PREUMPLERE_S * 2, oprit)
			m.preumplere = 100
			m.trimis = True
			while not legatura.inchisa:
				b = _iaViu(tampon, legatura, rapid)
				if b is None:
					# told now: the next channel may start before this one is over
					m.ceas_ts.tacere(time.monotonic())
					_tineRezerva(sursa, m.ceas_ts)
					if tampon.sfarsit and not tampon.octeti:
						break
					continue
				self.wfile.write(b)
		finally:
			plecat.set()
			tampon.inchide()
			legatura.inchide()
			if not tampon.octeti:
				m.ceas_ts.tacere(time.monotonic())
			_tineRezerva(sursa, m.ceas_ts)

	_trimis = False

	def _antete(self, cod, tip, altele):
		self.send_response(cod)
		self.send_header("Content-Type", tip)
		self.send_header("Cache-Control", "no-store")
		self.send_header("Connection", "close")
		for k, v in altele.items():
			self.send_header(k, v)
		self.end_headers()
		self._trimis = True

	def _listaDin(self, f, sid, cheie, m=None):
		from Components.HdsIptvCitire import Limitat
		citire = Limitat(f, 2 * 1024 * 1024, C.TERMEN_ADRESA_S)
		bucati = []
		while True:
			b = citire.read(65536)
			if not b:
				break
			bucati.append(b)
		text = b"".join(bucati).decode("utf-8-sig")
		if m is not None and "KEY:" in text:
			from Components.HdsDvbIIncercare import protejat
			if protejat(text):
				m.motiv = "drm"
		return _listaHls(text, f.geturl(), sid, cheie, public=getattr(self, "_public", False),
			linie_lenta=getattr(self, "_linie_lenta", False))

	def _copiaza(self, f, m, film=None):
		masura = m
		cap = b"" if film is not None else None
		video = _VideoTs() if m is not None and (m.hls or m.video_type is None) else None
		while True:
			b = f.read1(65536)
			if not b:
				break
			if masura is not None:
				masura.adauga(len(b))
				if masura.hls and masura.pts0 is None:
					masura.pts0 = primulPts(b)
			if cap is not None:
				from Components import HdsTimpFilm
				cap += b
				pcr, pts = HdsTimpFilm.primulPcr(cap), primulPts(cap)
				if pcr is not None and pts is not None or len(cap) > HdsTimpFilm.OCTETI_CAUTATI:
					HdsTimpFilm.segment(film[0], film[1], film[2], pcr, pts)
					cap = None
			self.wfile.write(b)
			if video and video.left:
				video.observe(b, masura)

	def _direct(self, tinta, sid, cheie, public=False):
		"""Associate HLS requests with the stream that started them."""
		m = _masura
		if m is not None and (m.sid != sid or m.cheie != cheie):
			m = None
		try:
			self._public = public
			if public:
				from Components.HdsSurseOficiale import antete as antetePublice
				a = antetePublice()
			else:
				a = antete(sid, cheie)
			if self.headers.get("Range"):
				a["Range"] = self.headers["Range"][:128]
			termen = TERMEN_TRANSCODARE_S if sid in ALTE_SURSE else TERMEN_CITIRE_S
			with C.deschide(tinta, a, termen, "HEAD" if self.command == "HEAD" else None) as f:
				tip = f.headers.get("Content-Type", "application/octet-stream")
				lista = "mpegurl" in tip.lower() or f.geturl().split("?", 1)[0].lower().endswith(".m3u8")
				if lista and self.command != "HEAD":
					corp = self._listaDin(f, sid, cheie, m)
					self._antete(f.status, tip, {"Content-Length": str(len(corp))})
					self.wfile.write(corp)
					return
				self._antete(f.status, tip, dict((k, f.headers[k]) for k in ("Content-Length", "Content-Range", "Accept-Ranges") if f.headers.get(k)))
				if self.command == "HEAD":
					return
				self.connection.settimeout(TERMEN_SCRIERE_S)
				film = None
				if sid in ALTE_SURSE:
					from Components import HdsTimpFilm
					k = HdsTimpFilm.indice(sid, cheie, tinta)
					film = (sid, cheie, k) if k is not None else None
				self._copiaza(f, m, film)
		except (ConnectionError, socket.timeout):
			pass
		except C.EroareIptv as e:
			# a missing segment in a live stream is common: player skips it, user gets no window
			if not self._trimis:
				self._raspunde(e.cod if e.cod in (403, 404, 410) else 503)
		except Exception as e:
			print("[HdsIptvAdrese] %s/%s: %s" % (sid, cheie, type(e).__name__))
			if not self._trimis:
				self._raspunde(503)
		finally:
			self.close_connection = True

	def do_GET(self):
		self._cere()

	def do_HEAD(self):
		self._cere()


class _Server(ThreadingHTTPServer or object):
	daemon_threads = True
	allow_reuse_address = True


def porneste():
	"""Local server, only once. -> True if listening. An occupied port leaves channels without address, stops nothing."""
	global _server, _fir
	if _server is not None:
		return True
	if ThreadingHTTPServer is None:
		return False
	try:
		_server = _Server(("127.0.0.1", I.PORT), _Cerere)
	except (OSError, ValueError) as e:
		print("[HdsIptvAdrese] portul %d: %s" % (I.PORT, e))
		_server = None
		return False
	_fir = threading.Thread(target=_server.serve_forever, kwargs={"poll_interval": ASCULTARE_S}, name="HdsIptvAdrese")
	_fir.daemon = True
	_fir.start()
	return True


def opreste():
	"""Only for tests."""
	global _server, _fir
	if _server is not None:
		_server.shutdown()
		_server.server_close()
	_server = None
	_fir = None
	_canale.clear()
	_hls.clear()
	_hlsListe.clear()
	with _lacat:
		toate = [x for lista in _legaturi.values() for x in lista]
		_legaturi.clear()
		_inchise.clear()
	for x in toate:
		x.inchide()
	global _masura
	_masura = None
