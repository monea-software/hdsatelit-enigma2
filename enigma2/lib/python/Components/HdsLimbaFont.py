# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLimbaFont: letters of a menu language that the image fonts do not have (Chinese: no font in the image has the ideograms;
# Georgian: only the monospaced fallback font has them). The font comes in the language package, next to the catalog: /usr/share/enigma2/po/<code>/HdsLimba.ttf (po/Makefile.am; on receivers
# with small memory the language folder is the enigma2-hdsatelit-po-<code > package, so the font reaches only those who choose
# the language). When its language is active, the font becomes the fallback font of the drawing (the third, after the text
# font and Replacement; lib/gdi/font.cpp uses it for any letter that the first two do not have), and for another language
# it returns to fallback.font (DejaVu Sans Mono Bold, with plugin symbols and Georgian letters; on Windows unifont). Other
# languages are not touched: their drawing remains as before. The language
# font also has all the glyphs of fallback.font that its source does not have (tools/fa_font_limba.py), so plugins keep
# their symbols in its language
# too. Applied after skin (Screens/FontSetup.aplicaScalareFonturi) and at each language change (language callback). A file
# that is not a font does not reach addFont (HdsFonturiGoogle.verificaFisierFont; otherwise eFatal in font.cpp).
#
# The module imports nothing from enigma2 on load: PC tests provide addFont, verification and folder.
import os

FISIER = "HdsLimba.ttf"
FALLBACK = "/usr/share/fonts/fallback.font"
ALIAS_FALLBACK = "Fallback"  # name given by font.cpp to fallback.font
_stare = {"pus": None}  # path of the language font currently set as fallback (None = fallback.font)


def _dosarPo():
	from Tools.Directories import SCOPE_LANGUAGE, resolveFilename
	return resolveFilename(SCOPE_LANGUAGE, "")


def cale(cod, dosar_po=None):
	"""The font of the `code` language (zh, ka...) from its catalog folder, or None."""
	if not cod:
		return None
	cod = cod.split("_")[0]
	p = os.path.join(dosar_po if dosar_po is not None else _dosarPo(), cod, FISIER)
	return p if os.path.isfile(p) else None


def _codActiv():
	from Components.Language import language
	return (language.getActiveLanguage() or "").split("_")[0]


def _fallback():
	"""fallback.font with the platform's ${datadir} (on Windows, the program root), as in lib/gdi/font.cpp"""
	try:
		from enigma import eEnv
		return eEnv.resolve("${datadir}/fonts/fallback.font")
	except Exception:
		return FALLBACK


def aplica(cod=None, addFont=None, verifica=None, dosar_po=None, fallback=None):
	"""Sets the language font as fallback (or restores fallback.font). Returns the set path ("" = fallback.font, None = nothing
	changed). Do not throw: an error leaves the drawing as it was."""
	try:
		if cod is None:
			cod = _codActiv()
		p = cale(cod, dosar_po)
		if p is not None:
			if verifica is None:
				from Components.HdsFonturiGoogle import verificaFisierFont as verifica
			if not verifica(p).get("bun"):
				print("[HdsLimbaFont] %s nu e un font bun, raman literele de acum" % p)
				p = None
		if fallback is None:
			fallback = _fallback()
		if p == _stare["pus"]:
			return None
		if addFont is None:
			from enigma import addFont
		if p is not None:
			addFont(p, "HdsLimba_" + cod.split("_")[0], 100, -1)
			print("[HdsLimbaFont] literele limbii %s din %s" % (cod, p))
		else:
			if not os.path.exists(fallback):
				_stare["pus"] = None
				return None
			addFont(fallback, ALIAS_FALLBACK, 100, -1)
			print("[HdsLimbaFont] fontul de rezerva e iar fallback.font")
		_stare["pus"] = p
		return p or ""
	except Exception as e:
		print("[HdsLimbaFont] %r" % (e,))
		return None


def pornire():
	"""After skin: the current language font and tracking of language changes."""
	from Components.Language import language
	language.addCallback(aplica)
	return aplica()
