# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""DAB+ relay from satellite, on 127.0.0.1:8898 (Hds/DabT2/profil.py, DAB.port). Made by hdsatelit.com.
Runs as a separate process (nice 10), started by plugin; never in enigma2.

  python3 releu_dab.py /tmp/hdsdab-feed.json [--port 8898] [--inactiv 10] [--iesi-fara-clienti]

  GET /stare JSON: source, bitrate, errors, CPU, memory GET /audio/<setting>
  DAB+ audio decoding for .ts streams: automatic | hardware | software (setting changed in DAB screen, on TV
                             or web page; applied instantly with new PMT in TS) GET /dab/<feed>/lista JSON:
  stations (responds when FIC is complete or after max 6 s) GET /dab/<feed>/<SID> audio:
  LOAS (DAB+) or MP2 (DAB); SID decimal (as written in the bouquet) or 0x... / hex GET /dab/<feed>/<SID>.ts
  same audio in a single-program TS (PAT/PMT, PES with PTS, PCR), for hardware playback (type 1 reference
                             with http path): LATM/LOAS on stream_type 0x11, MP2 on 0x03; paced at PCR rate
                             (RitmPcr, --ritm), not in source bursts. On tuners that don't support DAB+ AAC
                             (960 frames; Broadcom/Vu+) DAB+ is decoded here and output as MP2 (0x03):
                             Hds/DabT2/sunet_software.py; "audio" setting in feed or --sunet automatic|hardware|software

Memory: see RULES in common/surse.py (demux at most 1 MB, nothing large in /tmp). The relay does not write files.
The source starts at the first client and stops after --inactive seconds without clients; with --exit-without-clients
the process exits then. One data thread (source -> EDI/ETI -> FIC -> DAB+) and one thread for all HTTP clients.
Feed (JSON): id, type (edi|ts2na|ts2na12|tsniv2ni), pid, ip, port, adapter, demux; optional drum_sectiuni
(filter|tap), drum_ts (http8001|tap|dvr|fifo), ref_8001 or carrier {sid, tsid, onid, ns}, port_8001, fifo. EDI
works on sections (proven). ETI in TS works implicitly on 8001 when the carrier reference exists, otherwise TAP.
Works on Python 3 and on Python 2.7 (old images, without the second Python): helpers in common/compat.py."""
from __future__ import division

import json
import os
import struct
import sys
import threading
import time

AICI = os.path.dirname(os.path.abspath(__file__))
# Common code (surse.py, releu_http.py, compat.py) is searched in order: in HDSatelit image two levels up
# (Hds/DabT2/dab/motor -> Hds/DabT2); as plugin in Plugins/SystemPlugins/HdsComun (next to Extensions, then fixed
# path), before previous comun/ directories (a remnant from an old installation must not be picked up instead); in
# sources (S) the common is S/comun, found via the last path. A folder is entered only if it has surse.py.
for _d in (AICI, os.path.dirname(AICI)):
    if os.path.isdir(_d) and _d not in sys.path:
        sys.path.append(_d)
for _d in (os.path.normpath(os.path.join(AICI, '..', '..')),
           os.path.normpath(os.path.join(AICI, '..', '..', '..', 'SystemPlugins', 'HdsComun')),
           '/usr/lib/enigma2/python/Plugins/SystemPlugins/HdsComun',
           os.path.join(os.path.dirname(AICI), 'comun'),
           os.path.normpath(os.path.join(AICI, '..', '..', '..', 'comun'))):
    if os.path.isfile(os.path.join(_d, 'surse.py')) and _d not in sys.path:
        sys.path.append(_d)

import dab_edi                     # noqa: E402
import releu_http as H             # noqa: E402
import surse                       # noqa: E402
try:                               # 0.8.0: station text (DLS) and images (MOT SlideShow); without it, only audio
    import pad as _pad             # noqa: E402
except Exception:                  # pragma: no cover
    _pad = None

if sys.version_info[0] < 3:        # Python 2.7: same names as on Python 3
    from compat import (monoton as _monoton, ceas_procesor as _ceas_procesor, citeste_fd as _citeste_fd,  # noqa: E402
                        BlockingIOError)
    OSError = EnvironmentError     # noqa: A001  (on 2.7 IOError and socket.error are not OSError)
else:
    _monoton = time.monotonic
    _ceas_procesor = time.process_time
    _citeste_fd = os.read

# port when feed has no http_port (started manually): same as profile.DAB.port; relay runs as separate process,
# without Hds package, so the value stays here too
PORT_IMPLICIT = 8898
CHEIE_SURSA = 'sursa'
ASTEPTARE_LISTA_S = 6.0
CAP_CLIENT = 256 * 1024            # ~20 s of audio at 96 kbit/s; beyond that the client is too slow
FELURI = ('edi', 'ts2na', 'ts2na12', 'tsniv2ni')


class Jurnal(object):
    """On stderr (plugin redirects it to /tmp/hdsdab-releu.err), with the same message at most once every 10 s."""

    PLAFON = 64 * 1024              # RULE 2: stderr ends up in a file in /tmp (RAM); above limit it stays silent

    def __init__(self):
        self._ultim = {}
        self.scris = 0

    def __call__(self, text):
        if self.scris >= self.PLAFON:
            return
        acum = _monoton()
        cheie = text[:40]
        if acum - self._ultim.get(cheie, -99) < 10:
            return
        if len(self._ultim) > 200:
            self._ultim.clear()
        self._ultim[cheie] = acum
        try:
            linie = '%s releu_dab: %s\n' % (time.strftime('%H:%M:%S'), text[:300])
            self.scris += len(linie)
            sys.stderr.write(linie)
            sys.stderr.flush()
        except Exception:
            pass


class DemuxFisier(object):
    """Fake source for testing: sections from a file (4-byte length + section), in loop, at given bitrate.
    Same interface as surse.Demux. Does not keep file in memory."""
    cale = None
    kbit = 1178.0

    def __init__(self, adapter=0, demux=0):
        self.f = open(DemuxFisier.cale, 'rb')
        self.t0 = _monoton()
        self.trimis = 0
        self.rata = DemuxFisier.kbit * 1000 / 8

    def buffer(self, marime):
        pass

    def filtru_sectiuni(self, pid, flags=4):
        pass

    def filtru_pes(self, pid, output=1, pes_type=20, flags=4):
        pass

    def citeste(self, timeout, marime=65536):
        if self.f is None:
            raise OSError(9, 'inchis')
        voie = (_monoton() - self.t0) * self.rata
        if self.trimis > voie:
            time.sleep(min(timeout, (self.trimis - voie) / self.rata))
            return None
        h = self.f.read(4)
        if len(h) < 4:
            self.f.seek(0)
            h = self.f.read(4)
            if len(h) < 4:
                raise EOFError('fisier gol')
        n = struct.unpack('>I', h)[0]
        b = self.f.read(n)
        self.trimis += len(b)
        return b

    def inchide(self):
        f, self.f = self.f, None
        if f is not None:
            f.close()


GRUPARE_S = 0.1                    # pause between read bursts (see CitireGrupata)
PRAG_FLUX = 32 * 1024              # stream (8001, fifo): a read smaller than this means the socket is empty


class CitireGrupata(object):
    """Device (demux) read in bursts: read without waiting as long as there is data, and when empty the thread sleeps
    GRUPARE_S instead of waking up at every section. A 1.2 Mbit/s EDI stream arrives in ~200 sections per
    second: reading one by one means ~200 wakeups, each with failed read, exception, select and read; in bursts ~10
    wakeups per second remain (measured on PC with Linux, relay as process, EDI 1212 kbit/s and one
    client: ~1.2% -> ~0.36% of a core, along with faster decoding). Bytes and their order remain the same. If nothing
    arrives twice in a row, it waits in select (no frequent wakeups when stream is stopped). Demux keeps 1 MB in
    buffer, i.e., ~7 s of stream at 1.2 Mbit/s."""

    def __init__(self, dev, pauza=GRUPARE_S):
        self.dev = dev
        self.pauza = pauza
        self.goale = 0
        # real demux (non-blocking fd): direct read, without another Python call on every section; a read error
        # (EOVERFLOW etc.) bubbles up just like from Demux.citeste
        self._fd = dev.fd if type(dev) is surse.Demux or getattr(dev, 'citire_directa', False) else -1

    def __getattr__(self, nume):                  # buffer, filtru_sectiuni, filtru_pes, fd
        return getattr(self.__dict__['dev'], nume)

    def citeste(self, timeout, marime=65536):
        if self._fd >= 0:
            try:
                b = _citeste_fd(self._fd, marime)
            except BlockingIOError:
                b = None
        else:
            b = self.dev.citeste(0, marime)
        if b is not None:
            self.goale = 0
            return b
        if self.goale >= 2:
            b = self.dev.citeste(timeout, marime)
            if b is not None:
                self.goale = 0
            return b
        self.goale += 1
        time.sleep(self.pauza)
        return None

    def inchide(self):
        self._fd = -1
        self.dev.inchide()


def _fabrica_grupata(Clasa, pauza):
    def fabrica(adapter=0, demux=0):
        return CitireGrupata(Clasa(adapter, demux), pauza)
    return fabrica


def _flux_grupat(blocuri, pauza, prag=PRAG_FLUX):
    """For streams without boundaries (8001 socket, fifo): after a small read the thread sleeps `pauza`, so the next recv takes everything
    accumulated at once (instead of dozens of small pieces per second). Above threshold it does not sleep: the thread keeps up even
    at high bitrates."""
    dormi = time.sleep
    for b in blocuri:
        yield b
        if len(b) < prag:
            dormi(pauza)


def _generator(sursa):
    """surse._Sursa keeps the generator in _gen; iterating it directly saves a Python call on every read."""
    g = getattr(sursa, '_gen', None)
    return g if g is not None and (hasattr(g, '__next__') or hasattr(g, 'next')) else sursa     # next: Python 2.7


# TS rhythm (0.7.4, forum 801 #1562: DAB+ from satellite on Vu+ Uno4K SE, volume fluctuating). Source arrives in
# bursts (grouped read, 120 ms superframe: measured on test receiver SF8008 ~190 ms range); each PES leaves therefore when the monotonic
# clock reaches it. Note: enigma2 DOES NOT give the decoder the PCR PID for relay streams (servicedvb.cpp, setSyncPCR(-1)
# when m_is_pvr), so the decoder does not sync by PCR; rhythm only matters through how smoothly data arrives
# and how much remains in the player reserve (eHdsFluxHttp, 400 ms clock). Measured on test receiver SF8008 (same source):
# arrival-PTS range 424 ms in 0.7.3, 192 ms only with fixed wakeup, 20 ms with rhythm; on test receiver (HiSilicon) no
# emptying on any (work-session/parallel-1111b/STADIU-F-DAB-SATELIT.md: there also the test that decides if
# startup reserve reaches the decoder or is lost before the audio filter).
RITM_REZERVA_S = 0.4               # how long a PES stays in the relay after arrival (absorbs bursts); how much player reserve
RITM_FEREASTRA_S = 10.0            # minimum reserve is tracked over windows of this size
RITM_PRAG_S = 0.1                  # minimum reserve in window above this: anchor descends slowly
RITM_COBORARE = 5e-5               # with at most 50 ppm (0.5 ms at 10 s): decoder sees no clock jump
RITM_REANCORARE_S = 1.0            # above this (source pause, then everything at once): anchor descends to `reserve` at once
RITM_SALT_90K = 10 * 90000         # PTS moved by more than 10 s: different stream, re-anchor DAB+
# software decoding (sunet_software): over this many AUs, if faad2 corrupts more than half, the station switches to
# hardware decoder (wrong AudioSpecificConfig or stream faad2 doesn't know)
RENUNTA_DUPA_AU = 50
# 0.8.0, PAD (pad.py): text and image of each requested station arrive in pad.ROOT/<feed>-<SID>/, from where
# radio screen and web page read them. "DAB station images" setting to No puts the file below (Components/HdsRadioSetari);
# then images are no longer collected, and text remains. Relay checks it every this many frames (~6 s).
FARA_IMAGINI = '/tmp/hds-dab-fara-imagini'
PAD_VERIFICA_CADRE = 250


class RitmPcr(object):
    """The moment (monotonic clock) at which each PES of a TS leaves, after its PTS (PCR = PTS - 0.5 s, so same
    rhythm): moment = anchor + PTS / 90 kHz. Pure logic, no threads; clock can be set (testing).

    - The first PES leaves immediately: starts the player's buffer clock (hdsfluxhttp.cpp, default 400 ms). The anchor is set
      with `rezerva` after its arrival, so the following PES leave at buffer + their time distance; when the player's buffer
      is at least as much as the relay's, the decoder sees the PCRs at equal distances from the very first one.
    - A PES arriving after its moment (source delayed, superframe lost, source clock slower): anchor rises to
      be on time and PES leaves instantly. Nothing is discarded.
    - So that the delay does not increase (source clock faster, buffer remaining large after a source pause): at
      each window, if the smallest buffer seen is over RITM_PRAG_S, the anchor drops by at most RITM_COBORARE per
      second; if it is over RITM_REANCORARE_S, it drops at once to `rezerva`.
    - On the same key moments do not decrease (TS packet order)."""

    __slots__ = ('rezerva', 'ceas', 'ancora', '_pts', '_desf', '_ultim', '_capat', '_min',
                 'pes', 'urcari', 'coborari', 'reancorari', 'rezerva_min')

    def __init__(self, rezerva=RITM_REZERVA_S, ceas=None):
        self.rezerva = float(rezerva)
        self.ceas = ceas or _monoton
        self.ancora = None
        self._pts = None                 # last PTS (33 bits)
        self._desf = 0                   # Unwrapped PTS (no return to 0 after 2^33), relative to the first
        self._ultim = None               # last timestamp
        self._capat = 0.0                # end of window
        self._min = None                 # smallest reserve in window
        self.pes = self.urcari = self.coborari = self.reancorari = 0
        self.rezerva_min = None          # smallest reserve in last finished window (for /stare)

    def moment(self, pts):
        acum = self.ceas()
        self.pes += 1
        if self._pts is not None:
            d = (pts - self._pts) & dab_edi.TsAudio.MASCA_33
            if d >= 1 << 32:
                d -= 1 << 33
            if -RITM_SALT_90K < d < RITM_SALT_90K:
                self._desf += d
            else:
                self.ancora = None
        self._pts = pts
        if self.ancora is None:
            self._desf = 0
            self.ancora = acum + self.rezerva
            self._capat = acum + RITM_FEREASTRA_S
            self._min = None
            t = acum if self._ultim is None else max(acum, self._ultim)
            self._ultim = t
            return t
        m = self._desf / 90000.0
        sosire = acum - m                # anchor at which this PES would leave exactly when it arrived
        if sosire > self.ancora:
            self.ancora = sosire
            self.urcari += 1
        rez = self.ancora - sosire       # cat sta PES-ul in releu
        if self._min is None or rez < self._min:
            self._min = rez
        if acum >= self._capat:
            r = self._min
            self.rezerva_min = r
            if r > RITM_REANCORARE_S:
                self.ancora -= r - self.rezerva
                self.reancorari += 1
            elif r > RITM_PRAG_S:
                self.ancora -= min(r - RITM_PRAG_S, RITM_COBORARE * (acum - self._capat + RITM_FEREASTRA_S))
                self.coborari += 1
            self._capat = acum + RITM_FEREASTRA_S
            self._min = None
        t = self.ancora + m
        if t < self._ultim:
            t = self._ultim
        self._ultim = t
        return t

    def stare(self):
        return {'rezerva_ms': int(self.rezerva * 1000), 'pes': self.pes, 'urcari': self.urcari,
                'coborari': self.coborari, 'reancorari': self.reancorari,
                'rezerva_min_ms': None if self.rezerva_min is None else round(self.rezerva_min * 1000, 1)}


def curata_id(feed_id):
    """Same as buchete._curata_id: this is how the URL is built in the plugin."""
    return ''.join(ch for ch in str(feed_id or '') if ch.isalnum() or ch in '_-.')[:64]


def sid_din_cale(text):
    t = text.split('.', 1)[0].strip()
    if not t:
        raise ValueError('SID gol')
    if t[:2].lower() == '0x':
        v = int(t, 16)
    elif t.isdigit():
        v = int(t)
    else:
        v = int(t, 16)
    if not 0 < v <= 0xFFFF:
        raise ValueError('SID in afara intervalului')
    return v


class ReleuDab(object):
    def __init__(self, feed, arg, jurnal):
        self.feed = feed
        self.arg = arg
        self.jurnal = jurnal
        self.feed_id = curata_id(feed.get('id'))
        self.fel = str(feed.get('fel') or 'edi')
        self.pid = int(feed.get('pid') or 0)
        self.server = None
        self.ans = dab_edi.Ansamblu()
        self.lungimi = {}
        self.abonamente = ()             # ((sid, key), ...) read by data thread
        self.chei_active = set()
        self.viata = {}
        self._fir = None
        self._oprire = None
        self._eti = None
        self._lipsa = None
        self.stare_sursa = surse.stare_noua()
        self.dec_edi = None
        self.stare_eti = {}
        self.decodoare = {}
        self.cadre = 0
        self.porniri = 0
        self.opriri = 0
        self.ultima_oprire_sursa = None                  # defect 8: when and why 8001 session closed
        self.erori = 0
        self.ultima_eroare = ''
        self._debit = (_monoton(), 0, 0.0)
        self.cap_client = int(arg.cap_client * 1024)
        self.ritm_s = max(0.0, float(getattr(arg, 'ritm', RITM_REZERVA_S) or 0))     # 0 = TS leaves instantly
        self.ritmuri = {}                                # key dabts:<sid> -> RitmPcr (for /stare)
        # DAB+ audio decoding (0.7.4): user setting, then mode decided once per process (_mod_sunet)
        self.sunet_setare = str(getattr(arg, 'sunet', None) or feed.get('sunet') or 'automat')
        self.sunet_mod = None                            # 'hardware' / 'software', after the first station requested as .ts
        self.sunet_motiv = ''
        self.transcodoare = {}                           # key dabts:<sid> -> sunet_software.Transcoder
        self._sunet_nou = False                          # setting changed via /audio/<setting>
        self.paduri = {}                                 # sid -> pad.DecodorPad (text and images of requested station)
        self.pad_radacina = None                         # pad.ROOT, changed only in tests
        self.Dispozitiv = DemuxFisier if arg.sursa_falsa else None
        if arg.sursa_falsa:
            DemuxFisier.cale = arg.sursa_falsa
            DemuxFisier.kbit = arg.debit_fals

    # ------------------------------------------------------------ HTTP (client thread)
    def handler(self, server, client, cale):
        parti = [p for p in cale.split('/') if p]
        if parti == ['stare']:
            return H.json_raspuns(self.stare())
        if len(parti) == 2 and parti[0] == 'sunet':
            if parti[1] not in ('automat', 'placa', 'software'):
                return H.Raspuns(404, 'setare necunoscuta')
            if parti[1] != self.sunet_setare:
                self.sunet_setare = parti[1]
                self._sunet_nou = True                   # data thread decides again at next frame
            return H.json_raspuns(self.stare()['sunet'])
        if len(parti) != 3 or parti[0] != 'dab':
            return H.Raspuns(404, 'cale necunoscuta')
        if parti[1] != self.feed_id:
            return H.Raspuns(404, 'feed necunoscut')
        lipsa = self._verifica_fel()
        if lipsa:
            return H.Raspuns(501, lipsa)
        if parti[2] == 'lista':
            if self.ans.complet():
                return H.json_raspuns(self.lista())

            def lista_gata(expirat):
                if self.ans.complet() or expirat:
                    return H.json_raspuns(self.lista())
                return None
            return H.Asteapta(lista_gata, ASTEPTARE_LISTA_S, (CHEIE_SURSA,))
        try:
            sid = sid_din_cale(parti[2])
        except ValueError:
            return H.Raspuns(404, 'SID gresit')
        ts = parti[2].lower().endswith('.ts')
        cheie = ('dabts:%d' if ts else 'dab:%d') % sid

        def flux_gata(expirat):
            p = self.ans.posturi.get(sid)
            if p is not None and p['subch'] is not None:
                tip = 'video/MP2T' if ts else 'audio/aac' if p['ascty'] == 63 else 'audio/mpeg'
                return H.Flux(cheie, tip, self.cap_client)
            if expirat:
                return H.Raspuns(404, 'postul nu e in ansamblu')
            return None
        return flux_gata(False) or H.Asteapta(flux_gata, ASTEPTARE_LISTA_S, (CHEIE_SURSA,))

    def lista(self):
        posturi = []
        for sid, p in sorted(list(self.ans.posturi.items()), key=lambda x: (x[1]['nume'].lower(), x[0])):
            if not p['nume'] or p['subch'] is None:
                continue
            posturi.append({'sid': sid, 'sid_hex': '%04X' % sid, 'nume': p['nume'],
                            'fel': 'DAB+' if p['ascty'] == 63 else 'DAB', 'subcanal': p['subch'],
                            'kbit': int(round(self.lungimi.get(p['subch'], 0) * 8 / 24))})     # round gives float on 2.7
        return {'feed': self.feed_id, 'ansamblu': self.ans.nume, 'eid': '%04X' % self.ans.eid if self.ans.eid is not None else None,
                'complet': bool(self.ans.complet()), 'posturi': posturi}

    def stare(self):
        s = self.server
        st = dict(self.stare_sursa)
        st.pop('marimi', None)
        edi = None
        if self.dec_edi is not None:
            d = self.dec_edi
            edi = {'af_bune': d.af_bune, 'af_rele': d.af_rele, 'pf_rele': d.pft.rele, 'af_pierdute': d.pft.pierdute}
        return {'releu': 'dab', 'feed': self.feed_id, 'fel': self.fel, 'pid': self.pid,
                'sursa_activa': self._fir is not None, 'porniri': self.porniri, 'opriri': self.opriri,
                'ultima_oprire_sursa': self.ultima_oprire_sursa,
                'cadre': self.cadre, 'debit_kbit': round(self._debit[2], 1), 'octeti': st.get('octeti', 0),
                'sursa': st, 'edi': edi,
                'eti': dict(self.stare_eti) if self.stare_eti else None,
                'au': dict((('%04X' % sid), [d.au_bune, d.au_rele]) for sid, d in list(self.decodoare.items())),
                'ritm': dict((k, r.stare()) for k, r in list(self.ritmuri.items())) or None,
                'pad': dict((('%04X' % sid), p.stare()) for sid, p in list(self.paduri.items())) or None,
                'sunet': {'setare': self.sunet_setare, 'mod': self.sunet_mod, 'motiv': self.sunet_motiv,
                          'transcodoare': dict((k, t.stare()) for k, t in list(self.transcodoare.items())) or None},
                'ansamblu': self.ans.nume, 'complet': bool(self.ans.complet()), 'posturi': len(self.ans.posturi),
                'clienti': len(s.clienti) if s else 0,
                'abonati': dict((k, len(v)) for k, v in s.abonati.items()) if s else {},
                'http': dict(s.contoare) if s else {}, 'http_cai': dict(getattr(s, 'cereri_pe_cale', {})) if s else {}, 'erori': self.erori, 'ultima_eroare': self.ultima_eroare,
                'cpu_s': round(_ceas_procesor(), 3), 'rss_kb': H.rss_kb(), 'fire': threading.active_count(),
                'lipsa': self._lipsa}

    def _verifica_fel(self):
        if self.fel not in FELURI:
            return 'fel necunoscut: %s' % self.fel
        if self.fel != 'edi' and self._eti is None and self._lipsa is None:
            try:
                import eti                               # lazy: only for ETI in TS
                self._eti = eti
            except Exception as e:
                self._lipsa = 'eti.py lipseste sau nu se incarca: %s' % e
        return self._lipsa if self.fel != 'edi' else None

    def _mod_sunet(self):
        """Who decodes DAB+ AAC of .ts streams: 'hardware' or 'software' (once per process). Software only if
        libraries load and startup test passes; otherwise hardware, with reason in /stare and log."""
        if self.sunet_mod is None:
            try:
                import sunet_software as ss
                mod, motiv = ss.alege(self.sunet_setare)
                if mod == ss.MOD_SOFTWARE:
                    ok, de_ce = ss.disponibil()
                    if not ok:
                        mod, motiv = ss.MOD_PLACA, '%s; software nu se poate: %s' % (motiv, de_ce)
                        self.jurnal('sunet: raman pe placa, %s' % de_ce)
            except Exception as e:                       # missing or broken module: never without audio
                mod, motiv = 'placa', 'sunet_software: %s: %s' % (type(e).__name__, e)
                self.jurnal(motiv)
            self.sunet_mod, self.sunet_motiv = mod, motiv
        return self.sunet_mod

    def _transcodor(self, d):
        import sunet_software as ss
        i = d.info
        asc = ss.asc_dab(i['rata_baza'], i['canale_baza'])
        t = ss.Transcodor(lambda: ss.DecodorAac(asc))
        t.info_sursa = i                                 # DABPlus makes another dict when station reconfigures
        return t

    def la_tic(self, acum):
        necesare = self.server.chei_necesare()
        ab = tuple(sorted((int(k.split(':', 1)[1]), k) for k in necesare
                          if k.startswith(('dab:', 'dabts:')) and self.server.are_abonati(k)))
        if ab != self.abonamente:
            self.abonamente = ab
        H.ciclu_viata(self.server, self.chei_active, self._porneste_cheie, self._opreste_cheie,
                      self.arg.inactiv, self.arg.iesi_fara_clienti, self.viata)
        t0, o0, _ = self._debit
        if acum - t0 >= 2.0:
            o = self.stare_sursa.get('octeti', 0)
            self._debit = (acum, o, max(0.0, (o - o0) * 8 / 1000 / (acum - t0)))

    def _porneste_cheie(self, k):
        if self._fir is None:
            self._porneste_sursa()

    def _opreste_cheie(self, k):
        if not (self.chei_active - {k}) and self._fir is not None:
            # defect 8: trace in /stare and log, so that a 8001 session reopening can be explained
            s = self.server
            self.ultima_oprire_sursa = {'ora': time.strftime('%H:%M:%S'), 'cheie': k, 'inactiv_s': self.arg.inactiv,
                                        'abonati': sum(len(v) for v in s.abonati.values()) if s else 0,
                                        'porniri': self.porniri}
            self.jurnal('sursa oprita: %s fara clienti de %s s (abonati audio %d, porniri %d)'
                        % (k, self.arg.inactiv, self.ultima_oprire_sursa['abonati'], self.porniri))
        if not (self.chei_active - {k}):
            self._opreste_sursa()

    # ------------------------------------------------------------ source (data thread)
    def _porneste_sursa(self):
        vechi = getattr(self, '_fir_vechi', None)
        if vechi is not None and vechi.is_alive():
            vechi.join(1.0)
        self._oprire = threading.Event()
        self.porniri += 1
        self._fir = threading.Thread(target=self._fir_date, args=(self._oprire,), name='date-dab')
        self._fir.daemon = True                          # on 2.7 Thread does not receive daemon in constructor
        self._fir.start()

    def _opreste_sursa(self):
        if self._fir is None:
            return
        self._oprire.set()
        self._fir_vechi = self._fir
        self._fir = None
        self.opriri += 1

    def _deschide(self, oprire):
        st = surse.stare_noua()
        self.stare_sursa = st
        f = self.feed
        ad, dm = int(f.get('adapter') or 0), int(f.get('demux') or 0)
        grupare = float(getattr(self.arg, 'grupare', GRUPARE_S) or 0)
        Dispozitiv = self.Dispozitiv
        if grupare > 0:
            Dispozitiv = _fabrica_grupata(Dispozitiv or surse.Demux, grupare)
        if self.fel == 'edi':
            sct = surse.sectiuni(self.pid, ad, dm, cale=f.get('drum_sectiuni') or 'filtru', oprire=oprire, stare=st,
                                 Dispozitiv=Dispozitiv)
            # generator behind source directly (next() in C, without __next__ method in Python on every section);
            # source remains for close()
            udp = surse.udp_din_mpe(_generator(sct), f.get('ip') or '', int(f.get('port') or 0), stare=st)
            self.dec_edi = dab_edi.DecodorEdi()
            return dab_edi.cadre_eti(udp, self.dec_edi), sct
        eti = self._eti
        drum = self.drum_ts()
        ref = surse.ref_purtator(f) if drum == 'http8001' else f.get('ref')
        st['ref'] = ref
        flux = drum in ('http8001', 'fifo')              # no boundaries: grouped at consumer, not at device
        ts = surse.pachete_ts(self.pid, drum, ad, dm, ref=ref, fifo=f.get('fifo'),
                              oprire=oprire, stare=st, Dispozitiv=self.Dispozitiv if flux else Dispozitiv,
                              impacheteaza=False,
                              gazda_8001=str(f.get('gazda_8001') or '127.0.0.1'), port_8001=int(f.get('port_8001') or 8001),
                              termen_8001=float(f.get('termen_8001') or 90.0))
        blocuri = _generator(ts)
        if flux and grupare > 0:
            blocuri = _flux_grupat(blocuri, grupare)
        self.stare_eti = {}
        if self.fel == 'tsniv2ni':
            return eti.cadre_din_tsniv2ni(blocuri, stare=self.stare_eti, pid=self.pid), ts
        return eti.cadre_din_ts2na(blocuri, 12 if self.fel == 'ts2na12' else 0, stare=self.stare_eti, pid=self.pid), ts

    def drum_ts(self):
        """ETI in TS (ts2na, tsniv2ni): drum_ts from feed if given; otherwise port 8001 on the carrier service when
        the feed has a reference (whole TS, without losses, as at T2-MI), and as backup TAP."""
        if self.feed.get('drum_ts'):
            return str(self.feed['drum_ts'])
        if self.Dispozitiv is None and surse.ref_purtator(self.feed):
            return 'http8001'
        return 'tap'

    def _fir_date(self, oprire):
        while not oprire.is_set():
            sursa = None
            try:
                cadre, sursa = self._deschide(oprire)
                self._bucla(cadre, oprire)
                if not oprire.is_set():
                    raise EOFError('sursa s-a terminat')
            except Exception as e:
                if oprire.is_set():
                    break
                self.erori += 1
                self.ultima_eroare = '%s: %s' % (type(e).__name__, e)
                self.jurnal('sursa: %s' % self.ultima_eroare)
                oprire.wait(1.0)
            finally:
                if sursa is not None:
                    try:
                        sursa.close()
                    except Exception:
                        pass
                if oprire.is_set():
                    for sid in list(self.paduri):        # source stopped: text and image leave with it
                        self._pad_uita(sid)

    # ------------------------------------------------------------ PAD (channel text and images)
    def _pad_post(self, sid):
        """PAD decoder of station `sid` (made at first request), or None without pad.py."""
        p = self.paduri.get(sid)
        if p is None and _pad is not None:
            p = self.paduri[sid] = _pad.DecodorPad(_pad.dosar_post(self.feed_id, sid, self.pad_radacina),
                                                   imagini=not os.path.exists(FARA_IMAGINI))
        return p

    def _pad_uita(self, sid):
        p = self.paduri.pop(sid, None)
        if p is not None:
            _pad.sterge_dosar(p.dosar)

    def _pad_curata(self):
        """At source startup: texts and images left from a previous relay of the same feed (stopped or crashed) must not
        appear over another station. Folders of another feed (second tuner) remain."""
        self.paduri = {}
        if _pad is None:
            return
        rad = self.pad_radacina or _pad.RADACINA
        prefix = _pad.curata_id(self.feed_id) + '-'
        try:
            nume = os.listdir(rad)
        except OSError:
            return
        for n in nume:
            if n.startswith(prefix):
                _pad.sterge_dosar(os.path.join(rad, n))

    def _bucla(self, cadre, oprire):
        self._pad_curata()
        paduri = self.paduri
        ans = self.ans
        server = self.server
        publica = server.publica
        self.decodoare = decodoare = {}
        muxere = {}                                      # key dabts:<sid> -> TsAudio
        self.ritmuri = ritmuri = {}                      # key dabts:<sid> -> RitmPcr, for the lifetime of its TsAudio
        for t in list(self.transcodoare.values()):
            t.inchide()
        self.transcodoare = transcodoare = {}            # key dabts:<sid> -> Transcoder (DAB+ decoded here)
        sw = None                                        # DAB+ decoded here? decided at first station requested as .ts rhythm
        # requires a server that knows how to give at a certain moment (releu_http.Server.amana); otherwise TS leaves instantly
        ritm_s = self.ritm_s if getattr(server, 'amana', False) else 0
        pe_post = ()                                     # ((sid, [keys]), ...) from subscriptions
        ab_vechi = None
        schimbari = -1
        n = 0
        for fic, mst in cadre:
            if oprire.is_set():
                return
            if self._sunet_nou:
                # setting changed from screen: mode decided again; .ts streams switch to new audio type
                # at next frame (new TsAudio, PMT in next version)
                self._sunet_nou = False
                self.sunet_mod = None
                sw = (self._mod_sunet() == 'software') if any(c.startswith('dabts:') for _, c in ab_vechi or ()) else None
                for x in decodoare.values():
                    x.cu_brute = bool(sw)
                if not sw:
                    for k in list(transcodoare):
                        transcodoare.pop(k).inchide()
            if fic:
                ans.fic(fic)
                if ans.schimbari != schimbari:
                    schimbari = ans.schimbari
                    server.trezeste()                    # /lista and streams that wait find out immediately
            n += 1
            self.cadre += 1
            if n % 42 == 1:
                self.lungimi = dict((k, len(v)) for k, v in mst.items())
            if paduri and n % PAD_VERIFICA_CADRE == 0:
                imagini = not os.path.exists(FARA_IMAGINI)
                for x in paduri.values():
                    x.imagini = imagini
            ab = self.abonamente
            if not ab:
                if decodoare:
                    decodoare.clear()
                if paduri:
                    for sid in list(paduri):
                        self._pad_uita(sid)              # no one listening anymore: text and image do not remain old
                continue
            if ab is not ab_vechi:
                ab_vechi = ab
                vii = set(sid for sid, _ in ab)
                for sid in [s for s in decodoare if s not in vii]:
                    del decodoare[sid]
                for sid in [s for s in paduri if s not in vii]:
                    self._pad_uita(sid)                  # other station: text and image of the old one leave
                for k in [k for k in muxere if k not in set(c for _, c in ab)]:
                    del muxere[k]
                    ritmuri.pop(k, None)
                    t = transcodoare.pop(k, None)
                    if t is not None:
                        t.inchide()
                grupe = {}
                for sid, cheie in ab:
                    grupe.setdefault(sid, []).append(cheie)
                pe_post = tuple(sorted(grupe.items()))
                if sw is None and any(c.startswith('dabts:') for _, c in ab):
                    sw = self._mod_sunet() == 'software'
                    for d in decodoare.values():          # a station opened before as LOAS: from now on also raw AUs
                        d.cu_brute = sw
            # a station requested both as LOAS and as TS passes only once through DAB+ decoder (superframe is searched
            # frame by frame, so same frame given twice would corrupt it)
            for sid, chei in pe_post:
                p = ans.posturi.get(sid)
                if p is None or p['subch'] is None:
                    continue
                v = mst.get(p['subch'])
                if not v:
                    continue
                aac = p['ascty'] == 63
                if aac:
                    d = decodoare.get(sid)
                    if d is None:
                        d = decodoare[sid] = dab_edi.DABPlus()
                        d.cu_brute = bool(sw)                    # raw AUs for faad2 (only in software mode)
                        d.pad = self._pad_post(sid)              # PAD from DSE of each good AU
                    iesire = d.adauga(v)
                    if not iesire:
                        continue
                    brut = iesire[0] if len(iesire) == 1 else b''.join(iesire)
                else:
                    brut = v
                    pd = paduri.get(sid) or self._pad_post(sid)
                    if pd is not None:
                        try:
                            pd.din_mp2(v)                        # PAD from tail of MP2 frame
                        except Exception:                        # PAD corrupted: audio continues
                            pass
                for cheie in chei:
                    if not cheie.startswith('dabts:'):
                        publica(cheie, brut)
                        continue
                    soft = aac and d.cu_brute                    # DAB+ decoded here, hardware receives MP2
                    m = muxere.get(cheie)
                    if m is None or m.tip != (0x11 if aac and not soft else 0x03):
                        # New TS: PTS restarts from PTS_START, so its rhythm too. On same key (different audio
                        # type): PMT with next version and continuity counters carried forward
                        vechi = m
                        m = muxere[cheie] = dab_edi.TsAudio(sid, aac and not soft,
                                                            versiune=vechi.versiune + 1 if vechi is not None else 0)
                        if vechi is not None:
                            m.cc = dict(vechi.cc)
                        if ritm_s > 0 and not (vechi is not None and aac and cheie in ritmuri):
                            ritmuri[cheie] = RitmPcr(ritm_s)
                        # DAB+ switched between hardware and software: PTS continues (from AUs), so rhythm remains; a
                        # new one would give first PES instantly, before old ones still scheduled (mixed packets)
                    r = ritmuri.get(cheie)
                    if soft:
                        # faad2 -> MP2: one PES per MP2 frame, each at its moment (PTS comes from that of AUs)
                        try:
                            t = transcodoare.get(cheie)
                            if t is None or t.info_sursa is not d.info:  # new or reconfigured station: different ASC
                                if t is not None:
                                    t.inchide()
                                t = transcodoare[cheie] = self._transcodor(d)
                            pas = 10800 // d.info['au_pe_superframe']
                            for (_, pts), au in zip(dab_edi.cadre_cu_pts(d, iesire), d.brute):
                                for cadru, p_mp2 in t.adauga(au, pts, pas):
                                    if r is None:
                                        publica(cheie, m.pachete(((cadru, p_mp2),)))
                                    else:
                                        publica(cheie, m.pachete(((cadru, p_mp2),)), r.moment(p_mp2))
                            if t.au >= RENUNTA_DUPA_AU and t.au_rele * 2 > t.au:
                                raise ValueError('faad2: %d AU rele din %d (%s)' % (t.au_rele, t.au, t.ultima_eroare))
                        except Exception as e:
                            # fallback: software decoding doesn't work on this station -> hardware (never without audio); TS
                            # switches to LOAS from next frame, with new PMT
                            motiv = '%s: %s' % (type(e).__name__, e)
                            self.jurnal('sunet: trec pe placa, %s' % motiv)
                            self.sunet_mod, self.sunet_motiv = 'placa', 'software oprit: %s' % motiv
                            sw = False
                            for k in list(transcodoare):
                                transcodoare.pop(k).inchide()
                            for x in decodoare.values():
                                x.cu_brute = False
                    elif r is None:
                        publica(cheie, m.pachete(dab_edi.cadre_cu_pts(d, iesire)) if aac else m.cif(v))
                    elif aac:
                        for cadru, pts in dab_edi.cadre_cu_pts(d, iesire):       # one PES per AU, each at its moment
                            publica(cheie, m.pachete(((cadru, pts),)), r.moment(pts))
                    else:
                        b = m.cif(v)
                        publica(cheie, b, r.moment(m.pts))


def citeste_feed(cale):
    with open(cale, 'rb') as f:
        date = json.loads(f.read(1024 * 1024).decode('utf-8'))
    if isinstance(date, dict) and isinstance(date.get('feeduri'), list):
        dab = [x for x in date['feeduri'] if x.get('tip', 'dab') == 'dab']
        if not dab:
            raise ValueError('niciun feed DAB in fisier')
        baza = dict((k, v) for k, v in date.items() if k != 'feeduri')
        baza.update(dab[0])
        date = baza
    if not isinstance(date, dict) or not date.get('id'):
        raise ValueError('feed fara id')
    return date


def main(argv=None):
    H.muta_erorile()
    arg = H.citeste_argumente(sys.argv[1:] if argv is None else argv, {
        '--port': (int, None), '--gazda': (str, '127.0.0.1'), '--inactiv': (float, 10.0),
        '--sursa-falsa': (str, None), '--debit-fals': (float, 1178.0), '--cap-client': (float, CAP_CLIENT / 1024),
        '--grupare': (float, GRUPARE_S), '--ritm': (float, RITM_REZERVA_S), '--sunet': (str, None)},
        ('--iesi-fara-clienti',), ('feed',), 'Releul DAB+ din satelit (hdsatelit.com)')
    jurnal = Jurnal()
    try:
        if hasattr(os, 'nice') and os.nice(0) < 10:
            os.nice(10 - os.nice(0))
    except OSError:
        pass
    feed = citeste_feed(arg.feed)
    port = arg.port if arg.port is not None else int(feed.get('http_port') or PORT_IMPLICIT)
    releu = ReleuDab(feed, arg, jurnal)
    server = H.Server(releu.handler, releu.la_tic, port=port, gazda=arg.gazda, coada_max=2 * 1024 * 1024, jurnal=jurnal)
    releu.server = server
    try:
        sys.stdout.write('ASCULT %d\n' % server.port)
        sys.stdout.flush()
    except Exception:
        pass
    try:
        return server.ruleaza()
    finally:
        releu._opreste_sursa()


if __name__ == '__main__':
    sys.exit(main())
