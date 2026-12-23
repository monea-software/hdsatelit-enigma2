# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""DNS-SD discovery of HD Satelit receivers, on a thread, without scanning IP addresses."""
import re
import shutil
import subprocess
import threading
import time

_LOCK = threading.Lock()
_STATE = {'rows': [], 'at': -60, 'running': False}


def _unescape(text):
    return re.sub(r'\\(\d{3})', lambda match: chr(int(match[1])), text)


def parse(text):
    rows = {}
    for line in text.splitlines():
        fields = line.split(';')
        if len(fields) < 9 or fields[0] != '=' or fields[2] != 'IPv4' or fields[4] != '_hdsatelit._tcp':
            continue
        host = _unescape(fields[6]).lower()
        if not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.local', host):
            continue
        try:
            port = int(fields[8])
        except ValueError:
            continue
        if not 1 <= port <= 65535:
            continue
        name = _unescape(fields[3])[:100]
        model = re.search(r'"model=([^";]+)"', ';'.join(fields[9:]))
        rows[host] = {'name': name, 'model': _unescape(model[1])[:80] if model else '',
                      'host': host, 'url': 'http://' + host + ((':%d' % port) if port != 80 else '') + '/'}
        if len(rows) >= 32:
            break
    return [rows[k] for k in sorted(rows)]


def _refresh():
    rows = []
    try:
        program = shutil.which('avahi-browse')
        if program:
            result = subprocess.run([program, '-rpt', '_hdsatelit._tcp'], capture_output=True, timeout=6,
                                    encoding='utf-8', errors='replace')
            rows = parse(result.stdout[:128 * 1024])
    except (OSError, subprocess.SubprocessError):
        pass
    finally:
        with _LOCK:
            _STATE.update(rows=rows, at=time.monotonic(), running=False)


def get():
    with _LOCK:
        if not _STATE['running'] and time.monotonic() - _STATE['at'] >= 30:
            _STATE['running'] = True
            try:
                threading.Thread(target=_refresh, name='HdsReceptoareLocale', daemon=True).start()
            except Exception:
                # OSW2012A: a thread that cannot start must not block every later refresh
                _STATE['running'] = False
        return [dict(row) for row in _STATE['rows']]
