# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Gaseste procesul care tine slotul CI si il opreste numai la alegerea utilizatorului."""
import os
import signal
import threading
import time

_LOCK = threading.Lock()
_CACHE = {}
_RECOVERIES = {}


def identity(pid, proc='/proc'):
    try:
        with open(os.path.join(proc, str(pid), 'stat'), encoding='ascii', errors='replace') as stream:
            return stream.read(4096).rsplit(')', 1)[1].split()[19]
    except (OSError, IndexError):
        return ''


def owners(slot, proc='/proc', dev='/dev'):
    target = os.path.realpath(os.path.join(dev, 'ci%d' % slot))
    result = []
    for name in os.listdir(proc):
        if not name.isdigit() or int(name) <= 1 or int(name) == os.getpid():
            continue
        directory = os.path.join(proc, name)
        try:
            found = any(os.path.realpath(os.path.join(directory, 'fd', fd)) == target
                        for fd in os.listdir(os.path.join(directory, 'fd')))
            if not found:
                continue
            with open(os.path.join(directory, 'comm'), encoding='utf-8', errors='replace') as stream:
                label = stream.read(80).strip()
            stamp = identity(int(name), proc)
            if stamp:
                result.append({'pid': int(name), 'start': stamp, 'name': label})
        except OSError:
            continue
    return sorted(result, key=lambda item: item['pid'])


def _log(slot, rows):
    text = 'CI%d ocupat de %s' % (slot, ', '.join('%s (PID %d)' % (row['name'], row['pid']) for row in rows) or '?')
    try:
        from Components.HdsJurnal import info
        info('ci', 'slot', text)
    except Exception:
        print('[Ci] ' + text)


def query(slot):
    def scan():
        try:
            rows = owners(slot)
            with _LOCK:
                changed = rows != _CACHE.get(slot, {}).get('rows')
            if changed:
                _log(slot, rows)
        except OSError:
            rows = []
        with _LOCK:
            _CACHE[slot] = {'rows': rows, 'ready': True, 'at': time.monotonic(), 'running': False}
    with _LOCK:
        current = _CACHE.setdefault(slot, {'rows': [], 'ready': False, 'at': -60, 'running': False})
        if not current['running'] and time.monotonic() - current['at'] > 5:
            current['running'] = True
            threading.Thread(target=scan, name='HdsCiOcupat', daemon=True).start()
        return {'rows': [dict(row) for row in current['rows']], 'ready': current['ready']}


def stop_owner(slot, pid, stamp, proc='/proc', dev='/dev', kill=os.kill, pause=time.sleep):
    """Identitatea si detinerea se verifica iar, ca un PID refolosit sa nu fie oprit."""
    if pid <= 1 or pid == os.getpid() or not stamp or identity(pid, proc) != stamp:
        return False
    if not any(row['pid'] == pid and row['start'] == stamp for row in owners(slot, proc, dev)):
        return False
    kill(pid, signal.SIGTERM)
    for attempt in range(30):
        if not any(row['pid'] == pid and row['start'] == stamp for row in owners(slot, proc, dev)):
            return True
        pause(0.1)
    return False


def recover(slot, pid, stamp, retry):
    """Oprirea merge pe fir; redeschiderea slotului se face pe firul interfetei dupa eliberare."""
    if slot in _RECOVERIES:
        return False
    from enigma import eTimer
    job = {'done': False, 'ok': False, 'timer': eTimer()}
    _RECOVERIES[slot] = job
    def worker():
        try:
            job['ok'] = stop_owner(slot, pid, stamp)
        except OSError:
            pass
        finally:
            job['done'] = True
    def poll():
        if not job['done']:
            job['timer'].start(250, True)
            return
        _RECOVERIES.pop(slot, None)
        with _LOCK:
            _CACHE.pop(slot, None)
        if job['ok']:
            retry()
    job['timer'].callback.append(poll)
    threading.Thread(target=worker, name='HdsCiEliberare', daemon=True).start()
    job['timer'].start(250, True)
    return True
