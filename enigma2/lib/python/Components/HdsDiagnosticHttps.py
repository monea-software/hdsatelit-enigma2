# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Passive HTTPS diagnostics. No requests, URLs, credentials or exception values are retained."""
import ipaddress
import threading
import time
from urllib.parse import urlsplit


def N_(text):
	return text


TEXT = N_("Several secure connections failed although public DNS is reachable. A router, sign-in page or network filter may be interfering.")


class Diagnostic:
	def __init__(self, ceas=time.monotonic, jurnal=print):
		self.ceas, self.jurnal = ceas, jurnal
		self._zavor = threading.Lock()
		self._gazde = {}
		self._activ = False
		self._ultima = None

	def noteaza(self, rezultate, retea_buna):
		acum = self.ceas()
		with self._zavor:
			self._gazde = {g: t for g, t in self._gazde.items() if 0 <= acum - t <= 30}
			for adresa, ok, eroare in rezultate:
				try:
					p = urlsplit(adresa)
					gazda = p.hostname
				except ValueError:
					continue
				if p.scheme != "https" or not gazda:
					continue
				if ok:
					self._gazde.clear()
					self._activ = False
					self._ultima = None
					return
				text = str(getattr(eroare, "reason", eroare) or "").lower()
				if any(w in text for w in ("not yet valid", "has expired", "certificate expired")):
					continue
				if any(w in text for w in ("certificate_verify_failed", "certificate verify failed", "handshake failure", "handshake_failure")):
					if len(self._gazde) < 64 or gazda in self._gazde:
						self._gazde[gazda] = acum
			if not retea_buna:
				self._gazde.clear()
				self._activ = False
				return
			if len(self._gazde) >= 2:
				if not self._activ:
					self.jurnal("[HdsDiagnosticHttps] " + TEXT)
				self._activ = True
				self._ultima = acum

	def mesaj(self):
		with self._zavor:
			return TEXT if self._activ and self._ultima is not None and 0 <= self.ceas() - self._ultima <= 120 else ""


_unic = Diagnostic()


def _reteaBuna():
	# One coherent snapshot; a new check in progress is not fresh evidence yet.
	try:
		from Components import HdsStareRetea as R
		u = R._unic[0]
		if u is None:
			return False
		with u._zavor:
			cod, sursa, cand, lucreaza = u.cod, u.sursa, u.t_verificare, u.lucreaza
		proaspat = not lucreaza and cand is not None and 0 <= u.ceas() - cand <= 90
		try:
			dns_public = ipaddress.ip_address(sursa).is_global
		except ValueError:
			dns_public = False
		return bool(proaspat and cod == R.OK and dns_public)
	except (ImportError, AttributeError):
		return False


def noteaza(rezultate):
	# Called on network workers. No additional network or disk access.
	_unic.noteaza(rezultate, _reteaBuna())


def mesaj():
	text = _unic.mesaj()
	if not text or not _reteaBuna():
		return ""
	try:
		import builtins
		return builtins._(text)
	except AttributeError:
		return text
