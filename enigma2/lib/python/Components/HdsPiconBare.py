# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPiconBare.py: the location of the channel logo on screens that make it only when needed (info bar, second bar, in
# both themes) and the "Channel logos (picons)" setting (config.usage.hds_piconuri, Components/UsageConfig.py).
#
# In skin, the logo widget (render="Picon", or LcdPicon / ZZPicon and any renderer derived from Picon) says in the neighbors attribute which screen elements make room for it: <widget
#   source="session.CurrentService" render="Picon" position="24,32" size="150,90" ...
#           neighbors="24,18,120,56=198,120|152,18,756,56=326,582">
# "x,y,l,i=x2,l2" rule: screen elements (with source, with name or fixed tags from skin) with position="x,y" and size="l,i"
# in skin stay, while a logo is visible (setting on and logo found for channel or picon_default.png put by human in a logo
# folder), at x2 with width l2; otherwise
# they remain at their place from skin (no empty space on the left). The row and height remain (and what Components/HdsMarireText
# matched vertically). The numbers are the skin's; they are multiplied by the screen scale as in skin.py.
#
# The move is added to the internet icon's (Components/HdsPictogramaBare): an element moved by both (show name on
# Classic bar) takes the place given by the icon (shown or hidden) plus the logo displacement. Both modules put
# the element in the same place, whichever applies last.
#
# layout(screen) is called from Components/GUISkin.py when laying out each TV screen; the Picon renderer calls
# changed(r) when its logo appears or disappears (on channel change) and registers itself
# at creation (register), so that on setting change all open logos show or hide immediately. The file
# imports nothing from enigma2 on load, so that PC tests use it with fake screens.

import sys
import weakref
from functools import lru_cache

_siglele = []         # weakref.ref to the created Picon renderers
_legat = [False]      # setting notification set once


def _jurnal(text):
	print("[HdsPiconBare] %s" % text)


def reguli(text):
	text = str(text or "")
	# No screen component remains in memory, only the rule numbers.
	return list(_reguliNumere(text) if len(text) <= 16384 else _reguliNumere.__wrapped__(text))


@lru_cache(maxsize=32)
def _reguliNumere(text):
	"""Neighbors attribute -> [(x, y, l, i, x2, l2)]; a broken rule is skipped (and logged)."""
	rez = []
	for parte in str(text or "").split("|"):
		parte = parte.replace(" ", "")
		if not parte:
			continue
		try:
			stanga, dreapta = parte.split("=")
			x, y, l, i = [int(v) for v in stanga.split(",")]
			x2, l2 = [int(v) for v in dreapta.split(",")]
			rez.append((x, y, l, i, x2, l2))
		except ValueError:
			_jurnal("regula stricata: %r" % parte)
	return tuple(rez)


def maresteSigla(panou, numeSus=None):
	"""Resize the first bar on a private XML copy, before screen scaling."""
	sigla = panou.find("widget[@render='Picon'][@vecini]")
	if sigla is None:
		return
	poz, mar = _numere(sigla.get("position")), _numere(sigla.get("size"))
	if not poz or mar not in ((150, 90), (140, 84)):
		return
	x, y = poz
	latime, inaltime = 180, 108
	plus = latime - mar[0]
	# Keep two pixels clear of the progress track (Classic/Simple) or badges (Pro).
	sus = y - (inaltime - mar[1]) // 2 - (1 if mar[0] == 150 else 0)
	noi = []
	for st, rand, l, i, tinta, lat in reguli(sigla.get("vecini")):
		if tinta <= x and tinta + lat >= x + mar[0]:
			# Simple's background moves in from off-screen. Its lookup key must
			# follow the new size, including while the channel has no logo.
			card = panou.find("eLabel[@position='%d,%d'][@size='%d,%d']" % (st, rand, l, i))
			if card is None:
				continue
			rand, l, i = sus - 2, l + plus, inaltime + 4
			lat += plus
			card.set("position", "%d,%d" % (st, rand))
			card.set("size", "%d,%d" % (l, i))
		else:
			# Text and horizontal rules keep their right edge. Fixed columns
			# (number, start time, vertical borders) only move.
			tinta += plus
			if lat < l:
				lat -= plus
			if numeSus:
				cheie = "%d,%d" % (st, rand), "%d,%d" % (l, i)
				if cheie in numeSus:
					st, rand, l, i = numeSus[cheie]
					lat = st + l - tinta
		noi.append("%d,%d,%d,%d=%d,%d" % (st, rand, l, i, tinta, lat))
	sigla.set("position", "%d,%d" % (x, sus))
	sigla.set("size", "%d,%d" % (latime, inaltime))
	sigla.set("vecini", "|".join(noi))


def _e_picon(o):
	"""The Picon renderer or one derived from it (LcdPicon, ZZPicon, those brought by themes and plugins):
	by class names, without enigma2 imports (PC tests use dummy screens)."""
	try:
		return any(c.__name__ == "Picon" for c in type(o).__mro__)
	except Exception:
		return False


def _e_sigla(o):
	return _e_picon(o) and bool(getattr(o, "vecini", ""))


def _obiecte(ecran):
	try:
		from Components.HdsPictogramaBare import _obiecte as obiecte
		return obiecte(ecran)
	except Exception:
		return []


def _numere(text):
	try:
		text = str(text)
	except (ValueError, TypeError):
		return None
	# The key is only the text, never the component or screen; attributes are read at each layout.
	return _perecheNumere(text) if type(text) is str and len(text) <= 256 else _perecheNumere.__wrapped__(text)


@lru_cache(maxsize=512)
def _perecheNumere(text):
	try:
		a, b = [int(v) for v in text.replace(" ", "").split(",")]
		return a, b
	except (ValueError, TypeError):
		return None


def _scara(ecran):
	try:
		(nx, dx), _y = ecran.scale
		if int(dx) > 0:
			return int(nx), int(dx)
	except Exception:
		pass
	return 1, 1


def plan(ecran):
	"""{id(element): (element, logo renderer, (x, l) from skin, (dx, dl) with logo)} for screen logo
	rules, in screen pixels; {} when the screen has no logo with rules."""
	sigle = [r for r in (getattr(ecran, "renderer", None) or []) if _e_sigla(r)]
	if not sigle:
		return {}
	n, d = _scara(ecran)
	# HDSatelit 0.7.6 (FRZ, report 2096, SF8008 0.7.5, TODO 15.11 05:15): each logo's rules are parsed once per screen
	# (previously: for each screen element, for each logo), and the element finds its rule by (position, size) without
	# iterating through all; the first rule of the first logo wins, as before.
	harta = {}
	for r in sigle:
		for x, y, l, i, x2, l2 in reguli(r.vecini):
			harta.setdefault((x, y, l, i), (r, x2, l2))
	if not harta:
		return {}
	# Keep the lookup intact: several widgets can share the same geometry.
	lipsa = harta.copy()
	rez = {}
	for o in _obiecte(ecran):
		if _e_picon(o):
			continue
		try:
			a = dict(o.skinAttributes)
		except (TypeError, ValueError):
			continue
		poz, mar = _numere(a.get("position")), _numere(a.get("size"))
		if poz is None or mar is None:
			continue
		cheie = poz + mar
		g = harta.get(cheie)
		if g is None:
			continue
		lipsa.pop(cheie, None)
		r, x2, l2 = g
		x, l = poz[0], mar[0]
		rez[id(o)] = (o, r, (x * n // d, l * n // d), ((x2 - x) * n // d, (l2 - l) * n // d))
	for (x, y, l, i), (_r, x2, l2) in lipsa.items():
		_jurnal("regula fara element: %s vecini %d,%d,%d,%d=%d,%d" % (type(ecran).__name__, x, y, l, i, x2, l2))
	return rez


def decalaj(ecran, o):
	"""(dx, dl) of element `o` now: displacement given by its logo when visible, otherwise (0, 0)."""
	p = getattr(ecran, "_hdsPiconVecini", None)
	if not p:
		return 0, 0
	e = p.get(id(o))
	if e is None or e[0] is not o or not getattr(e[1], "hdsAre", False):
		return 0, 0
	return e[3]


def _baza(ecran, o, x, l):
	"""Element position without logo: that given by the internet icon, if it has it as a neighbor, otherwise the one from the skin."""
	for el, cu, fara in getattr(ecran, "_hdsPictogramaVecini", None) or []:
		if el is o:
			try:
				from Components.HdsPictogramaBare import aratata
				return cu if aratata() else fara
			except Exception:
				return cu
	return x, l


def aplica(ecran):
	"""Screen logo neighbors in their place: moved as long as their logo is visible, at the skin position otherwise."""
	p = getattr(ecran, "_hdsPiconVecini", None)
	if not p or getattr(ecran, "instance", None) is None:
		return
	from enigma import ePoint, eSize
	for o, r, (x0, l0), (dx, dl) in list(p.values()):
		inst = getattr(o, "instance", None)
		if inst is None:
			continue
		x, l = _baza(ecran, o, x0, l0)
		if getattr(r, "hdsAre", False):
			x, l = x + dx, l + dl
		try:
			poz, mar = inst.position(), inst.size()
			if poz.x() != x:
				inst.move(ePoint(x, poz.y()))
			if mar.width() != l:
				inst.resize(eSize(l, mar.height()))
		except Exception as e:
			_jurnal("mutarea: %s" % e)
	centreazaFaraNumar(ecran, p)


def centreazaFaraNumar(ecran, plan):
	"""The bar logo occupies the center of the logo + number space, only when the number is hidden."""
	try:
		m = sys.modules["Components.config"]
		ascuns = not m.config.usage.hds_bara_numar.value
	except (KeyError, AttributeError):
		ascuns = False
	from enigma import ePoint
	n, d = _scara(ecran)
	for o, r, baza, delta in plan.values():
		c = getattr(o, "source", None)
		if getattr(c, "_fn", None) != "_channel_number" or "Infobar" not in getattr(c, "_opts", ()):
			continue
		try:
			a = dict(r.skinAttributes)
			poz, mar = _numere(a.get("position")), _numere(a.get("size"))
			if poz is None or mar is None or r.instance is None:
				continue
			x, latime = poz[0] * n // d, mar[0] * n // d
			x_skin = x
			if ascuns and getattr(r, "hdsAre", False) and not _numeleInLoculNumarului(plan):
				# AS779, AS818, AS821 (09.12.2026): the logo is centered between its position and the start of the number column,
				# not to its end: in Classic and Simple themes, the program start time stays in the same column, under the
				# number (rule 24,82,100,44=198,100), and the logo centered to the end of the number (x 96..246) covered it.
				dreapta = baza[0] + delta[0]
				x = (x + dreapta - latime) // 2
			if r.instance.position().x() != x:
				r.instance.move(ePoint(x, r.instance.position().y()))
			_cardulSiglei(plan, r, x_skin, latime, x - x_skin)
		except Exception as e:
			_jurnal("centrul siglei: %s" % e)


def _numeleInLoculNumarului(plan):
	"""THM0112B (found in the native bank, and in Classic): a channel without a number in the list (e.g., one from the internet started
	outside bouquets) has the name in the number's place (HdsInfo Name,IfNoNumber); with the number hidden, the logo centered in the number's
	place would have sat over the name. Then the logo stays in its place."""
	for o, _r, _b, _d in plan.values():
		c = getattr(o, "source", None)
		if getattr(c, "_fn", None) == "_name" and "IfNoNumber" in getattr(c, "_opts", ()):
			try:
				if c.text:
					return True
			except Exception:
				pass
	return False


def _cardulSiglei(plan, r, x_sigla, latime, dx):
	"""THM0112B: the element framing the logo while it is visible (the logo card in the Simple theme, brought by the neighbors rule)
	moves with the logo when it is centered in the hidden number's place; otherwise, it stays where the rule placed it. Other themes
	don't have such an element (their neighbors stay to the right of the logo), so nothing changes."""
	from enigma import ePoint
	for o, r2, baza, delta in plan.values():
		inst = getattr(o, "instance", None)
		if r2 is not r or inst is None or not getattr(r, "hdsAre", False):
			continue
		cx, cw = baza[0] + delta[0], baza[1] + delta[1]
		if cx <= x_sigla and cx + cw >= x_sigla + latime:
			if inst.position().x() != cx + dx:
				inst.move(ePoint(cx + dx, inst.position().y()))


def aseaza(ecran):
	"""From Components/GUISkin.py, after skin attributes: neighbor layout (once per screen), each logo with rules knows its screen
	(weak reference) and neighbors are placed according to the current state of the logos."""
	if getattr(ecran, "_hdsPiconVecini", None) is None:
		ecran._hdsPiconVecini = plan(ecran)
		if ecran._hdsPiconVecini:
			ref = weakref.ref(ecran)
			for r in getattr(ecran, "renderer", None) or []:
				if _e_sigla(r):
					r._hdsEcran = ref
	if ecran._hdsPiconVecini:
		aplica(ecran)


def schimbat(r):
	"""From the Picon renderer: its logo has appeared or disappeared; its neighbors move immediately."""
	ref = getattr(r, "_hdsEcran", None)
	ecran = ref() if ref is not None else None
	if ecran is not None:
		aplica(ecran)


def inregistreaza(r):
	"""From the Picon renderer, at creation: remembered (weak reference) for setting changes."""
	_siglele.append(weakref.ref(r))
	if len(_siglele) > 64:
		_siglele[:] = [x for x in _siglele if x() is not None]
	_leaga()


def _leaga():
	if _legat[0]:
		return
	try:
		m = sys.modules["Components.config"]
		try:
			from Components.HdsListaSetari import setariSigle
			zone = setariSigle()
		except ImportError:
			zone = ()
		m.config.usage.hds_piconuri.addNotifier(_schimbata, initial_call=False)
		for el in zone:
			el.addNotifier(_schimbata, initial_call=False)
		if hasattr(m.config.usage, "hds_bara_numar"):
			m.config.usage.hds_bara_numar.addNotifier(_schimbata, initial_call=False)
		_legat[0] = True
	except Exception:
		# setting does not exist yet (renderer created before it): try at the next one
		pass


def sigle_vii():
	vii = []
	for ref in list(_siglele):
		r = ref()
		if r is None or getattr(r, "instance", None) is None or getattr(r, "source", None) is None:
			if r is None:
				_siglele.remove(ref)
			continue
		vii.append(r)
	return vii


def _schimbata(_cfg=None):
	"""Setting changed: each open logo (and those of screens created once and hidden) is searched again
	or hidden, and its neighbors move with it (changed)."""
	u = sys.modules["Components.config"].config.usage
	context = None
	if _cfg is not None and _cfg is getattr(u, "hds_piconuri_bara", None):
		context = "bara"
	elif _cfg is not None and _cfg is getattr(u, "hds_piconuri_lista", None):
		context = "lista"
	for r in sigle_vii():
		if context is not None and getattr(r, "hdsContext", "general") != context:
			continue
		try:
			r.changed((r.CHANGED_ALL,))
			schimbat(r)
		except Exception as e:
			_jurnal("sigla %s: %s" % (type(r).__name__, e))
