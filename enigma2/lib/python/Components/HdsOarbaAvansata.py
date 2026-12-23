# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Ranges and filters for the same search engine, without interface dependencies."""
import copy
import json
import os

CALE = '/etc/enigma2/hds-oarba-plaje.json'
PROFILURI = {'c': (3400, 4200), 'ku_jos': (10700, 11700), 'ku_sus': (11700, 12750)}
MODURI = {'rapid': 1, 'precizie': 3, 'inteligent': 2}

def implicit():
    return {'activ': False, 'plaje': [{'de_la': 3400, 'pana_la': 4200, 'activ': True}],
            'rata_min': 100, 'rata_max': 45000, 'polarizari': ['H', 'V', 'L', 'R'],
            'sisteme': [0, 1, 2], 'pas': 4, 'mod': 'inteligent', 'fara_dubluri': True}

def valideaza(date):
    if not isinstance(date, dict):
        raise ValueError('configuratie')
    d = implicit()
    d.update({k: copy.deepcopy(v) for k, v in date.items() if k in d})
    if not isinstance(d['activ'], bool) or not isinstance(d['fara_dubluri'], bool):
        raise ValueError('activ')
    if not 100 <= int(d['rata_min']) <= 45000 or not int(d['rata_min']) <= int(d['rata_max']) <= 70000:
        raise ValueError('rata')
    if not 1 <= int(d['pas']) <= 100:
        raise ValueError('pas')
    for k in ('rata_min', 'rata_max', 'pas'):
        d[k] = int(d[k])
    if d['mod'] not in MODURI:
        raise ValueError('mod')
    if not isinstance(d['plaje'], list) or not 1 <= len(d['plaje']) <= 32:
        raise ValueError('plaje')
    for p in d['plaje']:
        if not isinstance(p, dict) or not isinstance(p.get('activ'), bool):
            raise ValueError('plaja')
        a, b = int(p['de_la']), int(p['pana_la'])
        if not 1000 <= a < b <= 30000:
            raise ValueError('frecventa')
        p['de_la'], p['pana_la'] = a, b
    if d['activ'] and not any(p['activ'] for p in d['plaje']):
        raise ValueError('plaje-oprite')
    if not isinstance(d['polarizari'], list) or not d['polarizari'] or any(p not in ('H','V','L','R') for p in d['polarizari']):
        raise ValueError('polarizari')
    if not isinstance(d['sisteme'], list) or not d['sisteme'] or any(type(s) is not int or s not in (0,1,2) for s in d['sisteme']):
        raise ValueError('sisteme')
    return d

def citeste(cale=None):
    try:
        with open(cale or CALE, encoding='utf-8') as f:
            return valideaza(json.load(f)['curent'])
    except (OSError, ValueError, KeyError, TypeError):
        return implicit()

def profiluri(cale=None):
    try:
        with open(cale or CALE, encoding='utf-8') as f:
            return {k: valideaza(v) for k,v in json.load(f).get('profiluri', {}).items()}
    except (OSError, ValueError, KeyError, TypeError):
        return {}

def salveaza(date, nume=None, cale=None):
    date = valideaza(date)
    p = profiluri(cale)
    if nume is not None:
        nume = str(nume).strip()
        if not 1 <= len(nume) <= 64:
            raise ValueError('nume')
        p[nume] = date
    dest = cale or CALE
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    tmp = dest + '.nou'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'curent':date, 'profiluri':p}, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, dest)
    return date

def benzi(date, benzi_lnb, real_din_if, if_din_real):
    """Exact RF intersection, then ordered IF, including LNB with high-side injection."""
    d = valideaza(date)
    rez = []
    for b in benzi_lnb:
        for p in d['plaje']:
            if not p['activ']:
                continue
            a, z = max(b['real_start'], p['de_la']*1000), min(b['real_stop'], p['pana_la']*1000)
            if a >= z:
                continue
            x, y = sorted((if_din_real(a,b['lo']), if_din_real(z,b['lo'])))
            v = dict(b, real_start=a, real_stop=z, if_start=x, if_stop=y, manual=True)
            if v not in rez:
                rez.append(v)
    return rez

def accepta(tp, date):
    if not date:
        return True
    f, r, pol, system = int(tp['frequency']), int(tp.get('symbol_rate',0)), int(tp['polarisation']), int(tp.get('sistem_cautare',tp.get('system',-1)))
    if not any(p['activ'] and p['de_la']*1000 <= f <= p['pana_la']*1000 for p in date['plaje']):
        return False
    if not date['rata_min']*1000 <= r <= date['rata_max']*1000 or 'HVLR'[pol] not in date['polarizari']:
        return False
    # The unknown system remains only when no system filter was requested.
    return system in date['sisteme'] or (system == -1 and set(date['sisteme']) == {0,1,2})

def argv(date):
    return ['--rata-max', str(date['rata_max']), '--pas-khz', str(date['pas']*1000)]
