# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Public NordVPN recommendations, independent of the connection worker."""
import builtins
import base64
import json
import re
import threading
import time


def _(text):
	"""The language of the interface, put in builtins by Components/Language.py. gettext.gettext asks a catalogue that does not exist: nothing was translated."""
	return getattr(builtins, "_", str)(text)


API = "https://api.nordvpn.com/v1/servers"
HOST = re.compile(r"^[a-z]{2}(?:-[a-z]{2})?[0-9]{1,5}\.nordvpn\.com$")
_lock = threading.Lock()
_state = dict(countries=[], servers={}, busy=False, error="", stamp=0, requested=None, nearest=[])


def _modules():
	from Components import HdsVpn as V, HdsVpnFurnizori as F
	return V, F


def settings():
	V, F = _modules()
	d = F._citesteJson(F.CALE_FURNIZORI) or {}
	n = d.get("nord_recommendations") or {}
	if not isinstance(n, dict):
		n = {}
	return dict(automatic=n.get("automatic") is True, load=n.get("load") is True)


def save(automatic, load):
	V, F = _modules()
	d = F._citesteJson(F.CALE_FURNIZORI) or {}
	d["nord_recommendations"] = dict(automatic=bool(automatic), load=bool(load))
	F._scrieJson(F.CALE_FURNIZORI, d)


def _json(url):
	V, F = _modules()
	return json.loads(F._cere(url, "NordVPN", maxim=F.MAX_JSON).decode("utf-8"))


def _servers(data):
	result, seen = [], set()
	for item in data[:100] if isinstance(data, list) else []:
		if not isinstance(item, dict):
			continue
		host = item.get("hostname", "")
		if not isinstance(host, str) or not HOST.fullmatch(host) or host in seen or item.get("status", "online") != "online":
			continue
		load = item.get("load")
		if type(load) not in (int, float) or not 0 <= load <= 100:
			continue
		locations = item.get("locations") or []
		country = (locations[0].get("country") or {}) if locations and isinstance(locations[0], dict) else {}
		code = country.get("code", "").upper()
		if not re.fullmatch("[A-Z]{2}", code):
			continue
		key = ""
		for technology in item.get("technologies") or []:
			if technology.get("identifier") == "wireguard_udp":
				for meta in technology.get("metadata") or []:
					if meta.get("name") == "public_key":
						candidate = meta.get("value", "")
						try:
							if len(base64.b64decode(candidate, validate=True)) == 32:
								key = candidate
						except (ValueError, TypeError):
							pass
		seen.add(host)
		result.append(dict(host=host, load=load, country=code, key=key))
	return result


def refresh(country=""):
	# One bounded request worker. It never owns the VPN connection queue.
	if country and not re.fullmatch("[A-Z]{2}", country):
		return False
	with _lock:
		if _state["busy"]:
			return False
		_state["busy"] = True
		_state["requested"] = time.monotonic()
	def work():
		try:
			countries = _state["countries"]
			if not countries:
				data = _json(API + "/countries")
				countries = [dict(id=c["id"], code=c["code"].upper(), name=c["name"])
					for c in data if isinstance(c, dict) and type(c.get("id")) is int and
					isinstance(c.get("code"), str) and re.fullmatch("[A-Za-z]{2}", c["code"]) and isinstance(c.get("name"), str)]
			url = API + "/recommendations?limit=100&filters[servers_technologies][identifier]=wireguard_udp"
			if country:
				id_ = next((c["id"] for c in countries if c["code"] == country), None)
				if id_ is None:
					raise ValueError("country")
				url += "&filters[country_id]=%d" % id_
			servers = _servers(_json(url))
			if country:
				servers = [s for s in servers if s["country"] == country]
			if not servers:
				raise ValueError("empty")
			with _lock:
				_state["countries"] = countries
				_state["servers"][country] = servers
				if not country:
					_state["nearest"] = list(dict.fromkeys(s["country"] for s in servers))
				_state.update(error="", stamp=time.monotonic())
		except Exception:
			with _lock:
				_state["error"] = _("The recommendation list could not be refreshed. Existing VPN profiles remain available.")
		finally:
			with _lock:
				_state["busy"] = False
	threading.Thread(target=work, name="HdsNordRecommendations", daemon=True).start()
	return True


def opened():
	last = _state["requested"]
	if settings()["automatic"] and (last is None or time.monotonic() - last > 300):
		refresh()


def state(country=""):
	options = settings()
	with _lock:
		servers = [dict(s) for s in _state["servers"].get(country, [])]
		nearest = list(_state["nearest"])
		countries = [dict(c) for c in _state["countries"]]
		busy, error = _state["busy"], _state["error"]
	if options["load"]:
		servers.sort(key=lambda s: (s["load"], s["host"]))
	countries.sort(key=lambda c: (nearest.index(c["code"]) if c["code"] in nearest else len(nearest), c["name"]))
	V, F = _modules()
	job = V.LUCRARI.stare()
	latest = job.get("ultima") or {}
	return dict(result=True, countries=countries, servers=[{k: v for k, v in s.items() if k != "key"} for s in servers],
		busy=busy, error=error, message=latest.get("mesaj", "") if latest.get("nume") == "nord-server" else "", **options)


def _wireguard(template, server):
	# Preserve the user's interface key and addresses, replacing only the unique peer.
	if not server["key"] or len(re.findall(r"(?im)^\s*\[peer\]\s*$", template)) != 1:
		raise ValueError("peer")
	parts = re.split(r"(?im)^\s*\[peer\]\s*$", template)
	if re.search(r"(?im)^\s*PresharedKey\s*=", parts[1]):
		raise ValueError("psk")
	peer, n = re.subn(r"(?im)^\s*PublicKey\s*=.*$", "PublicKey = " + server["key"], parts[1])
	peer, m = re.subn(r"(?im)^\s*Endpoint\s*=.*$", "Endpoint = " + server["host"] + ":51820", peer)
	if (n, m) != (1, 1):
		raise ValueError("endpoint")
	return parts[0] + "[Peer]\n" + peer.lstrip("\r\n")


def choose(country, host):
	V, F = _modules()
	with _lock:
		server = next((dict(s) for s in _state["servers"].get(country, []) if s["host"] == host), None)
	if server is None:
		return None
	def work():
		current = V.setari()
		if current["pornit"] and current["furnizor"] not in ("wireguard", "nordvpn"):
			return False, _("Stop the current VPN before switching provider.")
		# The existing provider setup obtains service credentials without manual files.
		# Download the complete official configuration, preserving its TLS checks.
		if current["furnizor"] == "nordvpn" and F.contSalvat("nordvpn") and V.areCont():
			try:
				data = F._cere(F.ADRESA_NORD_SERVER % host[:-len(".nordvpn.com")], "NordVPN", maxim=F.MAX_FISIER)
			except Exception:
				return False, _("The selected NordVPN configuration could not be downloaded. The current profile is unchanged.")
			ok, message, detail = V.importa([(host + ".ovpn", data)], "nordvpn")
			if ok and detail.get("ids"):
				V.salveazaSetari(furnizor="nordvpn", profil=detail["ids"][0])
				if current["pornit"] and current["profil"] != detail["ids"][0]:
					return V._jobReporneste()
			return ok, message
		if current["pornit"] and current["furnizor"] == "nordvpn":
			return False, _("Set up your NordVPN service credentials before selecting a recommended server.")
		profiles = sorted(V.profiluri(), key=lambda p: p["id"] != current["profil"])
		for profile in profiles:
			if profile.get("fel") == "wireguard" and re.search(r"(?i)nordvpn", profile.get("nume_fisier", "")):
				try:
					text = _wireguard(V.textProfil(profile), server)
				except ValueError:
					continue
				ok, message, detail = V.importa([(host + ".conf", text.encode("utf-8"))], "wireguard")
				if ok and detail.get("ids"):
					V.salveazaSetari(furnizor="wireguard", profil=detail["ids"][0])
					if current["pornit"] and current["profil"] != detail["ids"][0]:
						return V._jobReporneste()
				return ok, message
		return False, _("Set up your NordVPN service credentials first, or import one NordVPN WireGuard configuration. Your saved credentials and private key stay on the receiver.")
	return V.LUCRARI.porneste("nord-server", work)
