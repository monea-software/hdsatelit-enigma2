# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Radio without sound on boards with libreader (Octagon SF8008 and family): board sync removed only where it blocks.

On these boards, sound of a tuner channel is synced to PCR (/proc/msp/sync00: SyncRef PCR). Measured on an SF8008
via the board's virtual tuner: sound frames without PTS never start (pre-sync doesn't finish: PreSyncFinish 0, AudFirstPlay
0, even though the decoder decodes them), and those whose PTS lags behind PCR by more than ~1 s are all discarded
(still AudFirstPlay 0). Radio is silent, even though all commands succeed; that's how some AAC stations on 99.1W
were, with PCR on a separate PID. AUDIO_SET_AV_SYNC 0 (SyncRef NONE) plays them all.

Sync remains on for any working station (it also keeps the board clock after the station's; without it, the
buffer slowly drops). So: at a DVB service from tuner without video, ~3 s after boot (normal pre-sync finishes
in at most 1 s), if board received sound (AudFirstCome 1), decodes it (frames increase), and hasn't started
playing it (AudFirstPlay 0) at three reads over 1.5 s, AUDIO_SET_AV_SYNC 0 is sent to /dev/dvb/adapter0/audio0,
from a separate descriptor, and a line is written to the log. AUDIO_PLAY (next zap, other track) puts
sync back on PCR, so nothing to restore; after a track or info change, the check starts again.

Reads from /proc/msp and ioctl are done on a background thread, never on the interface thread; a still-busy thread is
not duplicated. On other boards (without /dev/phi or /proc/msp/sync00) nothing is done.
"""

import os
import re
import threading
import time

from Components.HdsRadioAnaliza import _IOC, _IOC_NONE

PRIMA_CITIRE_MS = 3000       # After service boot; normal pre-sync: at most 1000 ms (PreSyncTimeoutMs).
INTRE_CITIRI_S = 0.75        # Three reads, so the blocked state is seen over 1.5 s, not just for a moment.
AUDIO_SET_AV_SYNC = _IOC(_IOC_NONE, "o", 7, 0)   # linux/dvb/audio.h
AUDIO_STOP = _IOC(_IOC_NONE, "o", 1, 0)
AUDIO_PLAY = _IOC(_IOC_NONE, "o", 2, 0)
AUDIO_SET_BYPASS_MODE = _IOC(_IOC_NONE, "o", 8, 0)   # 1 = MPEG, 8 = AAC (ADTS), as in eDVBAudio
BYPASS_MPEG = 1
BYPASS_AAC = 8
DUPA_AAC_S = 2.0             # How long it waits for AAC frames after decoder change.
RADACINA = ""                # PC tests provide a folder with proc/msp and dev.


def _cale(c):
	return RADACINA + c


def esteLibreader():
	"""Board from libreader family: hi_dvb has /dev/phi, and sync is seen in /proc/msp/sync00."""
	return os.path.exists(_cale("/dev/phi")) and os.path.exists(_cale("/proc/msp/sync00"))


def _citeste(cale):
	try:
		with open(_cale(cale), "rb") as f:
			return f.read(65536).decode("latin-1")
	except (IOError, OSError):
		return ""


def _camp(text, nume):
	m = re.search(r"(?:^|\|)\s*" + re.escape(nume) + r"\s*:\s*(-?\d+)", text, re.M)
	return int(m.group(1)) if m else None


def stare():
	"""(AudFirstCome, AudFirstPlay, decoded frames) from /proc/msp/sync00 and adec00; None for what is missing."""
	s = _citeste("/proc/msp/sync00")
	a = _citeste("/proc/msp/adec00")
	m = re.search(r"FrameNum\(Total/Error\)\s*:\s*(\d+)", a)
	return _camp(s, "AudFirstCome"), _camp(s, "AudFirstPlay"), int(m.group(1)) if m else None


def decodor():
	"""(board decoder name, decoded frames, attempted frame requests) from /proc/msp/adec00."""
	a = _citeste("/proc/msp/adec00")
	n = re.search(r"DecoderName\s*:\s*(.*)", a)
	f = re.search(r"FrameNum\(Total/Error\)\s*:\s*(\d+)", a)
	r = re.search(r"SendStream\(Try/OK\)\s*:\s*\d+/(\d+)", a)
	return (n.group(1).strip() if n else "", int(f.group(1)) if f else None, int(r.group(1)) if r else None)


def mp3FaraCadre(*dec):
	"""True when board started MP3 decoder (track signaled MPEG in PMT), stream enters (SendStream increases), but no
	frame exits, at all reads. This is how a station sending AAC (ADTS) signaled as MPEG looks (WRVO-KuHUB, 99.1W)."""
	if len(dec) < 2:
		return False
	for d in dec:
		if "mp3" not in d[0].lower() or d[1] != 0 or d[2] is None:
			return False
	return dec[-1][2] > dec[0][2]


def schimbaDecodorul(bypass):
	"""STOP, AUDIO_SET_BYPASS_MODE, PLAY on board sound decoder, from a separate descriptor. -> None or error."""
	import fcntl
	try:
		fd = os.open(_cale("/dev/dvb/adapter0/audio0"), os.O_RDWR | os.O_NONBLOCK)
	except OSError as e:
		return str(e)
	try:
		fcntl.ioctl(fd, AUDIO_STOP)
		fcntl.ioctl(fd, AUDIO_SET_BYPASS_MODE, bypass)
		fcntl.ioctl(fd, AUDIO_PLAY)
		return None
	except (IOError, OSError) as e:
		return str(e)
	finally:
		os.close(fd)


def blocat(*stari):
	"""True when board received and decodes sound (frames increase from one read to another), but hasn't started it, at
	all reads (at least two)."""
	if len(stari) < 2:
		return False
	for s in stari:
		if s[0] != 1 or s[1] != 0 or s[2] is None:
			return False
	return all(b[2] > a[2] for a, b in zip(stari, stari[1:]))


def opresteSincronul():
	"""AUDIO_SET_AV_SYNC 0 on board sound decoder, from a separate descriptor. -> None or error text."""
	import fcntl
	try:
		fd = os.open(_cale("/dev/dvb/adapter0/audio0"), os.O_RDWR | os.O_NONBLOCK)
	except OSError as e:
		return str(e)
	try:
		fcntl.ioctl(fd, AUDIO_SET_AV_SYNC, 0)
		return None
	except (IOError, OSError) as e:
		return str(e)
	finally:
		os.close(fd)


class SincronRadio:
	def __init__(self):
		self.ceas = None
		self.generatie = 0
		self.fir = None
		self.nav = None

	def _radioDinTuner(self):
		from enigma import eServiceReference, iServiceInformation
		nav = self.nav
		if nav is None:
			return False
		ref = nav.getCurrentlyPlayingServiceReference()
		if ref is None or ref.type != eServiceReference.idDVB or ref.getPath():
			return False
		service = nav.getCurrentService()
		if service is None or service.seek() is not None:     # Recording or timeshift: playback, different sync.
			return False
		info = service.info()
		return info is not None and info.getInfo(iServiceInformation.sVideoPID) == -1

	def incepe(self, nav):
		"""At service boot, new info, and other track: check from the beginning."""
		self.generatie += 1
		self.nav = nav
		if self.ceas is None:
			from enigma import eTimer
			self.ceas = eTimer()
			self.ceas.callback.append(self._laCeas)
		self.ceas.start(PRIMA_CITIRE_MS, True)

	def opreste(self):
		self.generatie += 1
		if self.ceas is not None:
			self.ceas.stop()

	def _laCeas(self):
		try:
			if not self._radioDinTuner():
				return
		except Exception as e:
			print("[HdsSincronRadio] verificarea serviciului: %s" % e)
			return
		if self.fir is not None and self.fir.is_alive():
			# Old read may wait for the driver. Last request is not lost on a zap in the meantime.
			self.ceas.start(100, True)
			return
		gen = self.generatie
		self.fir = threading.Thread(target=self._verificaPePlaca, args=(gen,), name="HdsSincronRadio")
		self.fir.daemon = True
		self.fir.start()

	def _aacInLocDeMp3(self, gen):
		"""Station signaled MPEG sending AAC: MP3 decoder outputs no frames. AAC is tried; if it doesn't decode
		either, MP3 is restored. -> True when switched to AAC and working."""
		dec = [decodor()]
		for _ in range(2):
			time.sleep(INTRE_CITIRI_S)
			if gen != self.generatie:
				return False
			dec.append(decodor())
		if gen != self.generatie or not mp3FaraCadre(*dec):
			return False
		eroare = schimbaDecodorul(BYPASS_AAC)
		if eroare:
			print("[HdsSincronRadio] decodorul MP3 nu scoate cadre (flux %s -> %s); trecerea pe AAC refuzata: %s" % (dec[0][2], dec[-1][2], eroare))
			return False
		time.sleep(DUPA_AAC_S)
		d = decodor()
		if gen != self.generatie:
			return False
		if "aac" in d[0].lower() and d[1]:
			print("[HdsSincronRadio] pista semnalata MPEG, dar fluxul e AAC (decodorul MP3: 0 cadre): decodata ca AAC (%s, %s cadre)" % (d[0], d[1]))
			return True
		schimbaDecodorul(BYPASS_MPEG)
		print("[HdsSincronRadio] decodorul MP3 nu scoate cadre, nici AAC (%s, %s cadre): pus MPEG la loc" % (d[0], d[1]))
		return False

	def _verificaPePlaca(self, gen):
		"""Including stat on /dev and /proc remains on worker, before reads and ioctl."""
		try:
			if gen != self.generatie or not esteLibreader() or gen != self.generatie:
				return
			self._verifica(gen)
		except Exception as e:
			print("[HdsSincronRadio] %s" % e)

	def _verifica(self, gen):
		try:
			self._aacInLocDeMp3(gen)
			if gen != self.generatie:
				return
			stari = [stare()]
			for _ in range(2):
				time.sleep(INTRE_CITIRI_S)
				if gen != self.generatie:
					return
				stari.append(stare())
			s1, s2 = stari[0], stari[-1]
			if gen != self.generatie or not blocat(*stari):
				return
			eroare = opresteSincronul()
			if eroare:
				print("[HdsSincronRadio] sunetul radioului nu porneste cu sincronul pe PCR (cadre %s -> %s), AUDIO_SET_AV_SYNC 0 refuzat: %s"
					% (s1[2], s2[2], eroare))
			else:
				print("[HdsSincronRadio] sunetul radioului nu pornea cu sincronul pe PCR (cadre %s -> %s, AudFirstPlay 0): redat pe ceasul placii (AUDIO_SET_AV_SYNC 0)"
					% (s1[2], s2[2]))
		except Exception as e:
			print("[HdsSincronRadio] %s" % e)


_INSTANTA = SincronRadio()


def incepe(nav):
	try:
		_INSTANTA.incepe(nav)
	except Exception as e:
		print("[HdsSincronRadio] %s" % e)


def opreste():
	try:
		_INSTANTA.opreste()
	except Exception as e:
		print("[HdsSincronRadio] %s" % e)
