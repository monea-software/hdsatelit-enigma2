# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSetariDinCopie.py: settings put back while enigma2 is running (import, later copy screens).
#
# They are not written to /etc/enigma2/settings: on clean exit configfile.save() (mytest.py) overwrites the file
# with the tree from memory, so a value put there is lost on interface restart. They are written to
# settings.din-copie, only the keys put back, one row "config.<name>=value". tools/enigma2.sh.in merges them
# over settings before the next boot of enigma2 (keys in file win, others remain), keeps previous settings as
# settings.inainte-de-copie and writes the guard sign (.hds-setari-din-copie, seconds from /proc/uptime).
# Guard (also in enigma2.sh): 2 unexpected interface stops in 10 minutes from merge put back previous settings
# (or none: no settings existed before merge) and move merged settings to settings.din-copie-cazut, which remains
# until a next guard; after 30 minutes without such, the sign and snapshot are deleted (snapshot also has the
# web token). A receiver reboot closes the window (the sign has the boot ID on the 2 row). The merge does
# not replace settings if a step cannot be verified (disk full): the pending file remains for the next boot.
# Same rules
# for keys as in enigma2.sh: name matched with TIPAR_CHEIE, never the web interface token (it belongs to
# the receiver, not the copy), value without end of line. The file imports nothing from enigma2.

import os
import re

DOSAR = "/etc/enigma2"
CALE = DOSAR + "/settings.din-copie"
CALE_CAZUT = DOSAR + "/settings.din-copie-cazut"
CALE_SEMN = DOSAR + "/.hds-setari-din-copie"
CHEIE_JETON = "config.plugins.hdswebcontrol.token"
TIPAR_CHEIE = re.compile(r"^config\.[A-Za-z0-9_.-]+$")
# same limit as in enigma2.sh: a larger file is deleted there, without merge
MARIME_MAXIMA = 1024 * 1024
# guard window, in seconds from merge: same value as HDS_SETARI_FEREASTRA in enigma2.sh
FEREASTRA = 1800


def cheieBuna(cheie):
	return bool(TIPAR_CHEIE.match(cheie or "")) and cheie != CHEIE_JETON


def _valoare(v):
	v = "" if v is None else str(v)
	return v.split("\n", 1)[0].split("\r", 1)[0].strip()


def _citesteStrict(cale):
	"""({key: value}, None); ({}, None) if file is missing; (None, error) on any other read error, so
	an unreadable file is not overwritten."""
	chei = {}
	try:
		with open(cale, "r", encoding="utf-8", errors="surrogateescape") as f:
			for rand in f:
				cheie, egal, valoare = rand.rstrip("\r\n").partition("=")
				if egal and cheieBuna(cheie):
					chei[cheie] = valoare
	except FileNotFoundError:
		return {}, None
	except OSError as eroare:
		return None, eroare.strerror or str(eroare)
	return chei, None


def citeste(cale=None):
	"""{key: value} from the pending file (order from file); {} if missing or unreadable."""
	chei, _eroare = _citesteStrict(cale or CALE)
	return chei or {}


def scrie(chei, cale=None):
	"""Adds keys to those already pending (new ones win) and writes atomically (.nou, fsync, os.replace).
	Returns (number of pending keys, error or None). Bad keys and web token do not enter; if no good
	key remains, nothing is written."""
	cale = cale or CALE
	noi = {}
	for cheie, valoare in (chei or {}).items():
		cheie = (cheie or "").strip()
		if cheieBuna(cheie):
			noi[cheie] = _valoare(valoare)
	toate, eroare = _citesteStrict(cale)
	if toate is None:
		return 0, eroare
	if not noi:
		return len(toate), None
	toate.update(noi)
	text = "".join("%s=%s\n" % (k, v) for k, v in toate.items())
	try:
		date = text.encode("utf-8", "surrogateescape")
	except UnicodeEncodeError:
		date = text.encode("utf-8", "replace")
	if len(date) > MARIME_MAXIMA:
		return len(citeste(cale)), "prea multe setari (%d octeti)" % len(date)
	nou = cale + ".nou"
	try:
		with open(nou, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
	except OSError as eroare:
		try:
			os.remove(nou)
		except OSError:
			pass
		return len(citeste(cale)), eroare.strerror or str(eroare)
	return len(toate), None


def _uptime():
	"""Seconds from receiver boot (same clock as enigma2.sh); None if /proc/uptime cannot be read."""
	try:
		with open("/proc/uptime", "r") as f:
			return int(float(f.read().split()[0]))
	except (OSError, ValueError, IndexError):
		return None


def _gardaPornita(cale_semn, acum=None):
	"""Guard works only in the window: the sign has the merge number and less than WINDOW seconds have passed
	since then. enigma2.sh closes the window only on an enigma2 boot or exit, so a sign left after 30 minutes
	no longer means "in test". Without clock (PC tests): the sign with number arrives."""
	try:
		with open(cale_semn, "r") as f:
			rand = f.readline()
	except OSError:
		return False
	cifre = "".join(c for c in rand if c.isdigit())[:12].lstrip("0")
	if not cifre:
		return False
	if acum is None:
		acum = _uptime()
	if acum is None:
		return True
	return acum - int(cifre) < FEREASTRA


def stare(cale=None, cale_cazut=None, cale_semn=None, acum=None):
	"""For the import screen and web interface: pending keys, guard on (merge in the last 30 minutes)
	and settings removed by the guard. now: seconds from boot (only for tests)."""
	return {
		"asteapta": len(citeste(cale)),
		"garda": _gardaPornita(cale_semn or CALE_SEMN, acum),
		"cazut": os.path.exists(cale_cazut or CALE_CAZUT),
	}


def texteStare(st=None):
	"""Lines to display on TV and web (translated on receiver)."""
	st = stare() if st is None else st
	randuri = []
	if st.get("asteapta"):
		randuri.append(_t("Setări importate care așteaptă repornirea interfeței: %d.") % st["asteapta"])
	if st.get("garda"):
		randuri.append(_t("Setările importate sunt în probă: dacă interfața se oprește neașteptat de două ori în 10 "
			"minute, se pun la loc cele de dinainte."))
	if st.get("cazut"):
		randuri.append(_t("Setările importate data trecută au fost scoase după opriri neașteptate ale interfeței "
			"(păstrate în settings.din-copie-cazut)."))
	return randuri


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text
