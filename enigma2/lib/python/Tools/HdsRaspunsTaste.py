# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Prioritate pentru intrare, fara citirea sau preluarea telecomenzii.

Poll priveste descriptorii deja deschisi in proces. Coada lor este citita
exclusiv de cititorul nativ, inclusiv cand acesta are EVIOCGRAB. O felie amanata
se intoarce in bucla, fara procesarea recursiva a evenimentelor GUI.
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


def noteaza(key=None, flag=0):
	global _ultima, _generatie
	if flag in (0, 1, 2, 3, 4):
		_ultima = time.monotonic()
		_generatie += 1
	return 0  # Nicio actiune nu este consumata sau schimbata.


def ramas_s(ceas=None):
	ultima = _ultima
	if ultima is None:
		return 0.0
	varsta = (ceas or time.monotonic)() - ultima
	return FEREASTRA_S - varsta if 0 <= varsta < FEREASTRA_S else 0.0


def limita_s(activ=FELIE_ACTIVA_S, repaus=FELIE_REPAUS_S, ceas=None):
	# Fara ascultator confirmat pastram bugetul mic, inclusiv in probe izolate.
	return activ if _legatura is None or ramas_s(ceas) else repaus


def _gaseste_fd():
	# Fotografia este publicata atomic de lucrator. GUI nu enumera /proc
	# si nu face readlink pentru fiecare descriptor o data pe secunda.
	return _fd_citite


def _citeste_fd(stop):
	if threading.current_thread() is threading.main_thread():
		raise RuntimeError('Inventarul descriptorilor nu se citeste pe interfata')
	gasite = []
	try:
		for i, nume in enumerate(os.listdir('/proc/self/fd')):
			if i % 8 == 0:
				while ramas_s() and not stop.wait(.05):
					pass
				if stop.wait(.002):
					return None
			if not nume.isdecimal():
				continue
			try:
				cale = os.readlink('/proc/self/fd/' + nume)
			except OSError:
				continue
			if cale.startswith('/dev/input/event') and cale[len('/dev/input/event'):].isdecimal():
				gasite.append(int(nume))
	except OSError:
		pass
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
	"""Doar disponibilitatea octetilor. Nu se citesc evenimente, nume sau coduri."""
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
	"""True: apelantul revine imediat; timerul lui a fost reprogramat.

	Un fd neconsumat de alt cititor nu poate infometa lucrul pentru totdeauna:
	aceeasi stare este predata buclei o data, pana la o tasta sau o coada noua.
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
		# Ascultatorul nativ continua sa noteze tastele; o noua porneste()
		# poate reincerca inventarul, fara a lega actiunea inca o data.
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
