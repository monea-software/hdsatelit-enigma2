# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""ScanerSatelit.py: satellite scanner of the HDSatelit image.

Written from scratch.

At MENU key, Scan -> Satelit has seven types of scanning, all at the same level, in this order: 1
  "transponder" by transponder, chosen from the satellite list (satellites.xml);
  2 "satellite" the whole satellite;
  3 "mai_multi" multiple satellites: Screens/ScanerMaiMultiSateliti.py screen (mechanism from ScanSetup);
  4 "operator" by operator, from data/operatori-satelit.json (Components/HdsOperatoriSatelit.py): first
                   operators from the user's country, then others, by country; a start transponder, then
                   network search (NIT); 5
  "manual" with manually entered data (frequency, polarization, rate, FEC, system, modulation and, for
                   multistream, stream and PLS sequence);
  6 "dvbt2" DVB-T2 satellite: tune to carrier transponder and HdsComun detector (not ServiceScan); 7 "dab" DAB+
  satellite: same, with DAB profile. The menu sends the type
as an argument: <screen module="ScanerSatelit" screen="ScanerSatelit">"operator"</screen> (Menu.py pastes
the text and passes it through eval). Without argument (type=None) the screen has the "Scan type" row,
so both the old menu entry and Signal Finder work (Satfinder.py sends 'type': '1').

Everything requested of the kernel passes through prepare(type, values): the same function for the screen and for the
web interface, so there are not two truths. Positions remain everywhere 0..3599 (5,0 west = 3550): with motor, the antenna
goes by itself to the requested position, at tuning, from orbital_position (lib/dvb/sec.cpp); a translation in -50 would
send it towards 5,0 EAST (see header in Components/HdsOperatoriSatelit.py). With fixed antenna, it searches only on positions
the antenna sees (NimManager.getSatListForNim), and otherwise it clearly states why not and what can be searched.

Selection lists open in AlegereDinLista (Screens/ScanerCablu.py), where Green chooses the highlighted row;
preview also comes from prepare, same as for Green; symbol rate is checked against driver limits; an error after the
stream detector does not leave the screen hanging; for operators, the antenna is checked before multistream; rows and
systems the kernel does not use are not shown; position is written everywhere the same, „19,2°E". DTH operator
packages (Digi, Focus Sat) stay, with source, in the operator list, and the „by operator" type takes them from
there, with the same values as the old „A channel package" (test: tests/test_pachete_dth.py).
"""
from __future__ import absolute_import, unicode_literals
import json
import os
import re
import time
import _thread
import threading
import weakref

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Sources.List import List
from Components.Sources.StaticText import StaticText
from Components.HdsLatimeText import INDENT
from Components.HdsCursorLista import pune_randurile
from Components import HdsLimiteTuner
from Components.HdsOperatoriSatelit import (FEL_JSON, NUME_TARI, grupe, nume_tara, operator as operator_dupa_id,
                                            operatori, tara_utilizatorului, transponder_hdscomun, transponder_nucleu,
                                            criteriu_operator, STEAG_OPERATOR)

# ---------------------------------------------------------------- constants
CALE_CONFIG = '/etc/enigma2/hdsscaner_satelit.conf'

# Scan types, in menu order. Keys are also the argument in menu.xml.
FELURI = [
    ('transponder', _('După transponder')),
    ('satelit', _('După satelit')),
    ('mai_multi', _('Mai mulți sateliți')),
    ('operator', _('După operator')),
    ('manual', _('Cu date introduse manual')),
    ('dvbt2', _('DVB-T2 prin satelit')),
    ('dab', _('DAB+ prin satelit')),
]
CHEI_FELURI = [c for c, n in FELURI]
# Type in window title, short: title fits even with fonts enlarged to 130 % (HdsBold 52 in 1000 px); full
# name remains in menu and in the type row.
TITLURI_SCURTE = {'manual': _('Manual')}

# Old "What to search" row ('type') -> current type. Signal Finder (Satfinder.py) still sends 'type': '1',
# and someone's config file might still have 'type = 2' (DTH package, now „by operator").
FEL_DIN_TIP = {'0': 'satelit', '1': 'manual', '2': 'operator'}

# Configuration field where the chosen operator is kept, for each type (each type keeps its own choice).
CAMP_OPERATOR = {'operator': 'operator', 'dvbt2': 'operator_dvbt2', 'dab': 'operator_dab'}


def permite_golire(fel, id_operator=None):
    """A filtered list cannot empty transponders shared with other operators."""
    return fel != 'operator' or bool((operator_dupa_id(id_operator) or {}).get('fastscan'))
PROFIL_FEL = {'dvbt2': 't2', 'dab': 'dab'}

DA_NU = [('0', _('Nu')), ('1', _('Da'))]
GOLIRE = [('no', _('Nu')), ('yes', _('Da')), ('yes_hold_feeds', _('Da (păstrează sursele)'))]


def steag_golire(valori, intreg=True):
    """Emptying applies when saving the result; a transponder does not delete the rest of the satellite."""
    alegere = (valori or {}).get('golire', 'no')
    if alegere not in ('yes', 'yes_hold_feeds'):
        return 0
    from enigma import eComponentScan
    flags = eComponentScan.scanRemoveServices
    if alegere == 'yes_hold_feeds':
        flags |= eComponentScan.scanDontRemoveFeeds
    if not intreg:
        flags |= eComponentScan.scanDontRemoveUnscanned
    return flags


def text_golire(valori, intreg=True):
    if (valori or {}).get('golire', 'no') not in ('yes', 'yes_hold_feeds'):
        return ''
    return ' ' + (_('Se înlocuiesc canalele vechi numai de pe satelitul căutat, inclusiv cele dispărute din favorite.')
                  if intreg else _('Se înlocuiesc canalele vechi numai de pe transponderele căutate.'))

# FTA6 (MSG1, tester message 15): "Channels to search" row for single-satellite types; factory default All,
# as before. "Only free" sets the scanOnlyFree flag (lib/dvb/scan.h), like "Only Free scan" from ScanSetup.
CANALE_DE_CAUTAT = [('0', _('Toate')), ('1', _('Numai cele libere'))]

# Action rows at the end of the screen list (only arrows and OK): for types in PROFIL_FEL „Streams and
# settings” (HdsComun window of the type, like Blue), then „Search now” (like Green), always last, so UP from the
# first row reaches it. They are not fields: they do not enter _FIELDS, in the saved configuration or in what
# the /scan web page reads.
RAND_CAUTA = '_cauta'
RAND_FLUXURI = '_fluxuri'

# List-type fields that have more than this many values are chosen from a window (OK), not just with left/right.
PRAG_ALEGERE = 6

# DVB systems (code enigma2 / lamedb). Only the two that the kernel tunes (DVB-S2X, TURBO FEC and ISDB-S would
# be refused only at Green). transponder_manual also responds clearly to 2-4 codes, if they come from an old
# configuration or a manually made web request.
SISTEME = [
    (0, _('DVB-S  (QPSK clasic)')),
    (1, 'DVB-S2'),
]

# Polarizari
POLARIZARI = [
    (0, _('H: orizontal (liniar)')),
    (1, _('V: vertical (liniar)')),
    (2, _('L: circular stânga (LHCP)')),
    (3, _('R: circular dreapta (RHCP)')),
]

# FEC (Inner FEC): enigma2 codes
FEC_VALORI = [
    (0,  _('Auto')),
    (1,  '1/2'), (2,  '2/3'), (3,  '3/4'),
    (4,  '5/6'), (5,  '7/8'), (6,  '8/9'),
    (7,  '3/5'), (8,  '4/5'), (9,  '9/10'),
    (10, '2/5'), (11, '6/7'), (12, '7/9'),
    (13, '77/90'),  # DVB-S2X
    (14, '32/45'),  # DVB-S2X
    (15, _('Niciuna')),
]

# Satellite modulations
MODULATII = [
    (0, _('Auto')),
    (1, 'QPSK'),   (2, '8PSK'),   (3, 'QAM16'),
    (4, '16APSK'), (5, '32APSK'),
]

# Roll-off factor: only values from the kernel (0,15, 0,10 and 0,05 are DVB-S2X, which it does not have)
ROLLOFF = [
    (0, '0,35'),
    (1, '0,25'),
    (2, '0,20'),
]

# Pilot
PILOT = [
    (2, _('Auto')),
    (0, _('Oprit')),
    (1, _('Pornit')),
]

# Inversare spectru
INVERSARE = [(2, _('Auto')), (0, _('Normal')), (1, _('Inversat'))]

# PLS (Physical Layer Scrambling) sequence of a multistream transponder: pls_mode code from kernel
# (lib/dvb/frontendparms.h: 0 Root, 1 Gold, 2 Combo). Gold is first: in this form operators publish it.
PLS_MODURI = [
    (1, 'Gold'),
    (0, 'Root'),
    (2, 'Combo'),
]

# ---------------------------------------------------------------- what the DVB-S2 image kernel
# receives with FEC Auto is accepted by prepare_sat on DVB API 5 and arrives as FEC_AUTO to the driver.
# Modulation must be chosen. Everything leaving here towards
# ServiceScan passes through the values below, taken from lib/dvb/frontendparms.h (eDVBFrontendParametersSatellite) and
# from the switches in frontend.cpp.
SISTEM_DVB_S, SISTEM_DVB_S2 = 0, 1
FEC_DVBS = [0, 1, 2, 3, 4, 5, 15]        # Auto, 1/2, 2/3, 3/4, 5/6, 7/8, Niciuna (ramura DVB-S primeste Auto)
FEC_DVBS2 = [0, 1, 7, 2, 3, 8, 4, 5, 6, 9]   # Auto, 1/2, 3/5, 2/3, 3/4, 4/5, 5/6, 7/8, 8/9, 9/10
MOD_DVBS = [0, 1]                        # Auto, QPSK (DVB-S is always QPSK)
MOD_DVBS2 = [1, 2, 4, 5]                 # QPSK, 8PSK, 16APSK, 32APSK
FEC_APSK = {4: [0, 2, 3, 8, 4, 6, 9], 5: [0, 3, 8, 4, 6, 9]}
ROLLOFF_VALIDE = [0, 1, 2]               # 0.35, 0.25, 0.20
# Offer automatic FEC alongside the explicit DVB-S2 code rates for each modulation.
COMBINATII_DVBS2 = ([(2, f) for f in (0, 7, 2, 3, 4, 6, 9)] + [(1, f) for f in (0, 1, 7, 2, 3, 8, 4, 6, 9)]
                    + [(m, f) for m in (4, 5) for f in FEC_APSK[m]])
TOLERANTA_KHZ = 3000                     # how much the entered frequency can deviate from the one in
# satellites.xml Symbol rate: limits are those of each tuner, from FE_GET_INFO (symbol_rate_min/max), read in the
# background by Components/HdsLimiteTuner; uses _rate_refused. An unknown margin does not refuse the scan. There is no
# fixed image limit (SF8008 Si2166D declares 100-80000 kSymb/s, Viper 4K V20 1000-60000).
# DVB-S2 Multistream (lib/dvb/hdsmultistream.h): stream (ISI) is a byte, PLS code has 18 bits
ISI_MAX = 255
PLS_COD_MAX = 262143


def _int(v, implicit):
    try:
        return int(v)
    except (ValueError, TypeError):
        return implicit


def _da(v):
    return str(v).strip().lower() in ('1', 'true', 'da', 'yes')


def _nume_valoare(lista, cod):
    for c, desc in lista:
        if c == cod:
            return desc
    return str(cod)


def sistem_ales(valoare):
    """The „System" row has only DVB-S (0) and DVB-S2 (1). Any other code, written by an old version of the screen
    (DVB-S2X, TURBO FEC, ISDB-S), switches to DVB-S2."""
    return str(SISTEM_DVB_S) if _int(valoare, SISTEM_DVB_S2) == SISTEM_DVB_S else str(SISTEM_DVB_S2)


def _sistem_nucleu(c):
    """System in config as the kernel sees it: DVB-S2X (2) tunes as DVB-S2."""
    s = _int(c.get('sistem'), SISTEM_DVB_S2)
    return SISTEM_DVB_S2 if s == 2 else s


def _coduri_permise(cheie, c, lista):
    """Values through which OK, left and right pass: only those the kernel receives for the chosen system."""
    s2 = _sistem_nucleu(c) == SISTEM_DVB_S2
    if cheie == 'fec':
        return FEC_APSK.get(_int(c.get('mod'), -1), FEC_DVBS2) if s2 else FEC_DVBS
    if cheie == 'mod':
        return MOD_DVBS2 if s2 else MOD_DVBS
    if cheie == 'rolloff':
        return ROLLOFF_VALIDE
    return [x[0] for x in lista]


def _descriere_tp(tp):
    """Ex.: 11739 V 27500 DVB-S 3/4 QPSK; multistream: 12564 V 35294 DVB-S2 2/3 8PSK flux 11 PLS Gold 131070"""
    pol = tp['polarisation']
    text = '%d %s %d %s %s %s' % (
        tp['frequency'] // 1000, 'HVLR'[pol] if 0 <= pol <= 3 else '?', tp['symbol_rate'] // 1000,
        'DVB-S2' if tp['system'] == SISTEM_DVB_S2 else 'DVB-S',
        _nume_valoare(FEC_VALORI, tp['fec']), _nume_valoare(MODULATII, tp['modulation']))
    ms = text_multistream(tp)
    return text + ' ' + ms if ms else text


def _pls_implicit(mod, cod):
    """Default PLS sequence in any writing of it: Gold 0, Combo 0, Root 1 and Root 0 (lists without PLS write it)."""
    if mod == 0:
        return cod in (0, 1)
    return cod == 0


def are_multistream(tp):
    """The transponder requires a stream (is_id 0..255) or a PLS sequence other than the default one. Same rule as in the
    kernel (lib/dvb/hdsmultistream.h, cereFlux): only then does the driver receive DTV_STREAM_ID."""
    isi = _int(tp.get('is_id'), -1)
    if 0 <= isi <= ISI_MAX:
        return True
    return not _pls_implicit(_int(tp.get('pls_mode'), 1), _int(tp.get('pls_code'), 0))


def cere_tuner_multistream(tp):
    """The transponder needs a tuner that chooses the stream: a 1..255 stream or a chosen PLS sequence. The 0 stream with
    default sequence (what some lists write for a regular transponder) does not require such a thing: any tuner catches
    it, tuned without filter. Same rule as in the kernel (lib/dvb/hdsmultistream.h, cereTunerMultistream)."""
    if not are_multistream(tp):
        return False
    return not (_int(tp.get('is_id'), -1) == 0
                and _pls_implicit(_int(tp.get('pls_mode'), 1), _int(tp.get('pls_code'), 0)))


def text_multistream(tp):
    """„stream 11 PLS Gold 131070", „stream 10", „PLS Root 8"; '' without multistream."""
    if not are_multistream(tp):
        return ''
    parti = []
    isi = _int(tp.get('is_id'), -1)
    if 0 <= isi <= ISI_MAX:
        parti.append(_('flux %d') % isi)
    mod, cod = _int(tp.get('pls_mode'), 1), _int(tp.get('pls_code'), 0)
    if not _pls_implicit(mod, cod):
        parti.append('PLS %s %d' % (_nume_valoare(PLS_MODURI, mod), cod))
    return ' '.join(parti)


def nucleu_multistream():
    """The image kernel has the stream and PLS in eDVBFrontendParametersSatellite (lib/dvb/frontendparms.h)."""
    try:
        from enigma import eDVBFrontendParametersSatellite
        p = eDVBFrontendParametersSatellite()
        return all(hasattr(p, c) for c in ('is_id', 'pls_mode', 'pls_code'))
    except Exception:
        return False


def tuner_multistream(nim, slot):
    """The satellite tuner can select the stream (NIM.isMultistream: "DVB-S2X" or "Multistream: yes" in
    /proc/bus/nim_sockets) and the core has the fields. Without one of them, multistream transponders cannot be scanned."""
    try:
        if not nim.nim_slots[slot].isMultistream():
            return False
    except Exception:
        return False
    return nucleu_multistream()


def text_pozitie(orbpos):
    """Raw position in text, in the menu language (Components/HdsGrade.py): 192 -> 19,2°E, 3550 -> 5,0°W (west; in English
    5.0°W). "?" when it is not a position."""
    from Components.HdsGrade import pozitieOrbitala
    return pozitieOrbitala(_int(orbpos, None)) or '?'


def nume_satelit(orbpos, nume):
    """Satellite name with position written as in the rest of the image (Components/HdsGrade.numeSatelit): '19.2E Astra 1N/1P"
    (satellites.xml) becomes '19,2°E Astra 1N/1P"; the position is the one from the name, when the name has it ('177.0W C-band NSS
    9", with position -1771 in satellites.xml, remains '177,0°W", not '177,1°W"); without a name, the position remains."""
    from Components.HdsGrade import numeSatelit
    return numeSatelit(_int(orbpos, None), nume) or text_pozitie(orbpos)


def cheie_tp(tp):
    """Key of a transponder in the satellite list: frequency kHz, polarization, SR (e.g., 11739000:1:27500000). For a
    selected stream, the stream (12564000:1:35294000:11) is added so that streams of the same frequency are not confused; keys
    of regular transponders remain as they were, so the saved configuration finds them."""
    cheie = '%d:%d:%d' % (tp['frequency'], tp['polarisation'], tp['symbol_rate'])
    isi = _int(tp.get('is_id'), -1)
    return cheie + (':%d' % isi if 0 <= isi <= ISI_MAX else '')


def _descriere_hdscomun(tp):
    """Ex.: 39,0°E 11760 H 16515; frequency with decimal when it is not a whole MHz (19,2°E 12460,5 H 27500), as operators
    publish it: rounded, it would show a different transponder."""
    khz = _int(tp.get('frecventa'), 0)
    frecventa = '%d' % (khz // 1000) if khz % 1000 == 0 else '%d,%d' % (khz // 1000, (khz % 1000) // 100)
    return '%s %s %s %d' % (text_pozitie(tp.get('pozitie')), frecventa, tp.get('pol') or '?',
                            _int(tp.get('sr'), 0) // 1000)


def motiv_refuz(tp, slot=None):
    """Why the core would refuse the transponder (text), or None if it accepts it. Same rules as prepare_sat and
    setFrontend from lib/dvb/frontend.cpp."""
    if tp['frequency'] <= 0 or tp['symbol_rate'] <= 0:
        return _('frecvența sau rata de simbol lipsește')
    if tp['frequency'] > 0xffffffff:
        return _('Frecvența depășește limita numerică a receptorului.')
    motiv = _rata_refuzata(tp['symbol_rate'], slot, tp.get('orbital_position'))
    if motiv:
        return motiv
    if tp['polarisation'] not in (0, 1, 2, 3):
        return _('polarizare necunoscută')
    if are_multistream(tp):
        if tp['system'] != SISTEM_DVB_S2:
            return _('multistream există numai în DVB-S2')
        if not 0 <= _int(tp.get('pls_code'), 0) <= PLS_COD_MAX:
            return _('codul PLS trebuie să fie între 0 și %d') % PLS_COD_MAX
    if tp['system'] == SISTEM_DVB_S:
        if tp['modulation'] in FEC_APSK:
            return _('La DVB-S modulația e numai QPSK (1) sau Auto (0).')
        return None
    if tp['system'] != SISTEM_DVB_S2:
        return _('sistem pe care imaginea nu îl știe')
    if tp['fec'] not in FEC_DVBS2:
        return 'DVB-S2 FEC %s %s' % (tp['fec'], _('(valoare invalidă)'))
    if tp['modulation'] not in MOD_DVBS2:
        return _('modulație pe care imaginea nu o știe încă')
    if tp['modulation'] in FEC_APSK and tp['fec'] not in FEC_APSK[tp['modulation']]:
        return '%s: FEC %s' % (_nume_valoare(MODULATII, tp['modulation']),
                              _nume_valoare(FEC_VALORI, tp['fec']))
    return None


def _rata_refuzata(sr, slot=None, pozitie=None):
    """Reason only outside a known margin (sr in symbols/s), otherwise None.

    Zero in text keeps the margin undeclared by the driver, without inventing a threshold.
    """
    minim, maxim = HdsLimiteTuner.limite_sr(slot, pozitie)
    if not ((minim is not None and sr < minim) or (maxim is not None and sr > maxim)):
        return None
    if minim is not None and maxim is not None:
        return _('rata de simbol %d kSymb/s nu e primită de tuner (%d-%d kSymb/s)') % (
            sr // 1000, minim // 1000, maxim // 1000)
    # the driver reports only one margin: only it is shown, not a "0" that does not belong to the tuner
    if minim is not None:
        return _('rata de simbol %d kSymb/s e sub cea mai mică pe care o primește tunerul (%d kSymb/s)') % (
            sr // 1000, minim // 1000)
    return _('rata de simbol %d kSymb/s e peste cea mai mare pe care o primește tunerul (%d kSymb/s)') % (
        sr // 1000, maxim // 1000)


def _multistream_din_xml(x):
    """{'is_id', 'pls_mode', 'pls_code'} from a tuple in satellites.xml, or {} without multistream."""
    if len(x) <= 14:
        return {}
    ms = {'is_id': x[12], 'pls_mode': x[13], 'pls_code': x[14]}
    return ms if are_multistream(ms) else {}


def transpondere_satelit(orbpos, transpondere_xml, multistream=True, slot=None):
    """All satellite transponders from satellites.xml (nimmanager.getTransponders(orbpos)), as in
    ScanSetup.getInitialTransponderList. The tuple comes from lib/dvb/db.cpp (readSatellites): (0, frequency kHz,
    SR symb/s, pol, fec, system, modulation, inversion, rolloff, pilot, tsid, onid, is_id, pls_mode, pls_code,
    t2mi_plp_id, t2mi_pid). The frequency is already in kHz and SR in symbols/s, so here it is NOT multiplied by 1000.
    Multistream transponders receive is_id, pls_mode and pls_code; with multistream=False (the tuner cannot select
    the stream) those requiring a multistream tuner (cere_tuner_multistream: not the stream 0 with default sequence) are
    skipped. Returns (good, skipped), skipped = [(tp, reason)]."""
    bune, sarite = [], []
    for x in transpondere_xml or []:
        if x[0] != 0:
            continue
        tp = {'frequency': x[1], 'symbol_rate': x[2], 'polarisation': x[3], 'fec': x[4],
              'inversion': x[7] if x[7] in (0, 1, 2) else 2, 'orbital_position': orbpos,
              # XML can name DVB-S2X with 2; as with manual entry, the tuning is DVB-S2.
              'system': SISTEM_DVB_S2 if x[5] == 2 else x[5], 'modulation': x[6],
              'rolloff': x[8] if x[8] in ROLLOFF_VALIDE else 0, 'pilot': x[9] if x[9] in (0, 1, 2) else 2}
        tp.update(_multistream_din_xml(x))
        motiv = motiv_refuz(tp, slot)
        if not motiv and not multistream and cere_tuner_multistream(tp):
            motiv = _('multistream, iar tunerul nu poate alege fluxul')
        if motiv:
            sarite.append((tp, motiv))
        else:
            bune.append(tp)
    return bune, sarite


def _lnb_liniar(nim, slot, orbpos):
    """Resolve the selected input only. Leave unknown or circular installations alone."""
    try:
        cfg = nim.getNimConfig(slot)
        if cfg.configMode.value in ('equal', 'loopthrough', 'satposdepends'):
            cfg = nim.getNimConfig(nim.sec.getRoot(slot, int(cfg.connectedTo.value)))
        if cfg.configMode.value == 'simple':
            return not getattr(getattr(cfg, 'simpleDiSEqCSetCircularLNB', None), 'value', False)
        if cfg.configMode.value == 'advanced':
            # An explicit dish assignment takes precedence over all-satellite motor entries.
            for pos in (orbpos, 3601, 3602, 3603, 3604):
                sat = cfg.advanced.sat.get(pos)
                if sat is None or not int(sat.lnb.value):
                    continue
                lnb = cfg.advanced.lnb[int(sat.lnb.value)]
                if lnb.lof.value == 'user_defined':
                    return not (int(lnb.lofl.value) == int(lnb.lofh.value) == 10750)
                return lnb.lof.value in ('universal_lnb', 'unicable', 'c_band', 'c_band_5750', 'c_band_bandstacked')
    except (AttributeError, LookupError, TypeError, ValueError):
        return False
    return False


def lista_scanare_satelit(nim, slot, orbpos):
    """Keep the original catalog and add missing linear attempts only for a full scan."""
    rows = nim.getTransponders(orbpos) or []
    circular = [tuple(x) for x in rows if x[0] == 0 and x[3] in (2, 3)]
    if not circular or not _lnb_liniar(nim, slot, orbpos):
        return rows
    # L/R select just one voltage each. Either linear probe can receive the carrier.
    result = list(rows)
    seen = {tuple(x) for x in rows}
    for row in circular:
        for pol in (0, 1):
            candidate = row[:3] + (pol,) + row[4:]
            if candidate not in seen:
                seen.add(candidate)
                result.append(candidate)
    return result


def _cauta_in_xml(frecventa_khz, pol, transpondere_xml):
    """The transponder from satellites.xml with the same polarization and the closest frequency, under TOLERANTA_KHZ."""
    gasit, dif_min = None, TOLERANTA_KHZ + 1
    for x in transpondere_xml or []:
        if x[0] == 0 and x[3] == pol:
            dif = abs(x[1] - frecventa_khz)
            if dif < dif_min:
                gasit, dif_min = x, dif
    return gasit


def _fluxuri_in_xml(frecventa_khz, pol, transpondere_xml):
    """Multistream streams from satellites.xml on the same frequency (under TOLERANTA_KHZ) and polarization:
    [{'is_id', 'pls_mode', 'pls_code'}], without repetitions."""
    rez = []
    for x in transpondere_xml or []:
        if x[0] == 0 and x[3] == pol and abs(x[1] - frecventa_khz) <= TOLERANTA_KHZ:
            ms = _multistream_din_xml(x)
            if ms and ms not in rez:
                rez.append(ms)
    return rez


def transponder_manual(c, transpondere_xml, slot=None):
    """Manually entered transponder, brought to values that the core accepts. Returns
    (tp, note, error, de_ales): error =
      text for the user when it cannot be scanned at all (tp is then None); de_ales =
      [(text, (modulation, fec))] when it is DVB-S2 without FEC or real modulation and the transponder is not
                in satellites.xml; the user chooses, Auto is no longer sent."""
    note = []
    frecventa, sr = _int(c.get('frecventa'), 0), _int(c.get('sr'), 0)
    if frecventa <= 0 or sr <= 0:
        return None, note, _('Introdu frecvența (MHz) și rata de simbol (kSymb/s) ale transponderului.'), None
    motiv = _rata_refuzata(sr * 1000, slot, _int(c.get('pozitie'), None))
    if motiv:
        # before FEC selection: otherwise a wrong rate for DVB-S2 would have requested the FEC, not said what is wrong
        return None, note, _('Nu se poate căuta: %s.') % motiv, None
    sistem = _int(c.get('sistem'), SISTEM_DVB_S2)
    if sistem in (3, 4):
        return None, note, _('%s: tunerul acestui receptor nu are demodulator pentru acest sistem. '
                             'Alege DVB-S sau DVB-S2.') % ('TURBO FEC' if sistem == 3 else 'ISDB-S'), None
    if sistem == 2:
        sistem = SISTEM_DVB_S2
        note.append(_('DVB-S2X se caută ca DVB-S2.'))
    if sistem not in (SISTEM_DVB_S, SISTEM_DVB_S2):
        return None, note, _('Sistem necunoscut (%s). Alege DVB-S sau DVB-S2.') % c.get('sistem'), None
    pol = _int(c.get('pol'), 0)
    if pol not in (0, 1, 2, 3):
        return None, note, _('Polarizare necunoscută (%s).') % c.get('pol'), None
    tp = {'frequency': frecventa * 1000, 'symbol_rate': sr * 1000,     # MHz -> kHz, kSymb/s -> Symb/s
          'polarisation': pol, 'fec': _int(c.get('fec'), 0), 'inversion': _int(c.get('inversare'), 2),
          'orbital_position': _int(c.get('pozitie'), 192), 'system': sistem,
          'modulation': _int(c.get('mod'), 0), 'rolloff': _int(c.get('rolloff'), 0), 'pilot': _int(c.get('pilot'), 2)}
    if _da(c.get('t2mi')):
        plp, pid = _int(c.get('t2mi_plp'), -1), _int(c.get('t2mi_pid'), -1)
        if sistem != SISTEM_DVB_S2 or not 0 <= plp <= 255 or not 32 <= pid <= 8190:
            return None, note, _('T2-MI requires DVB-S2, a PLP from 0 to 255 and a PID from 32 to 8190.'), None
        tp.update(t2mi_plp_id=plp, t2mi_pid=pid)
    if tp['inversion'] not in (0, 1, 2):
        tp['inversion'] = 2
    if tp['pilot'] not in (0, 1, 2):
        tp['pilot'] = 2
    if tp['rolloff'] not in ROLLOFF_VALIDE:
        tp['rolloff'] = 0
        note.append(_('Factorul de rotunjire ales nu e primit de tuner, s-a folosit 0,35.'))
    if _da(c.get('multistream')):
        text_isi = str(c.get('is_id') if c.get('is_id') is not None else '').strip()
        isi = _int(text_isi, -2) if text_isi else -1
        if not -1 <= isi <= ISI_MAX:
            return None, note, _('Fluxul (ISI) e un număr între 0 și %d. Lasă-l gol dacă știi numai codul PLS.') \
                % ISI_MAX, None
        mod = _int(c.get('pls_mod'), 1)
        if mod not in (0, 1, 2):
            mod = 1
        cod = _int(c.get('pls_cod'), 0)
        if not 0 <= cod <= PLS_COD_MAX:
            return None, note, _('Codul PLS e un număr între 0 și %d.') % PLS_COD_MAX, None
        tp.update(is_id=isi, pls_mode=mod, pls_code=cod)
        if not are_multistream(tp):
            note.append(_('Multistream fără flux și fără cod PLS: se caută ca un transponder obișnuit.'))
        elif sistem == SISTEM_DVB_S:
            sistem = tp['system'] = SISTEM_DVB_S2
            note.append(_('Multistream există numai în DVB-S2: se caută ca DVB-S2.'))
    if sistem == SISTEM_DVB_S:
        if tp['modulation'] in FEC_APSK:
            return None, note, motiv_refuz(tp, slot), None
        if tp['fec'] not in FEC_DVBS:
            tp['fec'] = 0
        if tp['modulation'] not in MOD_DVBS:
            tp['modulation'] = 1
    gasit = _cauta_in_xml(tp['frequency'], pol, transpondere_xml)
    fluxuri = _fluxuri_in_xml(tp['frequency'], pol, transpondere_xml)
    if fluxuri and not are_multistream(tp):
        if len(fluxuri) == 1:
            tp.update(fluxuri[0])
            if sistem == SISTEM_DVB_S:
                sistem = tp['system'] = SISTEM_DVB_S2
            note.append(_('Fluxul și secvența PLS sunt luate din lista receptorului: %s.') % text_multistream(tp))
        else:
            note.append(_('Pe %d MHz lista receptorului are mai multe fluxuri (%s); se caută fără să se aleagă unul. '
                          'Pentru unul anume pune „Multistream” pe Da și scrie fluxul.')
                        % (frecventa, ', '.join(text_multistream(f) for f in fluxuri)))
    lipsa = (sistem == SISTEM_DVB_S and tp['fec'] == 0) or (sistem == SISTEM_DVB_S2 and motiv_refuz(tp, slot) is not None)
    if gasit is None:
        note.append(_('%d MHz nu e în lista receptorului pentru acest satelit, se caută cu valorile introduse.')
                    % frecventa)
    elif lipsa and sistem == SISTEM_DVB_S2 and tp['fec'] == 0:
        # A missing modulation does not make automatic FEC or the selected system unspecified.
        if gasit[2] == tp['symbol_rate'] and gasit[5] in (SISTEM_DVB_S2, 2) and gasit[6] in MOD_DVBS2:
            tp['modulation'] = gasit[6]
    elif lipsa:
        proba = dict(tp, system=gasit[5], fec=gasit[4], modulation=gasit[6],
                     rolloff=gasit[8] if gasit[8] in ROLLOFF_VALIDE else 0,
                     pilot=gasit[9] if gasit[9] in (0, 1, 2) else 2)
        if motiv_refuz(proba, slot) is None:
            tp = proba
            note.append(_('Sistemul, FEC-ul și modulația sunt luate din lista receptorului: %s.') % _descriere_tp(tp))
    if tp['system'] == SISTEM_DVB_S2 and motiv_refuz(tp, slot) is not None:
        fec_permise = FEC_APSK.get(tp['modulation'], FEC_DVBS2)
        potrivite = [(m, f) for m, f in COMBINATII_DVBS2
                     if (tp['modulation'] not in MOD_DVBS2 or m == tp['modulation'])
                     and (tp['fec'] not in fec_permise or f == tp['fec'])] or list(COMBINATII_DVBS2)
        de_ales = [('%s %s' % (_nume_valoare(MODULATII, m), _nume_valoare(FEC_VALORI, f)), (m, f)) for m, f in potrivite]
        return tp, note, None, de_ales
    return tp, note, None, None


def steag_libere(valori):
    """Core flag for the "Channels to scan" row: scanOnlyFree with "Free only", otherwise 0."""
    if not _da((valori or {}).get('libere')):
        return 0
    try:
        from enigma import eComponentScan
        return eComponentScan.scanOnlyFree
    except Exception:
        return 64                                  # lib/dvb/scan.h: scanOnlyFree = 64


def text_libere(flags):
    """Phrase added to the scan text when only free channels are kept."""
    if not flags & steag_libere({'libere': '1'}):
        return ''
    return ' ' + _('Se păstrează numai canalele libere (necodate).')


def text_manual(tp, nume, note, cu_retea=False):
    """What is scanned at "With manually entered data": preview and status, before and after start (P11)."""
    # with the "Network scan" row set to Yes, it is stated, as with "By transponder", that transponders from the signal are also added
    text = _('Căutare pe transponderul %s, satelitul %s.') % (_descriere_tp(tp), nume) + ' ' + \
        (_('Se adaugă și transponderele anunțate în semnal.') if cu_retea else _('Numai acest transponder.'))
    if note:
        text += ' ' + ' '.join(note)
    if tp.get('t2mi_plp_id', -1) >= 0:
        text += ' ' + _('T2-MI PLP %d, PID %d.') % (tp['t2mi_plp_id'], tp['t2mi_pid'])
    return text


def in_parametri(clasa, tp):
    """dict -> eDVBFrontendParametersSatellite; the class is received as a test so it can use a simulated one."""
    parm = clasa()
    for camp, valoare in tp.items():
        setattr(parm, camp, valoare)
    return parm


# ---------------------------------------------------------------- the tuner and the antenna
def _nimmanager(nim=None):
    if nim is not None:
        return nim
    try:
        from Components.NimManager import nimmanager
        return nimmanager
    except Exception as e:
        print('[ScanerSatelit] NimManager nu se poate citi: %s' % e)
        return None


# types on a satellite started with ServiceScan on the scanner's chosen tuner: they receive the "Tuner" row when the satellite
# is on two tuners (0.7.7, SCN); DVB-T2 and DAB+ do not (their tuning chooses its own tuner, Hds/DabT2/tuner.alege_slot)
FELURI_CU_TUNER = ('transponder', 'satelit', 'manual', 'operator')


def _legat_de_acelasi_fel(nim, n):
    """The tuner receives the signal through another of the same type ("loopthrough" or the second cable of the LNB with motor,
    "satposdepends"): it is not scanned on it, as in Screens/ScanSetup.py (the "Tuner" row)."""
    if getattr(n, 'config_mode', '') not in ('loopthrough', 'satposdepends'):
        return False
    try:
        radacina = nim.sec.getRoot(n.slot_id, int(n.config.connectedTo.value))
        return n.type == nim.nim_slots[radacina].type
    except Exception:
        return False


def sloturi_satelit(nim):
    """Satellite tuners with antenna connected, in their order: DVB-S and not "nothing connected" (config_mode 'nothing'),
    like the tuner selection for DAB+ / DVB-T2 tuning (Hds/DabT2/tuner.alege_slot). 0.7.7 (SCN, dorinelu forum 795 #2793):
    without advanced tuners without any satellite and without those linked to a tuner of the same type, same rules as the
    "Tuner" row in "Multi-satellite" (ScanerMaiMultiSateliti.tunere_satelit), otherwise "Multi-satellite" from web and blind
    scan would remain on a tuner A without an antenna."""
    rez = []
    for n in nim.nim_slots:
        try:
            if not n.isCompatible('DVB-S') or getattr(n, 'config_mode', '') == 'nothing':
                continue
            if getattr(n, 'config_mode', '') == 'advanced' and not nim.getSatListForNim(n.slot):
                continue
            if _legat_de_acelasi_fel(nim, n):
                continue
        except Exception:
            continue
        rez.append(n.slot)
    return rez


def descriere_tuner(nim, slot):
    """Tuner name on screen, as in the "Tuner" row in ScanSetup ("Tuner B: ...")."""
    for n in nim.nim_slots:
        if n.slot == slot:
            text = getattr(n, 'friendly_full_description', '') or ''
            if text:
                return text
    return '%s %s' % (_('Tuner'), chr(ord('A') + int(slot)))


def tunere_alegere(nim, sloturi):
    """[(slot as text, name)] for the "Tuner" row (on TV and in web)."""
    return [(str(s), descriere_tuner(nim, s)) for s in sloturi]


def tunere_mai_multi(nim):
    """Tuners in the "Tuner" row of the "Multi-satellite" type (TV and web): sloturi_satelit."""
    return sloturi_satelit(nim)


def slot_mai_multi(nim, ales=None):
    """The tuner on which "Multi-satellite" runs: the one chosen by the user ("Tuner" row, remembered), if it is still a good one; otherwise
    the first one (slot_satelit)."""
    sloturi = tunere_mai_multi(nim)
    ales = _int(ales, None)
    if ales is not None and ales in sloturi:
        return ales
    return slot_satelit(nim)


def slot_serviciu(sesiune=None):
    """(slot, position) of the satellite channel currently started (service frontend: tuner_number and orbital_position),
    or (None, None): nothing started, cable, terrestrial or network channel."""
    try:
        if sesiune is not None:
            serviciu = sesiune.nav.getCurrentService()
        else:
            import NavigationInstance
            serviciu = NavigationInstance.instance.getCurrentService()
        fi = serviciu and serviciu.frontendInfo()
        if not fi:
            return None, None
        date = fi.getFrontendData() or {}
        tp = fi.getTransponderData(True) or {}
        if 'DVB-S' not in str(tp.get('tuner_type', 'DVB-S')):
            return None, None
        slot, pozitie = date.get('tuner_number'), tp.get('orbital_position')
        if slot is None or pozitie is None:
            return None, None
        return int(slot), int(pozitie)
    except Exception:
        return None, None


def slot_satelit(nim):
    """First satellite tuner with antenna connected (on Viper 4K V20 there is only one); without any connected, the first satellite
    tuner; otherwise None."""
    sloturi = sloturi_satelit(nim)
    if sloturi:
        return sloturi[0]
    for n in nim.nim_slots:
        if n.isCompatible('DVB-S'):
            return n.slot
    return None


def avertizare_model_satelit(nim=None):
    """Skip the image lookup for a detected but unconfigured tuner. Pass no manager after a failed slot lookup."""
    if nim is not None:
        try:
            if any(n.isCompatible('DVB-S') for n in nim.nim_slots):
                return ''
        except AttributeError:
            return ''
    try:
        from Components.HdsPazaModel import avertizareTrioScanare
    except ImportError:
        return ''
    return avertizareTrioScanare()


def sateliti_tuner(nim, slot):
    """[(position, name)]: satellites that this tuner's antenna sees. With motor, they are all from satellites.xml."""
    try:
        return [(x[0], nume_satelit(x[0], x[1])) for x in nim.getSatListForNim(slot) or []]
    except Exception as e:
        print('[ScanerSatelit] eroare la citirea satelitilor configurati: %s' % e)
        return []


# The receiver's satellites are those of ALL satellite tuners (tfrc, LinuxSat 164155, Octagon SF8008: DAB+ scan refuses 39,0E,
# "antenna does not see the satellite", although the user is watching a channel from 39,0E right then; the scanner read only the
# first tuner, and 39,0E was on the second). Scanning on a satellite runs on the tuner that has it (slot_pentru), like zap, where
# the core takes any tuner that has the satellite, and like DAB+ / DVB-T2 tuning (Hds/DabT2/tuner.alege_slot).
def sateliti_receptor(nim):
    """[(position, name)]: satellites received by at least one satellite tuner, without duplicates, in the order of the tuners (first
    those of the first one). With a single tuner it is exactly sateliti_tuner(nim, slot_satelit(nim))."""
    sloturi = sloturi_satelit(nim)
    if not sloturi:
        slot = slot_satelit(nim)
        sloturi = [slot] if slot is not None else []
    rez, vazute = [], set()
    for slot in sloturi:
        for p, nume in sateliti_tuner(nim, slot):
            if p not in vazute:
                vazute.add(p)
                rez.append((p, nume))
    return rez


def tunere_pentru(nim, orbpos):
    """Satellite tuners (sloturi_satelit) that have the orbpos satellite in their list, in their order."""
    if orbpos is None:
        return []
    return [slot for slot in sloturi_satelit(nim) if orbpos in [p for p, _n in sateliti_tuner(nim, slot)]]


def slot_pentru(nim, orbpos, ales=None, dupa_serviciu=False):
    """The tuner on which the orbpos satellite is scanned, among those that have it (tunere_pentru); None when no tuner has it. Default
    is the first one, like the core at zap and like Hds/DabT2/tuner.alege_slot. 0.7.7 (SCN, dorinelu forum 795 #2793: same satellite
    on two tuners, one without cable): `ales` = tuner chosen by the user in the "Tuner" row, when it has it; `dupa_serviciu`
    = otherwise the tuner of the channel currently started (slot_serviciu), when it has the satellite in its list: it definitely
    has a cable (tuner A left on 19,2E from factory might not have one)."""
    tunere = tunere_pentru(nim, orbpos)
    if not tunere:
        return None
    ales = _int(ales, None)
    if ales is not None and ales in tunere:
        return ales
    if dupa_serviciu and len(tunere) > 1:
        slot, _pozitie = slot_serviciu()
        if slot in tunere:
            return slot
    return tunere[0]


def tuner_pentru(nim, orbpos, implicit=None, ales=None, dupa_serviciu=False):
    """(slot, motor, multistream) for a scan on orbpos: the tuner that has the satellite (slot_pentru, with `ales`
    and `dupa_serviciu`), with its motor and stream selection. When no tuner has it: tuner `implicit` (otherwise the
    first satellite one), motor = at least one tuner has a motor (the refusal text says "motor list", not "antenna is
    fixed")."""
    slot = slot_pentru(nim, orbpos, ales, dupa_serviciu)
    if slot is not None:
        return slot, are_motor(nim, slot), tuner_multistream(nim, slot)
    if implicit is None:
        implicit = slot_satelit(nim)
    if implicit is None:
        return None, False, False
    motor = any(are_motor(nim, s) for s in sloturi_satelit(nim) or [implicit])
    return implicit, motor, tuner_multistream(nim, implicit)


def are_motor(nim, slot):
    """The tuner has a motor (USALS positioner or DiSEqC 1.2): NimManager.getRotorSatListForNim is not empty."""
    try:
        return bool(nim.getRotorSatListForNim(slot))
    except Exception:
        return False


def lista_toata(nim, slot):
    """True when the tuner's satellite list is all satellites.xml (simple mode with motor, one LNB on "all satellites" in
    advanced mode, or a tuner set "same as" one of these): the list then does not say what the antenna sees."""
    try:
        return len(nim.getSatListForNim(slot) or []) >= len(nim.satList or []) > 0
    except Exception:
        return False


def roteste(nim, slot):
    """This tuner's antenna rotates (motor DiSEqC 1.2 or USALS, and tuners set "same as" one with a motor)."""
    return are_motor(nim, slot) or lista_toata(nim, slot)


# How long the scan ticks wait for the fresh list of positions with channels (lamedb read by the worker in HdsMotorStare). With
# an unchanged list, the response comes in a few milliseconds; only after a scan or an edit is the reading awaited, as before,
# but with a margin: after it, the ticks are made from the last good list (FSD0412A, MPC0412A).
ASTEAPTA_POZITII_S = 20.0


def pozitii_cu_canale(cale_lamedb=None):
    """Positions that already have transponders in the channel list (Components/HdsMotorStare.pozitiiCuCanale, lamedb read
    again only when it changes). Empty if the list cannot be read."""
    try:
        from Components import HdsMotorStare
        return HdsMotorStare.pozitiiCuCanale(cale_lamedb, asteapta=ASTEAPTA_POZITII_S)
    except Exception as e:
        print('[ScanerSatelit] pozitiile cu canale: %s' % e)
        return frozenset()


def sateliti_si_bife(nim, slot, cale_lamedb=None):
    """(satellites, ticks) at "Multi-satellite": [(position, name)] from the ticks list and the set of positions that the
    "all ticked" choice ticks (Gpiupiu, forum 801 #2502); empty ticks = the choice is not offered.
      - fixed antenna, or motor with satellites added one by one in advanced mode (positions saved in the motor DiSEqC 1.2, USALS
        on satellite): tuner list, all ticked; USALS satellites towards which the core does not receive a command are removed:
        those stopped by the unset location (HdsLocul.blocatDeLoc) and those below the horizon from the location (blocatDeOrizont);
      - motor everywhere satellites.xml, with antenna location set: the list has satellites above the horizon from the location
        (same calculation as the core, HdsLocul.vizibilDinLoc), but "all ticked" ticks only those that already have channels in
        the list (pozitii_cu_canale; from Bucharest it would be 115 satellites, i.e., hours of scanning). The others remain in the
        list, unticked, so the user can tick them. Without any channel on them: nothing ticked by default, the choice is not offered
        (DSP decision 14.11 20:49);
      - motor everywhere satellites.xml, without location: full list and without "all ticked" (a start would move the antenna also to
        positions it does not see, and the core does not rotate the antenna without a location)."""
    sateliti = sateliti_tuner(nim, slot)
    toata = lista_toata(nim, slot)
    if not toata and not are_motor(nim, slot):
        return sateliti, set(p for p, _n in sateliti)
    try:
        from Components import HdsLocul
        if not toata:
            alese = [(p, n) for p, n in sateliti if not HdsLocul.blocatDeLoc(p) and not HdsLocul.blocatDeOrizont(p)]
            return alese, set(p for p, _n in alese)
        loc = HdsLocul.locul()
        if loc is None:
            return sateliti, set()
        alese = [(p, n) for p, n in sateliti if HdsLocul.vizibilDinLoc(p, loc)]
    except Exception as e:
        print('[ScanerSatelit] satelitii de bifat: %s' % e)
        return sateliti, set()
    cu_canale = pozitii_cu_canale(cale_lamedb)
    return alese, set(p for p, _n in alese if p in cu_canale)


def sateliti_de_bifat(nim, slot, cale_lamedb=None):
    """(satellites, toti_permis): like sateliti_si_bife, with ticks stated only through "all ticked can be offered"."""
    sateliti, bife = sateliti_si_bife(nim, slot, cale_lamedb)
    return sateliti, bool(bife)


def refuz_loc(orbpos):
    """The text (translated) when the core does not rotate the antenna towards the orbpos satellite: USALS motor with antenna location
    unset (assistance 289712) or satellite below the horizon from the set location (assistance AS12, 14.11 01:25); otherwise None. Same
    gate as for zap (Components/HdsEcranNegru.py) and as in NimManager (these satellites do not reach the core)."""
    try:
        from Components import HdsLocul
        if HdsLocul.blocatDeLoc(orbpos):
            return _(HdsLocul.MESAJ_FARA_LOC)
        if HdsLocul.blocatDeOrizont(orbpos):
            return HdsLocul.textSubOrizont(orbpos)
    except Exception as e:
        print('[ScanerSatelit] locul antenei nu se poate citi: %s' % e)
    return None


def refuz_pozitii(pozitii):
    """(position, text) for the first satellite in positions (from west to east) towards which the antenna does not rotate, or
    (None, None)."""
    for p in sorted(set(pozitii), key=lambda p: p - 3600 if p > 1800 else p):
        text = refuz_loc(p)
        if text:
            return p, text
    return None, None


def _pozitie_tp(tp):
    return tp['orbital_position'] if isinstance(tp, dict) else tp.orbital_position


def treceri_pe_satelit(tps, feid, flags, hds_fel=None):
    """List for ServiceScan with one pass per satellite, from west to east: with motor, the antenna finishes a satellite
    (and the transponders announced in its signal) before rotating towards the next one, only once towards each. In a single
    pass, transponders found in the signal are added to the end of the list, so the antenna would have returned to each
    satellite after the last one. Components/ServiceScan.CScan takes the passes one by one; the previous
    deletion (scanRemoveServices) is done in the core only on the pass positions (lib/dvb/scan.cpp), so one pass does not
    delete what the previous one found. tps: dicts (prepare) or eDVBFrontendParametersSatellite."""
    grupe, ordine = {}, []
    for tp in tps:
        p = _pozitie_tp(tp)
        if p not in grupe:
            grupe[p] = []
            ordine.append(p)
        grupe[p].append(tp)
    ordine.sort(key=lambda p: p - 3600 if p > 1800 else p)
    lista = []
    for p in ordine:
        trecere = {"transponders": grupe[p], "feid": feid, "flags": flags}
        if hds_fel:
            trecere["hds_fel"] = hds_fel
        lista.append(trecere)
    return lista


def _text_motor(motor, orbpos):
    return (' ' + _('Antena se rotește singură spre %s.') % text_pozitie(orbpos)) if motor else ''


def _pozitie_nevazuta(orbpos, sateliti, motor, ce, fel_json=None, multistream=False):
    """Text for the user when the requested position is not on the tuner, or None when it can be scanned from there. With
    fixed antenna, it is stated what the antenna sees and what operators of the same type are there (multistream ones only if the
    tuner can select the stream)."""
    pozitii = [p for p, n in sateliti]
    if orbpos in pozitii:
        if motor:
            # with USALS motor, the antenna rotates according to the antenna location (Components/HdsLocul.py): location unset or satellite
            # below the horizon from the location = clear refusal, no command towards it
            text = refuz_loc(orbpos)
            if text:
                return text
        return None
    if not pozitii:
        return _('Tunerul de satelit nu are niciun satelit configurat. Configurează antena în „Setări tuner”, '
                 'apoi revino aici.')
    if motor:
        return _('%s se află pe %s, dar poziția aceasta nu e în lista motorului. Adaug-o în „Setări tuner”.') % (
            ce, text_pozitie(orbpos))
    text = _('Antena ta e fixă și vede numai: %s. %s se află pe %s, deci de aici nu se poate căuta.') % (
        ', '.join(text_pozitie(p) for p in pozitii), ce, text_pozitie(orbpos))
    if fel_json:
        # only those that can be scanned: those with multistream require a tuner that selects the stream (mesaj_multistream)
        acolo = [o['nume'] for o in operatori(fel_json) if o['pozitie'] in pozitii
                 and (multistream or not o['cere_multistream'])]
        if acolo:
            text += ' ' + _('Pe pozițiile antenei tale sunt: %s.') % ', '.join(acolo)
        else:
            text += ' ' + _('Pe pozițiile antenei tale nu e niciun operator de acest fel care să se '
                            'poată căuta acum.')
    return text


# types that can carry the "(in progress)" sign in data/menu.xml: entry web page (key from stariWeb)
PAGINI_IN_LUCRU = {'dvbt2': '/scan/satelit/dvbt2', 'dab': '/scan/satelit/dab'}


def text_in_lucru(fel, cale_meniu=None):
    """Types that have the "(in progress)" sign (state="in-progress") in data/menu.xml say why on screen and in web. The text is taken
    from the entry state, so it disappears by itself when the sign is removed from menu.xml. Without state: ''."""
    pagina = PAGINI_IN_LUCRU.get(fel)
    if pagina is None:
        return ''
    try:
        from Components import HdsStareMeniu
        if cale_meniu is None:
            from Tools.Directories import resolveFilename, SCOPE_SKIN
            cale_meniu = resolveFilename(SCOPE_SKIN, 'menu.xml')
        if HdsStareMeniu.stariWeb(cale_meniu).get(pagina) != 'in-lucru':
            return ''
    except Exception as e:
        print('[ScanerSatelit] starea din menu.xml nu se poate citi: %s' % e)
    if fel == 'dab':
        # stations are found and saved; their playback (servicemp3) does not have a decoder for DAB+ audio on the receiver
        return _('În lucru: scanarea salvează posturile DAB+ în lista de canale, dar ascultarea lor nu merge încă '
                 'pe acest receptor.')
    return _('În lucru: scanarea și ascultarea DVB-T2 prin satelit nu au fost încă probate pe receptor.')


def mesaj_multistream(nume):
    """Operators with multiple streams per transponder (is_id / PLS), when the satellite tuner cannot select the stream
    (tuner_multistream). It is stated clearly, per operator, a scan that would find nothing is not started."""
    return _('%s: emisie în multistream (mai multe fluxuri pe același transponder), iar tunerul de satelit al acestui '
             'receptor nu poate alege fluxul. De aici nu se poate căuta; operatorii fără multistream din listă merg.') \
        % nume


def pregateste(fel, valori, nim=None):
    """What is requested from the core for a type of scan, without any screen (both the screen and the web use it).

    values: "position" (0..3599), "transponder" (cheie_tp), "network" (manual/transponder, default no),
    "retea_satelit" (satellite/mai_multi, default yes), "positions" (list, at mai_multi),
    "operator" (id from operatori-satelit.json) and, for manual, screen fields (frequency in MHz, sr in kSymb/s,
    pol, fec, mod, system, rolloff, pilot, inversion).
    Returns:
      DVB scan: {"type", "slot", "motor", "transponders": [dict tp], "flags", "text"}, started with
                    ServiceScan, [{"transponders": [in_parametri(...)], "feid": slot, "flags": flags}];
      dvbt2 / dab: {"type", "slot", "motor", "hdscomun": tp in HdsComun format, "profile": "t2" / "dab", "text"};
      manual without FEC or modulation at DVB-S2: {"type", "slot", "motor", "de_ales", "transponder", "note",
      "text"}; refusal: {"error": text for user}."""
    valori = valori or {}
    if fel not in CHEI_FELURI:
        return {'eroare': _('Fel de scanare necunoscut: %s.') % fel}
    nim = _nimmanager(nim)
    if nim is None:
        return {'eroare': _('Lista tunerelor nu se poate citi.')}
    slot = slot_satelit(nim)
    if slot is None:
        return {'eroare': avertizare_model_satelit() or _('Niciun tuner de satelit disponibil.')}
    # "Multi-satellite" remains on a single tuner (one scan, one feid): the one chosen in the "Tuner" row (on TV the
    # ScanSetup screen, in web the "Tuner" row of the page; 0.7.7, SCN), otherwise the first one. Types on one
    # satellite pass below to the tuner that has it (tuner_pentru).
    ales = valori.get('tuner')
    if fel == 'mai_multi':
        slot = slot_mai_multi(nim, ales)
    sateliti = sateliti_tuner(nim, slot)
    motor = are_motor(nim, slot)
    ms = tuner_multistream(nim, slot)
    baza = {'fel': fel, 'slot': slot, 'motor': motor}
    try:
        from enigma import eComponentScan
        retea = eComponentScan.scanNetworkSearch
    except Exception:
        retea = 1                                  # lib/dvb/scan.h: scanNetworkSearch = 1
    cu_retea_satelit = _da(valori.get('retea_satelit', '1'))

    if fel == 'mai_multi':
        # T4: same position coming multiple times (a web request made manually) is scanned only once
        pozitii = []
        for p in valori.get('pozitii') or []:
            p = _int(p, None)
            if p not in pozitii:
                pozitii.append(p)
        if not pozitii:
            return {'eroare': _('Bifează cel puțin un satelit.')}
        tps, sarite = [], 0
        for p in pozitii:
            eroare = _pozitie_nevazuta(p, sateliti, motor, _('Satelitul ales'))
            if eroare:
                return {'eroare': eroare}
            bune, rele = transpondere_satelit(p, lista_scanare_satelit(nim, slot, p), ms, slot)
            tps += bune
            sarite += len(rele)
        if not tps:
            return {'eroare': _('Sateliții aleși nu au în lista receptorului niciun transponder pe care tunerul '
                                'să-l primească.')}
        if len(pozitii) > 1 and (motor or lista_toata(nim, slot)):
            text = _('Căutare pe %d sateliți, pe rând: antena se rotește spre fiecare și îl termină înainte de '
                     'următorul. %d transpondere din lista receptorului, plus cele anunțate în semnal.') % (
                len(pozitii), len(tps))
        else:
            text = _('Căutare pe %d sateliți: %d transpondere din lista receptorului, plus cele anunțate în '
                     'semnal.') % (len(pozitii), len(tps))
        if sarite:
            text += ' ' + _('Sărite %d, cu parametri pe care tunerul nu îi primește.') % sarite
        if not cu_retea_satelit:
            text = _('Căutare pe %d sateliți: numai cele %d transpondere din lista receptorului.') % (len(pozitii), len(tps))
            if len(pozitii) > 1 and (motor or lista_toata(nim, slot)):
                text += ' ' + _('Antena termină fiecare satelit înainte de a se roti spre următorul.')
            if sarite:
                text += ' ' + _('Sărite %d, cu parametri pe care tunerul nu îi primește.') % sarite
        return dict(baza, transpondere=tps, flags=(retea if cu_retea_satelit else 0) | steag_golire(valori), text=text + text_golire(valori))

    if fel in ('transponder', 'satelit', 'manual'):
        orbpos = _int(valori.get('pozitie'), None)
        if orbpos is None:
            return {'eroare': _('Alege un satelit din listă.')}
        sateliti = sateliti_receptor(nim)
        # satellite on two tuners: the one chosen in the "Tuner" row, otherwise the one of the started channel, otherwise the first one
        slot, motor, ms = tuner_pentru(nim, orbpos, slot, ales, dupa_serviciu=True)
        baza = {'fel': fel, 'slot': slot, 'motor': motor}
        eroare = _pozitie_nevazuta(orbpos, sateliti, motor, _('Satelitul ales'))
        if eroare:
            return {'eroare': eroare}
        nume = dict(sateliti).get(orbpos) or text_pozitie(orbpos)
        if fel == 'satelit':
            transpondere_xml = lista_scanare_satelit(nim, slot, orbpos)
            bune, sarite = transpondere_satelit(orbpos, transpondere_xml, ms, slot)
            if not bune:
                if sarite:
                    return {'eroare': _('Satelitul %s are %d transpondere în lista receptorului, dar niciunul cu '
                                        'parametri pe care tunerul îi primește (%s). Nu am ce căuta.')
                            % (nume, len(sarite), sarite[0][1])}
                return {'eroare': _('Satelitul %s nu are niciun transponder în lista receptorului, deci nu am ce '
                                    'căuta. Alege alt satelit sau caută cu date introduse manual.') % nume}
            text = _('Căutare pe tot satelitul %s: %d transpondere din lista receptorului, plus cele anunțate în '
                     'semnal.') % (nume, len(bune))
            if not cu_retea_satelit:
                text = _('Căutare pe satelitul %s: numai cele %d transpondere din lista receptorului.') % (nume, len(bune))
            if sarite:
                text += ' ' + _('Sărite %d, cu parametri pe care tunerul nu îi primește.') % len(sarite)
            flags = (retea if cu_retea_satelit else 0) | steag_libere(valori) | steag_golire(valori)
            return dict(baza, transpondere=bune, flags=flags, text=text + text_libere(flags) + text_golire(valori) + _text_motor(motor, orbpos))
        transpondere_xml = nim.getTransponders(orbpos)
        if fel == 'transponder':
            bune, sarite = transpondere_satelit(orbpos, transpondere_xml, ms, slot)
            if not bune:
                return {'eroare': _('Satelitul %s nu are în lista receptorului niciun transponder pe care tunerul '
                                    'să-l primească. Caută cu date introduse manual.') % nume}
            tp = None
            for t in bune:
                if cheie_tp(t) == valori.get('transponder'):
                    tp = t
                    break
            if tp is None:
                return {'eroare': _('Alege un transponder din lista satelitului %s.') % nume}
            cu_retea = _da(valori.get('retea'))
            text = _('Căutare pe transponderul %s, satelitul %s.') % (_descriere_tp(tp), nume) + ' '
            text += _('Se adaugă și transponderele anunțate în semnal.') if cu_retea \
                else _('Numai acest transponder.')
            flags = (retea if cu_retea else 0) | steag_libere(valori) | steag_golire(valori, False)
            return dict(baza, transpondere=[tp], flags=flags, text=text + text_libere(flags) + text_golire(valori, False) + _text_motor(motor, orbpos))
        tp, note, eroare, de_ales = transponder_manual(valori, transpondere_xml, slot)
        if eroare:
            return {'eroare': eroare}
        if cere_tuner_multistream(tp) and not ms:
            return {'eroare': _('Transponderul are multistream (%s), iar tunerul de satelit al acestui receptor nu '
                                'poate alege fluxul.') % text_multistream(tp)}
        if de_ales:
            text = '%d %s %d DVB-S2 · %s / %s' % (tp['frequency'] // 1000, 'HVLR'[tp['polarisation']],
                                                   tp['symbol_rate'] // 1000, _('Modulație'), _('FEC'))
            return dict(baza, de_ales=de_ales, transponder=tp, note=note, text=text)
        cu_retea = _da(valori.get('retea'))
        flags = (retea if cu_retea else 0) | steag_libere(valori) | steag_golire(valori, False)
        text = text_manual(tp, nume, note, cu_retea) + text_libere(flags) + text_golire(valori, False)
        return dict(baza, transpondere=[tp], flags=flags, note=note, text=text + _text_motor(motor, orbpos))

    # operator, dvbt2, dab: an operator from data/operatori-satelit.json
    fel_json = FEL_JSON[fel]
    op = operator_dupa_id(valori.get('operator'))
    if op is None or op.get('fel') != fel_json:
        return {'eroare': _('Alege un operator din listă.')}
    # operator satellite is scanned on the tuner that has it (tfrc, LinuxSat 164155: ERT DAB+ on 39,0E, second tuner)
    sateliti = sateliti_receptor(nim)
    if fel == 'operator':
        # DVB scan starts with ServiceScan on the tuner here: "Tuner" row when the satellite is on two tuners
        slot, motor, ms = tuner_pentru(nim, op['pozitie'], slot, ales, dupa_serviciu=True)
    else:
        # DVB-T2 / DAB+: the tuning chooses its own tuner (Hds/DabT2/tuner.alege_slot, the first one that has the satellite)
        slot, motor, ms = tuner_pentru(nim, op['pozitie'], slot)
    baza = {'fel': fel, 'slot': slot, 'motor': motor}
    # first what the antenna sees: with fixed antenna on 19,2E, the message about multistream (Cyprus) would not say why it cannot
    # be scanned
    eroare = _pozitie_nevazuta(op['pozitie'], sateliti, motor, op['nume'], fel_json, ms)
    if eroare:
        return {'eroare': eroare}
    if op['cere_multistream'] and not ms:
        return {'eroare': mesaj_multistream(op['nume'])}
    tp = transponder_nucleu(op)
    motiv = motiv_refuz(tp, slot)
    if motiv:
        return {'eroare': _('Transponderul operatorului %s nu poate fi acordat: %s.') % (op['nume'], motiv)}
    baza['operator'] = op['id']
    fs = op.get('fastscan') if fel == 'operator' else None
    if fs:
        # OPS9 (0.8.0): M7 operators (Skylink, HD Austria...) send their list in FastScan tables: only their
        # channels, in their order, in an operator bouquet (eFastScan, lib/dvb/hdsfastscan.h). Network scan by
        # NIT also brought others' channels from the same transponders (zvonar11, forum 787).
        text = _('Căutare după operator: %s, pe %s. Se citește lista operatorului de pe transponderul %s: numai '
                 'canalele lui, în ordinea lui, în buchetul „%s”.') % (op['nume'], text_pozitie(op['pozitie']),
                                                                     _descriere_tp(tp), buchet_fastscan(op))
        optiuni = {'pid': int(fs['pid']), 'nume': buchet_fastscan(op)}
        if valori.get('golire') in ('yes', 'yes_hold_feeds'):
            optiuni['golire'] = valori['golire']
        return dict(baza, transpondere=[tp], flags=retea, fastscan=optiuni,
                    text=text + text_golire(valori) + _text_motor(motor, op['pozitie']))
    if fel == 'operator':
        criteriu = criteriu_operator(op)
        if criteriu['mod'] == 'necunoscut':
            # CAN2212A (24.12.2026): 17 of the 25 TV operators (Digi, Focus Sat, Orange, Polsat Box, Canal+ Polska, Sky, HD+, Tivusat...) have
            # nothing in the catalog that tells their channels apart. With the filter the scan refused such a request before the first tune
            # (scan.cpp, hdsPreiaOperator): "search failed", 0 channels, also from the setup wizard. As in 0.8.0: everything that the network
            # of the operator announces, from its transponder on.
            text = _('Căutare după operator: %s, pe %s. Se pornește de la transponderul %s, restul vin din ce anunță '
                     'operatorul în semnal.') % (op['nume'], text_pozitie(op['pozitie']), _descriere_tp(tp))
            return dict(baza, transpondere=[tp], flags=retea, text=text + _text_motor(motor, op['pozitie']))
        text = _('Căutare după operator: %s, pe %s. Se păstrează numai canalele cu apartenență confirmată din '
                 'tabele. Canalele existente din afara selecției rămân neschimbate.') % (op['nume'], text_pozitie(op['pozitie']))
        if not criteriu['complet']:
            text += ' ' + _('Datele operatorului sunt incomplete; rezultatul va fi marcat ca incomplet.')
        return dict(baza, transpondere=[tp], flags=retea | STEAG_OPERATOR, hds_operator=criteriu,
                    text=text + _text_motor(motor, op['pozitie']))
    hds = transponder_hdscomun(op)
    if fel == 'dvbt2':
        text = _('DVB-T2 prin satelit: %s, pe %s. Se acordează transponderul %s și se caută fluxurile DVB-T2.')
    else:
        text = _('DAB+ prin satelit: %s, pe %s. Se acordează transponderul %s și se caută radiourile DAB+.')
    # name without the prefix ("DAB+ via satellite - "): the text already starts with the type
    text = text % (nume_fara_fel(op), text_pozitie(op['pozitie']), _descriere_hdscomun(hds))
    # where the antenna rotates (from which position, how long it takes, if it stays) says the plan (plan_fluxuri), on the scan
    # screen and on the page: here without "Antenna rotates by itself", which would be wrong when the antenna is already there
    return dict(baza, hdscomun=hds, profil=PROFIL_FEL[fel], text=text)


# ---------------------------------------------------------------- DVB-T2 and DAB+ via satellite
def _nume_flux(feed, fid=''):
    """Name of the found multiplex, in the receiver's language (Hds/DabT2/nume.py: translated country), as in the bouquet."""
    try:
        from Hds.DabT2.nume import nume_feed
        return str(nume_feed(feed) or fid)
    except Exception:
        return str(feed.get('nume') or fid)


def profil_hdscomun(tip):
    """(Profile, motor folder/ and data/) for DAB+ ('dab') or DVB-T2, from Hds/DabT2 (image code)."""
    from Hds.DabT2 import imagine, profil
    if tip == 'dab':
        return profil.DAB, imagine.cale_pentru('dab')
    return profil.T2, imagine.cale_pentru('t2')


# How long it takes, stated on screen before starting (steps measured on the receiver: tuning after antenna positioning,
# detector, relay)
TIMP_ACORD_S = 5            # signal lock after the antenna has stopped
TIMP_DETECTOR_T2_S = 10     # for DVB-T2 the detector reads only PAT and PMT (T2-MI packets come through the 8001 port)
TIMP_INVATARE_S = 45        # program list via relay: its startup + Hds/DabT2/startup.TERMEN_RELEU_S
INVATARI_MAX = 4            # how many feeds of sister multiplexes are learned via relay during a scan, one by one
                            # (the tuner is one); all of the searched transponder are learned (T2P9, scanare.py)
ROTIRE_NECUNOSCUTA_S = 25   # tuner.secunde_asezare(40 degrees): when it is unknown where the antenna starts from


def ngettext(unu, multe, n):
    """Translated plural (Components/HdsListeCabluTerestru.ngettext, with the chosen language forms); without it (on PC),
    following the Romanian rule, because the msgids are in Romanian."""
    try:
        from Components.HdsListeCabluTerestru import ngettext as plural
        return plural(unu, multe, n)
    except Exception:
        return unu if n == 1 else multe


def text_durata(secunde):
    """"30 seconds", "one minute", "2 minutes"; seconds rounded to 5."""
    if secunde < 55:
        n = max(5, int(round(secunde / 5.0)) * 5)
        return ngettext('%d secundă', '%d secunde', n) % n
    if secunde < 90:
        return _('un minut')
    m = int(round(secunde / 60.0))
    return ngettext('%d minut', '%d minute', m) % m


def text_scurs(secunde):
    """Time elapsed since startup, exact: "12 seconds", "1 min 05 s"."""
    secunde = max(0, int(secunde))
    if secunde < 60:
        return ngettext('%d secundă', '%d secunde', secunde) % secunde
    return _('%d min %02d s') % (secunde // 60, secunde % 60)


def pozitie_motor_nucleu(nim=None):
    """Motor position after core (eDVBSatelliteEquipmentControl.hdsKnownRotorPosition, the same one after which the SEC decides
    whether to send the command) on the first tuner with a motor that knows it, otherwise None (startup, forgotten position,
    different image). 0.7.7 (M30): config.misc.lastrotorposition is written only by the DAB+/DVB-T2 relay (Hds/DabT2/tuner.py),
    so it lags behind when the antenna turns during a normal zap: on the test Octagon SF8008 it was 3300 (30,0V) with the
    antenna on 19,2E, and the blind scan without a channel started on 30,0V (WLD)."""
    try:
        nim = nim or _nimmanager()
        if nim is None:
            return None
        from enigma import eDVBSatelliteEquipmentControl
        sec = eDVBSatelliteEquipmentControl.getInstance()
        for slot in sloturi_satelit(nim):
            if are_motor(nim, slot):
                p = _int(sec.hdsKnownRotorPosition(slot), None)
                if p is not None and 0 <= p < 3600:
                    return p
    except Exception:
        pass
    return None


def pozitie_curenta(sesiune):
    """Where the antenna starts from: position of the running service's transponder, otherwise motor position after core
    (pozitie_motor_nucleu), otherwise last saved position (config.misc.lastrotorposition), otherwise None (unknown)."""
    try:
        from Hds.DabT2 import scanare as hds_scanare
        tp = hds_scanare.transponder_curent(sesiune)
        if tp:
            p = _int(tp.get('pozitie'), None)
            if p is not None:
                return p
    except Exception as e:
        print('[ScanerSatelit] pozitia serviciului curent: %s' % e)
    p = pozitie_motor_nucleu()
    if p is not None:
        return p
    try:
        from Components.config import config
        p = _int(config.misc.lastrotorposition.value, None)
        if p is not None and 0 <= p < 3600:
            return p
    except Exception:
        pass
    return None


def nume_pozitie(orbpos):
    """"23,5°E Astra 3C" from satellite tuner satellites (sateliti_receptor); without name, only position."""
    nim = _nimmanager()
    if nim is not None:
        try:
            nume = dict(sateliti_receptor(nim)).get(orbpos)
            if nume:
                return nume
        except Exception as e:
            print('[ScanerSatelit] numele satelitului %s: %s' % (orbpos, e))
    return text_pozitie(orbpos)


def plan_fluxuri(rez, sesiune=None, de_la=None):
    """What happens during a DVB-T2 / DAB+ via satellite scan, stated before starting (screen and web page).
    rez = prepare('dvbt2' / 'dab', ...); de_la = position from which the antenna starts (default pozitie_curenta).
    -> {'at', 'de_la', 'motor', 'rotire_s' (0 = no rotation), 'rotire_stiuta', 'scanare_s', 'are_canal',
        'rows': [(label, value)], 'text'}"""
    tp = rez.get('hdscomun') or {}
    la = _int(tp.get('pozitie'), None)
    motor = bool(rez.get('motor'))
    dab = rez.get('profil') == 'dab'
    if de_la is None and sesiune is not None:
        de_la = pozitie_curenta(sesiune)
    are_canal = False
    if sesiune is not None:
        try:
            are_canal = sesiune.nav.getCurrentlyPlayingServiceReference() is not None
        except Exception:
            are_canal = False
    rotire, stiuta = 0, True
    if motor:
        if de_la is None:
            rotire, stiuta = ROTIRE_NECUNOSCUTA_S, False
        elif de_la != la:
            from Hds.DabT2 import tuner as hds_tuner
            rotire = hds_tuner.secunde_asezare(hds_tuner.arc_grade(de_la, la))
    try:
        from Hds.DabT2 import scanare as hds_scanare
        detector = int(getattr(hds_scanare, 'TIMP_DETECTOR_S', 25))
    except Exception:
        detector = 25
    scanare_s = TIMP_ACORD_S + (detector if dab else TIMP_DETECTOR_T2_S + TIMP_INVATARE_S)
    poz_la = text_pozitie(la)
    if not motor:
        antena = _('fixă, fără rotire')
        text = _('Antena ta e fixă: tunerul trece pe %s, fără rotire.') % poz_la
    elif not stiuta:
        antena = _('se rotește spre %s, până la %s') % (poz_la, text_durata(rotire))
        text = _('Antena se rotește spre %s (până la %s).') % (poz_la, text_durata(rotire))
    elif rotire:
        antena = _('se rotește de pe %s, cam %s') % (text_pozitie(de_la), text_durata(rotire))
        text = _('Antena se rotește de pe %s pe %s (cam %s).') % (text_pozitie(de_la), poz_la, text_durata(rotire))
    else:
        antena = _('rămâne pe %s') % poz_la
        text = _('Antena e deja pe %s.') % poz_la
    text += ' ' + (_('Apoi caut radiourile DAB+ și le salvez (cam %s).') if dab else
                   _('Apoi caut programele DVB-T2 și le salvez (cam %s).')) % text_durata(scanare_s)
    if are_canal and motor and rotire and stiuta:
        text += ' ' + _('La sfârșit alegi: pornești ce am găsit (antena rămâne pe %s) sau te întorci la canalul '
                        'tău (antena revine pe %s).') % (poz_la, text_pozitie(de_la))
    elif are_canal:
        text += ' ' + _('La sfârșit alegi: pornești ce am găsit sau te întorci la canalul tău.')
    else:
        text += ' ' + _('La sfârșit alegi ce pornești din ce am găsit.')
    # where they remain, stated beforehand: channel list, type bouquet
    text += ' ' + (_('Ce găsesc rămâne în lista de canale, la Radio.') if dab else
                   _('Ce găsesc rămâne în lista de canale, la TV.'))
    randuri = []
    op = operator_dupa_id(rez.get('operator')) if rez.get('operator') else None
    if op is not None:
        randuri.append((_('Operator'), nume_fara_fel(op)))
    randuri += [(_('Satelitul'), nume_pozitie(la)),
                (_('Transponderul'), _descriere_hdscomun(tp)),
                (_('Antena'), antena),
                (_('Durează'), _('cam %s') % text_durata(scanare_s + rotire))]
    return {'la': la, 'de_la': de_la, 'motor': motor, 'rotire_s': rotire, 'rotire_stiuta': stiuta,
            'scanare_s': scanare_s, 'are_canal': are_canal, 'randuri': randuri, 'text': text}


def buchet_in_sateliti(buchet):
    """The DAB+ / DVB-T2 bouquet from satellite has a folder in the "Satellites" list (it exists and is listed in bouquets.*)."""
    try:
        from Components import HdsIndexCanale as X
        lista = 'radio' if buchet.endswith('.radio') else 'tv'
        return any(f == buchet for _fel, f in X.buchete_fluxuri(lista))
    except Exception as e:
        print('[ScanerSatelit] buchetele din Sateliti: %s' % e)
        return False


def porneste_postul(sesiune, ref_text, buchet, radio):
    """Starts a station found during scanning via the channel list, in its bouquet ("DAB+ from satellite" for Radio,
    "DVB-T2 from satellite" for TV), so that the list and CH+/CH- continue from there. With the radio in its separate
    list (usage.e1like_radio_mode off) the station starts directly, and the radio list remembers the bouquet and station
    (config.radio.lastroot / lastservice), so the RADIO button opens it there. Any obstacle in the list (editing,
    bouquet not yet reloaded) leaves the direct start. -> (True, None) or (False, reason)."""
    from enigma import eServiceReference
    ref = eServiceReference(ref_text)
    if not ref.valid():
        return False, _('Postul nu are o referință bună.')
    tip_index = 2 if radio else 1
    bref_text = '1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (tip_index, buchet)
    sl, separat, multibuchet, config = None, bool(radio), False, None
    try:
        from Components.config import config
        separat = bool(radio) and not config.usage.e1like_radio_mode.value
        multibuchet = bool(config.usage.multibouquet.value)
        from Screens.InfoBar import InfoBar
        ib = InfoBar.instance
        sl = getattr(ib, 'servicelist', None) if ib is not None else None
    except Exception as e:
        print('[ScanerSatelit] lista de canale: %s' % e)
    if radio and config is not None:
        # location in the radio list: the station and its bouquet. Keeps it for the TV list with the radio in it too: setModeRadio()
        # starts the last radio station by itself, so it must be this one, not one from another satellite
        try:
            config.radio.lastservice.value = ref_text
            config.radio.lastservice.save()
            radacina = None
            if multibuchet:
                radacina = '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.radio" ORDER BY bouquet'
            elif buchet_in_sateliti(buchet):
                # "more bouquets" off: the bouquet stays as a folder in "Satellites" (ChannelSelection.hdsAdaugaBucheteFluxuri)
                from Screens.ChannelSelection import service_types_radio
                radacina = '%s FROM SATELLITES ORDER BY satellitePosition' % service_types_radio
            if radacina is not None:
                config.radio.lastroot.value = '%s;%s;' % (radacina, bref_text)
                config.radio.lastroot.save()
        except Exception as e:
            print('[ScanerSatelit] locul din lista radio: %s' % e)
    if separat or sl is None:
        sesiune.nav.playService(ref)
        return True, None
    try:
        from Screens import ChannelSelection as CS
        if not sl.movemode and sl.bouquet_mark_edit == CS.OFF:
            if radio:
                if sl.mode != CS.MODE_RADIO:
                    sl.setModeRadio()
            elif sl.mode != CS.MODE_TV:
                sl.setModeTv()
            if multibuchet:
                sl.clearPath()
                sl.enterPath(sl.bouquet_root)
                sl.enterPath(eServiceReference(bref_text))
            elif buchet_in_sateliti(buchet):
                sl.hdsDeschideSateliti()
                intrare = sl.hdsIntrareSatelit(ref)
                if intrare is not None:
                    sl.enterPath(intrare)
            sl.setCurrentSelection(ref)
            ales = sl.getCurrentSelection()
            if ales is not None and ales.valid() and ales == ref:
                sl.zap()
                return True, None
    except Exception as e:
        print('[ScanerSatelit] pornirea prin lista de canale: %s' % e)
    sesiune.nav.playService(ref)
    return True, None


# system error codes (errno) explained in plain language; the rest, 'unexpected error'
_ERRNO_PLIN = (28, 122)            # ENOSPC, EDQUOT
_ERRNO_NESCRIS = (1, 13, 30)       # EPERM, EACCES, EROFS


def motiv_eroare(eroare):
    """Reason for an error, for a human, in a short sentence without technical text: after the system error code, when known
    (from exception or from the 'OSError: [Errno 28] ...' text provided by the background thread, Hds/DabT2/fundal.py).
    The full error text is written by the caller in the log."""
    cod = getattr(eroare, 'errno', None)
    if not isinstance(cod, int):
        gasit = re.search('Errno ([0-9]+)', '%s' % (eroare,))
        cod = int(gasit.group(1)) if gasit else None
    if cod in _ERRNO_PLIN:
        return _('Memoria receptorului e plină.')
    if cod in _ERRNO_NESCRIS:
        return _('Memoria receptorului nu se poate scrie acum.')
    return _('Eroare neașteptată în receptor; detaliile sunt în jurnal.')


def _tuner_ocupat(mesaj):
    """Tuning failed because the satellite tuner is used by something else (reason given by Hds/DabT2/tuner.py)."""
    try:
        from Hds.DabT2.limba import _ as tradu
        return mesaj in ('tunerul de satelit e ocupat', tradu('tunerul de satelit e ocupat'))
    except Exception:
        return mesaj == 'tunerul de satelit e ocupat'


# The functions below work on active DVB-T2 / DAB+ via satellite scans (CautareFluxuri.all): who requests the
# tuner or stops them without having their window (Components/ServiceScan.py before start, closing the scanner).
# The scan window (Screens/HdsScanareFluxuri.py) gives the tuner at any exit; they are the safety net for
# any other path.
def elibereaza_cautarile():
    """A channel search (Components/ServiceScan.py, just before eComponentScan.start) requests the satellite tuner: DVB-T2
    / DAB+ via satellite scans that still hold it (carrier tuned until selection) give it up now, synchronously, like a
    zap coming from elsewhere (CautareFluxuri._at_zap); their window and result remain. -> how many gave it up."""
    n = 0
    for c in list(CautareFluxuri.toate):
        if c.tuner is None:
            continue
        try:
            c._elibereaza_tunerul()
            n += 1
        except Exception as e:
            print('[ScanerSatelit] tunerul scanarii %s: %s' % (c.profil_tip, e))
    return n


def opreste_cautarile_nealese():
    """At scanner closure and type change: DVB-T2 / DAB+ scans started and still without selection (neither
    "Listen", nor "Back") stop (detector, learning, tuner; the previous channel starts again, like at
    CautareFluxuri.stop). A station chosen with "Listen" remains on: the scanner closes precisely so that it remains."""
    for c in list(CautareFluxuri.toate):
        if c.ales is None and c.faza != 'nepornit':
            try:
                c.opreste()
            except Exception as e:
                print('[ScanerSatelit] oprirea scanarii %s: %s' % (c.profil_tip, e))


def cautarea_cu_tuner():
    """Type ('t2' / 'dab') of a DVB-T2 / DAB+ via satellite scan that still holds the tuner, or None."""
    for c in list(CautareFluxuri.toate):
        t = c.tuner
        tinut = getattr(t, 'tinut', None)
        if t is not None and (tinut is None or tinut()):
            return c.profil_tip
    return None


def _fara_semnal(mesaj):
    """Tuning failed because no signal arrived (reason given by Hds/DabT2/tuner.py: 'no signal on ...')."""
    inceput = 'nu vine semnal'
    try:
        from Hds.DabT2.limba import _ as tradu
        tradus = tradu('nu vine semnal pe %s').split('%s')[0].strip()
    except Exception:
        tradus = inceput
    text = '%s' % (mesaj or '',)
    return text.startswith(inceput) or (bool(tradus) and text.startswith(tradus))


class CautareFluxuri(object):
    """Types 6 and 7. DVB-T2 and DAB+ via satellite are not found with a DVB scan (ServiceScan): streams sit in T2-MI
    or ETI/EDI packets on a carrier transponder. Steps (`faza`): tune tuner
      tunes the carrier (raw channel; with motor the antenna rotates, Hds/DabT2/tuner.py); detector detector
      reads the demux (Hds/DabT2/scanare.py, detector.py): EDI ensembles with stations from FIC; for DVB-T2 and
                 DAB ETI only PAT and PMT (their packets come to the receiver only through 8001); save in background,
      under write lock: scanate.json, stations in servicii.json, bouquet (scanare.salveaza_rezultatul);
                 learn feeds without station list
      (T2-MI, ETI, incomplete EDI) pass one by one through relay (Controller.learn), which writes the
                 services, bouquet and carrier from lamedb by itself; ready / nothing / failed result;
      then `ales` (listen or back) or stopped (cancel). The service that was running stops at
    startup (the satellite tuner is only one; with a channel running on it the allocation would fail after 3 s with
    "satellite tuner is busy") and does NOT restart by itself at the end: listen(i) starts the chosen station
    (antenna remains on the scanned satellite), back() starts the previous service (antenna returns). stop() (exit
    before selection) restarts it. TUNER AT THE END: with
    found stations ("ready") the search keeps the tuner tuned on the carrier until selection. Free, the tuner would be
    taken by any request (a local server session 8001, for example), which would rotate the antenna back as the human
    still choosing. The tuner is given: synchronously at listen(i), just before station startup (same transponder,
    no rotation), at back() / stop(), at any zap coming from elsewhere (from web, from list) and at a real recording,
    through extensions in Navigation placed only as long as it holds it (and on a group of alternatives without a
    free alternative, Navigation.grupFaraTuner), and at a channel search before
    start (Components/ServiceScan.py -> elibereaza_cautarile). Relay learning (T2-MI, ETI) needs the tuner:
    before it, it is given, after it, it is taken
    again. la_stare(text) and la_gata(ok, text, numar_posturi) remain for old callers; screens register in
    `ascultatori` (functions without arguments, called at every change) and read summary()."""

    IN_CURS = ('acord', 'detector', 'salvare', 'invatare')
    # all active scans (elibereaza_cautarile, opreste_cautarile_nealese, cautarea_cu_tuner); the list is weak, it does
    # not keep them alive
    toate = weakref.WeakSet()

    def __init__(self, sesiune, profil_tip, tp, la_stare=None, la_gata=None, ref_inainte=None,
                 pozitie_inainte=None):
        self.sesiune = sesiune
        self.profil_tip = profil_tip
        self.tp = tp
        self._la_stare = la_stare
        self._la_gata = la_gata
        self.ascultatori = []
        self.tuner = None
        self.scanare = None
        self.faza = 'nepornit'
        self.text = ''
        self.gasite = []           # [{'id', 'name', 'stations': [{'sid', 'name', 'type', 'ref'}], 'status', 'number'}]
        self.raspuns = None        # detector response, for raw text
        self.note = []             # what went wrong during learning, for raw text
        self.detaliu = ''          # on failure: short technical detail (detector code, term), below the simple sentence
        self.ref_inainte = ref_inainte
        self._serviciu_oprit = ref_inainte is not None
        self.pozitie = _int(tp.get('pozitie'), None)
        self.pozitie_inainte = pozitie_inainte
        self.satelit = text_pozitie(self.pozitie)
        self.ales = None
        self.inceput = None
        self.sfarsit = None
        self._de_invatat = []
        self._invat = None
        self._disc = None
        self._extensii = False
        CautareFluxuri.toate.add(self)

    def _felul(self):
        return _('DAB+') if self.profil_tip == 'dab' else _('DVB-T2')

    # ---- state, for screen and web
    def _anunta(self):
        for f in list(self.ascultatori):
            try:
                f()
            except Exception as e:
                print('[ScanerSatelit] ascultatorul cautarii: %s' % e)

    def _faza(self, faza, text):
        self.faza = faza
        self._stare(text)

    def _stare(self, text):
        self.text = text
        if self._la_stare is not None:
            self._la_stare(text)
        self._anunta()

    def in_curs(self):
        return self.faza in self.IN_CURS

    def posturi(self):
        """Found stations, one by one, with their group (DAB ensemble or T2 multiplex)."""
        rez = []
        for g in self.gasite:
            for p in g.get('posturi') or []:
                x = dict(p)
                x['grup'] = g['nume']
                rez.append(x)
        return rez

    def rezumat(self):
        """Everything the screen and web page show: phase, text, satellite, found groups and stations."""
        grupe = [{'nume': g['nume'], 'numar': len(g.get('posturi') or []) or g.get('numar') or 0,
                  'stare': g.get('stare')} for g in self.gasite]
        return {'faza': self.faza, 'text': self.text, 'fel': self.profil_tip, 'felul': self._felul(),
                'satelit': self.satelit, 'pozitie': text_pozitie(self.pozitie),
                'transponder': _descriere_hdscomun(self.tp),
                'pozitie_inainte': text_pozitie(self.pozitie_inainte) if self.pozitie_inainte is not None else '',
                'are_canal': self.ref_inainte is not None, 'ales': self.ales, 'grupe': grupe,
                'detaliu': self.detaliu if self.faza == 'esuat' else '',
                'posturi': [{'nume': p['nume'], 'fel': p.get('fel') or '', 'grup': p['grup']} for p in self.posturi()],
                'secunde': int((self.sfarsit or time.time()) - self.inceput) if self.inceput else 0}

    def text_brut(self):
        """Detector response and what went wrong during learning, as text (BLUE button "Raw text"). Without response (the
        button is only at the end, so the detector is no longer working): shutdown detail (exit code, term), last lines
        from stderr of the detector and the beginning of the output that could not be read (Hds/DabT2/scanare.py)."""
        parti = []
        if self.raspuns is not None:
            parti.append(json.dumps(self.raspuns, ensure_ascii=False, indent=1, sort_keys=True))
        else:
            parti.append(_('Detectorul nu a dat niciun răspuns.'))
            scanare = getattr(self, 'scanare', None)
            detaliu = getattr(self, 'detaliu', '')
            if detaliu:
                parti.append(detaliu)
            erori = getattr(scanare, 'erori_detector', None)
            if erori:
                parti.append(_('Ultimele rânduri de eroare ale detectorului:') + '\n' + '\n'.join(erori))
            necitit = getattr(scanare, 'necitit', '')
            if necitit:
                parti.append(_('Începutul ieșirii care nu s-a putut citi:') + '\n' + necitit)
        if self.note:
            parti.append('\n'.join(self.note))
        return '\n\n'.join(parti)

    # ---- steps
    def porneste(self):
        from Hds.DabT2 import tuner as hds_tuner
        self.inceput = time.time()
        if not self._serviciu_oprit:
            if self.pozitie_inainte is None:
                self.pozitie_inainte = pozitie_curenta(self.sesiune)
            self._opreste_serviciul()
        try:
            self.satelit = nume_pozitie(self.pozitie)
        except Exception:
            pass
        self._cere_tunerul()
        self.tuner = hds_tuner.Tuner('scaner')
        self._faza('acord', _('Se acordează transponderul %s...') % _descriere_hdscomun(self.tp))
        return self.tuner.acordeaza(self.tp, self._acordat, self._stare)

    def _cere_tunerul(self):
        """DAB+ / DVB-T2 controllers that play, learn or hold the session give the tuner back synchronously, before raw
        channel allocation. nav.stopService() does not pass through zap extensions: without yielding, a DAB EDI station or a DVB-T2
        program would hold the tuner until the controller's timeout (~10 s), and the allocation gives up after ALOCARE_MAX_S."""
        try:
            from Hds.DabT2 import intrare
            for tip in ('dab', 't2'):
                profil, cale = profil_hdscomun(tip)
                c = intrare.controlor(profil, cale)
                if getattr(c, 'stare', 'oprit') != 'oprit':
                    c.cedeaza('scanare')
        except Exception as e:
            print('[ScanerSatelit] tunerul pentru scanare: %s' % e)

    def _acordat(self, ok, mesaj):
        if self.faza != 'acord':
            return
        if not ok:
            # tuner reason (Hds/DabT2/tuner.py) is written for the log: on screen simple sentence; a reason other
            # than no signal or busy tuner remains underneath, in small letters (detail)
            print('[ScanerSatelit] acordul pe %s: %s' % (_descriere_hdscomun(self.tp), mesaj))
            if _tuner_ocupat(mesaj):
                text = _('Tunerul de satelit e folosit acum de altceva, de exemplu de o înregistrare. Încearcă din '
                         'nou după ce se termină.')
            elif _fara_semnal(mesaj) or not mesaj:
                text = _('Nu am recepționat semnal pe %s. Verifică antena și încearcă din nou.') % _descriere_hdscomun(self.tp)
            else:
                self.detaliu = '%s' % (mesaj,)
                text = _('Nu am putut porni tunerul pe %s. Încearcă din nou.') % _descriere_hdscomun(self.tp)
            self._termina('esuat', text)
            return
        self._noteaza_semnalul()
        from Hds.DabT2 import scanare as hds_scanare
        profil, cale = profil_hdscomun(self.profil_tip)
        self.scanare = hds_scanare.Scanare(profil, cale)
        self.faza = 'detector'
        try:
            pornit = self.scanare.porneste(self._detectat, self._progres)
        except TypeError:
            pornit = self.scanare.porneste(self._detectat)
        if not pornit:
            self._termina('esuat', _('Detectorul de fluxuri nu a pornit. Detalii în jurnal.'))
            return
        secunde = int(getattr(hds_scanare, 'TIMP_DETECTOR_S', 25))
        if self.profil_tip == 'dab':
            text = _('Semnal recepționat pe %s. Caut ansamblurile DAB+ și citesc lista posturilor, cel mult %s...')
        else:
            text = _('Semnal recepționat pe %s. Caut multiplexurile DVB-T2, cel mult %s...')
        self._stare(text % (_descriere_hdscomun(self.tp), text_scurs(secunde)))

    def _noteaza_semnalul(self):
        """Tuner tuned on carrier: position enters signal history (Components/HdsIstoricSemnal.py; without transponder
        key, which is not read here). What is new is written once. Do not discard."""
        if self.pozitie is None:
            return
        try:
            from Components import HdsIstoricSemnal
            ist = HdsIstoricSemnal.istoric()
            if ist.noteaza_pozitie(self.pozitie % 3600) and ist.nou:
                ist.salveaza()
        except Exception as e:
            print('[ScanerSatelit] istoricul semnalului: %s' % e)

    def _progres(self, x):
        """An ensemble found by the detector while still working: appears on screen before the end."""
        if self.faza != 'detector' or not isinstance(x, dict):
            return
        nume = str(x.get('nume') or '').strip()
        if not nume or any(g['nume'] == nume for g in self.gasite):
            return
        self.gasite.append({'id': None, 'nume': nume, 'posturi': [], 'stare': 'gasit',
                            'numar': _int(x.get('posturi'), 0)})
        self._anunta()

    def _detectat(self, ok, rez):
        """Detector response. scanare._closed swallows any exception from here, so without try an error at save would
        leave the screen on "Searching...", service stopped and web "in progress". _finish runs anyway, only once."""
        if self.faza != 'detector':
            return
        try:
            self._dupa_detector(ok, rez)
        except Exception as e:
            print('[ScanerSatelit] dupa detector: %s' % e)
            if self.faza in ('detector', 'salvare'):
                self._esec_salvare(e)

    def _dupa_detector(self, ok, rez):
        # tuner remains tuned on carrier while saving (antenna does not move); _finish gives it up on failure,
        # learning before relay or selection at the end
        self.raspuns = getattr(self.scanare, 'raspuns', None)
        if not ok:
            self.detaliu = getattr(self.scanare, 'detaliu', '') or ''
            self._termina('esuat', rez)
            return
        from Hds.DabT2 import fundal, intrare, pornire
        from Hds.DabT2 import scanare as hds_scanare
        profil, cale = profil_hdscomun(self.profil_tip)
        ctrl = intrare.controlor(profil, cale)
        cu_nedecodabile = False
        try:
            cu_nedecodabile = bool(ctrl._arata_nedecodabile())
        except Exception:
            pass
        candidati = (self.raspuns or {}).get('candidati') if isinstance(self.raspuns, dict) else None
        incorporat = os.path.join(cale, 'date', 'frecvente.json')
        self._faza('salvare', _('Salvez ce am găsit...'))
        self._disc = fundal.Fundal('scaner-disc')
        self._disc.lanseaza(pornire._sub_zavor, self._salvat, hds_scanare.salveaza_rezultatul, profil, self.tp,
                            rez or [], candidati, None, incorporat, cu_nedecodabile, INVATARI_MAX)

    def _salvat(self, ok, r):
        if self.faza != 'salvare':
            # stopped during saving: the thread wrote the bouquet anyway; enigma2 must read it again, otherwise the list
            # shows the old bouquet and an edit of it (eBouquet::flushChanges) would write it over the new one
            if ok and isinstance(r, dict) and (r.get('buchet') or {}).get('schimbat'):
                try:
                    from Hds.DabT2 import buchete
                    buchete.reincarca_buchete()
                except Exception as e:
                    print('[ScanerSatelit] buchetul dupa oprire: %s' % e)
            return
        if not ok or not isinstance(r, dict):
            print('[ScanerSatelit] salvarea: %s' % (r,))
            self._esec_salvare(r)
            return
        try:
            from Hds.DabT2 import buchete, intrare
            profil, cale = profil_hdscomun(self.profil_tip)
            if (r.get('buchet') or {}).get('schimbat'):
                buchete.reincarca_buchete()
            intrare.controlor(profil, cale).lista(forteaza=True)
            self.gasite = [self._grupa(profil, feed, posturi) for feed, _tp, posturi in r.get('gasite') or []]
            self._de_invatat = list(r.get('de_invatat') or [])
        except Exception as e:
            print('[ScanerSatelit] dupa salvare: %s' % e)
            self._esec_salvare(e)
            return
        self._invata_urmatorul()

    def _esec_salvare(self, eroare):
        """Saving failed: on screen simple sentence, underneath the reason stated simply (motiv_eroare); technical
        error text remains in the log and at raw text (BLUE)."""
        self.detaliu = motiv_eroare(eroare)
        self.note.append('%s' % (eroare,))
        self._termina('esuat', _('Ce am găsit nu s-a putut salva. Încearcă din nou.'))

    def _grupa(self, profil, feed, posturi):
        from Hds.DabT2 import buchete
        fid = buchete._curata_id(feed.get('id'))
        lista = []
        for s in posturi or []:
            if not isinstance(s, dict) or _int(s.get('sid'), 0) <= 0:
                continue
            if profil.tip == 'dab':
                ref = buchete.ref_dab(profil, fid, s['sid'])
                fel = s.get('fel') or 'DAB+'
            else:
                ref = buchete.ref_t2(profil, feed, s)
                fel = _('Radio') if _int(s.get('tip'), 1) in (2, 10) else _('TV')
            nume = ' '.join(str(s.get('nume') or fid).replace(':', ' ').split())
            lista.append({'sid': _int(s.get('sid'), 0), 'nume': nume, 'fel': fel, 'ref': ref})
        lista.sort(key=lambda p: (p['nume'].lower(), p['sid']))
        # same name on multiple services: SID after name, as in bouquet (bouquets.nume_afisate)
        for p, nume in zip(lista, buchete.nume_afisate(lista)):
            p['nume'] = nume
            # reference with name at the end, like the line in the bouquet: a service with URL takes its name only from here
            # (without it, the bar and radio screen would show the SID)
            p['ref'] = '%s:%s' % (p['ref'], nume)
        return {'id': fid, 'nume': _nume_flux(feed, fid), 'posturi': lista, 'stare': 'gata', 'numar': len(lista),
                'abertis': str(feed.get('fel') or '') == 'abertis'}

    def _invata_urmatorul(self):
        if self.faza not in ('salvare', 'invatare'):
            return
        if not self._de_invatat:
            self._gata()
            return
        from Hds.DabT2 import buchete, intrare
        feed, tp, adaugat = self._de_invatat.pop(0)
        profil, cale = profil_hdscomun(self.profil_tip)
        fid = buchete._curata_id(feed.get('id'))
        nume = _nume_flux(feed, fid)
        self._invat = (feed, tp, adaugat, fid)
        self.gasite.append({'id': fid, 'nume': nume, 'posturi': [], 'stare': 'invat', 'numar': 0})
        if self.profil_tip == 'dab':
            text = _('Citesc lista posturilor din %s (până la %s)...')
        else:
            text = _('Citesc lista programelor din %s (până la %s)...')
        self._faza('invatare', text % (nume, text_durata(TIMP_INVATARE_S)))
        self._elibereaza_tunerul()           # learning relay requests the tuner (raw channel or 8001 session)
        intrare.controlor(profil, cale).invata(feed, tp, self._invatat)

    def _invatat(self, ok, rez):
        if self.faza != 'invatare' or self._invat is None:
            return
        feed, _tp, adaugat, fid = self._invat
        self._invat = None
        grupa = next((g for g in self.gasite if g['id'] == fid and g['stare'] == 'invat'), None)
        try:
            from Hds.DabT2 import intrare
            profil, cale = profil_hdscomun(self.profil_tip)
            servicii = intrare.controlor(profil, cale).servicii_invatate(fid) if ok else []
            if ok and servicii and grupa is not None:
                grupa.update(self._grupa(profil, feed, servicii))
            else:
                if grupa is not None:
                    self.gasite.remove(grupa)
                self.note.append('%s: %s' % (_nume_flux(feed, fid), rez if not ok else _('nicio listă')))
                if adaugat and self._disc is not None:
                    # candidate put in scanate.json before learning gave nothing: exits the list
                    from Hds.DabT2 import liste, pornire
                    self._disc.lanseaza(pornire._sub_zavor, None, liste.scoate_scanat, profil.tip, feed.get('id'),
                                        profil.director)
        except Exception as e:
            print('[ScanerSatelit] dupa invatare: %s' % e)
        self._invata_urmatorul()

    def _gata(self):
        self.gasite = [g for g in self.gasite if g.get('posturi')]
        n = len(self.posturi())
        profil, _cale = profil_hdscomun(self.profil_tip)
        nume_buchet = _(profil.nume_buchet)
        if self.gasite and all(g.get('abertis') for g in self.gasite):
            # streams on 30W sit in their bouquet (Hds/DabT2/bouquets.BUCHET_ABERTIS)
            nume_buchet = u'Abertis 30°W'
        if not n:
            if self.profil_tip == 'dab':
                text = _('Pe %s nu am găsit niciun post DAB+.') % _descriere_hdscomun(self.tp)
            else:
                text = _('Pe %s nu am găsit niciun program DVB-T2.') % _descriere_hdscomun(self.tp)
            text += ' ' + _('Verifică antena și semnalul sau încearcă alt operator. Poți adăuga fluxuri de mână în '
                            '„Fluxuri și setări”.')
            self._termina('nimic', text)
            return
        if self.profil_tip == 'dab':
            text = ngettext('Am găsit %d post DAB+.', 'Am găsit %d posturi DAB+.', n) % n
            text += ' ' + _('Rămân salvate în lista de canale, la Radio, în „%s”.') % nume_buchet
        else:
            text = ngettext('Am găsit %d program DVB-T2.', 'Am găsit %d programe DVB-T2.', n) % n
            text += ' ' + _('Rămân salvate în lista de canale, la TV, în „%s”.') % nume_buchet
        self._termina('gata', text)

    def _termina(self, faza, text):
        self.faza = faza
        self.sfarsit = time.time()
        if faza == 'gata':
            self._tine_tunerul()             # antenna remains on the scanned satellite until selection
        else:
            self._elibereaza_tunerul()
        self._stare(text)
        cb, self._la_gata = self._la_gata, None
        if cb is not None:
            cb(faza != 'esuat', text, len(self.posturi()))

    def _elibereaza_tunerul(self):
        self._scoate_extensiile()
        if self.tuner is not None:
            try:
                self.tuner.elibereaza()
            except Exception as e:
                print('[ScanerSatelit] eliberarea tunerului: %s' % e)
            self.tuner = None

    # ---- tuner held at the end, until selection
    def _tine_tunerul(self):
        """Phase "ready": tuner remains (or is taken again, after learning) tuned on carrier, and zaps and
        recordings coming from elsewhere receive it back through extensions in Navigation."""
        tinut = getattr(self.tuner, 'tinut', None)
        if self.tuner is None or (callable(tinut) and not tinut()):
            try:
                from Hds.DabT2 import tuner as hds_tuner
                self.tuner = hds_tuner.Tuner('scaner')
                self.tuner.acordeaza(self.tp, self._tinut_acordat)
            except Exception as e:
                print('[ScanerSatelit] tunerul la sfarsit: %s' % e)
                self.tuner = None
                return
        self._pune_extensiile()

    def _tinut_acordat(self, ok, mesaj):
        if not ok:
            print('[ScanerSatelit] tunerul nu s-a putut tine la sfarsit: %s' % mesaj)
            self._elibereaza_tunerul()

    @staticmethod
    def _navigation():
        try:
            from Navigation import Navigation
            return Navigation
        except Exception:
            return None

    def _extensiile(self):
        nav = self._navigation()
        if nav is None:
            return ()
        return ((getattr(nav, 'playServiceExtensions', None), self._la_zap),
                (getattr(nav, 'recordServiceExtensions', None), self._la_inregistrare),
                (getattr(nav, 'grupFaraTuner', None), self._la_grup))

    def _pune_extensiile(self):
        if self._extensii:
            return
        for lista, f in self._extensiile():
            if isinstance(lista, list) and f not in lista:
                lista.insert(0, f)           # before DAB / T2 controllers and network streams
        self._extensii = True

    def _scoate_extensiile(self):
        if not self._extensii:
            return
        self._extensii = False
        for lista, f in self._extensiile():
            while isinstance(lista, list) and f in lista:
                lista.remove(f)

    def _la_zap(self, nav, playref, *rest):
        """Navigation.playServiceExtensions: a zap while searching holds the tuner (from web, from list, chosen station)
        receives it back, synchronously, before enigma2 or controllers allocate it. Reference remains unchanged."""
        if self.tuner is not None:
            print('[ScanerSatelit] zap: dau tunerul tinut la sfarsitul scanarii')
            self._elibereaza_tunerul()
        return playref

    def _la_inregistrare(self, nav, ref, *rest):
        """Navigation.recordServiceExtensions: a real recording receives the tuner; checking a timer (simulated,
        local variable of the frame calling the extensions) takes nothing."""
        simulare = False
        try:
            import sys
            simulare = bool(sys._getframe(1).f_locals.get('simulate', False))
        except Exception:
            simulare = False
        if self.tuner is not None and not simulare:
            print('[ScanerSatelit] inregistrare: dau tunerul tinut la sfarsitul scanarii')
            self._elibereaza_tunerul()
        return ref

    def _la_grup(self, nav, grup, liber, inregistrare=False, *rest):
        """Navigation.grupFaraTuner: at a group of alternatives without any free alternative Navigation stopped
        before _at_zap / _at_recording, so the search held the tuner further (zap started nothing, timer on
        group retried until end). Same rule as there: tuner is given at zap and at a real recording
        (simulated checks do not reach here); Navigation asks again after extension."""
        if self.tuner is not None:
            print('[ScanerSatelit] %s pe un grup de alternative: dau tunerul tinut la sfarsitul scanarii'
                  % ('inregistrare' if inregistrare else 'zap'))
            self._elibereaza_tunerul()

    def _opreste_serviciul(self):
        try:
            nav = self.sesiune.nav
            self.ref_inainte = nav.getCurrentlyPlayingServiceReference()
            nav.stopService()
            self._serviciu_oprit = True
        except Exception as e:
            print('[ScanerSatelit] oprirea serviciului: %s' % e)

    def _reporneste_serviciul(self):
        ref, self.ref_inainte = self.ref_inainte, None
        if ref is not None:
            try:
                self.sesiune.nav.playService(ref)
            except Exception as e:
                print('[ScanerSatelit] repornirea serviciului: %s' % e)

    # ---- selection at the end
    def asculta(self, index):
        """Starts station `index` from stations(): antenna remains on the scanned satellite. -> (True, None) / (False, reason)."""
        posturi = self.posturi()
        if self.faza != 'gata' or not 0 <= _int(index, -1) < len(posturi):
            return False, _('Alege un post din listă.')
        profil, _cale = profil_hdscomun(self.profil_tip)
        post = posturi[_int(index, 0)]
        # tuner held until now passes to the station controller: given synchronously, just before startup, on the same
        # transponder (antenna does not move, no foreign request manages to take it)
        self._elibereaza_tunerul()
        ok, motiv = porneste_postul(self.sesiune, post['ref'], profil.buchet, self.profil_tip == 'dab')
        if not ok:
            self._tine_tunerul()
        if ok:
            self.ales = 'asculta'
            self.ref_inainte = None
            self.faza = 'ales'
            self._stare(_('Pornit: %s.') % post['nume'])
        return ok, motiv

    def inapoi(self):
        """Previous channel starts again (antenna returns). Also at cancellation during search."""
        self._opreste('inapoi')

    def opreste(self):
        """At screen closure: detector and learning stopped, tuner given back, and if no station was
        chosen, the previous channel starts again. Without any response to la_gata."""
        self._opreste('oprit')

    def _opreste(self, ales):
        self._la_gata = None
        self._la_stare = None
        if self.ales is not None:
            return
        in_curs = self.in_curs()
        avea_canal = self.ref_inainte is not None
        self.ales = ales
        faza, self.faza = self.faza, ('ales' if self.ales == 'inapoi' else 'oprit')
        if self.scanare is not None:
            try:
                self.scanare.opreste()
            except Exception as e:
                print('[ScanerSatelit] oprirea detectorului: %s' % e)
            self.scanare = None
        if faza == 'invatare' and self._invat is not None:
            self._invat = None
            try:
                from Hds.DabT2 import intrare
                profil, cale = profil_hdscomun(self.profil_tip)
                intrare.controlor(profil, cale).cedeaza('scanarea s-a oprit')
            except Exception as e:
                print('[ScanerSatelit] oprirea invatarii: %s' % e)
        self._elibereaza_tunerul()
        self._reporneste_serviciul()
        if not self.sfarsit:
            self.sfarsit = time.time()
        if in_curs:
            self.text = _('Scanarea s-a oprit. Canalul tău pornește din nou.') if avea_canal else \
                _('Scanarea s-a oprit.')
        elif ales == 'inapoi' and avea_canal:
            self.text = _('Canalul tău pornește din nou.')
        self._anunta()

# ---------------------------------------------------------------- operator name under its title type
# prefixes from DVB-T2 and DAB+ operator names (data/operatori-satelit.json): in the selection list the row is already
# under the type title, so the prefix only lengthens the row
PREFIXE_FEL = ('DAB+ prin satelit - ', 'Multiplexuri DVB-T2 prin satelit - ', 'Multiplex DVB-T2 prin satelit - ',
               'Multiplexuri DVB-T2 prin satelit ', 'Multiplex DVB-T2 prin satelit ')
# other country names in operator names from JSON (group title uses NUME_TARI)
ALTE_NUME_TARA = {'GB': ('Marea Britanie',)}


def _fel_scurt(op):
    fel = op.get('fel')
    return _('Multiplexuri DVB-T2') if fel == 't2mi' else (_('Ansambluri DAB+') if fel == 'dab' else op['nume'])


def nume_fara_fel(op):
    """Operator name without type prefix (window title already says "DVB-T2 via satellite" or "DAB+ via satellite"):
    "Bundesmux (Germany)". A name that would start with the country (Cyprus) gets the short type in front."""
    nume = op['nume']
    for prefix in PREFIXE_FEL:
        if nume.startswith(prefix):
            nume = nume[len(prefix):].strip()
            break
    if not nume or nume.startswith('('):
        nume = ('%s %s' % (_fel_scurt(op), nume)).strip()
    return nume


def nume_in_grupa(op):
    """Operator name in the selection list, where it sits under its country title: without type prefix and without "(Country)" at
    the end when it is the group's own country. A name that would remain empty (Cyprus: only prefix and country) remains with
    the short type ("DVB-T2 Multiplexes")."""
    nume = nume_fara_fel(op)
    cod = (op.get('tari') or ['?'])[0]
    for tara in (nume_tara(cod), NUME_TARI.get(cod, '')) + ALTE_NUME_TARA.get(cod, ()):
        if tara and nume.endswith(' (%s)' % tara):
            nume = nume[:-len(' (%s)' % tara)]
            break
    return nume.strip() or _fel_scurt(op)


# ---------------------------------------------------------------- config read helper
def _citeste_config():
    c = {
        'frecventa': '11727', 'sr': '27500', 'sistem': '1',
        'pol': '0', 'fec': '0', 'mod': '0',
        'rolloff': '0', 'pilot': '2', 'inversare': '2',
        'multistream': '0', 'is_id': '', 'pls_mod': '1', 'pls_cod': '0',
        't2mi': '0', 't2mi_plp': '0', 't2mi_pid': '4096',
        'pozitie': '192',
        # scan type (TYPES). Empty = taken from the old 'type' row, if it exists, otherwise "satellite".
        # Keys must exist here, otherwise the "if k in c" filter below throws them away when reading the file.
        'fel': '', 'tip': '',
        'transponder': '', 'retea': '0', 'buchet_satelit': '0',
        # Separate from manual search: satellite and multisatellite extend NIT from factory.
        'retea_satelit': '1',
        # Web checkboxes are kept even when multisatellite saves the NIT selection from the receiver.
        'pozitii': '',
        # FTA6: "Channels to search" row; '0' = all (factory), '1' = only free ones
        'libere': '0',
        'golire': 'no',
        'operator': '', 'operator_dvbt2': '', 'operator_dab': '',
        # 0.7.7 (SCN): tuner chosen in "Tuner" row (satellite on two tuners; "Multiple satellites" in web); empty = default
        # one (slot_pentru, slot_mai_multi)
        'tuner': '',
    }
    with _configLacat:
        if _configLucreaza and _configUltima is not None and _configUltima[0] == CALE_CONFIG:
            c.update((k, v) for k, v in _configUltima[1].items() if k in c)
            c['sistem'] = sistem_ales(c['sistem'])
            return c
    if not os.path.exists(CALE_CONFIG):
        return c
    try:
        with open(CALE_CONFIG, 'r', encoding='utf-8', errors='replace') as f:
            for linie in f:
                linie = linie.strip()
                if not linie or linie.startswith('#'):
                    continue
                if '=' in linie:
                    k, v = linie.split('=', 1)
                    k = k.strip().lower()
                    if k in c:
                        c[k] = v.strip()
    except (IOError, OSError):
        pass
    c['sistem'] = sistem_ales(c['sistem'])
    return c


_configLacat = threading.Lock()
_configCeruta = None
_configLucreaza = False
_configUltima = None


def _scrieConfigPeFir():
    global _configCeruta, _configLucreaza
    while True:
        with _configLacat:
            cerere, _configCeruta = _configCeruta, None
            if cerere is None:
                _configLucreaza = False
                return
        cale, text = cerere
        try:
            with open(cale + '.nou', 'w', encoding='utf-8') as f:
                f.write(text)
            os.replace(cale + '.nou', cale)
        except (IOError, OSError):
            try:
                os.remove(cale + '.nou')
            except OSError:
                pass


def _scrie_config(c):
    global _configCeruta, _configLucreaza, _configUltima
    linii = ['# Scaner Satelit HDSatelit: ultimii parametri folositi']
    for k, v in c.items():
        linii.append('%s = %s' % (k, v))
    with _configLacat:
        _configUltima = (CALE_CONFIG, dict(c))
        _configCeruta = (CALE_CONFIG, '\n'.join(linii) + '\n')
        if not _configLucreaza:
            _configLucreaza = True
            try:
                _thread.start_new_thread(_scrieConfigPeFir, ())
            except Exception:
                _configLucreaza = False


# ---------------------------------------------------------------- scanner screen
def buchet_fastscan(op):
    """Bouquet name made from FastScan operator tables (eFastScan: userbouquet.<name without spaces>.tv)."""
    fs = op.get('fastscan') or {}
    return str(fs.get('buchet') or op['nume'])


class HdsScanareOperator(Screen):
    """OPS9 (0.8.0): searching for a M7 operator via FastScan tables (eFastScan, lib/dvb/hdsfastscan.h): the
    scanner's chosen tuner, the operator's transponder, and its PID; lamedb receives the operator's transponders
    and channels, and its bouquet is populated in the order of its numbers. The previous channel stops (tuner)
    and restarts upon closing. For the web interface, the same state as ServiceScan (hdsStareWeb)."""
    hdsScanareOperator = True
    skin = """
    <screen name="HdsScanareOperator" resolution="1920,1080" position="center,center" size="1160,420" title="Căutare după operator">
        <widget name="scan_state" position="30,25" size="1100,210" font="Regular;30" valign="top" />
        <widget name="scan_result" position="30,245" size="1100,110" font="Regular;28" valign="top" />
        <widget name="progres" position="30,375" size="1100,16" borderWidth="2" />
    </screen>"""

    def __init__(self, session, rez, fabrica=None):
        Screen.__init__(self, session)
        from Components.ProgressBar import ProgressBar
        self.setTitle(_('Căutare după operator'))
        self.rez = rez
        self.fabrica = fabrica                    # in testing: the function that is the subject of eFastScan
        self.scan = None
        self.gata = False
        self.eroare = False
        self.canale = None
        self.procent = 0
        self.inainte = None
        self['scan_state'] = Label(rez.get('text', ''))
        self['scan_result'] = Label('')
        self['progres'] = ProgressBar()
        self['actions'] = ActionMap(['OkCancelActions'], {'ok': self.ok, 'cancel': self.close}, -1)
        self.onFirstExecBegin.append(self.porneste)
        self.onClose.append(self._laInchidere)

    def _fa_scan(self):
        if self.fabrica is not None:
            return self.fabrica(self.rez)
        from enigma import eFastScan, eDVBFrontendParametersSatellite
        parm = in_parametri(eDVBFrontendParametersSatellite, self.rez['transpondere'][0])
        fs = self.rez['fastscan']
        # operator numbers kept, names from the table are not fixed, no radio bouquet, transponders on satellites
        # not set to the tuner are skipped (same defaults as the FastScan plugin from OE-Alliance)
        scan = eFastScan(fs['pid'], fs['nume'], parm, True, False, False, True)
        if fs.get('golire') in ('yes', 'yes_hold_feeds'):
            scan.hdsGolireInainte(True, fs['golire'] == 'yes_hold_feeds')
        return scan

    def porneste(self):
        try:
            nav = self.session.nav
            self.inainte = nav.getCurrentlyPlayingServiceOrGroup()
            nav.stopService()                     # the tuner for the operator's transponder
        except Exception as e:
            print('[ScanerSatelit] oprirea canalului inainte de FastScan: %s' % e)
        try:
            self.scan = self._fa_scan()
            self.scan.scanProgress.get().append(self._progres)
            self.scan.scanCompleted.get().append(self._gata)
            self.scan.start(int(self.rez.get('slot') or 0))
        except Exception as e:
            print('[ScanerSatelit] FastScan nu a pornit: %s' % e)
            self._gata(-1)

    def _progres(self, procent):
        self.procent = max(0, min(100, int(procent)))
        self['progres'].setValue(self.procent)

    def _gata(self, rezultat):
        self.gata = True
        self.procent = 100
        self['progres'].setValue(100)
        if rezultat < 0:
            self.eroare = True
            text = _('Lista operatorului nu s-a putut citi: verifică antena și semnalul pe satelitul lui, apoi '
                     'încearcă din nou.')
        else:
            self.canale = int(rezultat)
            text = ngettext('Gata: %d canal al operatorului, în buchetul „%s”.',
                            'Gata: %d canale ale operatorului, în buchetul „%s”.', self.canale) % (
                self.canale, self.rez['fastscan']['nume'])
        self['scan_result'].setText(text + ' ' + _('OK sau EXIT închide.'))
        print('[ScanerSatelit] FastScan %s: %s' % (self.rez['fastscan']['nume'], rezultat))

    def ok(self):
        if self.gata:
            self.close()

    def _laInchidere(self):
        if self.scan is not None:
            try:
                self.scan.scanProgress.get().remove(self._progres)
                self.scan.scanCompleted.get().remove(self._gata)
            except Exception:
                pass
            self.scan = None                      # stopped halfway: the released object stops reading
        if self.gata and not self.eroare:
            try:
                from enigma import eDVBDB
                eDVBDB.getInstance().reloadBouquets()
                from Components.ServiceList import refreshServiceList
                refreshServiceList()
            except Exception as e:
                print('[ScanerSatelit] buchetele dupa FastScan: %s' % e)
        if self.inainte is not None:
            try:
                self.session.nav.playService(self.inainte)
            except Exception as e:
                print('[ScanerSatelit] canalul de dinainte dupa FastScan: %s' % e)

    def hdsStareWeb(self):
        """State for the web page, with the same keys as ServiceScan (HdsWebControl/scanare_web._readDialog)."""
        rezultat = self['scan_result'].getText()
        return {'fel_lucru': 'dvb', 'stare_text': self['scan_state'].getText(), 'timp_ramas': '',
                'transpondere_text': '', 'retea': '', 'transponder': '', 'trecere': '',
                'procent': self.procent, 'canale': self.canale, 'transpondere': None, 'gata': self.gata,
                'eroare': self.eroare, 'rezultat': [rezultat] if rezultat else [], 'casete': None, 'ultimele': [],
                'secunde_ramase': None}


class ScanerSatelit(Screen):
    """Satellite scanner: the seven types (TYPES). type=None: the screen with the "Scan type"
    row. Window: the ScanerSatelit screen from the HDSatelit skin (HdsCadru1240 frame, like cable and
    terrestrial scanners); on other skin_rezerva skins in Screens/ScanerCablu.py, with the dimensions below
    (twelve rows of 47 px: the "Manual scan" type with the type row, ten fields, and "Scan now" fit on
    one page; below them the 160 px preview, four rows of HdsRegular 28, 38 px step). The list rows are
    (label, key, value, value color)."""

    COTE = {'lista_h': 564, 'rand': 47, 'eticheta': 440, 'linie_y': 680, 'preview_y': 692, 'preview_h': 160,
            'stare_y': 856, 'stare_h': 64}

    # ---- Transponder parameters, for the "Manual scan" type. For multistream ("Multistream" row set to Yes), the
    # stream and PLS sequence are added (_MULTISTREAM_FIELDS, campuri_manual).
    _CAMPURI_MANUAL = [
        ('frecventa',  _('Frecvența (MHz)'),                     'numeric',  None),
        ('sr',         _('Rata de simbol (kSymb/s)'),            'numeric',  None),
        ('sistem',     _('Sistem'),                              'lista',    SISTEME),
        ('pol',        _('Polarizare'),                          'lista',    POLARIZARI),
        ('fec',        _('FEC'),                                 'lista',    FEC_VALORI),
        ('mod',        _('Modulație'),                           'lista',    MODULATII),
        ('rolloff',    _('Factorul de rotunjire (roll-off)'),    'lista',    ROLLOFF),
        ('pilot',      _('Pilot'),                               'lista',    PILOT),
        ('inversare',  _('Inversare spectru'),                   'lista',    INVERSARE),
        ('t2mi',       _('T2-MI'),                              'lista',    DA_NU),
        ('multistream', _('Multistream'),                        'lista',    DA_NU),
    ]
    _CAMPURI_MULTISTREAM = [
        ('is_id',      _('Fluxul (ISI, 0-255)'),                 'numeric',  None),
        ('pls_mod',    _('Secvența PLS'),                        'lista',    PLS_MODURI),
        ('pls_cod',    _('Codul PLS'),                           'numeric',  None),
    ]

    @classmethod
    def campuri_manual(cls, c):
        """Rows for the "Manual scan" type for c configuration: stream and PLS only with "Multistream"
        set to Yes. The same rows are shown by the web page (scanare_web)."""
        campuri = list(cls._CAMPURI_MANUAL)
        if _da((c or {}).get('multistream')):
            campuri += cls._CAMPURI_MULTISTREAM
        if _da((c or {}).get('t2mi')):
            campuri += [('t2mi_plp', _('T2-MI PLP (0-255)'), 'numeric', None),
                        ('t2mi_pid', _('T2-MI PID (32-8190)'), 'numeric', None)]
        # dorinelu (forum 795 #2462): a new transponder, not yet in satellites.xml, also brings the rest of the network
        # from the NIT, like in "After transponder"; same "network" key in the parameters file
        campuri.append(('retea', _('Căutare în rețea'), 'lista', DA_NU))
        campuri.append(('libere', _('Canale de căutat'), 'lista', CANALE_DE_CAUTAT))
        return campuri

    def __init__(self, session, fel=None, config_initial=None):
        Screen.__init__(self, session)
        from Screens.ScanerCablu import skin_rezerva, culoare_valoare, fonturi_texte
        self.skin = skin_rezerva('ScanerSatelit', self.COTE)
        self._fonturi = fonturi_texte('ScanerSatelit')
        self._culoare_valorii = culoare_valoare()
        self._config = _citeste_config()

        # the screen can be opened with an already searched transponder: Signal Finder (Satfinder.py) sends the
        # satellite, frequency, SR, polarization, and FEC from there, plus
        # 'type': '1'. The received values overwrite the saved ones BEFORE the position check below, and from
        # here on it behaves like any changed value in the screen (written on Save, on scan start, and on exit).
        initial = dict(config_initial or {})
        for _cheie, _valoare in initial.items():
            if _cheie in self._config and _valoare is not None:
                self._config[_cheie] = str(_valoare)

        # Type: from menu (argument), otherwise from the old 'type' row (Signal Finder, old settings), otherwise the
        # saved one. 'type' is no longer written back.
        self._fel_fix = fel if fel in CHEI_FELURI else None
        tip = str(self._config.pop('tip', '') or '').strip()
        if self._fel_fix:
            self._config['fel'] = self._fel_fix
        elif 'tip' in initial or self._config.get('fel') not in CHEI_FELURI:
            self._config['fel'] = FEL_DIN_TIP.get(tip, 'satelit')

        # the 'position' field comes from the satellites configured on the satellite tuners (getSatListForNim, all tuners: tfrc,
        # LinuxSat 164155); from it, orbital_position is taken during the scan, on the tuner that has the satellite
        self._tunere_pozitie = {}
        self._pozitii_antena, self._motor = self._citeste_antena()
        self._multistream = self._citeste_multistream()
        self._lista_sateliti = self._construieste_lista_sateliti()
        if str(self._config.get('pozitie', '')) not in [str(p) for p, _n in self._lista_sateliti]:
            self._config['pozitie'] = str(self._lista_sateliti[0][0])
        self._tp_in_asteptare = None
        self._camp_in_alegere = None
        self._camp_in_editare = None
        self._cache_tp = {}

        self._CAMPURI = []
        self._intrari = []
        self._normalizeaza()
        self._construieste_lista()

        self['lista']      = List(self._intrari, enableWrapAround=True)
        self['preview']    = Label(self._preview())
        self['stare']      = Label(self._ajutor())
        self['key_red']    = StaticText(_('Înapoi'))
        self['key_green']  = StaticText(_('Caută acum'))
        self['key_yellow'] = StaticText(self._text_galben())
        self['key_blue']   = StaticText(self._text_albastru())

        actiuni = {
            'red':    self.inchide,
            'green':  self.cauta,
            'yellow': self._galben,
            'blue':   self.albastru,
            'ok':     self.schimba_valoare,
            'cancel': self.inchide,
            'up':     self._sus,
            'down':   self._jos,
            'left':   self._stanga,
            'right':  self._dreapta,
            'upRepeated':    self._sus,
            'downRepeated':  self._jos,
            'leftRepeated':  self._stanga,
            'rightRepeated': self._dreapta,
        }
        # key release (keymap.xml, DirectionActions) without effect, so the log doesn't write "unknown action"
        actiuni.update((nume, lambda: None) for nume in ('upUp', 'downUp', 'leftUp', 'rightUp'))
        self['tastatura'] = ActionMap(['ColorActions', 'OkCancelActions', 'DirectionActions'], actiuni, -1)
        # tfrc (LinuxSat 164248 #973330, 26.11): on a number row (frequency, symbol rate, stream, PLS code, T2-MI PLP
        # and PID) the remote digits write the value directly, as in the terrestrial and cable scanners
        # (Screens/ScanerCablu.EcranScaner._cifra): the first digit starts a new value, the next ones are added, another
        # row or key ends it. OK still opens the keyboard. A plain ActionMap on NumberActions: each digit has its callback.
        self._cifre_camp = None
        self['cifre'] = ActionMap(['NumberActions'],
                                  dict((str(i), (lambda numar=i: self._cifra(numar))) for i in range(10)), -1)
        self.onLayoutFinish.append(self._potriveste_textele)
        self._fel_ultim = self._fel()
        self.onClose.append(self._la_inchidere)
        self.setTitle(self._titlu())

    def _la_inchidere(self):
        """Screen closes: a DVB-T2 / DAB+ scan not yet chosen no longer holds the tuner. The channel chosen with "Listen"
        remains (after it, the scanner closes precisely so the channel remains on screen)."""
        opreste_cautarile_nealese()

    def _schimbat_felul(self):
        """Type changed (the "Scan type" row) from DVB-T2 / DAB+ via satellite: same as on close."""
        fel = self._fel()
        if fel != getattr(self, '_fel_ultim', fel) and self._fel_ultim in PROFIL_FEL:
            opreste_cautarile_nealese()
        self._fel_ultim = fel

    # ---- the type and its fields
    def _fel(self):
        fel = self._config.get('fel')
        return fel if fel in CHEI_FELURI else 'satelit'

    def _titlu(self):
        if self._fel_fix:
            return _('Scanare satelit: %s') % (TITLURI_SCURTE.get(self._fel_fix) or
                                               _nume_valoare(FELURI, self._fel_fix))
        return _('Scanare satelit')

    def _text_albastru(self):
        """Blue remains only for DAB+ / DVB-T2 streams; parameters are kept automatically."""
        fel = self._fel()
        if fel in PROFIL_FEL:
            return _('Fluxuri și setări')
        return ''

    def _text_galben(self):
        return '' if self._fel() == 'mai_multi' else _('Schimbă')

    # ---- Texts below the list (preview and status) ----
    def _potriveste_textele(self):
        from Screens.ScanerCablu import potriveste_textul
        for nume in ('preview', 'stare'):
            potriveste_textul(self[nume], *self._fonturi[nume])

    def scrie_stare(self, text):
        from Screens.ScanerCablu import potriveste_textul
        self['stare'].setText(text)
        potriveste_textul(self['stare'], *self._fonturi['stare'])

    def _scrie_preview(self):
        from Screens.ScanerCablu import potriveste_textul
        self['preview'].setText(self._preview())
        potriveste_textul(self['preview'], *self._fonturi['preview'])

    def _citeste_antena(self):
        """(positions the antenna sees, has motor) from all satellite tuners (sateliti_receptor; motor = at least
        one has a motor); ([], False) without tuner."""
        nim = _nimmanager()
        if nim is None:
            return [], False
        try:
            sloturi = sloturi_satelit(nim)
            pozitii = [p for p, n in sateliti_receptor(nim)]
        except Exception as e:
            print('[ScanerSatelit] tunerele nu se pot citi: %s' % e)
            return [], False
        return pozitii, any(are_motor(nim, s) for s in sloturi)

    def _citeste_multistream(self):
        """The first satellite tuner can choose the stream (tuner_multistream); False without tuner. On a specific operator,
        the tuner that has its satellite decides (_choose_stream)."""
        nim = _nimmanager()
        if nim is None:
            return False
        try:
            slot = slot_satelit(nim)
        except Exception as e:
            print('[ScanerSatelit] tunerele nu se pot citi: %s' % e)
            return False
        return slot is not None and tuner_multistream(nim, slot)

    def _tuner(self, orbpos):
        """(slot, motor, multistream) of the tuner that has the orbpos satellite (tuner_pentru), remembered while the
        screen is open; (None, False, False) without tuners. For types with the "Tuner" row (FELURI_CU_TUNER), the tuner
        chosen there also matters, as in prepare."""
        ales = self._config.get('tuner') if self._fel() in FELURI_CU_TUNER else None
        cheie = (orbpos, ales)
        if cheie not in self._tunere_pozitie:
            nim = _nimmanager()
            rez = (None, False, False)
            if nim is not None:
                try:
                    if ales is None:
                        rez = tuner_pentru(nim, orbpos)
                    else:
                        rez = tuner_pentru(nim, orbpos, ales=ales, dupa_serviciu=True)
                except Exception as e:
                    print('[ScanerSatelit] tunerul pentru %s: %s' % (orbpos, e))
            self._tunere_pozitie[cheie] = rez
        return self._tunere_pozitie[cheie]

    def _randul_tuner(self, orbpos):
        """"Tuner" row (0.7.7, SCN; dorinelu forum 795 #2793): only when the orbpos satellite is on two or more tuners
        (e.g., tuner A left on 19,2E from factory, without cable, and B with the motor); otherwise None."""
        nim = _nimmanager()
        if nim is None or orbpos is None:
            return None
        try:
            tunere = tunere_pentru(nim, orbpos)
        except Exception as e:
            print('[ScanerSatelit] tunerele satelitului %s: %s' % (orbpos, e))
            return None
        if len(tunere) < 2:
            return None
        return ('tuner', _('Tuner'), 'lista', tunere_alegere(nim, tunere))

    def _tuner_implicit(self, orbpos):
        """Tuner set when the remembered choice is no longer valid: that of the started channel, when it has the satellite, otherwise the first one."""
        nim = _nimmanager()
        try:
            slot = slot_pentru(nim, orbpos, dupa_serviciu=True) if nim is not None else None
        except Exception:
            slot = None
        return None if slot is None else str(slot)

    def _alege_fluxul(self, orbpos):
        """The tuner that has the orbpos satellite can choose the stream (multistream)."""
        return self._tuner(orbpos)[2]

    def _construieste_lista_sateliti(self):
        """Satellites ACTUALLY configured on satellite tuners (sateliti_receptor: all tuners, no duplicates), for the
        'position' field.
        If nimmgr has no satellite configured (LNB not yet configured) or the tuner
        is missing in the emulator, it falls back to a single default (19.2E) so it doesn't crash.
        nimmgr.satList has entries of 3 elements (orbpos, name, flags), so it is indexed directly (sateliti_tuner),
        with log on error."""
        nim = _nimmanager()
        if nim is not None:
            try:
                lista = sateliti_receptor(nim)
                if lista:
                    return lista
            except Exception as e:
                print('[ScanerSatelit] eroare la citirea satelitilor configurati: %s' % e)
        from Components.HdsGrade import pozitieOrbitala
        return [(192, _('%s (implicit, niciun satelit configurat pe tuner)') % pozitieOrbitala(192))]

    def _lista_transpondere(self):
        """[(cheie_tp, description)]: good transponders of the chosen satellite, from satellites.xml."""
        orbpos = _int(self._config.get('pozitie'), None)
        cheie = (orbpos, self._tuner(orbpos)[0])     # rate limits and stream are those of the chosen tuner
        if cheie not in self._cache_tp:
            bune = []
            nim = _nimmanager()
            if nim is not None and orbpos is not None:
                try:
                    # on the tuner that has the satellite: rate limits and stream choice are its own
                    slot, _motor, ms = self._tuner(orbpos)
                    bune, _sarite = transpondere_satelit(orbpos, nim.getTransponders(orbpos), ms, slot)
                except Exception as e:
                    print('[ScanerSatelit] transponderele satelitului %s: %s' % (orbpos, e))
            self._cache_tp[cheie] = [(cheie_tp(t), _descriere_tp(t)) for t in bune]
        return self._cache_tp[cheie]

    def _vede(self, orbpos):
        return not self._pozitii_antena or orbpos in self._pozitii_antena

    def _text_operator(self, op, sub_titlu=False):
        """The operator, with position and note. In the selection list (sub_titlu), the row sits under the type and country title,
        so the name is written without them (nume_in_grupa); the row is full (when it doesn't fit, it scrolls, lib/gui/elabel.h)."""
        nume = nume_in_grupa(op) if sub_titlu else nume_fara_fel(op)
        sufix = ', ' + text_pozitie(op['pozitie'])
        if op['cere_multistream'] and not self._alege_fluxul(op['pozitie']):
            sufix += ' ' + _('(tunerul nu alege fluxul)')
        elif not self._vede(op['pozitie']):
            sufix += ' ' + _('(antena nu vede satelitul)')
        return nume + sufix

    def _lista_operatori(self, fel):
        return [(o['id'], self._text_operator(o)) for o in operatori(fel)]

    def _campuri(self):
        fel = self._fel()
        campuri = []
        if not self._fel_fix:
            campuri.append(('fel', _('Felul scanării'), 'lista', FELURI))
        if fel in ('transponder', 'satelit', 'manual'):
            campuri.append(('pozitie', _('Satelit (poziție orbitală)'), 'lista', self._lista_sateliti))
            rand = self._randul_tuner(_int(self._config.get('pozitie'), None))
            if rand:
                campuri.append(rand)
        if fel == 'transponder':
            campuri.append(('transponder', _('Transponder'), 'lista', self._lista_transpondere()))
            campuri.append(('retea', _('Căutare în rețea'), 'lista', DA_NU))
            campuri.append(('libere', _('Canale de căutat'), 'lista', CANALE_DE_CAUTAT))
        elif fel == 'satelit':
            campuri.append(('retea_satelit', _('Căutare în rețea'), 'lista', DA_NU))
            campuri.append(('libere', _('Canale de căutat'), 'lista', CANALE_DE_CAUTAT))
        elif fel in CAMP_OPERATOR:
            campuri.append((CAMP_OPERATOR[fel], _('Operator'), 'lista', self._lista_operatori(fel)))
            if fel in FELURI_CU_TUNER:
                op = operator_dupa_id(self._config.get(CAMP_OPERATOR[fel]))
                rand = self._randul_tuner(op['pozitie']) if op else None
                if rand:
                    campuri.append(rand)
        elif fel == 'manual':
            campuri += self.campuri_manual(self._config)
        if fel in ('manual', 'transponder'):
            campuri.append(('buchet_satelit', _('Adaugă în lista satelitului'), 'lista', DA_NU))
        if fel in ('transponder', 'satelit', 'manual', 'operator') and permite_golire(fel, self._config.get('operator')):
            campuri.append(('golire', _('Golire înainte de căutare'), 'lista', GOLIRE))
        return campuri

    def _normalizeaza(self):
        """List-type values that are no longer in their list (satellite removed, transponder from another satellite,
        unknown operator, system or rounding factor removed from the list) are brought to the first good value. For
        operators: the first one the antenna sees and which does not require multistream, so the screen doesn't start on a
        refusal. For system: DVB-S2 (sistem_ales)."""
        for _pas in range(3):
            schimbat = False
            for c, _e, tip, lista in self._campuri():
                if tip != 'lista' or c not in ('fel', 'pozitie', 'transponder', 'retea', 'retea_satelit', 'libere', 'golire', 'sistem', 'rolloff',
                                               'multistream', 'pls_mod', 't2mi', 'tuner', 'buchet_satelit') + tuple(CAMP_OPERATOR.values()):
                    continue
                coduri = [str(x[0]) for x in lista or []]
                if not coduri or str(self._config.get(c)) in coduri:
                    continue
                nou = coduri[0]
                if c == 'tuner':
                    # the remembered choice is not for this satellite: that of the started channel, otherwise the first one
                    nou = self._tuner_implicit(self._pozitie_randului_tuner()) or nou
                elif c == 'sistem':
                    nou = sistem_ales(self._config.get(c))     # a system removed from the list switches to DVB-S2, not to DVB-S
                elif c in CAMP_OPERATOR.values():
                    for o in operatori(self._fel()):
                        if (not o['cere_multistream'] or self._alege_fluxul(o['pozitie'])) and self._vede(o['pozitie']):
                            nou = o['id']
                            break
                self._config[c] = nou
                schimbat = True
            if not schimbat:
                break
        self._CAMPURI = self._campuri()

    def _pozitie_randului_tuner(self):
        """The satellite for which the tuner is chosen: the one from the satellite row or the type's operator."""
        fel = self._fel()
        if fel in CAMP_OPERATOR:
            op = operator_dupa_id(self._config.get(CAMP_OPERATOR[fel]))
            return op['pozitie'] if op else None
        return _int(self._config.get('pozitie'), None)

    def _eticheta_valoare(self, cheie, tip, lista):
        val = self._config.get(cheie, '')
        if cheie in ('fec', 'mod') and _sistem_nucleu(self._config) == SISTEM_DVB_S2 \
                and _int(val, -1) not in _coduri_permise(cheie, self._config, lista):
            # The value is not allowed for the chosen system and modulation; the reason is in the preview.
            return _('alege cu stânga sau dreapta')
        if tip == 'numeric':
            return val if val else '-'
        if lista:
            for c, desc in lista:
                if str(c) == str(val):
                    return desc
        return val if val else '-'

    def _scurt(self, text):
        """Value from the list, full (Screens/ScanerCablu.valoare_scurta): a row that doesn't fit scrolls."""
        from Screens.ScanerCablu import valoare_scurta
        return valoare_scurta(text, self.COTE)

    def _construieste_lista(self):
        self._intrari = []
        for cheie, eticheta, tip, lista in self._CAMPURI:
            val_afisaj = self._scurt(str(self._eticheta_valoare(cheie, tip, lista)))
            self._intrari.append((eticheta, cheie, val_afisaj, self._culoare_valorii))
        if self._fel() in PROFIL_FEL:
            self._intrari.append((_('Fluxuri și setări'), RAND_FLUXURI, '', self._culoare_valorii))
        from Components import HdsSatbaseContributii as SB
        self._intrari.append((_(SB.TEXT_BIFA), '_satbase', _('Da') if SB.trimite_pornit() else _('Nu'), self._culoare_valorii))
        self._intrari.append((_(SB.TEXT_CONTRIBUTII), '_satbase_contributii', '', self._culoare_valorii))
        self._intrari.append((_('Caută acum'), RAND_CAUTA, '', self._culoare_valorii))

    def _reactualizeaza(self):
        """Rows again after a change; cursor remains on the changed row (after key, Components/HdsCursorLista): setList
        alone would take it to the first row."""
        self._schimbat_felul()
        self._normalizeaza()
        self._construieste_lista()
        pune_randurile(self['lista'], self._intrari)
        self._scrie_preview()
        self['key_yellow'].setText(self._text_galben())
        self['key_blue'].setText(self._text_albastru())

    def _ajutor(self):
        """Status row: what the keys do, on one row and with fonts enlarged to 130 %. At "More satellites" the screen
        has only "Scan now"; when the country has no operators of the chosen type, this."""
        fel = self._fel()
        if fel == 'mai_multi':
            return _('Apasă OK pe „Caută acum”: se deschide lista sateliților de bifat.')
        if fel in CAMP_OPERATOR:
            _titlu, din_tara = grupe(fel)[0]
            if not din_tara:
                return _('%s: niciun operator de acest fel. Alte țări: OK pe rândul „Operator”.') % nume_tara(
                    tara_utilizatorului())
        return _('Parametrii se păstrează automat. Schimbă cu OK sau săgețile.')

    def _sus(self):
        self._cifre_camp = None
        self['lista'].selectPrevious()

    def _jos(self):
        self._cifre_camp = None
        self['lista'].selectNext()

    CIFRE_MAXIM = 9

    def _cifra(self, numar):
        """A remote digit on a 'numeric' row of the current scan type: the value written directly (the first digit
        replaces it, the next ones are added, without leading zeros). On any other row the digit does nothing."""
        selectat = self['lista'].getCurrent()
        if not selectat or self._fel() == 'mai_multi':
            return
        cheie = selectat[1]
        camp = None
        for c in self._CAMPURI:
            if c[0] == cheie:
                camp = c
                break
        if camp is None or camp[2] != 'numeric':
            return
        val = str(self._config.get(cheie, '') or '') if self._cifre_camp == cheie else ''
        self._config[cheie] = ((val + str(int(numar))).lstrip('0') or '0')[:self.CIFRE_MAXIM]
        self._cifre_camp = cheie
        self.scrie_stare('%s: %s' % (camp[1], self._config[cheie]))
        self._reactualizeaza()

    def _cicleaza(self, pas):
        """Cycle through supported values only. Compare codes as text because some fields use integers."""
        selectat = self['lista'].getCurrent()
        if not selectat:
            return
        if selectat[1] == '_satbase':
            from Components import HdsSatbaseContributii as SB
            SB.pune_trimite(not SB.trimite_pornit())
            self._reactualizeaza()
            self.scrie_stare(_(SB.TEXT_EXPLICATIE) + ' ' + _(SB.TEXT_NUME))
            return
        for c, _etich, tip, lista in self._CAMPURI:
            if c == selectat[1]:
                if tip == 'lista' and lista:
                    coduri = [str(x) for x in _coduri_permise(c, self._config, lista)]
                    cur = str(self._config.get(c))
                    idx = coduri.index(cur) if cur in coduri else (-1 if pas > 0 else 0)
                    self._config[c] = coduri[(idx + pas) % len(coduri)]
                    self._reactualizeaza()
                break

    def _stanga(self):
        self._cifre_camp = None
        self._cicleaza(-1)

    def _dreapta(self):
        self._cifre_camp = None
        self._cicleaza(1)

    def _valori(self):
        """Values for prepare(): screen configuration, with the current type's operator under "operator"."""
        v = dict(self._config)
        fel = self._fel()
        if fel in CAMP_OPERATOR:
            v['operator'] = self._config.get(CAMP_OPERATOR[fel], '')
        return v

    def _preview(self):
        """What will be scanned, or why it cannot be: same answer as for Green (prepare), before pressing."""
        fel = self._fel()
        if fel == 'mai_multi':
            nim = _nimmanager()
            nota = avertizare_model_satelit(nim) if nim is not None else ''
            if nota:
                return nota
            return _('Apasă OK pe „Caută acum”: se deschide lista sateliților antenei, bifează-i pe cei de căutat.')
        # the frequency written at "Manual scan" is the one from the transponder lists and goes to the kernel like that
        # (without LOF added), so the preview also comes from prepare, like for the other types
        try:
            rez = pregateste(fel, self._valori())
        except Exception as e:
            print('[ScanerSatelit] previzualizarea: %s' % e)
            return _('Nu pot arăta ce se va căuta. %s') % motiv_eroare(e)
        text = rez.get('eroare') or rez.get('text') or ''
        nota = text_in_lucru(fel)
        return text + '\n' + nota if (text and nota) else (text or nota)

    # ---- changing values
    def _galben(self):
        """Yellow ("Change") changes only values; on action rows and at "More satellites" (no values)
        it does nothing."""
        selectat = self['lista'].getCurrent()
        if self._fel() == 'mai_multi' or (selectat and selectat[1] in (RAND_CAUTA, RAND_FLUXURI)):
            return
        self.schimba_valoare()

    def schimba_valoare(self):
        """OK: choices of the highlighted row; on "Scan now" it starts the scan, on "Streams and settings" it
        opens the streams window (like Blue)."""
        self._cifre_camp = None
        selectat = self['lista'].getCurrent()
        if not selectat:
            return
        cheie = selectat[1]
        if cheie == '_satbase_contributii':
            from Screens.HdsSatbaseContributii import HdsSatbaseContributii
            self.session.open(HdsSatbaseContributii)
            return
        if cheie == RAND_CAUTA:
            self.cauta()
            return
        if cheie == RAND_FLUXURI:
            self.albastru()
            return
        if selectat[1] == '_satbase':
            from Components import HdsSatbaseContributii as SB
            SB.pune_trimite(not SB.trimite_pornit())
            self._reactualizeaza()
            self.scrie_stare(_(SB.TEXT_EXPLICATIE) + ' ' + _(SB.TEXT_NUME))
            return
        for c, _etich, tip, lista in self._CAMPURI:
            if c == cheie:
                if tip == 'lista' and lista:
                    # OK always opens the row's choices (only values allowed for the chosen system,
                    # intrari_alegere), as in all scanners and in Detailed Scan; left / right changes them on the spot
                    self._alege_din_lista(c, _etich, lista)
                elif tip == 'numeric':
                    # scanners' keyboard (window in their style, stopped before the PiP window)
                    from Screens.ScanerCablu import tastatura
                    self._camp_in_editare = cheie
                    self._eticheta_in_editare = _etich
                    self.session.openWithCallback(self._dupaTastatura, tastatura(),
                        title=_etich, text=self._config.get(cheie, ''))
                break

    def intrari_alegere(self, camp, lista):
        """Selection window rows: [(text, code)]. For FEC, modulation, and rounding factor, only values that the kernel
        accepts for the chosen system (_allowed_codes), in the order left and right pass them; for other fields, the
        whole list. For operators, by blocks: first the user's country (even empty, clearly stated), then one
        country at a time; titles have the None code and cannot be chosen."""
        if camp not in CAMP_OPERATOR.values():
            texte = dict((str(cod), desc) for cod, desc in lista)
            return [(texte[str(cod)], str(cod)) for cod in _coduri_permise(camp, self._config, lista)
                    if str(cod) in texte]
        rez = []
        for titlu, ops in grupe(self._fel()):
            rez.append(('%s:' % titlu, None))
            if not ops:
                rez.append((INDENT + _('niciun operator de acest fel'), None))
            for o in ops:
                rez.append((INDENT + self._text_operator(o, sub_titlu=True), o['id']))
        return rez

    def _alege_din_lista(self, camp, titlu, lista):
        intrari = self.intrari_alegere(camp, lista)
        curent = str(self._config.get(camp))
        alegere = 0
        for i, (text, cod) in enumerate(intrari):
            if cod is not None and str(cod) == curent:
                alegere = i
                break
        else:
            alegere = next((i for i, (text, cod) in enumerate(intrari) if cod is not None), 0)
        self._camp_in_alegere = camp
        # AlegereDinLista, not simple ChoiceBox: that binds digits and colored buttons to the first 14 rows, titles
        # included, so Green would choose a different row than the highlighted one
        from Screens.ScanerCablu import AlegereDinLista
        self.session.openWithCallback(self._dupaAlegereCamp, AlegereDinLista, title=titlu, list=intrari,
                                      selection=alegere)

    def _dupaAlegereCamp(self, rez=None):
        camp, self._camp_in_alegere = self._camp_in_alegere, None
        if camp is None or not rez or rez[1] is None:
            return                         # cancelled, or a block title
        self._config[camp] = str(rez[1])
        self._reactualizeaza()

    def _dupaTastatura(self, text=None):
        cheie = self._camp_in_editare
        self._camp_in_editare = None
        if text is None or cheie is None:
            return  # cancelled from virtual keyboard
        text = text.strip()
        eticheta = getattr(self, '_eticheta_in_editare', None) or cheie
        if text and not text.lstrip('-').isdigit():
            self.scrie_stare(_('Valoare greșită pentru %s: trebuie să fie un număr.') % eticheta)
            return
        self._config[cheie] = text
        self.scrie_stare('%s: %s' % (eticheta, text or '-'))
        self._reactualizeaza()

    # ---- search
    def cauta(self):
        """Starts the chosen type. What is requested from the kernel comes from prepare(), just like in the web interface.
        The scan list is built here (same pattern as ScanSetup.addSatTransponder + keyGo) and Screens.ServiceScan.ServiceScan
        is opened directly with it. Everything that goes to ServiceScan passes through motiv_refuz, so the kernel
        doesn't silently give up on the transponder; when there is nothing to scan, the reason appears in a window, not
        just "0 channels"."""
        self._cifre_camp = None
        _scrie_config(self._config)
        fel = self._fel()
        if fel == 'mai_multi':
            from Screens.ScanerMaiMultiSateliti import ScanerMaiMultiSateliti
            self.session.open(ScanerMaiMultiSateliti)
            return
        try:
            rez = pregateste(fel, self._valori())
            if rez.get('eroare'):
                self._eroare(rez['eroare'])
                return
            if rez.get('de_ales'):
                # Ask only when the current modulation and FEC cannot be used together.
                self._tp_in_asteptare = (rez['transponder'], rez.get('note') or [], rez['slot'])
                from Screens.ScanerCablu import AlegereDinLista
                self.session.openWithCallback(self._dupaAlegere, AlegereDinLista, title=rez['text'],
                                              list=rez['de_ales'])
                return
            if 'hdscomun' in rez:
                self._porneste_fluxuri(rez)
                return
            if 'fastscan' in rez:
                self._porneste_fastscan(rez)
                return
            if fel == 'manual':
                self._porneste_manual(rez['transpondere'][0], rez.get('note') or [], rez['slot'], rez['text'],
                                      rez['flags'])
                return
            if 'hds_operator' in rez:
                self._porneste(rez['transpondere'], rez['slot'], rez['flags'], rez['text'], rez['hds_operator'])
            else:
                self._porneste(rez['transpondere'], rez['slot'], rez['flags'], rez['text'])
        except Exception as e:
            print('[ScanerSatelit] pornirea cautarii: %s' % e)
            self.scrie_stare(_('Căutarea nu a putut porni. %s') % motiv_eroare(e))

    def _eroare(self, text):
        self.scrie_stare(text)
        from Screens.MessageBox import MessageBox
        self.session.open(MessageBox, text, MessageBox.TYPE_ERROR)

    def _dupaAlegere(self, rez=None):
        asteptare, self._tp_in_asteptare = self._tp_in_asteptare, None
        if not asteptare:
            return
        if rez is None:
            self.scrie_stare(_('Căutare oprită: nu s-a ales FEC-ul.'))
            return
        tp, note, slot_sat = asteptare
        tp['modulation'], tp['fec'] = rez[1]
        self._config['mod'], self._config['fec'] = str(tp['modulation']), str(tp['fec'])
        _scrie_config(self._config)
        self._reactualizeaza()
        self._porneste_manual(tp, note, slot_sat, flags=self._flags_manual())

    def _porneste(self, lista_tp, slot_sat, flags, text, criteriu=None):
        """Final gate: no transponder goes to the kernel if motiv_refuz finds something."""
        for tp in lista_tp:
            motiv = motiv_refuz(tp, slot_sat)
            if motiv:
                self._eroare(_('Transponderul %s nu poate fi căutat: %s.') % (_descriere_tp(tp), motiv))
                return
        from enigma import eDVBFrontendParametersSatellite
        from Screens.ServiceScan import ServiceScan
        parametri = [in_parametri(eDVBFrontendParametersSatellite, tp) for tp in lista_tp]
        self.scrie_stare(text)
        # hds_fel: scan mode in /api/scan-latest (Components/HdsScanareUltima.py)
        cerere = {"transponders": parametri, "feid": slot_sat, "flags": flags,
                  "hds_fel": "satelit/%s" % self._fel()}
        if self._fel() in ('manual', 'transponder') and self._config.get('buchet_satelit') == '1':
            cerere['hds_buchet_satelit'] = True
        if criteriu is not None:
            cerere['hds_operator'] = criteriu
        self.session.open(ServiceScan, [cerere])

    def _flags_manual(self):
        """Manual scan flags after the "Network scan" and "Clear before scan" rows (like prepare,
        manual branch)."""
        flags = steag_libere(self._config) | steag_golire(self._config, False)
        if not _da(self._config.get('retea')):
            return flags
        try:
            from enigma import eComponentScan
            return flags | eComponentScan.scanNetworkSearch
        except Exception:
            return flags | 1                           # lib/dvb/scan.h: scanNetworkSearch = 1

    def _porneste_manual(self, tp, note, slot_sat, text=None, flags=0):
        """A single transponder, including ISI/PLS and T2-MI explicitly chosen; optionally its NIT too."""
        try:
            if text is None:
                orbpos = tp['orbital_position']
                nume = dict(self._lista_sateliti).get(orbpos) or text_pozitie(orbpos)
                cu_retea = _da(self._config.get('retea'))
                text = text_manual(tp, nume, note, cu_retea) + text_libere(flags) + text_golire(self._config, False)
                text += _text_motor(self._tuner(orbpos)[1], orbpos)
            self._porneste([tp], slot_sat, flags, text)
        except Exception as e:
            print('[ScanerSatelit] pornirea cautarii manuale: %s' % e)
            self.scrie_stare(_('Căutarea nu a putut porni. %s') % motiv_eroare(e))

    def _porneste_fastscan(self, rez):
        """OPS9: M7 operators, via their FastScan tables (HdsScanareOperator); same motiv_refuz gate."""
        tp = rez['transpondere'][0]
        motiv = motiv_refuz(tp, rez['slot'])
        if motiv:
            self._eroare(_('Transponderul %s nu poate fi căutat: %s.') % (_descriere_tp(tp), motiv))
            return
        self.scrie_stare(rez['text'])
        self.session.open(HdsScanareOperator, rez)

    # ---- DVB-T2 and DAB+ via satellite
    def _porneste_fluxuri(self, rez):
        """Scan screen (Screens/HdsScanareFluxuri.py): first where the antenna moves and how long it takes, with confirmation;
        then steps and what was found; at the end, channels, with "Listen" and "Back to my channel". After "Listen", the
        scanner also closes, so the chosen channel remains alone on screen."""
        self.scrie_stare(rez['text'])
        from Screens.HdsScanareFluxuri import HdsScanareFluxuri
        self.session.openWithCallback(self._dupa_fluxuri, HdsScanareFluxuri, rez)

    def _dupa_fluxuri(self, rezultat=None):
        ales, text = rezultat if isinstance(rezultat, tuple) and len(rezultat) == 2 else (None, '')
        if ales == 'asculta':
            self.inchide()
            return
        if text:
            self.scrie_stare(text)

    def albastru(self):
        """For DVB-T2 and DAB+ via satellite: HdsComun window with the list of streams (listen, learn, list
        from hdsatelit.com, settings). Its old menu entries have become these two scan types, so the
        path to it is from here."""
        self._cifre_camp = None
        fel = self._fel()
        if fel == 'mai_multi':
            return
        if fel not in PROFIL_FEL:
            return
        from Screens.HdsComunPrincipal import HdsDabPrincipal, HdsT2miPrincipal
        self.session.open(HdsDabPrincipal if fel == 'dab' else HdsT2miPrincipal)

    def inchide(self):
        _scrie_config(self._config)
        self.close()
