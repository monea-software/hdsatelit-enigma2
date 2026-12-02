# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Opt-in HLS counterpart of a public MediaTailor source, resolved on a local HTTP worker.

Only the publisher's initial public DASH path is eligible. Its channel, asset and
query parameters are preserved. The receiver checks HLS before serving it and
falls back to the original DASH path on a refusal. No account data leaves the receiver.
"""
import gzip
import http.server
import io
import re
import secrets
import threading
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

LIMIT = 1024 * 1024


def activ():
	try:
		from Components.config import config
		return bool(config.usage.hds_hbbtv_hls_public.value)
	except (ImportError, AttributeError):
		return False


def candidat(url):
	if not isinstance(url, str) or len(url) > 8192 or any(ord(c) < 32 or c.isspace() for c in url):
		return None
	try:
		p = urlsplit(url)
		match = re.fullmatch(r"/v1/dash/([a-fA-F0-9]{40})/([A-Za-z0-9_-]{1,180})/([A-Za-z0-9_-]{1,80})\.mpd", p.path)
		if p.scheme != "https" or p.hostname != "cdn1.amtecco.com" or p.port not in (None, 443) or p.username or p.password or p.fragment or not match:
			return None
	except ValueError:
		return None
	# The asset is channel.mpd -> channel.m3u8. Replacing it by index.m3u8 requests another origin asset.
	path = "/v1/master/%s/%s/%s.m3u8" % match.groups()
	query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k != "ads.format"]
	query.append(("ads.format", "hls"))
	return urlunsplit((p.scheme, p.netloc, path, urlencode(query), ""))


def fetch(url):
	with urlopen(Request(url, headers={"Accept": "application/vnd.apple.mpegurl", "Accept-Encoding": "identity"}), timeout=8) as response:
		data = response.read(LIMIT + 1)
		if len(data) > LIMIT:
			raise ValueError("HLS manifest size")
		if data.startswith(b"\x1f\x8b"):
			with gzip.GzipFile(fileobj=io.BytesIO(data)) as decoded:
				data = decoded.read(LIMIT + 1)
		if len(data) > LIMIT:
			raise ValueError("HLS decoded size")
		text = data.decode("utf-8-sig")
		if not text.startswith("#EXTM3U") or re.search(r"METHOD=SAMPLE-AES|KEYFORMAT=", text, re.I):
			raise ValueError("not public HLS")
		return text, response.geturl()


def _attributes(line):
	return {key: quoted or plain for key, quoted, plain in re.findall(r'([A-Z0-9-]+)=(?:"([^"]*)"|([^,]*))', line)}


def filtered(text, origin, choice=None):
	lines = text.splitlines()
	streams = []
	for i, line in enumerate(lines[:-1]):
		if not line.startswith("#EXT-X-STREAM-INF:"):
			continue
		next_line = i + 1
		while next_line < len(lines) and not lines[next_line].strip():
			next_line += 1
		if next_line >= len(lines) or lines[next_line].startswith("#"):
			raise ValueError("HLS variant")
		attrs = _attributes(line)
		try:
			width, height = map(int, attrs.get("RESOLUTION", "0x0").split("x"))
			bandwidth = int(attrs.get("AVERAGE-BANDWIDTH") or attrs.get("BANDWIDTH") or 0)
		except ValueError:
			raise ValueError("HLS dimensions") from None
		streams.append((i, next_line, width, height, bandwidth))
	if len(streams) > 256:
		raise ValueError("HLS variant count")
	omit = set()
	if choice and streams:
		def rank(stream):
			_, _, width, height, bandwidth = stream
			return (height == choice.get("height", 0), width == choice.get("width", 0),
				bandwidth <= choice.get("bandwidth", 0), -abs(bandwidth - choice.get("bandwidth", 0)))
		selected = max(streams, key=rank)
		omit = {index for stream in streams if stream is not selected for index in stream[:2]}
	result = []
	def absolute(value):
		url = urljoin(origin, value)
		parsed = urlsplit(url)
		if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or any(ord(c) < 32 for c in url):
			raise ValueError("HLS child URL")
		return url
	for i, line in enumerate(lines):
		if i in omit:
			continue
		if line.startswith("#"):
			line = re.sub(r'URI="([^"\r\n]+)"', lambda m: 'URI="%s"' % absolute(m.group(1)), line)
		elif line.strip():
			line = absolute(line.strip())
		result.append(line)
	return ("\n".join(result) + "\n").encode("utf-8")


class Bridge:
	def __init__(self, url, loader=fetch):
		self.target = candidat(url)
		if self.target is None:
			raise ValueError("public HLS counterpart unavailable")
		self.original, self.loader = url, loader
		self.closed = threading.Event()
		self.lock = threading.Lock()
		self.cache_lock = threading.Lock()
		self.cached = None
		self.secret = secrets.token_urlsafe(24)
		self.selections = [(None, url)]
		owner = self
		class Handler(http.server.BaseHTTPRequestHandler):
			def log_message(self, *args):
				pass

			def do_GET(self):
				prefix = "/" + owner.secret + "/"
				if owner.closed.is_set() or self.headers.get("Host") != "127.0.0.1:%d" % owner.server.server_port or not self.path.startswith(prefix) or not self.path.endswith(".m3u8"):
					self.send_error(404)
					return
				try:
					index = int(self.path[len(prefix):-len(".m3u8")])
					with owner.lock:
						if not 0 <= index < len(owner.selections):
							self.send_error(404)
							return
						choice, fallback = owner.selections[index]
					with owner.cache_lock:
						if owner.cached is None:
							owner.cached = owner.loader(owner.target)
						text, origin = owner.cached
					body = filtered(text, origin, choice)
					if owner.closed.is_set():
						return
					self.send_response(200)
					self.send_header("Content-Type", "application/vnd.apple.mpegurl")
					self.send_header("Content-Length", str(len(body)))
					self.send_header("Cache-Control", "no-store")
					self.end_headers()
					self.wfile.write(body)
				except Exception as error:
					if isinstance(error, (BrokenPipeError, ConnectionResetError)) or owner.closed.is_set():
						return
					status = getattr(error, "code", None)
					cause = "HTTP %d" % status if isinstance(status, int) and 100 <= status <= 599 else type(error).__name__
					print("[HdsHlsPublic] public-HLS-refused %s" % cause)
					self.send_response(302)
					self.send_header("Location", locals().get("fallback", owner.original))
					self.send_header("Content-Length", "0")
					self.end_headers()
		self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
		self.server.daemon_threads = True
		self.server.timeout = 0.1
		try:
			threading.Thread(target=self._run, name="hds-public-hls", daemon=True).start()
		except (RuntimeError, MemoryError):
			self.server.server_close()
			raise

	def _run(self):
		try:
			while not self.closed.is_set():
				self.server.handle_request()
		finally:
			self.server.server_close()

	def link(self, choice=None, fallback=None):
		if self.closed.is_set():
			raise ValueError("closed HLS bridge")
		fallback = fallback or self.original
		parts = urlsplit(fallback)
		if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password or any(ord(c) < 32 for c in fallback):
			raise ValueError("fallback URL")
		selection = ({key: max(0, min(10 ** 10, int(choice.get(key) or 0))) for key in ("height", "width", "bandwidth")} if choice else None, fallback)
		with self.lock:
			try:
				index = self.selections.index(selection)
			except ValueError:
				if len(self.selections) >= 257:
					raise ValueError("selection limit")
				index = len(self.selections)
				self.selections.append(selection)
		return "http://127.0.0.1:%d/%s/%d.m3u8" % (self.server.server_port, self.secret, index)

	def close(self):
		self.closed.set()
