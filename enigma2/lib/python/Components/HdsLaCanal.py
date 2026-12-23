# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""A channel started from somewhere else (web page, phone, web guide, assistance) is SEEN (FLM2112B, Eduard 21.12.2026 12:06).

A movie from Emby was playing, the channel was changed from the web: the player closed, but the page of the movie it was started
from stayed over the channel, and only the sound was heard. The same with a menu open. arata(ref), called right after the start of
the channel, goes back to the TV picture the way a person does: a player closes itself (hdsVerificaCanalul, the channel stays),
every other screen gets the EXIT key, so each one leaves with its own rules (releases what it holds, asks before losing changes).
The screens in between are not drawn. It stops, and leaves the screens as they were, when a screen is at work (scan, wizard, update,
settings changed and not saved), asks something or does not leave, and when the channel did not start (PIN, tuner taken). If a screen
started the old channel again when it left, the asked one starts again.

EXIT inside a movie, pressed by the person, still goes back to the page of the movie: nothing here runs then."""
import time

PAS_MS = 40
TERMEN_S = 8
INCERCARI = 6            # EXIT presses on the same screen (a list with folders, search results, a bar to hide first)
# screens at work, by class name (also of their parents)
LA_LUCRU = ("Standby", "TryQuitMainloop", "ServiceScan", "NimSetup", "ScanSetup", "ScanerSatelit", "ScanerMaiMultiSateliti", "ScanerTerestru",
	"ScanerCablu", "ScanerAtsc", "Satfinder", "HdsDishMotorEcran", "PositionerSetup", "HdsPositionerSetup", "DiseqcTester", "HdsDabPrincipal",
	"HdsT2miPrincipal", "ConfigLNB", "Wizard", "HdsStartWizard", "LanguageWizard", "Console", "HdsSoftwareUpdate", "UpdatePlugin", "FlashImage",
	"HdsModSigur", "HdsPazaModel", "OSDCalibration", "HdsCalibrare")
# a radio station is started from these and they show it
ALE_RADIOULUI = ("ChannelSelectionRadio", "HdsEcranRadio", "HdsRadioOnline")

_ceas = []
_drum = {}


def _jurnal(text):
	print("[HdsLaCanal] %s" % text)


def _clase(ecran):
	return [c.__name__ for c in type(ecran).__mro__]


def laLucru(ecran, radio=False):
	"""True when `ecran` must stay: it works, or it has settings changed and not saved."""
	clase = _clase(ecran)
	if any(c in LA_LUCRU or c.startswith("HdsEditorCanale") for c in clase) or radio and any(c in ALE_RADIOULUI for c in clase):
		return True
	if getattr(ecran, "session", None) is None:
		return True
	try:
		return "ConfigListScreen" in clase and bool(ecran["config"].isChanged())
	except Exception:
		return False


def arata(ref=None):
	"""On the enigma2 thread, after nav.playService(ref) for a channel asked from elsewhere. Never raises."""
	try:
		from enigma import eServiceReference, eTimer
		from Screens import Standby
		from Screens.InfoBar import InfoBar, hdsEsteCanal
		ib = InfoBar.instance
		if ib is None or getattr(Standby, "inStandby", None) or ib.session.current_dialog is ib:
			return
		if ref is None:
			if _drum:
				return          # a player closed by the channel, while the way back already runs
			ref = ib.session.nav.getCurrentlyPlayingServiceReference()
		ref = eServiceReference(ref) if isinstance(ref, str) else ref
		if not hdsEsteCanal(ref):
			return
		# another channel asked before the way back ended: what it knows stays
		_drum.update(ref=ref, porneste=None, termen=time.monotonic() + TERMEN_S, radio=ref.getData(0) in (2, 10))
		_drum.setdefault("apasari", {})      # screen -> EXIT presses
		_drum.setdefault("ascunse", [])      # (screen under the top one, was it shown), as they were before
		_drum.setdefault("inaltime", 0)
		_drum.setdefault("player", False)
		if not _ceas:
			_ceas.append(eTimer())
			_ceas[0].callback.append(_pas)
		_ceas[0].start(0, True)
	except Exception as e:
		_jurnal("%s: %s" % (type(e).__name__, e))


def _gata(sesiune, text):
	"""The end of the way, at the TV picture or before it: the screens that stay are shown again when the ones over them leave."""
	ascunse = _drum.get("ascunse", [])
	_drum.clear()
	for i, (ecran, _aratat) in enumerate(sesiune.dialog_stack):
		for e, aratat in ascunse:
			if e is ecran:
				sesiune.dialog_stack[i] = (ecran, aratat)
	ecran = sesiune.current_dialog
	if ecran is not None and not ecran.shown and any(e is ecran and aratat for e, aratat in ascunse):
		ecran.show()
	if text:
		_jurnal(text)


def _pas():
	if not _drum:
		return
	try:
		_urmatorul()
	except Exception as e:
		from Screens.InfoBar import InfoBar
		_gata(InfoBar.instance.session, "%s: %s" % (type(e).__name__, e))


def _urmatorul():
	from Screens.InfoBar import InfoBar, hdsDupaPlayer, hdsEsteCanal, hdsPornireInAsteptare
	ib = InfoBar.instance
	if ib is None:
		_drum.clear()
		return
	s, nav = ib.session, ib.session.nav
	if time.monotonic() > _drum["termen"]:
		return _gata(s, "prea lung, raman la %s" % type(s.current_dialog).__name__)
	sus = s.current_dialog
	if not s.in_exec or sus is None or s.delay_timer.isActive() or hdsPornireInAsteptare(nav, _drum["ref"]):
		_ceas[0].start(PAS_MS, True)
		return
	acum = nav.getCurrentlyPlayingServiceReference()
	if _drum["porneste"] is None:
		if acum is None:
			return _gata(s, "canalul nu a pornit")
		_drum["porneste"] = acum             # what the channel became (a variant of it, the address given by a resolver)
	if sus is ib:
		ref, porneste, player = _drum["ref"], _drum["porneste"], _drum["player"]
		_gata(s, "")
		if acum is None or acum != porneste:
			_jurnal("un ecran inchis pornise canalul vechi: porneste iar cel cerut")
			nav.playService(ref)
		elif player:
			hdsDupaPlayer()                  # the bar takes the channel only now, when it is in front
		else:
			ib.serviceStarted()              # the bar of the new channel, like after a zap
		return
	peste = []
	for i in range(len(s.dialog_stack) - 1, -1, -1):
		if s.dialog_stack[i][0] is ib:
			break
		peste.append(i)
	else:
		return _gata(s, "")                  # the TV bar is not under the open screens (start of the interface)
	if any(laLucru(e, _drum["radio"]) for e in [sus] + [s.dialog_stack[i][0] for i in peste]):
		return _gata(s, "un ecran lucreaza sau are setari nesalvate: raman la %s" % type(sus).__name__)
	if _drum["inaltime"] and len(s.dialog_stack) > _drum["inaltime"]:
		return _gata(s, "%s intreaba ceva: raman la el" % type(sus).__name__)
	_drum["inaltime"] = len(s.dialog_stack)
	apasari = _drum["apasari"][id(sus)] = _drum["apasari"].get(id(sus), 0) + 1
	if apasari > INCERCARI:
		return _gata(s, "%s nu se inchide" % type(sus).__name__)
	for i in peste:
		e, aratat = s.dialog_stack[i]
		if not any(x is e for x, _a in _drum["ascunse"]):
			_drum["ascunse"].append((e, aratat))
		s.dialog_stack[i] = (e, False)
	player = getattr(sus, "hdsVerificaCanalul", None)
	if player is not None:
		if not hdsEsteCanal(acum):
			return _gata(s, "")
		player()
		if not _drum:
			return
		if s.in_exec and s.current_dialog is sus:
			return _gata(s, "%s ruleaza filmul lui: canalul nu a pornit" % type(sus).__name__)
		_drum["player"] = True
	elif getattr(sus, "hdsInchideTot", None) is not None:
		sus.hdsInchideTot()              # a screen with a depth of its own (the library of movies) closes at once
	else:
		from Components.HdsMouseEcran import KEY_EXIT, apasaTasta
		apasaTasta(KEY_EXIT)
	if _drum:
		_ceas[0].start(PAS_MS, True)
