# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Download subtitle sources, each a separate module with the same API, so a source can be removed quickly
# (delete the module and its name from SOURCES): only services with official API and app permission. ID, NAME,
#   ADDRESS name for screens and configured site address(accounts)
#   -> bool has what it needs to search search(movie, languages,
#   accounts, fingerprint) -> [result] download(result,
#   accounts) -> (bytes, filename, human message or "") verify(accounts) ->
#   message account or key status (for "Verify") A result: {"source", "id",
# "language" (canonical code: ron, eng, ...), "name", "downloads", "match" (by movie fingerprint), "deaf",
# "details", "fps" (fps of the copy the subtitle was made for, or None)}, plus what the source needs for download.
# Movie from a TV channel (tv.py)
# comes with "imdb" (tt0133093) and "tmdb" from Wikidata: sources search by ID first (EPG title is translated,
# ID is not), then, if nothing found, by title and year. A human
# issue (missing key, wrong account, quota reached) raises EroareSursa with its text.

import re

SURSE = ("opensubtitles", "subsro", "subdl")


class EroareSursa(Exception):
	"""A problem of a source, with the text for the user."""


def imdbBun(valoare):
	"""IMDb ID as "tt0133093", or "" if it does not have the right format."""
	v = (u"%s" % (valoare or u"")).strip()
	return v if re.match(r"^tt\d{5,10}$", v) else u""


def fpsDin(valoare):
	"""Frames per second given by a source ("23.976", 23.976, "25") -> number between 10 and 120, or None."""
	try:
		f = float(u"%s" % valoare)
	except (TypeError, ValueError):
		return None
	return f if 10.0 <= f <= 120.0 else None


def module():
	"""Source modules that exist, in the order from SURSE."""
	import importlib
	rez = []
	for nume in SURSE:
		try:
			rez.append(importlib.import_module(__name__ + "." + nume))
		except ImportError as e:
			print("[HdsSubtitrariInternet] sursa %s lipseste: %s" % (nume, e))
	return rez
