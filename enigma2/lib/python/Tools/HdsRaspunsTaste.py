# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Priority for input, without reading or taking the remote control.

Poll looks at descriptors already open in the process. Their queue is read
exclusively by the native reader, including when it has EVIOCGRAB. A deferred
slice returns to the loop, without recursive GUI event processing.
"""
import math
import os
import select
import threading
import time

FEREASTRA_S = 1.0
FELIE_ACTIVA_S = .002
FELIE_REPAUS_S = .006
_ultima = None
_generatie = 0
_legatura = None
_fds = ()
_poller = None
_scan_la = 0.0
_predat = None
_fd_citite = ()
_fd_stop = None
_fd_lacat = threading.Lock()


# MNU1512A (15.12.2026): at every key the processor immediately goes to the high step. On Viper 4K V20 (.122) the
# manufacturer script sets the "interactive" governor (400-1200 MHz, go_hispeed_load 99, min_sample_time 80 ms): a short burst
# of work, like opening a menu, stays at low frequency. Measured on .122 (a Python loop of ~90 ms at 1200 MHz): 278
# ms with interactive, 93-97 ms with boostpulse written before it, 89 ms with performance. boostpulse holds hispeed_freq
# boostpulse_duration (80 ms), then the governor sees the load and stays up while working. Without the interactive
# governor (other boards, e.g., Zgemma H8.2H Plus without cpufreq) nothing happens.
_BOOST = "/sys/devices/system/cpu/cpufreq/interactive/boostpulse"
_boost_fd = [None]


def _urcaProcesorul():
	fd = _boost_fd[0]
	if fd is False:
		return
	try:
		if fd is None:
			fd = _boost_fd[0] = os.open(_BOOST, os.O_WRONLY)
		os.write(fd, b"1")
	except OSError:
		if _boost_fd[0] not in (None, False):
			try:
				os.close(_boost_fd[0])
			except OSError:
				pass
		_boost_fd[0] = False


def noteaza(key=None, flag=0):
	global _ultima, _generatie
	if flag in (0, 1, 2, 3, 4):
		_ultima = time.monotonic()
		_generatie += 1
	if flag in (0, 2):
		_urcaProcesorul()
	return 0  # No action is consumed or changed.


def ramas_s(ceas=None):
	ultima = _ultima
	if ultima is None:
		return 0.0
	varsta = (ceas or time.monotonic)() - ultima
	return FEREASTRA_S - varsta if 0 <= varsta < FEREASTRA_S else 0.0


def cedeaza_fir(maxim_s=2.0, dormi=time.sleep):
	"""MNU1512A: for background Python threads (never on UI). While a key was pressed in the last FEREASTRA_S,
	the thread sleeps and releases the Python GIL (a menu opening takes ~100-500 ms of Python on its thread;
	a concurrent background thread makes it 2-3 times slower). At most maxim_s, then resumes. Called
	in heavy background loops, once every few tens of ms of work. -> seconds slept."""
	if threading.current_thread() is threading.main_thread():
		return 0.0
	dormit = 0.0
	while dormit < maxim_s:
		ramas = ramas_s()
		if ramas <= 0:
			break
		pas = min(ramas, maxim_s - dormit, 0.25)
		dormi(pas)
		dormit += pas
	return dormit


def limita_s(activ=FELIE_ACTIVA_S, repaus=FELIE_REPAUS_S, ceas=None):
	# Without a confirmed listener we keep the budget low, including in isolated probes.
	return activ if _legatura is None or ramas_s(ceas) else repaus


def _gaseste_fd():
	# The snapshot is published atomically by the worker. GUI does not enumerate
	# /proc and does not perform readlink for every descriptor once per second.
	return _fd_citite


# VPR1412A 14.12.2026: the target of each descriptor is remembered between reads; readlink only on new descriptors.
# Full reading (readlink on all, ~300 in enigma2, once per second) took ~3% of a core on H8, always, and 6 s CPU
# at boot. It is redone entirely when /dev/input changes (a device appeared or removed) and at the latest at
# REFA_TOT_S, so a descriptor closed and reopened to another file does not remain wrong for longer than that.
REFA_TOT_S = 30.0
_tinte = {}
_tinte_semn = None


def _semn_intrari():
	try:
		return os.stat('/dev/input').st_mtime_ns
	except OSError:
		return None


def _citeste_fd(stop, ceas=time.monotonic):
	global _tinte, _tinte_semn
	if threading.current_thread() is threading.main_thread():
		raise RuntimeError('Inventarul descriptorilor nu se citeste pe interfata')
	semn = _semn_intrari()
	acum = ceas()
	if _tinte_semn is None or _tinte_semn[0] != semn or acum - _tinte_semn[1] >= REFA_TOT_S:
		_tinte, _tinte_semn = {}, (semn, acum)
	gasite = []
	vazute = set()
	try:
		noi = 0
		for nume in os.listdir('/proc/self/fd'):
			if not nume.isdecimal():
				continue
			vazute.add(nume)
			cale = _tinte.get(nume)
			if cale is None:
				if noi % 8 == 0:
					while ramas_s() and not stop.wait(.05):
						pass
					if stop.wait(.002):
						return None
				noi += 1
				try:
					cale = os.readlink('/proc/self/fd/' + nume)
				except OSError:
					continue
				_tinte[nume] = cale
			if cale.startswith('/dev/input/event') and cale[len('/dev/input/event'):].isdecimal():
				gasite.append(int(nume))
	except OSError:
		pass
	for nume in [n for n in _tinte if n not in vazute]:
		del _tinte[nume]
	return tuple(sorted(gasite))


def _inventar_fd(stop):
	global _fd_citite
	while not stop.is_set():
		citite = _citeste_fd(stop)
		with _fd_lacat:
			if citite is not None and _fd_stop is stop and not stop.is_set():
				_fd_citite = citite
		stop.wait(1.0)


def taste_pendinte():
	"""Only byte availability. No events, names, or codes are read."""
	global _fds, _scan_la, _poller
	if threading.current_thread() is not threading.main_thread():
		return ()
	acum = time.monotonic()
	if acum >= _scan_la:
		_fds, _scan_la = _gaseste_fd(), acum + 1.0
		_poller = select.poll() if _fds else None
		if _poller is not None:
			for fd in _fds:
				_poller.register(fd, select.POLLIN | select.POLLPRI)
	if _poller is None:
		return ()
	try:
		evenimente = _poller.poll(0)
		nevalide = select.POLLERR | select.POLLHUP | select.POLLNVAL
		gata = tuple(sorted(fd for fd, bits in evenimente if bits & (select.POLLIN | select.POLLPRI) and not bits & nevalide))
		if any(bits & nevalide for fd, bits in evenimente):
			_fds, _scan_la, _poller = (), 0.0, None
		return gata
	except (OSError, ValueError):
		_fds, _scan_la, _poller = (), 0.0, None
		return ()


def cedeaza_interfata(ceas, fundal=False):
	"""True: the caller returns immediately; its timer has been rescheduled.

	An fd not consumed by another reader cannot starve work forever: the
	same state is handed to the loop once, until a key or a new queue.
	"""
	global _predat
	pendinte = taste_pendinte()
	if not pendinte:
		_predat = None
	elif _predat != (pendinte, _generatie):
		noteaza()
		_predat = pendinte, _generatie
		ceas.start(1, True)
		return True
	if fundal:
		ramas = ramas_s()
		if ramas:
			ceas.start(max(1, int(math.ceil(ramas * 1000))), True)
			return True
	return False


def porneste(harta=None):
	global _legatura, _fd_stop
	if _legatura is None:
		if harta is None:
			from enigma import eActionMap
			harta = eActionMap.getInstance()
		harta.bindAction('', -0x80000000, noteaza)
		_legatura = harta
	if _fd_stop is not None:
		return
	stop = threading.Event()
	_fd_stop = stop
	try:
		threading.Thread(target=_inventar_fd, args=(stop,), name='HdsInventarIntrare', daemon=True).start()
	except Exception as eroare:
		stop.set()
		_fd_stop = None
		# The native listener continues to note keys; a new start() can
		# retry the inventory, without binding the action again.
		print('[HdsRaspunsTaste] inventarul intrarii nu a pornit: %s' % type(eroare).__name__)


def opreste():
	global _legatura, _fd_stop, _fd_citite, _fds, _poller, _scan_la, _predat
	with _fd_lacat:
		stop, _fd_stop = _fd_stop, None
		if stop is not None:
			stop.set()
		_fd_citite = ()
	_fds, _poller, _scan_la, _predat = (), None, 0.0, None
	harta, _legatura = _legatura, None
	if harta is not None:
		harta.unbindAction('', noteaza)
