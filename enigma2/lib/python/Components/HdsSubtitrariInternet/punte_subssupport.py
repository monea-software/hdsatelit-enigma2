# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# punte_subssupport.py (SSP0912A, 0.8.0): keys from Menu > Settings > Sound and subtitles > Download subtitles also end up
# in the SubsSupport plugin (enigma2-plugin-extensions-subssupport 2.0.0), which reads its keys from its own settings
# (config.plugins.subtitlesSupport.search.*), not from the image account.
#
# When: after each account write (conturi.Conturi.scrie, so also from web) and at startup, after loading plugins
# (mytest.py), plus a repeat after 30 s (plugin settings can appear late). How: through the
# enigma2 config in process (not through the settings file, which is lost on save), then save(). Rule: a plugin
# setting is filled only if it is empty or if its value is still the one we set last time (trace: only HMAC fingerprints
# in subtitrari-punte.json, not the values). What the user wrote directly in the plugin remains. 0.8.0 (repaired 09.12):
# at startup, opensubtitles_com / subdl_com sections do NOT exist yet (SubsSupport makes them only at the first search, when
# it builds E2SubsSeeker). Then the keys are written in stored_values of the nearest section that exists (enigma2 takes
# them itself when the setting is created, Components/config.py), with the same rules, then config.save(). Keys are not
# written to the log: only the number of settings applied.

import hashlib
import hmac
import json
import os

CALE_URMA = "/etc/enigma2/hdsatelit/subtitrari-punte.json"

# (field from the image account, path of the setting in config.plugins.subtitlesSupport)
LEGATURI = (
	("os_utilizator", ("search", "opensubtitles_com", "OpenSubtitles_username")),
	("os_parola", ("search", "opensubtitles_com", "OpenSubtitles_password")),
	("os_cheie_aplicatie", ("search", "opensubtitles_com", "OpenSubtitles_API_KEY")),
	("subdl_cheie", ("search", "subdl_com", "Subdl_API_KEY")),
)


def _amprenta(camp, valoare, identitate):
	return hmac.new(("hds-punte-subs-" + identitate).encode("utf-8"), (camp + "=" + valoare).encode("utf-8"),
		hashlib.sha256).hexdigest()[:24]


def _urma(cale):
	try:
		with open(cale, "r", encoding="utf-8") as f:
			d = json.load(f)
		return d if isinstance(d, dict) else {}
	except (OSError, IOError, ValueError):
		return {}


def _scrieUrma(cale, urma):
	try:
		d = os.path.dirname(cale)
		if d and not os.path.isdir(d):
			os.makedirs(d)
		nou = cale + ".nou"
		with open(nou, "w", encoding="utf-8") as f:
			json.dump(urma, f, sort_keys=True)
		os.replace(nou, cale)
	except (OSError, IOError):
		pass


def _element(radacina, drum):
	"""config.plugins.subtitlesSupport.<path> or None if the plugin has not created its settings."""
	try:
		x = radacina.plugins.subtitlesSupport
		for nume in drum:
			x = getattr(x, nume)
		return x if hasattr(x, "value") else None
	except (AttributeError, KeyError, TypeError):
		return None


PLUGIN = "/usr/lib/enigma2/python/Plugins/Extensions/SubsSupport"


def _stocat(config, drum, instalat):
	"""Section missing: (dict from stored_values, key) where enigma2 will find the value when the setting is created, or None. Does
	not invent settings for a plugin that is not installed."""
	try:
		x = config.plugins
		d = None
		for nume in ("subtitlesSupport",) + tuple(drum[:-1]):
			if d is None:
				copil = getattr(x, nume, None)
				if copil is not None and hasattr(copil, "content"):
					x = copil
					continue
				if x is config.plugins and not instalat:
					return None
				d = x.content.stored_values
			if not isinstance(d.get(nume), dict):
				if nume in d:
					return None
				d[nume] = {}
			d = d[nume]
		if d is None:
			d = x.content.stored_values
		return d, drum[-1]
	except (AttributeError, KeyError, TypeError):
		return None


def sincronizeaza(date=None, config=None, cale_urma=CALE_URMA, conturi=None, identitate=None, instalat=None):
	"""Puts the image account keys into the SubsSupport settings. -> number of settings set (0 if there was nothing to do).
	Never raises an error: without SubsSupport or without keys it does nothing."""
	try:
		if config is None:
			from Components.config import config
		if date is None:
			from .conturi import Conturi
			date = (conturi or Conturi()).citeste()
		if not date:
			return 0
		if identitate is None:
			from .conturi import identitateAparat
			identitate = identitateAparat()
		if instalat is None:
			instalat = os.path.isdir(PLUGIN)
		urma = _urma(cale_urma)
		puse = 0
		for camp, drum in LEGATURI:
			nou = date.get(camp)
			el = _element(config, drum)
			stocat = None
			if nou and el is None:
				stocat = _stocat(config, drum, instalat)
			if not nou or (el is None and stocat is None):
				continue
			if el is None:
				valoare = stocat[0].get(stocat[1])
				acum = valoare if isinstance(valoare, str) else ""
			else:
				acum = el.value if isinstance(el.value, str) else ""
			if acum == nou:
				urma[camp] = _amprenta(camp, nou, identitate)
				continue
			if acum and urma.get(camp) != _amprenta(camp, acum, identitate):
				continue		# the user's, put directly in the plugin: not overwritten
			if el is None:
				stocat[0][stocat[1]] = nou
			else:
				el.value = nou
				try:
					el.save()
				except Exception:
					pass
			urma[camp] = _amprenta(camp, nou, identitate)
			puse += 1
		if puse:
			try:
				config.save()
			except Exception:
				pass
			print("[HdsSubtitrariInternet] SubsSupport: %d setari completate din contul imaginii" % puse)
		_scrieUrma(cale_urma, urma)
		return puse
	except Exception as e:
		print("[HdsSubtitrariInternet] puntea SubsSupport: %s" % e.__class__.__name__)
		return 0
