# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIptvRedare: what happens with the internet channel started now. It tells the loading window (Screens/HdsIptvIncarcare.py) what to show,
# from player events and relay metrics (Components/HdsIptvAdrese.stareFlux), and notes channels that didn't start in their small file
# (HdsIptvSurse.noteazaNefunctional): the list shows them with a sign, without touching the bouquets.
#
# FIRST IMAGE: the window closes when the decoder's PTS (VIDEO_GET_PTS on a video0 descriptor opened read-only) moves. Some
# drivers refuse the ioctl on such a descriptor (ZGEMMA H8.2H Plus, hi3716mv430: EPERM every time, as long as dvbvideosink
# holds the decoder); then the window would stay "Starting playback..." 30 s even over channels that had an image after 3 s.
# Only when the ioctl is refused (PTS_REFUZAT), the image is judged by what the player says: known image size and playback
# position increased by AVANS_FARA_PTS. Where PTS is readable (Vu+, Viper, SF8008...) nothing changes.
#
# The top part does not require enigma2: decisions (Status) are tested on PC.

import time

from Components import HdsIptvAdrese as A
from Components import HdsIptvSurse as I
from Components.HdsIptvSurse import N_

PAS_MS = 400
PROBA_DASH_S = 5
PRAG_ESEC_S = 30.0       # No image after this long from start: channel is not working (servicemp3 also stops at 30s).
PAS_PORNIT_MS = 1000
# IPF1 (0.7.9): evBuffering (GST_MESSAGE_BUFFERING from servicemp3) comes to IPTV 25-186 times per second (measured on ZGEMMA H8.2H Plus
# with a counter in Navigation.dispatchEvent, |RX| Cute Baby Animals, 4 Mb/s), and laTampon called at every _step (service, player
# position, decoder, subtitles), ~20 ms on that processor: the main thread stayed 0,9-1 s of every second in listeners, so keys,
# web page and watchdog beat waited 4-120 s (watchdog restarted the interface after 125 s without a beat). _step is called anyway
# by the clock (PAS_MS until the first image, PAS_PORNIT_MS after); laTampon only remembers the buffer load (window bar), at most
# once at CITIRE_TAMPON_S, and a skipped one is read by the clock at the next _step.
CITIRE_TAMPON_S = 0.5  # Eduard 23.11.2026: 2 per second (IPF1 had set 5).
SUBALIMENTARE_S = 15.0
INTERVAL_PROBE_MAX_S = 2.5
PRAG_OPRIT_S = 3.0       # Image is frozen (or, while position is unknown, the relay receives nothing): window is shown again.
PTS_REFUZAT = -1         # _ptsVideo: driver refuses VIDEO_GET_PTS on the read descriptor (None = not yet known).
AVANS_FARA_PTS = 45000   # 0,5 s (90 kHz clock): how much the playback position must increase, with the known image size, when PTS_REFUZAT
# errnos with which a driver says it does not provide PTS at all on a descriptor opened only for reading (measured: EPERM on ZGEMMA H8). EINVAL
# and EBUSY do not: they can be "not now", before the decoder starts, and on other boards the behavior remains the previous one
_ERRNO_REFUZ = ("EPERM", "EACCES", "ENOTTY", "EOPNOTSUPP", "ENOSYS")

T_CONECTARE = N_("Se conectează la server...")
T_INCARCARE = N_("Se încarcă canalul...")
T_PORNIRE = N_("Pornește redarea...")
T_REINCARCARE = N_("Se reîncarcă...")
# 4K channels on receivers that play at most 1080p (Components/HdsIptvFullHd.py, relay: HdsIptvAdrese.inlocuireFullHd).
T_FULL_HD_PERECHE = N_("Receptorul tău redă cel mult Full HD (1080p), așa că pornește același canal fără 4K: %s.")
# No pair measured under 4K: only what is known for sure (an unmeasured pair can also be 4K).
T_FULL_HD_4K = N_("Canalul acesta e 4K, iar receptorul tău redă cel mult Full HD (1080p).")
MESAJ_FULL_HD_S = 8
REPETARE_MESAJ_4K_S = 120  # Same 4K channel started again in a row (reconnection): the row about it does not repeat more often; another channel clears the mark.

_fereastra_esec_notat = False
_executor_disc = None
_executor_video = None
_video_in_curs = None
_mesaj_4k = (None, 0.0)   # (channel 4K and what it was told, when): REPETARE_MESAJ_4K_S
_fond_4k = None           # Black window under 4K message (IPF1).


def _fondNegru(session, arata):
	"""IPF1 (0.7.9): under the message "This channel is 4K..." the frozen frame of the previous channel remained (Last image), as if it were
	still running. Now black screen under the message (background from Screens/HdsEcranNegru, non-modal, under bars and windows, without keys),
	until evEnd arrives or any other service starts (Link.laEnd, also called from laStart)."""
	global _fond_4k
	try:
		if arata:
			if _fond_4k is None:
				from Screens.HdsEcranNegru import HdsEcranNegruFond
				_fond_4k = session.instantiateDialog(HdsEcranNegruFond)
			_fond_4k.show()
		elif _fond_4k is not None:
			_fond_4k.hide()
	except Exception as e:
		print("[HdsIptvRedare] fondul negru: %s" % type(e).__name__)


def _inFundal(functie, *args):
	"""Video reads do not wait for disk logging; no enigma2 objects."""
	global _executor_disc, _executor_video, _video_in_curs
	from concurrent.futures import ThreadPoolExecutor
	if functie is _citesteVideo:
		if _video_in_curs is not None and not _video_in_curs.done():
			# We do not accumulate requests at every zap behind a blocked driver.
			raise RuntimeError("video busy")
		if _executor_video is None:
			_executor_video = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hds-iptv-video")
		_video_in_curs = _executor_video.submit(functie, *args)
		return _video_in_curs
	if _executor_disc is None:
		_executor_disc = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hds-iptv-redare")
	return _executor_disc.submit(functie, *args)


def _citesteVideo(tip, video, marime):
	from Components.HdsIptvReconectare import redaServiceApp
	if video < 0 and marime and redaServiceApp(tip):
		video = 1
	pts = _ptsVideo()
	if video > 0 and pts in (None, PTS_REFUZAT, 0):
		pts = _ptsFereastra() or pts
	return pts, video


def _pornireInCurs(infobar):
	"""Components/HdsIptvReconectare scheduled the restart of the channel that has not yet provided an image (IPT8)."""
	try:
		from Components import HdsIptvReconectare as R
		return R.pornireInCurs(infobar)
	except Exception:
		return False


def _notaPornit(canal, durata):
	try:
		I.stergeNefunctional(*canal)
		if not _eArhiva(canal[1]):
			I.notaPornire(canal[0], canal[1], durata)
		s = I.sursa(canal[0])
		if s and s.get("eroare"):
			I.actualizeazaSursa(canal[0], eroare="")
	except Exception as e:
		print("[HdsIptvRedare] notarea pornirii: %s" % type(e).__name__)


def _notaEsuat(canal, codec):
	try:
		I.noteazaNefunctional(canal[0], canal[1], canal[2], codec)
	except Exception as e:
		print("[HdsIptvRedare] notarea esecului: %s" % type(e).__name__)


def _refuz(eroare):
	"""True when OSError says the driver does not provide PTS on a read descriptor (see _ERRNO_REFUSED)."""
	import errno
	return errno.errorcode.get(getattr(eroare, "errno", None)) in _ERRNO_REFUZ


def _ptsFereastra():
	"""HiSilicon's output window reports the displayed PTS after the source PTS."""
	import re
	try:
		with open("/proc/msp/win0100", "rb") as f:
			m = re.search(rb"SrcPTS/PTS\s*:\s*\w+\s*/\s*(0[xX][\da-fA-F]+|\d+)", f.read(32768))
		if m:
			value = int(m[1], 16 if m[1].lower().startswith(b"0x") else 10)
			if 0 < value < 0xffffffff:
				return value
	except (OSError, ValueError):
		pass
	return None


def _ptsVideo():
	"""PTS of the displayed image, via VIDEO_GET_PTS of the native decoder; None when not yet known, PTS_REFUZAT when the driver
	refuses it on a descriptor opened only for reading (ZGEMMA H8: EPERM)."""
	try:
		import array
		import fcntl
		import os
		import platform
		# MIPS has a different _IOC_READ bit than ARM and x86.
		cerere = 0x40086f39 if platform.machine().lower().startswith("mips") else 0x80086f39
		try:
			fd = os.open("/dev/dvb/adapter0/video0", os.O_RDONLY | os.O_NONBLOCK)
		except OSError as e:
			# RBX2212A: HK1 RBOX R1 (HDS_ECRAN_FB) has no DVB decoder device at all, so the loading window stayed over the picture; on
			# a receiver a missing device is a passing state and says nothing
			fara = isinstance(e, FileNotFoundError) and bool(os.environ.get("HDS_ECRAN_FB"))
			return PTS_REFUZAT if fara or _refuz(e) else None
		try:
			pts = array.array("Q", [0])
			try:
				fcntl.ioctl(fd, cerere, pts, True)
			except OSError as e:
				return PTS_REFUZAT if _refuz(e) else None
			return int(pts[0]) if pts[0] < (1 << 33) else None
		finally:
			os.close(fd)
	except (ImportError, OSError, ValueError):
		return None


def _deltaPts(nou, vechi):
	"""Shortest signed distance on the 33-bit decoder clock."""
	return (nou - vechi + (1 << 32)) % (1 << 33) - (1 << 32)


class ProgresVideo:
	"""Compare elapsed times, never the origins of the three clocks.

	The driver may report a parsed or decoded PTS instead of the displayed
	frame. Keep holds separate from regressions and require corroboration
	before using the existing live retry. Samples belong to one service.
	"""
	def __init__(self):
		from collections import deque
		self.probe = deque(maxlen=64)
		self.blocat = False
		self.lent = False
		self.raport = ""
		self.a_mers = False

	def pas(self, acum, date):
		from Components.HdsIptvReconectare import OPRIT_S
		poz, pauza = date.get("pozitie") or (None, False)
		pts = date.get("decodor")
		segment, intrare = date.get("intrare") or (None, None)
		self.blocat = False
		if not date.get("activ", True) or pauza or pts is None or not 0 < pts < (1 << 33):
			self.probe.clear()
			return False
		q = self.probe
		if q:
			t, epoca, sursa, video, _, inapoi, fix = q[-1]
			dt = acum - t
			delta = _deltaPts(pts, video)
			# A seek, a new timeline or a missing observation breaks continuity.
			if (not 0 < dt <= INTERVAL_PROBE_MAX_S or epoca != segment or abs(delta) > 5 * 90000
					or (intrare is not None and abs(intrare - sursa) > 5 * 90000)):
				q.clear()
		if not q:
			video, inapoi, fix = pts, 0, 0.0
			self.a_mers = False
		else:
			video += delta
			self.a_mers = self.a_mers or delta > 0
			inapoi += int(delta < 0)
			if not delta:
				fix += dt
		q.append((acum, segment, intrare, video, poz, inapoi, fix))
		while len(q) > 1 and acum - q[1][0] >= OPRIT_S:
			q.popleft()
		t, _, origine, baza, player, reg, stat = q[0]
		durata = acum - t
		if durata < 5:
			return False
		avans = (video - baza) / 90000.
		in_s = (intrare - origine) / 90000. if intrare is not None else None
		self.raport = "PTS %.2f s intrare=%s decodor=%.2f regresii=%d fix=%.2f" % (
			durata, "?" if in_s is None else "%.2f" % in_s, avans, inapoi - reg, fix - stat)
		avert = avans < durata * .75 and not self.lent
		self.lent = self.lent or avert
		# A burst or a single timestamp reset must not restart a healthy channel.
		if (self.a_mers and durata >= OPRIT_S and 0 <= avans < durata * .30
				and (inapoi - reg >= 2 or fix - stat >= 5)):
			recent = next(p for p in reversed(q) if acum - p[0] >= 5)
			inca_lent = video - recent[3] < (acum - recent[0]) * 45000 and delta < dt * 67500
			confirmat = (in_s >= durata * .7 if in_s is not None else
				poz is not None and player is not None and 0 <= poz - player < durata * 27000)
			self.blocat = inca_lent and confirmat
		return avert


def textViteza(biti):
	"""6.2 Mb/s or 850 kb/s, as in the rest of the image, with a comma."""
	if not biti:
		return u""
	if biti >= 1000000:
		return (u"%.1f Mb/s" % (biti / 1000000.0)).replace(u".", u",")
	return u"%d kb/s" % max(1, biti // 1000)


def textTampon(s):
	"""Buffer 3.2s; empty while speed is unknown."""
	return (_("tampon %s s") % (u"%.1f" % s).replace(u".", u",")) if s is not None else u""


def textRaspuns(ms):
	return u"%d ms" % ms if ms is not None else u""


def _eArhiva(cheie):
	"""Key of a broadcast from the provider's archive (Components/HdsIptvClient.eArhiva, 0.7.5 IPI), not of a channel."""
	try:
		from Components import HdsIptvClient as C
		return bool(getattr(C, "eArhiva", lambda c: False)(cheie))
	except Exception:
		return False


def _motiv(f):
	"""Reason in short (HdsIptvSurse.REASONS) from relay measurements: what the server said, otherwise what was seen."""
	if f.get("motiv"):
		return f["motiv"]
	if f.get("raspuns_ms") is None:
		return "server"
	if not f.get("octeti"):
		return "gol"
	return "format"           # Stream arrived, but image did not start.


def _notaSubalimentare(durata, probe, intrare, consum, procent, marime):
	# Only numeric values: neither reference, nor path, nor player exception reach
	# the log. HdsJurnal writes asynchronously to hds-zap.log.
	from Components import HdsJurnal
	text = _("Subalimentare IPTV susținută: interval %.1f s, %d probe; intrare medie %d B/s, consum mediu %d B/s, tampon %d%% (%d B), conform playerului. Verifică stabilitatea conexiunii și oprește temporar alte descărcări; măsurarea nu stabilește viteza abonamentului sau cauza serverului.") % (durata, probe, intrare, consum, procent, marime)
	text += " " + _("Tamponul rămâne la setarea curentă: contractul playerului nu permite ajustarea automată cu păstrarea opțiunilor explicite.")
	HdsJurnal.avert("zap", "iptv-lent", text)


class Subalimentare(object):
	"""Player statistics, not global traffic or relay memory speed.

	Native getBufferCharge: percentage, input B/s, output B/s, ms, size B. Five
	zeros from a player without measurements are not an empty buffer.
	Constant memory; only evBuffering read after IPF1 thinning provides evidence.
	"""
	def __init__(self):
		self.reseteaza()

	def reseteaza(self):
		self.spus = False
		self._intrerupe()

	def _intrerupe(self):
		self.inceput = self.ultima = None
		self.probe = 0
		self.intrare = self.consum = 0.0
		self.intrare_veche = self.consum_vechi = 0

	def proba(self, acum, valori, flux, activ):
		if self.spus:
			return None
		if (not activ or not flux or not flux.get("trimis") or flux.get("raspuns_ms") is None
				or flux.get("motiv") or flux.get("eroare_sursa")):
			self._intrerupe()
			return None
		if (not isinstance(valori, (tuple, list)) or len(valori) != 5
				or any(type(v) is not int for v in valori)):
			self._intrerupe()
			return None
		procent, intrare, consum, ramas, marime = valori
		if not (0 <= procent <= 10 and 0 <= intrare < consum * 0.8 and marime > 0):
			self._intrerupe()
			return None
		if self.ultima is not None:
			dt = acum - self.ultima
			if dt < CITIRE_TAMPON_S:
				return None
			if dt > INTERVAL_PROBE_MAX_S:
				self._intrerupe()
		if self.inceput is None:
			self.inceput = acum
		else:
			# Time integration, without sample list and without counting the
			# last value as if it covered the entire interval.
			dt = acum - self.ultima
			self.intrare += (self.intrare_veche + intrare) * 0.5 * dt
			self.consum += (self.consum_vechi + consum) * 0.5 * dt
		self.ultima = acum
		self.intrare_veche, self.consum_vechi = intrare, consum
		self.probe += 1
		durata = acum - self.inceput
		if durata < SUBALIMENTARE_S:
			return None
		self.spus = True
		return durata, self.probe, int(self.intrare / durata), int(self.consum / durata), procent, marime


class Stare(object):
	"""Decisions, without anything from enigma2. `ceas` and `flux` are provided for testing."""

	def __init__(self, ceas=None, flux=None):
		self.ceas = ceas or time.monotonic
		self.flux = flux or A.stareFlux
		self.sid = self.cheie = None
		self.inceput = 0.0
		self.pornit = False
		self.ultim_flux = 0.0
		self.octeti = 0
		self.esuat = False
		self.tampon_procent = None
		self.pozitie = None
		self.ultima_pozitie = 0.0
		self.full_hd_spus = False

	def laStart(self, cale):
		"""A new service. -> True if it is a user's internet channel."""
		self.sid, self.cheie = I.desparteCale(cale)
		self.inceput = self.ultim_flux = self.ceas()
		self.pornit = self.esuat = False
		self.octeti = 0
		self.tampon_procent = None
		self.pozitie = None
		self.ultima_pozitie = self.inceput
		self.full_hd_spus = False
		return self.sid is not None

	def urmarit(self):
		return self.sid is not None

	def fullHd(self):
		"""What the relay did with a 4K channel on a Full HD receiver (HdsIptvAdrese.inlocuireFullHd), once per start:
		("pair", name of brought channel) or ("4k", "") or None."""
		if self.sid is None or self.full_hd_spus:
			return None
		f = self.flux(self.sid, self.cheie) or {}
		fel = f.get("full_hd")
		if fel not in ("pereche", "4k"):
			return None
		self.full_hd_spus = True
		return fel, f.get("nume_full_hd") or ""

	def laEnd(self):
		self.sid = self.cheie = None

	def laPornit(self):
		"""Image started. -> channel (sid, key) once, so the mark is cleared."""
		if self.sid is None or self.pornit or self.esuat:
			return None
		self.pornit = True
		self.ultim_flux = self.ultima_pozitie = self.ceas()
		return self.sid, self.cheie

	def laEsec(self):
		"""Player said it cannot. -> channel, once, only if it never started."""
		if self.sid is None or self.pornit or self.esuat:
			return None
		self.esuat = True
		return self._deNotat()

	def _deNotat(self):
		"""(sid, key, reason), because it didn't start; None when the source is at fault (internet, account, server): we don't mark thousands of channels."""
		f = self.flux(self.sid, self.cheie) or {}
		if f.get("eroare_sursa") or (f.get("ts_lent") and not f.get("motiv")):
			return None
		return self.sid, self.cheie, _motiv(f)

	def durata(self):
		"""Seconds from service startup until now (at laPornit: how long the startup took)."""
		return self.ceas() - self.inceput

	def laTampon(self, procent):
		"""Only for the window bar: a stream arriving exactly at its rhythm keeps the player buffer low, and the image runs."""
		self.tampon_procent = procent

	def laPozitie(self, pozitie, pauza=False):
		"""Where the image reached (None when unknown). In pause the user stopped it: not counted."""
		acum = self.ceas()
		if pauza or pozitie != self.pozitie:
			self.pozitie = pozitie
			self.ultima_pozitie = acum

	def pas(self):
		"""(text or None when window should not be visible, percentage or None, small row, failed channel or None)."""
		if self.sid is None or self.esuat:
			return None, None, u"", None
		acum = self.ceas()
		f = self.flux(self.sid, self.cheie) or {}
		octeti = f.get("octeti") or 0
		if octeti > self.octeti:
			self.octeti = octeti
			self.ultim_flux = acum
		mic = textViteza(f.get("viteza"))
		if self.pornit:
			if self.pozitie is not None:
				oprit = acum - self.ultima_pozitie >= PRAG_OPRIT_S
			else:
				oprit = octeti and not f.get("hls") and acum - self.ultim_flux >= PRAG_OPRIT_S
			if oprit:
				procent = self.tampon_procent if self.tampon_procent is not None and self.tampon_procent < 100 else None
				return T_REINCARCARE, procent, mic, None
			return None, None, u"", None
		if acum - self.inceput >= PRAG_ESEC_S:
			self.esuat = True
			return None, None, u"", self._deNotat()
		if f.get("raspuns_ms") is None:
			return T_CONECTARE, None, mic, None
		if not f.get("trimis"):
			return T_INCARCARE, f.get("preumplere"), mic, None
		return T_PORNIRE, None, mic, None


# ------------------------------------------------------------------ on receiver

def online(cale):
	return isinstance(cale, str) and cale.lower().replace("%3a", ":").startswith((
		"http://", "https://", "rtsp://", "rtmp://", "rtmps://", "udp://", "rtp://",
		"streamlink://", "yt-dlp://", "ytdlp://", "/tmp/hds-online-tv/", "/tmp/hds-youtube/"))


class Legatura(object):
	"""Window and events, on the channel bar (Screens/InfoBarGenerics.py). Without sources it does nothing: a path test at evStart."""

	_dash = None

	def __init__(self, infobar):
		self.infobar = infobar
		self.session = infobar.session
		self.stare = Stare()
		self.ecran = None
		self.ceas = None
		self.urmaritor = None
		self.fereastra_esuata = False
		self.inchis = False
		self.direct = self.extragere = self.bara_blocata = False
		# EXL6: window closed by user with EXIT held down, until the next channel startup (laStart)
		self.inchisa_de_om = False
		self._harta_exit = None
		self._exit_legat = False
		self.generatie = 0
		self._callback_ceas = None
		self._callback_ecran = None
		self.serviciu = self.referinta = None
		self.pts_video = self.pozitie_audio = None
		self.marime = False          # Player knows image size (sVideoWidth and sVideoHeight > 0).
		self.baza_fara_pts = None    # position from which AVANS_FARA_PTS is measured, when the driver refuses the PTS
		self._citire_video = None
		self._notari = []
		self.tip = 4097
		self._tampon_la = None       # when the buffer load was last read (laTampon)
		self._tampon_sarit = False   # A skipped evBuffering: clock reads it at the next _step.
		self.pornire_proxy = None
		from Components import HdsFluxProxyAPI
		HdsFluxProxyAPI.instaleazaObservare()
		self._subalimentare = Subalimentare()
		if hasattr(infobar, "onClose"):
			infobar.onClose.append(self.inchide)

	def pregateste(self):
		if self.inchis:
			return
		self.laEnd()
		self.inchisa_de_om = False
		self.extragere = True
		self._arata()
		if not getattr(self.infobar, "execing", True):
			self._ceas().start(120, False)

	def _arata(self, text=None, procent=None, mic=None):
		if self.inchisa_de_om or self.inchis:
			return
		ecran = self._fereastra()
		if ecran is not None:
			if not self.bara_blocata and hasattr(self.infobar, "lockShow") and getattr(self.infobar, "execing", False):
				self.infobar.lockShow()
				self.bara_blocata = True
			ecran.arata(text, procent, mic)
			self._tastaExit(True)

	def _elibereazaBara(self):
		if self.bara_blocata:
			self.bara_blocata = False
			self.infobar.unlockShow()

	def _ceas(self):
		if self._callback_ceas is None:
			from enigma import eTimer
			self.ceas = eTimer()
			generatie = self.generatie
			self._callback_ceas = lambda: self._pas() if generatie == self.generatie and not self.inchis else None
			self.ceas.callback.append(self._callback_ceas)
		return self.ceas

	def _fereastra(self):
		from Components.config import config
		if not getattr(getattr(config.usage, "hds_iptv_fereastra", None), "value", True):
			if self.ecran is not None:
				self.ecran.ascunde()
			return None
		if self.fereastra_esuata:
			return None
		if self.ecran is None:
			try:
				from Screens.HdsIptvIncarcare import HdsIptvIncarcare
				self.ecran = self.session.instantiateDialog(HdsIptvIncarcare)
				if hasattr(self.ecran, "onClose"):
					ecran = self.ecran
					self._callback_ecran = lambda: self._fereastraInchisa(ecran)
					self.ecran.onClose.append(self._callback_ecran)
				# EXL6: when window hides (from anywhere), long key is no longer bound.
				if hasattr(self.ecran, "onHide"):
					self.ecran.onHide.append(lambda: self._tastaExit(False))
					self.ecran.onHide.append(self._elibereazaBara)
			except Exception as err:
				self.fereastra_esuata = True
				global _fereastra_esec_notat
				if not _fereastra_esec_notat:
					_fereastra_esec_notat = True
					print("[HdsIptvRedare] " + _("Fereastra de încărcare IPTV nu poate fi deschisă (%s); redarea continuă fără ea.") % type(err).__name__)
				return None
		return self.ecran

	def _tastaExit(self, legata):
		"""EXL6: EXIT held down (HdsIptvFereastraActions context) bound while window is visible and option is Yes."""
		try:
			if legata:
				from Components.config import config
				if not getattr(getattr(config.usage, "hds_iptv_fereastra_exit", None), "value", False):
					legata = False
			if legata == self._exit_legat:
				return
			if self._harta_exit is None:
				from Components.ActionMap import ActionMap
				self._harta_exit = ActionMap(["HdsIptvFereastraActions"], {"inchideFereastra": self._exitLung}, -1)
			if legata:
				self._harta_exit.execBegin()
			else:
				self._harta_exit.execEnd()
			self._exit_legat = legata
		except Exception as e:
			print("[HdsIptvRedare] EXIT lung: %s" % type(e).__name__)

	def _exitLung(self):
		"""EXIT held down over window: closes it until next channel; channel continues to load the same way."""
		from Components.config import config
		if self.ecran is None or not getattr(getattr(config.usage, "hds_iptv_fereastra_exit", None), "value", False):
			self._tastaExit(False)
			return 0
		self.inchisa_de_om = True
		self.ecran.ascunde()
		self._tastaExit(False)
		return 1

	def _fereastraInchisa(self, ecran):
		if self.ecran is not ecran:
			return
		# Screen traverses onClose directly; we do not modify the list during traversal.
		self._callback_ecran = None
		self.ecran = None
		self.laEnd()

	def inchide(self):
		self.inchis = True
		self.laEnd()
		self._tastaExit(False)
		if self.ecran is not None:
			inchideri = getattr(self.ecran, "onClose", [])
			if self._callback_ecran in inchideri:
				inchideri.remove(self._callback_ecran)
			self._callback_ecran = None
			self.session.deleteDialog(self.ecran)
			self.ecran = None

	def _identitate(self):
		"""Service instance and reference, including when restarting the same channel."""
		nav = getattr(self.session, "nav", None)
		if nav is None:
			return None, None
		service = nav.getCurrentService()
		ref = getattr(nav, "_hdsInPornire", None) or nav.getCurrentlyPlayingServiceReference()
		return (service.getPtrString() if service else None), (ref.toString() if ref else None)

	def _curent(self):
		if self.inchis or (not self.direct and not self.stare.urmarit() and self.pornire_proxy is None and not self._dash) or self.stare.esuat:
			return False
		try:
			acum = self._identitate()
		except Exception:
			acum = None
		if acum is not None and acum[0] == self.serviciu and self.referinta is None:
			# Reference can be published by Navigation only after evStart.
			self.referinta = acum[1]
		if acum != (self.serviciu, self.referinta):
			self.laEnd()
			return False
		return True

	def _videoNou(self):
		"""Collects only a finished read; only one can wait in the queue."""
		video, marime = self._pisteVideo()
		self.marime = marime
		if video == 0:
			# Audio service does not depend on the video decoder.
			return True, None, 0
		if self._citire_video is None:
			try:
				nav = getattr(self.session, "nav", None)
				ref = nav.getCurrentlyPlayingServiceReference() if nav else None
				self.tip = getattr(ref, "type", self.tip)
				self._citire_video = _inFundal(_citesteVideo, self.tip, video, marime)
			except Exception:
				return False, None, -1
		if not self._citire_video.done():
			return False, None, -1
		citire, self._citire_video = self._citire_video, None
		try:
			pts, video = citire.result()
			return True, pts, video
		except Exception:
			return True, None, -1

	def _pisteVideo(self):
		"""Service information, captured on the main thread BEFORE PTS reading: (video tracks, player knows image size).
		Size is requested only when needed: while tracks are unknown (_readVideo) and, when driver refuses PTS, until first image
		(_startedWithoutPts); otherwise as before, without extra reads on the main thread."""
		try:
			from enigma import iServiceInformation
			service = self.session.nav.getCurrentService()
			info = service and service.info()
			video = info.getInfo(iServiceInformation.sUser + 17) if info is not None else -1
			vreau = video < 0 or (self.pts_video == PTS_REFUZAT and not self.stare.pornit)
			marime = bool(vreau and info is not None and info.getInfo(iServiceInformation.sVideoWidth) > 0
				and info.getInfo(iServiceInformation.sVideoHeight) > 0)
			return video, marime
		except Exception:
			return -1, False

	def _primulCadru(self, nou, pts, video):
		"""New video PTS; audio position only when service confirms lack of video tracks."""
		if video < 0:
			# Until preroll, the decoder may keep the previous service's frames.
			if nou:
				self.pts_video = pts
			return False
		if video == 0:
			pozitie, pauza = self._pozitie()
			veche = self.pozitie_audio
			self.pozitie_audio = pozitie
			return not pauza and pozitie is not None and veche is not None and pozitie > veche
		if not nou:
			return False
		vechi = self.pts_video
		self.pts_video = pts
		if pts == PTS_REFUZAT:
			return self._pornitFaraPts()
		return pts is not None and pts > 0 and vechi is not None and vechi >= 0 and _deltaPts(pts, vechi) > 0

	def _pornitFaraPts(self):
		"""The driver does not provide the PTS (PTS_REFUZAT): the image started when the player knows its size and the playback position has
		increased by AVANS_FARA_PTS since then. In pause, without position or without size, it starts over; a position that decreases is a new base."""
		pozitie, pauza = self._pozitie()
		if pauza or pozitie is None or not self.marime:
			self.baza_fara_pts = None
			return False
		if self.baza_fara_pts is None or pozitie < self.baza_fara_pts:
			self.baza_fara_pts = pozitie
			return False
		return pozitie - self.baza_fara_pts >= AVANS_FARA_PTS

	def _cale(self):
		ref = getattr(self.session.nav, "_hdsInPornire", None)
		if ref is not None:
			return ref.getPath()
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is not None and ref.valid() and ref.type != 1:
			return ref.getPath()
		service = self.session.nav.getCurrentService()
		info = service and service.info()
		if info:
			from enigma import iServiceInformation
			text = info.getInfoString(iServiceInformation.sServiceref) or ""
			parti = text.split(":")
			return parti[10].replace("%3a", ":") if len(parti) > 10 else ""
		return ""

	def _opresteSubtitrari(self):
		if self.urmaritor is not None:
			urmaritor = self.urmaritor
			self.urmaritor = None
			try:
				urmaritor.opreste()
			except Exception as e:
				print("[HdsIptvRedare] oprirea subtitrarilor: %s" % type(e).__name__)

	def _subtitrari(self):
		"""WebVTT tracks of an HLS channel (Components/HdsIptvSubtitrari.py): enter the subtitle menu like files; only the chosen one is
		brought."""
		piste, pts0 = A.pisteHls(self.stare.sid, self.stare.cheie)
		if not piste:
			return
		service = self.session.nav.getCurrentService()
		sub = service and service.subtitle()
		if not sub:
			return
		from Components import HdsIptvSubtitrari as S
		if self.urmaritor is None:
			self.urmaritor = S.Urmaritor(piste)
			self.urmaritor.start()
			sub.setExternalSubtitles([(p["nume"], p["limba"], S.TIP_WEBVTT, 0) for p in piste])
		u = self.urmaritor
		ales = getattr(self.infobar, "selected_subtitle", None)
		u.ales = ales[1] - 100 if ales and ales[0] == 2 and ales[1] >= 100 else None
		u.pts0 = pts0
		u.pozitie_ms = self.stare.pozitie // 90 if self.stare.pozitie is not None else None
		noi = u.noi()
		if noi:
			sub.setExternalSubtitleCues(noi[0], noi[1])

	def laStart(self, extern=False):
		if self.inchis:
			return
		self.laEnd()
		self.inchisa_de_om = False
		cale = self._cale()
		eIptv = self.stare.laStart(cale)
		from Components import HdsFluxProxyAPI
		self.pornire_proxy = HdsFluxProxyAPI.startupRequest(cale)
		global _mesaj_4k
		if _mesaj_4k[0] is not None and _mesaj_4k[0][:2] != (self.stare.sid, self.stare.cheie):
			# Other channel: upon returning to the 4K channel, the row is stated again (only consecutive restarts of the same channel are silent).
			_mesaj_4k = (None, 0.0)
		self.direct = not eIptv and (extern or online(cale) or self.pornire_proxy is not None)
		if eIptv or self.direct:
			self.serviciu, self.referinta = self._identitate()
			ref = self.session.nav.getCurrentlyPlayingServiceReference() if getattr(self.session, "nav", None) else None
			self.tip = getattr(ref, "type", 4097)
			self.pozitie_audio = self._pozitie()[0]
			if self.direct and self.pornire_proxy is None:
				self._pregatesteDash(cale)
			self._ceas().start(PAS_MS, False)
			self._pas()
		else:
			self._ascunde()

	def _pregatesteDash(self, cale):
		"""A direct DASH channel, not a film: the manifest probe runs next to the loading window (_pasDash)."""
		if not cale or ".mpd" not in cale.lower() or getattr(self.infobar, "leavePlayerConfirmed", None) is not None:
			return
		from Components import HdsFilmRedare as F
		url = F._manifestFlux(cale)
		if url and url.split("?", 1)[0].lower().endswith(".mpd") and not F._adresaLocala(url):
			self._dash = url
			self._cerut_dash = False
			self._dimensiuni_dash = self._pts_dash = self._pozitie_dash = self._baza_dash = None
			self._generatie_dash = getattr(self.session.nav, "hdsGeneratieZap", None)

	def laEnd(self):
		self.direct = self.extragere = False
		self._dash = None
		if self.pornire_proxy is not None:
			self.pornire_proxy.cancel()
			self.pornire_proxy = None
		self._subalimentare.reseteaza()
		self._tampon_la = None
		self._tampon_sarit = False
		# evEnd (other channel, a movie, a played recording, standby) and laStart: the black background of a 4K channel leaves
		_fondNegru(self.session, False)
		self._opresteSubtitrari()
		self.stare.laEnd()
		self.serviciu = self.referinta = None
		self.pts_video = self.pozitie_audio = None
		self.marime = False
		self.baza_fara_pts = None
		if self._citire_video is not None:
			self._citire_video.cancel()
			self._citire_video = None
		for nota in self._notari:
			nota.cancel()
		self._notari = []
		self._ascunde()

	def laPornit(self):
		# Video size and PLAYING are clues, not proof of a displayed frame.
		self._pas()

	def _confirmaPornit(self):
		if self.direct and self.pornire_proxy is None:
			self.stare.pornit = True
			self.direct = False
			self._ascunde()
			return
		if self.pornire_proxy is not None:
			self.pornire_proxy.finish('playing', 200)
			if not self.stare.urmarit():
				self.stare.pornit = True
				self._ascunde()
				return
		canal = self.stare.laPornit()
		if canal:
			if self.ecran is not None:
				self.ecran.ascunde()
			if self.ceas is not None:
				self.ceas.start(PAS_PORNIT_MS, False)
			self._notaInFundal(_notaPornit, canal, self.stare.durata())

	def _notaInFundal(self, functie, *args):
		self._notari = [nota for nota in self._notari if not nota.done()]
		try:
			self._notari.append(_inFundal(functie, *args))
		except Exception as e:
			print("[HdsIptvRedare] coada notarilor: %s" % type(e).__name__)

	def _codec(self):
		"""Video codec stated by player (for "format" reason), or ""."""
		try:
			from enigma import iServiceInformation
			service = self.session.nav.getCurrentService()
			info = service and service.info()
			return (info.getInfoString(iServiceInformation.sTagVideoCodec) or "") if info else ""
		except Exception:
			return ""

	def _mesajDrm(self):
		from Components.HdsFilmRedare import TXT_DRM_TITLU
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text=_(TXT_DRM_TITLU), type=MessageBox.TYPE_ERROR, timeout=8, id="HdsFilm")

	def _avansDash(self, nou, pts):
		# A representation size can come from the MPD before any decoded
		# frame. Check both clocks, with values kept apart from _primulCadru.
		if nou and pts is not None and pts >= 0:
			vechi, self._pts_dash = self._pts_dash, pts
			# Zero can mean uninitialised. A single positive PTS is only a baseline.
			if vechi and pts and 0 < (pts - vechi) % (1 << 33) < (1 << 32):
				return True
		pozitie, _pauza = self._pozitie()
		if pozitie is not None and pozitie >= 0:
			self._pozitie_dash = pozitie
			if self._baza_dash is None or pozitie < self._baza_dash:
				self._baza_dash = pozitie
			# Audio can advance while video is stuck. Only fall back to
			# player position when the decoder has no usable timestamp.
			return nou and not self._pts_dash and pozitie - self._baza_dash >= AVANS_FARA_PTS
		return False

	def _numaiDash(self):
		"""The loading window leaves, the clock stays only for the manifest probe."""
		self.direct = False
		self._elibereazaBara()
		if self.ecran is not None:
			self.ecran.ascunde()

	def _terminaDash(self):
		self._dash = None
		if not self.direct:
			# After _numaiDash the clock ran only for the probe.
			self._ascunde()

	def _pasDash(self, nou=False, pts=None, esec=False):
		"""Direct DASH services may never report a refusal: check progress while the shared manifest probe is pending.
		Runs on the clock of the loading window and leaves the window alone, except when the manifest asks for DRM (True)."""
		from Components import HdsFilmRedare as F
		durata = self.stare.durata()
		if (durata >= PRAG_ESEC_S or getattr(self.infobar, "seekstate", (0,))[0] == 1
				or self._generatie_dash != getattr(self.session.nav, "hdsGeneratieZap", None)):
			self._terminaDash()
			return False
		if self._dimensiuni_dash is None:
			try:
				from enigma import iServiceInformation as info
				service = self.session.nav.getCurrentService()
				date = service and service.info()
				if date and date.getInfo(info.sVideoWidth) > 0 and date.getInfo(info.sVideoHeight) > 0:
					self._dimensiuni_dash = durata
			except Exception:
				pass
		if self._dimensiuni_dash is not None:
			if self._avansDash(nou, pts):
				self._terminaDash()
				return False
			if not esec and durata - self._dimensiuni_dash < PROBA_DASH_S:
				return False
		elif not esec and not self._cerut_dash and durata < PROBA_DASH_S:
			return False
		drm = F.probaDrm(self._dash, not self._cerut_dash)
		self._cerut_dash = True
		if drm is None:
			return False
		if drm:
			self.direct = False
		self._terminaDash()
		if drm:
			self._mesajDrm()
		from Components import HdsJurnalZapFlux
		HdsJurnalZapFlux.diagnosticDash(self.session.nav, self.referinta, self._dimensiuni_dash is not None,
			self._pts_dash, self._pozitie_dash, _(F.TXT_DRM_TITLU) if drm else "")
		return drm

	def _noteaza(self, canal):
		if canal[2] == "drm":
			self._mesajDrm()
		if _eArhiva(canal[1]):
			return                      # An archive program does not receive the channel mark.
		self._notaInFundal(_notaEsuat, canal, self._codec() if canal[2] == "format" else "")

	def laEsec(self):
		if getattr(self, "extragere", False):
			return
		if not self._curent():
			self._ascunde()
			return
		if self._dash and self._pasDash(esec=True):
			return
		if _pornireInCurs(self.infobar):
			# IPT8: the channel hasn't provided an image yet and Components/HdsIptvReconectare restarts it by itself: the window remains
			# (T_CONECTARE at restart), the "hasn't started" sign is placed only at the final failure
			return
		if self._dash:
			# Final refusal, but the manifest may still say why.
			return self._numaiDash()
		canal = self.stare.laEsec()
		if canal:
			self._noteaza(canal)
		self.stare.esuat = True
		self._opresteSubtitrari()
		self._ascunde()

	def laTampon(self):
		"""evBuffering: only buffer load, at most once at CITIRE_TAMPON_S; _step comes from the clock (see CITIRE_TAMPON_S)."""
		acum = self.stare.ceas()
		if self._tampon_la is not None and acum - self._tampon_la < CITIRE_TAMPON_S:
			self._tampon_sarit = True
			return
		self._tampon_la = acum
		self._citesteTampon()

	def _citesteTampon(self):
		self._tampon_sarit = False
		if self.direct or self._dash:
			return
		if not self._curent():
			return
		generatie = self.generatie
		try:
			service = self.session.nav.getCurrentService()
			streamed = service and service.streamed()
			if streamed:
				valori = streamed.getBufferCharge()
				flux = self.stare.flux(self.stare.sid, self.stare.cheie)
				if generatie != self.generatie or not self._curent():
					return
				if valori:
					self.stare.laTampon(valori[0])
				activ = self.stare.pornit and getattr(self.infobar, "seekstate", (0,))[0] == 0
				diagnostic = self._subalimentare.proba(self.stare.ceas(), valori, flux, activ)
				if diagnostic:
					self._notaInFundal(_notaSubalimentare, *diagnostic)
			else:
				self._subalimentare._intrerupe()
		except Exception as e:
			self._subalimentare._intrerupe()
			print("[HdsIptvRedare] tamponul: %s" % type(e).__name__)

	def _ascunde(self):
		self._elibereazaBara()
		self.generatie += 1
		if self._citire_video is not None:
			self._citire_video.cancel()
			self._citire_video = None
		if self.ceas is not None:
			self.ceas.stop()
			if self._callback_ceas in self.ceas.callback:
				self.ceas.callback.remove(self._callback_ceas)
		self._callback_ceas = None
		if self.ecran is not None:
			self.ecran.ascunde()

	def _pozitie(self):
		"""(where image reached or None, is in pause)."""
		if getattr(self.session, "nav", None) is None:
			return None, False
		try:
			service = self.session.nav.getCurrentService()
			seek = service and service.seek()
			rez = seek.getPlayPosition() if seek else None
			pauza = getattr(self.infobar, "seekstate", (0,))[0] == 1
			return (rez[1] if rez and not rez[0] else None), pauza
		except Exception as e:
			print("[HdsIptvRedare] pozitia: %s" % type(e).__name__)
			return None, False

	def _mesajFullHd(self, fel, nume):
		"""Short row about a 4K channel on a Full HD receiver: message that leaves by itself and does not take keys (Screens/Toast.py)."""
		global _mesaj_4k
		canal, cand = _mesaj_4k
		acum = self.stare.ceas()
		if canal == (self.stare.sid, self.stare.cheie, fel) and acum - cand < REPETARE_MESAJ_4K_S:
			return
		_mesaj_4k = ((self.stare.sid, self.stare.cheie, fel), acum)
		try:
			from Screens.Toast import Toast
			text = (_(T_FULL_HD_PERECHE) % nume) if fel == "pereche" else _(T_FULL_HD_4K)
			Toast.instance.showToast(text, Toast.TYPE_INFO, MESAJ_FULL_HD_S)
		except Exception as e:
			print("[HdsIptvRedare] mesajul Full HD: %s" % type(e).__name__)

	def _pas(self):
		if self.extragere:
			if getattr(self.infobar, "execing", True):
				if self.ceas is not None:
					self.ceas.stop()
				self._arata()
			return
		if not self._curent():
			self._ascunde()
			return
		if self.pornire_proxy is not None and not self.stare.pornit:
			from Components import HdsFluxProxyAPI as P
			from Tools.HdsFluxProxy import STARTUP_SECONDS
			request = self.pornire_proxy
			if self.stare.durata() >= STARTUP_SECONDS:
				if request.snapshot()['state'] == 'ready':
					request.finish('failed', 200, 'frame')
				else:
					request.finish('failed')
				request.cancel()
			verdict = P.startupState(request)
			if verdict['state'] == 'failed' and self._curent():
				# We close only the seen service, not the common channel or recording.
				self.stare.esuat = True
				self.session.nav.stopService()
				P.startupMessage(self.session.nav, verdict['text'])
				self._ascunde()
				_fondNegru(self.session, True)
				from Tools import Notifications
				from Screens.MessageBox import MessageBox
				Notifications.AddPopup(text=verdict['text'], type=MessageBox.TYPE_ERROR, timeout=10, id='HdsFluxStartup')
				return
		if self._tampon_sarit:
			self._citesteTampon()
		hd = self.stare.fullHd()
		if hd:
			self._mesajFullHd(*hd)
			if hd[0] == "4k" and not self.stare.pornit:
				# measured channel 4K without pair on a Full HD receiver: message now, not window Starts playback 30 s; under it
				# black screen, not the previous channel's frame (after laEnd, which hides it)
				self.laEnd()
				_fondNegru(self.session, True)
				return
		nou, pts, video = self._videoNou()
		vechi = self.pts_video
		if not self.stare.pornit and self._primulCadru(nou, pts, video):
			if self._dash and vechi == 0:
				# The first PTS after zero hides the window, as on every channel, but one value is not progress yet.
				self.stare.pornit = True
				self._numaiDash()
			else:
				if self._dash:
					self._terminaDash()
					if not self.direct:
						return
				self._confirmaPornit()
				if not self.stare.urmarit():
					return
		if self._dash:
			self._pasDash(nou, pts)
			if not self.direct:
				return
		if self.direct:
			if self.stare.durata() >= PRAG_ESEC_S and self.pornire_proxy is None:
				if not nou or pts in (None, PTS_REFUZAT) or video < 0:
					self.laEnd()
					return
				self.laEsec()
				if self.stare.esuat:
					from Tools import Notifications
					from Screens.MessageBox import MessageBox
					Notifications.AddPopup(text=_("Redarea nu a pornit."), type=MessageBox.TYPE_ERROR, timeout=5, id="HdsFlux")
			elif getattr(self.infobar, "execing", True):
				self._arata()
			elif self.ecran is not None:
				self.ecran.ascunde()
			return
		if not nou or ((pts is None or pts == PTS_REFUZAT) and video != 0):
			# Lack of observation does not prove a defective channel. At the deadline we
			# give up the window, without noting and without accepting delayed results.
			# With PTS_REFUZAT the same: position and size are told by the player, not measured from the decoder.
			if not self.stare.pornit and self.stare.durata() >= PRAG_ESEC_S:
				# Missing PTS alone says nothing. A manifest is independent evidence.
				if self.stare.urmarit() and (self.stare.flux(self.stare.sid, self.stare.cheie) or {}).get("motiv") == "drm":
					self.laEsec()
					return
				self.laEnd()
				return
		if self.stare.pornit:
			self.stare.laPozitie(*self._pozitie())
			if (nou and pts is not None and pts > 0 and self.pts_video is not None
					and self.pts_video >= 0 and _deltaPts(pts, self.pts_video) > 0):
				# A decoder clock moving forward also works without an audio clock.
				self.stare.ultima_pozitie = self.stare.ultim_flux = self.stare.ceas()
			if nou:
				self.pts_video = pts
			try:
				self._subtitrari()
			except Exception as e:
				print("[HdsIptvRedare] subtitrarile: %s" % type(e).__name__)
		text, procent, mic, esuat = self.stare.pas()
		if esuat:
			self._noteaza(esuat)
		if text is None:
			if self.ecran is not None:
				self.ecran.ascunde()
			if esuat or self.stare.esuat:
				self._opresteSubtitrari()
				self._ascunde()
			return
		# Over the bar (which in the Pro theme is full-screen), but not over the channel list or menus: there it stays in the row on the image.
		if not getattr(self.infobar, "execing", True):
			if self.ecran is not None:
				self.ecran.ascunde()
			return
		if self.inchisa_de_om:
			# EXL6: user closed it with EXIT held down; remains closed until next channel, observation continues.
			if self.ecran is not None:
				self.ecran.ascunde()
			return
		if self.stare.pornit and (not nou or (pts is None and video != 0)):
			# Without video observation we do not reopen the window; hiding remains active.
			return
		self._arata(_(text), procent, mic)
