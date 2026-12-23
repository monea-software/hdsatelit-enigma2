# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# portal_web.py: HbbTV status of the running channel, in the web interface (HdsWebControl).
#
# Web pair for the PORTAL key in the bar (Components/HdsPortal.py): same status and message shown by the TV over
# the extension list. The panel ("Now on receiver") shows it on the "HbbTV" row: the short value, and below it,
# smaller, the full message (also visible on the phone).
#
# Routes (common gateway of HdsJsonResource: local network, then ?token= or associated browser cookie): GET
#   /api/portal {"result", "active", "status": yes|no|nu_stiu|fara_dvb|fara_canal, "hbbtv": true|false|null,
#                       "short", "text", "ref"}
# Read-only: nothing to change, so no POST. The PORTAL key is not on the remote control drawn in the panel; via API
# it is sent like any key (/api/remotecontrol?command=150, KEY_WWW), and its status is the row above.
#
# THREAD: render_GET runs on thread enigma2; the request only reads the track base memory (one row), under
# a millisecond. The file imports nothing from enigma2 on load: PC tests provide their module (Po).


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _po(Po=None):
	if Po is not None:
		return Po
	from Components import HdsPortal
	return HdsPortal


def stare(Po=None, nav=None):
	"""For GET /api/portal."""
	Po = _po(Po)
	st, hb = Po.stare_hbbtv(nav)
	ref = ""
	if st != Po.STARE_FARA_CANAL:
		ref = Po.serviciul(nav)[2]
	return {
		"result": True,
		"activ": st != Po.STARE_FARA_CANAL,
		"stare": st,
		"hbbtv": hb,
		"scurt": Po.text_scurt(st),
		"text": Po.text(st),
		"ref": ref,
	}


def rute(baza, resource=None, Po=None, nav=None):
	"""Resources under /api: {name: resource}. `baza` is HdsJsonResource from plugin.py; `resource` (twisted) is not
	needed: there is no page, the row stays in the panel."""

	class StareResource(baza):
		"""GET /api/portal: read-only."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(Po, nav))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	return {b"portal": StareResource()}
