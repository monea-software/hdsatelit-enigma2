# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Old Python 2 names for plugins translated at load time (0.7.4, Components/HdsPython2Traducere.py).

The translator puts a single line in translated files that use one of the names here: from
    Components.HdsPython2Compat import * # HDSatelit: translated from Python 2
The name enters only those files; the Python of other plugins and the image remains untouched (nothing put
in builtins, no module changed).

What is here: what the translation does not fix (cmp, file, coerce, Python 2 integer division) and, as a fallback, names
that the translation usually changes (unicode, basestring, long, xrange ...), for places where it does not see them
(e.g., a name retrieved with getattr or put in a dictionary)."""
import functools
import io
import sys

__all__ = ['cmp', 'file', 'coerce', 'unicode', 'basestring', 'long', 'xrange', 'unichr', 'raw_input', 'reduce',
	'execfile', 'reload', 'intern', 'apply', 'buffer', 'hds_py2_div', 'hds_py2_idiv']


def cmp(a, b):
	"""cmp from Python 2: -1, 0 or 1"""
	return (a > b) - (a < b)


def file(name, mode='r', buffering=-1):
	"""file() from Python 2 = open(); text mode reading does not crash on bytes that are not UTF-8 (Python 2 read bytes)"""
	if 'b' in mode:
		return open(name, mode, buffering)
	return open(name, mode, buffering, encoding='utf-8', errors='surrogateescape')


def coerce(a, b):
	t = type(a + b)
	return t(a), t(b)


unicode = str
basestring = (str, bytes)
long = int
xrange = range
unichr = chr
raw_input = input
reduce = functools.reduce
intern = sys.intern


def apply(func, args=(), kwargs=None):
	return func(*args, **(kwargs or {}))


def buffer(obj, offset=0, size=None):
	m = memoryview(obj)
	return m[offset:] if size is None else m[offset:offset + size]


def execfile(filename, globals=None, locals=None):
	if globals is None:
		globals = sys._getframe(1).f_globals
	if locals is None:
		locals = globals
	with io.open(filename, 'rb') as f:
		cod = compile(f.read(), filename, 'exec')
	exec(cod, globals, locals)


def reload(module):
	import importlib
	return importlib.reload(module)


def _intreg(x):
	# bool is also int in Python 2 (True / 2 == 0)
	return isinstance(x, int)


def hds_py2_div(a, b):
	"""a / b as in Python 2: integer division (rounded down) when both are integers, otherwise normal
	division. The translator writes a / b like this only in files without `from __future__ import division`."""
	if _intreg(a) and _intreg(b):
		return a // b
	return a / b


def hds_py2_idiv(a, b):
	"""a /= b as in Python 2 (see hds_py2_div)"""
	if _intreg(a) and _intreg(b):
		a //= b
		return a
	a /= b
	return a
