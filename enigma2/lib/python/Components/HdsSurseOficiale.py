# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Optional native playback from a broadcaster's own public page.

The page is fetched only on the relay thread. Provider account headers are never
forwarded to the public stream or to its HLS child playlists and segments.
"""
import html
import re
import threading
import time
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

PAGE = "https://www.action24.gr/live-stream/"
LIMIT = 512 * 1024
_lock = threading.Lock()
_cached = None
_until = 0


def activ():
	try:
		from Components.config import config
		return bool(config.usage.hds_iptv_surse_oficiale.value)
	except (ImportError, AttributeError):
		return False


def identifica(name):
	return bool(re.fullmatch(r"(?:GR\s*[:|]\s*)?ACTION\s*24(?:\s+(?:HD|FHD|SD))?", (name or "").strip(), re.I))


def antete():
	return {"User-Agent": "Mozilla/5.0", "Referer": PAGE}


class _NoRedirect(HTTPRedirectHandler):
	def redirect_request(self, req, fp, code, msg, headers, newurl):
		return None


def citeste():
	with build_opener(_NoRedirect()).open(Request(PAGE, headers=antete()), timeout=6) as response:
		data = response.read(LIMIT + 1)
		if len(data) > LIMIT:
			raise ValueError("publisher page size")
		return data.decode("utf-8", "replace")


def dinPagina(source):
	match = re.search(r"\bvar\s+stream\s*=\s*[\"'](https?://[^\"']+\.m3u8[^\"']*)[\"']", source)
	if not match:
		return None
	url = html.unescape(match.group(1))
	try:
		parsed = urlsplit(url)
		if parsed.scheme != "https" or parsed.hostname != "actionlive.siliconweb.com" or parsed.port not in (None, 443) or \
		 parsed.username or parsed.password or parsed.fragment or not parsed.path.startswith("/actionabr/actiontv/") or \
		 len(url) > 4096 or any(char.isspace() or ord(char) < 32 or char in "<>\\" for char in url):
			return None
	except ValueError:
		return None
	return url


def rezolva(name, read=citeste, clock=time.monotonic):
	global _cached, _until
	if not identifica(name):
		return None
	with _lock:
		if clock() < _until:
			return _cached
		try:
			_cached = dinPagina(read())
			_until = clock() + (120 if _cached else 30)
			print("[HdsSurseOficiale] action24: %s" % ("public-source-ready" if _cached else "publisher-format-changed"))
		except Exception as error:
			_cached, _until = None, clock() + 30
			print("[HdsSurseOficiale] action24: publisher-unavailable %s" % type(error).__name__)
		return _cached
