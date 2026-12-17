# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Reluarea afisarii programarii dupa terminarea unei comenzi externe, fara somn pe GUI."""
import dis
from functools import wraps
from types import CodeType
from weakref import ref


def _contract(functie):
	cod = getattr(functie, "__code__", None)
	if cod is None or cod.co_argcount != 4 or cod.co_kwonlyargcount or cod.co_flags & (4 | 8 | 32 | 128 | 512):
		return False
	if set(cod.co_names) != {"print", "sleep", "on_init_cron"}:
		return False
	if any(isinstance(v, CodeType) for v in cod.co_consts):
		return False
	numere = [v for v in cod.co_consts if isinstance(v, (int, float))]
	if numere != [3]:
		return False
	instructiuni = list(dis.get_instructions(functie))
	if any("JUMP" in i.opname or i.opname.startswith(("STORE", "DELETE", "YIELD", "RAISE", "FOR_ITER")) for i in instructiuni):
		return False
	return [i.arg for i in instructiuni if i.opname == "CALL"] == [1, 1, 0]


class _Reluare(object):
	def __init__(self, ecran, ceas):
		self.ecran = ref(ecran)
		self.ceas = ceas
		self.timer = None
		self.callback = None
		self.generatie = 0
		self.inchis = False

	def _elibereaza(self):
		timer, callback = self.timer, self.callback
		self.timer = self.callback = None
		if timer is not None:
			timer.stop()
			if callback in timer.callback:
				timer.callback.remove(callback)

	def anuleaza(self):
		self.inchis = True
		self.generatie += 1
		self._elibereaza()

	def programeaza(self):
		if self.inchis:
			return
		self.generatie += 1
		generatie = self.generatie
		self._elibereaza()
		self.timer = self.ceas()
		self.callback = lambda: self._gata(generatie)
		self.timer.callback.append(self.callback)
		self.timer.start(3000, True)

	def _gata(self, generatie):
		if self.inchis or generatie != self.generatie:
			return
		self._elibereaza()
		ecran = self.ecran()
		if ecran is not None and getattr(ecran, "_hdsCronReluare", None) is self:
			ecran.on_init_cron()


def adapteaza(modul):
	clasa = getattr(modul, "MainMenus", None)
	original = getattr(clasa, "startStopCallback", None)
	if getattr(original, "hdsPanelCron", False) or not _contract(original):
		return False
	from enigma import eTimer

	@wraps(original)
	def terminat(self, result, retval, extra_args=None):
		if not getattr(self, "__dict__", None):
			return
		inchidere = getattr(self, "onClose", None)
		if not isinstance(inchidere, list):
			return original(self, result, retval, extra_args)
		reluare = getattr(self, "_hdsCronReluare", None)
		if reluare is None:
			reluare = self._hdsCronReluare = _Reluare(self, eTimer)
			inchidere.append(reluare.anuleaza)
		reluare.programeaza()

	terminat.hdsPanelCron = True
	clasa.startStopCallback = terminat
	return True
