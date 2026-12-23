# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSageti.py - what the UP and DOWN arrows do while watching (without any menu open), following the "Up and down arrows while watching"
# setting (config.usage.hds_sageata_sus, Settings > Personalization and /settings on web).
#
# A single rule for the TV bar (Screens/InfoBarGenerics.py, InfoBarChannelSelection.switchChannelUp/Down) and
# for the radio screen (Screens/HdsEcranRadio.py, listaSus/listaJos), so the two do not contradict each other.
# Each arrow does "current" (current mode list), "radio" (radio list), "tv" (TV list), "zap" (UP next, DOWN
# previous) or "zap_invers" (UP previous channel, DOWN next). Old setting values keep their meaning.

# setting value -> (UP action, DOWN action)
SAGETI = {
	"current": ("current", "current"),
	"radio": ("radio", "tv"),        # UP radio list, DOWN TV list (default until 0.6.19)
	"tv_radio": ("tv", "radio"),
	"tv": ("tv", "tv"),
	"radio_radio": ("radio", "radio"),
	"zap": ("zap", "zap"),
	"zap_invers": ("zap_invers", "zap_invers"),
}
IMPLICIT = "current"


def ce_face(valoare, sus):
	"""Arrow action (sus=True: UP, otherwise DOWN): "current", "radio", "tv", "zap" or "zap_invers".
	Unknown value (settings from future version, corrupted file) behaves as default."""
	return SAGETI.get(valoare, SAGETI[IMPLICIT])[0 if sus else 1]


def cursor_pe_canal():
	"""CUR6 (tamiciav7, LinuxSat 164122 #971593): list opened with UP/DOWN has cursor on the active channel,
	per config.usage.hds_sageata_cursor (Not factory: cursor one row above or below, as before)."""
	try:
		from Components.config import config
		return bool(config.usage.hds_sageata_cursor.value)
	except Exception:
		return False


def sageata(sus):
	"""Current arrow action, per config.usage.hds_sageata_sus."""
	try:
		from Components.config import config
		valoare = config.usage.hds_sageata_sus.value
	except Exception:
		valoare = IMPLICIT
	return ce_face(valoare, sus)


def stanga_dreapta_pe_flux(tasta, actiune, alegere, flux_in_direct, derulare_activa):
	"""LRI9 (Schpountz, DM920, 0.7.8): LEFT or RIGHT while watching a live internet stream (IPTV 4097/5001/5002 from
	lists or bouquets). Seek map (InfobarSeekActions, KEY_LEFT/KEY_RIGHT = seekBack/seekFwd) is enabled on any seekable
	service, including live streams, and intercepted arrows before channel change. Returns "zapUp" (LEFT) or "zapDown"
	(RIGHT) when arrows should change channel like on satellite, otherwise None (key proceeds as before). Only when:
	key has standard function (user-defined action remains theirs), "Left and right while watching" setting is not "volume"
	(volume has its own map), stream is live and playing normally (movies, archive, pause and seek enabled remain
	on seek) and seek map is enabled (otherwise InfobarChannelSelection changes channel anyway)."""
	if tasta not in ("left", "right") or actiune != "default" or alegere == "volum":
		return None
	if not flux_in_direct or not derulare_activa:
		return None
	return "zapUp" if tasta == "left" else "zapDown"
