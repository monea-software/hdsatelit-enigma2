# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""PRP2112A (Eduard 21.12.2026 12:06: the same window "a Gemini model reached its daily limit" three times in a day): the
limit of a service is told once for each quota period, for translation, speech and voice together, also after the interface
restarts. The day it comes back and who works meanwhile are in the text; the full state stays in the settings."""
import json
import os
import time

CALE = "/etc/enigma2/hdsatelit/cote-spuse.json"


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def _citeste(cale):
	try:
		with open(cale, "r", encoding="utf-8") as f:
			d = json.load(f)
		return {k: float(v) for k, v in d.items() if isinstance(v, (int, float))} if isinstance(d, dict) else {}
	except (OSError, ValueError):
		return {}


def prima(serviciu, secunde, acum=None, cale=None):
	"""True when the limit of this service, over in `secunde`, has not been told yet; from then on it counts as told until
	it is over"""
	acum = time.time() if acum is None else acum
	cale = cale or CALE
	spuse = _citeste(cale)
	if spuse.get(serviciu, 0) > acum + 60:
		return False
	spuse = {k: v for k, v in spuse.items() if v > acum}
	spuse[serviciu] = int(acum + max(120, secunde))
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		with open(cale + ".nou", "w", encoding="utf-8") as f:
			json.dump(spuse, f)
		os.replace(cale + ".nou", cale)
	except OSError as e:
		print("[HdsCoteSpuse] %s" % e)
	return True


def panaLaMiezulNoptii(acum=None):
	"""seconds left of the local day: a short pause is told once a day"""
	t = time.localtime(time.time() if acum is None else acum)
	return 86400 - t.tm_hour * 3600 - t.tm_min * 60 - t.tm_sec


def cand(secunde, acum=None):
	acum = time.time() if acum is None else acum
	t, azi = time.localtime(acum + secunde), time.localtime(acum)
	ora = time.strftime("%H:%M", t)
	if (t.tm_year, t.tm_yday) == (azi.tm_year, azi.tm_yday):
		return _t("azi la %s") % ora
	maine = time.localtime(acum + 86400 - azi.tm_hour * 3600)
	if (t.tm_year, t.tm_yday) == (maine.tm_year, maine.tm_yday):
		return _t("mâine la %s") % ora
	return time.strftime("%d.%m, %H:%M", t)


def text(nume, secunde, alt="", acum=None):
	"""what happened, when it is over and who works meanwhile (alt: the name of that service), or what to do"""
	return (_t("%s a atins limita de azi și revine %s.") % (nume, cand(secunde, acum))) + " " + (
		_t("Până atunci lucrează %s.") % alt if alt else
		_t("Până atunci nu mai e alt serviciu cu cheie. Poți pune încă o cheie în Meniu › Setări › Sunet și subtitrări."))
