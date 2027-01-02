# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# HDS-BRAND: skin HDSatelit, Monea Software for HD Satelit, 2026
# Common functions for skin converters HDSatelit (hdsatelit.com). Not
# a converter: do not put in <convert type="...">.
#
# Rules for the whole file (receivers have few resources and an exception
# missed here means an error screen):
# - no public function throws an exception; everything returns u"" / None / [] / {}.
# - no network and no own clocks; periodic reads use the image's
#   common worker, after interface startup.
# - memory does not grow: each memo has a fixed size.
# - compiles on Python 2.7 and 3.x (no f-string, no annotations).
from __future__ import absolute_import

import os
import sys
import json
from threading import local as _thread_local
from time import time as _time_now

try:
	from enigma import iServiceInformation as _ISI
except Exception:
	_ISI = None

try:
	from Components.Converter.HdsLang import EN as _EN, LANG_ALIAS as _LANG_ALIAS, cod_limba as _cod_limba, incarca as _incarca
except Exception:
	_EN, _LANG_ALIAS = {}, {}

	def _cod_limba(raw):
		return "en"

	def _incarca(cod):
		return {}

try:
	_unicode = unicode  # noqa: F821 (Python 2)
	PY2 = True
except NameError:
	_unicode = str
	PY2 = False

# clock can be replaced in tests.
_now = _time_now

SEP = u" · "
DEG = u"°"
RECEPTIE_JSON = "/tmp/hdsatelit/receptie.json"


# ---------------------------------------------------------------- texts

def u(s):
	"""Any value -> unicode text, without exception."""
	if s is None:
		return u""
	if isinstance(s, _unicode):
		return s
	try:
		if isinstance(s, bytes):
			if type(s) is bytes and len(s) <= 512:
				memorie = getattr(u, '_octeti', None)
				if memorie is None:
					memorie = u._octeti = {}
				text = memorie.get(s)
				if text is None:
					text = s.decode('utf-8', 'replace')
					if len(memorie) >= 128:
						memorie.clear()
					memorie[s] = text
				return text
			return s.decode("utf-8", "replace")
		return _unicode(s)
	except Exception:
		return u""


def out(s):
	"""Text for enigma2: str with UTF-8 bytes on Python 2, str on Python 3."""
	try:
		if PY2:
			if isinstance(s, _unicode):
				return s.encode("utf-8", "replace")
			return s if isinstance(s, str) else ""
		if isinstance(s, bytes):
			return s.decode("utf-8", "replace")
		return s if isinstance(s, str) else ""
	except Exception:
		return ""


def join(parts, sep=SEP):
	return sep.join([p for p in parts if p])


_logged = set()


def log_once(where, err):
	"""A single message per error type, not at every event."""
	try:
		key = (where, err.__class__.__name__)
		if key in _logged or len(_logged) > 64:
			return
		_logged.add(key)
		print("[HdsInfo] %s: %s" % (where, err))
	except Exception:
		pass


# ---------------------------------------------------------------- language

# code: language module code ("ro", "pt_br", "zh_hk"...); t: active language table (only it is in
# memory, English is in _EN); gen increases at every language change.
_lang = {"raw": object(), "code": "en", "t": {}, "gen": 0}


def refresh_lang():
	"""Reads config.osd.language; cheap, called only at evStart and construction. The
	language module is loaded only when the language changes."""
	# The activated language is already decided; saved configuration is necessary only until the first activation.
	raw = None
	try:
		lg = sys.modules.get("Components.Language")
		raw = lg.limbaInterfata() if lg is not None and hasattr(lg, "limbaInterfata") else None
	except Exception:
		pass
	if not raw:
		try:
			mod = sys.modules.get("Components.config")
			raw = mod.config.osd.language.value if mod is not None else None
		except Exception:
			raw = None
	if raw == _lang["raw"]:
		return
	_lang["raw"] = raw
	try:
		code = _cod_limba(raw)
	except Exception:
		code = "en"
	if code != _lang["code"]:
		try:
			t = _incarca(code)
		except Exception:
			t = {}
		_lang["code"] = code
		_lang["t"] = t if isinstance(t, dict) else {}
		_lang["gen"] += 1


def lang_code():
	return _lang["code"]


def lang_gen():
	return _lang["gen"]


def tr(key):
	v = _lang["t"].get(key)
	if v is None:
		v = _EN.get(key)
		if v is None:
			return u(key)
	if key[:1] == "_":
		return v  # separators can be empty
	return v or _EN.get(key) or u(key)


# Right-to-left languages. enigma2 (lib/gdi/font.cpp) gives text via fribidi with direction taken from
# the first "strong" letter: a line starting with Arabic becomes a right-to-left paragraph, and the
# Latin pieces and numbers in it change order ("474 MHz · DVB-T2 · ارضي" came out "MHz · DVB-T2 474 ·
# ارضي") and the line sticks to the right in columns made for the left. An LRM mark (U+200E,
# zero-width, present in fonts/HdsScripturi.ttf) placed in front keeps the paragraph left-to-right;
# Arabic words remain written correctly right-to-left inside it.
RTL_LANGS = ("ar", "fa", "he")
_LRM = u"‎"


def _are_rtl(s):
	for ch in s:
		o = ord(ch)
		if 0x0590 <= o <= 0x08FF or 0xFB1D <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFF:
			return True
	return False


def ltr(s):
	"""Text for display, when language is RTL and text has RTL letters: LRM in front (left-to-right
	paragraph) and LRM before numbers and Latin letters that come after an RTL word. Without the second,
	fribidi sticks the number to the Arabic word before it ("ارضي · 474 MHz" came out "474 · ارضي
	MHz"). Nothing is placed between two RTL words, so that their order remains right-to-left."""
	try:
		if not s or _lang["code"] not in RTL_LANGS or not _are_rtl(s):
			return s
		rez = []
		dupa_rtl = False
		for ch in s:
			o = ord(ch)
			if 0x0590 <= o <= 0x08FF or 0xFB1D <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFF:
				dupa_rtl = True
			elif dupa_rtl and o < 0x0590 and ch.isalnum():
				rez.append(_LRM)
				dupa_rtl = False
			rez.append(ch)
		if rez[0] != _LRM:
			rez.insert(0, _LRM)
		return u"".join(rez)
	except Exception:
		return s


# Greek is written in uppercase without accents.
_EL_FARA_ACCENT = {0x386: 0x391, 0x388: 0x395, 0x389: 0x397, 0x38A: 0x399, 0x38C: 0x39F, 0x38E: 0x3A5, 0x38F: 0x3A9,
	0x390: 0x3AA, 0x3B0: 0x3AB}


def upper(s):
	s = u(s)
	try:
		code = lang_code()
		if code == "tr":
			s = s.replace(u"i", u"İ")
		s = s.upper()
		if code == "el":
			s = s.translate(_EL_FARA_ACCENT)
		return s
	except Exception:
		return s


def fmt_int_group(n):
	"""11856 -> 11.856 (ro), 11,856 (en), 11856 (fr)."""
	try:
		n = int(n)
	except Exception:
		return u""
	sep = tr("_thou") if "_thou" in _EN else u","
	s = u"%d" % abs(n)
	if sep and len(s) > 3:
		groups = []
		while len(s) > 3:
			groups.insert(0, s[-3:])
			s = s[:-3]
		groups.insert(0, s)
		s = sep.join(groups)
	return (u"-" if n < 0 else u"") + s


def fmt_dec(x, digits=1):
	try:
		s = u"%.*f" % (digits, float(x))
	except Exception:
		return u""
	sep = tr("_dec") if "_dec" in _EN else u"."
	return s.replace(u".", sep)


def fmt_mhz(mhz, group=False):
	"""MHz as integer if it is an integer, otherwise with one decimal."""
	try:
		whole = int(mhz)
		frac = mhz - whole
	except Exception:
		return u""
	if abs(frac) < 0.05:
		return fmt_int_group(whole) if group else u"%d" % whole
	text = fmt_dec(mhz, 1)
	if group and whole >= 1000:
		dec = tr("_dec") if "_dec" in _EN else u"."
		text = fmt_int_group(whole) + dec + text.split(dec)[-1]
	return text


def orbital(pos):
	"""192 -> "19,2°E"; bar language letters and separator ("5,0°V" in Romanian, "5.0°W" in English), same as on screens
	and on the web (Components/HdsGrade.py); without module, the previous form."""
	try:
		pos = int(pos)
	except Exception:
		return u""
	if pos < 0 or pos > 3600:
		return u""
	try:
		try:
			from Components.HdsGrade import pozitieOrbitala
		except ImportError:  # on PC, in tests, Components is actually the module folder.
			from HdsGrade import pozitieOrbitala
		text = pozitieOrbitala(pos, lang_code())
		if text:
			return u(text)
	except Exception as e:
		log_once("orbital", e)
	if pos > 1800:
		return fmt_dec((3600 - pos) / 10.0) + DEG + u"W"
	return fmt_dec(pos / 10.0) + DEG + u"E"


# ---------------------------------------------------------------- enumuri enigma2

SAT_POL = {0: u"H", 1: u"V", 2: u"L", 3: u"R"}
SAT_POL_KEY = {0: "pol_h", 1: "pol_v", 2: "pol_l", 3: "pol_r"}
SAT_SYSTEM = {0: u"DVB-S", 1: u"DVB-S2"}
SAT_MOD = {1: u"QPSK", 2: u"8PSK", 3: u"QAM16", 4: u"16APSK", 5: u"32APSK"}
FEC = {1: u"1/2", 2: u"2/3", 3: u"3/4", 4: u"5/6", 5: u"7/8", 6: u"8/9", 7: u"3/5", 8: u"4/5", 9: u"9/10", 10: u"6/7"}
ROLLOFF = {0: 0.35, 1: 0.25, 2: 0.20}
PLS_MODE = {0: u"Root", 1: u"Gold", 2: u"Combo"}
CAB_MOD = {1: u"QAM16", 2: u"QAM32", 3: u"QAM64", 4: u"QAM128", 5: u"QAM256"}
TER_RATE = {0: u"1/2", 1: u"2/3", 2: u"3/4", 3: u"5/6", 4: u"7/8", 6: u"6/7", 7: u"8/9", 8: u"3/5", 9: u"4/5"}
TER_CONST = {0: u"QPSK", 1: u"QAM16", 2: u"QAM64", 4: u"QAM256"}
TER_TMODE = {0: u"2K", 1: u"8K", 3: u"4K", 4: u"1K", 5: u"16K", 6: u"32K"}
TER_GUARD = {0: u"1/32", 1: u"1/16", 2: u"1/8", 3: u"1/4", 5: u"1/128", 6: u"19/128", 7: u"19/256"}
TER_BW_INDEX = {0: 8.0, 1: 7.0, 2: 6.0, 4: 5.0, 5: 1.712, 6: 10.0}
VIDEO_CODEC = {0: u"MPEG-2", 1: u"H.264", 2: u"H.263", 3: u"VC-1", 4: u"MPEG-4", 5: u"VC-1", 6: u"MPEG-1",
	7: u"H.265", 8: u"VP8", 9: u"VP9", 10: u"XviD", 13: u"DivX 3", 14: u"DivX 4", 15: u"DivX 5",
	16: u"AVS", 18: u"VP6", 21: u"Spark", 40: u"AVS2"}
GAMMA = {0: u"SDR", 1: u"HDR", 2: u"HDR10", 3: u"HLG"}
PROGRESSIVE = {0: u"i", 1: u"p"}
ASPECT_WIDE = (3, 4, 7, 8, 0xB, 0xC, 0xF, 0x10)
ASPECT_43 = (1, 2, 5, 6, 9, 0xA, 0xD, 0xE)


def ival(d, key, default=-1):
	"""Integer value from a dictionary, or default."""
	try:
		v = d.get(key, default)
		if v is None:
			return default
		return int(v)
	except Exception:
		return default


def to_mhz(value):
	"""Frequency in MHz from Hz, kHz or MHz (images differ: terrestrial in Hz, the rest in kHz)."""
	try:
		v = float(value)
	except Exception:
		return None
	if v <= 0:
		return None
	for div in (1.0, 1000.0, 1000000.0, 1000000000.0):
		m = v / div
		if 30.0 <= m <= 15000.0:
			return m
	return None


def terrestrial_channel(mhz):
	"""Canal european: UHF 21-69 (474-858 MHz), VHF 5-12 (177,5-226,5 MHz)."""
	try:
		if 470.0 <= mhz <= 862.0:
			n = (mhz - 306.0) / 8.0
			if abs(n - round(n)) < 0.07:
				return int(round(n))
		elif 174.0 <= mhz <= 230.0:
			n = (mhz - 177.5) / 7.0 + 5
			if abs(n - round(n)) < 0.08:
				return int(round(n))
	except Exception:
		pass
	return None


# ---------------------------------------------------------------- CAID

# (start, end, name). DVB registry wins where images do not agree.
CAID_TABLE = (
	(0x0100, 0x01FF, u"Seca Mediaguard"),
	(0x0200, 0x02FF, u"CCETT"),
	(0x0300, 0x03FF, u"Kabel Deutschland"),
	(0x0400, 0x04FF, u"Eurodec"),
	(0x0500, 0x05FF, u"Viaccess"),
	(0x0600, 0x06FF, u"Irdeto"),
	(0x0700, 0x07FF, u"DigiCipher"),
	(0x0800, 0x08FF, u"Matra"),
	(0x0900, 0x09FF, u"NDS VideoGuard"),
	(0x0A00, 0x0AFF, u"Nokia"),
	(0x0B00, 0x0BFF, u"Conax"),
	(0x0C00, 0x0CFF, u"NTL"),
	(0x0D00, 0x0DFF, u"CryptoWorks"),
	(0x0E00, 0x0EFF, u"PowerVu"),
	(0x0F00, 0x0FFF, u"Sony"),
	(0x1000, 0x10FF, u"Tandberg"),
	(0x1100, 0x11FF, u"Thomson"),
	(0x1200, 0x12FF, u"TV/Com"),
	(0x1300, 0x14FF, u"HPT / HRT"),
	(0x1500, 0x15FF, u"IBM"),
	(0x1600, 0x16FF, u"Nera"),
	(0x1700, 0x17FF, u"BetaCrypt"),
	(0x1800, 0x18FF, u"Nagravision"),
	(0x1900, 0x19FF, u"Titan"),
	(0x1E00, 0x1E07, u"Alticast"),
	(0x1EC0, 0x1EC2, u"Cryptoguard"),
	(0x2000, 0x20FF, u"Telefonica"),
	(0x2100, 0x21FF, u"Stentor"),
	(0x2200, 0x22FF, u"Harmonic"),
	(0x2300, 0x23FF, u"Barco"),
	(0x2400, 0x24FF, u"StarGuide"),
	(0x2500, 0x25FF, u"Mentor"),
	(0x2600, 0x26FF, u"BISS"),
	(0x2600, 0x2601, u"BISS"),
	(0x2602, 0x2602, u"BISS2"),
	(0x2610, 0x2610, u"BISS-CA"),
	(0x2700, 0x270F, u"PolyCipher"),
	(0x2710, 0x2711, u"DRE-Crypt 3"),
	(0x2712, 0x2712, u"Derincrypt"),
	(0x4347, 0x4347, u"Crypton"),
	(0x4700, 0x47FF, u"DigiCipher"),
	(0x4800, 0x48FF, u"Telemann"),
	(0x4900, 0x49FF, u"CryptoWorks China"),
	(0x4A02, 0x4A02, u"Tongfang"),
	(0x4A10, 0x4A1F, u"EasyCas"),
	(0x4A20, 0x4A2F, u"AlphaCrypt"),
	(0x4A30, 0x4A3F, u"DVN"),
	(0x4A60, 0x4A6F, u"Neotion"),
	(0x4A70, 0x4A7F, u"DreamCrypt"),
	(0x4A80, 0x4A8F, u"ThalesCrypt"),
	(0x4AA0, 0x4AAF, u"SIDSA"),
	(0x4ABF, 0x4ABF, u"DGCrypt"),
	(0x4AC0, 0x4ACF, u"Latens"),
	(0x4AD0, 0x4AD1, u"XCrypt"),
	(0x4AD4, 0x4AD5, u"Widevine"),
	(0x4ADE, 0x4ADE, u"CerberCrypt"),
	(0x4AE0, 0x4AE1, u"DRE-Crypt"),
	(0x4AE2, 0x4AE3, u"Microsoft"),
	(0x4AE5, 0x4AE5, u"IK SATPROF"),
	(0x4AEA, 0x4AEA, u"Cryptoguard"),
	(0x4AEB, 0x4AEB, u"Abel DRM"),
	(0x4AED, 0x4AED, u"Unitend"),
	(0x4AEE, 0x4AEE, u"BulCrypt"),
	(0x4AEF, 0x4AEF, u"NetUP"),
	(0x4AF0, 0x4AF0, u"ABV"),
	(0x4AF6, 0x4AF6, u"Tongfang"),
	(0x4AF8, 0x4AF8, u"Griffin"),
	(0x4AFC, 0x4AFC, u"Panaccess"),
	(0x4B00, 0x4B02, u"Tongfang"),
	(0x4B03, 0x4B03, u"DuoCrypt"),
	(0x4B05, 0x4B06, u"DigiCAP"),
	(0x4B0A, 0x4B0B, u"Sumavision"),
	(0x4B13, 0x4B14, u"Microsoft"),
	(0x4B20, 0x4B22, u"Multikom Deltasat"),
	(0x4B26, 0x4B26, u"Unitend"),
	(0x4B42, 0x4B43, u"CI Plus"),
	(0x4B4B, 0x4B4D, u"ABV"),
	(0x4B64, 0x4B64, u"TVKey"),
	(0x5347, 0x5347, u"GkWare"),
	(0x5501, 0x551A, u"Griffin"),
	(0x5581, 0x5581, u"BulCrypt"),
	(0x5601, 0x5604, u"Verimatrix"),
	(0x56C0, 0x56C9, u"Google"),
	(0x7700, 0x7704, u"DRE-Crypt"),
	(0x7BE0, 0x7BE1, u"DRE-Crypt"),
	(0xAA00, 0xAA01, u"BestCAS"),
)
# narrowest interval first.
_CAID_SORTED = tuple(sorted(CAID_TABLE, key=lambda e: (e[1] - e[0], e[0])))
_caid_memo = {}


def caid_name(caid):
	"""System name, or None if not in the table."""
	try:
		caid = int(caid)
	except Exception:
		return None
	# a value outside 16 bits is not a CAID (masking it could name another system, e.g. 0x14AF0 -> ABV)
	if not 0 <= caid <= 0xFFFF:
		return None
	if caid in _caid_memo:
		return _caid_memo[caid]
	name = None
	for lo, hi, n in _CAID_SORTED:
		if lo <= caid <= hi:
			name = n
			break
	if len(_caid_memo) > 512:
		_caid_memo.clear()
	_caid_memo[caid] = name
	return name


def clean_caids(raw):
	if not isinstance(raw, (list, tuple)):
		return []
	seen = set()
	for c in raw:
		try:
			c = int(c) & 0xFFFF
		except Exception:
			continue
		if c:
			seen.add(c)
	return sorted(seen)


def group_caids(caids):
	"""[(name, [caid, ...]), ...] in CAID order."""
	groups = []
	index = {}
	for c in caids:
		name = caid_name(c) or (u"0x%04X" % c)
		if name not in index:
			index[name] = len(groups)
			groups.append((name, []))
		groups[index[name]][1].append(c)
	return groups


# ---------------------------------------------------------------- satelit

_sat_names = {}
_sat_xml = {"loaded": False, "names": {}, "semn": None, "path": None}
# first /etc/enigma2 (list put by human has priority), then /etc/tuxbox: file chosen by the kernel (lib/dvb/db.cpp,
# same choice in HdsEditorCanaleDate.alege_sateliti); /usr/share/tuxbox only when none is good (only names).
SAT_XML_PATHS = ("/etc/enigma2/satellites.xml", "/etc/tuxbox/satellites.xml", "/usr/share/tuxbox/satellites.xml")


def _clean_sat(name):
	name = u(name).strip()
	if not name:
		return u""
	try:
		import re
		name = re.sub(u"^\\s*\\d+([.,]\\d+)?\\s*°?\\s*[EWew]\\s*[-:]?\\s+", u"", name)
		name = re.sub(u"\\s*\\(\\d+([.,]\\d+)?\\s*°?\\s*[EWew]\\)\\s*$", u"", name)
		name = name.replace(u"&amp;", u"&").replace(u"&apos;", u"'").replace(u"&quot;", u"\"")
	except Exception:
		pass
	return name.strip()


def _load_sat_xml():
	"""Names from satellites.xml ({position: name}), used only when nimmanager does not respond. The file is the one chosen
	by the kernel (HdsEditorCanaleDate.alege_sateliti: it is read and is well-formed XML, first /etc/enigma2, then /etc/tuxbox),
	otherwise /usr/share/tuxbox if it is good; a broken or truncated XML gives no name, as in the kernel. They are read again
	only when one of the files changes (their signature); then the names kept in _sat_names are also forgotten."""
	names = {}
	semn = path = None
	try:
		try:
			from Components import HdsEditorCanaleDate as D
		except ImportError:
			import HdsEditorCanaleDate as D
		semn = tuple(D.semnatura_sateliti(p) for p in SAT_XML_PATHS)
		if _sat_xml["loaded"] and _sat_xml["semn"] == semn:
			return _sat_xml["names"]
		ales, stari = D.alege_sateliti()
		stari = list(stari)
		for path in (ales, SAT_XML_PATHS[2]):
			stare, lista = D.stare_sateliti(path)
			stari.append((path, stare))
			if stare == D.BUN:
				break
		else:
			path, lista = None, ()
		if any(s == D.NECITIBIL for _p, s in stari):
			semn = None                  # a failed read can be transient: next time it is chosen again.
		for pos, name in lista:
			prev = names.get(pos)
			if prev is None or (u"Ku" in name and u"Ku" not in prev):
				names[pos] = name
	except Exception as e:
		log_once("satellites.xml", e)
		semn = path = None
		names = {}
	_sat_names.clear()
	_sat_xml.update(loaded=True, names=names, semn=semn, path=path)
	return names


def sat_name(pos):
	try:
		pos = int(pos)
	except Exception:
		return u""
	if _sat_xml["loaded"]:
		_load_sat_xml()                  # changed file (repaired, replaced): no old names.
	if pos in _sat_names:
		return _sat_names[pos]
	name = u""
	try:
		mod = sys.modules.get("Components.NimManager")
		nm = getattr(mod, "nimmanager", None) if mod is not None else None
		if nm is not None:
			try:
				name = u(nm.getSatDescription(pos))
			except Exception:
				name = u""
	except Exception:
		name = u""
	if not name:
		if not _sat_xml["loaded"]:
			_load_sat_xml()
		name = u(_sat_xml["names"].get(pos, u""))
	name = _clean_sat(name)
	if len(_sat_names) > 256:
		_sat_names.clear()
	_sat_names[pos] = name
	return name


def sat_full(pos):
	return join([orbital(pos), sat_name(pos)], u" ")


# ---------------------------------------------------------------- referinta

def parse_ref(sref):
	"""Unpacks reference: type, service type, SID..., path (decoded URL)."""
	r = {"type": -1, "stype": -1, "fields": [], "path": u"", "url": False, "host": u"", "urlpath": []}
	s = u(sref)
	if not s:
		return r
	f = s.split(u":")
	r["fields"] = f
	try:
		r["type"] = int(f[0])
	except Exception:
		pass
	try:
		r["stype"] = int(f[2], 16)
	except Exception:
		pass
	if len(f) > 10:
		path = f[10].replace(u"%3a", u":").replace(u"%3A", u":")
		# Some players return a literal scheme separator instead of %3a.
		if len(f) > 11 and f[11].startswith(u"//") and path.isalpha():
			path += u":" + f[11]
		r["path"] = path
		if u"://" in path:
			r["url"] = True
			try:
				rest = path.split(u"://", 1)[1]
				hostpart = rest.split(u"/", 1)[0]
				if u"@" in hostpart:
					hostpart = hostpart.split(u"@")[-1]  # no username and password.
				r["host"] = hostpart
				r["urlpath"] = rest.split(u"/")[1:] if u"/" in rest else []
			except Exception:
				pass
	return r


# DVB radio service types, as enigma2 counts them in the radio list: 0x02 and 0x0A.
RADIO_STYPES = (2, 10)
# audio-only stream endings (internet radio with type 1 in reference).
AUDIO_EXT = (u".mp3", u".aac", u".aacp", u".m4a", u".ogg", u".oga", u".opus", u".flac", u".wma", u".pls")
_VIDEO_NODES = {"sVideoWidth": ("xres", 16), "sVideoHeight": ("yres", 16), "sFrameRate": ("framerate", 10)}


def is_audio_url(path):
	"""Address of an audio-only stream, after the ending (without ?parameters and #)."""
	p = u(path).lower().split(u"?", 1)[0].split(u"#", 1)[0].rstrip(u"/")
	return p.endswith(AUDIO_EXT)


def norm_ref(sref):
	"""First 11 fields, lowercase (for comparison with receptie.json)."""
	try:
		return u":".join(u(sref).strip().split(u":")[:11]).lower()
	except Exception:
		return u""


def is_local_host(host):
	h = u(host).lower().split(u":")[0]
	return h in (u"127.0.0.1", u"localhost", u"0.0.0.0", u"::1")


def host_port(host):
	try:
		return int(u(host).rsplit(u":", 1)[1])
	except Exception:
		return -1


# ---------------------------------------------------------------- receptie.json

_rj = {"checked": -1000.0, "mtime": None, "data": None}


def _citesteReceptie(cale=None):
	"""(mtime, date) from receptie.json; (None, None) without file; date None on broken JSON or over 64 KiB."""
	cale = cale or RECEPTIE_JSON
	try:
		st = os.stat(cale)
	except Exception:
		return (None, None)
	d = None
	if 0 < st.st_size <= 65536:
		try:
			f = open(cale, "rb")
			try:
				raw = f.read(65537)
			finally:
				f.close()
			v = json.loads(raw.decode("utf-8", "replace"))
			if isinstance(v, dict):
				d = v
		except Exception:
			d = None
	return (st.st_mtime, d)


def receptie(sref):
	"""Plugin data for the played service, or None.

	At most one os.stat every 2 s, read only at new mtime, valid 15 s, only
	for the same service. Broken JSON: ignored until the next mtime. TDN0112S (TODO
	15.11 10:03 and 10:55, group df498b50 on 0.8.0: interface thread stopped up to 5 s in reception, stat + read + json
	on its thread, while another thread held the Python lock): after interface startup the reading is done by the
	common worker (HdsProcFundal.citestePeriodic, like JRL1 periodic reads); the interface takes the last snapshot.
	"""
	try:
		now = _now()
		if _citiriPeriodice():
			from Components import HdsProcFundal
			r = HdsProcFundal.citestePeriodic(_citesteReceptie, RECEPTIE_JSON)
			if r:
				_rj["checked"] = now
				_rj["mtime"], _rj["data"] = r
		elif now - _rj["checked"] >= 2.0 or now < _rj["checked"]:
			_rj["checked"] = now
			try:
				st = os.stat(RECEPTIE_JSON)
			except Exception:
				_rj["mtime"] = None
				_rj["data"] = None
				st = None
			if st is not None and st.st_mtime != _rj["mtime"]:
				_rj["mtime"] = st.st_mtime
				_rj["data"] = None
				if 0 < st.st_size <= 65536:
					try:
						f = open(RECEPTIE_JSON, "rb")
						try:
							raw = f.read(65537)
						finally:
							f.close()
						d = json.loads(raw.decode("utf-8", "replace"))
						if isinstance(d, dict):
							_rj["data"] = d
					except Exception:
						_rj["data"] = None
		d = _rj["data"]
		mt = _rj["mtime"]
		if d is None or mt is None:
			return None
		age = now - mt
		if age > 15.0 or age < -60.0:
			return None
		want = norm_ref(sref)
		if not want or norm_ref(d.get("sref_redat")) != want:
			return None
		return d
	except Exception as e:
		log_once("receptie.json", e)
		return None


def rj_dict(d, key):
	try:
		v = d.get(key)
		return v if isinstance(v, dict) else {}
	except Exception:
		return {}


class _SursaNav(object):
	def __init__(self, nav):
		self.navcore = nav
		self.service = nav.getCurrentService()
		self.serviceref = nav.getCurrentlyPlayingServiceReference()


def flux_nav(nav):
	"""For the web panel and FrontendStatus session source, never for a tuner."""
	try:
		r = Reader(_SursaNav(nav), None)
		f = iptv_flux(r)
		if f is not None:
			f = dict(f)
			w, h = r.geti("sVideoWidth"), r.geti("sVideoHeight")
			if w > 0 and h > 0:
				f["rezolutie"] = u"%dx%d" % (w, h)
		return f
	except (AttributeError, TypeError, RuntimeError):
		return None


def iptv_ref(r):
	"""Returned reference, including before info() and for local lists with online tracks."""
	return r._memo("iptv_ref", lambda: _iptv_ref(r))


def _iptv_ref(r):
	s = r.sref() or u""
	if not s or (s.startswith(("4097:", "5001:", "5002:")) and not s.split(":", 10)[-1]):
		try:
			nav = getattr(r.source, "navcore", None)
			ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
			s = (ref or r.source.serviceref).toString()
		except (AttributeError, RuntimeError):
			return None
	if s.lower().startswith(("http://", "https://", "rtmp://", "rtmps://")):
		s = "4097:0:1:0:0:0:0:0:0:0:" + s.replace(":", "%3a")
	desfa = getattr(r, "ref", None)    # a stopped reader (HdsInfo._CititorOprit) only has the text
	ref = desfa() if desfa is not None and s == r.sref() else parse_ref(s)
	path = ref["path"]
	if path.lower() in ("http", "https", "rtmp", "rtmps", "rtsp", "streamlink"):
		# Some players return the URL with : unencoded.
		path = s.split(":", 10)[-1].split("://", 1)
		if len(path) != 2:
			return None
		ref = parse_ref(":".join(s.split(":", 10)[:10]) + ":" + ("%3a//".join(path)).replace(":", "%3a"))
		path = ref["path"]
	if path.startswith(("/tmp/hds-online-tv/", "/tmp/hds-youtube/hds-youtube-")) and "/../" not in path and path.endswith((".m3u8", ".mpd")):
		return s, ref
	if not ref["url"] or not path.lower().startswith(("http://", "https://", "rtmp://", "rtmps://", "rtsp://", "rtp://", "udp://", "streamlink://")):
		return None
	if is_local_host(ref["host"]):
		up = ref["urlpath"]
		if host_port(ref["host"]) in (5237, 8888) or (up and (up[0].lower() in ("dab", "t2", "t2mi") or up[0].startswith("1:0:"))):
			return None
	return s, ref


def iptv_flux(r):
	"""A single snapshot for both bars and web. Native objects remain on the interface thread."""
	return r._memo("iptv_flux", lambda: _iptv_flux(r))


def _iptv_flux(r):
	canal = iptv_ref(r)
	if not canal:
		return None
	sref, ref = canal
	f = {"direct": True}
	if "8897/tv/" in sref:
		try:
			from Components import HdsIptvAdrese
			stare = HdsIptvAdrese.stareCale(sref)
			if stare is not None:
				f = dict(stare)
		except ImportError:
			pass
	try:
		service = r.service()
		stream = service and service.streamed()
		charge = stream.getBufferCharge() if stream else None
		if charge and tuple(charge[:4]) != (0, 0, 0, -1):
			pct = charge[0]
			if isinstance(pct, (int, float)) and 0 <= pct <= 100:
				f["buffer_pct"] = pct
				# The configured capacity and percentage give an estimate. charge[3] is the time to full.
				if len(charge) >= 5 and 0 < charge[4] <= 0x7fffffff:
					f["tampon_kb"] = int(round(charge[4] * pct / 102400.0))
			if len(charge) > 1 and isinstance(charge[1], (int, float)) and charge[1] > 0:
				f.setdefault("viteza", int(charge[1] * 8))
	except (AttributeError, TypeError, IndexError, RuntimeError, ValueError, OverflowError):
		pass
	if f.get("direct"):
		try:
			from Components import HdsBaraFlux
			nav = getattr(getattr(r, "source", None), "navcore", None)
			cheie = (hash(sref), getattr(nav, "hdsGeneratieZap", None))
			jurnal = sys.modules.get("Components.HdsJurnalZapFlux")
			curent = getattr(getattr(jurnal, "_urmaritor", None), "curent", None) or {}
			pid = getattr(curent.get("es"), "player_pid", None) if curent.get("referinta") == sref else None
			if not pid and ref["type"] not in (5001, 5002):
				pid = "self"
			lista = None if ref["url"] else ref["path"]
			tcp = HdsBaraFlux.masuratori(cheie, pid, ref["host"], lista)
			f.update(tcp)
		except (ImportError, RuntimeError, OSError):
			pass
	return f


def tampon_flux(f):
	if f.get("tampon_s") is not None:
		return (u"%.1f s" % f["tampon_s"]).replace(u".", u",")
	if f.get("tampon_kb") is not None:
		return u"%d KB" % f["tampon_kb"]
	if f.get("coada_kb") is not None:
		return u"%d KB" % f["coada_kb"]
	if f.get("buffer_pct") is not None:
		return u"%d%%" % f["buffer_pct"]
	return u""


def debit_flux(f):
	bps = f.get("viteza")
	if bps is None:
		return u""
	return (u"%.*f Mb/s" % (2 if 0 < bps < 1000000 else 1, bps / 1000000.0)).replace(u".", u",")


# ---------------------------------------------------------------- transponder

def tp_kind(tp):
	"""'s', 'c', 't', 'a', 'dab' or '' after tuner_type (type comes from transponder, not from tuner)."""
	try:
		t = u(tp.get("tuner_type")).upper()
	except Exception:
		return ""
	if t.startswith(u"DVB-S") or t == u"SATELLITE":
		return "s"
	if t.startswith(u"DVB-C") or t == u"CABLE":
		return "c"
	if t.startswith(u"DVB-T") or t == u"TERRESTRIAL":
		return "t"
	if t.startswith(u"ATSC"):
		return "a"
	if u"DAB" in t:
		return "dab"
	if isinstance(tp, dict) and ival(tp, "orbital_position") >= 0:
		return "s"
	return ""


def sat_system(tp):
	return SAT_SYSTEM.get(ival(tp, "system"), u"DVB-S")


def ter_is_t2(tp):
	return ival(tp, "system") == 1 or ival(tp, "plp_id") >= 0


def mis_pls(tp):
	parts = []
	isid = ival(tp, "is_id")
	if isid >= 0:
		parts.append(u"MIS %d" % isid)
	code = ival(tp, "pls_code", 0)
	mode = ival(tp, "pls_mode", 0)
	if code > 0 and not (mode == 0 and code == 1):
		parts.append(join([u"PLS", PLS_MODE.get(mode, u""), u"%d" % code], u" "))
	return join(parts)


def fec_text(tp, kind):
	if kind == "t":
		v = ival(tp, "code_rate_hp")
		if v == 5:
			return tr("auto")
		return TER_RATE.get(v, u"")
	v = ival(tp, "fec_inner")
	if v == 0:
		return tr("auto")
	return FEC.get(v, u"")


def modulation_text(tp, kind):
	if kind == "s":
		return SAT_MOD.get(ival(tp, "modulation"), u"")
	if kind == "c":
		return CAB_MOD.get(ival(tp, "modulation"), u"")
	if kind == "t":
		return TER_CONST.get(ival(tp, "constellation"), u"")
	return u""


def bandwidth_text(tp):
	bw = ival(tp, "bandwidth")
	if bw < 0:
		return u""
	if bw < 100:
		mhz = TER_BW_INDEX.get(bw)
	else:
		mhz = bw / 1000000.0
	if not mhz:
		return u""
	return fmt_mhz(mhz) + u" MHz"


def symbol_rate(tp):
	sr = ival(tp, "symbol_rate")
	if sr <= 0:
		return u""
	if sr >= 100000:
		sr = sr // 1000
	return u"%d" % sr


def freq_short(tp, kind):
	"""11856 V (satelit), 354 MHz (cablu), 482 MHz CH22 (terestru)."""
	mhz = to_mhz(tp.get("frequency") if isinstance(tp, dict) else None)
	if mhz is None:
		return u""
	if kind == "s":
		return join([fmt_mhz(mhz), SAT_POL.get(ival(tp, "polarization"), u"")], u" ")
	text = fmt_mhz(mhz) + u" MHz"
	if kind == "t":
		ch = terrestrial_channel(mhz)
		if ch:
			text += u" CH%d" % ch
	return text


def freq_long(tp, kind):
	"""11.856 MHz V."""
	mhz = to_mhz(tp.get("frequency") if isinstance(tp, dict) else None)
	if mhz is None:
		return u""
	text = fmt_mhz(mhz, True) + u" MHz"
	if kind == "s":
		return join([text, SAT_POL.get(ival(tp, "polarization"), u"")], u" ")
	if kind == "t":
		ch = terrestrial_channel(mhz)
		if ch:
			text += u" CH%d" % ch
	return text


def system_text(tp, kind):
	if kind == "s":
		parts = [join([sat_system(tp), SAT_MOD.get(ival(tp, "modulation"), u"")], u" "), mis_pls(tp)]
		if ival(tp, "t2mi_plp_id") >= 0:
			parts.append(u"T2-MI")
		return join(parts)
	if kind == "c":
		return join([u"DVB-C", CAB_MOD.get(ival(tp, "modulation"), u"")], u" ")
	if kind == "t":
		t2 = ter_is_t2(tp)
		parts = [join([u"DVB-T2" if t2 else u"DVB-T", TER_CONST.get(ival(tp, "constellation"), u"")], u" ")]
		if t2 and ival(tp, "plp_id") >= 0:
			parts.append(u"PLP %d" % ival(tp, "plp_id"))
		return join(parts)
	if kind == "a":
		return u"ATSC"
	return u""


def tp_line(tp, kind, short=False):
	"""Technical line in InfoBar for a DVB transponder. `short`: on satellite without satellite name and without
	FEC (bottom bar line, where SIGNAL / QUALITY also stay; both are on page 1 of the second bar)."""
	if kind == "s":
		pos = ival(tp, "orbital_position")
		sys_part = join([sat_system(tp), SAT_MOD.get(ival(tp, "modulation"), u""), u"" if short else fec_text(tp, "s")], u" ")
		sr = symbol_rate(tp)
		where = (orbital(pos) if short else sat_full(pos)) if pos >= 0 else u""
		parts = [where, freq_short(tp, "s"), (u"SR " + sr) if sr else u"", sys_part]
		if ival(tp, "t2mi_plp_id") >= 0:
			parts.append(u"T2-MI PLP %d" % ival(tp, "t2mi_plp_id"))
		return join(parts)
	if kind == "c":
		sr = symbol_rate(tp)
		return join([tr("rec_cable"), freq_short(tp, "c"), (u"SR " + sr) if sr else u"", CAB_MOD.get(ival(tp, "modulation"), u"")])
	if kind == "t":
		return join([tr("rec_terr"), freq_short(tp, "t"), bandwidth_text(tp), u"DVB-T2" if ter_is_t2(tp) else u"DVB-T"])
	if kind == "a":
		return join([u"ATSC", freq_short(tp, "a")])
	return u""


def carrier_short(tp):
	"""19,2°E 12460 H."""
	kind = tp_kind(tp)
	if not kind and isinstance(tp, dict) and tp.get("frequency"):
		kind = "s"
	if kind == "s":
		pos = ival(tp, "orbital_position")
		return join([orbital(pos) if pos >= 0 else u"", freq_short(tp, "s")], u" ")
	if kind in ("c", "t", "a"):
		return freq_short(tp, kind)
	return u""


# ---------------------------------------------------------------- extended technical page: transponder

TER_HIER = {1: u"α=1", 2: u"α=2", 3: u"α=4"}
ON_OFF_AUTO = {0: "off", 1: "on", 2: "auto"}
# service type from reference (EN 300 468, service_type); None = translation key in the second field.
SERVICE_TYPES = {
	0x01: (u"TV SD MPEG-2", None), 0x02: (u"", "radio"), 0x03: (u"", "teletext"), 0x0A: (u"AAC", "radio"),
	0x0C: (u"", "data_service"), 0x11: (u"TV HD MPEG-2", None), 0x16: (u"TV SD H.264", None),
	0x19: (u"TV HD H.264", None), 0x1F: (u"TV HEVC", None), 0x20: (u"TV UHD HEVC", None),
}


def enum_auto(tp, key, table, auto_value):
	"""Value from table; auto_value -> translated "auto"; unknown -> empty."""
	v = ival(tp, key)
	if v == auto_value:
		return tr("auto")
	return table.get(v, u"")


def on_off(tp, key):
	k = ON_OFF_AUTO.get(ival(tp, key))
	return tr(k) if k else u""


def code_rate_text(tp):
	"""HP 2/3, and LP only when hierarchy exists (alpha 1, 2 or 4)."""
	hp = enum_auto(tp, "code_rate_hp", TER_RATE, 5)
	if not hp:
		return u""
	parts = [u"HP " + hp]
	if ival(tp, "hierarchy_information") in TER_HIER and not ter_is_t2(tp):
		lp = enum_auto(tp, "code_rate_lp", TER_RATE, 5)
		if lp:
			parts.append(u"LP " + lp)
	return join(parts)


def terr_channel_text(tp):
	"""CH22 UHF / CH5 VHF, only on European raster and with appropriate bandwidth (8 MHz UHF, 7 MHz VHF)."""
	mhz = to_mhz(tp.get("frequency") if isinstance(tp, dict) else None)
	if mhz is None:
		return u""
	ch = terrestrial_channel(mhz)
	if not ch:
		return u""
	uhf = mhz >= 470.0
	bw = ival(tp, "bandwidth")
	if bw >= 0:
		mhz_bw = TER_BW_INDEX.get(bw) if bw < 100 else bw / 1000000.0
		if mhz_bw and abs(mhz_bw - (8.0 if uhf else 7.0)) > 0.01:
			return u""
	return u"CH%d %s" % (ch, u"UHF" if uhf else u"VHF")


def service_type_text(stype):
	e = SERVICE_TYPES.get(stype)
	if e is None:
		return (u"0x%02X" % stype) if 0 < stype < 256 else u""
	fixed, key = e
	return join([tr(key) if key else u"", fixed], u" ")


def namespace_text(ref_fields, ns_int):
	"""Namespace from reference (field 7), otherwise from sNamespace; hex with uppercase."""
	try:
		if len(ref_fields) > 6:
			v = int(ref_fields[6], 16) & 0xFFFFFFFF
			if v:
				return u"%X" % v
	except Exception:
		pass
	try:
		v = int(ns_int)
		if v == -1:
			return u""
		v &= 0xFFFFFFFF
		return (u"%X" % v) if v else u""
	except Exception:
		return u""


def id_dec_hex(vals, width):
	"""`1019 · 1 (03FB · 0001)`; negative values are "-"."""
	if not vals or max(vals) <= 0:
		return u""
	dec = join([(u"%d" % v) if v >= 0 else u"-" for v in vals])
	hx = join([(u"%0*X" % (width, v)) if v >= 0 else u"-" for v in vals])
	return u"%s (%s)" % (dec, hx)


# ---------------------------------------------------------------- extended technical page: access, tracks

MAX_ROWS = 6
# lines that can be requested from skin (`AudioTrack,n`, `CaRow,n`...): up to 32; "+N" (more_text) counts everything over 6,
# as much as the 624 px variant shows; full-screen variant gives its number of seen lines (`SelAudio,1,11`).
ROW_LIMIT = 32


def clean_caidpids(raw):
	"""[(caid, ecm_pid)] without duplicates, in CAID order; ecm_pid -1 when missing.
	Elements can have 2 or 3 fields (on some old images 2)."""
	if not isinstance(raw, (list, tuple)):
		return []
	seen = set()
	rows = []
	for e in raw:
		try:
			caid = int(e[0]) & 0xFFFF
		except Exception:
			continue
		if not caid:
			continue
		try:
			pid = int(e[1])
		except Exception:
			pid = -1
		if not 0 < pid < 0x1FFF:
			pid = -1
		k = (caid, pid)
		if k in seen:
			continue
		seen.add(k)
		rows.append(k)
	rows.sort()
	return rows


def ca_rows(caidpids, caids):
	"""Access lines: from PMT with ECM PID; CAIDs without PID (from channel list) at the end."""
	rows = []
	have = set()
	for caid, pid in caidpids:
		have.add(caid)
		name = caid_name(caid) or u"0x%04X" % caid
		if pid > 0:
			rows.append(join([name, u"CAID %04X" % caid, u"ECM PID %d" % pid]))
		else:
			rows.append(join([name, u"CAID %04X" % caid, tr("param_list")]))
	for caid in caids:
		if caid not in have:
			rows.append(join([caid_name(caid) or u"0x%04X" % caid, u"CAID %04X" % caid, tr("param_list")]))
	return rows


def more_text(n):
	return (u"+%d" % (n - MAX_ROWS)) if n > MAX_ROWS else u""


SUB_FILE_KIND = {1: u"Text", 2: u"SSA", 3: u"ASS", 4: u"SRT", 5: u"VobSub", 6: u"PGS", 7: u"VTT", 8: u"SUB", 9: u"SUB", 10: u"MPL2", 11: u"TMPlayer", 12: u"SAMI"}


def sub_text(e):
	"""A subtitle line from getSubtitleList: DVB · German / TXT 150 · German / SRT · English."""
	try:
		kind = int(e[0])
	except Exception:
		return u""
	lang = language_name(e[4]) if len(e) > 4 else u""
	if kind == 0:
		pid = ival({"p": e[1]}, "p")
		return join([u"DVB", lang, (u"PID %d" % pid) if pid > 0 else u""])
	if kind == 1:
		try:
			page = int(e[2]) & 0xFF
			mag = int(e[3]) & 0x0F
			return join([u"TXT %x%02x" % (mag or 8, page), lang])
		except Exception:
			return join([u"TXT", lang])
	if kind == 2:
		# to a file next to the movie, and its name, when the tuple has it.
		return join([SUB_FILE_KIND.get(ival({"k": e[2]}, "k"), u"") or tr("n_subs"), lang, e[6] if len(e) > 6 else u""])
	return u""


def same_sub(a, b):
	try:
		return a is not None and b is not None and len(a) >= 4 and len(b) >= 4 and tuple(a[:4]) == tuple(b[:4])
	except Exception:
		return False


# ---------------------------------------------------------------- audio

AUDIO_CODECS = (
	(u"E-AC3", u"E-AC-3"), (u"EAC3", u"E-AC-3"), (u"AC3+", u"E-AC-3"), (u"DD+", u"E-AC-3"), (u"E-AC-3", u"E-AC-3"),
	(u"AC4", u"AC-4"), (u"AC-4", u"AC-4"),
	(u"AC3", u"AC-3"), (u"AC-3", u"AC-3"), (u"DOLBY", u"AC-3"),
	(u"DTS-HD", u"DTS-HD"), (u"DTS", u"DTS"),
	(u"HE-AAC", u"HE-AAC"), (u"AAC+", u"HE-AAC"), (u"AAC_PLUS", u"HE-AAC"), (u"HEAAC", u"HE-AAC"),
	(u"AAC", u"AAC"), (u"MP3", u"MP3"), (u"LAYER 3", u"MP3"),
	(u"MPEG", u"MPEG"), (u"MP2", u"MPEG"), (u"LPCM", u"PCM"), (u"PCM", u"PCM"),
	(u"WMA", u"WMA"), (u"OPUS", u"Opus"), (u"VORBIS", u"Vorbis"), (u"FLAC", u"FLAC"),
)
MULTICHANNEL = (u"AC-3", u"E-AC-3", u"AC-4", u"DTS", u"DTS-HD")


def audio_codec(desc):
	d = u(desc).strip()
	if not d:
		return u""
	up = d.upper()
	for needle, name in AUDIO_CODECS:
		if needle in up:
			return name
	return d[:12]


_lang_memo = {}
# local codes or without a specific language (undetermined, multiple, no speech, original version).
_FARA_LIMBA = (u"und", u"mul", u"mis", u"zxx", u"qaa")


def _limba_iso639(low):
	"""Language name according to Tools/ISO639.py (2 or 3 letter code), translated if the image has the translation, or empty."""
	if not (len(low) in (2, 3) and low.isalpha()) or low in _FARA_LIMBA or low.startswith(u"q"):
		return u""
	try:
		from Tools.ISO639 import LanguageCodes
		nume = LanguageCodes.get(str(low))
	except Exception:
		return u""
	if not nume:
		return u""
	try:
		return u(_(nume[0]))  # noqa: F821
	except NameError:
		return u(nume[0])


def _ca_tabelul(nume):
	"""Name of a language outside the skin table (from image translations: "Swedish") written like the name in the table:
	lowercase in interface languages that write them that way ("German", so "Swedish"), unchanged otherwise."""
	if not nume or not nume[:1].isupper():
		return nume
	model = tr(u"lang_deu")
	if model[:1].islower():
		return nume[:1].lower() + nume[1:]
	return nume


def language_name(code):
	"""Track language name, in receiver language, ONLY when the text is a language: an ISO 639 code ("deu", "ger",
	"de", "deu/eng") or a language name ("Deutsch"). getLanguage() sometimes returns the EIT component text
	("Stereo", "Originalton", "Audiodeskription"): that is not a language and is not shown (empty). Recognition is
	based on track selection (Components/HdsPisteLimbi.limbiDinText, with the Tools/ISO639.py table); names come
	from the skin table (lang_*) or, for other languages, from image translations. On images without HdsPisteLimbi
	(skin on another image), only codes from Tools/ISO639.py remain, which all enigma2 images have."""
	c = u(code).strip()
	if not c:
		return u""
	cheie_memo = (_lang["gen"], c)
	v = _lang_memo.get(cheie_memo)
	if v is not None:
		return v
	low = c.lower()
	if u"/" in low:
		low = low.split(u"/")[0].strip()
	v = u""
	if len(low) in (2, 3) and low.isalpha() and (u"lang_" + _LANG_ALIAS.get(low, low)) in _EN \
			and low not in _FARA_LIMBA:
		v = tr(u"lang_" + _LANG_ALIAS.get(low, low))
	else:
		try:
			from Components import HdsPisteLimbi as PL
		except ImportError:
			PL = None
		if PL is not None:
			try:
				coduri = PL.limbiDinText(c)
				if coduri:
					key = u"lang_" + coduri[0]
					v = tr(key) if key in _EN else _ca_tabelul(u(PL.numeLimba(coduri[0])))
			except Exception:
				v = u""
		else:
			v = _ca_tabelul(_limba_iso639(low))
	if len(_lang_memo) > 200:
		_lang_memo.clear()
	_lang_memo[cheie_memo] = v
	return v


# stream_content of EIT audio components (EN 300 468, component descriptor): 2 MPEG-1 Layer II, 4 AC-3, 6
# AAC / HE-AAC, 7 DTS
_EIT_SUNET = (2, 4, 6, 7)
# words that only describe the sound type (already shown by the codec): a component text consisting only of these is not
# a track variant
_SUNET_TEHNIC = frozenset((u"stereo", u"mono", u"dual", u"dolby", u"digital", u"surround", u"ac3", u"ac-3", u"eac3",
	u"e-ac-3", u"aac", u"he-aac", u"mpeg", u"mp2", u"dd", u"dd+", u"ddp", u"dts", u"hd", u"sd", u"hq", u"audio", u"ton",
	u"tonspur", u"sound", u"channel", u"channels", u"kanal", u"multichannel", u"mehrkanal", u"mehrkanalton",
	u"zweikanal", u"zweikanalton", u"atmos", u"2ch", u"6ch", u"pcm"))


# ISO 639 codes of audio tracks that are not a language: same labels as the AUDIO screen (Screens/AudioSelection.py)
# and web player (HdsWebControl/player.js), from image translations
_SUNET_NEDEFINIT = (u"und", u"unk", u"xxx", u"---")
_SUNET_DESCRIERE = (u"qad", u"nar")


def _tradus(text):
	try:
		return u(_(text))  # noqa: F821
	except NameError:
		return u(text)


def _eticheta_fara_limba(low):
	"""Label of a track code that is not a language (lowercase), or None for any other text: "Undefined" (und),
	"Audio description" (qad, nar), "Other language" (mis), original (qaa-qtz, skin table)."""
	if low in _SUNET_NEDEFINIT:
		return _tradus(u"Nedefinită")
	if low in _SUNET_DESCRIERE:
		return _tradus(u"Descriere audio")
	if low == u"mis":
		return _tradus(u"Altă limbă")
	if len(low) == 3 and low[0] == u"q" and u"a" <= low[1] <= u"t" and u"a" <= low[2] <= u"z":
		return tr(u"lang_qaa")
	return None


def varianta_pistei(text):
	"""What the EIT component text says about an audio track when it is neither a language nor just the sound
	type: "Audiodeskription", "Originalton", "Klare Sprache" (as sent by the station). Empty for "Stereo",
	"Dolby Digital 5.1" and similar, and for language names."""
	t = u(text).strip()
	if not t or language_name(t):
		return u""
	low = t.lower()
	eticheta = _eticheta_fara_limba(low)
	if eticheta is not None:
		return eticheta
	for ch in u"/,;:()[]|":
		low = low.replace(ch, u" ")
	cuvinte = low.split()
	if all(w in _SUNET_TEHNIC or w.replace(u".", u"").isdigit() for w in cuvinte):
		return u""
	return t[:24]


def componente_sunet(info):
	"""[(ISO 639 code, text)] of the current event's audio components (EIT, getComponentData: tag,
	type, stream_content, ISO 639, text), in order; [] if no event or no component descriptors."""
	try:
		ev = info.getEvent(0) if info is not None else None
		lista = ev.getComponentData() if ev is not None else None
	except Exception:
		return []
	rez = []
	for c in lista or ():
		try:
			if int(c[2]) in _EIT_SUNET:
				rez.append((u(c[3]).strip().lower(), u(c[4]).strip()))
		except Exception:
			continue
	return rez


def limba_pistei(text, componente, vazute):
	"""(language name, variant) of an audio track. getLanguage() provides the ISO 639 code of the track or, when the broadcast
	has the component descriptor in EIT, its text ("Stereo", "Audiodeskription") instead of the code (getTrackInfo from
	lib/service/servicedvb.cpp). Then the language is taken from the ISO code of the same component: sound component with the same
	text; for multiple with the same text, which track it is among those with that text (`vazute`: {text: how many tracks have
	passed}). `componente`: componente_sunet(info), or a function that provides them (read only when needed). Variant:
	component text when it says something about the track (varianta_pistei), "original" for qaa code without other text."""
	t = u(text).strip()
	nume = language_name(t)
	if nume or not t:
		return (nume, u"")
	varianta = varianta_pistei(t)
	if callable(componente):
		componente = componente()
	potrivite = [iso for iso, txt in componente or () if txt == t]
	if potrivite:
		k = vazute.get(t, 0)
		vazute[t] = k + 1
		iso = potrivite[min(k, len(potrivite) - 1)]
		nume = language_name(iso)
		if not nume and not varianta and iso == u"qaa":
			varianta = tr(u"lang_qaa")
	return (nume, varianta)


# ---------------------------------------------------------------- tuner

_fe_memo = {"t": -1000.0, "ref": None, "val": None}
_tuner_names = {}


def _fe_const(name):
	try:
		mod = sys.modules.get("enigma")
		# The Dreambox API calls the relative SNR signalQuality, not snrValue.
		if name == "snrValue" and not hasattr(mod.iFrontendInformation, name):
			from Components.SystemInfo import SystemInfo
			if SystemInfo.get("machinebuild") in ("dm900", "dm920"):
				return getattr(mod.iFrontendInformation, "signalQuality", None)
		return getattr(mod.iFrontendInformation, name)
	except Exception:
		return None


def ref_din_flux(sref):
	"""The service is played from a stream (path with URL: local DAB+ / DVB-T2 relay, IPTV), so it has no tuner of its own.
	Such a service on type 1 is a PVR channel without a frontend: enigma2 returns 0 for everything in frontendInfo
	(lockState 0, frontendNumber 0), i.e., "tuner A no signal", which is not true."""
	# VIT2212A: asked several times at every reading of the tuner, for the same channel: the last answer is kept with its reference
	global _stream_ref
	known = _stream_ref
	if sref.__class__ is str and known[0] == sref:
		return known[1]
	rez = bool(parse_ref(sref)["url"])
	if sref.__class__ is str:
		_stream_ref = (sref, rez)
	return rez


_stream_ref = (None, False)


def flux_releu(sref):
	"""DAB+ station / DVB-T2 program from satellite received via local relay (http://127.0.0.1:<port>/dab/... or
	/t2/...): has a carrier held by a receiver tuner, even if its signal is not yet known."""
	r = parse_ref(sref)
	return (bool(r["url"]) and is_local_host(r["host"]) and bool(r["urlpath"])
		and r["urlpath"][0].lower() in (u"dab", u"t2", u"t2mi"))


def _din_procent(p):
	"""Percentage 0-100 -> 16-bit value that percent16 converts back to exactly the same percentage."""
	return (max(0, min(100, int(p))) * 65535 + 99) // 100


def semnal_purtator(sref):
	"""Signal of the tuner holding the carrier of a local stream (DAB+ / DVB-T2 from satellite), from receptie.json,
	in its frontend_status form: {'power','quality','lock','ber','number'}, only keys read by the controller; None
	when the file is missing, old, belongs to another service, or has no signal value yet."""
	p = rj_dict(receptie(sref) or {}, "purtator")
	val = {}
	for cheie, din in (("power", "semnal"), ("quality", "calitate")):
		v = ival(p, din)
		if 0 <= v <= 100:
			val[cheie] = _din_procent(v)
	if isinstance(p.get("prins"), bool):
		val["lock"] = 1 if p["prins"] else 0
	if ival(p, "ber") >= 0:
		val["ber"] = ival(p, "ber")
	if not val:
		return None
	if 0 <= ival(p, "tuner") <= 25:
		val["number"] = ival(p, "tuner")
	val["purtator"] = True
	return val


def ref_releu_dvb(sref):
	"""DVB reference of the channel played via Stream Relay on the receiver (http://127.0.0.1:<port>/<reference>, as
	in HdsStreamRelay.textReleu), or "" for any other service. The bar shows satellite channel data for it, not "IP
	stream · local stream" (Eduard, 11.11.2026: the user chose a satellite channel)."""
	import re
	r = parse_ref(sref)
	if not r["url"] or not is_local_host(r["host"]) or len(r["urlpath"]) != 1:
		return u""
	tinta = r["urlpath"][0]
	return tinta if re.match(r"^1:0:[0-9A-Fa-f]+:", tinta) else u""


def tp_releu(sref):
	"""Transponder data of the satellite channel played via Stream Relay, from the channel list (as for any channel),
	without querying the tuner; {} if not a relayed channel or unknown."""
	tinta = ref_releu_dvb(sref)
	if not tinta:
		return {}
	try:
		from enigma import eServiceCenter, eServiceReference, iServiceInformation
		ref = eServiceReference(tinta if tinta.endswith(u":") else tinta + u":")
		info = eServiceCenter.getInstance().info(ref)
		d = info.getInfoObject(ref, iServiceInformation.sTransponderData) if info is not None else None
		return d if isinstance(d, dict) else {}
	except Exception as e:
		log_once("tp_releu", e)
		return {}


def fe_releu(sref):
	"""Channel played via Stream Relay (OSCam/NCam, http://127.0.0.1:<port>/<DVB reference>): frontendInfo of the tuner
	holding it, via the local 8001 server session from which the relay takes the stream; None for any other service. The played
	channel is a stream without its own tuner: without this, the bar shows signal 0 and quality 0 (Eduard, test receiver SF8008, 11.11.2026)."""
	if not ref_din_flux(sref):
		return None
	try:
		from Hds.DabT2 import server8001
		return server8001.frontend_releu(sref)
	except Exception as e:
		log_once("fe_releu", e)
		return None


def fe_pentru(service, sref):
	"""frontendInfo to read for the played service: its own; for Stream Relay, the tuner holding the channel; for
	other streams, none (PVR channel zeros are not a measurement)."""
	if ref_din_flux(sref):
		if flux_releu(sref):
			# DAB/T2 relays have a real session on the carrier. We use
			# values normalized by the image driver, not the raw ioctl.
			p = rj_dict(receptie(sref) or {}, "purtator")
			ref = p.get("sref")
			if ref:
				try:
					from Hds.DabT2 import server8001
					return server8001.frontend_sesiune(ref)
				except Exception as e:
					log_once("fe_purtator", e)
			return None
		return fe_releu(sref)
	return service and service.frontendInfo()


# tuner status keys and iFrontendInformation constants from which they are read
_FE_CHEI = (("power", "signalPower"), ("quality", "signalQuality"), ("ber", "bitErrorRate"), ("lock", "lockState"),
	("number", "frontendNumber"))
FE_TOATE = tuple(k for k, c in _FE_CHEI)


def _citeste_chei(fe, val, chei, incercat):
	"""reads into val the keys from keys that are missing and have not been attempted yet; True when at least one has been read"""
	got = False
	for key, cname in _FE_CHEI:
		if key not in chei or key in val or key in incercat:
			continue
		incercat.add(key)
		c = _fe_const(cname)
		if c is None:
			continue
		try:
			val[key] = int(fe.getFrontendInfo(c))
			got = True
		except Exception:
			pass
	return got


def frontend_status(service, sref, chei=None):
	"""{'power','quality','ber','lock','number'} read from the tuner, memo 0,5 s on service. For a service played from
	a stream: the tuner holding the carrier (semnal_purtator, with 'carrier': True) or None, never PVR channel
	zeros.

	keys: only these are read (default all). On Vu+ each read is an I2C ioctl, with the main thread blocked for
	the duration (6ms on Duo 4K, longer on Solo SE): the theme bar shows only level and quality, so it requests
	only ("power",) and ("quality",). Memo stores only numbers, no enigma2 objects (a service stored here would
	not be released on channel change); a missing key requested in memo is read then, only once."""
	chei = FE_TOATE if chei is None else chei
	now = _now()
	if _fe_memo["ref"] == sref and 0.0 <= now - _fe_memo["t"] < 0.5:
		val = _fe_memo["val"]
		if not isinstance(val, dict) or _fe_memo.get("complet") or all(k in val for k in chei):
			return val
		try:
			fe = fe_pentru(service, sref)
			if fe:
				_citeste_chei(fe, val, chei, _fe_memo.setdefault("incercat", set()))
		except Exception as e:
			log_once("frontend", e)
		return val
	val = None
	complet = True
	incercat = set()
	try:
		din_flux = ref_din_flux(sref)
		fe = fe_pentru(service, sref)
		if din_flux and fe is None:
			val = semnal_purtator(sref)
		elif fe:
			val = {}
			complet = False
			if not _citeste_chei(fe, val, chei, incercat):
				complet = True
				try:
					d = fe.getAll(False)
				except Exception:
					d = None
				if isinstance(d, dict) and d:
					val = {
						"power": ival(d, "tuner_signal_power"),
						"quality": ival(d, "tuner_signal_quality"),
						"ber": ival(d, "tuner_bit_error_rate"),
						"lock": ival(d, "tuner_locked"),
						"number": ival(d, "tuner_number"),
					}
				else:
					val = None
	except Exception as e:
		log_once("frontend", e)
		val = None
		complet = True
	# A slow read must not expire the snapshot just before publishing it.
	_fe_memo["t"] = _now()
	_fe_memo["ref"] = sref
	_fe_memo["val"] = val
	_fe_memo["complet"] = complet
	_fe_memo["incercat"] = incercat
	return val


def percent16(v):
	try:
		v = int(v)
	except Exception:
		return None
	if v < 0:
		return None
	return max(0, min(100, v * 100 // 65535))


def tuner_name(number):
	try:
		number = int(number)
	except Exception:
		return u""
	if number < 0 or number > 25:
		return u""
	if number in _tuner_names:
		return _tuner_names[number]
	kind = u""
	try:
		mod = sys.modules.get("Components.NimManager")
		nm = getattr(mod, "nimmanager", None) if mod is not None else None
		slot = nm.nim_slots[number] if nm is not None else None
		if slot is not None:
			for attr in ("getType", "getFriendlyType"):
				fn = getattr(slot, attr, None)
				if fn is not None:
					try:
						kind = u(fn())
					except Exception:
						kind = u""
					if kind:
						break
			if not kind:
				kind = u(getattr(slot, "description", u""))
	except Exception:
		kind = u""
	name = join([u"%c" % (65 + number), kind[:24]])
	if len(_tuner_names) > 32:
		_tuner_names.clear()
	_tuner_names[number] = name
	return name


# ---------------------------------------------------------------- service, read once per event

def isi(name):
	"""iServiceInformation constant, or None on images where it is missing."""
	try:
		return getattr(_ISI, name, None)
	except Exception:
		return None


def hbbtv_semnalat(r):
	"""HbbTV on the running channel: True / False / None (unknown). A kernel
	with sHBBTVUrl answers itself. The image kernel HDSatelit reads the AIT and provides
	sAITPID from PMT (lib/dvb/pmt.cpp): 0 = no AIT HbbTV, over 0 = AIT PID. As long as the PMT is not read (-1), and on
	images without sAITPID, the answer comes from the track database (Components/HdsPisteCanale.py, read from PMT); a channel
	the database doesn't know is "unknown", not "no". If the AIT also has an application to start on RED: hbbtv_rosu."""
	try:
		from Components.HdsDvbIHbbtv import din_info
		if din_info(r.info(), _ISI) is not None:
			return True
	except (ImportError, AttributeError):
		pass
	# Our kernel has sHBBTVUrl in enum (from OE-Alliance), but servicedvb does not populate it (always ""): an empty URL does
	# not mean "no" when the kernel also provides sAITPID, which decides below (14.11.2026, Eduard: red sign without HbbTV text).
	if isi("sHBBTVUrl") is not None:
		if r.gets("sHBBTVUrl"):
			return True
		if isi("sAITPID") is None:
			return False
	# kernel providing the AIT PID from PMT (sAITPID: -1 PMT unread or program from cache, 0 no AIT, otherwise the PID)
	if isi("sAITPID") is not None:
		v = r.geti("sAITPID")
		if v >= 0:
			return v > 0
	try:
		from Components import HdsPisteCanale, HdsIndexCanale
		cheie = HdsIndexCanale.cheie_din_ref(r.sref())
		rec = HdsPisteCanale.baza().inregistrare(cheie) if cheie else None
	except Exception:
		return None
	if rec and "hb" in rec:
		return rec["hb"] == 1
	return None


def hbbtv_rosu(r):
	"""Red sign HbbTV in the bar: True when the AIT read by the kernel on the played channel has an application to start
	on RED and the sign setting is on (Components/HdsHbbtv.arata_semn, only on HDSatelit image). On images without
	sAITPID / sHBBTVAit or without module: False."""
	if isi("sAITPID") is None or isi("sHBBTVAit") is None:
		return False
	def fn():
		from Components import HdsHbbtv
		return HdsHbbtv.arata_semn(r.info(), _ISI)
	return r._memo("hbbtv_rosu", fn) is True


def rosu_deschide_hbbtv(r):
	"""RED on the bar opens the HbbTV application of the played channel: HbbTV started from settings and the read AIT has an
	application to start (same condition as HdsHbbtvPornire.hotarare_rosu; without the sign setting, which only concerns the sign).
	On images without sAITPID / sHBBTVAit or without module: False."""
	if isi("sAITPID") is None or isi("sHBBTVAit") is None:
		return False
	def fn():
		from Components import HdsHbbtv
		if not HdsHbbtv.hbbtv_pornit():
			return False
		rez = HdsHbbtv.rezumat(HdsHbbtv.din_info(r.info(), _ISI))
		return rez.get("are_hbbtv") is True and rez.get("aleasa") is not None
	try:
		return r._memo("rosu_hbbtv", fn) is True
	except Exception:
		return False


def rosu_text(r):
	"""RED key legend in the bar (Pro theme, HdsInfo RedKeyText): "HbbTV" on channels where RED
	opens the HbbTV application (Screens/InfoBar.hdsHbbtvRosu takes precedence over recording); otherwise what the user
	assigned to the key (Components/HdsTasteRapide, short), and without assignment "Record" (the usual function of the key
	on the bar). A "Nothing" assignment leaves the legend empty."""
	if rosu_deschide_hbbtv(r):
		return u"HbbTV"
	try:
		from Components import HdsTasteRapide
		a = HdsTasteRapide.sens_tasta("live", "red")
		if a == "none":
			return u""
		if a != "default":
			# key lists are created at import, sometimes before translation: text is translated again at display
			# (HdsTasteRapide.text_tasta, 553b0a53c); an already translated text passes unchanged
			text = HdsTasteRapide.text_actiune(a)
			traduce = getattr(HdsTasteRapide, "text_tasta", None)
			return u(traduce("red", text) if traduce else text)
	except Exception:
		pass
	return tr("epg_key_rec")


def text_hbbtv(r):
	""""yes" / "none" (channel does not announce HbbTV) / "unknown" (not read yet) for display."""
	v = hbbtv_semnalat(r)
	return tr("unknown") if v is None else (tr("yes") if v else tr("no_value"))


class Snap(object):
	__slots__ = ("what", "src", "f")


_snap = [None]
_page_readings = _thread_local()
_page_lots = [0]    # how many such batches are under way, on any thread


def snapshot(source, what):
	"""Data read from the service is shared among all converters receiving the same event.

	The source sends the same `what` tuple to all converters linked to it, so
	`what is` + same source means the same moment. No enigma2 object is kept (the service
	does not remain alive after change), only Python values.
	"""
	lot = getattr(_page_readings, "lot", None)
	if lot is not None:
		if what is None or what is lot[0]:
			# Keep the source and optional reader only until _page_notify returns.
			# Never put either in the snapshot shared beyond this call.
			key = id(source)
			entry = lot[1].get(key)
			if entry is not None and entry[0] is source:
				return entry[1]
			s = Snap()
			s.what, s.src, s.f = lot[0], key, {}
			if len(lot[1]) >= 16:
				lot[1].clear()
			lot[1][key] = (source, s, None)
			return s
		# A new event entering during drawing invalidates the batch reads.
		lot[1].clear()
	s = _snap[0]
	if what is not None and s is not None and s.what is what and s.src == id(source):
		return s
	s = Snap()
	s.what = what
	s.src = id(source)
	s.f = {}
	if what is not None:
		_snap[0] = s
	return s


_IP_VIDEO_TYPES = {
	"MPEG1": 6, "MPEG2": 0, "MPEG4": 4, "H263": 2, "H264": 1, "AVC": 1,
	"H265": 7, "HEVC": 7, "VC1": 3, "AVS": 16, "AVS2": 40, "VP8": 8, "VP9": 9,
}


def _ip_video_type(label):
	# GStreamer may include a profile or report a caps name instead of a tag.
	name = label.partition("(")[0].strip().upper()
	if name.startswith("VIDEO/X-"):
		name = name[8:]
	if name.endswith(" VIDEO"):
		name = name[:-6]
	return _IP_VIDEO_TYPES.get(name.replace(".", "").replace("-", ""), -1)


def _stream_video_type(r):
	ref = r.ref()
	path = ref["path"]
	# A literal URL has a colon inside field 10, which parse_ref usually sees escaped.
	if not ref["url"]:
		fields = r.sref().split(":", 10)
		path = fields[10] if len(fields) == 11 else ""
		scheme, separator, _ = path.partition("://")
		if not separator or not scheme.isalpha():
			return -1
	if ref["stype"] in RADIO_STYPES or is_audio_url(path) or path.lower().startswith(("dab://", "file://")):
		return -1
	if ref["url"] and r.kind() != "ip":
		return -1
	tag = r.gets("sTagVideoCodec")
	video = _ip_video_type(tag)
	if video >= 0:
		return video
	if "8897/tv/" in path:
		from Components import HdsIptvAdrese
		state = HdsIptvAdrese.stareCale(r.sref())
		if state and state.get("video_type") is not None:
			return state["video_type"]
	# Decoder state is global. Ignore it before video starts and for ambiguous
	# multi-decoder reports. Never infer a codec from the picture size.
	if r.geti("sVideoHeight") <= 0:
		return -1
	try:
		with open("/proc/vfmw/scd", encoding="ascii", errors="replace") as status:
			types = set()
			for line in status.read(16384).splitlines():
				key, _, value = line.partition(":")
				if key.strip() == "Cfg standard":
					types.add(_ip_video_type(value))
			if len(types) == 1:
				return types.pop()
	except OSError:
		pass
	return -1


def page_reader(source, what):
	"""Share native service handles only within one synchronous page notification."""
	lot = getattr(_page_readings, "lot", None)
	if lot is None or (what is not None and what is not lot[0]):
		return None
	key = id(source)
	entry = lot[1].get(key)
	if entry is not None and entry[0] is source and entry[2] is not None:
		return entry[2]
	# Reader obtains the bounded, source-specific snapshot and performs no I/O.
	reader = Reader(source, what)
	lot[1][key] = (source, lot[1][key][1], reader)
	return reader


# VIT2212A (22.12.2026): one Reader for all the converters that receive the same service event. Each of the ~120 texts of a channel change made
# its own and asked the kernel again for the same service and the same information. session.CurrentService opens this around the
# sending of one event and closes it at the end of it, whatever happens inside; the closed Reader gives back the service and its
# information at once (nothing of the old channel lives past the start of the new one), and an event that comes while another one
# is being sent has its own, after which the first one starts with a new Reader.
_event_reader = [None, None, None]    # the message being sent, the source, its Reader


def event_begin(what):
	"""-> what event_end needs"""
	before = _event_reader[0]
	_event_let_go()
	_event_reader[0] = what
	return before


def event_end(before):
	_event_let_go()
	_event_reader[0] = before


def _event_let_go():
	r, _event_reader[1], _event_reader[2] = _event_reader[2], None, None
	if r is not None:
		r._service = r._info = False


def event_reader(source, what):
	"""The Reader of the event being sent, for its source; for anything else, an ordinary one."""
	e = _event_reader
	if what is None or e[0] is not what:
		return Reader(source, what)
	if e[1] is source:
		return e[2]
	r = Reader(source, what)
	if e[1] is None:
		e[1], e[2] = source, r
	return r


class Reader(object):
	"""Lazy reads from the current service; each value once per event."""

	def __init__(self, source, what):
		self.source = source
		self.f = snapshot(source, what).f
		self._service = False
		self._info = False

	def service(self):
		if self._service is False:
			try:
				self._service = self.source.service
			except Exception:
				self._service = None
		return self._service

	def info(self):
		if self._info is False:
			self._info = None
			try:
				s = self.service()
				if s is not None:
					i = s.info()
					if i:
						self._info = i
			except Exception:
				self._info = None
		return self._info

	def _memo(self, key, fn):
		f = self.f
		if key in f:
			return f[key]
		try:
			v = fn()
		except Exception as e:
			log_once(key, e)
			v = None
		f[key] = v
		return v

	def _ip_tv(self):
		# Decoder 0 may still contain the last TV picture during radio or file playback.
		ref = self.ref()
		return (ref["url"] and ref["stype"] not in RADIO_STYPES and not ref["path"].lower().startswith(("file:", "/"))
			and not is_audio_url(ref["path"]) and self.kind() == "ip" and not ref_releu_dvb(self.sref()))

	def decoder_video(self, name):
		"""Return a missing IPTV video field from the main decoder, or zero if unavailable."""
		if name not in _VIDEO_NODES or not self._memo("ip_tv", self._ip_tv):
			return 0
		node, base = _VIDEO_NODES[name]
		try:
			# As in decoder.cpp, even digit-only sizes are hex (780 x 438 = Full HD).
			with open("/proc/stb/vmpeg/0/" + node) as stream:
				value = int(stream.read().strip(), base)
			if 0 < value <= (120000 if base == 10 else 16384):
				return value
		except (IOError, OSError, ValueError):
			pass
		return 0

	def geti(self, name):
		def fn():
			c = isi(name)
			i = self.info()
			if c is None or i is None:
				return -1
			v = i.getInfo(c)
			v = int(v) if v is not None else -1
			if v <= 0 and name in _VIDEO_NODES:
				return self.decoder_video(name) or v
			return v
		v = self._memo("i:" + name, fn)
		if name == "sVideoType" and (v is None or v < 0):
			v = self._memo("ip:video_type", lambda: _stream_video_type(self))
		return -1 if v is None else v

	def gets(self, name):
		def fn():
			c = isi(name)
			i = self.info()
			if c is None or i is None:
				return u""
			return u(i.getInfoString(c))
		v = self._memo("s:" + name, fn)
		return v or u""

	def sref(self):
		"""Reference from info; if the image returns it empty, the one held by the source (session.CurrentService.serviceref)."""
		s = self.gets("sServiceref")
		if s or self.info() is None:
			return s

		def fn():
			ref = getattr(self.source, "serviceref", None)
			ts = getattr(ref, "toString", None)
			return u(ts()) if ts is not None else u""
		return self._memo("sref_src", fn) or u""

	def ref(self):
		v = self._memo("ref", lambda: parse_ref(self.sref()))
		return v or parse_ref(u"")

	def tp(self):
		def fn():
			i = self.info()
			if i is None:
				return {}
			d = None
			c = isi("sTransponderData")
			if c is not None:
				try:
					d = i.getInfoObject(c)
				except Exception:
					d = None
			if (not isinstance(d, dict) or not d) and ref_releu_dvb(self.sref()):
				d = tp_releu(self.sref())
			if not isinstance(d, dict) or not d:
				d = None
				try:
					fe = fe_pentru(self.service(), self.sref())
					if fe:
						for call in (lambda: fe.getTransponderData(True), lambda: fe.getAll(True)):
							try:
								d = call()
							except Exception:
								d = None
							if isinstance(d, dict) and d:
								break
				except Exception:
					d = None
			return d if isinstance(d, dict) else {}
		return self._memo("tp", fn) or {}

	def caids(self):
		def fn():
			i = self.info()
			c = isi("sCAIDs")
			if i is None or c is None:
				return []
			return clean_caids(i.getInfoObject(c))
		return self._memo("caids", fn) or []

	def crypted(self):
		return self.geti("sIsCrypted") == 1 or bool(self.caids())

	def acces_acum(self):
		""""encrypted" / "fta" from current analysis (CAIDs or sIsCrypted from PMT), None until found: kernel
		returns sIsCrypted = -1 until PMT arrives (servicedvb.cpp), and -1 does not mean FTA."""
		if self.caids() or self.geti("sIsCrypted") == 1:
			return "criptat"
		if self.geti("sIsCrypted") == 0:
			return "fta"
		return None

	def acces(self):
		"""What the bar shows for access: current state; until analysis arrives, the one remembered on the channel (image
		module Components/HdsAccesCanale.py), and without it None = nothing on screen. On
		images without the module nothing is remembered, but FTA is no longer shown before analysis."""
		def fn():
			acum = self.acces_acum()
			try:
				from Components import HdsAccesCanale
			except ImportError:
				return acum
			try:
				return HdsAccesCanale.acces(self.sref(), acum)
			except Exception as e:
				log_once("acces tinut minte", e)
				return acum
		return self._memo("acces", fn)

	def caidpids(self):
		def fn():
			i = self.info()
			c = isi("sCAIDPIDs")
			if i is None or c is None:
				return []
			return clean_caidpids(i.getInfoObject(c))
		return self._memo("caidpids", fn) or []

	def track_list(self):
		"""([(codec, language, pid), ...], index of current track or -1). All audio tracks."""
		def fn():
			s = self.service()
			a = piste_sunet(s)
			if not a:
				return ([], -1)
			n = int(a.getNumberOfTracks() or 0)
			if n <= 0:
				return ([], -1)
			try:
				cur = int(a.getCurrentTrack())
			except Exception:
				cur = -1
			rows = []
			limbi = []
			vazute = {}
			comp = []

			def componente():
				# EIT components are read once, only if a track has component text instead of language
				if not comp:
					comp.append(componente_sunet(self.info()))
				return comp[0]
			for k in range(min(n, 32)):
				ti = a.getTrackInfo(k)
				desc = lang = u""
				pid = -1
				if ti:
					for attr in ("getDescription", "getLanguage", "getPID"):
						fnc = getattr(ti, attr, None)
						if fnc is None:
							continue
						try:
							v = fnc()
						except Exception:
							continue
						if attr == "getDescription":
							desc = u(v)
						elif attr == "getLanguage":
							lang = u(v)
						else:
							pid = ival({"p": v}, "p")
				piste = _pl()
				if piste is not None and callable(getattr(piste, "limbaAudio", None)):
					lang = piste.limbaAudio(s, k, lang)
				nume, varianta = limba_pistei(lang, componente, vazute)
				limbi.append(nume)
				# "Audiodeskription" / "Originalton" tracks remain distinct: variant next to language
				# the channels are known only from a home server
				rows.append((join([audio_codec(desc), u(getattr(ti, "canale", u""))]), join([nume, varianta]), pid))
			self.f["limbi_piste"] = limbi
			return (rows, cur if 0 <= cur < n else -1)
		v = self._memo("tracks", fn)
		return v if v else ([], -1)

	def sub_list(self):
		"""(list of tuples from getSubtitleList with at least 5 fields, started track or None)."""
		def fn():
			s = self.service()
			sub = s and s.subtitle()
			if not sub:
				return ([], None)
			lst = sub.getSubtitleList()
			rows = [e for e in lst if isinstance(e, (list, tuple)) and len(e) >= 5] if isinstance(lst, (list, tuple)) else []
			cur = None
			fnc = getattr(sub, "getCachedSubtitle", None)
			if fnc is not None:
				try:
					cur = fnc()
				except Exception:
					cur = None
			return (rows[:32], cur if isinstance(cur, (list, tuple)) else None)
		v = self._memo("sublist", fn)
		return v if v else ([], None)

	def rj(self):
		return self._memo("rj", lambda: receptie(self.sref()))

	def audio(self):
		"""(number of tracks, current track codec, current track language)."""
		def fn():
			s = self.service()
			a = piste_sunet(s)
			if not a:
				return (0, u"", u"")
			n = int(a.getNumberOfTracks() or 0)
			if n <= 0:
				return (0, u"", u"")
			cur = -1
			try:
				cur = int(a.getCurrentTrack())
			except Exception:
				cur = -1
			if cur < 0 or cur >= n:
				cur = 0
			ti = a.getTrackInfo(cur)
			if not ti:
				return (n, u"", u"")
			desc = u""
			lang = u""
			try:
				desc = u(ti.getDescription())
			except Exception:
				pass
			try:
				lang = u(ti.getLanguage())
			except Exception:
				pass
			nume = language_name(lang)
			if not nume and lang:
				# EIT component text instead of language: language from the component's ISO code, as in track_list
				self.track_list()
				limbi = self.f.get("limbi_piste") or []
				nume = limbi[cur] if 0 <= cur < len(limbi) else u""
			return (n, audio_codec(desc), nume)
		return self._memo("audio", fn) or (0, u"", u"")

	def subtitles(self):
		def fn():
			s = self.service()
			sub = s and s.subtitle()
			if not sub:
				return 0
			lst = sub.getSubtitleList()
			return len(lst) if isinstance(lst, (list, tuple)) else 0
		return self._memo("subs", fn) or 0

	def kind(self):
		"""Reception type: s, c, t, a, dab_native, dab_relay, dab_streamer, t2mi_url, ip, file, record or ''."""
		def fn():
			if self.info() is None:
				return ""
			r = self.ref()
			path = r["path"].lower()
			if r["type"] == 4115 or path.startswith(u"dab://"):
				return "dab_native"
			if r["url"]:
				host = r["host"]
				port = host_port(host)
				up = [p.lower() for p in r["urlpath"]]
				if port == 5237 and is_local_host(host):
					return "dab_streamer"
				if u"t2mi" in up:
					return "t2mi_url"
				if port == 8888 and is_local_host(host):
					return "dab_relay"
				if u"dab" in up and is_local_host(host):
					return "dab_relay"
				if ref_releu_dvb(self.sref()):
					# satellite channel (cable, terrestrial) via Stream Relay: its transponder type
					k = tp_kind(self.tp())
					if k:
						return k
				return "ip"
			k = tp_kind(self.tp())
			if path.startswith(u"/"):
				return "record" if r["type"] in (1, 257) else "file"
			if k == "dab":
				return "dab_native"
			if k:
				return k
			if r["type"] not in (1, 257, -1):
				return "file"
			return ""
		return self._memo("kind", fn) or ""

	def rj_type(self):
		d = self.rj()
		if not d:
			return u""
		return u(d.get("tip")).upper()

	def is_dab(self):
		k = self.kind()
		if k in ("dab_native", "dab_relay", "dab_streamer"):
			return True
		return self.rj_type().startswith(u"DAB")

	def is_t2mi(self):
		k = self.kind()
		if k == "t2mi_url":
			return True
		if k == "s" and ival(self.tp(), "t2mi_plp_id") >= 0:
			return True
		if self.rj_type() == u"T2-MI":
			return True
		return k == "ip" and bool(rj_dict(self.rj() or {}, "t2"))

	def carrier_tp(self):
		"""Carrier transponder for DAB or T2-MI received as stream: from json, from URL, from 4115 reference."""
		def fn():
			d = self.rj()
			p = rj_dict(d or {}, "purtator")
			if p:
				return p
			k = self.kind()
			r = self.ref()
			cref = None
			if k == "dab_native":
				f = r["fields"]
				if len(f) > 6:
					cref = u"1:0:%s:0:0:0:" % u":".join(f[2:7])
			elif k == "dab_streamer" and len(r["urlpath"]) > 1:
				cref = r["urlpath"][1]
			elif k == "t2mi_url":
				up = r["urlpath"]
				for i, seg in enumerate(up):
					if seg.lower() == u"t2mi" and len(up) > i + 2:
						cref = up[i + 2]
						break
			if not cref or cref.count(u":") < 9:
				return {}
			return static_tp(cref)
		return self._memo("carrier", fn) or {}


_static_tp_memo = {"ref": None, "tp": {}}


def static_tp(cref):
	"""Transponder from channel list for a reference (without tuning)."""
	if _static_tp_memo["ref"] == cref:
		return _static_tp_memo["tp"]
	tp = {}
	try:
		mod = sys.modules.get("enigma")
		ref = mod.eServiceReference(str(cref) if not PY2 else u(cref).encode("utf-8"))
		sinfo = mod.eServiceCenter.getInstance().info(ref)
		c = isi("sTransponderData")
		if sinfo and c is not None:
			d = sinfo.getInfoObject(ref, c)
			if isinstance(d, dict):
				tp = d
	except Exception as e:
		log_once("static_tp", e)
		tp = {}
	_static_tp_memo["ref"] = cref
	_static_tp_memo["tp"] = tp
	return tp


# ================================================================ OSD extins

def reader_etp(r):
	"""(transponder, type) for reception fields; for DAB/T2-MI via stream, the carrier. Memo per event."""
	def fn():
		k = r.kind()
		if k in ("s", "c", "t", "a"):
			return (r.tp(), k)
		if k == "record":
			tp = r.tp()
			return (tp, tp_kind(tp))
		if k in ("dab_native", "dab_relay", "dab_streamer", "t2mi_url", "ip"):
			tp = r.carrier_tp()
			if tp:
				kk = tp_kind(tp)
				if not kk and tp.get("frequency"):
					kk = "s"
				return (tp, kk)
		return ({}, "")
	v = r._memo("etp", fn)
	return v if v else ({}, "")


# ---------------------------------------------------------------- common options: page and reception filters

FILTERS = ("OnS", "OnC", "OnT", "OnT1", "OnT2", "OnDvb", "OnIp", "OnRotor")
# stream reception types that have a DVB carrier held by a receiver tuner (reader_etp)
FEL_FLUX_PURTATOR = ("dab_native", "dab_relay", "dab_streamer", "t2mi_url", "ip")


def parse_page_filters(tokens):
	"""(page 1..6 or 0, filters) from argument chunks: `P2`, `OnS`, `OnC`... The rest is ignored."""
	page = 0
	filters = []
	for t in tokens:
		t = str(t).strip()
		if len(t) == 2 and t[0] == "P" and t[1] in "123456":
			page = int(t[1])
		elif t in FILTERS and t not in filters:
			filters.append(t)
	return page, tuple(filters)


def filter_ok(r, filters):
	"""True if reception type matches at least one filter (no filters: always)."""
	if not filters:
		return True
	if r.info() is None:
		return False
	k = r.kind()
	tp, ek = reader_etp(r)
	for f in filters:
		if f == "OnS" and ek == "s":
			return True
		if f == "OnC" and ek == "c":
			return True
		if f == "OnT" and ek == "t":
			return True
		if f == "OnT1" and ek == "t" and not ter_is_t2(tp):
			return True
		if f == "OnT2" and ek == "t" and ter_is_t2(tp):
			return True
		if f == "OnRotor" and k == "s":
			n = fe_number(r)
			if n >= 0 and has_rotor(n, ival(tp, "orbital_position")):
				return True
		# a DAB+ station / DVB-T2 program received via relay: signal is that of the tuner holding the carrier (DVB)
		if f == "OnDvb" and (k in ("s", "c", "t", "a") or (k in FEL_FLUX_PURTATOR and ek in ("s", "c", "t", "a"))):
			return True
		if f == "OnIp" and k not in ("s", "c", "t", "a", "") and ek not in ("s", "c", "t", "a"):
			return True
	return False


# ---------------------------------------------------------------- pages (SecondInfoBar: manual, with rotation only on request)

PAGES = (1, 2, 3, 4, 5, 6)
# order in which pages are shown: channel guide (5) first, then technical pages. Numbers from skin (P1..P6,
# Page,<n>) remain; only their place in the valid page list changes, thus position, dots, and title.
PAGE_ORDER = (5, 1, 2, 3, 4, 6)
EPG_PAGE = 5
PAGE_KEYS = {1: "page_reception", 2: "page_antenna", 3: "page_av", 4: "page_service", 5: "page_guide", 6: "page_receiver"}
# how long the request to reopen the bar on the guide remains valid after a screen opened from it (seconds)
PAGE_RESUME_S = 5.0
# 0 = manual (default): page changes only from screen keys (left / right) and stays put as
# long as the screen is open. Otherwise seconds per page, chosen in the skin settings panel (HdsSkinSetari):
# config.plugins.HdsSkin.page, or `rotation=` / `page=` from its file, if the plugin has not defined the option yet
PAGE_MANUAL = 0.0
PAGE_PERIOD = PAGE_MANUAL
PAGE_PERIODS = (0, 4, 5, 6, 7, 8, 10, 12, 15, 20)
# an older version of the panel wrote `page=7` in any saved .conf, and when no one had chosen the time (7
# was the default); so `page=7` is not a choice: it moves on (config, then manual). Other old values remain.
PAGE_OLD_DEFAULT = 7
PAGE_CONF = "/etc/enigma2/hdsatelit-culori.conf"

try:
	import weakref as _weakref
except Exception:
	_weakref = None

# active = shown page; valid = pages with data for the played service, in PAGE_ORDER; t0 = when rotation count
# started; period = seconds per page (0 = manual), read once per show (page_start), not per tick; untouched = since
# showing, the user has not pressed any page or cursor key (then the bar switches to guide by itself when EPG
# arrives); resume = (service, event id, moment) after a screen opened from the bar, so the bar reopens on the
# guide with the cursor on the same event
_pages = {"active": 5, "valid": PAGE_ORDER, "t0": 0.0, "slot": 0, "shown": False, "period": PAGE_PERIOD,
	"neatins": False, "reia": None}
_page_conf = {"mtime": None, "v": None}


def _page_period_value(v):
	"""Seconds per page from text (0 = manual), only values from the panel; otherwise None. Do not throw."""
	try:
		n = int(v.strip())
	except Exception:
		return None
	return float(n) if n in PAGE_PERIODS else None


def _page_period_conf():
	"""Choice from the panel file; reread only when mtime changes. None if missing.
	`rotation=` (new form): 0 = manual or seconds. `page=` (old form), only when `rotation=` is missing:
	7 = old default, not a choice (None); other values remain."""
	try:
		st = os.stat(PAGE_CONF)
	except Exception:
		_page_conf["mtime"] = None
		_page_conf["v"] = None
		return None
	try:
		if _page_conf["mtime"] != st.st_mtime:
			_page_conf["mtime"] = st.st_mtime
			_page_conf["v"] = None
			nou = vechi = None
			with open(PAGE_CONF, "rb") as f:
				for line in f.read(4096).splitlines():
					line = line.strip()
					if line.startswith(b"rotire="):
						nou = _page_period_value(line.split(b"=", 1)[1])
					elif line.startswith(b"pagina="):
						vechi = _page_period_value(line.split(b"=", 1)[1])
						if vechi == PAGE_OLD_DEFAULT:
							vechi = None
			_page_conf["v"] = nou if nou is not None else vechi
	except Exception as e:
		_page_conf["v"] = None
		log_once("page_period", e)
	return _page_conf["v"]


def page_period_read():
	"""Seconds per page, 0 = manual: HdsSkinSetari panel file (written atomically on save; remains even when
	/etc/enigma2/settings fails to save), otherwise option from config, otherwise manual.
	Cheap (a stat, file only when changed); called only from page_start. Do not throw."""
	v = _page_period_conf()
	if v is not None:
		return v
	try:
		mod = sys.modules.get("Components.config")
		v = _page_period_value(mod.config.plugins.HdsSkin.pagina.value)
		if v is not None:
			return v
	except Exception:
		pass
	return PAGE_PERIOD
# page (0 = any change) -> {id: converter}, with weak references (do not keep converter alive)
_page_subs = {}


def page_active():
	return _pages["active"]


def page_hidden(page):
	"""The converter of the `page` (P<n>) page has nothing to show: page is not active or the page screen is hidden.
	While hidden, page_stop leaves the first page in order (guide) active, so checking only the active page
	would make its converters recalculate on every service event (on every zap, several times), for a screen
	that is not visible. On showing, page_start refreshes them."""
	if not page:
		return False
	return not _pages["shown"] or _pages["active"] != page


def page_valid():
	return _pages["valid"]


def page_subscribe(conv, page):
	try:
		d = _page_subs.get(page)
		if d is None:
			d = _weakref.WeakValueDictionary() if _weakref is not None else {}
			_page_subs[page] = d
		elif d.get(id(conv)) is conv:
			return
		d[id(conv)] = conv
	except Exception as e:
		log_once("page_subscribe", e)


def page_unsubscribe(conv):
	try:
		for d in list(_page_subs.values()):
			d.pop(id(conv), None)
	except Exception:
		pass


def _page_targets(pages):
	targets = {}
	for page in pages:
		d = _page_subs.get(page)
		if d is not None:
			try:
				for key, conv in list(d.items()):
					targets[key] = conv
			except Exception:
				pass
	return targets


def _page_notify(targets, what=None):
	"""Synchronous batch: the old _on_page() contract remains valid, Reader splits values.
	Explicit refresh is always transmitted; only identical page_set is already stopped."""
	if not targets:
		return
	previous = getattr(_page_readings, "lot", None)
	if previous is not None:
		previous[1].clear()
	lot = [what, {}]
	_page_readings.lot = lot
	_page_lots[0] += 1
	try:
		refresh_lang()
		# Optional contract with memory on GUI turn. Two changes can have the same
		# t0 on a low-resolution clock; the new batch must see the current service.
		mod = sys.modules.get("Components.Converter.HdsInfo")
		clear = getattr(mod, "golesteCitiriPagina", None)
		if clear is not None:
			try:
				clear()
			except Exception as e:
				log_once("page readings", e)
		for conv in list(targets.values()):
			try:
				fn = getattr(conv, "_on_refresh", None) if what is not None else None
				if fn is not None:
					fn(what)
				else:
					conv._on_page()
			except Exception as e:
				log_once("page refresh" if what is not None else "page notify", e)
	finally:
		lot[1].clear()
		if previous is not None:
			previous[1].clear()
		_page_readings.lot = previous
		_page_lots[0] -= 1


def page_set(active, valid=None):
	"""Changes the active page (and valid page list); notifies only affected converters. Returns True if something changed.
	On page change (key or rotation) the rotation count starts over: the chosen page stays for a full period."""
	old = _pages["active"]
	oldvalid = _pages["valid"]
	valid = page_order(valid if valid is not None else oldvalid) or (1,)
	try:
		active = int(active)
	except Exception:
		active = 0
	if active not in PAGES:
		active = valid[0]
	if active == old and valid == oldvalid:
		return False
	_pages["active"] = active
	_pages["valid"] = valid
	if active != old:
		_pages["t0"] = _now()
		_pages["slot"] = 0
	_page_notify(_page_targets((0, old, active)))
	return True


def page_order(pages):
	"""Given pages, without duplicates, in order of showing (PAGE_ORDER); unknown numbers are left aside."""
	try:
		have = set([int(p) for p in pages])
	except Exception:
		return ()
	return tuple([p for p in PAGE_ORDER if p in have])


def valid_pages(r):
	"""Data pages for the played service, in display order: 5 guide with EPG only (current event or
	program in EPG cache), 1 reception always, 2 antenna for DVB reception only, 3 image and sound when
	playing, 4 service for DVB and recordings, 6 receiver always."""
	pages = set([1, 6])
	try:
		if r.info() is not None:
			k = r.kind()
			if k in ("s", "c", "t", "a"):
				pages.add(2)
			pages.add(3)
			if k in ("s", "c", "t", "a", "record"):
				pages.add(4)
			if event_data(r, 0) or epg_list(r):
				pages.add(EPG_PAGE)
	except Exception as e:
		log_once("valid_pages", e)
	return page_order(pages)


def _page_before(valid, cur):
	"""Valid page coming right before `cur`; if none, the first valid one after it."""
	try:
		k = PAGE_ORDER.index(cur)
	except ValueError:
		return valid[0]
	for p in reversed(PAGE_ORDER[:k]):
		if p in valid:
			return p
	for p in PAGE_ORDER[k + 1:]:
		if p in valid:
			return p
	return valid[0]


def page_next(valid, cur, d):
	"""Page at `d` positions from `cur` in the `valid` list (display order), with wrap-around."""
	valid = tuple(valid) or (1,)
	if cur not in valid:
		return valid[0]
	return valid[(valid.index(cur) + (1 if d > 0 else -1)) % len(valid)]


def page_touch():
	"""User key on the bar (page, cursor, description): bar is no longer "untouched", reopen request is cleared,
	and rotation (if enabled) starts over so the page doesn't change under the user's hand."""
	_pages["neatins"] = False
	_pages["reia"] = None
	_pages["t0"] = _now()
	_pages["slot"] = 0


def page_step(d):
	"""Page key: next (d > 0) or previous valid page, by display order, with wrap-around.
	Returns the displayed page."""
	nxt = page_next(_pages["valid"], _pages["active"], d)
	page_touch()
	page_set(nxt)
	return nxt


def page_resume_set(sref, event_id):
	"""After a screen opened from the bar (timer, guide): bar reopens on the guide, with the cursor on the `event_id`
	event, if the service is the same and no more than PAGE_RESUME_S seconds have passed."""
	_pages["reia"] = (norm_ref(sref), event_id, _now())


def _page_resume(r):
	"""Event ID from the reopen request, if still valid for the played service; otherwise None (and
	expired request is cleared)."""
	v = _pages.get("reia")
	if not v:
		return None
	sref, eid, t = v
	dt = _now() - t
	if not 0.0 <= dt <= PAGE_RESUME_S or not sref or sref != norm_ref(r.sref()):
		_pages["reia"] = None
		return None
	return eid


def page_start(r):
	"""Screen is shown (or service changes while visible): first valid page in order (guide when EPG exists);
	after a screen opened from the bar, guide with cursor on the same event. With rotation, the count
	starts from now. Called twice on show (screen and PageTick): reopen request is not consumed here."""
	# VIT2112A: the data of the receiver page (model, image, chip, cores) is read in the background and its texts are not asked again
	# when it arrives: started here, with the bar, it is ready before the keys can reach that page (it stayed empty the first time)
	try:
		box_info()
	except Exception as e:
		log_once("box_info", e)
	era_ascuns = not _pages["shown"]
	_pages["shown"] = True
	_pages["t0"] = _now()
	_pages["slot"] = 0
	_pages["period"] = page_period_read()
	_pages["neatins"] = True
	sel_reset()
	epg_reset()
	ca_reset()
	valid = valid_pages(r)
	target = valid[0]
	eid = _page_resume(r)
	if eid is not None and EPG_PAGE in valid:
		target = EPG_PAGE
		epg_select_id(eid)
	# Same page as on hide: page_set announces nothing, so the page is redrawn here: guide always (cursor cleared on
	# hide, or placed on the event before the screen opened from the bar), any other on transition from hidden to
	# visible (while the screen was hidden, its converters were not recalculated: page_hidden).
	if not page_set(target, valid) and (target == EPG_PAGE or era_ascuns):
		page_refresh(target)


def page_stop():
	"""Screen is hidden: back to the first page in order, so that it is seen first on the next opening. Reopen
	request is not cleared here (screen opened from the bar hides it)."""
	era_vazut = _pages["shown"]
	_pages["shown"] = False
	_pages["slot"] = 0
	sel_reset()
	epg_reset()
	ca_reset()
	valid = _pages["valid"]
	if not page_set(valid[0] if valid else 1) and era_vazut:
		# Even the guide remaining active must be cleared when the screen disappears.
		_page_notify(_page_targets((0, _pages["active"])))


def page_tick(r, dirty=False):
	"""Called by PageTick every 500 ms and when new service data arrives (dirty, e.g., EPG). Manual (period
	0): page does not move by itself; on dirty, only the valid page list is rebuilt and the page remains the same
	as long as it is valid. With rotation: reads nothing if it is not the change turn; next page by display order. While
	the bar is untouched, the guide that just became valid (EPG arrived after show) moves to the front. A page
	that is no longer valid moves to the valid one before it in order (1 is always valid)."""
	if not _pages["shown"]:
		return False
	period = _pages["period"]
	advance = False
	if period and period > 0:
		now = _now()
		if now < _pages["t0"]:
			_pages["t0"] = now
			_pages["slot"] = 0
		slot = int((now - _pages["t0"]) / period)
		advance = slot != _pages["slot"]
		_pages["slot"] = slot
	if not advance and not dirty:
		return False
	valid = valid_pages(r)
	cur = _pages["active"]
	if advance:
		nxt = page_next(valid, cur, 1)
	elif _pages["neatins"] and valid[0] == EPG_PAGE and cur != EPG_PAGE:
		nxt = EPG_PAGE
	elif cur in valid:
		nxt = cur
	else:
		nxt = _page_before(valid, cur)
	return page_set(nxt, valid)


def page_dots():
	"""`· • · ·` : a mark on each valid page, `•` on the active one (skin font has no circles)."""
	return u"  ".join([u"•" if p == _pages["active"] else u"·" for p in _pages["valid"]])


def page_position():
	"""(position of the active page among valid ones, 1..n; n)."""
	valid = _pages["valid"]
	try:
		return valid.index(_pages["active"]) + 1, len(valid)
	except Exception:
		return 1, len(valid)


def page_refresh(page=None):
	"""Redraws a page's converters (default the active one) without changing it, only while the screen is
	visible. Called after a selection from the display or web: selectTrack and enableSubtitles send no service event.
	All receive the same new `what`, so the service is read only once (Reader / snapshot). True if announced."""
	if not _pages["shown"]:
		return False
	page = _pages["active"] if page is None else page
	what = (-1, "hds_refresh", _now())
	targets = _page_targets((page,))
	_page_notify(targets, what)
	return bool(targets)


# ---------------------------------------------------------------- page 3: cursor and display choices Detailed
# display is interactive on page 3 (Video, audio): up / down moves a cursor on a single list, in the order of audio
# tracks, "No subtitles", subtitles, then "Other choices" (audio channel, downmix AC3 / DTS). OK selects the row: on
# the HDSatelit image from Screens/SecondInfoBar.py, on others from HdsSkinSetari/taste_afisaj.py. The state stays here,
# next to the pages, so it works on any image that has the skin. The cursor is tracked by key (track i, subtitle tuple,
# choice name), not by position: a reordered list does not move the cursor to another track; a track that disappears
# leaves it on the row at the same position (truncated to the last row). The
# actual choice of track and subtitle is NOT done here: the image module Components/HdsPisteLimbi.py is called (it
# remembers the manual choice per channel); only where it is missing (other images) is the classic path followed.

SEL_PAGE = 3
# k = row key under cursor; as long as user hasn't pressed up / down (mut False) cursor stays on active audio
# track i = last position (for disappearing key); top = first row seen in column; vis = rows seen (from skin).
_sel = {"k": None, "i": 0, "mut": False, "top": {"a": 0, "s": 0}, "vis": {"a": MAX_ROWS, "s": MAX_ROWS}}


def sel_reset():
	"""On show, on zap, and on hide: cursor returns to the active audio track, lists at the top."""
	_sel["k"] = None
	_sel["i"] = 0
	_sel["mut"] = False
	_sel["top"] = {"a": 0, "s": 0}


def sel_visible(col, n):
	"""Skin specifies how many rows are visible in column `a` (sound) or `s` (subtitles, with "No subtitles")."""
	try:
		n = int(n)
		if col in ("a", "s") and 1 <= n <= ROW_LIMIT:
			_sel["vis"][col] = n
	except Exception:
		pass


def sub_key(e):
	"""Subtitle key: first 4 fields of the tuple (type, PID, page, magazine), as in same_sub."""
	try:
		return tuple([int(x) for x in e[:4]])
	except Exception:
		return None


def _sysinfo(name):
	try:
		from Components.SystemInfo import SystemInfo
		return bool(SystemInfo.get(name, False))
	except Exception:
		return False


def _cfg_downmix(kind):
	"""config.av.downmix_ac3 / downmix_dts, or None on images where missing."""
	try:
		mod = sys.modules.get("Components.config")
		return getattr(mod.config.av, "downmix_" + kind, None)
	except Exception:
		return None


def sel_extras(r):
	"""Selections on the right, only those usable here: audio channel (if service has tracks and
	audioChannel), AC3 / DTS downmix (if board supports it), "Return to automatic selection" (only when channel
	has a manual selection, remembered by HdsPisteLimbi). HbbTV is just a read-only row, not in the cursor."""
	def fn():
		out = []
		if r.track_list()[0] and piste_canal(r.service()) is not None:
			out.append("canal")
		if _sysinfo("CanDownmixAC3") and _cfg_downmix("ac3") is not None:
			out.append("ac3")
		if _sysinfo("CanDownmixDTS") and _cfg_downmix("dts") is not None:
			out.append("dts")
		if piste_memorat(r)["are"]:
			out.append("auto")
		return tuple(out)
	return r._memo("sel_extras", fn) or ()


def sel_items(r):
	"""List of selectable rows, in cursor order: ("a", i), ("s", None), ("s", key), ("x", name)."""
	rows = r.track_list()[0]
	subs = r.sub_list()[0]
	items = [("a", k) for k in range(len(rows))]
	items.append(("s", None))
	for e in subs:
		k = sub_key(e)
		if k is not None:
			items.append(("s", k))
	for x in sel_extras(r):
		items.append(("x", x))
	return items


def _sel_home(r):
	"""Where the cursor stays until the first press: active audio track; without tracks, active subtitle or "No subtitles"."""
	rows, cur = r.track_list()
	if rows:
		return ("a", cur if cur >= 0 else 0)
	scur = r.sub_list()[1]
	return ("s", sub_key(scur) if scur is not None else None)


def sel_pos(r):
	"""(selectable rows, cursor position). Changes nothing except the remembered position."""
	items = sel_items(r)
	if not items:
		return items, -1
	k = _sel["k"] if _sel["mut"] else _sel_home(r)
	try:
		i = items.index(k)
	except ValueError:
		i = max(0, min(_sel["i"], len(items) - 1))
	_sel["i"] = i
	if _sel["mut"]:
		_sel["k"] = items[i]
	return items, i


def sel_move(r, d):
	"""Up (-1) / down (+1); from the end it wraps to the other end, as in lists. True if moved."""
	items, i = sel_pos(r)
	if i < 0 or len(items) < 2:
		return False
	i = (i + d) % len(items)
	_sel["i"] = i
	_sel["k"] = items[i]
	_sel["mut"] = True
	return True


def sel_column(r, col):
	"""(number of rows in the column, cursor position in it or -1). `a` = audio tracks; `s` = "No subtitles"
	(row 0) and subtitles; `x` = selections on the right."""
	items, i = sel_pos(r)
	k = items[i] if i >= 0 else None
	if col == "a":
		n = len(r.track_list()[0])
		return n, (k[1] if k is not None and k[0] == "a" else -1)
	if col == "s":
		keys = [None] + [sub_key(e) for e in r.sub_list()[0]]
		j = -1
		if k is not None and k[0] == "s":
			try:
				j = keys.index(k[1])
			except ValueError:
				j = -1
		return len(keys), j
	ex = sel_extras(r)
	j = -1
	if k is not None and k[0] == "x" and k[1] in ex:
		j = ex.index(k[1])
	return len(ex), j


def sel_top(r, col):
	"""First row seen in column `a` / `s`: list scrolls to keep cursor visible."""
	if col not in ("a", "s"):
		return 0
	n, j = sel_column(r, col)
	v = _sel["vis"][col]
	top = _sel["top"].get(col, 0)
	if j >= 0:
		if j < top:
			top = j
		elif j >= top + v:
			top = j - v + 1
	top = max(0, min(top, n - v)) if n > v else 0
	_sel["top"][col] = top
	return top


def sel_on_row(r, col, n):
	"""True when cursor is on visible row n (1..) of the column."""
	cnt, j = sel_column(r, col)
	return j >= 0 and j == sel_top(r, col) + n - 1


def sel_more(r, col):
	""""1-6 / 14" when column has more rows than visible; otherwise nothing."""
	n = sel_column(r, col)[0]
	v = _sel["vis"].get(col, MAX_ROWS)
	if n <= v:
		return u""
	top = sel_top(r, col)
	return u"%d-%d / %d" % (top + 1, min(n, top + v), n)


def extra_text(r, name):
	""""Audio channel: Stereo", "AC3 Downmix: on"."""
	if name == "canal":
		c = piste_canal(r.service())
		val = {0: tr("sel_left"), 1: tr("sel_stereo"), 2: tr("sel_right")}.get(c, u"")
		return u"%s: %s" % (tr("sel_audio_channel"), val) if val else tr("sel_audio_channel")
	if name in ("ac3", "dts"):
		on = _downmix_acum(name, _cfg_downmix(name))
		return u"%s: %s" % (tr("sel_downmix_" + name), tr("on") if on else tr("off"))
	if name == "auto":
		return tr("sel_auto")
	return u""


def sel_ok(r, prop):
	"""OK on page 3: selects row under cursor. `prop` = bar owner (InfoBar or MoviePlayer), for subtitles.
	OK on already active subtitle stops it (as in Audio screen). True if something changed."""
	items, i = sel_pos(r)
	if i < 0:
		return False
	kind, v = items[i]
	service = r.service()
	if kind == "a":
		return piste_alege_audio(service, v, getattr(prop, "session", None))
	if kind == "s":
		subs, scur = r.sub_list()
		if v is None:
			t = None
		else:
			t = None
			for e in subs:
				if sub_key(e) == v:
					t = e
					break
			if t is None:
				return False
			if same_sub(t, scur):
				t = None
		return piste_alege_subtitrare(prop, t)
	if kind == "x":
		return alege_extra(service, v)
	return False


def alege_extra(service, name):
	"""Audio channel switches to next (left, stereo, right); downmix is toggled and saved."""
	if name == "canal":
		c = piste_canal(service)
		if c is None:
			return False
		return piste_alege_canal(service, (c + 1) % 3)
	if name == "auto":
		return piste_uita()
	if name in ("ac3", "dts"):
		c = _cfg_downmix(name)
		if c is None:
			return False
		try:
			from Components.AVSwitch import setDownmix
		except ImportError:
			setDownmix = None
		try:
			if setDownmix is not None:
				# HDSatelit image: sets value, switches output to Manual if it was Automatic, single write.
				setDownmix(name, not _downmix_acum(name, c))
			else:
				c.value = not c.value
				c.save()
			return True
		except Exception as e:
			log_once("downmix", e)
	return False


def _downmix_acum(name, c):
	"""AC3 / DTS downmix that the driver is doing now (Components/AVSwitch.downmixAcum on HDSatelit image: on "Automatic"
	the row value from settings is not the one used); on other images the value from settings."""
	try:
		from Components.AVSwitch import downmixAcum
		v = downmixAcum(name)
	except Exception:
		v = None
	return bool(c is not None and c.value) if v is None else bool(v)


def sunet_stare(r):
	"""What is sent for the running audio track and why (Components/HdsSunet.stare, only on HDSatelit image): {"text",
	"reason", "volume", ...}, or None on other images and without track. One read per bar step (memo)."""
	def fn():
		try:
			from Components import HdsSunet
		except ImportError:
			return None
		s = HdsSunet.stare(service=r.service())
		return s if isinstance(s, dict) and s.get("text") else None
	return r._memo("sunet_stare", fn)


# ---------------------------------------------------------------- thin layer to HdsPisteLimbi (single place) On the
# HDSatelit image, the choice is made by the Components/HdsPisteLimbi.py module (same path as automatic startup by
# language; remembers the manual choice per channel, permanently). The names are those from its
# API: alegeAudioDeMana(session, index), alegeSubtitrareDeMana(session, tuple, infobar=),
# stareCanal(session), uitaAlegeri(session), reaplicaAcum(session). The audio channel (left / stereo / right) is not in
# the module: selectChannel directly. Where the module is missing (other images, or an older HDSatelit image), the classic
# image path: selectTrack of the service, and for subtitles the bar's enableSubtitle method (on other images) or,
# on the HDSatelit image, AudioSelection.enableSubtitle (called, not copied). All return True / False and do not raise.

_pl_mod = [False]


def _pl():
	"""Components.HdsPisteLimbi module or None; import is attempted only once."""
	if _pl_mod[0] is False:
		try:
			from Components import HdsPisteLimbi as M
			_pl_mod[0] = M
		except Exception:
			_pl_mod[0] = None
	return _pl_mod[0]


def piste_sunet(service):
	"""The sound tracks of the service; for a film of a home server, those the server knows (HdsPisteLimbi.audioTracks)."""
	fn = _pl_fn("audioTracks")
	return fn(service) if fn is not None else service and service.audioTracks()


def _pl_fn(name):
	M = _pl()
	fn = getattr(M, name, None) if M is not None else None
	return fn if callable(fn) else None


def _sesiune(session=None):
	if session is not None:
		return session
	p = _proprietar(None)
	return getattr(p, "session", None)


def piste_alege_audio(service, index, session=None):
	fn = _pl_fn("alegeAudioDeMana")
	session = _sesiune(session)
	if fn is not None and session is not None:
		try:
			return bool(fn(session, int(index)))
		except Exception as e:
			log_once("alegeAudioDeMana", e)
			return False
	try:
		a = piste_sunet(service)
		if a and 0 <= int(index) < int(a.getNumberOfTracks() or 0):
			a.selectTrack(int(index))
			return True
	except Exception as e:
		log_once("selectTrack", e)
	return False


class _UmbraAudio(object):
	"""What AudioSelection.enableSubtitle uses from its screen: only the bar (self.infobar)."""
	__slots__ = ("infobar",)

	def __init__(self, infobar):
		self.infobar = infobar


def _proprietar(prop):
	if prop is not None:
		return prop
	try:
		from Screens.InfoBar import InfoBar
		return InfoBar.instance
	except Exception:
		return None


def piste_alege_subtitrare(prop, t):
	"""t = tuple from getSubtitleList or None (stopped)."""
	prop = _proprietar(prop)
	if prop is None:
		return False
	fn = _pl_fn("alegeSubtitrareDeMana")
	session = getattr(prop, "session", None)
	if fn is not None and session is not None:
		try:
			return bool(fn(session, t, infobar=prop))
		except Exception as e:
			log_once("alegeSubtitrareDeMana", e)
			return False
	try:
		m = getattr(prop, "enableSubtitle", None)
		if callable(m):
			m(t)
			return True
		from Screens.AudioSelection import AudioSelection
		m = AudioSelection.enableSubtitle
		m = getattr(m, "__func__", m)
		m(_UmbraAudio(prop), t)
		return True
	except Exception as e:
		log_once("enableSubtitle", e)
	return False


def piste_subtitrare_pornita(prop):
	"""Tuple of the visible subtitle, or None."""
	prop = _proprietar(prop)
	try:
		if prop is not None and prop.subtitles_enabled:
			return prop.selected_subtitle or None
	except Exception:
		pass
	return None


def piste_canal(service):
	"""0 left, 1 stereo, 2 right, or None when service has no audio channel."""
	try:
		ch = service and service.audioChannel()
		if ch:
			v = int(ch.getCurrentChannel())
			return v if v in (0, 1, 2) else None
	except Exception:
		pass
	return None


def piste_alege_canal(service, n):
	try:
		ch = service and service.audioChannel()
		if ch and n in (0, 1, 2):
			ch.selectChannel(n)
			return True
	except Exception as e:
		log_once("selectChannel", e)
	return False


_MEMO_GOL = {"are": False, "a": None, "s": False, "s_t": None}


def piste_memorat(r):
	"""What HdsPisteLimbi remembers on the running channel (manual selection, permanent):
	are = choice exists; a = index of manually chosen audio track (or None); s = subtitle manually chosen
	(True) or not; s_t = its tuple (None = "No subtitles" remembered). Once per read (Reader)."""
	def fn():
		f = _pl_fn("stareCanal")
		session = _sesiune(None)
		if f is None or session is None:
			return _MEMO_GOL
		st = f(session) or {}
		mem = st.get("memorat") or {}
		ult = st.get("ultima") or {}
		rez = {"are": bool(mem.get("a") or mem.get("s")), "a": None, "s": False, "s_t": None}
		ua = ult.get("audio") or {}
		if mem.get("a") and ua.get("motiv") == "memorat" and ua.get("cheie") == st.get("cheie"):
			rez["a"] = ua.get("index")
		us = ult.get("subtitrare") or {}
		if mem.get("s") and us.get("motiv") in ("memorat", "memorat-oprit") and us.get("cheie") == st.get("cheie"):
			rez["s"] = True
			rez["s_t"] = us.get("tuplu")
		return rez
	return r._memo("piste_memorat", fn) or _MEMO_GOL


def piste_uita():
	""""Return to automatic selection": HdsPisteLimbi forgets the channel's manual selection and applies preferences on the spot."""
	f = _pl_fn("uitaAlegeri")
	g = _pl_fn("reaplicaAcum")
	session = _sesiune(None)
	if f is None or session is None:
		return False
	try:
		f(session)
		if g is not None:
			g(session)
		return True
	except Exception as e:
		log_once("uitaAlegeri", e)
	return False


# ---------------------------------------------------------------- EPG

GENRE_KEYS = dict((n, "genre_%d" % n) for n in range(1, 12))
_EV_FIELDS = ("name", "short", "ext", "begin", "dur", "genre", "rating")
_epg = {"gen": 0, "ref": None, "t": -1000.0, "g": -1, "val": (), "what": None}


def epg_changed(what=None):
	"""Called at evUpdatedEventInfo: list of next events is re-read (once per event, regardless of number of converters)."""
	if what is not None and _epg["what"] is what:
		return
	_epg["what"] = what
	_epg["gen"] += 1


def _call(obj, name, *args):
	fn = getattr(obj, name, None)
	if fn is None:
		return None
	try:
		return fn(*args)
	except Exception:
		return None


def _genre_level1(ev):
	lst = _call(ev, "getGenreDataList")
	if isinstance(lst, (list, tuple)):
		for g in lst:
			try:
				return int(g[0])
			except Exception:
				continue
	g = _call(ev, "getGenreData")
	if g is None:
		return -1
	if isinstance(g, (list, tuple)):
		for x in g:
			v = _call(x, "getLevel1")
			if v is not None:
				return ival({"v": v}, "v")
		return -1
	return ival({"v": _call(g, "getLevel1")}, "v")


def _rating_age(ev):
	p = _call(ev, "getParentalData")
	if p is None:
		return -1
	if isinstance(p, (list, tuple)):
		p = p[0] if p else None
		if isinstance(p, (list, tuple)):
			return ival({"v": p[1] if len(p) > 1 else -1}, "v")
	return ival({"v": _call(p, "getRating")}, "v")


def ev_dict(ev):
	"""An event (eServiceEvent) as a Python dictionary of values, or None when it has no name. Does not raise."""
	if not ev:
		return None
	name = u(_call(ev, "getEventName")).strip()
	if not name:
		return None
	return {
		"id": ival({"v": _call(ev, "getEventId")}, "v", -1),
		"name": name[:200],
		"short": u(_call(ev, "getShortDescription")).strip()[:600],
		"ext": u(_call(ev, "getExtendedDescription")).strip()[:2400],
		"begin": ival({"v": _call(ev, "getBeginTime")}, "v", 0),
		"dur": ival({"v": _call(ev, "getDuration")}, "v", 0),
		"genre": _genre_level1(ev),
		"rating": _rating_age(ev),
	}


def event_data(r, n):
	"""Event n (0 now, 1 next) of the played service, as a Python dictionary of values, or None."""
	def fn():
		i = r.info()
		if i is None:
			return None
		return ev_dict(_call(i, "getEvent", n))
	return r._memo("event%d" % n, fn)


def hhmm(t):
	try:
		import time
		from Tools.HdsFormatOra import textOra
		return u(textOra("%H:%M", time.localtime(int(t))))
	except Exception:
		return u""


def event_times_text(ev):
	"""20:15-21:45 · 90 min."""
	if not ev or ev["begin"] <= 0:
		return u""
	parts = [hhmm(ev["begin"])]
	if ev["dur"] > 0:
		parts[0] += u"-" + hhmm(ev["begin"] + ev["dur"])
		parts.append(u"%d %s" % (ev["dur"] // 60, tr("unit_min")))
	return join(parts)


def genre_text(level1):
	key = GENRE_KEYS.get(level1)
	return tr(key) if key else u""


def rating_text(rating):
	"""Age from DVB descriptor: 1..15 means rating + 3 years (EN 300 468); rest is not shown."""
	if 1 <= rating <= 15:
		return u"%d+" % (rating + 3)
	return u""


def next_events(r):
	"""[(start, title), ...] events after the current one, from image EPG cache; memo 60 s per service."""
	if not r.sref():
		return ()
	cutoff = _now()
	cur = event_data(r, 0)
	if cur and cur["begin"] > 0:
		cutoff = cur["begin"] + max(cur["dur"], 1) - 1
	return tuple((x[1], x[3]) for x in epg_list(r) if x[1] > cutoff)[:6]



def event_line(ev):
	"""Event time row: "10:02-10:15 · 13 min · News · 12+"; genre and age only when they exist."""
	if not ev:
		return u""
	return join([event_times_text(ev), genre_text(ev.get("genre", -1)), rating_text(ev.get("rating", -1))])


# ---------------------------------------------------------------- page 5: channel guide, navigable Right
# list: programs of the currently played service from now on (the first is the current one), from the image's EPG cache,
# requested once (lookupEvent "IBDT" on 24 hours) and re-read on new EPG or after 60 s; when the cursor reaches the
# end, the next chunk is requested, up to EPG_DAYS days and EPG_ROWS rows. Descriptions are requested only for
# the chosen program (lookupEventId). The cursor is tracked by program ID, like on page 3 by key.
# Keys (up / down, OK, INFO, colors, REC, EPG) are linked by Screens/SecondInfoBar.py on the HDSatelit image
# and HdsSkinSetari/taste_afisaj.py (only up / down) on other images; the functions here are image-independent.

EPG_ROWS = 100
EPG_DAYS = 7
EPG_CHUNK = 1440
EPG_TTL = 60.0
EPG_VIS = 8
# rows = (id, start, duration, title); span = minutes requested so far from t (next chunks add to it).
_epg_list = {"ref": None, "g": -1, "t": -1000.0, "rows": (), "span": EPG_CHUNK, "done": False}
_epg_lucru = None
# id = event under cursor; i = last position (for disappearing id); mut = user pressed up / down (only then
# is cursor drawn); top = first row seen; vis = rows seen (skin specifies, EpgRow,<n>,<seen>); drawn
# = active skin draws the list (an EpgRow converter was created): only then do guide keys work.
_epg_sel = {"id": None, "i": 0, "mut": False, "top": 0, "vis": EPG_VIS, "drawn": False}
# guide keys bound to image screen (SecondInfoBar): only then are color key texts written on =
# guide keys bound to image screen; desc = full description of chosen event is on screen.
_epg_keys = {"on": False, "desc": False}
# short row in the band after a recording set from the bar.
_epg_note = {"text": u"", "until": 0.0}
# last event requested with lookupEventId (single place: description is requested only for the chosen row).
_epg_ev = {"key": None, "val": None}
EPG_NOTE_S = 4.0


def _epg_query_ref(sref):
	"""Reference for EPG cache: kernel receives only DVB references (type 1); a stream with SID (type 4097, 5001...) is
	searched with the DVB part of the reference, as EPG imports put it. None when nothing can be requested."""
	f = u(sref).split(u":")
	if len(f) < 10:
		return None
	if f[0] == u"1":
		ref = u":".join(f[:11]) if len(f) > 10 else u":".join(f[:10]) + u":"
	else:
		try:
			if int(f[3], 16) <= 0:
				return None
		except Exception:
			return None
		ref = u"1:" + u":".join(f[1:10]) + u":"
	return ref if not PY2 else ref.encode("utf-8")


def _epg_cache():
	try:
		mod = sys.modules.get("enigma")
		epgc = getattr(mod, "eEPGCache", None)
		return epgc.getInstance() if epgc is not None else None
	except Exception:
		return None


def _epg_read(sref, start, minutes):
	"""[(id, start, duration, title)] from cache for `minutes` minutes from `start` (-1 = now), in time order."""
	ref = _epg_query_ref(sref)
	cache = _epg_cache()
	if ref is None or cache is None:
		return []
	# lookupEvent parses natively with GIL taken. A whole day in a single
	# call would stop the GUI even if the call comes from a separate thread.
	from time import sleep
	rows = []
	seen = set()
	inceput = int(_now()) if start < 0 else int(start)
	for offset in range(0, int(minutes), 60):
		try:
			lst = cache.lookupEvent(["IBDT", (ref, 0, inceput + offset * 60, min(60, int(minutes) - offset))])
		except Exception as e:
			log_once("lookupEvent IBDT", e)
			return []
		if isinstance(lst, (list, tuple)):
			for e in lst[:EPG_ROWS + 20]:
				try:
					eid = int(e[0])
					begin = int(e[1])
					dur = int(e[2])
					title = u(e[3]).strip()
				except Exception:
					continue
				if begin <= 0 or not title or eid in seen:
					continue
				seen.add(eid)
				rows.append((eid, begin, max(dur, 0), title[:120]))
		if len(rows) >= EPG_ROWS:
			break
		# Explicitly yields GIL between at most one hour of native code.
		if offset + 60 < minutes:
			sleep(.001)
	rows.sort(key=lambda x: x[1])
	return rows


def _epg_cere(sref, start, minutes, continua=False):
	"""Single guide read in background; only values reach back to the GUI."""
	global _epg_lucru
	if _epg_lucru is not None:
		return
	from twisted.internet.threads import deferToThread
	semn = (sref, _epg["gen"], start, minutes, continua)
	_epg_lucru = semn
	def gata(rows):
		global _epg_lucru
		_epg_lucru = None
		m = _epg_list
		if m["ref"] == sref and _epg["gen"] == semn[1]:
			if continua:
				have = set(x[0] for x in m["rows"])
				new = tuple(x for x in rows if x[0] not in have and x[1] >= start)[:EPG_ROWS - len(m["rows"])]
				m["span"] += minutes
				m["done"] = not bool(new) or len(m["rows"]) + len(new) >= EPG_ROWS
				if new and m["rows"] and _epg_sel["mut"] and _epg_sel["id"] == m["rows"][-1][0]:
					_epg_sel["id"], _epg_sel["i"] = new[0][0], len(m["rows"])
				m["rows"] += new
			else:
				m["rows"] = tuple(rows[:EPG_ROWS])
				m["span"] = minutes
				m["done"] = False
			m["g"], m["t"] = semn[1], _now()
		# And after zap during reading: page now requests the current service.
		page_refresh(EPG_PAGE)
	def esec(eroare):
		log_once("epg fundal", getattr(eroare, "value", eroare))
		gata(())
	try:
		deferToThread(_epg_read, sref, start, minutes).addCallbacks(gata, esec)
	except Exception:
		_epg_lucru = None
		raise


def _eit_rows(r):
	"""Now and next from service (EIT), when EPG cache has nothing (channels without daily program)."""
	rows = []
	for n in (0, 1):
		ev = event_data(r, n)
		if ev and ev["begin"] > 0:
			rows.append((ev["id"], ev["begin"], ev["dur"], ev["name"][:120]))
	return rows


def epg_list(r):
	"""Events of the played service for the guide, from now on: ((id, start, duration, title), ...). Recordings
	and files have no list (cache has no program for them). Memo on service; does not raise."""
	try:
		if r.info() is None or r.kind() in ("record", "file", ""):
			return ()
		sref = r.sref()
		if not sref:
			return ()
		now = _now()
		m = _epg_list
		if m["ref"] != sref:
			m.update(ref=sref, g=-1, t=-1000.0, rows=(), span=EPG_CHUNK, done=False)
		if not (m["ref"] == sref and m["g"] == _epg["gen"] and 0.0 <= now - m["t"] < EPG_TTL):
			span = m["span"] if m["ref"] == sref else EPG_CHUNK
			_epg_cere(sref, -1, span)
		rows = tuple([x for x in m["rows"] if x[1] + max(x[2], 1) > now])
		if not rows:
			return tuple(_eit_rows(r))
		cur = event_data(r, 0)
		if cur and cur["begin"] > 0 and cur["begin"] < rows[0][1] and cur["begin"] + cur["dur"] > now:
			rows = ((cur["id"], cur["begin"], cur["dur"], cur["name"][:120]),) + rows
		return rows
	except Exception as e:
		log_once("epg_list", e)
		return ()


def epg_more(r):
	"""Cursor reached end of list: next chunk is requested (another EPG_CHUNK minutes), up to EPG_DAYS days
	and EPG_ROWS rows. True if list grew."""
	m = _epg_list
	try:
		sref = r.sref()
		if m["done"] or m["ref"] != sref or not m["rows"] or len(m["rows"]) >= EPG_ROWS:
			return False
		if m["span"] + EPG_CHUNK > EPG_DAYS * 1440:
			m["done"] = True
			return False
		last = m["rows"][-1]
		start = last[1] + max(last[2], 60)
		_epg_cere(sref, start, EPG_CHUNK, True)
		return False
	except Exception as e:
		log_once("epg_more", e)
		return False


def epg_reset():
	"""On show, on zap, and on hide: cursor on current event, undrawn, list at top."""
	_epg_sel["id"] = None
	_epg_sel["i"] = 0
	_epg_sel["mut"] = False
	_epg_sel["top"] = 0


def epg_visible(n):
	"""Skin specifies how many rows are visible in the list (EpgRow,<n>,<seen>); from here it is also known that the list is drawn."""
	try:
		n = int(n)
		if 1 <= n <= ROW_LIMIT:
			_epg_sel["vis"] = n
			_epg_sel["drawn"] = True
	except Exception:
		pass


def epg_keys_on(on=True):
	"""Image screen (SecondInfoBar) binds guide keys: color key texts can be shown."""
	_epg_keys["on"] = bool(on)


def epg_select_id(eid):
	"""Cursor on event with given ID (after a screen opened from the bar), drawn."""
	_epg_sel["id"] = eid
	_epg_sel["mut"] = True


def epg_pos(r):
	"""(rows, cursor position). Unmoved: current event (row 0). Disappeared ID: same position."""
	rows = epg_list(r)
	if not rows:
		return rows, -1
	i = 0
	if _epg_sel["mut"]:
		i = -1
		for k, x in enumerate(rows):
			if x[0] == _epg_sel["id"]:
				i = k
				break
		if i < 0:
			i = max(0, min(_epg_sel["i"], len(rows) - 1))
		_epg_sel["id"] = rows[i][0]
	_epg_sel["i"] = i
	return rows, i


def epg_move(r, d):
	"""Up (-1) / down (+1). First press: down moves to next event, up shows cursor on current one. Up on
	first row stays there (list is in time, not circle); down on last requests next chunk. True if changed."""
	rows, i = epg_pos(r)
	if i < 0:
		return False
	mut = _epg_sel["mut"]
	j = i + d if (mut or d > 0) else i
	if j >= len(rows) and epg_more(r):
		rows = epg_list(r)
	j = max(0, min(j, len(rows) - 1))
	changed = (not mut) or j != i
	_epg_sel["mut"] = True
	_epg_sel["i"] = j
	_epg_sel["id"] = rows[j][0]
	page_touch()
	return changed


def epg_moved():
	"""User moved the cursor (the background of the selected row is drawn)."""
	return bool(_epg_sel["mut"])


def epg_desc_set(on):
	"""Image screen opened (or closed) the full description of the chosen event over the guide."""
	_epg_keys["desc"] = bool(on)


def epg_help_text(r):
	"""Guide help row, after what arrows and OK do now: in description (up / down scrolls, OK = event menu),
	with cursor moved (OK = description) or unmoved (OK closes bar). Empty where keys don't work."""
	if not epg_keys_work(r):
		return u""
	if _epg_keys.get("desc"):
		return tr("epg_help_desc")
	if epg_moved() or optiune_usage("hds_bara_epg_ok_descriere", False):
		return tr("epg_help_moved")
	return tr("epg_help") + u" · INFO"


def ca_help_text(r):
	"""On access page, only when CAID list scrolls with up / down (bound image keys)."""
	if not _epg_keys["on"] or len(ca_entries(r)) <= _ca_view["vis"]:
		return u""
	return tr("ca_help")


def epg_top(r):
	"""First row seen: list scrolls to keep cursor visible."""
	rows, i = epg_pos(r)
	v = _epg_sel["vis"]
	top = _epg_sel["top"]
	if i >= 0:
		if i < top:
			top = i
		elif i >= top + v:
			top = i - v + 1
	n = len(rows)
	top = max(0, min(top, n - v)) if n > v else 0
	_epg_sel["top"] = top
	return top


def epg_row(r, n):
	"""Visible row n (1..) of the list, or None."""
	rows = epg_list(r)
	k = epg_top(r) + n - 1
	return rows[k] if 0 <= k < len(rows) else None


def epg_on_row(r, n):
	"""Drawn cursor is on visible row n."""
	if not _epg_sel["mut"]:
		return False
	rows, i = epg_pos(r)
	return i >= 0 and i == epg_top(r) + n - 1


def epg_more_text(r):
	""""1-8 / 42" when list has more rows than visible; otherwise nothing."""
	rows = epg_list(r)
	v = _epg_sel["vis"]
	if len(rows) <= v:
		return u""
	top = epg_top(r)
	return u"%d-%d / %d" % (top + 1, min(len(rows), top + v), len(rows))


def epg_chosen(r):
	"""Chosen row: the one under cursor, or current event while cursor hasn't moved; None without list."""
	rows, i = epg_pos(r)
	return rows[i] if i >= 0 else None


def epg_lookup_id(sref, eid):
	"""Event `eid` from EPG cache, as dictionary (ev_dict), or None. Single place remembered."""
	key = (norm_ref(sref), eid)
	if _epg_ev["key"] == key:
		return _epg_ev["val"]
	val = None
	try:
		ref = _epg_query_ref(sref)
		cache = _epg_cache()
		mod = sys.modules.get("enigma")
		esr = getattr(mod, "eServiceReference", None)
		if ref is not None and cache is not None and esr is not None and eid is not None and int(eid) >= 0:
			val = ev_dict(cache.lookupEventId(esr(ref), int(eid)))
	except Exception as e:
		log_once("lookupEventId", e)
		val = None
	_epg_ev["key"] = key
	_epg_ev["val"] = val
	return val


def epg_event(r):
	"""Chosen event, with descriptions: ev_dict dictionary. For recordings, the recording's event."""
	def fn():
		row = epg_chosen(r)
		now = event_data(r, 0)
		if row is None:
			return now
		if now and (row[0] == now["id"] or row[1] == now["begin"]):
			return now
		nxt = event_data(r, 1)
		if nxt and (row[0] == nxt["id"] or row[1] == nxt["begin"]):
			return nxt
		ev = epg_lookup_id(r.sref(), row[0])
		if ev:
			return ev
		return {"id": row[0], "name": row[3], "short": u"", "ext": u"", "begin": row[1], "dur": row[2],
			"genre": -1, "rating": -1}
	return r._memo("epg_event", fn)


def epg_short_line(ev):
	"""Short event text on a single line: EIT rows without the one repeating the title (or its start), joined
	with " · "; empty when nothing remains besides the title."""
	return SEP.join(_epg_short_parts(ev))


def _epg_short_parts(ev):
	"""Rows of short EIT text, without the one repeating the title (or its start) and without duplicates."""
	if not ev:
		return []
	name = u" ".join(u(ev.get("name")).split())
	parts = []
	for line in u(ev.get("short")).replace(u"\r", u"\n").split(u"\n"):
		line = u" ".join(line.split())
		if name and line.startswith(name):
			line = line[len(name):].lstrip(u" -:,.\u00b7\u2013")
		if line and line not in parts:
			parts.append(line)
	return parts


# Short text too long for its row (0.7.5, EPI; dorinelu, forum 795 #2516): some channels put the entire movie in the short
# field and leave the long description empty. The short guide row in the info panel (EpgSelShort) is a single line and scrolls
# the text, while the large area (EpgSelLong) remained empty. The short row size is the one from the HDSatelit skin (HdsRegular
# 33, 852 px; text size applies to text_width); in the compact skin (font 28), a text that would fit at 28 but not at 33
# also goes to the large area, where it is fully visible. Without a width table, characters are counted.
EPG_RAND_SCURT = ("HdsRegular", 33, 852)
EPG_RAND_SCURT_SEMNE = 56


def epg_short_fits(text):
	"""True when `text` fits on the short guide row (same margin as fit)."""
	font, size, width = EPG_RAND_SCURT
	try:
		w = text_width(text, font, size)
	except Exception as e:
		log_once("epg_short_fits", e)
		w = None
	if w is None:
		return len(u(text)) <= EPG_RAND_SCURT_SEMNE
	return w <= width - max(4, width // 50)


def epg_descrieri(ev):
	"""(short row, large area) of the program, for the info panel guide and /guide web page: a single decision. Short row:
	short text on one line (epg_short_line), empty when repeating the title. Large area: long description, empty when missing
	or repeating the short text or title. When the large area is empty and the short text does not fit on its row, the large
	area receives the short text, with its lines from EIT, and the short row remains empty."""
	if not ev:
		return u"", u""
	parts = [] if ev.get("short") == ev.get("name") else _epg_short_parts(ev)
	scurt = SEP.join(parts)
	ext = ev.get("ext") or u""
	lung = u"" if ext in (ev.get("short"), ev.get("name")) else ext
	if scurt and not lung and not epg_short_fits(scurt):
		return u"", u"\n".join(parts)
	return scurt, lung


def _local(t):
	try:
		import time
		return time.localtime(int(t))
	except Exception:
		return None


def epg_day_offset(t):
	"""Days from today to day t (0 today, 1 tomorrow...), according to the receiver clock."""
	a = _local(_now())
	b = _local(t)
	if a is None or b is None:
		return 0
	try:
		import datetime
		return (datetime.date(b.tm_year, b.tm_mon, b.tm_mday) - datetime.date(a.tm_year, a.tm_mon, a.tm_mday)).days
	except Exception:
		return 0


def epg_when_text(r):
	"""Selected program label: "Now", "Next", "Today 21:45", "Tomorrow 06:30", "Mon 06:30"; "Recording" for
	recordings."""
	if r.kind() in ("record", "file"):
		return tr("epg_recording") if event_data(r, 0) else u""
	ev = epg_event(r)
	if not ev or ev["begin"] <= 0:
		return tr("now") if ev else u""
	now = _now()
	if ev["begin"] <= now < ev["begin"] + max(ev["dur"], 1):
		return tr("now")
	rows = epg_list(r)
	future = [x for x in rows if x[1] > now]
	if future and (future[0][0] == ev["id"] or future[0][1] == ev["begin"]):
		return tr("next")
	d = epg_day_offset(ev["begin"])
	if d == 0:
		day = tr("epg_today")
	elif d == 1:
		day = tr("epg_tomorrow")
	else:
		lt = _local(ev["begin"])
		day = tr("day_long_%d" % lt.tm_wday) if lt is not None else u""
	return join([day, hhmm(ev["begin"])], u" ")


def epg_row_text(r, n):
	""""10:15 Shift"; on a day other than today with the day in front: "Mo 06:30 Morning News"."""
	row = epg_row(r, n)
	if row is None:
		return u""
	eid, begin, dur, title = row
	t = hhmm(begin)
	if epg_day_offset(begin) != 0:
		lt = _local(begin)
		if lt is not None:
			t = u"%s %s" % (tr("day_short_%d" % lt.tm_wday), t)
	return u"%s  %s" % (t, epg_tr("titlu", title))


# ---------------------------------------------------------------- automatic guide translation On the
# HDSatelit image, with "Translate EPG" on, titles and descriptions from the guide pass through
# Components/HdsTraducereEpg.py: translation from memory or the original on the spot; when the translation arrives, the guide page
# is re-read (page_refresh). On other images the module is missing and the text remains unchanged.

class _AscultaGhidul(object):
	def hdsTraducereEpg(self):
		try:
			page_refresh(EPG_PAGE)
		except Exception as e:
			log_once("epg traducere", e)


_epg_tr = {"incarcat": False, "mod": None, "cine": _AscultaGhidul()}


def epg_tr(fel, text):
	"""Text of a program (type: title, short, long) translated by the automatic guide translation, or unchanged."""
	if not text:
		return text
	if not _epg_tr["incarcat"]:
		_epg_tr["incarcat"] = True
		try:
			from Components import HdsTraducereEpg
			_epg_tr["mod"] = HdsTraducereEpg
		except Exception:
			_epg_tr["mod"] = None
	m = _epg_tr["mod"]
	if m is None:
		return text
	try:
		# the second hidden bar (its pages are calculated then too) does not request new translations: upon showing, pages are
		# re-read (page_set) and then request what is missing.
		return m.text(fel, text, _epg_tr["cine"], False, bool(_pages.get("shown")))
	except Exception as e:
		log_once("epg_tr", e)
		return text


def epg_row_now(r, n):
	"""The row seen n is the current program."""
	row = epg_row(r, n)
	if row is None:
		return False
	now = _now()
	return row[1] <= now < row[1] + max(row[2], 1)


def _timer_list():
	try:
		mod = sys.modules.get("NavigationInstance")
		inst = getattr(mod, "instance", None) if mod is not None else None
		rt = getattr(inst, "RecordTimer", None)
		lst = getattr(rt, "timer_list", None)
		return list(lst) if lst else []
	except Exception:
		return []


def timer_ref(t):
	"""Reference of a timer, as normalized text."""
	try:
		sr = getattr(t, "service_ref", None)
		ref = getattr(sr, "ref", sr)
		fn = getattr(ref, "toString", None)
		return norm_ref(fn() if fn is not None else ref)
	except Exception:
		return u""


# a zap timer has no duration: it belongs to the program starting at most that many seconds from it.
TIMER_ZAP_S = 900


def epg_timer_for(sref, eid, begin, dur, timers=None):
	"""Timer set on a program, or None: same service and same id; without id, a recording whose interval
	covers the middle of the program or a zap that starts near its beginning (TIMER_ZAP_S).
	`timers` = list already read (once per draw)."""
	me = norm_ref(sref)
	if not me:
		return None
	mid = int(begin) + max(int(dur), 0) // 2
	for t in (timers if timers is not None else _timer_list()):
		try:
			if timer_ref(t) != me:
				continue
			if getattr(t, "repeated", 0):
				continue
			teit = getattr(t, "eit", None)
			if teit is not None and eid is not None and int(eid) >= 0:
				# both have id: only the same id belongs to the program (times would also catch short neighbors).
				if int(teit) == int(eid):
					return t
				continue
			if getattr(t, "justplay", False):
				if abs(int(t.begin) - int(begin)) <= TIMER_ZAP_S:
					return t
			elif int(t.begin) <= mid <= int(t.end):
				return t
		except Exception:
			continue
	return None


def epg_row_timer(r, n):
	""""recording", "zap" (zap only) or "" for the row seen n. The timer list is read once
	per draw (memo on event)."""
	row = epg_row(r, n)
	if row is None:
		return u""
	timers = r._memo("epg_timers", _timer_list) or []
	if not timers:
		return u""
	t = epg_timer_for(r.sref(), row[0], row[1], row[2], timers)
	if t is None:
		return u""
	return u"comutare" if getattr(t, "justplay", False) else u"inregistrare"


def epg_live(r):
	"""Live service with program (not recording, not file): timer and recording make sense."""
	return r.info() is not None and r.kind() not in ("record", "file", "") and bool(epg_list(r))


def epg_keys_work(r):
	"""Guide keys work: linked to the image screen, list drawn by skin, guide page on screen."""
	return _epg_keys["on"] and _epg_sel["drawn"] and _pages["active"] == EPG_PAGE and _pages["shown"]


def epg_key_text(r, color):
	"""Colored key text on the guide, only where the key actually works and as long as the short row in the band is not visible."""
	if not epg_keys_work(r) or epg_note() or not epg_live(r):
		return u""
	if color in ("red", "green"):
		# on a program with a timer, both red and green remove it (with prompt), so both write "Cancel".
		ev = epg_event(r)
		if ev and epg_timer_for(r.sref(), ev["id"], ev["begin"], ev["dur"]) is not None:
			return tr("epg_key_untimer")
		return tr("epg_key_rec") if color == "red" else tr("epg_key_timer")
	if color == "yellow":
		return tr("epg_key_guide")
	if color == "blue":
		return tr("epg_key_all")
	return u""


def epg_note_set(text, secs=EPG_NOTE_S):
	"""Short row in the band ("Recording set: ..."), a few seconds."""
	_epg_note["text"] = u(text)[:120]
	_epg_note["until"] = _now() + float(secs)


def epg_note():
	"""Short row in the band, as long as it is valid; otherwise nothing."""
	if _epg_note["text"] and _now() < _epg_note["until"]:
		return _epg_note["text"]
	_epg_note["text"] = u""
	return u""


# ---------------------------------------------------------------- tuner and antenna settings (read-only)

def cvalue(obj, *names):
	"""Value of a config setting (obj.a.b.value) or None, without exception."""
	try:
		for n in names:
			if isinstance(n, int) or (isinstance(n, str) and n.isdigit()):
				obj = obj[int(n)]
			else:
				obj = getattr(obj, n)
		return obj.value
	except Exception:
		return None


def csub(obj, *names):
	"""Config object at the end of the path, or None."""
	try:
		for n in names:
			if isinstance(n, int):
				obj = obj[n]
			else:
				obj = getattr(obj, n)
		return obj
	except Exception:
		return None


def nim_config(n, kind="s"):
	"""config.Nims[n] by reception type: some images have subsections (dvbs, dvbc, dvbt), others are flat."""
	try:
		mod = sys.modules.get("Components.config")
		nim = mod.config.Nims[int(n)]
	except Exception:
		return None
	sub = {"s": "dvbs", "c": "dvbc", "t": "dvbt"}.get(kind)
	if sub:
		try:
			x = getattr(nim, sub)
			if x is not None:
				return x
		except Exception:
			pass
	return nim


def nim_slot(n):
	try:
		mod = sys.modules.get("Components.NimManager")
		nm = getattr(mod, "nimmanager", None)
		return nm.nim_slots[int(n)]
	except Exception:
		return None


def fe_number(r):
	"""Number of the tuner that is playing (0 = A), or -1. No reading from the board (frontendNumber does not do ioctl). For a service
	played from a stream: the tuner holding the carrier, from receptie.json, or -1 (enigma2 would give 0, i.e., "A")."""
	def fn():
		fe = fe_releu(r.sref())
		if fe is None and ref_din_flux(r.sref()):
			n = ival(rj_dict(r.rj() or {}, "purtator"), "tuner")
			return n if 0 <= n <= 25 else -1
		if fe is None:
			s = r.service()
			fe = s and s.frontendInfo()
		if not fe:
			return -1
		c = _fe_const("frontendNumber")
		if c is not None:
			try:
				v = int(fe.getFrontendInfo(c))
				if 0 <= v <= 25:
					return v
			except Exception:
				pass
		return -1
	v = r._memo("fenum", fn)
	return -1 if v is None else v


def tuner_full(n, kind):
	"""A · DVB-S2 NIM · DVB-S2X."""
	if n < 0:
		return u""
	slot = nim_slot(n)
	desc = u(getattr(slot, "description", u"")) if slot is not None else u""
	typ = u""
	if slot is not None:
		for attr in ("getType", "getFriendlyType"):
			fn = getattr(slot, attr, None)
			if fn is not None:
				try:
					typ = u(fn())
				except Exception:
					typ = u""
				if typ:
					break
	# "DVB-S2 NIM · DVB-S2": the type already read in the description is not written again.
	if typ == desc or (typ and typ.upper() in desc.upper()):
		typ = u""
	# the type chosen on a combined tuner can be different from the current reception (DVB-C on a tuner playing DVB-T2): then it is not written.
	prefix = {"s": u"DVB-S", "c": u"DVB-C", "t": u"DVB-T", "a": u"ATSC"}.get(kind)
	if typ and prefix and not typ.upper().startswith(prefix):
		typ = u""
	return join([u"%c" % (65 + n), desc[:24], typ[:12]])


def config_mode_text(n, kind):
	nim = nim_config(n, kind)
	mode = u(cvalue(nim, "configMode"))
	if mode == u"simple":
		return tr("nim_simple")
	if mode == u"advanced":
		return tr("nim_advanced")
	if mode in (u"equal", u"loopthrough", u"satposdepends"):
		other = u(cvalue(nim, "connectedTo"))
		letter = (u"%c" % (65 + int(other))) if other.isdigit() and int(other) < 26 else u"?"
		return tr("nim_equal" if mode == u"equal" else "nim_linked").replace(u"{0}", letter)
	if mode == u"enabled":
		return tr("on")
	return u""


def _port_letter(nim, orbpos):
	for letter in ("A", "B", "C", "D"):
		sat = csub(nim, "diseqc" + letter)
		try:
			if sat is not None and int(getattr(sat, "orbital_position")) == int(orbpos):
				return letter
		except Exception:
			continue
	return u""


def _adv_sat_lnb(nim, orbpos):
	"""(LNB number, LNB section) in advanced mode, or (0, None). HDSatelit:
	same rule as SecConfigure.updateAdvanced (NimManager.py:267-283): a satellite from the
	list takes its specific LNB or, when it doesn't have one (lnb 0), the "all satellites" LNB (sat[3601..3604] -> LNB 33..36,
	the motor). Without this, after switching the motor tuner from simple to advanced mode (LNB Configuration or Tuner Settings),
	the bar no longer saw the motor, LNB, and DiSEqC. Specific allocation takes precedence, as in
	Components/HdsLnb.lnbPentruSatelit; the rule is written here, without importing from there, because the bar reads it often."""
	try:
		sats = nim.advanced.sat
		num = int(sats[int(orbpos)].lnb.value)
	except Exception:
		# the satellite is not in the tuner list: even "all satellites" do not take it (updateAdvanced 272-276).
		return 0, None
	if num <= 0:
		for x in (3601, 3602, 3603, 3604):
			try:
				num = int(sats[x].lnb.value)
			except Exception:
				num = 0
			if num > 0:
				break
	if num <= 0:
		return 0, None
	try:
		return num, nim.advanced.lnb[num]
	except Exception:
		return num, None


def _adv_usals(nim, orbpos, num):
	"""the kernel moves the motor via USALS (NimManager.py:477-480): at LNB 34-36 always, otherwise according to the
	satellite's `usals`; at LNB 33 ("all satellites") according to that of sat[3601]."""
	if num >= 34:
		return True
	return bool(cvalue(nim, "advanced", "sat", (3601 + num - 33) if num > 32 else int(orbpos), "usals"))


CSW_PORT = {"AA": u"A", "AB": u"B", "BA": u"C", "BB": u"D"}


def diseqc_text(n, orbpos):
	"""1.0 · port B / toneburst B / 1.1 · port A · input 3 / 1.2 / none."""
	nim = nim_config(n, "s")
	mode = u(cvalue(nim, "configMode"))
	if mode == u"simple":
		dm = u(cvalue(nim, "diseqcMode"))
		port = _port_letter(nim, orbpos) if orbpos >= 0 else u""
		if dm == u"single":
			if cvalue(nim, "simpleSingleSendDiSEqC"):
				return join([u"1.0", (tr("port") + u" A")])
			return tr("none")
		if dm == u"toneburst_a_b":
			return join([u"toneburst", port])
		if dm in (u"diseqc_a_b", u"diseqc_a_b_c_d"):
			return join([u"1.0", (tr("port") + u" " + port) if port else u""])
		if dm in (u"positioner", u"positioner_select"):
			return u"1.2"
		return u""
	if mode == u"advanced" and orbpos >= 0:
		num, lnb = _adv_sat_lnb(nim, orbpos)
		if lnb is None:
			return u""
		dm = u(cvalue(lnb, "diseqcMode"))
		parts = []
		if dm in (u"none", u""):
			parts.append(tr("none"))
		else:
			parts.append(dm.replace(u"_", u"."))
			port = CSW_PORT.get(str(cvalue(lnb, "commitedDiseqcCommand")))
			if port and dm != u"1_2":
				parts.append(tr("port") + u" " + port)
			ucsw = u(cvalue(lnb, "uncommittedDiseqcCommand"))
			if dm in (u"1_1", u"1_2") and ucsw.isdigit() and int(ucsw) > 0:
				parts.append(tr("input") + u" " + ucsw)
		tb = u(cvalue(lnb, "toneburst"))
		if tb in (u"A", u"B"):
			parts.append(u"toneburst " + tb)
		return join(parts)
	return u""


# (lofl, lofh, threshold) in MHz for LNBs with fixed values in images.
LNB_UNIVERSAL = (9750, 10600, 11700)
LNB_CIRCULAR = (10750, 10750, 10750)
LNB_C_BAND = (5150, 5150, 5150)


def lnb_params(n, orbpos):
	"""(type, (lofl, lofh, threshold) or None) from tuner settings; type = universal, circular, c_band, user, unicable, ka_sat or ''."""
	nim = nim_config(n, "s")
	mode = u(cvalue(nim, "configMode"))
	if mode == u"simple":
		dm = u(cvalue(nim, "diseqcMode"))
		if dm == u"single" and orbpos in (360, 560) and cvalue(nim, "simpleDiSEqCSetCircularLNB"):
			return "circular", LNB_CIRCULAR
		if dm:
			return "universal", LNB_UNIVERSAL
		return "", None
	if mode == u"advanced" and orbpos >= 0:
		num, lnb = _adv_sat_lnb(nim, orbpos)
		if lnb is None:
			return "", None
		lof = u(cvalue(lnb, "lof"))
		if lof == u"universal_lnb":
			return "universal", LNB_UNIVERSAL
		if lof == u"circular_lnb":
			return "circular", LNB_CIRCULAR
		if lof == u"c_band":
			return "c_band", LNB_C_BAND
		if lof == u"user_defined":
			vals = (ival({"v": cvalue(lnb, "lofl")}, "v"), ival({"v": cvalue(lnb, "lofh")}, "v"), ival({"v": cvalue(lnb, "threshold")}, "v"))
			if min(vals) > 0:
				return "user", vals
			return "user", None
		if lof.startswith(u"unicable") or lof == u"jess":
			return "unicable", None
		if lof == u"ka_sat":
			return "ka_sat", None
	return "", None


def lnb_text(n, orbpos):
	kind, vals = lnb_params(n, orbpos)
	if kind == "universal":
		return join([tr("lnb_universal"), u"9750/10600/11700"])
	if kind == "circular":
		return join([tr("lnb_circular"), u"10750"])
	if kind == "c_band":
		return join([tr("lnb_c_band"), u"5150"])
	if kind == "user":
		if vals is None:
			return u"LOF"
		return u"LOF %d/%d/%d" % vals
	if kind == "unicable":
		return u"Unicable / JESS"
	if kind == "ka_sat":
		return u"Ka-Sat"
	return u""


def lnb_band_text(n, tp):
	"""low · 1.744 MHz (band and intermediate frequency calculated from LNB settings; only for known LNB)."""
	pos = ival(tp, "orbital_position")
	mhz = to_mhz(tp.get("frequency") if isinstance(tp, dict) else None)
	if mhz is None or pos < 0:
		return u""
	kind, vals = lnb_params(n, pos)
	if vals is None:
		return u""
	lofl, lofh, thr = vals
	if lofl == lofh:
		fi = abs(mhz - lofl)
		band = u""
	else:
		high = mhz >= thr
		fi = abs(mhz - (lofh if high else lofl))
		band = tr("band_high") if high else tr("band_low")
	if not 250.0 <= fi <= 2500.0:
		return u""
	return join([band, fmt_mhz(fi, True) + u" MHz"])


def _speed(val):
	"""ConfigFloat [2, 3] -> 2,3."""
	try:
		if isinstance(val, (list, tuple)) and len(val) >= 2:
			return float(val[0]) + float(val[1]) / 10.0
		return float(val)
	except Exception:
		return 0.0


def rotor_mode_text(n, orbpos):
	"""USALS · 2.3°/s / manual · 2.3°/s (only when the tuner has a motor)."""
	nim = nim_config(n, "s")
	mode = u(cvalue(nim, "configMode"))
	section = None
	name = u""
	if mode == u"simple" and u(cvalue(nim, "diseqcMode")) in (u"positioner", u"positioner_select"):
		section = nim
		pm = u(cvalue(nim, "positionerMode"))
		name = u"USALS" if pm == u"usals" else (tr("manual") if pm == u"manual" else u"")
	elif mode == u"advanced" and orbpos >= 0:
		num, lnb = _adv_sat_lnb(nim, orbpos)
		if lnb is not None and u(cvalue(lnb, "diseqcMode")) == u"1_2":
			section = lnb
			name = u"USALS" if _adv_usals(nim, orbpos, num) else u"DiSEqC 1.2"
	if section is None:
		return u""
	sp = _speed(cvalue(section, "turningspeedH"))
	return join([name, (fmt_dec(sp, 1) + DEG + u"/s") if sp > 0 else u""])


def has_rotor(n, orbpos):
	return bool(rotor_mode_text(n, orbpos))


def usals_angle_text(n, orbpos):
	""""USALS 12.3°E": the angle to which the motor rotates for the `orbpos` satellite, from the coordinates in Tuner Settings
	(same calculation as the kernel, Components/DishMath.py). Only on the HDSatelit image and only for USALS; otherwise empty."""
	try:
		if n < 0 or orbpos < 0 or not rotor_mode_text(n, orbpos).startswith(u"USALS"):
			return u""
		from Components import DishMath, HdsMotorTuner
		c = HdsMotorTuner.coordonateUsalsNumere(n)
		if not c:
			return u""
		a = DishMath.motorAngle(DishMath.orbitalToDegrees(orbpos), c[0], c[1])
		# bar language letters, as positions (Components/HdsGrade.py)
		try:
			try:
				from Components.HdsGrade import pozitie
			except ImportError:  # on PC, in tests, Components is actually the module folder.
				from HdsGrade import pozitie
			text = u(pozitie(a, 1, lang_code()))
		except Exception:
			text = u""
		return u"USALS %s" % (text or (fmt_dec(abs(a), 1) + DEG + (u"E" if a >= 0 else u"W")))
	except Exception:
		return u""


def rotor_position():
	"""(position from config.misc.lastrotorposition, motor is moving) or (-1, False)."""
	pos = -1
	try:
		mod = sys.modules.get("Components.config")
		pos = int(mod.config.misc.lastrotorposition.value)
	except Exception:
		pos = -1
	moving = False
	try:
		mod = sys.modules.get("enigma")
		moving = bool(mod.eDVBSatelliteEquipmentControl.getInstance().isRotorMoving())
	except Exception:
		moving = False
	return pos, moving


def antenna_5v_text(n):
	nim = nim_config(n, "t")
	v = cvalue(nim, "terrestrial_5V")
	if v is None:
		return u""
	return tr("on") if v else tr("off")


# ---------------------------------------------------------------- honest signal (SNR)

# boards where the image extracts dB from a formula on the board name, unrelated to the real measurement.
FAKE_DB_NIMS = (u"DVB-S2 NIM",)
SNR_RANGE = {"s": 25.0, "c": 50.0, "t": 45.0, "a": 45.0}
_snr_memo = {"t": -1000.0, "ref": None, "val": None}


def frontend_snr(service, sref):
	"""{'db': hundredths of dB or -1, 'raw': 0..65535 or -1, 'number': tuner}, memo 0.5 s."""
	now = _now()
	if _snr_memo["ref"] == sref and 0.0 <= now - _snr_memo["t"] < 0.5:
		return _snr_memo["val"]
	val = None
	try:
		# a service played from a stream does not have its own tuner (PVR channel zeros are not a measurement).
		fe = fe_pentru(service, sref)
		if fe:
			val = {"db": -1, "raw": -1, "number": -1}
			for key, cname in (("db", "signalQualitydB"), ("raw", "snrValue"), ("number", "frontendNumber")):
				c = _fe_const(cname)
				if c is None:
					continue
				try:
					val[key] = int(fe.getFrontendInfo(c))
				except Exception:
					pass
	except Exception as e:
		log_once("frontend snr", e)
		val = None
	_snr_memo["t"] = now
	_snr_memo["ref"] = sref
	_snr_memo["val"] = val
	return val


def snr_db_honest(snr, kind):
	"""dB only if the board is not in the list of those with a false formula and the value is plausible for the reception type; otherwise None."""
	if not snr:
		return None
	db = snr.get("db", -1)
	if db <= 0 or db == 0x12345678:
		return None
	n = snr.get("number", -1)
	slot = nim_slot(n) if n >= 0 else None
	desc = u(getattr(slot, "description", u"")).strip() if slot is not None else u""
	if not desc or desc in FAKE_DB_NIMS:
		return None
	top = SNR_RANGE.get(kind)
	value = db / 100.0
	if top is None or not 0.0 < value <= top:
		return None
	return value


def snr_raw_pct(snr):
	"""Driver raw SNR in percent; None when the board gives nothing (0 = no reading)."""
	try:
		raw = int(snr.get("raw", -1))
	except Exception:
		return None
	if raw <= 0:
		return None
	return percent16(raw)


TUNER_STATES = {"LOCKED": "st_locked", "TUNING": "st_tuning", "FAILED": "st_failed", "LOSTLOCK": "st_lost", "IDLE": "st_idle"}
_state_memo = {"t": -1000.0, "ref": None, "val": u""}


def tuner_state(service, sref):
	now = _now()
	if _state_memo["ref"] == sref and 0.0 <= now - _state_memo["t"] < 0.9:
		return _state_memo["val"]
	val = u""
	_state_memo["reincercare"] = 0
	try:
		fe = fe_releu(sref)
		if fe is None and ref_din_flux(sref):
			# stream: state of the tuner holding the carrier, according to the lock read by the controller; unknown = empty.
			lock = ival(semnal_purtator(sref) or {}, "lock")
			val = u"LOCKED" if lock == 1 else (u"LOSTLOCK" if lock == 0 else u"")
		else:
			fe = fe or (service and service.frontendInfo())
			# getFrontendStatus has the state; getAll(False) additionally created the transponder and tuner dictionary.
			citeste = getattr(fe, "getFrontendStatus", None) if fe else None
			d = citeste() if citeste is not None else None
			if not isinstance(d, dict) and fe:
				d = fe.getAll(False)
			if isinstance(d, dict):
				val = u(d.get("tuner_state")).upper()
				_state_memo["reincercare"] = max(0, ival(d, "hds_reincercare_s", 0))
	except Exception as e:
		log_once("tuner_state", e)
		val = u""
	_state_memo["t"] = now
	_state_memo["ref"] = sref
	_state_memo["val"] = val
	return val


def tuner_reincercare(service, sref):
	tuner_state(service, sref)
	return _state_memo.get("reincercare", 0)


# ---------------------------------------------------------------- receiver (files read rarely, memo on module)

PROC_STAT = "/proc/stat"
PROC_MEMINFO = "/proc/meminfo"
PROC_UPTIME = "/proc/uptime"
PROC_CPUINFO = "/proc/cpuinfo"
ENIGMA_INFO = "/usr/lib/enigma.info"
IMAGE_VERSION = "/etc/image-version"
CHIPSET_FILE = "/proc/stb/info/chipset"
TEMP_FILES = (
	("/proc/stb/fp/temp_sensor_avs", 1), ("/proc/stb/power/avs", 1), ("/proc/stb/fp/temp_sensor", 1),
	("/proc/stb/sensors/temp0/value", 1), ("/proc/stb/sensors/temp/value", 1),
	("/sys/devices/virtual/thermal/thermal_zone0/temp", 1000), ("/proc/hisi/msp/pm_cpu", 0),
)


def _procFundal(functie, *argumente):
	# driver files (/proc/msp, /proc/hisi), read from the main thread: via background thread
	# (Components/HdsProcFundal.py); without module (PC tests), directly.
	try:
		from Components import HdsProcFundal
	except Exception:
		return functie(*argumente)
	if argumente and HdsProcFundal.eDriver(argumente[0]):
		return HdsProcFundal.citesteMemorat(functie, *argumente)
	if _citiriPeriodice() and argumente and argumente[0] in (PROC_STAT, PROC_UPTIME, PROC_MEMINFO, NET_FIB, NET_ROUTE):
		return HdsProcFundal.citestePeriodic(functie, *argumente)
	return HdsProcFundal.citeste(functie, *argumente)


def _citiriPeriodice():
	modul = sys.modules.get('Components.HdsDateFundal')
	return bool(modul is not None and getattr(modul, 'interfataPornita', False))


def read_small_direct(path, limit=16384):
	"""Content of a small file as text, or None if missing."""
	try:
		f = open(path, "rb")
		try:
			return f.read(limit).decode("utf-8", "replace")
		finally:
			f.close()
	except Exception:
		return None


def read_small(path, limit=16384):
	"""Like read_small_direct; driver files (/proc/msp, /proc/hisi) are read on the background thread."""
	return _procFundal(read_small_direct, path, limit)


def _kv_file(text):
	d = {}
	for line in (text or u"").splitlines():
		if u"=" not in line or line.lstrip().startswith(u"#"):
			continue
		k, v = line.split(u"=", 1)
		d[k.strip().lower()] = v.strip().strip(u"'\"")
	return d


# model rules for which the image is built (same as in Components/HdsPazaModel.py)
HDSATELIT_MODEL = "/etc/hdsatelit-model"


def _model_din_reguli():
	"""(brand, model) from the first "model=" of the model rules: "Amiko Viper 4K V20" -> (u"Amiko", u"Viper 4K
	V20"); only letters, digits, spaces and . _ - + ( ), at most 60 characters; (u"", u"") without file or key."""
	for line in (read_small(HDSATELIT_MODEL) or u"").splitlines():
		line = line.strip()
		if line.startswith(u"#") or u"=" not in line:
			continue
		k, v = line.split(u"=", 1)
		if k.strip() == u"model":
			v = u"".join(ch for ch in v.strip() if ch.isalnum() or ch in u" ._-+()").strip()[:60]
			marca, _sep, rest = v.partition(u" ")
			return (marca, rest.strip()) if rest.strip() else (u"", v)
	return u"", u""


_box = {"val": None}


def box_info():
	"""Brand, model, image, chip and cores, read only once."""
	if _box["val"] is not None:
		return _box["val"]
	if _citiriPeriodice():
		from Components import HdsProcFundal
		v = HdsProcFundal.citestePeriodic(_box_infoCitit, 'date-model')
		return v or dict(brand=u'', model=u'', distro=u'', version=u'', build=u'', soc=u'', cores=0, ver_text=u'')
	return _box_infoCitit()


def _box_infoCitit(_cheie=None):
	if _box['val'] is not None:
		return _box['val']
	info = {"brand": u"", "model": u"", "distro": u"", "version": u"", "build": u"", "soc": u"", "cores": 0, "ver_text": u""}
	try:
		ei = _kv_file(read_small(ENIGMA_INFO))
		info["brand"] = ei.get(u"displaybrand") or ei.get(u"brand") or u""
		info["model"] = ei.get(u"displaymodel") or ei.get(u"model") or u""
		info["distro"] = ei.get(u"displaydistro") or ei.get(u"distro") or u""
		info["version"] = ei.get(u"imageversion") or u""
		info["build"] = ei.get(u"imagebuild") or u""
		info["soc"] = ei.get(u"socfamily") or u""
		if not info["model"]:
			try:
				import boxbranding as bb
				for key, fname in (("brand", "getMachineBrand"), ("model", "getMachineName"), ("distro", "getImageDistro"),
						("version", "getImageVersion"), ("build", "getImageBuild")):
					if not info[key]:
						info[key] = u(_call(bb, fname)).strip()
			except Exception:
				pass
		if not info["model"]:
			iv = _kv_file(read_small(IMAGE_VERSION))
			info["brand"] = info["brand"] or iv.get(u"machine_brand", u"")
			info["model"] = iv.get(u"machine_name", u"")
			info["distro"] = info["distro"] or iv.get(u"distro", u"") or iv.get(u"creator", u"")
			info["version"] = info["version"] or iv.get(u"version", u"")
		# name from model rules (on V20 same as text below); the text written here remains a reserve.
		marca_reguli, model_reguli = _model_din_reguli()
		if not info["model"]:
			if model_reguli:
				info["brand"] = info["brand"] or marca_reguli
				info["model"] = model_reguli
			else:
				try:
					bt = (read_small("/proc/stb/info/boxtype", 64) or u"").strip().lower()
					hn = (read_small("/etc/hostname", 64) or u"").strip().lower()
					# first Viper 4K (V10): driver says viper4k and hostname is viper4k (without v20).
					if bt == u"viper4k" or hn == u"viper4k":
						info["brand"] = info["brand"] or u"Amiko"
						info["model"] = u"Viper 4K V10"
					elif bt == u"u57" or u"viper4k" in hn:
						info["brand"] = info["brand"] or u"Amiko"
						info["model"] = u"Viper 4K V20" if u"viper4kv20" in hn else u"Viper 4K"
				except Exception:
					pass
		elif info["model"].lower() == u"viper 4k":
			if model_reguli:
				info["model"] = model_reguli
			else:
				# the hostname set by the image surely tells the board variant (viper4kv20).
				hn = (read_small("/etc/hostname", 64) or u"").strip().lower()
				if u"viper4kv20" in hn:
					info["model"] = u"Viper 4K V20"
		if not info["soc"]:
			info["soc"] = (read_small(CHIPSET_FILE, 256) or u"").strip()
		cpu = read_small(PROC_CPUINFO, 65536) or u""
		cores = 0
		hw = u""
		for line in cpu.splitlines():
			low = line.lower()
			# a core = "processor : <number>"; ARMv7 cores also have the line "Processor : ARMv7 ..." (without number), which
			# is not another core.
			if low.startswith(u"processor") and u":" in low and low.split(u":", 1)[1].strip().isdigit():
				cores += 1
			elif not hw and (low.startswith(u"hardware") or low.startswith(u"system type") or low.startswith(u"model name")) and u":" in line:
				hw = line.split(u":", 1)[1].strip()
		info["cores"] = cores
		if not info["soc"]:
			info["soc"] = hw
		info["ver_text"] = image_version_text()
	except Exception as e:
		log_once("box_info", e)
	for k in ("brand", "model", "distro", "version", "build", "soc"):
		info[k] = u(info[k])[:40]
	_box["val"] = info
	return info


def box_name():
	b = box_info()
	brand, model = b["brand"], b["model"]
	if brand and model.lower().startswith(brand.lower()):
		brand = u""
	return join([brand, model], u" ")


def image_version_text(text=None):
	"""Version from /etc/image-version when it has the OE form (`version=` with 16 digits: type, major, minor,
	revision, YYYYMMDD, hhmm): "0.1.4"; type 1 = experimental. With 19 digits (part of the version has two
	digits) major, minor and revision stay on two digits each: "0.3.10". Empty on other forms. Read
	only once, with box_info."""
	try:
		if text is None:
			text = read_small(IMAGE_VERSION, 4096)
		v = _kv_file(text).get(u"version", u"").strip()
		if len(v) == 19 and v.isdigit() and all(u"0" <= c <= u"9" for c in v):
			# same day and time at the end; version without leading zeros for each part.
			ver = u"%d.%d.%d" % (int(v[1:3]), int(v[3:5]), int(v[5:7]))
			v = v[0] + u"000" + v[7:]
		else:
			ver = None
		if len(v) == 16 and v.isdigit():
			date = u"%s.%s.%s" % (v[10:12], v[8:10], v[4:8])
			if v[0] == u"0":
				return u"%s (%s)" % (ver or u"%s.%s.%s" % (v[1], v[2], v[3]), date)
			return u"%s (%s)" % (tr("image_experimental"), date)
	except Exception as e:
		log_once("image_version", e)
	return u""


def image_name(scurt=False):
	"""HD Satelit 0.1.4 on our image; on others the name and version given by the image. short: without the
	part in parentheses (version date, build number), for tight spaces."""
	b = box_info()
	ver = b.get("ver_text", u"")
	distro = b["distro"]
	if distro.replace(u" ", u"").lower() == u"hdsatelit":
		distro = u"HD Satelit"
	if ver:
		if scurt:
			ver = ver.split(u" (")[0]
		return join([distro, ver], u" ")
	build = b["build"] if b["build"].isdigit() else u""
	return join([distro, b["version"], (u"(%s)" % build) if build and not scurt else u""], u" ")


def chipset_text(with_cores=True):
	"""Receiver chip ("Hi3798MV200"), with "Cores number: 4" after it when `with_cores` (otherwise the number has its own
	line, cores_text)."""
	b = box_info()
	soc = b["soc"].strip()
	low = soc.lower()
	if low.endswith(u"3798mv300"):
		from Tools.HardwareInfo import getModelName
		if getModelName() == "spiderx4k":  # its sheet and its closed driver name the chip of a sister board (Components/About.py, _cip)
			soc = low = u"hisi3798mv200"
	if low.startswith(u"hisi"):
		# chip name given by HiSilicon: Hi3798MV200 (socfamily=hisi3798mv200 in enigma.info), same as from chipset.
		soc = u"Hi" + soc[4:].upper()
	elif len(low) > 4 and low[:2] in (u"37", u"38") and low[:4].isdigit():
		# HiSilicon chips for receivers appear without prefix in /proc/stb/info/chipset (3798mv200).
		soc = u"Hi" + soc.upper()
	elif low.startswith(u"bcm"):
		soc = u"Broadcom BCM" + soc[3:].upper()
	elif low.startswith(u"brcm"):
		soc = u"Broadcom " + soc[4:].upper()
	elif soc and soc == low:
		soc = soc.upper()
	cores = b["cores"]
	if not with_cores:
		return soc
	return join([soc, (u"%s: %d" % (tr("cnt_cores"), cores)) if cores > 1 else u""])


def cores_text():
	"""Number of processor cores ("4"), empty when unknown or only one (the row is hidden)."""
	n = box_info()["cores"]
	return (u"%d" % n) if n > 1 else u""


_cpu = {"t": -1000.0, "sample": None, "prev": None}
# usual step between two reads from /proc/stat; a box that just appeared requests a shorter one (HdsSignal).
CPU_PAS_S = 1.5
# how old the processor guard measurement used at the first display can be (guard measures at 5 s).
CPU_PAZA_S = 15.0


def _cpu_read():
	text = read_small(PROC_STAT, 4096)
	if not text:
		return None
	try:
		f = [int(x) for x in text.splitlines()[0].split()[1:9]]
		idle = f[3] + (f[4] if len(f) > 4 else 0)
		return (sum(f), idle)
	except Exception:
		return None


def cpu_sample(min_gap=CPU_PAS_S):
	"""A read from /proc/stat, at most one every min_gap seconds (default 1.5 s) for all widgets."""
	now = _now()
	if 0.0 <= now - _cpu["t"] < min_gap:
		return
	s = _cpu_read()
	if s is None:
		_cpu["t"] = now
		return
	_cpu["prev"] = (_cpu["t"], _cpu["sample"])
	_cpu["t"] = now
	_cpu["sample"] = s


def cpu_load(min_gap=CPU_PAS_S):
	"""Processor percentage used between the last two reads (at most 60 s apart), or None. Without a fresh difference:
	processor guard measurement (only on HDSatelit image, at 5 s, _cpu_paza). If that is also missing and min_gap is small
	(a box that just appeared), the new read is done after only that many seconds from the previous one. The percentage
	appears at the first display or almost immediately, without blocking the screen and without values older than 60 s."""
	cpu_sample()
	v = _cpu_percent()
	if v is None:
		v = _cpu_paza()
	if v is None and min_gap < CPU_PAS_S:
		cpu_sample(min_gap)
		v = _cpu_percent()
	return v


def _cpu_paza():
	"""Percentage measured by the processor guard between its last two steps (Components/HdsProcesor.folositRecent, at most
	CPU_PAZA_S seconds), or None on other images and when the guard is not running."""
	p = procesor_modul()
	if p is None:
		return None
	try:
		r = p.folositRecent(CPU_PAZA_S)
		return max(0, min(100, int(r[0]))) if r else None
	except Exception as e:
		log_once("cpu_paza", e)
		return None


def _cpu_percent():
	"""Percentage between the last two reads from _cpu, or None (missing, further than 60 s, broken counters)."""
	prev = _cpu["prev"]
	cur = _cpu["sample"]
	if not prev or prev[1] is None or cur is None:
		return None
	if not 0.0 < _cpu["t"] - prev[0] <= 60.0:
		return None
	total = cur[0] - prev[1][0]
	idle = cur[1] - prev[1][1]
	if total <= 0 or idle < 0:
		return None
	return max(0, min(100, int(round(100.0 * (total - idle) / total))))


_file_memo = {}
_functiiMemo = {}


def _calculeazaMemo(key):
	fn = _functiiMemo[key]
	try:
		v = fn()
	except Exception as err:
		log_once(key, err)
		v = None
	_file_memo[key] = (_now(), v)
	return v


def _memo_file(key, max_age, fn):
	"""Result of fn held for max_age seconds (and "missing"), so N widgets read only once."""
	now = _now()
	e = _file_memo.get(key)
	if e is not None and 0.0 <= now - e[0] < max_age:
		return e[1]
	if _citiriPeriodice():
		from Components import HdsProcFundal
		if key not in _functiiMemo and len(_functiiMemo) >= 16:
			return e[1] if e is not None else None
		_functiiMemo[key] = fn
		HdsProcFundal.citestePeriodic(_calculeazaMemo, key)
		return e[1] if e is not None else None
	try:
		v = fn()
	except Exception as err:
		log_once(key, err)
		v = None
	if len(_file_memo) > 16:
		_file_memo.clear()
	_file_memo[key] = (now, v)
	return v


def mem_free():
	"""(free MB, total MB) or None."""
	def fn():
		text = read_small(PROC_MEMINFO, 8192)
		if not text:
			return None
		d = {}
		for line in text.splitlines():
			parts = line.replace(u":", u" ").split()
			if len(parts) >= 2 and parts[1].isdigit():
				d[parts[0]] = int(parts[1])
		total = d.get(u"MemTotal", 0)
		free = d.get(u"MemAvailable")
		if free is None:
			free = d.get(u"MemFree", 0) + d.get(u"Buffers", 0) + d.get(u"Cached", 0)
		if total <= 0:
			return None
		return (min(free, total) // 1024, total // 1024)
	return _memo_file("meminfo", 4.0, fn)


def temperature():
	"""Temperature in degrees, from the first sensor found, or None (without sensor the row remains empty)."""
	def fn():
		import re
		for path, div in TEMP_FILES:
			text = read_small(path, 2048)
			if not text:
				continue
			if div == 0:
				m = re.search(u"temperature\\s*=\\s*(-?\\d+)", text)
				value = int(m.group(1)) if m else None
			else:
				m = re.search(u"-?\\d+", text)
				value = int(m.group(0)) // div if m else None
			if value is not None and 1 <= value <= 125:
				return value
		return None
	return _memo_file("temp", 20.0, fn)


_procesor = {"m": None, "cautat": False}


def procesor_modul():
	"""Components/HdsProcesor (only on HDSatelit image), searched only once; None on other images."""
	if not _procesor["cautat"]:
		_procesor["cautat"] = True
		try:
			from Components import HdsProcesor
			_procesor["m"] = HdsProcesor
		except Exception:
			_procesor["m"] = None
	return _procesor["m"]


def procesor_camp(cheie):
	"""A field from HdsProcesor.campuriBara() (set = module and ceiling, voltage, steps = time on each
	frequency), from the module's 2 s memoized read; empty text on other images or when it cannot be read."""
	p = procesor_modul()
	if p is None:
		return u""
	try:
		v = u(p.campuriBara(p.citireFundal(2.0)).get(cheie) or u"")
	except Exception as e:
		log_once("procesor_" + cheie, e)
		return u""
	if cheie == "trepte":
		v = trepte_text(v)
	return v


def trepte_text(v):
	""""400: 89% · 600: 5%" -> "400 MHz: 89% · 600 MHz: 5%" with non-breaking spaces in pairs: in the narrow
	column each pair remains whole, and the row breaks before "·", not after it."""
	parti = []
	for p in u(v).split(SEP):
		p = p.strip()
		if not p:
			continue
		if u":" in p:
			a, b = p.split(u":", 1)
			a = a.strip()
			if a.isdigit():
				a = u"%s MHz" % a
			p = u"%s: %s" % (a, b.strip())
		parti.append(p.replace(u" ", u"\u00a0"))
	return u" \u00b7\u00a0".join(parti)


def procesor_temperatura():
	"""Processor temperature from the 2 s HdsProcesor read, or None (then temperature(), memoized 20 s)."""
	p = procesor_modul()
	if p is None:
		return None
	try:
		t = getattr(p, "citireFundal", p.citire)(2.0).get("temperatura")
		return int(t) if t is not None else None
	except Exception as e:
		log_once("procesor_temp", e)
		return None


def uptime_seconds():
	def fn():
		text = read_small(PROC_UPTIME, 256)
		if not text:
			return None
		return int(float(text.split()[0]))
	v = _memo_file("uptime", 20.0, fn)
	if v is None:
		return None
	return v


def uptime_text(sec):
	if sec is None or sec < 0:
		return u""
	h = sec // 3600
	m = (sec % 3600) // 60
	return u"%d h %02d %s" % (h, m, tr("unit_min"))


def stream_clients():
	"""Number of stream clients (without addresses), or 0/None on images without API."""
	def fn():
		mod = sys.modules.get("enigma")
		srv = getattr(mod, "eStreamServer", None)
		if srv is not None:
			try:
				lst = srv.getInstance().getConnectedClients()
				if isinstance(lst, (list, tuple)):
					return len(lst)
			except Exception:
				pass
		try:
			cnt = 0
			citit = False
			# HDSatelit: clients on the local network are counted on IPv4 and IPv6 (same
			# pattern as next to it, in HdsComun/sesiuni8001.py) -- a client on the local
			# network via IPv6 was not counted at all otherwise.
			for cale in ("/proc/net/tcp", "/proc/net/tcp6"):
				tcp = read_small(cale, 32768)
				if not tcp:
					continue
				citit = True
				for line in tcp.splitlines()[1:]:
					parts = line.split()
					if len(parts) >= 4:
						loc = parts[1]
						st = parts[3]
						if st == "01" and (loc.endswith(":1F41") or loc.endswith(":1F42")):
							# HDSatelit: own plugins
							# HdsDab/HdsT2mi/HdsDvbI connect THEMSELVES, via local loop (127.0.0.1 /
							# ::1), to this port to take the carrier from the enigma2
							# streamserver -- such a connection looks identical to a real external
							# client -- inflating the number shown to the user exactly when watching
							# a DAB/T2-MI channel. "0100007F" is 127.0.0.1 in hex (byte order used by
							# the kernel in this file, verified directly); IPv6 loopback (::1)
							# appears completely as zeros followed by "1".
							rem = parts[2] if len(parts) >= 3 else ""
							rem_upper = rem.upper()
							e_loopback = rem_upper.startswith("0100007F:") or rem_upper.startswith("00000000000000000000000001000000:")
							if not e_loopback:
								cnt += 1
			return cnt if citit else 0
		except Exception:
			pass
		return 0
	return _memo_file("stream", 4.0, fn)


# ================================================================ CAM that decodes
#
# Only two sources: the CI API from enigma2 (eDVBCI_UI, eDVBCIInterfaces) and the standard service
# state (sIsCrypted, sCAIDs, evVideoSizeChanged after evStart, sVideoHeight). No file or process of
# any decoding program is read and no network connection is opened. The
# only file read is /proc/stb/tsmux/input<n> (receiver driver: through which CI slot the tuner
# passes), only when CI slots are ready, at most once per service or CI state change.

try:
	from enigma import eDVBCI_UI as _CI_UI
except Exception:
	_CI_UI = None

try:
	from enigma import eDVBCIInterfaces as _CI_IF
except Exception:
	_CI_IF = None

TSMUX_INPUT = "/proc/stb/tsmux/input%d"
CAM_NAME_MAX = 32
CAM_KINDS = ("s", "c", "t", "a")

# what = last event handled; start = None (no evStart / evEnd seen), True after evStart, False after evEnd; video = evVideoSizeChanged after evStart; gen
# = increments at each ciStateChanged; hooked = subscribed to ciStateChanged; slots = number of slots (-1 unread);
# tsmux = {tuner: slot} read from driver until next zap;
# t_start = when the played service started (evStart), so the cam response written before is not taken as its own.
_cam = {"what": None, "start": None, "video": False, "gen": 0, "hooked": False, "slots": -1, "tsmux": {},
	"t_start": None}
# {id: converter}, with weak references (do not keep the converter alive).
_cam_subs = _weakref.WeakValueDictionary() if _weakref is not None else {}


def _ci_ui():
	try:
		return _CI_UI.getInstance() if _CI_UI is not None else None
	except Exception:
		return None


def _ci_if():
	try:
		return _CI_IF.getInstance() if _CI_IF is not None else None
	except Exception:
		return None


def cam_slots():
	"""Number of CI slots (read only once; 0 when the image has no API or the receiver has no CI)."""
	n = _cam["slots"]
	if n >= 0:
		return n
	n = 0
	try:
		ci = _ci_if()
		if ci is not None:
			n = int(ci.getNumOfSlots() or 0)
	except Exception as e:
		log_once("cam_slots", e)
		n = 0
	n = n if 0 <= n <= 8 else 0
	_cam["slots"] = n
	return n


def _ci_changed(slot=-1):
	"""Called by enigma2 (ciStateChanged): state of a slot or decoding has changed."""
	try:
		_cam["gen"] += 1
		_cam["tsmux"] = {}
		for conv in list(_cam_subs.values()):
			try:
				conv._on_cam()
			except Exception as e:
				log_once("cam notify", e)
	except Exception as e:
		log_once("ci_changed", e)


def cam_subscribe(conv):
	"""The converter receives _on_cam() upon CI state change. Subscription to enigma2 is set only once."""
	try:
		_cam_subs[id(conv)] = conv
	except Exception:
		pass
	if _cam["hooked"]:
		return
	_cam["hooked"] = True
	try:
		if cam_slots() <= 0:
			return
		ui = _ci_ui()
		sig = getattr(ui, "ciStateChanged", None) if ui is not None else None
		if sig is not None:
			sig.get().append(_ci_changed)
	except Exception as e:
		log_once("cam_subscribe", e)


def cam_unsubscribe(conv):
	try:
		_cam_subs.pop(id(conv), None)
	except Exception:
		pass


# ------------------------------------------------------------ ongoing recordings (REC sign)

_rec_subs = {}
_rec = {"hooked": False}


def inregistrari_in_curs():
	"""How many recordings are running now (Navigation.getRecordings, as session.RecordState source); 0 without navigation."""
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
		return len(nav.getRecordings()) if nav is not None else 0
	except Exception as e:
		log_once("inregistrari_in_curs", e)
		return 0


def _rec_event(*args):
	for conv in list(_rec_subs.values()):
		try:
			conv._on_rec()
		except Exception as e:
			log_once("rec", e)


def rec_subscribe(conv):
	"""The converter receives _on_rec() when a recording starts or stops. Subscription to enigma2
	(Navigation.record_event) is set only once, when navigation exists."""
	try:
		_rec_subs[id(conv)] = conv
	except Exception:
		pass
	if _rec["hooked"]:
		return
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
		ev = getattr(nav, "record_event", None) if nav is not None else None
		if ev is not None:
			ev.append(_rec_event)
			_rec["hooked"] = True
	except Exception as e:
		log_once("rec_subscribe", e)


def rec_unsubscribe(conv):
	try:
		_rec_subs.pop(id(conv), None)
	except Exception:
		pass


def cam_event(what, name):
	"""evStart / evEnd / evVideoSizeChanged of the played service. The same `what` is handled only once."""
	try:
		if what is not None and _cam["what"] is what:
			return
		_cam["what"] = what
		if name in ("evStart", "evEnd"):
			_cam["start"] = (name == "evStart")
			_cam["video"] = False
			_cam["tsmux"] = {}
			if name == "evStart":
				_cam["t_start"] = _now()
		elif name == "evVideoSizeChanged" and _cam["start"] is True:
			_cam["video"] = True
	except Exception as e:
		log_once("cam_event", e)


def cam_start():
	"""Played service started now (also called by image at evStart, when no CAM converter is awake)."""
	_cam["t_start"] = _now()


def cam_picture(r):
	"""Image is decoding: evVideoSizeChanged came after evStart and real video height.

	In enigma2 there is no "coded" sign for the played service. The decoder cannot read the video header from
	coded packets, so the size event comes only when the image is actually decoding. Height alone is not enough
	(on some images it remains that of the previous channel). If evStart was not seen (converter created after
	zap), only the height remains."""
	try:
		if r.geti("sVideoHeight") <= 0:
			return False
		if _cam["start"] is None:
			return True
		return _cam["start"] is True and bool(_cam["video"])
	except Exception:
		return False


def _clean_name(s):
	t = u(s)
	t = u"".join([c if (c >= u" " and c != u"\x7f") else u" " for c in t])
	t = u" ".join(t.split())
	if len(t) > CAM_NAME_MAX:
		t = t[:CAM_NAME_MAX - 1].rstrip() + u"…"
	return t


def ci_module_name(slot):
	"""Name given by the module in the slot (Application Information), or `CI <n>` when the module gives no name."""
	name = u""
	try:
		ui = _ci_ui()
		if ui is not None:
			name = _clean_name(ui.getAppName(slot))
	except Exception as e:
		log_once("ci_module_name", e)
		name = u""
	try:
		return name or (u"CI %d" % (int(slot) + 1))
	except Exception:
		return u"CI"


def _ci_state(ui, slot):
	try:
		return int(ui.getState(slot))
	except Exception:
		return -1


def _ci_decoding(ui, slot):
	"""Decoding state (2 = CI+ module is decoding); -1 on images without getDecodingState."""
	fn = getattr(ui, "getDecodingState", None)
	if fn is None:
		return -1
	try:
		return int(fn(slot))
	except Exception:
		return -1


def _tsmux_slot(n):
	"""CI slot through which tuner n passes according to driver (`CI0` -> 0), or -1. Memo until next zap / CI change."""
	if n < 0:
		return -1
	memo = _cam["tsmux"]
	if n in memo:
		return memo[n]
	v = -1
	try:
		t = read_small(TSMUX_INPUT % n, 64)
		t = u(t).strip().upper() if t else u""
		if t[:2] == u"CI" and t[2:3].isdigit():
			v = int(t[2:3])
	except Exception:
		v = -1
	if len(memo) < 16:
		memo[n] = v
	return v


def _ns_equal(a, b):
	try:
		a, b = int(a) & 0xFFFFFFFF, int(b) & 0xFFFFFFFF
		return a == b or (a >> 16) == (b >> 16)
	except Exception:
		return False


def _as_list(x):
	return list(x) if isinstance(x, (list, tuple)) else []


def ci_slot_matches(r, slot):
	"""The played service may pass through the slot, following the same rule as enigma2 (recheckPMTHandlers):
	reference, provider, or a CAID from the slot rules; without rules, a CAID announced by the module.
	Additionally, the driver (tsmux) can state directly that the tuner passes through the slot (proof for only, never against)."""
	if _tsmux_slot(fe_number(r)) == slot:
		return True
	ci = _ci_if()
	if ci is None:
		return False
	caids = set(r.caids())
	try:
		rules = ci.getDescrambleRules(slot)
	except Exception:
		rules = None
	rules = _as_list(rules)
	services = _as_list(rules[0]) if len(rules) > 0 else []
	providers = _as_list(rules[1]) if len(rules) > 1 else []
	rcaids = _as_list(rules[2]) if len(rules) > 2 else []
	if services or providers or rcaids:
		me = norm_ref(r.sref())
		for s in services:
			if me and norm_ref(s) == me:
				return True
		prov = r.gets("sProvider").lower()
		ns = r.geti("sNamespace")
		for p in providers:
			try:
				if prov and u(p[0]).lower() == prov and _ns_equal(p[1], ns):
					return True
			except Exception:
				continue
		for c in rcaids:
			try:
				if int(c) in caids:
					return True
			except Exception:
				continue
		return False
	try:
		mc = ci.readCICaIds(slot)
	except Exception:
		mc = None
	for c in _as_list(mc):
		try:
			if int(c) in caids:
				return True
		except Exception:
			continue
	return False


def cam_source(r):
	"""("ci", slot) CI module, ("other", -1) decoded image without a suitable CI module, ("", -1) nothing to show.

	FTA, no service, recording, file, stream: nothing. Encrypted without image and without a CI+ module that
	decodes: nothing. Memo on event (all CAM converters of the same event read only once)."""
	def fn():
		if r.info() is None or r.kind() not in CAM_KINDS or not r.crypted():
			return ("", -1)
		n = cam_slots()
		ui = _ci_ui() if n > 0 else None
		ready = []
		if ui is not None:
			for slot in range(n):
				st = _ci_state(ui, slot)
				if st in (-1, 0, 3):
					continue
				if _ci_decoding(ui, slot) == 2 and ci_slot_matches(r, slot):
					return ("ci", slot)
				if st == 2:
					ready.append(slot)
		if not cam_picture(r):
			return ("", -1)
		for slot in ready:
			if ci_slot_matches(r, slot):
				return ("ci", slot)
		return ("other", -1)
	v = r._memo("cam", fn)
	_sursa_tinuta_pune(r, v if v else ("", -1))
	return v if v else ("", -1)


# Last result of cam_source, stamped with the service and the CI/service generation. Only the existing CAM field
# fills it (same reads as before); the optional ECM row and the web page only read it (no disk, no /proc, no import).
_sursa_tinuta = [None]


def _stampila(r):
	return (norm_ref(r.sref()), _cam.get("gen"), _cam.get("t_start"), _cam.get("start"))


def _sursa_tinuta_pune(r, v):
	try:
		_sursa_tinuta[0] = (_stampila(r), v)
	except Exception:
		_sursa_tinuta[0] = None


def _(text):
	"""Interface translation (builtins._ set by enigma2); unchanged text on PC or other images."""
	try:
		import builtins
		f = getattr(builtins, "_", None)
		return (f(text) if f is not None and text else text) or text
	except Exception:
		return text


def _ci_sistem(r, slot):
	"""System name of the CAIDs common to the service and the module in the slot; empty when none or ambiguous.
	Native memory only (readCICaIds), no file read."""
	try:
		ci = _ci_if()
		if ci is None:
			return u""
		caps = clean_caids(ci.readCICaIds(slot))
		names = set(caid_name(c) or (u"0x%04X" % c) for c in _service_caids(r) if c in caps)
		return names.pop() if len(names) == 1 else u""
	except Exception:
		return u""


def ci_caids(r, slot):
	"""CAIDs shared by the current service and the proven CI slot, never guessed active."""
	try:
		ci = _ci_if()
		caps = clean_caids(ci.readCICaIds(slot)) if ci is not None else []
		return sorted(set(c for c in _service_caids(r) if c in caps))
	except Exception:
		return []


def ci_bar_line(r):
	if not optiune_usage("hds_bara_ci", False):
		return u""
	kind, slot = cam_source(r)
	if kind != "ci":
		return u""
	caids = ci_caids(r, slot)
	systems = sorted(set(caid_name(c) or (u"0x%04X" % c) for c in caids))
	return join([_("CI %d") % (slot + 1), u", ".join(systems),
		(u"CAID %04X" % caids[0]) if len(caids) == 1 else
		(_("CAID-uri posibile: %s") % u", ".join(u"%04X" % c for c in caids) if caids else u"")])


def decodor_memorie(r):
	"""Who decodes the playing service now, from memory only: {"kind": "ci", "slot", "system"},
	{"kind": "other", "slot": -1, "name", "system"} or {}. Never reads a file, /proc, the route or imports a module,
	and never asks the reception kind (no transponder or relay lookups): the proof is the stamped result of the
	existing CAM field for this same service (it already checked kind, crypted, picture and CI). "ci" gives the slot;
	"other" (picture decoded without a CI module) becomes "software" only with the ECM snapshot already read by the
	existing consumers (bar row, access page), belonging to this service and written after its start.
	Missing or stale memory = {} (nothing new shown, as before). Native calls only: service info strings/objects."""
	try:
		if r.info() is None or _cam.get("start") is False:
			return {}
		t = _sursa_tinuta[0]
		if t is None or t[1][0] not in ("ci", "other") or t[0] != _stampila(r):
			return {}
		if t[1][0] == "ci":
			slot = t[1][1]
			return {"kind": "ci", "slot": slot, "system": _ci_sistem(r, slot), "caids": ci_caids(r, slot)}
		m = _ecm_mod[0]
		if not m or not hasattr(m, "instantaneu"):
			return {}
		d = m.instantaneu()
		caid = _ecm_caid(r, d)
		t0 = _cam.get("t_start")
		if caid <= 0 or t0 is None or d.get("mtime", 0.0) < t0:
			return {}
		return {"kind": "other", "slot": -1, "name": _clean_name(d.get("cam") or u""),
			"system": ecm_system_name(caid, d)}
	except Exception as e:
		log_once("decodor_memorie", e)
		return {}


def decodor_nume(d):
	"""Public label of a decodor_memorie result: "CI <n>: <module>", "Modul software[: <name>]" or empty."""
	kind, slot = d.get("kind", ""), d.get("slot", -1)
	if kind == "ci":
		return _("CI %d: %s") % (slot + 1, ci_module_name(slot))
	if kind == "other":
		name = d.get("name", u"")
		return (_("Modul software: %s") % name) if name else _("Modul software")
	return u""


def cam_name(r):
	"""Name of the CI module that decodes; when the image is decoded without a CI module, the name of the CAM chosen in the access
	module management (access_module_name); `Altele` (translated) only when nothing is found; otherwise empty."""
	kind, slot = cam_source(r)
	if kind == "ci":
		return ci_module_name(slot)
	if kind == "other":
		return access_module_name() or tr("cam_other")
	return u""


# ---------------------------------------------------------------- page 4: CAM currently decrypting What
# the CAM that decrypts says (CAID, ECM PID, provider, time, protocol, local or network) and the name of the CAM
# chosen in CAM management are provided by the image module Components/HdsEcm.py; the skin (which also works
# on other images) reads nothing from any CAM. Without the module: no box, no row from the CAM, CAM =
# "Others". Reader name, addresses, and ports never reach here.

ECM_FRESH_S = 120.0
ECM_ROWS = 4
_ca_view = {"top": 0, "vis": 7}
_ecm_mod = [False]


def _ecm():
	"""The image module Components.HdsEcm, or None; the import is attempted only once."""
	if _ecm_mod[0] is False:
		try:
			from Components import HdsEcm
			_ecm_mod[0] = HdsEcm
		except Exception:
			_ecm_mod[0] = None
	return _ecm_mod[0]


def ecm_info():
	"""What the cam that is currently decrypting says (HdsEcm.stare dictionary, with `mtime`), or {}."""
	m = _ecm()
	if m is None:
		return {}
	try:
		return getattr(m, "stareFundal", m.stare)() or {}
	except Exception as e:
		log_once("ecm", e)
		return {}


def _service_caids(r):
	caids = list(r.caids())
	for c, p in r.caidpids():
		if c not in caids:
			caids.append(c)
	return caids


def ecm_active(r):
	"""The CAID through which the played service is currently being decrypted, or -1: only if the cam response is fresh
	(ECM_FRESH_S), it is written after the service start (t_start; otherwise it belongs to the previous channel, even with the same
	CAID), its CAID belongs to the channel and, when the PMT provides the ECM PIDs of the CAID, the response PID is one of them.
	Undecrypted channel: -1."""
	try:
		if r.info() is None or r.kind() not in CAM_KINDS:
			return -1
		d = ecm_info()
		caid = d.get("caid", -1)
		if caid <= 0:
			return -1
		mtime = d.get("mtime", 0.0)
		acum = _now()
		age = acum - mtime
		if not -5.0 <= age <= ECM_FRESH_S:
			return -1
		t0 = _cam.get("t_start")
		# t0 from the future = receiver clock was set back after startup: cannot compare anymore
		if t0 is not None and t0 <= acum + 5.0 and _cam.get("start") is not False and mtime < t0 - 1.0:
			return -1
		caids = _service_caids(r)
		if not caids or caid not in caids:
			return -1
		pid = d.get("pid", 0)
		pids = [p for c, p in r.caidpids() if c == caid and 0 < p < 0x1FFF]
		if pid > 0 and pids and pid not in pids:
			return -1
		return caid
	except Exception as e:
		log_once("ecm_active", e)
		return -1


def _ecm_caid(r, d):
	"""The checks of ecm_active on an already read ECM dictionary (no file access): CAID or -1."""
	try:
		caid = d.get("caid", -1)
		if caid <= 0:
			return -1
		mtime = d.get("mtime", 0.0)
		acum = _now()
		if not -5.0 <= acum - mtime <= ECM_FRESH_S:
			return -1
		t0 = _cam.get("t_start")
		if t0 is not None and t0 <= acum + 5.0 and _cam.get("start") is not False and mtime < t0 - 1.0:
			return -1
		caids = _service_caids(r)
		if not caids or caid not in caids:
			return -1
		pid = d.get("pid", 0)
		pids = [p for c, p in r.caidpids() if c == caid and 0 < p < 0x1FFF]
		if pid > 0 and pids and pid not in pids:
			return -1
		return caid
	except Exception:
		return -1


def ecm_system_name(caid, d=None):
	"""System name for the CAID (skin table), otherwise what the cam writes, otherwise 0x...."""
	name = caid_name(caid)
	if name:
		return name
	if d and d.get("system"):
		return d["system"]
	return u"0x%04X" % caid


def ecm_display_name(caid, d=None):
	"""Compact presentation does not change the names and fields in the technical details."""
	from Components.HdsEcmTema import compact
	name = ecm_system_name(caid, d)
	if compact():
		return {0x01: "SECA", 0x05: "VIA", 0x06: "IRDETO", 0x09: "NDS",
			0x0B: "CONAX", 0x0D: "CW", 0x18: "NAGRA"}.get(caid >> 8, name)
	return name


def ecm_display_systems(text):
	"""Only system names already separated from metadata or ECM source."""
	from Components.HdsEcmTema import compact
	if not compact():
		return text
	for caid in (0x0100, 0x0500, 0x0600, 0x0900, 0x0B00, 0x0D00, 0x1800):
		text = text.replace(caid_name(caid), ecm_display_name(caid))
	return text


def ecm_rows(r, cititor=True):
	""""From CAM" rows for page 4, only when the cam is currently decrypting the channel: system and CAID, ECM PID
	and provider, ECM time and steps, protocol and location (local / via network)."""
	caid = ecm_active(r)
	if caid <= 0:
		return []
	d = ecm_info()
	rows = [u"%s: %s · CAID %04X" % (tr("ecm_system"), ecm_system_name(caid, d), caid)]
	# provider 000000 = no provider (not shown); network hops only on request (ecm_sursa, below)
	prov = u""
	if d.get("prov", -1) > 0:
		prov = u"%06X" % d["prov"]
	if d.get("prov_name"):
		prov = join([prov, d["prov_name"]], u" ")
	rows.append(join([(u"%s: %d" % (tr("ecm_pid"), d["pid"])) if d.get("pid", 0) > 0 else u"",
		(u"%s: %s" % (tr("provider"), prov)) if prov else u""]))
	# hops and reader label only with "Show hops and reader" selection (ecm_sursa; without addresses)
	src = ecm_sursa() if cititor else {}
	rows.append(join([(u"%s: %d ms" % (tr("ecm_time"), d["ms"])) if d.get("ms", -1) >= 0 else u"",
		(u"%s: %d" % (tr("ecm_hop"), src["hops"])) if "hops" in src else u""]))
	where = u""
	if "local" in d:
		where = tr("ecm_local") if d["local"] else tr("ecm_net")
	rows.append(join([(u"%s: %s" % (tr("ecm_protocol"), d["protocol"])) if d.get("protocol") else u"", where,
		(u"%s: %s" % (tr("ecm_reader"), src["cititor"])) if src.get("cititor") else u"", src.get("server", u"")]))
	return [x for x in rows if x][:ECM_ROWS]


_ecm_conv = []         # weakref.ref to converters that can show the label (HdsSignal EcmRow / EcmLine)
_ecm_legat = [False]


def ecm_inregistreaza(conv):
	"""A converter that can show the reader label: it redraws on the spot when HdsEcm.ascundeCititorul hides it
	(before a capture), even if its screen is hidden."""
	import weakref
	_ecm_conv[:] = [w for w in _ecm_conv if w() is not None]
	_ecm_conv.append(weakref.ref(conv))
	if not _ecm_legat[0]:
		m = _ecm()
		if m is not None and hasattr(m, "laAscundere"):
			m.laAscundere(_ecm_redeseneaza)
			_ecm_legat[0] = True


def _ecm_redeseneaza():
	for w in list(_ecm_conv):
		c = w()
		if c is None:
			continue
		try:
			c._ecm_reimprospateaza()
		except Exception as e:
			log_once("ecm_redeseneaza", e)


def ecm_sursa():
	"""Hops/reader and server host, each only with its option turned on. HdsEcm.source
	hides them during captures/support; does not transmit ports or authentication."""
	m = _ecm()
	if m is None or not hasattr(m, "sursa"):
		return {}
	try:
		return m.sursa() or {}
	except Exception as e:
		log_once("ecm_sursa", e)
		return {}


# ---------------------------------------------------------------- channel bar: ECM row; second bar: DVB bitrate Choices
# from OSD Preferences (config.usage.hds_bara_ecm, config.usage.hds_debit_bara, Components/UsageConfig.py) are read
# at every converter tick (HdsSignal EcmLine / Bitrate), so a change from the menu or web is seen at the tick, without
# restart. On an image without them: the default given here (ECM row off, bitrate without statistics).

def optiune_usage(nume, implicit):
	"""config.usage.<name>.value, or `implicit` when the setting is missing (other images) or cannot be read."""
	try:
		from Components.config import config
		el = getattr(config.usage, nume, None)
		return implicit if el is None else el.value
	except Exception:
		return implicit


def ecm_line(r, cititor=True, campuri=False, scurt=False):
	"""With the option on, PMT systems and CAIDs remain visible even without a valid ECM (ECM: --).
	Only a valid ECM adds the time, protocol, and details allowed by ecm_sursa; the PMT does not prove decryption."""
	def rezultat(parts):
		return parts if campuri else join(parts)
	ci = "" if scurt else ci_bar_line(r)
	if ci:
		return rezultat([ecm_display_systems(ci)])
	if not optiune_usage("hds_bara_ecm", False):
		return rezultat([])
	caid = ecm_active(r)
	if caid <= 0:
		if scurt:
			return rezultat([])
		# no ECM for this service: a CI module proven by the CAM field (memory only)
		dec = decodor_memorie(r)
		if dec.get("kind") == "ci":
			return rezultat([decodor_nume(dec), ecm_display_systems(dec.get("system", u""))])
		# The PMT describes the systems offered by the channel, even if the ECM is missing or no longer valid.
		if r.kind() not in DVB_KINDS_ALL:
			return rezultat([])
		caids = sorted(set(c for c in r.caids() if 0 < c <= 0xFFFF))
		if not caids and r.acces() != "criptat":
			return rezultat([])
		ids = u", ".join(u"%04X" % c for c in caids[:2])
		if len(caids) > 2:
			ids += u" +%d" % (len(caids) - 2)
		return rezultat([ecm_display_systems(access_head(r)), (u"CAID " + ids) if ids else u"", _("ECM: --")])
	# Both rows share the validated service and the same source visibility policy.
	src = ecm_sursa() if cititor else {}
	if scurt:
		parts = [src.get("server") or src.get("cititor") or "", "CAID %04X" % caid]
		if "hops" in src:
			parts.append("%s: %d" % (tr("ecm_hop"), src["hops"]))
		return rezultat(parts)
	d = ecm_info()
	parts = [ecm_display_name(caid, d), u"CAID %04X" % caid]
	# OPT1412A: the response ident (provider), as on page 4 (ecm_rows), with "Ident in ECM row"; 000000 = none
	if optiune_usage("hds_bara_ecm_ident", False) and d.get("prov", -1) > 0:
		parts.append(u"ID %06X" % d["prov"])
	if d.get("ms", -1) >= 0:
		parts.append(u"%d ms" % d["ms"])
	if d.get("protocol"):
		parts.append(d["protocol"])
	if "hops" in src:
		parts.append(u"%s: %d" % (tr("ecm_hop"), src["hops"]))
	if src.get("cititor"):
		parts.append(src["cititor"])
	if src.get("server"):
		parts.append(src["server"])
	# who decodes: from memory only (the ECM snapshot read just above, the CAM field result)
	parts.append(decodor_nume(decodor_memorie(r)))
	return rezultat(parts)


DEBIT_KINDS = ("s", "c", "t", "a")
DEBIT_PAS_S = 0.8          # two readings closer than this are the same tick (label, value, and statistics)
_debit = {"ref": None, "t": -1000.0, "n": 0, "sum": 0, "min": 0, "max": 0, "v": -1, "a": -1}


def debit_mod():
	""""no", "yes" or "statistics" (config.usage.hds_debit_bara); an unknown value = "yes"."""
	v = optiune_usage("hds_debit_bara", "da")
	return v if v in ("nu", "da", "statistici") else "da"


def debit_reset():
	_debit.update(ref=None, t=-1000.0, n=0, sum=0, min=0, max=0, v=-1, a=-1)


def debit_citeste(r, sref):
	"""(video, audio) in kbit/s measured by enigma2 on DVB channels (iServiceInformation sVideoBitrate / sAudioBitrate: the
	demux counter starts at the first query, gives -1 or 0 until the first window and stops itself after 5 s without
	queries), or (-1, -1): other type of reception, enigma2 without measurement or the "no" option. A video reading > 0 enters
	the channel's minimum, maximum, and average once per tick; on another channel they start again."""
	if debit_mod() == "nu" or isi("sVideoBitrate") is None or r.kind() not in DEBIT_KINDS:
		return -1, -1
	acum = _now()
	if sref != _debit["ref"]:
		debit_reset()
		_debit["ref"] = sref
	elif 0.0 <= acum - _debit["t"] < DEBIT_PAS_S:
		return _debit["v"], _debit["a"]
	v, a = r.geti("sVideoBitrate"), r.geti("sAudioBitrate")
	_debit.update(t=acum, v=v, a=a)
	if v > 0:
		_debit["n"] += 1
		_debit["sum"] += v
		_debit["min"] = v if _debit["n"] == 1 else min(_debit["min"], v)
		_debit["max"] = max(_debit["max"], v)
	return v, a


def fmt_mbps(kbit):
	return u"%s Mbps" % fmt_dec(kbit / 1000.0, 1)


def debit_text(r, sref, fel=u""):
	"""type "": "8.4 Mbps · 192 kbps" (video, audio; unknown part missing); "Label": label, only when there is a
	value; "Stat": "min 6.1 · max 12.3 · avg 8.2 Mbps" ("statistics" option, after at least one video reading)."""
	v, a = debit_citeste(r, sref)
	if v <= 0 and a <= 0:
		return u""
	if fel == u"Label":
		return tr("bitrate_va")
	if fel == u"Stat":
		if debit_mod() != "statistici" or _debit["n"] <= 0:
			return u""
		return u"%s %s · %s %s · %s %s" % (tr("br_min"), fmt_dec(_debit["min"] / 1000.0, 1),
			tr("br_max"), fmt_dec(_debit["max"] / 1000.0, 1), tr("br_avg"), fmt_mbps(_debit["sum"] / float(_debit["n"])))
	return join([fmt_mbps(v) if v > 0 else u"", (u"%d kbps" % a) if a > 0 else u""])


def access_module_name():
	"""Name of the CAM chosen in the access module management (HdsEcm.nume_cam), or empty."""
	m = _ecm()
	if m is None:
		return u""
	try:
		return _clean_name(m.nume_cam() or u"")
	except Exception as e:
		log_once("access_module", e)
		return u""


def ca_entries(r):
	"""[(caid, ecm_pid)] of the channel: from PMT with ECM PID, then CAIDs from the channel list (pid -1)."""
	if r.kind() not in DVB_KINDS_ALL:
		return []
	rows = []
	have = set()
	for caid, pid in r.caidpids():
		have.add(caid)
		rows.append((caid, pid))
	for caid in r.caids():
		if caid not in have:
			rows.append((caid, -1))
	return rows


DVB_KINDS_ALL = ("s", "c", "t", "a", "record")


def ca_visible(n):
	"""The skin says how many CAID rows are visible on page 4 (CaSys,<n>,<visible>)."""
	try:
		n = int(n)
		if 1 <= n <= ROW_LIMIT:
			_ca_view["vis"] = n
	except Exception:
		pass


def ca_reset():
	_ca_view["top"] = 0


def ca_scroll(r, d):
	"""Up / down on page 4: the CAID list scrolls by one row. True if it moved."""
	n = len(ca_entries(r))
	v = _ca_view["vis"]
	top = max(0, min(_ca_view["top"] + d, max(0, n - v)))
	if top == _ca_view["top"]:
		return False
	_ca_view["top"] = top
	return True


def ca_entry(r, n):
	"""The visible row n (1..) of the CAID list, after scrolling, or None."""
	rows = ca_entries(r)
	v = _ca_view["vis"]
	top = max(0, min(_ca_view["top"], max(0, len(rows) - v)))
	_ca_view["top"] = top
	k = top + n - 1
	return rows[k] if 0 <= k < len(rows) and n <= v else None


def ca_ids_text(entry):
	caid, pid = entry
	return join([u"CAID %04X" % caid, (u"%s: %d" % (tr("ecm_pid"), pid)) if pid > 0 else tr("param_list")])


def ca_count_text(r):
	""""CAID count: 11", with "1-7 / 11" when the list scrolls."""
	rows = ca_entries(r)
	if not rows:
		return u""
	t = u"%s: %d" % (tr("cnt_caids"), len(rows))
	v = _ca_view["vis"]
	if len(rows) > v:
		top = max(0, min(_ca_view["top"], len(rows) - v))
		t = join([t, u"%d-%d / %d" % (top + 1, top + v, len(rows))])
	return t


def access_groups(r):
	"""[(name, [caid...])] of the channel, in CAID order."""
	return group_caids(r.caids())


def access_short(r, without=-1, max_chars=0):
	"""Access in short, as in the bar: "Seca Mediaguard / Viaccess" (at most two systems), "ENCRYPTED"/"FTA" when there
	are no CAIDs, nothing while unknown. `without` = the currently decrypted CAID: its system is removed from the
	text. `max_chars` > 0: only systems that fit together in that many letters (others are skipped, not cut in half)."""
	k = r.kind()
	if k not in DVB_KINDS_ALL:
		return u""
	caids = r.caids()
	if caids:
		skip = (caid_name(without) or (u"0x%04X" % without)) if without > 0 else None
		names = [g[0] for g in group_caids(caids) if g[0] != skip]
		if max_chars > 0:
			ales = []
			for n in names:
				if len(ales) < 2 and len(u" / ".join(ales + [n])) <= max_chars:
					ales.append(n)
			return u" / ".join(ales)
		return u" / ".join(names[:2])
	acces = r.acces()
	if acces == "criptat":
		return tr("encrypted")
	if acces == "fta":
		return tr("fta_short")
	return u""


def access_head(r):
	"""Access page header: the system through which the first is currently being decrypted, then the others, at most two names
	and "+N" for the rest ("Nagravision / Irdeto +2")."""
	if r.kind() not in DVB_KINDS_ALL:
		return u""
	caids = r.caids()
	if not caids:
		return access_short(r)
	names = [g[0] for g in group_caids(caids)]
	act = ecm_active(r)
	if act > 0:
		a = caid_name(act) or (u"0x%04X" % act)
		if a in names:
			names.remove(a)
		names.insert(0, a)
	text = u" / ".join(names[:2])
	if len(names) > 2:
		text = u"%s +%d" % (text, len(names) - 2)
	return text


def active_system_short(r):
	"""The system through which it is currently being decrypted, with the short name from the bar (CAID group), or empty."""
	caid = ecm_active(r)
	if caid <= 0:
		return u""
	return ecm_display_name(caid)


# ---------------------------------------------------------------- page 6: CPU and network

CPUFREQ_DIR = "/sys/devices/system/cpu/cpu0/cpufreq/"
NET_ROUTE = "/proc/net/route"
NET_FIB = "/proc/net/fib_trie"
SYS_NET = "/sys/class/net/"


def _read_int(path):
	try:
		return int((read_small(path, 64) or u"").strip())
	except Exception:
		return -1


def cpu_freq():
	"""(current frequency, ceiling) in kHz from cpufreq (read-only), or None. Held for 1.5 s."""
	def fn():
		cur = _read_int(CPUFREQ_DIR + "scaling_cur_freq")
		if cur <= 0:
			cur = _read_int(CPUFREQ_DIR + "cpuinfo_cur_freq")
		mx = _read_int(CPUFREQ_DIR + "scaling_max_freq")
		if mx <= 0:
			mx = _read_int(CPUFREQ_DIR + "cpuinfo_max_freq")
		return (cur, mx) if cur > 0 else None
	return _memo_file("cpufreq", 1.5, fn)


def freq_text(khz):
	"""600000 -> „600 MHz”; 1200000 -> „1,2 GHz”."""
	mhz = int(khz) // 1000
	if mhz >= 1000:
		return u"%s GHz" % fmt_dec(mhz / 1000.0, 1)
	return u"%d MHz" % mhz


def cpu_freq_text():
	""""600 MHz · max 1.2 GHz", or empty on boards without cpufreq."""
	f = cpu_freq()
	if not f:
		return u""
	cur, mx = f
	return join([freq_text(cur), (u"%s %s" % (tr("cpu_max"), freq_text(mx))) if mx > 0 else u""])


def _hex_ipv4(h):
	"""IPv4 address from /proc/net/route (8 hex digits, kernel byte order: 0100000A = 10.0.0.1)."""
	try:
		v = int(h, 16)
		return (v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF, (v >> 24) & 0xFF)
	except Exception:
		return None


def _local_ipv4():
	"""Receiver IPv4 addresses, from /proc/net/fib_trie ("/32 host LOCAL" rows), excluding loopback."""
	text = read_small(NET_FIB, 65536) or u""
	last = None
	out = []
	for line in text.splitlines():
		t = line.strip()
		if t.startswith(u"|--") or t.startswith(u"+--"):
			last = t[3:].strip().split(u"/")[0].split()[0] if t[3:].strip() else None
		elif u"/32 host LOCAL" in t and last and not last.startswith(u"127.") and last not in out:
			out.append(last)
	if not out:
		from Components.HdsStareRetea import _local_ipv4 as adrese_ipv4
		return adrese_ipv4()
	return out


def _ip_tuple(s):
	try:
		p = tuple(int(x) for x in u(s).split(u"."))
		return p if len(p) == 4 else None
	except Exception:
		return None


def net_default():
	"""(interface, IPv4 address, is Wi-Fi) for the default route, read from /proc (without anything sent to the network and without
	sockets): interface from /proc/net/route, its address from /proc/net/fib_trie (the one in the interface network). ("",
	"", False) without network. Held for 5 s."""
	def fn():
		text = read_small(NET_ROUTE, 16384) or u""
		iface = u""
		retele = []
		for line in text.splitlines()[1:]:
			p = line.split()
			try:
				if len(p) < 8 or not int(p[3], 16) & 1:
					continue
				if p[1] == u"00000000" and not iface:
					iface = p[0]
				elif p[1] != u"00000000":
					retele.append((p[0], _hex_ipv4(p[1]), _hex_ipv4(p[7])))
			except Exception:
				continue
		if not iface or u"/" in iface or iface.startswith(u"."):
			return (u"", u"", False)
		ip = u""
		locale = _local_ipv4()
		for nume, net, mask in retele:
			if nume != iface or net is None or mask is None:
				continue
			for a in locale:
				t = _ip_tuple(a)
				if t is not None and all((t[k] & mask[k]) == net[k] for k in range(4)):
					ip = a
					break
			if ip:
				break
		wifi = os.path.exists(SYS_NET + iface + "/wireless") or os.path.exists(SYS_NET + iface + "/phy80211")
		return (iface, ip, wifi)
	return _memo_file("netdef", 5.0, fn) or (u"", u"", False)


def internet_state():
	"""True / False / None (not found yet). The converter does not query the network: the response is given by the image
	module Components/HdsStareRetea.py (a probe on its thread, rarely, only when requested); on other images None. Without a default
	route the response is False."""
	if not net_default()[0]:
		return False
	try:
		from Components import HdsStareRetea
	except ImportError:
		return None
	try:
		return HdsStareRetea.internet()
	except Exception as e:
		log_once("internet", e)
		return None


def net_link_text():
	""""Cable" / "Wi-Fi" / "no network"."""
	iface, ip, wifi = net_default()
	if not iface:
		return tr("net_none")
	return tr("net_wifi") if wifi else tr("net_cable")


def net_internet_text():
	""""yes" / "no" / "checking" on the HDSatelit image; on others "unknown" (no probe)."""
	v = internet_state()
	if v is None:
		try:
			from Components import HdsStareRetea  # noqa: F401
			return tr("net_checking")
		except ImportError:
			return tr("unknown")
	return tr("yes") if v else tr("no")


# ---------------------------------------------------------------- text width and truncation with "..."
# eLabel cuts a row's text (noWrap) at the widget edge, in the middle of the letter and without a sign. Widgets
# with Fit=<font>:<size>:<width> in the converter argument receive text shortened by its width in pixels, with
# "...". FIT_TABLES[(font, size)]: advance of each letter from FIT_CHARS, in integer pixels, written as chr(48
# + width) ("/" = letter the font does not have); made from the skin's .ttf files (HDSatelit/fonts) with FreeType,
# for pairs used in the skin. Different size of the same font: closest table, scaled up or down. A letter outside
# the table is counted as the widest letter of the font, so the text comes out shorter, never cut. Scaling fonts
# from image settings (skin.getFontScalePercent, only on HDSatelit image) is taken into account.

FIT_RANGES = ((0x20, 0x7E), (0xA0, 0x17F), (0x218, 0x21B), (0x386, 0x3CE), (0x400, 0x45F), (0x2011, 0x2014),
	(0x2018, 0x201E), (0x2022, 0x2022), (0x2026, 0x2026))
ELLIPSIS = u"\u2026"
FIT_TABLES = {
	('HdsBold', 38): (
		'::AIFQL9<<EF:<:?FFFFFFFFFF::FFFARIIHLEDLM<;HESNNGNHEELHTHFF=?=F@<FHCHF>EH;;F;THGHH@C?HDOEDB?E?F::FFF'
		'FECGP>EF<PC@F>><HI:8>>ENOOAIIIIIISHEEEE<<<<LNNNNNNFNLLLLFGIFFFFFFRCFFFF;;;;GHGGGGGFGHHHHDHDIFIFIFHCH'
		'CHCHCLHLHEFEFEFEFEFLELELELEMHMH<;<;<;<;<;GE;;HFFE;E;E;E<E;NHNHNHKNHNGNGNGTUH@H@H@ECECECECE?E?E?LHLHL'
		'HLHLHLHTOFDFFBFBFB=ECE?I:IP?/P/MP>IIEHEFMN<HHSNENLG/FEFOHPN<FHDH>HHHEGDCHG>FFHFBGJGCHCHMFNO>HGHOEEME'
		'IE<<;UUMHNHLIHIELERGNNHLSMNLGHEHOHMKXYKQHIXIFGGAHFODJJFGNIGHHCCDMEIHSTKOGCPFFFHACC;;;QRHFJDI//CV77:7'
		'??B>O'
	),
	('HdsCond', 33): (
		'78=BAID7::@A8:8<AAAAAAAAAA88AAA=JBCBE@?EE98B?KFFAFB@@EBKA@@;<;A>9@B>B@:@B88@8KBABB<>;B?G??=<@<A78AAC'
		'A@?BK;@A:K@=A;;9BC87;;@IJI=BBBBBBIB@@@@9999EFFFFFFAFEEEE@AB@@@@@@I>@@@@8888ABAAAAAABBBBB?B?B@B@B@B>B'
		'>B>B>EBEB@@@@@@@@@@E@E@E@E@EBEB9898989898A@88B@@?8?8?8?9?8FBFBFBDFBFAFAFAJKB<B<B<@>@>@>@>@;@;@;EBEBE'
		'BEBEBEBKG@?@@=@=@=9@>@;B8CH</H/EH:BC?A@@EF9BBKF@FEA/@@@HAHF9@B>B:BBB?A>>BB:@@B@>ACB>B=BF@FG:BABG@@E?'
		'B@998KLEBFAEBBC?D@IAFFBDKEFEAB@AHAFDNNDJBBNB@AA=A@F>CC@AFBABB>=?F?CBJJCGA>H@@@B=>>888HJB@C?B//AQ6686'
		'<<=<I'
	),
	('HdsRegular', 33): (
		'99=ECKH7::BC9;9<CCCCCCCCCC99CCC>NEEEHBAHH99DANIJDJDBBHDNCBC;<;C>9BD@DC;BD88A8ODDDD=@<D@JAA?<B<C99CCC'
		'CBACK<@C;KA>C;;9DF97;<@HIJ>EEEEEEMEBBBB9999HIJJJJJCJHHHHBDEBBBBBBL@CCCC8888DDDDDDDCDDDDDADAEBEBEBE@E'
		'@E@E@HDHDBCBCBCBCBCHBHBHBHBHDHD9898989898BA98DAAA8A8A8A9A8IDIDIDFIDJDJDJDOOD=D=D=B@B@B@B@B<B<B<HDHDH'
		'DHDHDHDNJBABC?C?C?;B@B<E9EK</K/GK;EEACBCHJ9DDNIBJHD/CBBJCJJ9BD@D;DDEAD@@DD;ABDB@DED@D@DHBIJ;DDDJBBHA'
		'EB999OPHDIDHEDEAGBLCIIDGNHJHDEBDJCHGRRGLEESEBDC>CCH@EEACHEDDD@@AHAEDMNGIC@KBCCD>@@888LMDAEAE//AQ6686'
		'<<=<J'
	),
	('HdsBold', 32): (
		'89>EBLH8::BB9:9<BBBBBBBBBB99BBB?MEEDGBAGH::DAMIIDIDBBHDNDCB;<;B>:CD@DB<BD99B9ODDDD>@=DAJBA?<B<B89BBB'
		'BB@CK<BB:K@>B<<:DE97<<BIJJ?EEEEEEMDBBBB::::GIIIIIIBIHHHHCDECCCCCCL@BBBB9999DDDDDDDBDDDDDADAECECECD@D'
		'@D@D@GDGDBBBBBBBBBBGBGBGBGBHDHD:9:9:9:9:9CB:9DBBA9A9A9A:A9IDIDIDGIDIDIDIDNOD>D>D>B@B@B@B@B=B=B=HDHDH'
		'DHDHDHDNJCACB?B?B?;B@B=E9EK=/K/HK<EEADBBHI:DDMIBIHD/CBCKDKI:CDAD<DDEADA@DC<BBDB@DFD@D@DHBIJ<DDDJBBIA'
		'EB:::OOIEIEHEDEAGBMDIIEGMHIHDDBEKDHGRRGLDERECCC?DBJAFFBCIEDDD@@AHBEDNNFJC@KBBBD?@@999LLDBFAE//@P6686'
		'==?<J'
	),
	('HdsCond', 28): (
		'67;@>EA688=>787;>>>>>>>>>>77>>>;F@@?B==BB77?=GCC?C?>=B?G>>=9;9><8>?<?>9=?77=7G????:<9?=D==;:=:>67>>@'
		'>=<?G9>>8G=;>998?@769:>EFE;@@@@@@E?====7777BCCCCCC>CBBBB>?@>>>>>>E<>>>>7777???????>?????=?=@>@>@>?<?'
		'<?<?<B?B?=>=>=>=>=>B=B=B=B=B?B?7777777777?=77?===7=7=7=8=7C?C?C?AC?C?C?C?FG?:?:?:><><><><=9=9=9B?B?B'
		'?B?B?B?GD>=>=;=;=;8><=9@7@D:/D/BD9@@=?==BC7??GC=CB?/>=>D>EC7>?<?9??@=?<<??9=>?><?@?<?;?C=CC9???C==B='
		'@>777GHB?C?B@?@=A=E?CC?AGBCB??=?D>BAIJAF??I@>?>;?>C<@@=>C@???<;=B=@?FF@D><E>>>?;<<777EF?=@=?//>L5575'
		'::;;E'
	),
	('HdsRegular', 28): (
		'77;B@GD688?@797:@@@@@@@@@@77@@@<IBBBD@>DE88A?IEFAFA??DAJ@@@9:9@<8@A=A@9?A77?7JAAAA;=:A>F?>=;?;@77@@@'
		'@?>@G:>@9G><@::8AB76::>EFF<BBBBBBHB@@@@8888DEFFFFF@FDDDD@AA@@@@@@H=@@@@7777AAAAAAA@AAAAA>A>B@B@B@B=B'
		'=B=B=DADA@@@@@@@@@@D?D?D?D?EAEA8787878787?>87A???7?7?7?7?7EAEAEACEAFAFAFAJKA;A;A;?=?=?=?=?:?:?:DADAD'
		'ADADADAJF@>@@=@=@=9?=?:B7BG:/G/DG:BB?@@@EF8AAIE?FDA/@?@F@FF8@A=A:AAB>A==AA:??A?=ABA>A=AD?EF:AAAF@@E?'
		'B?888JKEAEADBAB?C@H@EEADIEFDAB?AF@ECMMCHBBMB@A@<@@E>BB>@EBAAA==>D?BAIICFA>G@@@A<>=777HIA>B>A//>L5575'
		'::;;F'
	),
}
_fit_memo = {"idx": None, "maxim": {}, "scala": None}


def _fit_index():
	idx = _fit_memo["idx"]
	if idx is None:
		idx = {}
		k = 0
		for a, b in FIT_RANGES:
			for c in range(a, b + 1):
				idx[c] = k
				k += 1
		_fit_memo["idx"] = idx
	return idx


def _font_scale():
	"""Font scaling percentage from image settings (100 on other images)."""
	s = _fit_memo["scala"]
	if s is None:
		try:
			import skin
			fn = getattr(skin, "getFontScalePercent", None)
			s = fn if callable(fn) else False
		except Exception:
			s = False
		_fit_memo["scala"] = s
	if s is False:
		return 100
	try:
		return int(s())
	except Exception:
		return 100


def _fit_table(font, size):
	"""(table, factor) for `font` of size `size`, or (None, 1.0) when the font has no table."""
	best = None
	for (f, s), tab in FIT_TABLES.items():
		if f != font:
			continue
		if best is None or abs(s - size) < abs(best[0] - size):
			best = (s, tab)
	if best is None:
		return None, 1.0
	return best[1], float(size) / best[0]


def text_width(text, font, size):
	"""Text width in pixels on a row, with skin font `font` of size `size`; None without table."""
	size = max(1, int(size) * _font_scale() // 100)
	tab, k = _fit_table(font, size)
	if tab is None:
		return None
	idx = _fit_index()
	maxim = _fit_memo["maxim"].get(id(tab))
	if maxim is None:
		maxim = max(ord(c) - 48 for c in tab if c != u"/")
		_fit_memo["maxim"][id(tab)] = maxim
	w = 0
	for c in u(text):
		i = idx.get(ord(c))
		if i is None or tab[i] == u"/":
			w += maxim
		else:
			w += ord(tab[i]) - 48
	return w * k


def fit(text, font, size, width):
	"""Text shortened with "…" to fit on a row in `width` pixels; unchanged when it fits or without
	table. A margin is left (2% of width, at least 4 px) for drawing rounding."""
	text = u(text)
	if not text or u"\n" in text:
		return text
	try:
		width = int(width)
		loc = width - max(4, width // 50)
		w = text_width(text, font, size)
		if w is None or w <= loc:
			return text
		loc -= text_width(ELLIPSIS, font, size)
		lo, hi = 0, len(text)
		while lo < hi:
			mid = (lo + hi + 1) // 2
			if text_width(text[:mid], font, size) <= loc:
				lo = mid
			else:
				hi = mid - 1
		cut = text[:lo].rstrip(u" ,;:-\u00b7\u2013")
		return (cut + ELLIPSIS) if cut else ELLIPSIS
	except Exception as e:
		log_once("fit", e)
		return text


_fitParsate = {}


def parse_fit(tokens):
	"""(font, size, width) from the `Fit=HdsBold:38:852` piece of the argument, or None."""
	for tk in tokens:
		tk = str(tk).strip()
		if not tk.startswith("Fit="):
			continue
		if tk in _fitParsate:
			return _fitParsate[tk]
		p = tk[4:].split(":")
		try:
			rez = (p[0], int(p[1]), int(p[2]))
		except Exception:
			rez = None
		if len(tk) <= 1024:
			if len(_fitParsate) >= 128:
				_fitParsate.pop(next(iter(_fitParsate)))
			_fitParsate[tk] = rez
		return rez
	return None


# ---------------------------------------------------------------- transponder of the channel chosen in the list (0.7.5,
# LCF) baderwabas's request (LinuxSat 164126, 14.11.2026): in the channel list, under the cursor, frequency and transponder
# parameters of the chosen channel, without starting it. Data comes from the receiver's channel list (lamedb, via
# eStaticServiceDVBInformation.getInfoObject(ref, sTransponderData)), so the tuner is not touched. Screens/ChannelSelection.py
# (SelectionEventInfo, source hdsTpAles) puts them in the list panel; the /channels web page has them from the channel index.

# eServiceReference: idDVB and flags that are not a channel (folder, marker, alternative group)
_REF_DVB = 1
_REF_NU_CANAL = 1 | 2 | 4 | 64 | 128 | 256


def text_transponder_ales(tp):
	"""The row below the list for transponder data (sTransponderData dict): satellite
	"19.2°E · 11.856 MHz V · 27500 3/4 · DVB-S2 8PSK", cable "Cable · 346 MHz · 6900 · QAM256", terrestrial
	"Terrestrial · 482 MHz CH22 · DVB-T2 · 8 MHz"; "" when data is missing or not understood."""
	if not isinstance(tp, dict) or not tp:
		return u""
	kk = tp_kind(tp)
	try:
		if kk == "s":
			return join([orbital(ival(tp, "orbital_position")), freq_long(tp, kk),
				join([symbol_rate(tp), fec_text(tp, kk)], u" "), system_text(tp, kk)])
		if kk == "c":
			return join([tr("rec_cable"), freq_long(tp, kk), symbol_rate(tp), modulation_text(tp, kk)])
		if kk == "t":
			return join([tr("rec_terr"), freq_long(tp, kk), system_text(tp, kk), bandwidth_text(tp)])
	except Exception as e:
		log_once("text_transponder_ales", e)
	return u""


def transponder_ales(ref, centru=None):
	"""Transponder data of a DVB channel from the list (without tuner), or {} for folders, markers, internet channels,
	recordings, and references without transponder in lamedb. center = eServiceCenter.getInstance() (probes give another)."""
	try:
		if ref is None or ref.type != _REF_DVB or (ref.flags & _REF_NU_CANAL) or ref.getPath():
			return {}
		if centru is None:
			from enigma import eServiceCenter
			centru = eServiceCenter.getInstance()
		info = centru.info(ref)
		c = isi("sTransponderData")
		d = info.getInfoObject(ref, c) if info is not None and c is not None else None
		return d if isinstance(d, dict) else {}
	except Exception as e:
		log_once("transponder_ales", e)
		return {}


def referinta_scurta(text):
	"""0.7.7 (SRF, tfrc LinuxSat 164118 #970941): channel reference in the format used to create logo names, first 10
	fields and ":" at the end ("1:0:19:2B66:3F6:1:C00000:0:0:0:"), without the path and name after them; letters remain as the
	reference gives them (Tools/PiconResolver.nume_sigle does not change them). "" when the text does not have those 10 fields."""
	campuri = (text or u"").split(u":")
	if len(campuri) < 10 or not all(campuri[:10]):
		return u""
	return u":".join(campuri[:10]) + u":"


def referinta_aleasa(ref):
	"""0.7.7 (SRF): reference of the selected channel, from eServiceReference (without tuner); "" when it cannot be read.
	Instead of the SID from 0.7.5 (LCS): tfrc actually requested the reference, not the Service ID."""
	try:
		return referinta_scurta(ref.toString())
	except Exception:
		return u""


def rand_transponder_ales(ref, centru=None, cu_referinta=True):
	"""Format the selected channel's data, optionally omitting its reference before RTL handling."""
	t = text_transponder_ales(transponder_ales(ref, centru))
	if t and cu_referinta:
		t = join([t, referinta_aleasa(ref)])
	return ltr(t) if t else u""


def semnal_in_db():
	"""0.7.7 (SRF, tfrc LinuxSat 164118 #970941): "Signal quality in channel bar" selection
	(config.usage.hds_semnal_unitate, Components/HdsListaSetari.py): True = dB (factory default, as since LCF), False
	= percentage, as before LCF. It is read at every tick, so the change from the menu or web is seen on the spot. It only
	affects the places where LCF put dB: first bar (HdsSignal QualityDb and SnrDb) and web start page
	(snr_db_serviciu); second bar and Channel Information (SnrHonest) remain as they were."""
	return optiune_usage("hds_semnal_unitate", "db") != "procent"


def snr_db_serviciu(service):
	"""SNR in dB of the played channel, only when the tuner provides a true value (snr_db_honest), otherwise None.
	For the web page (radio_web.semnal_panou), same rule as the first bar (HdsSignal SnrDb); None also when the user
	chose percentages (semnal_in_db, 0.7.7 SRF)."""
	if service is None or not semnal_in_db():
		return None
	try:
		class _Sursa(object):
			pass
		s = _Sursa()
		s.service = service
		r = Reader(s, None)
		if r.info() is None:
			return None
		tp, kk = reader_etp(r)
		return snr_db_honest(frontend_snr(service, r.sref()), kk)
	except Exception as e:
		log_once("snr_db_serviciu", e)
		return None

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['Reader.__init__', 'parse_fit', 'parse_page_filters', 'page_subscribe'])
