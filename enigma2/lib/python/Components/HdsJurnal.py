# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsJurnal.py: image component logs, same format as lib/base/hdsjurnal.h (C++).
#
# FILE: /home/root/logs/hds-<component>.log (HDS_JURNAL_DIR changes it: emulator, PC tests), rotated at 256 KB into
# .log.1 and .log.2. HdsBetaTester.jurnalPermis() sends any hds-*.log from the folder. ROW:
# "YYYY-MM-DDTHH:MM:SSZ [LEVEL] [module] message", time in UTC; LEVEL: INFO, WARN, ERROR.
#
# WRITING: to enigma2 via enigma.hdsJurnalScrie (C++ log thread: single writer and single rotation per
# file, for rows from C++ and Python); without it (PC tests, an older enigma2) via a Python thread of
# this module. The call never waits for the disk.
#
# MESSAGE FORMAT:
# - clear(): keeps original values; only control characters become spaces for a single line.
# - the channel (name, service reference, transponder, SID, PIDs, codec) enters ONLY in WARN and ERROR rows (a
#   failure: to find exactly which channel is not working), via the channel= argument; an INFO row loses it
#   anyway. Channel names, program titles, user filenames, Wi-Fi network names are not put in the message.
#
# The file imports nothing from enigma2 on load: PC tests use it without a receiver.

import os
import re
import threading
import time

INFO = "INFO"
AVERT = "AVERT"
EROARE = "EROARE"
NIVELURI = (INFO, AVERT, EROARE)

DOSAR_IMPLICIT = "/home/root/logs"
ROTIRE_OCTETI = 256 * 1024
FISIERE_VECHI = 2
LUNGIME_MESAJ = 900
_NUME_BUN = re.compile(r"^[a-z0-9-]{1,32}$")


def dosar():
	return os.environ.get("HDS_JURNAL_DIR") or DOSAR_IMPLICIT


def cale(componenta, vechi=0):
	baza = os.path.join(dosar(), "hds-%s.log" % componenta)
	return "%s.%d" % (baza, vechi) if vechi else baza


# ------------------------------------------------------------------ cleanup

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def curata(text):
	if text is None:
		return ""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	return _CONTROL.sub(" ", "%s" % text)


_CAMPURI_CANAL = ("nume", "ref", "poz", "tp", "sistem", "sid", "vpid", "apid", "codec", "tuner")


def textCanal(canal):
	"""Channel part of a failure line: 'channel: name="..." ref=... pos=...'. channel = dict (keys
	from _CHANNEL_FIELDS, in order, then others) or text."""
	if not canal:
		return ""
	if not isinstance(canal, dict):
		return "canal: %s" % canal
	parti = []
	chei = [k for k in _CAMPURI_CANAL if k in canal] + sorted(k for k in canal if k not in _CAMPURI_CANAL)
	for k in chei:
		v = canal.get(k)
		if v is None or v == "":
			continue
		if k == "nume":
			parti.append('nume="%s"' % ("%s" % v).replace('"', "'"))
		else:
			parti.append("%s=%s" % (k, v))
	return ("canal: " + " ".join(parti)) if parti else ""


def formeaza(utc_s, nivel, modul, mesaj):
	t = time.gmtime(utc_s)
	return "%04d-%02d-%02dT%02d:%02d:%02dZ [%s] [%s] %s" % (t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min,
		t.tm_sec, nivel, modul, mesaj)


def _modulBun(modul):
	m = re.sub(r"[\s\[\]]", "-", "%s" % (modul or "-"))[:24]
	return m or "-"


# ------------------------------------------------------------------ writing

_scrieC = None   # enigma.hdsJurnalScrie, False if it does not exist
_fir = None
_coada = None
_lacat = threading.Lock()


def _scriitorC():
	global _scrieC
	if _scrieC is None:
		try:
			if os.environ.get("HDS_JURNAL_FARA_ENIGMA"):
				raise ImportError
			from enigma import hdsJurnalScrie
			_scrieC = hdsJurnalScrie
		except Exception:
			_scrieC = False
	return _scrieC


class _FirPython(threading.Thread):
	"""Backup writer (without enigma2): same rotation as C++ thread, without fdatasync."""

	def __init__(self, coada):
		threading.Thread.__init__(self, name="HdsJurnal")
		self.daemon = True
		self.coada = coada
		self.pornite = set()

	def run(self):
		while True:
			componenta, rand = self.coada.get()
			try:
				self.scrie(componenta, rand)
			except Exception:
				pass
			self.coada.task_done()

	def scrie(self, componenta, rand):
		c = cale(componenta)
		try:
			os.makedirs(dosar(), exist_ok=True)
		except OSError:
			return
		try:
			marime = os.path.getsize(c)
		except OSError:
			marime = 0
		if marime >= ROTIRE_OCTETI:
			for v in range(FISIERE_VECHI, 1, -1):
				try:
					os.replace(cale(componenta, v - 1), cale(componenta, v))
				except OSError:
					pass
			try:
				os.replace(c, cale(componenta, 1))
			except OSError:
				pass
		with open(c, "a", encoding="utf-8") as f:
			if componenta not in self.pornite:
				self.pornite.add(componenta)
				f.write(formeaza(time.time(), INFO, "jurnal", "pornit: proces=python pid=%d" % os.getpid()) + "\n")
			f.write(rand + "\n")


def _inFirPython(componenta, rand):
	global _fir, _coada
	if not os.environ.get("HDS_JURNAL_DIR") and not os.path.isdir("/home/root"):
		return  # not the receiver (other module tests on PC): nothing written
	with _lacat:
		if _fir is None:
			import queue
			_coada = queue.Queue(maxsize=10000)
			_fir = _FirPython(_coada)
			_fir.start()
	try:
		_coada.put_nowait((componenta, rand))
	except Exception:
		pass


def scrie(componenta, nivel, modul, mesaj, canal=None):
	"""A line in hds-<component>.log. channel (dict or text) enters only at WARN and ERROR."""
	try:
		if not _NUME_BUN.match(componenta or ""):
			componenta = "diverse"
		if nivel not in NIVELURI:
			nivel = INFO
		text = "%s" % (mesaj if mesaj is not None else "")
		if canal and nivel != INFO:
			parte = textCanal(canal)
			if parte:
				text = "%s | %s" % (text, parte)
		text = curata(text)[:LUNGIME_MESAJ]
		modul = _modulBun(modul)
		c = _scriitorC()
		if c:
			c(componenta, nivel, modul, text)
		else:
			_inFirPython(componenta, formeaza(time.time(), nivel, modul, text))
	except Exception:
		pass


def info(componenta, modul, mesaj):
	scrie(componenta, INFO, modul, mesaj)


def avert(componenta, modul, mesaj, canal=None):
	scrie(componenta, AVERT, modul, mesaj, canal)


def eroare(componenta, modul, mesaj, canal=None):
	scrie(componenta, EROARE, modul, mesaj, canal)


def asteapta(timp_s=2.0):
	"""For tests: wait until the Python thread has written everything (with the C++ thread there is nothing to wait for here)."""
	if _coada is None:
		return True
	capat = time.time() + timp_s
	while time.time() < capat:
		if _coada.unfinished_tasks == 0:
			return True
		time.sleep(0.01)
	return False


class Frana(object):
	"""At most one line at pauza_s for lines that can repeat often; leave() -> (write?, how many were skipped)."""

	def __init__(self, pauza_s):
		self.pauza_s = pauza_s
		self.ultim = None
		self.sarite = 0

	def lasa(self):
		acum = time.monotonic()
		if self.ultim is not None and acum - self.ultim < self.pauza_s:
			self.sarite += 1
			return False, self.sarite
		sarite, self.sarite, self.ultim = self.sarite, 0, acum
		return True, sarite


def cronometru():
	"""Monotonic clock in ms (for step times)."""
	return int(time.monotonic() * 1000)


def coada(componenta, randuri=40):
	"""Last lines of the log (from .log and, if insufficient, from .log.1): list of texts."""
	rez = []
	for c in (cale(componenta), cale(componenta, 1)):
		try:
			with open(c, "rb") as f:
				f.seek(0, 2)
				n = f.tell()
				f.seek(max(0, n - 64 * 1024))
				bucati = f.read().decode("utf-8", "replace").splitlines()
		except (IOError, OSError):
			bucati = []
		rez = bucati + rez
		if len(rez) >= randuri:
			break
	return rez[-randuri:]


# ------------------------------------------------------------------ channel helpers (only on failures)

def canalDinReferinta(ref, nume=None):
	"""Channel data for a failure line, from a service reference (eServiceReference or text)."""
	try:
		text = ref.toString() if hasattr(ref, "toString") else "%s" % ref
	except Exception:
		text = ""
	parti = text.split(":")
	canal = {"ref": text}
	if nume:
		canal["nume"] = nume
	try:
		if len(parti) > 6 and parti[0] == "1":
			canal["sid"] = "0x%x" % int(parti[3], 16)
			ns = int(parti[6], 16)
			poz = (ns >> 16) & 0xFFFF
			if poz in (0xEEEE, 0xFFFF):
				canal["poz"] = "terestru" if poz == 0xEEEE else "cablu"
			elif poz:
				canal["poz"] = ("%.1fE" % (poz / 10.0)) if poz <= 1800 else ("%.1fW" % ((3600 - poz) / 10.0))
	except (ValueError, IndexError):
		pass
	return canal
