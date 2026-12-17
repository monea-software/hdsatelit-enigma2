# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Termen de rezerva pentru conexiunile fara termen ale extensiilor observate pe interfata."""
import socket
import sys
import threading
import time

TERMEN_S = 3.0
_MODULE_LENTE = ('Plugins.Extensions.ZDFMediathek', 'Plugins.Extensions.XKlass',
	'Plugins.Extensions.XStreamity', 'Plugins.Extensions.CiefpSettingsDownloader',
	'Components.Renderer.LukaPosterX')
_MODULE_LENTE += ('Plugins.Extensions.Live2Bouquet', 'Plugins.Extensions.EPGTranslatorNG',
	'Plugins.Extensions.mmPicons', 'Plugins.Extensions.ChocholousekPicons',
	'Plugins.Extensions.PomBiss', 'Plugins.Extensions.CiefpOscamEditor',
	'Plugins.Extensions.AJPan', 'Plugins.Extensions.BouquetMakerXtream', 'Plugins.Extensions.NGsetting')
_MODULE = ('Plugins.Extensions.Mizou1984Store', 'Plugins.Extensions.EnigmaTranslate') + _MODULE_LENTE
_initializare = getattr(socket.socket.__init__, '_hdsOriginal', socket.socket.__init__)
_termenOriginal = getattr(socket.socket.settimeout, '_hdsOriginal', socket.socket.settimeout)
_dnsOriginal = getattr(socket.getaddrinfo, '_hdsOriginal', socket.getaddrinfo)
_defaultOriginal = getattr(socket.setdefaulttimeout, '_hdsOriginal', socket.setdefaulttimeout)
RESTITUIRE_S = 30.0
TERMEN_RESTITUIT_S = 10.0      # revine aici cand dinainte nu era niciun termen implicit: conexiunile fara termen ale pluginului nu raman fara limita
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
EROARE_DNS_S = 10.0            # RCZ1412A: o rezolvare esuata ceruta de pe interfata raspunde la fel, pe loc, atat timp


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
	"""Numai lucrari ale extensiilor rulate de ThreadPoolExecutor standard."""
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
	# Descriptori imprumutati, socluri locale, UDP si celelalte fire raman cum sunt.
	if (fileno is None
		and self.family in (socket.AF_INET, socket.AF_INET6)
		and self.type == socket.SOCK_STREAM and self.gettimeout() is None
		and ((threading.get_ident() == _principal and _extensie()) or _lucratorParalelExtern())):
		self.settimeout(TERMEN_S)


def _seteazaTermen(self, valoare):
	if (self.family in (socket.AF_INET, socket.AF_INET6)
		and self.type == socket.SOCK_STREAM and (valoare is None or valoare > TERMEN_S)
		and ((threading.get_ident() == _principal and _extensie(_MODULE_LENTE)) or _lucratorParalelExtern())):
		valoare = TERMEN_S
	return _termenOriginal(self, valoare)


def _numeric(args, kwargs):
	"""Adresa e deja numerica (sau lipseste): getaddrinfo nu intreaba serverul DNS, raspunde pe loc."""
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
	"""RCZ1412A: rezolvarea ceruta de pe firul interfetei a esuat acum cel mult EROARE_DNS_S secunde: aceeasi eroare, pe loc."""
	veche = _dnsErori.get(cheie)
	if veche is None:
		return None
	if 0 <= acum - veche[0] < EROARE_DNS_S:
		return veche[1]
	_dnsErori.pop(cheie, None)
	return None


def _dnsCuTermen(*args, **kwargs):
	# RCZ1412A (14.12.2026, rapoartele receptoarelor 0.8.0: firul principal ocupat 6-10 s in socket.getaddrinfo <-
	# _dnsCuTermen, 14 receptoare, fir principal in poll, procesor 8%): pe firul interfetei termenul era numai pentru
	# pluginurile din _MODULE_LENTE; restul (codul imaginii, urllib/requests chemate din ecrane si actiuni) astepta
	# rezolvatorul sistemului pana la 10 s cand DNS-ul nu raspunde. Acum orice nume cerut de pe firul interfetei se
	# rezolva pe un fir, cu termen; raspunsul intarziat ramane tinut minte, deci a doua incercare il gaseste.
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
			# aceeasi rezolvare a depasit deja o data termenul si inca asteapta serverul: interfata nu mai asteapta inca o data;
			# raspunsul de data trecuta, daca exista (un DNS lent nu face dintr-un nume care mergea unul care nu merge)
			if vechi is not None:
				return list(vechi[1])
			raise socket.gaierror(socket.EAI_AGAIN, 'Rezolvarea numelui a depasit termenul')
		if cerere is None:
			if len(_dnsCereri) >= MAX_DNS:
				raise socket.gaierror(socket.EAI_AGAIN, 'Rezolvarea numelui este ocupata')
			cerere = {"gata": threading.Event()}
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
	if not cerere["gata"].wait(TERMEN_S):
		if interfata:
			cerere["depasit"] = True
			if vechi is not None:
				return list(vechi[1])
		raise socket.gaierror(socket.EAI_AGAIN, 'Rezolvarea numelui a depasit termenul')
	if "eroare" in cerere:
		raise cerere["eroare"]
	return list(cerere["rezultat"])


def _pluginStrain(cadru):
	"""numele pluginului (Extensions/Nume) cand cadrul e al unui plugin al altora, altfel None; pluginurile imaginii sunt in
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
	"""TODO 17.11 04:00 (AST): AutoSetting (Vhannibal) pune socket.setdefaulttimeout(0.5) pentru toata interfata: descarcarile,
	IPTV-ul si asistenta fara termen propriu ar cadea la jumatate de secunda. Un plugin al altora care pune un termen implicit
	mai scurt decat TERMEN_S il are cat lucreaza, apoi valoarea de dinainte revine singura (dupa RESTITUIRE_S secunde, daca
	nimeni n-a mai schimbat-o; daca dinainte nu era niciun termen, revine la TERMEN_RESTITUIT_S, nu la fara limita: un apel al
	pluginului care se bazeaza pe termenul scurt nu poate ramane agatat pe firul interfetei); orice alta valoare, a oricui, trece neschimbata."""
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
	# Metoda aceleiasi clase: raman valabile aliasurile importate de SSL sau de extensii inainte de instalare.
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
