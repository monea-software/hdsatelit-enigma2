# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLimbaFont: literele unei limbi a meniurilor pe care fonturile imaginii nu le au (chineza: niciun font din imagine nu
# are ideogramele; georgiana: numai fontul de rezerva monospatiat le are). Fontul vine in pachetul limbii, langa catalog: /usr/share/enigma2/po/<cod>/HdsLimba.ttf (po/Makefile.am;
# pe receptoarele cu memorie mica dosarul limbii e pachetul enigma2-hdsatelit-po-<cod>, deci fontul ajunge numai la cine
# alege limba). Cand limba lui e activa, fontul devine fontul de rezerva al desenului (al treilea, dupa fontul textului si
# Replacement; lib/gdi/font.cpp il foloseste pentru orice litera pe care primele doua nu o au), iar la alta limba revine
# fallback.font (DejaVu Sans Mono Bold, cu simbolurile pluginurilor si literele georgiene; pe Windows unifont). Celelalte
# limbi nu se ating: desenul lor ramane ca inainte. Fontul limbii are si el
# toate glifele lui fallback.font pe care sursa lui nu le are (unelte/fa_font_limba.py), deci pluginurile isi pastreaza
# simbolurile si in limba lui.
# Se aplica dupa skin (Screens/FontSetup.aplicaScalareFonturi) si la fiecare schimbare de limba (callback-ul limbii).
# Un fisier care nu e font nu ajunge la addFont (HdsFonturiGoogle.verificaFisierFont; altfel eFatal in font.cpp).
#
# Modulul nu importa nimic din enigma2 la incarcare: probele de pe PC dau addFont, verificarea si dosarul.
import os

FISIER = "HdsLimba.ttf"
FALLBACK = "/usr/share/fonts/fallback.font"
ALIAS_FALLBACK = "Fallback"  # numele dat de font.cpp lui fallback.font
_stare = {"pus": None}  # calea fontului de limba pus acum ca rezerva (None = fallback.font)


def _dosarPo():
	from Tools.Directories import SCOPE_LANGUAGE, resolveFilename
	return resolveFilename(SCOPE_LANGUAGE, "")


def cale(cod, dosar_po=None):
	"""Fontul limbii `cod` (zh, ka...) din dosarul catalogului ei, sau None."""
	if not cod:
		return None
	cod = cod.split("_")[0]
	p = os.path.join(dosar_po if dosar_po is not None else _dosarPo(), cod, FISIER)
	return p if os.path.isfile(p) else None


def _codActiv():
	from Components.Language import language
	return (language.getActiveLanguage() or "").split("_")[0]


def _fallback():
	"""fallback.font cu ${datadir} al platformei (pe Windows radacina programului), ca in lib/gdi/font.cpp"""
	try:
		from enigma import eEnv
		return eEnv.resolve("${datadir}/fonts/fallback.font")
	except Exception:
		return FALLBACK


def aplica(cod=None, addFont=None, verifica=None, dosar_po=None, fallback=None):
	"""Pune fontul limbii ca rezerva (sau fallback.font la loc). Intoarce calea pusa ("" = fallback.font, None = nimic
	schimbat). Nu arunca: o eroare lasa desenul cum era."""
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
	"""Dupa skin: fontul limbii de acum si urmarirea schimbarilor de limba."""
	from Components.Language import language
	language.addCallback(aplica)
	return aplica()
