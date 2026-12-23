# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAfisaj.py: "Front display" screen, full screen. Menu > Settings > System & Devices Settings.
#
# Top: exact drawing of the 4 digits (segments from letter table, Components/HdsAfisajLitere.py) for chosen line,
# animated as on display (scrolling with chosen speed, alternating, ring), and its name, format and note.
# Below, three columns:
#   - groups (Components/HdsAfisajDate.GROUPS), with "Search" above, "Character", "Settings" and "Save and exit"
#     below; next to each group, how many choices are checked;
#   - group choices, each with the date name on the first line and format on the second, with its small drawing for the current
#     value (or for example, dimmed, when it currently has no value) and with the checkbox checked when it is in the list; for
#     "Short messages" the box says the message is on, for "Standby" only one is chosen; for "Settings", each setting with its
#     value on the second line; for "Character" (Components/HdsAfisajPersonaj.py) the three mode settings and expressions,
#     each with its small drawing; on the chosen expression the large drawing shows it frame by frame, and OK sends it
#     once to the actual display;
#   - rotation list: number and name of each choice, format and duration on second line, its small
# drawing. Each text stays on its line, shortened with "..." after measured font width (width
# tables in Components/Converter/HdsCommon.py, with drawn size, so also with "Font size" from image
# settings); full text is above, in chosen line. Line height increases with font size
# (skin.getListFont). Only arrows and OK: Left/Right switch between columns, Up/Down in column, OK does
# line job (checks, opens search or setting, saves, and on rotation list opens move, duration, label and
# removal). CH+/CH- and < > keys skip a page. Colored keys are only shortcuts (Red closes, Green saves,
# Yellow moves list line up, Blue searches). EXIT with changes asks if to save.
#
# Real display shows list from screen even before saving (HdsAfisaj.preview); on exit without saving
# it returns to saved list, only if screen previewed something. Saving goes through HdsAfisaj.set, same
# function as web page /display.
#
# THREAD: values are read only for visible lines (with a page around), once at a time
# (HdsAfisaj.Values); other lines have example drawing until cursor reaches them. A drawn line is
# remembered, so after an OK only the changed line is redone. Visible lines refresh at
# REIMPROSPATARE_MS, large drawing at its frame duration, chosen line value at most once per second; clocks
# run only while screen is shown. Small drawings have only lit segments; large one has them all.
# Class skin is for other skins (placed for 1280x720 and calculated for current screen);
# HDSatelit/skin.xml has "HdsAfisaj" block (1920x1080).

import re
import time

from enigma import eListboxPythonMultiContent, eTimer, getDesktop, gFont, RT_HALIGN_LEFT, RT_HALIGN_RIGHT, \
	RT_VALIGN_CENTER

from Screens.Screen import Screen
from Screens.HelpMenu import HelpableScreen
from Screens.ChoiceBox import ChoiceBox
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Components.ActionMap import HelpableActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText
from Components.Sources.StaticText import StaticText
from Components import HdsAfisaj as A
from Components import HdsAfisajDate as D
from Components import HdsAfisajLitere as L
from Components import HdsAfisajPersonaj as P

A.initConfig()

AMANARE_MS = 150            # the choices column is drawn after the cursor stays on a group
RECITIRE_S = 1.0            # selected row value, at most this often
PAS_STATIC_MS = 1000        # large drawing without animation: one beat per second (the value that changes)
REIMPROSPATARE_MS = 10000   # visible rows in columns, with current values
MARGINE_DREAPTA = 44        # pixels (at 1920) left to the right of the row for the scrollbar (and small drawing)
MARGINE_GRUPE = 28          # for groups (without drawings) there is enough room for the scrollbar
RAND_DUBLU = 1.25           # two-line row, relative to the row height in the skin (56 -> 70: 8 rows in 560)
PAS_LINIE = 1.17            # height of a text line, relative to the letter size
LATIME_FARA_TABEL = 0.55    # average letter width relative to its size, for a font without a width table
ELIPSA = u"…"
SEPARATOR = u" · "

CAUTA = "__cauta"
SIMPLU = "__simplu"
PERSONAJ = "__personaj"
SETARI = "__setari"
SALVEAZA = "__salveaza"
COL_GRUPE, COL_ALEGERI, COL_ROTIRE = 0, 1, 2
# types of middle rows that are not catalog choices (a setting, a clock, a character setting, an expression)
_FARA_DATA = ("setare", "actiune", "psetare", "expresie", "oras_vremea", "presetare")

# colors from the HDSatelit skin and reserve for another skin (0xRRGGBB, opaque)
CULORI = {
	"text": ("hdsText", 0xF2F4F8),
	"text2": ("hdsText2", 0xC9D2E3),
	"eticheta": ("hdsLabel", 0xAEB9CC),
	"stins": ("hdsDisabled", 0x667085),
	"bun": ("hdsGood", 0x4FD18B),
	"chihlimbar": ("hdsAmber", 0xF5B83D),
	"alb": ("white", 0xFFFFFF),
	"casuta": ("hdsTrack", 0x2A3350),
	"chenar": ("hdsLabel", 0xAEB9CC),
}
# display colors (red, like the drawings on the web page)
SEG_APRINS = 0xFF3B30
SEG_EXEMPLU = 0x9A2F29
SEG_STINS = 0x2A1414
SEG_FUNDAL = 0x0B0B0B

# fonts of the top labels in the HDSatelit skin block (for measurement; other skins: "Regular")
FONTURI_ETICHETE = {
	"ales": ("HdsBold", 38),
	"detaliu": ("HdsRegular", 30),
	"titlu_grupe": ("HdsBold", 28),
	"titlu_alegeri": ("HdsBold", 28),
	"titlu_rotire": ("HdsBold", 28),
}
FONTURI_CLASA = {"ales": 26, "detaliu": 20, "titlu_grupe": 20, "titlu_alegeri": 20, "titlu_rotire": 20}

# settings from "Settings": (key from config.hds_afisaj, label, choices)
SETARILE = (
	("control_afisaj", "Controlul afișajului", A.alegeriControlAfisaj),
	("viteza", "Viteza derulării", A.alegeriViteza),
	("luminozitate", "Luminozitatea, ziua", A.alegeriLuminozitate),
	("luminozitate_noapte", "Luminozitatea, noaptea", A.alegeriLuminozitateNoapte),
	("noapte_de_la", "Noaptea începe", A.alegeriNoapteDeLa),
	("noapte_pana_la", "Noaptea se termină", A.alegeriNoaptePanaLa),
	("text", "Textul tău", None),
	("oras", "Ora din alt oraș", A.alegeriOras),
)
SETARI_COLOR = (
	("tema_afisaj", "Tema afișajului", "alegeriTemaAfisaj"),
	("color_live", "Imaginea de pe televizor", "alegeriColorLive"),
	("color_osd_zoom", "Mărirea OSD numai pe afișaj", "alegeriColorOsdZoom"),
	("color_osd_canal", "Canal și siglă când OSD este gol", "alegeriColorOsdCanal"),
	("color_picon", "Pictograma canalului", "alegeriColorPicon"),
	("color_bara", "Bara de progres colorată", "alegeriColorBara"),
	("color_animatii", "Animațiile afișajului", "alegeriColorAnimatii"),
)


# Standby display brightness (config.lcd.standby, Components/Lcd.py): not in config.hds_afisaj, so it does not go through
# HdsAfisaj.set; the screen reads and writes it itself, like the web page (HdsWebControl/afisaj_web.py, same label).
# On the color display the LCD menu on the TV is not visible: the row stays here, on any display with adjustable light.
LUMINA_ASTEPTARE = "lumina_asteptare"


def luminaAsteptare():
	"""The config.lcd.standby element, or None when the receiver does not have a display with adjustable light."""
	try:
		from Components.config import config
		e = getattr(config.lcd, "standby", None)
	except (ImportError, AttributeError):
		return None
	return e if e is not None and hasattr(e, "min") and hasattr(e, "max") else None


def alegeriLuminaAsteptare():
	e = luminaAsteptare()
	return [(str(n), str(n)) for n in range(e.min, e.max + 1)] if e is not None else []


def puneLuminaAsteptare(valoare):
	"""Writes standby brightness; on the spot it is seen only in standby, otherwise the daylight brightness remains set."""
	e = luminaAsteptare()
	try:
		n = int(valoare)
	except (TypeError, ValueError):
		return
	if e is None or n == e.value:
		return
	e.value = max(e.min, min(e.max, n))
	e.save()
	try:
		from Components.config import config, configfile
		configfile.save()
		from Screens.Standby import inStandby
		if inStandby is None:
			config.lcd.bright.apply()
	except Exception as eroare:
		_jurnal("luminozitatea in asteptare: %r" % (eroare,))


def setariDisponibile():
	"""Common settings and those of the color display, only when it exists; standby brightness on any display
	with adjustable light."""
	leduri = tuple((c["cheie"], c["titlu"], lambda k=c["cheie"]: A.alegeriLed(k))
		for c in getattr(A, "controaleLed", lambda **k: [])(citeste=False))
	from Components import HdsAfisajPagini as PP
	panou = tuple(("panou_" + k, e, A.alegeriPanou) for k, e in PP.OPTIUNI) + \
		tuple(("panou_" + k, e, (lambda k=k: PP.ALEGERI_CAMPURI[k]) if k in PP.ALEGERI_CAMPURI else None) for k, e in PP.CAMPURI) + (("panou_plan", PP.TITLU, None),)
	# Prefer the native slider when the LCD subsystem owns standby brightness.
	lumina = ()
	if luminaAsteptare() is not None:
		lumina = ((LUMINA_ASTEPTARE, "Luminozitatea în așteptare (0-10)", alegeriLuminaAsteptare),)
	elif A.areLuminaPanou():
		lumina = (("luminozitate_asteptare", N_("Luminozitatea în așteptare"), A.alegeriLuminozitate),)
	k = [c[0] for c in SETARILE].index("luminozitate_noapte") + 1
	comune = SETARILE[:k] + lumina + SETARILE[k:] + panou
	if A.extensieAfisajInstalata():
		from Components.HdsAfisajStapan import TITLU
		comune = (("stapan_afisaj", TITLU, A.alegeriStapanAfisaj),) + comune
	if getattr(A, "monocromDisponibil", lambda: False)():
		comune = comune + (("mono_hds", N_("Tema HD Satelit pe afișajul monocrom"), A.alegeriMonocrom),)
	if getattr(A, "colorConfigurabil", A.esteColor)():
		return comune + tuple((k, e, getattr(A, a)) for k, e, a in SETARI_COLOR) + leduri
	return comune + leduri


# rows in "Settings" that do something on the spot, without saving (display clocks): (key, label, choices)
ACTIUNI = (
	("minutar", "Minutarul", A.alegeriMinutar),
	("cronometru", "Cronometrul", A.alegeriCronometru),
	("vremea", "Vremea", None),
)


def N_(text):
	return text


# setting labels, for xgettext (SETTINGS gives them without _() so they are translated on display)
_ETICHETE_SETARI = (N_("Viteza derulării"), N_("Luminozitatea, ziua"), N_("Luminozitatea, noaptea"),
	N_("Noaptea începe"), N_("Noaptea se termină"), N_("Textul tău"), N_("Ora din alt oraș"), N_("Minutarul"),
	N_("Cronometrul"), N_("Imaginea de pe televizor"), N_("Pictograma canalului"), N_("Vremea"),
	N_("Controlul afișajului"), N_("Tema afișajului"), N_("Luminozitatea în așteptare (0-10)"))


def _jurnal(text):
	print("[HdsAfisaj] %s" % text)


def _culoare(cheie):
	nume, implicit = CULORI[cheie]
	try:
		import skin
		c = skin.colorNames.get(nume)
		if c is not None:
			v = c.argb()
			return v & 0xFFFFFF if (v >> 24) == 0xFF else v
	except Exception:
		pass
	return implicit


SCARA_CLASA = 1280.0 / 1920.0     # the class skin is positioned for 1280x720: fonts and margins at 2/3


def _factor():
	try:
		return getDesktop(0).size().width() / 1920.0
	except Exception:
		return 1.0


LATIME_GRUPE = 400.0        # width of the groups column in the HDSatelit skin block (1920)


def scara(latime_grupe=None):
	"""Scale of rows drawn from code, based on the group column width relative to the HDSatelit skin block: 1 there, 2/3 in
	the class skin (1280x720). Without width (before positioning): based on the screen."""
	if latime_grupe:
		return max(0.4, min(1.5, latime_grupe / LATIME_GRUPE))
	return _factor()


def procentFonturi():
	""""Font size" from image settings (skin.getFontScalePercent), 100 on other images."""
	try:
		import skin
		fn = getattr(skin, "getFontScalePercent", None)
		return int(fn()) if callable(fn) else 100
	except Exception:
		return 100


def _font(alias, nume, marime, inaltime, f):
	"""(gFont, row height) from the skin alias (<alias name="HdsAfisaj..."/>) when the screen uses the skin block
	(scale almost 1): skin.getListFont increases both the letter and the row with "Font size". Otherwise `nume` at
	scale `f` (class skin)."""
	if f >= 0.9:
		try:
			import skin
			if alias in skin.fonts:
				v = skin.fonts[alias]
				lista = getattr(skin, "getListFont", None)
				if lista is not None:
					font, h = lista(alias, (nume, marime, inaltime))
					return font, int(h or (v[2] or inaltime) * procentFonturi() // 100)
				return skin.parseFont(alias, ((1, 1), (1, 1))), int((v[2] or inaltime) * procentFonturi() // 100)
		except Exception:
			pass
	p = procentFonturi()
	return gFont(nume, int(marime * f) * p // 100), int(inaltime * f) * p // 100


def numeSiMarime(g, nume, marime):
	"""(family, size in pixels) of a gFont (in probes, the pair (name, size))."""
	if isinstance(g, tuple) and len(g) >= 2:
		return g[0], int(g[1])
	try:
		return (getattr(g, "family", None) or nume), int(getattr(g, "pointSize", None) or marime)
	except Exception:
		return nume, int(marime)


def inaltimeLinie(marime):
	return int(round(marime * PAS_LINIE))


# ---------------------------------------------------------------- text width and shortening with "…"

_TABELE = {"index": None}
_LATIMI = {}


def _index():
	idx = _TABELE["index"]
	if idx is None:
		idx = {}
		try:
			from Components.Converter import HdsCommon as C
			k = 0
			for a, b in C.FIT_RANGES:
				for c in range(a, b + 1):
					idx[c] = k
					k += 1
		except Exception:
			pass
		_TABELE["index"] = idx
	return idx


def _tabel(familie, marime):
	"""(width table, factor, width of the widest letter) of the `familie` skin font closest to `marime`
	(Components/Converter/HdsCommon.FIT_TABLES, made from the skin's .ttf files), or (None, 1, 0)."""
	cheie = (familie, marime)
	if cheie in _TABELE:
		return _TABELE[cheie]
	rez = (None, 1.0, 0)
	try:
		from Components.Converter import HdsCommon as C
		best = None
		for (f, s), tab in C.FIT_TABLES.items():
			if f == familie and (best is None or abs(s - marime) < abs(best[0] - marime)):
				best = (s, tab)
		if best is not None and _index():
			rez = (best[1], float(marime) / best[0], max(ord(c) - 48 for c in best[1] if c != u"/"))
	except Exception:
		rez = (None, 1.0, 0)
	_TABELE[cheie] = rez
	return rez


def latimeText(text, familie, marime):
	"""Width in pixels of the text on a row, with the `familie` font drawn at `marime` pixels. A letter that
	the table does not have is counted as the widest, so the text comes out shorter, never cut."""
	cheie = (text, familie, marime)
	w = _LATIMI.get(cheie)
	if w is not None:
		return w
	tab, k, maxim = _tabel(familie, marime)
	if tab is None:
		w = len(text) * marime * LATIME_FARA_TABEL
	else:
		idx = _index()
		s = 0
		for c in text:
			i = idx.get(ord(c))
			s += maxim if (i is None or tab[i] == u"/") else ord(tab[i]) - 48
		w = s * k
	if len(_LATIMI) > 20000:
		_LATIMI.clear()
	_LATIMI[cheie] = w
	return w


def scurteaza(text, familie, marime, latime):
	"""Text shortened with "…" to fit on a row in `latime` pixels (with a margin for drawing roundings)."""
	text = u"%s" % (text or u"")
	loc = latime - max(6, latime // 40)
	if not text or latimeText(text, familie, marime) <= loc:
		return text
	loc -= latimeText(ELIPSA, familie, marime)
	lo, hi = 0, len(text)
	while lo < hi:
		mijloc = (lo + hi + 1) // 2
		if latimeText(text[:mijloc], familie, marime) <= loc:
			lo = mijloc
		else:
			hi = mijloc - 1
	taiat = text[:lo].rstrip(u" ,;:-·")
	return (taiat + ELIPSA) if taiat else ELIPSA


def imparte(text, familie, marime, latime):
	"""Text on at most two lines, broken at words (the second shortened with "…" if it still does not fit)."""
	cuvinte = (text or u"").split()
	loc = latime - max(6, latime // 40)
	prima = u""
	for i, c in enumerate(cuvinte):
		incearca = (prima + u" " + c) if prima else c
		if prima and latimeText(incearca, familie, marime) > loc:
			return [prima, scurteaza(u" ".join(cuvinte[i:]), familie, marime, latime)]
		prima = incearca
	return [scurteaza(prima, familie, marime, latime)]


# ---------------------------------------------------------------- segment drawing

# segments of a position in 1/100 units of height: (bit, x, y, width, height); cell 56 x 100, step 74
_SEGMENTE = (
	(0x01, 8, 0, 40, 10),
	(0x02, 46, 8, 10, 38),
	(0x04, 46, 54, 10, 38),
	(0x08, 8, 90, 40, 10),
	(0x10, 0, 54, 10, 38),
	(0x20, 0, 8, 10, 38),
	(0x40, 8, 45, 40, 10),
	(0x80, 60, 88, 10, 12),
)
_PAS = 74
_MARGINE = 14


def latimeDesen(inaltime, pozitii=L.LATIME):
	"""Width in pixels of the drawing of the `pozitii` digits at the given height (with background margin)."""
	u = inaltime / 100.0
	return int(round((2 * _MARGINE + _PAS * (pozitii - 1) + 70) * u))


def dreptunghiuriDesen(masti, x, y, inaltime, stinse=True):
	"""Rectangles (x, y, width, height, lit) of the segments; with off=False only the lit ones."""
	u = inaltime / 100.0
	rez = []
	for i, m in enumerate(masti):
		x0 = x + (_MARGINE + i * _PAS) * u
		for bit, sx, sy, sl, si in _SEGMENTE:
			aprins = bool(m & bit)
			if not aprins and not stinse:
				continue
			rez.append((int(round(x0 + sx * u)), int(round(y + sy * u)), max(1, int(round(sl * u))),
				max(1, int(round(si * u))), aprins))
	return rez


def intrariDesen(masti, x, y, inaltime, exemplu=False, stinse=True):
	"""MultiContent entries for the drawing of the 4 digits: background, then segments."""
	lat = latimeDesen(inaltime, len(masti))
	fundal = int(round(inaltime * 1.24))
	sus = y - int(round(inaltime * 0.12))
	e = [MultiContentEntryText(pos=(x, sus), size=(lat, fundal), font=0, text="", backcolor=SEG_FUNDAL,
		backcolor_sel=SEG_FUNDAL)]
	aprins = SEG_EXEMPLU if exemplu else SEG_APRINS
	for dx, dy, dl, di, a in dreptunghiuriDesen(masti, x, y, inaltime, stinse):
		c = aprins if a else SEG_STINS
		e.append(MultiContentEntryText(pos=(dx, dy), size=(dl, di), font=0, text="", backcolor=c, backcolor_sel=c))
	return e


# ---------------------------------------------------------------- screen state (without enigma: tested on PC)

class Lucru(object):
	"""Choices on the screen, before saving: rotation list, short messages, standby and settings."""

	def __init__(self, c=None):
		c = c or _cfg()
		self.lista = A.citesteLista(c.lista.value)
		self.evenimente = A.citesteEvenimente(c.evenimente.value)
		self.asteptare = c.asteptare.value
		self.setari = dict((k, A.stare().get(k, "") if k in ("tema_afisaj", "mono_hds") else
			str(luminaAsteptare().value) if k == LUMINA_ASTEPTARE else getattr(c, k).value)
			for k, _e, _a in setariDisponibile())
		self.personaj = dict((k, getattr(c, k).value) for k in P.CHEI)

	def cheie(self):
		return (A.scrieLista(self.lista), A.scrieEvenimente(self.evenimente), self.asteptare,
			tuple(sorted(self.setari.items())), tuple(sorted(self.personaj.items())))

	def bifat(self, d, f):
		"""The choice is in the list (or the message is on with this format, or it is the chosen standby)."""
		if d.grupa == D.GRUPA_EVENIMENTE:
			ales = self.evenimente.get(d.id)
			return ales is not None and ales.id == f.id
		if d.grupa == D.GRUPA_ASTEPTARE:
			return A.ALEGERE_ASTEPTARE.get(self.asteptare) == D.idAlegere(d, f)
		id_ = D.idAlegere(d, f)
		return any(i.id() == id_ for i in self.lista)

	def comuta(self, d, f):
		"""OK on a choice: sets or removes it. Returns a message for the bottom row (or "")."""
		if d.grupa == D.GRUPA_EVENIMENTE:
			if self.bifat(d, f):
				del self.evenimente[d.id]
				return _("Mesajul e oprit.")
			self.evenimente[d.id] = f
			return _("Mesajul e pornit.")
		if d.grupa == D.GRUPA_ASTEPTARE:
			for cheie, ales in A.ALEGERE_ASTEPTARE.items():
				if ales == D.idAlegere(d, f):
					self.asteptare = cheie
			return _("Așa arată afișajul în așteptare.")
		id_ = D.idAlegere(d, f)
		if self.bifat(d, f):
			self.lista = [i for i in self.lista if i.id() != id_]
			return _("Scos din lista de rotire.")
		if len(self.lista) >= A.MAX_LISTA:
			return _("Lista de rotire poate avea cel mult %d alegeri.") % A.MAX_LISTA
		self.lista.append(A.Intrare(d, f))
		return _("Pus la sfârșitul listei de rotire.")

	def muta(self, i, pas):
		j = i + pas
		if 0 <= i < len(self.lista) and 0 <= j < len(self.lista):
			self.lista[i], self.lista[j] = self.lista[j], self.lista[i]
			return j
		return i

	def numarBifate(self, grupa):
		return len([1 for d, f in D.alegeriGrupa(grupa) if self.bifat(d, f)])

	def argumente(self):
		"""Arguments for HdsAfisaj.set (same as on the web page)."""
		rez = dict(self.setari)
		rez.pop(LUMINA_ASTEPTARE, None)      # not HdsAfisaj.set's: keySalveaza writes it (puneLuminaAsteptare)
		leduri = {k: rez.pop(k) for k in list(rez) if k.startswith("led_")}
		if leduri:
			rez["leduri"] = leduri
		rez.update(self.personaj)
		rez["lista"] = A.scrieLista(self.lista)
		rez["evenimente"] = A.scrieEvenimente(self.evenimente)
		rez["asteptare"] = self.asteptare
		return rez


def _cfg():
	from Components.config import config
	A.initConfig()
	return config.hds_afisaj


def textActiune(cheie):
	"""Current state of a display clock (minute timer, stopwatch), as text."""
	if cheie == "vremea":
		from Components import HdsVremea as V
		s = V.setari()
		return "%s, %s" % (s.get("oras_nume") or _("Oraș automat"), s.get("unitate", "C"))
	return A.textMinutar() if cheie == "minutar" else A.textCronometru()


def textSetare(cheie, valoare, optiuni=None):
	"""Value of a setting, as text (translated choice, your text in quotes, city without time zone)."""
	if cheie == "panou_cont_posta":
		return _("Setări")
	if cheie == "panou_plan":
		from Components import HdsAfisajPagini as PP
		return _(PP.TITLU)
	if cheie == "oras":
		if not valoare:
			return _("niciunul")
		return D.orasDinNume(dict(D.fusurile()).get(valoare, valoare))
	for k, _e, alegeri in (optiuni if optiuni is not None else setariDisponibile()):
		if k != cheie:
			continue
		if alegeri is None:
			return (u"„%s”" % valoare) if valoare else _("nescris")
		return dict(alegeri()).get(valoare, valoare)
	return valoare


_TEXT_MASTI = {}


def textDinMasti(masti):
	"""Position masks (HdsAfisajLitere) as readable text: character with its shape at a position (digits first), "."
	for the lit dot, "?" for a shape without a character (a drawing). RPA0612A (AS565): the preview row is a segment
	drawing, without any text, so in assistance (screen op) it appeared empty on Vu+ Duo2."""
	if not _TEXT_MASTI:
		for c in u" -_" + u"ZYXWVUTSRQPONMLKJIHGFEDCBA" + u"9876543210":
			f = L.FORME_CARACTERE.get(c)
			if f and len(f) == 1:
				_TEXT_MASTI[f[0] & 0x7F] = c
	rez = []
	for m in masti or []:
		try:
			m = int(m)
		except (TypeError, ValueError):
			continue
		rez.append(_TEXT_MASTI.get(m & 0x7F, u"?"))
		if m & 0x80:
			rez.append(u".")
	return u"".join(rez).strip()


def previzualizareSetare(fel, ob, setari):
	"""(theme, picon) for the large drawing on the "Display theme" and "Channel icon" rows: how the channel looks
	viewed with the choice from the screen; (None, None) on other rows and for an external theme (has no preview)."""
	if fel != "setare" or ob not in ("tema_afisaj", "color_picon"):
		return None, None
	setari = setari or {}
	_fisier, tema = A.citesteTema(setari.get("tema_afisaj") or A.AFISAJ_HDS)
	if tema is None:
		# external theme: has no preview; icon is seen in HD Satelit theme
		return ("orbita", setari.get("color_picon")) if ob == "color_picon" else (None, None)
	# theme chosen on screen, and on the icon row (in a large theme the icon does not change anything, so neither does the drawing)
	return tema, setari.get("color_picon")


def textIntrare(i):
	"""Rotation list row in a single text (menu title of a choice from the list): name and format."""
	return D.textAlegere(i.d, i.f)


def textStare(s):
	"""What the display shows now (after HdsAfisaj.state()), or why it shows nothing."""
	if not s.get("disponibil"):
		return _("Receptorul acesta nu are afișaj în față.")
	compatibilitate = s.get("compatibilitate") or {}
	if compatibilitate.get("cedat") and compatibilitate.get("text"):
		return compatibilitate["text"]
	if not s.get("pornit"):
		return _("Afișajul pornește după ce receptorul termină pornirea.")
	if not s.get("scris"):
		return _("Afișajul nu primește textul. Repornește receptorul.")
	text = s.get("color_text") if s.get("color") else s.get("text")
	if s.get("color") and not text and s.get("color_imagine"):
		text = _("Pictograma canalului") if s["color_imagine"] == "picon" else P.titlu()
	if text:
		if s.get("in_asteptare"):
			return _("În așteptare, afișajul arată: %s") % text
		return _("Acum afișajul arată: %s") % text
	return _("Acum afișajul este stins.")


def notaAlegere(d, exemplu):
	"""Note below the choice name: date note, when it currently has no value as the drawing is an example (not for short messages and
	standby: there the drawing always shows how it will be) and the reading cost."""
	parti = []
	if exemplu and d.grupa not in (D.GRUPA_EVENIMENTE, D.GRUPA_ASTEPTARE):
		parti.append(_("Acum nu are ce arăta; desenul e un exemplu."))
	if d.nota:
		parti.append(_(d.nota))
	cost = D.notaCost(d)
	if cost:
		parti.append(cost)
	return u" ".join(parti)


def titluGrupa(g):
	"""Middle column title for the row selected on the left."""
	if g == CAUTA:
		return _("Caută")
	if g == SIMPLU:
		return _("Alegere simplă")
	if g == PERSONAJ:
		return P.titlu()
	if g == SETARI:
		return _("Setări")
	if g == SALVEAZA:
		return _("Salvează și ieși")
	return D.numeGrupa(g)


def notaGrupa(g):
	"""Top note for a row in the groups column (or for a group without rows to choose in the middle)."""
	if g == CAUTA:
		return _("Caută o alegere (de ex. temperatura, canal)")
	if g == SIMPLU:
		return _("OK alege lista, apoi Verde o salvează. Catalogul complet rămâne în stânga.")
	if g == SALVEAZA:
		return _("OK salvează alegerile și închide ecranul.")
	if g == PERSONAJ:
		return P.notaGrupa()
	if g == D.GRUPA_EVENIMENTE:
		return _("Mesajele scurte trec în fața listei câteva secunde, când se întâmplă ceva.")
	if g == D.GRUPA_ASTEPTARE:
		return _("În așteptare: alegi una")
	return _("Săgețile mută, OK bifează. Stânga și dreapta trec între coloane. Alegerile bifate trec pe "
		"rând, fiecare cât ai ales; un text lung se derulează.")


def texteSus(fel, ob, exemplu=False, setari=None, stare=None, personaj=None):
	"""(name, detail, note) at the top for the selected row: ("choice", (d, f)), ("rotation", Entry), ("setting", key),
	("psetting", key), ("expression", id), ("group", g). Full texts; the screen shortens them with "…" only if they still do
	not fit. `personaj`: character settings from the screen."""
	if fel == "oras_vremea":
		return _("Caută orașul %s pentru vreme") % ob, _("Vremea"), _("OK caută orașul, fără să schimbe lista de rotire.")
	if fel == "presetare":
		return ob["titlu"], _("Alegere simplă"), notaGrupa(SIMPLU)
	if fel == "psetare":
		return P.etichetaSetare(ob), P.textSetare(ob, (personaj or {}).get(ob)), P.notaSetare(ob)
	if fel == "expresie":
		e = P.expresie(ob)
		return P.nume(e), P.textCand(e), P.notaExpresie()
	if fel == "alegere":
		d, f = ob
		if d.grupa == D.GRUPA_EVENIMENTE:
			detaliu = _("Mesaj scurt: %s") % _(f.eticheta)
		elif len(d.formate) > 1:
			detaliu = _(f.eticheta)
		else:
			detaliu = D.numeGrupa(d.grupa)
		nota = notaAlegere(d, exemplu)
		if not nota and d.grupa in (D.GRUPA_EVENIMENTE, D.GRUPA_ASTEPTARE):
			nota = notaGrupa(d.grupa)       # what a short message means, or that in standby one is chosen
		return _(d.eticheta), detaliu, nota
	if fel == "rotire":
		i = ob
		parti = []
		if len(i.d.formate) > 1:
			parti.append(_(i.f.eticheta))
		parti.append(_("Durata: %s") % A.textDurata(i.durata))
		if i.eticheta:
			parti.append(_("eticheta „%s”") % D.SCURT.get(i.d.id, u""))
		if D.areEticheta(i.d, i.f):
			nota = _("OK: mută, durata, eticheta sau scoate.")
		else:
			nota = _("OK: mută, durata sau scoate.")
		return _(i.d.eticheta), SEPARATOR.join(parti), nota
	if fel == "actiune":
		eticheta = _([e for k, e, _a in ACTIUNI if k == ob][0])
		if ob == "vremea":
			return eticheta, textActiune(ob), _("OK alege orașul și unitatea comună a temperaturii.")
		return eticheta, textActiune(ob), _("OK pornește sau oprește, pe loc. Se vede când e în lista de rotire "
			"(grupa „Ora și data”).")
	if fel == "setare":
		eticheta = _([e for k, e, _a in setariDisponibile() if k == ob][0])
		detaliu = textSetare(ob, (setari or {}).get(ob)) or u""
		if ob == "control_afisaj":
			nota = ((stare or {}).get("compatibilitate") or {}).get("text") or u""
			nota = u" ".join(p for p in (nota, _("Schimbarea se aplică după salvare.")) if p)
		elif ob == "tema_afisaj":
			nota = _("Sus vezi cum arată canalul în tema aleasă. O temă din afară se aplică după repornirea "
				"interfeței.")
		elif ob == "text":
			nota = _("OK deschide tastatura. Textul apare când „Textul tău” e în lista de rotire.")
		elif ob in ("luminozitate", "luminozitate_noapte", "luminozitate_asteptare", "noapte_de_la", "noapte_pana_la"):
			nota = _("OK alege valoarea. Luminozitatea se aplică după salvare.")
		elif ob == "oras":
			nota = _("OK alege orașul. Ora lui apare când „Ora din alt oraș” e în lista de rotire.")
		elif ob == "color_osd_canal":
			nota = _("Cu Numai OSD, Da arată canalul și sigla când nu este niciun meniu. La deschiderea meniului revine OSD. Cu Nu, fundalul rămâne negru.")
		elif ob == "color_osd_zoom":
			nota = _("Numai pe afișajul cu imaginea copiată de software. 100% arată meniul întreg; o mărire mai mare taie marginile. Televizorul rămâne neschimbat.")
		elif ob in ("color_live", "color_picon"):
			nota = _("Imaginea de pe televizor are prioritate.") + " "
			nota += _("Alege Nu ca să reapară pictograma și lista de rotire.")
		else:
			nota = _("OK alege valoarea.")
		return eticheta, detaliu, nota
	if fel == "grupa":
		g = ob
		if g in (CAUTA, SALVEAZA, SIMPLU):
			return titluGrupa(g), notaGrupa(g), u""
		if g == SETARI:
			cine = ((stare or {}).get("compatibilitate") or {}).get("text")
			if cine:
				return _("Setări"), cine, _("OK alege valoarea.")
			return _("Setări"), _("Viteza, luminozitatea, textul tău, alt oraș, vremea și ceasurile."), \
				_("OK alege valoarea.")
		if g == PERSONAJ:
			return P.titlu(), P.detaliuGrupa(personaj), P.notaGrupa()
		detaliu = textStare(stare) if stare is not None else u""
		return _("Acum pe afișaj"), detaliu, notaGrupa(g)
	return u"", u"", u""


SCARA_REZERVA = 0.94        # class skin on another screen: how much of it, so the title bar fits


def skinRezerva(latime, inaltime):
	"""Class skin (positioned for 1280x720) calculated for the current screen, for skins without the
	"HdsAfisaj" block: positions, sizes, letters and rows increase with the screen, the same on both axes, with
	room for the window title bar (which the skin draws, above the window)."""
	fx = fy = min(latime / 1280.0, inaltime / 720.0) * SCARA_REZERVA

	def numere(valoare, factori):
		parti = valoare.split(",")
		if len(parti) != len(factori) or not all(p.strip().isdigit() for p in parti):
			return valoare
		return ",".join("%d" % int(round(int(p) * k)) for p, k in zip(parti, factori))

	def inlocuieste(m):
		nume, valoare = m.group(1), m.group(2)
		if nume in ("position", "size"):
			valoare = numere(valoare, (fx, fy))
		elif nume == "itemHeight":
			valoare = numere(valoare, (fy,))
		elif nume == "font" and ";" in valoare:
			familie, marime = valoare.split(";", 1)
			if marime.isdigit():
				valoare = "%s;%d" % (familie, int(round(int(marime) * fy)))
		return '%s="%s"' % (nume, valoare)
	return re.sub(r'\b(position|size|itemHeight|font)="([^"]*)"', inlocuieste, HdsAfisaj.skin)


# ---------------------------------------------------------------- the screen

class HdsAfisaj(Screen, HelpableScreen):
	skin = """
	<screen name="HdsAfisaj" position="center,center" size="1260,700" title="Afișajul din față">
		<widget name="previzualizare" position="10,10" size="360,120" itemHeight="120" selectionDisabled="1" scrollbarMode="showNever" transparent="0" zPosition="2" />
		<widget name="ales" position="386,10" size="864,36" font="Regular;26" foregroundColor="#00F2F4F8" transparent="1" valign="center" noWrap="1" zPosition="2" />
		<widget name="detaliu" position="386,48" size="864,30" font="Regular;20" foregroundColor="#00C9D2E3" transparent="1" valign="center" noWrap="1" zPosition="2" />
		<widget name="nota" position="386,80" size="864,50" font="Regular;18" foregroundColor="#00AEB9CC" transparent="1" zPosition="2" />
		<eLabel position="10,138" size="1240,1" backgroundColor="#00505a6a" zPosition="1" />
		<widget name="titlu_grupe" position="10,144" size="270,28" font="Regular;20" foregroundColor="#00AEB9CC" valign="center" noWrap="1" zPosition="2" />
		<widget name="grupe" position="10,174" size="270,444" itemHeight="37" scrollbarMode="showOnDemand" transparent="0" zPosition="2" />
		<widget name="titlu_alegeri" position="292,144" size="560,28" font="Regular;20" foregroundColor="#00AEB9CC" valign="center" noWrap="1" zPosition="2" />
		<widget name="alegeri" position="292,174" size="560,444" itemHeight="37" scrollbarMode="showOnDemand" transparent="0" zPosition="2" />
		<widget name="titlu_rotire" position="864,144" size="386,28" font="Regular;20" foregroundColor="#00AEB9CC" valign="center" noWrap="1" zPosition="2" />
		<widget name="rotire" position="864,174" size="386,444" itemHeight="37" scrollbarMode="showOnDemand" transparent="0" zPosition="2" />
		<widget source="key_red" render="Label" position="10,656" size="300,34" font="Regular;19" backgroundColor="#9f1313" halign="center" valign="center" zPosition="1" />
		<widget source="key_green" render="Label" position="322,656" size="300,34" font="Regular;19" backgroundColor="#1f771f" halign="center" valign="center" zPosition="1" />
		<widget source="key_yellow" render="Label" position="634,656" size="300,34" font="Regular;19" backgroundColor="#a08500" halign="center" valign="center" zPosition="1" />
		<widget source="key_blue" render="Label" position="946,656" size="304,34" font="Regular;19" backgroundColor="#18188b" halign="center" valign="center" zPosition="1" />
	</screen>
	"""

	def __init__(self, session):
		try:
			marime = getDesktop(0).size()
			if marime.width() != 1280:
				self.skin = skinRezerva(marime.width(), marime.height())
		except Exception:
			pass
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.setTitle(_("Afișajul din față"))
		self.lucru = Lucru()
		self.salvat = self.lucru.cheie()
		self.previzualizat = False         # the screen sent an unsaved list to the display
		self.valori = A.Valori(session)
		self.color = getattr(A, "colorConfigurabil", A.esteColor)()
		self.colorDeLa = time.time()
		self.pozeColor = {}
		self.coloana = COL_ALEGERI
		self.randuriGrupe = [CAUTA, SIMPLU] + [g for g, _n in D.GRUPE] + [PERSONAJ, SETARI, SALVEAZA]
		self.grupa = SIMPLU
		self.cautat = u""
		self.randuriAlegeri = []           # (d, f) or ("setting", key)
		self.desenMare = None              # (Drawing, example, source) for the top drawing
		self.cadru = 0
		self.citit = 0.0
		self.inchis = False
		self.dimensiuni = {}
		self.vizibile = {}
		self.desene = {}                   # choice id -> (masks, example, read at)
		self.randuriFacute = {}            # drawn rows, after everything that changes them
		self.exemple = {}

		for nume in ("previzualizare", "grupe", "alegeri", "rotire"):
			self[nume] = MenuList([], content=eListboxPythonMultiContent)
		for nume in ("ales", "detaliu", "nota", "titlu_grupe", "titlu_alegeri", "titlu_rotire"):
			self[nume] = Label("")
		self["key_red"] = StaticText(_("Închide"))
		self["key_green"] = StaticText(_("Salvează"))
		self["key_yellow"] = StaticText(_("Mută mai sus"))
		self["key_blue"] = StaticText(_("Caută"))

		# map order matters: enigma2 gives a key to maps in the order of binding; colored keys are also
		# in ChannelSelectBaseActions, so "colors" stays before "pages", and "pages" has all its context actions
		self["actiuni"] = HelpableActionMap(self, "OkCancelActions", {
			"ok": (self.keyOk, _("Bifează alegerea sau deschide rândul ales")),
			"cancel": (self.keyInapoi, _("Închide (întreabă dacă salvezi)")),
		}, -1)
		self["directii"] = HelpableActionMap(self, "DirectionActions", {
			"up": (self.keySus, _("Rândul de sus")),
			"down": (self.keyJos, _("Rândul de jos")),
			"left": (self.keyStanga, _("Coloana din stânga")),
			"right": (self.keyDreapta, _("Coloana din dreapta")),
			"upRepeated": self.keySus,
			"downRepeated": self.keyJos,
			"leftRepeated": self._nimic,
			"rightRepeated": self._nimic,
			"upUp": self._nimic,
			"downUp": self._nimic,
			"leftUp": self._nimic,
			"rightUp": self._nimic,
		}, -1)
		self["culori"] = HelpableActionMap(self, "ColorActions", {
			"red": (self.keyInapoi, _("Închide (întreabă dacă salvezi)")),
			"green": (self.keySalveaza, _("Salvează și închide")),
			"yellow": (self.keyGalben, _("Mută mai sus alegerea din lista de rotire")),
			"blue": (self.keyCauta, _("Caută o alegere după nume")),
		}, -1)
		self["pagini"] = HelpableActionMap(self, "ChannelSelectBaseActions", {
			"nextBouquet": (self.keyPaginaSus, _("O pagină mai sus")),
			"prevBouquet": (self.keyPaginaJos, _("O pagină mai jos")),
			"prevMarker": self.keyPaginaSus,
			"nextMarker": self.keyPaginaJos,
			"showAllServices": self.keyInapoi,
			"showSatellites": self.keySalveaza,
			"showProviders": self.keyGalben,
			"showFavourites": self.keyCauta,
		}, -1)

		self.timer = eTimer()
		self.timer.callback.append(self._bate)
		self.amanare = eTimer()
		self.amanare.callback.append(self._arataGrupa)
		self.reimprospatare = eTimer()
		self.reimprospatare.callback.append(self._reimprospateaza)
		self.onLayoutFinish.append(self._pregateste)
		self.onShown.append(self._pornesteCeasul)
		self.onHide.append(self._opresteCeasurile)
		self.onClose.append(self._laInchidere)

	# ------------------------------------------------------------ preparation and shutdown

	def _pregateste(self):
		try:
			self.f = scara(self["grupe"].instance.size().width())
		except Exception:
			self.f = scara()
		# enlarged text (Text size over 100 %): top note also has room for the tails of the last row, from the 8 px free
		# until the line below (at 130 % they were cut); at 100 % nothing
		try:
			from Components import HdsMarireText as MT
			MT.locPentruCozi(self["nota"].instance, int(8 * self.f))
		except Exception as e:
			print("[HdsAfisaj] textul marit: %s" % e)
		self.fontRand, self.inaltime = _font("HdsAfisajRand", "Regular", 28, 56, self.f)
		self.fontMic, _h = _font("HdsAfisajMic", "Regular", 24, 56, self.f)
		self.fonturi = {0: numeSiMarime(self.fontRand, "Regular", int(28 * self.f)),
			1: numeSiMarime(self.fontMic, "Regular", int(24 * self.f))}
		self.inaltime2 = max(int(round(self.inaltime * RAND_DUBLU)),
			inaltimeLinie(self.fonturi[0][1]) + inaltimeLinie(self.fonturi[1][1]) + 6)
		self.c = dict((k, _culoare(k)) for k in CULORI)
		for nume in ("grupe", "alegeri", "rotire", "previzualizare"):
			try:
				s = self[nume].instance.size()
				self.dimensiuni[nume] = (s.width(), s.height())
			except Exception:
				f = self.f
				self.dimensiuni[nume] = {"grupe": (int(400 * f), int(560 * f)), "alegeri": (int(700 * f), int(560 * f)),
					"rotire": (int(572 * f), int(560 * f)), "previzualizare": (int(540 * f), int(196 * f))}[nume]
		# rows fill the entire list (without a row cut off at the bottom when letters are enlarged): height adjusted
		# to how many full rows fit
		self.inaltime = self._potrivit("grupe", self.inaltime)
		self.inaltime2 = self._potrivit("alegeri", self.inaltime2)
		inaltimi = {"grupe": self.inaltime, "alegeri": self.inaltime2, "rotire": self.inaltime2}
		for nume in ("grupe", "alegeri", "rotire", "previzualizare"):
			lista = self[nume]
			lista.l.setFont(0, self.fontRand)
			lista.l.setFont(1, self.fontMic)
			if nume != "previzualizare":
				lista.l.setItemHeight(inaltimi[nume])
				self.vizibile[nume] = max(1, self.dimensiuni[nume][1] // max(1, inaltimi[nume]))
		self.etichete = {}
		for nume, (familie, marime) in FONTURI_ETICHETE.items():
			if self.f >= 0.9 and familie:
				fm = (familie, marime * procentFonturi() // 100)
			else:
				fm = ("Regular", int(FONTURI_CLASA[nume] * max(1.0, self.f / SCARA_CLASA) * procentFonturi() // 100))
			try:
				lat = self[nume].instance.size().width()
			except Exception:
				lat = {"ales": 1144, "detaliu": 1144, "titlu_grupe": 400, "titlu_alegeri": 700, "titlu_rotire": 572}[nume]
				lat = int(lat * self.f)
			self.etichete[nume] = (fm[0], fm[1], lat)
		try:
			self["previzualizare"].l.setItemHeight(self.dimensiuni["previzualizare"][1])
		except Exception:
			pass
		self["previzualizare"].selectionEnabled(False)
		self._eticheta("titlu_grupe", _("Grupe"))
		self._deseneazaGrupe()
		self["grupe"].moveToIndex(1)      # first group; "Search" stays above
		self._arataGrupa()
		self._deseneazaRotirea()
		self._focus()

	def _potrivit(self, nume, h):
		"""Row height `h` increased enough to fit an integer number of rows in the `nume` list."""
		inalt = self.dimensiuni.get(nume, (0, 0))[1]
		if inalt <= 0 or h <= 0:
			return h
		return max(h, inalt // max(1, inalt // h))

	def _pornesteCeasul(self):
		self._bate()
		self.reimprospatare.start(REIMPROSPATARE_MS, False)

	def _opresteCeasurile(self):
		self.timer.stop()
		self.reimprospatare.stop()

	def _laInchidere(self):
		self.inchis = True
		self.timer.stop()
		self.amanare.stop()
		self.reimprospatare.stop()
		for t, f in ((self.timer, self._bate), (self.amanare, self._arataGrupa),
				(self.reimprospatare, self._reimprospateaza)):
			try:
				t.callback.remove(f)
			except ValueError:
				pass

	def _nimic(self):
		pass

	def _eticheta(self, nume, text):
		"""A top label on a single row, with the full text: when it does not fit, it scrolls (lib/gui/elabel.h)."""
		self[nume].setText(u"%s" % (text or u""))

	# ------------------------------------------------------------ rows

	def _latime(self, nume):
		return self.dimensiuni.get(nume, (600, 560))[0]

	def _text(self, x, y, w, h, text, font, culoare, culoareAleasa=None, dreapta=False):
		steaguri = (RT_HALIGN_RIGHT if dreapta else RT_HALIGN_LEFT) | RT_VALIGN_CENTER
		return MultiContentEntryText(pos=(x, y), size=(max(10, w), h), font=font, flags=steaguri,
			text=u"%s" % (text or u""), color=culoare, color_sel=culoareAleasa or self.c["alb"])

	def _rand(self, w, h, linii, casuta=None, desen=None, exemplu=False, dreapta=u"", culoareDreapta=None,
			margine=MARGINE_DREAPTA, imagine=None):
		"""A row: checkbox (None = none, True/False = checked or not), one or two lines of text [(text, font, color)], a small text
		to the right (on the second line when there are two) and the small drawing. The first element is not None: the row
		can be selected (eListboxPythonMultiContent)."""
		c = self.c
		f = self.f
		e = [linii[0][0] or u" "]
		x = int(12 * f)
		if casuta is not None:
			lat = int(min(h, self.inaltime) * 0.46)
			sus = (h - lat) // 2
			b = max(2, lat // 10)
			e.append(MultiContentEntryText(pos=(x, sus), size=(lat, lat), font=0, text="", backcolor=c["chenar"],
				backcolor_sel=c["alb"]))
			e.append(MultiContentEntryText(pos=(x + b, sus + b), size=(lat - 2 * b, lat - 2 * b), font=0, text="",
				backcolor=c["casuta"], backcolor_sel=c["casuta"]))
			if casuta:
				m = max(3, lat // 4)
				e.append(MultiContentEntryText(pos=(x + m, sus + m), size=(lat - 2 * m, lat - 2 * m), font=0, text="",
					backcolor=c["bun"], backcolor_sel=c["bun"]))
			x += lat + int(14 * f)
		capat = w - int(margine * f)     # room for the list scrollbar
		if imagine:
			hd = max(24, h - int(8 * f))
			ld = int(hd * 1.5)
			capat -= ld
			e.extend(self._intrariPoza(imagine, capat, (h - hd) // 2, ld, hd))
			capat -= int(12 * f)
		elif self.color and desen is not None:
			ld = min(int(w * 0.38), max(int(80 * f),
				int(latimeText(desen, *self.fonturi[1])) + int(12 * f)))
			capat -= ld
			e.append(self._text(capat, 0, ld, h, desen, 1, c["text2"]))
			capat -= int(12 * f)
		elif desen is not None:
			hd = int(min(h, self.inaltime) * 0.56)
			ld = latimeDesen(hd)
			capat -= ld
			e.extend(intrariDesen(desen, capat, (h - hd) // 2, hd, exemplu, stinse=False))
			capat -= int(12 * f)
		cd = culoareDreapta or c["eticheta"]
		if len(linii) == 1:
			sus, jos = 0, h
		else:
			sus = int(h * 0.54)
			jos = h - sus + int(2 * f)
		ldr = 0
		if dreapta:
			familie, marime = self.fonturi[1]
			ldr = min(int(latimeText(dreapta, familie, marime)) + int(8 * f), (capat - x) // 2)
			y = 0 if len(linii) == 1 else sus - int(2 * f)
			e.append(self._text(capat - ldr, y, ldr, jos if len(linii) > 1 else h, dreapta, 1, cd, dreapta=True))
		text, font, culoare = linii[0]
		lat1 = capat - x - (ldr + int(8 * f) if ldr and len(linii) == 1 else 0)
		e.append(self._text(x, 0, lat1, sus if len(linii) > 1 else h, text, font, culoare or c["text"]))
		if len(linii) > 1:
			text, font, culoare = linii[1]
			lat2 = capat - x - (ldr + int(8 * f) if ldr else 0)
			e.append(self._text(x, sus - int(2 * f), lat2, jos, text, font, culoare or c["eticheta"],
				culoareAleasa=0xDDE3EE))
		return e

	def _intrariPoza(self, imagine, x, y, w, h):
		"""Local PNG, shrunk into its box without changing proportions."""
		try:
			import os
			from Components import HdsAfisajColor as C
			from Components.MultiContent import MultiContentEntryPixmapAlphaBlend
			from Tools.LoadPixmap import LoadPixmap
			cale = (getattr(getattr(A, "_afisaj", None), "_picon", "") if imagine == "picon"
				else imagine if os.path.isabs(imagine) else os.path.join(os.path.dirname(C.DOSAR), imagine))
			st = os.stat(cale) if cale else None
			cheie = (cale, st.st_mtime_ns, st.st_size) if st is not None else (cale, 0, 0)
			png = self.pozeColor.get(cheie)
			if png is None:
				# Live frames have different revisions; neither the native cache
				# nor the menu cache keeps a picture for every minute of operation.
				if len(self.pozeColor) >= 24:
					self.pozeColor.clear()
				png = LoadPixmap(cale, cached=False) if cale else None
				self.pozeColor[cheie] = png
			if png is not None:
				marime = png.size()
				k = min(float(w) / marime.width(), float(h) / marime.height())
				lat, inalt = int(marime.width() * k), int(marime.height() * k)
				return [MultiContentEntryPixmapAlphaBlend(pos=(x + (w - lat) // 2, y + (h - inalt) // 2),
					size=(lat, inalt), png=png, flags=1)]
		except Exception as e:
			_jurnal("poza personajului: %r" % (e,))
		return []

	def _textColor(self, d, f, citeste=True):
		"""Integer value, or example, keeping its letters and signs."""
		from Components import HdsAfisajColor as C
		pereche = D.pereche(d, f, self.valori.valoare(d)) if citeste else None
		exemplu = pereche is None
		if exemplu:
			pereche = D.pereche(d, f, D.exemplu(d, f))
		return C.textColor(pereche, time.time() - self.colorDeLa, d.id, f.id), exemplu

	def _randMesaj(self, w, h, text, culoare):
		"""A row with a message (empty list, OK saves): on one line if it fits, otherwise on two, with small letters."""
		familie, marime = self.fonturi[0]
		loc = w - int((12 + MARGINE_DREAPTA) * self.f)
		if latimeText(text, familie, marime) <= loc - max(6, loc // 40) or h < inaltimeLinie(self.fonturi[1][1]) * 2:
			return self._rand(w, h, [(text, 0, culoare)])
		familie, marime = self.fonturi[1]
		bucati = imparte(text, familie, marime, loc)
		return self._rand(w, h, [(b, 1, culoare) for b in bucati])

	def _facut(self, cheie, fa):
		"""Row drawn for `cheie` (everything that changes it), done only once."""
		r = self.randuriFacute.get(cheie)
		if r is None:
			if len(self.randuriFacute) > 2000:
				self.randuriFacute.clear()
			r = fa()
			self.randuriFacute[cheie] = r
		return r

	def _desenMic(self, d, f, citeste):
		"""(masks, example) for a choice row: current value for visible rows (read at most once at
		REIMPROSPATARE_MS), otherwise the last read or the example."""
		cheie = D.idAlegere(d, f)
		st = self.desene.get(cheie)
		acum = time.time()
		if citeste and (st is None or st[2] is None or acum - st[2] >= REIMPROSPATARE_MS / 1000.0 or acum < st[2]):
			if self.color:
				text, exemplu = self._textColor(d, f)
				st = (text, exemplu, acum)
			else:
				desen, exemplu = self.valori.desen(d, f, self._viteza())
				st = ((desen.cadre[0] if desen is not None else [L.GOL] * L.LATIME), exemplu, acum)
			self.desene[cheie] = st
		elif st is None:
			if self.color:
				return self._textColor(d, f, False)
			cheieEx = (cheie, self._viteza())
			masti = self.exemple.get(cheieEx)
			if masti is None:
				desen = D.desenExemplu(d, f, self._viteza())
				masti = desen.cadre[0] if desen is not None else [L.GOL] * L.LATIME
				self.exemple[cheieEx] = masti
			return masti, True
		return st[0], st[1]

	def _fereastra(self, nume, n):
		"""(from, to) visible rows of the `nume` list, with a page around them."""
		v = self.vizibile.get(nume, 10)
		i = self[nume].getSelectionIndex() or 0
		return max(0, i - v), min(n, i + v + 1)

	def _deseneazaGrupe(self):
		w, h = self._latime("grupe"), self.inaltime
		randuri = []
		for g in self.randuriGrupe:
			if g == CAUTA:
				text = _("Caută…") if not self.cautat else _("Caută: %s") % self.cautat
				randuri.append(self._facut(("g", g, text), lambda: self._rand(w, h, [(text, 0, self.c["chihlimbar"])],
					margine=MARGINE_GRUPE)))
			elif g in (SETARI, SALVEAZA, SIMPLU):
				culoare = self.c["chihlimbar"] if g == SETARI else self.c["bun"]
				randuri.append(self._facut(("g", g), lambda: self._rand(w, h, [(titluGrupa(g), 0, culoare)],
					margine=MARGINE_GRUPE)))
			elif g == PERSONAJ:
				# to the right of "On", when the mode is on on the screen
				pornit = P.textSetare("personaj", "pornit") if self.lucru.personaj.get("personaj") == "pornit" else u""
				randuri.append(self._facut(("g", g, pornit), lambda: self._rand(w, h, [(titluGrupa(g), 0, None)],
					dreapta=pornit, culoareDreapta=self.c["bun"], margine=MARGINE_GRUPE)))
			else:
				n = self.lucru.numarBifate(g)
				randuri.append(self._facut(("g", g, n), lambda: self._rand(w, h, [(D.numeGrupa(g), 0, None)],
					dreapta=u"%d" % n if n else u"", culoareDreapta=self.c["bun"], margine=MARGINE_GRUPE)))
		lista = self["grupe"]
		idx = lista.getSelectionIndex() or 0
		lista.setList(randuri)
		lista.moveToIndex(min(idx, len(randuri) - 1))

	def _grupaDinCursor(self):
		i = self["grupe"].getSelectionIndex() or 0
		return self.randuriGrupe[max(0, min(i, len(self.randuriGrupe) - 1))]

	def _arataGrupa(self):
		"""Middle column for the row selected on the left (group, search or settings)."""
		if self.inchis:
			return
		g = self._grupaDinCursor()
		if g == CAUTA:
			if self.cautat:
				self.randuriAlegeri = list(D.cauta(self.cautat))
				titlu = _("Găsite pentru „%s”: %d") % (self.cautat, len(self.randuriAlegeri))
				if not self.randuriAlegeri and D.pareOras(self.cautat):
					self.randuriAlegeri = [("oras_vremea", self.cautat)]
			else:
				self.randuriAlegeri = []
				titlu = titluGrupa(g)
		elif g == SIMPLU:
			self.randuriAlegeri = [("presetare", p) for p in D.presetari(self.color)]
			titlu = titluGrupa(g)
		elif g == SETARI:
			# Use the same hardware snapshot for the rows, labels and values of this group.
			self.optiuniAfisaj = setariDisponibile()
			self.randuriAlegeri = [("setare", k) for k, _e, _a in self.optiuniAfisaj]
			self.randuriAlegeri += [("actiune", k) for k, _e, _a in ACTIUNI]
			titlu = titluGrupa(g)
		elif g == PERSONAJ:
			self.randuriAlegeri = [("psetare", k) for k in P.CHEI] + [("expresie", e.id) for e in P.EXPRESII]
			titlu = titluGrupa(g)
		elif g == SALVEAZA:
			self.randuriAlegeri = []
			titlu = titluGrupa(g)
		else:
			self.randuriAlegeri = D.alegeriGrupa(g)
			titlu = titluGrupa(g)
		alta = g != self.grupa
		self.grupa = g
		self._eticheta("titlu_alegeri", titlu)
		self._deseneazaAlegeri(pastreaza=not alta)
		self._actualizeazaDetaliul()

	def _randAlegere(self, w, h, d, f, bifat, masti, exemplu):
		cheie = ("a", D.idAlegere(d, f), bifat, tuple(masti), exemplu)

		def fa():
			linii = [(_(d.eticheta), 0, None)]
			if len(d.formate) > 1:
				linii.append((_(f.eticheta), 1, None))
			return self._rand(w, h, linii, casuta=bifat, desen=masti, exemplu=exemplu)
		return self._facut(cheie, fa)

	def _randSetare(self, w, h, cheie, actiune=False):
		if actiune:
			eticheta = [e for k, e, _a in ACTIUNI if k == cheie][0]
			valoare = textActiune(cheie)
		else:
			eticheta = [e for k, e, _a in self.optiuniAfisaj if k == cheie][0]
			valoare = textSetare(cheie, self.lucru.setari.get(cheie), self.optiuniAfisaj)
		return self._facut(("s", cheie, valoare), lambda: self._rand(w, h, [(_(eticheta), 0, None),
			(valoare, 1, self.c["text2"])]))

	def _randPersonaj(self, w, h, cheie):
		"""A character setting: name, value from the screen on the second line."""
		eticheta = P.etichetaSetare(cheie)
		valoare = P.textSetare(cheie, self.lucru.personaj.get(cheie))
		return self._facut(("p", cheie, valoare), lambda: self._rand(w, h, [(eticheta, 0, None),
			(valoare, 1, self.c["text2"])]))

	def _randExpresie(self, w, h, id_):
		"""A character expression: name, when it appears, small drawing of its head frame."""
		e = P.expresie(id_)
		if self.color:
			imagine = "afisaj-color/480x320/personaj/%s.png" % id_
			return self._facut(("ec", id_), lambda: self._rand(w, h,
				[(P.nume(e), 0, None), (P.cand(e), 1, None)], imagine=imagine))
		return self._facut(("e", id_), lambda: self._rand(w, h, [(P.nume(e), 0, None), (P.cand(e), 1, None)],
			desen=e.cadre[e.fata]))

	def _deseneazaAlegeri(self, pastreaza=True):
		w, h = self._latime("alegeri"), self.inaltime2
		lista = self["alegeri"]
		idx = (lista.getSelectionIndex() or 0) if pastreaza else 0
		if not pastreaza:
			lista.moveToIndex(0)
		de_la, pana_la = self._fereastra("alegeri", len(self.randuriAlegeri))
		randuri = []
		for i, r in enumerate(self.randuriAlegeri):
			if r[0] in ("oras_vremea", "presetare"):
				text = (_("Caută orașul %s pentru vreme") % r[1]) if r[0] == "oras_vremea" else r[1]["titlu"]
				randuri.append(self._rand(w, h, [(text, 0, self.c["chihlimbar"])]))
				continue
			if r[0] in ("setare", "actiune"):
				randuri.append(self._randSetare(w, h, r[1], r[0] == "actiune"))
				continue
			if r[0] == "psetare":
				randuri.append(self._randPersonaj(w, h, r[1]))
				continue
			if r[0] == "expresie":
				randuri.append(self._randExpresie(w, h, r[1]))
				continue
			d, f = r
			masti, exemplu = self._desenMic(d, f, de_la <= i < pana_la)
			randuri.append(self._randAlegere(w, h, d, f, self.lucru.bifat(d, f), masti, exemplu))
		if not randuri:
			if self.grupa == SALVEAZA:
				gol = _("OK salvează alegerile și închide ecranul.")
			elif self.grupa == CAUTA:
				gol = _("Caută: OK deschide tastatura de pe ecran")
			else:
				gol = _("Nimic de arătat aici.")
			culoare = self.c["bun"] if self.grupa == SALVEAZA else self.c["chihlimbar"]
			randuri.append(self._facut(("m", gol), lambda: self._randMesaj(w, h, gol, culoare)))
		lista.setList(randuri)
		lista.moveToIndex(min(idx, len(randuri) - 1))

	def _randRotire(self, w, h, n, i, masti, exemplu):
		parti = []
		if len(i.d.formate) > 1:
			parti.append(_(i.f.eticheta))
		if i.eticheta:
			parti.append(D.SCURT.get(i.d.id, u""))
		durata = A.textDurata(i.durata)
		cheie = ("r", n, i.text(), tuple(masti), exemplu)
		linii = [(u"%d. %s" % (n, _(i.d.eticheta)), 0, None), (SEPARATOR.join(parti) or u" ", 1, None)]
		return self._facut(cheie, lambda: self._rand(w, h, linii, desen=masti, exemplu=exemplu, dreapta=durata))

	def _deseneazaRotirea(self):
		w, h = self._latime("rotire"), self.inaltime2
		de_la, pana_la = self._fereastra("rotire", len(self.lucru.lista))
		randuri = []
		for n, i in enumerate(self.lucru.lista):
			masti, exemplu = self._desenMic(i.d, i.f, de_la <= n < pana_la)
			randuri.append(self._randRotire(w, h, n + 1, i, masti, exemplu))
		if not randuri:
			gol = _("Lista e goală: afișajul arată ora.")
			randuri.append(self._facut(("m", gol), lambda: self._randMesaj(w, h, gol, self.c["stins"])))
		lista = self["rotire"]
		idx = lista.getSelectionIndex() or 0
		lista.setList(randuri)
		lista.moveToIndex(min(idx, len(randuri) - 1))
		self._eticheta("titlu_rotire", _("Lista de rotire (%d)") % len(self.lucru.lista))

	def _reimprospateaza(self):
		"""Visible rows with current values (clock, temperature), once at REIMPROSPATARE_MS."""
		if self.inchis:
			return
		self.valori.reimprospateaza()
		self._deseneazaAlegeri()
		self._deseneazaRotirea()
		fel, ob = self._randAles()
		if (fel == "setare" and ob == "control_afisaj") or (fel == "grupa" and ob == SETARI):
			self._actualizeazaDetaliul()

	def _focus(self):
		for col, nume in ((COL_GRUPE, "grupe"), (COL_ALEGERI, "alegeri"), (COL_ROTIRE, "rotire")):
			self[nume].selectionEnabled(col == self.coloana)
		self._actualizeazaDetaliul()

	# ------------------------------------------------------------ selected row and large drawing

	def _viteza(self):
		try:
			return int(self.lucru.setari.get("viteza") or A.VITEZA_IMPLICITA)
		except ValueError:
			return int(A.VITEZA_IMPLICITA)

	def _randAles(self):
		"""(type, object) of the selected row: ("choice", (d, f)), ("setting", key), ("rotation", Entry), ("group", g)."""
		if self.coloana == COL_ALEGERI:
			i = self["alegeri"].getSelectionIndex() or 0
			if 0 <= i < len(self.randuriAlegeri):
				r = self.randuriAlegeri[i]
				return (r[0], r[1]) if r[0] in _FARA_DATA else ("alegere", r)
			return None, None
		if self.coloana == COL_ROTIRE:
			i = self["rotire"].getSelectionIndex() or 0
			if 0 <= i < len(self.lucru.lista):
				return "rotire", self.lucru.lista[i]
			return None, None
		return "grupa", self._grupaDinCursor()

	def _actualizeazaDetaliul(self):
		fel, ob = self._randAles()
		viteza = self._viteza()
		self.desenMare = None
		exemplu = False
		stare = None
		if fel == "alegere":
			d, f = ob
			if self.color:
				_text, exemplu = self._textColor(d, f)
			else:
				desen, exemplu = self.valori.desen(d, f, viteza, singur=True)
				self.desenMare = (desen, exemplu, (d, f, False))
		elif fel == "rotire":
			if self.color:
				_text, exemplu = self._textColor(ob.d, ob.f)
			else:
				desen, exemplu = self.valori.desen(ob.d, ob.f, viteza, singur=True)
				if desen is not None and ob.eticheta:
					desen = A.cuEticheta(ob.d, desen)
				self.desenMare = (desen, exemplu, (ob.d, ob.f, ob.eticheta))
		elif fel == "expresie":
			# expression frame by frame, as on the display; has no re-readable value
			self.desenMare = (P.desen(P.expresie(ob)), False, None)
		elif fel is None:
			# middle column without rows to choose (Search before searching, Save and exit): group texts
			fel, ob = "grupa", self.grupa
		if (fel == "grupa" and ob not in (CAUTA, SALVEAZA, PERSONAJ, SIMPLU)) or \
				(fel == "setare" and ob == "control_afisaj"):
			try:
				stare = A.stare()
			except Exception as e:
				_jurnal("starea: %r" % (e,))
				stare = {}
		ales, detaliu, nota = texteSus(fel, ob, exemplu, self.lucru.setari, stare, self.lucru.personaj)
		self._eticheta("ales", ales)
		self._eticheta("detaliu", detaliu)
		self["nota"].setText(nota)
		self.cadru = 0
		self.citit = 0.0
		self.colorDeLa = time.time()
		self._deseneazaMare()

	def _masti(self):
		"""Large drawing masks now: selected row or, on groups and settings, what is on the actual display."""
		if self.desenMare is None or self.desenMare[0] is None:
			try:
				return A.stare()["masti"], False
			except Exception:
				return [L.GOL] * L.LATIME, False
		desen, exemplu, _s = self.desenMare
		return desen.cadre[self.cadru % len(desen.cadre)], exemplu

	def _deseneazaMare(self):
		if self.color:
			self._deseneazaColor()
			return
		masti, exemplu = self._masti()
		w, h = self.dimensiuni.get("previzualizare", (520, 190))
		hd = int(h * 0.72)
		ld = latimeDesen(hd)
		x = max(0, (w - ld) // 2)
		# RPA0612A (AS565, Vu+ Duo2): the first field of the row is not drawn; it carries the text of what will appear on the display,
		# so the row does not seem empty in screen readings (assistance), where the segment drawing has no text
		e = [u"pe afisaj: %s" % (textDinMasti(masti) or u"(nimic aprins)")] + \
			intrariDesen(masti, x, (h - hd) // 2, hd, exemplu, stinse=True)
		self["previzualizare"].setList([e])

	def _deseneazaColor(self):
		"""Same native frame as the LCD, proportionally framed in the menu."""
		from Components import HdsAfisajColor as C
		fel, ob = self._randAles()
		alegere, expresie = "", ""
		if fel == "expresie":
			expresie = ob
		elif fel in ("alegere", "rotire"):
			d, f = ob if fel == "alegere" else (ob.d, ob.f)
			alegere = D.idAlegere(d, f)
		w, h = self.dimensiuni.get("previzualizare", (520, 190))
		tema = picon = None
		if fel == "setare":
			tema, picon = previzualizareSetare(fel, ob, self.lucru.setari)
		try:
			if tema is not None:
				# "Display theme" or "Channel icon" row: channel viewed with the choice from the screen, unsaved
				_date, imagine, revizie = C.cadruTema(tema, picon, self.valori)
			else:
				_date, imagine, revizie = C.cadruPrevizualizare(alegere=alegere,
					expresie=expresie, cadru=self.cadru if expresie else 0, valori=self.valori)
		except Exception as eroare:
			_jurnal("cadrul color: %r" % (eroare,))
			imagine, revizie = "", ""
		cheie = (revizie, imagine, w, h)
		if getattr(self, "_colorCadruCheie", None) == cheie:
			return
		e = [None, MultiContentEntryText(pos=(0, 0), size=(w, h), font=0, text="",
			backcolor=SEG_FUNDAL, backcolor_sel=SEG_FUNDAL)]
		if imagine:
			e.extend(self._intrariPoza(imagine, 0, 0, w, h))
		self["previzualizare"].setList([e])
		self._colorCadruCheie = cheie

	def _bate(self):
		"""Large drawing animation: next frame at its duration; value is re-read at most once per second."""
		if self.inchis:
			return
		if self.color and (self.desenMare is None or self.desenMare[0] is None):
			self.valori.reimprospateaza()
			self._deseneazaMare()
			self.timer.start(PAS_STATIC_MS, True)
			return
		ms = PAS_STATIC_MS
		if self.desenMare is not None and self.desenMare[0] is not None:
			desen = self.desenMare[0]
			if len(desen.cadre) > 1:
				ms = desen.durate[self.cadru % len(desen.cadre)] or PAS_STATIC_MS
				self.cadru = (self.cadru + 1) % len(desen.cadre)
			acum = time.time()
			if self.desenMare[2] is not None and acum - self.citit >= RECITIRE_S and self.cadru == 0:
				self.citit = acum
				d, f, eticheta = self.desenMare[2]
				self.valori.reimprospateaza()
				nou, exemplu = self.valori.desen(d, f, self._viteza(), singur=True)
				if nou is not None and eticheta:
					nou = A.cuEticheta(d, nou)
				if nou is not None and nou != desen:
					self.desenMare = (nou, exemplu, self.desenMare[2])
		self._deseneazaMare()
		self.timer.start(max(100, ms), True)

	# ------------------------------------------------------------ changes

	def _schimbat(self, mesaj=u""):
		"""After a change: columns (only changed rows are redrawn), count on the left and actual
		display (preview)."""
		self._deseneazaGrupe()
		self._deseneazaAlegeri()
		self._deseneazaRotirea()
		try:
			A.previzualizeaza(A.scrieLista(self.lucru.lista), self.lucru.asteptare)
			self.previzualizat = True
		except Exception as e:
			_jurnal("previzualizarea: %r" % (e,))
		self._actualizeazaDetaliul()
		if mesaj:
			self["nota"].setText(mesaj)

	def keyOk(self):
		fel, ob = self._randAles()
		if self.coloana == COL_GRUPE:
			if ob == CAUTA:
				self.keyCauta()
				return
			if ob == SALVEAZA:
				self.keySalveaza()
				return
			self.coloana = COL_ALEGERI
			self._focus()
			return
		if fel is None and self.coloana == COL_ALEGERI:
			# the unique middle row says what OK does: saves, or opens the search keyboard
			if self.grupa == SALVEAZA:
				self.keySalveaza()
			elif self.grupa == CAUTA:
				self.keyCauta()
			return
		if fel == "oras_vremea":
			from Screens.HdsVremea import HdsVremea
			self.session.openWithCallback(self._dupaVremea, HdsVremea, cautare=ob)
		elif fel == "presetare":
			self.lucru.lista = A.citesteLista(ob["lista"])
			self._schimbat(_("Ai schimbări nesalvate. Salvează le păstrează."))
		elif fel == "alegere":
			d, f = ob
			if d.id == "texte.liber" and not self.lucru.setari.get("text") and not self.lucru.bifat(d, f):
				self._cereText(lambda: self._schimbat(self.lucru.comuta(d, f)))
				return
			self._schimbat(self.lucru.comuta(d, f))
		elif fel == "setare":
			self._alegeSetarea(ob)
		elif fel == "actiune":
			self._alegeActiunea(ob)
		elif fel == "psetare":
			self._alegePersonaj(ob)
		elif fel == "expresie":
			# once on the actual display, now (and with mode off)
			_reusit, mesaj = A.arataExpresia(ob)
			self["nota"].setText(mesaj)
		elif fel == "rotire":
			self._meniuRotire()

	def _alegePersonaj(self, cheie):
		"""A character setting: its choices; saved with the others."""
		alegeri = P.ALEGERI[cheie]()
		acum = self.lucru.personaj.get(cheie)
		valori = [v for v, _t in alegeri]
		sel = valori.index(acum) if acum in valori else 0

		def gata(r):
			if r is None:
				return
			self.lucru.personaj[cheie] = r[1]
			self._schimbat()
		self.session.openWithCallback(gata, ChoiceBox, title=P.etichetaSetare(cheie), list=[(t, v) for v, t in alegeri],
			selection=sel)

	def _alegeActiunea(self, cheie):
		"""Minute timer or stopwatch: started or stopped on the spot (they are display clocks, not settings)."""
		if cheie == "vremea":
			from Screens.HdsVremea import HdsVremea
			self.session.openWithCallback(self._dupaVremea, HdsVremea)
			return
		eticheta, alegeri = [(e, a) for k, e, a in ACTIUNI if k == cheie][0]
		lista = [(t, v) for v, t in alegeri()]

		def gata(r):
			if r is None:
				return
			if cheie == "minutar":
				reusit, mesaj = A.minutar(r[1])
			else:
				reusit, mesaj = A.cronometru(r[1])
			self._deseneazaAlegeri()
			self._actualizeazaDetaliul()
			self["nota"].setText(mesaj)
		self.session.openWithCallback(gata, ChoiceBox, title=_(eticheta), list=lista)

	def _dupaVremea(self, *args):
		self.desene.clear()
		self.randuriFacute.clear()
		self._deseneazaAlegeri()
		self._deseneazaRotirea()
		self._actualizeazaDetaliul()

	def _cereText(self, dupa=None):
		def gata(text):
			if text is None:
				return
			self.lucru.setari["text"] = u"".join(c for c in text if c >= u" ")[:A.MAX_TEXT].strip()
			if dupa is not None and self.lucru.setari["text"]:
				dupa()
			else:
				self._schimbat()
		self.session.openWithCallback(gata, VirtualKeyBoard, title=_("Textul tău pe afișaj (derulat dacă e lung)"),
			text=self.lucru.setari.get("text") or u"")

	def _alegeSetarea(self, cheie):
		if cheie == "panou_plan":
			from Screens.HdsAfisajEditare import HdsAfisajEditare
			def gata(plan):
				if plan is not None:
					self.lucru.setari[cheie] = plan
					self._schimbat()
			self.session.openWithCallback(gata, HdsAfisajEditare, self.lucru.setari.get(cheie, "{}"))
			return
		from Components import HdsAfisajPagini as PP
		if cheie == "panou_cont_posta":
			from Screens.HdsAfisajPosta import HdsAfisajPosta
			def contGata(cale):
				if cale:
					self.lucru.setari[cheie] = cale
					self._schimbat()
			self.session.openWithCallback(contGata, HdsAfisajPosta)
			return
		if cheie.startswith("panou_") and cheie[6:] in dict(PP.CAMPURI) and cheie[6:] not in PP.ALEGERI_CAMPURI:
			from Screens.VirtualKeyBoard import VirtualKeyBoard
			from Components import HdsAfisajPagini as PP
			def gata(text):
				if text is not None:
					self.lucru.setari[cheie] = text
					self._schimbat()
			self.session.openWithCallback(gata, VirtualKeyBoard, title=_(dict(PP.CAMPURI)[cheie[6:]]),
				text=self.lucru.setari.get(cheie, ""))
			return
		if cheie == "text":
			self._cereText()
			return
		alegeri = [a for k, _e, a in setariDisponibile() if k == cheie][0]()
		acum = self.lucru.setari.get(cheie)
		lista = [(t, v) for v, t in alegeri]
		sel = max(0, [v for v, _t in alegeri].index(acum)) if acum in [v for v, _t in alegeri] else 0

		def gata(r):
			if r is None:
				return
			self.lucru.setari[cheie] = r[1]
			self._schimbat()
		titlu = _([e for k, e, _a in setariDisponibile() if k == cheie][0])
		self.session.openWithCallback(gata, ChoiceBox, title=titlu, list=lista, selection=sel)

	def _meniuRotire(self):
		i = self["rotire"].getSelectionIndex() or 0
		if not 0 <= i < len(self.lucru.lista):
			return
		intrare = self.lucru.lista[i]
		lista = [(_("Mută mai sus"), "sus"), (_("Mută mai jos"), "jos")]
		if D.areEticheta(intrare.d, intrare.f):
			if intrare.eticheta:
				lista.append((_("Fără eticheta înainte"), "fara_eticheta"))
			else:
				lista.append((_("Cu eticheta „%s” înainte, 1 s") % D.SCURT[intrare.d.id], "eticheta"))
		lista.append((_("Scoate din listă"), "scoate"))
		sel = len(lista)
		for k, dur in enumerate(A.DURATE):
			if dur == intrare.durata:
				sel = len(lista) + k
		lista += [((_("Durata: %s (acum)") if dur == intrare.durata else _("Durata: %s")) % A.textDurata(dur),
			"d%d" % dur) for dur in A.DURATE]

		def gata(r):
			if r is None:
				return
			ce = r[1]
			if ce in ("sus", "jos"):
				j = self.lucru.muta(i, -1 if ce == "sus" else 1)
				self["rotire"].moveToIndex(j)
				self._schimbat()
			elif ce.startswith("d"):
				intrare.durata = int(ce[1:])
				self._schimbat()
			elif ce == "eticheta":
				intrare.eticheta = True
				self._schimbat()
			elif ce == "fara_eticheta":
				intrare.eticheta = False
				self._schimbat()
			elif ce == "scoate":
				del self.lucru.lista[i]
				self._schimbat(_("Scos din lista de rotire."))
		self.session.openWithCallback(gata, ChoiceBox, title=textIntrare(intrare), list=lista, selection=sel)

	def keyGalben(self):
		if self.coloana != COL_ROTIRE:
			return
		i = self["rotire"].getSelectionIndex() or 0
		j = self.lucru.muta(i, -1)
		if j != i:
			self["rotire"].moveToIndex(j)
			self._schimbat()

	def keyCauta(self):
		def gata(text):
			if text is None:
				return
			self.cautat = text.strip()[:40]
			self["grupe"].moveToIndex(0)
			self._deseneazaGrupe()
			self._arataGrupa()
			if self.randuriAlegeri:
				self.coloana = COL_ALEGERI
				self["alegeri"].moveToIndex(0)
			self._focus()
		self.session.openWithCallback(gata, VirtualKeyBoard, title=_("Caută o alegere (de ex. temperatura, canal)"),
			text=self.cautat)

	# ------------------------------------------------------------ navigation

	def _listaFocus(self):
		return self[("grupe", "alegeri", "rotire")[self.coloana]]

	def _mutat(self):
		if self.coloana == COL_GRUPE:
			self.amanare.start(AMANARE_MS, True)
		elif self.coloana == COL_ALEGERI and self._faraCitire("alegeri", self.randuriAlegeri):
			self._deseneazaAlegeri()
		elif self.coloana == COL_ROTIRE and self._faraCitire("rotire", [(i.d, i.f) for i in self.lucru.lista]):
			self._deseneazaRotirea()
		self._actualizeazaDetaliul()

	def _faraCitire(self, nume, randuri):
		"""Visible rows still have the example drawing (unread): they are read when the cursor reaches them."""
		de_la, pana_la = self._fereastra(nume, len(randuri))
		for r in randuri[de_la:pana_la]:
			if r[0] in _FARA_DATA:
				continue
			st = self.desene.get(D.idAlegere(r[0], r[1]))
			if st is None or st[2] is None:
				return True
		return False

	def keySus(self):
		self._listaFocus().up()
		self._mutat()

	def keyJos(self):
		self._listaFocus().down()
		self._mutat()

	def keyPaginaSus(self):
		self._listaFocus().pageUp()
		self._mutat()

	def keyPaginaJos(self):
		self._listaFocus().pageDown()
		self._mutat()

	def hdsGestMouse(self, fel, x=None, y=None, **optiuni):
		"""MOU1512A: three columns, and OK and arrows operate on the focused one (self.column). Click or wheel on another
		column focuses it first (like LEFT/RIGHT, with the group's choices), then the common engine performs the gesture
		on it. Click on the top graphic (preview, a single-row list) no longer sends OK."""
		if fel not in ("clic", "dublu", "rotita"):
			return None
		from Components.HdsMouseEcran import punctInWidget
		if fel != "rotita" and punctInWidget(self["previzualizare"], x, y) is not None:
			return {"facut": "nimic", "ecran": type(self).__name__}
		for col, nume in ((COL_GRUPE, "grupe"), (COL_ALEGERI, "alegeri"), (COL_ROTIRE, "rotire")):
			if col != self.coloana and punctInWidget(self[nume], x, y) is not None:
				if self.coloana == COL_GRUPE:
					self.amanare.stop()
					self._arataGrupa()
				self.coloana = col
				self._focus()
				break
		return None

	def keyStanga(self):
		if self.coloana > COL_GRUPE:
			self.coloana -= 1
			self._focus()

	def keyDreapta(self):
		if self.coloana == COL_GRUPE:
			self.amanare.stop()
			self._arataGrupa()
		if self.coloana < COL_ROTIRE:
			self.coloana += 1
			self._focus()

	# ------------------------------------------------------------ save

	def schimbari(self):
		return self.lucru.cheie() != self.salvat

	def keySalveaza(self):
		try:
			reusit, mesaj = A.seteaza(**self.lucru.argumente())
		except Exception as eroare:
			import traceback
			_jurnal("salvarea afisajului: %s" % eroare)
			traceback.print_exc()
			self["nota"].setText(_("Setările afișajului nu au fost salvate (%s).") % eroare)
			return
		if not reusit:
			self["nota"].setText(mesaj)
			return
		if LUMINA_ASTEPTARE in self.lucru.setari:
			puneLuminaAsteptare(self.lucru.setari[LUMINA_ASTEPTARE])
		self.salvat = self.lucru.cheie()
		self.previzualizat = False
		if any(c.get("eroare") for c in getattr(A, "controaleLed", lambda: [])()):
			self["nota"].setText(mesaj)
			return
		self.close()

	def keyInapoi(self):
		if not self.schimbari():
			self._renunta()
			return

		def gata(r):
			if r is None or r[1] == "ramai":
				return
			if r[1] == "salveaza":
				self.keySalveaza()
			else:
				self._renunta()
		self.session.openWithCallback(gata, ChoiceBox, title=_("Ai schimbat afișajul. Salvezi?"), list=[
			(_("Da, salvează"), "salveaza"), (_("Nu, lasă cum era"), "renunta"), (_("Înapoi la alegeri"), "ramai")])

	def _renunta(self):
		# only this screen's preview stops (not the web page opened at the same time)
		if self.previzualizat:
			try:
				A.previzualizeaza(None)
			except Exception as e:
				_jurnal("previzualizarea: %r" % (e,))
		self.close()
