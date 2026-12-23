# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEpgDatLimbi.py: in which languages each channel sends the guide, read from epg.dat (read-only), for assistance.
#
# Why: a user saw the guide of some channels only in Hungarian (assistance 615583, 12.11.2026). The kernel chooses at each read,
# from the cached descriptions, the guide language, then English, then the first one that comes (lib/service/event.cpp),
# so the answer is in cache: which ISO 639 codes have the short (0x4D, title) and long (0x4E) descriptions of each program.
# The file is binary (7-50 MB): assistance cannot send it as text, so op "read" on /home/root/epg.dat gives this
# summary (Components/HdsAsistentaBroker.py, _readEpgDat), in a separate process (python3 -c ..., with timeout), so the
# interface does not wait. Same format as the PC tool tools/stb/limbi_epg_dat.py.
#
# Format (lib/dvb/epgcache.cpp, eEPGCache::save, ENIGMA_EPG_V7, receiver byte order, little endian on ARM and
# mips el): 0x98765432, "ENIGMA_EPG_V7", number of services; for each: sid, onid, tsid (int), number of
# programs; for each program: type (1 byte), length (1 byte), data (10 EIT header bytes, then description
# CRCs, how many 4); then descriptions: number, and for each: CRC (4), how many programs use it (4), description
# (tag, length, content).
#
# The output has no program titles, only language codes and numbers. The file is opened only for reading (mmap),
# nothing is written. It does not import anything from enigma2 (PC tests use it the same way).
#
# Memory (12.11.2026: a 64 MB file, worst case, took 490 MB with events in memory): three passes through the
# mmap-opened file: (1) skip events to find where descriptions start; (2) from descriptions keep only CRC ->
# language (a small number); (3) events are counted on the spot, without being kept. The process sets its own memory
# limit (PLAFON_MEMORIE, RLIMIT_AS) and runs with low priority, so a huge file gives a message, not emptying
# the receiver's memory.

import collections
import errno
import mmap
import os
import struct
import sys
import time

CALE = "/home/root/epg.dat"
MAGIC = 0x98765432
VERSIUNE = b"ENIGMA_EPG_V7"
MAX_CANALE = 4000          # rows in response (support response has at most 1 MB)
PLAFON_MEMORIE = 320 * 1024 * 1024   # process address space (including the mapped file)

_SERVICIU = struct.Struct("<iiii")
_DESCRIERE = struct.Struct("<Ii")


class EpgDatStricat(Exception):
	pass


def numara(d):
	"""d: octets (bytes or mmap). -> (channels {(sid, onid, tsid[, namespace]): (events, title Counter, extended description Counter)},
	number of descriptions with language). Counter keys: languages (ISO 639) of an event, space-joined, or "-".
	EpgDatStricat for a file that isn't epg.dat or is truncated."""
	try:
		magic, = struct.unpack_from("<I", d, 0)
		if magic != MAGIC:
			raise EpgDatStricat("nu e un epg.dat (semnul %08x)" % magic)
		if bytes(d[4:17]) != VERSIUNE:
			raise EpgDatStricat("versiune necunoscuta a fisierului")
		marime = len(d)
		n, = struct.unpack_from("<i", d, 17)
		p = 21
		# (1) where each channel starts and where descriptions start
		canale = []
		for _i in range(n):
			sid, onid, tsid, cate = _SERVICIU.unpack_from(d, p)
			p += 16
			# V7: the two upper halves hold the IPTV stream namespace.
			ns = (tsid & 0xFFFF0000) | ((onid >> 16) & 0xFFFF)
			cheie = (sid & 0xFFFF, onid & 0xFFFF, tsid & 0xFFFF)
			canale.append((cheie + (ns,) if ns else cheie, p, cate))
			for _j in range(cate):
				p += 2 + d[p + 1]
		if p > marime:
			raise EpgDatStricat("fisier taiat")
		# (2) CRC -> code: 2 * language index (+1 for long description)
		n, = struct.unpack_from("<i", d, p)
		p += 4
		limbi = []
		index = {}
		coduri = {}
		for _i in range(n):
			crc, _folosiri = _DESCRIERE.unpack_from(d, p)
			p += 8
			tag = d[p]
			lung = d[p + 1] + 2
			if p + lung > marime:
				raise EpgDatStricat("fisier taiat")
			if lung >= 6 and tag in (0x4D, 0x4E):
				limba = bytes(d[p + 2:p + 5] if tag == 0x4D else d[p + 3:p + 6])
				i = index.get(limba)
				if i is None:
					i = index[limba] = len(limbi)
					limbi.append(limba.decode("latin-1"))
				coduri[crc] = 2 * i + (tag == 0x4E)
			p += lung
		# (3) events, counted on the spot
		rezultat = {}
		for cheie, p, cate in canale:
			scurte = collections.Counter()
			lungi = collections.Counter()
			for _j in range(cate):
				lung = d[p + 1]
				k = (lung - 10) // 4
				fs = fl = 0
				if k > 0:
					for crc in struct.unpack_from("<%dI" % k, d, p + 12):
						c = coduri.get(crc)
						if c is not None:
							if c & 1:
								fl |= 1 << (c >> 1)
							else:
								fs |= 1 << (c >> 1)
				scurte[fs] += 1
				lungi[fl] += 1
				p += 2 + lung
			rezultat[cheie] = (cate, _cuNume(scurte, limbi), _cuNume(lungi, limbi))
		return rezultat, len(coduri)
	except (struct.error, IndexError):
		raise EpgDatStricat("fisier taiat sau stricat")


def _cuNume(numere, limbi):
	"""Counter {language mask: events} -> Counter {"hun ron": events}."""
	rez = collections.Counter()
	for masca, cate in numere.items():
		nume = " ".join(sorted(limbi[i] for i in range(len(limbi)) if masca >> i & 1)) or "-"
		rez[nume] += cate
	return rez


def rezumat(canale, descrieri, marime=None, scris_la=None):
	"""Text for support: one line per channel with events (sid:tsid:onid in hex, as in lamedb), title and long description
	languages with the number of events; channels without events only counted; then the total."""
	randuri = []
	cap = "epg.dat: %d canale, %d descrieri cu limba" % (len(canale), descrieri)
	if marime is not None:
		cap += ", %d octeti" % marime
	if scris_la is not None:
		cap += ", scris la %s UTC" % time.strftime("%Y-%m-%d %H:%M", time.gmtime(scris_la))
	randuri.append(cap)
	randuri.append("(canalul: sid:tsid:onid in hex, ca in lamedb; fisierul se scrie la oprire si la salvarea ghidului, ce a venit de atunci e numai in memorie)")
	total_scurte = collections.Counter()
	total_lungi = collections.Counter()
	goale = sum(1 for v in canale.values() if not v[0])
	cu_emisiuni = sorted((k, v) for k, v in canale.items() if v[0])
	for numar, (cheie, (cate, scurte, lungi)) in enumerate(cu_emisiuni):
		total_scurte.update(scurte)
		total_lungi.update(lungi)
		if numar < MAX_CANALE:
			sid, onid, tsid = cheie[:3]
			canal = "%04x:%04x:%04x" % (sid, tsid, onid)
			if len(cheie) == 4:
				canal += ":%08x" % cheie[3]
			randuri.append("%s: %d emisiuni; titlul: %s; descrierea lunga: %s" % (canal,
				cate, _numere(scurte), _numere(lungi)))
	if len(cu_emisiuni) > MAX_CANALE:
		randuri.append("... inca %d canale (se arata primele %d)" % (len(cu_emisiuni) - MAX_CANALE, MAX_CANALE))
	if goale:
		randuri.append("%d canale fara nicio emisiune (nu se arata)" % goale)
	randuri.append("toate canalele: titlul: %s; descrierea lunga: %s" % (_numere(total_scurte), _numere(total_lungi)))
	return "\n".join(randuri)


def _numere(c):
	return ", ".join("%s x%d" % kv for kv in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))) or "-"


def rezumatFisier(cale):
	"""Text for a path; empty, corrupt, or too large file for memory gives a line stating this."""
	with open(cale, "rb") as f:
		st = os.fstat(f.fileno())
		if st.st_size == 0:
			return "epg.dat e gol (0 octeti)"
		try:
			harta = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
		except OSError as e:
			if e.errno == errno.ENOMEM:
				return "epg.dat e prea mare pentru memoria lasata acestei citiri (%d octeti)" % st.st_size
			raise
		with harta as d:
			try:
				canale, descrieri = numara(d)
			except EpgDatStricat as e:
				return "epg.dat nu se poate citi: %s (%d octeti)" % (e, st.st_size)
			except MemoryError:
				return "epg.dat e prea mare pentru memoria lasata acestei citiri (%d octeti)" % st.st_size
	return rezumat(canale, descrieri, st.st_size, st.st_mtime)


def _plafon():
	"""On receiver (Linux): process address space capped; on PC, none."""
	try:
		import resource
		resource.setrlimit(resource.RLIMIT_AS, (PLAFON_MEMORIE, PLAFON_MEMORIE))
	except Exception:
		pass


def main(argv):
	cale = argv[0] if argv else CALE
	_plafon()
	try:
		sys.stdout.write(rezumatFisier(cale) + "\n")
	except OSError as e:
		sys.stdout.write("epg.dat nu se poate deschide: %s\n" % type(e).__name__)
		return 1
	except MemoryError:
		sys.stdout.write("epg.dat e prea mare pentru memoria lasata acestei citiri\n")
		return 1
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
