# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Files that change often and must survive a restart: the live copy in RAM, the flash copy rarely (FLH2112A).

scrie(path, data) puts the new content in a RAM file (/tmp) and writes the real file at most once per INTERVAL_S, only when its
content differs; goleste() writes what is waiting. la_iesire() is for the interface exit (mytest.py). While a RAM copy exists it is the newer one,
so readers open cale_vie(path). A copy left in RAM by an interface that crashed is used and written by the next run. A
power cut loses at most the last INTERVAL_S: only for data that rebuilds itself, never for settings, channels, timers or
film positions.
"""
import os
import threading

DOSAR = "/tmp/hds-flash-rar"
RADACINI = ("/etc/enigma2/",)
INTERVAL_S = 900.0

_lacat = threading.RLock()
_asteapta = {}      # path -> (signature of the flash file when the RAM copy was started, pattern that does not count)
_ceas = None


def potrivit(cale):
	"""Only files on flash of the receiver itself; elsewhere (tests, emulator folders) the caller writes directly."""
	return cale.startswith(RADACINI) and os.path.isdir(os.path.dirname(DOSAR))


def _in_ram(cale):
	return os.path.join(DOSAR, cale.strip("/").replace("/", "%"))


def cale_vie(cale):
	if not potrivit(cale):
		return cale
	ram = _in_ram(cale)
	return ram if os.path.exists(ram) else cale


def _semn(cale):
	try:
		s = os.stat(cale)
	except OSError:
		return None
	return s.st_mtime_ns, s.st_size, s.st_ino


def _atomic(cale, date, fsync):
	nou = "%s.nou.%d" % (cale, os.getpid())
	try:
		with open(nou, "wb") as f:
			f.write(date)
			if fsync:
				f.flush()
				os.fsync(f.fileno())
		os.replace(nou, cale)
	except BaseException:
		try:
			os.unlink(nou)
		except OSError:
			pass
		raise


def scrie(cale, date, fara=None):
	"""`date`: bytes. `fara`: compiled pattern of what alone does not deserve a write on flash (the time of the last check);
	the RAM copy then stays the newer one until the exit. Without room in RAM the real file is written, as before. Throws
	only what the real write throws."""
	with _lacat:
		try:
			os.makedirs(DOSAR, exist_ok=True)
			_atomic(_in_ram(cale), date, False)
		except OSError:
			_asteapta.pop(cale, None)
			_sterge(_in_ram(cale))
			_atomic(cale, date, True)
			return
		_asteapta[cale] = (_asteapta[cale][0] if cale in _asteapta else _semn(cale), fara)
		_programeaza()


def _programeaza():
	global _ceas
	if _ceas is None:
		_ceas = threading.Timer(INTERVAL_S, _la_termen)
		_ceas.daemon = True
		_ceas.name = "HdsFlashRar"
		_ceas.start()


def _la_termen():
	global _ceas
	with _lacat:
		_ceas = None
	goleste()


def _sterge(cale):
	try:
		os.unlink(cale)
	except OSError:
		pass


def ramase():
	"""Copies left in RAM by a run that did not end cleanly: they wait for the same writing. -> their number."""
	try:
		nume = [x for x in os.listdir(DOSAR) if ".nou." not in x]
	except OSError:
		return 0
	with _lacat:
		for x in nume:
			cale = "/" + x.replace("%", "/")
			if potrivit(cale):
				_asteapta.setdefault(cale, (_semn(cale), None))
		if _asteapta:
			_programeaza()
	return len(nume)


def la_iesire():
	"""Interface exit: what waits is written and no RAM copy stays (a restored settings copy must not be hidden by one)."""
	n = goleste()
	with _lacat:
		try:
			for x in os.listdir(DOSAR):
				if "/" + x.replace("%", "/") not in _asteapta:
					_sterge(os.path.join(DOSAR, x))
		except OSError:
			pass
	return n


def goleste():
	"""Writes on flash what waits in RAM. -> number of files written."""
	n = 0
	with _lacat:
		for cale, (semn, fara) in list(_asteapta.items()):
			ram = _in_ram(cale)
			try:
				with open(ram, "rb") as f:
					date = f.read()
				if _semn(cale) == semn:
					try:
						with open(cale, "rb") as f:
							vechi = f.read()
						la_fel = vechi == date
						if not la_fel and fara is not None and fara.sub(b"", vechi) == fara.sub(b"", date):
							_asteapta.pop(cale, None)
							continue
					except OSError:
						la_fel = False
					if not la_fel:
						_atomic(cale, date, True)
						n += 1
				# else: replaced meanwhile from outside (a restored copy): that one stays
			except FileNotFoundError:
				pass
			except OSError as e:
				print("[HdsFlashRar] %s: %s" % (cale, e))
				continue
			_sterge(ram)
			_asteapta.pop(cale, None)
		if _asteapta:
			_programeaza()
	return n
