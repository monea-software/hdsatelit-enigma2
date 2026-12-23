# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTeletext.py: teletext of the running channel, common for the screen on the TEXT key (Screens/HdsTeletext.py) and
# for the /teletext web page (Plugins/Extensions/HdsWebControl/teletext_web.py).
#
# Pages are collected by the kernel (lib/dvb/hdsteletext.cpp, eHdsTeletext class): all pages and subpages of the
# primary service, while it runs, in a limited memory. Here: typed number (three digits), neighboring pages, targets
# of colored keys (FastText, otherwise TOP, otherwise -1 / +1 / +100 / home page), subpages and page as data (25 x
# 40 cells) for web.
#
# The file does not require enigma2 at load: tests on PC give their kernel (kernel=...).
import struct

COLOANE, RANDURI = 40, 25
PAGINA_MIN, PAGINA_MAX = 100, 899
PAGINA_IMPLICITA = 100

# cell attributes (same as in lib/dvb/hdsteletext.h)
A_DUBLA_INALTIME = 1
A_DUBLA_LATIME = 2
A_SEPARAT = 4
A_ASCUNS = 8
A_INTERMITENT = 16
A_CUTIE = 32
A_JUMATATE_JOS = 64
A_JUMATATE_DREAPTA = 128

# teletext palette: black, red, green, yellow, blue, magenta, cyan, white
CULORI = ("#000000", "#ff0000", "#00ff00", "#ffff00", "#0000ff", "#ff00ff", "#00ffff", "#ffffff")

# types from the TOP table (page 1F0): 1 subtitle, 2-5 block pages, 6-7 group pages, 8 and above ordinary pages
TOP_SUBTITRARE = 1
TOP_BLOC = (2, 3, 4, 5)
TOP_GRUPA = (6, 7)

_CELULA = struct.Struct("<IBBBB")

# page currently shown by the TV screen (None = screen is closed): web page starts from it
PE_TELEVIZOR = {"numar": None, "subcod": -1}


def nucleu():
	"""eHdsTeletext from enigma2, or None (core without teletext or on PC)."""
	try:
		from enigma import eHdsTeletext
	except ImportError:
		return None
	try:
		return eHdsTeletext.getInstance()
	except Exception:
		return None


def _n(nucleu_dat):
	return nucleu_dat if nucleu_dat is not None else nucleu()


def disponibil(nucleu_dat=None):
	return _n(nucleu_dat) is not None


def normalizeaza(numar):
	"""Number of a page, 100..899, or None."""
	try:
		n = int(numar)
	except (TypeError, ValueError):
		return None
	return n if PAGINA_MIN <= n <= PAGINA_MAX else None


def pagina_televizor():
	"""(number, subcode) currently shown on TV, or (None, -1) with screen closed."""
	return PE_TELEVIZOR["numar"], PE_TELEVIZOR["subcod"]


def stare(nucleu_dat=None):
	"""What the kernel knows now: {pid, are_teletext, pages, subpages, bytes, version, good, bad, name, initial}."""
	n = _n(nucleu_dat)
	if n is None:
		return {"pid": -1, "are_teletext": False, "pagini": 0, "subpagini": 0, "octeti": 0, "versiune": 0,
			"bune": 0, "rele": 0, "nume": "", "initiala": PAGINA_IMPLICITA, "nucleu": False}
	pid, pagini, subpagini, octeti, versiune, bune, rele = n.stare()
	initiala = normalizeaza(n.paginaInitiala()) or PAGINA_IMPLICITA
	nume = n.numeServiciu() or ""
	return {"pid": pid, "are_teletext": pid > 0, "pagini": pagini, "subpagini": subpagini, "octeti": octeti,
		"versiune": versiune, "bune": bune, "rele": rele, "nume": nume, "initiala": initiala, "nucleu": True}


def are_teletext(nucleu_dat=None):
	n = _n(nucleu_dat)
	return n is not None and n.pid() > 0


def pagini_existente(nucleu_dat=None):
	n = _n(nucleu_dat)
	return list(n.pagini()) if n is not None else []


def subpagini(numar, nucleu_dat=None):
	n = _n(nucleu_dat)
	if n is None or normalizeaza(numar) is None:
		return []
	return list(n.subpagini(int(numar)))


def subcod_text(subcod, toate):
	"""Subpage position for the user: "2/5"; empty when the page has only one."""
	if len(toate) < 2 or subcod not in toate:
		return ""
	return "%d/%d" % (toate.index(subcod) + 1, len(toate))


def vecina(numar, pas, existente=None):
	"""Next page (step > 0) or previous (step < 0) from those in memory, with wrap-around from 899 to 100;
	without known pages, number +/- 1."""
	numar = normalizeaza(numar) or PAGINA_IMPLICITA
	existente = sorted(p for p in (existente or ()) if normalizeaza(p) is not None)
	if existente:
		if pas > 0:
			mai_mari = [p for p in existente if p > numar]
			return mai_mari[0] if mai_mari else existente[0]
		mai_mici = [p for p in existente if p < numar]
		return mai_mici[-1] if mai_mici else existente[-1]
	n = numar + (1 if pas > 0 else -1)
	if n > PAGINA_MAX:
		n = PAGINA_MIN
	if n < PAGINA_MIN:
		n = PAGINA_MAX
	return n


def _plus_suta(numar, pas):
	n = numar + pas
	while n > PAGINA_MAX:
		n -= 800
	while n < PAGINA_MIN:
		n += 800
	return n


def _top_urmatoarea(top, numar, tipuri):
	"""The next page after `numar` (wrapping to the beginning) whose TOP type is in `tipuri`."""
	for k in range(1, 801):
		p = PAGINA_MIN + (numar - PAGINA_MIN + k) % 800
		t = top[p - PAGINA_MIN]
		if t in tipuri:
			return p
	return 0


def taste_colorate(numar, subcod=-1, nucleu_dat=None, initiala=PAGINA_IMPLICITA):
	"""Targets of red, green, yellow, blue keys: {"type": fasttext|top|simple, "targets": [4 numbers, 0
	= nothing]}. FastText: page links (X/27/0). TOP: previous and next page transmitted, next group and
	block page. Otherwise: -1, +1, +100 and home page."""
	numar = normalizeaza(numar) or PAGINA_IMPLICITA
	n = _n(nucleu_dat)
	if n is not None:
		leg = n.legaturi(numar, subcod)
		if leg and any(leg[:4]):
			return {"fel": "fasttext", "tinte": [int(x) for x in leg[:4]]}
		top = n.top()
		if top:
			top = bytearray(top)
			transmise = tuple(range(2, 16))
			return {"fel": "top", "tinte": [
				_top_urmatoarea_inapoi(top, numar, transmise),
				_top_urmatoarea(top, numar, transmise),
				_top_urmatoarea(top, numar, TOP_GRUPA),
				_top_urmatoarea(top, numar, TOP_BLOC)]}
	return {"fel": "simplu", "tinte": [vecina(numar, -1, ()), vecina(numar, 1, ()), _plus_suta(numar, 100),
		normalizeaza(initiala) or PAGINA_IMPLICITA]}


def _top_urmatoarea_inapoi(top, numar, tipuri):
	for k in range(1, 801):
		p = PAGINA_MIN + (numar - PAGINA_MIN - k) % 800
		if top[p - PAGINA_MIN] in tipuri:
			return p
	return 0


def decodeaza(octeti):
	"""Cells from the core (1000 x 8 bytes) -> 25 rows of 40 (code, mosaic, color, background, attributes)."""
	celule = [_CELULA.unpack_from(octeti, k * 8) for k in range(len(octeti) // 8)]
	return [celule[r * COLOANE:(r + 1) * COLOANE] for r in range(RANDURI)]


def pagina(numar, subcod=-1, stare_text="", cu_antet=True, nucleu_dat=None):
	"""Rendered page: {"number", "subcode", "version", "found", "rows"} or None (no kernel, wrong number, or
	missing page without cu_antet). Rows as in decode."""
	n = _n(nucleu_dat)
	numar = normalizeaza(numar)
	if n is None or numar is None:
		return None
	r = n.pagina(numar, int(subcod), (stare_text or "")[:8], 1 if cu_antet else 0)
	if r is None:
		return None
	pg, sc, versiune, octeti = r
	return {"numar": pg, "subcod": sc, "versiune": versiune, "gasita": sc >= 0, "randuri": decodeaza(octeti)}


def litera(cod, mozaic):
	"""Text of a cell for copying: letter, or a block for mosaic."""
	if mozaic & 0x3F:
		return "█" if (mozaic & 0x3F) == 0x3F else "▒"
	try:
		return chr(cod) if cod >= 0x20 else " "
	except (ValueError, OverflowError):
		return " "


def text_randuri(randuri, arata_ascuns=False):
	"""The 25 rows as text (without colors): mosaic as blocks, what is hidden as space."""
	iesire = []
	for rand in randuri:
		s = []
		for cod, mozaic, fata, fundal, atribute in rand:
			if atribute & (A_JUMATATE_JOS | A_JUMATATE_DREAPTA) or (atribute & A_ASCUNS and not arata_ascuns):
				s.append(" ")
			else:
				s.append(litera(cod, mozaic))
		iesire.append("".join(s))
	return iesire


def text_stare(numar, tastate=""):
	"""Columns 0-7 of the header: typed digits ("P1--"), otherwise page number ("P100")."""
	if tastate:
		return ("P" + tastate + "-" * (3 - len(tastate)))[:8]
	return "P%d" % numar if normalizeaza(numar) else "P---"


class Tastare(object):
	"""Page number of three digits: first 1-8, then any. EXIT or a navigation key clear what was typed."""

	def __init__(self):
		self.cifre = ""

	def apasa(self, cifra):
		"""-> page number when three digits are collected, otherwise None. A leading 0 or 9 does not start a number."""
		c = str(cifra)
		if len(c) != 1 or not c.isdigit():
			return None
		if not self.cifre and c in ("0", "9"):
			return None
		self.cifre += c
		if len(self.cifre) < 3:
			return None
		numar = int(self.cifre)
		self.cifre = ""
		return numar

	def sterge(self):
		self.cifre = ""

	@property
	def in_curs(self):
		return bool(self.cifre)
