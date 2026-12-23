# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFcc.py (FCS0412A, 04.12.2026; request from AS444 wizard, Vu+ Solo4K): fast channel change (FCC), started and
# stopped from the config.usage.hds_fcc setting, the "Fast Channel Change (FCC)" row in Channel List Settings
# (data/setup.xml, key hds_lista_canale; MENU in channel list > Settings) and from the web
# (/settings?id=hds_lista_canale). The setting is put in Components/HdsListaSetari.py, with the others in the screen.
#
# The native part (lib/service/servicefcc.cpp, FCC0312A) tunes a channel in the background on a /dev/fccN driver device and
# takes it over at zap without retuning (lib/nav/core.cpp, takePrepared). Here is only the switch and the choice of channels
# to prepare, written by us (the switch idea comes from other images' FCC plugins, the code does not):
# - FCC exists only if the native manager finds /dev/fccN nodes (isAvailable); SystemInfo["FastChannelChange"] comes
#   from the same detection, so the menu and web line appears only on these receivers. No model lists;
# - No (factory default): nothing touched. No writing to /proc, no request to manager, no zap listener;
# - Yes: /proc/stb/frontend/fbc/fcc = enable (only when node exists and, if driver gives fcc_choices, only a value from there;
#   no newline), then setFCCEnable(1) and SystemInfo["FCCactive"] = True. Yes -> No transition does the reverse: first
#   setFCCEnable(0) (displayed channel moves to regular decoder without stop, preparations are released), then disable
#   in /proc. Current channel is not restarted: neighbor preparation starts on the spot, and the first zap to a prepared
#   neighbor is already fast;
# - after each zap (evStart / evTunedIn of the main channel), after ASTEPTARE_MS (fast zaps add up into one): next and previous
#   channel from the list the channel is in (how up/down keys work: markers skip, at the end the list resumes), then
#   the channel from before in history (0 key). At most MAXIM channels and at most as many devices as the driver
#   has minus one (one remains for the displayed channel). Those that are no longer neighbors and those that failed (state
#   2) are stopped, new ones are prepared. Only DVB channels (no path, no group); radio is refused by the manager;
# - in standby, while PiP is open and when what is playing is not a list channel (movie, player, other program) nothing is
#   prepared, and what was prepared is released;
# - recordings have priority in the kernel (eNavigation::recordService releases preparations before allocation), so nothing
#   extra is stopped here during recording. PiP (Screens/PictureInPicture.py) starts the service directly via
#   eServiceCenter, not via eNavigation, so it calls release() itself beforehand, so that preparations leave the
# tuners to it. All work is done on a timer, never in the zap listener; an error remains in the log and does not spoil
# the zap. The file can also be loaded on PC (tests): enigma is imported only in functions; ROOT moves /proc to a fake folder.

import os

PROC_FCC = "/proc/stb/frontend/fbc/fcc"
RADACINA = ""          # PC tests put a fake root here
ASTEPTARE_MS = 400     # from the last zap event until neighbor preparation
MAXIM = 3              # next, previous, the one before in history
MARCAJ = 64            # eServiceReference.isMarker
DOSAR = 1              # eServiceReference.isDirectory (bouquet, folder)
ASCUNS = 512           # eServiceReference.isInvisible (line is not visible in the list)

_stare = {"activ": False, "sesiune": None, "ceas": None, "lucreaza": False, "legat": False}


def _jurnal(text):
	print("[HdsFcc] %s" % text)


def manager():
	"""Native manager, only on a receiver with FCC (/dev/fccN nodes); None otherwise, and on an image without the native part."""
	try:
		from enigma import eFCCServiceManager
		m = eFCCServiceManager.getInstance()
		return m if m is not None and m.isAvailable() else None
	except Exception:
		return None


def esteActiv():
	return _stare["activ"]


def scrieProc(activ):
	"""enable / disable in /proc/stb/frontend/fbc/fcc. -> True written, False refused or failed, None without node."""
	cale = RADACINA + PROC_FCC
	if not os.path.exists(cale):
		return None
	valoare = "enable" if activ else "disable"
	try:
		with open(cale + "_choices") as f:
			alegeri = f.read().split()
	except (IOError, OSError):
		alegeri = None
	if alegeri is not None and valoare not in alegeri:
		_jurnal("%s nu e in %s_choices (%s): nu scriu" % (valoare, cale, " ".join(alegeri)))
		return False
	try:
		with open(cale, "w") as f:
			f.write(valoare)
		return True
	except (IOError, OSError) as eroare:
		_jurnal("%s: %s" % (cale, eroare))
		return False


def _systemInfo(activ):
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo["FCCactive"] = bool(activ)
	except Exception:
		pass


def aplica(activ):
	"""Starts or stops FCC. -> status after (False on a receiver without FCC, where nothing is touched)."""
	m = manager()
	if m is None:
		_stare["activ"] = False
		return False
	if activ:
		scrieProc(True)
		m.setFCCEnable(1)
	else:
		m.setFCCEnable(0)
		scrieProc(False)
	_stare["activ"] = bool(activ) and bool(m.isEnable())
	_systemInfo(_stare["activ"])
	_jurnal("pornit (%d dispozitive)" % m.getFCCDeviceCount() if _stare["activ"] else "oprit")
	if _stare["activ"]:
		_leaga()
		programeaza()
	else:
		_dezleaga()
	return _stare["activ"]


def _setareSchimbata(el):
	"""Setting notifier: left/right on TV, cancel, save from web. Same value = nothing."""
	activ = bool(el.value)
	if activ != _stare["activ"]:
		try:
			aplica(activ)
		except Exception as eroare:
			_jurnal("aplicarea setarii: %r" % (eroare,))


def porneste(session):
	"""From mytest.py, after Navigation. On a receiver without FCC it links nothing. -> True if it linked to the setting."""
	_stare["sesiune"] = session
	if manager() is None:
		return False
	from Components.config import config
	if getattr(config.usage, "hds_fcc", None) is None:
		from Components import HdsListaSetari  # noqa: F401  (set the setting)
	config.usage.hds_fcc.addNotifier(_setareSchimbata, initial_call=True)
	return True


def elibereaza():
	"""Preparations yield the tuners (PiP, before starting its service). With FCC off it asks nothing of the manager."""
	if not _stare["activ"]:
		return False
	m = manager()
	if m is None:
		return False
	m.cleanupFCCService()
	return True


def _nav():
	s = _stare["sesiune"]
	return getattr(s, "nav", None) if s is not None else None


def _leaga():
	nav = _nav()
	if nav is None or _stare["legat"]:
		return
	nav.event.append(_eveniment)
	_stare["legat"] = True


def _dezleaga():
	nav = _nav()
	if nav is not None and _eveniment in nav.event:
		nav.event.remove(_eveniment)
	_stare["legat"] = False
	if _stare["ceas"] is not None:
		_stare["ceas"].stop()


def _eveniment(ev):
	"""Zap listener: only starts the timer."""
	try:
		from enigma import iPlayableService
		if ev in (iPlayableService.evStart, iPlayableService.evTunedIn):
			programeaza()
	except Exception as eroare:
		_jurnal("eveniment %r: %r" % (ev, eroare))


def programeaza():
	if not _stare["activ"]:
		return
	ceas = _stare["ceas"]
	if ceas is None:
		from enigma import eTimer
		ceas = eTimer()
		ceas.callback.append(actualizeaza)
		_stare["ceas"] = ceas
	ceas.start(ASTEPTARE_MS, True)


def cheie(ref):
	"""Like eServiceReference::operator< from kernel: type, the 8 numbers and the path; without name and without flags."""
	if ref is None:
		return None
	parti = ref.toString().split(":")
	return (parti[0], ":".join(parti[2:10]), ref.getPath() or "")


def eCanalDvb(ref):
	return ref is not None and ref.valid() and ref.type == 1 and not ref.flags and not ref.getPath()


def _inStandby():
	try:
		import Screens.Standby
		return Screens.Standby.inStandby is not None
	except Exception:
		return False


def _vecin(randuri, i, pas):
	"""First line after i in step direction, as up/down keys work: markers and folders skip, list restarts at the end."""
	n = len(randuri)
	for k in range(1, n):
		r = randuri[(i + pas * k) % n]
		if r is None or not r.valid() or r.flags & (MARCAJ | DOSAR | ASCUNS):
			continue
		return r
	return None


def canaleDePregatit(session, limita):
	"""References to prepare, in order of use: next, previous, the one before in history."""
	if limita <= 0 or session is None or _inStandby() or getattr(session, "pipshown", False):
		return []
	from Screens.InfoBar import InfoBar
	ib = InfoBar.instance
	lista = getattr(ib, "servicelist", None) if ib is not None else None
	nav = getattr(session, "nav", None)
	if lista is None or nav is None:
		return []
	# requested reference (group, if it is a group), as in list history
	curent = getattr(nav, "getCurrentServiceReferenceOriginal", nav.getCurrentlyPlayingServiceOrGroup)()
	istoric = getattr(lista, "history", None) or []
	poz = getattr(lista, "history_pos", 0)
	if curent is None or not curent.valid() or not (0 <= poz < len(istoric)) or not istoric[poz]:
		return []
	k = cheie(curent)
	if cheie(istoric[poz][-1]) != k:
		return []   # something other than a list channel is playing: movie, player, other program
	candidati = []
	try:
		randuri = list(lista.servicelist.getList() or [])
	except Exception:
		randuri = []
	chei = [cheie(r) for r in randuri]
	if k in chei:
		i = chei.index(k)
		candidati += [_vecin(randuri, i, 1), _vecin(randuri, i, -1)]
	if poz > 0 and istoric[poz - 1]:
		candidati.append(istoric[poz - 1][-1])
	rez, vazute = [], {k}
	for r in candidati:
		if eCanalDvb(r) and cheie(r) not in vazute:
			vazute.add(cheie(r))
			rez.append(r)
	return rez[:limita]


def sincronizeaza(m, dorite):
	"""Stops what is no longer desired (and what failed), starts what is missing. Displayed channel (status 1) is not touched."""
	from enigma import eServiceReference
	m.stopFCCService()
	vrute = {}
	for r in dorite:
		vrute.setdefault(cheie(r), r)
	acum = set()
	for text, valoare in list((m.getFCCServiceList() or {}).items()):
		r = eServiceReference(text)
		if valoare[0] == 1:
			continue
		if cheie(r) in vrute:
			acum.add(cheie(r))
		else:
			m.stopFCCService(r)
	for k, r in vrute.items():
		if k not in acum and _stare["activ"]:
			m.playFCCService(r)


def actualizeaza():
	if _stare["lucreaza"] or not _stare["activ"]:
		return
	_stare["lucreaza"] = True
	try:
		m = manager()
		if m is None or not m.isEnable():
			return
		limita = min(MAXIM, int(m.getFCCDeviceCount()) - 1)
		sincronizeaza(m, canaleDePregatit(_stare["sesiune"], limita))
	except Exception as eroare:
		_jurnal("actualizare: %r" % (eroare,))
	finally:
		_stare["lucreaza"] = False
