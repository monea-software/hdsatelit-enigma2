# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Paginile isi incarca resursele la prima cerere, pe firul reactorului.

La pornire se leaga numai adresele. Configurarea, eTimer si obiectele enigma2
raman pe firul principal; niciun modul de pagina nu se importa pe un lucrator.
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
			# Memoram numai o constructie intreaga; o eroare lasa posibila reluarea.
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
