# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# ecran_mirror_web.py: the page /ecran in 0.8.2, for the application HD Satelit Mirror. The page itself (ecran_web.py, osd_flux.py, ecran.js) is
# the one of 0.8.3, byte for byte; what 0.8.3 has in its other files, and the page needs, is here:
# - its texts, which the catalogs of 0.8.2 do not have (ecran-texte.jsonl, one line for a language, read only when the page is opened);
# - the page of the password in the language of the menu;
# - only the addresses of the application: the search for LG televisions comes with 0.8.3.
# Loaded by the first request for one of its addresses (rute_amanate.py): until then nothing of it is in memory.

import json
import os

from . import ecran_web
from . import plugin as P

TEXTE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ecran-texte.jsonl")
RUTE = (b"ecran-strat", b"ecran-trezeste")
_CITITE = {}                 # language: {Romanian text: translation}


def _limba():
	try:
		from Components.Language import language
		return (language.getLanguage() or "en").split("_")[0]
	except Exception:
		return "en"


def _texte(limba):
	if limba not in _CITITE:
		rez = {}
		try:
			with open(TEXTE, encoding="utf-8") as f:
				for rand in f:
					if rand.startswith('["%s",' % limba):
						rez = json.loads(rand)[1]
						break
		except (OSError, ValueError) as e:
			print("[ecran_mirror_web] textele: %r" % (e,))
		_CITITE[limba] = rez
	return _CITITE[limba]


def _t(text):
	limba = _limba()
	if limba == "ro":
		return text
	t = _texte(limba).get(text)
	if t:
		return t
	import builtins
	t = getattr(builtins, "_", lambda x: x)(text)
	return t if t != text else _texte("en").get(text, text)


def _pagina(request):
	corp = _pagina_083(request)
	if corp == P._PAGINA_ASOCIERE.encode("utf-8"):
		return P._traducePagina(P._PAGINA_ASOCIERE).encode("utf-8")
	return corp


ecran_web._t = _t
_pagina_083, ecran_web.pagina = ecran_web.pagina, _pagina


def rute(HdsJsonResource, resource, amanat):
	api, pagina = ecran_web.rute(HdsJsonResource, resource, amanat)
	return dict((nume, api[nume]) for nume in RUTE), pagina
