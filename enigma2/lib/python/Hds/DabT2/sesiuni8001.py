# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Sessions opened by plugins on port 8001 and driver vmalloc memory. Made by hdsatelit.com.

PROVEN on Amiko Viper 4K V20 (HiSilicon): each session on port 8001 leaves a 4 MB vmalloc
zone in the driver (in /proc/vmallocinfo, size 4194304; 4198400 = 4 MB + guard page on other kernels) which is never released. After ~45
sessions the video decoder and recording do not start until the receiver is fully rebooted.

Counter (text file in /tmp, so it clears on receiver reboot):
    /tmp/hds-8001-sesiuni one line per session: "<uptime_s> <epoch_s> <who>\\n", added with O_APPEND
Written by DAB relay (ETI via 8001, from Python) and t2mi_decap (C, -c option), in the same format. A line with
uptime greater than current uptime is from before a reboot and is not
    counted. /tmp/hds-8001-baza number of 4 MB zones seen before the first plugin session (JSON)

Vmalloc reader counts entries with one of the MARIMI_ZONA sizes (on Viper 4K V20 lost zones have 4194304 bytes, measured 24 -> 29 after 5 sessions; 4198400 counts only a fixed zone, which does not grow); if /proc/vmallocinfo cannot be read only the counter remains. Standard
library only; works with Python 2.7 and 3.x. Does not raise exceptions."""
import json
import os
import time

CONTOR = '/tmp/hds-8001-sesiuni'
BAZA = '/tmp/hds-8001-baza'
VMALLOCINFO = '/proc/vmallocinfo'
MEMINFO = '/proc/meminfo'
UPTIME = '/proc/uptime'
MARIME_ZONA = 4194304             # 4 MB, zone leaked per session (measured on receiver).
MARIMI_ZONA = (MARIME_ZONA, MARIME_ZONA + 4096)   # and the variant with guard page, on other kernels.
CONTOR_MAX = 256 * 1024           # the counter does not grow indefinitely (256 KB = thousands of sessions).
TOLERANTA_UPTIME_S = 5

PRAG_SESIUNI = 30                 # leaked zones (or counted sessions) from which the receiver must be rebooted.
PRAG_LIBER_KB = 64 * 1024         # vmalloc free below this: video decoder requests ~17 MB in one chunk.
# The vmalloc free threshold is measured ONLY on HiSilicon, where the video decoder takes its memory from vmalloc. On Broadcom
# and Dreambox (DM900/DM920) the decoder has its own memory, and vmalloc is almost full from startup by the board's mapped
# zones (VmallocTotal 761856 KB, used ~696700 KB at rest, so ~65100 KB free): there the threshold always refuses,
# even after reboot, without anything missing. The count of 4 MB leaked zones remains on all boards.
SEMNE_HISILICON = ('proc/hisi', 'proc/msp', 'usr/bin/hihalt', 'usr/lib/hisilicon')


def hisilicon(rad='/'):
    """True on HiSilicon boards (signs in SystemInfo["HiSilicon"] visible in files, plus /proc/msp);
    rad: a test root."""
    for c in SEMNE_HISILICON:
        if os.path.exists(os.path.join(rad, c)):
            return True
    return False


def uptime(cale=UPTIME):
    try:
        with open(cale, 'rb') as f:
            return float(f.read(64).split()[0])
    except (IOError, OSError, ValueError, IndexError):
        return None


def noteaza(cine, cale=CONTOR, cale_uptime=UPTIME, acum=None):
    """A new session on 8001 (200 response with no error in body). -> True if written."""
    try:
        u = uptime(cale_uptime)
        if u is None:
            u = 0.0
        try:
            if os.path.getsize(cale) > CONTOR_MAX:
                return False
        except OSError:
            pass
        # a counter from before a reboot (lower uptime now) is replaced
        ultim = _ultimul_uptime(cale)
        if ultim is not None and ultim > u + TOLERANTA_UPTIME_S:
            try:
                os.remove(cale)
            except OSError:
                pass
            try:
                os.remove(BAZA if cale == CONTOR else cale + '.baza')
            except OSError:
                pass
        linie = ('%d %d %s\n' % (int(u), int(acum if acum is not None else time.time()),
                                 ''.join(c for c in str(cine) if c.isalnum() or c in '_-.')[:32] or '-')).encode('ascii')
        fd = os.open(cale, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, linie)
        finally:
            os.close(fd)
        return True
    except Exception:
        return False


def _ultimul_uptime(cale):
    try:
        with open(cale, 'rb') as f:
            f.seek(0, 2)
            n = f.tell()
            f.seek(max(0, n - 128))
            randuri = f.read().splitlines()
        for r in reversed(randuri):
            p = r.split()
            if p and p[0].isdigit():
                return int(p[0])
    except (IOError, OSError, ValueError):
        pass
    return None


def numar(cale=CONTOR, cale_uptime=UPTIME):
    """8001 sessions opened by plugins since receiver boot."""
    u = uptime(cale_uptime)
    try:
        with open(cale, 'rb') as f:
            date = f.read(CONTOR_MAX + 4096)
    except (IOError, OSError):
        return 0
    n = 0
    for r in date.splitlines():
        p = r.split()
        if len(p) < 2 or not p[0].isdigit():
            continue
        if u is not None and int(p[0]) > u + TOLERANTA_UPTIME_S:
            continue
        n += 1
    return n


def citeste_vmalloc(cale=VMALLOCINFO, cale_meminfo=MEMINFO, marime=MARIMI_ZONA):
    """-> dict {'zone': n, 'folosit_kb', 'total_kb', 'liber_kb', 'gol_max_kb'} or None if it cannot be read.
    zone = entries with exactly `marime` bytes (a number or a list of sizes). gol_max_kb = largest space between zones (estimate)."""
    try:
        with open(cale, 'rb') as f:
            date = f.read(4 * 1024 * 1024)
    except (IOError, OSError):
        return None
    marimi = (marime,) if isinstance(marime, int) else tuple(marime)
    zone = 0
    folosit = 0
    intervale = []
    for r in date.splitlines():
        p = r.split()
        if len(p) < 2:
            continue
        try:
            m = int(p[1])
            a, b = p[0].split(b'-')
            intervale.append((int(a, 16), int(b, 16)))
        except (ValueError, TypeError):
            continue
        folosit += m
        if m in marimi:
            zone += 1
    if not intervale:
        return None
    total_kb = None
    try:
        with open(cale_meminfo, 'rb') as f:
            for r in f.read(16384).splitlines():
                if r.startswith(b'VmallocTotal:'):
                    total_kb = int(r.split()[1])
                    break
    except (IOError, OSError, ValueError, IndexError):
        pass
    intervale.sort()
    gol = 0
    for (a1, b1), (a2, b2) in zip(intervale, intervale[1:]):
        if a2 > b1:
            gol = max(gol, a2 - b1)
    rez = {'zone': zone, 'folosit_kb': folosit // 1024, 'total_kb': total_kb, 'gol_max_kb': gol // 1024}
    rez['liber_kb'] = (total_kb - folosit // 1024) if total_kb else None
    return rez


def baza(zone, sesiuni, cale=BAZA):
    """The 4 MB zones from before the plugins. The first read fixes it: if plugins had already opened sessions, they are subtracted
    from the visible zones."""
    try:
        with open(cale, 'rb') as f:
            d = json.loads(f.read(4096).decode('utf-8'))
        if isinstance(d, dict) and isinstance(d.get('zone'), int):
            return d['zone']
    except (IOError, OSError, ValueError):
        pass
    b = max(0, int(zone) - int(sesiuni))
    try:
        tmp = cale + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(json.dumps({'zone': b, 'sesiuni_la_citire': int(sesiuni), 't': int(time.time())}).encode('utf-8'))
        os.rename(tmp, cale)
    except (IOError, OSError):
        pass
    return b


PROC_TCP = ('/proc/net/tcp', '/proc/net/tcp6')
PORT_8001_HEX = '1F41'
STARE_ASCULTA = '0A'


def conexiuni_8001(cai=PROC_TCP, port_hex=PORT_8001_HEX):
    """Open sockets of the enigma2 stream server (local port 8001), excluding the listener: established
    ones and those enigma2 has not yet closed (CLOSE_WAIT). -> number, or None if unreadable.
    Used when leaving an 8001 channel (small file, no wait; 0.1.4)."""
    n = 0
    citit = False
    for cale in cai:
        try:
            with open(cale, 'rb') as f:
                date = f.read(256 * 1024)
        except (IOError, OSError):
            continue
        citit = True
        for r in date.splitlines()[1:]:
            p = r.split()
            if len(p) < 4:
                continue
            try:
                local = p[1].decode('ascii')
                stare_ = p[3].decode('ascii')
            except (UnicodeDecodeError, AttributeError):
                continue
            if local.rpartition(':')[2].upper() == port_hex and stare_.upper() != STARE_ASCULTA:
                n += 1
    return n if citit else None


def stare(cale=CONTOR, cale_vmalloc=VMALLOCINFO, cale_meminfo=MEMINFO, cale_baza=BAZA, cale_uptime=UPTIME,
          prag_sesiuni=PRAG_SESIUNI, prag_liber_kb=PRAG_LIBER_KB, hisi=None):
    """Everything the watchdog needs. -> dict with 'sessions', 'vmalloc' (or None), 'elapsed', 'trebuie_repornit', 'reason',
    'paza_liber' (free vmalloc threshold applies: only HiSilicon). hisi: None = found from board."""
    s = numar(cale, cale_uptime)
    v = citeste_vmalloc(cale_vmalloc, cale_meminfo)
    if hisi is None:
        hisi = hisilicon()
    rez = {'sesiuni': s, 'vmalloc': v, 'scurse': s, 'trebuie_repornit': False, 'motiv': '', 'paza_liber': bool(hisi)}
    if v is not None:
        b = baza(v['zone'], s, cale_baza)
        rez['baza'] = b
        rez['scurse'] = max(0, v['zone'] - b)
    if rez['scurse'] >= prag_sesiuni:
        rez['trebuie_repornit'] = True
        rez['motiv'] = '%d zone de 4 MB pierdute de driver (%d sesiuni 8001 ale pluginurilor)' % (rez['scurse'], s)
    elif hisi and v is not None and v.get('liber_kb') is not None and v['liber_kb'] < prag_liber_kb:
        rez['trebuie_repornit'] = True
        rez['motiv'] = 'vmalloc liber %d KB (prag %d KB), %d sesiuni 8001' % (v['liber_kb'], prag_liber_kb, s)
    return rez
