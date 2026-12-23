# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Occupancy of linuxrootfs locations on the common partition, measured only in the background.

Uses the additional mount of the active partition from HdsPornireMultipla. Does not mount
other disks and does not write to image locations. du -x does not enter nested mounts.
"""
import os
import re
import subprocess
import threading
import time

_lock = threading.Lock()
_ultima = None
_ocupat = False
_cand = 0.0


def citeste(P=None, ruleaza=None):
	if P is None:
		from Components import HdsPornireMultipla as P
	cmd = P.parametri(P.linieComanda())
	dev, sub = cmd.get("root", ""), cmd.get("rootsubdir", "")
	if not re.fullmatch(r"/dev/mmcblk[0-9]+p[0-9]+", dev) or not re.fullmatch(r"linuxrootfs[0-9]+", sub):
		return {"comuna": False, "locuri": []}
	dosar, demonteaza = P._monteazaReal(dev, "ext4")
	if not dosar:
		return {"comuna": True, "locuri": [], "eroare": True}
	rez = []
	try:
		with os.scandir(dosar) as intrari:
			locuri = sorted((e.name for e in intrari if re.fullmatch(r"linuxrootfs[0-9]+", e.name) and
				e.is_dir(follow_symlinks=False)), key=lambda n: int(n[11:]))
		for nume in locuri:
			cale = os.path.join(dosar, nume)
			if not os.path.isdir(os.path.join(cale, "etc")):
				continue
			rand = {"loc": int(nume[11:]), "acum": nume == sub, "octeti": None}
			try:
				r = (ruleaza or subprocess.run)(["du", "-xsk", "--", cale], stdout=subprocess.PIPE,
					stderr=subprocess.PIPE, timeout=30, check=False)
				if r.returncode == 0:
					marime = int(r.stdout.split(None, 1)[0])
					if marime >= 0:
						rand["octeti"] = marime * 1024
			except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
				pass
			rez.append(rand)
	finally:
		if demonteaza:
			demonteaza()
	return {"comuna": True, "locuri": rez}


def _fir():
	global _ultima, _ocupat, _cand
	try:
		rez = citeste()
	except Exception:
		rez = {"comuna": True, "locuri": [], "eroare": True}
	with _lock:
		_ultima, _ocupat, _cand = rez, False, time.monotonic()


def stare():
	"""Snapshot from memory; the first request starts a single read, the next one after five minutes."""
	global _ocupat
	with _lock:
		if not _ocupat and (_ultima is None or time.monotonic() - _cand > 300):
			_ocupat = True
			try:
				threading.Thread(target=_fir, name="hds-ocupare-locuri", daemon=True).start()
			except Exception:
				_ocupat = False
		return dict(_ultima or {}, ocupat=_ocupat)
