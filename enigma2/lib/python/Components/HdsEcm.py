# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEcm.py: what the CAM that is currently decrypting says, for the second bar (access page) and the box in the bottom bar.
#
# The CAM that decrypts writes to FILE what it last decrypted. The file is parsed generically, line by
# line ("key: value", plus the title line "===== <system> ECM on CaID 0x.., pid 0x.. ====="), without any CAM
# name in the code: CAID, ECM PID, provider, system, ECM time, protocol, hops, and whether the response came
# locally or via network. The general status excludes the reader, addresses, ports, and control words. The
# file is reread only when its date or size has changed, at most once per second.
#
# CAM name, in order: from the choice made in module management (link /etc/init.d/<type> to script <type>.<name>;
# types are found by shape, as in Components/HdsInterfeteCam.py, without names written in code), with the script
# description when available (LSB header or DESC=), otherwise <name>, as Components/HdsModuleAcces.py; otherwise the
# name of the process holding the CAM socket (/tmp/camd.socket: inode from /proc/net/unix, searched among links /proc/<pid>/fd,
# then /proc/<pid>/comm), searched on a separate thread and kept TINUT_PROCES_S; otherwise what the CAM writes
# about itself in its file (a "emu", "emulator" key or a word ending in "cam", TIPAR_CHEIE_NUME); otherwise empty.
#
# The module is image-only: the skin (converters in Components/Converter, which also work on other images) requests it via
# HdsCommon.ecm_info / access_module_name and, without it, shows nothing from the CAM. It imports nothing from enigma2.

import os
import re
import socket
import threading
import time

FISIER = "/tmp/ecm.info"
MAXIM = 4096
DOSAR_SCRIPTURI = "/etc/init.d"
SUFIX_GOL = "None"
# Module types (same rule as HdsInterfeteCam.feluri_din_nume, written here too so the module runs alone): a name
# N with empty location N.None or with link N to a script N.<x>; type ending in "cam" first.
TIPAR_FEL_PRINCIPAL = re.compile(r"cam$", re.I)
_NUME_FEL = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,31}$")
NUME_MAXIM = 40
# Protocols of readers connected directly to the receiver (local response, not via network).
PROTOCOALE_LOCALE = ("internal", "emu", "constcw", "mouse", "smargo", "smartreader", "sc8in1", "pcsc", "sci", "card",
	"local", "cache")

SOCKET = "/tmp/camd.socket"
NET_UNIX = "/proc/net/unix"
PROC = "/proc"
TINUT_PROCES_S = 60.0
MAX_PROCESE = 400
# Keys in the CAM file that state the CAM name (first word): "emu", "emulator", or a word ending in "cam"
# (and "cam" itself).
TIPAR_CHEIE_NUME = re.compile(r"^(?:[a-z]*cam|emu|emulator)$")

_TITLU = re.compile(r"^=+\s*(.*?)\s*ECM on CaID\s*0x([0-9A-Fa-f]+),\s*pid\s*0x([0-9A-Fa-f]+)", re.I)
_stare = {"t": -1000.0, "sig": None, "val": {}}
_nume = {"t": -1000.0, "val": ""}
_proces = {"t": -1000.0, "val": "", "merge": False}


def _curat(s, n=30):
	t = "".join(c if (c >= " " and c != "\x7f") else " " for c in str(s))
	return " ".join(t.split())[:n]


def _hex(v):
	try:
		return int(str(v).strip().split()[0].rstrip(",;"), 16)
	except Exception:
		return -1


def _cuvant(v, n=20):
	"""First word, only letters, numbers, and . _ + - (no addresses, no ports)."""
	p = str(v).strip().split()
	t = "".join(c for c in (p[0] if p else "") if c.isalnum() or c in "._+-")[:n]
	return "" if (not t or t.replace(".", "").isdigit()) else t


def _local(v):
	t = str(v).strip().lower()
	return t in ("local", "localhost", "127.0.0.1", "::1", "emu", "card") or t.startswith("/dev/")


def desface(text):
	"""File lines -> {caid, pid, prov, prov_name, system, ms, protocol, local, hops}; missing keys are not included.
	Lines with reader, address, port, or control words leave nothing in the result."""
	d = {}
	for rand in str(text or "").splitlines()[:48]:
		rand = rand.strip()
		if not rand:
			continue
		m = _TITLU.match(rand)
		if m:
			d["caid"] = int(m.group(2), 16) & 0xFFFF
			d["pid"] = int(m.group(3), 16)
			if m.group(1):
				d["system"] = _curat(m.group(1))
			continue
		if ":" not in rand:
			continue
		k, v = rand.split(":", 1)
		k = k.strip().lower()
		v = v.strip()
		if k == "caid":
			c = _hex(v)
			if c > 0:
				d["caid"] = c & 0xFFFF
		elif k in ("pid", "ecm pid"):
			p = _hex(v)
			if 0 < p < 0x1FFF:
				d["pid"] = p
		elif k in ("prov", "provid", "provider id"):
			p = _hex(v)
			if p >= 0:
				d["prov"] = p
		elif k == "provider":
			p = _hex(v) if v.lower().startswith("0x") else -1
			if p >= 0:
				d["prov"] = p
			elif v:
				d["prov_name"] = _curat(v)
		elif k == "system":
			if v:
				d["system"] = _curat(v)
		elif k in ("ecm time", "ecmtime"):
			try:
				x = float(v.split()[0].replace(",", "."))
				d["ms"] = int(round(x * 1000)) if (x < 20 and "ms" not in v.lower()) else int(round(x))
			except Exception:
				pass
		elif k == "msec":
			try:
				d["ms"] = int(v.split()[0])
			except Exception:
				pass
		elif k in ("protocol", "using"):
			t = _cuvant(v)
			if t:
				d["protocol"] = t
				if t.lower() in PROTOCOALE_LOCALE and "local" not in d:
					d["local"] = True
		elif k == "source":
			low = v.lower()
			primul = low.split()[0] if low.split() else ""
			d["local"] = primul not in ("net", "network", "remote")
			m2 = re.search(r"\(\s*([A-Za-z0-9._+-]+)", v)
			if m2 and m2.group(1).lower() != "at":
				d.setdefault("protocol", _cuvant(m2.group(1)) or primul)
			elif primul:
				d.setdefault("protocol", _cuvant(primul))
		elif k in ("from", "address"):
			d["local"] = _local(v)
		elif k == "hops":
			try:
				d["hops"] = int(v.split()[0])
			except Exception:
				pass
		elif TIPAR_CHEIE_NUME.match(k):
			t = _cuvant(v, NUME_MAXIM)
			if t:
				d["cam"] = t
	return d


def stare(cale=None, acum=None):
	"""Parsed file, plus `mtime`; {} when missing. Re-read only on change, at most once per second."""
	cale = cale or FISIER
	acum = time.time() if acum is None else acum
	if 0.0 <= acum - _stare["t"] < 1.0 and _stare.get("cale") == cale:
		return _stare["val"]
	_stare["t"] = acum
	_stare["cale"] = cale
	try:
		st = os.stat(cale)
	except Exception:
		_stare["sig"] = None
		_stare["val"] = {}
		return {}
	sig = (st.st_mtime, st.st_size)
	if sig != _stare["sig"]:
		try:
			with open(cale, "rb") as f:
				text = f.read(MAXIM).decode("utf-8", "replace")
		except Exception:
			text = ""
		val = desface(text)
		val["mtime"] = float(st.st_mtime)
		_stare["sig"] = sig
		_stare["val"] = val
	return _stare["val"]


_fundalLacat = threading.Lock()
_fundal = {"cale": None, "val": {}, "cand": -1000.0, "ocupat": False}


def stareFundal(cale=None):
	"""Last read for indicators; neither stat nor open on the interface."""
	cale = cale or FISIER
	acum = time.monotonic()
	with _fundalLacat:
		val = _fundal["val"] if _fundal["cale"] == cale else {}
		if _fundal["ocupat"] or (_fundal["cale"] == cale and 0 <= acum - _fundal["cand"] < 1.0):
			return val
		_fundal["ocupat"] = True
	def lucru():
		try:
			val = dict(stare(cale) or {})
		except Exception:
			val = {}
		with _fundalLacat:
			_fundal.update(cale=cale, val=val, cand=time.monotonic(), ocupat=False)
	try:
		import _thread
		_thread.start_new_thread(lucru, ())
	except Exception:
		with _fundalLacat:
			_fundal["ocupat"] = False
	return val


# ---------------------------------------------------------------- raw text, for foreign theme converters CAS2
# (28.11.2026): converters brought for other images' themes (Converter/ExtremeInfo, Converter/VtiInfo) opened the
# file at every indicator and every beat (ExtremeInfo at 500 ms, one opening for each system indicator, first /tmp/ecm<tuner>.info,
# which usually is missing). text() gives them the same text, from a common memory: a state at most once at TINUT_TEXT_S
# per file and a read only when date or size changed. What the theme shows remains the same.
TINUT_TEXT_S = 0.25
TEXT_MAXIM = 65536
_texte = {}


def text(cale=None, acum=None):
	"""Text of file `cale` (default FILE) or None when missing; from memory as long as it has not changed."""
	cale = cale or FISIER
	acum = time.time() if acum is None else acum
	m = _texte.get(cale)
	if m is not None and 0.0 <= acum - m[0] < TINUT_TEXT_S:
		return m[2]
	try:
		st = os.stat(cale)
		sig = (st.st_mtime, st.st_size)
	except Exception:
		sig = None
	if sig is None:
		val = None
	elif m is not None and m[1] == sig:
		val = m[2]
	else:
		try:
			with open(cale, "rb") as f:
				val = f.read(TEXT_MAXIM).decode("utf-8", "replace")
		except Exception:
			val, sig = None, None
	if cale not in _texte and len(_texte) >= 16:
		_texte.clear()
	_texte[cale] = (acum, sig, val)
	return val


def instantaneu():
	"""Copy of the last stare() result for the standard file, from memory only: no stat, open or read."""
	try:
		val = _stare.get("val")
		return dict(val) if _stare.get("cale") == FISIER and isinstance(val, dict) else {}
	except Exception:
		return {}


# ---------------------------------------------------------------- hops and reader label (on request) "Show
# hops and reader" choice (config.usage.hds_ecm_hopuri_cititor, off by default): number of hops and reader LABEL
# (name given by user in module, "reader:" row), only for receiver screen and local web page (HdsCommon.ecm_rows
# / ecm_line). Server has a separate option; port is not shown. status() remains without label (others
# read it: front display, decryption steps, foreign themes). Label is not given at all while what is seen on
# screen can leave the receiver: an assistance session started (team reads screen and takes captures)
# or a beta tester message with capture waiting or being taken (Screens/HdsBetaTester._waiting,
# Components/HdsBetaTester._capturesInProgress; capture comes at 15 s, screens redraw at 2 s).
_RAND_CITITOR = re.compile(r"^\s*reader\s*:\s*(.+?)\s*$", re.I | re.M)
# A label with address format (IP, host.with.dots:port, path, URL) is not shown.
_FORMA_ADRESA = re.compile(r"(\d{1,3}\.){3}\d{1,3}|:\d|/|@|\w\.[A-Za-z]{2,}")
_cititor = {"t": -1000.0, "sig": None, "val": ""}
_server = {"sig": None, "val": ""}
# Before a capture with key (Components/HdsCapturi.capture): the label is not given ASCUNS_CAPTURA_S, and screens showing it
# redraw on the spot (functions provided by laAscundere, HdsCommon._ecm_redraw), so it does not enter the picture.
ASCUNS_CAPTURA_S = 10.0
_ascuns = {"pana": 0.0}
_laAscundere = []


def laAscundere(functie):
	"""function() is called at ascundereCititorului (redrawing screens with label), on thread enigma2."""
	if functie not in _laAscundere:
		_laAscundere.append(functie)


def ascundeCititorul(secunde=ASCUNS_CAPTURA_S):
	"""Reader label is no longer given `secunde` (a capture follows), screens redraw now. -> True when label
	could be on screen (selection on and a label read): capture then waits for redraw. With 'Keep reader and
	server visible during assistance' on Yes, nothing is hidden (False: capture does not wait)."""
	if _optiuneAsistenta():
		return False
	era =(bool(_cititor["val"]) and _optiuneSursa()) or (bool(_server["val"]) and _optiuneServer())
	_ascuns["pana"] = time.time() + max(0.0, float(secunde))
	for f in list(_laAscundere):
		try:
			f()
		except Exception:
			pass
	return era


def _optiuneSursa():
	try:
		from Components.config import config
		el = getattr(config.usage, "hds_ecm_hopuri_cititor", None)
		return bool(el is not None and el.value)
	except Exception:
		return False


def _poatePleca():
	"""True as long as what is on screen might leave the receiver (assistance started, screenshot for a beta report)."""
	import sys
	if time.time() < _ascuns["pana"]:
		return True
	a = sys.modules.get("Components.HdsAsistenta")
	if a is not None and getattr(a, "_sesiune", None) is not None:
		return True
	s = sys.modules.get("Screens.HdsBetaTester")
	if s is not None and (getattr(s, "_asteptare", None) or {}).get("mesaj"):
		return True
	b = sys.modules.get("Components.HdsBetaTester")
	if b is not None and getattr(b, "_capturiInLucru", None):
		return True
	return False


def _optiuneServer():
	try:
		from Components.config import config
		el = getattr(config.usage, "hds_ecm_server", None)
		return bool(el is not None and el.value)
	except Exception:
		return False


def _optiuneAsistenta():
	"""'Keep reader and server visible during assistance' (TDN0112S, Rule 0): with Yes, _mightLeave no longer hides anything."""
	try:
		from Components.config import config
		el = getattr(config.usage, "hds_ecm_si_in_asistenta", None)
		return bool(el is not None and el.value is True)
	except Exception:
		return False


def nume_server(text):
	"""Only the host from ECM status, without port, URL or login details."""
	for rand in str(text or "").splitlines()[:48]:
		k, sep, v = rand.partition(":")
		if not sep or k.strip().lower() not in ("from", "address", "server"):
			continue
		v = v.strip()
		if not v or any(c in v for c in "/@\\"):
			continue
		if v.startswith("[") or v.count(":") > 1:
			m = re.fullmatch(r"\[([^\[\]]{2,285})\](?::[0-9]{1,5})?", v) if v.startswith("[") else None
			if v.startswith("[") and m is None:
				continue
			host = m.group(1) if m else v
			adresa, sep, zona = host.partition("%")
			if len(host) > 285 or (sep and re.fullmatch(r"[A-Za-z0-9_.-]{1,32}", zona) is None):
				continue
			try:
				socket.inet_pton(socket.AF_INET6, adresa)
			except (OSError, ValueError):
				continue
			if not _local(host):
				return host
			continue
		if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,252}(?::[0-9]{1,5})?", v):
			host = v.split(":", 1)[0]
			if not _local(host) and host.lower() not in ("none", "unknown", "net", "network"):
				return host
	return ""


def eticheta_cititor(text):
	"""Reader label from CAM file text ("reader:" line), cleaned, max 30 letters; "" when
	missing or has address format."""
	m = _RAND_CITITOR.search(str(text or ""))
	if not m:
		return ""
	t = _curat(m.group(1), 30)
	if not t or _FORMA_ADRESA.search(t):
		return ""
	return t


def sursa(cale=None, acum=None):
	"""Hops, reader, and host for screen/web, each according to its option and only while nothing
	leaves the receiver (_mightLeave); otherwise {}. Labels are re-read only on file change."""
	reader, server = _optiuneSursa(), _optiuneServer()
	if not (reader or server) or (_poatePleca() and not _optiuneAsistenta()):
		return {}
	cale = cale or FISIER
	d = stare(cale, acum)
	if not d:
		return {}
	sig = (d.get("mtime"), cale)
	if sig != _cititor["sig"] or (server and sig != _server["sig"]):
		try:
			with open(cale, "rb") as f:
				text = f.read(MAXIM).decode("utf-8", "replace")
		except Exception:
			text = ""
		_cititor["sig"] = sig
		_cititor["val"] = eticheta_cititor(text)
		_server["sig"] = sig if server else None
		_server["val"] = nume_server(text) if server else ""
	rez = {}
	if reader and d.get("hops", -1) >= 0:
		rez["hops"] = d["hops"]
	if reader and _cititor["val"]:
		rez["cititor"] = _cititor["val"]
	if server and _server["val"]:
		rez["server"] = _server["val"]
	return rez


def _descriere(cale):
	try:
		with open(cale, "rb") as f:
			text = f.read(8192).decode("utf-8", "replace")
	except Exception:
		return ""
	for cheie in ("Short-Description", "Description"):
		m = re.search(r"^#\s*" + cheie + r":\s*(.+)$", text, re.M)
		if m and m.group(1).strip():
			return m.group(1).strip()
	m = re.search(r"^\s*DESC=([\"']?)([^\"'\n]+)\1", text, re.M)
	return m.group(2).strip() if m else ""


def feluri(nume, legatura):
	"""Module types from names found in the scripts folder, in search order (rule from
	HdsInterfeteCam.feluri_din_nume). `legatura(n)`: link target n or None."""
	toate = set(nume)
	candidati = set()
	for n in toate:
		c = n.split(".", 1)[0]       # prefix of a script N.<x> or the link N itself
		if _NUME_FEL.match(c):
			candidati.add(c)
	rez = []
	for c in candidati:
		if c + "." + SUFIX_GOL in toate:
			rez.append(c)
			continue
		t = legatura(c)
		if t:
			b = os.path.basename(t)
			if b.startswith(c + ".") and len(b) > len(c) + 1:
				rez.append(c)
	rez.sort(key=lambda f: (not TIPAR_FEL_PRINCIPAL.search(f), f.lower(), f))
	return rez


def _feluri_din_dosar(dosar, legatura, listeaza):
	try:
		nume = listeaza(dosar)
	except Exception:
		return []

	def tinta(n):
		try:
			return legatura(os.path.join(dosar, n))
		except Exception:
			return None
	return feluri(nume, tinta)


def _din_alegere(dosar, legatura, listeaza=os.listdir):
	for fel in _feluri_din_dosar(dosar, legatura, listeaza):
		try:
			tinta = os.path.basename(legatura(os.path.join(dosar, fel)))
		except Exception:
			continue
		if not tinta.startswith(fel + "."):
			continue
		sufix = tinta[len(fel) + 1:]
		if not sufix or sufix == SUFIX_GOL:
			continue
		return _curat(_descriere(os.path.join(dosar, tinta)) or sufix, NUME_MAXIM)
	return ""


def nume_cam(dosar=None, legatura=None, acum=None, proces=None, fisier=None, listeaza=None):
	"""Cam name: selection from module management, otherwise cam socket process, otherwise what the cam writes in its
	file; empty when nothing is found. Kept 10 s. `proces`, `fisier` and `listeaza` (functions) are provided in tests."""
	acum = time.time() if acum is None else acum
	proba = dosar is not None or legatura is not None
	if not proba and 0.0 <= acum - _nume["t"] < 10.0:
		return _nume["val"]
	val = _din_alegere(dosar or DOSAR_SCRIPTURI, legatura or os.readlink, listeaza or os.listdir)
	asteapta = False
	if not val:
		if proces is not None:
			val = _curat(proces() or "", NUME_MAXIM)
		elif not proba:
			val = _nume_din_proces(acum)
			asteapta = _proces["merge"]
	if not val:
		try:
			d = fisier() if fisier is not None else ({} if proba else stare())
			val = _curat(d.get("cam") or "", NUME_MAXIM)
		except Exception:
			val = ""
	if not proba and not asteapta:
		# While the thread searches, empty response is not remembered: next call takes the found name.
		_nume["t"] = acum
		_nume["val"] = val
	return val


# ---------------------------------------------------------------- process holding the cam socket


def inoduri_socket(text, cale=SOCKET):
	"""Unix socket inodes linked to `cale`, from text /proc/net/unix (column 7 = inode, 8 = path)."""
	rez = set()
	for rand in str(text or "").splitlines()[1:]:
		p = rand.split()
		if len(p) >= 8 and p[7] == cale:
			try:
				rez.add(int(p[6]))
			except ValueError:
				pass
	return rez


def proces_socket(cale=SOCKET, proc=PROC, citeste=None, listeaza=None, legatura=None):
	"""Name (comm) of the process keeping unix socket `cale` open, or "". Only reads from /proc; a search goes
	through the fd links of each process, so it is done on a thread, not on thread enigma2."""
	citeste = citeste or _citeste_mic
	listeaza = listeaza or os.listdir
	legatura = legatura or os.readlink
	inoduri = inoduri_socket(citeste(os.path.join(proc, "net", "unix")), cale)
	if not inoduri:
		return ""
	cautate = set("socket:[%d]" % i for i in inoduri)
	try:
		pids = [x for x in listeaza(proc) if x.isdigit()][:MAX_PROCESE]
	except Exception:
		return ""
	for pid in pids:
		dfd = os.path.join(proc, pid, "fd")
		try:
			fds = listeaza(dfd)
		except Exception:
			continue
		for fd in fds:
			try:
				if legatura(os.path.join(dfd, fd)) in cautate:
					return _cuvant(citeste(os.path.join(proc, pid, "comm")), NUME_MAXIM)
			except Exception:
				continue
	return ""


def _citeste_mic(cale):
	try:
		with open(cale, "rb") as f:
			return f.read(65536).decode("utf-8", "replace")
	except Exception:
		return ""


def _nume_din_proces(acum):
	"""Cam socket process name, from TINUT_PROCES_S memory; when memory is old, search starts on a thread and
	the name comes at a subsequent call. Without socket: empty, no search."""
	if _proces["merge"] or 0.0 <= acum - _proces["t"] < TINUT_PROCES_S:
		return _proces["val"]
	if not os.path.exists(SOCKET):
		_proces["t"] = acum
		_proces["val"] = ""
		return ""
	_proces["merge"] = True

	def lucru():
		try:
			val = _curat(proces_socket() or "", NUME_MAXIM)
		except Exception:
			val = ""
		_proces["val"] = val
		_proces["t"] = time.time()
		_proces["merge"] = False
	try:
		fir = threading.Thread(target=lucru, name="HdsEcmProces")
		fir.daemon = True
		fir.start()
	except Exception:
		_proces["merge"] = False
	return _proces["val"]
