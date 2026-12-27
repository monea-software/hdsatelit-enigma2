# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""IAT2112A: the picture waits for the translation on a live channel.

The channel plays from its own timeshift buffer, INTARZIERE_S behind the tuner; the speech recognition and the station
teletext are read from the END of the same file (the live edge, already descrambled), so the translated text and its
voice are ready when the picture gets there. No other demux filter is opened (on HiSilicon a second filter on the sound
takes it from the decoder).

The buffer is a small one: what was played is given back to the storage (fallocate, punch hole), so the file keeps its
growing offsets but holds only the last seconds. It stays in memory (a tmpfs of our own) when enough of it is free, else on
the disk or stick of the timeshift, never on the internal flash (peDispozitivExtern). Only the service functions pause / unpause / startTimeshift are used; the seek state
of the InfoBar stays "play" and the channel keeps the keys of a live channel (InfoBarGenerics asks activa()).

Main loop: everything except Veghe (reads the end of the file, keeps the time line, trims the file)."""
import errno
import os
import re
import threading
import time
from collections import deque

# How far the picture stays behind: until the words of a sentence are known, counted from its first word (PRP2112A, measured
# on ZGEMMA H8.2H: the receiver knows the end of a sentence 2.0 s after its last word, a sentence takes 6-7 s), plus the
# translation, plus what the chosen voice needs (the free voice of Microsoft answers in 5 s, that of Google in 1 s).
STIUT_S = {"vorbire": 11.0, "receptor": 11.0, "post": 7.0, "pregatit": 1.0}
TRADUCERE_S = 1.5
VOCE_S = {"google_gratuit": 1.0, "edge": 5.5, "google": 1.0, "azure": 1.5, "elevenlabs": 1.5, "openai": 2.5, "gemini": 4.0}
VOCE_ALTA_S = 2.0
# Speech read by the voice: 16 s (median) to 20 s from the first word of a sentence to its voice at 1.25 (PRP2112A, .102, 21.12),
# because the Romanian is longer than what it translates; less only when a buffer that long has no place (alegeLocul)
CU_VOCE_S = 20.0
INTARZIERE_MIN_S, INTARZIERE_MAX_S = 4.0, 15.0
MAI_SCURTE_S = (15.0, 12.0)
STAT_PE_CANAL_S = 2.5		# a channel is delayed only after this long on it (fast zapping stays as it was)
FARA_IMAGINE_S = 8.0		# no picture clock for this long after the zap: nothing plays, no delay
CERERE_VIE_S = 2.5		# speech / translation ask again all the time; without a request the channel goes back to live
INCEPUT_S = 1.3			# what the buffer has before the channel goes over to it: the service starts one second before its end
INAINTE_DE_CAPAT_S = 1.0	# where the service starts in the buffer, before its end (seekTo(0, -1000), servicedvb.cpp)
POZA_S = 4.5			# the still picture of the channel is waited for this long (the channel plays on, live, until it comes)
CEAS_OPRIT_S = 6.0		# the picture does not move this long after the start: back to live, not tried again here
FARA_TABELE_S = 5.0		# the service answers without a timeshift this long (its video PID is not known): given up
PORNIRI_MAX = 2			# on one visit of a channel
REFUZ_S = 120.0			# no room: looked for again after this long, or at the next visit
REFUZ_GOL_S = 5.0		# nothing plays: the same, for a tuner or a dish that comes late
REFUZ_CADERE_S = 300.0		# the picture was stopped for nothing PORNIRI_MAX times: live for this long, on every visit
PAS_MS = 100
DOSAR = "hds-intarziat"
MEMORIE = "/tmp/hds-intarziat"
MARIME_MONTARE_MB = 1200	# only a limit (a tmpfs takes memory as it fills); the service refuses a place under 1 GB
LIBER_MEMORIE = 200 << 20	# free memory left beside the buffer
LIBER_MINIM = 90 << 20		# under this while it runs: the buffer goes away
LIBER_LOC = 300 << 20		# the same for the place of the buffer (a stick without holes, a recording beside it); the service stops at 256 MB
MB_PE_S = {"4k": 4.5, "hd": 2.0, "sd": 0.8}	# MB a second, what a full buffer is counted with
INCEPUT_PASTRAT = 4 << 20	# the start of the file stays: tables and the first PTS (eDVBTSTools reads them there)
TAIE_LA_S = 3.0
REZERVA_TAIERE_S = 12.0	# seconds kept behind the picture
FARA_TAIERE_MAX = 3500 << 20	# a file system without holes (FAT): the buffer starts again before 4 GB
PAGINA = 1 << 20
PACHET = 188
CAP_S = 0.5			# the head of the file is looked at this long after the start, when the bytes of this channel come surely
CAP_CEAS_S = 30.0		# a clock farther than this from the live one belongs to what the recording demux still had
CAP_CAUTAT = 16 << 20
CITIRE = PACHET * 1400
CITIRI = 16			# as many of them in one step while the reader is behind
MODULO = 1 << 31

FALLOC_KEEP_SIZE, FALLOC_PUNCH_HOLE = 1, 2


def _jurnal(text):
	print("[HdsImagineIntarziata] %s" % text)


def _(text):
	try:
		import builtins
		return builtins._(text)
	except AttributeError:
		return text


def distanta(a, b, modulo=MODULO):
	"""a - b on a clock that starts again, in seconds of 90 kHz"""
	return ((a - b + modulo // 2) % modulo - modulo // 2) / 90000.0


# ------------------------------------------------------------------ storage

_libc = [None]


def _biblioteca():
	if _libc[0] is None:
		import ctypes
		_libc[0] = ctypes.CDLL(None, use_errno=True)
	return _libc[0]


def gaura(fd, de_la, cat):
	"""give the pages of [de_la, de_la + cat) back to the storage, the offsets stay; 0 or the errno"""
	import ctypes
	c = _biblioteca()
	f = getattr(c, "fallocate64", None) or c.fallocate		# on musl and on 64 bits only fallocate, with 64-bit offsets
	f.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int64, ctypes.c_int64]
	f.restype = ctypes.c_int
	return ctypes.get_errno() or errno.EIO if f(fd, FALLOC_KEEP_SIZE | FALLOC_PUNCH_HOLE, de_la, cat) else 0


def memorieLibera(cale="/proc/meminfo"):
	"""bytes that can still be taken without swapping, 0 when not known"""
	v = {}
	try:
		with open(cale) as f:
			for rand in f:
				c = rand.split()
				if len(c) > 1 and c[1].isdigit():
					v[c[0]] = int(c[1]) << 10
	except (OSError, IOError):
		return 0
	return v.get("MemAvailable:", v.get("MemFree:", 0) + v.get("Cached:", 0) // 2)


def locLiber(fd):
	"""free bytes on the storage of an open file (LIBER_LOC when the system does not say)"""
	try:
		s = os.fstatvfs(fd)
		return s.f_bavail * s.f_frsize
	except (OSError, AttributeError):
		return LIBER_LOC


def monteazaMemorie(cale=MEMORIE):
	"""our own tmpfs: its size is only a limit, over what the service asks as free space"""
	try:
		os.makedirs(cale, exist_ok=True)
		s = os.statvfs(cale)
		if os.path.ismount(cale):
			with open("/proc/mounts") as f:
				memorie = any(r.split()[1:3] == [os.path.realpath(cale), "tmpfs"] for r in f)		# /tmp may be a link
			return memorie and s.f_bavail * s.f_bsize > 1 << 30
		import ctypes
		c = _biblioteca()
		if c.mount(b"hds-intarziat", cale.encode(), b"tmpfs", ctypes.c_ulong(0), ("size=%dm,mode=0700" % MARIME_MONTARE_MB).encode()):
			_jurnal("no memory buffer: mount errno %d" % ctypes.get_errno())
			return False
		return True
	except (OSError, AttributeError) as e:
		_jurnal("no memory buffer: %s" % e)
		return False


def goleste(dosar):
	"""what a stopped interface left behind (only our own folder)"""
	try:
		for n in os.listdir(dosar):
			if n.startswith("timeshift."):
				os.truncate(os.path.join(dosar, n), 0)
				os.unlink(os.path.join(dosar, n))
	except OSError:
		pass


_viteze = {}		# mount point -> measured writing speed (MB/s), once in a session


def vitezaScriere(dosar, mb=16):
	"""MB/s written on this place, measured once (called on a worker thread)"""
	try:
		cheie = os.stat(dosar).st_dev
		if cheie in _viteze:
			return _viteze[cheie]
		cale = os.path.join(dosar, "viteza.tmp")
		b = os.urandom(1 << 20)
		t = time.monotonic()
		with open(cale, "wb", 0) as f:
			for _i in range(mb):
				f.write(b)
			os.fsync(f.fileno())
		_viteze[cheie] = mb / max(0.001, time.monotonic() - t)
		os.unlink(cale)
		return _viteze[cheie]
	except OSError:
		return 0.0


def peDispozitivExtern(cale, montari=None, sys_block="/sys/block", stat=os.stat, realpath=None):
	"""True only when `cale` is on a mounted device that is not the root of the receiver and is not its internal flash (Eduard
	21.12: the buffer is written all the time, the flash would wear out): a USB or SATA disk or stick, an SD card, the network. A
	folder named /media/hdd on the flash, an eMMC partition, UBI, loop and overlay are refused."""
	from Components import HdsStocare as S
	m = S.montarePentru(cale, montari, realpath)
	if m is None or m[0] == "/":
		return False
	try:
		if stat(cale).st_dev == stat("/").st_dev:
			return False
	except OSError:
		return False
	if m[1] in ("nfs", "nfs4", "cifs", "smb3"):
		return True
	nume = os.path.basename((realpath or os.path.realpath)(m[2] or ""))
	if re.match(r"(sd[a-z]+|nvme\d+n\d+)p?\d*$", nume):
		return True
	card = re.match(r"(mmcblk\d+)p?\d*$", nume)
	if card:
		try:
			with open(os.path.join(sys_block, card.group(1), "device", "type")) as f:
				return f.read().strip() == "SD"		# "MMC" = the flash soldered on the board
		except (OSError, IOError):
			return False
	return False


class Loc(object):
	"""where the buffer goes: `cale` ("" = nowhere, `motiv` says why), `fel` "memorie" / "disc" """
	__slots__ = ("cale", "fel", "motiv", "secunde")

	def __init__(self, cale="", fel="", motiv="", secunde=0.0):
		self.cale, self.fel, self.motiv, self.secunde = cale, fel, motiv, secunde


def alegeLocul(imagine, secunde, usage=None, memorie=None, monteaza=monteazaMemorie):
	"""memory when LIBER_MEMORIE stays free beside a full buffer, else the timeshift disk or stick, when it writes fast
	enough (measured once in a session). Called on a worker thread: a disk that sleeps answers late."""
	are = memorieLibera() if memorie is None else memorie
	mb_s = MB_PE_S.get(imagine, MB_PE_S["hd"])

	def inMemorie(s):
		return are - int(mb_s * (s + REZERVA_TAIERE_S) * (1 << 20)) >= LIBER_MEMORIE and monteaza()
	if inMemorie(secunde):
		return Loc(MEMORIE, "memorie", secunde=secunde)
	loc = _peDisc(mb_s, usage)
	if loc.cale:
		loc.secunde = secunde
		return loc
	for s in MAI_SCURTE_S:
		if s < secunde and inMemorie(s):
			_jurnal("no room for %.0f s, no disk (%s): %.0f s in memory" % (secunde, loc.motiv, s))
			return Loc(MEMORIE, "memorie", secunde=s)
	return loc


def stickulImaginii():
	"""the disk, stick or card where the image puts by itself what its memory has no room for (Components/HdsAplicatiiStick.py: with a Linux
	file system, not the one the image runs from, the one with the most room), "" without any. The place chosen for the timeshift is
	often /media/hdd, which is not there when the stick is mounted under its own name."""
	from Components import HdsAplicatiiStick as A
	l = A.locuri()
	return l[0]["punct"] if l else ""


def _peDisc(mb_s, usage):
	try:
		from Components import HdsStocare as S
		if usage is None:
			from Components.config import config
			usage = config.usage
		loc = _peLocul(S, S.locPornireTimeshift(usage), mb_s)
		stick = "" if loc.cale else stickulImaginii()
		if stick:
			altul = _peLocul(S, stick, mb_s)
			if altul.cale or loc.motiv == "fara_disc":
				return altul		# a slow or a full stick says more than a missing one
		return loc
	except (OSError, ImportError, AttributeError, KeyError) as e:
		_jurnal("no place on the disk: %s" % e)
		return Loc(motiv="fara_disc")


def _peLocul(S, cale, mb_s):
	try:
		bun, motiv = S.verificaDisc(cale)
		if not bun:
			return Loc(motiv="fara_disc" if motiv in ("lipsa", "ram", "intern", "mic") else motiv)
		if not peDispozitivExtern(cale):
			_jurnal("%s is on the internal flash: no buffer there" % cale)
			return Loc(motiv="fara_disc")
		dosar = os.path.join(cale, DOSAR)
		goleste(dosar)
		if (S.liberOcteti(cale) or 0) < S.MINIM_LIBER_TIMESHIFT:
			return Loc(motiv="plin")
		os.makedirs(dosar, exist_ok=True)
		v = vitezaScriere(dosar)
		if v < mb_s * 1.3:
			_jurnal("%s writes %.1f MB/s, the channel may need %.1f" % (cale, v, mb_s * 1.3))
			return Loc(motiv="incet")
		return Loc(dosar, "disc")
	except OSError as e:
		_jurnal("no place on %s: %s" % (cale, e))
		return Loc(motiv="fara_disc")


class Cautare(object):
	"""alegeLocul for one channel, on its own thread"""

	def __init__(self, canal, functie, imagine, secunde, la=0.0):
		self.canal, self.loc, self.gata, self.la = canal, Loc(), threading.Event(), la

		def lucru():
			try:
				self.loc = functie(imagine, secunde)
			except Exception as e:
				_jurnal("place: %s: %s" % (e.__class__.__name__, str(e)[:120]))
			self.gata.set()
		threading.Thread(target=lucru, name="HdsIntarziereLoc", daemon=True).start()


# ------------------------------------------------------------------ time

class Linie(object):
	"""the clock of the stream (31 bits of the PTS) laid on one line of seconds without jumps: an advert with its own
	clock, the clock starting again, a lost second. Fed in reading order; asked for the place of any PTS near the end."""
	SALT_S = 5.0

	def __init__(self):
		self.bucati = deque(maxlen=24)		# [first pts, first second, last pts, last second]
		self.salturi = 0

	def adauga(self, pts, acum):
		"""`acum`: the arrival (monotonic), used only to measure a jump"""
		pts &= MODULO - 1
		if self.bucati:
			b = self.bucati[-1]
			d = distanta(pts, b[2])
			if -1.0 <= d <= self.SALT_S:
				if d > 0:
					b[2], b[3] = pts, b[3] + d
				self.la = acum
				return
			t = b[3] + max(0.0, min(30.0, acum - self.la))
			self.salturi += 1
		else:
			t = 0.0
		self.bucati.append([pts, t, pts, t])
		self.la = acum

	def loc(self, pts):
		"""the second of this PTS on the line, None when it belongs to none of the pieces"""
		pts &= MODULO - 1
		for b in reversed(list(self.bucati)):
			d = distanta(pts, b[0])
			if -2.0 <= d <= b[3] - b[1] + 12.0:
				return b[1] + d
		return None

	def capat(self):
		return self.bucati[-1][3] if self.bucati else None


def ptsuri(b, citeste):
	"""the PTS of every PES in these bytes: one read may hold many seconds of sound, and a jump between them"""
	i = 0
	while True:
		i = b.find(b"\x00\x00\x01", i)
		if i < 0 or i + 14 > len(b):
			return
		pts = citeste(b[i:i + 14])
		lung = b[i + 4] << 8 | b[i + 5]
		i += 6 + lung if pts is not None and lung else 4
		if pts is not None:
			yield pts


def ceasPachet(b, i):
	"""the clock (33 bits) this packet gives to eDVBTSTools::getPTS (lib/dvb/tstools.cpp): the PCR, else the PTS of a PES of sound or
	picture; None"""
	p = i + 4
	if b[i + 3] & 0x20:
		lung = b[i + 4]
		if lung >= 183:
			return None
		if lung and b[i + 5] & 0x10:
			return b[i + 6] << 25 | b[i + 7] << 17 | b[i + 8] << 9 | b[i + 9] << 1 | b[i + 10] >> 7
		p += 1 + lung
	if not b[i + 1] & 0x40 or p + 14 > i + PACHET or b[p:p + 3] != b"\0\0\1":
		return None
	if b[p + 3] & 0xE0 != 0xC0 and b[p + 3] & 0xF0 != 0xE0 and b[p + 3] != 0xFD or not b[p + 7] & 0x80:
		return None
	return (b[p + 9] & 0x0E) << 29 | b[p + 10] << 22 | (b[p + 11] & 0xFE) << 14 | b[p + 12] << 7 | b[p + 13] >> 1


def pachetCeas(c):
	"""an empty packet (PID 0x1FFF, no decoder takes it) with this clock"""
	return bytes((0x47, 0x1F, 0xFF, 0x30, 7, 0x10, c >> 25 & 255, c >> 17 & 255, c >> 9 & 255, c >> 1 & 255, (c & 1) << 7 | 0x7E, 0)) + b"\xff" * 176


def curataCapul(cale, viu):
	"""The recording demux of some receivers (Viper 4K V20, 22.12) still gives the last packets of the channel before, so the file begins with
	them. The service takes the length of the buffer from the first clock in it: tens of thousands of seconds instead of a few, and it
	goes to a place that does not exist ("the buffer does not play"). What comes before the first clock near the live one (`viu`) becomes
	empty packets, in place, and the first of them carries that clock: the service looks for one only in the first 256 KB. Returns the bytes
	emptied: 0 = it begins well, -1 = no such clock in it (left as it is)."""
	with open(cale, "r+b", 0) as f:
		baza, b, strain = 0, b"", False
		while baza < CAP_CAUTAT:
			nou = f.read(PACHET * 2800)
			if not nou:
				return -1
			b += nou
			i = 0
			while i + PACHET <= len(b):
				if b[i] != 0x47:
					i += 1
					continue
				c = ceasPachet(b, i)
				if c is not None:
					if abs(distanta(c, viu)) <= CAP_CEAS_S:
						pana = baza + i - (baza + i) % PACHET if strain else 0
						gol = (b"\x47\x1f\xff\x10" + b"\xff" * 184) * 2800
						f.seek(0)
						for la in range(0, pana, len(gol)):
							f.write(gol[:pana - la])
						if pana:
							f.seek(0)
							f.write(pachetCeas(c))
						return pana
					strain = True
				i += PACHET
			baza, b = baza + i, b[i:]
	return -1


class Ceas(object):
	"""the second of the line the decoder shows now; between two answers of the driver it goes on with the system clock"""

	def __init__(self, linie, citeste, ceas=time.monotonic):
		self.linie, self.citeste, self.ceas = linie, citeste, ceas
		self.t, self.la, self.sta = None, 0.0, True
		self.brut = None
		self.intrebat = 0.0
		self.miscat = 0.0		# when the clock of the decoder moved last

	def pune(self, t, sta=False):
		self.t, self.la, self.sta = t, self.ceas(), sta

	def __call__(self):
		acum = self.ceas()
		if self.t is None:
			return 0.0
		t = self.t if self.sta else self.t + acum - self.la
		if not self.sta and acum - self.intrebat >= 0.04:
			self.intrebat = acum
			brut = self.citeste()
			if brut is not None and brut != self.brut:
				self.brut = brut
				self.miscat = acum
				real = self.linie.loc(brut)
				if real is not None:
					# a driver gives its clock in steps: small differences are followed slowly, a real one at once
					t = real if abs(real - t) > 0.4 else t + 0.1 * (real - t)
			elif acum - self.miscat > 1.5:
				t = self.t		# the decoder stands still
		self.t, self.la = t, acum
		return t


# ------------------------------------------------------------------ the live edge of the file

def filtrul():
	from Components.HdsRadioAnaliza import FiltruTs
	return FiltruTs


class SursaCoada(object):
	"""the sound of the channel from the end of the buffer, for HdsVorbire.Cititor (the interface of
	HdsRadioAnaliza.SursaDemux): PES bytes of one PID"""

	def __init__(self, cale, pid, de_la=0):
		self.cai, self.pid, self.de_la = [cale], pid, de_la
		self.f = self.filtru = None

	def deschide(self, cale):
		FiltruTs = filtrul()
		try:
			self.f = open(cale, "rb", 0)
			self.f.seek(self.de_la - self.de_la % PACHET)
		except OSError as e:
			return "buffer: %s" % e
		self.filtru = FiltruTs(self.pid, de_la_pes=True)
		return ""

	def citeste(self, ms):
		r = []
		for _i in range(CITIRI):
			b = self.f.read(CITIRE) if self.f else b""
			if b:
				r.append(self.filtru.adauga(b))		# a lost packet is seen by the filter itself (de_la_pes)
			if len(b) < CITIRE:
				break		# the end: a channel of 13 Mbit/s fills one CITIRE in 0.16 s, so one a step was not enough
		if not r:
			time.sleep(min(ms, 100) / 1000.0)
		return b"".join(r)

	def inchide(self):
		if self.f:
			# opened again (another service, a break): from the live edge, not from the start once more
			try:
				self.de_la = max(self.de_la, self.f.tell())
			except (OSError, ValueError):
				pass
			self.f.close()
		self.f = self.filtru = None


class Veghe(object):
	"""the worker of one buffer: the time line, the arrival of the bytes, the trimming"""

	def __init__(self, cale, pid, ceas=time.monotonic, taie=gaura):
		self.cale, self.pid, self.ceas, self.taie = cale, pid, ceas, taie
		self.linie = Linie()
		self.stop = threading.Event()
		self.sosiri = deque(maxlen=400)		# (monotonic, file size), about one a second
		self.pana = None			# trim up to what came before this moment (monotonic); None: nothing
		self.taiat = INCEPUT_PASTRAT
		self.fara_gauri = False
		self.marime = 0
		self.eroare = ""
		self.pastreaza = False			# the file belongs to the timeshift of the person now
		self.cap = None				# the head of the file: None = not looked at yet, else what curataCapul answered
		self.fd = os.open(cale, os.O_RDWR)
		self.fir = threading.Thread(target=self._lucru, name="HdsIntarziere", daemon=True)

	def _lucru(self):
		try:
			self._bucla()
		except Exception as e:
			self.eroare = "%s: %s" % (e.__class__.__name__, str(e)[:120])
			_jurnal("watcher stopped: %s" % self.eroare)
		finally:
			if self.stop.is_set() and not self.pastreaza:
				# the memory comes back now; the service removes the file later, slowly
				try:
					os.ftruncate(self.fd, 0)
				except OSError:
					pass
			os.close(self.fd)
			self.fd = -1

	def _bucla(self):
		from Components import HdsVorbire as V
		s = SursaCoada(self.cale, self.pid)
		s.deschide(self.cale)
		taiat_la = nota = 0.0
		inceput = self.ceas()
		while not self.stop.is_set():
			if s.pid != self.pid:
				s.inchide()
				s = SursaCoada(self.cale, self.pid, max(0, self.marime - CITIRE))
				s.deschide(self.cale)
			b = s.citeste(100)
			acum = self.ceas()
			if b:
				for pts in ptsuri(b, V.ptsAudio):
					self.linie.adauga(pts, acum)
			if self.cap is None and self.linie.bucati and self.linie.la - inceput >= CAP_S:
				try:
					self.cap = curataCapul(self.cale, self.linie.bucati[-1][2])
				except OSError as e:
					self.cap = -1
					_jurnal("the head of the buffer: %s" % e)
				if self.cap:
					_jurnal("the buffer begins with another clock: %s" % (("%d kB emptied" % (self.cap >> 10)) if self.cap > 0 else "left as it is"))
			if acum - nota >= 1.0:
				nota = acum
				self.marime = os.fstat(self.fd).st_size
				self.sosiri.append((acum, self.marime))
				if locLiber(self.fd) < LIBER_LOC:
					self.eroare = "the storage is almost full"
			if self.pana is not None and not self.fara_gauri and acum - taiat_la >= TAIE_LA_S:
				taiat_la = acum
				self._taie()
			self.stop.wait(0.15)
		s.inchide()

	def octetul(self, la):
		"""the size the file had at this moment (monotonic)"""
		return max([0] + [marime for sosit, marime in list(self.sosiri) if sosit <= la])

	def _taie(self):
		pana = 0
		for la, marime in self.sosiri:
			if la > self.pana:
				break
			pana = marime
		pana -= pana % PAGINA
		if pana - self.taiat < PAGINA:
			return
		e = self.taie(self.fd, self.taiat, pana - self.taiat)
		if e:
			self.fara_gauri = True
			_jurnal("this file system keeps what was played (errno %d): the buffer starts again at %d MB" % (e, FARA_TAIERE_MAX >> 20))
			return
		self.taiat = pana

	def opreste(self):
		self.stop.set()


# ------------------------------------------------------------------ the channel

class Intarziere(object):
	"""the delay of the channel shown by one InfoBar"""

	def __init__(self, owner, ceas=time.monotonic, timer=None, fereastra=None, loc=alegeLocul, veghe=Veghe):
		self.owner, self.ceas = owner, ceas
		self.loc_functie, self.veghe_clasa, self.fereastra_clasa = loc, veghe, fereastra
		self.canal = None
		self.de_la = 0.0
		self.porniri = 0
		self.refuz = {}			# channel -> [why it plays live, until when, kind: "loc" / "gol" (nothing was stopped) / "cadere"]
		self.motiv = ""			# the last reason, for the settings screens
		self.cadru_vazut = None
		self.fereastra = None
		self.epoca = 0
		self.cautare = None
		self.pista = None		# the subtitle track that is being translated
		self.pid = None			# the sound track that is heard
		self._zero()
		if timer is None:
			from enigma import eTimer
			timer = eTimer()
			timer.callback.append(self.pasSigur)
		self.timer = timer
		self.merge_timer = False

	def _zero(self):
		self.stare = "oprit"		# oprit / aduna (the picture waits) / merge (it plays behind)
		self.veghe = self.ceas_imagine = self.loc = None
		self.cerut = {}			# who needs it -> when it was asked last
		self.inceput = self.asteapta_pana = self.pornit_la = 0.0
		self.faza = self.octet = 0
		self.fara_ts = None		# since when the service has no timeshift for us
		self.poza_ceruta = False

	# ---------------------------------------------------------- what the others ask
	def cere(self, canal, fel, pid=None):
		"""empty: it plays live, as without this module; "asteapta": it will be delayed, open nothing yet; "aduna", "merge":
		the live edge can be read"""
		acum = self.ceas()
		if canal != self.canal:
			self.canalNou(canal)
		if self.stare != "oprit":
			self.cerut[fel] = acum
			if pid and 0 < pid < 0x1FFF and self.veghe.pid != pid:
				self.veghe.pid = self.pid = pid		# another sound track
			return "asteapta" if self.stare == "aduna" and self.faza == 0 else self.stare
		if not self.sePoate(canal):
			return ""
		self.cerut[fel] = acum
		self.pid = pid
		self._bate()
		return "asteapta"

	def subtitrareNoua(self, canal):
		if canal != self.canal:
			self.canalNou(canal)
		return self.stare != "oprit" or self.sePoate(canal)

	def necesar(self):
		"""a channel that plays behind stays behind while the speech, the translation or the dubbing is on: the requests come and go
		(the station subtitle takes the place of the speech, a silent minute, a service that rests), and each way back to live and
		behind again would stop the picture once more"""
		from Components import HdsTraducereSubtitrari as T, HdsVorbire as V
		return bool(V.initConfig().pornit.value or getattr(self.owner, "_hds_vorbire_manuala", None) == self.canal or
			(T.initConfig().pornit.value and getattr(self.owner, "subtitles_enabled", False)) or serviciulVocii())

	def sePoate(self, canal):
		if self.porniri >= PORNIRI_MAX or not canal.startswith("1:") or not sincronizat():
			return False
		if "/" in canal:		# a recording, an address
			return False
		from Components.HdsStandbyTv import tvStins
		if tvStins():
			# SBD2512A: the translation works now with the TV off while /ecran is open. Nobody looks at this picture, and that page shows the
			# channel as it comes: a text kept for the late picture would be late there
			return False
		return self._piedica() is None and not self.refuzat(canal)

	def refuzat(self, canal):
		"""True while the channel plays live. A refusal does not last: when its time is over the reason is looked at again, quietly, and
		whoever listens to the live channel is stopped only when the delay can really start"""
		r = self.refuz.get(canal)
		if r is None:
			return False
		acum = self.ceas()
		if acum < r[1]:
			return True
		if r[2] == "gol" and self._ceasDecodor() is None:
			r[1] = acum + REFUZ_GOL_S
			return True
		if r[2] == "loc":
			c = self.cautare
			if c is None or c.canal != canal or c.la < r[1]:
				self.cautare = Cautare(canal, self.loc_functie, self._imagine(), self.secunde, acum)
				return True
			if not c.gata.is_set():
				return True
			if not c.loc.cale:
				r[1] = acum + REFUZ_S
				return True
		del self.refuz[canal]
		return False

	def _piedica(self):
		s = self.owner.session
		try:
			from Screens.Standby import inStandby
		except ImportError:
			inStandby = None
		if inStandby:
			return "standby"
		if self.stare != "oprit" and not sincronizat():
			return "turned off in the settings"
		if getattr(s, "pipshown", False):
			return "picture in picture"
		if getattr(self.owner, "timeshift_enabled", False):
			return "the timeshift of the person"
		v = getattr(self.owner, "seekstate", None)
		if isinstance(v, tuple) and tuple(v[:3]) != (0, 0, 0):
			return "paused or winding"
		return None

	def sursa(self, pid):
		"""the live sound for the recogniser. It begins at the picture, not at the live end: what was said before it is not seen any more,
		and a reader that comes later (another sound track, the model of the receiver is ready) still has the seconds not seen yet"""
		return SursaCoada(self.veghe.cale, pid, self.veghe.octetul(self.ceas() - self.secunde) if self.stare == "merge" else self.octet)

	def secunda(self, pts):
		"""the second of the line for a PTS read at the live edge (None: not known)"""
		return self.veghe.linie.loc(pts) if self.veghe is not None else None

	def capat(self):
		"""the second of the line at the live end"""
		return (self.veghe.linie.capat() if self.veghe is not None else None) or 0.0

	def dinFata(self):
		"""the kernel reads the subtitles of this channel at the live end (it answers so only while it does)"""
		if self.stare == "oprit" or not nucleuDinFata():
			return False
		from enigma import iServiceInformation
		s = self._serviciu()
		info = s and s.info()
		return bool(info and info.getInfo(iServiceInformation.sHdsSubtitlesAhead) == 1)

	def subtitrare(self):
		"""the station subtitle on the screen is being translated: "post" (live, whole sentences) or "pregatit" (page by page)"""
		if not getattr(self.owner, "subtitles_enabled", False):
			return ""
		f = getattr(self.owner, "hdsFraze", None)
		return "post" if f is not None and f.sursa_fel == "post" and f.canal == self.canal and f.vii.viu else "pregatit"

	def ceasul(self):
		"""the second the picture is at now"""
		return self.ceas_imagine() if self.ceas_imagine is not None else 0.0

	def decalaj(self):
		"""seconds between the tuner and the picture"""
		c = self.veghe.linie.capat() if self.veghe is not None else None
		return None if c is None or self.ceas_imagine is None else c - self.ceas_imagine()

	# ---------------------------------------------------------- steps
	def _bate(self):
		if not self.merge_timer:
			self.merge_timer = True
			self.timer.start(PAS_MS, False)

	def _tace(self):
		if self.merge_timer:
			self.merge_timer = False
			self.timer.stop()

	def pasSigur(self):
		try:
			self.pas()
		except Exception as e:
			import traceback
			f = traceback.extract_tb(e.__traceback__)[-1]
			_jurnal("step: %s: %s at %s:%d" % (e.__class__.__name__, str(e)[:120], f[0].rsplit("/", 1)[-1], f[1]))
			self._tineMinte("error")
			self.cerut, self.pista = {}, None
			self._tace()		# first: whatever fails next, this step does not come back every 100 ms
			self._opresteSigur("error")

	def _opresteSigur(self, motiv):
		try:
			self.opreste(motiv)
		except Exception as e:
			_jurnal("%s: %s: %s" % (motiv, e.__class__.__name__, str(e)[:120]))
			try:
				self.uita()		# its service does not answer: at least the windows and the buffer go
			except Exception:
				self._zero()

	def inchide(self):
		"""its screen closes (a film player, when a channel was started over the film): the channel plays on, live, and the bar takes it.
		Without this the step went on with the closed screen until the next start of the interface (LOT2212I, .102, 22.12)."""
		self._tace()
		self._opresteSigur("its screen closed")
		from Components.HdsFraze import dezleagaCanalul
		dezleagaCanalul(self.laEveniment)

	def canalNou(self, canal):
		if self.stare != "oprit":
			self.uita()		# the service that held the buffer is gone (stop() removed its file)
		self.canal, self.de_la, self.porniri = canal, self.ceas(), 0
		if self.refuz.get(canal, ("", 0, "cadere"))[2] != "cadere":
			del self.refuz[canal]		# another visit
		self.pista = None
		self.cadru_vazut = None
		self.cerut = {}
		self.epoca += 1

	def laEveniment(self, ev):
		from enigma import iPlayableService as E
		if ev in (E.evEnd, getattr(E, "evStopped", E.evEnd)):
			self.uita()
			self.canal = None
		elif ev == getattr(E, "evHdsTimeshiftEnded", None) and self.veghe is not None:
			self.veghe.eroare = "the buffer is not written any more"		# given up at the next step, not inside the event

	def _serviciu(self):
		return self.owner.session.nav.getCurrentService()

	def _timeshift(self):
		s = self._serviciu()
		return s and s.timeshift()

	def _ceasDecodor(self):
		"""the PTS (31 bits) the decoder is at: the sound, else the picture; None when it gives none"""
		from enigma import iServiceInformation
		s = self._serviciu()
		info = s and s.info()
		if not info:
			return None
		for cod in (41, 40):
			v = info.getInfo(iServiceInformation.sUser + cod)
			if isinstance(v, int) and v > 0:
				return v
		return None

	def _imagine(self):
		from enigma import iServiceInformation
		s = self._serviciu()
		info = s and s.info()
		h = info.getInfo(iServiceInformation.sVideoHeight) if info else 0
		return "4k" if h > 1200 else "hd" if h > 600 or h <= 0 else "sd"

	def pas(self):
		acum = self.ceas()
		if self.stare == "oprit" and (self.canal in self.refuz or self.porniri >= PORNIRI_MAX):
			# plays live until the next zap: a subtitle still chosen asked again at every step (LOT2212I: 10 lines a second in the log)
			self.cerut, self.pista = {}, None
			self._tace()
			return
		viu = [f for f, la in self.cerut.items() if acum - la <= CERERE_VIE_S]
		if self.pista is not None:
			# a subtitle may be silent for minutes: it counts as long as it is on, not page by page
			if self.pista == getattr(self.owner, "selected_subtitle", None) and self.subtitrare():
				viu.append(self.subtitrare())
			else:
				self.pista = None
		ref = self.owner.session.nav.getCurrentlyPlayingServiceReference()
		if self.canal is None or ref is None or ref.toString() != self.canal:
			self.uita()
			self._tace()
			return
		if self.stare != "oprit" and not viu and self.necesar():
			viu = ["ramane"]
		if not viu:
			if self.stare != "oprit":
				self.opreste("the translation and the dubbing are off")
			self._tace()
			return
		if self.stare == "oprit":
			self._incearca(acum, viu)
			return
		p = self._piedica()
		if p is not None:
			self.opreste(p)
			return
		ts = self._timeshift()
		if ts is None:
			# A channel the receiver does not know (not in its list of channels, or there with another type) has no PIDs kept from
			# the zap: on the buffer the service is without video, so without timeshift(), until the tables of the file are read, about
			# a second (LOT2212I, DW English HD put as 1:0:19 on ZGEMMA H8.2H SE, 22.12). The steps that wait do not need it.
			if self.fara_ts is None:
				self.fara_ts = acum
			if self.stare != "aduna" or self.faza == 0:
				if acum - self.fara_ts > FARA_TABELE_S:
					self.opreste("the service lost its timeshift")
				return
		elif self.fara_ts is not None:
			self.fara_ts = None
			if self.stare == "aduna" and self.faza == 1 and not self._pauza(True):
				return		# without PIDs the service did not stop by itself at the switch (switchToTimeshift had no decoder to pause)
		if self.stare == "aduna":
			self._aduna(acum, ts)
		else:
			self._merge(acum, ts)

	def _incearca(self, acum, viu):
		if acum - self.de_la < STAT_PE_CANAL_S:
			return
		if self._ceasDecodor() is None:
			if acum - self.de_la > FARA_IMAGINE_S:
				self._refuza("nothing plays", "gol")
			return
		ts = self._timeshift()
		if ts is None:
			self._refuza("no timeshift on this service")
			return
		if ts.isTimeshiftEnabled():
			self._refuza("the timeshift is already used")
			return
		self.secunde = secundeNecesare(viu, serviciulVocii())
		c = self.cautare
		if c is None or c.canal != self.canal or c.gata.is_set() and acum - c.la > 10:
			self.cautare = Cautare(self.canal, self.loc_functie, self._imagine(), self.secunde, acum)
			return
		if not c.gata.is_set():
			return
		self.cautare = None
		if not c.loc.cale:
			self._refuza(c.loc.motiv or "no place", "loc")
			return
		self._porneste(ts, c.loc, acum)

	def _tineMinte(self, motiv, fel="cadere"):
		self.refuz[self.canal] = [motiv, self.ceas() + {"loc": REFUZ_S, "gol": REFUZ_GOL_S}.get(fel, REFUZ_CADERE_S), fel]

	def _cade(self, motiv, ultima=False):
		"""the picture was stopped for nothing: tried once more on this visit (what was in the way is often gone by then: Das Erste HD on
		Viper 4K V20, 22.12), then live"""
		if ultima or self.porniri >= PORNIRI_MAX:
			self._tineMinte(motiv)
		self.opreste(motiv)

	def _refuza(self, motiv, fel="cadere"):
		self.motiv = motiv
		self._tineMinte(motiv, fel)
		self.cerut = {}
		_jurnal("%s plays without delay: %s" % (self.canal, motiv))

	def _porneste(self, ts, loc, acum):
		from Components.config import config
		spuneOData()
		if loc.fel == "memorie":
			goleste(loc.cale)
		vechi = set(os.listdir(loc.cale))
		loc_om = config.usage.timeshift_path.value
		self.porniri += 1
		try:
			# the service reads its folder from the setting at the start; the choice of the person is put back at once
			config.usage.timeshift_path.value = loc.cale
			rezultat = ts.startTimeshift()
		finally:
			config.usage.timeshift_path.value = loc_om
		nou = [n for n in os.listdir(loc.cale) if n not in vechi and n.startswith("timeshift.")]
		if rezultat or not nou:
			if not rezultat:
				ts.stopTimeshift()
			self._refuza("timeshift did not start (%s)" % rezultat)
			return
		self.loc = loc
		self.secunde = loc.secunde or self.secunde
		self.motiv = ""
		if not self.pid or not 0 < self.pid < 0x1FFF:
			from Components import HdsRadioDate
			self.pid = HdsRadioDate.pid_audio(self._serviciu())		# asked for a subtitle: the clock still comes from the sound
		self.veghe = self.veghe_clasa(os.path.join(loc.cale, nou[0]), self.pid)
		self.veghe.fir.start()
		self.ceas_imagine = Ceas(self.veghe.linie, self._ceasDecodor, self.ceas)
		self.stare = "aduna"
		self.inceput, self.asteapta_pana = acum, acum + self.secunde
		self.epoca += 1
		self.faza = 0
		self._arata()
		_jurnal("%s: buffer in %s, the picture waits %.0f s" % (self.canal, loc.fel, self.secunde))

	def _pauza(self, da):
		"""through the service, not through the seek state of the InfoBar"""
		s = self._serviciu()
		p = s and s.pause()
		if p is None:
			self._cade("no pause", True)
			return False
		p.pause() if da else p.unpause()
		return True

	def _aduna(self, acum, ts):
		"""The channel goes over to its buffer at once and waits there, paused, under a still picture of it: the decoder of the buffer
		is black until it plays. The other ways were tried on ZGEMMA H8.2H SE (21.12): the live picture stopped and the buffer
		only at the end needs a jump back that leaves the HiSilicon decoder standing, and so does playing one second behind the
		live end."""
		self._arata()
		if self.faza == 0:
			f, stat = self.fereastra, acum - self.inceput
			curat = self.veghe.cap is not None or stat >= POZA_S / 2		# no clock of the sound: as it is
			if f is not None and curat and not self.poza_ceruta:
				self.poza_ceruta = True
				f.cerePoza(self.veghe.cale, max(0, self.veghe.cap or 0))		# after its head: else a picture of the channel before
			gata = f.gataPoza() if f is not None and curat else None if f is not None else False
			if stat < POZA_S and (gata is None or not curat or (self.veghe.linie.capat() or 0.0) < INCEPUT_S):
				return
			self.octet = self.veghe.octetul(acum - INAINTE_DE_CAPAT_S - 0.5)
			# the clock of the picture stands just before its first second: nothing is shown or read while it waits
			self.ceas_imagine.pune((self.veghe.linie.capat() or 0.0) - INAINTE_DE_CAPAT_S - 0.6, sta=True)
			_jurnal("%s: over to the buffer %.1f s after its start, still picture %s" % (self.canal, acum - self.inceput, gata))
			ts.activateTimeshift()		# it stops by itself, one second before the live end
			self.faza = 1
			self.asteapta_pana = acum + max(1.0, self.secunde - INAINTE_DE_CAPAT_S)		# counted from here: the delay asked for, not 3 s less
		elif self.faza == 1:
			if self.fereastra is not None:
				self.fereastra.gataPoza()		# a still that comes late is shown too
			if acum >= self.asteapta_pana and self._pauza(False):
				self.faza, self.trecut_la, self.miscari = 2, acum, []
		else:
			brut = self._ceasDecodor()
			t = None if brut is None else self.secunda(brut)
			if t is not None and brut not in self.miscari:
				self.miscari.append(brut)
			if len(self.miscari) >= 3:
				self.stare, self.pornit_la = "merge", acum
				self.ceas_imagine.pune(t)
				self.ceas_imagine.miscat = acum
				self._ascunde()
				_jurnal("%s: plays from its second %.1f, %.1f s after the start, %.1f s behind" % (self.canal, t, acum - self.trecut_la,
					self.decalaj() or 0.0))
			elif acum - self.trecut_la > CEAS_OPRIT_S:
				self._cade("the buffer does not play")

	def _merge(self, acum, ts):
		self.ceas_imagine()
		if not ts.isTimeshiftActive():
			self.opreste("the end of the buffer was reached")
			return
		if acum - max(self.pornit_la, self.ceas_imagine.miscat) > CEAS_OPRIT_S:
			self._cade("the picture did not move")
			return
		v = self.veghe
		if v.eroare:
			self._cade(v.eroare, True)
			return
		v.pana = acum - self.secunde - REZERVA_TAIERE_S
		if v.fara_gauri and v.marime > FARA_TAIERE_MAX:
			self.porniri -= 1
			self.opreste("the buffer is full")
			return
		if self.loc.fel == "memorie" and acum >= getattr(self, "memorie_la", 0.0):
			self.memorie_la = acum + 5.0
			liber = memorieLibera()
			if 0 < liber < LIBER_MINIM:
				self._tineMinte("memory", "loc")
				self.opreste("only %d MB of memory left" % (liber >> 20))
				return
		if acum >= getattr(self, "spus_la", 0.0):
			self.spus_la = acum + 60.0
			_jurnal("%s: the picture is %.1f s behind, buffer %d MB (%d MB trimmed), %d clock jumps" % (self.canal,
				self.decalaj() or 0.0, (v.marime - v.taiat + INCEPUT_PASTRAT) >> 20, (v.taiat - INCEPUT_PASTRAT) >> 20, v.linie.salturi))

	def opreste(self, motiv=""):
		"""back to live on the same channel"""
		if self.stare == "oprit":
			return
		_jurnal("%s: back to live (%s)" % (self.canal, motiv))
		self.motiv = motiv
		self.de_la = self.ceas()		# live again from here: the next try waits for its picture too
		ts = self._timeshift()
		pe_tampon = self.faza > 0
		self.uita(ts)
		if ts is None and pe_tampon:
			# it plays from the buffer and cannot be told to leave it: started again, as the person would do with a zap
			nav = self.owner.session.nav
			ref = nav.getCurrentlyPlayingServiceReference()
			if ref is not None and ref.toString() == self.canal:
				self._tineMinte(motiv)		# the restart begins another visit: not once more from there
				nav.playService(ref, checkParentalControl=False, forceRestart=True)

	def uita(self, ts=None):
		self._ascunde()
		if self.stare == "oprit":
			return
		if ts is not None:
			ts.stopTimeshift()
		if self.veghe is not None:
			self.veghe.opreste()
		self._zero()
		self.epoca += 1

	def preda(self):
		"""PAUSE or the timeshift key of the person. True: the buffer became theirs (it is on the disk, it grows from now
		on); False: it was given up (memory), their own timeshift can start after the live picture is back"""
		if self.stare == "oprit":
			return None
		if self.stare == "merge" and self.loc.fel == "disc":
			_jurnal("%s: the buffer goes to the timeshift of the person" % self.canal)
			self._ascunde()
			self.veghe.pastreaza = True
			self.veghe.opreste()
			self._zero()
			self.epoca += 1
			return True
		self.opreste("the person pressed PAUSE")
		return False

	# ---------------------------------------------------------- the window
	def _arata(self):
		if self.fereastra is None and self.fereastra_clasa is not None:
			self.fereastra = self.fereastra_clasa(self.owner)
		if self.fereastra is not None:
			self.fereastra.arata(max(0.0, self.asteapta_pana - self.ceas()), max(self.secunde, self.asteapta_pana - self.inceput))

	def _ascunde(self):
		if self.fereastra is not None:
			self.fereastra.ascunde()
			self.fereastra.ascundePoza()


# ------------------------------------------------------------------ for the others

def serviciulVocii():
	"""the voice service of the dubbing, "" while it is off"""
	import sys
	D = sys.modules.get("Components.HdsDublaj")
	try:
		if D is None or not D.activ():
			return ""
		# "Automatic": the voice taken where the lines are known ahead
		return (D.valoriVoce(True) if hasattr(D, "valoriVoce") else D.valori())["motor"]
	except Exception:
		return ""


def secundeNecesare(feluri, voce=""):
	s = max(STIUT_S.get(f, STIUT_S["vorbire"]) for f in feluri) + TRADUCERE_S
	if voce and any(f != "pregatit" for f in feluri):
		return CU_VOCE_S
	if voce:
		s += VOCE_S.get(voce, VOCE_ALTA_S)
	return max(INTARZIERE_MIN_S, min(INTARZIERE_MAX_S, s))


def _setarea():
	from Components import HdsTraducereSubtitrari as T
	return T.initConfig()


def sincronizat():
	"""the setting: synchronised (recommended) or without delay"""
	try:
		return _setarea().sincron.value == "da"
	except (AttributeError, KeyError, ImportError):
		return False


def puneSincron(valoare):
	"""the choice of the person (TV or web); from then on the window that explains it is not shown any more"""
	s = _setarea()
	if valoare not in [v for v, _nume in s.sincron.choices.choices]:
		return False
	if s.sincron.value != valoare or not s.sincron_spus.value:
		s.sincron.value, s.sincron_spus.value = valoare, True		# two rows: the choice, and that it was made
		s.sincron.save()
		s.sincron_spus.save()
		from Components.config import configfile
		getattr(configfile, "saveInBackground", configfile.save)()
	return True


def textExplicatie(loc=None):
	"""what the person is told once, and the help of the row; loc: what alegeLocul answered (None: not looked for)"""
	t = [_("Ca textul și vocea să iasă odată cu imaginea, receptorul are nevoie de câteva secunde ca să asculte și să traducă. Cât timp traducerea sau dublajul sunt pornite, canalele care trebuie traduse pornesc cu o întârziere de până la 20 de secunde."),
		_("Canalele în limba ta și cele cu subtitrare în limba ta pornesc imediat.")]
	if loc is None or (loc.cale and loc.fel == "disc"):
		t.append(_("E nevoie de un stick USB sau de un disc legat la receptor."))
	elif not loc.cale:
		t.append(textFaraLoc(loc.motiv))
	return "\n\n".join(t)


def textFaraLoc(motiv):
	if motiv == "incet":
		return _("Stickul sau discul scrie prea încet pentru canalele acestea. Până pui altul, textul și vocea vin cu câteva secunde în urma imaginii.")
	if motiv == "plin":
		return _("Pe stick sau pe disc e nevoie de cel puțin 1 GB liber. Până faci loc, textul și vocea vin cu câteva secunde în urma imaginii.")
	if motiv in ("numai_citire", "scriere"):
		return _("Pe stick sau pe disc nu se poate scrie. Până pui altul, textul și vocea vin cu câteva secunde în urma imaginii.")
	return _("Nu văd niciun stick sau disc. Până pui unul, textul și vocea vin cu câteva secunde în urma imaginii.")


_spune = {"cautare": None, "timer": None, "legat": False}


def spuneOData(*_element):
	"""the window with the two choices, once: when the translation, the speech or the dubbing is turned on (TV or web), and on
	the first channel that needs it for those who had them on already"""
	try:
		if _setarea().sincron_spus.value or _spune["cautare"] is not None:
			return
	except (AttributeError, KeyError, ImportError):
		return
	_spune["cautare"] = Cautare("", alegeLocul, "hd", CU_VOCE_S)
	from enigma import eTimer
	t = _spune["timer"] = eTimer()
	t.callback.append(_spuneGata)
	t.start(500, False)


def _spuneGata():
	c = _spune["cautare"]
	if c is None or not c.gata.is_set():
		return
	_spune["timer"].stop()
	from Screens.MessageBox import MessageBox
	from Tools import Notifications

	def ales(raspuns=None):
		_spune["cautare"] = None
		if raspuns in ("da", "nu"):
			puneSincron(raspuns)
	Notifications.AddNotificationWithIDCallback(ales, "HdsSincron", MessageBox, text=textExplicatie(c.loc), type=MessageBox.TYPE_YESNO,
		timeout=90, timeout_default="da", list=[(_("Sincronizat (recomandat)"), "da"), (_("Fără întârziere"), "nu")])


def leaga():
	"""at the start of the interface: what turns the translation on (TV or web) is followed, so the person is told once"""
	if _spune["legat"]:
		return
	_spune["legat"] = True
	from Components import HdsDublaj, HdsVorbire
	s = _setarea()

	def pornita(element):
		if element.value:
			spuneOData()

	def aleasa(_element):
		if not s.sincron_spus.value:
			s.sincron_spus.value = True
			s.sincron_spus.save()
	for e in (s.pornit, HdsVorbire.initConfig().pornit, HdsDublaj.setari().activ):
		e.addNotifier(pornita, initial_call=False)
	s.sincron.addNotifier(aleasa, initial_call=False)


def pentru(owner, face=True):
	i = getattr(owner, "hdsIntarziere", None)
	if i is None and face and owner is not None:
		from Components.HdsFraze import legaCanalul
		try:
			from Screens.HdsPregatireTraducere import Pregatire
		except ImportError:
			Pregatire = None
		i = owner.hdsIntarziere = Intarziere(owner, fereastra=Pregatire)
		legaCanalul(i.laEveniment)
		inchideri = getattr(owner, "onClose", None)
		if inchideri is not None:
			inchideri.append(i.inchide)
	return i


def nucleuDinFata():
	"""this enigma2 can read the subtitles at the live end (lib/dvb/hdscoadasubtitrari.h)"""
	try:
		from enigma import iServiceInformation
		return hasattr(iServiceInformation, "sHdsSubtitlesAhead")
	except ImportError:
		return False


def subtitrareTradusa(owner):
	"""a page of the station subtitle is on its way to the translation: the picture may wait for it too"""
	if owner is None or not nucleuDinFata():
		return
	i = pentru(owner)
	pista = getattr(owner, "selected_subtitle", None)
	if i.pista is not None and i.pista == pista:
		return
	ref = owner.session.nav.getCurrentlyPlayingServiceReference()
	canal = ref.toString() if ref else ""
	if pista and canal and i.subtitrareNoua(canal):
		i.pista = pista
		i._bate()


def inainteDeZap():
	"""Navigation, right before another service is played: the buffer stops without the live channel being opened once more just to be
	closed (ZGEMMA H8.2H SE: 1.3 s for such a zap instead of 0.14 s)"""
	try:
		from Screens.InfoBar import InfoBar
		i = getattr(InfoBar.instance, "hdsIntarziere", None)
		if i is not None and i.stare != "oprit":
			ts = i._timeshift()
			if ts is not None:
				ts.stopTimeshift(False)
	except Exception as e:
		_jurnal("before the zap: %s" % e)


def activa(owner):
	"""the channel of this InfoBar plays behind (or waits): its keys stay those of a live channel"""
	i = getattr(owner, "hdsIntarziere", None)
	return i is not None and i.stare != "oprit"
