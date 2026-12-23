# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Work without start confirmation expected by the interface loop."""
import _thread
import threading


class FirScurt:
	def __init__(self, functie, args=(), nume="HdsLucru"):
		self._gata = threading.Event()
		self._functie, self._args, self._nume = functie, args, nume
		_thread.start_new_thread(self._ruleaza, ())

	def _ruleaza(self):
		threading.current_thread().name = self._nume
		try:
			self._functie(*self._args)
		finally:
			self._functie = self._args = None
			self._gata.set()

	def is_alive(self):
		return not self._gata.is_set()

	def join(self, timeout=None):
		return self._gata.wait(timeout)
