# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Private native DASH/license bridge; account data stays on this receiver."""
import http.server
import copy
import re
import secrets
import threading
import time
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.error import HTTPError
from xml.etree import ElementTree as ET

MAX_MANIFEST = 4 * 1024 * 1024
MAX_SEGMENT = 64 * 1024 * 1024
MAX_LICENSE = 1024 * 1024
MAX_ASSETS = 16384
MAX_TEMPLATES = 4096
_TEMPLATE = re.compile(r"\$(RepresentationID|Number|Bandwidth|Time)(?:%0([1-9][0-9]?)d)?\$|\$\$")
_RANGE = re.compile(r"bytes=[0-9]{1,16}-[0-9]{0,16}\Z")
# The served manifest must begin with <MPD xmlns="urn:mpeg:dash:schema:mpd:2011">.
# With a prefixed root (ns0:MPD) the GStreamer type finder reports plain XML and
# the film never starts; before, this held only when HdsDashChoices was imported.
ET.register_namespace("", "urn:mpeg:dash:schema:mpd:2011")
ET.register_namespace("cenc", "urn:mpeg:cenc:2013")


def N_(text):
    return text


class Error(Exception):
    pass


def address(url):
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None
            or parts.password is not None or parts.fragment or any(ord(c) < 33 for c in url)):
        raise Error(N_("Adresa serviciului nu este validă."))
    return url


def origin(url):
    parts = urlsplit(url)
    return parts.scheme, parts.hostname, parts.port or 443


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Transport:
    def __init__(self, headers=None):
        # Credentials are scoped to an exact origin, never to a suffix or all CDNs.
        self.headers = {origin(address(url)): dict(values) for url, values in (headers or {}).items()}

    def get(self, url, byte_range=None, limit=MAX_SEGMENT):
        address(url)
        for _attempt in range(4):
            headers = dict(self.headers.get(origin(url), {}))
            headers["Accept-Encoding"] = "identity"
            if byte_range:
                if not _RANGE.fullmatch(byte_range):
                    raise Error(N_("Intervalul cerut nu este valid."))
                headers["Range"] = byte_range
            try:
                response = build_opener(NoRedirect()).open(Request(url, headers=headers), timeout=10)
            except HTTPError as error:
                response = error
            with response:
                status = response.code
                if status in (301, 302, 303, 307, 308):
                    url = address(urljoin(url, response.headers.get("Location", "")))
                    continue
                if status not in (200, 206):
                    raise Error(N_("Serviciul a refuzat cererea (HTTP %d).") % status)
                if response.headers.get("Content-Encoding", "identity").lower() not in ("", "identity"):
                    raise Error(N_("Răspunsul serviciului are un format neașteptat."))
                body = response.read(limit + 1)
                if len(body) > limit:
                    raise Error(N_("Răspunsul serviciului este prea mare."))
                meta = {k: response.headers[k] for k in ("Content-Type", "Content-Range", "Accept-Ranges") if k in response.headers}
                return status, body, meta, url
        raise Error(N_("Serviciul a redirecționat cererea de prea multe ori."))


class Bridge:
    """One playback owns one token, manifest map and license callback.

    The callback receives (message_type, challenge_bytes) and returns license
    bytes. It owns authentication, packaging, certificate and renewal policy.
    It is never exposed to the general web API.
    """
    def __init__(self, manifest, license_request, transport=None, max_height=None, manifest_filter=None, manifest_loader=None):
        self.manifest = address(manifest)
        self.license_request = license_request
        self.http = transport or Transport()
        self.max_height = max_height
        self.manifest_filter = manifest_filter
        # manifest_loader(transport) -> (DASH bytes, base URL), for services whose
        # films come in another manifest format (HLS through HdsServiciiHls).
        self.manifest_loader = manifest_loader
        self.templates = 0
        self.closed = threading.Event()
        self.lock = threading.Lock()
        self.manifest_lock = threading.Lock()
        self.license_lock = threading.Lock()
        self.assets = []
        self.asset_index = {}
        self.cached = None
        self.cached_until = 0
        self.token = secrets.token_hex(32)
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def setup(self):
                super().setup()
                self.connection.settimeout(10)

            def reply(self, status, body=b"", headers=None):
                if owner.closed.is_set():
                    return
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)

            def valid(self):
                return (not owner.closed.is_set() and self.headers.get("Host") == "127.0.0.1:%d" % owner.server.server_port
                    and not self.headers.get("Origin") and self.path.startswith(owner.prefix))

            def do_GET(self):
                if not self.valid():
                    return self.reply(404)
                try:
                    if self.path == owner.prefix + "manifest.mpd":
                        body = owner.mpd()
                        return self.reply(200, body, {"Content-Type": "application/dash+xml"})
                    remote = owner.resolve(self.path)
                    status, body, headers, _url = owner.http.get(remote, self.headers.get("Range"))
                    self.reply(status, body, headers)
                except Exception:
                    self.reply(502)

            def do_POST(self):
                if not self.valid() or self.path != owner.prefix + "license":
                    return self.reply(404)
                try:
                    if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
                        return self.reply(400)
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 7 < length <= 65535:
                        return self.reply(413)
                    body = self.rfile.read(length)
                    if len(body) != length or body[1:7] != b":Type:" or body[:1] not in (b"0", b"1", b"2", b"3"):
                        return self.reply(400)
                    if not owner.license_lock.acquire(blocking=False):
                        return self.reply(409)
                    try:
                        license_bytes = owner.license_request(int(body[:1]), body[7:])
                    finally:
                        owner.license_lock.release()
                    if not isinstance(license_bytes, bytes) or not 0 < len(license_bytes) <= MAX_LICENSE:
                        return self.reply(502)
                    self.reply(200, license_bytes, {"Content-Type": "application/octet-stream"})
                except Exception:
                    self.reply(502)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.handle_error = lambda *args: None
        self.server.daemon_threads = True
        self.server.timeout = 0.1
        self.prefix = "/hds-native/%s/" % self.token
        self.base = "http://127.0.0.1:%d" % self.server.server_port
        try:
            threading.Thread(target=self._run, name="HdsNativeMedia", daemon=True).start()
        except (RuntimeError, MemoryError):
            self.server.server_close()
            raise

    def _run(self):
        try:
            while not self.closed.is_set():
                self.server.handle_request()
        finally:
            self.server.server_close()

    def link(self):
        if self.closed.is_set():
            raise Error(N_("Redarea s-a închis."))
        return self.base + self.prefix + "manifest.mpd"

    def asset(self, url):
        address(url.replace("$$", "DOLLAR"))
        patterns = []
        for match in _TEMPLATE.finditer(url):
            if match.group(0) == "$$":
                patterns.append((match.span(), None))
            else:
                patterns.append((match.span(), match.group(1)))
        with self.lock:
            if url in self.asset_index:
                return self.base + self.asset_index[url]
            if len(self.assets) >= MAX_ASSETS or (patterns and self.templates >= MAX_TEMPLATES):
                raise Error(N_("Manifestul are prea multe adrese."))
            index = len(self.assets)
            # Keep templates in the local path so dashdemux substitutes them.
            tail = "/".join(m.group(0) for m in _TEMPLATE.finditer(url) if m.group(0) != "$$") or "data"
            local = self.prefix + "asset/%d/%s" % (index, tail)
            if not patterns:
                # A plain segment address (HLS lists thousands): exact path, no pattern to compile.
                self.assets.append((url, patterns, None))
                self.asset_index[url] = local
                return self.base + local
            self.templates += 1
            local_regex, last = "", 0
            for match in _TEMPLATE.finditer(local):
                local_regex += re.escape(local[last:match.start()])
                local_regex += r"([A-Za-z0-9_-]{1,128})" if match.group(1) == "RepresentationID" else r"([0-9]{1,32})"
                last = match.end()
            local_regex += re.escape(local[last:])
            self.assets.append((url, patterns, re.compile(local_regex + r"\Z")))
            self.asset_index[url] = local
        return self.base + local

    def resolve(self, path):
        match = re.match(re.escape(self.prefix) + r"asset/([0-9]{1,5})/", path)
        if not match:
            raise Error(N_("Adresa locală nu este validă."))
        with self.lock:
            try:
                template, patterns, regex = self.assets[int(match[1])]
            except IndexError:
                raise Error(N_("Adresa locală nu este validă.")) from None
        if regex is None:
            if path != self.prefix + "asset/%d/data" % int(match[1]):
                raise Error(N_("Segmentul cerut nu este valid."))
            return address(template)
        variables = regex.fullmatch(path)
        if not variables:
            raise Error(N_("Segmentul cerut nu este valid."))
        values = iter(variables.groups())
        output, last = [], 0
        for (start, end), kind in patterns:
            output += [template[last:start], next(values) if kind else "$"]
            last = end
        output.append(template[last:])
        return address("".join(output))

    def mpd(self):
        with self.manifest_lock:
            if self.closed.is_set():
                raise Error(N_("Redarea s-a închis."))
            if self.cached is not None and time.monotonic() < self.cached_until:
                return self.cached
            if self.manifest_loader:
                body, final = self.manifest_loader(self.http)
            else:
                _status, body, _headers, final = self.http.get(self.manifest, limit=MAX_MANIFEST)
            if b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
                raise Error(N_("Manifestul nu este valid."))
            if self.manifest_filter:
                body = self.manifest_filter(body)
            root = ET.fromstring(body)
            if root.tag.rsplit("}", 1)[-1] != "MPD":
                raise Error(N_("Serviciul nu a trimis un manifest DASH."))
            def walk(node, base, inherited=None):
                bases = [child for child in node if child.tag.rsplit("}", 1)[-1] == "BaseURL"]
                if len(bases) > 1:
                    raise Error(N_("Manifestul are mai multe căi media; alegerea lor trebuie confirmată de client."))
                current = urljoin(base, bases[0].text or "") if bases else base
                for child in bases:
                    node.remove(child)
                name = node.tag.rsplit("}", 1)[-1]
                descriptors = dict(inherited or {})
                for child in list(node):
                    kind = child.tag.rsplit("}", 1)[-1]
                    if kind in ("SegmentTemplate", "SegmentList", "SegmentBase"):
                        if kind in descriptors:
                            merged = copy.deepcopy(descriptors[kind])
                            merged.attrib.update(child.attrib)
                            for replacement in child:
                                for old in list(merged):
                                    if old.tag == replacement.tag:
                                        merged.remove(old)
                                merged.append(copy.deepcopy(replacement))
                            descriptors[kind] = merged
                        else:
                            descriptors[kind] = copy.deepcopy(child)
                        node.remove(child)
                if name == "Representation":
                    if len(descriptors) > 1:
                        raise Error(N_("Manifestul are descrieri media incompatibile."))
                    for descriptor in descriptors.values():
                        node.append(copy.deepcopy(descriptor))
                    descriptors = {}
                    ET.SubElement(node, node.tag.replace("Representation", "BaseURL")).text = self.asset(current)
                for attr in ("media", "initialization", "sourceURL"):
                    if attr in node.attrib:
                        node.set(attr, self.asset(urljoin(current, node.attrib[attr])))
                for child in list(node):
                    child_name = child.tag.rsplit("}", 1)[-1]
                    if child_name == "BaseURL":
                        continue
                    if child_name in ("UTCTiming", "Location", "PatchLocation"):
                        node.remove(child)
                        continue
                    if child_name == "Representation" and self.max_height and int(child.get("height", "0")) > self.max_height:
                        node.remove(child)
                        continue
                    walk(child, current, descriptors)
            walk(root, final)
            if self.closed.is_set():
                raise Error(N_("Redarea s-a închis."))
            self.cached = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            self.cached_until = time.monotonic() + (2 if root.get("type") == "dynamic" else 86400)
            return self.cached

    def close(self):
        self.closed.set()
        # Release large manifest graphs promptly even when cyclic HTTP handler
        # references are collected later by Python.
        self.cached = None
        with self.lock:
            self.assets = []
            self.asset_index = {}
            self.templates = 0
