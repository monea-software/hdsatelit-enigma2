# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Faze native 0/2/1 pentru o singura tasta web tinuta, cu eliberare la pierderea clientului."""
import time

TERMEN_MS = 1000
_motor = None


class Tinere:
	def __init__(self, inject, timer, clock=time.monotonic_ns):
		self.inject, self.timer, self.clock = inject, timer, clock
		self.key = None
		timer.callback.append(self.release)


	def release(self):
		key, self.key = self.key, None
		self.timer.stop()
		if key is not None:
			self.inject(key, 1)


	def event(self, key, phase):
		if not isinstance(key, int) or isinstance(key, bool) or not 0 < key <= 767 or not isinstance(phase, int) or isinstance(phase, bool) or phase not in (0, 1, 2):
			raise ValueError("command/flag")
		if phase == 0:
			self.release()
			self.key = key
		elif self.key != key:
			raise ValueError("tasta nu este apasata")
		stamp = self.clock()
		try:
			if phase == 1:
				self.release()
			else:
				self.timer.start(TERMEN_MS, True)
				self.inject(key, phase)
		except Exception:
			self.release()
			raise
		return {"flag": phase, "intrare_nativa_monoton_ns": stamp}


def event(key, phase):
	global _motor
	if _motor is None:
		from enigma import eTimer, eRCMapper
		mapper = eRCMapper.getInstance()
		if mapper is None:
			raise RuntimeError("mapper")
		from . import observator_intrare
		def inject(key, phase):
			with observator_intrare.native_injection(key, phase):
				mapper.inject(key, phase)
		_motor = Tinere(inject, eTimer())
		import atexit
		atexit.register(_motor.release)
	return _motor.event(key, phase)


def cancel():
	if _motor is not None:
		_motor.release()
