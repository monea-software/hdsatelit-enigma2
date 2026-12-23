# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HdsDecodorWeb: board decoder lent to the browser navigator HbbTV, for <video> and <audio> HTML5 (video HTML5).

WHY: HbbTV 2.0 application movies come through the <video> element. WebKit with video (oe-build/meta-video layer, "hdsdvb" quirk
from patch 0009) plays them through dvbvideosink and dvbaudiosink, i.e., on the same decoder as the channel. Web process runs
as hdsnav (no root) and cannot open /dev/dvb/adapter0/video0 and audio0 (root:root 0660); enigma2 gives it the right only as
long as the loan lasts and only after it stopped the channel.

PROTOCOL (UNIX socket, ASCII lines of at most RAND_MAXIM bytes, terminated with "\\n"; WebKit end: GStreamerHdsDvbDecoder):
  WebKit -> enigma2: "ask" decoder, at the creation of the first sink;
                     "window X Y W H" rectangle of the element, in CSS points of the 1280x720
                     page; "ready" sinks closed (devices are closed), loan finished. enigma2 -> WebKit: "ok"
  (decoder is his) or "no <reason>" (then WebKit gives MEDIA_ERR_DECODE, without touching the board). One
client at a time; his uid (SO_PEERCRED) must be that of hdsnav. Connection closed = "ready".

RIGHT: chgrp hdsnav on video0 and audio0 for the duration of the loan (mode remains 0660), back to root at the end. An
already open descriptor cannot be taken back, so at the end (and on application exit) hdsnav processes that still
hold devices open receive SIGKILL (ia_inapoi), but only after they had TERMEN_ELIBERARE_S to close them themselves.

NAV11 (0.8.0, AS262, Vu+ Solo SE): a web process killed while its movie is on the decoder no longer does VIDEO_STOP and does
not give the source back to the demux (as enigma2 does in eTSMPEGDecoder::finishShowSinglePic); on Broadcom MIPS the channel
started after it led to an Oops in the driver (NEXUS_Playpump_ClosePidChannel) and receiver reboot. Therefore: ia_inapoi
waits first for clean release, and after a forced stop with the movie on the decoder the channel starts only when no
one but enigma2 holds the devices (tinute_de_altii, HdsNavigator/ecrane.py).

ES MEMORY (only HiSilicon with showiframe, lib/dvb/hdspazavideo.h): without 34611200 bytes mapping, the first write to video0
or audio0 is a kernel Oops; then the response is "no memory" (check is done by Components/HdsHbbtvPornire.Mediu with
HdsMemorieDriver.mapareEs()).

Top part does not import enigma: tested on PC (tests/test_hbbtv_video_a_075.py)."""

from __future__ import absolute_import

import errno
import os
import signal
import socket
import struct
import time

DOSAR = "/tmp/hds-decodor"
CALE_SOCKET = DOSAR + "/sock"
DISPOZITIVE = ("/dev/dvb/adapter0/video0", "/dev/dvb/adapter0/audio0")
RAND_MAXIM = 64
ACK_DEADLINE_S = 5.0  # Same deadline as the WebKit decoder loan peer; a late success is no longer usable.
TAMPON_MAXIM = 4 * RAND_MAXIM
CERE, FEREASTRA, GATA, INCHIS = "cere", "fereastra", "gata", "inchis"
OPRIRE_DISPONIBILA = "oprire-disponibila"
# NAV11: how long ia_inapoi waits for processes left with devices to close them themselves (without any signal: web
# process has no SIGTERM handling, so any signal is as unclean as SIGKILL), and the check step. Without remaining
# processes, it does not wait at all (usual case: "ready" comes after closing devices).
TERMEN_ELIBERARE_S = 2.0
PAS_ELIBERARE_S = 0.1
# browser environment with decoder (lansator.py, HbbTV module): quirk, hole, decoding limit, movies without disk cache
# and Media Source Extensions buffer ceiling (receiver has ~400 MB free; WebKit keeps them in memory)
MEDIU_NAVIGATOR = (("WEBKIT_GST_QUIRKS", "hdsdvb"), ("WEBKIT_GST_HOLE_PUNCH_QUIRK", "hdsdvb"),
	("WEBKIT_GST_VIDEO_DECODING_LIMIT", "1920x1080@60"), ("WPE_SHELL_DISABLE_MEDIA_DISK_CACHE", "1"),
	("MSE_MAX_BUFFER_SIZE", "video:30M,audio:4M,text:1M"))
# HbbTV mode only, next to the top ones: DASH movies fed directly into <video src=".mpd">, like HbbTV 2.0 TVs (HbbTV 2.0 media
# libraries: src = .mpd manifest). WebKit 2.54 only recognizes them with this variable (GStreamerRegistryScanner, otherwise MEDIA_ERR_SRC_NOT_SUPPORTED);
# the demuxer (dashdemux2) is in the image. HLS (WEBKIT_GST_ENABLE_HLS_SUPPORT) NO: with MPEG-TS segments, the movie stops
# after the first frames on the board (tested on Octagon), and without it, applications choose a different path.
MEDIU_HBBTV_FLUXURI = (("WEBKIT_GST_ENABLE_DASH_SUPPORT", "1"),)


# Browser without borrowing (normal mode, access module, HbbTV without the borrowing server), with the WebKit with video:
# board sinks removed from the process's GStreamer registry (NONE rank: autoaudiosink and playbin no longer select them),
# so that audio or video decoded on the processor does not reach audio0/video0 without borrowing (on HiSilicon, without
# ES memory mapping, the first write is a kernel Oops).
MEDIU_FARA_PLACA = (("GST_PLUGIN_FEATURE_RANK", "dvbaudiosink:NONE,dvbvideosink:NONE"),)


BIBLIOTECA_WEBKIT = "/usr/lib/libWPEWebKit-2.0.so.1"
SEMN_QUIRK = b"HDS_DECODOR"          # Name of the variable read by the hdsdvb quirk (WebKit patch 0009).
CALE_ENV = "/usr/bin/env"
_cache_video = {}
_in_cautare = set()
_recuperare = None


def recupereazaLaPornire(uid):
	"""Cleaning up remaining processes and the large library, on a single worker."""
	global _recuperare
	if _recuperare is not None:
		return
	cerere = {"gata": False, "eroare": None}
	_recuperare = cerere
	def lucru():
		try:
			ia_inapoi(uid)
			webkit_cu_video()
		except Exception as eroare:
			cerere["eroare"] = type(eroare).__name__
			_jurnal("recuperarea la pornire: %s" % cerere["eroare"])
		finally:
			cerere["gata"] = True
	try:
		import _thread
		_thread.start_new_thread(lucru, ())
	except Exception as eroare:
		# Do not launch the browser over a recovery that failed to start.
		cerere.update(gata=True, eroare=type(eroare).__name__)
		_jurnal("recuperarea la pornire: %s" % cerere["eroare"])


def recuperareGata():
	return _recuperare is None or (_recuperare["gata"] and _recuperare["eroare"] is None)


def _jurnal(text):
	print("[HdsDecodorWeb] %s" % text)


def webkit_cu_video(cale=BIBLIOTECA_WEBKIT, env=CALE_ENV, numai_stiut=False):
	"""True only when the installed WebKit has the hdsdvb quirk (HTML5 video on board) and /usr/bin/env exists. Without
	them, the borrowing does not start at all, so images with WebKit without video start the HbbTV browser as before. The
	library search (~60 MB, read in chunks; ~0.9 s on Viper 4K V20) is performed once for each file (device, inode, size, date), on
	a separate thread at enigma2 startup (cauta_in_fundal). numai_stiut=True (enigma2 thread): no search; as long as
	the answer is not known yet (startup search has not finished, or the library has changed since then) it returns None,
	NOT False: whoever starts the browser treats it as True (borrowing server and quirk environment, or board sinks removed),
	because on a WebKit without video they change nothing, and on one with video their absence would let the movie write
	to video0/audio0 without borrowing (application browser is root)."""
	try:
		if not os.path.exists(env):
			return False
		reala = os.path.realpath(cale)
		st = os.stat(reala)
		cheie = (reala, st.st_dev, st.st_ino, st.st_size, int(st.st_mtime))
		if cheie not in _cache_video:
			stiut = _raspunsTmp(cheie)
			if stiut is not None:
				_cache_video.clear()
				_cache_video[cheie] = stiut
		if cheie not in _cache_video and numai_stiut:
			# Startup search still running, or a different file than the one searched then (update, mount over it):
			# search starts on its thread (once per file), the next application has the answer.
			if cheie not in _in_cautare:
				cauta_in_fundal(cale, env)
			return None
		if cheie not in _cache_video:
			gasit = _cautaInFisier(reala, SEMN_QUIRK)
			_cache_video.clear()
			_cache_video[cheie] = gasit
			_tineMinteTmp(cheie, gasit)
		return _cache_video[cheie]
	except (OSError, ValueError) as e:
		_jurnal("WebKit: %s" % e)
		return False


# PRF0312B (03.12.2026): search was done with mmap.find, which holds the global Python lock over the entire library (~60
# MB, with reading pages from disk): on ZGEMMA H8.2H Plus the interface thread spent ~2.6 s in module startup (24 samples
# of the main thread, all at the entry to a function, waiting for the lock). Now the file is read in chunks: read releases
# the lock while waiting for the disk, find on a chunk holds it for a few milliseconds. The answer is also cached in RAM
# (/tmp, lost on receiver reboot), for the same file (path, device, inode, size, date), so an interface restart no longer
# reads the library at all. The result is the same as before.
CACHE_VIDEO_TMP = "/tmp/hds-webkit-video"
BUCATA_CAUTARE = 1 << 20


def _cautaInFisier(cale, semn, bucata=BUCATA_CAUTARE):
	"""True when sign appears in the file (and across the boundary between two chunks)."""
	n = len(semn)
	coada = b""
	with open(cale, "rb") as f:
		while True:
			date = f.read(bucata)
			if not date:
				return False
			if date.find(semn) >= 0 or (coada and (coada + date[:n - 1]).find(semn) >= 0):
				return True
			coada = date[-(n - 1):] if n > 1 else b""


def _cheieText(cheie):
	return "%s %d %d %d %d" % cheie


def _raspunsTmp(cheie, cale=None):
	"""Answer cached in /tmp for the same file, or None (also for a corrupted file: then it searches again)."""
	try:
		with open(cale or CACHE_VIDEO_TMP, "rb") as f:
			rand = f.read(4096).decode("utf-8", "surrogateescape").split("\n")
	except (IOError, OSError, ValueError):
		return None
	if len(rand) >= 2 and rand[0] == _cheieText(cheie) and rand[1] in ("0", "1"):
		return rand[1] == "1"
	return None


def _tineMinteTmp(cheie, gasit, cale=None):
	cale = cale or CACHE_VIDEO_TMP
	try:
		with open(cale + ".nou", "wb") as f:
			f.write(("%s\n%d\n" % (_cheieText(cheie), 1 if gasit else 0)).encode("utf-8", "surrogateescape"))
		os.replace(cale + ".nou", cale)
	except (IOError, OSError, TypeError, ValueError):
		try:
			os.remove(cale + ".nou")
		except OSError:
			pass


def cauta_in_fundal(cale=BIBLIOTECA_WEBKIT, env=CALE_ENV):
	"""webkit_cu_video() on a separate thread (at enigma2 startup), so the enigma2 thread finds the answer ready. While running,
	the file is in _in_cautare (webkit_cu_video(numai_stiut=True) no longer starts another thread for it)."""
	import threading
	try:
		reala = os.path.realpath(cale)
		st = os.stat(reala)
		cheie = (reala, st.st_dev, st.st_ino, st.st_size, int(st.st_mtime))
	except OSError:
		cheie = None

	def cauta():
		try:
			webkit_cu_video(cale, env)
		finally:
			_in_cautare.discard(cheie)
	if cheie is not None:
		_in_cautare.add(cheie)
	t = threading.Thread(target=cauta, name="HdsDecodorWeb")
	t.daemon = True
	t.start()
	return t


def citeste_rand(rand):
	"""A line from WebKit -> (command, arguments) or None (bad line: ignored). arguments: () or, for the window, the 4
	texts (verified by HdsHbbtvPornire.fereastra_valida)."""
	if isinstance(rand, bytes):
		if len(rand) > RAND_MAXIM:
			return None
		try:
			rand = rand.decode("ascii")
		except UnicodeError:
			return None
	if not isinstance(rand, str) or len(rand) > RAND_MAXIM:
		return None
	p = rand.strip().split(" ")
	if p == [CERE] or p == [GATA] or p == [OPRIRE_DISPONIBILA]:
		return p[0], ()
	if len(p) == 5 and p[0] == FEREASTRA and all(x for x in p[1:]):
		return FEREASTRA, tuple(p[1:])
	return None


def socket_valid(cale):
	return (isinstance(cale, str) and cale.startswith("/tmp/") and len(cale) <= 100
		and not any(c in cale for c in " \t\r\n=\"'\\"))


def mediu_navigator(cale_socket, hbbtv=False, youtube_uhd=False):
	"""Build the decoder environment for one process. HbbTV keeps its own DASH and resolution policy."""
	if not socket_valid(cale_socket):
		return []
	mediu = MEDIU_NAVIGATOR + (MEDIU_HBBTV_FLUXURI if hbbtv else ())
	if youtube_uhd and not hbbtv:
		mediu = tuple((k, "3840x2160@60" if k == "WEBKIT_GST_VIDEO_DECODING_LIMIT" else v) for k, v in mediu)
	return ["/usr/bin/env", "HDS_DECODOR=" + cale_socket] + ["%s=%s" % kv for kv in mediu]


def mediu_fara_placa():
	"""Prefix "/usr/bin/env GST_PLUGIN_FEATURE_RANK=..." of the browser with WebKit with video, but without borrowing."""
	return [CALE_ENV] + ["%s=%s" % kv for kv in MEDIU_FARA_PLACA]


def da_drept(da, gid, dispozitive=DISPOZITIVE, chown=None):
	"""da=True: device group becomes gid (hdsnav); False: back to root. -> True if all changed. On failure
	when giving, the changed ones are reverted (nothing halfway)."""
	chown = chown or os.chown
	facute = []
	for d in dispozitive:
		try:
			chown(d, -1, gid if da else 0)
			facute.append(d)
		except OSError as e:
			_jurnal("grupul %s: %s" % (d, e))
			if da:
				for f in facute:
					try:
						chown(f, -1, 0)
					except OSError:
						pass
				return False
	return len(facute) == len(dispozitive)


ORICE_UID = object()


def procese_cu_dispozitive(uid, dispozitive=DISPOZITIVE, proc="/proc", listdir=None, readlink=None, uid_proces=None,
		exclus=()):
	"""PIDs of processes with the given uid (ORICE_UID: any) that hold one of the devices open (/proc/<pid>/fd/*), excluding
	those in exclus."""
	listdir = listdir or os.listdir
	readlink = readlink or os.readlink
	uid_proces = uid_proces or (lambda cale: os.stat(cale).st_uid)
	tinte = set(dispozitive)
	rez = []
	try:
		pids = [p for p in listdir(proc) if p.isdigit() and int(p) not in exclus]
	except OSError:
		return rez
	for pid in pids:
		baza = proc + "/" + pid
		try:
			if uid is not ORICE_UID and uid_proces(baza) != uid:
				continue
			for fd in listdir(baza + "/fd"):
				try:
					if readlink(baza + "/fd/" + fd) in tinte:
						rez.append(int(pid))
						break
				except OSError:
					continue
		except OSError:
			continue
	return rez


def tinute_de_altii(dispozitive=DISPOZITIVE, exclus=None, **cautare):
	"""NAV11: PIDs of processes (any user) that hold video0/audio0 open, excluding enigma2 (excluded, default
	current process). Empty list = decoder is free for the channel."""
	if exclus is None:
		exclus = (os.getpid(),)
	return procese_cu_dispozitive(ORICE_UID, dispozitive, exclus=tuple(exclus), **cautare)


def nume_procese(pids, proc="/proc"):
	"""NAV11: "pid(name),..." for the log (names from /proc/<pid>/comm), to see who holds the decoder."""
	rez = []
	for p in pids:
		try:
			with open("%s/%d/comm" % (proc, p)) as f:
				rez.append("%d(%s)" % (p, f.read().strip()))
		except (IOError, OSError, ValueError):
			rez.append(str(p))
	return ",".join(rez)


def ia_inapoi(uid, dispozitive=DISPOZITIVE, chown=None, omoara=None, termen_s=None, dormi=None, ceas=None, **cautare):
	"""End of loan (and application exit): group back to root; uid processes that still hold devices open first have
	termen_s (TERMEN_ELIBERARE_S) to close them themselves (NAV11: without any signal, so the sink can catch VIDEO_STOP),
	and those that still hold them receive SIGKILL. Without remaining processes, it does not wait at all.
	-> PIDs stopped with SIGKILL."""
	omoara = omoara or os.kill
	dormi = dormi or time.sleep
	ceas = ceas or getattr(time, "monotonic", time.time)
	termen_s = TERMEN_ELIBERARE_S if termen_s is None else termen_s
	da_drept(False, 0, dispozitive, chown)
	if uid is None:
		return []
	pids = procese_cu_dispozitive(uid, dispozitive, **cautare)
	if pids and termen_s > 0:
		_jurnal("procesele %s tin decodorul dupa imprumut: astept sa-l inchida singure (%.1f s)" %
			(",".join(str(p) for p in pids), termen_s))
		pana = ceas() + termen_s
		while pids and ceas() < pana:
			dormi(PAS_ELIBERARE_S)
			pids = procese_cu_dispozitive(uid, dispozitive, **cautare)
		if not pids:
			_jurnal("decodorul inchis curat de procesele ramase")
	for p in pids:
		try:
			omoara(p, getattr(signal, "SIGKILL", 9))
			_jurnal("procesul %d tinea decodorul si dupa %.1f s: oprit" % (p, termen_s))
		except OSError as e:
			_jurnal("procesul %d: %s" % (p, e))
	return pids


def uid_client(conexiune):
	"""uid of the process at the other end (SO_PEERCRED: struct ucred = pid, uid, gid), or None."""
	try:
		date = conexiune.getsockopt(socket.SOL_SOCKET, getattr(socket, "SO_PEERCRED", 17), struct.calcsize("3i"))
		return struct.unpack("3i", date)[1]
	except (OSError, AttributeError, struct.error):
		return None


class Ascultator(object):
	"""What enigma2 learns (Components/HdsHbbtvPornire.Controlor). Methods are called on the enigma2 thread."""

	def laDecodorCere(self):
		"""-> True (decoder is given: channel stopped, right granted) or the reason for refusal (one word)."""
		return "nefacut"

	def laDecodorFereastra(self, argumente):
		"""Element rectangle (the 4 texts, not yet verified)."""

	def laDecodorGata(self):
		"""Borrowing ended (done or connection closed)."""


class Server(object):
	"""Borrowing server. notifier(fd, function) -> object with stop() (in enigma2 it is eSocketNotifier, see
	Mediu); uid_permis: hdsnav's uid; gid_dosar: folder and socket group (hdsnav)."""

	def __init__(self, asculta, notificator, uid_permis, gid_dosar=None, cale=CALE_SOCKET, fabrica=None, uid_peer=None,
			chown=None):
		self.a = asculta
		self.notificator = notificator
		self.uid_permis = uid_permis
		self.gid_dosar = gid_dosar
		self.cale = cale
		self.fabrica = fabrica or (lambda: socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
		self.uid_peer = uid_peer or uid_client
		self.chown = chown              # None: os.chown, taken at call (on PC os.chown does not exist).
		self._s = self._ns = None
		self._c = self._nc = None
		self._buf = b""
		self.imprumutat = False
		self.poate_opri = False
		self._refuz_spus = None         # HBW1: last refusal written to the log (once per changed reason).

	def _refuz(self, motiv, text):
		"""HBW1 (AS244, Lanus): server refusals ("not busy") leave a line in the log, once per changed reason."""
		if getattr(self, "_refuz_spus", None) != motiv:
			self._refuz_spus = motiv
			_jurnal("cerere refuzata (%s): %s" % (motiv, text))

	def porneste(self):
		"""Folder (root:hdsnav 0750), socket (0660) and listening. -> socket path or None."""
		try:
			d = os.path.dirname(self.cale)
			if not os.path.isdir(d):
				os.makedirs(d, 0o750)
			os.chmod(d, 0o750)
			if self.gid_dosar is not None:
				(self.chown or os.chown)(d, 0, self.gid_dosar)
			try:
				os.unlink(self.cale)
			except OSError as e:
				if e.errno != errno.ENOENT:
					raise
			s = self.fabrica()
			s.bind(self.cale)
			os.chmod(self.cale, 0o660)
			if self.gid_dosar is not None:
				(self.chown or os.chown)(self.cale, 0, self.gid_dosar)
			s.listen(1)
			s.setblocking(False)
		except (OSError, socket.error) as e:
			_jurnal("serverul nu porneste: %s" % e)
			return None
		self._s = s
		self._ns = self.notificator(s.fileno(), self._laConectare)
		return self.cale

	def opreste(self):
		self._inchideClientul(anunta=False)
		if self._ns is not None:
			self._ns.stop()
			self._ns = None
		if self._s is not None:
			try:
				self._s.close()
			except (OSError, socket.error):
				pass
			self._s = None
			try:
				os.unlink(self.cale)
			except OSError:
				pass

	def _scrie(self, conexiune, text):
		if conexiune is None:
			return False
		date = (text + "\n").encode("ascii")
		try:
			return conexiune.send(date) == len(date)
		except (OSError, socket.error):
			return False

	def _laConectare(self, *_):
		try:
			c, _adr = self._s.accept()
		except (OSError, socket.error, AttributeError):
			return
		uid = self.uid_peer(c)
		if uid is None or uid != self.uid_permis:
			_jurnal("legatura refuzata (uid %s)" % uid)
			self._scrie(c, "nu utilizator")
			c.close()
			return
		if self._c is not None:
			# YTF0612A: when switching from one movie to another (ad -> movie: different pipeline, so "done" on the old connection
			# and immediately a new connection with "request") both can be done in the same enigma2 poll, and notifiers are called
			# in the order of descriptors (eMainloop: std::map), so first the listening socket: new connection was refused with
			# "not busy" (movie received decoding error) even though the old one had finished. First, read what remains on it.
			self.citeste_ramase()
		if self._c is not None:
			self._refuz("ocupat", "alt proces web tine legatura")
			self._scrie(c, "nu ocupat")
			c.close()
			return
		c.setblocking(False)
		self._c, self._buf = c, b""
		self._nc = self.notificator(c.fileno(), self._laDate)

	def _laDate(self, *_):
		"""-> True when something was read (data or end of connection), False when there was nothing to read."""
		c = self._c
		if c is None:
			return False
		try:
			date = c.recv(256)
		except (OSError, socket.error) as e:
			if getattr(e, "errno", None) in (errno.EAGAIN, errno.EWOULDBLOCK):
				return False
			date = b""
		if not date:
			self._inchideClientul()
			return True
		self._buf += date
		while b"\n" in self._buf and self._c is not None:
			rand, self._buf = self._buf.split(b"\n", 1)
			self._comanda(rand)
		if len(self._buf) > TAMPON_MAXIM:
			_jurnal("rand prea lung: legatura inchisa")
			self._inchideClientul()
		return True

	def citeste_ramase(self, maxim=16):
		"""NAV11: read on the spot what WebKit sent and hasn't reached the notifier yet ("done", connection closed), so
		enigma2 knows for sure if the movie still holds the decoder before sending any signal or starting the channel. ->
		self.imprumutat after reading."""
		for _i in range(maxim):
			if self._c is None or not self._laDate():
				break
		return self.imprumutat

	def cere_oprire(self):
		"""Ask the borrower to stop its pipelines before the launcher exits. Never releases the loan here."""
		self.citeste_ramase()
		if not self.imprumutat or self._c is None or not self.poate_opri:
			return False
		try:
			# The socket is nonblocking; this short command is sent once, before any exit command.
			if self._c.send(b"opreste\n") != 8:
				_jurnal("oprirea decodorului: comanda incompleta")
				return False
		except (OSError, socket.error):
			_jurnal("oprirea decodorului: legatura nu primeste comanda")
			return False
		_jurnal("oprirea curata a filmului ceruta; astept gata")
		return True

	def _comanda(self, rand):
		c = citeste_rand(rand)
		if c is None:
			_jurnal("rand gresit, ignorat")
			return
		cmd, arg = c
		if cmd == CERE:
			if self.imprumutat:
				self._refuz("imprumutat", "decodorul e deja dat pe aceasta legatura")
				self._scrie(self._c, "nu ocupat")
				return
			inceput = time.monotonic()
			r = self.a.laDecodorCere()
			durata = time.monotonic() - inceput
			if durata >= 1.0:
				_jurnal("decoder loan preparation: %d ms" % int(round(durata * 1000)))
			if r is True:
				self.imprumutat = True
				self._refuz_spus = None
				if durata >= ACK_DEADLINE_S:
					_jurnal("decoder loan preparation exceeded the peer deadline; returning the decoder")
					self._inchideClientul()
					return
				if not self._scrie(self._c, "ok"):
					_jurnal("decoder loan acknowledgement was not delivered; closing the loan")
					self._inchideClientul()
			else:
				self._scrie(self._c, "nu %s" % (r if isinstance(r, str) and r.isalpha() else "refuzat"))
		elif cmd == FEREASTRA:
			if self.imprumutat:
				self.a.laDecodorFereastra(arg)
		elif cmd == OPRIRE_DISPONIBILA:
			self.poate_opri = self.imprumutat
		elif cmd == GATA:
			self._inchideClientul()

	def _inchideClientul(self, anunta=True):
		c, self._c = self._c, None
		if self._nc is not None:
			self._nc.stop()
			self._nc = None
		if c is not None:
			try:
				c.close()
			except (OSError, socket.error):
				pass
		era = self.imprumutat
		self.imprumutat = False
		self.poate_opri = False
		self._refuz_spus = None
		self._buf = b""
		if era and anunta:
			self.a.laDecodorGata()
