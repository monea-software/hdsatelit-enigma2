# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLamedbSalvare.py: channel list (/etc/enigma2/lamedb) is also written at standby entry, not just at clean
# interface exit.
#
# Why: for each watched channel, enigma2 remembers in memory the PIDs from PMT (image, sound, PCR, teletext, image
# type) and CAIDs ("c:" and "C:" rows from lamedb). At the next zap on that channel the decoder starts from them,
# without waiting for PAT and PMT (lib/dvb/pmt.cpp, channelStateChanged). The file was written only at clean exit
# (main/enigma.cpp, ~eMain) and after a scan (eDVBDB::flush): after a crash, a watchdog reboot or a power cut,
# everything learned since the last clean exit was lost, and the first zap on each channel waited for PAT and
# PMT again.
# How:
# - at standby entry (config.misc.standbyCounter), after INTARZIERE_S seconds, only if the receiver is still in standby
#   (woken up in the meantime: it is left for the next standby);
# - enigma2 writes the list from memory first to /tmp (eDVBDB.saveServicelist(path): in memory, not on eMMC); if it matches
#   the lamedb on disk, nothing is written to disk;
# - written only when transponders and services (keys and names) are the same in memory and on disk,
#   and differences are only in data rows (cached PIDs, CAIDs, flags, provider). Otherwise, someone
#   changed the file on disk without reloading it yet (an import, a list written in the background before
#   reload) and memory would corrupt it: leave as before, for clean exit;
# - among data rows, only cached PIDs ("c:" tokens) trigger writing. The CAID list ("C:") changes itself
#   without any new PID: on load, its order is reversed (db.cpp uses push_front, so the first standby
#   after each interface start would rewrite the whole file), and its length changes from PMT to SDT and
#   back. When only CAIDs, flags, or provider differ, it is not written ("no new PIDs"); when PIDs differ,
#   the whole list from memory is written, so the others are included then;
# - writing: lamedb.new next to lamedb, fsync, then os.replace over lamedb (file is either complete or the old one);
# - saveServicelist stops enigma2 (eFatal) when it cannot open the file, so free space is checked beforehand
#   and the file from /tmp is opened here; the list in memory must end with the format's end row.
# The module imports nothing from enigma on load (PC tests).

import os

CALE = "/etc/enigma2/lamedb"
TEMPORAR = "/tmp/hds-lamedb-memorie"
INTARZIERE_S = 5
ANTET = b"eDVB services /4/"
SFARSIT = b"end\nHave a lot of bugs!"
REZERVA_OCTETI = 1024 * 1024

_stare = {"standby": False, "ceas": None}


def _jurnal(text):
	print("[HdsLamedbSalvare] %s" % text)


def desparte(date):
	"""(transponders, services) from a lamedb in format 4 (bytes): transponders = set of keys, services = {key:
	name}. None if not understood (different format, truncated file)."""
	rez = _parcurge(date)
	if rez is None:
		return None
	tp, sv = rez
	return tp, dict((cheie, nume) for cheie, (nume, _date) in sv.items())


def pid_uri(date):
	"""{service key: set of "c:" tokens (cached PIDs)} from a lamedb in format 4 (bytes). None if not
	understood. The rest of the data row ("C:", "f:", "p:") is not included."""
	rez = _parcurge(date)
	if rez is None:
		return None
	return dict((cheie, _pid(rand)) for cheie, (_nume, rand) in rez[1].items())


def _parcurge(date):
	"""(set of transponder keys, {service key: (name, data row)}); None if not understood."""
	randuri = date.replace(b"\r", b"").split(b"\n")
	if not randuri or randuri[0].strip() != ANTET or len(randuri) < 2 or randuri[1] != b"transponders":
		return None
	n = len(randuri)
	i = 2
	tp = set()
	while i < n and randuri[i] != b"end":
		tp.add(randuri[i])
		i += 1
		while i < n and randuri[i] != b"/":
			i += 1
		if i >= n:
			return None
		i += 1
	if i + 1 >= n or randuri[i + 1] != b"services":
		return None
	i += 2
	sv = {}
	while i < n and randuri[i] != b"end":
		if i + 2 >= n:
			return None
		sv[randuri[i]] = (randuri[i + 1], randuri[i + 2])
		i += 3
	if i >= n:
		return None
	return tp, sv


def compara(disc, memorie):
	"""What would change on disk: "same" (same bytes), "data" (new or changed cached PIDs, so it writes),
	"no new PIDs" (only CAIDs, their order, flags, or provider differ: no write), "structure"
	(other transponders, other services, or other names: no write), "not understood"."""
	if disc == memorie:
		return "la fel"
	a = _parcurge(disc)
	b = _parcurge(memorie)
	if a is None or b is None:
		return "nu se intelege"
	if a[0] != b[0] or len(a[1]) != len(b[1]):
		return "structura"
	pid_nou = False
	for cheie, (nume, rand) in a[1].items():
		alt = b[1].get(cheie)
		if alt is None or alt[0] != nume:
			return "structura"
		if not pid_nou and alt[1] != rand and _pid(alt[1]) != _pid(rand):
			pid_nou = True
	return "date" if pid_nou else "fara PID-uri noi"


def _pid(rand):
	""""c:" tokens of a data row (cached PIDs), as a set."""
	return frozenset(j for j in rand.split(b",") if j.startswith(b"c:"))


def _loc_liber(dosar):
	"""Free bytes in the folder; None when they cannot be determined (then the file opening below decides)."""
	try:
		st = os.statvfs(dosar)
		return st.f_bavail * st.f_frsize
	except (OSError, AttributeError):
		return None


def _scrie_sigur(cale, date):
	"""path.new, fsync, os.replace over path; folder with fsync if possible. Raise on error (path.new deleted)."""
	nou = cale + ".nou"
	try:
		with open(nou, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
	except Exception:
		try:
			os.remove(nou)
		except OSError:
			pass
		raise
	try:
		fd = os.open(os.path.dirname(cale) or ".", os.O_RDONLY)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)
	except (OSError, AttributeError):
		pass


def salveaza(db=None, cale=CALE, temporar=TEMPORAR):
	"""List from memory to disk, if cached PIDs changed and only data rows. -> "written", "same", "no
	new PIDs", or the reason why it was not written. Does not raise."""
	try:
		if db is None:
			from enigma import eDVBDB
			db = eDVBDB.getInstance()
		if db is None:
			return "fara lista"
		try:
			marime = os.path.getsize(cale)
		except OSError:
			return "fara lamedb pe disc"
		nevoie = 2 * marime + REZERVA_OCTETI
		for dosar in (os.path.dirname(temporar) or ".", os.path.dirname(cale) or "."):
			liber = _loc_liber(dosar)
			if liber is not None and liber < nevoie:
				return "loc putin"
		# The fopen in saveServicelist must not fail (eFatal): the file is created here first.
		with open(temporar, "wb"):
			pass
		try:
			db.saveServicelist(temporar)
			with open(temporar, "rb") as f:
				memorie = f.read()
		finally:
			try:
				os.remove(temporar)
			except OSError:
				pass
		if not memorie.startswith(ANTET) or not memorie.rstrip(b"\n").endswith(SFARSIT):
			return "lista din memorie neterminata"
		with open(cale, "rb") as f:
			disc = f.read()
		fel = compara(disc, memorie)
		if fel != "date":
			return fel
		_scrie_sigur(cale, memorie)
		return "scris"
	except Exception as e:
		return "eroare: %r" % (e,)


def _laCeas():
	try:
		from Screens import Standby
		if getattr(Standby, "inStandby", None) is None:
			_jurnal("receptorul s-a trezit, lista ramane pentru urmatorul standby")
			return
	except Exception:
		pass
	_jurnal("lista de canale la standby: %s" % salveaza())


def _laStandby(element=None):
	# config.misc.standbyCounter increases at each standby entry; writing comes after INTARZIERE_S seconds,
	# when standby has ended (service stopped, screen off)
	ceas = _stare.get("ceas")
	if ceas is None:
		_laCeas()
		return
	ceas.start(INTARZIERE_S * 1000, True)


def porneste():
	"""Writing the channel list on standby entry. Called once, from mytest.py."""
	try:
		from enigma import eTimer
		if _stare["ceas"] is None:
			ceas = eTimer()
			ceas.callback.append(_laCeas)
			_stare["ceas"] = ceas
	except Exception as e:
		_jurnal("ceasul: %r" % (e,))
	try:
		from Components.config import config
		if not _stare["standby"]:
			config.misc.standbyCounter.addNotifier(_laStandby, initial_call=False)
			_stare["standby"] = True
	except Exception as e:
		_jurnal("standby: %r" % (e,))
