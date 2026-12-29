# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Timeout for extension network I/O still running on the interface.

DNS resolution is the only operation moved: system call does not touch GUI.
Remaining operations stay on caller. What the skin asks for at every draw has TERMEN_S for the whole answer; an
extension keeps the timeout it asked for, for each wait, at most TERMEN_CLIENT_S.
Worker threads and connections without an external caller are unchanged.
"""
import _thread
import errno
import functools
from collections import OrderedDict
import socket
import sys
import threading
import time
import weakref

N_ = lambda text: text

TERMEN_S = 1.0
# User-requested downloads have separate time from repeated skin reads.
TERMEN_CLIENT_S = 30.0
DNS_MEMORARE_S = 60.0
DNS_EROARE_S = 2.0
# JRN2812A (daily journals, 43 receivers in three days, 6.6 s on average): an extension with a clock asks the same name every minute. When the first name
# server is dead, or the name cannot be found, each of those requests held the interface for the whole search. Now a name asked before is asked again on a
# worker and waited for DNS_CLIPA_S: then the extension gets the address known in the last day, or the same error when the search before it failed after
# more than DNS_LENT_S, at once until the worker is done. A name server that answers in time gives the new answer in the same request, as before.
DNS_VECHE_S = 86400.0
DNS_LENT_S = 1.0
DNS_CLIPA_S = 0.3
MAX_DNS = 128
MAX_FIRE_DNS = 4
# RPC1312A (13.12.2026, report watchdog): PosterX/MXPosterX/PremiumPosterX intCheck and other internet checks
# open a connection to the same address on every draw; without internet, each waited for the 1s timeout, and the
# interface thread remained occupied for 11-28s (84 receivers, 346 log packets 05-12.12). After a connection
# timeout, the same address responds immediately with the same NEGATIV_S second timeout, only on the interface
# thread and only for skin components in _COMPONENTE (drawing); human actions (plugins, "Try again") try every
# time (LST0912A: 1s sometimes loses good servers).
NEGATIV_S = 30.0
MAX_NEGATIV = 64
_negativ = OrderedDict()
_dns = OrderedDict()
_lacat = threading.Lock()
_dnsActive = 0
_termene = weakref.WeakKeyDictionary()
_timeouts = weakref.WeakKeyDictionary()
_COMPONENTE = frozenset(('MXPosterX', 'PosterX', 'PremiumPosterX', 'furyPosterX', 'furyBackdropX',
	'cnServiceName2', 'MohammedEcm'))
_instalat = False
_sslLegat = None
_dnsOriginal = socket.getaddrinfo
_originale = {}


def _externPeUi():
	if threading.current_thread() is not threading.main_thread():
		return False
	try:
		cadru = sys._getframe(2)
	except ValueError:
		return False
	try:
		for _ in range(48):
			if cadru is None:
				break
			if cadru.f_code.co_filename == '<string>' and cadru.f_code.co_name == 'http_get_text':
				return True
			nume = cadru.f_globals.get('__name__', '')
			parti = nume.split('.')
			if (len(parti) >= 3 and parti[0] == 'Plugins' and parti[1] in ('Extensions', 'SystemPlugins') and
					not parti[2].startswith('Hds')):
				return True
			if (len(parti) >= 3 and parti[0] == 'Components' and parti[1] in ('Renderer', 'Converter') and
					parti[2] in _COMPONENTE):
				return True
			cadru = cadru.f_back
	finally:
		del cadru
	return False


def _mesaj():
	text = N_("Răspunsul de rețea durează prea mult. Încearcă din nou.")
	try:
		import builtins
		return getattr(builtins, '_', lambda s: s)(text)
	except Exception:
		return text


def _rezolva(cheie, stare):
	global _dnsActive
	try:
		stare['rezultat'] = _dnsOriginal(*cheie)
	except Exception as eroare:
		stare['eroare'] = eroare
	finally:
		with _lacat:
			stare['la'] = time.monotonic()
			_dnsActive -= 1
			stare['gata'].set()


def _getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
	global _dnsActive
	args = (host, port, family, type, proto, flags)
	if not _externPeUi():
		return _dnsOriginal(*args)
	termen = TERMEN_S if _clientRepetatPeUi() else TERMEN_CLIENT_S
	try:
		hash(args)
	except TypeError:
		return _dnsOriginal(*args)
	stiut = None		# the previous answer: a list of addresses or an error
	with _lacat:
		stare = _dns.get(args)
		acum = time.monotonic()
		if (stare is not None and stare['gata'].is_set() and
				acum - stare['la'] >= (DNS_EROARE_S if 'eroare' in stare else DNS_MEMORARE_S)):
			if 'eroare' in stare:
				if stare['la'] - stare['inceput'] >= DNS_LENT_S:
					stiut = stare['eroare']
			elif acum - stare['la'] < DNS_VECHE_S:
				stiut = stare['rezultat']
			if stiut is not None and _dnsActive >= MAX_FIRE_DNS // 2:
				if isinstance(stiut, list):
					return list(stiut)
				raise stiut.with_traceback(None)		# the other workers are for names not known yet
			_dns.pop(args, None)
			stare = None
		if stare is None:
			if _dnsActive >= MAX_FIRE_DNS:
				raise socket.gaierror(socket.EAI_AGAIN, _mesaj())
			if len(_dns) >= MAX_DNS:
				veche = next((k for k, v in _dns.items() if v['gata'].is_set()), None)
				if veche is None:
					raise socket.gaierror(socket.EAI_AGAIN, _mesaj())
				_dns.pop(veche)
			stare = {'gata': threading.Event(), 'la': 0.0, 'inceput': acum, 'stiut': stiut}
			_dns[args] = stare
			_dnsActive += 1
			try:
				_thread.start_new_thread(_rezolva, (args, stare))
			except Exception:
				_dns.pop(args, None)
				_dnsActive -= 1
				raise socket.gaierror(socket.EAI_AGAIN, _mesaj())
		_dns.move_to_end(args)
		# RCZ1412A (14.12.2026, receiver reports 0.8.0: interface thread in threading.wait <- _getaddrinfo, 3.2s average, 6
		# receivers): a plugin requesting the same name again (address loop, retries) waited for the whole time per request, as
		# long as the timed-out resolution still waited for the server. Once timed out, it responds immediately until it arrives.
		depasita = stare.get('depasita', 0) >= termen and not stare['gata'].is_set()
		stiut = stare['stiut']
	if stiut is not None:
		termen = min(termen, DNS_CLIPA_S)
	if depasita or not stare['gata'].wait(termen):
		stare['depasita'] = TERMEN_CLIENT_S if stiut is not None else termen
		if isinstance(stiut, list):
			return list(stiut)
		raise stiut.with_traceback(None) if stiut is not None else socket.gaierror(socket.EAI_AGAIN, _mesaj())
	if 'eroare' in stare:
		raise stare['eroare']
	return list(stare['rezultat'])


def _limiteaza(sock, nou=False):
	acum = time.monotonic()
	if sock.gettimeout() == 0:
		return
	if nou or sock not in _termene:
		repetat = _clientRepetatPeUi()
		termen = TERMEN_S if repetat else TERMEN_CLIENT_S
		_termene[sock] = acum + termen if repetat else None
		_timeout = _timeouts.get(sock, sock.gettimeout())
		_timeouts[sock] = _timeout
		_originale['settimeout'](sock, termen if _timeout is None else min(_timeout, termen))
	# None: an extension; every wait has its own timeout, so a download that keeps coming is not cut
	cat = TERMEN_CLIENT_S if _termene[sock] is None else _termene[sock] - acum
	if cat <= 0:
		raise TimeoutError(_mesaj())
	timeout = sock.gettimeout()
	if timeout is None or timeout > cat:
		_originale['settimeout'](sock, cat)


def _settimeout(sock, valoare):
	_timeouts[sock] = valoare
	if _externPeUi() and valoare != 0:
		_termene[sock] = time.monotonic() + TERMEN_S if _clientRepetatPeUi() else None
	return _originale['settimeout'](sock, valoare)


def _adresa(args, kwargs):
	adresa = args[0] if args else kwargs.get('address')
	try:
		hash(adresa)
		return adresa
	except TypeError:
		return None


def _dinComponenta():
	"""Does the connection come from a skin component in _COMPONENTE (Components.Renderer/Converter.<name>)?"""
	try:
		cadru = sys._getframe(2)
	except ValueError:
		return False
	try:
		for _ in range(48):
			if cadru is None:
				break
			parti = cadru.f_globals.get('__name__', '').split('.')
			if len(parti) >= 3 and parti[0] == 'Components' and parti[1] in ('Renderer', 'Converter') and parti[2] in _COMPONENTE:
				return True
			cadru = cadru.f_back
	finally:
		del cadru
	return False


def _negativa(adresa):
	"""Address for which the interface connection timed out at most NEGATIV_S seconds ago?"""
	if adresa is None:
		return False
	with _lacat:
		pana = _negativ.get(adresa)
		if pana is None:
			return False
		if pana <= time.monotonic():
			_negativ.pop(adresa, None)
			return False
		return True


def _tineMinte(adresa):
	if adresa is None:
		return
	with _lacat:
		_negativ[adresa] = time.monotonic() + NEGATIV_S
		_negativ.move_to_end(adresa)
		while len(_negativ) > MAX_NEGATIV:
			_negativ.popitem(last=False)


_ERRNO_TERMEN = frozenset(x for x in (getattr(errno, 'ETIMEDOUT', None), getattr(errno, 'EWOULDBLOCK', None),
	getattr(errno, 'EAGAIN', None), getattr(errno, 'WSAETIMEDOUT', None), getattr(errno, 'WSAEWOULDBLOCK', None)) if x)


def _operatie(original, nou=False, conectare=None):
	def apel(sock, *args, **kwargs):
		if not _externPeUi():
			return original(sock, *args, **kwargs)
		adresa = _adresa(args, kwargs) if conectare and _dinComponenta() else None
		if adresa is not None and sock.gettimeout() != 0 and _negativa(adresa):
			if conectare == 'connect_ex':
				return errno.ETIMEDOUT
			raise TimeoutError(_mesaj())
		vechi = sock.gettimeout()
		limitat = None
		inceput = False
		try:
			_limiteaza(sock, nou)
			limitat = sock.gettimeout()
			inceput = True
			rezultat = original(sock, *args, **kwargs)
			if adresa is not None and conectare == 'connect_ex' and rezultat in _ERRNO_TERMEN and limitat:
				_tineMinte(adresa)
			return rezultat
		except TimeoutError:
			if adresa is not None:
				_tineMinte(adresa)
			raise
		finally:
			try:
				if not inceput or sock.gettimeout() == limitat:
					_originale['settimeout'](sock, vechi)
			except OSError:
				pass
	return apel


def sslImportat(modul):
	global _sslLegat
	clasa = getattr(modul, 'SSLSocket', None)
	if not _instalat or clasa is None or clasa is _sslLegat:
		return
	for nume in ('do_handshake', 'read', 'write'):
		original = getattr(clasa, nume)
		_originale['ssl_' + nume] = original
		setattr(clasa, nume, _operatie(original, nume in ('do_handshake', 'write')))
	_sslLegat = clasa


_anuntate = set()
PLUGINURI = frozenset(('AJPan', 'Levi45FreeServer', 'DreamosatXLine'))

def _plugin():
	if threading.current_thread() is not threading.main_thread():
		return None
	f = sys._getframe(1)
	try:
		for _ in range(48):
			if f is None:
				break
			nume = f.f_globals.get('__name__', '')
			if isinstance(nume, str) and nume.startswith('Plugins.Extensions.'):
				p = nume.split('.')[2]
				if p in PLUGINURI:
					return p
			if f.f_code.co_filename == '<DreamosatXLine>':
				return 'DreamosatXLine'
			f = f.f_back
	finally:
		del f
	return None


def _anunta(plugin, fel, termen=TERMEN_S):
	cheie = (plugin, fel)
	if cheie not in _anuntate:
		_anuntate.add(cheie)
		print('[HdsTermenPluginuri] %s: %s are termen %.1f s pe firul principal' % (plugin, fel, termen))


def _clientCiteste(args):
	"""Recognizes only read options and stdout response, no target file."""
	import os
	import re
	import shlex
	try:
		if isinstance(args, str):
			if any(x in args for x in (';', '|', '&', '`', '$(', '>', '<')):
				return False
			args = shlex.split(args)
		if not isinstance(args, (list, tuple)) or not args or len(args) > 128 or not all(isinstance(a, str) for a in args):
			return False
		client = os.path.basename(args[0])
		if client not in ('curl', 'wget'):
			return False
		stdout = client == 'curl'
		if client == 'curl':
			valori = {'-H', '--header', '-A', '--user-agent', '--referer', '-e', '--max-time', '-m',
				'--connect-timeout', '--url', '--user', '-u', '--proxy-user', '-U'}
			boolean = {'--silent', '--show-error', '--fail', '--location', '--head', '--insecure', '--compressed'}
			scurte = r'-[sSfLIk]+'
		else:
			valori = {'--header', '-U', '--user-agent', '--referer', '--timeout', '-T',
				'--connect-timeout', '--read-timeout', '--dns-timeout', '--user', '--password'}
			boolean = {'--quiet', '--no-check-certificate', '--no-verbose', '--verbose'}
			scurte = r'-[qv]+'
		i = 1
		while i < len(args):
			a = args[i]
			if client == 'wget' and a in ('-O', '--output-document'):
				if i + 1 >= len(args) or args[i + 1] != '-':
					return False
				stdout = True
				i += 2
				continue
			if client == 'wget' and (a == '--output-document=-' or re.fullmatch(r'-[qv]*O-', a)):
				stdout = True
			elif a in valori:
				if i + 1 >= len(args):
					return False
				i += 2
				continue
			elif (a in boolean or re.fullmatch(scurte, a) or a.startswith(('http://', 'https://'))):
				pass
			else:
				return False
			i += 1
		return stdout
	except (TypeError, ValueError):
		return False


def _clientRepetatPeUi():
	"""A plugin can also be called by a repetitive skin element."""
	cadru = sys._getframe(1)
	try:
		for _ in range(48):
			if cadru is None:
				break
			nume = cadru.f_globals.get('__name__', '')
			if isinstance(nume, str) and nume.startswith(('Components.Renderer.', 'Components.Converter.')):
				return True
			cadru = cadru.f_back
	finally:
		del cadru
	return False


def _termenClient(args):
	"""Do not shorten a total timeout declared by curl itself."""
	import math
	import os
	import shlex
	args = shlex.split(args) if isinstance(args, str) else args
	termen = TERMEN_CLIENT_S
	if os.path.basename(args[0]) == 'curl':
		for i, arg in enumerate(args[:-1]):
			if arg in ('--max-time', '-m'):
				try:
					valoare = float(args[i + 1])
				except (TypeError, ValueError):
					continue
				if math.isfinite(valoare):
					termen = max(termen, valoare)
	return termen


def _comunica(functie):
	@functools.wraps(functie)
	def apel(self, input=None, timeout=None):
		plugin = _plugin()
		# Only the download client identified without shell composition. We do not
		# limit package installation, access scripts, or other system operations.
		client = bool(plugin) and _clientCiteste(self.args)
		if not client:
			return functie(self, input=input, timeout=timeout)
		repetat = _clientRepetatPeUi()
		if timeout is not None and (not repetat or timeout <= TERMEN_S):
			return functie(self, input=input, timeout=timeout)
		termen = TERMEN_S if repetat else _termenClient(self.args)
		import subprocess
		_anunta(plugin, 'citirea repetata' if repetat else 'clientul de descarcare', termen)
		try:
			return functie(self, input=input, timeout=termen)
		except subprocess.TimeoutExpired:
			self.kill()
			try:
				functie(self, timeout=0.05)
			except (subprocess.TimeoutExpired, OSError):
				pass
			raise
	return apel


def instaleaza():
	global _instalat
	if _instalat:
		return
	import subprocess
	subprocess.Popen.communicate = _comunica(subprocess.Popen.communicate)
	_originale['settimeout'] = socket.socket.settimeout
	socket.socket.settimeout = _settimeout
	for nume in ('connect', 'connect_ex', 'send', 'sendall', 'recv', 'recv_into', 'recvfrom', 'recvfrom_into'):
		original = getattr(socket.socket, nume)
		_originale[nume] = original
		setattr(socket.socket, nume, _operatie(original, nume in ('connect', 'connect_ex', 'send', 'sendall'),
			nume if nume in ('connect', 'connect_ex') else None))
	socket.getaddrinfo = _getaddrinfo
	_instalat = True
	sslImportat(sys.modules.get('ssl'))
