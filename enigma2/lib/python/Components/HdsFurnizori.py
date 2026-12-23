# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Provider names shown to the user: "Provider" list in the channel list, channel info, channel editor, and web
interface. Only how it is shown: lamedb and bouquets are not touched.

A satellite service found during scan only in PAT (without SDT) receives from the kernel the provider made from the transponder
(lib/dvb/hdsgrad.h, furnizorScanare): "DVB-S2 8PSK 11250H 51.5°E". Older lists have western positions written as east, with
the raw value: "DVB-S2 8PSK 11222H 330.0°E" (= 30,0 west). For the user, the group is named after the transponder
operator, when the image knows it (data/operatori-satelit.json, Components/HdsOperatoriSatelit.py), otherwise "Satelit
51,5°E, 11250 H", with the position written as in the rest of the image (Components/HdsGrade.py: in Romanian "30,0°V", in
English "30.0°W").

Services without any provider stay in the kernel in the "Unknown" group (lib/dvb/db.cpp, eDVBDBProvidersQuery): "No
provider". A provider written only with symbols ("-", ".") is "Unnamed provider".

The module imports nothing from enigma at load: it is tested on PC (tests/test_lista_buchete_exit.py).
"""
from __future__ import absolute_import, unicode_literals

import re

try:
	_text = unicode  # noqa: F821  (Python 2)
except NameError:
	_text = str

GRAD = u"°"
# Scan provider: system, modulation, frequency in MHz attached to polarization, position with one decimal, E or W.
_SCANARE = re.compile(u"^DVB-S2? (?:QPSK|8PSK) (\\d{3,6})([HVLR]) (\\d{1,4})\\.(\\d)\\s*" + GRAD + u"?\\s*([EW])$")
# A provider without any letter or digit.
_FARA_NUME = re.compile(u"^[\\W_]+$", re.UNICODE)
# Kernel group for services without a provider (lib/dvb/db.cpp).
NECUNOSCUT = "Unknown"
# How far the frequency from lamedb can be from the one in the operator list (MHz).
TOLERANTA_MHZ = 3


def N_(text):
	"""Marker for xgettext (--keyword=N_, po/Makefile.am), no effect: texts are translated at display, with _t."""
	return text


# Marked with N_, so xgettext puts them in enigma2.pot; unmarked ones do not reach any po and remain in Romanian in any language.
T_FARA_FURNIZOR = N_("Fără furnizor")
T_FARA_NUME = N_("Furnizor fără nume")
# TRANSLATORS: group in channel list > Provider for a transponder without a known operator: satellite position
# (42.0°E) and transponder (11250 H).
T_SATELIT = N_("Satelit %s, %s")

# List groups, in order: real providers (and known operators), transponders without operator (from west to east,
# then by frequency), unnamed provider, services without provider.
GRUPA_NUME, GRUPA_TRANSPONDER, GRUPA_FARA_NUME, GRUPA_FARA_FURNIZOR = range(4)


def _t(text):
	try:
		return _(text)  # noqa: F821  (enigma2 translation function, placed in builtins)
	except NameError:
		return text


def _u(text):
	if text is None:
		return u""
	if isinstance(text, bytes):
		return text.decode("utf-8", "replace")
	return _text(text)


def din_scanare(nume):
	"""Provider created by scan -> (raw position 0..3599, frequency in MHz, polarization), otherwise None.
	"330.0°E" and "30.0°W" both yield 3300 (west as 3600 - x, as in kernel)."""
	m = _SCANARE.match(_u(nume).strip())
	if m is None:
		return None
	zecimi = int(m.group(3)) * 10 + int(m.group(4))
	if zecimi > 3600:
		return None
	if m.group(5) == "W":
		zecimi = (3600 - zecimi) % 3600
	return zecimi % 3600, int(m.group(1)), m.group(2)


def _transpondere(op):
	t = op.get("transpondere")
	if isinstance(t, list):
		return [x for x in t if isinstance(x, dict)]
	t = op.get("transponder")
	return [t] if isinstance(t, dict) else []


def _operatori():
	try:
		try:
			from Components import HdsOperatoriSatelit as O
		except ImportError:
			import HdsOperatoriSatelit as O
		return O.incarca().get("operatori") or []
	except Exception as e:
		print("[HdsFurnizori] operatorii: %s" % e)
		return []


def operator_pentru(poz, frecventa_mhz, pol, operatori=None):
	"""Name of the operator that has the transponder (raw position, frequency in MHz, H/V), or None."""
	for op in (_operatori() if operatori is None else operatori):
		try:
			if int(op.get("pozitie")) % 3600 != poz:
				continue
			for t in _transpondere(op):
				f = t.get("frecventa")
				if f is None or (t.get("pol") or "") != pol:
					continue
				if abs(int(f) // 1000 - int(frecventa_mhz)) <= TOLERANTA_MHZ:
					nume = _u(op.get("nume")).strip()
					if nume:
						return nume
		except Exception:
			continue
	return None


def _pozitie(poz):
	try:
		from Components.HdsGrade import pozitieOrbitala
	except ImportError:
		from HdsGrade import pozitieOrbitala
	return pozitieOrbitala(poz) or _text(poz)


def grupa(nume):
	"""In which group of the "Provider" list the provider falls (GRUPA_*)."""
	n = _u(nume).strip()
	if not n or n == NECUNOSCUT:
		return GRUPA_FARA_FURNIZOR
	if _FARA_NUME.match(n):
		return GRUPA_FARA_NUME
	s = din_scanare(n)
	if s is not None and operator_pentru(*s) is None:
		return GRUPA_TRANSPONDER
	return GRUPA_NUME


def nume_aratat(nume, operatori=None):
	"""Group name from the "Provider" list (and of the provider wherever one is shown): scan provider by
	transponder operator or "Satelit 51,5°E, 11250 H"; kernel group without provider "No provider"; a name only
	from signs "Unnamed provider"; any other name remains as is."""
	n = _u(nume).strip()
	if not n or n == NECUNOSCUT:
		return _t(T_FARA_FURNIZOR)
	if _FARA_NUME.match(n):
		return _t(T_FARA_NUME)
	s = din_scanare(n)
	if s is None:
		return _u(nume)
	poz, frecventa, pol = s
	tp = u"%d %s" % (frecventa, pol)
	op = operator_pentru(poz, frecventa, pol, operatori)
	if op:
		# Operator names from 0.7.x already carry the transponder ("Abertis 11222 H (Spain)"): without it a second time.
		return op if tp in op else u"%s · %s" % (op, tp)
	return _t(T_SATELIT) % (_pozitie(poz), tp)


def aratat_in_informatii(nume):
	"""Provider of a channel in info (bar, INFO, list panel): only the scan provider changes; an empty provider
	remains empty (the screen applies its own sign)."""
	n = _u(nume)
	if din_scanare(n) is None:
		return n
	return nume_aratat(n)


def cheie_ordine(nume, aratat=None):
	"""Sort key for the "Provider" list: providers by name, then transponders without operator from west to east
	and by frequency, then unnamed provider, finally services without provider."""
	g = grupa(nume)
	if aratat is None:
		aratat = nume_aratat(nume)
	if g == GRUPA_TRANSPONDER:
		poz, frecventa, pol = din_scanare(nume)
		return (g, poz - 3600 if poz > 1800 else poz, frecventa, pol, u"")
	return (g, 0, 0, u"", _u(aratat).lower())
