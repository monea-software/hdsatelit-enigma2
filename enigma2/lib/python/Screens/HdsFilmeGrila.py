# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The grid of "Movies and series" (Screens/HdsFilmeSeriale.py): the whole library, 7 columns by 2 rows of posters, page by page
(FLM2112B, Eduard 21.12.2026 14:07). What it shows comes from Components/HdsVodBiblioteca.Grila; here are the drawing and the keys.

The list is the native grid with a build function: only the tiles on the screen are made, so 10.000 titles cost as much as 14. A key
moves at once, with the names; the posters come after it, from the timer, at most two decoded at a time."""
from enigma import ePoint, eTimer, RT_HALIGN_CENTER, RT_VALIGN_CENTER, RT_WRAP

from Components.MultiContent import MultiContentEntryPixmapAlphaBlend, MultiContentEntryProgress, MultiContentEntryRectangle, \
	MultiContentEntryText
from Tools.LoadPixmap import LoadPixmap

from Components import HdsMarireText as MT
from Components import HdsVod as V
from Components import HdsVodBiblioteca as B
from Components import HdsVodPoze as P
from Components import HdsVodPozitii as Z


def N_(text):
	return text


T_ACASA = N_("Acasă")
T_COLECTII = N_("Colecții")
T_GENURI = N_("Genuri")
T_FOLDERE = N_("Foldere")
T_TOATE = N_("Toate (%s)")
T_DIN = N_("%s din %s")
T_GOL_FILTRU = N_("Niciun titlu cu filtrele alese. Apasă GALBEN ca să le schimbi.")
T_SORTARE = N_("Sortare și filtre")
T_DUPA = {"nume": N_("După nume"), "adaugate": N_("După data adăugării"), "an": N_("După an"), "nota": N_("După notă")}
T_NEVAZUTE = N_("Numai nevăzute")
T_NUMAI_FAVORITE = N_("Numai favorite")
T_GENUL = N_("Genul: %s")
T_ANUL = N_("Anul: %s")
T_ORICARE = N_("oricare")
T_FARA_FILTRE = N_("Arată tot, după nume")
T_LEGENDA = N_("OK Deschide   ·   CH+/CH- Pagina   ·   2-9 Litera   ·   Verde Redă   ·   Galben Sortare și filtre   ·   Albastru Favorite   ·   EXIT Înapoi")
T_LEGENDA_DOSARE = N_("OK Deschide   ·   CH+/CH- Pagina   ·   2-9 Litera   ·   EXIT Înapoi")

C_FOND, C_PANOU, C_ALES, C_TEXT, C_TEXT2, C_ETICHETA, C_VERDE = 0x0B1020, 0x1A2340, 0x374EA1, 0xF2F4F8, 0xC9D2E3, 0xAEB9CC, 0x4FD18B
CEAS_MS = 30
POZE_PE_TIC = 2
LITERA_MS = 1200                 # the same digit pressed again in this time goes to its next letter


def numar(n):
	return B.numar(n, V._limbaReceptor())


def bifa(desen, dreapta, sus):
	"""The sign of a seen title, in the upper right corner of its picture. `desen` has the scale; the text is the font 1 of the list."""
	m = int(34 * desen.scara)
	return MultiContentEntryText(pos=(dreapta - m, sus), size=(m, m), font=1, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text="\u2713", color=0x0B1020,
		color_sel=0x0B1020, backcolor=C_VERDE, backcolor_sel=C_VERDE)


class DesenGrila(object):
	"""The tiles: poster, name, year; the seen ones have a green line under the poster, the started ones as much as was seen."""
	MAX_PIXMAPI = 42 if V.MAX_RANDURI > 6 else 18          # three pages; on a receiver with little memory one and a bit

	def __init__(self, lista, scara, grila, progres):
		self.lista, self.grila, self.progres = lista, grila, progres
		inst, s = lista.instance, scara
		self.scara = scara
		self.l, self.h = inst.getItemWidth(), inst.size().height() // 2
		lista.l.setItemHeight(self.h)
		m = self.m = max(2, int(6 * s))
		self.hNume, self.hAn = MT.inaltimeCod(int(32 * s)), MT.inaltimeCod(int(26 * s))
		self.ph = self.h - 2 * m - self.hNume - self.hAn
		self.pl = min(self.l - 2 * m, self.ph * 2 // 3)
		self.x = (self.l - self.pl) // 2
		self.hLinie = max(4, int(8 * s))
		for n, (font, marime) in enumerate((("Regular", 24), ("Regular", 20), ("Bold", 28))):
			lista.l.setFont(n, MT.fontCod(font, int(marime * s)))
		lista.l.setBuildFunc(self.dala)
		self.pixmapi = {}            # path -> pixmap, in order of use
		self.cai = {}                # address of the poster -> path, when it is here

	def pePagina(self):
		return max(1, self.lista.instance.getItemsPerPage())

	def dala(self, i):
		"""Called by the list when it paints: no files, no network."""
		t = self.grila.titlu(i)
		m = self.m
		e = [None, MultiContentEntryRectangle(pos=(0, 0), size=(self.l, self.h), backgroundColor=C_FOND, backgroundColorSelected=C_ALES)]
		px = self.pixmapi.get(self.cai.get(t.get("poza"))) if t and t.get("poza") else None
		if px:
			e.append(MultiContentEntryPixmapAlphaBlend(pos=(self.x, m), size=(self.pl, self.ph), png=px))
		else:
			e.append(MultiContentEntryText(pos=(self.x, m), size=(self.pl, self.ph), font=2 if t and t.get("dosar") else 0, flags=RT_HALIGN_CENTER |
				RT_VALIGN_CENTER | RT_WRAP, text=t.get("nume", "") if t else "", color=C_TEXT, color_sel=C_TEXT, backcolor=C_PANOU, backcolor_sel=C_PANOU))
		if t is None:
			return e
		p = self.progres(t)
		if p > 0:
			culoare = C_VERDE if p >= 1 else C_ALES
			e.append(MultiContentEntryProgress(pos=(self.x, m + self.ph - self.hLinie), size=(self.pl, self.hLinie), percent=int(p * 100), borderWidth=0,
				foreColor=culoare, foreColorSelected=culoare, backColor=0, backColorSelected=0))
			if p >= 1:
				e.append(bifa(self, self.x + self.pl, m))
		sub = t.get("an") or (numar(t["numar"]) if t.get("numar") else "")
		if t.get("nota"):
			sub = "  ·  ".join(x for x in (sub, t["nota"].replace(".", ",")) if x)
		y = m + self.ph + m
		nume = t.get("nume", "") if px or not t.get("dosar") else ""       # a folder without a picture has its name on the tile
		for text, h, font, culoare in ((nume, self.hNume, 0, C_TEXT), (sub, self.hAn, 1, C_ETICHETA)):
			if text:
				e.append(MultiContentEntryText(pos=(m, y), size=(self.l - 2 * m, h), font=font, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text=text,
					color=culoare, color_sel=C_TEXT, backcolor=C_FOND, backcolor_sel=C_ALES))
			y += h
		return e

	def poze(self):
		"""From the timer: at most POZE_PE_TIC posters of the page are decoded. -> True while there are more to put now."""
		sus, cate = self.lista.instance.getTopIndex(), self.pePagina()
		facute = 0
		for i in range(sus, sus + cate):
			t = self.grila.titlu(i)
			adresa = t and t.get("poza")
			cale = self.cai.get(adresa) if adresa else None
			if not cale:
				continue
			if cale in self.pixmapi:
				self.pixmapi[cale] = self.pixmapi.pop(cale)
				continue
			if facute >= POZE_PE_TIC:
				return True
			facute += 1
			px = LoadPixmap(cale)
			if not px:
				P.lipsa(cale)
				del self.cai[adresa]
				continue
			self.pixmapi[cale] = px
			while len(self.pixmapi) > self.MAX_PIXMAPI:
				del self.pixmapi[next(iter(self.pixmapi))]
			self.lista.l.invalidateEntry(i)
		return False

	def cerePoze(self):
		"""Posters of the page and of the next one: those already here are noted, the others are fetched, the page first (the queue takes
		the last asked first)."""
		sus, cate = self.lista.instance.getTopIndex(), self.pePagina()
		for i in list(range(sus + 2 * cate - 1, sus - 1, -1)):
			t = self.grila.titlu(i)
			adresa = t and t.get("poza")
			if adresa and adresa not in self.cai:
				cale = P.cere(adresa, self.pl, self.ph, "poster")
				if cale:
					self.cai[adresa] = cale
		if len(self.cai) > 600:
			self.cai.clear()

	def uita(self):
		self.pixmapi.clear()
		self.cai.clear()


class FilmeGrila(object):
	"""Part of HdsFilmeSeriale: the grid and its keys. `self.drum` is the way in the library: [{"c": request, "titlu": name, "i": place}]."""

	def _pregatesteGrila(self):
		self.grila = B.Grila(lambda fel, arg: V.cere(fel, self.src.id, V.FILME, arg), V.rezultat, V.renunta)
		self.drum = []
		self._gensPoze = -1
		self._litera, self._literaMs, self._saltul = "", 0, ""
		self._optiuni = None
		self.desenGrila = DesenGrila(self["grila"], self.scara, self.grila, self._progres)
		self._ceasGrila = eTimer()
		self._ceasGrila.callback.append(self._pasGrila)
		self["grila"].onSelectionChanged.append(self._mutatInGrila)
		self["grila"].hide()
		self["drum"].hide()
		self["numar"].hide()
		self._locFile = self["file"].instance.position().y()
		self._spusMs = 0

	@property
	def inGrila(self):
		return bool(self.drum)

	def _aratCaGrila(self, da):
		"""The home page and the grid use the same screen: the tabs go up and the rows, the title and the background go away."""
		for n in ("titlu", "meta", "descriere", "eticheta0", "eticheta1", "rand0", "rand1", "fundal", "sursa"):
			if da or n in ("eticheta1", "rand1") and self._postereMari:
				self[n].hide()
			elif n != "fundal":
				self[n].show()
		for n in ("grila", "drum", "numar"):
			self[n].show() if da else self[n].hide()
		f = self["file"].instance
		f.move(ePoint(f.position().x(), self["sursa"].instance.position().y() + int(6 * self.scara) if da else self._locFile))
		self["mesajGol"].hide()
		self["configurare"].hide()
		if not da:
			self._ceasGrila.stop()
			self.desenGrila.uita()
			self._caleFundal = None

	def _spune(self, text):
		"""A short message; in the grid it takes the line above it for a while."""
		if not self.inGrila:
			self["stare"].setText(text)
			return
		self["drum"].setText(text)
		self._spusMs = 3000
		self._ceasGrila.start(CEAS_MS, True)

	def _deschideGrila(self, c, titlu, adauga=False, i=0):
		"""A place of the library in the grid: the start of a tab, or one level deeper (`adauga`). It has the order and the filters chosen
		last time, unless the way in asks for an order (Recently added > All)."""
		c, gen = B.cuVederea(c, Z.vedere(self._cheieVedere(c)))
		if not adauga:
			self.drum = []
		elif self.drum:
			self.drum[-1]["i"] = self["grila"].getSelectionIndex()
		self.drum.append({"c": c, "titlu": titlu, "i": i, "gen": gen})
		self.ales = 0 if adauga or self.ales >= 0 else self.ales
		self._incarcaGrila(c, i)

	def _cuFiltre(self, c):
		"""A list of categories, genres or libraries has no order and filters of its own."""
		return c.get("fel") == "titluri" or bool(c.get("in")) or c.get("fel") == "colectii"

	def _cheieVedere(self, c):
		return self.src.id + "/" + B.cheieVedere(c)

	def _incarcaGrila(self, c, i=0):
		self.grila.deschide(c)
		self._deAles = i                 # the place to stand on, when the list is here
		self._gol = False
		self["stare"].setText("")
		self["legenda"].setText(_(T_LEGENDA if self._cuFiltre(c) else T_LEGENDA_DOSARE))
		self._aratCaGrila(True)
		n = self.desenGrila.pePagina()
		self["grila"].setList([(k,) for k in range(n)])
		self["grila"].instance.setSelectionEnable(False)
		self.grila.vrea(i // n * n, i // n * n + 2 * n)
		self._scrieDrum()
		self._ceasGrila.start(CEAS_MS, True)

	def _scrieDrum(self):
		c = self.drum[-1]["c"]
		parti = ["  ›  ".join(d["titlu"] for d in self.drum)]
		if c.get("sort") or c.get("invers"):
			parti.append(_(T_DUPA[c.get("sort") or "nume"]) + ("  ↑" if not B.descrescator(c) else "  ↓"))
		if c.get("nevazute"):
			parti.append(_(T_NEVAZUTE))
		if c.get("favorite"):
			parti.append(_(T_NUMAI_FAVORITE))
		if c.get("gen") and self.drum[-1].get("gen"):
			parti.append(self.drum[-1]["gen"])
		if c.get("an"):
			parti.append(c["an"])
		self["drum"].setText("   ·   ".join(parti))
		self._scrieNumar()

	def _scrieNumar(self):
		n = self.grila.total
		self["numar"].setText(_(T_DIN) % (numar(self["grila"].getSelectionIndex() + 1), numar(n)) if n else "")

	def _mutatInGrila(self):
		if not self.inGrila or self.grila.total is None:
			return
		inst = self["grila"].instance
		sus, n = inst.getTopIndex(), self.desenGrila.pePagina()
		self._scrieNumar()
		if sus != getattr(self, "_susGrila", None):
			self._susGrila = sus
			self.grila.vrea(sus, sus + 2 * n)
			self._gensPoze = -1
			self._ceasGrila.start(CEAS_MS, True)

	def _pasGrila(self):
		"""The fast timer, only while something is to come: titles, posters, the place of a letter."""
		if not self.inGrila or self.src is None:
			return
		nou = self.grila.pas()
		if nou == "total":
			self._aratTotal()
		elif nou:
			for i in range(*nou):
				self["grila"].l.invalidateEntry(i)
			self._gensPoze = -1
		if self._saltul:
			rez = V.rezultat(self._saltul)
			if not rez.get("lucreaza"):
				self._saltul = ""
				if rez.get("result") and rez["loc"] >= 0:
					acum = self["grila"].getSelectionIndex()
					self._mergi(rez["loc_dosare"] if acum < rez["dosare"] else rez["loc"])
		if self._optiuni:
			self._pasOptiuni()
		if self._gensPoze != P.generatie():
			self._gensPoze = P.generatie()
			self.desenGrila.cerePoze()
		mai_sunt = self.desenGrila.poze()
		if self._literaMs > 0:
			self._literaMs -= CEAS_MS
			if self._literaMs <= 0:
				self["litera"].hide()
		if self._spusMs > 0:
			self._spusMs -= CEAS_MS
			if self._spusMs <= 0:
				self._scrieDrum()
		if mai_sunt or self.grila.lucrari or self._saltul or self._optiuni or self._literaMs > 0 or self._spusMs > 0:
			self._ceasGrila.start(CEAS_MS, True)

	def _pasLent(self):
		"""The slow timer of the screen: posters that came meanwhile, a source that did not answer."""
		if self._gensPoze != P.generatie() and not self._ceasGrila.isActive():
			self._ceasGrila.start(CEAS_MS, True)
		if self.grila.trecator and not self.grila.lucrari:
			n = self.desenGrila.pePagina()
			sus = self["grila"].instance.getTopIndex() if self.grila.total else 0
			self.grila.vrea(sus, sus + 2 * n)
			if self.grila.lucrari:
				self._ceasGrila.start(CEAS_MS, True)

	def _aratTotal(self):
		g, total = self["grila"], self.grila.total
		if total is None:
			# the first answer is an error: said, and asked again when the source only did not answer
			self["mesajGol"].setText(_(T_MA_CONECTEZ()) % V.numeSursa(self.src) if self.grila.trecator else _(self.grila.mesaj or V.E_NU_RASPUNDE))
			self["mesajGol"].show()
			g.setList([])
			return
		if self.grila.mesaj and not total:
			return
		i = min(self._deAles if self._deAles is not None else g.getSelectionIndex(), max(0, total - 1))
		self._deAles = None
		self._susGrila = None
		g.setList([(k,) for k in range(total)])
		if total:
			self["mesajGol"].hide()
			g.moveToIndex(i)
		else:
			filtrat = any(self.drum[-1]["c"].get(k) for k in ("nevazute", "favorite", "an")) or self.drum[-1].get("gen")
			self["mesajGol"].setText(_(T_GOL_FILTRU) if filtrat else _("Nimic aici încă."))
			self["mesajGol"].show()
		g.instance.setSelectionEnable(self.ales >= 0 and bool(total))
		self._mutatInGrila()
		self._scrieNumar()

	# ------------------------------------------------------------ keys

	def _mergi(self, i):
		if self.grila.total:
			self["grila"].moveToIndex(max(0, min(self.grila.total - 1, i)))
			self._mutatInGrila()

	def _mutaGrila(self, cum):
		"""cum: moveLeft, moveRight, moveUp, moveDown, pageUp, pageDown. UP on the first row goes to the tabs."""
		inst = self["grila"].instance
		coloane = max(1, inst.size().width() // max(1, inst.getItemWidth()))
		i = self["grila"].getSelectionIndex()
		if cum == "moveUp" and i < coloane:
			self.ales = -1
			self._arataSus()
			return
		if cum == "moveLeft" and i == 0 or not self.grila.total:
			return
		inst.moveSelection(getattr(inst, cum))
		self._mutatInGrila()

	def _paginaGrila(self, pas):
		if self.inGrila:
			if self.ales < 0:
				self.ales = 0
				self._arataSus()
				return
			self._mutaGrila("pageDown" if pas > 0 else "pageUp")

	def _titluGrila(self):
		return self.grila.titlu(self["grila"].getSelectionIndex()) if self.grila.total and self.ales >= 0 else None

	def _cifra(self, cifra):
		"""2 = A, again B, again C: the grid goes there. In another order than by name, it is put by name first."""
		if not self.inGrila or not self.grila.total:
			return
		litere = B.LITERE.get(cifra)
		if not litere:
			return
		k = litere.find(self._litera) + 1 if self._literaMs > 0 and self._litera in litere else 0
		self._litera, self._literaMs = litere[k % len(litere)], LITERA_MS
		self["litera"].setText(self._litera)
		self["litera"].show()
		c = self.drum[-1]["c"]
		if (c.get("sort") or "nume") != "nume":
			c = self.drum[-1]["c"] = B.cerere(**dict(c, sort="", invers=False))
			self._incarcaGrila(c)
		if self.ales < 0:
			self.ales = 0
			self._arataSus()
		self._saltul = V.cere("litera", self.src.id, V.FILME, self._litera + "|" + B.scrie(c))
		self._ceasGrila.start(CEAS_MS, True)

	def _okGrila(self):
		t = self._titluGrila()
		if t is None:
			return
		if t.get("dosar"):
			self._deschideGrila(t["dosar"], t["nume"], adauga=True)
		elif t.get("id"):
			self._deschidePagina(t)

	def _dupaPaginaGrila(self):
		"""Back from a movie or a series: what is seen can be another; the place stays."""
		V.uitaPagini(self.src.id)
		self.grila.reciteste()
		self["grila"].l.invalidateEntry(self["grila"].getSelectionIndex())
		self._ceasGrila.start(CEAS_MS, True)

	def _iesiGrila(self):
		"""EXIT: one level up, to the tile it was entered by; from the start of a tab, the home page."""
		if len(self.drum) > 1:
			self.drum.pop()
			d = self.drum[-1]
			self._incarcaGrila(d["c"], d["i"])
			return
		self._acasa()

	# ------------------------------------------------------------ order and filters: one button

	def _sortare(self):
		if not self.inGrila or self.src is None:
			return
		c = self.drum[-1]["c"]
		if not self._cuFiltre(c):
			return
		from Screens.ChoiceBox import ChoiceBox
		acum = c.get("sort") or "nume"
		randuri = []
		for s in B.SORTARI:
			semn = ("   ↓" if B.descrescator(c) else "   ↑") if s == acum else ""
			randuri.append((_(T_DUPA[s]) + semn, ("sort", s)))
		bifat = {True: "[x]  ", False: "[  ]  "}
		randuri.append((bifat[bool(c.get("nevazute"))] + _(T_NEVAZUTE), ("comuta", "nevazute")))
		randuri.append((bifat[bool(c.get("favorite"))] + _(T_NUMAI_FAVORITE), ("comuta", "favorite")))
		if c.get("fel") == "titluri" and (not c.get("gen") or self.drum[-1].get("gen")) and self.src.grupa in ("emby", "jellyfin"):
			randuri.append((_(T_GENUL) % (self.drum[-1].get("gen") or _(T_ORICARE)), ("optiuni", "genuri")))
		randuri.append((_(T_ANUL) % (c.get("an") or _(T_ORICARE)), ("optiuni", "ani")))
		randuri.append((_(T_FARA_FILTRE), ("tot", "")))
		self.session.openWithCallback(self._sortareAleasa, ChoiceBox, title=_(T_SORTARE), list=randuri, selection=B.SORTARI.index(acum))

	def _sortareAleasa(self, ales=None):
		if not ales or not self.inGrila:
			return
		c = dict(self.drum[-1]["c"])
		fel, ce = ales[1]
		if fel == "sort":
			c["invers"] = not c.get("invers") if ce == (c.get("sort") or "nume") else False
			c["sort"] = "" if ce == "nume" else ce
		elif fel == "comuta":
			c[ce] = not c.get(ce)
		elif fel == "gen":
			c["gen"], self.drum[-1]["gen"] = ce, ales[0] if ce else ""
		elif fel == "an":
			c["an"] = ce
		elif fel == "tot":
			for k in ("sort", "invers", "nevazute", "favorite", "an") + (("gen",) if self.drum[-1].get("gen") else ()):
				c.pop(k, None)
			self.drum[-1].pop("gen", None)
		else:
			self._optiuni = (ce, V.cere("optiuni", self.src.id, V.FILME, B.scrie(c)))
			self._ceasGrila.start(CEAS_MS, True)
			return
		self._puneVedere(B.cerere(**c))

	def _pasOptiuni(self):
		ce, lucrare = self._optiuni
		rez = V.rezultat(lucrare) if lucrare else {"result": False}
		if rez.get("lucreaza"):
			return
		self._optiuni = None
		if not rez.get("result"):
			self._spune(_(rez.get("message") or V.E_NU_RASPUNDE))
			return
		from Screens.ChoiceBox import ChoiceBox
		if ce == "genuri":
			lista = [(_(T_ORICARE), ("gen", ""))] + [(n, ("gen", g)) for g, n in rez.get("genuri") or []]
		else:
			lista = [(_(T_ORICARE), ("an", ""))] + [(a, ("an", a)) for a in rez.get("ani") or []]
		self.session.openWithCallback(self._sortareAleasa, ChoiceBox, title=(_(T_GENUL) if ce == "genuri" else _(T_ANUL)) % "", list=lista)

	def _puneVedere(self, c):
		"""The new order or filters: shown from the start, and remembered for this library."""
		self.drum[-1]["c"] = c
		Z.puneVedere(self._cheieVedere(c), B.dePastrat(c, self.drum[-1].get("gen")))
		self._incarcaGrila(c)


def T_MA_CONECTEZ():
	from Screens.HdsFilmeSeriale import T_MA_CONECTEZ as text
	return text
