# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Readers, clients, and last log lines of the running access module, read from its web interface, on the
receiver (127.0.0.1). Only in HDSatelit image.

I use the Decryption Information screen (Screens/CamInfo.py, opened from OK > About decryption on the running module,
from INFO and from the menu) and the Conditional Access web page (HdsWebControl/acces_conditionat_web.py, route
/api/conditional-access-log), so that on the TV one can see at a glance, without a navigator, what the module page shows.

Source: web interface API of OSCam family modules (OSCam, OSCam-emu, -smod, Retuned: /oscamapi; NCam:
/ncamapi), i.e.:
  - <api>.json?part=status: module clients; type r (local reader) and p (network reader) are readers, type
    c are clients (e.g., dvbapi, receiver link); s, h, m, a, x belong to the module itself and are not shown;
  - <api>.html?part=status&appendlog=1: log kept in memory by the module (loghistorylines), in <log><![CDATA[...]]>. A module
from another family (404 response on both) gives nothing, without a message.

Rules:
  - read-only, only towards 127.0.0.1 (or ::1), on the interface port found by Components/HdsModuleAcces.py from the
    module configuration (httpport); nothing sent outside the receiver and nothing changed in the module;
  - on the home network the interface works without a password (that is how our configurations come). When it still asks
    (401), the username and password from the module configuration are tried once (HdsNavigator/intrare_cam.date_intrare, like
    for the navigator); if it still does not work, the reading stops (whoever calls does not try again until reopening: many
    wrong attempts close the interface, failban);
  - called ONLY on a separate thread (requests have a timeout); result is a simple dictionary;
  - reader and client addresses (ip, port) are not kept; nothing from readers or the log is written to the
    enigma2 log (it ends up in tester reports). The
module does not import enigma: PC tests load it alone and provide a test HTTP server."""
import json
import os
import re
import socket
import ssl
import stat
import time

try:
	from urllib.parse import unquote
	from urllib.request import (HTTPBasicAuthHandler, HTTPDigestAuthHandler, HTTPHandler, HTTPPasswordMgrWithDefaultRealm,
		HTTPSHandler, Request, build_opener)
	from urllib.error import HTTPError, URLError
except ImportError:  # Python 2 (old tests only)
	from urllib import unquote
	from urllib2 import (HTTPBasicAuthHandler, HTTPDigestAuthHandler, HTTPHandler, HTTPPasswordMgrWithDefaultRealm,
		HTTPSHandler, Request, build_opener, HTTPError, URLError)

GAZDA = "127.0.0.1"
API = ("oscamapi", "ncamapi")       # in order of attempt; NCam first when the module name says so
TERMEN = 3.0                        # seconds for a request
OCTETI_MAXIM = 512 * 1024           # maximum read from a response
RANDURI_JURNAL = 10                 # last log lines shown
CLIENTI_MAXIM = 16
TEXT_MAXIM = 80                     # signs in a shown field (name, state, channel)
RAND_MAXIM = 200                    # signs in a shown log line
TIPURI_CITITOR = ("r", "p")
TIPURI_CLIENT = ("c",)
# The API uses the same field for reader labels and result codes.
_REZULTATE_ECM = frozenset(("found", "cache1", "cache2", "cache3", "not found", "timeout",
	"sleeping", "fake", "invalid", "corrupt", "no card", "expdate", "disabled", "stopped"))
# what the module writes in <log> when it does not keep the log in memory (loghistorylines = 0)
FARA_ISTORIC = "loghistorylines is set to 0"

# errors returned in "error"
NU_RASPUNDE = "nu_raspunde"         # connection refused, timeout, corrupted response
PAROLA = "parola"                   # 401 and then username and password from configuration
FARA_API = "fara_api"               # not an OSCam family module (404 on both APIs)

_LOG = re.compile(r"<log>\s*<!\[CDATA\[(.*?)\]\]>\s*</log>", re.S)
# "2026/11/17 10:15:01 1A2B3C4D p (reader) text" -> "10:15:01 (reader) text": no date, no thread and type letter,
# so the line fits on screen
_RAND_JURNAL = re.compile(r"^(?:\d{4}/\d\d/\d\d\s+)?(\d\d:\d\d:\d\d)(?:\.\d+)?\s+(?:[0-9A-Fa-f]{8}\s+)?"
	r"(?:[a-zA-Z]\s+(?=\())?(.*)$")
_CONTROL = re.compile(u"[\u0000-\u001f\u007f-\u009f]")


def _scurt(text, maxim=TEXT_MAXIM):
	"""text to show: no control characters, no leading/trailing spaces, at most `maximum` signs"""
	if text is None:
		return ""
	if not isinstance(text, str):
		text = str(text)
	text = _CONTROL.sub(" ", text).strip()
	return text if len(text) <= maxim else text[:maxim - 1] + u"\u2026"


def ordine_api(nume=""):
	"""APIs in order of attempt: NCam first when module name contains ncam"""
	if "ncam" in (nume or "").lower():
		return ("ncamapi", "oscamapi")
	return API


class _Raspuns(object):
	__slots__ = ("cod", "date", "motiv")

	def __init__(self, cod, date=b"", motiv=""):
		self.cod, self.date, self.motiv = cod, date, motiv


class _DigestOData(HTTPDigestAuthHandler):
	"""Digest (as OSCam requires) with a single data attempt: urllib would retry wrong data 5 times, and each
	wrong attempt is counted by the module's failban"""

	def http_error_auth_reqed(self, auth_header, host, req, headers):
		if self.retried >= 1:
			raise HTTPError(req.full_url, 401, "digest", headers, None)
		return HTTPDigestAuthHandler.http_error_auth_reqed(self, auth_header, host, req, headers)


def cere_http(protocol, port, cale, intrare=None, termen=TERMEN, gazda=GAZDA):
	"""GET <protocol>://<host>:<port><path>. `intrare` = (user, password) or None. Returns _Response: code 0 when it was not possible
	to talk to the interface at all (reason = error class). Without verified certificate: it is the receiver itself."""
	url = "%s://%s:%d%s" % ("https" if protocol == "https" else "http", gazda, int(port), cale)
	manere = []
	if protocol == "https":
		context = ssl.create_default_context()
		context.check_hostname = False
		context.verify_mode = ssl.CERT_NONE
		manere.append(HTTPSHandler(context=context))
	else:
		manere.append(HTTPHandler())
	if intrare:
		parole = HTTPPasswordMgrWithDefaultRealm()
		parole.add_password(None, url, intrare[0], intrare[1])
		manere += [_DigestOData(parole), HTTPBasicAuthHandler(parole)]
	deschizator = build_opener(*manere)
	cerere = Request(url, headers={"Cache-Control": "no-cache", "Connection": "close"})
	try:
		r = deschizator.open(cerere, timeout=termen)
		try:
			return _Raspuns(r.getcode() or 200, r.read(OCTETI_MAXIM + 1)[:OCTETI_MAXIM])
		finally:
			r.close()
	except HTTPError as e:
		try:
			e.close()
		except Exception:
			pass
		return _Raspuns(e.code, b"", "HTTP %d" % e.code)
	except (URLError, socket.error, socket.timeout, ssl.SSLError, ValueError, OSError) as e:
		motiv = getattr(e, "reason", None) or e
		return _Raspuns(0, b"", motiv.__class__.__name__ if not isinstance(motiv, str) else motiv)


def _radacina(date):
	"""object under the oscam / ncam key in the JSON response (or first object, for other name)"""
	if isinstance(date, dict):
		for cheie in ("oscam", "ncam"):
			if isinstance(date.get(cheie), dict):
				return date[cheie]
		for v in date.values():
			if isinstance(v, dict):
				return v
	return {}


def _ecm(text):
	"""Accept positive millisecond values from both string and numeric JSON fields."""
	t = str(text or "").strip()
	return t if re.fullmatch(r"[0-9]{1,10}", t) and int(t) > 0 else ""


def _hex_nenul(text):
	"""True for a hexadecimal number other than 0 (srvid, caid from the client's current request)"""
	try:
		return int(str(text or "0").strip() or "0", 16) != 0
	except ValueError:
		return False


def _caid(text):
	text = str(text or "").strip()
	return text.upper().zfill(4) if re.fullmatch(r"[0-9a-fA-F]{1,4}", text) and int(text, 16) else ""


def _carduri(legatura, protocol):
	"""Explicit information only: local list or CCcam number, never ECM."""
	lista = legatura.get("entitlements")
	if not isinstance(lista, list):
		return None, None
	if protocol.lower().startswith("cccam"):
		if len(lista) == 1 and isinstance(lista[0], dict):
			v = str(lista[0].get("cccount", ""))
			if v.isdigit():
				return int(v), None
		return None, None
	# An empty list without explicit total can mean an incomplete API.
	total = str(legatura.get("totentitlements", ""))
	if total.isdigit() and int(total) == len(lista):
		caids = [_caid(x.get("caid")) for x in lista if isinstance(x, dict)]
		if len(caids) == len(lista) and all(caids):
			return len(lista), sorted(set(caids))
	return None, None


# The panel also manages personal entries. Require an explicit free-list marker.
_GRATUIT = re.compile(r"^(?:(?:simple[\s_-]*)?zoom[\s_-]+)?(?:free|gratuit[ăae]?)(?:$|[\s_:#\d-])", re.I)


def stare_din_json(text, servere=None, retea=None, timpi_dvbapi=None):
	"""(version, readers, clients) from <api>.json?part=status. Each: {name, protocol, state, channel, ecm}. Throws
	ValueError on a response that is not JSON."""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	date = json.loads(text.strip().lstrip("(").rstrip(")") if text.strip().startswith("(") else text)
	r = _radacina(date)
	cititoare, clienti = [], []
	intrari = (r.get("status") or {}).get("client") or []
	# A single unambiguous dvbapi request from the SAME snapshot. We do not
	# keep the CAID of the last read, another client, or a parallel recording.
	caids = set()
	raspunsuri = set()
	for c in intrari:
		if isinstance(c, dict) and c.get("type") == "c" and c.get("protocol") == "dvbapi":
			cerere = c.get("request") or {}
			timpi = c.get("times") or {}
			idle = str(timpi.get("idle", "")) if isinstance(timpi, dict) else ""
			if isinstance(cerere, dict) and _hex_nenul(cerere.get("srvid")) and re.fullmatch(r"[0-9]{1,10}", idle) and int(idle) <= 30:
				v = _caid(cerere.get("caid"))
				if v:
					caids.add(v)
					# Only match explicit answers from this snapshot. Neither a connection
					# nor an elapsed time proves success. Never display the raw field.
					answer = cerere.get("answered")
					if isinstance(answer, str) and answer and answer.lower() not in _REZULTATE_ECM:
						raspunsuri.add(answer)
					if timpi_dvbapi is not None:
						ms = _ecm(cerere.get("ecmtime"))
						if ms:
							timpi_dvbapi.append(int(ms))
	canal_caid = next(iter(caids)) if len(caids) == 1 else ""
	recente = []
	for c in intrari:
		if not isinstance(c, dict):
			continue
		tip = c.get("type") or ""
		if tip not in TIPURI_CITITOR + TIPURI_CLIENT:
			continue
		cerere = c.get("request") if isinstance(c.get("request"), dict) else {}
		legatura = c.get("connection") if isinstance(c.get("connection"), dict) else {}
		nume = unquote(c.get("rname_enc") or "") if tip in TIPURI_CITITOR else unquote(c.get("name_enc") or "")
		# without any request yet (srvid and caid 0000), channel ("unknown") and time say nothing
		are_cerere = _hex_nenul(cerere.get("srvid")) or _hex_nenul(cerere.get("caid"))
		rand = {
			"nume": _scurt(nume or c.get("desc") or ""),
			"protocol": _scurt(c.get("protocol") or ""),
			"stare": _scurt(legatura.get("status") or ""),
			"canal": _scurt(cerere.get("chname") or "") if are_cerere else "",
			"ecm": _ecm(cerere.get("ecmtime")) if are_cerere else "",
		}
		if tip in TIPURI_CITITOR:
			# Keep all reader rows for the separate tab, before the journal limit.
			# The HTTP response is already bounded by OCTETI_MAXIM.
			if servere is not None:
				servere.append(rand)
			if tip == "p" and retea is not None:
				# Never match a log entry against a description or a truncated display name.
				key = (nume.strip(), rand["protocol"].lower())
				free = bool(_GRATUIT.match(key[0]) or _GRATUIT.match(_scurt(c.get("desc"))))
				retea.append((rand, key, free))
			numar, disponibile = _carduri(legatura, rand["protocol"])
			if numar is not None:
				rand["carduri"] = numar
			if canal_caid and (numar == 0 or disponibile is not None):
				rand["caid_canal"] = canal_caid
				rand["are_caid"] = canal_caid in (disponibile or [])
			if nume in raspunsuri:
				rand["raspuns_recent"] = True
				recente.append(rand)
			else:
				# Keep every reader in the size-bounded response so the details match the totals.
				cititoare.append(rand)
		elif len(clienti) < CLIENTI_MAXIM:
			clienti.append(rand)
	return _scurt(r.get("version") or ""), recente + cititoare, clienti


# The display parser removes eight-digit thread IDs. Other widths can remain,
# and older logs identify the reader by its thread type alone.
_EVENIMENT = re.compile(
	r"^(?:[0-9a-f]{1,16}\s+)?"
	r"(?:(?:[pr]\s+(?:\(reader\)\s+)?|\(reader\)\s+)(.{1,80}?)\s+\[([^\]]{1,40})\]"
	r"|(?:p\s+)?cccam\(r\)\s+([^:]{1,80}):)\s+(?:ERROR:\s*)?"
	r"(login failed|login error|connect failed: connection timed out|connect failed: connection refused|"
	r"connect failed|connection refused|"
	r"connection timed out|connect timeout|connection timeout|timed out|timeout|"
	r"login invalid|invalid login|"
	r"login succeeded|connected|card added|no cards|connecting|reconnecting)\b", re.I)
_AUTENTIFICARE = ("LOGIN FAILED", "LOGIN ERROR", "LOGINFAILED", "LOGIN FAILED!", "LOGIN INVALID", "INVALID LOGIN")
_CONECTATE = ("CONNECTED", "CARDOK", "OK", "ACTIVE")
_CONEXIUNE = ("ERROR", "FAILURE", "CONNECT FAILED")
_REFUZATE = ("CONNECTION REFUSED", "REFUSED", "CONNECT FAILED: CONNECTION REFUSED")
_EXPIRATE = ("CONNECTION TIMED OUT", "CONNECT FAILED: CONNECTION TIMED OUT",
	"CONNECT TIMEOUT", "CONNECTION TIMEOUT", "TIMEOUT", "TIMED OUT")
_ESUATE = _AUTENTIFICARE + _CONEXIUNE + _REFUZATE + _EXPIRATE


_ECM_REUSIT = re.compile(r"(?:\(ecm\)|\(P:\s*[0-9a-f]{4}:|\([0-9a-f]{4}@)"
	r".{0,512}?:\s*found\s*\(([0-9]{1,10})\s*ms\)", re.I)


def jurnal_din_xml(text, randuri=RANDURI_JURNAL, evenimente=None, timpi_ecm=None, refuzuri=None):
	"""Read the log tail, optionally collecting recent events and successful ECM timings before truncation."""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	m = _LOG.search(text or "")
	if not m:
		return None
	continut = m.group(1)
	return _randuri_jurnal(continut, randuri, evenimente, timpi_ecm, refuzuri)


def _randuri_jurnal(continut, randuri, evenimente=None, timpi_ecm=None, refuzuri=None):
	# Keep control words local for both sources.
	continut = re.sub(r"(?i)(\bcw[01]?[ \t]*[=:][ \t]*)(?:[0-9a-f]{2}[ \t]*){8,32}(?![0-9a-f])",
		r"\1***", continut)
	if FARA_ISTORIC in continut:
		return None
	collect = evenimente is not None or timpi_ecm is not None or refuzuri is not None
	if collect:
		now = time.time()
		fmt = "%Y/%m/%d %H:%M:%S"
		start, end = (time.strftime(fmt, time.localtime(t)) for t in (now - 30, now))
		history = time.strftime(fmt, time.localtime(now - 7 * 60)) if refuzuri is not None else start
	rez = []
	for rand in continut.splitlines():
		rand = rand.strip()
		if not rand:
			continue
		p = _RAND_JURNAL.match(rand)
		if p:
			# Use only dated entries from this module's recent history, before slicing the visible log.
			if collect and history <= rand[:19] <= end:
				message = p.group(2).strip()
				recent = start <= rand[:19]
				event = _EVENIMENT.match(message) if refuzuri is not None or evenimente is not None else None
				if event:
					label, proto, legacy, status = event.groups()
					key = ((label or legacy).strip(), (proto or "cccam").lower())
					status = status.upper()
					if refuzuri is not None and status in _AUTENTIFICARE:
						refuzuri[key] = refuzuri.get(key, 0) + 1
					if recent and evenimente is not None and rand[:19] >= evenimente.get(key, ("", ""))[0]:
						evenimente[key] = (rand[:19], status)
				elif recent and timpi_ecm is not None:
					sample = _ECM_REUSIT.search(message)
					ms = int(sample.group(1)) if sample else 0
					if ms:
						timpi_ecm.append(ms)
			rand = p.group(1) + " " + re.sub(r"\s+", " ", p.group(2).strip())
		rez.append(_scurt(rand, RAND_MAXIM))
	return rez[-randuri:] if randuri else rez


def _date_intrare(port):
	"""interface username and password from module configuration (as in navigator), or None"""
	try:
		from Plugins.Extensions.HdsNavigator.intrare_cam import date_intrare
	except ImportError:
		return None
	try:
		return date_intrare(port)
	except Exception:
		return None


def interfata_pentru(nume, pid=None, H=None, sistem=None):
	"""{port, protocol, ...} of the web interface of the shown module (its name from the screen and the process working, from
	Components/HdsModuleAcces.interfete_web (the modules in the list by suffix, those started by another program by name or pid); otherwise
	from the given process (HdsModuleAcces.interfata_modul). None when it does not have one. On a separate thread."""
	if H is None:
		from Components import HdsModuleAcces as H
	sistem = sistem or H.SistemAcces()
	for i in H.interfete_web(sistem):
		if i.get("sufix") == nume or (pid is not None and not i.get("fel") and i.get("pid") == pid):
			return i
	if pid:
		try:
			return H.interfata_modul(sistem, [int(pid)])
		except (TypeError, ValueError):
			return None
	return None


def sursa_adaptor(i, nume, pid, H):
	"""Only the two log views support a source without an HTTP port."""
	if pid and re.fullmatch(r"oscam_[a-z0-9_.+-]+", nume or "", re.I):
		from Components import HdsAdaptorModule as A
		sistem = H.SistemAcces()
		try:
			cap = sistem.citeste("/etc/init.d/softcam." + nume, A.CAP_MAXIM).splitlines()
			if len(cap) > 1 and cap[1] == A.SEMN + A.DOSAR + "/" + nume + A.EXTENSIE:
				return dict(i or {}, adaptor=(sistem, int(pid)))
		except (OSError, ValueError):
			pass
	return i


def _jurnal_local(sistem, pid):
	"""Read a bounded tail only if this process still owns the open log after rotation."""
	from Components import HdsAsistentaControl
	cale = sistem.cale("/tmp/oscam.log")
	if os.path.islink(cale) or not os.path.isfile(cale):
		return []
	flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
	with os.fdopen(os.open(cale, flags), "rb") as f:
		st = os.fstat(f.fileno())
		if not stat.S_ISREG(st.st_mode):
			return []
		with os.scandir(sistem.cale("/proc/%d/fd" % pid)) as descriptori:
			for fd in descriptori:
				try:
					if os.path.samestat(st, fd.stat()):
						break
				except OSError:
					continue
			else:
				return []
		inceput = max(0, st.st_size - 16385)
		f.seek(inceput)
		date = f.read(16385)
	if inceput:
		date = date.partition(b"\n")[2]
	return _randuri_jurnal(HdsAsistentaControl.mascheazaSecrete(date.decode("utf-8", "replace")), RANDURI_JURNAL)


def citeste_adaptor(i, nume):
	"""Use the local file only when the module did not supply its own history."""
	rez = citeste(i["port"], i.get("protocol") or "http", nume) if i.get("port") else {}
	if rez.get("jurnal") or rez.get("eroare") == PAROLA:
		return rez
	try:
		randuri = _jurnal_local(*i["adaptor"])
	except (OSError, ValueError):
		return rez
	return dict(rez, jurnal=randuri) if randuri else rez


def _rezumat_retea(retea, evenimente):
	"""Count network readers only. A log message must identify one reader unambiguously."""
	from collections import Counter
	counts = Counter(key for row, key, free in retea)
	connected = errors = denied = late = 0
	for row, key, free in retea:
		status = row["stare"].upper()
		if status in _CONECTATE:
			connected += 1
			continue
		if status in ("", "UNKNOWN", "DISCONNECTED", "ERROR", "FAILURE", "OFF") and counts[key] == 1:
			event = evenimente.get(key)
			if event and event[1] in _ESUATE:
				status = event[1]
				row["diagnostic"] = status
		if status in _ESUATE:
			errors += 1
			denied += status in _AUTENTIFICARE
			late += status in _EXPIRATE
	summary = len(retea), connected, errors, all(free for row, key, free in retea)
	return summary, (denied, late)


def citeste(port, protocol="http", nume="", randuri=RANDURI_JURNAL, cere=None, intrare=None, termen=TERMEN):
	"""Module status on `port`: {ok, error, reason, api, version, readers, clients, log}. log is None when the module
	does not keep it in memory. `cere` = cere_http (probes return another); `intrare(port)` = (user, password) or
	None, called only after a 401. Called only on a separate thread."""
	cere = cere or cere_http
	intrare = _date_intrare if intrare is None else intrare
	rez = {"ok": False, "eroare": "", "motiv": "", "api": "", "versiune": "", "cititoare": [], "clienti": [],
		"jurnal": None}
	date_om = None
	for api in ordine_api(nume):
		r = cere(protocol, port, "/%s.json?part=status" % api, date_om, termen)
		if r.cod == 401 and date_om is None:
			date_om = intrare(port)
			if date_om:
				r = cere(protocol, port, "/%s.json?part=status" % api, date_om, termen)
		if r.cod == 401:
			rez.update(eroare=PAROLA, motiv="HTTP 401")
			return rez
		if r.cod == 0:
			rez.update(eroare=NU_RASPUNDE, motiv=r.motiv)
			return rez
		if r.cod == 404:
			continue
		if r.cod != 200:
			rez.update(eroare=NU_RASPUNDE, motiv="HTTP %d" % r.cod)
			return rez
		try:
			servere, retea, timpi_dvbapi = [], [], []
			versiune, cititoare, clienti = stare_din_json(r.date, servere, retea=retea, timpi_dvbapi=timpi_dvbapi)
		except ValueError:
			rez.update(eroare=NU_RASPUNDE, motiv="JSON")
			return rez
		rez.update(ok=True, api=api, versiune=versiune, cititoare=cititoare, clienti=clienti, servere=servere)
		j = cere(protocol, port, "/%s.html?part=status&appendlog=1" % api, date_om, termen)
		evenimente, timpi_ecm, refuzuri = {}, [], {} if retea else None
		if j.cod == 200:
			rez["jurnal"] = jurnal_din_xml(j.date, randuri, evenimente, timpi_ecm if retea else None, refuzuri)
		if retea:
			rez["retea"], rez["motive_retea"] = _rezumat_retea(retea, evenimente)
			# A shared label identifies a group, never the individual reader that failed.
			if refuzuri:
				groups = []
				for row, key, free in retea:
					count = refuzuri.pop(key, 0)
					if count > 1 and key[0]:
						groups.append((row["nume"], row["protocol"], count))
				if groups:
					rez["refuzuri"] = groups
			# A recent client time does not establish success. Keep the two sources separate.
			samples = timpi_ecm or timpi_dvbapi
			if samples:
				rez["ecm_ms"] = (min(samples), max(samples), bool(timpi_ecm))
		return rez
	rez.update(eroare=FARA_API)
	return rez


# ---------------------------------------------------------------- texts, same on TV and web

def _randuri_retea(rez, _):
	total, connected, errors, free = rez.get("retea", (0, 0, 0, False))
	if not total:
		return []
	lines = [_("Cititoare de rețea conectate: %d din %d") % (connected, total)]
	if errors == total:
		lines.append(_("Lista gratuită nu răspunde.") if free else _("Niciun cititor din listă nu s-a conectat."))
		denied, late = rez.get("motive_retea", (0, 0))
		if denied == total and total > 1:
			lines.append(_("Toate cititoarele de rețea refuză accesul la autentificare."))
		elif late == total:
			lines.append(_("Niciun cititor de rețea nu a răspuns la timp."))
		elif denied and late:
			lines.append(_("Autentificări refuzate: %d. Fără răspuns la timp: %d.") % (denied, late))
	elif errors:
		lines.append(_("Cititoare de rețea cu erori: %d") % errors)
	if rez.get("ecm_ms"):
		low, high, from_log = rez["ecm_ms"]
		value = str(low) if low == high else "%d-%d" % (low, high)
		label = _("Timp ECM în ultimele 30 s: %s ms") if from_log else _("Timp ECM recent (DVBAPI): %s ms")
		lines.append(label % value)
	if rez.get("refuzuri"):
		lines.append(_("Refuzuri repetate la autentificare în jurnal (ultimele 7 min)"))
		lines.extend("• %s (%s): %d" % group for group in rez["refuzuri"])
	return lines


def completeaza_401(rez, nume, pid):
	"""Only local aggregate counts may accompany an authentication error."""
	if not pid or not any(f in nume.lower() for f in ("ncam", "oscam")):
		return
	try:
		from Components import HdsDiagnosticAcces
		rez["cititoare_locale"] = HdsDiagnosticAcces.cititoare_locale(nume, pid)
	except Exception:
		# A disappearing process or unreadable log must not undo the HTTP cooldown.
		rez["cititoare_locale"] = None


def randuri_text(rez, _=None):
	"""Rows to show for the result of read (without module title): readers, clients and log, with their titles;
	[] when there is nothing to say (other type of module). `_` = translation function."""
	_ = _ or (lambda s: s)
	if not rez:
		return []
	if not rez.get("ok"):
		e = rez.get("eroare")
		if e == PAROLA:
			if "cititoare_locale" in rez:
				linii = [_("Interfața web a modulului cere utilizator și parolă.")]
				if not rez["cititoare_locale"]:
					return linii + [_("Jurnalul local nu indică starea cititoarelor.")]
				active, oprite, pornire = rez["cititoare_locale"]
				return linii + [_("Cititoare în jurnalul local din ultimele 30 de secunde"),
					_("Conectate: %d") % active, _("Deconectate: %d") % oprite,
					_("În curs de conectare: %d") % pornire]
			return [_("Interfața web a modulului cere utilizator și parolă, iar cele din setările modulului nu merg.")]
		linii = [_("Interfața web a modulului nu răspunde.")] if e == NU_RASPUNDE else []
	else:
		linii = _randuri_retea(rez, _) or [_("Cititoarele:")]
		linii += ["  " + rand_text(c, _) for c in rez.get("cititoare") or []] or ["  " + _("Niciunul")]
	if len(rez.get("servere") or []) > len(rez.get("cititoare") or []):
		linii.append(_("Lista completă este în fila Servere."))
	if rez.get("clienti"):
		linii.append(_("Clienții:"))
		linii += ["  " + rand_text(c, _, cititor=False) for c in rez["clienti"]]
	if rez.get("jurnal"):
		linii.append(_("Jurnalul modulului, ultimele rânduri:"))
		linii += ["  " + r for r in rez["jurnal"]]
	return linii


_ERORI = _ESUATE + ("CARD ERROR",)


def servere_direct():
	try:
		from Components.config import config
		return bool(config.misc.hds_servere_direct.value)
	except (ImportError, AttributeError):
		return False


def randuri_servere(rez, _=None):
	"""Render one stable, case-insensitive group per label without dropping duplicate readers."""
	_ = _ or (lambda s: s)
	if not rez or not rez.get("ok"):
		return randuri_text(rez, _) or [_("Starea serverelor este indisponibilă.")]
	rows = rez.get("servere", rez.get("cititoare")) or []
	connected = errors = 0
	lines = []
	for row in sorted(rows, key=lambda x: (x.get("nume") or "").casefold()):
		status = (row.get("diagnostic") or row.get("stare") or "").strip().upper()
		connected += status in _CONECTATE
		errors += status in _ERORI
		lines.append(rand_text(row, _))
	return [_("%d conectate / %d cu eroare") % (connected, errors)] + _randuri_retea(rez, _)[1:] + (lines or [_("Niciunul")])


def rand_text(c, _=None, cititor=True):
	"""Show the available name, connection state, protocol and last request."""
	_ = _ or (lambda s: s)
	brut = c.get("diagnostic") or c.get("stare") or ""
	stare = brut.upper().strip()
	if stare in _CONECTATE:
		brut = _("Conectat")
	elif stare in _REFUZATE:
		brut = _("Conexiune refuzată")
	elif stare in _AUTENTIFICARE:
		# Only explicit login failures establish an authentication error.
		brut = _("Autentificare eșuată")
	elif stare in _EXPIRATE:
		brut = _("Timp de răspuns depășit")
	elif stare in _ERORI:
		brut = _("Eroare de conexiune")
	elif cititor and stare == "UNKNOWN":
		brut = _("Neconectat")
	elif cititor and not stare:
		brut = _("Stare necunoscută")
	elif stare in ("OFF", "DISCONNECTED"):
		brut = _("Deconectat")
	elif stare == "NEEDINIT":
		brut = _("Conectare în curs")
	elif stare in ("NO CARD", "NOCARD", "NO CARDS", "NO CARDS!"):
		brut = _("Fără cartele")
	parti = [brut]
	if c.get("protocol"):
		parti[0] = (parti[0] + " (%s)" % c["protocol"]).strip()
	if c.get("raspuns_recent"):
		parti.insert(0, _("Răspuns ECM recent"))
	if c.get("canal"):
		parti.append(c["canal"])
	if c.get("ecm"):
		parti.append("%s ms" % c["ecm"])
	if stare in _CONECTATE:
		if c.get("caid_canal") and c.get("are_caid") is False:
			parti.append(_("Fără cartelă pentru CAID %s solicitat") % c["caid_canal"])
		elif c.get("carduri") == 0:
			parti.append(_("Fără cartele"))
	corp = ", ".join(p for p in parti if p)
	return "%s: %s" % (c.get("nume") or "-", corp) if corp else (c.get("nume") or "-")
