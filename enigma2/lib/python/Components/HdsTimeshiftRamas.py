# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""LOT2212C (AS1431, novaler4kse 0.8.0): the timeshift buffers left on a stick or disk by an interface that did not end by
itself (power cut, watchdog). Nobody plays them again and nobody removed them: 2.2 GB of a stick of 7.3 GB, and from then on
every timeshift was refused ("less than 1GB free").

curata(): on a thread of its own, once the interface has been up for a minute and after a stick was mounted. Only names the
service makes (servicedvb.cpp: mkstemp "timeshift.XXXXXX", ".del" from the eraser of 0.8.1 and older) with their helper files,
only in the timeshift folders of a disk of this receiver (a buffer on a network share may belong to another one), only what no
program has open and nobody writes. The file imports nothing from enigma2 when it is loaded."""
import os
import re
import stat
import threading
import time

NUME = re.compile(r"(timeshift\.[A-Za-z0-9]{6})((?:\.(?:ap|sc|cuts|meta|eit|del))*)$")
DUPA_PORNIRE_MS = 60000
CRESTE_S = 5		# a buffer in use grows all the time; one written by another receiver through NFS is not seen in /proc
DOSAR_INTARZIAT = "hds-intarziat"		# Components/HdsImagineIntarziata.DOSAR
_fir = [None]
_ceas = [None]


def _jurnal(text):
	try:
		from Components import HdsJurnal
		HdsJurnal.info("discuri", "timeshift", text)
	except ImportError:
		print("[HdsTimeshiftRamas] %s" % text)


def deschise(pid, proc="/proc"):
	"""{(device, inode): path} of the timeshift files this program has open: the same file has the same pair under every
	mount point of the stick"""
	r = {}
	dosar = os.path.join(proc, pid, "fd")
	try:
		fduri = os.listdir(dosar)
	except OSError:		# the program ended meanwhile
		return r
	for fd in fduri:
		cale = os.path.join(dosar, fd)
		try:
			tinta = os.readlink(cale)
			if "timeshift." in tinta:
				s = os.stat(cale)
				r[s.st_dev, s.st_ino] = tinta
		except OSError:
			pass
	return r


def alNostru(proc="/proc"):
	"""the path of the buffer this interface writes now, "" when none"""
	for cale in deschise("self", proc).values():
		m = NUME.match(os.path.basename(cale))
		if m and not m.group(2):
			return cale
	return ""


def _eTampon(cale):
	"""a stream starts with 0x47; what a power cut left unwritten is empty or zero"""
	with open(cale, "rb") as f:
		return f.read(1) in (b"", b"\x47", b"\x00")


def _semn(cale):
	try:
		s = os.lstat(cale)
		return s.st_size, s.st_mtime_ns
	except OSError:
		return None


def peDiscLocal(cale):
	"""the folder is on a disk of this receiver"""
	from Components import HdsStocare
	m = HdsStocare.montarePentru(cale)
	return bool(m) and m[2].startswith("/dev/")


def sterge(dosare, proc="/proc", creste_s=CRESTE_S):
	"""[(path, bytes)] removed. The names are read before the open files: a buffer started meanwhile is not in the list."""
	gasite = []
	for dosar in dosare:
		for d in (dosar, os.path.join(dosar, DOSAR_INTARZIAT)):
			try:
				gasite += [(os.path.join(d, n), NUME.match(n), _semn(os.path.join(d, n))) for n in os.listdir(d) if NUME.match(n)]
			except OSError:
				pass
	if not gasite:
		return []
	time.sleep(creste_s)
	folosite = {}
	for pid in os.listdir(proc):		# an error here ends everything: without the open files nothing is removed
		if pid.isdigit():
			folosite.update(deschise(pid, proc))
	sterse = []
	for cale, m, semn in sorted(gasite, key=lambda x: x[0]):		# the buffer comes before its helper files
		try:
			s = os.lstat(cale)
			if not stat.S_ISREG(s.st_mode) or (s.st_dev, s.st_ino) in folosite or _semn(cale) != semn:
				continue
			if m.group(2) in ("", ".del"):
				if not _eTampon(cale):
					continue
			elif os.path.exists(os.path.join(os.path.dirname(cale), m.group(1))):
				continue		# the helper of a buffer that stays
			os.unlink(cale)
			sterse.append((cale, s.st_size))
		except OSError:
			pass
	return sterse


def _dosare():
	"""the timeshift folder of the person and the others allowed (HdsStocare.locPornireTimeshift may take one of them)"""
	from Components.config import config
	r = [config.usage.timeshift_path.value]
	# the plain list: .value would look at every mounted disk, on the main loop
	r += [x[0] for x in getattr(getattr(config.usage, "allowed_timeshift_paths", None), "locations", ())]
	return [d for d in dict.fromkeys(r) if isinstance(d, str) and d.startswith("/")]


def _lucru(dosare):
	try:
		for cale, octeti in sterge([d for d in dosare if peDiscLocal(d)]):
			_jurnal("sters %s, ramas de la o oprire brusca a interfetei (%d MB)" % (cale, octeti >> 20))
	except Exception as e:
		_jurnal("curatarea a cazut: %s: %s" % (e.__class__.__name__, e))


def curata():
	"""on a thread: removing 2 GB took 47 s on the stick of AS1431"""
	if _fir[0] is not None and _fir[0].is_alive():
		return
	try:
		_fir[0] = threading.Thread(target=_lucru, args=(_dosare(),), name="HdsTimeshiftRam", daemon=True)
		_fir[0].start()
	except Exception as e:
		_jurnal("curatarea nu a pornit: %s: %s" % (e.__class__.__name__, e))


def porneste():
	"""from the start of the session (Plugins/SystemPlugins/Hotplug)"""
	if _ceas[0] is None:
		from enigma import eTimer
		_ceas[0] = eTimer()
		_ceas[0].callback.append(curata)
		_ceas[0].start(DUPA_PORNIRE_MS, True)
