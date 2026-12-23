# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsInformatiiTabel: "System Information" screens (Screens/Information.py) as tables, from the text written
# by each screen's populate() (the same text is the "raw text" on the BLUE key and web page). Used by the
# TV screen (two columns, like HDMI Information) and the /information web page
# (HdsWebControl/informatii_tabel_web.py), so both show the same rows. TV screens break long texts into
# multiple rows (rupt) and scroll them across pages; the web page breaks them itself.
#
# Text format (written by populate()):
#   "Title:" at the beginning of the row: a new section " Subtitle"
#   a single space, without ":" and without "•": a subtitle in the section (function groups) " Label: value"
#   with leading spaces: a label / value row (splits at the first ": "); with "•", only when the value is
#                               aligned (at least two spaces after ":") " • text" a
#   row without a value (and " • sentence: with colon") " |# Head | Head | Head"
#   TAB1412A: header of a table in the section (once, at the top); columns separated by "|" " | a | b | c"
#   a table row; " |! ..." a row with a problem (red), " |? ..." to watch (yellow). Repeated groups with the
#                               same keys (Memory > flash memory: one row per mtd) are written like this, not as
#                               rows without leading spaces (those are section titles). "-----" and empty
#   rows are skipped. A value with a percentage at the end, "(33%)" or "33%", at occupancy labels also receives
#   a bar (the percentage).
import re

_LINIE = re.compile(r"^[-=\s]+$")
# type of a table row according to the sign after "|"
_FEL_TABEL = {"#": "cap", "!": "rau", "?": "atentie"}


def rand_tabel(celule, fel=""):
	"""A table row in text form (inverse of reading from sections): type "head", "bad", "attention" or ""
	(regular row). Cells align with spaces, so the raw text can also be read as a table."""
	semn = {"cap": "#", "rau": "!", "atentie": "?"}.get(fel, " ")
	return "  |" + semn + " | ".join(str(c).replace("|", "/") for c in celule)


def aliniaza_tabel(randuri_text):
	"""Table rows (rand_tabel) with columns aligned in raw text (each cell up to the widest in its column);
	reading (sections) cuts spaces, so the table remains the same."""
	bucati = [(r[:4], [c.strip() for c in r[4:].split("|")]) for r in randuri_text]
	lat = {}
	for _p, cel in bucati:
		for i, c in enumerate(cel):
			lat[i] = max(lat.get(i, 0), len(c))
	return [p + " | ".join(c.ljust(lat[i]) if i < len(cel) - 1 else c for i, c in enumerate(cel)).rstrip()
		for p, cel in bucati]
_PROCENT = re.compile(r"\(?(\d{1,3})\s?%\)?\s*$")
_BARA_VECHE = re.compile(r"\[[#\-]+\]\s*(\d{1,3})%")


def _procent(valoare, eticheta):
	m = _BARA_VECHE.search(valoare)
	if m:
		return int(m.group(1))
	if not re.search(r"(?i)(folosit|ocupat|utiliz|used)", eticheta + " " + valoare):
		return None
	m = _PROCENT.search(valoare)
	if m and 0 <= int(m.group(1)) <= 100:
		return int(m.group(1))
	return None


def sectiuni(text):
	"""[{"title": text, "rows": [{"label", "value", "bar"} | {"subtitle"}]}] from a screen's text."""
	rez = []
	curenta = None
	for linie in (text or "").replace("\r", "").split("\n"):
		if not linie.strip() or _LINIE.match(linie):
			continue
		spatii = len(linie) - len(linie.lstrip(" "))
		curat = linie.strip()
		if spatii == 0:
			curenta = {"titlu": curat[:-1].strip() if curat.endswith(":") else curat, "randuri": []}
			rez.append(curenta)
			continue
		if curenta is None:
			curenta = {"titlu": "", "randuri": []}
			rez.append(curenta)
		if curat.startswith("|"):
			# TAB1412A: table row; "label" and "value" remain for those already reading sections (web API)
			fel = _FEL_TABEL.get(curat[1:2], "")
			celule = [c.strip() for c in curat[2 if fel else 1:].split("|")]
			curenta["randuri"].append({"tabel": celule, "fel": fel, "eticheta": celule[0],
				"valoare": " · ".join(celule[1:]), "bara": None})
			continue
		marcat = curat.startswith("•")
		if marcat:
			curat = curat[1:].strip()
		if spatii == 1 and not marcat and ": " not in curat:
			curenta["randuri"].append({"subtitlu": curat.rstrip(":")})
			continue
		# A line with "•" is split only when the value is aligned (two spaces after ":"); otherwise it is a sentence
		# ("• Large number does not mean...: ...", receiver functions) and remains whole.
		if ": " in curat and (not marcat or re.search(r":\s{2,}", curat)):
			eticheta, valoare = curat.split(": ", 1)
			eticheta, valoare = eticheta.strip(), valoare.strip()
			m = _BARA_VECHE.search(valoare)
			bara = _procent(valoare, eticheta)
			if m:
				valoare = "%d%%" % bara
			curenta["randuri"].append({"eticheta": eticheta, "valoare": valoare, "bara": bara})
		else:
			curenta["randuri"].append({"eticheta": curat.rstrip(":"), "valoare": "", "bara": None})
	return [s for s in rez if s["randuri"] or s["titlu"]]


def randuri(sect):
	"""Sections as a flat list for a drawn list: ("title", t), ("subtitle", t), ("row", e, v), ("bar",
	percentage)."""
	rez = []
	for s in sect:
		if rez:
			rez.append(("gol",))
		if s["titlu"]:
			rez.append(("titlu", s["titlu"]))
		for r in s["randuri"]:
			if "subtitlu" in r:
				rez.append(("subtitlu", r["subtitlu"]))
				continue
			if "tabel" in r:
				# ("head", cells, "head") / ("tr", cells, type): broken into rows by _incapute (fourth field: continuation).
				rez.append(("cap" if r["fel"] == "cap" else "tr", tuple(r["tabel"]), r["fel"] or ""))
				continue
			rez.append(("rand", r["eticheta"], r["valoare"]))
			if r.get("bara") is not None:
				rez.append(("bara", r["bara"]))
	return rez


def coloane(sect, n=2):
	"""Rows divided into `n` columns, at the boundary of a section, as equally as possible."""
	plat = randuri(sect)
	if n <= 1 or not plat:
		return [plat]
	inceputuri = [i for i, r in enumerate(plat) if r[0] == "titlu"] or [0]
	tinta = len(plat) / float(n)
	taieturi = []
	for k in range(1, n):
		cel = min(inceputuri, key=lambda i: abs(i - tinta * k)) if inceputuri else 0
		if cel > (taieturi[-1] if taieturi else 0):
			taieturi.append(cel)
	rez, start = [], 0
	for t in taieturi:
		col = plat[start:t]
		while col and col[-1][0] == "gol":
			col.pop()
		rez.append(col)
		start = t
	rez.append(plat[start:])
	while len(rez) < n:
		rez.append([])
	return rez



def variante_coloane(sect):
	"""TAB1412A: all ways to split sections into two columns, at the border of a section (without breaking one):
	[[coloana1, coloana2]], the first being that of columns(). The screen (Screens/Information.py) chooses the one
	with the fewest pages after breaking long texts (columns() counts on unbroken rows and can leave a page almost
	empty, like Memory at 0.8.1: flash notes alone on page 2)."""
	plat = randuri(sect)
	rez = [coloane(sect, 2)]
	for t in [i for i, r in enumerate(plat) if r[0] == "titlu"][1:]:
		col = plat[:t]
		while col and col[-1][0] == "gol":
			col.pop()
		v = [col, plat[t:]]
		if v not in rez:
			rez.append(v)
	return rez


# Table cells on the TV (Screens/Information.py) have fixed widths, and our enigma2 lacks RT_ELLIPSIS (lib/gdi/grc.h:
# only RT_WRAP, which in a fixed-height list row does not show the second row): a text longer than the cell was cut
# at the edge, without a sign (e.g., "HiSilicon Hi3798MV200 (15000 DMII" at
# 115% and 130% of text size). The text is measured with the font letter widths (Components/HdsLatimeText,
# tables made from .ttf) at the current size, with the text size applied, and when it does not fit, it is
# shortened with "…" at the end. The full text remains in the raw text (BLUE) and on the /information web
# page. Old skin font names ("Regular", "Bold", "Fixed") are the same files as HdsRegular, HdsBold, HdsCond.
FAMILII = {"Regular": "HdsRegular", "RegularHD": "HdsRegular", "Bold": "HdsBold", "Fixed": "HdsCond"}
_LT = []


def _latimeText():
	if not _LT:
		try:
			from Components import HdsLatimeText as L
		except ImportError:
			import importlib.util
			import os
			cale = os.path.join(os.path.dirname(os.path.abspath(__file__)), "HdsLatimeText.py")
			spec = importlib.util.spec_from_file_location("HdsLatimeText", cale)
			L = importlib.util.module_from_spec(spec)
			spec.loader.exec_module(L)
		_LT.append(L)
	return _LT[0]


def marja(latime):
	"""A few pixels left free to the right of the cell: the sum of advances can result in slightly less than the placed text."""
	return max(4, latime // 50)


def scurtat(text, latime, font="HdsCond", marime=28):
	"""Text of a `latime` point cell: whole when it fits (with margin), otherwise shortened with "…" at the end."""
	if not text or latime <= 0:
		return text
	return _latimeText().scurteaza(text, max(1, latime - marja(latime)), FAMILII.get(font, font), int(marime))


# Long texts on multiple rows (e.g., "About image" screen: the contact row and long functions were only visible
# up to "…", whole only in raw text). TV screens (Screens/Information.py, Screens/HdsHdmiInfo.py) break
# a row that is too long into multiple list rows, with the same measures as shortened(), so each piece fits into
# its cell and is no longer shortened; shortened() remains only for titles and labels. The image name,
# "HD Satelit", does not break into two rows (in Arabic the testers' row in "About image" was breaking between
# "HD" and "Satelit:"): "HD" goes with the following word starting with "Satelit", as a single word; each row
# remains a piece of text, so rupt_bucati finds it the same.
NERUPT = ("HD", "Satelit")


def _cuvinte(text):
	"""Words of rupt() (separated by spaces), with "HD" attached to the next word starting with "Satelit"."""
	rez = []
	for cuvant in text.split(" "):
		if rez and rez[-1] == NERUPT[0] and cuvant.startswith(NERUPT[1]):
			rez[-1] += " " + cuvant
		else:
			rez.append(cuvant)
	return rez


def rupt(text, latime, font="HdsCond", marime=28, latime_urmare=None):
	"""Text on rows that fit: first in `latime` points, next in `latime_urmare` (default all `latime`),
	each with its margin. Breaks at spaces; a word longer than a whole row (an address) breaks between
	letters. Returns at least one row."""
	if not text or latime <= 0:
		return [text]
	L = _latimeText()
	familie, m = FAMILII.get(font, font), int(marime)
	urmare = latime if latime_urmare is None or latime_urmare <= 0 else latime_urmare

	def loc(lat):
		return max(1, lat - marja(lat))

	rez = []
	lat = latime
	rand = ""
	for cuvant in _cuvinte(text):
		incercare = cuvant if not rand else rand + " " + cuvant
		if L.latime(incercare, familie, m) <= loc(lat):
			rand = incercare
			continue
		if rand:
			rez.append(rand)
			lat = urmare
			rand = ""
		while cuvant and L.latime(cuvant, familie, m) > loc(lat):
			k = max(1, len(cuvant) - 1)
			while k > 1 and L.latime(cuvant[:k], familie, m) > loc(lat):
				k -= 1
			rez.append(cuvant[:k])
			cuvant = cuvant[k:]
			lat = urmare
		rand = cuvant
	if rand or not rez:
		rez.append(rand)
	return rez


def latime_text(text, font="HdsCond", marime=28):
	"""Text width in points, with the same measures as rupt() and shortened()."""
	return _latimeText().latime(text or "", FAMILII.get(font, font), int(marime))


def eticheta_margini(inaltime=42):
	"""White label of a blue chunk (name of the tester who sent their receiver, example in legend), in a row of `inaltime`
	points: (margin, gap, top) = how much is left in the label to the left and right of the text, the gap after it and
	how much remains free top and bottom. Each label lengthens the row by 2 * margin + gap (see loc_etichete)."""
	return max(3, int(inaltime) // 10), max(3, int(inaltime) // 10), max(3, int(inaltime) // 7)


def loc_etichete(bucati, inaltime=42):
	"""How many points the labels of the blue pieces of a row take extra (subtracted from the width given to rupt_bucati,
	so the rows fit even with the labels)."""
	margine, gol, _sus = eticheta_margini(inaltime)
	return sum(1 for _b, albastru in bucati if albastru) * (2 * margine + gol)


def rupt_bucati(bucati, latime, font="HdsCond", marime=28, latime_urmare=None):
	"""A row made of pieces [(text, blue)] (thank you row in "About image", with the names of testers who sent
	their receiver in blue), broken exactly like rupt() on the attached text: same rows, at the same places.
	Returns [[(text, blue), ...] on each row]; a name broken between two rows remains blue on both. The rows of
	rupt() are pieces of text, in order (breaks only at spaces and, for a word too long, between letters),
	so each is found in the text after the previous one."""
	text = "".join(b for b, _a in bucati)
	capete, poz = [], 0
	for b, albastru in bucati:
		capete.append((poz, poz + len(b), bool(albastru)))
		poz += len(b)
	rez, cursor = [], 0
	for r in rupt(text, latime, font, marime, latime_urmare):
		inceput = text.find(r, cursor) if r else cursor
		if inceput < 0:
			rez.append([(r, False)])
			continue
		sfarsit = inceput + len(r)
		cursor = sfarsit
		rez.append([(text[max(a, inceput):min(b, sfarsit)], albastru) for a, b, albastru in capete
			if max(a, inceput) < min(b, sfarsit)] or [(r, False)])
	return rez


def rupt_pereche(eticheta, valoare, latime_eticheta, latime_valoare, font_eticheta, font_valoare):
	"""Label and value of a table row, each broken on its rows (rupt, with its font: (family, size)), placed side
	by side: [(label, value)], at least one; under the shorter one the space remains empty. This way the label no
	longer needs "..."."""
	et = rupt(eticheta, latime_eticheta, *font_eticheta) if eticheta else [eticheta]
	va = rupt(valoare, latime_valoare, *font_valoare) if valoare else [valoare]
	n = max(len(et), len(va))
	et = list(et) + [""] * (n - len(et))
	va = list(va) + [""] * (n - len(va))
	return list(zip(et, va))


def rupt_titlu(tip, text, latime, font):
	"""A title ("title" type) broken into rows: all except the last have the "titlu_sus" type (without the line under the
	title), the last keeps the type, so the line remains under the last row. Other types (subtitle) remain with their type."""
	bucati = rupt(text, latime, *font)
	if tip != "titlu":
		return [(tip, b) for b in bucati]
	return [("titlu_sus", b) for b in bucati[:-1]] + [(tip, bucati[-1])]


def _lungime_sectiune(randuri_col, j):
	"""How many rows the section starting at `j` has (its title until the first empty row or next title)."""
	k = j
	while k < len(randuri_col) and randuri_col[k][0] in ("titlu_sus", "titlu"):
		k += 1
	while k < len(randuri_col) and randuri_col[k][0] not in ("gol", "titlu_sus", "titlu"):
		k += 1
	return k - j


def pe_pagini(randuri_col, n):
	"""Rows of a column placed on pages of `n` rows (how many the list moves per page): a title (with its top rows, "titlu_sus")
	does not remain at the end of a page without any row after it (moves to the next page, with empty rows in its place),
	a page does not start with an empty row, and a page that starts in the middle of a section has, again, the section
	title at the top (otherwise the rows there don't say where they are from). With a single page the rows remain as they
	are. TAB1412A: a small section
	(at most half a page) does not break between pages: if it no longer fits on the page and at most one third is left
	free there, it moves entirely to the next (otherwise it continues, with the title repeated, so that pages don't remain
	half empty), but only when this doesn't result in an extra page (About, on one column: 6 -> 7 pages without this
	check); a table header ("head") does not
	remain alone at the bottom and repeats at the top, under the title, on a page that starts in the middle of the table."""
	if n < 3 or len(randuri_col) <= n:
		return list(randuri_col)
	cu, fara = _pe_pagini(randuri_col, n, True), _pe_pagini(randuri_col, n, False)
	return cu if (len(cu) + n - 1) // n <= (len(fara) + n - 1) // n else fara


def _pe_pagini(randuri_col, n, intregi):
	"""pe_pagini, with (integers) or without moving small sections to the next page."""
	rez, titlu, cap, j = [], [], [], 0
	while j < len(randuri_col):
		r = randuri_col[j]
		if r[0] in ("titlu_sus", "titlu"):
			k = j
			while k < len(randuri_col) and randuri_col[k][0] == "titlu_sus":
				k += 1
			bloc = list(randuri_col[j:k + 1])
			loc = n - len(rez) % n
			lung = _lungime_sectiune(randuri_col, j)
			if len(rez) % n and (loc < len(bloc) + 1 or (intregi and lung <= n // 2 and lung > loc and loc <= n // 3)):
				rez.extend([("gol",)] * loc)
			rez.extend(bloc)
			titlu = bloc if len(bloc) < n - 1 else []
			cap = []
			j = k + 1
			continue
		if r[0] == "cap":
			k = j
			while k < len(randuri_col) and randuri_col[k][0] == "cap":
				k += 1
			bloc = list(randuri_col[j:k])
			loc = n - len(rez) % n
			if len(rez) % n and loc < len(bloc) + 1:
				rez.extend([("gol",)] * loc)
				if titlu:
					rez.extend(titlu)
			rez.extend(bloc)
			cap = bloc if len(bloc) + len(titlu) < n - 1 else []
			j = k
			continue
		if r[0] != "tr":
			cap = []
		if rez and len(rez) % n == 0:
			if r[0] == "gol":
				j += 1
				continue
			if titlu:
				rez.extend(titlu)
			if cap:
				rez.extend(cap)
		rez.append(r)
		j += 1
	return rez


def arata_bara(sina, cursor, pagina, pagini, ascunsa=False):
	"""TAB1412A: scroll bar to the right of a screen with pages (Information, HDMI): `sina` and `cursor` are the Labels from the
	skin (without them, nothing). The cursor takes as much as a page of the total, at the current page location, like menu
	lists; hidden (raw text) or when everything fits on one page."""
	if getattr(sina, "instance", None) is None or getattr(cursor, "instance", None) is None:
		return
	if ascunsa or pagini <= 1:
		sina.hide()
		cursor.hide()
		cursor.hdsLoc = None
		return
	try:
		from enigma import ePoint, eSize
		poz, mar = sina.instance.position(), sina.instance.size()
		inalt = max(1, int(mar.height() / pagini))
		y = poz.y() + min(mar.height() - inalt, int(mar.height() * (pagina - 1) / pagini))
		loc = (poz.x(), y, mar.width(), inalt)
		if loc != getattr(cursor, "hdsLoc", None):
			cursor.instance.move(ePoint(poz.x(), y))
			cursor.instance.resize(eSize(mar.width(), inalt))
			cursor.hdsLoc = loc
	except Exception as e:
		print("[HdsInformatiiTabel] bara de derulare: %r" % (e,))
		return
	sina.show()
	cursor.show()


def latimi_tabel(latime, n, prima=0):
	"""Widths of the `n` columns of a table in a row of `latime` points: the first (name) as much as `prima` requests (longest measured
	name, with the gap), between 34% and 50%, the others (usually numbers) divide the rest equally; the last also takes what remains
	from the division."""
	if n <= 1:
		return [latime]
	prima = max(int(latime * 0.34), min(int(latime * 0.50), int(prima)))
	alta = (latime - prima) // (n - 1)
	return [prima] + [alta] * (n - 2) + [latime - prima - alta * (n - 2)]


def gol_celula(inaltime=42):
	"""Gap left between two table cells (from the width of each cell, to its left)."""
	return max(6, int(inaltime) // 5)


def latime_prima(randuri_col, j, font, inaltime=42):
	"""How much the first column of the table starting at `j` requires (rows "head"/"tr" one after another, unbroken): the longest
	name in the rows (not in the head, which can break), plus the gap between cells."""
	lat = 0
	while j < len(randuri_col) and randuri_col[j][0] in ("cap", "tr"):
		if randuri_col[j][0] == "tr" and randuri_col[j][1]:
			lat = max(lat, latime_text(randuri_col[j][1][0], *font))
		j += 1
	return lat + gol_celula(inaltime) + marja(lat + 1)


def rupt_celule(celule, latimi, font, inaltime=42):
	"""Cells of a table row, each broken on its rows (rupt, with the gap between cells subtracted), placed side by side:
	[tuple(cells)] on each row of the screen; under shorter cells the space remains empty. This way a long head (a translation,
	text enlarged to 130%) continues underneath instead of being cut."""
	g = gol_celula(inaltime)
	bucati = [rupt(c, max(1, w - g), *font) if c else [""] for c, w in zip(celule, latimi)]
	n = max(len(b) for b in bucati) if bucati else 1
	return [tuple((b[i] if i < len(b) else "") for b in bucati) for i in range(n)]


def latime_eticheta(latime, inaltime=42):
	"""Label width in a label / value row of `latime` points: 44% of the column; on the full width (one
	column, over 1100 points at rows of 42) 30%."""
	return int(latime * 0.30) if latime > int(1100 * inaltime / 42.0) else int(latime * 0.44)


def retras(inaltime=42):
	"""How far from the right the continuation of a broken text (half a row) starts, so it is visible that it is not a new row."""
	return max(8, int(inaltime) // 2)


# DSG2 (Eduard, 14.11.2026): information screens like boxes, as in the Stitch design of the theme
# (Receiver and processor screen). Same rows as before, same pages: no extra or
# missing information, only the design changes. Pro theme: each section has its own background (hdsCell), inner
# margin, a colored square at the title, and thin lines between rows; Classic theme (airy): no background, with
# the square and lines; other skin: as before (None).
TIPURI_RAND = ("rand", "urmare", "bara", "rand_bucati", "urmare_bucati", "tr")


def stil_caseta(tema):
	"""Box style for the active theme ("pro", "classic", "simple"); None for another skin (previous design). Simple
	(THM0112A): card-boxes with background, like Pro, without lines between rows (grouping is done by the card)."""
	if tema == "pro":
		return {"fond": True, "patrat": True, "linii": True, "dreapta": True}
	if tema == "simplu":
		return {"fond": True, "patrat": True, "linii": False, "dreapta": True}
	if tema == "clasic":
		return {"fond": False, "patrat": True, "linii": True, "dreapta": True}
	return None


def margine_caseta(stil, inaltime=42):
	"""Inner margin of the box (left and right), in points: only when the box has a background."""
	return max(8, int(inaltime * 0.4)) if stil and stil.get("fond") else 0


def patrat_caseta(inaltime=42):
	"""(side, gap after) of the square at the box title."""
	return max(6, int(inaltime) * 3 // 10), max(6, int(inaltime) * 3 // 10)


def linii_caseta(randuri_col, n=0):
	"""Indices of rows that receive a thin line above: a new label / value row (or without value) that follows another
	row of the same section. No line after the title (the title has its own line), at the beginning of a page of `n`
	rows, at the continuation of a broken text (empty label, "continuation"), and at the bar under the value."""
	rez = set()
	for j, r in enumerate(randuri_col):
		if j == 0 or (n and j % n == 0):
			continue
		if r[0] == "tr":
			# TAB1412A: line between table rows, not at the continuation of a broken row (the head has its own line, in
			# any theme: Screens/Information.py).
			if not (len(r) > 3 and r[3]) and randuri_col[j - 1][0] == "tr":
				rez.add(j)
			continue
		if r[0] == "subtitlu":
			# TAB1412A: a line also above a subtitle that comes after the rows of the previous group (Storage: one disk
			# after another), so it is visible where one group ends and the next begins.
			if randuri_col[j - 1][0] in TIPURI_RAND + ("tr",):
				rez.add(j)
			continue
		if r[0] not in ("rand", "rand_bucati"):
			continue
		if r[0] == "rand" and not r[1]:
			continue
		if randuri_col[j - 1][0] in TIPURI_RAND:
			rez.add(j)
	return rez
