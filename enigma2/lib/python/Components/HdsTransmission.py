# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Client RPC propriu pentru daemonul Transmission, fara dependente Python externe.

Contractul HTTP/JSON este cel public al daemonului. Operatiile sunt sincrone, ca
API-ul cerut de plugin; au timeout si nu sunt reluate dupa un raspuns pierdut.
Singura retransmitere HTTP este negocierea CSRF, inaintea executarii operatiei.
"""
import base64
from collections import namedtuple
from collections.abc import Mapping
from datetime import timedelta
from http.client import HTTPException
import json
import os
import re
import socket
import threading
from urllib.error import HTTPError, URLError
from urllib.request import Request, ProxyHandler, HTTPRedirectHandler, build_opener

__all__ = ("Client", "Torrent", "Session", "File", "TransmissionError", "TransmissionAuthError",
	"TransmissionConnectError", "TransmissionTimeoutError")
MAX_RASPUNS = 16 * 1024 * 1024
MAX_TORRENT = 8 * 1024 * 1024
Field = namedtuple("Field", "value modified", defaults=(False,))


class TransmissionError(Exception):
	def __init__(self, message="Eroare RPC Transmission", original=None, **kwargs):
		super().__init__(message)
		self.message, self.original = message, original


class TransmissionAuthError(TransmissionError):
	pass


class TransmissionConnectError(TransmissionError):
	pass


class TransmissionTimeoutError(TransmissionConnectError):
	pass


def _snake(name):
	text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(name))
	return text.replace("-", "_").lower()


def _date(value):
	if isinstance(value, dict):
		return _Data(value)
	if isinstance(value, list):
		return [_date(item) for item in value]
	return value


class _Fields(Mapping):
	def __init__(self, data):
		self.data = data

	def __getitem__(self, key):
		return Field(self.data[key])

	def __iter__(self):
		return iter(self.data)

	def __len__(self):
		return len(self.data)


class _Data(Mapping):
	def __init__(self, fields):
		self._data = {_snake(key): value for key, value in fields.items()}

	def __getitem__(self, key):
		return self._data[_snake(key)]

	def __iter__(self):
		return iter(self._data)

	def __len__(self):
		return len(self._data)

	def __getattr__(self, key):
		if key.startswith("_"):
			raise AttributeError(key)
		try:
			return _date(self[key])
		except KeyError:
			raise AttributeError(key) from None

	@property
	def fields(self):
		return _Fields(self)

	def get_data(self):
		return dict(self)


class Session(_Data):
	pass


class File(_Data):
	@property
	def length(self):
		return self["size"]

	@property
	def bytes_completed(self):
		return self["completed"]


_STARI = {0: "stopped", 1: "check pending", 2: "checking", 3: "download pending",
	4: "downloading", 5: "seed pending", 6: "seeding"}
_PRIORITATI = {-1: "low", 0: "normal", 1: "high"}


class Torrent(_Data):
	def __init__(self, fields=None, **kwargs):
		super().__init__(fields or kwargs.get("fields", {}))

	@property
	def progress(self):
		return float(self["percentDone"]) * 100

	@property
	def status(self):
		return _STARI.get(self.get("status"), "unknown")

	@property
	def eta(self):
		eta = self.get("eta", -1)
		return timedelta(seconds=eta) if isinstance(eta, (int, float)) and eta >= 0 else None

	def format_eta(self):
		eta = self.eta
		return str(eta) if eta is not None else "Unknown" if self.get("eta") == -2 else "Not available"

	def get_files(self):
		rows, stats = self.get("files", []), self.get("fileStats", [])
		wanted, priorities = self.get("wanted", []), self.get("priorities", [])
		files = []
		for index, row in enumerate(rows):
			row = _Data(row)
			stat = _Data(stats[index]) if index < len(stats) else {}
			selected = stat.get("wanted", wanted[index] if index < len(wanted) else None)
			priority = stat.get("priority", priorities[index] if index < len(priorities) else None)
			files.append(File(dict(id=index, name=row.get("name", ""), size=row.get("length"),
				completed=stat.get("bytesCompleted", row.get("bytesCompleted")),
				selected=bool(selected) if selected is not None else None, priority=_PRIORITATI.get(priority))))
		return files

	def files(self):
		return {file.id: file.get_data() for file in self.get_files()}


class _FaraRedirectionare(HTTPRedirectHandler):
	def redirect_request(self, req, fp, code, msg, headers, newurl):
		return None


_CAMPURI = (
	"id", "name", "status", "percentDone", "rateDownload", "rateUpload", "eta", "error", "errorString",
	"totalSize", "sizeWhenDone", "leftUntilDone", "uploadedEver", "downloadedEver", "uploadRatio", "downloadDir",
	"files", "fileStats", "priorities", "wanted", "hashString", "peersConnected", "peersGettingFromUs",
	"peersSendingToUs", "seedRatioLimit", "seedRatioMode", "downloadLimit", "downloadLimited", "uploadLimit",
	"uploadLimited", "bandwidthPriority", "addedDate", "doneDate", "isFinished", "isStalled", "activityDate",
	"comment", "creator", "pieceCount", "pieceSize", "recheckProgress", "peer-limit", "honorsSessionLimits",
	"trackers", "trackerStats")
_PARAMETRI_TORRENT = { _snake(name): name for name in (
	"bandwidthPriority", "downloadLimit", "downloadLimited", "uploadLimit", "uploadLimited", "honorsSessionLimits",
	"seedRatioLimit", "seedRatioMode", "seedIdleLimit", "seedIdleMode", "queuePosition", "trackerAdd", "trackerRemove",
	"trackerReplace", "trackerList", "peer-limit", "files-wanted", "files-unwanted", "priority-high", "priority-low",
	"priority-normal", "download-dir")}


def _ids(ids):
	if ids is None:
		return None
	if isinstance(ids, (int, str, Torrent)):
		ids = [ids]
	result = []
	for item in ids:
		item = item.id if isinstance(item, Torrent) else item
		if isinstance(item, bool) or not isinstance(item, (int, str)):
			raise ValueError("Identificator de transfer invalid")
		if isinstance(item, int) and item < 0 or isinstance(item, str) and not item:
			raise ValueError("Identificator de transfer invalid")
		result.append(item)
		if len(result) > 8192:
			raise ValueError("Prea multe transferuri intr-o singura cerere")
	return result


class Client:
	def __init__(self, host="127.0.0.1", port=9091, username=None, password=None,
		protocol="http", path="/transmission/rpc", timeout=10, logger=None):
		if protocol not in ("http", "https") or any(c in str(host) for c in "/@?#\r\n"):
			raise ValueError("Adresa RPC invalida")
		port = int(port)
		if not 1 <= port <= 65535 or not str(path).startswith("/") or any(c in str(path) for c in "\r\n"):
			raise ValueError("Port sau cale RPC invalida")
		host = str(host)
		if ":" in host and not host.startswith("["):
			host = "[" + host + "]"
		self._url = "%s://%s:%d%s" % (protocol, host, port, path)
		self.timeout = timeout
		self._auth = "Basic " + base64.b64encode((str(username) + ":" + str(password or "")).encode("utf-8")).decode("ascii") if username is not None else None
		self._opener = build_opener(ProxyHandler({}), _FaraRedirectionare())
		self._session_id, self._session = None, None
		self._tag, self._new = 0, False
		self._lock = threading.RLock()
		self.get_session()

	def _http(self, payload, timeout):
		body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
		if len(body) > MAX_RASPUNS:
			raise TransmissionError("Cererea RPC este prea mare")
		interval = timeout if timeout is not None else self.timeout
		if isinstance(interval, (list, tuple)):
			interval = max(float(t) for t in interval if t is not None)
		for incercare in range(2):
			headers = {"Content-Type": "application/json", "Accept": "application/json"}
			if self._auth is not None:
				headers["Authorization"] = self._auth
			if self._session_id:
				headers["X-Transmission-Session-Id"] = self._session_id
			try:
				with self._opener.open(Request(self._url, data=body, headers=headers, method="POST"), timeout=interval) as response:
					raw = response.read(MAX_RASPUNS + 1)
			except HTTPError as error:
				code = error.code
				session_id = error.headers.get("X-Transmission-Session-Id") if error.headers is not None else None
				error.close()
				if code == 409 and session_id and incercare == 0:
					self._session_id = session_id
					continue
				if code in (401, 403):
					raise TransmissionAuthError("Daemonul Transmission a refuzat autentificarea sau accesul (HTTP %d)" % code) from None
				raise TransmissionConnectError("Daemonul Transmission a raspuns cu HTTP %d" % code) from None
			except (TimeoutError, socket.timeout):
				raise TransmissionTimeoutError("Daemonul Transmission nu a raspuns la timp") from None
			except URLError as error:
				cls = TransmissionTimeoutError if isinstance(error.reason, (TimeoutError, socket.timeout)) else TransmissionConnectError
				raise cls("Nu se poate contacta daemonul Transmission") from None
			except (OSError, HTTPException):
				raise TransmissionConnectError("Conexiunea cu daemonul Transmission s-a intrerupt") from None
			if len(raw) > MAX_RASPUNS:
				raise TransmissionError("Raspunsul RPC este prea mare")
			try:
				result = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
			except (ValueError, UnicodeError, RecursionError):
				raise TransmissionError("Daemonul Transmission a trimis un raspuns JSON invalid") from None
			if not isinstance(result, dict):
				raise TransmissionError("Raspunsul RPC nu este un obiect")
			return result

	def _rpc(self, method, arguments=None, timeout=None):
		with self._lock:
			self._tag += 1
			tag = self._tag
			for negociere in range(2):
				args = arguments or {}
				if self._new:
					args = {_snake(key): value for key, value in args.items()}
					if "fields" in args:
						args["fields"] = [_snake(name) for name in args["fields"]]
					payload = dict(jsonrpc="2.0", method=_snake(method), params=args, id=tag)
				else:
					payload = dict(method=method, arguments=args, tag=tag)
				reply = self._http(payload, timeout)
				error = reply.get("error")
				if isinstance(error, dict):
					if method == "session-get" and not self._new and negociere == 0 and error.get("code") in (-32600, -32601):
						self._new = True
						continue
					raise TransmissionError("Daemonul Transmission: %s" % str(error.get("message", "eroare RPC"))[:512])
				if reply.get("id" if self._new else "tag", tag) != tag:
					raise TransmissionError("Raspunsul RPC nu apartine cererii curente")
				if self._new:
					data = reply.get("result")
				else:
					if reply.get("result") != "success":
						raise TransmissionError("Daemonul Transmission: %s" % str(reply.get("result", "raspuns incomplet"))[:512])
					data = reply.get("arguments", {})
				if not isinstance(data, dict):
					raise TransmissionError("Date RPC invalide")
				return _Data(data)

	def get_session(self, timeout=None):
		self._session = Session(self._rpc("session-get", timeout=timeout))
		if not self._session.get("version") or self._session.get("rpc_version") is None:
			raise TransmissionError("Raspunsul nu contine versiunea daemonului Transmission")
		semver = self._session.get("rpc_version_semver")
		if semver and str(semver).split(".")[0].isdigit() and int(str(semver).split(".")[0]) >= 6:
			self._new = True
		return self._session

	@property
	def session(self):
		return self._session

	@property
	def rpc_version(self):
		return self._session.get("rpc_version")

	def session_stats(self, timeout=None):
		return Session(self._rpc("session-stats", timeout=timeout))

	def set_session(self, timeout=None, **kwargs):
		args = {key.replace("_", "-"): value for key, value in kwargs.items() if value is not None}
		for snake, wire in (("seed_ratio_limit", "seedRatioLimit"), ("seed_ratio_limited", "seedRatioLimited")):
			if kwargs.get(snake) is not None:
				args.pop(snake.replace("_", "-"), None)
				args[wire] = kwargs[snake]
		self._rpc("session-set", args, timeout)

	def get_torrents(self, ids=None, arguments=None, timeout=None):
		fields = list(arguments) if arguments is not None else list(_CAMPURI)
		if "id" not in fields:
			fields.append("id")
		args = {"fields": fields}
		ids = _ids(ids)
		if ids is not None:
			args["ids"] = ids
		rows = self._rpc("torrent-get", args, timeout).get("torrents")
		if not isinstance(rows, list) or not all(isinstance(row, Mapping) for row in rows):
			raise TransmissionError("Lista transferurilor lipseste din raspuns")
		return [Torrent(row) for row in rows]

	def get_torrent(self, torrent_id, arguments=None, timeout=None):
		rows = self.get_torrents([torrent_id], arguments, timeout)
		if len(rows) != 1:
			raise TransmissionError("Transferul cerut nu exista sau identificatorul este ambiguu")
		return rows[0]

	def list(self, timeout=None):
		return {torrent.id: torrent for torrent in self.get_torrents(timeout=timeout)}

	def _actiune(self, method, ids, timeout=None, **args):
		ids = _ids(ids)
		if ids is not None:
			args["ids"] = ids
		self._rpc(method, args, timeout)

	def start_torrent(self, ids=None, bypass_queue=False, timeout=None):
		self._actiune("torrent-start-now" if bypass_queue else "torrent-start", ids, timeout)

	def stop_torrent(self, ids=None, timeout=None):
		self._actiune("torrent-stop", ids, timeout)

	start, stop = start_torrent, stop_torrent

	def remove_torrent(self, ids, delete_data=False, timeout=None):
		self._actiune("torrent-remove", ids, timeout, **{"delete-local-data": bool(delete_data)})

	def change_torrent(self, ids, timeout=None, **kwargs):
		args = {_PARAMETRI_TORRENT.get(_snake(key), key.replace("_", "-")): value for key, value in kwargs.items() if value is not None}
		self._actiune("torrent-set", ids, timeout, **args)

	def set_torrent_files(self, files, timeout=None):
		for torrent_id, changes in files.items():
			args = {}
			for file_id, data in changes.items():
				file_id = int(file_id)
				if file_id < 0:
					raise ValueError("Index de fisier invalid")
				if data.get("selected") is not None:
					args.setdefault("files_wanted" if data["selected"] else "files_unwanted", []).append(file_id)
				if data.get("priority") is not None:
					priority = _PRIORITATI.get(data["priority"], data["priority"])
					if priority not in ("low", "normal", "high"):
						raise ValueError("Prioritate de fisier invalida")
					args.setdefault("priority_" + priority, []).append(file_id)
			if args:
				self.change_torrent([torrent_id], timeout, **args)

	def add_torrent(self, torrent, timeout=None, **kwargs):
		args = {_PARAMETRI_TORRENT.get(_snake(key), key.replace("_", "-")): value for key, value in kwargs.items() if value is not None}
		if isinstance(torrent, str) and torrent.startswith(("magnet:", "http://", "https://")):
			args["filename"] = torrent
		else:
			if isinstance(torrent, os.PathLike) or isinstance(torrent, str) and os.path.isfile(torrent):
				with open(torrent, "rb") as stream:
					content = stream.read(MAX_TORRENT + 1)
			elif hasattr(torrent, "read"):
				content = torrent.read(MAX_TORRENT + 1)
			else:
				content = torrent
			if isinstance(content, str):
				try:
					content = base64.b64decode(content, validate=True)
				except ValueError:
					raise ValueError("Este necesar un URL, un fisier torrent sau continutul lui") from None
			elif isinstance(content, bytes) and not content.startswith(b"d"):
				try:
					decodat = base64.b64decode(content, validate=True)
					if decodat.startswith(b"d"):
						content = decodat
				except ValueError:
					pass
			if not isinstance(content, bytes) or not content or len(content) > MAX_TORRENT:
				raise ValueError("Continut torrent invalid sau prea mare")
			args["metainfo"] = base64.b64encode(content).decode("ascii")
		data = self._rpc("torrent-add", args, timeout)
		row = data.get("torrent-added") or data.get("torrent-duplicate")
		if not isinstance(row, Mapping) or row.get("id") is None:
			raise TransmissionError("Daemonul nu a confirmat adaugarea transferului")
		return self.get_torrent(row["id"], timeout=timeout)
