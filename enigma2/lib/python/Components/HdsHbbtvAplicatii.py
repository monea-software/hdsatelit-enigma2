# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HbbTV applications from the image list and the reason why an application fails to start, closes, or is not shown.

DATA FILE (data/hbbtv-aplicatii.json, on receiver /usr/share/enigma2/hbbtv-aplicatii.json; additions in
/etc/enigma2/hbbtv-aplicatii.json, with the same format: lists are appended, profile replaces the one in the
image). A list entry: {"adresa": "host/path_start", "contine": "text" (if any)}; matches the address in AIT
without schema, with host in lowercase (adresa_scurta, finds). Lists: compatibility, audience, blue,
consent. Without file or if corrupted: DATE_IMPLICITE.

COMPATIBILITY (alege_agent, config_cu_profil): compatibility with applications in the "compatibility" list. NEW
VERSION (alege_agent, list "versiune_noua"): applications that start the video only when the receiver declares itself
HbbTV/1.5.1 (VERSIUNE_NOUA) receive the receiver agent with that version; others remain on VERSIUNE_SUSTINUTA from
Components/HdsHbbtv.py (ADN PLAY moves from 1.3 upwards on MediaSource, where the video does not work).

START KEY (tasta_pornire): applications in the "blue" list (or with blueButton=true in the address) open with
BLUE, not RED: at the user's RED, the receiver sends them VK_BLUE instead of VK_RED (Components/HdsHbbtvPornire).
Measured on receiver: application starts, shows nothing on screen, does not respond to RED and opens the
first screen (cookie question) at BLUE.

REASON (reason): from known facts when the application failed to start, closed by itself, or was not
  shown in time: no-internet receiver cannot reach the internet (address is not found and public DNS servers
  do not respond either); non-existent-address host name no longer exists (NXDOMAIN or no
  address), with good internet; clock page certificate refused due to receiver clock (common
                      helper Components/HdsCeasHttps; its translated text
  is the message); expired-certificate page certificate expired, with good receiver clock (renewed by the station;
                      TVs refuse the page
  similarly); certificate page certificate is invalid for another reason (different name, unknown issuer, not
                      yet valid), with good
  receiver clock; moved-page page from AIT, or the one the page redirects to, returns
  404 or 410; empty-page page returns 200 without any bytes (or spaces only);
  tv-only address is in the "compatibility" list and the application was not
  shown; audience address is in audience, or page title says "Telemetry", and the application was not
  shown; blue address is in blue (or has blueButton=true) and the application was not shown;
  consent address is in consent and the application was not shown;
  encrypted channel is encrypted and not visible (black screen verdict, Components/HdsEcranNegru.py), when
                      nothing else was found.
Internet facts are brought by Research, on a separate thread (never on thread enigma2): host name (DNS), page from AIT with
the same User-Agent (urllib follows HTTP redirects), moves written in the page (meta refresh, location = "..."
in the page or in at most MAX_SCRIPTURI of its scripts) and the response of the page to which it moves. At most
MAX_OCTETI are read per request; nothing is executed from what comes in.

Upper part does not import enigma2: tested on PC."""

from __future__ import absolute_import

import json
import os
import re
import socket
import threading
import time

try:
	from urllib.parse import urljoin, urlsplit
	from urllib.request import Request, urlopen
	from urllib.error import HTTPError
except ImportError:  # Python 2 (old tests only)
	from urlparse import urljoin, urlsplit  # noqa: F401
	from urllib2 import Request, urlopen, HTTPError  # noqa: F401

CALE_DATE = "/usr/share/enigma2/hbbtv-aplicatii.json"
CALE_OM = "/etc/enigma2/hbbtv-aplicatii.json"
LISTE = ("compatibilitate", "audienta", "albastru", "consimtamant", "versiune_noua")
# AS201 (0.8.0, Lanus, SF8008, support 263769, 25.11.2026): RaiPlay launcher (Rai, Rai Movie from DVB-T) does not request any movie
# when agent says HbbTV/1.2.1; with HbbTV/1.5.1 it requests DASH stream on A/V object (A/B test on his receiver). Playback
# of that stream on player and other Rai applications: untested on human.
VERSIUNE_NOUA = (1, 5, 1)
_VERSIUNE_AGENT = re.compile(r"^HbbTV/[0-9]+\.[0-9]+\.[0-9]+")
MAX_INTRARI = 500
MAX_FISIER = 256 * 1024

PROFIL_IMPLICIT = {"producator": "LGE", "model": "55UR78003LK", "versiune": "WEBOS23 03.40.80", "placa": "W23_K24N",
	"familie": "LaTivu_2.0_2023"}
DATE_IMPLICITE = {
	"profil": PROFIL_IMPLICIT,
	"compatibilitate": [{"adresa": "hbbtv.mediaset.net/app/"}, {"adresa": "hbbtv.prosiebensat1puls4.com/extern/redorbit/"},
		{"adresa": "hbbtv.redbutton.de/extern/redorbit/"}],
	"audienta": [{"adresa": "hbbtv-ikosystem.ikomg.com/"}],
	"albastru": [{"adresa": "france24.tv.dotscreen.com/", "contine": "bluebutton=true"}],
	"consimtamant": [{"adresa": "r9.hbbtv.media/"}],
	"versiune_noua": [{"adresa": "www.raiplay.it/hbbtv/"}],
}

# reasons (text keys from Components/HdsHbbtvPornire.TEXTE: "motiv-" + code)
FARA_INTERNET = "fara-internet"
INEXISTENTA = "adresa-inexistenta"
MUTATA = "pagina-mutata"
GOALA = "pagina-goala"
TELEVIZOARE = "numai-televizoare"
AUDIENTA = "audienta"
ALBASTRU = "albastru"
CONSIMTAMANT = "consimtamant"
CRIPTAT = "criptat"
CERTIFICAT_EXPIRAT = "certificat-expirat"
CERTIFICAT = "certificat"
MOTIVE = (FARA_INTERNET, INEXISTENTA, MUTATA, GOALA, TELEVIZOARE, AUDIENTA, ALBASTRU, CONSIMTAMANT, CRIPTAT,
	CERTIFICAT_EXPIRAT, CERTIFICAT)
# key sent to the application at the user's RED (tasta_pornire)
TASTA_ROSU, TASTA_ALBASTRU = "rosu", "albastru"
# certificate refused due to receiver clock: text given by Components/HdsCeasHttps (research["clock"])
CEAS = "ceas"

# how the application ended (kind), from Components/HdsHbbtvPornire
NU_A_PORNIT, INCHISA_SINGURA, NEARATATA = "nu-a-pornit", "s-a-inchis-singura", "nu-s-a-aratat"

# browser User-Agent prefix (WPE WebKit); research puts it in front of the HbbTV part, so the server sees the
# same request as from the browser
PREFIX_WEBKIT = "Mozilla/5.0 (X11; Linux armv7l) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/60.5 Safari/605.1.15"
TIMP_CERERE_S = 5.0
TIMP_TOTAL_S = 15.0
MAX_OCTETI = 256 * 1024
MAX_SCRIPT = 128 * 1024
MAX_SCRIPTURI = 3
MAX_MUTARI = 2
INTERNET_TINTE = (("1.1.1.1", 53), ("8.8.8.8", 53))
COD_MUTATA = (404, 410)
SEMNE_AUDIENTA = ("telemetry",)
_CAMP = re.compile(r"[^A-Za-z0-9 ._+-]")


def _jurnal(text):
	print("[HdsHbbtvAplicatii] %s" % text)


# ---------------------------------------------------------------- data file

def _intrare(x):
	"""A good entry from a list, or None: address (host/path, without schema, without spaces), short contains."""
	if isinstance(x, str):
		x = {"adresa": x}
	if not isinstance(x, dict):
		return None
	a = str(x.get("adresa") or "").strip().lower()
	a = re.sub(r"^[a-z]+://", "", a)
	if not a or len(a) > 200 or any(c in a for c in " \t\r\n") or "/" not in a and "." not in a:
		return None
	rez = {"adresa": a}
	c = str(x.get("contine") or "").strip().lower()
	if c:
		rez["contine"] = c[:100]
	return rez


def _profil(x):
	"""Cleaned profile (same signs as in HdsHbbtv.agent_hbbtv), or None if something is missing."""
	if not isinstance(x, dict):
		return None
	rez = {}
	for cheie in ("producator", "model", "versiune", "placa", "familie"):
		v = " ".join(_CAMP.sub("", str(x.get(cheie) or "")).split())[:40]
		rez[cheie] = v
	if not (rez["producator"] and rez["model"] and rez["familie"]):
		return None
	return rez


def date_curate(brut, peste=None):
	"""Data from the image file (`brut`) and user additions (`peste`), cleaned: lists of good entries, at most
	MAX_INTRARI each, good profile (of additions, if good, otherwise of the image, otherwise PROFIL_IMPLICIT)."""
	rez = {"profil": dict(PROFIL_IMPLICIT)}
	for nume in LISTE:
		rez[nume] = []
	for sursa in (brut, peste):
		if not isinstance(sursa, dict):
			continue
		p = _profil(sursa.get("profil"))
		if p:
			rez["profil"] = p
		for nume in LISTE:
			lista = sursa.get(nume)
			if not isinstance(lista, list):
				continue
			for x in lista:
				i = _intrare(x)
				if i and i not in rez[nume] and len(rez[nume]) < MAX_INTRARI:
					rez[nume].append(i)
	return rez


def _citeste_json(cale):
	try:
		if os.path.getsize(cale) > MAX_FISIER:
			_jurnal("%s prea mare" % cale)
			return None
		with open(cale, "rb") as f:
			return json.loads(f.read().decode("utf-8"))
	except (IOError, OSError):
		return None
	except ValueError as e:
		_jurnal("%s stricat: %s" % (cale, e.__class__.__name__))
		return None


_CACHE = {"cheie": None, "date": None}


def citeste_date(cale=CALE_DATE, cale_om=CALE_OM):
	"""Data, read again only when files have changed (size and time). Image file missing or corrupted:
	DATE_IMPLICITE (plus user additions)."""
	cheie = []
	for c in (cale, cale_om):
		try:
			s = os.stat(c)
			cheie.append((c, s.st_size, s.st_mtime))
		except OSError:
			cheie.append((c, None, None))
	cheie = tuple(cheie)
	if _CACHE["cheie"] == cheie and _CACHE["date"] is not None:
		return _CACHE["date"]
	brut = _citeste_json(cale)
	if not isinstance(brut, dict):
		brut = DATE_IMPLICITE
	date = date_curate(brut, _citeste_json(cale_om))
	_CACHE["cheie"], _CACHE["date"] = cheie, date
	return date


# ---------------------------------------------------------------- addresses

def adresa_scurta(url):
	"""Address without schema, with lowercase host and without standard port: "host/path?query" (with path "/" when
	missing). For anything not http(s): ""."""
	try:
		p = urlsplit((url or "").strip())
	except ValueError:
		return ""
	if p.scheme.lower() not in ("http", "https") or not p.hostname:
		return ""
	gazda = p.hostname.lower()
	try:
		port = p.port
	except ValueError:
		return ""
	if port and not (p.scheme.lower() == "http" and port == 80 or p.scheme.lower() == "https" and port == 443):
		gazda += ":%d" % port
	rez = gazda + (p.path or "/")
	if p.query:
		rez += "?" + p.query
	return rez


def gaseste(url, lista):
	"""First entry from `lista` matching the address (beginning and, if present, requested text), or None."""
	a = adresa_scurta(url)
	if not a:
		return None
	mic = a.lower()
	for x in lista or ():
		if mic.startswith(x["adresa"]) and (not x.get("contine") or x["contine"] in mic):
			return x
	return None


def gazda(url):
	try:
		return (urlsplit(url or "").hostname or "").lower()
	except ValueError:
		return ""


# ---------------------------------------------------------------- compatibilitatea

def _agent_hbbtv():
	try:
		from Components import HdsHbbtv as H
	except ImportError:  # on PC, in tests, Components is actually the module folder.
		import HdsHbbtv as H
	return H.agent_hbbtv


def agent_profil(profil):
	"""HbbTV part of User-Agent for profile (without capabilities)."""
	p = _profil(profil) or dict(PROFIL_IMPLICIT)
	return _agent_hbbtv()(p["producator"], p["model"], p["versiune"], placa=p["placa"], familie=p["familie"])


def tasta_pornire(url, date):
	"""TASTA_ALBASTRU for applications that open with BLUE (list "blue" or blueButton=true in address), otherwise
	TASTA_ROSU."""
	if gaseste(url, (date or {}).get("albastru")) or "bluebutton=true" in adresa_scurta(url).lower():
		return TASTA_ALBASTRU
	return TASTA_ROSU


def cu_versiune(agent, versiune=VERSIUNE_NOUA):
	"""HbbTV part of User-Agent with another declared version ("HbbTV/1.2.1 (...)" -> "HbbTV/1.5.1 (...)")."""
	return _VERSIUNE_AGENT.sub("HbbTV/%d.%d.%d" % tuple(versiune), agent or "", count=1)


def alege_agent(url, agent_receptor, date):
	"""(the HbbTV part of the User-Agent, the profile or None) for the application at `url`: compatibility with applications in
	the list; with address in "versiune_noua", the declared version is VERSIUNE_NOUA."""
	noua = gaseste(url, (date or {}).get("versiune_noua")) is not None
	if gaseste(url, (date or {}).get("compatibilitate")) is None:
		return (cu_versiune(agent_receptor) if noua else agent_receptor), None
	p = _profil(date.get("profil")) or dict(PROFIL_IMPLICIT)
	agent = agent_profil(p)
	return (cu_versiune(agent) if noua else agent), p


def config_cu_profil(config, profil):
	"""Configuration/LocalSystem (Components/HdsHbbtvPornire.config_hbbtv) with profile values."""
	c = dict(config or {})
	if profil:
		c.update({"vendorName": profil.get("producator", ""), "modelName": profil.get("model", ""),
			"familyName": profil.get("familie", ""), "softwareVersion": profil.get("versiune", ""),
			"hardwareVersion": profil.get("placa", "")})
	return c


# ---------------------------------------------------------------- reason (clean part)

def _pagina_rea(cercetare):
	"""MOVED / EMPTY from page and its redirect responses, or None."""
	for p in (cercetare or {}).get("pagini") or ():
		cod = p.get("cod")
		if cod in COD_MUTATA:
			return MUTATA
		if cod == 200 and p.get("gol"):
			return GOALA
	return None


def motiv(fel, url, cercetare=None, date=None, criptat=False):
	"""Reason (one of REASONS) or None. type: NU_A_PORNIT (first page did not arrive), INCHISA_SINGURA (closed
	itself before showing), NOT_SHOWN (started, but without show() in time). research: Research result (None while
	not finished); data: citeste_date(); encrypted: channel is encrypted and not visible."""
	c = cercetare or {}
	date = date or {}
	if c.get("internet") is False:
		return FARA_INTERNET
	if c.get("dns") == "inexistent":
		return INEXISTENTA
	if c.get("ceas"):
		return CEAS
	if c.get("certificat"):
		return CERTIFICAT_EXPIRAT if c.get("certificat") == "expirat" else CERTIFICAT
	rea = _pagina_rea(c)
	if rea:
		return rea
	if fel == NEARATATA:
		if gaseste(url, date.get("compatibilitate")):
			return TELEVIZOARE
		titlu = (c.get("titlu") or "").lower()
		if gaseste(url, date.get("audienta")) or any(s in titlu for s in SEMNE_AUDIENTA):
			return AUDIENTA
		if gaseste(url, date.get("albastru")) or "bluebutton=true" in adresa_scurta(url).lower():
			return ALBASTRU
		if gaseste(url, date.get("consimtamant")):
			return CONSIMTAMANT
	if criptat:
		return CRIPTAT
	return None


# ---------------------------------------------------------------- research (on its thread)

def _text(date):
	for cod in ("utf-8", "latin-1"):
		try:
			return date.decode(cod)
		except UnicodeError:
			continue
	return ""


def _fara_comentarii(text):
	return "\n".join(r for r in text.splitlines() if not r.strip().startswith("//"))


def mutari_in_pagina(html, baza):
	"""Addresses to which the page moves it, written directly: meta refresh, then location = / location.href
	= / location.replace("...") outside comment lines. At most MAX_MUTARI, only http(s)."""
	rez = []
	m = re.search(r"<meta[^>]*http-equiv\s*=\s*['\"]refresh['\"][^>]*content\s*=\s*['\"][^'\"]*url\s*=\s*([^'\"]+)['\"]",
		html, re.I)
	if m:
		rez.append(urljoin(baza, m.group(1).strip()))
	for m in re.finditer(r"location(?:\.href)?\s*=\s*['\"]([^'\"]+)['\"]|location\.(?:replace|assign)\(\s*['\"]([^'\"]+)['\"]",
			_fara_comentarii(html)):
		u = (m.group(1) or m.group(2) or "").strip()
		if u and not u.startswith(("#", "javascript:")):
			rez.append(urljoin(baza, u))
	bune = []
	for u in rez:
		if u.lower().startswith(("http://", "https://")) and u not in bune:
			bune.append(u)
	return bune[:MAX_MUTARI]


def scripturi_in_pagina(html, baza):
	rez = []
	for m in re.finditer(r"<script[^>]*\bsrc\s*=\s*['\"]([^'\"]+)['\"]", html, re.I):
		u = urljoin(baza, m.group(1).replace("&amp;", "&"))
		if u.lower().startswith(("http://", "https://")) and u not in rez:
			rez.append(u)
	return rez[:MAX_SCRIPTURI]


def _baza(html, final):
	m = re.search(r"<base[^>]*\bhref\s*=\s*['\"]([^'\"]+)['\"]", html, re.I)
	return urljoin(final, m.group(1)) if m else final


def _titlu(html):
	m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
	return " ".join(m.group(1).split())[:80] if m else ""


def proba_internet(tinte=INTERNET_TINTE, limita=2.0):
	"""True if at least one TCP connection to public DNS servers succeeds (like Components/HdsStareRetea)."""
	for g, port in tinte:
		try:
			s = socket.create_connection((g, port), limita)
			s.close()
			return True
		except Exception:
			continue
	return False


class Cercetare(object):
	"""Internet facts for application address, gathered on a separate thread. ready() tells if finished, result()
	gives dictionary: {"dns": "ok" | "non-existent" | "error", "internet": True | False | None,
	"pages": [{"url", "code", "bytes", "empty"}], "title"}. Network functions can be provided (PC tests)."""

	def __init__(self, url, agent, rezolva=None, deschide=None, internet=None, porneste=True, ceas=None):
		self.url, self.agent = url, agent
		self._rezolva = rezolva or socket.getaddrinfo
		self._deschide = deschide or self._deschide_urllib
		self._internet = internet or proba_internet
		self._ceas = ceas or time.time
		self._rez = {"dns": None, "internet": None, "pagini": [], "titlu": ""}
		self._gata = threading.Event()
		if porneste:
			fir = threading.Thread(target=self.ruleaza, name="HdsHbbtvMotiv")
			fir.daemon = True
			fir.start()

	def gata(self):
		return self._gata.is_set()

	def rezultat(self):
		return self._rez if self._gata.is_set() else None

	def _deschide_urllib(self, url, maxim):
		"""(code, read bytes, final address); code = HTTP code or error name."""
		cerere = Request(url, headers={"User-Agent": self.agent, "Accept": "*/*"})
		try:
			import ssl
			ctx = ssl.create_default_context()
		except Exception:
			ctx = None
		try:
			r = urlopen(cerere, timeout=TIMP_CERERE_S, context=ctx) if ctx is not None else urlopen(cerere, timeout=TIMP_CERERE_S)
			try:
				return getattr(r, "status", None) or r.getcode(), r.read(maxim), r.geturl()
			finally:
				r.close()
		except HTTPError as e:
			return e.code, b"", url
		except Exception as e:
			self._ceasul(e)
			return e.__class__.__name__, b"", url

	def _ceasul(self, eroare):
		"""Certificate refused due to receiver clock (common help Components/HdsCeasHttps): its text, already translated, remains
		in the result ("clock") and becomes the reason. Refused with correct clock: its type ("expired", "other",
		"nu_inca", "unknown") remains in the result ("certificate"), reason certificate-expired or certificate."""
		if self._rez.get("ceas") or self._rez.get("certificat"):
			return
		try:
			try:
				from Components import HdsCeasHttps
			except ImportError:  # on PC, in tests, Components is actually the module folder.
				import HdsCeasHttps
			text = HdsCeasHttps.mesaj(eroare)
			fel = None if text else HdsCeasHttps.felCertificat(eroare)
		except Exception:
			text = fel = None
		if text:
			self._rez["ceas"] = text
		elif fel:
			self._rez["certificat"] = fel

	def _dns(self, gazda_):
		try:
			if not self._rezolva(gazda_, None):
				return "inexistent"
			return "ok"
		except socket.gaierror as e:
			nr = e.args[0] if e.args else None
			if nr in (getattr(socket, "EAI_NONAME", -2), getattr(socket, "EAI_NODATA", -5), 11001, 11004):
				return "inexistent"
			return "eroare"
		except Exception:
			return "eroare"

	def _pagina(self, url, maxim=MAX_OCTETI):
		cod, date, final = self._deschide(url, maxim)
		p = {"url": url, "cod": cod, "octeti": len(date), "gol": cod == 200 and not date.strip()}
		self._rez["pagini"].append(p)
		return p, date, final

	def ruleaza(self):
		try:
			self._ruleaza()
		except Exception as e:
			_jurnal("cercetarea: %s" % e.__class__.__name__)
		finally:
			self._gata.set()

	def _ruleaza(self):
		inceput = self._ceas()
		g = gazda(self.url)
		if not g:
			return
		self._rez["dns"] = self._dns(g)
		if self._rez["dns"] != "ok":
			self._rez["internet"] = bool(self._internet())
			if self._rez["internet"] is False:
				self._rez["dns"] = "eroare"     # without internet it is not known if the name exists
			return
		p, date, final = self._pagina(self.url)
		if not isinstance(p["cod"], int):
			self._rez["internet"] = bool(self._internet())
			return
		self._rez["internet"] = True
		if p["cod"] != 200 or p["gol"]:
			return
		html = _text(date)
		self._rez["titlu"] = _titlu(html)
		baza = _baza(html, final)
		tinte = mutari_in_pagina(html, baza)
		if not tinte:
			for s in scripturi_in_pagina(html, baza):
				if self._ceas() - inceput > TIMP_TOTAL_S:
					return
				cod, js, _f = self._deschide(s, MAX_SCRIPT)
				if cod == 200 and js:
					tinte = mutari_in_pagina(_text(js), baza)
					if tinte:
						break
		for u in tinte:
			if self._ceas() - inceput > TIMP_TOTAL_S:
				return
			if adresa_scurta(u) == adresa_scurta(final):
				continue
			self._pagina(u)


def rand_jurnal(fel, url, cod, cercetare=None):
	"""A line for browser error log: kind, reason, host and HTTP codes (without page path)."""
	c = cercetare or {}
	coduri = ",".join(str(p.get("cod")) + ("/gol" if p.get("gol") else "") for p in c.get("pagini") or ())
	return "%s hbbtv fel=%s motiv=%s gazda=%s dns=%s internet=%s pagini=%s%s" % (time.strftime("%Y-%m-%d %H:%M:%S"),
		fel, cod or "-", gazda(url) or "-", c.get("dns") or "-", c.get("internet"), coduri or "-",
		(" certificat=%s" % c.get("certificat")) if c.get("certificat") else "")
