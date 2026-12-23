# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only

"""Date with day and month names in menu language.

Image lacks glibc language data (recipe: IMAGE_LINGUAS = "") and calls setlocale nowhere, so time.strftime
gives %A, %a, %B, %b and %c in English in ANY language (tester JAKITAKI, menu in Polish, 0.7.3: "Tuesday, November"
in an external theme). Here names come from our catalogs (_), which already have them in all 31 languages: days
("Monday", "Mon") and full months (Romanian msgids "ianuarie" ... "decembrie", from HdsAfisajDate). Rest of format
passes unchanged through time.strftime. Without catalog or translation, text remains as before (English).

0.7.5: month written after day number ("%d %B") takes the form required by language there, like %B from glibc language
data (Polish "10 listopada", Russian "10 ноября", Czech "10. listopadu"); single ("%B %Y") or with %OB remains dictionary
form ("listopad 2026"). Until new texts are translated, dictionary form, as in 0.7.4.
"""

import re
from functools import lru_cache
import time


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: names are translated upon use."""
	return text


# tm_wday: 0 = luni
ZILE = (N_("Monday"), N_("Tuesday"), N_("Wednesday"), N_("Thursday"), N_("Friday"), N_("Saturday"), N_("Sunday"))
ZILE_SCURT = (N_("Mon"), N_("Tue"), N_("Wed"), N_("Thu"), N_("Fri"), N_("Sat"), N_("Sun"))
# tm_mon: 1 = ianuarie (same texts as in Components/HdsAfisajDate.py, translated in all languages)
LUNI = (N_("ianuarie"), N_("februarie"), N_("martie"), N_("aprilie"), N_("mai"), N_("iunie"), N_("iulie"),
	N_("august"), N_("septembrie"), N_("octombrie"), N_("noiembrie"), N_("decembrie"))
# TRANSLATORS: short month name in a date, as in "11 Nov" (strftime %b): the usual short form of your language
# (Polish "lis", German "Nov"). "May" here is the short form of the month May.
LUNI_SCURT = (N_("Jan"), N_("Feb"), N_("Mar"), N_("Apr"), N_("May"), N_("Jun"), N_("Jul"), N_("Aug"), N_("Sep"),
	N_("Oct"), N_("Nov"), N_("Dec"))
# TRANSLATORS: the month name as it stands right after the day number in a date ("10 November"), in the grammatical
# case your language uses there (Polish "listopada", Russian "ноября", Czech "listopadu", Greek "Νοεμβρίου", Finnish
# "marraskuuta"), without prepositions (Spanish "noviembre", not "de noviembre"). Most languages: the month name alone.
LUNI_DUPA_ZI = (N_("January (after the day number)"), N_("February (after the day number)"),
	N_("March (after the day number)"), N_("April (after the day number)"), N_("May (after the day number)"),
	N_("June (after the day number)"), N_("July (after the day number)"), N_("August (after the day number)"),
	N_("September (after the day number)"), N_("October (after the day number)"), N_("November (after the day number)"),
	N_("December (after the day number)"))
# English names of full months (what en.po gives for MONTHS): when short name is not translated yet, translated
# full name is used, if language is not English (full name in menu language is better than short one in English)
_LUNI_ENGLEZA = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
	"November", "December")
# glibc's %c in C language ("Tue Nov 11 14:30:00 2026"), with day before month, as in rest of image
FORMAT_C = "%a %d %b %Y %H:%M:%S"
_COD = re.compile(r"%([-_0^#]*)([0-9]*)([EO]?)(.)")


def _traducere(text):
	try:
		import builtins
		f = getattr(builtins, "_", None)
		return f(text) if f is not None else text
	except Exception:
		return text


def numeZi(t, scurt=False):
	"""Day name from time.struct_time, in menu language."""
	return _traducere((ZILE_SCURT if scurt else ZILE)[t.tm_wday])


def numeLuna(t, scurt=False, dupaZi=False):
	"""Month name from time.struct_time, in menu language. dupaZi: month stands after day number ("10 listopada")."""
	i = t.tm_mon - 1
	if dupaZi and not scurt:
		forma = _traducere(LUNI_DUPA_ZI[i])
		if forma and forma != LUNI_DUPA_ZI[i]:
			return forma
	lung = _traducere(LUNI[i])
	if lung == LUNI[i] and _traducere(ZILE[0]) == ZILE[0]:
		# no active catalog (even days are not translated): English, as before, not Romanian msgid
		lung = _LUNI_ENGLEZA[i]
	if not scurt:
		return lung
	s = _traducere(LUNI_SCURT[i])
	if s == LUNI_SCURT[i] and lung != _LUNI_ENGLEZA[i]:
		return lung
	return s


@lru_cache(maxsize=128)
def _coduriMemorate(format):
	return tuple(_COD.finditer(format))


def _coduriFormat(format):
	# Only small format analysis is kept, never the result or language.
	return _coduriMemorate(format) if len(format) <= 512 else _COD.finditer(format)


def dataText(format, t=None):
	"""time.strftime(format, t) with translated day and month names (%A %a %B %b %h %c). t: struct_time, seconds
	or None (now). Caret ^ (uppercase, "%^A") is kept; other codes pass unchanged through time.strftime."""
	if t is None:
		t = time.localtime()
	elif isinstance(t, (int, float)):
		t = time.localtime(t)
	# Code by code: translated names and text between codes do not pass through strftime (non-ASCII letters would depend
	# on LC_CTYPE and how Python is built); every other code ("%d", "%H"...) passes alone through time.strftime.
	parti = []
	poz = 0
	inainte = None  # previous code, for month written after day number
	for m in _coduriFormat(format):
		intre = format[poz:m.start()]
		parti.append(intre)
		poz = m.end()
		semne, cod = m.group(1), m.group(4)
		dupaZi = inainte in ("d", "e") and m.group(3) != "O" and not any(c.isalpha() for c in intre)
		inainte = cod
		if cod == "%":
			parti.append("%")
			continue
		if cod == "c":
			nume = dataText(FORMAT_C, t)
		elif cod == "A":
			nume = numeZi(t)
		elif cod == "a":
			nume = numeZi(t, True)
		elif cod == "B":
			nume = numeLuna(t, dupaZi=dupaZi)
		elif cod in ("b", "h"):
			nume = numeLuna(t, True)
		else:
			parti.append(time.strftime(m.group(0), t))
			continue
		parti.append(nume.upper() if "^" in semne else nume)
	parti.append(format[poz:])
	return "".join(parti)
