# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Textul consolei externe se decodeaza incremental, separat pentru fiecare comanda."""
from codecs import getincrementaldecoder
from functools import wraps
from weakref import ref


def adapteaza(modul):
	clasa = getattr(modul, "Console", None)
	if not isinstance(clasa, type) or not all(callable(getattr(clasa, cheie, None)) for cheie in ("__init__", "dataAvail", "runFinished")):
		return False
	if getattr(clasa.dataAvail, "hdsConsolaPlugin", False):
		return False
	initializare, date, terminat = clasa.__init__, clasa.dataAvail, clasa.runFinished

	def rest(self):
		decoder = getattr(self, "_hdsDecoderText", None)
		self._hdsDecoderText = None
		if decoder is not None:
			text = decoder.decode(b"", final=True)
			if text:
				date(self, text)

	@wraps(initializare)
	def construieste(self, *args, **kwargs):
		self._hdsDecoderText = None
		self._hdsConsolaInchisa = False
		initializare(self, *args, **kwargs)
		posesor = ref(self)
		def inchide():
			ecran = posesor()
			if ecran is not None:
				ecran._hdsConsolaInchisa = True
				ecran._hdsDecoderText = None
		if isinstance(getattr(self, "onClose", None), list):
			self.onClose.append(inchide)

	@wraps(date)
	def primeste(self, continut):
		if getattr(self, "_hdsConsolaInchisa", False):
			return None
		if isinstance(continut, bytes):
			decoder = getattr(self, "_hdsDecoderText", None)
			if decoder is None:
				decoder = self._hdsDecoderText = getincrementaldecoder("utf-8")("replace")
			text = decoder.decode(continut)
			return date(self, text) if text else None
		rest(self)
		return date(self, continut)

	@wraps(terminat)
	def incheie(self, *args, **kwargs):
		if getattr(self, "_hdsConsolaInchisa", False):
			return None
		rest(self)
		return terminat(self, *args, **kwargs)

	primeste.hdsConsolaPlugin = True
	clasa.__init__, clasa.dataAvail, clasa.runFinished = construieste, primeste, incheie
	return True
