# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Modified by moneasoftware.com and hdsatelit.com, 2026
#
# HdsMeniuColoane (MCL1312A, Abu Omar's request on Messenger, 13.12.2026): side-by-side column menu, the third value of the
# "Menu layout" setting (config.skin.layout_meniu = "columns"). Each level remains a Menu screen (Screens/Menu.py), with OK, EXIT,
# digits, "Search in menu", moving and settings as before; here there are only things without enigma2, so they can be tested
# on PC: which columns are visible at each depth, where each one sits (mirrored in Arabic), the screen written in code (1920x1080
# grid, scaled by skin.py to the actual screen, with our colors and fonts and under foreign themes, without changing
# their files), the List -> Tiles -> Columns order of the yellow button.

ASPECTE = ("lista", "dale", "coloane")

# languages written from right to left: there columns go from right to left, and left / right are inverted
LIMBI_RTL = frozenset(("ar", "he", "iw", "fa", "ur", "yi", "ps", "ckb", "dv", "sd", "ug"))

# below this screen width (720x576, SD screens) three columns do not fit: menu remains a list
LATIME_MINIMA = 1280
INALTIME_MINIMA = 720

# how many columns are visible at once
COLOANE = 3

# screen grid (1920x1080, like MenuDale): panel, columns, rows
BAZA = (1920, 1080)
PANOU = (72, 40, 1776, 1000)
MARGINE = 32
SPATIU = 16
LATIME_COLOANA = (PANOU[2] - 2 * MARGINE - (COLOANE - 1) * SPATIU) // COLOANE
Y_TITLU_COLOANA = 100
H_TITLU_COLOANA = 48
Y_LISTA = 160
INALTIME_RAND = 60
RANDURI = 12
H_LISTA = INALTIME_RAND * RANDURI
# width left for the scrollbar in each column
LOC_BARA = 28

SAGEATA_LTR = u"›"   # ›
SAGEATA_RTL = u"‹"   # ‹


def esteRtl(limba):
	"""True for a language written from right to left ("ar", "ar_AE", "fa-IR")."""
	cod = str(limba or "").replace("-", "_").split("_")[0].lower()
	return cod in LIMBI_RTL


def esteAraba(limba):
	"""True only for Arabic ("ar", "ar_AE"): there the header shows day and date in Arabic and hijri date; other RTL languages
	(Hebrew, Persian...) have the usual date, mirrored."""
	return str(limba or "").replace("-", "_").split("_")[0].lower() == "ar"


def limbaActuala():
	try:
		from Components.Language import language
		return language.getLanguage() or ""
	except Exception:
		return ""


def incap(latime, inaltime=None):
	"""Do three columns fit on a screen of width x height? Without measurement (None, 0) it is assumed yes."""
	try:
		if latime and int(latime) < LATIME_MINIMA:
			return False
		if inaltime and int(inaltime) < INALTIME_MINIMA:
			return False
	except (TypeError, ValueError):
		return True
	return True


def urmatorul(aspect, dale=True, coloane=True):
	"""Layout after `aspect` at yellow button: list -> tiles -> columns -> list, skipping what is not possible."""
	posibile = [a for a in ASPECTE if a == "lista" or (a == "dale" and dale) or (a == "coloane" and coloane)]
	if aspect not in posibile:
		return "lista" if aspect != "lista" else (posibile[1] if len(posibile) > 1 else "lista")
	return posibile[(posibile.index(aspect) + 1) % len(posibile)]


def asezare(stramosi, arePrevizualizare):
	"""Which columns are visible, in order of levels (from main menu towards deep): ("p", k) = ancestor k (index in
	`stramosi`, oldest first), ("c", None) = current menu, ("u", None) = preview of the chosen submenu. The
	current menu is always visible; before it at most two parents (the closest ones); in the space left free after
	it, the preview, when the chosen entry opens a submenu."""
	n = int(stramosi)
	vazuti = list(range(max(0, n - (COLOANE - 1)), n))
	rez = [("p", k) for k in vazuti] + [("c", None)]
	if arePrevizualizare and len(rez) < COLOANE:
		rez.append(("u", None))
	return rez


def xColoana(loc, rtl):
	"""x of the column from `loc` (0 = first in reading direction) in the panel; in Arabic the first column is on the right."""
	if rtl:
		loc = COLOANE - 1 - loc
	return MARGINE + loc * (LATIME_COLOANA + SPATIU)


def sageata(rtl):
	return SAGEATA_RTL if rtl else SAGEATA_LTR


def _sablon(rtl, index_text, index_sageata, font):
	"""TemplatedMultiContent template of a column: name and, at the edge towards the next column, the
	submenu arrow."""
	# on the right there is room left for the scrollbar (a longer list of ROWS); the engine always puts it on the right, even in Arabic
	w, h = LATIME_COLOANA - LOC_BARA, INALTIME_RAND
	ls = 36
	if rtl:
		text = "MultiContentEntryText(pos=(%d, 0), size=(%d, %d), font=0, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER, text=%d)" % (
			ls + 4, w - ls - 20, h, index_text)
		sag = "MultiContentEntryText(pos=(4, 0), size=(%d, %d), font=0, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text=%d)" % (
			ls, h, index_sageata)
	else:
		text = "MultiContentEntryText(pos=(20, 0), size=(%d, %d), font=0, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=%d)" % (
			w - ls - 24, h, index_text)
		sag = "MultiContentEntryText(pos=(%d, 0), size=(%d, %d), font=0, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text=%d)" % (
			w - ls - 4, ls, h, index_sageata)
	return '{"template": [%s, %s], "fonts": [gFont("%s", 30)], "itemHeight": %d}' % (text, sag, font, h)


# indices of the current menu row tuple (Screens/Menu.py: title at 0, key at 7, arrow at 8)
INDEX_SAGEATA_MENIU = 8


def ecran(asezarea, rtl, araba=False):
	"""Screen MenuColoane written in code (XML), for the given layout (list from layout()). Sources: menu (current
	menu), coloana_p0 / coloana_p1 (visible parents, oldest first), coloana_urm (preview) and their titles titlu_*;
	above the header (route = menu path, time, date); below the description and keys, like tiles."""
	x0, y0, w0, h0 = PANOU
	parti = ['<screen name="MenuColoane" position="%d,%d" size="%d,%d" resolution="%d,%d" backgroundColor="hdsPanelDialog" '
		'flags="wfNoBorder">' % (x0, y0, w0, h0, BAZA[0], BAZA[1])]
	halign = "right" if rtl else "left"
	parti.extend(_antet(rtl, w0, araba and rtl))
	coloane = []
	nr_parinte = 0
	for loc, (fel, _k) in enumerate(asezarea):
		if fel == "p":
			coloane.append((loc, fel, "coloana_p%d" % nr_parinte, "titlu_p%d" % nr_parinte))
			nr_parinte += 1
		elif fel == "u":
			coloane.append((loc, fel, "coloana_urm", "titlu_urm"))
		else:
			coloane.append((loc, fel, "menu", "titlu_curent"))
	# current list (menu) is written FIRST: list keys (up / down, page) go to the first Listbox made, and with it behind
	# they moved the parent column (seen with real keys on emulator)
	coloane.sort(key=lambda c: c[1] != "c")
	for loc, fel, sursa, titlu in coloane:
		x = xColoana(loc, rtl)
		curent = fel == "c"
		parti.append('<widget source="%s" render="Label" position="%d,%d" size="%d,%d" font="HdsBold;28" foregroundColor="%s" '
			'backgroundColor="hdsPanelDialog" transparent="1" halign="%s" valign="center" noWrap="1" zPosition="2" />' % (
				titlu, x + 8, Y_TITLU_COLOANA, LATIME_COLOANA - 16, H_TITLU_COLOANA, "hdsText" if curent else "hdsLabel", halign))
		parti.append('<eLabel position="%d,%d" size="%d,%d" backgroundColor="%s" zPosition="1" />' % (
			x, Y_TITLU_COLOANA + H_TITLU_COLOANA + 4, LATIME_COLOANA, 3 if curent else 1, "hdsBrand" if curent else "hdsDivider"))
		if curent:
			sablon = _sablon(rtl, 0, INDEX_SAGEATA_MENIU, "HdsRegular")
			culori = ('foregroundColor="hdsText" backgroundColor="hdsPanelDialog" backgroundColorSelected="hdsBrand" '
				'foregroundColorSelected="white"')
		elif fel == "u":
			sablon = _sablon(rtl, 0, 1, "HdsRegular")
			# preview has no chosen row: chosen color is background
			culori = ('foregroundColor="hdsText2" backgroundColor="hdsPanelDialog" backgroundColorSelected="hdsPanelDialog" '
				'foregroundColorSelected="hdsText2"')
		else:
			sablon = _sablon(rtl, 0, 1, "HdsRegular")
			# chosen row of a parent (path to here) is marked, but dimmer than that of the current column
			culori = ('foregroundColor="hdsText2" backgroundColor="hdsPanelDialog" backgroundColorSelected="hdsTrack" '
				'foregroundColorSelected="hdsText"')
		parti.append('<widget source="%s" render="Listbox" position="%d,%d" size="%d,%d" itemHeight="%d" %s transparent="1" '
			'scrollbarMode="showOnDemand" enableWrapAround="1" zPosition="2"><convert type="TemplatedMultiContent">%s</convert>'
			'</widget>' % (sursa, x, Y_LISTA, LATIME_COLOANA, H_LISTA, INALTIME_RAND, culori, sablon))
	parti.append('<eLabel position="%d,888" size="%d,1" backgroundColor="hdsDivider" zPosition="1" />' % (MARGINE, w0 - 2 * MARGINE))
	parti.append('<widget source="description" render="Label" position="%d,894" size="%d,36" font="HdsRegular;26" '
		'foregroundColor="hdsText2" backgroundColor="hdsPanelDialog" transparent="1" halign="%s" valign="center" noWrap="1" '
		'zPosition="2" />' % (MARGINE, w0 - 2 * MARGINE, halign))
	parti.extend(_jos(rtl, w0))
	parti.append("</screen>")
	return "".join(parti)


# header (UPC1312A, after أبو عمر / Abu Omar's "bands"): top band with color line, menu path ("Main Menu / Settings / ..."),
# time and date in corner; in Arabic also day, date and hijri date (Components/Converter/HdsDataArabic.py, written by him),
# all mirrored. Colors are theme's (hdsTrack, hdsBrand, hdsBrandLight), so it works under foreign themes too.
H_ANTET = 88
L_ORA = 140
L_DATA = 440
SEPARATOR_CALE = u" / "


# how many levels the path shows: deeper, the beginning becomes "...", so the current menu (end) is not cut by noWrap
NIVELURI_CALE = 3


def cale(titluri):
	"""Menu path from level titles, from main menu to the current one (empty ones skipped); at most NIVELURI_CALE
	levels, those at the beginning replaced with "..."."""
	t = [x for x in (str(y or "").strip() for y in titluri) if x]
	if len(t) > NIVELURI_CALE:
		t = [u"…"] + t[-NIVELURI_CALE:]
	return SEPARATOR_CALE.join(t)


def _antet(rtl, latime, araba=False):
	def x(xl, w):
		return latime - xl - w if rtl else xl
	x_ora = latime - MARGINE - L_ORA
	x_data = x_ora - 16 - L_DATA
	l_cale = x_data - 24 - MARGINE
	spre_ora = "left" if rtl else "right"
	rez = ['<eLabel position="0,0" size="%d,%d" backgroundColor="hdsTrack" zPosition="1" />' % (latime, H_ANTET),
		'<eLabel position="0,0" size="%d,4" backgroundColor="hdsBrand" zPosition="2" />' % latime,
		'<eLabel position="%d,0" size="260,4" backgroundColor="hdsBrandLight" zPosition="3" />' % x(latime - 260, 260),
		'<widget source="ruta" render="Label" position="%d,14" size="%d,64" font="HdsBold;32" foregroundColor="hdsBrandLight" '
		'backgroundColor="hdsTrack" transparent="1" halign="%s" valign="center" noWrap="1" zPosition="3" />' % (
			x(MARGINE, l_cale), l_cale, "right" if rtl else "left"),
		'<widget source="global.CurrentTime" render="Label" position="%d,12" size="%d,68" font="HdsBold;44" foregroundColor="hdsText" '
		'backgroundColor="hdsTrack" transparent="1" halign="%s" valign="center" noWrap="1" zPosition="3">'
		'<convert type="ClockToText">Format:%%H:%%M</convert></widget>' % (x(x_ora, L_ORA), L_ORA, spre_ora)]
	if araba:
		zile = (("Gregorian", 12, 36, "HdsBold;26", "hdsText"), ("Hijri", 48, 30, "HdsCond;24", "hdsLabel"))
		for parte, y, h, font, culoare in zile:
			rez.append('<widget source="global.CurrentTime" render="Label" position="%d,%d" size="%d,%d" font="%s" '
				'foregroundColor="%s" backgroundColor="hdsTrack" transparent="1" halign="%s" valign="center" noWrap="1" zPosition="3">'
				'<convert type="HdsDataArabic">%s</convert></widget>' % (x(x_data, L_DATA), y, L_DATA, h, font, culoare, spre_ora, parte))
	else:
		rez.append('<widget source="global.CurrentTime" render="Label" position="%d,24" size="%d,40" font="HdsBold;26" '
			'foregroundColor="hdsText2" backgroundColor="hdsTrack" transparent="1" halign="%s" valign="center" noWrap="1" zPosition="3">'
			'<convert type="ClockToText">FullDate</convert></widget>' % (x(x_data, L_DATA), L_DATA, spre_ora))
	return rez


# bottom line (OK / EXIT / digits / TEXT or MENU / yellow), like HdsMenuDaleJos; in Arabic from right to left
_JOS = (("dala_t_ok", 56, "t"), ("dala_ok", 150, "x"), ("dala_t_exit", 72, "t"), ("dala_exit", 150, "x"),
	("dala_t_cifre", 60, "t"), ("dala_cifre", 150, "x"), ("dala_t_text", 72, "t"), ("dala_text", 150, "x"),
	("dala_galben", 16, "g"), ("dala_galben", 200, "x"))


def _jos(rtl, latime):
	rez = []
	x = MARGINE
	for sursa, w, fel in _JOS:
		xr = latime - x - w if rtl else x
		if fel == "t":
			rez.append('<widget source="%s" render="Label" position="%d,942" size="%d,36" font="HdsBold;22" foregroundColor="hdsText2" '
				'backgroundColor="hdsTrack" halign="center" valign="center" noWrap="1" zPosition="2" />' % (sursa, xr, w))
			x += w + 8
		elif fel == "g":
			rez.append('<widget source="%s" render="FixedLabel" position="%d,952" size="%d,16" backgroundColor="key_yellow" '
				'zPosition="2"><convert type="ConditionalShowHide" /></widget>' % (sursa, xr, w))
			x += w + 8
		else:
			rez.append('<widget source="%s" render="Label" position="%d,936" size="%d,48" font="HdsCond;26" foregroundColor="hdsLabel" '
				'backgroundColor="hdsPanelDialog" transparent="1" halign="%s" valign="center" noWrap="1" zPosition="2" />' % (
					sursa, xr, w, "right" if rtl else "left"))
			x += w + 16
	return rez
