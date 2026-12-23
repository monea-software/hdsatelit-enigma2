# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Work for the enigma2 main thread, requested from any thread, without waiting. Made by hdsatelit.com.

enigma2 is made for a single thread: windows, tuner (eDVBResourceManager), eTimer, Navigation are touched
ONLY from the main loop. If another plugin (or tool) calls Navigation.playService from its own thread,
our zap extensions run in that thread; that's how enigma2 froze when a tool called zap from a twisted
thread.

  in_principal() True if the current thread is the loop one enigma2
  schedule(function, *a) puts the function in the queue and wakes up the main loop; returns
  immediately empty() runs the queue (only in the main thread)

Wake-up: twisted `reactor.callFromThread` (writes to a wake-up fd, safe from any thread; the enigma2 reactor runs
in the main loop). Without twisted: a eTimer created and started in the main thread at session start
(`porneste_plasa`), at 500 ms. The watchdog beat (at 10 s) also empties the queue, as a last resort.
Nothing here waits for another thread.
"""
import collections
import threading

from . import compat, jurnal

PAS_PLASA_MS = 500
MAX_PE_GOLIRE = 64

_coada = collections.deque()
_stare = {'ident': None, 'timer': None, 'legatura': None, 'trezire': None}


def marcheaza_principal():
    """Called from main thread (session start): remembers which is the enigma2 loop thread."""
    _stare['ident'] = threading.current_thread().ident


def in_principal():
    ident = _stare['ident']
    fir = threading.current_thread()
    if ident is not None:
        return fir.ident == ident
    principal = getattr(threading, 'main_thread', None)
    if principal is not None:
        return fir is principal()
    return isinstance(fir, getattr(threading, '_MainThread', ()))


def _trezeste():
    f = _stare['trezire']
    if f is not None:
        f(goleste)
        return True
    try:
        from twisted.internet import reactor
        reactor.callFromThread(goleste)
        return True
    except Exception:
        return False


def programeaza(functie, *argumente):
    """Runs function(*arguments) in main thread, as soon as possible. Does not wait and does not throw."""
    _coada.append((functie, argumente))
    try:
        _trezeste()
    except Exception:
        pass


def in_asteptare():
    return len(_coada)


def goleste():
    if not in_principal():
        return
    n = 0
    while _coada and n < MAX_PE_GOLIRE:
        try:
            functie, argumente = _coada.popleft()
        except IndexError:
            break
        n += 1
        try:
            functie(*argumente)
        except Exception:
            jurnal.eroare('fir', 'munca amanata')


def porneste_plasa():
    """Only from main thread. If twisted is missing, an eTimer at 500 ms clears the queue."""
    try:
        from twisted.internet import reactor  # noqa: F401
        return False
    except Exception:
        pass
    try:
        if _stare['timer'] is None:
            from enigma import eTimer
            t = eTimer()
            _stare['legatura'] = compat.conecteaza_timer(t, goleste)   # object-signals: link held for the lifetime of the timer
            _stare['timer'] = t
        _stare['timer'].start(PAS_PLASA_MS, False)
        return True
    except Exception:
        jurnal.eroare('fir', 'plasa fara twisted')
        return False
