# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Small, bounded programme-poster cache shared by the TV interface and web guide."""
import threading
import time
from collections import OrderedDict

_lacat = threading.Lock()
_lucru = threading.Lock()
_cache = OrderedDict()
MAX_INTRARI = 60
VALABIL_S = 600


def activ():
	try:
		from Components.config import config
		return bool(config.usage.hds_postere.value)
	except (ImportError, AttributeError):
		return False


def cauta(info):
	"""Worker only. None means another lookup is busy; an empty dict is a cached miss."""
	if not activ() or not info or not info.get("titlu"):
		return {}
	from Components import HdsDespreFilm as D
	k = (info.get("titlu"), info.get("an"), D.limbaMeniului())
	with _lacat:
		c = _cache.get(k)
		if c and time.monotonic() - c[0] < VALABIL_S:
			_cache.move_to_end(k)
			return dict(c[1])
	if not _lucru.acquire(False):
		return None
	try:
		r = D.cauta(info, cheie="")
		f = r.get("fisa") or {} if r.get("stare") == "gata" else {}
		cale = D.aduAfis(f.get("afis_adresa")) if f.get("afis_adresa") else ""
		rez = {"cale": cale, "surse": " / ".join(f.get("surse") or []), "titlu": f.get("titlu") or ""} if cale else {}
		with _lacat:
			_cache[k] = (time.monotonic(), rez)
			_cache.move_to_end(k)
			while len(_cache) > MAX_INTRARI:
				_cache.popitem(last=False)
		return dict(rez)
	finally:
		_lucru.release()
