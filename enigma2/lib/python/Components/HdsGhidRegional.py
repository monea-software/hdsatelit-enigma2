# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Completeaza ghidul local din grilele publicate de posturi, fara ore inventate."""
import datetime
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
)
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
    """Grila datata ori saptamanala explicita. Ultima emisiune fara sfarsit nu se inventeaza."""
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
    result = []
    floor = int(datetime.datetime.combine(today, datetime.time(), zone).timestamp())
    for current, following in zip(entries, entries[1:]):
        start, title, description = current
        duration = following[0] - start
        if start >= floor - 86400 and start < floor + 8 * 86400 and 0 < duration <= 12 * 3600:
            result.append((start, duration, title[:256], '', description[:4096], 0))
    return result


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


def collect(fetch=None, now=None):
    if fetch is None:
        def fetch(url):
            with urlopen(Request(url, headers={'User-Agent': 'HD-Satelit-EPG/1.0'}), timeout=8) as response:
                data = response.read(1024 * 1024 + 1)
            if len(data) > 1024 * 1024:
                raise ValueError('size')
            return data.decode('utf-8', 'replace')
    result, status = {}, {}
    for name, url, reference in SOURCES:
        try:
            events = parse(fetch(url), now)
            status[name] = len(events)
            if events:
                result[reference] = events
        except Exception:
            status[name] = 0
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
    """Un singur lucrator pentru reteaua publica; importul in cache ramane pe firul UI."""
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
        _pending = collect()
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
    result, _status = _pending
    _pending = None
    try:
        from enigma import eEPGCache
        cache = eEPGCache.getInstance()
        for reference, events in result.items():
            cache.importEvents(reference, events)
        print('[HdsGhidRegional] sources=%d events=%d unavailable=%d' % (len(result), sum(map(len, result.values())), len(SOURCES) - len(result)))
    except Exception:
        print('[HdsGhidRegional] cache_import_failed')
    finally:
        _last = time.monotonic()
        _working = False
    _timer.start(6 * 3600 * 1000, True)
