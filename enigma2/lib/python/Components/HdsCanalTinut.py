# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCanalTinut.py: the channel the human is watching, remembered so that after any interface restart the receiver
# starts on it (InfoBarGenerics.startupService, "last" choice: config.tv.lastservice).
#
# The TV list (ChannelSelection.zap -> saveChannel) remembers it by itself. Channels started for the human via
# another path remember it through tine_minte(ref): zap from web and phone apps (HdsWebControl
# plugin.zapReferinta), switch timer and switching for a recording (RecordTimer). As in the list:
#   - a TV channel: config.tv.lastservice;
#   - never a movie, an episode or a file (e_film): the last channel before it remains;
#   - a radio station: config.radio.lastservice (the last TV channel remains; with a separate radio list as in the
#     list, the station does not become the
# "last TV channel"). Zaps made by the image for itself (antenna return, checking on other transponders, scanning,
# collection, signal search, LNB tests) do NOT pass through here: the remembered channel remains the human's.
#
# On disk: element.save() changes only memory; /etc/enigma2/settings writes it enigma2 at clean exit (mytest.py) and
# menus (the watchdog beat writes at 10 s other changed settings, but leaves the channel as it is on disk:
# Components/config.py, CHEI_CANAL). So that the channel remains even after a shutdown without clean exit (watchdog restarting a blocked
# interface, receiver reboot, power), not all settings are rewritten, but only the channel, in its own small file
# (CALE_CANAL), written safely (.nou file, fsync, rename):
#   - only after the remembered channel has remained for SCRIERE_DUPA_S seconds (60) on screen: the clock resets on every
#     change (including from the list), so a series of fast zaps yields a single write, and only when the channel is different
#     from the one already written; a shutdown without clean exit earlier starts on the previous channel;
#   - before any requested reboot (Screens/Standby.TryQuitMainloop: update, /api/acceleration-restart, menu, memory reboot),
#     on the spot, regardless of how long the channel was on screen. The
# file contains the channel and its path in the list (bouquet), TV and radio, plus "base": the channel from settings
# at the moment of writing. On interface startup (la_pornire, from InfoBarGenerics, before the channel list is
# built and before the first zap) the small file wins only when it is newer than settings: its channel is different,
# and settings still has its base (so it hasn't been written after it). Without clock: at startup the receiver time
# may be wrong. The file imports nothing from enigma2 on load, so PC tests can use it with fakes.

import os
import sys
import threading

SCRIERE_DUPA_S = 60
# Writing from the clock (after 60 s on channel) runs on a thread (TJB, 15.11.2026): on busy flash (an update writing
# packets) fsync held the interface thread 21, 1 s (watchdog, SF8008 0.7.5, packet 2059). scrie_acum remains in place
# (requested reboot waits for the file on disk). False = still on the caller's thread (old tests).
FUNDAL = True
TIPURI_RADIO = (2, 10)      # DVB service type: radio, radio AAC
CALE_CANAL = "/etc/enigma2/hds-ultimul-canal"
CALE_SETARI = "/etc/enigma2/settings"
# Key from the small file -> element in config (section, name) and row in settings.
CHEI = (
	("tv", ("tv", "lastservice")),
	("tv_cale", ("tv", "lastroot")),
	("radio", ("radio", "lastservice")),
	("radio_cale", ("radio", "lastroot")),
)
# Channel/path pairs and their base (the channel from settings at write time).
PARTI = (("tv", "tv_cale", "baza_tv"), ("radio", "radio_cale", "baza_radio"))

_ceas = [None]
_scris = [None]             # What is currently in the small file (dict), found once.
_lacat = threading.Lock()   # one write at a time (thread from clock and scrie_acum)
_de_scris = [None]          # (text, row): last clock request, taken by the thread.
_fir = [None]
_pornireCitita = None


def _jurnal(text):
	print("[HdsCanalTinut] %s" % text)


def _config():
	m = sys.modules.get("Components.config")
	if m is None:
		from Components import config as m
	return m


def _element(c, sectiune, nume):
	return getattr(getattr(c, sectiune), nume)


def e_radio(ref):
	"""A DVB radio station (service type 2 or 10); streams and the rest: no."""
	try:
		return ref.type == 1 and ref.getData(0) in TIPURI_RADIO
	except Exception:
		return False


def e_film(ref):
	"""True for what is watched once and is not a channel: a movie or an episode (our relay, IPTV movies, a home server, a YouTube
	address), a show from the archive, a file or a recording. It is never remembered as the last channel: at the next start the
	address can be dead or its server not yet known, and the receiver stayed on an empty screen with an error (EMD2112A, Eduard
	21.12.2026 11:38). A satellite channel and a live stream: False."""
	try:
		cale = (ref.getPath() or "").replace("%3a", ":").replace("%3A", ":")
		if not cale:
			return False
		if cale.startswith("/"):
			return True
		jos = cale.lower()
		if not jos.startswith(("http://", "https://")):
			return False
		from Components import HdsIptvSurse
		if "127.0.0.1:%d/media/" % HdsIptvSurse.PORT in jos or ".googlevideo.com/" in jos:
			return True
		return not HdsIptvSurse.fluxInDirect(4097, cale)
	except Exception:
		return False


def tine_minte(ref):
	"""The `ref` channel (eServiceReference) started for the user outside the list: last channel, like a zap from
	the list (value + save(), in memory), then scheduled small file write. -> True when something changed."""
	try:
		if ref is None or not ref.valid() or e_film(ref):
			return False
		c = _config().config
		el = c.radio.lastservice if e_radio(ref) else c.tv.lastservice
		text = ref.toString()
		if el.value == text:
			return False
		el.value = text
		el.save()
		programeaza_scrierea()
		return True
	except Exception:
		_jurnal("tine minte: eroare")
		return False


# ---------------------------------------------------------------- files

def _citeste_perechi(cale):
	"""Small file (key=value per row) -> dict; None when missing or unreadable."""
	try:
		with open(cale, encoding="utf-8") as f:
			rez = {}
			for r in f:
				r = r.rstrip("\r\n")
				if "=" in r:
					k, v = r.split("=", 1)
					rez[k.strip()] = v.strip()
			return rez
	except (IOError, OSError, UnicodeDecodeError, ValueError):
		return None


def _din_setari():
	"""Channels (and paths) from the settings file on disk; "" for missing ones (factory value)."""
	rez = dict((k, "") for k, _e in CHEI)
	nume = dict(("config.%s.%s=" % e, k) for k, e in CHEI)
	try:
		with open(CALE_SETARI, encoding="utf-8") as f:
			for r in f:
				for inceput, k in nume.items():
					if r.startswith(inceput):
						rez[k] = r[len(inceput):].rstrip("\r\n")
	except (IOError, OSError, UnicodeDecodeError):
		return None
	return rez


def _acum():
	"""Channels and paths currently remembered (memory)."""
	c = _config().config
	return dict((k, _element(c, *e).value or "") for k, e in CHEI)


def _scrie_sigur(cale, text):
	nou = cale + ".nou"
	with open(nou, "w", encoding="utf-8") as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)   # Atomic rename, over the old file.
	try:
		d = os.open(os.path.dirname(cale) or ".", os.O_RDONLY)
		try:
			os.fsync(d)
		finally:
			os.close(d)
	except (OSError, AttributeError):
		pass


def _cerere():
	"""(text, row) for the small file when the remembered channel (or path) is different from the written one, otherwise None."""
	acum = _acum()
	if _scris[0] is None:
		_scris[0] = _citeste_perechi(CALE_CANAL) or {}
		if not _scris[0]:
			# Without a small file: what is in settings is up to date until the first change.
			_scris[0] = _din_setari() or {}
	if all(_scris[0].get(k, "") == v for k, v in acum.items()):
		return None
	baza = _din_setari() or {}
	rand = dict(acum)
	rand["baza_tv"] = baza.get("tv", "")
	rand["baza_radio"] = baza.get("radio", "")
	return ("".join("%s=%s\n" % (k, rand[k]) for k in
		("tv", "tv_cale", "radio", "radio_cale", "baza_tv", "baza_radio")), rand)


def _scrie_cererile():
	"""On thread: writes the last clock request, as long as more keep coming (a new request during writing replaces the old one)."""
	while True:
		with _lacat:
			cerere, _de_scris[0] = _de_scris[0], None
			if cerere is None:
				_fir[0] = None
				return
			try:
				_scrie_sigur(CALE_CANAL, cerere[0])
				_scris[0] = cerere[1]
			except Exception:
				_jurnal("scrierea: eroare")


def scrie_daca_s_a_schimbat(fundal=False):
	"""Small file written when the remembered channel (or path) is different from the one inside it. -> True on write (with background and BACKGROUND:
	write started on thread). Without background (scrie_acum) it waits for the thread first, then writes on the spot."""
	try:
		if fundal and FUNDAL:
			cerere = _cerere()
			if cerere is None:
				return False
			with _lacat:
				_de_scris[0] = cerere
				if _fir[0] is None:
					t = threading.Thread(target=_scrie_cererile, name="HdsCanalTinut")
					t.daemon = True
					_fir[0] = t
					t.start()
			return True
		with _lacat:
			_de_scris[0] = None
			cerere = _cerere()
			if cerere is None:
				return False
			_scrie_sigur(CALE_CANAL, cerere[0])
			_scris[0] = cerere[1]
			return True
	except Exception:
		_jurnal("scrierea: eroare")
		return False


def _scrie_din_ceas():
	scrie_daca_s_a_schimbat(fundal=True)


def programeaza_scrierea():
	"""Writing the small file after SCRIERE_DUPA_S seconds from the last change (the clock resets on every zap, so the
	channel has remained at least that long on screen)."""
	try:
		if _ceas[0] is None:
			from enigma import eTimer
			t = eTimer()
			t.callback.append(_scrie_din_ceas)
			_ceas[0] = t
		_ceas[0].start(SCRIERE_DUPA_S * 1000, True)
	except Exception:
		_jurnal("scrierea programata: eroare")


def scrie_acum():
	"""Before a requested reboot (TryQuitMainloop): small file up to date, immediately (settings is written by enigma2 on exit)."""
	try:
		if _ceas[0] is not None:
			_ceas[0].stop()
	except Exception:
		pass
	# GTV1812A: a requested exit is clean; the mark of the channel being started goes away, so an exit that then hangs
	# (watchdog, code 143) does not get the channel skipped at the next start (Components/HdsCanalBlocat.py)
	try:
		from Components.HdsCanalBlocat import iesireCeruta
		iesireCeruta()
	except Exception:
		_jurnal("semnul canalului in pornire: eroare")
	return scrie_daca_s_a_schimbat()


def la_pornire():
	"""At interface startup, before the channel list is built and before the first zap: channel (and its path) from the
	small file, when it is newer than the one in settings. -> list of parts taken from the small file ("tv", "radio")."""
	global _pornireCitita
	try:
		c = _config().config
	except Exception:
		_jurnal("pornire: eroare")
		return []
	if (_pornireCitita is not None and _pornireCitita[0] is c and
			_pornireCitita[1] == CALE_CANAL):
		return list(_pornireCitita[2])
	luate = []
	try:
		mic = _citeste_perechi(CALE_CANAL)
		if not mic:
			_pornireCitita = (c, CALE_CANAL, ())
			return luate
		for canal, cale, baza in PARTI:
			el = _element(c, *dict(CHEI)[canal])
			din_setari = el.value or ""
			nou = mic.get(canal, "")
			if not nou or nou == din_setari or mic.get(baza, "") != din_setari:
				continue
			el.value = nou
			el.save()
			if mic.get(cale):
				ec = _element(c, *dict(CHEI)[cale])
				ec.value = mic[cale]
				ec.save()
			luate.append(canal)
			_jurnal("pornire: %s din copia ultimului canal" % canal)
		_scris[0] = mic
		_pornireCitita = (c, CALE_CANAL, tuple(luate))
	except Exception:
		_jurnal("pornire: eroare")
	return luate
