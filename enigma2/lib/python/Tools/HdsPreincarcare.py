# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Files read at interface boot, loaded into kernel memory before the interface thread requests them.

PRN0712A (07.12.2026): in receiver logs from 06-07.12 (2050 rows of "main thread busy" in the first 240 s, 172 of
receivers, 31 of models) the top frame was reading and searching for import files (get_data, _path_stat, isfile, isdir,
exists) in ~4000 within those 19000 seconds: after current or a receiver reboot, the interface thread read ~1100 modules
one by one from flash. On SF8008, with file memory cleared, the API responded at 33,7 s from process start,
compared to 16-21 s with it full; the processor used by the interface thread was the same, so the difference is
disk wait.

The interface writes once, after the boot gate, the list of imported module files in import order (scrieLista). On the next
boot enigma2.sh starts this file as a separate background process with low priority (so without the Python interface lock),
while the shell and C++ part are still working: it reads the files from the list so the kernel has them in memory when the
import requests them. Without the list, with a corrupted list, or with missing files, nothing else happens; the list
does not change what is imported or the order.
"""
import os
import sys

LISTA = "/etc/enigma2/hds-pornire-fisiere.txt"
MAX_FISIERE = 4000
MAX_OCTETI = 48 * 1024 * 1024
MAX_LISTE = 6 * 1024 * 1024
MAX_BUCHETE = 128
BUCATA = 256 * 1024
FEREASTRA = 128 * 1024          # Default read_ahead_kb: how much a posix_fadvise(WILLNEED) brings on 4.4 kernels
SCHIMBARI_MINIME = 20          # list is rewritten only when it differs by this many files (flash is not written at every boot)
EXTENSII = (".pyc", ".py", ".so")


def caiModule(module=None):
	"""Memory only (no system calls, so short on the interface thread): (cached, origin) of modules, in the order
	they entered sys.modules."""
	rez = []
	for modul in list((sys.modules if module is None else module).values()):
		spec = getattr(modul, "__spec__", None)
		if spec is not None:
			rez.append((getattr(spec, "cached", None), getattr(spec, "origin", None)))
	return rez


def _fisierulCitit(cai):
	"""The file the import read: bytecode if it exists, otherwise source or native extension."""
	for cale in cai:
		if isinstance(cale, str) and cale.startswith("/") and cale.endswith(EXTENSII) and "\n" not in cale \
				and os.path.isfile(cale):
			return cale
	return None


def fisiereModule(module=None, cai=None):
	"""Imported module files, in import order, no duplicates (with system calls: not on the interface thread)."""
	rez, vazute = [], set()
	for pereche in (caiModule(module) if cai is None else cai):
		try:
			cale = _fisierulCitit(pereche)
		except Exception:
			cale = None
		if cale and cale not in vazute:
			vazute.add(cale)
			rez.append(cale)
			if len(rez) >= MAX_FISIERE:
				break
	return rez


def citesteLista(cale=LISTA):
	try:
		with open(cale, encoding="utf-8") as f:
			return [r for r in f.read().split("\n") if r.startswith("/")][:MAX_FISIERE]
	except (OSError, UnicodeError):
		return []


def scrieLista(cale=LISTA, module=None, fir=True):
	"""From the gate queue (on the interface thread): takes imported module paths from memory so far, and a short thread handles file
	verification and writing. On SF8008 .134 the ~1600 stats done on the interface thread, with threads started by the queue taking
	the lock between them, held it for 1,6 s. thread=False: everything here (probes). Returns True when written (thread=False) or
	when the thread started."""
	cai = caiModule(module)
	if not fir:
		return _scrie(cale, cai)
	try:
		import threading
		t = threading.Thread(target=_scrie, args=(cale, cai), name="HdsPreincarcare")
		t.daemon = True
		t.start()
		return True
	except Exception as e:
		print("[HdsPreincarcare] lista pornirii nescrisa: %s" % e)
		return False


def _scrie(cale, cai):
	try:
		fisiere = fisiereModule(cai=cai)
		if not fisiere:
			return False
		vechi = citesteLista(cale)
		if vechi and len(set(vechi) ^ set(fisiere)) < SCHIMBARI_MINIME:
			return False
		nou = cale + ".nou"
		with open(nou, "w", encoding="utf-8") as f:
			f.write("\n".join(fisiere) + "\n")
		os.replace(nou, cale)
		print("[HdsPreincarcare] lista pornirii scrisa: %d fisiere" % len(fisiere))
		return True
	except Exception as e:
		print("[HdsPreincarcare] lista pornirii nescrisa: %s" % e)
		return False


def _bugete(meminfo="/proc/meminfo"):
	"""Reserve the original import budget first. Both parts share 1/16 of RAM."""
	try:
		with open(meminfo) as f:
			for rand in f:
				if rand.startswith("MemTotal:"):
					total = max(0, int(rand.split()[1])) * 1024 // 16
					module = min(MAX_OCTETI, total)
					return module, min(MAX_LISTE, total - module)
	except (OSError, ValueError, IndexError):
		pass
	return MAX_OCTETI, 0


def plafon(meminfo="/proc/meminfo"):
	return _bugete(meminfo)[0]


def _cereFerestre(fd, marime):
	# On 4.4 kernels each WILLNEED request is capped at read_ahead_kb.
	for inceput in range(0, marime, FEREASTRA):
		try:
			os.posix_fadvise(fd, inceput, min(FEREASTRA, marime - inceput), os.POSIX_FADV_WILLNEED)
		except OSError:
			# Earlier windows still count against the budget.
			return inceput
	return marime


def _liste(director, limita):
	"""Warm the database and direct bouquet links without parsing any channels."""
	from stat import S_ISREG
	radacini = ("bouquets.tv", "bouquets.radio")
	nume = ["lamedb", *radacini]
	vazute = set(nume)
	n = octeti = 0
	# Only the roots can extend the queue. Bound even missing or empty files.
	for fisier in nume:
		if octeti >= limita:
			break
		try:
			fd = os.open(os.path.join(director, fisier), os.O_RDONLY |
				getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
			try:
				st = os.fstat(fd)
				if not S_ISREG(st.st_mode):
					continue
				marime = min(st.st_size, limita - octeti)
				if fisier == "lamedb":
					marime = min(marime, limita * 2 // 3)
				marime = _cereFerestre(fd, marime)
				if not marime:
					continue
				octeti += marime
				n += 1
				if fisier not in radacini:
					continue
				index = os.read(fd, min(marime, 65536))
			finally:
				os.close(fd)
		except OSError:
			continue
		for rand in index.splitlines():
			if len(nume) >= 3 + MAX_BUCHETE or not rand:
				break
			if not rand.startswith(b"#SERVICE"):
				continue
			cale, inchis, _ = rand.partition(b'FROM BOUQUET "')[2].partition(b'"')
			if not inchis or len(cale) > 255 or b"/" in cale or b"\\" in cale or b"\0" in cale:
				continue
			if not cale.startswith((b"userbouquet.", b"subbouquet.")) or not cale.endswith((b".tv", b".radio")):
				continue
			# Match the on-demand groups in eDVBDB::loadBouquet.
			if cale == b"userbouquet.hdsiptv.tv" or cale.startswith(b"subbouquet.hdsiptv_"):
				continue
			nou = os.fsdecode(cale)
			if nou not in vazute:
				vazute.add(nou)
				nume.append(nou)
	return n, octeti


def preincarca(cale=LISTA, maxim=None, sfat=None):
	"""Brings files from the list into kernel memory (read-only, up to the ceiling). Returns (files, bytes). With
	posix_fadvise(WILLNEED) the kernel reads them itself, without copying into the process: on SF8008 .134, with files already in
	memory, 1501 files in 0,03 s (reading them: 0,10-0,27 s), and from flash 1,6 s (reading: 2,8 s). Without it, standard reading."""
	maxim, rezerva = _bugete() if maxim is None else (maxim, 0)
	if sfat is None:
		sfat = getattr(os, "posix_fadvise", None) is not None and hasattr(os, "POSIX_FADV_WILLNEED")
	n = octeti = 0
	module = citesteLista(cale)
	# The native database is needed before Python. Only get ahead of
	# imports when there is separate headroom for the channel lists.
	# Spare space in that allowance can cover more late imports.
	from os.path import basename, dirname
	liste = sfat and module and basename(cale) == basename(LISTA)
	if liste and rezerva:
		n, octeti = _liste(dirname(cale), rezerva)
		if octeti:
			maxim += rezerva
	for fisier in module:
		if octeti >= maxim:
			break
		try:
			fd = os.open(fisier, os.O_RDONLY)
		except (OSError, ValueError):
			# ValueError: a path with a NULL byte from a list cut by power loss (REV-PRN0712A G3)
			continue
		try:
			if sfat:
				marime = min(os.fstat(fd).st_size, maxim - octeti)
				marime = _cereFerestre(fd, marime)
				if not marime:
					continue
				octeti += marime
				n += 1
				continue
			while octeti < maxim:
				bucata = os.read(fd, BUCATA)
				if not bucata:
					break
				octeti += len(bucata)
			n += 1
		except OSError:
			pass
		finally:
			os.close(fd)
	# On smaller receivers use only space left over by the actual imports.
	if liste and not rezerva and maxim - octeti >= FEREASTRA:
		k, marime = _liste(dirname(cale), min(MAX_LISTE, maxim - octeti))
		n += k
		octeti += marime
	return n, octeti


if __name__ == "__main__":
	# started by enigma2.sh with python3 -I -S -B, in background: nothing on screen, no exit code that matters
	try:
		preincarca(sys.argv[1] if len(sys.argv) > 1 else LISTA)
	except Exception:
		pass
