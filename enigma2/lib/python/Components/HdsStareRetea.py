# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsStareRetea.py: receiver's connection to the router and internet. Used by the bar icon
# (Components/Converter/HdsReteaPictograma.py converter), web page header (HdsWebControl/stare_retea_web.py), receiver page in the
# second bar, and front display (internet(): True / False / None) and the message in the middle of the screen upon
# internet loss (Screens/HdsAnuntRetea.py). From 0.4.4.
#
# Response (code):
#   OK internet works: a public DNS resolver gave a valid response (or time came via NTP recently) FARA_INTERNET
#   receiver is connected to the router (default gateway responds), but no public resolver responds: router
#                  has no internet, problem is likely at the ISP FARA_ROUTER receiver
#   is not connected to the router: cable unplugged, Wi-Fi not associated, no address, no default route
#                  or default gateway does not
#   respond None not yet found (checking)
#
# How it is found, with as few requests as possible. NO requests to HD Satelit servers (thousands of receivers
# are not allowed to load our server) and no HTTP requests to verification addresses of phones or other systems:
#   1. passive, from kernel files, nothing sent: default route and gateway (/proc/net/route), address
#      (/proc/net/fib_trie), cable (/sys/class/net/<if>/carrier), Wi-Fi and signal strength (/proc/net/wireless).
#      Without route, without physical link or without address: FARA_ROUTER on the spot. A recent successful NTP sync
#      (Components/HdsCeas) means OK without any new request.
#   2. a small DNS query (type A; queried name is the resolver's own name, published by it) to free public
#      resolvers, made for anyone to use: Cloudflare 1.1.1.1, Quad9 9.9.9.9, Google Public DNS 8.8.8.8; in turn,
#      UDP 53, at most TERMEN_DNS_S each, stop at first valid response (same id, no error, at least one public A
#      address: a portal responding with a local network address does not pass). Resolvers set in receiver
#      (/etc/resolv.conf) are queried after them only when they have a public address: router (local address) responds
#      from its memory even when it has no internet.
#   3. no public resolver responds: does the default gateway respond? DNS question to it (any response, even "port closed"),
#      then a TCP connection on 80 (connected or refused), then the gateway's ARP entry (complete, with physical
#      address). Yes -> FARA_INTERNET, no -> FARA_ROUTER.
#
# When: thread enigma2 calls tic() at TIC_MS (eTimer started by porneste(), from mytest.py): passive reading (a few
# small files) and, when applicable, a check on a separate thread: at the chosen interval (config.usage.hds_internet_interval:
# 30 s, 1, 2 or 5 minutes; factory default 1 minute) and immediately upon any network change (interface, gateway,
# address, cable). Thread enigma2 never waits: all responses come from memory.
#
# On-screen message: when switching from OK to FARA_ROUTER or FARA_INTERNET, once per loss, only when no network
# icon is visible on the screen (the tuner reports when it shows it) and the receiver is not in standby; upon
# returning to OK, "Internet is working again.", only if the loss was announced.
#
# Setting "Show internet icon in bars" (config.usage.hds_internet_pictograma, factory default yes): off, the icon
# is no longer visible in the bars, in the Pro window headers and web page headers, and its neighbors reclaim
# their space (Components/HdsPictogramaBare.py). The check continues; the on-screen message follows its rule (without the
# icon visible, it appears even with the bar open).
#
# The file does not import anything from enigma2 on load: PC tests use it directly.

import errno
import os
import struct
import socket
import sys
import threading
import time

OK = "ok"
FARA_INTERNET = "fara_internet"
FARA_ROUTER = "fara_router"
CABLU = "cablu"
WIFI = "wifi"

# free public resolvers (address, their published name): each is queried for its own name
REZOLVOARE_PUBLICE = (
	("1.1.1.1", "one.one.one.one"),   # Cloudflare
	("9.9.9.9", "dns.quad9.net"),     # Quad9
	("8.8.8.8", "dns.google"),        # Google Public DNS
)
TERMEN_DNS_S = 2.0
TERMEN_POARTA_S = 1.5
INTERVALE_S = (30, 60, 120, 300)
INTERVAL_IMPLICIT_S = 60
TIC_MS = 3000

CALE_RUTE = "/proc/net/route"
CALE_FIB = "/proc/net/fib_trie"
CALE_WIRELESS = "/proc/net/wireless"
CALE_ARP = "/proc/net/arp"
CALE_RESOLV = "/etc/resolv.conf"
SYS_NET = "/sys/class/net/"

# interfaces that are not physical links (VPN, tunnel): type is taken from the real card
VIRTUALE = ("tun", "tap", "wg", "ppp", "ipsec", "gre", "sit", "lo")


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def N_(text):
	return text


def _jurnal(text):
	print("[HdsStareRetea] %s" % text)


# ---------------------------------------------------------------- passive reading (nothing sent)

def _citeste(cale, maxim=65536):
	"""PRF0212A (02.12.2026): os.open/os.read instead of open(); the reading thread does this every second (routes,
	addresses, link, Wi-Fi), and on ZGEMMA H8.2H Plus an open() costs ~0.6-1 ms of CPU, os.read ~0.15 ms."""
	try:
		fd = os.open(cale, os.O_RDONLY | getattr(os, "O_BINARY", 0))
	except (IOError, OSError):
		return ""
	try:
		parti = []
		n = 0
		while n < maxim:
			b = os.read(fd, min(65536, maxim - n))
			if not b:
				break
			parti.append(b)
			n += len(b)
		return b"".join(parti).decode("utf-8", "replace")
	except (IOError, OSError):
		return ""
	finally:
		os.close(fd)


def _hex_ip(h):
	"""IPv4 address from /proc/net/route (8 hex digits in kernel order: 0100000A = 10.0.0.1)."""
	try:
		v = int(h, 16)
	except ValueError:
		return None
	return (v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF, (v >> 24) & 0xFF)


def _text_ip(t):
	return "%d.%d.%d.%d" % t if t else ""


def _tuplu_ip(s):
	try:
		p = tuple(int(x) for x in s.split("."))
	except (ValueError, AttributeError):
		return None
	return p if len(p) == 4 and all(0 <= x <= 255 for x in p) else None


def adresa_publica(ip):
	"""True for an internet IPv4 address; False for local networks, loopback, link-local, CGNAT, multicast and
	reserved."""
	t = _tuplu_ip(ip)
	if t is None:
		return False
	a, b = t[0], t[1]
	if a in (0, 10, 127) or a >= 224:
		return False
	if a == 172 and 16 <= b <= 31:
		return False
	if a == 192 and b == 168:
		return False
	if a == 169 and b == 254:
		return False
	if a == 100 and 64 <= b <= 127:
		return False
	if a == 198 and b in (18, 19):
		return False
	if t[:3] in ((192, 0, 0), (192, 0, 2), (198, 51, 100), (203, 0, 113)):
		return False
	return True


def _virtuala(nume):
	return not nume or nume.startswith(VIRTUALE)


def _e_wifi(radacina, nume):
	return os.path.exists(radacina + SYS_NET + nume + "/wireless") or os.path.exists(radacina + SYS_NET + nume + "/phy80211")


def _fizic(radacina, nume):
	"""Physical link of the interface: True (cable plugged in / Wi-Fi associated), False, None (cannot be read)."""
	t = _citeste(radacina + SYS_NET + nume + "/carrier", 16).strip()
	if t == "1":
		return True
	if t == "0":
		return False
	stare = _citeste(radacina + SYS_NET + nume + "/operstate", 32).strip()
	if stare in ("down", "lowerlayerdown", "notpresent"):
		return False
	return None


def ipv4_locala():
	"""Select the LAN address by interface, even when a VPN owns the default route."""
	adrese = {}
	for placa, ip in ipv4_interfete():
		if not _virtuala(placa) and _fizic("", placa) is not False:
			adrese.setdefault(placa, ip)
	if not adrese:
		return ""
	if len(adrese) == 1:
		return next(iter(adrese.values()))
	# Prefer the lowest metric, keeping kernel order on ties. A LAN may have no gateway.
	best = None
	aleasa = next(iter(adrese))
	for line in _citeste(CALE_RUTE, 16384).splitlines()[1:]:
		p = line.split()
		if len(p) < 8 or p[0] not in adrese or p[1] != "00000000" or p[7] != "00000000":
			continue
		try:
			flags, metric = int(p[3], 16), int(p[6])
		except ValueError:
			continue
		if flags & 1 and not flags & 0x200 and (best is None or metric < best):
			best, aleasa = metric, p[0]
	return adrese[aleasa]


def ipv4_interfete():
	"""Pairs (card, IPv4) via SIOCGIFCONF, also available on kernels with FIB_HASH.
	ifconf contains a native pointer; ifreq has 32 bytes on 32-bit and 40 on 64-bit on Linux."""
	if sys.platform == "win32":
		from HdsReteaWindows import adaptoare
		return [(a["nume"], a["ip"]) for a in adaptoare()]
	try:
		import array
		import fcntl
		import socket
	except ImportError:
		return []
	s = None
	try:
		s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		pas = 40 if struct.calcsize("P") == 8 else 32
		marime = 4096
		while marime <= 1048576:
			buf = array.array("B", [0]) * marime
			cerere = struct.pack("iP", marime, buf.buffer_info()[0])
			raspuns = fcntl.ioctl(s.fileno(), 0x8912, cerere)
			folosit = struct.unpack_from("i", raspuns)[0]
			if folosit < 0 or folosit > marime:
				return []
			if folosit + pas <= marime:
				break
			marime *= 2
		else:
			return []
		date = buf.tobytes()
		rez = []
		for i in range(0, folosit - pas + 1, pas):
			if struct.unpack_from("H", date, i + 16)[0] != socket.AF_INET:
				continue
			nume = date[i:i + 16].split(b"\0", 1)[0].decode("ascii", "replace")
			ip = socket.inet_ntoa(date[i + 20:i + 24])
			if not ip.startswith(("0.", "127.")) and (nume, ip) not in rez:
				rez.append((nume, ip))
		return rez
	except (OSError, ValueError, struct.error):
		return []
	finally:
		if s is not None:
			s.close()


def _local_ipv4(radacina="", fisier_fib=None):
	"""IPv4 addresses, excluding local loopback; ioctl when FIB table is missing. Test roots remain isolated."""
	text = _citeste(fisier_fib or radacina + CALE_FIB, 131072)
	ultima = None
	rez = []
	for rand in text.splitlines():
		t = rand.strip()
		if t.startswith("|--") or t.startswith("+--"):
			rest = t[3:].strip()
			ultima = rest.split("/")[0].split()[0] if rest else None
		elif "/32 host LOCAL" in t and ultima and not ultima.startswith("127.") and ultima not in rez:
			rez.append(ultima)
	if not rez and not radacina:
		for _nume, ip in ipv4_interfete():
			if ip not in rez:
				rez.append(ip)
	return rez


def treapta_wifi(radacina, nume):
	"""Wi-Fi signal strength in 4 levels (1..4) from /proc/net/wireless; 0 when it cannot be read.
	Level in dBm: >= -55 4, >= -65 3, >= -75 2, otherwise 1; without dBm, link quality (out of 70)."""
	for rand in _citeste(radacina + CALE_WIRELESS, 8192).splitlines()[2:]:
		nume_rand, _sep, rest = rand.partition(":")
		if nume_rand.strip() != nume:
			continue
		p = rest.split()
		if len(p) < 3:
			return 0
		try:
			calitate = float(p[1].rstrip("."))
			nivel = float(p[2].rstrip("."))
		except ValueError:
			return 0
		if nivel >= 128:
			nivel -= 256
		if nivel < 0:
			if nivel >= -55:
				return 4
			if nivel >= -65:
				return 3
			if nivel >= -75:
				return 2
			return 1
		maxim = 100.0 if calitate > 70 else 70.0
		procent = calitate * 100.0 / maxim
		if procent <= 0:
			return 0
		if procent >= 75:
			return 4
		if procent >= 50:
			return 3
		if procent >= 25:
			return 2
		return 1
	return 0


def fel_fizic(radacina=""):
	"""Link type when it is not a route on a real card (no network, VPN): Wi-Fi if a Wi-Fi card is on and
	associated or at least on, otherwise cable."""
	try:
		nume = sorted(os.listdir(radacina + SYS_NET))
	except OSError:
		return CABLU
	wifi = [n for n in nume if not _virtuala(n) and _e_wifi(radacina, n)]
	for n in wifi:
		if _fizic(radacina, n):
			return WIFI
	for n in nume:
		if not _virtuala(n) and not _e_wifi(radacina, n) and _fizic(radacina, n):
			return CABLU
	for n in wifi:
		if _citeste(radacina + SYS_NET + n + "/operstate", 32).strip() in ("up", "dormant"):
			return WIFI
	return CABLU


def legatura(radacina=""):
	"""Passive state, now read from kernel files (nothing sent over network):
	{"interface", "type" (cable / wifi / ""), "gateway", "ip", "physical" (True / False / None), "level" (0..4)}."""
	if sys.platform == "win32":
		# WIN1112D (HD Satelit Windows): fara /proc/net/route; calea spre internet o alege Windows. Adresa locala a rutei implicite
		# se afla fara sa se trimita nimic (un soclu UDP "conectat" nu trimite pachete).
		ip = ""
		try:
			s_ = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
			try:
				s_.connect(("192.0.2.1", 9))
				ip = s_.getsockname()[0]
			finally:
				s_.close()
		except Exception:
			pass
		return {"interfata": "windows" if ip else "", "fel": CABLU, "poarta": "", "ip": ip, "fizic": None, "treapta": 0}
	interfata = ""
	poarta = ""
	poarta_oricare = ""
	retele = []
	implicite = []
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
		if steaguri & 2 and not poarta_oricare:
			poarta_oricare = _text_ip(_hex_ip(p[2]))
		if p[1] == "00000000" and p[7] == "00000000":
			try:
				metrica = int(p[6])
			except ValueError:
				metrica = 0
			implicite.append((metrica, len(implicite), p[0], _text_ip(_hex_ip(p[2])) if steaguri & 2 else ""))
		elif p[1] != "00000000":
			retele.append((p[0], _hex_ip(p[1]), _hex_ip(p[7])))
	# route used by the kernel: lowest metric, excluding routes of a real card without link (cable unplugged),
	# which the kernel skips (ignore_routes_with_linkdown, Components/HdsComutareRetea.py); if all are
	# without link, the first one (state "no router")
	cu_legatura = [r for r in implicite if _virtuala(r[2]) or _fizic(radacina, r[2]) is not False]
	if implicite:
		_m, _i, interfata, poarta = min(cu_legatura or implicite)
	if not interfata or "/" in interfata or interfata.startswith("."):
		return {"interfata": "", "fel": "", "poarta": "", "ip": "", "fizic": None, "treapta": 0}
	ip = ""
	locale = _local_ipv4(radacina)
	for nume, retea, masca in retele:
		if nume != interfata or retea is None or masca is None:
			continue
		for a in locale:
			t = _tuplu_ip(a)
			if t is not None and all((t[k] & masca[k]) == retea[k] for k in range(4)):
				ip = a
				break
		if ip:
			break
	if not ip and _virtuala(interfata) and locale:
		ip = locale[0]
	if _virtuala(interfata):
		fel = fel_fizic(radacina)
		fizic = None
	else:
		fel = WIFI if _e_wifi(radacina, interfata) else CABLU
		fizic = _fizic(radacina, interfata)
	treapta = treapta_wifi(radacina, interfata) if fel == WIFI and not _virtuala(interfata) else 0
	return {"interfata": interfata, "fel": fel, "poarta": poarta or poarta_oricare, "ip": ip, "fizic": fizic,
		"treapta": treapta}


def semne_citire(rez, radacina=""):
	"""PRF0212D: cheap signals of the citire_pasiva snapshot ((link, fel_gol)) that the kernel does not announce
	via rtnetlink: only Wi-Fi signal level, when the path is a real Wi-Fi card (same calculation as in link()). The
	rest (routes, addresses, link of cards, cards) comes with kernel announcements."""
	s = rez[0] if rez else None
	if not s or s.get("fel") != WIFI:
		return None
	interfata = s.get("interfata") or ""
	if not interfata or _virtuala(interfata):
		return None
	return (interfata, treapta_wifi(radacina, interfata))


def semnatura(s):
	"""What "network changed" means: different interface, different gateway, different address, cable plugged in or unplugged."""
	return (s.get("interfata"), s.get("poarta"), s.get("ip"), s.get("fizic"))


def fara_router_pasiv(s):
	"""No default route, no address or no physical link: nothing to query."""
	return not s.get("interfata") or not s.get("ip") or s.get("fizic") is False


# ---------------------------------------------------------------- small questions (on the verification thread)

def intrebare_dns(nume, ident):
	"""DNS query type A, class IN, with recursion requested."""
	q = b"".join(struct.pack("B", len(e)) + e.encode("ascii") for e in nume.strip(".").split(".") if e)
	return struct.pack(">HHHHHH", ident, 0x0100, 1, 0, 0, 0) + q + b"\x00" + struct.pack(">HH", 1, 1)


def _sari_nume(date, i):
	"""Position after a name in the DNS message (labels or pointer)."""
	for _pas in range(128):
		if i >= len(date):
			raise ValueError("nume taiat")
		n = bytearray(date[i:i + 1])[0]
		if n == 0:
			return i + 1
		if n & 0xC0 == 0xC0:
			return i + 2
		i += 1 + n
	raise ValueError("nume prea lung")


def adrese_a(date, ident):
	"""(id matches, A addresses) from a DNS response. Addresses are [] when the response is not good: wrong id,
	not a response, has error, has no answers or is corrupted."""
	if len(date) < 12:
		return False, []
	rid, steaguri, qd, an, _ns, _ar = struct.unpack(">HHHHHH", date[:12])
	if rid != ident:
		return False, []
	if not steaguri & 0x8000 or steaguri & 0x000F or qd != 1 or an == 0:
		return True, []
	try:
		i = _sari_nume(date, 12) + 4
		rez = []
		for _k in range(an):
			i = _sari_nume(date, i)
			if i + 10 > len(date):
				break
			tip, clasa, _ttl, lung = struct.unpack(">HHIH", date[i:i + 10])
			i += 10
			rd = bytearray(date[i:i + lung])
			i += lung
			if tip == 1 and clasa == 1 and lung == 4 and len(rd) == 4:
				rez.append("%d.%d.%d.%d" % tuple(rd))
		return True, rez
	except (ValueError, struct.error):
		return True, []


def _ident():
	return struct.unpack(">H", os.urandom(2))[0]


def intreaba_dns(server, nume, termen=TERMEN_DNS_S, port=53):
	"""True if `server` gives a valid response with at least one public A address in `termen` seconds. A single small UDP packet
	(the question), with nothing about the user or the receiver."""
	import socket
	ident = _ident()
	s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
	try:
		s.settimeout(termen)
		s.connect((server, port))
		s.send(intrebare_dns(nume, ident))
		sfarsit = time.monotonic() + termen
		while True:
			rest = sfarsit - time.monotonic()
			if rest <= 0:
				return False
			s.settimeout(rest)
			potrivit, adrese = adrese_a(s.recv(1500), ident)
			if potrivit:
				return any(adresa_publica(a) for a in adrese)
	except (OSError, ValueError, struct.error):
		return False
	finally:
		s.close()


def arp_complet(poarta, radacina=""):
	"""Gateway ARP entry is complete (router responded to ARP): flag 0x2 and a physical address."""
	for rand in _citeste(radacina + CALE_ARP, 32768).splitlines()[1:]:
		p = rand.split()
		if len(p) < 4 or p[0] != poarta:
			continue
		try:
			steaguri = int(p[2], 16)
		except ValueError:
			continue
		return bool(steaguri & 0x2) and p[3] != "00:00:00:00:00:00"
	return False


def poarta_raspunde(poarta, termen=TERMEN_POARTA_S, radacina="", port_dns=53, port_tcp=80):
	"""Does the router (default gateway) respond? One by one: DNS query to it (any response with the same id, even
	"port closed"), a TCP connection on port 80 (connected or refused, nothing sent), complete ARP entry. "Port
	closed" comes on Linux as ConnectionRefusedError (ICMP on bound UDP socket); on Windows (tests) as
	ConnectionResetError."""
	if not _tuplu_ip(poarta):
		return False
	import socket
	ident = _ident()
	s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
	try:
		s.settimeout(termen)
		s.connect((poarta, port_dns))
		s.send(intrebare_dns(REZOLVOARE_PUBLICE[0][1], ident))
		sfarsit = time.monotonic() + termen
		while True:
			rest = sfarsit - time.monotonic()
			if rest <= 0:
				break
			s.settimeout(rest)
			date = s.recv(1500)
			if len(date) >= 2 and struct.unpack(">H", date[:2])[0] == ident:
				return True
	except (ConnectionRefusedError, ConnectionResetError):
		return True
	except (OSError, struct.error):
		pass
	finally:
		s.close()
	try:
		c = socket.create_connection((poarta, port_tcp), termen)
		c.close()
		return True
	except ConnectionRefusedError:
		return True
	except OSError:
		pass
	return arp_complet(poarta, radacina)


def rezolvoare_proprii(radacina=""):
	"""Resolvers set in the receiver (/etc/resolv.conf) that have a public address and are not already in the public list."""
	publice = set(a for a, _n in REZOLVOARE_PUBLICE)
	rez = []
	for rand in _citeste(radacina + CALE_RESOLV, 8192).splitlines():
		p = rand.split()
		if len(p) >= 2 and p[0] == "nameserver" and adresa_publica(p[1]) and p[1] not in publice and p[1] not in rez:
			rez.append(p[1])
	return rez


def ntp_proaspat(fereastra_s):
	"""Time received via NTP (Components/HdsCeas) in the last `fereastra_s` seconds: the internet worked without any new
	request. Only if the clock module is already loaded (on the receiver, from boot)."""
	m = sys.modules.get("Components.HdsCeas")
	if m is None:
		return False
	try:
		s = m._unic[0]
		t = s.ntp_reusit_mono if s is not None else None
		return t is not None and 0.0 <= s.mono() - t < fereastra_s
	except Exception:
		return False


def verifica(s, interval_s=INTERVAL_IMPLICIT_S, dns=None, poarta=None, ntp=None, proprii=None, radacina=""):
	"""(code, source) for passive state `s`. Runs on the check thread (may wait a few seconds)."""
	dns = dns or intreaba_dns
	poarta = poarta or poarta_raspunde
	ntp = ntp or ntp_proaspat
	if fara_router_pasiv(s):
		return FARA_ROUTER, "pasiv"
	if ntp(interval_s):
		return OK, "ntp"
	servere = list(REZOLVOARE_PUBLICE)
	for a in (rezolvoare_proprii(radacina) if proprii is None else proprii):
		servere.append((a, REZOLVOARE_PUBLICE[0][1]))
	for server, nume in servere:
		if dns(server, nume):
			return OK, server
	if poarta(s.get("poarta") or ""):
		return FARA_INTERNET, "poarta"
	return FARA_ROUTER, "poarta"


# ---------------------------------------------------------------- icon seen on screen (HdsReteaPictograma converter)

_vazute = set()


def arata_pictograma(cheie):
	_vazute.add(cheie)


def ascunde_pictograma(cheie):
	_vazute.discard(cheie)


def pictograma_pe_ecran():
	return bool(_vazute)


def in_standby():
	m = sys.modules.get("Screens.Standby")
	try:
		return m is not None and m.inStandby is not None
	except Exception:
		return False


# ---------------------------------------------------------------- setting

def initConfig():
	"""config.usage.hds_internet_interval: how often internet is checked (30s, 1, 2 or 5 minutes; default
	1 minute); config.usage.hds_internet_pictograma: internet icon in bars (default yes). Called from
	Components/UsageConfig.py, so setup.xml rows can find them."""
	from Components.config import config, ConfigSelection, ConfigYesNo
	u = config.usage
	if "hds_internet_pictograma" not in u.content.items:
		u.hds_internet_pictograma = ConfigYesNo(default=True)
	if "hds_internet_interval" not in u.content.items:
		u.hds_internet_interval = ConfigSelection(default=str(INTERVAL_IMPLICIT_S), choices=[
			("30", _("30 de secunde")),
			("60", _("un minut")),
			("120", _("2 minute")),
			("300", _("5 minute")),
		])
	return u.hds_internet_interval


def pictograma_aratata():
	"""True when the internet icon is shown in bars and web header (setting, default yes); on any failed
	read True."""
	try:
		m = sys.modules.get("Components.config")
		return bool(m.config.usage.hds_internet_pictograma.value)
	except Exception:
		return True


def interval_ales():
	"""Seconds between two checks, from setting; default (or on any failed read) 60."""
	try:
		m = sys.modules.get("Components.config")
		v = int(m.config.usage.hds_internet_interval.value)
		return v if v in INTERVALE_S else INTERVAL_IMPLICIT_S
	except Exception:
		return INTERVAL_IMPLICIT_S


# ---------------------------------------------------------------- texts

def text_mesaj(cod, fel):
	"""Center-screen message (and web help) for a loss or return."""
	if cod == FARA_ROUTER:
		if fel == WIFI:
			return _("Receptorul nu e conectat la router (Wi-Fi). Verifică rețeaua Wi-Fi sau routerul.")
		return _("Receptorul nu e conectat la router (cablu). Verifică cablul sau routerul.")
	if cod == FARA_INTERNET:
		return _("Receptorul e conectat la router, dar routerul nu are internet. Problema e probabil la furnizorul de internet.")
	if cod == OK:
		return _("Internetul merge din nou.")
	return ""


def text_ajutor(st):
	"""Short text for the icon (title on mouse-over in web)."""
	cod = st.get("cod")
	fel = st.get("fel") or CABLU
	if cod == OK:
		if fel == WIFI:
			n = st.get("treapta") or 0
			if n:
				return _("Internet prin Wi-Fi: merge (semnal %d din 4)") % n
			return _("Internet prin Wi-Fi: merge")
		return _("Internet prin cablu: merge")
	if cod in (FARA_ROUTER, FARA_INTERNET):
		return text_mesaj(cod, fel)
	return _("Se verifică internetul...")


def cheie_pictograma(st):
	"""Picture name (without .png) from HDSatelit/retea/ and web drawing for state `st`."""
	cod = st.get("cod")
	fel = st.get("fel") or CABLU
	if fel == WIFI:
		if cod == FARA_ROUTER:
			return "wifi_fara_router"
		n = st.get("treapta") or 4
		n = max(1, min(4, n))
		if cod == OK:
			return "wifi%d_ok" % n
		if cod == FARA_INTERNET:
			return "wifi%d_fara_internet" % n
		return "wifi_verific"
	if cod == OK:
		return "cablu_ok"
	if cod == FARA_INTERNET:
		return "cablu_fara_internet"
	if cod == FARA_ROUTER:
		return "cablu_fara_router"
	return "cablu_verific"


PICTOGRAME = ("cablu_ok", "cablu_fara_internet", "cablu_fara_router", "cablu_verific",
	"wifi1_ok", "wifi2_ok", "wifi3_ok", "wifi4_ok",
	"wifi1_fara_internet", "wifi2_fara_internet", "wifi3_fara_internet", "wifi4_fara_internet",
	"wifi_fara_router", "wifi_verific")


# ---------------------------------------------------------------- reading on the thread (0.7.7,
# UIF) Every file call (open and read, os.path.exists, os.listdir) gives the Python lock; when another Python thread
# works (channel index at boot, IPTV EPG etc.), the enigma2 thread takes it back only after the switching
# interval (5 ms), at EVERY call, so a tick with 6-10 calls would take tens-hundreds of ms (gaps of the enigma2 loop
# at 3 s from each other, measured on a SF8008). In the image (boot()), tick readings are done on a thread that holds
# a snapshot, remade at PERIOADA_CITIRE_S; the tick takes the snapshot, without any file call. Same values, read
# at most ~1 s earlier: a change from the last second before a tick is seen at the next tick (+3 s in the worst
# case). A snapshot older than PROASPAT_S (thread no longer reads) is not used: reading on the spot, as before.
# Without boot() (PC tests, direct calls) everything remains on the spot.
PERIOADA_CITIRE_S = 1.0
PROASPAT_S = 2.5
# PRF0212D (02.12.2026, Eduard 11:17: faster and lighter than any other image): the two reading threads (here
# and in Components/HdsComutareRetea.py) remade the WHOLE snapshot every second (routes, addresses from
# fib_trie, card link, network settings files): 1,7 % of a core on ZGEMMA H8.2H Plus with the receiver
# in standby, when nothing changes. Now, on the receiver, the thread listens for kernel changes (rtnetlink:
# cards, their link, addresses, routes) and cheap signals given by the user (settings file keys, Wi-Fi signal
# level when the path is Wi-Fi). Without any change, the previous snapshot is CONFIRMED: new time, same content
# (plus parts related to the clock, remade by `completeaza`), so the tick takes it as fresh as before. The full
# reading is done at any change, at the latest at REFACERE_S, and at every step when listening is not possible
# (PC, kernel without netlink) or when the user of the thread gives no signals: previous behavior.
REFACERE_S = 30.0
# rtnetlink groups: RTMGRP_LINK, RTMGRP_IPV4_IFADDR, RTMGRP_IPV4_ROUTE, RTMGRP_IPV6_IFADDR, RTMGRP_IPV6_ROUTE
GRUPURI_NETLINK = 0x1 | 0x10 | 0x40 | 0x100 | 0x400


class AscultareNetlink(object):
	"""Network changes announced by the kernel (rtnetlink), read without blocking. changed() -> True if something
	came since the last query (or messages were lost: kernel filled the queue); available -> False when listening is
	not possible (no AF_NETLINK, socket refused, an unknown read error): then the user reads everything, as
	before."""

	def __init__(self, grupuri=GRUPURI_NETLINK):
		self.s = None
		self.mesaje = 0
		try:
			import socket
			familie = getattr(socket, "AF_NETLINK", None)
			if familie is None:
				return
			s = socket.socket(familie, socket.SOCK_RAW, 0)     # 0 = NETLINK_ROUTE
			try:
				s.setblocking(False)
				s.bind((0, grupuri))
			except Exception:
				s.close()
				raise
			self.s = s
		except Exception as e:
			_jurnal("ascultarea schimbarilor retelei nu merge (%r): citirea intreaga la fiecare pas, ca inainte" % (e,))
			self.s = None

	@property
	def disponibila(self):
		return self.s is not None

	def schimbat(self):
		s = self.s
		if s is None:
			return True
		venit = False
		while True:
			try:
				b = s.recv(65536)
			except (BlockingIOError, InterruptedError):
				break
			except OSError as e:
				if getattr(e, "errno", None) == errno.ENOBUFS:     # lost messages, so something changed
					venit = True
					continue
				_jurnal("ascultarea schimbarilor retelei s-a oprit (%r): citirea intreaga la fiecare pas" % (e,))
				self.inchide()
				return True
			if not b:
				break
			venit = True
			self.mesaje += 1
		return venit

	def inchide(self):
		s, self.s = self.s, None
		if s is not None:
			try:
				s.close()
			except Exception:
				pass


def cheie_fisier(cale):
	"""What changes when a file is written: (change time in ns, size, inode), or None without file."""
	try:
		st = os.stat(cale)
	except OSError:
		return None
	return (getattr(st, "st_mtime_ns", st.st_mtime), st.st_size, st.st_ino)


class CitireFir(object):
	"""function() run on a thread every `perioada` seconds; last() -> its result if it is newer than `proaspat` seconds,
	otherwise None. The snapshot is published all at once (a new tuple), so the enigma2 thread takes it without a lock
	and without waiting. Also used by Components/HdsComutareRetea.py.
	PRF0212D: with `semne` (function(previous full result) -> a comparable, cheap value), the thread reads everything
	only when the kernel announces a network change, when signals change or at REFACERE_S; otherwise it confirms
	the snapshot. `complete(full result)` -> published snapshot (parts related to the clock), at every step."""

	def __init__(self, functie, nume, perioada=PERIOADA_CITIRE_S, proaspat=PROASPAT_S, ceas=None, semne=None,
			completeaza=None, ascultare=None, refacere=REFACERE_S):
		self.functie = functie
		self.nume = nume
		self.perioada = perioada
		self.proaspat = proaspat
		self.ceas = ceas or time.monotonic
		# (monotonic confirmation time, result, monotonic time when the full content read started)
		self.fotografie = None
		self.citiri = 0             # integer readings
		self.confirmari = 0         # steps without any change (without full read)
		self.erori = 0
		self.durata_max = 0.0       # longest read (for measurements)
		self.semne = semne
		self.completeaza = completeaza
		self.ascultare = ascultare  # None: done by start() when there are signs (on receiver); in tests a fake one
		self.refacere = refacere
		self._rez_intreg = None
		self._semne_vechi = None
		self._cere_intreaga = False
		self._oprit = threading.Event()
		self._fir = None

	def porneste(self):
		if self._fir is None:
			# listening opens BEFORE the first full read: a change during it is seen at the next step
			if self.semne is not None and self.ascultare is None:
				self.ascultare = AscultareNetlink()
			self._fir = threading.Thread(target=self._bucla, name=self.nume)
			self._fir.daemon = True
			self._fir.start()
		return self

	def opreste(self):
		self._oprit.set()

	def citeste_o_data(self, semne=None):
		t0 = self.ceas()
		try:
			intreg = self.functie()
			rez = self.completeaza(intreg) if self.completeaza is not None else intreg
		except Exception as e:
			self.erori += 1
			if self.erori <= 3:
				_jurnal("citirea pe fir (%s): %r" % (self.nume, e))
			# PRF0212D: kernel announcement is already consumed; the next step reads everything again (old snapshot is not
			# confirmed, so it expires after PROASPAT_S and the tick reads on the spot, as before)
			self._cere_intreaga = True
			return False
		self.citiri += 1
		self._rez_intreg = intreg
		self._semne_vechi = semne
		self.fotografie = (t0, rez, t0)
		self.durata_max = max(self.durata_max, self.ceas() - t0)
		return True

	def pas(self):
		"""A thread step: full read or snapshot confirmation (see PRF0212D above)."""
		a = self.ascultare
		if self.semne is None or a is None or not a.disponibila:
			self.citeste_o_data()
			return
		t0 = self.ceas()
		schimbat = a.schimbat()     # queue emptied first: a change during the read below remains for the next step
		f = self.fotografie
		try:
			# with previous full result (None at first read): signs that do not depend on it match from the
			# first step; those that depend (Wi-Fi level on route card) still require at most one full read
			# after each card change
			semne = self.semne(self._rez_intreg)
		except Exception:
			f = None                # signs cannot be taken: full read
			semne = None
		if (f is None or schimbat or self._cere_intreaga or semne != self._semne_vechi or not a.disponibila
				or not 0.0 <= t0 - f[2] < self.refacere):
			self._cere_intreaga = False
			self.citeste_o_data(semne)
			return
		try:
			rez = self.completeaza(self._rez_intreg) if self.completeaza is not None else f[1]
		except Exception:
			self.citeste_o_data(semne)
			return
		self.confirmari += 1
		self.fotografie = (t0, rez, f[2])

	def _bucla(self):
		while not self._oprit.is_set():
			self.pas()
			self._oprit.wait(self.perioada)

	def ultima(self, acum=None, dupa=None):
		"""Fresh photo, or None; with `dupa` (monotonic time), only one whose CONTENT started being read after that time
		(e.g., after steps of switching to another network changed the routes: an older one would show the previous routes,
		even if confirmed after); then the next step of the thread reads everything."""
		f = self.fotografie
		if f is None:
			return None
		if dupa is not None and f[2] <= dupa:   # at equal clock: unknown, therefore old (f[2] <= f[0] always)
			self._cere_intreaga = True
			return None
		acum = self.ceas() if acum is None else acum
		return f[1] if 0.0 <= acum - f[0] < self.proaspat else None


# ---------------------------------------------------------------- tracker (on the enigma2 thread)

class Urmaritor(object):
	"""State remembered and decision when to verify. tick() is called only on the enigma2 thread; verification runs on
	its own thread (or on the spot, in PC tests: porneste_fir=False)."""

	def __init__(self, citeste=None, verifica_fn=None, interval=None, ceas=None, porneste_fir=True, anunta=None,
			vizibil=None, standby=None, fel_gol=None):
		self.citeste = citeste or legatura
		self.verifica_fn = verifica_fn or verifica
		self.interval = interval or interval_ales
		self.ceas = ceas or time.monotonic
		self.porneste_fir = porneste_fir
		self.anunta = anunta
		self.vizibil = vizibil or pictograma_pe_ecran
		self.standby = standby or in_standby
		self.fel_gol = fel_gol or fel_fizic
		self._zavor = threading.Lock()
		self.pasiv = {"interfata": "", "fel": "", "poarta": "", "ip": "", "fizic": None, "treapta": 0}
		self.cod = None
		self.sursa = ""
		self.semn = None
		self.t_verificare = None
		self.t_tic = None
		self.lucreaza = False
		self.din_nou = False
		self.gen = 0
		self.fel_tinut = ""
		self.ultim_definit = None
		self.pierdere = False
		self.pierdere_anuntata = False
		self.verificari = 0
		self.citire = None          # CitireFir, set by boot() (in the image); None = reading on the spot

	def citire_pasiva(self):
		"""What the tick reads from files: (link, backup type when link has no type, otherwise None). On the reading thread
		(CitireFir) or on the spot."""
		s = self.citeste()
		return s, (None if s.get("fel") else self.fel_gol())

	# ---- state

	def stare(self):
		with self._zavor:
			st = dict(self.pasiv)
			st["cod"] = self.cod
			st["sursa"] = self.sursa
		return st

	def tic(self, acum=None):
		acum = self.ceas() if acum is None else acum
		self.t_tic = acum
		f = self.citire.ultima() if self.citire is not None else None
		if f is not None:
			s, fel_gol = f
		else:
			s, fel_gol = self.citeste(), None
		if s.get("fel"):
			self.fel_tinut = s["fel"]
		else:
			s = dict(s)
			s["fel"] = self.fel_tinut or (fel_gol if fel_gol is not None else self.fel_gol())
		semn = semnatura(s)
		porneste = None
		with self._zavor:
			self.pasiv = s
			schimbat = self.semn is not None and semn != self.semn
			prima = self.semn is None
			self.semn = semn
			if fara_router_pasiv(s):
				# the answer is known without any request; an ongoing verification no longer matters
				self.cod = FARA_ROUTER
				self.sursa = "pasiv"
				self.t_verificare = acum
				self.gen += 1
				self.din_nou = False
			else:
				if schimbat:
					self.din_nou = True
					if self.cod == FARA_ROUTER and self.sursa == "pasiv":
						self.cod = None   # cable plugged back in: "verifying" until the answer arrives
				datorat = prima or self.din_nou or self.t_verificare is None or \
					not 0.0 <= acum - self.t_verificare < self.interval()
				if datorat and not self.lucreaza:
					self.lucreaza = True
					self.din_nou = False
					self.t_verificare = acum
					self.gen += 1
					porneste = (self.gen, dict(s))
		if porneste is not None:
			self.verificari += 1
			if self.porneste_fir:
				fir = threading.Thread(target=self._verifica, args=porneste)
				fir.daemon = True
				try:
					fir.start()
				except (RuntimeError, MemoryError) as e:
					# LOT2212A: no resources for a thread: the last answer stays, the next verification comes at its interval.
					with self._zavor:
						self.lucreaza = False
					_jurnal("verificarea retelei: %r" % (e,))
			else:
				self._verifica(*porneste)
		self._tranzitii()

	def cere_verificare(self):
		"""A new verification at the next tic, before the interval: automatic network switch
		(Components/HdsComutareRetea.py) wants 2-3 consecutive answers after a loss, not one per minute."""
		with self._zavor:
			self.din_nou = True

	def _verifica(self, gen, s):
		try:
			from Components import HdsPazaRetea
			HdsPazaRetea.verifica()
		except ImportError:
			pass
		try:
			cod, sursa = self.verifica_fn(s, self.interval())
		except Exception as e:
			_jurnal("verificarea: %r" % (e,))
			cod, sursa = None, "eroare"
		with self._zavor:
			self.lucreaza = False
			if gen == self.gen and cod is not None:
				self.cod = cod
				self.sursa = sursa

	# ---- on-screen message (only on the enigma2 thread)

	def _tranzitii(self):
		with self._zavor:
			cod = self.cod
			fel = self.pasiv.get("fel") or self.fel_tinut or CABLU
		if cod is None or cod == self.ultim_definit:
			return
		inainte = self.ultim_definit
		self.ultim_definit = cod
		if inainte == OK and cod in (FARA_ROUTER, FARA_INTERNET):
			self.pierdere = True
			self.pierdere_anuntata = False
			if self._se_poate_anunta():
				self.pierdere_anuntata = True
				self._anunta(cod, fel)
		elif cod == OK and self.pierdere:
			anuntata = self.pierdere_anuntata
			self.pierdere = False
			self.pierdere_anuntata = False
			if anuntata and self._se_poate_anunta():
				self._anunta(OK, fel)

	def _se_poate_anunta(self):
		try:
			return not self.vizibil() and not self.standby()
		except Exception:
			return False

	def _anunta(self, cod, fel):
		if self.anunta is None:
			return
		try:
			self.anunta(cod, fel)
		except Exception as e:
			_jurnal("mesajul: %r" % (e,))


_unic = [None]
_ceas = [None]


def urmaritor():
	if _unic[0] is None:
		_unic[0] = Urmaritor()
	return _unic[0]


def stare(acum=None):
	"""State for icon and web: {"code", "type", "step", "interface", "ip", "gateway", "source"}. On enigma2 thread: when the
	module clock hasn't ticked for more than two beats (or hasn't started), tic() is performed now."""
	u = urmaritor()
	acum = u.ceas() if acum is None else acum
	if u.t_tic is None or not 0.0 <= acum - u.t_tic < 2.0 * TIC_MS / 1000.0:
		u.tic(acum)
	return u.stare()


def internet(acum=None):
	"""True / False / None (not yet known). For the receiver page in the second bar and the front display."""
	cod = stare(acum).get("cod")
	if cod == OK:
		return True
	if cod in (FARA_ROUTER, FARA_INTERNET):
		return False
	return None


def diagnostic(asistenta=False):
	"""Memory-only text shared by information, assistance and web. assistance=True (screen and assistance web page, PZR0512A):
	without video route guard, which the user has no use for (TODO 05.12 08:36, AS462/AS439); the team sees it in op info
	(HdsPazaRetea.pentru_echipa), and Information and the network page show it as before."""
	from Components import HdsDiagnosticHttps, HdsPazaRetea
	texte = (HdsDiagnosticHttps.mesaj(),) if asistenta else (HdsDiagnosticHttps.mesaj(), HdsPazaRetea.mesaj())
	return "\n".join(t for t in texte if t)


def porneste(session=None):
	"""From mytest.py, after session start: TIC_MS clock on enigma2 thread and message window."""
	u = urmaritor()
	if session is not None:
		def anunta(cod, fel):
			from Screens import HdsAnuntRetea
			HdsAnuntRetea.arata(session, text_mesaj(cod, fel), cheie_pictograma({"cod": cod, "fel": fel, "treapta": 4}))
		u.anunta = anunta
	if u.citire is None:
		u.citire = CitireFir(u.citire_pasiva, "HdsStareRetea-citire", semne=semne_citire).porneste()
	if _ceas[0] is None:
		from enigma import eTimer
		t = eTimer()
		t.callback.append(u.tic)
		_ceas[0] = t
	_ceas[0].start(TIC_MS, False)
	u.tic()
