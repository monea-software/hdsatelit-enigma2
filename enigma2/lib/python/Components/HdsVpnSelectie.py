# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""VPN server measurements. Called only by the VPN worker; display reads cached data."""
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

ADRESA = "https://api.nordvpn.com/v1/servers?limit=2000&fields[servers.hostname]&fields[servers.load]"
MAX_CORP = 2 * 1024 * 1024
MAX_PING = 32
VALABIL_S = 300
_lacat = threading.Lock()
_date = {}
_cand = 0


def citeste():
	with _lacat:
		return {k: dict(v) for k, v in _date.items()}, _cand


def incarcari():
	req = Request(ADRESA, headers={"User-Agent": "HDSatelit-VPN", "Accept": "application/json"})
	with urlopen(req, timeout=8) as raspuns:
		corp = raspuns.read(MAX_CORP + 1)
	if len(corp) > MAX_CORP:
		raise ValueError("server list too large")
	lista = json.loads(corp)
	if not isinstance(lista, list):
		raise ValueError("invalid server list")
	rez = {}
	for x in lista[:2000]:
		if not isinstance(x, dict):
			continue
		gazda, load = x.get("hostname", ""), x.get("load")
		if isinstance(gazda, str) and re.fullmatch(r"[a-z]{2}\d{1,5}\.nordvpn\.com", gazda) and type(load) is int and 0 <= load <= 100:
			rez[gazda] = load
	return rez


def gazda(p):
	for g in p.get("gazde") or []:
		g = g[0] if isinstance(g, (list, tuple)) else g
		if isinstance(g, str) and g.count(":") == 1:
			g = g.rsplit(":", 1)[0]
		if isinstance(g, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.:-]{0,252}", g):
			return g
	return ""


def masoara(V, lista, tara=""):
	global _date, _cand
	loads = {}
	try:
		if any(gazda(p).endswith(".nordvpn.com") for p in lista):
			loads = incarcari()
	except Exception:
		pass
	rez = {p["id"]: {"load": loads.get(gazda(p)), "ms": None} for p in lista}
	alese = sorted(lista, key=lambda p: (bool(tara) and p.get("tara") != tara,
		rez[p["id"]]["load"] is None, rez[p["id"]]["load"] or 0, p["id"]))[:MAX_PING]

	def ping(p):
		g = gazda(p)
		if not g:
			return p["id"], None
		cod, text = V._ruleaza(["ping", "-n", "-c", "1", "-W", "1", g], timeout=3)
		m = re.search(r"time[=<]\s*([0-9]+(?:\.[0-9]+)?)\s*ms", text or "")
		return p["id"], float(m.group(1)) if cod == 0 and m else None

	with ThreadPoolExecutor(max_workers=4) as pool:
		for ident, ms in pool.map(ping, alese):
			rez[ident]["ms"] = ms
	with _lacat:
		_date, _cand = rez, int(time.time())
	return sum(x["ms"] is not None for x in rez.values())


def ordoneaza(lista, favorite, recomandate, date):
	"""Keep country groups intact; no network or filesystem access here."""
	if not recomandate:
		return lista
	return sorted(lista, key=lambda p: (p.get("tara") or "~", p["id"] not in favorite,
		date.get(p["id"], {}).get("ms") is None, date.get(p["id"], {}).get("ms") or 0,
		date.get(p["id"], {}).get("load") is None, date.get(p["id"], {}).get("load") or 0, p.get("titlu", "")))
