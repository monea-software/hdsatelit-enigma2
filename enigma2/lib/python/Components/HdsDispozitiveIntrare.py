# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDispozitiveIntrare.py: logic for the "Remote Control Setup" screen (Screens/InputDeviceSetup.py:
# InputDeviceSelection, InputDeviceSetup), the same on TV and in the web interface (HdsWebControl/intrari_web.py,
# /input-devices page):
# - lista(): input devices found at startup (/dev/input/event*, Components/InputDevice.py), with their type and
#   config.inputDevices.<device>.* settings (enabled, repeat, delay, name);
# - laOprire(): when "Change repeat and delay settings?" switches to No, interval, delay, and name revert to
#   default values;
# - salveazaNumele(): on "Yes" to "Use this input device settings?" the saved name becomes the
#   device name;
# - apply(): what the screen does from the first change until Green and Yes, in a single step (for web): values
#   set with the device chosen as "currentDevice" (notifiers in InputDevice.py send them to the device), names,
#   then save() on the visible rows and configfile.save(), like when closing the menu.
#
# Module imports nothing from enigma2 on load (PC tests provide iInputDevices and config).

import re

NUME_DISPOZITIV = re.compile(r"^event[0-9]{1,3}$")


def N_(text):
	return text


# names of native kernel remote controls, for translations: screen and web page pass them through _
NUME_DIN_NUCLEU = (N_("dreambox advanced remote control (native)"), N_("dreambox remote control (native)"))


def _d(D=None):
	if D is not None:
		return D
	from Components.InputDevice import iInputDevices
	return iInputDevices


def _config(config=None):
	if config is not None:
		return config
	from Components.config import config
	return config


def sectiune(dispozitiv, config=None):
	"""config.inputDevices.<device>, or None (foreign name, device without settings)."""
	config = _config(config)
	if not isinstance(dispozitiv, str) or not NUME_DISPOZITIV.match(dispozitiv):
		return None
	try:
		if dispozitiv not in config.inputDevices.content.items:
			return None
		return getattr(config.inputDevices, dispozitiv)
	except (AttributeError, KeyError):
		return None


def lista(D=None, config=None):
	"""[(device, name, type)] in TV screen order, only those with settings."""
	D = _d(D)
	config = _config(config)
	rez = []
	for x in D.getDeviceList():
		if sectiune(x, config) is not None:
			rez.append((x, D.getDeviceName(x), D.getDeviceAttribute(x, "type")))
	return rez


def laOprire(s):
	"""Interval, delay, and name at default values (row "Change repeat and delay settings?" on No)."""
	s.repeat.setValue(s.repeat.default)
	s.delay.setValue(s.delay.default)
	s.name.setValue(s.name.default)


def salveazaNumele(dispozitiv, D=None, config=None):
	"""Yes on "Use this input device settings?": saved name is the device name."""
	D = _d(D)
	s = sectiune(dispozitiv, config)
	s.name.setValue(D.getDeviceAttribute(dispozitiv, "name"))
	s.name.save()


def aplica(dispozitiv, activ, repetare=None, intarziere=None, D=None, config=None, configfile=None):
	"""Settings of a device, set and saved as on TV. `repetare` / `intarziere` (ms) are set only with
	`activ` (on TV their rows are seen only then); None = current value."""
	D = _d(D)
	config = _config(config)
	s = sectiune(dispozitiv, config)
	vechi = D.currentDevice
	D.currentDevice = dispozitiv
	try:
		s.enabled.setValue(bool(activ))
		if activ:
			if repetare is not None:
				s.repeat.setValue(int(repetare))
			if intarziere is not None:
				s.delay.setValue(int(intarziere))
		else:
			laOprire(s)
		salveazaNumele(dispozitiv, D, config)
		# Green: save() on screen list rows.
		s.enabled.save()
		if activ:
			s.repeat.save()
			s.delay.save()
	finally:
		D.currentDevice = vechi
	if configfile is None:
		from Components.config import configfile
	configfile.save()
