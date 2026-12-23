# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Optional HDMI signal, only through a control and choices exposed by driver."""
import os
import json


def N_(text):
	return text


KEY = "game_mode"
ATTR = "hds_mod_joc_tv"
LABEL = N_("Mod de joc pe televizor")
DESCRIPTION = N_("Cere un răspuns mai rapid al televizorului cât ai meniuri sau liste deschise. Unele televizoare pot schimba vizibil imaginea. La închidere revine la semnalul anterior.")
_control = None
ECRANE = frozenset(("Menu", "ConfigListScreen", "ChoiceBox", "MovieSelection", "MediaPlayer", "ChannelSelection", "SimpleChannelSelection", "EPGSelection", "EventViewSimple", "PluginBrowser", "HdsExtensii", "HdsAplicatii", "HdsGhidGrafic"))


def read(path):
	try:
		with open(path) as stream:
			return stream.read(1024).strip()
	except OSError:
		return ""


def probe(root="/proc/stb/video"):
	# We do not infer support from the board name or HDMI version. We do not write without choices.
	for name, value, kind in (("hdmi_allm", "1", "ALLM"), ("hdmi_contenttype", "game", "AVI"), ("contenttype", "game", "AVI")):
		path = os.path.join(root, name)
		choices = read(path + "_choices").split()
		current = read(path)
		if value in choices and current in choices:
			return path, value, kind
	return None


class Controller:
	def __init__(self, backend=None, enabled=None, timer=None, journal=None, discover=None):
		self.backend = backend
		self.enabled = enabled or (lambda: False)
		self.timer = timer
		self.screens = set()
		self.saved = None
		self.error = None
		self.journal = journal
		self.discover = discover
		self.pending_snapshot = None
		if timer is not None:
			timer.callback.append(self.step)
		if journal:
			try:
				with open(journal) as stream:
					snapshot = json.load(stream)
				if isinstance(snapshot, dict) and all(isinstance(snapshot.get(key), str) for key in ("path", "game", "saved")):
					self.pending_snapshot = snapshot
					self.step()
			except (OSError, ValueError, TypeError, AttributeError):
				pass


	def recover(self):
		if self.pending_snapshot is None:
			return True
		if self.backend is None and self.discover is not None:
			self.backend = self.discover()
		snapshot = self.pending_snapshot
		if self.backend is not None:
			path, game, kind = self.backend
			if snapshot["path"] != path or snapshot["game"] != game:
				self.pending_snapshot = None
				return True
			if snapshot["saved"] in read(path + "_choices").split():
				self.saved = snapshot["saved"]
				self.pending_snapshot = None
				return True
		if self.timer is not None:
			self.timer.start(250, True)
		return False


	def remember(self, value):
		if not self.journal:
			return True
		try:
			if value is None:
				try:
					os.unlink(self.journal)
				except FileNotFoundError:
					pass
			else:
				with open(self.journal + ".tmp", "w") as stream:
					json.dump({"path": self.backend[0], "game": self.backend[1], "saved": value}, stream)
				os.replace(self.journal + ".tmp", self.journal)
			return True
		except OSError:
			self.error = "snapshot"
			return False


	def schedule(self):
		if self.timer is not None:
			self.timer.start(1, True)
		else:
			self.step()


	def screen(self, dialog, visible):
		if not any(cls.__name__ in ECRANE for cls in type(dialog).__mro__):
			return
		if visible:
			self.screens.add(id(dialog))
		else:
			self.screens.discard(id(dialog))
		if self.backend and (self.saved is not None or self.enabled()):
			self.schedule()


	def write(self, value):
		path = self.backend[0]
		try:
			with open(path, "w") as stream:
				stream.write(value)
			if read(path) != value:
				raise OSError("readback")
			self.error = None
			return True
		except OSError as error:
			self.error = type(error).__name__
			return False


	def step(self):
		if not self.recover():
			return
		if not self.backend:
			return
		path, game, kind = self.backend
		wanted = bool(self.enabled() and self.screens)
		if wanted and self.saved is None:
			current = read(path)
			if current == game:
				return  # The signal was already selected by someone else.
			if current not in read(path + "_choices").split():
				return
			if not self.remember(current):
				return
			self.saved = current
			if not self.write(game):
				# Even a refused write can be partially applied by the driver.
				failure = self.error
				if self.write(current):
					self.saved = None
					self.remember(None)
				self.error = failure
		elif not wanted and self.saved is not None:
			current = read(path)
			if current not in read(path + "_choices").split():
				if self.timer is not None:
					self.timer.start(250, True)
				return
			if current != game or self.write(self.saved):
				self.saved = None
				self.remember(None)
			elif self.timer is not None:
				self.timer.start(250, True)


	def close(self):
		self.screens.clear()
		if self.timer is not None:
			self.timer.stop()
		self.step()


def enabled():
	from Components.config import config
	return bool(getattr(getattr(config, "av", None), ATTR, None).value)


def changed(*args):
	if _control is not None:
		_control.schedule()


def initConfig():
	from Components.config import config, ConfigYesNo
	if ATTR not in config.av.dict():
		el = ConfigYesNo(default=False)
		setattr(config.av, ATTR, el)
		el.addNotifier(changed, initial_call=False)


def elements():
	from Components.config import config
	return [(KEY, LABEL, getattr(config.av, ATTR))] if _control is not None and _control.backend else []


def state():
	return {"supported": bool(_control and _control.backend), "active": bool(_control and _control.saved is not None),
		"signal": _control.backend[2] if _control and _control.backend else "", "error": _control.error if _control else None,
		"recovery_pending": bool(_control and _control.pending_snapshot is not None)}


def screen(dialog, visible):
	if _control is not None:
		_control.screen(dialog, visible)


def start(session):
	global _control
	if _control is None:
		from enigma import eTimer
		initConfig()
		_control = Controller(probe(), enabled, eTimer(), "/run/hds-mod-joc.json", discover=probe)
		import atexit
		atexit.register(_control.close)
		if session.current_dialog is not None and getattr(session.current_dialog, "shown", False):
			_control.screen(session.current_dialog, True)
	return _control
