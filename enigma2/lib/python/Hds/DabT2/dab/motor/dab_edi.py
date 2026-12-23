# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Decodor DAB/DAB+ din EDI (ETSI TS 102 693, TS 102 821, EN 300 401, TS 102 563). Facut de hdsatelit.com.
Varianta pentru receptor (ARM): fara bucle bit cu bit pe drumul fierbinte, CRC in C (binascii) sau pe tabela,
LOAS construit cu un singur int mare, reasamblare PF cu marime fixa. Iesirea e identica octet cu octet cu
varianta de pe calculator (receptor/dab/dab_edi.py); proba: probe/proba_dab_edi.py.

Interfata (fixa, din contract):
  cadre_eti(pachete_edi) -> iterator (fic: bytes, mst: {subcanal: bytes})
  Ansamblu().fib(fib32); .fic(fic); .nume, .eid, .posturi {sid: {'nume','subch','ascty'}}
  DABPlus().adauga(mst_subcanal) -> [cadre LOAS]

Linie de comanda (pe calculator, pentru verificari):
  python dab_edi.py lista   fisier.edi
  python dab_edi.py extrage fisier.edi SID iesire.aac|iesire.mp2
Fisierul .edi: pachete UDP cu lungimea pe 4 octeti in fata.
Merge pe Python 3 si pe Python 2.7 (imagini vechi). Pe Python 3 numele de mai jos sunt chiar functiile standard
(int.from_bytes, memoryview, b''.join), deci drumul datelor e acelasi; pe 2.7 octetii se tin in bytearray, ca indexul
sa dea numere (str[i] da un sir de 1 caracter si `p[0] == 0x50` ar fi fals tacut)."""
from __future__ import division

import collections
import operator
import struct
import sys

if sys.version_info[0] < 3:                      # Python 2.7
    import binascii as _binascii
    _PY2 = True
    _B = bytearray
    _GOL = bytearray()                           # b''.join does not accept bytearray on 2.7

    def _felie(x):
        return x                                 # memoryview on 2.7 gives strings at index and bytes() on it gives text

    def _din_octeti(b, _ordine='big'):
        return int(_binascii.hexlify(b) or b'0', 16)

    def _in_octeti(v, n, _ordine='big'):
        return _binascii.unhexlify('%0*x' % (2 * n, v)) if n else b''

    def _functie(m):
        return getattr(m, '__func__', m)         # unbound methods on 2.7 are new objects at each access
    # "oldest goes" (next(iter(dict))) requires insertion order: dict has it on 3.7+, on 2.7 only OrderedDict
    _DictOrdonat = collections.OrderedDict
else:
    _PY2 = False
    _B = bytes
    _GOL = b''
    _felie = memoryview
    _din_octeti = int.from_bytes                 # _din_octeti(x, 'big') = int.from_bytes(x, 'big')
    _in_octeti = int.to_bytes                    # _in_octeti(v, n, 'big') = v.to_bytes(n, 'big')

    def _functie(m):
        return m
    _DictOrdonat = dict

# ---------------------------------------------------------------- CRC
_T1021 = []
for _i in range(256):
    _c = _i << 8
    for _ in range(8):
        _c = ((_c << 1) ^ 0x1021) & 0xFFFF if _c & 0x8000 else (_c << 1) & 0xFFFF
    _T1021.append(_c)


def crc16_tabela(data, init=0xFFFF):
    """CRC-CCITT (x^16+x^12+x^5+1), table-based; reserve when binascii is missing."""
    c = init
    t = _T1021
    for b in data:
        c = ((c << 8) & 0xFFFF) ^ t[(c >> 8) ^ b]
    return c


if _PY2:
    _crc16_tabela_3 = crc16_tabela

    def crc16_tabela(data, init=0xFFFF):         # noqa: F811
        return _crc16_tabela_3(data if type(data) is bytearray else bytearray(data), init)


try:
    from binascii import crc_hqx as _crc_hqx     # same polynomial, no reflection, calculated in C

    def crc16_ccitt(data, init=0xFFFF):
        return _crc_hqx(data, init)
    CRC_IN_C = True
except ImportError:                              # image without binascii
    crc16_ccitt = crc16_tabela
    _crc_hqx = crc16_tabela
    CRC_IN_C = False

# CRC calculated over data + their complemented CRC (big endian) always gives 0x1D0F, and only then: verified in a
# single call, without separate slice and without reading the two bytes in Python
CRC_REST = 0x1D0F

_H = struct.Struct('>H')
_I = struct.Struct('>I')
_TAG = struct.Struct('>4sI')
_TAG_INT = struct.Struct('>II')                  # tag name as integer (without new bytes object on tag)
_PF = struct.Struct('>2xHBHBHH')                 # pseq, findex(8+16), fcount(8+16), fec|addr|plen


def crc_ok_ccitt(data):
    """FIB, AU, AF: CRC-CCITT, init FFFF, complemented, on the last 2 bytes."""
    n = len(data)
    if n <= 2:
        return False
    return _crc_hqx(data, 0xFFFF) == CRC_REST


_FIRE = []
for _i in range(256):
    _c = _i << 8
    for _ in range(8):
        _c = ((_c << 1) ^ 0x782F) & 0xFFFF if _c & 0x8000 else (_c << 1) & 0xFFFF
    _FIRE.append(_c)


def firecode_ok(sf):
    """TS 102 563: G(x) = x^16+x^14+x^13+x^12+x^11+x^5+x^3+x^2+x+1, over bytes 2..10."""
    if len(sf) < 11 or not any(sf[:11]):
        return False
    c = 0
    t = _FIRE
    for b in sf[2:11]:
        c = ((c << 8) & 0xFFFF) ^ t[(c >> 8) ^ b]
    return c == ((sf[0] << 8) | sf[1])


# ---------------------------------------------------------------- EDI: PF -> AF -> TAG
class PFT(object):
    """Reassembly of PF fragments (TS 102 821). Keeps at most MAX AF packets in progress; oldest goes."""
    MAX = 8

    def __init__(self):
        self.buc = _DictOrdonat()     # pseq -> [fcount, found, parts], in order of arrival
        self.rele = 0                 # Rejected PFs (header, CRC, sizes)
        self.pierdute = 0             # AF incomplete aruncate

    def adauga(self, p):
        n = len(p)
        if n < 14 or p[0] != 0x50 or p[1] != 0x46:
            return None
        pseq, fi1, fi2, fc1, fc2, fl = _PF.unpack_from(p)
        findex = (fi1 << 16) | fi2
        fcount = (fc1 << 16) | fc2
        fec = fl >> 15
        plen = fl & 0x3FFF
        o = 12
        rsk = rsz = 0
        if fec:
            if n < 16:
                self.rele += 1
                return None
            rsk, rsz = p[12], p[13]
            o = 14
        if (fl >> 14) & 1:
            o += 4
        if n < o + 2 + plen or fcount == 0 or findex >= fcount:
            self.rele += 1
            return None
        if _crc_hqx(p[:o + 2], 0xFFFF) != CRC_REST:
            self.rele += 1
            return None
        o += 2
        buc = self.buc
        if fcount == 1 and not fec:
            # AF in a single fragment: no parts list; table is touched only as in the long path
            if pseq in buc:
                del buc[pseq]
            elif len(buc) >= self.MAX:
                del buc[next(iter(buc))]
                self.pierdute += 1
            return p[o:o + plen]
        f = buc.get(pseq)
        if f is None or f[0] != fcount:
            if f is None and len(buc) >= self.MAX:
                del buc[next(iter(buc))]
                self.pierdute += 1
            f = buc[pseq] = [fcount, 0, [None] * fcount]
        parti = f[2]
        if parti[findex] is None:
            f[1] += 1
        parti[findex] = p[o:o + plen]
        if f[1] < fcount:
            return None
        del buc[pseq]
        if fec and fcount > 1:
            # With RS, protected packet bytes are scattered across fragments: byte j stays in fragment j mod Fcount (proven
            # on 7E 12567,8 V, NDR 239.229.96.x and 239.128.57/58.20: 893 out of 893 AFs with good CRC; with
            # fragments pasted in order the CRC never came out).
            total = sum(len(x) for x in parti)
            imprastiat = bytearray(total)
            try:
                for i in range(fcount):
                    imprastiat[i::fcount] = parti[i]
            except ValueError:            # fragment sizes that do not match division
                self.rele += 1
                return None
            date = _B(imprastiat)
        else:
            date = parti[0] if fcount == 1 else _GOL.join(parti)
        if fec:                       # no errors come via IP: only data bytes from each RS block are kept
            if rsk == 0:
                self.rele += 1
                return None
            pas = rsk + 48
            date = _GOL.join([date[i:i + rsk] for i in range(0, len(date), pas)])
            if rsz:
                date = date[:len(date) - rsz]
        return date


def af_taguri(af):
    """AF -> {nume_tag: value}; the first tag with a name wins. Does not verify CRC (like the old version)."""
    n = len(af)
    if n < 10 or af[0] != 0x41 or af[1] != 0x46:
        return None
    lung = _I.unpack_from(af, 2)[0]
    capat = min(n, 10 + lung)
    mv = _felie(af)
    t = {}
    o = 10
    while o + 8 <= capat:
        nume, biti = _TAG.unpack_from(af, o)
        a = o + 8
        o = a + ((biti + 7) >> 3)
        if nume not in t:
            t[nume] = bytes(mv[a:min(o, capat)])
    return t


class DecodorEdi(object):
    """EDI packets (PF or AF) -> (fic, {subch: mst}); counters for /status."""

    def __init__(self, verifica_crc_af=True):
        self.pft = PFT()
        self.verifica_crc_af = verifica_crc_af
        self.af_bune = 0
        self.af_rele = 0
        self._sablon = None

    def adauga(self, p):
        n = len(p)
        if n < 2:
            return None
        if p[0] == 0x50 and p[1] == 0x46:
            af = self.pft.adauga(p)
            if not af:
                return None
        elif p[0] == 0x41 and p[1] == 0x46:
            af = p
        else:
            return None
        return self.cadru(af)

    def cadru(self, af):
        n = len(af)
        if n < 10 or af[0] != 0x41 or af[1] != 0x46:
            self.af_rele += 1
            return None
        lung = _I.unpack_from(af, 2)[0]
        capat = 10 + lung
        if af[8] & 0x80 and self.verifica_crc_af:
            if n < capat + 2 or _crc_hqx(af if n == capat + 2 else memoryview(af)[:capat + 2], 0xFFFF) != CRC_REST:
                self.af_rele += 1
                return None
        if capat > n:
            capat = n
        sab = self._sablon
        if sab is not None and sab[0] == capat and sab[1](af) == sab[2]:
            # same tag headers in same places as previous frame: positions are taken from template (in C)
            deti_a, deti_b, date, chei = sab[3], sab[4], sab[5], sab[6]
            if len(chei) > 1:
                mst = dict(zip(chei, date(af)))
            else:
                mst = {chei[0]: date(af)} if chei else {}
        else:
            deti_a, deti_b, mst = self._taguri(af, capat)
        if deti_a < 0 or deti_b - deti_a < 4:
            self.af_rele += 1
            return None
        d0 = af[deti_a]
        o = deti_a + 6 + (8 if d0 & 0x80 else 0)
        if d0 & 0x40:
            ficlen = 128 if (af[deti_a + 3] >> 6) == 3 else 96
            e = o + ficlen
            fic = af[o:e if e < deti_b else deti_b] if o < deti_b else b''
        else:
            fic = b''
        self.af_bune += 1
        return fic, mst

    def _taguri(self, af, capat):
        """Traverse tags (TS 102 693) and remember template: where tag headers start and, for 'estN', the first
        data byte (SCID). Next frame with exactly same bytes in those places has same positions."""
        o = 10
        deti_a = -1
        deti_b = 0
        mst = {}
        vazute = 0                                   # 'estN' indices already taken, as bits in an integer
        un_tag = _TAG_INT.unpack_from
        verif = [slice(0, 2), slice(8, 10)]          # 'AF', AR and PT (SEQ changes every frame)
        felii = []
        chei = []
        while o + 8 <= capat:
            nume, biti = un_tag(af, o)
            a = o + 8
            t = o
            o = a + ((biti + 7) >> 3)
            if nume >> 8 == 0x657374:                # 'est' + index: first tag with a name wins
                verif.append(slice(t, a + 1))
                bit = 1 << (nume & 0xFF)
                if vazute & bit:
                    continue
                vazute |= bit
                b = o if o < capat else capat
                if b - a > 3:
                    mst[af[a] >> 2] = af[a + 3:b]
                    chei.append(af[a] >> 2)
                    felii.append(slice(a + 3, b))
            else:
                verif.append(slice(t, a))
                if nume == 0x64657469 and deti_a < 0:      # 'deti'
                    deti_a, deti_b = a, (o if o < capat else capat)
        if deti_a < 0 or len(verif) > 256:
            self._sablon = None
        else:
            g = operator.itemgetter(*verif)
            self._sablon = (capat, g, g(af), deti_a, deti_b, operator.itemgetter(*felii) if felii else None, tuple(chei))
        return deti_a, deti_b, mst


def cadre_eti(pachete, dec=None):
    """From raw EDI packets -> (fic, {subch: mst}) for each 24 ms frame."""
    if dec is None:
        dec = DecodorEdi()
    if _functie(type(dec).adauga) is not _functie(DecodorEdi.adauga):     # decoder changed: proceed via its method
        ad = dec.adauga
        for p in pachete:
            r = ad(p)
            if r is not None:
                yield r
        return
    pf = dec.pft.adauga                                     # same as DecodorEdi.add, without an extra call
    cadru = dec.cadru
    for p in pachete:
        if len(p) < 2 or p[1] != 0x46:
            continue
        c = p[0]
        if c == 0x50:
            p = pf(p)
            if not p:
                continue
        elif c != 0x41:
            continue
        r = cadru(p)
        if r is not None:
            yield r


if _PY2:
    _cadre_eti_3 = cadre_eti

    def cadre_eti(pachete, dec=None):            # noqa: F811  (packets from sources are already bytearray: no copy)
        return _cadre_eti_3((p if type(p) is bytearray else bytearray(p) for p in pachete), dec)

    def _cu_bytearray(metoda):
        def f(self, p):
            return metoda(self, p if type(p) is bytearray else bytearray(p))
        f.__name__ = metoda.__name__
        return f

    # public inputs also receive str (probes, direct calls); what comes from cadre_eti is already bytearray
    PFT.adauga = _cu_bytearray(PFT.__dict__['adauga'])
    DecodorEdi.cadru = _cu_bytearray(DecodorEdi.__dict__['cadru'])
    DecodorEdi.adauga = _cu_bytearray(DecodorEdi.__dict__['adauga'])
    _firecode_ok_3 = firecode_ok

    def firecode_ok(sf):                         # noqa: F811  (DABPlus already gives bytearray: no copy)
        return _firecode_ok_3(sf if type(sf) is bytearray else bytearray(sf))


# ---------------------------------------------------------------- FIC
EBU = {0x8A: 'ș', 0x9A: 'š', 0xE0: 'à',
       # vazute in etichete reale (5W „M\x82tropolitain”; 7E „Allg\x91uDonauIller", „Oberbayern S\x99d"; 19.2E „S\xd9DWESTF", „W\xd9RZBURG")
       0x82: 'é', 0x91: 'ä', 0x99: 'ü', 0xD9: 'Ü'}


# on 2.7 the literals above are UTF-8 bytes, and unicode.translate wants unicode
_EBU_TABEL = dict((k, v.decode('utf-8') if isinstance(v, bytes) else v) for k, v in EBU.items())


def eticheta(b):
    # some assemblies (ERT, 39E) fill the 16 characters with 0x00 instead of spaces: these are also trimmed.
    # latin-1 gives exactly chr(x) for each byte; translate puts EBU letters; everything in a single call in C
    return bytes(b).decode('latin-1').translate(_EBU_TABEL).strip(' \x00')


class Ansamblu(object):
    """Assembly state from FIG 0/2, 1/0, 1/1. FIBs already applied without effect are skipped (small table), and an
    entire FIC already seen without any change since then is skipped in a single search (FIC repeats through figure
    rotation; when assembly changes, both tables are cleared and everything is decoded again)."""
    CACHE = 1024
    CACHE_FIC = 512

    def __init__(self):
        self.nume = ''
        self.eid = None
        self.posturi = {}          # sid -> {'name', 'subch', 'ascty'}
        self.subcanale = {}        # subch -> kbit/s (from MST length)
        self._stiute = set()
        self._fic_stiute = set()
        self.schimbari = 0         # increases at every state change (relay remakes list only then)

    def fic(self, fic):
        if type(fic) is not bytes:
            fic = bytes(fic)
        st = self._fic_stiute
        if fic in st:
            return
        inainte = self.schimbari
        fib = self.fib
        for i in range(0, len(fic), 32):
            fib(fic[i:i + 32])
        if self.schimbari == inainte:            # at a fib() change it already cleared the table
            if len(st) >= self.CACHE_FIC:
                st.clear()
            st.add(fic)

    def fib(self, fib):
        if type(fib) is not bytes:
            fib = bytes(fib)
        st = self._stiute
        if fib in st:
            return
        inainte = self.schimbari
        if crc_ok_ccitt(fib):
            self._aplica(fib)
        if self.schimbari != inainte:
            st.clear()
            self._fic_stiute.clear()
        elif len(st) >= self.CACHE:
            st.clear()
        st.add(fib)

    def _post(self, sid):
        p = self.posturi.get(sid)
        if p is None:
            p = self.posturi[sid] = {'nume': '', 'subch': None, 'ascty': None}
            self.schimbari += 1
        return p

    def _aplica(self, fib):
        d = _B(fib[:30])                         # on 3 bytes(bytes) is the same object; on 2.7 bytearray (index = number)
        o = 0
        while o < 30 and d[o] != 0xFF:
            tip, lung = d[o] >> 5, d[o] & 0x1F
            fig = d[o + 1:o + 1 + lung]
            o += 1 + lung
            if not fig:
                continue
            if tip == 0:
                pd, ext = (fig[0] >> 5) & 1, fig[0] & 0x1F
                if ext == 2 and pd == 0:
                    i = 1
                    lf = len(fig)
                    while i + 3 <= lf:
                        sid = (fig[i] << 8) | fig[i + 1]
                        nsc = fig[i + 2] & 0x0F
                        i += 3
                        for _ in range(nsc):
                            if i + 2 > lf:
                                break
                            if fig[i] >> 6 == 0 and fig[i + 1] & 0x02:      # TMId 0, componenta primara
                                ascty = fig[i] & 0x3F
                                subch = fig[i + 1] >> 2
                                p = self._post(sid)
                                if p['subch'] != subch or p['ascty'] != ascty:
                                    p['subch'], p['ascty'] = subch, ascty
                                    self.schimbari += 1
                            i += 2
            elif tip == 1:
                ext = fig[0] & 0x07
                if ext == 0 and len(fig) >= 19:
                    eid = (fig[1] << 8) | fig[2]
                    nume = eticheta(fig[3:19])
                    if eid != self.eid or nume != self.nume:
                        self.eid, self.nume = eid, nume
                        self.schimbari += 1
                elif ext == 1 and len(fig) >= 19:
                    sid = (fig[1] << 8) | fig[2]
                    nume = eticheta(fig[3:19])
                    p = self._post(sid)
                    if p['nume'] != nume:
                        p['nume'] = nume
                        self.schimbari += 1

    def complet(self):
        return self.nume and self.posturi and all(p['nume'] and p['subch'] is not None for p in list(self.posturi.values()))


# ---------------------------------------------------------------- DAB+ superframe -> AU -> LOAS
FREC = {32000: 5, 16000: 8, 48000: 3, 24000: 6}


class Biti(object):
    """Bit writing (used only for small headers, not on data)."""

    def __init__(self):
        self.v = 0
        self.n = 0
        self.o = bytearray()

    def pune(self, val, n):
        for i in range(n - 1, -1, -1):
            self.v = (self.v << 1) | ((val >> i) & 1)
            self.n += 1
            if self.n == 8:
                self.o.append(self.v)
                self.v = 0
                self.n = 0

    def gata(self):
        if self.n:
            self.pune(0, 8 - self.n)
        return bytes(self.o)


def _antet_latm(rata_core, canale):
    """First 45 bits of AudioMuxElement (StreamMuxConfig included), as integer."""
    v = 0
    for val, n in ((0, 1), (0, 1), (1, 1), (0, 6), (0, 4), (0, 3),     # useSameStreamMux, audioMuxVersion,
                   (2, 5), (FREC[rata_core], 4), (canale, 4),          # allStreamsSameTimeFraming, subframes
                   (1, 1), (0, 1), (0, 1),                             # AAC-LC, 960 (frameLengthFlag=1)
                   (0, 3), (0xFF, 8),                                  # frameLengthType=0, bufferFullness
                   (0, 1), (0, 1)):                                    # otherDataPresent, crcCheckPresent
        v = (v << n) | (val & ((1 << n) - 1))
    return v


_ANTETE = {}


def loas(au, rata_core, canale):
    """AU AAC -> LOAS frame (AudioSyncStream). LATM header has 45 bits, so AU does not fall on whole
    byte: it is pasted once via a large int (shift), without byte loop."""
    h = _ANTETE.get((rata_core, canale))
    if h is None:
        h = _ANTETE[(rata_core, canale)] = _antet_latm(rata_core, canale)
    n = len(au)
    k, r = divmod(n, 255)
    m = k + 1 + n                                   # PayloadLengthInfo + payload, in bytes
    lung = m + 6                                    # 45 + 8m bits, byte-padded (+3)
    lungime = (((1 << (8 * k)) - 1) << 8) | r       # k x 0xFF, then the rest
    v = (((((0x56E0 | ((lung >> 8) & 0x1F)) << 8) | (lung & 0xFF)) << 45 | h) << (8 * (k + 1))) | lungime
    v = ((v << (8 * n)) | _din_octeti(au, 'big')) << 3
    return _in_octeti(v, lung + 3, 'big')


_NUM_AU = {(0, 0): 4, (0, 1): 2, (1, 0): 6, (1, 1): 3}
_START_AU = {2: 5, 3: 6, 4: 8, 6: 11}


class DABPlus(object):
    def __init__(self):
        self.cadre = collections.deque()
        self.aliniat = False
        self.au_bune = self.au_rele = 0
        self.info = None
        self._cheie_info = None
        self.superframes = 0             # superframes found (good firecode), and with all AUs broken
        self.indici = []                 # positions in superframe of AUs from last output (for their time)
        # 0.7.4: raw AUs (without CRC and without LOAS) of last output, in same order, only when someone asks for them
        # (software decoding, Hds/DabT2/sunet_software.py, on boards that do not know 960 frames)
        self.cu_brute = False
        self.brute = []
        # 0.8.0: PAD (channel text and images) from the DSE element at the beginning of each good AU; None = nothing (the
        # output remains the same byte by byte). The object has din_au(au) (pad.DecodorPad).
        self.pad = None

    def adauga(self, mst):
        c = self.cadre
        c.append(mst)
        if len(c) < 5:
            return []
        sf = _GOL.join(c)
        if not firecode_ok(sf):
            c.popleft()                  # search for superframe beginning, frame by frame
            return []
        c.clear()
        self.superframes += 1
        s = len(sf) // 120
        capat = s * 110
        b2 = sf[2]
        dac, sbr, chm, ps = b2 >> 6 & 1, b2 >> 5 & 1, b2 >> 4 & 1, b2 >> 3 & 1
        num = _NUM_AU[(dac, sbr)]
        st = [_START_AU[num]]
        nb = (12 * (num - 1) + 7) // 8
        biti = _din_octeti(sf[3:3 + nb] or b'\0', 'big')
        tot = nb * 8
        for i in range(num - 1):
            st.append((biti >> (tot - 12 * (i + 1))) & 0xFFF)
        st.append(capat)                 # last AU ends at data end (without RS parity)
        rata = (48000 if dac else 32000) // (2 if sbr else 1)
        cheie = (dac, sbr, chm, ps, num)
        if cheie != self._cheie_info:
            self._cheie_info = cheie
            self.info = {'rata_iesire': 48000 if dac else 32000, 'sbr': sbr, 'ps': ps, 'stereo': chm or ps, 'au_pe_superframe': num,
                         'rata_baza': rata, 'canale_baza': 2 if chm else 1}
        mv = memoryview(sf)
        canale = 2 if chm else 1
        iesire = []
        indici = self.indici = []
        brute = self.brute = [] if self.cu_brute else None
        for i in range(num):
            a, b = st[i], st[i + 1]
            au = mv[a:b]
            la = len(au)
            if b <= a or la <= 2 or _crc_hqx(au, 0xFFFF) != CRC_REST:
                self.au_rele += 1
                continue
            self.au_bune += 1
            indici.append(i)
            iesire.append(loas(au[:la - 2], rata, canale))
            if brute is not None:
                brute.append(au[:la - 2].tobytes())
            if self.pad is not None:
                try:
                    self.pad.din_au(au[:la - 2])
                except Exception:                        # broken PAD: audio must not suffer
                    pass
        return iesire


# ---------------------------------------------------------------- sound of a channel in a TS (playback via card)
_T32 = []
for _i in range(256):
    _c = _i << 24
    for _ in range(8):
        _c = ((_c << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if _c & 0x80000000 else (_c << 1) & 0xFFFFFFFF
    _T32.append(_c)


def crc32_mpeg(date):
    """CRC-32 MPEG-2 (polynomial 0x04C11DB7, start 0xFFFFFFFF, no inversion): end of PSI sections."""
    c = 0xFFFFFFFF
    for b in bytearray(date):
        c = ((c << 8) & 0xFFFFFFFF) ^ _T32[((c >> 24) ^ b) & 0xFF]
    return c


class TsAudio(object):
    """Sound frames of a channel (LOAS for DAB+, MP2 for DAB) in a TS with a single program, for playback via the
    card's demux and decoder (reference type 1 with http path, image HDSatelit): PAT with the program = channel
    SID, PMT with a single stream (stream_type 0x11 = AAC in LATM/LOAS, 0x03 = MPEG audio), one PES per frame
    with PTS, PCR on the sound PID (PCR_INAINTE_90K before the PTS). PAT and PMT repeat at TABELE_90K; the last
    packet of a PES is padded in the adaptation field. Continuity counters belong to the stream: a client entering
    mid-stream sees a jump, like on any channel. packets([(frame, pts_90k), ...]) -> TS bytes."""
    PID_PMT = 0x100
    PID_SUNET = 0x101
    TABELE_90K = 22500                # 250 ms
    PCR_INAINTE_90K = 45000           # 0.5 s: how long the decoder keeps in memory before playback
    PTS_START = 90000
    CIF_90K = 2160                    # 24 ms, one CIF frame (DAB, MP2)
    MASCA_33 = (1 << 33) - 1

    def __init__(self, sid, aac=True, tsid=1, versiune=0):
        self.sid = (int(sid) & 0xFFFF) or 1
        self.tip = 0x11 if aac else 0x03
        # PMT version: different audio type on the same key (board <-> software decoded) comes with the
        # next version, so enigma2 re-reads the PMT and switches the decoder
        self.versiune = int(versiune) & 31
        self.cc = {0: 0, self.PID_PMT: 0, self.PID_SUNET: 0}
        self._tabele_la = None
        self._cif = 0
        self._pat = self._sectiune(0x00, tsid & 0xFFFF, bytearray(struct.pack('>HH', self.sid, 0xE000 | self.PID_PMT)))
        pmt = bytearray(struct.pack('>HH', 0xE000 | self.PID_SUNET, 0xF000))
        pmt += bytearray(struct.pack('>BHH', self.tip, 0xE000 | self.PID_SUNET, 0xF000))
        self._pmt = self._sectiune(0x02, self.sid, pmt, self.versiune)
        self.pes = 0
        self.pts = None                   # PTS of the last frame placed (the relay sends the TS at its own pace)

    @staticmethod
    def _sectiune(tid, ext, corp, versiune=0):
        lung = 5 + len(corp) + 4
        s = bytearray(struct.pack('>BHHBBB', tid, 0xB000 | lung, ext, 0xC1 | ((versiune & 31) << 1), 0, 0)) + corp
        return s + bytearray(struct.pack('>I', crc32_mpeg(s)))

    def _cc(self, pid):
        c = self.cc[pid]
        self.cc[pid] = (c + 1) & 15
        return c

    def _psi(self, pid, sectiune):
        p = bytearray([0x47, 0x40 | (pid >> 8), pid & 0xFF, 0x10 | self._cc(pid), 0]) + sectiune
        return p + bytearray(b'\xff' * (188 - len(p)))

    @staticmethod
    def _pts(v):
        return bytearray([0x21 | ((v >> 29) & 0x0E), (v >> 22) & 0xFF, ((v >> 14) & 0xFE) | 1, (v >> 7) & 0xFF,
                          ((v << 1) & 0xFE) | 1])

    def _pcr(self, v):
        v &= self.MASCA_33
        return bytearray([(v >> 25) & 0xFF, (v >> 17) & 0xFF, (v >> 9) & 0xFF, (v >> 1) & 0xFF,
                          ((v & 1) << 7) | 0x7E, 0])

    def _pes(self, cadru, pts):
        cadru = bytearray(cadru)
        lung = 8 + len(cadru)
        if lung > 0xFFFF:
            lung = 0
        date = bytearray([0, 0, 1, 0xC0, lung >> 8, lung & 0xFF, 0x80, 0x80, 5]) + self._pts(pts) + cadru
        pid = self.PID_SUNET
        iesire = bytearray()
        poz, primul = 0, True
        while poz < len(date):
            af = bytearray([7, 0x10]) + self._pcr(pts - self.PCR_INAINTE_90K) if primul else None
            loc = 184 - (len(af) if af is not None else 0)
            bucata = date[poz:poz + loc]
            lips = loc - len(bucata)
            if lips and af is None:
                af = bytearray([lips - 1]) + (bytearray([0]) + bytearray(b'\xff' * (lips - 2)) if lips > 1 else bytearray())
            elif lips:
                af = bytearray([af[0] + lips]) + af[1:] + bytearray(b'\xff' * lips)
            iesire += bytearray([0x47, (0x40 if primul else 0) | (pid >> 8), pid & 0xFF,
                                 (0x30 if af is not None else 0x10) | self._cc(pid)])
            if af is not None:
                iesire += af
            iesire += bucata
            poz += len(bucata)
            primul = False
        return iesire

    def pachete(self, cadre):
        iesire = bytearray()
        for cadru, pts in cadre:
            pts &= self.MASCA_33
            if self._tabele_la is None or (pts - self._tabele_la) & self.MASCA_33 >= self.TABELE_90K:
                self._tabele_la = pts
                iesire += self._psi(0, self._pat) + self._psi(self.PID_PMT, self._pmt)
            iesire += self._pes(cadru, pts)
            self.pes += 1
            self.pts = pts
        return bytes(iesire)

    def cif(self, cadru):
        """DAB (MP2): a 24 ms CIF frame, with its PTS (counted from the first frame seen by this TS)."""
        pts = self.PTS_START + self._cif * self.CIF_90K
        self._cif += 1
        return self.pachete([(cadru, pts)])


def cadre_cu_pts(d, iesire):
    """DABPlus after add(): LOAS frames output, each with its PTS in 90 kHz. A superframe lasts 120 ms and is divided equally
    into AUs; the PTS comes from the superframe number and the AU position within it, so a broken (skipped) superframe
    or AU leaves a time gap and does not shift what follows. -> [(frame, pts)]"""
    if not iesire or not d.info:
        return []
    pas = 10800 // d.info['au_pe_superframe']
    baza = TsAudio.PTS_START + (d.superframes - 1) * 10800
    return [(cadru, baza + (d.indici[k] if k < len(d.indici) else k) * pas) for k, cadru in enumerate(iesire)]


# ---------------------------------------------------------------- tools
def pachete_din_fisier(f):
    with open(f, 'rb') as fis:
        d = fis.read()
    o = 0
    while o + 4 <= len(d):
        n = _I.unpack_from(d, o)[0]
        yield d[o + 4:o + 4 + n]
        o += 4 + n


def citeste_ansamblul(sursa, max_cadre=2500):
    a = Ansamblu()
    lung = collections.defaultdict(list)
    n = 0
    for fic, mst in sursa:
        a.fic(fic)
        for k, v in mst.items():
            lung[k].append(len(v))
        n += 1
        if (a.complet() and n > 250) or n >= max_cadre:
            break
    a.subcanale = {k: round(sum(v) / len(v) * 8 / 24) for k, v in lung.items()}
    return a, n


def tipareste(a, n):
    print('Ansamblu: %s (EId %04X), %d cadre citite (%.1f s)' % (a.nume, a.eid or 0, n, n * 0.024))
    for sid, p in sorted(a.posturi.items(), key=lambda x: x[1]['nume']):
        fel = 'DAB+' if p['ascty'] == 63 else ('DAB (MP2)' if p['ascty'] == 0 else 'tip %s' % p['ascty'])
        print('  %04X  %-16s  %-9s subcanal %-3s %s kbit/s' % (sid, p['nume'], fel, p['subch'], a.subcanale.get(p['subch'], '?')))


if __name__ == '__main__':
    import sys
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, ValueError):
        pass
    ce = sys.argv[1] if len(sys.argv) > 1 else ''
    if ce == 'lista':
        tipareste(*citeste_ansamblul(cadre_eti(pachete_din_fisier(sys.argv[2]))))
    elif ce == 'extrage':
        f, sid, out = sys.argv[2], int(sys.argv[3], 16), sys.argv[4]
        a, _ = citeste_ansamblul(cadre_eti(pachete_din_fisier(f)))
        p = a.posturi[sid]
        dec = DABPlus() if p['ascty'] == 63 else None
        with open(out, 'wb') as g:
            for fic, mst in cadre_eti(pachete_din_fisier(f)):
                v = mst.get(p['subch'])
                if not v:
                    continue
                if dec:
                    for x in dec.adauga(v):
                        g.write(x)
                else:
                    g.write(v)
        print('%s -> %s; %s' % (p['nume'], out, dec and dict(dec.info or {}, au_bune=dec.au_bune, au_rele=dec.au_rele)))
    else:
        print(__doc__)
