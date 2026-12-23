# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMarireText.py: screens with enlarged text (Text size, config.osd.fontscale 105-130 %, Screens/FontSetup.py).
#
# skin.py multiplies the font of each element by the percentage (skin._hds_scaleaza), but not its box: a multi-line
# text that filled the box at 100 % loses its last lines, and one on a single line goes off the side. Screens that have
# room around them fit with the tools here, ONLY when the text is enlarged: at 100 % (and below) everything remains
# exactly
#   as it is in the skin. marit() - is the text enlarged (does the
#   percentage exceed 100)? inaltimeText(label) - how many pixels the current text of a eLabel occupies, from
#   the top edge of the box; Asezare(screen) - the rectangles from the skin of the screen elements, remembered
#                              once, so any adjustment starts from them (texts change from one page to
#   another); Asezare.creste(...) - a label grows until its text fits, and what is below it (or above) in the
#                              same column moves by the difference; what touches the edge of the zone shrinks, so the
#   edge remains; scurtatPeInaltime(...) - text cut after the last word that fits in the given height, with "..."
#   at the end; scurtatPeLatime(...) - a line cut at the last letter that fits in the box width, with "..."
#                              at the end (no longer used on screens: a line that doesn't fit remains whole and
#                              scrolls, lib/gui/elabel.h,
# eDerulare). Measurement is done with the label itself (eLabel.calculateSize, current font and size). The file
# imports nothing from enigma2 on load, so PC tests can use it with fake labels.

PUNCTE = "\u2026"
# An element touching the zone edge (at most that many pixels away) and taller than that shrinks;
# one lower (a 1-2 px line, bottom border) stays put.
LANGA_MARGINE = 16


def procent():
	"""Chosen text size (skin.getFontScalePercent), 100 without skin (PC tests)."""
	try:
		import skin
		return int(skin.getFontScalePercent())
	except Exception:
		return 100


def marit():
	return procent() > 100


# Fonts set from code (gFont in Python, not from skin): skin.py enlarges only fonts read from skin, so a screen
# that sets its own font (list rows, labels, canvas drawings) passes it through the functions below to follow
# the same Text Size. At 100% sizes remain exactly as given. marimeCod(size)
#   - font size at chosen percentage, with formula from skin.py (_hds_scaleaza); inaltimeCod(height)
#   - height of a row or text box, increased by percentage ONLY above 100% (like rows in Components/ChoiceList.py);
#                              at 100% and below it remains as given; fontCod(family, size) - ready-made
#   gFont: HD Satelit family and under a foreign skin (skin.fontHds), marimeCod; randuriCod(list, row) -
#   after skin (onLayoutFinish or applySkin): list row is the one calculated by code, even if skin gives
#                              it itemHeight, and list remains with whole rows (only with enlarged text).

def marimeCod(marime, p=None):
	"""Size of a font set from code at the chosen Text size (`p`, default percentage()): size * p // 100, as
	skin._hds_scale; at 100 % exactly `marime`."""
	p = procent() if p is None else int(p)
	m = int(marime)
	if p == 100:
		return m
	return max(1, m * p // 100)


def inaltimeCod(inaltime, p=None):
	"""Height of a row (or box) holding a font set from code: grows with the font when text is enlarged, otherwise larger
	letters are cut at the bottom; at 100 % and below it remains `inaltime`."""
	p = procent() if p is None else int(p)
	h = int(inaltime)
	if p <= 100:
		return h
	return h * p // 100


def familieCod(familie):
	"""Font family: HD Satelit one with same role under a foreign skin (skin.fontHds), otherwise the given one."""
	try:
		import skin
		return skin.fontHds(familie)
	except Exception:
		return familie


def fontCod(familie, marime, p=None):
	"""gFont for text drawn from code, with Text Size like skin fonts (familieCod, marimeCod)."""
	from enigma import gFont
	return gFont(familieCod(familie), marimeCod(marime, p))


def randuriCod(componenta, rand):
	"""List drawn from code, after skin: the row of `rand` pixels (calculated with inaltimeCod) replaces itemHeight from the
	skin, and the list box is shortened to whole rows. Only with enlarged text: at 100 % and below it changes nothing. ->
	True if it changed something."""
	if not marit():
		return False
	inst = getattr(componenta, "instance", None)
	if inst is None:
		return False
	try:
		componenta.l.setItemHeight(int(rand))
	except Exception:
		try:
			inst.setItemHeight(int(rand))
		except Exception:
			return False
	randuriIntregi(inst, int(rand))
	return True


def marimeFont(eticheta, implicit=24):
	"""Pixel size of an eLabel font (with enlargement applied)."""
	try:
		return int(eticheta.getFont().pointSize)
	except Exception:
		return implicit


def _masoara(eticheta):
	"""Native reads all entries; old versions keep their own calculation."""
	masoara = getattr(eticheta, "calculateSizeCached", None)
	return masoara() if callable(masoara) else eticheta.calculateSize()


def inaltimeText(eticheta):
	"""Pixels occupied by current text of an eLabel, from top edge of box to below the last row. With valign top,
	the first row has baseline at font ascender (lib/gdi/font.cpp, cursor = area.y + ascender), and
	calculateSize gives only letter rectangle, without space above them: add, calculated broadly, 0.45 x font size
	(what a row without capitals leaves). 0 if no text."""
	try:
		h = int(_masoara(eticheta).height())
	except Exception:
		return 0
	if h <= 0:
		return 0
	return h + marimeFont(eticheta) * 45 // 100 + 2


def latimeText(eticheta):
	try:
		return int(_masoara(eticheta).width())
	except Exception:
		return 0


def _instante(ecran):
	"""(instance, component) for all elements of a screen: components, elements with source (renderer), and
	fixed labels from skin (additionalWidgets), each once."""
	vazute = set()
	rez = []

	def adauga(o):
		inst = getattr(o, "instance", None)
		if inst is None or id(inst) in vazute:
			return
		vazute.add(id(inst))
		rez.append((inst, o))
	try:
		for _k, v in list(dict.items(ecran) if isinstance(ecran, dict) else ecran.items()):
			adauga(v)
	except Exception:
		pass
	for r in getattr(ecran, "renderer", None) or []:
		adauga(r)
	for w in getattr(ecran, "additionalWidgets", None) or []:
		adauga(w)
	return rez


def _inaltimeCasetei(comp, h):
	"""Height of the box in the skin: a ScrollLabel is shorter, cut to whole rows (applySkin), so its bottom is no longer at the edge
	of its panel and creste would move it over the edge instead of shrinking it."""
	if getattr(comp, "long_text", None) is not None:
		try:
			return max(h, int(dict(comp.skinAttributes)["size"].split(",")[1]))
		except (AttributeError, IndexError, KeyError, TypeError, ValueError):
			pass
	return h


def _puneScrollLabel(comp, x, y, l, h):
	"""A ScrollLabel (Components/ScrollLabel.py) moved and with different height: page is recalculated
	as in applySkin (whole rows), scrollbar likewise, and text is set again (number of pages)."""
	from enigma import ePoint, eSize, fontRenderClass
	lt = comp.long_text
	rand = int(fontRenderClass.getInstance().getLineHeight(lt.getFont()) or 30)
	comp.pageHeight = max(1, int(h) // rand) * rand
	inalt = comp.pageHeight + rand // 6
	comp.instance.move(ePoint(int(x), int(y)))
	comp.instance.resize(eSize(max(1, int(l)), inalt))
	if comp.scrollbar is not None:
		comp.scrollbar.move(ePoint(int(l) - 20, 0))
		comp.scrollbar.resize(eSize(20, inalt))
	comp.setText(comp.message)


class Asezare(object):
	"""Skin geometry of screen elements, read once (after applySkin, e.g., in onLayoutFinish)."""

	def __init__(self, ecran):
		self.elemente = []
		self._dupaId = {}
		self._marimi = {}
		for inst, comp in _instante(ecran):
			try:
				p, s = inst.position(), inst.size()
				e = (inst, p.x(), p.y(), s.width(), _inaltimeCasetei(comp, s.height()), comp)
			except Exception:
				continue
			self.elemente.append(e)
			self._dupaId[id(inst)] = e
			if hasattr(inst, "getFont"):
				self._marimi[id(inst)] = marimeFont(inst, 0)

	def marimeSkin(self, inst):
		"""Font size of a label when layout was read (enlarged, from skin), before any adjustment."""
		m = self._marimi.get(id(inst))
		return m if m else marimeFont(inst)

	def dinSkin(self, inst):
		"""(x, y, width, height) from skin, or None for an unknown instance."""
		e = self._dupaId.get(id(inst))
		return e[1:5] if e else None

	def cuprinde(self, inst):
		"""(x, y, width, height) from skin of the smallest element containing `inst` (its panel), or None."""
		e = self.dinSkin(inst)
		if e is None:
			return None
		x, y, l, h = e
		bun = None
		for o in self.elemente:
			if o[0] is inst:
				continue
			ox, oy, ol, oh = o[1:5]
			if ox <= x and oy <= y and ox + ol >= x + l and oy + oh >= y + h and (ol, oh) != (l, h):
				if bun is None or ol * oh < bun[2] * bun[3]:
					bun = (ox, oy, ol, oh)
		return bun

	def pune(self, inst, x, y, l, h):
		from enigma import ePoint, eSize
		e = self._dupaId.get(id(inst))
		comp = e[5] if e else None
		if comp is not None and getattr(comp, "long_text", None) is not None and hasattr(comp, "pageHeight"):
			_puneScrollLabel(comp, x, y, l, h)
			return
		inst.move(ePoint(int(x), int(y)))
		inst.resize(eSize(max(1, int(l)), max(1, int(h))))

	def refa(self):
		"""All elements at their skin positions."""
		for e in self.elemente:
			try:
				self.pune(e[0], *e[1:5])
			except Exception:
				pass

	def creste(self, inst, nevoie, margine, sus=False, maxim=None, mutat=0):
		"""Label `inst` grows up to `nevoie` pixels height (downwards; with top=True upwards), at most by `maxim`.
		Elements in its column (overlapping it horizontally) located between it and `margine` (y of the zone edge:
		bottom, or top with top=True) move by the difference; those touching the edge shrink (the edge stays in place),
		and thin lines at the edge remain. Always starts from the geometry in the skin. `mutat`: by how much a label above it in the
		same column has just grown (what its creste gave back), added to every move here. -> by how much it grew."""
		e = self.dinSkin(inst)
		if e is None:
			return 0
		x, y, l, h = e
		d = int(nevoie) - h
		if maxim is not None:
			d = min(d, int(maxim))
		if sus:
			d = min(d, y - int(margine))
		if d <= 0:
			self.pune(inst, x, y + mutat, l, h)
			return 0
		if sus:
			self.pune(inst, x, y - d, l, h + d)
		else:
			self.pune(inst, x, y + mutat, l, h + d)
		jos = d + mutat
		for o in self.elemente:
			if o[0] is inst:
				continue
			ox, oy, ol, oh = o[1:5]
			if ox >= x + l or ox + ol <= x:
				continue
			if sus:
				if oy + oh > y or oy < margine:
					continue
				if oy <= margine + LANGA_MARGINE:
					if oh > LANGA_MARGINE:
						self.pune(o[0], ox, oy, ol, oh - d)
					continue
				self.pune(o[0], ox, oy - d, ol, oh)
			else:
				if oy < y + h or oy + oh > margine:
					continue
				if oy + oh >= margine - LANGA_MARGINE:
					if oh > LANGA_MARGINE:
						self.pune(o[0], ox, oy + jos, ol, oh - jos)
					continue
				self.pune(o[0], ox, oy + jos, ol, oh)
		return d


def marimeBaza(eticheta):
	"""Font size of an eLabel at 100% (skin._hds_scaleaza: size * percent // 100, so rounded up)."""
	m, p = marimeFont(eticheta), procent()
	return m if p <= 100 else (m * 100 + p - 1) // p


def puneMarime(eticheta, marime):
	from enigma import gFont
	f = eticheta.getFont()
	eticheta.setFont(gFont(f.family, int(marime)))


def latimeRand(eticheta):
	"""Width of current text of an eLabel on a single row (label switches to one row: noWrap)."""
	try:
		eticheta.setNoWrap(1)
	except Exception:
		pass
	return latimeText(eticheta)


def imparteRandul(asezare, etichete, margine=16):
	"""Colored keys in a row (`etichete`: [(instance, its text)], from left to right): row width (from the left edge of the first to the
	right edge of the last, with skin spaces between them) is divided by current texts, each on a row, with `margine`
	free pixels; what remains is given in equal parts. When they don't fit even then, each receives its share
	of space, and the text remains whole and scrolls (lib/gui/elabel.h, eDerulare). -> True if they fit
	whole."""
	sk = [(e, asezare.dinSkin(e), t) for e, t in etichete]
	sk = [b for b in sk if b[1] is not None]
	if not sk:
		return True
	x0 = sk[0][1][0]
	x1 = sk[-1][1][0] + sk[-1][1][2]
	spatii = [max(0, sk[i + 1][1][0] - (sk[i][1][0] + sk[i][1][2])) for i in range(len(sk) - 1)]
	loc = x1 - x0 - sum(spatii)
	nevoi = [latimeRand(e) + margine if t else 0 for e, _g, t in sk]
	total = sum(nevoi)
	incap = total <= loc
	if incap:
		rest = (loc - total) // len(sk)
		latimi = [n + rest for n in nevoi]
	else:
		latimi = [max(1, loc * n // max(1, total)) for n in nevoi]
	x = x0
	for i, (e, (ex, ey, el, eh), t) in enumerate(sk):
		asezare.pune(e, x, ey, latimi[i], eh)
		x += latimi[i] + (spatii[i] if i < len(spatii) else 0)
	return incap


def potrivesteFont(eticheta, inaltime, marime):
	"""Label font set to `marime` (enlarged size, from skin), then one pixel smaller until current text fits
	in `inaltime` pixels, but not below the size at 100 %: a multi-line text in a box without room around
	it remains whole, as large as possible. Called again after each new text. -> set size"""
	p = procent()
	baza = marime if p <= 100 else (marime * 100 + p - 1) // p
	m = int(marime)
	puneMarime(eticheta, m)
	while m > baza and inaltimeText(eticheta) > inaltime:
		m -= 1
		puneMarime(eticheta, m)
	return m


def potrivesteFontLatime(eticheta, text, marime, latime=None):
	"""A row (noWrap) with font set to `marime` (enlarged), then one pixel smaller until text fits in `latime`
	(default box width), but not below the size at 100 %; if it still doesn't fit, text remains whole
	and scrolls (lib/gui/elabel.h, eDerulare). Label remains with the set text. -> set size"""
	if latime is None:
		try:
			latime = eticheta.size().width()
		except Exception:
			return marime
	p = procent()
	baza = marime if p <= 100 else (marime * 100 + p - 1) // p
	m = int(marime)
	puneMarime(eticheta, m)
	if text is not None:
		eticheta.setText(text)
	while m > baza and latimeRand(eticheta) > latime:
		m -= 1
		puneMarime(eticheta, m)
	return m


def randuriMarite(componenta):
	"""A list (MenuList, ConfigList) with row height from skin (itemHeight, which skin.py doesn't enlarge) and enlarged
	font: row grows with percentage, like font, otherwise row text is cut at bottom. Called after layout
	(onLayoutFinish). -> True if something changed (at 100% never)."""
	p = procent()
	inst = getattr(componenta, "instance", None)
	if p <= 100 or inst is None:
		return False
	try:
		h = int(dict(componenta.skinAttributes or ()).get("itemHeight", 0))
	except (TypeError, ValueError):
		return False
	if h <= 0:
		return False
	inst.setItemHeight(h * p // 100)
	randuriIntregi(inst, h * p // 100)
	return True


def randuriIntregi(inst, rand):
	"""List shortened to a whole number of `rand` pixel rows (with the enlarged row, the last row from the skin
	box was seen half-cut)."""
	try:
		from enigma import eSize
		s = inst.size()
		h = max(rand, s.height() // rand * rand)
		if h != s.height():
			inst.resize(eSize(s.width(), h))
	except Exception:
		pass


def potrivesteInaltimile(ecran):
	"""Transparent labels of a screen, with enlarged text: when box is lower than letters (top signs, like "I" with
	cedilla, and tails of g, p, s with comma), box grows as needed, without text moving: with valign center
	likewise up and down (with even number of pixels, so middle remains), with valign top downwards, with
	valign bottom upwards. On a row (noWrap) by font size; on multiple rows by current text: centered like
	letter rectangle, aligned top only when only tails of last row stick out (a whole hidden row is adjusted by
	its screen). Being transparent, only the place where text can be drawn is larger. Called at layout of
	each screen (Components/GUISkin.py), before onLayoutFinish; at 100% does nothing."""
	if not marit():
		return
	from enigma import ePoint, eSize
	vazute = set()
	obiecte = list(getattr(ecran, "additionalWidgets", None) or []) + list(getattr(ecran, "renderer", None) or [])
	try:
		obiecte += [v for _k, v in list(dict.items(ecran) if isinstance(ecran, dict) else ecran.items())]
	except Exception:
		pass
	for o in obiecte:
		inst = getattr(o, "instance", None)
		if inst is None or id(inst) in vazute or not hasattr(inst, "calculateSize") or getattr(o, "long_text", None) is not None:
			continue
		vazute.add(id(inst))
		try:
			a = dict(o.skinAttributes or ())
		except Exception:
			continue
		if a.get("transparent", "0") in ("0", "false"):
			continue
		randuri = a.get("noWrap", "0") in ("0", "false")
		try:
			m = marimeFont(inst, 0)
			if m <= 0:
				continue
			p, s = inst.position(), inst.size()
			va = a.get("valign", "top")
			if randuri:
				if va == "bottom":
					continue
				th = int(_masoara(inst).height())
				if th <= 0:
					continue
				nevoie = th + 2 if va == "center" else th + m * 45 // 100 + 2
				if va != "center" and nevoie - s.height() > m * 80 // 100:
					continue
			elif va == "center":
				nevoie = m * 120 // 100 + 2
			else:
				nevoie = m * 140 // 100 + 1
			d = nevoie - s.height()
			if d <= 0:
				continue
			# Place from skin, for whoever adjusts further (e.g., rows in technical page strips).
			try:
				o.hdsLocSkin = (p.x(), p.y(), s.width(), s.height())
			except Exception:
				pass
			if va == "center":
				d += d % 2
				inst.move(ePoint(p.x(), p.y() - d // 2))
			elif va == "bottom":
				inst.move(ePoint(p.x(), p.y() - d))
			inst.resize(eSize(s.width(), s.height() + d))
		except Exception:
			pass


def locPentruCozi(eticheta, maxim):
	"""A label aligned top, whose text changes often (chosen row help, a note), with enlarged text: box grows
	downwards with space for tails of last row (0.45 x font size), at most `maxim` pixels (what is free below it);
	text does not move. -> by how much it grew (0 at 100%)."""
	if not marit() or eticheta is None:
		return 0
	try:
		from enigma import eSize
		s = eticheta.size()
		d = min(int(maxim), marimeFont(eticheta) * 45 // 100)
		if d > 0:
			eticheta.resize(eSize(s.width(), s.height() + d))
		return max(0, d)
	except Exception:
		return 0


def potrivesteEticheteleFixe(ecran):
	"""Skin fixed text labels (eLabel text="..." on one line, noWrap, left-aligned), with enlarged text: the font remains
	at the chosen size; when text exceeds the box (e.g., "HD SATELIT" logo in Pro window headers at 125-130%, "Close"
	legend of the Pro bar, "HbbTV" label of the Classic bar), the box expands to the right as needed, but only up
	to the first element in the same row (the neighbor stays put). Text that still does not fit scrolls (lib/gui/elabel.h,
	eDerulare). This is called during the layout of each screen (Components/GUISkin.py); at 100% it does
	nothing."""
	if not marit():
		return
	toate = None
	for w in getattr(ecran, "additionalWidgets", None) or []:
		inst = getattr(w, "instance", None)
		if inst is None or not hasattr(inst, "calculateSize"):
			continue
		try:
			a = dict(w.skinAttributes or ())
		except Exception:
			continue
		if not a.get("text") or a.get("noWrap", "0") in ("0", "false") or a.get("halign", "left") != "left":
			continue
		try:
			p, s = inst.position(), inst.size()
			x, y, l, h = p.x(), p.y(), s.width(), s.height()
			nevoie = latimeText(inst)
			if l <= 2 or nevoie <= l:
				continue
			if toate is None:
				toate = _instante(ecran)
			limita = x + nevoie
			try:
				limita = min(limita, ecran.instance.size().width())
			except Exception:
				pass
			for i2, _o in toate:
				if i2 is inst:
					continue
				p2, s2 = i2.position(), i2.size()
				if s2.width() <= 0 or p2.y() >= y + h or p2.y() + s2.height() <= y or p2.x() < x + l:
					continue
				limita = min(limita, p2.x())
			if limita > x + l:
				from enigma import eSize
				inst.resize(eSize(limita - x, h))
		except Exception:
			pass


def potrivesteStiva(asezare, blocuri, jos, micsorabile=()):
	"""Elements from `blocuri`, top to bottom in the same column, stacked: [(instance, need)], where need() returns
	the height required by the current text (None = skin default); each has at least the skin height, and distances
	between them remain as in the skin. When the last one would exceed `jos`, first the boxes with text shorter than
	their skin space shrink to what the text requires, then the font of labels in `micsorabile` decreases by one pixel
	(none below the size at 100 %), until everything fits: text remains intact, as large as possible.
	-> True if it fit."""
	sk = [(inst, nevoie, asezare.dinSkin(inst)) for inst, nevoie in blocuri]
	sk = [b for b in sk if b[2] is not None]
	if not sk:
		return True
	p = procent()
	baze = {}
	for e in micsorabile:
		m = asezare.marimeSkin(e)
		puneMarime(e, m)
		baze[id(e)] = m if p <= 100 else (m * 100 + p - 1) // p
	def socoteste(strange):
		inaltimi = []
		for inst, nevoie, (x, y, l, h) in sk:
			n = nevoie() if nevoie else None
			if n:
				inaltimi.append(int(n) if strange else max(h, int(n)))
			else:
				inaltimi.append(h)
		capat = sk[0][2][1]
		for i, (inst, nevoie, (x, y, l, h)) in enumerate(sk):
			if i:
				capat += max(0, y - (sk[i - 1][2][1] + sk[i - 1][2][3]))
			capat += inaltimi[i]
		return inaltimi, capat
	while True:
		inaltimi, capat = socoteste(False)
		if capat <= jos:
			break
		inaltimi, capat = socoteste(True)
		if capat <= jos:
			break
		mai = [e for e in micsorabile if marimeFont(e) > baze[id(e)]]
		if not mai:
			break
		for e in mai:
			puneMarime(e, marimeFont(e) - 1)
	cur = sk[0][2][1]
	for i, (inst, nevoie, (x, y, l, h)) in enumerate(sk):
		if i:
			cur += max(0, y - (sk[i - 1][2][1] + sk[i - 1][2][3]))
		asezare.pune(inst, x, cur, l, inaltimi[i])
		cur += inaltimi[i]
	return cur <= jos


def scurtatPeInaltime(eticheta, text, inaltime):
	"""Text that fits in `inaltime` pixels of the label (measured with it): full, or truncated after the last fitting word,
	with "..." at the end. Label remains with the returned text."""
	def incape(t):
		eticheta.setText(t)
		return inaltimeText(eticheta) <= inaltime
	if not text or incape(text):
		return text
	locuri = [i for i, c in enumerate(text) if c in " \n"]
	jos, sus, bun = 0, len(locuri) - 1, None
	while jos <= sus:
		mijloc = (jos + sus) // 2
		t = text[:locuri[mijloc]].rstrip(" ,;:-(\n") + PUNCTE
		if incape(t):
			bun = t
			jos = mijloc + 1
		else:
			sus = mijloc - 1
	rez = bun or PUNCTE
	eticheta.setText(rez)
	return rez


def scurtatPeLatime(eticheta, text, latime=None):
	"""A row (label with noWrap) that fits in `latime` pixels (default box width): full, or truncated at the last
	fitting letter, with "..." at the end. Label remains with the returned text."""
	if latime is None:
		try:
			latime = eticheta.size().width()
		except Exception:
			return text
	eticheta.setText(text or "")
	if not text or latimeText(eticheta) <= latime:
		return text
	jos, sus, bun = 0, len(text) - 1, None
	while jos <= sus:
		mijloc = (jos + sus) // 2
		t = text[:mijloc].rstrip(" ,;:-(\u2013") + PUNCTE
		eticheta.setText(t)
		if latimeText(eticheta) <= latime:
			bun = t
			jos = mijloc + 1
		else:
			sus = mijloc - 1
	rez = bun or PUNCTE
	eticheta.setText(rez)
	return rez


def semneTaste(ecran):
	"""The colored key sign (FixedLabel within the theme, with key_red... background) is visible only when the key has text. For screens
	with Button or Label keys: their sign cannot be linked to the text from the skin."""
	for r in getattr(ecran, "renderer", ()) or ():
		inst = getattr(r, "instance", None)
		atribute = getattr(r, "skinAttributes", None)
		if inst is None or not atribute:
			continue
		tasta = dict(atribute).get("backgroundColor")
		if tasta in ("key_red", "key_green", "key_yellow", "key_blue") and tasta in ecran:
			if ecran[tasta].getText():
				inst.show()
			else:
				inst.hide()
