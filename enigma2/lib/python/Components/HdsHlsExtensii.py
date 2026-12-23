# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""One segment of look-ahead for live TS playlists served by a local extension."""

from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from queue import Empty, Full, Queue
import re
import socket
from socketserver import TCPServer
import threading
from time import monotonic
from urllib.parse import urljoin, urlsplit

BLOCK = 65536
TIMEOUT = 15
LOCAL = "127.0.0.1"


def prepare(nav, ref):
    source, sep, suffix = ref.getPath().partition("|")
    url = urlsplit(source)
    if (url.scheme != "http" or url.hostname not in (LOCAL, "localhost") or not url.port
            or not re.fullmatch(r"/alkuds-hls/[^/]+/root\.m3u8", url.path)):
        return ref
    from enigma import eServiceReference
    native = eServiceReference(ref.toString())
    relay = Relay(url, getattr(nav, "hdsGeneratieZap", 0))
    try:
        native.setPath(url._replace(netloc=relay.address).geturl() + sep + suffix)
        threading.Thread(target=relay.run, daemon=True).start()
    except Exception:
        relay.server_close()
        raise
    nav._hdsHlsExtensii = relay
    return native


class Segment:
    def __init__(self, path):
        self.path = path
        # Backpressure at 2 MiB, even for a response without Content-Length.
        self.chunks = Queue(maxsize=32)
        self.done = threading.Event()
        self.claimed = False
        self.cancelled = False
        self.elapsed = None

    def put(self, chunk):
        deadline = monotonic() + TIMEOUT
        while not self.cancelled and monotonic() < deadline:
            try:
                self.chunks.put(chunk, timeout=.2)
                return
            except Full:
                pass
        self.cancelled = True
        raise TimeoutError()

    def get(self):
        while not self.cancelled:
            try:
                return self.chunks.get(timeout=.2)
            except Empty:
                if self.done.is_set() and self.chunks.empty():
                    break
        return None


class Relay(ThreadingHTTPServer):
    # Avoid a hostname lookup on the UI thread.
    server_bind = TCPServer.server_bind

    def __init__(self, url, generation):
        self.generatie = generation
        self.notice = ""
        self.warned_at = None
        self.origin = url
        self.root = url.path + ("?" + url.query if url.query else "")
        self.lock = threading.Lock()
        self.stopped = False
        self.sockets = set()
        self.window = {}
        self.previous = {}
        self.last = self.pending = None
        super().__init__((LOCAL, 0), Handler)
        self.address = "%s:%d" % self.server_address
        self.timeout = .1

    def run(self):
        try:
            while not self.stopped:
                self.handle_request()
        finally:
            self.server_close()

    def stop(self):
        with self.lock:
            self.stopped = True
            if self.pending:
                self.pending.cancelled = True
            self.pending = None
            active = list(self.sockets)
        for sock in active:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    @contextmanager
    def fetch(self, path, headers, method="GET", ahead=False):
        conn = HTTPConnection(LOCAL, self.origin.port, timeout=TIMEOUT)
        try:
            conn.connect()
            sock = conn.sock
            with self.lock:
                if self.stopped:
                    raise ConnectionAbortedError()
                self.sockets.add(sock)
            try:
                conn.request(method, path, headers=headers)
                if ahead:
                    # Some relays hold back even the HTTP headers until the
                    # complete TS has arrived. Give the current GET priority.
                    with self.lock:
                        self.schedule(headers)
                with conn.getresponse() as response:
                    yield response
            finally:
                with self.lock:
                    self.sockets.discard(sock)
        finally:
            conn.close()

    def playlist(self, data, headers):
        # The extension still owns keys, variant playlists and byte ranges.
        base = self.origin.geturl()
        live = b"#EXT-X-ENDLIST" not in data and b"#EXT-X-BYTERANGE" not in data
        lines = []
        segments = []
        duration = None
        for line in data.decode("utf-8").splitlines():
            if line.startswith("#EXTINF:"):
                try:
                    duration = float(line[8:].split(",", 1)[0])
                except ValueError:
                    duration = None
            elif line.startswith("#"):
                line = re.sub(r'\bURI="([^"]+)"', lambda m: 'URI="%s"' % urljoin(base, m[1]), line)
            elif line.strip():
                line = urljoin(base, line.strip())
                url = urlsplit(line)
                if (live and duration and 0 < duration < 3600 and url.scheme == "http"
                        and url.netloc == self.origin.netloc and url.path.endswith(".ts")
                        and url.path.rpartition("/")[0] == self.origin.path.rpartition("/")[0]):
                    path = url.path + ("?" + url.query if url.query else "")
                    segments.append((path, duration))
                    line = url._replace(netloc=self.address).geturl()
                duration = None
            lines.append(line)
        with self.lock:
            self.previous = self.window
            self.window = {path: (duration, segments[i+1][0] if i+1 < len(segments) else None)
                           for i, (path, duration) in enumerate(segments)}
            # At the live edge the next segment may only appear on refresh.
            self.schedule(headers)
        return ("\n".join(lines) + "\n").encode()

    def schedule(self, headers):
        # Called under the lock. Never accumulate a queue on a seek or zap.
        target = self.window.get(self.last, (None, None))[1]
        if self.stopped or not target or target == self.last:
            return
        if self.pending and (not self.pending.done.is_set() or self.pending.path == target):
            return
        slot = self.pending = Segment(target)
        try:
            threading.Thread(target=self.prefetch, args=(slot, headers), daemon=True).start()
        except RuntimeError:
            self.pending = None

    def prefetch(self, slot, headers):
        try:
            start = monotonic()
            with self.fetch(slot.path, headers) as r:
                if r.status != 200:
                    return
                slot.size = r.length
                slot.mime = r.getheader("Content-Type", "video/mp2t")
                elapsed = monotonic() - start
                while not self.stopped and not slot.cancelled:
                    start = monotonic()
                    chunk = r.read(BLOCK)
                    elapsed += monotonic() - start
                    if not chunk:
                        if not r.length:
                            slot.elapsed = elapsed
                        break
                    slot.put(chunk)
        except (OSError, HTTPException):
            pass  # The player will fetch this segment normally.
        finally:
            slot.done.set()
            try:
                slot.chunks.put_nowait(None)
            except Full:
                pass

    @property
    def message(self):
        return self.notice if self.warned_at is not None and monotonic() - self.warned_at < 15 else ""

    def measured(self, elapsed, duration):
        if self.stopped or elapsed <= duration:
            return
        from twisted.internet import reactor
        reactor.callFromThread(self.warn)

    def warn(self):
        if self.stopped or (self.warned_at is not None and monotonic() - self.warned_at < 60):
            return
        from Screens.Toast import Toast
        self.warned_at = monotonic()
        self.notice = _("Sursa trimite imaginea prea încet. Redarea se poate întrerupe chiar dacă receptorul funcționează normal.")
        Toast.instance.showToast(self.notice, Toast.instance.TYPE_WARNING, 6)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, mime):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def buffered(self, slot, duration, headers):
        # Do not wait for the full segment if playback catches up.
        try:
            chunk = slot.get()
            if not chunk or slot.cancelled or (slot.done.is_set() and slot.elapsed is None):
                return False
            self.send_response(200)
            self.send_header("Content-Type", slot.mime)
            if slot.size is not None:
                self.send_header("Content-Length", str(slot.size))
            self.end_headers()
            while chunk and not self.server.stopped:
                self.wfile.write(chunk)
                chunk = slot.get()
            if slot.elapsed is not None:
                self.server.measured(slot.elapsed, duration)
            return True
        finally:
            slot.cancelled = True
            with self.server.lock:
                if self.server.pending is slot:
                    self.server.pending = None
                    self.server.schedule(headers)

    def do_GET(self):
        relay = self.server
        path = self.path
        root = path == relay.root
        headers = {k: self.headers[k] for k in ("User-Agent", "Referer", "Cookie", "Authorization") if k in self.headers}
        full = self.command == "GET" and self.headers.get("Range", "bytes=0-") == "bytes=0-"
        with relay.lock:
            entry = relay.window.get(path) or relay.previous.get(path)
            if relay.stopped or (not root and not entry):
                self.send_error(404)
                return
            slot = None
            if entry and full:
                relay.last = path
                if relay.pending and relay.pending.path == path and not relay.pending.claimed:
                    slot = relay.pending
                    slot.claimed = True
        try:
            if slot and (self.buffered(slot, entry[0], headers) or relay.stopped):
                return
            if not full and "Range" in self.headers:
                headers["Range"] = self.headers["Range"]
            start = monotonic()
            with relay.fetch(path, headers, self.command, ahead=entry and full) as r:
                if root and full and r.status == 200:
                    data = relay.playlist(r.read(), headers)
                    self.reply(data, "application/vnd.apple.mpegurl")
                    return
                track = entry and full and r.status == 200
                elapsed = monotonic() - start
                self.send_response(r.status)
                for key in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Location"):
                    if r.getheader(key):
                        self.send_header(key, r.getheader(key))
                self.end_headers()
                while not relay.stopped:
                    start = monotonic()
                    chunk = r.read1(BLOCK)
                    elapsed += monotonic() - start
                    if not chunk:
                        if track and not r.length:
                            relay.measured(elapsed, entry[0])
                        break
                    self.wfile.write(chunk)
        except (OSError, HTTPException, ValueError):
            if not relay.stopped and not getattr(self, "_headers_sent", False):
                self.send_error(502)

    def end_headers(self):
        self._headers_sent = True
        super().end_headers()

    do_HEAD = do_GET
