# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Channel index for searching the channel list (Screens/HdsCautareCanale.py).

What is read, as text (enigma2 from 2011 does not provide CAIDs and cache of a service from Python):
  - lamedb (/etc/enigma2/lamedb, format 3 or 4 written by eDVBDB::saveServicelist): service type, name, provider,
    CAIDs (C:xxxx, from the CA_identifier descriptor of SDT during scan), cache (c:TTvvvv; 00 = video PID, 05 =
    video type) and flags (f:2 = hidden, f:400 = encrypted during search); transponder gives orbital
    position or cable / terrestrial;
  - bouquets with streams: DVB-T2 from satellite (HdsT2mi, http://127.0.0.1:8889/t2/...), DAB+ from satellite (HdsDab,
    http://127.0.0.1:8898/dab/..., old references on 8888) and any other stream (internet, including HdsDvbI);
  - measurements taken when a channel was running: exact resolution and codec, from the vd group of the unique
    database (Components/HdsBazaCanale.py), via masuratori() below; the Masuratori class reads the previous file (migration);
  - tracks of each channel (languages, format and audio channels, subtitles, teletext, HbbTV) from its
    Components/HdsPisteCanale.py database (rows "Are", "Audio format", "Audio", "Audio tracks", "Audio
    language", "Subtitle"), given as traits via Index.aplica_piste; for audio format, on a channel without known tracks,
    also the audio PID kept in lamedb (c:01 MPEG, c:04 AC3).

Filter rules: a group without any chosen option does not filter; within the same group, options are
alternative (OR); between groups, conditions are additive (AND). Access (FTA / encrypted) and encryption system are two
groups, so that "encrypted + Nagravision" yields only Nagravision channels (in the same group it would have yielded
OR). Track rows: a channel without known tracks does not enter any track filter (except for teletext proven by
c:02 from lamedb and audio format from lamedb); if only the subtitle type (DVB and/or teletext) is chosen in "Are" and a
language is also chosen in "Subtitrare", the language is searched only in the chosen type ("DVB Subtitles + Romanian" = DVB
subtitle in Romanian). Services
without names in SDT (name created during scan, "12271H SID 0x200", lib/dvb/scan.cpp) stay at the end of the list and are
shown with the transponder provider, when another channel on the same transponder has it (Canal.nume_afisat).

Nothing from enigma is imported here: the module also loads on PC, in tests
(test_cautare_canale.py).
"""
import json
from types import MappingProxyType
import threading
import _thread
import os
import re
import time
import unicodedata

try:
	from Tools import HdsRaspunsTaste as _RaspunsTaste
except ImportError:
	_RaspunsTaste = None

try:
	from Components.HdsListeText import text_lista
except ImportError:
	from HdsListeText import text_lista

try:
	from Components import HdsFisierSigur as _S
except ImportError:  # on PC, in tests, Components is actually the module folder.
	import HdsFisierSigur as _S


def _(text):
	"""Image translation (builtins._ set by Components/Language.py); on PC, in tests, text as is."""
	try:
		import builtins
		f = builtins.__dict__.get('_')
	except Exception:
		f = None
	if f is None or f is _:
		return text
	return f(text)


# ---------------------------------------------------------------- groups and options

GRUPURI = ('tip', 'rez', 'acces', 'sistem', 'cod', 'poz', 'are', 'fsunet', 'msunet', 'psunet', 'lsunet', 'lsub')
# how many channels pass between two stops of the work in chunks (Index.aplica_treptat): on PC under 1 ms, on receiver 5-15 ms
PAS_TREPTAT = 250
# A waiting step lets asynchronous callers return to their event loop.
ASTEPTARE_INDEX = object()
_GENERATIE_INDEX = 0


# Pauses remain mandatory even when a screen is waiting for the index.
PAS_LUCRU_S = 0.002
PAUZA_RAPORT = 0.5
PAUZA_MAX_S = 0.006
PAS_RITM = 8
FELIE_CAPTURA_S = 0.002


class Ritm(object):
	"""Short work on the thread, followed by yielding the Python lock to the interface."""
	def __init__(self, cu_pauze=None, dormi=None, ceas=None):
		self.cu_pauze = cu_pauze
		self.dormi = dormi or time.sleep
		self.ceas = ceas or time.monotonic
		self.pauze = 0.0
		self.n = 0
		self.t = self.ceas()

	def __call__(self):
		self.n += 1
		if self.n < PAS_RITM:
			return
		self.n = 0
		acum = self.ceas()
		try:
			from Tools.HdsFereastraZap import cedeaza
		except ImportError:
			pass
		else:
			pauza = cedeaza(self.cu_pauze, self.ceas, self.dormi)
			self.pauze += pauza
			self.t += pauza
			acum = self.ceas()
		lucru = acum - self.t
		buget = _RaspunsTaste.limita_s(PAS_LUCRU_S, .006, self.ceas) if _RaspunsTaste is not None else PAS_LUCRU_S
		if lucru < buget:
			return
		p = min(PAUZA_MAX_S, lucru * PAUZA_RAPORT)
		self.dormi(p)
		self.pauze += p
		self.t = self.ceas()


class _FelieCaptura:
	"""Time margin between two yields, including for slow readers."""
	def __init__(self, pas):
		self.pas = pas
		self.n = 0
		self.inceput = time.monotonic()

	def gata(self):
		self.n += 1
		acum = time.monotonic()
		buget = _RaspunsTaste.limita_s(FELIE_CAPTURA_S, .006) if _RaspunsTaste is not None else FELIE_CAPTURA_S
		if self.n < self.pas and acum - self.inceput < buget:
			return False
		self.n = 0
		self.inceput = acum
		return True


def _cu_ritm(elemente, ritm):
	"""Elements, with ritm() called for each; without ritm, elements as they are."""
	if ritm is None:
		return elemente
	return _cu_ritm_gen(elemente, ritm)


def _cu_ritm_gen(elemente, ritm):
	for x in elemente:
		ritm()
		yield x
# track rows (HdsPisteCanale): shown from a single option (a channel without known tracks does not enter, so even
# a single option filters); the other rows require at least two
GRUPURI_PISTE = ('are', 'fsunet', 'msunet', 'psunet', 'lsunet', 'lsub')
# audio rows (format, mono / stereo / multichannel, number of tracks); image rows, hidden when searching only
# for radio stations (see numai_radio)
GRUPURI_SUNET = ('fsunet', 'msunet', 'psunet')
GRUPURI_IMAGINE = ('rez', 'cod')
TIPURI_NUMAI_RADIO = frozenset(('radio', 'dab'))
# filters in two columns (search screen and /search page): on the left, groups with few and short options, on the
# right those with many options; a group not here goes to the right
COLOANA_STANGA = ('tip', 'rez', 'acces', 'cod', 'msunet', 'psunet')
COLOANA_DREAPTA = ('sistem', 'poz', 'are', 'fsunet', 'lsunet', 'lsub')
# search by tracks (rows above and "Actualizeaza pistele"): "netestat" placed the "(netestat)" sign on the
# TV (hint of track rows, choice title from MENU) and on web (/search). Tested on receiver: "Actualizeaza
# pistele" (2 transponders, 3 channels read) and track filters (audio format, audio language, subtitle language:
# each found channel has the requested track, tracks known for 8017 channels out of 8836), so no sign. A
# single place.
STARE_PISTE = None


def semnPiste(text):
	"""Text with the track search status sign (Components/HdsStareMeniu.py), or text as is."""
	if not STARE_PISTE:
		return text
	try:
		from Components import HdsStareMeniu as S
	except ImportError:
		try:
			import HdsStareMeniu as S
		except ImportError:
			return text
	return S.cuSemn(text, STARE_PISTE, _)


TITLURI = {
	'tip': _('Tip'),
	'rez': _('Rezoluție'),
	'acces': _('Acces'),
	'sistem': _('Sistem'),
	'cod': _('Codare'),
	'poz': _('Poziție'),
	'are': _('Are'),
	'fsunet': _('Format sunet'),
	'msunet': _('Sunet'),
	'psunet': _('Piste sunet'),
	'lsunet': _('Limbă sunet'),
	'lsub': _('Subtitrare'),
}
OPTIUNI_FIXE = {
	'tip': (('tv', 'TV'), ('radio', 'Radio'), ('dab', 'DAB+'), ('t2', 'DVB-T2'), ('iptv', 'IPTV'), ('online', 'Online'), ('internet', _('Internet'))),
	'rez': (('sd', 'SD'), ('720', 'HD 720p'), ('1080', 'Full HD 1080'), ('4k', '4K')),
	'acces': (('fta', 'FTA'), ('criptat', _('Criptat'))),
	'cod': (('mpeg2', 'MPEG-2'), ('h264', 'H.264'), ('h265', 'H.265')),
	'are': (('ttx', _('Teletext')), ('subdvb', _('Subtitrări DVB')), ('subttx', _('Subtitrări teletext')), ('hbbtv', 'HbbTV')),
	# format names as on the rest of the image screens (AC3+ for E-AC3, no brands)
	'fsunet': (('mpeg', 'MPEG'), ('aac', 'AAC'), ('ac3', 'AC3'), ('eac3', 'AC3+'), ('dts', 'DTS'),
		('alt', _('Alt format'))),
	# "multi" = more than two channels (5.1 and others): the PMT often says only "multichannel", without the exact number
	'msunet': (('mono', _('Mono')), ('stereo', _('Stereo')), ('multi', _('5.1 (multicanal)'))),
	'psunet': (('1', '1'), ('2', '2'), ('3', _('3 sau mai multe'))),
}
# in the screen title, a chosen option is written with its row ("audio English", "subtitle Romanian")
PREFIX_TITLU = {'lsunet': _('sunet %s'), 'lsub': _('subtitrare %s'), 'msunet': _('sunet %s'),
	'psunet': _('piste de sunet: %s')}
# the texts with _() above are translated when the module loads, when
# the receiver's language might not be set yet (in emulator /search it wrote "Has" instead of "Are", on a receiver in
# Romanian). That is why they are translated again upon use, via titlu(), option label and eticheta_titlu(); _() from
# the dictionaries above remains, so that texts are found when extracting translations.
_MSGID_TITLU = {'tip': 'Tip', 'rez': 'Rezoluție', 'acces': 'Acces', 'sistem': 'Sistem', 'cod': 'Codare',
	'poz': 'Poziție', 'are': 'Are', 'fsunet': 'Format sunet', 'msunet': 'Sunet', 'psunet': 'Piste sunet',
	'lsunet': 'Limbă sunet', 'lsub': 'Subtitrare'}
_MSGID_OPTIUNI = {
	'tip': {'radio': 'Radio', 'internet': 'Internet'},
	'acces': {'criptat': 'Criptat'},
	'sistem': {'alt': 'Alt sistem'},
	'are': {'ttx': 'Teletext', 'subdvb': 'Subtitrări DVB', 'subttx': 'Subtitrări teletext'},
	'fsunet': {'alt': 'Alt format'},
	'msunet': {'mono': 'Mono', 'stereo': 'Stereo', 'multi': '5.1 (multicanal)'},
	'psunet': {'3': '3 sau mai multe'},
}
_MSGID_ARE = _MSGID_OPTIUNI['are']
_MSGID_PREFIX = {'lsunet': 'sunet %s', 'lsub': 'subtitrare %s', 'msunet': 'sunet %s', 'psunet': 'piste de sunet: %s'}


_ETICHETA_FORMAT = dict(OPTIUNI_FIXE['fsunet'])


def eticheta_format_sunet(canal):
	"""Audio formats of a channel, for a narrow column: "MPEG", "MPEG/AC3"; "" when unknown."""
	fs = getattr(canal, 'fs', ())
	return '/'.join(_ETICHETA_FORMAT[v] if v != 'alt' else _('Alt format') for v, _e in OPTIUNI_FIXE['fsunet']
		if v in fs)


def eticheta_mod_sunet(canal):
	"""The richest known audio type of the channel: "multichannel", "stereo", "mono", or ""."""
	ms = getattr(canal, 'ms', ())
	for v, msgid in (('multi', 'multicanal'), ('stereo', 'stereo'), ('mono', 'mono')):
		if v in ms:
			return _(msgid)
	return ''


def numai_radio(selectie):
	"""Searching only for radio stations: in the "Tip" row only Radio and / or DAB+ are chosen. Then the image rows (resolution,
	video encoding) have nothing to show and are hidden."""
	tipuri = set((selectie or {}).get('tip') or ())
	return bool(tipuri) and tipuri <= TIPURI_NUMAI_RADIO


def titlu(g):
	"""Title of row `g`, translated now (in the receiver's current language)."""
	m = _MSGID_TITLU.get(g)
	return _(m) if m else TITLURI[g]

# encryption systems, in the order on the screen; intervals are those from the DVB register, same as in
# Components/Converter/HdsCommon.py (CAID_TABLE), where the info bar gives the full name
SISTEME = (
	('irdeto', 'Irdeto', ((0x0600, 0x06FF),)),
	('nagra', 'Nagravision', ((0x1800, 0x18FF),)),
	('viaccess', 'Viaccess', ((0x0500, 0x05FF),)),
	('conax', 'Conax', ((0x0B00, 0x0BFF),)),
	('seca', 'Mediaguard', ((0x0100, 0x01FF),)),
	('cryptoworks', 'Cryptoworks', ((0x0D00, 0x0DFF),)),
	('nds', 'Videoguard', ((0x0900, 0x09FF),)),
	('powervu', 'PowerVu', ((0x0E00, 0x0EFF),)),
	('biss', 'BISS', ((0x2600, 0x26FF),)),
	('verimatrix', 'Verimatrix', ((0x5601, 0x5604),)),
)
SISTEM_ALT = ('alt', _('Alt sistem'))
_NUME_SISTEM = dict((s[0], s[1]) for s in SISTEME)
_NUME_SISTEM[SISTEM_ALT[0]] = SISTEM_ALT[1]

# service types (EN 300 468, table 87) known to the channel list; the rest (data, NVOD, mosaic) are not shown
TIPURI_TV = frozenset((0x01, 0x11, 0x16, 0x19, 0x1F, 0x20, 0x86, 0xC3))
TIPURI_RADIO = frozenset((0x02, 0x0A))
# reserve for a channel not yet watched: possible resolutions by declared type. HD (0x11, 0x19) does not say 720p or
# 1080, so it enters both. Type 0x1F means ONLY new encoding (H.265), not resolution: most channels declared as
# such are 1080, so 0x1F remains HD (otherwise many H.265 channels would appear as 4K without being so). 4K remains
# for type 0x20, for names that say it themselves (see
# rez_din_tip_si_nume) and for the height measured during viewing (categorie_rezolutie). 0x86 and 0xC3 say nothing.
REZ_DIN_TIP = {0x01: ('sd',), 0x16: ('sd',), 0x11: ('720', '1080'), 0x19: ('720', '1080'),
	0x1F: ('1080',), 0x20: ('4k',)}
ETICHETA_REZ_DIN_TIP = {0x01: 'SD', 0x16: 'SD', 0x11: 'HD', 0x19: 'HD', 0x1F: 'HD', 0x20: '4K'}
# names that say themselves it is ultra: "UHD" or "4K" as a whole word (does not catch "H4K1" or "uhdtv24")
_NUME_ULTRA = re.compile(r'(?<![0-9a-z])(4k|uhd)(?![0-9a-z])', re.I)
COD_DIN_TIP = {0x01: 'mpeg2', 0x11: 'mpeg2', 0x16: 'h264', 0x19: 'h264', 0x1F: 'h265', 0x20: 'h265'}
# c:05 (cVTYPE) from lamedb: numbering from lib/dvb/decoder.h, same in lamedbs imported from other receivers: 1 H.264,
# 3 VC-1, 4 MPEG-4 p2, 5 VC-1 SM, 6 MPEG-1, 7 H.265; MPEG-2 is not written (-1). A lamedb written by an older
# kernel version had 2 MPEG-1, 3 MPEG-4 p2, 4 VC-1: all "alt" anyway. PID of
# the chosen audio track, in its format entry (lib/dvb/db.cpp, setCachedAudio): c:01 MPEG, c:04 AC3, c:12
# HE-AAC, c:13 DD+ (AC3+), c:14 DTS, c:15 AAC, c:16 LPCM (other format), c:17 DTS-HD (with DTS)
FORMAT_DIN_CACHE = {1: 'mpeg', 4: 'ac3', 12: 'aac', 13: 'eac3', 14: 'dts', 15: 'aac', 16: 'alt', 17: 'dts'}
COD_DIN_VTYPE = {1: 'h264', 7: 'h265'}
# iServiceInformation.sVideoType (video stream type from PMT), same numbering: 0 MPEG-2, 1 H.264, 7 H.265
COD_DIN_SVIDEOTYPE = {0: 'mpeg2', 1: 'h264', 7: 'h265'}
ETICHETA_COD = {'mpeg2': 'MPEG-2', 'h264': 'H.264', 'h265': 'H.265'}

ETICHETA_TIP = {'tv': '', 'radio': 'Radio', 'dab': 'DAB+', 't2': 'DVB-T2', 'iptv': 'IPTV', 'online': 'Online', 'internet': 'Internet'}
_MSGID_TIP = {'radio': 'Radio', 'internet': 'Internet'}


def eticheta_tip(tip):
	"""Channel type in the results column ("Radio", "DAB+", "DVB-T2", "Internet"; nothing for TV), translated now."""
	e = ETICHETA_TIP.get(tip, '')
	return _(_MSGID_TIP[tip]) if tip in _MSGID_TIP else e

FURNIZORI_PURTATORI = ('HDSatelit T2-MI', 'HDSatelit ETI')   # carrier services of HdsT2mi / HdsDab
DX_DONTSHOW = 2
# encrypted after search (free_CA_mode from SDT, lib/dvb/scan.cpp; same value as in other images)
DX_CODAT = 1024

POZ_CABLU = 'cablu'
POZ_TERESTRU = 'terestru'

DIRECTOR = '/etc/enigma2'
CALE_MASURATORI = '/etc/enigma2/hds_masuratori_canale.json'


# ---------------------------------------------------------------- texts

def _forma_ro(unu, multe, n):
	"""Without Components/HdsPlural (module loaded alone): plural from the catalog installed by enigma2, if any; otherwise
	the Romanian form (msgids are in Romanian): one for n == 1, otherwise many, without "de" ("20 channels")."""
	try:
		import builtins
		f = getattr(getattr(builtins.__dict__.get("_"), "__self__", None), "ngettext", None)
		if f is not None:
			return f(unu, multe, n)
	except Exception:
		pass
	return unu if n == 1 else multe


def ngettext(unu, multe, n):
	"""Translated plural (Components/HdsPlural.ngettext: forms from the language's Plural-Forms, returned as Form, whose % works
	even when the form for 1 does not have the number, like "un canal" from ro.po). Without the Components package (PC tests),
	the Romanian form above. The name is the one known by xgettext."""
	try:
		from Components.HdsPlural import ngettext as plural
	except ImportError:
		return _forma_ro(unu, multe, n)
	return plural(unu, multe, n)


def text_numar(n):
	"""No channel, one channel, 5 channels, 128 channels (in ro.po singular with letters and plural without "de")."""
	if n <= 0:
		return _('Niciun canal')
	return ngettext('%d canal', '%d canale', n) % n


def text_pozitie(poz):
	if poz == POZ_CABLU:
		return _('Cablu')
	if poz == POZ_TERESTRU:
		return _('Terestru')
	if not isinstance(poz, int):
		return ''
	# as in the info bar and scanner: letters and decimal separator of the menu language (Components/HdsGrade.py)
	try:
		from Components.HdsGrade import pozitieOrbitala
	except ImportError:  # on PC, in tests, Components is actually the module folder.
		from HdsGrade import pozitieOrbitala
	return pozitieOrbitala(poz)


def _cheie_ordine_poz(poz):
	"""Satellites from east to west, then cable, then terrestrial."""
	if poz == POZ_CABLU:
		return (1, 0)
	if poz == POZ_TERESTRU:
		return (2, 0)
	semn = poz if poz <= 1800 else poz - 3600
	return (0, -semn)


# ---------------------------------------------------------------- names without diacritics

_TABEL = {}
for _litere, _inlocuire in (
		(u'ăâàáäãåāąă', 'a'), (u'çćčĉ', 'c'), (u'ďđ', 'd'), (u'èéêëěēęėĕ', 'e'), (u'ğĝ', 'g'), (u'ĥ', 'h'),
		(u'ìíîïīįı', 'i'), (u'ĵ', 'j'), (u'ķ', 'k'), (u'ľĺłļ', 'l'), (u'ñńňņ', 'n'), (u'òóôöõøőō', 'o'),
		(u'řŕ', 'r'), (u'șşśšŝ', 's'), (u'țţťŧ', 't'), (u'ùúûüůűūųŭ', 'u'), (u'ýÿ', 'y'), (u'žźż', 'z')):
	for _l in _litere:
		_TABEL[ord(_l)] = _inlocuire
_TABEL[ord(u'ß')] = 'ss'
_TABEL[ord(u'æ')] = 'ae'
_TABEL[ord(u'œ')] = 'oe'


_NU_LITERA = re.compile(r'[\W_]+', re.UNICODE)


class _TabelSimplu(dict):
	"""str.translate table for _simplu, completed at the first sight of each letter: combined marks (category M*) are
	removed, letters from _TABEL are replaced, the rest remain (letter code). Same result as sign filter followed by
	translate(_TABEL) (keys of _TABEL are letters, not signs, and replacements are ASCII), without a Python call for
	each letter of each name (0.7.7, EPG3: on receiver ~11% of the index thread on a large IPTV list)."""
	MAX = 20000

	def __missing__(self, cod):
		if unicodedata.category(chr(cod)).startswith('M'):
			v = None
		else:
			v = _TABEL.get(cod, cod)
		if len(self) < self.MAX:
			self[cod] = v
		return v


_TABEL_SIMPLU = _TabelSimplu()


def _simplu(text):
	t = (text or '').lower()
	# a name only with ASCII letters (most) has nothing to replace: translate is the most expensive part when
	# reading lamedb (once per channel)
	if _ascii(t):
		return t
	# Compatibility forms and vowel marks must not split Arabic words.
	t = unicodedata.normalize('NFKC', t)
	return t.translate(_TABEL_SIMPLU)


def _ascii(t):
	try:
		return t.isascii()
	except AttributeError:          # Python without str.isascii
		return False


def normalizeaza(text):
	"""Name for comparison: lowercase, no diacritics, only letters and digits ("Pro TV" -> "protv")."""
	return _NU_LITERA.sub('', _simplu(text))


def cuvinte(text):
	return [c for c in _NU_LITERA.split(_simplu(text)) if c]


# ---------------------------------------------------------------- CAIDs and references

def sistem_caid(caid):
	for cheie, _nume, intervale in SISTEME:
		for lo, hi in intervale:
			if lo <= caid <= hi:
				return cheie
	return SISTEM_ALT[0]


def cheie_din_ref(ref):
	"""Key of a service, same from lamedb, from bouquet and from the running reference.
	DVB without path: "sid:ns:tsid:onid" (hex, lowercase, without service type); stream: first 11 fields."""
	if not ref:
		return None
	parti = ref.split(':')
	if len(parti) < 10:
		return None
	try:
		campuri = [int(parti[0]), int(parti[1])] + [int(p or '0', 16) for p in parti[2:10]]
	except ValueError:
		return None
	cale = parti[10] if len(parti) > 10 else ''
	if not cale and campuri[0] == 1 and not (campuri[1] & 7):
		return '%x:%x:%x:%x' % (campuri[3], campuri[6], campuri[4], campuri[5])
	if not cale:
		return None
	return '%d:%d:%x:%x:%x:%x:%x:%x:%x:%x:' % tuple(campuri) + cale.lower().replace('%3A', '%3a').replace(':', '%3a')


# prefixes of ensemble markers from DAB+ / DVB-T2 bouquets from satellite (Hds/DabT2/buchete.PREFIX_MARCAJ)
PREFIXE_MARCAJ = ('MUX DAB+: ', 'MUX DVB-T2: ')


def ansamblu_din_marcaj(text):
	""""MUX DAB+: DR Deutschland" -> "DR Deutschland" (ensemble name, for search and row signs); a marker
	without prefix remains whole."""
	text = (text or '').strip()
	for prefix in PREFIXE_MARCAJ:
		if text.startswith(prefix):
			return text[len(prefix):].strip()
	return text


def _feed_din_url(cale, marcaj):
	"""„http%3a//127.0.0.1%3a8889/t2/<feed>/<plp>" -> feed."""
	cale = cale.replace('%3a', ':').replace('%3A', ':')
	if marcaj not in cale:
		return None
	rest = cale.split(marcaj, 1)[1]
	return rest.split('/', 1)[0] or None


# ---------------------------------------------------------------- channel

_GOL = frozenset()
_ARE_TTX = frozenset(('ttx',))

# words after which our streams are also found (normalized: "DAB+" -> "dab", "DVB-T2" -> "dvbt2"), besides
# the station name and ensemble name (bouquet marker); see cuvinte_flux and Canal.rang
CUVINTE_FEL = {'dab': ('dab', 'dabplus'), 't2': ('dvbt2', 't2'), 'iptv': ('iptv',)}


# 0.7.7 (EPG3): an IPTV channel assembly is its group (#NAME from subbouquet.hdsiptv_*), the same for hundreds of channels,
# and cuvinte_flux normalized it again for each (on receiver ~18% of the index thread with 30.627 IPTV channels in 751
# groups). The result (a tuple, so it cannot be changed) is remembered, at most MAX_CUVINTE_FLUX pairs.
_CUVINTE_FLUX = {}
MAX_CUVINTE_FLUX = 4096


def cuvinte_flux(tip, ansamblu=''):
	"""Additional text searched for a DAB/T2 station: type, then the full ensemble, and each word of it ("DR
	Deutschland" is also found with "deutsch"). Normalized like the name. () for the rest of the channels."""
	if not ansamblu or not isinstance(ansamblu, str):
		return _cuvinte_flux(tip, ansamblu)
	cheie = (tip, ansamblu)
	rez = _CUVINTE_FLUX.get(cheie)
	if rez is None:
		rez = _cuvinte_flux(tip, ansamblu)
		if len(_CUVINTE_FLUX) >= MAX_CUVINTE_FLUX:
			_CUVINTE_FLUX.clear()
		_CUVINTE_FLUX[cheie] = rez
	return rez


def _cuvinte_flux(tip, ansamblu):
	rez = list(CUVINTE_FEL.get(tip, ()))
	if ansamblu:
		cuv = cuvinte(ansamblu)
		for i in range(len(cuv)):
			s = ''.join(cuv[i:])
			if s and s not in rez:
				rez.append(s)
	return tuple(rez)

class Canal(object):
	__slots__ = ('nume', 'cheie', 'sufixe', 'ref', 'cheie_mas', 'tip', 'stype', 'poz', 'sisteme', 'acces',
		'rez_baza', 'rez_eticheta_baza', 'cod_baza', 'cod_sigur_baza', 'rez', 'rez_eticheta', 'cod', 'cod_sigur',
		'masti', 'buchet', 'radio', 'ttx_lamedb', 'are', 'ls', 'lsd', 'lst', 'm_lsd', 'm_lst', 'stiut',
		'furnizor', 'fara_nume', 'fs_lamedb', 'fs', 'ms', 'np', 'ansamblu', 'alte', 'tp')

	def __init__(self, nume, ref, cheie_mas, tip, stype=0, poz=None, sisteme=(), acces=None, rez=(), rez_eticheta='',
			cod='', cod_sigur=False, buchet=None, radio=False, ttx_lamedb=False, furnizor='', fara_nume=False,
			fs_lamedb=(), ansamblu='', tp=''):
		self.nume = nume
		self.ansamblu = ansamblu            # DAB/T2: ensemble name (bouquet marker), otherwise ''
		# type and ensemble, normalized (Channel.rank); no call for channels in lamedb (one for each)
		self.alte = cuvinte_flux(tip, ansamblu) if tip in CUVINTE_FEL else ()
		self.furnizor = furnizor
		self.tp = tp                        # transponder for human ("11538 H"), from lamedb
		self.fara_nume = fara_nume          # name made at scan ("12271H SID 0x200"), see nume_afisat
		self.cheie = normalizeaza(furnizor + ' ' + nume if fara_nume and furnizor else nume)   # as text_cautat()
		self.sufixe = None                  # calculated at the first sorting by text (rank)
		self.ref = ref
		self.cheie_mas = cheie_mas
		self.tip = tip
		self.stype = stype
		self.poz = poz
		self.sisteme = tuple(sisteme)
		self.acces = acces                  # 'fta', 'encrypted' or None (unknown)
		self.rez_baza = tuple(rez)
		self.rez_eticheta_baza = rez_eticheta
		self.cod_baza = cod
		self.cod_sigur_baza = cod_sigur
		self.rez = self.rez_baza
		self.rez_eticheta = rez_eticheta
		self.cod = cod
		self.cod_sigur = cod_sigur
		self.masti = None
		self.buchet = buchet                # bouquet from which a stream originates (for list positioning at startup)
		self.radio = radio
		self.ttx_lamedb = ttx_lamedb        # c:02 (cTPID) in lamedb: canalul are teletext (servicedvb.cpp 2580)
		self.fs_lamedb = frozenset(fs_lamedb) if fs_lamedb else _GOL   # audio format from lamedb (FORMAT_DIN_CACHE)
		self.m_lsd = self.m_lst = 0
		# what aplica_piste(None) does, without method call (once for each channel in lamedb)
		self.stiut = False
		self.fs, self.ms, self.np = self.fs_lamedb, _GOL, None
		self.are = _ARE_TTX if ttx_lamedb else _GOL
		self.ls = self.lsd = self.lst = ()

	def text_cautat(self):
		"""Text in which the name is searched: the name; for a service without a name, also the provider ("ert" finds it)."""
		if self.fara_nume and self.furnizor:
			return self.furnizor + ' ' + self.nume
		return self.nume

	def nume_afisat(self):
		"""Display name: the name; for a service without a name "Unnamed · ERT · 12271H SID 0x200" (provider only when
		known), so it doesn't look like a real name."""
		if not self.fara_nume:
			return self.nume
		parti = [_('Fără nume')]
		if self.furnizor:
			parti.append(self.furnizor)
		parti.append(self.nume)
		return u' · '.join(parti)

	def rang(self, q):
		"""0: name starts with text, 1: a word starts with text (or type / ensemble of a DAB-T2 station), 2: text is
		in the middle of the name, 3: text is only in the middle of the type or ensemble. None: no match at all."""
		if self.cheie.startswith(q):
			return 0
		in_nume = q in self.cheie
		if in_nume:
			if self.sufixe is None:
				cuv = cuvinte(self.text_cautat())
				self.sufixe = tuple(''.join(cuv[i:]) for i in range(1, len(cuv)))
			for s in self.sufixe:
				if s.startswith(q):
					return 1
		for a in self.alte:
			if a.startswith(q):
				return 1
		if in_nume:
			return 2
		for a in self.alte:
			if q in a:
				return 3
		return None

	def se_potriveste(self, q):
		"""The searched text (normalized) is in the name, type, or ensemble of the station."""
		if q in self.cheie:
			return True
		for a in self.alte:
			if q in a:
				return True
		return False

	def eticheta_acces(self):
		if self.acces == 'fta':
			return 'FTA'
		if self.acces == 'criptat':
			if not self.sisteme:
				return _('Criptat')
			nume = [_(_MSGID_OPTIUNI['sistem'][s]) if s in _MSGID_OPTIUNI['sistem'] else _NUME_SISTEM.get(s, s)
				for s in self.sisteme]
			if len(nume) > 2:
				return '%s +%d' % (nume[0], len(nume) - 1)
			return '/'.join(nume)
		return ''

	def eticheta_cod(self):
		return ETICHETA_COD.get(self.cod, '')

	def eticheta_pozitie(self):
		if self.tip == 'iptv':
			return 'IPTV'
		if self.tip == 'online':
			return 'Online'
		if self.tip == 'internet' and self.poz is None:
			return 'Internet'
		return text_pozitie(self.poz)

	def aplica_masurare(self, masurare):
		"""measurement = [height, progressive (1/0/-1), code] or None (back to what lamedb says)."""
		self.rez, self.rez_eticheta = self.rez_baza, self.rez_eticheta_baza
		self.cod, self.cod_sigur = self.cod_baza, self.cod_sigur_baza
		if not masurare:
			return
		try:
			inaltime, progresiv, cod = int(masurare[0]), int(masurare[1]), masurare[2]
		except (TypeError, ValueError, IndexError):
			return
		if inaltime > 0:
			categorie, linii = categorie_rezolutie(inaltime)
			self.rez = (categorie,)
			self.rez_eticheta = '%d%s' % (linii, {1: 'p', 0: 'i'}.get(progresiv, ''))
		if cod in ETICHETA_COD:
			self.cod, self.cod_sigur = cod, True

	def aplica_piste(self, trasaturi):
		"""features = HdsPisteCanale.features(record): ("Has" options, teletext is known, audio languages, DVB
		subtitle languages, teletext subtitle page languages[, (audio formats, mono / stereo / multi, number
		of audio tracks or None)]); None = channel without known tracks. Audio format: from tracks, otherwise
		from lamedb (fs_lamedb)."""
		self.stiut = bool(trasaturi)       # the channel has a record in the tracks database
		self.fs, self.ms, self.np = self.fs_lamedb, _GOL, None
		if not trasaturi:
			self.are = _ARE_TTX if self.ttx_lamedb else _GOL
			self.ls = self.lsd = self.lst = ()
			return
		are, tt_stiut, ls, lsd, lst = trasaturi[:5]
		are = set(are)
		if not tt_stiut and self.ttx_lamedb:
			are.add('ttx')
		self.are = frozenset(are)
		self.ls, self.lsd, self.lst = tuple(ls), tuple(lsd), tuple(lst)
		if len(trasaturi) > 5 and trasaturi[5]:
			fs, ms, np = trasaturi[5]
			if fs:
				self.fs = frozenset(fs)
			self.ms = frozenset(ms)
			self.np = np if isinstance(np, int) and np > 0 else None


def rez_din_tip_si_nume(stype, nume):
	"""Possible resolutions and label for an unwatched channel. A channel
	with type 0x1F whose name says UHD or 4K also falls under 4K, because some broadcasters send ultra on the HD
	type; the rest of the 0x1F channels remain HD until the height is measured upon viewing."""
	rez, et = REZ_DIN_TIP.get(stype, ()), ETICHETA_REZ_DIN_TIP.get(stype, '')
	if stype == 0x1F and nume and _NUME_ULTRA.search(nume):
		return ('1080', '4k'), 'HD/4K'
	return rez, et


def categorie_rezolutie(inaltime):
	"""Measured height -> (filter category, lines to display)."""
	if inaltime >= 1500:
		return '4k', 2160
	if inaltime >= 900:
		return '1080', 1080
	if inaltime >= 650:
		return '720', 720
	return 'sd', 576 if inaltime > 480 else inaltime


# ---------------------------------------------------------------- lamedb

# polarization from the satellite transponder row (lamedb: 0 horizontal, 1 vertical, 2 left circular, 3 right)
_POLARIZARE = {0: 'H', 1: 'V', 2: 'L', 3: 'R'}


def text_transponder(date):
	"""Transponder row from lamedb -> transponder for human: "11538 H" (satellite: frequency in MHz and
	polarization), "346 MHz" (cable: frequency in kHz in lamedb; terrestrial: in Hz); "" when the row is not understood."""
	try:
		if date.startswith('s '):
			c = date[2:].split(':')
			return ('%d %s' % ((int(c[0]) + 500) // 1000, _POLARIZARE.get(int(c[2]), ''))).strip()
		if date.startswith('c '):
			return '%d MHz' % ((int(date[2:].split(':')[0]) + 500) // 1000)
		if date.startswith('t '):
			return '%d MHz' % ((int(date[2:].split(':')[0]) + 500000) // 1000000)
	except (ValueError, IndexError):
		pass
	return ''


def citeste_lamedb(text, ritm=None):
	"""Public contract: lamedb text -> list of Channel, including inferred providers."""
	import io
	text = _text_lista_repede(text)
	def linii():
		yield from io.StringIO(text)
		if text.endswith('\n'):
			yield ''
	canale = list(_lamedb_randuri(linii(), Canal, ritm))
	furnizori_pe_transponder(canale)
	return canale


def canal_dvb(director, cheie):
	"""Read one visible service by normalized SID, namespace, TSID and ONID."""
	# Match only service headers. Names and provider data can also look like keys.
	campuri = ['0*%x' % int(p, 16) for p in cheie.split(':')]
	potrivire = re.compile(':'.join(campuri) + ':', re.I).match
	linii = _linii_index(os.path.join(director, 'lamedb'))
	try:
		return next(_lamedb_randuri(linii, Canal, potrivire=potrivire), None)
	finally:
		linii.close()


def _lamedb_randuri(linii, fabrica, ritm=None, potrivire=None):
	linii = iter(linii)
	if not next(linii, '').startswith('eDVB services /') or next(linii, '').strip() != 'transponders':
		return
	transpondere, frecvente = {}, {}
	for linie in linii:
		if linie.strip() == 'end':
			break
		if ritm is not None:
			ritm()
		cheie = linie.strip().lower()
		date = next(linii, '').strip()
		poz = None
		if date.startswith('s '):
			try:
				poz = int(date[2:].split(':')[4])
				if poz < 0:
					poz += 3600
			except (ValueError, IndexError):
				pass
		elif date.startswith('c '):
			poz = POZ_CABLU
		elif date.startswith('t '):
			poz = POZ_TERESTRU
		transpondere[_cheie_tp(cheie)] = poz
		frecvente[_cheie_tp(cheie)] = text_transponder(date)
		sfarsit = ''
		for sfarsit in linii:
			if sfarsit.strip() in ('/', 'end'):
				break
		if sfarsit.strip() == 'end':
			break
	if next(linii, '').strip() != 'services':
		return
	for linie in linii:
		if linie.strip() == 'end':
			break
		nume, date = next(linii, None), next(linii, None)
		if nume is None or date is None:
			break
		if potrivire is not None and not potrivire(linie.strip()):
			continue
		if ritm is not None:
			ritm()
		c = _canal_lamedb(linie.strip(), nume.rstrip('\r\n'), date.rstrip('\r\n'),
			transpondere, frecvente, fabrica)
		if c is not None:
			yield c


def _cheie_tp(cheie):
	parti = cheie.split(':')
	try:
		return (int(parti[0], 16), int(parti[1], 16), int(parti[2], 16))
	except (ValueError, IndexError):
		return None


def _canal_lamedb(cheie, nume, date, transpondere, frecvente=None, fabrica=Canal):
	parti = cheie.split(':')
	if len(parti) < 6:
		return None
	try:
		sid, ns, tsid, onid = int(parti[0], 16), int(parti[1], 16), int(parti[2], 16), int(parti[3], 16)
		stype = int(parti[4])
	except ValueError:
		return None
	if stype in TIPURI_RADIO:
		tip = 'radio'
	elif stype in TIPURI_TV:
		tip = 'tv'
	else:
		return None
	if nume_de_umplutura(nume):
		return None
	furnizor, caids, steaguri, vpid, vtype, tpid = '', [], 0, None, None, None
	formate = set()
	if len(date) > 1 and date[1] == ':':
		for camp in date.split(','):
			if len(camp) < 2 or camp[1] != ':':
				continue
			litera, valoare = camp[0], camp[2:]
			try:
				if litera == 'p':
					furnizor = valoare
				elif litera == 'C':
					caids.append(int(valoare, 16))
				elif litera == 'c':
					idx, val = int(valoare[:2]), int(valoare[2:], 16)
					if idx == 0:
						vpid = val
					elif idx == 2:
						tpid = val
					elif idx == 5:
						vtype = val
					elif idx in FORMAT_DIN_CACHE:
						formate.add(FORMAT_DIN_CACHE[idx])
				elif litera == 'f':
					steaguri = int(valoare, 16)
			except ValueError:
				continue
	else:
		furnizor = date
	if steaguri & DX_DONTSHOW or furnizor in FURNIZORI_PURTATORI:
		return None
	poz = transpondere.get((ns, tsid, onid))
	if poz is None:
		sus = ns >> 16
		if sus == 0xFFFF:
			poz = POZ_CABLU
		elif sus == 0xEEEE:
			poz = POZ_TERESTRU
		elif 0 < sus < 3600:
			poz = sus
	sisteme = []
	for caid in caids:
		s = sistem_caid(caid)
		if s not in sisteme:
			sisteme.append(s)
	if sisteme:
		sisteme = [s[0] for s in SISTEME if s[0] in sisteme] + ([SISTEM_ALT[0]] if SISTEM_ALT[0] in sisteme else [])
	if tip == 'radio':
		rez, rez_et, cod, sigur = (), '', '', False
	else:
		rez, rez_et = rez_din_tip_si_nume(stype, nume)
		declarat = COD_DIN_TIP.get(stype, '')
		if vtype is not None:
			cod, sigur = COD_DIN_VTYPE.get(vtype, 'alt'), True
		elif vpid is not None and declarat not in ('h264', 'h265'):
			cod, sigur = 'mpeg2', True
		else:
			# Video PID without type on a service declared H.264/H.265: not proof of MPEG-2 (a program that doesn't
			# know HEVC writes the PID and leaves the type empty, seen in the emulator's lamedb at type 0x1F)
			cod, sigur = declarat, False
	ref = '1:0:%X:%X:%X:%X:%X:0:0:0:' % (stype, sid, tsid, onid, ns)
	nume = nume.strip()
	fara_nume = ' SID 0x' in nume and _NUME_SCANARE.match(nume) is not None
	if furnizor.startswith('DVB-') and _FURNIZOR_SCANARE.match(furnizor):
		furnizor = ''
	return fabrica(nume, ref, '%x:%x:%x:%x' % (sid, ns, tsid, onid), tip, stype, poz, sisteme,
		'criptat' if caids or steaguri & DX_CODAT else 'fta', rez, rez_et, cod, sigur, radio=(tip == 'radio'), ttx_lamedb=tpid is not None,
		furnizor=furnizor, fara_nume=fara_nume, fs_lamedb=formate,
		tp=(frecvente or {}).get((ns, tsid, onid), ''))


# name and provider created at scan for a service found only in PAT, without SDT (lib/dvb/scan.cpp): "12271H
# SID 0x200" (satellite), "474000 SID 0x1" (cable, terrestrial); provider "DVB-S2 8PSK 12271H 39.0°E" or empty
_NUME_SCANARE = re.compile(r'^\d+[HV]? SID 0x[0-9a-fA-F]+$')
_FURNIZOR_SCANARE = re.compile(r'^DVB-[SCT]2? ')
# CSL1812A (Eduard, 18.12.2026, Astra 19.2E): placeholder names that broadcasters give to empty services (".", ".1.",
# ".2." ... on Sky Deutschland transponders). They sort first in every list ordered by name.
_NUME_UMPLUTURA = re.compile(r'^\.[0-9.]*$')


def nume_de_umplutura(nume):
	"""True for a service the user cannot recognise by name: no name in lamedb (empty; the kernel shows "(...)", or
	"<n/a>" in getContent) or a dot placeholder (".", ".1."). Lists made from lamedb (Satellites, All, providers, web,
	search, header numbers) skip them the same way; bouquets keep what the user put there."""
	nume = (nume or '').strip()
	return not nume or nume in ('(...)', '<n/a>') or _NUME_UMPLUTURA.match(nume) is not None


_UMPLUTURA = [None, frozenset()]


def texte_de_umplutura(citeste, cale='/etc/enigma2/lamedb'):
	"""Reference texts of the services without a usable name (nume_de_umplutura), read once per lamedb version (date and
	size of the file): citeste() -> [(reference text, name)] of every TV and radio service. Lists then read only their
	references, as before, and drop these; without lamedb (PC) it is read every time."""
	try:
		st = os.stat(cale)
		sem = (st.st_mtime, st.st_size)
	except OSError:
		sem = None
	if sem is not None and _UMPLUTURA[0] == sem:
		return _UMPLUTURA[1]
	try:
		rez = frozenset(r[0] for r in (citeste() or ()) if isinstance(r, tuple) and len(r) == 2 and nume_de_umplutura(r[1]))
	except Exception:
		rez = frozenset()
	if sem is not None:
		_UMPLUTURA[:] = [sem, rez]
	return rez


def furnizori_pe_transponder(canale):
	"""Services without a name, without a real provider, receive the most common provider from channels with names on
	the same transponder (same ns:tsid:onid key). Changes channels on the fly."""
	fara = [c for c in canale if c.fara_nume and not c.furnizor and c.cheie_mas]
	if not fara:
		return
	pe_tp = dict((c.cheie_mas[c.cheie_mas.find(':') + 1:], {}) for c in fara)
	for c in canale:
		if c.furnizor and not c.fara_nume and c.cheie_mas:
			d = pe_tp.get(c.cheie_mas[c.cheie_mas.find(':') + 1:])
			if d is not None:
				d[c.furnizor] = d.get(c.furnizor, 0) + 1
	for c in fara:
		d = pe_tp[c.cheie_mas[c.cheie_mas.find(':') + 1:]]
		if d:
			c.furnizor = sorted(d.items(), key=lambda x: (-x[1], x[0]))[0][0]
			c.cheie = normalizeaza(c.text_cautat())
			c.sufixe = None


# ---------------------------------------------------------------- rows that look the same

def _transponder_canal(c):
	"""Transponder of a DVB channel (namespace, TSID and ONID from its key); for a stream, its reference."""
	k = c.cheie_mas
	return k[k.find(':') + 1:] if k else c.ref


def _sid_canal(c):
	if not c.cheie_mas:
		return None
	try:
		return int(c.cheie_mas.split(':', 1)[0], 16)
	except ValueError:
		return None


def _imparte(lista, cheie):
	"""List split by key, in the order of the first appearance of each key."""
	grupe, ordine = {}, []
	for x in lista:
		k = cheie(x)
		if k not in grupe:
			grupe[k] = []
			ordine.append(k)
		grupe[k].append(x)
	return [grupe[k] for k in ordine]


def _texte_deosebire(canale):
	"""Different channels that look the same -> {id(channel): [parts that distinguish it]}: position, when they differ;
	among those at the same position, transponder (frequency and polarization), when they differ; among those on the
	same transponder, provider, when each has its own, otherwise SID (the same on all lists and satellite sites)."""
	rez = dict((id(c), []) for c in canale)
	pe_poz = _imparte(canale, lambda c: c.poz)
	for l1 in pe_poz:
		if len(pe_poz) > 1:
			for c in l1:
				t = c.eticheta_pozitie()
				if t:
					rez[id(c)].append(t)
		if len(l1) < 2:
			continue
		pe_tp = _imparte(l1, _transponder_canal)
		for l2 in pe_tp:
			if len(pe_tp) > 1:
				for c in l2:
					if c.tp:
						rez[id(c)].append(c.tp)
			if len(l2) < 2:
				continue
			furnizori = [c.furnizor for c in l2]
			if all(furnizori) and len(set(furnizori)) == len(furnizori):
				for c in l2:
					rez[id(c)].append(c.furnizor)
				continue
			for c in l2:
				sid = _sid_canal(c)
				if sid is not None:
					rez[id(c)].append('SID %d' % sid)
	return rez


def deosebiri_treptat(elemente, nume=None, vizibil=None, canal=None, pas=None):
	"""What distinguishes rows that otherwise look the same (same name, same signs), so the user knows which is
	which. elements: rows, in screen order; name(s): cheap name key (default Channel.key); visible(s): everything the
	row shows, as a tuple (requested only for names appearing at least twice; default displayed name and position);
	channel(s): row's Channel, or None for a row without a channel (default is actually it). The same channel twice
	in the list has nothing to distinguish it. Generator: a yield every `pas` rows. -> {id(s): text}, only for rows in
	a group of at least two different channels (chunks from _diff_texts, with " · " between them)."""
	nume = nume or (lambda c: c.cheie)
	vizibil = vizibil or (lambda c: (c.nume_afisat(), c.poz))
	canal = canal or (lambda c: c)
	pas = pas or PAS_TREPTAT
	pe_nume = {}
	for i, e in enumerate(elemente):
		if canal(e) is not None:
			pe_nume.setdefault(nume(e), []).append(e)
		if i % pas == pas - 1:
			yield
	rez = {}
	facute = 0
	for lista in pe_nume.values():
		if len(lista) < 2:
			continue
		for grup in _imparte(lista, vizibil):
			unice, vazute = [], set()
			for e in grup:
				c = canal(e)
				if id(c) not in vazute:
					vazute.add(id(c))
					unice.append(c)
			if len(unice) < 2:
				continue
			texte = _texte_deosebire(unice)
			for e in grup:
				t = u' · '.join(texte[id(canal(e))])
				if t:
					rez[id(e)] = t
		facute += len(lista)
		if facute >= pas:
			facute = 0
			yield
	return rez


def deosebiri(elemente, nume=None, vizibil=None, canal=None):
	"""deosebiri_treptat in one piece."""
	gen = deosebiri_treptat(elemente, nume, vizibil, canal)
	while True:
		try:
			next(gen)
		except StopIteration as gata:
			return gata.value


# ---------------------------------------------------------------- bouquets

# DAB+ relay listens on 8898 (Hds/DabT2/profil.py, DAB.port); references written before on 8888 (porturi_vechi)
# remain DAB+ stations until the bouquet is rebuilt
MARCAJ_DAB = '127.0.0.1:8898/dab/'
MARCAJE_DAB = (MARCAJ_DAB, '127.0.0.1:8888/dab/')
MARCAJ_T2 = '127.0.0.1:8889/t2/'


def _marcaj_dab(cale_simpla):
	"""DAB+ marker found in path (current or old port), otherwise None."""
	for m in MARCAJE_DAB:
		if m in cale_simpla:
			return m
	return None


def fisiere_buchete(director):
	"""Bouquets from bouquets.tv / bouquets.radio (FROM BOUQUET "..."), in order, without duplicates."""
	rez = []
	for index in ('bouquets.tv', 'bouquets.radio'):
		text = _citeste_text(os.path.join(director, index))
		if not text:
			continue
		for linie in text.splitlines():
			if 'FROM BOUQUET "' not in linie:
				continue
			nume = linie.split('FROM BOUQUET "', 1)[1].split('"', 1)[0]
			if nume and '/' not in nume and nume not in rez:
				rez.append(nume)
	for nume in ('userbouquet.hds_t2.tv', 'userbouquet.hds_abertis.tv', 'userbouquet.hds_dab.radio',
			'userbouquet.hdsdvbi.tv', 'userbouquet.hdsdvbi.radio'):
		if nume not in rez and os.path.isfile(os.path.join(director, nume)):
			rez.append(nume)
	# provider groups stay under a single row in bouquets.tv (Components/HdsIptvSurse.py): one extra level is followed
	if BUCHET_IPTV in rez:
		rez.extend(n for n in _grupe_iptv(director) if n not in rez)
	# location groups added by extensions (Components/HdsLocuriLista.py): only those already filled have a file
	for prefix in _prefixe_locuri():
		try:
			rez.extend(n for n in sorted(os.listdir(director)) if n.startswith(prefix) and n not in rez)
		except OSError:
			pass
	return rez


def _prefixe_locuri():
	try:
		from Components import HdsLocuriLista as L
		return [d['prefix'] for d in L.locuri()]
	except Exception:
		return []


def _marcaje_locuri():
	try:
		from Components import HdsLocuriLista as L
		return [d['marcaj'] for d in L.locuri()]
	except Exception:
		return []


BUCHET_IPTV = 'userbouquet.hdsiptv.tv'
_PREFIX_GRUPA_IPTV = 'subbouquet.hdsiptv_'
MARCAJ_IPTV = '127.0.0.1:8897/tv/'


def _grupe_iptv(director):
	text = _citeste_text(os.path.join(director, BUCHET_IPTV)) or ''
	rez = []
	for linie in text.splitlines():
		if 'FROM BOUQUET "' in linie:
			nume = linie.split('FROM BOUQUET "', 1)[1].split('"', 1)[0]
			if nume.startswith(_PREFIX_GRUPA_IPTV) and '/' not in nume:
				rez.append(nume)
	return rez


def citeste_buchet(text, nume_fisier, pozitii_feed=None, ritm=None):
	"""Public contract: streams of a bouquet -> list of Channel."""
	text = text_lista(text or '')
	return list(_buchet_randuri(lambda: text.splitlines(), nume_fisier, pozitii_feed, Canal, ritm))


def _intrari_buchet(linii):
	ref, descriere = None, None
	for linie in linii:
		linie = linie.rstrip('\r\n')
		if linie.startswith('#SERVICE '):
			if ref is not None:
				yield ref, descriere
			ref, descriere = linie[9:].strip(), None
		elif linie.startswith('#DESCRIPTION ') and ref is not None and descriere is None:
			descriere = linie[13:].strip()
	if ref is not None:
		yield ref, descriere


def _buchet_randuri(linii, nume_fisier, pozitii_feed, fabrica, ritm=None):
	pozitii_feed = pozitii_feed or {}
	grupa = ''
	if nume_fisier.startswith(_PREFIX_GRUPA_IPTV):
		for linie in linii():
			if linie.startswith('#NAME '):
				grupa = linie[6:].strip()
	radio_buchet = nume_fisier.endswith('.radio')
	marcaje_locuri = _marcaje_locuri()
	# top marker: in DAB+ / DVB-T2 satellite bouquets each assembly (feed) has a marker with its name
	# (Hds/DabT2/buchete.py, intrari_noi), followed by its stations
	marcaj = ''
	for ref, descriere in _cu_ritm(_intrari_buchet(linii()), ritm):
		parti = ref.split(':')
		if len(parti) > 1 and parti[1] == '64':
			# only our markers (1:64:4844xxxx, Hds/DabT2/bouquets.ref_marcaj) are assemblies; a marker set by a human
			# (e.g., "My favorites" in Favorites) is not the name of the station assembly below it
			nostru = len(parti) > 2 and parti[2].upper().startswith('4844') and len(parti[2]) == 8
			marcaj = ansamblu_din_marcaj(descriere or ':'.join(parti[11:])) if nostru else ''
			continue
		if len(parti) < 11 or not parti[10] or 'FROM BOUQUET' in ref:
			continue
		try:
			fel, steaguri, stype = int(parti[0]), int(parti[1]), int(parti[2] or '0', 16)
		except ValueError:
			continue
		if steaguri & 64 or (steaguri & 7) == 7:     # marker or directory
			continue
		cale = parti[10]
		nume = descriere or ':'.join(parti[11:]).strip()
		if not nume:
			continue
		cheie_mas = cheie_din_ref(ref)
		simpla = cale.replace('%3a', ':').replace('%3A', ':')
		marcaj_dab = _marcaj_dab(simpla)
		if marcaj_dab:
			feed = _feed_din_url(cale, marcaj_dab)
			c = fabrica(nume, ref, cheie_mas, 'dab', stype, pozitii_feed.get(('dab', feed)), (), 'fta', (), '', '',
				False, buchet=nume_fisier, radio=True, ansamblu=marcaj)
		elif MARCAJ_IPTV in simpla or (nume_fisier.startswith(_PREFIX_GRUPA_IPTV) or nume_fisier == BUCHET_IPTV) and '://' in simpla:
			# a channel from the human's provider, even when placed by the human in another bouquet; the provider group (#NAME) is also searched
			c = fabrica(nume, ref, cheie_mas, 'iptv', stype, None, (), None, (), '', '', False, buchet=nume_fisier, radio=False,
				ansamblu=grupa)
		elif any(m in simpla for m in marcaje_locuri):
			# a station of a location added by an extension, even when placed by the human in another bouquet
			c = fabrica(nume, ref, cheie_mas, 'online', stype, None, (), None, (), '', '', False, buchet=nume_fisier,
				radio=radio_buchet or stype in TIPURI_RADIO)
		elif MARCAJ_T2 in simpla:
			feed = _feed_din_url(cale, MARCAJ_T2)
			radio = stype in TIPURI_RADIO
			c = fabrica(nume, ref, cheie_mas, 't2', stype, pozitii_feed.get(('t2', feed)), (), None,
				*(((), '') if radio else rez_din_tip_si_nume(stype, nume)),
				'' if radio else COD_DIN_TIP.get(stype, ''), False, buchet=nume_fisier, radio=radio, ansamblu=marcaj)
		elif '://' in simpla:
			radio = radio_buchet or stype in TIPURI_RADIO
			c = fabrica(nume, ref, cheie_mas, 'internet', stype, None, (), None, (), '', '', False,
				buchet=nume_fisier, radio=radio)
		else:
			continue
		yield c


def _citeste_text(cale):
	try:
		with open(cale, 'rb') as f:
			return _text_lista_repede(f.read())
	except (IOError, OSError):
		return None


# 0.7.7 (UIF): text_lista (Components/HdsListeText) passes the surrogate expression over the entire text in one piece, in
# C, with the Python lock held: on the lamedb of 2,2 MB of a list of 23.920 services 0,3-0,5 s on ARM, twice (at read
# and in citeste_lamedb), and the enigma2 thread stayed 0,4-0,9 s while the index thread read the lamedb (measured on a
# SF8008). Same result, without the long chunk: a valid UTF-8 text (bytes) or without surrogates (str) has nothing to
# change; otherwise (old lists, with CP1252 bytes) text_lista in chunks of ~BUCATA_TEXT, each cut after a line end (the
# expression does not cross a line, and the 0x0A byte is not part of any UTF-8 sequence, so the decoding is the same).
BUCATA_TEXT = 65536


def _text_lista_repede(text):
	"""text_lista(text), with the same result, without holding the Python lock for long on a large text (see above)."""
	if not isinstance(text, (bytes, str)):
		return text_lista(text)
	if isinstance(text, bytes):
		try:
			return text.decode('utf-8')
		except UnicodeDecodeError:
			sep = b'\n'
	else:
		if text.isascii():
			return text
		try:
			text.encode('utf-8')
			return text
		except UnicodeEncodeError:
			sep = '\n'
	parti = []
	i, n = 0, len(text)
	while i < n:
		j = text.find(sep, i + BUCATA_TEXT - 1)
		j = n if j < 0 else j + 1
		parti.append(text_lista(text[i:j]))
		i = j
	return ''.join(parti)


# ---------------------------------------------------------------- DAB+ / DVB-T2 satellite bouquets in the channel list Stations
# are not in lamedb (they are streams from local relays), so they do not appear in "All", "Satellites" or "Providers", and with
# "more bouquets" off (default) their bouquet is not visible either. The channel list puts them in a folder in "Satellites"
# and the /channels page puts them in the bouquet list (Screens/ChannelSelection.py, canale_web.py). In addition:
# the "Internet channels (DVB-I)" bouquet (Plugins/SystemPlugins/HdsDvbI), always in the list, without any scan:
# with "more bouquets" off it also stays as a folder in "Satellites". Distribution streams from 30W (abertis type in
# Hds/DabT2) have their own bouquet, "Abertis 30°W" (Hds/DabT2/bouquets.BUCHET_ABERTIS), created only when it has
# programs.
BUCHETE_FLUXURI = (('dab', 'radio', 'userbouquet.hds_dab.radio'), ('t2', 'tv', 'userbouquet.hds_t2.tv'),
	('abertis', 'tv', 'userbouquet.hds_abertis.tv'),
	('dvbi', 'tv', 'userbouquet.hdsdvbi.tv'), ('dvbi', 'radio', 'userbouquet.hdsdvbi.radio'))
_buchete_fluxuri = {}


def fel_flux(ref_sau_cale):
	"""'dab' or 't2' for the reference (or path) of a DAB+ / DVB-T2 station from satellite, otherwise None."""
	c = (ref_sau_cale or '').replace('%3a', ':').replace('%3A', ':')
	if _marcaj_dab(c):
		return 'dab'
	if MARCAJ_T2 in c:
		return 't2'
	return None


def ref_buchet_flux(fisier):
	"""Folder reference of a bouquet, same as the row from bouquets.tv / bouquets.radio."""
	return '1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (2 if fisier.endswith('.radio') else 1, fisier)


def fel_buchet_flux(ref_sau_cale):
	"""'dab' / 't2' for the folder (its reference or path) of a DAB+ / DVB-T2 bouquet from satellite, otherwise None."""
	c = ref_sau_cale or ''
	for fel, _lista, fisier in BUCHETE_FLUXURI:
		if ('FROM BOUQUET "%s"' % fisier) in c:
			return fel
	return None


def buchete_fluxuri(lista, director=None):
	"""[(type, file)] of the 'tv' or 'radio' list that can be opened: the file exists and is listed in
	bouquets.<list> (eDVBDB loads a userbouquet only by index; a bouquet removed by the human from the list remains
	removed). Remembered by date and file size: filling the "Satellites" list costs a few os.stat."""
	director = director or DIRECTOR
	index = os.path.join(director, 'bouquets.%s' % lista)
	ale_listei = [(fel, f) for fel, l, f in BUCHETE_FLUXURI if l == lista]
	sem = _semnatura([index] + [os.path.join(director, f) for _fel, f in ale_listei])
	vechi = _buchete_fluxuri.get((director, lista))
	if vechi is not None and vechi[0] == sem:
		return vechi[1]
	text = _citeste_text(index) or ''
	rez = [(fel, f) for fel, f in ale_listei
		if os.path.isfile(os.path.join(director, f)) and ('FROM BOUQUET "%s"' % f) in text]
	_buchete_fluxuri[(director, lista)] = (sem, rez)
	return rez


def nume_buchet_flux(fel):
	"""Bouquet name, translated now (in the file #NAME is written in Romanian, at scan)."""
	if fel == 'dvbi':
		return _('Canale de pe internet (DVB-I)')
	if fel == 'abertis':
		return u'Abertis 30\u00b0W'
	return _('DAB+ din satelit') if fel == 'dab' else _('DVB-T2 din satelit')


def fel_dosar_text(fel):
	"""Folder type, under its name in the right panel of the list."""
	if fel == 'dvbi':
		return _('Canale primite prin internet, din listele DVB-I ale țării alese')
	if fel == 'abertis':
		return _('Canale terestre spaniole recepționate din satelit')
	return _('Posturi de radio DAB+ recepționate din satelit') if fel == 'dab' else _('Canale DVB-T2 recepționate din satelit')


def text_buchet_gol(fel, cuOk=True):
	"""What the user sees in an empty DAB+ / DVB-T2 bouquet: what it is and how it is filled. cuOk: in the bouquet list, where OK starts
	the search (arrows and OK only); without: on the web page."""
	ce, unde = _texte_gol(fel)
	if cuOk:
		if fel == 'dvbi':
			# no lists for country: OK chooses another country; otherwise OK searches now for the newest lists (ChannelSelection)
			ok = _('Apasă OK ca să alegi altă țară.') if dvbi_fara_liste()[0] else _(
				'Caut acum cele mai noi liste DVB-I și le adaug? Apasă OK.')
		else:
			ok = _('Apasă OK ca să cauți acum.')
		return ce + '\n\n' + ok + ' ' + unde
	return ce + '\n\n' + unde


def dvbi_fara_liste():
	"""(True, country) when the current DVB-I country has no lists in registries (Components/HdsDvbISetari.faraListe); otherwise (False, "")."""
	try:
		try:
			from Components.HdsDvbISetari import faraListe
		except ImportError:
			from HdsDvbISetari import faraListe
		return faraListe()
	except Exception as e:
		print('[HdsIndexCanale] starea DVB-I: %s' % e)
		return False, ''


def _nume_tara(cod):
	try:
		try:
			from Components.HdsListeCabluTerestru import nume_tara
		except ImportError:
			from HdsListeCabluTerestru import nume_tara
		return nume_tara(cod)
	except Exception:
		return cod


def _texte_gol(fel):
	if fel == 'dvbi':
		fara, tara = dvbi_fara_liste()
		if fara:
			return (_('Pentru %s nu sunt încă liste DVB-I publice (canale de televiziune prin internet). Receptorul verifică singur în fiecare zi și le adaugă când apar.') % _nume_tara(tara),
				_('Altă țară se alege în Meniu > Setări > Surse de pe internet > DVB-I.'))
		return (_('Aici apar singure canalele de pe internet (DVB-I) din listele publice ale țării tale, fără scanare și fără antenă, și se țin la zi din oră în oră.'),
			_('Țara și listele se schimbă în Meniu > Setări > Surse de pe internet > DVB-I.'))
	if fel == 'abertis':
		return (_('Aici apar canalele terestre spaniole recepționate din satelit. Lista e goală: încă nu ai căutat pe 30°V.'),
			_('Căutarea e în Meniu > Scanare > Satelit > DVB-T2 prin satelit.'))
	if fel == 'dab':
		return (_('Aici apar posturile de radio DAB+ recepționate din satelit. Lista e goală: încă nu ai căutat posturi DAB+.'),
			_('Căutarea e în Meniu > Scanare > Satelit > DAB+ prin satelit.'))
	return (_('Aici apar canalele DVB-T2 recepționate din satelit (televiziune terestră trimisă prin satelit). Lista e goală: încă nu ai căutat canale DVB-T2.'),
		_('Căutarea e în Meniu > Scanare > Satelit > DVB-T2 prin satelit.'))


def texte_dosar(fel, n):
	"""(up, down) for the folder row in the right panel of the list, above and below the broadcast bar: empty = what it is
	and where the search is; with stations = how many it has and how it is completed."""
	if not n:
		return _texte_gol(fel)
	if fel == 'dvbi':
		return (ngettext('%d canal', '%d canale', n) % n + '.',
			_('Lista se actualizează singură de pe internet, din oră în oră.'))
	if fel == 'dab':
		return (ngettext('%d post', '%d posturi', n) % n + '.',
			_('Lista se completează când cauți din nou în Meniu > Scanare > Satelit > DAB+ prin satelit.'))
	return (ngettext('%d canal', '%d canale', n) % n + '.',
		_('Lista se completează când cauți din nou în Meniu > Scanare > Satelit > DVB-T2 prin satelit.'))


def _semnatura(cai):
	rez = []
	for cale in cai:
		try:
			st = os.stat(cale)
			rez.append((cale, st.st_mtime, st.st_size))
		except OSError:
			rez.append((cale, None, None))
	return tuple(rez)


# ---------------------------------------------------------------- index


# Blocks limit both temporary code tables and memory retained by an old result.
PAS_COMPACT = 512
_CALDE = frozenset(('cheie', 'sufixe', 'masti', 'fara_nume', 'alte'))


class _TamponDuplicat(Canal):
	"""A single buffer reused for entries that do not reach the index."""
	__slots__ = ()


class _ValoriCompacte:
	__slots__ = ('valori', 'coduri', 'tabel')

	def __init__(self):
		from array import array
		self.valori, self.coduri, self.tabel = [], array('B'), {}

	def _cod(self, valoare):
		if self.tabel is None:
			self.tabel = {}
			for i, v in enumerate(self.valori):
				try:
					self.tabel[(type(v), v)] = i
				except TypeError:
					pass
		cheie = (type(valoare), valoare)
		try:
			return self.tabel[cheie]
		except (KeyError, TypeError):
			cod = len(self.valori)
			if cod >= (1 << (8 * self.coduri.itemsize)):
				from array import array
				self.coduri = array('H' if cod < 65536 else 'I', self.coduri)
			self.valori.append(valoare)
			try:
				self.tabel[cheie] = cod
			except TypeError:
				pass
			return cod

	def ia(self, i):
		return self.valori[self.coduri[i]]

	def pune(self, i, valoare):
		if i < len(self.coduri):
			vechi = self.ia(i)
			if vechi is valoare or (type(vechi) is type(valoare) and vechi == valoare):
				return
			# Repeated updates do not keep values that are out of use indefinitely.
			if len(self.valori) > 2 * len(self.coduri) + 256:
				from array import array
				valori, coduri = self.valori, self.coduri
				self.valori, self.coduri, self.tabel = [], array('B'), {}
				for cod in coduri:
					nou = self._cod(valori[cod])
					self.coduri.append(nou)
		cod = self._cod(valoare)
		if i == len(self.coduri):
			self.coduri.append(cod)
		else:
			self.coduri[i] = cod


class _TextCompact:
	__slots__ = ('date', 'offseturi', 'schimbari')

	def __init__(self):
		from array import array
		self.date, self.offseturi, self.schimbari = bytearray(), array('I', [0]), {}

	def ia(self, i):
		if i in self.schimbari:
			return self.schimbari[i]
		p = self.offseturi[i]
		if not self.date[p]:
			return None
		return self.date[p + 1:self.offseturi[i + 1]].decode('utf-8', 'surrogatepass')

	def pune(self, i, valoare):
		if i < len(self.offseturi) - 1:
			self.schimbari[i] = valoare
			return
		self.date.append(0 if valoare is None else 1)
		if isinstance(valoare, str):
			self.date.extend(valoare.encode('utf-8', 'surrogatepass'))
		elif valoare is not None:
			self.schimbari[i] = valoare
		self.offseturi.append(len(self.date))


class _BlocCanale:
	__slots__ = ('coloane', 'n')

	def __init__(self):
		self.n = 0
		self.coloane = {a: (_TextCompact() if a in ('nume', 'ref') else _ValoriCompacte())
			for a in Canal.__slots__ if a not in _CALDE}

	def incheie(self):
		for col in self.coloane.values():
			if isinstance(col, _ValoriCompacte):
				col.tabel = None


class _CanalCompact:
	__slots__ = ('_bloc', '_i', 'cheie', 'sufixe', 'masti', 'fara_nume', 'alte')


def _camp_compact(atribut):
	def ia(c):
		return c._bloc.coloane[atribut].ia(c._i)
	def pune(c, valoare):
		c._bloc.coloane[atribut].pune(c._i, valoare)
	return property(ia, pune)


for _a in Canal.__slots__:
	if _a not in _CALDE:
		setattr(_CanalCompact, _a, _camp_compact(_a))
for _a, _f in Canal.__dict__.items():
	if callable(_f) and _a != '__init__':
		setattr(_CanalCompact, _a, _f)


class ColoaneCanale:
	"""Sequence with stable identities; the constructor and photo add directly to the current block."""
	__slots__ = ('randuri', '_bloc')

	def __init__(self):
		self.randuri, self._bloc = [], None

	def _nou(self):
		if self._bloc is None or self._bloc.n == PAS_COMPACT:
			if self._bloc is not None:
				self._bloc.incheie()
			self._bloc = _BlocCanale()
		c = object.__new__(_CanalCompact)
		c._bloc, c._i = self._bloc, self._bloc.n
		self._bloc.n += 1
		return c

	def creeaza(self, *args, **kwargs):
		c = self._nou()
		Canal.__init__(c, *args, **kwargs)
		return c

	def adauga(self, c):
		self.randuri.append(c)

	def fotografie(self, c):
		r = self._nou()
		for a in Canal.__slots__:
			setattr(r, a, getattr(c, a))
		self.adauga(r)

	def incheie(self):
		for bloc in {c._bloc for c in self.randuri}:
			bloc.incheie()
		if self._bloc is not None:
			self._bloc.incheie()

	def __len__(self):
		return len(self.randuri)

	def __iter__(self):
		return iter(self.randuri)

	def __getitem__(self, i):
		return self.randuri[i]

	def __setitem__(self, i, valoare):
		self.randuri[i] = valoare

	def __eq__(self, alta):
		return self.randuri == (alta.randuri if isinstance(alta, ColoaneCanale) else alta)

	def __mul__(self, n):
		return self.randuri * n

	__rmul__ = __mul__

	def __add__(self, alta):
		return self.randuri + (alta.randuri if isinstance(alta, ColoaneCanale) else alta)

	def __radd__(self, alta):
		return alta + self.randuri

	def sort(self, *args, **kwargs):
		self.randuri.sort(*args, **kwargs)

	def index(self, *args):
		return self.randuri.index(*args)

# 0.7.7 (UIF): on the index thread, list.sort on the ~23.500 channels of a large list compares keys in C with the Python
# lock held, ~0,35 s on ARM, while the enigma2 thread cannot work. Index(complete=False) sorts them in chunks of
# BUCATA_SORTARE (each short) joined with heapq.merge (in Python, so the lock is passed on): same order, because the chunks
# are slices in order from the list, their sorting is stable, and merge takes from the previous chunk for equal keys.
BUCATA_SORTARE = 1000


def _cheie_ordine(c):
	return (c.fara_nume, not c.cheie, c.cheie, c.nume.lower())


def _sorteaza_pe_bucati(canale, cheie, bucata=None, ritm=None):
	"""channels.sort(key=key), in place and with the same order, without a sort in C longer than a chunk. rhythm:
	Rhythm, called at each channel (index thread pauses)."""
	bucata = bucata or BUCATA_SORTARE
	if len(canale) <= bucata:
		canale.sort(key=cheie)
		return
	import heapq
	chei = [cheie(c) for c in _cu_ritm(canale, ritm)]
	k = chei.__getitem__
	bucati = [sorted(range(i, min(i + bucata, len(canale))), key=k) for i in range(0, len(canale), bucata)]
	vechi = list(canale)
	canale[:] = [vechi[i] for i in _cu_ritm(heapq.merge(*bucati, key=k), ritm)]


def _randuri_index(bucati):
	"""Private rows reconstructed on the worker from frozen flat batches."""
	n = len(Canal.__slots__)
	for bucata in bucati:
		for i in range(0, len(bucata), n):
			yield bucata[i:i + n]


def _ingheata_index(x):
	"""Immutable transport for legacy reader values."""
	if isinstance(x, (dict, list, tuple, set, frozenset)):
		valori = x.items() if isinstance(x, dict) else x
		return (type(x), tuple(_ingheata_index(v) for v in valori))
	return (None, x)


def _dezgheata_index(x):
	"""Restore a private value on the worker."""
	fel, valori = x
	return valori if fel is None else fel(_dezgheata_index(v) for v in valori)


def _index_gata(gata):
	if threading.current_thread() is threading.main_thread():
		return gata.is_set()
	return gata.wait(0.001)


class _FotografieIndexSchimbata(Exception):
	"""Retry current preparation after its previous worker has stopped."""
	def __init__(self, gata):
		self.gata = gata


def _numere_optiuni(numar, ritm=None):
	"""Aggregate masks before the owner thread attaches translated labels."""
	cu_optiuni, pe_bit = {}, {}
	for g, masti in numar.items():
		total, valori = 0, {}
		for masca, n in masti.items():
			total += n
			while masca:
				if ritm is not None:
					ritm()
				bit = masca & -masca
				valori[bit] = valori.get(bit, 0) + n
				masca ^= bit
		cu_optiuni[g], pe_bit[g] = total, valori
	return cu_optiuni, pe_bit


class Index(object):
	def __init__(self, canale, complet=True, ritm=None):
		"""complete=False: only order and bits (no languages, masks and numbering), for an index made on one thread and
		finished on the enigma2 thread with aplica_treptat (Screens/HdsCautareCanale.py, background preparation). rhythm: Rhythm
		of the index thread (only with complete=False, at sorting)."""
		# base order: by name (without diacritics); names without any letter or number (e.g., ".") towards the end, and
		# services without a name (name created at scan) at the tail; filtering preserves the order
		if complet:
			canale.sort(key=_cheie_ordine)
		else:
			_sorteaza_pe_bucati(canale, _cheie_ordine, ritm=ritm)
		self.canale = canale
		self.grupe_online = ()  # (file, local identity, name, group), read along with the bouquets
		self.grupe_online_canale = {}
		self.numar_radacina_online = 0
		self.biti = {}
		for g in ('tip', 'rez', 'acces', 'cod', 'are', 'fsunet', 'msunet', 'psunet'):
			self.biti[g] = dict((v, 1 << k) for k, (v, _e) in enumerate(OPTIUNI_FIXE[g]))
		self.biti['sistem'] = dict((s[0], 1 << k) for k, s in enumerate(SISTEME + (SISTEM_ALT,)))
		pozitii = sorted(set(c.poz for c in canale if c.poz is not None), key=_cheie_ordine_poz)
		self.pozitii = pozitii
		self.biti['poz'] = dict((p, 1 << k) for k, p in enumerate(pozitii))
		self.masurari_aplicate = {}
		# view applied last time and its version (the object held, not its id, which can be reused)
		self.masurari_marcaj = (None, None)
		self.piste_aplicate = None
		self.limba_receptor = None
		self.nume_limba = _nume_limba_implicit
		self.limbi = {'lsunet': [], 'lsub': []}
		self.optiuni = {}
		self.cu_optiuni = dict((g, 0) for g in GRUPURI)
		# channel keys already calculated for the unique database (HdsBazaCanale.tabel_chei), made by build
		self.chei_baza = None
		if complet:
			self._limbi()
			for c in canale:
				self._masti(c)
			self._numara()

	def _limbi(self):
		for _pas in self._limbi_treptat():
			pass

	def _limbi_treptat(self, pas=None):
		"""Languages existing in tracks: first the receiver language, then by number of channels, then by name.
		"Sound" and "Subtitle" row bits are given in this order. Generator: a yield every `pas` channels."""
		pas = pas or PAS_TREPTAT
		numere = {'lsunet': {}, 'lsub': {}}
		for i, c in enumerate(self.canale):
			for l in c.ls:
				numere['lsunet'][l] = numere['lsunet'].get(l, 0) + 1
			for l in set(c.lsd) | set(c.lst):
				numere['lsub'][l] = numere['lsub'].get(l, 0) + 1
			if i % pas == pas - 1:
				yield
		for g in ('lsunet', 'lsub'):
			numar = numere[g]
			ordine = sorted(numar, key=lambda l: (l != self.limba_receptor, -numar[l], self.nume_limba(l).lower(), l))
			self.limbi[g] = ordine
			self.biti[g] = dict((l, 1 << k) for k, l in enumerate(ordine))

	def _masti(self, c):
		b = self.biti
		mt = b['tip'].get(c.tip, 0)
		mr = 0
		for r in c.rez:
			mr |= b['rez'].get(r, 0)
		ma = b['acces'].get(c.acces, 0)
		ms = 0
		for s in c.sisteme:
			ms |= b['sistem'].get(s, 0)
		mc = b['cod'].get(c.cod, 0)
		mp = b['poz'].get(c.poz, 0)
		mare = 0
		for v in c.are:
			mare |= b['are'].get(v, 0)
		mfs = 0
		for v in c.fs:
			mfs |= b['fsunet'].get(v, 0)
		mms = 0
		for v in c.ms:
			mms |= b['msunet'].get(v, 0)
		mps = b['psunet'].get(str(min(c.np, 3)), 0) if c.np else 0
		mls = 0
		for l in c.ls:
			mls |= b['lsunet'].get(l, 0)
		mld = mlt = 0
		for l in c.lsd:
			mld |= b['lsub'].get(l, 0)
		for l in c.lst:
			mlt |= b['lsub'].get(l, 0)
		c.m_lsd, c.m_lst = mld, mlt
		# in the order from GROUPS
		c.masti = (mt, mr, ma, ms, mc, mp, mare, mfs, mms, mps, mls, mld | mlt)

	def _numara(self):
		for _pas in self._numara_treptat():
			pass

	def _numara_treptat(self, pas=None, numai_numere=False):
		"""Display options: only those with at least one channel, in fixed order. cu_optiuni: how many channels have at
		least one option in each group (e.g., for how many channels is mono / stereo / multichannel sound known). Generator:
		a yield every `pas` channels; options change only once, at the end."""
		pas = pas or PAS_TREPTAT
		numar = dict((g, {}) for g in GRUPURI)
		cu_piste = 0
		for k, c in enumerate(self.canale):
			cu_piste += bool(c.stiut)
			for i, g in enumerate(GRUPURI):
				m = c.masti[i]
				if m:
					d = numar[g]
					d[m] = d.get(m, 0) + 1
			if k % pas == pas - 1:
				yield
		self._disc_piste = cu_piste
		if numai_numere:
			yield numar
			return
		self._pune_numere(numar)

	def _pune_numere(self, numar, pregatite=None):
		"""Build the small set of translated labels on the owner thread."""
		optiuni = {}
		self.cu_optiuni, pe_bit = _numere_optiuni(numar) if pregatite is None else pregatite
		for i, g in enumerate(GRUPURI):
			if g == 'sistem':
				lista = [(s[0], _(_MSGID_OPTIUNI['sistem'][s[0]]) if s[0] in _MSGID_OPTIUNI['sistem'] else s[1])
					for s in SISTEME + (SISTEM_ALT,)]
			elif g == 'poz':
				lista = [(p, text_pozitie(p)) for p in self.pozitii]
			elif g in ('lsunet', 'lsub'):
				lista = [(l, self.nume_limba(l)) for l in self.limbi[g]]
			else:
				msgid = _MSGID_OPTIUNI.get(g, {})
				lista = [(v, _(msgid[v]) if v in msgid else e) for v, e in OPTIUNI_FIXE[g]]
			rez = []
			for v, eticheta in lista:
				bit = self.biti[g].get(v, 0)
				n = pe_bit[g].get(bit, 0)
				if n:
					rez.append((v, eticheta, n))
			optiuni[g] = rez
		self.optiuni = optiuni

	def grupuri_vizibile(self, fara_imagine=False):
		"""Groups with at least two used options (one with a single option has nothing to choose); track rows from an
		option (see GRUPURI_PISTE). fara_imagine: without video resolution and encoding (only radio is searched, see
		numai_radio)."""
		return [g for g in GRUPURI if len(self.optiuni.get(g, ())) >= (1 if g in GRUPURI_PISTE else 2) and
			not (fara_imagine and g in GRUPURI_IMAGINE)]

	def eticheta_titlu(self, g, eticheta):
		"""How a chosen option is written in the screen title ("English audio")."""
		prefix = _(_MSGID_PREFIX[g]) if g in _MSGID_PREFIX else PREFIX_TITLU.get(g)
		return prefix % eticheta if prefix else eticheta

	def parti_titlu(self, selectie):
		"""Chosen filters, one chunk per row, in row order: options of the same row separated with " / ",
		under the row prefix only once ("Mono / Stereo audio", "audio tracks: 1 / 2", "MPEG-2 / H.264")."""
		parti = []
		for g in GRUPURI:
			alese = selectie.get(g) or ()
			if not alese:
				continue
			etichete = [eticheta for v, eticheta, _n in self.optiuni.get(g, ()) if v in alese]
			if etichete:
				parti.append(self.eticheta_titlu(g, ' / '.join(etichete)))
		return parti

	def canale_cu_piste(self):
		"""How many channels have a record in the tracks database (teletext from lamedb alone is not enough)."""
		if hasattr(self, '_disc_piste'):
			return self._disc_piste
		return sum(1 for c in self.canale if c.stiut)

	def aplica_masurari(self, masurari):
		"""measurements: {key: [height, progressive, code]}. Only what has changed is redone. A look over the unique
		database (HdsIndexCanale.measurements().all(), with `versiune`) same and with the same version as last time =
		nothing to do; otherwise it is read once, row by row."""
		if masurari is None:
			masurari = {}
		self._chei_in_folosinta()
		v = getattr(masurari, 'versiune', None)
		if v is not None and self.masurari_marcaj[0] is masurari and self.masurari_marcaj[1] == v:
			return False
		marcaj = (masurari, v) if v is not None else (None, None)
		if not isinstance(masurari, dict):
			masurari = dict(masurari.items())
		schimbat = False
		vechi = self.masurari_aplicate
		chei = set(vechi) | set(masurari)
		if not chei:
			self.masurari_marcaj = marcaj
			return False
		dupa_cheie = None
		for k in chei:
			nou = masurari.get(k)
			if vechi.get(k) == nou:
				continue
			if dupa_cheie is None:
				dupa_cheie = {}
				for c in self.canale:
					if c.cheie_mas is not None:
						dupa_cheie.setdefault(c.cheie_mas, []).append(c)
			for c in dupa_cheie.get(k, ()):
				c.aplica_masurare(nou)
				self._masti(c)
				schimbat = True
		self.masurari_aplicate = dict((k, list(v)) for k, v in masurari.items())
		self.masurari_marcaj = marcaj
		if schimbat:
			self._numara()
		return schimbat

	def _chei_in_folosinta(self):
		"""Keys of this index, already calculated (build), go into HdsBazaCanale.key before passing over the database: an
		assignment, on the enigma2 thread. Without table (index made differently), key() calculates as before."""
		if self.chei_baza is not None:
			B = _modul_baza()
			if B is not None:
				B.tine_minte_chei(self.chei_baza)

	def la_zi(self, masurari, versiune_piste, limba_receptor=None):
		"""The index already has the current measurements and tracks (same views, same versions): nothing to redo."""
		v = getattr(masurari, 'versiune', None)
		if v is None or self.masurari_marcaj != (masurari, v):
			return False
		return versiune_piste is not None and self.piste_aplicate == (versiune_piste, None, limba_receptor)

	def aplica_treptat(self, masurari, trasaturi, versiune=None, limba_receptor=None, nume_limba=None,
			pas=None):
		"""Capture on the owner thread, compute privately, publish a current generation.
		ASTEPTARE_INDEX means that the caller should resume on a later timer tick.
		Closing the iterator cancels publication; workers never read live views.
		"""
		global _GENERATIE_INDEX
		_GENERATIE_INDEX += 1
		generatie = _GENERATIE_INDEX
		while True:
			try:
				yield from self._aplica_fotografie_treptat(masurari, trasaturi, versiune, limba_receptor,
					nume_limba, pas, generatie)
				return
			except _FotografieIndexSchimbata as schimbare:
				# Coalesce updates while the cancelled worker finishes, without blocking the owner.
				while schimbare.gata is not None and not _index_gata(schimbare.gata):
					if generatie != _GENERATIE_INDEX:
						raise RuntimeError(_('Pregătirea indexului a fost înlocuită.'))
					yield ASTEPTARE_INDEX
				if generatie != _GENERATIE_INDEX:
					raise RuntimeError(_('Pregătirea indexului a fost înlocuită.'))
				yield ASTEPTARE_INDEX
				B = _modul_baza()
				if versiune is not None and B is not None and isinstance(trasaturi, B.Vedere):
					versiune = trasaturi.versiune

	def _aplica_fotografie_treptat(self, masurari, trasaturi, versiune, limba_receptor, nume_limba,
			pas, generatie):
		"""One attempt; ordinary version changes restart the same public iterator."""
		if generatie != _GENERATIE_INDEX:
			raise RuntimeError(_('Pregătirea indexului a fost înlocuită.'))
		pas = pas or PAS_TREPTAT
		felie = _FelieCaptura(min(pas, 32))
		self._chei_in_folosinta()
		B = _modul_baza()
		masurari = {} if masurari is None else masurari
		piste_marcaj = (versiune, id(trasaturi) if versiune is None else None, limba_receptor)
		v_piste = trasaturi.versiune if B is not None and isinstance(trasaturi, B.Vedere) else None
		paze, fotografii, vederi = [], {}, []
		for vedere in (masurari, trasaturi):
			if B is not None and isinstance(vedere, B.Vedere):
				baza = vedere._b
				identitate = id(baza)
				if identitate not in fotografii:
					globala = B.baza_existenta() is baza
					for _pas in baza.pregateste_index():
						if generatie != _GENERATIE_INDEX:
							raise RuntimeError(_('Pregătirea indexului a fost înlocuită.'))
						yield ASTEPTARE_INDEX
						if globala and B.baza_existenta() is not baza:
							raise RuntimeError(_('Baza canalelor s-a schimbat în timpul pregătirii indexului.'))
					if globala and B.baza_existenta() is not baza:
						raise RuntimeError(_('Baza canalelor s-a schimbat în timpul pregătirii indexului.'))
					fotografii[identitate] = baza.fotografie_index()
					paze.append((baza, baza._c, [], globala))
				for b, _c, versiuni, _g in paze:
					if b is baza:
						versiuni.append((vedere, vedere.versiune))
				vederi.append((identitate, vedere._functie))
			else:
				# Legacy dictionaries and custom readers are sampled only here.
				date = {}
				for i, c in enumerate(self.canale):
					k = c.cheie_mas
					if k and k not in date and vedere is not None:
						date[k] = _ingheata_index(vedere.get(k))
					if felie.gata():
						yield
				vederi.append((None, MappingProxyType(date)))
		# Loading a view may have initialized its version during capture.
		if versiune is not None and v_piste is not None and trasaturi.versiune != v_piste:
			piste_marcaj = (trasaturi.versiune, None, limba_receptor)
		v = getattr(masurari, 'versiune', None)
		marcaj = (masurari, v) if v is not None else (None, None)
		canale = ColoaneCanale()
		for i, c in enumerate(self.canale):
			canale.fotografie(c)
			if felie.gata():
				if generatie != _GENERATIE_INDEX:
					raise RuntimeError(_('Pregătirea indexului a fost înlocuită.'))
				yield
		canale.incheie()
		if nume_limba is not None:
			nume_limba(limba_receptor or '')
		biti = _ingheata_index(self.biti)
		fotografii = tuple(fotografii.items())
		vederi = tuple(vederi)
		pozitii = tuple(self.pozitii)
		oprit, nume_gata, gata = threading.Event(), threading.Event(), threading.Event()
		pornit = [False]
		rez, nume = {}, {}

		def verifica():
			if generatie != _GENERATIE_INDEX:
				raise RuntimeError(_('Pregătirea indexului a fost înlocuită.'))
			for baza, randuri, versiuni, globala in paze:
				if (baza._c is not randuri or
						baza._stare == B.OPRIT or baza._oprire or
						(globala and B.baza_existenta() is not baza)):
					raise RuntimeError(_('Baza canalelor s-a schimbat în timpul pregătirii indexului.'))
				if any(vedere.versiune != ve for vedere, ve in versiuni):
					raise _FotografieIndexSchimbata(gata if pornit[0] else None)

		def calculeaza():
			threading.current_thread().name = 'HdsIndexAplicare'
			# Same checkpoint, including pause after key; no locks held.
			ritm = Ritm(cu_pauze=lambda: not oprit.is_set())
			try:
				chei = B.tabel_chei(c.cheie_mas for c in canale) if B else {}
				decodate = {}
				for k, f in fotografii:
					functii = tuple(functie for identitate, functie in vederi if identitate == k)
					decodate[k] = B.desface_fotografie_index(f, set(chei.values()), functii, oprit.is_set, ritm)
				if oprit.is_set():
					return
				pozitii_vederi = {}
				date = []
				for identitate, functie in vederi:
					if identitate is None:
						date.append(dict((k, _dezgheata_index(x)) for k, x in functie.items()))
					else:
						pozitie = pozitii_vederi.get(identitate, 0)
						pozitii_vederi[identitate] = pozitie + 1
						valori = dict((k, r[pozitie]) for k, r in decodate[identitate][0].items())
						date.append(dict((k, valori.get(canonica)) for k, canonica in chei.items()))
				m, p = date
				x = object.__new__(Index)
				x.biti, x.pozitii, x.canale = _dezgheata_index(biti), pozitii, canale
				x.masurari_aplicate = {}
				x.limba_receptor = limba_receptor
				x.limbi = {'lsunet': [], 'lsub': []}
				limbi = set()
				for c in canale:
					ritm()
					if oprit.is_set():
						return
					k = c.cheie_mas
					masurare = m.get(k) if k else None
					if masurare:
						c.aplica_masurare(masurare)
						x.masurari_aplicate[k] = list(masurare)
					c.aplica_piste(p.get(k) if k else None)
					limbi.update(c.ls)
					limbi.update(c.lsd)
					limbi.update(c.lst)
				rez['limbi'] = tuple(limbi)
				while not nume_gata.wait(0.05):
					if oprit.is_set():
						return
				x.nume_limba = nume.__getitem__
				for _ in x._limbi_treptat(pas):
					ritm()
					if oprit.is_set():
						return
				for c in x.canale:
					ritm()
					if oprit.is_set():
						return
					x._masti(c)
				for numere in x._numara_treptat(pas, numai_numere=True):
					ritm()
					if oprit.is_set():
						return
				canale.incheie()
				rez['index'], rez['numere'] = x, _numere_optiuni(numere, ritm)
				rez['sarite'] = dict((k, v[1]) for k, v in decodate.items())
				decodate.clear()
				date[:] = []
			except Exception as e:
				rez['eroare'] = e
			finally:
				gata.set()

		try:
			verifica()
			_thread.start_new_thread(calculeaza, ())
			pornit[0] = True
			while not gata.is_set():
				verifica()
				if 'limbi' in rez and not nume_gata.is_set():
					functie = nume_limba or self.nume_limba
					nume.update((l, functie(l)) for l in rez['limbi'])
					nume_gata.set()
				# UI returns to loop; only synchronous consumers wait here.
				_index_gata(gata)
				yield ASTEPTARE_INDEX
			verifica()
			if 'eroare' in rez:
				raise rez['eroare']
			x = rez['index']
			x.nume_limba = nume_limba or self.nume_limba
			x._pune_numere(None, pregatite=rez['numere'])
			verifica()
			for baza, _randuri, _v, _g in paze:
				baza._sarite.update(rez['sarite'][id(baza)])
			# No yield across publication: observers see the complete new state.
			self.__dict__.update((a, getattr(x, a)) for a in ('canale', 'biti', 'limbi',
				'optiuni', 'cu_optiuni', 'masurari_aplicate', 'nume_limba', 'limba_receptor', '_disc_piste'))
			self.masurari_marcaj, self.piste_aplicate = marcaj, piste_marcaj
		finally:
			oprit.set()

	def aplica_piste(self, trasaturi, versiune=None, limba_receptor=None, nume_limba=None):
		"""features: {key: HdsPisteCanale.features(record)} (HdsPisteCanale.Database.features()). version: of
		the database; same version twice = nothing to do. -> True if something changed."""
		marcaj = (versiune, id(trasaturi) if versiune is None else None, limba_receptor)
		if versiune is not None and marcaj == self.piste_aplicate:
			return False
		self._chei_in_folosinta()
		if nume_limba is not None:
			self.nume_limba = nume_limba
		self.limba_receptor = limba_receptor
		trasaturi = trasaturi or {}
		for c in self.canale:
			c.aplica_piste(trasaturi.get(c.cheie_mas) if c.cheie_mas else None)
		self._limbi()
		for c in self.canale:
			self._masti(c)
		self._numara()
		self.piste_aplicate = marcaj
		return True

	def conditii(self, selectie):
		"""Chosen groups of the selection: [(group index in GROUPS, mask of chosen options, type)], OR in group (mask),
		AND between groups. type: None, or (dvb, ttx) for subtitle language coupled with "DVB Subtitles" and/or "Teletext"
		chosen at "Has": language is searched only in the chosen type."""
		selectie = selectie or {}
		fel_sub = set(selectie.get('are') or ())
		cuplat = bool(selectie.get('lsub')) and bool(fel_sub) and fel_sub <= set(('subdvb', 'subttx'))
		i_lsub = GRUPURI.index('lsub')
		rez = []
		for i, g in enumerate(GRUPURI):
			valori = selectie.get(g)
			if not valori:
				continue          # group without chosen options: does not filter
			m = 0
			for v in valori:
				m |= self.biti[g].get(v, 0)
			fel = ('subdvb' in fel_sub, 'subttx' in fel_sub) if (i == i_lsub and cuplat) else None
			rez.append((i, m, fel))
		return rez

	@staticmethod
	def masca(c, i, fel):
		"""Channel mask in group i, as in conditions(): for coupled subtitle language, only the chosen type."""
		if fel is None:
			return c.masti[i]
		dvb, ttx = fel
		return (c.m_lsd if dvb else 0) | (c.m_lst if ttx else 0)

	def numara_fatetat_treptat(self, canale, selectie, pas=None):
		"""Number of each option with the given selection ("faceted" count): option X from group G = how many channels
		from `canale` have X and pass ALL other chosen groups (in G itself options are added with OR, so checking X is
		not stopped by what is already checked in G); with nothing chosen, numbers from the whole list. A single pass: each
		channel counts how many chosen groups it does not pass; 0 = enters all group options, exactly 1 (group G)
		= only G's options. Generator: a yield every `pas` channels; at the end returns {group: {value: n}} (with
		0 for options without any channel)."""
		pas = pas or PAS_TREPTAT
		cond = self.conditii(selectie)
		felie = _FelieCaptura(pas)
		fel_i = dict((i, fel) for i, _m, fel in cond)
		numar = [{} for _g in GRUPURI]
		grupuri = range(len(GRUPURI))
		for k, c in enumerate(canale):
			if felie.gata():
				yield
			rata = None
			n = 0
			for i, m, fel in cond:
				if felie.gata():
					yield
				if not (self.masca(c, i, fel) & m):
					n += 1
					if n > 1:
						break
					rata = i
			if n == 0:
				for i in grupuri:
					if felie.gata():
						yield
					mk = self.masca(c, i, fel_i.get(i))
					if mk:
						d = numar[i]
						d[mk] = d.get(mk, 0) + 1
			elif n == 1:
				if felie.gata():
					yield
				mk = self.masca(c, rata, fel_i.get(rata))
				if mk:
					d = numar[rata]
					d[mk] = d.get(mk, 0) + 1
		rez = {}
		for i, g in enumerate(GRUPURI):
			biti = self.biti.get(g, {})
			valori = {}
			for v, bit in biti.items():
				n = 0
				for mk, k in numar[i].items():
					if mk & bit:
						n += k
					if felie.gata():
						yield
				valori[v] = n
				if felie.gata():
					yield
			rez[g] = valori
		i_are = GRUPURI.index('are')
		if any(fel is not None for _i, _m, fel in cond) and i_are in fel_i:
			# subtitle language coupled with "Has": what would remain with an option X from "Has" depends on X (language is
			# searched in X's type), so the "Has" row is counted separately, one pass per option (only in this rare case)
			alte = [(i, m, fel) for i, m, fel in cond if i != i_are]
			for v, bit in self.biti['are'].items():
				fel_v = ((v == 'subdvb', v == 'subttx') if v in ('subdvb', 'subttx') else None)
				cond_v = [(i, m, fel_v if fel is not None else None) for i, m, fel in alte]
				n = 0
				for k, c in enumerate(canale):
					if felie.gata():
						yield
					if c.masti[i_are] & bit and all(self.masca(c, i, fel) & m for i, m, fel in cond_v):
						n += 1
				rez['are'][v] = n
		return rez

	def numara_fatetat(self, canale, selectie):
		"""numara_fatetat_treptat in one piece."""
		gen = self.numara_fatetat_treptat(canale, selectie)
		while True:
			try:
				next(gen)
			except StopIteration as gata:
				return gata.value

	def canale_pentru_text(self, text=''):
		"""Channels matching the text (name; for DAB/T2 stations also the type and ensemble, as it filters), in index order,
		without filters: base of the numbers next to options when searching for text. Without text: the entire index (the
		list itself, not copied)."""
		q = normalizeaza(text)
		if not q:
			return self.canale
		return [c for c in self.canale if q in c.cheie or (c.alte and c.se_potriveste(q))]

	def cauta_treptat(self, text='', selectie=None, pas=25):
		"""Same search and same numbers, with temporal yield between channels.

		The rank has four values; stable buckets keep the exact sort order without
		a heavy sort on the interface thread. Native rows are also prepared in slices.
		"""
		q = normalizeaza(text)
		selectie = {g: set(v) for g, v in (selectie or {}).items()}
		cond = self.conditii(selectie)
		felie = _FelieCaptura(pas)
		baza = [] if q else self.canale
		rezultate, cosuri = [], {}
		for c in self.canale:
			potrivit = not q or q in c.cheie or (c.alte and c.se_potriveste(q))
			if potrivit:
				if q:
					baza.append(c)
				if all(self.masca(c, i, fel) & m for i, m, fel in cond):
					if q:
						cosuri.setdefault((c.fara_nume, c.rang(q)), []).append(c)
					else:
						rezultate.append(c)
			if felie.gata():
				yield
		for cheie in sorted(cosuri):
			for c in cosuri[cheie]:
				rezultate.append(c)
				if felie.gata():
					yield
		fatete = None
		if q or cond:
			fatete = yield from self.numara_fatetat_treptat(baza, selectie, pas=pas)
		randuri, pozitii = [], {}
		for i, c in enumerate(rezultate):
			randuri.append((c,))
			pozitii.setdefault(c.cheie_mas or cheie_din_ref(c.ref) or c.ref, i)
			if felie.gata():
				yield
		return rezultate, fatete, randuri, pozitii

	def filtreaza(self, text='', selectie=None):
		"""-> Channel list. The text is searched in the name (without diacritics, spaces, signs); selection = {group: set(values)}."""
		q = normalizeaza(text)
		conditii = self.conditii(selectie)
		canale = self.canale
		if q:
			# the name, then (only for DAB/T2 stations) the type and ensemble: "DAB+", "DVB-T2", "DR Deutschland"
			canale = [c for c in canale if q in c.cheie or (c.alte and c.se_potriveste(q))]
		for i, m, fel in conditii:
			if fel is not None:
				dvb, ttx = fel
				canale = [c for c in canale if (dvb and c.m_lsd & m) or (ttx and c.m_lst & m)]
			else:
				canale = [c for c in canale if c.masti[i] & m]
		if q:
			# unnamed services remain at the end even when the text matches them better (provider, "SID")
			canale = sorted(canale, key=lambda c: (c.fara_nume, c.rang(q)))
		elif canale is self.canale:
			canale = list(canale)
		return canale


def _nume_limba_implicit(cod):
	return (cod or '').upper()


def titlu_cautare(titlu, text, parti, maxim=None, incape=None):
	"""Search title: "<title>: "<text>", <row filters>". maximum: how many characters fit in the on-screen title; fits:
	instead of its maximum, a function (text) -> True when the text fits in the on-screen title (width measured with the skin
	title font, Screens/HdsCautareCanale.py: wide letters, like "Â", no longer exceed its end). Pieces that no longer fit
	are replaced with "... (+N)" (N = how many pieces are no longer visible), not cut in the middle of a word; a single piece
	that is too long is cut at the letter, with "..."."""
	bucati = (['„%s”' % text] if text else []) + list(parti)
	if not bucati:
		return titlu
	rez = titlu + ': ' + ', '.join(bucati)
	dupa_latime = incape is not None
	if not dupa_latime:
		if maxim is None:
			return rez
		incape = lambda s: len(s) <= maxim
	if incape(rez):
		return rez
	for k in range(len(bucati) - 1, 0, -1):
		cap = titlu + ': ' + ', '.join(bucati[:k])
		coada = ' … (+%d)' % (len(bucati) - k)
		if incape(cap + coada):
			return cap + coada
	coada = ' (+%d)' % (len(bucati) - 1) if len(bucati) > 1 else ''
	prima = titlu + ': ' + bucati[0]
	if not dupa_latime:
		return prima[:max(len(titlu) + 3, maxim - len(coada) - 1)].rstrip() + '…' + coada
	# by width: the longest beginning that fits with "..." (at least the title and ": "), searched by bisection
	jos, sus = len(titlu) + 3, len(prima)
	while jos < sus:
		n = (jos + sus + 1) // 2
		if incape(prima[:n].rstrip() + '…' + coada):
			jos = n
		else:
			sus = n - 1
	return prima[:jos].rstrip() + '…' + coada


# ---------------------------------------------------------------- loading, with memory

_memorie = {'semnatura': None, 'index': None}


class _SchimbariListe:
	"""Local notifications for lamedb/bouquets, without file inventory on every zap."""
	def __init__(self, director):
		self.director, self.fd, self.generatie = director, None, 0
		self._citire = None
		self._semn = None
		self._ultima = -10.0
		try:
			import ctypes
			libc = ctypes.CDLL(None, use_errno=True)
			fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
			if fd < 0:
				raise OSError('inotify_init1')
			# MODIFY, ATTRIB, CLOSE_WRITE, MOVED_FROM/TO, CREATE/DELETE, DELETE_SELF/MOVE_SELF.
			if libc.inotify_add_watch(fd, os.fsencode(director), 0xFCE) < 0:
				os.close(fd)
				raise OSError('inotify_add_watch')
			self.fd = fd
		except (ImportError, AttributeError, OSError, TypeError):
			pass

	def semn(self):
		if self.fd is not None:
			import struct
			try:
				date = os.read(self.fd, 65536)
			except BlockingIOError:
				return self.generatie
			except OSError:
				os.close(self.fd)
				self.fd = None
				self.generatie += 1
			else:
				p, schimbat = 0, False
				while p + 16 <= len(date):
					_wd, mask, _cookie, n = struct.unpack_from('=iIII', date, p)
					nume = date[p + 16:p + 16 + n].split(b'\0', 1)[0]
					p += 16 + n
					if nume in (b'lamedb', b'lamedb5') or nume.endswith((b'.tv', b'.radio')) or mask & 0xEC00:
						schimbat = True
					if mask & 0x8C00:  # director mutat/sters, watch pierdut
						os.close(self.fd)
						self.fd = None
						break
				if schimbat:
					self.generatie += 1
				if self.fd is not None:
					return self.generatie
		# Without inotify, the inventory remains on the worker. GUI reading does not wait for the disk.
		if self._citire is not None and self._citire.get('gata'):
			cerere, self._citire = self._citire, None
			if 'semn' in cerere and cerere['semn'] != self._semn:
				self._semn = cerere['semn']
				self.generatie += 1
		acum = time.monotonic()
		if self._citire is None and acum - self._ultima >= 1.0:
			self._ultima = acum
			cerere = self._citire = {}
			def citeste():
				try:
					cerere['semn'] = semnatura(self.director)
				finally:
					cerere['gata'] = True
			try:
				_thread.start_new_thread(citeste, ())
			except Exception:
				self._citire = None
		return self.generatie


_schimbari_liste = {}


def semnatura_liste_rapida(director=DIRECTOR):
	"""List source generation; no reading of bouquets on the calling thread."""
	observator = _schimbari_liste.get(director)
	if observator is None:
		observator = _schimbari_liste[director] = _SchimbariListe(director)
	return observator.semn()


def semnatura(director=DIRECTOR, pozitii_feed=None):
	"""What must remain the same as the memory index to be valid: lamedb and bouquets (date, size) and stream
	positions. A few os.stat."""
	buchete = fisiere_buchete(director)
	cai = [os.path.join(director, 'lamedb')] + [os.path.join(director, b) for b in buchete]
	# Accounts can renew their state without changing the list. Only the already public
	# structure of the groups influences the index, not the account file date.
	import hashlib
	grupe = tuple(_grupe_online(director, []))
	structura = hashlib.sha256(json.dumps(grupe, ensure_ascii=True, separators=(',', ':')).encode('utf-8')).hexdigest()
	online = (os.path.join(director, 'hds_iptv', 'surse.json'), structura, len(grupe))
	return (director, _semnatura(cai) + (online,), tuple(sorted((pozitii_feed or {}).items(), key=repr)))


def _linii_index(cale, buchet=False):
	try:
		f = open(cale, 'r', encoding='utf-8', errors='surrogateescape', newline=None if buchet else '\n')
	except (IOError, OSError):
		return
	# An error after opening cancels the construction, without declaring a partially read list as complete.
	with f:
		ultima = ''
		for linie in f:
			ultima = linie
			linie = _text_lista_repede(linie)
			if buchet:
				yield from linie.splitlines()
			else:
				yield linie
		if not buchet and ultima.endswith('\n'):
			yield ''


def construieste(director=DIRECTOR, pozitii_feed=None, complet=True, ritm=None):
	"""Private index built directly on columns, only from files, without enigma calls."""
	sem = semnatura(director, pozitii_feed)
	buchete = fisiere_buchete(director)
	grupe_online = _grupe_online(director, buchete)
	canonice = {g[0] for g in grupe_online}
	unice = ColoaneCanale()
	vazute, grupe_online_canale = {}, {}
	numar_radacina_online = 0
	tampon = object.__new__(_TamponDuplicat)

	def fabrica(*args, **kwargs):
		if (args[2] or args[1]) in vazute:
			Canal.__init__(tampon, *args, **kwargs)
			return tampon
		return unice.creeaza(*args, **kwargs)

	def surse():
		# Providers are deduced only from lamedb, before adding the streams.
		furnizori = {}
		for c in _lamedb_randuri(_linii_index(os.path.join(director, 'lamedb')), fabrica, ritm):
			if c.furnizor and not c.fara_nume and c.cheie_mas:
				transponder = c.cheie_mas.split(':', 1)[1]
				numere = furnizori.setdefault(transponder, {})
				numere[c.furnizor] = numere.get(c.furnizor, 0) + 1
			yield c
		for c in unice:
			if c.fara_nume and not c.furnizor and c.cheie_mas:
				numere = furnizori.get(c.cheie_mas.split(':', 1)[1])
				if numere:
					c.furnizor = min(numere, key=lambda f: (-numere[f], f))
					c.cheie, c.sufixe = normalizeaza(c.text_cautat()), None
		furnizori.clear()
		for b in buchete:
			chei = [] if b in canonice else None
			for c in _buchet_randuri(lambda: _linii_index(os.path.join(director, b), buchet=True), b,
					pozitii_feed, fabrica, ritm):
				if chei is not None:
					chei.append(c.cheie_mas or c.ref)
				yield c
			if chei is not None:
				grupe_online_canale[b] = chei

	for c in _cu_ritm(surse(), ritm):
		if c.buchet == BUCHET_IPTV:
			numar_radacina_online += 1
		k = c.cheie_mas or c.ref
		pastrat = vazute.get(k)
		if pastrat is not None:
			if c.buchet and (c.buchet in canonice or c.buchet == BUCHET_IPTV or c.buchet.startswith(_PREFIX_GRUPA_IPTV)):
				pastrat.buchet = c.buchet
				if c.tip == 'iptv' and pastrat.tip == 'internet':
					pastrat.tip, pastrat.radio = c.tip, c.radio
			if not pastrat.ansamblu and c.ansamblu and pastrat.tip == c.tip:
				pastrat.ansamblu = c.ansamblu
				pastrat.alte = cuvinte_flux(pastrat.tip, c.ansamblu) if pastrat.tip in CUVINTE_FEL else ()
			continue
		vazute[k] = c
		unice.adauga(c)
	unice.incheie()
	del vazute
	index = Index(unice, complet=complet, ritm=ritm)
	index.grupe_online = grupe_online
	index.grupe_online_canale = grupe_online_canale
	index.numar_radacina_online = numar_radacina_online
	index.chei_baza = _tabel_chei(unice, ritm)
	return sem, index


def _modul_baza():
	"""Components/HdsBazaCanale, or None if it does not load (the key table is just a shortcut)."""
	try:
		try:
			from Components import HdsBazaCanale as B
		except ImportError:  # on PC, in tests, Components is actually the module folder.
			import HdsBazaCanale as B
	except Exception:
		return None
	return B


def _tabel_chei(canale, ritm=None):
	"""Channel keys already calculated for the unique base (HdsBazaCanale.tabel_chei): on the thread that creates the
	index, once, so that the index pass over the base, on the enigma2 thread, does not recalculate them at every search.
	New data, only of the index; puts them into use Index._chei_in_folosinta. None if the base does not load. rhythm: Rhythm,
	called at every key given to the base (index thread pauses)."""
	B = _modul_baza()
	if B is None:
		return None
	try:
		return B.tabel_chei(c.cheie_mas for c in _cu_ritm(canale, ritm) if c.cheie_mas)
	except Exception:
		return None


def _grupe_online(director, buchete):
	"""Existing structure of the receiver list, read on thread; no account or URL enters the index."""
	rez = []
	try:
		from Components import HdsIptvSurse as I
		if director == I.DIRECTOR:
			rez.extend(I.grupeLista())
	except ImportError:
		pass
	try:
		from Components import HdsLocuriLista as L
		for d in L.locuri():
			for b in buchete:
				if b != d['buchet'] and not b.startswith(d['prefix']):
					continue
				text = _citeste_text(os.path.join(director, b)) or ''
				nume = next((r[6:].strip() for r in text.splitlines() if r.startswith('#NAME ')), d['nume'])
				rez.append((b, 'loc_' + d['id'], d['nume'], nume))
	except ImportError:
		pass
	return tuple(rez)



# The disk index contains only own objects and Python values, in small blocks.
# Construction, filters, and source checks are done in a separate interpreter.
_DISC_FORMAT = 1
_DISC_CONTINUT = 2  # increases only when index data or rules change, not GUI timing
_DISC_MAX_RECORD = 4 * 1024 * 1024
_DISC_RELUARI = 3
_DISC_ATRIBUTE = frozenset(('grupe_online', 'grupe_online_canale', 'numar_radacina_online',
	'biti', 'pozitii', 'masurari_aplicate', 'limba_receptor', 'limbi', 'optiuni',
	'cu_optiuni', 'chei_baza', '_disc_piste', '_disc_bloc_max_ms'))
_DISC_OBLIGATORII = _DISC_ATRIBUTE - frozenset(('_disc_piste', '_disc_bloc_max_ms'))


class _IndexExpirat(ValueError):
	"""Cache reusable only for another snapshot; it is not a code error."""


class _IndexCorupt(ValueError):
	"""Cache incomplete or with an invalid contract, diagnosed upon rebuild."""


class _IndexAnulat(RuntimeError):
	"""Preparation no longer belongs to the current generation."""


def _amprenta_index(sem):
	import hashlib
	return hashlib.sha256(json.dumps(sem, ensure_ascii=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def _verifica_surse_index(director, pozitii, sem):
	if semnatura(director, pozitii) != sem:
		raise _IndexExpirat('sursele canalelor s-au schimbat')


def _scrie_index_disc(cale, sem, index, verifica=None, temporar=None):
	import pickle
	import struct
	import tempfile
	if temporar is None:
		fd, temporar = tempfile.mkstemp(prefix='.hds-index-', dir=os.path.dirname(cale))
	else:
		fd = os.open(temporar, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
	try:
		with os.fdopen(fd, 'wb') as f:
			def pune(record):
				date = pickle.dumps(record, protocol=4)
				if len(date) > _DISC_MAX_RECORD:
					raise ValueError('bloc de index prea mare')
				f.write(struct.pack('!I', len(date)))
				f.write(date)
			pune(('antet', _DISC_FORMAT, sem))
			for nume, valoare in index.__dict__.items():
				if nume not in _DISC_ATRIBUTE:
					continue
				if isinstance(valoare, dict):
					pune(('dict', nume))
					bucata = []
					for item in valoare.items():
						bucata.append(item)
						if len(bucata) == 64:
							pune(('valori', nume, bucata))
							bucata = []
					if bucata:
						pune(('valori', nume, bucata))
				else:
					pune(('atribut', nume, valoare))
			# Regrouping follows the sorted order, without a single pickle with the entire index.
			bloc = ColoaneCanale()
			for c in index.canale:
				bloc.fotografie(c)
				if len(bloc) == 32:
					bloc.incheie()
					pune(('canale', bloc))
					bloc = ColoaneCanale()
			if len(bloc):
				bloc.incheie()
				pune(('canale', bloc))
			pune(('sfarsit', len(index.canale)))
			f.flush()
			os.fsync(f.fileno())
		if verifica is not None:
			verifica()
		os.replace(temporar, cale)
		if verifica is not None:
			verifica()
	finally:
		if os.path.exists(temporar):
			os.unlink(temporar)


def _citeste_index_disc(cale, sem=None, cedeaza=None):
	import io
	import pickle
	import struct
	class Cititor(pickle.Unpickler):
		def find_class(self, modul, nume):
			if modul in (__name__, 'Components.HdsIndexCanale', 'HdsIndexCanale') and nume in (
					'ColoaneCanale', '_CanalCompact', '_BlocCanale', '_TextCompact', '_ValoriCompacte'):
				return globals()[nume]
			if modul == 'builtins' and nume == 'bytearray':
				return bytearray
			if modul == 'array' and nume in ('array', '_array_reconstructor'):
				import array
				return getattr(array, nume)
			raise _IndexCorupt('tip nepermis in index: %s.%s' % (modul, nume))
	index = object.__new__(Index)
	index.canale = ColoaneCanale()
	index.nume_limba = _nume_limba_implicit
	index.masurari_marcaj, index.piste_aplicate = (None, None), None
	with open(cale, 'rb') as f:
		antet = None
		are_antet = False
		atribute = set()
		while True:
			t0_bloc = time.monotonic()
			marime = f.read(4)
			if len(marime) != 4:
				raise _IndexCorupt('index incomplet')
			n = struct.unpack('!I', marime)[0]
			if not 0 < n <= _DISC_MAX_RECORD:
				raise _IndexCorupt('bloc invalid')
			date = f.read(n)
			if len(date) != n:
				raise _IndexCorupt('bloc incomplet')
			try:
				r = Cititor(io.BytesIO(date)).load()
			except _IndexCorupt:
				raise
			except (pickle.UnpicklingError, EOFError, ValueError, TypeError, AttributeError, IndexError, OverflowError) as e:
				raise _IndexCorupt('bloc de index corupt') from e
			if not isinstance(r, tuple) or not r or not isinstance(r[0], str):
				raise _IndexCorupt('rand de index invalid')
			if not are_antet:
				if len(r) != 3 or r[0] != 'antet':
					raise _IndexCorupt('antet de index invalid')
				if r[1] != _DISC_FORMAT or (sem is not None and r[2] != sem):
					raise _IndexExpirat('index invechit')
				antet = r[2]
				are_antet = True
			elif r[0] == 'dict':
				if len(r) != 2 or not isinstance(r[1], str) or r[1] not in _DISC_ATRIBUTE or r[1] in atribute:
					raise _IndexCorupt('atribut de index invalid')
				setattr(index, r[1], {})
				atribute.add(r[1])
			elif r[0] == 'valori':
				if (len(r) != 3 or not isinstance(r[1], str) or r[1] not in atribute or
						not isinstance(getattr(index, r[1]), dict) or not isinstance(r[2], list)):
					raise _IndexCorupt('dictionar de index invalid')
				try:
					getattr(index, r[1]).update(r[2])
				except (ValueError, TypeError) as e:
					raise _IndexCorupt('valori de index invalide') from e
			elif r[0] == 'atribut':
				if len(r) != 3 or not isinstance(r[1], str) or r[1] not in _DISC_ATRIBUTE or r[1] in atribute:
					raise _IndexCorupt('atribut de index invalid')
				setattr(index, r[1], r[2])
				atribute.add(r[1])
			elif r[0] == 'canale':
				if (len(r) != 2 or not isinstance(r[1], ColoaneCanale) or
						not isinstance(r[1].randuri, list) or not 0 < len(r[1]) <= 32 or
						any(not isinstance(c, _CanalCompact) for c in r[1])):
					raise _IndexCorupt('canale de index invalide')
				index.canale.randuri.extend(r[1].randuri)
			elif r[0] == 'sfarsit':
				if (len(r) != 2 or r[1] != len(index.canale) or
						not _DISC_OBLIGATORII.issubset(atribute) or f.read(1)):
					raise _IndexCorupt('sfarsit invalid')
				return antet, index
			else:
				raise _IndexCorupt('rand invalid')
			index._disc_bloc_max_ms = max(getattr(index, '_disc_bloc_max_ms', 0), (time.monotonic() - t0_bloc) * 1000)
			if cedeaza is not None:
				cedeaza()


def _date_fotografie_index(raw, P):
	"""Same identity of used fields, from memory or from the disk base."""
	import hashlib
	masurari, piste = {}, {}
	digest = hashlib.sha256()
	for k, text in sorted(raw.items()):
		r = json.loads(text)
		m, p = masurare_din_rand(r), P._trasaturi_din_rand(r)
		if m is not None:
			masurari[k] = m
		if p is not None:
			piste[k] = p
		if m is not None or p is not None:
			digest.update(json.dumps((k, m, p), ensure_ascii=True, separators=(',', ':'),
				default=lambda valori: sorted(valori)).encode('utf-8'))
			digest.update(b'\n')
	return masurari, piste, digest.hexdigest()


def _incearca_index_disc(cale, sem, diagnostic=None):
	try:
		return _citeste_index_disc(cale, sem)
	except (FileNotFoundError, _IndexExpirat):
		return None
	except (_IndexCorupt, EOFError, TypeError, AttributeError, IndexError) as e:
		mesaj = 'cache %s refacut: %s: %s' % (os.path.basename(cale), type(e).__name__, str(e)[:160])
		if diagnostic is None:
			_jurnal_masuratori(mesaj)
		else:
			diagnostic.append(mesaj.replace('\n', ' ').replace('\r', ' ')[:256])
		return None
	except OSError as e:
		_jurnal_masuratori('cache %s: eroare I/O errno=%s' % (os.path.basename(cale), e.errno))
		raise


def _pregateste_index_proces(cerere, diagnostic=None):
	"""Entry for the separate interpreter. Does not import enigma and does not modify bases."""
	import fcntl
	from Components import HdsBazaCanale as B, HdsPisteCanale as P
	with open(cerere, encoding='utf-8') as f:
		q = json.load(f)
	import gettext
	gettext.translation('enigma2', '/usr/share/locale', languages=[q.get('locale') or 'ro_RO'], fallback=True).install()
	director, pozitii = q['director'], dict((tuple(k), v) for k, v in q['pozitii'])
	baza_cache, gata_cache = q['baza_cache'], q['gata_cache']
	with open(baza_cache + '.zavor', 'a') as zavor:
		fcntl.flock(zavor, fcntl.LOCK_EX)
		sem = semnatura(director, pozitii)
		verifica = lambda: _verifica_surse_index(director, pozitii, sem)
		sem_baza = (_DISC_CONTINUT, sem)
		# Live snapshot has priority over disk; no access to GUI objects.
		if q.get('fotografie'):
			with open(q['fotografie'], encoding='utf-8') as f:
				raw = {}
				for linie in f:
					r = json.loads(linie)
					raw[r['k']] = linie
		else:
			# Private instance, read-only. Does not migrate/save in the interface process.
			b = B.BazaCanale(cale=os.path.join(director, 'hds_baza_canale.jsonl'))
			b._asigura()
			raw = b._c
		masurari, piste, sem_date = _date_fotografie_index(raw, P)
		# Do not retain both the JSON snapshot and the decoded channel index.
		del raw
		if not q.get('fotografie'):
			del b
		sem_gata = (sem_baza, sem_date, q['limba'], q.get('locale'))
		if _incearca_index_disc(gata_cache, sem_gata, diagnostic) is not None:
			verifica()
			return sem_gata
		baza = _incearca_index_disc(baza_cache, sem_baza, diagnostic)
		if baza is None:
			_s, index = construieste(director, pozitii, complet=True)
			if _s != sem:
				raise _IndexExpirat('sursele canalelor s-au schimbat')
			verifica()
			_scrie_index_disc(baza_cache, sem_baza, index, verifica, q.get('temporar'))
		else:
			_s, index = baza
		index.aplica_masurari(masurari)
		del masurari
		index.aplica_piste(piste, limba_receptor=q['limba'], nume_limba=P.nume_limba)
		del piste
		index._disc_piste = index.canale_cu_piste()
		verifica()
		_scrie_index_disc(gata_cache, sem_gata, index, verifica, q.get('temporar'))
		return sem_gata


def _urmareste_parinte(pid):
	# Linux ties the signal to the spawning thread, which waits for this
	# child throughout the request. Recheck after registration to close
	# the race with a GUI exit during interpreter startup.
	import sys
	if sys.platform.startswith("linux"):
		try:
			import ctypes
			import signal
			if ctypes.CDLL(None).prctl(1, signal.SIGTERM, 0, 0, 0) != 0:
				_jurnal_masuratori("PR_SET_PDEATHSIG unavailable")
		except (ImportError, OSError, AttributeError):
			_jurnal_masuratori("PR_SET_PDEATHSIG unavailable")
	if os.getppid() != pid:
		raise SystemExit(0)


def _executa_index_proces(cerere):
	"""Small response linked to request; an expired cache does not produce traceback in child."""
	parent = os.environ.get('HDS_INDEX_PARENT')
	if parent:
		_urmareste_parinte(int(parent))
	diagnostic = []
	try:
		sem = _pregateste_index_proces(cerere, diagnostic)
		rezultat = dict(stare='gata', amprenta=_amprenta_index(sem))
	except _IndexExpirat:
		rezultat = dict(stare='expirat')
	except Exception as e:
		# Process boundary: error remains explicit, without stacks or source data.
		rezultat = dict(stare='eroare', tip=type(e).__name__, errno=getattr(e, 'errno', None))
	rezultat['diagnostic'] = diagnostic[:2]
	with open(cerere + '.rezultat', 'w', encoding='utf-8') as f:
		json.dump(rezultat, f)


# FLH2112A: what one preparation needs only while it runs (the request, its answer and the 2.5 MB snapshot of the database)
# stays in RAM. It used to be in the settings folder, on flash, and a preparation stopped with the interface (its thread
# does not reach its cleanup) left the files there forever: ~150 MB on a ZGEMMA, also carried by settings copies.
DOSAR_CERERI = '/tmp'
_CERERE_REZERVA = 8 * 1024 * 1024
_CERERI_VII = set()
_TIPAR_RESTURI = re.compile(r'\.hds-index-(?:(?:cerere|date)-)?([a-z0-9_]{8})(?:\.(?:rezultat|scriere))?\Z')


def _dosar_cereri(director, octeti):
	"""RAM when the snapshot fits there with room to spare, otherwise the settings folder, as before."""
	try:
		v = os.statvfs(DOSAR_CERERI)
		if v.f_bavail * v.f_frsize >= 2 * octeti + _CERERE_REZERVA:
			return DOSAR_CERERI
	except (OSError, AttributeError):
		pass
	return director


def curata_resturi(director=None):
	"""Files left by preparations that did not finish (another interface run, an older version, a restored copy). Only our
	names; the ones of this run in progress are kept. -> number of files removed."""
	n = 0
	for dosar in {director or DIRECTOR, DOSAR_CERERI}:
		try:
			nume = os.listdir(dosar)
		except OSError:
			continue
		for x in nume:
			m = _TIPAR_RESTURI.match(x)
			if m is None or m.group(1) in _CERERI_VII:
				continue
			try:
				os.unlink(os.path.join(dosar, x))
				n += 1
			except OSError:
				pass
	if n:
		_jurnal_masuratori('%d fisiere ramase de la pregatiri neterminate, sterse' % n)
	return n


def curata_resturi_pe_fir():
	"""After the interface start, once (mytest.py)."""
	fir = threading.Thread(target=curata_resturi, name='HdsIndexResturi')
	fir.daemon = True
	fir.start()


def index_din_proces(director, pozitii, limba, fotografie=None, locale=None):
	"""On thread only I/O and block unpacking, with yield after each block."""
	import subprocess
	import shutil
	import tempfile
	from Tools import HdsRam
	if HdsRam.mic():
		# A cold search can need tens of MiB before the next monitor tick.
		HdsRam.retrage(time.monotonic())
		HdsRam.trim()
	cache = os.path.join(director, '.hds-index-canale')
	generatie = _GENERATIE_INDEX
	def cedeaza():
		if generatie != _GENERATIE_INDEX:
			raise _IndexAnulat('pregatirea indexului a fost anulata')
		time.sleep(.002)
	octeti = 0
	if fotografie is not None:
		for i, item in enumerate(fotografie.items()):
			octeti += len(item[1]) + 1
			if i % 256 == 0:
				cedeaza()
	dosar = _dosar_cereri(director, octeti)
	fd, cerere = tempfile.mkstemp(prefix='.hds-index-cerere-', dir=dosar)
	os.close(fd)
	semn = cerere[-8:]
	_CERERI_VII.add(semn)
	# next to the caches it replaces (os.replace needs the same file system)
	scriere = os.path.join(director, os.path.basename(cerere) + '.scriere')
	foto = None
	try:
		if fotografie is not None:
			foto = os.path.join(dosar, '.hds-index-date-' + semn)
			with open(foto, 'x', encoding='utf-8') as f:
				for i, item in enumerate(fotografie.items()):
					f.write(item[1].rstrip('\n') + '\n')
					if i % 8 == 0:
						cedeaza()
		q = dict(director=director, pozitii=list((pozitii or {}).items()), limba=limba,
			baza_cache=cache + '.baza', gata_cache=cache + '.gata', fotografie=foto, locale=locale,
			temporar=scriere)
		with open(cerere, 'w', encoding='utf-8') as f:
			json.dump(q, f)
		cod = 'from Components import HdsIndexCanale as X; import sys; X._executa_index_proces(sys.argv[1])'
		env = dict(os.environ, HDS_INDEX_PARENT=str(os.getpid()))
		env['PYTHONPATH'] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
		for incercare in range(_DISC_RELUARI):
			cedeaza()
			with tempfile.TemporaryFile() as erori:
				proces = subprocess.Popen(['nice', '-n', '19', 'ionice', '-c3', shutil.which('python3') or '/usr/bin/python3', '-c', cod, cerere],
					env=env, stdout=subprocess.DEVNULL, stderr=erori)
				try:
					termen = time.monotonic() + 1800
					while proces.poll() is None:
						# Do not wake the parent 500 times per second during a long scan.
						time.sleep(.05)
						cedeaza()
						if time.monotonic() >= termen:
							raise RuntimeError('pregatirea separata a indexului a expirat')
				finally:
					if proces.poll() is None:
						proces.kill()
					proces.wait()
				if proces.returncode:
					raise RuntimeError('pregatirea separata a indexului: proces oprit, cod=%s' % proces.returncode)
			with open(cerere + '.rezultat', encoding='utf-8') as f:
				rezultat = json.loads(f.read(2048))
			for mesaj in rezultat.get('diagnostic', ())[:2]:
				_jurnal_masuratori(mesaj)
			if rezultat.get('stare') == 'expirat':
				continue
			if rezultat.get('stare') != 'gata':
				raise RuntimeError('pregatirea separata a indexului: %s errno=%s' % (
					rezultat.get('tip', 'raspuns invalid'), rezultat.get('errno')))
			try:
				sem_gata, index = _citeste_index_disc(cache + '.gata', cedeaza=cedeaza)
				if (_amprenta_index(sem_gata) != rezultat.get('amprenta') or
						sem_gata[0][0] != _DISC_CONTINUT or sem_gata[2:] != (limba, locale)):
					raise _IndexExpirat('cache inlocuit de alta cerere')
				_verifica_surse_index(director, pozitii, sem_gata[0][1])
				cedeaza()
				index._disc_generatie = generatie
				return sem_gata[0][1], index
			except _IndexExpirat:
				continue
		raise _IndexExpirat('sursele indexului se schimba continuu; reluari epuizate')
	finally:
		for cale in (cerere, foto, cerere + '.rezultat', scriere):
			if cale is not None and os.path.exists(cale):
				os.unlink(cale)
		_CERERI_VII.discard(semn)


_ultima_utilizare = 0
_cache_lock = threading.Lock()


def elibereaza_inactiv(acum):
	# Drop only the cache reference. Active views own their index, and
	# an ongoing rebuild must keep its generation and disk cache.
	with _cache_lock:
		if acum - _ultima_utilizare >= 180:
			old = _memorie['index']  # Release large objects outside the lock.
			_memorie['index'] = None
			_memorie['semnatura'] = None


def din_memorie(sem=None):
	"""Return a cached index matching the optional signature."""
	global _ultima_utilizare
	with _cache_lock:
		if sem is not None and _memorie['semnatura'] != sem:
			return None
		_ultima_utilizare = time.monotonic()
		return _memorie['index']


def pune_in_memorie(sem, index):
	global _GENERATIE_INDEX, _ultima_utilizare
	with _cache_lock:
		if getattr(index, '_disc_generatie', _GENERATIE_INDEX) != _GENERATIE_INDEX:
			return False
		_GENERATIE_INDEX += 1
		if hasattr(index, '_disc_generatie'):
			index._disc_generatie = _GENERATIE_INDEX
		_ultima_utilizare = time.monotonic()
		old = _memorie['index']
		_memorie['index'] = index
		_memorie['semnatura'] = sem
	return True


def incarca(director=DIRECTOR, pozitii_feed=None, masurari=None, fortat=False, piste=None, versiune_piste=None,
		limba_receptor=None, nume_limba=None):
	"""Index for the settings directory, on the spot. Redone only when lamedb or a bouquet has changed (date,
	size). pozitii_feed: {('dab'|'t2', feed): position} from HdsDab / HdsT2mi lists (optional). tracks:
	{key: features} from HdsPisteCanale (Database.features()), with database version (optional)."""
	sem = semnatura(director, pozitii_feed)
	index = None if fortat else din_memorie(sem)
	if index is None:
		sem, index = construieste(director, pozitii_feed)
		pune_in_memorie(sem, index)
	index.aplica_masurari(masurari)
	if piste is not None:
		index.aplica_piste(piste, versiune_piste, limba_receptor, nume_limba)
	return index


def uita():
	global _GENERATIE_INDEX
	with _cache_lock:
		_GENERATIE_INDEX += 1
		old = _memorie['index']
		_memorie['semnatura'] = None
		_memorie['index'] = None


# ---------------------------------------------------------------- masuratorile

def _jurnal_masuratori(text):
	print('[HdsIndexCanale] %s' % text)


def _completeaza_masuratoarea(vechi, nou):
	"""[height, progressive, code] from `nou`, with what is unknown in it (height 0, code '') taken from `vechi` (or
	None); progressive goes with height. Same rule for notation and merging memory over file."""
	if not vechi:
		return [nou[0] or 0, nou[1] if nou[0] else -1, nou[2] or '']
	return [nou[0] or vechi[0], nou[1] if nou[0] else vechi[1], nou[2] or vechi[2]]


class Masuratori(object):
	"""Resolution and codec seen when a channel was running. {key: [height, progressive, code]}.
	The file is written atomically (temporary + os.replace), only if something has changed; whoever uses the
	class decides when (in image: at most once every 30 s, so the flash memory does not wear out). A file that could
	not be read is not overwritten (Components/HdsFisierSigur.py): read error = read-only until a good read,
	broken JSON = set aside as .broken-AAAALLZZ before the first write, v greater or over MAX_OCTETI =
	read-only."""
	VERSIUNE = 1
	MAXIM = 20000
	MAX_OCTETI = 4 * 1024 * 1024

	def __init__(self, cale=CALE_MASURATORI, monoton=None, ceas=None):
		self.cale = cale
		self.date = None
		self.murdar = False
		self.fisier = _S.FisierJson(cale, self.MAX_OCTETI, self.VERSIUNE, jurnal=_jurnal_masuratori, monoton=monoton,
			ceas=ceas)

	def toate(self):
		if self.date is None:
			self.date = self._citeste()
		elif self.fisier.la_timp():
			self._reciteste()
		return self.date

	def _citeste(self):
		"""-> {key: [height, progressive, code]}; empty even on a failed read (its state remains in self.fisier)."""
		j = self.fisier.citeste()
		if j is None:
			return {}
		if not isinstance(j.get('s'), dict):
			self.fisier.stricat('"s" nu e un obiect')
			return {}
		rez = {}
		for k, v in j['s'].items():
			if isinstance(v, list) and len(v) == 3:
				rez[k] = v
		return rez

	def _reciteste(self):
		"""A new read; only if it succeeds, measurements from memory are merged over the file, on fields: what was not
		found in memory (height 0, code '') remains from disk."""
		disc = self._citeste()
		if self.fisier.stare == _S.CITIT:
			self.date = _S.uneste_peste(disc, self.date or {}, self.MAXIM, _completeaza_masuratoarea)

	def noteaza(self, cheie, inaltime, progresiv, cod):
		"""-> True if something changed."""
		if not cheie:
			return False
		try:
			inaltime = int(inaltime)
			progresiv = int(progresiv) if progresiv in (0, 1, True, False) else -1
		except (TypeError, ValueError):
			return False
		if inaltime <= 0 or inaltime > 4320:
			inaltime = 0
		cod = cod if cod in ETICHETA_COD or cod == 'alt' else ''
		date = self.toate()
		vechi = date.get(cheie)
		nou = _completeaza_masuratoarea(vechi, [inaltime, progresiv, cod])
		if not nou[0] and not nou[2]:
			return False
		if vechi == nou:
			return False
		if vechi is not None:
			del date[cheie]          # at the end: those seen recently remain when the list is cut
		date[cheie] = nou
		while len(date) > self.MAXIM:
			del date[next(iter(date))]
		self.murdar = True
		return True

	def salveaza(self):
		if not self.murdar or self.date is None:
			return False
		if not self.fisier.poate_scrie(self._reciteste):
			return False
		director = os.path.dirname(self.cale) or '.'
		tmp = '%s.tmp%d' % (self.cale, os.getpid())
		try:
			if not os.path.isdir(director):
				os.makedirs(director)
			with open(tmp, 'wb') as f:
				f.write(json.dumps({'v': self.VERSIUNE, 's': self.date}, separators=(',', ':')).encode('utf-8'))
				f.flush()
				try:
					os.fsync(f.fileno())
				except OSError:
					pass
			os.replace(tmp, self.cale)
			self.fisier.scris()
		except (IOError, OSError):
			try:
				os.remove(tmp)
			except OSError:
				pass
			return False
		self.murdar = False
		return True


def masurare_din_rand(rec):
	"""The vd group of a row from the unique base -> [height, progressive, code] as in Measurements (unknown height
	0), or None if neither height nor codec is known."""
	vd = rec.get('vd') if rec else None
	if not isinstance(vd, list) or len(vd) < 7:
		return None
	inaltime = vd[1] if isinstance(vd[1], int) and not isinstance(vd[1], bool) and vd[1] > 0 else 0
	progresiv = vd[2] if vd[2] in (0, 1) and not isinstance(vd[2], bool) else -1
	cod = vd[6] if vd[6] in ETICHETA_COD or vd[6] == 'alt' else ''
	if not inaltime and not cod:
		return None
	return [inaltime, progresiv if inaltime else -1, cod]


class MasuratoriBaza(object):
	"""Measurements adapter over the unique base (Components/HdsBazaCanale.py, vd group), with the same methods as
	Measurements: all() is a view that unpacks the requested row (without the whole base in memory), note() writes the vd group,
	save() lets the base write at threshold."""

	def __init__(self, B, b=None):
		self._B = B
		self._b = b
		self._vedere = None

	def _baza(self):
		if self._b is None:
			self._b = self._B.baza()
		return self._b

	def toate(self):
		if self._vedere is None:
			self._vedere = self._B.Vedere(self._baza(), masurare_din_rand, ('vd',), ('vd',))
		return self._vedere

	def noteaza(self, cheie, inaltime, progresiv, cod):
		"""-> True if the base changed."""
		if not cheie:
			return False
		try:
			inaltime = int(inaltime)
			progresiv = int(progresiv) if progresiv in (0, 1, True, False) else -1
		except (TypeError, ValueError):
			return False
		if inaltime <= 0 or inaltime > 4320:
			inaltime = 0
		cod = cod if cod in ETICHETA_COD or cod == 'alt' else ''
		if not inaltime and not cod:
			return False
		vd = [-1, inaltime or -1, progresiv if inaltime else -1, -1, -1, '', cod]
		return self._baza().actualizeaza(cheie, {'vd': vd}, 'v')

	def salveaza(self):
		return self._baza().salveaza(self._B.PRAG)


_MASURATORI = []


def masuratori():
	"""Process measurements: adapter over the unique base; Measurements class (previous file) only if the unique
	base does not load."""
	if not _MASURATORI:
		try:
			try:
				from Components import HdsBazaCanale as B
			except ImportError:  # on PC, in tests, Components is actually the module folder.
				import HdsBazaCanale as B
			_MASURATORI.append(MasuratoriBaza(B))
		except Exception as e:
			_jurnal_masuratori('baza unica: %s; masuratorile de dinainte' % e)
			_MASURATORI.append(Masuratori())
	return _MASURATORI[0]
