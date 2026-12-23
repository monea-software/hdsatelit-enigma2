# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""AVA2112A: the subtitles of a film translated before they are shown.

A subtitle whose lines are all known (a file next to the film, one from the server, the captions of YouTube) does not have to wait
for each line to come on the screen: the lines of the next minutes go to the translation service many at once, in order, so that
the sentences are understood whole, and the answers wait for the subtitle widget (HdsTraducereSubtitrari.Traducator.avans), which
shows them exactly at their time. Fewer requests, no delay. What a film was translated to is kept (HdsRepliciAvans)."""
import re
import threading
import time

ORIZONT_S = 240.0		# translated this far ahead
PRIMUL_LOT = 8			# the first lines, after the start or a jump: they are needed now
LOT = 30
LITERE_LOT = 2400
TERMEN_S = 25.0
CONTEXT = 3
PAUZE_S = (4.0, 10.0, 30.0, 60.0)	# after failures in a row
_TAG = re.compile(r"</?[A-Za-z][^<>]{0,250}>")
_ENTITATI = (("&apos;", "'"), ("&quot;", '"'), ("&lt;", "<"), ("&gt;", ">"), ("&amp;", "&"))
_DIALOG = re.compile(r"^\s*[-\u2013\u2014]")


def _jurnal(text):
	print("[HdsTraducereAvans] %s" % text)


def randuri(text):
	"""the rows of a cue as the subtitle widget gives them to the translation: without tags, spaces made one"""
	rez = []
	for r in text.split("\n"):
		r = _TAG.sub("", r)
		for a, b in _ENTITATI:
			r = r.replace(a, b)
		r = " ".join(r.split())
		if r:
			rez.append(r)
	return rez


def imparte(text, n):
	"""a translation shared between n rows, cut between words as evenly as it goes; short ones stay on one row"""
	cuvinte = text.split()
	if n <= 1 or len(cuvinte) < 2 or len(text) <= 32:
		return [" ".join(cuvinte)] + [""] * (n - 1)
	rez, ramas = [], cuvinte
	for k in range(n, 1, -1):
		tinta = len(" ".join(ramas)) / float(k)
		i, bun, lung = 1, 1, 0
		dif = 1e9
		for i in range(1, len(ramas) - k + 2):
			lung = len(" ".join(ramas[:i]))
			d = abs(lung - tinta) - (4 if ramas[i - 1][-1] in ",.;:?!" else 0)
			if d < dif:
				dif, bun = d, i
		rez.append(" ".join(ramas[:bun]))
		ramas = ramas[bun:]
		if not ramas:
			break
	rez.append(" ".join(ramas))
	return rez + [""] * (n - len(rez))


class Traducere(object):
	"""the worker of one subtitle. `depozit` has its lines (translation "" until it comes); `cere(texts, context, kind)` -> texts, or None"""

	def __init__(self, depozit, randurile, cere, gata, fel="film", ceas=time.monotonic):
		self.depozit = depozit
		self.randurile = randurile	# start of the line -> its rows, as the widget will ask for them
		self.cere = cere
		self.gata = gata		# called on the worker thread with {rows: translated rows} after each answer
		self.fel = fel
		self.ceas = ceas
		self.pozitie = 0.0
		self.oprit = False
		self.trezeste = threading.Event()
		self.esecuri = 0
		self.cereri = 0
		self.linii = 0
		self.fir = threading.Thread(target=self._lucru, name="HdsTraducereAvans", daemon=True)

	def porneste(self):
		self.fir.start()

	def opreste(self):
		self.oprit = True
		self.trezeste.set()

	def salt(self):
		self.esecuri = 0
		self.trezeste.set()

	def urmatoarele(self):
		"""the next lines without a translation, from the place of the film on"""
		poz = self.pozitie
		with self.depozit.lacat:
			lipsa = [r for r in self.depozit.replici if not r[3] and r[1] > poz - 0.5 and r[0] < poz + ORIZONT_S]
		if not lipsa:
			return []
		cate = PRIMUL_LOT if lipsa[0][0] - poz < 12.0 else LOT
		if cate == LOT and len(lipsa) < LOT // 2 and lipsa[0][0] - poz > ORIZONT_S / 2:
			return []		# far ahead: wait until there is enough for one good request
		rez, litere = [], 0
		for r in lipsa[:cate]:
			litere += len(r[2])
			if rez and litere > LITERE_LOT:
				break
			rez.append(r)
		return rez

	def _lucru(self):
		self.depozit_pregatit()
		while not self.oprit:
			linii = self.urmatoarele()
			if not linii:
				self.trezeste.wait(1.0)
				self.trezeste.clear()
				continue
			ok = self._traduce(linii)
			if self.oprit:
				break
			if ok:
				self.esecuri = 0
				self.depozit.salveaza()
			else:
				self.esecuri += 1
				self.trezeste.wait(PAUZE_S[min(self.esecuri, len(PAUZE_S)) - 1])
				self.trezeste.clear()
		self.depozit.salveaza()

	def depozit_pregatit(self):
		"""what is already translated (kept from another watching) goes to the widget at once"""
		pagini = {}
		with self.depozit.lacat:
			for r in self.depozit.replici:
				if r[3]:
					self._pagina(r, r[3].split("\n"), pagini)
		if pagini:
			self.gata(pagini)

	def _pagina(self, r, traduse, pagini):
		rs = self.randurile.get(round(r[0], 2))
		if rs:
			pagini[tuple(rs)] = (traduse + [""] * len(rs))[:len(rs)]

	def _bucati(self, linii):
		"""the numbered texts of one request: a cue whole, a dialogue row by row -> [(line, rows of it, text)]"""
		rez = []
		for r in linii:
			rs = self.randurile.get(round(r[0], 2)) or [r[2]]
			if len(rs) > 1 and sum(1 for x in rs if _DIALOG.match(x)) > 1:
				rez += [(r, 1, x) for x in rs]
			else:
				rez.append((r, len(rs), " ".join(rs)))
		return rez

	def _context(self, linie):
		with self.depozit.lacat:
			i = next((k for k, x in enumerate(self.depozit.replici) if x[0] >= linie[0]), 0)
			return [x[2] for x in self.depozit.replici[max(0, i - CONTEXT):i]]

	def _traduce(self, linii):
		bucati = self._bucati(linii)
		self.cereri += 1
		t = self.ceas()
		rez = self.cere([b[2] for b in bucati], self._context(linii[0]), self.fel, TERMEN_S)
		if rez is None or len(rez) != len(bucati):
			if self.oprit or len(linii) < 4:
				return False
			# a model that joined two lines: the halves, each by itself
			m = len(linii) // 2
			prima = self._traduce(linii[:m])
			return (self._traduce(linii[m:]) if prima and not self.oprit else False) or prima
		pe_linie = {}
		for (r, n, _t), text in zip(bucati, rez):
			pe_linie.setdefault(id(r), (r, []))[1].extend(imparte(" ".join((text or "").split()), n))
		pagini = {}
		with self.depozit.lacat:
			for r, traduse in pe_linie.values():
				if any(traduse):
					r[3] = "\n".join(traduse)
					self._pagina(r, traduse, pagini)
					self.linii += 1
			self.depozit.revizie += 1
			self.depozit.nesalvat = True
			self.depozit.cereri += 1
		self.gata(pagini)
		_jurnal("%d lines in %.1f s, %.0f s ahead of the film" % (len(linii), self.ceas() - t, linii[0][0] - self.pozitie))
		return True


class Serviciu(object):
	"""the translation services of the user, in their order, with their keys, waits and reserves (HdsTraducereSubtitrari)"""

	def __init__(self, lant, sursa, tinta):
		from Components import HdsTraducereSubtitrari as T
		self.T = T
		self.lant = [dict(c, tinta=tinta) for c in lant if not T.ceLipseste(c)]
		self.sursa, self.tinta = sursa or "", tinta
		self.tr = T.Traducator(cu_trezire=False)
		self.eroare = None

	def cere(self, texte, context, fel, termen):
		T, tr = self.T, self.tr
		# only the language models can shorten a line
		lant = [c for c in self.lant if c["serviciu"] in T.MODELE_DE_LIMBAJ] if fel == "voce" else self.lant
		if not lant:
			return None
		lot = T.Lot([T.Lucrare(lant[0], self.sursa, list(texte), list(context), time.monotonic(), lant=lant)])
		toate = {c["serviciu"]: list(c.get("chei") or ([c["cheie"]] if c.get("cheie") else [])) for c in lant}
		if not any(toate.values()):
			toate = None		# the keys are read from the store, on this thread

		def executa(cfg, _termen):
			model = cfg["serviciu"] in T.MODELE_DE_LIMBAJ
			rez = T.traduceAcum(dict(cfg, integral=False), list(lot.texte), lot.sursa, cfg["tinta"], lot.context, termen, tr._trimite,
				fel=fel if model else "subtitrari")
			if len(rez) != len(lot.texte) or any(not (r or "").strip() for r in rez):
				raise T.EroareTraducere(T.E_RASPUNS, "lines joined")
			# one line left as it was (a song, a sign, a third language) is no reason to refuse thirty good ones
			if fel != "voce" and sum(1 for a, b in zip(lot.texte, rez) if T.netradusa(a, b)) * 3 > len(rez):
				raise T.EroareTraducere(T.E_RASPUNS, "not translated")
			return rez
		_lot, rez, eroare, _ms, info = tr._trimiteLot(lot, toate_cheile=toate, executa=executa, termen_s=termen)
		self.eroare = getattr(eroare, "fel", None)
		for cfg, e in info.get("erori", ()):
			_jurnal("%s: %s HTTP %s %s" % (cfg.get("serviciu"), getattr(e, "fel", "?"), getattr(e, "cod", None), str(getattr(e, "text", ""))[:80]))
		if rez is None:
			return None
		pereche = dict(zip(lot.texte, rez))
		return [pereche.get(t) or "" for t in texte]
