# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Distribution streams from 30W (abertis type: a terrestrial multiplex carried whole in a private PID): what the
image does alone so an encrypted stream can be decrypted by the user's access module, with keys set by him. Made
by hdsatelit.com.

1. The carrier from lamedb is the TRUE service of the stream (SID, ns/tsid/onid from satellite), with the PMT read (its
   CA PMT leaves for the access module) and with the data PID remembered (c:18, cDATAPID): the image's 8001 server
   puts into the stream the remembered PIDs as well (lib/service/servicedvbrecord.cpp, adaugaPidTinuteMinte). Writing is
   done by lamedb.py (purtatori_reali); here only the values.
2. User's access module configuration is not touched: the image does not write rules or keys into it. The module
   receives the carrier's CA PMT like any encrypted channel (point 1) and decodes with what the user has set; measured
   on a test receiver: 17 streams decoded without any rule written by us.
3. Others' automations: unpacking is always done by the image, even with another automation installed. Where writes would
   double, the image steps aside on streams they handle (/etc/astra/astra.conf with their blocks, their carriers in lamedb
   with provider ABERTIS): their carrier remains untouched (our relay requests their exact reference), if it remembers
   the data PID; otherwise (a scan replaced it with the scanned service, without data PID: black screen) the image writes
   its carrier over it. Channel addresses from their lists (pid_din_adresa_straina) are played back through our unpacking
   (pornire.Controlor._extensie_zap); their decapsulator is not started by us and, if it is already listening, it is not stopped.
   No messages.

All functions receive the filesystem root (default "/"), so tests work on a fake root. Works
on Python 3 and Python 2.7.
"""
import io
import os
import re

CAID_BISS = 0x2600
# traces of others' automations for these streams (read-only; nothing changes for them): their decapsulator
# configuration file and their carriers in lamedb.
ASTRA_CONF = 'etc/astra/astra.conf'
FURNIZOR_STRAIN = 'ABERTIS'
# PIDs from astra.conf: "scripts/abertis 301" (command), "abertis/pid301" (output), "Abertis PID 301" (name). "abertis 301"
# without "/" at the beginning NO: that's how our carrier names start ("Abertis 801 Asturias TDT (BISS)"), which are not
# from another automation.
_PID_ASTRA = re.compile(r'(?:/abertis\s+|abertis/pid|Abertis PID\s+)(\d{1,4})(?!\d)', re.I)
# channel addresses from other automations' lists: decapsulator output (port 9999) or the form sometimes written
# with 8001 (their input); 127.0.0.1, localhost or 0.0.0.0 (lists that write the address they listen on). The
# form aber<N>_pid<M>plp<P> has two readings: N sequence number and M stream (aber1_pid8008plp0), or N
# stream and M T2-MI PID from its TS (aber8008_pid4096plp0, streams with T2-MI inside); adresa_e_a_fluxului
# tries both.
_ADRESA_STRAINA = re.compile(r'^https?://(?:127\.0\.0\.1|localhost|0\.0\.0\.0)(?::(?:9999|8001))?/abertis/'
                             r'(?:aber(\d{1,4})_)?pid(\d{1,4})(?:plp\d{1,3})?/?$',
                             re.I)


def _cale(radacina, rel):
    return os.path.join(radacina or '/', rel)


def _citeste(cale):
    try:
        with io.open(cale, encoding='utf-8', errors='replace') as f:
            return f.read()
    except (IOError, OSError):
        return None


# ---------------------------------------------------------------- true carrier
def sid_purtator(feed):
    """Carrier service SID: from list (feed['purtator']['sid'] or feed['sid']), otherwise PID + 1000 (that's how carriers
    are numbered on 30W: PID 2050 -> SID 3050, PID 8002 -> SID 1002 is written in the list)."""
    p = feed.get('purtator') or {}
    for v in (p.get('sid'), feed.get('sid')):
        try:
            if v is not None and 0 < int(v) < 0x10000:
                return int(v)
        except (TypeError, ValueError):
            pass
    return (int(feed.get('pid') or 0) + 1000) & 0xFFFF


# ---------------------------------------------------------------- others' automatons
def fluxuri_straine(radacina='/', lamedb_text=None):
    """-> (exista_automat, set of PIDs they handle). PIDs come from astra.conf (their blocks) and from
    their carriers in lamedb (ABERTIS provider, name "Abertis PID n")."""
    exista = False
    pid_uri = set()
    text = _citeste(_cale(radacina, ASTRA_CONF))
    if text is not None:
        exista = True
        pid_uri.update(int(x) for x in _PID_ASTRA.findall(text) if 0 < int(x) < 0x1FFF)
    if lamedb_text is None:
        lamedb_text = _citeste(_cale(radacina, 'etc/enigma2/lamedb')) or ''
    randuri = lamedb_text.split('\n')
    for i in range(1, len(randuri) - 1):
        if randuri[i + 1].startswith('p:%s' % FURNIZOR_STRAIN):
            # "Abertis PID 301" or "Abertis@12631V30000 PID 8002" (frequency, polarization and SR in name).
            m = re.match(r'Abertis(?:@\S*)?\s+PID\s+(\d{1,4})', randuri[i].strip(), re.I)
            if m:
                exista = True
                pid_uri.add(int(m.group(1)))
    return exista, pid_uri


def e_strain(feed, straine):
    """The stream is mentioned by another automation. Their carrier is left untouched only if it remembers the data
    PID (lamedb.purtatori); one without it (scanned service, "DVB-S2 8PSK ...") gives a black screen for them and for us, so
    the image writes its carrier over it, with c:18."""
    _exista, pid_uri = straine
    try:
        return int(feed.get('pid') or -1) in pid_uri
    except (TypeError, ValueError):
        return False


def pid_din_adresa_straina(ref):
    """Reference of a channel from another automation's list for these streams (1:0:<type>:<SID>:<TSID>:<ONID>:...:
    http%3a//localhost%3a9999/abertis/pid<N>:<name>) -> {'pid', 'pid_aber', 'sid', 'tsid', 'onid', 'type',
    'name'} or None. SID, TSID and ONID are of the program in the unpacked multiplex; pid_aber = N from aber<N>_
    (or None)."""
    try:
        parti = str(ref or '').split(':')
        if len(parti) < 11:
            return None
        url = parti[10].replace('%3A', ':').replace('%3a', ':')
        m = _ADRESA_STRAINA.match(url)
        if not m:
            return None
        pid = int(m.group(2))
        if not 0 < pid < 0x1FFF:
            return None
        return {'pid': pid, 'pid_aber': int(m.group(1)) if m.group(1) else None,
                'sid': int(parti[3], 16), 'tsid': int(parti[4], 16), 'onid': int(parti[5], 16),
                'tip': int(parti[2], 16) or 1, 'nume': ':'.join(parti[11:])}
    except (ValueError, IndexError, TypeError):
        return None


def adresa_e_a_fluxului(feed, x):
    """Foreign address x (pid_din_adresa_straina) belongs to the abertis stream in the list: the PID in the address is its own, or
    the address is aber<Its PID>_pid<T2-MI>, and the stream has that very T2-MI inside (t2mi_pid key; like 8008 with 4096)."""
    try:
        pid = int(feed.get('pid') or -1)
        if pid == x['pid']:
            return True
        return x.get('pid_aber') == pid and int(feed.get('t2mi_pid') or -1) == x['pid']
    except (TypeError, ValueError, KeyError, AttributeError):
        return False
