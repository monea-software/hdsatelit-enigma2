# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Localitati meteo: GeoNames reale pentru cautari noi si identificatori vechi pastrati."""
import builtins
from collections import OrderedDict
from gettext import gettext
from html import unescape
from html.parser import HTMLParser
import json
import math
import re
import threading
import time
import unicodedata
from urllib.parse import urlencode
from urllib.request import Request, urlopen

_SEARCH = 'https://geocoding-api.open-meteo.com/v1/search'
_GET = 'https://geocoding-api.open-meteo.com/v1/get'
_LIMIT = 512 * 1024
_TIMEOUT = 2.5
_CACHE = OrderedDict()
_LOCK = threading.RLock()


def _tr(text):
    return getattr(builtins, '_', gettext)(text)


def _http(url):
    request = Request(url, headers={'User-Agent':'HDSatelit-Weather/0.8'})
    with urlopen(request, timeout=_TIMEOUT) as response:
        data = response.read(_LIMIT + 1)
    if len(data) > _LIMIT:
        raise ValueError('raspuns de localizare prea mare')
    return data.decode('utf-8', 'replace')


def _json(url):
    data = json.loads(_http(url))
    if not isinstance(data, dict) or data.get('error'):
        raise ValueError('raspuns de localizare invalid')
    return data


def _cached(key, factory):
    with _LOCK:
        item = _CACHE.get(key)
        if item is not None and time.monotonic() - item[0] < 86400:
            _CACHE.move_to_end(key)
            return item[1]
    value = factory()
    with _LOCK:
        _CACHE[key] = (time.monotonic(), value)
        while len(_CACHE) > 128:
            _CACHE.popitem(last=False)
    return value


def _number(value):
    text = str(value or '')
    return text if re.fullmatch(r'[1-9][0-9]{0,9}', text) and int(text) <= 0xffffffff else ''


def _location(row):
    if not isinstance(row, dict) or not _number(row.get('id')):
        raise ValueError('identificator GeoNames lipsa')
    name = ', '.join(dict.fromkeys(str(row[key]).strip() for key in ('name','admin1','country') if row.get(key)))
    lat, lon = float(row['latitude']), float(row['longitude'])
    if not name or not math.isfinite(lat) or not math.isfinite(lon) or not -90<=lat<=90 or not -180<=lon<=180:
        raise ValueError('coordonate de localitate nevalide')
    return name, lon, lat


def _rows(query):
    data = _json(_SEARCH + '?' + urlencode({'name':query,'language':'en','count':20,'format':'json'}))
    rows = data.get('results', [])
    if not isinstance(rows, list):
        raise ValueError('lista de localitati invalida')
    return [{key:row[key] for key in ('id','name','admin1','country','latitude','longitude') if key in row} for row in rows[:20] if isinstance(row,dict)]


def get_woeid_from_yahoo(search_string):
    """Forma veche count/i:(ID,nume); ID-urile noi sunt explicit geonames:ID, nu WOEID fictive."""
    query = str(search_string or '').strip()
    if not query or len(query)>160:
        return {'error':_tr('No matching place names found')}
    try:
        result = {}
        for row in _cached(('search',query.casefold()), lambda:_rows(query)):
            try:
                location = _location(row)
                identifier = 'geonames:' + _number(row['id'])
            except (KeyError,TypeError,ValueError,OverflowError):
                continue
            if identifier not in [item[0] for item in result.values()]:
                result[len(result)] = (identifier,location[0])
                with _LOCK:
                    _CACHE[('id',identifier)] = (time.monotonic(),location)
                    while len(_CACHE)>128:
                        _CACHE.popitem(last=False)
        if not result:
            return {'error':_tr('No matching place names found')}
        result['count'] = len(result)
        return result
    except (OSError,ValueError,TypeError,KeyError):
        return {'error':_tr('Could not connect to server')}


class _Place(HTMLParser):
    def __init__(self):
        HTMLParser.__init__(self)
        self.hidden = 0
        self.tokens = []
        self.title = False
        self.titles = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script','style'):
            self.hidden += 1
        if tag=='title':
            self.title = True

    def handle_endtag(self, tag):
        if tag in ('script','style'):
            self.hidden = max(0,self.hidden-1)
        if tag=='title':
            self.title = False

    def handle_data(self, data):
        if not self.hidden and data.strip():
            if self.title:
                self.titles.append(data.strip())
            self.tokens.append(data.strip())


def _norm(value):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(value)).casefold() if not unicodedata.combining(c)).strip()


def _old_location(identifier):
    page = _http('https://www.flickr.com/places/info/' + identifier)
    parser = _Place();parser.feed(page)
    matched = any(value=='WOEID:' and index+1<len(parser.tokens) and parser.tokens[index+1]==identifier for index,value in enumerate(parser.tokens))
    title = ' '.join(parser.titles)
    prefix = 'Flickr Geo API Explorer: '
    if not matched or not title.startswith(prefix):
        raise ValueError('WOEID negasit')
    name = unescape(title[len(prefix):]).strip()
    if not name or len(name)>160:
        raise ValueError('nume WOEID lipsa')
    latitudes = {float(value) for value in re.findall(r'\blatitude["\']?\s*[:=]\s*["\']?(-?\d+(?:\.\d+)?)',unescape(page),re.I)}
    longitudes = {float(value) for value in re.findall(r'\blongitude["\']?\s*[:=]\s*["\']?(-?\d+(?:\.\d+)?)',unescape(page),re.I)}
    bounds = len(latitudes)==2 and len(longitudes)==2 and all(-90<=v<=90 for v in latitudes) and all(-180<=v<=180 for v in longitudes)
    candidates = {}
    for row in _rows(name):
        try:
            location = _location(row)
        except (KeyError,TypeError,ValueError,OverflowError):
            continue
        _,lon,lat = location
        if bounds:
            west,east = min(longitudes),max(longitudes)
            inside_lon = west<=lon<=east if east-west<=180 else lon<=west or lon>=east
            accepted = min(latitudes)<=lat<=max(latitudes) and inside_lon
        else:
            accepted = _norm(row.get('name',''))==_norm(name)
        if accepted:
            candidates[_number(row['id'])] = location
    if len(candidates)!=1:
        raise ValueError('WOEID fara localitate unica')
    return next(iter(candidates.values()))


def resolve_location(identifier):
    """Nume,longitudine,latitudine, numai din date geografice verificate; poate face I/O."""
    value = str(identifier or '').strip()
    if value.startswith('geonames:'):
        number = _number(value[9:])
        if not number:
            raise ValueError('identificator GeoNames nevalid')
        def fetch():
            row = _json(_GET + '?' + urlencode({'id':number,'language':'en'}))
            if _number(row.get('id'))!=number:
                raise ValueError('identificator GeoNames diferit')
            return _location(row)
        return _cached(('id',value),fetch)
    number = _number(value)
    if not number:
        raise ValueError('identificator de localitate nevalid')
    return _cached(('id',number),lambda:_old_location(number))
