# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""T2-MI carrier services in lamedb, for HdsT2mi. Made by hdsatelit.com.

Proven on receiver: T2-MI packets reach us only through enigma2 port 8001
(streamserver). The streamserver can only provide a service that enigma2 knows from lamedb, so for every
T2-MI PID on a transponder with at least one ACTIVE feed (learned or user-started) we write a CARRIER SERVICE
(new feed: at first startup, before relay; "Rebuild bouquets" removes those left without an active feed):
  - the transponder, with MIS/PLS if it has it (PLS only with is_id >= 0), WITHOUT T2-MI fields: enigma2 won't tune with them;
  - service type 1, SID chosen by us (unique, stable), name "HDSatelit T2-MI <PID>";
  - third line `p:HDSatelit T2-MI,c:00<PID hex, 4 digits>,c:03<same PID>,f:04`: T2-MI PID put as video PID and
    PCR in cache, and f:04 (dxNoDVB) tells enigma2 not to look for PMT and to use PIDs from cache. Without PCR in cache,
    enigma2 recording from the image base (servicedvbrecord.cpp doRecord) adds PID -1 (0xFFFF) first in the demux filter
    (seen on receiver via local server 8001: program [(0, pat), (4097, video), (-1, pcr)], tuner blocked, 0 bytes).
    For reloadServicelist to pick up the new line, carriers are first removed from memory (reincarca_servicii). T2
relay requests http://127.0.0.1:8001/<carrier reference>; bouquet channels remain type 1 with URL to relay.
Direct zap on carrier is not kept (proven); carrier does not enter any bouquet.

Formats (read in eDVBDB from enigma2 7.6):
  lamedb (4): "eDVB services /4/", "transponders", 3-line blocks (key ns:tsid:onid, "\\ts ...", "/"), "end",
               "services", 3-line blocks (sid:ns:tsid:onid:type:0:0, name, p:...), "end". s
               frequency:sr:pol:fec:position(signed):inversion:flags[:system:modulation:rolloff:pilot[:is_id:pls_code:pls_mod]]
  lamedb5 (5): "t:ns:tsid:onid,s:...[,MIS/PLS:is_id:code:mod]" and "s:sid:ns:tsid:onid:type:0:0,"name",p:...,c:00pid,f:4".
7.6 reads only lamedb; lamedb5 updates only if it already exists (images using it have it).

Abertis type (distribution streams on 30W) has the TRUE carrier, the satellite service of the stream (its SID,
transponder scanned by receiver), with provider "Abertis 30°W" (FURNIZOR_ABERTIS) and stream name, so the user
recognizes it in the list (scan leaves it nameless, "11222H SID 0xbd1", at provider "DVB-S2 8PSK 11222H ..."): PMT
read (f:01), data PID remembered (c:18), BISS CAID remembered for BISS streams. Written for active feeds and any
stream in the list whose scanned service is already in lamedb (replaces it, with same type); a new transponder is
written only for an active feed. 0.7.7 (support 213800, Vu+
Uno 4K SE): on the same sid:ns:tsid:onid key there can be multiple services with different types (carrier of
another automaton "Abertis PID n", provider ABERTIS, type 1, data PID in c:15; scanned service type 100 or 12, no data
PID), and enigma2 keeps them separate, by reference WITH type. The image always writes its carrier, on the type of the
scanned service it replaces, and does not touch rows of other automatons (provider ABERTIS or any row remembering the data
PID). Their carrier (type 1) is no longer used: for us c:15 is the AAC audio track (eDVBService::setCachedAudio
deletes it on playback), and their reference taken with the scanned type (last in file) gave the service without
data PID: 0 bytes, black screen. Only one of their rows written exactly with type 100, with the data PID and nothing
to replace on the key, remains the relay carrier (_tip_purtator).

Editing is safe: file is split into blocks; ours are recognized by provider "HDSatelit T2-MI" or "Abertis
30°W" (services) and by ONID 4844 without other services on it (transponders). Everything else remains byte-for-byte. An unparseable
file is not touched. If the result is identical, nothing is written. Before writing, a copy is kept
(lamedb.hds-copie), then temporary file + os.replace.
"""
import os
import re

from . import abertis, compat, jurnal, tuner

FURNIZOR = 'HDSatelit T2-MI'
# HdsDab also writes carriers, for ETI in TS (ts2na, ts2na12, tsniv2ni) via 8001. Each plugin
# recognizes only its services by provider, so one does not delete the other's; an ONID 4844 transponder
# remains as long as either uses it.
FURNIZORI = {'t2': FURNIZOR, 'dab': 'HDSatelit ETI'}
FURNIZOR_ABERTIS = compat.text_nativ(u'Abertis 30\u00b0W')     # UTF-8 bytes on 2.7, like the rest of the lamedb text.
TIP_DATE = 100                 # Type of a data service (how scan writes it on carriers without SDT).
FELURI_ETI = ('ts2na', 'ts2na12', 'tsniv2ni')
ONID = 0x4844
CALE4 = '/etc/enigma2/lamedb'
CALE5 = '/etc/enigma2/lamedb5'


def _crc16(text):
    c = 0xFFFF
    for b in bytearray(text.encode('utf-8')):       # bytearray: integers even on Python 2.7.
        c ^= b << 8
        for _i in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


# ---------------------------------------------------------------- purtatorii
def _curata_id(feed_id):
    """Same as bouquets._curata_id (IDs from servicii.json and URLs)."""
    return ''.join(ch for ch in str(feed_id) if ch.isalnum() or ch in '_-.')[:64]


def _al_tipului(f, tip):
    if tip == 'dab':
        return f.get('tip') == 'dab' and str(f.get('fel') or '') in FELURI_ETI
    return f.get('tip') == 't2'


def _nume_purtator(f, pid):
    """"Abertis 2050 RGE Nac (BISS)": stream name from list, without "(Abertis ...)" at the end."""
    import re
    nume = re.sub(r'\s*\(Abertis[^)]*\)\s*$', '', compat.text_nativ(f.get('nume') or '')).strip()
    nume = nume.replace('"', '').replace(',', ' ').strip()
    if not nume or nume.startswith('Abertis'):
        nume = ''
    biss = str(f.get('acces') or '').upper() == 'BISS'
    text = ('Abertis %d %s%s' % (pid, nume, ' (BISS)' if biss else '')).replace('  ', ' ').strip()
    if f.get('fel') == 'abertis':
        try:
            indrumare = _("Purtător; deschide buchetul Abertis 30°W")
        except NameError:
            indrumare = "Purtător; deschide buchetul Abertis 30°W"
        text += ' - ' + compat.text_nativ(indrumare)
    return text


def _ns_satelit(p):
    return (p['orbital_position'] << 16) | ((p['frequency'] // 1000) & 0x7FFF) | ((p['polarisation'] & 1) << 15)


# Types our carrier takes when the scanned service type is occupied by another automaton's row (12 = data service in
# DVB; 25 and 1 only if that is also occupied).
TIPURI_DE_REZERVA = (TIP_DATE, 12, 25, 1)


def _rand_strain(rand_p):
    """"p:..." row belongs to another automaton for 30W streams (provider ABERTIS); also works on the rest of a
    lamedb5 line (fields separated by comma)."""
    return ('p:%s' % abertis.FURNIZOR_STRAIN) in str(rand_p or '').split(',')


def _rand_pastrat(rand_p, pid):
    """A service not ours, on the key of a true carrier, remains untouched: it belongs to another
    automaton (provider ABERTIS) or remembers the stream's data PID (in any c: field). The rest (scanned service,
    no data PID) is replaced by our carrier."""
    return _rand_strain(rand_p) or pid in _pid_uri_tinute_minte(rand_p)


def _tip_cheie(cheie):
    """Service type from a sid:ns:tsid:onid:type:... key (lamedb and lamedb5); None if not understood."""
    try:
        return int(cheie.split(':')[4])
    except (ValueError, IndexError):
        return None


def _alege_tp(p, sid, tp_reali, identitate=None, strict=False):
    """Carrier transponder among those in lamedb with same position, polarization, frequency (+-2 MHz) and is_id:
    first the one where our carrier for SID already is, then the one with any service on SID, then the closest by
    frequency, the one with frequency namespace, and the smallest namespace. Order in file doesn't matter (enigma2
    rewrites lamedb in its order). identity: learned T2-MI fields filter candidates.
    -> (ns, tsid, onid) or None."""
    ns_sat = _ns_satelit(p)
    randuri = tp_reali.get('randuri') or {}
    alese = []
    for t in tp_reali.get('tp') or []:
        if strict and (t['is_id'] != p['is_id'] or t.get('pls_cod', 0) != p['pls_code']
                       or t.get('pls_mod', 0) != p['pls_mode'] or t.get('plp', -1) >= 0):
            continue
        # Learned T2-MI identity has priority over old lamedb.
        if identitate and any(k in identitate and identitate[k] != t[k] for k in ('tsid', 'onid')):
            continue
        if t['poz'] == p['orbital_position'] and t['pol'] == p['polarisation'] and \
                abs(t['khz'] - p['frequency']) <= 2000 and (t['is_id'] < 0 or p['is_id'] < 0 or t['is_id'] == p['is_id']):
            r = randuri.get((sid, t['ns'], t['tsid'], t['onid'])) or ()
            ordine = (0 if any(x[2] for x in r) else 1, 0 if r else 1, abs(t['khz'] - p['frequency']),
                      0 if t['ns'] == ns_sat else 1, t['ns'], t['tsid'], t['onid'])
            alese.append((ordine, t))
    if not alese:
        return None
    t = min(alese, key=lambda a: a[0])[1]
    return t['ns'], t['tsid'], t['onid']


def _tip_purtator(randuri, pid, dupa_pid=False):
    """Type of our carrier on its key. rows: [(type, pids, al_nostru, foreign)] from the key, in the order from the
    file. The types of kept rows (_row_kept) are never taken. -> (type, replace, foreign): replace = on the
    key is already our carrier or a scanned service that we replace; foreign = on the key there is nothing to replace,
    and the data reference (type 100) is actually from another automaton and remembers the data PID: the relay uses
    that one, nothing written (their lists write type 1, so for them it doesn't happen; older tests have it)."""
    pastrate = set(r[0] for r in randuri if not r[2] and (r[3] or pid in r[1]))
    if dupa_pid:
        # A carrier owned by another PID has its own service reference.
        pastrate.update(r[0] for r in randuri if r[2] and pid not in r[1])
    proprii = sorted(set(r[0] for r in randuri if r[2]) - pastrate)
    if proprii:
        return proprii[0], True, False
    scanate = sorted(set(r[0] for r in randuri if not r[2]) - pastrate, key=lambda t: (t != TIP_DATE, t))
    if scanate:
        return scanate[0], True, False
    if any(r[0] == TIP_DATE and not r[2] and pid in r[1] for r in randuri):
        return TIP_DATE, False, True
    tipuri = TIPURI_DE_REZERVA
    if dupa_pid:
        tipuri += tuple(t for t in range(1, 256) if t not in tipuri)
    for t in tipuri:
        if t not in pastrate:
            return t, False, False
    return None, False, False


def _purtator_real(f, p, pid, cheie, tp_reali, doar_scanat=False):
    """Abertis type: carrier is the true stream service (its SID, satellite transponder), with PMT read and
    data PID remembered (abertis.py, point 1). Transponder: _alege_tp (its key: namespace, tsid, onid);
    otherwise tsid/onid from list (feed['purtator']) and namespace with frequency. Type: _tip_purtator (of the
    scanned service with same key, otherwise 100, never of a kept row). doar_scanat: None if on key there is
    neither our carrier nor a scanned service (for feeds that are not active). Without tsid and onid: None
    (HDSatelit T2-MI carrier remains)."""
    tp_reali = tp_reali or {}
    pt = f.get('purtator') or {}
    sid = abertis.sid_purtator(f)
    ales = _alege_tp(p, sid, tp_reali, identitate=pt if f.get('fel') == 't2mi' else None,
                    strict=f.get('fel') == 't2mi')
    if ales is None:
        ns = _ns_satelit(p)
        tsid, onid = pt.get('tsid'), pt.get('onid')
    else:
        ns, tsid, onid = ales
    try:
        tsid, onid = int(tsid) & 0xFFFF, int(onid) & 0xFFFF
    except (TypeError, ValueError):
        return None
    if f.get('fel') == 't2mi' and ales is None and any(
            (t['ns'], t['tsid'], t['onid']) == (ns, tsid, onid) for t in tp_reali.get('tp') or []):
        return None                        # the calculated key belongs to another MIS/PLP/PLS
    randuri = (tp_reali.get('randuri') or {}).get((sid, ns, tsid, onid)) or ()
    if f.get('fel') == 't2mi':
        # We reuse the full reference only with compatible PMT and access in the same row.
        complete = []
        for r in (tp_reali.get('metadate') or {}).get((sid, ns, tsid, onid), {}).values():
            if (0 < r['pmt'] < 0x1FFF and not (r['steaguri'] & 4)
                    and abertis.CAID_BISS in r['caid'] and r['date'] in (None, pid)):
                complete.append(r)
        if complete:
            r = min(complete, key=lambda x: (x['date'] != pid, x['tip']))
            return {'cheie': cheie, 'parametri': p, 'pid': pid, 'ns': ns, 'tsid': tsid,
                    'onid': onid, 'sid': sid, 'tip': r['tip'], 'strain': True, 'real': False, 'refoloseste': True,
                    'nume': _nume_purtator(f, pid),
                    'ref': '1:0:%X:%X:%X:%X:%X:0:0:0:' % (r['tip'], sid, tsid, onid, ns)}
    if f.get('fel') == 't2mi':
        # Keep every existing personal service; use a free reference type.
        randuri = [(t, pids, ours, True) for t, pids, ours, _s in randuri]
    tip, inlocuieste, strain = _tip_purtator(randuri, pid, dupa_pid=f.get('fel') == 't2mi')
    if tip is None or (doar_scanat and not inlocuieste and not strain):
        return None
    x = {'cheie': cheie, 'parametri': p, 'pid': pid, 'ns': ns, 'tsid': tsid, 'onid': onid, 'sid': sid, 'tip': tip,
         'nume': _nume_purtator(f, pid), 'furnizor': FURNIZOR_ABERTIS, 'real': True,
         'biss': str(f.get('acces') or '').upper() == 'BISS',
         'ref': '1:0:%X:%X:%X:%X:%X:0:0:0:' % (tip, sid, tsid, onid, ns)}
    if f.get('fel') == 't2mi':
        x.update(nume='%s %d' % (FURNIZOR, pid), furnizor=FURNIZOR, pastreaza=True)
    if strain:
        x.update(strain=True, real=False)       # their reference, nothing written (compune4/compune5 skips it).
    return x


def tp_reali_din(text4):
    """What the receiver's lamedb knows about the satellite: {'tp': [{ns, tsid, onid, pos, khz, pol, is_id}] (without
    ours, ONID 4844), 'sv': {(sid, ns, tsid, onid): type (of the last one in the file)}, 'rows': {(sid, ns, tsid,
    onid): [(type, remembered PIDs, al_nostru, al_altui_automat)] in order from the file}}. On the same key there can be
    multiple services with different types, which enigma2 keeps separate."""
    rez = {'tp': [], 'sv': {}, 'randuri': {}, 'metadate': {}}
    try:
        _antet, tp, sv, _coada = desparte4(text4 or '')
    except Stricat:
        return rez
    for b in tp:
        try:
            ns, tsid, onid = [int(x, 16) for x in b[0].split(':')[:3]]
            if onid == ONID or not b[1].lstrip().startswith('s '):
                continue
            c = b[1].lstrip()[2:].split(':')
            poz = int(c[4])
            rez['tp'].append({'ns': ns, 'tsid': tsid, 'onid': onid, 'poz': poz + 3600 if poz < 0 else poz,
                              'khz': int(c[0]), 'pol': int(c[2]), 'is_id': int(c[11]) if len(c) > 11 else -1,
                              'pls_cod': int(c[12]) if len(c) > 12 else 0,
                              'pls_mod': int(c[13]) if len(c) > 13 else 0,
                              'plp': int(c[14]) if len(c) > 14 else -1})
        except (ValueError, IndexError):
            continue
    for b in sv:
        try:
            parti = b[0].split(':')
            k = tuple(int(parti[k], 16) for k in range(4))
            tip = int(parti[4])
        except (ValueError, IndexError):
            continue
        rez['sv'][k] = tip
        # enigma2 retains the first entry on reference WITH type, without merging duplicates.
        rez['metadate'].setdefault(k, {}).setdefault(tip, _metadate_purtator(tip, b[2]))
        rez['randuri'].setdefault(k, []).append((tip, _pid_uri_tinute_minte(b[2]),
                                                 _al_nostru_furnizor(b[2], (FURNIZOR_ABERTIS, FURNIZOR)), _rand_strain(b[2])))
    return rez


def _metadate_purtator(tip, rand):
    rez = {'tip': tip, 'pmt': -1, 'date': None, 'caid': set(), 'steaguri': 0,
           'propriu': _al_nostru_furnizor(rand, (FURNIZOR_ABERTIS, FURNIZOR))}
    for camp in str(rand or '').split(','):
        try:
            if camp.startswith('c:19'):
                rez['pmt'] = int(camp[4:], 16)
            elif camp.startswith('c:18'):
                rez['date'] = int(camp[4:], 16)
            elif camp.startswith('C:'):
                rez['caid'].add(int(camp[2:], 16))
            elif camp.startswith('f:'):
                rez['steaguri'] = int(camp[2:], 16)
        except ValueError:
            continue
    return rez


def _pid_uri_tinute_minte(rand_p):
    """PIDs remembered by a service ("p:...,c:TTPPPP,..."; TT decimal, PPPP hex), as the recording puts them in the
    filter (servicedvbrecord.cpp adaugaPidTinuteMinte): without entries that are not PIDs (5-8: video type, audio
    channel, delays) and without those that enigma2 does not keep (22 and more); from subtitle (9) only the PID,
    16-31 bits."""
    rez = set()
    for camp in str(rand_p or '').split(','):
        if not camp.startswith('c:') or len(camp) < 5:
            continue
        try:
            tip, pid = int(camp[2:4]), int(camp[4:], 16)
        except ValueError:
            continue
        if tip == 9:
            pid = (pid >> 16) & 0xFFFF
        if tip not in (5, 6, 7, 8) and tip < 22 and 0 < pid < 0x1FFF:
            rez.add(pid)
    return rez


def _t2mi_biss_real(f):
    # Never infer a T2-MI SID from the data PID.
    pt = f.get('purtator') or {}
    return (f.get('fel') == 't2mi' and f.get('acces') == 'BISS' and isinstance(pt, dict)
            and isinstance(pt.get('sid'), int) and not isinstance(pt['sid'], bool) and 0 < pt['sid'] < 65536
            and all(isinstance(pt[k], int) and not isinstance(pt[k], bool) and 0 <= pt[k] < 65536
                    for k in ('tsid', 'onid') if k in pt))


def purtatori(lista, active=None, tip='t2', tp_reali=None, straine=None, pregatiti=None):
    """United list of feeds -> necessary carriers (one per transponder + T2-MI PID), in stable order.

    active: set of ACTIVE feed IDs (learned or user-started); a carrier is written only for them (user's
    lamedb does not get an entry for every feed in the list). None = all T2 feeds
    in the list (only for tests and tools). Abertis type: true carrier
    (_purtator_real) when tsid/onid are known, and for feeds that are not active, if their scanned service
    is already in lamedb (name and provider the user recognizes). For streams handled by another automaton,
    our carrier is also written, next to their rows, which it doesn't touch (0.7.7; foreign=True only in
    the case from _tip_purtator); `straine` remains only for those still providing it."""
    rez, vazute = [], set()
    # Reserve references locally, without changing the caller's lamedb snapshot.
    tp_reali = dict(tp_reali or {})
    tp_reali['randuri'] = {k: list(v) for k, v in (tp_reali.get('randuri') or {}).items()}
    for tp in lista.get('transpondere', []):
        feeduri = [f for f in tp.get('feeduri', []) if _al_tipului(f, tip) and f.get('pid') is not None
                   and (active is None or _curata_id(f.get('id')) in active
                        or (tip == 't2' and (str(f.get('fel') or '') == 'abertis' or _t2mi_biss_real(f))))]
        if not feeduri:
            continue
        p = tuner.parametri(tp)
        if not p['frequency'] or not p['symbol_rate']:
            continue
        for f in feeduri:
            pid = int(f['pid']) & 0x1FFF
            cheie = '%d:%d:%d:%d:%d' % (p['orbital_position'], p['frequency'] // 1000, p['polarisation'],
                                        p['is_id'], pid)
            if cheie in vazute:
                continue
            vazute.add(cheie)
            if tip == 't2' and (str(f.get('fel') or '') == 'abertis' or _t2mi_biss_real(f)):
                activ = active is None or _curata_id(f.get('id')) in active
                t2mi = f.get('fel') == 't2mi'
                real = _purtator_real(f, p, pid, cheie, tp_reali, doar_scanat=not activ and not t2mi)
                if real is not None:
                    if t2mi:
                        k = (real['sid'], real['ns'], real['tsid'], real['onid'])
                        tp_reali['randuri'].setdefault(k, []).append((real['tip'], {pid}, True, False))
                    if activ or not t2mi:
                        rez.append(real)
                        if activ and pregatiti is not None:
                            pregatiti.append((tp, f, real))
                    continue
                if not activ:
                    continue
            ns = (p['orbital_position'] << 16) | ((p['frequency'] // 1000) & 0x7FFF) | ((p['polarisation'] & 1) << 15)
            tsid = _crc16('tp:' + cheie.rsplit(':', 1)[0]) or 1
            sid = (_crc16('sid:' + cheie) if tip == 't2' else _crc16('sid-eti:' + cheie)) or 1
            rez.append({'cheie': cheie, 'parametri': p, 'pid': pid, 'ns': ns, 'tsid': tsid, 'onid': ONID,
                        'sid': sid, 'nume': '%s %d' % (FURNIZORI[tip], pid), 'furnizor': FURNIZORI[tip],
                        'ref': '1:0:1:%X:%X:%X:%X:0:0:0:' % (sid, tsid, ONID, ns)})
            if pregatiti is not None:
                pregatiti.append((tp, f, rez[-1]))
    return rez


def purtator_pentru(lista, tp, feed, cale4=None, radacina_cam='/'):
    """Carrier of the feed that starts, the same one that update writes (abertis type: transponder and type from the
    receiver's lamedb), so the relay requests exactly the reference from lamedb. radacina_cam remains only for those who
    still provide it (others' automatons no longer change the carrier, 0.7.7)."""
    p = tuner.parametri(tp)
    cheie = '%d:%d:%d:%d:%d' % (p['orbital_position'], p['frequency'] // 1000, p['polarisation'], p['is_id'],
                                int(feed.get('pid') or 0) & 0x1FFF)
    tip = 'dab' if feed.get('tip') == 'dab' else 't2'
    tp_reali = None
    if tip == 't2' and (str(feed.get('fel') or '') == 'abertis' or _t2mi_biss_real(feed)):
        tp_reali = tp_reali_din(_text_sau_gol(_citeste(cale4 or CALE4)))
    contexte = {'transpondere': [dict(tp, feeduri=[feed])]}
    if _t2mi_biss_real(feed):
        # Reserve siblings exactly as when saving, including inactive feeds.
        contexte = dict(lista, transpondere=list(lista.get('transpondere') or []) + contexte['transpondere'])
    for x in purtatori(contexte, tip=tip, tp_reali=tp_reali):
        if x['cheie'] == cheie:
            return x
    return None


def _fe_parti(p):
    """Common parts of satellite parameters, excluding T2-MI. -> (base, s2, mis) as strings."""
    poz = p['orbital_position']
    poz = poz - 3600 if poz > 1800 else poz
    baza = '%d:%d:%d:%d:%d:%d:%d' % (p['frequency'], p['symbol_rate'], p['polarisation'], p['fec'], poz,
                                     p['inversion'], 0)
    are_mis = p['is_id'] >= 0 or p['pls_code'] > 0 or p['pls_mode'] not in (0, 1)
    sistem = 1 if (p['system'] == 1 or are_mis) else 0       # MIS/PLS exists only in DVB-S2.
    s2 = '%d:%d:%d:%d' % (sistem, p['modulation'], p['rolloff'], p['pilot']) if sistem == 1 else ''
    mis = ''
    if sistem == 1 and are_mis:
        mis = '%d:%d:%d' % (p['is_id'], p['pls_code'] & 0x3FFFF, p['pls_mode'] & 3)
    return baza, s2, mis


def bloc_transponder4(x):
    baza, s2, mis = _fe_parti(x['parametri'])
    linie = '\ts ' + baza + (':' + s2 if s2 else '') + (':' + mis if mis else '')
    return ['%08x:%04x:%04x' % (x['ns'], x['tsid'], x['onid']), linie, '/']


def _ca_biss(x):
    return ',C:%04x' % abertis.CAID_BISS if x.get('biss', True) else ''


def bloc_serviciu4(x):
    nume = _nume_curat([x['nume']])
    furnizor = _nume_curat([x.get('furnizor', FURNIZOR)])
    if x.get('real'):
        # PMT read (f:01, only without SDT), data PID in c:18 (cDATAPID, placed in the 8001 stream
        # of servicedvbrecord.cpp), BISS CAID remembered for BISS streams; scanned service type.
        return ['%04x:%08x:%04x:%04x:%d:0:0' % (x['sid'], x['ns'], x['tsid'], x['onid'], x.get('tip', TIP_DATE)),
                nume, 'p:%s,c:18%04x%s,f:01' % (furnizor, x['pid'], _ca_biss(x))]
    return ['%04x:%08x:%04x:%04x:1:0:0' % (x['sid'], x['ns'], x['tsid'], x['onid']), nume,
            'p:%s,c:00%04x,c:03%04x,f:04' % (furnizor, x['pid'], x['pid'])]


def linie_transponder5(x):
    baza, s2, mis = _fe_parti(x['parametri'])
    return 't:%08x:%04x:%04x,s:%s%s%s' % (x['ns'], x['tsid'], x['onid'], baza, (':' + s2) if s2 else '',
                                          (',MIS/PLS:' + mis) if mis else '')


def linie_serviciu5(x):
    nume = _nume_curat([x['nume']])
    furnizor = _nume_curat([x.get('furnizor', FURNIZOR)])
    if x.get('real'):
        return 's:%04x:%08x:%04x:%04x:%d:0:0,"%s",p:%s,c:18%04x%s,f:1' % (
            x['sid'], x['ns'], x['tsid'], x['onid'], x.get('tip', TIP_DATE), nume, furnizor,
            x['pid'], _ca_biss(x))
    # c:TTPPPP: type on 2 digits, PID on 4 hex digits (with %x a PID under 0x1000 came out differently than
    # enigma2 writes it and the file always seemed changed)
    return 's:%04x:%08x:%04x:%04x:1:0:0,"%s",p:%s,c:00%04x,c:03%04x,f:4' % (
        x['sid'], x['ns'], x['tsid'], x['onid'], nume, furnizor, x['pid'], x['pid'])


# ---------------------------------------------------------------- lamedb (4)
class Stricat(ValueError):
    pass


# At most this many extra rows are folded into one service name (a name with CR/LF from the SDT, AS1028).
_MAX_RANDURI_NUME = 4


def _pare_cheie(rand):
    """True when the row can start a service block (the same test the parser always had: 6 fields)."""
    return len(rand.split(':')) >= 6


def _e_cheie_sv4(rand):
    """Strict service key, as enigma2 writes it (sid:ns:tsid:onid:type:number: four hex fields, two ints). A "p:" row
    never passes it, even with many cached PIDs (p:X,c:..,c:..,c:..,f:40 has more than 6 fields)."""
    parti = rand.split(':')
    if len(parti) < 6:
        return False
    try:
        for k in range(4):
            int(parti[k], 16)
        int(parti[4])
        int(parti[5])
    except ValueError:
        return False
    return True


# Keep the DVB short-name markers U+0086/U+0087. Python 2 reads UTF-8 bytes, not Unicode code points.
_CONTROL = re.compile(r'[\x00-\x1f\x7f]|\xc2[\x80-\x85\x88-\x9f]|\xe2\x80[\xa8\xa9]' if bytes is str
                      else r'[\x00-\x1f\x7f-\x85\x88-\x9f\u2028\u2029]')


def _nume_curat(bucati):
    """Join fragments and replace controls between words as in hdslistetext::faraRanduri."""
    rez = ''
    for p in _CONTROL.split('\n'.join(bucati)):
        if p == '':
            continue
        if rez and not rez.endswith(' ') and not p.startswith(' '):
            rez += ' '
        rez += p
    return rez


def _bloc_serviciu_vindecat(randuri, i, capat):
    """Service block starting at row i whose name was split by CR/LF -> (block, next row) or None.

    enigma2 writes the SDT name as it is (db.cpp saveServicelist "%s\\n"), so "Viasat History HD\\r\\n" gives the rows
    name+CR, empty, p:... (asistenta 426177). The rows up to the first "p:" row are the name, as long as none of them
    is a service key or "end" (then the block really has no p: row and stays as it was)."""
    for j in range(i + 2, min(capat, i + 3 + _MAX_RANDURI_NUME)):
        r = randuri[j]
        if r.startswith('p:'):
            if j == i + 2:
                return None
            return [randuri[i], _nume_curat(randuri[i + 1:j]), r], j + 1
        if r == 'end' or _e_cheie_sv4(r):
            return None
    return None


# the rest of a p: row split by CR/LF: empty, or an optional piece of the provider name followed by ",x:..." fields
_RAND_P_CONTINUAT = re.compile(r'^(|,.*|[^:,]*(,[A-Za-z]:[^,]*)+)$')


def _bloc_furnizor_vindecat(randuri, i, capat):
    """Provider row at i split by CR/LF -> (joined provider row, next row) or None.
    The rows after it, up to the next service key or "end", are glued back to the p: row, but only rows that look
    like the rest of a p: row (empty, ",c:..." or "provider,c:..."); anything else stays refused as before."""
    j = i + 1
    while j < capat and j < i + 1 + _MAX_RANDURI_NUME and randuri[j] != 'end' and not _e_cheie_sv4(randuri[j]):
        if not _RAND_P_CONTINUAT.match(randuri[j]):
            return None
        j += 1
    if j == i + 1 or j >= capat or not (randuri[j] == 'end' or _e_cheie_sv4(randuri[j])):
        return None
    rand_p = randuri[i]
    for bucata in randuri[i + 1:j]:
        if bucata == '':
            continue
        if not bucata.startswith(',') and not rand_p.endswith(' '):
            rand_p += ' '
        rand_p += bucata
    return rand_p, j


def repara_nume4(text):
    """lamedb (4) text -> (text, number of names healed). Service names split over several rows by CR/LF (from the
    SDT) are joined back on their row; everything else stays byte for byte. A file that is not lamedb (4): (text, 0).
    Used by "Repara buchetele" (Components/HdsReparaBuchete.py)."""
    if '\r' not in text and '\n\n' not in text:
        return text, 0
    try:
        antet, tp, sv, coada, vindecate = _desparte4(text)
    except Stricat:
        return text, 0
    if not vindecate:
        return text, 0
    randuri = [antet, 'transponders']
    for b in tp:
        randuri += b
    randuri += ['end', 'services']
    for b in sv:
        randuri += b
    randuri += ['end'] + coada
    return '\n'.join(randuri) + '\n', len(vindecate)


def refs_vindecate4(text):
    """References of the services whose name/provider rows desparte4 heals in this lamedb (4) text. They are taken
    out of the enigma2 memory before the reload (_de_scos): eDVBDB::addService keeps a service already loaded, so the
    healed row would not reach the memory otherwise."""
    try:
        vindecate = _desparte4(text)[4]
    except Stricat:
        return set()
    rez = set()
    for cheie in vindecate:
        parti = cheie.split(':')
        try:
            sid, ns, tsid, onid = (int(parti[k], 16) for k in range(4))
            tip = int(parti[4])
        except (ValueError, IndexError):
            continue
        rez.add('1:0:%X:%X:%X:%X:%X:0:0:0:' % (tip, sid, tsid, onid, ns))
    return rez


def desparte4(text):
    """-> (antet, transpondere[[3 randuri]], servicii[[3 randuri]], coada[randuri]). Ridica Stricat.
    A service name split by CR/LF is healed into a normal 3-row block (AS1028), never dropped: compune4 rewrites the
    whole file from these blocks."""
    return _desparte4(text)[:4]


def _desparte4(text):
    randuri = text.split('\n')
    if randuri and randuri[-1] == '':
        randuri.pop()
    # Keep track of isolated trailing CRs in LF files. A Windows file uses CRLF from the header onwards.
    originale = randuri
    if '\r' in text:
        randuri = [r[:-1] if r.endswith('\r') else r for r in randuri]
        if originale and originale[0].endswith('\r'):
            originale = randuri
    if not randuri or randuri[0].strip() != 'eDVB services /4/':
        raise Stricat('antet necunoscut')
    i = 1
    if i >= len(randuri) or randuri[i] != 'transponders':
        raise Stricat('lipseste „transponders"')
    i += 1
    tp = []
    while i < len(randuri) and randuri[i] != 'end':
        if i + 2 >= len(randuri) or randuri[i + 2] != '/' or not randuri[i + 1].startswith('\t'):
            raise Stricat('bloc de transponder stricat la randul %d' % (i + 1))
        tp.append(randuri[i:i + 3])
        i += 3
    if i >= len(randuri):
        raise Stricat('lipseste „end" dupa transpondere')
    i += 1
    if i >= len(randuri) or randuri[i] != 'services':
        raise Stricat('lipseste „services"')
    i += 1
    sv = []
    vindecate = []
    n = len(randuri)
    while i < n and randuri[i] != 'end':
        if i + 2 >= n:
            raise Stricat('bloc de serviciu taiat la randul %d' % (i + 1))
        if not _pare_cheie(randuri[i]):
            raise Stricat('cheie de serviciu stricata la randul %d' % (i + 1))
        bloc, urm = randuri[i:i + 3], i + 3
        if not bloc[2].startswith('p:'):
            reparat = _bloc_serviciu_vindecat(randuri, i, n)
            if reparat:
                bloc, urm = reparat
        # Both fields may have been split in the same SDT entry. Start from the actual provider row.
        if bloc[2].startswith('p:') and urm < n and randuri[urm] != 'end' and not _e_cheie_sv4(randuri[urm]):
            furnizor = _bloc_furnizor_vindecat(randuri, urm - 1, n)
            if furnizor:
                bloc[2], urm = furnizor
        if _CONTROL.search(bloc[1]):
            bloc[1] = _nume_curat([bloc[1]])
        if _CONTROL.search(bloc[2]):
            prefix = 'p:' if bloc[2].startswith('p:') else ''
            nume, sep, date = bloc[2][len(prefix):].partition(',')
            bloc[2] = prefix + _nume_curat([nume]) + sep + date
        if urm != i + 3 or bloc[1] != originale[i + 1] or bloc[2] != originale[i + 2]:
            vindecate.append(bloc[0])
        sv.append(bloc)
        i = urm
    if i >= n:
        raise Stricat('lipseste „end" dupa servicii')
    return randuri[0], tp, sv, randuri[i + 1:], vindecate


def _cheie_sv(cheie):
    """(sid, ns, tsid, onid) from a service key, regardless of the type and remaining fields; None if not
    understood."""
    try:
        parti = cheie.split(':')
        return tuple(int(parti[k], 16) for k in range(4))
    except (ValueError, IndexError):
        return None


def _al_nostru_furnizor(rand_p, furnizori):
    return any(rand_p == 'p:%s' % f or rand_p.startswith('p:%s,' % f) for f in furnizori)


def _furnizorii(furnizor):
    return (furnizor, FURNIZOR_ABERTIS) if furnizor == FURNIZOR else (furnizor,)


def _cheie_tp_din_serviciu4(cheie):
    parti = cheie.split(':')
    return '%s:%s:%s' % (parti[1].lower(), parti[2].lower(), parti[3].lower())


def compune4(text, lista_purtatori, furnizor=FURNIZOR):
    antet, tp, sv, coada = desparte4(text)
    furnizori = _furnizorii(furnizor)
    refolosite = set((x['sid'], x['ns'], x['tsid'], x['onid'], x['tip'])
                     for x in lista_purtatori if x.get('refoloseste'))
    lista_purtatori = [x for x in lista_purtatori if not x.get('strain')]
    # True carriers (Abertis style) replace the scanned service with the same key (a data service without a name,
    # "11222H SID 0xbd1"), regardless of its type; rows of other automats on the key remain (_kept_row); their
    # transponder is the receiver's and remains, or is written if missing.
    reali = dict(((x['sid'], x['ns'], x['tsid'], x['onid']), x) for x in lista_purtatori if x.get('real'))

    def ramane(b):
        if (_cheie_sv(b[0]) or ()) + (_tip_cheie(b[0]),) in refolosite:
            return True
        if _al_nostru_furnizor(b[2], furnizori):
            return False
        x = reali.get(_cheie_sv(b[0]))
        if x is None:
            return True
        if x.get('pastreaza'):
            return True
        # on our reference (same type) nothing remains: enigma2 would hold the first row from the file
        return _tip_cheie(b[0]) != x.get('tip', TIP_DATE) and _rand_pastrat(b[2], x['pid'])
    sv_straine = [b for b in sv if ramane(b)]
    folosite = set(_cheie_tp_din_serviciu4(b[0]) for b in sv_straine)
    tp_existente = set(b[0].lower() for b in tp)
    lista_purtatori = [x for x in lista_purtatori
                       if not (x.get('real') and bloc_transponder4(x)[0].lower() in tp_existente)] + \
        [dict(x, fara_tp=True) for x in lista_purtatori if x.get('real') and bloc_transponder4(x)[0].lower() in tp_existente]
    ale_noastre = set(bloc_transponder4(x)[0] for x in lista_purtatori if not x.get('real'))
    tp_pastrate = []
    for b in tp:
        k = b[0].lower()
        onid_nostru = k.endswith(':%04x' % ONID)
        if k in ale_noastre or (onid_nostru and k not in folosite):
            continue
        tp_pastrate.append(b)
    noi_tp, scrise_tp = [], set()
    for x in lista_purtatori:
        b = bloc_transponder4(x)
        if not x.get('fara_tp') and b[0] not in scrise_tp:
            scrise_tp.add(b[0])
            noi_tp.append(b)
    noi_sv = [bloc_serviciu4(x) for x in lista_purtatori]
    randuri = [antet, 'transponders']
    for b in tp_pastrate + noi_tp:
        randuri += b
    randuri += ['end', 'services']
    for b in sv_straine + noi_sv:
        randuri += b
    randuri += ['end'] + coada
    return '\n'.join(randuri) + '\n'


# ---------------------------------------------------------------- lamedb5
def compune5(text, lista_purtatori, furnizor=FURNIZOR):
    randuri = text.split('\n')
    if randuri and randuri[-1] == '':
        randuri.pop()
    if not randuri or not randuri[0].startswith('eDVB services /5/'):
        raise Stricat('antet lamedb5 necunoscut')
    furnizori = _furnizorii(furnizor)
    refolosite = set((x['sid'], x['ns'], x['tsid'], x['onid'], x['tip'])
                     for x in lista_purtatori if x.get('refoloseste'))
    lista_purtatori = [x for x in lista_purtatori if not x.get('strain')]
    reali = dict(((x['sid'], x['ns'], x['tsid'], x['onid']), x) for x in lista_purtatori if x.get('real'))

    def al_nostru_s(r):
        """Row s: is it ours or does a real carrier replace it (like remains() from compune4)."""
        cheie = r[2:].split(',', 1)[0]
        if (_cheie_sv(cheie) or ()) + (_tip_cheie(cheie),) in refolosite:
            return False
        if any((',p:%s,' % f) in r or r.endswith(',p:%s' % f) for f in furnizori):
            return True
        if not reali:
            return False
        parti = r[2:].split(',', 1)
        x = reali.get(_cheie_sv(parti[0]))
        if x is None:
            return False
        if x.get('pastreaza'):
            return False
        return _tip_cheie(parti[0]) == x.get('tip', TIP_DATE) or \
            not _rand_pastrat(parti[1] if len(parti) > 1 else '', x['pid'])
    pastrate_s, t_linii, altele = [], [], []
    for r in randuri[1:]:
        if r.startswith('s:'):
            if al_nostru_s(r):
                continue
            pastrate_s.append(r)
        elif r.startswith('t:'):
            t_linii.append(r)
        else:
            altele.append(r)
    folosite = set()
    for r in pastrate_s:
        parti = r[2:].split(',', 1)[0].split(':')
        if len(parti) >= 4:
            folosite.add('%s:%s:%s' % (parti[1].lower(), parti[2].lower(), parti[3].lower()))
    t_existente = set(r[2:].split(',', 1)[0].lower() for r in t_linii)
    # The transponder of a true carrier is the receiver's: it remains; it is written only if missing.
    lista_t = [x for x in lista_purtatori if not (x.get('real') and
                                                  linie_transponder5(x).split(',', 1)[0][2:].lower() in t_existente)]
    ale_noastre = set(linie_transponder5(x).split(',', 1)[0][2:] for x in lista_t if not x.get('real'))
    t_pastrate = []
    for r in t_linii:
        k = r[2:].split(',', 1)[0].lower()
        if k in ale_noastre or (k.endswith(':%04x' % ONID) and k not in folosite):
            continue
        t_pastrate.append(r)
    # file order is preserved (comments remain where enigma2 put them); ours come after the last line of
    # the same type
    sterse_t = set(r for r in t_linii) - set(t_pastrate)
    noi_t, scrise_t = [], set()
    for x in lista_t:
        r = linie_transponder5(x)
        k = r.split(',', 1)[0]
        if k not in scrise_t:
            scrise_t.add(k)
            noi_t.append(r)
    noi_s = [linie_serviciu5(x) for x in lista_purtatori]
    rez = [randuri[0]]
    ultim_t = ultim_s = None
    for r in randuri[1:]:
        if r.startswith('s:') and al_nostru_s(r):
            continue
        if r.startswith('t:') and r in sterse_t:
            continue
        rez.append(r)
        if r.startswith('t:'):
            ultim_t = len(rez)
        elif r.startswith('s:'):
            ultim_s = len(rez)
    if ultim_s is None:
        ultim_s = len(rez)
    if ultim_t is None:
        # Without transponders: before the first service (or at the end), after the transponder comment if present.
        ultim_t = next((i for i, r in enumerate(rez) if r.startswith('s:')), len(rez))
        if ultim_t > 0 and rez[ultim_t - 1].startswith('#') and 'ervice' in rez[ultim_t - 1]:
            ultim_t -= 1
    rez[ultim_s:ultim_s] = noi_s
    rez[ultim_t:ultim_t] = noi_t
    return '\n'.join(rez) + '\n'


def _acelasi_continut5(vechi, nou):
    """Same lines, whatever the order (enigma2 writes its file in its own order)."""
    if vechi is None:
        return False
    return sorted(r for r in vechi.split('\n') if r) == sorted(r for r in nou.split('\n') if r)


def _acelasi_continut4(vechi, nou):
    """Same header, same transponder and service blocks, same tail, regardless of block order."""
    if vechi is None:
        return False
    try:
        a = _desparte4(vechi)
        # A healed in-memory block still needs one write even when all carriers are already present.
        if a[4]:
            return False
        b = desparte4(nou)
    except Stricat:
        return False
    return (a[0] == b[0] and a[3] == b[3] and sorted(map(tuple, a[1])) == sorted(map(tuple, b[1]))
            and sorted(map(tuple, a[2])) == sorted(map(tuple, b[2])))


# ---------------------------------------------------------------- write
_OCTETI_SUNT_TEXT = bytes is str     # Python 2.7: lamedb text remains bytes (no 'surrogateescape').


def _din_octeti(date):
    if _OCTETI_SUNT_TEXT:
        return date
    return date.decode('utf-8', 'surrogateescape')


def _in_octeti(text):
    if isinstance(text, bytes):
        return text
    try:
        return text.encode('utf-8', 'surrogateescape')
    except LookupError:              # Python 2.7 with unicode text (names from JSON).
        return text.encode('utf-8', 'replace')


def _citeste(cale):
    try:
        with open(cale, 'rb') as f:
            return _din_octeti(f.read())
    except (IOError, OSError):
        return None


def _citeste_transpondere(cale):
    """Only the transponder part of lamedb, up to "services": services (~95% of the file, 1,2 MB from 1,3 MB in the list
    from 213800 assistance) are no longer decoded and no longer split into rows. transpondere_receptor runs in the
    interface thread at zap (start._t2mi_strain) after each file change. Without "services" at the beginning of the row:
    the whole file, as before."""
    date = bytearray()
    try:
        with open(cale, 'rb') as f:
            while True:
                bucata = f.read(65536)
                if not bucata:
                    break
                inceput = max(0, len(date) - 14)
                date.extend(bucata)
                for capat in (b'\nservices\n', b'\nservices\r\n'):
                    i = date.find(capat, inceput)
                    if i >= 0:
                        return _din_octeti(bytes(date[:i + 1]))
    except (IOError, OSError):
        return None
    return _din_octeti(bytes(date))


def _fir_curent():
    try:
        import threading
        return threading.current_thread().ident or 0
    except Exception:
        return 0


def _scrie(cale, text_vechi, text_nou):
    date = _in_octeti(text_nou)
    if text_vechi is not None:
        copie = cale + '.hds-copie'
        with open(copie + '.tmp', 'wb') as f:
            f.write(_in_octeti(text_vechi))
        compat.inlocuieste(copie + '.tmp', copie)
    # name on process and thread: two writers (e.g. uninstall script and enigma2) do not share the temporary file
    tmp = '%s.hds-tmp.%d.%d' % (cale, os.getpid(), _fir_curent())
    try:
        with open(tmp, 'wb') as f:
            f.write(date)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        compat.inlocuieste(tmp, cale)
    except Exception:
        try:
            os.remove(tmp)        # Disk full or other error: we do not leave temporary files in /etc/enigma2.
        except OSError:
            pass
        raise


def _text_sau_gol(t):
    return t if isinstance(t, str) else ''


def actualizeaza(lista, cale4=None, cale5=None, reincarca=True, active=None, tip='t2', radacina_cam='/',
                 pregatiti=None):
    """Add active feed carriers to lamedb (and lamedb5 if it exists) and remove our own that are no longer
    needed. -> {'changed', 'carriers', 'error'}. Do not discard. `active`: see carriers(). Do not touch the
    access module configuration (abertis.py, point 2). Do not touch other automations' rows (_row_kept).
    radacina_cam remains only for those still providing it."""
    cale4 = cale4 or CALE4
    cale5 = cale5 or CALE5
    rez = {'schimbat': False, 'purtatori': 0, 'eroare': None}
    try:
        furnizor = FURNIZORI.get(tip, FURNIZOR)
        vechi4 = _citeste(cale4)
        # Match each active feed to the exact carrier selected during this update,
        # including shared PIDs and reference types reserved by sibling feeds.
        p = purtatori(lista, active, tip if tip in FURNIZORI else 't2',
                      tp_reali_din(_text_sau_gol(vechi4)) if tip == 't2' else None, pregatiti=pregatiti)
        rez['purtatori'] = len([x for x in p if not x.get('strain')])
        baza4 = vechi4 if vechi4 is not None else 'eDVB services /4/\ntransponders\nend\nservices\nend\n'
        try:
            nou4 = compune4(baza4, p, furnizor)
            if tip == 't2':
                from . import radiouri30w
                nou4, radio_refs = radiouri30w.completeaza4(nou4)
                _de_scos.update(radio_refs)
        except Stricat as e:
            rez['stricat'] = True
            rez['eroare'] = 'lamedb nu se intelege (%s), nu il ating' % e
            jurnal.noteaza('lamedb', rez['eroare'])
            return rez
        if nou4 != vechi4 and not _acelasi_continut4(vechi4, nou4):
            _scrie(cale4, vechi4, nou4)
            rez['schimbat'] = True
        vechi5 = _citeste(cale5)
        if vechi5 is not None:
            try:
                nou5 = compune5(vechi5, p, furnizor)
                if tip == 't2':
                    nou5 = radiouri30w.completeaza5(nou5, nou4)
                if nou5 != vechi5 and not _acelasi_continut5(vechi5, nou5):
                    _scrie(cale5, vechi5, nou5)
                    rez['schimbat'] = True
            except Stricat as e:
                jurnal.noteaza('lamedb', 'lamedb5 nu se intelege (%s), nu il ating' % e)
        if rez['schimbat']:
            _de_scos.update(refs_ale_noastre4(vechi4 or '', furnizor) |
                            set(x['ref'] for x in p if not x.get('strain')))
            # and scanned services replaced by the real carriers on their key (different type than ours): otherwise they remain
            # in memory, enigma2 writes them back to lamedb on shutdown and the file is rewritten at every boot
            if nou4 != vechi4 and vechi4 is not None:
                _de_scos.update(refs_ale_noastre4(vechi4, toate=True) - refs_ale_noastre4(nou4, toate=True))
                # and the services whose name was split by CR/LF (AS1028): reloaded with the healed row
                vindecate = refs_vindecate4(vechi4)
                if vindecate:
                    rez['reparat'] = True
                    _de_scos.update(vindecate)
                    jurnal.noteaza('lamedb', '%d nume de servicii rupte pe mai multe randuri (CR/LF), reparate'
                                   % len(vindecate))
            jurnal.noteaza('lamedb', '%d purtatori %s scrisi' % (len(p), furnizor))
            if reincarca:
                reincarca_servicii()
    except Exception:
        jurnal.eroare('lamedb', 'actualizare')
        rez['eroare'] = 'eroare interna'
    return rez


# Our services (carriers written or removed at the last update) that are removed from enigma2 memory before
# reloading: eDVBDB::addService (lib/dvb/db.cpp) does not replace an already loaded service, so the new line from lamedb
# (e.g., PCR from cache) would not reach memory, and on shutdown enigma2 writes lamedb from memory over it.
# Update can be in the background, reloading in the main thread: the set is cleared only in reincarca_servicii.
_de_scos = set()


_PRINSE = {}


def transpondere_receptor(cale4=None):
    """Satellite transponders from the receiver's channel list (lamedb, "transponders" section), excluding
    ours (ONID 4844): set of (position 0..3599, frequency kHz, polarization 0..3, is_id or -1). List is read again
    only when the file has changed (size, date), so a bouquet rebuild in the main thread does not traverse it
    every time. Missing or corrupted file: empty set."""
    cale4 = cale4 or CALE4
    try:
        st = os.stat(cale4)
    except OSError:
        _PRINSE.clear()
        return set()
    semn = (cale4, st.st_size, getattr(st, 'st_mtime', 0))
    if _PRINSE.get('semn') == semn:
        return _PRINSE['tp']
    rez = set()
    t2mi = {}
    satelit = {}
    text = _citeste_transpondere(cale4)
    if text:
        randuri = text.replace('\r', '').split('\n')
        if randuri and randuri[0].strip() == 'eDVB services /4/' and len(randuri) > 1 and randuri[1] == 'transponders':
            i = 2
            while i + 1 < len(randuri) and randuri[i] != 'end':
                cheie, linie = randuri[i], randuri[i + 1]
                i += 3
                parti_cheie = cheie.split(':')
                if not linie.startswith('\ts ') or len(parti_cheie) < 3:
                    continue
                try:
                    if int(parti_cheie[2], 16) == ONID:
                        continue
                    c = linie[3:].split(':')
                    poz = int(c[4])
                    is_id = int(c[11]) if len(c) > 11 else -1
                    acord = (poz + 3600 if poz < 0 else poz, int(c[0]), int(c[2]), is_id)
                    rez.add(acord)
                    # T2-MI written by other images (after pls_mode: t2mi_plp_id:t2mi_pid, as in hdsmultistream.h).
                    plp = int(c[14]) if len(c) > 14 else -1
                    if plp == -1:
                        satelit[tuple(int(x, 16) for x in parti_cheie[:3])] = acord
                    if 0 <= plp <= 255:
                        pid_t2 = int(c[15]) if len(c) > 15 else 4096
                        t2mi[tuple(int(x, 16) for x in parti_cheie[:3])] = {
                            'poz': poz + 3600 if poz < 0 else poz, 'khz': int(c[0]), 'pol': int(c[2]), 'is_id': is_id,
                            'plp': plp, 'pid': pid_t2 if 0 < pid_t2 < 0x1FFF else 4096,
                            # rest of the tuning (foreign.feed_din_t2mi turns them into a feed when our list does not have
                            # it): sr:pol:fec:position:inversion:flags:system:modulation:rolloff:pilot:is_id:pls_code:pls_mode
                            'sr': int(c[1]), 'fec': int(c[3]) if len(c) > 3 else 0,
                            'sistem': int(c[7]) if len(c) > 7 else 0, 'modulatie': int(c[8]) if len(c) > 8 else 0,
                            'rolloff': int(c[9]) if len(c) > 9 else 0, 'pls_cod': int(c[12]) if len(c) > 12 else 0,
                            'pls_mod': int(c[13]) if len(c) > 13 else 0}
                except (ValueError, IndexError):
                    continue
    _PRINSE.update(semn=semn, tp=rez, t2mi=t2mi, satelit=satelit)
    return rez


def acord_satelit(cheie):
    """Cached DVB-S tuning without explicit PLP, keyed by namespace, TSID and ONID."""
    return _PRINSE.get('satelit', {}).get(cheie)


def transpondere_t2mi(cale4=None, doar_din_memorie=False):
    """Transponders with T2-MI written by other image lists (t2mi_plp_id:t2mi_pid fields in lamedb, which
    our kernel does not use): {(ns, tsid, onid): {pos, khz, pol, is_id, plp, pid}}. Same read and same memory
    as transpondere_receptor (lamedb is only re-read when changed). doar_din_memorie: without any disk
    read (from a thread other than the main one); {} if not read yet."""
    if not doar_din_memorie:
        transpondere_receptor(cale4)
    return _PRINSE.get('t2mi') or {}


def refs_ale_noastre4(text, furnizor=FURNIZOR, toate=False):
    """References of our services (after provider) from a lamedb (4); all=True: of all services. A file
    that is not understood: empty set."""
    try:
        _antet, _tp, sv, _coada = desparte4(text)
    except Stricat:
        return set()
    rez = set()
    furnizori = _furnizorii(furnizor)
    for b in sv:
        if not toate and not _al_nostru_furnizor(b[2], furnizori):
            continue
        parti = b[0].split(':')
        try:
            sid, ns, tsid, onid = (int(parti[k], 16) for k in range(4))
            tip = int(parti[4])
        except (ValueError, IndexError):
            continue
        rez.add('1:0:%X:%X:%X:%X:%X:0:0:0:' % (tip, sid, tsid, onid, ns))
    return rez


def reincarca_servicii():
    """enigma2 re-reads lamedb. Only from the main thread (the write above can be in the background). Our carriers are first
    removed from memory (_to_remove), so that the reload takes them as they are now in the file."""
    try:
        from enigma import eDVBDB, eServiceReference
        db = eDVBDB.getInstance()
        scoate = getattr(db, 'removeService', None)      # missing in the test simulator
        while _de_scos:
            ref = _de_scos.pop()
            if scoate is None:
                continue
            try:
                scoate(eServiceReference(ref))
            except Exception:
                jurnal.eroare('lamedb', 'scoaterea din memorie a %s' % ref)
        db.reloadServicelist()
    except Exception:
        jurnal.eroare('lamedb', 'reloadServicelist')
