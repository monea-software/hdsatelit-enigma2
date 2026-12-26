# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSubtitrariFilm.py: subtitles from files next to the movie (srt, sub, ass/ssa, vtt, smi, txt, mpl).
#
# Ce face:
# - finds files: in movie folder and Subs, Subtitles, Subtitrari subfolders, everything starting with movie
#   name without extension (film.srt, film.ro.srt, film_en.forced.srt, Film.SRT); in a subfolder of a single-movie
#   folder, also files with other names (Subs/2_English.srt); at most MAX_FISIERE files, MAX_OCTETI_TEXT per file;
# - language from name (last word with language: ro, rum, ron, romanian, Romana; forced and sdh/hi/cc kept separately), otherwise
#   guessed from text (ă ș ț = Romanian);
# - encoding: BOM (UTF-8, UTF-16, UTF-32), then valid UTF-8, then "Default encoding" (Windows-1250 by default: for
#   Romanian letters CP1250, ISO-8859-2 and ISO-8859-16 have same bytes), with a detector for ISO-8859-16 quotes
#   („ and ” at 0xA5 and 0xB5); s and t with cedilla become ș ț with comma for Romanian text (hds_film_virgula
#   setting); many replacement characters = encoding seems wrong;
# - formats, recognized by content (not extension): SubRip, WebVTT, MicroDVD (in frames: fps from movie, from first
#   line {1}{1}23.976 or user-chosen), SubViewer 1 and 2, MPL2, TMPlayer, SAMI (each language in file appears
#   separately), simple SSA/ASS (dialogue text, no style; {\an7}-{\an9} and styles with top alignment = top subtitle);
# - subtitles reach servicemp3 (iSubtitleOutput.setExternalSubtitles / setExternalSubtitleCues, lib/service/servicemp3.cpp)
#   and are shown by subtitle widget with "Subtitle appearance"; files appear in the list at SUB key after
#   container tracks, with numbers 100, 101, ...; changing subtitle, encoding or fps does not affect the movie;
# - remembers the movie (by movie filename and size, so also after moving to another folder): chosen subtitle (or
#   "none"), delay, encoding, fps, and manually added files, in CALE_MEMORIE (written atomically, corrupted
#   or too large = ignored, at most MAX_FILME movies, the oldest ones leave), written at most once every few
#   seconds (eMMC).
#
# THREADS: searching and reading files runs on a thread (a NAS can respond slowly); the thread does not touch the service.
# On thread enigma2, a eTimer takes the results and gives them to the service, one file at a time. Automatic subtitle selection
# (Components/HdsPisteLimbi.py, aplicaSubtitrare) waits for the file list for at most TIMP_CAUTARE_S.
#
# THE TOP OF THE FILE IS CLEAN (does not request enigma): reading, encoding, finding, and memory are tested on the PC
# (test_subtitrari_film.py). What touches the service, screens, and settings
# stays after the "link with enigma2" line, with late imports.

from __future__ import absolute_import

import codecs
import json
import os
import re
import threading
import time


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: table texts are translated upon use."""
	return text


# ------------------------------------------------------------------ types, same numbers as subtype_t (servicemp3.h)
TIP_NECUNOSCUT, TIP_TEXT, TIP_SSA, TIP_ASS, TIP_SRT, TIP_VOB, TIP_PGS, TIP_VTT, TIP_MICRODVD, TIP_SUBVIEWER, \
	TIP_MPL2, TIP_TMPLAYER, TIP_SAMI = range(13)

# label in list: source, not internal form (text in container is "Text", a file has format name)
ETICHETE = {
	TIP_TEXT: u"Text", TIP_SSA: u"SSA", TIP_ASS: u"ASS", TIP_SRT: u"SRT", TIP_VOB: u"VobSub", TIP_PGS: u"PGS",
	TIP_VTT: u"VTT", TIP_MICRODVD: u"SUB", TIP_SUBVIEWER: u"SUB", TIP_MPL2: u"MPL2", TIP_TMPLAYER: u"TMPlayer",
	TIP_SAMI: u"SAMI",
}
TIPURI_TEXT = (TIP_SRT, TIP_VTT, TIP_MICRODVD, TIP_SUBVIEWER, TIP_MPL2, TIP_TMPLAYER, TIP_SAMI, TIP_SSA, TIP_ASS)

INDEX_FISIER = 100          # number of the first file in service list (container tracks: 0, 1, 2, ...)
FLAG_FORCED = 1             # only subtitles in another language and inscriptions
FLAG_SURZI = 2              # for the deaf (sounds, names)

EXTENSII = (".srt", ".sub", ".ass", ".ssa", ".vtt", ".smi", ".sami", ".txt", ".mpl", ".idx", ".sup")
TIPURI_IMAGINE = (TIP_VOB, TIP_PGS)
MAX_OCTETI_IDX = 2 * 1024 * 1024        # header and timings of an .idx (text)
MAX_SETURI_PGS = 100000
EXTENSII_FILM = (".mkv", ".mp4", ".m4v", ".mov", ".avi", ".divx", ".mpg", ".mpeg", ".vob", ".dat")
SUBDOSARE = ("subs", "sub", "subtitles", "subtitle", "subtitrari", u"subtitrări")
SEPARATORI_NUME = (".", "_", "-", " [", " (")

MAX_FISIERE = 30
MAX_OCTETI_TEXT = 1536 * 1024       # ~20000 subtitles; a larger one holds the thread (and GIL) for seconds on receiver
MAX_REPLICI = 200000
MAX_TEXT_REPLICA = 1000
OCTETI_PROBA = 64 * 1024     # how much is read for format, encoding and language recognition
OCTETI_PREVIZUALIZARE = 16 * 1024   # beginning kept in memory for encoding preview (no disk on enigma2 thread)
TIMP_CAUTARE_S = 4.0         # how long automatic selection waits for file list
INTARZIERE_MAX_MS = 600000   # +/- 10 minute
DURATA_FARA_SFARSIT_MS = 5000

CALE_MEMORIE = "/etc/enigma2/hdsatelit/subtitrari-filme.json"
MAX_FILME = 500
MAX_OCTETI_MEMORIE = 512 * 1024
MAX_ADAUGATE = 10
OPRIT = "oprit"
MOTIV_FILM = "film-singura"      # RBX2212A: started by itself, in the language of the menu

# ------------------------------------------------------------------ encodings

CODARE_AUTO = "auto"
# choices from SUB key and web (codes are Python codec names, all in image: python3-codecs)
CODARI = (
	(CODARE_AUTO, N_("Automat")),
	("utf-8", "UTF-8"),
	("cp1250", N_("Europa Centrală (Windows-1250)")),
	("iso8859_16", N_("Europa de Sud-Est (ISO-8859-16)")),
	("iso8859_15", N_("Europa de Vest (ISO-8859-15)")),
	("cp1251", N_("Chirilic (Windows-1251)")),
	("cp1253", N_("Grec (Windows-1253)")),
	("cp1254", N_("Turc (Windows-1254)")),
)
# "Default encoding": for files that are not UTF-8 and for MKV tracks that are not UTF-8 (there via
# GST_SUBTITLE_ENCODING, set by servicemp3 at movie start)
CODARI_IMPLICITE = (
	("cp1250", N_("Europa Centrală (Windows-1250)")),
	("iso8859_15", N_("Europa de Vest (ISO-8859-15)")),
	("cp1251", N_("Chirilic (Windows-1251)")),
	("cp1253", N_("Grec (Windows-1253)")),
	("cp1254", N_("Turc (Windows-1254)")),
)
_NUME_CODARE = dict(CODARI)
_NUME_CODARE["utf-16"] = "UTF-16"
_NUME_CODARE["utf-32"] = "UTF-32"
_NUME_CODARE["iso8859_2"] = N_("Europa Centrală (ISO-8859-2)")

FPS_ALEGERI = (("auto", N_("Automat (din film)")), ("23.976", "23,976"), ("24", "24"), ("25", "25"),
	("29.97", "29,97"), ("30", "30"))
FPS_IMPLICIT = 23.976

# s, t, S, T with cedilla (U+015F, U+0163, U+015E, U+0162) -> with comma (U+0219, U+021B, U+0218, U+021A)
_VIRGULA = {0x15F: u"\u0219", 0x163: u"\u021b", 0x15E: u"\u0218", 0x162: u"\u021a"}
_ROMANESTI = frozenset(u"ăĂșȘțȚ\u015f\u015e\u0163\u0162")


def numeCodare(cod):
	return _NUME_CODARE.get(cod, cod or u"")


def _pareIso885916(date):
	"""Romanian quotes from ISO-8859-16 („ at 0xA5, ” at 0xB5) vs CP1250 (0x84, 0x93, 0x94): in CP1250,
	0xA5 and 0xB5 would be "Ą" and "µ"."""
	n16 = date.count(b"\xa5") + date.count(b"\xb5")
	n1250 = date.count(b"\x84") + date.count(b"\x93") + date.count(b"\x94")
	return n16 >= 2 and n16 > 2 * n1250


def _pareUtf16FaraBom(date):
	proba = date[:4000]
	if len(proba) < 16:
		return None
	pare = proba[1::2].count(b"\x00")
	impare = proba[0::2].count(b"\x00")
	jumatate = len(proba) // 2
	if pare > jumatate * 0.3 and impare < jumatate * 0.05:
		return "utf-16-le"
	if impare > jumatate * 0.3 and pare < jumatate * 0.05:
		return "utf-16-be"
	return None


def decodeaza(date, codare=CODARE_AUTO, implicita="cp1250"):
	"""file bytes -> (text, encoding used). encoding: CODARE_AUTO or a code from ENCODINGS; default: for text
	that is not UTF-8. Never crashes: what cannot be read becomes U+FFFD."""
	if codare in (None, u"", CODARE_AUTO):
		if date.startswith(codecs.BOM_UTF8):
			return date[3:].decode("utf-8", "replace"), "utf-8"
		if date.startswith(codecs.BOM_UTF32_LE) or date.startswith(codecs.BOM_UTF32_BE):
			return date.decode("utf-32", "replace"), "utf-32"
		if date.startswith(codecs.BOM_UTF16_LE) or date.startswith(codecs.BOM_UTF16_BE):
			return date.decode("utf-16", "replace"), "utf-16"
		fara_bom = _pareUtf16FaraBom(date)
		if fara_bom:
			return date.decode(fara_bom, "replace"), "utf-16"
		try:
			return date.decode("utf-8"), "utf-8"
		except UnicodeDecodeError:
			pass
		codare = implicita or "cp1250"
		if codare == "cp1250" and _pareIso885916(date):
			codare = "iso8859_16"
	elif codare == "utf-8" and date.startswith(codecs.BOM_UTF8):
		date = date[3:]
	try:
		return date.decode(codare, "replace"), codare
	except LookupError:
		return date.decode("cp1250", "replace"), "cp1250"


def pareRomana(text):
	"""Text has Romanian letters (ă, ș, ț, and s t with cedilla, which Turkish does not have both with ă)."""
	n = 0
	for c in text[:20000]:
		if c in _ROMANESTI:
			n += 1
			if n >= 3:
				return True
	return False


def cuVirgula(text):
	"""s t S T with cedilla -> ș ț Ș Ț with comma (correct Romanian language writing)."""
	return text.translate(_VIRGULA)


def pareCodareGresita(text):
	"""Many replacement characters (U+FFFD): chosen encoding does not match file."""
	if not text:
		return False
	return text.count(u"�") > max(3, len(text) // 200)


# ------------------------------------------------------------------ subtitle text

_COD_ASS = re.compile(r"\{\\[^{}]*\}")
_ETICHETA = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)(?:\s[^<>]*)?>|<\d{1,2}:\d{2}(?::\d{2})?\.\d{1,3}>")
_ENTITATI_WEB = ((u"&nbsp;", u" "), (u"&lrm;", u""), (u"&rlm;", u""), (u"&#160;", u" "))


def _codariAss(text):
	"""Codes {\\...}: (text without them, top, False). {\\an7}-{\\an9} and {\\a5}-{\\a7} (SSA) = top. {\\i1} and {\\i0}
	become <i> and </i> wherever they are (even after {\\an8}), so italics are counted per line, like HTML tags."""
	sus = [False]

	def inlocuieste(m):
		cod = m.group(0)
		if re.search(r"\\an[789]", cod) or re.search(r"\\a(?:5|6|7)(?![0-9])", cod):
			sus[0] = True
		cursiv = re.findall(r"\\i([01])(?![0-9])", cod)
		if cursiv:
			return u"<i>" if cursiv[-1] == "1" else u"</i>"
		return u""
	return _COD_ASS.sub(inlocuieste, text), sus[0], False


def _randuriHtml(text):
	"""Text with simple tags (<i>, <b>, <u>, <font>, <c.class>, <v Name>, timestamps) -> lines [(text,
	italic)]. A line is italic if more than half its letters are between <i> and </i>; <i> spanning multiple
	lines is counted on each."""
	randuri = []
	italic = 0
	for linie in text.split(u"\n"):
		bucati = []
		cursive = normale = 0
		poz = 0
		for m in _ETICHETA.finditer(linie):
			parte = linie[poz:m.start()]
			if parte:
				bucati.append(parte)
				if italic > 0:
					cursive += len(parte.strip())
				else:
					normale += len(parte.strip())
			nume = (m.group(2) or u"").lower()
			if nume == u"i":
				italic = max(0, italic - 1) if m.group(1) else italic + 1
			poz = m.end()
		parte = linie[poz:]
		if parte:
			bucati.append(parte)
			if italic > 0:
				cursive += len(parte.strip())
			else:
				normale += len(parte.strip())
		curat = u"".join(bucati)
		for a, b in _ENTITATI_WEB:
			curat = curat.replace(a, b)
		curat = curat.strip()
		if curat:
			randuri.append((curat, cursive > normale))
	return randuri


def textPentruNucleu(randuri):
	"""Lines -> text given to service: lines separated by "\\n", an italic line between <i> and
	</i> (subtitle widget chooses font by tag at line start)."""
	iesire = []
	for text, italic in randuri:
		text = text[:MAX_TEXT_REPLICA]
		iesire.append(u"<i>%s</i>" % text if italic else text)
	return u"\n".join(iesire)


class _Replici(object):
	"""Gathering file subtitles: [(inceput_ms, sfarsit_ms, lines, top)]."""

	def __init__(self):
		self.lista = []

	def adauga(self, inceput, sfarsit, text, sus=False, italicTot=False):
		if len(self.lista) >= MAX_REPLICI or inceput is None or inceput < 0:
			return
		if sfarsit is None or sfarsit <= inceput:
			sfarsit = inceput + DURATA_FARA_SFARSIT_MS
		text = text.replace(u"\r", u"")
		text, susAss, italicAss = _codariAss(text)
		randuri = _randuriHtml(text)
		if not randuri:
			return
		if italicTot or italicAss:
			randuri = [(t, True) for t, i in randuri]
		self.lista.append((int(inceput), int(sfarsit), randuri, bool(sus or susAss)))

	def sortate(self):
		return sorted(self.lista, key=lambda r: (r[0], r[1]))


def _ms(ore, minute, secunde, fractie):
	"""hh, mm, ss and fraction of a second written with 1-3 digits (5 = 500 ms, 50 = 500 ms, 500 = 500 ms)."""
	f = (fractie or u"0")[:3]
	return ((int(ore or 0) * 60 + int(minute)) * 60 + int(secunde)) * 1000 + int(f.ljust(3, u"0"))


def _linii(text):
	return text.replace(u"\r\n", u"\n").replace(u"\r", u"\n").split(u"\n")


# ------------------------------------------------------------------ formats

_SRT_TIMP = re.compile(r"(\d{1,3}):(\d{1,2}):(\d{1,2})[,.:](\d{1,3})\s*-+>\s*(\d{1,3}):(\d{1,2}):(\d{1,2})[,.:](\d{1,3})")
_VTT_TIMP = re.compile(r"^(?:(\d{1,3}):)?(\d{1,2}):(\d{1,2})\.(\d{1,3})\s+-->\s+(?:(\d{1,3}):)?(\d{1,2}):(\d{1,2})\.(\d{1,3})(.*)$")
_MDVD = re.compile(r"^\{(\d+)\}\{(\d*)\}(.*)$")
_MPL2 = re.compile(r"^\[(\d+)\]\[(\d*)\](.*)$")
_TMP = re.compile(r"^(\d{1,2}):(\d{1,2}):(\d{1,2})(?:,\d+)?[:=](.*)$")
_SUBVIEWER2 = re.compile(r"^(\d{1,2}):(\d{2}):(\d{2})\.(\d{1,3}),(\d{1,2}):(\d{2}):(\d{2})\.(\d{1,3})\s*$")
_SUBVIEWER1 = re.compile(r"^\[(\d{1,2}):(\d{2}):(\d{2})\]\s*$")


def recunoaste(text):
	"""Subtitle file format by content (its beginning): one of TYPE_*, or TIP_NECUNOSCUT."""
	cap = text[:OCTETI_PROBA].lstrip(u"﻿")
	inceput = cap.lstrip()
	if inceput[:6].upper() == u"WEBVTT":
		return TIP_VTT
	if re.search(r"(?i)<sami[\s>]", cap):
		return TIP_SAMI
	if re.search(r"(?im)^\s*\[script info\]", cap) or re.search(r"(?im)^\s*dialogue\s*:", cap):
		if re.search(r"(?im)^\s*\[v4\+ styles\]", cap) or re.search(r"(?im)^\s*scripttype\s*:\s*v4\.00\+", cap):
			return TIP_ASS
		return TIP_SSA
	if _SRT_TIMP.search(cap):
		return TIP_SRT
	for rand in _linii(cap)[:40]:
		r = rand.strip()
		if not r:
			continue
		if _MDVD.match(r):
			return TIP_MICRODVD
		if _MPL2.match(r):
			return TIP_MPL2
	if re.search(r"(?im)^\s*\[information\]", cap) or any(_SUBVIEWER2.match(r.strip()) for r in _linii(cap)[:60]):
		return TIP_SUBVIEWER
	if re.search(r"(?im)^\s*\*\*start script\*\*", cap) or \
			sum(1 for r in _linii(cap)[:60] if _SUBVIEWER1.match(r.strip())) >= 2:
		return TIP_SUBVIEWER
	if sum(1 for r in _linii(cap)[:60] if _TMP.match(r.strip())) >= 2:
		return TIP_TMPLAYER
	return TIP_NECUNOSCUT


def citesteSrt(text):
	linii = _linii(text)
	r = _Replici()
	i, n = 0, len(linii)
	while i < n:
		m = _SRT_TIMP.search(linii[i])
		if not m:
			i += 1
			continue
		inceput = _ms(*m.group(1, 2, 3, 4))
		sfarsit = _ms(*m.group(5, 6, 7, 8))
		i += 1
		bucati = []
		while i < n and linii[i].strip():
			if _SRT_TIMP.search(linii[i]):
				break
			if linii[i].strip().isdigit() and i + 1 < n and _SRT_TIMP.search(linii[i + 1]):
				break
			bucati.append(linii[i])
			i += 1
		r.adauga(inceput, sfarsit, u"\n".join(bucati))
	return r.sortate()


def citesteVtt(text):
	linii = _linii(text)
	r = _Replici()
	i, n = 0, len(linii)
	# header (WEBVTT and its lines) until first empty line
	while i < n and linii[i].strip():
		i += 1
	while i < n:
		while i < n and not linii[i].strip():
			i += 1
		if i >= n:
			break
		bloc = []
		while i < n and linii[i].strip():
			bloc.append(linii[i])
			i += 1
		cap = bloc[0].strip()
		if cap.startswith(u"NOTE") or cap.startswith(u"STYLE") or cap.startswith(u"REGION"):
			continue
		k = 0
		if not _VTT_TIMP.match(bloc[0].strip()) and len(bloc) > 1:
			k = 1     # subtitle identifier
		m = _VTT_TIMP.match(bloc[k].strip())
		if not m:
			continue
		inceput = _ms(*m.group(1, 2, 3, 4))
		sfarsit = _ms(*m.group(5, 6, 7, 8))
		setari = m.group(9) or u""
		sus = False
		ml = re.search(r"line:\s*(-?\d+(?:\.\d+)?)(%?)", setari)
		if ml:
			try:
				v = float(ml.group(1))
				sus = (v < 50) if ml.group(2) else (v >= 0 and v < 4)
			except ValueError:
				sus = False
		r.adauga(inceput, sfarsit, u"\n".join(bloc[k + 1:]), sus)
	return r.sortate()


def citesteMicroDvd(text):
	"""-> (subtitles in FRAMES [(cadru_inceput, cadru_sfarsit, text, top)], fps written in file or None). Frames are converted to
	milliseconds with cadreInMs, according to chosen fps."""
	replici = []
	fps = None
	for rand in _linii(text):
		rand = rand.strip()
		m = _MDVD.match(rand)
		if not m:
			continue
		a = int(m.group(1))
		b = int(m.group(2)) if m.group(2) else None
		t = m.group(3)
		if a <= 1 and (b is None or b <= 1) and fps is None and not replici:
			try:
				v = float(t.strip().replace(u",", u"."))
				if 10.0 <= v <= 120.0:
					fps = v
					continue
			except ValueError:
				pass
		# {y:i} (this line) and {Y:i} (all lines) = italic; other {x:...} codes are removed
		italicTot = bool(re.search(r"\{Y:[^}]*i", t))
		parti = []
		for p in t.split(u"|"):
			it = bool(re.search(r"\{y:[^}]*i", p)) or p.startswith(u"/")
			p = re.sub(r"\{[a-zA-Z]:[^}]*\}", u"", p)
			if p.startswith(u"/"):
				p = p[1:]
			parti.append(u"<i>%s</i>" % p if it else p)
		replici.append((a, b, u"\n".join(parti), italicTot))
		if len(replici) >= MAX_REPLICI:
			break
	return replici, fps


def cadreInMs(replici, fps):
	fps = fps if fps and fps > 0 else FPS_IMPLICIT
	r = _Replici()
	for i, (a, b, t, italicTot) in enumerate(replici):
		inceput = int(round(a * 1000.0 / fps))
		if b is None:
			urm = replici[i + 1][0] if i + 1 < len(replici) else None
			sfarsit = int(round(urm * 1000.0 / fps)) if urm is not None else None
			if sfarsit is None or sfarsit - inceput > DURATA_FARA_SFARSIT_MS:
				sfarsit = inceput + DURATA_FARA_SFARSIT_MS
		else:
			sfarsit = int(round(b * 1000.0 / fps))
		r.adauga(inceput, sfarsit, t, False, italicTot)
	return r.sortate()


def citesteMpl2(text):
	r = _Replici()
	for rand in _linii(text):
		m = _MPL2.match(rand.strip())
		if not m:
			continue
		a = int(m.group(1)) * 100
		b = int(m.group(2)) * 100 if m.group(2) else None
		parti = []
		for p in m.group(3).split(u"|"):
			if p.startswith(u"/"):
				parti.append(u"<i>%s</i>" % p[1:])
			else:
				parti.append(p)
		r.adauga(a, b, u"\n".join(parti))
	return r.sortate()


def citesteTmPlayer(text):
	gasite = []
	for rand in _linii(text):
		m = _TMP.match(rand.strip())
		if m:
			gasite.append((((int(m.group(1)) * 60 + int(m.group(2))) * 60 + int(m.group(3))) * 1000, m.group(4)))
	r = _Replici()
	for i, (inceput, t) in enumerate(gasite):
		sfarsit = inceput + DURATA_FARA_SFARSIT_MS
		if i + 1 < len(gasite) and gasite[i + 1][0] > inceput:
			sfarsit = min(sfarsit, gasite[i + 1][0])
		r.adauga(inceput, sfarsit, t.replace(u"|", u"\n"))
	return r.sortate()


def citesteSubViewer(text):
	linii = _linii(text)
	r = _Replici()
	i, n = 0, len(linii)
	v1 = []
	while i < n:
		rand = linii[i].strip()
		m = _SUBVIEWER2.match(rand)
		if m:
			inceput = _ms(*m.group(1, 2, 3, 4))
			sfarsit = _ms(*m.group(5, 6, 7, 8))
			i += 1
			bucati = []
			while i < n and linii[i].strip():
				bucati.append(linii[i])
				i += 1
			t = u"\n".join(bucati)
			t = re.sub(r"(?i)\[br\]", u"\n", t)
			r.adauga(inceput, sfarsit, t)
			continue
		m1 = _SUBVIEWER1.match(rand)
		if m1:
			v1.append((i, ((int(m1.group(1)) * 60 + int(m1.group(2))) * 60 + int(m1.group(3))) * 1000))
		i += 1
	# SubViewer 1: [hh:mm:ss] / text / [hh:mm:ss] (end), an empty line between subtitles
	k = 0
	while k < len(v1):
		poz, inceput = v1[k]
		textul = []
		j = poz + 1
		while j < n and linii[j].strip() and not _SUBVIEWER1.match(linii[j].strip()):
			textul.append(linii[j])
			j += 1
		sfarsit = None
		if k + 1 < len(v1) and v1[k + 1][0] == j:
			sfarsit = v1[k + 1][1]
			k += 2
		else:
			k += 1
		if textul:
			r.adauga(inceput, sfarsit, re.sub(r"(?i)\[br\]", u"\n", u"\n".join(textul)).replace(u"|", u"\n"))
	return r.sortate()


def claseSami(text):
	"""Languages of a SAMI file: [(class, language from definition or None)], in order from <STYLE>."""
	stil = re.search(r"(?is)<style[^>]*>(.*?)</style>", text[:OCTETI_PROBA])
	clase = []
	if stil:
		for m in re.finditer(r"\.([A-Za-z0-9_-]+)\s*\{([^}]*)\}", stil.group(1)):
			corp = m.group(2)
			limba = re.search(r"(?i)lang\s*:\s*([A-Za-z]{2,3})", corp)
			nume = re.search(r"(?i)name\s*:\s*([^;]+)", corp)
			clase.append((m.group(1), (limba and limba.group(1)) or (nume and nume.group(1).strip()) or None))
	if not clase:
		gasite = []
		for m in re.finditer(r"(?i)<p\s+class\s*=\s*\"?([A-Za-z0-9_-]+)", text[:OCTETI_PROBA]):
			if m.group(1) not in gasite:
				gasite.append(m.group(1))
		clase = [(c, None) for c in gasite]
	return clase


def citesteSami(text, clasa=None):
	"""Subtitles of a language (class) from a SAMI file; without class, first in file."""
	if clasa is None:
		clase = claseSami(text)
		clasa = clase[0][0] if clase else None
	sincronizari = []
	for m in re.finditer(r"(?is)<sync\s+start\s*=\s*\"?(\d+)\"?[^>]*>(.*?)(?=<sync[\s>]|</body|$)", text):
		inceput = int(m.group(1))
		for p in re.finditer(r"(?is)<p(?:\s+[^>]*?class\s*=\s*\"?([A-Za-z0-9_-]+)\"?)?[^>]*>(.*?)(?=<p[\s>]|$)", m.group(2)):
			if clasa is not None and p.group(1) is not None and p.group(1).lower() != clasa.lower():
				continue
			corp = re.sub(r"(?i)<br\s*/?>", u"\n", p.group(2))
			corp = re.sub(r"(?is)</?(?!i\b|/i\b)[a-z][^>]*>", u"", corp)
			sincronizari.append((inceput, corp))
			break
	r = _Replici()
	for i, (inceput, corp) in enumerate(sincronizari):
		gol = not corp.replace(u"&nbsp;", u"").replace(u"&#160;", u"").strip()
		if gol:
			continue
		sfarsit = sincronizari[i + 1][0] if i + 1 < len(sincronizari) else None
		if sfarsit is not None and sfarsit - inceput > 3 * DURATA_FARA_SFARSIT_MS:
			sfarsit = inceput + DURATA_FARA_SFARSIT_MS
		r.adauga(inceput, sfarsit, corp)
	return r.sortate()


def _timpAss(t):
	m = re.match(r"\s*(\d+):(\d{1,2}):(\d{1,2})[.:](\d{1,3})", t)
	if not m:
		return None
	return _ms(*m.group(1, 2, 3, 4))


def citesteAss(text):
	"""SSA/ASS, simple variant: dialogue text (after 9th Format field), no style; \\N = new line; subtitles with
	drawings (\\p1) are skipped; styles with top alignment and {\\an7}-{\\an9} = top subtitle."""
	sectiune = u""
	format_ev = [u"layer", u"start", u"end", u"style", u"name", u"marginl", u"marginr", u"marginv", u"effect", u"text"]
	format_stil = []
	stiluri_sus = set()
	r = _Replici()
	for rand in _linii(text):
		s = rand.strip()
		if s.startswith(u"[") and s.endswith(u"]"):
			sectiune = s.lower()
			continue
		if u":" not in s:
			continue
		cheie, rest = s.split(u":", 1)
		cheie = cheie.strip().lower()
		if sectiune in (u"[v4+ styles]", u"[v4 styles]"):
			if cheie == u"format":
				format_stil = [c.strip().lower() for c in rest.split(u",")]
			elif cheie == u"style" and format_stil:
				campuri = [c.strip() for c in rest.split(u",")]
				if u"alignment" in format_stil and u"name" in format_stil and len(campuri) == len(format_stil):
					try:
						a = int(campuri[format_stil.index(u"alignment")])
					except ValueError:
						a = 2
					sus = a in (7, 8, 9) if sectiune == u"[v4+ styles]" else a in (5, 6, 7)
					if sus:
						stiluri_sus.add(campuri[format_stil.index(u"name")].lower())
		elif sectiune == u"[events]":
			if cheie == u"format":
				format_ev = [c.strip().lower() for c in rest.split(u",")]
			elif cheie == u"dialogue":
				campuri = rest.split(u",", len(format_ev) - 1)
				if len(campuri) < len(format_ev) or u"text" not in format_ev:
					continue
				def camp(nume):
					return campuri[format_ev.index(nume)] if nume in format_ev else u""
				t = camp(u"text")
				if re.search(r"\{[^}]*\\p[1-9]", t):
					continue
				t = t.replace(u"\\N", u"\n").replace(u"\\n", u"\n").replace(u"\\h", u" ")
				sus = camp(u"style").strip().lower() in stiluri_sus
				r.adauga(_timpAss(camp(u"start")), _timpAss(camp(u"end")), t, sus)
	return r.sortate()


def replici(text, tip, fps=None, clasa=None):
	"""File text -> subtitles [(inceput_ms, sfarsit_ms, lines, top)], by its type."""
	if tip == TIP_SRT:
		return citesteSrt(text)
	if tip == TIP_VTT:
		return citesteVtt(text)
	if tip == TIP_MICRODVD:
		cadre, fps_fisier = citesteMicroDvd(text)
		return cadreInMs(cadre, fps or fps_fisier)
	if tip == TIP_MPL2:
		return citesteMpl2(text)
	if tip == TIP_TMPLAYER:
		return citesteTmPlayer(text)
	if tip == TIP_SUBVIEWER:
		return citesteSubViewer(text)
	if tip == TIP_SAMI:
		return citesteSami(text, clasa)
	if tip in (TIP_SSA, TIP_ASS):
		return citesteAss(text)
	return []


def pentruNucleu(lista):
	"""Subtitles -> tuples for setExternalSubtitleCues: (inceput_ms, sfarsit_ms, text, top)."""
	return [(a, b, textPentruNucleu(randuri), sus) for a, b, randuri, sus in lista]


# ------------------------------------------------------------------ finding files and language from name

def _limbi():
	"""Components/HdsPisteLimbi (language table), or None."""
	try:
		from Components import HdsPisteLimbi as L
		return L
	except ImportError:
		try:
			import HdsPisteLimbi as L
			return L
		except ImportError:
			return None


_SEMNE_FORCED = frozenset(("forced", "fortat", u"forțat", "fortate", u"forțate", "forc"))
_SEMNE_SURZI = frozenset(("sdh", "cc", "hoh", "surzi", "hearing"))
_NU_LIMBA = frozenset(("sub", "subs", "subtitle", "subtitles", "subtitrare", "subtitrari", "srt", "track", "default",
	"full", "complet", "complete", "web", "bluray", "dvd", "hdtv", "x264", "x265", "h264", "hevc", "1080p", "720p"))


def limbaDinNume(rest):
	"""Part of the name between movie name and extension (".ro.forced", "_English", ".en.sdh") -> (canonical language or None, forced,
	hearing impaired). "hi" means "hearing impaired" only next to another language word (otherwise it is Hindi)."""
	cuvinte = [c for c in re.split(r"[\s._\-\[\](),]+", rest) if c]
	L = _limbi()
	limba = None
	forced = surzi = False
	are_hi = False
	for c in reversed(cuvinte):
		cl = c.lower()
		if cl in _SEMNE_FORCED:
			forced = True
			continue
		if cl in _SEMNE_SURZI:
			surzi = True
			continue
		if cl == "hi":
			are_hi = True
			continue
		if cl in _NU_LIMBA or cl.isdigit() or limba is not None or L is None:
			continue
		gasita = L.limbaCanonica(c)
		if gasita:
			limba = gasita
	if are_hi:
		if limba is not None:
			surzi = True
		elif L is not None:
			limba = L.limbaCanonica("hi")
	return limba, forced, surzi


def _potrivesteNumele(nume, baza):
	"""File `nume` belongs to the movie with name without extension `baza` (case insensitive): "film.srt",
	"film.ro.srt", "film_en.srt", "film [ro].srt"; not "film 2.srt" (another movie in the same folder)."""
	n = nume.lower()
	b = baza.lower()
	if not n.startswith(b):
		return None
	rest = nume[len(baza):]
	if os.path.splitext(n)[0] == b:
		return u""
	for sep in SEPARATORI_NUME:
		if rest.startswith(sep):
			return os.path.splitext(rest)[0]
	return None


_CLASA_IN_NUME = re.compile(r"^(.*\S) \(([^()/]{1,40})\)$")


def numeAfisat(nume, film=u"", limbaCunoscuta=False, maxim=20):
	"""Name of a file next to the movie, shortened for a narrow column: part after the movie name
	("Film.2024.x264-GROUP.ro.forced.srt" -> "ro.forced.srt", "Subs/Film...ro.srt" -> "Subs/ro.srt"); a name not
	starting with the movie name (or is the movie name itself) keeps its end ("…x264-GROUP.srt"), the part that
	distinguishes files. SAMI class or VobSub track in parentheses ("film.smi (ROMRO)") is omitted when the language is known:
	the language column shows it. The memory key remains the full name; this is only for the screen."""
	nume = nume or u""
	m = _CLASA_IN_NUME.match(nume)
	if m and limbaCunoscuta:
		nume = m.group(1)
	dosar, fisier = os.path.split(nume)
	if dosar.startswith(u"/"):
		dosar = u""       # A file chosen by the user from another location: only its name.
	baza = os.path.splitext(os.path.basename(film or u""))[0]
	scurt = fisier
	if baza and fisier.lower().startswith(baza.lower()) and len(fisier) > len(baza):
		rest = fisier[len(baza):]
		if os.path.splitext(rest)[0].strip(u"._- []()"):
			scurt = rest.lstrip(u"._- ")
	if dosar:
		scurt = dosar + u"/" + scurt
	if maxim and len(scurt) > maxim:
		scurt = u"…" + scurt[-(maxim - 1):]
	return scurt


def gasesteFisiere(cale_film, subdosare=True, listeaza=None, esteDosar=None, marime=None):
	"""Movie subtitle files: [{"path", "name" (short, relative to movie folder), "ext", "rest" (part
	between movie name and extension, "" for film.srt), "size"}], at most MAX_FISIERE, in order: movie
	folder, then subfolders. System functions can be replaced (tests)."""
	listeaza = listeaza or os.listdir
	esteDosar = esteDosar or os.path.isdir
	marime = marime or os.path.getsize
	dosar, nume_film = os.path.split(cale_film)
	baza = os.path.splitext(nume_film)[0]
	try:
		intrari = sorted(listeaza(dosar or u"."))
	except (OSError, IOError):
		return []
	filme = [n for n in intrari if os.path.splitext(n)[1].lower() in EXTENSII_FILM]
	gasite = []

	def ia(cale, scurt, rest, ext):
		if len(gasite) >= MAX_FISIERE:
			return
		try:
			m = marime(cale)
		except (OSError, IOError):
			return
		gasite.append({"cale": cale, "nume": scurt, "ext": ext, "rest": rest, "marime": m})

	idx = set(os.path.splitext(n)[0].lower() for n in intrari if n.lower().endswith(".idx"))
	for n in intrari:
		ext = os.path.splitext(n)[1].lower()
		if ext not in EXTENSII or n == nume_film:
			continue
		if ext == ".sub" and os.path.splitext(n)[0].lower() in idx:
			continue      # VobSub (.idx + .sub): images, not text.
		rest = _potrivesteNumele(n, baza)
		if rest is None:
			continue
		ia(os.path.join(dosar, n), n, rest, ext)
	if subdosare:
		for d in intrari:
			if d.lower() not in SUBDOSARE:
				continue
			cale_d = os.path.join(dosar, d)
			if not esteDosar(cale_d):
				continue
			try:
				sub = sorted(listeaza(cale_d))
			except (OSError, IOError):
				continue
			idx_sub = set(os.path.splitext(n)[0].lower() for n in sub if n.lower().endswith(".idx"))
			for n in sub:
				ext = os.path.splitext(n)[1].lower()
				if ext not in EXTENSII:
					continue
				if ext == ".sub" and os.path.splitext(n)[0].lower() in idx_sub:
					continue
				rest = _potrivesteNumele(n, baza)
				if rest is None:
					if len(filme) != 1:
						continue
					rest = os.path.splitext(n)[0]   # Only movie in the folder: the full name can indicate the language.
				ia(os.path.join(cale_d, n), d + u"/" + n, rest, ext)
	return gasite


def limbiIdx(text):
	"""Languages of a VobSub .idx: [(track index, code written at "id:")], in the order from the file."""
	rez = []
	for m in re.finditer(r"(?m)^id:\s*([A-Za-z-]*)\s*,\s*index:\s*(\d+)", text):
		rez.append((int(m.group(2)), m.group(1)))
	return rez


def _cercetaImagine(intrare, date):
	"""First look into an image-subtitle file: .idx (VobSub, with .sub next to it) or .sup (PGS)."""
	limba, forced, surzi = limbaDinNume(intrare.get("rest") or u"")
	L = _limbi()
	baza = {"forced": forced, "surzi": surzi, "codare_gasita": u"", "clasa": None, "fps_fisier": None}
	if intrare["ext"] == ".sup":
		if date[:2] != b"PG":
			return []
		e = dict(intrare)
		e.update(baza)
		e.update({"tip": TIP_PGS, "limba": limba or u"und", "limba_din": "nume" if limba else None})
		return [e]
	text = date.decode("latin-1")
	if not text.startswith("# VobSub index file"):
		return []
	sub = os.path.splitext(intrare["cale"])[0] + ".sub"
	if not os.path.isfile(sub):
		return []
	rezultat = []
	piste = limbiIdx(text) or [(0, u"")]
	for index, cod in piste:
		e = dict(intrare)
		e.update(baza)
		l = limba
		ld = "nume" if limba else None
		if not l and cod and L is not None:
			l = L.limbaCanonica(cod)
			ld = "fisier" if l else None
		e.update({"tip": TIP_VOB, "limba": l or u"und", "limba_din": ld, "clasa": index, "sub": sub})
		if len(piste) > 1:
			e["nume"] = u"%s (%s)" % (intrare["nume"], cod or index)
		rezultat.append(e)
	return rezultat


def cercetaFisier(intrare, date, codare=CODARE_AUTO, implicita="cp1250"):
	"""First look into a file (its beginning, OCTETI_PROBA): format, encoding, language (from name, otherwise from text),
	forced/deaf, SAMI classes. Returns a list of entries (a SAMI file with two languages gives two), each a copy of
	`intrare` with new fields; a file that is not a subtitle gives an empty list."""
	if intrare.get("ext") in (".idx", ".sup"):
		return _cercetaImagine(intrare, date)
	text, gasita = decodeaza(date, codare, implicita)
	tip = recunoaste(text)
	if tip == TIP_NECUNOSCUT:
		return []
	if intrare["ext"] == ".sub" and tip not in (TIP_MICRODVD, TIP_SUBVIEWER):
		return []
	limba, forced, surzi = limbaDinNume(intrare.get("rest") or u"")
	limba_din = "nume" if limba else None
	rezultat = []
	clase = claseSami(text) if tip == TIP_SAMI else [(None, None)]
	L = _limbi()
	for clasa, limba_clasa in clase or [(None, None)]:
		e = dict(intrare)
		l = limba
		ld = limba_din
		if clasa is not None and limba_clasa and L is not None:
			lc = L.limbaCanonica(limba_clasa) or L.limbaCanonica(clasa[:2])
			if lc:
				l, ld = lc, "fisier"
		if l is None and pareRomana(text):
			l, ld = "ron", "text"
		e.update({"tip": tip, "limba": l or u"und", "limba_din": ld, "forced": forced, "surzi": surzi,
			"codare_gasita": gasita, "clasa": clasa, "fps_fisier": None})
		if clasa is not None:
			e["nume"] = u"%s (%s)" % (intrare["nume"], clasa)
		if tip == TIP_MICRODVD:
			e["fps_fisier"] = citesteMicroDvd(text[:4000])[1]
		rezultat.append(e)
	return rezultat


def citesteIntreg(intrare, date, codare=CODARE_AUTO, implicita="cp1250", virgula=True, fps=None):
	"""Entire file -> (subtitles for core, encoding used, encoding seems wrong)."""
	text, folosita = decodeaza(date, codare, implicita)
	if virgula and (intrare.get("limba") == "ron" or (intrare.get("limba") in (None, u"", u"und") and pareRomana(text))):
		text = cuVirgula(text)
	lista = replici(text, intrare.get("tip"), fps, intrare.get("clasa"))
	return pentruNucleu(lista), folosita, pareCodareGresita(text)


def _ms_idx(text):
	m = re.match(r"\s*(-?)(\d+):(\d+):(\d+)[:.,](\d+)", text)
	if not m:
		return None
	v = ((int(m.group(2)) * 60 + int(m.group(3))) * 60 + int(m.group(4))) * 1000 + int(m.group(5)[:3].ljust(3, "0"))
	return -v if m.group(1) else v


def pachetIdx(text, index=0):
	""".idx header (everything before the first track: palette, size) and `index` track packets:
	[(start_ms, position in .sub, 0)]. "delay:" moves the following packets."""
	antet = []
	pachete = []
	pista = None
	intarziere = 0
	for rand in text.splitlines():
		r = rand.strip()
		m = re.match(r"id:\s*[A-Za-z-]*\s*,\s*index:\s*(\d+)", r)
		if m:
			pista = int(m.group(1))
			intarziere = 0
			continue
		if pista is None:
			if r and not r.startswith("#"):
				antet.append(r)
			continue
		if pista != index:
			continue
		if r.startswith("delay:"):
			v = _ms_idx(r[6:])
			if v is not None:
				intarziere += v
		elif r.startswith("timestamp:"):
			m = re.match(r"timestamp:\s*([-\d:.,]+)\s*,\s*filepos:\s*([0-9a-fA-F]+)", r)
			if m:
				t = _ms_idx(m.group(1))
				if t is not None and t + intarziere >= 0:
					pachete.append((t + intarziere, int(m.group(2), 16), 0))
	return u"\n".join(antet), pachete


def seturiSup(cale, limita=MAX_SETURI_PGS):
	"""Display sets of a .sup (PGS), from segment headers: [(start_ms, position, length)]; a set starts at a
	composition (PCS) and ends at END. Only headers (13 bytes) are read and the rest is skipped."""
	rez = []
	try:
		with open(cale, "rb") as f:
			inceput = None
			pts = 0
			poz = 0
			while len(rez) < limita:
				antet = f.read(13)
				if len(antet) < 13:
					break
				if antet[:2] != b"PG":
					break
				tip = antet[10]
				lungime = (antet[11] << 8) | antet[12]
				if tip == 0x16:
					inceput = poz
					pts = (antet[2] << 24) | (antet[3] << 16) | (antet[4] << 8) | antet[5]
				f.seek(lungime, 1)
				poz += 13 + lungime
				if tip == 0x80 and inceput is not None:
					rez.append((pts // 90, inceput, poz - inceput))
					inceput = None
	except (OSError, IOError):
		pass
	return rez


def citesteOcteti(cale, cat=None):
	"""File bytes (at most `cat` or MAX_OCTETI_TEXT); None if it cannot be read."""
	try:
		with open(cale, "rb") as f:
			return f.read(cat if cat is not None else MAX_OCTETI_TEXT)
	except (OSError, IOError):
		return None


def fpsDinNucleu(valoare):
	"""sFrameRate from servicemp3 (dvbmediasink gives frames per 1000 seconds: 23976, 25000) -> fps, or None."""
	try:
		v = int(valoare)
	except (TypeError, ValueError):
		return None
	if v <= 0:
		return None
	f = v / 1000.0 if v > 1000 else float(v)
	return f if 10.0 <= f <= 120.0 else None


def fpsAles(fps_om, fps_fisier, fps_film):
	"""fps for MicroDVD: chosen by user, then written in file, then movie's, then 23.976."""
	for v in (fps_om, fps_fisier, fps_film):
		try:
			f = float(v)
		except (TypeError, ValueError):
			continue
		if 10.0 <= f <= 120.0:
			return f
	return FPS_IMPLICIT


# ------------------------------------------------------------------ movie memory

def cheieFilm(cale_film, marime):
	"""Movie filename and its size: a movie moved to another folder keeps its settings."""
	return u"%s|%d" % (os.path.basename(cale_film)[:200], int(marime or 0))


def _curataIntrare(v):
	if not isinstance(v, dict):
		return None
	rez = {}
	s = v.get("s")
	if s == OPRIT:
		rez["s"] = OPRIT
	elif isinstance(s, dict) and s.get("fel") in ("fisier", "pista"):
		curat = {"fel": s["fel"]}
		if s["fel"] == "fisier" and isinstance(s.get("nume"), str):
			curat["nume"] = s["nume"][:300]
		elif s["fel"] == "pista":
			try:
				curat["index"] = int(s.get("index", 0))
				curat["tip"] = int(s.get("tip", 0))
			except (TypeError, ValueError):
				return None
			curat["limbi"] = [str(x)[:8] for x in (s.get("limbi") or [])[:4]]
		rez["s"] = curat
	try:
		d = int(v.get("d", 0))
		if d:
			rez["d"] = max(-INTARZIERE_MAX_MS, min(INTARZIERE_MAX_MS, d))
	except (TypeError, ValueError):
		pass
	c = v.get("c")
	if isinstance(c, dict):
		rez["c"] = dict((str(k)[:300], str(x)[:20]) for k, x in list(c.items())[:MAX_FISIERE] if str(x) in _NUME_CODARE)
	f = v.get("f")
	if isinstance(f, dict):
		curat = {}
		for k, x in list(f.items())[:MAX_FISIERE]:
			try:
				fx = float(x)
			except (TypeError, ValueError):
				continue
			if 10.0 <= fx <= 120.0:
				curat[str(k)[:300]] = fx
		rez["f"] = curat
	a = v.get("a")
	if isinstance(a, list):
		rez["a"] = [str(x)[:1024] for x in a[:MAX_ADAUGATE] if isinstance(x, str) and x.startswith("/")]
	try:
		rez["t"] = int(v.get("t", 0))
	except (TypeError, ValueError):
		rez["t"] = 0
	return rez


class MemorieFilme(object):
	"""What is remembered for each movie: {"s": chosen source (OFF, {"type": "file", "name"} or {"type": "track",
	"index", "type", "languages"}), "d": delay in ms, "c": {filename: encoding}, "f": {filename: fps}, "a": [manually
	added paths], "t": time}. Writing is atomic (.new + fsync + os.replace); a corrupted or too large file is
	ignored; over maxFilme the oldest ones leave."""

	def __init__(self, cale=CALE_MEMORIE, maxFilme=MAX_FILME, maxOcteti=MAX_OCTETI_MEMORIE, ceas=None):
		self.cale = cale
		self.maxFilme = maxFilme
		self.maxOcteti = maxOcteti
		self.ceas = ceas or time.time
		self._date = None
		self._murdar = False
		self._lacat = threading.Lock()

	def _citeste(self):
		if self._date is not None:
			return self._date
		date = {}
		try:
			if os.path.getsize(self.cale) <= self.maxOcteti:
				with open(self.cale, "rb") as f:
					brut = json.loads(f.read().decode("utf-8"))
				if isinstance(brut, dict):
					for k, v in list(brut.items())[:self.maxFilme * 2]:
						curat = _curataIntrare(v)
						if isinstance(k, str) and curat is not None:
							date[k[:260]] = curat
			else:
				print("[HdsSubtitrariFilm] memoria filmelor e prea mare, o ignor")
		except (OSError, IOError):
			pass
		except (ValueError, UnicodeDecodeError):
			print("[HdsSubtitrariFilm] memoria filmelor e stricata, o ignor")
		self._date = date
		return date

	def film(self, cheie):
		with self._lacat:
			return dict(self._citeste().get(cheie) or {})

	def noteaza(self, cheie, **campuri):
		"""Change a movie's fields (in memory); save() writes them."""
		if not cheie:
			return False
		with self._lacat:
			date = self._citeste()
			v = dict(date.get(cheie) or {})
			for k, x in campuri.items():
				if x is None:
					v.pop(k, None)
				else:
					v[k] = x
			v["t"] = int(self.ceas())
			curat = _curataIntrare(v)
			if curat is None:
				return False
			date[cheie] = curat
			if len(date) > self.maxFilme:
				for k in sorted(date, key=lambda x: date[x].get("t", 0))[:len(date) - self.maxFilme]:
					del date[k]
			self._murdar = True
			return True

	def uita(self, cheie):
		with self._lacat:
			date = self._citeste()
			if cheie in date:
				del date[cheie]
				self._murdar = True
				return True
			return False

	def deSalvat(self):
		return self._murdar

	def _scrie(self, date):
		"""JSON (cut at maxOcteti, oldest movies leave) written atomically: .new + fsync + os.replace. `date` is a copy
		of the dictionary above: note() and forget() replace entries, do not change them in place."""
		text = json.dumps(date, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
		if len(text) > self.maxOcteti:
			date = dict(date)
			while date and len(text) > self.maxOcteti:
				for k in sorted(date, key=lambda x: date[x].get("t", 0))[:max(1, len(date) // 10)]:
					del date[k]
				text = json.dumps(date, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
		nou = self.cale + ".nou"
		try:
			d = os.path.dirname(self.cale)
			if d and not os.path.isdir(d):
				os.makedirs(d)
			fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
			try:
				rest = text
				while rest:
					rest = rest[os.write(fd, rest):]
				os.fsync(fd)
			finally:
				os.close(fd)
			os.replace(nou, self.cale)
			return True
		except (OSError, IOError) as e:
			print("[HdsSubtitrariFilm] memoria filmelor nu s-a scris: %s" % e)
			try:
				os.unlink(nou)
			except OSError:
				pass
			return False

	def salveaza(self):
		"""Writes memory in place, if changed; True if on disk (tests; on receiver salveazaPeFir)."""
		with self._lacat:
			if not self._murdar:
				return True
			if self._scrie(dict(self._citeste())):
				self._murdar = False
				return True
			return False

	def salveazaPeFir(self):
		"""Like save(), but JSON and fsync on a thread: only the top-level dictionary copy remains on the enigma2 thread. At
		most one write at a time; a change arriving while writing is written at the end, by the same thread."""
		with self._lacat:
			if not self._murdar:
				return
			self._murdar = False
			if getattr(self, "_inScriere", False):
				self._dinNou = True
				return
			self._inScriere = True
			self._dinNou = False
			copie = dict(self._citeste())

		def scrie(date):
			while True:
				reusit = self._scrie(date)
				with self._lacat:
					if not reusit:
						self._murdar = True
					if self._dinNou and reusit:
						self._dinNou = False
						date = dict(self._date or {})
						continue
					self._inScriere = False
					return
		fir = threading.Thread(target=scrie, args=(copie,), name="HdsSubtitrariFilm-memorie")
		fir.daemon = True
		fir.start()


def sursaDinTuplu(tuplu, L=None):
	"""Tuple of a subtitle from getSubtitleList (or None = no subtitle) -> what is remembered for the movie."""
	if not tuplu:
		return OPRIT
	try:
		index = int(tuplu[1])
		tip = int(tuplu[2])
	except (TypeError, ValueError, IndexError):
		return None
	if index >= INDEX_FISIER:
		if len(tuplu) > 6 and tuplu[6]:
			return {"fel": "fisier", "nume": u"%s" % tuplu[6]}
		return None
	limba = tuplu[4] if len(tuplu) > 4 else u""
	limbi = (L.limbiDinText(limba)[:4] if L is not None else []) if limba else []
	return {"fel": "pista", "index": index, "tip": tip, "limbi": limbi}


def potrivesteSursa(tupluri, sursa, L=None):
	"""Tuple from the current list that is the remembered source, or None. A file by name; a track from container by number
	and language, then by language and type."""
	if not isinstance(sursa, dict):
		return None
	if sursa.get("fel") == "fisier":
		for t in tupluri:
			if len(t) > 6 and int(t[1]) >= INDEX_FISIER and u"%s" % t[6] == sursa.get("nume"):
				return t
		return None
	limbi = sursa.get("limbi") or []
	pista = [t for t in tupluri if int(t[1]) < INDEX_FISIER]

	def limbiT(t):
		return (L.limbiDinText(t[4])[:4] if L is not None else []) if len(t) > 4 and t[4] else []
	for t in pista:
		if int(t[1]) == sursa.get("index") and set(limbiT(t)) == set(limbi):
			return t
	for t in pista:
		if limbi and set(limbiT(t)) == set(limbi) and int(t[2]) == sursa.get("tip"):
			return t
	return None


def _limbaPreferinta(L, pref, limbaReceptor):
	"""A subtitle preference (HdsPisteLimbi: "receiver", "nothing" or a language code) -> language code, or None."""
	if L is None or pref in (None, u"", getattr(L, "PREF_NIMIC", "nimic"), getattr(L, "PREF_CANAL", "canal")):
		return None
	if pref == getattr(L, "PREF_RECEPTOR", "receptor"):
		return L.limbaCanonica(limbaReceptor)
	return L.limbaCanonica(pref)


def alegeFilm(subtitrari, preferinte, limbaReceptor, niciodata=False, sursa=None, fisierIntai=True, forced=None,
		limbaSunet=None, L=None, rang=None):
	"""Automatic subtitle selection for a movie (clean). subtitles: common form from HdsPisteLimbi (subtitrareDinTuplu, with "tuple");
	source: what is remembered on the movie; forced(s) says if a subtitle is "forced"; limbaSunet: language of the playing audio
	track (canonical code) or None. -> (subtitle or None, reason), with reasons from HdsPisteLimbi. For the same language,
	the file next to the movie takes precedence over the track in the movie (fisierIntai). A forced subtitle (only subtitles in
	another language) is chosen when the sound is in the desired language; otherwise the complete one first. rank(s): between
	files of the same language, the one with the lower number goes first (rangFisier)."""
	if sursa == OPRIT:
		return (None, "memorat-oprit")
	if sursa:
		t = potrivesteSursa([s["tuplu"] for s in subtitrari], sursa, L)
		if t is not None:
			for s in subtitrari:
				if s["tuplu"] is t:
					return (s, "memorat")
	if niciodata:
		return (None, "niciodata")
	forced = forced or (lambda s: bool(s.get("forced")))
	for nr, pref in enumerate(tuple(preferinte or ())[:3]):
		limba = _limbaPreferinta(L, pref, limbaReceptor)
		if not limba:
			continue
		candidati = [s for s in subtitrari if limba in s["limbi"]]
		if not candidati:
			continue

		def cheie(s):
			f = forced(s)
			if limbaSunet == limba:
				ordine_forced = 0 if f else 1
			else:
				ordine_forced = 1 if f else 0
			fisier = s["fel"] == "fisier" and s["pid"] >= INDEX_FISIER
			return (
				ordine_forced,
				1 if s["surzi"] else 0,
				0 if s["limbi"][0] == limba else 1,
				(0 if fisier else 1) if fisierIntai else (1 if fisier else 0),
				rang(s) if rang is not None else 0,
				s["index"],
			)
		return (sorted(candidati, key=cheie)[0], "preferinta-%d" % (nr + 1))
	return (None, "fara-potrivire")


def limbiAutomate(limbaMeniu, limbaSunet, tinuta=u""):
	"""RBX2212A (Eduard 23.12.2026 18:55): the languages in which the subtitle of a film may start by itself, in order (clean).
	limbaSunet None = unknown: a subtitle is wanted. `tinuta`: what the person chose last in a film: OPRIT = none, a language code =
	that one first. Nothing when the film already speaks the language of the menu."""
	if tinuta == OPRIT or not limbaMeniu or limbaSunet == limbaMeniu:
		return ()
	return (tinuta, limbaMeniu) if tinuta and tinuta != limbaMeniu else (limbaMeniu,)


def alegeSingura(subtitrari, limbaMeniu, limbaSunet=None, tinuta=u"", fisierIntai=True, forced=None, L=None, rang=None):
	"""The subtitle that starts by itself in a film: in the languages of limbiAutomate, never in another one; the whole one before one for
	the deaf, that one before a forced one. -> (subtitle or None, MOTIV_FILM or "fara-potrivire")."""
	for limba in limbiAutomate(limbaMeniu, limbaSunet, tinuta):
		s, _motiv = alegeFilm(subtitrari, (limba,), limba, fisierIntai=fisierIntai, forced=forced, L=L, rang=rang)
		if s is not None:
			return (s, MOTIV_FILM)
	return (None, "fara-potrivire")


def rangFisier(intrare):
	"""Between files in the same language: language written in name (film.ro.srt) or in file (SAMI) before the one guessed
	from text, and SubRip before other formats. Lower number = better."""
	din = intrare.get("limba_din")
	limba = 0 if din in ("nume", "fisier") else 2
	# one inside the movie, brought from the server only when chosen, after any file that is already here
	return limba + (0 if intrare.get("tip") == TIP_SRT else 1) + (4 if intrare.get("interna") else 0)


def eticheta(tuplu):
	"""Short label of a movie subtitle for lists: "SRT", "Text", "VobSub"."""
	try:
		return ETICHETE.get(int(tuplu[2]), u"")
	except (TypeError, ValueError, IndexError):
		return u""


# ================================================================== connection with enigma2 (late imports)

def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself (on PC)."""
	if not text:
		return text or u""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def initConfig():
	"""config.subtitles.hds_film_*: default encoding (also for MKV tracks that are not UTF-8), s t with cedilla -> ș ț,
	file next to movie before track from movie, search in subfolders. Can be called any number of times."""
	from Components.config import config, ConfigSubsection, ConfigSelection, ConfigText, ConfigYesNo
	if "subtitles" not in config.content.items:     # hasattr does not work: a missing subsection gives KeyError.
		config.subtitles = ConfigSubsection()
	s = config.subtitles
	if "hds_film_codare" in s.content.items:
		return s
	# Encoding names remain untranslated: setting is done at startup, before language is active, and ConfigSelection and
	# web page translate them on display.
	s.hds_film_codare = ConfigSelection(choices=list(CODARI_IMPLICITE), default="cp1250")
	s.hds_film_virgula = ConfigYesNo(default=True)
	s.hds_film_fisier_intai = ConfigYesNo(default=True)
	s.hds_film_subdosare = ConfigYesNo(default=True)
	# RBX2212A: in films only, the subtitle in the language of the menu starts by itself (channels: never, 13.11.2026); hds_film_tinuta =
	# what the person chose last in a film ("" nothing, OPRIT, or a language code), without a row on the screen
	s.hds_film_singura = ConfigYesNo(default=True)
	s.hds_film_tinuta = ConfigText(default="", fixed_size=False)
	return s


def _setari():
	"""(default encoding, comma, file first, subfolders), with default values if settings are missing."""
	try:
		s = initConfig()
		return (s.hds_film_codare.value, bool(s.hds_film_virgula.value), bool(s.hds_film_fisier_intai.value),
			bool(s.hds_film_subdosare.value))
	except Exception as e:
		print("[HdsSubtitrariFilm] setarile: %s" % e)
		return ("cp1250", True, True, True)


_MEMORIE = [None]


def memorie():
	if _MEMORIE[0] is None:
		_MEMORIE[0] = MemorieFilme()
	return _MEMORIE[0]


# movies from network locations played via http (DLNA, local bridge for FTP and WebDAV, Components/HdsStocareRetea):
# address -> {"path": virtual movie name in a folder in /tmp, next to downloaded subtitles, "size"}
_RETEA = {}


T_SE_ADUCE = N_("Subtitrarea din film se pregătește pe server. Apare singură, de obicei în mai puțin de un minut.")
ASTEPTARE_RETEA_S = 20.0     # how long the search waits for the subtitles still being brought from a server


def inregistreazaRetea(adresa, cale_virtuala, marime=0, gata=None, nume=None, la_cerere=None):
	"""A movie from network played via address: its subtitles are searched next to cale_virtuala (downloaded there).
	`gata`: threading.Event set when they are all there (the search waits for it on its thread); `nume`: file path -> name
	shown in lists instead of the file name; `la_cerere()` -> subtitles listed at once but brought only when one is chosen (those
	inside a movie, which a server takes long to pull out): [{"cale", "nume", "limba", "forced", "surzi", "aduce": f() ->
	True when the file is at `cale`}]."""
	_RETEA.clear()
	_RETEA[adresa] = {"cale": cale_virtuala, "marime": int(marime or 0), "gata": gata, "nume": nume, "la_cerere": la_cerere}


def uitaRetea():
	_RETEA.clear()


def caleLocala(cale):
	"""Path used to search for subtitles: the virtual one for a network movie played via address, otherwise the same."""
	r = _RETEA.get(cale)
	return r["cale"] if r else cale


def esteFilm(cale):
	"""Video file played by servicemp3 (not a .ts recording, not a network stream; a movie from a network location
	played via address does, by its virtual path)."""
	try:
		cale = caleLocala(cale)
		return isinstance(cale, str) and cale.startswith("/") and os.path.splitext(cale)[1].lower() in EXTENSII_FILM
	except Exception:
		return False


def _textRef(ref):
	try:
		return ref.toString() if ref is not None else u""
	except Exception:
		return u""


def _caleRef(ref):
	try:
		return caleLocala(ref.getPath()) if ref is not None else u""
	except Exception:
		return u""


class _Film(object):
	"""State of the playing movie: found files (in service order), queue of lines to give to the service."""

	def __init__(self, ref, cale, serviciu):
		self.ref = ref
		self.cale = cale
		self.serviciu = serviciu      # getPtrString(): same movie started again is a different service.
		self.marime = 0
		self.cheie = None
		self.fisiere = []
		self.lista_gata = False       # Thread finished file list.
		self.gata = False             # List given to service, or timeout passed.
		self.inregistrat = False
		self.coada = []               # (index, lines for core).
		self.pornit = time.time()
		self.oprit = False
		self.fire = 0
		self.lacat = threading.Lock()
		self.mesaj = u""
		self.nDat = 0                 # How many files the list last given to the service has (lines go only to them).
		self.adaugari = []            # (path, sample, done): files chosen by user, researched on thread, to be put in list on enigma2 thread.


_FILM = [None]
_CEAS = [None]
_CEAS_SALVARE = [None]
_SESIUNE = [None]


def _nav():
	try:
		import NavigationInstance
		return NavigationInstance.instance
	except Exception:
		return None


def _serviciuSiRef():
	nav = _nav()
	if nav is None:
		return None, None
	try:
		return nav.getCurrentService(), nav.getCurrentlyPlayingServiceReference()
	except Exception:
		return None, None


def _ptr(service):
	try:
		return service.getPtrString()
	except Exception:
		return u"%s" % id(service)


def _subtitrari(service):
	try:
		return service and service.subtitle()
	except Exception:
		return None


def _fpsFilm(service):
	try:
		from enigma import iServiceInformation
		info = service and service.info()
		return fpsDinNucleu(info.getInfo(iServiceInformation.sFrameRate)) if info else None
	except Exception:
		return None


def _porneste(ceas, functie, ms, repetat):
	from enigma import eTimer
	if ceas[0] is None:
		ceas[0] = eTimer()
		ceas[0].callback.append(functie)
	ceas[0].start(ms, not repetat)


def _programeazaSalvarea():
	"""Movie memory is written 3s after the last change (repeated delay press = one write)."""
	try:
		_porneste(_CEAS_SALVARE, _salveazaAcum, 3000, False)
	except Exception:
		memorie().salveazaPeFir()


def _salveazaAcum():
	memorie().salveazaPeFir()


def _filmCurent(service=None, ref=None):
	"""Currently playing movie, if its state is that of the current service; otherwise None."""
	f = _FILM[0]
	if f is None:
		return None
	if service is None or ref is None:
		service, ref = _serviciuSiRef()
	if service is None or _textRef(ref) != f.ref or _ptr(service) != f.serviciu:
		return None
	return f


def pregatit(session):
	"""Called from Components/HdsPisteLimbi.py (aplicaSubtitrare) every evUpdatedInfo: for a new movie it
	starts file search. True when automatic selection can work (file list is in service, or it is not a movie, or
	search passed TIMP_CAUTARE_S); False while still searching."""
	_SESIUNE[0] = session
	service, ref = _serviciuSiRef()
	cale = _caleRef(ref)
	if service is None or not esteFilm(cale):
		return True
	f = _filmCurent(service, ref)
	if f is None:
		_filmNou(service, ref, cale)
		return False
	return f.gata


def _filmNou(service, ref, cale):
	vechi = _FILM[0]
	if vechi is not None:
		vechi.oprit = True
		memorie().salveazaPeFir()
	f = _Film(_textRef(ref), cale, _ptr(service))
	_FILM[0] = f
	implicita, virgula, fisierIntai, subdosare = _setari()
	_pornesteFir(f, _cautaFisiere, (f, implicita, virgula, subdosare, _fpsFilm(service)))
	_porneste(_CEAS, _bate, 100, True)


def _pornesteFir(f, tinta, argumente):
	with f.lacat:
		f.fire += 1

	def lucreaza():
		try:
			tinta(*argumente)
		except Exception as e:          # nothing escapes a thread
			print("[HdsSubtitrariFilm] cautarea subtitrarilor: %s" % e)
			f.lista_gata = True
		finally:
			with f.lacat:
				f.fire -= 1
	fir = threading.Thread(target=lucreaza, name="HdsSubtitrariFilm")
	fir.daemon = True
	fir.start()


def _intrareAdaugata(f, cale):
	"""Entry (before first look) for a file chosen by user, wherever it is."""
	n = os.path.basename(cale)
	baza = os.path.splitext(os.path.basename(f.cale))[0]
	rest = _potrivesteNumele(n, baza)
	try:
		marime = os.path.getsize(cale)
	except (OSError, IOError):
		marime = 0
	return {"cale": cale, "nume": n if os.path.dirname(cale) == os.path.dirname(f.cale) else cale,
		"ext": os.path.splitext(n)[1].lower(), "rest": rest if rest is not None else os.path.splitext(n)[0],
		"marime": marime, "adaugat": True}


def _cautaFisiere(f, implicita, virgula, subdosare, fps_film):
	"""On thread: movie size (memory key), found files and manually added ones, first look in each,
	then full read, file by file, in queue."""
	retea = next((r for r in list(_RETEA.values()) if r["cale"] == f.cale), None) or {}
	if retea.get("gata") is not None:
		pana_la = time.time() + ASTEPTARE_RETEA_S
		while not f.oprit and time.time() < pana_la and not retea["gata"].wait(0.2):
			pass
	try:
		f.marime = os.path.getsize(f.cale)
	except (OSError, IOError):
		# Network movie played via address: size given by server.
		f.marime = retea.get("marime") or 0
	f.cheie = cheieFilm(f.cale, f.marime)
	mem = memorie().film(f.cheie)
	gasite = gasesteFisiere(f.cale, subdosare)
	stiute = set(g["cale"] for g in gasite)
	for cale in mem.get("a") or []:
		if cale in stiute or len(gasite) >= MAX_FISIERE or not os.path.isfile(cale):
			continue
		gasite.append(_intrareAdaugata(f, cale))
	codari = mem.get("c") or {}
	intrari = []
	for g in gasite:
		if f.oprit:
			return
		date = citesteOcteti(g["cale"], OCTETI_PROBA)
		if not date:
			continue
		g["nume"] = (retea.get("nume") or {}).get(g["cale"]) or g["nume"]
		for e in cercetaFisier(g, date, codari.get(g["nume"], CODARE_AUTO), implicita):
			e["codare"] = codari.get(e["nume"], CODARE_AUTO)
			e["proba"] = date[:OCTETI_PREVIZUALIZARE]
			intrari.append(e)
	if retea.get("la_cerere") is not None:
		L = _limbi()
		for g in retea["la_cerere"]():
			intrari.append({"cale": g["cale"], "nume": g["nume"], "ext": ".srt", "rest": u"", "marime": 0, "tip": TIP_SRT,
				"limba": (L.limbaCanonica(g["limba"]) if L is not None else g["limba"]) or u"und", "limba_din": "nume",
				"forced": bool(g.get("forced")), "surzi": bool(g.get("surzi")), "codare": CODARE_AUTO, "codare_gasita": u"",
				"clasa": None, "fps_fisier": None, "proba": b"", "aduce": g["aduce"], "interna": True})
	with f.lacat:
		# files chosen by human while search was running (adaugaFisier) remain in their places, first: their number in
		# the service list (100 + i) is already given to the SUB key and web
		alese = set(e["cale"] for e in f.fisiere)
		inceput = len(f.fisiere)
		noi = [e for e in intrari if e["cale"] not in alese][:max(0, MAX_FISIERE - inceput)]
		f.fisiere = f.fisiere + noi
		f.lista_gata = True
	fps_om = mem.get("f") or {}
	for k, e in enumerate(noi):
		if f.oprit:
			return
		if e.get("aduce") is None:
			_citesteInCoada(f, inceput + k, e, implicita, virgula, fps_om.get(e["nume"]), fps_film)


def _aduceInCoada(f, i, e, implicita, virgula):
	"""On thread: a subtitle brought only now, because it was chosen, then read like the others."""
	bun = False
	try:
		bun = e["aduce"]()
	except Exception as x:
		print("[HdsSubtitrariFilm] subtitrarea aleasa: %s" % type(x).__name__)
	e["aduce"] = None
	if not bun:
		e["eroare"] = "citire"
		return
	date = citesteOcteti(e["cale"], OCTETI_PROBA) or b""
	e["proba"] = date[:OCTETI_PREVIZUALIZARE]
	e["tip"] = recunoaste(decodeaza(date)[0]) or e["tip"]
	_citesteInCoada(f, i, e, implicita, virgula)


def _linieDinNou(f):
	"""AVA2112A: with many long files next to a movie only the lines of the running subtitle are kept for the voice and the
	translation made ahead (Components/HdsFilmAvans.py): one chosen later is read once more."""
	i = indexFisierActiv()
	if i is None or not 0 <= i < len(f.fisiere) or f.fisiere[i].get("aduce") is not None or f.fisiere[i].get("din_nou"):
		return
	from Components import HdsFilmAvans
	if HdsFilmAvans.lipseste(i):
		f.fisiere[i]["din_nou"] = True
		_reciteste(f, i)


def _aduceAleasa(f):
	"""On enigma2 thread: the running subtitle, if it is one that comes only when chosen, starts coming."""
	i = indexFisierActiv()
	e = f.fisiere[i] if i is not None and 0 <= i < len(f.fisiere) else None
	if e is None or e.get("aduce") is None or e.get("se_aduce"):
		return False
	e["se_aduce"] = True
	implicita, virgula, fisierIntai, subdosare = _setari()
	_arataPeEcran(_t(T_SE_ADUCE))
	_pornesteFir(f, _aduceInCoada, (f, i, e, implicita, virgula))
	return True


def _citesteImagini(f, i, e):
	"""On thread: index of packets of an image-subtitle file (without the packets themselves: service reads them)."""
	if e["tip"] == TIP_VOB:
		date = citesteOcteti(e["cale"], MAX_OCTETI_IDX)
		if not date:
			e["eroare"] = "citire"
			return
		info, pachete = pachetIdx(date.decode("latin-1"), e.get("clasa") or 0)
		element = ("imagini", TIP_VOB, e.get("sub") or os.path.splitext(e["cale"])[0] + ".sub", info, pachete)
	else:
		pachete = seturiSup(e["cale"])
		element = ("imagini", TIP_PGS, e["cale"], u"", pachete)
	e["replici"] = len(pachete)
	with f.lacat:
		f.coada = [x for x in f.coada if x[0] != i]
		f.coada.append((i, element))


def _citesteInCoada(f, i, e, implicita, virgula, fps_om=None, fps_film=None):
	if e["tip"] in TIPURI_IMAGINE:
		_citesteImagini(f, i, e)
		return
	if e.get("marime", 0) > MAX_OCTETI_TEXT:
		e["eroare"] = "mare"
		print("[HdsSubtitrariFilm] %s are peste %d KB, nu il citesc" % (e["nume"], MAX_OCTETI_TEXT // 1024))
		return
	date = citesteOcteti(e["cale"])
	if date is None:
		e["eroare"] = "citire"
		return
	fps = fpsAles(fps_om, e.get("fps_fisier"), fps_film) if e["tip"] == TIP_MICRODVD else None
	lista, folosita, rea = citesteIntreg(e, date, e.get("codare", CODARE_AUTO), implicita, virgula, fps)
	e["codare_folosita"] = folosita
	e["codare_rea"] = rea
	e["replici"] = len(lista)
	e["fps"] = fps
	with f.lacat:
		f.coada = [x for x in f.coada if x[0] != i]
		f.coada.append((i, lista))


def _listaPentruNucleu(fisiere):
	return [(e["nume"], e["limba"], e["tip"], (FLAG_FORCED if e["forced"] else 0) | (FLAG_SURZI if e["surzi"] else 0))
		for e in fisiere]


def _daLista(f, sub):
	"""Give service the current file list (on enigma2 thread). -> list given."""
	with f.lacat:
		lista = _listaPentruNucleu(f.fisiere)
	try:
		sub.setExternalSubtitles(lista)
		with f.lacat:
			f.nDat = len(lista)
	except Exception as e:
		print("[HdsSubtitrariFilm] lista subtitrarilor: %s" % e)
	return lista


def _arataPeEcran(text):
	"""Short message over movie, once (Notifications: does not stop currently open screen)."""
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text, MessageBox.TYPE_INFO, 6, "HdsSubtitrariFilm")
	except Exception as e:
		print("[HdsSubtitrariFilm] mesajul: %s" % e)


def _bate():
	"""On enigma2 thread, at 100ms while something to do: file list, then lines, one file per beat."""
	f = _FILM[0]
	service, ref = _serviciuSiRef()
	if f is None or service is None or _textRef(ref) != f.ref or _ptr(service) != f.serviciu:
		if f is not None:
			f.oprit = True
			_FILM[0] = None
			memorie().salveazaPeFir()
		if _CEAS[0] is not None:
			_CEAS[0].stop()
		return
	sub = _subtitrari(service)
	if sub is None:
		return
	with f.lacat:
		adaugare = f.adaugari.pop(0) if f.adaugari else None
	if adaugare is not None:
		cale, proba, gata = adaugare
		rezultat = _adauga(f, proba, sub)
		if gata is not None:
			try:
				gata(*rezultat)
			except Exception as e:
				print("[HdsSubtitrariFilm] fisierul ales: %s" % e)
		return
	if not f.inregistrat and f.lista_gata:
		f.gata = True
		f.inregistrat = True
		intarziere_ms = memorie().film(f.cheie).get("d", 0) if f.cheie else 0
		try:
			_CORECTAT[0] = _corectie()
			sub.setSubtitleDelay(int(intarziere_ms) + _CORECTAT[0])
		except Exception as e:
			print("[HdsSubtitrariFilm] intarzierea: %s" % e)
		lista = _daLista(f, sub)      # evUpdatedInfo -> automatic selection (HdsPisteLimbi)
		if lista:
			print("[HdsSubtitrariFilm] %d subtitrari langa film: %s" % (len(lista), u", ".join(x[0] for x in lista)[:300]))
		return
	if not f.gata and time.time() - f.pornit > TIMP_CAUTARE_S:
		# Slow NAS: selection does not wait; files come when search finishes (user-chosen ones remain).
		f.gata = True
		print("[HdsSubtitrariFilm] cautarea subtitrarilor dureaza, alegerea merge fara ele deocamdata")
		_daLista(f, sub)
		return
	with f.lacat:
		# Lines go only to files that the service already has in the list (nDat).
		element = None
		for k, x in enumerate(f.coada):
			if x[0] < f.nDat:
				element = f.coada.pop(k)
				break
	if element is not None:
		i, lista = element
		try:
			if isinstance(lista, tuple) and lista[0] == "imagini":
				sub.setExternalSubtitlePictures(i, lista[1], lista[2], lista[3], lista[4])
			else:
				sub.setExternalSubtitleCues(i, lista)
				from Components import HdsFilmAvans
				HdsFilmAvans.replici(i, lista, f.fisiere[i]["limba"] if i < len(f.fisiere) else u"")
		except Exception as e:
			print("[HdsSubtitrariFilm] replicile: %s" % e)
		e = f.fisiere[i] if i < len(f.fisiere) else None
		if e is not None and e.get("codare_rea") and indexFisierActiv() == i:
			f.mesaj = _t("Codarea pare greșită; alege alta din tasta SUB.")
			if not e.get("mesaj_aratat"):
				e["mesaj_aratat"] = True
				_arataPeEcran(f.mesaj)
		return
	adus = _aduceAleasa(f)
	_linieDinNou(f)
	with f.lacat:
		lucru = f.fire > 0 or bool(f.coada) or bool(f.adaugari) or not f.inregistrat
		la_cerere = any(e.get("aduce") is not None and not e.get("se_aduce") for e in f.fisiere)
	if adus:
		_porneste(_CEAS, _bate, 100, True)
	elif not lucru and la_cerere:
		_porneste(_CEAS, _bate, 1000, True)          # only a look at which subtitle runs
	elif not lucru and _CEAS[0] is not None:
		_CEAS[0].stop()


# ------------------------------------------------------------------ automatic selection and memory (from HdsPisteLimbi)

def singura(lista, limbaReceptor, service=None, forced=None, rang=None, sunet=None):
	"""alegeSingura with the settings of the receiver, for the running film: also for one played from a plain address (portal, VOD), which has
	no file here (HdsPisteLimbi.aplicaSubtitrare)."""
	try:
		s = initConfig()
		L = _limbi()
		if L is None or not s.hds_film_singura.value:
			return (None, "fara-potrivire")
		if sunet is None and service is not None:
			sunet = _limbaSunetului(service, L)
		return alegeSingura(lista, L.limbaCanonica(limbaReceptor), sunet, s.hds_film_tinuta.value, bool(s.hds_film_fisier_intai.value),
			forced, L, rang)
	except Exception as e:
		print("[HdsSubtitrariFilm] subtitrarea care porneste singura: %s" % type(e).__name__)
		return (None, "fara-potrivire")


def tineMinteLimba(tuplu):
	"""The person started a subtitle in a film, or stopped it (None): the next films follow."""
	L = _limbi()
	if L is None:
		return
	if tuplu:
		limbi = L.limbiDinText(tuplu[4]) if len(tuplu) > 4 else []
		if not limbi:
			return        # a track without a language says nothing about the next film
		valoare = limbi[0]
	else:
		valoare = OPRIT
	s = initConfig()
	if s.hds_film_tinuta.value != valoare:
		s.hds_film_tinuta.value = valoare
		s.hds_film_tinuta.save()
		from Components.config import configfile
		configfile.save()


def esteAdresaDeFilm(cale):
	"""A film played from an ordinary address (portal, VOD, home server): the address ends like a film file (clean)."""
	c = (cale or u"").strip().lower().replace("%3a", ":")
	if not c.startswith(("http://", "https://")):
		return False
	return os.path.splitext(c.split("?", 1)[0].split("#", 1)[0])[1] in EXTENSII_FILM


def _limbaSunetului(service, L):
	try:
		piste, curenta = L.pisteAudio(service)
		for p in piste:
			if p["index"] == curenta and p["limbi"]:
				return p["limbi"][0]
	except Exception:
		pass
	return None


def alege(lista, preferinte, limbaReceptor, niciodata, session=None):
	"""Automatic selection for the playing movie (HdsPisteLimbi.aplicaSubtitrare): movie memory, then preferences."""
	L = _limbi()
	service, ref = _serviciuSiRef()
	f = _filmCurent(service, ref)
	sursa = memorie().film(f.cheie).get("s") if (f is not None and f.cheie) else None
	fisiere = f.fisiere if f is not None else []

	def forced(s):
		i = s["pid"] - INDEX_FISIER
		return bool(s.get("forced")) or (s["fel"] == "fisier" and 0 <= i < len(fisiere) and bool(fisiere[i].get("forced")))
	def rang(s):
		i = s["pid"] - INDEX_FISIER
		return rangFisier(fisiere[i]) if s["fel"] == "fisier" and 0 <= i < len(fisiere) else 1
	fisierIntai = _setari()[2]
	sunet = _limbaSunetului(service, L) if L is not None else None
	ales, motiv = alegeFilm(lista, preferinte, limbaReceptor, niciodata, sursa, fisierIntai, forced, sunet, L, rang)
	if ales is None and motiv == "fara-potrivire" and lista:
		ales, motiv = singura(lista, limbaReceptor, forced=forced, rang=rang, sunet=sunet)
		if ales is None:
			return _pentruTraducere(lista, sunet)
	return ales, motiv


def _pentruTraducere(lista, sunet):
	"""AVA2112A: no preference fits and the translation is on: as on channels, the subtitle in the language of the translation, or one
	that can be translated ahead; nothing when the film already speaks that language"""
	from Components import HdsPisteLimbi as P, HdsFilmAvans
	limba = P.limbaTraducerii()
	if not limba or sunet == limba or not P.traducerePeCanal():
		return (None, "fara-potrivire")
	dupa = dict((tuple(s["tuplu"]), s) for s in lista)
	for t in HdsFilmAvans.ordinea(list(dupa), limba, sunet or ""):
		if limba in dupa[t]["limbi"]:
			return (dupa[t], P.MOTIV_TRADUCERE_TINTA)
		if HdsFilmAvans.text(t):
			return (dupa[t], P.MOTIV_TRADUCERE_TEXT)
	return (None, "fara-potrivire")


def noteazaAlegere(session, tuplu):
	"""User chose a subtitle (tuple) or "No subtitles" (None) for playing movie: remembered on movie."""
	try:
		tineMinteLimba(tuplu)
	except Exception as e:
		print("[HdsSubtitrariFilm] limba aleasa: %s" % type(e).__name__)
	f = _filmCurent()
	if f is None or not f.cheie:
		return False
	sursa = sursaDinTuplu(tuplu, _limbi())
	if sursa is None:
		return False
	memorie().noteaza(f.cheie, s=sursa)
	_programeazaSalvarea()
	return True


# ------------------------------------------------------------------ for SUB key and for web

def _tupluPornit(session=None):
	try:
		from Components import HdsPisteLimbi as L
		return L.subtitrare_pornita(L.infobarActiv(session))
	except Exception:
		return None


def indexFisierActiv(session=None):
	"""Number (in movie list) of the file started now, or None (a track from movie, or nothing)."""
	t = _tupluPornit(session)
	try:
		if t and int(t[1]) >= INDEX_FISIER:
			return int(t[1]) - INDEX_FISIER
	except (TypeError, ValueError, IndexError):
		pass
	return None


# the part of the delay that is not the person's: how far the player's clock is ahead of the picture (Components/HdsTimpFilm.py),
# never shown and never remembered on the movie
_CORECTAT = [0]


def _corectie():
	try:
		from Components import HdsTimpFilm
		return HdsTimpFilm.decalaj() // 90
	except Exception:
		return 0


def sincronizeaza():
	"""On enigma2 thread, after a jump: the subtitles follow the picture again. -> True when something changed."""
	nou = _corectie()
	if nou == _CORECTAT[0] or _filmCurent() is None:
		return False
	service, ref = _serviciuSiRef()
	sub = _subtitrari(service)
	if sub is None:
		return False
	try:
		om = int(sub.getSubtitleDelay()) - _CORECTAT[0]
		_CORECTAT[0] = nou
		sub.setSubtitleDelay(om + nou)
	except Exception as e:
		print("[HdsSubtitrariFilm] sincronizarea: %s" % e)
		return False
	return True


def intarziere():
	"""Subtitle delay for playing movie, in ms (0 without movie)."""
	service, ref = _serviciuSiRef()
	sub = _subtitrari(service)
	try:
		return int(sub.getSubtitleDelay()) - _CORECTAT[0] if sub else 0
	except Exception:
		return 0


def alegeIntarziere(ms=None, pas=None):
	"""Set delay (ms) or move it (step, ms); remembered on movie. -> (success, current delay)."""
	service, ref = _serviciuSiRef()
	f = _filmCurent(service, ref)
	sub = _subtitrari(service)
	if f is None or sub is None:
		return False, 0
	try:
		acum = int(sub.getSubtitleDelay()) - _CORECTAT[0]
	except Exception:
		acum = 0
	try:
		nou = int(ms) if ms is not None else acum + int(pas or 0)
	except (TypeError, ValueError):
		return False, acum
	nou = max(-INTARZIERE_MAX_MS, min(INTARZIERE_MAX_MS, nou))
	try:
		if sub.setSubtitleDelay(nou + _CORECTAT[0]) < 0:
			return False, acum
	except Exception:
		return False, acum
	if f.cheie:
		memorie().noteaza(f.cheie, d=nou if nou else None)
		_programeazaSalvarea()
	return True, nou


def _reciteste(f, i):
	implicita, virgula, fisierIntai, subdosare = _setari()
	service, ref = _serviciuSiRef()
	e = f.fisiere[i]
	if e.get("aduce") is not None:
		return          # not here yet: read with the chosen encoding when it comes
	fps_om = (memorie().film(f.cheie).get("f") or {}).get(e["nume"]) if f.cheie else None
	_pornesteFir(f, _citesteInCoada, (f, i, e, implicita, virgula, fps_om, _fpsFilm(service)))
	_porneste(_CEAS, _bate, 100, True)


def alegeCodare(cod, index=None):
	"""Encoding of a file (default the started one): re-read on thread and shown on spot; remembered on movie."""
	if cod not in dict(CODARI):
		return False
	f = _filmCurent()
	i = index if index is not None else indexFisierActiv()
	if f is None or i is None or not (0 <= i < len(f.fisiere)) or f.fisiere[i]["tip"] not in TIPURI_TEXT:
		return False
	e = f.fisiere[i]
	e["codare"] = cod
	if f.cheie:
		c = dict(memorie().film(f.cheie).get("c") or {})
		if cod == CODARE_AUTO:
			c.pop(e["nume"], None)
		else:
			c[e["nume"]] = cod
		memorie().noteaza(f.cheie, c=c)
		_programeazaSalvarea()
	f.mesaj = u""
	_reciteste(f, i)
	return True


def alegeFps(fps, index=None):
	"""fps of a MicroDVD file (default the started one): "auto" or a number from FPS_ALEGERI."""
	if fps not in dict(FPS_ALEGERI):
		return False
	f = _filmCurent()
	i = index if index is not None else indexFisierActiv()
	if f is None or i is None or not (0 <= i < len(f.fisiere)) or f.fisiere[i]["tip"] != TIP_MICRODVD:
		return False
	e = f.fisiere[i]
	if f.cheie:
		fx = dict(memorie().film(f.cheie).get("f") or {})
		if fps == "auto":
			fx.pop(e["nume"], None)
		else:
			fx[e["nume"]] = float(fps)
		memorie().noteaza(f.cheie, f=fx)
		_programeazaSalvarea()
	_reciteste(f, i)
	return True


def fpsAlesPentru(index=None):
	""""auto" or fps chosen by user for MicroDVD file (default the started one)."""
	f = _filmCurent()
	i = index if index is not None else indexFisierActiv()
	if f is None or i is None or not (0 <= i < len(f.fisiere)) or not f.cheie:
		return "auto"
	v = (memorie().film(f.cheie).get("f") or {}).get(f.fisiere[i]["nume"])
	for cod, text in FPS_ALEGERI:
		if cod != "auto" and v is not None and abs(float(cod) - float(v)) < 0.001:
			return cod
	return "auto"


def previzualizare(cod, index=None, cate=3):
	"""First `cate` lines of a file with `cod` encoding, to see immediately if ă ș ț come out well. From the beginning
	of the file kept in memory at first look (no disk on thread enigma2); first 4 KB, then 16 KB. -> list of texts."""
	f = _filmCurent()
	i = index if index is not None else indexFisierActiv()
	if f is None or i is None or not (0 <= i < len(f.fisiere)):
		return []
	e = f.fisiere[i]
	proba = e.get("proba") or b""
	if not proba:
		return []
	implicita, virgula, fisierIntai, subdosare = _setari()
	lista = []
	for cat in (4096, OCTETI_PREVIZUALIZARE):
		lista, folosita, rea = citesteIntreg(e, proba[:cat], cod, implicita, virgula, e.get("fps") or FPS_IMPLICIT)
		if len(lista) >= cate or cat >= len(proba):
			break
	return [x[2].replace(u"<i>", u"").replace(u"</i>", u"") for x in lista[:cate]]


def _probaFisier(f, cale):
	"""On thread (or in tests): verification and first look in a user-chosen file. -> (success, message, entries)."""
	ext = os.path.splitext(cale)[1].lower()
	if ext not in EXTENSII or not os.path.isfile(cale):
		return False, _t("Fișierul acesta nu este o subtitrare."), []
	if ext == ".sub":
		# A DVD .sub (VobSub) is read through the .idx next to it.
		for idx in (os.path.splitext(cale)[0] + ".idx", os.path.splitext(cale)[0] + ".IDX"):
			if os.path.isfile(idx):
				cale, ext = idx, ".idx"
				break
	if not f.cheie:
		# Movie size (memory key) not yet read by search thread: same value, read here.
		try:
			marime = os.path.getsize(f.cale)
		except (OSError, IOError):
			marime = 0
		f.cheie = f.cheie or cheieFilm(f.cale, marime)
	date = citesteOcteti(cale, OCTETI_PROBA)
	intrari = cercetaFisier(_intrareAdaugata(f, cale), date, CODARE_AUTO, _setari()[0]) if date else []
	if not intrari:
		return False, _t("Fișierul acesta nu este o subtitrare."), []
	for e in intrari:
		e["codare"] = CODARE_AUTO
		e["proba"] = date[:OCTETI_PREVIZUALIZARE]
	return True, u"", intrari


def _adauga(f, proba, sub=None):
	"""On enigma2 thread: researched entry enters movie list (or is found there), remembered on movie and given
	to service on spot, and while search still runs. -> (success, message, number in service list or None)."""
	reusit, mesaj, intrari = proba
	if not reusit:
		return False, mesaj, None
	e = intrari[0]
	with f.lacat:
		for i, x in enumerate(f.fisiere):
			if x["cale"] == e["cale"]:
				return True, u"", INDEX_FISIER + i
		if len(f.fisiere) >= MAX_FISIERE:
			return False, _t("Filmul are deja prea multe subtitrări."), None
		f.fisiere.append(e)
		i = len(f.fisiere) - 1
	if f.cheie:
		a = list(memorie().film(f.cheie).get("a") or [])
		if e["cale"] not in a:
			memorie().noteaza(f.cheie, a=(a + [e["cale"]])[-MAX_ADAUGATE:])
			_programeazaSalvarea()
	if sub is None:
		service, ref = _serviciuSiRef()
		sub = _subtitrari(service)
	if sub is not None:
		_daLista(f, sub)
	_reciteste(f, i)
	return True, u"", INDEX_FISIER + i


def adaugaFisier(cale, gata=None):
	"""A file chosen by human ("Choose other file..." on TV or web): enters movie list, is remembered on movie and can
	be started immediately, and while file search next to movie is still running. With
	`ready(success, message, number)`: reading and first look in file are done on a thread (a slow NAS does not
	stop menus), and adding and `gata` on thread enigma2, from _beat; returns (True, "", None) when reading started.
	Without `gata` (tests): everything in place. -> (success, message, its number in service list or None)."""
	f = _filmCurent()
	if f is None:
		return False, _t("Nu rulează niciun film."), None
	if os.path.splitext(cale or u"")[1].lower() not in EXTENSII:
		return False, _t("Fișierul acesta nu este o subtitrare."), None
	if gata is None:
		return _adauga(f, _probaFisier(f, cale))

	def lucreaza():
		proba = _probaFisier(f, cale)
		with f.lacat:
			f.adaugari.append((cale, proba, gata))
	_pornesteFir(f, lucreaza, ())
	_porneste(_CEAS, _bate, 100, True)
	return True, u"", None


def tupluri():
	"""List of subtitles of the playing service (tracks from movie, then files), as tuples."""
	service, ref = _serviciuSiRef()
	sub = _subtitrari(service)
	try:
		return [tuple(t) for t in (sub.getSubtitleList() if sub else []) or []]
	except Exception:
		return []


def tupluPentru(numar):
	"""Tuple from service list for number `numar` (100 + index to files), or None."""
	for t in tupluri():
		try:
			if int(t[1]) == int(numar):
				return t
		except (TypeError, ValueError, IndexError):
			continue
	return None


def stare(session=None):
	"""What the module knows about the playing movie, for screens and web: {"movie", "name", "files": [{index, name,
	language, format, encoding, codare_gasita, forced, deaf, lines, error}], "active" (number in list or None),
	"intarziere_ms", "encoding", "codare_gasita", "fps", "e_text", "e_microdvd", "message", "cautare_in_curs"}."""
	service, ref = _serviciuSiRef()
	f = _filmCurent(service, ref)
	rez = {"film": f is not None, "nume": os.path.basename(f.cale) if f is not None else u"", "fisiere": [],
		"activ": None, "intarziere_ms": 0, "codare": CODARE_AUTO, "codare_gasita": u"", "fps": "auto", "e_microdvd": False,
		"e_text": False, "mesaj": u"", "cautare_in_curs": False}
	if f is None:
		return rez
	rez["intarziere_ms"] = intarziere()
	rez["cautare_in_curs"] = not f.lista_gata
	rez["mesaj"] = f.mesaj
	activ = indexFisierActiv(session)
	with f.lacat:
		fisiere = list(f.fisiere)
	for i, e in enumerate(fisiere):
		rez["fisiere"].append({"index": INDEX_FISIER + i, "nume": e["nume"], "limba": e["limba"],
			"format": ETICHETE.get(e["tip"], u""), "codare": e.get("codare", CODARE_AUTO),
			"codare_gasita": e.get("codare_folosita") or e.get("codare_gasita") or u"", "forced": bool(e.get("forced")),
			"surzi": bool(e.get("surzi")), "replici": e.get("replici"), "eroare": e.get("eroare"),
			"adaugat": bool(e.get("adaugat"))})
	if activ is not None and 0 <= activ < len(fisiere):
		e = fisiere[activ]
		rez["activ"] = INDEX_FISIER + activ
		rez["codare"] = e.get("codare", CODARE_AUTO)
		rez["codare_gasita"] = e.get("codare_folosita") or e.get("codare_gasita") or u""
		rez["e_text"] = e["tip"] in TIPURI_TEXT
		rez["e_microdvd"] = e["tip"] == TIP_MICRODVD
		rez["fps"] = fpsAlesPentru(activ)
	return rez


def textIntarziere(ms):
	"""+1,5 s / −0,3 s / 0 s (virgula zecimala)."""
	try:
		ms = int(ms)
	except (TypeError, ValueError):
		ms = 0
	if ms == 0:
		return u"0 s"
	semn = u"+" if ms > 0 else u"−"
	a = abs(ms)
	if a % 1000 == 0:
		return u"%s%d s" % (semn, a // 1000)
	if a % 100 == 0:
		return u"%s%d,%d s" % (semn, a // 1000, (a % 1000) // 100)
	return u"%s%d,%03d s" % (semn, a // 1000, a % 1000)
