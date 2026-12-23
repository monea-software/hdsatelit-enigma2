# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsExtensiiDale: Extensions (Installed tab in Screens/HdsExtensii.py and the /extensions web page) as tiles, a grid of
# icons with names below them, like the main menu tiles (Components/HdsDale.py). Requested by two users (AS681 and AS829
# assistants, December 2026); Eduard 09.12.2026: main menu and Extensions are chosen SEPARATELY (list or tiles), Extensions
# without a choice follow the menu, and on the Extensions screen a direct button toggles and remembers.
#
# The setting config.usage.hds_extensii_aspect (Components/UsageConfig.py; General settings and /settings?id=usage):
#   "menu" (factory default) = like the main menu (config.skin.layout_meniu): list while the menu is a list, tiles while it is on
#   tiles; "list" = list, as before; "tiles" = grid.
# Whoever hasn't changed anything sees the Extensions as before (the menu is a list by default).
#
# Here reside the parts without a screen, so that the TV and web page use them the same way and PC tests take them directly:
# the actual layout, toggling, rows becoming tiles and the arrangement of tiles in the list. The module imports nothing
# from enigma2 at load.

ASPECTE = ("meniu", "lista", "dale")
IMPLICIT = "meniu"
# tabs that can be a grid: Installed (plugins to open). Available has folders that open and close, From file and
# Sources are work lists: they remain lists.
FILE_GRILA = ("instalate",)
# rows that do not become tiles: section titles ("Updates", "Installed"); in the grid, the status is on the tile badge.
FARA_DALA = ("sectiune",)

# layout at 1920x1080 and 100 %: tiles of at least LATIME_MINIMA px, with SPACE between them; in the tile, from
# top to bottom: MARGINE_SUS, INALTIME_ICOANA icon, SPATIU_NUME, name on at most two lines, MARGINE_JOS. The tile
# background is the menu tile image (576x256 = tile of 544x224 and GLOW px all around), scaled to the cell.
LATIME_MINIMA = 330
COLOANE_MAXIM = 4
RANDURI_MAXIM = 4
SPATIU = 8
MARGINE_SUS = 12
INALTIME_ICOANA = 72
SPATIU_NUME = 8
MARGINE_JOS = 10
MARGINE_LATERALA = 12
FOND_LATIME, FOND_INALTIME, STRALUCIRE = 576, 256, 16
# text row: 1.36 x font size (lib/gdi/font.cpp), as in Components/HdsDale.py
RAND_TEXT = 1.36
FONT_NUME = 26
FONT_INSIGNA = 20
INALTIME_INSIGNA = 30


def _valoare(el, implicit=None):
	try:
		return el.value
	except Exception:
		return implicit


def _config(config=None):
	if config is not None:
		return config
	from Components.config import config as c
	return c


def setarea(config=None):
	"""config.usage.hds_extensii_aspect, or None when it does not exist (other image, tests)."""
	try:
		return _config(config).usage.hds_extensii_aspect
	except Exception:
		return None


def aspectMeniu(config=None):
	"""Main menu aspect: "tiles" or "list"."""
	try:
		return "dale" if _config(config).skin.layout_meniu.value == "dale" else "lista"
	except Exception:
		return "lista"


def aspectEfectiv(valoare, meniu):
	"""What is seen: "list" or "tiles". `valoare` = Extensions setting, `meniu` = main menu appearance."""
	if valoare in ("lista", "dale"):
		return valoare
	return "dale" if meniu == "dale" else "lista"


def aspect(config=None, meniu=None):
	"""Actual appearance of Extensions from settings. `meniu` (optional) = menu appearance as seen (e.g., list when the chosen
	skin has no tiles); otherwise the one from settings."""
	return aspectEfectiv(_valoare(setarea(config), IMPLICIT), meniu if meniu is not None else aspectMeniu(config))


def seteaza(valoare, config=None, configfile=None):
	"""Writes the choice ("menu", "list" or "tiles") and saves it immediately (like the menu yellow key: el.save and settings file,
	in the background where possible); False when the value is invalid."""
	el = setarea(config)
	if el is None or valoare not in ASPECTE:
		return False
	el.value = valoare
	el.save()
	try:
		if configfile is None:
			from Components.config import configfile
		getattr(configfile, "saveInBackground", configfile.save)()
	except Exception as e:
		print("[HdsExtensiiDale] setarile nu s-au scris in fisier: %s" % e)
	return True


def comuta(config=None, meniu=None, configfile=None):
	"""Direct button (key 0 on Extensions screen, button on web page): from list to tiles and vice versa. Writes the
	explicit choice, so it remains after the menu changes. Returns the new aspect."""
	nou = "lista" if aspect(config, meniu) == "dale" else "dale"
	seteaza(nou, config, configfile)
	return nou


def esteGrila(fila, aspect_):
	return aspect_ == "dale" and fila in FILE_GRILA


def randuriGrila(randuri):
	"""Tab rows that become tiles (excluding section titles), in the same order."""
	return [r for r in randuri if not r or r[0] not in FARA_DALA]


def _par(v):
	v = int(round(v))
	return v - (v % 2)


def asezare(latime, inaltime, factor=1.0, procent=100):
	"""Grid layout in a list of `latime` x `inaltime` px. `factor` = screen width / 1920; `procent` = text size
	(80-130). Returns dict: columns, rows, cell (w, h), space, background (x, y, w, h), tile (x, y, w, h), icon
	(x, y, w, h), name (x, y, w, h, font, line), badge (y, h, font, right). Coordinates are in the cell."""
	f = max(0.3, float(factor or 1.0))
	try:
		p = max(80, min(130, int(procent)))
	except (TypeError, ValueError):
		p = 100
	sp = max(2, int(round(SPATIU * f)))
	font_nume = max(10, int(round(FONT_NUME * f * p / 100.0)))
	font_insigna = max(9, int(round(FONT_INSIGNA * f * p / 100.0)))
	rand = int(round(font_nume * RAND_TEXT))
	icoana_h = max(24, int(round(INALTIME_ICOANA * f)))
	sus, jos = int(round(MARGINE_SUS * f)), int(round(MARGINE_JOS * f))
	minim_l = max(60, int(round(LATIME_MINIMA * f)))
	coloane = max(1, min(COLOANE_MAXIM, (int(latime) + sp) // (minim_l + sp)))
	celula_l = max(1, (int(latime) - (coloane - 1) * sp) // coloane)
	# background glow, scaled with cell width; vertically with the same scale (tile does not flatten)
	scara = celula_l / float(FOND_LATIME)
	st = max(2, int(round(STRALUCIRE * scara)))
	nevoie = 2 * st + sus + icoana_h + int(round(SPATIU_NUME * f)) + 2 * rand + jos
	randuri = max(1, min(RANDURI_MAXIM, (int(inaltime) + sp) // (nevoie + sp)))
	celula_h = max(1, (int(inaltime) - (randuri - 1) * sp) // randuri)
	# the tile itself (without glow) and its content, vertically centered in what remains
	dala = (st, st, celula_l - 2 * st, celula_h - 2 * st)
	continut = sus + icoana_h + int(round(SPATIU_NUME * f)) + 2 * rand + jos
	y0 = st + max(0, (dala[3] - continut) // 2)
	lat = int(round(MARGINE_LATERALA * f))
	icoana = (st + lat, y0 + sus, max(1, dala[2] - 2 * lat), icoana_h)
	nume_y = icoana[1] + icoana_h + int(round(SPATIU_NUME * f))
	nume = (st + lat, nume_y, max(1, dala[2] - 2 * lat), max(rand, min(2 * rand, celula_h - st - nume_y)))
	ins_h = max(12, int(round(INALTIME_INSIGNA * f * p / 100.0)))
	return {
		"coloane": coloane, "randuri": randuri, "celula": (celula_l, celula_h), "spatiu": sp,
		"fond": (0, 0, celula_l, celula_h), "dala": dala, "icoana": icoana,
		"nume": nume + (font_nume, rand), "insigna": (st + int(round(8 * f)), ins_h, font_insigna, st + dala[2] - int(round(8 * f))),
		"stralucire": st,
	}


def latimeInsigna(text, font):
	"""Badge pill width (without measurement: medium letters + margins), as in the list (Screens/HdsExtensii._row)."""
	return int(len(text or "") * font * 0.56) + int(font * 1.4)


def numeDala(randuri, incape):
	"""(text on two lines, text on one line for the chosen tile or None). `randuri` = broken name (HdsDale.rupeNume), `incape` =
	enters two lines. On the unchosen tile the first two lines remain, the second with "..." when there was more; on the chosen
	one, the name that does not fit is shown whole on one line and scrolls."""
	randuri = [r for r in (randuri or []) if r is not None] or [""]
	if incape and len(randuri) <= 2:
		return "\n".join(randuri), None
	doua = randuri[:2]
	doua[-1] = doua[-1].rstrip(" .") + "…"
	return "\n".join(doua), " ".join(randuri)
