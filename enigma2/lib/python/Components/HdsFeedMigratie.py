# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Aduce numai sursele publice proprii la baza pachetului instalat; sursele adaugate raman."""
import os
import re

OFFICIAL = re.compile(r"https://stb\.hdsatelit\.com/feed/public/\d+\.\d+\.\d+/[a-zA-Z0-9_.+-]+\Z")
TEMPLATE = 'usr/share/hdsatelit/feed-public.conf'
CONFIG = 'etc/opkg/hdsatelit-feed.conf'


def _source(line):
    fields = line.split()
    return fields if len(fields) == 3 and fields[0] in ('src', 'src/gz') else None


def reconcile(current, expected):
    target = {}
    for line in expected.splitlines():
        row = _source(line)
        if row and row[1].startswith('hdsatelit-') and OFFICIAL.fullmatch(row[2]):
            target[row[1]] = line
        elif line.strip() and not line.lstrip().startswith('#'):
            return current
    if not target:
        return current
    conflicts = {row[1] for row in (_source(line) for line in current.splitlines())
                 if row and row[1] in target and not OFFICIAL.fullmatch(row[2])}
    result, seen = [], set()
    for line in current.splitlines():
        row = _source(line)
        if row and row[1] in target:
            if row[1] in conflicts:
                result.append(line)
                seen.add(row[1])
                continue
            # Numele unei surse proprii folosit cu alt server ramane alegerea utilizatorului.
            if row[1] not in seen:
                result.append(target[row[1]] if OFFICIAL.fullmatch(row[2]) else line)
            seen.add(row[1])
        else:
            result.append(line)
    for name, line in target.items():
        if name not in seen:
            result.append(line)
    return '\n'.join(result) + '\n'


def repair(root='/'):
    config = os.path.join(root, CONFIG)
    try:
        with open(os.path.join(root, TEMPLATE), encoding='utf-8') as stream:
            expected = stream.read(65537)
        with open(config, encoding='utf-8', errors='surrogateescape') as stream:
            current = stream.read(65537)
        if len(expected) > 65536 or len(current) > 65536:
            return False
        revised = reconcile(current, expected)
        if revised == current:
            return False
        with open(config + '.hds-nou', 'w', encoding='utf-8', errors='surrogateescape', newline='\n') as stream:
            stream.write(revised)
        os.chmod(config + '.hds-nou', os.stat(config).st_mode & 0o777)
        os.replace(config + '.hds-nou', config)
        print('[HdsActualizari] sursele publice proprii aduse la baza pachetului hdsatelit-feed')
        return True
    except OSError:
        return False
