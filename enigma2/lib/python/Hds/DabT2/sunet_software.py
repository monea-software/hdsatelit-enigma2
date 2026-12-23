# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Software audio decoding, for boards whose decoder does not know a sound type from our streams. Made
by hdsatelit.com.

First user: DAB+ satellite relay (dab/motor/releu_dab.py). DAB+ AAC has 960-sample frames (HE-AAC v1/v2,
SBR and PS signaled implicitly). The HiSilicon decoder (based on FDK) knows them; Broadcom decoders (Vu+) are
made for DVB (1024 frames) and, on Vu+ Uno 4K SE, the station sounds choppy (forum 801 #1562). Here: AU AAC
  (no LOAS) -> faad2 (libfaad.so.2, GPL-2.0-only, knows 960 frames with SBR and PS) -> PCM 16-bit interleaved PCM
  -> MPEG-1 Layer II (libtwolame.so.0, LGPL-2.1) -> MP2 frames: what any board plays, like ordinary DVB radio.
Libraries are loaded via ctypes, only when needed (functions with simple arguments, no structures that change
between versions). Without them, or if the startup test fails, the relay stays on the board decoder and says why
in /stare. Nothing is done sample-by-sample in Python.

Who decodes (choice): "automatic" setting (default) = board decoder on HiSilicon (folder /proc/hisi/msp or
/proc/msp exists; nothing is read from it, on SF8008 reading can stop the kernel), software on all others (Broadcom,
i.e., Vu+, and any new, unknown board); "board" and "software" are forced.

Reusable: Transcoder receives (AU, PTS, duration in 90 kHz) and outputs (MP2 frame, PTS in 90 kHz) with continuous time: a
missing or broken AU becomes silence of the same duration, a large jump in PTS re-anchors. Another audio stream the board doesn't
know only needs another decoder with the same interface as DecodorAac (decode(au) -> (pcm, rate, channels) or None). Tested
on Python 3 (3.12 on PC, 3.14 of the image); written without anything Python-3-only, but untested on 2.7."""
from __future__ import division

import ctypes
import os
import time

SETARI = ('automat', 'placa', 'software')
SETARE_IMPLICITA = 'automat'
MOD_PLACA = 'placa'
MOD_SOFTWARE = 'software'

# library names (soname); HDS_SUNET_LIB = a folder searched first (tests on PC and on receiver, from /tmp)
LIB_FAAD = 'libfaad.so.2'
LIB_TWOLAME = 'libtwolame.so.0'
ENV_DOSAR = 'HDS_SUNET_LIB'

# HiSilicon: board's AAC decoder knows 960 frames (test D on test receiver; work-session/pilot-26-09/dab-2/dab-2-progres.md)
DOSARE_HISILICON = ('proc/hisi/msp', 'proc/msp')

FAAD_FMT_16BIT = 1
TWOLAME_JOINT_STEREO = 1
TWOLAME_MONO = 3
# MP2 bitrate (kbit/s): the stream does not leave the receiver (127.0.0.1), so as high as what ordinary DVB stations use
# (320 kbit/s, like ARD radios on Astra; 384 is allowed by standard, but rare). Measured on SUNSHINE LIVE (HE-AAC 48
# kHz), compared to reference decoding, median on 5s windows: 192 kbit/s 15.0 dB, 256 27.0 dB, 320 31.7 dB, 384 34.8 dB
# (tests/asculta_sunet_software.py). Mono: at most 192 by standard.
KBIT_STEREO = 320
KBIT_MONO = 160
# twolame psychoacoustic model (-1..4, default of 3): 0 is the cheapest with model; at the above bitrate the
# difference from 3 is not visible in measurement (26.1 dB with 3, 27.0 with 0, at 256 kbit/s), and 3 costs twice as much
PSY_IMPLICIT = 0
ESANTIOANE_MP2 = 1152            # MPEG-1/2 Layer II: one frame = 1152 samples per channel
MASCA_33 = (1 << 33) - 1
SALT_MAX_90K = 2 * 90000         # gap in source over this much (or PTS backwards): time re-anchors, no silence
BUFFER_MP2 = 32768               # space for frames output from a twolame call
BUCATA_PCM = 8192                # samples per channel in a call: at most 8 frames (<= 8 x 1728 bytes) in BUFFER_MP2

try:
    _ceas_fir = time.thread_time          # Python 3.7+: only the thread that decodes
except AttributeError:
    _ceas_fir = getattr(time, 'process_time', None) or time.clock     # noqa: Python 2.7


class Lipsa(Exception):
    """Software decoding cannot be done here (library missing, function missing, startup test failed)."""


# ---------------------------------------------------------------- who decodes
def placa_hisilicon(radacina='/'):
    """True on HiSilicon (driver folder exists). Only os.path.isdir, no reading."""
    for d in DOSARE_HISILICON:
        try:
            if os.path.isdir(os.path.join(radacina, d)):
                return True
        except Exception:
            pass
    return False


def alege(setare, radacina='/'):
    """User setting -> (mode, reason); mode = 'board' or 'software'. Library availability is not checked here
    (see disponibil)."""
    setare = setare if setare in SETARI else SETARE_IMPLICITA
    if setare == MOD_PLACA:
        return MOD_PLACA, 'setarea: placa'
    if setare == MOD_SOFTWARE:
        return MOD_SOFTWARE, 'setarea: software'
    if placa_hisilicon(radacina):
        return MOD_PLACA, 'automat: HiSilicon stie DAB+'
    return MOD_SOFTWARE, 'automat: placa nu e HiSilicon'


# ---------------------------------------------------------------- bibliotecile
_LIB = {}


def _incarca(nume):
    if nume in _LIB:
        lib = _LIB[nume]
        if isinstance(lib, Lipsa):
            raise lib
        return lib
    dosar = os.environ.get(ENV_DOSAR)
    incercari = ([os.path.join(dosar, nume)] if dosar else []) + [nume]
    ultima = None
    for cale in incercari:
        try:
            lib = ctypes.CDLL(cale)
            _LIB[nume] = lib
            return lib
        except OSError as e:
            ultima = e
    eroare = Lipsa('lipseste %s (%s)' % (nume, ultima))
    _LIB[nume] = eroare
    raise eroare


class _ConfFaad(ctypes.Structure):
    _fields_ = [('defObjectType', ctypes.c_ubyte), ('defSampleRate', ctypes.c_ulong),
                ('outputFormat', ctypes.c_ubyte), ('downMatrix', ctypes.c_ubyte),
                ('useOldADTSFormat', ctypes.c_ubyte), ('dontUpSampleImplicitSBR', ctypes.c_ubyte)]


class _InfoFaad(ctypes.Structure):
    _fields_ = [('bytesconsumed', ctypes.c_ulong), ('samples', ctypes.c_ulong), ('channels', ctypes.c_ubyte),
                ('error', ctypes.c_ubyte), ('samplerate', ctypes.c_ulong), ('sbr', ctypes.c_ubyte),
                ('object_type', ctypes.c_ubyte), ('header_type', ctypes.c_ubyte),
                ('num_front_channels', ctypes.c_ubyte), ('num_side_channels', ctypes.c_ubyte),
                ('num_back_channels', ctypes.c_ubyte), ('num_lfe_channels', ctypes.c_ubyte),
                ('channel_position', ctypes.c_ubyte * 64), ('ps', ctypes.c_ubyte)]


def _faad():
    lib = _incarca(LIB_FAAD)
    if getattr(lib, '_hds_gata', False):
        return lib
    try:
        lib.NeAACDecOpen.restype = ctypes.c_void_p
        lib.NeAACDecOpen.argtypes = []
        lib.NeAACDecGetCurrentConfiguration.restype = ctypes.POINTER(_ConfFaad)
        lib.NeAACDecGetCurrentConfiguration.argtypes = [ctypes.c_void_p]
        lib.NeAACDecSetConfiguration.restype = ctypes.c_ubyte
        lib.NeAACDecSetConfiguration.argtypes = [ctypes.c_void_p, ctypes.POINTER(_ConfFaad)]
        lib.NeAACDecInit2.restype = ctypes.c_byte
        lib.NeAACDecInit2.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_ulong,
                                      ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ubyte)]
        lib.NeAACDecDecode.restype = ctypes.c_void_p
        lib.NeAACDecDecode.argtypes = [ctypes.c_void_p, ctypes.POINTER(_InfoFaad), ctypes.c_char_p, ctypes.c_ulong]
        lib.NeAACDecClose.restype = None
        lib.NeAACDecClose.argtypes = [ctypes.c_void_p]
        lib.NeAACDecGetErrorMessage.restype = ctypes.c_char_p
        lib.NeAACDecGetErrorMessage.argtypes = [ctypes.c_ubyte]
    except AttributeError as e:
        raise Lipsa('%s fara functia %s' % (LIB_FAAD, e))
    lib._hds_gata = True
    return lib


def _twolame():
    lib = _incarca(LIB_TWOLAME)
    if getattr(lib, '_hds_gata', False):
        return lib
    try:
        lib.twolame_init.restype = ctypes.c_void_p
        lib.twolame_init.argtypes = []
        for f in ('twolame_set_in_samplerate', 'twolame_set_out_samplerate', 'twolame_set_num_channels',
                  'twolame_set_mode', 'twolame_set_bitrate', 'twolame_set_psymodel'):
            getattr(lib, f).restype = ctypes.c_int
            getattr(lib, f).argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.twolame_init_params.restype = ctypes.c_int
        lib.twolame_init_params.argtypes = [ctypes.c_void_p]
        lib.twolame_encode_buffer_interleaved.restype = ctypes.c_int
        lib.twolame_encode_buffer_interleaved.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
                                                          ctypes.c_void_p, ctypes.c_int]
        lib.twolame_close.restype = None
        lib.twolame_close.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
    except AttributeError as e:
        raise Lipsa('%s fara functia %s' % (LIB_TWOLAME, e))
    lib._hds_gata = True
    return lib


def disponibil():
    """(True, '') when both libraries load and the MP2 encoder makes a good frame from silence; otherwise (False,
    reason). Result is remembered (test is done once per process)."""
    if 'proba' in _LIB:
        return _LIB['proba']
    try:
        _faad()
        c = CodorMp2(48000, 2)
        try:
            iesit = c.codeaza(b'\0' * (ESANTIOANE_MP2 * 4))
        finally:
            c.inchide()
        cadre, rest = cadre_mp2(iesit)
        if len(cadre) != 1 or rest or len(cadre[0]) != 144 * KBIT_STEREO * 1000 // 48000:
            raise Lipsa('proba twolame: %d cadre, %d octeti' % (len(cadre), len(iesit)))
        rez = (True, '')
    except Lipsa as e:
        rez = (False, str(e))
    except Exception as e:                      # anything else still on board: the relay is not allowed to crash from here
        rez = (False, '%s: %s' % (type(e).__name__, e))
    _LIB['proba'] = rez
    return rez


# ---------------------------------------------------------------- AAC DAB+ -> PCM
FREC_INDEX = {96000: 0, 88200: 1, 64000: 2, 48000: 3, 44100: 4, 32000: 5, 24000: 6, 22050: 7, 16000: 8,
              12000: 9, 11025: 10, 8000: 11}


def asc_dab(rata_baza, canale_baza):
    """AudioSpecificConfig for DAB+ AAC (ETSI TS 102 563): AAC LC (AOT 2), kernel rate and channels, 960 frames
    (frameLengthFlag=1). SBR and PS remain signaled implicitly: faad2 assumes SBR at kernel <= 24 kHz and outputs stereo
    when PS can come (that's what dablin does)."""
    i = FREC_INDEX[rata_baza]
    return bytes(bytearray([(2 << 3) | (i >> 1), ((i & 1) << 7) | ((canale_baza & 15) << 3) | 0b100]))


class DecodorAac(object):
    """faad2 on raw AAC AUs (no LOAS/ADTS), with AudioSpecificConfig provided. decode(au) -> (pcm, rate, channels):
    pcm = interleaved S16 bytes (can be 0 for first AUs); None when AU is broken (counted in errors)."""

    def __init__(self, asc):
        self.lib = lib = _faad()
        self.h = lib.NeAACDecOpen()
        if not self.h:
            raise Lipsa('NeAACDecOpen')
        conf = lib.NeAACDecGetCurrentConfiguration(self.h)
        conf.contents.outputFormat = FAAD_FMT_16BIT
        conf.contents.dontUpSampleImplicitSBR = 0
        conf.contents.downMatrix = 0
        if lib.NeAACDecSetConfiguration(self.h, conf) != 1:
            self.inchide()
            raise Lipsa('NeAACDecSetConfiguration')
        rata, canale = ctypes.c_ulong(0), ctypes.c_ubyte(0)
        r = lib.NeAACDecInit2(self.h, asc, len(asc), ctypes.byref(rata), ctypes.byref(canale))
        if r != 0:
            self.inchide()
            raise Lipsa('NeAACDecInit2: %d' % r)
        self.rata_init, self.canale_init = rata.value, canale.value
        self.info = _InfoFaad()
        self.erori = 0
        self.ultima_eroare = ''

    def decodeaza(self, au):
        if not isinstance(au, bytes):
            au = bytes(au)
        info = self.info
        p = self.lib.NeAACDecDecode(self.h, ctypes.byref(info), au, len(au))
        if info.error:
            self.erori += 1
            m = self.lib.NeAACDecGetErrorMessage(info.error)
            self.ultima_eroare = m.decode('ascii', 'replace') if isinstance(m, bytes) else str(m)
            return None
        n = info.samples
        pcm = ctypes.string_at(p, n * 2) if p and n else b''
        return pcm, info.samplerate, info.channels or 1

    def inchide(self):
        h, self.h = getattr(self, 'h', None), None
        if h:
            self.lib.NeAACDecClose(h)

    def __del__(self):
        try:
            self.inchide()
        except Exception:
            pass


# ---------------------------------------------------------------- PCM -> MP2
_KBIT_L2 = (0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384)            # MPEG-1 Layer II
_KBIT_L2_LSF = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)            # MPEG-2 LSF Layer II
_RATE = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000)}                             # after version ID


def lungime_cadru_mp2(antet):
    """Length of a Layer II frame from the first 4 bytes, or 0 when not a good header."""
    b = bytearray(antet[:4])
    if len(b) < 4 or b[0] != 0xFF or (b[1] & 0xE0) != 0xE0:
        return 0
    versiune = (b[1] >> 3) & 3
    strat = (b[1] >> 1) & 3
    ib = b[2] >> 4
    ir = (b[2] >> 2) & 3
    if strat != 2 or versiune not in _RATE or ib in (0, 15) or ir == 3:
        return 0
    kbit = (_KBIT_L2 if versiune == 3 else _KBIT_L2_LSF)[ib]
    return 144 * kbit * 1000 // _RATE[versiune][ir] + ((b[2] >> 1) & 1)


def cadre_mp2(date):
    """Bytes output from encoder -> ([frame, ...], rest). Encoder outputs only full frames; rest remains empty."""
    cadre = []
    o, n = 0, len(date)
    while o + 4 <= n:
        lung = lungime_cadru_mp2(date[o:o + 4])
        if not lung or o + lung > n:
            break
        cadre.append(date[o:o + lung])
        o += lung
    return cadre, date[o:]


class CodorMp2(object):
    """twolame: interleaved PCM S16 -> output MP2 frame bytes (integers)."""

    def __init__(self, rata, canale, kbit=None, psy=PSY_IMPLICIT):
        self.lib = lib = _twolame()
        self.rata, self.canale = int(rata), int(canale)
        if self.canale not in (1, 2):
            raise Lipsa('MP2 cu %d canale' % self.canale)
        self.kbit = int(kbit or (KBIT_STEREO if self.canale == 2 else KBIT_MONO))
        self.o = lib.twolame_init()
        if not self.o:
            raise Lipsa('twolame_init')
        rez = [lib.twolame_set_in_samplerate(self.o, self.rata), lib.twolame_set_out_samplerate(self.o, self.rata),
               lib.twolame_set_num_channels(self.o, self.canale),
               lib.twolame_set_mode(self.o, TWOLAME_JOINT_STEREO if self.canale == 2 else TWOLAME_MONO),
               lib.twolame_set_bitrate(self.o, self.kbit), lib.twolame_set_psymodel(self.o, int(psy))]
        if any(rez) or lib.twolame_init_params(self.o) != 0:
            self.inchide()
            raise Lipsa('twolame: parametri respinsi (%d Hz, %d canale, %d kbit/s)' % (self.rata, self.canale, self.kbit))
        self._buf = ctypes.create_string_buffer(BUFFER_MP2)

    def codeaza(self, pcm):
        if not pcm:
            return b''
        if not isinstance(pcm, bytes):
            pcm = bytes(pcm)
        # in chunks of BUCATA_PCM samples: a long silence (up to SALT_MAX_90K) would give more frames than fit
        # in BUFFER_MP2 from a single call
        pas = BUCATA_PCM * 2 * self.canale
        iesit = []
        for o in range(0, len(pcm), pas):
            bucata = pcm[o:o + pas] if o or len(pcm) > pas else pcm
            n = len(bucata) // (2 * self.canale)
            r = self.lib.twolame_encode_buffer_interleaved(self.o, bucata, n, self._buf, BUFFER_MP2)
            if r < 0:
                raise Lipsa('twolame_encode: %d' % r)
            if r:
                iesit.append(self._buf.raw[:r])
        return iesit[0] if len(iesit) == 1 else b''.join(iesit)

    def inchide(self):
        o, self.o = getattr(self, 'o', None), None
        if o:
            p = ctypes.c_void_p(o)
            self.lib.twolame_close(ctypes.byref(p))

    def __del__(self):
        try:
            self.inchide()
        except Exception:
            pass


# ---------------------------------------------------------------- time: (AU, PTS) -> (frame MP2, PTS)
class Transcodor(object):
    """AUs with PTS (90 kHz) -> MP2 frames with PTS. fabrica_decodor() gives a new decoder (DecodorAac(asc) for DAB+).

    Time: the first output frame gets the first AU's PTS, subsequent ones 1152 samples later (no remainder at 48
    and 32 kHz: 2160 / 3240). The encoder has a fixed delay (filter), the same for the whole stream, so PTSs remain at
    equal steps. When the AU's PTS arrives later than expected (AU or superframe lost), the gap is filled with silence;
    over SALT_MAX_90K, or backwards, or when rate/channels change, it re-anchors (new decoder and encoder). A broken
    AU (faad2 gives error) becomes silence of its duration."""

    def __init__(self, fabrica_decodor, kbit=None, psy=PSY_IMPLICIT, fabrica_codor=None):
        self.fabrica = fabrica_decodor
        self.fabrica_codor = fabrica_codor or CodorMp2      # (rate, channels, kbit, psy) -> encode(pcm), close()
        self.kbit = kbit
        self.psy = psy
        self.dec = None
        self.cod = None
        self.format = None              # (rate, channels) of the encoder
        self.ancora = None              # PTS of the first MP2 frame of the current encoder
        self.cadre = 0                  # MP2 frames output from anchor
        self.pts_urm = None             # Expected PTS of the next AU
        self._rest = b''
        self.au = self.au_rele = self.reancorari = 0
        self.liniste_esantioane = 0
        self.cpu_s = 0.0
        self.ultima_eroare = ''

    def _reancoreaza(self, pts):
        self._inchide_codor()
        if self.dec is not None:
            self.dec.inchide()
        self.dec = self.fabrica()
        self.ancora = pts & MASCA_33
        self.cadre = 0
        self.pts_urm = None
        self._rest = b''
        self.reancorari += 1

    def _inchide_codor(self):
        if self.cod is not None:
            self.cod.inchide()
        self.cod = None
        self.format = None

    def _liniste(self, esantioane):
        if self.cod is None or esantioane <= 0:
            return b''
        self.liniste_esantioane += esantioane
        return self.cod.codeaza(b'\0' * (esantioane * 2 * self.format[1]))

    def adauga(self, au, pts, durata_90k):
        """-> [(cadru_mp2, pts_90k), ...] (can be empty)"""
        t0 = _ceas_fir()
        try:
            return self._adauga(au, pts & MASCA_33, int(durata_90k))
        finally:
            self.cpu_s += _ceas_fir() - t0

    def _adauga(self, au, pts, durata):
        self.au += 1
        if self.dec is None:
            self._reancoreaza(pts)
        iesit = b''
        if self.pts_urm is not None:
            d = (pts - self.pts_urm) & MASCA_33
            if d >= 1 << 32:
                d -= 1 << 33
            if d > SALT_MAX_90K or d < -(durata // 2 + 1):
                self._reancoreaza(pts)
            elif d > durata // 2 and self.format:
                iesit += self._liniste(d * self.format[0] // 90000)
        self.pts_urm = (pts + durata) & MASCA_33
        r = self.dec.decodeaza(au)
        if r is None:
            self.au_rele += 1
            self.ultima_eroare = getattr(self.dec, 'ultima_eroare', '')
            if self.format:
                iesit += self._liniste(durata * self.format[0] // 90000)
        else:
            pcm, rata, canale = r
            if pcm:
                if self.format != (rata, canale):
                    if self.format is not None:
                        # different format in the middle of the stream (station reconfigured): new encoder and new time from this
                        # AU; the decoder, which already output the new format, remains
                        self._inchide_codor()
                        self.ancora = pts
                        self.cadre = 0
                        self._rest = b''
                        self.reancorari += 1
                        iesit = b''
                    self.cod = self.fabrica_codor(rata, canale, self.kbit, self.psy)
                    self.format = (rata, canale)
                iesit += self.cod.codeaza(pcm)
        if not iesit:
            return []
        cadre, self._rest = cadre_mp2(self._rest + iesit if self._rest else iesit)
        rata = self.format[0]
        rez = []
        for c in cadre:
            rez.append((c, (self.ancora + self.cadre * ESANTIOANE_MP2 * 90000 // rata) & MASCA_33))
            self.cadre += 1
        return rez

    def stare(self):
        return {'au': self.au, 'au_rele': self.au_rele, 'cadre_mp2': self.cadre, 'reancorari': self.reancorari,
                'liniste_ms': int(self.liniste_esantioane * 1000 // self.format[0]) if self.format else 0,
                'format': list(self.format) if self.format else None,
                'kbit': getattr(self.cod, 'kbit', None),
                'cpu_s': round(self.cpu_s, 3), 'ultima_eroare': self.ultima_eroare}

    def inchide(self):
        self._inchide_codor()
        if self.dec is not None:
            self.dec.inchide()
            self.dec = None
