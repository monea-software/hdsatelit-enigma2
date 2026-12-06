# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Rezultate de cautare valabile numai cat se construieste un ecran."""
from contextvars import ContextVar
from functools import wraps
from _thread import get_ident

_cautari = ContextVar("hds_cautari_tema", default=None)
MAX_INTRARI = 2048
_generatie = 0


class _Fotografie(dict):
	def __init__(self):
		self.fir = get_ident()
		self.generatie = _generatie


def invalideaza():
	"""Instalarea invalideaza si fotografiile ecranelor deja in constructie."""
	global _generatie
	_generatie += 1


def peEcran(functie):
	@wraps(functie)
	def apel(*args, **kwargs):
		# Inclusiv un ecran deschis din constructorul altuia are fotografia lui.
		semn = _cautari.set(_Fotografie())
		try:
			return functie(*args, **kwargs)
		finally:
			_cautari.reset(semn)
	return apel


def retine(fel, cheie, functie, *args):
	memorie = _cautari.get()
	if memorie is None or memorie.fir != get_ident():
		return functie(*args)
	if memorie.generatie != _generatie:
		memorie.clear()
		memorie.generatie = _generatie
	cheie = (fel, cheie)
	if cheie in memorie:
		return memorie[cheie]
	rezultat = functie(*args)
	if len(memorie) < MAX_INTRARI:
		memorie[cheie] = rezultat
	return rezultat


def ecraneNumite(radacina, nume):
	memorie = _cautari.get()
	if memorie is None or memorie.fir != get_ident():
		return radacina.findall("screen")
	def index():
		rez = {}
		for ecran in radacina.findall("screen"):
			rez.setdefault(ecran.attrib.get("name", ""), []).append(ecran)
		return rez
	return retine("ecrane_numite", radacina, index).get(nume, ())
