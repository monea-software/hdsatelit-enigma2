# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# pasi_decriptare_web.py: steps of TV channel decryption in the web interface (HdsWebControl), pair of
# live rows under the encrypted channel message on TV (Screens/HdsEcranNegru.py). Same rows, from the
# same function: Components/HdsPasiDecriptare.date_web, so no second logic.
#
# Route (common gate HdsJsonResource: local network, then ?token= or associated browser cookie): GET
#   /api/steps-decryption {result, started, ref, encrypted, decrypted, steps: [{t, text, type}]}
# "started" = setting "Show decryption steps" (config.usage.hds_pasi_decriptare, off by default); off: empty
# list. "ref" = the TV channel whose steps these are: TV page (player.js) shows them only when it is its channel,
# and the Access row in the panel only when the TV channel is encrypted. Access module responses only have the
# system, CAID, and time; readers, addresses, and ports do not reach here.
#
# THREAD: render_GET runs on thread enigma2 and reads only what the black screen tracker noted (no files, no
# network). The module imports nothing from enigma2 on load: PC tests provide their own module (P).

import re

MAX_RANDURI = 12
_CONTROL = re.compile(u"[\u0000-\u001f\u007f-\u009f\ud800-\udfff]")


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _p(P=None):
	if P is not None:
		return P
	from Components import HdsPasiDecriptare
	return HdsPasiDecriptare


def curat(text, n=200):
	"""Text for JSON: no control characters, truncated; page puts it only as text."""
	try:
		t = text if isinstance(text, str) else str(text)
	except Exception:
		return u""
	return _CONTROL.sub(u" ", t)[:n].strip()


def stare(P=None):
	"""GET /api/steps-decryption -> (cod, corp)."""
	d = _p(P).date_web() or {}
	corp = {"result": True, "pornit": bool(d.get("pornit")), "ref": curat(d.get("ref"), 512),
		"criptat": bool(d.get("criptat")), "decriptat": bool(d.get("decriptat")), "pasi": []}
	if not corp["pornit"]:
		corp["ref"] = u""
		return 200, corp
	for x in (d.get("pasi") or [])[:MAX_RANDURI]:
		corp["pasi"].append({"t": curat(x.get("t"), 16), "text": curat(x.get("text"), 240), "fel": curat(x.get("fel"), 24)})
	return 200, corp


def rute(baza, P=None):
	"""Resources under /api: {name: resource}. `baza` is HdsJsonResource from plugin.py."""

	class PasiResource(baza):
		def render_GET(self, request):
			try:
				cod, corp = stare(P=P)
				return self._raspunde(request, corp, cod)
			except Exception as eroare:
				print("[HdsWebControl] pasii decriptarii: %s" % eroare)
				return self._eroare(request, _t("Eroare pe receptor."), 500)

	return {b"steps-decryption": PasiResource()}
