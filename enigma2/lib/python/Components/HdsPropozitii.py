# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""PRP2112A (Eduard 21.12.2026 10:15-10:17): whole sentences out of a text that comes in pieces.

Two sources give pieces: a live station subtitle, whose page grows letter by letter ("THIS IS BLOO", "THIS IS BLOOMBER",
"THIS IS BLOOMBERG.") and then goes on with the next row, and the speech recognition, whose windows cut sentences
anywhere. Translated piece by piece they gave words without a link between them, 3-5 requests and spoken cues a second.
Here the pieces become one running text and leave it as sentences: at a sentence end, at a real pause, or cut at a
comma or conjunction when the sentence gets too long. No enigma2 here: tested on the PC with recorded pages."""
import re

MAX_CARACTERE = 160		# a sentence without an end is cut at most here
MAX_SECUNDE = 12.0		# or when its first word is this old
MIN_BUCATA = 40			# a cut leaves at least this many letters before it
SCURTA = 26			# a shorter sentence ("Right.") waits UNIRE_S for the next one and leaves together with it
UNIRE_S = 1.2
MAX_UNITE = 90
CAPAT_S = 0.5			# the last word may still grow: with a sentence end it counts after this long without a change
STABIL_S = 2.0			# and without one after this long
PAUZA_LIVE_S = 4.0		# live captions come in bursts (gaps of 1.5-2.7 s inside a sentence, Bloomberg 21.12.2026)
PAGINI_VII = 3			# growing pages in a row that make a subtitle "live"
PAGINI_GATA = 4			# whole pages in a row, without growth, that make it a prepared one again

_CAPAT = re.compile(r"(?:[.?!\u2026]+|\u3002|\uff1f|\uff01)[\"'\u201d\u2019\u00bb)\]]*$")
_INITIALE = re.compile(r"^(?:[^\W\d_]\.)+[^\W\d_]?$", re.UNICODE)
_ABREVIERI = frozenset("mr mrs ms dr st vs jr sr prof gen sen rep gov lt col sgt capt inc ltd co corp dept approx etc no "
	"fig vol e.g i.e a.m p.m ph.d nr str art dl dna bd bdul sf dvs bzw usw ca z.b d.h hr fr mme mlle sig dott sra".split())
_LEGATURI = frozenset("and but or because so which who that if when while where although though as than then "
	"si \u0219i \u015fi dar sau pentru c\u0103 fiindc\u0103 deci care dac\u0103 c\u00e2nd iar "
	"und aber oder weil dass wenn denn der die das "
	"et mais ou parce que qui quand donc "
	"e ma o perch\u00e9 che quando y pero porque cuando mas ou porque i ale bo \u017ce kiedy".split())
# a cut never leaves one of these at the end of a piece
_AGATATE = frozenset("a an the of to in on at by for from with into and or but is are was were be been has have had will would "
	"can could not no my your his her its our their this that these those as if than very "
	"un o al ai ale a de la cu din pe prin \u00een sau \u0219i s\u0103 se nu mai este sunt "
	"der die das den dem ein eine und zu mit von im am le la les un une des du et il lo gli di da el los las y".split())
_ACRONIME = frozenset("AI UK EU UN CEO CFO COO CTO GDP CPI PMI ECB BOE BOJ IPO ETF NATO USA FBI CIA BBC CNN NBC CBS CNBC TV "
	"UAE OPEC FOMC NASA IMF WTO WHO EV EVS LNG HSBC UBS IBM BMW AMD TSMC SEC FDA PC DJ MP NHS VAT USD EUR GBP".split())
_VORBITOR = re.compile(r"^(?:>{1,3}|\u00bb|\u203a{1,3})$")


def normal(text):
	"""live captions in capitals -> usual writing: small letters, a capital at the start and after a sentence end, known
	acronyms and initials (U.S.) kept; the names are put right by the translation"""
	litere = [c for c in text if c.isalpha()]
	if len(litere) < 2 or sum(1 for c in litere if c.isupper()) < 0.7 * len(litere):
		return text
	iesire, inceput = [], True
	for cuvant in text.split():
		gol = cuvant.strip(".,;:?!\"'()[]\u2026")
		if gol in _ACRONIME or (_INITIALE.match(cuvant.strip(",;:?!\"'")) and len(gol) > 1):
			nou = cuvant
		else:
			nou = cuvant.lower()
			if nou == "i" or nou.startswith(("i'", "i\u2019")) or (nou[:1] == "i" and not nou[1:2].isalnum()):
				nou = "I" + nou[1:]
			if inceput:
				for i, c in enumerate(nou):
					if c.isalnum():
						nou = nou[:i] + c.upper() + nou[i + 1:]
						break
		iesire.append(nou)
		inceput = capat(cuvant)
	return " ".join(iesire)


def capat(cuvant, urmator=None):
	"""True when `cuvant` ends a sentence (`urmator`: the word after it, when known)"""
	if not _CAPAT.search(cuvant):
		return False
	gol = cuvant.rstrip("\"'\u201d\u2019\u00bb)]")
	if gol.endswith("...") or not gol.endswith("."):
		# "well..." followed by a small letter goes on
		return not (urmator and gol.endswith(("...", "\u2026")) and urmator[:1].islower())
	baza = gol[:-1].lstrip("\"'(\u201c\u201e\u00ab").casefold()
	if baza in _ABREVIERI or _INITIALE.match(gol.lstrip("\"'(")):
		return False
	return not (urmator and urmator[:1].islower())


class Propozitie(object):
	"""a piece ready for translation; inceput / sfarsit: when its first word was heard (seen) and its last"""
	__slots__ = ("text", "inceput", "sfarsit", "motiv")

	def __init__(self, text, inceput, sfarsit, motiv):
		self.text, self.inceput, self.sfarsit, self.motiv = text, inceput, sfarsit, motiv

	def __repr__(self):
		return "Propozitie(%r, %.1f, %.1f, %s)" % (self.text, self.inceput, self.sfarsit, self.motiv)


class Adunator(object):
	"""the running text and the sentences taken from it"""

	def __init__(self, pauza=PAUZA_LIVE_S, max_secunde=MAX_SECUNDE, max_caractere=MAX_CARACTERE):
		self.pauza, self.max_secunde, self.max_caractere = pauza, max_secunde, max_caractere
		self.goleste()

	def goleste(self):
		self.cuvinte = []		# [word, first seen] of the running text not given yet, the current page last
		self.pagina = 0			# index of the first word of the current page
		self.schimbat = 0.0		# last change
		self.taiate = 0			# words of the current page already given (they are gone from self.cuvinte)
		self.scurta = None		# a short sentence waiting for the next one
		self.inchis = True		# the last word cannot grow any more
		self.pagina_text = []	# words of the current page as they came

	# ---------------------------------------------------------------- pieces in
	def stare(self, text, acum):
		"""a new state of the live page -> "creste" (the same row went on), "ruleaza" (rows moved up), "nou" (another
		row), "" (nothing new)"""
		noi = text.split()
		vechi = self.pagina_text
		if noi == vechi:
			return ""
		self.schimbat = acum
		if not noi:
			self.pagina_text = []
			self.pagina, self.taiate, self.inchis = len(self.cuvinte), 0, True
			return ""
		sarite, fel = potriveste(vechi, noi)
		if fel == "nou":
			self.pagina, self.taiate = len(self.cuvinte), 0
			self.cuvinte.extend([c, acum] for c in noi)
		else:
			if sarite > self.taiate:
				self.pagina += sarite - self.taiate
				self.taiate = 0
			else:
				self.taiate -= sarite
			ramase = noi[self.taiate:]
			de_dinainte = self.cuvinte[self.pagina:]
			self.cuvinte[self.pagina:] = [[c, de_dinainte[i][1] if i < len(de_dinainte) else acum]
				for i, c in enumerate(ramase)]
		self.pagina_text = noi
		self.inchis = False
		return fel

	def adauga(self, text, inceput, sfarsit, sigur=True):
		"""the recognised text of one sound window (the windows do not overlap); sigur=False: the window was cut inside
		the speech, so a full stop at its very end may be only the recogniser's"""
		noi = text.split()
		if not noi:
			return
		if self.cuvinte and not self.inchis and noi[0][:1].islower() and self.cuvinte[-1][0].endswith(".") and \
				not self.cuvinte[-1][0].endswith(".."):
			self.cuvinte[-1][0] = self.cuvinte[-1][0][:-1]
		durata = max(0.0, sfarsit - inceput)
		self.cuvinte.extend([c, inceput + durata * i / len(noi)] for i, c in enumerate(noi))
		self.pagina = len(self.cuvinte)
		self.schimbat = sfarsit
		self.inchis = sigur

	def pauzaAcum(self):
		"""a real silence: what was said is complete"""
		self.inchis = True
		self.liniste = True

	# ---------------------------------------------------------------- sentences out
	def scoate(self, acum, tot=False):
		"""the sentences complete at `acum` (tot=True: everything left)"""
		iesire = []
		liniste = tot or getattr(self, "liniste", False)
		self.liniste = False
		while self.cuvinte:
			p = self._una(acum, liniste)
			if p is None:
				break
			self._uneste(p, iesire)
		if self.scurta is not None and (liniste or acum - self.scurta[1] >= UNIRE_S):
			iesire.append(self.scurta[0])
			self.scurta = None
		if self.scurta is None and iesire and not self.cuvinte and not self.pagina_text:
			self.taiate = 0
		return iesire

	def _uneste(self, p, iesire):
		"""short sentences leave together with the next one"""
		s = self.scurta
		if s is not None:
			self.scurta = None
			# "Tom: ..." is another speaker
			if len(s[0].text) + len(p.text) < MAX_UNITE and not p.text.split(" ", 1)[0].endswith(":"):
				p = Propozitie(s[0].text + " " + p.text, s[0].inceput, p.sfarsit, p.motiv)
			else:
				iesire.append(s[0])
		if len(p.text) < SCURTA:
			self.scurta = (p, p.sfarsit)
		else:
			iesire.append(p)

	def _una(self, acum, liniste):
		c = self.cuvinte
		# speaker marks (">>") are sentence limits, never text
		if _VORBITOR.match(c[0][0]):
			self._scoateCuvinte(1)
			return self._una(acum, liniste) if self.cuvinte else None
		tacut = acum - self.schimbat
		bune = len(c)
		if not self.inchis and not liniste:
			ultim = c[-1][0]
			if tacut < (CAPAT_S if capat(ultim) else STABIL_S):
				bune -= 1
		lungime = 0
		for i in range(bune):
			cuvant = c[i][0]
			urmator = c[i + 1][0] if i + 1 < len(c) else None
			if urmator is not None and _VORBITOR.match(urmator):
				return self._ia(i + 1, "vorbitor")
			if capat(cuvant, urmator):
				return self._ia(i + 1, "capat")
			lungime += len(cuvant) + 1
			if lungime > self.max_caractere:
				return self._ia(self._taietura(i), "lung")
		if bune and bune == len(c) and (liniste or tacut >= self.pauza):
			return self._ia(bune, "pauza")
		if bune and acum - c[0][1] > self.max_secunde and lungime > MIN_BUCATA:
			return self._ia(self._taietura(bune), "vechi")
		return None

	def _taietura(self, n):
		"""where to cut the first n words: after the last comma, before the last conjunction, else at the last word that
		does not hang on the next one"""
		c = self.cuvinte
		pozitii = []
		lungime = 0
		for i in range(n):
			lungime += len(c[i][0]) + 1
			pozitii.append(lungime)
		for i in range(n - 1, 0, -1):
			if pozitii[i] < MIN_BUCATA:
				break
			if c[i][0].endswith((",", ";", ":")) or c[i][0] in ("-", "--", "\u2013", "\u2014"):
				return i + 1
		for i in range(n - 1, 0, -1):
			if pozitii[i - 1] < MIN_BUCATA:
				break
			if c[i][0].casefold() in _LEGATURI:
				return i
		for i in range(n - 1, 0, -1):
			if pozitii[i] < MIN_BUCATA:
				break
			if c[i][0].casefold().strip(".,;:") not in _AGATATE:
				return i + 1
		return n

	def _ia(self, n, motiv):
		luate = self.cuvinte[:n]
		sfarsit = self.cuvinte[n][1] if n < len(self.cuvinte) else max(self.schimbat, luate[-1][1])
		self._scoateCuvinte(n)
		return Propozitie(normal(" ".join(x[0] for x in luate)), luate[0][1], max(luate[-1][1], sfarsit), motiv)

	def _scoateCuvinte(self, n):
		del self.cuvinte[:n]
		if self.pagina >= n:
			self.pagina -= n
		else:
			self.taiate += n - self.pagina
			self.pagina = 0


def _la_fel(a, b):
	"""the same word, or one still being written (one is the start of the other)"""
	return a == b or a.startswith(b) or b.startswith(a)


def potriveste(vechi, noi):
	"""(rows moved away, in words, kind): how the new page goes on from the old one. "creste": the old words are still
	there and more came (the last one may have grown or been corrected); "ruleaza": its first words left at the top and
	the rest go on; "nou": another text."""
	if not vechi:
		return 0, "nou"
	n = 0
	while n < min(len(vechi), len(noi)) and vechi[n] == noi[n]:
		n += 1
	if n == len(vechi):
		return 0, "creste"
	if n == len(noi):
		# words were taken back: a correction when few, else another row that starts the same
		return (0, "creste") if len(vechi) - n <= 2 and n >= 1 and len(vechi) > n and n * 2 >= len(vechi) else (len(vechi), "nou")
	if n == len(vechi) - 1 and _la_fel(vechi[n], noi[n]):
		return 0, "creste"
	if n >= 2 and len(vechi) - n <= 3:
		return 0, "creste"		# the last words were corrected
	for k in range(1, len(vechi)):
		rest = vechi[k:]
		if len(rest) > len(noi):
			continue
		if rest[:-1] == noi[:len(rest) - 1] and _la_fel(rest[-1], noi[len(rest) - 1]) and \
				(len(rest) >= 3 or sum(len(x) for x in rest) >= 12):
			return k, "ruleaza"
	return 0, "nou"


class PaginiVii(object):
	"""is this subtitle live (its pages grow) or prepared (each page whole)? Prepared ones keep their usual way."""

	def __init__(self):
		self.vechi = []
		self.crescute = self.intregi = 0
		self.viu = False

	def pagina(self, text):
		noi = text.split()
		if not noi or noi == self.vechi:
			return self.viu
		sarite, fel = potriveste(self.vechi, noi)
		# the last word itself grew ("BLOO" -> "BLOOMBER"): no prepared subtitle does that
		n = len(self.vechi) - sarite
		litere = fel != "nou" and 0 < n <= len(noi) and noi[n - 1] != self.vechi[-1] and noi[n - 1].startswith(self.vechi[-1])
		self.vechi = noi
		if fel == "nou":
			self.crescute = 0
			self.intregi += 1
			if self.viu and self.intregi >= PAGINI_GATA:
				self.viu = False
		else:
			self.crescute += 2 if litere else 1
			self.intregi = 0
			if self.crescute >= PAGINI_VII:
				self.viu = True
		return self.viu
