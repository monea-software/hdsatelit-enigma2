# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRdsText.py: radio text (RDS RadioText) and track (RT+) of the active station, for the radio screen, web page,
# and old RDS screens (Screens/RdsDisplay.py, Components/Converter/RdsInfo.py).
#
# Two guards, each sufficient on its own:
# 1. Source: a text is taken only after the kernel RDS decoder (lib/dvb/radiotext.cpp) has announced a good message
#    (CRC verified) for the current service: evUpdatedRadioText for radio text, evUpdatedRtpText for the track. At evStart
#    and evEnd, the state is cleared. The kernel reads RDS from auxiliary MPEG frame data, from a separate PID
#    and, for AAC stations (LATM / LOAS, ADTS), from DSE elements of the frames; a station that does not send RDS
#    gives no event, so nothing is shown, regardless of what is in the decoder memory. The listener is placed FIRST
#    in Navigation.event (before ServiceEventTracker), so that screens reading the text at the same event find the
#    set state.
# 2. Text: bytes are decoded into the appropriate character set and the text is verified before display; what does not look
#    like human-written text (control characters, meaningless symbols, too few letters) is not shown.
#
# Bytes: getText() from servicedvb.cpp passes bytes through convertLatin1UTF8, so each byte becomes the character with the same
# code (0-255) and the bytes are reconstructed exactly with encode("latin-1"). Text with characters above 255 is already decoded.
#
# Character sets: RDS writes text in the EBU Latin set (IEC 62106, annex E), but some encoders send ISO-8859-1, ISO-8859-15,
# ISO-8859-2, or UTF-8; with BOM, also UTF-16. Choice: BOM -> UTF-16; valid UTF-8 with letters above ASCII -> UTF-8;
# otherwise each possible set receives a score based on the letters it provides (common letters in European
# languages win, rare symbols and control characters lose) and the best one wins. 0x80-0x9F bytes are control
# characters in ISO-8859, but lowercase letters in EBU Latin (ä ö ü é ...), so EBU text comes out as EBU.
#
# Lines: 0x0A (desired new line), 0x0B and tab become space; 0x0D (end of message) cuts the text; 0x1F (desired
# hyphenation) disappears; repeated spaces are collapsed.
#
# The file imports nothing from enigma2 on load: PC tests use it directly. Also works on Python 2.

import unicodedata

try:
	unicode
except NameError:  # Python 3
	unicode = str
	unichr = chr

# ---------------------------------------------------------------- EBU Latin set (IEC 62106, annex E, 0x80-0xFF)

_EBU_RANDURI = (
	u"áàéèíìóòúùÑÇŞß¡Ĳ",  # 0x80
	u"âäêëîïôöûüñçşğıĳ",  # 0x90
	u"ªα©‰Ǧěňőπ€£$←↑→↓",        # 0xA0
	u"º¹²³±İńűµ¿÷°¼½¾§",  # 0xB0
	u"ÁÀÉÈÍÌÓÒÚÙŘČŠŽĐĿ",  # 0xC0
	u"ÂÄÊËÎÏÔÖÛÜřčšžđŀ",  # 0xD0
	u"ÃÅÆŒŷÝÕØÞŊŔĆŚŹŦð",  # 0xE0
	u"ãåæœŵýõøþŋŕćśźŧ�",  # 0xF0
)
EBU_LATIN = u"".join(_EBU_RANDURI)
# at the bottom, the EBU Latin table has different signs than ASCII only on three codes (0x5E, 0x60, 0x7E); "$" (0x24) is
# "¤" in the table, but encoders send the dollar sign there, so it remains "$".
_EBU_JOS = {0x5E: u"―", 0x60: u"‖", 0x7E: u"¯"}

MAX_TEXT = 128     # RadioText has 64 characters; track (RT+, "title (artist)") about the same at most.


def _ebu(octeti):
	rez = []
	for o in bytearray(octeti):
		if o >= 0x80:
			rez.append(EBU_LATIN[o - 0x80])
		else:
			rez.append(_EBU_JOS.get(o) or unichr(o))
	return u"".join(rez)


# ---------------------------------------------------------------- score of a decoded text

# common letters in European station texts (German, French, Spanish, Italian, Portuguese, Dutch, Nordic
# languages): +2
_LITERE_DES = frozenset(u"äöüßÄÖÜéèêëàâáíìîïóòôõúùûñçãåæøœÉÈÊÀÂÁÍÎÓÔÚÇÑÅÆØ")
# letters from Central and Eastern Europe and Turkish (Romanian, Czech, Polish, Hungarian, Slovak, Croatian): +1
_LITERE_EST = frozenset(u"ăâîșțşţĂÂÎȘȚŞŢčšžřěůýćńśźżłąęőűğıČŠŽŘĚŮÝĆŃŚŹŻŁĄĘŐŰĞİđĐ")
# common signs in texts (and "|", placed by many stations between artist and title): neutral
_SEMNE_BUNE = frozenset(u" .,;:!?-+/&'\"()[]*#%@_=|€£$°«»„“”‘’–—…•·§")


def _punctaj_caracter(c):
	if c in _SEMNE_BUNE:
		return 0
	if u"0" <= c <= u"9" or u"a" <= c <= u"z" or u"A" <= c <= u"Z":
		return 1
	if c in _LITERE_DES:
		return 2
	if c in _LITERE_EST:
		return 1
	cat = unicodedata.category(c)
	if cat[0] == u"C" or c == u"�":
		return -6          # control, unused, private: not text
	if cat[0] == u"L":
		return -1          # litera rara (ŀ, ŷ, ŧ, Ŋ, α ...)
	return -3              # simbol rar (¤, ¿, ³, ‰, sageti ...)


def punctaj(text):
	return sum(_punctaj_caracter(c) for c in text)


# ---------------------------------------------------------------- decoding

def _utf8_cu_litere(octeti):
	"""UTF-8 text if bytes are valid UTF-8 and have at least one character above ASCII, otherwise None."""
	try:
		t = bytes(octeti).decode("utf-8")
	except (UnicodeDecodeError, ValueError):
		return None
	return t if any(ord(c) > 0x7F for c in t) else None


def _candidati(octeti):
	"""[(name, text)] in order of preference for equal scores."""
	rez = [("ebu", _ebu(octeti))]
	for nume in ("iso-8859-15", "iso-8859-1", "iso-8859-2"):
		try:
			rez.append((nume, bytes(octeti).decode(nume)))
		except (UnicodeDecodeError, LookupError):
			pass
	return rez


def decodeaza_octeti(octeti):
	"""(decoded text, chosen set) for the bytes of an RDS message, before cleaning and verification."""
	octeti = bytes(bytearray(octeti))
	if octeti[:2] in (b"\xfe\xff", b"\xff\xfe"):
		try:
			return octeti.decode("utf-16"), "utf-16"
		except (UnicodeDecodeError, ValueError):
			return u"", "utf-16"
	# text ends at the first byte 0 (C buffers are filled with 0)
	zero = octeti.find(b"\x00")
	if zero >= 0:
		octeti = octeti[:zero]
	if not octeti:
		return u"", "gol"
	if all(o < 0x80 and o not in _EBU_JOS for o in bytearray(octeti)):
		return octeti.decode("ascii"), "ascii"
	t = _utf8_cu_litere(octeti)
	if t is not None:
		return t, "utf-8"
	bun = None
	for nume, text in _candidati(octeti):
		p = punctaj(text)
		if bun is None or p > bun[0]:
			bun = (p, text, nume)
	return bun[1], bun[2]


def curata(text):
	"""Lines and spaces: 0x0D cuts, 0x0A / 0x0B / tab become space, 0x1F and DVB highlighting signs disappear."""
	if not text:
		return u""
	cr = text.find(u"\r")
	if cr >= 0:
		text = text[:cr]
	for c in (u"\n", u"\x0b", u"\t", u"\u2028", u"\u2029"):
		text = text.replace(c, u" ")
	for c in (u"\x1f", u"\u00ad", u"\u0086", u"\u0087"):
		text = text.replace(c, u"")
	return u" ".join(text.split())


def e_text_valid(text):
	"""True if the (cleaned) text looks like human-written text: no control characters, with enough letters and digits
	(from any alphabet: Latin, Cyrillic, Greek...), without too many rare signs (¤ ¿ ³ ‰ arrows, symbols)."""
	if not text or len(text) > MAX_TEXT:
		return False
	vizibile = [c for c in text if c != u" "]
	if not vizibile:
		return False
	litere = 0
	rare = 0
	for c in vizibile:
		cat = unicodedata.category(c)
		if cat[0] == u"C" or c == u"�":
			return False
		if cat[0] == u"L" or cat == u"Nd":
			litere += 1
		elif c not in _SEMNE_BUNE:
			rare += 1
	if litere < 2:
		return False
	# at least half of the visible signs are letters or digits; at most one in ten is rare.
	return litere * 2 >= len(vizibile) and rare * 10 <= len(vizibile)


def din_octeti(octeti):
	"""Bytes of an RDS message -> text ready to show, or u"" if it is not a valid text."""
	text, _set = decodeaza_octeti(octeti)
	text = curata(text)
	return text if e_text_valid(text) else u""


def din_nucleu(valoare):
	"""What iRdsDecoder.getText() gives (str / bytes / None) -> text ready to show, or u""."""
	if valoare is None:
		return u""
	if isinstance(valoare, bytes):
		return din_octeti(valoare)
	try:
		valoare = unicode(valoare)
	except Exception:
		return u""
	if not valoare:
		return u""
	if all(ord(c) < 0x100 for c in valoare):
		return din_octeti(valoare.encode("latin-1"))
	text = curata(valoare)
	return text if e_text_valid(text) else u""


# ---------------------------------------------------------------- source guard (core events)

TEXT = "text"      # RadioText
PIESA = "piesa"    # RT+

_STARE = {"urmarit": False, TEXT: False, PIESA: False}
_EV = {}


def _asculta(ev):
	if ev == _EV.get("start") or ev == _EV.get("sfarsit"):
		_STARE[TEXT] = False
		_STARE[PIESA] = False
	elif ev == _EV.get("text"):
		_STARE[TEXT] = True
	elif ev == _EV.get("piesa"):
		_STARE[PIESA] = True


def urmareste(nav, iPlayableService=None):
	"""Starts the source guard on enigma2 navigation (once). `iPlayableService` is provided by PC tests."""
	if _STARE["urmarit"] or nav is None:
		return _STARE["urmarit"]
	lista = getattr(nav, "event", None)
	if not isinstance(lista, list):
		return False
	if iPlayableService is None:
		try:
			from enigma import iPlayableService
		except ImportError:
			return False
	_EV.update({"start": iPlayableService.evStart, "sfarsit": iPlayableService.evEnd,
		"text": iPlayableService.evUpdatedRadioText, "piesa": iPlayableService.evUpdatedRtpText})
	if _asculta not in lista:
		lista.insert(0, _asculta)
	# the already running service (guard started after evStart) has not yet seen any message: text comes at
	# the next decoder event (radio text repeats every few seconds).
	_STARE[TEXT] = False
	_STARE[PIESA] = False
	_STARE["urmarit"] = True
	return True


def venit(fel):
	"""True / False if decoder announced a `fel` message (TEXT or TRACK) for the running service; None when
	guard is not started (then only text check remains)."""
	if not _STARE["urmarit"]:
		return None
	return bool(_STARE.get(fel))


def opreste_paza():
	"""For tests: guard back to the beginning."""
	_STARE.update({"urmarit": False, TEXT: False, PIESA: False})
	_EV.clear()


def text_decodor(decodor, fel, iRdsDecoder=None):
	"""`fel` text (TEXT / TRACK) from service RDS decoder, with both guards; u"" when none."""
	if decodor is None or venit(fel) is False:
		return u""
	if iRdsDecoder is None:
		try:
			from enigma import iRdsDecoder
		except ImportError:
			return u""
	try:
		v = decodor.getText(iRdsDecoder.RadioText if fel == TEXT else iRdsDecoder.RtpText)
	except Exception:
		return u""
	return din_nucleu(v)
