# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAfisajLitere.py: what can be drawn on the front display (4 digits of 7 segments) and how: character table,
# text transcription into shapes, fitting on 4 positions, scroll frames, numbers with dots, level bar,
# segment surrounding the display and preview (SVG drawing and text).
#
# The driver receives characters, not segments: each byte written in /dev/dbox/oled0 lights up a fixed shape,
# chosen by the driver based on the byte value (drvFP_SetString, one word per byte). Only the shapes the driver
# has can appear on the display: 53, with empty space and the single dot (OCTET_PENTRU_FORMA). The table here
# (FORME_CARACTERE) says, for each character we show, the shape we want; the sent byte is the one that lights up
# exactly that shape. Thus, letters that the driver draws hard to read get the closest existing shape: K and X came
# out as C, M as three horizontal bars, V and W as digit 4. M and W also have a two-position shape (rn, uu),
# used when it fits.
#
# Mask of a position: bit 0 = a (top), 1 = b (top right), 2 = c (bottom right), 3 = d (bottom), 4 = e (bottom left),
# 5 = f (top left), 6 = g (middle), 7 = dot. Position 0 is the leftmost digit.
#
# Driver rules that writing respects (bytes returned by bytes() comply):
#   - byte 0 terminates the string, and unwritten positions receive the driver's default mask, not empty space: all positions
#     are always written, empty space as space (0x20);
#   - a ':' at positions 2-4 of the string causes nothing to be displayed, and a line feed (0x0A) at the end
#     is trimmed: neither is sent;
#   - the dot (mask 0x80) lights up only alone in a position and only on the first two positions: on the last two, bit 7 is set
#     by the key driver, after another sign. Ordinary texts do not use it (it would blink during scrolling).
#
# A letter has a single shape, however it is written (uppercase or lowercase): channel names mix sizes randomly, and at
# 3 m a constant shape is easier to read. Before the table, text is transcribed into Latin letters without signs:
# diacritics are removed, Cyrillic and Greek are transcribed, quotes and dots disappear, the rest becomes space.
#
# The file is ASCII only and imports nothing from enigma2: it is used by the display, screen, web page, and PC tests.

try:
	import unicodedata
except ImportError:     # receiver without the unicodedata module: diacritics become spaces
	unicodedata = None

LATIME = 4
GOL = 0x00
PUNCT = 0x80

_BITI = {"a": 0x01, "b": 0x02, "c": 0x04, "d": 0x08, "e": 0x10, "f": 0x20, "g": 0x40, ".": 0x80}


def masca(segmente):
	"""Mask from segment letters: mask("bc") = 0x06."""
	m = 0
	for s in segmente:
		m |= _BITI[s]
	return m


def segmenteDin(m):
	"""Letters of segments lit by mask m, in order a..g and dot."""
	return "".join(s for s in "abcdefg." if m & _BITI[s])


# ---------------------------------------------------------------- driver shapes

# Shapes lit by the driver and, for each, the sent byte (when multiple bytes light the same shape, only one,
# preferably a printable character). Only the shapes here can appear on the display.
OCTET_PENTRU_FORMA = {
	0x00: 0x20,   # empty space (space)
	0x01: 0x7E,   # a
	0x02: 0x27,   # b
	0x06: 0x31,   # b c
	0x08: 0x5F,   # d
	0x0F: 0x29,   # a b c d
	0x10: 0x69,   # e
	0x18: 0x1C,   # d e
	0x1C: 0x75,   # c d e
	0x1E: 0x4A,   # b c d e
	0x20: 0x60,   # f
	0x22: 0x22,   # b f
	0x27: 0x37,   # a b c f
	0x30: 0x49,   # e f
	0x38: 0x4C,   # d e f
	0x39: 0x43,   # a d e f
	0x3D: 0x47,   # a c d e f
	0x3E: 0x55,   # b c d e f
	0x3F: 0x30,   # a b c d e f
	0x40: 0x2D,   # g
	0x46: 0x2B,   # b c g
	0x48: 0x3D,   # d g
	0x49: 0x4D,   # a d g
	0x4F: 0x33,   # a b c d g
	0x50: 0x72,   # e g
	0x52: 0x2F,   # b e g
	0x53: 0x3F,   # a b e g
	0x54: 0x6E,   # c e g
	0x58: 0x63,   # d e g
	0x5B: 0x32,   # a b d e g
	0x5C: 0x6F,   # c d e g
	0x5E: 0x64,   # b c d e g
	0x5F: 0x61,   # a b c d e g
	0x63: 0xF8,   # a b f g (degree sign)
	0x64: 0x5C,   # c f g
	0x66: 0x34,   # b c f g
	0x67: 0x71,   # a b c f g
	0x6D: 0x35,   # a c d f g
	0x6E: 0x79,   # b c d f g
	0x6F: 0x39,   # a b c d f g
	0x70: 0x3E,   # e f g
	0x71: 0x46,   # a e f g
	0x73: 0x50,   # a b e f g
	0x74: 0x68,   # c e f g
	0x76: 0x48,   # b c e f g
	0x77: 0x41,   # a b c e f g
	0x78: 0x74,   # d e f g
	0x79: 0x45,   # a d e f g
	0x7B: 0x65,   # a b d e f g
	0x7C: 0x62,   # c d e f g
	0x7D: 0x36,   # a c d e f g
	0x7F: 0x38,   # all
	0x80: 0x2E,   # dot only
}

# ---------------------------------------------------------------- character table

# Character -> segments (a string per position; M and W have two positions). Keys are characters after transcription.
_LATE = {
	" ": "",
	"0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg",
	"5": "acdfg", "6": "acdefg", "7": "abcf", "8": "abcdefg", "9": "abcdfg",
	"A": "abcefg",
	"B": "cdefg",          # b
	"C": "adef",
	"D": "bcdeg",          # d
	"E": "adefg",
	"F": "aefg",
	"G": "acdef",
	"H": "bcefg",
	"I": "ef",             # left bar: the right one is digit 1
	"J": "bcde",
	"K": "cefg",           # like an h: bottom arm of k; driver drew it as C
	"L": "def",
	"M": ("eg", "ceg"),    # rn; the driver drew it as three bars
	"N": "ceg",            # n
	"O": "cdeg",           # lowercase o, so it does not resemble digit 0
	"P": "abefg",
	"Q": "abcfg",          # q
	"R": "eg",             # r
	"S": "acdfg",          # same as 5: no other shape exists
	"T": "defg",           # t
	"U": "cde",            # lowercase u: uppercase U is reserved for V
	"V": "bcdef",          # Uppercase U; the driver drew it as 4
	"W": ("cde", "cde"),   # uu; the driver drew it as 4
	"X": "bcefg",          # like H: no shape has diagonals
	"Y": "bcdfg",          # y
	"Z": "abdeg",          # same as 2
	"-": "g",
	"_": "d",
	"=": "dg",
	"?": "abeg",
	"/": "beg",
	"\\": "cfg",
	"(": "adef",
	")": "abcd",
	"[": "adef",
	"]": "abcd",
	"<": "bcg",
	">": "efg",
	"+": "bcg",
	"%": ("abfg", "cdeg"),  # degree sign and lowercase o, on two positions
	u"\u00b0": "abfg",      # degree sign
}

# Single-position shape, for text that otherwise does not fit (fit()).
_INGUSTE = {
	"M": "ceg",
	"W": "cde",
	"%": "beg",
}


def _forme(tabel):
	rez = {}
	for c, s in tabel.items():
		if isinstance(s, tuple):
			rez[c] = tuple(masca(x) for x in s)
		else:
			rez[c] = (masca(s),)
	return rez


FORME_CARACTERE = _forme(_LATE)
FORME_INGUSTE = _forme(_INGUSTE)

# ---------------------------------------------------------------- transcription

# Characters that do not decompose into base letter plus signs (NFKD): their transcription.
_SPECIALE = {
	u"\u00df": "SS", u"\u00e6": "AE", u"\u00f8": "O", u"\u0153": "OE", u"\u0111": "D", u"\u0142": "L",
	u"\u00fe": "TH", u"\u00f0": "D", u"\u0131": "I", u"\u0127": "H", u"\u0138": "K", u"\u014b": "N",
	u"\u2044": "/", u"\u2013": "-", u"\u2014": "-", u"\u2212": "-", u"\u00b0": u"\u00b0", u"\u00ba": u"\u00b0",
	u"\u00a0": " ",
}

# Signs that disappear (quotes, apostrophe, dot, exclamation mark, middle dot U+00B7 from Catalan "l.l", which
# NFKD also removes from U+0140) and those that become space.
_DISPAR = set(u"\"'`.!\u201c\u201d\u201e\u201f\u2018\u2019\u201a\u00ab\u00bb\u2039\u203a\u00b7")
_SPATIU = set(u",;:|*#&@$^~\t\r\n")

# Cyrillic: U+0430 .. U+044F (a .. ya), after lowercase.
_CHIRILICA = (
	"A", "B", "V", "G", "D", "E", "ZH", "Z", "I", "I", "K", "L", "M", "N", "O", "P",
	"R", "S", "T", "U", "F", "H", "TS", "CH", "SH", "SCH", "", "Y", "", "E", "YU", "YA",
)
_CHIRILICA_ALTE = {
	u"\u0451": "E", u"\u0452": "DJ", u"\u0453": "G", u"\u0454": "IE", u"\u0455": "DZ", u"\u0456": "I",
	u"\u0457": "I", u"\u0458": "J", u"\u0459": "LJ", u"\u045a": "NJ", u"\u045b": "C", u"\u045c": "K",
	u"\u045e": "U", u"\u045f": "DZ", u"\u0491": "G",
}
# Greek: U+03B1 .. U+03C9 (alpha .. omega), after lowercase.
_GREACA = (
	"A", "V", "G", "D", "E", "Z", "I", "TH", "I", "K", "L", "M", "N", "X", "O", "P",
	"R", "S", "S", "T", "Y", "F", "CH", "PS", "O",
)


def _litera(ch):
	"""A character (after NFKD, without signs) -> its string in the table characters."""
	if ch in _DISPAR:
		return ""
	if ch in _SPATIU:
		return " "
	if ch in _SPECIALE:
		return _SPECIALE[ch]
	mare = ch.upper()
	if mare in FORME_CARACTERE:
		return mare
	mic = ch.lower()
	cod = ord(mic)
	if 0x430 <= cod <= 0x44F:
		return _CHIRILICA[cod - 0x430]
	if mic in _CHIRILICA_ALTE:
		return _CHIRILICA_ALTE[mic]
	if 0x3B1 <= cod <= 0x3C9:
		return _GREACA[cod - 0x3B1]
	if mic in _SPECIALE:
		return _SPECIALE[mic]
	return " "


def _text(text):
	if text is None:
		return u""
	if isinstance(text, bytes):
		return text.decode("utf-8", "replace")
	return text


def transcrie(text):
	"""Text in table characters: uppercase Latin letters without signs, digits, and drawable signs; repeated spaces are
	collapsed, and those at the ends are trimmed."""
	text = _text(text)
	if unicodedata is not None:
		text = unicodedata.normalize("NFKD", text)
		text = u"".join(c for c in text if not unicodedata.combining(c))
	rez = u"".join(_litera(c) for c in text)
	return u" ".join(rez.split())


# ---------------------------------------------------------------- text shapes

def forme(text, ingust=False):
	"""Position masks for a text: M, W, and % on two positions, unless narrow=True."""
	rez = []
	for c in transcrie(text):
		f = (FORME_INGUSTE.get(c) if ingust else None) or FORME_CARACTERE.get(c, (GOL,))
		rez.extend(f)
	return rez


def latimeText(text):
	"""How many positions the text takes on the display (with wide shapes)."""
	return len(forme(text))


def potrivit(text, latime=LATIME, dreapta=False):
	"""Exactly `latime` masks for a static text: wide shapes if they fit, otherwise narrow ones; whatever still doesn't fit is truncated
	on the right. right=True aligns to the right (numbers)."""
	f = forme(text)
	if len(f) > latime:
		f = forme(text, ingust=True)
	f = f[:latime]
	gol = [GOL] * (latime - len(f))
	return gol + f if dreapta else f + gol


def cadre(text, latime=LATIME, pana_iese=False):
	"""Scrolling frames, each of `latime` masks; one step = one position. Text that fits yields a single frame (the one from
	potrivit()). Without pana_iese, scrolling stops at the last positions of the text; with pana_iese, the text passes completely,
	until the display is empty, to restart from the beginning."""
	f = forme(text)
	if len(f) <= latime:
		return [potrivit(text, latime)]
	if pana_iese:
		f = f + [GOL] * latime
	return [f[i:i + latime] for i in range(0, len(f) - latime + 1)]


def octeti(masti):
	"""Bytes to write to the device for the given masks; a mask the driver does not have becomes space. Never
	0x00, 0x0A, or ':'."""
	return bytes(bytearray(OCTET_PENTRU_FORMA.get(m, 0x20) for m in masti))


def octetiText(text, latime=LATIME, dreapta=False):
	"""Bytes of a static text, exactly `latime` (potrivit())."""
	return octeti(potrivit(text, latime, dreapta))


# ---------------------------------------------------------------- forme speciale

POZITII_CU_PUNCT = 2        # the dot lights up only on the first two positions
_TREPTE_BARA = (GOL, 0x08, 0x48, 0x49)     # nothing, one bottom bar, two bars, three bars


def potrivitCuPunct(text, latime=LATIME):
	"""A number with a decimal point (0.45, 5.1, .75): the point takes one of its positions, with only the point lit, left-aligned.
	None when the point would fall beyond the first POZITII_CU_PUNCT positions or when the text doesn't fit: then another shape is
	chosen (without the point, the number would be read incorrectly)."""
	rez = []
	for i, parte in enumerate(_text(text).split(".")):
		if i > 0:
			if len(rez) >= POZITII_CU_PUNCT:
				return None
			rez.append(PUNCT)
		rez.extend(forme(parte))
	if len(rez) > latime:
		return None
	return rez + [GOL] * (latime - len(rez))


def bara(fractie, latime=LATIME):
	"""A level between 0 and 1 as a bar from left to right: each position has three steps (one bottom bar, two,
	three), so 3 * width steps. Any value above 0 lights at least the first step."""
	try:
		f = float(fractie)
	except (TypeError, ValueError):
		f = 0.0
	if f != f:      # NaN
		f = 0.0
	f = min(1.0, max(0.0, f))
	trepte = int(round(f * 3 * latime))
	if f > 0 and trepte == 0:
		trepte = 1
	return [_TREPTE_BARA[min(3, max(0, trepte - 3 * i))] for i in range(latime)]


def inel(latime=LATIME):
	"""Frames of a segment surrounding the display (waiting, searching): top from left to right, right edge,
	bottom from right to left, left edge. The driver does not have segment c alone, so the edges are whole (b
	with c on the right, e with f on the left)."""
	rez = []

	def cadru(i, m):
		c = [GOL] * latime
		c[i] = m
		return c
	for i in range(latime):
		rez.append(cadru(i, 0x01))
	rez.append(cadru(latime - 1, 0x06))
	for i in range(latime - 1, -1, -1):
		rez.append(cadru(i, 0x08))
	rez.append(cadru(0, 0x30))
	return rez


# ---------------------------------------------------------------- preview

def desenText(masti):
	"""Three lines of text, as on the display (log, tests, documentation). Each position has 3 columns and one column
	for the dot."""
	r0, r1, r2 = [], [], []
	for m in masti:
		r0.append(" " + ("_" if m & 0x01 else " ") + "  ")
		r1.append(("|" if m & 0x20 else " ") + ("_" if m & 0x40 else " ") + ("|" if m & 0x02 else " ") + " ")
		r2.append(("|" if m & 0x10 else " ") + ("_" if m & 0x08 else " ") + ("|" if m & 0x04 else " ")
			+ ("." if m & 0x80 else " "))
	return "\n".join("".join(r).rstrip() for r in (r0, r1, r2))


# geometry of a position in the SVG drawing: 56 x 100 cell, 10-unit segments, 74-unit step between positions
_GROS = 10.0
_LAT = 56.0
_INALT = 100.0
_PAS = 74.0


def _orizontal(x0, x1, y):
	t = _GROS / 2.0
	return ((x0, y), (x0 + t, y - t), (x1 - t, y - t), (x1, y), (x1 - t, y + t), (x0 + t, y + t))


def _vertical(x, y0, y1):
	t = _GROS / 2.0
	return ((x, y0), (x + t, y0 + t), (x + t, y1 - t), (x, y1), (x - t, y1 - t), (x - t, y0 + t))


def _segmenteGeometrie():
	s = _GROS / 2.0
	st, dr = s, _LAT - s
	sus, mij, jos = s, _INALT / 2.0, _INALT - s
	g = 1.5     # gap between segments
	return (
		(0x01, _orizontal(st + g, dr - g, sus)),
		(0x02, _vertical(dr, sus + g, mij - g)),
		(0x04, _vertical(dr, mij + g, jos - g)),
		(0x08, _orizontal(st + g, dr - g, jos)),
		(0x10, _vertical(st, mij + g, jos - g)),
		(0x20, _vertical(st, sus + g, mij - g)),
		(0x40, _orizontal(st + g, dr - g, mij)),
	)


_GEOMETRIE = _segmenteGeometrie()


def svg(masti, inaltime=48, aprins="#ff3b30", stins="#3a1c1c", fundal="#0b0b0b", titlu=None):
	"""Drawing of positions as SVG, with lit segments and, dimmer, the unlit ones (web page, selection screen).
	`inaltime` in pixels; width follows the proportion. `titlu` (optional) is the text for screen readers."""
	n = max(1, len(masti))
	margine = 12.0
	lat = margine * 2 + _PAS * (n - 1) + _LAT + 12.0
	inalt = margine * 2 + _INALT
	px = int(round(inaltime * lat / inalt))
	parti = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img"%s>'
		% (lat, inalt, px, inaltime, ' aria-label="%s"' % _atribut(titlu) if titlu else "")]
	parti.append('<rect width="100%%" height="100%%" rx="8" fill="%s"/>' % fundal)
	for i, m in enumerate(masti):
		x0 = margine + i * _PAS
		y0 = margine
		for bit, puncte in _GEOMETRIE:
			culoare = aprins if m & bit else stins
			p = " ".join("%.1f,%.1f" % (x0 + x, y0 + y) for x, y in puncte)
			parti.append('<polygon points="%s" fill="%s"/>' % (p, culoare))
		parti.append('<circle cx="%.1f" cy="%.1f" r="5" fill="%s"/>'
			% (x0 + _LAT + 7.0, y0 + _INALT - 5.0, aprins if m & PUNCT else stins))
	parti.append("</svg>")
	return "".join(parti)


def _atribut(text):
	return (_text(text).replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;"))
