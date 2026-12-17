# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Inchiderea fara valoare livreaza None unui callback cu result obligatoriu."""
from types import FunctionType, MethodType


def argumente(callback, valori):
	if type(valori) is tuple and not valori:
		legat = type(callback) is MethodType
		functie = callback.__func__ if legat else callback
		if type(functie) is FunctionType:
			cod = functie.__code__
			inceput = int(legat)
			obligatorii = cod.co_argcount - len(functie.__defaults__ or ()) - inceput
			chei = cod.co_varnames[cod.co_argcount:cod.co_argcount + cod.co_kwonlyargcount]
			implicite = functie.__kwdefaults__ or {}
			if obligatorii == 1 and cod.co_varnames[inceput] in ("result", "answer", "choice", "retval", "raspuns") and all(n in implicite for n in chei):
				return (None,)
	return valori


def apeleaza(callback, valori):
	return callback(*argumente(callback, valori))
