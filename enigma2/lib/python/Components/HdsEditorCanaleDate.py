# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEditorCanaleDate.py: channel editor data (TV screens and /channel-editor web page): service list
# (lamedb), bouquets, parental control (blacklist, whitelist) and position names from satellites.xml.
#
# Reading and writing follow the image's lib/dvb/db.cpp:
# - lamedb: reads any version after header (3, 4, and 5, the latter only on import: image parser is version 4),
#   writes only format 4. A transponder has its block (key, parameter lines, "/"), a service has three lines
#   (sid:ns:tsid:onid:type:number key, name, p:,c:,C:,f: data). What has not changed is written byte-by-byte from
#   the read lines; what has changed is written in saveServicelist format (small hex, %04x / %08x);
# - text entered explicitly by the user is shortened under LUNGIME_MAXIMA, on the
#   UTF8 boundary; existing rows are kept intact, including after a flag change;
#   the image's C++ reader assembles the full row from fragments, without the old 256 byte limit;
# - bouquets: "#NAME", then "#SERVICE <reference>" with "#DESCRIPTION <text>" only immediately after it; reading stops
#   at the first empty line, so no empty lines are written; enigma2 writes CRLF (eBouquet::flushChanges), same here.
#   A bouquet is loaded recursively from any reference with FROM BOUQUET (sub-bouquets, alternatives).
#   userbouquet.* files not linked in any list are not loaded automatically in this image ("unlinked");
# - reference: type:flags:8 hex fields:path[:name], with ":" in path and name written %3a.
#
# Objects are immutable after creation (Service, Transponder, Entry): a change makes a new object, and undoing
# (Components/HdsEditorCanale.py) keeps the old object. The bouquet is a list of entries, each with a stable id.
#
# Nothing from enigma2 during loading: module is tested on PC.

import errno
import os
import re
import unicodedata

try:
	from Components.HdsListeText import text_lista
except ImportError:
	from HdsListeText import text_lista

ANTET4 = "eDVB services /4/"
SFARSIT = "Have a lot of bugs!"
LUNGIME_MAXIMA = 250          # bytes for text explicitly entered in the editor
DIRECTOR = "/etc/enigma2"
SATELITI = "/etc/tuxbox/satellites.xml"           # usual location (old name; what the kernel reads gives cale_sateliti())
SATELITI_ENIGMA2 = "/etc/enigma2/satellites.xml"   # list placed by the user here has priority, as in OE-Alliance
# Kernel order (lib/dvb/db.cpp, eDVBDB::readSatellites). /usr/share/tuxbox/satellites.xml (usually a link to /etc/tuxbox)
# remains only the third source of names displayed by converters (Converter/HdsCommon.py): the kernel does not read it, and the
# editor does not write there. Candidates are taken from SATELITI_ENIGMA2 and SATELLITES at each selection (not at import).

# State of a satellites.xml, same for all readers
BUN = "bun"                   # can also read well-formed XML (even when it has no <sat>: empty list)
LIPSA = "lipsa"
NECITIBIL = "necitibil"       # exists, but cannot be read (permissions, folder)
STRICAT = "stricat"           # reads, but is not well-formed XML (corrupt or truncated): core cannot use it

_STARI_SATELITI = {}          # path -> (signature, state, [(position, name)])
_ALEGERE_JURNAL = [None]


def semnatura_sateliti(cale):
	"""What changes when the file changes: inode, size, mtime, ctime, and read permission. Cache key: any
	file change (or permission change) causes it to be read again, so a repaired list is used immediately."""
	try:
		st = os.stat(cale)
	except OSError as e:
		return ("eroare", e.errno)
	return (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns, os.access(cale, os.R_OK))


def _pozitie_nucleu(text):
	"""Position of a <sat> exactly as in readSatellites: strtol in base 10 that must use all text (spaces only at the
	front, optional sign; empty text gives 0, as there); negative -> +3600. None when the core skips it."""
	if text == "":
		return 0
	m = re.match(r"[ \t\n\v\f\r]*([+-]?[0-9]+)\Z", text)
	if m is None:
		return None
	p = int(m.group(1))
	return p + 3600 if p < 0 else p


def sateliti_din_octeti(date):
	"""[(position, name)] in file order, like readSatellites: root children that have name and position. None when bytes
	are not well-formed XML (libxml2 without recover, in core, reads nothing then). Parser is expat, on bytes, so
	XML declaration decides encoding; a <sat> found in text does not make the document good."""
	from xml.parsers import expat
	lista = []
	adancime = [0]

	def inceput(nume, atribute):
		adancime[0] += 1
		if adancime[0] == 2 and "name" in atribute and "position" in atribute:
			p = _pozitie_nucleu(atribute["position"])
			if p is not None:
				lista.append((p, atribute["name"]))

	def sfarsit(nume):
		adancime[0] -= 1

	parser = expat.ParserCreate()
	parser.StartElementHandler = inceput
	parser.EndElementHandler = sfarsit
	try:
		parser.Parse(date, True)
	except expat.ExpatError:
		return None
	return lista


def stare_sateliti(cale):
	"""(state, [(position, name)] or None) for a satellites.xml; kept until semnatura_sateliti(path) changes."""
	semn = semnatura_sateliti(cale)
	vechi = _STARI_SATELITI.get(cale)
	if vechi is not None and vechi[0] == semn:
		return vechi[1], vechi[2]
	lista = None
	if semn[0] == "eroare":
		stare = LIPSA if semn[1] in (errno.ENOENT, errno.ENOTDIR) else NECITIBIL
	elif not semn[4]:
		stare = NECITIBIL
	else:
		date = _citeste_fisier(cale)
		if date is None:
			return NECITIBIL, None        # read error with given permission: might be transient, not remembered
		lista = sateliti_din_octeti(date)
		stare = STRICAT if lista is None else BUN
	if len(_STARI_SATELITI) > 32:
		_STARI_SATELITI.clear()
	_STARI_SATELITI[cale] = (semn, stare, lista)
	return stare, lista


def alege_sateliti():
	"""(path, [(path, state)]): satellites.xml file read by the kernel, with the same rule as lib/dvb/db.cpp: the first from
	(SATELITI_ENIGMA2, SATELLITES) that can be read and is well-formed XML; when none are good, SATELLITES (historical location; the
	kernel does not load any satellite then, and the editor writes everything there). A broken or truncated file is logged,
	unlike one that is missing."""
	stari = []
	ales = SATELITI
	for cale in (SATELITI_ENIGMA2, SATELITI):
		stare = stare_sateliti(cale)[0]
		stari.append((cale, stare))
		if stare == BUN:
			ales = cale
			break
	jurnal = (ales, tuple(stari))
	if _ALEGERE_JURNAL[0] != jurnal:
		_ALEGERE_JURNAL[0] = jurnal
		sarite = ["%s %s" % (c, s) for c, s in stari if s in (NECITIBIL, STRICAT)]
		if sarite:
			print("[HdsEditorCanaleDate] satellites.xml: %s; folosesc %s" % (", ".join(sarite), ales))
	return ales, stari


def cale_sateliti():
	"""satellites.xml file read by the kernel (alege_sateliti). It is queried at each use (not at import), so
	the editor writes the file that the kernel reads; the file is re-read only when it changes."""
	return alege_sateliti()[0]

# reference flags (eServiceReference)
DOSAR = 1                     # isDirectory
COBORARE = 7                  # isDirectory | mustDescent | canDescent
MARCAJ = 64                   # isMarker
GRUP = 128                    # isGroup (alternative)
NUMEROTAT = 256               # marcaj numerotat
INVIZIBIL = 512               # hidden marker (empty line)

# service flags (f: in lamedb, idvb.h)
DX_NOSDT = 1
DX_ASCUNS = 2                 # dxDontshow
DX_NODVB = 4
DX_PASTREAZA_NUMELE = 8       # dxHoldName: scanning no longer changes the name
DX_NOU = 64                   # dxNewFound

TIPURI_RADIO = (2, 10)
TIPURI_TV = (1, 4, 5, 6, 11, 16, 17, 22, 25, 27, 31, 134, 195)
TIPURI_UHD = (31,)
TIPURI_HD = (17, 22, 25, 27, 134)
# c: from lamedb (idvb.h, cacheID): 0 video, 1 MPEG, 4 AC3, 12..17 other sound formats
CACHE_VIDEO = (0,)
CACHE_SUNET = (1, 4, 12, 13, 14, 15, 16, 17)

POZ_CABLU = "cablu"
POZ_TERESTRU = "terestru"

FELURI = ("canal", "marcaj", "spatiu", "subbuchet", "alternative", "flux", "altul")

_FROM = re.compile(r'FROM BOUQUET "([^"]{1,250})"')
# 0.7.7 (UTF): the filename of a bouquet (userbouquet, subbouquet, alternatives, bouquets.tv) is judged by what it is not
# allowed to contain, as at import (Components/HdsImportSurse.TIPAR_BUCHET): / and \ (paths), quotes (end the name in
# the FROM BOUQUET row), : and % (the kernel encodes them in the reference), control characters (and C1), LS and
# PS, bytes that are not UTF-8 (surrogates), dot at the beginning (., .., hidden files); at most MAX_OCTETI_NUME UTF-8
# bytes. The old pattern, ASCII only, left out bouquets with diacritics, spaces or & in the name (Türksat 42E after import):
# they were visible on the TV, but not in the editor or web.
MAX_OCTETI_NUME = 250
_TIPAR_NUME_FISIER = re.compile('^[^.\\x00-\\x1f\\x7f-\\x9f/\\\\":%\\u2028\\u2029\\ud800-\\udfff]'
	'[^\\x00-\\x1f\\x7f-\\x9f/\\\\":%\\u2028\\u2029\\ud800-\\udfff]*\\Z')


class _NumeFisier(object):
	"""_FILE_NAME: match(name) like a re pattern (None or match), with length counted in UTF-8 bytes."""

	def match(self, nume):
		if not isinstance(nume, str):
			return None
		m = _TIPAR_NUME_FISIER.match(nume)
		if m is None or len(nume.encode("utf-8")) > MAX_OCTETI_NUME:
			return None
		return m


_NUME_FISIER = _NumeFisier()
_POLARIZARE = {0: "H", 1: "V", 2: "L", 3: "R"}


class Stricat(ValueError):
	"""A file that does not have the structure read by enigma2."""


# ---------------------------------------------------------------- texts

def taie_octeti(text, maxim):
	"""Text shortened (on a character boundary) so that UTF-8 has at most `maximum` bytes."""
	b = text.encode("utf-8", "surrogateescape")
	if len(b) <= maxim:
		return text
	b = b[:maxim]
	while b and (b[-1] & 0xC0) == 0x80:
		b = b[:-1]
	if b and b[-1] >= 0xC0:
		b = b[:-1]
	return b.decode("utf-8", "surrogateescape")


def curat_nume(text, maxim=LUNGIME_MAXIMA - 10):
	"""A name written by the user: no line endings and control characters, no spaces at ends, shortened."""
	text = "".join(" " if (c in "\r\n\t" or unicodedata.category(c) == "Cc") else c for c in (text or ""))
	return taie_octeti(text.strip(), maxim)


def fara_diacritice(text):
	if text.isascii():
		return text
	return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


_SEMNE = re.compile(r"[\W_]+", re.UNICODE)
_NUME_SCANARE = re.compile(r"^\d+[HV]? SID 0X[0-9A-F]+$")


def cheie_sortare(nume):
	"""Order by name, same as search index (HdsIndexCanale.Index): no diacritics, no uppercase, and no signs ("Pro
	TV" next to "ProSieben"); names without any letter or digit (".", "-", "/////", empty) towards the end, and
	names made at scan when SDT is missing ("12271H SID 0x200") at the tail."""
	t = fara_diacritice(nume or "").upper().strip()
	litere = _SEMNE.sub("", t)
	return (1 if _NUME_SCANARE.match(t) else 0, 0 if litere else 1, litere, t)


def decodeaza(text):
	"""%xx from path and name of a reference (eServiceReference::decode)."""
	if "%" not in text:
		return text
	return re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), text)


def codeaza(text):
	"""Inverse of decode for characters that break the reference (eServiceReference::encode)."""
	rez = []
	for c in text:
		if c == ":" or c == "%" or ord(c) < 32:
			rez.append("%%%02x" % ord(c))
		else:
			rez.append(c)
	return "".join(rez)


# ---------------------------------------------------------------- references

class Referinta(object):
	"""Fields of a bouquet reference (text remains the one from the file)."""
	__slots__ = ("text", "tip", "steaguri", "date", "cale", "nume")

	def __init__(self, text):
		self.text = text
		parti = text.split(":", 11)
		self.tip, self.steaguri, self.date, self.cale, self.nume = -1, 0, [0] * 8, "", ""
		if len(parti) < 10:
			return
		try:
			self.tip = int(parti[0])
			self.steaguri = int(parti[1])
			self.date = [int(p or "0", 16) for p in parti[2:10]]
		except ValueError:
			self.tip = -1
			return
		if len(parti) > 10:
			self.cale = parti[10]
		if len(parti) > 11:
			self.nume = text_lista(decodeaza(parti[11]))

	@property
	def valida(self):
		return self.tip >= 0

	def fisier(self):
		m = _FROM.search(self.cale)
		return m.group(1) if m else None

	def fel(self):
		if not self.valida:
			return "altul"
		st = self.steaguri
		if st & MARCAJ:
			return "spatiu" if st & INVIZIBIL else "marcaj"
		if (st & (DOSAR | 4)) and self.fisier():
			# canDescent (4): alternatives have 134 (group, without folder bit), bouquets 7
			return "alternative" if st & GRUP else "subbuchet"
		if self.cale:
			c = decodeaza(self.cale)
			if "://" in c:
				return "flux"
			return "altul"
		if self.tip == 1 and any(self.date[1:5]):
			return "canal"
		return "altul"

	def cheie(self):
		"""sid:ns:tsid:onid (lowercase hex), same as HdsIndexCanale.cheie_din_ref; None for what is not a DVB channel."""
		if self.tip != 1 or self.cale or (self.steaguri & (COBORARE | MARCAJ | GRUP)):
			return None
		d = self.date
		return "%x:%x:%x:%x" % (d[1], d[4], d[2], d[3])

	def k5(self):
		"""DVB service identity, including type from reference."""
		if self.cheie() is None:
			return None
		d = self.date
		return (d[1], d[4], d[2], d[3], d[0])


def ref_serviciu(sid, ns, tsid, onid, tip):
	"""Bouquet reference of a DVB service, as toString (large hex)."""
	return "1:0:%X:%X:%X:%X:%X:0:0:0:" % (tip, sid, tsid, onid, ns)


def ref_buchet(fisier, alternative=False):
	radio = fisier.endswith(".radio")
	return '1:%d:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (134 if alternative else 7, 2 if radio else 1,
		fisier)


def ref_marcaj(nume, numar, numerotat=False):
	"""Like ChannelSelection.addMarker: marker number (unique in bouquet) in the first data field."""
	return "1:%d:%X:0:0:0:0:0:0:0::%s" % (MARCAJ | (NUMEROTAT if numerotat else 0), numar, codeaza(nume))


def ref_spatiu(numar):
	return "1:%d:%X:0:0:0:0:0:0:0:" % (MARCAJ | NUMEROTAT | INVIZIBIL, numar)


def cheie_din_ref(text):
	return Referinta(text).cheie()


def k5_din_ref(text):
	return Referinta(text).k5()


def identitate_din_ref(text):
	"""DVB channels are compared by their type; other lines, by reference."""
	return k5_din_ref(text) or text


# ---------------------------------------------------------------- lamedb

class Transponder(object):
	__slots__ = ("ns", "tsid", "onid", "randuri", "brut")

	def __init__(self, ns, tsid, onid, randuri, brut=None):
		self.ns, self.tsid, self.onid = ns, tsid, onid
		self.randuri = tuple(randuri)       # parameter lines, without key and without "/" (usually one: "\ts ...")
		self.brut = brut                     # key line as read (None: written from fields)

	@property
	def cheie(self):
		return (self.ns, self.tsid, self.onid)

	def cheie_text(self):
		return "%08x:%04x:%04x" % (self.ns, self.tsid, self.onid)

	def _parametri(self):
		for r in self.randuri:
			r = r.strip()
			if len(r) > 2 and r[1] == " ":
				return r[0], r[2:].split(":")
		return "", []

	@property
	def fel(self):
		return self._parametri()[0]

	def _int(self, i):
		try:
			return int(self._parametri()[1][i])
		except (IndexError, ValueError):
			return None

	@property
	def poz(self):
		fel = self.fel
		if fel == "s":
			p = self._int(4)
			if p is None:
				return None
			return p + 3600 if p < 0 else p
		if fel == "c":
			return POZ_CABLU
		if fel == "t":
			return POZ_TERESTRU
		return None

	@property
	def frecv(self):
		"""Frequency in MHz (satellite: kHz in lamedb; cable: kHz; terrestrial: Hz)."""
		f = self._int(0)
		if f is None:
			return None
		if self.fel == "t":
			return (f + 500000) // 1000000
		return (f + 500) // 1000

	@property
	def pol(self):
		if self.fel != "s":
			return ""
		return _POLARIZARE.get(self._int(2), "")

	@property
	def sr(self):
		if self.fel not in ("s", "c"):
			return None
		v = self._int(1)
		return None if v is None else v // 1000

	def text(self):
		""""11538 H 22000" / "346 MHz" (symbol rate rounded to 500 when within 5 kS/s: 27497 -> 27500,
		as everyone writes it)."""
		f = self.frecv
		if f is None:
			return ""
		if self.fel == "s":
			sr = self.sr
			if sr:
				r = int(round(sr / 500.0)) * 500
				if abs(r - sr) <= 5:
					sr = r
			return ("%d %s %s" % (f, self.pol, sr or "")).strip()
		return "%d MHz" % f

	# fields of "s" line in lamedb, in order (frequency kHz, symbol rate symbols/s, ...)
	CAMPURI_S = ("frecventa", "sr", "pol", "fec", "pozitie", "inversiune", "steaguri", "sistem", "modulatie", "rolloff",
		"pilot", "is_id", "pls_cod", "pls_mod", "t2mi_plp", "t2mi_pid")

	def campuri(self):
		"""{name: int} of parameter line (satellite only; otherwise {})."""
		fel, valori = self._parametri()
		if fel != "s":
			return {}
		rez = {}
		for nume, v in zip(self.CAMPURI_S, valori):
			try:
				rez[nume] = int(v)
			except ValueError:
				pass
		return rez

	def cu_campuri(self, valori):
		"""A new transponder (same key) with changed satellite parameters; extra lines remain."""
		vechi = self._parametri()[1] if self.fel == "s" else []
		v = list(vechi) + [""] * (len(self.CAMPURI_S) - len(vechi))
		for i, nume in enumerate(self.CAMPURI_S):
			if nume in valori and valori[nume] is not None:
				v[i] = str(int(valori[nume]))
		while v and v[-1] == "":
			v.pop()
		v = [x or "0" for x in v]
		alte = [r for r in self.randuri if not (len(r.strip()) > 2 and r.strip()[1] == " ")]
		return Transponder(self.ns, self.tsid, self.onid, ["\ts " + ":".join(v)] + alte)


class Serviciu(object):
	"""A service from lamedb. `cheie_rand` = key row as it was read (None when it changed)."""
	__slots__ = ("sid", "ns", "tsid", "onid", "tip", "rest", "nume", "date", "brut", "_d", "_nume_brut")

	def __init__(self, sid, ns, tsid, onid, tip, nume, date, rest="0", brut=None):
		self.sid, self.ns, self.tsid, self.onid, self.tip = sid, ns, tsid, onid, tip
		self.rest = rest                    # key fields after type (number and what follows), as text
		self._nume_brut = nume
		self.nume = text_lista(nume)
		self.date = date                    # line 3, integer
		self.brut = brut                    # (key, name, data) read; None: written from fields
		self._d = None

	@property
	def k5(self):
		return (self.sid, self.ns, self.tsid, self.onid, self.tip)

	@property
	def cheie(self):
		return "%x:%x:%x:%x" % (self.sid, self.ns, self.tsid, self.onid)

	@property
	def ref(self):
		return ref_serviciu(self.sid, self.ns, self.tsid, self.onid, self.tip)

	@property
	def tp_cheie(self):
		return (self.ns, self.tsid, self.onid)

	def _desparte(self):
		"""(provider, flags, caids, {cache: value}, other fields)."""
		if self._d is not None:
			return self._d
		furnizor, steaguri, caids, cache, alte = "", 0, [], {}, []
		date = self.date
		if len(date) > 1 and date[1] == ":":
			for camp in date.split(","):
				if len(camp) < 2 or camp[1] != ":":
					alte.append(camp)
					continue
				lit, val = camp[0], camp[2:]
				try:
					if lit == "p":
						furnizor = val
					elif lit == "f":
						steaguri = int(val, 16)
					elif lit == "C":
						caids.append(int(val, 16))
					elif lit == "c":
						cache[int(val[:2])] = int(val[2:], 16)
					else:
						alte.append(camp)
				except ValueError:
					alte.append(camp)
		else:
			furnizor = date
		self._d = (furnizor, steaguri, caids, cache, alte)
		return self._d

	@property
	def furnizor(self):
		return text_lista(self._desparte()[0])

	@property
	def steaguri(self):
		return self._desparte()[1]

	@property
	def caids(self):
		return self._desparte()[2]

	@property
	def cache(self):
		return self._desparte()[3]

	@property
	def ascuns(self):
		return bool(self.steaguri & DX_ASCUNS)

	@property
	def radio(self):
		return self.tip in TIPURI_RADIO

	@property
	def fel_tip(self):
		if self.tip in TIPURI_RADIO:
			return "radio"
		if self.tip in TIPURI_TV:
			return "tv"
		return "date"

	@property
	def hd(self):
		if self.tip in TIPURI_RADIO:
			return ""
		if self.tip in TIPURI_UHD or "UHD" in self.nume or "4K" in self.nume:
			return "UHD"
		if self.tip in TIPURI_HD or " HD" in (" " + self.nume):
			return "HD"
		if self.tip in TIPURI_TV:
			return "SD"
		return ""

	@property
	def are_video(self):
		if self.tip in TIPURI_RADIO:
			return False
		c = self.cache
		if not c:
			return None
		return any(k in c for k in CACHE_VIDEO)

	@property
	def are_sunet(self):
		c = self.cache
		if not c:
			return None
		return any(k in c for k in CACHE_SUNET)

	def cu(self, nume=None, steaguri=None, furnizor=None):
		"""A new service, with name, flags, or provider changed (rest of data remains)."""
		f, st, caids, cache, alte = self._desparte()
		if nume is not None:
			nume = curat_nume(nume)
		if furnizor is not None:
			f = curat_nume(furnizor)
		if steaguri is not None:
			st = steaguri
		if furnizor is None and steaguri is None:
			date = self.date
		else:
			date = scrie_date(f, cache, caids, st, alte)
		return Serviciu(self.sid, self.ns, self.tsid, self.onid, self.tip, self._nume_brut if nume is None else nume, date,
			self.rest)

	def randuri(self):
		if self.brut is not None:
			return self.brut
		cheie = "%04x:%08x:%04x:%04x:%d:%s" % (self.sid, self.ns, self.tsid, self.onid, self.tip, self.rest or "0")
		return (cheie, self._nume_brut, self.date)


def scrie_date(furnizor, cache, caids, steaguri, alte=()):
	"""Line 3 in saveServicelist format: p:, c:%02d%04x, C:%04x, f:%x."""
	parti = ["p:" + furnizor]
	for k in sorted(cache):
		parti.append("c:%02d%04x" % (k, cache[k]))
	for c in caids:
		parti.append("C:%04x" % c)
	if steaguri:
		parti.append("f:%x" % steaguri)
	parti.extend(alte)
	return ",".join(parti)


class Lamedb(object):
	"""Transponders and services, in file order (new ones at the tail)."""

	def __init__(self):
		self.versiune = 4
		self.transpondere = {}      # (ns, tsid, onid) -> Transponder
		self.servicii = {}          # (sid, ns, tsid, onid, type) -> Service
		self.versiune_date = 0      # increases with every change (editor memories)
		self._pe_cheie = None

	def copie(self):
		n = Lamedb()
		n.versiune = self.versiune
		n.transpondere = dict(self.transpondere)
		n.servicii = dict(self.servicii)
		return n

	def pe_cheie(self):
		"""{key sid:ns:tsid:onid: [k5]} (usually a single service per key)."""
		if self._pe_cheie is None:
			d = {}
			for k5, s in self.servicii.items():
				d.setdefault(s.cheie, []).append(k5)
			self._pe_cheie = d
		return self._pe_cheie

	def schimbat(self):
		self._pe_cheie = None
		self.versiune_date += 1

	def pune(self, s):
		nou = s.k5 not in self.servicii
		self.servicii[s.k5] = s
		self.versiune_date += 1
		if nou:
			self._pe_cheie = None

	def scoate(self, k5):
		if self.servicii.pop(k5, None) is not None:
			self._pe_cheie = None
			self.versiune_date += 1

	def dupa_cheie(self, cheie):
		return [self.servicii[k] for k in self.pe_cheie().get(cheie, ()) if k in self.servicii]

	def text(self):
		"""File in format 4."""
		r = [ANTET4, "transponders"]
		for t in self.transpondere.values():
			r.append(t.brut if t.brut is not None else t.cheie_text())
			r.extend(t.randuri)
			r.append("/")
		r.append("end")
		r.append("services")
		for s in self.servicii.values():
			r.extend(s.randuri())
		r.append("end")
		r.append(SFARSIT)
		return "\n".join(r) + "\n"


def _int16(text):
	return int(text, 16)


def _nume_rupt4(randuri, i, n):
	"""Service at row i whose name was split by CR/LF (from the SDT, AS1028: "Viasat History HD\\r\\n" gave the rows
	name, empty, p:...) -> (name, p: row, next row) or None. In lamedb 4 the third row always starts with "p:"; the
	rows before it are the name, as long as none is "end" or a service key. Same healing as Hds/DabT2/lamedb.py, the
	name joined with one space where the CR/LF was."""
	for j in range(i + 2, min(n, i + 7)):
		r = randuri[j]
		if r.startswith("p:"):
			nume = ""
			for bucata in randuri[i + 1:j]:
				if bucata:
					if nume and not nume.endswith(" ") and not bucata.startswith(" "):
						nume += " "
					nume += bucata
			return nume, r, j + 1
		if r == "end" or len(r.split(":")) >= 6:
			return None
	return None


def citeste_lamedb(text):
	"""Text of a lamedb (3, 4, or 5) -> Lamedb. Raises Corrupt when not understood."""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "surrogateescape")
	text = text.replace("\r", "")
	randuri = text.split("\n")
	m = re.match(r"^eDVB services /(\d+)/", randuri[0] if randuri else "")
	if not m:
		raise Stricat("antet")
	versiune = int(m.group(1))
	if versiune == 5:
		return _citeste5(randuri)
	db = Lamedb()
	db.versiune = versiune
	n = len(randuri)
	if n < 2 or randuri[1] != "transponders":
		raise Stricat("transponders")
	i = 2
	while i < n and randuri[i] != "end":
		cheie = randuri[i]
		parti = cheie.split(":")
		try:
			ns, tsid, onid = _int16(parti[0]), _int16(parti[1]), _int16(parti[2])
		except (ValueError, IndexError):
			raise Stricat("transponder %r" % cheie)
		i += 1
		par = []
		while i < n and randuri[i] != "/":
			if randuri[i] == "end":
				raise Stricat("transponder fara /")
			par.append(randuri[i])
			i += 1
		if i >= n:
			raise Stricat("transponder neterminat")
		i += 1
		if versiune == 3:
			par = [_s3_in_4(p) for p in par]
			brut = None
		else:
			brut = cheie
		db.transpondere[(ns, tsid, onid)] = Transponder(ns, tsid, onid, par, brut)
	if i + 1 >= n or randuri[i + 1] != "services":
		raise Stricat("services")
	i += 2
	while i < n and randuri[i] != "end":
		if i + 2 >= n:
			raise Stricat("serviciu neterminat")
		cheie, nume, date = randuri[i], randuri[i + 1], randuri[i + 2]
		i += 3
		if versiune == 4 and not date.startswith("p:"):
			vindecat = _nume_rupt4(randuri, i - 3, n)
			if vindecat is not None:
				nume, date, i = vindecat
		parti = cheie.split(":")
		try:
			sid, ns, tsid, onid = _int16(parti[0]), _int16(parti[1]), _int16(parti[2]), _int16(parti[3])
			tip = int(parti[4])
			rest = ":".join(parti[5:]) or "0"
			int(parti[5])
		except (ValueError, IndexError):
			continue      # db.cpp skips key without number (and shifts; here the block is skipped entirely)
		s = Serviciu(sid, ns, tsid, onid, tip, nume, date, rest, (cheie, nume, date) if versiune == 4 else None)
		if s.k5 not in db.servicii:      # addService: first one wins
			db.servicii[s.k5] = s
	if i >= n:
		raise Stricat("services neterminat")
	return db


def _s3_in_4(rand):
	"""Satellite line from format 3 (without flags) to format 4: flags 0 after inversion."""
	r = rand.strip()
	if not r.startswith("s "):
		return rand
	c = r[2:].split(":")
	if len(c) >= 6:
		c = c[:6] + ["0"] + c[6:]
	return "\ts " + ":".join(c)


def _camp_date5_valid(camp):
	"""A coada5 is accepted in full; a broken number does not become part of the name."""
	if len(camp) < 2 or camp[1] != ":" or not camp[0].isascii() or not camp[0].isalpha():
		return False
	lit, val = camp[0], camp[2:]
	if lit == "c":
		return re.fullmatch(r"[0-9]{2}[0-9a-fA-F]+", val) is not None
	if lit in ("C", "f"):
		return re.fullmatch(r"[0-9a-fA-F]+", val) is not None
	return True       # p: is raw; unknown extensions are kept


def _nume_date5(rand, inceput):
	"""Raw name and queue, only when delimiter is unique (no CSV/JSON escaping)."""
	sfarsit, limita, coada_valida = None, len(rand), True
	# From the right, each field is validated once, including long names with many quotes.
	for camp in reversed(rand[inceput:].split(",")):
		if camp.endswith('"') and coada_valida:
			if sfarsit is not None:
				return None       # two valid interpretations: we do not move fragments between name and provider
			sfarsit = limita - 1
		coada_valida = coada_valida and _camp_date5_valid(camp)
		limita -= len(camp) + 1
	if sfarsit is None:
		return None
	return rand[inceput:sfarsit], rand[sfarsit + 2:]


def _citeste5(randuri):
	"""lamedb /5/: t:ns:tsid:onid,<type>:<params>[,MIS/PLS:...][,T2MI:...] and s:sid:ns:tsid:onid:type:nr[:source],"name",..."""
	db = Lamedb()
	db.versiune = 5
	for rand in randuri[1:]:
		if rand.startswith("t:"):
			bucati = rand[2:].split(",")
			parti = bucati[0].split(":")
			try:
				ns, tsid, onid = _int16(parti[0]), _int16(parti[1]), _int16(parti[2])
			except (ValueError, IndexError):
				continue
			if len(bucati) < 2 or len(bucati[1]) < 3 or bucati[1][1] != ":":
				continue
			fel, valori = bucati[1][0], bucati[1][2:].split(":")
			mis = t2mi = None
			for b in bucati[2:]:
				if b.startswith("MIS/PLS:"):
					mis = b[8:].split(":")
				elif b.startswith("T2MI:"):
					t2mi = b[5:].split(":")
			if fel == "s" and (mis or t2mi):
				# multistream and T2-MI only in DVB-S2: default system, modulation, rolloff, and pilot
				valori = (valori + ["0"] * 7)[:7] if len(valori) < 11 else valori[:11]
				if len(valori) == 7:
					valori += ["1", "1", "0", "2"]
				valori += list(mis or ("-1", "0", "1"))
				if t2mi:
					valori += list(t2mi)
			db.transpondere[(ns, tsid, onid)] = Transponder(ns, tsid, onid, ["\t%s %s" % (fel, ":".join(valori))])
		elif rand.startswith("s:"):
			poz = rand.find(',"')
			if poz < 0:
				continue
			parti = rand[2:poz].split(":")
			if len(parti) not in (6, 7) or any(re.fullmatch(r"[0-9]+", p) is None for p in parti[4:]):
				continue
			if any(re.fullmatch(r"[0-9a-fA-F]+", p) is None for p in parti[:4]):
				continue
			nume_date = _nume_date5(rand, poz + 2)
			if nume_date is None:
				continue
			nume, rest_date = nume_date
			try:
				sid, ns, tsid, onid = _int16(parti[0]), _int16(parti[1]), _int16(parti[2]), _int16(parti[3])
				tip = int(parti[4])
			except (ValueError, IndexError):
				continue
			furnizor, cache, caids, steaguri, alte = "", {}, [], 0, []
			for camp in (rest_date.split(",") if rest_date else []):
				if len(camp) < 2 or camp[1] != ":":
					continue
				lit, val = camp[0], camp[2:]
				try:
					if lit == "p":
						furnizor = val
					elif lit == "c":
						cache[int(val[:2])] = int(val[2:], 16)
					elif lit == "C":
						caids.append(int(val, 16))
					elif lit == "f":
						steaguri = int(val, 16)
					else:
						alte.append(camp)
				except ValueError:
					continue
			s = Serviciu(sid, ns, tsid, onid, tip, nume, scrie_date(furnizor, cache, caids, steaguri, alte), ":".join(parti[5:]))
			if s.k5 not in db.servicii:
				db.servicii[s.k5] = s
	return db


# ---------------------------------------------------------------- bouquets

class Intrare(object):
	"""A bouquet line. id = stable number in session; ref = reference text; description = #DESCRIPTION or None."""
	__slots__ = ("id", "ref", "descriere", "_r", "_ref_brut", "_descriere_bruta")

	def __init__(self, id_, ref, descriere=None):
		self.id = id_
		self._ref_brut = ref
		self._descriere_bruta = descriere
		self.ref = text_lista(ref)
		self.descriere = text_lista(descriere) if descriere is not None else None
		self._r = None

	@property
	def r(self):
		if self._r is None:
			self._r = Referinta(self.ref)
		return self._r

	@property
	def fel(self):
		return self.r.fel()

	@property
	def cheie(self):
		return self.r.cheie()

	@property
	def fisier(self):
		return self.r.fisier()

	def cu(self, ref=None, descriere=False):
		"""A new entry with the same id (description=False: current one remains)."""
		if descriere is not False and descriere is not None:
			descriere = curat_nume(descriere, LUNGIME_MAXIMA - 13)
		return Intrare(self.id, self._ref_brut if ref is None else ref,
			self._descriere_bruta if descriere is False else descriere)

	def randuri(self):
		r = ["#SERVICE " + self._ref_brut]
		if self.descriere:
			r.append("#DESCRIPTION " + self._descriere_bruta)
		return r


class Buchet(object):
	"""A bouquet file: name (#NAME full, with " (TV)" when it has it), entries (Entry tuple)."""
	__slots__ = ("id", "nume", "intrari", "crlf", "_nume_brut")

	def __init__(self, id_, nume, intrari, crlf=True):
		self.id = id_
		self._nume_brut = nume
		self.nume = text_lista(nume)
		self.intrari = tuple(intrari)
		self.crlf = crlf

	@property
	def radio(self):
		return self.id.endswith(".radio")

	def cu(self, nume=None, intrari=None):
		if nume is not None:
			nume = curat_nume(nume, LUNGIME_MAXIMA - 6)
		return Buchet(self.id, self._nume_brut if nume is None else nume, self.intrari if intrari is None else intrari,
			self.crlf)

	def text(self):
		sf = "\r\n" if self.crlf else "\n"
		r = ["#NAME " + self._nume_brut]
		for i in self.intrari:
			r.extend(i.randuri())
		return sf.join(r) + sf


def citeste_buchet(fisier, text, numar_id):
	"""Text of a bouquet -> Bouquet. numar_id() returns the entry IDs. Reading stops at the first empty line."""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "surrogateescape")
	crlf = "\r\n" in text
	nume = ""
	intrari = []
	ultima = None
	for rand in text.split("\n"):
		if rand.endswith("\r"):
			rand = rand[:-1]
		if not rand:
			break
		if not rand.startswith("#"):
			continue
		if rand.startswith("#SERVICE"):
			ref = rand[10:] if rand[8:9] == ":" else rand[9:]
			ref = ref.strip()
			if not Referinta(ref).valida:
				ultima = None
				continue
			intrari.append([ref, None])
			ultima = intrari[-1]
		elif rand.startswith("#DESCRIPTION") and ultima is not None:
			ultima[1] = rand[14:] if rand[12:13] == ":" else rand[13:]
			ultima = None
		elif rand.startswith("#NAME "):
			nume = rand[6:]
			ultima = None
		else:
			ultima = None
	return Buchet(fisier, nume, [Intrare(numar_id(), r, d) for r, d in intrari], crlf)


def fara_mod(nume):
	for coada in (" (TV)", " (Radio)"):
		if nume.endswith(coada):
			return nume[:-len(coada)]
	return nume


def cu_mod(nume, radio):
	return "%s (%s)" % (nume, "Radio" if radio else "TV")


def id_buchet_nou(nume, radio, existente, prefix="userbouquet"):
	"""Filename of a new bouquet: userbouquet.<clean_name>.tv, unique."""
	baza = re.sub(r"[^a-z0-9]+", "_", fara_diacritice(nume).lower()).strip("_")[:40] or "buchet"
	coada = "radio" if radio else "tv"
	cand = "%s.%s.%s" % (prefix, baza, coada)
	n = 2
	while cand in existente:
		cand = "%s.%s_%d.%s" % (prefix, baza, n, coada)
		n += 1
	return cand


# ---------------------------------------------------------------- entire /etc/enigma2 folder

class Date(object):
	"""Everything the editor reads: lamedb, bouquets (linked and unlinked), parental lists, satellites."""

	def __init__(self):
		self.lamedb = Lamedb()
		self.buchete = {}           # file id -> Bouquet
		self.originale = {}         # file id -> text on disk (None for newly created bouquets)
		self.blacklist = ()         # file lines, in order
		self.whitelist = ()
		self.sateliti = {}          # position 0..3599 -> name
		self.lamedb5 = False        # exists /etc/enigma2/lamedb5 (not written; only included in backup)
		self._id = [0]

	def id_nou(self):
		self._id[0] += 1
		return self._id[0]


def _citeste_fisier(cale):
	try:
		with open(cale, "rb") as f:
			return f.read()
	except (IOError, OSError):
		return None


def citeste_dosar(director=DIRECTOR, lamedb_memorie=None, sateliti=None, date=None):
	"""Folder -> Date. lamedb_memorie = bytes of the list from enigma2 memory (saveServicelist), used instead of those
	on disk when they match (they have PIDs learned from the last write)."""
	d = date or Date()
	db = None
	if lamedb_memorie:
		try:
			db = citeste_lamedb(lamedb_memorie)
		except Stricat:
			db = None
	if db is None:
		text = _citeste_fisier(os.path.join(director, "lamedb"))
		if text:
			db = citeste_lamedb(text)
		else:
			db = Lamedb()
	d.lamedb = db
	d.lamedb5 = os.path.exists(os.path.join(director, "lamedb5"))
	vazute = set()

	def incarca(fisier):
		if fisier in vazute or not _NUME_FISIER.match(fisier):
			return
		vazute.add(fisier)
		text = _citeste_fisier(os.path.join(director, fisier))
		if text is None:
			if fisier in ("bouquets.tv", "bouquets.radio"):
				d.buchete[fisier] = Buchet(fisier, "Bouquets (%s)" % ("Radio" if fisier.endswith("radio") else "TV"),
					())
				d.originale[fisier] = None
			return
		b = citeste_buchet(fisier, text, d.id_nou)
		d.buchete[fisier] = b
		d.originale[fisier] = text
		for i in b.intrari:
			f = i.fisier
			if f and i.fel in ("subbuchet", "alternative"):
				incarca(f)

	incarca("bouquets.tv")
	incarca("bouquets.radio")
	try:
		nume = sorted(os.listdir(director))
	except OSError:
		nume = []
	for f in nume:
		if f in vazute:
			continue
		if (f.startswith("userbouquet.") or f.startswith("subbouquet.")) and (f.endswith(".tv") or f.endswith(".radio")):
			text = _citeste_fisier(os.path.join(director, f))
			if text is not None and _NUME_FISIER.match(f):
				d.buchete[f] = citeste_buchet(f, text, d.id_nou)
				d.originale[f] = text
	d.blacklist = _citeste_lista(os.path.join(director, "blacklist"))
	d.whitelist = _citeste_lista(os.path.join(director, "whitelist"))
	d.sateliti = citeste_sateliti(sateliti or cale_sateliti())
	return d


def _citeste_lista(cale):
	text = _citeste_fisier(cale)
	if not text:
		return ()
	return tuple(r.strip() for r in text.decode("utf-8", "surrogateescape").split("\n") if r.strip())


def citeste_sateliti(cale=None):
	"""{position 0..3599: name} from satellites.xml (satellites only, no transponders); default is what the kernel reads.
	Same positions as the kernel (stare_sateliti): {} when the file is missing, cannot be read, or is not well-formed XML;
	at the same position twice, the last name remains, as in the dictionary made by readSatellites."""
	rez = {}
	for p, nume in stare_sateliti(cale or cale_sateliti())[1] or ():
		rez[p] = nume
	return rez


def _t(text):
	"""Translation of enigma2 (_ from builtins); on PC text as is."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def text_pozitie(poz):
	"""19,2°E / 30,0°W / Cablu / Terestru."""
	if poz == POZ_CABLU:
		return _t("Cablu")
	if poz == POZ_TERESTRU:
		return _t("Terestru")
	if poz is None:
		return ""
	if poz > 1800:
		return ("%.1f°W" % ((3600 - poz) / 10.0)).replace(".", ",")
	return ("%.1f°E" % (poz / 10.0)).replace(".", ",")


def poz_din_ns(ns):
	sus = ns >> 16
	if sus == 0xFFFF:
		return POZ_CABLU
	if sus == 0xEEEE:
		return POZ_TERESTRU
	if 0 <= sus < 3600:
		return sus
	return None


def ordine_pozitie(poz):
	"""Cable, terrestrial, then from west to east."""
	if poz == POZ_CABLU:
		return (0, 0)
	if poz == POZ_TERESTRU:
		return (1, 0)
	if poz is None:
		return (3, 0)
	return (2, poz - 3600 if poz > 1800 else poz)
