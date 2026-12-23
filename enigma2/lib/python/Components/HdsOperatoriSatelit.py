# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Satellite operators: scan by operator, DVB-T2 via satellite, and DAB+ via satellite.

Data resides in data/operatori-satelit.json (installed in /usr/share/enigma2), with the source written for each value.
The module reads them, sorts them (first the operators from the
user's country, then the others, by country), and provides them in the two required forms:
  - transponder_nucleu(op): fields of eDVBFrontendParametersSatellite (lib/dvb/frontendparms.h), for
    a standard scan (ServiceScan), the same ones used by Screens/ScanerSatelit.py and its probes;
  - transponder_hdscomun(op): format of HdsComun lists (HdsComun/liste.py, HdsComun/tuner.parametri), for DVB-T2
    and DAB+ via satellite, where a DVB scan is not performed, but tuning plus the HdsComun detector.

Units (JSON header): frequency is already in kHz; rate is in kSymb/s and is multiplied by 1000 only here, once
(double multiplication has already broken transponders twice in this repository); position is raw,
0..3599, with west as 3600 - x (5.0 west = 3550).

Motor: position is NOT translated into negative numbers. lib/dvb/db.cpp (lines 825-832) already brings position="-50"
from satellites.xml to 3550 when reading it, so NimManager and SEC only work with 0..3599, and lib/dvb/sec.cpp
(line 506) calculates the USALS angle from abs(orbital_position) / 10: a -50 sent to the kernel would have meant 5.0
degrees EAST and the antenna would have gone to the other side. The antenna moves itself to the requested position,
upon tuning, from orbital_position.

User's country comes from antenna location. Without country in set location, fallback is the part from config.osd.language
after "_". Components/Language.py doesn't write ISO codes everywhere: Serbian is "YU" (in JSON "RS"), English "EN"
(here "GB"). POTRIVIRI_TARA brings them to the JSON code.

The module imports nothing from enigma on load: it can be tested on PC (teste/test_scaner_satelit.py).
"""
from __future__ import absolute_import, unicode_literals

import io
import json
import os
from contextlib import contextmanager

NUME_FISIER = 'operatori-satelit.json'

# scan type from menu -> type from JSON
FEL_JSON = {'operator': 'tv', 'dvbt2': 't2mi', 'dab': 'dab', 'tv': 'tv', 't2mi': 't2mi'}

# Components/Language.py -> country code from JSON (ISO 3166, two letters)
POTRIVIRI_TARA = {'YU': 'RS', 'EN': 'GB'}
TARA_IMPLICITA = 'RO'

# texts from JSON -> codes of eDVBFrontendParametersSatellite (lib/dvb/frontendparms.h)
POLARIZARE = {'H': 0, 'V': 1, 'L': 2, 'R': 3}
SISTEM = {'DVB-S': 0, 'DVB-S2': 1}
MODULATIE = {'QPSK': 1, '8PSK': 2, 'QAM16': 3, '16APSK': 4, '32APSK': 5}
FEC = {'1/2': 1, '2/3': 2, '3/4': 3, '5/6': 4, '7/8': 5, '8/9': 6, '3/5': 7, '4/5': 8, '9/10': 9}

_cache = {}

# Internal contract with eDVBScan::start: the request exists only in the synchronous
# start() call, then each native scanner owns its snapshot. It is not a setting.
STEAG_OPERATOR = 256
_cerere_nativa = None


def criteriu_operator(op):
    """Explicit domain, verified from catalog; never by channel name.

    Lack of identifiers is an incomplete search, not satellite acceptance. BAT
    is authoritative; SDT rules do not implicitly complete a missing BAT list.
    """
    c = (op or {}).get('selectie') or {}
    mod = c.get('mod')
    rez = {'id': (op or {}).get('id', ''), 'pozitie': int((op or {}).get('pozitie', -1)),
           'mod': mod if mod in ('bat', 'sdt') else 'necunoscut',
           'complet': c.get('complet') is True, 'bat_pid': 17,
           'buchete': [], 'onid': [], 'furnizori': []}
    def numere(cheie):
        v = c.get(cheie, [])
        if not isinstance(v, list) or not v or len(v) > 32:
            return []
        if any(type(x) is not int or not 0 <= x <= 65535 for x in v):
            return []
        return sorted(set(v))
    if rez['mod'] == 'bat':
        pid = c.get('bat_pid', 17)
        rez['buchete'] = numere('buchete')
        if type(pid) is not int or not 16 <= pid < 8191 or not rez['buchete']:
            rez['mod'] = 'necunoscut'
        else:
            rez['bat_pid'] = pid
    elif rez['mod'] == 'sdt':
        rez['onid'] = numere('onid')
        p = c.get('furnizori', [])
        if not isinstance(p, list) or len(p) > 32 or any(
                not isinstance(x, str) or not x or len(x.encode('utf-8')) > 256 for x in p):
            rez['mod'] = 'necunoscut'
        else:
            rez['furnizori'] = list(dict.fromkeys(p))
        if not rez['onid']:
            rez['mod'] = 'necunoscut'
    if not rez['id'] or not 0 <= rez['pozitie'] < 3600 or not c.get('sursa'):
        rez['mod'] = 'necunoscut'
    return rez


@contextmanager
def cerere_nativa(criteriu):
    """Python/C++ bridge on the existing Python API, without disk state or new SWIG.

    The screen mandatorily delays saving. An old binary does not confirm receipt,
    so it cannot accidentally save the unfiltered result.
    """
    global _cerere_nativa
    if _cerere_nativa is not None:
        raise RuntimeError('cerere de scanare imbricata')
    stare = {'criteriu': dict(criteriu), 'preluata': False, 'complet': False}
    _cerere_nativa = stare
    try:
        yield stare
    finally:
        _cerere_nativa = None


def preia_cerere_nativa():
    """Only eDVBScan::start, before the first tune; does not consume another scanner's request."""
    return _cerere_nativa


def N_(text):
    """Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: text is translated upon use, with _text()."""
    return text


def _text(s):
    try:
        return _(s)          # noqa: F821  (enigma2 translation function, placed in builtins)
    except NameError:
        return s


def cai_posibile():
    """Where the file can reside: in the image (/usr/share/enigma2) and, on PC, in data/ from the repository."""
    cai = []
    try:
        from enigma import eEnv
        cai.append(eEnv.resolve('${datadir}/enigma2/' + NUME_FISIER))
    except Exception:
        pass
    cai.append('/usr/share/enigma2/' + NUME_FISIER)
    aici = os.path.dirname(os.path.abspath(__file__))
    cai.append(os.path.normpath(os.path.join(aici, '..', '..', '..', 'data', NUME_FISIER)))
    return cai


def cale_date():
    cai = cai_posibile()
    for c in cai:
        if os.path.isfile(c):
            return c
    return cai[0]


def incarca(cale=None):
    """JSON content ({"operatori": [...], ...}). File missing or corrupted: {"operatori": [], "eroare": ...}.
    It is remembered by path and modification date, so a file update is visible without a restart."""
    cale = cale or cale_date()
    try:
        semn = os.path.getmtime(cale)
    except OSError:
        return {'operatori': [], 'eroare': 'lipseste %s' % cale}
    vechi = _cache.get(cale)
    if vechi and vechi[0] == semn:
        return vechi[1]
    try:
        with io.open(cale, encoding='utf-8') as f:
            date = json.load(f)
        if not isinstance(date, dict) or not isinstance(date.get('operatori'), list):
            raise ValueError('fara lista "operatori"')
    except Exception as e:
        return {'operatori': [], 'eroare': 'nu se poate citi %s: %s' % (cale, e)}
    _cache[cale] = (semn, date)
    return date


def tara_din_limba(limba):
    """"ro_RO" -> "RO", "sr_YU" -> "RS", "en_EN" -> "GB". None if it has no country."""
    if not limba or '_' not in str(limba):
        return None
    tara = str(limba).split('_', 1)[1].strip().upper()
    if not tara:
        return None
    return POTRIVIRI_TARA.get(tara, tara)


def tara_utilizatorului():
    """Antenna location, then menu language country, and, in absence of both, RO."""
    try:
        from Components import HdsLocul
        loc = HdsLocul.initConfig()
        if loc.stabilit.value:
            cod = loc.tara.value.strip().upper()
            if cod and (cod in NUME_TARI or HdsLocul.numeTara(cod)):
                return cod
    except (ImportError, KeyError, AttributeError):
        pass
    try:
        from Components.config import config
        tara = tara_din_limba(config.osd.language.value)
    except Exception:
        tara = None
    return tara or TARA_IMPLICITA


def cere_multistream(op):
    """Operator transponder has multiple streams (stream = is_id) or PLS code: it tunes only with a tuner that can
    select the stream (NIM.isMultistream) and with the kernel that has is_id, pls_mode, and pls_code
    (lib/dvb/frontendparms.h, lib/dvb/hdsmultistream.h)."""
    t = op.get('transponder') or {}
    return t.get('pls') is not None or t.get('flux') is not None


# PLS mode from JSON -> pls_mode from kernel (0 Root, 1 Gold, 2 Combo)
PLS_MOD = {'root': 0, 'gold': 1, 'combo': 2}


def campuri_multistream(op):
    """is_id, pls_mode, and pls_code of the startup transponder, in kernel values. Without stream and without PLS: no
    filter (-1) and default sequence (Gold 0). With PLS and without stream, stream 0 is sent (lib/dvb/hdsmultistream.h)."""
    t = op.get('transponder') or {}
    pls = t.get('pls') or None
    flux = t.get('flux')
    is_id = int(flux) if flux is not None and 0 <= int(flux) <= 255 else -1
    if pls:
        mod = PLS_MOD.get(str(pls.get('mod') or 'gold').lower(), 1)
        cod = int(pls.get('cod') or 0) & 0x3FFFF
    else:
        mod, cod = 1, 0
    return {'is_id': is_id, 'pls_mode': mod, 'pls_code': cod}


def _completat(op, tara):
    o = dict(op)
    o['din_tara'] = tara in (op.get('tari') or [])
    o['cere_multistream'] = cere_multistream(op)
    return o


def _prima_tara(op):
    return (op.get('tari') or ['?'])[0]


def operatori(fel, tara=None, cale=None):
    """Operators of a type ("tv", "t2mi", "dab" or scan type "operator", "dvbt2", "dab"), in display order: first
    those from the user's country, in the order from JSON; then the others, by country (first country of the
    operator), countries in the order they appear in JSON. Each is the operator from JSON plus "din_tara" and
    "cere_multistream"."""
    fel = FEL_JSON.get(fel, fel)
    if tara is None:
        tara = tara_utilizatorului()
    toti = [o for o in incarca(cale).get('operatori', []) if isinstance(o, dict) and o.get('fel') == fel]
    ai_tarii = [o for o in toti if tara in (o.get('tari') or [])]
    tari = []
    for o in toti:
        if _prima_tara(o) not in tari:
            tari.append(_prima_tara(o))
    restul = []
    for t in tari:
        restul += [o for o in toti if o not in ai_tarii and _prima_tara(o) == t]
    return [_completat(o, tara) for o in ai_tarii + restul]


def grupe(fel, tara=None, cale=None):
    """Blocks to display: [(title, [op, ...])]. The first is always that of the user's country, even if empty (for
    Romania, for DVB-T2 and DAB+ via satellite, there is no operator, and the screen must state this clearly); then
    one block per country, in the order from operatori()."""
    if tara is None:
        tara = tara_utilizatorului()
    lista = operatori(fel, tara, cale)
    rez = [(_text(N_('Din țara ta (%s)')) % nume_tara(tara), [o for o in lista if o['din_tara']])]
    ultima = None
    for o in lista:
        if o['din_tara']:
            continue
        if _prima_tara(o) != ultima:
            ultima = _prima_tara(o)
            rez.append((nume_tara(ultima), []))
        rez[-1][1].append(o)
    return rez


def operator(id_operator, tara=None, cale=None):
    """Operator with the given id (from JSON, completed with din_tara and cere_multistream), or None."""
    for o in incarca(cale).get('operatori', []):
        if isinstance(o, dict) and o.get('id') == id_operator:
            return _completat(o, tara_utilizatorului() if tara is None else tara)
    return None


def transponder_nucleu(op):
    """Startup transponder, with its eDVBFrontendParametersSatellite fields and units: frequency in kHz (as it is
    already in JSON), rate in symbols/s, raw position 0..3599. Auto Inversion (2), roll-off 0.35 (0), and Auto
    pilot (2), as in HdsComun/tuner.parametri, with which it tuned on the receiver. For a multistream transponder,
    is_id, pls_mode, and pls_code (campuri_multistream) are added."""
    t = op['transponder']
    sistem = SISTEM.get(t.get('sistem'), -1)
    modulatie = MODULATIE.get(t.get('modulatie'), -1)
    tp = {
        'frequency': int(t['frecventa']),
        'symbol_rate': int(t['rata']) * 1000,
        'polarisation': POLARIZARE.get(t.get('pol'), -1),
        'fec': FEC.get(t.get('fec'), 0),
        'inversion': 2,
        'orbital_position': int(op['pozitie']),
        'system': sistem,
        'modulation': modulatie if sistem == 1 or modulatie in (4, 5) else 1,
        'rolloff': {'0.25': 1, '0.20': 2}.get(str(t.get('rolloff')), 0) if sistem == 1 else 0,
        'pilot': 2,
    }
    if cere_multistream(op):
        tp.update(campuri_multistream(op))
    return tp


def transponder_hdscomun(op):
    """Transponder in HdsComun list format (frecvente.json): frequency in kHz, sr in symbols/s, pol, system,
    modulation, and FEC as text, is_id from "flux", pls_mod/pls_cod from "pls". Received by
    HdsComun/tuner.Tuner.acordeaza and HdsComun/liste.adauga_scanat."""
    t = op['transponder']
    pls = t.get('pls') or None
    return {
        'id': 'op_%s' % op['id'],
        'pozitie': int(op['pozitie']),
        'frecventa': int(t['frecventa']),
        'pol': t.get('pol'),
        'sr': int(t['rata']) * 1000,
        'sistem': t.get('sistem'),
        'modulatie': t.get('modulatie'),
        'fec': t.get('fec'),
        'is_id': t.get('flux'),
        'pls_mod': pls.get('mod') if pls else None,
        'pls_cod': pls.get('cod') if pls else None,
        'rolloff': t.get('rolloff'),
        'feeduri': [],
    }


def nume_tara(cod):
    """Countries without operators also have a name in the antenna locations table."""
    nume = NUME_TARI.get(cod)
    if not nume:
        try:
            from Components import HdsLocul
            nume = HdsLocul.numeTara(cod)
        except (ImportError, AttributeError):
            pass
    return _text(nume) if nume else str(cod)


# Countries from JSON and those from Components/Language.py (menu language country), with names in Romanian (msgid).
NUME_TARI = {
    'RO': N_('România'), 'MD': N_('Republica Moldova'), 'CZ': N_('Cehia'), 'SK': N_('Slovacia'), 'HU': N_('Ungaria'),
    'PL': N_('Polonia'), 'RS': N_('Serbia'), 'HR': N_('Croația'), 'SI': N_('Slovenia'),
    'BA': N_('Bosnia și Herțegovina'), 'ME': N_('Muntenegru'), 'MK': N_('Macedonia de Nord'), 'GB': N_('Regatul Unit'),
    'IE': N_('Irlanda'), 'DE': N_('Germania'), 'AT': N_('Austria'), 'IT': N_('Italia'), 'FR': N_('Franța'),
    'ES': N_('Spania'), 'CY': N_('Cipru'), 'UA': N_('Ucraina'), 'RU': N_('Rusia'), 'GR': N_('Grecia'),
    'NL': N_('Țările de Jos'), 'DK': N_('Danemarca'), 'EE': N_('Estonia'), 'FI': N_('Finlanda'), 'LT': N_('Lituania'),
    'LV': N_('Letonia'), 'IS': N_('Islanda'), 'NO': N_('Norvegia'), 'PT': N_('Portugalia'), 'SE': N_('Suedia'),
    'TR': N_('Turcia'), 'AE': N_('Emiratele Arabe Unite'), 'AD': N_('Andorra'),
}
