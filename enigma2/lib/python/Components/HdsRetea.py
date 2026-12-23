# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRetea.py: network screen logic (Screens/NetworkSetup.py), same on TV and in the web interface
# (Plugins/Extensions/HdsWebControl/retea_web.py, /network and /dns pages):
# - adapters(): cards in "Network Connection Setup" list (those read by iNetwork, otherwise those configured, otherwise
#   those from /sys/class/net);
# - placaImplicita() / alegePlacaImplicita(): default adapter from /etc/default_gw (yellow key of the list, only with
#   two adapters configured), after which the network restarts;
# - aplicaPlaca(): what OK does in "Adapter settings" (attributes of iNetwork, ifdown / ifup, /etc/network/interfaces);
# - trebuieOpritaAlta() / opresteCelelalte(): the prompt about the second configured adapter and the Yes response;
# - scrieDns(): OK in "Nameserver settings" (/etc/resolv.conf);
# - restart(): "Restart network" (iNetwork.restartNetwork, then cards read again);
# - legaturaEthtool(), confirmed(): reading the link from ethtool and the network test threshold (at most 2 unresponsive
#   addresses from 3);
# - stareAdaptor() / textStare() / pictogramaStare(): what the interface list shows for each interface: up, cable plugged in
#   or Wi-Fi connected (and signal), IPv4 address, if internet traffic is routed through it (winning default route).
# The commands are issued by iNetwork functions (Components/Network.py: argument lists, no shell, on enigma2 console);
# termination comes via the `gata` function, on the enigma2 thread, once.
#
# The module imports nothing from enigma2 on load: PC tests provide a fake network (R parameter).

import os

CALE_PLACA_IMPLICITA = "/etc/default_gw"
SYS_NET = "/sys/class/net/"
CALE_RUTE = "/proc/net/route"
CALE_WIRELESS = "/proc/net/wireless"


def retea(R=None):
	"""iNetwork (Components/Network.py), or the fake network of tests."""
	if R is not None:
		return R
	from Components.Network import iNetwork
	return iNetwork


def adaptoare(R=None):
	"""Card names, in the order of the list on the TV."""
	R = retea(R)
	placi = list(R.getAdapterList())
	if not placi:
		placi = list(R.getConfiguredAdapters())
	if not placi:
		placi = list(R.getInstalledAdapters())
	return placi


def _citeste(cale):
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			return f.read()
	except (IOError, OSError):
		return None


def _sterge(cale):
	try:
		os.unlink(cale)
	except OSError:
		pass


def placaImplicita(R=None, cale=CALE_PLACA_IMPLICITA):
	"""Default card name, or None. With less than two configured cards the file is useless and is deleted,
	as with every list read on the TV."""
	R = retea(R)
	if len(R.getConfiguredAdapters()) < 2 and os.path.exists(cale):
		_sterge(cale)
	if os.path.exists(cale):
		return _citeste(cale)
	return None


def alegePlacaImplicita(placa, R=None, cale=CALE_PLACA_IMPLICITA):
	"""Yellow button in card list: True when something changed and network needs restart."""
	R = retea(R)
	configurate = len(R.getConfiguredAdapters())
	veche = _citeste(cale) if os.path.exists(cale) else None
	if configurate > 1 and (not veche or veche != placa):
		with open(cale, "w", encoding="utf-8") as f:
			f.write(placa)
		return True
	if veche and configurate < 2:
		_sterge(cale)
		return True
	return False


def _oData(gata):
	"""ready(True) called once (getInterfaces calls for every card read)."""
	stare = [False]

	def f(data=True):
		if data is True and not stare[0]:
			stare[0] = True
			if gata is not None:
				gata(True)
	return f


def reporneste(gata=None, R=None):
	"""Restart network: restartNetwork, then cards read again; ready(True) at the end."""
	R = retea(R)
	citite = _oData(gata)

	def repornita(data):
		if data is True:
			R.getInterfaces(citite)
	R.restartNetwork(repornita)


def _comutarePornita():
	"""Setting for automatic switching (config.usage.hds_retea_comutare); without enigma2 settings loaded (tests on PC):
	False."""
	import sys
	if sys.modules.get("Components.config") is None:
		return False
	try:
		from Components import HdsComutareRetea
		return HdsComutareRetea.pornita()
	except Exception:
		return False


def trebuieOpritaAlta(placa, R=None, comutare=None):
	"""True when another card is configured, and this one is not: TV asks if it stops the other. With automatic
	switching to another network on (Components/HdsComutareRetea.py) it does not ask: switching needs both
	cards started (cable and Wi-Fi), and it keeps the routes in order."""
	R = retea(R)
	if (_comutarePornita() if comutare is None else comutare):
		return False
	configurate = R.getConfiguredAdapters()
	return len(configurate) >= 1 and placa not in configurate


def opresteCelelalte(placa, gata, R=None):
	"""Yes to the question about the second card: other configured cards stop, then ready(True)."""
	R = retea(R)
	configurate = R.getConfiguredAdapters()
	for x in configurate:
		if x != placa:
			R.setAdapterAttribute(x, "up", False)

	def oprite(data):
		if data is True and gata is not None:
			gata(True)
	R.deactivateInterface(configurate, oprite)


def aplicaPlaca(placa, sus, dhcp, ip, masca, poarta, stare_veche, gata, R=None, extra=None):
	"""OK in "Adapter settings": adapter attributes, ifdown / ifup and /etc/network/interfaces, then adapters read again
	and done(True). `ip`, `masca`, `poarta` are lists of 4 numbers; gateway None = no gateway. `stare_veche` is the
	"up" attribute from before the change (False: adapter just starts; otherwise it stops and starts again). `extra()`
	writes the Wi-Fi rows of the WirelessLan extension, when the screen has them."""
	R = retea(R)
	R.setAdapterAttribute(placa, "up", sus)
	R.setAdapterAttribute(placa, "dhcp", dhcp)
	R.setAdapterAttribute(placa, "ip", ip)
	R.setAdapterAttribute(placa, "netmask", masca)
	if poarta is not None:
		R.setAdapterAttribute(placa, "gateway", poarta)
	else:
		R.removeAdapterAttribute(placa, "gateway")
	if extra is not None:
		extra()
	citite = _oData(gata)

	def aplicata(data):
		if data is True:
			R.getInterfaces(citite)

	def oprita(data):
		if data is True:
			R.activateInterface(placa, aplicata)
	if sus is False:
		R.deactivateInterface(placa, aplicata)
	elif stare_veche is False:
		R.activateInterface(placa, aplicata)
	else:
		R.deactivateInterface(placa, oprita)
	R.writeNetworkConfig()


def scrieDns(servere, R=None, pastreaza=False, cale_salvat=None):
	"""OK in "Nameserver settings": new list (no duplicates, like addNameserver) written to /etc/resolv.conf.
	keep=True (only TV screen and web page /dns, i.e., human choice): list is also kept in /etc/enigma2/nameserversdns.conf
	(PRM1, 26.11.2026: otherwise, with DHCP, udhcpc rewrote resolv.conf at boot and renewal with router
	servers and manually added ones were lost; filename is the one from OE-Alliance). Settings import does not
	keep (its list comes from another image's resolv.conf, i.e., usually old router servers). OK without any
	change, when a kept list does not exist yet, keeps nothing (otherwise DHCP servers would be fixed)."""
	R = retea(R)
	inainte = [list(x) for x in (getattr(R, "nameservers", None) or [])]
	R.clearNameservers()
	for server in servere:
		R.addNameserver(server)
	R.writeNameserverConfig()
	if not pastreaza:
		return
	cale = cale_salvat or CALE_DNS_SALVAT
	dupa = [list(x) for x in (getattr(R, "nameservers", None) or servere)]
	if dupa == inainte and not os.path.exists(cale):
		return
	try:
		salveazaDns(dupa, cale)
	except (IOError, OSError) as e:
		print("[HdsRetea] serverele de nume nu s-au putut pastra: %s" % e)


# PRM1 (26.11.2026, Babadem, SF8008 and SF8008 Supreme on DHCP): name servers set by human remain after
# reboot. File is written only by OK in "Nameserver settings" (screen, web, settings import); network writing from
# other screens does not touch it, so router servers never fix themselves. Empty list = file deleted = DHCP
# servers. Read by udhcpc (/etc/udhcpc.d/50default, at boot and every renewal) and iNetwork at interface boot.
CALE_DNS_SALVAT = "/etc/enigma2/nameserversdns.conf"


def _ip_dns(server):
	"""[a, b, c, d] (iNetwork form) or "a.b.c.d" -> "a.b.c.d"; None if not an IPv4 address."""
	try:
		parti = [int(x) for x in (server.split(".") if isinstance(server, str) else server)]
	except (TypeError, ValueError):
		return None
	if len(parti) != 4 or not all(0 <= x <= 255 for x in parti) or parti == [0, 0, 0, 0]:
		return None
	return "%d.%d.%d.%d" % tuple(parti)


def salveazaDns(servere, cale=None):
	"""Keep human list (no duplicates, in order); empty list deletes file."""
	cale = cale or CALE_DNS_SALVAT
	ip = []
	for server in servere or []:
		a = _ip_dns(server)
		if a and a not in ip:
			ip.append(a)
	if not ip:
		try:
			os.remove(cale)
		except OSError:
			pass
		return []
	tmp = cale + ".nou"
	with open(tmp, "w") as f:
		f.write("".join("nameserver %s\n" % a for a in ip))
	os.rename(tmp, cale)
	return ip


def citesteDnsSalvat(cale=None):
	"""Kept servers ("a.b.c.d"), [] if file missing or has no good server."""
	ip = []
	for rand in (_citeste(cale or CALE_DNS_SALVAT) or "").splitlines():
		bucati = rand.split()
		if len(bucati) >= 2 and bucati[0] == "nameserver":
			a = _ip_dns(bucati[1])
			if a and a not in ip:
				ip.append(a)
	return ip


def aplicaDnsSalvat(cale=None, cale_resolv="/etc/resolv.conf"):
	"""At interface boot: if human set servers and resolv.conf has others (old udhcpc rewrote them), resolv.conf
	receives his list. Returns set list or [] if nothing to do."""
	ip = citesteDnsSalvat(cale)
	if not ip:
		return []
	acum = []
	randuri = (_citeste(cale_resolv) or "").splitlines()
	for rand in randuri:
		bucati = rand.split()
		if len(bucati) >= 2 and bucati[0] == "nameserver":
			acum.append(bucati[1])
	if acum == ip and randuri[:1] == ["# Generated by resolvconf"]:
		return []
	scrieResolv(ip, cale_resolv)
	return ip


def scrieResolv(servere, cale="/etc/resolv.conf"):
	"""Keep usable DNS and resolver signature, including on an old system without
	header. In-place writing keeps the symbolic link used by some systems. Own registration
	lets resolver combine network DNS with VPN DNS at next update."""
	vechi = (_citeste(cale) or "").splitlines()
	ip = []
	for s in servere or []:
		a = _ip_dns(s)
		if a and a not in ip:
			ip.append(a)
	explicite = bool(ip)
	if not ip:
		for r in vechi:
			p = r.split()
			if len(p) > 1 and p[0] == "nameserver":
				a = _ip_dns(p[1])
				if a and a not in ip:
					ip.append(a)
	if not ip:
		# A fixed address without DNS can use the default gateway resolver.
		for r in (_citeste(CALE_RUTE) or "").splitlines()[1:]:
			p = r.split()
			try:
				if len(p) >= 8 and p[1] == "00000000" and int(p[3], 16) & 3 == 3:
					v = int(p[2], 16)
					a = _ip_dns([(v >> n) & 255 for n in (0, 8, 16, 24)])
					if a:
						ip.append(a)
						break
			except ValueError:
				pass
	if not ip:
		ip = ["1.1.1.1"]
	alte = [r for r in vechi if r.split()[:1] and r.split()[0] in ("search", "domain", "options", "sortlist")]
	continut = "".join(r + "\n" for r in alte) + "".join("nameserver %s\n" % a for a in ip)
	with open(cale, "w") as f:
		f.write("# Generated by resolvconf\n" + continut)
	if cale == "/etc/resolv.conf":
		import shutil
		import subprocess
		rezolver = shutil.which("resolvconf")
		if rezolver:
			try:
				operatii = ((["-a", "lo.enigma2"], continut), (["-u"], None)) if explicite else \
					((["-d", "lo.enigma2", "-f"], None), (["-u"], None))
				for argumente, date in operatii:
					r = subprocess.run([rezolver] + argumente, input=date, text=True, stdout=subprocess.PIPE,
						stderr=subprocess.PIPE, timeout=3)
					if r.returncode:
						raise OSError("resolvconf %s: cod %s" % (argumente[0], r.returncode))
				# Without DHCP provider yet, -u can leave only the header. Keep placeholder until DHCP comes.
				if not any(r.split()[:1] == ["nameserver"] for r in (_citeste(cale) or "").splitlines()):
					with open(cale, "w") as f:
						f.write("# Generated by resolvconf\n" + continut)
			except (OSError, subprocess.SubprocessError) as e:
				print("[HdsRetea] actualizarea resolverului nereusita: %s" % e)
	return ip


def legaturaEthtool(text):
	"""True / False after "Link detected:" line from ethtool output, None without it."""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	stare = None
	for rand in (text or "").splitlines():
		rand = rand.strip()
		if "Link detected:" in rand:
			stare = "yes" in rand
	return stare


def confirmat(esecuri):
	"""Network probe: IP address and name servers are confirmed when at least one of the 3 probes responded."""
	return esecuri <= 2


# ---------------------------------------------------------------- status of each adapter (adapter list)

def _fisier(radacina, cale):
	t = _citeste(radacina + cale)
	return (t or "").strip()


def _ruta_castigatoare(radacina=""):
	"""Default route card used by kernel: lowest metric, without routes of a card without link (cable unplugged;
	kernel skips them when ignore_routes_with_linkdown is on, Components/HdsComutareRetea.py)."""
	rute = []
	for rand in (_citeste(radacina + CALE_RUTE) or "").splitlines()[1:]:
		p = rand.split()
		if len(p) < 8 or p[1] != "00000000" or p[7] != "00000000":
			continue
		try:
			if not int(p[3], 16) & 1:
				continue
			rute.append((int(p[6]), len(rute), p[0]))
		except ValueError:
			continue
	cu_legatura = [r for r in rute if _fisier(radacina, SYS_NET + r[2] + "/carrier") != "0"]
	alese = cu_legatura or rute
	return min(alese)[2] if alese else None


def _nivel_wifi(radacina, placa):
	"""Wi-Fi link quality in percent, from /proc/net/wireless (level in dBm), or None."""
	for rand in (_citeste(radacina + CALE_WIRELESS) or "").splitlines()[2:]:
		p = rand.replace(":", " ", 1).split()
		if len(p) >= 4 and p[0] == placa:
			try:
				nivel = int(float(p[3].rstrip(".")))
			except ValueError:
				return None
			if nivel > 0:
				nivel -= 256
			if nivel in (0, -256) or nivel < -110:
				return None
			return max(0, min(100, 2 * (nivel + 100)))
	return None


def adresaPlacii(placa):
	"""Current IPv4 address of card, from kernel (SIOCGIFADDR, no other process): "a.b.c.d", "" without address, None when
	cannot be found (system other than Linux)."""
	try:
		import fcntl
		import socket
		import struct
	except ImportError:
		return None
	s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
	try:
		r = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", placa[:15].encode("ascii", "replace")))
		return socket.inet_ntoa(r[20:24])
	except (IOError, OSError, ValueError):
		return ""
	finally:
		s.close()


def stareAdaptor(placa, ip=None, radacina="", wifi=None):
	"""Current status of card, from kernel files (nothing sent to network):
	{"started": bool, "link": True/False/None (cable plugged or Wi-Fi connected), "wifi": bool, "ip": "a.b.c.d" or
	"", "signal": percent or None, "internet": bool (winning default route is on it), "active": bool}.
	`ip` = list of 4 numbers or address text (from iNetwork); None = unknown."""
	flags = _fisier(radacina, SYS_NET + placa + "/flags")
	try:
		pornita = bool(int(flags, 16) & 1)
	except ValueError:
		pornita = False
	if wifi is None:
		wifi = os.path.exists(radacina + SYS_NET + placa + "/wireless") or \
			os.path.exists(radacina + SYS_NET + placa + "/phy80211")
	c = _fisier(radacina, SYS_NET + placa + "/carrier") if pornita else ""
	legatura = True if c == "1" else (False if c == "0" else None)
	if wifi and legatura and _fisier(radacina, SYS_NET + placa + "/operstate") not in ("up", "unknown", ""):
		legatura = False
	acum = adresaPlacii(placa) if not radacina else None
	if acum is not None:
		ip = acum
	if isinstance(ip, (list, tuple)):
		ip = ".".join(str(int(x)) for x in ip) if len(ip) == 4 and any(ip) else ""
	ip = ip or ""
	semnal = _nivel_wifi(radacina, placa) if wifi and legatura else None
	internet = pornita and legatura is not False and _ruta_castigatoare(radacina) == placa
	return {"pornita": pornita, "legatura": legatura, "wifi": bool(wifi), "ip": ip, "semnal": semnal,
		"internet": bool(internet), "activa": bool(pornita and legatura and ip)}


def textStare(st):
	"""Line below card name in list: what card does now, short (fits on one list line)."""
	if not st["pornita"]:
		return _t("Oprită")
	parti = []
	if st["wifi"]:
		if st["legatura"]:
			parti.append(_t("Activă") if st["ip"] else _t("Legată la Wi-Fi, fără adresă IP"))
			if st["semnal"] is not None:
				parti.append(_t("semnal %d%%") % st["semnal"])
		else:
			parti.append(_t("Pornită, dar nelegată la nicio rețea Wi-Fi"))
	else:
		if st["legatura"]:
			parti.append(_t("Activă, cablul e băgat") if st["ip"] else _t("Cablul e băgat, fără adresă IP"))
		elif st["legatura"] is False:
			parti.append(_t("Pornită, dar fără cablu"))
		else:
			parti.append(_t("Pornită"))
	if st["ip"] and st["legatura"]:
		parti.append(st["ip"])
	if st["internet"]:
		parti.append(_t("internetul trece pe aici"))
	return " · ".join(parti)


def pictogramaStare(st):
	"""Card icon: "active" (green check: started, linked, with address), "stopped" (red X) or "none" (no sign:
	started, but no cable / unlinked / no address)."""
	if st["activa"]:
		return "activa"
	if not st["pornita"]:
		return "oprita"
	return "fara"


def _t(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text
