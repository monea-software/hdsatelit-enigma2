# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAparateRetea.py: the "What devices are on the network" utility (from 0.4.4), same logic on TV
# (Screens/HdsUnelteRetea.py, HdsAparateReteaScreen) and in the web interface (HdsWebControl/unelte_retea_web.py,
# /network-devices).
#
# ONLY ON THE LOCAL NETWORK, NOTHING OUTSIDE IT. How devices are found:
#   1. network: interface through which the receiver exits (default route), its address and network mask (/proc/net/route,
#      /proc/net/fib_trie). A network larger than /22 is not fully scanned: only the 254 addresses in the receiver's /24.
#   2. an easy scan: towards each address in the network goes ONE small UDP packet, the NetBIOS name query (port
#      137, "what is your name?"). To send it, the kernel finds the physical address of each device (ARP), so the neighbor
#      table (/proc/net/arp) fills with all powered-on devices; those with Windows or Samba also respond with the
#      name. NO port scanning: no TCP connection, no other port. Packets leave with a small pause between them.
#   3. name, only from network devices: NetBIOS responses above; an mDNS query (group address 224.0.0.251,
#      port 5353, response comes only from devices on the same network: phones, TVs, printers); reverse
#      names (PTR) queried only to the router or DNS servers in /etc/resolv.conf that have a LOCAL address
#      (router knows names given via DHCP). An internet DNS server (e.g., 1.1.1.1) is NOT queried: it would
#      learn home addresses.
#   4. manufacturer: after the first 6, 7 or 9 digits of the physical address, from the list in
#      the image (/usr/share/enigma2/hds-producatori-mac.txt.gz, made from the Wireshark list, GPL-2.0-or-later; see
#      Licenses). A "locally administered" address (the second bit of the first octet) is chosen at random by the device: new
#      phones and tablets use it as a private address on every Wi-Fi network.
# Every packet passes through Cautare._trimite, which stops it if the destination is not on the receiver's network (or
# mDNS group): the PC test counts every destination.
#
# THREAD: everything runs on a separate thread (sockets with timeout, a few small files); the screen and page read the result
# from memory (rezultat()). A search takes a few seconds; two do not run at once.
#
# The module imports nothing from enigma2 on load: PC tests use it directly.

import gzip
import os
import socket
import struct
import threading
import time

CALE_RUTE = "/proc/net/route"
CALE_ARP = "/proc/net/arp"
CALE_FIB = "/proc/net/fib_trie"
CALE_RESOLV = "/etc/resolv.conf"
SYS_NET = "/sys/class/net/"
CALE_PRODUCATORI = "/usr/share/enigma2/hds-producatori-mac.txt.gz"
MDNS = ("224.0.0.251", 5353)
PORT_NETBIOS = 137
PORT_DNS = 53
PREFIX_MINIM = 22          # a larger network: only the receiver's /24
PACHETE_PE_RAND = 16       # how many packets leave before a pause
PAUZA_S = 0.02
ASTEPTARE_ARP_S = 2.5      # after the last packet: ARP and NetBIOS responses
ASTEPTARE_NUME_S = 1.5     # mDNS and reverse DNS
INTREBARI_MDNS = 24        # how many queries in an mDNS packet
PAUZA_INTRE_CAUTARI_S = 10.0


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsAparateRetea] %s" % text)


def _citeste(cale, maxim=262144):
	try:
		with open(cale, "rb") as f:
			return f.read(maxim).decode("utf-8", "replace")
	except (IOError, OSError):
		return ""


# ---------------------------------------------------------------- addresses

def ip_num(ip):
	try:
		p = [int(x) for x in ip.split(".")]
	except (ValueError, AttributeError):
		return None
	if len(p) != 4 or not all(0 <= x <= 255 for x in p):
		return None
	return (p[0] << 24) | (p[1] << 16) | (p[2] << 8) | p[3]


def ip_text(n):
	return "%d.%d.%d.%d" % ((n >> 24) & 255, (n >> 16) & 255, (n >> 8) & 255, n & 255)


def _hex_ip(h):
	"""Address from /proc/net/route (8 hex digits, kernel order: 0100000A = 10.0.0.1) as a number."""
	try:
		v = int(h, 16)
	except ValueError:
		return None
	return ((v & 0xFF) << 24) | (((v >> 8) & 0xFF) << 16) | (((v >> 16) & 0xFF) << 8) | ((v >> 24) & 0xFF)


def prefix_din_masca(m):
	if m is None:
		return None
	inv = (~m) & 0xFFFFFFFF
	if inv & (inv + 1):
		return None
	return 32 - bin(inv).count("1")


def in_retea(ip, retea, prefix):
	n = ip_num(ip) if isinstance(ip, str) else ip
	if n is None or prefix is None:
		return False
	masca = (0xFFFFFFFF << (32 - prefix)) & 0xFFFFFFFF if prefix else 0
	return (n & masca) == (retea & masca)


def adresa_locala(ip):
	"""Address from a private network (RFC 1918), link-local or CGNAT (not from the internet)."""
	n = ip_num(ip)
	if n is None:
		return False
	a, b = n >> 24, (n >> 16) & 255
	return a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168) or (a == 169 and b == 254) or \
		(a == 100 and 64 <= b <= 127)


def mac_curat(mac):
	m = (mac or "").strip().lower().replace("-", ":")
	p = m.split(":")
	if len(p) != 6 or not all(len(x) == 2 and all(c in "0123456789abcdef" for c in x) for x in p):
		return ""
	if m in ("00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff"):
		return ""
	return m


def mac_aleatoare(mac):
	""""Locally administered" address: chosen by the device (phones' private address), not given by manufacturer."""
	m = mac_curat(mac)
	return bool(m) and bool(int(m[:2], 16) & 0x02)


# ---------------------------------------------------------------- receiver network (passive, from kernel files)

def _adrese_locale(radacina=""):
	text = _citeste(radacina + CALE_FIB)
	ultima = None
	rez = []
	for rand in text.splitlines():
		t = rand.strip()
		if t.startswith("|--") or t.startswith("+--"):
			rest = t[3:].strip()
			ultima = rest.split("/")[0].split()[0] if rest else None
		elif "/32 host LOCAL" in t and ultima and not ultima.startswith("127.") and ultima not in rez:
			rez.append(ultima)
	if not rez:
		from Components.HdsStareRetea import _local_ipv4
		return _local_ipv4(radacina)
	return rez


def reteaua(radacina=""):
	"""{"interface", "ip", "prefix", "network" (number), "gateway", "mac"} for the default route interface, or None."""
	placa = ""
	poarta = None
	retele = []
	for rand in _citeste(radacina + CALE_RUTE, 16384).splitlines()[1:]:
		p = rand.split()
		if len(p) < 8:
			continue
		try:
			steaguri = int(p[3], 16)
		except ValueError:
			continue
		if not steaguri & 1:
			continue
		if p[1] == "00000000" and p[7] == "00000000":
			if not placa:
				placa = p[0]
				poarta = _hex_ip(p[2]) if steaguri & 2 else None
		elif p[1] != "00000000":
			retele.append((p[0], _hex_ip(p[1]), _hex_ip(p[7])))
	if not placa or "/" in placa or placa.startswith("."):
		return None
	locale = [ip_num(a) for a in _adrese_locale(radacina)]
	for nume, retea, masca in retele:
		if nume != placa or retea is None or masca is None:
			continue
		prefix = prefix_din_masca(masca)
		if prefix is None or prefix < 8:
			continue
		for a in locale:
			if a is not None and (a & masca) == retea:
				mac = mac_curat(_citeste(radacina + SYS_NET + placa + "/address", 64))
				return {"placa": placa, "ip": ip_text(a), "prefix": prefix, "retea": retea,
					"poarta": ip_text(poarta) if poarta else "", "mac": mac}
	return None


def adrese_de_intrebat(r):
	"""(addresses to query, scanned prefix): all network hosts except the receiver; a network larger than
	/PREFIX_MINIM is scanned only in the receiver's /24."""
	prefix = r["prefix"]
	ip = ip_num(r["ip"])
	if prefix < PREFIX_MINIM:
		prefix = 24
	if prefix >= 31:
		return [], prefix
	masca = (0xFFFFFFFF << (32 - prefix)) & 0xFFFFFFFF
	baza = ip & masca
	ultima = baza | (~masca & 0xFFFFFFFF)
	return [ip_text(n) for n in range(baza + 1, ultima) if n != ip], prefix


def tabela_arp(placa=None, radacina=""):
	"""{ip: mac} from /proc/net/arp: only complete entries (flag 0x2), with physical address, on the given interface."""
	rez = {}
	for rand in _citeste(radacina + CALE_ARP, 131072).splitlines()[1:]:
		p = rand.split()
		if len(p) < 6:
			continue
		try:
			steaguri = int(p[2], 16)
		except ValueError:
			continue
		mac = mac_curat(p[3])
		if not steaguri & 0x2 or not mac:
			continue
		if placa and p[5] != placa:
			continue
		if ip_num(p[0]) is not None:
			rez[p[0]] = mac
	return rez


def servere_dns_locale(r, radacina=""):
	"""Servers from which reverse names can be requested without anything leaving the house: router and DNS servers with local
	address from /etc/resolv.conf, only from the receiver's network."""
	rez = []
	if r.get("poarta") and in_retea(r["poarta"], r["retea"], r["prefix"]):
		rez.append(r["poarta"])
	for rand in _citeste(radacina + CALE_RESOLV, 8192).splitlines():
		p = rand.split()
		if len(p) >= 2 and p[0] == "nameserver" and adresa_locala(p[1]) and in_retea(p[1], r["retea"], r["prefix"]) \
				and p[1] not in rez and p[1] != r["ip"]:
			rez.append(p[1])
	return rez


# ---------------------------------------------------------------- packets (NetBIOS, DNS, mDNS)

def _nume_netbios_codat(nume=b"*"):
	nume = (nume + b"\0" * 16)[:16]
	return bytes(bytearray([0x20]) + bytearray(b"".join(bytes(bytearray([0x41 + (c >> 4), 0x41 + (c & 0xF)]))
		for c in bytearray(nume))) + bytearray([0]))


def intrebare_netbios(ident):
	"""NBSTAT query (RFC 1002, 4.2.17): "what is your name?", name "*"."""
	return struct.pack(">HHHHHH", ident, 0x0000, 1, 0, 0, 0) + _nume_netbios_codat() + struct.pack(">HH", 0x21, 1)


def raspuns_netbios(date):
	"""Device name (or "") from NBSTAT response: first unique name with 0x00 suffix (computer's)."""
	try:
		if len(date) < 12:
			return ""
		_id, steaguri, _qd, an = struct.unpack(">HHHH", date[:8])
		if not steaguri & 0x8000 or an < 1:
			return ""
		i = 12
		if bytearray(date[i:i + 1])[0] == 0x20:
			i += 34
		else:
			return ""
		tip, _cls, _ttl, lung = struct.unpack(">HHIH", date[i:i + 10])
		i += 10
		if tip != 0x21:
			return ""
		n = bytearray(date[i:i + 1])[0]
		i += 1
		for k in range(n):
			bucata = date[i + 18 * k:i + 18 * k + 18]
			if len(bucata) < 18:
				break
			nume = bucata[:15].decode("ascii", "replace").strip()
			sufix = bytearray(bucata[15:16])[0]
			fl = struct.unpack(">H", bucata[16:18])[0]
			if sufix == 0x00 and not fl & 0x8000 and nume and "�" not in nume:
				return nume
	except (struct.error, IndexError, ValueError):
		return ""
	return ""


def _nume_dns(nume):
	return b"".join(struct.pack("B", len(e)) + e.encode("ascii") for e in nume.strip(".").split(".") if e) + b"\x00"


def arpa(ip):
	return ".".join(reversed(ip.split("."))) + ".in-addr.arpa"


def intrebare_ptr(ident, ips, unicast=False):
	"""A DNS (or mDNS) PTR query for each address (reverse name). In mDNS the "QU" bit requests
	response to the port where the query originated."""
	clasa = 0x8001 if unicast else 1
	corp = b"".join(_nume_dns(arpa(ip)) + struct.pack(">HH", 12, clasa) for ip in ips)
	steaguri = 0x0000 if unicast else 0x0100
	return struct.pack(">HHHHHH", ident, steaguri, len(ips), 0, 0, 0) + corp


def _citeste_nume(date, i, adancime=0):
	"""(name, position after it) from a DNS message, with pointers (compression) followed."""
	parti = []
	sfarsit = None
	for _pas in range(64):
		if i >= len(date):
			raise ValueError("nume taiat")
		n = bytearray(date[i:i + 1])[0]
		if n == 0:
			i += 1
			break
		if n & 0xC0 == 0xC0:
			if adancime > 8 or i + 1 >= len(date):
				raise ValueError("trimiteri prea multe")
			tinta = ((n & 0x3F) << 8) | bytearray(date[i + 1:i + 2])[0]
			if sfarsit is None:
				sfarsit = i + 2
			rest, _j = _citeste_nume(date, tinta, adancime + 1)
			if rest:
				parti.append(rest)
			i = sfarsit
			return ".".join(parti), sfarsit
		parti.append(date[i + 1:i + 1 + n].decode("utf-8", "replace"))
		i += 1 + n
	return ".".join(parti), (sfarsit if sfarsit is not None else i)


def raspuns_ptr(date):
	"""{ip: name} from PTR responses of a DNS / mDNS message (and from extra sections, where mDNS sometimes puts them)."""
	rez = {}
	try:
		if len(date) < 12:
			return rez
		_id, steaguri, qd, an, ns, ar = struct.unpack(">HHHHHH", date[:12])
		if not steaguri & 0x8000 or steaguri & 0x000F:
			return rez
		i = 12
		for _k in range(qd):
			_n, i = _citeste_nume(date, i)
			i += 4
		for _k in range(an + ns + ar):
			nume, i = _citeste_nume(date, i)
			tip, _cls, _ttl, lung = struct.unpack(">HHIH", date[i:i + 10])
			i += 10
			if tip == 12 and nume.lower().endswith(".in-addr.arpa"):
				tinta, _j = _citeste_nume(date, i)
				parti = nume.lower()[:-len(".in-addr.arpa")].split(".")
				if len(parti) == 4 and tinta:
					rez[".".join(reversed(parti))] = tinta
			i += lung
	except (struct.error, ValueError, IndexError):
		pass
	return rez


def nume_scurt(nume):
	"""Name to display: without home network domain (".local", ".lan", ".home", ".fritz.box"...)."""
	n = (nume or "").strip().rstrip(".")
	if not n:
		return ""
	return n.split(".")[0] if "." in n else n


# ---------------------------------------------------------------- producatorii

def producatori(macs, cale=CALE_PRODUCATORI):
	"""{mac: manufacturer} for given addresses, from a single pass through the list (unpacked line by line, without
	keeping all in memory). Longest match wins (9, then 7, then 6 digits)."""
	dorite = {}
	for m in macs:
		c = mac_curat(m)
		if not c:
			continue
		h = c.replace(":", "").upper()
		for lung in (9, 7, 6):
			dorite.setdefault(h[:lung], []).append(c)
	gasite = {}
	if not dorite:
		return gasite
	try:
		with gzip.open(cale, "rt", encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("#"):
					continue
				p, _sep, nume = rand.rstrip("\n").partition("\t")
				if p in dorite:
					for c in dorite[p]:
						vechi = gasite.get(c)
						if vechi is None or len(p) > vechi[0]:
							gasite[c] = (len(p), nume)
	except (IOError, OSError, EOFError, ValueError) as e:
		_jurnal("lista producatorilor: %r" % (e,))
	return dict((c, n) for c, (_l, n) in gasite.items())


def text_producator(mac, gasit):
	if gasit:
		return gasit
	if mac_aleatoare(mac):
		return _("Adresă aleatoare (telefon sau tabletă cu adresă privată)")
	return _("necunoscut")


# ---------------------------------------------------------------- search (on its thread)

class Cautare(object):
	"""Device discovery. For tests: `radacina` (fake kernel files), `fabrica_soclu` (fake socket.socket), `ceas`,
	`dormi`, `cale_producatori`, `nume_gazda`."""

	def __init__(self, radacina="", fabrica_soclu=None, ceas=None, dormi=None, cale_producatori=CALE_PRODUCATORI,
			nume_gazda=None):
		self.radacina = radacina
		self.fabrica_soclu = fabrica_soclu or socket.socket
		self.ceas = ceas or time.monotonic
		self.dormi = dormi or time.sleep
		self.cale_producatori = cale_producatori
		self.nume_gazda = nume_gazda or socket.gethostname
		self._zavor = threading.Lock()
		self.r = None
		self.trimise = []          # destinations (address, port) of each sent packet
		self.oprite = []           # destinations stopped by guard (there shouldn't be any)
		self.st = {"stare": "nimic", "aparate": [], "retea": "", "mesaj": "", "cand": None, "faza": ""}

	# ---- status (read by screen and page)
	def rezultat(self):
		with self._zavor:
			st = dict(self.st)
			st["aparate"] = [dict(a) for a in self.st["aparate"]]
		return st

	def _pune(self, **k):
		with self._zavor:
			self.st.update(k)

	def lucreaza(self):
		return self.rezultat()["stare"] == "lucreaza"

	# ---- guard: nothing outside the network
	def _permis(self, ip):
		if ip == MDNS[0]:
			return True
		r = self.r
		return r is not None and in_retea(ip, r["retea"], r["prefix"]) and ip != r["ip"]

	def _trimite(self, soclu, date, dest):
		if not self._permis(dest[0]):
			self.oprite.append(dest)
			_jurnal("oprit: o destinatie in afara retelei locale")
			return False
		for incercare in (0, 1):
			try:
				soclu.sendto(date, dest)
				self.trimise.append(dest)
				return True
			except (OSError, socket.error):
				# kernel queue for addresses not yet found (ARP) is full: a small pause and try again
				if incercare == 0:
					self.dormi(PAUZA_S * 5)
		return False

	# ---- steps
	def porneste(self, pe_loc=False):
		"""Starts discovery (on a thread; pe_loc=True in tests). False if one is already running."""
		with self._zavor:
			if self.st["stare"] == "lucreaza":
				return False
			self.st = {"stare": "lucreaza", "aparate": [], "retea": "", "mesaj": "", "cand": None,
				"faza": _("Se caută aparatele din rețea...")}
		if pe_loc:
			self._lucreaza()
		else:
			fir = threading.Thread(target=self._lucreaza)
			fir.daemon = True
			fir.start()
		return True

	def _lucreaza(self):
		try:
			self._cauta()
		except Exception as e:
			_jurnal("cautarea: %r" % (e,))
			self._pune(stare="eroare", mesaj=_("Căutarea n-a reușit: %s") % e, faza="")

	def _cauta(self):
		r = self.r = reteaua(self.radacina)
		if r is None:
			self._pune(stare="eroare", mesaj=_("Receptorul nu e conectat la nicio rețea."), faza="")
			return
		adrese, prefix = adrese_de_intrebat(r)
		retea_text = "%s/%d" % (ip_text(r["retea"] & ((0xFFFFFFFF << (32 - prefix)) & 0xFFFFFFFF)), prefix)
		nota = ""
		if prefix != r["prefix"]:
			nota = _("Rețeaua e mare (/%d): se caută numai în cele 254 de adrese din jurul receptorului.") % r["prefix"]
		self._pune(retea=retea_text, mesaj=nota)
		nume_netbios = self._netbios(adrese)
		vecini = tabela_arp(r["placa"], self.radacina)
		vecini = dict((ip, mac) for ip, mac in vecini.items() if in_retea(ip, r["retea"], r["prefix"]) and ip != r["ip"])
		self._pune(faza=_("Se află numele aparatelor..."))
		ips = sorted(vecini, key=ip_num)
		nume_mdns = self._mdns(ips)
		nume_dns = self._dns_invers(ips)
		prod = producatori(list(vecini.values()) + ([r["mac"]] if r["mac"] else []), self.cale_producatori)
		aparate = []
		for ip in ips:
			mac = vecini[ip]
			nume, sursa = "", ""
			for n, s in ((nume_mdns.get(ip), "mdns"), (nume_netbios.get(ip), "netbios"), (nume_dns.get(ip), "dns")):
				if n:
					nume, sursa = nume_scurt(n), s
					break
			aparate.append({"ip": ip, "mac": mac, "nume": nume, "sursa_nume": sursa,
				"producator": text_producator(mac, prod.get(mac)), "aleatoare": mac_aleatoare(mac),
				"eticheta": "router" if ip == r["poarta"] else ""})
		try:
			gazda = self.nume_gazda() or ""
		except Exception:
			gazda = ""
		aparate.append({"ip": r["ip"], "mac": r["mac"], "nume": gazda, "sursa_nume": "receptor",
			"producator": text_producator(r["mac"], prod.get(r["mac"])), "aleatoare": False, "eticheta": "receptor"})
		aparate.sort(key=lambda a: ip_num(a["ip"]))
		self._pune(stare="gata", aparate=aparate, cand=time.time(), faza="")

	def _soclu_udp(self):
		s = self.fabrica_soclu(socket.AF_INET, socket.SOCK_DGRAM)
		s.settimeout(0.2)
		return s

	def _asculta(self, s, termen, prelucreaza):
		sfarsit = self.ceas() + termen
		while True:
			rest = sfarsit - self.ceas()
			if rest <= 0:
				return
			try:
				s.settimeout(min(0.2, rest))
				date, dela = s.recvfrom(4096)
			except socket.timeout:
				continue
			except (OSError, socket.error):
				# a socket error (e.g., returned ICMP): wait further, without spinning in vain
				self.dormi(0.05)
				continue
			if dela and self._permis(dela[0]):
				prelucreaza(date, dela[0])

	def _netbios(self, adrese):
		"""One NBSTAT packet to each address (fills ARP table), then responses: {ip: name}."""
		nume = {}
		s = self._soclu_udp()
		try:
			ident = struct.unpack(">H", os.urandom(2))[0]
			pachet = intrebare_netbios(ident)
			for k, ip in enumerate(adrese):
				self._trimite(s, pachet, (ip, PORT_NETBIOS))
				if (k + 1) % PACHETE_PE_RAND == 0:
					self.dormi(PAUZA_S)
					self._culege_netbios(s, nume)

			def p(date, dela):
				n = raspuns_netbios(date)
				if n:
					nume[dela] = n
			self._asculta(s, ASTEPTARE_ARP_S, p)
		finally:
			s.close()
		return nume

	def _culege_netbios(self, s, nume):
		"""Responses already arrived (without waiting), so they aren't lost when the socket queue fills."""
		try:
			s.settimeout(0.0)
			while True:
				date, dela = s.recvfrom(4096)
				if dela and self._permis(dela[0]):
					n = raspuns_netbios(date)
					if n:
						nume[dela[0]] = n
		except (OSError, socket.error, socket.timeout):
			pass
		finally:
			try:
				s.settimeout(0.2)
			except (OSError, socket.error):
				pass

	def _mdns(self, ips):
		"""Reverse names requested via mDNS (one query for multiple addresses); each device responds for itself."""
		nume = {}
		if not ips:
			return nume
		s = self._soclu_udp()
		try:
			try:
				s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
				s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(self.r["ip"]))
			except (OSError, socket.error, AttributeError):
				pass
			for k in range(0, len(ips), INTREBARI_MDNS):
				self._trimite(s, intrebare_ptr(0, ips[k:k + INTREBARI_MDNS], unicast=True), MDNS)

			def p(date, dela):
				for ip, n in raspuns_ptr(date).items():
					if ip in ips:
						nume.setdefault(ip, n)
			self._asculta(s, ASTEPTARE_NUME_S, p)
		finally:
			s.close()
		return nume

	def _dns_invers(self, ips):
		"""Reverse names requested to the router (or local DNS servers): router knows them from DHCP."""
		nume = {}
		servere = servere_dns_locale(self.r, self.radacina)
		if not servere or not ips:
			return nume
		s = self._soclu_udp()
		try:
			baza = struct.unpack(">H", os.urandom(2))[0]
			for k, ip in enumerate(ips):
				self._trimite(s, intrebare_ptr((baza + k) & 0xFFFF, [ip]), (servere[0], PORT_DNS))
				if (k + 1) % PACHETE_PE_RAND == 0:
					self.dormi(PAUZA_S)

			def p(date, dela):
				if dela not in servere:
					return
				for ip, n in raspuns_ptr(date).items():
					if ip in ips:
						nume.setdefault(ip, n)
			self._asculta(s, ASTEPTARE_NUME_S, p)
		finally:
			s.close()
		return nume


_unic = [None]
_ultima_pornire = [None]


def cautare():
	if _unic[0] is None:
		_unic[0] = Cautare()
	return _unic[0]


def porneste():
	"""Screen and page: starts a new scan, if one isn't running and if the last one started more than
	PAUZA_INTRE_CAUTARI_S seconds ago. (True, "") or (False, reason)."""
	c = cautare()
	if c.lucreaza():
		return False, _("O căutare e deja în curs.")
	acum = time.monotonic()
	if _ultima_pornire[0] is not None and 0 <= acum - _ultima_pornire[0] < PAUZA_INTRE_CAUTARI_S:
		return False, _("Așteaptă câteva secunde înainte de o căutare nouă.")
	_ultima_pornire[0] = acum
	return c.porneste(), ""


def rezultat():
	return cautare().rezultat()


# ---------------------------------------------------------------- web page of a device (OK in the list on the TV)

PORTURI_WEB = ((80, "http"), (443, "https"))
TERMEN_WEB_S = 2.0


def _conecteaza(ip, port, termen):
	try:
		s = socket.create_connection((ip, port), termen)
	except (OSError, socket.error, ValueError):
		return False
	try:
		s.close()
	except (OSError, socket.error):
		pass
	return True


def adresa_web(ip, termen=TERMEN_WEB_S, conecteaza=None):
	"""Web page address of a device from the list: "http://ip/" when port 80 responds, "https://ip/" when only 443 responds,
	"" when neither. Only addresses from local networks (adresa_locala): nothing towards the internet. Called on a thread
	(up to two TCP connections with timeout)."""
	if not adresa_locala(ip):
		return ""
	conecteaza = conecteaza or _conecteaza
	for port, schema in PORTURI_WEB:
		if conecteaza(ip, port, termen):
			return "%s://%s/" % (schema, ip)
	return ""


def text_eticheta(e):
	return {"router": _("routerul"), "receptor": _("acest receptor")}.get(e, "")
