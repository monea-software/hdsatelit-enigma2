"""Bounded DASH manifest choices for the native player; media stays at its origin."""
import copy
import gzip
import http.server
import io
import json
import secrets
import threading
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zlib

LIMIT = 2 * 1024 * 1024
NS = "urn:mpeg:dash:schema:mpd:2011"
Q = "{" + NS + "}"
ET.register_namespace("", NS)


def document(data):
	if len(data) > LIMIT:
		raise ValueError("manifest size")
	text = data.decode("utf-8-sig")
	if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
		raise ValueError("manifest declarations")
	root = ET.fromstring(text)
	if root.tag != Q + "MPD" or sum(1 for _ in root.iter()) > 30000:
		raise ValueError("manifest structure")
	return root


def video(adaptation, representation):
	type_ = representation.get("mimeType", adaptation.get("mimeType", ""))
	return adaptation.get("contentType") == "video" or type_.startswith("video/")


def number(value):
	try:
		return max(0, min(10 ** 10, int(value)))
	except (ValueError, TypeError):
		return 0


def variants(root):
	for period in root.findall(Q + "Period"):
		items = []
		for adaptation in period.findall(Q + "AdaptationSet"):
			for rep in adaptation.findall(Q + "Representation"):
				if video(adaptation, rep):
					items.append({"id": rep.get("id", "")[:256], "bandwidth": number(rep.get("bandwidth")),
						"width": number(rep.get("width", adaptation.get("width"))),
						"height": number(rep.get("height", adaptation.get("height"))),
						"codecs": rep.get("codecs", adaptation.get("codecs", ""))[:128]})
		if items:
			if len(items) > 256:
				raise ValueError("representation count")
			items.sort(key=lambda item: (item["bandwidth"], item["height"], item["width"], item["codecs"], item["id"]))
			return items
	return []


def filtered(root, choice, origin, local):
	root = copy.deepcopy(root)
	for period in root.findall(Q + "Period"):
		candidates = [(a, r) for a in period.findall(Q + "AdaptationSet")
			for r in a.findall(Q + "Representation") if video(a, r)]
		if not candidates:
			continue
		# Advertisement periods may use other IDs, sizes and codecs. Choose an existing
		# representation there too, rather than leaving the original unbounded ladder.
		def rank(pair):
			a, r = pair
			codec = r.get("codecs", a.get("codecs", "")).split(".")[0]
			bw = number(r.get("bandwidth"))
			return (r.get("id", "") == choice["id"] and bw == choice["bandwidth"],
				codec == choice["codecs"].split(".")[0], bw <= choice["bandwidth"],
				-abs(bw - choice["bandwidth"]))
		chosen_a, chosen_r = max(candidates, key=rank)
		for a, r in candidates:
			if r is not chosen_r:
				a.remove(r)
		for a in period.findall(Q + "AdaptationSet"):
			if a is not chosen_a and not a.findall(Q + "Representation") and any(old_a is a for old_a, _ in candidates):
				period.remove(a)
	# A loopback manifest must keep the origin's relative media URLs and live clock.
	bases = root.findall(Q + "BaseURL")
	if not bases:
		base = ET.Element(Q + "BaseURL")
		base.text = origin
		root.insert(0, base)
	else:
		for base in bases:
			base.text = urllib.parse.urljoin(origin, base.text or "")
	for location in root.findall(Q + "Location"):
		location.text = local
	for patch in root.findall(Q + "PatchLocation"):
		root.remove(patch)
	return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def body(response, limit):
	data = response.read(limit + 1)
	if len(data) > limit:
		raise ValueError("response size")
	# Some delivery servers compress even when identity was requested.
	if data.startswith(b"\x1f\x8b"):
		with gzip.GzipFile(fileobj=io.BytesIO(data)) as decoded:
			data = decoded.read(limit + 1)
		if len(data) > limit:
			raise ValueError("decoded response size")
	return data


def http_cause(error):
	"""Only known provider causes cross the bridge, never response text or session URLs."""
	try:
		message = json.loads(body(error, 8192)).get("message", "")
		if not isinstance(message, str):
			return None
		if error.code == 400 and message.startswith("Invalid sessionId"):
			return "session-invalid"
		if error.code == 400 and message == "Unable to resolve origin prefix after interpolation.":
			return "origin-parameters"
	except (OSError, EOFError, ValueError, AttributeError, zlib.error):
		pass
	finally:
		error.close()
	return None


def failure(error):
	result = {"items": [], "unavailable": True, "error": type(error).__name__}
	if isinstance(error, urllib.error.HTTPError):
		result["http_status"] = int(error.code)
		cause = http_cause(error)
		if cause:
			result["http_cause"] = cause
	return result


def fetch(url):
	with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/dash+xml", "Accept-Encoding": "identity"}), timeout=8) as response:
		final = response.geturl()
		if urllib.parse.urlsplit(final).scheme not in ("http", "https"):
			raise ValueError("manifest redirect")
		return document(body(response, LIMIT)), final


class Choices:
	def __init__(self, url, loader=fetch, prefer_hls=False):
		parts = urllib.parse.urlsplit(url)
		if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
			raise ValueError("manifest URL")
		self.url, self.loader = url, loader
		self.refresh_url = url
		self.closed = threading.Event()
		self.lock = threading.Lock()
		self.result = None
		self.items = []
		self.server = None
		self.hls = None
		self.prefer_hls = prefer_hls
		self.secret = secrets.token_urlsafe(24)
		try:
			threading.Thread(target=self._run, name="hds-dash-choices", daemon=True).start()
		except (RuntimeError, MemoryError) as error:
			self.result = {"items": [], "unavailable": True, "error": type(error).__name__}

	def _run(self):
		try:
			root, origin = self.loader(self.url)
			self._location(root, origin)
			items = variants(root)
			if self.closed.is_set():
				return
			if not items:
				with self.lock:
					self.result = {"items": [], "dynamic": root.get("type") == "dynamic"}
				return
			if self.prefer_hls:
				from Components.HdsHlsPublic import Bridge, candidat
				if candidat(self.url):
					try:
						self.hls = Bridge(self.url)
					except (OSError, ValueError, RuntimeError, MemoryError):
						self.hls = None
					if self.closed.is_set():
						if self.hls is not None:
							self.hls.close()
						return
			owner = self
			class Handler(http.server.BaseHTTPRequestHandler):
				def log_message(self, *args):
					pass

				def do_GET(self):
					prefix = "/" + owner.secret + "/"
					try:
						if owner.closed.is_set() or not self.path.startswith(prefix) or not self.path.endswith(".mpd"):
							raise ValueError("path")
						index = int(self.path[len(prefix):-4])
						if not 0 <= index < len(items):
							raise ValueError("index")
						with owner.lock:
							refresh_url = owner.refresh_url
						root, origin = owner.loader(refresh_url)
						owner._location(root, origin)
						if owner.closed.is_set():
							return
						body = filtered(root, items[index], origin, owner.link(index))
						self.send_response(200)
						self.send_header("Content-Type", "application/dash+xml")
						self.send_header("Cache-Control", "no-store")
						self.send_header("Content-Length", str(len(body)))
						self.end_headers()
						self.wfile.write(body)
					except (OSError, ValueError, ET.ParseError) as error:
						with owner.lock:
							owner.result = failure(error)
						self.send_error(502)
			server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
			server.timeout = 0.1
			with self.lock:
				self.server, self.items = server, items
				self.result = {"items": copy.deepcopy(items), "dynamic": root.get("type") == "dynamic"}
			try:
				while not self.closed.is_set():
					server.handle_request()
			finally:
				server.server_close()
		except Exception as error:
			with self.lock:
				self.result = failure(error)

	def poll(self):
		with self.lock:
			result, self.result = self.result, None
			return result

	def _location(self, root, origin):
		location = root.find(Q + "Location")
		url = urllib.parse.urljoin(origin, location.text or "") if location is not None else origin
		parts = urllib.parse.urlsplit(url)
		if parts.scheme in ("http", "https") and parts.hostname and not parts.username and not parts.password:
			with self.lock:
				self.refresh_url = url

	def link(self, index):
		if self.closed.is_set() or self.server is None or not isinstance(index, int) or not 0 <= index < len(self.items):
			raise ValueError("quality unavailable")
		dash = "http://127.0.0.1:%d/%s/%d.mpd" % (self.server.server_port, self.secret, index)
		return self.hls.link(self.items[index], fallback=dash) if self.hls is not None else dash

	def close(self):
		self.closed.set()
		if self.hls is not None:
			self.hls.close()
