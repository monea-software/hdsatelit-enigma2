# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Space of mounted systems, measured in the background; no statvfs on the interface thread."""
import os
import queue
import re
import threading
import time

FELURI = frozenset(("Flash", "HDD", "USB", "Net"))
VALABIL = 10.0
_coada = queue.Queue(maxsize=16)
_lacat = threading.Lock()
_cache = {}
_asteapta = set()
_fire = []
_cai_in_lucru = set()
_RETEA = frozenset(("nfs", "nfs4", "cifs", "smb3", "sshfs", "fuse.sshfs"))


def _cale(text):
	return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), text)


def montari():
	rez = []
	try:
		with open("/proc/mounts") as fisier:
			text = fisier.read(131072)
		for rand in text.splitlines()[:1024]:
			parti = rand.split()
			if len(parti) >= 3:
				rez.append((_cale(parti[0]), _cale(parti[1]), parti[2]))
	except OSError:
		pass
	return rez


def _usb(dispozitiv):
	nume = os.path.basename(dispozitiv)
	if not re.fullmatch(r"sd[a-z]+[0-9]*", nume):
		return None
	try:
		with open("/sys/block/%s/removable" % nume.rstrip("0123456789")) as fisier:
			return fisier.read(16).strip() == "1"
	except OSError:
		return None


def alege(fel, date):
	if fel == "Flash":
		return "/"
	if fel == "Net":
		cai = [p for _d, p, fs in date if fs in _RETEA and p.startswith(("/media/", "/mnt/", "/autofs/"))]
		return sorted(cai)[0] if cai else None
	preferat = {"HDD": "/media/hdd", "USB": "/media/usb"}.get(fel)
	for _d, punct, fs in date:
		if punct == preferat and (fel == "HDD" or fs not in _RETEA):
			return punct
	for dispozitiv, punct, fs in date:
		if not punct.startswith("/media/") or fs in _RETEA:
			continue
		detasabil = _usb(dispozitiv)
		if detasabil is not None and detasabil == (fel == "USB"):
			return punct
	return None


def masoara(fel):
	cale = alege(fel, montari())
	if cale is None:
		return None
	with _lacat:
		if cale in _cai_in_lucru:
			return None
		_cai_in_lucru.add(cale)
	try:
		s = os.statvfs(cale)
		bloc = s.f_frsize or s.f_bsize
		total = bloc * s.f_blocks
		if total <= 0 or bloc <= 0:
			return None
		liber = max(0, min(total, bloc * s.f_bavail))
		folosit = total - liber
		return {"cale": cale, "total": total, "liber": liber, "folosit": folosit, "procent": folosit * 100 // total}
	except (OSError, ValueError, OverflowError):
		return None
	finally:
		with _lacat:
			_cai_in_lucru.discard(cale)


def _lucrator():
	while True:
		fel = _coada.get()
		try:
			try:
				date = masoara(fel)
			except Exception:
				date = None
			with _lacat:
				_cache[fel] = time.monotonic(), date
				_asteapta.discard(fel)
		finally:
			_coada.task_done()


def instantaneu(fel):
	"""None until the first measurement; an expired result remains readable while the new one comes."""
	if fel not in FELURI:
		return None
	with _lacat:
		vechi = _cache.get(fel)
		if (vechi is None or time.monotonic() - vechi[0] >= VALABIL) and fel not in _asteapta:
			_asteapta.add(fel)
			if not _fire:
				for n in range(2):
					fir = threading.Thread(target=_lucrator, name="HdsSpatiuTema%d" % n, daemon=True)
					_fire.append(fir)
					fir.start()
			_coada.put_nowait(fel)
		return dict(vechi[1]) if vechi is not None and vechi[1] is not None else None
