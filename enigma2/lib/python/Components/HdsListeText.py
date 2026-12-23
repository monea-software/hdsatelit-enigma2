# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Names from old lists: valid UTF8 remains, old bytes become CP1252/Latin1."""
import re

_VECHI = re.compile(r"[\udc80-\udcff]+")
_LATIN1 = {0xdc00 + n: n for n in range(128, 256)}


def _vechi(m):
	date = m.group().encode("utf-8", "surrogateescape")
	return date.decode("cp1252", "surrogateescape").translate(_LATIN1)


def text_lista(text):
	"""Text to display, without losing letters or surrogates in JSON and widgets.

	Only invalid UTF8 bytes are decoded, including in a mixed name.
	Undefined CP1252 bytes remain corresponding Latin1 characters.
	For rewriting without changes, the caller keeps raw data separately.
	"""
	# 0.7.7 (UIF): short path, same result: valid UTF-8 bytes (strict decoding works) and text without surrogates
	# (ASCII, or strict encoding works) have nothing to change, so the expression no longer traverses the entire text
	# (on a 2.2 MB lamedb 0.3-0.5 s on ARM, with Python lock held). Only old lists (CP1252 bytes) take the long path.
	if isinstance(text, bytes):
		try:
			return text.decode("utf-8")
		except UnicodeDecodeError:
			text = text.decode("utf-8", "surrogateescape")
	elif text.__class__ is str:   # a str subclass takes the old path, which returns a simple str
		if text.isascii():
			return text
		try:
			text.encode("utf-8")
			return text
		except UnicodeEncodeError:
			pass
	return _VECHI.sub(_vechi, text)


def decode_internet(data):
	"""Keep valid UTF-8 spans, including in otherwise legacy responses."""
	return text_lista(data).removeprefix("\ufeff")


# A UTF-8 continuation byte may have been displayed as Latin-1 or Windows punctuation.
# Match one code point at a time so an intact accent elsewhere cannot block a repair.
_WINDOWS = bytes(range(128, 160)).decode("cp1252", "ignore")
_PUNCT = dict(zip(map(ord, _WINDOWS), _WINDOWS.encode("cp1252")))
_CONT = r"[\x80-\xbf" + _WINDOWS + "]"
_MISREAD = re.compile(r"[\xc2-\xdf]" + _CONT + r"|[\xe0-\xef]" + _CONT + r"{2}|[\xf0-\xf4]" + _CONT + r"{3}")


def _restore_char(match):
	fragment = match.group()
	try:
		char = fragment.translate(_PUNCT).encode("latin-1").decode("utf-8")
	except UnicodeDecodeError:
		return fragment
	return char if ord(char) >= 160 and char != "\ufffd" else fragment


def repair_label(text):
	"""Only for display fields, after parsing HTML entities, XML or JSON escapes."""
	if text.isascii():
		return text
	for _ in range(2):
		fixed = _MISREAD.sub(_restore_char, text)
		if fixed == text:
			break
		text = fixed
	return text
