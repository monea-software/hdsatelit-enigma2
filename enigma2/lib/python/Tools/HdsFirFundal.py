# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Lucrator daemon fara asteptarea confirmarii de pornire pe interfata."""
import _thread
import threading


class FirFundal:
	def __init__(self, target, name):
		self.target = target
		self.name = name
		self.daemon = True
		self.ident = self.native_id = None
		self._pornit = False
		self._gata = threading.Event()

	def start(self):
		if self._pornit:
			raise RuntimeError("Firul a fost deja pornit")
		self._pornit = True
		try:
			_thread.start_new_thread(self._ruleaza, ())
		except BaseException:
			self._gata.set()
			raise

	def _ruleaza(self):
		self.ident = threading.get_ident()
		self.native_id = threading.get_native_id()
		try:
			self.target()
		finally:
			self.target = None
			self._gata.set()

	def is_alive(self):
		return self._pornit and not self._gata.is_set()

	def join(self, timeout=None):
		if not self._pornit or self.ident == threading.get_ident():
			raise RuntimeError("Asteptare nevalida a firului")
		self._gata.wait(timeout)
