# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFbcFaraSincron.py - FBC tuners that, from receiver boot, see the antenna signal but do not lock on any
# transponder: the receiver tells the user, only once, that a full reboot helps and offers it.
#
# Why (UFB8, 22.11.2026; 046836 assistant, Vu+ Uno 4K, 8 x 45308X FBC, 0.7.7 image booted for the first time from disk, via multiboot): from
# the first tuning after installation, all tunings on tuner A gave carrier and viterbi, but without lock
# (hds-tuner.log: "carrier=1 viterbi=1 lock=0", level 51-59 %), on eight transponders, at any configuration. FBC links
# (fbc_connect/fbc_link, Components/HdsFbc.py) were written at every configuration, with the same values as after
# reboot; interface reboot DID NOT help, full receiver reboot does, with exactly the same settings. So the broken
# state is in the driver/platform, under enigma2; its cause is not visible in logs (the first boot dmesg was lost).
# This is a WORKAROUND: the user no longer searches for an hour through settings.
#
# When shown (all at once, read only from the current receiver boot's hds-tuner.log):
#  - start of boot: the "[log] started" line of the first interface boot after receiver boot, kept in
#    /tmp (tmpfs: cleared on receiver reboot, remains on interface reboot); without it, from the last
#    "started" line; no time comparison;
#  - since then no tuner has caught anything (any [tuning] line with "signal in", of any reception type);
#  - at least ACORDARI_MIN failed tunings on FBC tuners (names in [configuration] rows have "FBC") with carrier=1, viterbi=1,
#    sync=0 and level >= NIVEL_MIN %, on at least TRANSPONDERE_MIN different transponders. WARNING: on the 45308X FBC driver
#    and a tuner WITHOUT a cable, it gives carrier=1 viterbi=1 sync=0 (AS107, tuner B, level 24-25 %), so the bits
#    alone distinguish nothing; the level separates it from an empty jack (A with antenna: 51-59 %). A DiSEqC or a wrong
#    LNB, with the antenna in the jack, can pass the threshold: that's why the text says "if the settings are the right
#    ones", and the default answer is No;
#  - Components/HdsFbcMutare.py has no more pairs to judge (the cable in the other jack is handled by it, first);
#  - the config.misc.hds_fbc_fara_sincron flag is empty: the offer is made only once (Yes or No, no more asking). Without
# FBC, after a single signal caught, below threshold or without carrier, nothing is shown. It does not reboot by
# itself: Yes = full reboot, No (default) = nothing.
#
# The logic is in functions without enigma (PC tests: tests/test_ufb8_fbc_fara_sincron.py).

import re

PRIMA_S = 60                  # after interface boot: at least a few tunings
PAS_S = 30                    # log reading, until decision
CITIRI_MAX = 40               # ~20 minutes; then only at the next boot
ACORDARI_MIN = 3
TRANSPONDERE_MIN = 2
NIVEL_MIN = 40                # % (AS107: jack without cable 24-25 %, jack with antenna 51-59 %)
SEMN_PORNIRE = "/tmp/hds-fbc-fara-sincron.pornire"

OFERTA, PRINS, ASTEAPTA = "oferta", "prins", "asteapta"

_RAND_PORNIT = re.compile(r"\[jurnal\] pornit: .*\bup=([0-9.]+)s")
_RAND_CONFIG = re.compile(r"\[configurare\] ([A-Z]) \"([^\"]*)\"")
_RAND_ACORD = re.compile(r"\[acordare\] ([A-Z]) \S+ \S+ ([0-9]+) ([HVLR]) ")
_FARA_SINCRON = "purtatoare=1 viterbi=1 sincronizare=0"
_NIVEL = re.compile(r"\bnivel ([0-9]+)%")

_sesiune = None
_ceas = None
_citiri = 0
_inceput = None
_citire = None
_generatie = 0


def _jurnal(text):
	print("[HdsFbcFaraSincron] %s" % text)


def ultimul_pornit(randuri):
	"""Last "[log] started" line (current interface boot), or ""."""
	for rand in reversed(randuri):
		if _RAND_PORNIT.search(rand):
			return rand
	return ""


def pornirea_de_acum(randuri, inceput=""):
	"""Rows from row `inceput` (first interface startup after receiver boot, from SEMN_PORNIRE); without it
	or not found (rotated log): from the last "started" row; without any "started" row: all."""
	if inceput:
		for i in range(len(randuri) - 1, -1, -1):
			if randuri[i] == inceput:
				return randuri[i:]
	for i in range(len(randuri) - 1, -1, -1):
		if _RAND_PORNIT.search(randuri[i]):
			return randuri[i:]
	return randuri


def judeca(randuri, inceput=""):
	"""OFFER, CAUGHT (a tuner caught from boot: done for this boot) or WAIT."""
	fbc, acordari, transpondere = set(), 0, set()
	for rand in pornirea_de_acum(randuri, inceput):
		m = _RAND_CONFIG.search(rand)
		if m:
			if re.search(r"\bFBC\b", m.group(2)):
				fbc.add(m.group(1))
			else:
				fbc.discard(m.group(1))
			continue
		if "[acordare]" in rand and "semnal in" in rand:
			return PRINS
		m = _RAND_ACORD.search(rand)
		if not m:
			continue
		n = _NIVEL.search(rand)
		if (m.group(1) in fbc and "fara semnal" in rand and _FARA_SINCRON in rand and n
				and int(n.group(1)) >= NIVEL_MIN):
			acordari += 1
			transpondere.add((m.group(2), m.group(3)))
	if acordari >= ACORDARI_MIN and len(transpondere) >= TRANSPONDERE_MIN:
		return OFERTA
	return ASTEAPTA


_oferta_acum = False         # the question on the TV waits for the human's answer (also shown on web)


def oferta_web():
	"""The pair from the web interface of the question on the TV (TDN2211, TODO 22.11 19:17 UFB8): offer text while the question waits
	for an answer, so the human sees the same thing from the browser; otherwise None."""
	if not _oferta_acum:
		return None
	return {"text": text_oferta(), "buton": _("Repornește receptorul"), "web": "/power"}


def text_oferta():
	return _("De la pornirea receptorului niciun canal nu prinde, deși tunerul vede semnal pe cablul antenei. La "
		"receptoarele cu tunere FBC, mai ales la prima pornire după instalare, asta se repară uneori numai cu o repornire "
		"completă a receptorului (repornirea interfeței nu ajunge). Dacă antena și setările tunerului sunt cele bune (de "
		"pildă au mers cu altă imagine), merită încercat; setările rămân aceleași.\n\nRepornesc receptorul acum?")


def _citeste_jurnal():
	try:
		from Components import HdsJurnal
		randuri = []
		for vechi in (1, 0):
			try:
				with open(HdsJurnal.cale("tuner", vechi), "r") as f:
					randuri.extend(f.read().splitlines())
			except (IOError, OSError):
				pass
		return randuri
	except Exception as e:
		_jurnal("jurnalul tunerului: %r" % (e,))
		return []


def _inceputul():
	""""Started" row of the first interface startup after receiver boot (SEMN_PORNIRE), written now if
	missing (so this is the first interface startup since receiver boot)."""
	try:
		with open(SEMN_PORNIRE, "r") as f:
			return f.read().strip()
	except (IOError, OSError):
		pass
	rand = ultimul_pornit(_citeste_jurnal())
	try:
		with open(SEMN_PORNIRE, "w") as f:
			f.write(rand)
	except (IOError, OSError) as e:
		_jurnal("semnul pornirii: %r" % (e,))
	return rand


def _mutare_ocupata():
	"""HdsFbcMutare still has a pair to judge (cable in the other jack): it first."""
	try:
		from Components import HdsFbcMutare
		return getattr(HdsFbcMutare, "_proba", None) is not None or bool(HdsFbcMutare.de_judecat(scrie=False))
	except Exception as e:
		_jurnal("HdsFbcMutare: %r" % (e,))
		return False


def _semn():
	from Components.config import config, ConfigText
	if "hds_fbc_fara_sincron" not in config.misc.content.items:
		config.misc.hds_fbc_fara_sincron = ConfigText(default="", fixed_size=False)
	return config.misc.hds_fbc_fara_sincron


def _scrie_semn(text):
	el = _semn()
	el.value = text
	el.save()
	try:
		from Components.config import configfile
		configfile.save()
	except Exception as e:
		_jurnal("settings: %r" % (e,))


def _raspuns(da):
	import time
	global _oferta_acum
	_oferta_acum = False
	_scrie_semn("%s:%s" % ("da" if da else "nu", time.strftime("%Y-%m-%d %H:%M")))
	try:
		from Components import HdsJurnal
		HdsJurnal.info("tuner", "fbc", "fara sincronizare de la pornire: oferta de repornire, raspuns %s" % ("da" if da else "nu"))
	except Exception:
		pass
	if da and _sesiune is not None:
		from Screens.Standby import TryQuitMainloop
		_sesiune.open(TryQuitMainloop, 2)


def _bataie():
	global _citiri, _citire, _inceput
	if _semn().value:
		return
	if _citire is None:
		import _thread
		_citiri += 1
		cerere = {"gata": False, "generatie": _generatie, "inceput": _inceput}
		def citeste():
			try:
				inceput = cerere["inceput"]
				if inceput is None:
					inceput = _inceputul()
				cerere["inceput"] = inceput
				cerere["stare"] = judeca(_citeste_jurnal(), inceput)
			except Exception as e:
				_jurnal("analiza jurnalului: %s" % type(e).__name__)
				cerere["stare"] = ASTEAPTA
			finally:
				cerere["gata"] = True
		_citire = cerere
		try:
			_thread.start_new_thread(citeste, ())
		except Exception:
			_citire = None
			if _ceas is not None:
				_ceas.start(PAS_S * 1000, True)
			return
	if not _citire["gata"]:
		if _ceas is not None:
			_ceas.start(100, True)
		return
	cerere, _citire = _citire, None
	if cerere["generatie"] != _generatie:
		if _ceas is not None:
			_ceas.start(100, True)
		return
	_inceput = cerere["inceput"]
	stare = cerere["stare"]
	if stare == OFERTA and _mutare_ocupata():
		stare = ASTEAPTA
	if stare == OFERTA:
		_jurnal("FBC fara sincronizare de la pornire: oferta de repornire completa")
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		global _oferta_acum
		_oferta_acum = True
		Notifications.AddNotificationWithCallback(_raspuns, MessageBox, text_oferta(), MessageBox.TYPE_YESNO, default=False)
		return
	if stare == ASTEAPTA and _citiri < CITIRI_MAX and _ceas is not None:
		_ceas.start(PAS_S * 1000, True)


def porneste(session):
	"""From mytest.py. With the flag set (offer made once) it does nothing."""
	global _sesiune, _ceas, _citiri, _inceput, _generatie
	_sesiune = session
	_citiri = 0
	_generatie += 1
	_inceput = None
	if _ceas is not None:
		_ceas.stop()
	if _semn().value:
		return
	from enigma import eTimer
	_ceas = eTimer()
	_ceas.callback.append(_bataie)
	_ceas.start(PRIMA_S * 1000, True)
