# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMarimeText: size of all texts on screen (config.osd.fontscale), same logic for the TV screen
# (Screens/FontSetup.py) and for the /marime-text web page (HdsWebControl/marime_text_web.py).
#
# The percentage is applied in skin.py (setFontScalePercent): every font read from the skin afterwards is multiplied by it,
# so screens opened from now on. Already drawn screens remain as they are; that's why the screen has its own test, with fonts
# put directly on labels (size(base, percentage)), the same formula as skin._hds_scaleaza.
#
# The module imports nothing from enigma2 on load: PC tests use it with their own config.

MINIM = 80
MAXIM = 130
PAS = 5
IMPLICIT = 100


def N_(text):
	"""Marker for xgettext (--keyword=N_): texts are translated upon use."""
	return text


# Screen and web test: (key, skin family, base size at 1920, text). Families are those on any skin
# (Regular, Bold, Fixed: HDSatelit skin.xml links them to HdsRegular, HdsBold, HdsCond), sizes are
# HDSatelit skin sizes: window title 40, list row 32, value 30, small label 24.
PROBA = (
	("proba_titlu", "Bold", 40, N_("Știri de seară, la ora 20:00")),
	("proba_rand", "Regular", 32, N_("Rândul obișnuit al unei liste: emisiunea de acum")),
	("proba_ales", "Regular", 32, N_("Rândul ales din listă")),
	("proba_setare", "Regular", 32, N_("Calitatea semnalului")),
	("proba_valoare", "Bold", 30, "87%"),
	("proba_mic", "Fixed", 24, N_("Text mic: ăâîșț ĂÂÎȘȚ 0123456789")),
)


def limiteaza(valoare):
	"""Percentage between MIN and MAX, in STEP increments (from MIN); anything else returns DEFAULT."""
	try:
		v = int(valoare)
	except (TypeError, ValueError):
		return IMPLICIT
	v = max(MINIM, min(MAXIM, v))
	return MINIM + ((v - MINIM) + PAS // 2) // PAS * PAS


def urmator(valoare, directie):
	"""Percentage after a Left (-1) or Right (+1) press, stopped at ends."""
	return limiteaza(limiteaza(valoare) + (PAS if directie > 0 else -PAS))


def umplere(valoare):
	"""Slider fill amount (0-100): from MIN, not from zero (80% = empty, 130% = full)."""
	v = limiteaza(valoare)
	return (v - MINIM) * 100 // (MAXIM - MINIM)


def marime(baza, procent):
	"""Font size `baza` at `procent`, as in skin.py (_hds_scale)."""
	p = limiteaza(procent)
	if p == 100:
		return int(baza)
	return max(1, (int(baza) * p) // 100)


def text(valoare):
	return "%d%%" % limiteaza(valoare)


def initConfig(config=None):
	"""config.osd.fontscale (same key as start, so saved value remains)."""
	if config is None:
		from Components.config import config
	if "osd" not in config.content.items:
		from Components.config import ConfigSubsection
		config.osd = ConfigSubsection()
	if "fontscale" not in config.osd.content.items:
		from Components.config import ConfigSlider
		config.osd.fontscale = ConfigSlider(default=IMPLICIT, increment=PAS, limits=(MINIM, MAXIM))
	return config.osd.fontscale


def salvat(config=None):
	return limiteaza(initConfig(config).value)


def aplica(procent, skin_modul=None):
	"""Percentage for fonts read from skin from now on."""
	if skin_modul is None:
		import skin as skin_modul
	skin_modul.setFontScalePercent(limiteaza(procent))


def seteaza(procent, config=None, skin_modul=None, configfile=None):
	"""Saves percentage and applies it. (True, percentage) or (False, reason)."""
	try:
		cerut = int(procent)
	except (TypeError, ValueError):
		return False, N_("Mărimea se dă în procente, între 80 și 130.")
	if cerut < MINIM or cerut > MAXIM:
		return False, N_("Mărimea se dă în procente, între 80 și 130.")
	v = limiteaza(cerut)
	el = initConfig(config)
	el.value = v
	el.save()
	if configfile is None:
		try:
			from Components.config import configfile
		except ImportError:
			configfile = None
	if configfile is not None:
		configfile.save()
	aplica(v, skin_modul)
	return True, v


def stare(config=None, traducere=None):
	"""For web page: saved value, limits, and test (translated texts)."""
	t = traducere or (lambda s: s)
	v = salvat(config)
	return {
		"procent": v,
		"text": text(v),
		"umplere": umplere(v),
		"minim": MINIM,
		"maxim": MAXIM,
		"pas": PAS,
		"implicit": IMPLICIT,
		"proba": [{"cheie": c, "familie": f, "baza": b, "text": t(s)} for c, f, b, s in PROBA],
	}
