# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Preparing the extension's local background, without GUI references on the worker."""
import hashlib
import threading
import time
import weakref

SHA_HOME = '33e29c481419c7d678825b62ca4235839412aaa71228dce351a08e75cd1efcd4'


def adapteaza(modul, timer=None):
	if modul.__name__ != 'Plugins.Extensions.UltraStalker.ui_screens_home':
		return False
	cls = getattr(modul, 'PortalHomeScreen', None)
	if cls is None or getattr(cls, '_hdsFundalLocal', False):
		return False
	try:
		cale = modul.__file__
		if cale.endswith('.pyc'):
			cale = cale[:-1]
		with open(cale, 'rb') as f:
			date = f.read(2 * 1024 * 1024 + 1)
		if hashlib.sha256(date).hexdigest() != SHA_HOME:
			return False
		original = cls._local_home_hero_fallback
		citeste = modul._build_local_home_hero_fallback
	except (AttributeError, OSError, TypeError):
		return False
	from Components.HdsDateFundal import Citire
	from copy import deepcopy
	principal = threading.get_ident()
	stare = {'ocupat': False, 'gata': None, 'ceas': 0.0, 'asteapta': {}}

	def publica(date, eroare):
		stare['ocupat'] = False
		stare['gata'], stare['ceas'] = date, time.monotonic()
		asteapta, stare['asteapta'] = stare['asteapta'], {}
		if eroare or not date:
			return
		for ref, precedent in asteapta.values():
			owner = ref()
			if (owner is not None and not getattr(owner, '_screen_closed', False)
				and getattr(owner, '_hero_data', None) is precedent):
				owner._apply_home_hero(deepcopy(date))

	serviciu = Citire(citeste, publica, timer=timer)
	def fallback(self):
		if threading.get_ident() != principal:
			return original(self)
		if stare['gata'] is not None and 0 <= time.monotonic() - stare['ceas'] < 30:
			return deepcopy(stare['gata'])
		ident = id(self)
		if not getattr(self, '_hdsFundalLegat', False):
			self._hdsFundalLegat = True
			self.onClose.append(lambda: stare['asteapta'].pop(ident, None))
		stare['asteapta'][ident] = (weakref.ref(self), getattr(self, '_hero_data', None))
		if not stare['ocupat']:
			stare['ocupat'] = True
			serviciu.cere()
		return None

	cls._local_home_hero_fallback = fallback
	cls._hdsFundalLocal = True
	return True
