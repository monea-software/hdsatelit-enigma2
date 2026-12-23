# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTraducereTeletext - translation of the teletext page shown on TV (Screens/HdsTeletext.py), via
# Components/HdsTraducereTexte.py ("teletext" instance, "Translate teletext" setting, off by default).
# The file does not request enigma2 on load: PC probes provide the page cells and their translator.
#
# TRANSLATION: 1-24 lines of the page (header, page number, name, and clock excluded), only cells with letters:
# no mosaic, no hidden content (visible only with INFO), no halves of double letters. A line is split into
# chunks: letters with at most one space between them, same color, same background, and same size; two spaces,
# a different color, mosaic, or a hidden cell break the chunks. The following remain in place, untranslated:
# page number (100-899) at the start or end of a chunk, time at the start ("20:15"), dots or dashes leading to the
# page number, lines of dots or dashes, and chunks without letters (scores, numbers). Subsequent lines continuing
# the same text (same starting column, same color and size, and the first word would not have fit on the previous
# line) are joined into a paragraph, which is translated as a whole; hyphenation at the end of the line ("Bundes-"
# + "regierung") is restored.
#
# LAYOUT ("page" mode): each translated paragraph is broken into words at their positions (text cells and empty spaces after
# them, on their lines; for a table of contents line, dots leading to the page number are restored after the text: one
# space, then dots up to the number); what does not fit continues on the empty lines below (same columns, same background,
# nothing written there), with the text color; what still does not fit is cut at a word, with "...". The core places letters
# over cells (eHdsTeletextWidget.setTraducere), with their background and attributes, only if the displayed page has the
# fingerprint of the body for which the layout was made (fingerprint: zlib.crc32 of the cells of lines 1-24,
# as eHdsTeletextWidget.amprentaCorp), so a page changed in the carousel does not receive the translation
# of another. PANEL ("panel" mode): original page and the entire translation in readable lines (chunks of each line in
# order, each paragraph only once, at its first line).
#
# MEMORY: paragraphs in the translator's memory (service, language, text fingerprint; in RAM and on external media),
# so an identical text is not requested twice, nor on another page; page laid out in RAM by (channel, page, subpage, body
# fingerprint, language), so an identical page is not laid out again (at most MAX_PAGINI).
#
# API: fingerprint(bytes), split(lines) -> (units, parts), layout(units, translations, lines, parts) -> (letters,
#   colors), textPanou(parts, units, translations), translation() = TraducereTeletext common to all screens
#   (laid-out pages remain even after closing teletext), .page(ref, number, subcode, bytes, who, force=False) -> Result

from __future__ import absolute_import

import re
import zlib
from collections import OrderedDict

from Components import HdsTeletext as TT

COLOANE, RANDURI = TT.COLOANE, TT.RANDURI
CORP = (RANDURI - 1) * COLOANE      # cells of rows 1-24, in the strings given to the kernel
RAMANE = u"\x01"                     # for letters: cell remains as is
FARA_CULOARE = u"-"                  # for colors: cell color
PUNCTE = u"…"                   # at the end of a truncated text
RAND_FASTTEXT = 24                   # colored links row: its chunks are not joined with others
MAX_PAGINI = 64
MARIME = TT.A_DUBLA_INALTIME | TT.A_DUBLA_LATIME

FEL_OPRIT, FEL_LUCRU, FEL_TRADUS, FEL_DEJA, FEL_GOL = "oprit", "lucru", "tradus", "deja", "gol"

_LITERA = re.compile(u"[^\\W\\d_]", re.U)
_LINIE = re.compile(u"[.\\-_=*~]{4,}")                       # a line of dots or dashes
_SPRE_PAGINA = re.compile(u"(?:^|(?<=\\s))[.\\-_=*~]+\\s*$")     # dots before the page number
_PAGINA_SFARSIT = re.compile(u"(?:^|(?<=[\\s.:>]))[<>]?[1-8][0-9]{2}[<>+]?$")
_PAGINA_INCEPUT = re.compile(u"^[<>]?[1-8][0-9]{2}[<>]?(?=\\s)")
_ORA_INCEPUT = re.compile(u"^[0-2]?[0-9][:.][0-5][0-9](?=\\s|$)")
_UMPLERE = re.compile(u"^([.\\-_=*~])\\1*$")


def amprenta(octeti):
	"""body fingerprint (rows 1-24) from the 8000 bytes of the page, as eHdsTeletextWidget.amprentaCorp()"""
	return zlib.crc32(bytes(octeti[COLOANE * 8:RANDURI * COLOANE * 8])) & 0x7FFFFFFF


def areLitere(text):
	return len(_LITERA.findall(text or u"")) >= 2


# ------------------------------------------------------------------ page splitting


class Parte(object):
	"""a chunk of a row: fixed (remains in place) or a line of a unit to be translated"""
	__slots__ = ("rand", "coloane", "text", "fix", "cheie", "unitate", "prima", "umplere", "spre")

	def __init__(self, rand, coloane, text, fix, cheie):
		self.rand, self.coloane, self.text, self.fix, self.cheie = rand, coloane, text, fix, cheie
		self.unitate = None       # unit index (parts to be translated)
		self.prima = False        # first line of the unit
		self.umplere = None       # for dots leading to the page number: their sign
		self.spre = None          # for text followed by dots leading to the page number: the dots part


class Unitate(object):
	"""text to be translated: a chunk or a paragraph spanning multiple rows; fill[i]: sign of dots reconstructed after the
	text of line i (None = spaces)"""
	__slots__ = ("linii", "text", "fata", "fundal", "marime", "parti", "umplere")

	def __init__(self, parte, coloane_libere, umplere=None):
		self.linii = [(parte.rand, list(parte.coloane) + list(coloane_libere))]
		self.umplere = [umplere]
		self.text = parte.text
		self.fata, self.fundal, self.marime = parte.cheie
		self.parti = [parte]

	def adauga(self, parte, coloane_libere, umplere=None):
		self.linii.append((parte.rand, list(parte.coloane) + list(coloane_libere)))
		self.umplere.append(umplere)
		self.parti.append(parte)
		vechi = self.text
		if len(vechi) > 1 and vechi.endswith(u"-") and vechi[-2].isalpha() and parte.text[:1].islower():
			self.text = vechi[:-1] + parte.text          # syllable hyphenation is recalculated
		else:
			self.text = vechi + u" " + parte.text


def _sloturi(rand):
	"""row cells as slots (column, letter, face, background, size), None = a cell that separates (mosaic,
	hidden, bottom half of a double letter); right halves of double letters are missing (they belong to the left
	letter)"""
	rez = []
	for c, (cod, mozaic, fata, fundal, atribute) in enumerate(rand):
		if atribute & TT.A_JUMATATE_DREAPTA:
			continue
		if mozaic or atribute & (TT.A_ASCUNS | TT.A_JUMATATE_JOS) or cod < 0x20:
			rez.append(None)
			continue
		try:
			litera = chr(cod)
		except (ValueError, OverflowError):
			rez.append(None)
			continue
		rez.append((c, litera, fata, fundal, atribute & MARIME))
	return rez


def _cheie(slot):
	return slot[2], slot[3], slot[4]


def _segmente(sloturi):
	"""slot indices of each chunk: letters with at most one space between them, same key (color, background,
	size)"""
	rez = []
	cur = None
	spatii = []
	for i, s in enumerate(sloturi):
		if s is None:
			if cur:
				rez.append(cur)
			cur, spatii = None, []
			continue
		if s[1] == u" ":
			if cur is not None:
				spatii.append(i)
			continue
		if cur is not None and len(spatii) <= 1 and _cheie(sloturi[cur[0]]) == _cheie(s):
			cur.extend(spatii)
			cur.append(i)
		else:
			if cur:
				rez.append(cur)
			cur = [i]
		spatii = []
	if cur:
		rez.append(cur)
	return rez


def _bucatiFixe(text):
	"""intervals [a, b) of a chunk's text that remain in place: lines of dots or dashes, page number
	at the start or end (and dots before it), time at the start"""
	rez = [(m.start(), m.end()) for m in _LINIE.finditer(text)]
	for tipar in (_PAGINA_INCEPUT, _ORA_INCEPUT):
		m = tipar.search(text)
		if m:
			rez.append((m.start(), m.end()))
	m = _PAGINA_SFARSIT.search(text)
	if m:
		rez.append((m.start(), m.end()))
		p = _SPRE_PAGINA.search(text[:m.start()])
		if p:
			rez.append((p.start(), p.start() + len(p.group().rstrip())))
	rez.sort()
	unite = []
	for a, b in rez:
		if unite and a <= unite[-1][1]:
			unite[-1] = (unite[-1][0], max(b, unite[-1][1]))
		else:
			unite.append((a, b))
	return unite


def _partiRand(r, sloturi):
	"""parts of a row, in column order"""
	rez = []
	for seg in _segmente(sloturi):
		text = u"".join(sloturi[i][1] for i in seg)
		cheie = _cheie(sloturi[seg[0]])
		fixe = _bucatiFixe(text)
		bucati = []
		poz = 0
		for a, b in fixe:
			if a > poz:
				bucati.append((poz, a, False))
			bucati.append((a, b, True))
			poz = b
		if poz < len(text):
			bucati.append((poz, len(text), False))
		for a, b, fix in bucati:
			# without trailing spaces
			while a < b and text[a] == u" ":
				a += 1
			while b > a and text[b - 1] == u" ":
				b -= 1
			if a >= b:
				continue
			bucata = text[a:b]
			fix = fix or not areLitere(bucata)
			rez.append(Parte(r, [sloturi[i][0] for i in seg[a:b]], bucata, fix, cheie))
	# dots leading to the page number: text before them can take their place (they are reconstructed after it)
	for k in range(1, len(rez) - 1):
		p, inainte, dupa = rez[k], rez[k - 1], rez[k + 1]
		if p.fix and _UMPLERE.match(p.text) and dupa.fix and not inainte.fix and \
				p.coloane[0] - inainte.coloane[-1] <= 2 and _PAGINA_SFARSIT.search(dupa.text):
			p.umplere = p.text[0]
			inainte.spre = p
	return rez


def _libere(sloturi, ultima_coloana, cheie, pana_la_capat=False):
	"""columns of empty spaces after a piece (same key), until the next letter or break; the last one is left empty
	when something follows on the row (pana_la_capat: all, just to be counted)"""
	rez = []
	motiv = "capat"
	inceput = None
	for k, s in enumerate(sloturi):
		if s is not None and s[0] == ultima_coloana:
			inceput = k + 1
			break
	if inceput is None:
		return rez
	for s in sloturi[inceput:]:
		if s is None or s[1] != u" " or _cheie(s) != cheie:
			motiv = "altceva"
			break
		rez.append(s[0])
	if motiv != "capat" and rez and not pana_la_capat:
		rez.pop()
	return rez


def _acoperite(randuri):
	"""rows under a row with double-height letters (covered by them)"""
	rez = set()
	for r in range(1, RANDURI - 1):
		if any(atr & TT.A_DUBLA_INALTIME for _c, _m, _f, _b, atr in randuri[r]):
			rez.add(r + 1)
	return rez


def imparte(randuri):
	"""page cells (TT.decode: 25 rows of 40) -> (units, parts): units to be translated in reading
	order and parts of each seen row {row: [Part]}"""
	acoperite = _acoperite(randuri)
	vazute = [r for r in range(1, RANDURI) if r not in acoperite]
	sloturi = dict((r, _sloturi(randuri[r])) for r in vazute)
	parti = dict((r, _partiRand(r, sloturi[r])) for r in vazute)
	unitati = []
	deschisa = None           # (unit, part of its last line, start column)
	for k, r in enumerate(vazute):
		pr = parti[r]
		urmator = vazute[k + 1] if k + 1 < len(vazute) else None
		continuare = None
		if deschisa is not None and pr and not pr[0].fix and r != RAND_FASTTEXT:
			u, ultima, col0 = deschisa
			p = pr[0]
			cuvant = p.text.split(u" ")[0]
			libere = len(_libere(sloturi[ultima.rand], ultima.coloane[-1], ultima.cheie, True))
			if p.cheie == ultima.cheie and p.coloane[0] == col0 and libere < len(cuvant) + 1:
				continuare = u
		deschisa = None
		for j, p in enumerate(pr):
			if p.fix:
				continue
			ultima_pe_rand = j == len(pr) - 1
			umplere = None
			if p.spre is not None:
				# up to the end of the dots leading to the page number (reconstructed after the text)
				libere = list(range(p.coloane[-1] + 1, p.spre.coloane[-1] + 1))
				umplere = p.spre.umplere
			else:
				libere = _libere(sloturi[r], p.coloane[-1], p.cheie)
			if j == 0 and continuare is not None:
				u = continuare
				u.adauga(p, libere, umplere)
				p.unitate = unitati.index(u)
			else:
				u = Unitate(p, libere, umplere)
				p.unitate = len(unitati)
				p.prima = True
				unitati.append(u)
			if ultima_pe_rand and r != RAND_FASTTEXT and urmator is not None and urmator == r + 1 + (1 if r + 1 in acoperite else 0):
				deschisa = (u, p, u.parti[0].coloane[0])
	return unitati, parti


# ------------------------------------------------------------------ translation layout


def _rupe(text, latimi):
	"""text words placed on rows of given widths -> (rows, remaining words); a word longer than the empty
	row is broken"""
	cuvinte = text.split()
	rez = []
	for w in latimi:
		linie = u""
		while cuvinte:
			c = cuvinte[0]
			if not linie:
				if len(c) <= w:
					linie = c
					cuvinte.pop(0)
				else:
					linie = c[:w]
					cuvinte[0] = c[w:]
					break
			elif len(linie) + 1 + len(c) <= w:
				linie += u" " + c
				cuvinte.pop(0)
			else:
				break
		rez.append(linie)
	return rez, cuvinte


def _taie(text, w):
	"""text with "..." at the end, in w signs (cut at a word when possible)"""
	if w <= 1:
		return PUNCTE[:w]
	if len(text) + 1 <= w:
		return text + PUNCTE
	t = text[:w - 1]
	k = t.rfind(u" ")
	if k >= w // 2:
		t = t[:k]
	return t.rstrip() + PUNCTE


def _ocupate(parti):
	rez = set()
	for pr in parti.values():
		for p in pr:
			for c in p.coloane:
				rez.add((p.rand, c))
	return rez


def _randuriGoale(u, randuri, ocupate, acoperite, latime):
	"""empty rows under the unit on which it can continue: same columns, its background, only spaces, nothing
	written there -> [(row, columns)]"""
	if u.marime:
		return []
	col0 = u.linii[0][1][0]
	if col0 + latime > COLOANE:
		latime = COLOANE - col0
	rez = []
	r = u.linii[-1][0] + 1
	while r < RAND_FASTTEXT:
		if r in acoperite:
			break
		bune = True
		for c in range(col0, col0 + latime):
			cod, mozaic, _fata, fundal, atribute = randuri[r][c]
			if cod != 0x20 or mozaic or fundal != u.fundal or atribute or (r, c) in ocupate:
				bune = False
				break
		if not bune:
			break
		rez.append((r, list(range(col0, col0 + latime))))
		r += 1
	return rez


def aseaza(unitati, traduceri, randuri, parti=None):
	"""translations laid out on page -> (letters, colors): how many BODY characters for eHdsTeletextWidget.setTraducere
	(REMAINS / FARA_CULOARE = untouched cell); None translation or equal to original leaves unit untouched"""
	litere = [RAMANE] * CORP
	culori = [FARA_CULOARE] * CORP
	ocupate = _ocupate(parti) if parti is not None else set()
	acoperite = _acoperite(randuri)
	for u, tr in zip(unitati, traduceri):
		if tr is None or tr == u.text:
			continue
		tr = u" ".join(tr.split())
		linii = list(u.linii)
		latimi = [len(c) for _r, c in linii]
		bucati, rest = _rupe(tr, latimi)
		extra = []
		if rest:
			extra = _randuriGoale(u, randuri, ocupate, acoperite, max(latimi))
			if extra:
				b2, rest = _rupe(u" ".join(rest), [len(c) for _r, c in extra])
				extra = [(e, b) for e, b in zip(extra, b2) if b]
				for (r, cols), _b in extra:
					for c in cols:
						ocupate.add((r, c))
		if rest:
			# what does not fit: last written row is cut at a word, with "..."
			if extra:
				(r, cols), b = extra[-1]
				extra[-1] = ((r, cols), _taie(b, len(cols)))
			else:
				k = max(i for i, b in enumerate(bucati) if b) if any(bucati) else len(bucati) - 1
				bucati[k] = _taie(bucati[k], latimi[k])
		for (r, cols), b, umplere in zip(linii, bucati, u.umplere):
			for k, c in enumerate(cols):
				if k < len(b):
					litere[(r - 1) * COLOANE + c] = b[k]
				else:
					litere[(r - 1) * COLOANE + c] = umplere if umplere and k > len(b) else u" "
		for (r, cols), b in extra:
			for k, c in enumerate(cols):
				i = (r - 1) * COLOANE + c
				litere[i] = b[k] if k < len(b) else u" "
				culori[i] = u"%d" % (u.fata & 7)
	return u"".join(litere), u"".join(culori)


def textPanou(parti, unitati, traduceri):
	"""panel rows: on each page row its chunks in order (fixed as they are, translated paragraph only
	once, at its first row); empty rows separate (only one between two chunks)"""
	rez = []
	for r in sorted(parti):
		bucati = []
		for p in parti[r]:
			if p.umplere:
				continue			# dots leading to the page number: only on the page
			if p.fix:
				bucati.append(p.text)
			elif p.prima:
				tr = traduceri[p.unitate] if p.unitate < len(traduceri) else None
				bucati.append(tr if tr else unitati[p.unitate].text)
		if bucati:
			rez.append(u"  ".join(bucati))
		elif rez and rez[-1]:
			rez.append(u"")
	while rez and not rez[-1]:
		rez.pop()
	return rez


# ------------------------------------------------------------------ page for screen


class Rezultat(object):
	"""what the screen shows for a page: type (FEL_*), fingerprint, letters and colors (FEL_TRADUS), panel rows"""
	__slots__ = ("fel", "amprenta", "litere", "culori", "panou", "texte")

	def __init__(self, fel, amprenta_=None, litere=None, culori=None, panou=None, texte=0):
		self.fel, self.amprenta, self.litere, self.culori = fel, amprenta_, litere, culori
		self.panou = panou or []
		self.texte = texte


def _X():
	from Components import HdsTraducereTexte
	return HdsTraducereTexte


def _limba():
	try:
		from Components import HdsTraducereSubtitrari
		return HdsTraducereSubtitrari.limbaTinta()
	except Exception:
		return u""


class TraducereTeletext(object):
	"""page translation for a teletext screen: laid-out page, remembered (at most MAX_PAGINI)"""

	def __init__(self, traducator=None, limba=None):
		self._pagini = OrderedDict()
		self._ultima = (None, None)       # (key, result) of the previous request
		self._traducator = traducator     # tests: (texts, who, requests) -> (list, status)
		self._limba = limba
		try:
			_X().ascultaSchimbarile(self._setariSchimbate)
		except Exception:
			pass

	def _setariSchimbate(self, element=None):
		self.uita()

	def uita(self):
		"""settings have changed (service, language): pages are laid out again"""
		self._pagini.clear()
		self._ultima = (None, None)

	def _traduceri(self, texte, cine):
		if self._traducator is not None:
			return self._traducator(texte, cine, True)
		return _X().traduceri("teletext", texte, cine, True)

	def pornita(self):
		if self._traducator is not None:
			return True
		return _X().poartaDeschisa("teletext")

	def pagina(self, ref, numar, subcod, octeti, cine=None, forteaza=False):
		"""Page result (bytes from eHdsTeletext.page). The same page as the previous call, still in progress,
		is not requested again (force: a translation arrived); a laid-out page comes from memory."""
		if octeti is None or len(octeti) < RANDURI * COLOANE * 8:
			return Rezultat(FEL_GOL)
		amp = amprenta(octeti)
		if not self.pornita():
			return Rezultat(FEL_OPRIT, amp)
		limba = self._limba if self._limba is not None else _limba()
		cheie = (ref or u"", numar, subcod, amp, limba)
		gata = self._pagini.get(cheie)
		if gata is not None:
			self._pagini.move_to_end(cheie)
			self._ultima = (cheie, gata)
			return gata
		vechea, rez_vechi = self._ultima
		if vechea == cheie and rez_vechi is not None and not forteaza:
			return rez_vechi
		randuri = TT.decodeaza(octeti)
		unitati, parti = imparte(randuri)
		texte = [u.text for u in unitati]
		if not texte:
			rez = Rezultat(FEL_GOL, amp)
			self._tine(cheie, rez)
			return rez
		lista, stare = self._traduceri(texte, cine)
		if stare == "lucru":
			rez = Rezultat(FEL_LUCRU, amp, texte=len(texte))
			self._ultima = (cheie, rez)
			return rez
		if stare == "oprit":
			rez = Rezultat(FEL_OPRIT, amp, texte=len(texte))
			self._ultima = (cheie, rez)
			return rez
		if stare != "tradus":
			rez = Rezultat(FEL_DEJA, amp, texte=len(texte))
			self._tine(cheie, rez)
			return rez
		litere, culori = aseaza(unitati, lista, randuri, parti)
		rez = Rezultat(FEL_TRADUS, amp, litere, culori, textPanou(parti, unitati, lista), len(texte))
		self._tine(cheie, rez)
		return rez

	def _tine(self, cheie, rez):
		self._pagini[cheie] = rez
		self._ultima = (cheie, rez)
		while len(self._pagini) > MAX_PAGINI:
			self._pagini.popitem(last=False)


_TRADUCERE = [None]


def traducere():
	"""TraducereTeletext common to teletext screens"""
	if _TRADUCERE[0] is None:
		_TRADUCERE[0] = TraducereTeletext()
	return _TRADUCERE[0]
