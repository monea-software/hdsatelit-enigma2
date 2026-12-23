# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Reserve term for connections without term of extensions observed on interface."""
import socket
import sys
import threading
import time

TERMEN_S = 3.0
# An extension keeps the timeout it asked for, up to here; TERMEN_S stays for the skin and for the names asked by the image.
TERMEN_EXTENSIE_S = 30.0
_COMPONENTE_LENTE = ('Components.Renderer.LukaPosterX',)
_MODULE_LENTE = ('Plugins.Extensions.ZDFMediathek', 'Plugins.Extensions.XKlass',
	'Plugins.Extensions.XStreamity', 'Plugins.Extensions.CiefpSettingsDownloader') + _COMPONENTE_LENTE
_MODULE_LENTE += ('Plugins.Extensions.Live2Bouquet', 'Plugins.Extensions.EPGTranslatorNG',
	'Plugins.Extensions.EPGTranslator',
	'Plugins.Extensions.mmPicons', 'Plugins.Extensions.ChocholousekPicons',
	'Plugins.Extensions.PomBiss', 'Plugins.Extensions.CiefpOscamEditor',
	'Plugins.Extensions.AJPan', 'Plugins.Extensions.BouquetMakerXtream', 'Plugins.Extensions.NGsetting')
_MODULE = ('Plugins.Extensions.Mizou1984Store', 'Plugins.Extensions.EnigmaTranslate') + _MODULE_LENTE
_initializare = getattr(socket.socket.__init__, '_hdsOriginal', socket.socket.__init__)
_termenOriginal = getattr(socket.socket.settimeout, '_hdsOriginal', socket.socket.settimeout)
_dnsOriginal = getattr(socket.getaddrinfo, '_hdsOriginal', socket.getaddrinfo)
_defaultOriginal = getattr(socket.setdefaulttimeout, '_hdsOriginal', socket.setdefaulttimeout)
RESTITUIRE_S = 30.0
TERMEN_RESTITUIT_S = 10.0      # returns here when before there was no default term: plugin connections without term do not remain without limit
_defaultLacat = threading.Lock()
_defaultStare = {}
_principal = threading.main_thread().ident
_dnsLacat = threading.Lock()
_dnsCereri = {}
_dnsCache = {}
MAX_DNS = 8
MAX_CACHE_DNS = 32
VALABIL_DNS_S = 30.0
_dnsErori = {}
EROARE_DNS_S = 10.0            # RCZ1412A: a failed resolution requested from interface responds the same, immediately, that long


def _extensie(module=None):
	module = _MODULE if module is None else module
	cadru = sys._getframe(1)
	try:
		for _ in range(32):
			if cadru is None:
				break
			nume = cadru.f_globals.get('__name__', '')
			if isinstance(nume, str) and any(nume == m or nume.startswith(m + '.') for m in module):
				return True
			cadru = cadru.f_back
		return False
	finally:
		del cadru


def _lucratorParalelExtern():
	"""Only works of extensions run by standard ThreadPoolExecutor."""
	if threading.get_ident() == _principal:
		return False
	cadru = sys._getframe(1)
	extensie = lucrator = False
	try:
		for _ in range(48):
			if cadru is None:
				break
			nume = cadru.f_globals.get('__name__', '')
			if isinstance(nume, str) and nume.startswith('Plugins.Extensions.'):
				extensie = True
			if nume == 'concurrent.futures.thread' and cadru.f_code.co_name == '_worker':
				lucrator = True
			if extensie and lucrator:
				return True
			cadru = cadru.f_back
	finally:
		del cadru
	return False


def _cuTermen(self, family=-1, type=-1, proto=-1, fileno=None):
	_initializare(self, family, type, proto, fileno)
	# Borrowed descriptors, local sockets, UDP and other threads remain as they are.
	if (fileno is None
		and self.family in (socket.AF_INET, socket.AF_INET6)
		and self.type == socket.SOCK_STREAM and self.gettimeout() is None
		and ((threading.get_ident() == _principal and _extensie()) or _lucratorParalelExtern())):
		self.settimeout(TERMEN_EXTENSIE_S)


def _seteazaTermen(self, valoare):
	if (self.family in (socket.AF_INET, socket.AF_INET6)
		and self.type == socket.SOCK_STREAM and (valoare is None or valoare > TERMEN_S)
		and ((threading.get_ident() == _principal and _extensie(_MODULE_LENTE)) or _lucratorParalelExtern())):
		limita = TERMEN_S if threading.get_ident() == _principal and _extensie(_COMPONENTE_LENTE) else TERMEN_EXTENSIE_S
		valoare = limita if valoare is None else min(valoare, limita)
	return _termenOriginal(self, valoare)


def _numeric(args, kwargs):
	"""Address is already numeric (or missing): getaddrinfo does not ask DNS server, responds immediately."""
	gazda = args[0] if args else kwargs.get('host')
	flags = args[5] if len(args) > 5 else kwargs.get('flags', 0)
	if gazda is None or (isinstance(flags, int) and flags & getattr(socket, 'AI_NUMERICHOST', 0)):
		return True
	if isinstance(gazda, bytes):
		try:
			gazda = gazda.decode('ascii')
		except UnicodeError:
			return False
	if not isinstance(gazda, str):
		return False
	for familie in (socket.AF_INET, getattr(socket, 'AF_INET6', None)):
		if familie is None:
			continue
		try:
			socket.inet_pton(familie, gazda.split('%', 1)[0])
			return True
		except (OSError, ValueError, AttributeError):
			pass
	return False


def _eroareRecenta(cheie, acum):
	"""RCZ1412A: the requested resolution from the interface thread failed at most EROARE_DNS_S seconds ago: same error, immediately."""
	veche = _dnsErori.get(cheie)
	if veche is None:
		return None
	if 0 <= acum - veche[0] < EROARE_DNS_S:
		return veche[1]
	_dnsErori.pop(cheie, None)
	return None


def _dnsCuTermen(*args, **kwargs):
	# RCZ1412A (14.12.2026, receiver reports 0.8.0: main thread busy 6-10 s in socket.getaddrinfo <- _dnsCuTermen,
	# 14 receivers, main thread in poll, CPU 8%): on the interface thread, the timeout was only for plugins in
	# _MODULE_LENTE; the rest (image code, urllib/requests called from screens and actions) waited for the system
	# resolver up to 10 s when DNS does not respond. Now any name requested from the interface thread is resolved
	# on a thread, with a timeout; the delayed response remains cached, so the second attempt finds it.
	interfata = threading.get_ident() == _principal
	if not ((interfata and not _numeric(args, kwargs)) or _lucratorParalelExtern()):
		return _dnsOriginal(*args, **kwargs)
	try:
		cheie = (args, tuple(sorted(kwargs.items())))
		hash(cheie)
	except (TypeError, ValueError):
		return _dnsOriginal(*args, **kwargs)
	with _dnsLacat:
		acum = time.monotonic()
		vechi = _dnsCache.get(cheie)
		if vechi is not None and 0 <= acum - vechi[0] < VALABIL_DNS_S:
			return list(vechi[1])
		if interfata:
			eroare = _eroareRecenta(cheie, acum)
			if eroare is not None:
				raise eroare
		cerere = _dnsCereri.get(cheie)
		if cerere is not None and interfata and cerere.get("depasit"):
			# the same resolution has already timed out once and is still waiting for the server: the interface no longer waits again;
			# the previous response, if it exists (a slow DNS does not turn a name that worked into one that does not)
			if vechi is not None:
				return list(vechi[1])
			raise socket.gaierror(socket.EAI_AGAIN, 'Rezolvarea numelui a depasit termenul')
		if cerere is None:
			# the workers of an extension are as many as it wants (XStreamity: 20 lists at once); only the interface is counted
			if interfata and sum(1 for c in _dnsCereri.values() if c["interfata"]) >= MAX_DNS:
				raise socket.gaierror(socket.EAI_AGAIN, 'Rezolvarea numelui este ocupata')
			cerere = {"gata": threading.Event(), "interfata": interfata}
			_dnsCereri[cheie] = cerere
			def citeste():
				try:
					cerere["rezultat"] = _dnsOriginal(*args, **kwargs)
				except Exception as eroare:
					cerere["eroare"] = eroare
				finally:
					with _dnsLacat:
						if "rezultat" in cerere:
							if len(_dnsCache) >= MAX_CACHE_DNS:
								_dnsCache.pop(next(iter(_dnsCache)))
							_dnsCache[cheie] = (time.monotonic(), tuple(cerere["rezultat"]))
							_dnsErori.pop(cheie, None)
						elif isinstance(cerere.get("eroare"), socket.gaierror):
							if len(_dnsErori) >= MAX_CACHE_DNS:
								_dnsErori.pop(next(iter(_dnsErori)))
							_dnsErori[cheie] = (time.monotonic(), cerere["eroare"])
						_dnsCereri.pop(cheie, None)
					cerere["gata"].set()
			try:
				import _thread
				_thread.start_new_thread(citeste, ())
			except Exception:
				_dnsCereri.pop(cheie, None)
				raise socket.gaierror(socket.EAI_AGAIN, 'Rezolvarea numelui nu a pornit')
	if not cerere["gata"].wait(TERMEN_S if interfata else TERMEN_EXTENSIE_S):
		if interfata:
			cerere["depasit"] = True
			if vechi is not None:
				return list(vechi[1])
		raise socket.gaierror(socket.EAI_AGAIN, 'Rezolvarea numelui a depasit termenul')
	if "eroare" in cerere:
		raise cerere["eroare"]
	return list(cerere["rezultat"])


def _pluginStrain(cadru):
	"""the plugin name (Extensions/Name) when the frame belongs to a third-party plugin, otherwise None; image plugins are in
	HdsPluginExtern.PLUGINURI_IMAGINE"""
	nume = cadru.f_globals.get('__name__', '') if cadru is not None else ''
	if not isinstance(nume, str) or not nume.startswith(('Plugins.Extensions.', 'Plugins.SystemPlugins.')):
		return None
	parti = nume.split('.')
	if len(parti) < 3:
		return None
	cheie = '%s/%s' % (parti[1], parti[2])
	try:
		from Components import HdsPluginExtern
		if cheie in HdsPluginExtern.PLUGINURI_IMAGINE:
			return None
	except Exception:
		pass
	return cheie


def _restituieTermenImplicit():
	with _defaultLacat:
		inainte, pus = _defaultStare.pop('inainte', None), _defaultStare.pop('pus', None)
		_defaultStare.pop('ceas', None)
		if pus is not None and socket.getdefaulttimeout() == pus:
			nou = TERMEN_RESTITUIT_S if inainte is None else inainte
			_defaultOriginal(nou)
			print('[HdsReteaInterfata] termenul implicit al soclurilor pus de un plugin (%s s) revine la %s s' % (pus, nou))


def _defaultCuPlugin(valoare):
	"""TODO 17.11 04:00 (AST): AutoSetting (Vhannibal) sets socket.setdefaulttimeout(0.5) for the entire interface: downloads,
	IPTV, and support without their own timeout would drop at half a second. A third-party plugin that sets a default timeout
	shorter than TERMEN_S has it while it works, then the previous value returns automatically (after RESTITUIRE_S seconds,
	if no one else changed it; if there was no timeout before, it returns to TERMEN_RESTITUIT_S, not to no limit: a plugin
	call relying on the short timeout cannot remain hung on the interface thread); any other value, from anyone, passes unchanged."""
	plugin = None
	try:
		if valoare is not None and 0 < valoare < TERMEN_S:
			plugin = _pluginStrain(sys._getframe(1))
	except Exception:
		plugin = None
	if plugin is None:
		with _defaultLacat:
			ceas = _defaultStare.pop('ceas', None)
			if ceas is not None:
				ceas.cancel()
			_defaultStare.pop('inainte', None)
			_defaultStare.pop('pus', None)
		return _defaultOriginal(valoare)
	with _defaultLacat:
		if 'inainte' not in _defaultStare:
			_defaultStare['inainte'] = socket.getdefaulttimeout()
		ceas = _defaultStare.pop('ceas', None)
		if ceas is not None:
			ceas.cancel()
		_defaultStare['pus'] = valoare
		ceas = threading.Timer(RESTITUIRE_S, _restituieTermenImplicit)
		ceas.daemon = True
		_defaultStare['ceas'] = ceas
		ceas.start()
	print('[HdsReteaInterfata] pluginul %s a pus termenul implicit al soclurilor la %s s; revine peste %d s' % (plugin, valoare, RESTITUIRE_S))
	return _defaultOriginal(valoare)


def pazeste():
	if not getattr(socket.setdefaulttimeout, '_hdsTermenInterfata', False):
		_defaultCuPlugin._hdsTermenInterfata = True
		_defaultCuPlugin._hdsOriginal = _defaultOriginal
		socket.setdefaulttimeout = _defaultCuPlugin
	# Method of the same class: aliases imported by SSL or extensions before installation remain valid.
	if not getattr(socket.socket.__init__, '_hdsTermenInterfata', False):
		_cuTermen._hdsTermenInterfata = True
		_cuTermen._hdsOriginal = _initializare
		socket.socket.__init__ = _cuTermen
	if not getattr(socket.socket.settimeout, '_hdsTermenInterfata', False):
		_seteazaTermen._hdsTermenInterfata = True
		_seteazaTermen._hdsOriginal = _termenOriginal
		socket.socket.settimeout = _seteazaTermen
	if not getattr(socket.getaddrinfo, '_hdsTermenInterfata', False):
		_dnsCuTermen._hdsTermenInterfata = True
		_dnsCuTermen._hdsOriginal = _dnsOriginal
		socket.getaddrinfo = _dnsCuTermen


def _copieDate(date, adancime=0):
	"""Photo only from data; native objects do not reach the worker."""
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
	"""Version check: network helper on the worker, original display method on the interface. Does not
	change extension files and does not replace the result received from the server.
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
