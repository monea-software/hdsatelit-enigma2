# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Google TV device authorization using this image's own registered OAuth client."""
import base64
import json
import os
import re
import tempfile
import threading
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

CLIENT = "/etc/enigma2/hds-youtube-oauth-client.json"
TOKENS = "/etc/enigma2/hds-youtube-account.json"
SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
OAUTH = "https://oauth2.googleapis.com/"
API = "https://www.googleapis.com/youtube/v3/"
_singleton = None
_singleton_lock = threading.Lock()


def N_(text):
	return text


class Error(Exception):
	pass


class _NoRedirect(HTTPRedirectHandler):
	def redirect_request(self, request, fp, code, message, headers, url):
		return None


def transport(url, form=None, bearer=None):
	parsed = urlsplit(url)
	if parsed.scheme != "https" or parsed.netloc not in ("oauth2.googleapis.com", "www.googleapis.com"):
		raise Error(N_("Invalid Google service address."))
	headers = {"Accept":"application/json"}
	data = None
	if form is not None:
		data = urlencode(form).encode("ascii")
		headers["Content-Type"] = "application/x-www-form-urlencoded"
	if bearer:
		headers["Authorization"] = "Bearer " + bearer
	request = Request(url, data=data, headers=headers)
	try:
		try:
			response = build_opener(_NoRedirect()).open(request, timeout=10)
		except HTTPError as error:
			response = error
		with response:
			body = response.read(2 * 1024 * 1024 + 1)
			if len(body) > 2 * 1024 * 1024:
				raise Error(N_("Google returned too much data."))
			result = json.loads(body.decode("utf-8")) if body else {}
			if not isinstance(result, dict):
				raise ValueError()
			return result
	except (OSError, URLError, ValueError):
		raise Error(N_("Google is unavailable. Please try again.")) from None


def _read(path):
	if os.path.islink(path):
		raise Error(N_("The Google account file is unavailable."))
	try:
		with open(path, "rb") as stream:
			result = json.loads(stream.read(32768).decode("utf-8"))
		return result if isinstance(result, dict) else {}
	except (OSError, ValueError):
		return {}


class Account:
	def __init__(self, client=CLIENT, tokens=TOKENS, http=transport, clock=time.time):
		self.client_path, self.token_path = client, tokens
		self.http, self.clock = http, clock
		self.lock = threading.RLock()
		self.io = threading.Lock()
		self.generation = 0
		self.pending = None
		self.message = ""
		try:
			self.tokens = _read(tokens)
		except Error as error:
			self.tokens = {}
			self.message = str(error)

	def client(self):
		client = _read(self.client_path)
		if not client.get("client_id") or not client.get("client_secret"):
			raise Error(N_("This image needs its own registered Google TV client before account linking is available."))
		return {k:str(client[k]) for k in ("client_id", "client_secret")}

	def status(self):
		with self.lock:
			pending = self.pending or {}
			seconds = max(0, int(pending.get("expires", 0) - self.clock()))
			return {"linked":bool(self.tokens.get("refresh_token") or self.tokens.get("access_token")),
				"pending":bool(seconds), "code":pending.get("user_code", "") if seconds else "",
				"url":pending.get("url", "") if seconds else "", "seconds":seconds,
				"poll_after":max(0, pending.get("next", 0) - self.clock()) if seconds else 0,
				"message":self.message,
				"limitations":N_("Google does not expose account watch history or Watch Later through this API. History on this receiver remains local. Private videos are not available in this player yet.")}

	def _save(self):
		# Called with the state lock; replacing an existing symlink must never redirect the write.
		if os.path.islink(self.token_path):
			raise Error(N_("The Google account file is unavailable."))
		folder = os.path.dirname(os.path.abspath(self.token_path))
		fd, path = tempfile.mkstemp(prefix=".hds-google-", dir=folder)
		try:
			with os.fdopen(fd, "w", encoding="utf-8") as stream:
				json.dump(self.tokens, stream)
			os.chmod(path, 0o600)
			os.replace(path, self.token_path)
		finally:
			if os.path.exists(path):
				os.unlink(path)

	def start(self):
		with self.io:
			client = self.client()
			with self.lock:
				self.generation += 1
				generation = self.generation
				self.pending = None
			result = self.http(OAUTH + "device/code", {"client_id":client["client_id"], "scope":SCOPE})
			url = result.get("verification_url") or result.get("verification_uri") or ""
			parsed = urlsplit(url)
			if not (result.get("device_code") and result.get("user_code") and parsed.scheme == "https"
				and parsed.netloc in ("www.google.com", "google.com", "accounts.google.com")):
				raise Error(N_("Google account linking could not be started."))
			interval = max(5, min(60, int(result.get("interval") or 5)))
			with self.lock:
				if generation == self.generation:
					self.pending = dict(device_code=result["device_code"], user_code=str(result["user_code"])[:64],
						url=url, expires=self.clock()+min(3600,int(result.get("expires_in") or 1800)),
						interval=interval, next=self.clock()+interval)
					self.message = ""
		return self.status()

	def poll(self):
		with self.io:
			with self.lock:
				p = dict(self.pending or {})
				generation = self.generation
				if not p or self.clock() < p["next"]:
					return self.status()
				if self.clock() >= p["expires"]:
					self.pending = None
					self.message = N_("The Google code expired. Request another code.")
					return self.status()
				self.pending["next"] = self.clock() + p["interval"]
			client = self.client()
			result = self.http(OAUTH + "token", dict(client, device_code=p["device_code"],
				grant_type="urn:ietf:params:oauth:grant-type:device_code"))
			with self.lock:
				if generation != self.generation:
					return self.status()
				error = result.get("error")
				if error in ("authorization_pending", "slow_down"):
					if error == "slow_down":
						self.pending["interval"] += 5
					self.pending["next"] = self.clock() + self.pending["interval"]
				elif result.get("access_token"):
					self.tokens = dict(access_token=result["access_token"],refresh_token=result.get("refresh_token", ""),
						expires=self.clock()+int(result.get("expires_in") or 3600))
					self._save()
					self.pending = None
					self.message = N_("Google account linked.")
				else:
					self.pending = None
					self.message = N_("Google account linking was declined or expired. Request another code.")
		return self.status()

	def token(self):
		with self.io:
			with self.lock:
				if self.tokens.get("access_token") and self.clock()+60 < self.tokens.get("expires", 0):
					return self.tokens["access_token"]
				refresh = self.tokens.get("refresh_token")
				generation = self.generation
			if not refresh:
				raise Error(N_("Link a Google account first."))
			result = self.http(OAUTH + "token", dict(self.client(), refresh_token=refresh, grant_type="refresh_token"))
			with self.lock:
				if generation != self.generation:
					raise Error(N_("The Google account was disconnected."))
				if not result.get("access_token"):
					if result.get("error") == "invalid_grant":
						self.tokens = {}
						self._save()
					raise Error(N_("Google authorization could not be renewed. Link the account again."))
				self.tokens.update(access_token=result["access_token"], expires=self.clock()+int(result.get("expires_in") or 3600))
				self._save()
				return self.tokens["access_token"]

	def disconnect(self):
		# Local removal happens immediately, including while an older request is in flight.
		with self.lock:
			token = self.tokens.get("refresh_token") or self.tokens.get("access_token")
			self.generation += 1
			self.tokens, self.pending = {}, None
			self._save()
			self.message = N_("Google account disconnected on this receiver.")
		if token:
			try:
				result = self.http(OAUTH + "revoke", {"token":token})
				if result.get("error"):
					raise Error()
			except Error:
				with self.lock:
					self.message = N_("Disconnected on this receiver. Google revocation could not be confirmed.")
		return self.status()

	def lista(self, kind, playlist="", page=""):
		if kind not in ("subscriptions", "playlists", "items") or (kind == "items" and not re.fullmatch(r"[A-Za-z0-9_-]{2,128}", playlist)):
			raise Error(N_("Invalid account list."))
		params = {"part":"snippet", "maxResults":50}
		if kind == "items":
			params["playlistId"] = playlist
		else:
			params["mine"] = "true"
		if page:
			params["pageToken"] = page[:2048]
		with self.lock:
			generation = self.generation
		result = self.http(API + {"items":"playlistItems"}.get(kind,kind) + "?" + urlencode(params), bearer=self.token())
		with self.lock:
			if generation != self.generation:
				raise Error(N_("The Google account was disconnected."))
		if result.get("error"):
			raise Error(N_("Google could not read this account list. Check the account and API access."))
		items = []
		for item in (result.get("items") or [])[:50]:
			s = item.get("snippet") or {}
			resource = s.get("resourceId") or {}
			id_ = resource.get("channelId") if kind == "subscriptions" else resource.get("videoId") if kind == "items" else item.get("id")
			if not id_ or not re.fullmatch(r"[A-Za-z0-9_-]{2,128}", id_):
				continue
			thumbs = s.get("thumbnails") or {}
			image = (thumbs.get("medium") or thumbs.get("default") or {}).get("url") or ""
			items.append({"fel":{"subscriptions":"canal", "playlists":"lista", "items":"film"}[kind],
				"id":("GACC_" + id_) if kind == "playlists" else id_, "titlu":s.get("title") or "",
				"durata":"", "vizionari":"", "data":"", "live":False,
				"autor":s.get("videoOwnerChannelTitle") or s.get("channelTitle") or "",
				"autor_id":s.get("videoOwnerChannelId") or s.get("channelId") or "", "poza":image if image.startswith("https://") else ""})
		continuation = None
		if result.get("nextPageToken"):
			data = json.dumps([kind,playlist,str(result["nextPageToken"])[:2048]]).encode("utf-8")
			continuation = "GACC." + base64.urlsafe_b64encode(data).decode("ascii")
		return items, continuation

	def continua(self, value):
		try:
			if len(value) > 4096:
				raise ValueError()
			kind, playlist, page = json.loads(base64.urlsafe_b64decode(value[5:]).decode("utf-8"))
			if not all(isinstance(v,str) for v in (kind,playlist,page)):
				raise ValueError()
		except (ValueError, TypeError):
			raise Error(N_("Invalid account list.")) from None
		return self.lista(kind,playlist,page)


def account():
	global _singleton
	with _singleton_lock:
		if _singleton is None:
			_singleton = Account()
		return _singleton
