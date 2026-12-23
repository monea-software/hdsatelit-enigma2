# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Pages load their resources on the first request, on the reactor thread.

At boot, only addresses are bound. Configuration, eTimer and enigma2
objects remain on the main thread; no page module is imported on a worker.
"""
import importlib


def rute(nume, chei, fabrica, resource, pagini=None):
	lot = []

	class Negasit(resource.Resource):
		isLeaf = True

		def render(self, request):
			request.setResponseCode(404)
			return b""

	def citeste():
		if not lot:
			modul = importlib.import_module("." + nume, __package__) if __package__ else importlib.import_module(nume)
			# We store only a complete construction; an error leaves resumption possible.
			lot.append(fabrica(modul))
		return lot[0]

	class ResursaAmanata(resource.Resource):
		def __init__(self, parte, cheie=None):
			resource.Resource.__init__(self)
			self.parte = parte
			self.cheie = cheie

		def _resursa(self):
			rez = citeste()[self.parte]
			if self.cheie is not None:
				rez = rez.get(self.cheie)
			return rez if rez is not None else Negasit()

		@property
		def isLeaf(self):
			return self._resursa().isLeaf

		def getChildWithDefault(self, path, request):
			return self._resursa().getChildWithDefault(path, request)

		def render(self, request):
			return self._resursa().render(request)

	api = {k: ResursaAmanata(0, k) for k in chei}
	pagina = ResursaAmanata(1) if pagini is None else {k: ResursaAmanata(1, k) for k in pagini}
	return api, pagina
