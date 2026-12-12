# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Aduce numai sursele publice proprii la baza imaginii scrise; sursele adaugate raman.

Baza tinta e imaginea SCRISA pe receptor (version= din /etc/hdsatelit-model), nu baza din sablonul pachetului
hdsatelit-feed. Pachetul e construit o data, pentru imaginea noua, si ajunge si pe puntile bazelor vechi; cu sablonul lui,
un receptor cu imaginea scrisa mai veche si-ar muta sursele pe feedul imaginii noi si ar vedea „imagine noua” la fiecare
cautare (03.12.2026, Actualizarea 3: hdsatelit-feed 0.1.3 cu adresele 0.8.0 pe puntile 0.7.0-0.7.8). Cand sablonul e pe
alta linie x.y decat imaginea scrisa, el da numai numele si arhitecturile randurilor, iar baza din adresele lui se
inlocuieste cu cea scrisa; pe aceeasi linie (imaginea insasi sau feedul unic al liniei ei) sablonul ramane cum e. Un rand
de pe aceeasi linie, mai nou decat baza scrisa (feedul unic, pus de HdsActualizari.stare_cu_feedul_unic), ramane cum e.
Fara baza scrisa (emulatorul de pe PC, alta imagine): sablonul asa cum e, ca inainte.
"""
import os
import re

OFFICIAL = re.compile(r"https://stb\.hdsatelit\.com/feed/public/\d+\.\d+\.\d+/[a-zA-Z0-9_.+-]+\Z")
BASE_IN_URL = re.compile(r"(https://stb\.hdsatelit\.com/feed/public/)(\d+\.\d+\.\d+)(/[a-zA-Z0-9_.+-]+)\Z")
BASE = re.compile(r"\d{1,3}\.\d{1,3}\.\d{1,3}\Z")
TEMPLATE = 'usr/share/hdsatelit/feed-public.conf'
CONFIG = 'etc/opkg/hdsatelit-feed.conf'
MODEL = 'etc/hdsatelit-model'


def _source(line):
    fields = line.split()
    return fields if len(fields) == 3 and fields[0] in ('src', 'src/gz') else None


def _parts(base):
    return tuple(int(x) for x in base.split('.'))


def _base_of(url):
    m = BASE_IN_URL.match(url or '')
    return m.group(2) if m else ''


def _unified_move(url, written):
    """True for an official row on the same x.y line as the written base and newer than it (a unified feed)"""
    base = _base_of(url)
    if not base or not written:
        return False
    return _parts(base)[:2] == _parts(written)[:2] and _parts(base) > _parts(written)


def written_base(root='/'):
    """version= from /etc/hdsatelit-model, '' when unknown"""
    try:
        with open(os.path.join(root, MODEL), encoding='utf-8', errors='replace') as stream:
            for line in stream.read(65536).splitlines():
                if line.startswith('version='):
                    value = line.split('=', 1)[1].strip()
                    return value if BASE.match(value) else ''
    except OSError:
        pass
    return ''


def for_written_base(expected, written):
    """The template rows with the written base in their official addresses (comments unchanged), only for rows whose base
    is on another x.y line than the written base (a package built for a newer image, installed from a bridge feed). A
    template on the written base's own line (the image itself, or the unified feed of its line, which may be older than a
    newer written base) stays as is, like before; so does the whole template when the written base is unknown."""
    if not written:
        return expected
    rows = []
    for line in expected.splitlines():
        row = _source(line)
        base = _base_of(row[2]) if row and OFFICIAL.fullmatch(row[2]) else ''
        if base and _parts(base)[:2] != _parts(written)[:2]:
            line = line.replace(row[2], BASE_IN_URL.sub(lambda m: m.group(1) + written + m.group(3), row[2]), 1)
        rows.append(line)
    return '\n'.join(rows) + ('\n' if expected.endswith('\n') else '')


def reconcile(current, expected, written=''):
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
            # Numele unei surse proprii folosit cu alt server ramane alegerea utilizatorului; feedul unic al aceleiasi
            # linii, mai nou decat imaginea scrisa, ramane cum l-a pus cautarea.
            if row[1] not in seen:
                keep = not OFFICIAL.fullmatch(row[2]) or _unified_move(row[2], written)
                result.append(line if keep else target[row[1]])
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
        written = written_base(root)
        revised = reconcile(current, for_written_base(expected, written), written)
        if revised == current:
            return False
        with open(config + '.hds-nou', 'w', encoding='utf-8', errors='surrogateescape', newline='\n') as stream:
            stream.write(revised)
        os.chmod(config + '.hds-nou', os.stat(config).st_mode & 0o777)
        os.replace(config + '.hds-nou', config)
        print('[HdsActualizari] sursele publice proprii aduse la baza imaginii scrise (%s)' % (written or 'sablonul'))
        return True
    except OSError:
        return False
