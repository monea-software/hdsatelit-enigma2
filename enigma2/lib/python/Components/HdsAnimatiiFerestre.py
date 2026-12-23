# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAnimatiiFerestre.py: window animation (HDSatelit 0.7.4): setting and choosing the screens that receive it.
#
# Drawing: on receivers whose video card supports animations (/proc/stb/fb/animation_*: some Vu+ and Gigablue) the card
# does it, like in OE-Alliance; on others (SF8008, Viper 4K and the rest) enigma2 draws it (lib/gdi/hdsanimatie.h,
# lib/gui/ewidgetdesktop.cpp). Both paths pass through the same two functions, setAnimation_current and setAnimation_speed
# (main/enigma.cpp), which the AnimationSetup plugin from OE-Alliance also calls; that is why the setting uses its
# very keys: config.misc.window_animation_default (0 off, 1 fade in, 7 slide drop, 2 simple zoom: card numbers,
# simplefade, slidedrop, simplezoom) and config.misc.window_animation_speed (AnimationSetup speed: 27 fast ~150 ms, 20
# normal 200 ms, 16 slow 250 ms). Rows: Settings > Interface > OSD Preferences (data/setup.xml, "usage"); in web,
# the same page /settings?id=usage.
#
# Which screens: only those opened modally from another screen (Session.open, mytest.py), so menus, settings, lists,
# question messages. NOT: the first screen and screens before the channel bar (boot, assistant), channel bar
# and player (no delay on zap), channel list and guide (they open and close on every channel change), screens
# with video in them (PiP, preview), screens that request themselves without animation (theme: animationMode="off",
# animationPaused="1"; plugins: setAnimationMode(0); class: hdsFaraAnimatie = True). Windows shown without
# Session.open (volume, short messages, subtitles, zap bar) never have animation. A key pressed during animation
# ends it immediately (main/enigma.cpp).
#
# Factory default: OFF on all receivers (Eduard, 19.11.2026: "default should be disabled, and be able to be activated from
# the menu"); until 0.7.7 it was on (fade) on ARM. Whoever chose a type manually keeps it. Measurements: STADIU-AN-ANIMATII-FERESTRE.md (our tools).

import os
import random

from Components.config import ConfigSelection, config

try:
	from enigma import setAnimation_current, setAnimation_speed, getDesktop, eVideoWidget
except ImportError:		# probes on PC without enigma
	setAnimation_current = setAnimation_speed = getDesktop = None
	eVideoWidget = None

# names of classes (and inherited ones) that do not receive animation
FARA_ANIMATIE = frozenset((
	"InfoBar", "MoviePlayer", "InfoBarShowHide",		# channel bar and player: no delay on zap
	"ChannelSelectionBase", "EPGSelection", "GraphMultiEPG", "NumberZap",	# they open on every channel change
	"Standby", "StandbyScreen", "TryQuitMainloop",		# screen turns off or interface restarts
	"Wizard", "WizardLanguage",				# boot
	"PictureInPicture", "PiPSetup", "SubtitleDisplay", "Volume", "Toast",
))

FELURI = [("0", _("Oprită")), ("1", _("Apariție treptată")), ("7", _("Alunecare scurtă")), ("2", _("Mărire ușoară")),
	("101", _("Alunecare din dreapta")), ("102", _("Alunecare din stânga")),
	("103", _("Alunecare de jos")), ("104", _("Alunecare de sus")),
	("105", _("Mărire cu apariție treptată")), ("106", _("Pop din centru")),
	("107", _("Trecere încrucișată")), ("199", _("La întâmplare"))]
VITEZE = [("27", _("Rapidă")), ("20", _("Normală")), ("16", _("Lentă"))]

_ultimul = None


def _arm():
	try:
		return os.uname()[4].lower().startswith(("arm", "aarch64"))
	except (AttributeError, OSError):
		return False


def alegeri():
	"""The TV and web keep every choice, regardless of session performance."""
	return list(FELURI if _arm() else FELURI[:4])


def _pentruIntamplare():
	permise = [k for k, text in alegeri() if k not in ("0", "199", "107")]
	# The legacy fade already blends both snapshots, just like effect 107.
	return permise


def _alegeIntamplare():
	global _ultimul
	permise = _pentruIntamplare()
	altele = [k for k in permise if k != _ultimul]
	_ultimul = random.choice(altele or permise) if permise else "1"
	return _ultimul


def _mips():
	try:
		return os.uname()[4].startswith("mips")
	except Exception:
		return False


def felImplicit():
	return "0"


def _aplica(*_):
	if setAnimation_current is None:
		return
	try:
		setAnimation_speed(int(config.misc.window_animation_speed.value))
		fel = config.misc.window_animation_default.value
		setAnimation_current(0 if fel == "199" else int(fel))
	except Exception as eroare:
		print("[HdsAnimatiiFerestre] %r" % eroare)


def _alegereSchimbata(*_):
	"""An explicit TV/web selection retries immediately, including the same value."""
	if getDesktop is not None:
		getattr(getDesktop(0), "hdsAnimatieReincearca", lambda: None)()
	_aplica()


def initConfig():
	if not hasattr(config.misc, "window_animation_default"):
		config.misc.window_animation_default = ConfigSelection(default=felImplicit(), choices=alegeri())
	if not hasattr(config.misc, "window_animation_speed"):
		config.misc.window_animation_speed = ConfigSelection(default="20", choices=VITEZE)
	config.misc.window_animation_speed.addNotifier(_aplica, initial_call=False)
	# The web saves even an unchanged selection; the same choice must retry too.
	config.misc.window_animation_default.callNotifiersOnSaveAndCancel = True
	config.misc.window_animation_default.addNotifier(_alegereSchimbata, initial_call=True)


def dupaInchidere():
	"""Session.processDelay, at the end (screen underneath is shown, callback has run): drawing continues"""
	if getDesktop is not None:
		try:
			getDesktop(0).hdsAnimatieElibereaza()
		except Exception as eroare:
			print("[HdsAnimatiiFerestre] %r" % eroare)


def _clase(ecran):
	return set(c.__name__ for c in type(ecran).__mro__)


def _atributSkin(ecran, nume):
	for (atribut, valoare) in getattr(ecran, "skinAttributes", None) or ():
		if atribut == nume:
			return valoare
	return None


def _areVideo(ecran):
	if eVideoWidget is None:
		return False
	try:
		elemente = list(dict.values(ecran) if isinstance(ecran, dict) else ecran.values()) + list(getattr(ecran, "renderer", None) or [])
	except Exception:
		return False
	for e in elemente:
		if isinstance(getattr(e, "instance", None), eVideoWidget):
			return True
	return False


def potrivit(session, ecran):
	"""True = screen opened now with Session.open can have animation (see list at top of file)"""
	if not session.dialog_stack:
		return False		# first screen (channel bar) or startup screens, opened before it
	try:
		from Screens.InfoBar import InfoBar
		if InfoBar.instance is None:
			return False
	except Exception:
		return False
	if getattr(ecran, "hdsFaraAnimatie", False):
		return False
	if _clase(ecran) & FARA_ANIMATIE:
		return False
	if (_atributSkin(ecran, "animationPaused") or "").strip() in ("1", "on"):
		return False
	if _areVideo(ecran):
		return False
	return True


def _faraPas():
	if getDesktop is not None:
		getDesktop(0).hdsAnimatieFaraPas()


def laDeschidere(session, ecran):
	"""Session.open and execDialog, after the screen was created and before it is shown: its animation (0x11) or nothing (0;
	then the screen underneath also doesn't start animation when hidden)"""
	instanta = getattr(ecran, "instance", None)
	if instanta is None or not hasattr(instanta, "setAnimationMode"):
		return
	try:
		ales = instanta.getAnimationMode()		# -1 = neither theme nor plugin chose
		if not potrivit(session, ecran):
			instanta.setAnimationMode(0)
			ales = 0
		elif ales < 0:
			instanta.setAnimationMode(0x11)
			ales = 0x11
		if ales > 0 and (ales & 0x11) and config.misc.window_animation_default.value == "199":
			fel = _alegeIntamplare()
			ecran._hdsAnimationEffect = fel
			setAnimation_current(int(fel))
		if not (ales & 0x01):
			_faraPas()
	except Exception as eroare:
		print("[HdsAnimatiiFerestre] %r" % eroare)


def laInchidere(session, ecran):
	"""Session.close, before the screen is hidden: the following change is a close; the drawing waits until processDelay
	shows the screen underneath (dupaInchidere), so that the closing is a single step"""
	instanta = getattr(ecran, "instance", None)
	if instanta is None or getDesktop is None or not hasattr(instanta, "getAnimationMode"):
		return
	try:
		mod = instanta.getAnimationMode()
		if mod > 0 and (mod & 0x10):
			if config.misc.window_animation_default.value == "199":
				fel = getattr(ecran, "_hdsAnimationEffect", "1")
				setAnimation_current(int(fel if fel in dict(alegeri()) else "1"))
			getDesktop(0).hdsAnimatieTine()		# only on closing with animation: list, guide turn off immediately
			getDesktop(0).hdsAnimatieInchidere()
		else:
			_faraPas()		# closed screen has no animation: neither does the one underneath, when it reappears
	except Exception as eroare:
		print("[HdsAnimatiiFerestre] %r" % eroare)
