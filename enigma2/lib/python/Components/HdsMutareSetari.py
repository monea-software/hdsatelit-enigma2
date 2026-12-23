# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Moving settings saved under an old key to the new key, without losing the value. Only in the HDSatelit image.

The settings of the access module's stream relay (Components/UsageConfig.py, config.usage and config.misc) now have
the names acces_streamrelay_url, acces_streamrelay_port and acces_streamrelay_delay. A value saved in
/etc/enigma2/settings under the previous name (different letter prefix, same ending: _streamrelay_url / _port / _delay)
moves at the first start to the new key, if it does not already have a saved value; the old key is removed, so it no longer
appears in the file at the next settings save. Old keys are recognized by their shape (TIPAR_RELEU), without writing
their names.

How enigma2 keeps unknown keys (Components/config.py): settings are read at config.py loading, and a key that does not
have an element (yet) remains in its subsection's content.stored_values and is written back at every save. The move
works there: it puts the value in stored_values at the new key (so an element defined again later picks it up, as
InitUsageConfig does) and in the already defined element, then removes the old key. It can be called any number of times:
the second time it finds nothing to move. The module imports nothing from enigma2 (it is tested on PC)."""
import re

# a relay key: a lowercase letter prefix, then _streamrelay_ and the value type
TIPAR_RELEU = re.compile(r"^([a-z]+)_streamrelay_(url|port|delay)$")
PREFIX_NOU = "acces"


def cheie_noua(cheie):
	"""The new key for an old relay key, or None (the key is not a relay one or is already the new one)."""
	m = TIPAR_RELEU.match(cheie or "")
	if not m or m.group(1) == PREFIX_NOU:
		return None
	return "%s_streamrelay_%s" % (PREFIX_NOU, m.group(2))


def muta_releul(subsectiune):
	"""For a subsection (config.usage, config.misc): moves values saved under old relay keys to new keys.
	Returns [(old key, new key, "moved" | "new key remains")]."""
	continut = subsectiune.content
	salvate = continut.stored_values
	rez = []
	for veche in sorted(k for k in list(salvate) if cheie_noua(k)):
		noua = cheie_noua(veche)
		valoare = salvate.pop(veche)
		element = continut.items.get(noua)
		are_noua = salvate.get(noua) is not None or (element is not None and element.saved_value is not None)
		if are_noua or isinstance(valoare, dict) or valoare is None:
			rez.append((veche, noua, "ramane cea noua"))
			continue
		salvate[noua] = valoare
		if element is not None:
			element.saved_value = valoare
			element.load()
		rez.append((veche, noua, "mutat"))
	return rez


def muta_releul_peste_tot(config, jurnal=None):
	"""muta_releul on config.usage and config.misc (those that exist); each move is written in the log
	(only key names, not values)."""
	rez = []
	for nume in ("usage", "misc"):
		if nume not in config.content.items:
			continue
		for veche, noua, ce in muta_releul(getattr(config, nume)):
			rez.append(("config.%s.%s" % (nume, veche), "config.%s.%s" % (nume, noua), ce))
	if jurnal is not None:
		for veche, noua, ce in rez:
			jurnal("%s -> %s: %s" % (veche, noua, ce))
	return rez
