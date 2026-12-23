# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsStareMeniu - status of menu entries and setting rows ("in-progress", "untested") and their signs.
#
# RULE: status is NO LONGER shown to the user. The image is all beta, so a "(untested)" or "(in-progress)" sign next
# to an entry says nothing extra and clutters the menu. No new function receives a sign: STARI_ARATATE remains empty,
# and cuSemn() and shown() below are the only place where display would be decided (menu, settings, tiles, function
# list, web interface all pass through here). Status remains in menu.xml / setup.xml and in the code, for tests and
# for the function list on the site (tested field).
#
# STATUS STAYS IN ONE PLACE, next to the entry: status= attribute from data/menu.xml (and from data/setup.xml, for a
# setting row), with values:
#   "in-progress" the entry does not yet do what it promises (e.g., settings that no one reads);
#   "untested" the entry is finished, but has not been tested yet on the receiver.
# The entry name does not change (its translations remain), the sign is added at display: Screens/Menu.py on TV,
# Screens/Setup.py for setting rows, HdsWebControl (scanare_web.py and main page footer from plugin.py) in the
# web interface. The sign is removed from menu.xml after testing the entry on the receiver.
# Before 1.0.0, no sign is allowed to remain (tests/test_semne_meniu.py test crashes otherwise).
#
# File imports nothing from enigma2: it is also used by PC tests.

STARI = ("in-lucru", "netestat")
# Statuses whose sign is seen on receiver and in web: none (see RULE above).
STARI_ARATATE = ()


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: forms below are translated upon use."""
	return text


# Text with sign; "%s" is the entry name, already translated.
_FORME = {
	"in-lucru": N_("%s (în lucru)"),
	"netestat": N_("%s (netestat)"),
}


def _(text):
	"""Image translation (builtins._ set by Components/Language.py); on PC, text as is."""
	try:
		import builtins
		f = builtins.__dict__.get("_")
	except Exception:
		f = None
	if f is None or f is _:
		return text
	return f(text)


def descriereCuAnunt(entryID, text):
	"""Follow the existing TV/web announcement without starting the updater on menu navigation."""
	if entryID not in ("setup_selection", "software_selection", "hds_actualizari"):
		return text
	import sys
	anunturi = getattr(sys.modules.get("Components.HdsActualizari"), "anunturi", None)
	if anunturi is None:
		return text
	titlu = anunturi.public().get("titlu")
	if not titlu:
		return text
	return titlu + " · " + text if text else titlu


def stare(nod):
	"""Status of a node from menu.xml / setup.xml ("in-progress", "untested") or None. An unknown value
	puts no sign (a typo does not break the menu)."""
	try:
		valoare = (nod.get("stare") or "").strip()
	except AttributeError:
		return None
	return valoare if valoare in STARI else None


def aratata(starea):
	"""Status, if its sign is shown (STARI_ARATATE), otherwise None."""
	return starea if starea in STARI_ARATATE else None


def cuSemn(text, starea, traducere=None):
	"""Already translated text of the entry, with status sign after it only if status is shown (STARI_ARATATE); otherwise
	text unchanged."""
	if starea not in _FORME or aratata(starea) is None:
		return text
	tr = traducere or _
	try:
		return tr(_FORME[starea]) % (text,)
	except (TypeError, ValueError):
		# A broken translation (without %s) is not allowed to hide the entry.
		return _FORME[starea] % (text,)


def textNod(nod, traducere=None, text=None):
	"""Translated name of a node from menu.xml / setup.xml, with its sign. `text` = name already translated,
	when the caller has it (e.g., title of a <setup>)."""
	tr = traducere or _
	if text is None:
		text = tr(nod.get("text") or "??")
	return cuSemn(text, stare(nod), tr)


# ------------------------------------------------------------------ web interface
# Web pages written in Romanian (panel footer and /screens) receive the same sign as the TV entry
# that has that page (web= attribute from menu.xml); /acceleration page receives the row sign from setup.xml.
# Files are read once and reread only when they change (menu.xml ~30 KB, setup.xml ~20 KB).

import os as _os
import re as _re
import xml.etree.ElementTree as _ET

_CACHE = {}


def _radacina(cale):
	try:
		semn = _os.path.getmtime(cale)
	except OSError:
		return None
	vechi = _CACHE.get(cale)
	if vechi is not None and vechi[0] == semn:
		return vechi[1]
	try:
		radacina = _ET.parse(cale).getroot()
	except Exception as eroare:
		print("[HdsStareMeniu] nu pot citi %s: %s" % (cale, eroare))
		radacina = None
	_CACHE[cale] = (semn, radacina)
	return radacina


def stariWeb(cale_meniu):
	"""{web page: status} for entries in menu.xml that also have web= and status=."""
	radacina = _radacina(cale_meniu)
	rez = {}
	if radacina is None:
		return rez
	for nod in radacina.iter():
		if nod.tag in ("item", "menu"):
			web = (nod.get("web") or "").strip()
			s = stare(nod)
			if web and s:
				rez[web] = s
	return rez


def stareSetare(cale_setup, setare):
	"""Status of the row from setup.xml showing setting `setare` (e.g., "config.usage.hds_accel_2d")."""
	radacina = _radacina(cale_setup)
	if radacina is None:
		return None
	for nod in radacina.iter("item"):
		if (nod.text or "").strip() == setare:
			return stare(nod)
	return None


def semneInLegaturi(pagina, stari, traducere=None):
	"""Links <a href="/path">Name</a> of a web page receive the sign of the entry with the same page. Pages are
	written in Romanian, so implicitly the sign remains in Romanian (translation = text as is)."""
	if not stari:
		return pagina
	tr = traducere or (lambda text: text)
	for web, s in stari.items():
		model = _re.compile(r'(<a href="%s">)([^<]+)(</a>)' % _re.escape(web))
		pagina = model.sub(lambda m: m.group(1) + cuSemn(m.group(2), s, tr) + m.group(3), pagina)
	return pagina
