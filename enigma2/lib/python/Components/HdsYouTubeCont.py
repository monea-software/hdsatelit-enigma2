# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Connection with Google code, native lists, and local renewal, without a browser."""
import base64
import json
import os
import re
import ssl
from email.utils import parsedate_to_datetime
from http.client import HTTPException
import tempfile
import threading
import time
from urllib.parse import urlencode, urlsplit, urljoin
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

CLIENT = "/etc/enigma2/hds-youtube-oauth-client.json"
TOKENS = "/etc/enigma2/hds-youtube-account.json"
SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
OAUTH = "https://oauth2.googleapis.com/"
API = "https://www.googleapis.com/youtube/v3/"
TV_OAUTH = "https://www.youtube.com/o/oauth2/"
TV_API = "https://www.youtube.com/youtubei/v1/"
TV_SCOPE = "http://gdata.youtube.com https://www.googleapis.com/auth/youtube-paid-content"
TV_AGENT = "Mozilla/5.0 (ChromiumStylePlatform) Cobalt/25.lts.30.1034943-gold (unlike Gecko)"
_singleton = None
_singleton_lock = threading.Lock()


def N_(text):
	return text


def account_steps(state, page=False, _=lambda text: text):
	"""Instructions shared by the receiver and its web control; no invented codes."""
	if page or not state.get("client_available", False):
		steps = [
			_('1. Apasă ALBASTRU pentru pagina YouTube de pe receptor.'),
			_('2. În pagină alege Sign in (Conectare) sau Adaugă un cont.'),
			_('3. Dacă YouTube afișează un cod sau QR, scanează-l cu telefonul ori deschide yt.be/activate și introdu codul din pagină.'),
			_('4. Alege contul Google pe telefon și confirmă. Așteaptă confirmarea în pagina YouTube.'),
			_('Conectarea rămâne în navigatorul receptorului, separat de contul nativ. Fără un cod emis de YouTube, yt.be/activate nu conectează contul.')]
		if not state.get("client_available", False):
			steps.insert(0, _('Conectarea nativă nu este disponibilă: clientul Google lipsește sau nu este valid. Folosește pagina YouTube.'))
		return steps
	if state.get("linked"):
		return [_('Contul nativ este conectat. Abonamentele și listele sunt disponibile din meniul YouTube.')]
	if state.get("pending"):
		return [_('1. Deschide adresa de mai jos pe telefon sau calculator și introdu exact codul afișat.'),
			_('2. Alege contul Google, confirmă accesul și așteaptă confirmarea pe receptor.')]
	return [_('1. Apasă VERDE pentru a cere un cod Google pentru contul nativ.'),
		_('2. Adresa și codul vor apărea aici după răspunsul Google. Confirmă apoi pe telefon.')]


class Error(Exception):
	def __init__(self, message="", kind="service"):
		super().__init__(message)
		self.kind = kind


def list_message(kind, linked=True, _=lambda text: text):
	title = {"subscriptions":N_("abonamentele"), "history":N_("istoricul contului"),
		"watch-later":N_("lista Vizionez mai târziu"), "playlists":N_("playlisturile tale")}.get(kind, N_("această listă"))
	if not linked:
		return _("Leagă contul Google ca să vezi %s. Apasă butonul Cont.") % _(title)
	return _("Lista nu s-a putut încărca. Apasă OK ca să încerci din nou.")


def _diagnostic(url, status=0, size=0, failure="", date="", attempt=1):
	# Technical data only: neither the request, nor the response, nor the address with parameters.
	p = urlsplit(url)
	path = p.path if p.path in ("/o/oauth2/token", "/o/oauth2/device/code", "/token", "/device/code",
		"/revoke", "/youtubei/v1/browse", "/youtubei/v1/account/accounts_list",
		"/youtube/v3/channels", "/youtube/v3/subscriptions", "/youtube/v3/playlists", "/youtube/v3/playlistItems") else "/"
	skew = "?"
	try:
		skew = str(round(time.time() - parsedate_to_datetime(date).timestamp()))
	except (ValueError, TypeError, OverflowError):
		pass
	print("[HdsYouTubeCont] host=%s path=%s http=%d bytes=%d cause=%s attempt=%d clock_skew_s=%s" %
		(p.hostname, path, status, size, failure or "ok", attempt, skew))


class _NoRedirect(HTTPRedirectHandler):
	def redirect_request(self, request, fp, code, message, headers, url):
		return None


def transport(url, form=None, bearer=None):
	parsed = urlsplit(url)
	tv = url.startswith(TV_OAUTH) or url.startswith(TV_API)
	if parsed.scheme != "https" or (not tv and parsed.netloc not in ("oauth2.googleapis.com", "www.googleapis.com")):
		raise Error(N_("Adresa serviciului Google nu este validă."))
	headers = {"Accept":"application/json"}
	data = None
	if form is not None:
		data = json.dumps(form).encode("utf-8") if tv else urlencode(form).encode("ascii")
		headers["Content-Type"] = "application/json" if tv else "application/x-www-form-urlencoded"
	if tv:
		headers.update({"User-Agent":TV_AGENT, "Origin":"https://www.youtube.com"})
	if bearer:
		headers["Authorization"] = "Bearer " + bearer
	request = Request(url, data=data, headers=headers)
	# A single retry for an interruption or temporary error. Access refusal and
	# invalid certificates remain distinct; TLS verification is not bypassed.
	for attempt in (1, 2):
		status, size, date = 0, 0, ""
		try:
			try:
				response = build_opener(_NoRedirect()).open(request, timeout=10)
			except HTTPError as error:
				response = error
			with response:
				status = response.getcode()
				date = response.headers.get("Date", "")
				body = response.read(2 * 1024 * 1024 + 1)
				size = len(body)
				if size > 2 * 1024 * 1024:
					_diagnostic(url, status, size, "response-size", date, attempt)
					raise Error(N_("Lista Google este prea mare. Încearcă din nou."))
				if status in (500, 502, 503, 504):
					_diagnostic(url, status, size, "temporary-http", date, attempt)
					if attempt == 1:
						continue
					raise Error(N_("Cererea Google nu a reușit acum. Încearcă din nou."))
				if status == 401 and bearer:
					_diagnostic(url, status, size, "authorization", date, attempt)
					raise Error(N_("Accesul Google trebuie reînnoit."), "authorization")
				try:
					result = json.loads(body.decode("utf-8")) if body else {}
					if not isinstance(result, dict):
						raise ValueError()
				except (ValueError, UnicodeError):
					_diagnostic(url, status, size, "non-json", date, attempt)
					raise Error(N_("Google a trimis un răspuns neașteptat. Încearcă din nou.")) from None
				_diagnostic(url, status, size, "http-error" if status >= 400 else "", date, attempt)
				return result
		except (OSError, URLError, HTTPException) as error:
			cause = getattr(error, "reason", error)
			certificate = isinstance(cause, ssl.SSLCertVerificationError)
			_diagnostic(url, status, size, "certificate" if certificate else type(cause).__name__, date, attempt)
			if certificate:
				raise Error(N_("Certificatul Google nu poate fi verificat. Verifică data și ora calculatorului."), "certificate") from None
			if attempt == 2:
				raise Error(N_("Cererea Google a fost întreruptă. Încearcă din nou."), "network") from None



def tv_fetch(url):
	"""Only Google's public page and scripts; no cookies or redirects."""
	p = urlsplit(url)
	if p.scheme != "https" or p.netloc != "www.youtube.com" or not (p.path == "/tv" or p.path.startswith("/s/_/")):
		raise Error(N_("Adresa de conectare YouTube nu este validă."))
	try:
		with build_opener(_NoRedirect()).open(Request(url, headers={"User-Agent":TV_AGENT}), timeout=10) as response:
			body = response.read(4 * 1024 * 1024 + 1)
			if len(body) > 4 * 1024 * 1024:
				raise ValueError()
			return body.decode("utf-8")
	except (OSError, URLError, ValueError):
		raise Error(N_("Conectarea YouTube nu răspunde acum. Încearcă din nou.")) from None


def tv_client():
	"""Protocol data from the current official page, without keys fetched from other applications."""
	page = tv_fetch("https://www.youtube.com/tv")
	paths = re.findall(r'''["']([^"'<>\s]{1,2048}/m=base)["']''', page)
	version = re.search(r'"INNERTUBE_CLIENT_VERSION"\s*:\s*"([0-9.]{3,48})"', page)
	for path in paths[:4]:
		url = urljoin("https://www.youtube.com", path)
		parsed = urlsplit(url)
		if parsed.netloc != "www.youtube.com" or not parsed.path.startswith("/s/_/"):
			continue
		script = tv_fetch(url)
		for match in re.finditer(r'\bclientId\s*:\s*"([A-Za-z0-9_-]{1,256}\.apps\.googleusercontent\.com)"', script):
			# The next field of the same identity is published together with clientId.
			field = re.match(r'\s*,\s*[A-Za-z_$][\w$]*\s*:\s*"([A-Za-z0-9_-]{1,256})"', script[match.end():match.end()+512])
			if field:
				return {"client_id":match[1], "client_secret":field[1],
					"version":version[1] if version else ""}
	raise Error(N_("YouTube a schimbat conectarea cu cod. Încearcă din nou mai târziu."))


def _read(path):
	if os.path.islink(path):
		raise Error(N_("Fișierul contului Google nu este disponibil."))
	try:
		with open(path, "rb") as stream:
			result = json.loads(stream.read(32768).decode("utf-8"))
		return result if isinstance(result, dict) else {}
	except (OSError, ValueError):
		return {}


def _valid_client(client):
	return isinstance(client, dict) and all(
		isinstance(client.get(k), str) and client[k].strip() and len(client[k]) <= 4096
		and client[k].isascii() and not any(c.isspace() for c in client[k])
		for k in ("client_id", "client_secret"))


class Account:
	def __init__(self, client=CLIENT, tokens=TOKENS, http=transport, clock=time.time):
		self.client_path, self.token_path = client, tokens
		self.http, self.clock = http, clock
		self.lock = threading.RLock()
		self.io = threading.Lock()
		self.file_io = threading.Lock()
		self.generation = 0
		self.pending = None
		self.message = ""
		self.client_failed = False
		self._client = None
		self.mode = "tv"
		try:
			self.tokens = _read(tokens)
			configured = _read(client)
			if configured:
				self._client = configured
				self.mode = "api"
			if self.tokens.get("mode") == "tv":
				self._client = self.tokens.get("tv_client")
				self.mode = "tv"
		except Error as error:
			self.tokens = {}
			self.message = str(error)

	def client(self):
		if self.mode == "tv" and self._client is None:
			self._client = tv_client()
		client = self._client or {}
		if not _valid_client(client):
			raise Error(N_("Conectarea Google nu este disponibilă acum. Încearcă din nou."))
		return {k:str(client[k]) for k in ("client_id", "client_secret")}

	def status(self):
		with self.lock:
			# TV discovery runs only on the worker. A missing file alone is normal.
			discover = self.mode == "tv" and self._client is None
			available = not self.client_failed and (discover or _valid_client(self._client))
			pending = self.pending or {}
			seconds = max(0, int(pending.get("expires", 0) - self.clock()))
			if pending and (not seconds or not available):
				self.pending = None
				seconds = 0
				if available:
					self.message = N_("Codul Google a expirat. Cere un cod nou.")
			state = {"linked":bool(self.tokens.get("refresh_token") or self.tokens.get("access_token")),
				"client_available":available, "client_ready":available and not discover,
				"display_name":self.tokens.get("display_name", ""),
				"mode":self.mode, "qr":pending.get("qr", []) if seconds else [],
				"pending":bool(seconds), "code":pending.get("user_code", "") if seconds else "",
				"url":pending.get("url", "") if seconds else "", "seconds":seconds,
				"poll_after":max(0, pending.get("next", 0) - self.clock()) if seconds else 0,
				"message":self.message,
				"limitations":N_("Conectarea TV folosește serviciul YouTube. Dacă acesta se schimbă, cere un cod nou.") if self.mode == "tv" else
					N_("Google does not expose account watch history or Watch Later through this API. History on this receiver remains local. Private videos are not available in this player yet.")}
			state["steps"] = account_steps(state)
			state["page_steps"] = account_steps(state, page=True)
			return state

	def _save(self):
		# Writing does not keep the state read by the interface locked. A disconnection invalidates any old copy.
		with self.file_io:
			with self.lock:
				data, generation = dict(self.tokens), self.generation
			if os.path.islink(self.token_path):
				raise Error(N_("Fișierul contului Google nu este disponibil."))
			folder = os.path.dirname(os.path.abspath(self.token_path))
			fd, path = tempfile.mkstemp(prefix=".hds-google-", dir=folder)
			try:
				with os.fdopen(fd, "w", encoding="utf-8") as stream:
					json.dump(data, stream)
				os.chmod(path, 0o600)
				with self.lock:
					if generation == self.generation:
						os.replace(path, self.token_path)
			finally:
				if os.path.exists(path):
					os.unlink(path)

	def start(self):
		with self.io:
			with self.lock:
				if self.tokens or (self.pending and self.clock() < self.pending["expires"]):
					return self.status()
				self.generation += 1
				generation = self.generation
				self.pending = None
			# Retry reads the current configuration without doing I/O in status().
			configured = _read(self.client_path)
			if configured:
				self._client, self.mode = configured, "api"
			elif not self.tokens:
				if self.mode != "tv" or self.client_failed:
					self._client = None
				self.mode = "tv"
			try:
				client = self.client()
			except Error:
				with self.lock:
					if generation == self.generation:
						self.client_failed = True
				raise
			with self.lock:
				if generation != self.generation:
					return self.status()
				self.client_failed = False
			form = {"client_id":client["client_id"], "scope":TV_SCOPE if self.mode == "tv" else SCOPE}
			if self.mode == "tv":
				form.update(device_id=os.urandom(16).hex(), model_name="HD Satelit")
			result = self.http((TV_OAUTH if self.mode == "tv" else OAUTH) + "device/code", form)
			if result.get("error") in ("invalid_client", "unauthorized_client"):
				with self.lock:
					if generation == self.generation:
						self.client_failed = True
						self.message = N_("YouTube a refuzat conectarea. Cere un cod nou.")
				return self.status()
			url = result.get("verification_url") or result.get("verification_uri") or ""
			parsed = urlsplit(url)
			code = result.get("user_code")
			if not (isinstance(result.get("device_code"), str) and result["device_code"]
				and isinstance(code, str) and 0 < len(code) <= 64 and code.isascii() and code.isprintable() and parsed.scheme == "https"
				and parsed.netloc in ("www.google.com", "google.com", "accounts.google.com", "youtube.com", "www.youtube.com", "yt.be")):
				raise Error(N_("Conectarea contului Google nu a putut fi pornită. Încearcă din nou."))
			interval = max(5, min(60, int(result.get("interval") or 5)))
			# QR generation is CPU; it stays on the same worker as the request, never in tick().
			from Components.HdsQr import matrice
			qr = matrice(url)
			with self.lock:
				if generation == self.generation:
					self.pending = dict(device_code=result["device_code"], user_code=code,
						qr=qr,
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
					self.message = N_("Codul Google a expirat. Cere un cod nou.")
					return self.status()
				self.pending["next"] = self.clock() + p["interval"]
			client = self.client()
			form = dict(client)
			form.update({"code" if self.mode == "tv" else "device_code":p["device_code"],
				"grant_type":"http://oauth.net/grant_type/device/1.0" if self.mode == "tv" else "urn:ietf:params:oauth:grant-type:device_code"})
			result = self.http((TV_OAUTH if self.mode == "tv" else OAUTH) + "token", form)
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
						expires=self.clock()+int(result.get("expires_in") or 3600), mode=self.mode)
					if self.mode == "tv":
						self.tokens["tv_client"] = dict(self._client)
					self.pending = None
					self.message = N_("Contul Google este legat.")
				else:
					self.pending = None
					if error in ("invalid_client", "unauthorized_client"):
						self.client_failed = True
					self.message = N_("Conectarea Google a fost refuzată sau a expirat. Cere un cod nou.")
			if result.get("access_token"):
				self._save()
		return self.status()

	def token(self, rejected=None):
		with self.io:
			with self.lock:
				if self.tokens.get("access_token") and self.tokens.get("access_token") != rejected and self.clock()+60 < self.tokens.get("expires", 0):
					return self.tokens["access_token"]
				refresh = self.tokens.get("refresh_token")
				generation = self.generation
			if not refresh:
				raise Error(N_("Leagă mai întâi contul Google din butonul Cont."))
			result = self.http((TV_OAUTH if self.mode == "tv" else OAUTH) + "token", dict(self.client(), refresh_token=refresh, grant_type="refresh_token"))
			error = None
			with self.lock:
				if generation != self.generation:
					raise Error(N_("Contul Google a fost deconectat."))
				if not result.get("access_token"):
					if result.get("error") == "invalid_grant":
						self.tokens = {}
					error = Error(N_("Accesul Google nu a putut fi reînnoit. Încearcă din nou din butonul Cont."))
				else:
					self.tokens.update(access_token=result["access_token"], refresh_token=result.get("refresh_token") or refresh,
						expires=self.clock()+int(result.get("expires_in") or 3600))
			self._save()
			if error:
				raise error
			with self.lock:
				if generation != self.generation:
					raise Error(N_("Contul Google a fost deconectat."))
				return self.tokens["access_token"]

	def request(self, url, form=None):
		"""Renews rejected access only once, even if the local time says it is valid."""
		with self.lock:
			generation = self.generation
		token = self.token()
		for attempt in (1, 2):
			try:
				result = self.http(url, form, bearer=token) if form is not None else self.http(url, bearer=token)
			except Error as error:
				if error.kind != "authorization":
					raise
				result = {"error":{"code":401}}
			with self.lock:
				if generation != self.generation:
					raise Error(N_("Contul Google a fost deconectat."))
			error = result.get("error")
			if not (isinstance(error, dict) and error.get("code") == 401):
				return result
			if attempt == 1:
				token = self.token(rejected=token)
		raise Error(N_("Accesul Google a fost refuzat. Leagă din nou contul din butonul Cont."))

	def remember_name(self, generation, name):
		with self.lock:
			if generation != self.generation or not self.tokens or not name:
				return
			self.tokens["display_name"] = name
		self._save()

	def disconnect(self):
		# Local removal happens immediately, including while an older request is in flight.
		with self.lock:
			token = self.tokens.get("refresh_token") or self.tokens.get("access_token")
			self.generation += 1
			generation = self.generation
			self.tokens, self.pending = {}, None
			self.message = N_("Contul Google a fost deconectat aici.")
		self._save()
		if token:
			try:
				result = self.http(OAUTH + "revoke", {"token":token})
				if result.get("error"):
					raise Error()
			except Error:
				with self.lock:
					if generation == self.generation:
						self.message = N_("Contul a fost deconectat aici. Retragerea accesului la Google nu a fost confirmată.")
		return self.status()

	def lista(self, kind, playlist="", page=""):
		if self.mode == "tv":
			return self._tv_lista(kind, playlist, page)
		if kind in ("history", "watch-later"):
			raise Error(N_("Clientul Google configurat oferă abonamente și playlisturi. Pentru istoricul contului și Vizionez mai târziu folosește conectarea TV."))
		if kind not in ("subscriptions", "playlists", "items") or (kind == "items" and not re.fullmatch(r"[A-Za-z0-9_-]{2,128}", playlist)):
			raise Error(N_("Lista contului Google nu este validă."))
		params = {"part":"snippet", "maxResults":50}
		if kind == "items":
			params["playlistId"] = playlist
		else:
			params["mine"] = "true"
		if page:
			params["pageToken"] = page[:2048]
		with self.lock:
			generation = self.generation
		result = self.request(API + {"items":"playlistItems"}.get(kind,kind) + "?" + urlencode(params))
		with self.lock:
			if generation != self.generation:
				raise Error(N_("Contul Google a fost deconectat."))
		if result.get("error"):
			raise Error(N_("Această listă Google nu a putut fi citită. Verifică accesul contului din butonul Cont."))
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

	def player(self, video, language="ro"):
		"""Use only the locally linked TV account; tokens stay inside this transport."""
		from Components import HdsYouTube as Y
		with self.lock:
			if self.mode != "tv" or not self.tokens:
				raise Error(N_("Link a Google account first."))
			generation = self.generation
		version = (self._client or {}).get("version") or Y.CLIENTI_IMPLICITI["tv"]["clientVersion"]
		body = {"videoId": video, "contentCheckOk": True, "racyCheckOk": True,
			"context": {"client": {"clientName": "TVHTML5", "clientVersion": version, "hl": language}}}
		result = self.http(TV_API + "player?prettyPrint=false", body, bearer=self.token())
		with self.lock:
			if generation != self.generation:
				raise Error(N_("The Google account was disconnected."))
		return result

	def _tv_lista(self, kind, playlist="", page=""):
		from Components import HdsYouTube as Y
		pages = {"subscriptions":"FEsubscriptions", "history":"FEhistory", "watch-later":"VLWL", "playlists":"FElibrary"}
		if kind not in pages and kind != "items":
			raise Error(N_("Lista contului Google nu este validă."))
		if kind == "items" and not re.fullmatch(r"[A-Za-z0-9_-]{2,128}", playlist):
			raise Error(N_("Lista contului Google nu este validă."))
		body = {"continuation":page} if page else {"browseId":("VL" + playlist) if kind == "items" else pages[kind]}
		with self.lock:
			generation = self.generation
		version = (self._client or {}).get("version") or Y.CLIENTI_IMPLICITI["tv"]["clientVersion"]
		body["context"] = {"client":{"clientName":"TVHTML5", "clientVersion":version,
			"hl":Y._limba_tara(_menu_language())[0]}}
		result = self.request(TV_API + "browse?prettyPrint=false", body)
		with self.lock:
			if generation != self.generation:
				raise Error(N_("Contul Google a fost deconectat."))
		if result.get("error"):
			raise Error(N_("Lista contului YouTube nu a putut fi citită. Încearcă din nou sau reconectează contul."))
		items, cont = Y.elemente_tv(result)
		classic, more = Y.elemente(result)
		seen = {(e["fel"], e["id"]) for e in items}
		items += [e for e in classic if (e["fel"], e["id"]) not in seen]
		# The library can include History and WL shelves; here we display only playlists.
		if kind == "playlists":
			items = [e for e in items if e.get("fel") == "lista" and e.get("id") not in ("WL", "HL", "VLWL", "VLHL")]
		for e in items:
			if e.get("fel") == "lista":
				pid = e["id"][2:] if e["id"].startswith("VL") else e["id"]
				e["id"] = "GACC_" + pid
		cont = cont or more
		continuation = "GTV." + base64.urlsafe_b64encode(json.dumps([kind,playlist,str(cont)[:2048]]).encode()).decode("ascii") if cont else None
		return items, continuation

	def continua(self, value):
		try:
			if len(value) > 4096:
				raise ValueError()
			prefix = "GTV." if value.startswith("GTV.") else "GACC."
			if not value.startswith(prefix) or (prefix == "GTV." and self.mode != "tv"):
				raise ValueError()
			kind, playlist, page = json.loads(base64.urlsafe_b64decode(value[len(prefix):]).decode("utf-8"))
			if not all(isinstance(v,str) for v in (kind,playlist,page)):
				raise ValueError()
		except (ValueError, TypeError):
			raise Error(N_("Lista contului Google nu este validă.")) from None
		return self.lista(kind,playlist,page)


def _menu_language():
	try:
		from Components.Language import language
		return language.getLanguage()
	except ImportError:
		return "en_US"


def account():
	global _singleton
	with _singleton_lock:
		if _singleton is None:
			_singleton = Account()
		return _singleton
