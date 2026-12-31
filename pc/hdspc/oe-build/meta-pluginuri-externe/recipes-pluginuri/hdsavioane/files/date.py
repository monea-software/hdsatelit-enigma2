# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Original HD Satelit aircraft viewer; adsb.lol open data, ODbL 1.0.
API contract: https://api.adsb.lol/docs, verified 2026-11-29.
No account or key; 300-second shared cache, manual requests only.
"""
import json
import math
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

SOURCE = 'adsb.lol, ODbL 1.0 (https://www.adsb.lol/docs/open-data/api)'
MAX_BYTES = 2 * 1024 * 1024


def N_(text):
    return text


EMPTY = N_('No aircraft with a recent position were reported within 50 km. Coverage varies by location.')
LOCATION = N_('Set the antenna location to see nearby aircraft.')
NETWORK = N_('The aircraft data service could not be reached. Try again later.')
QUOTA = N_('The public data service has reached its request limit. Try again later.')
INVALID = N_('The aircraft data service returned an invalid response.')
WAIT = N_('Loading aircraft...')


def number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (ValueError, TypeError, OverflowError):
        return None


def location(value):
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError(LOCATION)
    lat, lon = map(number, value)
    if lat is None or lon is None or not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError(LOCATION)
    return lat, lon


def distance(a, b, x, y):
    a, b, x, y = map(math.radians, (a, b, x, y))
    z = math.sin((x-a)/2)**2 + math.cos(a)*math.cos(x)*math.sin((y-b)/2)**2
    return 12742 * math.asin(math.sqrt(max(0, min(1, z))))


def clean(value):
    return ''.join(c for c in str(value or '') if c.isprintable())[:24].strip()


def parse(data, centre):
    centre = location(centre)
    doc = json.loads(data)
    if not isinstance(doc, dict) or not isinstance(doc.get('ac'), list):
        raise ValueError(INVALID)
    rows = []
    for item in doc['ac'][:5000]:
        if not isinstance(item, dict):
            continue
        lat, lon, seen = (number(item.get(k)) for k in ('lat', 'lon', 'seen_pos'))
        if lat is None or lon is None or seen is None or not 0 <= seen <= 60 or not -90 <= lat <= 90 or not -180 <= lon <= 180:
            continue
        km = distance(*centre, lat, lon)
        if km > 50:
            continue
        alt, speed = number(item.get('alt_baro')), number(item.get('gs'))
        rows.append({'flight': clean(item.get('flight') or item.get('r') or item.get('hex')),
                     'type': clean(item.get('t')), 'km': round(km, 1),
                     'alt_m': round(alt * .3048) if alt is not None else None,
                     'kmh': round(speed * 1.852) if speed is not None and speed >= 0 else None})
    return sorted(rows, key=lambda r: r['km'])[:200]


def fetch(centre, opener=urlopen):
    lat, lon = location(centre)
    url = 'https://api.adsb.lol/v2/lat/%.4f/lon/%.4f/dist/27' % (lat, lon)
    req = Request(url, headers={'User-Agent': 'HD-Satelit-Aircraft/1.0', 'Accept': 'application/json'})
    with opener(req, timeout=10) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(INVALID)
    return parse(data, centre)


class Client:
    def __init__(self, fetcher=fetch, clock=time.monotonic, launch=None):
        self.fetcher, self.clock = fetcher, clock
        self.launch = launch or self._launch
        self.lock = threading.Lock()
        self.rows, self.message, self.busy = [], '', False
        self.key, self.next, self.updated = None, 0, None
        self.pending = None

    def _launch(self, fn):
        threading.Thread(target=fn, name='hds-aircraft', daemon=True).start()

    def refresh(self, centre):
        try:
            key = location(centre)
        except ValueError:
            with self.lock:
                self.rows, self.message, self.updated, self.key = [], LOCATION, None, None
                self.pending = None
            return
        with self.lock:
            if self.busy:
                if key != self.key:
                    self.pending, self.key, self.rows, self.updated = key, None, [], None
                return
            if key == self.key and self.clock() < self.next:
                return
            self.busy, self.key, self.message = True, key, WAIT
            self.rows, self.updated = [], None
            self.next = self.clock() + 300
        def work():
            rows, message, delay = [], '', 300
            try:
                rows = self.fetcher(key)
                message = '' if rows else EMPTY
            except HTTPError as e:
                message = QUOTA if e.code == 429 else NETWORK
                if e.code == 429:
                    try:
                        delay = max(300, min(86400, int((e.headers or {}).get('Retry-After', '3600'))))
                    except (ValueError, TypeError):
                        delay = 3600
            except (ValueError, json.JSONDecodeError):
                message = INVALID
            except Exception:
                message = NETWORK
            with self.lock:
                # A location removed while this request ran must not publish the old result.
                if self.key == key:
                    self.rows, self.message = rows, message
                    self.updated = self.clock() if rows or message == EMPTY else None
                    self.next = self.clock() + delay
                self.busy = False
                pending, self.pending = self.pending, None
            if pending is not None:
                self.refresh(pending)
        self.launch(work)

    def state(self):
        with self.lock:
            return {'rows': [dict(r) for r in self.rows], 'message': self.message, 'busy': self.busy,
                    'age_s': round(self.clock() - self.updated) if self.updated is not None else None,
                    'retry_s': max(0, math.ceil(self.next - self.clock())), 'source': SOURCE}


CLIENT = Client()


def antenna():
    from Components import HdsLocul
    return HdsLocul.grade()


def tr(text):
    import builtins
    return getattr(builtins, '_', lambda t: t)(text)


def text(state):
    rows = []
    for r in state['rows']:
        rows.append('%s %s | %.1f km | %s m | %s km/h' %
                    (r['flight'], r['type'], r['km'], r['alt_m'] if r['alt_m'] is not None else '?',
                     r['kmh'] if r['kmh'] is not None else '?'))
    return '\n'.join(([tr(state['message'])] if state['message'] else []) + rows)
