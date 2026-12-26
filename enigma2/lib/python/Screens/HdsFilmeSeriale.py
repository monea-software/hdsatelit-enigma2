# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
""""Movies and series": movies and series from internet television, arranged like a home media library.

Home: the large background of the chosen title in the back, above the title, year, duration, rating and description, below
horizontal rows of posters ("Continue watching", "Favorites", "Recently added", provider categories, those in the receiver's
language first). Movie page: poster, background, description, director, actors, known tracks, Continue / From beginning /
Favorites buttons. Series page: seasons as tabs, episodes on a row with their image and progress
bar. Drawing: design-web-stitch/skin-pro/vod (vod-home, vod-movie, vod-series), HD Satelit theme
colors. Data comes only from Components/HdsVod.py (source layer), posters from HdsVodPoze, positions from HdsVodPozitii.
Navigation: arrows and OK; nothing to set or confirm.
"""
from enigma import eListboxPythonMultiContent, eServiceReference, eTimer, eLabel, eSize, fontRenderClass, iPlayableService, \
	RT_HALIGN_LEFT, RT_HALIGN_CENTER, RT_VALIGN_CENTER, RT_VALIGN_TOP, RT_WRAP

from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryPixmapAlphaBlend, MultiContentEntryProgress, \
	MultiContentEntryRectangle, MultiContentEntryText
from Components.Pixmap import Pixmap
from Components.ServiceEventTracker import ServiceEventTracker
from Screens.HdsFilmeGrila import FilmeGrila, bifa, T_ACASA, T_COLECTII, T_FOLDERE, T_GENURI, T_TOATE, numar
from Screens.InfoBar import MoviePlayer
from Screens.Screen import Screen
from Tools.LoadPixmap import LoadPixmap

from Components import HdsVod as V
from Components import HdsVodBiblioteca as B
from Components import HdsVodPoze as P
from Components import HdsVodPozitii as Z
from Components import HdsMarireText as MT
from Components import HdsSubtitrariFilm, HdsSunetServer, HdsTimpFilm
from Components.config import config
import time


def N_(text):
	return text


T_CONTINUA = N_("Continuă să vizionezi")
T_FAVORITE = N_("Favorite")
T_RECENTE = N_("Adăugate recent")
T_REZULTATE = N_("Rezultate pentru „%s”")
T_FILME = N_("Filme")
T_SERIALE = N_("Seriale")
T_CAUTA = N_("Caută")
T_INCARCA = N_("Se încarcă...")
T_GOL = N_("Nimic aici încă.")
T_FARA_SERVER = N_("Nu ai încă un server %s. Apasă OK: îl caut în rețea, apoi scrii utilizatorul și parola.")
T_CAUT_SERVER = N_("Caut serverul %s în rețea...")
T_SCRIU_ADRESA = N_("Scriu adresa de mână")
T_ADRESA = N_("Adresa serverului %s (de exemplu 192.168.1.10:8096)")
T_UTILIZATOR = N_("Utilizatorul de pe serverul %s")
T_ALT_UTILIZATOR = N_("Alt utilizator")
T_PAROLA = N_("Parola pentru %s, serverul %s (poate fi goală)")
T_MA_UIT = N_("Mă uit la server...")
T_MA_LEG = N_("Mă conectez la server...")
T_LEGAT = N_("Gata: serverul %s este adăugat.")
T_ADAUGA_SERVER = N_("Adaugă un server %s")
T_SCOATE_SERVER = N_("Scoate serverul %s")
T_SCHIMBA_SERVER = N_("Schimbă utilizatorul sau parola")
T_CAUTA_DIN_NOU = N_("Caută din nou pe discuri")
T_SURSA = N_("Sursa")
T_CONFIGUREAZA = N_("Configurează sursa")
T_CONFIGUREAZA_SERVER = N_("Configurează %s")
T_CONFIGUREAZA_IPTV = N_("Configurează IPTV")
T_CONFIGUREAZA_DISC = N_("Configurează discurile")
T_FARA_FILME = N_("Nu am găsit filme în %s.")
T_FARA_FILME_DISC = N_("Nu am găsit filme pe discuri, stick-uri sau în locurile din rețea.")
T_NICIUN_SERVER = N_("Nu ai încă un server %s.")
T_NICIUN_IPTV = N_("Nu ai încă un furnizor IPTV.")
T_MA_CONECTEZ = N_("Mă conectez la %s...")
T_NU_RASPUNDE = N_("%s nu răspunde acum. Mai încerc; filmele apar singure când răspunde.")

REIA_S = 4                      # a source that does not answer (network still starting, server stopped) is asked again
CONECTARE_S = 25                # after this long the screen says that it does not answer, not that it connects

# the tabs, in their order; a source has some of them (HdsVod.Sursa.file)
TEXT_FILE = {"acasa": T_ACASA, V.FILME: T_FILME, V.SERIALE: T_SERIALE, "colectii": T_COLECTII, "genuri": T_GENURI, "foldere": T_FOLDERE, "cauta": T_CAUTA}
# the order of the rows on the home page
ORDINE = ("cautare", "continua", "favorite", "recente", "categorie")

C_FOND = 0x0B1020
C_PANOU = 0x1A2340
C_ALES = 0x374EA1
C_DESCHIS = 0x26356F            # the open source and tab, while the cursor is on another row
C_TEXT = 0xF2F4F8
C_TEXT2 = 0xC9D2E3
C_ETICHETA = 0xAEB9CC
C_VERDE = 0x4FD18B
FEREASTRA = 14                  # how many posters are kept loaded on either side of the chosen one.


def _inaltimeRand(lista, baza):
	"""Horizontal row: the text grows only in the available box from the skin."""
	h = MT.inaltimeCod(baza)
	if MT.marit():
		h = min(h, lista.instance.size().height())
	return h


def textNota(nota):
	return (_("Nota %s") % nota.replace(".", ",")) if nota else ""


def textOra(secunde):
	s = int(secunde)
	return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) if s >= 3600 else "%d:%02d" % (s // 60, s % 60)


def textCale():
	"""The top thread of the three screens, in the receiver's language (FSV, 15.11.2026: as fixed text in the skin it remained "Movies and series"
	in Romanian even on a receiver in French or English; the screen name is already translated)."""
	return "HD SATELIT  ›  " + _("Filme și seriale")


def randMeta(d):
	parti = [d.get("an") or "", V.textDurata(d.get("durata") or 0), textNota(d.get("nota") or ""), d.get("gen") or "",
		d.get("varsta") or ""]
	return "  ·  ".join(p for p in parti if p)


class _Rand(object):
	"""A row of posters on the home screen."""

	def __init__(self, fel, titlu, cat="", titluri=None, tip=""):
		self.fel, self.titlu, self.cat, self.tip = fel, titlu, cat, tip
		self.titluri = titluri
		self.lucrare = ""
		self.i = 0
		self.mesaj = ""


class _Postere(object):
	"""Drawing of a horizontal row (MenuList with listOrientation="horizontal"): the poster, the blue frame on the chosen one, the
	title below it and, at "Continue", the progress bar. Pictures are loaded only in the window around the chosen one."""

	_masuri = {}                     # (font, size, text, width, height, single row) -> (width, height), for all rows.
	_pixmapi = {}                    # path -> pixmap, in order of use: posters of visible rows, reused at redraw.
	MAX_MASURI = 4000
	MAX_PIXMAPI = 64                 # 2 rows x 29 of posters in the window, plus a few.

	@classmethod
	def uita(cls):
		"""The screen closed: measurements and pictures remembered no longer occupy memory."""
		cls._masuri.clear()
		cls._pixmapi.clear()

	def _masura(self, f, font, text, w, h, flags):
		"""eLabel.calculateTextSize, remembered: the same title was measured again at each row drawing."""
		cheie = (font, f.pointSize, text, w, h, not bool(flags & RT_WRAP))
		m = self._masuri.get(cheie)
		if m is None:
			if len(self._masuri) >= self.MAX_MASURI:
				self._masuri.clear()
			r = eLabel.calculateTextSize(f, text, eSize(w, h), cheie[5])
			m = self._masuri[cheie] = (r.width(), r.height())
		return m

	def _pixmap(self, cale):
		"""LoadPixmap, remembered for posters of visible rows: a redrawn row no longer decodes 29 of JPEGs again."""
		px = self._pixmapi.pop(cale, None)
		if px is None:
			px = LoadPixmap(cale)
			if not px:
				lipsa = getattr(P, "lipsa", None)
				if lipsa:
					lipsa(cale)
				return px
		self._pixmapi[cale] = px
		while len(self._pixmapi) > self.MAX_PIXMAPI:
			del self._pixmapi[next(iter(self._pixmapi))]
		return px

	def __init__(self, lista, latime, inaltime, scara, cu_titlu=True, lat=False):
		self.lista, self.scara = lista, scara
		self.lat = lat
		self.l, self._inaltime = latime, inaltime
		self.cu_titlu = cu_titlu
		self.date = []
		self.incarcate = set()
		self.cuPoza = set()             # ids of titles in the window drawn with poster.
		self.progres = lambda t: 0.0
		self._pus = None                # (titles, count, width, height, progress) of the current drawing; None = to be redone.
		l = lista.l
		self._fonturi = [MT.fontCod("Regular", int(22 * scara)), MT.fontCod("Bold", int(24 * scara))]
		for n, font in enumerate(self._fonturi):
			l.setFont(n, font)
		self._marimi()
		self._fond = MultiContentEntryRectangle(pos=(0, 0), size=(self.l, self.ph + 2 * int(4 * scara)), backgroundColor=C_FOND,
			backgroundColorSelected=C_ALES)

	def _marimi(self):
		"""Keep picture proportion and space for two rows of enlarged title."""
		s = self.scara
		veche = getattr(self, "h", None)
		self.h = _inaltimeRand(self.lista, self._inaltime)
		self.pl = int(self.l - 8 * s)
		raport = 9 / 16 if self.lat else 3 / 2
		if MT.marit():
			rezerva = int(4 * s) + MT.inaltimeCod(int(64 * s)) if self.cu_titlu else 0
			loc = self.h - 2 * int(4 * s) - rezerva
			self.pl = min(self.pl, max(1, int(loc / raport)))
		self.ph = int(self.pl * raport)
		self._pus = None
		if self.h != veche:
			self.lista.l.setItemHeight(self.h)

	def _text(self, pos, size, font, flags, text, **culori):
		"""Keep the drawing that fits; only the overflow moves to a scrollable line."""
		if not text:
			return MultiContentEntryText(pos=pos, size=size, font=font, flags=flags, text=text, **culori)
		f = self._fonturi[font]
		x, y = pos
		w, h = size
		limita = min(self.h, self.lista.instance.size().height())
		latime, inaltime = self._masura(f, font, text, w, h, flags)
		# calculateTextSize measures letters, without the space above them at valign top.
		nevoie = inaltime + (f.pointSize * 45 // 100 + 2 if flags & RT_VALIGN_TOP else 2)
		if text and (latime > w or nevoie > min(h, limita - y)):
			text = text.replace("\r", " ").replace("\n", " ")
			linie = fontRenderClass.getInstance().getLineHeight(f)
			h = max(int(linie + 1), (f.pointSize * 3 + 1) // 2) + max(2, int(4 * self.scara))
			# We do not shrink the poster: if the bottom title goes out of the widget, we overlay it on its base.
			nou_y = max(0, min(y, limita - h))
			if nou_y != y:
				culori.update(backcolor=C_PANOU, backcolor_sel=C_PANOU)
			y = nou_y
			flags = (flags & ~(RT_WRAP | RT_VALIGN_TOP)) | RT_VALIGN_CENTER
		return MultiContentEntryText(pos=(x, y), size=(w, h), font=font, flags=flags, text=text, **culori)

	def _intrare(self, t, cu_poza, progres=0.0):
		s = self.scara
		x0, y0 = int(4 * s), int(4 * s)
		px0 = (self.l - self.pl) // 2 if MT.marit() else x0
		# 0.7.8 (CR3, Ozgur 18.11.2026): the first element is True, not None. eListboxPythonMultiContent counts the entry with
		# None at the head as "unselectable", and moveSelection (LEFT/RIGHT between series episodes, HdsSerialPagina._muta)
		# returned on the spot; main screen rows moved with moveToIndex, that's why it worked there.
		e = [True,
			MultiContentEntryRectangle(pos=(0, 0), size=(self.l, self.h), backgroundColor=C_FOND,
				backgroundColorSelected=C_ALES),
			self._text(pos=(px0, y0), size=(self.pl, self.ph), font=1, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER | RT_WRAP,
				text=t.get("nume", ""), color=C_TEXT2, color_sel=C_TEXT, backcolor=C_PANOU, backcolor_sel=C_PANOU)]
		px = None
		if cu_poza and t.get("poza"):
			p = P.cere(t["poza"], self.pl, self.ph, "lat" if self.lat else "poster")
			if p:
				px = self._pixmap(p)
				if px:
					e.append(MultiContentEntryPixmapAlphaBlend(pos=(px0, y0), size=(self.pl, self.ph), png=px))
		if self.lat and t.get("sub"):
			# wide plate (Stitch drawing): title on the plate, below; under the plate remains "there are ... more".
			h = MT.inaltimeCod(int(40 * s))
			y = y0 + self.ph - (int(14 * s) + h if MT.marit() else int(54 * s))
			e.append(self._text(pos=(px0 + int(12 * s), y), size=(self.pl - int(24 * s), h),
				font=1, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=t.get("nume", ""), color=C_TEXT, color_sel=C_TEXT,
				backcolor=C_PANOU, backcolor_sel=C_PANOU))
		if progres > 0:
			e.append(MultiContentEntryProgress(pos=(px0, y0 + self.ph - int(8 * s)), size=(self.pl, int(8 * s)),
				percent=int(progres * 100), borderWidth=0, foreColor=C_VERDE if progres >= 1 else C_ALES,
				foreColorSelected=C_VERDE if progres >= 1 else C_ALES, backColor=0x000000, backColorSelected=0x000000))
		if self.cu_titlu:
			sub = t.get("sub") or ""
			# with the poster edge on either side: neighboring titles no longer stick into a single string (FSV, 15.11.2026); the
			# chosen one, if it doesn't fit, scrolls (horizontal list).
			e.append(self._text(pos=(x0, self.ph + 2 * y0 + int(4 * s)), size=(self.l - 2 * x0, self.h - self.ph - 2 * y0 - int(4 * s)),
				font=0, flags=RT_HALIGN_CENTER | RT_VALIGN_TOP | RT_WRAP, text=sub or t.get("nume", ""), color=C_TEXT2, color_sel=C_TEXT,
				backcolor=C_FOND, backcolor_sel=C_ALES))
		if progres >= 1:
			e.append(bifa(self, px0 + self.pl, y0))
		if px:
			del e[2]
			self.cuPoza.add(id(t))
		return e

	def rezerva(self):
		# Fill only the visible slots. No fake movie IDs, artwork requests or focus.
		count = max(1, self.lista.instance.size().width() // max(1, self.l))
		self.pune([{} for _ in range(count)], 0)

	def _gol(self):
		"""Entry outside the window: only the background, without text and without picture (not visible; the window passes the edges of the
		visible row). A row of 3.000 titles no longer requires 6.000 of text measurements at each key press."""
		return [True, self._fond]

	def pune(self, titluri, i, progres=None):
		semn = (titluri, len(titluri or ()), self.l, self.ph, progres)
		if titluri and self._pus is not None and titluri is self._pus[0] and semn[1:] == self._pus[1:]:
			# same row, already drawn (another job finished): only the location of the chosen one.
			if self.lista.getSelectionIndex() != i:
				self.lista.moveToIndex(min(i, len(self.date) - 1))
				self.fereastra(i)
			return
		self._pus = semn
		self.date = titluri or []
		self.progres = progres or (lambda t: 0.0)
		self.cuPoza = set()
		self._fond = MultiContentEntryRectangle(pos=(0, 0), size=(self.l, self.ph + 2 * int(4 * self.scara)), backgroundColor=C_FOND,
			backgroundColorSelected=C_ALES)
		self.incarcate = set(range(max(0, i - FEREASTRA), min(len(self.date), i + FEREASTRA + 1)))
		intrari = [None] * len(self.date)
		# those furthest from the chosen one first: pictures requested last are brought first (HdsVodPoze, queue with the newest first).
		for n in sorted(self.incarcate, key=lambda n: -abs(n - i)):
			intrari[n] = self._intrare(self.date[n], True, self.progres(self.date[n]))
		self.lista.setList([e if e is not None else self._gol() for e in intrari])
		if self.date:
			self.lista.moveToIndex(min(i, len(self.date) - 1))

	def fereastra(self, i, toate=False):
		"""Move window around i: those that enter become full, those that exit remain only with the background. all=True (new pictures
		arrived): only entries in the window that don't have the poster yet and whose poster is now ready are redone."""
		noi = set(range(max(0, i - FEREASTRA), min(len(self.date), i + FEREASTRA + 1)))
		de_facut = noi - self.incarcate
		if toate:
			# P.requests also for those that are not ready yet: a request out of the queue (full) is put again, the one next to the chosen one last.
			fel = "lat" if self.lat else "poster"
			for n in sorted(noi & self.incarcate, key=lambda n: -abs(n - i)):
				t = self.date[n]
				if t.get("poza") and id(t) not in self.cuPoza and P.cere(t["poza"], self.pl, self.ph, fel):
					de_facut.add(n)
		for n in self.incarcate - noi:
			if 0 <= n < len(self.date):
				self.cuPoza.discard(id(self.date[n]))
				self.lista.list[n] = self._gol()
				self.lista.l.invalidateEntry(n)
		for n in sorted(de_facut, key=lambda n: -abs(n - i)):
			if 0 <= n < len(self.date):
				self.lista.list[n] = self._intrare(self.date[n], True, self.progres(self.date[n]))
				self.lista.l.invalidateEntry(n)
		self.incarcate = noi


class HdsFilmeSeriale(Screen, FilmeGrila):
	def hdsTraducereEpg(self):
		if self.execing:
			self._info()

	skin = """
	<screen name="HdsFilmeSeriale" position="0,0" size="1920,1080" resolution="1920,1080" flags="wfNoBorder" backgroundColor="#000b1020" title="Filme și seriale">
		<widget name="fundal" position="0,0" size="1920,1080" scale="1" zPosition="0" />
		<widget name="cale" position="96,40" size="520,50" font="Bold;32" noWrap="1" foregroundColor="#00f2f4f8" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="surse" position="624,38" size="940,54" zPosition="2" listOrientation="horizontal" itemWidth="235" backgroundColor="#000b1020" scrollbarMode="showNever" />
		<widget name="sursa" position="96,92" size="1500,28" font="Regular;22" noWrap="1" foregroundColor="#00aeb9cc" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget source="global.CurrentTime" render="Label" position="1580,36" size="244,58" font="Bold;40" halign="right" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" zPosition="2">
			<convert type="ClockToText">Default</convert>
		</widget>
		<widget name="titlu" position="96,120" size="1500,72" font="Bold;56" noWrap="1" foregroundColor="#00f2f4f8" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="meta" position="96,196" size="1500,40" font="Regular;28" noWrap="1" foregroundColor="#00c9d2e3" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="descriere" position="96,240" size="1180,76" font="Regular;26" foregroundColor="#00c9d2e3" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="file" position="96,326" size="1512,56" zPosition="2" listOrientation="horizontal" itemWidth="216" backgroundColor="#000b1020" scrollbarMode="showNever" />
		<widget name="grila" position="88,206" size="1744,822" zPosition="2" listOrientation="grid" itemWidth="249" itemHeight="411" backgroundColor="#000b1020" scrollbarMode="showNever" />
		<widget name="drum" position="96,162" size="1160,36" font="Regular;25" noWrap="1" valign="center" foregroundColor="#00c9d2e3" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="numar" position="1564,162" size="260,36" font="Bold;27" noWrap="1" halign="right" valign="center" foregroundColor="#00f2f4f8" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="litera" position="860,460" size="200,200" font="Bold;130" halign="center" valign="center" foregroundColor="#00ffffff" backgroundColor="#00374ea1" zPosition="9" />
		<widget name="stare" position="1290,246" size="534,70" font="Regular;24" halign="right" foregroundColor="#00f1c40f" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="3" />
		<widget name="mesajGol" position="180,528" size="1560,100" font="Bold;36" foregroundColor="#00f2f4f8" backgroundColor="#000b1020" halign="center" valign="center" zPosition="4" />
		<widget name="configurare" position="590,650" size="740,80" font="Bold;30" foregroundColor="#00ffffff" backgroundColor="#00374ea1" halign="center" valign="center" zPosition="4" />
		<widget name="eticheta0" position="96,396" size="1500,38" font="Bold;28" foregroundColor="#00f2f4f8" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="rand0" position="88,438" size="1744,300" zPosition="2" listOrientation="horizontal" itemWidth="170" backgroundColor="#000b1020" scrollbarMode="showNever" />
		<widget name="eticheta1" position="96,744" size="1500,38" font="Bold;28" foregroundColor="#00f2f4f8" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="rand1" position="88,786" size="1744,244" zPosition="2" listOrientation="horizontal" itemWidth="170" backgroundColor="#000b1020" scrollbarMode="showNever" />
		<widget name="legenda" position="96,1034" size="1728,38" font="Regular;24" foregroundColor="#00aeb9cc" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="3" />	</screen>
	"""

	def __init__(self, session, sursa_id=None, tip=V.FILME):
		Screen.__init__(self, session)
		self._inceput = time.monotonic()
		self._masurat = set()
		self.setTitle(_("Filme și seriale"))
		self.surse = V.surse()
		# where it opens: the asked source, else the one used last, else the first that has movies (_urmatoareaSursa)
		ceruta = next((s for s in self.surse if s.id == sursa_id), None)
		folosita = next((s for s in self.surse if s.id == Z.ultimaSursa()), None) if ceruta is None else None
		self._folosita = folosita
		self._incercate = None if ceruta is not None else [s for s in self.surse if s is not folosita]
		if folosita is not None:
			self._incercate.insert(0, folosita)
		self.src = ceruta or (self._incercate[0] if self._incercate else None)
		self._prima = None           # where it comes back when none has movies: the first that does not answer, else the first tried
		self._primaTace = False
		self._legatura = None        # the source does not answer: {"de": first failure, "la": next try}
		self._motiv = ""             # why it gave nothing (wrong password...), in place of "no movies"
		self._desenSus = {}          # what the rows of sources and tabs show now
		self.grupa = self.src.grupa if self.src else V.GRUPE[0][0]
		self._server = None          # adding a server: {"type", "phase", "thread", "res", ...}
		self.fila = "acasa"          # the open tab
		self.file = []               # [(tab, request)] of the source, after the home page
		self._fileDe, self._cereFile = "", ""        # the source whose tabs were asked, and the work for them
		self.randuri = []
		self.ales = 0                # the chosen row; -1 = the tabs, -2 = the sources; in the grid 0 = the grid
		self.sus = 0                 # first visible row
		self._gen = -1
		self._detalii = {}           # (type, id) -> details (only the last few).
		self._lucrareDetalii = ""
		self._deDetaliat = None
		self._recente = {}           # type -> "Recently added" work (from file, then, if missing, the full list)
		self._categorii = {}         # type -> work for its categories
		self._miscat = False         # user navigated through rows (up, down, left, right) since opening the tab
		self._locAcasa = None        # where the person was on the home page: (row, {row: tile}), to come back there from the grid
		self["fundal"] = Pixmap()
		for n in ("file", "surse", "rand0", "rand1", "grila"):
			self[n] = MenuList([], content=eListboxPythonMultiContent)
		for n in ("sursa", "titlu", "meta", "descriere", "eticheta0", "eticheta1", "stare", "legenda", "mesajGol", "configurare", "drum", "numar", "litera"):
			self[n] = Label("")
		self["cale"] = Label(textCale())
		self._gol = False
		self._legenda = _("OK Deschide   ·   Verde Redă   ·   Galben Caută   ·   Albastru Favorite   ·   MENU Sursa   ·   EXIT Ieșire")
		self["legenda"].setText(self._legenda)
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions", "MenuActions"], {
			"ok": self._ok, "cancel": self._iesi, "red": self._iesi, "green": self._reda, "yellow": self._galben,
			"blue": self._favorit, "left": self._stanga, "right": self._dreapta, "up": self._sus, "down": self._jos,
			"menu": self._alegeSursa,
		}, -2)
		self["pagini"] = ActionMap(["ChannelSelectBaseActions", "NumberActions"], dict([("nextBouquet", lambda: self._paginaGrila(-1)),
			("prevBouquet", lambda: self._paginaGrila(1))] + [(c, lambda c=c: self._cifra(c)) for c in "1234567890"]), -2)
		self._ceas = eTimer()
		self._ceas.callback.append(self._pas)
		self._ceasDetalii = eTimer()
		self._ceasDetalii.callback.append(self._cereDetalii)
		self.onLayoutFinish.append(self._pregateste)
		self.onClose.append(self._inchide)

	# ------------------------------------------------------------ preparation

	def _pregateste(self):
		w = self["rand0"].instance.size().width()
		self.scara = w / 1744.0
		self._postereMari = V.activ("postere_mari")
		if self._postereMari:
			from enigma import eSize
			self["rand0"].instance.resize(eSize(w, int(540 * self.scara)))
			self["rand1"].hide()
			self["eticheta1"].hide()
		for n in ("rand0", "rand1"):
			self[n].instance.setSelectionEnable(False)
		self.desen = [_Postere(self["rand0"], int(170 * self.scara), int((540 if self._postereMari else 300) * self.scara), self.scara),
			_Postere(self["rand1"], int(170 * self.scara), int(300 * self.scara), self.scara)]
		self._formaRand = [None, None]
		f = self["file"].l
		f.setFont(0, MT.fontCod("Bold", int(28 * self.scara)))
		self._hFile = _inaltimeRand(self["file"], int(52 * self.scara))
		f.setItemHeight(self._hFile)
		g = self["surse"].l
		g.setFont(0, MT.fontCod("Bold", int(24 * self.scara)))
		self._hSurse = _inaltimeRand(self["surse"], int(50 * self.scara))
		g.setItemHeight(self._hSurse)
		self["litera"].hide()
		self._pregatesteGrila()
		self._surseRand()
		self._file()
		if self.src is None:
			self.ales = -2
			self._ceas.start(300, False)
			self._grupaGoala()
			self._arata()
			return
		self._acasa()
		self._masura("ecranul desenat")
		self._ceas.start(300, False)

	def _randSus(self, nume, chei, deschis, lat, spatiu, inaltime):
		"""A row of the top (sources, tabs): the open one always has a full background, whatever row the cursor is on."""
		if self._desenSus.get(nume) == (deschis, lat, chei):
			return
		self._desenSus[nume] = (deschis, lat, chei)
		cursor = self[nume].getSelectionIndex() if self[nume].list else 0
		self[nume].setList([[cheie, MultiContentEntryText(pos=(0, 0), size=(lat - spatiu, inaltime), font=0,
			flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text=_(text), color=C_TEXT if cheie == deschis else C_ETICHETA, color_sel=C_TEXT,
			backcolor=C_DESCHIS if cheie == deschis else C_FOND, backcolor_sel=C_ALES)] for cheie, text in chei])
		self[nume].moveToIndex(cursor)

	def _fileSursei(self):
		return [("acasa", None)] + (self.file or [(t, None) for t in (V.FILME, V.SERIALE)]) + [("cauta", None)]

	def _file(self):
		"""The tabs of the open source; the open one is marked (Search is only a key, it opens nothing of its own)."""
		s = self.scara
		file = [f for f, _c in self._fileSursei()]
		self._randSus("file", tuple((f, TEXT_FILE[f]) for f in file), self.fila, int(216 * s), int(10 * s), self._hFile)
		if self.ales != -1:
			self["file"].moveToIndex(file.index(self.fila) if self.fila in file else 0)
		self["file"].instance.setSelectionEnable(self.ales == -1)
		self._puneSursa()

	def _puneSursa(self):
		"""The name of the open source, under the path: servers have their own, accounts only when there are more."""
		src = self.src
		self["sursa"].setText(V.numeSursa(src) if src and (src.grupa in ("emby", "jellyfin") or len(V.surseGrupa(self.grupa, self.surse)) > 1)
			else "")

	def _surseRand(self):
		"""Top row: IPTV Provider / On disk / Emby / Jellyfin (UP from tab selects it, LEFT/RIGHT changes source)."""
		# Use the actual width: rounding four 235px items separately loses the last one at 720p.
		lat = self["surse"].instance.size().width() // len(V.GRUPE)
		self["surse"].instance.setItemWidth(lat)
		self._randSus("surse", V.GRUPE, self.grupa, lat, int(10 * self.scara), self._hSurse)
		self["surse"].moveToIndex(next((i for i, g in enumerate(V.GRUPE) if g[0] == self.grupa), 0))
		self["surse"].instance.setSelectionEnable(self.ales == -2)

	def _deschideSursa(self, src):
		"""Another source on the screen, without a key from the person (first opening)."""
		self.src, self.grupa = src, src.grupa
		self._detalii = {}
		self["stare"].setText("")
		self._surseRand()
		self._acasa()

	def _urmatoareaSursa(self, nu_raspunde=False):
		"""First opening, the source has nothing: the next one, until one has movies. The source used last stays when it only does
		not answer (it is asked again). With none that has movies, back to the one that did not answer, else to the first tried.
		-> True when another one opens."""
		if not self._incercate:
			return False
		sursa = self._incercate[0]
		if self._miscat or self.ales < 0 or (nu_raspunde and sursa is self._folosita):
			self._incercate = None
			return False
		if self._prima is None or nu_raspunde and not self._primaTace:
			self._prima, self._primaTace = sursa, nu_raspunde
		del self._incercate[0]
		if self._incercate:
			self._deschideSursa(self._incercate[0])
			return True
		self._incercate = None
		if self._prima is not sursa:
			self._deschideSursa(self._prima)
			return True
		return False

	def _schimbaGrupa(self):
		i = self["surse"].getSelectionIndex()
		grupa = V.GRUPE[i][0] if 0 <= i < len(V.GRUPE) else self.grupa
		if grupa == self.grupa and self.src is not None:
			return
		self._incercate = None
		self.grupa = grupa
		lista = V.surseGrupa(grupa, self.surse)
		self._renunta()
		self.src = lista[0] if lista else None
		self._detalii, self._locAcasa = {}, None
		self["stare"].setText("")
		self._surseRand()
		if self.src is None:
			self._grupaGoala()
		else:
			self._acasa()
		self.ales, self.sus = -2, 0
		self._arata()

	def _renunta(self):
		"""What the open page still waits for is no longer wanted."""
		for lucrare in [r.lucrare for r in self.randuri] + list(self._recente.values()) + list(self._categorii.values()):
			if lucrare:
				V.renunta(lucrare)
		self._recente, self._categorii = {}, {}

	def _grupaGoala(self):
		"""A source without an account or server: what the user needs to do, written on screen (for Emby/Jellyfin, OK starts adding)."""
		self._renunta()
		self.randuri, self.drum, self.fila, self.file = [], [], "acasa", []
		self._aratCaGrila(False)
		self._file()
		nume = dict(V.GRUPE).get(self.grupa, "")
		self["titlu"].setText(_(nume))
		self["meta"].setText("")
		if self.grupa == "disc":
			self["descriere"].setText("")
		elif self.grupa in ("emby", "jellyfin"):
			self["descriere"].setText(_(T_FARA_SERVER) % _(nume))
		else:
			self["descriere"].setText(_(V.E_FARA_SURSA))
		self._caleFundal = None
		self["fundal"].hide()

	def _acasa(self):
		"""The home page: local rows (no network) at once, then the recent ones and the categories, movies and series. "Recently added"
		comes from the file, on the spot; a row appears only when it has titles."""
		self._renunta()
		self._legatura, self._motiv = None, ""
		self.drum, self.fila = [], "acasa"
		if self._fileDe != self.src.id:
			self.file, self._fileDe = [], self.src.id
			self._cereFile = V.cere("file", self.src.id, V.FILME)
		self._aratCaGrila(False)
		self["legenda"].setText(self._legenda)
		self.randuri = self._randuriLocale()
		for tip in (V.FILME, V.SERIALE):
			if V.activ("recente") and not getattr(self.src, "fara_recente", False):   # 0.7.7 (FLM2): a playlist has no data
				self._recente[tip] = V.cere("recente", self.src.id, tip)
			self._categorii[tip] = V.cere("categorii", self.src.id, tip)
		self.ales, self.sus = -1 if self.ales == -1 else 0, 0
		self._miscat = False
		self._file()
		for r in self.randuri:
			self._laLocul(r)
		self._arata()
		if self._locAcasa:
			self._pas()                 # the answers are still kept: the rows are back at once

	def _tineLocul(self):
		"""The home page is left for the grid: the row and the tiles the person was on."""
		if not self.inGrila:
			def cheie(r):
				return r.fel, r.cat, r.tip
			self._locAcasa = (cheie(self.randuri[self.ales]) if 0 <= self.ales < len(self.randuri) else None, dict((cheie(r), r.i) for r in self.randuri if r.i))

	def _laLocul(self, r):
		"""A row came back on the home page: with its tile, and chosen if it was the chosen one."""
		if not self._locAcasa or self._miscat:
			return
		cheie = (r.fel, r.cat, r.tip)
		r.i = self._locAcasa[1].get(cheie, 0)
		if cheie == self._locAcasa[0] and self.ales >= 0:
			self.ales = self.sus = self.randuri.index(r)
			self._miscat, self._locAcasa = True, (None, self._locAcasa[1])

	def _randuriLocale(self):
		sid, rez = self.src.id, []
		cont = [self._dinPozitii(k, r) for k, r in Z.continua(sid)]
		if cont and not self.src.continuaPeServer:
			rez.append(_Rand("continua", _(T_CONTINUA), titluri=cont))
		fav = [self._dinPozitii(k, r) for k, r in Z.favorite(sid)]
		if fav:
			rez.append(_Rand("favorite", _(T_FAVORITE), titluri=fav))
		return rez

	def _puneRand(self, rand):
		"""A row in its place: search, continue, favorites, recently added, categories; movies before series. While the person has not
		walked through the rows the choice stays in the same place on the screen, afterwards on the same row."""
		def loc(r):
			return ORDINE.index("continua" if r.cat == "continua" else r.fel), r.tip == V.SERIALE
		i = sum(1 for r in self.randuri if loc(r) <= loc(rand))
		self.randuri.insert(i, rand)
		if self._miscat and self.ales >= i:
			self.ales += 1
			self.sus = max(0, self.ales)
		self._laLocul(rand)

	def _reincearca(self):
		"""The source did not answer: asked again, with everything on the screen as it is."""
		self._legatura["la"] = time.monotonic() + REIA_S
		for tip in (V.FILME, V.SERIALE):
			self._categorii[tip] = V.cere("categorii", self.src.id, tip)
			if V.activ("recente") and not getattr(self.src, "fara_recente", False) and not self._recente.get(tip):
				self._recente[tip] = V.cere("recente", self.src.id, tip)
		if not self.file:
			self._cereFile = V.cere("file", self.src.id, V.FILME)

	def _dinPozitii(self, k, r):
		"""A title from the positions or favorites file (no network)."""
		cheie = k.split("/", 1)[1] if "/" in k else k
		t = {"nume": r.get("nume") or cheie, "poza": r.get("fundal") or r.get("poza") or "", "k": k}
		if cheie.startswith("s"):
			t.update(id=cheie[1:], tip=V.SERIALE)
		elif r.get("serial"):
			# a started episode: the series opens, with the chosen episode
			t.update(id=r["serial"], tip=V.SERIALE, episod=cheie, nume=r.get("serial_nume") or t["nume"],
				sub=(_("S%s E%s") % (r.get("sezon", "?"), r.get("numar", "?"))) + "  " + _("mai sunt %s") % V.textDurata(max(0, r.get("d", 0) - r.get("p", 0))))
		else:
			t.update(id=cheie[1:].split(".")[0], tip=V.FILME, cheie=cheie)
			if r.get("d"):
				t["sub"] = _("mai sunt %s") % V.textDurata(max(0, r.get("d", 0) - r.get("p", 0)))
		return t

	# ------------------------------------------------------------ clock: finished works, new photos

	def _masura(self, ce):
		"""Opening times, once per step, in the interface log (requested test: how long the screen opening takes)."""
		if ce not in self._masurat:
			self._masurat.add(ce)
			print("[HdsFilmeSeriale] %s dupa %d ms" % (ce, (time.monotonic() - self._inceput) * 1000))

	def _pas(self):
		if self._server and self._server.get("gata"):
			self._serverPas()
		if self.src is None:
			return
		if self._cereFile:
			rez = V.rezultat(self._cereFile)
			if not rez.get("lucreaza"):
				self._cereFile = ""
				if rez.get("result"):
					self.file = [(f["id"], f["cerere"]) for f in rez["file"] if f["id"] in TEXT_FILE]
					self._file()
				else:
					self._fileDe = ""             # asked again with the home page
		if self.inGrila:
			self._pasLent()
			return
		schimbat = False
		if self._legatura and not any(self._categorii.values()) and time.monotonic() >= self._legatura["la"]:
			self._reincearca()
		for tip, lucrare in list(self._categorii.items()):
			rez = V.rezultat(lucrare) if lucrare else {"lucreaza": True}
			if rez.get("lucreaza"):
				continue
			self._categorii[tip] = ""
			self._masura("categoriile")
			if rez.get("result"):
				if self._legatura:
					self["stare"].setText("")
				self._legatura = None
				self._puneSursa()                   # the first answer can bring the server's own name
				for c in rez.get("categorii", []):
					nume = "%s  ·  %s" % (c["nume"], _(T_SERIALE)) if c["id"] == "continua" and tip == V.SERIALE else c["nume"]
					self._puneRand(_Rand("categorie", nume, cat=c["id"], tip=tip))
			elif self._urmatoareaSursa(True):
				return
			elif rez.get("trecator"):
				acum = time.monotonic()
				self._legatura = {"de": (self._legatura or {}).get("de", acum), "la": acum + REIA_S}
			else:
				self._legatura, self._motiv = None, _(rez.get("message") or V.E_NU_RASPUNDE)
			if self.randuri and (self._legatura or self._motiv):
				self["stare"].setText(self._motiv or self._textLegatura())    # favorites kept on the receiver are on the screen
			schimbat = True
		for tip, lucrare in list(self._recente.items()):
			rez = V.rezultat(lucrare) if lucrare else {"lucreaza": True}
			if rez.get("lucreaza"):
				continue
			self._recente[tip] = ""
			schimbat = True
			if rez.get("result") and rez.get("titluri"):
				self._masura("randul recente")
				self._puneRand(_Rand("recente", "%s  ·  %s" % (_(T_RECENTE), _(TEXT_FILE[tip])), titluri=self._cuToate(rez, tip), tip=tip))
			elif rez.get("aduce"):
				self._recente[tip] = rez["aduce"]      # file missing: full list is read in the background
		for r in list(self.randuri):
			if r.lucrare:
				rez = V.rezultat(r.lucrare)
				if rez.get("lucreaza"):
					if r.fel == "cautare" and rez.get("titluri") and len(rez["titluri"]) != len(r.titluri or []):
						r.titluri = rez["titluri"]
						schimbat = True
					continue
				r.lucrare = ""
				self._masura("randul " + r.fel)
				r.titluri = list(rez.get("titluri") or []) if rez.get("result") else []
				r.mesaj = "" if rez.get("result") else _(rez.get("message") or V.E_NU_RASPUNDE)
				if r.fel == "categorie" and r.titluri and r.cat != "continua":
					r.titluri.append(self._dalaToate(B.cerere(fel="titluri", tip=r.tip, **{"in": r.cat}), r.titlu, rez.get("total") or len(r.titluri)))
				elif not r.titluri and not r.mesaj and r.fel != "cautare":
					self._scoateRand(r)
				schimbat = True
		if self._lucrareDetalii:
			rez = V.rezultat(self._lucrareDetalii)
			if not rez.get("lucreaza"):
				self._lucrareDetalii = ""
				if rez.get("result"):
					d = rez["detalii"]
					self._detalii[(d["tip"], d["id"])] = d
					if len(self._detalii) > 30:
						self._detalii.pop(next(iter(self._detalii)))
					self._info()
		if schimbat:
			if self.randuri and self.randuri[0].fel == "cautare" and not any(r.lucrare for r in self.randuri if r.fel == "cautare"):
				self["stare"].setText("")
			self._arata()
			if self._gol and not self._legatura and not self._motiv:
				self._urmatoareaSursa()
			elif any(r.titluri for r in self.randuri):
				# this one has movies: it stays, and the next opening starts on it when the person chose it
				if self._incercate is None or self._folosita is None:
					Z.puneSursa(self.src.id)
				self._incercate = None
		elif P.generatie() != self._gen:
			self._gen = P.generatie()
			for n, d in enumerate(self.desen):
				r = self._randVazut(n)
				if r is not None and r.titluri:
					d.fereastra(r.i, toate=True)
			self._fundal()

	def _scoateRand(self, r):
		"""A row without titles leaves the home page; the choice stays on the row it was on."""
		i = self.randuri.index(r)
		self.randuri.remove(r)
		if self.ales > i:
			self.ales -= 1
		self.ales = min(self.ales, max(0, len(self.randuri) - 1)) if self.ales >= 0 else self.ales
		self.sus = max(0, self.ales)

	def _dalaToate(self, c, titlu, total):
		"""The last tile of a row: all the titles, in the grid."""
		return {"nume": _(T_TOATE) % numar(total), "toate": c, "titlu": titlu}

	def _cuToate(self, rez, tip):
		"""Recently added: its last tile is the whole library, the newest first, when the source knows how many there are."""
		return list(rez["titluri"]) + ([self._dalaToate(B.cerere(fel="titluri", tip=tip, sort="adaugate"), _(TEXT_FILE[tip]), rez["total"])]
			if rez.get("total") else [])



	# ------------------------------------------------------------ drawing

	def _randVazut(self, n):
		i = self.sus + n
		return self.randuri[i] if 0 <= i < len(self.randuri) else None

	def _cereRand(self, r):
		if r.titluri is None and not r.lucrare and r.fel == "categorie":
			r.lucrare = V.cere("randacasa", self.src.id, r.tip, r.cat)

	def _progres(self, t):
		if t.get("vazut"):
			return 1.0
		k = t.get("k") or (Z.cheie(self.src.id, t["cheie"]) if t.get("cheie") else "")
		return max(Z.progres(k) if k else 0.0, t.get("parte") or 0.0)

	def _stareCatalog(self):
		# A category that has not been opened yet is not an empty catalog.
		loading = not self.randuri and any(list(self._categorii.values()) + list(self._recente.values())) and not self._legatura
		self._gol = not loading and not any(r.titluri is None or r.titluri or r.lucrare or r.fel == "cautare"
			for r in self.randuri)
		if self._gol:
			legend = _("SUS Alege sursa sau fila   ·   MENU Configurează sursa   ·   EXIT Ieșire")
			server = self.grupa in ("emby", "jellyfin")
			nume = _(dict(V.GRUPE).get(self.grupa, ""))
			if self.src is None:
				legend = _("Stânga și dreapta Alegi sursa   ·   MENU Toate sursele   ·   EXIT Ieșire")
				msg = _(T_NICIUN_SERVER) % nume if server else _(T_NICIUN_IPTV)
			elif self._legatura:
				msg = self._textLegatura()
			elif self._motiv or self.randuri and self.randuri[0].mesaj:
				msg = self._motiv or self.randuri[0].mesaj
			elif self.grupa == "disc":
				msg = _(T_FARA_FILME_DISC)
			else:
				msg = _(T_FARA_FILME) % V.numeSursa(self.src)
			self["legenda"].setText(legend)
			self["mesajGol"].setText(msg)
			buton = _(T_CONFIGUREAZA_SERVER) % nume if server else _(T_CONFIGUREAZA_IPTV if self.grupa == "iptv" else T_CONFIGUREAZA_DISC)
			self["configurare"].setText(("MENU" if self.ales == -1 else "OK") + "   " + buton)
			self["mesajGol"].show()
			self["configurare"].show()
		else:
			self["legenda"].setText(self._legenda)
			self["mesajGol"].hide()
			self["configurare"].hide()
		return loading

	def _arataSus(self):
		"""Only where the cursor is: on the sources, on the tabs or below."""
		self["file"].instance.setSelectionEnable(self.ales == -1)
		self["surse"].instance.setSelectionEnable(self.ales == -2)
		if self.inGrila:
			self["grila"].instance.setSelectionEnable(self.ales >= 0 and bool(self.grila.total))

	def _arata(self):
		if self.inGrila:
			self._arataSus()
			return
		for n in range(2):
			r = self._randVazut(n)
			if r is not None:
				self._cereRand(r)
		r2 = self._randVazut(2)
		if r2 is not None:
			self._cereRand(r2)
		loading = self._stareCatalog()
		for n, d in enumerate(self.desen):
			if n and getattr(self, "_postereMari", False):
				continue
			r = self._randVazut(n)
			pending = loading or (r is not None and not r.titluri and bool(r.lucrare))
			label = r.titlu if r else (self._textIncarca() if loading and n == 0 else "")
			self["eticheta%d" % n].setText("" if self._gol else label)
			self._forma(n, d, r is not None and r.fel == "continua")
			if pending:
				d.rezerva()
			elif self._gol or r is None:
				d.pune([], 0)
			elif not r.titluri:
				d.pune([{"nume": r.mesaj or _(T_GOL)}], 0)
			else:
				d.pune(r.titluri, r.i, self._progres if r.fel in ("continua", "favorite", "recente", "categorie", "cautare") else None)
			self["rand%d" % n].instance.setSelectionEnable(not pending and self.ales >= 0 and self.sus + n == self.ales)
		self._arataSus()
		if self.src is not None:
			self._info()

	def _textLegatura(self):
		lung = time.monotonic() - self._legatura["de"] > CONECTARE_S
		return _(T_NU_RASPUNDE if lung else T_MA_CONECTEZ) % V.numeSursa(self.src)

	def _textIncarca(self):
		return _(T_INCARCA) if self.src is None or self.grupa == "disc" else _(T_MA_CONECTEZ) % V.numeSursa(self.src)

	def _forma(self, n, d, lat):
		"""Wide tiles for "Continue watching", tall posters otherwise: element width changes on the spot."""
		if self._formaRand[n] == lat:
			return
		self._formaRand[n] = lat
		s = self.scara
		d.lat = lat
		d.l = int((300 if lat else 1744 / 6 if getattr(self, "_postereMari", False) else 170) * s)
		d._marimi()
		self["rand%d" % n].instance.setItemWidth(d.l)

	def _dalaAleasa(self):
		"""What the cursor is on, on the home page: a title or the tile "All"."""
		r = self.randuri[self.ales] if 0 <= self.ales < len(self.randuri) else None
		return r.titluri[r.i] if r is not None and r.titluri and 0 <= r.i < len(r.titluri) else None

	def _titluAles(self):
		if self.inGrila:
			t = self._titluGrila()
			return t if t and t.get("id") and not t.get("dosar") else None
		t = self._dalaAleasa()
		if t is None or "id" not in t:
			return None
		t.setdefault("tip", self.randuri[self.ales].tip or V.FILME)
		return t

	def _info(self):
		t = self._titluAles()
		if t is None:
			dala = self._dalaAleasa()
			self["titlu"].setText(dala["titlu"] if dala and dala.get("toate") else _("Filme și seriale"))
			self["meta"].setText("")
			self["descriere"].setText("")
			self._fundal()
			return
		d = self._detalii.get((t["tip"], t["id"]))
		self["titlu"].setText((d or {}).get("nume") or t["nume"])
		self["meta"].setText(randMeta(d) if d else "  ·  ".join(x for x in (t.get("an", ""), textNota(t.get("nota", ""))) if x))
		self["descriere"].setText(V.descriereTradusa((d or {}).get("descriere") or "", self)[0])
		if d is None:
			self._deDetaliat = t
			self._ceasDetalii.start(500, True)       # only after the user stops on the title
		self._fundal()

	def _cereDetalii(self):
		t = self._deDetaliat
		if t is not None and t is self._titluAles():
			if self._lucrareDetalii:
				V.renunta(self._lucrareDetalii)
			self._lucrareDetalii = V.cere("detalii", self.src.id, t["tip"], t["id"])

	def _fundal(self):
		t = self._titluAles()
		d = self._detalii.get((t["tip"], t["id"])) if t else None
		adresa = (d or {}).get("fundal") or (d or {}).get("poster") or ""
		cale = P.cere(adresa, 960, 540, "fundal") if adresa else ""
		if cale != getattr(self, "_caleFundal", None):
			self._caleFundal = cale
			px = LoadPixmap(cale) if cale else None
			if px:
				self["fundal"].instance.setPixmap(px)
				self["fundal"].show()
			else:
				if cale:
					P.lipsa(cale)
					self._caleFundal = None
				self["fundal"].hide()

	# ------------------------------------------------------------ keys

	def hdsGestMouse(self, fel, x=None, y=None, clicuri=1, pasi=0, **kwargs):
		"""Use the visible horizontal page and the same actions as the remote."""
		result = {"facut": "nimic", "ecran": self.__class__.__name__}
		if fel == "rotita" and self.inGrila:
			if self.ales < 0:
				self.ales = 0
				self._arataSus()
			for _i in range(min(abs(int(pasi)), 6)):
				if pasi > 0 or self["grila"].getSelectionIndex() >= 7:
					self._mutaGrila("moveDown" if pasi > 0 else "moveUp")
			return dict(result, facut="derulare", lista="grila", rand=self["grila"].getSelectionIndex())
		if fel == "rotita":
			# MOU1512A: over a visible row of posters the wheel moves along that row (then to the next row);
			# elsewhere it moves between the rows (TRN1612B).
			for name in ("rand0", "rand1") if x is not None and y is not None else ():
				if name == "rand1" and self._postereMari:
					continue
				inst = self[name].instance
				pos, size = inst.getAbsolutePosition(), inst.size()
				if not (0 <= x - pos.x() < size.width() and 0 <= y - pos.y() < size.height()):
					continue
				n = int(name[-1])
				row = self._randVazut(n)
				if not row or not row.titluri:
					break
				if self.ales != self.sus + n:
					self.ales, self._miscat = self.sus + n, True
					self._arata()
				for _ in range(min(abs(int(pasi)), 12)):
					self._rotitaPostere(1 if pasi > 0 else -1)
				result.update(facut="derulare", lista=name, rand=self.ales)
				return result
			for _ in range(min(abs(pasi), 5)):
				(self._jos if pasi > 0 else self._sus)()
			result["facut"] = "derulare"
			return result
		if fel not in ("clic", "dublu") or x is None or y is None:
			return None
		for name in ("configurare", "surse", "file", "grila", "rand0", "rand1"):
			if (name == "configurare" and not self._gol) or (name == "rand1" and self._postereMari) or \
					(name.startswith("rand") or name == "configurare") == self.inGrila and name not in ("surse", "file") or name == "grila" and not self.inGrila:
				continue
			inst = self[name].instance
			pos, size = inst.getAbsolutePosition(), inst.size()
			dx = x - pos.x()
			if not (0 <= dx < size.width() and 0 <= y - pos.y() < size.height()):
				continue
			if name == "configurare":
				self._configureazaGrupa()
				result["facut"] = "ok"
				return result
			width = inst.getItemWidth()
			if width <= 0 or dx // width >= inst.getItemsPerPage():
				return result
			index = inst.getTopIndex() + dx // width
			if name == "grila":
				index += (y - pos.y()) // self.desenGrila.h * (size.width() // width)
				if index >= (self.grila.total or 0):
					return result
				ales = self.ales >= 0 and self["grila"].getSelectionIndex() == index
				self.ales = 0
				self._arataSus()
				self._mergi(index)
				if ales or fel == "dublu" or clicuri >= 2:
					self._ok()
					return dict(result, facut="ok", lista=name, rand=index)
				return dict(result, facut="selectie", lista=name, rand=index)
			if name == "surse" and index < len(V.GRUPE):
				self.ales, self.sus = -2, 0
				self[name].moveToIndex(index)
				self._schimbaGrupa()
				self._arata()
			elif name == "file" and self.src and index < len(self._fileSursei()):
				self.ales, self.sus = -1, 0
				self[name].moveToIndex(index)
				if index == len(self._fileSursei()) - 1:
					self._cauta()
				else:
					self._schimbaFila()
				self._arata()
			elif name in ("rand0", "rand1"):
				n = int(name[-1])
				row = self._randVazut(n)
				if not row or not row.titluri or index >= len(row.titluri):
					return result
				selected = self.ales == self.sus + n and row.i == index
				self.ales, row.i, self._miscat = self.sus + n, index, True
				self._arata()
				if selected or fel == "dublu" or clicuri >= 2:
					self._ok()
					result["facut"] = "ok"
					return result
			else:
				return result
			result.update(facut="selectie", lista=name, rand=index)
			return result
		return result

	def _rotitaPostere(self, pas):
		if not 0 <= self.ales < len(self.randuri):
			return
		rand = self.randuri[self.ales]
		if rand.titluri and 0 <= rand.i + pas < len(rand.titluri):
			self._muta(pas)
			return
		r = self.ales + pas
		while 0 <= r < len(self.randuri):
			if self.randuri[r].titluri:
				self.ales = self.sus = r
				self.randuri[r].i = 0 if pas > 0 else len(self.randuri[r].titluri) - 1
				self._miscat = True
				self._arata()
				return
			r += pas

	def _stanga(self):
		if self.ales == -2:
			self["surse"].instance.moveSelection(self["surse"].instance.moveLeft)
			self._schimbaGrupa()
			return
		if self.ales < 0:
			self["file"].instance.moveSelection(self["file"].instance.moveLeft)
			self._schimbaFila()
			return
		if self.inGrila:
			self._mutaGrila("moveLeft")
			return
		self._muta(-1)

	def _dreapta(self):
		if self.ales == -2:
			self["surse"].instance.moveSelection(self["surse"].instance.moveRight)
			self._schimbaGrupa()
			return
		if self.ales < 0:
			self["file"].instance.moveSelection(self["file"].instance.moveRight)
			self._schimbaFila()
			return
		if self.inGrila:
			self._mutaGrila("moveRight")
			return
		self._muta(1)

	def _muta(self, pas):
		r = self.randuri[self.ales] if 0 <= self.ales < len(self.randuri) else None
		if not r or not r.titluri:
			return
		self._miscat = True
		r.i = max(0, min(len(r.titluri) - 1, r.i + pas))
		n = self.ales - self.sus
		self["rand%d" % n].moveToIndex(r.i)
		self.desen[n].fereastra(r.i)
		self._info()

	def _schimbaFila(self):
		"""LEFT and RIGHT on the tabs open them at once; Search opens with OK."""
		file = self._fileSursei()
		i = self["file"].getSelectionIndex()
		fila, c = file[i] if 0 <= i < len(file) else file[0]
		if fila == self.fila or fila == "cauta":
			return
		self._incercate = None
		if fila == "acasa":
			self._acasa()
			return
		self._tineLocul()
		self._renunta()
		self.fila = fila
		self._file()
		self._deschideGrila(c or B.cerere(fel="titluri" if self.grupa != "iptv" else "categorii", tip=fila), _(TEXT_FILE[fila]))

	def _galben(self):
		if self.inGrila:
			self._sortare()
		else:
			self._cauta()

	def _sus(self):
		if self.inGrila and self.ales >= 0:
			self._mutaGrila("moveUp")
			return
		if self.ales < 0:
			if self.ales == -1:
				self.ales = -2
				self._arata()
			return
		self.ales -= 1
		self.sus = max(0, self.ales)
		self._miscat = True
		self._arata()

	def _jos(self):
		if self.src is None:
			return
		if self.inGrila:
			if self.ales >= 0:
				self._mutaGrila("moveDown")
			else:
				self.ales = -1 if self.ales == -2 else 0 if self.grila.total else -1
				self._arataSus()
			return
		if self.ales + 1 >= len(self.randuri) and not (self.ales == -1 and self._gol):
			return
		self.ales += 1
		self.sus = max(0, self.ales)    # the selected row stays at the top, like in media libraries; the next one is visible below
		self._miscat = True
		self._arata()

	def _ok(self):
		if self.ales == -2 or self.src is None:
			if self._gol or self.src is None:
				self._configureazaGrupa()
			else:
				self.ales = 0 if self.randuri else -1
				self._arata()
			return
		if self.ales < 0:
			if self["file"].getSelectionIndex() == len(self._fileSursei()) - 1:
				self._cauta()
			elif not self.inGrila or self.grila.total:
				self.ales = 0
				self._arata()
			return
		if self.inGrila:
			self._okGrila()
			return
		if self._gol:
			self._configureazaGrupa()
			return
		dala = self._dalaAleasa()
		if dala and dala.get("toate"):
			self._deschideToate(dala)
			return
		t = self._titluAles()
		if t is not None:
			self._deschidePagina(t)

	def _deschideToate(self, dala):
		"""The tile "All" of a row: the grid, under the tab of its kind."""
		c = dala["toate"]
		self._tineLocul()
		self._renunta()
		self._incercate = None
		self.fila = c.get("tip") or V.FILME
		self._file()
		self._deschideGrila(c, dala["titlu"])

	def _deschidePagina(self, t):
		self._incercate = None
		Z.puneSursa(self.src.id)
		if t["tip"] == V.SERIALE:
			self.session.openWithCallback(self._dupaPagina, HdsSerialPagina, self.src, t)
		else:
			self.session.openWithCallback(self._dupaPagina, HdsFilmPagina, self.src, t, self._detalii.get((V.FILME, t["id"])))

	def _dupaPagina(self, *a):
		# positions and favorites could have changed: local rows are rebuilt, network ones remain (with the selected title)
		if self.src is None:
			return
		if self.inGrila:
			self._dupaPaginaGrila()
			return
		ales = self.randuri[self.ales] if 0 <= self.ales < len(self.randuri) else None
		locale = self._randuriLocale()
		cautari = [r for r in self.randuri if r.fel == "cautare"]
		restul = [r for r in self.randuri if r.fel not in ("continua", "favorite", "cautare")]
		self.randuri = cautari + locale + restul
		if ales is not None and ales in self.randuri:
			self.ales = self.randuri.index(ales)
		elif ales is not None:
			gasit = [i for i, r in enumerate(self.randuri) if r.fel == ales.fel]
			self.ales = gasit[0] if gasit else 0
			if gasit:
				self.randuri[self.ales].i = min(ales.i, max(0, len(self.randuri[self.ales].titluri or []) - 1))
		self.ales = max(0 if self.ales >= 0 else self.ales, min(self.ales, len(self.randuri) - 1))
		self.sus = max(0, self.ales)
		for d in self.desen:
			d._pus = None               # title progress could have changed in the kept rows as well
		self._arata()

	def _reda(self):
		if self.src is None:
			return
		t = self._titluAles()
		if t is None:
			return
		if t["tip"] == V.SERIALE:
			self._ok()
			return
		cheie = t.get("cheie")
		if cheie:
			reda(self.session, self.src, cheie, {"nume": t["nume"], "poza": t.get("poza", ""), "tip": V.FILME},
				pozitieTitlu(self.src, Z.cheie(self.src.id, cheie)), self._dupaPagina)

	def _cauta(self):
		if self.src is None:
			return
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		self.session.openWithCallback(self._dupaCautare, VirtualKeyBoard, title=_("Caută filme și seriale"), text="")

	def _dupaCautare(self, text=None):
		text = (text or "").strip()[:80]
		if not text:
			return
		if self.inGrila:
			self._acasa()
		self.randuri = [r for r in self.randuri if r.fel != "cautare"]
		noi = []
		for tip in (V.FILME, V.SERIALE):
			r = _Rand("cautare", _(T_REZULTATE) % text + "  ·  " + (_("Filme") if tip == V.FILME else _("Seriale")), titluri=[], tip=tip)
			r.lucrare = V.cere("cauta", self.src.id, tip, text)
			noi.append(r)
		self.randuri = noi + self.randuri
		self.ales, self.sus = 0, 0
		self["stare"].setText(_("Caut în tot catalogul; rezultatele apar pe măsură ce le găsesc."))
		self._arata()

	def _favorit(self):
		if self.src is None:
			return
		t = self._titluAles()
		if t is None:
			return
		if t["tip"] == V.SERIALE:
			k = Z.cheie(self.src.id, "s" + t["id"])
		else:
			k = Z.cheie(self.src.id, t.get("cheie") or "")
		acum = Z.comutaFavorit(k, {"nume": t["nume"], "poza": t.get("poza", ""), "tip": t["tip"]})
		self._spune(_("Adăugat la favorite.") if acum else _("Scos de la favorite."))
		if not self.inGrila or self.drum[-1]["c"].get("favorite"):
			self._dupaPagina()

	def _configureaza(self):
		from Screens.ChoiceBox import ChoiceBox
		options = [(_(name), group) for group, name in V.GRUPE]
		if self.src and self.grupa == "disc":
			options.append((_(T_CAUTA_DIN_NOU), "rescan"))
		self.session.openWithCallback(self._configurareAleasa, ChoiceBox, title=_(T_CONFIGUREAZA), list=options)

	def _configureazaGrupa(self):
		"""The button under the message: straight to the settings of the open source."""
		self._configurareAleasa((None, self.grupa))

	def _configurareAleasa(self, choice=None):
		if not choice:
			return
		self._incercate = None
		group = choice[1]
		if group == "rescan":
			self._sursaAleasa((None, "disc"))
			return
		self["surse"].moveToIndex(next(i for i, g in enumerate(V.GRUPE) if g[0] == group))
		self._schimbaGrupa()
		if group == "disc":
			from Screens.HdsMontareDiscuri import HdsMontareDiscuri
			self.session.openWithCallback(self._dupaMontare, HdsMontareDiscuri)
		elif group == "iptv":
			from Screens.IptvSetup import IptvAlege
			self.session.openWithCallback(self._iptvFel, IptvAlege)
		elif self.src:
			self._optiuniSursa()
		else:
			self._adaugaServer(group)

	def _dupaMontare(self, *args):
		if self.src:
			self._sursaAleasa((None, "disc"))
		else:
			self._reiaSursele()

	def _alegeSursa(self):
		if self._gol:
			self._configureaza()
		else:
			self._optiuniSursa()

	def _optiuniSursa(self):
		lista = [(s.nume, s) for s in V.surseGrupa(self.grupa, self.surse)] if len(V.surseGrupa(self.grupa, self.surse)) > 1 else []
		nume = _(dict(V.GRUPE).get(self.grupa, ""))
		if self.grupa in ("emby", "jellyfin"):
			lista.append((_(T_ADAUGA_SERVER) % nume, "adauga"))
			if self.src is not None:
				lista.append((_("Datele de acces: %s") % " / ".join(self.src.s.get(k, "") for k in ("utilizator", "parola", "jeton")), "date"))
				lista.append((_(T_SCHIMBA_SERVER), "schimba"))
				lista.append((_(T_SCOATE_SERVER) % self.src.nume, "scoate"))
		elif self.grupa == "disc" and self.src is not None:
			lista.append((_(T_CAUTA_DIN_NOU), "disc"))
		if not lista:
			return
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(self._sursaAleasa, ChoiceBox, title=_(T_SURSA), list=lista)

	def _sursaAleasa(self, ales=None):
		if not ales:
			return
		if ales[1] == "adauga":
			self._adaugaServer(self.grupa)
		elif ales[1] == "date":
			from Screens.TextBox import TextBox
			self.session.open(TextBox, text="\n".join(self.src.s.get(k, "") for k in ("utilizator", "parola", "jeton")), title=_("Datele de acces"))
		elif ales[1] == "schimba":
			# same address, username and password entered again (new login replaces the old server if it works)
			self._server = {"fel": self.grupa, "faza": "caut", "vechi": self.src.id, "utilizator": self.src.s.get("utilizator", ""), "parola": self.src.s.get("parola", "")}
			self._serverAdresa(self.src.adresa)
		elif ales[1] == "scoate":
			from Components import HdsVodServere
			HdsVodServere.scoate(self.src.id)
			self._reiaSursele()
		elif ales[1] == "disc":
			# index is rebuilt on the worker thread, at the request of categories (screen does not wait)
			self["stare"].setText("")
			self.src._index = None
			self._fileDe = ""
			V.golesteMemoria()
			V.uitaPagini(self.src.id)
			self._acasa()
		elif ales[1] is not self.src:
			self.src = ales[1]
			self._incercate = None
			self._file()
			self._acasa()

	def _reiaSursele(self, sid=None):
		self.surse = V.surse()
		lista = V.surseGrupa(self.grupa, self.surse)
		self.src = next((x for x in lista if x.id == sid), lista[0] if lista else None)
		self._incercate = None
		self._file()
		if self.src is None:
			self._grupaGoala()
		else:
			self._acasa()
		self._arata()

	def _iptvFel(self, fel=None):
		if not fel:
			return
		from Screens.IptvSetup import IptvDateAcces, IptvSetup
		if fel == "demo":
			self.session.openWithCallback(self._iptvInchis, IptvSetup)
		else:
			self.session.openWithCallback(self._iptvInchis, IptvDateAcces, fel)

	def _iptvInchis(self, *args):
		self._reiaSursele()

	# ------------------------------------------------------------ adding the Emby / Jellyfin server

	def _inFundal(self, functie, *argumente):
		import threading
		self._server["gata"] = False

		def lucru():
			try:
				self._server["rez"] = functie(*argumente)
			except Exception as e:
				print("[HdsFilmeSeriale] server: %s" % type(e).__name__)
				self._server["rez"] = None
			self._server["gata"] = True
		fir = threading.Thread(target=lucru, name="HdsVodServer")
		fir.daemon = True
		fir.start()

	def _adaugaServer(self, fel):
		"""'Keep it simple' rule: server searches for itself on the network (UDP 7359); user only enters username and password."""
		from Components import HdsVodServere
		nume = HdsVodServere.NUME_FEL[fel]
		self._server = {"fel": fel, "faza": "caut"}
		self["stare"].setText(_(T_CAUT_SERVER) % nume)
		self._inFundal(HdsVodServere.descopera, 2.0, (fel,))

	def _serverPas(self):
		from Components import HdsVodServere
		from Screens.ChoiceBox import ChoiceBox
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		srv = self._server
		srv["gata"] = None
		nume = HdsVodServere.NUME_FEL[srv["fel"]]
		if srv["faza"] == "caut":
			self["stare"].setText("")
			gasite = srv.get("rez") or []
			if len(gasite) == 1:
				self._serverAles((gasite[0]["nume"], gasite[0]["adresa"]))
				return
			lista = [("%s  ·  %s" % (g["nume"], g["adresa"].split("://", 1)[-1]), g["adresa"]) for g in gasite]
			lista.append((_(T_SCRIU_ADRESA), ""))
			self.session.openWithCallback(self._serverAles, ChoiceBox, title=_(T_CAUT_SERVER) % nume, list=lista)
		elif srv["faza"] == "despre":
			d = srv.get("rez")
			self["stare"].setText("" if d else _(HdsVodServere.E_SERVER))
			if not d:
				self._server = None
				return
			srv["nume"] = HdsVodServere.numeAfisat(d["nume"], srv["adresa"])
			srv["fara_parola"] = [n for n, cu_parola in d["utilizatori"] if not cu_parola]
			if not d["utilizatori"]:
				self._serverScrieUtilizator()
				return
			lista = [(n, n) for n, _parola in d["utilizatori"]] + [(_(T_ALT_UTILIZATOR), "")]
			alesul = next((i for i, x in enumerate(lista) if x[1] and x[1] == srv.get("utilizator")), 0)
			self.session.openWithCallback(self._serverUtilizatorAles, ChoiceBox, title=_(T_UTILIZATOR) % srv["nume"], list=lista,
				selection=alesul)
		elif srv["faza"] == "leg":
			ok, mesaj, sid = srv.get("rez") or (False, HdsVodServere.E_SERVER, "")
			self._server = None
			if ok:
				if srv.get("vechi") and srv["vechi"] != sid:
					HdsVodServere.scoate(srv["vechi"])          # another user on the same server: the old one logs out
				self["stare"].setText(_(T_LEGAT) % srv.get("nume", nume))
				self._reiaSursele(sid)
			else:
				self["stare"].setText(_(mesaj))

	def _serverAles(self, ales=None):
		from Components import HdsVodServere
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		if not ales or self._server is None:
			self._server = None
			return
		nume = HdsVodServere.NUME_FEL[self._server["fel"]]
		if not ales[1]:
			self.session.openWithCallback(self._serverAdresa, VirtualKeyBoard, title=_(T_ADRESA) % nume, text="")
			return
		self._serverAdresa(ales[1])

	def _serverAdresa(self, adresa=None):
		from Components import HdsVodServere
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		if not adresa or self._server is None:
			self._server = None
			return
		if not HdsVodServere.adresaBuna(adresa):
			self["stare"].setText(_(HdsVodServere.E_ADRESA))
			self._server = None
			return
		self._server["adresa"] = adresa
		# the server says its name and, when it publishes them, its users: the person sees where they sign in and picks the name
		self._server["faza"] = "despre"
		self["stare"].setText(_(T_MA_UIT))
		self._inFundal(HdsVodServere.despre, adresa)

	def _serverScrieUtilizator(self):
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		self.session.openWithCallback(self._serverUtilizator, VirtualKeyBoard, title=_(T_UTILIZATOR) % self._server["nume"],
			text=self._server.get("utilizator", ""))

	def _serverUtilizatorAles(self, ales=None):
		if not ales or self._server is None:
			self._server = None
			return
		if not ales[1]:
			self._server["utilizator"] = ""
			self._serverScrieUtilizator()
		else:
			self._serverUtilizator(ales[1])

	def _serverUtilizator(self, utilizator=None):
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		if not utilizator or self._server is None:
			self._server = None
			return
		utilizator = utilizator.strip()
		if utilizator != self._server.get("utilizator"):
			self._server["parola"] = ""
		self._server["utilizator"] = utilizator
		if utilizator in self._server["fara_parola"]:
			self._serverParola("")
			return
		self.session.openWithCallback(self._serverParola, VirtualKeyBoard, title=_(T_PAROLA) % (utilizator, self._server["nume"]),
			text=self._server.get("parola", ""))

	def _serverParola(self, parola=None):
		from Components import HdsVodServere
		if parola is None or self._server is None:
			self._server = None
			return
		srv = self._server
		srv["faza"] = "leg"
		self["stare"].setText(_(T_MA_LEG))
		self._inFundal(HdsVodServere.adauga, srv["fel"], srv["adresa"], srv["utilizator"], parola)

	def hdsInchideTot(self):
		"""A channel was started from elsewhere (Components/HdsLaCanal.py): the screen closes from any depth of the library."""
		self.close()

	def _iesi(self):
		if self.inGrila:
			self._iesiGrila()
			return
		if self.ales >= 0 and any(r.fel == "cautare" for r in self.randuri):
			for r in self.randuri:
				if r.fel == "cautare" and r.lucrare:
					V.renunta(r.lucrare)
			self.randuri = [r for r in self.randuri if r.fel != "cautare"]
			self.ales, self.sus = 0, 0
			self["stare"].setText("")
			self._arata()
			return
		self.close()

	def _inchide(self):
		self._ceas.stop()
		self._ceasGrila.stop()
		self.desenGrila.uita()
		self._ceasDetalii.stop()
		P.uita()
		Z.scrie()
		_Postere.uita()


def deschide(session, **kwargs):
	""""Movies and series" card in Apps (Components/HdsAplicatii.MAGAZIN_IMAGINE, 0.7.8 CR3, Eduard 18.11.2026 16:25)."""
	return session.open(HdsFilmeSeriale)


class HdsFilmPagina(Screen):
	def hdsTraducereEpg(self):
		if self.execing:
			self["descriere"].setText(V.descriereTradusa((self.d or {}).get("descriere", ""), self)[0])

	skin = """
	<screen name="HdsFilmPagina" position="0,0" size="1920,1080" resolution="1920,1080" flags="wfNoBorder" backgroundColor="#000b1020" title="Film">
		<widget name="fundal" position="0,0" size="1920,1080" scale="1" zPosition="0" />
		<widget name="cale" position="96,40" size="900,50" font="Bold;32" noWrap="1" foregroundColor="#00f2f4f8" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget source="global.CurrentTime" render="Label" position="1580,36" size="244,58" font="Bold;40" halign="right" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" zPosition="2">
			<convert type="ClockToText">Default</convert>
		</widget>
		<widget name="poster" position="96,330" size="260,390" zPosition="2" />
		<widget name="titlu" position="396,250" size="1430,76" font="Bold;56" noWrap="1" foregroundColor="#00f2f4f8" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="meta" position="396,330" size="1430,42" font="Regular;30" noWrap="1" foregroundColor="#00c9d2e3" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="descriere" position="396,384" size="1260,170" font="Regular;28" foregroundColor="#00c9d2e3" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="oameni" position="396,562" size="1260,40" font="Regular;26" noWrap="1" foregroundColor="#00aeb9cc" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="actori" position="396,604" size="1260,40" font="Regular;26" noWrap="1" foregroundColor="#00aeb9cc" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="piste" position="396,652" size="1430,40" font="Regular;26" noWrap="1" foregroundColor="#00f2f4f8" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="butoane" position="396,712" size="1430,84" zPosition="2" listOrientation="horizontal" itemWidth="430" backgroundColor="#000b1020" scrollbarMode="showNever" />
		<widget name="stare" position="396,812" size="1430,40" font="Regular;24" foregroundColor="#00f1c40f" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="legenda" position="96,1034" size="1728,38" font="Regular;24" foregroundColor="#00aeb9cc" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="3" />
	</screen>
	"""

	def __init__(self, session, src, titlu, detalii=None):
		Screen.__init__(self, session)
		self.src, self.t, self.d = src, titlu, detalii
		self.setTitle(titlu.get("nume") or _("Film"))
		self["fundal"] = Pixmap()
		self["poster"] = Pixmap()
		for n in ("titlu", "meta", "descriere", "oameni", "actori", "piste", "stare", "legenda"):
			self[n] = Label("")
		self["cale"] = Label(textCale())
		self["butoane"] = MenuList([], content=eListboxPythonMultiContent)
		self["legenda"].setText(_("OK Alege   ·   Verde Redă   ·   Albastru Favorite   ·   EXIT Înapoi"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": self._ok, "cancel": self.close, "red": self.close, "green": self._reda, "blue": self._favorit,
			"left": lambda: self._muta(-1), "right": lambda: self._muta(1),
		}, -2)
		self._lucrare = ""
		self._ceas = eTimer()
		self._ceas.callback.append(self._pas)
		self.onLayoutFinish.append(self._pregateste)
		self.onClose.append(self._ceas.stop)

	def _pregateste(self):
		self.scara = self["butoane"].instance.size().width() / 1430.0
		b = self["butoane"].l
		b.setFont(0, MT.fontCod("Bold", int(28 * self.scara)))
		self._hButoane = _inaltimeRand(self["butoane"], int(84 * self.scara))
		b.setItemHeight(self._hButoane)
		self["titlu"].setText(self.t.get("nume", ""))
		if self.d is None:
			self._lucrare = V.cere("detalii", self.src.id, V.FILME, self.t["id"])
			self["stare"].setText(_(T_INCARCA))
		else:
			self._vociDinTimp()
		self._arata()
		self._ceas.start(300, False)

	def _k(self):
		cheie = (self.d or {}).get("cheie") or self.t.get("cheie") or ""
		return Z.cheie(self.src.id, cheie) if cheie else ""

	def _pas(self):
		if self._lucrare:
			rez = V.rezultat(self._lucrare)
			if rez.get("lucreaza"):
				return
			self._lucrare = ""
			if rez.get("result"):
				self.d = rez["detalii"]
				self["stare"].setText("")
				self._vociDinTimp()
			else:
				self["stare"].setText(_(rez.get("message") or V.E_NU_RASPUNDE))
			self._arata()
		self._poze()

	def _vociDinTimp(self):
		"""AVA2112A: with the dubbing on, the first voices are asked for while the page is read (Components/HdsFilmAvans.py)"""
		try:
			from Components import HdsFilmAvans
			HdsFilmAvans.dePePagina(self.src, self.d.get("cheie") or self.t.get("cheie"), pozitieTitlu(self.src, self._k()))
		except Exception as e:
			print("[HdsFilmeSeriale] vocile din timp: %s" % type(e).__name__)

	def _poze(self):
		d = self.d or {}
		s = self.scara
		for nume, adresa, l, h, fel in (("poster", d.get("poster") or self.t.get("poza"), int(260 * s), int(390 * s), "poster"),
				("fundal", d.get("fundal") or d.get("poster"), 960, 540, "fundal_pagina")):
			cale = P.cere(adresa, l, h, fel) if adresa else ""
			if cale and getattr(self, "_c" + nume, None) != cale:
				px = LoadPixmap(cale)
				if px:
					setattr(self, "_c" + nume, cale)
					self[nume].instance.setPixmap(px)
				else:
					P.lipsa(cale)          # stick removed: image is fetched again

	def _arata(self):
		d = self.d or {}
		self["titlu"].setText(d.get("nume") or self.t.get("nume", ""))
		self["meta"].setText(randMeta(d) if d else "")
		self["descriere"].setText(V.descriereTradusa(d.get("descriere", ""), self)[0])
		# one line each, so a long cast scrolls instead of being cut at half height over the tracks
		oameni = []
		if d.get("regia"):
			oameni.append(_("Regia: %s") % d["regia"])
		if d.get("actori"):
			oameni.append(_("Actori: %s") % d["actori"])
		self["oameni"].setText(oameni[0] if oameni else "")
		self["actori"].setText(oameni[1] if len(oameni) > 1 else "")
		st = Z.stare(self._k()) if self._k() else {}
		piste = []
		if d.get("video"):
			piste.append(_("Imagine: %s") % d["video"])
		audio = st.get("aud") or ([d["audio"]] if d.get("audio") else [])
		if audio:
			piste.append(_("Audio: %s") % ", ".join(audio))
		if st.get("sub"):
			piste.append(_("Subtitrări: %s") % ", ".join(st["sub"]))
		self["piste"].setText("   ·   ".join(piste))
		self._butoane()
		self._poze()

	def _butoane(self):
		s = self.scara
		lat = int(430 * s)
		k = self._k()
		poz = pozitieTitlu(self.src, k)
		self._actiuni = []
		if poz:
			self._actiuni.append(("continua", _("Continuă de la %s") % textOra(poz)))
			self._actiuni.append(("inceput", _("Redă de la început")))
		else:
			self._actiuni.append(("inceput", _("Redă")))
		self._actiuni.append(("favorit", _("Scoate de la favorite") if k and Z.favorit(k) else _("Adaugă la favorite")))
		d = (self.d or {}).get("durata") or 0
		intrari = []
		for fel, text in self._actiuni:
			e = [fel, MultiContentEntryRectangle(pos=(0, 0), size=(lat - int(16 * s), self._hButoane), backgroundColor=C_PANOU,
				backgroundColorSelected=C_ALES),
				MultiContentEntryText(pos=(int(16 * s), 0), size=(lat - int(48 * s),
					min(self._hButoane, MT.inaltimeCod(int(78 * s)))), font=0,
					flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text=text, color=C_TEXT2, color_sel=C_TEXT)]
			if fel == "continua" and d:
				e.append(MultiContentEntryProgress(pos=(int(16 * s), int(72 * s)), size=(lat - int(48 * s), int(6 * s)),
					percent=int(min(1.0, float(poz) / d) * 100), borderWidth=0, foreColor=C_VERDE, foreColorSelected=C_VERDE,
					backColor=C_FOND, backColorSelected=C_FOND))
			intrari.append(e)
		i = self["butoane"].getSelectionIndex() if self["butoane"].list else 0
		self["butoane"].setList(intrari)
		self["butoane"].moveToIndex(min(i or 0, len(intrari) - 1))

	def _muta(self, pas):
		inst = self["butoane"].instance
		inst.moveSelection(inst.moveRight if pas > 0 else inst.moveLeft)

	def _ok(self):
		i = self["butoane"].getSelectionIndex()
		if not (0 <= i < len(self._actiuni)):
			return
		fel = self._actiuni[i][0]
		if fel == "favorit":
			self._favorit()
		else:
			self._porneste(fel == "continua")

	def _reda(self):
		self._porneste(bool(pozitieTitlu(self.src, self._k())))

	def _porneste(self, de_unde_ai_ramas):
		cheie = (self.d or {}).get("cheie") or self.t.get("cheie")
		if not cheie:
			self["stare"].setText(_(T_INCARCA))
			return
		k = Z.cheie(self.src.id, cheie)
		reda(self.session, self.src, cheie, {"nume": (self.d or {}).get("nume") or self.t.get("nume", ""),
			"poza": self.t.get("poza") or (self.d or {}).get("poster", ""), "fundal": (self.d or {}).get("fundal", ""), "tip": V.FILME},
			pozitieTitlu(self.src, k) if de_unde_ai_ramas else 0, lambda *a: self._arata())

	def _favorit(self):
		k = self._k()
		if k:
			Z.comutaFavorit(k, {"nume": (self.d or {}).get("nume") or self.t.get("nume", ""), "poza": self.t.get("poza", ""), "tip": V.FILME})
			self._butoane()


class HdsSerialPagina(Screen):
	def hdsTraducereEpg(self):
		if self.execing:
			self["descriere"].setText(V.descriereTradusa((self.d or {}).get("descriere", ""), self)[0])

	skin = """
	<screen name="HdsSerialPagina" position="0,0" size="1920,1080" resolution="1920,1080" flags="wfNoBorder" backgroundColor="#000b1020" title="Serial">
		<widget name="fundal" position="0,0" size="1920,1080" scale="1" zPosition="0" />
		<widget name="cale" position="96,40" size="900,50" font="Bold;32" noWrap="1" foregroundColor="#00f2f4f8" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget source="global.CurrentTime" render="Label" position="1580,36" size="244,58" font="Bold;40" halign="right" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#0010162a" zPosition="2">
			<convert type="ClockToText">Default</convert>
		</widget>
		<widget name="titlu" position="60,110" size="1400,70" font="Bold;52" noWrap="1" foregroundColor="#00f2f4f8" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="meta" position="60,184" size="1400,40" font="Regular;28" noWrap="1" foregroundColor="#00c9d2e3" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="descriere" position="60,230" size="1300,120" font="Regular;26" foregroundColor="#00c9d2e3" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="sezoane" position="52,360" size="1816,56" zPosition="2" listOrientation="horizontal" itemWidth="200" backgroundColor="#000b1020" scrollbarMode="showNever" />
		<widget name="episoade" position="52,440" size="1816,330" zPosition="2" listOrientation="horizontal" itemWidth="360" backgroundColor="#000b1020" scrollbarMode="showNever" />
		<widget name="episod" position="60,790" size="1500,40" font="Bold;30" noWrap="1" foregroundColor="#00f2f4f8" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="episodText" position="60,836" size="1500,150" font="Regular;26" foregroundColor="#00c9d2e3" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="2" />
		<widget name="stare" position="1240,790" size="620,40" font="Regular;24" halign="right" foregroundColor="#00f1c40f" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="3" />
		<widget name="legenda" position="60,1036" size="1800,36" font="Regular;22" foregroundColor="#00aeb9cc" transparent="1" shadowColor="#000b1020" shadowOffset="-2,-2" zPosition="3" />
	</screen>
	"""

	def __init__(self, session, src, titlu):
		Screen.__init__(self, session)
		self.src, self.t = src, titlu
		self.d = None
		self.sezon = 0
		self.pe_sezoane = False
		self.setTitle(titlu.get("nume") or _("Serial"))
		self["fundal"] = Pixmap()
		for n in ("titlu", "meta", "descriere", "episod", "episodText", "stare", "legenda"):
			self[n] = Label("")
		self["cale"] = Label(textCale())
		self["sezoane"] = MenuList([], content=eListboxPythonMultiContent)
		self["episoade"] = MenuList([], content=eListboxPythonMultiContent)
		self["legenda"].setText(_("OK Redă   ·   SUS Sezoanele   ·   Galben Sezonul următor   ·   Albastru Favorite   ·   EXIT Înapoi"))
		self._vociPentru, self._vociLa = "", 0
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": self._ok, "green": self._ok, "cancel": self.close, "red": self.close, "yellow": self._sezonUrmator,
			"blue": self._favorit, "left": lambda: self._muta(-1), "right": lambda: self._muta(1),
			"up": self._sus, "down": self._jos,
		}, -2)
		self._gen = -1
		self._ceas = eTimer()
		self._ceas.callback.append(self._pas)
		self.onLayoutFinish.append(self._pregateste)
		self.onClose.append(self._ceas.stop)

	def _pregateste(self):
		self.scara = self["episoade"].instance.size().width() / 1816.0
		s = self.scara
		z = self["sezoane"].l
		z.setFont(0, MT.fontCod("Bold", int(26 * s)))
		self._hSezoane = _inaltimeRand(self["sezoane"], int(56 * s))
		z.setItemHeight(self._hSezoane)
		self.desen = _Postere(self["episoade"], int(360 * s), int(330 * s), s, lat=True)
		self["titlu"].setText(self.t.get("nume", ""))
		self.desen.rezerva()
		self["episoade"].instance.setSelectionEnable(False)
		self["stare"].setText(_(T_INCARCA))
		self._lucrare = V.cere("detalii", self.src.id, V.SERIALE, self.t["id"])
		self._ceas.start(300, False)

	def _pas(self):
		if self._lucrare:
			rez = V.rezultat(self._lucrare)
			if rez.get("lucreaza"):
				return
			self._lucrare = ""
			if not rez.get("result"):
				self.desen.pune([], 0)
				self["stare"].setText(_(rez.get("message") or V.E_NU_RASPUNDE))
				return
			self["stare"].setText("")
			self.d = rez["detalii"]
			self._alegeInceput()
			self._arata()
			return
		if self.d and P.generatie() != self._gen:
			self._gen = P.generatie()
			self.desen.fereastra(self["episoade"].getSelectionIndex(), toate=True)
			self._fundal()
		self._vociDinTimp()

	def _vociDinTimp(self):
		"""AVA2112A: an episode stays chosen for 2 s: with the dubbing on, its first voices are asked for before Play (HdsFilmAvans)."""
		ep = self._listaEpisoade()
		i = self["episoade"].getSelectionIndex()
		cheie = ep[i]["cheie"] if 0 <= i < len(ep) and not self.pe_sezoane else ""
		if cheie != self._vociPentru:
			self._vociPentru, self._vociLa = cheie, time.monotonic() + 2
		elif self._vociLa and time.monotonic() >= self._vociLa:
			self._vociLa = 0
			try:
				from Components import HdsFilmAvans
				HdsFilmAvans.dePePagina(self.src, cheie, pozitieTitlu(self.src, Z.cheie(self.src.id, cheie)))
			except ImportError:
				pass
			except Exception as e:
				print("[HdsFilmeSeriale] vocile din timp: %s" % type(e).__name__)

	def _alegeInceput(self):
		"""Season and episode where the user continues (the started one, otherwise the one after the last watched, otherwise the first).
		On a server also what was seen on another device."""
		sezoane = self.d.get("sezoane") or []
		self._ep = 0
		dorit = self.t.get("episod")
		ultim = pe_server = None
		for si, sz in enumerate(sezoane):
			for ei, e in enumerate(sz["episoade"]):
				st = Z.stare(Z.cheie(self.src.id, e["cheie"]))
				if dorit and e["cheie"] == dorit:
					self.sezon, self._ep = si, ei
					return
				if st.get("t") and (ultim is None or st["t"] > ultim[0]):
					ultim = (st["t"], si, ei, bool(st.get("vazut")))
				if e.get("vazut") or self.src.pozitieServer(e["cheie"]):
					pe_server = (0, si, ei, bool(e.get("vazut")))
		if ultim or pe_server:
			_t, si, ei, vazut = ultim or pe_server
			if vazut and ei + 1 < len(sezoane[si]["episoade"]):
				ei += 1
			elif vazut and si + 1 < len(sezoane):
				si, ei = si + 1, 0
			self.sezon, self._ep = si, ei

	def _arata(self):
		d = self.d or {}
		s = self.scara
		self["titlu"].setText(d.get("nume") or self.t.get("nume", ""))
		sezoane = d.get("sezoane") or []
		meta = [d.get("an") or "", (_("%d sezoane") % len(sezoane)) if len(sezoane) != 1 else _("1 sezon"), textNota(d.get("nota") or ""), d.get("gen") or ""]
		self["meta"].setText("  ·  ".join(x for x in meta if x))
		self["descriere"].setText(V.descriereTradusa(d.get("descriere", ""), self)[0])
		lat = int(200 * s)
		self["sezoane"].setList([[i, MultiContentEntryText(pos=(0, 0), size=(lat - int(12 * s), self._hSezoane), font=0,
			flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text=_("Sezonul %s") % sz["numar"], color=C_TEXT if i == self.sezon else C_ETICHETA, color_sel=C_TEXT,
			backcolor=C_DESCHIS if i == self.sezon else C_FOND, backcolor_sel=C_ALES)] for i, sz in enumerate(sezoane)])
		self["sezoane"].moveToIndex(self.sezon)
		self["sezoane"].instance.setSelectionEnable(self.pe_sezoane)
		self["episoade"].instance.setSelectionEnable(not self.pe_sezoane)
		self._episoade()
		self._fundal()

	def _listaEpisoade(self):
		sezoane = (self.d or {}).get("sezoane") or []
		return sezoane[self.sezon]["episoade"] if 0 <= self.sezon < len(sezoane) else []

	def _episoade(self):
		ep = self._listaEpisoade()
		titluri = []
		for e in ep:
			titluri.append({"nume": e["nume"], "poza": e.get("poza") or "", "cheie": e["cheie"], "vazut": bool(e.get("vazut")),
				"sub": ("%s. %s" % (e["numar"], e["nume"]) if e.get("numar") else e["nume"]) + ("   " + V.textDurata(e["durata"]) if e.get("durata") else "")})
		self.desen.pune(titluri, min(self._ep, max(0, len(titluri) - 1)),
			lambda t: 1.0 if t.get("vazut") else Z.progres(Z.cheie(self.src.id, t["cheie"])) if t.get("cheie") else 0.0)
		self._infoEpisod()

	def _infoEpisod(self):
		ep = self._listaEpisoade()
		i = self["episoade"].getSelectionIndex()
		if 0 <= i < len(ep):
			e = ep[i]
			self["episod"].setText(("%s. " % e["numar"] if e.get("numar") else "") + e["nume"])
			poz = pozitieTitlu(self.src, Z.cheie(self.src.id, e["cheie"]))
			self["episodText"].setText(((_("Continuă de la %s.") % textOra(poz) + " ") if poz else "") + (e.get("descriere") or ""))
		else:
			self["episod"].setText("")
			self["episodText"].setText(_(T_GOL) if self.d else "")

	def _fundal(self):
		d = self.d or {}
		adresa = d.get("fundal") or d.get("poster") or self.t.get("poza")
		cale = P.cere(adresa, 960, 540, "fundal") if adresa else ""
		if cale and cale != getattr(self, "_cf", None):
			px = LoadPixmap(cale)
			if px:
				self._cf = cale
				self["fundal"].instance.setPixmap(px)
			else:
				P.lipsa(cale)

	def _muta(self, pas):
		if self.pe_sezoane:
			inst = self["sezoane"].instance
			inst.moveSelection(inst.moveRight if pas > 0 else inst.moveLeft)
			i = self["sezoane"].getSelectionIndex()
			if i != self.sezon:
				self.sezon, self._ep = i, 0
				self._episoade()
			return
		inst = self["episoade"].instance
		inst.moveSelection(inst.moveRight if pas > 0 else inst.moveLeft)
		self._ep = self["episoade"].getSelectionIndex()
		self.desen.fereastra(self._ep)
		self._infoEpisod()

	def _sus(self):
		if not self.pe_sezoane:
			self.pe_sezoane = True
			self._arata()

	def _jos(self):
		if self.pe_sezoane:
			self.pe_sezoane = False
			self._arata()

	def _sezonUrmator(self):
		n = len((self.d or {}).get("sezoane") or [])
		if n > 1:
			self.sezon, self._ep = (self.sezon + 1) % n, 0
			self._arata()

	def _ok(self):
		if self.pe_sezoane:
			self._jos()
			return
		ep = self._listaEpisoade()
		i = self["episoade"].getSelectionIndex()
		if not (0 <= i < len(ep)):
			return
		e = ep[i]
		d = self.d or {}
		sz = d["sezoane"][self.sezon]
		meta = {"nume": e["nume"], "poza": e.get("poza") or self.t.get("poza", ""), "tip": V.SERIALE, "serial": self.t["id"],
			"serial_nume": d.get("nume") or self.t.get("nume", ""), "sezon": sz["numar"], "numar": e.get("numar", "")}
		urmatoare = [(x["cheie"], dict(meta, nume=x["nume"], numar=x.get("numar", ""))) for x in ep[i + 1:i + 30]]
		reda(self.session, self.src, e["cheie"], meta, pozitieTitlu(self.src, Z.cheie(self.src.id, e["cheie"])), lambda *a: self._arata(), urmatoare)

	def _favorit(self):
		k = Z.cheie(self.src.id, "s" + self.t["id"])
		acum = Z.comutaFavorit(k, {"nume": (self.d or {}).get("nume") or self.t.get("nume", ""), "poza": self.t.get("poza", ""), "tip": V.SERIALE})
		self["stare"].setText(_("Adăugat la favorite.") if acum else _("Scos de la favorite."))


# ------------------------------------------------------------------ playback

def pozitieTitlu(src, k):
	"""Where the title continues from: position on server (Emby/Jellyfin, watched on another device too), otherwise the one kept here."""
	if not k:
		return 0
	if src is not None and src.continuaPeServer:
		p = src.pozitieServer(k.split("/", 1)[1])
		if p is not None:
			return p
	return Z.pozitie(k)


def reda(session, src, cheie, meta, de_la_s=0, dupa=None, urmatoare=None):
	ref = src.referinta(cheie)
	if not ref:
		return
	serviciu = eServiceReference(ref)
	serviciu.setName(meta.get("nume") or cheie)
	if dupa:
		session.openWithCallback(dupa, HdsVodPlayer, serviciu, Z.cheie(src.id, cheie), meta, de_la_s, src, urmatoare)
	else:
		session.open(HdsVodPlayer, serviciu, Z.cheie(src.id, cheie), meta, de_la_s, src, urmatoare)


# the picture of wide films on Broadcom: Components/HdsAspectFilm (moved there for the channel list too, AIP0)
from Components.HdsAspectFilm import aspectFereastra, AspectFilm, comun as aspectComun  # noqa: F401


class HdsVodPlayer(MoviePlayer):
	"""Movie player, for an internet movie or episode: starts where you left off, remembers position (in memory at 30 s, on flash
	at most once every 5 minutes and on exit), audio tracks and subtitles watched, and closes without asking (EXIT or
	end of movie). For a finished episode, it automatically starts the next one in the same season. Subtitle and
	audio selection is handled, like any stream, by HdsPisteLimbi (preferred language, then what you manually chose for
	this movie)."""
	ENABLE_RESUME_SUPPORT = False
	hdsInchideDedesubt = True
	hdsFilm = True        # a film whatever its address looks like (Components/HdsPisteLimbi.py: the subtitle that starts by itself)

	def __init__(self, session, serviciu, k, meta, de_la_s=0, src=None, urmatoare=None):
		self.hdsK, self.hdsMeta, self.hdsDeLa = k, dict(meta or {}), int(de_la_s or 0)
		self.hdsRef, self.hdsCale = serviciu.toString(), serviciu.getPath()
		self.hdsSrc, self.hdsUrmatoare = src, list(urmatoare or [])
		self.hdsCautat = not self.hdsDeLa
		self.hdsIncercari = 0
		MoviePlayer.__init__(self, session, serviciu)
		self.skinName = "MoviePlayer"
		self.hdsAspect = aspectComun()     # the same as the channel list's (Components/HdsAspectFilm, AIP0)
		self.hdsCeasVod = eTimer()
		self.hdsCeasVod.callback.append(self.hdsPasVod)
		self.hdsCeasVod.start(1000, False)
		self.onClose.append(self.hdsLaInchidere)
		self.onExecBegin.append(self.hdsAspect.reaplica)
		self.hdsUltima = (None, None)
		HdsSunetServer.player(self.hdsReiaSunetul)
		self.hdsUrmaritorVod = ServiceEventTracker(screen=self, eventmap={iPlayableService.evStart: self.hdsPornitDinNou})

	def hdsFilmulMerge(self):
		"""The running service is this player's movie (or it at the address given by a resolver)."""
		nav = self.session.nav
		return any(ref is not None and ref.toString() == self.hdsRef for ref in
			(nav.getCurrentlyPlayingServiceReference(), getattr(nav, "originalPlayingServiceReference", None)))

	def hdsPornitDinNou(self):
		"""The same movie started again under the player (the receiver came back from standby): it goes on from where it was, not from
		the beginning."""
		if self.hdsCautat and self.hdsUltima[0]:
			self.hdsDeLa, self.hdsCautat, self.hdsIncercari = self.hdsUltima[0], False, 0

	def hdsReiaSunetul(self, cheie):
		"""The server gives this film with another sound track (Components/HdsSunetServer.py): it starts again, from the same second;
		hdsPornitDinNou brings the place back, the subtitle comes back by the choice remembered for this film."""
		if not self.hdsFilmulMerge() or self.hdsK.split("/", 1)[1] != cheie:
			return False
		poz, lung = self.hdsPozitie()
		if poz is not None:
			self.hdsUltima = (poz, lung or self.hdsUltima[1])
		self.hdsPornitServer = False
		self.session.nav.playService(self.hdsRefFilm, forceRestart=True)
		return True

	def hdsPozeDerulare(self):
		"""Pictures over the winding bar (InfoBarSeek.hdsDeruleaza), from the server that made them."""
		f = getattr(self.hdsSrc, "pozeDerulare", None)
		return f(self.hdsK.split("/", 1)[1]) if f is not None else None

	def hdsPasAspect(self):
		"""the window of a wide film on Broadcom (AspectFilm), read again every second: the size can come late"""
		try:
			from enigma import iServiceInformation
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			s = self.session.nav.getCurrentService()
			info = s and s.info()
			if ref is None or ref.type != 4097 or not info:
				self.hdsAspect.pas(False, 0, 0, 0)
				return
			self.hdsAspect.pas(True, info.getInfo(iServiceInformation.sVideoWidth), info.getInfo(iServiceInformation.sVideoHeight),
				info.getInfo(iServiceInformation.sAspect))
		except Exception as e:
			print("[HdsVodPlayer] aspect: %s" % type(e).__name__)

	def hdsVerificaCanalul(self):
		# our movie is a reference without a disk path: it is not a "channel started over the movie"
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is not None and ref.toString() == self.hdsRef:
			self.hdsCanalPeste = False
			return
		MoviePlayer.hdsVerificaCanalul(self)

	def hdsPozitie(self):
		if self.hdsFilmulPorneste():
			return None, None
		s = self.session.nav.getCurrentService()
		cautare = s and s.seek()
		if not cautare:
			return None, None
		p, l = cautare.getPlayPosition(), cautare.getLength()
		poz = HdsTimpFilm.pozitie(p[1], self.hdsCale) // 90000 if p and not p[0] else None
		lung = l[1] // 90000 if l and not l[0] and l[1] > 0 else None
		return poz, lung

	def doSeek(self, pts):
		MoviePlayer.doSeek(self, HdsTimpFilm.salt(self.hdsCale, pts))

	def doSeekRelative(self, pts):
		"""In a movie sent as HLS by a home server the jump is counted from the true place, and lands where the server can cut."""
		seek = self.getSeek()
		p = seek.getPlayPosition() if seek is not None else None
		if not p or p[0] or abs(pts) < 90000:
			return MoviePlayer.doSeekRelative(self, pts)
		acum = HdsTimpFilm.pozitie(p[1], self.hdsCale)
		tinta = max(0, acum + pts)
		loc = HdsTimpFilm.salt(self.hdsCale, tinta, acum if pts > 0 else None)
		if loc == tinta and loc:
			return MoviePlayer.doSeekRelative(self, pts)
		if self.seekstate == self.SEEK_STATE_EOF:
			self.setSeekState(self.SEEK_STATE_PLAY)
		rezultat = seek.seekTo(loc)
		print("[HdsVodPlayer] salt de la %d s la %d s: %s" % (acum // 90000, loc // 90000, rezultat))
		if config.usage.show_infobar_on_skip.value:
			self.showAfterSeek()

	def hdsPasVod(self):
		if self.hdsFilmulPorneste() or not self.hdsFilmulMerge():
			return        # what runs is the channel before the movie or one started over it: the place must not be sought in it
		self.hdsPasAspect()
		poz, lung = self.hdsPozitie()
		if not self.hdsCautat:
			self.hdsIncercari += 1
			s = self.session.nav.getCurrentService()
			cautare = s and s.seek()
			if cautare and lung and cautare.isCurrentlySeekable():
				cautare.seekTo(HdsTimpFilm.salt(self.hdsCale, int(self.hdsDeLa) * 90000))
				self.hdsCautat = True
			elif self.hdsIncercari > 30:
				self.hdsCautat = True
			return
		if poz is not None and self.hdsIncercari % 30 == 0:
			Z.noteaza(self.hdsK, poz, lung, self.hdsMeta)
			self.hdsServer(poz, lung, "progres" if getattr(self, "hdsPornitServer", False) else "start")
		self.hdsIncercari += 1
		if poz is not None:
			self.hdsUltima = (poz, lung)
		HdsSubtitrariFilm.sincronizeaza()

	def hdsServer(self, poz, lung, fel):
		"""Source finds where you reached: Emby/Jellyfin servers keep the position (on their thread), disk makes the image from the movie."""
		src = self.hdsSrc
		if src is None:
			return
		cheie = self.hdsK.split("/", 1)[1]
		if fel == "start":
			self.hdsPornitServer = True
		elif fel == "oprit":
			if not getattr(self, "hdsPornitServer", False):
				# exit before the first ad: server still stops the transcoding started by the relay (no position sent)
				inchisa = getattr(src, "redareInchisa", None)
				if inchisa is not None:
					try:
						inchisa(cheie)
					except Exception as e:
						print("[HdsVodPlayer] sursa: %s" % type(e).__name__)
				return
			self.hdsPornitServer = False
		try:
			src.progres(cheie, poz, lung, fel)
			if fel != "oprit":
				src.inRedare(cheie, poz, lung)
		except Exception as e:
			print("[HdsVodPlayer] sursa: %s" % type(e).__name__)

	def hdsPiste(self):
		s = self.session.nav.getCurrentService()
		sub, aud = [], []
		try:
			lista = s and s.subtitle() and s.subtitle().getSubtitleList() or []
			for x in lista:
				limba = str(x[4] if len(x) > 4 else "").strip()
				if limba and limba not in sub:
					sub.append(limba)
		except Exception:
			pass
		try:
			from Components.HdsPisteLimbi import audioTracks
			a = audioTracks(s)
			for i in range(a.getNumberOfTracks() if a else 0):
				info = a.getTrackInfo(i)
				t = " ".join(x for x in (info.getLanguage(), info.getDescription()) if x).strip()
				if t and t not in aud:
					aud.append(t)
		except Exception:
			pass
		return sub, aud

	def hdsSalveaza(self):
		poz, lung = self.hdsPozitie()
		if poz is None:
			poz, lung = self.hdsUltima
		if poz is None:
			return
		sub, aud = self.hdsPiste()
		Z.noteaza(self.hdsK, poz, lung, self.hdsMeta, subtitrari=sub or None, audio=aud or None, forteaza=True)
		self.hdsServer(poz, lung, "oprit")

	def leavePlayer(self):
		self.hdsSalveaza()
		self.leavePlayerConfirmed([True, "quit"])

	def handleLeave(self, how):
		# no "Stop playback?": position remains, so stopping loses nothing (keep it simple rule)
		self.is_closing = True
		self.hdsSalveaza()
		self.leavePlayerConfirmed([True, "quit"])

	def hdsIesirePrivire(self):
		"""EXIT: with the bar visible it hides it, otherwise it exits the movie (position remains), regardless of the
		receiver's "EXIT to movie" setting: for an internet movie there is no movie list to return to (test on test receiver, 13.11: EXIT only hid the bar)."""
		if not self.execing or self.session.current_dialog is not self:
			return 0
		if self.shown:
			self.hide()
		else:
			self.handleLeave("quit")
		return 1

	def doEofInternal(self, playing):
		if not self.execing or not playing:
			return
		poz, lung = self.hdsPozitie()
		Z.noteaza(self.hdsK, lung or poz or 0, lung, self.hdsMeta, forteaza=True)
		self.hdsServer(lung or poz or 0, lung, "oprit")
		if self.hdsUrmatoare and self.hdsSrc is not None:
			cheie, meta = self.hdsUrmatoare.pop(0)
			ref = self.hdsSrc.referinta(cheie)
			if ref:
				serviciu = eServiceReference(ref)
				serviciu.setName(meta.get("nume") or cheie)
				self.hdsK, self.hdsMeta, self.hdsRef = Z.cheie(self.hdsSrc.id, cheie), meta, serviciu.toString()
				self.hdsCale = serviciu.getPath()
				self.hdsDeLa, self.hdsCautat, self.hdsIncercari = 0, True, 0
				self.hdsUltima = (None, None)
				self.hdsRefFilm = serviciu
				self.hdsRefInainte = self.session.nav.getCurrentlyPlayingServiceReference()
				self.session.nav.playService(serviciu)
				return
		self.leavePlayerConfirmed([True, "quit"])

	def hdsLaInchidere(self):
		self.hdsCeasVod.stop()
		HdsSunetServer.player(None, self.hdsReiaSunetul)
		if getattr(self, "hdsCanalPeste", False) and self.hdsUltima[0] is not None:
			# closed by a channel started over it, not by leavePlayer: the place reached stays, and the server stops its work
			Z.noteaza(self.hdsK, self.hdsUltima[0], self.hdsUltima[1], self.hdsMeta, forteaza=True)
			self.hdsServer(self.hdsUltima[0], self.hdsUltima[1], "oprit")
		self.hdsAspect.laSfarsit()
		Z.scrie()
