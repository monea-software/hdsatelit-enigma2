# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Compozitii native din poze. Numai literele sunt rasterizate aici.

import ctypes
import hashlib
import io
import json
import math
import os
import re
import tempfile
import threading
from collections import OrderedDict
from functools import lru_cache
from weakref import ref

from PIL import Image, ImageDraw, ImageFont

MARIMI = ((240, 80), (96, 64), (400, 240), (480, 320), (800, 480))
T, S, C, G, R = "#DCE9F4", "#A5B9CE", "#42DDE5", "#F2BD68", "#FF7D8D"
# Temele mari (alese la „Tema afișajului”): literele cele mai mari care incap, citite de la cativa metri.
TEME_MARI = ("picon_mare", "text_mare", "ora_urmatoarea", "picon_ora", "picon_emisiune", "picon_ora_emisiune", "canal_progres_ora")
PISTA_BARA = "#2B3D52"   # pista barei de progres din temele mari cu emisiunea de acum (plinul e C)
PAS_MARE = 1.06          # distanta dintre randurile unui text mare, fata de corpul literei
REF_MARE = 100           # corpul la care se masoara textele mari (restul marimilor se socotesc proportional)
UNUL_DIN_DOUA = 0.85     # un rand ramane un rand cat timp e macar atat de mare cat varianta pe mai multe randuri
_CADRE = OrderedDict()
_TEMP = None
_LIVE = None
_LACAT_CADRE = threading.RLock()
_RESURSE_CADRU = threading.local()


def _semnResursa(cale):
	"""Identitate si versiune, inclusiv disparitia unei resurse optionale."""
	try:
		st = os.stat(cale)
	except (OSError, ValueError):
		return None
	return (st.st_dev, st.st_ino, st.st_size, st.st_mode,
		getattr(st, "st_mtime_ns", st.st_mtime), getattr(st, "st_ctime_ns", st.st_ctime))


def _urmaresteResursa(cale):
	semn = _semnResursa(cale)
	resurse = getattr(_RESURSE_CADRU, "curent", None)
	if resurse is not None:
		if resurse[0].setdefault(cale, semn) != semn:
			resurse[2] = False
	return semn


def _resurseValide(resurse):
	return (resurse[2] and all(_semnResursa(cale) == semn for cale, semn in resurse[0].items())
		and all(_(text) == tradus for text, tradus in resurse[1].items()))


def _(text):
	try:
		import builtins
		tradus = builtins._(text)
	except (AttributeError, ImportError):
		tradus = text
	resurse = getattr(_RESURSE_CADRU, "curent", None)
	if resurse is not None:
		if resurse[1].setdefault(text, tradus) != tradus:
			resurse[2] = False
	return tradus


def dosar():
	proiect = os.environ.get("HDS_IMAGINE")
	if proiect:
		return os.path.join(proiect, "HDSatelit", "afisaj-color")
	return "/usr/share/enigma2/HDSatelit/afisaj-color"


def manifest(marime):
	cale = os.path.join(dosar(), "orbita", "%dx%d" % marime, "manifest.json")
	return _manifest(cale, _urmaresteResursa(cale))


@lru_cache(maxsize=3)
def _manifest(cale, versiune):
	with open(cale, encoding="utf-8") as f:
		return json.load(f)["screens"]


# Textul de la dreapta la stanga (araba, persana, ebraica). Pillow leaga literele si le asaza de la dreapta numai cu
# libraqm, pe care imaginea nu il are (Layout.BASIC: fiecare litera izolata, de la stanga la dreapta). Facem ce face
# enigma2 pentru ecranul televizorului (lib/gdi/font.cpp, fribidi_log2vis): libfribidi (exista pe orice receptor) leaga
# literele arabe in formele lor de prezentare si da sirul in ordinea vizuala, pe care Pillow il deseneaza asa cum e.
_RTL = re.compile("[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]")
# semnele de control bidi, ZWNJ/ZWJ si umplutura lam-alef (U+FEFF) nu au glife: dupa ordonare (legarea e hotarata)
# nu se mai deseneaza
_CONTROL = re.compile("[\u061c\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
# numarul cu unitatea (grade C/F) ramane intreg, de la stanga la dreapta, si in textul de la dreapta
_UNITATE = re.compile(r"[-+]?[0-9]+(?:[.,][0-9]+)?\s?\u00b0[CF]")
# semnele pe care le are ae_AlMateen.ttf (fontul "arab": araba, ASCII, Latin-1, "..."); persana si celelalte
# alfabete merg pe DejaVuSansMono-Bold (spatiere fixa, mai rara la araba)
_AE_ALMATEEN = re.compile("^[ -~\u00a0-\u00ff\u060c\u061b\u061f\u0621-\u063a\u0640-\u0652\u0660-\u066a\u066d\u2026"
	"\u2066-\u2069]*$")
_LATIN = re.compile("[A-Za-z\u00c0-\u024f\u0370-\u052f]")
_FRIBIDI = []
FRIBIDI_PAR_ON = 0x40
FRIBIDI_PAR_RTL = 0x111


def _fribidi():
	if not _FRIBIDI:
		try:
			lib = ctypes.CDLL("libfribidi.so.0")
			lib.fribidi_log2vis.restype = ctypes.c_byte
			_FRIBIDI.append(lib)
		except (OSError, AttributeError):
			_FRIBIDI.append(None)
	return _FRIBIDI[0]


@lru_cache(maxsize=512)
def vizual(text):
	"""(sirul de desenat, de_la_dreapta): literele legate si in ordinea vizuala, ca pe ecranul televizorului; un text
	fara litere de la dreapta ramane neschimbat. Fara libfribidi textul ramane in ordinea lui, fara semnele de control."""
	text = str(text or "")
	if not _RTL.search(text):
		return text, False
	lib = _fribidi()
	rtl = None
	if lib is not None:
		n = len(text)
		intrare = (ctypes.c_uint32 * n)(*[ord(c) for c in text])
		iesire = (ctypes.c_uint32 * n)()
		directie = ctypes.c_uint32(FRIBIDI_PAR_ON)
		if lib.fribidi_log2vis(intrare, n, ctypes.byref(directie), iesire, None, None, None):
			text = "".join(chr(c) for c in iesire)
			rtl = directie.value == FRIBIDI_PAR_RTL
	if rtl is None:
		# prima litera tare hotaraste directia, ca la fribidi
		for c in text:
			if _RTL.match(c) or _LATIN.match(c):
				rtl = bool(_RTL.match(c))
				break
	return _CONTROL.sub("", text), bool(rtl)


def deLaDreapta(text):
	return vizual(text)[1]


# Alignments that follow the text direction: "left" from the code and "start" from the theme manifests (as in CSS).
# Right-to-left text takes them to the right edge, left-to-right text stays on the left.
ALINIERE_DUPA_TEXT = ("left", "start")


def izoleazaUnitatea(text):
	"""Isolate a number with its unit (23°C) with U+2066/U+2069 before vizual(), so it stays in one left-to-right
	piece inside right-to-left text (the marks are not drawn). Text without right-to-left letters is returned as is."""
	text = str(text or "")
	if not _RTL.search(text) or "⁦" in text:
		return text
	return _UNITATE.sub(lambda m: "⁦" + m.group(0) + "⁩", text)


# Masuratorile si mastile sunt independente de fundal si de pozitia intreaga.
# Argumentele Pillow (inclusiv ancora, limba, cerneala si fractiunea pozitiei)
# raman in cheie. Referinta slaba nu tine deschis un font iesit din cache.
_TEXT_FONT = OrderedDict()
_TEXT_FONT_INTRARI = 512
_TEXT_FONT_LIMITA = 2 * 1024 * 1024
_TEXT_FONT_OCTETI = 0
_LACAT_TEXT_FONT = threading.RLock()


def _rezultatFont(f, operatie, text, a, k):
	global _TEXT_FONT_OCTETI
	text = vizual(text)[0]
	metoda = getattr(ImageFont.FreeTypeFont, operatie)
	# Textele neobisnuit de lungi si argumentele mutabile isi pastreaza calea
	# Pillow, fara a pastra date nelimitate sau a schimba erorile sale.
	if len(text) > 512:
		return metoda(f, text, *a, **k)
	cheie = (ref(f), operatie, text, a, tuple(sorted(k.items())))
	try:
		hash(cheie)
	except TypeError:
		return metoda(f, text, *a, **k)
	with _LACAT_TEXT_FONT:
		if cheie in _TEXT_FONT:
			_TEXT_FONT.move_to_end(cheie)
			return _TEXT_FONT[cheie][0]
	rez = metoda(f, text, *a, **k)
	octeti = 0
	if operatie == "getmask2":
		masca = rez[0]
		octeti = masca.size[0] * masca.size[1] * (4 if masca.mode == "RGBA" else 1)
	if octeti <= _TEXT_FONT_LIMITA:
		with _LACAT_TEXT_FONT:
			# Doua randari pot termina aceeasi masca simultan.
			vechi = _TEXT_FONT.pop(cheie, None)
			if vechi is not None:
				_TEXT_FONT_OCTETI -= vechi[1]
			_TEXT_FONT[cheie] = (rez, octeti)
			_TEXT_FONT_OCTETI += octeti
			while len(_TEXT_FONT) > _TEXT_FONT_INTRARI or _TEXT_FONT_OCTETI > _TEXT_FONT_LIMITA:
				_cheie, vechi = _TEXT_FONT.popitem(last=False)
				_TEXT_FONT_OCTETI -= vechi[1]
	return rez


class _Font(ImageFont.FreeTypeFont):
	"""FreeTypeFont care masoara si deseneaza sirul vizual (vizual); restul randarii lucreaza cu textul logic."""

	def getlength(self, text, *a, **k):
		return _rezultatFont(self, "getlength", text, a, k)

	def getbbox(self, text, *a, **k):
		return _rezultatFont(self, "getbbox", text, a, k)

	def getmask(self, text, *a, **k):
		return ImageFont.FreeTypeFont.getmask(self, vizual(text)[0], *a, **k)

	def getmask2(self, text, *a, **k):
		return _rezultatFont(self, "getmask2", text, a, k)


def _incarca(cale, marime):
	# Layout.BASIC si cand Pillow are libraqm: textul vine deja ordonat, raqm l-ar intoarce a doua oara
	return _Font(cale, int(marime), layout_engine=ImageFont.Layout.BASIC)


@lru_cache(maxsize=48)
def font(familie, marime):
	if familie in ("arab", "arab_mixt"):
		proiect = os.environ.get("HDS_IMAGINE")
		nume = "DejaVuSansMono-Bold.ttf" if familie == "arab_mixt" else "ae_AlMateen.ttf"
		cale = os.path.join(proiect, "data", "fonts", nume) if proiect else (
			os.path.join("/usr/share/fonts", nume))
		return _incarca(cale, marime)
	nume = "NotoSansCondensed-SemiBold.ttf" if familie == "condensed" else "NotoSans-SemiBold.ttf"
	return _incarca(os.path.join(dosar(), "fonturi", nume), marime)


def _familie(text, familie):
	# ae_AlMateen are formele de prezentare (literele legate) ale arabei si latina de baza; ce nu are (persana,
	# chirilica, alt alfabet din titlul EPG) merge pe DejaVuSansMono-Bold.
	text = str(text)
	if _RTL.search(text):
		return "arab" if _AE_ALMATEEN.match(text) else "arab_mixt"
	return familie


@lru_cache(maxsize=96)
def _marimeText(text, familie, size, latime, inaltime):
	# Numai etichetele se adapteaza; cifrele raman la marimea nativa.
	def incape(marime):
		f = font(familie, marime)
		b = f.getbbox(text)
		return _incape(text, f, latime) and b[3] - b[1] <= inaltime
	jos, sus = 1, int(size)
	if incape(sus):
		return sus
	while jos < sus:
		mijloc = (jos + sus + 1) // 2
		if incape(mijloc):
			jos = mijloc
		else:
			sus = mijloc - 1
	return jos


def poza(cale):
	return _poza(cale, _urmaresteResursa(cale))


@lru_cache(maxsize=48)
def _poza(cale, versiune):
	with Image.open(cale) as im:
		return im.convert("RGBA")


# Pozele ecranelor color marite pentru tableta (AFC1512A): marite o singura data, tinute dupa marime in octeti, nu dupa
# numar (un fond marit la 1920x1152 are ~8,8 MB), ca receptorul sa nu-si umple memoria cu cadrele tabletei.
_MARITE = OrderedDict()
_MARITE_OCTETI = 0
def _limitaMarite():
	"""Plafonul pozelor marite dupa memoria receptorului: 1/16 din MemTotal, intre 16 si 64 MB (Viper 4K V20, 822 MB: ~51 MB;
	receptoarele de 256-512 MB: 16-32 MB). Ce nu incape se mareste la nevoie, fara pregatire dinainte."""
	try:
		with open("/proc/meminfo") as f:
			for rand in f:
				if rand.startswith("MemTotal:"):
					return max(16 << 20, min(64 << 20, int(rand.split()[1]) * 1024 // 16))
	except (OSError, ValueError, IndexError):
		pass
	return 32 << 20


_MARITE_LIMITA = _limitaMarite()   # numai cat e legata o tableta (golesteMarite la ultima deconectare)
_LACAT_MARITE = threading.Lock()


def _octeti(im):
	return im.width * im.height * len(im.getbands())


def pozaMarita(cale, k, fond=False, numaiDacaIncape=False):
	"""Poza ecranului color marita de k ori (LANCZOS); k = 1 este poza nativa, neschimbata. `fond`: fondul intreg al
	ecranului, tinut RGB (3 octeti pe pixel, nu 4), Compozitie il face RGBA o data pe cadru. `numaiDacaIncape`: pregatirea
	dinainte nu scoate din memorie alte poze; intoarce None cand n-ar mai incapea."""
	global _MARITE_OCTETI
	versiune = _urmaresteResursa(cale)
	im = _poza(cale, versiune)
	if k == 1:
		return im
	cheie = (cale, versiune, round(k, 4), fond)
	marime = (max(1, int(round(im.width * k))), max(1, int(round(im.height * k))))
	with _LACAT_MARITE:
		rez = _MARITE.get(cheie)
		if rez is not None:
			_MARITE.move_to_end(cheie)
			return rez
		if numaiDacaIncape and _MARITE_OCTETI + marime[0] * marime[1] * (3 if fond else 4) > _MARITE_LIMITA:
			return None
	rez = im.resize(marime, Image.Resampling.LANCZOS)
	if fond:
		rez = rez.convert("RGB")
	octeti = _octeti(rez)
	with _LACAT_MARITE:
		if cheie not in _MARITE and octeti <= _MARITE_LIMITA:
			_MARITE[cheie] = rez
			_MARITE_OCTETI += octeti
			while _MARITE_OCTETI > _MARITE_LIMITA and len(_MARITE) > 1:
				_c, vechi = _MARITE.popitem(last=False)
				_MARITE_OCTETI -= _octeti(vechi)
	return rez


def pastreazaMarite(marimi):
	"""Pastreaza numai pozele marite pentru tabletele legate acum (`marimi`): dupa ce o tableta se roteste, pozele marimii
	vechi nu mai ocupa memoria de care au nevoie cele noi (altfel primul zap dupa rotire astepta secunde, .122 15.12)."""
	global _MARITE_OCTETI
	kuri = set(round(_asezareTableta(m, 2 if m[1] > m[0] else 1)[0], 4) for m in marimi)
	with _LACAT_MARITE:
		for cheie in [c for c in _MARITE if c[2] not in kuri]:
			_MARITE_OCTETI -= _octeti(_MARITE.pop(cheie))


def golesteMarite():
	"""Elibereaza pozele marite (ultima tableta s-a deconectat)."""
	global _MARITE_OCTETI
	with _LACAT_MARITE:
		_MARITE.clear()
		_MARITE_OCTETI = 0


@lru_cache(maxsize=32)
def _fontMarit(cale, marime):
	return _incarca(cale, marime)


class _DesenMarit:
	"""Desenul unui ecran color pe cadrul marit al tabletei: coordonatele si masuratorile raman ale ecranului LCD
	(manifestul 800x480), iar literele se rasterizeaza direct la marimea finala, deci raman clare."""

	def __init__(self, d, k):
		self.d, self.k = d, k

	def _xy(self, xy):
		return [v * self.k for v in xy]

	def textbbox(self, xy, text, font=None, anchor=None, **kw):
		# numai masurare, in coordonatele ecranului LCD
		return self.d.textbbox(xy, text, font=font, anchor=anchor, **kw)

	def text(self, xy, text, font=None, fill=None, anchor=None, **kw):
		lat = font.getlength(text) * self.k
		n = max(1, int(round(font.size * self.k)))
		f = _fontMarit(font.path, n)
		# rotunjirea literelor mari poate da un pixel in plus: textul nu iese din caseta lui
		while n > 1 and f.getlength(text) > lat + 1:
			n -= 1
			f = _fontMarit(font.path, n)
		self.d.text((xy[0] * self.k, xy[1] * self.k), text, font=f, fill=fill, anchor=anchor, **kw)

	def rectangle(self, box, **kw):
		self.d.rectangle(self._xy(box), **kw)

	def rounded_rectangle(self, box, radius=0, **kw):
		self.d.rounded_rectangle(self._xy(box), radius=radius * self.k, **kw)

	def ellipse(self, box, **kw):
		self.d.ellipse(self._xy(box), **kw)

	def line(self, xy, fill=None, width=1, **kw):
		self.d.line(self._xy(xy), fill=fill, width=max(1, int(round(width * self.k))), **kw)


def _grupe(ecran):
	grupe = OrderedDict()
	for t in ecran["text"]:
		grupe.setdefault(tuple(t["box"]), []).append(t)
	return list(grupe.values())


def _incape(text, f, latime):
	b = f.getbbox(text)
	return max(f.getlength(text), b[2]) - min(0, b[0]) <= latime


def _scurt(text, f, latime):
	if _incape(text, f, latime):
		return text
	parti = text.split()
	while len(parti) > 1:
		parti.pop()
		scurt = " ".join(parti) + "…"
		if _incape(scurt, f, latime):
			return scurt
	while text and not _incape(text + "…", f, latime):
		text = text[:-1]
	return text.rstrip() + "…" if text else ""


def _randuri(text, f, latime, linii):
	"""Cuvintele pe randuri (fara sa taie un cuvant); None cand nu incap pe `linii` randuri."""
	rez, rest = [], text.split()
	while rest:
		linie = rest.pop(0)
		if not _incape(linie, f, latime):
			return None
		while rest and _incape(linie + " " + rest[0], f, latime):
			linie += " " + rest.pop(0)
		rez.append(linie)
		if len(rez) > linii:
			return None
	return rez


def _cerneala(randuri, f, marime):
	"""(urcarea, coborarea, inaltimea) blocului: de la cea mai inalta litera a primului rand pana la cea mai joasa a
	ultimului, cu PAS_MARE intre randuri."""
	urca = max(-f.getbbox(l, anchor="ls")[1] for l in randuri)
	coboara = max(f.getbbox(l, anchor="ls")[3] for l in randuri)
	return urca, coboara, (len(randuri) - 1) * marime * PAS_MARE + urca + coboara


@lru_cache(maxsize=96)
def _asezareMare(text, familie, latime, inaltime, maxim, minim, linii):
	"""(marimea, randurile): cel mai mare corp de litera cu care textul incape intreg in caseta, pe cel mult `linii`
	randuri. Un singur rand e preferat cand e aproape la fel de mare. Daca nici la `minim` nu incape, ramane `minim`,
	cu ultimul rand scurtat cu „…”.
	Cautarea masoara cu un singur font, la REF_MARE, si socoteste proportional (latimea si inaltimea literelor cresc
	odata cu corpul); fontul adevarat se incarca numai pentru marimea gasita, ca sa fie sigur ca incape. Altfel la un
	zap se incarcau 15-22 de marimi de font pe firul interfetei (masurat pe PC: pana la 220 ms)."""
	fam = _familie(text, familie)
	ref = font(fam, REF_MARE)
	cuvinte = text.split()
	masurate = {}

	def latRef(t):
		if t not in masurate:
			b = ref.getbbox(t)
			masurate[t] = max(ref.getlength(t), b[2]) - min(0, b[0])
		return masurate[t]

	def estimat(marime, n):
		k = float(marime) / REF_MARE
		rez, rest = [], list(cuvinte)
		while rest:
			linie = rest.pop(0)
			if latRef(linie) * k > latime:
				return None
			while rest and latRef(linie + " " + rest[0]) * k <= latime:
				linie += " " + rest.pop(0)
			rez.append(linie)
			if len(rez) > n:
				return None
		urca, coboara, _t = _cerneala(rez, ref, REF_MARE)
		return rez if (len(rez) - 1) * marime * PAS_MARE + (urca + coboara) * k <= inaltime else None

	def potrivit(marime, n):
		f = font(fam, marime)
		r = _randuri(text, f, latime, n)
		return r if r is not None and _cerneala(r, f, marime)[2] <= inaltime else None

	cele_mai_mari = []
	for n in range(1, max(1, linii) + 1):
		jos, sus = int(minim), int(maxim)
		if estimat(jos, n) is None:
			continue
		while jos < sus:
			mijloc = (jos + sus + 1) // 2
			if estimat(mijloc, n) is not None:
				jos = mijloc
			else:
				sus = mijloc - 1
		cele_mai_mari.append((jos, n))
	if cele_mai_mari:
		mare = max(m for m, _n in cele_mai_mari)
		for marime, n in cele_mai_mari:
			if marime < mare * UNUL_DIN_DOUA:
				continue
			# proba cu fontul adevarat (rotunjirile lui pot da cativa pixeli in plus)
			for m in range(marime, max(int(minim), marime - 6) - 1, -1):
				r = potrivit(m, n)
				if r is not None:
					return m, tuple(r)
	# nici la minim: randurile care incap, ultimul scurtat
	f = font(fam, int(minim))
	cuvinte, rez = text.split(), []
	while cuvinte and len(rez) < max(1, linii) - 1:
		linie = cuvinte.pop(0)
		while cuvinte and _incape(linie + " " + cuvinte[0], f, latime):
			linie += " " + cuvinte.pop(0)
		rez.append(_scurt(linie, f, latime))
	if cuvinte:
		rez.append(_scurt(" ".join(cuvinte), f, latime))
	while len(rez) > 1 and _cerneala(rez, f, int(minim))[2] > inaltime:
		ultim = rez.pop()
		rez[-1] = _scurt(rez[-1] + " " + ultim, f, latime)
	return int(minim), tuple(rez)


class Compozitie:
	def __init__(self, scena, marime, sablon, k=1):
		# k > 1: acelasi ecran color, desenat marit pe tableta (randeazaTableta); marime ramane cea a LCD-ului
		self.s, self.marime, self.k = scena, marime, k
		self.e = manifest(marime)[sablon]
		self.root = os.path.join(dosar(), "orbita", "%dx%d" % marime)
		fond = self.e["background"]
		if scena.get("pagina") in ("canal", "schimbare_canal"):
			if not scena.get("canal", {}).get("sigla"):
				fond = self.e.get("background_no_picon", fond)
		elif scena.get("pagina") == "tema_mare":
			# fondul Orbita fara placa piconului: tot afisajul ramane pentru litere
			fond = self.e.get("background_no_picon", fond)
		self.im = (pozaMarita(os.path.join(self.root, fond), k, fond=True).convert("RGBA") if k != 1
			else pozaMarita(os.path.join(self.root, fond), k).copy())
		self.d = ImageDraw.Draw(self.im) if k == 1 else _DesenMarit(ImageDraw.Draw(self.im), k)
		self.grupe = _grupe(self.e)
		self.audit = []

	def text(self, text, box, size, familie="sans", color=T,
			align="left", baseline=None, linii=1, principal=False):
		text = " ".join(str(text or "").split()).replace("\u2212", "-")
		if not text:
			return True
		if _RTL.search(text):
			text = izoleazaUnitatea(text)
			if align in ALINIERE_DUPA_TEXT and deLaDreapta(text):
				# textul de la dreapta se aliniaza la dreapta, ca pe ecranul televizorului
				align = "right"
		x, y, w, h = [int(round(v)) for v in box]
		familie = _familie(text, familie)
		f = font(familie, size)
		pas = int(size * 1.25)
		if principal and not _incape(text, f, w):
			return False
		randuri = []
		for _i in range(linii - 1):
			if _incape(text, f, w):
				break
			cuvinte, linie = text.split(), ""
			while cuvinte and _incape((linie + " " + cuvinte[0]).strip(), f, w):
				linie = (linie + " " + cuvinte.pop(0)).strip()
			if not linie:
				break
			randuri.append(linie)
			text = " ".join(cuvinte)
		randuri.append(text if principal else _scurt(text, f, w))
		while len(randuri) > 1 and (len(randuri) - 1) * pas + size > h:
			ultim = randuri.pop()
			randuri[-1] = _scurt(randuri[-1] + " " + ultim, f, w)
		for i, linie in enumerate(randuri):
			b = self.d.textbbox((0, 0), linie, font=f, anchor="ls")
			lat, inalt = b[2] - b[0], b[3] - b[1]
			if principal and inalt > h:
				return False
			stanga = x + (w - lat) / 2 if align == "center" else x
			if align in ("right", "end"):
				stanga = x + w - lat
			baza = baseline if baseline is not None else y + (h - inalt) / 2 - b[1]
			if len(randuri) > 1:
				baza = y - b[1] + i * pas
			baza = min(y + h - b[3], max(y - b[1], baza))
			px, py = int(round(stanga - b[0])), int(round(baza))
			ink = self.d.textbbox((px, py), linie, font=f, anchor="ls")
			self.audit.append(dict(text=linie, box=[x, y, w, h], ink=list(ink), principal=principal, marime=size))
			if principal and (":" in linie or "%" in linie) and not _RTL.search(linie):
				for j, litera in enumerate(linie):
					culoare = C if litera == ":" else G if litera == "%" else color
					self.d.text((px + f.getlength(linie[:j]), py), litera,
						font=f, fill=culoare, anchor="ls")
			else:
				self.d.text((px, py), linie, font=f, fill=color, anchor="ls")
		return True

	def mare(self, text, box, familie="condensed", maxim=None, minim=None, linii=1, color=T,
			align="center", valign="center", principal=False):
		"""Textul cu cel mai mare corp care incape in caseta (_asezareMare); intoarce caseta cernelii sau None."""
		text = " ".join(str(text or "").split()).replace("\u2212", "-")
		if not text:
			return None
		x, y, w, h = [int(round(v)) for v in box]
		if w <= 0 or h <= 0:
			return None
		maxim = int(maxim or h)
		minim = int(min(maxim, minim or max(8, h // 4)))
		text = izoleazaUnitatea(text)
		marime, randuri = _asezareMare(text, familie, w, h, maxim, minim, linii)
		if align in ALINIERE_DUPA_TEXT and deLaDreapta(text):
			align = "right"
		fam = _familie(text, familie)
		f = font(fam, marime)
		urca, _coboara, total = _cerneala(randuri, f, marime)
		sus = y + (h - total) / 2.0
		if valign == "top":
			sus = y
		elif valign == "bottom":
			sus = y + h - total
		ink = None
		for i, linie in enumerate(randuri):
			b = f.getbbox(linie, anchor="ls")
			lat = b[2] - b[0]
			stanga = x + (w - lat) / 2.0 if align == "center" else (x + w - lat if align in ("right", "end") else x)
			px, py = int(round(stanga - b[0])), int(round(sus + urca + i * marime * PAS_MARE))
			bb = self.d.textbbox((px, py), linie, font=f, anchor="ls")
			self.audit.append(dict(text=linie, box=[x, y, w, h], ink=list(bb), principal=principal,
				marime=marime, mare=True))
			ink = bb if ink is None else (min(ink[0], bb[0]), min(ink[1], bb[1]), max(ink[2], bb[2]), max(ink[3], bb[3]))
			if principal and ":" in linie and not _RTL.search(linie):
				for j, litera in enumerate(linie):
					self.d.text((px + f.getlength(linie[:j]), py), litera, font=f,
						fill=C if litera == ":" else color, anchor="ls")
			else:
				self.d.text((px, py), linie, font=f, fill=color, anchor="ls")
		return ink

	def grup(self, i, text, **kw):
		if i >= len(self.grupe):
			return False
		t = self.grupe[i][0]
		args = dict(box=t["box"], size=t["size"], familie=t["font"],
			color=t["color"], align=t["align"], baseline=t["baseline"])
		args.update(kw)
		if i == 0 and args["size"] < 60 and (self.s.get("mut") or self.s.get("inregistrari")):
			box = list(args["box"])
			stanga, _mut, _fs, _m, _sus = self._locStari()
			box[2] = min(box[2], max(1, stanga - box[0] - _m))
			args["box"] = box
		return self.text(text, **args)

	def art(self, a, x=None, y=None, flip=False):
		if a.get("in_background"):
			return
		im = pozaMarita(os.path.join(self.root, a["file"]), self.k)
		if flip:
			im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
		x = a["box"][0] if x is None else x
		y = a["box"][1] if y is None else y
		self.im.alpha_composite(im, (round(x * self.k), round(y * self.k)))

	def icoane(self):
		for a in self.e["artwork"]:
			if a["role"] == "icon":
				self.art(a, flip=self.s.get("antena", {}).get("directie") == "vest"
					and a.get("native_box", a["box"])[2] > 50)

	def imagine(self, cale, box, mareste=True):
		if not cale:
			return False
		if cale.startswith("afisaj-color/"):
			cale = os.path.join(os.path.dirname(dosar()), cale)
		try:
			im = poza(cale)
		except (OSError, ValueError):
			return False
		x, y, w, h = [round(v * self.k) for v in box]
		k = min(w / im.width, h / im.height)
		if not mareste:
			# „nemarit” inseamna marimea de pe LCD; pe tableta cat ar avea pe LCD, marit cu ecranul
			k = min(k, self.k)
		im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.Resampling.LANCZOS)
		self.im.alpha_composite(im, (x + (w - im.width) // 2, y + (h - im.height) // 2))
		return True

	def bara(self):
		p = self.s.get("progres")
		if not self.s.get("bara", True) or p is None:
			return
		p = max(0, min(1, p))
		ordine = {"progress-track": 0, "progress-fill": 1,
			"progress-overlay": 2, "progress-cap": 3}
		for a in sorted(self.e["artwork"], key=lambda a: ordine.get(a["role"], 9)):
			role = a["role"]
			if role in ("progress-track", "progress-overlay"):
				self.art(a)
			elif role == "progress-fill" and p > 0:
				im = pozaMarita(os.path.join(self.root, a["file"]), self.k)
				cx, cy, w, h = a["content_box"]
				# Taiem fotografia barei, fara a intinde gradientul.
				im = im.crop((0, 0, min(im.width, round((cx + w * p) * self.k)), im.height))
				self.im.alpha_composite(im, (round(a["box"][0] * self.k), round(a["box"][1] * self.k)))
			elif role == "progress-cap" and p > 0:
				b = a.get("data_box")
				if b:
					cx = a["content_box"][0]
					cw = a["content_box"][2]
					self.art(a, x=b[0] + b[2] * p - cw / 2 - cx)

	def _locStari(self):
		w, h = self.marime
		m, fs, sus = {400: (12, 14, 12), 480: (16, 16, 16), 800: (32, 24, 24)}[w]
		n = self.s.get("inregistrari", 0)
		stanga = w - m - (fs * 4.6 if n else 0)
		mut = None
		if self.s.get("mut") and self.s["pagina"] != "volum":
			text = _("MUT")
			familie = _familie(text, "sans")
			latime = min(w * .30, max(fs * 3.2, font(familie, fs).getlength(text) + 2))
			x = stanga - (fs * .3 if n else 0) - latime
			marime = _marimeText(text, familie, fs, latime, fs * 1.5)
			mut = (text, (x, sus, latime, fs * 1.5), marime)
			stanga = x
		return stanga, mut, fs, m, sus


	def stari(self):
		w, h = self.marime
		_stanga, mut, fs, m, sus = self._locStari()
		n = self.s.get("inregistrari", 0)
		if n:
			self.text("REC" + (" %d" % n if n > 1 else ""),
				(w - m - fs * 4.6, sus, fs * 4.6, fs * 1.5), fs, color=R, align="right")
		if mut:
			self.text(mut[0], mut[1], mut[2], color=S, align="right")


def _temperature(t):
	return str(t or "").replace("°C", "").replace("°F", "").replace("K", "").replace("\u2212", "-")


def _sablon(s, w):
	p = s.get("pagina", "generic")
	if p == "canal":
		c = s.get("canal", {})
		if len(c.get("numar", "")) >= (4 if w == 400 else 5):
			return "03-canal-cinci-cifre"
		if not c.get("emisiune") or not c["emisiune"].get("titlu"):
			return "03-canal-fara-epg"
		return "03-canal"
	if p == "volum":
		return "05-volum-mut" if s.get("mut") else "05-volum"
	if p == "actualizare":
		return "09-actualizare-fara-procent" if s.get("progres") is None else "09-actualizare"
	if p == "tema_mare":
		return "03-canal"
	return {"ceas": "01-ceas", "ceas_vreme": "02-ceas-vreme",
		"vreme": "04-vreme", "asteptare": "08-asteptare", "personaj": "00-personaj",
		"inregistrare": "07-inregistrare", "inregistrare_esuata": "07-inregistrare-esuata",
		"lipsa_semnal": "07-lipsa-semnal", "antena": "09-antena",
		"schimbare_canal": "06-schimbare-canal"}.get(p, "01-ceas")


def _weather_icon(c, cod, box, original=""):
	# Folosim simbolul starii reale, niciodata prognoza dintr-un exemplu.
	k = None
	if cod in (1, 2):
		k = "partial"
	elif cod == 3:
		k = "nori"
	elif cod in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
		k = "ploaie"
	elif cod in (71, 73, 75, 77, 85, 86):
		k = "zapada"
	path = os.path.join(c.root, "vreme-" + k + ".png") if k else ""
	if path:
		_urmaresteResursa(path)
	if path and os.path.isfile(path) and c.imagine(path, box, mareste=False):
		return
	if original:
		if os.environ.get("HDS_IMAGINE") and original.startswith("/usr/share/enigma2/"):
			original = os.path.join(os.environ["HDS_IMAGINE"], "data",
				original[len("/usr/share/enigma2/"):])
		c.imagine(original, box)


def _vreme(c):
	s, w = c.s, c.marime[0]
	v = s.get("vreme", {})
	c.grup(0, v.get("oras") or _("Vremea"))
	unitate = "K" if v.get("temperatura_text", "").endswith("K") else (
		"°F" if v.get("temperatura_text", "").endswith("F") else "°C")
	c.grup(1, (_("Ultima citire") if v.get("veche") else _("Azi")) + ", " + unitate)
	locuri = {400: ((12, 80, 240, 120), (12, 204, 20, 20), [(276, 76, 32, 32), (276, 176, 32, 32)]),
		480: ((16, 104, 248, 120), (16, 240, 64, 64), [(300, 108, 40, 40), (300, 236, 40, 40)]),
		800: ((32, 144, 416, 192), (32, 352, 88, 88), [(664, 96, 72, 72), (664, 296, 72, 72)])}[w]
	if not c.grup(2, _temperature(v.get("temperatura_text")), principal=True):
		_weather_icon(c, v.get("cod"), locuri[0], v.get("pictograma"))
		detail = " ".join(dict.fromkeys((v.get("temperatura_text", ""), s.get("detaliu", ""))))
	else:
		detail = s.get("detaliu", "")
	if not v.get("disponibila"):
		detail = _("Fără date")
	args = dict(linii=2, color=G if v.get("veche") else S)
	if v.get("veche"):
		args["size"] = {400: 16, 480: 20, 800: 28}[w]
	if w == 400:
		args["box"] = (36, 204, 216, 24)
	c.grup(3, detail, **args)
	if locuri[1] and v.get("disponibila"):
		_weather_icon(c, v.get("cod"), locuri[1], v.get("pictograma"))
	zile = v.get("zile", [])
	for i in range(2):
		z = zile[i + 1] if len(zile) > i + 1 else {}
		eticheta = z.get("eticheta", _("Fără date"))
		if w == 800 and not z.get("data"):
			c.grup(4 + 2 * i, eticheta, box=(496, 96 + i * 200, 256, 40))
		else:
			t = c.grupe[4 + 2 * i][0]
			size = _marimeText(eticheta, _familie(eticheta, t["font"]),
				t["size"], t["box"][2], t["box"][3])
			c.grup(4 + 2 * i, eticheta, size=size)
		mini, maxi = _temperature(z.get("min_text")), _temperature(z.get("max_text"))
		val = maxi if w == 400 else " / ".join(a for a in (mini, maxi) if a)
		if val:
			c.grup(5 + 2 * i, val, align="right" if w == 400 else "center")
		elif z.get("data"):
			b = c.grupe[5 + 2 * i][0]["box"]
			text = _("Fără date")
			familie = _familie(text, "sans")
			# Cuvintele incap intregi pe doua randuri; temperaturile nu se micsoreaza.
			size = min(_marimeText(cuvant, familie,
				{400: 14, 480: 16, 800: 24}[w], b[2], b[3])
				for cuvant in text.split())
			c.text(text, b, size, linii=2)
		_weather_icon(c, z.get("cod"), locuri[2][i], z.get("pictograma"))


def _temaMare(c):
	"""Temele mari: numele canalului, piconul si ora cu literele cele mai mari care incap (citite de la 3 m pe
	afisajele de 480x320). Fara bara si fara secunde: cadrul se schimba numai cu ora, canalul sau emisiunea."""
	s, (w, h) = c.s, c.marime
	m = {400: 12, 480: 16, 800: 32}[w]
	# randul de sus ramane al semnelor MUT si REC (si al punctului din fondul Orbita): literele mari incep sub el,
	# la fel cu semnele sau fara ele, ca pagina sa nu sara cand apare un semn
	_stanga, _mut, fs, _m, sus_st = c._locStari()
	sus = int(sus_st + fs * 1.5)
	lat = w - 2 * m
	jos = h - m
	ch = s.get("canal") or {}
	nume = ch.get("nume", "")
	ceas = s.get("ceas") or "--:--"
	tema = s.get("tema")

	def ceasul(box):
		return c.mare(ceas, box, "condensed", maxim=box[3] * 1.4, minim=box[3] // 3, principal=True)

	if tema == "canal_progres_ora":
		c.mare(nume, (m, sus, lat, int(h * .30)), maxim=h * .23, minim=int(h * .08), linii=2)
		_baraEmisiune(c, (m, int(h * .53), lat, max(6, int(h * .05))))
		inaltime = int(h * .23)
		c.mare(s.get("tuner", ""), (m, jos - inaltime, int(lat * .25), inaltime),
			maxim=h * .15, minim=int(h * .06))
		ceasul((m + int(lat * .35), jos - inaltime, int(lat * .65), inaltime))
		return
	if not nume and tema != "ora_urmatoarea":
		# fara canal (filme, redare): numai ora, cat tot afisajul
		ceasul((m, sus, lat, jos - sus))
		return
	if tema in ("picon_ora", "picon_emisiune", "picon_ora_emisiune"):
		_temaPicon(c, tema, m, sus, lat, jos, ceasul)
		return
	if tema == "picon_mare":
		hn, linii = int(h * .30), 1
		fam = _familie(nume, "condensed")
		if _asezareMare(nume, fam, lat, hn, int(hn * 1.2), int(h * .11), 1)[0] < h * .17:
			# numele lung: doua randuri, piconul ceva mai mic
			hn, linii = int(h * .40), 2
		if ch.get("sigla") and c.imagine(ch["sigla"], (m, sus, lat, jos - hn - int(h * .03) - sus)):
			c.mare(nume, (m, jos - hn, lat, hn), maxim=hn * 1.2, minim=int(h * .11), linii=linii)
			return
		# fara picon: numai numele, cat tot afisajul
		c.mare(nume, (m, sus, lat, jos - sus), maxim=h * .42, minim=int(h * .11), linii=3)
		return
	if tema == "text_mare":
		hc = int((jos - sus) * .50)
		ceasul((m, sus, lat, hc))
		c.mare(nume, (m, sus + hc + int(h * .04), lat, jos - sus - hc - int(h * .04)),
			maxim=h * .40, minim=int(h * .11), linii=2)
		return
	# ora_urmatoarea: ora mare, apoi emisiunea urmatoare (ora ei si titlul), toate citite de departe
	urm, e = ch.get("urmatoarea") or {}, ch.get("emisiune") or {}
	if urm.get("titlu"):
		eticheta = _("Urmează") + " " + (urm.get("interval") or "").split(" - ")[0]
		titlu = urm["titlu"]
	elif e.get("titlu"):
		eticheta, titlu = (e.get("interval") or ""), e["titlu"]
	else:
		eticheta, titlu = "", nume or _("Program indisponibil")
	eticheta = eticheta.strip()
	g, ht = int(h * .02), int(h * .26)
	he = int(h * .19) if eticheta else 0
	hc = jos - sus - ht - he - (2 * g if eticheta else g)
	ceasul((m, sus, lat, hc))
	y = sus + hc + g
	if eticheta:
		c.mare(eticheta, (m, y, lat, he), maxim=he * 1.4, minim=int(h * .08), color=C)
		y += he + g
	c.mare(titlu, (m, y, lat, jos - y), maxim=h * .32, minim=int(h * .09), linii=2)


def _baraEmisiune(c, box):
	"""Bara de progres a emisiunii de acum in temele cu picon: pista si plinul, cu capete rotunde; numai cu
	„Bara de progres colorată” (scena["bara"]) si cand emisiunea are progres (ora sigura, emisiunea in desfasurare)."""
	p = c.s.get("progres")
	if not c.s.get("bara") or p is None:
		return False
	x, y, w, h = [int(round(v)) for v in box]
	r = h // 2
	c.d.rounded_rectangle((x, y, x + w - 1, y + h - 1), radius=r, fill=PISTA_BARA)
	plin = int(round(w * max(0.0, min(1.0, float(p)))))
	if plin >= h:
		c.d.rounded_rectangle((x, y, x + plin - 1, y + h - 1), radius=r, fill=C)
	elif plin > 0:
		c.d.ellipse((x, y, x + h - 1, y + h - 1), fill=C)
	return True


def _temaPicon(c, tema, m, sus, lat, jos, ceasul):
	"""Temele cu picon alese de om: piconul si ora (picon_ora), piconul si emisiunea de acum (picon_emisiune), piconul,
	ora si emisiunea de acum (picon_ora_emisiune); sub emisiune bara ei de progres (_baraEmisiune). Fara picon: textele
	iau si locul lui; fara emisiune: numele canalului in locul titlului."""
	s, (w, h) = c.s, c.marime
	ch = s.get("canal") or {}
	nume = ch.get("nume", "")
	sigla = ch.get("sigla", "")
	e = ch.get("emisiune") or {}
	titlu = e.get("titlu") or nume or _("Program indisponibil")
	g = int(h * .03)
	if tema == "picon_ora":
		hc = int((jos - sus) * .42)
		if sigla and c.imagine(sigla, (m, sus, lat, jos - sus - hc - g)):
			ceasul((m, jos - hc, lat, hc))
		else:
			ceasul((m, sus, lat, jos - sus))
		return
	bara = bool(s.get("bara")) and s.get("progres") is not None and bool(e.get("titlu"))
	hb = max(6, int(h * .035)) if bara else 0
	jos_text = jos - (hb + g if bara else 0)
	ht = int((jos - sus) * (.36 if tema == "picon_emisiune" else .32))
	sus_text = jos_text - ht
	if tema == "picon_emisiune":
		are = bool(sigla) and c.imagine(sigla, (m, sus, lat, sus_text - g - sus))
		if not are:
			sus_text = sus
	else:
		# randul de sus: piconul in stanga, ora in dreapta; fara picon, ora pe tot randul
		hr = sus_text - g - sus
		lp = int(lat * .46)
		if sigla and c.imagine(sigla, (m, sus, lp, hr)):
			ceasul((m + lp + g, sus, lat - lp - g, hr))
		else:
			ceasul((m, sus, lat, hr))
	c.mare(titlu, (m, sus_text, lat, jos_text - sus_text), maxim=h * .30, minim=int(h * .09), linii=2)
	if bara:
		_baraEmisiune(c, (m, jos - hb, lat, hb))


def _dreamtwo(scena):
	# Three readable rows at the panel's native aspect ratio, without large assets.
	im = Image.new("RGB", (240, 80), "black")
	if scena.get("stins"):
		return im
	draw = ImageDraw.Draw(im)
	def rand(text, y, size, culoare):
		text = " ".join(str(text or "").split())
		f = font(_familie(text, "condensed"), size)
		text = _scurt(text, f, 232)
		b = f.getbbox(text)
		x = max(4, (240 - int(f.getlength(text))) // 2)
		draw.text((x, y - b[1]), text, font=f, fill=culoare)
	canal = scena.get("canal") or {}
	ep = canal.get("emisiune") or {}
	rand(scena.get("ceas") or "--:--", 2, 30, T)
	rand(canal.get("nume") or scena.get("titlu") or "HD Satelit", 35, 18, C)
	rand(ep.get("titlu") or scena.get("detaliu") or scena.get("valoare") or scena.get("data"), 57, 14, T)
	p = scena.get("progres")
	if isinstance(p, (int, float)) and 0 <= p <= 1:
		draw.rectangle((4, 76, 235, 79), fill=PISTA_BARA)
		if p > 0:
			draw.rectangle((4, 76, 4 + int(231 * p), 79), fill=C)
	if scena.get("inregistrari"):
		draw.rectangle((232, 2, 237, 7), fill=R)
	return im


def _compact(scena):
	# A native layout for the small color panel. No large-screen resources are required.
	im = Image.new("RGB", (96, 64), "black")
	if scena.get("stins"):
		return im
	draw = ImageDraw.Draw(im)
	def rand(text, y, size, culoare):
		text = " ".join(str(text or "").split())
		f = font(_familie(text, "condensed"), size)
		text = _scurt(text, f, 92)
		b = f.getbbox(text)
		x = max(2, (96 - int(f.getlength(text))) // 2)
		draw.text((x, y - b[1]), text, font=f, fill=culoare)
	ceas = scena.get("ceas") or "--:--"
	canal = scena.get("canal") or {}
	rand(ceas, 2, 24, T)
	rand(canal.get("nume") or scena.get("titlu") or "HD Satelit", 30, 12, C)
	epg = canal.get("emisiune") or {}
	detaliu = epg.get("titlu") if canal else scena.get("valoare")
	rand(detaliu or scena.get("detaliu") or scena.get("data"), 46, 10, T)
	progres = scena.get("progres")
	if isinstance(progres, (int, float)) and 0 <= progres <= 1:
		draw.rectangle((2, 61, 93, 63), fill=PISTA_BARA)
		if progres > 0:
			draw.rectangle((2, 61, 2 + int(91 * progres), 63), fill=C)
	if scena.get("inregistrari"):
		draw.rectangle((91, 2, 95, 6), fill=R)
	return im


def randeazaSatfinder(scena, marime, audit=None):
	"""Doua bare mari cu aceleasi procente ca Satfinder, inclusiv valoarea indisponibila."""
	w, h = marime
	im = Image.new("RGB", marime, "#0C1828")
	d = ImageDraw.Draw(im)
	def text(value, x, y, size, color=T):
		f = font("regular", max(8, int(size)))
		d.text((int(x), int(y)), value, font=f, fill=color)
	text(scena.get("titlu", ""), w * .05, h * .03, h * .09)
	for i, (cheie, nom) in enumerate((("calitate", "SNR"), ("nivel", "AGC"))):
		v = scena.get(cheie)
		if not isinstance(v, (int, float)) or not math.isfinite(v):
			v = None
		v = max(0, min(100, v)) if v is not None else None
		y = h * (.22 + .34 * i)
		text(nom, w * .05, y, h * .11)
		text("--" if v is None else "%d%%" % round(v), w * .55, y, h * .12)
		box = (int(w * .05), int(y + h * .15), int(w * .95), int(y + h * .29))
		d.rectangle(box, fill=PISTA_BARA)
		if v is not None and v > 0:
			d.rectangle((box[0], box[1], box[0] + int((box[2] - box[0]) * v / 100), box[3]), fill=C)
		if audit is not None:
			audit.append(dict(bara=cheie, procent=v, box=list(box)))
	return im


def randeaza(scena, marime=(480, 320), audit=None, k=1):
	"""Ecranul color al LCD-ului de `marime`. k > 1: acelasi ecran, marit pe tableta (randeazaTableta); cadrul are atunci
	marimea LCD-ului inmultita cu k, iar `audit` ramane in coordonatele LCD-ului."""
	marime = tuple(marime)
	if scena.get("pagina") == "satfinder":
		return randeazaSatfinder(scena, marime, audit)
	if scena.get("pagina") == "panou":
		return randeazaPanou(scena, marime, audit)
	if marime not in MARIMI:
		raise ValueError("Rezolutie fara compozitie nativa: %s" % (marime,))
	if marime == (240, 80):
		return _dreamtwo(scena)
	if marime == (96, 64):
		return _compact(scena)
	s = scena
	w, h = marime
	if s.get("stins"):
		return Image.new("RGB", marime, "black")
	c = Compozitie(s, marime, _sablon(s, w), k)
	p = s.get("pagina", "generic")
	if p in ("ceas", "ceas_vreme", "asteptare"):
		gi = 1 if p in ("ceas", "asteptare") else 0
		if p == "ceas":
			c.icoane()
			c.grup(0, "HD Satelit", box=(c.grupe[0][0]["run_box"][0],
				c.grupe[0][0]["box"][1], w * .65, c.grupe[0][0]["box"][3]))
		c.grup(gi, s.get("valoare") or s.get("ceas", "--:--"), principal=True, align="center")
		data = " · ".join(x for x in (s.get("ziua"), s.get("data")) if x)
		if p == "asteptare":
			data = s.get("detaliu") or data
		elif p == "ceas_vreme":
			data = s.get("data", "")
			parti = data.split()
			if len(parti) >= 3 and parti[-1].isdigit():
				data = " ".join(parti[:-1])
		if s.get("perioada"):
			data = s["perioada"] + " · " + data
		c.grup(gi + 1, data)
		if p == "ceas_vreme":
			v = s.get("vreme", {})
			temperatura = v.get("temperatura_text", "")
			unitate = "K" if temperatura.endswith("K") else "°F" if temperatura.endswith("F") else "°"
			gi_temp = 3 if w == 400 else 2
			t = c.grupe[gi_temp][0]
			f = font(t["font"], t["size"])
			text_temp = _temperature(temperatura) + unitate
			localitate = v.get("oras", "")
			if not _incape(text_temp, f, t["box"][2]):
				text_temp = _temperature(temperatura)
				localitate += " · " + unitate
			if _incape(text_temp, f, t["box"][2]):
				c.grup(gi_temp, text_temp, align="right", principal=True)
			else:
				localitate = temperatura + " · " + v.get("oras", "")
			c.grup(2 if w == 400 else 3, localitate)
			box = {400: (260, 168, 40, 40), 480: (312, 192, 56, 56), 800: (544, 264, 80, 80)}[w]
			_weather_icon(c, v.get("cod"), box, v.get("pictograma"))
	elif p == "canal":
		ch = s.get("canal", {})
		long = len(ch.get("numar", "")) >= (4 if w == 400 else 5)
		c.grup(0, ch.get("nume", ""))
		c.grup(2 if long else 1, ch.get("numar", ""), principal=True)
		pg = 1 if long else 2
		pb = c.grupe[pg][0]["box"]
		are_sigla = False
		if not long or not (s.get("mut") or s.get("inregistrari")):
			are_sigla = c.imagine(ch.get("sigla"), pb)
		if not are_sigla and not long:
			c.grup(pg, ch.get("nume", ""), linii=2, size={400: 20, 480: 24, 800: 36}[w])
		e = ch.get("emisiune") or {}
		c.grup(3, e.get("titlu") or _("Program indisponibil"))
		n = ch.get("urmatoarea") or {}
		urm = ""
		if n.get("titlu"):
			urm = _("Urmează") + " " + n.get("interval", "").split(" - ")[0] + " · " + n["titlu"]
		# La 400, singurul rand de jos da prioritate programului urmator.
		c.grup(4, urm if w == 400 and urm else e.get("interval", ""))
		if w != 400 and urm:
			c.grup(5, urm)
		if e.get("titlu"):
			c.bara()
	elif p == "vreme":
		_vreme(c)
	elif p == "volum":
		c.icoane()
		c.grup(0, _("Volum"))
		valoare = s.get("valoare", "")
		args = {}
		if s.get("mut"):
			t = c.grupe[1][0]
			familie = _familie(valoare, t["font"])
			args["size"] = _marimeText(valoare, familie, t["size"],
				t["box"][2], t["box"][3])
		c.grup(1, valoare, principal=True, **args)
		c.grup(2, (_("Sunet oprit") + " · " + str(s.get("volum", "")))
			if s.get("mut") else _("Nivelul volumului"))
		c.bara()
	elif p == "schimbare_canal":
		ch = s.get("canal", {})
		c.grup(0, _("Canal"))
		c.grup(1, s.get("valoare", ""), principal=True, align="center")
		if ch.get("confirmat"):
			c.imagine(ch.get("sigla"), c.grupe[2][0]["box"])
			c.grup(3, ch.get("nume", ""), linii=2)
	elif p == "personaj":
		b = next(a for a in c.e["artwork"] if a["role"] == "character")
		if not c.imagine(s.get("imagine"), b["data_box"]):
			c.art(b)
	elif p == "inregistrare":
		c.icoane()
		n = s.get("inregistrari", 0)
		c.grup(0, (_("Înregistrări active: %d") % n) if n > 1 else _("Înregistrare"))
		c.grup(1, "REC", principal=True)
		c.grup(2, s.get("canal", {}).get("nume") or s.get("detaliu", ""))
		c.grup(3, s.get("durata", ""))
	elif p in ("inregistrare_esuata", "lipsa_semnal"):
		c.icoane()
		g = 2 if p == "inregistrare_esuata" else 1
		c.grup(0, _("Înregistrare") if p == "inregistrare_esuata" else s.get("canal", {}).get("nume", ""))
		c.grup(g, _("Înregistrarea a eșuat") if p == "inregistrare_esuata" else _("Lipsă semnal"))
		c.grup(g + 1, s.get("detaliu", "") if p == "inregistrare_esuata" else _("Verifică antena și cablul"))
	elif p in ("actualizare", "antena"):
		c.icoane()
		first = c.grupe[0][0]
		box = list(first["box"])
		offset = {400: 30, 480: 36, 800: 48}[w]
		box[0] += offset
		box[2] -= offset
		c.grup(0, s.get("titlu", ""), box=box)
		if p == "actualizare" and s.get("progres") is not None:
			c.grup(1, str(round(s["progres"] * 100)) + "%", principal=True, align="center")
			c.grup(len(c.grupe) - 1, s.get("detaliu") or _("Nu opri receptorul"))
			c.bara()
		else:
			text = s.get("detaliu") or _("Nu opri receptorul")
			if p == "antena":
				d = s.get("antena", {}).get("directie")
				text = " · ".join(t for t in ((_('Spre vest') if d == "vest" else _("Spre est") if d == "est" else ""),
					s.get("valoare", ""), s.get("detaliu", "")) if t)
			c.grup(1, text)
	elif p == "tema_mare":
		_temaMare(c)
	elif p == "picon":
		m = {400: 12, 480: 16, 800: 32}[w]
		c.imagine(s.get("imagine"), (m, h * .18, w - 2 * m, h * .62))
		if s.get("picon_mode") != "singur":
			c.text(s.get("titlu", ""), (m, m, w - 2 * m, h * .12), {400: 20, 480: 24, 800: 36}[w])
			c.grup(2, s.get("ceas", "--:--"), align="center")
	else:
		c.grup(0, s.get("titlu", ""))
		c.text(s.get("valoare", ""), {400: (12, 55, 376, 132),
			480: (16, 72, 448, 160), 800: (32, 96, 736, 248)}[w],
			{400: 30, 480: 40, 800: 64}[w], linii=3, align="center")
	c.stari()
	if audit is not None:
		audit.extend(c.audit)
	return c.im.convert("RGB")


def randeazaPanou(scena, marime, audit=None):
	"""Casete independente, decupate inainte de lipire; acelasi desen pe toate iesirile."""
	from PIL import ImageOps
	import math
	import datetime
	from Components.HdsAfisajDate import calePanou
	w, h = marime
	if not (32 <= w <= 1920 and 32 <= h <= 1920 and w * h <= 2073600):
		raise ValueError("Rezolutie nevalida")
	im = Image.new("RGB", marime, "#0C1828")
	date = scena.get("panou") or {}
	canal = date.get("canal") or {}
	curent, apoi = canal.get("emisiune") or {}, canal.get("urmatoarea") or {}
	film = date.get("redare") or {}
	texte = dict(date, canal=canal.get("nume", ""), acum=curent.get("titlu", ""),
		apoi=apoi.get("titlu", ""), inregistrari=" · ".join(str(v) for v in
			(date.get("inregistrari", 0), date.get("nume_inregistrare"),
			(date.get("programare") or {}).get("nume")) if v is not None and v != ""),
		redare="%s  %s / %s" % (canal.get("nume", ""),
			"%d:%02d" % divmod(int(film.get("poz", 0)), 60), "%d:%02d" % divmod(int(film.get("lung", 0)), 60)))
	texte["agenda"] = "\n".join((datetime.datetime.fromtimestamp(v["ora"]).strftime("%d.%m" if v.get("zi") else "%d.%m %H:%M") + " " + v["titlu"]) for v in (date.get("agenda") or [])[:3])
	texte["posta"] = (_("Mesaje necitite") + ": " + str(date["posta"])) if date.get("posta") is not None and date.get("posta") != "" else ""
	for e in scena.get("elemente", []):
		if not e["da"]:
			continue
		id_ = e["id"]
		if id_ in ("fotografii", "text_fisier", "text_internet", "analogic", "luna", "agenda", "imagine_internet", "coperta", "statie_meteo", "telefon", "posta", "audio") and scena.get("optiuni", {}).get("panou_" + id_) != "da":
			continue
		x, y = round(e["x"] * w / 100), round(e["y"] * h / 100)
		lat, alt = max(1, round(e["w"] * w / 100)), max(1, round(e["h"] * h / 100))
		lat, alt = min(lat, w - x), min(alt, h - y)
		if lat <= 0 or alt <= 0:
			continue
		stil = e.get("stil") or {}
		rotire = stil.get("rotire", 0)
		final = lat, alt
		if rotire in (90, 270):
			lat, alt = alt, lat
		culoare = stil.get("culoare", C if id_ == "ora" else T)
		caseta = Image.new("RGB", (lat, alt), stil.get("fundal", "#0C1828"))
		fundal = calePanou(stil.get("imagine", ""))
		if fundal:
			_urmaresteResursa(stil["imagine"])
			_urmaresteResursa(fundal)
			try:
				with Image.open(fundal) as sursa:
					if sursa.width * sursa.height <= 20000000:
						sursa.draft("RGB", (lat, alt))
						caseta.paste(ImageOps.fit(ImageOps.exif_transpose(sursa).convert("RGB"), (lat, alt)))
			except (OSError, ValueError, Image.DecompressionBombError):
				pass
		d = ImageDraw.Draw(caseta)
		if id_ in ("picon", "fotografii", "imagine_internet", "coperta"):
			cale = canal.get("sigla") if id_ == "picon" else date.get(id_)
			if cale:
				_urmaresteResursa(cale)
				try:
					with Image.open(cale) as sursa:
						if sursa.width * sursa.height <= 20000000:
							sursa.draft("RGB", (lat, alt))
							p = ImageOps.contain(ImageOps.exif_transpose(sursa).convert("RGB"), (lat, alt))
							caseta.paste(p, ((lat - p.width) // 2, (alt - p.height) // 2))
				except (OSError, ValueError, Image.DecompressionBombError):
					pass
		elif id_ == "analogic":
			ora = date.get("analogic")
			if ora:
				cx, cy = lat / 2, alt / 2
				r = max(1, min(lat, alt) / 2 - 2)
				d.ellipse((cx-r, cy-r, cx+r, cy+r), outline=culoare, width=max(1, round(r/30)))
				for i in range(12):
					a = i * math.pi / 6
					d.line((cx+.86*r*math.sin(a),cy-.86*r*math.cos(a),cx+.96*r*math.sin(a),cy-.96*r*math.cos(a)),fill=culoare,width=max(1,round(r/40)))
				for fractie, lungime, grosime in (((ora["ora"] % 12 + ora["minut"] / 60) / 12, .55, .045), (ora["minut"] / 60, .82, .025)):
					a = fractie * 2 * math.pi
					d.line((cx, cy, cx+lungime*r*math.sin(a), cy-lungime*r*math.cos(a)), fill=culoare, width=max(1,round(r*grosime)))
		elif id_ == "luna":
			luna = date.get("luna")
			if luna:
				r = max(1, min(lat, alt) / 2 - 2);cx, cy=lat/2,alt/2
				d.ellipse((cx-r,cy-r,cx+r,cy+r),fill="#263448")
				faza=luna["faza"];c=math.cos(faza*2*math.pi)
				for yy in range(max(0,int(cy-r)),min(alt,int(cy+r)+1)):
					m=r*math.sqrt(max(0,1-((yy-cy)/r)**2))
					x1,x2=(cx+c*m,cx+m) if faza<.5 else (cx-m,cx-c*m)
					if x2>x1:d.line((x1,yy,x2,yy),fill=culoare)
		elif id_ == "progres":
			v = film.get("poz", 0) / film["lung"] if film.get("lung", 0) > 0 else curent.get("progres")
			d.rectangle((0, 0, lat - 1, alt - 1), fill=PISTA_BARA)
			if isinstance(v, (int, float)) and v > 0:
				d.rectangle((0, 0, min(lat - 1, int(lat * v)), alt - 1), fill=stil.get("culoare", C))
		elif id_ == "calendar":
			cal = date.get("calendar") or {}
			sapt = cal.get("saptamani") or []
			if sapt:
				f = font("sans", max(1, min(lat // 19, alt // (len(sapt) + 3))))
				d.text((1, 0), "%s %s" % (cal.get("luna", ""), cal.get("an", "")), font=f, fill=stil.get("culoare", C))
				for rand, valori in enumerate([cal.get("zile", [])] + sapt):
					for col, v in enumerate(valori):
						if not v:
							continue
						px, py = col * lat // 7, (rand + 1) * alt // (len(sapt) + 2)
						d.text((px, py), str(v), font=f, fill=stil.get("culoare", G if v == cal.get("azi") else T))
		else:
			text = str(texte.get(id_) or "")
			maxim = max(1, min(alt, stil.get("font", 0) or alt))
			familie = _familie(text, "sans")
			jos, sus = 1, maxim
			while jos < sus:
				size = (jos + sus + 1) // 2
				f = font(familie, size)
				linii = _randuri(text, f, lat, 3)
				if linii is not None and len(linii) * (size * 1.3) <= alt and all(f.getlength(r) <= lat for r in linii):
					jos = size
				else:
					sus = size - 1
			size = jos
			f = font(familie, size)
			linii = _randuri(text, f, lat, 3) or [_scurt(text, f, lat)]
			for i, rand in enumerate(linii):
				b = f.getbbox(rand)
				liber = max(0, lat - f.getlength(rand))
				px = 0 if stil.get("aliniere") == "left" else liber if stil.get("aliniere") == "right" else liber / 2
				py = i * size * 1.3 - b[1]
				d.text((px, py), rand, font=f, fill=culoare)
		if rotire:
			caseta = caseta.rotate(-rotire, expand=True)
		im.paste(caseta, (x, y))
		if audit is not None:
			audit.append(dict(element=id_, box=[x, y, *final]))
	return im


# Tableta sau telefonul ca afisaj color (AFC1512A, Eduard 30.11 22:58: „un fel de afisaj color ca la Dreambox si altele,
# cu grafica marita ca la acelea”): ACELEASI ecrane color ale LCD-ului (manifestul cel mai mare, 800x480), desenate marit
# la rezolutia tabletei. Culcat: un ecran cat tot ecranul. In picioare: ecranul de acum sus si, sub el, al doilea ecran
# color (ora, vremea sau canalul), ca tableta sa fie plina si totul sa se vada dintr-o privire.
TABLETA_BAZA = (800, 480)
TABLETA_FOND = "#0C1828"


def _asezareTableta(marime, n):
	"""(k, latimea, inaltimea, x, y, golul) pentru n ecrane 800x480 asezate unul sub altul, cat mai mari."""
	w, h = marime
	bw, bh = TABLETA_BAZA
	gol = int(round(min(w, h) * .025)) if n > 1 else 0
	k = min(w / float(bw), (h - gol * (n - 1)) / float(bh * n))
	pw, ph = int(round(bw * k)), int(round(bh * k))
	return k, pw, ph, (w - pw) // 2, (h - n * ph - (n - 1) * gol) // 2, gol


# Ecranele care apar cel mai des pe tableta (canalul la zap, ceasul, volumul, asteptarea): pozele lor marite se pregatesc
# dupa legarea tabletei, cate una, cand nu se deseneaza nimic, ca primul zap sa nu astepte marirea fondului (0,45-0,85 s pe
# Viper 4K V20, masurat 15.12).
INCALZITE = ("03-canal", "03-canal-fara-epg", "06-schimbare-canal", "01-ceas", "02-ceas-vreme", "05-volum", "08-asteptare")


def deIncalzit(marime):
	"""(cale, k, fond) pentru pozele ecranelor INCALZITE la marimea tabletei (doua ecrane cand sta in picioare), in
	ordinea lor; pregatirea se opreste cand memoria pozelor marite e plina (numaiDacaIncape)."""
	w, h = marime
	k = _asezareTableta(marime, 2 if h > w else 1)[0]
	root = os.path.join(dosar(), "orbita", "%dx%d" % TABLETA_BAZA)
	m = manifest(TABLETA_BAZA)
	rez = []
	for nume in INCALZITE:
		e = m.get(nume)
		if not e:
			continue
		for f, este_fond in [(e.get("background"), True), (e.get("background_no_picon"), True)] + [(a["file"], False)
				for a in e.get("artwork", ()) if not a.get("in_background")]:
			if f and (os.path.join(root, f), k, este_fond) not in rez:
				rez.append((os.path.join(root, f), k, este_fond))
	return rez


def randeazaTableta(scena, marime, audit=None, insotitor=None):
	"""Ecranele color ale LCD-ului, marite la `marime` (latimea, inaltimea tabletei). `insotitor`: al doilea ecran color,
	pus sub primul numai cand tableta sta in picioare. Paginile personale si Satfinder se aseaza direct la marimea
	tabletei, ca pe orice afisaj."""
	w, h = marime
	if not (160 <= w <= 1920 and 160 <= h <= 1920 and w * h <= 2073600):
		raise ValueError("Rezolutie nevalida")
	if scena.get("pagina") == "panou":
		return randeazaPanou(scena, marime, audit)
	if scena.get("pagina") == "satfinder":
		return randeazaSatfinder(scena, marime, audit)
	if scena.get("stins"):
		return Image.new("RGB", marime, "black")
	ecrane = [scena]
	if h > w and insotitor and not insotitor.get("stins") and insotitor.get("pagina") not in ("panou", "satfinder"):
		ecrane.append(insotitor)
	k, pw, ph, x, y, gol = _asezareTableta(marime, len(ecrane))
	im = Image.new("RGB", marime, TABLETA_FOND)
	for i, s in enumerate(ecrane):
		a = [] if audit is not None else None
		cadru_ = randeaza(s, TABLETA_BAZA, a, k)
		sus = y + i * (ph + gol)
		im.paste(cadru_, (x, sus))
		if audit is not None:
			for e in a:
				e = dict(e, ecran=i)
				e["ink"] = [x + e["ink"][0] * k, sus + e["ink"][1] * k, x + e["ink"][2] * k, sus + e["ink"][3] * k]
				e["box"] = [x + e["box"][0] * k, sus + e["box"][1] * k, e["box"][2] * k, e["box"][3] * k]
				if "marime" in e:
					e["marime"] = e["marime"] * k   # corpul literei pe tableta
				audit.append(e)
	return im


def cadru(scena, marime=(480, 320)):
	"""PNG in memorie si un fisier temporar pentru incarcatorul nativ Enigma2."""
	global _TEMP
	marime = tuple(marime)
	cheie = json.dumps([marime, scena, dosar()], sort_keys=True, ensure_ascii=False, default=str)
	with _LACAT_CADRE:
		retinut = _CADRE.get(cheie)
	# Stat si traduceri numai pentru dependentele consultate efectiv la randare.
	# Nici verificarea lor, nici citirea/decodarea resurselor nu tin lacatul.
	if retinut is not None and _resurseValide(retinut[1]):
		with _LACAT_CADRE:
			if _CADRE.get(cheie) is retinut:
				_CADRE.move_to_end(cheie)
				return retinut[0]
	resurse = [{}, {}, True]
	anterior = getattr(_RESURSE_CADRU, "curent", None)
	_RESURSE_CADRU.curent = resurse
	try:
		im = randeaza(scena, marime)
	finally:
		_RESURSE_CADRU.curent = anterior
	# O resursa schimbata in timpul citirii nu certifica un hit ulterior.
	resurse[2] = _resurseValide(resurse)
	b = io.BytesIO()
	im.save(b, format="PNG", compress_level=1)
	date = b.getvalue()
	hash_ = hashlib.sha256(date).hexdigest()
	# Numai memoria si fisierele temporare locale sunt sub lacat. Citirea
	# imaginilor, fonturilor si randarea PIL de mai sus nu tin lacatul.
	with _LACAT_CADRE:
		if _TEMP is None:
			_TEMP = tempfile.TemporaryDirectory(prefix="hds-afisaj-")
		cale = os.path.join(_TEMP.name, hash_ + ".png")
		if not os.path.exists(cale):
			with open(cale, "wb") as f:
				f.write(date)
		rez = (date, cale, hash_)
		vechi = _CADRE.get(cheie)
		_CADRE[cheie] = (rez, resurse)
		_CADRE.move_to_end(cheie)
		eliminate = [vechi[0]] if vechi is not None else []
		while len(_CADRE) > 8:
			_v, vechi = _CADRE.popitem(last=False)
			eliminate.append(vechi[0])
		for vechi in eliminate:
			if vechi[1] != _LIVE and not any(c[0][1] == vechi[1] for c in _CADRE.values()):
				try:
					os.unlink(vechi[1])
				except OSError:
					pass
	return rez


def pastreaza(cale):
	"""Cadrul LCD ramane disponibil cand meniul cere multe previzualizari."""
	global _LIVE
	with _LACAT_CADRE:
		vechi, _LIVE = _LIVE, cale
		if vechi and vechi != cale and not any(c[0][1] == vechi for c in _CADRE.values()):
			try:
				os.unlink(vechi)
			except OSError:
				pass
