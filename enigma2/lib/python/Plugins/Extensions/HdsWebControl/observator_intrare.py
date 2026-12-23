# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Observation in the native reader, compatible with remote control exclusivity.

Only the unique virtual device of the test has exported events. Any other source stops
the test; its codes do not leave the process. Does not change associations or grab.
"""
import re
import sys
import time
from contextlib import contextmanager

NUME = re.compile(r"dreambox rsp1012a [0-9a-f]{32}\Z")
_observer = None
_web_owner = None
_injections = []
NATIVE_DEVICE = "dreambox advanced remote control (native)"


def screen_state():
	"""Only the photograph of already displayed objects, without building the web tree."""
	module = sys.modules.get("Plugins.Extensions.HdsWebControl.plugin")
	session = getattr(module, "_sesiune", None)
	dialog = getattr(session, "current_dialog", None)
	name = type(dialog).__name__ if dialog is not None else ""
	result = {"screen_class": name, "menu_ids": [], "menu_complet": False}
	if name not in ("MainMenu", "Menu"):
		return result
	try:
		rows = getattr(dialog, "_flatlist", None)
		if not isinstance(rows, (list, tuple)) or len(rows) > 64:
			return result
		start = dialog._inceputIntrari()
		if type(start) is not int or not 0 <= start <= len(rows):
			return result
		ids = [row[2] for row in rows[start:]]
		if not all(isinstance(value, str) and len(value) <= 128 for value in ids):
			return result
		result.update(menu_ids=ids, menu_complet=True)
	except Exception:
		pass
	return result


class Observer:
	def __init__(self, mapper, name):
		if not NUME.fullmatch(name):
			raise ValueError("device")
		if mapper.getCaptureMode() != mapper.captureOff:
			raise ValueError("busy")
		self.mapper, self.name = mapper, name
		self.last_seq = mapper.getLastSequence()
		self.active, self.blocked = False, False
		self.reason = ""
		self.own_events = []
		self.external_count = 0
		self.end_reason = None
		self.capture_start = time.monotonic()
		self.connections = []
		try:
			for signal, callback in ((mapper.rawKey, self.raw), (mapper.captureEnded, self.ended), (mapper.mouseEvent, self.mouse)):
				signal.get().append(callback)
				self.connections.append((signal, callback))
			self.active = True
			if not mapper.setCapture(mapper.captureListen, 0, 120, 120):
				raise ValueError("capture")
		except Exception:
			self.stop()
			raise


	def raw(self, *args):
		try:
			for row in self.mapper.getEvents(self.last_seq):
				seq, stamp, device, key, phase = row[:5]
				self.last_seq = max(self.last_seq, seq)
				web = bool(_injections and _injections[-1].accept(seq, device, key, phase))
				if device == self.name or web:
					self.own_events.append({"seq": seq, "native_ms": stamp, "key": key, "phase": phase, "origin": "web" if web else "input"})
					del self.own_events[:-64]
				else:
					self.external_count += 1
					self.blocked, self.reason = True, "external_input"
		except Exception:
			self.blocked, self.reason = True, "observer_error"


	def mouse(self, *args):
		self.external_count += 1
		self.blocked, self.reason = True, "mouse_input"


	def ended(self, *args):
		self.end_reason = args[0] if args and type(args[0]) is int else None
		self.active = False
		self.blocked, self.reason = True, "capture_ended"


	def state(self):
		if self.active:
			if self.mapper.getCaptureMode() != self.mapper.captureListen:
				self.active = False
				self.blocked, self.reason = True, "capture_changed"
			else:
				# Renewing the same captureListen DOES NOT interrupt observation and DOES
				# NOT clear the queue/held keys (fresh=false in the native reader). Limit
				# ramane120s if the client no longer requests the status.
				if time.monotonic() - self.capture_start >= 50:
					if not self.mapper.setCapture(self.mapper.captureListen, 0, 120, 120):
						self.blocked, self.reason = True, "capture_renew_failed"
					else:
						self.capture_start = time.monotonic()
				self.mapper.touch()
		return dict({"active": self.active, "blocked": self.blocked, "reason": self.reason,
			"external_count": self.external_count, "capture_end_reason": self.end_reason, "own_events": list(self.own_events),
			"device_open": self.name in self.mapper.getDevices(), "last_seq": self.last_seq}, **screen_state())


	def stop(self):
		was_active, self.active = self.active, False
		for signal, callback in self.connections:
			try:
				signal.get().remove(callback)
			except ValueError:
				pass
		self.connections.clear()
		if was_active and self.mapper.getCaptureMode() == self.mapper.captureListen:
			self.mapper.setCapture(self.mapper.captureOff, 0, 0, 0)


class Injection:
	def __init__(self, observer, key, phase):
		self.observer, self.key, self.phase = observer, key, phase
		self.seq = observer.mapper.getLastSequence() + 1
		self.seen, self.long_seen = False, False


	def accept(self, seq, device, key, phase):
		if self.seen or seq != self.seq or device != NATIVE_DEVICE or key != self.key:
			return False
		if phase == 3 and self.phase == 2 and not self.long_seen:
			self.long_seen = True
		elif phase == self.phase:
			self.seen = True
		else:
			return False
		self.seq += 1
		return True


@contextmanager
def native_injection(key, phase):
	observer = _observer
	if observer is None:
		yield
		return
	if _web_owner != observer.name:
		observer.external_count += 1
		observer.blocked, observer.reason = True, "external_web_command"
		yield
		return
	frame = Injection(observer, key, phase)
	_injections.append(frame)
	try:
		yield
	finally:
		_injections.pop()
		if not frame.seen:
			observer.blocked, observer.reason = True, "missing_native_event"


def run_web(name, function):
	global _web_owner
	observer = _observer
	if observer is None or name != observer.name or not observer.state()["active"] or observer.blocked:
		raise ValueError("observer")
	if NATIVE_DEVICE not in observer.mapper.getDevices():
		raise ValueError("native_device")
	previous, _web_owner = _web_owner, name
	try:
		result = function()
		if observer.blocked:
			raise ValueError("external_input")
		return result
	finally:
		_web_owner = previous


def action(mode, name):
	global _observer
	if mode == "start":
		if _observer is not None:
			if _observer.state()["active"]:
				raise ValueError("busy")
			_observer.stop()
			_observer = None
		from enigma import eRCMapper
		_observer = Observer(eRCMapper.getInstance(), name)
		return _observer.state()
	if _observer is None or name != _observer.name:
		raise ValueError("device")
	if mode == "state":
		return _observer.state()
	if mode == "stop":
		result = _observer.state()
		_observer.stop()
		_observer = None
		result["active"] = False
		return result
	raise ValueError("action")
