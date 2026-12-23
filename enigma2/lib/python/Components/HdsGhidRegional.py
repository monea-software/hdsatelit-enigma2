# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Complete local guide from published grids, without invented hours."""
import datetime
import os
from html.parser import HTMLParser
import re
import threading
import time
from xml.etree import ElementTree as ET
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

SOURCES = (
    ('Telerent', 'https://www.telerent.net/palinsesto-telerent-7gold/', '1:0:19:61:A000:217C:EEEE0000:0:0:0:'),
    ('TVM', 'https://www.telerent.net/palinsesto-tvm/', '1:0:19:6C:A001:217C:EEEE0000:0:0:0:'),
    ('Telemistretta', 'https://www.telemistretta.it/palinsesto/', '1:0:19:68:A000:217C:EEEE0000:0:0:0:'),
    ('TRIS', 'https://www.teletris.it/?teletris_epg=1', '1:0:19:66:A000:217C:EEEE0000:0:0:0:'),
    ('Video Mediterraneo', 'https://www.videomediterraneo.it/live/', '1:0:1:5D:A000:217C:EEEE0000:0:0:0:'),
    ('Video Regione', 'https://www.vrsicilia.it/live/', '1:0:1:5A:A000:217C:EEEE0000:0:0:0:'),
    ('Tele One', 'https://www.teleone.it/chi-siamo/il-palinsesto-di-teleone/', '1:0:19:5F:A000:217C:EEEE0000:0:0:0:'),
    ('6 Sestarete TV', 'https://gruppormb.it/', '1:0:19:65:A000:217C:EEEE0000:0:0:0:'),
    ('Man-ga', 'https://www.guidatv.uno/guida-tv/man-ga/', '1:0:16:42:204:1D:EEEE0000:0:0:0:'),
    ('Italian Fishing TV', 'https://www.guidatv.uno/guida-tv/italian-fishing-tv/', '1:0:16:26:204:1D:EEEE0000:0:0:0:'),
    ('Euro TV', 'https://www.guidatv.uno/guida-tv/euro-tv-italia/', ''),
    ('Iunior TV', 'https://www.guidatv.uno/guida-tv/iunior/', ''),
)
REGIONAL = {
    'Man-ga': ('man-ga', ('man-ga',), ('1:0:16:42:204:1D:5A0000:0:0:0:',)),
    'Italian Fishing TV': ('italian-fishing-tv', ('italian fishing tv',), ('1:0:16:26:204:1D:5A0000:0:0:0:',)),
    'Euro TV': ('euro-tv-italia', ('euro tv', 'euro tv italia'), ()),
    'Iunior TV': ('iunior', ('iunior', 'iunior tv'), ()),
}
BOUQUETS = '/etc/enigma2'
DAYS = ('lunedi', 'martedi', 'mercoledi', 'giovedi', 'venerdi', 'sabato', 'domenica')
ENGLISH_DAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
MONTHS = ('gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre')
_timer = None
_pending = None
_working = False
_last = None
_status = {}


class ScheduleHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tokens = []
        self.ignore = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.ignore += 1
        if self.ignore:
            return
        attributes = dict(attrs)
        marker = attributes.get('id', '').lower()
        if marker in DAYS:
            self.tokens.append('@' + marker)
        if attributes.get('role') == 'tabpanel':
            day = attributes.get('name', '').lower()
            if day in ENGLISH_DAYS:
                self.tokens.append('@' + DAYS[ENGLISH_DAYS.index(day)])

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.ignore:
            self.ignore -= 1

    def handle_data(self, text):
        text = ' '.join(text.split())
        if text and not self.ignore:
            self.tokens.append(text)


def parse(html, now=None):
    """Dated or explicit weekly grid. Last broadcast without end time is not invented."""
    zone = ZoneInfo('Europe/Rome')
    today = datetime.datetime.fromtimestamp(time.time() if now is None else now, zone).date()
    if html.lstrip().startswith('<?xml') or html.lstrip().startswith('<epg '):
        return parseWeeklyXML(html, today, zone)
    parser = ScheduleHTML()
    parser.feed(html)
    day, begin, parts, entries = None, None, [], []
    def flush():
        if begin is not None and parts:
            entries.append((begin, parts[0], ' '.join(parts[1:])))
    for token in parser.tokens:
        date = re.fullmatch(r'(20\d\d)[/-](\d\d)[/-](\d\d)', token)
        italian = re.fullmatch(r'\w+ (\d{1,2}) (\w+) (20\d\d)', token.lower())
        if italian and italian[2] in MONTHS:
            token = '%s/%02d/%02d' % (italian[3], MONTHS.index(italian[2]) + 1, int(italian[1]))
            date = re.fullmatch(r'(20\d\d)[/-](\d\d)[/-](\d\d)', token)
        if date or token.startswith('@') and token[1:] in DAYS:
            flush()
            begin, parts = None, []
            try:
                day = datetime.date(*map(int, date.groups())) if date else today + datetime.timedelta(days=(DAYS.index(token[1:]) - today.weekday()) % 7)
            except ValueError:
                day = None
            continue
        clock = re.fullmatch(r'([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?', token)
        if clock and day is not None:
            flush()
            h, m, s = (int(clock[1]), int(clock[2]), int(clock[3] or 0))
            stamp = int(datetime.datetime.combine(day, datetime.time(h, m, s), zone).timestamp())
            if begin is not None and stamp < begin:
                day += datetime.timedelta(days=1)
                stamp = int(datetime.datetime.combine(day, datetime.time(h, m, s), zone).timestamp())
            begin, parts = stamp, []
        elif begin is not None:
            parts.append(token)
    flush()
    entries = sorted(set(entries))
    if not entries:
        # grids without dates and markers: days written as titles (Tele One) or ranges "Dal lunedi al venerdi" (Sestarete)
        entries = _weeklyText(parser.tokens, today, zone) or _weeklyRanges(parser.tokens, today, zone)
    result = []
    floor = int(datetime.datetime.combine(today, datetime.time(), zone).timestamp())
    for current, following in zip(entries, entries[1:]):
        start, title, description = current[:3]
        if len(current) > 3:
            continue  # last broadcast of the day: end is not published, not invented
        duration = following[0] - start
        if start >= floor - 86400 and start < floor + 8 * 86400 and 0 < duration <= 12 * 3600:
            result.append((start, duration, title[:256], '', description[:4096], 0))
    return result


def _fold(text):
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFD', text.lower()) if unicodedata.category(c) != 'Mn').strip()


def _dayDate(index, today):
    return today + datetime.timedelta(days=(index - today.weekday()) % 7)


def _weeklyText(tokens, today, zone):
    """Days as simple titles, then 'HH.MM' + title pairs; each day taken once, "24.00" = next midnight."""
    entries, day, seen = [], None, set()
    for i, token in enumerate(tokens):
        name = _fold(token)
        if name in DAYS:
            day = None if name in seen else _dayDate(DAYS.index(name), today)
            seen.add(name)
            continue
        clock = re.fullmatch(r'(\d{1,2})[.:]([0-5]\d)', token)
        if day is None or not clock or i + 1 >= len(tokens):
            continue
        hour, minute, title = int(clock[1]), int(clock[2]), tokens[i + 1]
        if hour > 24 or hour == 24 and minute or re.fullmatch(r'\d{1,2}[.:]\d\d', title) or _fold(title) in DAYS:
            continue
        moment = datetime.datetime.combine(day, datetime.time(), zone) + datetime.timedelta(hours=hour, minutes=minute)
        entries.append((int(moment.timestamp()), title, ''))
    return sorted(set(entries))


def _weeklyRanges(tokens, today, zone):
    """'Dal lunedi al venerdi' (or single day), then title blocks, presenters, 'Dalle ore HH.MM'."""
    entries, days, parts = [], [], []
    for token in tokens:
        text = _fold(token)
        span = re.fullmatch(r'dal (\w+) al (\w+)', text)
        if span and span[1] in DAYS and span[2] in DAYS:
            first, last = DAYS.index(span[1]), DAYS.index(span[2])
            days = [d for d in range(7) if first <= d <= last] if first <= last else []
            parts = []
            continue
        clock = re.fullmatch(r'dalle(?: ore)? (\d{1,2})[.:]([0-5]\d)', text)
        if days and clock and parts and int(clock[1]) < 24:
            for d in days:
                moment = datetime.datetime.combine(_dayDate(d, today), datetime.time(int(clock[1]), int(clock[2])), zone)
                entries.append((int(moment.timestamp()), parts[0], ' '.join(parts[1:])))
            parts = []
        elif days:
            parts.append(token)
    entries.sort()
    last = {}
    for entry in entries:
        last[datetime.datetime.fromtimestamp(entry[0], zone).date()] = entry
    return [entry + ('last',) if entry in last.values() else entry for entry in entries]


def parseWeeklyXML(text, today, zone):
    if '<!DOCTYPE' in text.upper() or '<!ENTITY' in text.upper():
        return []
    root = ET.fromstring(text)
    if root.tag != 'epg':
        return []
    generated = datetime.datetime.fromisoformat(root.get('generated_at', '').replace('Z', '+00:00')).astimezone(zone).date()
    if not -1 <= (today - generated).days <= 14:
        return []
    result = []
    for day in root.findall('day')[:7]:
        name = day.get('name', '').lower()
        if name not in DAYS:
            continue
        date = today + datetime.timedelta(days=(DAYS.index(name) - today.weekday()) % 7)
        for event in day.findall('event')[:512]:
            try:
                start = datetime.datetime.combine(date, datetime.time.fromisoformat(event.get('start', '')), zone)
                end = datetime.datetime.combine(date, datetime.time.fromisoformat(event.get('end', '')), zone)
                if end <= start:
                    end += datetime.timedelta(days=1)
                duration = int(end.timestamp() - start.timestamp())
                title = (event.findtext('title') or '').strip()[:256]
                if title and 0 < duration <= 12 * 3600:
                    result.append((int(start.timestamp()), duration, title, '', (event.findtext('description') or '')[:4096], 0))
            except (TypeError, ValueError):
                continue
    return result


class PublishedGuide(HTMLParser):
    """Absolute published data for requested station, not other stations' cards."""
    def __init__(self, slug):
        super().__init__(convert_charrefs=True)
        self.path = '/guida-tv/' + slug + '/'
        self.entries = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if 'xmltv-fg-item' not in a.get('class', '').split():
            return
        from urllib.parse import urlsplit
        if urlsplit(a.get('data-ch-url', '')).path != self.path:
            return
        try:
            start, end = int(a['data-start']), int(a['data-end'])
            title = ' '.join(a.get('data-title', '').split())
            if title and 0 < end - start <= 12 * 3600:
                self.entries[start] = (start, end - start, title[:256], '', '', 0)
        except (KeyError, ValueError):
            pass


def parsePublished(text, slug, now=None):
    """Public HTML or local XMLTV with explicit timezone; without reusing expired grid."""
    now = time.time() if now is None else now
    entries = {}
    if text.lstrip().startswith('<tv') or text.lstrip().startswith('<?xml'):
        root = ET.fromstring(text)
        if root.tag != 'tv':
            return []
        aliases = next((v[1] for v in REGIONAL.values() if v[0] == slug), ())
        from Components.HdsIptvSurse import numeEpg
        names = {numeEpg(n) for n in aliases}
        channels = {c.get('id') for c in root.findall('channel')
            if c.get('id') and any(numeEpg(n.text) in names for n in c.findall('display-name'))}
        for event in root.findall('programme'):
            if event.get('channel') not in channels:
                continue
            try:
                def stamp(value):
                    return int(datetime.datetime.strptime(value, '%Y%m%d%H%M%S %z').timestamp())
                start, end = stamp(event.get('start', '')), stamp(event.get('stop', ''))
                title = (event.findtext('title') or '').strip()
                if title and 0 < end - start <= 12 * 3600:
                    entries[start] = (start, end - start, title[:256], (event.findtext('sub-title') or '')[:256], (event.findtext('desc') or '')[:4096], 0)
            except ValueError:
                continue
    else:
        parser = PublishedGuide(slug)
        parser.feed(text)
        entries = parser.entries
    return [event for _, event in sorted(entries.items()) if event[0] + event[1] > now - 86400 and event[0] < now + 8 * 86400]


_EMPTY_IPTV = re.compile(r'^(?:4097|5001|5002):0:(?:1|16|19):(?:0{1,8}:){7}')
# The local XMLTV map uses these two service IDs on transport 9. Never
# allocate a number for an unknown station or replace a working local key.
_LOCAL_SIDS = {'Euro TV': '333', 'Iunior TV': '334'}
_LOST_IPTV = re.compile(r'^(?:4097|5001|5002):0:(?:191|1):0{0,5}(333|334):0{1,8}:0{1,8}:(?:[cC]{4}0000|0{1,8}):(?:0{1,8}:){3}')


def _latestBackup(directory, entries):
    """Exact restores leave the pre-restore bouquets in the importer's dated backup."""
    latest = None
    for entry in entries:
        match = re.fullmatch(r'hds-backup-setari-([0-9]{8}_[0-9]{6})(?:-([0-9]{1,9}))?', entry)
        if match:
            path = os.path.join(directory, entry)
            if not os.path.islink(path) and os.path.isdir(path):
                item = (match[1], int(match[2] or 1), path)
                if latest is None or item > latest:
                    latest = item
    return latest and latest[2]


def _occupiedServices(directory, files, candidates, donors):
    """Check proposed keys only, never build an in-memory index of all services."""
    occupied = set()
    if not candidates:
        return occupied
    # Filter by SID before converting fields on large lists.
    sid = rb'0*(' + b'|'.join({key[0].encode('ascii') for key in candidates}) + rb'):'
    pair = rb'([0-9a-f]{1,8}):' * 2
    service = re.compile(rb'#SERVICE [0-9]+:0:[0-9a-f]+:' + sid + pair, re.I)
    dvb = re.compile(sid + rb'[0-9a-f]+:' + pair, re.I)

    def check(match):
        if match:
            key = tuple('%X' % int(value, 16) for value in match.groups())
            if key in candidates:
                occupied.add(key)

    try:
        for filename in files:
            path = os.path.join(directory, filename)
            if os.path.isfile(path):
                with open(path, 'rb') as source:
                    for index, line in enumerate(source):
                        match = service.match(line)
                        if match and (filename, index) not in donors:
                            check(match)
    except OSError:
        return candidates
    try:
        with open(os.path.join(directory, 'lamedb'), 'rb') as db:
            for line in db:
                if line.strip() == b'services':
                    break
            for line in db:
                if line.strip() == b'end':
                    break
                check(dvb.match(line))
                next(db, None)  # service name
                next(db, None)  # provider and flags
    except FileNotFoundError:
        pass
    except OSError:
        return candidates
    return occupied


def _replaceHeaders(path, before, changes):
    """Replace only the missing fields, keeping the original bytes and line endings."""
    import tempfile
    import stat
    tmp = None
    try:
        if not stat.S_ISREG(before.st_mode) or os.path.islink(path):
            return False
        with open(path, 'rb') as source, tempfile.NamedTemporaryFile(
                dir=os.path.dirname(path), delete=False) as target:
            tmp = target.name
            written = 0
            for index, line in enumerate(source):
                if index in changes:
                    old, new = changes[index]
                    body = line.rstrip(b'\r\n')
                    if body != b'#SERVICE ' + old.encode('utf-8', 'surrogateescape'):
                        return False
                    line = b'#SERVICE ' + new.encode('utf-8', 'surrogateescape') + line[len(body):]
                    written += 1
                target.write(line)
            if written != len(changes):
                return False
            target.flush()
            os.fsync(target.fileno())
        os.chmod(tmp, stat.S_IMODE(before.st_mode))
        after = os.lstat(path)
        if (not os.path.samestat(before, after) or before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
            return False
        os.replace(tmp, path)
        tmp = None
        return True
    finally:
        if tmp:
            os.unlink(tmp)


def regionalReferences(directory=None, *, repaired=None, imported=None, previous=None):
    """Read live references. Only import and the guide worker request header repair."""
    result = {name: [] for name in REGIONAL}
    directory = directory or BOUQUETS
    try:
        entries = os.listdir(directory)
    except OSError:
        return result
    files = sorted(f for f in entries if f.startswith(('userbouquet.', 'subbouquet.')) and f.endswith('.tv'))
    if not files:
        return result
    from Components import HdsIptvSurse as I
    from Components.HdsIptvClient import citesteBuchet
    aliases = {I.numeEpg(alias): name for name, (_, names, _) in REGIONAL.items() for alias in names}

    def scan(path, restore=False):
        from itertools import chain, pairwise
        import stat
        try:
            before = os.stat(path)
            if not stat.S_ISREG(before.st_mode):
                return
            with open(path, encoding='utf-8', errors='surrogateescape', newline='\n') as source:
                # One line of lookahead for #DESCRIPTION, even on large IPTV lists.
                for i, (line, following) in enumerate(pairwise(chain(source, ('',)))):
                    if not line.startswith('#SERVICE '):
                        continue
                    ref = line[9:].strip()
                    if ref.split(':', 1)[0] not in I.PLAYERE:
                        continue
                    key = I.identitateEpg(ref)
                    lost = _LOST_IPTV.match(ref) if restore and not key else None
                    if not key and not (restore and (_EMPTY_IPTV.match(ref) or lost)):
                        continue
                    fragment = line + (following if following.startswith('#DESCRIPTION ') else '')
                    channels = citesteBuchet(fragment)[0]
                    name = aliases.get(I.numeEpg(channels[0]['nume'])) if channels else None
                    if name and (not lost or _LOCAL_SIDS.get(name) == lost[1]):
                        yield i, name, ref, key, before
        except OSError:
            return

    def native(fields):
        # The EPG cache identifies events by SID, TSID and ONID alone.
        return tuple(fields.split(':')[1:4])

    def remember(table, name, key):
        # Never borrow source-specific generated IPTV identifiers.
        fields = key.split(':')[2:7]
        if int(fields[4], 16) >> 16 != 0xFFFE:
            table.setdefault(name, set()).add(':'.join(fields))

    identities, missing, owners, donors = {}, {}, {}, set()
    for filename in files:
        path = os.path.join(directory, filename)
        restore = (repaired is not None and (imported is None or filename in imported)
                   and not filename.startswith(('userbouquet.hds', 'subbouquet.hds')))
        for i, name, ref, key, before in scan(path, restore):
            if not key:
                missing.setdefault(filename, (before, []))[1].append((i, name, ref))
            else:
                if repaired is not None:
                    owners.setdefault(tuple(key.split(':')[3:6]), set()).add(name)
                    donors.add((filename, i))
                if ref not in result[name]:
                    result[name].append(ref)
                    remember(identities, name, key)
    # Resolve all previous copies before writing any file. A single surviving
    # local mapping must win over the historical default in every duplicate.
    if not missing:
        return result
    backups, historical = {}, {}
    if previous is None and imported is None:
        previous = _latestBackup(directory, entries)
    if previous:
        for filename in missing:
            old = backups[filename] = {}
            path = os.path.join(previous, filename)
            if os.path.islink(path):
                continue
            for _, name, _, key, _ in scan(path):
                remember(old, name, key)
                if name in _LOCAL_SIDS:
                    remember(historical, name, key)

    def proposed(filename, name):
        keys = identities.get(name, backups.get(filename, {}).get(name, historical.get(name, ())))
        if not keys and name in _LOCAL_SIDS:
            return '1:%s:9:0:0' % _LOCAL_SIDS[name]
        if len(keys) == 1:
            return next(iter(keys))

    candidates = set()
    for filename, (_, rows) in missing.items():
        for _, name, _ in rows:
            key = proposed(filename, name)
            if key:
                owners.setdefault(native(key), set()).add(name)
                # Active terrestrial/satellite simulcasts may share their DVB key.
                if name in _LOCAL_SIDS or name not in identities:
                    candidates.add(native(key))
    occupied = _occupiedServices(directory, files, candidates, donors)
    for filename, (before, rows) in missing.items():
        if imported is None:
            # The importer handles its own files before reloading the service list.
            import sys
            importer = sys.modules.get('Components.HdsImportSurse')
            if importer and (not hasattr(importer, 'ocupat') or importer.ocupat()):
                break
        changes = {}
        restored = []
        for index, name, ref in rows:
            key = proposed(filename, name)
            if not key:
                continue
            service = native(key)
            if service in occupied or len(owners[service]) != 1:
                continue
            new = ref.split(':', 1)[0] + ':0:' + key + ':' + ref.split(':', 7)[7]
            changes[index] = (ref, new)
            restored.append((name, new))
        try:
            if changes and _replaceHeaders(os.path.join(directory, filename), before, changes):
                repaired.append(filename)
                for name, ref in restored:
                    if ref not in result[name]:
                        result[name].append(ref)
        except OSError:
            print('[HdsGhidRegional] header_update_failed')
    return result


def collect(fetch=None, now=None, directory=None, *, repaired=None):
    if fetch is None:
        def fetch(url):
            with urlopen(Request(url, headers={'User-Agent': 'HD-Satelit-EPG/1.0'}), timeout=8) as response:
                data = response.read(1024 * 1024 + 1)
            if len(data) > 1024 * 1024:
                raise ValueError('size')
            return data.decode('utf-8', 'replace')
    result, status, schedules = {}, {}, {}
    for name, url, reference in SOURCES:
        try:
            text = fetch(url)
            events = parsePublished(text, REGIONAL[name][0], now) if name in REGIONAL else parse(text, now)
            status[name] = len(events)
            if events:
                schedules[name] = events
        except Exception:
            status[name] = 0
    # Lists may have changed while fetching schedules. Read them just before import.
    references = regionalReferences(directory, repaired=repaired)
    for name, _, reference in SOURCES:
        if name in schedules:
            refs = [reference] if reference else []
            if name in REGIONAL:
                refs += list(REGIONAL[name][2]) + references[name]
            for ref in refs:
                result[ref] = schedules[name]
    return result, status


def status():
    return dict(_status) if enabled() else {}


def enabled():
    try:
        from Components import HdsGhidInternet as guide
        return bool(set(guide.sursePentru('IT', guide.citesteSurse())) & set(guide.citesteAlegerea()))
    except Exception:
        return False


def start():
    """Single worker for the public network; cache import remains on the UI thread."""
    global _timer, _working
    if not enabled() or _working or _last is not None and time.monotonic() - _last < 6 * 3600:
        return
    from enigma import eTimer
    if _timer is None:
        _timer = eTimer()
        _timer.callback.append(_apply)
    _working = True
    def worker():
        global _pending
        repaired = []
        _pending = (*collect(repaired=repaired), repaired)
    threading.Thread(target=worker, daemon=True).start()
    _timer.start(1000, True)


def _apply():
    global _pending, _working, _last, _status
    if not enabled():
        _pending = None
        _working = False
        return
    if not _working:
        start()
        return
    if _pending is None:
        _timer.start(1000, True)
        return
    result, _status, *updates = _pending
    _pending = None
    if updates and updates[0]:
        try:
            from enigma import eDVBDB
            eDVBDB.getInstance().reloadBouquets()
        except Exception:
            print('[HdsGhidRegional] bouquet_reload_failed')
    try:
        from enigma import eEPGCache
        cache = eEPGCache.getInstance()
        imported = {}
        count = 0
        for reference, events in result.items():
            # Collapse repeated URLs for one service, keeping distinct players
            # and broadcast references separate until the native conversion.
            parts = reference.split(':', 10)
            header = ':'.join(parts[:10]) + ':'
            if imported.get(header) is events:
                continue
            if parts[0] in ('4097', '5001', '5002'):
                reference = '1:' + ':'.join(parts[1:10]) + ':'
            cache.importEvents([reference], events)
            imported[header] = events
            count += len(events)
        print('[HdsGhidRegional] sources=%d references=%d events=%d unavailable=%d' % (len(SOURCES), len(imported), count, sum(v == 0 for v in _status.values())))
    except Exception:
        print('[HdsGhidRegional] cache_import_failed')
    finally:
        _last = time.monotonic()
        _working = False
    _timer.start(6 * 3600 * 1000, True)
