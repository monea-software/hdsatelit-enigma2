# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Blocking work (network, large files) moved out of enigma2 main thread. Made by hdsatelit.com.

Function runs in a separate thread; result is put in a queue, and an eTimer from the main thread pulls it and
calls the callback there. This way the callback can touch screens and enigma2 without worries. Timer
runs only while jobs are in progress (consumes nothing otherwise). Thread
starts with _thread.start_new_thread, which DOES NOT wait for the new thread to start (threading.Thread.start waits,
and if another thread holds the GIL blocked, the main thread would also stall).
"""
import collections
import json
import threading
import time

try:
    import _thread as _fire_joase
except ImportError:                   # Python 2.7
    import thread as _fire_joase

from . import compat, jurnal

PAS_MS = 100
LIMITA_JSON = 512 * 1024
_THREAD_REAL = threading.Thread
LOT_INVENTAR = 16
FELIE_INVENTAR_S = 0.002
CEDARE_INVENTAR_S = 0.001


class _Pasi(object):
    def __init__(self, proprietar, iterator, callback):
        self.proprietar, self.iterator, self.callback = proprietar, iterator, callback
        self.generatie = proprietar._generatie
        self.anulat = False
        self.prioritar = False

    def anuleaza(self):
        self.anulat = True

    def cere_prioritate(self):
        self.prioritar = True


class _Pregatiri(object):
    """Single worker for inventories of all DAB/T2 copies in the process.

    Each next performs at most one small process read. Requests made directly via
    launch have priority; the inventory does not hold the write lock.
    """
    def __init__(self):
        self.zavor = threading.Lock()
        self.coada = collections.deque()
        self.activ = False
        self.urgente = 0

    def adauga(self, pas):
        with self.zavor:
            self.coada.append(pas)
            if self.activ:
                return
            self.activ = True
        try:
            _porneste_fir(self._lucreaza)
        except Exception:
            with self.zavor:
                self.activ = False
                self.coada.remove(pas)
            raise

    def _lucreaza(self):
        while True:
            with self.zavor:
                if not self.coada:
                    self.activ = False
                    return
                # A new request does not wait for other controllers' inventories.
                pas = next((p for p in self.coada if p.prioritar or p.anulat), self.coada[0])
                self.coada.remove(pas)
                urgent = self.urgente
            gata, rez = False, (True, None)
            try:
                limita = compat.monoton() + FELIE_INVENTAR_S
                for _ in range(LOT_INVENTAR):
                    if pas.anulat:
                        if hasattr(pas.iterator, 'close'):
                            pas.iterator.close()
                        gata = True
                        break
                    with self.zavor:
                        urgent = self.urgente
                    if urgent:
                        break
                    next(pas.iterator)
                    if compat.monoton() >= limita:
                        break
            except StopIteration:
                gata = True
            except Exception as e:
                gata, rez = True, (False, '%s: %s' % (e.__class__.__name__, e))
            if gata:
                with pas.proprietar._zavor:
                    if pas in pas.proprietar._pasi:
                        pas.proprietar._pasi.remove(pas)
                pas.proprietar._rezultat(pas.generatie, None if pas.anulat else pas.callback, rez)
            else:
                with self.zavor:
                    self.coada.append(pas)
            # Real yield even when the processor is busy with pure Python.
            time.sleep(CEDARE_INVENTAR_S)


def _pregatiri():
    from . import coordonator
    coord = coordonator.obtine()
    p = getattr(coord, 'pregatiri_disc', None)
    if p is None:
        p = coord.pregatiri_disc = _Pregatiri()
    return p


def _porneste_fir(tinta):
    """Starts target() in a new thread, without waiting. Probes can replace the threading module (sync thread)."""
    if getattr(threading, 'Thread', None) is not _THREAD_REAL:
        t = threading.Thread(target=tinta, name='hds-fundal')
        t.daemon = True
        t.start()
        return
    _fire_joase.start_new_thread(tinta, ())


class Fundal(object):

    def __init__(self, eticheta):
        self.et = eticheta
        self._coada = collections.deque()
        self._zavor = threading.Lock()
        self._in_curs = 0
        self._timer = None
        self._legatura = None         # timer link handler (object-signals: held for the lifetime of the timer)
        self._generatie = 0
        self._pasi = []
        self._pregatiri = _pregatiri()

    def _rezultat(self, gen, callback, rez):
        with self._zavor:
            if gen == self._generatie:
                self._coada.append((gen, callback, rez))

    def lanseaza_pasi(self, iterator, la_gata=None):
        """Cooperative inventory; returns a handle that is cancellable and promotable on request."""
        pas = _Pasi(self, iterator, la_gata)
        self._pasi.append(pas)
        self._in_curs += 1
        try:
            self._pregatiri.adauga(pas)
        except Exception:
            self._pasi.remove(pas)
            self._in_curs -= 1
            jurnal.eroare(self.et, 'pornirea inventarului')
            return None
        self._porneste_timer()
        return pas

    def in_curs(self):
        return self._in_curs

    def lanseaza(self, functie, la_gata, *args):
        """function(*args) in thread; la_gata(ok, rezultat_sau_mesaj) in the main thread."""
        self._in_curs += 1
        gen = self._generatie
        with self._pregatiri.zavor:
            self._pregatiri.urgente += 1

        def lucru():
            try:
                rez = (True, functie(*args))
            except Exception as e:
                rez = (False, '%s: %s' % (e.__class__.__name__, e))
            finally:
                with self._pregatiri.zavor:
                    self._pregatiri.urgente -= 1
            self._rezultat(gen, la_gata, rez)

        try:
            _porneste_fir(lucru)
        except Exception:
            with self._pregatiri.zavor:
                self._pregatiri.urgente -= 1
            self._in_curs -= 1
            jurnal.eroare(self.et, 'pornirea firului')
            return False
        self._porneste_timer()
        return True

    def _porneste_timer(self):
        if self._timer is None:
            from enigma import eTimer
            self._timer = eTimer()
            self._legatura = compat.conecteaza_timer(self._timer, self._goleste)
        self._timer.start(PAS_MS, False)

    def _goleste(self):
        while True:
            with self._zavor:
                if not self._coada:
                    break
                gen, la_gata, (ok, rez) = self._coada.popleft()
            if gen != self._generatie:
                continue
            self._in_curs -= 1
            if la_gata is not None:
                try:
                    la_gata(ok, rez)
                except Exception:
                    jurnal.eroare(self.et, 'callback din fundal')
        if self._in_curs <= 0:
            self._in_curs = 0
            try:
                self._timer.stop()
            except Exception:
                pass

    def opreste(self):
        """Results still arriving are discarded (callbacks are no longer called)."""
        with self._zavor:
            for pas in self._pasi:
                pas.anuleaza()
            self._pasi = []
            self._coada.clear()
            self._generatie += 1
            self._in_curs = 0
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass


# Connections kept to local relays. 0.1.4 (CLOSE_WAIT left in enigma2 towards 8890): a free
# connection left in the pool after the relay stopped was not being closed by anyone. Now:
#  - inchide_conexiunile(port) is called when stopping the relay, when holding, and when restarting it (start.Controller);
#  - a request started before closing no longer puts its connection into the pool (epoch);
#  - upon reuse, a connection that the relay has closed (socket readable = end of stream) or older than
#    VARSTA_MAX_S is closed and a new one is made;
#  - cere_json(hold=False) requests Connection: close and closes after response (capture, rare, from another plugin).
_CONEXIUNI = {}                       # (host, port) -> (HTTP connection held, free; release time)
_ZAVOR_CONEXIUNI = threading.Lock()
_EPOCA = [0]
CONEXIUNI_MAX = 4
VARSTA_MAX_S = 20.0                   # under TERMEN_TINUT_S (30 s) of the relay: we do not reuse what is about to close


def _monoton():
    from . import compat
    return compat.monoton()


def _inchide(c):
    if c is None:
        return
    try:
        c.close()
    except Exception:
        pass


def _inchisa_de_celalalt(c):
    """Does the free connection have something to read? On a kept connection, between requests, this means the relay has closed
    it (end of stream) or sent something inappropriate: either way, it is not reused. Does not wait (select with 0)."""
    try:
        import select
        s = c.sock
        if s is None:
            return True
        r, _, _ = select.select([s], [], [], 0)
        return bool(r)
    except Exception:
        return True


def _conexiune_noua(gazda, port, timp):
    try:
        from http.client import HTTPConnection
    except ImportError:               # Python 2.7
        from httplib import HTTPConnection
    return HTTPConnection(gazda, port, timeout=timp)


def _desparte_url(url):
    if not url.startswith('http://'):
        raise ValueError('doar http://')
    rest = url[7:]
    gazda_port, _, cale = rest.partition('/')
    gazda, _, port = gazda_port.partition(':')
    return gazda, int(port or 80), '/' + cale


def _ia_din_rezerva(cheie):
    with _ZAVOR_CONEXIUNI:
        intrare = _CONEXIUNI.pop(cheie, None)
    if intrare is None:
        return None
    c, liber_la = intrare
    if _monoton() - liber_la > VARSTA_MAX_S or _inchisa_de_celalalt(c):
        _inchide(c)
        return None
    return c


def cere_json(url, timp=1.5, limita=LIMITA_JSON, tine=True):
    """Blocking GET to the local relay. Only from a separate thread. No proxy (address is 127.0.0.1).
    keep=True: on a kept connection (one free on host:port, reused by the next request); a connection closed by
    the relay in the meantime is remade once. keep=False: Connection: close, the socket closes after the response. Code
    other than 200 or response too large -> exception (as before). The socket closes on any path other than the one where
    it enters, alive and clean, into the pool."""
    gazda, port, cale = _desparte_url(url)
    cheie = (gazda, port)
    epoca = _EPOCA[0]
    c = _ia_din_rezerva(cheie) if tine else None
    antet = {'Connection': 'keep-alive' if tine else 'close', 'User-Agent': 'hdsatelit-plugin'}
    for incercare in (0, 1):
        refolosita = c is not None
        if c is None:
            c = _conexiune_noua(gazda, port, timp)
        else:
            try:
                if c.sock is not None:
                    c.sock.settimeout(timp)
            except Exception:
                pass
        try:
            c.request('GET', cale, headers=antet)
            r = c.getresponse()
            date = r.read(limita + 1)
            inchide = bool(getattr(r, 'will_close', True))
            cod = r.status
        except Exception:
            _inchide(c)
            c = None
            if refolosita and incercare == 0:
                continue                  # the relay closed the kept connection in the meantime: a new one.
            raise
        try:
            if tine and not inchide and len(date) <= limita and cod == 200:
                with _ZAVOR_CONEXIUNI:
                    if (epoca == _EPOCA[0] and cheie not in _CONEXIUNI and len(_CONEXIUNI) < CONEXIUNI_MAX):
                        _CONEXIUNI[cheie] = (c, _monoton())
                        c = None
        finally:
            _inchide(c)
        if cod != 200:
            raise IOError('HTTP %d' % cod)
        if len(date) > limita:
            raise ValueError('raspuns prea mare')
        return json.loads(date.decode('utf-8'))
    raise IOError('fara raspuns')


def inchide_conexiunile(port=None):
    """Closes free connections (all, or only towards `port`). Ongoing requests no longer put them back into the pool.
    Does not wait for anything (close on a local socket), so it works from the main thread too."""
    with _ZAVOR_CONEXIUNI:
        _EPOCA[0] += 1
        chei = [k for k in _CONEXIUNI if port is None or k[1] == port]
        vechi = [_CONEXIUNI.pop(k)[0] for k in chei]
    for c in vechi:
        _inchide(c)
    return len(vechi)


def conexiuni_libere():
    """How many connections are in the pool (probes, log)."""
    with _ZAVOR_CONEXIUNI:
        return len(_CONEXIUNI)
