# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""HD51 driver code-set selection, with timed rollback shared by TV and web."""
import json
import os
import secrets
import tempfile
import time


def N_(text):
	return text


CHOICES = ((8, N_("VU+ (code 0001)")), (16, N_("HD51 (original)")),
	(18, N_("Formuler F1 / F3 / F4")), (20, N_("Zgemma Star S / 2S / H1 / H2")),
	(21, N_("Zgemma H.2S / H.2H / H3 / H5 / H7")))
MODELS = ("hd51", "ax51", "mutant51")
NODE = "/proc/stb/ir/rc/type"
SETTINGS = "/etc/enigma2/hds-remote-ir.json"
HELP = N_("Choose the infrared remote code set. Test the new remote and confirm within 20 seconds; otherwise the previous code set returns automatically. Bluetooth pairing and USB button learning are separate options.")


def model():
	from Tools.StbHardware import getBoxProc
	return getBoxProc().strip().lower()


def _read(path):
	if os.path.islink(path):
		raise ValueError("symlink")
	with open(path, encoding="ascii") as f:
		value = f.read(2049)
	if len(value) > 2048:
		raise ValueError("size")
	return value


def _json(path):
	try:
		value = json.loads(_read(path))
		return value if isinstance(value, dict) else {}
	except (OSError, ValueError):
		return {}


def _atomic(path, value):
	directory = os.path.dirname(path)
	if os.path.islink(directory) or os.path.islink(path):
		raise ValueError("symlink")
	fd, temporary = tempfile.mkstemp(prefix=".hds-ir-", dir=directory)
	try:
		with os.fdopen(fd, "w", encoding="ascii") as f:
			json.dump(value, f, sort_keys=True)
			f.flush()
			os.fsync(f.fileno())
		os.replace(temporary, path)
	finally:
		if os.path.exists(temporary):
			os.unlink(temporary)


class Controller:
	def __init__(self, node=NODE, settings=SETTINGS, get_model=model, clock=time.monotonic, timer=None):
		self.node, self.settings, self.get_model, self.clock = node, settings, get_model, clock
		self.pending_file = settings + ".pending"
		self.pending = None
		self.timer = timer
		self.message = ""

	def current(self):
		text = _read(self.node).strip()
		if not text.isdecimal() or not 0 <= int(text) <= 255:
			raise ValueError("driver")
		return int(text)

	def available(self):
		try:
			return self.get_model() in MODELS and self.current() in {key for key, title in CHOICES}
		except (OSError, ValueError):
			return False

	def _write(self, value):
		if type(value) is not int or not 0 <= value <= 255 or os.path.islink(self.node):
			raise ValueError("driver")
		with open(self.node, "w", encoding="ascii") as f:
			f.write(str(value) + "\n")
		if self.current() != value:
			raise ValueError("readback")

	def _stored(self):
		d = _json(self.settings)
		if d.get("model") != self.get_model() or type(d.get("enabled")) is not bool:
			return {}
		if d.get("type") not in {key for key, title in CHOICES} or type(d.get("original")) is not int:
			return {}
		if d["original"] not in dict(CHOICES):
			return {}
		return d

	def state(self):
		self.tick()
		stored = self._stored()
		available = self.available()
		message = self.message or (N_("This receiver does not expose the supported HD51 infrared code-set interface.") if not available else "")
		return {"available": available, "enabled": stored.get("enabled", False),
			"type": self.pending["type"] if self.pending else stored.get("type", 16),
			"choices": list(CHOICES), "pending": self.pending is not None,
			"remaining": max(0, int(self.pending["deadline"] - self.clock() + 0.999)) if self.pending else 0,
			"message": message, "help": HELP}

	def begin(self, enabled, kind):
		if self.pending or type(enabled) is not bool or type(kind) is not int or kind not in dict(CHOICES):
			return False
		if not self.available():
			self.message = N_("This receiver does not expose the supported HD51 infrared code-set interface.")
			return False
		try:
			old = self.current()
		except (OSError, ValueError):
			self.message = N_("This receiver does not expose the supported HD51 infrared code-set interface.")
			return False
		stored = self._stored()
		original = stored.get("original", old)
		target = kind if enabled else original
		d = {"model": self.get_model(), "enabled": enabled, "type": kind, "original": original,
			"previous": old, "target": target, "ticket": secrets.token_hex(12)}
		try:
			_atomic(self.pending_file, d)
			self.pending = dict(d, deadline=self.clock() + 20)
			if self.timer is None:
				from enigma import eTimer
				self.timer = eTimer()
				self.timer.callback.append(self.tick)
			self.timer.start(250, False)
			self._write(target)
		except (OSError, ValueError, ImportError, RuntimeError):
			if self.cancel():
				self.message = N_("The infrared code set could not be applied. The previous setting is restored.")
			return False
		self.message = N_("Test the new remote now. Keep this code set only if its buttons work.")
		return True

	def tick(self):
		if self.pending and self.clock() >= self.pending["deadline"]:
			if self.cancel():
				self.message = N_("Confirmation expired. The previous infrared code set is restored.")

	def _finish(self):
		self.pending = None
		if self.timer:
			self.timer.stop()
		try:
			os.unlink(self.pending_file)
		except OSError:
			# A retained recovery record is safe: startup restores it before applying the confirmed setting.
			pass

	def cancel(self, ticket=None):
		p = self.pending
		if ticket is not None and (not p or ticket != p.get("ticket")):
			return False
		if not p:
			return True
		try:
			if self.current() == p["target"]:
				self._write(p["previous"])
		except (OSError, ValueError):
			if self.timer:
				self.timer.stop()
			self.message = N_("The driver did not restore the previous infrared code set. Restart the interface to retry recovery.")
			return False
		self._finish()
		return True

	def confirm(self, ticket=None):
		self.tick()
		p = self.pending
		if p is None or ticket is not None and ticket != p.get("ticket"):
			return False
		try:
			if self.current() != p["target"]:
				self.cancel()
				return False
			_atomic(self.settings, {k: p[k] for k in ("model", "enabled", "type", "original")})
			self._finish()
		except (OSError, ValueError):
			if self.cancel():
				self.message = N_("The infrared setting could not be saved. The previous setting is restored.")
			return False
		self.message = N_("Infrared remote setting saved.")
		return True

	def startup(self):
		if self.get_model() not in MODELS:
			return
		p = _json(self.pending_file)
		if p:
			if (p.get("model") != self.get_model() or type(p.get("previous")) is not int or
					type(p.get("target")) is not int or p["previous"] not in dict(CHOICES) or
					p["target"] not in dict(CHOICES) or p.get("type") not in dict(CHOICES) or
					type(p.get("enabled")) is not bool or p.get("original") not in dict(CHOICES) or
					not isinstance(p.get("ticket"), str) or len(p["ticket"]) != 24):
				return
			self.pending = dict(p, deadline=self.clock() - 1)
			if not self.cancel():
				return
		d = self._stored()
		if d and self.available():
			self._write(d["type"] if d["enabled"] else d["original"])


_CONTROLLER = None


def controller():
	global _CONTROLLER
	if _CONTROLLER is None:
		_CONTROLLER = Controller()
	return _CONTROLLER
