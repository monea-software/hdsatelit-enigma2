# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HdsOarbaVuplus.py: blind scan on Vu+ Solo SE (AVL6211 tuner), via the closed-source manufacturer program
vuplus_6211_blindscan (vuplus-blindscan-dvbs-utils package from the plugin feed, taken UNMODIFIED, with Satco's consent).

Written from scratch. The file runs as a separate program (python3 HdsOarbaVuplus.py ...), started by HdsCautareOarba instead of
hds-blindscan (which only works on HiSilicon boards), with the SAME arguments and writes the SAME protocol (STARTED, PASS, TP,
PROGRESS, DONE, STOPPED, ERROR), so the screen, web page and probes remain as they are now.

Programul Vu+ cauta pe o singura banda si polarizare la o chemare, prin legatura i2c cu demodulatorul; tensiunea si tonul
LNB-ului le pune cine tine tunerul deschis (asa face si pluginul Blindscan din sursele GPL enigma2 (OE-Alliance), commitul 6b8de23:
acordeaza tunerul pe banda si polarizarea trecerii, apoi porneste programul). Aici: pentru fiecare trecere, frontend-ul DVB al
tunerului e tinut deschis, cu tensiunea (13 V vertical, 18 V orizontal) si tonul de 22 kHz ale trecerii (FE_SET_VOLTAGE,
FE_SET_TONE), apoi:
    vuplus_6211_blindscan <IF start MHz> <IF stop MHz> <rata min MSym/s> <rata max MSym/s> <pol 0=H 1=V> <ton 0|1> <slot> <i2c>
Randurile lui de gasit: „OK <POLARIZARE> <frecventa kHz> <rata Sym/s> <DVB-S|DVB-S2> <inversiune> <pilot> <FEC> <modulatie>
<rolloff> ...”, cu frecventa socotita pe un LNB universal (9750 / 10600 MHz). Ca nu misca antena si nu trimite DiSEqC, ca si
hds-blindscan: cauta pe unde stau antena si comutatorul.

On satellite FBC inputs --standard uses Linux DVBv5 only. It requires a fresh lock and coherent readback
on the selected physical input. The time limit preserves partial results.

Nothing from enigma2 is imported (the program runs outside the interface); PC probes provide the Vu+ program and the fake frontend."""
from __future__ import absolute_import, print_function

import os
import json
import queue
import signal
import subprocess
import sys
import threading
import time

# DVB ioctls (linux/dvb/frontend.h): _IO('o', 66) and _IO('o', 67). _IO sets the "no data" direction bits: 0 on ARM and x86, but 1
# << 29 on MIPS (asm/ioctl.h: _IOC_NONE 1, _IOC_DIRSHIFT 29); Solo SE is MIPS, so the numbers depend on the processor.
FE_SET_TONE_BAZA = 0x6f42
FE_SET_VOLTAGE_BAZA = 0x6f43


def ioctl_nr(baza, masina):
    """The _IO ioctl number for the given processor (os.uname().machine: 'mips', 'armv7l', 'x86_64' ...)."""
    return baza | (1 << 29) if (masina or '').startswith('mips') else baza


def _masina():
    try:
        return os.uname().machine
    except AttributeError:   # Windows (PC probes)
        return ''


FE_SET_TONE = ioctl_nr(FE_SET_TONE_BAZA, _masina())
FE_SET_VOLTAGE = ioctl_nr(FE_SET_VOLTAGE_BAZA, _masina())
SEC_VOLTAGE_13, SEC_VOLTAGE_18 = 0, 1
SEC_TONE_ON, SEC_TONE_OFF = 0, 1

LO_UNIVERSAL_KHZ = (9750000, 10600000)        # low / high band, how the Vu+ program calculates the frequency
RATA_MAX_MSYM = 45
ASTEPTARE_FRONTEND_S = 15                      # enigma2 closes the frontend ~3 s after stopping the channel
PAUZA_LNB_S = 0.5                              # LNB and switch are set by voltage / tone
NIM_SOCKETS = '/proc/bus/nim_sockets'
# chip name from /proc/bus/nim_sockets -> Vu+ program (like _supportNimType of the OE-Alliance Blindscan plugin)
PROGRAME = {'AVL6211': 'vuplus_6211_blindscan', 'AVL6222': 'vuplus_6222_blindscan', 'AVL1208': 'vuplus_blindscan'}
# slot i2c link when nim_sockets does not state it (Blindscan plugin table for tuners that are not AVL6222)
I2C_IMPLICIT = {0: 2, 1: 3, 2: 1, 3: 0}

_OPRIRE = []


def _iesire(rand):
    sys.stdout.write(rand + '\n')
    sys.stdout.flush()


def tuner_din_nim_sockets(text, slot):
    """(chip, i2c) of the slot from the content of /proc/bus/nim_sockets; i2c None when not written there."""
    cip, i2c, sno = '', None, None
    gasit = {}
    for rand in (text or '').splitlines():
        rand = rand.strip()
        if rand.startswith('NIM Socket'):
            try:
                sno = int(rand.split()[2].rstrip(':'))
            except (IndexError, ValueError):
                sno = None
            cip, i2c = '', None
        elif sno is not None and rand.startswith('Name:'):
            # „Name: Vuplus DVB-S NIM(AVL6211)” -> AVL6211
            if '(' in rand and rand.endswith(')'):
                cip = rand[rand.rindex('(') + 1:-1].strip()
            gasit[sno] = (cip, gasit.get(sno, ('', None))[1])
        elif sno is not None and rand.startswith('I2C_Device:'):
            try:
                i2c = int(rand.split()[1])
            except (IndexError, ValueError):
                i2c = None
            gasit[sno] = (gasit.get(sno, ('', None))[0], i2c)
    return gasit.get(int(slot), ('', None))


# Match both the NIM label and the shorter FE_GET_INFO name.
CIPURI_FBC = ('45208', '45308X', '45308', '7376')


def cip_fbc(nume):
    import re
    match = re.search(r'\b(?:BCM)?(' + '|'.join(CIPURI_FBC) + r')\b', nume.upper())
    return match.group(1) if match else None


def program_pentru(slot, nim_sockets=NIM_SOCKETS, dosar='/usr/bin'):
    """{'program': path, 'i2c': n, 'chip': name} for the tuner in the slot, or None when the chip does not have a Vu+ program."""
    try:
        with open(nim_sockets) as f:
            text = f.read()
    except (IOError, OSError):
        return None
    cip, i2c = tuner_din_nim_sockets(text, slot)
    # An AVL chip can exist on another platform as well, with a different API. The full name confirms the contract manufacturer.
    ales, nume_complet = False, ''
    for rand in text.splitlines():
        rand = rand.strip()
        if rand.startswith('NIM Socket'):
            try:
                ales = int(rand.split()[2].rstrip(':')) == int(slot)
            except (IndexError, ValueError):
                ales = False
        elif ales and rand.startswith('Name:'):
            nume_complet = rand.split(':', 1)[1].strip()
    # Generic satellite labels can use DVBv5, never a vendor-specific utility.
    vuplus = nume_complet.lower().startswith('vuplus ')
    if (nume_complet.upper().startswith(('VUPLUS DVB-S', 'DVB-S'))
            and 'FBC' in cip.upper().split() and cip_fbc(cip)):
        # The physical DVB frontend is independent of the slot and the I2C bus.
        sectiune = None
        for rand in text.splitlines():
            rand = rand.strip()
            if rand.startswith('NIM Socket'):
                try:
                    sectiune = int(rand.split()[2].rstrip(':'))
                except (ValueError, IndexError):
                    sectiune = None
            elif sectiune == int(slot) and rand.startswith('Frontend_Device:'):
                try:
                    fe = int(rand.split(':', 1)[1])
                    if 0 <= fe < 256:
                        return {'standard': True, 'frontend': '/dev/dvb/adapter0/frontend%d' % fe,
                                'i2c': i2c, 'cip': cip}
                except ValueError:
                    pass
        return None
    if not vuplus:
        return None
    nume = PROGRAME.get(cip)
    if not nume:
        return None
    if i2c is None:
        i2c = I2C_IMPLICIT.get(int(slot), -1)
    rez = {'program': os.path.join(dosar, nume), 'i2c': int(i2c), 'cip': cip}
    sectiune = None
    for rand in text.splitlines():
        rand = rand.strip()
        if rand.startswith('NIM Socket'):
            try:
                sectiune = int(rand.split()[2].rstrip(':'))
            except (ValueError, IndexError):
                sectiune = None
        elif sectiune == int(slot) and rand.startswith('Frontend_Device:'):
            try:
                fe = int(rand.split(':', 1)[1])
                if 0 <= fe < 256:
                    rez['frontend'] = '/dev/dvb/adapter0/frontend%d' % fe
            except ValueError:
                pass
    return rez


def citeste_ok(rand):
    """An "OK ..." row of the Vu+ program -> (pol 'H'|'V'|'L'|'R', frequency kHz, rate Sym/s, system 0|1), otherwise None."""
    p = (rand or '').split()
    if len(p) < 6 or p[0] != 'OK':
        return None
    pol = {'HORIZONTAL': 'H', 'VERTICAL': 'V', 'CIRCULARLEFT': 'L', 'CIRCULARRIGHT': 'R'}.get(p[1])
    if pol is None:
        return None
    try:
        frecventa, rata = int(p[2]), int(p[3])
    except ValueError:
        return None
    if frecventa <= 0 or rata <= 0:
        return None
    return pol, frecventa, rata, (1 if p[4].startswith('DVB-S2') else 0)


def real_din_if(if_khz, lo_khz):
    """Satellite frequency from intermediate frequency (C-band: oscillator is above; same calculation as HdsCautareOarba)."""
    return lo_khz - if_khz if lo_khz < 7500000 else lo_khz + if_khz


def tp_din_ok(ok, ton, lo_khz, if_start, if_stop, pol_ceruta=None):
    """Our row "TP <real frequency kHz> <rate kSym/s> <system> <pol> <IF kHz> <quality>" or None outside the pass."""
    pol, frecventa, rata, sistem = ok
    if pol_ceruta is not None and pol != pol_ceruta:
        return None
    if_khz = abs(frecventa - LO_UNIVERSAL_KHZ[1 if ton else 0])
    if not (if_start - 5000 <= if_khz <= if_stop + 5000):
        return None
    return 'TP %d %d %d %s %d 0' % (real_din_if(if_khz, lo_khz), rata // 1000, sistem, pol, if_khz)


def lo_trecere_khz(a, pol, ton):
    """LOF after H/V only at explicit marking; tone keeps the vendor program contract."""
    if a.get('lo_polarizare'):
        if pol not in (('H', 'V', 'L', 'R') if a.get('lo_polarizare') == 2 else ('H', 'V')):
            raise ValueError('polarizare')
        return a['lo_jos' if pol in ('V', 'R') else 'lo_sus'] * 1000
    return (a['lo_sus'] if ton else a['lo_jos']) * 1000


def argumente(argv):
    a = {'tuner': 0, 'lo_jos': 9750, 'lo_sus': 10600, 'timp_max': 1500, 'treceri': [], 'program': '', 'i2c': -1,
         'rata_min': 1, 'frontend': None, 'standard': 0, 'rate': [], 'cunoscute': [], 'comutare': None}
    i = 0
    while i < len(argv):
        k = argv[i]
        v = argv[i + 1] if i + 1 < len(argv) else ''
        if k == '--trecere':
            pol, ton, start, stop = v.split(',')
            a['treceri'].append((pol, int(ton), int(start), int(stop)))
        elif k in ('--tuner', '--lo-jos', '--lo-sus', '--lo-polarizare', '--lo-circular', '--timp-max', '--i2c', '--rata-min', '--rata-max', '--pas-khz', '--standard'):
            a[k[2:].replace('-', '_')] = int(v)
        elif k == '--rate':
            a['rate'] = [int(x) for x in v.split(',')]
        elif k == '--cunoscut':
            f, r, pol = v.split(',')
            a['cunoscute'].append((int(f), int(r), pol))
        elif k == '--comutare':
            a['comutare'] = json.loads(v)
        elif k in ('--program', '--frontend'):
            a[k[2:]] = v
        else:
            raise ValueError(k)
        i += 2
    if a.get('lo_polarizare', 0) not in (0, 1):
        raise ValueError('lo-polarizare')
    if a.get('lo_circular'):
        if a['lo_circular'] != 1:
            raise ValueError('lo-circular')
        a['lo_polarizare'] = 2
    if a.get('lo_polarizare'):
        if not (0 < a['lo_jos'] < 30000 and 0 < a['lo_sus'] < 30000):
            raise ValueError('lo-polarizare')
        if (a['lo_jos'] < 7500) != (a['lo_sus'] < 7500):
            raise ValueError('lo-amestecat')
        for pol, ton, start, stop in a['treceri']:
            if pol not in (('H', 'V', 'L', 'R') if a.get('lo_polarizare') == 2 else ('H', 'V')) or ton not in (0, 1) or not 950000 <= start < stop <= 2150000:
                raise ValueError('trecere')
    return a


def deschide_frontend(cale, termen_s=ASTEPTARE_FRONTEND_S, dormi=time.sleep):
    """Frontend descriptor, waiting for enigma2 to release it; None if it remains busy."""
    sfarsit = time.time() + termen_s
    while True:
        try:
            return os.open(cale, os.O_RDWR | getattr(os, 'O_NONBLOCK', 0))
        except OSError:
            if time.time() >= sfarsit or _OPRIRE:
                return None
            dormi(0.5)


def lnb(fd, pol, ton):
    """Pass voltage and tone. On the fake frontend of the probes (a regular file) the ioctl fails: it moves on."""
    try:
        import fcntl
        fcntl.ioctl(fd, FE_SET_VOLTAGE, SEC_VOLTAGE_13 if pol in ('V', 'R') else SEC_VOLTAGE_18)
        fcntl.ioctl(fd, FE_SET_TONE, SEC_TONE_ON if ton else SEC_TONE_OFF)
    except (IOError, OSError, ImportError) as e:
        _iesire('JURNAL lnb %s' % getattr(e, 'errno', ''))


# Exact rates, without the assumption that the driver catches a requested rate 3% lower.
RATE_STANDARD = (30000, 27500, 22000, 29900, 29500, 29700, 23000, 23500, 25000, 27000,
                 20000, 24500, 26000, 28000, 30500, 31000, 32000, 33000, 34000, 45000,
                 14400, 10000, 7200, 6111, 5000, 4800, 3600, 2000, 1000)
MAX_ACORDARI_STANDARD = 20000
ASTEPTARE_STANDARD_S = 0.65


def rate_standard(trepte):
    return RATE_STANDARD[:{1: 3, 2: 10}.get(int(trepte), len(RATE_STANDARD))]


def structuri_dvb():
    """Linux DVBv5 ABI, local structures for ioctl. FBC45208 is ARM; the PC uses the same native ABI."""
    import ctypes as C

    class Info(C.Structure):
        _fields_ = [('name', C.c_char * 128), ('tip', C.c_uint32), ('fmin', C.c_uint32),
                    ('fmax', C.c_uint32), ('pas', C.c_uint32), ('toleranta', C.c_uint32),
                    ('rmin', C.c_uint32), ('rmax', C.c_uint32), ('rtol', C.c_uint32),
                    ('delay', C.c_uint32), ('caps', C.c_uint32)]

    class Buffer(C.Structure):
        _fields_ = [('data', C.c_uint8 * 32), ('len', C.c_uint32), ('reserved', C.c_uint32 * 3), ('ptr', C.c_void_p)]

    class Value(C.Union):
        _fields_ = [('data', C.c_uint32), ('buffer', Buffer)]

    class Property(C.Structure):
        _pack_ = 1
        _fields_ = [('cmd', C.c_uint32), ('reserved', C.c_uint32 * 3), ('u', Value), ('result', C.c_int32)]

    class Properties(C.Structure):
        _fields_ = [('num', C.c_uint32), ('props', C.POINTER(Property))]

    mips = _masina().startswith('mips')
    return {'info': Info, 'property': Property, 'properties': Properties,
            'set': (0x80006f52 if mips else 0x40006f52) | (C.sizeof(Properties) << 16),
            'get': (0x40006f53 if mips else 0x80006f53) | (C.sizeof(Properties) << 16)}


class FrontendStandard(object):
    """Only public Linux API: S/QPSK, S2/QPSK, S2/8PSK tuning and readback after FE_HAS_LOCK.

    Does not send motor commands. Does not change FBC topology. The physical input is chosen by the parent.
    """
    def __init__(self, cale, numai_citire=False):
        self._abi()
        self.fd = os.open(cale, (os.O_RDONLY if numai_citire else os.O_RDWR) | os.O_NONBLOCK)

    def _abi(self):
        import ctypes as C
        if os.name == 'nt':
            raise OSError('API-ul DVB este disponibil pe Linux')
        self.C = C
        self.s = structuri_dvb()
        self.libc = C.CDLL(None, use_errno=True)
        self.libc.ioctl.restype = C.c_int

    @classmethod
    def din_descriptor(cls, fd):
        fe = cls.__new__(cls)
        fe._abi()
        fe.fd = fd
        return fe

    def _io(self, nr, data):
        C = self.C
        arg = C.c_ulong(data) if isinstance(data, int) else C.byref(data)
        if self.libc.ioctl(C.c_int(self.fd), C.c_ulong(nr), arg) < 0:
            err = C.get_errno()
            raise OSError(err, os.strerror(err))

    def proprietati(self, valori, scrie=False):
        p = (self.s['property'] * len(valori))()
        for item, (cmd, value) in zip(p, valori):
            item.cmd, item.u.data = cmd, value
        ps = self.s['properties'](len(p), p)
        self._io(self.s['set' if scrie else 'get'], ps)
        if any(item.result < 0 for item in p):
            raise OSError('dvb-proprietati')
        return p

    def capabilitati(self):
        info = self.s['info']()
        self._io(0x80006f3d | (self.C.sizeof(info) << 16), info)
        sisteme = self.proprietati([(44, 0)])[0].u.buffer  # DTV_ENUM_DELSYS
        return {'nume': info.name.decode('ascii', 'replace'), 'sisteme': list(sisteme.data[:min(sisteme.len, 32)]),
                'rata_min': info.rmin, 'rata_max': info.rmax}

    def stare_lnb(self):
        p = self.proprietati([(10, 0), (11, 0)])  # DTV_VOLTAGE, DTV_TONE
        voltage, tone = p[0].u.data, p[1].u.data
        if voltage not in (0, 1, 2) or tone not in (0, 1):
            raise OSError('lnb-stare')
        return voltage, tone

    def pune_lnb(self, voltage, tone):
        self._io(FE_SET_TONE, SEC_TONE_OFF)
        self._io(FE_SET_VOLTAGE, voltage)
        self._io(FE_SET_TONE, tone)

    def acordeaza(self, frecventa, rata, sistem, modulatie):
        self._cerut, self._eveniment_nou = (frecventa, rata), False
        for _nr in range(64):
            if self._eveniment() is None:
                break
        self.proprietati([(2, 0), (17, sistem), (3, frecventa), (8, rata), (4, modulatie),
                          (9, 9), (6, 2), (13, 3), (12, 2), (1, 0)], True)

    def _eveniment(self):
        # dvb_frontend_event: status32 + dvb_frontend_parameters36; frequency/rate are in the tuning request.
        ev = (self.C.c_uint32 * 10)()
        try:
            self._io(0x80286f4e, ev)
        except OSError as e:
            if e.errno == 75:        # EOVERFLOW clears the flag, but does not consume old events.
                return ev           # empty event: limited loop continues draining
            if e.errno == 11:        # EAGAIN: queue is empty
                return None
            raise
        return ev

    def comuta(self, date, pol, ton, prima, dormi):
        """DiSEqC1.0/1.1 switch, without motor instructions. Existing SEC contract of the common backend."""
        date = date or {}
        pauze = {'intre-comenzi': 120, 'dupa-comanda': 50, 'dupa-toneburst': 50, 'inainte-secventa': 70,
                 'dupa-tensiune': 20, 'dupa-alimentare': 200, 'dupa-reset': 50, 'dupa-pornire': 150,
                 'dupa-ton-oprit': 25, 'dupa-ton': 10}
        for k, v in (date.get('pauze') or {}).items():
            if k in pauze and type(v) is int and 0 <= v <= 9999:
                pauze[k] = v

        def asteapta(k):
            if _OPRIRE:
                raise InterruptedError()
            dormi(pauze[k] / 1000.0)

        def trimite(octeti):
            if _OPRIRE:
                raise InterruptedError()
            mesaj = (self.C.c_uint8 * 7)(*(list(octeti) + [0] * (6 - len(octeti)) + [len(octeti)]))
            self._io(0x40076f3f, mesaj)

        self._io(FE_SET_TONE, SEC_TONE_OFF)
        asteapta('dupa-ton-oprit')
        self._io(FE_SET_VOLTAGE, SEC_VOLTAGE_13 if pol in ('V', 'R') else SEC_VOLTAGE_18)
        asteapta('dupa-alimentare' if prima else 'dupa-tensiune')
        comenzi = {}
        port = date.get('port')
        if port in (0, 1, 2, 3):
            comenzi['c'] = (0x38, 0xf0 | (int(port) << 2) | (0 if pol in ('V', 'R') else 2) | ton)
        elif isinstance(date.get('octet'), int) and 0xf0 <= date['octet'] <= 0xff:
            comenzi['c'] = (0x38, date['octet'])
        if isinstance(date.get('necomis'), int) and 0xf0 <= date['necomis'] <= 0xff:
            comenzi['u'] = (0x39, date['necomis'])
        if prima and comenzi:
            trimite([0xe0, 0, 0]); asteapta('dupa-reset')
            trimite([0xe0, 0, 3]); asteapta('dupa-pornire')
        ordine = date.get('ordine', 'ct')
        if ordine not in ('ct', 'tc', 'cut', 'tcu', 'uct', 'tuc'):
            raise ValueError('diseqc-ordine')
        repetari = date.get('repetari', 0)
        if repetari not in (0, 1, 2, 3):
            raise ValueError('diseqc-repetari')
        for secventa in range(2 if date.get('secventa_dubla') else 1):
            for litera in ordine:
                if litera == 't' and date.get('toneburst') in ('A', 'B'):
                    self._io(0x6f41, int(date['toneburst'] == 'B'))
                    asteapta('dupa-toneburst')
                elif litera in comenzi:
                    # Committed/uncommitted frames alternate; only the first letter executes the group.
                    if litera != next(x for x in ordine if x in comenzi):
                        continue
                    grup = [comenzi[x] for x in ordine if x in comenzi]
                    for n in range(1 << repetari):
                        for k, (cmd, value) in enumerate(grup):
                            trimite([0xe0 if n == 0 else 0xe1, 0x10, cmd, value])
                            asteapta('dupa-comanda' if n == (1 << repetari) - 1 and k == len(grup) - 1 else 'intre-comenzi')
            if secventa == 0 and date.get('secventa_dubla'):
                asteapta('inainte-secventa')
        self._io(FE_SET_TONE, SEC_TONE_ON if ton else SEC_TONE_OFF)
        asteapta('dupa-ton')

    def blocat(self):
        for _nr in range(64):
            ev = self._eveniment()
            if ev is None:
                break
            if (ev[0] & 16 and abs(ev[1] - self._cerut[0]) <= 2000
                    and abs(ev[3] - self._cerut[1]) <= max(1000, self._cerut[1] // 100)):
                self._eveniment_nou = True
        status = self.C.c_uint32()
        self._io(0x80046f45, status)
        return self._eveniment_nou and bool(status.value & 16)

    def parametri(self):
        p = self.proprietati([(3, 0), (8, 0), (17, 0), (4, 0), (9, 0), (6, 0), (13, 0), (12, 0)])
        return dict(zip(('frecventa', 'rata', 'sistem', 'modulatie', 'fec', 'inversiune', 'rolloff', 'pilot'),
                        [x.u.data for x in p]))

    def inchide(self):
        os.close(self.fd)


def capabil_standard(date):
    return (cip_fbc(date.get('nume', '')) is not None and all(s in date.get('sisteme', []) for s in (5, 6))
            and 0 < date.get('rata_min', 0) <= date.get('rata_max', 0))


def verifica_standard(cale, frontend=FrontendStandard):
    """Read-only probe, before stopping the channel or rotating. No tuning or LNB writing."""
    fe = None
    try:
        fe = frontend(cale, numai_citire=True)
        return '' if capabil_standard(fe.capabilitati()) else 'placa-necunoscuta'
    except (OSError, ValueError):
        return 'frontend-ocupat'
    finally:
        if fe is not None:
            fe.inchide()


def plan_standard(a, rate):
    """All inputs receive references and the wide grid first. Then we fill the gaps, with a common time limit.

    Wide grid does not assume a capture range. Refinements are necessary for carriers between steps.
    """
    treceri = a['treceri']
    for nr, t in enumerate(treceri, 1):
        pol, ton, start, stop = t
        lo = lo_trecere_khz(a, pol, ton)
        cun = [(abs(f - lo), r) for f, r, p in a.get('cunoscute', [])[:4096]
               if p == pol and start <= abs(f - lo) <= stop and 100 <= r <= a.get('rata_max',45000)]
        if cun:
            yield nr, t, cun
    for grup in range(0, len(rate), 3):
        for pas in ((a['pas_khz'],) if a.get('pas_khz') else (24000, 12000, 6000, 3000, 1500, 750)):
            for nr, t in enumerate(treceri, 1):
                start, stop = t[2:]
                # Only new points at step halving, without the band list kept in memory.
                primul = bool(a.get('pas_khz')) or pas == 24000
                offset = 0 if primul else pas
                frecvente = range(start + offset, stop + 1, pas if primul else 2 * pas)
                puncte = [(f, r) for f in frecvente for r in rate[grup:grup + 3]]
                if pas == 24000 and (stop - start) % pas:
                    puncte.extend((stop, r) for r in rate[grup:grup + 3])
                if puncte:
                    yield nr, t, puncte


def ruleaza_standard(a, frontend=FrontendStandard, ceas=time.monotonic, dormi=time.sleep):
    """Fallback limited by standard tuning, not hardware blindscan. The catalog only gives tunings to try.

    An arbitrary rate can be missing without a local reference. There is no hardware spectrum or RF guarantee on PC.
    """
    fe, anterior = None, None
    t0, gasite, facute = ceas(), [], 0
    cod = 0
    try:
        if not a['treceri'] or len(a['treceri']) > 64:
            raise ValueError('treceri')
        rate = list(dict.fromkeys(a.get('rate') or RATE_STANDARD))
        if any(not 100 <= r <= 70000 for r in rate):
            raise ValueError('rate')
        if any(p not in 'HVLR' or ton not in (0, 1) or not 950000 <= f <= g <= 2150000
               for p, ton, f, g in a['treceri']):
            raise ValueError('treceri')
        while fe is None:
            if _OPRIRE:
                raise InterruptedError()
            try:
                fe = frontend(a['frontend'])
            except OSError as e:
                if getattr(e, 'errno', None) not in (11, 16) or ceas() - t0 >= min(ASTEPTARE_FRONTEND_S, a['timp_max']):
                    _iesire('EROARE 1 frontend-ocupat')
                    return 1
                dormi(0.1)
        caps = fe.capabilitati()
        if not capabil_standard(caps):
            _iesire('EROARE 1 placa-necunoscuta')
            return 1
        # When the driver does not give the SEC status, the return is explicitly to LNB off. The parent retunes the channel.
        try:
            anterior = fe.stare_lnb()
        except OSError:
            anterior = (2, SEC_TONE_OFF)
        _iesire('PROFIL %d pasi BCM%s-standard' % (a['tuner'], cip_fbc(caps['nume'])))
        plan = plan_standard(a, rate)
        nr_jobs = len(a['treceri']) * (1 + 6 * ((len(rate) + 2) // 3))
        _iesire('PORNIT %d 0' % len(a['treceri']))

        def verifica_termen():
            if _OPRIRE:
                raise InterruptedError()
            if ceas() - t0 >= a['timp_max'] or facute >= MAX_ACORDARI_STANDARD:
                raise TimeoutError()

        for job, (nr, t, puncte) in enumerate(plan, 1):
            pol, ton, start, stop = t
            verifica_termen()
            fe.pune_lnb(SEC_VOLTAGE_13 if pol in ('V', 'R') else SEC_VOLTAGE_18,
                        SEC_TONE_ON if ton else SEC_TONE_OFF)
            if a.get('comutare'):
                fe.comuta(a['comutare'], pol, ton, job == 1, dormi)
            dormi(PAUZA_LNB_S)
            _iesire('TRECERE %d %s %d %d %d' % (nr, pol, ton, start, stop))
            lo = lo_trecere_khz(a, pol, ton)

            for f, r in puncte:
                if r < max(100, a['rata_min']) or r > a.get('rata_max',45000) or not caps['rata_min'] <= r * 1000 <= caps['rata_max']:
                    continue
                _iesire('FRECVENTA %d' % real_din_if(f, lo))
                if any(p == pol and abs(ik - f) <= max(1000, sr // 2500) for p, ik, sr in gasite):
                    continue
                for sistem, modulatie in ((5, 0), (6, 0), (6, 9)):
                    verifica_termen()
                    fe.acordeaza(f, r * 1000, sistem, modulatie)
                    facute += 1
                    # We do not accept the lock remaining from the previous tuning immediately after FE_SET_PROPERTY.
                    dormi(0.05)
                    pana = ceas() + ASTEPTARE_STANDARD_S * max(1, 5000 / r)
                    lock_bun = False
                    while True:
                        verifica_termen()
                        if fe.blocat():
                            mas = fe.parametri()
                            ik, sr, ds = mas['frecventa'], mas['rata'], mas['sistem']
                            coerent = (start <= ik <= stop and abs(ik - f) <= 2000
                                       and abs(sr - r * 1000) <= max(1000, r * 10) and ds == sistem
                                       and mas['modulatie'] == modulatie)
                            if coerent:
                                dormi(0.05)
                                verifica_termen()
                                lock_bun = fe.blocat() and fe.parametri() == mas
                            if lock_bun:
                                if not any(p == pol and abs(old - ik) <= 1000 for p, old, _sr in gasite):
                                    gasite.append((pol, ik, sr))
                                    # DVB extension contains Dreambox numbers. Unknown FEC remains Auto, we do not invent one.
                                    fec = {1: 1, 2: 2, 3: 3, 4: 8, 5: 4, 7: 5, 8: 6, 10: 7, 11: 9}.get(mas.get('fec'), 0)
                                    _iesire('TP %d %d %d %s %d 0 DVB %d %d %d %d %d' % (
                                        real_din_if(ik, lo), sr // 1000, 1 if ds == 6 else 0, pol, ik, fec,
                                        2 if mas['modulatie'] == 9 else 1, mas.get('inversiune', 2),
                                        {0: 0, 1: 2, 2: 1}.get(mas.get('rolloff'), 3),
                                        {0: 1, 1: 0}.get(mas.get('pilot'), 2)))
                                break
                        if ceas() >= pana:
                            break
                        dormi(0.05)
                    if lock_bun:
                        break
                if len(gasite) >= 4096:
                    raise TimeoutError()
            _iesire('PROGRES %d %d' % (min(99, job * 100 // nr_jobs), len(gasite)))
        _iesire('PROGRES 100 %d' % len(gasite))
    except InterruptedError:
        pass
    except TimeoutError:
        cod = 3
    except (OSError, ValueError, KeyError) as e:
        _iesire('JURNAL standard %s' % e)
        _iesire('EROARE 1 frontend-acordare')
        cod = 1
    finally:
        if fe is not None:
            try:
                if anterior is not None:
                    fe.pune_lnb(*anterior)
            except OSError:
                _iesire('EROARE 1 lnb-restaurare')
                cod = 1
            finally:
                fe.inchide()
    _iesire('JURNAL standard-acordari %d' % facute)
    if cod != 1:
        _iesire('%s %d %d' % ('OPRIT' if _OPRIRE or cod == 3 else 'GATA', len(gasite), int((ceas() - t0) * 1000)))
    return cod


def ruleaza(a, porneste=subprocess.Popen, ceas=time.time):
    """All passes. Returns exit code: 0 done or stopped, 1 error, 3 timeout."""
    if a.get('standard'):
        return ruleaza_standard(a)
    t0 = ceas()
    if not a['program'] or not os.path.exists(a['program']):
        _iesire('EROARE 1 program-vuplus-lipsa')
        return 1
    cale = a['frontend'] or '/dev/dvb/adapter0/frontend%d' % a['tuner']
    fd = deschide_frontend(cale)
    if fd is None:
        _iesire('EROARE 1 frontend-ocupat')
        return 1
    gasite = set()
    stare = None
    try:
        stare = FrontendStandard.din_descriptor(fd)
        try:
            anterior = stare.stare_lnb()
        except OSError:
            anterior = (2, SEC_TONE_OFF)
    except (AttributeError, OSError):
        stare = None
    n = len(a['treceri'])
    _iesire('PORNIT %d 0' % n)
    rata_min = max(1, int(a['rata_min']))
    try:
        for nr, (pol, ton, start, stop) in enumerate(a['treceri'], 1):
            if _OPRIRE:
                break
            _iesire('TRECERE %d %s %d %d %d' % (nr, pol, ton, start, stop))
            lnb(fd, pol, ton)
            time.sleep(PAUZA_LNB_S)
            lo = lo_trecere_khz(a, pol, ton)
            cmd = [a['program'], str(start // 1000), str((stop + 999) // 1000), str(rata_min), str((a.get('rata_max', RATA_MAX_MSYM*1000)+999)//1000),
                   '1' if pol in ('V', 'R') else '0', '1' if ton else '0', str(a['tuner']), str(a['i2c'])]
            _iesire('JURNAL program %s' % ' '.join(cmd[1:]))
            p = porneste(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            randuri = queue.Queue(maxsize=256)
            oprire_cititor = threading.Event()

            def cititor(proces=p, coada=randuri):
                try:
                    for brut in iter(proces.stdout.readline, b''):
                        # Limited queue does not let a noisy program fill the memory.
                        while not oprire_cititor.is_set():
                            try:
                                coada.put(brut, timeout=0.1)
                                break
                            except queue.Full:
                                pass
                finally:
                    proces.stdout.close()

            fir = threading.Thread(target=cititor, name='HdsVuplusRanduri')
            fir.daemon = True
            fir.start()
            try:
                while fir.is_alive() or not randuri.empty() or p.poll() is None:
                    if _OPRIRE or ceas() - t0 > a['timp_max']:
                        break
                    try:
                        brut = randuri.get(timeout=0.05)
                    except queue.Empty:
                        continue
                    ok = citeste_ok(brut.decode('utf-8', 'replace'))
                    if ok is None:
                        continue
                    # BSC0512A: on an L/R pass the Vu+ program (which only knows 0=H, 1=V) says H/V: pass label
                    if pol in ('L', 'R') and ok[0] in ('H', 'V'):
                        ok = (pol,) + tuple(ok[1:])
                    rand = tp_din_ok(ok, ton, lo, start, stop, pol if a.get('lo_polarizare') else None)
                    if rand and rand not in gasite:
                        gasite.add(rand)
                        _iesire(rand)
            finally:
                oprire_cititor.set()
                if p.poll() is None:
                    p.terminate()
                    try:
                        p.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        p.kill()
                p.wait(timeout=2)
                fir.join(timeout=1)
            if p.returncode and not _OPRIRE and ceas() - t0 <= a['timp_max']:
                _iesire('EROARE %d program-vuplus' % p.returncode)
                return 1
            _iesire('PROGRES %d %d' % (nr * 100 // max(1, n), len(gasite)))
            if ceas() - t0 > a['timp_max']:
                _iesire('OPRIT %d %d' % (len(gasite), int((ceas() - t0) * 1000)))
                return 3
    except (OSError, subprocess.SubprocessError) as e:
        _iesire('JURNAL program-vuplus %s' % e)
        _iesire('EROARE 1 program-vuplus')
        return 1
    finally:
        try:
            if stare is not None:
                stare.pune_lnb(*anterior)
        except OSError as e:
            _iesire('EROARE 1 lnb-restaurare')
            return 1
        finally:
            os.close(fd)
    _iesire('%s %d %d' % ('OPRIT' if _OPRIRE else 'GATA', len(gasite), int((ceas() - t0) * 1000)))
    return 0


def main(argv):
    signal.signal(signal.SIGINT, lambda *x: _OPRIRE.append(1))
    signal.signal(signal.SIGTERM, lambda *x: _OPRIRE.append(1))
    try:
        a = argumente(argv)
    except (ValueError, IndexError) as e:
        _iesire('EROARE 2 argumente %s' % e)
        return 2
    return ruleaza(a)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
