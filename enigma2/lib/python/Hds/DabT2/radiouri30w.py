# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Radiourile RNE directe de pe 30W, omise din PAT: SID/APID publicate de EnoSat.

Se completeaza numai transpondere deja prezente in lamedb, cu TSID-ul potrivit.
Nu se inventeaza un PMT PID. Cache-ul audio si dxNoDVB folosesc drumul nativ
al serviciilor cu PID cunoscut, fara asteptarea unui SID absent din PAT.
"""
import json
import os

DATE = os.path.join(os.path.dirname(__file__), 't2', 'date', 'radio30w.json')
FURNIZOR = 'RNE 30W'


def posturi(text, date=None):
    from . import lamedb
    if date is None:
        with open(DATE, 'r', encoding='utf-8') as f:
            date = json.load(f)
    transporturi = lamedb.tp_reali_din(text)['tp']
    rez = {}
    for tp in transporturi:
        if tp['poz'] != 3300 or tp['pol'] != 0 or tp['is_id'] >= 0:
            continue
        for grup in date.get('transpondere', []):
            if abs(tp['khz'] - grup['frecventa']) > 1500 or tp['tsid'] != grup['tsid']:
                continue
            if grup.get('onid') is not None and tp['onid'] != grup['onid']:
                continue
            for s in grup['posturi']:
                if not 0 < s['sid'] < 65536 or not 0 < s['apid'] < 8191:
                    continue
                key = (s['sid'], tp['ns'], tp['tsid'], tp['onid'])
                rez[key] = dict(s, ns=tp['ns'], tsid=tp['tsid'], onid=tp['onid'])
    return rez


def _cache(campuri, apid):
    # Nu inlocuieste un PID audio invatat deja din PMT sau ales de utilizator.
    audio = ('c:01', 'c:04', 'c:12', 'c:13', 'c:14', 'c:15', 'c:16', 'c:17', 'c:20', 'c:21')
    for c in campuri:
        if c.startswith(audio):
            try:
                if 0 < int(c[4:], 16) < 8191:
                    return campuri
            except ValueError:
                return campuri
    flags = 0
    rest = []
    for c in campuri:
        if c.startswith('f:'):
            try:
                flags |= int(c[2:], 16)
            except ValueError:
                return campuri
        elif not c.startswith(audio):
            rest.append(c)
    if not any(c.startswith('p:') for c in rest):
        rest.insert(0, 'p:' + FURNIZOR)
    rest.append('c:01%04x' % apid)
    if not any(c.startswith('c:03') for c in rest):
        rest.append('c:03%04x' % apid)
    rest.append('f:%x' % (flags | 4))
    return rest


def completeaza4(text, date=None):
    from . import lamedb
    antet, tp, sv, coada = lamedb.desparte4(text)
    alese = posturi(text, date)
    ramase = dict(alese)
    refs = set()
    for b in sv:
        key = lamedb._cheie_sv(b[0])
        s = ramase.pop(key, None)
        if s is None or lamedb._tip_cheie(b[0]) != 2:
            continue
        campuri = b[2].split(',')
        noi = _cache(campuri, s['apid'])
        if noi != campuri:
            b[2] = ','.join(noi)
            refs.add('1:0:2:%X:%X:%X:%X:0:0:0:' % (s['sid'], s['tsid'], s['onid'], s['ns']))
    for key, s in sorted(ramase.items()):
        sv.append(['%04x:%08x:%04x:%04x:2:0:0' % key, s['nume'], ','.join(_cache(['p:' + FURNIZOR], s['apid']))])
        refs.add('1:0:2:%X:%X:%X:%X:0:0:0:' % (s['sid'], s['tsid'], s['onid'], s['ns']))
    randuri = [antet, 'transponders']
    for b in tp:
        randuri.extend(b)
    randuri.extend(['end', 'services'])
    for b in sv:
        randuri.extend(b)
    randuri.extend(['end'] + coada)
    return '\n'.join(randuri).rstrip('\n') + '\n', refs


def completeaza5(text, text4, date=None):
    from . import lamedb
    _antet, _tp, sv, _coada = lamedb.desparte4(text4)
    alese = posturi(text4, date)
    linii = text.splitlines()
    if not linii or linii[0] != 'eDVB services /5/':
        raise lamedb.Stricat('antet lamedb5 necunoscut')
    # Se sincronizeaza numai referintele radio din catalog, nu restul bazei.
    for b in sv:
        if lamedb._cheie_sv(b[0]) not in alese or lamedb._tip_cheie(b[0]) != 2:
            continue
        prefix = 's:' + b[0] + ','
        index = next((i for i, r in enumerate(linii) if r.startswith(prefix)), None)
        linie = prefix + json.dumps(b[1], ensure_ascii=False) + ',' + b[2]
        if index is None:
            linii.append(linie)
        else:
            linii[index] = linie
    return '\n'.join(linii) + '\n'


def pune(cale4=None, cale5=None):
    """Numai de pe lucratorul cu zavorul comun al listelor; reincarcarea pe firul UI."""
    from . import lamedb
    cale4, cale5 = cale4 or lamedb.CALE4, cale5 or lamedb.CALE5
    vechi = lamedb._citeste(cale4)
    if vechi is None:
        return False
    nou, refs = completeaza4(vechi)
    schimbat = False
    if not lamedb._acelasi_continut4(vechi, nou):
        lamedb._scrie(cale4, vechi, nou)
        lamedb._de_scos.update(refs)
        schimbat = True
    vechi5 = lamedb._citeste(cale5)
    if vechi5 is not None:
        nou5 = completeaza5(vechi5, nou)
        if nou5 != vechi5:
            lamedb._scrie(cale5, vechi5, nou5)
            schimbat = True
    return schimbat
