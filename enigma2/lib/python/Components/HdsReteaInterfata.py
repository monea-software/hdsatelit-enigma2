# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Termen de rezerva pentru conexiunile fara termen ale extensiilor observate pe interfata."""
import socket
import sys
import threading

TERMEN_S = 3.0
_MODULE = ('Plugins.Extensions.Mizou1984Store', 'Plugins.Extensions.EnigmaTranslate')
_initializare = getattr(socket.socket.__init__, '_hdsOriginal', socket.socket.__init__)
_principal = threading.main_thread().ident


def _extensie():
	cadru = sys._getframe(1)
	try:
		for _ in range(32):
			if cadru is None:
				break
			nume = cadru.f_globals.get('__name__', '')
			if isinstance(nume, str) and any(nume == m or nume.startswith(m + '.') for m in _MODULE):
				return True
			cadru = cadru.f_back
		return False
	finally:
		del cadru


def _cuTermen(self, family=-1, type=-1, proto=-1, fileno=None):
	_initializare(self, family, type, proto, fileno)
	# Descriptori imprumutati, socluri locale, UDP, fire de lucru si termenele explicite raman cum sunt.
	if (fileno is None and threading.get_ident() == _principal
		and self.family in (socket.AF_INET, socket.AF_INET6)
		and self.type == socket.SOCK_STREAM and self.gettimeout() is None and _extensie()):
		self.settimeout(TERMEN_S)


def pazeste():
	# Metoda aceleiasi clase: raman valabile aliasurile importate de SSL sau de extensii inainte de instalare.
	if not getattr(socket.socket.__init__, '_hdsTermenInterfata', False):
		_cuTermen._hdsTermenInterfata = True
		_cuTermen._hdsOriginal = _initializare
		socket.socket.__init__ = _cuTermen


def _copieDate(date, adancime=0):
	"""Fotografie numai din date; obiectele native nu ajung la lucrator."""
	if adancime > 8:
		raise ValueError('date prea adanci')
	if type(date) in (str, bytes, int, float, bool, type(None)):
		return date
	if type(date) is dict and len(date) <= 1024:
		return {_copieDate(k, adancime + 1): _copieDate(v, adancime + 1) for k, v in date.items()}
	if type(date) in (list, tuple) and len(date) <= 1024:
		return type(date)(_copieDate(v, adancime + 1) for v in date)
	raise ValueError('obiect in afara fotografiei')


def adapteazaMizou(modul, fir=None, interfata=None):
	"""Verificarea versiunii: helperul de retea pe lucrator, metoda originala de afisare pe interfata.
	Nu schimba fisierele extensiei si nu inlocuieste rezultatul primit de la server.
	"""
	import types
	helper = getattr(modul, 'fetch_live_plugin_version', None)
	if not isinstance(helper, types.FunctionType):
		return 0
	if fir is None:
		import _thread
		fir = lambda f: _thread.start_new_thread(f, ())
	if interfata is None:
		from twisted.internet import reactor
		interfata = reactor.callFromThread

	def inveleste(original):
		if original.__code__.co_argcount != 1 or original.__globals__.get('fetch_live_plugin_version') is not helper:
			return original

		def verifica(self):
			if threading.get_ident() != _principal:
				return original(self)
			if getattr(self, 'mode', 'plugins') != 'plugins':
				return original(self)
			stare = getattr(self, '_hdsVersiuneRetea', None)
			if stare is None:
				if not isinstance(getattr(self, 'onClose', None), list):
					return original(self)
				stare = {'ocupat': False, 'inchis': False, 'reia': False}
				self._hdsVersiuneRetea = stare
				self.onClose.append(lambda: stare.__setitem__('inchis', True))
			if stare['inchis']:
				return
			if stare['ocupat']:
				stare['reia'] = True
				return
			try:
				ales = self['list'].getCurrent()
			except Exception:
				return original(self)
			if isinstance(ales, (tuple, list)) and len(ales) > 1:
				ales = ales[1]
			if not isinstance(ales, dict):
				return original(self)
			try:
				foto = _copieDate(ales)
			except ValueError:
				return original(self)
			stare['ocupat'] = True

			def gata(bun, valoare):
				stare['ocupat'] = False
				if stare['inchis']:
					return
				if stare['reia']:
					stare['reia'] = False
					verifica(self)
					return
				curent = self['list'].getCurrent()
				if isinstance(curent, (tuple, list)) and len(curent) > 1:
					curent = curent[1]
				if curent is not ales or ales != foto:
					return
				mediu = original.__globals__
				if mediu.get('fetch_live_plugin_version') is not helper:
					return
				def raspuns(date):
					if date is not ales:
						return helper(date)
					if not bun:
						raise valoare
					return valoare
				mediu['fetch_live_plugin_version'] = raspuns
				try:
					original(self)
				finally:
					mediu['fetch_live_plugin_version'] = helper

			def lucreaza():
				try:
					valoare = helper(foto)
				except Exception as exc:
					interfata(gata, False, exc)
				else:
					interfata(gata, True, valoare)
			try:
				fir(lucreaza)
			except Exception:
				stare['ocupat'] = False
				return original(self)

		verifica.__name__ = original.__name__
		verifica._hdsReteaFundal = True
		return verifica

	numar = 0
	for cls in list(vars(modul).values()):
		if not isinstance(cls, type) or cls.__module__ != modul.__name__:
			continue
		original = vars(cls).get('refreshSelectedPluginLiveVersion')
		if not isinstance(original, types.FunctionType) or getattr(original, '_hdsReteaFundal', False):
			continue
		nou = inveleste(original)
		if nou is not original:
			cls.refreshSelectedPluginLiveVersion = nou
			numar += 1
	return numar
