# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Keeps the satellite tuner tuned to a feed transponder. Made by hdsatelit.com.

How it works (proven on Amiko Viper 4K V20, with measuring bridge):
  - raw channel is taken with eDVBResourceManager.allocateRawChannel(slot) and tuned with
    frontend.tune(eDVBFrontendParameters with setDVBS). The tune remains active only as long as we hold the channel
    reference; when we release it (None), the tuner is freed.
  - allocation clears the channel kept in the enigma2 cache by itself (dvb.cpp, allocateRawChannel).
  - signal is read via ioctl on the frontend (FE_READ_STATUS etc.), NOT via getFrontendStatus, which returns
    zero. SNR is a 16-bit relative value; given in percent, never in dB.
  - the box also has a DVB-C/T2 tuner that reports permanent lock. Only a satellite frontend is read.
  - with motor: while the antenna is rotating, the lock may come from the abandoned position. We don't trust it
    until the motor has stopped (isRotorMoving) and the settling time has passed (4 s + half a second per degree).
  - with motor and unknown position (after receiver boot, until HdsMotorPozitie restores it): sec.cpp sends the motor
    command and keeps "rotor moving" until it sees the lock or until MOTOR_RUNNING_TIMEOUT (360 s), so isRotorMoving()
    can remain true even with the antenna already on the satellite (seen on receiver: "no signal" after 69 s, second tune
    caught it immediately). After settling + REACORD_DUPA_S without lock, a tune is performed again, only once: the motor
    command has been gone for so long, so the kernel receives the target position (hdsRestoreRotorPosition, with command
    sent, when the kernel says the movement was towards the same satellite), and the new tune doesn't rotate anything
    and looks directly for the lock.

Nothing here blocks: waiting for the lock is an eTimer at 500 ms, and the result comes via callback.
Frontend reads (ioctl FE_GET_INFO / FE_READ_*) are done in a background thread: a driver that doesn't respond
doesn't stop the main loop. Only enigma2 calls (channel allocation, tune, rotor) remain in the main thread.
"""
import os
import struct

from . import compat, fundal, jurnal
from .limba import _

# tune durations (settling, timeout, allocation) on monotonic clock: it doesn't jump when the time is synced from the network
_monoton = compat.monoton

ET = 'tuner'

FE_READ_STATUS = 0x80046F45
FE_READ_BER = 0x80046F46
FE_READ_SIGNAL_STRENGTH = 0x80026F47
FE_READ_SNR = 0x80026F48
FE_GET_INFO = 0x80A86F3D
FE_HAS_LOCK = 0x10
TIP_SATELIT = 0

POLARIZARE = {'H': 0, 'V': 1, 'L': 2, 'R': 3}
SISTEM = {'DVB-S': 0, 'DVB-S2': 1, 'DVB-S2X': 1}
MODULATIE = {'AUTO': 0, 'QPSK': 1, '8PSK': 2, 'QAM16': 3, '16APSK': 4, '32APSK': 5}
FEC = {'AUTO': 0, '1/2': 1, '2/3': 2, '3/4': 3, '5/6': 4, '7/8': 5, '8/9': 6, '3/5': 7, '4/5': 8, '9/10': 9}
PLS_MOD = {'ROOT': 0, 'GOLD': 1, 'COMBO': 2}
# DVB-S2 roll-off (eDVBFrontendParametersSatellite): default 0.35; some transponders are not caught on HiSilicon with
# a roll-off other than their own (30W 11347 H: only with 0.20, as in the receiver list made by NIT scan)
ROLLOFF = {'0.35': 0, '0.25': 1, '0.20': 2, '0.2': 2}

POZITIE_NECUNOSCUTA = 9999
PAS_MS = 500
ALOCARE_PAS_MS = 150        # tuner refused (streamserver still holds it after 8001): retry at this time
ALOCARE_MAX_S = 3.0         # ... at most this much, then "satellite tuner is busy"
REACORD_DUPA_S = 6          # motor position unknown: no lock at settling + this much, a tune again
TERMEN_REACORD_S = 45       # ... and after it we wait for the lock at most this much


def _int(v, implicit=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return implicit


def _rolloff(v):
    """'0.20' / '0,20' / 2 -> enigma2 code; missing or unknown -> 0 (0.35)."""
    if v is None:
        return 0
    s = str(v).replace(',', '.')
    if s in ROLLOFF:
        return ROLLOFF[s]
    return _int(v, 0) if s.isdigit() and _int(v, 0) in (0, 1, 2) else 0


def parametri(tp):
    """Transponder from the list (frecvente.json format) -> dictionary of integers for enigma2.

    frequency in kHz, sr in symbols/s, position in tenths of a degree (192 = 19.2E; west as 3600 - x)."""
    poz = _int(tp.get('pozitie'))
    if poz < 0:
        poz += 3600
    pls = tp.get('pls_mod')
    is_id = _int(tp.get('is_id'), -1) if tp.get('is_id') is not None else -1
    are_pls = tp.get('pls_cod') is not None and _int(tp.get('pls_cod'), 0) > 0 or \
        str(pls).upper() in ('GOLD', 'COMBO', '1', '2')
    if is_id < 0 and are_pls:
        # Proven on HiSilicon (39E 11760 H): PLS applies only with is_id >= 0. With -1 it catches nothing.
        is_id = 0
    return {
        'frequency': _int(tp.get('frecventa')),
        'symbol_rate': _int(tp.get('sr')),
        'polarisation': POLARIZARE.get(str(tp.get('pol', 'H')).upper()[:1], 0),
        'orbital_position': poz,
        'system': SISTEM.get(str(tp.get('sistem', 'DVB-S')).upper(), 0),
        'modulation': MODULATIE.get(str(tp.get('modulatie', 'QPSK')).upper(), 1),
        'fec': FEC.get(str(tp.get('fec', 'auto')).upper(), 0),
        'inversion': 2,
        'rolloff': _rolloff(tp.get('rolloff')),
        'pilot': 2,
        'is_id': is_id,
        'pls_mode': PLS_MOD.get(str(pls).upper(), _int(pls, 0)) if pls is not None else 0,
        'pls_code': _int(tp.get('pls_cod'), 0) if tp.get('pls_cod') is not None else 0,
    }


def arc_grade(de_la, la):
    """Arc traveled by the motor between two enigma2 positions (tenths of a degree). Unknown -> 40 degrees."""
    if de_la is None or la is None or de_la == POZITIE_NECUNOSCUTA:
        return 40.0
    a = de_la if de_la <= 1800 else de_la - 3600
    b = la if la <= 1800 else la - 3600
    return abs(a - b) / 10.0


def secunde_asezare(arc):
    return int(4 + arc / 2.0) if arc else 0


def pozitie_motor_stiuta(slot):
    """Where the `slot` tuner motor is (tenths of a degree, like orbital_position), or None if unknown.

    First the position held by the kernel (eDVBSatelliteEquipmentControl.hdsKnownRotorPosition, in HD Satelit image): it's
    the same one after which the SEC decides whether to send the motor command, so on the same satellite nothing is
    waited for; -1 = unknown (after boot, until HdsMotorPozitie restores it). Other images: config.misc.lastrotorposition."""
    try:
        from enigma import eDVBSatelliteEquipmentControl
        v = int(eDVBSatelliteEquipmentControl.getInstance().hdsKnownRotorPosition(slot))
        if v >= 0:
            return v
    except Exception:
        pass
    try:
        from Components.config import config
        return config.misc.lastrotorposition.value
    except Exception:
        return None


def pozitie_necunoscuta(v):
    return v is None or v < 0 or v == POZITIE_NECUNOSCUTA


def pozitie_dupa_miscare(slot, poz):
    """Kernel noted a movement of tuner `slot` towards `poz`: remembers that position, with the command sent
    (hdsRestoreRotorPosition), so a new tune on the same satellite does not rotate anything. -> True if set. Other images
    (without these functions) or a movement towards another satellite: False."""
    try:
        from enigma import eDVBSatelliteEquipmentControl
        sec = eDVBSatelliteEquipmentControl.getInstance()
        if int(sec.hdsRotorToOrbital(slot)) != poz:
            return False
        return bool(sec.hdsRestoreRotorPosition(slot, poz, int(sec.hdsRotorCmd(slot))))
    except Exception:
        return False


def cheie_transponder(tp):
    p = parametri(tp)
    return (p['orbital_position'], p['frequency'] // 1000, p['polarisation'], p['is_id'])


# ---------------------------------------------------------------- antenna motor and 8001 session.
# DAB+ and DVB-T2 satellite relays request the carrier stream on 127.0.0.1:8001; the tuner tunes it to the 8001 server
# recording (server8001.py), so the motor also rotates it sec.cpp, while the relay waits for the first data. The relay
# (t2mi_decap -w, surse.CititorHttp) closes the session after the first data timeout, and the closing releases the
# frontend: the motor stops halfway, and the next session sends the stop and command again, with the same wait. The
# recording does not close itself on a failed tune (eDVBServiceRecord does not put the error at evTuneFailed),
# so the relay timeout is the only cutoff. With unknown antenna position and target on 13 V sec.cpp, it holds 18 V for
# the longest possible path and only then searches for the signal (lib/dvb/hdsrotire.h), so the signal may come after 137-167
# s, over the 90 s of the relays: the channel never started. That is why, when
# a tuner receives the feed satellite via motor, the first data timeout is a ceiling: the usual one plus the longest
# time sec.cpp can give to a move. The ceiling does not delay anything when the signal arrives (data starts upon
# arrival) and does not decide the failure: that is decided by the controller (pornire.py), when the motor has stopped and
# data still does not arrive.
TERMEN_8001_S = 90             # standard relay timeout (releu_t2.TERMEN_8001_S, releu_dab, surse.pachete_ts)
MOTOR_TIMP_IMPLICIT_S = 360    # default config.sec.motor_running_timeout (NimManager): unknown departure
MOTOR_DRUM_STIUT_MAX_S = 363   # sec.cpp with known departure: 0.5 degrees per second + 3 s, for 180 degrees
MOTOR_BUCLA_S = 10             # signal loop after holding on 18 V, at least (lib/dvb/hdsrotire.h BUCLA_MIN_S)
MOTOR_MARJA_S = 20             # shutdown, DiSEqC commands, signal test before command (4 s), session start


def ajunge_cu_motorul(pozitie):
    """True if any satellite tuner receives position `pozitie` (tenths of a degree, 0..3599) via motor (DiSEqC 1.2 or USALS,
    and in advanced configuration). Without NimManager (probes, other environments): False."""
    try:
        from Components.NimManager import nimmanager
    except Exception:
        return False
    try:
        for nim in nimmanager.nim_slots:
            try:
                if not nim.isCompatible('DVB-S') or getattr(nim, 'config_mode', '') == 'nothing':
                    continue
                if pozitie in [s[0] for s in nimmanager.getRotorSatListForNim(nim.slot)]:
                    return True
            except Exception:
                continue
    except Exception:
        jurnal.eroare(ET, 'ajunge_cu_motorul')
    return False


def timp_maxim_motor():
    """Longest time (seconds) that sec.cpp can hold a motor move before declaring the tune failed: the maximum
    time from settings (unknown departure; HdsMotorPlafon puts at most this much in the kernel) or the 180-degree
    path with known departure, plus signal loop and margin."""
    try:
        from Components.config import config
        setare = int(config.sec.motor_running_timeout.value)
    except Exception:
        setare = MOTOR_TIMP_IMPLICIT_S
    return max(setare, MOTOR_DRUM_STIUT_MAX_S) + MOTOR_BUCLA_S + MOTOR_MARJA_S


def termen_8001(tp, din_feed=None):
    """First data timeout on 8001 (seconds, integer) for the feed relay from transponder `tp`, when the antenna may
    have to rotate; None when no tuner reaches the satellite through the motor (the relay's usual timeout remains).
    din_feed: timeout put in the feed (if it's larger, it remains)."""
    try:
        pozitie = parametri(tp)['orbital_position']
    except Exception:
        return None
    if not ajunge_cu_motorul(pozitie):
        return None
    try:
        din_feed = float(din_feed or 0)
    except (TypeError, ValueError):
        din_feed = 0.0
    return int(max(TERMEN_8001_S + timp_maxim_motor(), din_feed))


# ---------------------------------------------------------------- frontend reading, via ioctl
def _deschide(cale):
    return os.open(cale, os.O_RDONLY | os.O_NONBLOCK)


def e_satelit(cale):
    try:
        import fcntl
        fd = _deschide(cale)
    except Exception:
        return False
    try:
        buf = bytearray(132)
        fcntl.ioctl(fd, FE_GET_INFO, buf, True)
        return struct.unpack('i', bytes(buf[128:132]))[0] == TIP_SATELIT
    except Exception:
        return False
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


def citeste_semnal(cale):
    """{'lock', 'semnal_la_suta', 'calitate_la_suta', 'ber'} or {} if it cannot be read. Does not raise."""
    rez = {}
    try:
        import fcntl
        fd = _deschide(cale)
    except Exception:
        return rez
    try:
        for cheie, cerere, fmt in (('stare', FE_READ_STATUS, 'I'), ('agc', FE_READ_SIGNAL_STRENGTH, 'H'),
                                   ('snr', FE_READ_SNR, 'H'), ('ber', FE_READ_BER, 'I')):
            try:
                rez[cheie] = struct.unpack(fmt, fcntl.ioctl(fd, cerere, struct.pack(fmt, 0)))[0]
            except Exception:
                pass
    finally:
        try:
            os.close(fd)
        except OSError:
            pass
    if 'stare' in rez:
        rez['lock'] = bool(rez['stare'] & FE_HAS_LOCK)
    if 'agc' in rez:
        rez['semnal_la_suta'] = int(round(rez['agc'] * 100.0 / 65535.0))     # int even on 2.7 (round returns float)
    if 'snr' in rez:
        rez['calitate_la_suta'] = int(round(rez['snr'] * 100.0 / 65535.0))
    # Without signal caught, the percentages shown are 0, as in the enigma2 bar (lib/dvb/frontend.cpp, readFrontendData):
    # an uncaught tuner gives the noise seen by AGC (90% without cable on a cable tuner). agc/snr remain raw.
    if rez.get('lock') is False:
        for cheie in ('semnal_la_suta', 'calitate_la_suta'):
            if cheie in rez:
                rez[cheie] = 0
    return rez


def cale_frontend(slot):
    """Satellite frontend for slot. On boxes with an adapter, frontendN = slot N."""
    cale = '/dev/dvb/adapter0/frontend%d' % slot
    if os.path.exists(cale) and e_satelit(cale):
        return cale
    for a in range(2):
        for f in range(8):
            c = '/dev/dvb/adapter%d/frontend%d' % (a, f)
            if os.path.exists(c) and e_satelit(c):
                return c
    return cale


def _legat(nimmanager, nim):
    """The tuner receives the signal through another of the same type (loopthrough, satposdepends): skipped, as in
    scanning (Screens/ScanerSatelit.sloturi_satelit, ScanSetup); 0.7.7, SCN."""
    if getattr(nim, 'config_mode', '') not in ('loopthrough', 'satposdepends'):
        return False
    try:
        radacina = nimmanager.sec.getRoot(nim.slot_id, int(nim.config.connectedTo.value))
        return nim.type == nimmanager.nim_slots[radacina].type
    except Exception:
        return False


def alege_slot(pozitie):
    """First DVB-S tuner that has the position in its satellite list; otherwise first DVB-S; otherwise 0. Without "nothing
    connected" tuners and without those linked to a tuner of the same type, like the scanner (same choice at gate and tune)."""
    try:
        from Components.NimManager import nimmanager
    except Exception:
        return 0, False
    primul, rotor = None, False
    try:
        for nim in nimmanager.nim_slots:
            try:
                if not nim.isCompatible('DVB-S'):
                    continue
                if getattr(nim, 'config_mode', '') == 'nothing':
                    continue
                if _legat(nimmanager, nim):
                    continue
            except Exception:
                continue
            if primul is None:
                primul = nim.slot
            try:
                sateliti = [s[0] for s in nimmanager.getSatListForNim(nim.slot)]
            except Exception:
                sateliti = []
            if pozitie in sateliti:
                try:
                    rotor = pozitie in [s[0] for s in nimmanager.getRotorSatListForNim(nim.slot)]
                except Exception:
                    rotor = False
                return nim.slot, rotor
    except Exception:
        jurnal.eroare(ET, 'alege_slot')
    return (primul if primul is not None else 0), False


def citire_frontend(slot, cale=None):
    """In the background thread: satellite frontend path (if unknown) and signal. -> (path, signal)."""
    if not cale:
        cale = cale_frontend(slot)
    return cale, citeste_semnal(cale)


class Tuner(object):
    """A single tune held. States: free, tune, rotating, caught, failed."""

    def __init__(self, eticheta='tuner'):
        self.et = eticheta
        self.stare = 'liber'
        self.canal = None
        self.frontend = None
        self.slot = 0
        self.cale = None
        self.tp = None
        self.cheie = None
        self._timer = None
        self._la_gata = None
        self._la_stare = None
        self._inceput = 0.0
        self._asezare = 0
        self._motor_la = None
        self._termen = 0
        self._rotor = False
        self._vazut_miscare = False
        self._oprit_la = None
        self._lock_la_rand = 0
        self.alocari = 0
        self.eliberari = 0
        self._timer_alocare = None
        self._conexiuni = []          # timer link handling (object-signals: kept as long as timers live)
        self._alocare_pana = 0.0
        self._p = self._poz = self._fp = self._tp_cerut = None
        self._necunoscuta = False     # tuning started with unknown motor position
        self._reacordat = False
        self.reacorduri = 0
        self.fundal = fundal.Fundal(eticheta)
        self.ultimul_semnal = {}

    # ---- questions
    def tinut(self):
        return self.canal is not None

    def prins_pe(self, tp):
        return self.canal is not None and self.stare == 'prins' and self.cheie == cheie_transponder(tp)

    def semnal(self):
        """Last signal read in background (no ioctl in main thread)."""
        return dict(self.ultimul_semnal) if self.canal is not None else {}

    def ramas_s(self):
        """Seconds remaining until current tuning timeout (watchdog), on tuning clock."""
        return max(0, int(self._termen - (_monoton() - self._inceput)))

    # ---- tuning
    def acordeaza(self, tp, la_gata, la_stare=None, fara_motor=False):
        """Start tuning. la_gata(ok, message) is called only once. Returns False if it failed immediately."""
        self.elibereaza()
        self._la_gata, self._la_stare = la_gata, la_stare
        p = parametri(tp)
        if not p['frequency'] or not p['symbol_rate']:
            self._termina(False, _('transponder fara frecventa'))
            return False
        if multistream_neprins(tp):
            self._termina(False, text_multistream())
            return False
        poz = p['orbital_position']
        self.slot, self._rotor = alege_slot(poz)
        fara_comanda_motor = bool(fara_motor and self._rotor)
        if fara_motor:
            self._rotor = False       # web streaming does not start motor movement or position recovery
        try:
            from enigma import (eDVBFrontendParameters, eDVBFrontendParametersSatellite,
                                eDVBResourceManager)
        except Exception:
            self._termina(False, _('eroare interna'))
            return False

        ultima = pozitie_motor_stiuta(self.slot) if self._rotor else None
        arc = arc_grade(ultima, poz) if self._rotor and ultima != poz else 0.0
        self._motor_la = ultima
        self._necunoscuta = self._rotor and pozitie_necunoscuta(ultima)
        self._reacordat = False
        self._asezare = secunde_asezare(arc)
        self._termen = min(self._asezare + 45, 180) if self._asezare else 20

        s = eDVBFrontendParametersSatellite()
        for camp in ('frequency', 'symbol_rate', 'polarisation', 'orbital_position', 'fec', 'inversion',
                     'system', 'modulation', 'rolloff', 'pilot', 'is_id', 'pls_mode', 'pls_code'):
            try:
                setattr(s, camp, p[camp])
            except Exception:
                pass   # older images lack is_id / pls
        fp = eDVBFrontendParameters()
        fp.setDVBS(s, fara_comanda_motor)
        self._p, self._poz, self._fp, self._tp_cerut = p, poz, fp, tp
        self._alocare_pana = _monoton() + ALOCARE_MAX_S
        return self._aloca_si_acordeaza()

    def _aloca_si_acordeaza(self):
        """0.1.4: after a T2 (or ETI) channel via 8001, the enigma2 streamserver releases the tuner only when the
        main loop processes the session closure. A refused allocation is retried from eTimer to ALOCARE_PAS_MS, at
        most ALOCARE_MAX_S, without waiting in the main thread; only then "satellite tuner is busy"."""
        from enigma import eDVBResourceManager
        p, poz, fp, tp = self._p, self._poz, self._fp, self._tp_cerut
        canal = eDVBResourceManager.getInstance().allocateRawChannel(self.slot)
        if isinstance(canal, (tuple, list)):
            canal = canal[-1]
        fe = None
        if canal:
            fe = canal.getFrontend()
            if isinstance(fe, (tuple, list)):
                fe = fe[-1]
            if not fe:
                canal = None
        if not canal:
            if _monoton() < self._alocare_pana:
                if self.stare != 'alocare':
                    jurnal.noteaza(self.et, 'tunerul inca ocupat; reincerc alocarea cel mult %.0f s' % ALOCARE_MAX_S)
                self.stare = 'alocare'
                if self._timer_alocare is None:
                    from enigma import eTimer
                    self._timer_alocare = eTimer()
                    self._conexiuni.append(compat.conecteaza_timer(self._timer_alocare, self._reincearca_alocarea))
                self._timer_alocare.start(ALOCARE_PAS_MS, True)
                return True
            self._termina(False, _('tunerul de satelit e ocupat'))
            return False
        self.canal, self.frontend = canal, fe
        self.alocari += 1
        self.tp = tp
        self.cheie = cheie_transponder(tp)
        self.cale = None                  # is in background, at first read
        self.ultimul_semnal = {}
        fe.tune(fp)
        self.stare = 'acord'
        self._inceput = _monoton()
        self._vazut_miscare = False
        self._oprit_la = None
        self._lock_la_rand = 0
        jurnal.noteaza(self.et, 'acord slot %d: %d kHz pol %d sr %d poz %d, asezare %d s (motorul la %s)'
                       % (self.slot, p['frequency'], p['polarisation'], p['symbol_rate'], poz, self._asezare,
                          getattr(self, '_motor_la', None) if self._rotor else 'fara motor'))
        if self._asezare and self._la_stare:
            self._la_stare(_('Se roteste antena spre %s') % text_pozitie(poz))
        self._porneste_timer()
        return True

    def _reincearca_alocarea(self):
        try:
            if self.stare != 'alocare' or self._la_gata is None:
                return
            self._aloca_si_acordeaza()
        except Exception:
            jurnal.eroare(self.et, 'reincercarea alocarii')
            self._termina(False, _('eroare interna'))

    def _porneste_timer(self):
        if self._timer is None:
            from enigma import eTimer
            self._timer = eTimer()
            self._conexiuni.append(compat.conecteaza_timer(self._timer, self._pas))
        self._timer.start(PAS_MS, False)

    def _rotorul_se_misca(self):
        try:
            from enigma import eDVBSatelliteEquipmentControl
            return bool(eDVBSatelliteEquipmentControl.getInstance().isRotorMoving())
        except Exception:
            return False

    def _pas(self):
        try:
            self._pas_nepazit()
        except Exception:
            jurnal.eroare(self.et, 'pasul de acord')
            self._termina(False, _('eroare interna'))

    def _pas_nepazit(self):
        if self.canal is None:
            self._opreste_timer()
            return
        acum = _monoton()
        trecut = acum - self._inceput
        misca = self._rotorul_se_misca()
        if misca:
            if not self._vazut_miscare and self._la_stare:
                self._la_stare(_('Se roteste antena'))
            self._vazut_miscare = True
            self._oprit_la = None
            self.stare = 'rotire'
            self._lock_la_rand = 0
        elif self._vazut_miscare and self._oprit_la is None:
            self._oprit_la = acum

        asezat = True
        if self._asezare:
            oprit_de_ajuns = self._oprit_la is not None and acum - self._oprit_la >= 1.5
            asezat = (not misca) and (oprit_de_ajuns or trecut >= self._asezare)
        if not asezat:
            self._lock_la_rand = 0
        elif self.fundal.in_curs() == 0:
            self.fundal.lanseaza(citire_frontend, self._semnal_venit, self.slot, self.cale)
        if self._necunoscuta and not self._reacordat and trecut >= self._asezare + REACORD_DUPA_S:
            self._acord_din_nou(trecut)
            return
        if trecut >= self._termen:
            self.stare = 'esuat'
            self._termina(False, _('nu vine semnal pe %s') % text_transponder(self.tp))

    def _acord_din_nou(self, trecut):
        """Motor position was unknown at tuning and lock did not arrive: once, target position sent to
        kernel (motor command sent from tuning) and tuning again, on the same raw channel."""
        self._reacordat = True
        self.reacorduri += 1
        pus = pozitie_dupa_miscare(self.slot, self._poz)
        jurnal.noteaza(self.et, 'fara lock la %.0f s, cu pozitia motorului necunoscuta la acord: acord din nou%s'
                       % (trecut, ' (pozitia %d data nucleului)' % self._poz if pus else ''))
        try:
            self.frontend.tune(self._fp)
        except Exception:
            jurnal.eroare(self.et, 'acordul din nou')
        self.stare = 'acord'
        self._vazut_miscare = False
        self._oprit_la = None
        self._lock_la_rand = 0
        # settling time passed: lock is read as soon as the kernel no longer considers the motor moving
        self._termen = max(self._termen, trecut + TERMEN_REACORD_S)

    def _semnal_venit(self, ok, rez):
        """In main thread, with the result of the background read."""
        try:
            if self.canal is None or self.stare not in ('acord', 'rotire') or self._la_gata is None:
                return
            if not ok or not isinstance(rez, tuple):
                self._lock_la_rand = 0
                return
            cale, m = rez
            self.cale = cale or self.cale
            self.ultimul_semnal = m or {}
            self._lock_la_rand = self._lock_la_rand + 1 if self.ultimul_semnal.get('lock') else 0
            if self._lock_la_rand >= 2:
                self.stare = 'prins'
                self._salveaza_pozitia()
                self._termina(True, 'prins')
        except Exception:
            jurnal.eroare(self.et, 'semnalul din fundal')
            self._termina(False, _('eroare interna'))

    def reimprospateaza(self):
        """After lock, how long we hold the tuner: a new signal read in background (from watchdog, at 2 s).

        Without it, ultimul_semnal would remain the one from the grab. It does not wait for anything in the main thread.
        """
        if self.canal is None or self.stare != 'prins' or self.fundal.in_curs() != 0:
            return False
        self.fundal.lanseaza(citire_frontend, self._la_reimprospatare(self.canal), self.slot, self.cale)
        return True

    def _la_reimprospatare(self, canal):
        def venit(ok, rez):
            # only for the same channel still held (meanwhile the tuner can be released or retuned)
            try:
                if self.canal is not canal or self.stare != 'prins' or not ok or not isinstance(rez, tuple):
                    return
                cale, m = rez
                self.cale = cale or self.cale
                self.ultimul_semnal = m or {}
            except Exception:
                jurnal.eroare(self.et, 'reimprospatarea semnalului')
        return venit

    def _salveaza_pozitia(self):
        if not self._rotor:
            return
        try:
            from Components.config import config
            poz = parametri(self.tp)['orbital_position']
            if config.misc.lastrotorposition.value != poz:
                config.misc.lastrotorposition.value = poz
                config.misc.lastrotorposition.save()
        except Exception:
            pass

    def _opreste_timer(self):
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass

    def _termina(self, ok, mesaj):
        self._opreste_timer()
        cb, self._la_gata = self._la_gata, None
        if not ok:
            jurnal.noteaza(self.et, 'acord esuat: %s' % mesaj)
            self._da_drumul()
            self.stare = 'esuat'
        if cb is not None:
            try:
                cb(ok, mesaj)
            except Exception:
                jurnal.eroare(self.et, 'la_gata')

    def _da_drumul(self):
        if self.canal is not None:
            self.eliberari += 1
        self.frontend = None
        self.canal = None

    def elibereaza(self):
        """Return the tuner. Synchronous: after return, the tuner is free for enigma2."""
        self._opreste_timer()
        if self._timer_alocare is not None:
            try:
                self._timer_alocare.stop()
            except Exception:
                pass
        self.fundal.opreste()
        self._la_gata = None
        self._la_stare = None
        if self.canal is not None:
            jurnal.noteaza(self.et, 'tuner eliberat')
        self._da_drumul()
        self.stare = 'liber'
        self.tp = None
        self.cheie = None


def text_pozitie(poz):
    """192 -> "19,2°E", 3550 -> "5,0°V" ("5.0°W" in English): same patterns translated "%s E" / "%s V" and the decimal separator
    of the menu language, via Components/HdsGrade.py, as on the rest of the screens; "?" when it is not a position."""
    try:
        poz = int(poz)
    except (TypeError, ValueError):
        return '?'
    try:
        try:
            from Components.HdsGrade import pozitieOrbitala
        except ImportError:  # on PC, in tests, Components is actually the module folder.
            from HdsGrade import pozitieOrbitala
    except ImportError:
        # package started without image (standalone plugin, tests with simulated enigma): its patterns, with comma
        if poz > 1800:
            return _('%s V') % _zecimal((3600 - poz) / 10.0)
        return _('%s E') % _zecimal(poz / 10.0)
    return pozitieOrbitala(poz) or '?'


def _zecimal(x):
    return ('%.1f' % x).replace('.', ',')


def cere_multistream(tp):
    """Transponder requires stream filter (ISI) or a PLS code other than the default (root 1)."""
    tp = tp or {}
    if tp.get('is_id') not in (None, -1):
        return True
    cod = tp.get('pls_cod')
    return cod not in (None, 0) and not (str(tp.get('pls_mod') or '').lower() == 'root' and cod == 1)


_nucleu_ms = []


def nucleu_multistream():
    """eDVBFrontendParametersSatellite has is_id / pls_mode / pls_code (read once). Without enigma: False."""
    if not _nucleu_ms:
        try:
            from enigma import eDVBFrontendParametersSatellite
            s = eDVBFrontendParametersSatellite()
            _nucleu_ms.append(all(hasattr(s, c) for c in ('is_id', 'pls_mode', 'pls_code')))
        except Exception:
            return False
    return _nucleu_ms[0]


def multistream_neprins(tp):
    """Transponder requires multistream, and the kernel does not have it: tuning would catch another stream or nothing."""
    return cere_multistream(tp) and not nucleu_multistream()


def text_multistream():
    return _('Multistream: imaginea nu-l poate receptiona inca.')


def text_transponder(tp):
    if not tp:
        return '?'
    p = parametri(tp)
    return '%s %d %s %d' % (text_pozitie(p['orbital_position']), p['frequency'] // 1000,
                            'HVLR'[p['polarisation']], p['symbol_rate'] // 1000)
