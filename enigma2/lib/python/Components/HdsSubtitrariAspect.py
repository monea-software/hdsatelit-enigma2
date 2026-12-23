# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSubtitrariAspect - how TEXT subtitles look (teletext, subtitles from
# files, and text read from DVB subtitle images): font, weight, size and color of letters, outline
# and its color, shadow (color, direction, distance, soft or hard), background behind lines (per
# line or a box, color, opacity), height from the bottom edge and line spacing; and some ready-made
# styles. Plus DVB subtitle scaling (see below).
#
# Teletext subtitles are letters, so they can be drawn nicely, with shadow; same for those made into letters via
# OCR: shadow, letter weight, size, font, background, outline, shadow direction, letter and outline color.
#
# The drawing is in C++ (lib/gui/esubtitle.cpp, eSubtitleWidget::setStyle): here are only the settings
# (config.subtitles.hds_*), converting them to numbers and putting them in eSubtitleWidget, at startup (from
# Screens/SubtitleDisplay.py, before the first subtitle) and at every change (notifications), therefore also from the "Subtitle
# appearance" screen while the user is choosing, and on cancel. When many things change at once (a ready-made style, initial
# values, cancel, web page), notifications are silent and the style is applied only once (otherwise the text on the screen
# would be redrawn dozens of times).
#
# Fonts: image font (skin: HdsBold for teletext, HdsRegular for files), narrow image font (HdsCond), Tiresias Infofont
# and PCfont (GPL-3.0-or-later with font exception; separate, unmodified files in /usr/share/fonts/tiresias, from the
# hdsatelit-fonturi-tiresias package, with license next to them; given to addFont here, after verificaFisierFont, because
# addFont stops enigma2 on a file that is not a font; without the package, Tiresias choices are missing and a saved
# Tiresias setting falls back to the image font) and fonts downloaded from Google (Components/HdsFonturiGoogle.py
# registers them at startup). Tiresias has only Latin-1 (no ă, ș, ț): the label says so, and C++ leaves the text
# that the chosen font cannot write entirely to the image font (eTextPara::missingGlyphs).
#
# Colors are kept as "#rrggbb" text: on the TV, one chooses from the palette, in the web interface any color; a color outside
# the palette appears on the TV as "Other color (#RRGGBB)".
#
# For the web interface (Plugins/Extensions/HdsWebControl/subtitrari_web.py, /subtitles page): stare() returns the values
# as text, seteaza() verifies and saves them, aplicaStil() applies a ready-made style; same source as the screen.
#
# "DVB subtitle scaling" (config.subtitles.hds_marire_dvb): how the DVB
# subtitle image (720x576) is scaled on the screen: without smoothing (scaled pixels), clear (the blend with the tight edge
# from lib/gdi/gpixmap.cpp, blit_scaled_sharp_8, 3e1e1db8: what the image does now), OCR (letters recognized and drawn with
# the style above), and GPU (Mali video card). OCR is linked: lib/gui/esubtitle.cpp (setOcrHandler) +
# Components/HdsOcrSubtitrari.py, which tracks the setting itself (legaNucleul); without the hds-ocr service or without models,
# it remains an image, scaled "clear". Tested on the receiver on channels, so without the "(untested)" label; by default it
# remains "clear". The same choice applies to movie images (VobSub, PGS), through the same path (setPage). ONLY what
# works is offered (the menu and web interface show only available
# variants): "clear" and OCR, and OCR only when /usr/bin/hds-ocr exists and at least one model (ocrDisponibil); without
# it, only one choice remains and the row is not shown at all (seAlegeMarireaDvb), neither on the
# TV nor in the web interface. "none" and "gpu" are modes of gPixmap (lib/gdi/gpixmap.cpp, setSubtitleScaleMode; GPU in
# lib/gdi/hdsgpu.cpp, with processor fallback), but nothing in Python sends them yet: until then they do not appear on the TV or in the web interface, and a saved "none"/"gpu" value is read as "clear".
# numarMarireDvb() returns the number for gPixmap (0 none, 1 clear, 2 OCR = image still clear, 3 GPU); the order in
# MARIRI_DVB does not change.

from __future__ import absolute_import

import os
import re
from contextlib import contextmanager


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: labels in the tables below are
	translated at usage with _t()."""
	return text


# percentage relative to the font in the skin (<subtitles> in skin.xml: 50 px at HDSatelit)
MARIMI = tuple(range(60, 201, 10))
# percentage of screen height, from the bottom edge to below the last line
INALTIMI = tuple(range(2, 26))
# the order provides the number sent to C++ (eSubtitleWidget::setStyle)
GROSIMI = ("automata", "normala", "ingrosata", "foarte_ingrosata")
CONTURURI = ("fara", "subtire", "normal", "gros", "foarte_gros")
DIRECTII = ("sus", "sus_dreapta", "dreapta", "jos_dreapta", "jos", "jos_stanga", "stanga", "sus_stanga")
UMBRE = ("tare", "moale", "foarte_moale")
FUNDALURI = ("niciunul", "rand", "cutie")
# percentage relative to the usual shadow distance, background opacity, line spacing
DISTANTE = (50, 100, 150, 200, 300)
OPACITATI = tuple(range(10, 101, 10))
SPATIERI = (80, 90, 100, 110, 125, 150)
# DVB subtitle scaling (pictures): order gives the number for C++ (numarMarireDvb, gPixmap::setSubtitleScaleMode);
# only MARIRI_DVB_OFERITE is offered (see above); MARIRI_DVB_NETESTATE (none now) no longer adds any label
MARIRI_DVB = ("fara", "clara", "ocr", "gpu")
MARIRI_DVB_OFERITE = ("clara", "ocr")
MARIRI_DVB_NETESTATE = ()
# OCR is offered only when the service and at least one model exist (menu and web show only what exists). Same paths as BINARY and TESSDATA in Components/HdsOcrSubtitrari.py.
OCR_BINAR = "/usr/bin/hds-ocr"
OCR_MODELE = "/usr/share/hds-ocr/tessdata"

# palette, no brand colors; on TV you choose from it, on web any color
PALETA = (
	("#ffffff", N_("Alb")), ("#ffff00", N_("Galben")), ("#fff3b0", N_("Crem")), ("#ffa500", N_("Portocaliu")),
	("#ff3030", N_("Roșu")), ("#ff80c0", N_("Roz")), ("#ff00ff", N_("Magenta")), ("#a060ff", N_("Mov")),
	("#3070ff", N_("Albastru")), ("#80c0ff", N_("Albastru deschis")), ("#00ffff", N_("Cyan")),
	("#00ff00", N_("Verde")), ("#a0ffa0", N_("Verde deschis")), ("#c8c8c8", N_("Gri deschis")),
	("#808080", N_("Gri")), ("#404040", N_("Gri închis")), ("#000000", N_("Negru")),
)
EMISIUNE = "emisiune"
CULOARE_TEXT = re.compile("^#[0-9a-fA-F]{6}$")

# Tiresias: files from the hdsatelit-fonturi-tiresias recipe (meta-local
# layer); addFont alias = filename without .ttf. A missing or broken file is skipped.
DOSAR_TIRESIAS = "/usr/share/fonts/tiresias"
TIRESIAS = (
	("tiresias_info", "Tiresias Infofont", "TiresiasInfofont", "TiresiasInfofontBold"),
	("tiresias_pc", "Tiresias PCfont", "TiresiasPCfont", "TiresiasPCfontBold"),
)

IMPLICITE = {
	"stil_font": "skin",
	"grosime": "automata",
	"marime": "100",
	"culoare": EMISIUNE,
	"contur": "normal",
	"culoare_contur": "#000000",
	"umbra": True,
	"culoare_umbra": "#000000",
	"directie_umbra": "jos_dreapta",
	"distanta_umbra": "100",
	"umbra_moale": "moale",
	"fundal": "niciunul",
	"culoare_fundal": "#000000",
	"opacitate_fundal": "60",
	"jos": "8",
	"spatiere": "100",
	"marire_dvb": "clara",
	"modele_auto": False,
	"web_text": False,
}

# order on screen and web page: first the 16 font style settings (sent to eSubtitleWidget.setStyle), then DVB
# subtitle scaling (does not work with setStyle: OCR tracks it itself, see above)
CHEI_STIL = ("stil_font", "grosime", "marime", "culoare", "contur", "culoare_contur", "umbra", "culoare_umbra",
	"directie_umbra", "distanta_umbra", "umbra_moale", "fundal", "culoare_fundal", "opacitate_fundal", "jos", "spatiere")
CHEI = CHEI_STIL + ("marire_dvb", "modele_auto", "web_text")
CULORI = ("culoare", "culoare_contur", "culoare_umbra", "culoare_fundal")
# Standard settings, common to screen and web page. Remaining values are preserved.
CHEI_SCURTE = ("stil_font", "marime", "culoare", "jos", "marire_dvb")

# Presets: all style settings except font and height from the bottom edge (those depend on the user and their
# TV, not the style); DVB scaling is not part of the style. No brand names.
def _stil(**schimbari):
	v = dict((k, IMPLICITE[k]) for k in CHEI_STIL if k not in ("stil_font", "jos"))
	v.update(schimbari)
	return v


STILURI = (
	("clasic", N_("Clasic (ca la început)"), _stil()),
	("galben", N_("Galben, cu contur"), _stil(culoare="#ffff00")),
	("contur_gros", N_("Alb, contur gros, fără umbră"), _stil(culoare="#ffffff", contur="gros", umbra=False)),
	("cutie", N_("Alb pe o cutie neagră"), _stil(culoare="#ffffff", contur="fara", umbra=False, fundal="cutie",
		opacitate_fundal="80")),
	("banda", N_("Alb pe o bandă, pe fiecare rând"), _stil(culoare="#ffffff", contur="fara", umbra=False,
		fundal="rand", opacitate_fundal="60")),
	("umbra_tare", N_("Umbră tare, fără contur"), _stil(culoare="#ffffff", contur="fara", umbra_moale="tare",
		distanta_umbra="150")),
	("citire_usoara", N_("Mare și groasă, pentru citire ușoară"), _stil(marime="130", grosime="ingrosata",
		culoare="#ffff00", contur="gros")),
	("discret", N_("Discret, mai mic"), _stil(marime="90", culoare="#c8c8c8", contur="subtire")),
)
PERSONALIZAT = "personalizat"


def _t(text):
	try:
		return _(text)
	except NameError:	# no translations installed (PC tests)
		return text


# ---------------------------------------------------------------- selection texts

def textPaleta():
	return [(v, _t(t)) for v, t in PALETA]


def textCuloareAltfel(valoare):
	return _t("Altă culoare (%s)") % valoare.upper()


def textGrosimi():
	return [("automata", _t("Ca în imagine (teletextul îngroșat)")), ("normala", _t("Normală")),
		("ingrosata", _t("Îngroșată")), ("foarte_ingrosata", _t("Foarte îngroșată"))]


def textContururi():
	return [("fara", _t("Fără")), ("subtire", _t("Subțire")), ("normal", _t("Normal")), ("gros", _t("Gros")),
		("foarte_gros", _t("Foarte gros"))]


def textDirectii():
	return [("sus", _t("Sus")), ("sus_dreapta", _t("Sus, la dreapta")), ("dreapta", _t("La dreapta")),
		("jos_dreapta", _t("Jos, la dreapta")), ("jos", _t("Jos")), ("jos_stanga", _t("Jos, la stânga")),
		("stanga", _t("La stânga")), ("sus_stanga", _t("Sus, la stânga"))]


def textUmbre():
	return [("tare", _t("Tare (margine netă)")), ("moale", _t("Moale")), ("foarte_moale", _t("Foarte moale"))]


def textFundaluri():
	return [("niciunul", _t("Niciunul")), ("rand", _t("Pe fiecare rând")),
		("cutie", _t("O cutie pentru toate rândurile"))]


def textDistante():
	return [(str(v), "%d%%" % v) for v in DISTANTE]


def textProcente(valori):
	return [(str(v), "%d%%" % v) for v in valori]


def textStiluri():
	return [(PERSONALIZAT, _t("Personalizat"))] + [(cheie, _t(text)) for cheie, text, valori in STILURI]


def ocrDisponibil():
	"""True only if the hds-ocr service can be started (executable) and has at least one model (.traineddata).
	Otherwise, the OCR choice is not shown on TV or web, and a saved "ocr" value reads as "clear"."""
	if not os.access(OCR_BINAR, os.X_OK):
		return False
	try:
		return any(nume.endswith(".traineddata") for nume in os.listdir(OCR_MODELE))
	except OSError:
		return False


def maririDvbOferite():
	"""MARIRI_DVB_OFERITE without what is currently missing on the receiver (OCR without service or without models)."""
	return tuple(c for c in MARIRI_DVB_OFERITE if c != "ocr" or ocrDisponibil())


def textMaririDvb():
	"""Offered selections (maririDvbOferite(), in order from MARIRI_DVB), without status signs (MARIRI_DVB_NETESTATE
	remains only for tests; Components/HdsStareMeniu.py: status is not shown). The "without"
	and "gpu" texts remain here (and in translations) for later, although they are not currently offered."""
	texte = {"fara": _t("Fără netezire"), "clara": _t("Clară (margini netede)"),
		"ocr": _t("Recunoașterea textului (OCR)"), "gpu": _t("Cu placa video (GPU)")}
	oferite = maririDvbOferite()
	return [(cheie, texte[cheie]) for cheie in MARIRI_DVB if cheie in oferite]


def dupaOcrInstalat(s=None):
	"""hds-ocr just installed from feed (Components/HdsOcrSubtitrari.dupaInstalare): OCR selection appears in "DVB
	subtitle scaling", without reboot, and a saved "ocr" value (settings copy put on an image without OCR) returns."""
	s = s if s is not None else initConfig()
	el = s.hds_marire_dvb
	el.setChoices(textMaririDvb(), default=IMPLICITE["marire_dvb"])
	if el.saved_value == "ocr" and "ocr" in maririDvbOferite():
		el.load()
	return el.value


def seAlegeMarireaDvb(s=None):
	"""The "DVB subtitle scaling" row is shown (on TV and web) only when there is a choice: without OCR, only one
	choice remains, "clear", so the row and its note are not shown."""
	return len(element("marire_dvb", s).choices.choices) > 1


def textNotaMarireDvb():
	"""What the "DVB subtitle scaling" choice currently does (screen shows it under the list, web page under the row); also applies
	to movie subtitles (VobSub, PGS), so the note names them."""
	return _t("Subtitrările DVB și cele DVD sau Blu-ray din filme sunt imagini. Recunoașterea textului citește literele "
		"și le desenează cu aspectul de mai sus; când textul nu e sigur, rămâne imaginea, mărită clar.")


def textProba():
	"""Preview sample phrase: two lines, like a standard subtitle."""
	return u"%s\n%s" % (_t("Așa vor arăta subtitrările text."), _t("Literele se citesc și pe o imagine deschisă."))


# ---------------------------------------------------------------- fonts

_tiresias = {}	# alias -> file verification (only those given to addFont)
_tiresias_cautat = [False]


def _verifica(cale):
	"""verificaFisierFont from HdsFonturiGoogle (signature, tables, names, diacritics); None if not possible."""
	try:
		from Components.HdsFonturiGoogle import verificaFisierFont
	except Exception as e:
		print("[HdsSubtitrariAspect] verificarea fonturilor nu se poate incarca: %s" % e)
		return None
	return verificaFisierFont(cale)


def inregistreazaTiresias(dosar=None):
	"""Provides Tiresias fonts to addFont, once, only after verification (addFont stops enigma2 on a non-font file).
	A missing or broken file is skipped: the choice does not appear. Does not throw."""
	if _tiresias_cautat[0]:
		return dict(_tiresias)
	_tiresias_cautat[0] = True
	dosar = dosar or DOSAR_TIRESIAS
	try:
		from enigma import addFont
	except Exception as e:
		print("[HdsSubtitrariAspect] addFont nu se poate incarca: %s" % e)
		return {}
	for cheie, nume, obisnuit, gros in TIRESIAS:
		for alias in (obisnuit, gros):
			cale = os.path.join(dosar, alias + ".ttf")
			if not os.path.isfile(cale):
				continue
			verificare = _verifica(cale)
			if not verificare or not verificare.get("bun"):
				print("[HdsSubtitrariAspect] sarit %s: %s" % (cale, verificare and verificare.get("motiv")))
				continue
			try:
				addFont(cale, alias, 100, 0)
			except Exception as e:
				print("[HdsSubtitrariAspect] addFont a esuat pentru %s: %s" % (cale, e))
				continue
			_tiresias[alias] = verificare
	return dict(_tiresias)


def _aliasuriGoogle():
	try:
		from Components import HdsFonturiGoogle
		return list(HdsFonturiGoogle.aliasuriInregistrate())
	except Exception:
		return []


def _faraDiacritice(verificare):
	try:
		from Components.HdsFonturiGoogle import areDiacriticeRomanesti
		return not areDiacriticeRomanesti(verificare)
	except Exception:
		return False


def fonturi(cu_diacritice=False):
	"""Currently selectable fonts: [(key, text, alias, alias_gros)], in screen order. "skin" = skin fonts (empty
	alias). cu_diacritice: for downloaded fonts, the file is read so the label indicates if it has ă, ș,
	ț (for Tiresias it is known from the registration check)."""
	inregistreazaTiresias()
	lista = [("skin", _t("Fontul imaginii"), "", ""), ("ingust", _t("Fontul imaginii, îngust"), "HdsCond", "")]
	for cheie, nume, obisnuit, gros in TIRESIAS:
		if obisnuit not in _tiresias:
			continue
		text = nume
		if _faraDiacritice(_tiresias[obisnuit]):
			text = _t("%s (fără ă, ș, ț)") % nume
		lista.append((cheie, text, obisnuit, gros if gros in _tiresias else ""))
	google = _aliasuriGoogle()
	detalii = {}
	if google and cu_diacritice:
		try:
			from Components import HdsFonturiGoogle
			for f in HdsFonturiGoogle.fonturiDescarcate():
				detalii[f["alias"]] = f
		except Exception:
			detalii = {}
	for alias in google:
		text = detalii.get(alias, {}).get("familie") or alias
		if alias in detalii and _faraDiacritice(detalii[alias]):
			text = _t("%s (fără ă, ș, ț)") % text
		lista.append(("google:" + alias, _t("%s (descărcat)") % text, alias, ""))
	return lista


# ---------------------------------------------------------------- settings

_tacere = [0]


@contextmanager
def oSinguraAplicare(pune=True):
	"""While the block lasts, changes do not apply the style to the row; at the end, it is applied once (apply=False: not at all, when
	only DVB scaling changed, which is not part of the style)."""
	_tacere[0] += 1
	try:
		yield
	finally:
		_tacere[0] -= 1
		if not _tacere[0] and pune:
			aplica()


def _alegeriCuloare(cu_emisiune, curenta):
	alegeri = ([(EMISIUNE, _t("Culorile emisiunii"))] if cu_emisiune else []) + textPaleta()
	if curenta and CULOARE_TEXT.match(curenta) and curenta.lower() not in [v for v, t in alegeri]:
		alegeri.append((curenta.lower(), textCuloareAltfel(curenta)))
	return alegeri


# old values (6 settings): color by name, "semitransparent" background (then 160 out
# of 255, about 63%; now "per line" with default 60% opacity, i.e., 153 out of 255)
_CULORI_VECHI = {"alb": "#ffffff", "galben": "#ffff00", "cyan": "#00ffff", "verde": "#00ff00"}
_FUNDAL_VECHI = {"semitransparent": "rand"}


def initConfig():
	"""config.subtitles.hds_*; can be called multiple times (returns existing if called a second time)."""
	from Components.config import config, ConfigSubsection, ConfigSelection, ConfigYesNo
	if "subtitles" not in config.content.items:
		config.subtitles = ConfigSubsection()
	s = config.subtitles
	if "hds_web_text" not in s.content.items:
		s.hds_web_text = ConfigYesNo(default=False)
	if "hds_marime" in s.content.items:
		return s
	salvate = s.content.stored_values
	migrate = {}
	for cheie, vechi in (("hds_culoare", _CULORI_VECHI), ("hds_fundal", _FUNDAL_VECHI)):
		v = salvate.get(cheie)
		if v in vechi:
			migrate[cheie] = vechi[v]
	s.hds_stil_font = ConfigSelection(choices=[(c, t) for c, t, o, g in fonturi()],
		default=IMPLICITE["stil_font"])
	s.hds_grosime = ConfigSelection(choices=textGrosimi(), default=IMPLICITE["grosime"])
	s.hds_marime = ConfigSelection(choices=textProcente(MARIMI), default=IMPLICITE["marime"])
	s.hds_culoare = ConfigSelection(choices=_alegeriCuloare(True, salvate.get("hds_culoare")),
		default=IMPLICITE["culoare"])
	s.hds_contur = ConfigSelection(choices=textContururi(), default=IMPLICITE["contur"])
	s.hds_culoare_contur = ConfigSelection(choices=_alegeriCuloare(False, salvate.get("hds_culoare_contur")),
		default=IMPLICITE["culoare_contur"])
	s.hds_umbra = ConfigYesNo(default=IMPLICITE["umbra"])
	s.hds_culoare_umbra = ConfigSelection(choices=_alegeriCuloare(False, salvate.get("hds_culoare_umbra")),
		default=IMPLICITE["culoare_umbra"])
	s.hds_directie_umbra = ConfigSelection(choices=textDirectii(), default=IMPLICITE["directie_umbra"])
	s.hds_distanta_umbra = ConfigSelection(choices=textDistante(), default=IMPLICITE["distanta_umbra"])
	s.hds_umbra_moale = ConfigSelection(choices=textUmbre(), default=IMPLICITE["umbra_moale"])
	s.hds_fundal = ConfigSelection(choices=textFundaluri(), default=IMPLICITE["fundal"])
	s.hds_culoare_fundal = ConfigSelection(choices=_alegeriCuloare(False, salvate.get("hds_culoare_fundal")),
		default=IMPLICITE["culoare_fundal"])
	s.hds_opacitate_fundal = ConfigSelection(choices=textProcente(OPACITATI), default=IMPLICITE["opacitate_fundal"])
	s.hds_jos = ConfigSelection(choices=textProcente(INALTIMI), default=IMPLICITE["jos"])
	s.hds_spatiere = ConfigSelection(choices=textProcente(SPATIERI), default=IMPLICITE["spatiere"])
	s.hds_modele_auto = ConfigYesNo(default=IMPLICITE["modele_auto"])
	s.hds_marire_dvb = ConfigSelection(choices=textMaririDvb(), default=IMPLICITE["marire_dvb"])
	# old values, also set as saved: Cancel reverts to new ones, not to default
	for cheie, valoare in migrate.items():
		element = getattr(s, cheie)
		element.value = valoare
		element.saved_value = valoare
	# only letter style reaches setStyle; DVB scaling follows it Components/HdsOcrSubtitrari.py (legaNucleul)
	for element in elemente(s, CHEI_STIL):
		element.addNotifier(_laSchimbare, initial_call=False)
	return s


def elemente(s=None, chei=CHEI):
	"""Settings, in KEY order (all 17: style 16 ones and DVB scaling) or in `chei` order."""
	s = s if s is not None else initConfig()
	return [getattr(s, "hds_" + cheie) for cheie in chei]


def element(cheie, s=None):
	s = s if s is not None else initConfig()
	return getattr(s, "hds_" + cheie)


def numarReglajeAscunse(s=None):
	"""How many settings outside the short view differ from default values, including those currently without effect."""
	s = s if s is not None else initConfig()
	vizibile = CHEI_SCURTE if seAlegeMarireaDvb(s) else tuple(c for c in CHEI_SCURTE if c != "marire_dvb")
	return sum(1 for cheie in CHEI if cheie not in vizibile and element(cheie, s).value != IMPLICITE[cheie])


def textReglajeAscunse(s=None):
	return _t("Reglaje ascunse diferite de valorile implicite: %d") % numarReglajeAscunse(s)


def reimprospateazaFonturi():
	"""Font choices again (a font downloaded in the meantime, label with ă, ș, ț); value remains if it still
	exists."""
	s = initConfig()
	e = s.hds_stil_font
	alegeri = [(c, t) for c, t, o, g in fonturi(cu_diacritice=True)]
	valoare = e.value
	# style is applied again only if the chosen font has disappeared (web page calls this on every read)
	_tacere[0] += 1
	try:
		e.setChoices(alegeri, default=IMPLICITE["stil_font"])
		if valoare in [c for c, t in alegeri] and e.value != valoare:
			e.value = valoare
	finally:
		_tacere[0] -= 1
	if e.value != valoare and not _tacere[0]:
		aplica()
	return alegeri


def _numar(valoare, permise, implicit):
	try:
		n = int(valoare)
	except (TypeError, ValueError):
		return int(implicit)
	return n if n in permise else int(implicit)


def _index(valoare, lista, implicit):
	return lista.index(valoare) if valoare in lista else lista.index(implicit)


def _culoare(valoare, implicit):
	if valoare and CULOARE_TEXT.match(valoare):
		return int(valoare[1:], 16)
	return int(implicit[1:], 16)


def valoriStil():
	"""Arguments for eSubtitleWidget.setStyle, all within limits there: (font, font_gros, weight, size, color,
	outline, culoare_contur, shadow, culoare_umbra, direction, distance, soft, background, culoare_fundal,
	opacity, bottom, spacing); colors as 0xRRGGBB, letter color -1 = broadcast color."""
	s = initConfig()
	font, gros = "", ""
	for cheie, text, obisnuit, varianta in fonturi():
		if cheie == s.hds_stil_font.value:
			font, gros = obisnuit, varianta
	culoare = -1 if s.hds_culoare.value == EMISIUNE else _culoare(s.hds_culoare.value, "#ffffff")
	return (
		font, gros,
		_index(s.hds_grosime.value, GROSIMI, IMPLICITE["grosime"]),
		_numar(s.hds_marime.value, MARIMI, IMPLICITE["marime"]),
		culoare,
		_index(s.hds_contur.value, CONTURURI, IMPLICITE["contur"]),
		_culoare(s.hds_culoare_contur.value, IMPLICITE["culoare_contur"]),
		1 if s.hds_umbra.value else 0,
		_culoare(s.hds_culoare_umbra.value, IMPLICITE["culoare_umbra"]),
		_index(s.hds_directie_umbra.value, DIRECTII, IMPLICITE["directie_umbra"]),
		_numar(s.hds_distanta_umbra.value, DISTANTE, IMPLICITE["distanta_umbra"]),
		_index(s.hds_umbra_moale.value, UMBRE, IMPLICITE["umbra_moale"]),
		_index(s.hds_fundal.value, FUNDALURI, IMPLICITE["fundal"]),
		_culoare(s.hds_culoare_fundal.value, IMPLICITE["culoare_fundal"]),
		_numar(s.hds_opacitate_fundal.value, OPACITATI, IMPLICITE["opacitate_fundal"]),
		_numar(s.hds_jos.value, INALTIMI, IMPLICITE["jos"]),
		_numar(s.hds_spatiere.value, SPATIERI, IMPLICITE["spatiere"]),
	)


def numarMarireDvb():
	"""DVB subtitle scaling as a number, in MARIRI_DVB order (0 no smoothing, 1 clear, 2 OCR, 3 GPU), for
	enigma.setSubtitleScaleMode (gpixmap.h). Currently not called by anyone (see above)."""
	return _index(initConfig().hds_marire_dvb.value, MARIRI_DVB, IMPLICITE["marire_dvb"])


def aplica(*argumente):
	"""Applies settings to eSubtitleWidget (and screen text is redrawn). Returns True if applied.
	Does not throw: at startup, an error here must not stop subtitles."""
	try:
		valori = valoriStil()
	except Exception as e:
		print("[HdsSubtitrariAspect] setarile nu se pot citi: %s" % e)
		return False
	try:
		from enigma import eSubtitleWidget
		pune = getattr(eSubtitleWidget, "setStyle", None)
	except Exception as e:
		print("[HdsSubtitrariAspect] eSubtitleWidget nu se poate incarca: %s" % e)
		return False
	if pune is None:
		print("[HdsSubtitrariAspect] enigma2 fara eSubtitleWidget.setStyle: aspectul ramane cel din skin")
		return False
	try:
		pune(*valori)
	except Exception as e:
		print("[HdsSubtitrariAspect] setStyle%s: %s" % (valori, e))
		return False
	return True


def _laSchimbare(element):
	if not _tacere[0]:
		aplica()


def pornire():
	"""At startup (Screens/SubtitleDisplay.py): Tiresias fonts registered, settings read and applied."""
	initConfig()
	return aplica()


# ---------------------------------------------------------------- ready-made styles

def stilCurent():
	"""Key of the preset style that matches current settings, otherwise CUSTOM."""
	v = stare()
	for cheie, text, valori in STILURI:
		if all(v[k] == valori[k] for k in valori):
			return cheie
	return PERSONALIZAT


def aplicaStil(cheie, salveaza=False):
	"""Applies a preset style (without font and height); True if style exists."""
	for c, text, valori in STILURI:
		if c == cheie:
			s = initConfig()
			with oSinguraAplicare():
				for k, v in valori.items():
					element(k, s).value = v
			if salveaza:
				_salveaza(s)
			return True
	return False


# ---------------------------------------------------------------- for web interface

def stare():
	"""Values as text: {"stil_font": "skin", "marime": "100", ..., "umbra": True}."""
	s = initConfig()
	rez = {}
	for cheie in CHEI:
		valoare = element(cheie, s).value
		rez[cheie] = bool(valoare) if cheie in ("umbra", "modele_auto", "web_text") else valoare
	return rez


def alegeri():
	"""Choices for each setting, [value, text], as on screen (colors: palette and current color if different)."""
	s = initConfig()
	rez = {}
	for cheie in CHEI:
		if cheie in ("umbra", "modele_auto", "web_text"):
			rez[cheie] = [["1", _t("Da")], ["0", _t("Nu")]]
			continue
		e = element(cheie, s)
		rez[cheie] = [[v, t] for v, t in e.choices.choices]
	return rez


def _valoareBuna(cheie, valoare):
	if cheie in ("umbra", "modele_auto", "web_text"):
		return isinstance(valoare, bool)
	if not isinstance(valoare, str):
		valoare = str(valoare)
	if cheie == "culoare":
		return valoare == EMISIUNE or bool(CULOARE_TEXT.match(valoare))
	if cheie in CULORI:
		return bool(CULOARE_TEXT.match(valoare))
	if cheie == "stil_font":
		return valoare in [c for c, t, o, g in fonturi()]
	if cheie == "marire_dvb":
		# what the setting currently shows (as on TV): OCR only when service and models were present at startup
		return valoare in [str(v) for v, t in element(cheie).choices.choices]
	permise = {"grosime": GROSIMI, "contur": CONTURURI, "directie_umbra": DIRECTII, "umbra_moale": UMBRE,
		"fundal": FUNDALURI, "marime": MARIMI, "jos": INALTIMI, "distanta_umbra": DISTANTE,
		"opacitate_fundal": OPACITATI, "spatiere": SPATIERI}[cheie]
	return valoare in [str(p) for p in permise]


def _puneCuloare(e, valoare, cu_emisiune):
	valoare = valoare.lower() if valoare != EMISIUNE else valoare
	if valoare not in list(e.choices):
		e.setChoices(_alegeriCuloare(cu_emisiune, valoare), default=e.default)
	e.value = valoare


def _salveaza(s):
	for e in elemente(s):
		e.save()
	from Components.config import configfile
	configfile.save()


def seteaza(valori, salveaza=True):
	"""Applies given values (dictionary with some KEYS) and saves them. Returns list of rejected
	keys; if any rejected, nothing changes. Style is applied once, at the end."""
	s = initConfig()
	respinse = [cheie for cheie in valori if cheie not in CHEI or not _valoareBuna(cheie, valori[cheie])]
	if respinse:
		return respinse
	with oSinguraAplicare(pune=any(cheie in CHEI_STIL for cheie in valori)):
		for cheie in CHEI:
			if cheie not in valori:
				continue
			valoare = valori[cheie]
			e = element(cheie, s)
			if cheie in CULORI:
				_puneCuloare(e, str(valoare), cheie == "culoare")
			elif cheie in ("umbra", "modele_auto", "web_text"):
				e.value = valoare
			else:
				e.value = str(valoare)
	if salveaza:
		_salveaza(s)
	return []


def implicite():
	"""All settings back to initial values (no save: screen saves on Green)."""
	s = initConfig()
	with oSinguraAplicare():
		for cheie in CHEI:
			element(cheie, s).value = IMPLICITE[cheie]


def _myTranslatorElement():
	try:
		from Components.config import config
		return config.plugins.MyTranslator.text_size
	except (AttributeError, KeyError):
		return None


def myTranslatorStare():
	"""Only plugin-loaded configuration; does not import or modify the binary plugin."""
	e = _myTranslatorElement()
	valoare = str(e.value) if e is not None else ""
	try:
		marime = int(valoare.removeprefix("v"))
	except ValueError:
		marime = 0
	alegeri = list(getattr(e, "choices", [])) if e is not None else []
	return {"propune": marime > 50 and "v46" in alegeri, "valoare": valoare,
		"mesaj": _("Textul lung din MyTranslator se poate tăia la această mărime. Alegi mărimea 46?")}


def myTranslatorAplica(asteptata):
	"""Same explicit change from TV/web; an intervening choice wins."""
	s = myTranslatorStare()
	if not s["propune"] or s["valoare"] != asteptata:
		return False
	e = _myTranslatorElement()
	if e is None:
		return False
	e.value = "v46"
	e.save()
	from Components.config import configfile
	configfile.save()
	return True


def myTranslatorPropune(ecran):
	"""A proposal on first opening, with explicit response and no change on cancel."""
	s = myTranslatorStare()
	if not s["propune"]:
		return
	from Components.config import config, ConfigYesNo, configfile
	if not hasattr(config.misc, "hds_mytranslator_propusa"):
		config.misc.hds_mytranslator_propusa = ConfigYesNo(default=False)
	semn = config.misc.hds_mytranslator_propusa
	if semn.value:
		return
	from Screens.MessageBox import MessageBox
	import weakref
	ref = weakref.ref(ecran)

	def raspuns(da):
		viu = ref()
		if viu is None or getattr(viu, "closing", True):
			return
		if da:
			myTranslatorAplica(s["valoare"])
		semn.value = True
		semn.save()
		configfile.save()
	ecran.session.openWithCallback(raspuns, MessageBox, s["mesaj"], type=MessageBox.TYPE_YESNO, default=False)
