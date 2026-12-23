# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# captura_sigura.py: decoder guard for external captures (and the last saved picture). The barrier
# for screens with secrets has been removed (capture shows what is on the TV, as in
# support). Only the video driver guard remains, which hides nothing. Reading
# the frame from the decoder (grab without option or with -v) hits the video driver; as long as the decoder is not
# ready (interface just started, channel just changed, standby,
# no TV channel) capture is done only with the OSD (grab -o), and one with the channel image is done at most once every
# INTERVAL_VIDEO_S: frequent requests (external remote requests a capture after every key) receive the last picture, if
# it is newer than PASTRARE_S.
# - decision(): function without side effects, with all inputs given (tested on PC);
# - decide(): same, with current receiver state (interface startup, last started channel, standby);
# - hold() and dinPastrare(): last capture with the channel image.
# Nothing appears on the TV.

import os
import time

PAUZA_PORNIRE_S = 120    # after interface startup: decoder and video driver build their memory
PAUZA_ZAP_S = 5          # after channel startup: decoder starts
INTERVAL_VIDEO_S = 1.5   # at most one channel image capture this often
PASTRARE_S = 2.0         # how long the last picture is given to frequent requests
TIPURI_RADIO = ("2", "a", "A")   # service type from reference (third field, hex): radio


def pornireaProcesului(stat="/proc/self/stat", uptime="/proc/uptime", acum=None, tic=None):
	"""Monotonic clock from enigma2 process startup (interface), not from this file import: plugin.py imports
	it at first requested capture, which can come even an hour after startup. Field 22 from /proc/self/stat
	(starttime, in ticks from receiver startup) vs /proc/uptime; without them, current time (full pause)."""
	acum = time.monotonic() if acum is None else acum
	try:
		with open(stat, "rb") as f:
			text = f.read().decode("ascii", "replace")
		campuri = text[text.rindex(")") + 2:].split()   # program name can have spaces and parentheses
		tic = tic or os.sysconf("SC_CLK_TCK")
		pornit = int(campuri[19]) / float(tic)
		with open(uptime, "rb") as f:
			sus = float(f.read().split()[0])
		varsta = sus - pornit
		if varsta < 0:
			return acum
		return acum - varsta
	except Exception:
		return acum


_STARE = {"pornire": pornireaProcesului(), "zap": None, "ultima_video": 0.0, "pastrata": None, "ascult": False}


def _laEveniment(eveniment):
	try:
		from enigma import iPlayableService
		if eveniment == iPlayableService.evStart:
			_STARE["zap"] = time.monotonic()
			_STARE["pastrata"] = None
			_STARE["ultima_video"] = 0.0
	except Exception:
		pass


def asculta():
	"""once, at the first foreign capture: time of each started channel (navigation event evStart). The time of the
	previously started channel is unknown: it is calculated now (first capture with channel image after PAUZA_ZAP_S)."""
	if _STARE["ascult"]:
		return
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
		if nav is not None:
			nav.event.append(_laEveniment)
			_STARE["ascult"] = True
			if _STARE["zap"] is None:
				acum = time.monotonic()
				pornit = getattr(nav, "hdsServiciuPornitLa", None)
				# Navigation tracks service even before first capture.
				# A late import does not mean a new channel change.
				_STARE["zap"] = pornit if isinstance(pornit, (int, float)) and 0 <= pornit <= acum else acum
	except Exception:
		pass


def stareReceptor():
	"""(standby, TV channel started) now"""
	standby = False
	tv = False
	try:
		import Screens.Standby
		standby = Screens.Standby.inStandby is not None
	except Exception:
		pass
	try:
		import NavigationInstance
		ref = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
		if ref is not None:
			campuri = ref.toString().split(":")
			tv = not (len(campuri) > 2 and campuri[2] in TIPURI_RADIO)
	except Exception:
		pass
	return standby, tv


def hotarare(mod, acum, pornire, zap, standby, tv, ultima_video):
	"""-> (what, reason). what: "yes" (grab as requested), "osd" (display only: grab -o), "refuse" (mode=video when
	channel image cannot be taken now) or "open" (a capture with the channel image was made now INTERVAL_VIDEO_S:
	the last one is given, if any, otherwise it is refused). reason: an ASCII word for the response header."""
	if mod == "osd":
		return "da", ""
	motiv = ""
	if acum - pornire < PAUZA_PORNIRE_S:
		motiv = "pornire"
	elif standby:
		motiv = "standby"
	elif not tv:
		motiv = "fara-tv"
	elif zap is not None and 0 <= acum - zap < PAUZA_ZAP_S:
		motiv = "zap"
	if motiv:
		return ("refuz" if mod == "video" else "osd"), motiv
	if 0 <= acum - ultima_video < INTERVAL_VIDEO_S:
		return "des", "des"
	return "da", ""


def decide(mod, acum=None):
	asculta()
	acum = time.monotonic() if acum is None else acum
	standby, tv = stareReceptor()
	return hotarare(mod, acum, _STARE["pornire"], _STARE["zap"], standby, tv, _STARE["ultima_video"])


def incepeVideo(acum=None):
	"""a channel image capture starts now (interval is calculated from here)"""
	_STARE["ultima_video"] = time.monotonic() if acum is None else acum


def tine(cheie, date, tip, acum=None):
	_STARE["pastrata"] = (cheie, date, tip, time.monotonic() if acum is None else acum)


def dinPastrare(cheie, acum=None):
	"""(date, type) of the last capture with the channel image with the same parameters, newer than PASTRARE_S, or None"""
	p = _STARE["pastrata"]
	acum = time.monotonic() if acum is None else acum
	if p is None or p[0] != cheie or not (0 <= acum - p[3] <= PASTRARE_S):
		return None
	return p[1], p[2]
