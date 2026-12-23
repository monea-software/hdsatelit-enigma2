# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Fetch only the selected YouTube caption track; the native subtitle widget owns display and translation."""
import html
import json
import threading
from urllib.parse import unquote, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

MAX_BODY = 1536 * 1024
MAX_CUES = 20000


def caption_url(value, fmt='vtt'):
    url = urlsplit(value)
    if url.scheme not in ('http', 'https') or not url.hostname:
        raise ValueError('Invalid caption URL')
    args = [field for field in url.query.split('&') if field and unquote(field.split('=',1)[0]) != 'fmt']
    return urlunsplit((url.scheme, url.netloc, url.path, '&'.join(args + ['fmt=' + fmt]), ''))


def fetch(value):
    with urlopen(Request(value), timeout=15) as response:
        data = response.read(MAX_BODY + 1)
        if len(data) > MAX_BODY:
            raise ValueError('Caption response is too large')
        return data


def cues(data):
    if len(data) > MAX_BODY:
        raise ValueError('Caption response is too large')
    text = data.decode('utf-8-sig', 'replace')
    if text.lstrip().startswith('WEBVTT'):
        from Components.HdsSubtitrariFilm import citesteVtt, pentruNucleu
        return pentruNucleu(citesteVtt(text))[:MAX_CUES]
    result = []
    if text.lstrip().startswith('{'):
        for event in json.loads(text).get('events') or []:
            start = int(event.get('tStartMs') or 0)
            end = start + int(event.get('dDurationMs') or 0)
            value = ''.join(str(s.get('utf8') or '') for s in event.get('segs') or [])
            if value.strip() and end > start:
                result.append((start, end, value[:1000], False))
    else:
        root = ET.fromstring(text)
        for item in root.iter():
            if item.tag == 'text':
                start = int(float(item.get('start') or 0) * 1000)
                end = start + int(float(item.get('dur') or 0) * 1000)
            elif item.tag == 'p':
                start = int(item.get('t') or 0)
                end = start + int(item.get('d') or 0)
            else:
                continue
            value = html.unescape(''.join(item.itertext()))
            if value.strip() and end > start:
                result.append((start, end, value[:1000], False))
    return sorted(result, key=lambda e:e[0])[:MAX_CUES]


def spoken(data):
    if len(data) > MAX_BODY:
        raise ValueError('Caption response is too large')
    from Components.HdsRepliciAvans import RAMANE_S, dinCuvinte, dinJson3
    try:
        lines = dinCuvinte(dinJson3(data))
    except (ValueError, TypeError, AttributeError):
        return []
    result = []
    for i, (start, end, text) in enumerate(lines[:MAX_CUES]):
        end += RAMANE_S
        if i + 1 < len(lines):
            end = min(end, max(start + 0.3, lines[i + 1][0] - 0.08))
        result.append((int(start * 1000), int(end * 1000), text, False))
    return result


class Captions:
    def __init__(self, tracks, download=None):
        self.tracks = list(tracks)[:30]
        self.download = download or fetch
        self.cache = {}
        self.pending = None
        self.stopped = False

    def request(self, index):
        if self.stopped or not 0 <= index < len(self.tracks) or self.pending is not None or index in self.cache:
            return
        result = []
        self.pending = index, result
        url = self.tracks[index]['url']
        automatic = bool(self.tracks[index].get('automate'))
        def work():
            try:
                # AVA2112A: automatic captions roll, each line shown twice and cut anywhere; with the time of every word they
                # become whole lines, each at its own moment
                lines = []
                if automatic:
                    try:
                        lines = spoken(self.download(caption_url(url, 'json3')))
                    except Exception as error:
                        print('[HdsYouTube] captions word by word: %s' % type(error).__name__)
                lines = lines or cues(self.download(caption_url(url)))
                if not lines:
                    raise ValueError('No caption cues')
                value = lines, None
            except Exception as error:
                value = [], type(error).__name__
            if not self.stopped:
                result.append(value)
        worker = threading.Thread(target=work, name='HdsYouTubeCaptions')
        worker.daemon = True
        worker.start()

    def ready(self):
        if self.pending is None or not self.pending[1]:
            return None
        index, result = self.pending
        self.pending = None
        lines, error = result[0]
        if len(self.cache) >= 2:
            self.cache.pop(next(iter(self.cache)), None)
        self.cache[index] = lines
        return index, lines, error

    def stop(self):
        self.stopped = True
