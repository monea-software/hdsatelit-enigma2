# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Local HLS streams: one remuxing process per channel, with independent clients."""
from collections import OrderedDict, deque
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import math
import http.client
import json
import socket
from socketserver import TCPServer
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit, urljoin
import uuid

HOST = '127.0.0.1'
PORT = 7654
_CACHE_LIMIT = 4 * 1024 * 1024 * 1024
_RESERVE = 64 * 1024 * 1024
_ID = re.compile(r'[^\x00-\x20\x7f]{1,256}\Z')
_SCHEME = re.compile(r'[a-z][a-z0-9+.-]{0,31}\Z')
_SEGMENT = re.compile(r'seg[0-9]{9}\.ts\Z')
STARTUP_SECONDS = 20.0


class StartupRequest:
    """A single player request, never the proxy's common channel."""

    def __init__(self, source):
        self.source = source
        self.token = uuid.uuid4().hex
        self.started = time.monotonic()
        self.lock = threading.RLock()
        self.connection = None
        self.socket = None
        self.state = 'waiting'
        self.http = None
        self.reason = None
        self.claimed = False

    def snapshot(self):
        with self.lock:
            return dict(state=self.state, http=self.http, reason=self.reason)

    def finish(self, state, code=None, reason=None):
        with self.lock:
            if self.state in ('cancelled', 'failed', 'playing'):
                return
            self.state, self.http, self.reason = state, code, reason

    def cancel(self):
        with self.lock:
            if self.state != 'failed':
                self.state = 'cancelled'
            upstream = self.socket
        # shutdown wakes getresponse/read; close alone does not interrupt recv.
        if upstream is not None:
            try:
                upstream.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


class StartupRelay:
    """Observes only the initial manifest; segments remain at the original proxy."""

    def __init__(self):
        self.requests = OrderedDict()
        self.lock = threading.RLock()
        self.describe = lambda request: request.snapshot()
        self.server = None
        self.thread = None

    def wrap(self, source):
        source = remote_url(source)
        with self.lock:
            if self.server is None:
                relay = self
                class Handler(BaseHTTPRequestHandler):
                    def setup(self):
                        super().setup()
                        self.connection.settimeout(STARTUP_SECONDS)
                    def send_response(self, *args, **kwargs):
                        self._hds_started = True
                        super().send_response(*args, **kwargs)
                    def do_GET(self):
                        relay.get(self)
                    def log_message(self, *args):
                        pass
                class StartupServer(_Server):
                    def server_bind(self):
                        # HTTPServer would uselessly look up reverse names on the UI thread.
                        TCPServer.server_bind(self)
                        self.server_name, self.server_port = self.server_address
                self.server = StartupServer((HOST, 0), Handler)
                self.thread = threading.Thread(target=self.server.serve_forever, name='hds-flux-start', daemon=True)
                self.thread.start()
            while len(self.requests) >= 64:
                _, old = self.requests.popitem(last=False)
                old.cancel()
            request = StartupRequest(source)
            self.requests[request.token] = request
            return 'http://%s:%d/startup/%s.m3u8' % (HOST, self.server.server_port, request.token)

    def find(self, url):
        try:
            parsed = urlsplit(url.split('|', 1)[0])
            if self.server is None or parsed.hostname != HOST or parsed.port != self.server.server_port:
                return None
            if not parsed.path.startswith('/startup/') or not parsed.path.endswith('.m3u8'):
                return None
            with self.lock:
                return self.requests.get(parsed.path[9:-5])
        except ValueError:
            return None

    def get(self, handler):
        path = urlsplit(handler.path).path
        if path.startswith('/startup-state/') and path.endswith('.json'):
            with self.lock:
                request = self.requests.get(path[15:-5])
            data = self.describe(request) if request else dict(state='unknown', http=None)
            return ProxyRegistry._reply(handler, 200, json.dumps(data, ensure_ascii=False).encode('utf-8'), 'application/json; charset=utf-8')
        request = self.find('http://%s:%d%s' % (HOST, self.server.server_port, handler.path))
        if request is None:
            return ProxyRegistry._reply(handler, 404, b'HTTP 404')
        with request.lock:
            if request.claimed and request.state in ('ready', 'playing'):
                handler.send_response(302)
                handler.send_header('Location', request.source)
                handler.send_header('Content-Length', '0')
                handler.send_header('Cache-Control', 'no-store')
                handler.end_headers()
                return
            if request.claimed or request.state == 'cancelled':
                return ProxyRegistry._reply(handler, 410, b'HTTP 410')
            request.claimed = True
        connection = None
        deadline = threading.Timer(max(0, STARTUP_SECONDS - (time.monotonic() - request.started)), lambda: (request.finish('failed'), request.cancel()))
        deadline.daemon = True
        deadline.start()
        try:
            parsed = urlsplit(request.source)
            remaining = STARTUP_SECONDS - (time.monotonic() - request.started)
            if remaining <= 0:
                raise TimeoutError()
            connection = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=remaining)
            with request.lock:
                request.connection = connection
                if request.state == 'cancelled':
                    return
            connection.connect()
            with request.lock:
                request.socket = connection.sock
                if request.state in ('cancelled', 'failed'):
                    return
            # Local HTTP proxy only; we do not follow redirects to the provider.
            headers = {k: v for k, v in handler.headers.items() if k.lower() not in ('host', 'connection', 'accept-encoding')}
            headers['Accept-Encoding'] = 'identity'
            connection.request('GET', parsed.path + ('?' + parsed.query if parsed.query else ''), headers=headers)
            response = connection.getresponse()
            if response.status >= 400:
                request.finish('failed', response.status)
                return ProxyRegistry._reply(handler, response.status, ('HTTP %d' % response.status).encode('ascii'))
            if response.status != 200:
                request.finish('failed')
                return ProxyRegistry._reply(handler, 502, b'HTTP 502')
            body = response.read(1024 * 1024 + 1)
            text = body.decode('utf-8-sig')
            if len(body) > 1024 * 1024 or not text.startswith('#EXTM3U'):
                request.finish('failed', 200)
                return ProxyRegistry._reply(handler, 502, b'HTTP 502')
            with request.lock:
                if request.state == 'cancelled':
                    return
            lines = []
            for line in text.splitlines():
                if line and not line.startswith('#'):
                    line = urljoin(request.source, line)
                elif line.startswith('#'):
                    line = re.sub(r'URI="([^"]+)"', lambda m: 'URI="%s"' % urljoin(request.source, m[1]), line)
                lines.append(line)
            request.finish('ready', 200)
            ProxyRegistry._reply(handler, 200, ('\n'.join(lines) + '\n').encode('utf-8'), 'application/vnd.apple.mpegurl')
        except (OSError, ValueError, UnicodeError, http.client.HTTPException):
            request.finish('failed')
            try:
                if not getattr(handler, '_hds_started', False):
                    ProxyRegistry._reply(handler, 504, b'HTTP 504')
            except OSError:
                pass
        finally:
            deadline.cancel()
            if connection is not None:
                connection.close()
            with request.lock:
                request.connection = None
                request.socket = None

    def shutdown(self):
        with self.lock:
            for request in self.requests.values():
                request.cancel()
            self.requests.clear()
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(2)
            self.server = None


class FluxError(RuntimeError):
    """Own diagnostic, without provider addresses or headers."""


def identifier(value):
    value = str(value)
    if not _ID.fullmatch(value):
        raise ValueError('identificator de canal nevalid')
    return value


def remote_url(value):
    value = str(value or '')
    parsed = urlsplit(value)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or any(ord(c) <= 32 or ord(c) == 127 for c in value):
        raise ValueError('adresa fluxului nu este HTTP/HTTPS')
    if len(value) > 16384:
        raise ValueError('adresa fluxului prea lunga')
    return value


def http_headers(values):
    result = {}
    if values is not None and not isinstance(values, dict):
        raise ValueError('antete HTTP nevalide')
    for key, value in (values or {}).items():
        key, value = str(key), str(value)
        if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]{1,80}", key) or any(c in value for c in '\r\n\x00'):
            raise ValueError('antet HTTP nevalid')
        result[key] = value
    if sum(len(k) + len(v) for k, v in result.items()) > 16384:
        raise ValueError('antete HTTP prea mari')
    return result


class Channel:
    def __init__(self, key, url='', provider=None, refresher=None, headers=None, refresh_on_failure=False, vod=False):
        self.key = identifier(key)
        self.url = remote_url(url) if url else ''
        self.provider = provider
        self.refresher = refresher
        self.headers = http_headers(headers)
        self.refresh_on_failure = bool(refresh_on_failure)
        self.vod = bool(vod)
        self.token = uuid.uuid4().hex
        self.reference = None
        self.path = None
        self.process = None
        self.worker = None
        self.ready = threading.Event()
        self.stop = threading.Event()
        self.cleaned = threading.Event()
        self.cleaned.set()
        self.closing = False
        self.lock = threading.RLock()
        self.error = None
        self.http_status = None
        self.complete = False
        self.produced_seconds = 0.0
        self.progress_at = time.monotonic()
        self.durations = {}
        self.recorded = OrderedDict()
        self.record_clients = 0
        self.touched = time.monotonic()
        self.failures = deque(maxlen=12)

    def playlist(self):
        with self.lock:
            return self._playlist()

    def _playlist(self):
        if self.path is None:
            return ''
        try:
            with (self.path / 'index.m3u8').open('r', encoding='utf-8') as source:
                text = source.read(1024 * 1024 + 1)
            if len(text) > 1024 * 1024 or not text.startswith('#EXTM3U'):
                return ''
            duration = None
            current = set()
            for line in text.splitlines():
                if line.startswith('#EXTINF:'):
                    duration = float(line.split(':', 1)[1].split(',', 1)[0])
                elif _SEGMENT.fullmatch(line) and duration is not None:
                    if math.isfinite(duration) and duration >= 0:
                        self.durations[line] = duration
                        current.add(line)
                    duration = None
            if not self.vod:
                self.durations = {name: self.durations[name] for name in current}
                for consumer in self.recorded.values():
                    consumer['segments'].intersection_update(current)
            return text
        except (OSError, UnicodeError, ValueError):
            return ''

    def seconds(self):
        with self.lock:
            return max((consumer['seconds'] for consumer in self.recorded.values()), default=0.0)

    def recording_complete(self):
        with self.lock:
            return bool(self.vod and self.complete and self.durations and any(set(self.durations).issubset(consumer['segments']) for consumer in self.recorded.values()))

    def served(self, consumer, segment):
        with self.lock:
            row = self.recorded.setdefault(consumer, dict(seconds=0.0, segments=set()))
            self.recorded.move_to_end(consumer)
            if segment not in row['segments']:
                row['segments'].add(segment)
                row['seconds'] += self.durations.get(segment, 0)
            while len(self.recorded) > 32:
                self.recorded.popitem(last=False)


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler):
        self.slots = threading.BoundedSemaphore(12)
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self.slots.acquire(False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class ProxyRegistry:
    def __init__(self, port=PORT, cache_parent=None, ffmpeg=None, max_active=4):
        self.port = int(port)
        self.cache_parent = cache_parent
        self.ffmpeg = ffmpeg
        self.max_active = max_active
        self.channels = OrderedDict()
        self.providers = OrderedDict()
        self.reference_factory = lambda text: text
        self.lock = threading.RLock()
        self._cache_lock = threading.Lock()
        self.server = None
        self.thread = None
        self.janitor = None
        self.cache = None
        self._owned_cache = None
        self._workers = set()
        self._cleanups = set()
        self.closed = threading.Event()

    def register_provider(self, scheme, resolver):
        if not _SCHEME.fullmatch(str(scheme)) or scheme in ('http', 'https', 'file') or not callable(resolver):
            raise ValueError('furnizor de flux nevalid')
        with self.lock:
            if scheme not in self.providers and len(self.providers) >= 16:
                raise FluxError('prea multi furnizori de flux')
            self.providers[scheme] = resolver

    def start(self):
        with self.lock:
            if self.server is not None:
                return self.port
            if self.closed.is_set():
                raise FluxError('serviciul de flux este inchis')
            registry = self
            class Handler(BaseHTTPRequestHandler):
                def setup(self):
                    super().setup()
                    self.connection.settimeout(15)
                def send_response(self, *args, **kwargs):
                    self._hds_started = True
                    super().send_response(*args, **kwargs)
                def do_GET(self):
                    registry._get(self)
                def do_HEAD(self):
                    registry._get(self, head=True)
                def log_message(self, *args):
                    pass
            server = _Server((HOST, self.port), Handler)
            self.port = server.server_port
            self.server = server
            self.thread = threading.Thread(target=server.serve_forever, name='hds-flux-http', daemon=True)
            self.thread.start()
            self.janitor = threading.Thread(target=self._idle, name='hds-flux-curata', daemon=True)
            self.janitor.start()
            return self.port

    def local_url(self, key, record=None):
        self.start()
        url = 'http://%s:%d/auto/%s.m3u8' % (HOST, self.port, quote(identifier(key), safe=''))
        return url + '?' + urlencode({'record': record}) if record else url

    def lazy_url(self, provider, key, reference=None, record=None):
        if provider not in self.providers:
            raise ValueError('furnizor de flux necunoscut')
        key = identifier(key)
        with self.lock:
            channel = self.channels.get(key)
            if channel is None:
                channel = self._new(Channel(key, provider=provider))
            elif channel.provider not in (None, provider):
                raise ValueError('identificator de canal folosit de alt furnizor')
            channel.provider = provider
            if reference is not None:
                channel.reference = str(reference)
            failed = channel.error is not None and channel.worker is not None and not channel.worker.is_alive()
            if failed:
                if not callable(channel.refresher):
                    channel.url = ''
                self.close_channel(key)
        return self.local_url(key, record)

    def _new(self, channel):
        if len(self.channels) >= 512:
            for key, old in tuple(self.channels.items()):
                if old.process is None and old.worker is None:
                    del self.channels[key]
                    break
            else:
                raise FluxError('prea multe canale de flux')
        self.channels[channel.key] = channel
        return channel

    def register(self, key, url='', provider=None, refresher=None, headers=None, refresh_on_failure=False, vod=False):
        key = identifier(key)
        candidate = Channel(key, url, provider, refresher, headers, refresh_on_failure, vod)
        with self.lock:
            old = self.channels.get(key)
            if old is not None and old.provider not in (None, provider) and provider is not None:
                raise ValueError('identificator de canal folosit de alt furnizor')
            if old is not None:
                with old.lock:
                    old.url = candidate.url or old.url
                    old.provider = provider or old.provider
                    old.refresher = refresher or old.refresher
                    if headers is not None:
                        old.headers = candidate.headers
                    old.refresh_on_failure = bool(refresh_on_failure)
                    old.vod = bool(vod)
                    old.touched = time.monotonic()
                channel = old
                if old.error is not None and old.worker is not None and not old.worker.is_alive():
                    self.close_channel(key)
            else:
                channel = self._new(candidate)
        return self.local_url(channel.key)

    def active_url(self, key):
        with self.lock:
            channel = self.channels.get(str(key))
            return self.local_url(channel.key) if channel is not None and channel.url and not channel.stop.is_set() else None

    def _resolve(self, channel):
        if channel.url:
            return channel.url
        if channel.refresher is not None:
            result = channel.refresher()
            channel.url = remote_url(result)
            return channel.url
        with self.lock:
            providers = [(channel.provider, self.providers[channel.provider])] if channel.provider in self.providers else list(self.providers.items())
        for name, resolver in providers:
            try:
                result = resolver(channel.key, self.reference_factory(channel.reference))
                if channel.url:
                    channel.provider = name
                    return channel.url
                if result:
                    parsed = urlsplit(str(result))
                    if parsed.hostname == HOST and parsed.port == self.port:
                        continue
                    channel.url = remote_url(result)
                    channel.provider = name
                    return channel.url
            except Exception as error:
                channel.failures.append(type(error).__name__)
        raise FluxError('furnizorul nu a dat adresa canalului')

    def _directory(self, channel):
        with self._cache_lock:
            if self.cache is None:
                parent = self.cache_parent() if callable(self.cache_parent) else self.cache_parent
                if self.closed.is_set():
                    raise FluxError('serviciul de flux este inchis')
                self.cache = Path(tempfile.mkdtemp(prefix='hds-flux-', dir=parent)).resolve()
                self._owned_cache = self.cache
            path = self.cache / channel.token
            path.mkdir(mode=0o700, exist_ok=True)
            return path

    def _begin(self, channel):
        with self.lock:
            with channel.lock:
                channel.touched = time.monotonic()
                if channel.closing:
                    raise FluxError('fluxul se inchide')
                if channel.worker is not None:
                    return
                active = sum(worker.is_alive() for worker in self._workers)
                if active >= self.max_active:
                    raise FluxError('limita fluxurilor simultane')
                channel.stop.clear()
                channel.ready.clear()
                channel.error = None
                channel.http_status = None
                channel.complete = False
                channel.durations.clear()
                channel.recorded.clear()
                channel.produced_seconds = 0.0
                channel.token = uuid.uuid4().hex
                channel.worker = threading.Thread(target=self._produce, args=(channel,), name='hds-flux-mux', daemon=True)
                self._workers.add(channel.worker)
                channel.worker.start()

    def _produce(self, channel):
        try:
            binary = self.ffmpeg or shutil.which('ffmpeg')
            if not binary:
                raise FluxError('motorul ffmpeg lipseste')
            path = self._directory(channel)
            channel.path = path
            if shutil.disk_usage(path).free < _RESERVE * 2:
                raise FluxError('spatiu insuficient pentru flux')
            for attempt in range(2):
                url = self._resolve(channel)
                if channel.stop.is_set():
                    return
                parsed = urlsplit(url)
                if parsed.hostname in (HOST, 'localhost', '::1') and parsed.port == self.port:
                    raise FluxError('adresa fluxului se intoarce in acelasi proxy')
                args = [binary, '-nostdin', '-hide_banner', '-loglevel', 'error', '-nostats', '-progress', 'pipe:2', '-fflags', '+genpts+discardcorrupt', '-rw_timeout', '12000000']
                if channel.headers:
                    args += ['-headers', ''.join('%s: %s\r\n' % item for item in channel.headers.items())]
                args += ['-i', url, '-map', '0:v:0?', '-map', '0:a:0?', '-c', 'copy', '-avoid_negative_ts', 'make_zero', '-f', 'hls', '-hls_time', '2', '-hls_segment_filename', str(path / 'seg%09d.ts')]
                if channel.vod:
                    args += ['-hls_playlist_type', 'event', '-hls_list_size', '0', '-hls_flags', 'temp_file+append_list' if attempt else 'temp_file']
                else:
                    args += ['-hls_list_size', '8', '-hls_delete_threshold', '2', '-hls_flags', 'delete_segments+temp_file+append_list' if attempt else 'delete_segments+temp_file']
                args += [str(path / 'index.m3u8')]
                process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                with channel.lock:
                    channel.process = process
                    channel.progress_at = time.monotonic()
                    if channel.stop.is_set():
                        process.terminate()
                for raw in iter(lambda: process.stderr.readline(4097), b''):
                    if len(raw) > 4096:
                        continue
                    line = raw.decode('utf-8', 'replace').strip()
                    status = re.search(r'(?:HTTP error|Server returned)\s+([45][0-9]{2})', line, re.I)
                    if status:
                        channel.failures.append('HTTP ' + status[1])
                        starting = not channel.ready.is_set() and not channel.playlist()
                        if starting and (attempt or not channel.refresh_on_failure or not callable(channel.refresher)):
                            with channel.lock:
                                channel.http_status = int(status[1])
                                channel.error = 'HTTP ' + status[1]
                                channel.ready.set()
                        # Known error does not wait for process exit.
                        if starting:
                            process.terminate()
                    elif 'No space left on device' in line:
                        channel.failures.append('spatiu insuficient')
                    elif 'Unknown decoder' in line or 'Unknown encoder' in line:
                        channel.failures.append('codec indisponibil')
                    elif 'Invalid data found' in line:
                        channel.failures.append('date media nevalide')
                    if line.startswith('out_time_us='):
                        try:
                            seconds = int(line.split('=', 1)[1]) / 1000000.0
                            if math.isfinite(seconds) and seconds >= 0:
                                if seconds > channel.produced_seconds:
                                    channel.progress_at = time.monotonic()
                                channel.produced_seconds = seconds
                        except ValueError:
                            pass
                    if channel.playlist():
                        channel.ready.set()
                    if channel.stop.is_set():
                        process.terminate()
                result = process.wait()
                process.stderr.close()
                with channel.lock:
                    channel.process = None
                    text = channel.playlist()
                    channel.complete = result == 0 and '#EXT-X-ENDLIST' in text and not channel.stop.is_set()
                if channel.complete or channel.stop.is_set() or not result:
                    break
                if attempt or not channel.refresh_on_failure or not callable(channel.refresher):
                    raise FluxError('remuxarea fluxului a esuat' + (': ' + channel.failures[-1] if channel.failures else ''))
                channel.url = remote_url(channel.refresher())
            if not channel.playlist() and not channel.stop.is_set():
                raise FluxError('flux fara segmente HLS')
        except Exception as error:
            channel.error = str(error) if isinstance(error, FluxError) else type(error).__name__
        finally:
            with channel.lock:
                process = channel.process
            if process is not None:
                try:
                    if process.poll() is None:
                        process.terminate()
                        try:
                            process.wait(1)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(1)
                    process.stderr.close()
                except (OSError, subprocess.TimeoutExpired):
                    pass
                channel.process = None
            channel.ready.set()
            with self.lock:
                self._workers.discard(threading.current_thread())
            if channel.stop.is_set():
                self._release_files(channel)

    def _get(self, request, head=False):
        parsed = urlsplit(request.path)
        query = parse_qs(parsed.query)
        record = query.get('record', [None])[0]
        if record and not re.fullmatch(r'[a-f0-9]{32}', record):
            return self._reply(request, 400, b'Identificator de inregistrare nevalid', head=head)
        try:
            if parsed.path.startswith('/auto/') and parsed.path.endswith('.m3u8'):
                key = identifier(unquote(parsed.path[6:-5]))
                with self.lock:
                    channel = self.channels.get(key) or self._new(Channel(key))
                if channel.closing and not channel.cleaned.wait(4):
                    return self._reply(request, 503, b'Fluxul se inchide', head=head)
                self._begin(channel)
                if not channel.ready.wait(18) or channel.error:
                    message = 'Flux indisponibil: ' + (channel.error or 'asteptarea sursei a expirat')
                    return self._reply(request, channel.http_status or 503, message.encode('utf-8'), head=head)
                with channel.lock:
                    text = channel.playlist()
                    if not text:
                        return self._reply(request, 503, b'Lista HLS indisponibila', head=head)
                    lines = []
                    for line in text.splitlines():
                        if _SEGMENT.fullmatch(line):
                            line = '/media/%s/%s' % (channel.token, line)
                            if record:
                                line += '?' + urlencode({'record': record})
                        lines.append(line)
                return self._reply(request, 200, ('\n'.join(lines) + '\n').encode('utf-8'), 'application/vnd.apple.mpegurl', head)
            parts = parsed.path.split('/')
            if len(parts) == 4 and parts[1] == 'media' and re.fullmatch(r'[a-f0-9]{32}', parts[2]) and _SEGMENT.fullmatch(parts[3]):
                with self.lock:
                    channel = next((ch for ch in self.channels.values() if ch.token == parts[2]), None)
                if channel is None or channel.path is None:
                    return self._reply(request, 404, b'Flux inexistent', head=head)
                channel.touched = time.monotonic()
                file = channel.path / parts[3]
                try:
                    with file.open('rb') as source:
                        size = os.fstat(source.fileno()).st_size
                        request.send_response(200)
                        request.send_header('Content-Type', 'video/mp2t')
                        request.send_header('Content-Length', str(size))
                        request.end_headers()
                        if not head:
                            shutil.copyfileobj(source, request.wfile, 65536)
                            request.wfile.flush()
                    if record and not head:
                        with channel.lock:
                            channel.served(record, parts[3])
                    return
                except FileNotFoundError:
                    return self._reply(request, 404, b'Segment expirat', head=head)
            return self._reply(request, 404, b'Ruta inexistenta', head=head)
        except (BrokenPipeError, ConnectionResetError):
            return
        except (ValueError, RuntimeError, OSError):
            if getattr(request, '_hds_started', False):
                request.close_connection = True
                return
            return self._reply(request, 503, b'Flux indisponibil', head=head)

    @staticmethod
    def _reply(request, code, data, content_type='text/plain; charset=utf-8', head=False):
        request.send_response(code)
        request.send_header('Content-Type', content_type)
        request.send_header('Content-Length', str(len(data)))
        request.send_header('Cache-Control', 'no-store')
        request.end_headers()
        if not head:
            request.wfile.write(data)

    @contextmanager
    def recording_client(self, key):
        with self.lock:
            channel = self.channels.get(str(key))
            if channel is None:
                raise ValueError('canal inexistent')
            channel.record_clients += 1
        try:
            yield channel
        finally:
            with channel.lock:
                channel.record_clients = max(0, channel.record_clients - 1)

    def _release_files(self, channel):
        with channel.lock:
            path = channel.path
            channel.path = None
            channel.worker = None
        if path is not None and self.cache is not None and path.resolve().parent == self.cache:
            shutil.rmtree(path, ignore_errors=True)

    def close_channel(self, key, drop=False):
        with self.lock:
            channel = self.channels.pop(str(key), None) if drop else self.channels.get(str(key))
        if channel is None:
            return
        with channel.lock:
            if channel.closing:
                return
            channel.closing = True
            channel.cleaned.clear()
            channel.stop.set()
            process = channel.process
        if process is not None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
        worker = channel.worker
        def finish():
            try:
                if worker is not None and worker is not threading.current_thread():
                    worker.join(2)
                    if worker.is_alive() and process is not None:
                        try:
                            process.kill()
                        except ProcessLookupError:
                            pass
                        worker.join(1)
                if worker is None or not worker.is_alive():
                    self._release_files(channel)
            finally:
                with channel.lock:
                    channel.closing = False
                    channel.cleaned.set()
                with self.lock:
                    self._cleanups.discard(threading.current_thread())
        cleanup = threading.Thread(target=finish, name='hds-flux-opreste', daemon=True)
        with self.lock:
            self._cleanups.add(cleanup)
        cleanup.start()

    def _idle(self):
        while not self.closed.wait(5):
            with self.lock:
                channels = list(self.channels.values())
            for channel in channels:
                try:
                    stale = time.monotonic() - channel.touched > (3600 if channel.vod else 90)
                    if not channel.record_clients and stale:
                        self.close_channel(channel.key, drop=True)
                    elif channel.process is not None and time.monotonic() - channel.progress_at > 30:
                        channel.failures.append('sursa blocata')
                        try:
                            channel.process.terminate()
                        except ProcessLookupError:
                            pass
                    elif channel.path is not None:
                        size = sum(f.stat().st_size for f in channel.path.iterdir() if f.is_file())
                        if size > _CACHE_LIMIT or shutil.disk_usage(channel.path).free < _RESERVE:
                            channel.error = 'Spatiu insuficient pentru flux'
                            self.close_channel(channel.key)
                except OSError:
                    continue

    def shutdown(self):
        self.closed.set()
        with self.lock:
            keys = list(self.channels)
        for key in keys:
            self.close_channel(key, drop=True)
        with self.lock:
            cleanups = tuple(self._cleanups)
        for cleanup in cleanups:
            cleanup.join(4)
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
        for thread in (self.thread, self.janitor):
            if thread is not None and thread is not threading.current_thread():
                thread.join(2)
        if self.cache is not None and self._owned_cache is not None and self.cache.resolve() == self._owned_cache:
            shutil.rmtree(self.cache, ignore_errors=True)
