# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# traducere_hbbtv_web.py: local path through which the script in pages HbbTV (HdsNavigator/hds-hbbtv.js) requests
# translation of visible texts ("Translate HbbTV", Components/HdsTraducereTexte.py, instance "hbbtv").
#
#   POST /api/translation-hbbtv body (plain text, JSON): {"k": startup key, "t": [texts]}
#                               response: {"result": true, "t": [translation | 0 | null]}: text translation, 0 =
#                               original remains (already in your language, returned unchanged), null = still
#                               translating (requested again later); {"result": false, "oprit": true} when setting
#                               is off or no service is ready (script stops, page remains in original)
#
# GATEWAY (its own, not the panel's): browser HbbTV runs on the receiver, so the client is only 127.0.0.1; a HbbTV
# application is currently running and the sent key is its startup key (HdsHbbtvPornire.cheieTraducere: new at each
# startup, given to the page only on stdin, in config); "Translate HbbTV" setting on. At most MAX_TEXTE texts of
# at most MAX_TEXT characters, a body of at most MAX_CORP bytes, at most CERERI_PE_SECUNDA requests per second.
# Response has Access-Control-Allow-Origin: * (page is on the application domain; no cookies), request is "simple"
# (POST with plain text, no headers), so no preflight request; OPTIONS responds anyway.
#
# THREAD: render_POST runs on thread enigma2 (reactor); traduceri() only searches in memory and puts missing texts in
# the translator queue (HTTP request to the service leaves on its thread). The file imports nothing from enigma2
# on load: PC tests provide their modules.

import json
import time

MAX_CORP = 48 * 1024
MAX_TEXTE = 60
MAX_TEXT = 1500
CERERI_PE_SECUNDA = 8

_DEBIT = {"inceput": 0.0, "n": 0}


def _module(X=None, H=None):
	if X is None:
		from Components import HdsTraducereTexte as X
	if H is None:
		from Components import HdsHbbtvPornire as H
	return X, H


def _local(adresa):
	return adresa in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def debitBun(acum=None):
	"""at most CERERI_PE_SECUNDA requests in one second"""
	acum = time.monotonic() if acum is None else acum
	if acum - _DEBIT["inceput"] >= 1.0:
		_DEBIT["inceput"] = acum
		_DEBIT["n"] = 0
	_DEBIT["n"] += 1
	return _DEBIT["n"] <= CERERI_PE_SECUNDA


def raspunde(adresa, corp, X=None, H=None, acum=None):
	"""(HTTP code, dict) for a request: client address, body (bytes)"""
	if not _local(adresa):
		return 403, {"result": False, "message": "numai navigatorul receptorului"}
	if corp is None or len(corp) > MAX_CORP:
		return 413, {"result": False, "message": "corp prea mare"}
	if not debitBun(acum):
		return 429, {"result": False, "message": "prea multe cereri"}
	try:
		d = json.loads(corp.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		return 400, {"result": False, "message": "corp gresit"}
	if not isinstance(d, dict):
		return 400, {"result": False, "message": "corp gresit"}
	texte = d.get("t")
	cheie = d.get("k")
	if not isinstance(texte, list) or len(texte) > MAX_TEXTE or not all(isinstance(t, str) and len(t) <= MAX_TEXT
			for t in texte):
		return 400, {"result": False, "message": "texte gresite"}
	try:
		X, H = _module(X, H)
	except Exception:
		return 503, {"result": False, "oprit": True}
	buna = H.cheieTraducere()
	if not buna or not isinstance(cheie, str) or cheie != buna:
		return 403, {"result": False, "message": "cheie gresita"}
	if not X.poartaDeschisa("hbbtv"):
		return 200, {"result": False, "oprit": True}
	lista, stare = X.traduceri("hbbtv", texte)
	if stare == X.STARE_OPRIT:
		return 200, {"result": False, "oprit": True}
	rez = []
	for t, v in zip(texte, lista):
		if v is None:
			rez.append(None)
		elif v == t or not v:
			rez.append(0)
		else:
			rez.append(v)
	return 200, {"result": True, "t": rez}


def _adresaClient(request):
	try:
		a = request.getClientAddress()
		if a is not None and hasattr(a, "host"):
			return a.host
	except Exception:
		pass
	try:
		return request.getClientIP()
	except Exception:
		return None


def rute(resource):
	"""{name: resource under /api}; `resource` is twisted.web.resource"""

	class TraducereHbbtvResource(resource.Resource):
		isLeaf = True

		def _antete(self, request, cod):
			request.setResponseCode(cod)
			request.setHeader(b"content-type", b"application/json; charset=utf-8")
			request.setHeader(b"cache-control", b"no-store")
			request.setHeader(b"access-control-allow-origin", b"*")

		def render_OPTIONS(self, request):
			self._antete(request, 204)
			request.setHeader(b"access-control-allow-methods", b"POST")
			request.setHeader(b"access-control-allow-headers", b"content-type")
			request.setHeader(b"access-control-max-age", b"600")
			return b""

		def render_POST(self, request):
			try:
				corp = request.content.read(MAX_CORP + 1) if request.content is not None else b""
			except Exception:
				corp = None
			try:
				cod, d = raspunde(_adresaClient(request), corp)
			except Exception as e:
				print("[HdsWebControl] traducere HbbTV: %s" % e.__class__.__name__)
				cod, d = 500, {"result": False}
			self._antete(request, cod)
			return json.dumps(d, ensure_ascii=False).encode("utf-8", "replace")

		def render_GET(self, request):
			self._antete(request, 405)
			request.setHeader(b"allow", b"POST, OPTIONS")
			return b'{"result": false}'

	return {b"translation-hbbtv": TraducereHbbtvResource()}
