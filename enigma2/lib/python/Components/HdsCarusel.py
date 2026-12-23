# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCarusel.py: DSM-CC object carousel reader, through which some channels send their HbbTV application only in the
# signal (without an internet address). From the service's DSM-CC sections (table_id 0x3B: DSI and DII, 0x3C: DDB, 0x3D:
# stream events) it reconstructs modules with their versions (decompressed with zlib when the DII requires it), unpacks
# BIOP messages (service gateway, folders, files, streams, and stream events) and writes the file tree to a folder,
# with a JSON file alongside: what was read, what is missing, and why.
#
# Standards: ISO/IEC 13818-6 (DSM-CC: DSI, DII, DDB, their sections, transactionId), ETSI EN 301 192 (object carousel
# in DVB, data_broadcast_id, tracks 0x0B / 0x0C), ETSI TR 101 202 (BIOP in DVB: IOR, ObjectLocation, ConnBinder,
# taps, ModuleInfo, compressed_module_descriptor, File / Directory / ServiceGateway / Stream / StreamEvent messages),
# ETSI TS 102 809 and TS 102 796 (transport_protocol_descriptor 0x0001 from AIT: component_tag of the track with the
# DSI). Code written from scratch. The common part with stream analysis (sections, PMT, AIT, DSM-CC message header,
# DDB, demux filters) comes from Components/HdsAnalizaFlux.py, not copied here.
#
# Tracks: association_tag from taps are searched in association_tag_descriptor (0x14) from PMT, then its low byte in
# component_tags from stream_identifier_descriptor (0x52). A tag that is not in the PMT (it happens: a true carousel
# has the 9 tag in DSI and DII, and its track has component_tag 42) is searched on the DSI track; likewise a tag from
# deferred_association_tags_descriptor (0x15, another service's track, unused here). DDB blocks match by (downloadId,
# moduleId, moduleVersion), regardless of the track they arrive on. A DII is recognized by downloadId and the 1-15
# bits of the transactionId (the "identification" part), which do not change during updates.
#
# Versions: a module is kept by (downloadId, moduleId). A DII with a different module version (or different size) starts
# collecting the new version; the old, complete version remains in the tree until the new one is ready. A new DSI (different
# transactionId or different gateway) means the tree is rebuilt from the gateway; files no longer in the carousel disappear
# at the next write (scrie_arbore always recreates the entire folder). `versiune` increases with every change that requires
# the tree again.
#
# Limits (receiver memory is small, and data comes from satellite, so it is unreliable): MAX_MODUL bytes per module as
# it arrives, MAX_MODUL_DESFACUT after decompression (and never over original_size from DII), MAX_CARUSEL on everything
# kept in memory, MAX_ASTEPTARE blocks arriving before their DII, MAX_FISIERE, MAX_ADANCIME and MAX_ARBORE_OCTETI
# in the tree. Names from the carousel never leave the folder: empty names, "." and "..", "/", "\", control
# characters and names that are too long are rejected (nume_sigur); the tree is written to a new folder, with O_EXCL.
#
# Trei parti:
# - clean part (without enigma2, tested on PC): fast CRC, DSI, DII, IOR, BIOP, stream events, Carousel (state),
#   tree() and scrie_arbore(), linking with PMT and AIT (harta_pmt, pid_dsi);
# - capture file (sections saved on receiver by capture tool): citeste_captura, din_captura;
# - running on PC: python3 HdsCarusel.py CAPTURE FOLDER (tree from capture, summary on screen).
# Reading from receiver demux is in Components/HdsCaruselDemux.py.

from __future__ import absolute_import

import json
import os
import shutil
import struct
import sys
import zlib

try:
	from Components import HdsAnalizaFlux as A
except ImportError:  # on PC (tests, command line): module folder is in sys.path
	import HdsAnalizaFlux as A

# ---------------------------------------------------------------- numbers from standards

TID_DSI_DII, TID_DDB, TID_EVENIMENTE = 0x3B, 0x3C, 0x3D
MSG_DSI, MSG_DII, MSG_DDB = 0x1006, 0x1002, 0x1003
TAG_OPTIUNI_LITE, TAG_BIOP = 0x49534F05, 0x49534F06       # LiteOptionsProfileBody, BIOPProfileBody
TAG_LEGATURA, TAG_LOCATIE = 0x49534F40, 0x49534F50        # ConnBinder, ObjectLocation
FOLOSIRE_NPT, FOLOSIRE_STARE_EVENIMENTE = 0x000B, 0x000C   # STR_NPT_USE, STR_STATUS_AND_EVENT_USE
FOLOSIRE_EVENIMENTE, FOLOSIRE_STARE = 0x000D, 0x000E       # STR_EVENT_USE, STR_STATUS_USE
FOLOSIRE_DII, FOLOSIRE_OBIECT = 0x0016, 0x0017             # BIOP_DELIVERY_PARA_USE, BIOP_OBJECT_USE
FOLOSIRE_ES, FOLOSIRE_PROGRAM = 0x0018, 0x0019             # BIOP_ES_USE, BIOP_PROGRAM_USE
D_COMPRIMAT = 0x09        # compressed_module_descriptor (userInfo from ModuleInfo)
D_NPT = 0x17              # NPT_reference_descriptor (0x3D)
D_EVENIMENT = 0x1A        # stream_event_descriptor (0x3D)
D_TIP_CONTINUT = 0x72     # content_type_descriptor (file objectInfo)
D_ASOCIERE = 0x14         # association_tag_descriptor (PMT)
D_COMPONENTA = 0x52       # stream_identifier_descriptor (PMT)
D_CARUSEL = 0x13          # carousel_identifier_descriptor (PMT)
D_DATE = 0x66             # data_broadcast_id_descriptor (PMT)
PROTOCOL_CARUSEL = 0x0001

FISIER, DOSAR, POARTA, FLUX, EVENIMENT = "fil", "dir", "srg", "str", "ste"
_TIPURI_LUNGI = {"DSM::File": FISIER, "DSM::Directory": DOSAR, "DSM::ServiceGateway": POARTA, "DSM::Stream": FLUX,
	"BIOP::StreamEvent": EVENIMENT, "DSM::StreamEvent": EVENIMENT}
_DOSARE = (DOSAR, POARTA)

# carousel tracks from PMT: stream_type (ISO/IEC 13818-6 types B, C, D) and data_broadcast_id (EN 301 192 and
# DVB registry: 0x0007 object carousel, 0x00F0 MHP, 0x0123 HbbTV)
TIPURI_DSMCC = (0x0B, 0x0C, 0x0D)
DATE_CARUSEL = (0x0007, 0x00F0, 0x0123)

# ---------------------------------------------------------------- limits

MAX_SECTIUNE = 4096
MAX_MODUL = 4 * 1024 * 1024            # a module as it arrives (before decompression)
MAX_MODUL_DESFACUT = 8 * 1024 * 1024   # a decompressed module
MAX_CARUSEL = 16 * 1024 * 1024         # everything a carousel holds in memory (blocks, whole modules, waiting)
MAX_MODULE = 512                       # modules in a DII
MAX_DII = 16                           # DIIs kept (each with its downloadId and transactionId)
MAX_ASTEPTARE = 256                    # DDB blocks arrived before their DII
MAX_ASTEPTARE_OCTETI = 1024 * 1024
MAX_OBIECTE = 4096                     # BIOP messages in a module
MAX_LEGATURI = 4096                    # links in a directory
MAX_TAPS = 16
MAX_FISIERE = 4096                     # files in the tree
MAX_ADANCIME = 24                      # nested directories
MAX_ARBORE_OCTETI = 32 * 1024 * 1024   # bytes of all written files (a file can be linked multiple times)
MAX_NUME = 255                         # bytes of a name
MAX_EVENIMENTE = 64                    # remembered stream events
MAX_ERORI = 64
MAX_REPETARI = 512                     # fingerprints of already unpacked 0x3B / 0x3D sections

# ---------------------------------------------------------------- small tools

_u16, _u32 = A._u16, A._u32


def _tip(octeti):
	"""objectKind / type_id ("fil\\0" or long form "DSM::File") -> FILE, DIRECTORY, GATEWAY, STREAM, EVENT or the text."""
	t = bytes(octeti).split(b"\0")[0].decode("latin-1")
	return _TIPURI_LUNGI.get(t, t)


_INVERS = bytes(int("{0:08b}".format(i)[::-1], 2) for i in range(256))


def crc_bun(s):
	"""The section, with CRC_32 at the end, has a good CRC (CRC-32/MPEG-2). Same answer as HdsAnalizaFlux.crc32_mpeg(s) == 0,
	but done by zlib: MPEG-2 CRC (non-reflected) of bytes is the mirror of zlib CRC (reflected) of the same bytes with
	bits flipped; the 0 remainder of one is the 0xFFFFFFFF remainder of the other. A 4 KiB section costs microseconds, not
	milliseconds like a Python loop."""
	return (zlib.crc32(bytes(s).translate(_INVERS)) & 0xFFFFFFFF) == 0xFFFFFFFF


def crc32_mpeg(date):
	"""CRC-32/MPEG-2 of bytes (for sections made by tools and tests), via zlib."""
	c = (zlib.crc32(bytes(date).translate(_INVERS)) & 0xFFFFFFFF) ^ 0xFFFFFFFF
	return int("{0:032b}".format(c)[::-1], 2)


def _taps(b, i, capat, n):
	"""n BIOP taps from i (id, use, association_tag, selector) -> ([{"id", "use", "association", "transaction",
	"timeout"}], position after), or (None, end) at a cut. Selector type 0x0001 (of a DII) gives
	transactionId and timeout."""
	rez = []
	for _k in range(n):
		if i + 7 > capat:
			return None, capat
		sl = b[i + 6]
		if i + 7 + sl > capat:
			return None, capat
		t = {"id": _u16(b, i), "folosire": _u16(b, i + 2), "asociere": _u16(b, i + 4), "tranzactie": None, "termen": None}
		if sl >= 10 and _u16(b, i + 7) == 0x0001:
			t["tranzactie"], t["termen"] = _u32(b, i + 9), _u32(b, i + 13)
		if len(rez) < MAX_TAPS:
			rez.append(t)
		i += 7 + sl
	return rez, i


# ---------------------------------------------------------------- IOR, DSI, DII

def citeste_ior(b, i, capat):
	"""IOP::IOR (TR 101 202: type_id aligned to 4 bytes, taggedProfiles) -> ({"type", "carousel", "module", "version",
	"key", "taps", "alt_carusel"}, position after), or (None, end). From BIOPProfileBody: ObjectLocation (carouselId,
	moduleId, version, objectKey) and ConnBinder (taps); a LiteOptionsProfileBody (object in another carousel, on another
	service) is noted in "alt_carusel"."""
	if i + 4 > capat:
		return None, capat
	n = _u32(b, i)
	i += 4
	if n > 64 or i + n > capat:
		return None, capat
	rez = {"tip": _tip(b[i:i + n]), "carusel": None, "modul": None, "versiune": None, "cheie": b"", "taps": [],
		"alt_carusel": False}
	i += n + ((4 - n % 4) % 4)
	if i + 4 > capat:
		return None, capat
	profile = _u32(b, i)
	i += 4
	if profile > 16:
		return None, capat
	for _k in range(profile):
		if i + 8 > capat:
			return None, capat
		tag, lung = _u32(b, i), _u32(b, i + 4)
		i += 8
		if i + lung > capat:
			return None, capat
		if tag == TAG_BIOP:
			if not _profil_biop(b, i, i + lung, rez):
				return None, capat
		elif tag == TAG_OPTIUNI_LITE:
			rez["alt_carusel"] = True
		i += lung
	if rez["modul"] is None and not rez["alt_carusel"]:
		return None, capat
	return rez, i


def _profil_biop(b, i, capat, rez):
	"""BIOPProfileBody: profile_data_byte_order (0 = big-endian), liteComponents (ObjectLocation, ConnBinder, others
	skipped)."""
	if i + 2 > capat or b[i] != 0:
		return False
	j = i + 2
	for _k in range(b[i + 1]):
		if j + 5 > capat:
			return False
		tag, lung = _u32(b, j), b[j + 4]
		j += 5
		if j + lung > capat:
			return False
		if tag == TAG_LOCATIE:
			if lung < 9 or 9 + b[j + 8] > lung:
				return False
			rez["carusel"], rez["modul"] = _u32(b, j), _u16(b, j + 4)
			rez["versiune"] = (b[j + 6], b[j + 7])
			rez["cheie"] = bytes(b[j + 9:j + 9 + b[j + 8]])
		elif tag == TAG_LEGATURA and lung >= 1:
			taps, _x = _taps(b, j + 1, j + lung, b[j])
			if taps is None:
				return False
			rez["taps"] = taps
		j += lung
	return rez["modul"] is not None


def citeste_dsi(s):
	"""DSI section (0x3B, messageId 0x1006) of an object carousel -> {"transaction", "srg": service gateway
	IOR}, or None (other message, data carousel, corrupted form). privateData = ServiceGatewayInfo, which starts with
	the gateway IOR (type "srg" or "DSM::ServiceGateway")."""
	m = A.mesaj_dsmcc(s)
	if m is None or m[0] != MSG_DSI:
		return None
	_msg, tranzactie, i, capat = m
	i += 20                                   # serverId
	if i + 2 > capat:
		return None
	i += 2 + _u16(s, i)                       # compatibilityDescriptor
	if i + 2 > capat:
		return None
	n = _u16(s, i)
	i += 2
	ior, _j = citeste_ior(s, i, min(capat, i + n))
	if ior is None or ior["tip"] != POARTA or ior["alt_carusel"]:
		return None
	return {"tranzactie": tranzactie, "srg": ior}


def citeste_dii(s):
	"""DII section (0x3B, messageId 0x1002) -> {"transaction", "download", "block", "modules": [{"id",
	"size", "version", "taps", "label", "compressed", "method", "marime_desfacuta"}]}, or None. "label" = association_tag
	of tap BIOP_OBJECT_USE (block track)."""
	m = A.mesaj_dsmcc(s)
	if m is None or m[0] != MSG_DII:
		return None
	_msg, tranzactie, i, capat = m
	if i + 18 > capat:
		return None
	rez = {"tranzactie": tranzactie, "descarcare": _u32(s, i), "bloc": _u16(s, i + 4), "module": []}
	i += 16                                   # downloadId, blockSize, windowSize, ackPeriod, tCDownloadWindow/Scenario
	i += 2 + _u16(s, i)                       # compatibilityDescriptor
	if i + 2 > capat or rez["bloc"] == 0:
		return None
	n = _u16(s, i)
	i += 2
	for _k in range(n):
		if i + 8 > capat:
			return None
		lung = s[i + 7]
		if i + 8 + lung > capat:
			return None
		mod = {"id": _u16(s, i), "marime": _u32(s, i + 2), "versiune": s[i + 6], "taps": [], "eticheta": None,
			"comprimat": False, "metoda": None, "marime_desfacuta": None}
		_info_modul(mod, bytes(s[i + 8:i + 8 + lung]))
		if len(rez["module"]) < MAX_MODULE:
			rez["module"].append(mod)
		i += 8 + lung
	return rez


def _info_modul(mod, info):
	"""BIOP::ModuleInfo: moduleTimeOut, blockTimeOut, minBlockTime (4 bytes each), taps, userInfo with descriptors
	(compressed_module_descriptor 0x09: compression_method, original_size)."""
	if len(info) < 13:
		return
	taps, j = _taps(info, 13, len(info), info[12])
	if taps is None:
		return
	mod["taps"] = taps
	obiect = [t for t in taps if t["folosire"] == FOLOSIRE_OBIECT]
	if obiect:
		mod["eticheta"] = obiect[0]["asociere"]
	if j < len(info):
		for tag, c in A.descriptori(info, j + 1, min(len(info), j + 1 + info[j])):
			if tag == D_COMPRIMAT and len(c) >= 5:
				mod["comprimat"], mod["metoda"], mod["marime_desfacuta"] = True, c[0], _u32(c, 1)


def desfa(date, metoda, marime_desfacuta, maxim=MAX_MODUL_DESFACUT):
	"""Compressed module -> unpacked bytes, or None. compression_method with low 8 bits = deflate (as in the first
	byte of zlib header, RFC 1950; a real carousel puts 0x78). Read as zlib stream, then as deflate without header;
	never over original_size (when given) and over maximum; a stream that does not end is corrupted."""
	if metoda is not None and (metoda & 0x0F) != 8:
		return None
	limita = min(maxim, marime_desfacuta) if marime_desfacuta else maxim
	for w in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
		d = zlib.decompressobj(w)
		try:
			rez = d.decompress(bytes(date), limita + 1)
		except zlib.error:
			continue
		if len(rez) > limita or d.unconsumed_tail:
			return None
		if d.eof:
			return rez
	return None


def citeste_evenimente(s):
	"""Section 0x3D (DSMCC_descriptor_list) -> [{"id", "npt", "date"}] from stream_event_descriptor (0x1A: eventId,
	31 reserved bits, 33-bit eventNPT, privateDataByte). Other descriptors (NPT_reference 0x17 and others) are
	skipped. None when section is not 0x3D."""
	if not s or s[0] != TID_EVENIMENTE or len(s) < 12:
		return None
	rez = []
	for tag, c in A.descriptori(s, 8, len(s) - 4):
		if tag == D_EVENIMENT and len(c) >= 10:
			rez.append({"id": _u16(c, 0), "npt": ((c[5] & 0x01) << 32) | _u32(c, 6), "date": bytes(c[10:])})
	return rez


# ---------------------------------------------------------------- BIOP

def mesaje_biop(date, maxim=MAX_OBIECTE):
	"""BIOP messages of an entire module -> ({objectKey: object}, error or None). object = {"key", "type",
	"content" (file, memoryview from module, no copy), "tip_continut", "links" (folder, gate: [{"name": [bytes of
	each component], "type", "binding", "ior"}]), "description", "taps", "events" (stream, event)}. The first
	corrupted message stops module reading (the rest cannot be found)."""
	b = memoryview(bytes(date))
	rez = {}
	i, n = 0, len(b)
	while i < n:
		if len(rez) >= maxim:
			return rez, "prea multe obiecte"
		try:
			o, i = _mesaj(b, i, n)
		except (IndexError, ValueError, struct.error):
			o = None
		if o is None:
			return rez, "mesaj BIOP stricat la %d" % i
		rez[o["cheie"]] = o
	return rez, None


def _mesaj(b, i, n):
	"""A BIOP message from i: magic "BIOP", version 1.0, big-endian, message_type 0, message_size; objectKey, objectKind,
	objectInfo, serviceContextList, messageBody. -> (object, position after) or (None, i)."""
	if i + 12 > n or bytes(b[i:i + 4]) != b"BIOP" or b[i + 4] != 1 or b[i + 6] != 0 or b[i + 7] != 0:
		return None, i
	capat = i + 12 + _u32(b, i + 8)
	if capat > n:
		return None, i
	j = i + 12
	cheie = bytes(b[j + 1:j + 1 + b[j]])
	j += 1 + b[j]
	fl = _u32(b, j)
	if fl > 64:
		return None, i
	tip = _tip(b[j + 4:j + 4 + fl])
	j += 4 + fl
	il = _u16(b, j)
	info = b[j + 2:j + 2 + il]
	j += 2 + il
	contexte = b[j]
	j += 1
	for _k in range(contexte):
		j += 6 + _u16(b, j + 4)
	corp = _u32(b, j)
	j += 4
	if j + corp > capat or len(info) != il:
		return None, i
	o = {"cheie": cheie, "tip": tip, "continut": None, "tip_continut": u"", "legaturi": [], "descriere": u"", "taps": [],
		"evenimente": []}
	if tip == FISIER:
		cl = _u32(b, j)
		if 4 + cl > corp:
			return None, i
		o["continut"] = b[j + 4:j + 4 + cl]
		if il >= 8:
			for tag, c in A.descriptori(info, 8, il):
				if tag == D_TIP_CONTINUT and not o["tip_continut"]:
					o["tip_continut"] = bytes(c).decode("latin-1")
	elif tip in _DOSARE:
		o["legaturi"] = _legaturi(b, j, j + corp)
		if o["legaturi"] is None:
			return None, i
	elif tip in (FLUX, EVENIMENT):
		_flux(o, info, b, j, j + corp)
	return o, capat


def _legaturi(b, j, capat):
	"""Body of a directory or gateway: bindings_count, then each link (name components id/kind,
	bindingType, IOR, objectInfo) -> list, or None at a cut."""
	n = _u16(b, j)
	j += 2
	rez = []
	for _k in range(n):
		if len(rez) >= MAX_LEGATURI or j >= capat:
			return None
		componente = b[j]
		j += 1
		nume, tip = [], u""
		for _c in range(componente):
			nume.append(bytes(b[j + 1:j + 1 + b[j]]))
			j += 1 + b[j]
			tip = _tip(b[j + 1:j + 1 + b[j]])
			j += 1 + b[j]
		legare = b[j]
		ior, j = citeste_ior(b, j + 1, capat)
		if ior is None or j + 2 > capat:
			return None
		j += 2 + _u16(b, j)                   # objectInfo of the link (file: ContentSize on 8 bytes)
		if j > capat:
			return None
		rez.append({"nume": nume, "tip": tip or ior["tip"], "legare": legare, "ior": ior})
	return rez


def _info_flux(info, cu_nume, micro):
	"""Stream::Info_T (aDescription, aDuration = aSeconds on 4 bytes and aMicroSeconds on `micro` bytes, audio,
	video, data) and, at event, EventList_T (eventNames_count, names) -> (description, [names]), or None at a cut."""
	if len(info) < 1 or 1 + info[0] > len(info):
		return None
	descriere = bytes(info[1:1 + info[0]]).split(b"\0")[0].decode("latin-1")
	k = 1 + info[0] + 4 + micro + 3
	if k > len(info):
		return None
	nume = []
	if cu_nume:
		if k + 2 > len(info):
			return None
		n = _u16(info, k)
		k += 2
		for _e in range(n):
			if k >= len(info) or k + 1 + info[k] > len(info):
				return None
			nume.append(bytes(info[k + 1:k + 1 + info[k]]).split(b"\0")[0].decode("latin-1"))
			k += 1 + info[k]
	return descriere, nume


def _flux(o, info, b, j, capat):
	"""Stream (DSM::Stream) and stream event (BIOP::StreamEvent): objectInfo = Stream::Info_T, at event followed
	by event names; body = taps, at event followed by eventIds. aMicroSeconds has 32 bits in TS 102 809 and
	16 in TR 101 202: try 32, then 16, and choose the form where the number of names is that of eventIds."""
	ids = []
	if j < capat:
		taps, j = _taps(b, j + 1, capat, b[j])
		o["taps"] = taps or []
		if taps is not None and o["tip"] == EVENIMENT and j < capat:
			ids = [_u16(b, j + 1 + 2 * k) for k in range(b[j]) if j + 3 + 2 * k <= capat]
	ales = rezerva = None
	for micro in (4, 2):
		x = _info_flux(info, o["tip"] == EVENIMENT, micro)
		if x is None:
			continue
		if rezerva is None:
			rezerva = x
		if o["tip"] != EVENIMENT or len(x[1]) == len(ids):
			ales = x
			break
	o["descriere"], nume = ales or rezerva or (u"", [])
	o["evenimente"] = [{"nume": nume[k] if k < len(nume) else u"", "id": ids[k] if k < len(ids) else None}
		for k in range(max(len(nume), len(ids)))]


def nume_sigur(octeti):
	"""A name from the carousel -> the text used on disk, or None when it cannot be used safely: empty, "." or "..", with "/"
	or "\\", with control characters or NUL in the middle, longer than MAX_NUME bytes. The NUL terminator at the end (some
	carousels include it) is removed. UTF-8, otherwise Latin-1."""
	b = bytes(octeti).rstrip(b"\0")
	if not b or len(b) > MAX_NUME:
		return None
	try:
		t = b.decode("utf-8")
	except UnicodeDecodeError:
		t = b.decode("latin-1")
	if t in (u".", u"..") or u"/" in t or u"\\" in t or any(ord(ch) < 0x20 or 0x7F <= ord(ch) < 0xA0 for ch in t):
		return None
	return t


# ---------------------------------------------------------------- module and carousel

class Modul(object):
	"""A module (downloadId, moduleId) in the version announced by DII: blocks (how many `bloc` bytes, the last one shorter),
	then, whole, the data (decompressed if the DII requires it) and BIOP objects. `octeti` = how much fits in memory."""

	def __init__(self, descarcare, info, bloc):
		self.descarcare = descarcare
		self.info = info
		self.id = info["id"]
		self.versiune = info["versiune"]
		self.marime = info["marime"]
		self.bloc = bloc
		self.n = max(1, (self.marime + bloc - 1) // bloc)
		self.blocuri = {}
		self.octeti = 0
		self.date = None
		self.obiecte = None
		self.eroare = None

	def lungime_bloc(self, nr):
		return self.bloc if nr < self.n - 1 else self.marime - self.bloc * (self.n - 1)

	def pune(self, nr, date):
		"""A DDB block. -> True when the module is filled (then finish() is called)."""
		self.blocuri[nr] = date
		self.octeti += len(date)
		return len(self.blocuri) == self.n

	def incheie(self):
		"""Blocks -> data and BIOP objects; blocks are released. -> True if the module is good."""
		date = b"".join(self.blocuri[k] for k in range(self.n))
		self.blocuri = {}
		self.octeti = 0
		if self.info.get("comprimat"):
			date = desfa(date, self.info.get("metoda"), self.info.get("marime_desfacuta"))
			if date is None:
				self.eroare = "decomprimarea a cazut"
				return False
		self.obiecte, eroare = mesaje_biop(date)
		if eroare and not self.obiecte:
			self.eroare = eroare
			self.obiecte = None
			return False
		if eroare:
			self.eroare = eroare
		self.date = date
		self.octeti = len(date)
		return True

	def gata(self):
		return self.obiecte is not None

	def rezumat(self):
		return {"descarcare": self.descarcare, "id": self.id, "versiune": self.versiune, "marime": self.marime,
			"comprimat": bool(self.info.get("comprimat")), "marime_desfacuta": self.info.get("marime_desfacuta"),
			"blocuri": "%d/%d" % (self.n if self.gata() else len(self.blocuri), self.n), "gata": self.gata(),
			"eticheta": self.info.get("eticheta"), "eroare": self.eroare}


class Carusel(object):
	"""State of an object carousel, fed with sections (section(s, pid)), from a single thread. It does not read anything by
	itself and does not write anything to disk: tree() gives the current tree, scrie_arbore() saves it to disk.

	verifica_crc: CRC is verified in Python (fast, via zlib) on each used section; a section that repeats one
	already unpacked (same header and same CRC) or a block we already have is skipped before verification."""

	def __init__(self, verifica_crc=True, maxim=MAX_CARUSEL):
		self.verifica_crc = verifica_crc
		self.maxim = maxim
		self.dsi = None
		self.pid_dsi = None
		self.dii = {}             # (downloadId, section extension) -> DII read, with "pid" and "order"
		self.module = {}          # (downloadId, moduleId) -> Module in the version of the last DII
		self.vechi = {}           # (downloadId, moduleId) -> Whole module from before, until the new one is ready
		self.asteptare = []       # (downloadId, moduleId, version, nr, data) arrived before their DII
		self.asteptare_octeti = 0
		self.evenimente = []      # stream events (0x3D), newest at the queue
		self.tinuti = 0           # bytes held in modules (blocks and data)
		self.versiune = 0
		self.erori = []
		self._repetari = {}
		self._ordine = 0
		self.contoare = {"sectiuni": 0, "alte": 0, "stricate": 0, "crc": 0, "dsi": 0, "dii": 0, "ddb": 0, "blocuri": 0,
			"dubluri": 0, "asteptare": 0, "evenimente": 0, "actualizari": 0, "prea_mult": 0, "module_gata": 0}

	# ------------------------------------------------ input

	def sectiune(self, s, pid=None):
		"""A section read from the demux or capture (with or without padding). -> True when the tree has changed (a new
		complete module, different DSI)."""
		self.contoare["sectiuni"] += 1
		b = bytes(s or b"")
		if len(b) < 12 or b[0] not in (TID_DSI_DII, TID_DDB, TID_EVENIMENTE):
			self.contoare["alte"] += 1
			return False
		n = ((b[1] & 0x0F) << 8) | b[2]
		if not (b[1] & 0x80) or n < 9 or 3 + n > len(b) or 3 + n > MAX_SECTIUNE:
			self.contoare["stricate"] += 1
			return False
		b = b[:3 + n]
		if b[0] == TID_DDB:
			return self._ddb(b)
		cheie = (b[0], b[3], b[4], b[5])
		if self._repetari.get(cheie) == b[-4:]:
			return False
		if self.verifica_crc and not crc_bun(b):
			self.contoare["crc"] += 1
			return False
		if len(self._repetari) >= MAX_REPETARI:
			self._repetari.clear()
		self._repetari[cheie] = b[-4:]
		if b[0] == TID_EVENIMENTE:
			return self._evenimente(b, pid)
		m = A.mesaj_dsmcc(b)
		if m is None:
			self.contoare["stricate"] += 1
			return False
		if m[0] == MSG_DSI:
			return self._dsi(b, pid)
		if m[0] == MSG_DII:
			return self._dii(b, pid)
		self.contoare["alte"] += 1
		return False

	def _eroare(self, text):
		if text not in self.erori:
			if len(self.erori) >= MAX_ERORI:
				self.erori.pop(0)
			self.erori.append(text)

	def _dsi(self, b, pid):
		d = citeste_dsi(b)
		if d is None:
			self.contoare["stricate"] += 1
			self._eroare("DSI fara poarta de carusel de obiecte")
			return False
		self.contoare["dsi"] += 1
		if self.dsi is not None and self.dsi == d:
			return False
		if self.dsi is not None:
			self.contoare["actualizari"] += 1
		self.dsi, self.pid_dsi = d, pid
		self.versiune += 1
		return True

	def _dii(self, b, pid):
		d = citeste_dii(b)
		if d is None:
			self.contoare["stricate"] += 1
			self._eroare("DII stricat")
			return False
		self.contoare["dii"] += 1
		# A DII is recognized by downloadId and the "identification" part of the transactionId (bits 1-15, TS
		# 102 809 B.2.5.2): bit 0 and the upper bits change with every update.
		cheie_dii = (d["descarcare"], d["tranzactie"] & 0xFFFE)
		vechi = self.dii.get(cheie_dii)
		if vechi is not None and vechi["tranzactie"] != d["tranzactie"]:
			self.contoare["actualizari"] += 1
		self._ordine += 1
		d["pid"], d["ordine"] = pid, self._ordine
		self.dii[cheie_dii] = d
		if len(self.dii) > MAX_DII:
			del self.dii[min(self.dii, key=lambda k: self.dii[k]["ordine"])]
		schimbat = False
		for info in d["module"]:
			cheie = (d["descarcare"], info["id"])
			mod = self.module.get(cheie)
			if mod is not None and mod.versiune == info["versiune"] and mod.marime == info["marime"] and \
					mod.bloc == d["bloc"]:
				continue
			nou = Modul(d["descarcare"], info, d["bloc"])
			if info["marime"] > MAX_MODUL:
				nou.eroare = "modul prea mare (%d octeti)" % info["marime"]
				self._eroare("modulul %d: %s" % (info["id"], nou.eroare))
			if mod is not None:
				self.tinuti -= mod.octeti
				if mod.gata():
					self._scoate_vechi(cheie)
					self.vechi[cheie] = mod
					self.tinuti += mod.octeti
			self.module[cheie] = nou
			schimbat = self._din_asteptare(nou) or schimbat
		return schimbat

	def _scoate_vechi(self, cheie):
		v = self.vechi.pop(cheie, None)
		if v is not None:
			self.tinuti -= v.octeti

	def _ddb(self, b):
		self.contoare["ddb"] += 1
		d = A.citeste_ddb(b)
		if d is None:
			self.contoare["stricate"] += 1
			return False
		descarcare, modul, versiune, nr, date = d
		mod = self.module.get((descarcare, modul))
		if mod is None or mod.versiune != versiune:
			if self.verifica_crc and not crc_bun(b):
				self.contoare["crc"] += 1
				return False
			self._asteapta(descarcare, modul, versiune, nr, date)
			return False
		if mod.gata() or mod.eroare or nr in mod.blocuri:
			self.contoare["dubluri"] += 1
			return False
		if self.verifica_crc and not crc_bun(b):
			self.contoare["crc"] += 1
			return False
		return self._pune(mod, nr, date)

	def _asteapta(self, descarcare, modul, versiune, nr, date):
		for x in self.asteptare:
			if x[:4] == (descarcare, modul, versiune, nr):
				return
		while self.asteptare and (len(self.asteptare) >= MAX_ASTEPTARE or
				self.asteptare_octeti + len(date) > MAX_ASTEPTARE_OCTETI):
			self.asteptare_octeti -= len(self.asteptare.pop(0)[4])
		if len(date) <= MAX_ASTEPTARE_OCTETI:
			self.asteptare.append((descarcare, modul, versiune, nr, date))
			self.asteptare_octeti += len(date)
			self.contoare["asteptare"] += 1

	def _din_asteptare(self, mod):
		schimbat = False
		ramase = []
		for x in self.asteptare:
			if x[0] == mod.descarcare and x[1] == mod.id and x[2] == mod.versiune:
				self.asteptare_octeti -= len(x[4])
				if not mod.gata() and not mod.eroare and x[3] not in mod.blocuri:
					schimbat = self._pune(mod, x[3], x[4]) or schimbat
			else:
				ramase.append(x)
		self.asteptare = ramase
		return schimbat

	def _pune(self, mod, nr, date):
		if mod.eroare:
			return False
		if nr >= mod.n or len(date) != mod.lungime_bloc(nr):
			self.contoare["stricate"] += 1
			self._eroare("modulul %d: blocul %d are alta lungime" % (mod.id, nr))
			return False
		if self.tinuti + self.asteptare_octeti + len(date) > self.maxim:
			self.contoare["prea_mult"] += 1
			self._eroare("caruselul trece de %d octeti" % self.maxim)
			return False
		self.contoare["blocuri"] += 1
		inainte = mod.octeti
		plin = mod.pune(nr, date)
		self.tinuti += mod.octeti - inainte
		if not plin:
			return False
		inainte = mod.octeti
		bun = mod.incheie()
		self.tinuti += mod.octeti - inainte
		cheie = (mod.descarcare, mod.id)
		if not bun:
			self._eroare("modulul %d versiunea %d: %s" % (mod.id, mod.versiune, mod.eroare))
			return False
		if mod.eroare:
			self._eroare("modulul %d versiunea %d: %s" % (mod.id, mod.versiune, mod.eroare))
		self._scoate_vechi(cheie)
		if self.tinuti > self.maxim:
			self.contoare["prea_mult"] += 1
			self._eroare("caruselul trece de %d octeti" % self.maxim)
		self.contoare["module_gata"] += 1
		self.versiune += 1
		return True

	def _evenimente(self, b, pid):
		ev = citeste_evenimente(b)
		if ev is None:
			return False
		for e in ev:
			self.contoare["evenimente"] += 1
			e["pid"], e["versiune"], e["extensie"] = pid, (b[5] >> 1) & 0x1F, (b[3] << 8) | b[4]
			self.evenimente.append(e)
		del self.evenimente[:-MAX_EVENIMENTE]
		return False

	# ------------------------------------------------ output

	def modul_gata(self, descarcare, modul):
		"""The newest complete version of the module, or None."""
		cheie = (descarcare, modul)
		m = self.module.get(cheie)
		if m is not None and m.gata():
			return m
		return self.vechi.get(cheie)

	def obiect(self, ior):
		"""The object an IOR points to -> (object, None) or (None, missing part)."""
		if ior is None or ior.get("modul") is None:
			return None, "fara locatie"
		m = self.modul_gata(ior["carusel"], ior["modul"])
		if m is None:
			return None, "modulul %d" % ior["modul"]
		o = m.obiecte.get(ior["cheie"])
		if o is None:
			return None, "obiectul %s din modulul %d" % (ior["cheie"].hex(), ior["modul"])
		return o, None

	def module_lipsa(self):
		"""Modules of the last DII that are not yet complete (nor in the old version)."""
		return sorted(m.id for k, m in self.module.items() if self.modul_gata(*k) is None)

	def arbore(self, maxim_fisiere=MAX_FISIERE, maxim_octeti=MAX_ARBORE_OCTETI, maxim_adancime=MAX_ADANCIME):
		"""The current tree, started from the service gate (DSI) -> {"complete", "files": [(path as tuple of names,
		object)], "folders": [paths, parents before children], "streams": [(path, object)], "missing": [what is missing],
		"errors": [...], "bytes"}. Each folder is opened only once (loops and folders linked twice are stopped and
		reported); names rejected by nume_sigur are not included."""
		rez = {"complet": False, "fisiere": [], "dosare": [], "fluxuri": [], "lipsa": [], "erori": [], "octeti": 0}
		if self.dsi is None:
			rez["lipsa"].append("DSI")
			return rez
		poarta, lipsa = self.obiect(self.dsi["srg"])
		if poarta is None:
			rez["lipsa"].append(lipsa)
			return rez
		srg = self.dsi["srg"]
		vazute = {(srg["carusel"], srg["modul"], srg["cheie"])}
		coada = [((), poarta)]
		oprit = False
		while coada and not oprit:
			cale, o = coada.pop(0)
			nume_dosar = set()
			for leg in o["legaturi"]:
				aici = u"/".join(cale)
				if len(leg["nume"]) != 1:
					rez["erori"].append(u"%s: nume din %d bucati" % (aici, len(leg["nume"])))
					continue
				nume = nume_sigur(leg["nume"][0])
				if nume is None:
					rez["erori"].append(u"%s: nume respins %r" % (aici, leg["nume"][0][:40]))
					continue
				if nume in nume_dosar:
					rez["erori"].append(u"%s: numele %s de doua ori" % (aici, nume))
					continue
				nume_dosar.add(nume)
				c = cale + (nume,)
				ior = leg["ior"]
				if ior["alt_carusel"]:
					rez["erori"].append(u"%s: in alt carusel" % u"/".join(c))
					continue
				tinta, lipsa = self.obiect(ior)
				if tinta is None:
					if lipsa not in rez["lipsa"]:
						rez["lipsa"].append(lipsa)
					continue
				if tinta["tip"] in _DOSARE:
					semn = (ior["carusel"], ior["modul"], ior["cheie"])
					if semn in vazute:
						rez["erori"].append(u"%s: dosar deja deschis (bucla)" % u"/".join(c))
						continue
					if len(c) > maxim_adancime:
						rez["erori"].append(u"%s: prea adanc" % u"/".join(c))
						continue
					vazute.add(semn)
					rez["dosare"].append(c)
					coada.append((c, tinta))
				elif tinta["tip"] == FISIER:
					marime = len(tinta["continut"])
					if len(rez["fisiere"]) >= maxim_fisiere or rez["octeti"] + marime > maxim_octeti:
						rez["erori"].append(u"prea multe fisiere sau octeti; oprit la %s" % u"/".join(c))
						oprit = True
						break
					rez["fisiere"].append((c, tinta))
					rez["octeti"] += marime
				elif tinta["tip"] in (FLUX, EVENIMENT):
					rez["fluxuri"].append((c, tinta))
				else:
					rez["erori"].append(u"%s: tip necunoscut %s" % (u"/".join(c), tinta["tip"]))
		rez["complet"] = not rez["lipsa"] and not oprit
		return rez


# ---------------------------------------------------------------- disk tree

_INTERZISE_WINDOWS = u'<>:"|?*'


def _pe_disc(nume):
	"""The name (already passed through nume_sigur) on the local file system: on Windows (running on PC) characters that
	Windows does not accept become "_"; on the receiver the name remains as is."""
	if os.name == "nt":
		return u"".join(u"_" if ch in _INTERZISE_WINDOWS else ch for ch in nume)
	return nume


def _sterge(cale):
	if os.path.islink(cale) or os.path.isfile(cale):
		os.remove(cale)
	elif os.path.isdir(cale):
		shutil.rmtree(cale, ignore_errors=True)


def scrie_arbore(arbore, dosar):
	"""Tree -> folder. Written first to folder + ".new" (deleted beforehand, so new and empty), with O_EXCL and without following
	symbolic links; then the old folder becomes folder + ".old", the new one takes its place, and the old one is deleted. ->
	(files written, errors)."""
	nou, vechi = dosar + ".nou", dosar + ".vechi"
	_sterge(nou)
	_sterge(vechi)
	os.makedirs(nou)
	baza = os.path.realpath(nou)
	erori = []
	for cale in arbore["dosare"]:
		try:
			os.mkdir(os.path.join(nou, *[_pe_disc(x) for x in cale]))
		except OSError as e:
			erori.append(u"%s: %s" % (u"/".join(cale), e))
	scrise = 0
	steaguri = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
	for cale, o in arbore["fisiere"]:
		p = os.path.join(nou, *[_pe_disc(x) for x in cale])
		if not os.path.realpath(p).startswith(baza + os.sep):
			erori.append(u"%s: in afara dosarului" % u"/".join(cale))
			continue
		try:
			fd = os.open(p, steaguri, 0o644)
		except OSError as e:
			erori.append(u"%s: %s" % (u"/".join(cale), e))
			continue
		with os.fdopen(fd, "wb") as f:
			f.write(o["continut"])
		scrise += 1
	if os.path.lexists(dosar):
		os.rename(dosar, vechi)
	os.rename(nou, dosar)
	_sterge(vechi)
	return scrise, erori


def manifest(carusel, arbore, extra=None):
	"""What is written next to the tree (folder + ".json"): the DSI, modules, files (with content type), streams
	and their events, missing parts, errors, counters, last stream events."""
	m = {"complet": arbore["complet"], "dsi": None, "module": [], "fisiere": [], "dosare": [], "fluxuri": [],
		"lipsa": list(arbore["lipsa"]), "erori": list(carusel.erori) + list(arbore["erori"]),
		"contoare": dict(carusel.contoare), "octeti_tinuti": carusel.tinuti, "versiune": carusel.versiune,
		"evenimente": [{"id": e["id"], "npt": e["npt"], "date": e["date"].hex(), "pid": e["pid"],
			"versiune": e["versiune"]} for e in carusel.evenimente]}
	if carusel.dsi is not None:
		srg = carusel.dsi["srg"]
		m["dsi"] = {"tranzactie": "%08x" % carusel.dsi["tranzactie"], "pid": carusel.pid_dsi, "carusel": srg["carusel"],
			"modul": srg["modul"], "cheie": srg["cheie"].hex(), "taps": srg["taps"]}
	m["module"] = [x.rezumat() for _k, x in sorted(carusel.module.items())]
	m["fisiere"] = [{"cale": u"/".join(c), "marime": len(o["continut"]), "tip": o["tip_continut"]}
		for c, o in arbore["fisiere"]]
	m["dosare"] = [u"/".join(c) for c in arbore["dosare"]]
	m["fluxuri"] = [{"cale": u"/".join(c), "tip": o["tip"], "descriere": o["descriere"], "evenimente": o["evenimente"],
		"taps": o["taps"]} for c, o in arbore["fluxuri"]]
	if extra:
		m.update(extra)
	return m


def scrie_json(cale, date):
	with open(cale + ".nou", "w", encoding="utf-8") as f:
		json.dump(date, f, indent=1, sort_keys=True, ensure_ascii=True)
	os.replace(cale + ".nou", cale)


# ---------------------------------------------------------------- PMT, AIT and DSI track

def harta_pmt(s):
	"""PMT section -> {"program", "labels": {component_tag (0x52): PID}, "associations": {association_tag (0x14): PID},
	"deferred": [association_tags from deferred_association_tags_descriptor (0x15), on another service], "carousels":
	[PIDs of carousel tracks, in the order from PMT], "ait": AIT PID or None, "carusel_id": from the first loop,
	"tracks": [{"pid", "type", "tag", "carusel_id", "data"}]}, or None."""
	s = A.sectiune(s)
	if s is None or s[0] != 0x02 or len(s) < 16:
		return None
	rez = {"program": _u16(s, 3), "etichete": {}, "asocieri": {}, "amanate": [], "carusele": [], "ait": None,
		"carusel_id": None, "piste": []}
	n = ((s[10] & 0x0F) << 8) | s[11]
	for tag, c in A.descriptori(s, 12, min(12 + n, len(s) - 4)):
		if tag == D_CARUSEL and len(c) >= 4:
			rez["carusel_id"] = _u32(c, 0)
		elif tag == 0x15 and len(c) >= 1:
			rez["amanate"] += [_u16(c, 1 + 2 * k) for k in range(c[0] // 2) if 3 + 2 * k <= len(c)]
	i, sfarsit = 12 + n, len(s) - 4
	while i + 5 <= sfarsit:
		tip, pid = s[i], _u16(s, i + 1) & 0x1FFF
		lung = ((s[i + 3] & 0x0F) << 8) | s[i + 4]
		p = {"pid": pid, "tip": tip, "tag": None, "carusel_id": None, "date": None}
		for tag, c in A.descriptori(s, i + 5, min(i + 5 + lung, sfarsit)):
			if tag == D_COMPONENTA and len(c) >= 1:
				p["tag"] = c[0]
				rez["etichete"].setdefault(c[0], pid)
			elif tag == D_ASOCIERE and len(c) >= 2:
				rez["asocieri"].setdefault(_u16(c, 0), pid)
			elif tag == 0x15 and len(c) >= 1:
				rez["amanate"] += [_u16(c, 1 + 2 * k) for k in range(c[0] // 2) if 3 + 2 * k <= len(c)]
			elif tag == D_CARUSEL and len(c) >= 4:
				p["carusel_id"] = _u32(c, 0)
			elif tag == D_DATE and len(c) >= 2:
				p["date"] = _u16(c, 0)
			elif tag == 0x6F and tip == 0x05:
				rez["ait"] = pid
		if tip in TIPURI_DSMCC or p["carusel_id"] is not None or p["date"] in DATE_CARUSEL:
			rez["carusele"].append(pid)
		rez["piste"].append(p)
		i += 5 + lung
	return rez


def transport_carusel(aplicatie):
	"""First transport via carousel (0x0001 protocol) of the application from AIT (HdsAnalizaFlux.citeste_ait form), or
	None."""
	for t in (aplicatie or {}).get("transporturi") or ():
		if t.get("protocol") == PROTOCOL_CARUSEL:
			return t
	return None


def pid_dsi(harta, aplicatie=None):
	"""DSI track PID: for an AIT application, the track with the component_tag of its carousel transport (only on
	this service: a transport with remote_connection = 1 returns None); without an application, the first object carousel
	track from the PMT (0x0B or carousel data_broadcast_id). -> (PID or None, reason)."""
	if not harta:
		return None, "fara PMT"
	if aplicatie is not None:
		t = transport_carusel(aplicatie)
		if t is None:
			return None, "aplicatia nu are transport prin carusel"
		if t.get("la_distanta"):
			return None, "caruselul e pe alt serviciu (%x.%x.%x)" % (t.get("onid", 0), t.get("tsid", 0), t.get("sid", 0))
		pid = harta["etichete"].get(t.get("tag"))
		if pid is None:
			return None, "component_tag %s nu e in PMT" % t.get("tag")
		return pid, "component_tag %d" % t["tag"]
	for p in harta["piste"]:
		if p["pid"] in harta["carusele"] and (p["tip"] == 0x0B or p["date"] in DATE_CARUSEL):
			return p["pid"], "prima pista de carusel de obiecte"
	return None, "PMT-ul nu are pista de carusel"


def pid_pentru_eticheta(harta, eticheta, pid_rezerva):
	"""association_tag from a tap -> track PID: first association_tag_descriptor (0x14), then the low byte =
	component_tag (TS 102 809 B.3.2, TR 101 202 4.7.7.3); otherwise pid_rezerva (DSI track). A tag from
	deferred_association_tags_descriptor (on another service) is not followed: all pid_rezerva."""
	if harta and eticheta is not None:
		if eticheta in harta.get("asocieri", {}):
			return harta["asocieri"][eticheta]
		if (eticheta & 0xFF) in harta["etichete"]:
			return harta["etichete"][eticheta & 0xFF]
	return pid_rezerva


def piste_module(carusel, harta):
	"""PIDs on which current module blocks arrive (from BIOP_OBJECT_USE taps), excluding the DSI track."""
	rez = []
	for m in carusel.module.values():
		pid = pid_pentru_eticheta(harta, m.info.get("eticheta"), carusel.pid_dsi)
		if pid is not None and pid != carusel.pid_dsi and pid not in rez:
			rez.append(pid)
	return rez


# ---------------------------------------------------------------- capture file

# File format (written by the capture tool on the receiver): MAGIC, then records: type (1 byte) and length (4
# bytes, big-endian), then content. R_ANTET and R_SFARSIT: JSON in UTF-8 (channel, PIDs, demux, demux state
# before and after, counters). R_SECTIUNE: milliseconds from the start (4 bytes), PID (2 bytes), then the
# section as provided by the demux. A capture stopped in the middle is read until the last complete record.
MAGIC = b"HDSCAR1\n"
R_ANTET, R_SECTIUNE, R_SFARSIT = 1, 2, 3
MAX_INREGISTRARE = 1024 * 1024


def citeste_captura(cale):
	"""Capture file -> ("header", dict) / ("section", ms, pid, bytes) / ("end", dict), in order."""
	with open(cale, "rb") as f:
		if f.read(len(MAGIC)) != MAGIC:
			raise ValueError("nu e o captura de carusel")
		while True:
			a = f.read(5)
			if len(a) < 5:
				return
			tip, n = struct.unpack(">BI", a)
			if n > MAX_INREGISTRARE:
				return
			c = f.read(n)
			if len(c) < n:
				return
			if tip == R_SECTIUNE and n >= 6:
				ms, pid = struct.unpack(">IH", c[:6])
				yield "sectiune", ms, pid, c[6:]
			elif tip in (R_ANTET, R_SFARSIT):
				try:
					yield ("antet" if tip == R_ANTET else "sfarsit"), json.loads(c.decode("utf-8"))
				except ValueError:
					yield ("antet" if tip == R_ANTET else "sfarsit"), {}


def din_captura(cale, dosar, verifica_crc=True):
	"""Capture from the receiver -> tree in `dosar` and manifest in folder + ".json". -> the manifest."""
	antet, sfarsit = {}, {}
	car = Carusel(verifica_crc=verifica_crc)
	harta, ait = None, None
	pid_pmt = pid_ait = None
	momente = []
	for r in citeste_captura(cale):
		if r[0] == "antet":
			antet = r[1]
			pid_pmt, pid_ait = antet.get("pmt_pid"), antet.get("ait_pid")
		elif r[0] == "sfarsit":
			sfarsit = r[1]
		else:
			_t, ms, pid, s = r
			if s[:1] == b"\x02" and pid == pid_pmt:
				h = harta_pmt(s)
				if h is not None and (antet.get("sid") in (None, h["program"])):
					harta = h
			elif s[:1] == b"\x74" and pid == pid_ait:
				a = A.citeste_ait(s)
				if a is not None and ait is None:
					ait = a
			elif car.sectiune(s, pid):
				momente.append(ms)
	aplicatie = None
	for a in (ait or {}).get("aplicatii") or ():
		if transport_carusel(a) is not None and a.get("cod") in (0x01, 0x02):
			aplicatie = a
			break
	arb = car.arbore()
	scrise, erori = scrie_arbore(arb, dosar)
	extra = {"captura": os.path.basename(cale), "antet": antet, "sfarsit": sfarsit, "scrise": scrise,
		"erori_disc": erori, "schimbari_ms": momente[:64],
		"aplicatie": None if aplicatie is None else {"org": aplicatie["org"], "id": aplicatie["id"],
			"nume": aplicatie.get("nume"), "cale": aplicatie.get("cale"), "pid_dsi": pid_dsi(harta, aplicatie)[0]},
		"pmt": harta}
	m = manifest(car, arb, extra)
	scrie_json(dosar + ".json", m)
	return m


def main(argv=None):
	import argparse
	p = argparse.ArgumentParser(description="Arborele caruselului DSM-CC dintr-o captura de sectiuni")
	p.add_argument("captura")
	p.add_argument("dosar")
	p.add_argument("--fara-crc", action="store_true", help="nu verifica CRC-ul sectiunilor")
	a = p.parse_args(argv)
	try:
		sys.stdout.reconfigure(errors="replace")   # a console that does not recognize a character in a name does not stop the summary
	except (AttributeError, ValueError):
		pass
	m = din_captura(a.captura, a.dosar, verifica_crc=not a.fara_crc)
	print("complet: %s, fisiere: %d, dosare: %d, fluxuri: %d" % (m["complet"], len(m["fisiere"]), len(m["dosare"]),
		len(m["fluxuri"])))
	print("module: %s" % ", ".join("%d v%d %s" % (x["id"], x["versiune"], x["blocuri"]) for x in m["module"]))
	if m["lipsa"]:
		print("lipsa: %s" % ", ".join(m["lipsa"]))
	for e in m["erori"][:20]:
		print("eroare: %s" % e)
	print("contoare: %s" % json.dumps(m["contoare"], sort_keys=True))
	return 0 if m["complet"] else 1


if __name__ == "__main__":
	sys.exit(main())
