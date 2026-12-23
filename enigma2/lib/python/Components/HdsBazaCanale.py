# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Unique base of technical values per channel and transponder (/etc/enigma2/hds_baza_canale.jsonl).

Clean mode: imports nothing from enigma, so it is tested entirely on PC. Clock, file system, day counter,
write thread start, and log are received from outside (default values for receiver).

FORMAT (JSON per line, ASCII only, ensure_ascii): line
  1 header: {"type":"hds-baza-canale","v":1,"written":<s>,"image":"..","channels":N,"transponders":M,
           "migrated":{file:[mtime,size]},"pornire_md5":".."} (and, after merging the boot base,
           "pornire_stb_md5", "pornire_versiune": see CHEI_ANTET_PORNIRE)
  lines {"k":<channel key>,"vf":{group:[date,source(,type)]},<groups>} and {"tp":<transponder key>,...}
  last {"end":N}, N = number of data lines; without it, or with a different N, the file is truncated.
  In memory, lines stay as text (dict key -> text) and are unpacked only on request; `cauta` returns a copy.

KEYS: channel = HdsIndexCanale.cheie_din_ref ("sid:ns:tsid:onid" hex without leading zeros, or stream key);
transponder = "ns:tsid:onid" (hex, without leading zeros); backup key "onid:tsid:sid@pos", pos = ns >> 16
(C = cable 0xFFFF, T = terrestrial 0xEEEE), used only on demand (cauta(..., rezerva=True)) and only with a single
other candidate line, which merges on the spot under the new key. Current channel list keys are no longer calculated at each
search: search index gives them once (tabel_chei, tine_minte_chei).

GROUPS PER CHANNEL (positions; -1 or "" = unknown):
  sv [provider, service type, name]
  pmt [PMT PID, PCR, video, stream_type video, teletext, AIT]; AIT 0 = PMT read, without AIT HbbTV
  as [0 FTA / 1 encrypted, [[CAID, ECM PID], ...]]
  pi fields a [[languages, type, audio description 0/1, PID]], d [[language, deaf 0/1,
      PID]], x [[language, page, deaf 0/1]], tt 0/1 (a missing key = unknown, an empty list = known:
  nothing) hb
  HbbTV 0/1 ap AIT HbbTV read (Components/HdsHbbtv.grupa_ap): [apps to start, autostart 0/1, app transport from RED
      "h" / "c" / "hc", AIT version, base address without parameters, name, list]; [0, 0, "", -1, "", ""] = PMT without
      AIT HbbTV. list (position 6, only when AIT has apps to start; without it = written by a module without list) =
      [[code 1 AUTOSTART / 2 PRESENT, organisation_id, application_id, transport "h" / "c" / "hc", full start
      address (with parameters; "" without HTTP), address length when truncated at MAX_AP_URL (0 = full),
      name], ...], the one from RED first, at most MAX_AP_LISTA; fewer elements than ap[0] = truncated list (by
      number, by size or by rand_canal). In one piece: when merging, it does not take fields from the other value (two
      versions of the AIT do not mix). A line with ap, read by a module without ap, keeps it untouched (unknown key);
      a module with ap but without list removes it when changing the line.
  vd [width, height, progressive 1/0, frames in thousandths, gamut 0-3, aspect "16:9"/"4:3", codec mpeg2/h264/h265/other]
  br [total, video, audio] kbit/s
  pc [profile, pixel format, color sampling, color gamut, average GOP, audio codec, audio sampling, audio
      channels, audio format, [corrupt packets, packets], measurement duration s]
  sg [level %, quality %, SNR tenths of dB, BER, tuner]; never dirties the database (last value stays in memory and
      goes to disk with a write that happens anyway) and never appears in CSV export or boot database. TRANSPONDER
GROUPS: pr (f kHz, pol, sr kSym/s, pos; data in "vf"), dc (sis, fec, mod, ro, pil, inv, bw, crh, crl, gi, tm,
  hi, network, nsv; data in "vfo" when from operator, otherwise declared with data from "vf"), ms (mis, plsm,
  plsc, plp, t2mi; data in "vfj").

SOURCES and merge order (uneste_grupa, single function):
  type first: a receiver value (type 0, 1, 3) always beats one from the boot database (type 2), regardless of
  date or source, and takes its place on first view (without second view in vd); between two values of the
  same type: verified with date (v, p, j, m): newest date wins; if dates are equal, exact beats approximate (type
  1); > verified without date (c, or date outside window) > operator declared (o) > declared (l) > unknown. In
  case of a full tie, or when a date is missing, the local value wins. An unknown field of the winning group is
  taken from the other (in vd only at the same height): a known value is not replaced by "unknown". A date outside [01.01.2026, now + 1 day]
  is unknown. type: 0 normal, 1 approximate date, 2 boot database, 3 import.

WRITES: the caller takes a snapshot. Under the writer lock the worker flushes and syncs .nou.<nr>, backs up
a known-good live file (local hard link or an external copy when space is low), replaces the live file and
syncs the directory. Backup errors do not prevent saving. The written version is the snapshot
version. States: write, read-only (failed read or crashed with exception, corrupted file set aside, v larger, over
16 MiB, folder missing), stopped (no write until UI restart; no other state replaces it), deferred (3 errors in a
row; exits to standby). A corrupted file is set aside as .stricat-AAAALLZZ via a hard link: the live file remains in
place until the first write replaces it. On disk: threshold = max(300
s, size * 86400 / 50 MiB) and at most 50 MiB per day (day counter in /var/run); standby, shutdown, copy, update
and forget do not wait for the threshold, but are counted (forget at most once per MARGINE_UITARE_S).
CHANGES FILE (FLH2112A): every interface stop used to rewrite the whole 2.5 MB file for one or two
changed channels, which was also most of the interface exit time. At threshold, standby and
shutdown only the rows changed since the live file was written go to <file>.dif (whole and atomic, usually a few KB):
header {"fel":..,"v":1,"dif":[written, channels, transponders] of the live file it belongs to,"antet":{header values}}, the
changed rows, {"fara":"k"/"tp","cheie":..} for removed rows, {"sfarsit":N}. Reading puts it over the live file; a changes
file of another live file (restored, older, rewritten) is ignored. The whole file is written, as before, when the
changes pass DIF_MAX_CHEI rows or DIF_MAX_OCTETI, for a copy, an update or a forget, and after any repair; the
changes file is then removed. Equal content does not dirty the base (confirmation stays in
memory, with its date's kind, and enters "vf" on next write); a verified group older than 7 days is refreshed. Width,
frames per second, aspect, gamma and progressive differing from base are written after 2 consecutive views
with the same values (a value with approximate date, from migration, does not wait). In vd, a value with a different
height does not take unknown fields from the other (would mix two images). LIMITS:
writing keeps the file under 10 MiB (drops the row with the oldest date of the newest group) and the row under
4 KiB (cuts pc, then tracks over 16, then texts over 12, then the app list from ap); reading receives
16 MiB and rows of 8 KiB (a longer row is not split: it is skipped, kept untouched on write, and new values for it are
not written). Data from
file or outside does not throw exceptions: bad or too deep JSON, NaN, Infinity, unexpected forms. MIGRATION
(Migration, in pieces; migrates, in one piece): previous files (hds_piste_canale.json, hds_masuratori_canale.json,
hds_acces_canale.json) are merged into the base by groups, with their dates or, without them, with the file
date (approximate); they remain in place, untouched, and the "migrated" header holds [mtime, size] of each (one changed
since then is merged again; an entry without a date does not then beat a group found after the previous migration).
With a mismatched receiver clock (before 2026, or more than one day behind the file date) the file waits.
VIEWING (View): read-only dictionary of those readers' adapters, unfolded on demand (HdsPisteCanale,
HdsIndexCanale, HdsAccesCanale), with its groups' version (versiune_grupe: an access change does not rebuild index
tracks). Collection and base clocks: Components/HdsCulegereCanale.py.
"""

from __future__ import absolute_import

import calendar
import collections
import csv
import errno
import io
import json
import os
import re
import shutil
import stat
import tempfile
import threading
import time
from types import MappingProxyType

try:
	from Components import HdsIndexCanale as _X
except ImportError:  # on PC, in tests, Components is actually the module folder.
	import HdsIndexCanale as _X

CALE = "/etc/enigma2/hds_baza_canale.jsonl"
REZERVA_COPIE = 50 * 1024 * 1024
CALE_CONTOR = "/var/run/hds-baza-canale.buget"
FEL = "hds-baza-canale"
VERSIUNE = 1

MAX_SCRIS = 10 * 1024 * 1024
# when budget is exceeded, removes down to 90%, so subsequent writes don't recalculate the whole database
TINTA_SCOATERE = 0.9
MAX_CITIT = 16 * 1024 * 1024
RAND_SCRIS = 4 * 1024
RAND_CITIT = 8 * 1024
MAX_PISTE_INTRARE = 32
MAX_PISTE = 16
MAX_TEXT_INTRARE = 32
MAX_TEXT = 12
MAX_TEXT_LUNG = 64
MAX_CA = 64
MAX_CA_TAIAT = 16
MAX_STRICATE = 2
MAX_AP_APLICATII = 64
MAX_AP_ADRESA = 120
MAX_AP_NUME = 32
MAX_AP_LISTA = 16
MAX_AP_URL = 500

DIF = ".dif"
DIF_MAX_CHEI = 1000
DIF_MAX_OCTETI = 256 * 1024

PRAG_MIN_S = 300
BUGET_ZI = 50 * 1024 * 1024
PROASPAT_S = 7 * 86400
ZI_S = 86400
DATA_MIN = calendar.timegm((2026, 1, 1, 0, 0, 0))
ERORI_AMANARE = 3
REINCERCARE_S = 600
REINCERCARI_MAX = 3
ASTEPTARE_FIR_S = 3.0
# pre-read on thread (pre-load): incarca() waits at most this long, then reads on the spot, as before
ASTEPTARE_CITIRE_S = 30.0
# on thread read, after this many rows a short pause: Python lock remains for the interface thread too
CEDEAZA_LA_RANDURI = 256
CEDEAZA_S = 0.001
# two "forget" writes in a row (e.g., from web, in a loop) do not rewrite the whole file more often than this
MARGINE_UITARE_S = 10
# a date in "vf" outside this interval is not a date (and does not pass through time.localtime)
_DATA_MAX_ABS = 2 ** 53
# a row with multiple parentheses is not the module's (see _loads)
_PARANTEZE_MAX = 512

# reasons for a write
PRAG = "prag"
STANDBY = "standby"
OPRIRE = "oprire"
COPIE = "copie"
ACTUALIZARE = "actualizare"
UITARE = "uitare"
MOTIVE = (PRAG, STANDBY, OPRIRE, COPIE, ACTUALIZARE, UITARE)

# write states
SCRIE = "scrie"
NUMAI_CITIRE = "numai-citire"
OPRIT = "oprit"
AMANAT = "amanat"
# reasons for read-only state
NECITIT = "necitit"
DEGRADAT = "degradat"
V_MAI_MARE = "v-mai-mare"
PREA_MARE = "prea-mare"
DOSAR_LIPSA = "dosar-lipsa"

SURSE_CU_DATA = ("v", "p", "j", "m")
SURSE = ("l", "c", "o") + SURSE_CU_DATA
FEL_NORMAL = 0
FEL_APROXIMATIV = 1
FEL_PORNIRE = 2
FEL_IMPORT = 3

# boot base merge header (Components/HdsBazaPornire.py): the md5 of the file from the image and the one taken from the stb,
# already merged, and the version of the newest merged boot base; looks without a good .bak (merge is redone)
CHEI_ANTET_PORNIRE = ("pornire_md5", "pornire_stb_md5", "pornire_versiune")
GRUPE_CANAL = ("sv", "pmt", "ca", "pi", "hb", "ap", "vd", "br", "pc", "sg")
GRUPE_TP = ("pr", "dc", "ms")
CAMPURI_PI = ("a", "d", "x", "tt")
# key order in a channel row; other keys (from a newer version) are kept after them
_ORDINE_CANAL = ("k", "vf", "sv", "pmt", "ca", "a", "d", "x", "tt", "hb", "ap", "vd", "br", "pc", "sg")
# in vd: width (1440 or 1920 at the same height), progressive, frames per second, gamut, and aspect change from one
# broadcast to another; height and codec do not
VD_VOLATILE = (0, 2, 3, 4, 5)

_NECUNOSCUTE = (-1, "", None)


def _(text):
	"""Image translation (builtins._); on PC, in tests, text as is."""
	try:
		import builtins
		f = builtins.__dict__.get("_")
	except Exception:
		f = None
	if f is None or f is _:
		return text
	return f(text)


def _jurnal_implicit(text):
	print("[HdsBazaCanale] %s" % text)


def _loads(text):
	"""json.loads on data from file or outside: None for text that doesn't unpack and for one with over _PARANTEZE_MAX
	parentheses. The threshold at which json.loads throws RecursionError depends on the Python version (~3000
	levels on 3.12, ~4000 on 3.14), and a deep unpacked structure would reach recursive functions (_stiut) and callers;
	a row written by the module has at most ~200 parentheses, so the count gives the same answer on any
	version, without unpacking."""
	if text.count("[") + text.count("{") > _PARANTEZE_MAX:
		return None
	try:
		return json.loads(text)
	except (ValueError, RecursionError):
		return None


# ---------------------------------------------------------------- date and clock

def data_valida(t, acum):
	"""A date is known only in [01.01.2026, now + 1 day]; otherwise (clock not set) it is unknown."""
	if isinstance(t, bool) or not isinstance(t, (int, float)):
		return False
	return DATA_MIN <= t <= acum + ZI_S


def _data_stocata(t, acum):
	return int(t) if data_valida(t, acum) else 0


def _zi(t):
	return time.strftime("%Y%m%d", time.localtime(t))


def _luna(t):
	"""First day of the month (UTC), for the boot database."""
	g = time.gmtime(t)
	return calendar.timegm((g.tm_year, g.tm_mon, 1, 0, 0, 0))


# ---------------------------------------------------------------- chei

_RE_DVB = re.compile(r"^[0-9a-fA-F]{1,8}(:[0-9a-fA-F]{1,8}){3}$")
_RE_TP = re.compile(r"^[0-9a-fA-F]{1,8}(:[0-9a-fA-F]{1,8}){2}$")
_RE_CHEIE_RAND = re.compile(r'^\{"(k|tp)":"([^"\\]{1,400})"[,}]')
_RE_COD = re.compile(r"^[A-Za-z0-9/.+-]{1,12}$")
# "vf" object of a text-row (lists inside it have no braces)
_RE_OBIECT_VF = re.compile(r'"vf":\{([^{}]*)\}')


# current channel list keys, already calculated: {key or reference: key(...)}. Created by tabel_chei on the thread building
# the search index (HdsIndexCanale.construieste) and set by tine_minte_chei on the enigma2 thread, at the start of the
# index pass over the database (Index.aplica_treptat calls key() twice per channel: measurements and tracks). A new index
# sets its own table; what is not in the table is calculated as before, without being remembered.
_CHEI = {}
_HEX_CANONIC = r"(?:0|[1-9a-f][0-9a-f]{0,7})"
_RE_CANONICA_DVB = re.compile(r"(?:0|[1-9a-f][0-9a-f]{0,7})(?::(?:0|[1-9a-f][0-9a-f]{0,7})){3}\Z")
_RE_CANONICA_FLUX = re.compile(r"(?:0|[1-9][0-9]{0,15}):(?:0|[1-9][0-9]{0,15})(?::" + _HEX_CANONIC + r"){8}:([^:]+)\Z")


def _cheie_canonica(k):
	"""Recognize only fixed points of the existing key normalizer."""
	if _RE_CANONICA_DVB.match(k):
		return True
	m = _RE_CANONICA_FLUX.match(k)
	return bool(m and k == k.lower() and k == k.strip())



def cheie(ref_sau_cheie):
	"""Service reference or key -> channel key (its cheie_din_ref form) or None."""
	if ref_sau_cheie.__class__ is str:
		k = _CHEI.get(ref_sau_cheie)
		if k is not None:
			return k
	return _cheie_calculata(ref_sau_cheie)


def tabel_chei(chei):
	"""key() table for given keys (keys of an index's channels): {k: key(k)}, only for responses that are not None.
	Response equal to k is kept as k itself, so the table does not create new strings. Does not touch anything shared:
	can be called from a thread."""
	tabel = {}
	for k in chei:
		if k.__class__ is not str or k in tabel:
			continue
		r = k if _cheie_canonica(k) else _cheie_calculata(k)
		if r is not None:
			tabel[k] = k if r == k else r
	return tabel


def tine_minte_chei(tabel):
	"""Sets the table (tabel_chei) for use by key(), replacing the previous one; None or other = none. A single
	assignment, on the enigma2 thread."""
	global _CHEI
	_CHEI = tabel if isinstance(tabel, dict) else {}


def _cheie_calculata(ref_sau_cheie):
	"""key(), calculated every time."""
	if not isinstance(ref_sau_cheie, str) or not ref_sau_cheie:
		return None
	s = ref_sau_cheie.strip()
	if s.count(":") == 3 and _RE_DVB.match(s):
		p = [int(x, 16) for x in s.split(":")]
		return "%x:%x:%x:%x" % tuple(p)
	if s.count(":") < 9:
		return None
	try:
		return _X.cheie_din_ref(s)
	except Exception:
		return None


def cheie_tp(text):
	"""Transponder key from "ns:tsid:onid" (and lamedb form "%08x:%04x:%04x") -> "%x:%x:%x" or None."""
	if not isinstance(text, str) or not _RE_TP.match(text.strip()):
		return None
	p = [int(x, 16) for x in text.strip().split(":")]
	return "%x:%x:%x" % tuple(p)


def cheie_tp_din_cheie(k):
	"""Transponder of a DVB channel, from its own key ("sid:ns:tsid:onid" -> "ns:tsid:onid"); streams: None."""
	if not isinstance(k, str) or k.count(":") != 3:
		return None
	p = k.split(":")
	return cheie_tp(":".join(p[1:]))


def poz_din_ns(ns):
	"""Orbital position from namespace (ns >> 16): integer x10 (east +, west -), "C" cable, "T" terrestrial."""
	sus = (ns >> 16) & 0xFFFF
	if sus == 0xFFFF:
		return "C"
	if sus == 0xEEEE:
		return "T"
	return sus - 3600 if sus > 1800 else sus


def cheie_rezerva(k):
	"""Backup key "onid:tsid:sid@pos" of a DVB channel (without frequency bits from namespace), or None."""
	if not isinstance(k, str) or k.count(":") != 3 or not _RE_DVB.match(k):
		return None
	sid, ns, tsid, onid = [int(x, 16) for x in k.split(":")]
	return "%x:%x:%x@%s" % (onid, tsid, sid, poz_din_ns(ns))


def _harta_rezerva_adauga(harta, x):
	"""Backup key map: backup key -> channel key (text) or, for multiple channels, a tuple of keys (all, no
	duplicates). Depends only on the set of keys: _candidat_rezerva filters them by current rows and requests exactly
	one, so the order in the tuple does not matter."""
	r = cheie_rezerva(x)
	if r is None:
		return
	e = harta.get(r)
	if e is None:
		harta[r] = x
	elif isinstance(e, str):
		if e != x:
			harta[r] = (e, x)
	elif x not in e:
		harta[r] = e + (x,)


def harta_rezerva_din(chei, cedeaza=False):
	"""Backup key map for given keys (same as BazaCanale._harta_rezerva on the same keys). Does not touch anything
	shared: can be called from a thread; yield=True: a pause of CEDEAZA_S at CEDEAZA_LA_RANDURI keys."""
	harta = {}
	n = 0
	for x in chei:
		_harta_rezerva_adauga(harta, x)
		n += 1
		if cedeaza and n % CEDEAZA_LA_RANDURI == 0:
			time.sleep(CEDEAZA_S)
	return harta


def cheie_din_cheie_limbi(k):
	"""Key for track selection files ("sid:tsid:onid:ns") -> database key ("sid:ns:tsid:onid")."""
	if not isinstance(k, str) or not _RE_DVB.match(k.strip()):
		return None
	sid, tsid, onid, ns = [int(x, 16) for x in k.strip().split(":")]
	return "%x:%x:%x:%x" % (sid, ns, tsid, onid)


# ---------------------------------------------------------------- cleaning values (strict, as for external data)

def _intreg(v, mn, mx):
	if isinstance(v, bool) or not isinstance(v, int):
		return -1
	return v if mn <= v <= mx else -1


def _numar(v, mn, mx):
	if isinstance(v, bool) or not isinstance(v, (int, float)):
		return -1
	if v != v or not (mn <= v <= mx):
		return -1
	return v if isinstance(v, int) else round(float(v), 1)


def _text(v, mx):
	if isinstance(v, bool):
		return ""
	if isinstance(v, int):
		v = str(v)
	if not isinstance(v, str):
		return ""
	t = "".join(c for c in v.strip() if c.isprintable())
	return t[:mx]


def _cod_text(v):
	t = _text(v, MAX_TEXT)
	return t if _RE_COD.match(t) else ""


def _limba(v):
	t = _text(v, MAX_TEXT_INTRARE).lower()
	return t if all(c.isalpha() or c == "/" for c in t) else ""


def _enum(v, permise):
	return v if isinstance(v, str) and v in permise else ""


def _01(v):
	if isinstance(v, bool):
		return int(v)
	return v if v in (0, 1) and isinstance(v, int) else -1


def _pid(v):
	return _intreg(v, 0, 8191)


def _pereche(v):
	if isinstance(v, (list, tuple)) and len(v) == 2:
		a, b = _intreg(v[0], 0, 2 ** 53), _intreg(v[1], 0, 2 ** 53)
		if a >= 0 and b >= 0:
			return [a, b]
	return [-1, -1]


def _codec(v):
	if not isinstance(v, str) or not v.strip():
		return ""
	t = v.strip().lower()
	return t if t in ("mpeg2", "h264", "h265") else "alt"


def _inaltime(v):
	# 0 (undecoded encrypted channel) = unknown
	h = _intreg(v, 0, 16384)
	return h if h > 0 else -1


# each position: the function that cleans it
_POZITII = {
	"sv": (lambda v: _text(v, MAX_TEXT_LUNG), lambda v: _intreg(v, 0, 255), lambda v: _text(v, MAX_TEXT_LUNG)),
	"pmt": (_pid, _pid, _pid, lambda v: _intreg(v, 0, 255), _pid, _pid),
	"vd": (lambda v: _intreg(v, 1, 16384), _inaltime, _01, lambda v: _intreg(v, 1, 1000000),
		lambda v: _intreg(v, 0, 3), lambda v: _enum(v, ("16:9", "4:3")), _codec),
	"br": (lambda v: _intreg(v, 0, 10 ** 7),) * 3,
	"pc": ((lambda v: _text(v, MAX_TEXT_LUNG),) * 4 + (lambda v: _numar(v, 0, 100000),) +
		(lambda v: _text(v, MAX_TEXT_LUNG), lambda v: _intreg(v, 1, 10 ** 6), lambda v: _text(v, MAX_TEXT_LUNG),
		lambda v: _text(v, MAX_TEXT_LUNG), _pereche, lambda v: _numar(v, 0, 10 ** 6))),
	"sg": (lambda v: _intreg(v, 0, 100), lambda v: _intreg(v, 0, 100), lambda v: _intreg(v, 0, 100000),
		lambda v: _intreg(v, 0, 2 ** 31 - 1), lambda v: _intreg(v, 0, 63)),
}

_TP_CAMPURI = {
	"pr": ("f", "pol", "sr", "poz"),
	"dc": ("sis", "fec", "mod", "ro", "pil", "inv", "bw", "crh", "crl", "gi", "tm", "hi", "retea", "nsv"),
	"ms": ("mis", "plsm", "plsc", "plp", "t2mi"),
}
_TP_VF = {"pr": "vf", "dc": "vfo", "ms": "vfj"}
_SURSE_TP = {"pr": ("l", "v", "j", "m"), "dc": ("l", "o"), "ms": ("j", "m", "v", "p")}
# DVB-T and operator fields are written only when known
_TP_OPTIONALE = ("bw", "crh", "crl", "gi", "tm", "hi", "retea", "nsv")


def _poz(v):
	if v in ("C", "T"):
		return v
	i = _intreg(v, -1800, 1800)
	return i if i != -1 or v == -1 else ""


_TP_CURATA = {
	"f": lambda v: _intreg(v, 1, 10 ** 8), "pol": lambda v: _enum(v, ("H", "V", "L", "R")),
	"sr": lambda v: _intreg(v, 1, 10 ** 6), "poz": _poz,
	"sis": lambda v: _enum(v, ("S", "S2", "C", "T", "T2")), "fec": _cod_text, "mod": _cod_text, "ro": _cod_text,
	"pil": _cod_text, "inv": lambda v: _intreg(v, 0, 2), "bw": lambda v: _intreg(v, 0, 100000), "crh": _cod_text,
	"crl": _cod_text, "gi": _cod_text, "tm": _cod_text, "hi": _cod_text, "retea": lambda v: _text(v, MAX_TEXT_LUNG),
	"nsv": lambda v: _intreg(v, 0, 65535), "mis": lambda v: _intreg(v, 0, 255), "plsm": lambda v: _intreg(v, 0, 2),
	"plsc": lambda v: _intreg(v, 0, 262143), "plp": lambda v: _intreg(v, 0, 255), "t2mi": lambda v: _intreg(v, 0, 8191),
}


def _stiut(e):
	if isinstance(e, list):
		return any(_stiut(x) for x in e)
	return e not in _NECUNOSCUTE


def _pozitional(grupa, v):
	functii = _POZITII[grupa]
	if not isinstance(v, (list, tuple)):
		return None
	rez = [f(v[i]) if i < len(v) else f(None) for i, f in enumerate(functii)]
	return rez if any(_stiut(e) for e in rez) else None


def _piste(v):
	"""pi group: dict with a, d, x, tt; a missing key = unknown."""
	if not isinstance(v, dict):
		return None
	rez = {}
	if isinstance(v.get("a"), list):
		a = []
		for p in v["a"][:MAX_PISTE_INTRARE]:
			if isinstance(p, (list, tuple)) and len(p) >= 2:
				a.append([_limba(p[0]), _text(p[1], MAX_TEXT_INTRARE).upper(), max(_01(p[2] if len(p) > 2 else 0), 0),
					_pid(p[3] if len(p) > 3 else None)])
		rez["a"] = a
	if isinstance(v.get("d"), list):
		d = []
		for p in v["d"][:MAX_PISTE_INTRARE]:
			if isinstance(p, (list, tuple)) and len(p) >= 1:
				d.append([_limba(p[0]), max(_01(p[1] if len(p) > 1 else 0), 0), _pid(p[2] if len(p) > 2 else None)])
		rez["d"] = d
	if isinstance(v.get("x"), list):
		x = []
		for p in v["x"][:MAX_PISTE_INTRARE]:
			if isinstance(p, (list, tuple)) and len(p) >= 2:
				pagina = _text(p[1], 4)
				x.append([_limba(p[0]), pagina if pagina.isalnum() else "", max(_01(p[2] if len(p) > 2 else 0), 0)])
		rez["x"] = x
	tt = _01(v.get("tt"))
	if tt != -1:
		rez["tt"] = tt
	return rez or None


def _ca(v):
	if not isinstance(v, (list, tuple)) or len(v) < 1:
		return None
	acces = _01(v[0])
	if acces == -1:
		return None
	perechi = []
	for p in (v[1] if len(v) > 1 and isinstance(v[1], (list, tuple)) else ())[:MAX_CA]:
		if isinstance(p, (list, tuple)) and len(p) >= 1:
			caid = _intreg(p[0], 0, 0xFFFF)
			if caid >= 0:
				perechi.append([caid, _pid(p[1] if len(p) > 1 else None)])
	return [acces, perechi]


def _ap_aplicatie(e):
	"""An element of the list in ap: [code, organisation_id, application_id, transport, address, length, name], or None. An
	address longer than MAX_AP_URL is truncated and its true length remains written (not silently truncated)."""
	if not isinstance(e, (list, tuple)) or not e:
		return None
	camp = lambda i: e[i] if i < len(e) else None  # noqa: E731
	cod = _intreg(camp(0), 1, 2)
	adresa = _text(camp(4), 65535)
	lungime = _intreg(camp(5), 0, 65535)
	if len(adresa) > MAX_AP_URL:
		lungime = max(lungime, len(adresa))
		adresa = adresa[:MAX_AP_URL]
	rez = [cod, _intreg(camp(1), 0, 2 ** 32 - 1), _intreg(camp(2), 0, 0xFFFF), _enum(camp(3), ("h", "c", "hc")),
		adresa.strip(), lungime, _text(camp(6), MAX_AP_NUME).strip()]
	return rez if any(_stiut(x) for x in rez) else None


def _ap(v):
	"""ap group: [apps, autostart, transport, AIT version, address, name(, list)]; None without number of apps. List
	(position 6) remains only when it comes as a list: a value with 6 positions exits with 6."""
	if not isinstance(v, (list, tuple)) or not v:
		return None
	n = _intreg(v[0], 0, MAX_AP_APLICATII)
	if n < 0:
		return None
	camp = lambda i: v[i] if i < len(v) else None  # noqa: E731
	rez = [n, _01(camp(1)), _enum(camp(2), ("h", "c", "hc")), _intreg(camp(3), 0, 31), _text(camp(4), MAX_AP_ADRESA),
		_text(camp(5), MAX_AP_NUME)]
	if isinstance(camp(6), (list, tuple)):
		rez.append([x for x in (_ap_aplicatie(e) for e in camp(6)[:MAX_AP_LISTA]) if x is not None])
	return rez


def curata_grupa(grupa, valoare):
	"""Value of a channel or transponder group -> safe form, or None if it says nothing."""
	if grupa in _POZITII:
		return _pozitional(grupa, valoare)
	if grupa == "pi":
		return _piste(valoare)
	if grupa == "ca":
		return _ca(valoare)
	if grupa == "ap":
		return _ap(valoare)
	if grupa == "hb":
		h = _01(valoare)
		return None if h == -1 else h
	if grupa in _TP_CAMPURI:
		if not isinstance(valoare, dict):
			return None
		rez = dict((c, _TP_CURATA[c](valoare.get(c))) for c in _TP_CAMPURI[grupa])
		return rez if any(_stiut(e) for e in rez.values()) else None
	return None


def _necunoscut(grupa, v):
	if v is None:
		return True
	if grupa == "hb":
		return v not in (0, 1)
	if grupa == "pi":
		return not v
	if grupa == "ca":
		return not isinstance(v, list) or not v or v[0] not in (0, 1)
	if isinstance(v, dict):
		return not any(_stiut(e) for e in v.values())
	if isinstance(v, list):
		return not any(_stiut(e) for e in v)
	return False


def _completeaza(grupa, castig, pierd):
	"""Unknown fields of the winning value, taken from the other (a known value is not lost)."""
	if _necunoscut(grupa, pierd) or castig is None:
		return castig
	if grupa == "ap":
		# a fully read AIT: fields of another read (another version) are not its own
		return castig
	if grupa == "pi":
		rez = dict(castig)
		for c in CAMPURI_PI:
			if c not in rez and c in pierd:
				rez[c] = pierd[c]
		return rez
	if grupa == "ca":
		if castig[0] == pierd[0] and not castig[1] and pierd[1]:
			return [castig[0], pierd[1]]
		return castig
	if isinstance(castig, dict):
		rez = dict(castig)
		for c, e in rez.items():
			if not _stiut(e) and _stiut(pierd.get(c)):
				rez[c] = pierd[c]
		return rez
	if isinstance(castig, list) and isinstance(pierd, list):
		if grupa == "vd" and len(castig) > 1 and len(pierd) > 1 and _stiut(castig[1]) and _stiut(pierd[1]) and \
				castig[1] != pierd[1]:
			# different height = different image: width, frames, aspect, and codec of the other are not this one's
			return castig
		rez = list(castig)
		for i, e in enumerate(rez):
			if not _stiut(e) and i < len(pierd) and _stiut(pierd[i]):
				rez[i] = pierd[i]
		return rez
	return castig


# ---------------------------------------------------------------- merging (source order)

def vf_tuplu(vf):
	"""[date, source] or [date, source, type] -> (date, source, type), or None if invalid."""
	if not isinstance(vf, (list, tuple)) or len(vf) < 2:
		return None
	d, s = vf[0], vf[1]
	if isinstance(d, bool) or not isinstance(d, (int, float)) or not isinstance(s, str) or s not in SURSE:
		return None
	# NaN, Infinity (json accepts them) and huge numbers: int() would throw or time.localtime would crash later;
	# NaN passes no comparison, Infinity passes the margin, so the same condition rejects them all
	if not -_DATA_MAX_ABS <= d <= _DATA_MAX_ABS:
		return None
	fel = vf[2] if len(vf) > 2 else FEL_NORMAL
	if fel not in (FEL_NORMAL, FEL_APROXIMATIV, FEL_PORNIRE, FEL_IMPORT) or isinstance(fel, bool):
		fel = FEL_NORMAL
	return (int(d), s, fel)


def _vf_lista(vf):
	d, s, fel = vf
	return [d, s, fel] if fel else [d, s]


def treapta(vf, acum):
	"""(step, known date or None, exact 1/0): 4 verified with date, 3 verified without date (c, or date outside
	window), 2 operator declared (o), 1 declared (l), 0 unknown."""
	vf = vf_tuplu(vf)
	if not vf:
		return (0, None, 0)
	d, s, fel = vf
	data = d if data_valida(d, acum) else None
	if s in SURSE_CU_DATA:
		t = 4 if data is not None else 3
	elif s == "c":
		t, data = 3, None
	elif s == "o":
		t = 2
	else:
		t = 1
	return (t, data, 0 if fel == FEL_APROXIMATIV else 1)


def de_pornire(vf):
	"""True if the value comes from the boot database (type 2: found on another receiver, came with the image or from the stb)."""
	vf = vf_tuplu(vf)
	return bool(vf) and vf[2] == FEL_PORNIRE


def castiga_nou(vf_vechi, vf_nou, acum):
	"""True if the new value beats the local value, following source order. First: a receiver value (any type
	except 2) always beats one from the boot database, in both directions; between two boot values, the usual
	order (newest date wins; at the same month, the one merged now)."""
	pv, pn = de_pornire(vf_vechi), de_pornire(vf_nou)
	if pv != pn:
		return pv
	tv, dv, ev = treapta(vf_vechi, acum)
	tn, dn, en = treapta(vf_nou, acum)
	if tn != tv:
		return tn > tv
	if dv is None or dn is None:
		return False
	if dn != dv:
		return dn > dv
	if pv:
		# two boot databases from the same month: the one merged now is the newest (HdsBazaPornire.Unire merges them in
		# version order and does not merge one older than the newest merged)
		return True
	return en > ev


def uneste_grupa(vechi, nou, acum=None, grupa=None):
	"""Merging a group: old (local) and new are (value, vf) or None; returns winning (value, vf),
	with unknown fields filled from the other. Used by update, merge, moves, and callers (index)."""
	if acum is None:
		acum = time.time()
	vv = vechi[0] if vechi else None
	nv = nou[0] if nou else None
	if _necunoscut(grupa, nv):
		return (vv, vf_tuplu(vechi[1])) if vechi and not _necunoscut(grupa, vv) else None
	if _necunoscut(grupa, vv):
		return (nv, vf_tuplu(nou[1]))
	if castiga_nou(vechi[1], nou[1], acum):
		return (_completeaza(grupa, nv, vv), vf_tuplu(nou[1]))
	return (_completeaza(grupa, vv, nv), vf_tuplu(vechi[1]))


# ---------------------------------------------------------------- rows (groups <-> dict)

def valoare_grupa(rec, grupa):
	"""Value of a group from an unpacked row (channel or transponder), or None."""
	if not rec:
		return None
	if grupa == "pi":
		rez = dict((c, rec[c]) for c in CAMPURI_PI if c in rec)
		return rez or None
	if grupa in _TP_CAMPURI:
		rez = {}
		for c in _TP_CAMPURI[grupa]:
			rez[c] = rec.get(c, "" if c in ("pol", "poz", "sis", "fec", "mod", "ro", "pil", "crh", "crl", "gi", "tm",
				"hi", "retea") else -1)
		return rez if any(_stiut(e) for e in rez.values()) else None
	return rec.get(grupa)


def vf_grupa(rec, grupa):
	"""(date, source, type) of a group from an unpacked row, or None."""
	if not rec:
		return None
	if grupa in _TP_CAMPURI:
		vf = vf_tuplu(rec.get(_TP_VF[grupa]))
		if vf is None and grupa == "dc":
			baza = vf_tuplu(rec.get("vf"))
			if baza is not None and valoare_grupa(rec, "dc") is not None:
				return (baza[0], "l", baza[2])
		return vf
	vfs = rec.get("vf")
	return vf_tuplu(vfs.get(grupa)) if isinstance(vfs, dict) else None


def _pune_grupa(rec, grupa, valoare, vf):
	if grupa in _TP_CAMPURI:
		for c in _TP_CAMPURI[grupa]:
			if c in _TP_OPTIONALE and not _stiut(valoare.get(c)):
				rec.pop(c, None)
			else:
				rec[c] = valoare.get(c)
		if grupa == "dc" and vf[1] == "l":
			rec.pop("vfo", None)
			if "vf" not in rec:
				rec["vf"] = _vf_lista(vf)
		else:
			rec[_TP_VF[grupa]] = _vf_lista(vf)
		return
	if grupa == "pi":
		for c in CAMPURI_PI:
			if c in valoare:
				rec[c] = valoare[c]
			else:
				rec.pop(c, None)
	else:
		rec[grupa] = valoare
	vfs = rec.get("vf")
	if not isinstance(vfs, dict):
		vfs = {}
		rec["vf"] = vfs
	vfs[grupa] = _vf_lista(vf)


def _scoate_grupa(rec, grupa):
	if grupa == "pi":
		for c in CAMPURI_PI:
			rec.pop(c, None)
	else:
		rec.pop(grupa, None)
	if isinstance(rec.get("vf"), dict):
		rec["vf"].pop(grupa, None)


_CHEI_CANAL = frozenset(_ORDINE_CANAL)
_CHEI_TP = frozenset(("tp", "vf", "vfo", "vfj") + tuple(_TP_CURATA))


def curata_rand(rec, tp=False, straine=True):
	"""An unpacked row with each group passed through curata_grupa: a group remains only with valid value and "vf".
	foreign=True keeps unknown keys unchanged (and unknown entries in "vf"); foreign=False removes them. On a row written
	by the module, the result is the same text (order in "vf" is preserved), so it does not dirty the database."""
	if not isinstance(rec, dict):
		return None
	cheie_rand = "tp" if tp else "k"
	rez = {cheie_rand: rec.get(cheie_rand)}
	for grupa in (GRUPE_TP if tp else GRUPE_CANAL):
		vf = vf_grupa(rec, grupa)
		if vf is None:
			continue
		val = curata_grupa(grupa, valoare_grupa(rec, grupa))
		if val is not None:
			_pune_grupa(rez, grupa, val, vf)
	vechi = rec.get("vf")
	if not tp and isinstance(vechi, dict):
		nou = rez.get("vf") if isinstance(rez.get("vf"), dict) else {}
		ordonat = {}
		for g in vechi:
			if g in nou:
				ordonat[g] = nou[g]
			elif straine and g not in GRUPE_CANAL:
				ordonat[g] = vechi[g]
		for g in nou:
			ordonat.setdefault(g, nou[g])
		if ordonat:
			rez["vf"] = ordonat
	if straine:
		cunoscute = _CHEI_TP if tp else _CHEI_CANAL
		for c, v in rec.items():
			if c not in cunoscute and c not in rez:
				rez[c] = v
	return rez


def _json(obj):
	return json.dumps(obj, separators=(",", ":"), ensure_ascii=True)


def _ordonat_canal(rec):
	rez = {}
	for c in _ORDINE_CANAL:
		if c in rec:
			rez[c] = rec[c]
	for c, v in rec.items():
		if c not in rez:
			rez[c] = v
	return rez


def rand_canal(rec, jurnal=None):
	"""Text-row of a channel, under RAND_SCRIS: truncates pc first, then tracks over MAX_PISTE, then texts
	over MAX_TEXT, then CAIDs over MAX_CA_TAIAT; as a last resort, removes the largest groups. An unknown key
	that cannot be written (too deep) leaves, with cleaned groups."""
	try:
		text = _json(_ordonat_canal(rec))
	except (ValueError, TypeError, RecursionError):
		rec = curata_rand(rec, straine=False)
		text = _json(_ordonat_canal(rec))
		if jurnal:
			jurnal("rand %s: chei necunoscute scoase (nu se pot scrie)" % rec.get("k"))
	if len(text) <= RAND_SCRIS:
		return text
	r = json.loads(text)
	pasi = []
	_scoate_grupa(r, "pc")
	pasi.append("pc")
	text = _json(_ordonat_canal(r))
	if len(text) > RAND_SCRIS:
		for c in ("a", "d", "x"):
			if isinstance(r.get(c), list):
				r[c] = r[c][:MAX_PISTE]
		pasi.append("piste")
		text = _json(_ordonat_canal(r))
	if len(text) > RAND_SCRIS:
		for c in ("a", "d", "x"):
			for p in r.get(c) or ():
				for i, e in enumerate(p):
					if isinstance(e, str):
						p[i] = e[:MAX_TEXT]
		if isinstance(r.get("sv"), list):
			r["sv"] = [e[:MAX_TEXT] if isinstance(e, str) else e for e in r["sv"]]
		pasi.append("texte")
		text = _json(_ordonat_canal(r))
	if len(text) > RAND_SCRIS and isinstance(r.get("ca"), list) and len(r["ca"]) > 1:
		r["ca"] = [r["ca"][0], r["ca"][1][:MAX_CA_TAIAT]]
		pasi.append("ca")
		text = _json(_ordonat_canal(r))
	ap = r.get("ap")
	if len(text) > RAND_SCRIS and isinstance(ap, list) and len(ap) > 6 and isinstance(ap[6], list) and ap[6]:
		# app list, from the tail (the one from RED is first), before full groups: positions 0-5 remain
		while len(text) > RAND_SCRIS and ap[6]:
			ap[6].pop()
			text = _json(_ordonat_canal(r))
		pasi.append("ap-lista")
	for g in ("sg", "ap", "x", "d", "a", "ca", "br", "vd", "pmt"):
		if len(text) <= RAND_SCRIS:
			break
		_scoate_grupa(r, "pi" if g in ("a", "d", "x") else g)
		pasi.append(g)
		text = _json(_ordonat_canal(r))
	if jurnal:
		jurnal("rand %s taiat la %d o: %s" % (rec.get("k"), len(text), ", ".join(pasi)))
	return text


_ORDINE_TP = ("tp", "vf", "sis", "f", "pol", "sr", "fec", "mod", "ro", "pil", "inv", "bw", "crh", "crl", "gi", "tm",
	"hi", "mis", "plsm", "plsc", "plp", "t2mi", "vfj", "poz", "vfo", "retea", "nsv")


def rand_tp(rec):
	"""Text-row of a transponder (an unknown key that cannot be written leaves, like in rand_canal)."""
	ordine = _ORDINE_TP
	rez = {}
	for c in ordine:
		if c in rec:
			rez[c] = rec[c]
	for c, v in rec.items():
		if c not in rez:
			rez[c] = v
	try:
		return _json(rez)
	except (ValueError, TypeError, RecursionError):
		return rand_tp(curata_rand(rec, tp=True, straine=False))


_RE_VF = re.compile(r'\[(\d{9,10}),"[lcvpjmo]"')


def data_max_text(text, acum):
	"""As data_max, directly from the text-row (data from "vf", "vfo", "vfj"), without unpacking; -1 for a row too
	long."""
	if len(text) > RAND_CITIT:
		return -1
	date = [int(x) for x in _RE_VF.findall(text)]
	date = [d for d in date if data_valida(d, acum)]
	return max(date) if date else 0


def data_max(rec, acum):
	"""Newest date of a row's groups (for removal order); 0 if it has no known date."""
	if not isinstance(rec, dict):
		return 0
	date = []
	if "tp" in rec:
		surse = [rec.get(c) for c in ("vf", "vfo", "vfj")]
	else:
		vfs = rec.get("vf")
		surse = list(vfs.values()) if isinstance(vfs, dict) else []
	for vf in surse:
		t = vf_tuplu(vf)
		if t and data_valida(t[0], acum):
			date.append(t[0])
	return max(date) if date else 0


# ---------------------------------------------------------------- transponder from lamedb

_POL = ("H", "V", "L", "R")
_FEC_S = ("auto", "1/2", "2/3", "3/4", "5/6", "7/8", "8/9", "3/5", "4/5", "9/10")
_MOD_S = ("auto", "QPSK", "8PSK", "QAM16", "16APSK", "32APSK")
_RO_S = ("0.35", "0.25", "0.20", "auto")
_PIL = ("off", "on", "auto")
# Bandwidth_8MHz, _7MHz, _6MHz, _Auto (frontendparms.h); "auto" is not a bandwidth, so -1 (unknown)
_BW_T = (8000, 7000, 6000, -1)
_FEC_T = ("1/2", "2/3", "3/4", "5/6", "7/8", "auto", "6/7", "8/9", "3/5", "4/5")
_MOD_T = ("QPSK", "QAM16", "QAM64", "auto", "QAM256")
_TM_T = ("2k", "8k", "auto", "4k", "1k", "16k", "32k")
_GI_T = ("1/32", "1/16", "1/8", "1/4", "auto", "1/128", "19/128", "19/256")
_HI_T = ("none", "1", "2", "4", "auto")
_MOD_C = ("auto", "QAM16", "QAM32", "QAM64", "QAM128", "QAM256")


def _din(tabel, i):
	return tabel[i] if 0 <= i < len(tabel) else ""


def _latime_banda(bw):
	if bw >= 1000:
		return bw // 1000
	return _BW_T[bw] if 0 <= bw < len(_BW_T) else -1


def tp_din_lamedb(cheie_lamedb, linie):
	"""Block of a transponder from lamedb (key "%08x:%04x:%04x" and line "s ...", "t ..." or "c ...", form from
	lib/dvb/db.cpp and form with extra fields, written by other images) -> (cheie_tp, values), or None. Values are declared
	(source "l"): f in kHz (for terrestrial Hz / 1000), sr in kSym/s, enums from frontendparms.h as text."""
	k = cheie_tp(cheie_lamedb or "")
	if k is None or not isinstance(linie, str):
		return None
	s = linie.strip()
	if len(s) < 3 or s[1] != " " or s[0] not in "stc":
		return None
	try:
		n = [int(x) for x in s[2:].split(",")[0].split(":")]
	except ValueError:
		return None
	camp = lambda i: n[i] if i < len(n) else -1  # noqa: E731
	v = {}
	if s[0] == "s" and len(n) >= 6:
		s2 = camp(7) == 1
		v.update(f=camp(0), sr=camp(1) // 1000 if camp(1) > 0 else -1, pol=_din(_POL, camp(2)),
			fec="none" if camp(3) == 15 else _din(_FEC_S, camp(3)), poz=camp(4), inv=camp(5), sis="S2" if s2 else "S")
		if len(n) >= 11:
			v.update(mod=_din(_MOD_S, camp(8)), ro=_din(_RO_S, camp(9)), pil=_din(_PIL, camp(10)))
		else:
			v.update(mod="QPSK", ro="0.35", pil="")
	elif s[0] == "t" and len(n) >= 9:
		bw = camp(1)
		v.update(f=camp(0) // 1000 if camp(0) > 0 else -1, bw=_latime_banda(bw),
			crh=_din(_FEC_T, camp(2)), crl=_din(_FEC_T, camp(3)), mod=_din(_MOD_T, camp(4)), tm=_din(_TM_T, camp(5)),
			gi=_din(_GI_T, camp(6)), hi=_din(_HI_T, camp(7)), inv=camp(8), poz="T",
			sis="T2" if len(n) >= 11 and camp(10) == 1 else "T")
	elif s[0] == "c" and len(n) >= 5:
		v.update(f=camp(0), sr=camp(1) // 1000 if camp(1) > 0 else -1, inv=camp(2), mod=_din(_MOD_C, camp(3)),
			fec="none" if camp(4) == 15 else _din(_FEC_S, camp(4)), poz="C", sis="C")
	else:
		return None
	rez = {}
	for c, val in v.items():
		rez[c] = _TP_CURATA[c](val)
	return k, rez


# ---------------------------------------------------------------- CSV

COLOANE_CSV = (
	"cheie", "nume", "furnizor", "tip", "poz", "sis", "f", "pol", "sr", "fec", "mod", "ro", "pil", "inv", "bw", "crh",
	"crl", "gi", "tm", "hi", "mis", "plsm", "plsc", "plp", "t2mi", "retea", "nsv", "tp_data", "tp_sursa", "pmt", "pcr",
	"vpid", "vtip", "ttxpid", "aitpid", "acces", "caid", "ecm", "ca_data", "ca_sursa", "sunet", "subdvb", "subttx", "tt",
	"hbbtv", "latime", "inaltime", "progresiv", "cadre", "gama", "aspect", "codec", "vd_data", "vd_sursa", "br_total",
	"br_video", "br_audio", "br_data", "pc_profil", "pc_pixeli", "pc_esantionare_culoare", "pc_gama_culoare", "pc_gop",
	"pc_audio", "pc_esantionare", "pc_canale", "pc_format_audio", "pc_integritate", "pc_durata", "pc_data")


def _csv_val(v):
	if v is None or v == -1 or v == "" or isinstance(v, bool):
		return ""
	return str(v)


def _csv_data(vf):
	if not vf or not vf[0]:
		return ""
	try:
		return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(vf[0]))
	except (ValueError, OverflowError, OSError):
		# 32-bit time_t on ARM, years outside localtime
		return ""


def rand_csv(rec, tp=None):
	"""CSV line of a channel (columns COLOANE_CSV; empty = unknown). `tp` = transponder line, or None."""
	r = rec or {}
	tp = tp or {}

	def pad(v, implicit):
		v = list(v) if isinstance(v, (list, tuple)) else []
		return (v + implicit[len(v):])[:len(implicit)]
	sv = pad(r.get("sv"), ["", -1, ""])
	pmt = pad(r.get("pmt"), [-1] * 6)
	ca = r.get("ca") if isinstance(r.get("ca"), list) and len(r["ca"]) == 2 else None
	vd = pad(r.get("vd"), [-1, -1, -1, -1, -1, "", ""])
	br = pad(r.get("br"), [-1] * 3)
	pc = pad(r.get("pc"), ["", "", "", "", -1, "", -1, "", "", [-1, -1], -1])
	vf_tp = vf_grupa(tp, "pr") if tp else None
	poz = tp.get("poz") if tp else None
	if poz in (None, ""):
		ktp = cheie_tp_din_cheie(r.get("k"))
		poz = poz_din_ns(int(ktp.split(":")[0], 16)) if ktp else ""
	integ = pc[9] if isinstance(pc[9], list) and len(pc[9]) == 2 and pc[9][0] >= 0 else None
	val = {
		"cheie": r.get("k", ""), "nume": sv[2], "furnizor": sv[0], "tip": sv[1], "poz": poz,
		"tp_data": _csv_data(vf_tp), "tp_sursa": vf_tp[1] if vf_tp else "",
		"pmt": pmt[0], "pcr": pmt[1], "vpid": pmt[2], "vtip": pmt[3], "ttxpid": pmt[4], "aitpid": pmt[5],
		"acces": ("criptat" if ca[0] == 1 else "fta") if ca else "",
		"caid": ";".join("%04x" % p[0] for p in ca[1]) if ca else "",
		"ecm": ";".join(_csv_val(p[1]) for p in ca[1]) if ca else "",
		"ca_data": _csv_data(vf_grupa(r, "ca")), "ca_sursa": (vf_grupa(r, "ca") or ("", ""))[1],
		"sunet": ";".join("%s:%s:%s" % (p[0], p[1], _csv_val(p[3] if len(p) > 3 else -1)) for p in r.get("a") or ()),
		"subdvb": ";".join("%s:%s:%s" % (p[0], p[1], _csv_val(p[2] if len(p) > 2 else -1)) for p in r.get("d") or ()),
		"subttx": ";".join("%s:%s:%s" % (p[0], p[1], p[2]) for p in r.get("x") or ()),
		"tt": r.get("tt", ""), "hbbtv": r.get("hb", ""),
		"latime": vd[0], "inaltime": vd[1], "progresiv": vd[2], "cadre": vd[3], "gama": vd[4], "aspect": vd[5],
		"codec": vd[6], "vd_data": _csv_data(vf_grupa(r, "vd")), "vd_sursa": (vf_grupa(r, "vd") or ("", ""))[1],
		"br_total": br[0], "br_video": br[1], "br_audio": br[2], "br_data": _csv_data(vf_grupa(r, "br")),
		"pc_profil": pc[0], "pc_pixeli": pc[1], "pc_esantionare_culoare": pc[2], "pc_gama_culoare": pc[3],
		"pc_gop": pc[4], "pc_audio": pc[5], "pc_esantionare": pc[6], "pc_canale": pc[7], "pc_format_audio": pc[8],
		"pc_integritate": "%d/%d" % tuple(integ) if integ else "", "pc_durata": pc[10],
		"pc_data": _csv_data(vf_grupa(r, "pc")),
	}
	for c in ("sis", "f", "pol", "sr", "fec", "mod", "ro", "pil", "inv", "bw", "crh", "crl", "gi", "tm", "hi", "mis",
			"plsm", "plsc", "plp", "t2mi", "retea", "nsv"):
		val[c] = tp.get(c, "")
	return [_csv_val(val[c]) for c in COLOANE_CSV]


# ---------------------------------------------------------------- file system, day counter, thread

class SistemFisiere(object):
	"""Database file operations, in one place (probes replace them to note the order)."""

	def deschide_citire(self, cale):
		return open(cale, "rb")

	def marime_deschis(self, f):
		return os.fstat(f.fileno()).st_size

	def deschide_import(self, cale):
		"""A file from outside (stick, web): only regular file. O_NONBLOCK: a FIFO does not block opening; O_NOFOLLOW:
		a symbolic link is not followed. Anything other than a regular file = OSError(EINVAL)."""
		fl = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
		fd = os.open(cale, fl)
		try:
			if not stat.S_ISREG(os.fstat(fd).st_mode):
				raise OSError(errno.EINVAL, "nu e un fisier obisnuit", cale)
			f = os.fdopen(fd, "rb")
		except BaseException:
			os.close(fd)
			raise
		return f

	def deschide_scriere(self, cale):
		return open(cale, "w", encoding="utf-8", newline="\n")

	def fsync(self, f):
		f.flush()
		os.fsync(f.fileno())

	def link(self, sursa, tinta):
		os.link(sursa, tinta)

	def replace(self, sursa, tinta):
		os.replace(sursa, tinta)

	def rename(self, sursa, tinta):
		os.rename(sursa, tinta)

	def remove(self, cale):
		os.remove(cale)

	def exista(self, cale):
		return os.path.exists(cale)

	def isdir(self, cale):
		return os.path.isdir(cale)

	def listdir(self, dosar):
		return os.listdir(dosar)

	def fsync_dosar(self, dosar):
		"""The new name reaches the flash only with fsync on the folder; where not possible (Windows), nothing."""
		try:
			fd = os.open(dosar or ".", os.O_RDONLY)
		except (OSError, AttributeError):
			return False
		try:
			os.fsync(fd)
			return True
		except OSError:
			return False
		finally:
			os.close(fd)


class ContorZi(object):
	"""Database writes in the current day: "YYYYMMDD byte writes" in a file in RAM (survives interface
	restart); without file (path None or error), only in memory."""

	def __init__(self, cale=CALE_CONTOR):
		self.cale = cale
		self._zi, self._scrieri, self._octeti = "", 0, 0
		# add runs on the write thread, reads on the interface thread
		self._lacat = threading.Lock()

	def _din_fisier(self):
		if not self.cale:
			return
		try:
			with open(self.cale, "r") as f:
				parti = f.read(64).split()
			if len(parti) == 3 and len(parti[0]) == 8 and parti[0].isdigit():
				self._zi, self._scrieri, self._octeti = parti[0], int(parti[1]), int(parti[2])
		except (IOError, OSError, ValueError):
			pass

	def _citeste(self, zi):
		if self._zi != zi:
			self._din_fisier()
		if self._zi != zi:
			return 0, 0
		return self._scrieri, self._octeti

	def citeste(self, zi):
		"""-> (writes, bytes) on day `zi`."""
		with self._lacat:
			return self._citeste(zi)

	def adauga(self, zi, octeti):
		with self._lacat:
			scrieri, total = self._citeste(zi)
			self._zi, self._scrieri, self._octeti = zi, scrieri + 1, total + octeti
			if self.cale:
				try:
					with open(self.cale, "w") as f:
						f.write("%s %d %d\n" % (self._zi, self._scrieri, self._octeti))
				except (IOError, OSError):
					pass
			return self._scrieri, self._octeti


def _fir_implicit(functie):
	t = threading.Thread(target=functie, name="HdsBazaCanale")
	t.daemon = True
	t.start()
	return t


def _fir_citire_implicit(functie):
	"""Pre-read thread (preload), with its name: the watchdog names it when holding the Python lock."""
	t = threading.Thread(target=functie, name="HdsBazaCanaleCitire")
	t.daemon = True
	t.start()
	return t


def _citire_pe_loc(functie):
	"""Instead of the read thread, when the caller brings its own write thread (probes): read on the spot, no thread."""
	functie()
	return None


def _semn_fisier(cale):
	"""(size, mtime_ns) or None when the file cannot be seen: is the file read on the thread the same as the current one?"""
	try:
		s = os.stat(cale)
	except (IOError, OSError, ValueError):
		return None
	return (s.st_size, getattr(s, "st_mtime_ns", int(s.st_mtime * 1e9)))


class _Citire(object):
	"""Result of reading a file: status "missing", "unread", "large" or "read"."""

	def __init__(self, stare, detaliu=None):
		self.stare = stare
		self.detaliu = detaliu
		self.antet = None
		self.c = {}
		self.t = {}
		self.altele = []
		self.rele = []
		self.date = 0
		self.sfarsit = None
		self.dupa_sfarsit = False

	@property
	def intreg(self):
		return self.stare == "citit" and self.antet is not None and self.sfarsit is not None and \
			not self.dupa_sfarsit and self.sfarsit == self.date


def _antet_valid(linie):
	if not linie.startswith("{") or len(linie) > RAND_CITIT:
		return None
	a = _loads(linie)
	if not isinstance(a, dict) or a.get("fel") != FEL:
		return None
	v = a.get("v")
	if isinstance(v, bool) or not isinstance(v, int):
		return None
	return a


def _semn_viu(antet):
	"""Which live file a changes file belongs to: values from its header."""
	semn = [antet.get(x) for x in ("scris", "canale", "transpondere")]
	return semn if all(isinstance(x, int) for x in semn) else None


def _linii_marginite(f, stare):
	"""Lines of an open binary file, as text: at most MAX_CITIT bytes in total (over: state["large"] = True and done)
	and at most RAND_CITIT + 2 bytes kept for a line; from a longer line only the beginning comes out (which is
	rejected at merge, being over RAND_CITIT), and the rest is skipped."""
	citit = 0
	sare = False
	while True:
		b = f.readline(RAND_CITIT + 2)
		if not b:
			return
		citit += len(b)
		if citit > MAX_CITIT:
			stare["mare"] = True
			return
		intreg = b.endswith(b"\n")
		if sare:
			sare = not intreg
			continue
		if not intreg and len(b) >= RAND_CITIT + 2:
			sare = True
		yield b.decode("utf-8", "replace")


def _numar_sfarsit(linie):
	o = _loads(linie) if len(linie) <= RAND_CITIT else None
	n = o.get("sfarsit") if isinstance(o, dict) else None
	return n if isinstance(n, int) and not isinstance(n, bool) and n >= 0 else -1


# ---------------------------------------------------------------- base

# VIT1412A: counter of the changes of the chei_cu sets (versiune_chei_cu); one per process, so it never repeats
_GEN_CHEI_CU = [0]


class BazaCanale(object):
	"""Base class (see base()). All methods are called from the interface thread; only disk writing runs in
	the write thread, under a lock, on a snapshot taken beforehand (same for pre-reading, preload, and the
	backup key map, pregateste_rezerva, made from a copy of the key list)."""

	def __init__(self, cale=CALE, ceas=None, fs=None, contor=None, porneste_fir=None, jurnal=None, imagine="",
			porneste_citire=None):
		self.cale = cale
		self._ceas = ceas or time.time
		self._fs = fs or SistemFisiere()
		self._contor = contor if contor is not None else ContorZi()
		self._porneste_fir = porneste_fir or _fir_implicit
		self._jurnal = jurnal or _jurnal_implicit
		self._imagine = imagine
		self._lacat = threading.Lock()
		self._fir = None
		self._nr = 0
		self._incarcat = False
		self._goleste()
		self._stare, self._motiv = SCRIE, None
		self._erori = 0
		self._reincercari = 0
		self._ultima_incercare = 0
		self._viu_bun = False
		self._oprire = False
		# changes file only on the receiver's own database (like the external .bak); reading one is always possible
		self._cu_dif = cale == CALE
		self._ultima_scriere = 0
		self._incarcare_ms = 0.0
		self._ultima_scriere_reusita = 0
		# pre-read on thread (preload): None = not started, (thread, result) = started, False = used. When the caller brings
		# its own write thread (probes), the read is done on the spot, if it doesn't bring its own thread either
		self._porneste_citire = porneste_citire or (_fir_citire_implicit if porneste_fir is None else _citire_pe_loc)
		self._precitire = None
		self._incarcare_index = None

	def _goleste(self):
		self._c = {}
		self._t = {}
		self._altele = []
		self._octeti = 0
		self._antet = {}
		self._v_fisier = VERSIUNE
		self._sarite = set()
		self._rele_la_citire = 0
		self._vazut = {}
		self._vizionari = {}
		self._confirmat = {}
		self._sg = {}
		self._asteapta = {}
		self._chemari = 0
		self._schimbate = {}
		self._chei_cu = {}              # PRN0712A: fields -> (_all_version, version, key set) for chei_cu
		self._rezerva = None
		# Backup key map created on a thread (pregateste_rezerva): None or {"c": rows, "thread", "set", "map"}
		self._pregatire_rezerva = None
		# last search without map (_keys_on_backup): (r, rows, version, their count, found keys)
		self._cautare_rezerva = None
		self._lungi_notate = set()
		self.versiune = 0
		self.versiune_scrisa = 0
		self._versiune_toate = 0
		self._versiune_grupa = {}
		self._date_max = {}
		# rows changed since the live file was written: {("k"|"tp", key): version of the change}; those up to _dif_de_la are
		# already in the live file; _dif_tot = version of a change that does not fit in rows; _viu_semn = which live file
		self._dif = {}
		self._dif_de_la = -1
		self._dif_tot = -1
		self._viu_semn = None

	# ------------------------------------------------ status

	def stare_scriere(self):
		"""-> (state, reason): WRITE, NUMAI_CITIRE (with reason), STOPPED, POSTPONED."""
		return self._stare, self._motiv

	def murdar(self):
		return self.versiune != self.versiune_scrisa

	def descriere_stare(self):
		"""Write status text, for screen and web."""
		texte = {
			SCRIE: _("Baza canalelor: se scrie normal"),
			OPRIT: _("Baza canalelor: scrieri oprite până la repornirea interfeței"),
			AMANAT: _("Baza canalelor: scrieri amânate după erori, până la standby"),
		}
		motive = {
			NECITIT: _("Baza canalelor: numai citire (fișierul nu s-a putut citi)"),
			DEGRADAT: _("Baza canalelor: numai citire (fișier stricat, nu s-a putut pune deoparte)"),
			V_MAI_MARE: _("Baza canalelor: numai citire (scrisă de o versiune mai nouă a imaginii)"),
			PREA_MARE: _("Baza canalelor: numai citire (fișier prea mare)"),
			DOSAR_LIPSA: _("Baza canalelor: numai citire (dosarul lipsește)"),
		}
		if self._stare == NUMAI_CITIRE:
			return motive.get(self._motiv, motive[NECITIT])
		return texte.get(self._stare, texte[SCRIE])

	def _numai_citire(self, motiv, detaliu=""):
		"""The STOPPED status is not replaced (not even from the write thread): only interface restart exits it."""
		self._jurnal("numai citire: %s %s" % (motiv, detaliu))
		if self._stare != OPRIT:
			self._stare, self._motiv = NUMAI_CITIRE, motiv

	def opreste_scrierile(self):
		"""No writing until interface restart (before reset, flash, restore). Wait for background write
		at most ASTEPTARE_FIR_S."""
		self._stare, self._motiv = OPRIT, None
		fir = self._fir
		if fir is not None and fir.is_alive() and not self._citire_index_activa():
			fir.join(ASTEPTARE_FIR_S)
		self._jurnal("scrieri oprite")

	# ------------------------------------------------ reading

	def incarca(self):
		"""File reading (once; and only at the first request): only splitting into rows and keys, without parsing."""
		if self._incarcat:
			return self._stare
		self._incarcat = True
		self._ultima_scriere = self._ceas()
		inceput = time.time()
		try:
			self._incarca_disc()
		except Exception as e:
			# MemoryError, RecursionError or other unexpected crash: empty memory is not allowed to
			# overwrite the file, so read-only, like a failed read (retried)
			self._goleste()
			self._numai_citire(NECITIT, "%s: %s" % (type(e).__name__, e))
			self._ultima_incercare = self._ceas()
		self._incarcare_ms = (time.time() - inceput) * 1000.0
		self._jurnal("baza: %d randuri in %.0f ms" % (len(self._c) + len(self._t) + len(self._altele),
			self._incarcare_ms))
		return self._stare

	def preincarca(self):
		"""File reading on a thread, started early (Components/HdsCulegereCanale.Start, from channel list, before first
		screen): on 0.7.5 the first screen requesting the base held the interface thread 2,6-7 s in _read (watchdog,
		9 rows on SF8008 and Uno 4K SE). The thread only reads and splits rows into new _Read objects (live file and,
		only when missing or incomplete, .bak), without anything from the base memory; load(), also on the
		interface thread, waits for it (at most ASTEPTARE_CITIRE_S) and uses what was read, with the same determination
		as before. File changed in the meantime (size, mtime), thread crash or timeout = immediate read, as
		before. -> True if thread started."""
		if self._incarcat or self._precitire is not None:
			return False
		rezultat = {}
		bak = self.cale + ".bak"

		def lucreaza():
			inceput = time.time()
			try:
				citiri = {}
				semn = _semn_fisier(self.cale)
				r = self._citeste(self.cale, cedeaza=True)
				citiri[self.cale] = (semn, r)
				if r.stare == "lipseste" or (r.stare == "citit" and not r.intreg) or r.stare == "mare":
					semn = _semn_fisier(bak)
					citiri[bak] = (semn, self._citeste(bak, cedeaza=True))
				rezultat["citiri"] = citiri
				# The index reader can already hold the writer lock while joining this thread.
				if (self.cale == CALE and r.intreg and r.antet["v"] <= VERSIUNE and
						not os.path.islink(bak) and os.path.isfile(bak) and self._lacat.acquire(False)):
					try:
						if not self._incarcat and self._stare == SCRIE:
							self._pregateste_copia()
					finally:
						self._lacat.release()
			except BaseException as e:
				rezultat["eroare"] = "%s: %s" % (type(e).__name__, e)
			rezultat["ms"] = (time.time() - inceput) * 1000.0

		try:
			fir = self._porneste_citire(lucreaza)
		except Exception as e:
			self._jurnal("citirea pe fir nu a pornit: %s" % e)
			self._precitire = False
			return False
		self._precitire = (fir, rezultat)
		return True

	def _citiri_dinainte(self):
		"""{path: _Read} from thread reading, only once (retries read again from disk); only paths unchanged
		since the thread read them."""
		p = self._precitire
		if not p:
			return {}
		self._precitire = False
		fir, rezultat = p
		if fir is not None and fir.is_alive():
			fir.join(ASTEPTARE_CITIRE_S)
			if fir.is_alive():
				self._jurnal("citirea pe fir nu s-a terminat in %.0f s; citesc pe loc" % ASTEPTARE_CITIRE_S)
				return {}
		if "eroare" in rezultat or "citiri" not in rezultat:
			self._jurnal("citirea pe fir: %s; citesc pe loc" % rezultat.get("eroare", "fara rezultat"))
			return {}
		bune = {}
		for cale, (semn, r) in rezultat["citiri"].items():
			if _semn_fisier(cale) == semn:
				bune[cale] = r
			else:
				self._jurnal("%s s-a schimbat dupa citirea pe fir; il citesc din nou" % cale)
		self._jurnal("citirea pe fir: %.0f ms" % rezultat.get("ms", 0.0))
		return bune

	def _asigura(self):
		if not self._incarcat:
			self.incarca()

	def _dosar(self):
		return os.path.dirname(self.cale) or "."

	def _citeste(self, cale, cedeaza=False):
		"""yield=True (reading on thread): a pause of CEDEAZA_S every CEDEAZA_LA_RANDURI rows."""
		fs = self._fs
		try:
			f = fs.deschide_citire(cale)
		except (IOError, OSError) as e:
			if getattr(e, "errno", None) == errno.ENOENT:
				return _Citire("lipseste")
			return _Citire("necitit", str(e))
		r = _Citire("citit")
		try:
			try:
				marime = fs.marime_deschis(f)
			except (IOError, OSError, ValueError, AttributeError):
				marime = 0
			if marime > MAX_CITIT:
				return _Citire("mare", marime)
			prima = True
			citit = 0
			n = 0
			for b in f:
				citit += len(b)
				if citit > MAX_CITIT:
					return _Citire("mare", citit)
				if cedeaza:
					n += 1
					if n % CEDEAZA_LA_RANDURI == 0:
						time.sleep(CEDEAZA_S)
				linie = b.decode("utf-8", "replace").rstrip("\r\n")
				if prima:
					prima = False
					r.antet = _antet_valid(linie)
					if r.antet is not None:
						continue
				if not linie.strip():
					continue
				if linie.startswith('{"sfarsit":'):
					r.sfarsit = _numar_sfarsit(linie)
					continue
				if r.sfarsit is not None:
					r.dupa_sfarsit = True
				r.date += 1
				m = _RE_CHEIE_RAND.match(linie)
				if m:
					(r.c if m.group(1) == "k" else r.t)[m.group(2)] = linie
					continue
				if len(linie) > RAND_CITIT:
					# unparsed (json.loads on a MiB row would require tens of times its size); kept on write
					r.altele.append(linie)
					continue
				o = _loads(linie)
				if isinstance(o, dict) and isinstance(o.get("k"), str) and o["k"]:
					r.c[o["k"]] = linie
				elif isinstance(o, dict) and isinstance(o.get("tp"), str) and o["tp"]:
					r.t[o["tp"]] = linie
				elif isinstance(o, dict):
					r.altele.append(linie)
				else:
					r.rele.append(linie)
		except (IOError, OSError) as e:
			return _Citire("necitit", str(e))
		finally:
			f.close()
		return r

	def _foloseste(self, r, din):
		"""Read rows become database memory; rows that do not parse pass untouched among "others"."""
		if r.rele:
			r.altele.extend(r.rele)
			r.rele = []
		self._c, self._t = r.c, r.t
		self._chei_cu = {}              # PRN0712A (REV G15): read rows replace memory, therefore also chei_cu sets
		self._altele = list(r.altele)
		self._antet = dict(r.antet or {})
		self._rezerva = None
		v = self._antet.get("v", VERSIUNE)
		self._v_fisier = v if isinstance(v, int) and not isinstance(v, bool) else VERSIUNE
		self._octeti = sum(len(x) + 1 for x in self._c.values()) + sum(len(x) + 1 for x in self._t.values()) + \
			sum(len(x) + 1 for x in self._altele)
		if din:
			self._jurnal("folosesc %s" % din)

	def _citeste_dif(self):
		"""The changes file over the rows just read, when it belongs to this live file and is whole."""
		cale = self.cale + DIF
		if not self._fs.exista(cale):
			return
		r = self._citeste(cale)
		if not r.intreg or r.antet.get("dif") != self._viu_semn or not isinstance(r.antet.get("antet"), dict):
			self._jurnal("%s nu e al fisierului viu sau e taiat; nu il folosesc" % cale)
			return
		n = 0
		for fel, harta, randuri in (("tp", self._t, r.t), ("k", self._c, r.c)):
			for k, text in randuri.items():
				self._seteaza(harta, k, text)
				self._dif[(fel, k)] = 0
				n += 1
		for linie in r.altele:
			o = _loads(linie) or {}
			fel, k = o.get("fara"), o.get("cheie")
			if fel in ("k", "tp") and isinstance(k, str):
				self._sterge(self._c if fel == "k" else self._t, k)
				self._dif[(fel, k)] = 0
				n += 1
		self._antet.update(r.antet["antet"])
		self._chei_cu = {}
		self._jurnal("%d schimbari din %s" % (n, os.path.basename(cale)))

	def _pastreaza_bune(self, r):
		"""Truncated file: only rows that can be parsed remain, under RAND_CITIT (a long row cannot be verified without
		parsing, and the last row might be truncated); the rest are counted."""
		rele = len(r.rele)
		for harta in (r.c, r.t):
			for k in list(harta):
				if len(harta[k]) > RAND_CITIT or not isinstance(_loads(harta[k]), dict):
					del harta[k]
					rele += 1
		altele = []
		for linie in r.altele:
			if len(linie) <= RAND_CITIT and isinstance(_loads(linie), dict):
				altele.append(linie)
			else:
				rele += 1
		r.altele = altele
		r.rele = []
		self._rele_la_citire += rele

	def _incarca_disc(self):
		fs = self._fs
		if not fs.isdir(self._dosar()):
			self._numai_citire(DOSAR_LIPSA, self._dosar())
			return
		bak = self.cale + ".bak"
		citiri = self._citiri_dinainte()
		r = citiri.get(self.cale) or self._citeste(self.cale)
		if r.stare == "lipseste":
			rb = citiri.get(bak) or self._citeste(bak)
			if rb.intreg:
				self._foloseste(rb, ".bak (fisierul viu lipseste)")
				self._verifica_versiunea()
			self._viu_bun = False
		elif r.stare == "necitit":
			self._numai_citire(NECITIT, r.detaliu or "")
			self._ultima_incercare = self._ceas()
			return
		elif r.intreg:
			self._foloseste(r, None)
			self._viu_bun = True
			self._viu_semn = _semn_viu(r.antet)
			self._citeste_dif()
			self._verifica_versiunea()
		else:
			self._jurnal("%s %s" % (self.cale, "prea mare" if r.stare == "mare" else "taiat sau fara antet"))
			rb = citiri.get(bak) or self._citeste(bak)
			if rb.intreg:
				self._foloseste(rb, ".bak")
				self._viu_bun = False
				if not self._pune_deoparte(self.cale):
					self._numai_citire(DEGRADAT, "nu pot pune deoparte %s" % self.cale)
					return
				self._verifica_versiunea()
			elif r.stare == "mare":
				self._numai_citire(PREA_MARE, str(r.detaliu))
				return
			else:
				self._pastreaza_bune(r)
				self._foloseste(r, "randurile bune din fisierul taiat")
				# without good .bak: migration from old files and startup database are redone (merge completes only what
				# is missing, newer values remain)
				self._antet.pop("migrat", None)
				for x in CHEI_ANTET_PORNIRE:
					self._antet.pop(x, None)
				self._viu_bun = False
				if not self._pune_deoparte(self.cale):
					self._numai_citire(DEGRADAT, "nu pot pune deoparte %s" % self.cale)
					return
				self._verifica_versiunea()
				if self._stare == SCRIE:
					self.versiune += 1
					self._versiune_toate = self.versiune
		if self._stare == SCRIE:
			self._curata_temporare()

	def _verifica_versiunea(self):
		if self._v_fisier > VERSIUNE:
			self._numai_citire(V_MAI_MARE, "v=%d" % self._v_fisier)

	def _curata_temporare(self):
		baza = os.path.basename(self.cale)
		try:
			nume = self._fs.listdir(self._dosar())
		except (IOError, OSError):
			return
		for n in nume:
			if n.startswith((baza + ".nou.", baza + DIF + ".nou.")) or n == baza + ".bak.nou":
				try:
					self._fs.remove(os.path.join(self._dosar(), n))
				except (IOError, OSError):
					pass

	def _pune_deoparte(self, cale):
		"""Bad file becomes .corrupt-AAAALLZZ (at most MAX_STRICATE remain), without any writing: first a hard
		link, so the live file stays in place until the first write replaces it (a power failure before that
		finds the whole bad file at boot, from which good rows are taken again); only if linking fails,
		a rename."""
		fs = self._fs
		nume = "%s.stricat-%s" % (cale, _zi(self._ceas()))
		tinta, n = nume, 1
		while fs.exista(tinta):
			n += 1
			tinta = "%s-%d" % (nume, n)
		try:
			fs.link(cale, tinta)
		except (IOError, OSError, AttributeError, NotImplementedError) as e:
			self._jurnal("fara legatura pentru %s: %s; redenumesc" % (cale, e))
			try:
				fs.rename(cale, tinta)
			except (IOError, OSError) as e2:
				self._jurnal("nu pot redenumi %s: %s" % (cale, e2))
				return False
		self._jurnal("%s pus deoparte ca %s" % (cale, os.path.basename(tinta)))
		baza = os.path.basename(cale) + ".stricat-"

		def ordine(x):
			parti = x[len(baza):].split("-")
			return (parti[0], int(parti[1]) if len(parti) > 1 and parti[1].isdigit() else 1)
		try:
			stricate = sorted((x for x in fs.listdir(os.path.dirname(cale) or ".") if x.startswith(baza)), key=ordine)
		except (IOError, OSError):
			stricate = []
		for x in stricate[:-MAX_STRICATE] if len(stricate) > MAX_STRICATE else ():
			try:
				fs.remove(os.path.join(os.path.dirname(cale) or ".", x))
			except (IOError, OSError):
				pass
		return True

	def reincearca(self, acum=None):
		"""After a failed read: a new read, at most REINCERCARI_MAX, at least REINCERCARE_S. What was found in
		memory in the meantime is merged over the file. -> True if base exited read-only."""
		acum = self._ceas() if acum is None else acum
		if self._stare != NUMAI_CITIRE or self._motiv not in (NECITIT, DOSAR_LIPSA):
			return False
		if self._reincercari >= REINCERCARI_MAX or acum - self._ultima_incercare < REINCERCARE_S:
			return False
		self._reincercari += 1
		self._ultima_incercare = acum
		return self._citeste_din_nou()

	def _citeste_din_nou(self):
		"""A new read from read-only (unread, missing folder), with memory merged over it. If the read fails again (or throws),
		memory and status remain exactly as they were."""
		inainte = dict(self.__dict__)
		vechi_c, vechi_t, v0, vs0, schimbate0 = self._c, self._t, self.versiune, self.versiune_scrisa, self._schimbate
		pastrate = (self._vazut, self._vizionari, self._confirmat, self._sg)
		try:
			self._goleste()
			self._vazut, self._vizionari, self._confirmat, self._sg = pastrate
			self._stare, self._motiv = SCRIE, None
			self._incarca_disc()
			if self._stare == NUMAI_CITIRE and self._motiv in (NECITIT, DOSAR_LIPSA) and not self._c and not self._t:
				self.__dict__.clear()
				self.__dict__.update(inainte)
				return False
			degradat = self.versiune != 0
			self.versiune = v0 + 1
			self._versiune_toate = self.versiune
			self.versiune_scrisa = vs0 if degradat else self.versiune
			self._schimbate = dict(schimbate0)
			for k in self._c:
				self._schimbate[k] = self.versiune
			for k, text in vechi_c.items():
				self._uneste_text(k, text, False)
			for k, text in vechi_t.items():
				self._uneste_text(k, text, True)
		except Exception as e:
			self.__dict__.clear()
			self.__dict__.update(inainte)
			self._jurnal("citirea din nou a cazut: %s: %s" % (type(e).__name__, e))
			return False
		return self._stare != NUMAI_CITIRE

	def porneste_din_nou(self):
		"""From read-only, at user request. After a failed read (unread, missing folder) first a new read, without
		waiting; only if it fails again (or reason is different: higher v, too large, degraded) the live file is set
		aside as .corrupt, and the database writes again from memory. -> True if it exited read-only."""
		self._asigura()
		if self._stare != NUMAI_CITIRE:
			return self._stare == SCRIE
		if self._motiv in (NECITIT, DOSAR_LIPSA):
			if self._citeste_din_nou():
				return True
			if self._stare != NUMAI_CITIRE:
				return self._stare == SCRIE
		if not self._fs.isdir(self._dosar()):
			return False
		if self._fs.exista(self.cale) and not self._pune_deoparte(self.cale):
			return False
		self._stare, self._motiv = SCRIE, None
		self._v_fisier = VERSIUNE
		self._viu_bun = False
		self.versiune += 1
		self._versiune_toate = self.versiune
		return True

	# ------------------------------------------------ unpacking

	def _desface(self, k, text, tot=True, tp=False):
		"""Text-row -> dict, or None (row over RAND_CITIT, row that doesn't parse, other key: counted as skipped).
		all=True (for a change): groups pass through curata_rand, so a strange value from disk does not reach the
		merge; all=False (for reading): row as is, without unknown keys when file is from a newer version."""
		if text is None:
			return None
		if len(text) > RAND_CITIT:
			self._sarite.add(k)
			return None
		rec = _loads(text)
		if not isinstance(rec, dict) or rec.get("tp" if tp else "k") != k:
			self._sarite.add(k)
			return None
		if tot:
			return curata_rand(rec, tp)
		if self._v_fisier > VERSIUNE:
			stiute = _CHEI_TP if tp else _CHEI_CANAL
			rec = dict((c, v) for c, v in rec.items() if c in stiute)
		return rec

	def _lung(self, harta, k):
		"""Row of k is over RAND_CITIT: skipped on read and kept untouched, so no new value replaces it
		(a log line, one date per key)."""
		text = harta.get(k)
		if text is None or len(text) <= RAND_CITIT:
			return False
		if k not in self._lungi_notate:
			self._lungi_notate.add(k)
			self._jurnal("rand %s de %d o, peste %d: pastrat neatins, valorile noi pentru el nu se scriu" % (k,
				len(text), RAND_CITIT))
		return True

	def fotografie_index(self):
		"""Immutable text rows; called only by the owner of the database."""
		self._asigura()
		return (self._v_fisier, MappingProxyType(self._c.copy()))

	def _citire_index_activa(self):
		"""A cold reader owns recovery too; never wait for it on the owner thread."""
		return self._incarcare_index is not None and not self._incarcare_index[0].is_set()

	def pregateste_index(self):
		"""Cold initialization on a private worker; publish memory only on the owner."""
		if self._incarcat and self._incarcare_index is None:
			return
		if self._incarcare_index is None:
			# Do not replace an outstanding writer in the shared thread registry.
			while self._fir is not None and self._fir.is_alive():
				yield
			jurnal, gata = [], threading.Event()
			# The private database owns all loading and recovery work, including filesystem errors.
			acum = self._ceas()
			privata = BazaCanale(cale=self.cale, ceas=lambda: acum, fs=self._fs,
				jurnal=jurnal.append, imagine=self._imagine)
			privata._precitire = self._precitire
			lacat = self._lacat
			def incarca():
				try:
					# Recovery cleanup cannot overlap a writer that started during this read.
					with lacat:
						privata.incarca()
				finally:
					gata.set()
			fir = threading.Thread(target=incarca, name='HdsBazaIndexCitire')
			fir.daemon = True
			vechi_fir = self._fir
			self._fir = fir
			self._incarcare_index = (gata, privata, jurnal)
			try:
				fir.start()
			except BaseException:
				self._fir = vechi_fir
				self._incarcare_index = None
				raise
		gata, privata, jurnal = self._incarcare_index
		while not gata.wait(0.001):
			yield
		if self._stare == OPRIT or self._oprire:
			self._incarcare_index = None
			raise RuntimeError(_('Baza canalelor s-a schimbat în timpul pregătirii indexului.'))
		if not self._incarcat:
			# Preserve live runtime objects, writer state and configuration.
			for a in ('_c', '_t', '_altele', '_octeti', '_antet', '_v_fisier', '_sarite',
					'_rele_la_citire', '_viu_bun', '_stare', '_motiv', '_ultima_incercare',
					'_incarcare_ms', '_ultima_scriere', 'versiune', 'versiune_scrisa',
					'_versiune_toate', '_versiune_grupa', '_incarcat', '_precitire',
					'_dif', '_dif_de_la', '_dif_tot', '_viu_semn'):
				setattr(self, a, getattr(privata, a))
			for text in jurnal:
				self._jurnal(text)
		self._incarcare_index = None

	def cauta(self, ref_sau_cheie, rezerva=False):
		"""Parsed channel row (a copy), or None. reserve=True:
		in the base, another row with the same backup key (onid:tsid:sid@pos) is searched; if there is only one
		(besides k), it is the old row of this channel, left under another key after a rescan on another frequency,
		and it is merged immediately under k (newer group wins, like at uneste_grupa), and the old row is
		gone; on disk at next write. Also done when k already has a row. Caller contract: reserve=True only when
		lamedb has a single channel on k's backup key (counted by caller over the whole lamedb); otherwise merging would
		break the row of a real channel. Without backup key map (set by boot base merge, pregateste_rezerva) only
		k's backup key is searched (_candidate_at)."""
		k = cheie(ref_sau_cheie)
		if k is None:
			return None
		self._asigura()
		if rezerva:
			self._uneste_rezerva(k)
		text = self._c.get(k)
		return self._desface(k, text, tot=False) if text is not None else None

	def _uneste_rezerva(self, k):
		vechi = self._candidat_rezerva(k)
		if vechi is None or self._lung(self._c, vechi) or self._lung(self._c, k):
			return False
		strain = self._desface(vechi, self._c.get(vechi))
		if strain is None:
			return False
		strain["k"] = k
		local = self._desface(k, self._c.get(k)) if k in self._c else None
		rec, _schimbat = self._uneste_rec(local, strain, self._ceas())
		self._sterge(self._c, vechi)
		self._seteaza(self._c, k, rand_canal(rec, self._jurnal))
		self._schimba(k)
		self._schimbate[vechi] = self.versiune
		self._jurnal("cheie de rezerva: %s mutat la %s (unit)" % (vechi, k))
		return True

	def _harta_rezerva(self):
		if self._rezerva is None:
			self._rezerva = {}
			for x in self._c:
				self._rezerva_adauga(x)
		return self._rezerva

	def _rezerva_adauga(self, x):
		"""Map: backup key -> channel key (text) or, for multiple channels, a tuple of keys."""
		_harta_rezerva_adauga(self._rezerva, x)

	def pregateste_rezerva(self, porneste_fir=None):
		"""Backup key map (the one made by _map_reserve at first candidat_rezerva or search(..., reserve=True)),
		made on a thread: boot base merge (Components/HdsBazaPornire.Merge) no longer holds the interface thread
		while going through all base rows (seconds on a receiver with a large base). Called from the interface
		thread, multiple times, without waiting: first call takes current key list and starts thread; a call after
		thread completion puts map into use, updated to current keys (removed gone ones, added ones appeared in
		between, with set operations), so exactly the current key map. A base re-read in the meantime (different row
		dictionary) starts thread again; map made in the meantime on the spot (a collection note) wins. porneste_fir
		None, thread that doesn't start or crashes: map on the spot, as before. -> True when map is ready."""
		self._asigura()
		if self._rezerva is not None:
			self._pregatire_rezerva = None
			return True
		if porneste_fir is None:
			self._harta_rezerva()
			return True
		p = self._pregatire_rezerva
		if p is None or p["c"] is not self._c:
			chei = list(self._c)
			p = {"c": self._c}

			def lucreaza():
				try:
					p["multime"] = frozenset(chei)
					p["harta"] = harta_rezerva_din(chei, cedeaza=True)
				except BaseException as e:
					p["eroare"] = "%s: %s" % (type(e).__name__, e)
			self._pregatire_rezerva = p
			try:
				p["fir"] = porneste_fir(lucreaza)
			except Exception as e:
				p["eroare"] = "firul nu a pornit: %s" % e
		fir = p.get("fir")
		if fir is not None and fir.is_alive():
			return False
		self._pregatire_rezerva = None
		if "harta" not in p or "multime" not in p:
			self._jurnal("harta cheilor de rezerva pe fir: %s; o fac pe loc" % p.get("eroare", "fara rezultat"))
			self._harta_rezerva()
			return True
		self._rezerva = p["harta"]
		for x in p["multime"].difference(self._c):
			self._rezerva_scoate(x)
		for x in self._c.keys() - p["multime"]:
			self._rezerva_adauga(x)
		return True

	def _chei_pe_rezerva(self, r):
		"""Keys of rows with backup key r, searched without map: an expression over all joined keys (a pass in C) chooses
		keys with same sid, tsid and onid (in hex, any letters, with leading zeros: everything cheie_rezerva receives), and
		cheie_rezerva confirms them (position). Same answer as map, without making it."""
		try:
			parti, _poz = r.split("@", 1)
			onid, tsid, sid = [int(x, 16) for x in parti.split(":")]
		except (ValueError, AttributeError):
			return []

		def cifre(v):
			return "".join("[%s%s]" % (c, c.upper()) if c.isalpha() else c for c in "%x" % v)
		# same question twice in a row (_key: candidat_rezerva, then search with reserve=True), without any base
		# change between them: previous answer
		semn = (r, self._c, self.versiune, len(self._c))
		tinut = self._cautare_rezerva
		if tinut is not None and tinut[0] == semn[0] and tinut[1] is semn[1] and tinut[2:4] == semn[2:]:
			return list(tinut[4])
		# \n at the beginning: search jumps from row to row (memchr), does not try every byte
		model = re.compile("\n(0*%s:[0-9a-fA-F]{1,8}:0*%s:0*%s)(?=\n|$)" % (cifre(sid), cifre(tsid), cifre(onid)))
		rez = [x for x in model.findall("\n" + "\n".join(self._c)) if cheie_rezerva(x) == r]
		self._cautare_rezerva = semn + (tuple(rez),)
		return rez

	def _rezerva_scoate(self, x):
		r = cheie_rezerva(x)
		e = self._rezerva.get(r) if r is not None else None
		if e is None:
			return
		rest = tuple(y for y in ((e,) if isinstance(e, str) else e) if y != x)
		if not rest:
			del self._rezerva[r]
		else:
			self._rezerva[r] = rest[0] if len(rest) == 1 else rest

	def _candidat_rezerva(self, k):
		"""The only other row with the same backup key as k, or None (none or multiple: cannot guess)."""
		r = cheie_rezerva(k)
		if r is None:
			return None
		return self._candidat_pe(k, r)

	def _candidat_pe(self, k, r):
		"""The only other row with backup key r: from the map when it exists (put by startup database merge, then kept up to date),
		otherwise searched only for r (_keys_on_backup), without making it on the interface thread (on 0.7.6 the first collection note
		on a channel without a row made the map over the whole database: 6.8 s on a u57 with 8615 rows). Same answer."""
		if self._rezerva is None:
			alte = [x for x in self._chei_pe_rezerva(r) if x != k]
			return alte[0] if len(alte) == 1 else None
		e = self._rezerva.get(r)
		if e is None:
			return None
		alte = [x for x in ((e,) if isinstance(e, str) else e) if x != k and x in self._c]
		return alte[0] if len(alte) == 1 else None

	def candidat_rezerva_cunoscut(self, k, rezerva):
		"""candidat_rezerva for a key already in base form (key(k) == k, like keys in lamedb), with its backup key already
		calculated (cheie_rezerva(k)): boot base merge calls it on thousands of keys, without recalculating them on the
		interface thread."""
		self._asigura()
		return self._candidat_pe(k, rezerva)

	def candidat_rezerva(self, ref_sau_cheie):
		"""Key of the only other row in the database with the same backup key as this channel, or None (none or
		multiple). Changes nothing; without the backup key map only this key is searched (_candidate_on)."""
		k = cheie(ref_sau_cheie)
		if k is None:
			return None
		self._asigura()
		return self._candidat_rezerva(k)

	def contine(self, ref_sau_cheie):
		"""Does the channel have a row in the database? Without parsing."""
		k = cheie(ref_sau_cheie)
		if k is None:
			return False
		self._asigura()
		return k in self._c

	def chei_cu(self, campuri):
		"""Keys of channels whose text-row has one of the given fields (e.g., ("vd",) or ("a", "d", "x", "tt")),
		without parsing. It is a broad choice: "vf" has the same group names, so the caller parses and verifies."""
		self._asigura()
		campuri = tuple(campuri)
		semne = tuple('"%s":' % c for c in campuri)
		# PRN0712A (ZGEMMA H8.2H Plus .132, large list): HdsVarianteCanal._known requests ("vd",) at every key
		# after a zap (new measurement changes group version), and searching over all rows held the interface thread 3,8
		# s. Set is remembered on fields: after a change only rows changed since then are checked
		# (schimbate_din); after a change of all (_all_version: read, merge, truncate) it searches over all again.
		# Order of rows remains. Signs (memory, versions) are taken BEFORE search: a change or clear coming from
		# another thread during it does not leave an old set with the new sign (REV-PRN0712A G15).
		chei = self._tinut_chei_cu(campuri)[2]
		return [k for k in list(self._c) if k in chei]

	def versiune_chei_cu(self, campuri):
		"""VIT1412A (adapted on the PRN0712A memory by UNR1712C): a number that changes only when the set of
		chei_cu(campuri) changes (a key added or removed). HdsVarianteCanal._stiute rebuilds its set only then, not after
		every change of the base (versiune_grupe grows also when only the values of an already measured channel change)."""
		return self._tinut_chei_cu(campuri)[3]

	def _tinut_chei_cu(self, campuri):
		"""The PRN0712A memory of chei_cu, brought up to date: (_versiune_toate, versiune, set of keys, generation)."""
		self._asigura()
		campuri = tuple(campuri)
		semne = tuple('"%s":' % c for c in campuri)
		# PRN0712A (ZGEMMA H8.2H Plus .132, large list): HdsVarianteCanal._known requests ("vd",) at every key
		# after a zap (new measurement changes group version), and searching over all rows held the interface thread 3,8
		# s. Set is remembered on fields: after a change only rows changed since then are checked
		# (schimbate_din); after a change of all (_all_version: read, merge, truncate) it searches over all again.
		# Order of rows remains. Signs (memory, versions) are taken BEFORE search: a change or clear coming from
		# another thread during it does not leave an old set with the new sign (REV-PRN0712A G15).
		memorie, vt, v = self._chei_cu, self._versiune_toate, self.versiune
		tinut = memorie.get(campuri)
		if tinut is not None and tinut[0] == vt and tinut[1] == v:
			return tinut
		if tinut is not None and tinut[0] == vt:
			chei = set(tinut[2])
			for k in self.schimbate_din(tinut[1]):
				text = self._c.get(k)
				if text is not None and any(s in text for s in semne):
					chei.add(k)
				else:
					chei.discard(k)
		else:
			chei = set(k for k, text in list(self._c.items()) if any(s in text for s in semne))
		# VIT1412A: the generation moves only when the set itself changed (new memory, key in or out).
		if tinut is not None and len(tinut) > 3 and chei == tinut[2]:
			gen = tinut[3]
		else:
			_GEN_CHEI_CU[0] += 1
			gen = _GEN_CHEI_CU[0]
		tinut = (vt, v, chei, gen)
		memorie[campuri] = tinut
		return tinut

	def seteaza_imagine(self, imagine):
		"""Image version written in header at next write."""
		if isinstance(imagine, str) and imagine:
			self._imagine = imagine[:32]

	def data_max_grupe(self, grupe):
		"""Newest date (seconds; 0 if none valid) from "vf" of given groups, on all channels, searched in
		text-rows without parsing; held until next change of those groups (versiune_grupe)."""
		self._asigura()
		grupe = tuple(grupe)
		v = self.versiune_grupe(grupe)
		tinut = self._date_max.get(grupe)
		if tinut is not None and tinut[0] == v:
			return tinut[1]
		acum = self._ceas()
		re_grupa = re.compile(r'"(?:%s)":\[(\d{1,16})[,\]]' % "|".join(re.escape(g) for g in grupe))
		m = 0
		for text in list(self._c.values()):
			vf = _RE_OBIECT_VF.search(text)
			for d in re_grupa.findall(vf.group(1)) if vf else ():
				d = int(d)
				if d > m and data_valida(d, acum):
					m = d
		self._date_max[grupe] = (v, m)
		return m

	def transponder(self, ref_sau_cheie_tp):
		"""Parsed transponder row (key "ns:tsid:onid" or a channel's key), or None."""
		k = cheie_tp(ref_sau_cheie_tp) if isinstance(ref_sau_cheie_tp, str) and \
			ref_sau_cheie_tp.count(":") == 2 else cheie_tp_din_cheie(cheie(ref_sau_cheie_tp))
		if k is None:
			return None
		self._asigura()
		return self._desface(k, self._t.get(k), tot=False, tp=True)

	def stare(self, rec, grupa):
		"""(date, source, type) of a group, with the newest date between "vf" and confirmation from memory; or None."""
		vf = vf_grupa(rec, grupa)
		if vf is None:
			return None
		k = (rec or {}).get("k")
		conf = self._confirmat.get(k, {}).get(grupa) if k else None
		if conf and conf[0] > vf[0]:
			return conf
		return vf

	def toate(self):
		"""Iterator (key, parsed row) on channels, row by row (no intermediate list of parsed rows)."""
		self._asigura()
		for k in list(self._c):
			rec = self._desface(k, self._c.get(k), tot=False)
			if rec is not None:
				yield k, rec

	def toate_tp(self):
		self._asigura()
		for k in list(self._t):
			rec = self._desface(k, self._t.get(k), tot=False, tp=True)
			if rec is not None:
				yield k, rec

	def schimbate_din(self, versiune):
		"""Keys of channels changed after `versiune` (for index rebuilding in chunks)."""
		# list(): chei_cu calls it from other threads too, and the interface thread can add a key during the pass (REV-PRN0712A G14)
		return set(k for k, v in list(self._schimbate.items()) if v > versiune)

	def vazut(self, ref_sau_cheie, cand=None):
		"""Last viewing, only in memory (does not dirty the database)."""
		k = cheie(ref_sau_cheie)
		if k:
			self._vazut[k] = self._ceas() if cand is None else cand
			self._vizionari[k] = self._vizionari.get(k, 0) + 1

	def vazut_la(self, ref_sau_cheie):
		return self._vazut.get(cheie(ref_sau_cheie))

	def confirma(self, ref_sau_cheie, grupa, cand=None, sursa="v", fel=FEL_NORMAL):
		"""Live value is equal to the one in the database: new date only in memory; enters "vf" at next write,
		with its type (an approximate date, e.g., of a previous file, remains approximate)."""
		k = cheie(ref_sau_cheie)
		if not k or sursa not in SURSE_CU_DATA:
			return
		cand = self._ceas() if cand is None else cand
		if not data_valida(cand, self._ceas()):
			return
		if fel not in (FEL_NORMAL, FEL_APROXIMATIV, FEL_PORNIRE, FEL_IMPORT) or isinstance(fel, bool):
			fel = FEL_NORMAL
		c = self._confirmat.setdefault(k, {})
		nou = (int(cand), sursa, fel)
		vechi = c.get(grupa)
		# newer date wins; at the same date, the exact one beats the approximate one
		if vechi is None or (nou[0], nou[2] != FEL_APROXIMATIV) > (vechi[0], vechi[2] != FEL_APROXIMATIV):
			c[grupa] = nou

	# ------------------------------------------------ change

	def _schimba(self, k=None, grupe=None):
		"""A content change: version increases. `grupe`: affected channel groups (for versiune_grupe); None
		= any (rows read, merged, moved, truncated or removed); () = none (header, transponders)."""
		self.versiune += 1
		if k is not None:
			self._schimbate[k] = self.versiune
		if grupe is None:
			self._versiune_toate = self.versiune
		else:
			for g in grupe:
				self._versiune_grupa[g] = self.versiune

	def versiune_grupe(self, grupe):
		"""Database version at the last change that could affect one of the given groups: for adapter views and for
		search index (an access change does not rebuild tracks of all channels). Does not decrease and does not pass
		version."""
		v = self._versiune_toate
		for g in grupe:
			v = max(v, self._versiune_grupa.get(g, 0))
		return v

	def _seteaza(self, harta, k, text):
		vechi = harta.get(k)
		if vechi is not None:
			self._octeti -= len(vechi) + 1
		elif harta is self._c and self._rezerva is not None:
			self._rezerva_adauga(k)
		harta[k] = text
		self._dif["k" if harta is self._c else "tp", k] = self.versiune + 1
		self._octeti += len(text) + 1
		self._sarite.discard(k)

	def _sterge(self, harta, k):
		text = harta.pop(k, None)
		if text is not None:
			self._octeti -= len(text) + 1
			self._dif["k" if harta is self._c else "tp", k] = self.versiune + 1
			if harta is self._c:
				if self._rezerva is not None:
					self._rezerva_scoate(k)
				self._vazut.pop(k, None)
				self._confirmat.pop(k, None)
				self._sg.pop(k, None)
		return text is not None

	def actualizeaza(self, ref_sau_cheie, grupe, sursa, cand=None, fel=FEL_NORMAL):
		"""Values found for a channel: {group: value}. Declared (source "l") is received only for sv; "c" and "o"
		are not written to channel. `fel` = FEL_APROXIMATIV for an approximate date (e.g. file date). A
		row that doesn't parse (bad JSON, under RAND_CITIT) is replaced by new values; a row over RAND_CITIT
		remains untouched and new values for it are not written. Signal (sg) never dirties the
		base. -> True if content changed (base dirty)."""
		k = cheie(ref_sau_cheie)
		if k is None or sursa not in SURSE or sursa in ("c", "o") or not isinstance(grupe, dict):
			return False
		if fel not in (FEL_NORMAL, FEL_APROXIMATIV, FEL_PORNIRE, FEL_IMPORT) or isinstance(fel, bool):
			return False
		self._asigura()
		if self._lung(self._c, k):
			return False
		acum = self._ceas()
		cand = acum if cand is None else cand
		vf_nou = (_data_stocata(cand, acum), sursa, fel)
		text = self._c.get(k)
		rec = self._desface(k, text) if text is not None else None
		if rec is None:
			rec = {"k": k}
		schimbate = []
		for grupa, valoare in grupe.items():
			if grupa not in GRUPE_CANAL or (sursa == "l" and grupa != "sv"):
				continue
			val = curata_grupa(grupa, valoare)
			if val is None:
				continue
			if grupa == "sg":
				self._sg_nou(k, rec, val, vf_nou)
				continue
			if self._grupa_noua(k, rec, grupa, val, vf_nou, acum):
				schimbate.append(grupa)
		if schimbate:
			taiat = []

			def jurnal(t):
				taiat.append(t)
				self._jurnal(t)
			nou = rand_canal(rec, jurnal)
			if nou == text:
				return False
			self._seteaza(self._c, k, nou)
			# a row truncated under RAND_SCRIS can lose other groups than the changed ones
			self._schimba(k, None if taiat else schimbate)
		return bool(schimbate)

	def _vechime_depasita(self, vf, acum):
		t = treapta(vf, acum)
		return t[1] is None or acum - t[1] > PROASPAT_S

	def _merita_scris(self, vechi_vf, nou_vf, acum):
		"""Same content, different date: written only when step or date accuracy changes, or when group verified
		from disk is older than PROASPAT_S; otherwise it's a confirmation (only in memory)."""
		if nou_vf == vechi_vf:
			return False
		# a startup value confirmed by the receiver becomes its own: it is written (once per group), so a
		# newer startup database cannot replace it
		if de_pornire(vechi_vf) != de_pornire(nou_vf):
			return True
		t_vechi, t_nou = treapta(vechi_vf, acum), treapta(nou_vf, acum)
		if (t_vechi[0], t_vechi[2]) != (t_nou[0], t_nou[2]):
			return True
		return nou_vf[1] in SURSE_CU_DATA and self._vechime_depasita(vechi_vf, acum)

	def _grupa_noua(self, k, rec, grupa, val, vf_nou, acum):
		vechi_val = valoare_grupa(rec, grupa)
		vechi_vf = vf_grupa(rec, grupa)
		if _necunoscut(grupa, vechi_val) or vechi_vf is None:
			_pune_grupa(rec, grupa, val, vf_nou)
			self._asteapta.pop(k, None)
			return True
		rez_val, rez_vf = uneste_grupa((vechi_val, vechi_vf), (val, vf_nou), acum, grupa)
		if rez_val == vechi_val:
			if rez_vf == vechi_vf:
				if grupa == "vd":
					self._asteapta.pop(k, None)
				if vf_nou[1] in SURSE_CU_DATA and treapta(vf_nou, acum)[1] is not None and \
						_completeaza(grupa, val, vechi_val) == vechi_val:
					self.confirma(k, grupa, vf_nou[0], vf_nou[1], vf_nou[2])
				return False
			if self._merita_scris(vechi_vf, rez_vf, acum):
				_pune_grupa(rec, grupa, rez_val, rez_vf)
				if grupa == "vd":
					self._asteapta.pop(k, None)
				return True
			if grupa == "vd":
				self._asteapta.pop(k, None)
			self.confirma(k, grupa, rez_vf[0], rez_vf[1], rez_vf[2])
			return False
		# the two viewings are of the collection at viewing; a value with another type of date (migration from previous files,
		# single read) does not have a second viewing, so it would be lost. Over a value from the startup database (found
		# on another receiver) the first viewing arrives.
		if grupa == "vd" and rez_vf == vf_tuplu(vf_nou) and vf_nou[2] == FEL_NORMAL and \
				not de_pornire(vechi_vf) and self._numai_volatile(vechi_val, rez_val):
			if not self._a_doua_vizionare(k, rez_val):
				return False
		elif grupa == "vd":
			self._asteapta.pop(k, None)
		_pune_grupa(rec, grupa, rez_val, rez_vf)
		return True

	@staticmethod
	def _numai_volatile(vechi, nou):
		"""Differences are only in VD_VOLATILE fields (bandwidth, progressive, frames, gamma, aspect), and the old value
		of those fields was known."""
		dif = [i for i in range(len(nou)) if i >= len(vechi) or vechi[i] != nou[i]]
		return bool(dif) and all(i in VD_VOLATILE and i < len(vechi) and _stiut(vechi[i]) for i in dif)

	def _a_doua_vizionare(self, k, val):
		"""New values in VD_VOLATILE are written on the second consecutive viewing with the same values. One viewing
		= one call to channel seen(); without seen(), each call counts as a viewing."""
		volatile = tuple(val[i] for i in VD_VOLATILE)
		viz = self._vizionari.get(k)
		if viz is None:
			self._chemari += 1
			viz = ("chemare", self._chemari)
		asteapta = self._asteapta.get(k)
		if asteapta is None or asteapta[0] != volatile:
			self._asteapta[k] = (volatile, viz)
			return False
		if asteapta[1] == viz:
			return False
		self._asteapta.pop(k, None)
		return True

	def _sg_nou(self, k, rec, val, vf_nou):
		"""The signal never dirties the database (neither with a missing group nor an unset clock): the last value stays
		in memory and enters the queue (created then, if missing) at the next write, which happens anyway."""
		vechi_vf = vf_grupa(rec, "sg")
		if val == rec.get("sg") and vechi_vf is not None and vf_nou[0] <= vechi_vf[0]:
			self._sg.pop(k, None)
			return
		self._sg[k] = (val, vf_nou)

	def actualizeaza_tp(self, ref_sau_cheie_tp, valori, sursa, cand=None):
		"""Values of a transponder (flat dictionary of fields). "l": pr and dc; "v": only pr (frequency, polarization, SR,
		position where the signal was locked); "o": dc; "j" and "m": ms. -> True if the content has changed."""
		if isinstance(ref_sau_cheie_tp, str) and ref_sau_cheie_tp.count(":") == 2:
			k = cheie_tp(ref_sau_cheie_tp)
		else:
			k = cheie_tp_din_cheie(cheie(ref_sau_cheie_tp))
		grupe = {"l": ("pr", "dc"), "v": ("pr",), "o": ("dc",), "j": ("ms",), "m": ("ms",)}.get(sursa)
		if k is None or grupe is None or not isinstance(valori, dict):
			return False
		self._asigura()
		if self._lung(self._t, k):
			return False
		acum = self._ceas()
		cand = acum if cand is None else cand
		vf_nou = (_data_stocata(cand, acum), sursa, FEL_NORMAL)
		text = self._t.get(k)
		rec = self._desface(k, text, tp=True) if text is not None else None
		if rec is None:
			rec = {"tp": k}
		schimbat = False
		for grupa in grupe:
			val = curata_grupa(grupa, valori)
			if val is None:
				continue
			vechi_val, vechi_vf = valoare_grupa(rec, grupa), vf_grupa(rec, grupa)
			if vechi_vf is None or _necunoscut(grupa, vechi_val):
				_pune_grupa(rec, grupa, val, vf_nou)
				schimbat = True
				continue
			rez_val, rez_vf = uneste_grupa((vechi_val, vechi_vf), (val, vf_nou), acum, grupa)
			if rez_val != vechi_val or self._merita_scris(vechi_vf, rez_vf, acum):
				_pune_grupa(rec, grupa, rez_val, rez_vf)
				schimbat = True
		if schimbat:
			nou = rand_tp(rec)
			if nou == text:
				return False
			self._seteaza(self._t, k, nou)
			self._schimba(grupe=())
		return schimbat

	def uita(self, ref_sau_cheie=None):
		"""Removes a channel (or, without a key, the entire database) from memory; written to disk at the next write."""
		self._asigura()
		if ref_sau_cheie is None:
			if self._c or self._t or self._altele:
				chei = list(self._c)
				self._c, self._t, self._altele, self._octeti = {}, {}, [], 0
				self._chei_cu = {}
				self._rezerva = None
				self._vazut, self._confirmat, self._sg, self._asteapta = {}, {}, {}, {}
				self._dif, self._dif_tot = {}, self.versiune + 1
				self._schimba()
				for k in chei:
					self._schimbate[k] = self.versiune
				return True
			return False
		k = cheie(ref_sau_cheie)
		if k and self._sterge(self._c, k):
			self._schimba(k)
			return True
		return False

	# ------------------------------------------------ external merge

	def _uneste_rec(self, local, strain, acum, tp=False):
		"""Merge by groups; -> (queue, changed)."""
		rec = dict(local) if local else {("tp" if tp else "k"): strain.get("tp" if tp else "k")}
		if isinstance(rec.get("vf"), dict):
			rec["vf"] = dict(rec["vf"])
		schimbat = local is None
		for grupa in (GRUPE_TP if tp else GRUPE_CANAL):
			nv, nvf = valoare_grupa(strain, grupa), vf_grupa(strain, grupa)
			if nvf is None or _necunoscut(grupa, nv):
				continue
			vv, vvf = valoare_grupa(rec, grupa), vf_grupa(rec, grupa)
			vechi = (vv, vvf) if vvf is not None and not _necunoscut(grupa, vv) else None
			rez = uneste_grupa(vechi, (nv, nvf), acum, grupa)
			if rez is not None and (vechi is None or rez[0] != vv or rez[1] != vvf):
				_pune_grupa(rec, grupa, rez[0], rez[1])
				schimbat = True
		return rec, schimbat

	def _uneste_text(self, k, text, tp):
		"""A text-line from the old memory over the line read now (after a successful retry)."""
		acum = self._ceas()
		strain = self._desface(k, text, tp=tp)
		harta = self._t if tp else self._c
		if strain is None or self._lung(harta, k):
			return
		local = self._desface(k, harta.get(k), tp=tp) if k in harta else None
		rec, schimbat = self._uneste_rec(local, strain, acum, tp)
		if schimbat:
			self._seteaza(harta, k, rand_tp(rec) if tp else rand_canal(rec, self._jurnal))
			self._schimba(None if tp else k, () if tp else None)

	def _curata_strain(self, o, fel):
		"""A line coming from outside (import, restore, boot database), strictly verified by groups -> line or None."""
		tp = "tp" in o
		k = cheie_tp(o.get("tp")) if tp else cheie(o.get("k"))
		if k is None:
			return None
		acum = self._ceas()
		rec = {("tp" if tp else "k"): k}
		for grupa in (GRUPE_TP if tp else GRUPE_CANAL):
			if grupa == "sg":
				continue
			vf = vf_grupa(o, grupa)
			val = curata_grupa(grupa, valoare_grupa(o, grupa))
			if vf is None or val is None:
				continue
			if tp and vf[1] not in _SURSE_TP[grupa]:
				continue
			if not tp and (vf[1] in ("c", "o") or (vf[1] == "l" and grupa != "sv")):
				continue
			# A value coming from a boot database remains a boot value even during an import (copy of another receiver or this
			# one): otherwise, it would pass as being found by the receiver and a newer boot database would no longer replace it.
			vf = (_data_stocata(vf[0], acum), vf[1], FEL_PORNIRE if fel == FEL_IMPORT and vf[2] == FEL_PORNIRE else fel)
			_pune_grupa(rec, grupa, val, vf)
		if len(rec) == 1:
			return None
		return rec

	def _uneste_linii(self, linii, fel, chei_lamedb=None, tacut=False, buget=True):
		self._asigura()
		acum = self._ceas()
		adaugate = schimbate = respinse = 0
		tp_permise = None
		if chei_lamedb is not None:
			tp_permise = set(cheie_tp_din_cheie(x) for x in chei_lamedb)
		for linie in linii:
			linie = linie.strip()
			if not linie:
				continue
			if len(linie) > RAND_CITIT or not linie.isascii():
				respinse += 1
				continue
			o = _loads(linie)
			if not isinstance(o, dict):
				respinse += 1
				continue
			if o.get("fel") == FEL or "sfarsit" in o:
				continue
			if "k" not in o and "tp" not in o:
				respinse += 1
				continue
			rec = self._curata_strain(o, fel)
			if rec is None:
				respinse += 1
				continue
			tp = "tp" in rec
			k = rec["tp" if tp else "k"]
			if chei_lamedb is not None and (k not in tp_permise if tp else k not in chei_lamedb):
				continue
			harta = self._t if tp else self._c
			if self._lung(harta, k):
				continue
			local = self._desface(k, harta.get(k), tp=tp) if k in harta else None
			nou, schimbat = self._uneste_rec(local, rec, acum, tp)
			if schimbat:
				self._seteaza(harta, k, rand_tp(nou) if tp else rand_canal(nou, self._jurnal))
				self._schimba(None if tp else k, () if tp else None)
				if local is None:
					adaugate += 1
				else:
					schimbate += 1
		if buget:
			self._potriveste_bugetul()
		if not tacut:
			self._jurnal("unire (fel %d): %d adaugate, %d schimbate, %d respinse" % (fel, adaugate, schimbate, respinse))
		return adaugate, schimbate, respinse

	def uneste(self, text_jsonl, fel=FEL_IMPORT, chei_lamedb=None):
		"""Merging a base from outside (type 2 boot base, 3 import): on channel and group, newer value wins, so
		nothing newer is overwritten locally. With `chei_lamedb` only these channels enter (and
		their transponders). -> (added, changed, rejected)."""
		if not isinstance(text_jsonl, str) or len(text_jsonl) > MAX_CITIT:
			self._jurnal("unire refuzata: text prea mare sau gresit")
			return 0, 0, 1
		return self._uneste_linii(io.StringIO(text_jsonl), fel, chei_lamedb)

	def uneste_fisier(self, cale, fel=FEL_IMPORT, chei_lamedb=None):
		"""As it merges, reading file row by row: only a regular file (SistemFisiere.deschide_import), at most
		MAX_CITIT bytes counted on read (fstat size is not enough: a file that grows, or one that is not regular,
		has a different size than what is read) and rows of at most RAND_CITIT (rest of a longer row is skipped
		without being held in memory)."""
		try:
			f = self._fs.deschide_import(cale)
		except (IOError, OSError) as e:
			self._jurnal("unire: nu pot citi %s: %s" % (cale, e))
			return 0, 0, 0
		stare = {"mare": False}
		try:
			try:
				marime = self._fs.marime_deschis(f)
			except (IOError, OSError, ValueError, AttributeError):
				marime = 0
			if marime > MAX_CITIT:
				self._jurnal("unire refuzata: %s prea mare" % cale)
				return 0, 0, 1
			rez = self._uneste_linii(_linii_marginite(f, stare), fel, chei_lamedb)
		except (IOError, OSError) as e:
			self._jurnal("unire: citirea lui %s a cazut: %s" % (cale, e))
			return 0, 0, 0
		finally:
			f.close()
		if stare["mare"]:
			self._jurnal("unire: %s trece de %d octeti; restul nu s-a citit" % (cale, MAX_CITIT))
			return rez[0], rez[1], rez[2] + 1
		return rez

	# ------------------------------------------------ byte budget

	def _potriveste_bugetul(self):
		"""File under MAX_SCRIS: rows with the oldest date of the newest group leave (rows without date and those
		of unknown type first), until TINTA_SCOATERE from budget."""
		if self._octeti + 1024 <= MAX_SCRIS:
			return 0
		acum = self._ceas()
		tinta = int(MAX_SCRIS * TINTA_SCOATERE)
		ordine = []
		for i, text in enumerate(self._altele):
			ordine.append((-1, 2, i))
		for k, text in self._t.items():
			ordine.append((data_max_text(text, acum), 1, k))
		for k, text in self._c.items():
			ordine.append((data_max_text(text, acum), 0, k))
		ordine.sort(key=lambda x: (x[0], x[1]))
		scoase = 0
		scoase_altele = set()
		for _d, fel, k in ordine:
			if self._octeti + 1024 <= tinta:
				break
			if fel == 2:
				self._octeti -= len(self._altele[k]) + 1
				scoase_altele.add(k)
			elif fel == 1:
				self._sterge(self._t, k)
			else:
				self._sterge(self._c, k)
				self._schimbate[k] = self.versiune + 1
			scoase += 1
		if scoase_altele:
			self._altele = [x for i, x in enumerate(self._altele) if i not in scoase_altele]
			self._dif_tot = self.versiune + 1
		if scoase:
			self._schimba()
			self._jurnal("buget: %d randuri scoase (cele mai vechi)" % scoase)
		return scoase

	# ------------------------------------------------ writing

	def prag_s(self):
		"""The time threshold between two "threshold" writes, increased by the file size (daily budget)."""
		return max(PRAG_MIN_S, self._octeti * float(ZI_S) / BUGET_ZI)

	def _pragul_permite(self, acum):
		if acum < self._ultima_scriere:
			self._ultima_scriere = acum
		if acum - self._ultima_scriere < self.prag_s():
			return False
		_scrieri, octeti = self._contor.citeste(_zi(acum))
		return octeti + self._octeti <= BUGET_ZI

	def _poate_scrie(self, motiv):
		if self._stare == AMANAT and motiv == STANDBY:
			self._stare, self._motiv, self._erori = SCRIE, None, 0
		return self._stare == SCRIE

	def trebuie_scris(self, motiv=PRAG):
		"""Would save(reason) write now?"""
		self._asigura()
		if self._stare != SCRIE and not (self._stare == AMANAT and motiv == STANDBY):
			return False
		if not self.murdar() or self._uitare_prea_deasa(motiv):
			return False
		return motiv != PRAG or self._pragul_permite(self._ceas())

	def _uitare_prea_deasa(self, motiv):
		"""A "forget" write at less than MARGINE_UITARE_S from the previous successful write is skipped: base remains dirty
		and leaves at threshold, standby or shutdown."""
		if motiv != UITARE or not self._ultima_scriere_reusita:
			return False
		return 0 <= self._ceas() - self._ultima_scriere_reusita < MARGINE_UITARE_S

	def _aplica_confirmari(self):
		"""Confirmations and signal from memory enter rows, only at a write that happens anyway. A channel that has
		only signal now receives its row; a row over RAND_CITIT or that doesn't parse remains untouched."""
		chei = set(self._confirmat) | set(self._sg)
		for k in chei:
			text = self._c.get(k)
			if text is not None and len(text) > RAND_CITIT:
				continue
			# without curata_rand: here only data from "vf" and sg group change, and a row too deep doesn't parse
			# (_loads); row otherwise remains the same text, and snapshot runs on the interface thread
			rec = self._desface(k, text, tot=False) if text is not None else None
			if rec is None:
				if text is not None or k not in self._sg:
					continue
				rec = {"k": k}
			for grupa, (cand, sursa, fel) in self._confirmat.get(k, {}).items():
				vf = vf_grupa(rec, grupa)
				if vf is not None and cand > vf[0]:
					rec["vf"][grupa] = _vf_lista((cand, sursa, fel))
			if k in self._sg:
				val, vf = self._sg[k]
				_pune_grupa(rec, "sg", val, vf)
			nou = rand_canal(rec, self._jurnal)
			if nou != text:
				self._seteaza(self._c, k, nou)
				# PRN0712A: row changes without _change (confirmations, "sg"): chei_cu sets are remade
				self._chei_cu = {}
		self._confirmat = {}
		self._sg = {}

	def _instantaneu(self):
		"""On the caller's thread: confirmations, budget, then the list of references to lines."""
		self._aplica_confirmari()
		self._potriveste_bugetul()
		acum = self._ceas()
		antet = dict(self._antet)
		antet.update({"fel": FEL, "v": VERSIUNE, "scris": int(acum), "imagine": self._imagine or antet.get("imagine", ""),
			"canale": len(self._c), "transpondere": len(self._t)})
		antet.setdefault("migrat", {})
		antet.setdefault("pornire_md5", "")
		ordine = {"fel": 0, "v": 1, "scris": 2, "imagine": 3, "canale": 4, "transpondere": 5, "migrat": 6,
			"pornire_md5": 7}
		antet = dict(sorted(antet.items(), key=lambda x: (ordine.get(x[0], 99), x[0])))
		randuri = [_json(antet)]
		randuri.extend(self._t.values())
		randuri.extend(self._c.values())
		randuri.extend(self._altele)
		n = len(randuri) - 1
		randuri.append(_json({"sfarsit": n}))
		return {"versiune": self.versiune, "randuri": randuri, "acum": acum, "canale": len(self._c),
			"octeti": sum(len(r) + 1 for r in randuri), "semn": _semn_viu(antet)}

	def _instantaneu_dif(self, motiv):
		"""Snapshot of the changes file, or None when the whole file must be written. Small: only the changed rows."""
		if (not self._cu_dif or motiv not in (PRAG, STANDBY, OPRIRE) or not self._viu_bun or self._viu_semn is None or
				self._v_fisier > VERSIUNE or self._dif_tot > self._dif_de_la or self._octeti + 1024 > MAX_SCRIS):
			return None
		self._aplica_confirmari()
		for x in [x for x, v in self._dif.items() if v <= self._dif_de_la]:
			del self._dif[x]
		if len(self._dif) > DIF_MAX_CHEI:
			return None
		randuri = [_json({"fel": FEL, "v": VERSIUNE, "dif": self._viu_semn, "antet": self._antet})]
		if len(randuri[0]) > RAND_CITIT:
			return None
		for fel, k in self._dif:
			text = (self._c if fel == "k" else self._t).get(k)
			randuri.append(_json({"fara": fel, "cheie": k}) if text is None else text)
		randuri.append(_json({"sfarsit": len(randuri) - 1}))
		octeti = sum(len(r) + 1 for r in randuri)
		if octeti > DIF_MAX_OCTETI:
			return None
		return {"versiune": self.versiune, "randuri": randuri, "acum": self._ceas(), "octeti": octeti, "dif": len(self._dif)}

	def scrie_schimbarile(self, motiv, sincron=False):
		"""The changes file instead of the whole one, when possible (the caller has checked that the base is dirty and may
		be written). -> True written or started, False failed, None when the whole file must be written."""
		fir = self._fir
		if fir is not None and fir.is_alive():
			return None
		inst = self._instantaneu_dif(motiv)
		if inst is None:
			return None
		if sincron:
			return self._scrie_dif(inst)
		self._fir = self._porneste_fir(lambda: self._scrie_dif(inst, fundal=True))
		return True

	def _scrie_dif(self, inst, fundal=False):
		fs = self._fs
		with self._lacat:
			if fundal and self._oprire or self._stare != SCRIE:
				return False
			self._nr += 1
			cale = self.cale + DIF
			nou = "%s.nou.%d" % (cale, self._nr)
			try:
				f = fs.deschide_scriere(nou)
				try:
					f.write("\n".join(inst["randuri"]) + "\n")
					fs.fsync(f)
				finally:
					f.close()
				if self._stare != SCRIE:
					self._sterge_temporar(nou)
					return False
				fs.replace(nou, cale)
			except (IOError, OSError, ValueError) as e:
				self._sterge_temporar(nou)
				self._eroare(e)
				return False
			fs.fsync_dosar(self._dosar())
			self.versiune_scrisa = inst["versiune"]
			self._ultima_scriere = self._ultima_scriere_reusita = inst["acum"]
			self._erori = 0
			scrieri, octeti = self._contor.adauga(_zi(inst["acum"]), inst["octeti"])
			self._jurnal("scris numai schimbarile: %d randuri, %d KiB, azi %d scrieri / %d KiB" % (inst["dif"],
				(inst["octeti"] + 1023) // 1024, scrieri, (octeti + 1023) // 1024))
			return True

	def _eroare(self, e):
		self._erori += 1
		self._jurnal("nu pot scrie %s: %s (eroarea %d la rand)" % (self.cale, e, self._erori))
		if self._erori >= ERORI_AMANARE and self._stare == SCRIE:
			self._stare, self._motiv = AMANAT, None
			self._jurnal("scrieri amanate pana la standby")

	def _copie_externa(self, sursa, punct):
		"""Publish a complete copy before replacing the local backup with a short link.

		Each installation owns its own random name, even on a shared multiboot disk.
		Reusing the link keeps existing recovery readers and a single backup generation.
		"""
		fs = self._fs
		bak = self.cale + ".bak"
		legatura = bak + ".nou"
		tinta = None
		if os.path.islink(bak):
			veche = os.readlink(bak)
			nume = os.path.basename(veche)
			if (re.fullmatch(r"\.hds-[a-z0-9_]{8}-hds_baza_canale\.jsonl\.bak", nume) and
					os.path.isdir(os.path.dirname(veche)) and os.path.samefile(os.path.dirname(veche), punct)):
				tinta = os.path.join(punct, nume)
		disc = os.stat(punct).st_dev
		nou = None
		try:
			with fs.deschide_import(sursa) as original:
				marime = fs.marime_deschis(original)
				if not 0 < marime <= MAX_CITIT:
					return False
				fd, nou = tempfile.mkstemp(dir=punct, prefix=".hds-", suffix="-hds_baza_canale.jsonl.bak")
				with os.fdopen(fd, "wb") as copie:
					if os.fstat(fd).st_dev != disc:
						return False
					shutil.copyfileobj(original, copie, 65536)
					fs.fsync(copie)
					if fs.marime_deschis(copie) != marime:
						return False
			if os.stat(punct).st_dev != disc:
				return False
			if tinta:
				fs.replace(nou, tinta)
				nou = None
				return fs.fsync_dosar(punct)
			if not fs.fsync_dosar(punct) or not os.path.isfile(nou):
				return False
			if os.path.lexists(legatura):
				fs.remove(legatura)
			os.symlink(nou, legatura)
			fs.replace(legatura, bak)
			nou = None
			fs.fsync_dosar(self._dosar())
			return True
		finally:
			if nou:
				self._sterge_temporar(nou)
				if os.path.islink(legatura):
					os.unlink(legatura)

	def _pregateste_copia(self):
		"""Move an old backup before allocating the live file's replacement."""
		if self.cale != CALE:
			return None
		bak = self.cale + ".bak"
		try:
			spatiu = os.statvfs(self._dosar())
			if spatiu.f_bavail * spatiu.f_frsize >= REZERVA_COPIE and not os.path.islink(bak):
				return None
			from Components import HdsCapturi
			disc = HdsCapturi._stick()
			if disc:
				punct = disc[0]
				if not os.path.islink(bak) and os.path.isfile(bak):
					self._copie_externa(bak, punct)
				return punct
		except (OSError, ImportError, AttributeError) as e:
			self._jurnal("pregatire .bak: %s" % e)
		return None

	def _roteste_copia(self, punct):
		"""Keep the previous generation reachable if a mounted disk fills up."""
		fs = self._fs
		bak = self.cale + ".bak"
		if punct:
			try:
				if self._copie_externa(self.cale, punct):
					return
			except OSError as e:
				self._jurnal("eroare .bak extern: %s" % e)
			if os.path.islink(bak) and os.path.isfile(bak):
				return
		bak_nou = bak + ".nou"
		try:
			if fs.exista(bak_nou):
				fs.remove(bak_nou)
			fs.link(self.cale, bak_nou)
			fs.replace(bak_nou, bak)
		except OSError as e:
			self._jurnal("fara .bak nou: %s" % e)
			self._sterge_temporar(bak_nou)

	def _scrie(self, inst, fundal=False):
		"""Single writer path. Keep the final replace on the live file's filesystem."""
		fs = self._fs
		with self._lacat:
			if fundal and self._oprire:
				return False
			if self._stare != SCRIE:
				return False
			dosar = self._dosar()
			if not fs.isdir(dosar):
				self._numai_citire(DOSAR_LIPSA, dosar)
				return False
			punct = self._pregateste_copia() if self._viu_bun else None
			self._nr += 1
			nou = "%s.nou.%d" % (self.cale, self._nr)
			try:
				f = fs.deschide_scriere(nou)
				try:
					for r in inst["randuri"]:
						f.write(r)
						f.write("\n")
					fs.fsync(f)
				finally:
					f.close()
			except (IOError, OSError, ValueError) as e:
				self._sterge_temporar(nou)
				self._eroare(e)
				return False
			if self._viu_bun and fs.exista(self.cale):
				self._roteste_copia(punct)
			if self._stare != SCRIE:
				self._sterge_temporar(nou)
				return False
			try:
				fs.replace(nou, self.cale)
			except (IOError, OSError) as e:
				self._sterge_temporar(nou)
				self._eroare(e)
				return False
			fs.fsync_dosar(dosar)
			self._sterge_temporar(self.cale + DIF)
			self.versiune_scrisa = self._dif_de_la = inst["versiune"]
			self._viu_semn = inst["semn"]
			self._ultima_scriere = inst["acum"]
			self._ultima_scriere_reusita = inst["acum"]
			self._erori = 0
			self._viu_bun = True
			scrieri, octeti = self._contor.adauga(_zi(inst["acum"]), inst["octeti"])
			self._jurnal("scris: %d canale, %d KiB, azi %d scrieri / %d KiB" % (inst["canale"],
				(inst["octeti"] + 1023) // 1024, scrieri, (octeti + 1023) // 1024))
			return True

	def _sterge_temporar(self, cale):
		try:
			if self._fs.exista(cale):
				self._fs.remove(cale)
		except (IOError, OSError):
			pass

	def salveaza(self, motiv=PRAG, sincron=False):
		"""Disk write, only if base is dirty. THRESHOLD waits for threshold and daily budget; other reasons
		don't wait, but are counted. Implicit in write thread (only one; while running, base remains dirty);
		sync=True waits for thread at most ASTEPTARE_FIR_S and writes on caller thread. -> True if it wrote or
		started writing."""
		self._asigura()
		if motiv not in MOTIVE or not self._poate_scrie(motiv) or not self.murdar():
			return False
		if motiv == PRAG and not self._pragul_permite(self._ceas()):
			return False
		if self._uitare_prea_deasa(motiv):
			self._jurnal("scrierea la uitare amanata (sub %d s de la cea de dinainte)" % MARGINE_UITARE_S)
			return False
		fir = self._fir
		if fir is not None and fir.is_alive():
			if not sincron or self._citire_index_activa():
				return False
			fir.join(ASTEPTARE_FIR_S)
			if fir.is_alive():
				self._jurnal("scrierea din fundal nu s-a terminat in %.0f s; sar scrierea" % ASTEPTARE_FIR_S)
				return False
			if not self.murdar():
				return False
		ok = self.scrie_schimbarile(motiv, sincron)
		if ok is not None:
			return ok
		inst = self._instantaneu()
		if sincron:
			return self._scrie(inst)
		self._fir = self._porneste_fir(lambda: self._scrie(inst, fundal=True))
		return True

	def la_oprire(self, asteapta_s=ASTEPTARE_FIR_S):
		"""Interface shutdown or restart: background thread no longer starts a write; waits at most
		`asteapta_s`, then, only if base is dirty, a sync write (other .new.<nr>)."""
		self._oprire = True
		fir = self._fir
		if fir is not None and fir.is_alive():
			if self._citire_index_activa():
				return False
			fir.join(asteapta_s)
			if fir.is_alive():
				self._jurnal("scrierea din fundal nu s-a terminat; scrierea de la oprire sarita")
				return False
		if not self._incarcat or not self.murdar() or not self._poate_scrie(OPRIRE):
			return False
		ok = self.scrie_schimbarile(OPRIRE, sincron=True)
		return self._scrie(self._instantaneu()) if ok is None else ok

	# ------------------------------------------------ header (migration, starting base)

	def migrat(self):
		"""{old file: [mtime, size]} from the header."""
		self._asigura()
		m = self._antet.get("migrat")
		return dict(m) if isinstance(m, dict) else {}

	def noteaza_migrat(self, fisier, mtime, marime):
		self._asigura()
		m = self.migrat()
		m[fisier] = [int(mtime), int(marime)]
		self._antet["migrat"] = m
		self._schimba(grupe=())

	def pornire_md5(self):
		self._asigura()
		v = self._antet.get("pornire_md5")
		return v if isinstance(v, str) else ""

	def noteaza_pornire_md5(self, md5):
		self.noteaza_antet_pornire("pornire_md5", md5)

	def antet_pornire(self, cheie):
		"""A value of the boot base header (CHEI_ANTET_PORNIRE), or None."""
		self._asigura()
		return self._antet.get(cheie) if cheie in CHEI_ANTET_PORNIRE else None

	def noteaza_antet_pornire(self, cheie, valoare):
		"""The sign of a successful merge (md5 of the merged file, version of the newest merged database); on disk with the next
		write."""
		self._asigura()
		if cheie in CHEI_ANTET_PORNIRE and self._antet.get(cheie) != valoare:
			self._antet[cheie] = valoare
			self._schimba(grupe=())

	def uneste_linii_pornire(self, linii, chei_lamedb=None, buget=True):
		"""A piece of a boot base (JSONL text-rows), without the merge log row: caller (piecewise merge from
		Components/HdsBazaPornire.py) writes one at the end. budget=False: without budget matching at the end
		(merge truncated by time does it once per piece, like without truncation). -> (added, changed, rejected)."""
		return self._uneste_linii(linii, FEL_PORNIRE, chei_lamedb, tacut=True, buget=buget)

	# ------------------------------------------------ export

	def exporta_linii(self, fel="jsonl"):
		"""Export as text-line generator (each with newline), so caller can write it in pieces (e.g. a few hundred lines per reactor
		pass), without holding the interface thread on the whole base and without all text in memory. Keys are taken
		at start; a row removed between two pieces is skipped. Types: "jsonl":
		rows as they are, with header and footer; "csv":
		COLOANE_CSV (without sg and seen); a row with another form passes first through curata_rand, and if it still
		cannot be written, it is skipped (a log
		line); "boot": JSONL for boot base or server: only groups verified with date (sources v, p, j, m), dates
		rounded to first day of month, type 2, without sg, without unknown keys, rows in key order; a row without
		any verified group does not exit."""
		self._asigura()
		acum = self._ceas()
		if fel == "csv":
			return self._linii_csv()
		if fel == "pornire":
			return self._linii_pornire(acum)
		return self._linii_jsonl(acum)

	def _linii_jsonl(self, acum):
		tp, c = list(self._t.values()), list(self._c.values())
		yield _json({"fel": FEL, "v": VERSIUNE, "scris": int(acum), "canale": len(c), "transpondere": len(tp)}) + "\n"
		for text in tp:
			yield text + "\n"
		for text in c:
			yield text + "\n"
		yield _json({"sfarsit": len(tp) + len(c)}) + "\n"

	def _linii_csv(self):
		buf = io.StringIO()
		w = csv.writer(buf, lineterminator="\n")

		def linie(randul):
			buf.seek(0)
			buf.truncate()
			w.writerow(randul)
			return buf.getvalue()
		yield linie(COLOANE_CSV)
		tp_cache = {}
		sarite = 0
		for k in list(self._c):
			text = self._c.get(k)
			rec = self._desface(k, text, tot=False) if text is not None else None
			if rec is None:
				continue
			ktp = cheie_tp_din_cheie(k)
			if ktp not in tp_cache:
				if len(tp_cache) > 4096:
					tp_cache.clear()
				tp_cache[ktp] = self._desface(ktp, self._t.get(ktp), tot=False, tp=True) if ktp in self._t else None
			tpr = tp_cache[ktp]
			try:
				randul = rand_csv(rec, tpr)
			except Exception:
				try:
					randul = rand_csv(curata_rand(rec, straine=False),
						curata_rand(tpr, tp=True, straine=False) if tpr else None)
				except Exception as e:
					sarite += 1
					self._jurnal("export csv: rand %s sarit: %s: %s" % (k, type(e).__name__, e))
					continue
			yield linie(randul)
		if sarite:
			self._jurnal("export csv: %d randuri sarite" % sarite)

	def _linii_pornire(self, acum):
		def rotunjit(vf):
			return (_luna(vf[0]) if data_valida(vf[0], acum) else 0, vf[1], FEL_PORNIRE)

		yield _json({"fel": FEL, "v": VERSIUNE, "scris": _luna(acum)}) + "\n"
		n = 0
		for tp, harta in ((True, self._t), (False, self._c)):
			for k in sorted(harta):
				text = harta.get(k)
				rec = self._desface(k, text, tot=False, tp=tp) if text is not None else None
				if rec is None:
					continue
				out = {"tp" if tp else "k": k}
				for grupa in (GRUPE_TP if tp else GRUPE_CANAL):
					if grupa == "sg":
						continue
					vf = vf_grupa(rec, grupa)
					if vf is None or vf[1] not in SURSE_CU_DATA:
						continue
					val = curata_grupa(grupa, valoare_grupa(rec, grupa))
					if val is not None:
						_pune_grupa(out, grupa, val, rotunjit(vf))
				if len(out) == 1:
					continue
				yield (rand_tp(out) if tp else _json(_ordonat_canal(out))) + "\n"
				n += 1
		yield _json({"sfarsit": n}) + "\n"

	def exporta_in(self, f, fel="jsonl"):
		"""Export row by row into an open text file (see exporta_linii). -> number of data rows."""
		n = 0
		for linie in self.exporta_linii(fel):
			f.write(linie)
			n += 1
		return max(0, n - (1 if fel == "csv" else 2))

	def exporta(self, fel="jsonl"):
		f = io.StringIO()
		self.exporta_in(f, fel)
		return f.getvalue()

	# ------------------------------------------------ log

	def jurnal(self):
		"""Database status, for log, screen, and web."""
		self._asigura()
		scrieri, octeti = self._contor.citeste(_zi(self._ceas()))
		return {
			"canale": len(self._c), "transpondere": len(self._t), "altele": len(self._altele),
			"marime": self._octeti, "ultima_scriere": self._ultima_scriere_reusita, "scrieri_azi": scrieri,
			"octeti_azi": octeti, "sarite": len(self._sarite) + self._rele_la_citire, "stare": self._stare,
			"motiv": self._motiv, "versiune": self.versiune, "versiune_scrisa": self.versiune_scrisa,
			"incarcare_ms": round(self._incarcare_ms, 1), "prag_s": int(self.prag_s()), "migrat": self.migrat(),
		}


_BAZA = []


def baza():
	"""Unique process base."""
	if not _BAZA:
		_BAZA.append(BazaCanale())
	return _BAZA[0]


def baza_existenta():
	"""Process database, if it was created; otherwise None (at shutdown a new one is not created)."""
	return _BAZA[0] if _BAZA else None


# ---------------------------------------------------------------- viewing adapters (without the whole base in memory)

MEMORIE_VEDERE = 64


def desface_fotografie_index(fotografie, chei=None, functii=(), anulat=None, ritm=None):
	"""Decode private immutable rows without reading or changing the database."""
	v, randuri = fotografie
	rez, sarite = {}, set()
	for k, text in randuri.items():
		if ritm is not None:
			ritm()
		if anulat is not None and anulat():
			break
		if chei is not None and k not in chei:
			continue
		if text is None:
			continue
		r = _loads(text) if len(text) <= RAND_CITIT else None
		if not isinstance(r, dict) or r.get("k") != k:
			sarite.add(k)
			continue
		if v > VERSIUNE:
			r = dict((c, x) for c, x in r.items() if c in _CHEI_CANAL)
		rez[k] = tuple(f(r) for f in functii) if functii else r
	return rez, sarite


class Vedere(object):
	"""Read-only view over base channels, for previous reader adapters (tracks, measurements, access):
	`function(parsed row)` gives value to show or None, `campuri` tell what rows can have a value (chei_cu).
	A row is parsed only on demand; last MEMORIE_VEDERE values remain, cleared on base change. Used as
	a dictionary: get, [], in, len, iteration, keys, items, values. `grupe` (base groups from which `functie`
	takes its value): `versiune` and clearing follow only their changes (versiune_grupe); without
	them, any base change."""

	def __init__(self, b, functie, campuri, grupe=None):
		self._b = b
		self._functie = functie
		self._campuri = tuple(campuri)
		self._grupe = tuple(grupe) if grupe is not None else None
		self._memorie = collections.OrderedDict()
		self._versiune = None

	@property
	def versiune(self):
		return self._b.versiune if self._grupe is None else self._b.versiune_grupe(self._grupe)

	def _goleste_la_schimbare(self):
		v = self.versiune
		if self._versiune != v:
			self._memorie.clear()
			self._versiune = v

	def _valoare(self, k):
		self._goleste_la_schimbare()
		if k in self._memorie:
			self._memorie.move_to_end(k)
			return self._memorie[k]
		rec = self._b.cauta(k)
		if rec is None:
			# a key without a line (most channels in the list) does not occupy small memory
			return None
		v = self._functie(rec)
		# the first search can load the database (and change the version): the value remains good, the memory is cleared
		self._goleste_la_schimbare()
		self._memorie[k] = v
		while len(self._memorie) > MEMORIE_VEDERE:
			self._memorie.popitem(last=False)
		return v

	def get(self, k, implicit=None):
		v = self._valoare(k) if isinstance(k, str) and k else None
		return implicit if v is None else v

	def __getitem__(self, k):
		v = self.get(k)
		if v is None:
			raise KeyError(k)
		return v

	def __contains__(self, k):
		return self.get(k) is not None

	def items(self):
		for k in self._b.chei_cu(self._campuri):
			v = self._valoare(k)
			if v is not None:
				yield k, v

	def keys(self):
		return [k for k, _v in self.items()]

	def values(self):
		return [v for _k, v in self.items()]

	def __iter__(self):
		return iter(self.keys())

	def __len__(self):
		return sum(1 for _x in self.items())

	def __bool__(self):
		for _x in self.items():
			return True
		return False

	__nonzero__ = __bool__


# ---------------------------------------------------------------- migration from previous files

DOSAR_VECHI = "/etc/enigma2"
FISIER_PISTE = "hds_piste_canale.json"
FISIER_MASURATORI = "hds_masuratori_canale.json"
FISIER_ACCES = "hds_acces_canale.json"
FISIERE_VECHI = (FISIER_PISTE, FISIER_MASURATORI, FISIER_ACCES)


def amprenta_veche(cale):
	"""[mtime in seconds, size] of a previous file; None if missing; False on other error."""
	try:
		st = os.stat(cale)
	except (IOError, OSError) as e:
		return None if getattr(e, "errno", None) in (errno.ENOENT, errno.ENOTDIR) else False
	return [int(st.st_mtime), int(st.st_size)]


def _module_vechi():
	"""(HdsPisteCanale, HdsAccesCanale, HdsFisierSigur), imported late: they use this module."""
	try:
		from Components import HdsPisteCanale as P, HdsAccesCanale as A, HdsFisierSigur as S
	except ImportError:  # on PC, in tests, Components is actually the module folder.
		import HdsPisteCanale as P
		import HdsAccesCanale as A
		import HdsFisierSigur as S
	return P, A, S


# a migration piece on the interface thread; between pieces, collection clock (Components/HdsCulegereCanale.py)
# lets interface work
MIGRARE_BUCATA = 200
# status of a file left for later because the receiver clock is not correct (before 2026 or more than a day behind
# the file date): its data would come out unknown, and the file marked as migrated would not merge again
CEAS_NEPOTRIVIT = "ceas"
OPRITA = "oprit"


def _data_fara_data(b, k, grupe, mtime, anterior):
	"""Date for an entry without its own date: file date (mtime, approximate). On a re-merge (file rewritten by an older
	image after the migration noted with `anterior`), an entry unchanged since then would take the new file date and overwrite
	a value set in the meantime; therefore, when the database has a newer group for the channel than `anterior`,
	the entry takes the date from then: the database value remains (an entry changed by the old image is re-learned
	at the next viewing)."""
	if not anterior:
		return mtime
	rec = b.cauta(k)
	if rec is None:
		return mtime
	for g in grupe:
		st = b.stare(rec, g)
		if st is not None and st[0] > anterior:
			return anterior
	return mtime


def _citeste_piste(cale, module):
	P, _A, S = module
	vechi = P.Baza(cale)
	date = vechi.toate()
	if vechi.fisier.stare != S.CITIT:
		return vechi.fisier.stare, vechi.fisier.detaliu, None
	return S.CITIT, "", list(date.items())


def _unu_piste(b, k, rec, mtime, anterior, acum, module):
	"""hds_piste_canale.json: a, d, x, tt in pi group, hb in hb group, with entry [t, s] (exact date); without
	valid t, file date (approximate)."""
	grupe = {}
	pi = dict((c, rec[c]) for c in CAMPURI_PI if c in rec)
	if pi:
		grupe["pi"] = pi
	if "hb" in rec:
		grupe["hb"] = rec["hb"]
	if not grupe:
		return False
	t = rec.get("t")
	if data_valida(t, acum):
		cand, fel = t, FEL_NORMAL
	else:
		cand, fel = _data_fara_data(b, k, tuple(grupe), mtime, anterior), FEL_APROXIMATIV
	return b.actualizeaza(k, grupe, rec.get("s") if rec.get("s") in ("v", "p") else "v", cand, fel)


def _citeste_masuratori(cale, module):
	_P, _A, S = module
	vechi = _X.Masuratori(cale)
	date = vechi.toate()
	if vechi.fisier.stare != S.CITIT:
		return vechi.fisier.stare, vechi.fisier.detaliu, None
	return S.CITIT, "", list(date.items())


def _unu_masurare(b, k, v, mtime, anterior, acum, module):
	"""hds_masuratori_canale.json: [height, progressive, codec] in vd group, with file date (approximate); height
	0 (encrypted channel not decoded) = unknown, and a value with nothing known does not form a group."""
	if not isinstance(v, list) or len(v) != 3:
		return False
	cand = _data_fara_data(b, k, ("vd",), mtime, anterior)
	return b.actualizeaza(k, {"vd": [-1, v[0], v[1], -1, -1, "", v[2]]}, "v", cand, FEL_APROXIMATIV)


def _citeste_acces(cale, module):
	_P, A, S = module
	vechi = A.Memorie(cale, programeaza=lambda functie, secunde: None)
	date = vechi.toate()
	if vechi.fisier.stare != S.CITIT:
		return vechi.fisier.stare, vechi.fisier.detaliu, None
	return S.CITIT, "", list(date.items())


def _unu_acces(b, k, stare, mtime, anterior, acum, module):
	"""hds_acces_canale.json: "fta" / "encrypted" in ca group, without CAIDs, with file date (approximate)."""
	_P, A, _S = module
	cand = _data_fara_data(b, k, ("ca",), mtime, anterior)
	return b.actualizeaza(k, {"ca": [1 if stare == A.CRIPTAT else 0, []]}, "v", cand, FEL_APROXIMATIV)


class Migrare(object):
	"""Merging previous files (tracks, measurements, access) into the database, by groups, in chunks: each step()
	performs a single chunk (full file read, or at most `bucata` entries) and returns True while there is work
	to do; `rez` = {file: "missing" | "up to date" | "migrated" | "changed" | "unread" | CEAS_NEPOTRIVIT |
	STOPPED | failed read state}. The newer value wins (uneste_grupa). Files remain in place, untouched: their readers
	write nothing without save(). A file is merged when it is missing from the "migrated" header or has a different
	[mtime, size] than noted there (rewritten by an older image). It is noted in "migrated" only after a successful
	read, with all entries merged and the same [mtime, size] before and after; it hits the disk with the next
	successful database write. It is not noted, so it is retried at the next migration: an unread file (read
	error, broken JSON, different format, higher v, too large), one changed during work, one left for the clock
	(CEAS_NEPOTRIVIT), and one where database writes have stopped (STOPPED). Between chunks, live values
	may arrive (update is full on each call) or a threshold write with the file half-merged: it is not noted,
	so it merges again, with the same result, at the next migration."""

	def __init__(self, b, dosar=DOSAR_VECHI, bucata=MIGRARE_BUCATA):
		self.b = b
		self.dosar = dosar
		self.bucata = max(1, int(bucata))
		self.rez = {}
		self._ramase = [(FISIER_PISTE, _citeste_piste, _unu_piste),
			(FISIER_MASURATORI, _citeste_masuratori, _unu_masurare), (FISIER_ACCES, _citeste_acces, _unu_acces)]
		self._curent = None
		self._module = None
		self._facute = None
		self.gata = False

	def _sfarsit(self):
		self.gata = True
		self._curent = None
		return False

	def pas(self):
		b = self.b
		if self.gata:
			return False
		if b.stare_scriere()[0] == OPRIT:
			if self._curent is not None:
				self.rez[self._curent["fisier"]] = OPRITA
			return self._sfarsit()
		if self._module is None:
			try:
				self._module = _module_vechi()
			except Exception as e:
				b._jurnal("migrare: cititorii de dinainte nu se incarca: %s" % e)
				return self._sfarsit()
			self._facute = b.migrat()
		if self._curent is None:
			if not self._ramase:
				return self._sfarsit()
			self._incepe(*self._ramase.pop(0))
		else:
			self._uneste_bucata()
		if self._curent is None and not self._ramase:
			return self._sfarsit()
		return True

	def _incepe(self, fisier, citeste, unu):
		b = self.b
		cale = os.path.join(self.dosar, fisier)
		inainte = amprenta_veche(cale)
		if inainte is None:
			self.rez[fisier] = "lipseste"
			return
		if inainte is False:
			self.rez[fisier] = "necitit"
			b._jurnal("migrare: %s nu se poate citi; se incearca din nou" % fisier)
			return
		anterior = self._facute.get(fisier)
		if anterior == inainte:
			self.rez[fisier] = "la zi"
			return
		# a clearly wrong clock (before 2026) does not request reading; one behind the file date is seen after it,
		# so a broken file is reported as such
		if b._ceas() < DATA_MIN:
			self._fara_ceas(fisier, inainte)
			return
		try:
			stare, detaliu, intrari = citeste(cale, self._module)
		except Exception as e:
			stare, detaliu, intrari = "eroare", "%s: %s" % (type(e).__name__, e), None
		if stare != "citit":
			self.rez[fisier] = stare
			b._jurnal("migrare: %s nemigrat (%s %s); se incearca din nou" % (fisier, stare, detaliu))
			return
		if inainte[0] > b._ceas() + ZI_S:
			self._fara_ceas(fisier, inainte)
			return
		vechi = anterior[0] if isinstance(anterior, list) and anterior and isinstance(anterior[0], int) else None
		self._curent = {"fisier": fisier, "cale": cale, "inainte": inainte, "unu": unu, "intrari": intrari, "i": 0,
			"n": 0, "erori": 0, "anterior": vechi}
		if not intrari:
			self._uneste_bucata()

	def _fara_ceas(self, fisier, inainte):
		self.rez[fisier] = CEAS_NEPOTRIVIT
		self.b._jurnal("migrare: %s lasat pe mai tarziu: ceasul receptorului (%d) nu se potriveste cu data fisierului "
			"(%d)" % (fisier, int(self.b._ceas()), inainte[0]))

	def _uneste_bucata(self):
		b, c = self.b, self._curent
		acum = b._ceas()
		intrari, i = c["intrari"], c["i"]
		for k, v in intrari[i:i + self.bucata]:
			try:
				if c["unu"](b, k, v, c["inainte"][0], c["anterior"], acum, self._module):
					c["n"] += 1
			except Exception as e:
				c["erori"] += 1
				b._jurnal("migrare: %s, intrarea %s: %s: %s" % (c["fisier"], k, type(e).__name__, e))
		c["i"] = i + self.bucata
		if c["i"] < len(intrari):
			return
		self._curent = None
		fisier = c["fisier"]
		if c["erori"]:
			self.rez[fisier] = "eroare"
			b._jurnal("migrare: %s nemigrat (%d intrari cazute); se incearca din nou" % (fisier, c["erori"]))
			return
		if amprenta_veche(c["cale"]) != c["inainte"]:
			self.rez[fisier] = "schimbat"
			b._jurnal("migrare: %s s-a schimbat in timpul citirii; se incearca din nou" % fisier)
			return
		b.noteaza_migrat(fisier, c["inainte"][0], c["inainte"][1])
		self.rez[fisier] = "migrat"
		b._jurnal("migrare: %s, %d intrari unite" % (fisier, c["n"]))


def migreaza(b, dosar=DOSAR_VECHI):
	"""Migration (Migration) in one piece: for tests and callers without a clock; on the receiver, database clocks
	(Components/HdsCulegereCanale.Startup) do it in chunks, with a free interface between them. -> Migration.res."""
	m = Migrare(b, dosar)
	while m.pas():
		pass
	return m.rez
