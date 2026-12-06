# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Aduce numai sursele publice proprii la baza imaginii scrise; sursele adaugate raman.

Baza tinta e imaginea SCRISA pe receptor (version= din /etc/hdsatelit-model), nu baza din sablonul pachetului
hdsatelit-feed. Pachetul e construit o data, pentru imaginea noua, si ajunge si pe puntile bazelor vechi; cu sablonul lui,
un receptor cu imaginea scrisa mai veche si-ar muta sursele pe feedul imaginii noi si ar vedea „imagine noua” la fiecare
cautare (03.12.2026, Actualizarea 3: hdsatelit-feed 0.1.3 cu adresele 0.8.0 pe puntile 0.7.0-0.7.8). Cand sablonul e pe
alta linie x.y decat imaginea scrisa sau e mai nou, el da numai numele si arhitecturile randurilor, iar baza din adrese
se inlocuieste cu cea scrisa. Sablonul mai vechi al aceleiasi linii ramane baza constructiei. Feedul unic se recunoaste
numai din campurile starii semnate pastrate local de HdsActualizari; toate randurile proprii primesc aceeasi baza,
inclusiv cele care lipsesc. Reparatia nu face cereri de retea.
Fara baza scrisa (emulatorul de pe PC, alta imagine): sablonul asa cum e, ca inainte.
"""
import json
import os
import re
import time

OFFICIAL = re.compile(r"https://stb\.hdsatelit\.com/feed/public/\d+\.\d+\.\d+/[a-zA-Z0-9_.+-]+\Z")
BASE_IN_URL = re.compile(r"(https://stb\.hdsatelit\.com/feed/public/)(\d+\.\d+\.\d+)(/[a-zA-Z0-9_.+-]+)\Z")
BASE = re.compile(r"\d{1,3}\.\d{1,3}\.\d{1,3}\Z")
TEMPLATE = 'usr/share/hdsatelit/feed-public.conf'
CONFIG = 'etc/opkg/hdsatelit-feed.conf'
MODEL = 'etc/hdsatelit-model'
SIGNED_INDEXES = 'etc/enigma2/hds-indexuri-semnate.json'


def _source(line):
    fields = line.split()
    return fields if len(fields) == 3 and fields[0] in ('src', 'src/gz') else None


def _parts(base):
    return tuple(int(x) for x in base.split('.'))


def _base_of(url):
    m = BASE_IN_URL.match(url or '')
    return m.group(2) if m else ''


def _arches(expected):
    result = set()
    for line in expected.splitlines():
        row = _source(line)
        if row and row[1].startswith('hdsatelit-') and OFFICIAL.fullmatch(row[2]):
            result.add(row[2].rsplit('/', 1)[-1])
    return result


def template_arches(root):
    """Architectures also needed by rows which repair will add from the public template."""
    try:
        with open(os.path.join(root, TEMPLATE), encoding='utf-8') as stream:
            expected = stream.read(65537)
        return _arches(expected) if len(expected) <= 65536 else set()
    except (OSError, UnicodeError):
        return set()


def unified_base(root, written, expected):
    """Public unified feed confirmed by the locally remembered signed state, never by the URL's version."""
    if not written:
        return ''
    try:
        with open(os.path.join(root, SIGNED_INDEXES), encoding='utf-8') as stream:
            state = json.loads(stream.read(65537))
    except (OSError, ValueError, UnicodeError):
        return ''
    if isinstance(state, dict):
        state = state.get('feed_public', state)
    if not isinstance(state, dict) or state.get('canal') != 'public' or state.get('unic') is not True:
        return ''
    base = state.get('baza')
    minimum = state.get('imagine_minima') or base
    if not isinstance(base, str) or not BASE.fullmatch(base) or not isinstance(minimum, str) or not BASE.fullmatch(minimum):
        return ''
    if _parts(base)[:2] != _parts(written)[:2] or _parts(minimum) > _parts(written):
        return ''
    returned = state.get('intoarce_baze') or []
    if not isinstance(returned, list) or written in returned:
        return ''
    indexes = state.get('indexuri')
    arches = _arches(expected)
    return base if arches and isinstance(indexes, dict) and arches.issubset(indexes) else ''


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


def for_written_base(expected, written, unified=''):
    """The template rows with the written base in their official addresses (comments unchanged), only for rows whose base
    is on another x.y line or newer than the written base. An older template on the same line stays the build's base.
    A confirmed unified feed supplies the same base for every official row, including missing rows."""
    if not written:
        return expected
    rows = []
    for line in expected.splitlines():
        row = _source(line)
        base = _base_of(row[2]) if row and OFFICIAL.fullmatch(row[2]) else ''
        if base and (unified or _parts(base)[:2] != _parts(written)[:2] or _parts(base) > _parts(written)):
            line = line.replace(row[2], BASE_IN_URL.sub(lambda m: m.group(1) + (unified or written) + m.group(3), row[2]), 1)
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
            # Numele unei surse proprii folosit cu alt server ramane alegerea utilizatorului.
            if row[1] not in seen:
                keep = not OFFICIAL.fullmatch(row[2])
                result.append(line if keep else target[row[1]])
            seen.add(row[1])
        else:
            result.append(line)
    for name, line in target.items():
        if name not in seen:
            result.append(line)
    return '\n'.join(result) + '\n'


def _journal_change(root, current, revised, written):
    # Numai randurile publice proprii: sursele private pot contine parole sau jetoane.
    def public_rows(text):
        return ', '.join('%s=%s' % (row[1], row[2]) for row in
                         (_source(line) for line in text.splitlines())
                         if row and row[1].startswith('hdsatelit-') and OFFICIAL.fullmatch(row[2])) or '(niciuna)'
    def bases(text):
        return ','.join(sorted({_base_of(row[2]) for row in (_source(line) for line in text.splitlines())
                                if row and row[1].startswith('hdsatelit-') and OFFICIAL.fullmatch(row[2])})) or '(niciuna)'
    # Explicatia si ambele baze raman la inceput si cand scriitorul limiteaza un rand foarte mare.
    message = ('[HdsFeedMigratie.repair] surse publice schimbate; fisier=/%s; '
               'motiv=potrivire cu imaginea scrisa si sablonul surselor publice; baza_scrisa=%s; '
               'baze_inainte=%s; baze_dupa=%s; de unde=%s; unde=%s' %
               (CONFIG, written or 'necunoscuta', bases(current), bases(revised),
                public_rows(current), public_rows(revised)))
    try:
        from Components import HdsPachete as P
    except ImportError:  # probele care incarca numai dosarul Components
        try:
            import HdsPachete as P
        except ImportError:
            print(message)
            print('[HdsFeedMigratie.repair] scriitorul jurnalului nu este disponibil')
            return
    path = os.path.join(root, P.DOSAR_JURNALE.lstrip('/'), 'hds-actualizari.log')
    if not P.scrie_jurnal_rotit(path, '%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), message),
                              P.MARIME_JURNAL, sincron=P.SINCRON_FUNDAL):
        print('[HdsFeedMigratie.repair] jurnal indisponibil: %s' % path)
    print(message)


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
        unified = unified_base(root, written, expected)
        revised = reconcile(current, for_written_base(expected, written, unified), written)
        if revised == current:
            return False
        with open(config + '.hds-nou', 'w', encoding='utf-8', errors='surrogateescape', newline='\n') as stream:
            stream.write(revised)
        os.chmod(config + '.hds-nou', os.stat(config).st_mode & 0o777)
        os.replace(config + '.hds-nou', config)
        _journal_change(root, current, revised, written)
        print('[HdsActualizari] sursele publice proprii aduse la baza imaginii scrise (%s)' % (written or 'sablonul'))
        return True
    except OSError:
        return False
