# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPlural.py: translated plurals (ngettext) of the image, with formatting that works even when the chosen form does not have the number.
#
# In Romanian, the singular is written with letters, not with a digit: "O intrare nouă pentru tine", "un canal", "o oră" (msgstr[0]
# from po/ro.po, without %d), and the plural without "de": "2 intrări", "20 intrări", "101 canale". The code writes everywhere
# ngettext(unu, multe, n) % n (or % (n, alt_text)); with a form without %d, "un canal" % 1 would crash ("not all arguments converted").
# That is why ngettext here returns a Forma: a text (str) whose % removes the number from the arguments when the chosen form does
# not have it (the number is the argument of the first %d in msgid_plural), the rest of the arguments remaining in their place.
#
# Translation: enigma2 installs only _ (Components/Language.py), which is the method of the translation object, so its
# ngettext is taken from there (the forms from the language's Plural-Forms). Untranslated (or on PC): n == 1 -> msgid, otherwise
# msgid_plural, meaning the Romanian rule without "de" (msgids are in Romanian).
#
# The file imports nothing from enigma2: it is used by all ngettext wrappers of the modules (HdsImportSurse,
# HdsIndexCanale, HdsListeCabluTerestru, HdsModSigur, UsageConfig, Hds/DabT2/language) and PC tests.

import re

# a % format specifier (named or not); "%%" is counted separately
SPECIFICATOR = re.compile(r"%(?:\([^)]*\))?[#0\- +]*(?:\*|\d+)?(?:\.(?:\*|\d+))?[hlL]?[diouxXeEfFgGcrsa%]")


def specificatori(text):
	"""Text format specifiers, excluding "%%", in order (e.g., ["%s", "%d"])."""
	return [s for s in SPECIFICATOR.findall(text or "") if s != "%%"]


def formateaza(text, model, argumente):
	"""text % arguments; when text has one fewer specifier than the model (msgid_plural) and is missing %d, the number
	(the argument of the model's first %d) is removed from the arguments."""
	if not isinstance(argumente, tuple):
		argumente = (argumente,)
	st, sm = specificatori(text), specificatori(model)
	if len(st) == len(sm) - 1 and "%d" in sm and "%d" not in st:
		k = sm.index("%d")
		argumente = argumente[:k] + argumente[k + 1:]
	return text % argumente


class Forma(str):
	"""The chosen plural form (a regular text), with % that works even without a number in the form for 1."""

	def __new__(cls, text, model):
		o = str.__new__(cls, text)
		o.model = model
		return o

	def __mod__(self, argumente):
		return formateaza(str(self), self.model, argumente)


def _traducere():
	try:
		import builtins
		return getattr(builtins.__dict__.get("_"), "__self__", None)
	except Exception:
		return None


def ngettext(unu, multe, n):
	"""Plural translated as Form (see above). Untranslated: one for n == 1, otherwise many (without "de")."""
	rez = None
	try:
		traducere = _traducere()
		f = getattr(traducere, "ngettext", None)
		if f is not None:
			rez = f(unu, multe, n)
			# Some catalogs have the numbered text only as a simple entry (e.g. seconds
			# in Arabic). ngettext looks up only the keys (msgid, index). gettext(one)
			# can return the singular of a real plural, so we request the simple key.
			if rez == (unu if n == 1 else multe):
				simplu = getattr(traducere, "_catalog", {}).get(unu)
				if simplu and specificatori(simplu) == specificatori(multe):
					rez = simplu
	except Exception:
		rez = None
	if not isinstance(rez, str) or not rez:
		rez = unu if n == 1 else multe
	return Forma(rez, multe)


def forma(text, multe):
	"""A plural text taken from elsewhere (e.g., from the language catalog), as Form."""
	return Forma(text, multe) if text is not None else None
