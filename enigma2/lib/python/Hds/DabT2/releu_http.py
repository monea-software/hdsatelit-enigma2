# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Common HTTP core of relays (releu_dab.py on 8898, releu_t2.py on 8889). Made by hdsatelit.com.
Runs ONLY in the separate relay process.

Single thread for all clients (selectors, non-blocking sockets) and an application data thread that publishes
chunks with publica(key, data). There is no thread per client. Each client has an output queue with fixed size:
whoever does not read fast enough is disconnected (no memory accumulation). The queue between the data thread
and the loop also has a limit in bytes: above it, chunks are discarded and counted.

Application
  gives: handler(server, client, path) -> Response | Stream
  | Wait la_tic(now) -> called from the loop at least 4 times per second (source starts/stops) publica(key,
data, at) gives chunks to clients only when the monotonic clock reaches `at` (0.7.4, DAB relay PCR rhythm): the loop
keeps future chunks in a heap and sleeps until the first one, without an extra thread. Without `at`, immediately.
Works on Python 3 and Python 2.7 (where selectors is missing: same contract, on poll or select, below).
"""
from __future__ import division

import collections
import heapq
import json
import os
import socket
import sys
import threading
import time

if sys.version_info[0] < 3:                           # Python 2.7: same names as on Python 3, from compat.py
    try:
        from compat import (monoton as _monoton, primeste as _primeste, trimite as _trimite, accepta as _accepta,
                            pereche_socluri as _pereche, BlockingIOError, InterruptedError)
    except ImportError:
        from .compat import (monoton as _monoton, primeste as _primeste, trimite as _trimite, accepta as _accepta,
                             pereche_socluri as _pereche, BlockingIOError, InterruptedError)
    OSError = EnvironmentError                        # noqa: A001  (on 2.7 IOError and socket.error are not OSError)
    _PY2 = True
else:
    _monoton = time.monotonic
    _primeste = socket.socket.recv
    _trimite = socket.socket.send
    _accepta = socket.socket.accept
    _pereche = socket.socketpair
    _PY2 = False

try:
    import selectors
except ImportError:                                   # Python 2.7: only what Server uses, on poll (Linux) or select
    import errno
    import math
    import select as _select

    class _Cheie(object):
        __slots__ = ('fileobj', 'fd', 'events', 'data')

        def __init__(self, fileobj, fd, events, data):
            self.fileobj, self.fd, self.events, self.data = fileobj, fd, events, data

    class _Selector(object):
        """register, unregister, modify, select, close: same as selectors.DefaultSelector."""

        def __init__(self):
            self._chei = {}
            self._poll = _select.poll() if hasattr(_select, 'poll') else None

        def _gaseste(self, f):
            try:
                fd = f if isinstance(f, int) else f.fileno()
                if fd in self._chei:
                    return fd
            except (EnvironmentError, ValueError):
                pass
            for fd, k in self._chei.items():               # socket may already be closed: searched by object
                if k.fileobj is f:
                    return fd
            raise KeyError(f)

        @staticmethod
        def _masca(ev):
            return (_select.POLLIN if ev & 1 else 0) | (_select.POLLOUT if ev & 2 else 0)

        def register(self, f, ev, data=None):
            fd = f if isinstance(f, int) else f.fileno()
            if fd in self._chei:
                raise KeyError('deja inregistrat: %r' % (f,))
            k = self._chei[fd] = _Cheie(f, fd, ev, data)
            if self._poll is not None:
                self._poll.register(fd, self._masca(ev))
            return k

        def unregister(self, f):
            fd = self._gaseste(f)
            k = self._chei.pop(fd)
            if self._poll is not None:
                try:
                    self._poll.unregister(fd)
                except (KeyError, EnvironmentError, ValueError):
                    pass
            return k

        def modify(self, f, ev, data=None):
            fd = self._gaseste(f)
            k = self._chei[fd]
            k.events, k.data = ev, data
            if self._poll is not None:
                self._poll.modify(fd, self._masca(ev))
            return k

        def select(self, timeout=None):
            rez = []
            try:
                if self._poll is not None:
                    ms = None if timeout is None else max(0, int(math.ceil(timeout * 1000)))
                    for fd, m in self._poll.poll(ms):
                        k = self._chei.get(fd)
                        # as in selectors: HUP/ERR wake up both reading and writing
                        ev = ((1 if m & ~_select.POLLOUT else 0) | (2 if m & ~_select.POLLIN else 0)) & (k.events if k else 0)
                        if ev:
                            rez.append((k, ev))
                    return rez
                r = [fd for fd, k in self._chei.items() if k.events & 1]
                w = [fd for fd, k in self._chei.items() if k.events & 2]
                if not r and not w:
                    if timeout:
                        time.sleep(timeout)
                    return rez
                rr, ww, xx = _select.select(r, w, w, timeout)
            except (_select.error, EnvironmentError) as e:
                if (e.args[0] if e.args else None) == errno.EINTR:
                    return rez
                raise
            rr, ww = set(rr), set(ww) | set(xx)
            for fd in rr | ww:
                k = self._chei.get(fd)
                ev = ((1 if fd in rr else 0) | (2 if fd in ww else 0)) & (k.events if k else 0)
                if ev:
                    rez.append((k, ev))
            return rez

        def close(self):
            self._chei.clear()
            self._poll = None

    class selectors(object):                          # noqa: N801  (same name as the module on Python 3)
        EVENT_READ = 1
        EVENT_WRITE = 2
        DefaultSelector = _Selector

CERERE_MAX = 8192
TERMEN_CERERE_S = 5.0
PAS_S = 0.25
AMANARE_MAX_S = 5.0                    # a piece with `la` does not stay in heap longer than this (safety net)
TOLERANTA_S = 0.002                    # what is due in the next 2 ms leaves now (without an extra wake-up)
MARJA_TREZIRE_S = 0.05                 # margin of skipped wake-up in publica(.., at) (see there)


class Raspuns(object):
    __slots__ = ('cod', 'tip', 'corp')

    def __init__(self, cod, corp=b'', tip='text/plain; charset=utf-8'):
        self.cod = cod
        self.tip = tip
        if _PY2 and not isinstance(corp, bytes):
            corp = corp if isinstance(corp, unicode) else unicode(corp)     # noqa: F821
        self.corp = corp if isinstance(corp, bytes) else str(corp).encode('utf-8') if not _PY2 else corp.encode('utf-8')


def json_raspuns(obiect, cod=200):
    if _PY2:
        # on 2.7 json with ensure_ascii=False mixes str and unicode (UnicodeDecodeError at the first name with diacritics);
        # with \\u the JSON is the same for any client
        return Raspuns(cod, json.dumps(obiect, separators=(',', ':')), 'application/json; charset=utf-8')
    return Raspuns(cod, json.dumps(obiect, ensure_ascii=False, separators=(',', ':')).encode('utf-8'),
                   'application/json; charset=utf-8')


class Flux(object):
    """Response without length: header then everything published on the key, until the client leaves."""
    __slots__ = ('cheie', 'tip', 'cap')

    def __init__(self, cheie, tip, cap=512 * 1024):
        self.cheie = cheie
        self.tip = tip
        self.cap = cap


class Asteapta(object):
    """Deferred response: fn(expired) -> Response | Stream | None, checked at every tick and wake-up.
    keys = sources it needs while waiting (application starts them)."""
    __slots__ = ('fn', 'termen', 'chei')

    def __init__(self, fn, secunde, chei=()):
        self.fn = fn
        self.termen = _monoton() + secunde
        self.chei = tuple(chei)


_MOTIVE = {200: 'OK', 400: 'Bad Request', 404: 'Not Found', 405: 'Method Not Allowed', 500: 'Internal Server Error',
           501: 'Not Implemented', 503: 'Service Unavailable', 504: 'Gateway Timeout'}


class Client(object):
    __slots__ = ('sock', 'intrare', 'iesire', 'stare', 'termen', 'cheie', 'cap', 'asteptare', 'scriere', 'nr', 'tinut',
                 'cereri')

    def __init__(self, sock, nr):
        self.sock = sock
        self.intrare = bytearray()
        self.iesire = bytearray()
        self.stare = 'cerere'          # request | wait | stream | final | kept (response sent, connection remains)
        self.termen = _monoton() + TERMEN_CERERE_S
        self.cheie = None
        self.cap = 0
        self.asteptare = None
        self.scriere = False
        self.nr = nr
        self.tinut = False             # client requested kept connection (HTTP/1.1 without close, or keep-alive)
        self.cereri = 0


TERMEN_TINUT_S = 30.0                  # a kept connection without a new request closes after this
CERERI_TINUT_MAX = 1000                # after this many requests on the same connection it closes (client reopens)


_WIN_MEM = []


def _win_mem():
    """Type and function for Windows, made once (ctypes remembers types forever)."""
    if not _WIN_MEM:
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD),
                        ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
                        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                        ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]
        k = ctypes.WinDLL('kernel32')
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        k.K32GetProcessMemoryInfo.restype = wintypes.BOOL
        _WIN_MEM.extend((PMC, k, ctypes))
    return _WIN_MEM


def rss_kb():
    """Resident memory of the process, in KB (Linux from /proc/self/statm, Windows via kernel32)."""
    try:
        with open('/proc/self/statm', 'rb') as f:
            return int(f.read().split()[1]) * (os.sysconf('SC_PAGE_SIZE') // 1024)
    except (OSError, ValueError, AttributeError, IndexError):
        pass
    if sys.platform == 'win32':
        try:
            PMC, k, ctypes = _win_mem()
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            if not k.K32GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
                return -1
            return pmc.WorkingSetSize // 1024
        except Exception:
            return -1
    return -1


class Server(object):
    amana = True                         # publica(key, data, at) knows how to give at a certain moment (DAB relay asks)

    def __init__(self, handler, la_tic=None, port=8898, gazda='127.0.0.1', max_clienti=32, coada_max=8 * 1024 * 1024,
                 jurnal=None, porturi_extra=()):
        """porturi_extra: other ports listened on with the same handler (e.g., T2 relay control port when streams
        are served by the binary). self.porturi_extra = ports obtained (0 = chosen by system)."""
        self.handler = handler
        self.la_tic = la_tic
        self.max_clienti = max_clienti
        self.coada_max = coada_max
        self.jurnal = jurnal or (lambda text: None)
        self.sel = selectors.DefaultSelector()
        self.asc = None
        self.ascultatori = []
        self.porturi_extra = []
        for i, p in enumerate([port] + [x for x in porturi_extra if x is not None]):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                if sys.platform != 'win32':
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind((gazda, p))
                s.listen(64)             # 20+ clients at once: on Windows a full queue delays connection by seconds
                s.setblocking(False)
            except Exception:
                s.close()
                for x in self.ascultatori:
                    x.close()
                raise
            self.ascultatori.append(s)
            if i == 0:
                self.asc = s
                self.port = s.getsockname()[1]
            else:
                self.porturi_extra.append(s.getsockname()[1])
            self.sel.register(s, selectors.EVENT_READ, ('asculta', s))
        self._trezire_r, self._trezire_w = _pereche()
        self._trezire_r.setblocking(False)
        self._trezire_w.setblocking(False)
        self.sel.register(self._trezire_r, selectors.EVENT_READ, 'trezire')
        self._trezit = False
        self._coada = collections.deque()      # (key, data, at) from the data thread
        self._coada_octeti = 0
        self._amanate = []                     # heap (at, nr, key, data): chunks waiting for their moment
        self._nr_amanat = 0                    # order at the same moment (and no comparison of keys or data)
        self._lacat = threading.Lock()
        self.clienti = {}                      # sock -> Client
        self.abonati = {}                      # key -> set(Client)
        self.gata = False
        self.cod_iesire = 0
        self.nr = 0
        self.contoare = {'conexiuni': 0, 'respinse_plin': 0, 'lenti_aruncati': 0, 'coada_aruncate': 0,
                         'cereri_rele': 0, 'exceptii_handler': 0, 'octeti_trimisi': 0, 'cereri': 0, 'cereri_tinute': 0,
                         'fluxuri': 0, 'amanate': 0}
        self.cereri_pe_cale = {}               # first part of the path -> number (diagnostic: who asks often)

    # ------------------------------------------------------------ from the data thread
    def publica(self, cheie, date, la=None):
        """Can be called from any thread. Does not block. at: the moment (monotonic clock) from which the chunk is given to
        clients; None = immediately. On the same key, moments are not allowed to decrease (order is kept by whoever publishes)."""
        n = len(date)
        with self._lacat:
            if self._coada_octeti + n > self.coada_max:
                self.contoare['coada_aruncate'] += 1
                return False
            self._coada_octeti += n
            self._coada.append((cheie, date, la))
        if la is None or self._trezire_ceruta(la):
            self.trezeste()
        return True

    def _trezire_ceruta(self, la):
        """No extra wake-up on each PES (processor): the loop takes the chunk from the queue at its next wake-up,
        and that comes before `at` when (1) `at` is later than PAS_S (loop never sleeps longer), or (2) in the heap
        there is already a chunk due before `at` (loop sleeps at most until it). No race: the loop looks in the queue
        just before select (runs), and here the heap is read after the chunk is already in the queue."""
        if la >= _monoton() + PAS_S + MARJA_TREZIRE_S:
            return False
        try:
            urmator = self._amanate[0][0]
        except IndexError:
            return True
        return urmator > la - MARJA_TREZIRE_S

    def trezeste(self):
        if not self._trezit:
            self._trezit = True
            try:
                _trimite(self._trezire_w, b'x')
            except (BlockingIOError, OSError):
                pass

    # ------------------------------------------------------------ interogari
    def chei_necesare(self):
        """key -> number of clients using it (streams + waits)."""
        rez = {}
        for cheie, s in self.abonati.items():
            if s:
                rez[cheie] = len(s)
        for c in self.clienti.values():
            if c.stare == 'asteapta' and c.asteptare is not None:
                for k in c.asteptare.chei:
                    rez[k] = rez.get(k, 0) + 1
        return rez

    def are_abonati(self, cheie):
        return bool(self.abonati.get(cheie))

    # ------------------------------------------------------------ loop
    def ruleaza(self):
        urmator_tic = 0.0
        while not self.gata:
            pas = PAS_S
            if self._coada:
                pas = 0.0                        # arrived after emptying, without wake-up (publica, _trezire_ceruta)
            elif self._amanate:
                pas = min(pas, max(0.0, self._amanate[0][0] - _monoton()))
            try:
                evenimente = self.sel.select(pas)
            except (OSError, ValueError) as e:
                self.jurnal('select: %s' % e)
                evenimente = []
            for cheie_sel, masca in evenimente:
                d = cheie_sel.data
                if isinstance(d, tuple):
                    self._accepta(d[1])
                elif d == 'trezire':
                    self._goleste_trezirea()
                else:
                    if masca & selectors.EVENT_READ:
                        self._citeste(d)
                    if masca & selectors.EVENT_WRITE and d.sock in self.clienti:
                        self._scrie(d)
            acum = _monoton()
            self._goleste_coada(acum)
            if evenimente or acum >= urmator_tic:
                self._verifica_asteptari(acum)
            if acum >= urmator_tic:
                urmator_tic = acum + PAS_S
                self._termene(acum)
                if self.la_tic is not None:
                    try:
                        self.la_tic(acum)
                    except Exception as e:
                        self.jurnal('la_tic: %r' % (e,))
        self.inchide()
        return self.cod_iesire

    def opreste(self, cod=0):
        self.cod_iesire = cod
        self.gata = True
        self.trezeste()

    def inchide(self):
        self._amanate = []
        for c in list(self.clienti.values()):
            self._arunca(c)
        for s in tuple(self.ascultatori) + (self._trezire_r, self._trezire_w):
            try:
                self.sel.unregister(s)
            except (KeyError, ValueError, OSError):
                pass
            try:
                s.close()
            except OSError:
                pass
        try:
            self.sel.close()
        except OSError:
            pass

    # ------------------------------------------------------------ interne
    def _goleste_trezirea(self):
        # first the socket is emptied, only then the flag is cleared (0.7.4). Conversely, a trezeste() from the data thread arriving
        # between the two would lose its byte in emptying, the flag would remain True with an empty socket and no publication
        # would wake the loop: everything would leave only at the PAS_S tick (DAB+ from satellite in 250 ms bursts, measured on SF8008 test receiver).
        # This way, a trezeste() skipped while the flag is still True is covered by _goleste_coada and _verifica_asteptari
        # from the same turn (runs after emptying), and one arriving after clearing writes again.
        try:
            while _primeste(self._trezire_r, 4096):
                pass
        except (BlockingIOError, OSError):
            pass
        self._trezit = False

    def _accepta(self, asc=None):
        asc = asc if asc is not None else self.asc
        for _ in range(64):
            try:
                s, _ = _accepta(asc)
            except (BlockingIOError, InterruptedError):
                return
            except OSError as e:
                self.jurnal('accept: %s' % e)
                return
            if len(self.clienti) >= self.max_clienti:
                self.contoare['respinse_plin'] += 1
                try:
                    s.send(b'HTTP/1.0 503 Service Unavailable\r\nConnection: close\r\n\r\n')
                except OSError:
                    pass
                s.close()
                continue
            s.setblocking(False)
            try:
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            self.nr += 1
            c = Client(s, self.nr)
            self.clienti[s] = c
            self.contoare['conexiuni'] += 1
            self.sel.register(s, selectors.EVENT_READ, c)

    def _citeste(self, c):
        try:
            b = _primeste(c.sock, 4096)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            self._arunca(c)
            return
        if not b:
            self._arunca(c)
            return
        if c.stare in ('tinut', 'asteapta') and c.tinut:
            # kept connection: next request can arrive before the response leaves; it is kept (with limit)
            if len(c.intrare) + len(b) <= CERERE_MAX:
                c.intrare += b
            return
        if c.stare != 'cerere':
            return                                          # after request we no longer care what it sends
        c.intrare += b
        self._citeste_din_intrare(c)

    def _citeste_din_intrare(self, c):
        i = c.intrare.find(b'\r\n\r\n')
        if i < 0:
            if len(c.intrare) > CERERE_MAX:
                self.contoare['cereri_rele'] += 1
                self._raspunde(c, Raspuns(400, 'cerere prea mare'))
            return
        antet = bytes(c.intrare[:i]).decode('latin-1', 'replace')
        # what comes after the header (a next request sent at once) remains for the next step
        rest = c.intrare[i + 4:]
        c.intrare = bytearray()
        randuri = antet.split('\r\n')
        linie = randuri[0].split()
        if len(linie) < 2:
            self.contoare['cereri_rele'] += 1
            c.tinut = False
            self._raspunde(c, Raspuns(400, 'cerere rea'))
            return
        c.tinut = _vrea_tinut(linie, randuri[1:]) and c.cereri < CERERI_TINUT_MAX
        c.cereri += 1
        self.contoare['cereri'] += 1
        if c.cereri > 1:
            self.contoare['cereri_tinute'] += 1
        if linie[0] not in ('GET', 'HEAD'):
            self._raspunde(c, Raspuns(405, 'doar GET'))
            return
        cale = linie[1].split('?', 1)[0]
        prima = cale.strip('/').split('/', 1)[0][:16]
        if prima in self.cereri_pe_cale or len(self.cereri_pe_cale) < 16:
            self.cereri_pe_cale[prima] = self.cereri_pe_cale.get(prima, 0) + 1
        if rest and c.tinut:
            c.intrare = bytearray(rest[:CERERE_MAX])
        try:
            r = self.handler(self, c, cale)
        except Exception as e:
            self.contoare['exceptii_handler'] += 1
            self.jurnal('handler %s: %r' % (cale, e))
            r = Raspuns(500, 'eroare interna')
        self._aplica(c, r)

    def _aplica(self, c, r):
        if r is None:
            return
        if isinstance(r, Asteapta):
            c.stare = 'asteapta'
            c.asteptare = r
            return
        c.asteptare = None
        if isinstance(r, Flux):
            c.stare = 'flux'
            c.tinut = False
            c.cheie = r.cheie
            c.cap = r.cap
            self.contoare['fluxuri'] += 1
            s = self.abonati.setdefault(r.cheie, set())
            if not s and self._amanate:
                # first subscriber: chunks left in the heap from a previous stream of the key (other TS, other PTS) do not reach
                # him; his stream starts with what is published from now on
                self._amanate = [x for x in self._amanate if x[2] != r.cheie]
                heapq.heapify(self._amanate)
            s.add(c)
            antet = ('HTTP/1.0 200 OK\r\nContent-Type: %s\r\nCache-Control: no-cache\r\nConnection: close\r\n\r\n'
                     % r.tip).encode('ascii')
            self._pune(c, antet)
            return
        self._raspunde(c, r)

    def _raspunde(self, c, r):
        if c.tinut:
            antet = ('HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nCache-Control: no-cache\r\n'
                     'Connection: keep-alive\r\n\r\n' % (r.cod, _MOTIVE.get(r.cod, 'OK'), r.tip, len(r.corp))
                     ).encode('ascii')
            c.stare = 'tinut'
        else:
            antet = ('HTTP/1.0 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nCache-Control: no-cache\r\n'
                     'Connection: close\r\n\r\n' % (r.cod, _MOTIVE.get(r.cod, 'OK'), r.tip, len(r.corp))).encode('ascii')
            c.stare = 'final'
        self._pune(c, antet + r.corp)

    def _pune(self, c, date):
        if c.cap and len(c.iesire) + len(date) > c.cap:
            self.contoare['lenti_aruncati'] += 1
            self._arunca(c)
            return
        c.iesire += date
        self._scrie(c)

    def _scrie(self, c):
        if c.iesire:
            try:
                n = _trimite(c.sock, c.iesire)
            except (BlockingIOError, InterruptedError):
                n = 0
            except OSError:
                self._arunca(c)
                return
            if n:
                del c.iesire[:n]
                self.contoare['octeti_trimisi'] += n
        if c.iesire:
            if not c.scriere:
                c.scriere = True
                self.sel.modify(c.sock, selectors.EVENT_READ | selectors.EVENT_WRITE, c)
        else:
            if c.scriere:
                c.scriere = False
                self.sel.modify(c.sock, selectors.EVENT_READ, c)
            if c.stare == 'final':
                self._arunca(c)
            elif c.stare == 'tinut' and c.sock in self.clienti:
                # response has left: connection waits for the next request (at most TERMEN_TINUT_S)
                c.stare = 'cerere'
                c.asteptare = None
                c.termen = _monoton() + TERMEN_TINUT_S
                if c.intrare and b'\r\n\r\n' in c.intrare:
                    self._citeste_din_intrare(c)

    def _goleste_coada(self, acum=None):
        amanate = self._amanate
        if self._coada:
            with self._lacat:
                bucati = self._coada
                self._coada = collections.deque()
                self._coada_octeti = 0
            if acum is None:
                acum = _monoton()
            for cheie, date, la in bucati:
                if la is None:
                    self._da(cheie, date)
                    continue
                # and those due pass through the heap: on a key they exit in the order of moments, after the oldest ones in the heap
                self._nr_amanat += 1
                heapq.heappush(amanate, (min(la, acum + AMANARE_MAX_S), self._nr_amanat, cheie, date))
                self.contoare['amanate'] += 1
        if amanate:
            if acum is None:
                acum = _monoton()
            prag = acum + TOLERANTA_S
            while amanate and amanate[0][0] <= prag:
                _la, _nr, cheie, date = heapq.heappop(amanate)
                self._da(cheie, date)

    def _da(self, cheie, date):
        s = self.abonati.get(cheie)
        if s:
            for c in tuple(s):
                self._pune(c, date)

    def _verifica_asteptari(self, acum):
        for c in [x for x in self.clienti.values() if x.stare == 'asteapta']:
            a = c.asteptare
            try:
                r = a.fn(acum >= a.termen)
            except Exception as e:
                self.contoare['exceptii_handler'] += 1
                self.jurnal('asteptare: %r' % (e,))
                r = Raspuns(500, 'eroare interna')
            if r is None and acum >= a.termen:
                r = Raspuns(504, 'fara date')
            if r is not None and c.sock in self.clienti:
                self._aplica(c, r)

    def _termene(self, acum):
        for c in [x for x in self.clienti.values() if x.stare == 'cerere' and acum > x.termen]:
            self._arunca(c)

    def _arunca(self, c):
        if self.clienti.pop(c.sock, None) is None:
            return
        if c.cheie is not None:
            s = self.abonati.get(c.cheie)
            if s is not None:
                s.discard(c)
                if not s:
                    del self.abonati[c.cheie]
        try:
            self.sel.unregister(c.sock)
        except (KeyError, ValueError, OSError):
            pass
        try:
            c.sock.close()
        except OSError:
            pass
        c.iesire = bytearray()
        c.asteptare = None


def _vrea_tinut(linie, randuri_antet):
    """HTTP/1.1 keeps the connection if close is not requested; HTTP/1.0 only with Connection: keep-alive."""
    conexiune = ''
    for r in randuri_antet:
        k, _, v = r.partition(':')
        if k.strip().lower() == 'connection':
            conexiune = v.strip().lower()
    if 'close' in conexiune:
        return False
    if len(linie) >= 3 and linie[2].upper() == 'HTTP/1.1':
        return True
    return 'keep-alive' in conexiune


class Argumente(object):
    pass


def muta_erorile():
    """Started from enigma2 with eConsoleAppContainer: the container's stdout/stderr pipes MUST remain open. If standard
    output closes (e.g., `>/dev/null` in the command), enigma2 sees the end of the stream, thinks the process has
    finished and does a BLOCKING waitpid in the main thread: the interface freezes as long as the relay lives (proven
    on Viper 4K V20). That is why the command has no redirects, and here we only move the Python sys.stdout/sys.stderr
    objects (descriptors 1 and 2 remain linked to pipes, unwritten). The path comes from HDS_ERORI."""
    cale = os.environ.get('HDS_ERORI')
    if not cale:
        return
    try:
        sys.stdout = open(os.devnull, 'w')
    except (IOError, OSError):
        pass
    try:
        sys.stderr = open(cale, 'w')
    except (IOError, OSError):
        try:
            sys.stderr = open(os.devnull, 'w')
        except (IOError, OSError):
            pass


def citeste_argumente(argv, optiuni, steaguri=(), pozitionale=('feed',), descriere=''):
    """Command line without argparse (argparse brings re and gettext: extra memory on the receiver).
    options: {'--name': (type, default)}; flags: ('--name', ...). Names become attributes with _ instead of -."""
    a = Argumente()
    for k, (_, v) in optiuni.items():
        setattr(a, k[2:].replace('-', '_'), v)
    for k in steaguri:
        setattr(a, k[2:].replace('-', '_'), False)
    poz = []
    i = 0
    while i < len(argv):
        x = argv[i]
        if x in ('-h', '--help'):
            sys.stdout.write('%s\n  argumente: %s\n  optiuni: %s %s\n' % (
                descriere, ' '.join(pozitionale), ' '.join('%s N' % k for k in optiuni), ' '.join(steaguri)))
            raise SystemExit(0)
        if x in steaguri:
            setattr(a, x[2:].replace('-', '_'), True)
        elif x.split('=', 1)[0] in optiuni:
            nume, _, val = x.partition('=')
            if not _:
                i += 1
                if i >= len(argv):
                    raise SystemExit('lipseste valoarea pentru %s' % nume)
                val = argv[i]
            tip = optiuni[nume][0]
            try:
                setattr(a, nume[2:].replace('-', '_'), tip(val))
            except ValueError:
                raise SystemExit('valoare gresita pentru %s: %s' % (nume, val))
        elif x.startswith('--'):
            raise SystemExit('optiune necunoscuta: %s' % x)
        else:
            poz.append(x)
        i += 1
    if len(poz) != len(pozitionale):
        raise SystemExit('se asteapta: %s' % ' '.join(pozitionale))
    for k, v in zip(pozitionale, poz):
        setattr(a, k, v)
    return a


def ciclu_viata(server, chei_active, porneste, opreste, inactiv_s, iesi_fara_clienti, stare):
    """Starts what is requested, stops what has no clients for inactiv_s seconds, exits when there is nothing
    left. chei_active: set with started keys (modified here). status: dict with 'last' {key: moment}
    and 'used' (last moment with any client; at startup = startup moment)."""
    acum = _monoton()
    necesare = server.chei_necesare()
    ultim = stare.setdefault('ultim', {})
    stare.setdefault('folosit', acum)
    if necesare:
        stare['folosit'] = acum
    for k in necesare:
        ultim[k] = acum
        if k not in chei_active:
            porneste(k)
            chei_active.add(k)
    for k in list(chei_active):
        if k not in necesare and acum - ultim.get(k, acum) >= inactiv_s:
            opreste(k)
            chei_active.discard(k)
            ultim.pop(k, None)
    if iesi_fara_clienti and not necesare and not chei_active and acum - stare['folosit'] >= inactiv_s:
        server.opreste(0)
