# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsGrade.py - satellite orbital position and antenna location coordinates, written in the menu language.
#
# Until 0.2.5, each screen wrote its own positions: with Romanian letters (E / V) and a comma in any language, others
# with an English W or a dot. Those with the menu in English saw "26,11 V" next to "19,2°E" and "30,0°V". Now the
# screens, info bar, and web pages take the text from here, so the same position is written the same way everywhere:
#   - letters pass through translations: orbital position through the patterns "%s E" / "%s V" (already translated into the
#     13 languages, the same as in DAB+ / DVB-T2 lists: "%s°E", "%s°W", "%s°O"...), location coordinates through the four
#     patterns TIPAR_NORD ... TIPAR_LON_VEST below;
#   - the decimal separator belongs to the menu language, from the same table as the info
#     bar (Components/Converter/HdsLang.py, key _dec): dot in English, comma in Romanian and the other 11 languages;
#   - an untranslated pattern (languages without translation) or broken one (anything other than a single %s) does not reach the
#     screen: in Romanian the Romanian form remains ("19,2°E", "5,0°V", "44,43 N, 26,11 E"), in other languages the
#     international letters N, S, E, W;
#   - what the user writes (e.g., the hemisphere in the DAB+ / DVB-T2 page) is read with hemisphere(): E and V as before,
#     plus W and the menu language
# letters. Only the displayed text changes: settings, lamedb, satellites.xml, list files, and motor commands work with
# numbers, as before.
#
# Language: config.osd.language, read from the already loaded module (like the info bar, Converter/HdsCommon.py); on PC,
# without settings, "ro" (image default, Components/SetupDevices.py). Translation: _ function from builtins, searched at
# each call (when changing language, Components/Language.py sets another).
#
# Compiles on Python 2.7 and 3.x (info bar calls it); no public function throws an exception.
import re
import sys

GRAD = u"°"


def N_(text):
	return text


# orbital position: same msgid as in Hds/DabT2/tuner.py ("19,2°E", "5,0°V"; in English "5.0°W")
TIPAR_EST = N_("%s E")
TIPAR_VEST = N_("%s V")
# antenna location coordinates ("44,43 N, 26,11 E"); parentheses are only for the translator: only the pattern is translated
TIPAR_NORD = N_("%s N (latitudine nordică)")
TIPAR_SUD = N_("%s S (latitudine sudică)")
TIPAR_LON_EST = N_("%s E (longitudine estică)")
TIPAR_LON_VEST = N_("%s V (longitudine vestică)")

# fallback forms, when the pattern is not translated or the translation is broken
ROMANA = {
	TIPAR_EST: u"%s°E", TIPAR_VEST: u"%s°V",
	TIPAR_NORD: u"%s N", TIPAR_SUD: u"%s S", TIPAR_LON_EST: u"%s E", TIPAR_LON_VEST: u"%s V",
}
INTERNATIONAL = {
	TIPAR_EST: u"%s°E", TIPAR_VEST: u"%s°W",
	TIPAR_NORD: u"%s N", TIPAR_SUD: u"%s S", TIPAR_LON_EST: u"%s E", TIPAR_LON_VEST: u"%s W",
}

LIMBA_IMPLICITA = "ro"

try:
	_text = unicode  # noqa: F821 (Python 2)
except NameError:
	_text = str

# decimal separator based on language code; language table is loaded only once
_SEPARATOARE = {}


def _u(s):
	if isinstance(s, _text):
		return s
	if isinstance(s, bytes):
		return s.decode("utf-8", "replace")
	return _text(s)


# ---------------------------------------------------------------- language

def _hdsLang():
	"""info bar language tables (Components/Converter/HdsLang.py); None if they cannot be loaded"""
	try:
		from Components.Converter import HdsLang
		return HdsLang
	except ImportError:
		pass
	try:
		from Converter import HdsLang  # on PC, in tests, Components is actually the module folder.
		return HdsLang
	except ImportError:
		return None


def codLimba(valoare):
	"""value from config.osd.language ("ro_RO", "en_EN", "pt_PT") -> code from HdsLang ("ro", "en", "pt")"""
	try:
		return _hdsLang().cod_limba(valoare)
	except Exception:
		try:
			s = str(valoare).strip().lower().replace("-", "_").split("_")[0]
			return s or LIMBA_IMPLICITA
		except Exception:
			return LIMBA_IMPLICITA


def limba():
	"""menu language code; "ro" when settings are not loaded (on PC, in tests)"""
	try:
		valoare = sys.modules["Components.config"].config.osd.language.value
	except Exception:
		return LIMBA_IMPLICITA
	# language of current texts (English when the chosen one lacks a catalog; Components/Language.limbaInterfata)
	try:
		lg = sys.modules.get("Components.Language")
		ui = lg.limbaInterfata() if lg is not None and hasattr(lg, "limbaInterfata") else ""
		valoare = ui or valoare
	except Exception:
		pass
	if not valoare:
		return LIMBA_IMPLICITA
	return codLimba(valoare)


def separator(cod=None):
	"""language decimal separator ("," or "."), same as in the info bar"""
	try:
		cod = cod or limba()
		sep = _SEPARATOARE.get(cod)
		if sep is None:
			sep = _separatorDinTabel(cod)
			if len(_SEPARATOARE) < 64:
				_SEPARATOARE[cod] = sep
		return sep
	except Exception:
		return u","


def _separatorDinTabel(cod):
	"""like HdsCommon.tr("_dec"): the language table, and for a language the tables do not have, the English one.
	When tables cannot be loaded: dot in English, comma otherwise."""
	try:
		HdsLang = _hdsLang()
		if cod == "en" or cod not in HdsLang.LANGS:
			sep = HdsLang.EN.get("_dec")
		else:
			sep = HdsLang.incarca(cod).get("_dec")
		if sep and len(sep) <= 2:
			return _u(sep)
	except Exception:
		pass
	return u"." if cod == "en" else u","


# ---------------------------------------------------------------- patterns

def _tradu(msgid):
	try:
		try:
			import builtins
		except ImportError:
			import __builtin__ as builtins  # noqa: F401 (Python 2)
		f = getattr(builtins, "_", None)
		if f is None:
			return msgid
		return _u(f(msgid))
	except Exception:
		return msgid


def _bun(tipar):
	return isinstance(tipar, _text) and tipar.count(u"%s") == 1 and tipar.count(u"%") == 1


def tipar(msgid, cod=None):
	"""translated pattern ("%s°E", "%s° в. д."...), or the language fallback"""
	t = _tradu(msgid)
	if t != _u(msgid) and _bun(t):
		return t
	try:
		cod = cod or limba()
	except Exception:
		cod = LIMBA_IMPLICITA
	return (ROMANA if cod == LIMBA_IMPLICITA else INTERNATIONAL).get(msgid, u"%s")


def _pune(tipar_, numar_):
	return tipar_.replace(u"%s", numar_, 1)


# ---------------------------------------------------------------- numbers

def numar(x, zecimale=1, cod=None):
	"""x with `zecimale` decimals and language separator ("185.7" in English, "185,7"); sign remains, without "-0,0";
	u"" if x is not a number"""
	try:
		x = float(x)
		if x != x or x in (float("inf"), float("-inf")):
			return u""
		text = u"%.*f" % (max(0, int(zecimale)), x)
		if text.startswith(u"-") and float(text) == 0:
			text = text[1:]
		return text.replace(u".", separator(cod))
	except Exception:
		return u""


def _grade(x):
	try:
		x = float(x)
	except Exception:
		return None
	if x != x or x in (float("inf"), float("-inf")):
		return None
	return x


# ---------------------------------------------------------------- orbital position

def pozitie(grade, zecimale=1, cod=None):
	"""signed degrees (east +, west -) -> "19,2°E" / "5,0°V" (in English "5.0°W", in German "19,2°O"); direction based on
	the sign of the received value (0 and above = east), as before; u"" if not a number"""
	g = _grade(grade)
	if g is None:
		return u""
	return _pune(tipar(TIPAR_EST if g >= 0 else TIPAR_VEST, cod), numar(abs(g), zecimale, cod))


def pozitieOrbitala(orbital, cod=None):
	"""raw core position (tenths of a degree, 0..3599, west as 3600 - x): 192 -> "19,2°E", 3550 -> "5,0°V", 1800
	-> "180,0°E"; with whole digits, without rounding. u"" if not a position: each screen sets its own sign ("?"
	or blank)."""
	try:
		if isinstance(orbital, bool):
			return u""
		p = int(orbital)
		if p != orbital and not isinstance(orbital, (_text, bytes)):
			return u""
	except Exception:
		return u""
	if p < 0 or p > 3600:
		return u""
	p %= 3600
	vest = p > 1800
	z = 3600 - p if vest else p
	text = u"%d%s%d" % (z // 10, separator(cod), z % 10)
	return _pune(tipar(TIPAR_VEST if vest else TIPAR_EST, cod), text)


# ---------------------------------------------------------------- satellite names

# position from the beginning of the name in the satellite list: '19.2E Astra 1N/1P', '0.8W Thor 5/6/7', '177.0W C-band NSS 9'
_POZITIE_LA_INCEPUT = re.compile(u"^\\s*(\\d{1,3})(?:[.,](\\d))?\\s*" + GRAD + u"?\\s*([EeWw])(?:\\s*[-:]?\\s+|\\s*$)")
# a position elsewhere in the name ('Astra 19.2E', 'Astra 1N (19.2E)')
_POZITIE_IN_NUME = re.compile(u"(?:^|[\\s(])\\d{1,3}[.,]\\d\\s*" + GRAD + u"?\\s*[EeWw](?:$|[\\s)])")


def pozitieDinNume(nume):
	"""(raw position 0..3599 from the beginning of the name, rest of the name): '19.2E Astra 1N/1P' -> (192, 'Astra 1N/1P'),
	'0.8W Thor 5/6/7' -> (3592, 'Thor 5/6/7'); (None, name) when the name does not start with a position."""
	try:
		text = _u(nume or u"").strip()
		m = _POZITIE_LA_INCEPUT.match(text)
		if m is None:
			return None, text
		zecimi = int(m.group(1)) * 10 + int(m.group(2) or 0)
		if zecimi > 1800:
			return None, text
		vest = m.group(3) in u"Ww"
		return ((3600 - zecimi) % 3600 if vest else zecimi), text[m.end():].strip()
	except Exception:
		return None, u""


def numeSatelit(orbital, nume, cod=None):
	"""A human-readable satellite name, with the position in front, written like everywhere else: '19.2E Astra 1N/1P' -> '19,2°E
	Astra 1N/1P'. The position is the one from the name when the name starts with it: the satellite list shifts some C-band and Ka-band
	satellites by a tenth so they do not have the same position as regular ones ('177.0W C-band NSS 9' has position -1771), and people
	know them by name. A name that has the position elsewhere ('Astra 19.2E') remains as is; a name without a position gets the
	`orbital` position (raw, 0..3599); without a name, only the position. u"" when there is neither name nor position."""
	try:
		p, rest = pozitieDinNume(nume)
		if p is None and rest and _POZITIE_IN_NUME.search(rest):
			return rest
		text = pozitieOrbitala(orbital if p is None else p, cod)
		return (u"%s %s" % (text, rest)).strip()
	except Exception:
		try:
			return _u(nume or u"").strip()
		except Exception:
			return u""


# ---------------------------------------------------------------- location coordinates

def latitudine(grade, zecimale=2, cod=None):
	"""44.43 -> "44,43 N"; -33.925 -> "33,925 S" (with 3 decimals); u"" if not a number"""
	g = _grade(grade)
	if g is None:
		return u""
	return _pune(tipar(TIPAR_NORD if g >= 0 else TIPAR_SUD, cod), numar(abs(g), zecimale, cod))


def longitudine(grade, zecimale=2, cod=None):
	"""26.11 -> "26,11 E"; -18.424 -> "18,42 V" (in English "18.42 W", in German "26,11 O")"""
	g = _grade(grade)
	if g is None:
		return u""
	return _pune(tipar(TIPAR_LON_EST if g >= 0 else TIPAR_LON_VEST, cod), numar(abs(g), zecimale, cod))


def coordonate(lat, lon, zecimale=2, cod=None):
	""""44,43 N, 26,11 E" (in English "44.43 N, 26.11 E"); u"" if one is missing"""
	a, b = latitudine(lat, zecimale, cod), longitudine(lon, zecimale, cod)
	if not a or not b:
		return u""
	return u"%s, %s" % (a, b)


# ---------------------------------------------------------------- letters (selection lists and what the user writes)

def _curata(text):
	try:
		text = _u(text)
	except Exception:
		return u""
	for semn in (u"%s", GRAD, u" ", u" ", u" ", u" ", u".", u"\t"):
		text = text.replace(semn, u"")
	return text.upper()


def litera(msgid, cod=None):
	"""letter (or abbreviation) from the pattern: "%s°E" -> "E", "%s° в. д." -> "в. д.", without degree and edge spaces"""
	t = tipar(msgid, cod).replace(u"%s", u"", 1).replace(GRAD, u"")
	return t.strip(u"    ") or u"?"


def litereEstVest(cod=None):
	"""(east letter, west letter) of the menu language, for E / W lists in pages"""
	return litera(TIPAR_EST, cod), litera(TIPAR_VEST, cod)


def emisfera(text, cod=None):
	""""E" or "V" (saved codes) from what the user or page sends: E and V as before, W for west and menu language
	letters (O = east in German and Dutch, O = west in French, Spanish, Italian, and Portuguese, Ny =
	west in Hungarian...). E and V keep their old meaning: a language letter equal to them but with a different
	meaning (V = Czech east), changes nothing. None if not understood."""
	s = _curata(text)
	if not s:
		return None
	if s == u"E":
		return "E"
	if s in (u"V", u"W"):
		return "V"
	est, vest = litereEstVest(cod)
	if s == _curata(est):
		return "E"
	if s == _curata(vest):
		return "V"
	return None
