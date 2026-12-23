# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# intrare_cam.py: entry into the conditional access module web interface, on TV, without typing a password
# (from 0.2.8): just as the interface port is on the receiver, the user and password
# are also on the receiver.
#
# When the module page requests a username and password (browser authentication request, from the interface host, the
# first time), the browser screen (ecrane.py) takes the web interface username and password from here, read directly on
# the receiver, and provides them to the browser on its standard input (launcher.Navigator.authentication: base64, via
# pipe, not command line). If they are not found or do not work (second page request), the user types them in, as before.
#
# Source: the process listening on the interface port (Components/HdsInterfeteCam: /proc/net/tcp and tcp6,
# linked to the process via inodes), its configuration folder from its command line (/proc/<pid>/cmdline,
# options from OPTIUNI_DOSAR), the file named after the process (NUME_FISIER) and, within it, only the web
# interface section and the two keys from FORMATS. Known formats are data, not module names: no module name, port,
# or path is written in this file.
#
# What it does NOT do: it does not read anything else from the configuration (other sections, readers, lines, servers), does not write
# anything, does not store data (they are read at each request and passed on immediately), does not write them to any log, does not
# put them on any process command line, and does not send them to the web interface. The browser sends them only to the interface
# host (the launcher starts in cam mode with --host-only), which is the module that holds them.
#
# The module does not import enigma2: PC tests provide a fake system (like Components/HdsInterfeteCam.Sistem).

import os
import posixpath
import re

# options with which a module receives the configuration folder on the command line ("-c FOLDER", "--config-dir FOLDER",
# "--config-dir=FOLDER")
OPTIUNI_DOSAR = ("-c", "--config-dir")
# main configuration file: process name (or executable, or its part before - _ .) followed
# by this suffix
SUFIX_FISIER = ".conf"
# known formats of the web interface section: [<name>] section with "key = value" rows
FORMATE = (
	{"sectiune": "webif", "utilizator": "httpuser", "parola": "httppwd"},
)

FISIER_MAXIM = 256 * 1024   # bytes read at most from the configuration file
CMDLINE_MAXIM = 8192
VALOARE_MAXIMA = 128        # signs; a longer value is not a web interface password
_NUME_BUN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")


def _jurnal(text):
	# NEVER the username, password, path, or file content: only what happened
	print("[HdsNavigator] intrarea in interfata camului: %s" % text)


def _sistem(sistem):
	if sistem is not None:
		return sistem
	try:
		from Components import HdsInterfeteCam as C
	except ImportError:  # PC tests: module loaded alone
		import HdsInterfeteCam as C
	return C.Sistem()


def _descoperire():
	try:
		from Components import HdsInterfeteCam as C
	except ImportError:
		import HdsInterfeteCam as C
	return C


def procese_pe_port(port, sistem=None):
	"""Processes (HdsInterfeteCam.Proces) listening on `port` (TCP, any address), without the process we are running
	in (enigma2) and without pid 1; in pid order."""
	C = _descoperire()
	sistem = _sistem(sistem)
	inode = set(i for i, (_adresa, p) in C.porturi_in_ascultare(sistem).items() if p == port)
	if not inode:
		return []
	rez = []
	for pid, p in sorted(C.citeste_procese(sistem).items()):
		if pid == getattr(sistem, "pid_propriu", None):
			continue
		if p.socketuri & inode:
			rez.append(p)
	return rez


def dosar_configurare(argumente):
	"""Configuration folder from a process's arguments (without argv[0]), or None. Only an absolute path, without
	control signs."""
	dosar = None
	for i, a in enumerate(argumente):
		for o in OPTIUNI_DOSAR:
			if a == o and i + 1 < len(argumente):
				dosar = argumente[i + 1]
			elif o.startswith("--") and a.startswith(o + "="):
				dosar = a[len(o) + 1:]
	if not dosar or not dosar.startswith("/") or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in dosar):
		return None
	return posixpath.normpath(dosar)


def argumente_proces(pid, sistem=None):
	"""process argv, without argv[0] ([] when unreadable)."""
	sistem = _sistem(sistem)
	try:
		text = sistem.citeste("/proc/%d/cmdline" % pid, CMDLINE_MAXIM)
	except (OSError, IOError):
		return []
	parti = text.split("\0")
	return [x for x in parti[1:] if x]


def nume_fisiere(proces):
	"""Possible configuration file names, after process and executable name (in this order, no
	duplicates)."""
	nume = []
	for n in (proces.comm, posixpath.basename(proces.exe or "")):
		for x in (n, re.split(r"[-_.]", n or "")[0]):
			if x and _NUME_BUN.match(x) and x not in nume:
				nume.append(x)
	return [x + SUFIX_FISIER for x in nume]


def _valoare_buna(v):
	return v is not None and len(v) <= VALOARE_MAXIMA and not any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in v)


def din_text(text, formate=FORMATE):
	"""(username, password) from a configuration file text, only from the web interface section of a known
	format; None when none or both are empty (interface without password). The rest of the file is not
	kept anywhere."""
	for f in formate:
		sectiune = None
		gasit = {}
		for rand in text.splitlines():
			r = rand.strip()
			if not r or r[0] in "#;":
				continue
			if r.startswith("[") and r.endswith("]"):
				sectiune = r[1:-1].strip().lower()
				continue
			if sectiune != f["sectiune"] or "=" not in r:
				continue
			cheie, valoare = r.split("=", 1)
			cheie = cheie.strip().lower()
			if cheie in (f["utilizator"], f["parola"]) and cheie not in gasit:
				gasit[cheie] = valoare.strip()
		if not gasit:
			continue
		u, p = gasit.get(f["utilizator"], ""), gasit.get(f["parola"], "")
		if not (_valoare_buna(u) and _valoare_buna(p)):
			return None
		if not u and not p:
			return None
		return u, p
	return None


def date_intrare(port, sistem=None):
	"""(username, password) for the web interface on `port`, read from the configuration of the module listening there;
	None when not found (no process, no folder on command line, no file, no web interface section, interface
	without password). Does not throw exceptions."""
	try:
		port = int(port)
	except (TypeError, ValueError):
		return None
	if not 0 < port < 65536:
		return None
	try:
		sistem = _sistem(sistem)
		procese = procese_pe_port(port, sistem)
	except Exception as e:
		_jurnal("procesul de pe port nu s-a putut afla (%s)" % e.__class__.__name__)
		return None
	if not procese:
		_jurnal("niciun proces nu asculta pe portul interfetei")
		return None
	try:
		return _din_procese(procese, sistem)
	except Exception as e:
		# anything unforeseen: keyboard, as before (page request does not remain unanswered)
		_jurnal("datele nu s-au putut citi (%s); se cer in tastatura" % e.__class__.__name__)
		return None


def _din_procese(procese, sistem):
	for p in procese:
		dosar = dosar_configurare(argumente_proces(p.pid, sistem))
		if dosar is None:
			continue
		for nume in nume_fisiere(p):
			cale = posixpath.join(dosar, nume)
			try:
				if not os.path.isfile(sistem.cale(cale)):
					continue
				text = sistem.citeste(cale, FISIER_MAXIM)
			except (OSError, IOError, ValueError):
				continue
			try:
				rez = din_text(text)
			finally:
				text = None
			if rez is not None:
				_jurnal("date gasite pe receptor")
				return rez
	_jurnal("datele nu s-au gasit; se cer in tastatura")
	return None
