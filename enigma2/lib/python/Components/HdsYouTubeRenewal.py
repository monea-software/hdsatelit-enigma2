# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Bounded background renewal of expiring media addresses for one playing video."""
import os
import tempfile
import threading
import time


def resolve(video_id, factory, language, quality, options):
	"""A late worker can write only inside its own temporary manifest directory."""
	with tempfile.TemporaryDirectory(prefix="hds-youtube-renew-") as folder:
		value = factory(language, dosar_tmp=folder).redare(video_id, quality, **options)
		if value.get("fel") in ("mpd", "hls"):
			path = os.path.realpath(value["adresa"])
			if os.path.commonpath((path, os.path.realpath(folder))) != os.path.realpath(folder):
				raise ValueError("Unexpected manifest location")
			with open(path, "rb") as source:
				manifest = source.read(1024 * 1024 + 1)
			if len(manifest) > 1024 * 1024:
				raise ValueError("Manifest too large")
			value["_renew_manifest"] = manifest
		return value


def materialize(value, folder):
	"""Only the accepted result obtains a persistent, unique local manifest."""
	manifest = value.pop("_renew_manifest", None)
	if manifest is None:
		return value, None
	os.makedirs(folder, exist_ok=True)
	fd, path = tempfile.mkstemp(prefix="hds-refresh-", suffix=".mpd" if value["fel"] == "mpd" else ".m3u8", dir=folder)
	try:
		with os.fdopen(fd, "wb") as target:
			target.write(manifest)
	except BaseException:
		os.unlink(path)
		raise
	value["adresa"] = path
	return value, path


class Renewal:
	def __init__(self, clock=time.monotonic):
		self.clock = clock
		self.closed = False
		self.context = None
		self.pending = None
		self.attempts = 0
		self.next_try = 0

	def close(self):
		self.closed = True
		self.pending = None

	def step(self, metadata, fetch, wall_time=None, allowed=True):
		if self.closed:
			return None
		now = time.time() if wall_time is None else wall_time
		try:
			expires = int(metadata.get("expira") or 0)
		except (ValueError, TypeError, OverflowError):
			return None
		context = (metadata.get("id"), expires)
		if context != self.context:
			self.context = context
			self.pending = None
			self.attempts, self.next_try = 0, 0
		if not context[0] or expires <= 0 or not allowed:
			return None
		monotonic = self.clock()
		if self.pending is not None:
			started, result = self.pending
			if not result and monotonic - started < 80:
				return None
			self.pending = None
			self.next_try = monotonic + 30
			value = result[0] if result else None
			try:
				valid = isinstance(value, dict) and value.get("id") == context[0] and \
					int(value.get("expira") or 0) > now + 120 and value.get("adresa")
			except (ValueError, TypeError, OverflowError):
				valid = False
			if valid:
				return value
		if now < expires - 120 or self.attempts >= 3 or monotonic < self.next_try:
			return None
		result = []
		self.pending = (monotonic, result)
		self.attempts += 1
		video_id = context[0]

		def work():
			try:
				result.append(fetch(video_id))
			except Exception:
				result.append(None)
		try:
			worker = threading.Thread(target=work, name="HdsYouTubeRenewal", daemon=True)
			worker.start()
		except (RuntimeError, MemoryError):
			self.pending = None
			self.next_try = monotonic + 30
		return None
