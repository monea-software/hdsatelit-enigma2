# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Where data for HdsDab and HdsT2mi relays comes from. Made by hdsatelit.com.
Runs ONLY in the separate relay process, never in enigma2.

  sections(pid, adapter=0, demux=0) -> iterator of whole sections (section filter or TAP)
  udp_din_mpe(sectiuni_iter, ip, port) -> iterator of UDP payloads from datagram_section (EN 301 192)
  pachete_ts(pid, type='auto') -> iterator of TS packet blocks of 188, aligned type: 'tap'
      (DMX_SET_PES_FILTER output=1 on demux), 'dvr' (output=2 + dvr0), 'http8001'
           (http://127.0.0.1:8001/<ref>), 'fifo' (recording in FIFO), 'auto' (= 'tap') PROVEN on
      receiver: T2-MI without losses comes ONLY via 'http8001' on the carrier service (ref_purtator); TAP
      loses ~35%, sections cut the stream, TS_TAP/dvr give 0.

Facts proven on HiSilicon 3798mv200:
  - DMX_SET_FILTER without table_id mask, flags 4: works, one read() = one section.
  - DMX_SET_PES_FILTER output=1 (TAP) on an MPE PID: driver reassembles, one read() = one full section.
  - output=2 and output=3: 0 bytes. Port 8001 with tuner held raw: 200 and then "400 Bad Request" in body.
  - What TAP gives on a PID T2-MI is not yet known: pachete_ts detects the format at startup (state['format']):
    'ts188' (0x47 every 188 bytes) or 'payload' (units without TS headers, packed here back into TS).

On computer devices do not exist: Demux/CititorFd classes can be replaced with fake sources (see
probes). MEMORY RULES (PROVEN on receiver, mandatory):
  1. DMX_SET_BUFFER_SIZE at most 1 MB. Tests with 8-32 MB left the HiSilicon video decoder out of memory
     ("VDEC_Chan_AllocMem no memory"): no channel had an image, a full reboot was required. 1 MB is
     requested; if the driver refuses, the default size remains (no other attempt is made).
  2. Nothing large in /tmp: it is RAM and competes with the decoder. Relays do not write data files; the log on
     stderr has a cap; the 'fifo' path receives only a true FIFO (a regular file in /tmp would fill the memory).
It runs on Python 3 and Python 2.7 (old images): on 2.7 reads come out as bytearray, so the index returns numbers."""
from __future__ import division

import errno
import os
import select
import socket
import struct
import sys
import time

if sys.version_info[0] < 3:                           # Python 2.7: same names as on Python 3, from compat.py
    try:
        from compat import (monoton as _monoton, citeste_fd as _citeste_fd, primeste as _primeste,
                            BlockingIOError, InterruptedError)
    except ImportError:
        from .compat import (monoton as _monoton, citeste_fd as _citeste_fd, primeste as _primeste,
                             BlockingIOError, InterruptedError)
    OSError = EnvironmentError                        # noqa: A001  (on 2.7 IOError and socket.error are not OSError)
    _TEXT = basestring                                # noqa: F821  (JSON returns unicode on 2.7)
    _lipeste = bytearray().join                       # b''.join does not accept bytearray on 2.7
else:
    _monoton = time.monotonic
    _citeste_fd = os.read
    _primeste = socket.socket.recv
    _TEXT = str
    _lipeste = b''.join


def _dmx_directions():
    # Standalone relay processes also run outside the receiver's Python package.
    try:
        with open('/proc/self/exe', 'rb') as exe:
            header = bytearray(exe.read(20))
        if (len(header) == 20 and header[:4] == b'\x7fELF'
                and header[4] in (1, 2) and header[5] in (1, 2)):
            machine = struct.unpack_from('<H' if header[5] == 1 else '>H', header, 18)[0]
            return (1 << 29, 4 << 29) if machine in (2, 8, 18, 20, 21, 43, 0x9026) else (0, 1 << 30)
    except (IOError, OSError):
        pass
    import platform
    if platform.machine().lower().startswith(('mips', 'ppc', 'powerpc', 'sparc', 'alpha')):
        return 1 << 29, 4 << 29
    return 0, 1 << 30


_NONE, _WRITE = _dmx_directions()
DMX_STOP = _NONE | 0x6f2a
DMX_SET_FILTER = _WRITE | 0x003c6f2b
DMX_SET_PES_FILTER = _WRITE | 0x00146f2c
DMX_SET_BUFFER_SIZE = _NONE | 0x6f2d
DMX_IN_FRONTEND = 0
DMX_OUT_DECODER, DMX_OUT_TAP, DMX_OUT_TS_TAP, DMX_OUT_TSDEMUX_TAP = 0, 1, 2, 3
DMX_PES_OTHER = 20
DMX_IMMEDIATE_START = 4

_FILTRU_SCT = struct.Struct('=H2x16s16s16sII')    # dmx_sct_filter_params, 60 bytes
_FILTRU_PES = struct.Struct('=H2xIIII')           # dmx_pes_filter_params, 20 bytes
_ZERO16 = b'\0' * 16
CITIRE = 65536                                    # a read() on TAP returns a whole unit: it does not read small
BUFFER_DEMUX_MAX = 1024 * 1024                    # RULE 1: never over 1 MB (video decoder runs out of memory)
BUFFER_DEMUX = BUFFER_DEMUX_MAX
SOCLU_8001 = 1024 * 1024                          # receive buffer for 8001 (kernel memory, also RAM)
_EOVERFLOW = getattr(errno, 'EOVERFLOW', 75)
_REPETA = (errno.EAGAIN, errno.EINTR, getattr(errno, 'EWOULDBLOCK', errno.EAGAIN))


def stare_noua():
    return {'citiri': 0, 'octeti': 0, 'depasiri': 0, 'goale': 0, 'erori': 0, 'sectiuni': 0, 'sectiuni_rele': 0,
            'udp': 0, 'udp_altele': 0, 'pachete_ts': 0, 'resincronizari': 0, 'forma': None, 'marimi': [],
            'pornit': time.time()}


# ---------------------------------------------------------------- devices (only on receiver)
class Demux(object):
    """/dev/dvb/adapterA/demuxD. The only place with ioctl."""

    def __init__(self, adapter=0, demux=0):
        import fcntl                                  # lazy: does not exist on Windows
        self._ioctl = fcntl.ioctl
        cale = '/dev/dvb/adapter%d/demux%d' % (adapter, demux)
        try:
            self.fd = os.open(cale, os.O_RDWR | os.O_NONBLOCK)
        except OSError:
            self.fd = os.open(cale, os.O_RDONLY | os.O_NONBLOCK)

    def buffer(self, marime=BUFFER_DEMUX):
        """RULE 1: at most 1 MB is requested; refused -> default remains, no further attempt.
        Returns the requested and accepted size, or 0 if the default remained."""
        marime = min(int(marime), BUFFER_DEMUX_MAX)
        try:
            self._ioctl(self.fd, DMX_SET_BUFFER_SIZE, marime)
            return marime
        except OSError:
            return 0

    def filtru_sectiuni(self, pid, flags=DMX_IMMEDIATE_START):
        # no table_id mask: on HiSilicon mask 0x3E lets nothing through
        self._ioctl(self.fd, DMX_SET_FILTER, _FILTRU_SCT.pack(pid, _ZERO16, _ZERO16, _ZERO16, 0, flags))

    def filtru_pes(self, pid, output=DMX_OUT_TAP, pes_type=DMX_PES_OTHER, flags=DMX_IMMEDIATE_START):
        self._ioctl(self.fd, DMX_SET_PES_FILTER, _FILTRU_PES.pack(pid, DMX_IN_FRONTEND, output, pes_type, flags))

    def citeste(self, timeout, marime=CITIRE):
        try:                                          # non-blocking fd: read first, select only when empty
            return _citeste_fd(self.fd, marime)
        except BlockingIOError:
            pass
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return None
        return os.read(self.fd, marime)

    def inchide(self):
        fd, self.fd = self.fd, -1
        if fd < 0:
            return
        try:
            self._ioctl(fd, DMX_STOP)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass


class CititorFd(object):
    """Character device or FIFO (dvr0, recording), non-blocking, with select. RULE 2: a regular file
    is refused (a recording in a /tmp file would fill the decoder's RAM)."""

    def __init__(self, cale):
        import stat
        try:
            mod = os.stat(cale).st_mode
        except OSError:
            mod = None
        if mod is not None and not (stat.S_ISFIFO(mod) or stat.S_ISCHR(mod)):
            raise ValueError('%s nu e FIFO sau dispozitiv: nu se citesc/scriu fisiere mari in /tmp' % cale)
        self.fd = os.open(cale, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0))

    def citeste(self, timeout, marime=CITIRE):
        try:
            b = _citeste_fd(self.fd, marime)
            if b:
                return b
        except BlockingIOError:
            pass
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return None
        return os.read(self.fd, marime)

    def inchide(self):
        fd, self.fd = self.fd, -1
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass


class TunerOcupat(OSError):
    """enigma2 cannot start the service (tuner busy): HTTP/1.x 503 as response (local server from 0.8.x)
    or 200 and then HTTP/1.x 400 in body (OE-Alliance streamserver; also for us when recording fails after header)."""


class CititorHttp(object):
    """TS stream from enigma2 stream server (port 8001). The streamserver tunes the tuner itself (and rotates
    the antenna), so the first data may come late: wait up to termen_date seconds. HTTP header is skipped; if another
    HTTP response comes in the body, TunerOcupat is raised. Socket is non-blocking: recv first, select only when
    there is no data."""

    def __init__(self, url_cale, gazda='127.0.0.1', port=8001, timeout=5.0, termen_date=90.0, la_sesiune=None):
        # la_sesiune(): called once, when enigma2 started a session (200 without error in body, or 200 and close without
        # data: even then the driver may have already lost the 4 MB zone). See common/sesiuni8001.py.
        self._la_sesiune = la_sesiune
        self.sesiune = False
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, SOCLU_8001)
            except OSError:
                pass
            s.settimeout(timeout)
            s.connect((gazda, port))
            s.sendall(('GET /%s HTTP/1.0\r\nHost: %s\r\nUser-Agent: hdsatelit\r\n\r\n'
                       % (url_cale.lstrip('/'), gazda)).encode('ascii'))
            s.setblocking(False)
        except Exception:
            s.close()
            raise
        self.s = s
        self._antet = bytearray()
        self._corp = None                 # first bytes of the body, until it is clear it is not another HTTP response
        self._inceput = True
        self._termen = _monoton() + termen_date
        self.fd = s.fileno()

    def _ocupat(self):
        return TunerOcupat(errno.EBUSY, 'serviciul nu porneste: %s'
                           % bytes(self._corp[:40]).decode('latin-1', 'replace').strip())

    def _noteaza_sesiunea(self):
        if self.sesiune:
            return
        self.sesiune = True
        if self._la_sesiune is not None:
            try:
                self._la_sesiune()
            except Exception:
                pass

    def citeste(self, timeout, marime=CITIRE):
        s = self.s
        if s is None:
            raise OSError(errno.EBADF, 'inchis')
        try:
            b = _primeste(s, marime)
        except (BlockingIOError, InterruptedError):
            if self._inceput and _monoton() > self._termen:
                raise OSError(errno.ETIMEDOUT, 'portul 8001 nu a dat date in termen')
            r, _, _ = select.select([s], [], [], timeout)
            if not r:
                return None
            try:
                b = _primeste(s, marime)
            except (BlockingIOError, InterruptedError):
                return None
        if not b:
            if self._inceput and self._corp is not None and self._corp[:7] == b'HTTP/1.':
                raise self._ocupat()
            if self._corp is not None or not self._inceput:
                self._noteaza_sesiunea()                  # 200 and then close: count it (cautious case)
            raise EOFError('serverul a inchis fluxul')
        if not self._inceput:
            return b
        if self._corp is None:
            self._antet += b
            i = self._antet.find(b'\r\n\r\n')
            if i < 0:
                if len(self._antet) > 16384:
                    raise OSError(errno.EPROTO, 'antet HTTP prea lung')
                return None
            linie = bytes(self._antet[:self._antet.find(b'\r\n')])
            if b' 200' not in linie:
                if linie[:7] == b'HTTP/1.' and b' 503' in linie[:16]:
                    # SCB0212A: local stream server returns 503 as response (not 400 after 200) when the service does not start;
                    # 400 from the header remains a protocol error (the server gives it only to a foreign request)
                    self._corp = bytearray(linie)
                    raise self._ocupat()
                raise OSError(errno.EPROTO, 'raspuns HTTP: %s' % linie[:60].decode('latin-1', 'replace'))
            self._corp = bytearray(self._antet[i + 4:])
            self._antet = None
        else:
            self._corp += b
        if len(self._corp) < 12:
            return None
        if self._corp[:7] == b'HTTP/1.' and b' 200' not in self._corp[:16]:
            raise self._ocupat()
        self._inceput = False
        self._noteaza_sesiunea()
        rest = bytes(self._corp)
        self._corp = None
        return rest

    def inchide(self):
        s, self.s = self.s, None
        if s is not None:
            try:
                s.close()
            except OSError:
                pass


def ref_purtator(feed):
    """Carrier service reference for port 8001: feed['ref_8001'] or feed['ref'] if it exists, otherwise
    1:0:1:SID:TSID:ONID:NS:0:0:0: from feed['carrier'] (or from the sid/tsid/onid/ns fields of the feed).
    Numbers: integers, or hex text with 0x."""
    for k in ('ref_8001', 'ref'):
        if feed.get(k):
            return str(feed[k])
    p = feed.get('purtator') if isinstance(feed.get('purtator'), dict) else feed

    def nr(v):
        if isinstance(v, _TEXT):
            v = v.strip()
            return int(v, 16) if v.lower().startswith('0x') else int(v)
        return int(v)
    try:
        sid, tsid, onid, ns = (nr(p[k]) for k in ('sid', 'tsid', 'onid', 'ns'))
    except (KeyError, TypeError, ValueError):
        return None
    return '1:0:1:%X:%X:%X:%X:0:0:0:' % (sid, tsid, onid, ns)


SESIUNI_8001_FEREASTRA = 4          # at most this many new 8001 sessions...
FEREASTRA_8001_S = 120.0            # ...in so many seconds (each session loses ~4 MB vmalloc in the HiSilicon driver)
PAUZA_8001_MAX_S = 30.0
DATE_BUNE_RESET_S = 60.0            # after so many seconds of good data, the pause returns to the startup one


class LimitaSesiuni(object):
    """Increasing pauses between reconnections and at most `maximum` sessions per sliding window. The clock can be set (probes)."""

    def __init__(self, pauza=3.0, maxim=SESIUNI_8001_FEREASTRA, fereastra=FEREASTRA_8001_S, pauza_max=PAUZA_8001_MAX_S,
                 ceas=None):
        self.pauza_start = max(0.0, float(pauza))
        self.pauza = self.pauza_start
        self.maxim = maxim
        self.fereastra = fereastra
        self.pauza_max = pauza_max
        self.ceas = ceas or _monoton
        self.sesiuni = []

    def sesiune(self):
        acum = self.ceas()
        self.sesiuni = [t for t in self.sesiuni if acum - t < self.fereastra] + [acum]

    def date_bune(self, de_cand_s):
        if de_cand_s >= DATE_BUNE_RESET_S:
            self.pauza = self.pauza_start

    def urmatoarea_pauza(self):
        """Seconds to wait before the next attempt (pause increases for the next time)."""
        acum = self.ceas()
        self.sesiuni = [t for t in self.sesiuni if acum - t < self.fereastra]
        p = self.pauza
        self.pauza = min(self.pauza_max, max(self.pauza_start, self.pauza * 2 or 1.0))
        if len(self.sesiuni) >= self.maxim:
            p = max(p, self.sesiuni[0] + self.fereastra - acum)
        return p


_LIMITE = {}


def _noteaza_sesiune_8001(stare, cine):
    stare['sesiuni_8001'] = stare.get('sesiuni_8001', 0) + 1
    try:
        try:
            from . import sesiuni8001
        except (ImportError, ValueError, SystemError):
            import sesiuni8001
        sesiuni8001.noteaza(cine)
    except Exception:
        pass


def _gen_http(ref, oprire, stare, gazda, port, termen_date, pauza, CititorFlux, cine='releu'):
    """Reads from 8001 with reconnect: tuner busy (503 in header or 400 in body), refusal, timeout or stream closed ->
    pause and retry, until stop. Consumer (decapsulator) remains on between attempts. Each 8001
    session loses memory in driver: pauses increase (pause, 2x, ... up to 30 s) and at most SESIUNI_8001_FEREASTRA
    sessions are opened on FEREASTRA_8001_S; sessions are counted in /tmp/hds-8001-sesiuni."""
    # a limit per process and per service: survives the reopening of the source by the relay
    cheie = (gazda, port, ref)
    limita = _LIMITE.get(cheie)
    if limita is None:
        if len(_LIMITE) > 16:
            _LIMITE.clear()
        limita = _LIMITE[cheie] = LimitaSesiuni(pauza)

    def asteapta():
        p = limita.urmatoarea_pauza()
        stare['http_pauza_s'] = round(p, 1)
        if oprire is None:
            time.sleep(p)
            return False
        return oprire.wait(p)

    def la_sesiune():
        limita.sesiune()
        _noteaza_sesiune_8001(stare, cine)
    while oprire is None or not oprire.is_set():
        stare['http_incercari'] = stare.get('http_incercari', 0) + 1
        stare['http_astept'] = True
        try:
            if CititorFlux is None:
                dev = CititorHttp(ref, gazda=gazda, port=port, termen_date=termen_date, la_sesiune=la_sesiune)
            else:
                dev = CititorFlux(ref)
                if getattr(dev, 'sesiune_la_conectare', False):
                    la_sesiune()
        except OSError as e:
            stare['http_ultima_eroare'] = '%s: %s' % (type(e).__name__, e)
            if asteapta():
                return
            continue
        date_de_la = None
        try:
            for b in _citiri(dev, oprire, stare):
                if stare['http_astept']:
                    stare['http_astept'] = False
                    stare['http_conectari'] = stare.get('http_conectari', 0) + 1
                    date_de_la = _monoton()
                yield b
            return                                        # shutdown
        except TunerOcupat as e:
            stare['http_ocupat'] = stare.get('http_ocupat', 0) + 1
            stare['http_ultima_eroare'] = str(e)
        except (OSError, EOFError) as e:
            stare['http_ultima_eroare'] = '%s: %s' % (type(e).__name__, e)
        if date_de_la is not None:
            limita.date_bune(_monoton() - date_de_la)
        if asteapta():
            return


# ---------------------------------------------------------------- common read loop
def _citiri(dev, oprire, stare, timeout=0.5, marime=CITIRE):
    """Reads from a device until stop. EOVERFLOW counted, EAGAIN/EINTR ignored."""
    cit = dev.citeste
    try:
        while oprire is None or not oprire.is_set():
            try:
                b = cit(timeout, marime)
            except OSError as e:
                if e.errno == _EOVERFLOW:
                    stare['depasiri'] += 1
                    continue
                if e.errno in _REPETA:
                    continue
                raise
            if b is None:
                continue
            if not b:
                stare['goale'] += 1
                if stare['goale'] % 64 == 0:
                    time.sleep(0.01)                  # do not spin in place if the driver gives 0 bytes
                continue
            stare['citiri'] += 1
            stare['octeti'] += len(b)
            yield b
    finally:
        dev.inchide()


class _Sursa(object):
    """Iterator with state and stop; stop closes the device at the next select exit (<= 0.5 s)."""

    def __init__(self, gen, stare, oprire, dev=None):
        self._gen = gen
        self.stare = stare
        self.oprire = oprire
        self.dev = dev

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._gen)

    next = __next__                                   # iterator protocol on Python 2.7

    def opreste(self):
        if self.oprire is not None:
            self.oprire.set()

    def close(self):
        self._gen.close()


class _Oprire(object):
    """Like threading.Event, without thread (set from another thread, read in loop)."""
    __slots__ = ('_v',)

    def __init__(self):
        self._v = False

    def set(self):
        self._v = True

    def is_set(self):
        return self._v

    def wait(self, secunde):
        capat = _monoton() + secunde
        while not self._v and _monoton() < capat:
            time.sleep(0.05)
        return self._v


# ---------------------------------------------------------------- sectiuni
def imparte_sectiuni(bloc, stare):
    """One read -> whole sections. Usually one read is exactly one section (fast path)."""
    n = len(bloc)
    if n >= 3:
        lung = 3 + (((bloc[1] & 0x0F) << 8) | bloc[2])
        if lung == n:
            stare['sectiuni'] += 1
            yield bloc
            return
    o = 0
    while o + 3 <= n:
        if bloc[o] == 0xFF:                              # padding after the last section
            return
        lung = 3 + (((bloc[o + 1] & 0x0F) << 8) | bloc[o + 2])
        if o + lung > n:
            stare['sectiuni_rele'] += 1
            return
        stare['sectiuni'] += 1
        yield bloc[o:o + lung]
        o += lung


def _gen_sectiuni(citiri, stare):
    # fast path (one read = one section) without a new generator on each read
    for b in citiri:
        n = len(b)
        if n >= 3 and 3 + (((b[1] & 0x0F) << 8) | b[2]) == n:
            stare['sectiuni'] += 1
            yield b
        else:
            for s in imparte_sectiuni(b, stare):        # no `yield from`: the file compiles on 2.7 as well
                yield s


def sectiuni(pid, adapter=0, demux=0, cale='filtru', oprire=None, stare=None, Dispozitiv=None):
    """Whole sections from a PID. 'filter' path (DMX_SET_FILTER, proven) or 'tap' (PES output=1, proven)."""
    stare = stare if stare is not None else stare_noua()
    oprire = oprire if oprire is not None else _Oprire()
    dev = (Dispozitiv or Demux)(adapter, demux)
    try:
        stare['buffer_demux'] = dev.buffer(BUFFER_DEMUX)
        if cale == 'tap':
            dev.filtru_pes(pid, DMX_OUT_TAP)
        else:
            dev.filtru_sectiuni(pid)
    except Exception:
        dev.inchide()
        raise
    stare['sursa'] = 'sectiuni-%s pid 0x%04X' % (cale, pid)
    return _Sursa(_gen_sectiuni(_citiri(dev, oprire, stare), stare), stare, oprire, dev)


# ---------------------------------------------------------------- MPE -> UDP
_IPV4 = struct.Struct('>BxHxxHBB2x4s4s')             # ver/ihl, total, flags+frag, ttl, proto, source, dest
_IPV4_UDP = struct.Struct('>B5xHxB6x4s2xHH')         # ver/ihl, flags+frag, proto, dest; UDP (no IP options): dest port, length
_UDP = struct.Struct('>2xHH')                        # port dest, lungime
_LLC_IPV4 = b'\xaa\xaa\x03\x00\x00\x00\x08\x00'


def udp_din_mpe(sectiuni_iter, ip, port, stare=None):
    """datagram_section (table_id 0x3E) -> UDP payload for ip:port (ip '' or None = any, port 0 = any). No
    CRC32 in Python (expensive); EDI has its own CRC on PF and AF. IP fragments are not reassembled."""
    stare = stare if stare is not None else stare_noua()
    dest = socket.inet_aton(ip) if ip else None
    port = int(port or 0)
    un_ipv4 = _IPV4_UDP.unpack_from
    un_udp = _UDP.unpack_from
    for s in sectiuni_iter:
        n = len(s)
        if n < 12 + 28 + 4 or s[0] != 0x3E:
            stare['udp_altele'] += 1
            continue
        capat = 3 + (((s[1] & 0x0F) << 8) | s[2]) - 4    # no CRC32/checksum at the tail
        if capat > n - 4:
            stare['sectiuni_rele'] += 1
            continue
        o = 12
        if s[5] & 2:                                     # LLC/SNAP
            if s[12:20] != _LLC_IPV4:
                stare['udp_altele'] += 1
                continue
            o = 20
        if capat - o < 28:
            stare['udp_altele'] += 1
            continue
        # IPv4 header without options and the UDP one from a single read (end - o >= 28, so bytes exist)
        verihl, frag, proto, dst, pd, ulen = un_ipv4(s, o)
        if verihl != 0x45:
            ihl = (verihl & 0x0F) * 4
            if verihl >> 4 != 4 or ihl < 20:
                stare['udp_altele'] += 1
                continue
        else:
            ihl = 20
        if proto != 17 or (frag & 0x3FFF) or (dest is not None and dst != dest):
            stare['udp_altele'] += 1
            continue
        u = o + ihl
        if ihl != 20:
            if u + 8 > capat:
                stare['sectiuni_rele'] += 1
                continue
            pd, ulen = un_udp(s, u)
        if port and pd != port:
            stare['udp_altele'] += 1
            continue
        if ulen < 8 or u + ulen > capat:
            # 10E 11220.9 V (Salisbury): encapsulator writes section_length 2 bytes smaller, so the datagram
            # enters over the CRC space. The whole datagram is still in the section; EDI verifies its own CRCs.
            if ulen >= 8 and u + ulen <= n:
                stare['udp_sectiune_scurta'] = stare.get('udp_sectiune_scurta', 0) + 1
            else:
                stare['sectiuni_rele'] += 1
                continue
        stare['udp'] += 1
        yield s[u + 8:u + ulen]


# ---------------------------------------------------------------- TS
_SYNC = {}


def _sincron(k):
    s = _SYNC.get(k)
    if s is None:
        s = _SYNC[k] = b'\x47' * k
    return s


def aliniaza_188(blocuri, stare):
    """Arbitrary blocks -> blocks of 188 whole packets, with 0x47 every 188. Sync verification is done
    with a slice of 188 by 188 (in C), not packet by packet."""
    rest = b''
    for b in blocuri:
        if rest:
            b = rest + b
            rest = b''
        n = len(b)
        o = 0
        while True:
            if n - o < 188:
                rest = b[o:]
                break
            if b[o] != 0x47 or (n - o >= 376 and b[o + 188] != 0x47):
                i = _gaseste_sincron(b, o + 1)
                stare['resincronizari'] += 1
                if i < 0:
                    rest = b[max(o, n - 375):]
                    break
                o = i
                continue
            k = (n - o) // 188
            bloc = b[o:o + k * 188] if (o or k * 188 != n) else b
            felii = bloc[::188]
            if felii != _sincron(k):
                j = _prima_diferenta(felii)
                if j > 0:
                    stare['pachete_ts'] += j
                    yield bloc[:j * 188]
                o += j * 188 + 1
                i = _gaseste_sincron(b, o)
                stare['resincronizari'] += 1
                if i < 0:
                    rest = b[max(o, n - 375):]
                    break
                o = i
                continue
            stare['pachete_ts'] += k
            yield bloc
            o += k * 188


def _prima_diferenta(felii):
    for j, x in enumerate(felii):
        if x != 0x47:
            return j
    return len(felii)


def _gaseste_sincron(b, de_la):
    n = len(b)
    i = b.find(b'\x47', de_la)
    while 0 <= i:
        if i + 376 < n:
            if b[i + 188] == 0x47 and b[i + 376] == 0x47:
                return i
        elif i + 188 < n:
            if b[i + 188] == 0x47:
                return i
        else:
            return i                                     # too little to verify: try here
        i = b.find(b'\x47', i + 1)
    return -1


def este_ts188(b):
    n = len(b)
    return n >= 188 and n % 188 == 0 and b[::188] == _sincron(n // 188)


def ts_din_sarcini(unitati, pid, stare):
    """Units without TS headers (as TAP can give them) -> TS packets on PID, each unit with PUSI and pointer_field
    0, the rest of the packet filled with 0xFF (ISO 13818-1)."""
    cc = 0
    p1 = 0x40 | ((pid >> 8) & 0x1F)
    p2 = pid & 0xFF
    for u in unitati:
        out = bytearray()
        o = 0
        n = len(u)
        prima = True
        while o < n:
            if prima:
                bucata = u[o:o + 183]
                out.extend((0x47, p1, p2, 0x10 | cc, 0))      # on 2.7 bytes(tuple) would give the text of the tuple
            else:
                bucata = u[o:o + 184]
                out.extend((0x47, p1 & 0x1F, p2, 0x10 | cc))
            out += bucata
            loc = (183 if prima else 184) - len(bucata)
            if loc:
                out += b'\xff' * loc
            o += len(bucata)
            cc = (cc + 1) & 0x0F
            prima = False
        if out:
            stare['pachete_ts'] += len(out) // 188
            yield bytes(out)


def _gen_ts(citiri, pid, stare, forma, impacheteaza=True):
    """Format detection at startup: the first reads tell if 188 packets or units without headers are coming."""
    it = iter(citiri)
    primele = []
    if forma == 'auto':
        for b in it:
            primele.append(b)
            if len(stare['marimi']) < 20:
                stare['marimi'].append(len(b))
            if len(primele) >= 4 or sum(len(x) for x in primele) >= 4 * 188:
                break
        if not primele:
            return
        lipit = _lipeste(primele)
        i = _gaseste_sincron(lipit, 0) if lipit[:1] != b'\x47' else 0
        ts = (0 <= i < 188 and len(lipit) - i >= 376 and lipit[i + 188] == 0x47 and lipit[i + 376] == 0x47)
        forma = 'ts188' if ts else 'sarcina'
    stare['forma'] = forma

    def tot():
        for b in primele:
            yield b
        for b in it:
            yield b
    if forma == 'ts188':
        blocuri = aliniaza_188(tot(), stare)
    elif impacheteaza:
        blocuri = ts_din_sarcini(tot(), pid, stare)
    else:
        blocuri = tot()                                  # raw units (t2mi_decap -r, eti.SarciniTS)
    try:
        for b in blocuri:
            yield b
    finally:
        blocuri.close()                                  # like `yield from`: stop immediately closes the underlying source


def pachete_ts(pid, fel='auto', adapter=0, demux=0, ref=None, fifo=None, forma='auto', output_tap=DMX_OUT_TAP,
               oprire=None, stare=None, Dispozitiv=None, CititorFisier=None, CititorFlux=None, impacheteaza=True,
               gazda_8001='127.0.0.1', port_8001=8001, termen_8001=90.0, pauza_8001=3.0, cine='releu'):
    """Aligned 188 TS packet blocks. For 'tap' the format is detected (state['format']).
    pack=False: in 'payload' format units come raw (consumer knows how to take them). 'fifo'
    and 'http8001' give the whole transponder/service: PID filtering is done by the consumer (t2mi_decap -p).
    'http8001' reconnects itself (tuner busy, antenna rotating, stream stopped) until stop."""
    stare = stare if stare is not None else stare_noua()
    oprire = oprire if oprire is not None else _Oprire()
    if fel == 'auto':
        fel = 'tap'
    dev = None
    try:
        if fel == 'tap':
            dev = (Dispozitiv or Demux)(adapter, demux)
            stare['buffer_demux'] = dev.buffer(BUFFER_DEMUX)
            dev.filtru_pes(pid, output_tap)
            gen = _gen_ts(_citiri(dev, oprire, stare), pid, stare, forma, impacheteaza)
        elif fel == 'dvr':
            dev = (Dispozitiv or Demux)(adapter, demux)
            stare['buffer_demux'] = dev.buffer(BUFFER_DEMUX)
            dev.filtru_pes(pid, DMX_OUT_TS_TAP)
            try:
                dvr = (CititorFisier or CititorFd)('/dev/dvb/adapter%d/dvr%d' % (adapter, demux))
            except Exception:
                dev.inchide()
                raise
            gen = _gen_dvr(dev, dvr, oprire, stare)
        elif fel == 'http8001':
            if not ref:
                raise ValueError('http8001 cere ref (referinta serviciului)')
            gen = _gen_ts(_gen_http(ref, oprire, stare, gazda_8001, port_8001, termen_8001, pauza_8001, CititorFlux, cine),
                          pid, stare, 'ts188')
        elif fel == 'fifo':
            if not fifo:
                raise ValueError('fifo cere calea')
            dev = (CititorFisier or CititorFd)(fifo)
            gen = _gen_ts(_citiri(dev, oprire, stare), pid, stare, 'ts188')
        else:
            raise ValueError('fel necunoscut: %r' % (fel,))
    except Exception:
        if dev is not None:
            dev.inchide()
        raise
    stare['sursa'] = 'ts-%s pid 0x%04X' % (fel, pid)
    return _Sursa(gen, stare, oprire, dev)


def _gen_dvr(demux, dvr, oprire, stare):
    blocuri = aliniaza_188(_citiri(dvr, oprire, stare), stare)
    try:
        for b in blocuri:
            yield b
    finally:
        blocuri.close()                                  # dvr first (like `yield from`), then demux
        stare['forma'] = stare['forma'] or 'ts188'
        demux.inchide()


# ---------------------------------------------------------------- Python 2.7
if sys.version_info[0] < 3:
    # On 2.7 os.read and recv give str, and str[i] is a 1-character string: `b[o] != 0x47` would always be true,
    # without any error. Reads are done as bytearray once, at the device exit (one copy per read, not per byte);
    # functions that can receive data from elsewhere receive it the same way. On Python 3 none of this exists.
    def _ca_bytearray(blocuri):
        for b in blocuri:
            yield b if type(b) is bytearray else bytearray(b)

    _citiri_3, _udp_din_mpe_3, _aliniaza_188_3, _imparte_sectiuni_3 = _citiri, udp_din_mpe, aliniaza_188, imparte_sectiuni

    def _citiri(dev, oprire, stare, timeout=0.5, marime=CITIRE):
        return _ca_bytearray(_citiri_3(dev, oprire, stare, timeout, marime))

    def udp_din_mpe(sectiuni_iter, ip, port, stare=None):
        return _udp_din_mpe_3(_ca_bytearray(sectiuni_iter), ip, port, stare)

    def aliniaza_188(blocuri, stare):
        return _aliniaza_188_3(_ca_bytearray(blocuri), stare)

    def imparte_sectiuni(bloc, stare):
        return _imparte_sectiuni_3(bloc if type(bloc) is bytearray else bytearray(bloc), stare)
