# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""AVA2112A: the sound of a film taken from its source, ahead of the place where it plays.

What comes out of the loudspeakers can only be written down after it was heard. A film, a clip or a recording is already whole at its
source, so one ffmpeg, reading only its sound, runs from the place where the text is needed and writes small AAC (16 kHz, mono, about
4 KB a second). Nothing is computed in Python: the filter silencedetect says where nobody speaks, the frames are only counted, and when
enough is kept the pipe is not read any more, so ffmpeg, the network and the server stand still by themselves.

What is never read here: live streams, the films of subscription services (only what the receiver shows or sounds is theirs to use),
and a source whose account allows a single connection (a second one would stop the film)."""
import os
import re
import subprocess
import threading
import time

RATA = 16000
CADRU_S = 1024.0 / RATA		# one AAC frame
AMORSARE_S = CADRU_S		# the encoder puts one empty frame before the sound
REZERVA_S = 210.0		# seconds kept at most: over them the pipe is left alone
LINISTE_DB = -36
LINISTE_S = 0.28
TERMEN_PRIM_S = 40.0		# no sound for this long after the start: not readable
GRABIT_S = 40.0			# the first seconds are read as fast as the receiver can, the rest behind everything else
_START = re.compile(rb"silence_start: (-?[\d.]+)")
_SFARSIT = re.compile(rb"silence_end: (-?[\d.]+)")


# A server in the house is often a small box with one disk, from which someone else watches a film too (Eduard, 21.12: an RK3318 box
# with a USB disk): the film is read ahead at most at this speed.
OCTETI_CASA = 2000000
RITM_MINIM = 1.3


def _jurnal(text):
	print("[HdsSunetAvans] %s" % text)


class Sursa(object):
	"""where the sound of what plays now can be read: address or file, headers, the number of its sound track, a key that stays the same
	when the same film is watched again"""

	def __init__(self, cale, cheie, pista=0, antete=None, agent="", salt=True):
		self.cale, self.cheie, self.pista = cale, cheie, pista
		self.antete, self.agent = dict(antete or {}), agent
		self.salt = salt		# False: the address itself starts at the asked second (adresaDeLa)
		self.adresaDeLa = None		# function(second) -> address, made when it is needed (on the thread that reads); it may change `salt`
		self.octeti = 0			# bytes a second of the film, for a source that must not be read faster than OCTETI_CASA
		self.pregateste = None		# function(), called on the thread that reads before the first use: finds `octeti`
		self.alta = None		# function() -> True when there is another way to the same sound, after the first gave nothing
		self.inchis = None		# function() called when it is no longer read


def ritm(sursa):
	"""how many times faster than it is played a film may be read; 0: as fast as it comes"""
	return max(RITM_MINIM, OCTETI_CASA / float(sursa.octeti)) if sursa.octeti else 0.0


class Sunet(object):
	"""the sound from second `de_la` on"""

	def __init__(self, sursa, de_la, lansare=None, ceas=time.monotonic):
		self.sursa, self.de_la, self.ceas = sursa, max(0.0, float(de_la)), ceas
		self.cond = threading.Condition()
		self.cadre = []			# the frames kept
		self.prima = 0			# number of the first one kept
		self.linisti = []		# [start, end or None] in seconds of the film
		self.gata = False		# ffmpeg ended
		self.eroare = ""
		self.oprit = False
		self.nevoie = self.de_la	# what is before this second is no longer needed
		self.proces = (lansare or self._lanseaza)()
		self.pornit = ceas()
		threading.Thread(target=self._citeste, name="HdsSunetAvans", daemon=True).start()
		threading.Thread(target=self._asculta, name="HdsSunetLinisti", daemon=True).start()

	def comanda(self):
		s = self.sursa
		adresa = s.adresaDeLa(self.de_la) if s.adresaDeLa is not None else s.cale
		c = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-loglevel", "info", "-threads", "1"]
		if "://" in adresa:
			c += ["-rw_timeout", "20000000", "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "4"]
			if s.agent:
				c += ["-user_agent", s.agent]
			if s.antete:
				c += ["-headers", "".join("%s: %s\r\n" % x for x in s.antete.items())]
		if ritm(s) and s.salt:
			c += ["-readrate", "%.2f" % ritm(s)]
		if self.de_la > 0 and s.salt:
			c += ["-ss", "%.3f" % self.de_la]
		# measured on a ZGEMMA H8.2H Plus (load 18): one channel before anything else, a short filter and the quick coder read 30 s of
		# sound in 6 s instead of 17
		return c + ["-i", adresa, "-map", "0:a:%d" % s.pista, "-vn", "-sn", "-dn", "-af",
			"aformat=channel_layouts=mono,aresample=%d:async=1:first_pts=0:filter_size=8,silencedetect=n=%ddB:d=%.2f" % (RATA, LINISTE_DB, LINISTE_S),
			"-c:a", "aac", "-aac_coder", "fast", "-aac_tns", "0", "-aac_pns", "0", "-b:a", "32k", "-f", "adts", "-flush_packets", "1", "pipe:1"]

	def _lanseaza(self):
		return subprocess.Popen(self.comanda(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True)

	# ------------------------------------------------------------------ threads
	def _citeste(self):
		rest = b""
		grabit = True
		f = self.proces.stdout
		try:
			while not self.oprit:
				with self.cond:
					while not self.oprit and len(self.cadre) * CADRU_S > REZERVA_S:
						self.cond.wait(1.0)
				b = f.read1(8192) if hasattr(f, "read1") else os.read(f.fileno(), 8192)
				if not b:
					break
				rest += b
				noi, i = [], 0
				while i + 7 <= len(rest):
					if rest[i] != 0xFF or rest[i + 1] & 0xF6 != 0xF0:
						i += 1
						continue
					n = (rest[i + 3] & 3) << 11 | rest[i + 4] << 3 | rest[i + 5] >> 5
					if n < 7:
						i += 1
						continue
					if i + n > len(rest):
						break
					noi.append(rest[i:i + n])
					i += n
				rest = rest[i:]
				if noi:
					with self.cond:
						self.cadre += noi
						self.cond.notify_all()
					if grabit and self.pana() > self.de_la + GRABIT_S:
						grabit = False
						try:
							os.setpriority(os.PRIO_PROCESS, self.proces.pid, 8)
						except (AttributeError, OSError):
							pass
		except (OSError, ValueError) as e:
			self.eroare = self.eroare or type(e).__name__
		with self.cond:
			self.gata = True
			self.cond.notify_all()

	def _asculta(self):
		"""the lines of ffmpeg: the silences, and its last words when it fails (never the address)"""
		try:
			for l in self.proces.stderr:
				m = _START.search(l)
				if m:
					with self.cond:
						self.linisti.append([self.de_la + max(0.0, float(m.group(1))), None])
					continue
				m = _SFARSIT.search(l)
				if m:
					with self.cond:
						if self.linisti and self.linisti[-1][1] is None:
							self.linisti[-1][1] = self.de_la + float(m.group(1))
						del self.linisti[:-400]
					continue
				if b"rror" in l or b"nvalid" in l or b"enied" in l or b"orbidden" in l:
					self.eroare = re.sub(r"[a-z]+://\S+", "...", l.decode("utf-8", "replace").strip())[:120]
		except (OSError, ValueError):
			pass

	# ------------------------------------------------------------------ for the recogniser
	def pana(self):
		"""the second of the film up to which the sound is here"""
		return self.de_la + max(0.0, (self.prima + len(self.cadre)) * CADRU_S - AMORSARE_S)

	def inceput(self):
		return self.de_la + max(0.0, self.prima * CADRU_S - AMORSARE_S)

	def _numar(self, secunda):
		return max(0, int(round((secunda - self.de_la + AMORSARE_S) / CADRU_S)))

	def arunca(self, secunda):
		"""what is before `secunda` is not needed any more"""
		with self.cond:
			n = min(len(self.cadre), self._numar(secunda) - self.prima)
			if n > 0:
				del self.cadre[:n]
				self.prima += n
				self.cond.notify_all()

	def porniriVorbire(self, a, b):
		"""the moments between a and b when somebody starts to speak after a silence, from a on"""
		with self.cond:
			return [y - a for x, y in self.linisti if y is not None and a - 0.2 <= y <= b]

	def fereastra(self, a, minim, maxim, stop):
		"""the sound from second a, cut in the middle of the longest silence between `minim` and `maxim` seconds -> (b, AAC, cut in a silence,
		end of the film), or None when it cannot be had. Waits on the calling thread; stop() -> True ends the waiting."""
		tinta = a + maxim + 0.6
		with self.cond:
			while not self.gata and self.pana() < tinta:
				if stop() or self.oprit:
					return None
				if not self.cadre and not self.prima and self.ceas() - self.pornit > TERMEN_PRIM_S:
					self.eroare = self.eroare or "no sound in %d s" % TERMEN_PRIM_S
					return None
				self.cond.wait(0.5)
			pana = self.pana()
			if pana - a < 0.5:
				return None
			if self.gata and pana < tinta:
				b, in_liniste, capat = pana, True, True
			else:
				alese = []
				for x, y in self.linisti:
					y = pana if y is None else y
					x1, y1 = max(x, a + minim), min(y, a + maxim)
					if y1 - x1 > 0.15:
						alese.append((min(y - x, 2.0) + 0.5 * (y1 - a) / maxim, (x1 + y1) / 2.0))
				b, in_liniste, capat = max(alese)[1] if alese else a + maxim, bool(alese), False
			i, j = self._numar(a) - self.prima, self._numar(b) - self.prima
			if i < 0:
				return None
			return b, b"".join(self.cadre[i:j]), in_liniste, capat

	def inchide(self):
		self.oprit = True
		with self.cond:
			self.cadre = []
			self.cond.notify_all()
		p = self.proces

		def sfarsit():
			try:
				p.terminate()
				p.wait(2)
			except subprocess.TimeoutExpired:
				p.kill()
				p.wait()
			except OSError:
				pass
			for f in (p.stdout, p.stderr):
				try:
					f.close()
				except (OSError, ValueError, AttributeError):
					pass
			if self.sursa.inchis is not None:
				try:
					self.sursa.inchis()
				except Exception as e:
					_jurnal("closing: %s" % type(e).__name__)
		threading.Thread(target=sfarsit, name="HdsSunetSfarsit", daemon=True).start()


class Text(object):
	"""the lines of a text subtitle that is inside a film, read ahead of the picture: the player gives each line only at its moment.
	[(start, end, text)] in seconds of the film, in `linii`; read up to `pana`; `pozitie` is told by the one who uses them.
	ffprobe reads one part of the film at a time (the ffmpeg of the image writes no kind of text subtitle, ZGEMMA H8.2H Plus, 21.12)."""
	PRIMA_S = 60.0
	BUCATA_S = 120.0
	BUCATA_CASA_S = 30.0
	AVANS_S = 240.0
	_ASS = re.compile(r"\{[^}]*\}")
	_RAND = re.compile(r"^[0-9a-f]{8}: ")

	def __init__(self, sursa, numar, de_la=0.0, ruleaza=None):
		self.sursa, self.numar, self.de_la = sursa, numar, max(0.0, de_la)
		self.linii = []
		self.pana = self.pozitie = self.de_la
		self.gata = self.oprit = False
		self.lungime = 0.0
		self.proces = None
		self._ruleaza = ruleaza or self._cere
		self.trezeste = threading.Event()
		threading.Thread(target=self._citeste, name="HdsTextAvans", daemon=True).start()

	def comanda(self, a, b):
		s = self.sursa
		c = ["ffprobe", "-hide_banner", "-loglevel", "error", "-threads", "1"]
		if "://" in s.cale:
			c += ["-rw_timeout", "20000000"]
			if s.agent:
				c += ["-user_agent", s.agent]
			if s.antete:
				c += ["-headers", "".join("%s: %s\r\n" % x for x in s.antete.items())]
		return c + ["-select_streams", "s:%d" % self.numar, "-read_intervals", "%.3f%%%.3f" % (a, b), "-show_packets", "-show_data",
			"-show_entries", "packet=pts_time,duration_time,data:stream=codec_name:format=duration", "-of", "json", s.cale]

	def _cere(self, a, b):
		p = self.proces = subprocess.Popen(self.comanda(a, b), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, close_fds=True)
		try:
			os.setpriority(os.PRIO_PROCESS, p.pid, 5)
		except (AttributeError, OSError):
			pass
		if self.oprit:
			p.kill()
		return p.communicate()[0]

	@classmethod
	def _text(cls, date, codec):
		"""the payload of one packet, as ffprobe prints it (rows of 16 bytes in hexadecimal) -> text with its rows"""
		brut = b"".join(bytes.fromhex(r[10:50].replace(" ", "")) for r in (date or "").split("\n") if cls._RAND.match(r))
		if codec == "mov_text":
			brut = brut[2:2 + int.from_bytes(brut[:2], "big")]
		text = brut.decode("utf-8", "replace").replace("\0", "").replace("\r", "")
		if codec in ("ass", "ssa"):
			parti = text.split(",", 8)		# ReadOrder, Layer, Style, Name, three margins, Effect, Text
			text = cls._ASS.sub("", parti[8] if len(parti) == 9 else "").replace("\\N", "\n").replace("\\n", "\n").replace("\\h", " ")
		return text.strip("\n")

	def _citeste(self):
		import json
		esecuri = 0
		try:
			if self.sursa.pregateste is not None:
				self.sursa.pregateste()
		except Exception as e:
			_jurnal("the film for its text: %s" % type(e).__name__)
		while not self.oprit and not self.gata:
			if self.pana > self.pozitie + self.AVANS_S:
				self.trezeste.wait(2.0)
				self.trezeste.clear()
				continue
			a = self.pana
			b = a + (self.PRIMA_S if a == self.de_la else self.BUCATA_S)
			if self.sursa.octeti:
				b = a + self.BUCATA_CASA_S
			la = time.monotonic()
			try:
				j = json.loads(self._ruleaza(a, b) or b"{}")
				if self.oprit:
					break
				if not j.get("streams"):
					raise ValueError("no answer")
				codec = j["streams"][0].get("codec_name") or ""
				self.lungime = float((j.get("format") or {}).get("duration") or 0)
				ultima = self.linii[-1][0] if self.linii else -1.0
				for p in j.get("packets") or []:
					t = float(p.get("pts_time") or -1)
					text = self._text(p.get("data"), codec)
					if t > ultima + 0.005 and text:
						ultima = t
						self.linii.append((t, t + max(0.3, float(p.get("duration_time") or 3.0)), text))
				self.pana = b
				esecuri = 0
				if self.sursa.octeti and self.pana > self.pozitie + 20.0:
					# ffprobe reads as fast as it can: the pause after it keeps the average
					self.trezeste.wait(max(0.0, (b - a) / ritm(self.sursa) - (time.monotonic() - la)))
				if self.lungime and b >= self.lungime:
					self.gata = True
			except Exception as e:
				esecuri += 1
				_jurnal("text inside the film at second %d: %s" % (a, type(e).__name__))
				if esecuri >= 3:
					self.gata = True
					break
				self.trezeste.wait(3.0)

	def inchide(self):
		self.oprit = True
		self.trezeste.set()
		p = self.proces
		if p is not None and p.poll() is None:
			try:
				p.kill()		# its thread takes the end
			except OSError:
				pass


# ---------------------------------------------------------------------- which films can be read ahead

_EXT = re.compile(r"\.(mkv|mp4|m4v|mov|avi|divx|webm|mpg|mpeg|vob|flv|wmv|ts|m2ts|mts|trp)$", re.I)
_MEDIA = re.compile(r"^http://127\.0\.0\.1:\d+/media/([0-9a-f]{8})/([A-Za-z0-9_.\-]{1,64})$")
_RELEU = re.compile(r"^http://127\.0\.0\.1:\d+/tv/([0-9a-f]{8})/([A-Za-z0-9_.\-]{1,64})$")
_BAZA_URL = re.compile(r'mimeType="audio.*?<BaseURL>([^<]+)</BaseURL>', re.S)
_XTREAM = re.compile(r"/(?:movie|series)/[^/]+/[^/]+/\d+\.", re.I)
_neciteibile = set()		# films whose sound could not be read in this session


def necitibila(cheie):
	if len(_neciteibile) > 200:
		_neciteibile.clear()
	_neciteibile.add(cheie)


def sursa(cale, pista=0):
	"""the Sursa of a film, by the path of its service reference; None when it cannot be read ahead. Quick: called on the main loop."""
	s = _sursa((cale or "").replace("%3a", ":").replace("%3A", ":"), pista)
	return s if s is not None and s.cheie not in _neciteibile else None


def sursaFilm(cale):
	"""the file of the film itself, for the subtitles inside it; None when it cannot be read besides the player"""
	cale = (cale or "").replace("%3a", ":").replace("%3A", ":")
	m = _MEDIA.match(cale)
	if m:
		from Components import HdsIptvAdrese as A
		f = getattr(A.ALTE_SURSE.get(m.group(1)), "filmAvans", None)
		return f(m.group(2)) if f is not None else None
	return None if cale.endswith(".mpd") else _sursa(cale, 0)


def _sursa(cale, pista):
	if cale.startswith("/"):
		if cale.endswith(".mpd"):
			return _youtube(cale, pista)
		if not _EXT.search(cale) or cale.startswith("/tmp/"):
			return None
		try:
			marime = os.path.getsize(cale)
		except OSError:
			return None
		if os.path.exists(cale + ".ap") and time.time() - os.path.getmtime(cale) < 15:
			return None			# a recording still being written, timeshift: the live way
		return Sursa(cale, "%s|%d|a%d" % (os.path.basename(cale), marime, pista), pista)
	m = _MEDIA.match(cale)
	if m:
		return _serverDinCasa(m.group(1), m.group(2), pista)
	m = _RELEU.match(cale)
	if m:
		return _iptv(m.group(1), m.group(2), pista)
	if re.match(r"^https?://", cale) and _EXT.search(cale.split("?")[0]) and not cale.split("?")[0].lower().endswith(".ts") and not _XTREAM.search(cale):
		return Sursa(cale, "%s|a%d" % (cale.split("?")[0], pista), pista)
	return None


def _youtube(cale, pista):
	"""the sound addresses are in the local list the player reads (HdsYouTube._scrie_mpd), one for each language"""
	try:
		with open(cale, encoding="utf-8") as f:
			text = f.read(256 * 1024)
	except (OSError, UnicodeDecodeError):
		return None
	adrese = [x.replace("&amp;", "&") for x in _BAZA_URL.findall(text)]
	if not adrese:
		return None
	pista = pista if 0 <= pista < len(adrese) else 0
	video = os.path.basename(cale)[:-4].replace("hds-youtube-", "", 1)
	return Sursa(adrese[pista], "yt|%s|a%d" % (video, pista), 0)


def _serverDinCasa(sid, cheie, pista):
	from Components import HdsIptvAdrese as A
	src = A.ALTE_SURSE.get(sid)
	f = getattr(src, "sunetAvans", None)
	return f(cheie, pista) if f is not None else None


def _iptv(sid, cheie, pista):
	"""a film from a provider: only when the account allows another connection besides the film"""
	from Components import HdsIptvAdrese as A
	from Components import HdsIptvSurse as I
	s = I.sursa(sid, A._sursele())
	# only accounts whose film address is known without asking the provider (this runs on the main loop)
	if not s or s.get("fel") != "xtream" or not A._FILM.match(cheie) or int(s.get("conexiuni") or 1) < 2:
		return None
	try:
		adresa = A.adresa(sid, cheie)
		if not adresa:
			return None
		return Sursa(adresa, "iptv|%s|%s|a%d" % (sid, cheie, pista), pista, {k: v for k, v in (A.antete(sid, cheie) or {}).items() if k.lower() not in ("range", "accept-encoding")})
	except Exception as e:
		_jurnal("provider film: %s" % type(e).__name__)
		return None
