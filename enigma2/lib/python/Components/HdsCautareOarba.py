# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HdsCautareOarba.py: common brain for satellite blind scan, used by screen (Screens/ScanerOarba.py),
web interface (HdsWebControl/oarba_web.py) and PC tests (teste/test_cautare_oarba.py), so there aren't two
truths.

Written from scratch.

Scanning is done by the demodulator CHIP, through our hds-blindscan program (a separate process, see hds-blindscan.c
header for protocol): it scans carriers on the given band by itself, at any rate between 1 and 50 MSym/s, and writes
found transponders with real frequency on the satellite. Here are:
  - LNB bands (from its oscillators, same as Components/HdsLnb.oscilatoareKhz) and requested
    passes (band x polarization), all in a SINGLE program call (a single chip startup);
  - reading program rows;
  - known satellite transponders (satellites.xml): shows what should exist, and at the end the second pass
    scans ONLY in narrow windows around known ones that the first didn't find (measured on Astra 19.2E:
    89 out of 89 known + 4 new in ~195 s); duplicates merged;
  - the satellite the dish is on, found from what was discovered (program does not move the motor: scans where the dish is);
  - DiSEqC / toneburst switch of the shown satellite (comutare_din_lnb), given to the program: after stopping the
    enigma2 channel, it closes the frontend and cuts LNB voltage, and the switch left without power starts on port
    A (Wlad, Viper 4K V10, support 499376, 14.11.2026: shows 13E on B, scans 4.8E on A); the program therefore
    sends the port command before each pass, like enigma2 when tuning;
  - Scan: a scan (only one on the receiver, started from screen or web), with the program started through an
    externally provided 'starter' (on receiver eConsoleAppContainer, on tests a regular process);
  - receiver part (at the end of the file, enigma2 imports only on use): antenna, stopping and restarting
    the channel, watchdog sign, clean stop (SIGINT, not SIGKILL), ServiceScan at the end.

Nothing in this file imports enigma2 on load.
"""
from __future__ import absolute_import, unicode_literals

import bisect
import codecs
import json
import time


def _t(text):
    """enigma2 translation (_ function from builtins), or the text itself (tests on PC)."""
    try:
        import builtins
        return builtins._(text)
    except (AttributeError, ImportError, NameError):
        return text


def modul_avansata():
    try:
        from Components import HdsOarbaAvansata
    except ImportError:
        try:
            import HdsOarbaAvansata
        except ImportError:
            # NEU1212A: module loaded independently (samples from PC, without Components package): neighbor in the same folder
            import importlib.util
            import os
            import sys
            cale = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'HdsOarbaAvansata.py')
            spec = importlib.util.spec_from_file_location('HdsOarbaAvansata', cale)
            HdsOarbaAvansata = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(HdsOarbaAvansata)
            sys.modules['HdsOarbaAvansata'] = HdsOarbaAvansata
    return HdsOarbaAvansata


def N_(text):
    """Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: text is translated at display time using _t."""
    return text


# ---------------------------------------------------------------- constants
PROGRAM = '/usr/bin/hds-blindscan'
# Vu+ Solo SE (AVL6211): manufacturer's closed-source program, unmodified, from feed (package below), called via
# Components/HdsOarbaVuplus.py, which uses the same protocol as hds-blindscan; installs itself upon first scan
PYTHON = '/usr/bin/python3'
PACHET_VUPLUS = 'vuplus-blindscan-dvbs-utils'
MODELE_VUPLUS = ('solose', 'vusolose')
VUMODEL = '/proc/stb/info/vumodel'
TUNER_USED = '/proc/stb/parameters/tuner_used'

# watchdog 'busy' sign (Components/HdsPaznic): short word, no spaces
MOTIV_OARBA = 'oarba'
CHEIE_PAZNIC = 'cautare-oarba'
DURATA_OARBA_S = 30 * 60

IF_MIN_KHZ = 950000
IF_MAX_KHZ = 2150000
# LNB bands overlap by this much on each side of the threshold, so a transponder near the threshold does not fall between them
MARGINE_PRAG_KHZ = 20000
# below that the oscillator is C-band (real frequency = LO - IF)
LO_BANDA_C_KHZ = 7500000
# (low, high, threshold) in kHz: universal LNB, when antenna settings do not specify otherwise
LNB_UNIVERSAL = (9750000, 10600000, 11700000)

BENZI = ('toata', 'joasa', 'inalta')
POLARIZARI = ('H', 'V', 'L', 'R')         # position = enigma2 code (Polarisation_Horizontal = 0 ...)
# minimum rate: filter only for display and 'Scan channels' (the chip scans from 1 MSym/s upwards anyway and has
# found 0.94 MSym/s on a V20); 0 = any
RATE_MIN = (0, 1000, 2000, 5000)

TIMP_MAX_S = 1500                          # program watchdog timer, per call (4 passes: ~190 s measured)
GRATIE_OPRIRE_S = 90                       # after EXIT the program finishes the current slice (longest measured: 42
# s) screen estimate, per pass (band x polarization), according to chosen steps; measured on Astra 19.2E (4
# passes): step 1 ~195 s, with gaps (2) ~430 s, with double gaps (3) ~654 s
SECUNDE_PE_TREAPTA = {1: 50, 2: 110, 3: 165}
# with "And below 1 MSym/s" (floor lowered, --min-rate below RATA_MIC_KSYM): measured on an SF8008, 19.2E, 4 passes (WLD,
# one run): step 1 ~1230 s, 2 ~2340 s, 3 2626 s, compared to ~158 / ~405 / 652 s without (estimate said "about 11 minutes"
# for both)
SECUNDE_PE_TREAPTA_SUB1 = {1: 310, 2: 585, 3: 660}

# second pass: window around a known unfound transponder, ±max(6 MHz, 0.7 x rate)
FEREASTRA_MIN_KHZ = 6000
FEREASTRA_ZECIMI = 7                       # 0.7 x rate, calculated in integers
# and GAPS: everything not covering any found carrier (rate x 1.35, rolloff 0.35) is scanned again, in 40 MHz
# windows half-overlapped (measured on a V20: narrow windows caught all misses from the first pass); a gap narrower
# than 3 MHz cannot hide a carrier (1 MSym/s occupies 1.35 MHz). If a gap pass finds something, another one
# follows, with windows shifted by 10 MHz (different edges); at most ETAPE_MAX in total.
GOL_MIN_KHZ = 3000
FEREASTRA_GOL_KHZ = 40000
PAS_GOL_KHZ = 20000
MARGINE_GOL_KHZ = 2000
ETAPE_MAX = 3
# program receives at most 64 passes per call (MAX_TRECERI in hds-blindscan.c): windows run in groups
TRECERI_PE_CHEMARE = 60
# two transponders on the same polarization, closer than max(2 MHz, rate/4), are the same
TOLERANTA_MIN_KHZ = 2000
# the chosen satellite changes to the one found only when it clearly matches better
POTRIVITE_MIN = 3

# 0.8.0 (BSH1): program "steps" path, on tuners without manufacturer blind scan (ZGEMMA H8.2H Plus and any satellite
# tuner without library or /dev/hife): sequential tuning via DVB API. Measured on H8.2H Plus: a tune locks
# in ~0.1 s, one without signal times out after 0.2 s; a requested rate catches true rates from itself up to ~3%
# higher, so the lists below have values slightly below usual (27000 catches 27500, 21800 catches 22000, 29200
# catches 29500-30000). The program first tries known transponders of the satellite, then step rates, step by
# step, only in places where a carrier can fit; it creates the gaps itself, so a single stage.
FEL_PASI = 'pasi'
RATE_PASI = {
    1: (27000, 21800, 29200),
    2: (27000, 21800, 29200, 23000, 19600, 24400, 25900, 28100, 30300),
    3: (27000, 21800, 29200, 23000, 19600, 24400, 25900, 28100, 30300, 20200, 20800, 21300, 22400, 23700, 25150, 26700,
        27800, 28900, 31200, 32100, 33000, 34000),
}
PASI_SECUNDE_ACORDARE = 0.18            # measured on H8.2H Plus: 171 s for 933 tunes (19.2E, step 1)
PASI_SECUNDE_CUNOSCUT = 0.15            # a known transponder (usually locked in ~0.1 s)
PASI_SECUNDE_TRECERE = 1.0              # LNB and switch, per pass
PASI_PRINDERE_KHZ = 7000
PASI_PAS_MAX_KHZ = 12000
# program watchdog timer on steps path: double estimate, at least TIMP_MAX_S, at most one hour
PASI_TIMP_MAX_S = 3600
# BSC0512A: in C-band step 3 holds on a slow tuner (avl62x1, 600 ms) ~55-60 min: at most two hours, so it is not killed
PASI_TIMP_MAX_C_S = 7200
# BSC0512A (05.12.2026): tuning timeout is no longer fixed (hds-blindscan.c, ASTEPTARE_TUNER): tuner threshold is reported
# by the program probe ("LOG steps-wait-ms N"), and the times above, measured with 200 ms, are calculated from it. On Novaler
# 4K PRO (avl62x1, C-band on 3.0E, AS528) lock comes in 350-450 ms: with fixed 200 ms nothing was found.
PASI_ASTEPTARE_MS = 200                 # timeout used to measure the times above (and that of an unknown tuner)
PASI_ASTEPTARE_MAX_MS = 2000            # program ceiling, also at low rates
PASI_CALIBRARE_S = 3 * 1.5              # first three knowns wait 1.5 s (tuner measurement), in the worst case the program
# can extend the timeout up to this many times the start threshold (hds-blindscan.c, PASI_CRESTERE_MAX): program watchdog
# is the estimate (made with the threshold) multiplied by this, so a search with extended timeout is not killed
PASI_CRESTERE_MAX = 3
# BSC0512A: in C-band the European rates above catch almost nothing (3.0E C: 1-17 MS, 26-30 MS carriers and unusual
# rates like 16833, 4833, 33900). A requested rate catches true rates from itself up to ~3% higher (measured only
# on hi3716), so all rates between 1 and 45 MS (~130 rates, each over the whole band, with smaller steps at low rates)
# do not fit in time. In C-band, typical band rates plus distinct rates from the satellite catalog are tried (large ones
# first; smaller ones only at higher steps). Calculated on 3.0E C (catalog from Renard's receiver, 2 L/R passes, 600 ms
# timeout): a 27-34 MS rate costs ~2 min over the whole band, 13-14 MS ~3.5 min, 7 MS ~11 min, 6 MS ~15 min, 4.4 MS
# ~33 min, 3.3 MS ~74 min, 2.5 MS ~160 min; so below 5 MS only satellite knowns remain (tried anyway first, at their
# frequency and rate): step 1 ~20 min, 2 ~35 min, 3 ~60 min.
RATE_PASI_C = {
    1: (29200, 28100, 27000, 26000),
    2: (29200, 28100, 27000, 26000, 14000, 13000),
    3: (29200, 28100, 27000, 26000, 14000, 13000, 7000, 6000),
}
# from what rate (kSym/s) catalog rates enter steps, per step, in C-band
RATA_CATALOG_MIN_C = {1: 10000, 2: 7000, 3: 5000}

# transponder system does not come from the chip (measured: frequency, rate, polarization and quality, that's it); for
# 'Scan channels' a new transponder works as DVB-S with FEC and Auto modulation, the only form accepted by the kernel without
# known FEC (ScanerSatelit.motiv_refuz); known ones work with their data from satellites.xml
SISTEM_DVB_S, SISTEM_DVB_S2 = 0, 1
FEC_AUTO, MODULATIE_QPSK = 0, 1

# search phases
NIMIC, CAUTA, A_DOUA, OPRESTE, GATA, OPRIT, EROARE = 'nimic', 'cauta', 'a_doua', 'opreste', 'gata', 'oprit', 'eroare'
# 0.7.7 (M30): for motorized antenna, rotation to the chosen satellite, before the program
ROTIRE = 'rotire'
IN_CURS = (ROTIRE, CAUTA, A_DOUA, OPRESTE)

# program short codes -> what the user finds out (no internal details on TV)
MESAJE_EROARE = {
    'frontend-ocupat': N_('Tunerul de satelit e folosit acum (o înregistrare sau alt ecran). Încearcă după ce se '
                          'eliberează.'),
    'alt-proces': N_('O căutare oarbă e deja în curs pe acest receptor.'),
    'placa-necunoscuta': N_('Căutarea oarbă nu merge încă pe tunerul acestui receptor.'),
    'proc-tuner-lipsa': N_('Căutarea oarbă nu merge încă pe tunerul acestui receptor.'),
    'biblioteca-lipsa': N_('Căutarea oarbă nu merge încă pe tunerul acestui receptor.'),
    'simboluri-lipsa': N_('Căutarea oarbă nu merge încă pe tunerul acestui receptor.'),
    'tuner-used-lipsa': N_('Căutarea oarbă nu merge încă pe tunerul acestui receptor.'),
    'blocat': N_('Tunerul nu a mai răspuns, așa că am oprit căutarea.'),
}
MESAJ_EROARE_ALTA = N_('Căutarea nu a putut porni.')
CALE_JURNAL = '/home/root/logs/hds-blindscan.log'


# ---------------------------------------------------------------- LNB frequency and bands
def e_banda_c(lo_khz):
    return int(lo_khz) < LO_BANDA_C_KHZ


def real_din_if(if_khz, lo_khz):
    """Frecventa reala pe satelit (kHz): LO + IF in banda Ku, LO - IF in banda C."""
    return int(lo_khz) - int(if_khz) if e_banda_c(lo_khz) else int(lo_khz) + int(if_khz)


def if_din_real(real_khz, lo_khz):
    return int(lo_khz) - int(real_khz) if e_banda_c(lo_khz) else int(real_khz) - int(lo_khz)


def _banda(cheie, lo, ton, if_start, if_stop):
    a, b = real_din_if(if_start, lo), real_din_if(if_stop, lo)
    return {'cheie': cheie, 'lo': int(lo), 'ton': int(ton), 'if_start': int(if_start), 'if_stop': int(if_stop),
            'real_start': min(a, b), 'real_stop': max(a, b)}


def benzi_lnb(osc=None):
    """Bands the LNB can scan, from its oscillators (low, high, threshold) in kHz (None = universal). Two
    oscillators: low band (tone off) up to threshold + 20 MHz and high band (tone on) from threshold - 20 MHz,
    each cut to what the tuner receives (IF 950-2150 MHz); universal: low IF 950-1970, high IF 1080-2150. One
    oscillator (or threshold above band): single band, IF 950-2150."""
    jos, sus, prag = (int(x) for x in (osc or LNB_UNIVERSAL))
    if jos <= 0 or sus <= 0:
        return []
    if getattr(osc, 'dupa_polarizare', False):
        benzi = []
        for pol, lo in ((('H', sus), ('V', jos), ('L', sus), ('R', jos)) if getattr(osc, 'circular', False) else (('H', sus), ('V', jos))):
            b = _banda('unica', lo, 0, IF_MIN_KHZ, IF_MAX_KHZ)
            b['pol'] = pol
            benzi.append(b)
        return benzi
    if jos == sus or prag - jos >= IF_MAX_KHZ or prag <= 0:
        return [_banda('unica', jos, 0, IF_MIN_KHZ, IF_MAX_KHZ)]
    benzi = []
    a, b = IF_MIN_KHZ, min(IF_MAX_KHZ, prag - jos + MARGINE_PRAG_KHZ)
    if a < b:
        benzi.append(_banda('joasa', jos, 0, a, b))
    a, b = max(IF_MIN_KHZ, prag - sus - MARGINE_PRAG_KHZ), IF_MAX_KHZ
    if a < b:
        benzi.append(_banda('inalta', sus, 1, a, b))
    return benzi


def are_doua_benzi(osc=None):
    return not getattr(osc, 'dupa_polarizare', False) and len(benzi_lnb(osc)) > 1


def _banda_polarizare(banda, pol):
    return banda.get('pol', pol) == pol


def benzi_alese(benzi, banda):
    if banda == 'joasa':
        return [b for b in benzi if b['cheie'] in ('joasa', 'unica')]
    if banda == 'inalta':
        return [b for b in benzi if b['cheie'] in ('inalta', 'unica')]
    return list(benzi)


def intervale_din(text):
    """RF intervals in MHz, free, with one kHz precision. Does not invert wrong ends."""
    import re
    from decimal import Decimal
    parti = str(text or '').split(';')
    if not 1 <= len(parti) <= 32:
        raise ValueError()
    rez = []
    for p in parti:
        m = re.fullmatch(r'\s*(\d{1,5}(?:[.,]\d{1,3})?)\s*-\s*(\d{1,5}(?:[.,]\d{1,3})?)\s*', p)
        if m is None:
            raise ValueError()
        a, b = (int(Decimal(v.replace(',', '.')) * 1000) for v in m.groups())
        if not 0 < a < b <= 40000000:
            raise ValueError()
        rez.append((a, b))
    unite = []
    for a, b in sorted(rez):
        if unite and a <= unite[-1][1]:
            unite[-1] = (unite[-1][0], max(b, unite[-1][1]))
        else:
            unite.append((a, b))
    return unite


def benzi_manuale(benzi, text):
    return _restrange_benzi(benzi, intervale_din(text))


def _restrange_benzi(benzi, intervale):
    """Intersect RF ranges before converting each LNB band to ascending IF."""
    rez = []
    for a, z in intervale:
        gasit = False
        for b in benzi:
            start, stop = max(a, b['real_start']), min(z, b['real_stop'])
            if start >= stop:
                continue
            i, j = if_din_real(start, b['lo']), if_din_real(stop, b['lo'])
            nou = dict(b, real_start=start, real_stop=stop, if_start=min(i, j), if_stop=max(i, j), manual=True)
            rez.append(nou)
            gasit = True
        if not gasit:
            raise ValueError()
    return rez


def _polarizari(cerute):
    if cerute is None:
        cerute = ['H', 'V']
    rez = []
    for p in cerute:
        if p in POLARIZARI and p not in rez:
            rez.append(p)
    return rez


# ---------------------------------------------------------------- passes and program call
def treceri(cerere, osc=None):
    """Search passes from request, all for A SINGLE program call.

    request: {"tuner": slot, "band": 'all'|'low'|'high', "polarizations": ['H', 'V']}. osc: (low, high, threshold) kHz.
    Returns {"passes": [...], "bands": [...], "polarizations": [...], "argv": [...]} or {"error": text}."""
    benzi = benzi_lnb(osc)
    if not benzi:
        return {'eroare': _t('Oscilatorul LNB-ului nu e cunoscut. Verifică LNB-ul în Configurare LNB.')}
    banda = cerere.get('banda') or 'toata'
    if banda not in BENZI:
        return {'eroare': _t('Bandă necunoscută.')}
    pol = _polarizari(cerere.get('polarizari'))
    if getattr(osc, 'dupa_polarizare', False) and not getattr(osc, 'circular', False):
        pol = [p for p in pol if p in ('H', 'V')]
    if not pol:
        return {'eroare': _t('Alege cel puțin o polarizare.')}
    alese = benzi_alese(benzi, banda)
    if cerere.get('manual'):
        try:
            alese = benzi_manuale(alese, cerere.get('intervale'))
        except ValueError:
            return {'eroare': _t('Scrie intervale din banda LNB-ului, în MHz: 11700-12200; 12500-12700.')}
    av = cerere.get('avansata')
    if av:
        A = modul_avansata()
        try:
            av = A.valideaza(av)
        except (ValueError, KeyError, TypeError):
            return {'eroare': _t('Verifică plajele și filtrele căutării.')}
        alese = A.benzi(av, alese, real_din_if, if_din_real)
        pol = av['polarizari']
        if not alese:
            return {'eroare': _t('Plajele alese nu se suprapun cu banda LNB-ului.')}
    try:
        if any(not valoare_buna(k, cerere[k]) for k in LIMITE[:2] if cerere.get(k)):
            raise ValueError()
        jos = int(cerere.get('frecventa_min') or 0)
        sus = int(cerere.get('frecventa_max') or 0)
        if jos or sus:
            if not 0 <= jos < (sus or 40000) <= 40000:
                raise ValueError()
            alese = _restrange_benzi(alese, [(jos * 1000, (sus or 40000) * 1000)])
    except (TypeError, ValueError):
        return {'eroare': _t('Verifică frecvențele și banda LNB-ului.')}
    minim = av['rata_min'] if av else cerere.get('rata_min')
    try:
        if cerere.get('rata_max') and not valoare_buna('rata_max', cerere['rata_max']):
            raise ValueError()
        maxim = int(cerere.get('rata_max') or 0)
        if av:
            maxim = min(maxim or av['rata_max'], av['rata_max'])
        if maxim and maxim < prag_rata(minim, cerere.get('tuner_descriere', '')):
            raise ValueError()
    except (TypeError, ValueError):
        return {'eroare': _t('Verifică rata minimă și rata maximă (100-70000 kS/s).')}
    lista = []
    for b in alese:
        for p in pol:
            if not _banda_polarizare(b, p):
                continue
            lista.append({'pol': p, 'cod_pol': POLARIZARI.index(p), 'banda': b['cheie'], 'lo': b['lo'],
                          'ton': b['ton'], 'if_start': b['if_start'], 'if_stop': b['if_stop']})
    if not lista:
        return {'eroare': _t('Plajele alese nu se suprapun cu banda LNB-ului.')}
    tuner = int(cerere.get('tuner') or 0)
    argv = argv_program(lista, osc, tuner, cerere.get('timp_max'), cerere.get('vuplus'),
                        minim, cerere.get('comutare'), rata_max=maxim, avansata=av,
                        limite_rf=any(b.get('manual') for b in alese), usb=cerere.get('usb'))
    return {'treceri': lista, 'benzi': alese, 'polarizari': pol, 'argv': argv, 'rata_max': maxim}


# commitedDiseqcCommand (NimManager): AA, AB, BA, BB = ports A..D of a DiSEqC 1.0 switch; '240'..'255' = command
# byte written by user, sent as is
PORT_DISEQC = {'AA': 0, 'AB': 1, 'BA': 2, 'BB': 3}
# commandOrder / commandOrder1_0 (NimManager): t = toneburst, c = committed command, u = uncommitted command; "ct" =
# what the program sent until now (committed, then toneburst)
ORDINI_DISEQC = ('ct', 'tc', 'cut', 'tcu', 'uct', 'tuc')
REPETARI_DISEQC = {'none': 0, 'one': 1, 'two': 2, 'three': 3}
# (config.sec, argument suffix, SEC default). Only overrides travel to C so
# missing/default config preserves the existing blindscan timing and argv.
PAUZE_DISEQC = (
    ('delay_between_diseqc_repeats', 'intre-comenzi', 120),
    ('delay_after_last_diseqc_command', 'dupa-comanda', 50),
    ('delay_after_toneburst', 'dupa-toneburst', 50),
    ('delay_before_sequence_repeat', 'inainte-secventa', 70),
    ('delay_after_change_voltage_before_switch_command', 'dupa-tensiune', 20),
    ('delay_after_enable_voltage_before_switch_command', 'dupa-alimentare', 200),
    ('delay_after_diseqc_reset_cmd', 'dupa-reset', 50),
    ('delay_after_diseqc_peripherial_poweron_cmd', 'dupa-pornire', 150),
    ('delay_after_continuous_tone_disable_before_diseqc', 'dupa-ton-oprit', 25),
    ('delay_after_final_continuous_tone_change', 'dupa-ton', 10),
)


def _pauze_diseqc():
    """Read only the existing SEC config in RAM, tolerating missing fields."""
    try:
        from Components.config import config
        sec = config.sec
    except Exception:
        return {}
    rez = {}
    for nume, argument, implicit in PAUZE_DISEQC:
        try:
            valoare = getattr(sec, nume).value
            if type(valoare) is int and 0 <= valoare <= 9999 and valoare != implicit:
                rez[argument] = valoare
        except Exception:
            continue
    return rez


def _octet_necomis(valoare):
    """uncommittedDiseqcCommand ('0' = none, '1'..'16' = input) -> sent byte (0xF0 | (input - 1)), like
    NimManager (setUncommittedCommand); None if no command or unknown value."""
    try:
        n = int(valoare)
    except (TypeError, ValueError):
        return None
    return 0xF0 | (n - 1) if 1 <= n <= 16 else None


def completeaza_diseqc(nim, slot, model):
    """0.7.8 (D11T4): puts into the model's LNBs (Components/HdsLnb.read, advanced mode) what HdsLnb does not read and
    the program needs for DiSEqC 1.1: 'uncommitted' (uncommitted command byte or None), 'order', 'repeats',
    'secventa_dubla', from config.Nims[slot].advanced.lnb[N] (settings in memory, not disk). slot = tuner with
    settings (for "equal" tuner, the one it depends on). Simple mode does not have these advanced commands. Pauses
    changed from config.sec are read in both modes. A key already set is not changed; absence keeps old behavior."""
    if not model:
        return model
    pauze = _pauze_diseqc()
    for lnb in model.get('lnburi') or []:
        if lnb.get('diseqc') in ('1_0', '1_1') and pauze:
            lnb.setdefault('pauze', dict(pauze))
    if model.get('mod') != 'advanced':
        return model
    try:
        from Components import HdsLnb
        lnburi_cfg = HdsLnb._copil(HdsLnb._copil(nim.getNimConfig(slot), 'advanced'), 'lnb')
    except Exception as e:
        print('[HdsCautareOarba] setarile DiSEqC ale tunerului %s: %s' % (slot, e))
        return model
    if lnburi_cfg is None:
        return model
    for lnb in model.get('lnburi') or []:
        mod = lnb.get('diseqc')
        if mod not in ('1_0', '1_1') or lnb.get('numar') is None:
            continue
        try:
            sectiune = HdsLnb._copil(lnburi_cfg, str(lnb['numar']))
            if sectiune is None:
                continue
            v = HdsLnb._valoare
            if mod == '1_1':
                lnb.setdefault('necomis', _octet_necomis(v(sectiune, 'uncommittedDiseqcCommand', '0')))
                lnb.setdefault('ordine', v(sectiune, 'commandOrder', 'ct'))
                lnb.setdefault('repetari', REPETARI_DISEQC.get(v(sectiune, 'diseqcRepeats', 'none'), 0))
            else:
                lnb.setdefault('ordine', v(sectiune, 'commandOrder1_0', 'ct'))
                lnb.setdefault('repetari', 0)
            lnb.setdefault('secventa_dubla', bool(v(sectiune, 'sequenceRepeat', False)))
        except Exception as e:
            print('[HdsCautareOarba] setarile DiSEqC ale LNB-ului %s: %s' % (lnb.get('numar'), e))
    return model


def comutare_din_lnb(lnb):
    """LNB switching of a satellite (Components/HdsLnb: simple and advanced modes give the same dictionary) ->
    {'port': 0-3} or {'byte': 0xF0-0xFF} and/or {'toneburst': 'A'|'B'}; None when there is nothing to switch (single LNB,
    motor or Unicable: there the program sends nothing, like before). 0.7.8
    (D11T4), from completeaza_diseqc: at DiSEqC 1.1 and 'uncommitted' (uncommitted command byte), 'repeats' (1-3); at
    1.0 and 1.1 'order' (when not "ct"), 'secventa_dubla' and 'pauses'. Without them, exactly like before."""
    if not lnb or lnb.get('diseqc') in (None, '', 'none', '1_2'):
        return None
    rez = {}
    comanda = str(lnb.get('comanda') or 'none')
    if comanda in PORT_DISEQC:
        rez['port'] = PORT_DISEQC[comanda]
    elif comanda.isdigit() and 0xF0 <= int(comanda) <= 0xFF:
        rez['octet'] = int(comanda)
    if lnb.get('diseqc') == '1_1' and isinstance(lnb.get('necomis'), int) and 0xF0 <= lnb['necomis'] <= 0xFF:
        rez['necomis'] = lnb['necomis']
    if lnb.get('toneburst') in ('A', 'B'):
        rez['toneburst'] = lnb['toneburst']
    if not rez:
        return None
    if lnb.get('ordine') in ORDINI_DISEQC and lnb['ordine'] != 'ct':
        rez['ordine'] = lnb['ordine']
    if lnb.get('diseqc') == '1_1' and lnb.get('repetari') in (1, 2, 3):
        rez['repetari'] = lnb['repetari']
    if lnb.get('secventa_dubla') is True:
        rez['secventa_dubla'] = True
    if isinstance(lnb.get('pauze'), dict):
        rez['pauze'] = dict(lnb['pauze'])
    return rez


def argv_comutare(comutare):
    """Switching arguments for hds-blindscan (only our program, not Vu+ adapter). DiSEqC 1.1 and order arguments
    appear only when switching has them (otherwise argv is the one from before)."""
    if not comutare:
        return []
    argv = []
    if comutare.get('port') in (0, 1, 2, 3):
        argv += ['--diseqc-port', str(int(comutare['port']))]
    elif isinstance(comutare.get('octet'), int) and 0xF0 <= comutare['octet'] <= 0xFF:
        argv += ['--diseqc-octet', str(int(comutare['octet']))]
    if isinstance(comutare.get('necomis'), int) and 0xF0 <= comutare['necomis'] <= 0xFF:
        argv += ['--diseqc-necomis', str(int(comutare['necomis']))]
    if comutare.get('toneburst') in ('A', 'B'):
        argv += ['--toneburst', comutare['toneburst']]
    if comutare.get('ordine') in ORDINI_DISEQC and comutare['ordine'] != 'ct':
        argv += ['--diseqc-ordine', comutare['ordine']]
    if comutare.get('repetari') in (1, 2, 3):
        argv += ['--diseqc-repetari', str(int(comutare['repetari']))]
    if comutare.get('secventa_dubla') is True:
        argv += ['--diseqc-secventa-dubla']
    pauze = comutare.get('pauze')
    if isinstance(pauze, dict):
        for _nume, argument, _implicit in PAUZE_DISEQC:
            valoare = pauze.get(argument)
            if type(valoare) is int and 0 <= valoare <= 9999:
                argv += ['--diseqc-pauza-' + argument, str(valoare)]
    return argv


# ---------------------------------------------------------------- satellite chosen in screen (0.7.7, WLD)
def _lnb_fix(lnb):
    """LNB the program reaches without moving the antenna: not the motor one (DiSEqC 1.2 or "all satellites") and not
    Unicable (blind scan does not work through it)."""
    return bool(lnb) and not lnb.get('toti') and lnb.get('diseqc') != '1_2' and lnb.get('tip') != 'unicable'


def alegeri_satelit(modele, slot_acum, poz_acum, cu_comanda=True):
    """Satellites of the "Satelit" blind scan row -> [(position, slot)], in order of tuners and ports.

    Why: Wlad (forum 948 #2339/#2359, Amiko Viper 4K V10, switch DiSEqC A=4,8E, B=13E, C=19,2E, D=4W): until 0.7.6 it
    only searched on the started channel's satellite, and for another one a channel from it had to be started first.
    models: [(slot, tuner model from Components/HdsLnb.read)], search tuner first. Satellites are included that the program
    reaches without moving the dish: served by a fixed LNB (_lnb_fixed), on a tuner with a single LNB (nothing to switch)
    or with known switching (comutare_din_lnb: port DiSEqC 1.0, byte written by human, toneburst), which hds-blindscan
    sends before each pass; DiSEqC 1.1 on a tuner with multiple LNBs only when the uncommitted command is read
    (completeaza_diseqc sets 'uncommitted' key; 0.7.8, D11T4), otherwise only on a tuner with a single LNB, like before.
    cu_comanda=False (Vu+ adapter, which does not send DiSEqC): only tuners with a single
    LNB. Current position (poz_acum on slot_acum; None = unknown: motor or multiple satellites without started satellite
    channel) is always in the list, with the search tuner, so the default remains the previous search; when it is
    not among the fixed ones (motor), it is the first."""
    rez, vazute = [], set()
    for slot, model in modele or []:
        model = model or {}
        if model.get('motiv'):
            continue
        lnburi = list(model.get('lnburi') or [])
        # satellite is of the first specific LNB that has it (like HdsLnb.lnbPentruSatelit); "all satellites" not included
        al_cui = {}
        for i, lnb in enumerate(lnburi):
            if not lnb.get('toti'):
                for p in lnb.get('sateliti') or []:
                    al_cui.setdefault(p, i)
        for i, lnb in enumerate(lnburi):
            if not _lnb_fix(lnb):
                continue
            # DiSEqC 1.1 can also request uncommitted command: on a tuner with multiple LNBs only when read from settings
            nestiut_11 = lnb.get('diseqc') == '1_1' and 'necomis' not in lnb
            if len(lnburi) > 1 and (nestiut_11 or not (cu_comanda and comutare_din_lnb(lnb))):
                continue
            for p in lnb.get('sateliti') or []:
                if al_cui.get(p) == i and p not in vazute:
                    vazute.add(p)
                    rez.append((int(p), slot))
    if poz_acum in vazute:
        rez = [(p, slot_acum if p == poz_acum else s) for p, s in rez]
    else:
        rez.insert(0, (poz_acum, slot_acum))
    return rez


def text_cerere(cerere, orbpos):
    """'request' row from search log: tuner=N position=P switching=port:2 (or nothing) vuplus=yes|no."""
    cerere = cerere or {}
    comutare = cerere.get('comutare') or {}
    text = ','.join('%s:%s' % (k, comutare[k]) for k in sorted(comutare)) or 'nimic'
    return 'tuner=%s pozitie=%s comutare=%s vuplus=%s' % (cerere.get('tuner') or 0, orbpos, text,
                                                          'da' if cerere.get('vuplus') else 'nu')


def prag_rata(rata_min=0, tuner=''):
    """Effective floor in kSym/s. Any keeps program limit, 1 MSym/s."""
    cerut = int(rata_min or 0) or RATA_MIC_KSYM
    return max(800 if 'AVL62' in str(tuner).upper() else 100, cerut)


def peste_prag(lista, rata_min=0, tuner='', rata_max=0):
    prag = prag_rata(rata_min, tuner) * 1000
    plafon = int(rata_max) * 1000 if rata_max else float('inf')
    return [tp for tp in lista if prag <= int(tp.get('symbol_rate') or 0) <= plafon]


def sari_sub1_gol(argv, etapa, cerere):
    """BLS1912A: our program may skip its search below 1 MSym/s when nothing at all was found at or above it, but only on
    the first stage over whole bands (not on the narrow windows of later stages, not on intervals chosen by hand, where an
    empty phase A is normal)."""
    return (bool(argv) and argv[0] == PROGRAM and '--rata-min' in argv and etapa == 1 and not (cerere or {}).get('manual')
            and 0 < int((cerere or {}).get('rata_min') or 0) < RATA_MIC_KSYM)


def _rate_cerute(rate, minim, maxim, avansata):
    if not maxim:
        return rate
    prag = prag_rata(minim)
    rate = [r for r in rate if prag <= r <= maxim]
    if avansata:
        # Keep both endpoints even when a large catalog fills the native list.
        rate = [r for r in rate if r not in (prag, maxim)][:62] + [prag]
        if prag != maxim:
            rate.append(maxim)
    return rate or [maxim]


def argv_program(lista, osc=None, tuner=0, timp_max=None, vuplus=None, rata_min=0, comutare=None, pasi=None,
                 rata_max=0, avansata=None, limite_rf=False, usb=False):
    """Program call for given passes: oscillators in MHz, each pass 'POL,TON,START,STOP'. vuplus:
    {'adapter', 'program', 'i2c'} on Vu+ Solo SE (see vuplus_pentru): same protocol, via HdsOarbaVuplus.
    switching: comutare_din_lnb() of the shown satellite (port DiSEqC / toneburst), sent by program
    before each pass."""
    jos, sus, _prag = (int(x) for x in (osc or LNB_UNIVERSAL))
    standard = bool(vuplus and vuplus.get('standard'))
    if standard:
        from Components.HdsOarbaVuplus import rate_standard
        rate = (pasi or {}).get('rate_avansata') or rate_standard((pasi or {}).get('trepte', 3))
        argv = [PYTHON, vuplus['adaptor'], '--standard', '1', '--frontend', vuplus['frontend'],
                '--rata-min', str(max(100, int(rata_min or 1000))),
                '--rate', ','.join(str(r) for r in _rate_cerute(rate, rata_min, rata_max, avansata))]
        if comutare:
            argv += ['--comutare', json.dumps(comutare, separators=(',', ':'))]
    elif vuplus:
        argv = [PYTHON, vuplus['adaptor'], '--program', vuplus['program'], '--i2c', str(int(vuplus['i2c'])),
                '--rata-min', str(max(1, int(rata_min or 0) // 1000))]
        if vuplus.get('frontend'):
            argv += ['--frontend', vuplus['frontend']]
    else:
        argv = [PROGRAM]
        if usb:
            argv.append('--usb')
        # Chosen limit also goes to the program; zero keeps its 1000 kSym/s floor.
        if int(rata_min or 0) > 0:
            argv += ['--rata-min', str(int(rata_min))]
    argv += ['--tuner', str(int(tuner)), '--lo-jos', str(jos // 1000), '--lo-sus', str(sus // 1000),
             '--timp-max', str(int(timp_max or TIMP_MAX_S))]
    if getattr(osc, 'dupa_polarizare', False):
        argv += ['--lo-circular', '1'] if getattr(osc, 'circular', False) else ['--lo-polarizare', '1']
    if avansata:
        argv += modul_avansata().argv(dict(avansata, rata_max=rata_max))
    elif rata_max:
        argv += ['--rata-max', str(rata_max)]
    if not vuplus:
        if limite_rf:
            argv.append('--limite-rf')
        argv += argv_comutare(comutare)
    for t in lista:
        argv += ['--trecere', '%s,%d,%d,%d' % (t['pol'], t['ton'], t['if_start'], t['if_stop'])]
    # 0.8.0 (BSH1): steps path: step rates and satellite knowns (tried first), only on its tuners
    if pasi and (not vuplus or standard):
        if not standard:
            rate = _rate_cerute(pasi.get('rate') or RATE_PASI[1], rata_min, rata_max, avansata)
            argv += ['--rate', ','.join(str(int(r)) for r in rate)]
        for tp in pasi.get('cunoscute') or []:
            r = int(tp.get('symbol_rate') or 0) // 1000
            if prag_rata(rata_min) <= r <= (rata_max or 70000) and 1000000 <= int(tp['frequency']) <= 30000000:
                cun = '%d,%d,%s' % (int(tp['frequency']), r, POLARIZARI[int(tp['polarisation']) % 4])
                coduri = tuple(_cod_catalog(tp, k) for k in PARAMETRI_CUNOSCUT)
                if not standard and coduri[0] >= 0:
                    # BSC0512A: and catalog parameters (system, modulation, FEC, roll-off, pilot; -1 unknown), so the
                    # program tunes like enigma2 (AS554: 4007/4024/3831/4004 L rotated with auto-tuning); without
                    # known system and on Vu+ adapter the old form remains
                    cun += ',%d,%d,%d,%d,%d' % coduri
                argv += ['--cunoscut', cun]
    return argv


# BSC0512A: parameters of a known given to the program, in enigma2 codes, with the margins received by it
PARAMETRI_CUNOSCUT = (('system', 0, 1), ('modulation', 0, 5), ('fec', 0, 15), ('rolloff', 0, 3), ('pilot', 0, 2))


def _cod_catalog(tp, cheie):
    nume, jos, sus = cheie
    try:
        v = int(tp.get(nume))
    except (TypeError, ValueError):
        return -1
    return v if jos <= v <= sus else -1


def estimare_s(nr_treceri, trepte=3, rata_min=0, tuner=''):
    """How long the scan takes, according to passes, steps and chosen minimum rate (below 1 MSym/s is ~4 times longer)."""
    try:
        sub1 = 0 < int(rata_min or 0) < RATA_MIC_KSYM
    except (TypeError, ValueError):
        sub1 = False
    tabel = SECUNDE_PE_TREAPTA_SUB1 if sub1 else SECUNDE_PE_TREAPTA
    secunde = tabel.get(int(trepte), tabel[3])
    if 'AVL62' in str(tuner).upper():
        # AS174: four passes, 432 s; one pass 95-127 s. Without changing the chosen step.
        secunde = max(secunde, {1: 127, 2: 254, 3: 381}.get(int(trepte), 381))
    return int(nr_treceri) * secunde


def _prindere_khz(r):
    return min(PASI_PRINDERE_KHZ, int(r) * 3 // 10)


def _pas_pasi_khz(r):
    p = 2 * _prindere_khz(r)
    p = p - 1000 if p > 1500 else 500
    return min(PASI_PAS_MAX_KHZ, p)


def banda_c_in(lista):
    """BSC0512A: passes are all in C-band (oscillator below 7.5 GHz)."""
    return bool(lista) and all(e_banda_c(t['lo']) for t in lista)


def rate_pasi(trepte, lista=None, cunoscute=None):
    """Rates (kSym/s) tried step by step, in the order given to the program. In Ku-band step rates (RATE_PASI),
    as before; in C-band (BSC0512A) typical band rates (RATE_PASI_C) and distinct catalog rates (knowns,
    from RATA_CATALOG_MIN_C upwards), each requested 1% below it, large ones first."""
    t = trepte_din(trepte)
    if not banda_c_in(lista):
        return RATE_PASI.get(t, RATE_PASI[3])
    rate = list(RATE_PASI_C[t])
    prag = RATA_CATALOG_MIN_C[t]
    for tp in sorted(cunoscute or [], key=lambda x: -int(x.get('symbol_rate') or 0)):
        r = int(tp.get('symbol_rate') or 0) // 1000
        if r < prag or r > 45000 or any(x <= r <= x * 103 // 100 for x in rate):
            continue
        rate.append(r * 99 // 100)
    return tuple(sorted(set(rate), reverse=True)[:64])


def asteptare_pasi_ms(r, asteptare_ms=None):
    """Term of a tuning at rate r (kSym/s), like asteptare_ms() from hds-blindscan.c: base at 10 MS and above, longer
    at low rates, at most PASI_ASTEPTARE_MAX_MS."""
    baza = int(asteptare_ms or PASI_ASTEPTARE_MS)
    ms = baza if int(r) >= 10000 else baza * 10000 // max(1, int(r))
    return min(ms, PASI_ASTEPTARE_MAX_MS)


def _acordari_pe_rata(lista, cunoscute, rate):
    n_cun, pe_rata = 0, {}
    for t in lista or []:
        lo = int(t['lo'])
        a0, a1 = int(t['if_start']), int(t['if_stop'])
        ocupat = []
        for tp in cunoscute or []:
            if POLARIZARI[int(tp['polarisation']) % 4] != t['pol']:
                continue
            i = if_din_real(int(tp['frequency']), lo)
            if a0 <= i <= a1:
                n_cun += 1
                j = int(tp.get('symbol_rate') or 0) // 2000
                ocupat.append((i - j, i + j))
        ocupat.sort()
        goluri_if, cur = [], a0
        for x, y in ocupat:
            if x > cur:
                goluri_if.append((cur, x))
            cur = max(cur, y)
        if a1 > cur:
            goluri_if.append((cur, a1))
        for r in rate:
            j, p, pas = int(r) * 9 // 20, _prindere_khz(r), _pas_pasi_khz(r)
            for x, y in goluri_if:
                loc = (y - x) - 2 * j
                if loc < 0:
                    continue
                pe_rata[r] = pe_rata.get(r, 0) + (loc + 2 * p) // pas + 1
    return n_cun, pe_rata


def acordari_pasi(lista, cunoscute=None, trepte=3, rate=None):
    """0.8.0 (BSH1): how many tunes the program makes on steps path, with satellite knowns assumed active (occupy
    space): (knowns tried, tunes on rates). Like worth() from hds-blindscan.c, on gaps between knowns: a carrier
    of rate r fits in a gap of at least 0.9 x r, and the gap is traversed step by step. rates: list given to the
    program (default rate_pasi for step, pass band and knowns)."""
    if rate is None:
        rate = rate_pasi(trepte, lista, cunoscute)
    n_cun, pe_rata = _acordari_pe_rata(lista, cunoscute, rate)
    return n_cun, sum(pe_rata.values())


def estimare_pasi_s(lista, cunoscute=None, trepte=3, rate=None, asteptare_ms=None):
    """0.8.0 (BSH1): how long the step search takes, in seconds (estimate on screen, from calculated tunings).
    BSC0512A: each tuning costs its term (asteptare_ms = tuner threshold told by probe; at 200 ms and rates from 10 MS
    upwards, like before, 0,18 s), and rates are those given to the program (rate_pasi, and in C band)."""
    if rate is None:
        rate = rate_pasi(trepte, lista, cunoscute)
    n_cun, pe_rata = _acordari_pe_rata(lista, cunoscute, rate)
    baza = int(asteptare_ms or PASI_ASTEPTARE_MS)
    echivalent = sum(n * asteptare_pasi_ms(r, baza) for r, n in pe_rata.items()) / float(PASI_ASTEPTARE_MS)
    return int(len(lista or []) * PASI_SECUNDE_TRECERE + n_cun * PASI_SECUNDE_CUNOSCUT * max(1.0, baza / 200.0) +
               echivalent * PASI_SECUNDE_ACORDARE)


# BSC0512A (05.12.2026): circular polarization. Satellites with L/R (C band on 3,0E and others) all dropped: window
# had only H/V, so known L/R were cut (in_benzi, "known 0") and found carriers were written H/V. L is tuned with H
# voltage (18 V), R with V (13 V), like enigma2 (lib/dvb/sec.cpp) and the program (pune_lnb); so passes remain two
# per band, only their label matches the satellite catalog: "both" means the satellite pair, and in the window
# the row says "circular" when "both" switches to L and R (catalog has no H and V, but has L and R).
PERECHE_POL = {'H': 'L', 'V': 'R', 'L': 'H', 'R': 'V'}
ALEGERI_POL_CIRCULARE = (('ambele', N_('Circulară stângă și dreaptă')), ('H', N_('Numai circulară stângă')),
                         ('V', N_('Numai circulară dreaptă')))


def polarizari_catalog(cunoscute):
    """Polarization letters from satellite catalog (knowns in scanner form)."""
    return set(POLARIZARI[int(tp.get('polarisation') or 0) % 4] for tp in cunoscute or [])


def e_circular(cunoscute):
    """Satellite is circular: "both" switches to L and R (same rule as polarizari_potrivite, so window row
    and search say the same thing even on a mixed catalog)."""
    return polarizari_potrivite(['H', 'V'], cunoscute) == ['L', 'R']


def polarizari_potrivite(cerute, cunoscute):
    """Requested polarizations mapped to satellite polarizations: a polarization not in the catalog, but with a pair of the same
    voltage (H-L, V-R), switches to the pair. Without a catalog or when the satellite has it, it remains as requested."""
    are = polarizari_catalog(cunoscute)
    rez = []
    for p in _polarizari(cerute):
        q = PERECHE_POL[p] if are and p not in are and PERECHE_POL[p] in are else p
        if q not in rez:
            rez.append(q)
    return rez


_CATALOG_POL = {}


def alegeri_polarizari(antena=None):
    """"Polarizations" row (screen and web page): on a circular satellite, the same values ('both', 'H', 'V') are called
    left and right circular; otherwise as before."""
    poz = (antena or {}).get('pozitie')
    if poz is not None:
        if poz not in _CATALOG_POL:
            _CATALOG_POL[poz] = e_circular(_cunoscute_pentru(poz))
        if _CATALOG_POL[poz]:
            return [(c, _t(n)) for c, n in ALEGERI_POL_CIRCULARE]
    return alegeri_traduse('polarizari')


def text_rotire(secunde):
    """How long dish rotation can take, like for satellite scans ("30 seconds", "one minute": ScanerSatelit)."""
    secunde = int(secunde or 0) or 60
    try:
        from Screens import ScanerSatelit as S
        return S.text_durata(secunde)
    except Exception:
        return text_durata(secunde)


def text_durata(secunde):
    """'about a minute' / 'about 4 minutes' (singular without digit)."""
    minute = max(1, (int(secunde) + 59) // 60)
    return _t('cam un minut') if minute == 1 else _t('cam %d minute') % minute


# ---------------------------------------------------------------- user choices (same on TV and in web)
ALEGERI = {
    'golire': (('no', N_('Nu')), ('yes', N_('Da')), ('yes_hold_feeds', N_('Da (păstrează sursele)'))),
    'curata': (('0', N_('Nu')), ('1', N_('Da'))),
    'banda': (('toata', N_('Toată banda (joasă și înaltă)')), ('joasa', N_('Numai banda joasă')),
              ('inalta', N_('Numai banda înaltă'))),
    'polarizari': (('ambele', N_('Orizontală și verticală')), ('H', N_('Numai orizontală')),
                   ('V', N_('Numai verticală'))),
    # '100': and rates below 1 MSym/s (Silviu, SF8008: 285 kSym/s on 19.2E), only on tuners that declare them; slower.
    'rata_min': (('0', N_('Oricare')), ('100', N_('Și sub 1 MSym/s (mai lent)')), ('1000', N_('1 MSym/s')),
                 ('2000', N_('2 MSym/s')), ('5000', N_('5 MSym/s'))),
    # steps: user chooses how detailed; default is the safest.
    'trepte': (('1', N_('1: toată banda o dată')), ('2', N_('2: și golurile benzii')),
               ('3', N_('3: golurile de două ori'))),
}
# what the chosen step does, briefly, under choices.
TEXTE_TREPTE = {
    1: N_('Treapta 1: toată banda o dată, apoi numai unde lipsește un transponder cunoscut.'),
    2: N_('Treapta 2: și toate golurile benzii, căutate din nou în ferestre înguste.'),
    3: N_('Treapta 3: golurile încă o dată, cu alte margini. Cea mai sigură și cea mai lungă.'),
}
# 0.8.0 (BSH1): on a tuner without manufacturer blind scan, steps mean how many rates are attempted.
TEXTE_TREPTE_PASI = {
    1: N_('Treapta 1: transponderele cunoscute, apoi ratele cele mai folosite (27500, 22000, 30000).'),
    2: N_('Treapta 2: și alte șase rate obișnuite, între 20000 și 31000.'),
    3: N_('Treapta 3: aproape toate ratele între 19600 și 34000. Cea mai sigură și cea mai lungă.'),
}
# BSC0512A: in C band rates are different (RATE_PASI_C and satellite catalog)
TEXTE_TREPTE_PASI_C = {
    1: N_('Treapta 1: transponderele cunoscute, apoi ratele mari din banda C (26000-30000) și ale satelitului peste 10000.'),
    2: N_('Treapta 2: și ratele 13000-14400 și ale satelitului peste 7000.'),
    3: N_('Treapta 3: și ratele 6000-7200 și ale satelitului peste 5000. Cea mai sigură și cea mai lungă.'),
}
TEXT_PASI = N_('Tunerul acestui receptor nu are căutare oarbă proprie, așa că o fac pas cu pas.')
TEXT_DRIVER = N_('Tunerul declară căutare oarbă proprie. Încerc driverul și fără catalog; dacă nu găsește purtătoare, continui pas cu pas.')
# below this rate (kSym/s), blind scan requests the program to lower the floor (--min-rate).
RATA_MIC_KSYM = 1000
# last choices, as far as the interface goes (screen and web page start from them).
ULTIMELE = {'banda': 'toata', 'polarizari': 'ambele', 'rata_min': '0', 'trepte': '3', 'golire': 'no', 'curata': '0',
            'manual': '0', 'intervale': '', 'frecventa_min': '', 'frecventa_max': '', 'rata_max': ''}
LIMITE = ('frecventa_min', 'frecventa_max', 'rata_max')
ALEGERI['manual'] = (('0', N_('Nu')), ('1', N_('Da')))


def alegeri_traduse(cheie):
    return [(c, _t(n)) for c, n in ALEGERI[cheie]]


def valoare_buna(cheie, valoare):
    if cheie in LIMITE:
        if valoare == '':
            return True
        text = str(valoare)
        if len(text) > 5 or not text.isascii() or not text.isdecimal():
            return False
        return 100 <= int(text) <= 70000 if cheie == 'rata_max' else 1 <= int(text) <= 40000
    if cheie == 'intervale':
        return isinstance(valoare, str) and len(valoare) <= 2048
    return valoare in [c for c, _n in ALEGERI.get(cheie, ())]


def cerere_din(config):
    """Choices (screen or web page) -> search request (passes). 0.7.7 (WLD): config['position'] = satellite chosen in
    "Satelit" row (pozitia_din), passed in request so porneste_pe_receptor gives it to antenna()."""
    pol = config.get('polarizari') or 'ambele'
    rez = {'banda': config.get('banda') or 'toata', 'polarizari': ['H', 'V'] if pol == 'ambele' else [pol],
           'rata_min': int(config.get('rata_min') or 0), 'trepte': trepte_din(config.get('trepte')),
           'golire': config.get('golire', 'no')}
    rez['curata'] = str(config.get('curata', '0')) == '1'
    rez['manual'] = str(config.get('manual', '0')) == '1'
    rez['intervale'] = str(config.get('intervale', ''))
    for cheie in LIMITE:
        if config.get(cheie):
            rez[cheie] = config[cheie]
    poz = pozitie_din(config.get('pozitie'))
    if poz is not None:
        rez['pozitie'] = poz
    A = modul_avansata()
    av = A.citeste()
    if av['activ']:
        rez.update(avansata=av, polarizari=av['polarizari'], rata_min=av['rata_min'], trepte=A.MODURI[av['mod']])
    return rez


def pozitie_din(valoare):
    """Chosen satellite (orbital position in tenths of a degree, 0-3599) from screen or web page; None = none chosen (empty,
    unknown), meaning the current satellite: the one the antenna is on (of the active channel)."""
    try:
        poz = int(valoare)
    except (TypeError, ValueError):
        return None
    return poz if 0 <= poz < 3600 else None


def trepte_din(valoare):
    try:
        return max(1, min(3, int(valoare)))
    except (TypeError, ValueError):
        return 3


def text_satelit(antena):
    return antena.get('nume') or _t('cel pe care stă antena acum')


def _plan_pasi(cerere, pregatit, catalog):
    """Estimate using the catalog and rates available for these passes."""
    lista = pregatit['treceri']
    cun = cunoscute_in_cautare(catalog, pregatit['benzi'], pregatit['polarizari'])
    minim = prag_rata(cerere.get('rata_min'), cerere.get('tuner_descriere', ''))
    maxim = pregatit.get('rata_max', 0)
    av = cerere.get('avansata')
    if maxim:
        cun = peste_prag(cun, minim, rata_max=maxim)
        if av:
            A = modul_avansata()
            cun = [tp for tp in cun if A.accepta(tp, av)]
    rate = rate_pasi(cerere.get('trepte'), lista, cun)
    return cun, _rate_cerute(rate, minim, maxim, av)


def text_previzualizare(antena, config):
    """What will be searched and how long it takes, or why it is not possible (same text on TV and page)."""
    if antena.get('motiv'):
        return antena['motiv']
    cerere = cerere_din(config)
    cerere['tuner_descriere'] = antena.get('tuner_descriere', '')
    # BSC0512A: on a circular satellite "both" means L and R (same passes, different label).
    catalog = _cunoscute_pentru(antena.get('pozitie'))
    cerere['polarizari'] = polarizari_potrivite(cerere['polarizari'], catalog)
    pregatit = treceri(cerere, antena.get('osc'))
    if pregatit.get('eroare'):
        return pregatit['eroare']
    n = len(pregatit['treceri'])
    trepte = trepte_din(cerere.get('trepte'))
    if (antena.get('vuplus') or {}).get('standard'):
        text = _t(N_('Căutare prin acord DVB, cel mult %s. La limita de timp păstrezi rezultatele parțiale. '
                     'Sunt afișate numai purtătoarele prinse de tuner.')) % text_durata(PASI_TIMP_MAX_S)
    elif antena.get('fel') == FEL_PASI:
        cunoscute, rate = _plan_pasi(cerere, pregatit, [] if cerere['curata'] else catalog)
        text = _t('Treceri (bandă × polarizare): %d. Durata: %s.') % (
            n, text_durata(estimare_pasi_s(pregatit['treceri'], cunoscute, trepte, rate,
                                           asteptare_ms=antena.get('asteptare_ms'))))
        if pregatit.get('rata_max'):
            text += ' ' + _t('Rata până la (kS/s)') + ' ' + str(pregatit['rata_max'])
        elif not cerere['curata']:
            # The step descriptions include catalog transponders and their rates.
            trepte_text = TEXTE_TREPTE_PASI_C if banda_c_in(pregatit['treceri']) else TEXTE_TREPTE_PASI
            text += ' ' + _t(trepte_text[trepte])
        text += ' ' + _t(TEXT_DRIVER if antena.get('driver_oarba') else TEXT_PASI)
    else:
        text = _t('Treceri (bandă × polarizare): %d. Durata: %s.') % (
            n, text_durata(estimare_s(n, trepte, config.get('rata_min'), antena.get('tuner_descriere', ''))))
        if antena.get('driver_oarba'):
            text += ' ' + _t(N_('Tunerul declară căutare oarbă proprie.'))
        if not cerere['curata'] or trepte != 1:
            text += ' ' + _t(TEXTE_TREPTE[trepte])
    if cerere['curata']:
        text += ' ' + _t(N_('Căutare oarbă curată: numai purtătoarele măsurate, fără catalog. Ratele sub 1 MSym/s se caută numai dacă le alegi separat.'))
    # 0.7.7 (WLD): satellites behind a switch are chosen in "Satelit" row; note remains at motor (dish does not
    # rotate) and when no other satellite can be chosen (unknown switching, Vu+ adapter)
    # 0.7.7 (M30): at motor the satellite is also chosen in row; dish rotates before search
    if antena.get('rotire'):
        text += ' ' + _t('Antena se rotește spre %s (până la %s).') % (antena.get('nume') or text_satelit({}),
                                                                       text_rotire(antena.get('secunde_rotire')))
    elif len(antena.get('sateliti') or []) > 1 and len(antena.get('alegeri') or []) < 2:
        text += ' ' + _t('Antena nu se mișcă: pentru alt satelit, pornește întâi un canal de pe el.')
    if config.get('golire') in ('yes', 'yes_hold_feeds'):
        text += ' ' + _t('La scanarea canalelor se înlocuiește lista veche numai de pe satelitul căutat.')
    return text


# ---------------------------------------------------------------- transponders: same, known, not found
def toleranta_khz(a, b):
    rate = [int(x.get('symbol_rate') or 0) for x in (a, b) if int(x.get('symbol_rate') or 0) > 0]
    r = min(rate) if rate else 0
    if 0 < r < 4000000:
        return max(50, r // 2000)
    return max(TOLERANTA_MIN_KHZ, r // 4000)


def la_fel(a, b):
    """Match polarization, rate and frequency; keep adjacent narrow carriers."""
    ra, rb = int(a.get('symbol_rate') or 0), int(b.get('symbol_rate') or 0)
    if a.get('driver_centru_if') and b.get('driver_centru_if'):
        r = min(ra, rb)
        return r > 0 and int(a['polarisation']) == int(b['polarisation']) and \
            abs(ra - rb) * 100 <= r and abs(int(a['frequency']) - int(b['frequency'])) * 100000 < r * 135
    if ra > 0 and rb > 0 and abs(ra - rb) > max(100000, min(ra, rb) // 10):
        return False
    return int(a['polarisation']) == int(b['polarisation']) and \
        abs(int(a['frequency']) - int(b['frequency'])) <= toleranta_khz(a, b)


def corecteaza_circular(tp, osc, catalog):
    """Resolve the two RF interpretations of one IF on a shared L/R cable."""
    if not getattr(osc, 'circular', False) or not catalog or int(tp['polarisation']) not in (2, 3):
        return tp
    rate = int(tp.get('symbol_rate') or 0)
    if rate <= 0:
        return tp
    pol = int(tp['polarisation'])
    frequency = int(tp['frequency'])
    delta = osc[0] - osc[1]  # LO(R) - LO(L), high-side injection
    mirror = frequency + (delta if pol == 2 else -delta)
    matches = set()
    for c in catalog:
        p = int(c['polarisation'])
        if p not in (2, 3):
            continue
        if p == pol and la_fel(tp, c):
            return tp
        sr = int(c.get('symbol_rate') or 0)
        if sr <= 0 or abs(rate - sr) * 100 > min(rate, sr):
            continue
        measured = frequency if p == pol else mirror
        offset = abs(measured - int(c['frequency']))
        if offset <= toleranta_khz(tp, c):
            freq = measured
        elif tp.get('driver_centru_if') and offset <= 8000 and offset * 100000 < min(rate, sr) * 135:
            # A zero-rate driver slice can keep the displaced peak and drop the
            # accurate one. Limit recovery to one default step and one carrier.
            freq = int(c['frequency'])
        else:
            continue
        # Multiple streams at one frequency count as a single carrier.
        matches.add((p, int(c['frequency']), freq))
        if len(matches) > 1:
            return tp
    if not matches:
        return tp
    p, _, freq = matches.pop()
    return dict(tp, frequency=freq, polarisation=p)


class _Index(object):
    """Quick search 'is it in the list?' (on receiver: ~100 satellites x ~100 transponders)."""

    def __init__(self, lista):
        self._pe_pol = {}
        for t in lista:
            self._pe_pol.setdefault(int(t['polarisation']), []).append(t)
        self._chei = {}
        for p, l in self._pe_pol.items():
            l.sort(key=lambda x: int(x['frequency']))
            self._chei[p] = [int(x['frequency']) for x in l]

    def gaseste(self, tp):
        p = int(tp['polarisation'])
        chei = self._chei.get(p)
        if not chei:
            return None
        f = int(tp['frequency'])
        i = bisect.bisect_left(chei, f - 13000)    # highest tolerance: 50 MSym/s / 4 = 12.5 MHz.
        lista = self._pe_pol[p]
        cel_mai_bun, dif = None, None
        while i < len(chei) and chei[i] <= f + 13000:
            if la_fel(tp, lista[i]):
                d = abs(chei[i] - f)
                if dif is None or d < dif:
                    cel_mai_bun, dif = lista[i], d
            i += 1
        return cel_mai_bun


def in_benzi(tp, benzi, polarizari):
    """Transponder falls into searched bands and polarizations (at least 2 MHz from edge)."""
    if POLARIZARI[int(tp['polarisation']) % 4] not in polarizari:
        return False
    f = int(tp['frequency'])
    pol = POLARIZARI[int(tp['polarisation']) % 4]
    return any(_banda_polarizare(b, pol) and
               b['real_start'] + (0 if b.get('manual') else 2000) <= f <=
               b['real_stop'] - (0 if b.get('manual') else 2000) for b in benzi)


def cunoscute_in_cautare(cunoscute, benzi, polarizari):
    """Knowns (scanner-format dicts) that fall into what is being searched, without duplicates, by frequency."""
    rez = []
    for tp in sorted(cunoscute or [], key=lambda x: (int(x['frequency']), int(x['polarisation']))):
        if in_benzi(tp, benzi, polarizari) and not any(la_fel(tp, r) for r in rez[-4:]):
            rez.append(tp)
    return rez


# BSC0512A (AS554): same carrier seen also on the pair circular polarization (leakage between L and R): at +-r/2 and rate
# +-2% of one found on the other polarization. Only one is kept: the one with better quality by at least
# CALITATE_SCURGERE (on 0-255, like the program); a known one from catalog on its polarization is always kept. L-R only: in
# linear Ku there are real transponders on the same frequency and rate on H and V.
CALITATE_SCURGERE = 24


def geaman_pol(tp, gasite):
    """Carrier index from those found on the paired polarization that is likely the same as tp, or None."""
    pol = int(tp['polarisation']) % 4
    if pol < 2:
        return None
    f, r = int(tp['frequency']), int(tp.get('symbol_rate') or 0)
    for i, g in enumerate(gasite):
        if int(g['polarisation']) % 4 != pol ^ 1:
            continue
        rg = int(g.get('symbol_rate') or 0)
        rm = max(r, rg)
        if rm > 0 and 2 * abs(int(g['frequency']) - f) <= rm // 1000 and abs(r - rg) * 50 <= rm:
            return i
    return None


def negasite(cunoscute, gasite):
    idx = _Index(gasite)
    return [c for c in cunoscute if idx.gaseste(c) is None]


def ferestre_a_doua(lipsa, benzi):
    """Second pass: window ±max(6 MHz, 0.7 x rate) around each unfound known, in its band IF, cut
    to 950-2150; windows that touch (same polarization, same band) are merged. Returns passes."""
    pe_cheie = {}
    for tp in lipsa:
        f = int(tp['frequency'])
        # band where the transponder is furthest from edges (in the overlap at threshold, whichever).
        pol = POLARIZARI[int(tp['polarisation']) % 4]
        potrivite = [b for b in benzi if _banda_polarizare(b, pol) and b['real_start'] <= f <= b['real_stop']]
        if not potrivite:
            continue
        b = max(potrivite, key=lambda x: min(f - x['real_start'], x['real_stop'] - f))
        jumatate = max(FEREASTRA_MIN_KHZ, int(tp.get('symbol_rate') or 0) * FEREASTRA_ZECIMI // 10000)
        a1, a2 = if_din_real(f - jumatate, b['lo']), if_din_real(f + jumatate, b['lo'])
        a, c = max(IF_MIN_KHZ, min(a1, a2)), min(IF_MAX_KHZ, max(a1, a2))
        if b.get('manual'):
            a, c = max(a, b['if_start']), min(c, b['if_stop'])
        if a >= c:
            continue
        pol = POLARIZARI[int(tp['polarisation']) % 4]
        pe_cheie.setdefault((b['cheie'], pol), (b, []))[1].append((a, c))
    rez = []
    for (cheie, pol), (b, intervale) in sorted(pe_cheie.items()):
        unite = []
        for a, c in sorted(intervale):
            if unite and a <= unite[-1][1]:
                unite[-1] = (unite[-1][0], max(unite[-1][1], c))
            else:
                unite.append((a, c))
        for a, c in unite:
            rez.append({'pol': pol, 'cod_pol': POLARIZARI.index(pol), 'banda': cheie, 'lo': b['lo'], 'ton': b['ton'],
                        'if_start': a, 'if_stop': c})
    return rez


def jumatate_ocupata_khz(tp):
    """Half the width occupied by the carrier: rate x 1.35 / 2 (rolloff 0.35), in kHz; at least 0.7 MHz."""
    return max(700, int(tp.get('symbol_rate') or 0) * 27 // 40000)


def goluri(gasite, benzi, polarizari):
    """Places in searched bands and polarizations not covered by any found carrier: [(band, pol, real_start,
    real_stop)] in kHz, only those wider than GOL_MIN_KHZ."""
    rez = []
    for b in benzi:
        for pol in polarizari:
            if not _banda_polarizare(b, pol):
                continue
            cod = POLARIZARI.index(pol)
            ocupat = sorted((int(t['frequency']) - jumatate_ocupata_khz(t), int(t['frequency']) + jumatate_ocupata_khz(t))
                            for t in gasite if int(t['polarisation']) == cod)
            cur = b['real_start']
            for a, c in ocupat:
                if c <= cur:
                    continue
                if a - cur >= GOL_MIN_KHZ and a > cur:
                    rez.append((b, pol, cur, min(a, b['real_stop'])))
                cur = max(cur, c)
                if cur >= b['real_stop']:
                    break
            if b['real_stop'] - cur >= GOL_MIN_KHZ:
                rez.append((b, pol, cur, b['real_stop']))
    return [g for g in rez if g[3] - g[2] >= GOL_MIN_KHZ]


def ferestre_goluri(lista_goluri, decalaj_khz=0):
    """Passes covering gaps: windows of FEREASTRA_GOL_KHZ, from PAS_GOL_KHZ to PAS_GOL_KHZ (each place seen
    twice, with different edges), with MARGINE_GOL_KHZ over neighboring carriers, in band IF, cut
    at 950-2150 MHz. decalaj_khz moves window start (third pass)."""
    rez = []
    vazute = set()
    for b, pol, a, c in lista_goluri:
        a, c = a - MARGINE_GOL_KHZ, c + MARGINE_GOL_KHZ
        if c - a <= FEREASTRA_GOL_KHZ:
            bucati = [(a, c)]
        else:
            bucati = []
            x = a - (decalaj_khz % PAS_GOL_KHZ if decalaj_khz else 0)
            while x < c:
                bucati.append((max(a, x), min(c, x + FEREASTRA_GOL_KHZ)))
                if x + FEREASTRA_GOL_KHZ >= c:
                    break
                x += PAS_GOL_KHZ
        for r1, r2 in bucati:
            i1, i2 = if_din_real(r1, b['lo']), if_din_real(r2, b['lo'])
            s, e = max(IF_MIN_KHZ, b['if_start'], min(i1, i2)), min(IF_MAX_KHZ, b['if_stop'], max(i1, i2))
            if e - s < GOL_MIN_KHZ or (b['cheie'], pol, s, e) in vazute:
                continue
            vazute.add((b['cheie'], pol, s, e))
            rez.append({'pol': pol, 'cod_pol': POLARIZARI.index(pol), 'banda': b['cheie'], 'lo': b['lo'],
                        'ton': b['ton'], 'if_start': s, 'if_stop': e})
    return rez


def treceri_etapa(etapa, cunoscute, gasite, benzi, polarizari):
    """Passes of stage 2 (unfound known windows + all gaps) or 3 (remaining gaps, with shifted
    windows), in order of band, polarization and frequency (fewest LNB switches)."""
    lista = []
    if etapa == 2:
        lista += ferestre_a_doua(negasite(cunoscute, gasite), benzi)
    lista += ferestre_goluri(goluri(gasite, benzi, polarizari), PAS_GOL_KHZ // 2 if etapa >= 3 else 0)
    ordine = dict((b['cheie'], i) for i, b in enumerate(benzi))
    lista.sort(key=lambda t: (ordine.get(t['banda'], 0), t['pol'], t['if_start']))
    # Keep different edges for weak carriers; remove only identical windows.
    vazute, unice = set(), []
    for t in lista:
        cheie = (t['pol'], t['ton'], t['lo'], t['if_start'], t['if_stop'])
        if cheie not in vazute:
            vazute.add(cheie)
            unice.append(t)
    return unice


def identifica_satelit(gasite, candidati, ales=None):
    """Satellite the dish is on, from found transponders: the one whose knowns match the most. candidates:
    {position: [knowns]}. Returns (position, matches, ranking [(matches, position)]). Chosen satellite remains
    when there is no other clearly better one (twice as many matches and at least POTRIVITE_MIN)."""
    clasament = []
    for poz, lista in (candidati or {}).items():
        idx = _Index(lista)
        clasament.append((sum(1 for g in gasite if idx.gaseste(g) is not None), poz))
    clasament.sort(key=lambda x: (-x[0], x[1]))
    pe_poz = dict((p, n) for n, p in clasament)
    if not clasament:
        return ales, 0, clasament
    n_bun, poz_bun = clasament[0]
    n_ales = pe_poz.get(ales, 0) if ales is not None else 0
    if ales is not None and (n_bun < POTRIVITE_MIN or n_bun < 2 * max(1, n_ales)):
        return ales, n_ales, clasament
    if n_bun < POTRIVITE_MIN:
        return ales, n_ales, clasament
    return poz_bun, n_bun, clasament


# ---------------------------------------------------------------- reading program rows
def citeste_eveniment(linie):
    """A protocol row -> dict with 'type' and its fields, or None when the row is not ours (platform library
    also writes to the same output). Types: profile, started, pass, progress, tp, log, done, stopped,
    error, probe."""
    parti = (linie or '').split()
    if not parti:
        return None
    cap = parti[0]
    try:
        if cap == 'TP' and len(parti) >= 7:
            pol = parti[4]
            if pol not in POLARIZARI:
                return None
            ev = {'tip': 'tp', 'frecventa': int(parti[1]), 'rata_ksym': int(parti[2]), 'sistem': int(parti[3]),
                  'pol': pol, 'if_khz': int(parti[5]), 'calitate': int(parti[6])}
            if len(parti) == 9 and parti[7] == 'DRIVER' and int(parti[8]) > 0:
                ev['driver_centru_if'] = int(parti[8])
            if len(parti) == 13 and parti[7] == 'DVB' and ev['sistem'] in (0, 1):
                valori = [int(x) for x in parti[8:]]
                if (valori[0] in range(10) and valori[1] in (1, 2) and valori[2] in (0, 1, 2)
                        and valori[3] in (0, 1, 2, 3) and valori[4] in (0, 1, 2)):
                    ev['parametri_dvb'] = dict(zip(('fec', 'modulation', 'inversion', 'rolloff', 'pilot'), valori))
                    ev['parametri_dvb']['system'] = ev['sistem']
            return ev
        if cap == 'PROGRES' and len(parti) >= 3:
            return {'tip': 'progres', 'procent': max(0, min(100, int(parti[1]))), 'gasite': int(parti[2])}
        if cap == 'FRECVENTA' and len(parti) == 2:
            return {'tip': 'frecventa', 'khz': int(parti[1])}
        if cap == 'TRECERE' and len(parti) >= 6:
            return {'tip': 'trecere', 'nr': int(parti[1]), 'pol': parti[2], 'ton': int(parti[3]),
                    'if_start': int(parti[4]), 'if_stop': int(parti[5])}
        if cap == 'PORNIT' and len(parti) >= 3:
            return {'tip': 'pornit', 'treceri': int(parti[1]), 'latime_khz': int(parti[2])}
        if cap == 'JURNAL' and len(parti) >= 2:
            return {'tip': 'jurnal', 'cuvant': parti[1], 'valori': parti[2:]}
        if cap in ('GATA', 'OPRIT') and len(parti) >= 3:
            return {'tip': cap.lower(), 'gasite': int(parti[1]), 'durata_ms': int(parti[2])}
        if cap == 'EROARE' and len(parti) >= 2:
            return {'tip': 'eroare', 'cod': parti[1], 'text': ' '.join(parti[2:])}
        if cap == 'SONDA' and len(parti) >= 2:
            return {'tip': 'sonda', 'cod': int(parti[1]), 'text': ' '.join(parti[2:])}
        if cap == 'PROFIL' and len(parti) >= 7:
            return {'tip': 'profil', 'port': int(parti[1]), 'i2c': int(parti[2]), 'adr_demod': parti[3],
                    'tuner': parti[4], 'adr_tuner': parti[5], 'gpio': parti[6]}
    except (ValueError, IndexError):
        return None
    return None


def transponder_gasit(ev, orbpos):
    """An 'tp' event -> found transponder, in scanner format (frequency kHz, symbol_rate Sym/s, polarisation 0..3),
    plus quality. 0.8.0 (AMR4): also the system told by the program ('sistem_cautare': 0 DVB-S, 1 DVB-S2, -1 unknown; on
    /dev/hife path and at Vu+ adapter the chip gives it, on library path it does not). DVB extension of standard tuning
    keeps read parameters separate; old protocol remains without measured FEC/modulation."""
    rez = {'frequency': int(ev['frecventa']), 'symbol_rate': int(ev['rata_ksym']) * 1000,
            'polarisation': POLARIZARI.index(ev['pol']), 'orbital_position': int(orbpos) if orbpos is not None else 0,
            'calitate': int(ev.get('calitate') or 0), 'sistem_cautare': int(ev.get('sistem', -1))}
    if ev.get('parametri_dvb'):
        rez['parametri_cautare'] = dict(ev['parametri_dvb'])
    if ev.get('driver_centru_if'):
        rez['driver_centru_if'] = int(ev['driver_centru_if'])
        rez['driver_if'] = int(ev['if_khz'])
    return rez


def mesaj_eroare(cod):
    return _t(MESAJE_EROARE.get(cod, MESAJ_EROARE_ALTA))


# ---------------------------------------------------------------- list from the end
CHEI_SCANARE = ('frequency', 'symbol_rate', 'polarisation', 'fec', 'inversion', 'orbital_position', 'system',
                'modulation', 'rolloff', 'pilot', 'is_id', 'pls_mode', 'pls_code', 't2mi_plp_id', 't2mi_pid')
NIT_INFORMATIV = 128  # eComponentScan.hdsNitInformativ: NIT reading without search extension.


def _curat(tp):
    return dict((k, tp[k]) for k in CHEI_SCANARE if k in tp)


def din_cautare(tp, orbpos):
    """Measured parameters of standard tuning, or DVB-S Auto form of old protocol without FEC."""
    rez = {'frequency': int(tp['frequency']), 'symbol_rate': int(tp['symbol_rate']),
            'polarisation': int(tp['polarisation']), 'fec': FEC_AUTO, 'inversion': 2,
            'orbital_position': int(orbpos), 'system': SISTEM_DVB_S, 'modulation': MODULATIE_QPSK, 'rolloff': 0,
            'pilot': 2}
    rez.update(tp.get('parametri_cautare') or {})
    return rez


def masurata(tp, index):
    gasita = index.gaseste(tp)
    if gasita is not None:
        return gasita
    # Catalog might have the wrong rate. A single measurement at the same frequency/polarization replaces it.
    vecine = [g for g in index._pe_pol.get(int(tp['polarisation']), ())
              if abs(int(g['frequency']) - int(tp['frequency'])) <= 500]
    return vecine[0] if len(vecine) == 1 else None


def randuri(cunoscute, gasite, rata_min=0, gata=False, oprita=False):
    """List on screen and page, by frequency: [{"tp", "status"}], status = 'found' (known, found), 'new'
    (found, not in list), 'known' (not yet found), at the end 'not found', and after a stopped search
    'unverified' (might not have reached it). New ones below minimum rate are not shown."""
    idx = _Index(gasite)
    lipsa = 'neverificat' if oprita else ('negasit' if gata else 'cunoscut')
    rez = []
    for c in cunoscute:
        g = masurata(c, idx)
        if int((g if g is not None else c)['symbol_rate']) < prag_rata(rata_min) * 1000:
            continue
        rez.append({'tp': g if g is not None else c, 'tp_lista': c,
                    'provenienta': 'cautare+lista' if g is not None else 'lista',
                    'stare': 'gasit' if g is not None else lipsa})
    idx_c = _Index([r['tp'] for r in rez])
    for g in gasite:
        if idx_c.gaseste(g) is None and int(g['symbol_rate']) >= prag_rata(rata_min) * 1000:
            rez.append({'tp': g, 'stare': 'nou', 'provenienta': 'cautare'})
    rez.sort(key=lambda r: (int(r['tp']['frequency']), int(r['tp']['polarisation'])))
    return rez


def pentru_scanare(cunoscute, gasite, orbpos, rata_min=0, lasate=()):
    """What 'Scan channels' receives: knowns and new ones over search floor. Measured
    frequency and rate win over catalog. Scanner format Screens/ScanerSatelit.in_parametri. 0.8.0
    (AMR4): left = keys (cheie_tp) of new ones that the user does not keep in report; from factory none, so
    list is the one from before."""
    lasate = set(lasate or ())
    rez = []
    idx_g = _Index(gasite)
    for c in cunoscute:
        tp = _curat(c)
        g = masurata(c, idx_g)
        if g is not None:
            for k in ('frequency', 'symbol_rate', 'polarisation'):
                tp[k] = int(g[k])
            tp.update(g.get('parametri_cautare') or {})
        if int(tp['symbol_rate']) >= prag_rata(rata_min) * 1000:
            rez.append(tp)
    idx_c = _Index(rez)
    for g in gasite:
        if idx_c.gaseste(g) is None and int(g['symbol_rate']) >= prag_rata(rata_min) * 1000 and \
                cheie_tp(g) not in lasate:
            rez.append(din_cautare(g, orbpos))
    for tp in rez:
        tp['orbital_position'] = int(orbpos)
    # Some drivers leave FEC_AUTO in readback even after S2 lock. We do not call it measured FEC and do not send
    # Auto to the kernel requesting real FEC: we give legal tuning variants at the same measured carrier, once in the report.
    de_completat = set(cheie_tp(g) for g in gasite if (g.get('parametri_cautare') or {}).get('system') == 1
                       and (g.get('parametri_cautare') or {}).get('fec') == 0)
    scanare = []
    for tp in rez:
        if cheie_tp(tp) in de_completat and tp.get('system') == 1 and tp.get('fec') == 0:
            variante = (7, 2, 3, 4, 6, 9) if tp.get('modulation') == 2 else (1, 7, 2, 3, 8, 4, 6, 9)
            for fec in variante:
                incercare = dict(tp)
                incercare['fec'] = fec
                scanare.append(incercare)
        else:
            scanare.append(tp)
    return scanare


def text_tp(tp):
    return _t('%d MHz, %s, %d kSym/s') % (int(tp['frequency']) // 1000, POLARIZARI[int(tp['polarisation']) % 4],
                                         int(tp['symbol_rate']) // 1000)


TEXTE_STARE = {'gasit': N_('găsit prin căutare, și în listă'), 'nou': N_('găsit prin căutare, nou'),
               'cunoscut': N_('din listă, se caută'), 'negasit': N_('din listă, negăsit'),
               'neverificat': N_('neverificat')}


def text_stare(stare):
    return _t(TEXTE_STARE.get(stare, stare))


# ---------------------------------------------------------------- report by sections (0.8.0, AMR4)
# While search runs, ONLY carriers found until then (newest at top, with
# system); at the end, separately and counted: new ones (user chooses what to keep; from factory all), found ones that
# were already in the list, those failed at tuning (tuned by "Scan channels" and without signal; blind search itself
# does not tune) and, at bottom, known ones from the list that search did not find. Same on TV and in /blind page.
SISTEM_TEXT = {0: 'DVB-S', 1: 'DVB-S2', 2: 'DVB-S2X'}
SECTIUNI = ('noi', 'in_lista', 'cazute', 'negasite')
TITLURI_SECTIUNI = {'noi': N_('Noi: %d'), 'in_lista': N_('Deja în listă: %d'), 'cazute': N_('Căzute la acordare: %d'),
                    'negasite': N_('Din listă, negăsite: %d'), 'neverificate': N_('Din listă, neverificate: %d'),
                    'incarcate': N_('Încărcate în lista de canale: %d')}
TEXT_PASTRAT = N_('se păstrează')
TEXT_LASAT = N_('nu se păstrează')
# while search runs, on TV: short status of a found carrier (row has little space, in any language).
TEXTE_GASITA = {'nou': N_('nou'), 'gasit': N_('în listă')}
# type of scan started from report (scaneaza_canalele -> Components/HdsScanareUltima, "type")
FEL_SCANARE = 'satelit/oarba'
# timer: how much longer the current step lasts, from its percentage (slices made by program) and time elapsed in it; only after enough
# has been gathered for the calculation to mean something.
PROCENT_MIN_ESTIMARE = 3
SECUNDE_MIN_ESTIMARE = 10


def cheie_tp(tp):
    """Key of a carrier (frequency in kHz and polarization): same on TV, on page and in user choice."""
    return '%d:%s' % (int(tp['frequency']), POLARIZARI[int(tp['polarisation']) % 4])


def text_sistem(tp):
    """'DVB-S' / 'DVB-S2' when program reported it, else '' (on library path the chip does not give it)."""
    try:
        return SISTEM_TEXT.get(int(tp.get('sistem_cautare', -1)), '')
    except (TypeError, ValueError):
        return ''


def gasite_pe_rand(cunoscute, gasite, rata_min=0):
    """While search runs: only carriers found so far, newest at top -> [{'tp', 'status' ('new' | 'found'), 'key',
    'system'}]. New ones below minimum rate are not shown (as in rows())."""
    idx_c = _Index(cunoscute)
    rez = []
    for g in reversed(gasite):
        nou = idx_c.gaseste(g) is None
        if nou and int(g['symbol_rate']) < int(rata_min or 0) * 1000:
            continue
        rez.append({'tp': g, 'stare': 'nou' if nou else 'gasit', 'cheie': cheie_tp(g), 'sistem': text_sistem(g)})
    return rez


def sectiuni(cunoscute, gasite, rata_min=0, gata=False, oprita=False, lasate=(), cazute=(), randuri_gata=None):
    """Report at the end: [(key, [rows])] in SECTIONS order (empty ones remain, with 0 rows), each row {'tp',
    'status', 'origin', 'key', 'system', 'choose', 'kept'} by frequency ('choose' only for new ones, the only
    ones the user can leave aside). Splitting is done at each call, from current knowns
    (after first stage the found satellite can change them). left: keys of new ones that the user does not keep;
    dropped: keys of found ones tuned without signal (cazute_la_acordare), which move to their section from
    any other. randuri_gata: rows() already calculated with same data (so it is not calculated twice)."""
    lasate, cazute = set(lasate or ()), set(cazute or ())
    rez = dict((k, []) for k in SECTIUNI)
    if randuri_gata is None:
        randuri_gata = randuri(cunoscute, gasite, rata_min, gata=gata, oprita=oprita)
    for r in randuri_gata:
        rand = dict(r, cheie=cheie_tp(r['tp']), sistem='', pastrat=False, alege=False)
        if r['provenienta'] == 'lista':
            rez['negasite'].append(rand)
            continue
        rand['sistem'] = text_sistem(r['tp'])
        if rand['cheie'] in cazute:
            rez['cazute'].append(rand)
        elif r['stare'] == 'nou':
            rand['pastrat'] = rand['cheie'] not in lasate
            rand['alege'] = True
            rez['noi'].append(rand)
        else:
            rez['in_lista'].append(rand)
    return [(k, rez[k]) for k in SECTIUNI]


def titlu_sectiune(cheie, numar, oprita=False):
    """'New: 3' ...; after a stopped search remaining knowns are 'unverified' (might not have reached them)."""
    if cheie == 'negasite' and oprita:
        cheie = 'neverificate'
    return _t(TITLURI_SECTIUNI[cheie]) % int(numar)


def text_gasita(stare):
    """'new' / 'in list': short status of a found carrier, on TV, while search runs."""
    return _t(TEXTE_GASITA.get(stare, stare))


def text_pastrat(pastrat):
    return _t(TEXT_PASTRAT if pastrat else TEXT_LASAT)


def ora_iso(secunde):
    """ISO local time to the second, no timezone, like times in Components/HdsScanareUltima (time())."""
    return time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(secunde))


def cazute_la_acordare(scanare, gasite, orbpos=None, dupa=''):
    """Keys of found carriers that "Scan channels" tuned WITHOUT signal, from result of last scan
    (Components/HdsScanareUltima: each transponder tried, with 'signal'). Only scan started from this report:
    type FEL_SCANARE, started after search end (after: ora_iso of the end), on search satellite. Blind search
    does not tune, so before scan there is no dropped one. One tried once without signal and once with signal (two
    passes) is not dropped."""
    if not isinstance(scanare, dict) or scanare.get('fel') != FEL_SCANARE or not gasite:
        return set()
    if dupa and str(scanare.get('inceput') or '') < dupa:
        return set()
    fara, cu = [], []
    for t in scanare.get('transpondere') or []:
        try:
            pol = t.get('pol')
            if pol not in POLARIZARI or not t.get('f_khz'):
                continue
            if orbpos is not None and t.get('poz') is not None and int(t['poz']) != int(orbpos):
                continue
            tp = {'frequency': int(t['f_khz']), 'symbol_rate': int(t.get('sr') or 0) * 1000,
                  'polarisation': POLARIZARI.index(pol)}
        except (TypeError, ValueError, AttributeError):
            continue
        (cu if t.get('semnal') else fara).append(tp)
    if not fara:
        return set()
    idx_fara, idx_cu = _Index(fara), _Index(cu)
    return set(cheie_tp(g) for g in gasite if idx_fara.gaseste(g) is not None and idx_cu.gaseste(g) is None)


def ceas_text(secunde):
    """'3:07' (minutes:seconds), for timer."""
    secunde = max(0, int(secunde or 0))
    return '%d:%02d' % (secunde // 60, secunde % 60)


def incarcate_la_scanare(scanare, orbpos, dupa):
    """Carriers written by channel scan, separate from blind detection.
    A proper transponder ID exists in report only for m_new_channels. At
    error-free conclusion these passed through insertInto and flush.
    Signal alone or intention to keep does not prove loading."""
    if (not isinstance(scanare, dict) or scanare.get('fel') != FEL_SCANARE or
            scanare.get('stare') != 'terminata' or scanare.get('eroare') or
            str(scanare.get('inceput') or '') < dupa or orbpos is None):
        return []
    rez, vazute = [], set()
    for t in scanare.get('transpondere') or []:
        try:
            if not t.get('tp') or not t.get('semnal') or int(t.get('poz')) != int(orbpos):
                continue
            tp = {'frequency': int(t['f_khz']), 'symbol_rate': int(t['sr']) * 1000,
                  'polarisation': POLARIZARI.index(t['pol'])}
            if tp['frequency'] <= 0 or tp['symbol_rate'] <= 0:
                continue
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        cheie = cheie_tp(tp)
        if cheie not in vazute:
            vazute.add(cheie)
            sistem = t.get('sistem_sat', -1)
            if sistem in (SISTEM_DVB_S, SISTEM_DVB_S2):
                tp['system'] = sistem
            rez.append({'tp': tp, 'cheie': cheie, 'stare': 'gasit', 'provenienta': 'scanare',
                        'sistem': SISTEM_TEXT.get(sistem, ''), 'alege': False, 'pastrat': False})
    return sorted(rez, key=lambda r: (r['tp']['frequency'], r['tp']['polarisation']))


def casete(st):
    """DSG2 (14.11.2026): search boxes, on TV (Screens/ScanerOarba) and on /blind page: [(key,
    digit, label, small row)] from status(): Transponders (found, with new ones), Progress, Duration. [] when no
    search started or on error (then only status row remains, which says why). Same numbers as status row, which
    remains whole under boxes. 0.8.0 (AMR4): Duration is the timer (m:ss), and its small row says how much longer the
    current stage lasts, when it can be calculated (ramas_s)."""
    if not st or st.get('faza') in (None, NIMIC, EROARE):
        return []
    n = st.get('numere') or {}
    noi = int(n.get('noi') or 0)
    gasite = noi + int(n.get('gasite_cunoscute') or 0)
    ramas = st.get('ramas_s')
    return [('transp', '%d' % gasite, _t('Transpondere'), _t('new: %d') % noi),
            ('progres', '%d%%' % int(st.get('procent') or 0), _t(N_('Progres')), ''),
            ('durata', ceas_text(st.get('durata_s')), _t('Durata'),
             _t(N_('mai e %s')) % ceas_text(ramas) if ramas is not None else '')]


def _fir_hife_activ(nume):
    """On older kernels, /proc/<pid>/comm retains only 15 bytes."""
    import os
    for pid in os.listdir('/proc'):
        if not pid.isdigit():
            continue
        try:
            with open('/proc/%s/comm' % pid, 'rb') as f:
                if f.read().strip() in (nume, nume[:15]):
                    return True
        except (FileNotFoundError, ProcessLookupError):
            pass  # Process terminated after listing.
    return False


def _elibereaza_hife(hife, fortat=False):
    """After SIGKILL we cannot rely on the C program exit. Same
    SELECT, START pair with five zeros, only on the search port."""
    import os
    import struct
    port, nume = hife
    try:
        if not fortat and not _fir_hife_activ(nume):
            return True
        import fcntl
        fd = os.open('/dev/hife', os.O_RDWR | os.O_NONBLOCK)
        try:
            fcntl.ioctl(fd, 0x40046f67, struct.pack('=i', port))
            fcntl.ioctl(fd, 0xc0146f65, bytes(20))
        finally:
            os.close(fd)
        # Sometimes ioctl returns shortly before the thread disappears from /proc.
        # We do not repeat the command and do not wait indefinitely before ServiceScan.
        for _ in range(3):
            if not _fir_hife_activ(nume):
                return True
            time.sleep(0.01)
        return not _fir_hife_activ(nume)
    except OSError as e:
        print('[HdsCautareOarba] eliberare hife tuner %d: %s' % (port, e))
        return False


# ---------------------------------------------------------------- search
class Cautare(object):
    """A blind search: first program call (all passes), then, only if needed, second (narrow windows
    around unfound knowns). Status is read by screen and web page (status(), randuri_acum());
    listeners (adauga_ascultator) are called on any change.

    starter(argv, la_rand, la_iesire) -> process with stop() (clean shutdown request: SIGINT) and kill();
    la_rand(line) receives each line, la_iesire(code) the output. candidates: function () -> {position: [known]}
    for satellite detection (called once, at the end of the first pass).

    0.8.0 (AMR4): scanare_ultima: function () -> result of the last channel scan (JSON bytes or dictionary from
    Components/HdsScanareUltima), for tuning failures; clock listeners (adauga_ascultator_ceas) are called
    every second while the search is running (verify), so the timer runs even when the program is silent."""

    def __init__(self, pornitor, ceas=None, scanare_ultima=None, pe_fir=None):
        self._pornitor = pornitor
        self._pe_fir = pe_fir
        self._ceas = ceas or time.time
        self._scanare_ultima = scanare_ultima
        self._ascultatori = []
        self._ascultatori_ceas = []
        self._proces = None
        self.faza = NIMIC
        self._goleste()

    def _goleste(self):
        self._hife = None
        self._proces_jeton = getattr(self, '_proces_jeton', 0) + 1
        self.frecventa_curenta = None
        self._cazute_tinute = (None, None, set())
        self._incarcate_tinute = []
        self.etapa = 0
        self.trepte = 3
        self.cerere = {}
        self.osc = None
        self.orbpos = None
        self.orbpos_ales = None
        self.nume_satelit = ''
        self.benzi = []
        self._limite_rf = False
        self.polarizari = []
        self.treceri1 = []
        self.treceri2 = []
        self.treceri_etapa = []
        self._lot = []
        self._facute = 0
        self.cunoscute_toate = []
        self.cunoscute = []
        self.gasite = []
        self.procent = 0
        self.trecere = None
        self.nr_trecere = 0
        self.jurnal = []
        self.cod_eroare = ''
        self.mesaj = ''
        self.t_inceput = 0.0
        self.t_sfarsit = 0.0
        self.t_oprire = 0.0
        self.t_etapa = 0.0                # 0.8.0 (AMR4): when current step started (timer).
        self.lasate = set()               # 0.8.0 (AMR4): keys of new ones that the user does not keep.
        self.durata_program_ms = 0
        self.satelit_schimbat = False
        self._candidati = None
        self._nume_pozitii = {}
        self.secunde_rotire = 0
        self.opreste_rotirea = None       # put by receiver side in ROTATION phase: gives tuner back to rotation.

    # ---- ascultatori
    def adauga_ascultator(self, f):
        if f not in self._ascultatori:
            self._ascultatori.append(f)

    def scoate_ascultator(self, f):
        if f in self._ascultatori:
            self._ascultatori.remove(f)

    def _anunta(self):
        for f in list(self._ascultatori):
            try:
                f(self)
            except Exception as e:
                print('[HdsCautareOarba] ascultatorul: %s' % e)

    def adauga_ascultator_ceas(self, f):
        """0.8.0 (AMR4): f(search) every second while search runs (on-screen timer)."""
        if f not in self._ascultatori_ceas:
            self._ascultatori_ceas.append(f)

    def scoate_ascultator_ceas(self, f):
        if f in self._ascultatori_ceas:
            self._ascultatori_ceas.remove(f)

    def _anunta_ceas(self):
        for f in list(self._ascultatori_ceas):
            try:
                f(self)
            except Exception as e:
                print('[HdsCautareOarba] ascultatorul ceasului: %s' % e)

    # ---- boot
    def in_curs(self):
        return self.faza in IN_CURS

    def porneste(self, cerere, osc=None, orbpos=None, cunoscute=None, nume_satelit='', candidati=None,
                 nume_pozitii=None):
        """Start search. nume_pozitii: {position: name} for the found satellite. Returns None or the refusal text.
        From the ROTATION phase (antenna has reached the chosen satellite) it starts as usual."""
        if self.in_curs() and self.faza != ROTIRE:
            return _t('O căutare oarbă e deja în curs pe acest receptor.')
        cerere = dict(cerere)
        if cerere.get('avansata'):
            A = modul_avansata()
            try:
                av = A.valideaza(cerere['avansata'])
            except (ValueError, KeyError, TypeError):
                return _t('Verifică plajele și filtrele căutării.')
            cerere.update(avansata=av, polarizari=av['polarizari'], rata_min=av['rata_min'], trepte=A.MODURI[av['mod']])
        # BSC0512A: polarizations set to satellite ones (H-L, V-R); no effect when they arrive already matched.
        if cunoscute and not cerere.get('avansata'):
            cerere['polarizari'] = polarizari_potrivite(cerere.get('polarizari'), cunoscute)
        pregatit = treceri(cerere, osc)
        if pregatit.get('eroare'):
            return pregatit['eroare']
        self._goleste()
        self.cerere = dict(cerere, rata_max=pregatit.get('rata_max', 0))
        self.cerere['rata_min'] = prag_rata(cerere.get('rata_min'), cerere.get('tuner_descriere', ''))
        self.trepte = trepte_din(cerere.get('trepte'))
        self.osc = osc
        self.orbpos = self.orbpos_ales = orbpos
        self.nume_satelit = nume_satelit or ''
        self.benzi = pregatit['benzi']
        self._limite_rf = any(b.get('manual') for b in self.benzi)
        self.polarizari = pregatit['polarizari']
        self.treceri1 = pregatit['treceri']
        self.cunoscute_toate = [] if cerere.get('curata') else list(cunoscute or [])
        self.cunoscute = peste_prag(cunoscute_in_cautare(self.cunoscute_toate, self.benzi, self.polarizari),
                                   self.cerere.get('rata_min'), rata_max=self.cerere['rata_max'])
        if cerere.get('avansata'):
            A = modul_avansata()
            self.cunoscute = [t for t in self.cunoscute if A.accepta(t, cerere['avansata'])]
        self._candidati = None if cerere.get('curata') else candidati
        self._nume_pozitii = dict(nume_pozitii or {})
        self.t_inceput = self._ceas()
        # 0.7.8 (OB7): tuner, satellite and request switching, the first line of the search log (CALE_JURNAL), so that
        # support can see which tuner and which command the search used.
        self.jurnal.append((0, 'cerere', text_cerere(self.cerere, orbpos)))
        print('[HdsCautareOarba] cautarea: %s' % text_cerere(self.cerere, orbpos))
        return self._porneste_etapa(1, self.treceri1)

    def roteste(self, orbpos, nume_satelit='', secunde=0):
        """0.7.7 (M30): motor antenna rotates first towards chosen satellite (rotation is done by receiver side, via
        enigma2 tuning); screen and page show ROTATION phase, and start() follows when antenna has arrived. Returns
        None or refusal text."""
        if self.in_curs():
            return _t('O căutare oarbă e deja în curs pe acest receptor.')
        self._goleste()
        self.faza = ROTIRE
        self.orbpos = self.orbpos_ales = orbpos
        self.nume_satelit = nume_satelit or ''
        self.secunde_rotire = int(secunde or 0)
        self.t_inceput = self._ceas()
        self._anunta()
        return None

    def renunta(self, mesaj):
        """Search no longer starts (rotation could not take tuner, program refused): ERROR with given message."""
        self.opreste_rotirea = None
        self.faza = EROARE
        self.mesaj = mesaj or mesaj_eroare('')
        self.t_sfarsit = self._ceas()
        self._anunta()

    def _porneste_etapa(self, etapa, lista):
        """One stage = a list of passes, program data in groups of at most TRECERI_PE_CHEMARE."""
        self.etapa = etapa
        self.faza = CAUTA if etapa == 1 else A_DOUA
        self.t_etapa = self._ceas()
        self.treceri_etapa = list(lista)
        if etapa >= 2:
            self.treceri2 += list(lista)
        self._facute = 0
        self.procent = 0
        return self._porneste_lot()

    def _porneste_lot(self):
        self._hife = self._profil_hife = None
        self._lot = self.treceri_etapa[self._facute:self._facute + TRECERI_PE_CHEMARE]
        self.trecere = None
        self.nr_trecere = 0
        pasi = None
        if self.cerere.get('fel') == FEL_PASI:
            pasi = {'rate': rate_pasi(self.trepte, self._lot, self.cunoscute), 'cunoscute': self.cunoscute,
                    'trepte': self.trepte}
            if self.cerere.get('avansata'):
                pasi['rate_avansata'] = pasi['rate']
        argv = argv_program(self._lot, self.osc, self.cerere.get('tuner') or 0, self.cerere.get('timp_max'),
                            self.cerere.get('vuplus'), self.cerere.get('rata_min'), self.cerere.get('comutare'), pasi,
                            self.cerere['rata_max'], self.cerere.get('avansata'), self._limite_rf,
                            usb=self.cerere.get('usb'))
        if not self.cerere.get('avansata') and sari_sub1_gol(argv, self.etapa, self.cerere):
            argv.append('--sub1-sari-gol')
        try:
            self._proces_jeton += 1
            jeton = self._proces_jeton
            self._proces = self._pornitor(argv, lambda rand: self._rand_proces(jeton, rand),
                                         lambda cod=0: self._iesire_proces(jeton, cod))
        except Exception as e:
            print('[HdsCautareOarba] pornirea programului: %s' % e)
            self._proces = None
        if self._proces is None:
            self._termina(EROARE, cod='pornire')
            return self.mesaj
        self._anunta()
        return None

    # ---- program rows
    def _nu_e_scurgere(self, tp):
        """BSC0512A: False when tp is the leakage of a carrier found on the pair polarization (geaman_pol); when tp is clearly better,
        it replaces the other one (which was the leakage), except for a known one from the catalog on its polarization."""
        if getattr(self.osc, 'circular', False):
            return True
        i = geaman_pol(tp, self.gasite)
        if i is None:
            return True
        idx = _Index(self.cunoscute_toate)
        if idx.gaseste(tp) is not None:
            return True
        g = self.gasite[i]
        if int(tp.get('calitate') or 0) >= int(g.get('calitate') or 0) + CALITATE_SCURGERE and idx.gaseste(g) is None:
            self.jurnal.append((self.etapa, 'scurgere-inlocuita', '%d %s' % (int(g['frequency']),
                                                                             POLARIZARI[int(g['polarisation']) % 4])))
            del self.gasite[i]
            return True
        if len(self.jurnal) < 400:
            self.jurnal.append((self.etapa, 'scurgere-pol', '%d %s din %d %s' % (
                int(tp['frequency']), POLARIZARI[int(tp['polarisation']) % 4], int(g['frequency']),
                POLARIZARI[int(g['polarisation']) % 4])))
        return False

    def _rand_proces(self, jeton, linie):
        if jeton == self._proces_jeton and self.faza in (CAUTA, A_DOUA, OPRESTE):
            self._la_rand(linie)

    def _iesire_proces(self, jeton, cod):
        if jeton != self._proces_jeton:
            return
        self._proces_jeton += 1
        self._proces = None
        hife = self._hife
        if not hife:
            self._la_iesire(cod)
            return

        def verifica():
            return _elibereaza_hife(hife, fortat=bool(cod) or self.cod_eroare == 'blocat')

        def dupa(liber, eroare=None):
            if self._proces_jeton != jeton + 1:
                return
            if not liber:
                self.jurnal.append((self.etapa, 'hife-ocupat', str(eroare or hife[0])))
                self.cod_eroare = 'blocat'
            self._la_iesire(cod)

        # On the receiver we do not hold the interface in ioctl. The next
        # batch and listeners receive the result only after the tuner is released.
        if self._pe_fir:
            self._pe_fir(verifica, dupa)
        else:
            dupa(verifica())

    def _la_rand(self, linie):
        ev = citeste_eveniment(linie)
        if not ev:
            # 0.8.0 (BSH1): "PROFILE <port> steps <driver>": search runs on steps even when probe has not yet
            # answered at start; program makes gaps itself, so no stages of other paths.
            parti = (linie or '').split()
            if len(parti) >= 3 and parti[0] == 'PROFIL' and parti[2] == FEL_PASI:
                self.cerere['fel'] = FEL_PASI
            elif parti[:3] == ['PROFIL', str(self.cerere.get('tuner') or 0), 'hife']:
                nume = b'avl62x1_blindscan_thread' if 'AVL62X1' in linie else b'si2166_blindscan_thread'
                self._profil_hife = (int(parti[1]), nume)
            return
        tip = ev['tip']
        if tip == 'pornit':
            # PROFILE precedes the latch and SELECT. A refusal at startup
            # must not cancel another process's search.
            self._hife = self._profil_hife
        elif tip == 'tp':
            tp = transponder_gasit(ev, self.orbpos)
            tp = corecteaza_circular(tp, self.osc, self.cunoscute_toate)
            if self.cerere.get('rata_max') and not self.rata_min() <= ev['rata_ksym'] <= self.cerere['rata_max']:
                return
            if self._limite_rf and not in_benzi(tp, self.benzi, self.polarizari):
                return
            av = self.cerere.get('avansata')
            if av:
                A = modul_avansata()
                if not A.accepta(tp, av):
                    return
            # TUR1212D: with "no duplicates" off, the same carrier found again is also kept.
            dubluri = bool(av and not av['fara_dubluri'])
            i = next((i for i, g in enumerate(self.gasite) if la_fel(tp, g)), None)
            if i is not None and not dubluri and tp.get('driver_centru_if') and self.gasite[i].get('driver_centru_if'):
                vechi = self.gasite[i]
                if abs(tp['driver_if'] - tp['driver_centru_if']) < abs(vechi['driver_if'] - vechi['driver_centru_if']):
                    self.gasite[i] = tp
                    self._anunta()
            elif (i is None or dubluri) and self._nu_e_scurgere(tp):
                self.gasite.append(tp)
                self._anunta()
        elif tip == 'frecventa':
            self.frecventa_curenta = ev['khz']
            self._anunta()
        elif tip == 'progres':
            # program percentage is on its group; here, on the whole stage.
            total = max(1, len(self.treceri_etapa))
            self.procent = min(99, int((self._facute + ev['procent'] / 100.0 * len(self._lot)) * 100 / total))
            self._anunta()
        elif tip == 'trecere':
            self.nr_trecere = self._facute + ev['nr']
            self.trecere = self._lot[ev['nr'] - 1] if 0 < ev['nr'] <= len(self._lot) else None
            self._anunta()
        elif tip == 'jurnal':
            if ev['cuvant'] not in ('tp-brut',) and len(self.jurnal) < 400:
                self.jurnal.append((self.etapa, ev['cuvant'], ' '.join(ev['valori'])))
        elif tip in ('gata', 'oprit'):
            self.durata_program_ms += ev['durata_ms']
        elif tip == 'eroare':
            # 'ERROR <code > <word>': the short word says what happened (frontend-busy, init, blocked...)
            self.cod_eroare = ev['text'].split()[0] if ev['text'] else ev['cod']
            self.jurnal.append((self.etapa, 'eroare', '%s %s' % (ev['cod'], ev['text'])))

    def _la_iesire(self, cod=0):
        self._proces = None
        if self.faza == OPRESTE:
            self._termina(OPRIT)
            return
        if self.faza not in (CAUTA, A_DOUA):
            return
        if self.cod_eroare:
            # an error after something was found (e.g. watchdog) leaves what was found; otherwise search failed.
            self._termina(OPRIT if self.gasite else EROARE, cod=self.cod_eroare)
            return
        if cod == 3:
            self._termina(OPRIT, cod='timp')
            return
        self._facute += len(self._lot)
        if self._facute < len(self.treceri_etapa):
            self._porneste_lot()
            return
        if self.etapa == 1:
            self._afla_satelitul()
            if not self.gasite:
                # nothing on whole band: antenna receives nothing here; gaps would be the whole band, useless.
                self._termina(GATA)
                return
        urmatoarea = self._urmatoarea_etapa()
        if urmatoarea:
            self._porneste_etapa(self.etapa + 1, urmatoarea)
            return
        self._termina(GATA)

    def _urmatoarea_etapa(self):
        """After chosen steps: at 1, only unfound known windows (a few seconds); at 2 and gaps; at 3
        gaps again, with shifted windows. 0.8.0 (BSH1): on steps path the program already tried knowns
        and gaps, so no extra stage."""
        if self.cerere.get('avansata'):
            # Additional windows are clipped to the active ranges again.
            av = self.cerere['avansata']
            if av['mod'] == 'rapid':
                return []
        if self.cerere.get('fel') == FEL_PASI:
            return []
        if self.etapa == 1 and self.trepte == 1:
            return ferestre_a_doua(negasite(self.cunoscute, self.gasite), self.benzi)
        if self.etapa < min(self.trepte, ETAPE_MAX):
            return treceri_etapa(self.etapa + 1, self.cunoscute, self.gasite, self.benzi, self.polarizari)
        return []

    def _afla_satelitul(self):
        """After the first pass, identify the satellite without changing the target of a motorized antenna."""
        if self._candidati is None or len(self.gasite) < POTRIVITE_MIN:
            return
        try:
            candidati = self._candidati()
        except Exception as e:
            print('[HdsCautareOarba] satelitii antenei: %s' % e)
            return
        poz, _n, _clasament = identifica_satelit(self.gasite, candidati, self.orbpos_ales)
        # 0.7.8 (OB7): which satellite the found transponders belong to, in the search log.
        self.jurnal.append((self.etapa, 'satelit-aflat', 'ales=%s aflat=%s potrivite=%s clasament=%s' % (
            self.orbpos_ales, poz, _n, ','.join('%s:%s' % (p, n) for n, p in _clasament[:4]))))
        if poz is not None and poz != self.orbpos and poz in candidati:
            # Common frequencies do not justify a new rotation at ServiceScan.
            if self.cerere.get('motor') and self.orbpos_ales is not None:
                self.jurnal.append((self.etapa, 'satelit-pastrat', 'motor pozitie=%s' % self.orbpos_ales))
                return
            self.orbpos = poz
            self.nume_satelit = self._nume_pozitii.get(poz) or self.nume_satelit
            self.satelit_schimbat = True
            self.cunoscute_toate = list(candidati[poz])
            self.cunoscute = peste_prag(cunoscute_in_cautare(self.cunoscute_toate, self.benzi, self.polarizari),
                                       self.cerere.get('rata_min'), rata_max=self.cerere['rata_max'])
            for g in self.gasite:
                g['orbital_position'] = int(poz)
            if self.cerere.get('avansata'):
                A = modul_avansata()
                self.cunoscute = [t for t in self.cunoscute if A.accepta(t, self.cerere['avansata'])]

    def _salveaza_jurnal(self):
        """Program rows from the last search, to be read afterwards: they are lost from memory when the interface restarts."""
        try:
            with open(CALE_JURNAL, 'w') as f:
                for etapa, cuvant, valori in self.jurnal:
                    f.write('%s %s %s\n' % (etapa, cuvant, valori))
        except (IOError, OSError):
            pass

    def _termina(self, faza, cod=''):
        self.faza = faza
        self.t_sfarsit = self._ceas()
        self._salveaza_jurnal()
        if cod and not self.cod_eroare:
            self.cod_eroare = cod
        if faza == EROARE:
            self.mesaj = mesaj_eroare(self.cod_eroare)
        elif faza == OPRIT and self.cod_eroare == 'blocat':
            self.mesaj = mesaj_eroare('blocat')
        elif faza == OPRIT and self.cod_eroare == 'timp':
            self.mesaj = _t('Căutarea a durat prea mult și s-a oprit. Rămân transponderele găsite până atunci.')
        else:
            self.mesaj = ''
        if faza in (GATA, OPRIT):
            self.procent = 100 if faza == GATA else self.procent
        self._anunta()

    # ---- shutdown
    def opreste(self):
        """Requests a clean stop (the program finishes the current slice). True if there was something to stop. In the ROTATION phase, the program
        is not yet running: the search is considered stopped, and the rotation, when finished, does not start anything else."""
        if self.faza == ROTIRE:
            f, self.opreste_rotirea = self.opreste_rotirea, None
            try:
                if f is not None:
                    f()
            except Exception as e:
                print('[HdsCautareOarba] oprirea rotirii: %s' % e)
            self._termina(OPRIT)
            return True
        if self.faza not in (CAUTA, A_DOUA):
            return False
        self.faza = OPRESTE
        self.t_oprire = self._ceas()
        try:
            if self._proces is not None:
                self._proces.opreste()
        except Exception as e:
            print('[HdsCautareOarba] oprirea: %s' % e)
        self._anunta()
        return True

    def verifica(self, acum=None):
        """Called every second by the receiver: after the grace period, a program that has not stopped is killed (and the receiver
        part puts tuner_used back). True if it killed it. 0.8.0 (AMR4): while the search is running, the heartbeat also reaches
        the clock listeners (the screen timer runs even when the program is not writing anything)."""
        if self.in_curs():
            self._anunta_ceas()
        if self.faza != OPRESTE or self._proces is None:
            return False
        acum = self._ceas() if acum is None else acum
        if acum - self.t_oprire < GRATIE_OPRIRE_S:
            return False
        jeton = self._proces_jeton
        self.cod_eroare = 'blocat'
        try:
            self._proces.omoara()
        except Exception as e:
            print('[HdsCautareOarba] omorarea: %s' % e)
        self._iesire_proces(jeton, -9)
        return True

    # ---- what is shown
    def durata_s(self):
        if not self.t_inceput:
            return 0
        return int((self.t_sfarsit or self._ceas()) - self.t_inceput)

    def rata_min(self):
        return int(self.cerere.get('rata_min') or 0)

    def randuri_acum(self):
        return randuri(self.cunoscute, self.gasite, self.rata_min(), gata=self.faza == GATA,
                       oprita=self.faza in (OPRIT, EROARE))

    def lista_scanare(self):
        """Known items from the searched bands and polarizations + new ones (like DVB-S Auto) that the user keeps (all of them
        by default); [] if no satellite is known."""
        if self.orbpos is None or not (self.gasite or self.cunoscute):
            return []
        return pentru_scanare(self.cunoscute, self.gasite, self.orbpos, self.rata_min(), self.lasate)

    # ---- report by sections and timer (0.8.0, AMR4)
    def gata_sau_oprita(self):
        return self.faza in (GATA, OPRIT)

    def gasite_acum(self):
        """While search is running: carriers found so far, the newest at the top (gasite_pe_rand)."""
        return gasite_pe_rand(self.cunoscute, self.gasite, self.rata_min())

    def cazute(self):
        """Keys of the found ones that "Scan channels" tuned without signal (cazute_la_acordare); set()
        before scanning. The scan result is read once per new scan (same bytes = same response)."""
        if not self.gata_sau_oprita() or self._scanare_ultima is None:
            self._cazute_tinute = (None, None, set())
            self._incarcate_tinute = []
            return set()
        try:
            brut = self._scanare_ultima()
        except Exception as e:
            print('[HdsCautareOarba] rezultatul scanarii: %s' % e)
            self._cazute_tinute = (None, None, set())
            self._incarcate_tinute = []
            return set()
        if not brut:
            self._cazute_tinute = (None, None, set())
            self._incarcate_tinute = []
            return set()
        semn = (self.orbpos, len(self.gasite), self.t_sfarsit)
        tinut, semn_tinut, rez = self._cazute_tinute
        if tinut is brut and semn_tinut == semn:
            return set(rez)
        try:
            scanare = json.loads(brut.decode('utf-8')) if isinstance(brut, (bytes, bytearray)) else brut
        except (ValueError, UnicodeDecodeError) as e:
            print('[HdsCautareOarba] rezultatul scanarii nu se poate citi: %s' % e)
            scanare = None
        rez = cazute_la_acordare(scanare, self.gasite, self.orbpos, ora_iso(self.t_sfarsit) if self.t_sfarsit else '')
        self._incarcate_tinute = incarcate_la_scanare(scanare, self.orbpos,
                                                    ora_iso(self.t_sfarsit) if self.t_sfarsit else '')
        self._cazute_tinute = (brut, semn, set(rez))
        return rez

    def incarcate(self):
        self.cazute()
        return list(self._incarcate_tinute)

    def sectiuni_acum(self, r=None):
        """Report at the end (sections()); [] while search is running or without search. r: randuri_acum() already counted."""
        if not self.gata_sau_oprita():
            return []
        rez = sectiuni(self.cunoscute, self.gasite, self.rata_min(), gata=self.faza == GATA,
                       oprita=self.faza == OPRIT, lasate=self.lasate, cazute=self.cazute(), randuri_gata=r)
        return rez + [('incarcate', list(self._incarcate_tinute))]

    def pastreaza(self, cheie, da=None):
        """User choice in report: the new carrier `cheie` is kept (goes to "Scan channels", as before) or not.
        yes: True / False, None = change. Only after search and only on those in the New section. Returns
        True if something changed; the TV and the page see the same choice (listeners)."""
        if not self.gata_sau_oprita():
            return False
        noi = [r['cheie'] for r in dict(self.sectiuni_acum()).get('noi', [])]
        if cheie not in noi:
            return False
        pastrat = cheie not in self.lasate
        vrea = (not pastrat) if da is None else bool(da)
        if vrea == pastrat:
            return False
        if vrea:
            self.lasate.discard(cheie)
        else:
            self.lasate.add(cheie)
        self._anunta()
        return True

    def ramas_s(self, acum=None):
        """How much longer the current step lasts, in seconds, from its percentage (slices made by the program) and the time elapsed
        in it; None during rotation, stopping, and while it is too early to calculate."""
        if self.faza not in (CAUTA, A_DOUA) or not self.t_etapa:
            return None
        scurs = (self._ceas() if acum is None else acum) - self.t_etapa
        p = int(self.procent or 0)
        if p < PROCENT_MIN_ESTIMARE or scurs < SECUNDE_MIN_ESTIMARE:
            return None
        return max(0, int(round(scurs * (100 - p) / float(p))))

    def numere(self, r=None):
        r = self.randuri_acum() if r is None else r
        return {'noi': sum(1 for x in r if x['stare'] == 'nou'),
                'gasite_cunoscute': sum(1 for x in r if x['stare'] == 'gasit'),
                'cunoscute': len(self.cunoscute),
                'negasite': sum(1 for x in r if x['stare'] in ('negasit', 'cunoscut', 'neverificat'))}

    def text_stare(self, n=None):
        """Status row, the same on the TV and on the page. n: numbers() already calculated."""
        n = self.numere() if n is None else n
        if self.faza == NIMIC:
            return ''
        if self.faza == ROTIRE:
            return _t('Antena se rotește spre %s (până la %s).') % (self.nume_satelit or text_satelit({}),
                                                                       text_rotire(self.secunde_rotire))
        if self.faza in (CAUTA, A_DOUA):
            text = _t('Treapta %d din %d: %d%%. Găsite: %d, noi: %d.') % (
                min(self.etapa, self.trepte), self.trepte, self.procent, len(self.gasite), n['noi'])
            if self.frecventa_curenta is not None:
                text += ' ' + _t('Frecvența curentă: %s MHz.') % ('%.3f' % (self.frecventa_curenta / 1000.0))
            ramas = self.ramas_s()
            if ramas is not None:
                # 0.8.0 (AMR4): even on skins without boxes, the remaining step duration is visible.
                text += ' ' + _t('Treapta aceasta mai ține %s.') % text_durata(ramas)
            return text
        if self.faza == OPRESTE:
            return _t('Se oprește după bucata de bandă în curs...')
        if self.faza == EROARE:
            return self.mesaj
        text = _t('Gata în %d s. Găsite: %d din %d cunoscute, noi: %d.') % (
            self.durata_s(), n['gasite_cunoscute'], n['cunoscute'], n['noi'])
        if self.faza == GATA and not self.gasite:
            # BLS1912A: say what was measured (no carrier anywhere), not a guessed cause.
            text += ' ' + _t('Tunerul nu a găsit nicio purtătoare pe toată banda căutată.')
            if any(cuvant == 'sub1-sarit' for _etapa, cuvant, _valori in self.jurnal):
                text += ' ' + _t('De aceea căutarea sub 1 MSym/s nu a mai pornit.')
        if self.faza == OPRIT:
            text = (self.mesaj + ' ' if self.mesaj else _t('Oprită.') + ' ') + text
        return text

    def stare(self):
        """State, as a simple dict (for the web page). 0.8.0 (AMR4), new keys (old ones remain the same): 'ramas_s' and
        'clock' (timer: elapsed, remaining), 'gasite_acum' (while search is running, newest at top), 'sections' (at
        the end: [{key, title, number, rows}]), 'left' (how many new ones are not kept)."""
        ramas = self.ramas_s()
        # Rows only once (requested by counters, status row, and sections): on weak receivers, the
        # status is requested every second (timer).
        r = self.randuri_acum()
        n = self.numere(r)
        return {'faza': self.faza, 'in_curs': self.in_curs(), 'etapa': self.etapa, 'trepte': self.trepte,
                'procent': self.procent, 'frecventa_curenta': self.frecventa_curenta,
                'text': self.text_stare(n), 'mesaj': self.mesaj, 'durata_s': self.durata_s(),
                'pozitie': self.orbpos, 'satelit': self.nume_satelit, 'satelit_schimbat': self.satelit_schimbat,
                'numere': n, 'poate_scana': self.faza in (GATA, OPRIT) and bool(self.lista_scanare()),
                'randuri': [{'mhz': int(x['tp']['frequency']) // 1000,
                             'pol': POLARIZARI[int(x['tp']['polarisation']) % 4],
                             'ksym': int(x['tp']['symbol_rate']) // 1000, 'stare': x['stare'],
                             'provenienta': x['provenienta'],
                             'text_stare': text_stare(x['stare'])} for x in r],
                'ramas_s': ramas,
                'ceas': {'scurs': ceas_text(self.durata_s()), 'ramas': ceas_text(ramas) if ramas is not None else ''},
                'gasite_acum': [_rand_web(g) for g in self.gasite_acum()] if self.faza != NIMIC else [],
                'sectiuni': [{'cheie': k, 'titlu': titlu_sectiune(k, len(lista), self.faza == OPRIT), 'numar': len(lista),
                              'randuri': [_rand_web(x) for x in lista]} for k, lista in self.sectiuni_acum(r)],
                'lasate': len(self.lasate)}


def _rand_web(r):
    """A report row for the web page: frequency (MHz and kHz), polarization, rate, system, status, choice key,
    and, for new ones, whether it is kept."""
    tp = r['tp']
    return {'mhz': int(tp['frequency']) // 1000, 'khz': int(tp['frequency']),
            'pol': POLARIZARI[int(tp['polarisation']) % 4], 'ksym': int(tp['symbol_rate']) // 1000,
            'sistem': r.get('sistem') or '', 'stare': r['stare'], 'text_stare': text_stare(r['stare']),
            'cheie': r.get('cheie') or cheie_tp(tp), 'alege': bool(r.get('alege')), 'pastrat': bool(r.get('pastrat')),
            'text_pastrat': text_pastrat(r.get('pastrat')) if r.get('alege') else ''}


# ---------------------------------------------------------------- on receiver (enigma2 imported at use)
_COMUNA = {'cautare': None, 'ceas': None, 'sesiune': None, 'repune': None, 'standby': False}


class _ProcesReceptor(object):
    """Program started with eConsoleAppContainer. Stopping: sendCtrlC (SIGINT to group; program finishes the slice and puts
    tuner_used back). kill() of the container is SIGKILL (lib/base/console.cpp), so only after the grace period, with
    tuner_used put back from here."""

    def __init__(self, argv, la_rand, la_iesire):
        from enigma import eConsoleAppContainer
        self._la_rand = la_rand
        self._la_iesire = la_iesire
        self._rest = ''
        # eConsoleAppContainer provides bytes: decoded as they arrive (a character split between two reads comes out whole).
        self._decodor = codecs.getincrementaldecoder('utf-8')('replace')
        self.c = eConsoleAppContainer()
        self.c.dataAvail.append(self._date)
        self.c.appClosed.append(self._inchis)
        if self.c.execute(argv[0], *argv):
            raise RuntimeError('execute')

    def _date(self, data):
        if isinstance(data, (bytes, bytearray)):
            data = self._decodor.decode(data)
        self._rest += data
        while '\n' in self._rest:
            linie, self._rest = self._rest.split('\n', 1)
            self._la_rand(linie)

    def _inchis(self, cod):
        self._rest += self._decodor.decode(b'', True)
        if self._rest:
            self._la_rand(self._rest)
            self._rest = ''
        try:
            del self.c.dataAvail[:]
            del self.c.appClosed[:]
        except Exception:
            pass
        self._la_iesire(cod)

    def opreste(self):
        self.c.sendCtrlC()

    def omoara(self):
        try:
            del self.c.dataAvail[:]
            del self.c.appClosed[:]
        except Exception:
            pass
        self.c.kill()
        tuner_used_inapoi()


def tuner_used_inapoi():
    try:
        with open(TUNER_USED, 'w') as f:
            f.write('0\n')
    except (IOError, OSError) as e:
        print('[HdsCautareOarba] tuner_used: %s' % e)


def _scanare_ultima():
    """0.8.0 (AMR4): JSON bytes of the last channel scan (Components/HdsScanareUltima.response: same object
    until the next scan), for tuning failures in the report; None without scan."""
    from Components import HdsScanareUltima
    return HdsScanareUltima.raspuns()


def cautare():
    """Common receiver search (the screen and the web page see the same one)."""
    if _COMUNA['cautare'] is None:
        c = Cautare(_ProcesReceptor, scanare_ultima=_scanare_ultima, pe_fir=_pe_fir)
        c.adauga_ascultator(_dupa_schimbare)
        _COMUNA['cautare'] = c
    return _COMUNA['cautare']


def _in_standby():
    try:
        from Screens import Standby
        return Standby.inStandby is not None
    except Exception:
        return False


def _porneste_ceasul():
    """Verification second (stop grace period), while the program is running."""
    if _COMUNA['ceas'] is None:
        from enigma import eTimer
        t = eTimer()
        try:
            t.callback.append(lambda: cautare().verifica())
        except AttributeError:
            t.timeout.get().append(lambda: cautare().verifica())
        _COMUNA['ceas'] = t
    _COMUNA['ceas'].start(1000, False)


def _dupa_schimbare(c):
    if c.in_curs():
        return
    # 0.7.8 (SBT): what the search found goes to SatBase, with the "Send what I find to SatBase" checkbox (once per search).
    if c.faza in (GATA, OPRIT) and getattr(c, '_satbase_trimis', None) != c.t_inceput:
        c._satbase_trimis = c.t_inceput
        try:
            from Components import HdsSatbaseContributii
            HdsSatbaseContributii.dupa_cautarea_oarba(c)
        except Exception as e:
            print('[HdsCautareOarba] SatBase: %s' % e)
    if _COMUNA['ceas'] is not None:
        _COMUNA['ceas'].stop()
    try:
        from Components import HdsPaznic
        HdsPaznic.liber(CHEIE_PAZNIC)
    except Exception as e:
        print('[HdsCautareOarba] paznicul: %s' % e)
    _repune_canalul()


def _serviciul_curent(sesiune):
    nav = sesiune.nav
    f = getattr(nav, 'getCurrentlyPlayingServiceOrGroup', None) or nav.getCurrentlyPlayingServiceReference
    return f()


def _repune_canalul():
    """The previous channel, started again at the end (not in standby and not if the user started another one in the meantime)."""
    sesiune, ref = _COMUNA['sesiune'], _COMUNA['repune']
    _COMUNA['repune'] = None
    if sesiune is None or ref is None or _in_standby() or _COMUNA['standby']:
        return
    try:
        if _serviciul_curent(sesiune) is None:
            sesiune.nav.playService(ref)
    except Exception as e:
        print('[HdsCautareOarba] repunerea canalului: %s' % e)


def tuner_cautare(S, nim, sesiune):
    """Blind search tuner (0.7.7, SCN; tfrc LinuxSat 164155: so far always the first satellite tuner). The antenna does not move, so
    it searches where the antenna of the started channel is: the tuner of the currently started satellite channel, when it is one
    with the antenna set (ScanerSatelit.slot_serviciu); otherwise the tuner that has the current position (last motor position,
    ScanerSatelit.pozitie_curenta), if known; otherwise the first (slot_satelit), as before. While a search is running (channel
    is stopped) and while its results are on the screen without another channel started, the tuner remains its own (request["tuner"]),
    so that the screen, page, and "Scan channels" do not switch to another tuner. ScanerSatelit = S."""
    sloturi = S.sloturi_satelit(nim)
    try:
        c = cautare()
        al_cautarii = (getattr(c, 'cerere', None) or {}).get('tuner')
        in_curs, ramasa = c.in_curs(), getattr(c, 'faza', NIMIC) != NIMIC
    except Exception as e:
        print('[HdsCautareOarba] tunerul cautarii: %s' % e)
        al_cautarii, in_curs, ramasa = None, False, False
    if al_cautarii not in sloturi:
        al_cautarii = None
    if al_cautarii is not None and in_curs:
        return al_cautarii
    slot, _pozitie = S.slot_serviciu(sesiune)
    if slot is not None and slot in sloturi:
        return slot
    if al_cautarii is not None and ramasa:
        return al_cautarii
    poz = S.pozitie_curenta(sesiune)
    slot = S.slot_pentru(nim, poz) if poz is not None else None
    return slot if slot is not None else S.slot_satelit(nim)


def slot_fizic(nim, slot):
    """Cable input of a virtual FBC demodulator. The second cable remains an independent root.

    Topology and connectedTo are already validated by the backend itself, without deducing the jack from the chip name.
    """
    try:
        tuner = nim.nim_slots[slot]
        rol = getattr(tuner, 'fbc_role', 0)
        if rol == 3:
            return None
        mod = getattr(getattr(getattr(tuner, 'config', None), 'configMode', None), 'value', None)
        if rol != 2 and not (rol == 1 and mod == 'loopthrough'):
            return slot
        cap = nim.sec.hdsCapFbc(slot)
        if cap is None:
            return None
        radacina = nim.nim_slots[cap]
        if getattr(radacina, 'fbc_role', 0) != 1 or radacina.fbc_set_id != tuner.fbc_set_id:
            return None
        return cap
    except (AttributeError, IndexError, KeyError, TypeError):
        return None


def ocupat_fbc(nim, slot, sesiune):
    """We do not change the LNB of the physical input used by a recording, including a virtual demodulator."""
    try:
        for serviciu in sesiune.nav.getRecordings():
            date = serviciu.frontendInfo().getFrontendData()
            altul = date.get('tuner_number')
            if altul is not None and slot_fizic(nim, int(altul)) == slot:
                return True
    except (AttributeError, TypeError, ValueError):
        pass
    return False


def _modele_tunere(S, nim, slot):
    """[(slot, tuner model from Components/HdsLnb.read)]: search tuner first, then other satellite
    tuners with antenna set (S.sloturi_satelit), each read only once."""
    try:
        from Components import HdsLnb
        sloturi = [slot] + [s for s in S.sloturi_satelit(nim) if s != slot]
    except Exception as e:
        print('[HdsCautareOarba] tunerele: %s' % e)
        return []
    rez = []
    for s in sloturi:
        try:
            rez.append((s, completeaza_diseqc(nim, s, HdsLnb.citeste(s, nim))))
        except Exception as e:
            print('[HdsCautareOarba] setarile tunerului %s: %s' % (s, e))
    return rez


def _model_tuner(HdsLnb, nim, slot):
    """Tuner model (HdsLnb.read), for the LNB and command of the searched satellite. 0.7.8 (OB7, dual satellite tuner
    receivers): tuner set "same as" another (equal; this is how HdsTunerB sets it automatically when the second tuner has
    its own cable) has its own cable, but the LNBs and ports of the other (like NimManager.getSatListForNim, a single step
    on connectedTo). HdsLnb gives for it only "use tuner A settings", without LNBs: with the channel started on it, the
    channel's satellite is searched on it without switch command, and the switch, turned on again after closing the
    tuner, remained on the first port. Choices (alegeri_satelit) remain as before: other satellites, on the tuner it
    belongs to."""
    model = HdsLnb.citeste(slot, nim)
    if model.get('mod') != 'equal':
        return model
    try:
        spre = HdsLnb._intSauNimic(HdsLnb._valoare(nim.getNimConfig(slot), 'connectedTo', ''))
    except Exception as e:
        print('[HdsCautareOarba] tunerul de care tine %s: %s' % (slot, e))
        return model
    if spre is None or spre == slot:
        return model
    # DiSEqC 1.1 (D11T4): LNB settings are those of the tuner it belongs to.
    radacina = completeaza_diseqc(nim, spre, HdsLnb.citeste(spre, nim))
    if radacina.get('motiv') or not radacina.get('lnburi'):
        return model
    rez = dict(radacina)
    rez.update(slot=slot, litera=model.get('litera'), nume=model.get('nume'))
    return rez


def _model_cautare(nim, modele, slot):
    """Slot tuner model from models (_tuner_models); for the "equal" tuner, that of the tuner it belongs to (_tuner_model)."""
    model = dict(modele or []).get(slot)
    if (model or {}).get('mod') != 'equal':
        return model
    try:
        from Components import HdsLnb
        return _model_tuner(HdsLnb, nim, slot)
    except Exception as e:
        print('[HdsCautareOarba] tunerul %s: %s' % (slot, e))
        return model


def comutator(model):
    """The tuner has multiple fixed LNBs (DiSEqC switch or toneburst). After enigma2 closes the tuner (channel stop),
    the switch remains without power and starts again on the first port: there, "the one the antenna is currently
    on" means nothing, and a search without command ends up on the port A satellite (AS11, OB7)."""
    model = model or {}
    if model.get('motiv'):
        return False
    return len([l for l in model.get('lnburi') or [] if _lnb_fix(l)]) > 1


def pozitie_ultimul_canal():
    """Satellite of the last started TV channel (config.tv.lastservice: DVB-S namespace has the position in the top 16
    bits), or None (internet, cable, terrestrial channel, nothing)."""
    try:
        from Components.config import config
        parti = (config.tv.lastservice.value or '').split(':')
        poz = int(parti[6], 16) >> 16 if len(parti) > 6 and parti[6] else 0
    except Exception:
        return None
    return poz if 0 < poz < 3600 else None


def pozitie_implicita(alegeri, slot):
    """At the switch, without a currently known satellite (internet or cable channel, nothing started, after "Scan
    channels"): satellite of the last TV channel, if it is on this tuner, otherwise the first port; with its command, so that the
    shown satellite is the one searched. choices = [(position, slot)] from alegeri_satelit. Returns (position, slot) or None."""
    toate = [(p, s) for p, s in alegeri or [] if p is not None]
    # "equal" tuner has no choices of its own: then those of the tuner it belongs to.
    fixe = [(p, s) for p, s in toate if s == slot] or toate
    if not fixe:
        return None
    ultimul = pozitie_ultimul_canal()
    for p, s in fixe:
        if p == ultimul:
            return p, s
    return fixe[0]


def alegeri_motor(S, nim, slot, sateliti, alegeri):
    """0.7.7 (M30): at the search tuner with motor (USALS or DiSEqC 1.2) the "Satelit" row also has the satellites
    to which the antenna can rotate: those of the tuner, in its order, without those to which the kernel does not send a command (antenna
    location not established, below horizon: HdsLocul.refuzUsals) and without those already in choices -> [(position, slot)]. Until
    now with motor only the current position remained, with the note "Antenna does not move"."""
    try:
        if not S.are_motor(nim, slot):
            return []
    except Exception:
        return []
    try:
        from Components import HdsLocul
        refuz = HdsLocul.refuzUsals
    except Exception:
        refuz = None
    vazute = set(p for p, _s in alegeri or [])
    rez = []
    for p, _n in sateliti or []:
        if p is None or p in vazute:
            continue
        try:
            if refuz is not None and refuz(slot, p):
                continue
        except Exception:
            pass
        vazute.add(p)
        rez.append((int(p), slot))
    return rez


def ordine_orbitala(p):
    """Sort key of a position in the "Satelit" row: from west to east, like the other satellite lists (NimManager.sortFunc);
    None ("the one the antenna is currently on") is first."""
    if p is None:
        return (0, 0)
    return (1, p - 3600 if p > 1800 else p)


def secunde_rotire(de_la, la):
    """How long the antenna rotation can take at most from de_la to: term of the agreement that rotates
    it (Hds/DabT2/tuner.Tuner: placement along the arc + 45 s, at most 180 s); with signal upon arrival it ends earlier."""
    try:
        from Hds.DabT2 import tuner as hds_tuner
        return min(int(hds_tuner.secunde_asezare(hds_tuner.arc_grade(de_la, la))) + 45, 180)
    except Exception:
        return 60


FEC_TEXT = {0: 'auto', 1: '1/2', 2: '2/3', 3: '3/4', 4: '5/6', 5: '7/8', 6: '8/9', 7: '3/5', 8: '4/5', 9: '9/10'}
MODULATIE_TEXT = {1: 'QPSK', 2: '8PSK', 3: 'QAM16', 4: '16APSK', 5: '32APSK'}
ROLLOFF_TEXT = {0: '0.35', 1: '0.25', 2: '0.20'}


def tp_rotire(poz, cunoscute):
    """Transponder of the agreement that rotates the antenna (form of Hds/DabT2/tuner.parameters): the widest known one
    of the satellite (highest symbol rate: usually caught easiest, and with signal the agreement ends when the antenna
    has arrived; on the test Octagon, an uncaught 4000 kSym/s kept the rotation for 70 s instead of ~20), with its
    FEC, modulation, and roll-off; without known ones, any one at the position: the motor command goes anyway."""
    bune = sorted(cunoscute or [], key=lambda t: (-int(t.get('symbol_rate') or 0),
                                                  int(t.get('system') or 0) != SISTEM_DVB_S))
    if bune:
        t = bune[0]
        s2 = int(t.get('system') or 0) == SISTEM_DVB_S2
        return {'frecventa': int(t.get('frequency') or 0), 'sr': int(t.get('symbol_rate') or 0),
                'pol': POLARIZARI[int(t.get('polarisation') or 0) % 4], 'pozitie': int(poz),
                'sistem': 'DVB-S2' if s2 else 'DVB-S',
                'modulatie': MODULATIE_TEXT.get(int(t.get('modulation') or 1), 'QPSK'),
                'fec': FEC_TEXT.get(int(t.get('fec') or 0), 'auto'),
                'rolloff': ROLLOFF_TEXT.get(int(t.get('rolloff') or 0), '0.35')}
    return {'frecventa': 11766000, 'sr': 27500000, 'pol': 'H', 'pozitie': int(poz), 'sistem': 'DVB-S',
            'modulatie': 'QPSK', 'fec': 'auto'}


# H8B9 (0.8.0): program probe (hds-blindscan --probe: only reads, no frontend, ~0.3 s) before any rotation. On ZGEMMA H8.2H Plus and SE,
# the tuner driver works through the manufacturer's program, without libhi_msp.so and without /proc/msp/tuner ("PROBE 1 proc-tuner-missing"):
# until now, the user found out only after the motorized antenna had rotated for up to a minute. The probe runs on a separate thread (no
# waiting on the interface thread), started by the first antenna read (opening the screen or the /blind page); when starting the search,
# the response is usually ready, and a tuner without blind scan receives the message immediately, without rotation and without
# stopping the channel. The response is remembered on the tuner until the interface restarts (the board does not change). As long as the
# probe has not responded (or could not start), nothing stops: the search continues as before, and the program reports the error
# itself.
_SONDA = {}
_SONDA_IN_LUCRU = set()
# 0.8.0 (BSH1): search type found by probe: FEL_PASI ("PROBE 0 steps": without manufacturer search, step tuning)
_FEL = {}
# BSC0512A: start threshold of a step-based tuning, reported by the probe ("LOG steps-wait-ms N ..."), in ms.
_ASTEPTARE = {}
_DRIVER = {}


def _sonda_ruleaza(slot, usb=False):
    import subprocess
    motiv = ''
    try:
        argv = [PROGRAM, '--sonda', '--tuner', str(int(slot))]
        if usb:
            argv.append('--usb')
        p = subprocess.run(argv, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
        for linie in p.stdout.decode('utf-8', 'replace').splitlines():
            ev = citeste_eveniment(linie)
            if ev and ev.get('tip') == 'sonda' and ev.get('cod') == 1:
                motiv = ev.get('text', '').strip() or 'necunoscut'
            elif ev and ev.get('tip') == 'sonda' and ev.get('cod') == 0 and ev.get('text', '').strip() == FEL_PASI:
                _FEL[slot] = FEL_PASI
            parti = linie.split()
            if len(parti) >= 3 and parti[:2] == ['JURNAL', 'pasi-asteptare-ms'] and parti[2].isdigit():
                _ASTEPTARE[slot] = int(parti[2])
            if len(parti) == 3 and parti[:2] == ['JURNAL', 'pasi-driver-capabil']:
                _DRIVER[slot] = parti[2] == '1'
        _SONDA[slot] = motiv
        print('[HdsCautareOarba] sonda tunerului %s: %s' % (slot, motiv or 'merge'))
    except Exception as e:
        print('[HdsCautareOarba] sonda tunerului %s: %s' % (slot, e))
    finally:
        _SONDA_IN_LUCRU.discard(slot)


def porneste_sonda(slot, usb=False):
    """Probe the selected NIM once, including USB tuners on vendor-specific boards."""
    import os
    if slot is None or slot in _SONDA or slot in _SONDA_IN_LUCRU:
        return
    if (not usb and model_vuplus() is not None) or not os.path.exists(PROGRAM):
        return
    import threading
    _SONDA_IN_LUCRU.add(slot)
    fir = threading.Thread(target=_sonda_ruleaza, args=(slot, usb), name='HdsSondaOarba')
    fir.daemon = True
    fir.start()


def fel_sonda(slot):
    """0.8.0 (BSH1): FEL_PASI when the tuner searches by steps (after probe), otherwise ''."""
    return _FEL.get(slot, '')


def motiv_sonda(slot):
    """'' when the program can search on tuner `slot` or we do not know yet; otherwise the text for the user (mesaj_eroare)."""
    cod = _SONDA.get(slot, '')
    return mesaj_eroare(cod) if cod else ''


def antena(sesiune, pozitie=None):
    """What the receiver knows about the satellite tuner antenna: {"slot", "position", "name", "osc", "motor",
    "satellites", "switching", "choices", "reason"}; reason = why it cannot search (text), otherwise ''. switching: port
    DiSEqC / toneburst of the shown satellite (comutare_din_lnb), only when the satellite is known.

    0.7.7 (WLD): choices = [(position, name, slot)], satellites of the "Satelit" row, from west to east (alegeri_satelit and
    alegeri_motor, sorted by ordine_orbitala; position None = "the one the antenna is currently on", first); `pozitie` =
    satellite chosen there: when it is among the choices, everything it returns (tuner, oscillators, switching, name) is its
    own; otherwise it remains the satellite from before (of the started channel)."""
    from Screens import ScanerSatelit as S
    rez = {'slot': None, 'pozitie': None, 'nume': '', 'osc': None, 'motor': False, 'sateliti': [], 'comutare': None,
           'alegeri': [], 'motiv': '', 'rotire': False, 'de_la': None, 'secunde_rotire': 0, 'fel': ''}
    nim = S._nimmanager()
    slot = tuner_cautare(S, nim, sesiune) if nim is not None else None
    if slot is not None:
        slot = slot_fizic(nim, slot)
    if slot is None:
        rez['motiv'] = _t('Receptorul nu are tuner de satelit.')
        return rez
    sateliti = S.sateliti_tuner(nim, slot)
    poz = S.pozitie_curenta(sesiune) if sateliti else None
    pozitii = [p for p, _n in sateliti]
    if poz not in pozitii:
        poz = pozitii[0] if len(pozitii) == 1 else None
    poz_antena, slot_antena = poz, slot
    modele = _modele_tunere(S, nim, slot) if sateliti else []
    if sateliti:
        try:
            nume = dict(S.sateliti_receptor(nim))
        except Exception:
            nume = {}
        nume.update(sateliti)
        alegeri = alegeri_satelit(modele, slot, poz, cu_comanda=model_vuplus() is None)
        # 0.7.8 (OB7): at the switch, without a known satellite, not "the one the antenna is currently on" (search without command ended up
        # on port A), but a specific satellite, with its command.
        if poz is None and comutator(_model_cautare(nim, modele, slot)):
            implicit = pozitie_implicita(alegeri, slot)
            if implicit is not None:
                poz, slot = implicit
                poz_antena = poz
                alegeri = [(p, s) for p, s in alegeri if p is not None]
                sateliti = S.sateliti_tuner(nim, slot)
                pozitii = [x for x, _n in sateliti]
        alegeri += alegeri_motor(S, nim, slot, sateliti, alegeri)
        # SRT2012A (stephan94, forum s-768 #10057): alegeri_satelit goes tuner by tuner and LNB by LNB, and alegeri_motor adds its
        # satellites at the end, so with one LNB for Ku and another for C the row had all Ku satellites and then all C ones. The
        # final list goes from west to east, with both bands mixed. Sorted only here: pozitie_implicita needs the order of ports.
        alegeri.sort(key=lambda x: ordine_orbitala(x[0]))
        rez['alegeri'] = [(p, (nume.get(p) or S.text_pozitie(p)) if p is not None else text_satelit({}), s)
                          for p, s in alegeri]
        ales = pozitie_din(pozitie)
        if ales is not None and ales != poz:
            for p, s in alegeri:
                if p == ales:
                    slot, poz = s, p
                    sateliti = S.sateliti_tuner(nim, slot)
                    pozitii = [x for x, _n in sateliti]
                    break
    slot = slot_fizic(nim, slot)
    if slot is None:
        rez['motiv'] = mesaj_eroare('placa-necunoscuta')
        return rez
    rez['slot'] = slot
    try:
        rez['usb'] = getattr(nim.nim_slots[slot], 'hds_usb', False)
        rez['tuner_descriere'] = nim.nim_slots[slot].description
    except (AttributeError, IndexError, KeyError, TypeError):
        rez['tuner_descriere'] = ''
    rez['sateliti'] = sateliti
    rez['motor'] = bool(S.are_motor(nim, slot))
    # 0.7.7 (M30): the chosen satellite is not the one the motor antenna is on: it rotates first (porneste_pe_receptor)
    rez['de_la'] = poz_antena
    rez['rotire'] = bool(rez['motor'] and poz is not None and poz != poz_antena and slot == slot_antena)
    rez['secunde_rotire'] = secunde_rotire(poz_antena, poz) if rez['rotire'] else 0
    if not rez['sateliti']:
        rez['motiv'] = _t('Tunerul de satelit nu are niciun satelit configurat. Configurează antena în „Setări tuner”.')
        return rez
    rez['pozitie'] = poz
    if poz is not None:
        rez['nume'] = dict(rez['sateliti']).get(poz) or S.text_pozitie(poz)
    # H8B9: tuner without blind scan (probe): message immediately, without rotation.
    usb = rez.get('usb', False)
    vu = None if usb else vuplus_pentru(slot)
    if vu is not None:
        rez['vuplus'] = vu
        rez['fel'] = FEL_PASI if vu.get('standard') else ''
        if vu.get('standard') and ocupat_fbc(nim, slot, sesiune):
            rez['motiv'] = mesaj_eroare('frontend-ocupat')
    else:
        if usb:
            porneste_sonda(slot, usb=True)
        else:
            porneste_sonda(slot)
        rez['motiv'] = motiv_sonda(slot)
        rez['fel'] = FEL_PASI if usb else fel_sonda(slot)
        # The first TV and web previews can precede the asynchronous probe.
        # Use the physical slot's declaration only until the helper reports a result.
        if slot in _DRIVER:
            rez['driver_oarba'] = _DRIVER[slot]
        else:
            try:
                rez['driver_oarba'] = nim.nim_slots[slot].supportsBlindScan()
            except (AttributeError, IndexError, KeyError, TypeError):
                rez['driver_oarba'] = False
        if slot in _ASTEPTARE:
            rez['asteptare_ms'] = _ASTEPTARE[slot]
    if rez['motiv']:
        return rez
    osc = None
    try:
        from Components import HdsLnb
        model = _model_cautare(nim, modele, slot)
        lnb = HdsLnb.lnbPentruSatelit(slot, poz if poz is not None else pozitii[0], nim, model=model)
        if lnb is not None:
            osc = HdsLnb.oscilatoareKhz(lnb)
            if osc is None:
                rez['motiv'] = _t('Căutarea oarbă nu merge printr-un LNB Unicable.')
                return rez
            if poz is not None:
                rez['comutare'] = comutare_din_lnb(lnb)
    except Exception as e:
        print('[HdsCautareOarba] LNB-ul: %s' % e)
    rez['osc'] = osc
    return rez


def _cunoscute_satelit(poz):
    from Screens import ScanerSatelit as S
    nim = S._nimmanager()
    try:
        bune, _sarite = S.transpondere_satelit(poz, nim.getTransponders(poz))
    except Exception as e:
        print('[HdsCautareOarba] transponderele satelitului %s: %s' % (poz, e))
        return []
    return bune


def _cunoscute_pentru(poz):
    """Satellite known items for estimation on the screen; [] if no satellite is known or no receiver (tests)."""
    if poz is None:
        return []
    try:
        return _cunoscute_satelit(poz)
    except Exception as e:
        print('[HdsCautareOarba] cunoscutele pentru estimare: %s' % e)
        return []


def porneste_pe_receptor(sesiune, cerere):
    """Common startup (screen and web page): antenna, known items, channel stop, watchdog sign, program.
    Returns None or the refusal text."""
    c = cautare()
    if c.in_curs():
        return _t('O căutare oarbă e deja în curs pe acest receptor.')
    import os
    pe_vuplus = model_vuplus() is not None
    # 0.7.7 (WLD): satellite chosen in the "Satelit" row (request["position"]); without it, the one the antenna is on
    a = antena(sesiune, cerere.get('pozitie'))
    if a['motiv']:
        return a['motiv']
    # Chip and Frontend_Device have priority over the model file, which may be missing.
    vu = None if a.get('usb') else a.get('vuplus') or vuplus_pentru(a['slot'])
    if vu is not None:
        if vu.get('standard'):
            from Components import HdsOarbaVuplus as V
            motiv = V.verifica_standard(vu['frontend'])
            if motiv:
                return mesaj_eroare(motiv)
        elif not os.path.exists(vu['program']):
            return _instaleaza_vuplus(sesiune, cerere, vu)
    elif pe_vuplus and not a.get('usb'):
        return mesaj_eroare('placa-necunoscuta')
    elif not os.path.exists(PROGRAM):
        return _t('Programul de căutare oarbă nu e instalat pe acest receptor. Îl aduce actualizarea software.')
    cerere = dict(cerere)
    cerere['tuner'] = a['slot']
    cerere['motor'] = a.get('motor', False)
    cerere['usb'] = a.get('usb', False)
    cerere['tuner_descriere'] = a.get('tuner_descriere', '')
    cerere['rata_min'] = prag_rata(cerere.get('rata_min'), cerere['tuner_descriere'])
    # the displayed satellite is also the one searched: its switch is set again (enigma2 cut the LNB voltage).
    cerere['comutare'] = a.get('comutare')
    if vu is not None:
        cerere['vuplus'] = vu
    poz = a['pozitie']
    # BSC0512A: the satellite catalog also gives the polarizations (L/R on circular satellites), even during a clean search.
    catalog = _cunoscute_satelit(poz) if poz is not None else []
    cerere['polarizari'] = polarizari_potrivite(cerere.get('polarizari'), catalog)
    pregatit = treceri(cerere, a.get('osc'))
    if pregatit.get('eroare'):
        return pregatit['eroare']
    cunoscute = catalog if not cerere.get('curata') else []
    sateliti = [p for p, _n in a['sateliti']]
    durata_paznic = DURATA_OARBA_S
    if (vu and vu.get('standard')) or (a.get('fel') == FEL_PASI and not vu):
        # 0.8.0 (BSH1): during steps, the search can last longer than the watchdog timer on other paths.
        cerere['fel'] = FEL_PASI
        cun, rate = _plan_pasi(cerere, pregatit, cunoscute)
        trepte = trepte_din(cerere.get('trepte'))
        # Allow for an empty band and no locks from the catalog.
        baza = a.get('asteptare_ms') or PASI_ASTEPTARE_MS
        est = (estimare_pasi_s(pregatit['treceri'], [], trepte, rate, baza) +
               len(cun) * PASI_SECUNDE_CUNOSCUT * max(1.0, baza / 200.0) + (PASI_CALIBRARE_S if cun else 0))
        plafon = PASI_TIMP_MAX_C_S if banda_c_in(pregatit['treceri']) else PASI_TIMP_MAX_S
        cerere['timp_max'] = min(plafon, max(TIMP_MAX_S, int(max(2, PASI_CRESTERE_MAX) * est)))
        if vu and vu.get('standard'):
            # The standard frontend uses its own tuning schedule and a fixed timeout.
            cerere['timp_max'] = PASI_TIMP_MAX_S
        durata_paznic = max(DURATA_OARBA_S, int(cerere['timp_max']) + 300)

    def candidati():
        return dict((p, _cunoscute_satelit(p)) for p in sateliti)

    # the channel on the satellite tuner stops (enigma2 closes the frontend after ~3 s; program waits 15 s).
    _COMUNA['sesiune'] = sesiune
    _COMUNA['standby'] = _in_standby()
    _COMUNA['repune'] = None
    try:
        if not _COMUNA['standby'] and sesiune is not None:
            ref = _serviciul_curent(sesiune)
            if ref is not None:
                _COMUNA['repune'] = ref
                sesiune.nav.stopService()
    except Exception as e:
        print('[HdsCautareOarba] oprirea canalului: %s' % e)
    try:
        from Components import HdsPaznic
        HdsPaznic.ocupat(CHEIE_PAZNIC, MOTIV_OARBA, durata_paznic)
    except Exception as e:
        print('[HdsCautareOarba] paznicul: %s' % e)
    from Screens import ScanerSatelit as S
    # stopService does not go through zap extensions: a DVB-T2 program or a DAB+ station via satellite would keep its relay
    # and 8001 session (thus the tuner) for up to ~20 s, longer than the program waits. It yields now, like in ServiceScan,
    # together with a DVB-T2 / DAB+ scan that still holds the carrier.
    try:
        from Hds.DabT2 import imagine as hds_imagine
        hds_imagine.inainte_de_scanare(_t('Tunerul a fost dat căutării oarbe.'))
        S.elibereaza_cautarile()
    except Exception as e:
        print('[HdsCautareOarba] tunerul pentru cautare (DAB+ / DVB-T2): %s' % e)
    nume = dict((p, n or S.text_pozitie(p)) for p, n in a['sateliti'])
    if a.get('rotire'):
        refuz = _roteste_apoi_cauta(c, a, cerere, poz, cunoscute, candidati if len(sateliti) > 1 else None, nume)
    else:
        refuz = c.porneste(cerere, a['osc'], poz, cunoscute, a['nume'], candidati if len(sateliti) > 1 else None, nume)
    if refuz:
        _dupa_schimbare(c)
        return refuz
    _porneste_ceasul()
    return None


def _roteste_apoi_cauta(c, a, cerere, poz, cunoscute, candidati, nume_pozitii):
    """0.7.7 (M30): motorized antenna, selected satellite different from the one it is on: grant enigma2 on a transponder
    of the selected satellite (SEC sends the motor command, Hds/DabT2/tuner.Tuner waits for stop and signal, at most its
    deadline), then the tuner is given back and the program starts as usual. ROTATION phase on screen and in page; EXIT stops
    it (the rotation tuner is given back immediately). Even without signal on arrival, the search keeps the chosen position."""
    try:
        from Hds.DabT2 import tuner as hds_tuner
        if cerere.get('usb') or (cerere.get('vuplus') or {}).get('standard'):
            t = tuner_rotire_pe_slot(hds_tuner, a['slot'])
        else:
            t = hds_tuner.Tuner('oarba')
    except Exception as e:
        print('[HdsCautareOarba] tunerul rotirii: %s' % e)
        return mesaj_eroare('')
    refuz = c.roteste(poz, a.get('nume'), a.get('secunde_rotire'))
    if refuz:
        return refuz
    c.opreste_rotirea = t.elibereaza

    def gata(ok, mesaj):
        alocat = bool(getattr(t, 'alocari', 0))
        try:
            t.elibereaza()
        except Exception as e:
            print('[HdsCautareOarba] eliberarea tunerului rotirii: %s' % e)
        if c.faza != ROTIRE:
            return                          # stopped during rotation
        c.opreste_rotirea = None
        if not alocat:
            # tuning did not start (tuner busy): antenna did not move, so it does not search on another satellite.
            c.renunta(mesaj)
            return
        print('[HdsCautareOarba] rotirea spre %s gata (%s): pornesc cautarea' % (poz, 'semnal' if ok else mesaj))
        refuz2 = c.porneste(cerere, a['osc'], poz, cunoscute, a['nume'], candidati, nume_pozitii)
        if refuz2:
            c.renunta(refuz2)
        else:
            _porneste_ceasul()

    t.acordeaza(tp_rotire(poz, cunoscute), gata)
    return None


def tuner_rotire_pe_slot(T, slot):
    """Local adapter for Tuner.tune, whose API implicitly chooses the first satellite tuner.

    We fix the input and re-prepare motor terms BEFORE any allocation or tune, including retries. Allocation,
    tracking, and cancellation remain common. We do not change the global slot choice.
    """
    class RotirePeSlot(T.Tuner):
        def _aloca_si_acordeaza(self):
            self.slot, self._rotor = int(slot), True
            ultima = T.pozitie_motor_stiuta(self.slot)
            self._motor_la = ultima
            self._necunoscuta = ultima is None or T.pozitie_necunoscuta(ultima)
            arc = T.arc_grade(ultima, self._poz) if ultima != self._poz else 0.0
            self._asezare = T.secunde_asezare(arc)
            self._termen = min(self._asezare + 45, 180) if self._asezare else 20
            return super(RotirePeSlot, self)._aloca_si_acordeaza()

    return RotirePeSlot('oarba')


# ---------------------------------------------------------------- Vu+ Solo SE: manufacturer's program, brought on request
def model_vuplus(cale=VUMODEL):
    """Vu+ model with blind search path (MODELE_VUPLUS), from /proc/stb/info/vumodel, or None."""
    try:
        with open(cale) as f:
            model = f.read(64).strip().lower()
    except (IOError, OSError):
        return None
    return model if model in MODELE_VUPLUS else None


def vuplus_pentru(slot, **unde):
    """{'adapter', 'program', 'i2c', 'chip'} for the tuner in the slot (HdsOarbaVuplus.program_pentru), or None."""
    from Components import HdsOarbaVuplus as V
    vu = V.program_pentru(slot, **unde)
    if vu is not None:
        vu['adaptor'] = V.__file__
    return vu


def _arata(text):
    """A message on the TV after a background task (Vu+ program installation), when the search screen is closed."""
    try:
        from Tools import Notifications
        from Screens.MessageBox import MessageBox
        Notifications.AddPopup(text, MessageBox.TYPE_INFO, 15, 'HdsCautareOarba')
    except Exception as e:
        print('[HdsCautareOarba] %s (%s)' % (text, e))


class _CeasSecunda(object):
    """One-second heartbeat of the Vu+ program installation (eTimer), a single one for all steps."""

    def __init__(self, f):
        from enigma import eTimer
        self._t = eTimer()
        try:
            self._t.callback.append(f)
        except AttributeError:
            self._t.timeout.get().append(f)

    def start(self):
        self._t.start(1000, False)

    def stop(self):
        self._t.stop()


def _pe_fir(lucru, gata):
    """work() on a separate thread, done(result, error) on the interface thread."""
    import threading
    from twisted.internet import reactor

    def alearga():
        rez, err = None, None
        try:
            rez = lucru()
        except Exception as e:
            err = e
        reactor.callFromThread(gata, rez, err)
    threading.Thread(target=alearga, name='HdsCautareOarba', daemon=True).start()


# 0.7.7 (BSC, email 6525, Vu+ Solo SE 0.7.6): each step of bringing the Vu+ program has a time limit; until then, the screen could
# remain on "downloading" indefinitely, and the failure appeared only as a window, only after closing the screens. Now the current
# step, with elapsed time, and the reason for failure are visible on the blind search screen and on the web page.
LIMITE_S = {'citesc': 120, 'lista': 300, 'astept': 300, 'instalare': 300}
TEXTE_PAS = {
    'citesc': N_('Pregătesc căutarea oarbă: citesc lista de programe (%s).'),
    'lista': N_('Pregătesc căutarea oarbă: descarc lista de programe de pe internet (%s).'),
    'astept': N_('Pregătesc căutarea oarbă: aștept să se termine altă instalare (%s).'),
    'instalare': N_('Pregătesc căutarea oarbă: instalez programul Vu+ (%s). Căutarea pornește singură după aceea.'),
}
TEXTE_TERMEN = {
    'citesc': N_('Lista de programe nu s-a putut citi în %d minute. Încearcă din nou.'),
    'lista': N_('Lista de programe de pe internet nu s-a descărcat în %d minute. Verifică legătura la internet și '
                'încearcă din nou.'),
    'astept': N_('Altă instalare ține receptorul ocupat de %d minute. Încearcă din nou după ce se termină.'),
    'instalare': N_('Instalarea programului Vu+ pentru căutarea oarbă nu s-a terminat în %d minute. Verifică legătura '
                    'la internet și încearcă din nou.'),
}
# how long a failure is still shown (search screen, web page), if the user does not try again.
ESEC_ARATAT_S = 600


def _ceas_text(secunde):
    secunde = max(0, int(secunde))
    return '%d:%02d' % (secunde // 60, secunde % 60)


class InstalareVuplus(object):
    """Fetches the Vu+ program (PACHET_VUPLUS) from the feed once, via the Extensions path (catalog; internet
    list refreshed if package is missing; opkg job), then calls after() (returns None or refusal text). Interface
    thread only. Phases: idle, reading, list, waiting (another opkg job), installing, done, error. text(): current
    step with elapsed time or, after failure, the cause; shown by search screen (listeners) and web page (stare()).
    Without listener (screen closed), failure also appears as a window. Each step has its limit (LIMITE_S)."""

    def __init__(self, X=None, pe_fir=None, ceas=None, arata=None, timp=None):
        self._x = X
        self._pe_fir = pe_fir or _pe_fir
        self._fabrica_ceas = ceas or _CeasSecunda
        self._ceas = None
        self._arata = arata or _arata
        self._timp = timp or time.time
        self.faza = 'nimic'
        self.dupa = None
        self.lucrare = None
        self.eroare = ''
        self._cand_eroare = 0
        self._din = 0                 # when the current step started
        self._citire = 0              # read count: response from an overdue read is ignored
        self._lista_ceruta = False    # list download started by us (only after this is a missing package a valid response)
        self._descarcare_veche = None  # STARE['download'] before our download (reason is not taken from there)
        self._ascultatori = []

    def X(self):
        if self._x is None:
            from Components import HdsExtensiiLucru
            self._x = HdsExtensiiLucru
        return self._x

    # ---------------------------------------------------------------- status, for screen and page
    def in_curs(self):
        return self.faza in ('citesc', 'lista', 'astept', 'instalare')

    def esec_recent(self):
        return self.faza == 'eroare' and self._timp() - self._cand_eroare < ESEC_ARATAT_S

    def text(self):
        if self.in_curs():
            return _t(TEXTE_PAS[self.faza]) % _ceas_text(self._timp() - self._din)
        if self.esec_recent():
            return self.eroare
        return ''

    def stare(self):
        return {'faza': self.faza, 'in_curs': self.in_curs(), 'eroare': self.esec_recent(), 'text': self.text()}

    def adauga_ascultator(self, f):
        if f not in self._ascultatori:
            self._ascultatori.append(f)

    def scoate_ascultator(self, f):
        if f in self._ascultatori:
            self._ascultatori.remove(f)

    def _anunta(self):
        for f in list(self._ascultatori):
            try:
                f(self)
            except Exception as e:
                print('[HdsCautareOarba] ascultatorul instalarii: %s' % e)

    # ---------------------------------------------------------------- steps
    def porneste(self, dupa):
        self.dupa = dupa
        if self.in_curs():
            return
        self._lista_ceruta = False
        self.eroare = ''
        self._citeste()

    def _pas(self, faza):
        self.faza = faza
        self._din = self._timp()
        if self._ceas is None:
            self._ceas = self._fabrica_ceas(self._bataie)
        self._ceas.start()
        self._anunta()

    def _opreste_ceasul(self):
        if self._ceas is not None:
            self._ceas.stop()

    def _citeste(self):
        self._citire += 1
        n = self._citire
        self._pas('citesc')
        self._pe_fir(self.X().incarcaCatalog, lambda catalog, eroare: self._catalog(catalog, eroare, n))

    def _esec(self, text):
        self.faza = 'eroare'
        self.eroare = text
        self._cand_eroare = self._timp()
        self.dupa = None
        self._opreste_ceasul()
        print('[HdsCautareOarba] programul Vu+: %s' % text)
        if not self._ascultatori:
            self._arata(text)
        self._anunta()

    def _ocupat(self):
        """a list download or another opkg job (TV or page) in progress, or scheduled feed backup"""
        X = self.X()
        return bool(X.descarcareInCurs() or X.lucrareInCurs() or X.rezervaAsteapta())

    def _stare_descarcare(self):
        return (getattr(self.X(), 'STARE', None) or {}).get('descarcare')

    def _motiv_lista(self):
        """reason given by opkg for the list download started by us, when it failed, or '' (not from an older one)"""
        d = self._stare_descarcare()
        if not d or d is self._descarcare_veche or d.get('cod') in (0, None):
            return ''
        return d.get('motiv') or ''

    def _descarca_lista(self):
        """opkg update, started by us, only when receiver is idle; otherwise, the trigger starts it when it becomes free"""
        if self._ocupat():
            return False
        self._descarcare_veche = self._stare_descarcare()
        self._lista_ceruta = True
        self.X().pornesteDescarcarea()
        return True

    def _catalog(self, catalog, eroare, n=None):
        if (n is not None and n != self._citire) or self.faza != 'citesc':
            return
        if eroare is not None or catalog is None:
            return self._esec(_t('Nu am putut citi lista de programe. Încearcă din nou.'))
        X = self.X()
        p = catalog._toate.get(PACHET_VUPLUS)
        if p is None:
            if self._lista_ceruta:
                motiv = self._motiv_lista()
                if motiv:
                    return self._esec(_t('Lista de programe de pe internet nu s-a descărcat: %s') % motiv)
                return self._esec(_t('Programul Vu+ pentru căutarea oarbă nu e în lista de pe internet. Verifică '
                                     'legătura la internet și încearcă din nou.'))
            self._descarca_lista()
            # list is re-read at the first trigger after download ends (or the trigger starts it if another opkg job
            # was running)
            self._pas('lista')
            return
        if self._ocupat():
            self._pas('astept')
            return
        ocupat = X.motivOcupat()
        if ocupat is not None:
            return self._esec(ocupat[0])
        plan, eroare_plan = X.planInstalare(catalog, p)
        if plan is None:
            return self._esec(eroare_plan[0])
        from Components.PluginComponent import plugins
        # a program, not an extension: no "Restart interface" in job result
        plan['repornire'] = False
        self._pas('instalare')
        self.lucrare = X.pornesteLucrarea(plan, plugins=plugins, din_web=False)
        self.lucrare.asculta(self._lucrare)

    def _bataie(self):
        """once per second, while a step runs: end of wait, time limit, text with seconds"""
        if not self.in_curs():
            self._opreste_ceasul()
            return
        if self._timp() - self._din >= LIMITE_S[self.faza]:
            return self._termen()
        if self.faza in ('lista', 'astept') and not self._ocupat():
            if self.faza == 'lista' and not self._lista_ceruta:
                self._descarca_lista()
            else:
                return self._citeste()
        self._anunta()

    def _termen(self):
        faza = self.faza
        l, self.lucrare = self.lucrare, None
        if faza == 'instalare' and l is not None:
            l.lasa(self._lucrare)
            # opkg silent for one minute (network blocked): stopped, like EXIT in Extensions; otherwise it finishes on its own
            try:
                if l.poateOpri():
                    l.opreste()
            except Exception as e:
                print('[HdsCautareOarba] oprirea instalarii: %s' % e)
        self._esec(_t(TEXTE_TERMEN[faza]) % (LIMITE_S[faza] // 60))

    def _lucrare(self, fel, *date):
        if fel != 'gata' or self.faza != 'instalare':
            return
        l, self.lucrare = self.lucrare, None
        rez = getattr(l, 'rezultat', None) or {}
        if rez and not rez.get('reusit'):
            motiv = rez.get('stare') or ''
            if motiv:
                return self._esec(_t('Programul Vu+ pentru căutarea oarbă nu s-a instalat: %s') % motiv)
            return self._esec(_t('Programul Vu+ pentru căutarea oarbă nu s-a putut instala.'))
        self.faza = 'gata'
        self._opreste_ceasul()
        dupa, self.dupa = self.dupa, None
        refuz = dupa() if dupa is not None else None
        if refuz:
            return self._esec(refuz)
        self._anunta()


_INSTALARE = []


def instalare_vuplus():
    if not _INSTALARE:
        _INSTALARE.append(InstalareVuplus())
    return _INSTALARE[0]


def _instaleaza_vuplus(sesiune, cerere, vu, i=None):
    """Starts fetching the Vu+ program and, upon completion, the requested search (no further human step). Returns text to
    show (current step or failure); search screen and web page then follow it via instalare_vuplus()."""
    import os
    i = i or instalare_vuplus()

    def dupa():
        if not os.path.exists(vu['program']):
            return _t('Instalarea programului Vu+ pentru căutarea oarbă nu a reușit. Verifică legătura la internet '
                      'și încearcă din nou.')
        return porneste_pe_receptor(sesiune, cerere)
    i.porneste(dupa)
    return i.text() or _t('Programul Vu+ pentru căutarea oarbă se instalează. Căutarea pornește singură după instalare.')


def scaneaza_canalele(sesiune):
    """'Scan channels': Standard ServiceScan on known + new. Returns None or refusal text."""
    c = cautare()
    lista = c.lista_scanare()
    if c.in_curs() or not lista:
        return _t('Nu e nimic de scanat încă.')
    try:
        from enigma import eDVBFrontendParametersSatellite
        from Screens.ServiceScan import ServiceScan
        from Screens import ScanerSatelit as S
        # on the tuner used for the search (0.7.7, SCN), not the one of the channel started in the meantime
        slot = (c.cerere or {}).get('tuner')
        if slot is None:
            slot = antena(sesiune)['slot']
        parametri = [S.in_parametri(eDVBFrontendParametersSatellite, tp) for tp in lista
                     if not S.motiv_refuz(tp)]
        if not parametri:
            return _t('Nu e nimic de scanat încă.')
        flags = NIT_INFORMATIV | S.steag_golire(c.cerere)
        if c._hife and not _elibereaza_hife(c._hife):
            return mesaj_eroare('blocat')
        sesiune.open(ServiceScan, [{"transponders": parametri, "feid": slot, "flags": flags,
                                    "hds_fel": "satelit/oarba"}])
    except Exception as e:
        print('[HdsCautareOarba] ServiceScan: %s' % e)
        return _t('Scanarea canalelor nu a putut porni.')
    return None
