# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Link with HDSatelit skin: /tmp/hdsatelit/receptie.json. Made by hdsatelit.com.

Format is the one from the plugin -> skin convention (receptor\\skin\\cercetare\\tipuri-receptie-si-dab.md,
section 8): short keys, carrier numbers with same enums and units as enigma2 transponder dictionary
(frequency in kHz, polarization 0..3, fec_inner, modulation, system, is_id, pls_mode, pls_code). Skin uses
it only if it is newer than 15 s and `sref_redat` is the played service.
Atomic write (.tmp file in same directory, then move), at most once every 2 s, only while one of our services is
playing; on stop the file is deleted. /tmp is in RAM. No dB (board gives a relative value: quality in percent).

Signal of the tuner holding the carrier (played service is a local stream, without its own tuner: enigma2 gives 0 for
everything): in `purtator`, when read, `semnal` and `calitate` in percent, `prins` (lock), `ber` and `tuner` (slot, 0 =
A). Missing when reading has not arrived yet; skin then says it has no data, not "no signal".
"""
import json
import os

from . import compat, tuner

CALE = '/tmp/hdsatelit/receptie.json'
PAS_S = 2.0
VERSIUNE = 1

TRANSPORT = {'edi': 'MPE/UDP/EDI', 'ts2na': 'ETI-NA in TS', 'ts2na12': 'ETI-NA in TS', 'tsniv2ni': 'ETI-NI in TS',
             't2mi': 'T2-MI'}


def _int(v):
    try:
        if compat.e_text(v) and v.lower().startswith('0x'):     # and unicode from JSON on 2.7
            return int(v, 16)
        return int(v)
    except (TypeError, ValueError):
        return None


def _procent(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return max(0, min(100, int(v)))


def campuri_semnal(semnal, slot=None):
    """Tuner reading (tuner.citeste_semnal) -> carrier signal fields. Only what was read."""
    rez = {}
    semnal = semnal or {}
    for cheie, din in (('semnal', 'semnal_la_suta'), ('calitate', 'calitate_la_suta')):
        p = _procent(semnal.get(din))
        if p is not None:
            rez[cheie] = p
    if isinstance(semnal.get('lock'), bool):
        rez['prins'] = semnal['lock']
    ber = semnal.get('ber')
    if isinstance(ber, int) and not isinstance(ber, bool) and ber >= 0:
        rez['ber'] = ber
    if rez and isinstance(slot, int) and not isinstance(slot, bool) and 0 <= slot <= 25:
        rez['tuner'] = slot
    return rez


def compune(tip_plugin, sref, feed, tp, sid=None, post=None, releu=None, semnal=None, ref_purtator=None, acum=0,
            slot=None):
    """Dictionary for skin. Pure function. `slot`: tuner holding the carrier (0 = A)."""
    feed = feed or {}
    releu = releu or {}
    p = tuner.parametri(tp or {})
    purtator = {
        'sref': ref_purtator,
        'orbital_position': p['orbital_position'],
        'frequency': p['frequency'],
        'polarization': p['polarisation'],
        'symbol_rate': p['symbol_rate'],
        'system': p['system'],
        'modulation': p['modulation'],
        'fec_inner': p['fec'],
        'is_id': p['is_id'],
        'pls_mode': p['pls_mode'],
        'pls_code': p['pls_code'],
        'pid': _int(feed.get('pid')),
    }
    purtator.update(campuri_semnal(semnal, slot))
    rez ={'v': VERSIUNE, 'sref_redat': sref, 'purtator': purtator, 'actualizat': int(acum)}
    fel = str(feed.get('fel') or '')
    if tip_plugin == 'dab':
        post = post or {}
        dabplus = str(post.get('fel') or 'dab+').lower() in ('dab+', 'dabplus')
        rez['tip'] = 'DAB+' if dabplus else 'DAB'
        rez['sursa'] = 'HDSatelit DAB'
        transport = TRANSPORT.get(fel, fel)
        if fel == 'edi' and feed.get('ip'):
            transport = '%s %s:%s' % (transport, feed.get('ip'), feed.get('port'))
        dab = {'ansamblu': releu.get('ansamblu') or feed.get('nume'), 'eid': feed.get('ansamblu'),
               'sid': '%04X' % sid if isinstance(sid, int) and sid > 0 else None, 'post': post.get('nume'),
               'codec': 'HE-AAC' if dabplus else 'MPEG Audio Layer II', 'kbit': _int(post.get('kbit')),
               'transport': transport}
        rez['dab'] = dict((k, v) for k, v in dab.items() if v not in (None, ''))
    else:
        rez['tip'] = 'T2-MI'
        rez['sursa'] = 'HDSatelit T2-MI'
        rez['t2'] = {'plp_id': _int(feed.get('plp')), 't2mi_pid': _int(feed.get('pid'))}
        if fel == 'abertis':
            # channel bar writes "DVB-T" and the PID (Components/Converter/HdsInfo._t2_name), not "DVB-T2" and the PLP
            rez['t2']['fel'] = 'abertis'
    return rez


def scrie(date, cale=None):
    cale = cale or CALE
    director = os.path.dirname(cale)
    if not os.path.isdir(director):
        os.makedirs(director)
    tmp = cale + '.tmp'
    with open(tmp, 'w') as f:
        f.write(json.dumps(date, sort_keys=True))
    compat.inlocuieste(tmp, cale)


def sterge(cale=None):
    try:
        os.remove(cale or CALE)
    except OSError:
        pass
