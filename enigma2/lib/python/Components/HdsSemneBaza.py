# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HDSatelit: the "$" sign in the channel list also takes what the channel database knows (Components/HdsBazaCanale.py, group
# "ca", position 0: 1 = encrypted), filled by switching and by "Detailed scan" (request from 02.11.2026: detailed scans already say
# which channels are coded). Measured on the test receiver at 0.6.21: the database knew 4616 coded channels, the list showed "$" at 1094.
#
# At boot (a single pass, at PORNIRE_S after session, on enigma2 thread) the dxIsScrambledPMT flag (1024, lib/dvb/idvb.h)
# is set on services in lamedb that the database knows are coded and which have neither the flag nor CAIDs (C:):
# listboxservice.cpp draws it as "$", according to the "Channel list signs" setting. The flag reaches lamedb at the next
# list save (f:400), in the format read by other images too. The database does not change and no channel is removed; a channel
# that the database knows is FTA does not lose the sign put by search or PMT.

from __future__ import absolute_import

import json
import os
import re
import time

try:
	from Components.HdsListeText import text_lista
except ImportError:
	from HdsListeText import text_lista

STEAG_CODAT = 1024
PORNIRE_S = 30
CALE_LAMEDB = "/etc/enigma2/lamedb"
_RE_STEAGURI = re.compile(r"(?:^|,)f:([0-9a-fA-F]+)")


def _cale_baza():
	from Components import HdsBazaCanale
	return HdsBazaCanale.CALE


def _cheie(parti):
	"""(sid, ns, tsid, onid) as numbers -> database key, "sid:ns:tsid:onid" hex without leading zeros."""
	return "%x:%x:%x:%x" % tuple(parti)


def chei_codate(cale=None):
	"""Keys of channels the database knows are encrypted (ca group, position 0 = 1). Corrupted lines are skipped."""
	rez = set()
	try:
		f = open(cale or _cale_baza(), "r")
	except (IOError, OSError):
		return rez
	with f:
		for rand in f:
			if '"ca"' not in rand or '"k"' not in rand:
				continue
			try:
				r = json.loads(rand)
			except ValueError:
				continue
			ca = r.get("ca")
			k = r.get("k")
			if not isinstance(k, str) or not isinstance(ca, list) or not ca:
				continue
			if ca[0] == 1:
				rez.add(k.lower())
	return rez


def servicii_lamedb(cale=CALE_LAMEDB):
	"""(sid, ns, tsid, onid, type, signed) for each service in lamedb (version 4); signed = already has CAIDs (C:) or flag
	1024, so "$" is visible even without the database. In the key, the first four fields are hex, type is DECIMAL
	(lib/dvb/db.cpp: "%x:%x:%x:%x:%d:%d"; 25 = H.264 HD, in reference 19)."""
	try:
		f = open(cale, "rb")
	except (IOError, OSError):
		return
	with f:
		text = text_lista(f.read()).replace("\r\n", "\n").replace("\r", "\n")
		linii = text.split("\n")
	try:
		i = linii.index("services") + 1
	except ValueError:
		return
	while i + 2 < len(linii) and linii[i].strip() != "end":
		cheie, parametri = linii[i].strip(), linii[i + 2]
		i += 3
		parti = cheie.split(":")
		if len(parti) < 5:
			continue
		try:
			sid, ns, tsid, onid = [int(p, 16) for p in parti[:4]]
			tip = int(parti[4], 10)
		except ValueError:
			continue
		m = _RE_STEAGURI.search(parametri)
		semnat = "C:" in parametri or bool(m and int(m.group(1), 16) & STEAG_CODAT)
		yield sid, ns, tsid, onid, tip, semnat


def de_marcat(cale_baza=None, cale_lamedb=CALE_LAMEDB):
	"""References of services to be marked: encrypted in database, without "$" in the list."""
	codate = chei_codate(cale_baza)
	if not codate:
		return []
	rez = []
	for sid, ns, tsid, onid, tip, semnat in servicii_lamedb(cale_lamedb):
		if not semnat and _cheie((sid, ns, tsid, onid)) in codate:
			rez.append("1:0:%X:%X:%X:%X:%X:0:0:0:" % (tip, sid, tsid, onid, ns))
	return rez


def marcheaza(cale_baza=None, cale_lamedb=CALE_LAMEDB, refs=None):
	"""Set flag 1024 on marked services (refs, if already given), in the memory list. -> count."""
	from enigma import eDVBDB, eServiceReference
	db = eDVBDB.getInstance()
	n = 0
	for ref in (de_marcat(cale_baza, cale_lamedb) if refs is None else refs):
		if db.addFlag(eServiceReference(ref), STEAG_CODAT) == 0:
			n += 1
	return n


# Reading the database and lamedb (~1.5 s on V20 with 9578 channels) runs on a separate thread, so the interface does not hang; flags are
# set by the enigma2 thread (eDVBDB is not touched from another thread), when the result is ready (a timer that checks once per second).
_stare = {"refs": None, "eroare": None}
_timer = []


def _citeste():
	try:
		if os.name == 'posix':
			from Tools.HdsProcesLent import ruleaza
			_stare["refs"] = ruleaza('Components.HdsSemneBaza', {}, timeout=180)
		else:
			_stare["refs"] = de_marcat()
	except Exception as e:
		_stare["eroare"] = e
		_stare["refs"] = []


def _verifica():
	if _stare["refs"] is None:
		return
	if _stare.get('gata'):
		_timer[-1].stop()
		return
	if _stare["eroare"] is not None:
		_timer[-1].stop()
		_jurnal("citirea bazei canalelor: %s" % _stare["eroare"], eroare=True)
		return
	from Tools.HdsRaspunsTaste import cedeaza_interfata
	if cedeaza_interfata(_timer[-1], fundal=True):
		return
	try:
		from enigma import eDVBDB, eServiceReference
		if 'iterator' not in _stare:
			_stare['iterator'] = iter(_stare['refs'])
			_stare['n'] = 0
		inceput = time.monotonic()
		db = eDVBDB.getInstance()
		for _ in range(8):
			ref = next(_stare['iterator'])
			if db.addFlag(eServiceReference(ref), STEAG_CODAT) == 0:
				_stare['n'] += 1
			if time.monotonic() - inceput >= .002:
				break
		_timer[-1].start(4, True)
	except StopIteration:
		_timer[-1].stop()
		_stare['gata'] = True
		_jurnal("canale codate marcate din baza canalelor: %d" % _stare['n'])
	except Exception as e:
		_timer[-1].stop()
		_jurnal("marcarea din baza canalelor: %s" % e, eroare=True)


def _jurnal(mesaj, eroare=False):
	"""On console and in /home/root/logs/hds-zap.log (Components/HdsJurnal.py), so the result can be seen
	remotely."""
	print("[HdsSemneBaza] %s" % mesaj)
	try:
		from Components import HdsJurnal
		(HdsJurnal.avert if eroare else HdsJurnal.info)("zap", "semne", mesaj)
	except Exception:
		pass


def _incepe():
	import threading
	from enigma import eTimer
	from Tools.HdsFirFundal import FirFundal
	def lucreaza():
		try:
			os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
		except (AttributeError, OSError):
			pass
		_citeste()
	t = FirFundal(target=lucreaza, name="HdsSemneBaza")
	t.start()
	v = eTimer()
	v.callback.append(_verifica)
	v.start(1000, False)
	# startup timer remains in the list: it is currently running this function and is not released from its own call
	_timer.append(v)


def porneste():
	"""From mytest.py, after session startup: a single pass, at PORNIRE_S seconds."""
	from enigma import eTimer
	t = eTimer()
	t.callback.append(_incepe)
	t.start(PORNIRE_S * 1000, True)
	_timer[:] = [t]


if __name__ == '__main__':
	import sys
	if sys.argv[1:] != ['--hds-proces']:
		raise SystemExit(2)
	json.loads(sys.stdin.buffer.read(32769))
	refs = de_marcat()
	for i in range(0, len(refs), 128):
		sys.stdout.write(json.dumps(refs[i:i+128], ensure_ascii=True)+'\n')
	if not refs:
		sys.stdout.write('[]\n')
