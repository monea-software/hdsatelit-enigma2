# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Short contract of the two converters still unknown in Cobalt."""
import re
from types import GetSetDescriptorType

NUME = frozenset(("FhromaExtra", "PinguServiceInfo"))
_TIP = re.compile(r"[A-Za-z][A-Za-z0-9_ -]{0,47}\Z")
_PRIVAT = re.compile(r"token|secret|password|passwd|parola|auth|key|url|http", re.I)


def descrie(nume, argument):
	if nume not in NUME:
		return ""
	if type(argument) is not str:
		argument = "tip complex"
	elif not argument:
		argument = "tip gol"
	elif not _TIP.fullmatch(argument) or _PRIVAT.search(argument):
		argument = "tip complex"
	return "%s[%s]" % (nume, argument)


def dinWidget(widget):
	"""Only XML attributes already read; at most four distinct contracts."""
	rezultat = []
	for child in widget:
		if child.tag == "convert":
			text = descrie(child.get("type"), (child.text or "").strip())
			if text and text not in rezultat:
				rezultat.append(text)
				if len(rezultat) == 4:
					break
	return rezultat


def dinStiva(stiva):
	"""Reads only the instance dictionary; does not call the converter code."""
	rezultat = []
	for unused in range(64):
		if stiva is None:
			break
		obiect = stiva.tb_frame.f_locals.get("self")
		clasa = type(obiect)
		# type.__getattribute__ also avoids metaclasses with custom accessors.
		nume = type.__getattribute__(clasa, "__name__")
		modul = type.__getattribute__(clasa, "__module__")
		if nume in NUME and modul == "Components.Converter." + nume:
			date = None
			for baza in type.__getattribute__(clasa, "__mro__"):
				descriptor = type.__getattribute__(baza, "__dict__").get("__dict__")
				if descriptor is not None:
					# A __dict__ property provided by the component is not called.
					if type(descriptor) is GetSetDescriptorType:
						date = descriptor.__get__(obiect, clasa)
					break
			if type(date) is dict and "converter_arguments" in date:
				text = descrie(nume, date["converter_arguments"])
				if text not in rezultat:
					rezultat.append(text)
					if len(rezultat) == 4:
						break
		stiva = stiva.tb_next
	return rezultat
