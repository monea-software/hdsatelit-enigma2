# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""DAB+ and DVB-T2 satellite channels from lists made in other images (brought via FTP or from a PC list editor): their
references point to the image mechanism they come from, so they would remain mute or black on ours. On zap, pornire.py recognizes
them here and plays them through our relay (127.0.0.1:8898 DAB, 8889 T2), same station; the user's list is not
touched. Made by hdsatelit.com.

Recognized formats (from public lists):
  Native DAB+ (type 4115): 4115:0:<parent type>:<parent SID>:<TSID>:<ONID>:<NS>:<PID>:<DAB SID>:<ensemble>:
                            dab%3a//<ts2na|ts2na12|tsniv2ni|ip%3aport>:<name> (fields in hex) DAB+
  via dabstreamer: 4097:0:2:...:http%3a//<host>%3a5237/<tool>/<parent ref>/<pid>[/<offset>] [/<ip>/<port>]/<DAB
                            SID>:<name> (PID and offset decimal, SID 0x...) DVB-T2 via decapsulator:
  1:0:<type>:<SID>:<TSID>:<ONID>:0:0:0:0:http%3a//<0.0.0.0|localhost|127.0.0.1>%3a9999/<path>:<name> (except for /abertis/pidN,
                            handled by abertis.py): the program is searched by SID/TSID/ONID in the learned
                            stations of our feeds. Lists without the real multiplex ids
                            (TSID 0x3157 + ONID = T2-MI PID, or TSID = MHz + ONID = orbital position) are matched
                            by PID, frequency in the path, position and SID. The DAB feed is chosen by position
(NS >> 16), PID and type (for EDI also address, port); if multiple, the one with the same parent SID. Everything without
disk and without enigma2 (the list and learned stations are provided by the caller), except for
driver_decapsuleaza_t2mi and T2-MI tuners (tunere_t2mi, tunere_satelit, tunere_amestecate), which look once in
/proc. Works on Python 3 and 2.7.
"""
import re

PORT_DABSTREAMER = 5237
_GAZDE = r'(?:127\.0\.0\.1|localhost|0\.0\.0\.0)'
_DECAPSULATOR = re.compile(r'^https?://' + _GAZDE + r':9999/(.+)$', re.I)
_DABSTREAMER = re.compile(r'^https?://[^/:]+:%d/(.+)$' % PORT_DABSTREAMER, re.I)


def adresa_decapsulator(text):
    """Localhost explicitly requested by URL 9999, without disk or network."""
    parti = str(text or '').split(':')
    if len(parti) < 11:
        return None
    m = re.match(r'^https?://(0\.0\.0\.0|localhost|127\.0\.0\.[12]):9999/', _fara_cod(parti[10]), re.I)
    return m.group(1).lower() if m else None


def decapsulator_local(text, radacina='/'):
    """The explicit 9999 URL remains the user's as long as there is a listener on its address.

    We only read the kernel TCP table, without HTTP connection or settings.
    We do not assume an open port proves the identity of any feed.
    """
    import os
    gazda = adresa_decapsulator(text)
    if not gazda:
        return False
    adresa = '0200007F' if gazda == '127.0.0.2' else '0100007F'
    try:
        with open(os.path.join(radacina, 'proc/net/tcp')) as f:
            for rand in f:
                c = rand.split()
                if len(c) > 3 and c[3] == '0A':
                    ip, _, port = c[1].partition(':')
                    if port.upper() == '270F' and ip.upper() in ('00000000', adresa):
                        return True
    except (IOError, OSError):
        pass
    return False


def _int16(v):
    try:
        return int(v, 16)
    except (TypeError, ValueError):
        return None


def _fara_cod(text):
    return text.replace('%3A', ':').replace('%3a', ':').replace('%2F', '/').replace('%2f', '/')


# ---------------------------------------------------------------- DAB+
def _feed_dab(lista, poz, pid, fel, ip=None, port=None, sid_parinte=None):
    """-> the DAB feed from the list (position, PID, type and, for EDI, address and port), or None."""
    gasite = []
    for tp in (lista or {}).get('transpondere', []):
        try:
            if int(tp.get('pozitie')) != poz:
                continue
        except (TypeError, ValueError):
            continue
        for f in tp.get('feeduri', []):
            if f.get('tip') != 'dab' or f.get('pid') != pid or str(f.get('fel') or '') != fel:
                continue
            if fel == 'edi' and (str(f.get('ip') or '') != ip or f.get('port') != port):
                continue
            gasite.append(f)
    if not gasite:
        return None
    if sid_parinte is not None:
        for f in gasite:
            if f.get('sid_parinte') == sid_parinte:
                return f
    return gasite[0]


def dab_din_ref(text, lista):
    """Reference of a DAB+ station from another image -> (feed, DAB SID) from our list, or None."""
    parti = str(text or '').split(':')
    if len(parti) < 11:
        return None
    if parti[0] == '4115':
        cale = _fara_cod(parti[10])
        if not cale.startswith('dab//') and not cale.startswith('dab://'):
            # URL field is "dab%3a//...": after decoding "dab://..."; ":" from the EDI address was split into fields
            return None
        tinta = cale.split('//', 1)[1]
        if len(parti) > 11 and re.match(r'^\d+$', parti[11] or '') and re.match(r'^[\d.]+$', tinta):
            tinta = tinta + ':' + parti[11]           # "dab%3a//239.1.2.3:2048" written without code at port
        valori = [_int16(parti[k]) for k in range(2, 10)]
        if None in valori:
            return None
        _tip, sid_par, _tsid, _onid, ns, pid, sid, _ansamblu = valori
        poz = (ns >> 16) & 0xFFFF
        if tinta in ('ts2na', 'ts2na12', 'tsniv2ni'):
            feed = _feed_dab(lista, poz, pid, tinta, sid_parinte=sid_par)
        else:
            m = re.match(r'^([\d.]+):(\d+)$', tinta)
            if not m:
                return None
            feed = _feed_dab(lista, poz, pid, 'edi', m.group(1), int(m.group(2)), sid_par)
        return (feed, sid) if feed is not None and sid else None
    url = _fara_cod(':'.join(parti[10:]))
    m = _DABSTREAMER.match(url)
    if not m:
        return None
    # parent ref with ":" in it: 1:0:1:1:FA:C8:DDE0000:0:0:0 (10 fields), then parameters separated by "/"
    rest = m.group(1)
    unealta, _, rest = rest.partition('/')
    bucati = rest.split('/')
    sref = bucati[0].split(':') if bucati else []
    if len(sref) < 7:
        return None
    sid_par, ns = _int16(sref[3]), _int16(sref[6])
    if ns is None:
        return None
    poz = (ns >> 16) & 0xFFFF
    param = bucati[1:]
    # station name can follow after the last parameter ("0x5201:Rai Radio1")
    if param:
        param[-1] = param[-1].split(':', 1)[0]
    try:
        if unealta == 'tsniv2ni' and len(param) == 2:
            pid, sid, fel = int(param[0]), int(param[1], 16), 'tsniv2ni'
            feed = _feed_dab(lista, poz, pid, fel, sid_parinte=sid_par)
        elif unealta in ('ts2na', 'ts2ni') and len(param) == 3:
            pid, offset, sid = int(param[0]), int(param[1]), int(param[2], 16)
            fel = 'ts2na12' if offset == 12 else 'ts2na'
            feed = _feed_dab(lista, poz, pid, fel, sid_parinte=sid_par)
        elif unealta == 'fedi2eti' and len(param) == 4:
            pid, sid = int(param[0]), int(param[3], 16)
            feed = _feed_dab(lista, poz, pid, 'edi', param[1], int(param[2]), sid_par)
        else:
            return None
    except ValueError:
        return None
    return (feed, sid) if feed is not None and sid else None


# ---------------------------------------------------------------- DVB-T2 via decapsulator
def t2_din_ref(text, lista, servicii):
    """Reference of a DVB-T2 program from a list made for a decapsulator (port 9999, path other than /abertis/)
    -> (feed, {'sid', 'tsid', 'onid', 'type', 'name'}), if the program (SID, TSID, ONID) is among the learned stations
    of a T2 feed in the list. services: {feed id: [{'sid', 'tsid', 'onid', ...}]} (learned on receiver, then those
    from stb). None otherwise. Without
    an exact match, the forms that do not carry the real multiplex ids (TSID 0x3157 + ONID = T2-MI PID, or TSID
    = MHz + ONID = orbital position) are matched by PID / frequency / position and SID (_t2_dupa_forma)."""
    if decapsulator_local(text):
        return None
    parti = str(text or '').split(':')
    if len(parti) < 11 or parti[0] not in ('1', '4097', '5001', '5002'):
        return None
    url = _fara_cod(parti[10])
    m = _DECAPSULATOR.match(url)
    if not m or m.group(1).lower().startswith('abertis/'):
        return None
    valori = [_int16(parti[k]) for k in range(2, 6)]
    if None in valori:
        return None
    tip, sid, tsid, onid = valori
    if not sid:
        return None
    nume = ':'.join(parti[11:])
    feeduri = _t2_cu_identitate(_feeduri_t2(lista, servicii), m.group(1), _int16(parti[6]),
                              onid if tsid == TSID_DECAPSULATOR else None)
    # 1. exact SID/TSID/ONID among the learned programs (receiver, then stb), then those shipped in the list
    exacte = []
    for f, _tp, posturi in feeduri:
        for s in posturi:
            if _ids(s) == (sid, tsid, onid):
                exacte.append(f)
                break
    if exacte:
        if len(exacte) != 1:
            return None
        return exacte[0], {'sid': sid, 'tsid': tsid, 'onid': onid, 'tip': tip or 1, 'nume': nume}
    # 2. lists built for other decapsulators do not carry the real TSID/ONID of the T2 multiplex:
    #    TSID 0x3157 + ONID = T2-MI PID (ciefp form), the frequency often in the path (krrt/12285krrt801);
    #    TSID = frequency in MHz + ONID = orbital position (krrt/12285krrt800 as 1:0:1:3:2FFD:EB:...).
    x = _t2_dupa_forma(feeduri, m.group(1), sid, tsid, onid, nume)
    if x is None:
        return None
    f, s = x
    return f, {'sid': sid, 'tsid': s[0], 'onid': s[1], 'tip': tip or s[2] or 1, 'nume': nume}


TSID_DECAPSULATOR = 0x3157
_MHZ_IN_CALE = re.compile(r'(?<!\d)(\d{4,5})(?!\d)')


def _t2_cu_identitate(feeduri, cale, ns=None, pid_hint=None):
    """Explicit constraints in URL/reference precede SID and name."""
    cale_frecventa = re.sub(r'(?:mis|plp|pid)[_-]?\d+', '', cale, flags=re.I)
    frecvente = [int(x) for x in _MHZ_IN_CALE.findall(cale_frecventa)
                 if int(x) != pid_hint and (10698 <= int(x) <= 12752 or 3398 <= int(x) <= 4202)]
    campuri = {}
    for cheie in ('mis', 'plp', 'pid'):
        valori = set(int(x) for x in re.findall(cheie + r'[_-]?(\d+)(?!\d)', cale, re.I))
        if len(valori) > 1:
            return []
        if valori:
            campuri[cheie] = valori.pop()
    poz = (ns >> 16) & 0xFFFF if ns and 0 < (ns >> 16) < 3600 else None
    rez = []
    for f, tp, posturi in feeduri:
        try:
            if poz is not None and int(tp.get('pozitie')) != poz:
                continue
            if frecvente and not any(_aproape(tp, mhz) for mhz in frecvente):
                continue
            if 'mis' in campuri and _int_sau(tp.get('is_id')) != campuri['mis']:
                continue
            if 'plp' in campuri and int(f.get('plp') or 0) != campuri['plp']:
                continue
            if 'pid' in campuri and _int_sau(f.get('pid')) != campuri['pid']:
                continue
        except (TypeError, ValueError):
            continue
        rez.append((f, tp, posturi))
    return rez


def _ids(s):
    try:
        return int(s.get('sid')), int(s.get('tsid')), int(s.get('onid'))
    except (TypeError, ValueError, AttributeError):
        return None


def _feeduri_t2(lista, servicii):
    """[(feed, transponder, programs)] for every T2 feed of the list, in list order. programs: learned on the receiver
    or published on stb (servicii, keyed by feed id; a list or {'servicii': [...]}) if any, else the feed's own
    'programe'."""
    from .buchete import _curata_id
    invatate = {}
    for feed_id, posturi in (servicii or {}).items():
        if isinstance(posturi, dict):
            posturi = posturi.get('servicii')
        if isinstance(posturi, list) and posturi:
            invatate[_curata_id(feed_id)] = posturi
    rez = []
    for tp in (lista or {}).get('transpondere', []):
        for f in tp.get('feeduri', []):
            if f.get('tip') != 't2':
                continue
            posturi = invatate.get(_curata_id(f.get('id')))
            if posturi is None:
                posturi = f.get('programe') if isinstance(f.get('programe'), list) else []
            rez.append((f, tp, [s for s in posturi if isinstance(s, dict)]))
    return rez


def _cheie_nume(text):
    """Channel name reduced to lower-case letters and digits (unicode), for comparing names between lists."""
    if isinstance(text, bytes):
        text = text.decode('utf-8', 'ignore')
    text = text.replace('%20', ' ')
    return u''.join(ch for ch in text.lower() if ch.isalnum())


def _mhz(tp):
    try:
        return int(tp.get('frecventa')) / 1000.0
    except (TypeError, ValueError):
        return None


def _aproape(tp, mhz):
    f = _mhz(tp)
    return f is not None and abs(f - mhz) <= 2


def _t2_dupa_forma(feeduri, cale, sid, tsid, onid, nume):
    """Second pass of t2_din_ref for the decapsulator forms without the real multiplex ids. -> (feed, (tsid, onid,
    tip)) or None.
    Candidates: T2-MI feeds with PID == ONID (TSID 0x3157) and, if the path holds a frequency (4-5 digits, MHz), on
    that frequency +-2 MHz; or, for TSID = MHz and ONID = position, the T2-MI feeds of that transponder.
    Then the SID: a feed whose known programs have the SID with the same name (or no name on one side) wins (first
    in list order); a feed that has the SID under another name is a different multiplex and drops out; otherwise a
    single remaining candidate is taken (programs not learned yet, e.g. an encrypted multiplex)."""
    t2mi = [(f, tp, p) for f, tp, p in feeduri if str(f.get('fel') or '') == 't2mi']
    pid_onid = tsid == TSID_DECAPSULATOR and 0 < onid < 0x1FFF
    # C band 3400-4200 and Ku band 10700-12750 MHz; a number equal to the PID (krrt_4097) is the PID, not a frequency
    frecventa = lambda v: (3398 <= v <= 4202 or 10698 <= v <= 12752) and not (pid_onid and v == onid)
    frecvente = [int(x) for x in _MHZ_IN_CALE.findall(cale) if frecventa(int(x))]
    cand = []
    if pid_onid:
        cand = [c for c in t2mi if c[0].get('pid') == onid]
        if frecvente:
            cand = [c for c in cand if any(_aproape(c[1], mhz) for mhz in frecvente)]
    elif 2000 <= tsid <= 13000 and 0 < onid < 3600:
        for c in t2mi:
            try:
                if int(c[1].get('pozitie')) == onid and _aproape(c[1], tsid):
                    cand.append(c)
            except (TypeError, ValueError):
                continue
    if not cand:
        return None
    cheie = _cheie_nume(nume)
    potrivite, fara_nume, ramase = [], [], []
    for f, tp, posturi in cand:
        cu_sid = [s for s in posturi if _ids(s) is not None and _ids(s)[0] == sid]
        if not cu_sid:
            ramase.append((f, posturi))
            continue
        s = cu_sid[0]
        al_lor = _cheie_nume(s.get('nume') or '')
        if cheie and al_lor and cheie != al_lor:
            continue
        if cheie and al_lor:
            potrivite.append((f, s))
        elif pid_onid:
            fara_nume.append((f, s))
        else:
            # MHz/position form: no PID, and two multiplexes of one transponder can share SIDs; without a name the
            # SID proves nothing
            ramase.append((f, posturi))
    bune = potrivite + fara_nume
    if len(bune) > 1:
        return None
    for f, s in bune:
        return f, (int(s.get('tsid')), int(s.get('onid')), _int_sau(s.get('tip')))
    if len(ramase) != 1:
        if len(cand) != 1:
            return None
        # a single candidate that has the SID under another name (the list was written with an older name)
        f, _tp, posturi = cand[0]
        s = [x for x in posturi if _ids(x) is not None and _ids(x)[0] == sid][0]
        return f, (int(s.get('tsid')), int(s.get('onid')), _int_sau(s.get('tip')))
    f, posturi = ramase[0]
    # same multiplex: the TSID/ONID of its other programs; none known -> keep those of the reference (the stream is
    # played by SID, the ids only label the service)
    for s in posturi:
        if _ids(s) is not None:
            return f, (int(s.get('tsid')), int(s.get('onid')), None)
    return f, (tsid, onid, None)


def _int_sau(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def pare_strain(text, tip):
    """Only by text form (no list, no disk; for zaps from another thread): the reference can be a station of
    another image that dab_din_ref (type 'dab') or t2_din_ref (type 't2') recognizes."""
    parti = str(text or '').split(':')
    if len(parti) < 11:
        return False
    if tip == 'dab':
        if parti[0] == '4115':
            return _fara_cod(parti[10]).startswith('dab://')
        return _DABSTREAMER.match(_fara_cod(':'.join(parti[10:]))) is not None
    m = _DECAPSULATOR.match(_fara_cod(parti[10]))
    return m is not None and not m.group(1).lower().startswith('abertis/')


# ---------------------------------------------------------------- DVB-T2 via satellite with T2-MI on transponder
# Drivers that decapsulate T2-MI in the board (HiSilicon: SF8008 and family) have /proc/stb/frontend/N/t2mi; enigma2 sends
# them the PID and PLP upon tuning (lib/dvb/frontend.cpp, DTV_ISDBT_SB_SEGMENT_IDX), so there a channel with T2-MI on
# transponder works directly. On others (Broadcom: Vu+, ...) the driver ignores the field and it would remain a black screen: the
# zap goes through our relay, and if the feed is missing from our list it makes it feed_din_t2mi from lamedb.
T2MI_DRIVER = 'proc/stb/frontend/*/t2mi'
_DRIVER_T2MI = {}
_FEC = {1: '1/2', 2: '2/3', 3: '3/4', 4: '5/6', 5: '7/8', 6: '8/9', 7: '3/5', 8: '4/5', 9: '9/10'}
_MODULATIE = {1: 'QPSK', 2: '8PSK', 3: 'QAM16', 4: '16APSK', 5: '32APSK'}
_ROLLOFF = {0: '0.35', 1: '0.25', 2: '0.20'}
_PLS_MOD = {0: 'root', 1: 'gold', 2: 'combo'}


def driver_decapsuleaza_t2mi(radacina='/'):
    """True if a receiver tuner decapsulates T2-MI in the driver (/proc/stb/frontend/N/t2mi exists; NimManager isT2MI
    in OE-Alliance). Read once and remembered (procfs does not change while enigma2 runs), so it can be called from another
    thread after the first call."""
    if radacina not in _DRIVER_T2MI:
        import glob
        import os
        _DRIVER_T2MI[radacina] = bool(glob.glob(os.path.join(radacina or '/', T2MI_DRIVER)))
    return _DRIVER_T2MI[radacina]


# Receivers with mixed tuners (one with T2-MI in driver, another without: a USB tuner or other type next to HiSilicon
# ones): a channel with T2-MI on transponder works directly only on the T2-MI tuner. lib/dvb/frontend.cpp
# (isCompatibleWith, lib/dvb/hdst2mi.h) does not give the T2-MI transponder to the tuner without T2-MI when the receiver also
# has one with T2-MI, so enigma2 starts it directly only if the T2-MI tuner is free and catches the satellite; otherwise
# pornire.py routes it through our relay, which works on any tuner. The index N in /proc/stb/frontend/N is the DVB frontend
# (Frontend_Device from /proc/bus/nim_sockets), as in frontend.cpp (m_dvbid).
NIM_SOCKETS = 'proc/bus/nim_sockets'
_TUNERE_T2MI = {}
_TUNERE_SAT = {}


def tunere_t2mi(radacina='/'):
    """Frontends whose driver decapsulates T2-MI (/proc/stb/frontend/N/t2mi): frozenset of N. Read once and remembered,
    like driver_decapsuleaza_t2mi (procfs, can be called from another thread)."""
    if radacina not in _TUNERE_T2MI:
        import glob
        import os
        rez = set()
        for cale in glob.glob(os.path.join(radacina or '/', T2MI_DRIVER)):
            n = os.path.basename(os.path.dirname(cale))
            if n.isdigit():
                rez.add(int(n))
        _TUNERE_T2MI[radacina] = frozenset(rez)
    return _TUNERE_T2MI[radacina]


def citeste_tunere_satelit(text):
    """Text from /proc/bus/nim_sockets -> frozenset with satellite tuner frontends (Type or a DVB-S* Mode;
    frontend from Frontend_Device, otherwise socket number). Pure function."""
    socluri, curent = {}, None
    for rand in (text or '').splitlines():
        rand = rand.strip()
        if rand.startswith('NIM Socket'):
            try:
                curent = int(rand.split(' ')[2].rstrip(':'))
            except (IndexError, ValueError):
                curent = None
                continue
            socluri[curent] = {'fe': curent, 'sat': False}
        elif curent is None:
            continue
        elif rand.startswith('Frontend_Device:'):
            try:
                socluri[curent]['fe'] = int(rand[len('Frontend_Device:'):].strip())
            except ValueError:
                pass
        elif rand.startswith('Type:') or (rand.startswith('Mode') and ':' in rand):
            if rand.split(':', 1)[1].strip().upper().startswith('DVB-S'):
                socluri[curent]['sat'] = True
    return frozenset(s['fe'] for s in socluri.values() if s['sat'])


def tunere_satelit(radacina='/'):
    """Satellite tuner frontends, from /proc/bus/nim_sockets (remembered); file missing: frozenset()."""
    if radacina not in _TUNERE_SAT:
        import os
        try:
            with open(os.path.join(radacina or '/', NIM_SOCKETS)) as f:
                text = f.read()
        except (IOError, OSError):
            text = ''
        _TUNERE_SAT[radacina] = citeste_tunere_satelit(text)
    return _TUNERE_SAT[radacina]


def tunere_amestecate(radacina='/'):
    """True if the receiver has both satellite tuners with T2-MI in driver and satellite tuners without. Without
    /proc/bus/nim_sockets, tuners from /proc/stb/frontend/N are counted (those without the t2mi file = no T2-MI)."""
    cu = tunere_t2mi(radacina)
    if not cu:
        return False
    sat = tunere_satelit(radacina)
    if not sat:
        import glob
        import os
        sat = frozenset(int(os.path.basename(c)) for c in glob.glob(os.path.join(radacina or '/', 'proc/stb/frontend/*'))
                        if os.path.basename(c).isdigit())
    return bool(sat - cu)


def _pozitie_text(poz):
    return '%d.%d%s' % ((poz // 10, poz % 10, 'E') if poz <= 1800 else ((3600 - poz) // 10, (3600 - poz) % 10, 'W'))


def feed_din_t2mi(t):
    """T2-MI transponder from lamedb (lamedb.transpondere_t2mi: pos, khz, pol, sr, fec, system, modulation, rolloff,
    is_id, pls_code, pls_mod, pid, plp) -> (transponder, feed) in list format (like a manually added feed), for a channel
    from another image's list whose feed is not in our list. Pure function. None if data is insufficient."""
    try:
        poz, khz, pol, sr = int(t['poz']), int(t['khz']), 'HVLR'[int(t['pol']) & 3], int(t['sr'])
        pid, plp, is_id = int(t['pid']), int(t['plp']), int(t.get('is_id', -1))
        pls_cod, pls_mod = int(t.get('pls_cod') or 0), int(t.get('pls_mod') or 0)
    except (KeyError, TypeError, ValueError):
        return None
    if not (0 <= poz < 3600 and khz > 0 and sr > 0 and 0 < pid < 0x1FFF and 0 <= plp <= 255):
        return None
    mis = 0 <= is_id <= 255
    tp = {'id': 'lista_%d_%d%s%s' % (poz, khz // 1000, pol.lower(), '_mis%d' % is_id if mis else ''),
          'pozitie': poz, 'frecventa': khz, 'pol': pol, 'sr': sr,
          'sistem': 'DVB-S2' if int(t.get('sistem') or 0) else 'DVB-S',
          'modulatie': _MODULATIE.get(int(t.get('modulatie') or 0), 'AUTO'),
          'fec': _FEC.get(int(t.get('fec') or 0), 'auto'),
          'rolloff': _ROLLOFF.get(int(t.get('rolloff') or 0), '0.35'),
          'is_id': is_id if mis else None,
          'pls_cod': pls_cod if mis or pls_cod else None,
          'pls_mod': _PLS_MOD.get(pls_mod, 'root') if mis or pls_cod else None}
    fid = '%s_%d_plp%d' % (tp['id'], pid, plp)
    feed = {'id': fid, 'tip': 't2', 'fel': 't2mi', 'pid': pid, 'plp': plp,
            'nume': '%s %d %s PID %d PLP %d' % (_pozitie_text(poz), khz // 1000, pol, pid, plp)}
    return tp, feed
