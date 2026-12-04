# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Pregatirea bibliotecilor proprii de date, fara initializarea serviciilor sau GUI."""
MODULE = ('Tools.HdsFirFundal', 'xml.etree.ElementTree', 'Components.HdsJurnalSistem', 'Components.HdsTransmisie',
	'Plugins.Extensions.HdsWebControl.traducere_pagini')
_pornit = False
_gata = False


def pregateste():
	global _pornit
	if _pornit or _gata:
		return False
	_pornit = True
	def lucru():
		global _pornit, _gata
		try:
			from importlib import import_module
			for nume in MODULE:
				try:
					import_module(nume)
				except Exception as e:
					print('[HdsImportDate] %s: %s' % (nume, type(e).__name__))
			_gata = True
		finally:
			_pornit = False
	try:
		import _thread
		_thread.start_new_thread(lucru, ())
	except Exception:
		_pornit = False
		return False
	return True
