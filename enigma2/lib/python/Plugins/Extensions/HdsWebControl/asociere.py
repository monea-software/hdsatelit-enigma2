# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# asociere.py: browsers logged into the receiver (session with cookie).
#
# The 6-digit code shown on the TV and written in the browser has been completely removed. At home, the web interface works without
# anything to write. Only when the user has set a password from the home network (Components/HdsParolaLocala.py) and checked the web
# interface, the browser writes the password once (plugin.py, POST /login) and receives a random secret here (cookie HttpOnly,
# SameSite=Strict, valid for one year, adaugaSesiune); ONLY its fingerprint stays on the disk (sha256).
#
# The module does not import anything from enigma2 or Twisted, so it can be tested on a PC. All calls come from the
# reactor thread (same as the enigma2 loop) or from the settings screen (same thread); the lock below is just a safety
# net, not a requirement.
#
# What remains of the previous guard (defends against an internet page opened in the user's browser, not against the user):
# - session secret is never written to disk, only sha256(secret); the file has 0600 permissions and is written
#   atomically (new file + os.replace);
# - panel CSRF token is derived from the secret with HMAC, so it does not need to be kept anywhere;
# - the Host header must be the receiver's address (gazdaPermisa): otherwise, an internet page that re-binds its
#   name to the receiver's IP (DNS rebinding) sends Origin equal to Host and bypasses the Origin check.
#
# A SINGLE list for all devices: each entry has the `tip` field ("browser" or "application"; application-type
# entries are from before and remain only so the file is not lost).
#
# QR codes on the TV (web interface on phone, translation configuration) have the simple page address, without token: at
# home, the web interface does not ask for anything, and the code must work anytime and be bookmarkable. Old addresses
# /t/<token> lead directly to the first page (plugin.py, JetonQrResource).

import hashlib
import hmac
import json
import os
import secrets
import threading
import time

try:
	from urllib.parse import urlsplit
except ImportError:  # Python 2, just so the module does not crash on import on old tools
	from urlparse import urlsplit

def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself if it doesn't exist (PC probes)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text

NUME_COOKIE = "hds_sesiune"
ANTET_CSRF = "X-HDS-CSRF"
CALE_IMPLICITA = "/etc/enigma2/hdswebcontrol-browsere.json"

DURATA_SESIUNE_S = 365 * 24 * 3600
MAX_BROWSERE = 20
INTERVAL_SALVARE_FOLOSIRE_S = 24 * 3600
# below this date (01.01.2020) the receiver clock was not yet set when the session was created
# (receiver sometimes starts with 1970 time until synchronization)
CEAS_MINIM_PLAUZIBIL = 1577836800

_CARACTERE_SECRET = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")

TIP_BROWSER = "browser"
TIP_APLICATIE = "aplicatie"
TIPURI = (TIP_BROWSER, TIP_APLICATIE)
LUNGIME_MAXIMA_NUME = 40


def numeAparat(text):
	"""Name sent by the application (e.g., phone model), cleaned: letters, digits, space, and . - _ ( ) +,
	maximum 40 characters. Appears on TV and in the settings screen; nothing else passes."""
	if not text:
		return ""
	curat = "".join(c for c in str(text) if c.isalnum() or c in " .-_()+")
	curat = " ".join(curat.split())[:LUNGIME_MAXIMA_NUME].strip()
	return curat


def formatSecretValid(secret):
	"""Cookie secret has the form of secrets.token_urlsafe(32): 43 base64url characters."""
	if not secret or not isinstance(secret, str):
		return False
	if len(secret) < 32 or len(secret) > 100:
		return False
	return all(c in _CARACTERE_SECRET for c in secret)


def amprenta(secret):
	return hashlib.sha256(secret.encode("ascii")).hexdigest()


def csrfPentru(secret):
	"""Panel CSRF token, derived from the session secret. A foreign page cannot find it: it cannot read the
	cookie (HttpOnly) nor the panel page (no CORS on it, and SameSite=Strict does not send the cookie
	from another site)."""
	return hmac.new(secret.encode("ascii"), b"hds-csrf-v1", hashlib.sha256).hexdigest()


def _gazdaSiPort(schema, netloc):
	"""('http', '10.0.0.20:8080') -> ('10.0.0.20', 8080). Returns None for any weird form."""
	try:
		bucati = urlsplit("//" + netloc)
		gazda = bucati.hostname
		port = bucati.port
	except ValueError:
		return None
	if not gazda:
		return None
	if bucati.username is not None or bucati.password is not None:
		return None
	if port is None:
		port = 443 if schema == "https" else 80
	return (gazda.lower(), port)


def acelasiOrigin(antet_host, origin, referer, schema="http"):
	"""True only if the request comes from a page served by the receiver itself (same host and same port as
	the Host header). Looks first at Origin (sent by browsers on any POST); if missing, at Referer. Without
	either, the response is False: better a legitimate request refused than a foreign one received.
	`schema` is the received request schema ("https" on the receiver's HTTPS port, https_web.py): the page must
	have the same schema, so an http page does not pass as an https page and vice versa."""
	if not antet_host or schema not in ("http", "https"):
		return False
	asteptat = _gazdaSiPort(schema, antet_host.strip())
	if asteptat is None:
		return False
	sursa = None
	if origin:
		origin = origin.strip()
		if origin.lower() == "null":
			return False
		sursa = origin
	elif referer:
		sursa = referer.strip()
	if not sursa:
		return False
	try:
		bucati = urlsplit(sursa)
	except ValueError:
		return False
	if bucati.scheme.lower() != schema:
		return False
	primit = _gazdaSiPort(schema, bucati.netloc)
	return primit is not None and primit == asteptat


def _esteIPv4Scris(gazda):
	"""'10.0.0.20' yes, '0x7f.1', '1.2.3', '10.0.0.20.nip.io' no: four numbers 0-255, digits only."""
	parti = gazda.split(".")
	if len(parti) != 4:
		return False
	for parte in parti:
		if not parte or len(parte) > 3 or any(c not in "0123456789" for c in parte):
			return False
		if int(parte) > 255:
			return False
	return True


def gazdaPermisa(antet_host, nume_proprii=()):
	"""True if the Host header names the receiver itself: an IPv4 address written with digits, 'localhost', or
	one of `nume_proprii` (receiver's network name, e.g., 'viper4kv20' and 'viper4kv20.local'), with any
	port. Why (DNS rebinding): a page from the internet, opened in a home browser, can rebind its
	name (evil.example) to the receiver's IP; the browser then sends Host: evil.example and Origin:
	http://evil.example, equal, so the Origin check alone is not enough. An address written with digits cannot be
	rebound, and the receiver's name is not the attacker's. Without Host (no browser sends such a thing), or with
	any other name: False. Names are compared exactly, never as a suffix."""
	if not antet_host:
		return False
	gazda_port = _gazdaSiPort("http", antet_host.strip())
	if gazda_port is None:
		return False
	gazda = gazda_port[0]
	if gazda.endswith("."):
		gazda = gazda[:-1]  # 'localhost.' is the same name as 'localhost'
	if _esteIPv4Scris(gazda) or gazda == "localhost":
		return True
	for nume in nume_proprii:
		if nume and gazda == nume.strip().lower().rstrip("."):
			return True
	return False


def numeBrowser(user_agent):
	"""A short and readable name, from a fixed vocabulary (never text copied from the header, so nothing to
	escape on display): 'Chrome on Windows', 'Safari on iPhone', 'Browser'."""
	ua = user_agent or ""
	if "Edg/" in ua or "EdgA/" in ua or "EdgiOS/" in ua:
		browser = "Edge"
	elif "OPR/" in ua or "Opera" in ua:
		browser = "Opera"
	elif "SamsungBrowser/" in ua:
		browser = "Samsung Internet"
	elif "Firefox/" in ua or "FxiOS/" in ua:
		browser = "Firefox"
	elif "Chrome/" in ua or "CriOS/" in ua or "Chromium/" in ua:
		browser = "Chrome"
	elif "Safari/" in ua:
		browser = "Safari"
	elif ua.startswith("curl/"):
		browser = "curl"
	else:
		browser = _t("Browser")
	if "iPhone" in ua:
		sistem = "iPhone"
	elif "iPad" in ua:
		sistem = "iPad"
	elif "Android" in ua:
		sistem = "Android"
	elif "Tizen" in ua or "Web0S" in ua or "SMART-TV" in ua or "SmartTV" in ua:
		sistem = "televizor"
	elif "Windows" in ua:
		sistem = "Windows"
	elif "CrOS" in ua:
		sistem = "ChromeOS"
	elif "Macintosh" in ua or "Mac OS X" in ua:
		sistem = "Mac"
	elif "Linux" in ua:
		sistem = "Linux"
	else:
		sistem = ""
	return "%s pe %s" % (browser, sistem) if sistem else browser


def _adresaCurata(adresa):
	"""Client IP address, digits, dots, and colons only (IPv6), maximum 45 characters."""
	if not adresa:
		return ""
	adresa = str(adresa)[:45]
	return adresa if all(c in "0123456789abcdefABCDEF.:" for c in adresa) else ""


class Asociere(object):
	"""Browsers that entered (on disk, fingerprints only)."""

	def __init__(self, cale=CALE_IMPLICITA, ceas=time.time, ceas_monoton=time.monotonic, jurnal=None):
		self._cale = cale
		self._ceas = ceas
		self._monoton = ceas_monoton
		self._jurnal = jurnal or (lambda text: None)
		self._lacat = threading.RLock()
		self._browsere = None  # list of dictionaries, loaded on first use

	# ------------------------------------------------------------------ file
	def _incarca(self):
		if self._browsere is not None:
			return
		self._browsere = []
		try:
			with open(self._cale, "r") as f:
				date = json.load(f)
		except (IOError, OSError):
			return  # does not exist yet: no associated browser
		except ValueError:
			self._jurnal("fisierul browserelor e stricat, pornesc cu lista goala")
			return
		intrari = date.get("browsere", []) if isinstance(date, dict) else []
		for intrare in intrari if isinstance(intrari, list) else []:
			if self._intrareValida(intrare):
				self._browsere.append(intrare)

	@staticmethod
	def _intrareValida(intrare):
		if not isinstance(intrare, dict):
			return False
		h = intrare.get("hash")
		if not isinstance(h, str) or len(h) != 64 or any(c not in "0123456789abcdef" for c in h):
			return False
		if not isinstance(intrare.get("id"), str) or not intrare["id"]:
			return False
		for camp in ("creat", "folosit"):
			if not isinstance(intrare.get(camp), (int, float)):
				return False
		if not isinstance(intrare.get("nume"), str):
			intrare["nume"] = _t("Browser")
		if not isinstance(intrare.get("adresa"), str):
			intrare["adresa"] = ""
		if intrare.get("tip") not in TIPURI:
			intrare["tip"] = TIP_BROWSER  # entries written before the `tip` field were all browsers
		return True

	def _salveaza(self):
		date = {"versiune": 1, "browsere": self._browsere}
		nou = self._cale + ".nou"
		try:
			fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
			with os.fdopen(fd, "w") as f:
				json.dump(date, f, indent=1, sort_keys=True)
				f.flush()
				try:
					os.fsync(f.fileno())
				except OSError:
					pass
			try:
				os.chmod(nou, 0o600)
			except OSError:
				pass
			os.replace(nou, self._cale)
			return True
		except (IOError, OSError) as eroare:
			self._jurnal("nu am putut salva lista browserelor: %s" % eroare)
			try:
				os.remove(nou)
			except OSError:
				pass
			return False

	# ------------------------------------------------------------------ login with password from the home network
	def adaugaSesiune(self, user_agent="", adresa=""):
		"""A browser wrote the correct password (plugin.py, POST /login): (secret, entry without fingerprint). The secret exists in
		plain text only now, for the cookie."""
		with self._lacat:
			secret = secrets.token_urlsafe(32)
			intrare = self._adaugaBrowser(secret, numeBrowser(user_agent), _adresaCurata(adresa), TIP_BROWSER)
			return secret, self._faraAmprenta(intrare)

	# ------------------------------------------------------------------ associated devices (browsers and apps)
	def _adaugaBrowser(self, secret, nume, adresa, tip=TIP_BROWSER):
		self._incarca()
		acum = self._ceas()
		self._scoateExpirate(acum)
		while len(self._browsere) >= MAX_BROWSERE:
			cel_mai_vechi = min(self._browsere, key=lambda b: b.get("folosit", 0))
			self._browsere.remove(cel_mai_vechi)
		intrare = {
			"id": secrets.token_hex(4),
			"hash": amprenta(secret),
			"tip": tip,
			"nume": nume,
			"adresa": adresa,
			"creat": int(acum),
			"folosit": int(acum),
		}
		self._browsere.append(intrare)
		self._salveaza()
		return intrare

	@staticmethod
	def _expirat(intrare, acum):
		creat = intrare["creat"]
		if acum < creat:
			return False  # receiver clock is behind the creation moment: we do not expire unfairly
		if creat < CEAS_MINIM_PLAUZIBIL:
			return False  # created when the clock was still in 1970; the year starts at the first correct time (_potrivesteCeasul)
		return acum - creat > DURATA_SESIUNE_S

	def _potrivesteCeasul(self, acum):
		"""Sessions made when the receiver clock was still in 1970 receive the current date, as soon as
		the clock is correct, so the validity year runs from a real date. Returns True if it changed something."""
		if acum < CEAS_MINIM_PLAUZIBIL:
			return False
		schimbat = False
		for intrare in self._browsere:
			if intrare["creat"] < CEAS_MINIM_PLAUZIBIL:
				intrare["creat"] = int(acum)
				schimbat = True
			if intrare["folosit"] < CEAS_MINIM_PLAUZIBIL:
				intrare["folosit"] = int(acum)
				schimbat = True
		return schimbat

	def _scoateExpirate(self, acum):
		"""Fixes dates made with the wrong clock and removes expired sessions. True if something changed."""
		schimbat = self._potrivesteCeasul(acum)
		inainte = len(self._browsere)
		self._browsere = [b for b in self._browsere if not self._expirat(b, acum)]
		return schimbat or inainte != len(self._browsere)

	def _cauta(self, secret):
		if not formatSecretValid(secret):
			return None
		h = amprenta(secret)
		gasit = None
		for intrare in self._browsere:
			# no exit on first match: time does not say at which position the browser is
			if secrets.compare_digest(h, intrare["hash"]):
				gasit = intrare
		return gasit

	def sesiune(self, secret, tip=None):
		"""Device entry (without fingerprint) if the secret is good and unexpired, otherwise None. With `tip`, only one
		device of that type passes (cookie receives only browsers: an application's secret does not become a cookie)."""
		with self._lacat:
			self._incarca()
			intrare = self._cauta(secret)
			if intrare is None:
				return None
			if tip is not None and intrare.get("tip", TIP_BROWSER) != tip:
				return None
			acum = self._ceas()
			schimbat = self._potrivesteCeasul(acum)
			if self._expirat(intrare, acum):
				self._browsere.remove(intrare)
				self._salveaza()
				return None
			if acum - intrare["folosit"] >= INTERVAL_SALVARE_FOLOSIRE_S or acum < intrare["folosit"]:
				# last use is written to disk at most once a day (receiver flash memory)
				intrare["folosit"] = int(acum)
				schimbat = True
			if schimbat:
				self._salveaza()
			return self._faraAmprenta(intrare)

	def csrfValid(self, secret, primit):
		if not primit or not formatSecretValid(secret):
			return False
		return hmac.compare_digest(csrfPentru(secret).encode("ascii"), primit.strip().encode("utf-8", "replace"))

	def deconecteaza(self, secret):
		"""Remove the browser with this secret ('Disconnect this browser' button in the panel)."""
		with self._lacat:
			self._incarca()
			intrare = self._cauta(secret)
			if intrare is None:
				return False
			self._browsere.remove(intrare)
			self._salveaza()
			return True

	def deconecteazaToate(self, pastreaza=None):
		"""Remove all devices (browsers and applications). `pastreaza`: secret
		of a browser that remains (the one that requested the new key for the panel from the web). Returns how many were
		removed."""
		with self._lacat:
			self._incarca()
			ramas = self._cauta(pastreaza) if pastreaza else None
			if ramas is not None and ramas.get("tip", TIP_BROWSER) != TIP_BROWSER:
				ramas = None
			numar = len(self._browsere) - (1 if ramas is not None else 0)
			self._browsere = [ramas] if ramas is not None else []
			self._salveaza()
			return numar

	def listaBrowsere(self):
		"""Fingerprint-free copies, recently used ones first (for the settings screen)."""
		with self._lacat:
			self._incarca()
			if self._scoateExpirate(self._ceas()):
				self._salveaza()
			lista = [self._faraAmprenta(b) for b in self._browsere]
		lista.sort(key=lambda b: b["folosit"], reverse=True)
		return lista

	@staticmethod
	def _faraAmprenta(intrare):
		return dict((k, v) for k, v in intrare.items() if k != "hash")
