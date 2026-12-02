# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Official account pages in the receiver browser, sharing its existing YouTube profile.

No account file is read and no browser session is exported to the web control.
The native Google Data API connection remains a separate method.
"""
import re

PAGINI = {
	"account": "https://www.youtube.com/tv",
	"home": "https://www.youtube.com/",
	"subscriptions": "https://www.youtube.com/feed/subscriptions",
	"playlists": "https://www.youtube.com/feed/playlists",
	"history": "https://www.youtube.com/feed/history",
	"watch-later": "https://www.youtube.com/playlist?list=WL",
	"disconnect": "https://www.youtube.com/logout",
}


def adresa(action, video=""):
	if action == "video" and re.fullmatch(r"[A-Za-z0-9_-]{11}", video or ""):
		return "https://www.youtube.com/watch?v=" + video
	if action not in PAGINI or video:
		raise ValueError("youtube page action")
	return PAGINI[action]


def aplicatie(action, video="", normalizer=None):
	if normalizer is None:
		from Components.HdsAplicatii import scurtaturaBuna
		normalizer = scurtaturaBuna
	# Keep the application ID stable: changing it would silently create a second account profile.
	app = dict(id="youtube", titlu="YouTube", descriere="YouTube", url=adresa(action, video),
		agent="tv" if action == "account" else "", adaos="SMART-TV" if action == "account" else "",
		script="", taste="tv" if action == "account" else "pagina", motor="wpe", culoare="#C4302B")
	return normalizer(app)


def deschide(session, action="account", video=""):
	from Plugins.Extensions.HdsNavigator.ecrane import HdsNavigatorEcran
	from Plugins.Extensions.HdsNavigator import lansator as L
	app = aplicatie(action, video)
	if not app:
		raise RuntimeError("youtube browser unavailable")
	session.open(HdsNavigatorEcran, L.MOD_APLICATIE, app["url"], None, app)
