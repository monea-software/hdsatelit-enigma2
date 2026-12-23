# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDale: tile menu (Screens/Menu.py, "tiles" layout in config.skin.layout_meniu, only with HDSatelit skin).
# Here reside the non-screen parts, so PC tests can use them directly:
#   - geometry of a tile at the chosen text size (100% and 130%, linear between them, rounded to even);
#   - breaking the name into at most two rows, based on the measured width of the words;
#   - moving with arrows in the 3-column grid and 3-row window seen on screen (the list engine jumps by pages,
#     so the list receives only the seen rows, and the window moves here one row at a time);
#   - the tuple of a tile row and the TemplatedMultiContent template that draws it (same in skin and code).
# The module imports nothing from enigma2 on load.
#
# A list row has three tiles. Row tuple: [0] name of
#   the chosen tile (on the chosen row) or of the first tile: the front display shows it via StringListSelection;
#   [1..4] status label colors: background and text for "in progress", background and text for "untested"; then,
#   for each tile k (0, 1, 2), CAMPURI_DALA fields from INCEPUT_DALE + k * LUNGIME_DALA. A missing tile (last row is
#   not full) has None everywhere: the engine draws nothing for None (text or image). On the chosen row, the engine
# takes colors from color_sel / backcolor_sel, so each text takes both colors from the tuple: otherwise unchosen tiles
# on the chosen row would color themselves as chosen.
import math

COLOANE = 3
RANDURI_VIZIBILE = 3

# grid from skin (MenuDale screen, at 1920x1080): list at 16,104, 1744x792, row of 264 px
INALTIME_RAND = 264
LATIME_GRILA = 1744
LATIME_DALA = 544
DALE_X = (16, 600, 1184)

# geometry at 100% and 130% (coordinates inside the tile, its top-left corner = 0,0). The name box has two
# full font rows (row height in lib/gdi/font.cpp: 1.36 x font size), so breaks don't cut the bottom letters
# of the second row, and it is 8 px wider than the broken text (REZERVA_NUME): names break at 520 px,
# and measurement and engine can differ by a few px.
GEOMETRIE_100 = {
	"inaltime": 224, "y": 20, "stralucire": 16,
	"cifra_x": 12, "cifra_y": 12, "cifra": 36, "cifra_font": 24,
	"eticheta_y": 14, "eticheta_h": 32, "eticheta_font": 22, "eticheta_spatiu": 24, "eticheta_dreapta": 532,
	"pictograma_x": 236, "pictograma_y": 52, "pictograma": 72,
	"nume_x": 8, "nume_y": 132, "nume_l": 528, "nume_h": 84, "nume_font": 30,
}
GEOMETRIE_130 = {
	"inaltime": 248, "y": 8, "stralucire": 8,
	"cifra_x": 12, "cifra_y": 12, "cifra": 44, "cifra_font": 31,
	"eticheta_y": 12, "eticheta_h": 40, "eticheta_font": 28, "eticheta_spatiu": 32, "eticheta_dreapta": 532,
	"pictograma_x": 236, "pictograma_y": 60, "pictograma": 72,
	"nume_x": 8, "nume_y": 136, "nume_l": 528, "nume_h": 108, "nume_font": 39,
}
FONTURI = ("nume_font", "cifra_font", "eticheta_font")
FONT_DALA = "HdsBold"
# how much to leave free from the name width at break (measurement and engine can differ by a few px)
REZERVA_NUME = 8

# icons: HDSatelit/menu/<color>/<glyph>.png (72x72); tile backgrounds: HDSatelit/menu/tile/<state>-<percent>.png
CULORI_PICTOGRAMA = ("deschis", "inchis", "alb")
GLIF_EXTENSIE = "extensie"
GLIF_INTRARE = "intrare"
PROCENTE_FOND = (100, 105, 110, 115, 120, 125, 130)
STARI_FOND = ("normala", "aleasa")

# fields of a tile in the row tuple
CAMPURI_DALA = (
	"fond",               # tile image (normal or chosen, with glow), None without image
	"plat",               # "" when the tile is drawn without image (filled rectangle with border), otherwise None
	"plat_fond",          # color of the filled rectangle
	"plat_chenar",        # color of its border
	"pictograma",         # icon image, None if missing
	"nume",               # name broken into at most two rows, None when showing name on one row
	"nume_rand",          # name on a single row: only on the chosen tile, when it doesn't fit in two rows (scrolls)
	"culoare_nume",
	"cifra",              # "1".."9" or None
	"culoare_cifra",
	"fond_cifra",
	"eticheta_lucru",     # "IN PROGRESS" or None
	"eticheta_netestat",  # "UNTESTED" or None
)
LUNGIME_DALA = len(CAMPURI_DALA)
INCEPUT_DALE = 5
LUNGIME_RAND = INCEPUT_DALE + COLOANE * LUNGIME_DALA
LATIME_ETICHETA_SKIN = 249   # the longest label from the 13 languages at 22 px (template from skin, without measurement)


def indice(k, camp):
	"""Position of the `camp` field of tile k in the row tuple."""
	return INCEPUT_DALE + k * LUNGIME_DALA + CAMPURI_DALA.index(camp)


# ---------------------------------------------------------------- geometry
def _par(v):
	return int(math.floor(v / 2.0 + 0.5)) * 2


def _font(baza, procent):
	"""Font size as in skin.py (_hds_scaleaza): base * percentage // 100."""
	if procent == 100:
		return baza
	return max(1, (baza * procent) // 100)


def procentCurat(procent):
	try:
		p = int(procent)
	except (TypeError, ValueError):
		p = 100
	return max(80, min(130, p))


def geometrie(procent=100):
	"""Tile geometry at text size `procent` (80-130). Up to 100 % the geometry is that of 100 %, and fonts decrease as
	in the rest of the screens; between 100 and 130 % each size passes linearly towards that of 130 %, rounded to even;
	fonts increase as in skin.py."""
	p = procentCurat(procent)
	g = {}
	for cheie, a in GEOMETRIE_100.items():
		b = GEOMETRIE_130[cheie]
		if cheie in FONTURI:
			g[cheie] = _font(a, p)
		elif p <= 100 or a == b:
			g[cheie] = a
		elif p >= 130:
			g[cheie] = b
		else:
			g[cheie] = _par(a + (b - a) * (p - 100) / 30.0)
	g["procent"] = p
	g["procent_fond"] = procentFond(p)
	return g


def procentFond(procent):
	"""Background image step (100, 105 ... 130) for text size."""
	p = max(100, min(130, procentCurat(procent)))
	return 100 + (p - 100) // 5 * 5


def marimeFond(g, scara=None):
	"""(width, height) of a tile's background image: tile and surrounding glow."""
	s = scara or Scara()
	st = g["stralucire"]
	return s.l(LATIME_DALA + 2 * st), s.h(g["inaltime"] + 2 * st)


class Scara(object):
	"""Screen scale (skin.ScaraEcran for HDSatelit files, None at 1920x1080): x with sx, y with sy, fonts and thicknesses
	with sf (the smallest of them). Fractions are (numerator, denominator), as in skin.py."""

	def __init__(self, sx=(1, 1), sy=(1, 1), sf=None):
		self.sx, self.sy = tuple(sx), tuple(sy)
		self.sf = tuple(sf) if sf else (self.sx if self.sx[0] * self.sy[1] <= self.sy[0] * self.sx[1] else self.sy)

	@staticmethod
	def din(scara):
		"""From skin.ScaraEcran (or None)."""
		if scara is None or not getattr(scara, "scaleaza", False):
			return Scara()
		return Scara(scara.sx, scara.sy, scara.sf)

	@staticmethod
	def _ori(v, f):
		n, d = f
		q = (2 * abs(v) * n + d) // (2 * d)
		return q if v >= 0 else -q

	def x(self, v):
		return self._ori(v, self.sx)

	def y(self, v):
		return self._ori(v, self.sy)

	def l(self, v):
		return max(1, self._ori(v, self.sx)) if v > 0 else 0

	def h(self, v):
		return max(1, self._ori(v, self.sy)) if v > 0 else 0

	def f(self, v):
		return max(1, self._ori(v, self.sf))


# ---------------------------------------------------------------- names
def rupeNume(text, latime, maxim, randuri=2):
	"""Word-wrapped name to fit in `maxim` px on at most `randuri` lines. `latime(sir)` = string width
	in px using the tile font. Returns (lines, fits): fits = False when more lines are needed or a
	single word is wider than the box; lines are then all the wrapped ones (more than `randuri`)."""
	cuvinte = (text or "").split()
	if not cuvinte:
		return [""], True
	facute = []
	curent = cuvinte[0]
	incape = latime(curent) <= maxim
	for c in cuvinte[1:]:
		proba = curent + " " + c
		if latime(proba) <= maxim:
			curent = proba
			continue
		facute.append(curent)
		curent = c
		if latime(c) > maxim:
			incape = False
	facute.append(curent)
	if len(facute) > randuri:
		incape = False
	return facute, incape


# ---------------------------------------------------------------- moving in grid
def randuri(n):
	"""Number of tile rows that have n entries."""
	return (n + COLOANE - 1) // COLOANE if n > 0 else 0


def dreapta(i, n):
	"""Next tile; at the end of the row, the first tile of the next row; on the last tile, the first tile."""
	return (i + 1) % n if n else 0


def stanga(i, n):
	"""Previous tile; at the beginning of the row, the last tile of the previous row; on the first tile, the last tile."""
	return (i - 1) % n if n else 0


def _laRand(rand, coloana, n):
	return min(rand * COLOANE + coloana, n - 1)


def jos(i, n):
	"""Same column on the next row (its last tile if it is shorter); on the last row, the first row."""
	if not n:
		return 0
	r, c = divmod(i, COLOANE)
	return _laRand(r + 1 if r + 1 < randuri(n) else 0, c, n)


def sus(i, n):
	"""Same column on the previous row; on the first row, the last row (same column or its last tile)."""
	if not n:
		return 0
	r, c = divmod(i, COLOANE)
	return _laRand(r - 1 if r > 0 else randuri(n) - 1, c, n)


def cifreExtinse(n):
	"""True when the menu has a tenth row (n entries, no search): key 0 opens it and the hint below is 0-9."""
	return n > 9


def cifraIntrare(i, n, principal=False):
	"""Entry digit (index from 0, no search), common to list and tiles, in any menu: 1-9 on the first nine
	lines, 0 on the tenth, nothing after it. `principal` remains for old calls; does not change the result."""
	if not 0 <= i < n:
		return None
	if i < 9:
		return str(i + 1)
	return "0" if i == 9 else None


def dupaCifra(numar, n, principal=False):
	"""Index of the entry with digit `numar` (inverse of cifraIntrare), None when it does not exist."""
	try:
		cifra = int(numar)
	except (TypeError, ValueError):
		return None
	if not 0 <= cifra <= 9:
		return None
	i = 9 if cifra == 0 else cifra - 1
	return i if i < min(n, 10) else None


def margineDale(vizibile=RANDURI_VIZIBILE):
	"""Tile rows kept visible next to the selected one, like in lists ("List scrolling" setting): row by row =
	next row (and previous one) is always visible; page by page = 0. At most half the window."""
	try:
		from Components.Renderer.Listbox import margineDerulare
		margine = margineDerulare()
	except Exception:
		margine = 1
	return max(0, min(margine, (vizibile - 1) // 2))


def fereastra(rand, inceput, total, vizibile=RANDURI_VIZIBILE, margine=None):
	"""First line visible on screen after the chosen line becomes `rand`: the window moves as little as possible (one line at a
	time), but before the chosen line reaches the window edge, so the next line is always visible (like in
	menu lists); at the beginning and end of the menu, the window does not go outside the tiles."""
	if margine is None:
		margine = margineDale(vizibile)
	m = max(0, min(margine, (vizibile - 1) // 2))
	if rand < inceput + m:
		inceput = rand - m
	elif rand > inceput + vizibile - 1 - m:
		inceput = rand - vizibile + 1 + m
	return max(0, min(inceput, max(0, total - vizibile)))


# ---------------------------------------------------------------- row tuple
def dalaGoala():
	return (None,) * LUNGIME_DALA


def tupluRand(dale, culori, nume_afisaj=None):
	"""Row tuple. `dale` = at most 3 dictionaries with keys from CAMPURI_DALA (missing key = None); `culori` = dict
	with "lucru_fond", "lucru_text", "netestat_fond", "netestat_text"; `nume_afisaj` = text for the front display (name
	of the chosen tile or the first one)."""
	rand = [nume_afisaj or "", culori.get("lucru_fond"), culori.get("lucru_text"), culori.get("netestat_fond"),
		culori.get("netestat_text")]
	for k in range(COLOANE):
		if k < len(dale) and dale[k] is not None:
			rand.extend(dale[k].get(camp) for camp in CAMPURI_DALA)
		else:
			rand.extend(dalaGoala())
	return tuple(rand)


def latimeEticheta(latime_text, g):
	"""Width of the status label: text plus the space from geometry."""
	return int(latime_text) + g["eticheta_spatiu"]


def sablon(g, latimi, M, scara=None):
	"""Row template TemplatedMultiContent: list of entries made with functions from `M` (an object with
	MultiContentEntryText, MultiContentEntryPixmapAlphaBlend, MultiContentTemplateColor and RT_* flags);
	`latimi` = (width of "in progress" label, width of "untested" label), in px at 1920, including
	spacing. Fonts: 0 name, 1 digit, 2 label (see font())."""
	s = scara or Scara()
	T = M.MultiContentTemplateColor
	intrari = []
	h = g["inaltime"]
	y0 = g["y"]
	st = g["stralucire"]
	centru = M.RT_HALIGN_CENTER | M.RT_VALIGN_CENTER
	for k in range(COLOANE):
		x0 = DALE_X[k]

		def i(camp):
			return indice(k, camp)
		# background: the image has glow around it, so it starts higher and further to the left than the tile
		intrari.append(M.MultiContentEntryPixmapAlphaBlend(pos=(s.x(x0 - st), s.y(y0 - st)),
			size=(s.l(LATIME_DALA + 2 * st), s.h(h + 2 * st)), png=i("fond")))
		# no image: solid rectangle with border (straight corners, no glow)
		intrari.append(M.MultiContentEntryText(pos=(s.x(x0), s.y(y0)), size=(s.l(LATIME_DALA), s.h(h)), font=0,
			flags=centru, text=i("plat"), backcolor=T(i("plat_fond")), backcolor_sel=T(i("plat_fond")),
			border_width=s.f(4), border_color=T(i("plat_chenar"))))
		p = g["pictograma"]
		intrari.append(M.MultiContentEntryPixmapAlphaBlend(pos=(s.x(x0 + g["pictograma_x"]),
			s.y(y0 + g["pictograma_y"])), size=(s.l(p), s.h(p)), png=i("pictograma")))
		nx, ny, nl, nh = x0 + g["nume_x"], y0 + g["nume_y"], g["nume_l"], g["nume_h"]
		intrari.append(M.MultiContentEntryText(pos=(s.x(nx), s.y(ny)), size=(s.l(nl), s.h(nh)), font=0,
			flags=M.RT_HALIGN_CENTER | M.RT_VALIGN_TOP | M.RT_WRAP, text=i("nume"), color=T(i("culoare_nume")),
			color_sel=T(i("culoare_nume"))))
		intrari.append(M.MultiContentEntryText(pos=(s.x(nx), s.y(ny)), size=(s.l(nl), s.h(nh // 2)), font=0,
			flags=M.RT_HALIGN_CENTER | M.RT_VALIGN_TOP, text=i("nume_rand"), color=T(i("culoare_nume")),
			color_sel=T(i("culoare_nume"))))
		c = g["cifra"]
		intrari.append(M.MultiContentEntryText(pos=(s.x(x0 + g["cifra_x"]), s.y(y0 + g["cifra_y"])),
			size=(s.l(c), s.h(c)), font=1, flags=centru, text=i("cifra"), color=T(i("culoare_cifra")),
			color_sel=T(i("culoare_cifra")), backcolor=T(i("fond_cifra")), backcolor_sel=T(i("fond_cifra"))))
		for camp, latime, fond, text in (("eticheta_lucru", latimi[0], 1, 2), ("eticheta_netestat", latimi[1], 3, 4)):
			ex = x0 + g["eticheta_dreapta"] - latime
			intrari.append(M.MultiContentEntryText(pos=(s.x(ex), s.y(y0 + g["eticheta_y"])),
				size=(s.l(latime), s.h(g["eticheta_h"])), font=2, flags=centru, text=i(camp), color=T(text),
				color_sel=T(text), backcolor=T(fond), backcolor_sel=T(fond)))
	return intrari


def fonturi(g, scara=None):
	"""(family, size) for template fonts 0, 1, 2, with screen scale."""
	s = scara or Scara()
	return [(FONT_DALA, s.f(g["nume_font"])), (FONT_DALA, s.f(g["cifra_font"])), (FONT_DALA, s.f(g["eticheta_font"]))]


# ---------------------------------------------------------------- template text from skin
class _Steag(str):
	def __or__(self, alt):
		return _Steag("%s | %s" % (self, alt))


class _Text(object):
	"""Instead of MultiContent functions: writes their text (skin template, made by the skin tool)."""
	RT_HALIGN_CENTER = _Steag("RT_HALIGN_CENTER")
	RT_VALIGN_CENTER = _Steag("RT_VALIGN_CENTER")
	RT_VALIGN_TOP = _Steag("RT_VALIGN_TOP")
	RT_WRAP = _Steag("RT_WRAP")
	ORDINE = ("pos", "size", "font", "flags", "text", "png", "color", "color_sel", "backcolor", "backcolor_sel",
		"border_width", "border_color")

	@staticmethod
	def MultiContentTemplateColor(n):
		return _Steag("MultiContentTemplateColor(%d)" % n)

	def _intrare(self, nume, k):
		def arg(v):
			return v if isinstance(v, str) else repr(v)
		return "%s(%s)" % (nume, ", ".join("%s=%s" % (a, arg(k[a])) for a in self.ORDINE if a in k))

	def MultiContentEntryText(self, **k):
		return self._intrare("MultiContentEntryText", k)

	def MultiContentEntryPixmapAlphaBlend(self, **k):
		return self._intrare("MultiContentEntryPixmapAlphaBlend", k)


def sablonSkin(procent=100):
	"""Text of converter TemplatedMultiContent for screen MenuDale from skin (fallback, when code cannot apply its
	template): geometry from `procent`, labels as wide as the longest of the 13 languages."""
	g = geometrie(procent)
	latime = latimeEticheta(LATIME_ETICHETA_SKIN * g["eticheta_font"] // GEOMETRIE_100["eticheta_font"], g)
	intrari = sablon(g, (latime, latime), _Text())
	f = ", ".join('gFont("%s", %d)' % x for x in fonturi(g))
	return '{"template": [%s], "fonts": [%s], "itemHeight": %d}' % (", ".join(intrari), f, INALTIME_RAND)


# ---------------------------------------------------------------- icons and colors
def glifCurat(glif):
	"""Name of the glyph from menu.xml (lowercase, digits, hyphen) or None."""
	if not glif:
		return None
	glif = glif.strip()
	if not glif or len(glif) > 40 or not all(("a" <= c <= "z") or ("0" <= c <= "9") or c == "-" for c in glif):
		return None
	return glif


def culoarePictograma(aleasa, luminos):
	"""Folder of the icon color: white on selected tile, dark on light palettes, light on others."""
	if aleasa:
		return "alb"
	return "inchis" if luminos else "deschis"


def luminanta(rgb):
	"""Relative luminance (0-1) of a 0x..RRGGBB color."""
	def lin(c):
		c = c / 255.0
		return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
	return 0.2126 * lin((rgb >> 16) & 255) + 0.7152 * lin((rgb >> 8) & 255) + 0.0722 * lin(rgb & 255)


def amesteca(c1, c2, t):
	"""Opaque color between c1 and c2 (0x..RRGGBB), t between 0 (c1) and 1 (c2)."""
	rez = 0
	for d in (16, 8, 0):
		a, b = (c1 >> d) & 255, (c2 >> d) & 255
		rez |= int(a + (b - a) * t + 0.5) << d
	return rez & 0x00FFFFFF


# default colors (default palette from skin.xml), when the skin does not have one of them
CULORI_IMPLICITE = {
	"hdsPanelSolid": 0x0010162A, "hdsText": 0x00F2F4F8, "hdsText2": 0x00C9D2E3, "hdsBrand": 0x00374EA1,
	"hdsBrandLight": 0x009FB4FF, "hdsAmber": 0x00F5B83D, "hdsTrack": 0x002A3350, "hdsDisabled": 0x00667085,
	"hdsMarkedText": 0x0010162A, "white": 0x00FFFFFF,
}


def culoriDale(c):
	"""Tile colors (int 0x00RRGGBB, opaque) from skin colors `c` (name -> int): the card is slightly
	lighter (or darker, for light palettes) than the panel."""
	def v(nume):
		return (c.get(nume, CULORI_IMPLICITE[nume]) if c else CULORI_IMPLICITE[nume]) & 0x00FFFFFF
	panou, text, brand, brand_l = v("hdsPanelSolid"), v("hdsText"), v("hdsBrand"), v("hdsBrandLight")
	return {
		"luminos": luminanta(panou) > 0.4,
		"panou": panou,
		"cartonas": amesteca(panou, text, 0.06),
		"chenar": v("hdsTrack"),
		"marca": brand,
		"marca_deschis": brand_l,
		"nume": v("hdsText2"),
		"nume_ales": v("white"),
		"cifra": v("hdsText2"),
		"cifra_fond": panou,
		"cifra_aleasa": v("white"),
		"cifra_aleasa_fond": amesteca(brand, brand_l, 0.3),
		"lucru_fond": v("hdsAmber"),
		"lucru_text": v("hdsMarkedText"),
		"netestat_fond": v("hdsDisabled"),
		"netestat_text": v("hdsText"),
	}
