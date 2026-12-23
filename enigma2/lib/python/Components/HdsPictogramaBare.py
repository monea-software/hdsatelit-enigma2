# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPictogramaBare.py: "Show internet icon in bars" setting (config.usage.hds_internet_pictograma,
# Components/HdsStareRetea.initConfig) on screens with network icon (HdsReteaPictograma converter:
# info bar, second bar, Pro window headers, Pro channel list).
#
# The icon itself is hidden by the converter. Here its neighbors move, so that no empty space remains: the converter
# argument from skin says, after "|", which screen elements made room for the icon and where they stay without
#   it: <convert type="HdsReteaPictograma">Icon|152,18,704,56=152,756|704,33,150,30=758,150</convert>
# "x,y,l,i=x2,l2" rule: screen elements (with source, with name or fixed tags from skin) with position="x,y" and
# size="l,i" in skin stay, while the icon is hidden, at x2 with width l2. The row and height remain (and what Components/HdsMarireText
# matched vertically, with enlarged text). The numbers are the skin's; they are multiplied by the screen scale as
# in skin.py.
#
# layout(screen) is called from Components/GUISkin.py when laying out each TV screen; screens with rules are
# cached (weak references) and re-laid out when the setting changes (bar, second bar, and channel list
# are created only once). The file imports nothing from enigma2 on load, so PC tests can use it with dummy
# screens.

import sys
import weakref

CONVERTOR = "HdsReteaPictograma"
_ecrane = []          # weakref.ref to screens with rules
_legat = [False]      # setting notification set once


def _jurnal(text):
	print("[HdsPictogramaBare] %s" % text)


def aratata():
	"""Setting; without the status module or on any failed read: yes (icon is visible, as before)."""
	try:
		from Components import HdsStareRetea
		return bool(HdsStareRetea.pictograma_aratata())
	except Exception:
		return True


def reguli(argument):
	"""Converter argument -> [(x, y, l, i, x2, l2)]; a broken rule is skipped (and logged)."""
	rez = []
	for parte in str(argument or "").split("|")[1:]:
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
	return rez


def e_pictograma(r):
	"""A screen element (renderer) drawn by the icon converter, of the type Icon / Pictograma2x."""
	src = getattr(r, "source", None)
	if src is None or type(src).__name__ != CONVERTOR:
		return False
	tip = str(getattr(src, "converter_arguments", "") or "").split("|")[0].split(",")[0].strip()
	return tip != "Text"


def _obiecte(ecran):
	"""Screen elements with instance and attributes from the skin, each once: with source, with name, fixed labels."""
	vazute = set()
	rez = []
	lista = list(getattr(ecran, "renderer", None) or []) + list(getattr(ecran, "additionalWidgets", None) or [])
	try:
		lista += [v for _k, v in list(dict.items(ecran) if isinstance(ecran, dict) else ecran.items())]
	except Exception:
		pass
	for o in lista:
		inst = getattr(o, "instance", None)
		if inst is None or id(o) in vazute or not getattr(o, "skinAttributes", None):
			continue
		vazute.add(id(o))
		rez.append(o)
	return rez


def _numere(text):
	try:
		a, b = [int(v) for v in str(text).replace(" ", "").split(",")]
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
	"""[(element, (x, l) with icon, (x, l) without icon)] for screen icon rules, in screen pixels;
	[] when the screen has no icon or rules."""
	toate = []
	for r in getattr(ecran, "renderer", None) or []:
		if e_pictograma(r):
			toate += reguli(getattr(r.source, "converter_arguments", ""))
	if not toate:
		return []
	harta = {}
	for x, y, l, i, x2, l2 in toate:
		harta.setdefault((x, y, l, i), (x2, l2))
	# Keep the lookup intact: several widgets can share the same geometry.
	lipsa = harta.copy()
	n, d = _scara(ecran)
	rez = []
	for o in _obiecte(ecran):
		if e_pictograma(o):
			continue
		try:
			a = dict(o.skinAttributes)
		except (TypeError, ValueError):
			continue
		poz, mar = _numere(a.get("position")), _numere(a.get("size"))
		if poz is None or mar is None:
			continue
		cheie = poz + mar
		regula = harta.get(cheie)
		if regula is not None:
			lipsa.pop(cheie, None)
			x2, l2 = regula
			rez.append((o, (poz[0] * n // d, mar[0] * n // d), (x2 * n // d, l2 * n // d)))
	for (x, y, l, i), (x2, l2) in lipsa.items():
		_jurnal("regula fara element: %s Pictograma %d,%d,%d,%d=%d,%d" % (type(ecran).__name__, x, y, l, i, x2, l2))
	return rez


def _decalajSigla(ecran, o):
	try:
		from Components.HdsPiconBare import decalaj
		return decalaj(ecran, o)
	except Exception:
		return 0, 0


def aplica(ecran, arata=None):
	"""Screen icon neighbors in their place: with icon (setting on) or without it."""
	p = getattr(ecran, "_hdsPictogramaVecini", None)
	if not p or getattr(ecran, "instance", None) is None:
		return
	if arata is None:
		arata = aratata()
	from enigma import ePoint, eSize
	for o, cu, fara in p:
		inst = getattr(o, "instance", None)
		if inst is None:
			continue
		x, l = cu if arata else fara
		# a neighbor and that of the channel logo (Components/HdsPiconBare): plus its displacement, while the logo is visible
		dx, dl = _decalajSigla(ecran, o)
		x, l = x + dx, l + dl
		try:
			poz, mar = inst.position(), inst.size()
			if poz.x() != x:
				inst.move(ePoint(x, poz.y()))
			if mar.width() != l:
				inst.resize(eSize(l, mar.height()))
		except Exception as e:
			_jurnal("mutarea: %s" % e)


def aseaza(ecran):
	"""From Components/GUISkin.py, after skin attributes: neighbor layout (once per screen), screen remembered and neighbors
	placed according to setting."""
	if getattr(ecran, "_hdsPictogramaVecini", None) is None:
		ecran._hdsPictogramaVecini = plan(ecran)
		if ecran._hdsPictogramaVecini:
			if not any(ref() is ecran for ref in _ecrane):
				_ecrane.append(weakref.ref(ecran))
			_leaga()
	if ecran._hdsPictogramaVecini:
		aplica(ecran)


def _leaga():
	if _legat[0]:
		return
	try:
		m = sys.modules.get("Components.config")
		m.config.usage.hds_internet_pictograma.addNotifier(_schimbata, initial_call=False)
		_legat[0] = True
	except Exception as e:
		_jurnal("setarea nu se poate urmari: %s" % e)


def ecrane_vii():
	vii = []
	for ref in list(_ecrane):
		e = ref()
		if e is None or getattr(e, "instance", None) is None:
			_ecrane.remove(ref)
			continue
		vii.append(e)
	return vii


def _schimbata(_cfg=None):
	"""Setting changed: open screens (and those created once and hidden) are laid out again, and their icons
	show or hide immediately (converter reads the setting)."""
	arata = aratata()
	for e in ecrane_vii():
		try:
			aplica(e, arata)
			for r in getattr(e, "renderer", None) or []:
				if e_pictograma(r):
					r.source.changed((r.source.CHANGED_POLL,))
		except Exception as ex:
			_jurnal("ecranul %s: %s" % (e.__class__.__name__, ex))
