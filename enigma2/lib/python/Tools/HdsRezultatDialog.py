# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Closing without value delivers None to every mandatory positional parameter of the callback.

A dialog closed with close() and no value (a probe, a plugin, any code path other than the
dialog's own keys) used to call a callback such as ales(da) with no arguments: TypeError in
Session.processDelayHds and enigma2 stopped (RPC1812A, Zgemma H8.2H SE, 18.12.2026). Such a call
can only fail, so each missing mandatory positional parameter receives None, which callbacks read
as "no" or "cancelled". Explicit values, callbacks that need nothing and callables that cannot be
inspected are passed through unchanged. This module never raises.
"""
import functools
from functools import partial
from types import FunctionType, MethodType

_GOL = getattr(functools, "Placeholder", None)


def _lipsa(callback):
	"""How many mandatory positional parameters stay empty when the callback gets no values (0 = unknown)."""
	legate = 0
	numite = set()
	# Unwrap bound methods, functools.partial and boundFunction (Tools/BoundFunction.py or a plugin copy).
	for _ in range(8):
		if type(callback) is MethodType:
			legate += 1
			callback = callback.__func__
		elif isinstance(callback, partial):
			# Python 3.14 placeholders are filled first by the call; leave such wrappers to the original call.
			if _GOL is not None and any(a is _GOL for a in callback.args):
				return 0
			legate += len(callback.args)
			numite.update(callback.keywords or ())
			callback = callback.func
		elif type(callback).__name__ == "boundFunction" and isinstance(getattr(callback, "args", None), tuple):
			legate += len(callback.args)
			numite.update(getattr(callback, "kwargs", None) or ())
			callback = callback.fnc
		else:
			break
	if type(callback) is not FunctionType:
		return 0
	cod = callback.__code__
	pozitionale = cod.co_varnames[:cod.co_argcount]
	obligatorii = cod.co_argcount - len(callback.__defaults__ or ())
	chei = cod.co_varnames[cod.co_argcount:cod.co_argcount + cod.co_kwonlyargcount]
	implicite = callback.__kwdefaults__ or {}
	if any(n not in implicite and n not in numite for n in chei):
		return 0
	# A free positional parameter already given by keyword would collide with a positional None.
	if any(n in numite for n in pozitionale[legate:]):
		return 0
	return max(0, obligatorii - legate)


def argumente(callback, valori):
	if type(valori) is tuple and not valori:
		try:
			lipsa = _lipsa(callback)
		except Exception:
			lipsa = 0
		if lipsa > 0:
			return (None,) * lipsa
	return valori


def apeleaza(callback, valori):
	return callback(*argumente(callback, valori))
