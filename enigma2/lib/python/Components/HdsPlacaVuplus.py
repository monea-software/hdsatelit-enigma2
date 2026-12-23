# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# HdsPlacaVuplus.py: hardware workarounds for the Vu+ Duo 4K Lite board (BCM7252S, same board as GigaBlue UHD Quad 4K
# Pro, platform-util drivers), taken as an idea from the manufacturer's image and written here:
# - the list of video modes from the driver (videomode_choices) is wrong: we use the board's fixed list (MODURI_DUO4KLITE);
# - a new video mode is not applied on the first write: after one second a different mode is written, and after another,
#   the chosen mode (Components/VideoOutput.py, VideoOutput.writeMode).
# The board is recognized by /proc/stb/info/vumodel, written at startup by vuplus-ddbootup: "vuduo4klite"
# (OE-Alliance layer) or "duo4klite" (manufacturer's image). Without a test device: to be confirmed by a tester.
import os

NUME_DUO4KLITE = ("vuduo4klite", "duo4klite")
MODURI_DUO4KLITE = ("480p", "480i", "576p", "576i", "720p50", "720p", "1080i50", "1080i", "1080p50", "1080p",
	"2160p50", "2160p")
PAUZA_MS = 1000


def _citeste(cale):
	try:
		with open(cale, "r", encoding="ascii", errors="replace") as f:
			return f.read(64).strip().lower()
	except OSError:
		return ""


def caleInfo(radacinaVideo):
	"""the /proc/stb/info folder next to /proc/stb/video (radacinaVideo ends with /proc/stb/video/; tests yield a different folder)"""
	return os.path.join(os.path.dirname(os.path.normpath(radacinaVideo)), "info")


def esteDuo4kLite(dosarInfo="/proc/stb/info"):
	return _citeste(os.path.join(dosarInfo, "vumodel")) in NUME_DUO4KLITE


def modIntermediar(mod):
	"""an SD mode different from the chosen one, written before it so the driver sees a change"""
	return "480p" if (mod or "").startswith("576") else "576p"
