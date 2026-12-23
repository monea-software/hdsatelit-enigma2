# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""ETI (ETS 300 799) from satellite TS packets -> 24 ms DAB frames. Made by hdsatelit.com.

The output has the same form as dab_edi.cadre_eti: (fic: bytes, mst: {SCID: bytes}), one element at 24 ms,
so that Ensemble and DABPlus work unchanged.

  cadre_din_ts2na(sarcini_ts, padding) ETI(NA, G.704) = E1 stream of 2048 kbit/s put in TS
  payload cadre_din_tsniv2ni(sarcini_ts) ETI(NI, V.11) or ETI(NI, G.703) put in TS payload; automatically
                                           recognizes the ETI(LI) form on PUSI units (see
  cadre_din_ts_li) cadre_din_ts_li(sarcini_ts) ETI(LI) without ERR/FSYNC, one frame per TS unit (PUSI +
  pointer) cadre_din_eti_ni(cadre_6144) ETI(NI) raw (frames of 6144 bytes or arbitrary pieces)

All receive either blocks of TS packets of 188 bytes (recognized by 0x47 every 188), or payloads already extracted. Each
function optionally receives `stare` (dict) in which it puts counters: frames, CRC errors, RS, synchronizations.

The hot path has no bit loops: the block counter is verified with bytes.translate on a slice from 256 in 256, LIDATA
bytes are extracted with operator.itemgetter on indices calculated once, CRC is done with binascii.crc_hqx (C),
STC is read with struct. Reed-Solomon runs only when ETI CRCs do not come out good.
Details and sources: ETI-NOTE.md.
Works on Python 3 and on Python 2.7. On Python 3 the aliases below are the actual standard functions (data path
unchanged); on 2.7 bytes are kept in bytearray, and the two methods that use memoryview with step have their own
variant at the end of the file.
"""
from __future__ import division

import binascii
import operator
import struct
import sys

if sys.version_info[0] < 3:                       # Python 2.7
    _PY2 = True
    _B = bytearray                                # bytes(tuple) on 2.7 is the tuple text, str[i] is a string
    _GOL = bytearray()                            # b''.join does not accept bytearray on 2.7
    _G = b'\x47'                                  # bytearray.count(int) does not exist on 2.7
    _INDEXABIL = (bytearray,)

    def _O(x=b''):
        return bytes(bytearray(x))

    def _din_octeti(b, _ordine='big'):
        return int(binascii.hexlify(b) or b'0', 16)

    def _in_octeti(v, n, _ordine='big'):
        return binascii.unhexlify('%0*x' % (2 * n, v)) if n else b''
else:
    _PY2 = False
    _B = _O = bytes
    _GOL = b''
    _G = 0x47
    _INDEXABIL = (bytes, bytearray)
    _din_octeti = int.from_bytes                  # _din_octeti(x, 'big') = int.from_bytes(x, 'big')
    _in_octeti = int.to_bytes                     # _in_octeti(v, n, 'big') = v.to_bytes(n, 'big')

__all__ = ['cadre_din_ts2na', 'cadre_din_tsniv2ni', 'cadre_din_eti_ni', 'cadre_din_ts_li', 'UnitatiLI',
           'DeframerNA', 'DeframerNI', 'SarciniTS', 'citeste_li', 'RS']

NI_LUNG = 6144                    # ETI(NI, G.703) bytes at 24 ms; the E1 multiframe has the same duration
FSYNC0 = b'\x07\x3a\xb6'
FSYNC1 = b'\xf8\xc5\x49'

_crc = binascii.crc_hqx
_U16 = struct.Struct('>H')
_STC = {}                         # NST -> struct precompilat


if hasattr(int, 'bit_count'):                # Python 3.10+
    def _paritate(v):
        return v.bit_count() & 1
else:
    def _paritate(v):
        return bin(v).count('1') & 1


def _crc_bun(mv, o, n):
    """ETI CRC (Annex D) over mv[o:o+n], compared with the 2 bytes following."""
    return (_crc(mv[o:o + n], 0xFFFF) ^ 0xFFFF) == ((mv[o + n] << 8) | mv[o + n + 1])


def _stare_noua(stare):
    s = stare if stare is not None else {}
    for k in ('cadre', 'cadre_nule', 'crc_antet', 'crc_mst', 'lungime_rea', 'sinc', 'sinc_pierduta',
              'octeti_aruncati', 'rs_randuri_corectate', 'rs_randuri_esuate', 'rs_octeti_corectati',
              'pachete_pierdute', 'pachete_rele', 'erori'):
        s.setdefault(k, 0)
    return s


# ---------------------------------------------------------------- ETI(LI)
def citeste_li(mv, o, cap, st):
    """Read an ETI(LI) frame that starts with FC at mv[o], having at most `cap` bytes available. Returns
    (fic, mst, crc_mst_bun) or None if the header is corrupted / null frame."""
    if cap < 20:
        st['lungime_rea'] += 1
        return None
    fc1 = mv[o + 1]; fc2 = mv[o + 2]; fc3 = mv[o + 3]
    if mv[o] == 0xFF and fc1 == 0xFF and fc2 == 0xFF and fc3 == 0xFF:
        st['cadre_nule'] += 1
        return None
    nst = fc1 & 0x7F
    fl = ((fc2 & 7) << 8) | fc3
    h = 4 + 4 * nst                                   # FC + STC
    if nst > 64 or (fl + 3) * 4 > cap or fl < nst + 1:
        st['lungime_rea'] += 1
        return None
    if not _crc_bun(mv, o, h + 2):                    # CRCh over FC, STC, MNSC
        st['crc_antet'] += 1
        return None
    if mv[o] > 249:                                   # FCT outside standard: accepted, counted
        st['fct_nestandard'] = st.get('fct_nestandard', 0) + 1
    mid = (fc2 >> 3) & 3
    ficl = ((128 if mid == 3 else 96) if fc1 & 0x80 else 0)
    m = o + h + 4                                     # start of MST
    n_mst = (fl - nst - 1) * 4
    s = _STC.get(nst)
    if s is None:
        s = _STC[nst] = struct.Struct('>%dI' % nst)
    cuv = s.unpack_from(mv, o + 4)
    total = ficl
    for w in cuv:
        total += (w & 0x3FF) * 8
    if total != n_mst:
        st['lungime_rea'] += 1
        return None
    crc_bun = _crc_bun(mv, m, n_mst)
    if not crc_bun:
        st['crc_mst'] += 1
    fic = bytes(mv[m:m + ficl])
    p = m + ficl
    mst = {}
    for w in cuv:
        n = (w & 0x3FF) * 8
        if n:
            mst[w >> 26] = bytes(mv[p:p + n])
        p += n
    return fic, mst, crc_bun


# ---------------------------------------------------------------- Reed-Solomon ETI(NA): GF(2^8), 0x187, radacini alfa^120..
class RS:
    """RS code shortened to 240 bytes, R parity bytes (5 or 14), ETS 300 799 8.6. Convention:
    the first byte of the row is the highest degree coefficient, parity at the end."""
    EXP = [0] * 512
    LOG = [0] * 256
    _x = 1
    for _i in range(255):
        EXP[_i] = _x
        LOG[_x] = _i
        _x <<= 1
        if _x & 0x100:
            _x ^= 0x187
    for _i in range(255, 512):
        EXP[_i] = EXP[_i - 255]
    del _x, _i
    PRIMA = 120

    def __init__(self, r):
        self.r = r
        self._cache_masti = {}
        e, l = self.EXP, self.LOG
        g = [1]
        for i in range(self.PRIMA, self.PRIMA + r):     # g(x) = prod (x - a^i)
            a = e[i]
            ng = g + [0]
            for k in range(len(g)):
                if g[k]:
                    ng[k + 1] ^= e[l[g[k]] + l[a]]
            g = ng
        self.gen = g                                      # g[0] = 1, grad r

    def mul(self, a, b):
        return self.EXP[self.LOG[a] + self.LOG[b]] if a and b else 0

    def codeaza(self, date):
        """Parity (r bytes) for data (240 - r bytes)."""
        e, l, g, r = self.EXP, self.LOG, self.gen, self.r
        reg = [0] * r
        for b in date:
            fb = b ^ reg[0]
            reg = reg[1:] + [0]
            if fb:
                lf = l[fb]
                for k in range(r):
                    if g[k + 1]:
                        reg[k] ^= e[lf + l[g[k + 1]]]
        return _O(reg)

    def sindroame_lent(self, cuv):
        """Horner byte by byte; used only in tests, as a witness for syndromes()."""
        e, l = self.EXP, self.LOG
        out = []
        for i in range(self.r):
            la = self.PRIMA + i
            s = 0
            for c in cuv:
                s = (e[l[s] + la] if s else 0) ^ c
            out.append(s)
        return out

    def _masti(self, n):
        """The syndrome is linear over GF(2): bit b of S_k = parity (word & mask[k][b]). Masks
        are created once (at the first error), then a syndrome costs 8 x R operations on large integers (C code)."""
        e, l = self.EXP, self.LOG
        masti = []
        for k in range(self.r):
            biti = [0] * 8
            for grad in range(n):
                la = ((self.PRIMA + k) * grad) % 255
                for t in range(8):
                    v = e[t + la]                      # (1 << t) * a^(la), with log(1 << t) = t (0x187: a = 2, t < 8)
                    for b in range(8):
                        if v >> b & 1:
                            biti[b] |= 1 << (grad * 8 + t)
            masti.append(biti)
        return masti

    def sindroame(self, cuv):
        n = len(cuv)
        m = self._cache_masti.get(n)
        if m is None:
            m = self._cache_masti[n] = self._masti(n)
        v = _din_octeti(cuv, 'big')
        out = []
        for biti in m:
            s = 0
            for b in range(8):
                if _paritate(v & biti[b]):
                    s |= 1 << b
            out.append(s)
        return out

    def corecteaza(self, cuv):
        """Returns (cuvant_corectat, numar_octeti_corectati) or (None, -1) if not possible."""
        S = self.sindroame(cuv)
        if not any(S):
            return cuv, 0
        e, l, r, n = self.EXP, self.LOG, self.r, len(cuv)
        # Berlekamp-Massey
        lam = [1]; b = [1]; L = 0; m = 1; bb = 1
        for k in range(r):
            d = S[k]
            for i in range(1, L + 1):
                if i < len(lam) and lam[i] and S[k - i]:
                    d ^= e[l[lam[i]] + l[S[k - i]]]
            if d == 0:
                m += 1
                continue
            coef = e[l[d] + 255 - l[bb]]
            t = lam[:]
            need = len(b) + m
            if len(lam) < need:
                lam = lam + [0] * (need - len(lam))
            for i, bi in enumerate(b):
                if bi:
                    lam[i + m] ^= e[l[coef] + l[bi]]
            if 2 * L <= k:
                L = k + 1 - L
                b = t; bb = d; m = 1
            else:
                m += 1
        while len(lam) > 1 and lam[-1] == 0:
            lam.pop()
        if L != len(lam) - 1 or 2 * L > r:
            return None, -1
        # Chien: position j has degree n-1-j, X = a^(n-1-j); root at X^-1
        poz = []
        for j in range(n):
            xinv = (255 - (n - 1 - j)) % 255
            s = 0
            for i, c in enumerate(lam):
                if c:
                    s ^= e[l[c] + (xinv * i) % 255]
            if s == 0:
                poz.append(j)
        if len(poz) != L:
            return None, -1
        # Forney: Omega = S(x) Lambda(x) mod x^r ; e = X^(1-PRIME) Omega(X^-1) / Lambda'(X^-1)
        om = [0] * r
        for i, si in enumerate(S):
            if si:
                for k, c in enumerate(lam):
                    if c and i + k < r:
                        om[i + k] ^= e[l[si] + l[c]]
        out = bytearray(cuv)
        for j in poz:
            lx = (n - 1 - j) % 255
            xinv = (255 - lx) % 255
            num = 0
            for i, c in enumerate(om):
                if c:
                    num ^= e[l[c] + (xinv * i) % 255]
            den = 0
            for i in range(1, len(lam), 2):             # derivata formala: termenii impari
                if lam[i]:
                    den ^= e[l[lam[i]] + (xinv * (i - 1)) % 255]
            if den == 0:
                return None, -1
            if num:
                val = e[(l[num] - l[den] + lx * (1 - self.PRIMA)) % 255]
                out[j] ^= val
        if any(self.sindroame(out)):
            return None, -1
        return _B(out), L


# ---------------------------------------------------------------- ETI map (NA, G.704)
class _HartaNA:
    """Indices in the 6144-byte multiframe, calculated once (ETS 300 799 8.4.2 / 8.4.3)."""

    def __init__(self, paritate):
        d = 240 - paritate                           # data columns: 235 or 226
        pe_sb = 2 * (d - 8) + 6 * d                  # 1864 or 1792 LIDATA bytes per superblock
        self.capacitate = 3 * pe_sb                  # 5592 or 5376
        b = [0] * self.capacitate
        randuri = []
        for i in range(24):
            sb, r8 = divmod(i, 8)
            rand = []
            for j in range(240):
                p = 1920 * sb + 8 * j + r8
                q = p + p // 15 + 1
                rand.append(q)
                if j >= d or (r8 < 2 and j % 30 == 0):
                    continue
                if r8 < 2:
                    idx = sb * pe_sb + (i % 2) * (d - 8) - j // 30 + j - 1
                else:
                    idx = sb * pe_sb + r8 * d + j - 16
                b[idx] = q
            randuri.append(rand)
        self.date = operator.itemgetter(*b)
        self.randuri = [operator.itemgetter(*r) for r in randuri]
        self.indici_randuri = randuri
        self.indici_date = b
        self.rs = RS(paritate)


_HARTI = {}


def harta_na(paritate):
    h = _HARTI.get(paritate)
    if h is None:
        h = _HARTI[paritate] = _HartaNA(paritate)
    return h


# counter from M: block in bits 7..5, superblock in 4..3; expected value at block k of the multiframe
_M_MASCA = _B(v & 0xF8 for v in range(256))
_M_ASTEPTAT = _B(((k % 8) << 5) | ((k // 8) << 3) for k in range(24))
_M_INDEX = _B(((v >> 5) + 8 * ((v >> 3) & 3)) if ((v >> 3) & 3) < 3 else 0xFF for v in range(256))
_M_URM = _B(((v + 1) % 24) if v < 24 else 0xFE for v in range(256))     # 0xFF (invalid) never matches


# ---------------------------------------------------------------- bit transformations (only if the stream is not aligned)
_INVERS = _B(int('{:08b}'.format(i)[::-1], 2) for i in range(256))
_NEGAT = _B(255 - i for i in range(256))


class _Transformator(object):
    """Skips `bit_start` bits from the stream, then regroups into bytes; optionally reverses bit order in byte and/or
    negates all bits (E1 stream with inverted logical polarity: proven on 9E 12091,9 H, PIDs 1062/1063/1065, where
    line gap comes as 0x00 instead of 0xFF and G.704 FAS appears as 0x64).
    Cost: one int <-> bytes conversion per chunk (C code), no bit loop."""

    def __init__(self, invers, bit_start, negat=False):
        self.inv = invers
        self.neg = negat
        self.sari, self.k = divmod(bit_start, 8)
        self.rest = 0
        self.nrest = 0
        self.primul = True

    def __call__(self, d):
        if self.sari:
            if len(d) <= self.sari:
                self.sari -= len(d)
                return b''
            d = d[self.sari:]
            self.sari = 0
        if self.neg:
            d = bytes(d).translate(_NEGAT)
        if self.inv:
            d = bytes(d).translate(_INVERS)
        if not self.k:
            return d
        if not d:
            return b''
        bits = 8 * len(d)
        v = _din_octeti(d, 'big')
        if self.primul:
            bits -= self.k
            v &= (1 << bits) - 1
            self.primul = False
        v |= self.rest << bits
        bits += self.nrest
        r = bits & 7
        self.rest = v & ((1 << r) - 1)
        self.nrest = r
        return _in_octeti(v >> r, bits >> 3, 'big')


_VARIANTE = [(False, 0, False), (True, 0, False), (False, 0, True), (True, 0, True)] + \
    [(inv, k, neg) for neg in (False, True) for k in range(1, 8) for inv in (False, True)]


class _Deframer(object):
    """Common part: byte window, sync search on alignment variants, compaction."""
    MIN_CAUTARE = 2 * 64 * 192 + 8           # two V.11 frames of maximum length (N = 64)

    def __init__(self, stare=None, variante=True):
        self.st = _stare_noua(stare)
        self.buf = bytearray()
        self.poz = 0
        self.sinc = False
        self.lant = []
        self.variante = _VARIANTE if variante else _VARIANTE[:1]
        self.st.setdefault('aliniere', None)

    def adauga(self, bucata):
        if not bucata:
            return []
        for t in self.lant:
            bucata = t(bucata)
        self.buf += bucata
        iesire = []
        try:
            self._lucreaza(iesire)
        except (IndexError, ValueError, struct.error):
            self.st['erori'] += 1
            self._pierde()
            self.poz = min(self.poz + 1, len(self.buf))
        if self.poz > 65536:
            del self.buf[:self.poz]
            self.poz = 0
        return iesire

    def pauza(self, n):
        """n bytes missing from stream (lost packets): zeros are inserted to maintain frame phase."""
        if n > 0 and self.sinc:
            self.adauga(_B(n))                   # n zero bytes (on 2.7 bytes(n) would be the number's text, silent)

    def _pierde(self):
        self.sinc = False
        self.st['sinc_pierduta'] += 1

    def _lucreaza(self, iesire):
        while True:
            if not self.sinc:
                if not self._cauta():
                    return
            if not self._cadru(iesire):
                return

    def _cauta(self):
        disp = len(self.buf) - self.poz
        if disp < self.MIN_CAUTARE:
            return False
        w = _B(self.buf[self.poz:self.poz + 2 * self.MIN_CAUTARE])
        for inv, k, neg in self.variante:
            tw = w if not (inv or k or neg) else _B(_Transformator(inv, k, neg)(w))
            s = self._gaseste(tw)
            if s >= 0:
                if inv or k or neg:
                    if len(self.lant) >= 3:
                        self.lant = []
                    t = _Transformator(inv, k + 8 * s, neg)
                    rest = t(bytes(self.buf[self.poz:]))
                    self.lant.append(t)
                    self.buf = bytearray(rest)
                    self.poz = 0
                    self.st['aliniere'] = {'bit_invers': inv, 'bit_decalaj': k, 'negat': neg}
                else:
                    self.poz += s
                    self.st['octeti_aruncati'] += s
                    if self.st['aliniere'] is None:
                        self.st['aliniere'] = {'bit_invers': False, 'bit_decalaj': 0, 'negat': False}
                self.sinc = True
                self.rele = 0
                self.st['sinc'] += 1
                return True
        # nothing: only the tail is kept, enough to catch a frame starting now
        pastrat = self.MIN_CAUTARE
        arunc = disp - pastrat
        if arunc > 0:
            self.poz += arunc
            self.st['octeti_aruncati'] += arunc
        return False


# ---------------------------------------------------------------- ETI(NA, G.704)
class DeframerNA(_Deframer):
    """E1 stream (6144 bytes at 24 ms) -> ETI(LI) frames. Sync on block counter from byte M."""
    MIN_CAUTARE = 2 * NI_LUNG + 260

    def __init__(self, stare=None, variante=True, rs=True):
        _Deframer.__init__(self, stare, variante)
        self.rs = rs
        self.rele = 0
        self.st.setdefault('varianta_na', None)

    @staticmethod
    def _gaseste(w):
        """Searches for 6 consecutive correct block counters (30 bits) at 256-byte steps, on all 256 phases. No
        position loop: idx[t+1] == idx[t]+1 is verified via XOR between two large integers and find on null bytes."""
        n = len(w)
        for o in range(1, 257):
            idx = w[o::256].translate(_M_INDEX)
            k = len(idx) - 1
            if k < 5:
                break
            x = _in_octeti(_din_octeti(idx[1:], 'big') ^ _din_octeti(idx[:-1].translate(_M_URM), 'big'), k, 'big')
            t = x.find(b'\x00\x00\x00\x00\x00')
            while t != -1:
                a = idx[t]
                s = o - 1 + 256 * (t - a)
                while s < 0:
                    s += NI_LUNG
                if s + NI_LUNG <= n:
                    return s
                t = x.find(b'\x00\x00\x00\x00\x00', t + 1)
        return -1

    def _cadru(self, iesire):
        buf = self.buf
        p = self.poz
        if len(buf) - p < NI_LUNG:
            return False
        o = _B(buf[p:p + NI_LUNG])
        if o[1::256].translate(_M_MASCA) != _M_ASTEPTAT:
            m = o[1::256].translate(_M_MASCA)
            gresite = sum(1 for a, b in zip(m, _M_ASTEPTAT) if a != b)
            if gresite >= 3:
                self.rele += 1
                if self.rele >= 2 or gresite > 12:
                    self._pierde()
                    self.poz = p + 1
                    return True
        else:
            self.rele = 0
        self.poz = p + NI_LUNG
        rez = self._decodeaza(o)
        if rez is not None:
            self.st['cadre'] += 1
            iesire.append(rez)
        return True

    def _decodeaza(self, o):
        st = self.st
        semnal_5376 = o[257] & 0x02
        ordine = (14, 5) if semnal_5376 else (5, 14)
        for incercare, par in enumerate(ordine):
            h = harta_na(par)
            b = _B(h.date(o))
            r = citeste_li(b, 0, h.capacitate, st)
            if r is not None and r[2]:
                st['varianta_na'] = h.capacitate
                return r[0], r[1]
            if self.rs and incercare == 0:
                oc = self._rs(o, h)
                if oc is not None:
                    b = _B(h.date(oc))
                    r2 = citeste_li(b, 0, h.capacitate, st)
                    if r2 is not None:
                        st['varianta_na'] = h.capacitate
                        return r2[0], r2[1]
            if r is not None:                      # good header, MST with bad CRC: passed forward
                st['varianta_na'] = h.capacitate
                return r[0], r[1]
        return None

    def _rs(self, o, h):
        st = self.st
        oc = None
        esuate = 0
        for k, get in enumerate(h.randuri):
            cuv = _B(get(o))
            if not any(h.rs.sindroame(cuv)):
                continue
            bun, n = h.rs.corecteaza(cuv)
            if bun is None:
                st['rs_randuri_esuate'] += 1
                esuate += 1
                if esuate >= 6:                      # multiframe lost (missing packets, garbage): no more time wasted
                    break
                continue
            if oc is None:
                oc = bytearray(o)
            for q, a, v in zip(h.indici_randuri[k], cuv, bun):
                if a != v:
                    oc[q] = v
            st['rs_randuri_corectate'] += 1
            st['rs_octeti_corectati'] += n
        return _B(oc) if oc is not None else None


# ---------------------------------------------------------------- ETI(NI)
class DeframerNI(_Deframer):
    """ETI(NI, G.703) or ETI(NI, V.11): alternating FSYNC.
    Frame length is self-determined: fixed N x 192 (6144 first) or variable, when FRPD is missing and frame has only
    SYNC + LIDATA = (FL + 3) x 4 + 4 bytes (then self.len = 0 and length is taken from each frame's FL)."""

    def __init__(self, stare=None, variante=True, lungime=None):
        _Deframer.__init__(self, stare, variante)
        self.lung = lungime
        self.fixa = lungime is not None
        self.urm = None
        self.rele = 0

    @staticmethod
    def _lung_var(w, s):
        """Length of frame without FRPD starting at w[s] (SYNC), from FL."""
        return (((w[s + 6] & 7) << 8 | w[s + 7]) + 3) * 4 + 4

    def _gaseste(self, w):
        n = len(w)
        if self.fixa:
            cand = [self.lung]
        else:
            cand = [NI_LUNG] + [k * 192 for k in range(1, 65) if k != 32] + [0]
        h0 = w.find(FSYNC0, 1)
        h1 = w.find(FSYNC1, 1)
        while h0 != -1 or h1 != -1:                  # the earlier of the two patterns
            if h1 == -1 or (h0 != -1 and h0 < h1):
                h, pat, comp = h0, FSYNC0, FSYNC1
                h0 = w.find(FSYNC0, h0 + 1)
            else:
                h, pat, comp = h1, FSYNC1, FSYNC0
                h1 = w.find(FSYNC1, h1 + 1)
            s = h - 1
            if s + 12 > n:
                break
            for L in cand:
                if L:
                    if s + 2 * L + 4 > n or w[h + L:h + L + 3] != comp or w[h + 2 * L:h + 2 * L + 3] != pat:
                        continue
                    lim = L - 4
                else:                                # without FRPD: frames are linked by FL
                    L1 = self._lung_var(w, s)
                    if s + L1 + 12 > n or w[h + L1:h + L1 + 3] != comp:
                        continue
                    L2 = self._lung_var(w, s + L1)
                    if s + L1 + L2 + 4 > n or w[h + L1 + L2:h + L1 + L2 + 3] != pat:
                        continue
                    lim = L1 - 4
                if citeste_li(w, s + 4, lim, _stare_noua({})) is not None:
                    self.lung = L
                    self.urm = pat
                    self.st['lungime_cadru_ni'] = L if L else 'variabila (fara FRPD)'
                    return s
        return -1

    def _cadru(self, iesire):
        buf = self.buf
        p = self.poz
        L = self.lung
        disp = len(buf) - p
        if L == 0:                                   # lungime variabila
            if disp < 12:
                return False
            L = self._lung_var(buf, p)
        if disp < L:
            return False
        f = _B(buf[p:p + L])
        if f[1:4] == self.urm:
            self.rele = 0
        else:
            self.rele += 1
            if self.rele >= 2 or self.lung == 0:     # at variable length, a wrong FSYNC means unreliable FL
                self._pierde()
                self.poz = p + 1
                if not self.fixa:
                    self.lung = None
                return True
        r = citeste_li(f, 4, L - 4, self.st)
        if r is None and self.lung == 0:
            self._pierde()                           # FL is not guaranteed by CRCh: do not jump on a wrong length
            self.poz = p + 1
            self.lung = None
            return True
        self.urm = FSYNC1 if self.urm == FSYNC0 else FSYNC0
        self.poz = p + L
        if r is not None:
            self.st['cadre'] += 1
            iesire.append((r[0], r[1]))
        return True


# ---------------------------------------------------------------- TS -> sarcina
_CC_MASCA = _B(v & 0x3F for v in range(256))             # afc + cc, without encryption bits
_CC_SIR = _B(0x10 | (i & 15) for i in range(16)) * 64


class SarciniTS(object):
    """Extracts a PID's payload from 188-byte TS packets, or leaves already extracted payloads untouched.

    `umplutura`: bytes skipped after the 4-byte header of each packet: 12 at ts2na12, 0 at ts2na. Negative
    value: data starts before the end of the header (-3 = immediately after 0x47, without real TS header); then PID
    and counter are not read. `pes`:
    'auto' skips a PES header (00 00 01) at packets with PUSI; True requests it; False does not look.

    add() returns a list in order of data chunks (memoryview/bytes) and integers; an
    integer n means "n bytes missing here" (lost packets or with TEI)."""

    def __init__(self, umplutura=0, pid=None, stare=None, pes=False):
        self.u = umplutura
        self.pid = pid
        self.st = _stare_noua(stare)
        self.cc = None
        self.pes = pes
        self.lung_sarcina = 184 - max(umplutura, 0)
        self.rest = b''
        self.mod = None                       # None nehotarat, 'ts', 'sarcina'

    @staticmethod
    def _aliniat(d, n):
        return d[0:n:188].count(0x47) == n // 188

    def adauga(self, d):
        if self.mod == 'sarcina':
            return [d[self.u:]] if self.u > 0 else [d]
        if self.rest:
            d = self.rest + bytes(d)
            self.rest = b''
        if self.mod is None:
            if len(d) < 188 * 3:
                if d[:1] == b'\x47' or not d:
                    self.rest = bytes(d)
                    return []
                n = 0
            else:
                n = len(d) // 188 * 188
            if n and d[0] == 0x47 and self._aliniat(d, n):
                self.mod = 'ts'
            else:
                self.mod = 'sarcina'
                return self.adauga(d)
        n = len(d) // 188 * 188
        if not n:
            self.rest = bytes(d)
            return []
        if d[0] != 0x47 or not self._aliniat(d, n):
            return self._realiniaza(d)
        if n < len(d):
            self.rest = bytes(d[n:])
        mv = memoryview(d)
        u = self.u
        cnt = n // 188
        if u < 0:
            return [mv[i + 4 + u:i + 188] for i in range(0, n, 188)]
        # fast path: same PID, no TEI, no adaptation field, continuous counter, no PES to skip
        if self.cc is not None:
            h1 = mv[1:n:188].tobytes()
            h2 = mv[2:n:188].tobytes()
            start = (self.cc + 1) & 15
            if h1.count(h1[0]) == cnt and not (h1[0] & 0x80) and h2.count(h2[0]) == cnt and \
                    not (self.pes and h1[0] & 0x40) and \
                    (self.pid is None or ((h1[0] & 0x1F) << 8 | h2[0]) == self.pid) and \
                    mv[3:n:188].tobytes().translate(_CC_MASCA) == _CC_SIR[start:start + cnt]:
                self.cc = (start + cnt - 1) & 15
                return [mv[i + 4 + u:i + 188] for i in range(0, n, 188)]
        return self._pachet_cu_pachet(d, mv, n)

    def _realiniaza(self, d):
        """Extra or missing bytes in input: search for 0x47 every 188 again."""
        n = len(d)
        k = 0
        while k + 188 <= n and d[k] == 0x47:
            k += 188
        out = self.adauga(d[:k]) if k else []        # the still-aligned part
        for i in range(k + 1, n):
            if d[i] == 0x47 and (i + 188 >= n or d[i + 188] == 0x47) and (i + 376 >= n or d[i + 376] == 0x47):
                self.st['octeti_aruncati'] += i - k
                self.cc = None
                return out + self.adauga(d[i:])
        self.st['octeti_aruncati'] += n - k
        return out

    def _pachet_cu_pachet(self, d, mv, n):
        out = []
        u = self.u
        pes = self.pes
        for i in range(0, n, 188):
            b1 = d[i + 1]
            pid = ((b1 & 0x1F) << 8) | d[i + 2]
            if pid == 0x1FFF or (self.pid is not None and pid != self.pid):
                continue
            if self.pid is None:
                self.pid = pid                        # first PID seen; a block from sources has a single PID
            b3 = d[i + 3]
            afc = (b3 >> 4) & 3
            cc = b3 & 15
            if b1 & 0x80:                             # TEI: corrupt packet, counted as missing
                self.st['pachete_rele'] += 1
                out.append(self.lung_sarcina)
                if afc & 1:
                    self.cc = cc
                continue
            if not afc & 1:
                continue
            if self.cc is not None:
                if cc == self.cc:                     # duplicate allowed by ISO 13818-1
                    continue
                lipsa = (cc - self.cc - 1) & 15
                if lipsa:
                    self.st['pachete_pierdute'] += lipsa
                    out.append(lipsa * self.lung_sarcina)
            self.cc = cc
            o = i + 4
            if afc & 2:
                o += 1 + d[i + 4]
            if pes and (b1 & 0x40) and o + 9 <= i + 188 and d[o] == 0 and d[o + 1] == 0 and d[o + 2] == 1:
                o += 9 + d[o + 8]
            else:
                o += u
            if o < i + 188:
                out.append(mv[o:i + 188])
        return out


def _din_ts(sarcini_ts, deframer, umplutura, pid, pes=False):
    ts = SarciniTS(umplutura, pid, deframer.st, pes)
    adauga = deframer.adauga
    for bloc in sarcini_ts:
        if not bloc:
            continue
        try:
            bucati = ts.adauga(bloc)
        except (IndexError, ValueError):
            deframer.st['erori'] += 1
            continue
        date = []
        for b in bucati:
            if b.__class__ is int:
                if date:
                    for c in adauga(_GOL.join(date)):
                        yield c
                    date = []
                deframer.pauza(b)
            else:
                date.append(b)
        if date:
            for c in adauga(_GOL.join(date)):
                yield c


# ---------------------------------------------------------------- interface from contract
def cadre_din_ts2na(sarcini_ts, umplutura, stare=None, pid=None, rs=True):
    """ETI(NA, G.704) in TS -> (fic, mst). padding: 12 (ts2na12), 0 (ts2na), -3 (only 0x47 at front)."""
    d = DeframerNA(stare, rs=rs)
    return _din_ts(sarcini_ts, d, umplutura, pid)


def cadre_din_tsniv2ni(sarcini_ts, stare=None, pid=None, umplutura=0, pes='auto'):
    """ETI(NI, V.11) in TS -> (fic, mst). Frame length (N x 192) is self-determined.

    Some streams listed as "NI in TS" actually carry ETI(LI) frames without ERR/FSYNC, one per PUSI unit (proven
    on 39E 12241,5 H, PID 0x3F2). First packets are tried this way; if at least 3 frames with good header
    CRC come out, the stream runs on UnitatiLI, otherwise on the NI deframer, with the same initial packets."""
    st = _stare_noua(stare)
    it = iter(sarcini_ts)
    primele = []
    proba = UnitatiLI(pid, {})
    n = 0
    cadre_li = 0
    for bloc in it:
        if not bloc:
            continue
        primele.append(bloc)
        n += len(bloc)
        try:
            cadre_li += len(proba.adauga(bloc))
        except (IndexError, ValueError, struct.error):
            cadre_li = 0
            break
        if cadre_li >= 3 or n >= _PROBA_LI_OCTETI or proba.mod == 'sarcina':
            break
    if cadre_li >= 3:
        st['forma'] = 'ETI(LI) pe unitati PUSI'
        u = UnitatiLI(pid, st)
        for bloc in primele:
            for c in u.adauga(bloc):
                yield c
        for bloc in it:
            if bloc:
                for c in u.adauga(bloc):
                    yield c
        return
    st['forma'] = 'ETI(NI)'

    def tot():
        for b in primele:
            yield b
        for b in it:
            yield b
    for c in _din_ts(tot(), DeframerNI(st), umplutura, pid, pes):
        yield c


_PROBA_LI_OCTETI = 188 * 400                 # ~1.5 s at ERT bitrate (16 packets per frame: 25 possible frames)


class UnitatiLI(object):
    """TS packets -> ETI(LI) frames (ETS 300 799: FC, STC, EOH, MST, EOF, TIST, without ERR and FSYNC), one per unit.
    The packet with PUSI has pointer_field; the frame starts after it and lasts until the beginning of the next unit, and
    what is after the length in FL is padding (0xFF). FL is trusted only with a good header CRC (citeste_li). A
    unit with missing packets (counter), TEI or impossible pointer is discarded entirely. No bit loops: one
    iteration per packet and slices."""
    MAX_UNITATE = 2 * NI_LUNG

    def __init__(self, pid=None, stare=None):
        self.pid = pid
        self.st = _stare_noua(stare)
        self.buf = None
        self.cc = None
        self.rest = b''
        self.mod = None                          # None, 'ts' or 'payload' (input is not TS: form does not apply)

    def adauga(self, d):
        out = []
        if self.mod == 'sarcina' or not d:
            return out
        if self.rest:
            d = self.rest + _B(d)
            self.rest = b''
        elif not isinstance(d, _INDEXABIL):
            d = _B(d)
        n = len(d)
        st = self.st
        i = 0
        if d[0] == 0x47 and self.pid is not None and n >= 188 and self._rapid(d, n, out):
            return out
        if d[0] != 0x47:
            i = _gaseste_188(d, 0)
            if i < 0:
                if self.mod is None and n >= 188 * 3:
                    self.mod = 'sarcina'
                else:
                    self.rest = bytes(d[-187:])
                return out
            st['octeti_aruncati'] += i
            self.buf = None
        while i + 188 <= n:
            if d[i] != 0x47:
                j = _gaseste_188(d, i + 1)
                if j < 0:
                    self.rest = bytes(d[max(i + 1, n - 187):])
                    st['octeti_aruncati'] += n - i - len(self.rest)
                    self.buf = None
                    return out
                st['octeti_aruncati'] += j - i
                self.buf = None
                self.cc = None
                i = j
                continue
            self.mod = 'ts'
            b1 = d[i + 1]
            pid = ((b1 & 0x1F) << 8) | d[i + 2]
            if pid == 0x1FFF or (self.pid is not None and pid != self.pid):
                i += 188
                continue
            if self.pid is None:
                if not b1 & 0x40:                # no PID given, learned from the first packet with PUSI
                    i += 188
                    continue
                self.pid = pid
            b3 = d[i + 3]
            afc = (b3 >> 4) & 3
            cc = b3 & 15
            if b1 & 0x80:
                st['pachete_rele'] += 1
                self.buf = None
                self.cc = cc
                i += 188
                continue
            if not afc & 1:
                i += 188
                continue
            if self.cc is not None:
                if cc == self.cc:                # duplicate allowed by ISO 13818-1
                    i += 188
                    continue
                lipsa = (cc - self.cc - 1) & 15
                if lipsa:
                    st['pachete_pierdute'] += lipsa
                    self.buf = None
            self.cc = cc
            o = i + 4
            if afc & 2:
                o += 1 + d[i + 4]
            capat = i + 188
            if o >= capat:
                i += 188
                continue
            if b1 & 0x40:
                inceput = o + 1 + d[o]
                if inceput > capat:
                    st['erori'] += 1
                    self.buf = None
                    i += 188
                    continue
                if self.buf is not None:
                    self.buf += d[o + 1:inceput]
                    self._termina(out)
                self.buf = bytearray(d[inceput:capat])
            elif self.buf is not None:
                self.buf += d[o:capat]
                if len(self.buf) > self.MAX_UNITATE:
                    st['lungime_rea'] += 1
                    self.buf = None
            i += 188
        if i < n:
            self.rest = bytes(d[i:])
        return out

    def _rapid(self, d, n, out):
        """The whole block at once, without a packet loop, when it is clean: all syncs back in place, and the PID's packets
        have only payload (no adaptation field), without TEI and with a continuous counter. Packets of other PIDs are removed
        from the block (as in the loop, where they are skipped without effect), payloads are joined by deletions from 188
        in 188 (in C), and the packet is worked on only at unit starts (PUSI). Anything else: False, without any state
        change, and the block goes to the usual loop. The result is the same as the loop's."""
        cnt = n // 188
        m = cnt * 188
        pid = self.pid
        if pid == 0x1FFF or cnt > 1000 or d[0:m:188].count(_G) != cnt:
            return False
        t1 = d[1:m:188].translate(_tabel_pid_sus(pid >> 8))
        t2 = d[2:m:188].translate(_tabel_egal(pid & 0xFF))
        masca = _in_octeti(_din_octeti(t1, 'big') & _din_octeti(t2, 'big'), cnt, 'big')
        if masca.find(b'\x00') < 0:
            T = d[:m]
        else:
            parti = []
            k = masca.find(b'\x01')
            while k >= 0:
                e = masca.find(b'\x00', k)
                if e < 0:
                    e = cnt
                parti.append(d[k * 188:e * 188])
                k = masca.find(b'\x01', e)
            T = _GOL.join(parti)
        tcnt = len(T) // 188
        if tcnt:
            h1 = T[1::188]
            h3 = T[3::188]
            if max(h1) & 0x80:                               # TEI
                return False
            start = (h3[0] if self.cc is None else self.cc + 1) & 15
            if h3.translate(_CC_MASCA) != _CC_SIR[start:start + tcnt]:
                return False
        self.mod = 'ts'
        if tcnt:
            st = self.st
            buf = self.buf
            pusi = h1.translate(_BIT_PUSI)
            k = 0
            p = pusi.find(b'\x01')
            while p >= 0:
                if p > k and buf is not None:
                    buf += _sarcini_188(T, k, p)
                    if len(buf) > self.MAX_UNITATE:
                        st['lungime_rea'] += 1
                        buf = None
                o = p * 188 + 4
                capat = o + 184
                inceput = o + 1 + T[o]
                if inceput > capat:
                    st['erori'] += 1
                    buf = None
                else:
                    if buf is not None:
                        buf += T[o + 1:inceput]
                        self.buf = buf
                        self._termina(out)
                    buf = bytearray(T[inceput:capat])
                k = p + 1
                p = pusi.find(b'\x01', k)
            if k < tcnt and buf is not None:
                buf += _sarcini_188(T, k, tcnt)
                if len(buf) > self.MAX_UNITATE:
                    st['lungime_rea'] += 1
                    buf = None
            self.buf = buf
            self.cc = h3[-1] & 15
        if m < n:
            self.rest = bytes(d[m:])
        return True

    def _termina(self, out):
        b = self.buf
        self.buf = None
        if len(b) < 20:
            return
        r = citeste_li(b, 0, len(b), self.st)
        if r is not None:
            self.st['cadre'] += 1
            out.append((r[0], r[1]))


_BIT_PUSI = _B(1 if v & 0x40 else 0 for v in range(256))
_TABELE_PID = {}


def _tabel_pid_sus(sus):
    """Byte 1 of the header: 1 if the upper PID bits are `sus` (TEI and PUSI do not matter here), otherwise 0."""
    t = _TABELE_PID.get(('s', sus))
    if t is None:
        t = _TABELE_PID[('s', sus)] = _B(1 if (v & 0x1F) == sus else 0 for v in range(256))
    return t


def _tabel_egal(jos):
    t = _TABELE_PID.get(('j', jos))
    if t is None:
        t = _TABELE_PID[('j', jos)] = _B(1 if v == jos else 0 for v in range(256))
    return t


def _sarcini_188(T, a, b):
    """Payloads of packets a..b-1 (no adaptation field) concatenated: the 4 header bytes are deleted from each packet."""
    s = bytearray(memoryview(T)[a * 188:b * 188])
    del s[0::188]
    del s[0::187]
    del s[0::186]
    del s[0::185]
    return s


def _gaseste_188(d, de_la):
    """First 0x47 followed by 0x47 at +188 and +376 (as much as is visible from the chunk)."""
    n = len(d)
    i = d.find(b'\x47', de_la)
    while i != -1 and i + 188 <= n:
        if d[i + 188 if i + 188 < n else i] == 0x47 and (i + 376 >= n or d[i + 376] == 0x47):
            return i
        i = d.find(b'\x47', i + 1)
    return -1


def cadre_din_ts_li(sarcini_ts, stare=None, pid=None):
    """ETI(LI) on PUSI units in TS -> (fic, mst). Form found on ERT DAB (39E 12241,5 H, PID 0x3F2)."""
    u = UnitatiLI(pid, stare)
    for bloc in sarcini_ts:
        if bloc:
            for c in u.adauga(bloc):
                yield c


def cadre_din_eti_ni(cadre_6144, stare=None):
    """ETI(NI) raw (arbitrary chunks, usually 6144-byte frames) -> (fic, mst)."""
    d = DeframerNI(stare)
    for bloc in cadre_6144:
        if bloc:
            for c in d.adauga(bloc):
                yield c


# ---------------------------------------------------------------- Python 2.7
if _PY2:
    # memoryview with stride does not exist on 2.7 (NotImplementedError) and neither does bytearray.count(int): the two methods
    # below do the same thing as on Python 3, with bytearray slices (a copy on the header, not on the byte).
    def _aliniat_2(d, n):
        return d[0:n:188].count(b'\x47') == n // 188

    def _sarcini_adauga_2(self, d):
        if self.mod == 'sarcina':
            return [d[self.u:]] if self.u > 0 else [d]
        if self.rest:
            d = self.rest + bytearray(d)
            self.rest = b''
        elif type(d) is not bytearray:
            d = bytearray(d)
        if self.mod is None:
            if len(d) < 188 * 3:
                if d[:1] == b'\x47' or not d:
                    self.rest = bytes(d)
                    return []
                n = 0
            else:
                n = len(d) // 188 * 188
            if n and d[0] == 0x47 and self._aliniat(d, n):
                self.mod = 'ts'
            else:
                self.mod = 'sarcina'
                return self.adauga(d)
        n = len(d) // 188 * 188
        if not n:
            self.rest = bytes(d)
            return []
        if d[0] != 0x47 or not self._aliniat(d, n):
            return self._realiniaza(d)
        if n < len(d):
            self.rest = bytes(d[n:])
        u = self.u
        cnt = n // 188
        if u < 0:
            return [d[i + 4 + u:i + 188] for i in range(0, n, 188)]
        if self.cc is not None:
            h1 = d[1:n:188]
            h2 = d[2:n:188]
            start = (self.cc + 1) & 15
            if h1.count(h1[0:1]) == cnt and not (h1[0] & 0x80) and h2.count(h2[0:1]) == cnt and \
                    not (self.pes and h1[0] & 0x40) and \
                    (self.pid is None or ((h1[0] & 0x1F) << 8 | h2[0]) == self.pid) and \
                    d[3:n:188].translate(_CC_MASCA) == _CC_SIR[start:start + cnt]:
                self.cc = (start + cnt - 1) & 15
                return [d[i + 4 + u:i + 188] for i in range(0, n, 188)]
        return self._pachet_cu_pachet(d, d, n)

    SarciniTS._aliniat = staticmethod(_aliniat_2)
    SarciniTS.adauga = _sarcini_adauga_2
