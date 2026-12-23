# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Separate process (relay) started and supervised from enigma2. Made by hdsatelit.com.

Uses eConsoleAppContainer: starts the process without blocking and announces exit via appClosed, in
the enigma2 main loop. Standard output is not read (it would accumulate memory); errors go into a file
in /tmp that is emptied at each start.

Supervision: if the process dies without us stopping it, it restarts at most 3 times in a 10-minute window;
the fourth crash calls `la_renuntare`. Intentional stopping is not counted.
"""
import os

from . import compat, jurnal
from .limba import _

REPORNIRI_MAX = 3
FEREASTRA_S = 600
# crash window on monotonic clock: does not jump when time is synced from network
_monoton = compat.monoton


def _arunca(*date):
    """Reads and discards what the process writes to pipes (does not accumulate memory)."""
    return None


# Processes stopped by us that must be reaped: after kill(), enigma2 does not always reap them and they remain zombies (Z) under
# enigma2 (seen on Viper 4K V20, DAB relay stopped at zap). We reap them NON-BLOCKING (WNOHANG), from the main thread.
_de_cules = {}          # pid -> incercari ramase
_timer_cules = [None, None]     # timer and its link handler (signal-object: link kept as long as the timer lives)


def _culege():
    for pid in list(_de_cules):
        try:
            gata, _stare = os.waitpid(pid, os.WNOHANG)
        except OSError:
            gata = pid                      # ECHILD: someone else already reaped it
        if gata == pid or _de_cules[pid] <= 1:
            _de_cules.pop(pid, None)
        else:
            _de_cules[pid] -= 1
    if not _de_cules and _timer_cules[0] is not None:
        _timer_cules[0].stop()


def _programeaza_culegerea(pid):
    if not pid or pid <= 0:
        return
    _de_cules[pid] = 15
    try:
        if _timer_cules[0] is None:
            from enigma import eTimer
            t = eTimer()
            _timer_cules[1] = compat.conecteaza_timer(t, _culege)
            _timer_cules[0] = t
        _timer_cules[0].start(1000, False)
    except Exception:
        _culege()


class Supraveghetor(object):

    def __init__(self, eticheta, la_repornire=None, la_renuntare=None):
        self.et = eticheta
        self.la_repornire = la_repornire   # la_repornire(number) after a successful restart
        self.la_renuntare = la_renuntare   # la_renuntare(mesaj)
        self.comanda = None
        self._container = None
        self._conexiuni = []          # container signal handlers (signal-object: without them exit is no longer announced)
        self._caderi = []
        self.porniri = 0
        self.opriri = 0

    def ruleaza(self):
        return self._container is not None

    def reincarca(self):
        """T2 relay changes its feed in the same process, in its loop."""
        import signal
        semnal = getattr(signal, 'SIGHUP', None)
        if self._container is None or semnal is None:
            return False
        try:
            pid = self._container.getPID()
            if pid <= 0 or not self._container.running():
                return False
            os.kill(pid, semnal)
            return True
        except (OSError, AttributeError):
            return False

    def porneste(self, comanda):
        """Starts command (string for /bin/sh). Stops what was running first. -> True if it started."""
        self.opreste()
        self.comanda = comanda
        self._caderi = []
        return self._lanseaza()

    def _lanseaza(self):
        try:
            from enigma import eConsoleAppContainer
            c = eConsoleAppContainer()
            # handlers stay on the supervisor: with signal-object an unkept link no longer announces process exit
            self._conexiuni.append(compat.conecteaza(c.appClosed, self._inchis))
            # pipes remain open and emptied (what the process writes is discarded), otherwise a full pipe stops the process
            for semnal in ('dataAvail', 'stderrAvail'):
                try:
                    self._conexiuni.append(compat.conecteaza(getattr(c, semnal), _arunca))
                except Exception:
                    pass
            self._container = c
            rez = c.execute(self.comanda)
            if rez:
                jurnal.noteaza(self.et, 'procesul nu a pornit (cod %s): %s' % (rez, self.comanda))
                self._curata()
                return False
            self.porniri += 1
            jurnal.noteaza(self.et, 'proces pornit: %s' % self.comanda)
            return True
        except Exception:
            jurnal.eroare(self.et, 'pornirea procesului')
            self._curata()
            return False

    def _curata(self):
        self._container = None
        compat.deconecteaza_toate(self._conexiuni)

    def opreste(self):
        """Intentional stop: does not restart. Synchronous."""
        c = self._container
        if c is None:
            return
        self._curata()
        try:
            if c.running():
                pid = 0
                try:
                    pid = c.getPID()
                except Exception:
                    pass
                c.kill()
                _programeaza_culegerea(pid)
        except Exception:
            jurnal.eroare(self.et, 'oprirea procesului')
        self.opriri += 1
        jurnal.noteaza(self.et, 'proces oprit')

    def _inchis(self, cod=None):
        try:
            if self._container is None:
                return
            self._curata()
            acum = _monoton()
            self._caderi = [t for t in self._caderi if acum - t < FEREASTRA_S] + [acum]
            jurnal.noteaza(self.et, 'procesul a iesit singur (cod %s), caderea %d' % (cod, len(self._caderi)))
            if len(self._caderi) > REPORNIRI_MAX:
                if self.la_renuntare:
                    self.la_renuntare(_('Releul s-a oprit de %d ori. Vezi /tmp/hdsdabt2.log.') % len(self._caderi))
                return
            if self._lanseaza() and self.la_repornire:
                self.la_repornire(len(self._caderi))
        except Exception:
            jurnal.eroare(self.et, 'supravegherea procesului')
