# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The whole library of a movie source, page by page (FLM2112B, Eduard 21.12.2026 14:07: "how can I see all the movies, besides
scrolling to the right forever? Several rows and columns, choosing by categories, movies, series, folders").

A REQUEST says what the grid shows; it is a small dictionary, sent as text (scrie/citeste), so the screen, the web page and the
source speak the same language:

	fel         "titluri" (movies or series), "categorii" (of a provider), "colectii", "genuri", "foldere"
	tip         "filme" | "seriale" ("" = both)
	in          a library, folder, collection or category; "" = everything
	gen, an     a genre (its id), a year
	sort        "nume" | "adaugate" | "an" | "nota"; `invers` turns the usual order around
	nevazute, favorite   filters

A source answers with (total, titles) for a piece of it. Titles are those of HdsVod, plus: "dosar": the request to open (a tile that
leads further: folder, genre, category), "vazut": seen, "parte": 0..1 seen. Emby and Jellyfin sort and cut on the server
(HdsVodServere.SursaServer.pagina); the disk and the providers from their list, here (pagina). Grila is what the screen keeps: the
total and the last few pieces, asked when they come near the screen. Nothing here is from enigma2 (tests on PC)."""
import json
import time
import unicodedata

BUCATA = 42                      # titles asked at once: three pages of the grid
TINUTE = 8                       # pieces kept by the screen
SORTARI = ("nume", "adaugate", "an", "nota")
CAMPURI = ("fel", "tip", "in", "gen", "an", "sort", "invers", "nevazute", "favorite")
LITERE = {"2": "ABC", "3": "DEF", "4": "GHI", "5": "JKL", "6": "MNO", "7": "PQRS", "8": "TUV", "9": "WXYZ", "1": "#", "0": "#"}


def numar(n, limba="ro"):
	"""1240 -> "1.240", "1,240" or "1 240", as it is written in the language of the receiver."""
	cod = (limba or "ro")[:2].lower()
	semn = "," if cod in ("en", "zh", "ar") else "." if cod in ("ro", "de", "es", "it", "nl", "pt", "tr", "el", "hr", "sl", "sr", "da", "is", "ca", "fy") else "\u00a0"
	return "{:,}".format(int(n)).replace(",", semn)


def cerere(**camp):
	return dict((k, v) for k, v in camp.items() if k in CAMPURI and v not in (None, "", False))


def scrie(c):
	return json.dumps(cerere(**c), sort_keys=True, separators=(",", ":"))


def citeste(text):
	"""The request from its text; only known fields, short values."""
	try:
		d = json.loads(text)
	except ValueError:
		return {}
	if not isinstance(d, dict):
		return {}
	return dict((k, (bool(v) if k in ("invers", "nevazute", "favorite") else str(v)[:900])) for k, v in d.items() if k in CAMPURI and v)


def cheieVedere(c):
	"""What the chosen order and filters are remembered for: the place in the library, without them."""
	return "/".join(str(c.get(k) or "") for k in ("fel", "tip", "in"))


def dePastrat(c, gen=""):
	"""What is remembered of a request; `gen` = the name of the genre, only when it was chosen as a filter (not the tile of a genre)."""
	d = dict((k, c[k]) for k in ("sort", "invers", "nevazute", "favorite", "an") if c.get(k))
	return dict(d, gen=c["gen"], gen_nume=gen) if gen and c.get("gen") else d


def cuVederea(c, vedere):
	"""The request with the order and the filters remembered -> (request, name of the genre chosen as a filter)."""
	if c.get("sort"):                # the way in asks for an order (Recently added > All)
		return cerere(**c), ""
	v = dict(vedere)
	gen = v.pop("gen_nume", "")
	if c.get("gen"):
		v.pop("gen", None)
	return cerere(**dict(c, **v)), gen if v.get("gen") else ""


def descrescator(c):
	"""Names go up, dates, years and ratings start with the newest and the best; `invers` turns it."""
	return ((c.get("sort") or "nume") != "nume") != bool(c.get("invers"))


def numeSortat(nume):
	"""For the order by name on the receiver: without accents and without capitals; "Șapte" stands at S."""
	return "".join(x for x in unicodedata.normalize("NFKD", nume or "") if not unicodedata.combining(x)).casefold().strip()


def ordoneaza(titluri, c, vazut=None, favorit=None):
	"""The titles of a list kept on the receiver, filtered and in the order of the request."""
	if c.get("nevazute") and vazut is not None:
		titluri = [t for t in titluri if not vazut(t)]
	if c.get("favorite") and favorit is not None:
		titluri = [t for t in titluri if favorit(t)]
	if c.get("an"):
		titluri = [t for t in titluri if str(t.get("an") or "") == str(c["an"])]
	sort = c.get("sort") or "nume"
	cheie = {"nume": lambda t: "", "adaugate": lambda t: t.get("adaugat") or 0, "an": lambda t: str(t.get("an") or ""),
		"nota": lambda t: float(str(t.get("nota") or 0).replace(",", ".") or 0)}.get(sort, lambda t: "")
	dosare, restul = [t for t in titluri if t.get("dosar")], [t for t in titluri if not t.get("dosar")]
	for lista in (dosare, restul):
		lista.sort(key=lambda t: numeSortat(t.get("nume")), reverse=sort == "nume" and descrescator(c))
	if sort != "nume":
		restul.sort(key=cheie, reverse=descrescator(c))
	return dosare + restul


def loculLiterei(titluri, litera, invers=False):
	"""Where this letter starts ("#" = digits and signs, the start): {"dosare": how many folders stand first, "loc_dosare": the letter
	among them, "loc": the letter among the titles}. The screen takes the group in which the cursor is."""
	def loc(n, k):
		return 0 if litera == "#" else max(0, n - k - 1) if invers else min(k, max(0, n - 1))
	mic = litera.casefold()
	dosare = [numeSortat(t.get("nume")) for t in titluri if t.get("dosar")]
	restul = [numeSortat(t.get("nume")) for t in titluri if not t.get("dosar")]
	return {"dosare": len(dosare), "loc_dosare": loc(len(dosare), sum(1 for x in dosare if x < mic)),
		"loc": len(dosare) + loc(len(restul), sum(1 for x in restul if x < mic))}


class Grila(object):
	"""What the screen has from a request: the total and the pieces near the screen. `cere(kind, text)` -> job, `rezultat(job)` -> its
	answer, `renunta(job)`: not wanted any more (those of HdsVod, for the source on the screen)."""

	def __init__(self, cere, rezultat, renunta=None, ceas=time.monotonic):
		self._cere, self._rezultat, self._renunta, self._ceas = cere, rezultat, renunta or (lambda lucrare: None), ceas
		self.lucrari = {}
		self.deschide({})

	def deschide(self, c):
		self.lasa()
		self.c, self.text = c, scrie(c)
		self.total = None            # unknown until the first piece
		self.bucati = {}             # number of the piece -> titles, in order of use
		self.lucrari = {}            # number of the piece -> job
		self.mesaj, self.trecator, self.reia = "", False, 0

	def lasa(self, de_la=0, pana_la=0):
		"""The pieces asked for and passed by before they came (a page key held down) are not asked from the source any more."""
		for b in [b for b in self.lucrari if not de_la <= b < pana_la]:
			self._renunta(self.lucrari.pop(b))

	def reciteste(self):
		"""After a movie: what is seen changed. The titles stay on the screen until the new ones come."""
		self.lucrari = dict((b, self._cere("pagina", self._arg(b))) for b in list(self.bucati)[-2:])
		for b in list(self.bucati)[:-2]:
			del self.bucati[b]

	def _arg(self, b):
		return "%d|%s" % (b * BUCATA, self.text)

	def titlu(self, i):
		b = self.bucati.get(i // BUCATA)
		k = i % BUCATA
		return b[k] if b is not None and k < len(b) else None

	def vrea(self, de_la, pana_la):
		"""The titles de_la..pana_la are on the screen or on the next page."""
		if self.total is not None:
			pana_la = min(pana_la, self.total)
			self.lasa(max(0, de_la) // BUCATA - 1, max(0, pana_la - 1) // BUCATA + 2)
		for b in range(max(0, de_la) // BUCATA, max(0, pana_la - 1) // BUCATA + 1):
			if b in self.bucati:
				self.bucati[b] = self.bucati.pop(b)          # used last
			elif b not in self.lucrari and self._ceas() >= self.reia:
				self.lucrari[b] = self._cere("pagina", self._arg(b))

	def pas(self):
		"""From the timer: answers that came. -> None (nothing new), "total" (the list has another length) or (from, to) of the titles."""
		for b, lucrare in list(self.lucrari.items()):
			rez = self._rezultat(lucrare) if lucrare else {"result": False, "message": "", "trecator": True}
			if rez.get("lucreaza"):
				continue
			del self.lucrari[b]
			if not rez.get("result"):
				self.mesaj, self.trecator = rez.get("message") or "", bool(rez.get("trecator"))
				self.reia = self._ceas() + 4
				return "total"
			self.mesaj, self.trecator = "", False
			self.bucati[b] = rez.get("titluri") or []
			while len(self.bucati) > TINUTE:
				del self.bucati[next(iter(self.bucati))]
			total = int(rez.get("total") or 0)
			if total != self.total:
				self.total = total
				return "total"
			return b * BUCATA, b * BUCATA + len(self.bucati[b])
		return None
