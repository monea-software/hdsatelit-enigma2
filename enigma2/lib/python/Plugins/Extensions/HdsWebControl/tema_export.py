# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# tema_export.py: receiver interface colors and style, written in a small and stable CSS file, for other web
# interfaces on the receiver (first OSCam Retuned, on its port, which serves it at /receiver-theme.css).
# Eduard request (11.11.2026, 20:00): "Theme to follow the receiver theme, primarily with receiver colors: if colors
# or other styles change in the receiver, they also change in the OSCam Retuned theme."
#
# FILE: /etc/enigma2/hds-tema-web.css, ASCII only, a single :root{...} block with CSS variables (contract below;
# names do not change, others can be added). Only this module writes it, atomically (new_file + os.replace) and
# only when content differs, so its date changes only when colors change.
#
# WHERE THEY COME FROM (same colors as receiver web interface, engine in cadru_web.py, nothing calculated twice):
# - colors: the web interface defaults on the receiver (cadru_web.defaults(): config.plugins.hdswebcontrol.culori_web, default "As
#   on TV" = the <colors> block in HDSatelit/skin.xml, which HdsSkinSetari overwrites on the spot when the user chooses the
#   palette on the TV; or the palette set as default on the receiver from the web, palete.txt + paleta.deriva);
# - web theme Classic / Pro (config.plugins.hdswebcontrol.tema_web): surfaces (cadru_web.variables) and corners;
# - light / dark mode: according to the palette panel (same rule as cadru_web: luminance > 0,35 = light);
# - web interface font (Open Sans, of the skin).
# NOT included: browser's own choice (hds_tema / hds_culori cookies: OSCam follows the receiver, not
# a browser), TV theme Classic / Pro and "Menu layout" (list / tiles), which only change the layout on TV.
#
# WHEN IT IS REWRITTEN (human presses nothing): at web interface startup (plugin.start), when theme or default web
# colors change (notifications on the two settings) and when skin.xml or palete.txt is rewritten (palette choice
# on TV writes skin.xml on the spot, and interface restart is left for later): a look at 30 s at the date of the
# two files and the two settings, with nothing else.
#
# CONTRACT (variables in :root): --mod
#   (light|dark), --theme (classic|pro), --palette (choice id), surface color-scheme:
#   --background --panel --panel-2 --row --field --button --button-hover --border --disabled --header --menu-background
#              --selected --mark-bg --good-bg --bad-bg
#   texts: --text --text-2 --text-dim --link --mark --selected-text --good --warning --bad --amber fills:
#   --accent (bg for white text, --on-accent) --red --green --blue --yellow --good-fill --warning-fill --bad-fill
#              for the
#   other mode (when human forces light on a dark receiver or vice versa): --accent-on-light, --accent-on-dark
#              (accent as text, with AA contrast on a white page / on a navy one) style: --radius
#   (buttons, fields), --radius-card (panels, tables), --font AA contrast
# of text / background pairs is the one imposed by cadru_web.variables (PAIRS).
#
# The module imports nothing from enigma2 on load: PC probes provide paths and settings.

import os

try:
	from . import cadru_web as C
except (ImportError, ValueError):  # PC tests load it without package
	import cadru_web as C

CALE = "/etc/enigma2/hds-tema-web.css"
INTERVAL_MS = 30000
MARIME_MAX = 16384  # same margin as in OSCam (a larger file is not served)

RAZE = {"pro": ("8px", "12px"), "clasic": ("4px", "4px")}
FONT = '"Open Sans",system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif'

# white / navy theme page of OSCam Retuned (light: #F3F5FA, white panels; dark: #0B1020, #10162A, #161E38)
FONDURI_LUMINOASE = ("#ffffff", "#f3f5fa", "#f1f5f9", "#f8fafc")
FONDURI_INTUNECATE = ("#0b1020", "#10162a", "#161e38")

# (name in file, variable from cadru_web.variables)
DIN_VARIABILE = (
	("--fundal", "--fundal"), ("--panou", "--panou"), ("--panou-2", "--panou-2"), ("--rand", "--rand"),
	("--camp", "--camp"), ("--buton", "--buton"), ("--buton-peste", "--buton-peste"), ("--chenar", "--bordura"),
	("--dezactivat", "--dezactivat"), ("--antet", "--antet"), ("--meniu-fundal", "--meniu-fundal"), ("--ales", "--ales"),
	("--marca-fond", "--marca-fond"), ("--bine-fond", "--bine-fond"), ("--rau-fond", "--pericol-fond"),
	("--text", "--text"), ("--text-2", "--text-2"), ("--text-slab", "--text-slab"), ("--legatura", "--legatura"),
	("--marca", "--marca"), ("--ales-text", "--ales-text"), ("--bine", "--bine"), ("--atentie", "--atentie"),
	("--rau", "--eroare"), ("--chihlimbar", "--chihlimbar"),
	("--accent", "--accent"), ("--rosu", "--rosu"), ("--verde", "--verde"), ("--albastru", "--albastru"),
	("--galben", "--galben"), ("--bine-plin", "--bine-plin"), ("--atentie-plin", "--atentie-plin"),
)


def _jurnal(text):
	try:
		C._jurnal("tema_export: %s" % text)
	except Exception:
		pass


def alegere():
	"""(theme, id_culori, colors) defaults from the receiver; skin colors when the choice is no longer found."""
	tema, pid = C.implicite()
	c = C.culoriPaleta(pid)
	if c is None:
		pid, c = C.CULORI_TV, C.culoriSkin()
	return tema, pid, c


def continut(tema, pid, c):
	"""Web theme file text, color ID and given colors (keys from cadru_web.CULORI_IMPLICITE)."""
	if tema not in C.TEME:
		tema = C.TEMA_IMPLICITA
	if not C._RE_ID_PALETA.match(pid or ""):
		pid = C.CULORI_TV
	v = dict(C.variabile(tema, c))
	luminos = C.luminanta(c["hdsPanelSolid"]) > 0.35
	mod = "light" if luminos else "dark"
	raza, raza_card = RAZE[tema]
	accent = v["--accent"]
	randuri = [("color-scheme", mod), ("--mod", mod), ("--tema", tema), ("--paleta", pid)]
	randuri += [(nume, v[sursa]) for nume, sursa in DIN_VARIABILE]
	randuri += [
		("--pe-accent", C.ALB),
		("--rau-plin", c["hdsBad"]),
		("--accent-pe-luminos", C.asigura(accent, FONDURI_LUMINOASE, C.PRAG_TEXT, C.NEGRU)),
		("--accent-pe-intunecat", C.asigura(c["hdsBrandLight"], FONDURI_INTUNECATE, C.PRAG_TEXT, C.ALB)),
		("--raza", raza), ("--raza-card", raza_card), ("--font", FONT),
	]
	cap = ("/* HD Satelit: the colours and the style of the receiver web interface (theme %s, colours %s, %s).\n"
		" * Written by the receiver (HdsWebControl/tema_export.py) whenever they change; do not edit. */\n" % (tema, pid, mod))
	text = cap + ":root{\n" + "".join("%s:%s;\n" % (n, x) for n, x in randuri) + "}\n"
	return text.encode("ascii", "replace").decode("ascii")


def scrie(cale=None):
	"""Writes the file with the current choice, only if it differs. True = written, False = was up to date or failed."""
	cale = cale or CALE
	try:
		text = continut(*alegere())
	except Exception as eroare:
		_jurnal("nu pot face culorile: %s" % eroare)
		return False
	date = text.encode("ascii")
	if len(date) > MARIME_MAX:
		_jurnal("fisierul ar avea %d octeti, peste %d" % (len(date), MARIME_MAX))
		return False
	try:
		with open(cale, "rb") as f:
			if f.read(MARIME_MAX + 1) == date:
				return False
	except (IOError, OSError):
		pass
	nou = cale + ".nou"
	try:
		with open(nou, "wb") as f:
			f.write(date)
		os.chmod(nou, 0o644)
		os.replace(nou, cale)
	except (IOError, OSError) as eroare:
		_jurnal("nu pot scrie %s: %s" % (cale, eroare))
		try:
			os.remove(nou)
		except OSError:
			pass
		return False
	return True


def _mtime(cale):
	try:
		return os.path.getmtime(cale)
	except (OSError, TypeError):
		return None


def semn():
	"""What the file can change: the date of skin.xml and palete.txt and the two web settings."""
	s = C._configWeb()
	valori = ()
	if s is not None:
		try:
			valori = (s.tema_web.value, s.culori_web.value)
		except Exception:
			valori = ()
	return (_mtime(C._caleSkin()), _mtime(C._calePalete())) + valori


_STARE = {"ceas": None, "semn": None, "cale": None}


def _verifica():
	try:
		acum = semn()
		if acum != _STARE["semn"]:
			_STARE["semn"] = acum
			scrie(_STARE["cale"])
	except Exception as eroare:
		_jurnal("verificarea: %s" % eroare)


def _laSchimbare(_element=None):
	_STARE["semn"] = None
	_verifica()


def porneste(cale=None):
	"""Writes the file now and keeps it up to date (notifications on web settings and looking at 30 s). Only once."""
	_STARE["cale"] = cale
	_verifica()
	if _STARE.get("pornit"):
		return  # WHERE_SESSIONSTART can come twice: notifications and clock only once
	_STARE["pornit"] = True
	s = C._configWeb()
	if s is not None:
		for element in (s.tema_web, s.culori_web):
			try:
				element.addNotifier(_laSchimbare, initial_call=False)
			except Exception as eroare:
				_jurnal("notificarea: %s" % eroare)
	try:
		from enigma import eTimer
		ceas = eTimer()
		try:
			ceas.callback.append(_verifica)
		except AttributeError:
			ceas.timeout.get().append(_verifica)
		ceas.start(INTERVAL_MS, False)
		_STARE["ceas"] = ceas  # kept here: no reference, GC collects it and it doesn't crash
	except Exception as eroare:
		_jurnal("ceasul: %s" % eroare)
