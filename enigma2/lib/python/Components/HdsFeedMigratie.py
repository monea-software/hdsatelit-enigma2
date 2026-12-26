# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Repair official public sources locally, leaving user sources alone.

The same package can reach older images through update bridges. Use the installed
image line and the build's feed base, unless signed state confirms a migration.
The displayed software version need not be a published feed directory.
"""
import json
import os
import re
import tempfile
import time

OFFICIAL = re.compile(r"https://stb\.hdsatelit\.com/feed/public/\d+\.\d+\.\d+/[a-zA-Z0-9_.+-]+\Z")
BASE_IN_URL = re.compile(r"(https://stb\.hdsatelit\.com/feed/public/)(\d+\.\d+\.\d+)(/[a-zA-Z0-9_.+-]+)\Z")
BASE = re.compile(r"\d{1,3}\.\d{1,3}\.\d{1,3}\Z")
TEMPLATE = 'usr/share/hdsatelit/feed-public.conf'
CONFIG = 'etc/opkg/hdsatelit-feed.conf'
MODEL = 'etc/hdsatelit-model'
SIGNED_INDEXES = 'etc/enigma2/hds-indexuri-semnate.json'
FEED_08 = '0.8.0'
# PUB2112A (22.12.2026): from 0.8.2 on a release comes out in waves, a few models at a time, on two feed bases that list only
# the models already released; public/0.8.0 keeps serving the others unchanged. The models that had a public 0.8.0 image are
# on FEED_PUBLISHED, where their 0.8.0 receivers move too; the models that never had one are on FEED_NEW, so the signed state
# read by the 0.8.0 code stays under its 2 MiB. FEED_PUBLISHED is below 0.8.2 because release notes are shown only for
# versions newer than the base. The build chooses the base (HDS_FEED_UNIC in hdsatelit.conf) and writes it in the template:
# the first boot installs languages and additions before the first update check, and must not get the 0.8.0 ones.
FEED_PUBLISHED = '0.8.1'
FEED_NEW = '0.8.2'
FIRST_IN_WAVES = '0.8.2'


def _source(line):
    fields = line.split(None, 3)
    if len(fields) == 4 and fields[3].startswith('#'):
        fields.pop()
    return fields if len(fields) == 3 and fields[0] in ('src', 'src/gz') else None


def _parts(base):
    return tuple(int(x) for x in base.split('.'))


def _base_of(url):
    m = BASE_IN_URL.match(url or '')
    return m.group(2) if m else ''


def needs_check(url):
    """Flag non-default 0.8 addresses without reading files on the UI thread."""
    base = _base_of(url)
    return base.startswith('0.8.') and base not in (FEED_08, FEED_PUBLISHED, FEED_NEW)


def template_base(expected):
    """Feed base written by the build in the public rows of the template, '' without such a row"""
    for line in expected.splitlines():
        row = _source(line)
        if row and row[1].startswith('hdsatelit-') and OFFICIAL.fullmatch(row[2]):
            return _base_of(row[2])
    return ''


def line_base(written, shipped=''):
    """Feed base of an image written on the 0.8 line, '' for any other line; shipped: the base from the template"""
    if not written.startswith('0.8.'):
        return ''
    if _parts(written) < _parts(FIRST_IN_WAVES):
        return FEED_08
    return FEED_NEW if shipped == FEED_NEW else FEED_PUBLISHED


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
    # The signed minimum says which written images may move there, on an older line too: an image written with 0.7.x that
    # came to 0.8.2 had its sources brought back at every search (25.12.2026). Never to an older line than the written one.
    if _parts(base)[:2] < _parts(written)[:2] or _parts(minimum) > _parts(written):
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
    The 0.8 line ships on 0.8.0 (from 0.8.2 on, see FEED_PUBLISHED) even if a legacy template names the release instead.
    A confirmed unified feed takes precedence for every row, including missing rows."""
    if not written:
        return expected
    # A signed state older than the image's own base comes from restored settings of the previous image: it confirms nothing.
    own = line_base(written, template_base(expected))
    if own and (not unified or _parts(unified) < _parts(own)):
        unified = own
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
        elif row and re.match(r'[a-zA-Z][a-zA-Z0-9+.-]*://.+', row[2]):
            # The package may list a supplemental index. Never import it from the template.
            continue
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
            if row[1] not in seen:
                # The first definition wins. Keep local annotations on the active row.
                replacement = target[row[1]]
                if '#' in line:
                    replacement = line.replace(row[2], _source(replacement)[2], 1)
                result.append(replacement)
            seen.add(row[1])
        else:
            result.append(line)
    for name, line in target.items():
        if name not in seen:
            result.append(line)
    return '\n'.join(result) + '\n'


def _journal_change(root, current, revised, written):
    # Only own public rows: private sources may contain passwords or tokens.
    def public_rows(text):
        return ', '.join('%s=%s' % (row[1], row[2]) for row in
                         (_source(line) for line in text.splitlines())
                         if row and row[1].startswith('hdsatelit-') and OFFICIAL.fullmatch(row[2])) or '(niciuna)'
    def bases(text):
        return ','.join(sorted({_base_of(row[2]) for row in (_source(line) for line in text.splitlines())
                                if row and row[1].startswith('hdsatelit-') and OFFICIAL.fullmatch(row[2])})) or '(niciuna)'
    # The explanation and both bases remain at the beginning even when the writer limits a very large row.
    message = ('[HdsFeedMigratie.repair] surse publice schimbate; fisier=/%s; '
               'motiv=potrivire cu imaginea scrisa si sablonul surselor publice; baza_scrisa=%s; '
               'baze_inainte=%s; baze_dupa=%s; de unde=%s; unde=%s' %
               (CONFIG, written or 'necunoscuta', bases(current), bases(revised),
                public_rows(current), public_rows(revised)))
    try:
        from Components import HdsPachete as P
    except ImportError:  # probes that load only the Components folder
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
    temporary = None
    try:
        with open(config, encoding='utf-8', errors='surrogateescape') as stream:
            current = stream.read(65537)
        if len(current) > 65536:
            return False
        written = written_base(root)
        try:
            with open(os.path.join(root, TEMPLATE), encoding='utf-8') as stream:
                expected = stream.read(65537)
        except FileNotFoundError:
            # Without a template, use only existing official 0.8 rows. Never invent architectures.
            if not written.startswith('0.8.'):
                return False
            expected = '\n'.join(line for line in current.splitlines()
                                 if (row := _source(line)) and _base_of(row[2]).startswith('0.8.')
                                 and row[1] == 'hdsatelit-' + row[2].rsplit('/', 1)[-1])
        if len(expected) > 65536:
            return False
        unified = unified_base(root, written, expected)
        revised = reconcile(current, for_written_base(expected, written, unified), written)
        if revised == current:
            return False
        # A package list refresh and the daily check can start at the same time.
        with tempfile.NamedTemporaryFile(mode='w', dir=os.path.dirname(config), delete=False,
                                         encoding='utf-8', errors='surrogateescape', newline='\n') as stream:
            temporary = stream.name
            stream.write(revised)
        os.chmod(temporary, os.stat(config).st_mode & 0o777)
        os.replace(temporary, config)
        temporary = None
        _journal_change(root, current, revised, written)
        print('[HdsActualizari] sursele publice proprii aduse la baza imaginii scrise (%s)' % (written or 'sablonul'))
        return True
    except (OSError, UnicodeError):
        return False
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except OSError:
                pass
