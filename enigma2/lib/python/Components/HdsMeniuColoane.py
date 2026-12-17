# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Modificat de moneasoftware.com si hdsatelit.com, 2026
#
# HdsMeniuColoane (MCL1312A, cererea lui Abu Omar pe Messenger, 13.12.2026): meniul pe coloane alaturate, a treia valoare
# a setarii „Aspectul meniului” (config.skin.layout_meniu = "coloane"). Fiecare nivel ramane un ecran Menu (Screens/Menu.py),
# cu OK, EXIT, cifrele, „Caută în meniu”, mutarea si setarile ca pana acum; aici sunt numai lucrurile fara enigma2, ca sa
# poata fi probate pe PC: ce coloane se vad la fiecare adancime, unde sta fiecare (oglindit in araba), ecranul scris in cod
# (grila 1920x1080, scalat de skin.py la ecranul real, cu culorile si fonturile noastre si sub temele straine, fara sa le
# schimbe fisierele), ordinea Lista -> Dale -> Coloane a tastei galbene.

ASPECTE = ("lista", "dale", "coloane")

# limbile scrise de la dreapta la stanga: acolo coloanele merg de la dreapta la stanga, iar stanga / dreapta se inverseaza
LIMBI_RTL = frozenset(("ar", "he", "iw", "fa", "ur", "yi", "ps", "ckb", "dv", "sd", "ug"))

# sub aceasta latime a ecranului (720x576, ecranele SD) trei coloane nu au loc: meniul ramane lista
LATIME_MINIMA = 1280
INALTIME_MINIMA = 720

# cate coloane se vad deodata
COLOANE = 3

# grila ecranului (1920x1080, ca MenuDale): panoul, coloanele, randurile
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
# latimea lasata barei de derulare in fiecare coloana
LOC_BARA = 28

SAGEATA_LTR = u"›"   # ›
SAGEATA_RTL = u"‹"   # ‹


def esteRtl(limba):
	"""True pentru o limba scrisa de la dreapta la stanga ("ar", "ar_AE", "fa-IR")."""
	cod = str(limba or "").replace("-", "_").split("_")[0].lower()
	return cod in LIMBI_RTL


def esteAraba(limba):
	"""True numai pentru araba ("ar", "ar_AE"): acolo antetul arata ziua si data in araba si data hijri; celelalte limbi
	RTL (ebraica, persana...) au data obisnuita, oglindita."""
	return str(limba or "").replace("-", "_").split("_")[0].lower() == "ar"


def limbaActuala():
	try:
		from Components.Language import language
		return language.getLanguage() or ""
	except Exception:
		return ""


def incap(latime, inaltime=None):
	"""Au loc trei coloane pe un ecran de latime x inaltime? Fara masura (None, 0) se presupune ca da."""
	try:
		if latime and int(latime) < LATIME_MINIMA:
			return False
		if inaltime and int(inaltime) < INALTIME_MINIMA:
			return False
	except (TypeError, ValueError):
		return True
	return True


def urmatorul(aspect, dale=True, coloane=True):
	"""Aspectul de dupa `aspect` la tasta galbena: lista -> dale -> coloane -> lista, sarind ce nu se poate."""
	posibile = [a for a in ASPECTE if a == "lista" or (a == "dale" and dale) or (a == "coloane" and coloane)]
	if aspect not in posibile:
		return "lista" if aspect != "lista" else (posibile[1] if len(posibile) > 1 else "lista")
	return posibile[(posibile.index(aspect) + 1) % len(posibile)]


def asezare(stramosi, arePrevizualizare):
	"""Ce coloane se vad, in ordinea nivelurilor (de la meniul principal spre adanc): ("p", k) = stramosul k (indice in
	`stramosi`, cel mai vechi primul), ("c", None) = meniul de acum, ("u", None) = previzualizarea submeniului ales.
	Meniul de acum se vede mereu; inaintea lui cel mult doi parinti (cei mai apropiati); in locul ramas liber dupa el,
	previzualizarea, cand intrarea aleasa deschide un submeniu."""
	n = int(stramosi)
	vazuti = list(range(max(0, n - (COLOANE - 1)), n))
	rez = [("p", k) for k in vazuti] + [("c", None)]
	if arePrevizualizare and len(rez) < COLOANE:
		rez.append(("u", None))
	return rez


def xColoana(loc, rtl):
	"""x-ul coloanei din locul `loc` (0 = prima in sensul citirii) in panou; in araba prima coloana e in dreapta."""
	if rtl:
		loc = COLOANE - 1 - loc
	return MARGINE + loc * (LATIME_COLOANA + SPATIU)


def sageata(rtl):
	return SAGEATA_RTL if rtl else SAGEATA_LTR


def _sablon(rtl, index_text, index_sageata, font):
	"""Sablonul TemplatedMultiContent al unei coloane: numele si, la marginea dinspre coloana urmatoare, sageata
	submeniului."""
	# in dreapta ramane loc pentru bara de derulare (o lista mai lunga de RANDURI); motorul o pune mereu in dreapta, si in araba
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


# indicii din tuplul randului meniului de acum (Screens/Menu.py: titlul pe 0, cheia pe 7, sageata pe 8)
INDEX_SAGEATA_MENIU = 8


def ecran(asezarea, rtl, araba=False):
	"""Ecranul MenuColoane scris in cod (XML), pentru asezarea data (lista din asezare()). Sursele: menu (meniul de
	acum), coloana_p0 / coloana_p1 (parintii vazuti, cel mai vechi primul), coloana_urm (previzualizarea) si titlurile
	lor titlu_*; sus antetul (ruta = calea meniului, ora, data); jos descrierea si tastele, ca la dale."""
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
	# lista de acum (menu) se scrie PRIMA: tastele listei (sus / jos, pagina) merg la primul Listbox facut, iar cu el in urma
	# mutau coloana parintelui (vazut cu taste adevarate pe emulator)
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
			# previzualizarea nu are rand ales: culoarea de ales e fondul
			culori = ('foregroundColor="hdsText2" backgroundColor="hdsPanelDialog" backgroundColorSelected="hdsPanelDialog" '
				'foregroundColorSelected="hdsText2"')
		else:
			sablon = _sablon(rtl, 0, 1, "HdsRegular")
			# randul ales al unui parinte (drumul pana aici) e marcat, dar mai stins decat cel al coloanei de acum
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


# antetul (UPC1312A, dupa „benzile” lui أبو عمر / Abu Omar): banda de sus cu linia de culoare, calea meniului („Meniul principal /
# Setări / ...”), ora si data in colt; in araba si ziua, data si data hijri (Components/Converter/HdsDataArabic.py, scris de el),
# toate oglindite. Culorile sunt ale temei (hdsTrack, hdsBrand, hdsBrandLight), deci merge si sub temele straine.
H_ANTET = 88
L_ORA = 140
L_DATA = 440
SEPARATOR_CALE = u" / "


# cate niveluri arata calea: mai adanc, inceputul devine „…”, ca meniul de acum (capatul) sa nu fie taiat de noWrap
NIVELURI_CALE = 3


def cale(titluri):
	"""Calea meniului din titlurile nivelurilor, de la meniul principal la cel de acum (cele goale sarite); cel mult
	NIVELURI_CALE niveluri, cele de la inceput inlocuite cu „…”."""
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


# linia de jos (OK / EXIT / cifrele / TEXT sau MENU / galben), ca HdsMenuDaleJos; in araba de la dreapta la stanga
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
