# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsComutareRetea.py: automatic switch to another network when the internet is lost, and back (from 0.4.4).
#
# PATHS: cable (a wireless card with rows in /etc/network/interfaces) and saved Wi-Fi networks (blocks with names from
# /etc/wpa_supplicant.conf, on a Wi-Fi card with wpa-conf rows in /etc/network/interfaces), in the chosen order: "Cable,
# then Wi-Fi" (factory default) or "Wi-Fi, then cable"; Wi-Fi networks among themselves in the order from the file.
# With a single path (e.g., only cable) nothing is done. The setting is ENABLED by default (config.usage.hds_retea_comutare).
#
# WHEN: internet is checked by Components/HdsStareRetea.py (same answers as the icon in the bar). After the first bad
# response, a new check is requested at REVERIFICARE_S, not at one minute; after PRAG_TRECERE bad responses in a row,
# the receiver tries the other paths one by one: starts it (if it was off), waits for an address, checks the internet
# THROUGH IT (DNS query linked to the card, SO_BINDTODEVICE) and only if it works does it stay on it. Without any good
# path, everything remains as it was and it tries again after PAUZA_DUPA_ESEC_S.
# BACK: while it stays on another path, the preferred path is checked at the internet check interval, also through it
# (cable and Wi-Fi can be on at the same time); after PRAG_INAPOI good responses in a row, the receiver returns. Two
# Wi-Fi networks on the same card cannot be checked at once: at PAUZA_WIFI_INAPOI_S the receiver tries the preferred
# one (if it hears it) and, if it does not work, it
# returns to the current one. NO: during an update (HdsActualizari, opkg), a recording from a network source, and
# (for returning) a network channel watched on TV: the switch is postponed until it finishes.
#
# HOW: explicit routes, without network restart. The default route of the abandoned path moves to METRICA_REZERVA
# (remains, so it can be checked), the new path puts its route (DHCP: udhcpc renewed; static: gateway from
# interfaces). Back: old route at its metric, card started by us stops. Two Wi-Fi networks: wpa_cli select_network,
# then new address via udhcpc (release + request). Settings files do NOT change: after a reboot the receiver
# starts on its usual path and starts over.
#
# ADDRESS: on the cable that still works (router without internet) the address remains. When the cable is unplugged and its card
# has an address written by the user (static in interfaces), that address is also put on the Wi-Fi card (if it is in the same
# network), and the default route via Wi-Fi leaves from it: the receiver responds to the same address on Wi-Fi too
# (muta_adresa_fixa); upon return it is taken from Wi-Fi. Otherwise, the receiver has the address received on Wi-Fi. Announced:
# message on TV (address), name hdsatelit.local (avahi publishes it again with the default route address: /etc/init.d/hds-nume-local),
# /network page (switch card).
#
# KERNEL (pregateste_nucleul, at boot): routes of a disconnected card (cable unplugged) are no longer used
# (ignore_routes_with_linkdown), otherwise the route via the unplugged cable wins and nothing goes out on Wi-Fi; each card
# responds to ARP only for its addresses (arp_ignore = 1, arp_announce = 2), so two cards in the same network do not respond
# in each other's place; the check of the source address of received packets is the wide one (rp_filter = 2): with the strict
# one (1, from sysctl.conf) responses coming on the card that does not have the winning route were dropped, so neither
# the internet check via the other card nor the computer on Wi-Fi received a response.
#
# CABLE UNPLUGGED: when the winning route board is a cable without a connection, the transition starts immediately (without
# the 3 checks). With no saved Wi-Fi network, the TV displays a date explaining why the receiver cannot transition on its own.
#
# THREAD: decisions on the enigma2 thread (tic() at TIC_MS, eTimer from start()); commands (ip, ifup, ifdown, wpa_cli,
# kill) on a separate thread, argument lists only (no shell), with timeout. The file imports nothing from enigma2
# upon loading: PC tests provide a fake system.

import json
import os
import signal
import struct
import subprocess
import sys
import threading
import time

TIC_MS = 3000
PRAG_TRECERE = 3            # bad responses in a row before switching
PRAG_INAPOI = 2             # good checks in a row of the preferred path before reverting
REVERIFICARE_S = 10.0       # after a bad response, the next check
PAUZA_DUPA_ESEC_S = 600.0   # after an attempt without any good path
PAUZA_WIFI_INAPOI_S = 900.0 # two Wi-Fi networks on the same interface: how often the preferred one is tried
PROBA_MINIM_S = 30.0        # how often the preferred path is checked, at most
METRICA_REZERVA = 300
TERMEN_ADRESA_S = 40.0
TERMEN_ASOCIERE_S = 30.0
TERMEN_RUTA_S = 10.0
TERMEN_COMANDA_S = 60
SO_BINDTODEVICE = getattr(__import__("socket"), "SO_BINDTODEVICE", 25)
# udhcpc signals (Linux: USR1 = request address again, USR2 = release address); numbers on ARM/x86 when
# the signal module lacks them (Windows tests)
SEMNAL_CERE = getattr(signal, "SIGUSR1", 10)
SEMNAL_ELIBEREAZA = getattr(signal, "SIGUSR2", 12)

CALE_INTERFACES = "/etc/network/interfaces"
CALE_WPA = "/etc/wpa_supplicant.conf"
CALE_RUTE = "/proc/net/route"
SYS_NET = "/sys/class/net/"
CTRL_WPA = "/var/run/wpa_supplicant"
NUME_LOCAL = "/etc/init.d/hds-nume-local"
STARE_NUME_LOCAL = "/var/run/hds-nume-local.stare"
SERVICIU_NUME_LOCAL = "/usr/bin/hds-nume-local.py"   # new service, from the hdsatelit-nume-local 0.2.0 package
VIRTUALE = ("lo", "tun", "tap", "wg", "ppp", "ipsec", "gre", "sit", "dummy", "docker", "veth", "br-")
CONF_NUCLEU = "/proc/sys/net/ipv4/conf/"
SETARI_NUCLEU = (("ignore_routes_with_linkdown", "1"), ("arp_ignore", "1"), ("arp_announce", "2"), ("rp_filter", "2"))
TERMEN_SINGURA_S = 15.0     # after ifup: how long to wait for the supplicant to connect by itself, before select_network

CABLU = "cablu"
WIFI = "wifi"
NORMAL = "normal"
COMUTAT = "comutat"


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


# UIF6 (AS58, support 927511): last read local name, as (value, monotonic time). Set by readings with factory paths
# (switch reading thread, at 1 s); the interface thread gets it via nume_local_stiut(), without any file reading (otherwise
# it would wait for the Python lock held by another thread: "main thread busy 5.6 s").
_nume_local = [None]
NUME_LOCAL_PROASPAT_S = 30.0


def nume_local_confirmat(*argumente, **numite):
	"""Reading the local name (_nume_local_citit); with factory paths, it also remembers the result for
	nume_local_stiut()."""
	nume = _nume_local_citit(*argumente, **numite)
	if not argumente and not numite:
		_nume_local[0] = (nume, time.monotonic())
	return nume


def nume_local_stiut():
	"""Last read local name. On the interface thread without file reading, no matter how old; on another thread
	(HTTPS worker) read again when older than NUME_LOCAL_PROASPAT_S. Not yet read: read on the spot, once."""
	stiut = _nume_local[0]
	if stiut is not None and (threading.current_thread() is threading.main_thread()
			or 0 <= time.monotonic() - stiut[1] < NUME_LOCAL_PROASPAT_S):
		return stiut[0]
	# Periodic reader publishes the result; even the first display does not wait for the disk.
	if threading.current_thread() is threading.main_thread():
		return ""
	return nume_local_confirmat()


def _nume_local_citit(cale=STARE_NUME_LOCAL, proc="/proc", acum=None, init=NUME_LOCAL,
		serviciu_nou=SERVICIU_NUME_LOCAL):
	"""Name confirmed by avahi, with both processes alive and a recent status.
	Old service (hdsatelit-nume-local package 0.1.0, up to 0.7.3) does not write the status file: with it on the receiver
	(init, without the new service), hdsatelit.local is shown as in 0.7.2. New service (0.2.0, from 0.7.4) writes the status
	while running and deletes it on shutdown: no file means the name is not published (error 1218), so nothing is
	shown. With the file, the strict check below."""
	if not os.path.exists(cale):
		return "hdsatelit.local" if os.path.exists(init) and not os.path.exists(serviciu_nou) else ""
	try:
		stare = json.loads(_citeste_strict(cale, 4096))
		varsta = (time.monotonic() if acum is None else acum) - float(stare["actualizat"])
		if not 0 <= varsta <= 15:
			return ""
		for cheie, start in (("pid", "inceput"), ("publicator", "inceput_publicator")):
			pid = int(stare[cheie])
			if pid <= 1 or not stare[start]:
				return ""
			date = _citeste_strict(os.path.join(proc, str(pid), "stat"), 4096).rsplit(")", 1)[1].split()
			if date[0] in ("Z", "X") or date[19] != stare[start]:
				return ""
		nume = stare["nume"]
		baza = nume[:-6] if nume.endswith(".local") else ""
		# hdsatelit2 from package 0.2.1 (no hyphen, Eduard 14.11.2026); hdsatelit-2 from 0.2.0, until updated
		coada = baza[10:] if baza.startswith("hdsatelit-") else baza[9:] if baza.startswith("hdsatelit") else None
		if baza == "hdsatelit" or (coada and coada.isascii() and coada.isdigit()):
			return nume
	except (OSError, ValueError, OverflowError, KeyError, TypeError, IndexError, AttributeError):
		pass
	return ""


def _citeste_strict(cale, maxim):
	"""PRF0212D: like open(path, encoding="utf-8").read(max) (OSError if file missing, UnicodeDecodeError
	on corrupted bytes), but with os.open/os.read: local name is read at each thread step (three files), and on
	ZGEMMA H8.2H Plus an open() in text mode costs ~0.6-1 ms of CPU, os.read ~0.15 ms. Read files (local name
	status, /proc/<pid>/stat) are ASCII, so max in bytes = max in letters."""
	fd = os.open(cale, os.O_RDONLY | getattr(os, "O_BINARY", 0))
	try:
		parti = []
		n = 0
		while n < maxim:
			b = os.read(fd, maxim - n)
			if not b:
				break
			parti.append(b)
			n += len(b)
	finally:
		os.close(fd)
	return b"".join(parti).decode("utf-8")


def _ipv6DupaRetea():
	"""After ifup: IPv6 disabled is applied again (ifup starts the IPv6 client; Components/HdsIpv6.dupaRetea)."""
	try:
		from Components import HdsIpv6
		HdsIpv6.dupaRetea()
	except Exception as eroare:
		_jurnal("IPv6 dupa ifup: %s" % eroare)


def _jurnal(text):
	print("[HdsComutareRetea] %s" % text)


def _citeste(cale, maxim=262144):
	"""PRF0212A (02.12.2026): os.open/os.read instead of open(); the reading thread does this every second (paths,
	routes, interface link), and on ZGEMMA H8.2H Plus an open() costs ~0.6-1 ms of CPU, os.read ~0.15 ms."""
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


# ---------------------------------------------------------------- settings

def initConfig():
	"""config.usage.hds_retea_comutare (Yes by default) and config.usage.hds_retea_ordine ("cable" by default). Called
	from Components/UsageConfig.py, so that setup.xml rows can be found."""
	from Components.config import config, ConfigYesNo, ConfigSelection
	u = config.usage
	if "hds_retea_comutare" not in u.content.items:
		u.hds_retea_comutare = ConfigYesNo(default=True)
	if "hds_retea_ordine" not in u.content.items:
		u.hds_retea_ordine = ConfigSelection(default=CABLU, choices=[
			(CABLU, _("Cablul, apoi Wi-Fi")),
			(WIFI, _("Wi-Fi, apoi cablul")),
		])
	return u.hds_retea_comutare, u.hds_retea_ordine


def _setare(nume, implicit):
	try:
		m = sys.modules.get("Components.config")
		return getattr(m.config.usage, nume).value
	except Exception:
		return implicit


def pornita():
	return bool(_setare("hds_retea_comutare", True))


def ordinea():
	v = _setare("hds_retea_ordine", CABLU)
	return v if v in (CABLU, WIFI) else CABLU


# ---------------------------------------------------------------- paths (passive, from files)

def stanze(text):
	"""{interface: {"method": "dhcp"/"static"/..., "wpa": bool, "gateway": "a.b.c.d" or ""}} from /etc/network/interfaces."""
	rez = {}
	cur = None
	for rand in text.splitlines():
		t = rand.strip()
		if not t or t.startswith("#"):
			continue
		p = t.split()
		if p[0] == "iface" and len(p) >= 4 and p[2] == "inet":
			cur = rez.setdefault(p[1], {"metoda": p[3], "wpa": False, "poarta": "", "adresa": "", "masca": ""})
			cur["metoda"] = p[3]
			continue
		if p[0] in ("auto", "allow-hotplug", "mapping", "source", "iface"):
			cur = None if p[0] != "iface" else cur
			continue
		if cur is None:
			continue
		if p[0] in ("wpa-conf", "wpa-ssid", "wpa-driver"):
			cur["wpa"] = True
		elif p[0] == "gateway" and len(p) >= 2:
			cur["poarta"] = p[1]
		elif p[0] == "address" and len(p) >= 2:
			cur["adresa"] = p[1].split("/")[0]
			if "/" in p[1]:
				cur["masca"] = p[1].split("/")[1]
		elif p[0] == "netmask" and len(p) >= 2:
			cur["masca"] = p[1]
	return rez


def _ip_num(ip):
	try:
		a = [int(x) for x in ip.split(".")]
	except (AttributeError, ValueError):
		return None
	if len(a) != 4 or any(x < 0 or x > 255 for x in a):
		return None
	return (a[0] << 24) | (a[1] << 16) | (a[2] << 8) | a[3]


def prefix(masca):
	"""Prefix length from "255.255.255.0" or "24"; None when not understood."""
	if masca is None:
		return None
	masca = str(masca).strip()
	if masca.isdigit():
		n = int(masca)
		return n if 0 <= n <= 32 else None
	m = _ip_num(masca)
	if m is None:
		return None
	n = bin(m).count("1")
	return n if m == ((0xFFFFFFFF << (32 - n)) & 0xFFFFFFFF if n else 0) else None


def aceeasi_retea(a, b, lungime):
	x, y = _ip_num(a), _ip_num(b)
	if x is None or y is None or lungime is None:
		return False
	m = (0xFFFFFFFF << (32 - lungime)) & 0xFFFFFFFF if lungime else 0
	return (x & m) == (y & m)


def pregateste_nucleul(radacina=""):
	"""SETARI_NUCLEU on all interfaces (and "all", "default" for those appearing later, e.g., a Wi-Fi stick):
	number of changed values. Only /proc, nothing written to disk: reset at every boot."""
	baza = radacina + CONF_NUCLEU
	try:
		placi = sorted(os.listdir(baza))
	except OSError:
		return 0
	n = 0
	for p in placi:
		if p == "lo":
			continue
		for nume, valoare in SETARI_NUCLEU:
			cale = baza + p + "/" + nume
			try:
				with open(cale, encoding="utf-8") as f:
					if f.read().strip() == valoare:
						continue
				with open(cale, "w", encoding="utf-8") as f:
					f.write(valoare)
				n += 1
			except (IOError, OSError):
				pass
	if n:
		_jurnal("nucleul: %d valori puse (rutele placilor fara legatura sarite, ARP numai pe placa adresei)" % n)
	return n


def _virtuala(nume):
	return not nume or nume.startswith(VIRTUALE)


def _e_wifi(radacina, nume):
	return os.path.exists(radacina + SYS_NET + nume + "/wireless") or os.path.exists(radacina + SYS_NET + nume + "/phy80211")


def cai(radacina="", ordine=None):
	"""Paths, in order of attempt: [{"id", "type", "interface", "ssid" (bytes, for Wi-Fi), "name"}]."""
	from Components import WlanTools
	ordine = ordine or ordinea()
	st = stanze(_citeste(radacina + CALE_INTERFACES))
	try:
		placi = sorted(os.listdir(radacina + SYS_NET))
	except OSError:
		placi = []
	cabluri, wifi = [], []
	conf = None
	# the access point module board (receiver Wi-Fi network, HSP1512A) is not a route to the internet
	ap = _citeste(radacina + "/var/run/hds-retea-wifi/placa", 64).strip()
	for p in placi:
		if _virtuala(p) or p not in st or p == ap:
			continue
		if _e_wifi(radacina, p):
			if not st[p]["wpa"]:
				continue
			if conf is None:
				conf = WlanTools.savedNetworks(_citeste(radacina + CALE_WPA))
			for ssid in conf:
				wifi.append({"id": "wifi:%s:%s" % (p, ssid.hex()), "fel": WIFI, "placa": p, "ssid": ssid,
					"nume": WlanTools.ssidName(ssid)})
		else:
			cabluri.append({"id": "cablu:%s" % p, "fel": CABLU, "placa": p, "ssid": None, "nume": p})
	return cabluri + wifi if ordine == CABLU else wifi + cabluri


def text_cale(c):
	if c is None:
		return ""
	if c["fel"] == WIFI:
		return _("Wi-Fi %s") % c["nume"]
	return _("cablu")


def rute_implicite(radacina=""):
	"""[(interface, gateway, metric)] from /proc/net/route, in kernel order (lowest metric wins)."""
	rez = []
	for rand in _citeste(radacina + CALE_RUTE, 16384).splitlines()[1:]:
		p = rand.split()
		if len(p) < 8 or p[1] != "00000000" or p[7] != "00000000":
			continue
		try:
			steaguri = int(p[3], 16)
			metrica = int(p[6])
			v = int(p[2], 16)
		except ValueError:
			continue
		if not steaguri & 1:
			continue
		poarta = "%d.%d.%d.%d" % (v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF, (v >> 24) & 0xFF) if steaguri & 2 else ""
		rez.append((p[0], poarta, metrica))
	return rez


def ruta_castigatoare(radacina=""):
	r = rute_implicite(radacina)
	if not r:
		return None
	return min(enumerate(r), key=lambda x: (x[1][2], x[0]))[1]


# ---------------------------------------------------------------- guard (update, recording, network channel)

def _ref_din_retea(ref):
	"""A service reference with a network address that is not the receiver's own (127.x, localhost)."""
	t = (ref or "").lower().replace("%3a", ":")
	if "://" not in t:
		return False
	gazda = t.split("://", 1)[1].split("/", 1)[0].split("@")[-1].split(":")[0]
	return gazda not in ("127.0.0.1", "localhost", "0.0.0.0", "") and not gazda.startswith("127.")


def motiv_ocupat(inapoi=False):
	"""Text for which switching is currently deferred, or "": update, recording from a network source, and, when
	reverting, a network channel being watched on TV (reverting would interrupt it)."""
	try:
		a = sys.modules.get("Components.HdsActualizari")
		if a is not None and (a.actualizari.ocupat() or a.opkg_ocupat()):
			return _("se instalează o actualizare")
	except Exception:
		pass
	try:
		t = sys.modules.get("Components.HdsTransmisie")
		if t is not None and any(_ref_din_retea(r) for r in t.inregistrariPornite()):
			return _("se înregistrează un canal din rețea")
	except Exception:
		pass
	if inapoi:
		try:
			import NavigationInstance
			nav = NavigationInstance.instance
			ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
			if ref is not None and _ref_din_retea(ref.toString()):
				return _("pe televizor merge un canal din rețea")
		except Exception:
			pass
	return ""


# ---------------------------------------------------------------- commands (on the work thread)

class Sistem(object):
	"""Commands and files, on the receiver. PC tests provide a fake system with the same methods."""

	def __init__(self, radacina=""):
		self.radacina = radacina

	def ceas(self):
		return time.monotonic()

	def dormi(self, s):
		time.sleep(s)

	def cmd(self, argv, termen=TERMEN_COMANDA_S):
		"""(code, output) of a command given as a list (no shell); 127 when the program is missing."""
		try:
			r = subprocess.run(list(argv), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=termen)
			return r.returncode, r.stdout.decode("utf-8", "replace")
		except FileNotFoundError:
			return 127, ""
		except subprocess.TimeoutExpired:
			return 124, ""
		except OSError as e:
			return 126, str(e)

	def fisier(self, cale):
		return _citeste(self.radacina + cale)

	def exista(self, cale):
		return os.path.exists(self.radacina + cale)

	def rute(self):
		return rute_implicite(self.radacina)

	def semnal(self, pid, sig):
		os.kill(pid, sig)

	def proba_dns(self, placa, server, nume, termen):
		"""HdsStareRetea DNS query, bound to the interface (leaves only via there, regardless of the default route)."""
		import socket
		from Components import HdsStareRetea as S
		ident = struct.unpack(">H", os.urandom(2))[0]
		s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		try:
			s.setsockopt(socket.SOL_SOCKET, SO_BINDTODEVICE, placa.encode("ascii") + b"\0")
			s.settimeout(termen)
			s.connect((server, 53))
			s.send(S.intrebare_dns(nume, ident))
			sfarsit = time.monotonic() + termen
			while True:
				rest = sfarsit - time.monotonic()
				if rest <= 0:
					return False
				s.settimeout(rest)
				potrivit, adrese = S.adrese_a(s.recv(1500), ident)
				if potrivit:
					return any(S.adresa_publica(a) for a in adrese)
		except (OSError, ValueError, struct.error):
			return False
		finally:
			s.close()


class Lucru(object):
	"""Steps of a switch, on the work thread. trece() and inapoi() return a dict with "good" and what was done (so it
	can be undone): routes moved to reserve with their old metric, interface started by us, previous Wi-Fi network."""

	def __init__(self, sistem):
		self.s = sistem

	# ---- readings
	def adresa(self, placa):
		return self.adresa_si_prefix(placa)[0]

	def adresa_si_prefix(self, placa):
		"""(first IPv4 address of the interface, prefix length) or ("", None)."""
		cod, iesire = self.s.cmd(("ip", "-4", "-o", "addr", "show", "dev", placa), 10)
		if cod != 0:
			return "", None
		for rand in iesire.splitlines():
			p = rand.split()
			if "inet" in p:
				i = p.index("inet")
				if i + 1 < len(p):
					a = p[i + 1].split("/")
					return a[0], (prefix(a[1]) if len(a) > 1 else 32)
		return "", None

	def legatura(self, placa):
		"""True / False after /sys/class/net/<interface>/carrier; None when the interface is down (file cannot be read)."""
		t = self.s.fisier(SYS_NET + placa + "/carrier").strip()
		return True if t == "1" else (False if t == "0" else None)

	def cablu_bagat(self, placa):
		"""Is the cable plugged in? On a down interface, the link is found only by starting it (ip link set up) for a few seconds; if there
		is no cable, the interface stops again."""
		v = self.legatura(placa)
		if v is not None:
			return v
		self.s.cmd(("ip", "link", "set", placa, "up"), 10)
		v = self.asteapta(lambda: self.legatura(placa), 4.0)
		if not v:
			self.s.cmd(("ip", "link", "set", placa, "down"), 10)
		return bool(v)

	def rute_placa(self, placa):
		return [(p, g, m) for p, g, m in self.s.rute() if p == placa]

	def ruta_buna(self, placa):
		"""The interface has a default route that is not in reserve."""
		return [r for r in self.rute_placa(placa) if r[2] != METRICA_REZERVA]

	def wpa(self, placa, *argumente):
		return self.s.cmd(("wpa_cli", "-p", CTRL_WPA, "-i", placa) + tuple(argumente), 15)

	def ssid_acum(self, placa):
		from Components import WlanTools
		cod, iesire = self.wpa(placa, "status")
		st = WlanTools.parseStatus(iesire) if cod == 0 else {}
		if st.get("wpa_state") == "COMPLETED" and st.get("ssid"):
			return WlanTools.decodeSsid(st["ssid"])
		return None

	def id_retea(self, placa, ssid):
		"""Network number in the supplicant (wpa_cli list_networks) by name, or None."""
		from Components import WlanTools
		cod, iesire = self.wpa(placa, "list_networks")
		if cod != 0:
			return None
		for rand in iesire.splitlines()[1:]:
			p = rand.split("\t")
			if len(p) >= 2 and p[0].strip().isdigit() and WlanTools.decodeSsid(p[1]) == ssid:
				return p[0].strip()
		return None

	def internet_prin(self, placa, incercari=2):
		from Components import HdsStareRetea as S
		for _k in range(incercari):
			for server, nume in S.REZOLVOARE_PUBLICE:
				if self.s.proba_dns(placa, server, nume, S.TERMEN_DNS_S):
					return True
		return False

	def asteapta(self, conditie, termen, pas=1.0):
		sfarsit = self.s.ceas() + termen
		while True:
			v = conditie()
			if v or self.s.ceas() >= sfarsit:
				return v
			self.s.dormi(pas)

	def se_aude(self, placa, ssid):
		"""The `ssid` network appears in the supplicant scan with a usable signal (at least -80 dBm)."""
		from Components import WlanTools
		self.wpa(placa, "scan")
		self.s.dormi(4.0)
		cod, iesire = self.wpa(placa, "scan_results")
		if cod != 0:
			return False
		for rand in iesire.splitlines()[1:]:
			p = rand.split("\t", 4)
			if len(p) == 5 and WlanTools.decodeSsid(p[4]) == ssid:
				try:
					v = int(p[2])
				except ValueError:
					continue
				if v >= -80 or v > 0:
					return True
		return False

	# ---- changes
	def muta_ruta(self, placa, poarta, din_metrica, in_metrica):
		if not poarta or din_metrica == in_metrica:
			return
		self.s.cmd(("ip", "route", "replace", "default", "via", poarta, "dev", placa, "metric", str(in_metrica)), 10)
		self.s.cmd(("ip", "route", "del", "default", "via", poarta, "dev", placa, "metric", str(din_metrica)), 10)

	def reinnoieste_dhcp(self, placa, elibereaza=False):
		"""udhcpc of the interface (started by ifup, /var/run/udhcpc.<interface>.pid): release (USR2) and request (USR1)."""
		try:
			pid = int(self.s.fisier("/var/run/udhcpc.%s.pid" % placa).strip())
		except ValueError:
			return False
		try:
			if elibereaza:
				self.s.semnal(pid, SEMNAL_ELIBEREAZA)
				self.s.dormi(1.0)
			self.s.semnal(pid, SEMNAL_CERE)
			return True
		except OSError:
			return False

	def pune_ruta(self, placa, poarta_statica=""):
		"""Default route of the interface, which should win: a route left in reserve is brought to 0; otherwise DHCP sets it
		(udhcpc renewed) or, for a fixed address, the gateway from interfaces. True if the interface has a route that is not in reserve."""
		if self.ruta_buna(placa):
			return True
		for p, g, m in self.rute_placa(placa):
			self.muta_ruta(p, g, m, 0)
		if self.ruta_buna(placa):
			return True
		if poarta_statica:
			self.s.cmd(("ip", "route", "replace", "default", "via", poarta_statica, "dev", placa, "metric", "0"), 10)
		else:
			self.reinnoieste_dhcp(placa)
		if self.asteapta(lambda: self.ruta_buna(placa), TERMEN_RUTA_S):
			return True
		# old udhcpc script (busybox-udhcpc without our recipe) sets the route without "dev": the kernel moves it to another interface (cable
		# unplugged). Then the route via the new interface is set here, with the gateway from its network (taken from current routes)
		ip, lungime = self.adresa_si_prefix(placa)
		for _p, g, _m in self.s.rute():
			if g and ip and aceeasi_retea(g, ip, lungime):
				self.s.cmd(("ip", "route", "replace", "default", "via", g, "dev", placa, "metric", "0"), 10)
				return bool(self.ruta_buna(placa))
		return False

	def nume_local(self):
		"""hdsatelit.local with current address (script changes nothing when the address is the same)."""
		if self.s.exista(NUME_LOCAL):
			self.s.cmd((NUME_LOCAL, "start"), 20)

	def alege_wifi(self, placa, ssid):
		"""Supplicant switches to the saved `ssid` network (select_network; then all networks started again,
		so the supplicant can use them as usual); True when associated."""
		n = self.id_retea(placa, ssid)
		if n is None:
			return False
		self.wpa(placa, "select_network", n)
		bun = self.asteapta(lambda: self.ssid_acum(placa) == ssid, TERMEN_ASOCIERE_S)
		self.wpa(placa, "enable_network", "all")
		return bool(bun)

	def muta_adresa_fixa(self, cablu, placa):
		"""The unplugged cable had a manually assigned address: same address also on the Wi-Fi interface (second address, next to
		the one received there), and the default route via Wi-Fi starts from it. Only when the address is in the Wi-Fi network.
		Returns what was done (for reverting) or None."""
		st = stanze(self.s.fisier(CALE_INTERFACES)).get(cablu, {})
		fixa = st.get("adresa", "")
		if st.get("metoda") != "static" or _ip_num(fixa) is None:
			return None
		ip_wifi, lungime = self.adresa_si_prefix(placa)
		if not ip_wifi or ip_wifi == fixa or not aceeasi_retea(fixa, ip_wifi, lungime):
			return None
		rute = self.ruta_buna(placa)
		if not rute or not rute[0][1]:
			return None
		_p, poarta, metrica = rute[0]
		cod, iesire = self.s.cmd(("ip", "addr", "add", "%s/%d" % (fixa, lungime), "dev", placa), 10)
		if cod != 0 and "exists" not in iesire:
			_jurnal("adresa fixa pe %s: %s" % (placa, iesire.strip()[:120]))
			return None
		self.s.cmd(("ip", "route", "replace", "default", "via", poarta, "dev", placa, "metric", str(metrica),
			"src", fixa), 10)
		_jurnal("adresa fixa %s pusa si pe %s" % (fixa, placa))
		return {"adresa": fixa, "prefix": lungime, "placa": placa, "poarta": poarta, "metrica": metrica}

	def ia_adresa_fixa(self, f):
		"""Undoes muta_adresa_fixa: default route via Wi-Fi without fixed address (first, otherwise the kernel deletes it along with the
		address), then the address removed from the Wi-Fi interface."""
		if not f:
			return
		if self.rute_placa(f["placa"]):
			self.s.cmd(("ip", "route", "replace", "default", "via", f["poarta"], "dev", f["placa"], "metric",
				str(f["metrica"])), 10)
		self.s.cmd(("ip", "addr", "del", "%s/%d" % (f["adresa"], f["prefix"]), "dev", f["placa"]), 10)

	def trece(self, din, spre, poarta_statica=""):
		"""From path `din` (or None) to path `spre`; on failure everything remains as before.
		{"good", "pornita_de_noi", "moved": [(board, gate, old metric)], "ssid_vechi", "address", "adresa_fixa",
		"reason" (on failure: the step that didn't work, for log, /network and the message on the TV)}."""
		rez = {"bun": False, "pornita_de_noi": False, "mutate": [], "ssid_vechi": None, "adresa": "",
			"adresa_fixa": None, "motiv": ""}
		placa = spre["placa"]
		if din is None or din["placa"] != placa:
			if not self.adresa(placa):
				if spre["fel"] == CABLU and not self.cablu_bagat(placa):
					rez["motiv"] = _("cablul nu e bagat")
					return rez
				cod, iesire = self.s.cmd(("ifup", placa), TERMEN_COMANDA_S)
				rez["pornita_de_noi"] = True
				if cod != 0:
					_jurnal("ifup %s: cod %d %s" % (placa, cod, iesire.strip()[-160:]))
				_ipv6DupaRetea()
				if spre["fel"] == WIFI:
					# supplicant started by ifup connects by itself to a saved network; select_network only if it didn't
					# connect to the requested one
					self.asteapta(lambda: self.ssid_acum(placa) is not None, TERMEN_SINGURA_S)
			if spre["fel"] == WIFI and self.ssid_acum(placa) != spre["ssid"]:
				rez["ssid_vechi"] = self.ssid_acum(placa)
				if not self.alege_wifi(placa, spre["ssid"]):
					rez["motiv"] = _("placa Wi-Fi nu s-a legat la rețeaua %s") % spre["nume"]
					return self._esec(din, spre, rez)
				self.reinnoieste_dhcp(placa, elibereaza=True)
			if not self.asteapta(lambda: self.adresa(placa), TERMEN_ADRESA_S):
				rez["motiv"] = _("routerul nu a dat o adresă IP")
				return self._esec(din, spre, rez)
			# routes of the old path to reserve: remain, so it can be verified, but no longer win
			if din is not None:
				for p, g, m in self.ruta_buna(din["placa"]):
					if g:
						self.muta_ruta(p, g, m, METRICA_REZERVA)
						rez["mutate"].append((p, g, m))
			if not self.pune_ruta(placa, poarta_statica):
				rez["motiv"] = _("routerul nu a dat o rută spre internet")
				return self._esec(din, spre, rez)
		else:
			# two Wi-Fi networks on the same interface
			rez["ssid_vechi"] = self.ssid_acum(placa)
			if not self.alege_wifi(placa, spre["ssid"]):
				rez["motiv"] = _("placa Wi-Fi nu s-a legat la rețeaua %s") % spre["nume"]
				return self._esec(din, spre, rez)
			self.reinnoieste_dhcp(placa, elibereaza=True)
			if not self.asteapta(lambda: self.adresa(placa) and self.ruta_buna(placa), TERMEN_ADRESA_S):
				rez["motiv"] = _("routerul nu a dat o adresă IP")
				return self._esec(din, spre, rez)
		if not self.internet_prin(placa):
			rez["motiv"] = _("nici pe acolo nu merge internetul")
			return self._esec(din, spre, rez)
		rez["bun"] = True
		rez["adresa"] = self.adresa(placa)
		if spre["fel"] == WIFI and din is not None and din["fel"] == CABLU and self.legatura(din["placa"]) is False:
			rez["adresa_fixa"] = self.muta_adresa_fixa(din["placa"], placa)
			if rez["adresa_fixa"]:
				rez["adresa"] = rez["adresa_fixa"]["adresa"]
		self.nume_local()
		return rez

	def _esec(self, din, spre, rez):
		self.inapoi(din, spre, rez)
		rez["bun"] = False
		return rez

	def inapoi(self, preferata, spre, facut):
		"""Undo the switch from `preferata` to `spre` (done = what switch returned): routes back to their metric, newly
		started interface stopped, previously chosen Wi-Fi network re-selected."""
		facut = facut or {}
		self.ia_adresa_fixa(facut.get("adresa_fixa"))
		for p, g, m in facut.get("mutate", []):
			self.muta_ruta(p, g, METRICA_REZERVA, m)
		if facut.get("pornita_de_noi") and (preferata is None or preferata["placa"] != spre["placa"]):
			self.s.cmd(("ifdown", spre["placa"]), TERMEN_COMANDA_S)
		elif facut.get("ssid_vechi") and self.ssid_acum(spre["placa"]) != facut["ssid_vechi"]:
			if self.alege_wifi(spre["placa"], facut["ssid_vechi"]):
				self.reinnoieste_dhcp(spre["placa"], elibereaza=True)
		self.nume_local()
		return {"bun": True, "adresa": self.adresa(preferata["placa"]) if preferata is not None else ""}


# ---------------------------------------------------------------- decisions (on thread enigma2)

class Comutator(object):
	"""Switch status and decisions. tic() only on the enigma2 thread; steps (Work) on their own thread, or immediately in
	tests (porneste_fir=False). All switches start from the normal state (NORMAL): from SWITCHED it first returns to the
	preferred path, so what needs to be undone is always a single switch."""

	def __init__(self, urmaritor=None, sistem=None, ceas=None, porneste_fir=True, anunta=None, cai_fn=None,
			ocupat=None, pornita_fn=None, interval=None):
		self._urmaritor = urmaritor
		self.sistem = sistem or Sistem()
		self.lucru = Lucru(self.sistem)
		self.ceas = ceas or time.monotonic
		self.porneste_fir = porneste_fir
		self.anunta = anunta
		self.anunta_rau = None      # message of a switch that didn't work (text, path); porneste() sets it
		self.cai_fn = cai_fn or (lambda: cai(self.sistem.radacina))
		self._cai_implicit = cai_fn is None
		self.ocupat = ocupat or motiv_ocupat
		self.pornita_fn = pornita_fn or pornita
		self.interval = interval
		self._zavor = threading.Lock()
		self.mod = NORMAL
		self.preferata = None       # abandoned path (reverts to it)
		self.activa = None          # path switched to
		self.facut = None           # what the switch did (to be undone upon reverting)
		self.rele = 0
		self.bune_pref = 0
		self.ultim_gen = None
		self.t_cerere = None
		self.pauza_pana = None
		self.lucreaza = False
		self.rezultat = None
		self.t_proba = None
		self.t_wifi_inapoi = None
		self.amanat = ""
		self.ultimul = ""
		self.t_ultimul = None
		self.adresa = ""
		self.treceri = 0
		self.intoarceri = 0
		self.anuntat_pierderea = False  # failure message / "no saved Wi-Fi network": once per 0.7.7 (UIF)
		# loss: tic readings (paths, routes, interface link) on one thread, as in Components/HdsStareRetea.py
		# (CitireFir, why): set by citeste_pe_fir() from start(); None = immediately, as before (PC tests)
		self.citire = None
		self._ordine = ordinea()    # order of paths (setting), read on the enigma2 thread and given to the reading thread
		self._f = None              # snapshot used by the current tic (None = on-the-spot readings)
		# monotonic time when the last step on the work thread finished (routes, addresses, Wi-Fi changed): a snapshot
		# started before is no longer used
		self._t_lucru_gata = None

	def citeste_pe_fir(self):
		if self.citire is None:
			from Components import HdsStareRetea
			# PRF0212D: full reading only on a change (kernel announcement, settings files, order), otherwise the
			# previous snapshot confirmed, with the local name read again (clock-related: its avahi status)
			self.citire = HdsStareRetea.CitireFir(self.fotografie_retea, "HdsComutareRetea-citire",
				semne=self.semne_citire, completeaza=self.cu_nume_local).porneste()
		return self.citire

	def fotografie(self):
		"""On the reading thread: everything the tic reads from files, with the order given by the enigma2 thread (paths given from outside,
		cai_fn, in tests, are requested as such)."""
		return self.cu_nume_local(self.fotografie_retea())

	def fotografie_retea(self):
		"""snapshot() without local name: only what changes with the network (interfaces, routes, link) or
		with settings files (paths)."""
		lista = cai(self.sistem.radacina, self._ordine) if self._cai_implicit else self.cai_fn()
		rute = self.sistem.rute()
		placi = set(c["placa"] for c in lista) | set(x[0] for x in rute)
		return {"cai": lista, "rute": rute, "legatura": dict((p, self.lucru.legatura(p)) for p in placi),
			"are_wifi": self._are_wifi()}

	@staticmethod
	def cu_nume_local(f):
		d = dict(f)
		d["nume_local"] = nume_local_confirmat()
		return d

	def semne_citire(self, _rez=None):
		"""PRF0212D: what changes paths without any kernel announcement: chosen order and settings files (interfaces,
		wpa_supplicant.conf). Paths given from outside (tests) are requested at each step: None does not match a tuple."""
		if not self._cai_implicit:
			return object()
		from Components import HdsStareRetea
		r = self.sistem.radacina
		return (self._ordine, HdsStareRetea.cheie_fisier(r + CALE_INTERFACES), HdsStareRetea.cheie_fisier(r + CALE_WPA))

	def _cai(self):
		return self._f["cai"] if self._f is not None else self.cai_fn()

	def _rute(self):
		return self._f["rute"] if self._f is not None else self.sistem.rute()

	def _legatura(self, placa):
		if self._f is not None and placa in self._f["legatura"]:
			return self._f["legatura"][placa]
		return self.lucru.legatura(placa)

	def urmaritor(self):
		if self._urmaritor is None:
			from Components import HdsStareRetea
			self._urmaritor = HdsStareRetea.urmaritor()
		return self._urmaritor

	def _interval(self):
		if self.interval is not None:
			return self.interval()
		try:
			from Components import HdsStareRetea
			return HdsStareRetea.interval_ales()
		except Exception:
			return 60

	# ---- status for web and TV
	def stare(self):
		try:
			lista = self.cai_fn()
		except Exception:
			lista = []
		return {"pornita": bool(self.pornita_fn()), "mod": self.mod,
			"cai": [{"id": c["id"], "fel": c["fel"], "placa": c["placa"], "nume": text_cale(c)} for c in lista],
			"activa": text_cale(self.activa), "preferata": text_cale(self.preferata), "adresa": self.adresa,
			"lucreaza": self.lucreaza, "amanat": self.amanat, "ultimul": self.ultimul, "t_ultimul": self.t_ultimul,
			"fara_alternative": len(lista) < 2, "nume_local": nume_local_stiut()}

	# ---- on thread enigma2
	def tic(self, acum=None):
		acum = self.ceas() if acum is None else acum
		if self.citire is not None:
			self._ordine = ordinea()
			self._f = self.citire.ultima(dupa=self._t_lucru_gata)
		self._primeste(acum)
		if self.lucreaza:
			return
		if not self.pornita_fn():
			self.rele = 0
			if self.mod == COMUTAT:
				self._porneste(acum, "inapoi", self._lucru_inapoi)
			return
		try:
			lista = self._cai()
		except Exception as e:
			_jurnal("caile: %r" % (e,))
			lista = []
		self._esantion(acum)
		if self.mod == NORMAL:
			scos = self._cablu_scos(lista)
			if scos:
				# unplugged cable is a sure response: switching starts now, without the 3 checks
				self.rele = max(self.rele, PRAG_TRECERE)
			if len(lista) >= 2 and self.rele >= PRAG_TRECERE and self._se_poate(acum, False):
				self.rele = 0
				self._porneste(acum, "trece", self._lucru_trece, lista)
			elif len(lista) < 2 and scos and not self.anuntat_pierderea and (
					self._f["are_wifi"] if self._f is not None else self._are_wifi()):
				self.anuntat_pierderea = True
				self._noteaza(_("Receptorul nu poate trece singur pe Wi-Fi: nu e nicio rețea Wi-Fi salvată și pornită. "
					"Conectează receptorul o dată la Wi-Fi (Rețea și internet), apoi trecerea se face singură."),
					None, rau=True)
			return
		# on another path (SWITCHED)
		if self.rele >= PRAG_TRECERE and self._se_poate(acum, False):
			# and the current path has lost internet: back to preferred, then the others (excluding the current one)
			self.rele = 0
			self._porneste(acum, "inapoi_si_trece", self._lucru_inapoi_si_trece, lista)
			return
		self._reafirma(acum)
		if self.lucreaza or self.preferata is None or self.activa is None:
			return
		if self.facut and self.facut.get("adresa_fixa") and self.preferata["fel"] == CABLU and \
				self._legatura(self.preferata["placa"]) is True:
			# cable plugged back in: fixed address remains only on cable (otherwise two interfaces respond to it until reverting)
			self._porneste(acum, "ia_adresa", self._lucru_ia_adresa)
			return
		if self.preferata["placa"] != self.activa["placa"]:
			pas = max(PROBA_MINIM_S, float(self._interval()))
			if self.t_proba is None or acum - self.t_proba >= pas:
				self.t_proba = acum
				if self.preferata["fel"] == CABLU and not self._legatura(self.preferata["placa"]):
					self.bune_pref = 0
					return
				self._porneste(acum, "proba", self._lucru_proba)
		elif self.t_wifi_inapoi is None or acum - self.t_wifi_inapoi >= PAUZA_WIFI_INAPOI_S:
			if self._se_poate(acum, True, pauza=False):
				self.t_wifi_inapoi = acum
				self._porneste(acum, "incearca_inapoi", self._lucru_incearca_inapoi)

	def _cablu_scos(self, lista):
		"""The winning route interface is a cable without link (unplugged from receiver or router)."""
		try:
			r = self._rute()
		except Exception:
			return False
		if not r:
			return False
		placa = min(enumerate(r), key=lambda x: (x[1][2], x[0]))[1][0]
		return any(c["placa"] == placa and c["fel"] == CABLU for c in lista) and self._legatura(placa) is False

	def _are_wifi(self):
		try:
			placi = os.listdir(self.sistem.radacina + SYS_NET)
		except OSError:
			return False
		return any(not _virtuala(p) and _e_wifi(self.sistem.radacina, p) for p in placi)

	def _se_poate(self, acum, inapoi, pauza=True):
		if pauza and self.pauza_pana is not None and acum < self.pauza_pana:
			return False
		motiv = self.ocupat(inapoi)
		self.amanat = motiv
		if motiv:
			_jurnal("amanat: %s" % motiv)
		return not motiv

	def _esantion(self, acum):
		u = self.urmaritor()
		try:
			st = u.stare()
			gen = u.gen
			lucreaza = u.lucreaza
		except Exception:
			return
		cod = st.get("cod")
		if cod is None or lucreaza or gen == self.ultim_gen:
			return
		self.ultim_gen = gen
		if cod == "ok":
			self.rele = 0
			self.anuntat_pierderea = False
			return
		self.rele += 1
		if self.rele < PRAG_TRECERE and (self.t_cerere is None or acum - self.t_cerere >= REVERIFICARE_S):
			self.t_cerere = acum
			try:
				u.cere_verificare()
			except Exception:
				pass

	def _reafirma(self, acum):
		"""How long it stays on another interface: if the abandoned path's route wins again (udhcpc renewed it), it moves back to reserve."""
		if self.activa is None or self.preferata is None or self.activa["placa"] == self.preferata["placa"]:
			return
		r = self._rute()
		if not r:
			return
		castiga = min(enumerate(r), key=lambda x: (x[1][2], x[0]))[1]
		if castiga[0] == self.preferata["placa"] and castiga[2] != METRICA_REZERVA:
			self._porneste(acum, "reafirma", self._lucru_reafirma)

	# ---- thread work
	def _porneste(self, acum, fel, functie, *argumente):
		self.lucreaza = True
		pref, activa, facut = self.preferata, self.activa, self.facut

		def merge():
			try:
				rez = functie(pref, activa, facut, *argumente)
			except Exception as e:
				_jurnal("%s: %r" % (fel, e))
				rez = {"bun": False, "eroare": repr(e)}
			with self._zavor:
				self.rezultat = (fel, rez)
				self._t_lucru_gata = time.monotonic()
		if self.porneste_fir:
			fir = threading.Thread(target=merge)
			fir.daemon = True
			fir.start()
		else:
			merge()
			self._primeste(acum)

	def _poarta_statica(self, c):
		st = stanze(self.sistem.fisier(CALE_INTERFACES)).get(c["placa"], {})
		return st.get("poarta", "") if st.get("metoda") == "static" else ""

	def _calea_de_acum(self, lista):
		"""Path the receiver currently exits through: default route interface and, for Wi-Fi, the network it is connected to."""
		r = self.sistem.rute()
		if not r:
			return None
		placa = min(enumerate(r), key=lambda x: (x[1][2], x[0]))[1][0]
		wifi = [c for c in lista if c["placa"] == placa]
		for c in wifi:
			if c["fel"] == CABLU:
				return c
		if wifi:
			ssid = self.lucru.ssid_acum(placa)
			for c in wifi:
				if c["ssid"] == ssid:
					return c
			return wifi[0]
		return None

	def _incearca(self, din, lista, sari=()):
		motive = []
		for c in lista:
			if (din is not None and c["id"] == din["id"]) or c["id"] in sari:
				continue
			rez = self.lucru.trece(din, c, self._poarta_statica(c))
			if rez.get("bun"):
				rez["din"] = din
				rez["spre_cale"] = c
				return rez
			motive.append((c, rez.get("motiv", "")))
			_jurnal("%s: n-a mers (%s)" % (c["id"], rez.get("motiv", "")))
		return {"bun": False, "din": din, "motive": motive}

	def _lucru_trece(self, pref, activa, facut, lista):
		return self._incearca(self._calea_de_acum(lista), lista)

	def _lucru_inapoi(self, pref, activa, facut):
		return self.lucru.inapoi(pref, activa, facut)

	def _lucru_inapoi_si_trece(self, pref, activa, facut, lista):
		"""The current (active) path has also lost internet: first preferred (if it works through it, it stays there), then the
		others, excluding the current one. Without any good path, it stays on preferred (usual state)."""
		r = self.lucru.inapoi(pref, activa, facut)
		if pref is not None and self.lucru.internet_prin(pref["placa"], 1):
			r["inapoi"] = True
			return r
		rez = self._incearca(pref, lista, sari=(activa["id"],) if activa else ())
		rez["inapoi_facut"] = True
		return rez

	def _lucru_ia_adresa(self, pref, activa, facut):
		# without nume_local here: fixed address now responds on cable, where the name already shows; default route is still via
		# Wi-Fi, without fixed address, and the script would have announced the address received on Wi-Fi until the return (17.10:
		# .126 between 09:44:48 and 09:46:04). The return (back) calls it with the route via cable.
		self.lucru.ia_adresa_fixa(facut.get("adresa_fixa"))
		facut["adresa_fixa"] = None
		return {"bun": True}

	def _lucru_proba(self, pref, activa, facut):
		return {"bun": self.lucru.internet_prin(pref["placa"], 1)}

	def _lucru_reafirma(self, pref, activa, facut):
		for p, g, m in self.lucru.ruta_buna(pref["placa"]):
			if g:
				self.lucru.muta_ruta(p, g, m, METRICA_REZERVA)
				if facut is not None and (p, g, m) not in facut.get("mutate", []):
					facut.setdefault("mutate", []).append((p, g, m))
		return {"bun": True}

	def _lucru_incearca_inapoi(self, pref, activa, facut):
		if not self.lucru.se_aude(pref["placa"], pref["ssid"]):
			return {"bun": False, "neauzita": True}
		return self.lucru.trece(activa, pref)

	# ---- results (on thread enigma2)
	def _primeste(self, acum):
		with self._zavor:
			r = self.rezultat
			self.rezultat = None
		if r is None:
			return
		self.lucreaza = False
		# work thread steps may have changed routes: the rest of this tic reads on the spot, not from the snapshot
		# taken at its beginning (subsequent ones take only snapshots started after _t_lucru_gata)
		self._f = None
		fel, rez = r
		if fel in ("trece", "inapoi_si_trece"):
			pref_veche = self.preferata
			if rez.get("inapoi"):
				self._normal(acum, rez, pref_veche)
			elif rez.get("bun"):
				self.mod = COMUTAT
				self.preferata = rez.get("din")
				self.activa = rez["spre_cale"]
				self.facut = rez
				self.adresa = rez.get("adresa", "")
				self.bune_pref = 0
				self.t_proba = acum
				self.t_wifi_inapoi = acum
				self.pauza_pana = None
				self.treceri += 1
				self._noteaza(_("Internetul nu mergea prin %s. Receptorul a trecut pe %s.") %
					(text_cale(rez.get("din")) or _("rețeaua de până acum"), text_cale(self.activa)), self.activa)
			else:
				if rez.get("inapoi_facut"):
					self.mod, self.preferata, self.activa, self.facut = NORMAL, None, None, None
				self.pauza_pana = acum + PAUZA_DUPA_ESEC_S
				motive = [m for m in rez.get("motive", []) if m[1]]
				if motive:
					text = _("Receptorul nu a putut trece pe %s: %s. Încearcă din nou peste 10 minute.") % (
						text_cale(motive[0][0]), motive[0][1])
				else:
					text = _("Internetul nu merge și nicio altă rețea nu are internet acum. Receptorul încearcă din nou peste 10 minute.")
				_jurnal("nicio cale buna; din nou peste %d s" % PAUZA_DUPA_ESEC_S)
				if not self.anuntat_pierderea:
					self.anuntat_pierderea = True
					self._noteaza(text, None, rau=True)
				else:
					self.ultimul = text
					self.t_ultimul = time.time()
		elif fel == "proba":
			self.bune_pref = self.bune_pref + 1 if rez.get("bun") else 0
			if self.bune_pref >= PRAG_INAPOI and self._se_poate(acum, True, pauza=False):
				self._porneste(acum, "inapoi", self._lucru_inapoi)
		elif fel == "inapoi":
			self._normal(acum, rez, self.preferata)
		elif fel == "incearca_inapoi":
			if rez.get("bun"):
				self._normal(acum, rez, self.preferata)

	def _normal(self, acum, rez, pref):
		self.mod, self.preferata, self.activa, self.facut = NORMAL, None, None, None
		self.bune_pref = 0
		self.rele = 0
		self.adresa = rez.get("adresa", "")
		self.intoarceri += 1
		if pref is not None:
			self._noteaza(_("Receptorul s-a întors pe %s: internetul merge din nou acolo.") % text_cale(pref), pref)

	def _noteaza(self, text, cale, rau=False):
		linii = [text]
		if self.adresa and not rau:
			# UIF6: name from the reading thread snapshot; without it (tests, on-the-spot reading) read as before
			f = self._f
			nume = f["nume_local"] if f is not None and "nume_local" in f else nume_local_confirmat()
			if nume:
				linii.append(_("Adresa receptorului: %s (sau %s).") % (self.adresa, nume))
			else:
				linii.append(_("Adresa receptorului: %s.") % self.adresa)
		self.ultimul = " ".join(linii)
		self.t_ultimul = time.time()
		_jurnal(self.ultimul)
		f = self.anunta_rau if rau else self.anunta
		if f is not None:
			try:
				f("\n".join(linii), cale)
			except Exception as e:
				_jurnal("mesajul: %r" % (e,))


_unic = [None]
_ceas = [None]


def comutator():
	if _unic[0] is None:
		_unic[0] = Comutator()
	return _unic[0]


def stare():
	return comutator().stare()


def curata_wpa_la_pornire(cale=CALE_WPA):
	"""The "any open network" block from the old wpa-supplicant package file (WlanTools.isWildcardBlock) is
	removed once, at boot: otherwise the supplicant started by ifup could connect to a neighbor's open network."""
	try:
		from Components import WlanTools
		if not os.path.exists(cale):
			return 0
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			text = f.read()
		curat, scoase = WlanTools.cleanConf(text)
		if scoase and WlanTools.writeConfAtomic(cale, curat):
			_jurnal("%d bloc(uri) scoase sau reparate in %s" % (scoase, cale))
			# supplicant already started by ifup still holds them in memory: forces it to read the file again (on a thread,
			# boot does not wait)
			try:
				placi = [p for p in os.listdir(CTRL_WPA) if not p.startswith(".")]
			except OSError:
				placi = []
			if placi:
				def citeste_din_nou():
					s = Sistem()
					for p in placi:
						s.cmd(("wpa_cli", "-p", CTRL_WPA, "-i", p, "reconfigure"), 10)
				fir = threading.Thread(target=citeste_din_nou)
				fir.daemon = True
				fir.start()
		return scoase
	except Exception as e:
		_jurnal("curatarea fisierului Wi-Fi: %r" % (e,))
		return 0


def porneste(session=None):
	"""From mytest.py, after HdsStareRetea.porneste(session): TIC_MS clock on the enigma2 thread and on-screen message."""
	pregateste_nucleul()
	curata_wpa_la_pornire()
	c = comutator()
	if session is not None:
		def anunta(text, cale, bun=True):
			try:
				from Screens import Standby
				if Standby.inStandby is not None:
					return
			except Exception:
				pass
			from Screens import HdsAnuntRetea
			from Components import HdsStareRetea
			fel = HdsStareRetea.WIFI if cale is not None and cale["fel"] == WIFI else HdsStareRetea.CABLU
			HdsAnuntRetea.arata(session, text, HdsStareRetea.cheie_pictograma({"cod": HdsStareRetea.OK if bun else
				HdsStareRetea.FARA_INTERNET, "fel": fel, "treapta": 4}))
		c.anunta = anunta
		c.anunta_rau = lambda text, cale: anunta(text, cale, False)
	c.citeste_pe_fir()
	if _ceas[0] is None:
		from enigma import eTimer
		t = eTimer()
		t.callback.append(c.tic)
		_ceas[0] = t
	_ceas[0].start(TIC_MS, False)
