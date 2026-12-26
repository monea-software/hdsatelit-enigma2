# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsVpn.py: VPN on receiver. Unified logic for the TV screen (Screens/HdsVpn.py, Settings > Network & Internet
# > VPN) and for the web page /vpn (Plugins/Extensions/HdsWebControl/vpn_web.py).
#
# Providers: HMA (HideMyAss) and any other OpenVPN provider, using the user's .ovpn files and account username/password;
# WireGuard, using the user's .conf file. The HMA server list is generated from imported HMA files (one per server):
# the image does not contain a list (it is not public and changes).
#
# Programs: openvpn (openvpn package, with tun.ko from kernel-module-tun-<kernel>) and wg (wireguard-tools); the kernel
# includes WireGuard. When missing, install() writes /etc/opkg/hdsatelit-extensii.conf (the base HD Satelit extension
# feed: https://stb.hdsatelit.com/extensions/<channel>/<base>/<arch>, without password in the address), then opkg
# update and opkg install. The address does not match the update feed (HdsActualizari._FEED_ADDRESS), so these packages
# are not part of the update plan. When installation fails, the file and its lists are removed (stergeConfExtensii);
# upon interface startup, any file left over from old images is also removed if its feed never responded.
#
# Data: FOLDER (/etc/hdsatelit-vpn, 0700), outside of /etc/enigma2: the settings backup does not include them, so the username,
# password, and keys do not end up in any backup. There: account (username and password, 0600, read by openvpn with --auth-user-pass),
# profiles/ (cleaned copies of files, 0600; private key WireGuard stays only here), profiluri.json (their list, without secrets),
# and setari.json. The username and password are never shown back (the status only indicates if they are saved) and do not
# enter the log: log() passes everything through hide().
#
# User files: OpenVPN against a WHITE list of directives (ALLOWED); those that start programs, open the receiver
# to the network, or read/write files are refused by name (REFUSED), routing and DNS ones are set aside (IGNORED:
# decided by the receiver), unknown ones are refused. Certificates and keys alongside (from the same import,
# only by simple name) are placed in line. WireGuard: PreUp, PostUp, PreDown, and PostDown are refused.
#
# Routing (the 4.4 kernel has no iptables of any kind; it has routing rules): all traffic through VPN
#   with PRIO_SERVER to <VPN server>/32 lookup main (VPN link exits via network card) PRIO_CASA
#   lookup main suppress_prefixlength 0 (home network always stays on the network card) PRIO_TOT lookup
#   TABLE (the rest through VPN) and in TABLE the default route via the
# VPN interface and, with total kill-switch, "unreachable default" (higher metric): when the VPN drops, nothing goes
# to the internet except the link to the server. "Selected" mode replaces PRIO_TOT with a rule "to <ip>/32 lookup
# TABLE" for IPTV hosts in bouquets and user-defined addresses. IPv6 has no rules in this kernel: with all traffic through
# VPN, the IPv6 internet stops (unreachable 2000::/3). DNS: resolv.conf with the DNS provided by the
# server (or DNS_REZERVA, through the tunnel); the previous one is restored upon shutdown. DNS test (VPN0112A,
# BernhardC, LinuxSat 164215 #971960): servers in resolv.conf (in NETNS, in browser mode) and the interface each leaves
# on (ip route get), decided by hotarasteDns() without anything external: through the tunnel, outside it, blocked, or
# unclear; then how many names each server finds (a short UDP query). "Use tunnel DNS" (dns_tunel, Not factory default
# = as before): while the tunnel is on, and in "selected" mode, resolv.conf with tunnel DNS and rule PRIO_DNS "to
# <dns>/32 lookup TABLE" (before the home network); at WireGuard with only some networks, only DNS servers from
# allowed networks, with route /32 through the interface. Shutdown removes them and restores resolv.conf.
#
# Startup: openvpn starts in its own session (does not die with the interface), with --route-noexec and our
# --up/--down scripts (this file, as a program: openvpn-up, openvpn-down), --writepid, and --management on a unix
# socket in DOSAR_RULARE (0700). Upon interface restart, start() finds the process and continues tracking
# it. Watchdog (a thread): link status every few seconds, DNS re-applied if changed by someone else, "selected" mode
# addresses refreshed, restart after a drop (10, 30, 60 s, then at 5 minutes), shutdown on wrong username or password.
# Known limitation: between receiver boot and interface startup, no rules exist.
#
# "Browser" mode (only web browser and HbbTV apps through VPN; kernel has no iptables and no veth): a network namespace
# NETNS with only the VPN interface inside. WireGuard: the interface is created in the base namespace (the UDP socket remains
# there, so the encrypted link exits via the network card) and then moved to NETNS. OpenVPN: the process remains in the base
# namespace, and the --up script moves the tun interface into NETNS and configures it there (--ifconfig-noexec, without
# --persist-tun, with --up-restart: on every reconnection the interface is moved again). The default route and DNS
# (/etc/netns/<NETNS>/resolv.conf, placed by ip netns exec over /etc/resolv.conf) are only in NETNS; the base namespace is
# not touched (no rules, resolv.conf unchanged). The browser (Plugins/Extensions/HdsNavigator/lansator.py) starts via
# prefixNavigator() = ip netns exec NETNS, only when VPN is turned on by the user in this mode; otherwise as before. While
# VPN is requested, NETNS exists even without a tunnel: the browser does not exit directly to the internet (default total
# kill-switch). The CAM interface (127.0.0.1) remains outside: local TCP does not pass from one namespace to another.
#
# Other protocols (TYPES), in the same format (imported profile, access data 0600 hidden, whitelist for user input, same
# routing modes, same watchdog), each with its own tun interface, thus with the same routing as OpenVPN: openconnect
#   Cisco AnyConnect (and GlobalProtect, Pulse/Juniper, Fortinet, F5, Array via --protocol): server https address;
#                password only via stdin (--passwd-on-stdin); instead of vpnc-script, this file starts (openconnect-script),
#                which sets the address, routes, and DNS like the openvpn --up script. ikev2 strongSwan: charon
#   with kernel-libipsec (ESP in user space, tun interface ipsec0; also works on kernels without XFRM_USER/ESP) and
#                swanctl via vici socket in DOSAR_RULARE. Configuration (with password as 0x<hex>, so nothing can be
#                read as syntax) is written to 0600, loaded, and deleted. The server is always verified with a
#                certificate: the one from the import or system authorities. The charon log (/tmp, 0600, cleared
#                at each startup) may contain the account name, never the password. shadowsocks ss-local (only
#   on 127.0.0.1) + hev-socks5-tunnel (tun interface); only AEAD methods, no plugin=. l2tp L2TP/IPsec: charon in
#   transport mode (requires XFRM_USER and ESP in kernel) + xl2tpd + pppd. Add VPN (adaugaVpn): one
# file, multiple, or pasted text, recognized by content (recognize()), or manually entered data; after adding,
# the server is selected automatically, and what is missing (username, password, shared key) is requested later
# (campuriLipsa, salveazaSecrete). Access data for new protocols stays next to the profile (<id>.secret, 0600);
# OpenVPN keeps the common account (account). Groups (providers) have one or more types; adaugaGrup() lets
# HdsVpnFurnizori set its own groups.
#
# THREAD: status() reads only small files and the status kept by the watchdog (runs on the enigma2 thread); everything
# that starts a program goes through JOBS (one thread at a time, shared by TV and web page). The file imports nothing
# from enigma2 upon loading: PC tests change ROOT, RUNNER, STARTER, and RESOLVER.

import base64
import binascii
import hashlib
import io
import ipaddress
import json
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import unicodedata
import zipfile

# PC probes: root where it works (empty on receiver), who starts programs, and who resolves names
RADACINA = ""
RULATOR = None
REZOLVATOR = None
# PC probes: who starts programs that remain running (openconnect, charon, ss-local...): fn(argv, env,
# input) -> object with pid, poll() and wait()
PORNITOR = None
# PC tests: who queries a DNS server in the DNS test: fn(server) -> how many names from NUME_PROBA_DNS it found
INTREBATOR_DNS = None
# PC probes: short waits (fn(seconds)) instead of time.sleep
ASTEPTARE = None

DOSAR = "/etc/hdsatelit-vpn"
DOSAR_PROFILURI = DOSAR + "/profiluri"
CALE_SETARI = DOSAR + "/setari.json"
CALE_INDEX = DOSAR + "/profiluri.json"
CALE_CONT = DOSAR + "/cont"
DOSAR_RULARE = "/var/run/hds-vpn"
CALE_PLAN = DOSAR_RULARE + "/plan.json"
CALE_DNS_PORNIRE = DOSAR_RULARE + "/dns-pornire.json"
CALE_SUS = DOSAR_RULARE + "/sus.json"
CALE_PID = DOSAR_RULARE + "/openvpn.pid"
CALE_SOCLU = DOSAR_RULARE + "/openvpn.sock"
CALE_OPRIRE = DOSAR_RULARE + "/oprire"
CALE_RESOLV_INAINTE = DOSAR_RULARE + "/resolv.inainte"
CALE_WG_CONF = DOSAR_RULARE + "/wg.conf"
CALE_RESOLV = "/etc/resolv.conf"
CALE_JURNAL = "/tmp/hds-vpn.log"
CALE_JURNAL_OPENVPN = "/tmp/hds-vpn-openvpn.log"
CALE_JURNAL_OPKG = "/tmp/hds-vpn-opkg.log"
CALE_CONF_EXTENSII = "/etc/opkg/hdsatelit-extensii.conf"
CALE_MODEL = "/etc/hdsatelit-model"
CALE_MONTARI = "/proc/mounts"
DOSAR_BUCHETE = "/etc/enigma2"
CALE_TUN = "/dev/net/tun"

PROGRAM_OPENVPN = "/usr/sbin/openvpn"
PROGRAM_WG = "/usr/bin/wg"
PROGRAM_AWG = "/usr/bin/awg"
PROGRAM_AWG_GO = "/usr/bin/amneziawg-go"
PROGRAM_IP = "/sbin/ip"
PROGRAM_OPKG = "/usr/bin/opkg"
PROGRAM_MODPROBE = "/sbin/modprobe"
PYTHON = "/usr/bin/python3"

# New protocol programs: first path that exists
CAI_PROGRAME = {
	"openconnect": ("/usr/sbin/openconnect", "/usr/bin/openconnect"),
	"charon": ("/usr/libexec/ipsec/charon", "/usr/lib/ipsec/charon"),
	"swanctl": ("/usr/sbin/swanctl", "/usr/bin/swanctl"),
	"ss-local": ("/usr/bin/ss-local", "/usr/sbin/ss-local"),
	"tun2socks": ("/usr/bin/hev-socks5-tunnel", "/usr/sbin/hev-socks5-tunnel"),
	"xl2tpd": ("/usr/sbin/xl2tpd", "/usr/bin/xl2tpd"),
	"pppd": ("/usr/sbin/pppd", "/usr/bin/pppd"),
}
CALE_CA_SISTEM = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt")

INTERFATA_OPENVPN = "hdsvpn1"
INTERFATA_WG = "hdsvpn0"
INTERFATA_OC = "hdsvpn2"
INTERFATA_IPSEC = "ipsec0"      # Created by kernel-libipsec (name cannot be chosen)
INTERFATA_PPP = "hdsvpn4"
INTERFATA_SS = "hdsvpn5"
INTERFETE_TUN = (INTERFATA_OPENVPN, INTERFATA_OC, INTERFATA_IPSEC, INTERFATA_PPP, INTERFATA_SS)
PORT_SOCKS = "10805"
ADRESA_TUN_SS = "198.18.0.1"
CALE_JURNAL_PROTOCOL = "/tmp/hds-vpn-%s.log"
TABELA = "51830"
NETNS = "hdsvpn"
CALE_NETNS = "/var/run/netns/" + NETNS
CALE_RESOLV_NETNS = "/etc/netns/" + NETNS + "/resolv.conf"
PROGRAM_CURL = "/usr/bin/curl"
PRIO_SERVER = "11000"
# "Use tunnel DNS": DNS servers via tunnel, before home network (PRIO_CASA) and chosen mode
PRIO_DNS = "11005"
PRIO_DNS_PORNIRE = "11004"
PRIO_CASA = "11010"
PRIO_TOT = "11020"
PRIO_ALES = "11030"
METRICA_BLOCARE = "4000"
RETEA_IPV6_INTERNET = "2000::/3"
DNS_REZERVA = ("1.1.1.1", "9.9.9.9")
# DNS test: names queried at each DNS server (common public names, none of ours) and how long to wait
NUME_PROBA_DNS = ("example.com", "wikipedia.org", "kernel.org")
TIMP_DNS_S = 3
# IP address seen on internet and its country (requested only at connection and on demand)
SERVICII_IP = ("https://ipinfo.io/json", "https://api.country.is/")
# speed test: public test servers, without account (Cloudflare, Hetzner backup); downloads at most TIMP_VITEZA_S
SERVICII_VITEZA = ("https://speed.cloudflare.com/__down?bytes=26214400", "https://fsn1-speed.hetzner.com/100MB.bin")
TIMP_VITEZA_S = 10
ADRESA_EXTENSII = "https://stb.hdsatelit.com/extensii"
ARHITECTURI_EXTENSII = ("all", "cortexa15hf-neon-vfpv4", "u57", "viper4kv20")
UA = "hdsatelit-receptor/1"

# Providers with OpenVPN files, username/password (HMA, those with official router configs, any other) and
# WireGuard; help texts indicate data sources (research: vpn/cercetare-logare-furnizori.md) PIA and
# Mullvad: server groups provided by HdsVpnFurnizori (providers without files, using account and country)
FURNIZORI = ("hma", "nordvpn", "surfshark", "protonvpn", "pia", "openvpn", "wireguard", "amneziawg", "warp", "mullvad", "ikev2", "openconnect",
	"shadowsocks", "l2tp")
FURNIZORI_SERVICIU = ("nordvpn", "surfshark", "protonvpn")
MODURI = ("navigator", "tot", "ales")
# VPN types; each group (provider) has one or more (the first is the default)
FELURI = ("openvpn", "wireguard", "amneziawg", "ikev2", "openconnect", "shadowsocks", "l2tp")
FELURI_FISIER = ("openvpn", "wireguard", "amneziawg")
_FELURI_GRUP = {"hma": ("openvpn",), "nordvpn": ("openvpn",), "surfshark": ("openvpn",), "protonvpn": ("openvpn",),
	"pia": ("openvpn",), "openvpn": ("openvpn",), "wireguard": ("wireguard",), "amneziawg": ("amneziawg",), "warp": ("wireguard",), "mullvad": ("wireguard",), "ikev2": ("ikev2",), "openconnect": ("openconnect",),
	"shadowsocks": ("shadowsocks",), "l2tp": ("l2tp",)}
# Group of each type when the added file does not match the chosen provider
GRUP_FEL = {"openvpn": "openvpn", "wireguard": "wireguard", "amneziawg": "amneziawg", "ikev2": "ikev2", "openconnect": "openconnect",
	"shadowsocks": "shadowsocks", "l2tp": "l2tp"}
# Groups provided by other modules (HdsVpnFurnizori): key -> {"types", "text", "how"}
_GRUPURI_ADAUGATE = {}
_CHEIE_GRUP = re.compile(r"^[a-z0-9][a-z0-9_\-]{1,23}\Z")

MAX_FISIER = 65536
MAX_ARHIVA = 8 * 1024 * 1024
MAX_MEMBRI = 2000
MAX_PROFILURI = 2000
MAX_ADRESE = 64
# AS344 (ndairou, 01.12.2026): 338 hosts in bouquets, while Arte and Phoenix were after the 64th and never went through
# VPN; now all bouquet hosts (up to MAX_GAZDE_IPTV) are resolved in parallel (FIRE_REZOLVARE, at most
# TIMP_REZOLVARE_ALES_S), rules set with `ip -batch` when there are many (MAX_COMENZI_UNA_CATE_UNA)
MAX_GAZDE_IPTV = 2000
MAX_IP_ALES = 4000
FIRE_REZOLVARE = 16
TIMP_REZOLVARE_ALES_S = 20
MAX_COMENZI_UNA_CATE_UNA = 32
CALE_BATCH_IP = "/var/run/hds-vpn/ip-batch.txt"
# "Fix chosen host addresses" (fixeaza_gazde, Not factory): names written in Other addresses, fixed in /etc/hosts to
# addresses routed through VPN, refreshed at FIXARE_S (AS344: mediainfo.tf1.fr changes its Akamai addresses every few
# seconds, and the rule on the IP found 2 seconds earlier would miss the player's request)
CALE_HOSTS = "/etc/hosts"
HOSTS_INCEPUT = "# HD Satelit VPN: inceput (Components/HdsVpn.py, Fixeaza adresele gazdelor alese)"
HOSTS_SFARSIT = "# HD Satelit VPN: sfarsit"
FIXARE_S = 120
MAX_GAZDE_FIXATE = 64
MAX_IP_GAZDA = 4
MAX_CAMP_CONT = 128
MAX_BLOC = 32768
MAX_JURNAL = 262144

TIMP_PROGRAM_S = 30
TIMP_CONECTARE_S = 45
TIMP_OPKG_UPDATE_S = 300
TIMP_OPKG_INSTALL_S = 900
TIMP_IP_S = 8
PAZA_S = 3
PAZA_GREA_S = 15
CADERE_LUNGA_S = 90
ALES_IMPROSPATARE_S = 600
REPORNIRI_S = (10, 30, 60, 300)

TEXT_RESOLV = "# HD Satelit: DNS-ul VPN-ului (Components/HdsVpn.py); cel de dinainte se pune la loc la oprire\n"


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: text is translated upon use."""
	return text


# ---------------------------------------------------------------- files


def _cale(cale):
	return RADACINA + cale


def _citeste(cale, maxim=MAX_FISIER * 4):
	try:
		with open(_cale(cale), "rb") as f:
			date = f.read(maxim + 1)
	except (OSError, IOError):
		return None
	return date[:maxim].decode("utf-8", "replace")


def _scrieAtomic(cale, date, mod=0o600, fara_radacina=False):
	"""Write to a temporary file in the same folder, fsync, then os.replace: either the old or the new file remains,
	never a truncated one. O_BINARY: on PC (tests) os.open would otherwise add CRLF."""
	if not isinstance(date, bytes):
		date = date.encode("utf-8")
	tinta = cale if fara_radacina else _cale(cale)
	tmp = tinta + ".nou"
	fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), mod)
	try:
		os.write(fd, date)
		os.fsync(fd)
	finally:
		os.close(fd)
	os.chmod(tmp, mod)
	os.replace(tmp, tinta)


def _dosar(cale, mod=0o700):
	c = _cale(cale)
	if not os.path.isdir(c):
		os.makedirs(c, mod)
	try:
		os.chmod(c, mod)
	except OSError:
		pass


def _sterge(cale):
	try:
		os.remove(_cale(cale))
		return True
	except OSError:
		return False


def _citesteJson(cale, maxim=MAX_FISIER * 32):
	text = _citeste(cale, maxim)
	if not text:
		return None
	try:
		return json.loads(text)
	except ValueError:
		return None


# ---------------------------------------------------------------- log, without secrets

# Texts to hide from the log (account username and password, set when read or written)
_SECRETE = set()
_BLOC_PEM = re.compile(r"-----BEGIN [^-\n]{1,60}-----.*?(?:-----END [^-\n]{1,60}-----|\Z)", re.S)
_BLOC_IN_LINIE = re.compile(r"<(key|tls-auth|tls-crypt|tls-crypt-v2|secret|auth-user-pass|pkcs12)>.*?(?:</\1>|\Z)",
	re.S | re.I)
_CHEIE_WG_RAND = re.compile(r"(?im)^([ \t]*(?:PrivateKey|PresharedKey)[ \t]*)=.*$")
_SS_URI = re.compile(r"(?i)(?<![A-Za-z0-9])ss://\S+")
_CHEIE_B64 = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=(?![A-Za-z0-9+/=])")


def ascunde(text, secrete=None):
	text = "%s" % (text,)
	# WireGuard keys are not diagnostic data. We do not hide hosts, users, or network addresses.
	return _CHEIE_B64.sub("***", _CHEIE_WG_RAND.sub(r"\1=***", text))


def jurnal(text):
	curat = ascunde(text)
	print("[HdsVpn] %s" % curat[:300])
	try:
		mod = os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
		try:
			mod |= os.O_TRUNC if os.path.getsize(_cale(CALE_JURNAL)) > MAX_JURNAL else os.O_APPEND
		except OSError:
			mod |= os.O_APPEND
		fd = os.open(_cale(CALE_JURNAL), mod, 0o600)
		try:
			os.write(fd, ("%s %s\n" % (time.strftime("%H:%M:%S"), curat[:600])).encode("utf-8", "replace"))
		finally:
			os.close(fd)
	except (OSError, IOError):
		pass


# ---------------------------------------------------------------- programs

def _ruleaza(argv, timeout=TIMP_PROGRAM_S, iesire=None):
	"""(code, output text) of the `argv` program (without shell). `iesire`: an open file where the output goes."""
	if RULATOR is not None:
		return RULATOR(list(argv), timeout)
	try:
		if iesire is not None:
			p = subprocess.run(list(argv), stdin=subprocess.DEVNULL, stdout=iesire, stderr=subprocess.STDOUT,
				timeout=timeout)
			return p.returncode, ""
		p = subprocess.run(list(argv), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
			timeout=timeout)
		return p.returncode, p.stdout.decode("utf-8", "replace")
	except subprocess.TimeoutExpired:
		return -2, "timeout"
	except OSError as eroare:
		return -1, str(eroare)


def _ip(*argv):
	return _ruleaza([PROGRAM_IP] + list(argv))


def _executabil(cale):
	return os.access(_cale(cale), os.X_OK)


def versiuneNucleu():
	try:
		return os.uname().release
	except AttributeError:
		return "4.4.35"


def areTun():
	"""tun.ko loaded, placed on disk or /dev/net/tun node created (or tun in kernel: /sys/class/misc/tun)"""
	return (os.path.exists(_cale(CALE_TUN)) or os.path.isdir(_cale("/sys/module/tun"))
		or os.path.exists(_cale("/sys/class/misc/tun"))
		or os.path.exists(_cale("/lib/modules/%s/kernel/drivers/net/tun.ko" % versiuneNucleu())))


_MODULE_DISC = {}


def _modulPeDisc(nume):
	"""True when the `nume`.ko module is placed on disk under /lib/modules/<kernel> (anywhere, including extra/). The folder
	is read once (status() reaches here many times per second, on the enigma2 thread); install() makes it be read again."""
	baza = _cale("/lib/modules/%s" % versiuneNucleu())
	if baza not in _MODULE_DISC:
		gasite = set()
		for _d, _sub, fisiere in os.walk(baza):
			gasite.update(f[:-3] for f in fisiere if f.endswith(".ko"))
		_MODULE_DISC.clear()
		_MODULE_DISC[baza] = gasite
	return nume in _MODULE_DISC[baza]


def areWireguardInNucleu():
	return os.path.isdir(_cale("/sys/module/wireguard"))


def wireguardIndisponibil():
	"""True when the kernel currently lacks WireGuard: neither in it (/sys/module/wireguard, Viper 4K V20, V30, V40), nor as
	a module on disk (wireguard.ko under /lib/modules/<kernel>). On other models, the module comes from the feed
	(kernel-module-wireguard-<kernel>, explicitly requested by packages("wireguard")); if the feed lacks it, installation
	reports TEXT_WG_INDISPONIBIL."""
	if areWireguardInNucleu():
		return False
	return not _modulPeDisc("wireguard")


TEXT_WG_INDISPONIBIL = N_("WireGuard nu este disponibil pe acest receptor: nucleul lui nu îl are. Folosește un "
	"furnizor OpenVPN.")


def areNetns():
	"""The kernel has network namespaces (CONFIG_NET_NS: /proc/self/ns/net). Missing on Vu+ (Duo 4K, Uno 4K SE, Solo 4K,
	Solo SE): the "navigator" module is not possible there, so it is not shown."""
	return os.path.exists(_cale("/proc/self/ns/net"))


_XFRM = {}


def areXfrm():
	"""IPsec in kernel with XFRM_USER and ESP (required only by L2TP/IPsec, transport mode): /proc/sys/net/core/xfrm_*
	plus xfrm_user and esp4 loaded or on disk; xfrm_user in kernel is found via `ip xfrm state count`."""
	if not os.path.exists(_cale("/proc/sys/net/core/xfrm_acq_expires")):
		return False
	user = os.path.isdir(_cale("/sys/module/xfrm_user")) or _modulPeDisc("xfrm_user")
	if not user:
		if "user" not in _XFRM:
			_XFRM["user"] = _ruleaza([PROGRAM_IP, "xfrm", "state", "count"], 5)[0] == 0
		user = _XFRM["user"]
	esp = os.path.isdir(_cale("/sys/module/esp4")) or _modulPeDisc("esp4")
	return user and esp


def arePpp():
	return (os.path.exists(_cale("/dev/ppp")) or os.path.isdir(_cale("/sys/module/ppp_generic"))
		or _modulPeDisc("ppp_generic"))


def _program(nume):
	"""Path of the `nume` program (CAI_PROGRAME) if it is on the receiver, otherwise ""."""
	for c in CAI_PROGRAME.get(nume, ()):
		if _executabil(c):
			return c
	return ""


def nucleuPoate(fel):
	"""(maybe, reason) for the VPN type on this receiver's kernel, regardless of programs."""
	if fel == "wireguard":
		return True, ""
	if fel == "l2tp":
		# XFRM is in the kernel of all models; xfrm_user, esp4, and PPP modules come from the feed (packages("l2tp"))
		if not os.path.exists(_cale("/proc/sys/net/core/xfrm_acq_expires")):
			return False, _("L2TP/IPsec nu merge pe acest receptor: nucleul lui nu are IPsec (XFRM și ESP). Folosește "
				"IKEv2, OpenVPN sau WireGuard.")
		return True, ""
	# Missing tun does not stop anything: the module comes from the feed along with the programs (packages())
	return True, ""


def programe():
	"""VPN types that can start now (programs installed and kernel in state)."""
	tun = areTun()
	return {"openvpn": _executabil(PROGRAM_OPENVPN) and tun,
		"warp": _executabil("/usr/bin/wgcf") and _executabil(PROGRAM_WG) and (areWireguardInNucleu() or _modulPeDisc("wireguard")),
		"wireguard": _executabil(PROGRAM_WG) and (areWireguardInNucleu() or _modulPeDisc("wireguard")),
		"amneziawg": _executabil(PROGRAM_AWG) and _executabil(PROGRAM_AWG_GO) and tun,
		"openconnect": bool(_program("openconnect")) and tun,
		"ikev2": bool(_program("charon") and _program("swanctl")) and tun,
		"shadowsocks": bool(_program("ss-local") and _program("tun2socks")) and tun,
		"l2tp": bool(_program("xl2tpd") and _program("pppd") and _program("charon") and _program("swanctl")) and
			nucleuPoate("l2tp")[0] and areXfrm() and arePpp()}


# Types whose programs are not yet in the extension feed (OpenEmbedded 6.0 lacks recipes for shadowsocks-libev
# and hev-socks5-tunnel): shown only when programs are already on the receiver, so the user doesn't get a failing
# installation. When the VPN layer has them, the type exits this list.
FELURI_FARA_PACHET = ("shadowsocks",)
# PUB2112A: what the extension feed of this receiver has, asked in the background. A type whose programs are neither here nor there is
# not shown; when the feed is published it appears by itself, without an update of the image.
_IN_FEED = {"cand": None, "pachete": frozenset(), "lucreaza": False}
FEED_TINUT_S, FEED_REINCERC_S = 6 * 3600, 300
# The programs of these are part of the image. A receiver with a small memory has them among its completions (hds-nand-mica-*.txt), and
# without its stick they come from the feed of the image, which the installation asks too: the extension feed does not decide.
FELURI_ALE_IMAGINII = ("openvpn", "wireguard")


def _citesteFeedul():
	"""The package names in the extension feed (its own addresses), on a thread; without an answer, the names known before."""
	from urllib.error import HTTPError
	from urllib.request import Request, urlopen
	nume, raspuns = set(), False
	try:
		for a in re.findall(r"(https://\S+)", textConfExtensii(*canalSiArhitecturi())):
			try:
				with urlopen(Request(a + "/Packages", headers={"User-Agent": UA}), timeout=10) as r:
					nume |= set(re.findall(r"(?m)^Package: (\S+)", r.read(4 << 20).decode("utf-8", "replace")))
				raspuns = True
			except HTTPError as eroare:
				raspuns = raspuns or eroare.code == 404
			except (OSError, ValueError):
				pass
	finally:
		acum = time.monotonic()
		_IN_FEED.update(lucreaza=False, cand=acum if raspuns else acum - FEED_TINUT_S + FEED_REINCERC_S,
			pachete=frozenset(nume) if raspuns else _IN_FEED["pachete"])


def inFeed(fel):
	"""The extension feed has the programs of this type (the answer known now; an old one is asked again, nobody waits for it)."""
	if not _IN_FEED["lucreaza"] and (_IN_FEED["cand"] is None or time.monotonic() - _IN_FEED["cand"] >= FEED_TINUT_S):
		_IN_FEED["lucreaza"] = True
		threading.Thread(target=_citesteFeedul, name="HdsVpn-feed", daemon=True).start()
	return set(pachete(fel)) <= _IN_FEED["pachete"]


def capabil(fel):
	"""("yes", "") when the type can start now, ("install", text) when only programs are missing (they come from the
	extension feed), ("no", reason) when this receiver's kernel cannot run it or the feed lacks the programs."""
	poate, motiv = nucleuPoate(fel)
	if not poate:
		return "nu", motiv
	if programe().get(fel):
		return "da", ""
	if fel in FELURI_FARA_PACHET or (fel not in FELURI_ALE_IMAGINII and not inFeed(fel)):
		return "nu", _("Programele pentru %s nu sunt încă în feedul de extensii HD Satelit.") % textFel(fel)
	return "instaleaza", textProgrameLipsa(fel)


def felPosibil(fel):
	"""The type is shown on this receiver (in groups and Add VPN): it can start, its programs can come, or a VPN of it was added."""
	return capabil(fel)[0] != "nu" or any(fel in (p.get("fel"), p.get("grup")) for p in profiluri())


def disponibil():
	"""VPN exists on the receiver only with its programs in the image (openvpn or wg, from 0.4.0). Same rule as
	SystemInfo["HdsVpn"] (Components/SystemInfo.py): menu entry, web page, startup from mytest.py, and navigator
	prefix. On an image without programs (0.3.x), nothing from VPN is visible and nothing is installed."""
	return _executabil(PROGRAM_OPENVPN) or _executabil(PROGRAM_WG)


def _incarcaFurnizori():
	"""HdsVpnFurnizori (provider groups with login) sets its groups with adaugaGrup() when it loads; here
	it loads once, without crashing if missing (PC tests, images without it)."""
	if _GRUPURI_ADAUGATE.get("__incercat"):
		return
	_GRUPURI_ADAUGATE["__incercat"] = True
	try:
		from Components import HdsVpnFurnizori  # noqa: F401
	except Exception as eroare:
		if not isinstance(eroare, ImportError):
			jurnal("HdsVpnFurnizori: %r" % (eroare,))


def adaugaGrup(cheie, text, feluri, cum_iei=""):
	"""For HdsVpnFurnizori: a new group (provider) or the types of an existing one. `text`: displayed name (translated by the
	one providing it), `feluri`: received types (the first is the default one), `cum_iei`: where the user gets the data. True if it
	set it."""
	feluri = tuple(f for f in (feluri or ()) if f in FELURI)
	if not _CHEIE_GRUP.match(cheie or "") or not feluri:
		return False
	_GRUPURI_ADAUGATE[cheie] = {"feluri": feluri, "text": text or cheie, "cum": cum_iei or ""}
	return True


def furnizori():
	"""Keys of all groups, in screen order: base ones, then added ones."""
	_incarcaFurnizori()
	return list(FURNIZORI) + sorted(k for k in _GRUPURI_ADAUGATE if k not in FURNIZORI and not k.startswith("__"))


def grupCunoscut(grup):
	return grup in FURNIZORI or grup in furnizori()


def feluriGrup(grup):
	x = _GRUPURI_ADAUGATE.get(grup)
	if isinstance(x, dict):
		return x["feluri"]
	return _FELURI_GRUP.get(grup, ("openvpn",))


def felFurnizor(furnizor):
	"""Default type of the group (first in feluriGrup)."""
	return feluriGrup(furnizor)[0]


def _modulPachet(nume):
	return "kernel-module-%s-%s" % (nume.replace("_", "-"), versiuneNucleu())


def pachete(fel):
	"""Packages to install for a VPN type (dependencies, lzo, lz4, libcap-ng, gnutls..., brought by opkg). Kernel modules are
	requested only when missing (neither in kernel nor on disk): a module package not in the feed would stop the entire
	installation. WireGuard: the module is requested explicitly (installation uses --no-install-recommends, and on kernels without
	WireGuard the module was only a recommendation of wireguard-tools)."""
	# hds-vpn-nucleu-tun/-ipsec/-ppp: umbrella packages of the VPN layer, built on each machine from its kernel
	# .config (bring only missing modules; empty where everything is in the kernel, like tun on SF8008)
	if fel == "warp":
		return ["wgcf"] + pachete("wireguard")
	if fel == "amneziawg":
		return ["amneziawg-tools", "amneziawg-go", "hds-vpn-nucleu-tun"]
	if fel == "wireguard":
		return ["wireguard-tools"] + ([_modulPachet("wireguard")] if wireguardIndisponibil() else [])
	if fel == "openconnect":
		return ["openconnect", "hds-vpn-nucleu-tun"]
	if fel == "ikev2":
		# kernel-libipsec: ESP in user space, via tun; kernel IPsec modules not needed
		return ["strongswan", "hds-vpn-nucleu-tun"]
	if fel == "shadowsocks":
		return ["shadowsocks-libev", "hev-socks5-tunnel", "hds-vpn-nucleu-tun"]
	if fel == "l2tp":
		return ["xl2tpd", "ppp", "strongswan", "hds-vpn-nucleu-ipsec", "hds-vpn-nucleu-ppp"]
	# on a receiver with a small memory OpenVPN comes from the feed of the image, which does not have the umbrella package: it is asked
	# for only when the kernel has no tun at all, otherwise one missing name would stop the whole installation
	return ["openvpn"] + ([] if areTun() else ["hds-vpn-nucleu-tun"])


# ---------------------------------------------------------------- OpenVPN files (white list)

_TOKEN_SIGUR = re.compile(r"^[A-Za-z0-9_.:+\-=@,/ ]{1,200}\Z")
_GAZDA = re.compile(r"^(?=.{1,253}\Z)[A-Za-z0-9](?:[A-Za-z0-9\-]{0,62}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]{0,62}[A-Za-z0-9])?)*\.?\Z")
_NUME_FISIER = re.compile(r"^[A-Za-z0-9_.\- ]{1,120}\Z")
PROTOCOALE = ("udp", "tcp", "tcp-client", "udp4", "tcp4", "udp6", "tcp6", "tcp4-client", "tcp6-client")


def _intreg(minim, maxim):
	def verifica(x):
		try:
			v = int(x, 10)
		except (TypeError, ValueError):
			return False
		return minim <= v <= maxim
	return verifica


def _alege(*valori):
	return lambda x: x.lower() in valori


def _sigur(x):
	return bool(_TOKEN_SIGUR.match(x))


_ORICE_INT = _intreg(0, 2147483647)
_PORT = _intreg(1, 65535)

# directive -> (at least, at most arguments, check for each argument or None)
PERMISE = {
	"client": (0, 0, None), "tls-client": (0, 0, None), "pull": (0, 0, None), "nobind": (0, 0, None),
	"persist-key": (0, 0, None), "persist-remote-ip": (0, 0, None),
	"persist-local-ip": (0, 0, None), "float": (0, 0, None), "auth-nocache": (0, 0, None),
	"mute-replay-warnings": (0, 0, None), "ping-timer-rem": (0, 0, None), "remote-random": (0, 0, None),
	"fast-io": (0, 0, None), "passtos": (0, 0, None), "allow-pull-fqdn": (0, 0, None), "push-peer-info": (0, 0, None),
	"port": (1, 1, _PORT), "rport": (1, 1, _PORT), "lport": (1, 1, _intreg(0, 65535)),
	"connect-retry": (1, 2, _ORICE_INT), "connect-retry-max": (1, 1, _ORICE_INT), "connect-timeout": (1, 1, _ORICE_INT),
	"server-poll-timeout": (1, 1, _ORICE_INT), "hand-window": (1, 1, _ORICE_INT), "tran-window": (1, 1, _ORICE_INT),
	"reneg-sec": (1, 2, _ORICE_INT), "reneg-bytes": (1, 1, _ORICE_INT), "reneg-pkts": (1, 1, _ORICE_INT),
	"ping": (1, 1, _ORICE_INT), "ping-restart": (1, 1, _ORICE_INT), "ping-exit": (1, 1, _ORICE_INT),
	"keepalive": (2, 2, _ORICE_INT), "tun-mtu": (1, 1, _intreg(576, 65535)), "tun-mtu-extra": (1, 1, _ORICE_INT),
	"link-mtu": (1, 1, _intreg(576, 65535)), "fragment": (1, 1, _ORICE_INT), "sndbuf": (1, 1, _ORICE_INT),
	"rcvbuf": (1, 1, _ORICE_INT), "txqueuelen": (1, 1, _ORICE_INT), "mute": (1, 1, _ORICE_INT),
	"verb": (1, 1, _intreg(0, 11)), "key-direction": (1, 1, _alege("0", "1")), "replay-window": (1, 2, _ORICE_INT),
	"tls-timeout": (1, 1, _ORICE_INT), "explicit-exit-notify": (0, 1, _ORICE_INT), "mssfix": (0, 2, _sigur),
	"proto": (1, 1, _alege(*PROTOCOALE)), "dev-type": (1, 1, _alege("tun")), "remote-cert-tls": (1, 1, _alege("server")),
	"ns-cert-type": (1, 1, _alege("server")), "comp-lzo": (0, 1, _alege("yes", "no", "adaptive")),
	"compress": (0, 1, _alege("lzo", "lz4", "lz4-v2", "stub", "stub-v2", "migrate")),
	"allow-compression": (1, 1, _alege("yes", "no", "asym")), "topology": (1, 1, _alege("net30", "p2p", "subnet")),
	"mtu-disc": (1, 1, _alege("no", "maybe", "yes")), "resolv-retry": (1, 1, _sigur),
	"cipher": (1, 1, _sigur), "data-ciphers": (1, 1, _sigur), "ncp-ciphers": (1, 1, _sigur),
	"data-ciphers-fallback": (1, 1, _sigur), "auth": (1, 1, _sigur), "tls-cipher": (1, 1, _sigur),
	"tls-ciphersuites": (1, 1, _sigur), "tls-groups": (1, 1, _sigur), "tls-cert-profile": (1, 1, _sigur),
	"tls-version-min": (1, 2, _sigur), "tls-version-max": (1, 1, _sigur), "remote-cert-ku": (1, 8, _sigur),
	"remote-cert-eku": (1, 1, _sigur), "verify-x509-name": (1, 2, _sigur),
	# in all PIA files: stops only the check for option matching with the server
	"disable-occ": (0, 0, None),
}
# directives treated specially: remote, dev, auth-user-pass and files (inline or sidecar)
SPECIALE = ("remote", "dev", "auth-user-pass")
FISIERE = ("ca", "cert", "key", "extra-certs", "tls-auth", "tls-crypt", "tls-crypt-v2", "crl-verify")
# left aside: routing, DNS, and system-specific settings are decided by the receiver
IGNORATE = frozenset((
	"redirect-gateway", "redirect-private", "route", "route-ipv6", "route-gateway", "route-ipv6-gateway", "route-metric",
	"route-delay", "route-method", "route-nopull", "route-noexec", "dhcp-option", "block-outside-dns", "register-dns",
	"ip-win32", "pull-filter", "setenv", "setenv-safe", "ifconfig-ipv6", "tun-ipv6", "user", "group", "auth-retry",
	"machine-readable-output", "suppress-timestamps", "ignore-unknown-option", "nice", "mlock", "ncp-disable",
	"keysize", "lladdr", "inactive", "max-routes", "ifconfig-nowarn", "tls-exit", "auth-token", "auth-token-user",
	"dhcp-release", "dhcp-renew", "show-net-up", "allow-recursive-routing", "disable-dco", "windows-driver",
	"remap-usr1", "connect-freq", "persist-tun",
))
_PROGRAME = N_("pornește programe pe receptor")
_RETEA = N_("deschide receptorul în rețea")
_FIS = N_("citește sau scrie fișiere pe receptor")
_SERVER = N_("e o directivă de server, nu de client")
REFUZATE = {
	"up": _PROGRAME, "down": _PROGRAME, "route-up": _PROGRAME, "route-pre-down": _PROGRAME, "ipchange": _PROGRAME,
	"client-connect": _PROGRAME, "client-disconnect": _PROGRAME, "learn-address": _PROGRAME, "tls-verify": _PROGRAME,
	"auth-user-pass-verify": _PROGRAME, "plugin": _PROGRAME, "script-security": _PROGRAME, "iproute": _PROGRAME,
	"management": _RETEA, "http-proxy": _RETEA, "socks-proxy": _RETEA,
	"config": _FIS, "cd": _FIS, "chroot": _FIS, "daemon": _FIS, "log": _FIS, "log-append": _FIS, "status": _FIS,
	"writepid": _FIS, "askpass": _FIS, "tmp-dir": _FIS, "dev-node": _FIS, "engine": _FIS, "providers": _FIS,
	"pkcs12": _FIS, "http-proxy-user-pass": _FIS,
	"secret": N_("folosește o cheie statică veche, nesigură"), "no-replay": N_("folosește o cheie statică veche, nesigură"),
	"static-challenge": _SERVER, "auth-user-pass-optional": _SERVER, "ifconfig": _SERVER,
	"server": _SERVER, "mode": _SERVER, "tls-server": _SERVER, "client-to-client": _SERVER, "duplicate-cn": _SERVER,
	"push": _SERVER, "dh": _SERVER, "ifconfig-pool": _SERVER, "client-config-dir": _SERVER,
	"connection": N_("folosește câte un fișier pe server"),
}
_NECUNOSCUTA = N_("nu este cunoscută")
BLOCURI_IGNORATE = ("auth-user-pass",)
_RAND_BLOC = re.compile(r"^[\x20-\x7e]{0,256}\Z")
_DESCHIDE_BLOC = re.compile(r"^\s*<([A-Za-z0-9\-]{1,40})>\s*\Z")


def _desparte(rand):
	"""Words of an OpenVPN config line (double or single quotes, \\ in double quotes); a # or ; at the
	start of a word begins a comment. None for a malformed line (unclosed quotes)."""
	cuvinte = []
	i, n = 0, len(rand)
	while i < n:
		c = rand[i]
		if c.isspace():
			i += 1
			continue
		if c in "#;":
			break
		if c in "\"'":
			inchis = c
			i += 1
			cuv = []
			while i < n and rand[i] != inchis:
				if inchis == '"' and rand[i] == "\\" and i + 1 < n:
					i += 1
				cuv.append(rand[i])
				i += 1
			if i >= n:
				return None
			i += 1
			cuvinte.append("".join(cuv))
			continue
		cuv = []
		while i < n and not rand[i].isspace():
			if rand[i] == "\\" and i + 1 < n:
				i += 1
			cuv.append(rand[i])
			i += 1
		cuvinte.append("".join(cuv))
	return cuvinte


def _cuGhilimele(x):
	return '"%s"' % x if (" " in x or not x) else x


def _blocBun(text):
	"""Content of an inline block (certificate, key): short ASCII lines, no < or >."""
	if len(text) > MAX_BLOC:
		return False
	for rand in text.split("\n"):
		rand = rand.rstrip("\r")
		if not _RAND_BLOC.match(rand) or "<" in rand or ">" in rand:
			return False
	return "-----BEGIN" in text or "-----BEGIN OpenVPN" in text


def _numeAlaturi(arg):
	"""Simple name of a sidecar file (no paths), or None."""
	nume = arg.replace("\\", "/").rsplit("/", 1)[-1]
	if not nume or nume in (".", "..") or not _NUME_FISIER.match(nume):
		return None
	return nume.lower()


def analizeazaOvpn(text, alaturi=None, nume=""):
	"""Verified .ovpn file. {"ok", "errors": [...], "notes": [...], "clean": text to put on the receiver (without
	remote, dev and auth-user-pass, with files alongside put in line), "remote": [(host, port, proto)], "proto",
	"cere_cont", "cipher", "data_ciphers", "nobind"}. `alaturi`: {simple name in lowercase: text} from the same
	import."""
	alaturi = alaturi or {}
	greseli, note = [], []
	randuri_curate = []
	blocuri = {}
	remote = []
	proto = ""
	port = "1194"
	cere_cont = False
	cipher = ""
	data_ciphers = False
	are_ca = False
	nobind = True
	vazute_ignorate = set()
	if "\x00" in text:
		return {"ok": False, "greseli": [_("Fișierul nu este text.")], "note": [], "curat": "", "remote": []}
	randuri = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
	i = 0
	while i < len(randuri):
		rand = randuri[i]
		i += 1
		m = _DESCHIDE_BLOC.match(rand)
		if m:
			eticheta = m.group(1).lower()
			continut = []
			inchis = False
			while i < len(randuri):
				r = randuri[i]
				i += 1
				if r.strip().lower() == "</%s>" % eticheta:
					inchis = True
					break
				continut.append(r.rstrip())
			if not inchis:
				greseli.append(_("Blocul <%s> nu este închis.") % eticheta)
				continue
			bloc = "\n".join(continut).strip("\n")
			if eticheta in BLOCURI_IGNORATE:
				cere_cont = True
				note.append(_("Numele și parola din fișier nu se folosesc: se scriu pe receptor."))
				continue
			if eticheta not in FISIERE:
				greseli.append(_("Blocul <%s> nu este primit: %s.") % (eticheta, _(REFUZATE.get(eticheta, _NECUNOSCUTA))))
				continue
			if not _blocBun(bloc):
				greseli.append(_("Blocul <%s> nu arată ca un certificat sau o cheie.") % eticheta)
				continue
			blocuri[eticheta] = bloc
			continue
		cuv = _desparte(rand)
		if cuv is None:
			greseli.append(_("Un rând are ghilimele neînchise: %s") % ascunde(rand.strip())[:60])
			continue
		if not cuv:
			continue
		d = cuv[0].lower()
		if d.startswith("--"):
			d = d[2:]
		arg = cuv[1:]
		if d.startswith("management"):
			greseli.append(_("Directiva %s nu este primită: %s.") % (d, _(_RETEA)))
			continue
		if d in REFUZATE:
			greseli.append(_("Directiva %s nu este primită: %s.") % (d, _(REFUZATE[d])))
			continue
		if d in IGNORATE:
			if d not in vazute_ignorate:
				vazute_ignorate.add(d)
			continue
		if d == "remote":
			if not 1 <= len(arg) <= 3:
				greseli.append(_("Rândul %s nu este bun.") % d)
				continue
			g = arg[0]
			if not _gazdaBuna(g):
				greseli.append(_("Adresa serverului nu este bună: %s") % g[:60])
				continue
			p = arg[1] if len(arg) > 1 else ""
			if p and not _PORT(p):
				greseli.append(_("Rândul %s nu este bun.") % d)
				continue
			pr = arg[2].lower() if len(arg) > 2 else ""
			if pr and pr not in PROTOCOALE:
				greseli.append(_("Rândul %s nu este bun.") % d)
				continue
			remote.append([g, p, pr])
			continue
		if d == "dev":
			if len(arg) != 1 or not arg[0].lower().startswith("tun"):
				greseli.append(_("Numai interfața tun este primită (nu tap)."))
			continue
		if d == "auth-user-pass":
			cere_cont = True
			continue
		if d in FISIERE:
			if not 1 <= len(arg) <= 2:
				greseli.append(_("Rândul %s nu este bun.") % d)
				continue
			if d == "crl-verify" and len(arg) == 2:
				greseli.append(_("Directiva %s nu este primită: %s.") % (d, _(_FIS)))
				continue
			directie = arg[1] if (d == "tls-auth" and len(arg) == 2) else ""
			if directie and directie not in ("0", "1"):
				greseli.append(_("Rândul %s nu este bun.") % d)
				continue
			if arg[0] != "[inline]":
				n = _numeAlaturi(arg[0])
				if n is None or n not in alaturi:
					greseli.append(_("Lipsește fișierul %s: pune-l lângă fișierul de configurare.") % (n or arg[0])[:60])
					continue
				bloc = alaturi[n].replace("\r\n", "\n").strip("\n")
				if not _blocBun(bloc):
					greseli.append(_("Blocul <%s> nu arată ca un certificat sau o cheie.") % d)
					continue
				blocuri[d] = bloc
			if directie:
				randuri_curate.append("key-direction %s" % directie)
			continue
		spec = PERMISE.get(d)
		if spec is None:
			greseli.append(_("Directiva %s nu este primită: %s.") % (d[:40], _(_NECUNOSCUTA)))
			continue
		minim, maxim, verifica = spec
		if not minim <= len(arg) <= maxim or (verifica is not None and not all(verifica(a) for a in arg)):
			greseli.append(_("Rândul %s nu este bun.") % d)
			continue
		if d == "verb":
			arg = [str(min(3, int(arg[0])))]
		if d == "proto":
			proto = arg[0].lower()
		elif d in ("port", "rport"):
			port = arg[0]
		elif d == "cipher":
			cipher = arg[0]
		elif d in ("data-ciphers", "ncp-ciphers"):
			data_ciphers = True
		elif d in ("lport",):
			nobind = False
		randuri_curate.append(" ".join([d] + [_cuGhilimele(a) for a in arg]))
	for d in FISIERE:
		if d in blocuri and d == "ca":
			are_ca = True
	if not remote:
		greseli.append(_("Fișierul nu are niciun rând remote (adresa serverului)."))
	if not are_ca:
		greseli.append(_("Lipsește certificatul serverului (ca)."))
	if "cert" in blocuri and "key" not in blocuri:
		greseli.append(_("Fișierul are certificatul clientului, dar nu și cheia lui."))
	if "cert" not in blocuri and not cere_cont:
		greseli.append(_("Fișierul nu are nici certificat de client, nici nume și parolă (auth-user-pass)."))
	if vazute_ignorate:
		note.append(_("Rutarea și DNS-ul le alege receptorul (lăsate deoparte: %s).") % ", ".join(sorted(vazute_ignorate))[:200])
	for r in remote:
		r[1] = r[1] or port
		r[2] = r[2] or proto or "udp"
	curat = ["# HD Satelit VPN: copia verificata a fisierului %s" % _numeCurat(nume)] + randuri_curate
	for d in FISIERE:
		if d in blocuri:
			curat += ["<%s>" % d, blocuri[d], "</%s>" % d]
	return {"ok": not greseli, "greseli": greseli, "note": note, "curat": "\n".join(curat) + "\n",
		"remote": [tuple(r) for r in remote], "proto": proto or (remote[0][2] if remote else "udp"),
		"cere_cont": cere_cont, "cipher": cipher, "data_ciphers": data_ciphers, "nobind": nobind}


def _numeCurat(nume):
	return re.sub(r"[^A-Za-z0-9_.\- ]", "_", os.path.basename((nume or "").replace("\\", "/")))[:80] or "-"


def _gazdaBuna(g):
	try:
		ipaddress.ip_address(g)
		return True
	except ValueError:
		return bool(_GAZDA.match(g))


# ---------------------------------------------------------------- WireGuard files

_CHEIE_WG = re.compile(r"^[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=\Z")
CHEI_WG_REFUZATE = ("preup", "postup", "predown", "postdown")
CHEI_WG_IGNORATE = ("fwmark", "table", "saveconfig")


def _cheieWg(x):
	if not _CHEIE_WG.match(x or ""):
		return False
	try:
		return len(base64.b64decode(x)) == 32
	except (binascii.Error, ValueError):
		return False


def _desparteEndpoint(text):
	"""(host, port) from "host:port" or "[v6]:port", None if invalid."""
	m = re.match(r"^\[([0-9A-Fa-f:.]+)\]:(\d{1,5})\Z", text) or re.match(r"^([^:\[\]\s]+):(\d{1,5})\Z", text)
	if not m or not _PORT(m.group(2)) or not _gazdaBuna(m.group(1)):
		return None
	return m.group(1), m.group(2)


# A rotating city address can point to a peer with a different public key.
# Only a server label in the original file name identifies the intended peer.
_NORD_SERVER = re.compile(r"(?ai)^(?:([a-z]{2}(?:-[a-z]{2})?\d+)[-_.]nordvpn|nordvpn[-_.]([a-z]{2}(?:-[a-z]{2})?\d+))(?![a-z0-9])")


def gazdaNordvpn(gazda, nume_fisier):
	"""Return the specific server only for a NordVPN WireGuard city alias."""
	if not str(gazda).lower().rstrip(".").endswith(".wg.nordhold.net"):
		return None
	m = _NORD_SERVER.match(_numeCurat(str(nume_fisier or "")))
	return ((m.group(1) or m.group(2)).lower() + ".nordvpn.com") if m else None


def rezolvaWg(gazda, p):
	"""Prefer the selected server, retaining the original DNS fallback for old and migrated profiles."""
	p = p or {}
	nume = p.get("nume_fisier", "")
	nord = gazdaNordvpn(gazda, nume)
	ips = rezolva(nord or gazda)
	if ips:
		return ips
	oras = p.get("nord_oras")
	if nord:
		return rezolva(gazda)
	if isinstance(oras, str) and _gazdaBuna(oras) and gazdaNordvpn(oras, nume) == gazda:
		return rezolva(oras)
	return []


def analizeazaWg(text, nume=""):
	"""Verified WireGuard file: {"ok", "errors", "notes", "clean" (without refused keys), "addresses" (IPv4),
	"dns", "mtu", "peers": [{"key", "psk", "allowed", "endpoint": (host, port), "keepalive"}], "cheie_privata",
	"port", "full" (any peer has 0.0.0.0/0)}."""
	greseli, note = [], []
	sectiune = None
	interfata = {}
	peers = []
	nr_interfete = 0
	vazute_ignorate = set()
	if "\x00" in text:
		return {"ok": False, "greseli": [_("Fișierul nu este text.")], "note": [], "curat": "", "peers": []}
	for rand in text.lstrip("\ufeff").replace("\r\n", "\n").split("\n"):
		r = rand.split("#", 1)[0].strip()
		if not r:
			continue
		if r.startswith("["):
			s = r.lower()
			if s == "[interface]":
				nr_interfete += 1
				if nr_interfete == 2:
					greseli.append(_("Rândul %s nu este bun.") % r[:30])
				sectiune = "interface"
			elif s == "[peer]":
				sectiune = "peer"
				peers.append({})
			else:
				greseli.append(_("Rândul %s nu este bun.") % ascunde(r)[:30])
				sectiune = "?"
			continue
		if "=" not in r:
			greseli.append(_("Rândul %s nu este bun.") % ascunde(r)[:30])
			continue
		cheie, valoare = [x.strip() for x in r.split("=", 1)]
		k = cheie.lower()
		if k in CHEI_WG_REFUZATE:
			greseli.append(_("Directiva %s nu este primită: %s.") % (cheie[:40], _(_PROGRAME)))
			continue
		if k in CHEI_WG_IGNORATE:
			vazute_ignorate.add(cheie[:40])
			continue
		if sectiune == "interface":
			if k == "privatekey":
				if not _cheieWg(valoare):
					greseli.append(_("Cheia %s nu este bună.") % cheie)
				interfata["privatekey"] = valoare
			elif k == "address":
				adrese = []
				for a in valoare.split(","):
					a = a.strip()
					try:
						x = ipaddress.ip_interface(a)
					except ValueError:
						greseli.append(_("Adresa %s nu este bună.") % a[:50])
						continue
					if x.version == 4:
						adrese.append(str(x))
				interfata["adrese"] = interfata.get("adrese", []) + adrese
			elif k == "dns":
				dns = []
				for a in valoare.split(","):
					a = a.strip()
					try:
						if ipaddress.ip_address(a).version == 4:
							dns.append(a)
					except ValueError:
						pass
				interfata["dns"] = interfata.get("dns", []) + dns
			elif k == "mtu":
				if not _intreg(1280, 9000)(valoare):
					greseli.append(_("Rândul %s nu este bun.") % cheie)
				else:
					interfata["mtu"] = int(valoare)
			elif k == "listenport":
				if not _PORT(valoare):
					greseli.append(_("Rândul %s nu este bun.") % cheie)
				else:
					interfata["port"] = valoare
			else:
				greseli.append(_("Directiva %s nu este primită: %s.") % (cheie[:40], _(_NECUNOSCUTA)))
		elif sectiune == "peer":
			p = peers[-1]
			if k == "publickey":
				if not _cheieWg(valoare):
					greseli.append(_("Cheia %s nu este bună.") % cheie)
				p["cheie"] = valoare
			elif k == "presharedkey":
				if not _cheieWg(valoare):
					greseli.append(_("Cheia %s nu este bună.") % cheie)
				p["psk"] = valoare
			elif k == "allowedips":
				retele = []
				for a in valoare.split(","):
					a = a.strip()
					try:
						retele.append(str(ipaddress.ip_network(a, strict=False)))
					except ValueError:
						greseli.append(_("Adresa %s nu este bună.") % a[:50])
				p["permise"] = p.get("permise", []) + retele
			elif k == "endpoint":
				e = _desparteEndpoint(valoare)
				if e is None:
					greseli.append(_("Adresa serverului nu este bună: %s") % valoare[:60])
				p["endpoint"] = e
			elif k == "persistentkeepalive":
				if valoare.lower() != "off" and not _intreg(0, 65535)(valoare):
					greseli.append(_("Rândul %s nu este bun.") % cheie)
				else:
					p["keepalive"] = "0" if valoare.lower() == "off" else valoare
			else:
				greseli.append(_("Directiva %s nu este primită: %s.") % (cheie[:40], _(_NECUNOSCUTA)))
		else:
			greseli.append(_("Rândul %s nu este bun.") % cheie[:30])
	if not interfata.get("privatekey"):
		greseli.append(_("În fișier lipsește %s.") % "PrivateKey")
	if not interfata.get("adrese"):
		greseli.append(_("În fișier lipsește %s.") % "Address (IPv4)")
	if not peers:
		greseli.append(_("În fișier lipsește %s.") % "[Peer]")
	for p in peers:
		if not p.get("cheie"):
			greseli.append(_("În fișier lipsește %s.") % "PublicKey")
		if not p.get("permise"):
			greseli.append(_("În fișier lipsește %s.") % "AllowedIPs")
		if not p.get("endpoint"):
			greseli.append(_("În fișier lipsește %s.") % "Endpoint")
	if vazute_ignorate:
		note.append(_("Rutarea și DNS-ul le alege receptorul (lăsate deoparte: %s).") % ", ".join(sorted(vazute_ignorate))[:200])
	plin = any(r == "0.0.0.0/0" for p in peers for r in p.get("permise", []))
	curat = ["# HD Satelit VPN: copia verificata a fisierului %s" % _numeCurat(nume), "[Interface]"]
	if interfata.get("privatekey"):
		curat.append("PrivateKey = %s" % interfata["privatekey"])
	if interfata.get("adrese"):
		curat.append("Address = %s" % ", ".join(interfata["adrese"]))
	if interfata.get("dns"):
		curat.append("DNS = %s" % ", ".join(interfata["dns"]))
	if interfata.get("mtu"):
		curat.append("MTU = %d" % interfata["mtu"])
	if interfata.get("port"):
		curat.append("ListenPort = %s" % interfata["port"])
	for p in peers:
		curat.append("")
		curat.append("[Peer]")
		if p.get("cheie"):
			curat.append("PublicKey = %s" % p["cheie"])
		if p.get("psk"):
			curat.append("PresharedKey = %s" % p["psk"])
		if p.get("permise"):
			curat.append("AllowedIPs = %s" % ", ".join(p["permise"]))
		if p.get("endpoint"):
			g, pt = p["endpoint"]
			curat.append("Endpoint = %s:%s" % (("[%s]" % g) if ":" in g else g, pt))
		if p.get("keepalive"):
			curat.append("PersistentKeepalive = %s" % p["keepalive"])
	return {"ok": not greseli, "greseli": greseli, "note": note, "curat": "\n".join(curat) + "\n",
		"adrese": interfata.get("adrese", []), "dns": interfata.get("dns", []), "mtu": interfata.get("mtu"),
		"peers": peers, "port": interfata.get("port", ""), "plin": plin,
		"remote": [(p["endpoint"][0], p["endpoint"][1], "udp") for p in peers if p.get("endpoint")]}


def textSetconf(analiza, endpointuri):
	"""Text for `wg setconf` (only wg keys; Address, DNS and MTU are set by the receiver), with resolved server
	addresses (`endpointuri`: {(host, port): ip})."""
	r = ["[Interface]", "PrivateKey = %s" % analiza["cheie_privata"]] if analiza.get("cheie_privata") else ["[Interface]"]
	if analiza.get("port"):
		r.append("ListenPort = %s" % analiza["port"])
	for key, value in (analiza.get("amneziawg") or {}).items():
		r.append("%s = %s" % (key, value))
	for p in analiza["peers"]:
		r += ["", "[Peer]", "PublicKey = %s" % p["cheie"]]
		if p.get("psk"):
			r.append("PresharedKey = %s" % p["psk"])
		r.append("AllowedIPs = %s" % ", ".join(p["permise"]))
		g, pt = p["endpoint"]
		ip = endpointuri.get((g, pt), g)
		r.append("Endpoint = %s:%s" % (("[%s]" % ip) if ":" in ip else ip, pt))
		if p.get("keepalive"):
			r.append("PersistentKeepalive = %s" % p["keepalive"])
	return "\n".join(r) + "\n"


def cheiePrivataWg(text):
	for rand in text.replace("\r\n", "\n").split("\n"):
		r = rand.split("#", 1)[0].strip()
		if r.lower().replace(" ", "").startswith("privatekey="):
			return r.split("=", 1)[1].strip()
	return ""


def tintaProbaWg(analiza):
	"""IPv4 destination of a peer without keepalive, without local or special addresses."""
	locale = {ipaddress.ip_interface(a).ip for a in analiza["adrese"]}
	for peer in analiza["peers"]:
		if int(peer.get("keepalive") or "0"):
			continue
		for prefix in peer["permise"]:
			retea = ipaddress.ip_network(prefix)
			if retea.version != 4:
				continue
			candidati = list(analiza["dns"]) + list(DNS_REZERVA)
			candidati += [str(retea.network_address + (1 if retea.prefixlen < 31 else 0))]
			candidati += [str(retea.broadcast_address - (1 if retea.prefixlen < 31 else 0))]
			for text in candidati:
				ip = ipaddress.ip_address(text)
				if ip not in retea or ip in locale or ip.is_loopback or ip.is_multicast or ip.is_link_local or \
						int(ip) < 0x01000000 or int(ip) >= 0xF0000000:
					continue
				if retea.prefixlen < 31 and ip == retea.broadcast_address:
					continue
				return str(ip)
	return ""


def probaWg(adresa):
	"""Sends an ICMP echo only through WireGuard, without waiting for a response."""
	adresa = _ipv4(adresa)
	if not adresa:
		return 1
	s = None
	try:
		s = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
		s.settimeout(1)
		s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, (INTERFATA_WG + "\0").encode("ascii"))
		# Echo request, checksum, identifier and sequence; no user data.
		s.sendto(b"\x08\x00\xf7\xff\x00\x00\x00\x00", (adresa, 0))
		return 0
	except OSError:
		return 1
	finally:
		if s is not None:
			s.close()


def _initiazaWg(analiza, netns):
	"""A silent peer requests initial traffic, including upon restart from settings."""
	tinta = tintaProbaWg(analiza)
	if tinta:
		pre = [PROGRAM_IP, "netns", "exec", NETNS] if netns else []
		cod, _text = _ruleaza(pre + [PYTHON, os.path.abspath(__file__), "wireguard-proba", tinta], 5)
		if cod:
			jurnal("WireGuard: proba initiala nu a putut trimite prin interfata VPN")


# ---------------------------------------------------------------- profiles (imported servers)

_PROTO_IN_NUME = re.compile(r"(?i)^(tcp|udp)[0-9]*\Z")


def titluDinNume(nume, proto=""):
	"""Romania.Bucharest.UDP.ovpn -> "Romania, Bucharest (UDP)"; protocol from name or provided."""
	baza = os.path.basename((nume or "").replace("\\", "/"))
	baza = re.sub(r"(?i)\.(ovpn|conf)\Z", "", baza)
	bucati = [b for b in re.split(r"[._\s\-]+", baza) if b]
	pr = ""
	rest = []
	for b in bucati:
		if _PROTO_IN_NUME.match(b):
			pr = pr or b[:3].lower()
			continue
		rest.append(b)
	pr = pr or (proto or "")[:3].lower()
	if not rest:
		rest = [baza or "VPN"]
	titlu = rest[0] if len(rest) == 1 else "%s, %s" % (rest[0], " ".join(rest[1:]))
	if pr in ("tcp", "udp"):
		titlu += " (%s)" % pr.upper()
	return titlu[:80]


# ---------------------------------------------------------------- server country (only from text, without network)
# Country names and codes come from HdsVpnFurnizori.COUNTRIES (same in the provider screen without files). Known
# formats: ro50.nordvpn.com.udp.ovpn, nordvpn-ro50.conf, ro-buh-wg-001.conf, de-fra.prod.surfshark.com,
# Romania.Bucharest.UDP.ovpn, united_kingdom.ovpn, uk-london.privacy.network. A single two-letter code (my.vpn.org) is not
# taken: it would too often be a false match.
_TARA_CU_CIFRE = re.compile(r"^([a-z]{2})\d+\Z")
_ORAS_SCURT = re.compile(r"^(?:[a-z]{3}|\d+)\Z")


def _furnizoriModul():
	try:
		from Components import HdsVpnFurnizori
		return HdsVpnFurnizori
	except Exception:
		return None


def _codBun(F, cod):
	cod = F.codTara(cod)
	return cod if cod in F._TARA else ""


def _bucati(text):
	"""Words of a filename or title, lowercase and without diacritics (Elveția -> elvetia)."""
	text = unicodedata.normalize("NFKD", u"%s" % (text or ""))
	text = "".join(c for c in text if not unicodedata.combining(c))
	baza = os.path.basename(text.replace("\\", "/"))
	baza = re.sub(r"(?i)\.(ovpn|conf|json)\Z", "", baza)
	return [b for b in re.split(r"[^a-z0-9]+", baza.lower()) if b]


_NUME_TARI = {"cheie": None, "nume": {}}


def _numeTari(F):
	"""{nume_tara: code}: English names (PIA files), Romanian ones and those in the receiver's language (files
	made by HdsVpnFurnizori: NordVPN.Germania.Berlin.ovpn)."""
	cheie = F.numeTara("de")
	if _NUME_TARI["cheie"] != cheie:
		nume = dict(F._ENGLEZA)
		for cod, _en, ro in F.TARI:
			for n in (ro, F.numeTara(cod)):
				b = "_".join(_bucati(n))
				if b:
					nume.setdefault(b, cod)
		_NUME_TARI.update(cheie=cheie, nume=nume)
	return _NUME_TARI["nume"]


def _taraDinBucati(F, bucati, prima_singura=False):
	nume = _numeTari(F)
	for n in (3, 2, 1):
		for i in range(len(bucati) - n + 1):
			cod = nume.get("_".join(bucati[i:i + n]))
			if cod and _codBun(F, cod):
				return _codBun(F, cod)
	for b in bucati:
		m = _TARA_CU_CIFRE.match(b)
		if m and _codBun(F, m.group(1)):
			return _codBun(F, m.group(1))
	# ro-buh-wg-001, us-nyc, de-fra: two letters followed by a short city or number
	if prima_singura and len(bucati) >= 2 and len(bucati[0]) == 2 and _ORAS_SCURT.match(bucati[1]):
		return _codBun(F, bucati[0])
	return ""


def taraProfil(p):
	"""Server country code (ro, de, gb...) from server address, filename or title; "" when not
	visible. No network requests."""
	F = _furnizoriModul()
	if F is None:
		return ""
	for g in p.get("gazde") or []:
		gazda = str(g).rpartition(":")[0] or str(g)
		if re.match(r"^[\d.]+\Z", gazda) or ":" in gazda:
			continue
		eticheta = gazda.lower().split(".")[0]
		cod = _taraDinBucati(F, [b for b in re.split(r"[^a-z0-9]+", eticheta) if b], prima_singura=True)
		if cod:
			return cod
	for t in (p.get("nume_fisier"), p.get("titlu")):
		cod = _taraDinBucati(F, _bucati(t), prima_singura=True)
		if cod:
			return cod
	return ""


def numeTara(cod):
	"""Country name in receiver's language; without code: "Other servers"."""
	F = _furnizoriModul()
	if not cod or F is None:
		return _("Alte servere")
	return F.numeTara(cod)


def ordineServere(lista):
	"""Servers by country (after country name, those without country at the end), then by title."""
	nume = {}
	for p in lista:
		c = p.get("tara") or ""
		if c not in nume:
			nume[c] = numeTara(c).lower()
	return sorted(lista, key=lambda p: (not p.get("tara"), nume[p.get("tara") or ""], p.get("titlu", "").lower(), p["id"]))


def tariServere(lista):
	"""[{"code", "name", "nr", "first"}] for the given servers (already in ordineServere)."""
	tari = []
	for p in lista:
		c = p.get("tara") or ""
		if tari and tari[-1]["cod"] == c:
			tari[-1]["nr"] += 1
			continue
		tari.append({"cod": c, "nume": numeTara(c), "nr": 1, "primul": p["id"]})
	return tari


_INDEX = {"semn": None, "lista": []}


def _semnFisier(cale):
	try:
		st = os.stat(_cale(cale))
		return (st.st_ino, st.st_size, st.st_mtime_ns)
	except OSError:
		return None


def profiluri():
	"""List of imported servers: [{"id", "title", "type", "group", "file", "hosts", "proto", "cere_cont", "cipher",
	"data_ciphers", "nobind"}], by title; read again only when profiluri.json has changed."""
	semn = _semnFisier(CALE_INDEX)
	if semn != _INDEX["semn"]:
		date = _citesteJson(CALE_INDEX) or {}
		lista = [p for p in (date.get("profiluri") or []) if isinstance(p, dict) and re.match(r"^[0-9a-f]{12}\Z",
			str(p.get("id", ""))) and p.get("fel") in FELURI and re.match(
			r"^[0-9a-f]{12}\.(ovpn|conf|json)\Z", str(p.get("fisier", ""))) and isinstance(p.get("titlu"), str)]
		for p in lista:
			p["tara"] = taraProfil(p)
		_INDEX["lista"] = lista
		_INDEX["semn"] = semn
	return list(_INDEX["lista"])


def profiluriGrup(grup):
	return [p for p in profiluri() if p.get("grup") == grup]


def profil(id_profil):
	for p in profiluri():
		if p["id"] == id_profil:
			return p
	return None


def _scrieIndex(lista):
	_dosar(DOSAR)
	lista = sorted(lista, key=lambda p: (p.get("titlu", "").lower(), p["id"]))
	_scrieAtomic(CALE_INDEX, json.dumps({"profiluri": lista}, ensure_ascii=False, indent=0), 0o600)
	_INDEX["semn"] = None


def _caleProfil(p):
	return "%s/%s" % (DOSAR_PROFILURI, p["fisier"])


def textProfil(p):
	return _citeste(_caleProfil(p), MAX_FISIER * 2) or ""


def _membriArhiva(nume, date, greseli):
	"""(name, bytes) from zip archive, with size limits; archives within archives are not opened."""
	rez = []
	try:
		with zipfile.ZipFile(io.BytesIO(date)) as z:
			total = 0
			for info in z.infolist()[:MAX_MEMBRI]:
				if info.is_dir() or info.file_size > MAX_FISIER:
					continue
				n = info.filename.replace("\\", "/")
				if n.lower().endswith(".zip") or "/." in "/" + n:
					continue
				total += info.file_size
				if total > MAX_ARHIVA:
					greseli.append(_("Arhiva %s este prea mare; s-a citit numai începutul ei.") % _numeCurat(nume))
					break
				rez.append((n, z.read(info)))
	except (zipfile.BadZipFile, OSError, ValueError, RuntimeError, NotImplementedError):
		greseli.append(_("Arhiva %s nu se poate deschide.") % _numeCurat(nume))
	return rez


def _endpointNordvpn(a, nume):
	"""Update only endpoint hosts in validated WireGuard text, including copies edited after import."""
	gazde = {}
	for peer in a["peers"]:
		g, port = peer["endpoint"]
		server = gazdaNordvpn(g, nume)
		if server:
			gazde[g.lower()] = server
			peer["endpoint"] = (server, port)
			a["nord_oras"] = g
	if gazde:
		a["remote"] = [(g, port, "udp") for g, port in (p["endpoint"] for p in a["peers"])]
		a["curat"] = re.sub(r"(?im)^([ \t]*Endpoint[ \t]*=[ \t]*)([^:\s]+)(?=:)",
			lambda m: m[1] + gazde.get(m[2].lower(), m[2]), a["curat"])


def _adreseProfil(a):
	remote = [list(r) for r in a["remote"][:16]]
	date = {"remote": remote, "gazde": ["%s:%s" % (r[0], r[1]) for r in remote]}
	if a.get("nord_oras"):
		date["nord_oras"] = a["nord_oras"]
	return date


def _migreazaNordvpn():
	"""Upgrade saved copies before autoconnect. Keep IDs and unrelated index records intact."""
	date = _citesteJson(CALE_INDEX)
	if not isinstance(date, dict) or not isinstance(date.get("profiluri"), list):
		return
	schimbat = False
	for p in date["profiluri"]:
		if not isinstance(p, dict) or p.get("fel") != "wireguard":
			continue
		nume = p.get("nume_fisier")
		if not isinstance(nume, str) or not _NORD_SERVER.match(nume) or not re.fullmatch(
				r"[0-9a-f]{12}\.conf", str(p.get("fisier", ""))):
			continue
		if p.get("nord_oras"):
			continue
		text = _citeste(_caleProfil(p), MAX_FISIER * 2 + 1)
		if not text or "\ufffd" in text or len(text.encode("utf-8")) > MAX_FISIER * 2:
			continue
		a = analizeazaWg(text)
		if not a["ok"]:
			continue
		a["curat"] = text
		_endpointNordvpn(a, nume)
		# A power loss may leave the corrected file with the old index.
		if not a.get("nord_oras"):
			vechi = [str(g).rpartition(":")[::2] for g in p.get("gazde") or []]
			vechi.extend(r[:2] for r in p.get("remote") or [] if isinstance(r, list) and len(r) == 3)
			for oras, port in vechi:
				if (gazdaNordvpn(oras, nume), port, "udp") in a["remote"]:
					a["nord_oras"] = oras
					break
		if not a.get("nord_oras"):
			continue
		if a["curat"] != text:
			try:
				_scrieAtomic(_caleProfil(p), a["curat"], 0o600)
			except OSError as e:
				jurnal("WireGuard: NordVPN profile write failed (%s)" % e.errno)
				continue
		p.update(_adreseProfil(a))
		schimbat = True
	if schimbat:
		_scrieAtomic(CALE_INDEX, json.dumps(date, ensure_ascii=False, indent=0), 0o600)
		_INDEX["semn"] = None


def _refaProfil(lista, id_p, a):
	"""The profile `id_p` from `lista` gets the content of the import again when its file differs (or is missing): the
	file, its hosts and remotes in the index entry. True when something was written."""
	p = next((x for x in lista if x.get("id") == id_p), None)
	if p is None or not p.get("fisier"):
		return False
	cale = _caleProfil(p)
	adrese = _adreseProfil(a) if a.get("remote") else {}
	if _citeste(cale) == a["curat"]:
		if not a.get("nord_oras") or all(p.get(k) == v for k, v in adrese.items()):
			return False
	else:
		_dosar(DOSAR)
		_dosar(DOSAR_PROFILURI)
		_scrieAtomic(cale, a["curat"], 0o600)
	p.update(adrese)
	return True


def _areAmnezia(text):
	return bool(re.search(r"(?im)^\s*(?:Jc|Jmin|Jmax|[SH][1-4]|I[1-5]|HeaderProtectionKey|ContentPaddingAddition|RandomTrailers|DisableCookies|RekeyAfterTime|RekeyTimeout|RejectAfterTime|KeepaliveTimeout|MaxHandshakeAttempts)\s*=", text or ""))


def importa(fisiere, grup):
	"""Imports files (list of (name, bytes)): .ovpn, .conf, .zip and files alongside (.crt, .key, .pem...).
	(success, message, {"added", "la_fel", "refused", "reasons"})."""
	if not grupCunoscut(grup):
		return False, _("Alege întâi furnizorul."), {}
	greseli = []
	desfacute = []
	for nume, date in fisiere:
		if nume.lower().endswith(".zip"):
			desfacute += _membriArhiva(nume, date, greseli)
		elif len(date) <= MAX_FISIER:
			desfacute.append((nume, date))
		else:
			greseli.append(_("Fișierul %s este prea mare.") % _numeCurat(nume))
	alaturi = {}
	principale = []
	for nume, date in desfacute:
		text = date.decode("utf-8", "replace")
		n = nume.replace("\\", "/").rsplit("/", 1)[-1]
		if n.lower().endswith((".ovpn", ".conf")):
			principale.append((nume, text))
		else:
			nn = _numeAlaturi(n)
			if nn:
				alaturi[nn] = text
	if not principale:
		return False, _("Nu am găsit niciun fișier .ovpn sau .conf."), {"motive": greseli[:3]}
	lista = profiluri()
	ids = set(p["id"] for p in lista)
	titluri = set(p["titlu"] for p in lista if p.get("grup") == grup)
	adaugate = la_fel = refuzate = refacute = 0
	motive = list(greseli)
	ids_rez = []
	feluri = feluriGrup(grup)
	for nume, text in principale[:MAX_MEMBRI]:
		este_wg = "[interface]" in text.lower()
		este_awg = este_wg and (grup == "amneziawg" or _areAmnezia(text))
		fel_fisier = "amneziawg" if este_awg else "wireguard" if este_wg else "openvpn"
		if fel_fisier not in feluri:
			refuzate += 1
			motive.append(_("%s: this is an AmneziaWG profile; select AmneziaWG.") % _numeCurat(nume) if este_awg else
				_("%s: e un fișier WireGuard; alege furnizorul WireGuard.") % _numeCurat(nume) if este_wg else
				_("%s: e un fișier OpenVPN; alege un furnizor cu fișiere OpenVPN.") % _numeCurat(nume))
			continue
		if este_awg:
			from Components import HdsAmneziaWG
			a = HdsAmneziaWG.analyze(text, nume)
		else:
			a = analizeazaWg(text, nume) if este_wg else analizeazaOvpn(text, alaturi, nume)
		if not a["ok"]:
			refuzate += 1
			motive.append("%s: %s" % (_numeCurat(nume), a["greseli"][0]))
			continue
		id_p = hashlib.sha1(("%s\n%s" % (grup, a["curat"])).encode("utf-8")).hexdigest()[:12]
		# Hash the original clean copy so reimport still finds a migrated profile.
		if fel_fisier == "wireguard":
			_endpointNordvpn(a, nume)
		if id_p in ids:
			# same server twice (in archive and sidecar, or added before) is counted once
			if id_p not in ids_rez:
				la_fel += 1
				ids_rez.append(id_p)
				# AS205: the profile file on the receiver may have been changed since the first import; the imported
				# file is the one the user wants, so it is written again (same id, same title)
				if _refaProfil(lista, id_p, a):
					refacute += 1
			continue
		if len(lista) >= MAX_PROFILURI:
			refuzate += 1
			motive.append(_("Sunt deja %d servere; șterge din ele.") % MAX_PROFILURI)
			break
		titlu = titluDinNume(nume, a.get("proto", ""))
		baza, k = titlu, 2
		while titlu in titluri:
			titlu = "%s %d" % (baza, k)
			k += 1
		p = {"id": id_p, "titlu": titlu, "fel": fel_fisier, "grup": grup,
			"fisier": "%s.%s" % (id_p, "conf" if este_wg else "ovpn"), "nume_fisier": _numeCurat(nume),
			"proto": a.get("proto", "udp"),
			"cere_cont": bool(a.get("cere_cont")), "cipher": a.get("cipher", ""), "data_ciphers": bool(a.get("data_ciphers")),
			"nobind": a.get("nobind", True), "plin": a.get("plin", True), "adaugat": int(time.time())}
		_dosar(DOSAR)
		_dosar(DOSAR_PROFILURI)
		p.update(_adreseProfil(a))
		_scrieAtomic(_caleProfil(p), a["curat"], 0o600)
		lista.append(p)
		ids.add(id_p)
		titluri.add(titlu)
		ids_rez.append(id_p)
		adaugate += 1
	if adaugate or refacute:
		_scrieIndex(lista)
	if refacute:
		jurnal("import %s: %d profiluri schimbate pe receptor scrise din nou din fisierul importat" % (grup, refacute))
	parti = []
	if adaugate:
		parti.append(_("Servere adăugate: %d.") % adaugate)
	if la_fel:
		parti.append(_("Erau deja: %d.") % la_fel)
	if refuzate:
		parti.append(_("Nepotrivite: %d.") % refuzate)
	if motive:
		parti.append(motive[0])
	jurnal("import %s: %d adaugate, %d la fel, %d refuzate %s" % (grup, adaugate, la_fel, refuzate, motive[:3]))
	return bool(adaugate or la_fel), " ".join(parti) or _("Nimic de adăugat."), {"adaugate": adaugate,
		"la_fel": la_fel, "refuzate": refuzate, "motive": motive[:5], "ids": ids_rez}


def stergeProfil(id_profil):
	lista = profiluri()
	p = profil(id_profil)
	if p is None:
		return False, _("Serverul nu mai există.")
	if setari()["pornit"] and setari()["profil"] == id_profil:
		return False, _("Oprește întâi VPN-ul.")
	_sterge(_caleProfil(p))
	_sterge(_caleSecret(p))
	_scrieIndex([x for x in lista if x["id"] != id_profil])
	if setari()["profil"] == id_profil:
		salveazaSetari(profil="")
	return True, _("Serverul %s a fost șters.") % p["titlu"]


def stergeGrup(grup):
	s = setari()
	if s["pornit"] and s["furnizor"] == grup:
		return False, _("Oprește întâi VPN-ul.")
	lista = profiluri()
	pastrate = []
	n = 0
	for p in lista:
		if p.get("grup") == grup:
			_sterge(_caleProfil(p))
			_sterge(_caleSecret(p))
			n += 1
		else:
			pastrate.append(p)
	_scrieIndex(pastrate)
	if profil(s["profil"]) is None:
		salveazaSetari(profil="")
	return True, _("Servere șterse: %d.") % n


# ---------------------------------------------------------------- new protocols: recognition and profiles

# Shadowsocks: only AEAD methods (ss-local); old ones (streams without authentication) are rejected with their reason
METODE_SS = ("aes-128-gcm", "aes-192-gcm", "aes-256-gcm", "chacha20-ietf-poly1305", "xchacha20-ietf-poly1305")
METODE_SS_VECHI = ("rc4", "rc4-md5", "table", "aes-128-cfb", "aes-192-cfb", "aes-256-cfb", "aes-128-ctr", "aes-192-ctr",
	"aes-256-ctr", "camellia-128-cfb", "camellia-192-cfb", "camellia-256-cfb", "bf-cfb", "cast5-cfb", "des-cfb",
	"idea-cfb", "rc2-cfb", "seed-cfb", "salsa20", "chacha20", "chacha20-ietf")
# OpenConnect: --protocol
PROTOCOALE_OC = ("anyconnect", "gp", "nc", "pulse", "fortinet", "f5", "array")
# access fields for new protocols (stored in <id>.secret, 0600)
CAMPURI = ("nume", "parola", "psk")
MAX_SECRET = 256
EXT_ALATURI = (".crt", ".pem", ".cer", ".der", ".key", ".ca")
_URL_OC = re.compile(r"^https://([A-Za-z0-9](?:[A-Za-z0-9.\-]{0,251}[A-Za-z0-9])?)(?::(\d{1,5}))?"
	r"(/[A-Za-z0-9._~\-/%=&+,;@!$]{0,200})?\Z")
# account name for IKEv2 and L2TP (goes into config files): no quotes, spaces or syntax signs
_NUME_CONT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@+\-=]{0,127}\Z")
_ID_IKE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@\-]{0,200}\Z")
_PIN_OC = re.compile(r"^pin-sha256:[A-Za-z0-9+/]{43}=\Z")
_PROPUNERE = re.compile(r"^[a-z0-9]+(?:[-_][a-z0-9]+)*(?:,[a-z0-9]+(?:[-_][a-z0-9]+)*){0,15}\Z")
_PEM_CERT = re.compile(r"-----BEGIN CERTIFICATE-----\s+[A-Za-z0-9+/=\s]{40,32768}?-----END CERTIFICATE-----")
_DOCTYPE_PLIST = re.compile(r'<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1\.0//EN" '
	r'"http://www\.apple\.com/DTDs/PropertyList-1\.0\.dtd">')


def _secretBun(x, maxim=MAX_SECRET):
	"""Password or pre-shared key: single-line text, no control characters."""
	return isinstance(x, str) and 0 < len(x) <= maxim and all(ord(c) >= 0x20 and ord(c) != 0x7f for c in x)


def _titluCurat(text, rezerva):
	t = re.sub(r"[\x00-\x1f\x7f<>]", "", "%s" % (text or "")).strip()[:80]
	return t or rezerva


def _textPlist(text):
	"""plist XML from a .mobileconfig (and from the signed one, where it is in the middle of a binary block), or ""."""
	a = text.find("<?xml")
	if a < 0:
		a = text.find("<plist")
	b = text.find("</plist>")
	if a < 0 or b < a:
		return ""
	return text[a:b + 8]


def recunoaste(text, nume=""):
	"""VPN type by content (and, where not possible, by name): "openvpn", "wireguard", "ikev2" (.sswan,
	.mobileconfig IKEv2), "l2tp" (.mobileconfig L2TP), "openconnect" (https server address), "shadowsocks"
	(ss:// or JSON config) or "" if not recognized."""
	t = (text or "").lstrip("﻿").strip()
	n = (nume or "").lower()
	if not t:
		return ""
	if "[interface]" in t.lower():
		if _areAmnezia(t):
			return "amneziawg"
	if re.match(r"(?i)^ss://", t):
		return "shadowsocks"
	if n.endswith(".mobileconfig") or "<plist" in t[:65536]:
		x = _textPlist(t)
		if re.search(r"<key>VPNType</key>\s*<string>IKEv2</string>", x):
			return "ikev2"
		if re.search(r"<key>VPNType</key>\s*<string>L2TP</string>", x):
			return "l2tp"
		return ""
	if t.startswith("{"):
		try:
			d = json.loads(t)
		except ValueError:
			return ""
		if isinstance(d, dict):
			if isinstance(d.get("remote"), dict) and str(d.get("type", "")).startswith("ikev2"):
				return "ikev2"
			if isinstance(d.get("servers"), list) or ("server" in d and ("password" in d or "method" in d)):
				return "shadowsocks"
		return ""
	if re.search(r"(?im)^\s*\[interface\]", t) and re.search(r"(?im)^\s*\[peer\]", t):
		return "wireguard"
	if n.endswith(".ovpn") or re.search(r"(?im)^\s*(?:client\s*$|remote\s+\S|dev\s+tun|<ca>\s*$)", t):
		return "openvpn"
	if "\n" not in t and _URL_OC.match(t):
		return "openconnect"
	return ""


def _b64Text(text):
	s = re.sub(r"\s", "", text).replace("-", "+").replace("_", "/")
	s += "=" * (-len(s) % 4)
	return base64.b64decode(s, validate=True).decode("utf-8")


def _pemDinDer(date):
	b = base64.b64encode(date).decode("ascii")
	return "-----BEGIN CERTIFICATE-----\n%s\n-----END CERTIFICATE-----" % "\n".join(b[i:i + 64] for i in range(0, len(b), 64))


def certificateDin(text):
	"""PEM certificates from text (BEGIN/END CERTIFICATE blocks, verified as base64), at most 8."""
	rez = []
	for m in _PEM_CERT.finditer(text or ""):
		corp = re.sub(r"\s", "", m.group(0)[len("-----BEGIN CERTIFICATE-----"):-len("-----END CERTIFICATE-----")])
		try:
			der = base64.b64decode(corp, validate=True)
		except (binascii.Error, ValueError):
			continue
		if der[:1] == b"\x30" and len(der) > 64:
			rez.append(_pemDinDer(der))
		if len(rez) >= 8:
			break
	return rez


def _greseala(fel, text):
	return {"ok": False, "fel": fel, "greseli": [text], "note": [], "profiluri": []}


def _analizaBuna(fel, profiluri, note=None):
	return {"ok": bool(profiluri), "fel": fel, "greseli": [] if profiluri else [_("Nimic de adăugat.")],
		"note": note or [], "profiluri": profiluri}


def _profilSs(server, port, metoda, parola, titlu):
	"""A verified Shadowsocks profile or (None, reason)."""
	if not _gazdaBuna(server) or not _PORT(str(port)):
		return None, _("Adresa serverului nu este bună: %s") % ("%s" % server)[:60]
	metoda = ("%s" % metoda).lower()
	if metoda in METODE_SS_VECHI:
		return None, _("Metoda %s este veche și nesigură; cere furnizorului una nouă (aes-256-gcm sau "
			"chacha20-ietf-poly1305).") % metoda
	if metoda not in METODE_SS:
		return None, _("Metoda %s nu este cunoscută.") % metoda[:40]
	secrete = {}
	campuri = ["parola"]
	if parola:
		if not _secretBun(parola):
			return None, _("Parola nu este bună (cel mult %d semne, pe un singur rând).") % MAX_SECRET
		secrete["parola"] = parola
	return {"titlu": _titluCurat(titlu, "Shadowsocks, %s" % server), "date": {"server": server, "port": str(port),
		"metoda": metoda}, "secrete": secrete, "campuri": campuri, "remote": [(server, str(port), "tcp")]}, ""


def _ssDinUri(uri):
	"""(server, port, method, password, title) from ss:// (SIP002 or old form, all in base64), or (None, reason)."""
	try:
		from urllib.parse import unquote
	except ImportError:
		from urllib import unquote
	rest = uri.strip()[5:]
	titlu = ""
	if "#" in rest:
		rest, eticheta = rest.split("#", 1)
		titlu = unquote(eticheta)
	interogare = ""
	if "?" in rest:
		rest, interogare = rest.split("?", 1)
	rest = rest.rstrip("/")
	if re.search(r"(?i)(^|[&;])plugin=", interogare):
		return None, _("Directiva %s nu este primită: %s.") % ("plugin", _(_PROGRAME))
	try:
		if "@" in rest:
			info, gazda = rest.rsplit("@", 1)
			info = unquote(info)
			if ":" not in info:
				info = _b64Text(info)
		else:
			info, gazda = _b64Text(rest).rsplit("@", 1)
	except (ValueError, binascii.Error, UnicodeDecodeError):
		return None, _("Adresa ss:// nu este bună.")
	if ":" not in info:
		return None, _("Adresa ss:// nu este bună.")
	metoda, parola = info.split(":", 1)
	e = _desparteEndpoint(gazda)
	if e is None:
		return None, _("Adresa serverului nu este bună: %s") % gazda[:60]
	return (e[0], e[1], metoda, parola, titlu), ""


def analizeazaSs(text, nume=""):
	"""Shadowsocks: ss:// (one or more, one per line), ss-local JSON config or SIP008 list {"servers":
	[...]}. Each server becomes a profile."""
	t = (text or "").lstrip("﻿").strip()
	profiluri, greseli = [], []
	if t.lower().startswith("ss://"):
		for rand in t.split():
			if not rand.lower().startswith("ss://"):
				continue
			x, motiv = _ssDinUri(rand)
			if x is None:
				greseli.append(motiv)
				continue
			p, motiv = _profilSs(*x)
			(profiluri.append(p) if p else greseli.append(motiv))
	else:
		try:
			d = json.loads(t)
		except ValueError:
			return _greseala("shadowsocks", _("Fișierul nu este text."))
		lista = d.get("servers") if isinstance(d, dict) and isinstance(d.get("servers"), list) else [d]
		for x in lista[:MAX_MEMBRI]:
			if not isinstance(x, dict):
				continue
			if x.get("plugin"):
				greseli.append(_("Directiva %s nu este primită: %s.") % ("plugin", _(_PROGRAME)))
				continue
			p, motiv = _profilSs(str(x.get("server", "")), str(x.get("server_port", "")), str(x.get("method", "")),
				x.get("password") if isinstance(x.get("password"), str) else "", str(x.get("remarks") or x.get("tag") or ""))
			(profiluri.append(p) if p else greseli.append(motiv))
	rez = _analizaBuna("shadowsocks", profiluri)
	if greseli:
		rez["greseli"] = greseli + (rez["greseli"] if not profiluri else [])
		rez["ok"] = bool(profiluri)
	return rez


def _profilIkev2(server, port="500", id_server="", auth="eap", ca=None, nume="", parola="", psk="", ike="", esp="",
		id_local="", titlu=""):
	"""A verified IKEv2 profile or (None, reason). `auth`: "eap" (username and password, server with certificate), "psk"
	(pre-shared key) or "psk-eap"."""
	if not _gazdaBuna(server or ""):
		return None, _("Adresa serverului nu este bună: %s") % ("%s" % server)[:60]
	if not _PORT(str(port or "500")):
		return None, _("Rândul %s nu este bun.") % "port"
	id_server = id_server or server
	if not _ID_IKE.match(id_server):
		return None, _("Rândul %s nu este bun.") % "RemoteIdentifier"
	if id_local and not _ID_IKE.match(id_local):
		return None, _("Rândul %s nu este bun.") % "LocalIdentifier"
	for x in (ike, esp):
		if x and not _PROPUNERE.match(x):
			return None, _("Rândul %s nu este bun.") % x[:40]
	if auth not in ("eap", "psk", "psk-eap"):
		return None, _("Autentificarea cu certificatul clientului (.p12) nu este primită încă. Folosește numele și "
			"parola.")
	campuri = (["psk"] if auth.startswith("psk") else []) + (["nume", "parola"] if auth.endswith("eap") else [])
	secrete = {}
	if nume:
		if not _NUME_CONT.match(nume):
			return None, _("Numele nu este bun (litere, cifre și . _ @ + - =, cel mult 128).")
		secrete["nume"] = nume
	for cheie, v in (("parola", parola), ("psk", psk)):
		if v:
			if not _secretBun(v):
				return None, _("Parola nu este bună (cel mult %d semne, pe un singur rând).") % MAX_SECRET
			secrete[cheie] = v
	date = {"server": server, "port": str(port or "500"), "id_server": id_server, "auth": auth, "ca": list(ca or [])[:8],
		"ike": ike or "", "esp": esp or "", "id_local": id_local or ""}
	return {"titlu": _titluCurat(titlu, "IKEv2, %s" % server), "date": date, "secrete": secrete, "campuri": campuri,
		"remote": [(server, str(port or "500"), "udp")]}, ""


def analizeazaSswan(text, ca=None):
	"""strongSwan profile for Android (.sswan, JSON)."""
	try:
		d = json.loads((text or "").lstrip("﻿"))
	except ValueError:
		return _greseala("ikev2", _("Fișierul nu este text."))
	if not isinstance(d, dict) or not isinstance(d.get("remote"), dict):
		return _greseala("ikev2", _("Fișierul nu are serverul (remote)."))
	r = d["remote"]
	tip = str(d.get("type", ""))
	auth = {"ikev2-eap": "eap", "ikev2-eap-only": "eap"}.get(tip, "cert")
	ca = list(ca or [])
	if isinstance(r.get("cert"), str):
		try:
			ca.append(_pemDinDer(base64.b64decode(r["cert"], validate=True)))
		except (binascii.Error, ValueError):
			return _greseala("ikev2", _("Lipsește certificatul serverului (ca)."))
	local = d.get("local") if isinstance(d.get("local"), dict) else {}
	p, motiv = _profilIkev2(str(r.get("addr", "")), str(r.get("port") or "500"), str(r.get("id") or ""), auth, ca,
		nume=str(local.get("eap_id") or ""), ike=str(d.get("ike-proposal") or ""), esp=str(d.get("esp-proposal") or ""),
		titlu=str(d.get("name") or ""))
	return _analizaBuna("ikev2", [p]) if p else _greseala("ikev2", motiv)


def _plist(text):
	"""Dictionary of a .mobileconfig (XML), with the received Apple DOCTYPE and any other DOCTYPE or ENTITY rejected."""
	x = _textPlist(text)
	if not x:
		return None
	x = _DOCTYPE_PLIST.sub("", x, count=1)
	if "<!DOCTYPE" in x or "<!ENTITY" in x:
		return None
	try:
		import plistlib
	except ImportError:
		return "fara plistlib"
	try:
		return plistlib.loads(x.encode("utf-8"))
	except Exception:
		return None


def _sirPlist(x):
	if isinstance(x, bytes):
		return x.decode("utf-8", "replace")
	return x if isinstance(x, str) else ""


def analizeazaMobileconfig(text, ca=None):
	"""Apple profile (.mobileconfig) with IKEv2 or L2TP VPN; root certificates in it (com.apple.security.root, .pem,
	.pkcs1) are taken as authorities for the server."""
	d = _plist(text)
	if d == "fara plistlib":
		return _greseala("ikev2", _("Profilurile .mobileconfig nu se pot citi pe acest receptor. Scrie datele de mână."))
	if not isinstance(d, dict):
		return _greseala("ikev2", _("Fișierul nu este un profil .mobileconfig bun."))
	continut = [x for x in (d.get("PayloadContent") or []) if isinstance(x, dict)]
	ca = list(ca or [])
	for x in continut:
		if x.get("PayloadType") in ("com.apple.security.root", "com.apple.security.pem", "com.apple.security.pkcs1"):
			v = x.get("PayloadContent")
			if isinstance(v, bytes) and v[:1] == b"\x30":
				ca.append(_pemDinDer(v))
			elif isinstance(v, (bytes, str)):
				ca += certificateDin(_sirPlist(v))
	profiluri, greseli, fel = [], [], "ikev2"
	for x in continut:
		if x.get("PayloadType") != "com.apple.vpn.managed":
			continue
		titlu = str(x.get("UserDefinedName") or x.get("PayloadDisplayName") or "")
		if x.get("VPNType") == "IKEv2" and isinstance(x.get("IKEv2"), dict):
			k = x["IKEv2"]
			metoda = str(k.get("AuthenticationMethod") or "None")
			eap = bool(k.get("ExtendedAuthEnabled"))
			auth = {"None": "eap", "SharedSecret": "psk-eap" if eap else "psk"}.get(metoda, "cert")
			p, motiv = _profilIkev2(str(k.get("RemoteAddress") or ""), "500", str(k.get("RemoteIdentifier") or ""), auth,
				ca, nume=str(k.get("AuthName") or "") if auth.endswith("eap") else "",
				parola=str(k.get("AuthPassword") or "") if auth.endswith("eap") else "",
				psk=_sirPlist(k.get("SharedSecret")) if auth.startswith("psk") else "",
				id_local=str(k.get("LocalIdentifier") or "") if auth.startswith("psk") else "", titlu=titlu)
			(profiluri.append(p) if p else greseli.append(motiv))
		elif x.get("VPNType") == "L2TP" and isinstance(x.get("PPP"), dict):
			fel = "l2tp"
			ppp, sec = x["PPP"], x.get("IPSec") if isinstance(x.get("IPSec"), dict) else {}
			p, motiv = _profilL2tp(str(ppp.get("CommRemoteAddress") or ""), str(ppp.get("AuthName") or ""),
				str(ppp.get("AuthPassword") or ""), _sirPlist(sec.get("SharedSecret")), titlu)
			(profiluri.append(p) if p else greseli.append(motiv))
		elif x.get("VPNType"):
			greseli.append(_("Felul %s din profil nu este primit.") % str(x.get("VPNType"))[:20])
	rez = _analizaBuna(fel, profiluri)
	if greseli and not profiluri:
		rez["greseli"] = greseli
	return rez


def _profilL2tp(server, nume="", parola="", psk="", titlu=""):
	if not _gazdaBuna(server or ""):
		return None, _("Adresa serverului nu este bună: %s") % ("%s" % server)[:60]
	secrete = {}
	if nume:
		if not _NUME_CONT.match(nume):
			return None, _("Numele nu este bun (litere, cifre și . _ @ + - =, cel mult 128).")
		secrete["nume"] = nume
	for cheie, v in (("parola", parola), ("psk", psk)):
		if v:
			if not _secretBun(v):
				return None, _("Parola nu este bună (cel mult %d semne, pe un singur rând).") % MAX_SECRET
			secrete[cheie] = v
	return {"titlu": _titluCurat(titlu, "L2TP, %s" % server), "date": {"server": server}, "secrete": secrete,
		"campuri": ["psk", "nume", "parola"], "remote": [(server, "500", "udp")]}, ""


def _profilOc(adresa, protocol="anyconnect", grup="", pin="", nume="", parola="", titlu=""):
	"""A verified OpenConnect profile or (None, reason). `adresa`: https://server[:port][/path] or server name."""
	adresa = (adresa or "").strip()
	if adresa and not adresa.lower().startswith("https://"):
		adresa = "https://" + adresa.split("://", 1)[-1]
	m = _URL_OC.match(adresa)
	if not m or not _gazdaBuna(m.group(1)) or (m.group(2) and not _PORT(m.group(2))):
		return None, _("Adresa serverului nu este bună: %s") % adresa[:60]
	protocol = (protocol or "anyconnect").lower()
	if protocol not in PROTOCOALE_OC:
		return None, _("Rândul %s nu este bun.") % "protocol"
	if grup and not _sigur(grup):
		return None, _("Rândul %s nu este bun.") % "authgroup"
	if pin and not _PIN_OC.match(pin):
		return None, _("Rândul %s nu este bun.") % "servercert"
	secrete = {}
	if nume:
		if not _campBun(nume):
			return None, _("Numele nu este bun (cel mult %d semne, pe un singur rând).") % MAX_CAMP_CONT
		secrete["nume"] = nume
	if parola:
		if not _secretBun(parola):
			return None, _("Parola nu este bună (cel mult %d semne, pe un singur rând).") % MAX_SECRET
		secrete["parola"] = parola
	port = m.group(2) or "443"
	return {"titlu": _titluCurat(titlu, "OpenConnect, %s" % m.group(1)), "date": {"url": adresa, "server": m.group(1),
		"port": port, "protocol": protocol, "grup": grup or "", "pin": pin or ""}, "secrete": secrete,
		"campuri": ["nume", "parola"], "remote": [(m.group(1), port, "tcp")]}, ""


def analizeaza(fel, text, nume="", ca=None):
	"""Analysis of a `fel`-type text (new protocols): {"ok", "type", "errors", "notes", "profiles"}."""
	if fel == "shadowsocks":
		return analizeazaSs(text, nume)
	if fel in ("ikev2", "l2tp"):
		if _textPlist(text):
			return analizeazaMobileconfig(text, ca)
		return analizeazaSswan(text, ca)
	if fel == "openconnect":
		p, motiv = _profilOc((text or "").strip())
		return _analizaBuna(fel, [p]) if p else _greseala(fel, motiv)
	return _greseala(fel, _("Felul %s nu este cunoscut.") % fel)


def analizeazaCampuri(campuri, ca=None):
	"""Manually entered data (screen, web page, HdsVpnFurnizori): {"type", "server", "name", "password", "psk",
	"protocol", "group", "id_server", "port", "method", "title"}."""
	c = dict((k, ("%s" % v).strip() if k not in ("parola", "psk") else "%s" % v) for k, v in (campuri or {}).items()
		if v is not None)
	fel = c.get("fel", "")
	server = c.get("server", "")
	if fel == "openconnect":
		p, motiv = _profilOc(server, c.get("protocol") or "anyconnect", c.get("grup", ""), c.get("pin", ""),
			c.get("nume", ""), c.get("parola", ""), c.get("titlu", ""))
	elif fel == "ikev2":
		auth = "psk-eap" if c.get("psk") and c.get("nume") else ("psk" if c.get("psk") else "eap")
		p, motiv = _profilIkev2(server, c.get("port") or "500", c.get("id_server", ""), auth, ca, c.get("nume", ""),
			c.get("parola", ""), c.get("psk", ""), titlu=c.get("titlu", ""))
	elif fel == "l2tp":
		p, motiv = _profilL2tp(server, c.get("nume", ""), c.get("parola", ""), c.get("psk", ""), c.get("titlu", ""))
	elif fel == "shadowsocks":
		gazda, port = server, c.get("port", "")
		e = _desparteEndpoint(server)
		if e:
			gazda, port = e
		p, motiv = _profilSs(gazda, port or "8388", c.get("metoda") or "chacha20-ietf-poly1305", c.get("parola", ""),
			c.get("titlu", ""))
	else:
		return _greseala(fel, _("Alege felul VPN-ului."))
	return _analizaBuna(fel, [p]) if p else _greseala(fel, motiv)


def _caleSecret(p):
	return "%s/%s.secret" % (DOSAR_PROFILURI, p["id"])


def dateProfil(p):
	"""Data (no secrets) of a new protocol profile, from <id>.json."""
	return _citesteJson(_caleProfil(p), MAX_FISIER * 4) or {}


def secreteProfil(p):
	"""Access data of the profile (only for startup; also put in the list of hidden log texts)."""
	d = _citesteJson(_caleSecret(p), 8192) or {}
	rez = dict((k, d[k]) for k in CAMPURI if isinstance(d.get(k), str) and d[k])
	_SECRETE.update(rez.values())
	return rez


def campuriLipsa(p):
	"""What the user still needs to enter for profile `p` (dict or id) to start: list from "name", "password", "psk"."""
	if isinstance(p, str):
		p = profil(p)
	if p is None:
		return []
	if p["fel"] == "openvpn":
		return ["nume", "parola"] if (p.get("cere_cont") and not areCont()) else []
	if p["fel"] == "wireguard":
		return []
	d = _citesteJson(_caleSecret(p), 8192) or {}
	return [c for c in (p.get("campuri") or []) if c in CAMPURI and not (isinstance(d.get(c), str) and d[c])]


def _campBunPentru(fel, cheie, v):
	if cheie == "nume":
		if fel in ("ikev2", "l2tp"):
			return bool(_NUME_CONT.match(v or "")), _("Numele nu este bun (litere, cifre și . _ @ + - =, cel mult 128).")
		return _campBun(v), _("Numele nu este bun (cel mult %d semne, pe un singur rând).") % MAX_CAMP_CONT
	return _secretBun(v), _("Parola nu este bună (cel mult %d semne, pe un singur rând).") % MAX_SECRET


def salveazaSecrete(id_profil, **campuri):
	"""Name, password or pre-shared key of a profile (0600, next to it; for OpenVPN the shared account). Only provided keys are
	changed. (success, message)."""
	p = profil(id_profil)
	if p is None:
		return False, _("Serverul nu mai există.")
	campuri = dict((k, v) for k, v in campuri.items() if v is not None)
	if p["fel"] == "openvpn":
		return salveazaCont(campuri.get("nume", ""), campuri.get("parola", ""))
	if p["fel"] == "wireguard":
		return False, _("WireGuard nu are nume și parolă: cheia e în fișier.")
	for k, v in campuri.items():
		if k not in CAMPURI:
			return False, _("Rândul %s nu este bun.") % k[:20]
		if k == "nume":
			v = campuri[k] = v.strip()
		bun, motiv = _campBunPentru(p["fel"], k, v)
		if not bun:
			return False, motiv
	d = _citesteJson(_caleSecret(p), 8192) or {}
	d = dict((k, d[k]) for k in CAMPURI if isinstance(d.get(k), str))
	d.update(campuri)
	_SECRETE.update(v for v in campuri.values() if v)
	_dosar(DOSAR)
	_dosar(DOSAR_PROFILURI)
	_scrieAtomic(_caleSecret(p), json.dumps(d), 0o600)
	jurnal("datele de acces ale serverului %s au fost salvate" % p["id"])
	return True, _("Datele de acces sunt salvate. Nu se mai arată nicăieri.")


def salveazaSecreteGrup(grup, fel, **campuri):
	"""Same access data on all profiles of the `fel` type in the group (HdsVpnFurnizori: provider account)."""
	n = 0
	for p in profiluriGrup(grup):
		if p["fel"] == fel and fel not in FELURI_FISIER:
			reusit, mesaj = salveazaSecrete(p["id"], **campuri)
			if not reusit:
				return False, mesaj
			n += 1
	return True, _("Datele de acces sunt salvate. Nu se mai arată nicăieri.") if n else _("Nimic de adăugat.")


def _salveazaProfilNou(grup, fel, x, lista, ids, titluri, nume_fisier=""):
	"""Put a new protocol profile on the receiver (analysis `x`); (id, new)."""
	date = dict(x["date"], fel=fel)
	id_p = hashlib.sha1(("%s\n%s" % (grup, json.dumps(date, sort_keys=True))).encode("utf-8")).hexdigest()[:12]
	if id_p in ids:
		return id_p, False
	titlu, baza, k = x["titlu"], x["titlu"], 2
	while titlu in titluri:
		titlu = "%s %d" % (baza, k)
		k += 1
	p = {"id": id_p, "titlu": titlu, "fel": fel, "grup": grup, "fisier": "%s.json" % id_p,
		"nume_fisier": _numeCurat(nume_fisier or titlu), "gazde": ["%s:%s" % (r[0], r[1]) for r in x["remote"]][:16],
		"proto": x["remote"][0][2] if x["remote"] else "udp", "remote": [list(r) for r in x["remote"]][:16],
		"cere_cont": "parola" in x["campuri"], "campuri": [c for c in x["campuri"] if c in CAMPURI], "plin": True,
		"adaugat": int(time.time())}
	_dosar(DOSAR)
	_dosar(DOSAR_PROFILURI)
	_scrieAtomic(_caleProfil(p), json.dumps(date, ensure_ascii=False), 0o600)
	lista.append(p)
	ids.add(id_p)
	titluri.add(titlu)
	return id_p, True


def _grupPentru(fel, grup, s):
	if grup and grupCunoscut(grup) and fel in feluriGrup(grup):
		return grup
	if fel in feluriGrup(s["furnizor"]):
		return s["furnizor"]
	return GRUP_FEL[fel]


def adaugaVpn(fisiere=(), text="", campuri=None, grup=None):
	"""Add VPN: files (list of (name, bytes), and .zip archives), a pasted text or manually written data (`campuri`,
	see analizeazaCampuri), recognized by content. Group: `grup` if it accepts the type, otherwise the chosen
	provider if it accepts it, otherwise the type group (GRUP_FEL). Name, password and common key from `campuri` are
	put on the added profiles. With VPN off, the first added server becomes the chosen one. (success, message, {"ids",
	"missing", "type", "group", "added", "la_fel", "refused", "reasons"})."""
	campuri = dict(campuri or {})
	s = setari()
	greseli = []
	desfacute = []
	for nume, date in fisiere or ():
		if nume.lower().endswith(".zip"):
			desfacute += _membriArhiva(nume, date, greseli)
		elif len(date) <= MAX_FISIER:
			desfacute.append((nume, date))
		else:
			greseli.append(_("Fișierul %s este prea mare.") % _numeCurat(nume))
	if text and text.strip():
		if len(text) > MAX_FISIER:
			greseli.append(_("Fișierul %s este prea mare.") % "text")
		else:
			desfacute.append(("", text.encode("utf-8")))
	alaturi, ca = {}, []
	principale = []
	for nume, date in desfacute:
		n = nume.replace("\\", "/").rsplit("/", 1)[-1]
		t = date.decode("utf-8", "replace")
		fel = recunoaste(t, n)
		if fel:
			principale.append((nume, t, fel))
			continue
		if n.lower().endswith(EXT_ALATURI):
			nn = _numeAlaturi(n)
			if date[:1] == b"\x30" and len(date) > 64:
				t = _pemDinDer(date)
			if nn:
				alaturi[nn] = t
			ca += certificateDin(t)
		elif n.lower().endswith((".ovpn", ".conf", ".sswan", ".mobileconfig", ".json", ".txt")) or not nume:
			greseli.append(_("%s: nu recunosc felul VPN-ului din el.") % (_numeCurat(nume) if nume else _("Textul")))
	manual = not principale and campuri.get("fel") in FELURI and bool(campuri.get("server"))
	if not principale and not manual:
		return False, (greseli[0] if greseli else _("Nu am găsit niciun VPN în ce ai dat.")), {"motive": greseli[:5],
			"ids": [], "lipsesc": []}
	lista = profiluri()
	ids = set(p["id"] for p in lista)
	adaugate = la_fel = refuzate = 0
	ids_noi, motive = [], list(greseli)
	grupuri_folosite = []
	pe_grupuri = {}
	for nume, t, fel in principale[:MAX_MEMBRI]:
		if fel in FELURI_FISIER:
			pe_grupuri.setdefault(_grupPentru(fel, grup, s), []).append((nume or "VPN.ovpn", t.encode("utf-8")))
	for g, lot in sorted(pe_grupuri.items()):
		alaturi_lot = [(n, v.encode("utf-8")) for n, v in sorted(alaturi.items())]
		reusit, mesaj, d = importa(lot + alaturi_lot, g)
		adaugate += d.get("adaugate", 0)
		la_fel += d.get("la_fel", 0)
		refuzate += d.get("refuzate", 0)
		motive += d.get("motive", [])
		ids_noi += [i for i in d.get("ids", []) if i not in ids_noi]
		if d.get("ids"):
			grupuri_folosite.append(g)
	lista = profiluri()
	ids = set(p["id"] for p in lista)
	analize = []
	for nume, t, fel in principale[:MAX_MEMBRI]:
		if fel not in FELURI_FISIER:
			analize.append((nume, fel, analizeaza(fel, t, nume, ca)))
	if manual:
		analize.append(("", campuri["fel"], analizeazaCampuri(campuri, ca)))
	schimbat = False
	for nume, fel, a in analize:
		fel = a.get("fel") or fel
		cap, motiv_cap = capabil(fel)
		if cap == "nu":
			refuzate += 1
			motive.append(motiv_cap)
			continue
		if not a["ok"]:
			refuzate += 1
			motive.append(("%s: %s" % (_numeCurat(nume), a["greseli"][0])) if nume else a["greseli"][0])
			continue
		g = _grupPentru(fel, grup, s)
		titluri = set(p["titlu"] for p in lista if p.get("grup") == g)
		for x in a["profiluri"]:
			if len(lista) >= MAX_PROFILURI:
				refuzate += 1
				motive.append(_("Sunt deja %d servere; șterge din ele.") % MAX_PROFILURI)
				break
			id_p, nou = _salveazaProfilNou(g, fel, x, lista, ids, titluri, nume)
			schimbat = schimbat or nou
			adaugate += 1 if nou else 0
			la_fel += 0 if nou else 1
			if id_p not in ids_noi:
				ids_noi.append(id_p)
			if x["secrete"]:
				# File data (ss://, .mobileconfig) is placed next to the profile; manually written data below.
				_scrieSecreteNoi(id_p, x["secrete"])
			if g not in grupuri_folosite:
				grupuri_folosite.append(g)
	if schimbat:
		_scrieIndex(lista)
	secrete_scrise = dict((k, campuri[k]) for k in CAMPURI if campuri.get(k))
	for id_p in ids_noi:
		p = profil(id_p)
		if p and secrete_scrise and p["fel"] not in ("wireguard",):
			if p["fel"] != "openvpn" or ("nume" in secrete_scrise and "parola" in secrete_scrise):
				reusit, mesaj = salveazaSecrete(id_p, **secrete_scrise)
				if not reusit:
					motive.append(mesaj)
	ales = profil(ids_noi[0]) if ids_noi else None
	if ales is not None and not s["pornit"]:
		salveazaSetari(furnizor=ales["grup"], profil=ales["id"])
	lipsesc = campuriLipsa(ales) if ales else []
	parti = []
	if ales is not None:
		parti.append(_("VPN adăugat: %s.") % ales["titlu"] if adaugate <= 1 else _("Servere adăugate: %d.") % adaugate)
		if adaugate == 0 and la_fel:
			parti = [_("Erau deja: %d.") % la_fel]
		if s["pornit"]:
			parti.append(_("Oprește VPN-ul ca să treci pe el."))
		elif lipsesc:
			parti.append(_("Mai scrie: %s.") % ", ".join(textCamp(c) for c in lipsesc))
		else:
			parti.append(_("Apasă VERDE ca să pornești VPN-ul."))
	if refuzate:
		parti.append(_("Nepotrivite: %d.") % refuzate)
	if motive and (refuzate or ales is None):
		parti.append(motive[0])
	jurnal("adauga: %d adaugate, %d la fel, %d refuzate %s" % (adaugate, la_fel, refuzate, motive[:3]))
	return ales is not None, " ".join(parti) or _("Nimic de adăugat."), {"ids": ids_noi, "lipsesc": lipsesc,
		"fel": ales["fel"] if ales else "", "grup": ales["grup"] if ales else "", "adaugate": adaugate, "la_fel": la_fel,
		"refuzate": refuzate, "motive": motive[:5]}


def _scrieSecreteNoi(id_p, secrete):
	p = profil(id_p) or {"id": id_p}
	d = _citesteJson(_caleSecret(p), 8192) or {}
	d.update(dict((k, v) for k, v in secrete.items() if k in CAMPURI and v))
	_SECRETE.update(v for v in secrete.values() if v)
	_dosar(DOSAR_PROFILURI)
	_scrieAtomic(_caleSecret(p), json.dumps(d), 0o600)


def textCamp(c):
	return {"nume": _("numele"), "parola": _("parola"), "psk": _("cheia comună (PSK)")}.get(c, c)


# ---------------------------------------------------------------- stick

LOCURI_MONTARE = ("/media/", "/run/media/", "/autofs/", "/mnt/")
FS_FARA_DISC = ("tmpfs", "ramfs", "devtmpfs", "proc", "sysfs", "overlay", "squashfs", "nfs", "nfs4", "cifs", "smb3")
DOSAR_STICK = ("hdsatelit", "vpn")


def _montari():
	lista = []
	for linie in (_citeste(CALE_MONTARI) or "").splitlines():
		parti = linie.split()
		if len(parti) >= 3:
			lista.append((parti[1].replace("\\040", " "), parti[2]))
	return lista


def _intrareFaraMajuscule(dosar, nume):
	try:
		for intrare in os.listdir(dosar):
			if intrare.lower() == nume:
				return os.path.join(dosar, intrare)
	except OSError:
		pass
	return None


def dosareStick():
	gasite = []
	for punct, fel in _montari():
		if fel in FS_FARA_DISC or not any(punct.startswith(loc) for loc in LOCURI_MONTARE):
			continue
		cale = _cale(punct)
		for nume in DOSAR_STICK:
			cale = _intrareFaraMajuscule(cale, nume) if cale else None
		if cale and os.path.isdir(cale) and cale not in gasite:
			gasite.append(cale)
	return gasite


def fisiereStick():
	"""(relative name, bytes) from hdsatelit/vpn folders (and one subfolder level, like TCP/ and UDP/ from archives)."""
	rez = []
	for dosar in dosareStick():
		for radacina, dosare, fisiere in os.walk(dosar):
			adancime = radacina[len(dosar):].count(os.sep)
			if adancime >= 1:
				dosare[:] = []
			dosare[:] = sorted(d for d in dosare if not d.startswith("."))
			for n in sorted(fisiere):
				if len(rez) >= MAX_MEMBRI or n.startswith("."):
					continue
				cale = os.path.join(radacina, n)
				try:
					marime = os.path.getsize(cale)
					if marime > (MAX_ARHIVA if n.lower().endswith(".zip") else MAX_FISIER):
						continue
					with open(cale, "rb") as f:
						rez.append((os.path.relpath(cale, dosar).replace(os.sep, "/"), f.read()))
				except (OSError, IOError):
					continue
	return rez


def importaDePeStick(grup):
	if not dosareStick():
		return False, _("Pe stick nu am găsit dosarul hdsatelit/vpn. Pune în el fișierele .ovpn, .conf sau arhiva .zip.")
	fisiere = fisiereStick()
	if not fisiere:
		return False, _("Dosarul hdsatelit/vpn de pe stick este gol.")
	reusit, mesaj, _d = importa(fisiere, grup)
	return reusit, mesaj


# All files of a provider at once (tamiciav7, LinuxSat 164122 #970264, 14.11.2026): without the hdsatelit/vpn folder,
# the search also goes into the root of the stick (or disk) and two levels of folders (provider archive unpacked
# on the computer: Provider/WireGuard/*.conf), only by files recognized as VPN: settings of another program, a picture or an
# archive with something else are not counted and do not end up in the log. The screen and page ask once: "Found N
# VPN servers... Add them all?", then adaugaDePeStick takes exactly the counted files.
ADANCIME_RADACINA = 2
MAX_VIZITATE = 5000
EXT_VPN = (".ovpn", ".conf", ".sswan", ".mobileconfig")
DOSARE_SARITE = ("system volume information", "$recycle.bin", "lost+found", "movie", "timeshift")
TERMEN_GASITE_S = 600
_GASITE_STICK = {}


def _radaciniStick():
	gasite = []
	for punct, fel in _montari():
		if fel in FS_FARA_DISC or not any(punct.startswith(loc) for loc in LOCURI_MONTARE):
			continue
		if os.path.isdir(_cale(punct)) and punct not in gasite:
			gasite.append(punct)
	return gasite


def _faraRadacina(cale):
	return cale[len(RADACINA):] if RADACINA and cale.startswith(RADACINA) else cale


def _citesteMic(cale, maxim):
	"""File bytes, only if it has at most `maximum` (size is found beforehand, without reading)."""
	try:
		if os.path.getsize(cale) > maxim:
			return None
		with open(cale, "rb") as f:
			return f.read(maxim + 1)[:maxim]
	except (OSError, IOError):
		return None


def _serverePrincipale(nume, date):
	"""Fingerprints (sha1 of content) of VPN files from `date`: one for a recognized file, one for each
	recognized member of a .zip archive; empty list for anything else."""
	n = nume.replace("\\", "/").rsplit("/", 1)[-1]
	if n.lower().endswith(".zip"):
		rez = []
		for nm, d in _membriArhiva(n, date, []):
			rez += _serverePrincipale(nm, d)
		return rez
	if recunoaste(date.decode("utf-8", "replace"), n):
		return [hashlib.sha1(date).hexdigest()]
	return []


def _amprenteArhivaPeDisc(cale):
	"""As _mainServers for a .zip archive on the stick, without reading it entirely: first the table of contents (only
	small .conf/.ovpn/.sswan/.mobileconfig members are read), so an archive with pictures or an image costs nothing."""
	rez = []
	try:
		if os.path.getsize(cale) > MAX_ARHIVA:
			return rez
		with zipfile.ZipFile(cale) as z:
			total = 0
			for info in z.infolist()[:MAX_MEMBRI]:
				n = info.filename.replace("\\", "/")
				if info.is_dir() or info.file_size > MAX_FISIER or not n.lower().endswith(EXT_VPN) or "/." in "/" + n:
					continue
				total += info.file_size
				if total > MAX_ARHIVA:
					break
				date = z.read(info)
				if recunoaste(date.decode("utf-8", "replace"), n.rsplit("/", 1)[-1]):
					rez.append(hashlib.sha1(date).hexdigest())
	except (zipfile.BadZipFile, OSError, IOError, ValueError, RuntimeError, NotImplementedError):
		return []
	return rez


def _candidatiRadacina(punct):
	"""(path, relative name) of files that can be VPN from the root of a stick and from ADANCIME_RADACINA folder
	levels, at most MAX_VIZITATE visited entries (a disk with recordings is not read entirely)."""
	rez = []
	vizitate = 0
	baza = _cale(punct)
	for radacina, dosare, fisiere in os.walk(baza):
		adancime = radacina[len(baza):].count(os.sep)
		dosare[:] = [] if adancime >= ADANCIME_RADACINA else sorted(d for d in dosare if not d.startswith((".", "$")) and
			d.lower() not in DOSARE_SARITE)
		for n in sorted(fisiere):
			vizitate += 1
			if vizitate > MAX_VIZITATE:
				return rez
			if n.startswith(".") or not n.lower().endswith(EXT_VPN + (".zip",) + EXT_ALATURI):
				continue
			cale = os.path.join(radacina, n)
			rez.append((cale, os.path.relpath(cale, baza).replace(os.sep, "/")))
		vizitate += len(dosare)
		if vizitate > MAX_VIZITATE:
			return rez
	return rez


def cautaStick():
	"""Search for VPN files on sticks and disks: {"servers": how many different servers, "where": locations (without
	root), "paths": [(path, relative name)]}. The hdsatelit/vpn folder has priority (everything in it, as before);
	without it, the root and its folders (_rootCandidates), only files recognized as VPN and certificates alongside.
	The result remains for adaugaDePeStick (TERMEN_GASITE_S)."""
	cai, unde, amprente = [], [], set()
	dosare = dosareStick()
	if dosare:
		for dosar in dosare:
			for radacina, subdosare, fisiere in os.walk(dosar):
				if radacina[len(dosar):].count(os.sep) >= 1:
					subdosare[:] = []
				subdosare[:] = sorted(d for d in subdosare if not d.startswith("."))
				for n in sorted(fisiere):
					if len(cai) < MAX_MEMBRI and not n.startswith("."):
						cale = os.path.join(radacina, n)
						cai.append((cale, os.path.relpath(cale, dosar).replace(os.sep, "/")))
			unde.append(_faraRadacina(dosar).replace(os.sep, "/"))
	else:
		for punct in _radaciniStick():
			# Adjacent certificates and keys (.crt, .key, .pem...) are taken ONLY when a recognized .ovpn from the
			# same folder mentions their name: the stick root may have keys for other programs, which are not read.
			alaturi, gasite, texte_ovpn = [], False, {}
			for cale, rel in _candidatiRadacina(punct):
				if rel.lower().endswith(EXT_ALATURI):
					alaturi.append((cale, rel))
					continue
				date = None
				if rel.lower().endswith(".zip"):
					servere = _amprenteArhivaPeDisc(cale)
				else:
					date = _citesteMic(cale, MAX_FISIER)
					servere = _serverePrincipale(rel, date) if date else []
				if servere and len(cai) < MAX_MEMBRI:
					cai.append((cale, rel))
					amprente.update(servere)
					gasite = True
					if date is not None and recunoaste(date.decode("utf-8", "replace"), rel) == "openvpn":
						d = os.path.dirname(cale)
						texte_ovpn[d] = texte_ovpn.get(d, "") + date.decode("utf-8", "replace").lower()
			if gasite:
				cai += [(c, r) for c, r in alaturi if r.rsplit("/", 1)[-1].lower() in texte_ovpn.get(
					os.path.dirname(c), "")][:64]
				unde.append(punct)
	if dosare:
		for cale, rel in cai:
			date = _citesteMic(cale, MAX_ARHIVA if rel.lower().endswith(".zip") else MAX_FISIER)
			if date:
				amprente.update(_serverePrincipale(rel, date))
	_GASITE_STICK.clear()
	_GASITE_STICK.update(servere=len(amprente), unde=", ".join(unde), cai=cai, ora=time.time(), stick=bool(
		dosare or _radaciniStick()))
	return {"servere": len(amprente), "unde": ", ".join(unde), "cai": list(cai), "stick": _GASITE_STICK["stick"]}


def uitaStick():
	_GASITE_STICK.clear()


def textIntrebareStick(g):
	return _("Am găsit %(n)d servere VPN pe stick (%(unde)s). Le adaug pe toate?") % {"n": g["servere"],
		"unde": g["unde"]}


def textNimicPeStick(g=None):
	if g is not None and not g.get("stick"):
		return _("Nu văd niciun stick sau disc. Pune stickul în receptor și încearcă din nou.")
	return _("Pe stick nu am găsit fișiere VPN. Pune fișierele .conf, .ovpn sau arhiva .zip a furnizorului în "
		"rădăcina stickului (sau în dosarul hdsatelit/vpn).")


def adaugaDePeStick(grup=None):
	"""Add VPN from stick: files found by cautaStick (those counted in the question, if asked recently), all at
	once, recognized by content (adaugaVpn); duplicates are not added a second time."""
	g = dict(_GASITE_STICK)
	if not g or time.time() - g.get("ora", 0) > TERMEN_GASITE_S:
		g = cautaStick()
	_GASITE_STICK.clear()
	if not g["servere"]:
		return False, textNimicPeStick(g)
	fisiere = []
	for cale, rel in g["cai"]:
		date = _citesteMic(cale, MAX_ARHIVA if rel.lower().endswith(".zip") else MAX_FISIER)
		if date is not None:
			fisiere.append((rel, date))
	if not fisiere:
		return False, textNimicPeStick(g)
	reusit, mesaj, _d = adaugaVpn(fisiere, grup=grup)
	return reusit, mesaj


# ---------------------------------------------------------------- settings and account

SETARI_IMPLICITE = {"furnizor": "hma", "profil": "", "mod": "navigator", "oprire_totala": False, "la_pornire": False,
	"pornit": False, "iptv": True, "adrese": [], "iconita_bara": False, "favorite": [], "recomandate": False, "pastreaza_tunel": False,
	"dns_tunel": False, "fixeaza_gazde": False, "program": False, "program_ora": "03:00", "program_minute": 60}
_ICONITA_BARA = False
# Bars that show the VPN badge register a callback here; it is called on the main loop when the option changes.
_OBSERVATORI_ICONITA = []


def _anuntaIconita():
	for f in list(_OBSERVATORI_ICONITA):
		try:
			from twisted.internet import reactor
			reactor.callFromThread(f)
		except Exception:
			pass


def felAles(s=None):
	"""Type of the chosen server (or provider, without a chosen server)."""
	s = s or setari()
	p = profil(s["profil"]) if s.get("profil") else None
	if p is not None and p.get("grup") == s["furnizor"]:
		return p["fel"]
	return felFurnizor(s["furnizor"])


def modEfectiv(s=None):
	"""Mode used: "navigator" only where the kernel has network namespaces; otherwise "all" (on Vu+ the navigator
	choice is not even shown). For L2TP (ppp interface does not move to NETNS) "navigator" left from the previous choice
	means "all": that is how the screen looks and how it starts (startup refuses otherwise, even if the screen said "All
	traffic"); the saved choice remains, for servers that can do "navigator"."""
	s = s or setari()
	if s["mod"] == "navigator" and not areNetns():
		return "tot"
	if s["mod"] == "navigator" and felAles(s) == "l2tp":
		return "tot"
	return s["mod"]


def moduriPosibile(fel=""):
	"""Modes shown: without "navigator" on kernels without namespaces and for L2TP (ppp interface does not move)."""
	return [m for m in MODURI if m != "navigator" or (areNetns() and fel != "l2tp")]


def adresaBuna(a):
	return bool(a) and len(a) <= 253 and _gazdaBuna(a) and ":" not in a


def setari():
	date = _citesteJson(CALE_SETARI) or {}
	s = dict(SETARI_IMPLICITE)
	if isinstance(date.get("furnizor"), str) and grupCunoscut(date["furnizor"]):
		s["furnizor"] = date["furnizor"]
	if isinstance(date.get("profil"), str) and re.match(r"^([0-9a-f]{12})?\Z", date["profil"]):
		s["profil"] = date["profil"]
	if date.get("mod") in MODURI:
		s["mod"] = date["mod"]
	for k in ("oprire_totala", "la_pornire", "pornit", "iptv", "iconita_bara", "recomandate", "pastreaza_tunel", "dns_tunel", "fixeaza_gazde", "program"):
		if isinstance(date.get(k), bool):
			s[k] = date[k]
	if isinstance(date.get("program_ora"), str) and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", date["program_ora"]):
		s["program_ora"] = date["program_ora"]
	if type(date.get("program_minute")) is int and 1 <= date["program_minute"] <= 1440:
		s["program_minute"] = date["program_minute"]
	if isinstance(date.get("adrese"), list):
		s["adrese"] = [a for a in date["adrese"] if isinstance(a, str) and adresaBuna(a)][:MAX_ADRESE]
	if isinstance(date.get("favorite"), list):
		s["favorite"] = list(dict.fromkeys(x for x in date["favorite"] if isinstance(x, str) and re.fullmatch(r"[0-9a-f]{12}", x)))[:MAX_MEMBRI]
	return s


def salveazaSetari(**schimbari):
	global _ICONITA_BARA
	s = setari()
	for k, v in schimbari.items():
		if k not in SETARI_IMPLICITE:
			raise KeyError(k)
		s[k] = v
	_dosar(DOSAR)
	_scrieAtomic(CALE_SETARI, json.dumps(s, ensure_ascii=False, sort_keys=True), 0o600)
	schimbata = _ICONITA_BARA != s["iconita_bara"]
	_ICONITA_BARA = s["iconita_bara"]
	if schimbata:
		_anuntaIconita()
	return s


def adreseDinText(text):
	"""(good addresses, bad ones) from a text with IPv4 names or addresses separated by spaces, commas, or lines."""
	bune, rele = [], []
	for a in re.split(r"[\s,;]+", text or ""):
		a = a.strip().lower()
		a = re.sub(r"^[a-z]+://", "", a).split("/", 1)[0]
		if not a:
			continue
		if adresaBuna(a):
			if a not in bune:
				bune.append(a)
		else:
			rele.append(a[:60])
	return bune[:MAX_ADRESE], rele


def contSalvat():
	"""Username and password exactly as used by OpenVPN."""
	linii = (_citeste(CALE_CONT, 1024) or "").split("\n")
	return {"nume": linii[0], "parola": linii[1] if len(linii) > 1 else ""}


def areCont():
	text = _citeste(CALE_CONT, 1024)
	return bool(text) and len(text.split("\n")) >= 2 and bool(text.split("\n")[0]) and bool(text.split("\n")[1])


def _campBun(x):
	return isinstance(x, str) and 0 < len(x) <= MAX_CAMP_CONT and all(0x20 <= ord(c) != 0x7f for c in x)


def salveazaCont(nume, parola):
	"""Account username and password (HMA or other OpenVPN provider), 0600, read only by openvpn."""
	nume = (nume or "").strip()
	if not _campBun(nume):
		return False, _("Numele nu este bun (cel mult %d semne, pe un singur rând).") % MAX_CAMP_CONT
	if not _campBun(parola or ""):
		return False, _("Parola nu este bună (cel mult %d semne, pe un singur rând).") % MAX_CAMP_CONT
	_SECRETE.update((nume, parola))
	_dosar(DOSAR)
	_scrieAtomic(CALE_CONT, "%s\n%s\n" % (nume, parola), 0o600)
	jurnal("contul a fost salvat")
	return True, _("Numele și parola sunt salvate. Nu se mai arată nicăieri.")


def stergeCont():
	_sterge(CALE_CONT)
	jurnal("contul a fost sters")
	return True, _("Numele și parola au fost șterse de pe receptor.")


def _secreteDinCont():
	text = _citeste(CALE_CONT, 1024) or ""
	_SECRETE.update(x for x in text.split("\n")[:2] if x)


# ---------------------------------------------------------------- routing

def comenziPornire(dev, servere, mod, oprire_totala, ales=(), retele=()):
	"""/sbin/ip commands (without program) that put the VPN into routing. `mode`: "all", "chosen", or "networks" (WireGuard
	with only some networks allowed: routes to them in the main table, like wg-quick)."""
	c = []
	if mod == "retele":
		for r in retele:
			c.append(["-4", "route", "replace", r, "dev", dev])
		return c
	c.append(["-4", "route", "replace", "default", "dev", dev, "table", TABELA])
	if oprire_totala:
		c.append(["-4", "route", "replace", "unreachable", "default", "metric", METRICA_BLOCARE, "table", TABELA])
	if mod == "tot":
		for ip in servere:
			c.append(["-4", "rule", "add", "to", ip + "/32", "lookup", "main", "priority", PRIO_SERVER])
		c.append(["-4", "rule", "add", "lookup", "main", "suppress_prefixlength", "0", "priority", PRIO_CASA])
		c.append(["-4", "rule", "add", "lookup", TABELA, "priority", PRIO_TOT])
		c.append(["-6", "route", "replace", "unreachable", RETEA_IPV6_INTERNET, "metric", "1"])
	else:
		for ip in ales:
			c.append(["-4", "rule", "add", "to", ip + "/32", "lookup", TABELA, "priority", PRIO_ALES])
	return c


def comenziBlocare(plan):
	"""Total shutdown without tunnel (while VPN is requested, but not working): same rules as at startup, and in TABLE
	only "unreachable default"; connection to plan servers and home network remain open."""
	c = [["-4", "route", "replace", "unreachable", "default", "metric", METRICA_BLOCARE, "table", TABELA]]
	if plan.get("mod") == "ales":
		return c + comenziReguliAles(plan.get("ales") or [])
	for ip in plan.get("servere") or []:
		c.append(["-4", "rule", "add", "to", ip + "/32", "lookup", "main", "priority", PRIO_SERVER])
	c.append(["-4", "rule", "add", "lookup", "main", "suppress_prefixlength", "0", "priority", PRIO_CASA])
	c.append(["-4", "rule", "add", "lookup", TABELA, "priority", PRIO_TOT])
	c.append(["-6", "route", "replace", "unreachable", RETEA_IPV6_INTERNET, "metric", "1"])
	return c


def aplicaBlocarea(plan):
	return aplicaComenzi(comenziBlocare(plan))


def comenziReguliAles(ales):
	return [["-4", "rule", "add", "to", ip + "/32", "lookup", TABELA, "priority", PRIO_ALES] for ip in ales]


def _stergeReguli(prioritati, multe=0):
	"""Remove all rules with the given priorities. `multe`: how many PRIO_ALES rules the plan has; over
	MAX_COMENZI_UNA_CATE_UNA they are removed with a single `ip -force -batch` (otherwise thousands of programs started one after another,
	and the loop stopped at MAX_PROFILURI and left rules behind)."""
	for p in prioritati:
		if p == PRIO_ALES and multe > MAX_COMENZI_UNA_CATE_UNA:
			_batchIp([["-4", "rule", "del", "priority", p]] * (multe + 16))
			continue
		for _i in range(MAX_PROFILURI):
			if _ip("-4", "rule", "del", "priority", p)[0] != 0:
				break


def _batchIp(comenzi):
	"""/sbin/ip commands from a file (`ip -force -batch`): (code, how many failed). iproute2 does not accept global
	options in the file (a "-4 rule ..." line fails with Object "-4" is unknown, tested with iproute2 6.19): family (-4/-6)
	goes on the command line, one file for each family, in the order of commands. Code -1/255: ip without -batch."""
	grupuri = []
	for c in comenzi:
		fam = c[0] if c and c[0] in ("-4", "-6") else ""
		linie = " ".join(c[1:] if fam else c)
		if grupuri and grupuri[-1][0] == fam:
			grupuri[-1][1].append(linie)
		else:
			grupuri.append((fam, [linie]))
	cod_tot, cazute = 0, 0
	_dosar(DOSAR_RULARE)
	for fam, linii in grupuri:
		_scrieAtomic(CALE_BATCH_IP, "".join(x + "\n" for x in linii), 0o600)
		try:
			cod, text = _ruleaza([PROGRAM_IP] + ([fam] if fam else []) + ["-force", "-batch", _cale(CALE_BATCH_IP)],
				TIMP_PROGRAM_S * 4)
		finally:
			_sterge(CALE_BATCH_IP)
		if cod in (-1, 255):
			return cod, len(comenzi)
		n = len(re.findall(r"(?m)^Command failed", text or ""))
		if cod != 0 and not n:
			n = len(linii)
		cod_tot, cazute = cod_tot or cod, cazute + n
	return cod_tot, cazute


def _planAles():
	return len(_citestePlan().get("ales") or [])


def curataRetea(dns=True):
	"""Remove rules, VPN table, and IPv6 shutdown; restore the previous DNS (`dns`)."""
	_stergeReguli((PRIO_SERVER, PRIO_DNS, PRIO_CASA, PRIO_TOT, PRIO_ALES), _planAles())
	_ip("-4", "route", "flush", "table", TABELA)
	_ip("-6", "route", "del", "unreachable", RETEA_IPV6_INTERNET, "metric", "1")
	scoateHosts()
	if dns:
		refaDns()


def aplicaComenzi(comenzi):
	comenzi = list(comenzi)
	if len(comenzi) > MAX_COMENZI_UNA_CATE_UNA:
		cod, rele = _batchIp(comenzi)
		if cod not in (-1, 255) and rele < len(comenzi):
			if rele:
				jurnal("ip -batch: %d din %d comenzi au cazut" % (rele, len(comenzi)))
			return rele
		# ip without -batch, or none worked from the file: one by one, as before.
		jurnal("ip -batch nu merge (cod %s, %d cazute): comenzile una cate una" % (cod, rele))
	rele = 0
	for c in comenzi:
		cod, text = _ip(*c)
		if cod != 0:
			rele += 1
			jurnal("ip %s: %s" % (" ".join(c), text.strip()[:200]))
	return rele


# ---------------------------------------------------------------- DNS

def _caleResolv():
	return os.path.realpath(_cale(CALE_RESOLV))


def _dnsRetea():
	"""DNS from sources independent of the VPN's resolv.conf; local reads only."""
	try:
		from Components.HdsRetea import citesteDnsSalvat
		from Components.HdsStareRetea import legatura
	except ImportError:
		# --up/--down scripts are also started directly from the Components folder.
		from HdsRetea import citesteDnsSalvat
		from HdsStareRetea import legatura
	def valide(servere):
		return [s for s in servere if _ipv4(s) and not ipaddress.ip_address(s).is_unspecified and
			not ipaddress.ip_address(s).is_multicast][:3]
	salvate = valide(citesteDnsSalvat(_cale("/etc/enigma2/nameserversdns.conf")))
	if salvate:
		return salvate
	r = legatura(radacina=RADACINA)
	dev = r.get("interfata", "")
	# We do not collect DNS from a foreign tunnel, namespace, or an inactive interface.
	if not dev or dev in _INTERFETE_PROPRII or dev.startswith(("tun", "tap", "wg")) or r.get("fizic") is False:
		return []
	for baza in ("/run/resolvconf/interfaces/", "/var/run/resolvconf/interfaces/"):
		dhcp = _citeste(baza + dev + ".udhcpc", 65536) or ""
		servere = valide(serverePeDns(dhcp))
		if servere and not dhcp.startswith(TEXT_RESOLV):
			return servere
	return valide([r.get("poarta", "")])


def _dnsRamas():
	"""Our persistent header, without the volatile copy lost at reboot."""
	return not os.path.exists(_cale(CALE_RESOLV_INAINTE)) and _textResolv(CALE_RESOLV).startswith(TEXT_RESOLV)


def _dnsProfilSelectat():
	"""DNS declared by the chosen WireGuard profile, without resolutions or messages with its configuration."""
	p = profil(setari().get("profil"))
	if p and p.get("fel") in ("wireguard", "amneziawg"):
		return analizeazaWg(textProfil(p)).get("dns") or []
	return []


def _dnsDinainte(text, dns_vpn, rezerva=None):
	"""Keep independent DNS changes. Fall back to the clean snapshot before guessing the gateway."""
	candidati = {s for s in dns_vpn if _ipv4(s) and ipaddress.ip_address(s).is_private and
		not ipaddress.ip_address(s).is_loopback}
	servere = serverePeDns(text)
	if not candidati.intersection(servere) and (servere or rezerva is None):
		return text
	acasa = _dnsRetea()
	moarte = candidati.difference(acasa)
	def curata(date):
		return "".join(r for r in date.splitlines(True) if not moarte.intersection(serverePeDns(r)))
	rez = curata(text)
	if serverePeDns(rez):
		return rez
	if rezerva and not rezerva.startswith(TEXT_RESOLV):
		copie = curata(rezerva)
		if serverePeDns(copie):
			return copie
	rez = rez.removeprefix(TEXT_RESOLV)
	if rez and not rez.endswith("\n"):
		rez += "\n"
	if acasa:
		return rez + "".join("nameserver %s\n" % s for s in acasa)
	# Keep the retry marker until the network is ready.
	return TEXT_RESOLV + rez


def aplicaDns(servere):
	"""Put VPN DNS into resolv.conf; keep the previous one (once). True if written."""
	servere = [s for s in servere if s][:3] or list(DNS_REZERVA)
	nou = TEXT_RESOLV + "".join("nameserver %s\n" % s for s in servere)
	try:
		with open(_caleResolv(), "rb") as f:
			actual = f.read(65536).decode("utf-8", "replace")
	except (OSError, IOError):
		actual = None
	if actual == nou:
		return False
	if actual is None:
		actual = ""
	if not actual.startswith(TEXT_RESOLV):
		_dosar(DOSAR_RULARE)
		copie = _citeste(CALE_RESOLV_INAINTE) or ""
		_scrieAtomic(CALE_RESOLV_INAINTE, _dnsDinainte(actual, servere, copie), 0o600)
	_scrieAtomic(_caleResolv(), nou, 0o644, fara_radacina=True)
	return True


def refaDns():
	"""Restore home DNS even if a resolver update stripped our header."""
	inainte = _citeste(CALE_RESOLV_INAINTE)
	try:
		with open(_caleResolv(), "rb") as f:
			actual = f.read(65536).decode("utf-8", "replace")
	except (OSError, IOError):
		if inainte is None:
			return False
		actual = TEXT_RESOLV
	if inainte is None and vpnViu():
		return False
	marcat = actual.startswith(TEXT_RESOLV)
	if marcat and inainte is None:
		servere = _dnsRetea()
		# Preserve evidence for the next retry without querying an unreachable server.
		vechi = serverePeDns(actual.replace("\n# nameserver ", "\nnameserver "))
		refacut = "".join("nameserver %s\n" % s for s in servere) if servere else (
			TEXT_RESOLV + "".join("# nameserver %s\n" % s for s in vechi))
	else:
		# A missing file has no server list. Prefer the installed DNS over a newly selected profile.
		dns = serverePeDns(actual) if marcat else []
		if not dns:
			dns = (_citesteJson(CALE_SUS) or {}).get("dns_pus") or _dnsProfilSelectat()
		if marcat:
			refacut = _dnsDinainte(inainte, dns, "")
		else:
			refacut = _dnsDinainte(actual, dns, inainte)
	if actual != refacut:
		_scrieAtomic(_caleResolv(), refacut, 0o644, fara_radacina=True)
	if inainte is not None:
		_sterge(CALE_RESOLV_INAINTE)
	return (inainte is not None or actual != refacut) and bool(serverePeDns(refacut))


def dnsDinOpenvpn(mediu):
	"""IPv4 DNS provided by the server (foreign_option_N = "dhcp-option DNS x.x.x.x")."""
	rez = []
	for i in range(1, 64):
		v = mediu.get("foreign_option_%d" % i)
		if v is None:
			break
		parti = v.split()
		if len(parti) == 3 and parti[0] == "dhcp-option" and parti[1].upper() == "DNS":
			try:
				if ipaddress.ip_address(parti[2]).version == 4 and parti[2] not in rez:
					rez.append(parti[2])
			except ValueError:
				pass
	return rez


def _inRetele(ip, retele):
	try:
		a = ipaddress.ip_address(ip)
		return any(a in ipaddress.ip_network(r, strict=False) for r in retele)
	except ValueError:
		return False


def dnsDeTunel(plan, dns, retele=None):
	"""DNS servers to set in resolv.conf while the tunnel is up (base namespace); [] = keep local DNS. No "Use tunnel
	DNS" as before: full mode only, with tunnel DNS or DNS_REZERVA. With it (plan dns_tunel) and in the chosen
	mode; excluding servers that are the VPN server itself (connection to it goes out via the network card, so DNS to
	it cannot enter the tunnel). `retele` (WireGuard with only some networks): only DNS servers from allowed
	networks (WireGuard drops what is not in them), no fallback."""
	dns = [d for d in dns or [] if _ipv4(d)]
	if retele is not None:
		if not plan.get("dns_tunel"):
			return []
		return [d for d in dns if _inRetele(d, retele) and d not in (plan.get("servere") or [])][:3]
	if not plan.get("dns_tunel"):
		return (dns[:3] or list(DNS_REZERVA)) if plan.get("mod", "tot") == "tot" else []
	if plan.get("mod", "tot") not in ("tot", "ales"):
		return []
	return [d for d in dns if d not in (plan.get("servere") or [])][:3] or list(DNS_REZERVA)


def comenziDnsTunel(servere, dev="", retele=False):
	"""/sbin/ip commands that send DNS servers through the tunnel: PRIO_DNS rule to TABLE (before home network and chosen
	mode) or, for WireGuard with only some networks, /32 route through the interface."""
	if retele:
		return [["-4", "route", "replace", ip + "/32", "dev", dev] for ip in servere]
	return [["-4", "rule", "add", "to", ip + "/32", "lookup", TABELA, "priority", PRIO_DNS] for ip in servere]


def puneDnsTunel(plan, dns, dev, retele=None):
	"""DNS to tunnel `dev` is up (dnsDeTunel): rules (only with dns_tunel) and resolv.conf. Servers set."""
	servere = dnsDeTunel(plan, dns, retele)
	if servere and plan.get("dns_tunel"):
		aplicaComenzi(comenziDnsTunel(servere, dev, retele is not None))
	if servere:
		aplicaDns(servere)
	return servere


# ---------------------------------------------------------------- fixed addresses (Fix chosen host addresses)

# host -> [ip] fixed now in /etc/hosts (and passed through VPN), when they were last refreshed.
_FIXATE = {"perechi": {}, "cand": 0}


def _ipuriDinRaspuns(date, ident):
	"""IPv4 addresses (type A) from DNS response `date` to query `ident`; [] if it is not its response or an error."""
	if len(date) < 12:
		return []
	i, steaguri, qd, an = struct.unpack("!HHHH", date[:8])
	if i != ident or not steaguri & 0x8000 or steaguri & 0x000f:
		return []
	poz = 12

	def sari(poz):
		while poz < len(date):
			n = date[poz]
			if n == 0:
				return poz + 1
			if n & 0xc0 == 0xc0:
				return poz + 2
			poz += n + 1
		return len(date)

	for _q in range(qd):
		poz = sari(poz) + 4
	rez = []
	for _a in range(an):
		poz = sari(poz)
		if poz + 10 > len(date):
			break
		tip, _cls, _ttl, lung = struct.unpack("!HHIH", date[poz:poz + 10])
		poz += 10
		if tip == 1 and lung == 4 and poz + 4 <= len(date):
			ip = socket.inet_ntoa(date[poz:poz + 4])
			if ip not in rez:
				rez.append(ip)
		poz += lung
	return rez


def rezolvaDirect(gazda, termen=TIMP_DNS_S):
	"""Host IPv4 addresses asked directly to DNS servers in resolv.conf, besides /etc/hosts (there can be
	the addresses fixed by us). [] when none answer."""
	if REZOLVATOR is not None:
		return list(REZOLVATOR(gazda))
	for server in [x for x in serverePeDns(_textResolv(CALE_RESOLV)) if ":" not in x]:
		s = None
		try:
			s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
			s.settimeout(termen)
			s.connect((server, 53))
			ident = struct.unpack("!H", os.urandom(2))[0]
			s.send(_pachetDns(gazda, ident))
			sfarsit = time.monotonic() + termen
			while time.monotonic() < sfarsit:
				s.settimeout(max(0.05, sfarsit - time.monotonic()))
				rez = _ipuriDinRaspuns(s.recv(4096), ident)
				if rez:
					return rez
		except (OSError, ValueError, struct.error):
			pass
		finally:
			if s is not None:
				s.close()
	return []


def gazdeDeFixat(s=None):
	"""Names (not IP addresses) written at Other addresses: those that are fixed."""
	s = s or setari()
	rez = []
	for a in s["adrese"]:
		try:
			ipaddress.ip_address(a)
		except ValueError:
			if a not in rez:
				rez.append(a)
	return rez[:MAX_GAZDE_FIXATE]


def textHosts(vechi, perechi):
	"""/etc/hosts without our old block, plus the new block (when `perechi` has something); rest of the file untouched."""
	randuri, in_bloc = [], False
	for r in (vechi or "").splitlines():
		if r.strip() == HOSTS_INCEPUT:
			in_bloc = True
			continue
		if in_bloc:
			if r.strip() == HOSTS_SFARSIT:
				in_bloc = False
			continue
		randuri.append(r)
	text = "\n".join(randuri) + ("\n" if randuri else "")
	linii = ["%s %s" % (ip, g) for g in sorted(perechi) for ip in perechi[g]]
	if linii:
		text += HOSTS_INCEPUT + "\n" + "".join(x + "\n" for x in linii) + HOSTS_SFARSIT + "\n"
	return text


def _scrieHosts(perechi):
	cale = os.path.realpath(_cale(CALE_HOSTS))
	try:
		with open(cale, "rb") as f:
			vechi = f.read(4 * 1024 * 1024).decode("utf-8", "replace")
	except (OSError, IOError):
		vechi = None
	if vechi is None and not perechi:
		return False
	nou = textHosts(vechi or "", perechi)
	if nou == (vechi or ""):
		return False
	_scrieAtomic(cale, nou, 0o644, fara_radacina=True)
	return True


def blocHostsPus():
	"""Our block is in /etc/hosts (otherwise a tunnel shutdown or another program removed it: it is put back now)."""
	try:
		with open(os.path.realpath(_cale(CALE_HOSTS)), "rb") as f:
			return HOSTS_INCEPUT.encode("utf-8") in f.read(4 * 1024 * 1024)
	except (OSError, IOError):
		return False


def scoateHosts():
	"""Our block removed from /etc/hosts (VPN shutdown, cleanup at startup)."""
	_FIXATE.update(perechi={}, cand=0)
	try:
		if _scrieHosts({}):
			jurnal("adresele fixate scoase din /etc/hosts")
	except Exception as eroare:
		jurnal("/etc/hosts: %r" % (eroare,))


def aflaFixate(s=None):
	"""{host: [ip]} found now directly from DNS for names from Other addresses; a host that does not answer keeps its previous
	addresses (otherwise it would go out past the VPN with what DNS gives next time)."""
	vechi = _FIXATE.get("perechi") or {}
	gazde = gazdeDeFixat(s)
	noi = rezolvaMulte(gazde, rezolvaDirect)
	rez = {}
	for g in gazde:
		ips = [ip for ip in (noi.get(g) or []) if _ipv4(ip)][:MAX_IP_GAZDA] or list(vechi.get(g) or [])
		if ips:
			rez[g] = ips
	return rez


def puneFixate(plan, perechi):
	"""Fixed addresses: first rules through VPN for new ones (in the chosen mode plan), then /etc/hosts. Under
	_NETWORK_LOCK. Returns the changed plan (or the same one)."""
	ales = list(plan.get("ales") or [])
	noi = []
	for ips in perechi.values():
		noi += [ip for ip in ips if ip not in ales and ip not in noi]
	if noi:
		aplicaComenzi(comenziReguliAles(noi))
		plan = dict(plan, ales=ales + noi)
		_scrieAtomic(CALE_PLAN, json.dumps(plan), 0o600)
	_FIXATE.update(perechi=dict(perechi), cand=time.time())
	if _scrieHosts(perechi):
		jurnal("adrese fixate prin VPN: %s" % ", ".join("%s %s" % (g, "/".join(perechi[g])) for g in sorted(perechi)))
	return plan


# ---------------------------------------------------------------- refused channels (AS344: from which country they were attempted)

MAX_REFUZURI = 5


def noteazaRefuz(nume, url, cod):
	"""A channel refused by source (HdsDvbIRezerva, HTTP 401/403/451): via which path it was attempted (via VPN,
	with exit country found at address check, or direct), for the VPN screen and web page. Name and route are on a thread:
	called from thread enigma2."""
	f = threading.Thread(target=_noteazaRefuz, args=(nume, url, cod), name="HdsVpn-refuz")
	f.daemon = True
	f.start()
	return f


def _noteazaRefuz(nume, url, cod):
	try:
		m = re.match(r"(?i)^[a-z][a-z0-9+.\-]*://([^/:?#\[\]]+)", url or "")
		ips = rezolva(m.group(1)) if m else []
		sus = _citesteJson(CALE_SUS) or {}
		cum, tara = "direct", ""
		# in navigator mode channels go direct (only navigator and HbbTV go through VPN).
		if ips and vpnViu() and not sus.get("netns"):
			fel, dev = citesteRuta(*_ip("-4", "route", "get", ips[0]))
			tunel = set(x for x in (sus.get("dev"), INTERFATA_WG, INTERFATA_PPP) + INTERFETE_TUN if x)
			if fel == "blocat" or (fel == "dev" and (dev in tunel or _NUME_TUNEL.match(dev))):
				cum = "vpn"
				tara = str((_STARE.get("ip") or {}).get("tara") or "")[:2]
		r = {"nume": str(nume or "")[:60], "cod": int(cod or 0), "cum": cum, "tara": tara, "cand": int(time.time())}
		lista = [x for x in _STARE.get("refuzuri") or [] if x.get("nume") != r["nume"]]
		_STARE["refuzuri"] = ([r] + lista)[:MAX_REFUZURI]
		jurnal("canal refuzat: %s, HTTP %d, %s%s" % (r["nume"], r["cod"], cum, (" " + tara) if tara else ""))
	except Exception as eroare:
		jurnal("canal refuzat: %r" % (eroare,))


def textRefuzuri(lista):
	"""Refused channel rows: name, HTTP code, path (through VPN with exit country, or direct), and time."""
	r = []
	for x in lista or []:
		ora = time.strftime("%H:%M", time.localtime(x.get("cand") or 0))
		if x.get("cum") == "vpn" and x.get("tara"):
			r.append(_("%s: HTTP %d, încercat prin VPN (%s), la %s") % (x["nume"], x["cod"], x["tara"], ora))
		elif x.get("cum") == "vpn":
			r.append(_("%s: HTTP %d, încercat prin VPN, la %s") % (x["nume"], x["cod"], ora))
		else:
			r.append(_("%s: HTTP %d, încercat direct, fără VPN, la %s") % (x["nume"], x["cod"], ora))
	return r


def textSfatRefuzuri():
	return _("Dacă sursa e numai pentru o țară, alege un server VPN din țara ei și lasă canalul să treacă prin VPN.")


# ---------------------------------------------------------------- DNS test (do requests leave through the tunnel or bypass it?)

# tunnel interfaces of other VPNs (plugins, wg-quick): their tunnel is also a tunnel.
_NUME_TUNEL = re.compile(r"^(hdsvpn|ipsec|wg|tun|awg)\d*\Z")


def serverePeDns(text):
	"""DNS servers from the resolv.conf text, in order and without duplicates; only the first 3 (that's what the C library uses).
	IPv6 without zone (%eth0)."""
	rez = []
	for rand in (text or "").splitlines():
		p = re.split(r"[#;]", rand, 1)[0].split()
		if len(p) < 2 or p[0] != "nameserver":
			continue
		try:
			a = str(ipaddress.ip_address(p[1].split("%", 1)[0]))
		except ValueError:
			continue
		if a not in rez:
			rez.append(a)
	return rez[:3]


def citesteRuta(cod, text):
	"""(fel, interfata) from `ip route get` response: type "dev" (with interface), "blocat" (unreachable, prohibit,
	blackhole, unreachable network), or "necunoscut" (empty response, other error, unreadable)."""
	t = (text or "").strip()
	primul = t.split(None, 1)[0] if t else ""
	if primul in ("unreachable", "prohibit", "blackhole"):
		return "blocat", ""
	if cod != 0:
		if re.search(r"unreachable|prohibited|no route", t, re.I):
			return "blocat", ""
		return "necunoscut", ""
	m = re.search(r"(?:^|\s)dev\s+(\S+)", t)
	if not m:
		return "necunoscut", ""
	return "dev", m.group(1)


def hotarasteDns(servere, rute, tunel=(), vpn_pornit=True):
	"""DNS test decision, nothing external. `servere`: servers from resolv.conf (serverePeDns); `rute`: {ip: (code,
	text)} response of `ip route get` for each; `tunel`: VPN interfaces (and those with tunnel names, from
	_NUME_TUNEL); `vpn_pornit`: our VPN is up and alive. -> {"status", "servers": [{"ip", "dev", "via"}]}.
	"via" for each server: "tunnel", "outside", "blocked" (no exit: total stop) or "unknown" (127.x: a
	local program, cannot see further; unreadable response). Status: "fara_dns" (no server), "outside" (any
	server outside: C library uses them all), "unknown", "blocked" (all), "tunnel"; with VPN down and no
	server through any tunnel, "fara_vpn"."""
	lista = []
	for ip in servere:
		a = ipaddress.ip_address(ip)
		if a.is_loopback:
			lista.append({"ip": ip, "dev": "lo", "prin": "necunoscut"})
			continue
		if a.version == 6 and a.is_link_local:
			# link-local address (fe80::) is always the home network: it does not pass through any tunnel.
			lista.append({"ip": ip, "dev": "", "prin": "afara"})
			continue
		fel, dev = citesteRuta(*(rute.get(ip) or (1, "")))
		if fel == "dev":
			prin = "tunel" if (dev in tunel or _NUME_TUNEL.match(dev)) else "afara"
		else:
			prin = fel
		lista.append({"ip": ip, "dev": dev, "prin": prin})
	prin = [x["prin"] for x in lista]
	if not lista:
		stare = "fara_dns"
	elif not vpn_pornit and "tunel" not in prin:
		stare = "fara_vpn"
	elif "afara" in prin:
		stare = "afara"
	elif "necunoscut" in prin:
		stare = "necunoscut"
	elif "tunel" not in prin:
		stare = "blocat"
	else:
		stare = "tunel"
	return {"stare": stare, "servere": lista}


def _pachetDns(nume, ident):
	"""DNS query (type A, recursive) for `nume`."""
	q = b"".join(struct.pack("B", len(p)) + p.encode("ascii") for p in nume.split(".") if p) + b"\x00"
	return struct.pack("!HHHHHH", ident, 0x0100, 1, 0, 0, 0) + q + struct.pack("!HH", 1, 1)


def intrebaDns(server, nume=NUME_PROBA_DNS, termen=TIMP_DNS_S):
	"""How many names from `nume` the DNS server `server` finds (UDP 53, all queries at once, at most `termen` seconds), from
	the namespace where it runs. 0 when it does not respond."""
	if INTREBATOR_DNS is not None:
		return INTREBATOR_DNS(server)
	s = None
	try:
		s = socket.socket(socket.AF_INET6 if ":" in server else socket.AF_INET, socket.SOCK_DGRAM)
		s.connect((server, 53))
		ids = {}
		for n in nume:
			i = struct.unpack("!H", os.urandom(2))[0]
			ids[i] = n
			s.send(_pachetDns(n, i))
		gasite = set()
		sfarsit = time.monotonic() + termen
		while len(gasite) < len(ids):
			rest = sfarsit - time.monotonic()
			if rest <= 0:
				break
			s.settimeout(rest)
			try:
				date = s.recv(4096)
			except (socket.timeout, OSError):
				break
			if len(date) < 12:
				continue
			ident, steaguri, _qd, raspunsuri = struct.unpack("!HHHH", date[:8])
			if ident in ids and steaguri & 0x8000 and not steaguri & 0x000f and raspunsuri > 0:
				gasite.add(ident)
		return len(gasite)
	except (OSError, ValueError):
		return 0
	finally:
		if s is not None:
			s.close()


def _intrebaDnsNetns(servere):
	"""intrebaDns from NETNS (navigator mode): this file as a program, started with ip netns exec. {ip: how many names}."""
	cod, text = _ruleaza([PROGRAM_IP, "netns", "exec", NETNS, PYTHON, _caleScript(), "dns-intreaba"] + list(servere),
		TIMP_DNS_S * len(servere) + 15)
	for rand in reversed((text or "").strip().splitlines()):
		try:
			date = json.loads(rand)
		except ValueError:
			continue
		if isinstance(date, dict):
			return {ip: int(date.get(ip) or 0) for ip in servere}
	jurnal("testul DNS din %s: cod %s %s" % (NETNS, cod, (text or "").strip()[-200:]))
	return {ip: 0 for ip in servere}


def _textResolv(cale):
	try:
		with open(os.path.realpath(_cale(cale)), "rb") as f:
			return f.read(65536).decode("utf-8", "replace")
	except (OSError, IOError):
		return ""


def testDns():
	"""DNS test (on the worker thread): DNS servers used now, interface on which requests leave towards them, and how
	many names each finds. In navigator mode it looks in NETNS (navigator and HbbTV DNS). (success, message)."""
	s = setari()
	plan = _citestePlan()
	sus = _citesteJson(CALE_SUS) or {}
	pornit = bool(s["pornit"] and vpnViu())
	netns = pornit and bool(sus.get("netns") or plan.get("mod") == "navigator") and netnsExista()
	servere = serverePeDns(_textResolv(CALE_RESOLV_NETNS if netns else CALE_RESOLV))
	rute = {}
	for ip in servere:
		rute[ip] = _ip(*((["-n", NETNS] if netns else []) + ["-6" if ":" in ip else "-4", "route", "get", ip]))
	tunel = set(x for x in (sus.get("dev"), INTERFATA_WG, INTERFATA_PPP) + INTERFETE_TUN if x)
	rez = hotarasteDns(servere, rute, tunel, pornit)
	de_intrebat = [x["ip"] for x in rez["servere"] if x["prin"] != "blocat"]
	gasite = _intrebaDnsNetns(de_intrebat) if (netns and de_intrebat) else dict((ip, intrebaDns(ip)) for ip in de_intrebat)
	for x in rez["servere"]:
		x["nume"] = gasite.get(x["ip"], 0)
	rez.update(netns=netns, pornit=pornit, mod=plan.get("mod", "") if pornit else "", dns_tunel=s["dns_tunel"],
		retele=bool(pornit and sus.get("retele")), total=len(NUME_PROBA_DNS), cand=int(time.time()))
	# repair is offered only where it has effect: VPN up, base namespace, option still on No.
	rez["propune"] = rez["stare"] == "afara" and pornit and not netns and not s["dns_tunel"]
	_STARE["dns"] = rez
	jurnal("testul DNS: %s, %s" % (rez["stare"], ", ".join("%s %s %s %d" % (x["ip"], x["dev"] or "-", x["prin"],
		x["nume"]) for x in rez["servere"]) or "fara servere"))
	return True, textDns(rez)


# ---------------------------------------------------------------- names

def rezolva(gazda):
	"""Host IPv4 addresses (or the address itself)."""
	try:
		if ipaddress.ip_address(gazda).version == 4:
			return [gazda]
		return []
	except ValueError:
		pass
	if REZOLVATOR is not None:
		return list(REZOLVATOR(gazda))
	try:
		rez = []
		for x in socket.getaddrinfo(gazda, None, socket.AF_INET, socket.SOCK_STREAM):
			if x[4][0] not in rez:
				rez.append(x[4][0])
		return rez
	except (socket.error, UnicodeError, ValueError):
		return []


_URL_IPTV = re.compile(r"(?i)https?%3a//([A-Za-z0-9.\-]{1,253})")


def gazdeIptv():
	"""Hosts of IPTV sources from bouquets (http/https addresses from #SERVICE lines)."""
	gazde = []
	try:
		nume = sorted(os.listdir(_cale(DOSAR_BUCHETE)))
	except OSError:
		return gazde
	for n in nume[:400]:
		if not (n.startswith("userbouquet.") and n.endswith((".tv", ".radio"))):
			continue
		text = _citeste("%s/%s" % (DOSAR_BUCHETE, n), 4 * 1024 * 1024) or ""
		for rand in text.splitlines():
			if not rand.startswith("#SERVICE "):
				continue
			for g in _URL_IPTV.findall(rand):
				g = g.lower().rstrip(".")
				if adresaBuna(g) and g not in gazde:
					gazde.append(g)
					if len(gazde) >= MAX_GAZDE_IPTV:
						return gazde
	return gazde


def gazdeAles(s=None):
	s = s or setari()
	gazde = list(s["adrese"])
	if s["iptv"]:
		gazde += [g for g in gazdeIptv() if g not in gazde]
	for u in SERVICII_IP:
		g = u.split("/")[2]
		if g not in gazde:
			gazde.append(g)
	return gazde


def rezolvaMulte(gazde, rezolvator=None, termen=TIMP_REZOLVARE_ALES_S):
	"""{host: [ip]} for all hosts, resolved in parallel (at most FIRE_REZOLVARE at once) and stopped after `termen`
	seconds (unresolved hosts missing by then). With few hosts, one after another (as before)."""
	rezolvator = rezolvator or rezolva
	gazde = list(gazde)
	if len(gazde) <= 4:
		return dict((g, rezolvator(g)) for g in gazde)
	rez, coada, lacat = {}, list(gazde), threading.Lock()

	def lucru():
		while True:
			with lacat:
				if not coada:
					return
				g = coada.pop(0)
			try:
				r = rezolvator(g)
			except Exception:
				r = []
			with lacat:
				rez[g] = r

	fire = [threading.Thread(target=lucru, name="HdsVpn-nume") for _n in range(min(FIRE_REZOLVARE, len(gazde)))]
	for f in fire:
		f.daemon = True
		f.start()
	sfarsit = time.monotonic() + termen
	for f in fire:
		f.join(max(0.0, sfarsit - time.monotonic()))
	with lacat:
		return dict(rez)


def ipuriAles(s=None):
	gazde = gazdeAles(s)
	adrese = rezolvaMulte(gazde)
	rez = []
	for g in gazde:
		for ip in adrese.get(g) or []:
			if ip not in rez:
				rez.append(ip)
	# addresses fixed in /etc/hosts remain in the plan (getaddrinfo gives them anyway, but a failed resolution does not remove them).
	for ips in (_FIXATE.get("perechi") or {}).values():
		rez += [ip for ip in ips if ip not in rez]
	return rez[:MAX_IP_ALES]


# ---------------------------------------------------------------- processes

_PROCES = {"openvpn": None}


def _pidViu(pid, semn):
	try:
		with open("/proc/%d/cmdline" % pid, "rb") as f:
			cmd = f.read(8192)
	except (OSError, IOError):
		return False
	return semn.encode("utf-8") in cmd


def pidOpenvpn():
	text = _citeste(CALE_PID, 32)
	try:
		pid = int((text or "").strip())
	except ValueError:
		return None
	if pid > 1 and _pidViu(pid, CALE_PID):
		return pid
	return None


def _identitateOpenvpn():
	"""PID and kernel start ticks; a missing identity never authorizes killing a live client."""
	pid = pidOpenvpn()
	if pid is None:
		return None
	text = _citeste("/proc/%d/stat" % pid, 4096) or ""
	try:
		# comm may contain spaces or parentheses. Field 22 follows the last closing parenthesis.
		campuri = text.rsplit(")", 1)[1].split()
		return pid, int(campuri[19])
	except (ValueError, IndexError):
		return None


def interfataExista(nume):
	return os.path.isdir(_cale("/sys/class/net/%s" % nume))


def _culegeCopilul():
	p = _PROCES.get("openvpn")
	if p is not None and p.poll() is not None:
		_PROCES["openvpn"] = None


def wgInNetns():
	"""True when the WireGuard or AmneziaWG interface has been moved to NETNS (sus.json says so and the namespace exists): without program."""
	sus = _citesteJson(CALE_SUS) or {}
	return sus.get("fel") in ("wireguard", "amneziawg") and bool(sus.get("netns")) and netnsExista()


def vpnViu():
	_culegeCopilul()
	return (bool(pidOpenvpn()) or interfataExista(INTERFATA_WG) or wgInNetns() or _oricareViu() or
		interfataExista(INTERFATA_PPP))


# ---------------------------------------------------------------- browser network namespace ("navigator" mode)

def netnsExista():
	return os.path.exists(_cale(CALE_NETNS)) or os.path.exists(_cale("/run/netns/" + NETNS))


def creeazaNetns():
	"""NETNS with only lo up (without any exit until the VPN interface is moved into it). True if it exists after."""
	if not netnsExista():
		cod, text = _ip("netns", "add", NETNS)
		if cod != 0:
			jurnal("ip netns add: %s" % text.strip()[:200])
	_ip("-n", NETNS, "link", "set", "lo", "up")
	return netnsExista() or RULATOR is not None


def stergeNetns():
	"""NETNS and its DNS removed (VPN no longer requested). A navigator still open in it remains without internet until
	closed (namespace lives as long as a process holds it)."""
	_ip("-n", NETNS, "link", "del", INTERFATA_WG)
	if netnsExista():
		_ip("netns", "del", NETNS)
	_sterge(CALE_RESOLV_NETNS)


def scrieDnsNetns(servere):
	servere = [s for s in servere if s][:3] or list(DNS_REZERVA)
	d = os.path.dirname(CALE_RESOLV_NETNS)
	_dosar(os.path.dirname(d), 0o755)
	_dosar(d, 0o755)
	_scrieAtomic(CALE_RESOLV_NETNS, TEXT_RESOLV + "".join("nameserver %s\n" % s for s in servere), 0o644)


def prefixNavigator():
	"""For the navigator launcher: [ip, netns, exec, NETNS] when the user started the VPN with "only navigator and HbbTV"
	(NETNS is created here if missing: without tunnel yet, the navigator does not go directly to the internet), otherwise []
	(VPN down or other mode: navigator starts as before, without any change)."""
	s = setari()
	if not s["pornit"] or modEfectiv(s) != "navigator":
		return []
	if not netnsExista():
		creeazaNetns()
	return [PROGRAM_IP, "netns", "exec", NETNS]


def comenziNetns(dev, adrese, mtu, plin=True, retele=(), peer=""):
	"""/sbin/ip commands (without program) that put the VPN interface `dev` into NETNS: moving, addresses, MTU, startup, and
	routes (default, or only allowed networks when WireGuard does not have 0.0.0.0/0). `peer`: address of the other end for
	OpenVPN with net30/p2p topology."""
	c = [["link", "set", "dev", dev, "netns", NETNS]]
	for a in adrese:
		c.append(["-n", NETNS, "-4", "address", "add", a] + (["peer", peer] if peer else []) + ["dev", dev])
	c.append(["-n", NETNS, "link", "set", "dev", dev, "mtu", str(mtu), "up"])
	if plin:
		c.append(["-n", NETNS, "-4", "route", "replace", "default", "dev", dev])
	else:
		for r in retele:
			c.append(["-n", NETNS, "-4", "route", "replace", r, "dev", dev])
	return c

def stareOpenvpn(timeout=1.5):
	"""Status from openvpn admin interface (unix socket in DOSAR_RULARE): (STATUS, tunnel address), e.g.,
	("CONNECTED", "10.8.0.6"); ("", "") if it does not respond."""
	if not hasattr(socket, "AF_UNIX"):
		return "", ""
	# administration interface receives one client at a time: protection and startup ask in turns.
	with _LACAT_ADMIN:
		return _stareOpenvpn(timeout)


_LACAT_ADMIN = threading.Lock()


def _stareOpenvpn(timeout):
	s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
	s.settimeout(timeout)
	try:
		s.connect(_cale(CALE_SOCLU))
		s.sendall(b"state\n")
		date = b""
		while b"\nEND" not in date and len(date) < 16384:
			bucata = s.recv(4096)
			if not bucata:
				break
			date += bucata
	except (socket.error, OSError):
		return "", ""
	finally:
		try:
			s.close()
		except socket.error:
			pass
	for rand in date.decode("utf-8", "replace").splitlines():
		if rand[:1].isdigit():
			parti = rand.split(",")
			if len(parti) >= 4:
				return parti[1], parti[3]
	return "", ""


def strangereMana(nume=INTERFATA_WG, netns=False, amnezia=False):
	"""Seconds since last WireGuard handshake (the newest), None if there hasn't been one. Only `wg
	show <if> latest-handshakes` (never showconf or dump, which have the private key); with
etns, in NETNS."""
	pre = [PROGRAM_IP, "netns", "exec", NETNS] if netns else []
	cod, text = _ruleaza(pre + [PROGRAM_AWG if amnezia else PROGRAM_WG, "show", nume, "latest-handshakes"], 10)
	_STARE["wg_citire"] = "program" if cod == -1 else "citire" if cod != 0 else "gol"
	if cod != 0:
		return None
	cel_mai_nou = 0
	for rand in text.splitlines():
		parti = rand.split()
		if len(parti) == 2 and parti[1].isdigit():
			_STARE["wg_citire"] = "absent"
			cel_mai_nou = max(cel_mai_nou, int(parti[1]))
	if not cel_mai_nou:
		return None
	if cel_mai_nou > int(time.time()) + 5:
		_STARE["wg_citire"] = "citire"
		return None
	_STARE["wg_citire"] = "confirmat"
	return max(0, int(time.time()) - cel_mai_nou)


_ERORI_OPENVPN = (
	("AUTH_FAILED", N_("Serverul a refuzat autentificarea. Verifică numele și parola de serviciu și starea contului. VPN-ul nu mai încearcă singur.")),
	("Cannot open TUN/TAP dev", N_("Interfața tun nu se poate deschide (lipsește tun.ko). Instalează programele VPN.")),
	("TLS key negotiation failed", N_("Serverul nu răspunde. Încearcă alt server sau TCP în loc de UDP.")),
	("TLS handshake failed", N_("Serverul nu răspunde. Încearcă alt server sau TCP în loc de UDP.")),
	("Connection refused", N_("Serverul refuză legătura. Încearcă alt server.")),
	("certificate verify failed", N_("Certificatul serverului nu se potrivește cu fișierul.")),
	("Options error", N_("Fișierul serverului nu merge cu această versiune OpenVPN.")),
	("failed to negotiate cipher", N_("Serverul cere un cifru pe care fișierul nu îl are.")),
	("Unsupported cipher", N_("Serverul cere un cifru pe care fișierul nu îl are.")),
)


def eroareOpenvpn():
	"""(reason for the last error in the openvpn log, is it an account error)"""
	text = _citeste(CALE_JURNAL_OPENVPN, 262144) or ""
	coada = text[-16384:]
	# The most recent attempt wins; AUTH_FAILED can also carry a non-account reason.
	for rand in reversed(coada.splitlines()):
		if "Initialization Sequence Completed" in rand:
			break
		if "AUTH_FAILED,TEMP" in rand:
			return _("Serverul VPN refuză temporar legătura. VPN-ul va încerca din nou."), False
		if "AUTH_FAILED" in rand and ("cipher negotiation failed" in rand.lower() or "no shared cipher" in rand.lower()):
			return _("Serverul cere un cifru pe care fișierul nu îl are."), False
		for semn, motiv in _ERORI_OPENVPN:
			if semn in rand:
				return _(motiv), semn == "AUTH_FAILED"
	return "", False


def _opresteOpenvpn():
	pid = pidOpenvpn()
	p = _PROCES.get("openvpn")
	if pid:
		try:
			os.kill(pid, signal.SIGTERM)
		except OSError:
			pass
		for _i in range(50):
			if not pidOpenvpn():
				break
			time.sleep(0.1)
		if pidOpenvpn():
			try:
				os.kill(pid, signal.SIGKILL)
			except OSError:
				pass
	if p is not None:
		try:
			p.wait(5)
		except Exception:
			pass
		_PROCES["openvpn"] = None
	_sterge(CALE_PID)


def incarcaTun():
	if os.path.exists(_cale(CALE_TUN)):
		return True
	_ruleaza([PROGRAM_MODPROBE, "tun"], 20)
	for _i in range(20):
		if os.path.exists(_cale(CALE_TUN)):
			return True
		time.sleep(0.1)
	if os.path.isdir(_cale("/sys/module/tun")) and hasattr(os, "mknod"):
		try:
			os.makedirs(_cale("/dev/net"), 0o755)
		except OSError:
			pass
		try:
			import stat
			os.mknod(_cale(CALE_TUN), stat.S_IFCHR | 0o600, os.makedev(10, 200))
		except OSError as eroare:
			jurnal("nodul tun: %s" % eroare)
	return os.path.exists(_cale(CALE_TUN))


def _caleScript():
	f = os.path.abspath(__file__)
	return f[:-1] if f.endswith(".pyc") else f


def argumenteOpenvpn(p, remote_ip, cale_profil, netns=False):
	"""Openvpn command line (without secrets: only file paths). `remote_ip`: [(ip, port, proto)]. With `netns`
	("navigator" mode): interface is configured by the --up script in NETNS (--ifconfig-noexec), at each
	reconnect (--up-restart, without --persist-tun: interface is created again and moved again)."""
	script = _caleScript()
	a = [PROGRAM_OPENVPN, "--config", cale_profil, "--client", "--dev", INTERFATA_OPENVPN, "--dev-type", "tun",
		"--route-noexec", "--pull-filter", "ignore", "redirect-gateway", "--pull-filter", "ignore", "route-ipv6",
		"--pull-filter", "ignore", "ifconfig-ipv6", "--pull-filter", "ignore", "block-outside-dns",
		"--persist-key", "--persist-remote-ip", "--resolv-retry", "infinite",
		"--script-security", "2", "--up", "%s %s openvpn-sus" % (PYTHON, script),
		"--down", "%s %s openvpn-jos" % (PYTHON, script),
		"--writepid", CALE_PID, "--management", CALE_SOCLU, "unix", "--auth-retry", "none", "--mute", "20"]
	a += ["--ifconfig-noexec", "--up-restart"] if netns else ["--persist-tun"]
	if p.get("nobind", True):
		a.append("--nobind")
	for ip, port, proto in remote_ip:
		a += ["--remote", ip, str(port), proto]
	if p.get("cere_cont"):
		a += ["--auth-user-pass", CALE_CONT, "--auth-nocache"]
	if p.get("cipher") and not p.get("data_ciphers"):
		a += ["--data-ciphers-fallback", p["cipher"]]
	return a


# ---------------------------------------------------------------- start and stop

_LACAT_RETEA = threading.RLock()
# what protection knows: link status, last error, IP seen on the internet.
_STARE = {"legatura": "", "adresa_tunel": "", "eroare": "", "eroare_cont": False, "ip": None, "neconectat_de": 0,
	"reporniri": 0, "urmatoarea": 0, "ales_cand": 0}


def _citestePlan():
	return _citesteJson(CALE_PLAN) or {}


def _rezolvaServere(p):
	"""[(ip, port, proto)] for each remote (or Endpoint) of the profile; and names that did not resolve."""
	rez, nerezolvate = [], []
	remote = [r for r in (p.get("remote") or []) if isinstance(r, list) and len(r) == 3]
	if not remote:
		remote = [list(g.rpartition(":")[::2]) + [p.get("proto", "udp")] for g in p.get("gazde") or []]
	for gazda, port, proto in remote:
		if not (_gazdaBuna(str(gazda)) and _PORT(str(port)) and str(proto) in PROTOCOALE):
			continue
		ips = rezolvaWg(gazda, p) if p.get("fel") == "wireguard" else rezolva(gazda)
		if not ips:
			nerezolvate.append(gazda)
		for ip in ips[:4]:
			rez.append((ip, str(port), str(proto)))
	return rez, nerezolvate


def _curataDnsPornire():
	reguli = _STARE.get("wg_dns_pornire") or []
	if not reguli:
		for c in (_citesteJson(CALE_DNS_PORNIRE) or []):
			if (isinstance(c, list) and len(c) == 9 and c[:4] == ["-4", "rule", "add", "to"] and
					isinstance(c[4], str) and c[4].endswith("/32") and _ipv4(c[4][:-3]) and
					c[5:] == ["lookup", "main", "priority", PRIO_DNS_PORNIRE]):
				reguli.append(c)
		_STARE["wg_dns_pornire"] = reguli
	for c in list(reguli):
		if _ip(*(c[:2] + ["del"] + c[3:]))[0] == 0:
			reguli.remove(c)
	if reguli:
		_scrieAtomic(CALE_DNS_PORNIRE, json.dumps(reguli), 0o600)
	else:
		_sterge(CALE_DNS_PORNIRE)
	return not reguli


def _dnsPornireRamas():
	return bool(_STARE.get("wg_dns_pornire") or os.path.exists(_cale(CALE_DNS_PORNIRE)))


def _rezolvaPornireWg(p, dns_direct=False):
	"""Under network lock: exact temporary exceptions only for legitimate DNS while blocking remains active."""
	if not _curataDnsPornire():
		raise RuntimeError(_("Nu pot elibera ruta temporară către DNS. Vezi jurnalul VPN."))
	reguli = _STARE["wg_dns_pornire"] = []
	try:
		if dns_direct:
			text = _textResolv(CALE_RESOLV)
			if text.startswith(TEXT_RESOLV):
				return [], list(p.get("gazde") or [])
			for dns in serverePeDns(text)[:3]:
				if not _ipv4(dns):
					continue
				comanda = ["-4", "rule", "add", "to", dns + "/32", "lookup", "main", "priority", PRIO_DNS_PORNIRE]
				if _ip(*comanda)[0] != 0:
					return [], list(p.get("gazde") or [])
				reguli.append(comanda)
				_dosar(DOSAR_RULARE)
				_scrieAtomic(CALE_DNS_PORNIRE, json.dumps(reguli), 0o600)
		return _rezolvaServere(p)
	finally:
		if not _curataDnsPornire():
			raise RuntimeError(_("Nu pot elibera ruta temporară către DNS. Vezi jurnalul VPN."))


def _pornesteAcum():
	"""Start VPN after settings (on the worker thread). (success, message)."""
	_STARE["wg_preflight_eroare"] = None
	s = setari()
	p = profil(s["profil"])
	if p is None or p.get("grup") != s["furnizor"]:
		return False, _("Alege întâi un server.")
	fel = p["fel"]
	if fel == "wireguard":
		_STARE["wg_preluat"] = False
		analiza = analizeazaWg(textProfil(p))
		if not analiza["ok"]:
			return False, analiza["greseli"][0]
	if fel == "wireguard" and wireguardIndisponibil():
		return False, _(TEXT_WG_INDISPONIBIL)
	poate, motiv = nucleuPoate(fel)
	if not poate:
		return False, motiv
	if not programe().get(fel):
		return False, _("Lipsesc programele VPN. Instalează-le întâi.")
	if fel == "openvpn" and p.get("cere_cont") and not areCont():
		return False, _("Scrie întâi numele și parola contului.")
	lipsa = campuriLipsa(p)
	if lipsa:
		return False, _("Mai scrie: %s.") % ", ".join(textCamp(c) for c in lipsa)
	mod = modEfectiv(s)
	if mod == "navigator" and fel == "l2tp":
		return False, _("L2TP nu poate trece numai navigatorul prin VPN. Alege alt rând la Ce trece prin VPN.")
	navigator = mod == "navigator"
	# total shutdown with rules (all traffic, chosen addresses); in navigator mode NETNS does it itself, without rules.
	blocare = s["oprire_totala"] and s["pornit"] and not navigator
	with _LACAT_RETEA:
		vechi = _citestePlan()
		servere_wg = None
		if fel == "wireguard":
			# Preflight does not stop another already active VPN. Our remaining DNS is restored before resolution.
			sus_vechi = _citesteJson(CALE_SUS) or {}
			if (vechi.get("tentativa") and sus_vechi.get("tentativa") == vechi["tentativa"] and
					sus_vechi.get("fel") == "wireguard" and sus_vechi.get("dev") == INTERFATA_WG):
				# Restarting own WG must also release its DNS/routes before endpoint. An existing backup may
				# indicate precisely an inaccessible private DNS, not just the case after reboot.
				if not _incheieTentativaWg(vechi, "", expirata=False):
					return False, _STARE.get("eroare") or _("Nu pot citi starea WireGuard. Verifică programele VPN și jurnalul VPN.")
				_STARE["wg_preluat"] = True
			# A manual start can race a resolver rewrite that dropped the VPN header.
			if not vpnViu():
				refaDns()
			if _dnsRamas():
				return False, _("Nu găsesc adresa serverului. Verifică legătura la internet.")
			servere_wg, nerezolvate = _rezolvaPornireWg(p, dns_direct=bool(blocare and vechi.get("tentativa") and
				vechi.get("fel") == "wireguard" and vechi.get("oprire_totala")))
			if not servere_wg:
				return False, _("Nu găsesc adresa serverului %s. Verifică legătura la internet.") % ", ".join(nerezolvate)[:80]
		pastreaza_blocarea = bool(fel == "wireguard" and blocare and vechi.get("tentativa") and
			vechi.get("fel") == "wireguard" and vechi.get("oprire_totala") and vechi.get("mod") == mod)
		if pastreaza_blocarea and _ip("-4", "route", "replace", "unreachable", "default", "metric", METRICA_BLOCARE,
				"table", TABELA)[0] != 0:
			return False, _("Nu pot păstra blocarea traficului la expirarea WireGuard. Vezi jurnalul VPN.")
		if fel == "wireguard":
			_STARE["wg_preluat"] = True
		_opresteTot(curata_dns=True, sterge_netns=not (navigator and s["pornit"]), pastreaza_blocarea=pastreaza_blocarea)
		if navigator:
			creeazaNetns()
		# with total shutdown, internet remains off while searching for the server (home DNS goes through home
		# network); connection to previous plan servers remains open.
		if blocare and vechi and not pastreaza_blocarea:
			aplicaBlocarea(vechi)
		_dosar(DOSAR_RULARE)
		_sterge(CALE_OPRIRE)
		_sterge(CALE_SUS)
		_sterge(CALE_SOCLU)
		if _dnsRamas():
			return False, _("Nu găsesc adresa serverului. Verifică legătura la internet.")
		servere, nerezolvate = (servere_wg, []) if servere_wg is not None else _rezolvaServere(p)
		if not servere:
			return False, _("Nu găsesc adresa serverului %s. Verifică legătura la internet.") % ", ".join(nerezolvate)[:80]
		ales = ipuriAles(s) if mod == "ales" else []
		plan = {"fel": fel, "mod": mod, "oprire_totala": s["oprire_totala"], "profil": p["id"],
			"servere": sorted(set(ip for ip, _p, _x in servere)), "ales": ales, "cand": int(time.time())}
		if fel == "wireguard":
			plan["tentativa"] = os.urandom(16).hex()
		if s["dns_tunel"] and not navigator:
			plan["dns_tunel"] = True
		if s["fixeaza_gazde"] and mod == "ales":
			plan["fixeaza"] = True
		_scrieAtomic(CALE_PLAN, json.dumps(plan), 0o600)
		_STARE["wg_tentativa"] = plan.get("tentativa")
		if blocare:
			if pastreaza_blocarea:
				anterioare = comenziBlocare(vechi)
				actuale = comenziBlocare(plan)
				rele = aplicaComenzi(c for c in actuale if c not in anterioare)
				if not rele:
					# New policy is already protected. We remove only exact rules that no longer belong to it.
					rele = aplicaComenzi([c[:2] + ["del"] + c[3:] for c in anterioare if "rule" in c and c not in actuale])
			else:
				curataRetea(dns=False)
				rele = aplicaBlocarea(plan)
			if fel == "wireguard":
				if rele:
					return False, _("Nu pot păstra blocarea traficului la expirarea WireGuard. Vezi jurnalul VPN.")
				plan["blocare_pregatita"] = True
				_scrieAtomic(CALE_PLAN, json.dumps(plan), 0o600)
		# speed measured before is no longer for this connection (different server or country): it is measured again on request.
		_STARE.update(eroare="", eroare_cont=False, ip=None, viteza=None, dns=None, dns_suspendat=False,
			neconectat_de=time.time(), ales_cand=time.time())
		if fel == "openvpn":
			reusit, mesaj = _pornesteOpenvpn(p, servere, navigator)
		elif fel == "wireguard":
			reusit, mesaj = _pornesteWg(p, servere, plan)
		elif fel == "amneziawg":
			reusit, mesaj = _pornesteWg(p, servere, plan, amnezia=True)
			if not reusit:
				_opresteProces("amneziawg-go")
		else:
			reusit, mesaj = {"openconnect": _pornesteOpenconnect, "shadowsocks": _pornesteSs, "ikev2": _pornesteIkev2,
				"l2tp": _pornesteL2tp}[fel](p, servere, plan)
	if reusit and plan.get("fixeaza"):
		# names from Other addresses on addresses passed through VPN, fixed in /etc/hosts.
		perechi = aflaFixate(s)
		with _LACAT_RETEA:
			acum = _citestePlan()
			if acum.get("cand") == plan["cand"]:
				puneFixate(acum, perechi)
	if reusit:
		_pornestePaza()
	return reusit, mesaj


def _pornesteOpenvpn(p, servere, netns=False):
	_secreteDinCont()
	if not incarcaTun():
		return False, _("Interfața tun nu se poate deschide (lipsește tun.ko). Instalează programele VPN.")
	argv = argumenteOpenvpn(p, servere, _cale(_caleProfil(p)), netns)
	jurnal("pornesc openvpn: %s" % " ".join(argv))
	try:
		fd = os.open(_cale(CALE_JURNAL_OPENVPN), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0),
			0o600)
	except OSError:
		fd = subprocess.DEVNULL
	try:
		proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=fd, stderr=subprocess.STDOUT, close_fds=True,
			start_new_session=True, cwd="/")
	except OSError as eroare:
		return False, _("OpenVPN nu a pornit: %s") % eroare
	finally:
		if fd is not subprocess.DEVNULL:
			os.close(fd)
	_PROCES["openvpn"] = proc
	limita = time.time() + TIMP_CONECTARE_S
	while time.time() < limita:
		if proc.poll() is not None:
			motiv, de_cont = eroareOpenvpn()
			_STARE.update(eroare=motiv or _("OpenVPN s-a oprit. Vezi fișierul serverului."), eroare_cont=de_cont)
			# with total shutdown and VPN requested, the --down script left the shutdown; otherwise routing is removed (in navigator
			# mode there is nothing to remove: NETNS remains without exit).
			if not (setari()["oprire_totala"] and setari()["pornit"]) and not netns:
				curataRetea()
			return False, _STARE["eroare"]
		st, adresa = stareOpenvpn()
		if st == "CONNECTED" and os.path.exists(_cale(CALE_SUS)):
			_STARE.update(legatura="CONNECTED", adresa_tunel=adresa)
			return True, _("Conectat la %s.") % p["titlu"]
		time.sleep(0.5)
	return True, _("Se conectează încă la %s.") % p["titlu"]


def _pornesteWg(p, servere, plan, amnezia=False):
	if amnezia:
		from Components import HdsAmneziaWG
		a = HdsAmneziaWG.analyze(textProfil(p))
	else:
		a = analizeazaWg(textProfil(p))
	if not a["ok"]:
		return False, a["greseli"][0]
	a["cheie_privata"] = cheiePrivataWg(textProfil(p))
	endpointuri = {}
	for x in a["peers"]:
		g, pt = x["endpoint"]
		# NWG1: wg receives the same address as the plan rules (servers, resolved once in _startNow); a rotated name resolved a
		# second time may return a different server, and in all mode the encrypted link to it would enter the tunnel
		ips = [ip for ip, port, _x in servere if port == pt] if len(a["peers"]) == 1 else []
		if not ips:
			ips = rezolvaWg(g, p)
			ips = [i for i in ips if i in (plan.get("servere") or [])] or ips
		if not ips:
			return False, _("Nu găsesc adresa serverului %s. Verifică legătura la internet.") % g
		endpointuri[(g, pt)] = ips[0]
	navigator = plan["mod"] == "navigator"
	incarcare = (0, "")
	if not amnezia and not areWireguardInNucleu():
		# the feed module (kernel-module-wireguard-<kernel>) does not load automatically on all images
		incarcare = _ruleaza([PROGRAM_MODPROBE, "wireguard"], 20)
		if incarcare[0] != 0:
			jurnal("modprobe wireguard, nucleul %s: cod %s: %s" % (versiuneNucleu(), incarcare[0],
				(incarcare[1] or "").strip()[:200]))
	_ip("link", "del", INTERFATA_WG)
	if navigator:
		_ip("-n", NETNS, "link", "del", INTERFATA_WG)
	# the interface is created in the base namespace: the UDP socket remains there (the encrypted link exits via the network card)
	cod, text = HdsAmneziaWG.startInterface() if amnezia else _ip("link", "add", "dev", INTERFATA_WG, "type", "wireguard")
	if cod != 0:
		if amnezia:
			return False, text
		# H51 (16.11.2026, LinuxSat 164155 #970748, AX HD51): when the module failed to load, ip only says "Operation not
		# supported"; the true reason (module rejected by kernel, missing dependency) is in the modprobe response
		randuri = [r.strip() for r in (incarcare[1] or "").splitlines() if r.strip()]
		motiv = randuri[-1][:120] if incarcare[0] != 0 and randuri else text.strip()[:80]
		jurnal("ip link add wireguard: cod %s: %s" % (cod, text.strip()[:200]))
		return False, _("Nucleul nu a făcut interfața WireGuard: %s") % motiv
	_scrieAtomic(CALE_WG_CONF, textSetconf(a, endpointuri), 0o600)
	try:
		cod, text = _ruleaza([PROGRAM_AWG if amnezia else PROGRAM_WG, "setconf", INTERFATA_WG, _cale(CALE_WG_CONF)])
	finally:
		_sterge(CALE_WG_CONF)
	if cod != 0:
		_ip("link", "del", INTERFATA_WG)
		if amnezia:
			return False, _("AmneziaWG rejected the configuration. Check the server parameters.")
		return False, _("WireGuard nu a primit fișierul: %s") % ascunde(text.strip())[:80]
	if navigator:
		retele = [] if a["plin"] else [r for x in a["peers"] for r in x["permise"] if ":" not in r]
		rele = aplicaComenzi(comenziNetns(INTERFATA_WG, a["adrese"], a.get("mtu") or 1420, a["plin"], retele))
		if rele:
			_ip("-n", NETNS, "link", "del", INTERFATA_WG)
			_ip("link", "del", INTERFATA_WG)
			return False, _("Nucleul nu a făcut interfața WireGuard: %s") % NETNS
		dns = a["dns"] or list(DNS_REZERVA)
		scrieDnsNetns(dns)
		_scrieAtomic(CALE_SUS, json.dumps({"fel": "amneziawg" if amnezia else "wireguard", "dev": INTERFATA_WG, "dns": dns, "retele": retele,
			"netns": True, "cand": int(time.time()), "tentativa": plan.get("tentativa"),
			"endpointuri": sorted(set(endpointuri.values()))}), 0o600)
		_initiazaWg(a, True)
		return True, _("Pornit spre %s.") % p["titlu"]
	comenzi = [["-4", "address", "add", adr, "dev", INTERFATA_WG] for adr in a["adrese"]]
	comenzi.append(["link", "set", "mtu", str(a.get("mtu") or 1420), "up", "dev", INTERFATA_WG])
	if aplicaComenzi(comenzi):
		_ip("link", "del", INTERFATA_WG)
		return False, _("Rețeaua WireGuard nu a fost configurată complet. Vezi jurnalul VPN.")
	if a["plin"]:
		mod = plan["mod"]
		comenzi = comenziPornire(INTERFATA_WG, sorted(set(endpointuri.values())), mod, plan["oprire_totala"],
			plan["ales"])
		dns = a["dns"] or list(DNS_REZERVA)
		retele = []
	else:
		retele = [r for x in a["peers"] for r in x["permise"] if ":" not in r]
		comenzi = comenziPornire(INTERFATA_WG, [], "retele", False, retele=retele)
		dns = []
	# A kernel without IPv6 cannot leak IPv6 traffic and cannot install its blocking route.
	if not os.path.exists(_cale("/proc/net/if_inet6")):
		comenzi = [c for c in comenzi if c[0] != "-6"]
	if plan.get("blocare_pregatita"):
		comenzi = [c for c in comenzi if not ("rule" in c and c in comenziBlocare(plan))]
	if aplicaComenzi(comenzi):
		_ip("link", "del", INTERFATA_WG)
		return False, _("Rețeaua WireGuard nu a fost configurată complet. Vezi jurnalul VPN.")
	# as before (tunnel DNS only with all traffic), and with "Use tunnel DNS" both in the chosen mode and from
	# allowed networks
	pus = puneDnsTunel(plan, a["dns"], INTERFATA_WG, None if a["plin"] else retele)
	_scrieAtomic(CALE_SUS, json.dumps({"fel": "amneziawg" if amnezia else "wireguard", "dev": INTERFATA_WG, "dns": dns, "retele": retele,
		"dns_pus": pus, "cand": int(time.time()), "tentativa": plan.get("tentativa"),
		"endpointuri": sorted(set(endpointuri.values()))}), 0o600)
	_initiazaWg(a, False)
	return True, _("Pornit spre %s.") % p["titlu"]


def _opresteTot(curata_dns=True, sterge_netns=True, pastreaza_blocarea=False):
	"""Stop process and interfaces and remove routing. `sterge_netns` False: NETNS remains (no tunnel, so no exit),
	while VPN is requested in navigator mode."""
	_dosar(DOSAR_RULARE)
	_scrieAtomic(CALE_OPRIRE, "1\n", 0o600)
	_opresteOpenvpn()
	_opresteProtocoale()
	if interfataExista(INTERFATA_WG):
		_ip("link", "del", INTERFATA_WG)
	if netnsExista():
		_ip("-n", NETNS, "link", "del", INTERFATA_WG)
	if sterge_netns:
		stergeNetns()
	if pastreaza_blocarea:
		_stergeReguli((PRIO_DNS,))
		if curata_dns:
			refaDns()
		scoateHosts()
	else:
		curataRetea(dns=curata_dns)
	_sterge(CALE_SUS)
	_STARE.update(legatura="", adresa_tunel="", ip=None)


def _opresteAcum():
	with _LACAT_RETEA:
		_opresteTot()
		_sterge(CALE_PLAN)
		dns_curat = _curataDnsPornire()
	_STARE.update(eroare="", eroare_cont=False, urmatoarea=0, reporniri=0, neconectat_de=0, dns=None)
	_STARE["wg_preflight_eroare"] = None
	if not dns_curat:
		_STARE["eroare"] = _("Nu pot elibera ruta temporară către DNS. Vezi jurnalul VPN.")
		_pornestePaza()
		return False, _STARE["eroare"]
	jurnal("VPN oprit")
	return True, _("VPN-ul este oprit. Internetul merge direct.")


# ---------------------------------------------------------------- openvpn scripts (this file as a program)

def scriptOpenvpn(fel, mediu):
	"""--up ("up" type) and --down ("down" type). Runs as root, started by openvpn; returns 0 (otherwise openvpn would
	stop)."""
	plan = _citestePlan()
	dev = mediu.get("dev", INTERFATA_OPENVPN)
	if not re.match(r"^[A-Za-z0-9_.\-]{1,15}\Z", dev):
		dev = INTERFATA_OPENVPN
	if fel == "sus" and plan.get("mod") == "navigator":
		return _susNetns(dev, mediu)
	if fel == "sus":
		_stergeReguli((PRIO_SERVER, PRIO_DNS, PRIO_CASA, PRIO_TOT, PRIO_ALES), len(plan.get("ales") or []))
		_ip("-4", "route", "flush", "table", TABELA)
		mod = plan.get("mod", "tot")
		rele = aplicaComenzi(comenziPornire(dev, plan.get("servere") or [], mod, bool(plan.get("oprire_totala")),
			plan.get("ales") or []))
		dns = dnsDinOpenvpn(mediu)
		pus = puneDnsTunel(plan, dns, dev)
		_dosar(DOSAR_RULARE)
		_scrieAtomic(CALE_SUS, json.dumps({"fel": "openvpn", "dev": dev, "dns": dns, "ip_local": mediu.get(
			"ifconfig_local", ""), "dns_pus": pus, "cand": int(time.time()), "comenzi_rele": rele}), 0o600)
		jurnal("openvpn sus: %s, %d comenzi rele" % (dev, rele))
		return 0
	_sterge(CALE_SUS)
	if plan.get("mod") == "navigator":
		# the tun interface disappears with it; NETNS remains without output (only a user-requested stop removes it)
		jurnal("openvpn jos: navigatorul ramane fara internet pana revine VPN-ul")
		return 0
	if os.path.exists(_cale(CALE_OPRIRE)) or not plan.get("oprire_totala"):
		curataRetea()
		jurnal("openvpn jos: rutarea scoasa")
	else:
		jurnal("openvpn jos: oprirea totala ramane (internetul oprit pana revine VPN-ul)")
	return 0


def _susNetns(dev, mediu):
	"""--up in navigator mode: tun interface moved to NETNS and configured there (address, MTU, default route), DNS in
	/etc/netns/<NETNS>/resolv.conf. The base namespace is not touched."""
	creeazaNetns()
	local = mediu.get("ifconfig_local", "")
	adrese, peer = [], ""
	try:
		if local and mediu.get("ifconfig_netmask"):
			adrese = ["%s/%d" % (ipaddress.IPv4Address(local), ipaddress.IPv4Network("0.0.0.0/" + mediu["ifconfig_netmask"])
				.prefixlen)]
		elif local and mediu.get("ifconfig_remote"):
			adrese, peer = [str(ipaddress.IPv4Address(local))], str(ipaddress.IPv4Address(mediu["ifconfig_remote"]))
	except ValueError:
		adrese, peer = [], ""
	mtu = mediu.get("tun_mtu", "1500")
	if not mtu.isdigit():
		mtu = "1500"
	rele = aplicaComenzi(comenziNetns(dev, adrese, mtu, True, peer=peer))
	dns = dnsDinOpenvpn(mediu)
	scrieDnsNetns(dns or list(DNS_REZERVA))
	_dosar(DOSAR_RULARE)
	_scrieAtomic(CALE_SUS, json.dumps({"fel": "openvpn", "dev": dev, "dns": dns, "ip_local": local, "netns": True,
		"cand": int(time.time()), "comenzi_rele": rele}), 0o600)
	jurnal("openvpn sus in %s: %s, %d comenzi rele" % (NETNS, dev, rele))
	return 0


# ---------------------------------------------------------------- new protocols: programs that remain running

# what is written in the command line of each program (the pid in the file is its own only if it has the sign)
SEMNE_PROCES = {"openconnect": "--interface=" + INTERFATA_OC, "charon": "charon",
	"amneziawg-go": "amneziawg-go",
	"ss-local": DOSAR_RULARE + "/ss.json", "tun2socks": DOSAR_RULARE + "/tun2socks.yml",
	"xl2tpd": DOSAR_RULARE + "/xl2tpd.conf"}
# programs for each type, in order of shutdown (charon last)
PROCESE_FEL = {"openconnect": ("openconnect",), "shadowsocks": ("tun2socks", "ss-local"), "ikev2": ("charon",),
	"amneziawg": ("amneziawg-go",),
	"l2tp": ("xl2tpd", "charon")}
# secret files from DOSAR_RULARE, deleted on stop (and after use, where possible)
FISIERE_SECRETE_RULARE = ("ss.json", "swanctl/swanctl.conf", "ppp.opt")
TIMP_IPSEC_S = 40
TIMP_INTERFATA_S = 8
_COPII = {}


def _calePid(nume):
	return "%s/%s.pid" % (DOSAR_RULARE, nume)


def pidProces(nume):
	text = _citeste(_calePid(nume), 32)
	try:
		pid = int((text or "").strip())
	except ValueError:
		return None
	if pid > 1 and _pidViu(pid, SEMNE_PROCES.get(nume, nume)):
		return pid
	return None


def procesViu(nume):
	c = _COPII.get(nume)
	if c is not None:
		if c.poll() is None:
			return True
		_COPII.pop(nume, None)
	return pidProces(nume) is not None


def felViu():
	"""The type of the new protocol whose programs are currently running (all of that type), or ""."""
	for fel, nume in PROCESE_FEL.items():
		if fel == "l2tp" and not procesViu("xl2tpd"):
			continue
		if fel == "ikev2" and procesViu("xl2tpd"):
			continue
		if all(procesViu(n) for n in nume):
			return fel
	return ""


def _oricareViu():
	return any(procesViu(n) for n in SEMNE_PROCES)


def _pornesteProces(nume, argv, mediu=None, intrare=None):
	"""Start `argv` in its session (does not die with interface), output to /tmp/hds-vpn-<name>.log, pid in
	DOSAR_RULARE. `intrare`: text provided on stdin (openconnect password), then stdin is closed."""
	_dosar(DOSAR_RULARE)
	jurnal("pornesc %s: %s" % (nume, " ".join(argv)))
	if PORNITOR is not None:
		proc = PORNITOR(list(argv), mediu, intrare)
	else:
		try:
			fd = os.open(_cale(CALE_JURNAL_PROTOCOL % nume), os.O_WRONLY | os.O_CREAT | os.O_TRUNC |
				getattr(os, "O_NOFOLLOW", 0), 0o600)
		except OSError:
			fd = subprocess.DEVNULL
		try:
			proc = subprocess.Popen(argv, stdin=subprocess.PIPE if intrare is not None else subprocess.DEVNULL,
				stdout=fd, stderr=subprocess.STDOUT, close_fds=True, start_new_session=True, cwd="/", env=mediu)
		finally:
			if fd is not subprocess.DEVNULL:
				os.close(fd)
		if intrare is not None:
			try:
				proc.stdin.write(intrare.encode("utf-8"))
				proc.stdin.close()
			except (OSError, IOError):
				pass
	_COPII[nume] = proc
	_scrieAtomic(_calePid(nume), "%d\n" % proc.pid, 0o600)
	return proc


def _opresteProces(nume):
	pid = pidProces(nume)
	c = _COPII.get(nume)
	if pid:
		try:
			os.kill(pid, signal.SIGTERM)
		except OSError:
			pass
		for _i in range(50):
			if not pidProces(nume):
				break
			time.sleep(0.1)
		if pidProces(nume):
			try:
				os.kill(pid, signal.SIGKILL)
			except OSError:
				pass
	elif c is not None and c.poll() is None:
		try:
			c.terminate()
		except OSError:
			pass
	if c is not None:
		try:
			c.wait(5)
		except Exception:
			pass
	_COPII.pop(nume, None)
	_sterge(_calePid(nume))


def _opresteProtocoale():
	for fel in ("openconnect", "shadowsocks", "l2tp", "ikev2", "amneziawg"):
		for nume in PROCESE_FEL[fel]:
			if procesViu(nume) or os.path.exists(_cale(_calePid(nume))):
				_opresteProces(nume)
	for f in FISIERE_SECRETE_RULARE:
		_sterge("%s/%s" % (DOSAR_RULARE, f))


def _jurnalProtocol(nume, maxim=16384):
	return (_citeste(CALE_JURNAL_PROTOCOL % nume, 262144) or "")[-maxim:]


def _asteaptaInterfata(dev, secunde=TIMP_INTERFATA_S):
	if RULATOR is not None:
		return True
	for _i in range(int(secunde * 10)):
		if interfataExista(dev):
			return True
		time.sleep(0.1)
	return False


def _numeDev(x, implicit):
	return x if re.match(r"^[A-Za-z0-9_.\-]{1,15}\Z", x or "") else implicit


def _ipv4(x):
	try:
		return str(ipaddress.IPv4Address((x or "").strip()))
	except ValueError:
		return ""


def susTun(fel, dev, adrese, mtu, dns, servere, peer="", configureaza=True):
	"""VPN interface `dev` (tun or ppp) ready: in navigator mode moved to NETNS and configured there, otherwise
	address (with `configureaza`), routing by plan and DNS in full mode. Write sus.json. For program scripts
	(openconnect-script, ppp-sus) and after starting charon and hev-socks5-tunnel."""
	plan = _citestePlan()
	mtu = str(mtu) if str(mtu).isdigit() else "1400"
	dns = [d for d in dns if _ipv4(d)][:3]
	if plan.get("mod") == "navigator":
		creeazaNetns()
		rele = aplicaComenzi(comenziNetns(dev, adrese, mtu, True, peer=peer))
		scrieDnsNetns(dns or list(DNS_REZERVA))
		_dosar(DOSAR_RULARE)
		_scrieAtomic(CALE_SUS, json.dumps({"fel": fel, "dev": dev, "dns": dns, "ip_local": (adrese or [""])[0],
			"netns": True, "cand": int(time.time()), "comenzi_rele": rele}), 0o600)
		jurnal("%s sus in %s: %s, %d comenzi rele" % (fel, NETNS, dev, rele))
		return rele
	_stergeReguli((PRIO_SERVER, PRIO_DNS, PRIO_CASA, PRIO_TOT, PRIO_ALES), len(plan.get("ales") or []))
	_ip("-4", "route", "flush", "table", TABELA)
	rele = 0
	if configureaza:
		for a in adrese:
			rele += aplicaComenzi([["-4", "address", "replace", a] + (["peer", peer] if peer else []) + ["dev", dev]])
		rele += aplicaComenzi([["link", "set", "dev", dev, "mtu", mtu, "up"]])
	mod = plan.get("mod", "tot")
	servere = sorted(set([s for s in servere if _ipv4(s)] + list(plan.get("servere") or [])))
	rele += aplicaComenzi(comenziPornire(dev, servere, mod, bool(plan.get("oprire_totala")), plan.get("ales") or []))
	pus = puneDnsTunel(plan, dns, dev)
	_dosar(DOSAR_RULARE)
	_scrieAtomic(CALE_SUS, json.dumps({"fel": fel, "dev": dev, "dns": dns, "ip_local": (adrese or [""])[0],
		"dns_pus": pus, "cand": int(time.time()), "comenzi_rele": rele}), 0o600)
	jurnal("%s sus: %s, %d comenzi rele" % (fel, dev, rele))
	return rele


def josTun(fel):
	"""VPN interface dropped (program script): like --down for openvpn."""
	plan = _citestePlan()
	_sterge(CALE_SUS)
	if plan.get("mod") == "navigator":
		jurnal("%s jos: navigatorul ramane fara internet pana revine VPN-ul" % fel)
		return 0
	if os.path.exists(_cale(CALE_OPRIRE)) or not plan.get("oprire_totala"):
		curataRetea()
		jurnal("%s jos: rutarea scoasa" % fel)
	else:
		jurnal("%s jos: oprirea totala ramane (internetul oprit pana revine VPN-ul)" % fel)
	return 0


# ---------------------------------------------------------------- OpenConnect

def argumenteOpenconnect(d, nume):
	"""Openconnect command line (without password: it goes on stdin). All options in --x=value format, and the
	address is verified (https://...), so nothing from the user can become an option."""
	a = [_program("openconnect") or CAI_PROGRAME["openconnect"][0], "--non-inter", "--passwd-on-stdin",
		"--interface=" + INTERFATA_OC, "--script=%s %s openconnect-script" % (PYTHON, _caleScript()),
		"--protocol=" + d.get("protocol", "anyconnect"), "--user=" + nume, "--timestamp"]
	if d.get("grup"):
		a.append("--authgroup=" + d["grup"])
	if d.get("pin"):
		a.append("--servercert=" + d["pin"])
	a.append(d["url"])
	return a


_PIN_IN_JURNAL = re.compile(r"--servercert[= ](pin-sha256:[A-Za-z0-9+/]{43}=)")
_ERORI_OC = (
	("Login failed", N_("Numele sau parola nu sunt bune. VPN-ul nu mai încearcă singur."), True),
	("Authentication failed", N_("Numele sau parola nu sunt bune. VPN-ul nu mai încearcă singur."), True),
	("Failed to complete authentication", N_("Numele sau parola nu sunt bune. VPN-ul nu mai încearcă singur."), True),
	("User input required in non-interactive mode", N_("Serverul cere încă un cod (de pe telefon sau prin SMS); "
		"receptorul nu îl poate da."), True),
	("certificate from VPN server", N_("Certificatul serverului nu este de încredere."), False),
	("Failed to open HTTPS connection", N_("Serverul nu răspunde. Verifică adresa lui."), False),
	("Failed to connect to host", N_("Serverul nu răspunde. Verifică adresa lui."), False),
)


def eroareOpenconnect():
	"""(the reason is account error, pin proposed for an unknown certificate)"""
	coada = _jurnalProtocol("openconnect")
	m = _PIN_IN_JURNAL.search(coada)
	if m:
		# certificate was not received (openconnect proposes --servercert); also says "User input required", because it would have
		# asked for a yes. With the correct pin in the profile, "verify failed" still appears, but without a proposal, and the link proceeds
		return _(N_("Certificatul serverului nu este de încredere.")), False, m.group(1)
	for semn, motiv, de_cont in _ERORI_OC:
		if semn in coada:
			return _(motiv), de_cont, (m.group(1) if m else "")
	return "", False, (m.group(1) if m else "")


def _pornesteOpenconnect(p, servere, plan):
	d = dateProfil(p)
	sec = secreteProfil(p)
	if not d.get("url") or not sec.get("nume") or not sec.get("parola"):
		return False, _("Scrie întâi numele și parola contului.")
	if not incarcaTun():
		return False, _("Interfața tun nu se poate deschide (lipsește tun.ko). Instalează programele VPN.")
	_STARE["pin_propus"] = ""
	proc = _pornesteProces("openconnect", argumenteOpenconnect(d, sec["nume"]), intrare=sec["parola"] + "\n")
	limita = time.time() + TIMP_CONECTARE_S
	while time.time() < limita:
		if proc.poll() is not None:
			motiv, de_cont, pin = eroareOpenconnect()
			if pin and not d.get("pin"):
				_STARE["pin_propus"] = pin
			_STARE.update(eroare=motiv or _("OpenConnect s-a oprit. Verifică adresa serverului."), eroare_cont=de_cont)
			if not (setari()["oprire_totala"] and setari()["pornit"]) and plan.get("mod") != "navigator":
				curataRetea()
			return False, _STARE["eroare"]
		sus = _citesteJson(CALE_SUS) or {}
		if sus.get("fel") == "openconnect":
			_STARE.update(legatura="CONNECTED", adresa_tunel=sus.get("ip_local", ""))
			return True, _("Conectat la %s.") % p["titlu"]
		if PORNITOR is not None:
			break
		time.sleep(0.5)
	return True, _("Se conectează încă la %s.") % p["titlu"]


def scriptOpenconnect(mediu):
	"""Openconnect script (instead of vpnc-script): reason=connect sets up the interface, routing and DNS;
	disconnect removes them; the rest (pre-init, reconnect, attempt-reconnect) change nothing (interface remains)."""
	motiv = mediu.get("reason", "")
	dev = _numeDev(mediu.get("TUNDEV", ""), INTERFATA_OC)
	if motiv == "connect":
		local = _ipv4(mediu.get("INTERNAL_IP4_ADDRESS", ""))
		if not local:
			jurnal("openconnect connect fara adresa IPv4")
			return 0
		mtu = mediu.get("INTERNAL_IP4_MTU", "1300")
		dns = [x for x in (mediu.get("INTERNAL_IP4_DNS", "") or "").split() if _ipv4(x)]
		susTun("openconnect", dev, ["%s/32" % local], mtu, dns, [_ipv4(mediu.get("VPNGATEWAY", ""))])
		return 0
	if motiv == "disconnect":
		return josTun("openconnect")
	return 0


def pastreazaCertificatul():
	"""User trusts the OpenConnect server certificate shown at the last attempt: pin enters the profile. (success,
	message)."""
	pin = _STARE.get("pin_propus") or ""
	s = setari()
	p = profil(s["profil"])
	if not pin or p is None or p["fel"] != "openconnect" or not _PIN_OC.match(pin):
		return False, _("Nimic de schimbat.")
	d = dateProfil(p)
	d["pin"] = pin
	_scrieAtomic(_caleProfil(p), json.dumps(d, ensure_ascii=False), 0o600)
	_STARE["pin_propus"] = ""
	jurnal("certificatul serverului %s pastrat: %s" % (p["id"], pin))
	return True, _("Certificatul serverului este păstrat. Pornește din nou VPN-ul.")


# ---------------------------------------------------------------- Shadowsocks

def textTun2socks():
	return ("tunnel:\n  name: %s\n  mtu: 8500\n  ipv4: %s\n"
		"socks5:\n  port: %s\n  address: 127.0.0.1\n  udp: 'udp'\n"
		"misc:\n  log-level: warn\n") % (INTERFATA_SS, ADRESA_TUN_SS, PORT_SOCKS)


def configurareSs(d, parola, ip_server):
	return {"server": ip_server, "server_port": int(d["port"]), "local_address": "127.0.0.1",
		"local_port": int(PORT_SOCKS), "password": parola, "method": d["metoda"], "timeout": 300, "mode": "tcp_and_udp"}


def _pornesteSs(p, servere, plan):
	d = dateProfil(p)
	sec = secreteProfil(p)
	if not sec.get("parola"):
		return False, _("Scrie întâi parola.")
	if d.get("metoda") not in METODE_SS:
		return False, _("Metoda %s nu este cunoscută.") % str(d.get("metoda"))[:40]
	if not incarcaTun():
		return False, _("Interfața tun nu se poate deschide (lipsește tun.ko). Instalează programele VPN.")
	_dosar(DOSAR_RULARE)
	_scrieAtomic(DOSAR_RULARE + "/ss.json", json.dumps(configurareSs(d, sec["parola"], servere[0][0])), 0o600)
	_scrieAtomic(DOSAR_RULARE + "/tun2socks.yml", textTun2socks(), 0o600)
	ss = _pornesteProces("ss-local", [_program("ss-local") or CAI_PROGRAME["ss-local"][0], "-c",
		_cale(DOSAR_RULARE + "/ss.json")])
	t2s = _pornesteProces("tun2socks", [_program("tun2socks") or CAI_PROGRAME["tun2socks"][0],
		_cale(DOSAR_RULARE + "/tun2socks.yml")])
	if not _asteaptaInterfata(INTERFATA_SS) or ss.poll() is not None or t2s.poll() is not None:
		motiv = (_jurnalProtocol("ss-local", 300) + " " + _jurnalProtocol("tun2socks", 300)).strip()
		jurnal("shadowsocks nu a pornit: %s" % motiv)
		_STARE.update(eroare=_("Shadowsocks nu a pornit. Vezi metoda și parola."), eroare_cont=False)
		return False, _STARE["eroare"]
	# ss-local read the configuration at startup: password no longer stays on disk
	_sterge(DOSAR_RULARE + "/ss.json")
	susTun("shadowsocks", INTERFATA_SS, ["%s/32" % ADRESA_TUN_SS], "8500", [], [ip for ip, _p, _x in servere])
	_STARE.update(legatura="CONNECTED", adresa_tunel=ADRESA_TUN_SS)
	return True, _("Pornit spre %s.") % p["titlu"]


# ---------------------------------------------------------------- IKEv2 and L2TP/IPsec (strongSwan)

DOSAR_SWANCTL = DOSAR_RULARE + "/swanctl"
CALE_STRONGSWAN = DOSAR_RULARE + "/strongswan.conf"
CALE_VICI = DOSAR_RULARE + "/charon.vici"
CALE_DNS_IPSEC = DOSAR_RULARE + "/ipsec-dns"
CALE_RESOLVCONF_IPSEC = DOSAR_RULARE + "/ipsec-resolvconf"
CALE_JURNAL_CHARON = "/tmp/hds-vpn-charon-ike.log"
# plugins, in order: kernel-libipsec before kernel-netlink (IPsec is done by libipsec, via tun); those missing from the
# package are skipped with a warning. des and md4 before openssl: the image lacks the OpenSSL "legacy" provider, and
# the openssl plugin masquerades as DES-ECB and MD4 and fails only upon use; EAP-MSCHAPv2 (username and password)
# failed with "generating NT-Response failed". So DES-ECB and MD4 are provided by strongSwan's own plugins.
PLUGINURI_IKEV2 = ("random drbg nonce x509 revocation constraints pubkey pkcs1 pkcs7 pkcs8 pkcs12 pem des md4 openssl "
	"gmp aes sha1 sha2 md5 hmac kdf curve25519 kernel-libipsec kernel-netlink resolve socket-default vici "
	"eap-identity eap-mschapv2 eap-md5 xauth-generic")
# L2TP: transport mode, so kernel IPsec (without kernel-libipsec)
PLUGINURI_L2TP = PLUGINURI_IKEV2.replace("kernel-libipsec ", "")


def _hex(text):
	return "0x" + binascii.hexlify(text.encode("utf-8")).decode("ascii")


def textStrongswan(pluginuri):
	return ("charon {\n"
		"  load = %s\n"
		"  port = 0\n  port_nat_t = 0\n"
		"  install_routes = no\n  install_virtual_ip = yes\n"
		"  retransmit_tries = 3\n  close_ike_on_child_failure = yes\n"
		"  plugins {\n"
		"    vici {\n      socket = unix://%s\n    }\n"
		"    resolve {\n      file = %s\n      resolvconf {\n        path = %s\n      }\n    }\n"
		"  }\n"
		"  filelog {\n    hds {\n      path = %s\n      default = 1\n      time_format = %%H:%%M:%%S\n"
		"      append = no\n      flush_line = yes\n    }\n  }\n"
		"  syslog {\n    daemon {\n      default = -1\n    }\n  }\n"
		"}\n") % (pluginuri, _cale(CALE_VICI), _cale(CALE_DNS_IPSEC), _cale(CALE_RESOLVCONF_IPSEC),
		_cale(CALE_JURNAL_CHARON))


def textResolvconfIpsec():
	""""resolvconf" for charon's resolve plugin: strongSwan 5.9+ calls it when written in configuration (and when /sbin/resolvconf
	exists), otherwise writes to file; both lead only to CALE_DNS_IPSEC, never to /etc/resolv.conf..
	DNS is then set by the receiver (susTun), according to the chosen mode."""
	return ("#!/bin/sh\n# HdsVpn: DNS-ul dat de serverul IKEv2 ajunge numai aici\n"
		"case \"$1\" in -a) cat >> %s ;; esac\nexit 0\n") % _cale(CALE_DNS_IPSEC)


def certificateCa(d):
	"""Authorities used to verify the server: those from import, otherwise system ones (ca-certificates)."""
	if d.get("ca"):
		return [c for c in d["ca"] if isinstance(c, str)][:8]
	for c in CALE_CA_SISTEM:
		text = _citeste(c, 4 * 1024 * 1024)
		if text:
			return _certificateToate(text)
	return []


def _certificateToate(text):
	rez = []
	for m in _PEM_CERT.finditer(text or ""):
		rez.append(m.group(0))
		if len(rez) >= 400:
			break
	return rez


def textSwanctlIkev2(d, sec, ip_servere, nume_ca):
	"""swanctl.conf for IKEv2: only verified values (IP addresses, whitelisted identities, whitelisted proposals,
	filenames created by us) and secrets as 0x<hex>: nothing from the user can be read as syntax."""
	auth = d.get("auth", "eap")
	r = ["connections {", "  hds {", "    version = 2", "    remote_addrs = %s" % ",".join(ip_servere),
		"    remote_port = %s" % (d.get("port") or "500"), "    vips = 0.0.0.0", "    encap = yes",
		"    dpd_delay = 30s", "    keyingtries = 1"]
	if d.get("ike"):
		r.append("    proposals = %s,default" % d["ike"])
	r.append("    local {")
	if auth.startswith("psk"):
		r += ["      auth = psk"] + (["      id = %s" % d["id_local"]] if d.get("id_local") else [])
		if auth.endswith("eap"):
			r += ["    }", "    local-eap {", "      auth = eap", "      eap_id = %s" % sec["nume"]]
	else:
		r += ["      auth = eap", "      id = %s" % sec["nume"], "      eap_id = %s" % sec["nume"]]
	r.append("    }")
	r += ["    remote {", "      id = %s" % d["id_server"]]
	if auth.startswith("psk"):
		r.append("      auth = psk")
	else:
		r += ["      auth = pubkey", "      cacerts = %s" % ",".join(nume_ca)]
	r += ["    }", "    children {", "      hds {", "        remote_ts = 0.0.0.0/0", "        dpd_action = restart",
		"        close_action = none"]
	if d.get("esp"):
		r.append("        esp_proposals = %s,default" % d["esp"])
	r += ["      }", "    }", "  }", "}", "secrets {"]
	if auth.endswith("eap"):
		r += ["  eap-hds {", "    id = %s" % sec["nume"], "    secret = %s" % _hex(sec["parola"]), "  }"]
	if auth.startswith("psk"):
		r += ["  ike-hds {", "    id-1 = %s" % d["id_server"], "    secret = %s" % _hex(sec["psk"]), "  }"]
	r.append("}")
	return "\n".join(r) + "\n"


def textSwanctlL2tp(sec, ip_server):
	return "\n".join(["connections {", "  hds {", "    version = 1", "    remote_addrs = %s" % ip_server,
		"    proposals = aes256-sha1-modp2048,aes128-sha1-modp2048,aes256-sha1-modp1024,aes128-sha1-modp1024,"
		"3des-sha1-modp1024,default", "    keyingtries = 1", "    local {", "      auth = psk", "    }",
		"    remote {", "      auth = psk", "    }", "    children {", "      l2tp {", "        mode = transport",
		"        local_ts = dynamic[udp/1701]", "        remote_ts = dynamic[udp/1701]",
		# ESP in kernel: only what the image kernels have (no SHA-384/512 and ChaCha20; V1 table)
		"        esp_proposals = aes256-sha256,aes128-sha256,aes256-sha1,aes128-sha1,3des-sha1", "      }", "    }", "  }",
		"}",
		"secrets {", "  ike-hds {", "    secret = %s" % _hex(sec["psk"]), "  }", "}"]) + "\n"


def _swanctl(*argv, **k):
	mediu = dict(os.environ, STRONGSWAN_CONF=_cale(CALE_STRONGSWAN), SWANCTL_DIR=_cale(DOSAR_SWANCTL))
	cmd = [_program("swanctl") or CAI_PROGRAME["swanctl"][0]] + list(argv) + ["--uri", "unix://" + _cale(CALE_VICI)]
	if RULATOR is not None:
		return RULATOR(cmd, k.get("timeout", TIMP_PROGRAM_S))
	try:
		p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
			timeout=k.get("timeout", TIMP_PROGRAM_S), env=mediu)
		return p.returncode, p.stdout.decode("utf-8", "replace")
	except subprocess.TimeoutExpired:
		return -2, "timeout"
	except OSError as eroare:
		return -1, str(eroare)


_ERORI_IPSEC = (
	("EAP_FAILURE", N_("Numele sau parola nu sunt bune. VPN-ul nu mai încearcă singur."), True),
	("ERROR_AUTHENTICATION_FAILURE", N_("Numele sau parola nu sunt bune. VPN-ul nu mai încearcă singur."), True),
	("EAP_MSCHAPV2 method failed", N_("Numele sau parola nu sunt bune. VPN-ul nu mai încearcă singur."), True),
	("AUTHENTICATION_FAILED", N_("Numele, parola sau cheia comună nu sunt bune. VPN-ul nu mai încearcă singur."), True),
	("no trusted", N_("Certificatul serverului nu se potrivește cu autoritatea lui (CA). Adaugă certificatul CA al "
		"furnizorului."), False),
	("constraint check failed", N_("Certificatul serverului nu se potrivește cu numele lui."), False),
	("no issuer certificate found", N_("Certificatul serverului nu se potrivește cu autoritatea lui (CA). Adaugă "
		"certificatul CA al furnizorului."), False),
	("NO_PROPOSAL_CHOSEN", N_("Serverul nu primește cifrurile receptorului."), False),
	("giving up after", N_("Serverul nu răspunde. Încearcă alt server."), False),
	("unable to resolve", N_("Nu găsesc adresa serverului. Verifică legătura la internet."), False),
)


def eroareIpsec():
	coada = _citeste(CALE_JURNAL_CHARON, 262144) or ""
	coada = coada[-16384:]
	for semn, motiv, de_cont in _ERORI_IPSEC:
		if semn in coada:
			return _(motiv), de_cont
	return "", False


def _pornesteCharon(pluginuri):
	"""charon started with our configuration; True when the vici socket responds."""
	_dosar(DOSAR_RULARE)
	_dosar(DOSAR_SWANCTL)
	for sub in ("x509ca", "x509", "private", "conf.d"):
		_dosar(DOSAR_SWANCTL + "/" + sub)
	_scrieAtomic(CALE_STRONGSWAN, textStrongswan(pluginuri), 0o600)
	_scrieAtomic(CALE_RESOLVCONF_IPSEC, textResolvconfIpsec(), 0o700)
	_sterge(CALE_DNS_IPSEC)
	# charon writes to its log and the account name (IKE identity): the file is created 0600 beforehand, charon opens
	# it without changing its permissions, and it is cleared at each startup (append = no)
	_scrieAtomic(CALE_JURNAL_CHARON, "", 0o600)
	_sterge(CALE_VICI)
	mediu = dict(os.environ, STRONGSWAN_CONF=_cale(CALE_STRONGSWAN))
	proc = _pornesteProces("charon", [_program("charon") or CAI_PROGRAME["charon"][0]], mediu=mediu)
	for _i in range(100):
		if proc.poll() is not None:
			return False
		if os.path.exists(_cale(CALE_VICI)) or PORNITOR is not None:
			return True
		time.sleep(0.1)
	return False


def _incarcaSiInitiaza(text_conf, copil):
	"""Writes swanctl.conf (0600), loads it, deletes it (secrets remain only in charon) and starts the link.
	(success, swanctl text)."""
	cale = DOSAR_SWANCTL + "/swanctl.conf"
	_scrieAtomic(cale, text_conf, 0o600)
	try:
		cod, text = _swanctl("--load-all", "--file", _cale(cale))
	finally:
		_sterge(cale)
	if cod != 0:
		jurnal("swanctl --load-all: %s" % ascunde(text.strip())[-300:])
		return False, text
	cod, text = _swanctl("--initiate", "--child", copil, "--timeout", str(TIMP_IPSEC_S), timeout=TIMP_IPSEC_S + 10)
	return cod == 0, text


_VIP = re.compile(r"(?m)^\s*local\s+.*\[(\d{1,3}(?:\.\d{1,3}){3})\]\s*$")


def adresaVirtuala(text):
	"""Address given by server (virtual IP) from `swanctl --list-sas`: the last [x.x.x.x] on the local line."""
	m = _VIP.search(text or "")
	return _ipv4(m.group(1)) if m else ""


def _dnsIpsec():
	return [x for x in re.findall(r"(?m)^nameserver\s+(\S+)", _citeste(CALE_DNS_IPSEC, 4096) or "") if _ipv4(x)]


def _pornesteIkev2(p, servere, plan):
	d = dateProfil(p)
	sec = secreteProfil(p)
	lipsa = campuriLipsa(p)
	if lipsa:
		return False, _("Mai scrie: %s.") % ", ".join(textCamp(c) for c in lipsa)
	if not incarcaTun():
		return False, _("Interfața tun nu se poate deschide (lipsește tun.ko). Instalează programele VPN.")
	ca = [] if d.get("auth", "eap").startswith("psk") else certificateCa(d)
	if not d.get("auth", "eap").startswith("psk") and not ca:
		return False, _("Lipsește certificatul serverului (ca).")
	if not _pornesteCharon(PLUGINURI_IKEV2):
		motiv, _c = eroareIpsec()
		return False, motiv or _("strongSwan nu a pornit.")
	nume_ca = []
	for i, c in enumerate(ca):
		n = "ca%03d.pem" % i
		_scrieAtomic("%s/x509ca/%s" % (DOSAR_SWANCTL, n), c + "\n", 0o600)
		nume_ca.append(n)
	ips = sorted(set(ip for ip, _p, _x in servere))
	reusit, text = _incarcaSiInitiaza(textSwanctlIkev2(d, sec, ips, nume_ca), "hds")
	if not reusit:
		motiv, de_cont = eroareIpsec()
		_STARE.update(eroare=motiv or _("Serverul IKEv2 nu a primit legătura."), eroare_cont=de_cont)
		_opresteProces("charon")
		if not (setari()["oprire_totala"] and setari()["pornit"]) and plan.get("mod") != "navigator":
			curataRetea()
		return False, _STARE["eroare"]
	cod, lista = _swanctl("--list-sas")
	vip = adresaVirtuala(lista)
	if not vip:
		_STARE.update(eroare=_("Serverul nu a dat o adresă receptorului (virtual IP)."), eroare_cont=False)
		_opresteProces("charon")
		return False, _STARE["eroare"]
	if not _asteaptaInterfata(INTERFATA_IPSEC):
		_opresteProces("charon")
		return False, _("Interfața tun nu se poate deschide (lipsește tun.ko). Instalează programele VPN.")
	susTun("ikev2", INTERFATA_IPSEC, ["%s/32" % vip], "1400", _dnsIpsec(), ips)
	_STARE.update(legatura="CONNECTED", adresa_tunel=vip, sa_ok=True)
	return True, _("Conectat la %s.") % p["titlu"]


def legaturaIpsec():
	"""True when charon has the link established (`swanctl --list-sas`: ESTABLISHED and INSTALLED)."""
	cod, text = _swanctl("--list-sas", timeout=10)
	return cod == 0 and "ESTABLISHED" in text and "INSTALLED" in text


# L2TP/IPsec: xl2tpd + pppd (via pty) over IPsec in transport mode

def _ghilimelePpp(x):
	return '"%s"' % x.replace("\\", "\\\\").replace('"', '\\"')


def textPppOpt(sec):
	"""pppd options (0600, in DOSAR_RULARE, deleted after connection): name with whitelist, password in quotes with \\ and
	" escaped (pppd reads them like that); interface, scripts and DNS are chosen by the receiver."""
	return "\n".join(["ipcp-accept-local", "ipcp-accept-remote", "refuse-eap", "noccp", "noauth", "mtu 1400",
		"mru 1400", "nodefaultroute", "noipdefault", "usepeerdns", "persist", "maxfail 3", "lcp-echo-interval 30",
		"lcp-echo-failure 4", "logfd 2", "ifname %s" % INTERFATA_PPP, "ip-up-script %s" % _cale(DOSAR_RULARE + "/ppp-sus"),
		"ip-down-script %s" % _cale(DOSAR_RULARE + "/ppp-jos"), "name %s" % _ghilimelePpp(sec["nume"]),
		"password %s" % _ghilimelePpp(sec["parola"])]) + "\n"


def textXl2tpd(ip_server):
	return "\n".join(["[global]", "port = 1701", "", "[lac hds]", "lns = %s" % ip_server, "ppp debug = no",
		"pppoptfile = %s" % _cale(DOSAR_RULARE + "/ppp.opt"), "length bit = yes", "redial = no",
		"autodial = no"]) + "\n"


def _scriptPpp(fel):
	return "#!/bin/sh\nexec %s %s ppp-%s \"$@\"\n" % (PYTHON, _caleScript(), fel)


def _pornesteL2tp(p, servere, plan):
	if plan.get("mod") == "navigator":
		return False, _("L2TP nu poate trece numai navigatorul prin VPN. Alege alt rând la Ce trece prin VPN.")
	sec = secreteProfil(p)
	lipsa = campuriLipsa(p)
	if lipsa:
		return False, _("Mai scrie: %s.") % ", ".join(textCamp(c) for c in lipsa)
	ok, motiv = nucleuPoate("l2tp")
	if not ok:
		return False, motiv
	for m in ("ppp_generic", "ppp_async", "esp4", "xfrm4_mode_transport", "xfrm_user"):
		_ruleaza([PROGRAM_MODPROBE, m], 20)
	ip = servere[0][0]
	if not _pornesteCharon(PLUGINURI_L2TP):
		motiv, _c = eroareIpsec()
		return False, motiv or _("strongSwan nu a pornit.")
	reusit, text = _incarcaSiInitiaza(textSwanctlL2tp(sec, ip), "l2tp")
	if not reusit:
		motiv, de_cont = eroareIpsec()
		_STARE.update(eroare=motiv or _("Serverul L2TP nu a primit legătura IPsec."), eroare_cont=de_cont)
		_opresteProces("charon")
		return False, _STARE["eroare"]
	for fel in ("sus", "jos"):
		_scrieAtomic(DOSAR_RULARE + "/ppp-" + fel, _scriptPpp(fel), 0o700)
	_scrieAtomic(DOSAR_RULARE + "/ppp.opt", textPppOpt(sec), 0o600)
	_scrieAtomic(DOSAR_RULARE + "/xl2tpd.conf", textXl2tpd(ip), 0o600)
	control = DOSAR_RULARE + "/xl2tpd.control"
	_sterge(control)
	_pornesteProces("xl2tpd", [_program("xl2tpd") or CAI_PROGRAME["xl2tpd"][0], "-D", "-c",
		_cale(DOSAR_RULARE + "/xl2tpd.conf"), "-p", _cale(DOSAR_RULARE + "/xl2tpd.pid.intern"), "-C", _cale(control)])
	for _i in range(50):
		if os.path.exists(_cale(control)) or PORNITOR is not None:
			break
		time.sleep(0.1)
	try:
		fd = os.open(_cale(control), os.O_WRONLY | getattr(os, "O_NONBLOCK", 0))
		try:
			os.write(fd, b"c hds\n")
		finally:
			os.close(fd)
	except OSError as eroare:
		jurnal("xl2tpd control: %s" % eroare)
	limita = time.time() + TIMP_CONECTARE_S
	while time.time() < limita:
		sus = _citesteJson(CALE_SUS) or {}
		if sus.get("fel") == "l2tp":
			_sterge(DOSAR_RULARE + "/ppp.opt")
			_STARE.update(legatura="CONNECTED", adresa_tunel=sus.get("ip_local", ""))
			return True, _("Conectat la %s.") % p["titlu"]
		motiv, de_cont = eroareL2tp()
		if de_cont:
			_STARE.update(eroare=motiv, eroare_cont=True)
			_sterge(DOSAR_RULARE + "/ppp.opt")
			return False, motiv
		if not procesViu("xl2tpd") or PORNITOR is not None:
			break
		time.sleep(0.5)
	if PORNITOR is not None:
		return True, _("Se conectează încă la %s.") % p["titlu"]
	_sterge(DOSAR_RULARE + "/ppp.opt")
	return True, _("Se conectează încă la %s.") % p["titlu"]


def eroareL2tp():
	"""(the reason is account error) from xl2tpd and pppd output (logfd 2), then from charon's log."""
	coada = _jurnalProtocol("xl2tpd")
	if "authentication failed" in coada.lower():
		return _("Numele sau parola nu sunt bune. VPN-ul nu mai încearcă singur."), True
	return eroareIpsec()


def scriptPpp(fel, argv, mediu):
	"""pppd's ip-up-script / ip-down-script: argv = interface, tty, speed, local address, remote address."""
	dev = _numeDev(argv[0] if argv else "", INTERFATA_PPP)
	if fel == "sus":
		local = _ipv4(argv[3] if len(argv) > 3 else "")
		dns = [x for x in (mediu.get("DNS1", ""), mediu.get("DNS2", "")) if _ipv4(x)]
		susTun("l2tp", dev, ["%s/32" % local] if local else [], "1400", dns, [], configureaza=False)
		return 0
	return josTun("l2tp")


def eroareProtocol(fel):
	"""(the reason for the last error of the type is account error)"""
	if fel == "openvpn":
		return eroareOpenvpn()
	if fel == "openconnect":
		motiv, de_cont, _pin = eroareOpenconnect()
		return motiv, de_cont
	if fel == "l2tp":
		return eroareL2tp()
	if fel == "ikev2":
		return eroareIpsec()
	return "", False


# ---------------------------------------------------------------- IP seen on the internet

_ULTIMA_EROARE_IP = [None]


def aflaIp():
	"""{"ip", "country", "city", "when"} from SERVICII_IP (first to respond), None if none respond (last
	error remains in _ULTIMA_EROARE_IP, for clock text)."""
	_ULTIMA_EROARE_IP[0] = None
	try:
		from urllib.request import Request, urlopen
	except ImportError:
		return None
	for u in SERVICII_IP:
		try:
			r = urlopen(Request(u, headers={"User-Agent": UA, "Accept": "application/json"}), timeout=TIMP_IP_S)
			date = json.loads(r.read(16384).decode("utf-8", "replace"))
		except Exception as eroare:
			_ULTIMA_EROARE_IP[0] = eroare
			jurnal("IP-ul de la %s: %s" % (u, eroare))
			continue
		rez = _ipDinRaspuns(date)
		if rez:
			return rez
	return None


def _ipDinRaspuns(date):
	if not isinstance(date, dict):
		return None
	ip = str(date.get("ip") or "")[:45]
	try:
		ipaddress.ip_address(ip)
	except ValueError:
		return None
	tara = str(date.get("country") or "")[:2].upper()
	oras = re.sub(r"[^\w .\-]", "", str(date.get("city") or ""), flags=re.U)[:40]
	return {"ip": ip, "tara": tara if re.match(r"^[A-Z]{2}\Z", tara) else "", "oras": oras, "cand": int(time.time())}


def _aflaIpNetns():
	"""Like aflaIp, but from NETNS (navigator mode): curl started with ip netns exec, so through the tunnel and with VPN DNS."""
	_ULTIMA_EROARE_IP[0] = None
	for u in SERVICII_IP:
		cod, text = _ruleaza([PROGRAM_IP, "netns", "exec", NETNS, PROGRAM_CURL, "-sS", "-m", str(TIMP_IP_S), "-A", UA,
			"-H", "Accept: application/json", u], TIMP_IP_S + 5)
		if cod != 0:
			_ULTIMA_EROARE_IP[0] = text.strip()[-300:]
			jurnal("IP-ul din %s de la %s: %s" % (NETNS, u, text.strip()[-200:]))
			continue
		try:
			rez = _ipDinRaspuns(json.loads(text[:16384]))
		except ValueError:
			rez = None
		if rez:
			return rez
	return None


def aflaIpVpn():
	"""Address seen on the internet via VPN: from NETNS in navigator mode, otherwise from the base namespace."""
	sus = _citesteJson(CALE_SUS) or {}
	if sus.get("netns") or _citestePlan().get("mod") == "navigator":
		return _aflaIpNetns()
	return aflaIp()


def _mesajCeas(eroare):
	"""The text "clock is behind" (Components/HdsCeasHttps.py) when the certificate fails due to the clock, otherwise None."""
	if eroare is None:
		return None
	try:
		from Components import HdsCeasHttps
		return HdsCeasHttps.mesaj(eroare)
	except Exception:
		return None


TIMP_STRANGERE_S = 10
# WireGuard no longer uses a session after 180 s without a new handshake (REJECT_AFTER_TIME); with traffic, it renews at 120
# s; after TUNEL_MORT_S without a new handshake and no response from tunnel DNS, the tunnel is considered dead
TUNEL_MORT_S = 195


def _dormi(secunde):
	(ASTEPTARE or time.sleep)(secunde)


def _aflaIpDupaPornire():
	"""Address seen on the internet immediately after VPN startup. AS344 (ndairou, sf8008 0.8.0, 01.12.2026): after
	starting WireGuard the first check failed with SSL UNEXPECTED_EOF, and the same request worked a few
	minutes later on the same tunnel; probable cause: request leaves before the first handshake. WireGuard/AmneziaWG:
	first handshake (at most TIMP_STRANGERE_S), then check; if it still fails, log states error and handshake
	age, and it tries again after 2 s."""
	sus = _citesteJson(CALE_SUS) or {}
	fel = sus.get("fel") or _citestePlan().get("fel")
	varsta = None
	if fel in ("wireguard", "amneziawg"):
		netns = bool(sus.get("netns"))
		for _n in range(int(TIMP_STRANGERE_S * 2)):
			if LUCRARI.anulareWg():
				return None
			varsta = strangereMana(netns=netns, amnezia=fel == "amneziawg")
			if varsta is not None:
				break
			_dormi(0.5)
	if LUCRARI.anulareWg():
		return None
	ip = aflaIpVpn()
	if ip is None:
		jurnal("adresa IP dupa pornire: %s; strangerea de mana: %s" % (ascunde(_ULTIMA_EROARE_IP[0]),
			"niciuna" if varsta is None else "acum %d s" % varsta))
		_dormi(2)
		if LUCRARI.anulareWg():
			return None
		ip = aflaIpVpn()
		if ip is None:
			jurnal("adresa IP dupa pornire, a doua incercare: %s" % ascunde(_ULTIMA_EROARE_IP[0]))
	return ip


def verificaIp():
	rez = aflaIpVpn() if setari()["pornit"] else aflaIp()
	_STARE["ip"] = rez
	if rez is None:
		return False, _mesajCeas(_ULTIMA_EROARE_IP[0]) or _("Nu am putut afla adresa IP. Verifică legătura la internet.")
	return True, textIp(rez)


# ---------------------------------------------------------------- guard

_PAZA = {"fir": None, "opreste": False}


def _pornestePaza():
	f = _PAZA.get("fir")
	if f is not None and f.is_alive():
		return
	_PAZA["opreste"] = False
	f = threading.Thread(target=_bucla, name="HdsVpn-paza")
	f.daemon = True
	_PAZA["fir"] = f
	f.start()


def _citesteLegatura():
	"""Link status now: (type, connected, alive)."""
	_STARE["verificat"] = time.monotonic()
	pid = pidOpenvpn()
	if pid:
		st, adresa = stareOpenvpn()
		# The up script can finish while management answers. Read its confirmation afterwards.
		sus = _citesteJson(CALE_SUS) or {}
		conectat = st == "CONNECTED" and sus.get("fel") == "openvpn"
		if st == "CONNECTED" and not conectat:
			_STARE["eroare"] = _("Tunelul VPN răspunde, dar configurarea rețelei nu s-a terminat. Vezi jurnalul VPN.")
		_STARE.update(legatura=st if conectat or st != "CONNECTED" else "WAIT", adresa_tunel=adresa)
		return "openvpn", conectat, True
	sus = _citesteJson(CALE_SUS) or {}
	in_ns = not interfataExista(INTERFATA_WG) and wgInNetns() and _ip("-n", NETNS, "link", "show", "dev",
		INTERFATA_WG)[0] == 0
	if interfataExista(INTERFATA_WG) or in_ns:
		# WireGuard does not have a link: the server responded if there was a handshake (it is renewed only when something passes
		# through the tunnel, so an old one does not mean a drop)
		fel_wg = "amneziawg" if (sus.get("fel") or _citestePlan().get("fel")) == "amneziawg" else "wireguard"
		v = strangereMana(netns=in_ns, amnezia=True) if fel_wg == "amneziawg" else strangereMana(netns=in_ns)
		conectat = v is not None and sus.get("fel") == fel_wg
		# A confirmation from before the current attempt does not belong to it. An inactive tunnel can however keep an old confirmation
		# from the SAME attempt: WireGuard does not renew the session without traffic.
		if conectat and fel_wg == "wireguard" and sus.get("tentativa"):
			plan = _citestePlan()
			conectat = sus["tentativa"] == plan.get("tentativa") and int(time.time()) - v >= plan.get("cand", 0)
			if not conectat:
				_STARE["wg_citire"] = "vechi"
		_STARE.update(legatura="CONNECTED" if conectat else "WAIT", adresa_tunel="")
		return fel_wg, conectat, True
	fel = felViu()
	if fel:
		# programs are running; link is ready when their script has written sus.json (for IPsec and while charon has it established)
		conectat = fel != "amneziawg" and sus.get("fel") == fel and (fel not in ("ikev2", "l2tp") or _STARE.get("sa_ok", True))
		_STARE.update(legatura="CONNECTED" if conectat else "WAIT", adresa_tunel=sus.get("ip_local", "") if conectat
			else "")
		return fel, conectat, True
	_STARE.update(legatura="", adresa_tunel="")
	return sus.get("fel", ""), False, False


def _motivWg(plan):
	"""Diagnostic finished, without raw program text or configuration data."""
	citire = _STARE.get("wg_citire")
	if citire == "program":
		return _("Programul WireGuard nu poate fi pornit. Verifică instalarea programelor VPN.")
	if citire == "citire":
		return _("Nu pot citi starea WireGuard. Verifică programele VPN și jurnalul VPN.")
	if citire == "gol":
		return _("WireGuard nu are o configurație de partener confirmată. Importă din nou fișierul serverului.")
	sus = _citesteJson(CALE_SUS) or {}
	for endpoint in (sus.get("endpointuri") or (plan.get("servere") or [])[:1])[:16]:
		fel, dev = citesteRuta(*_ruleaza([PROGRAM_IP, "-4", "route", "get", endpoint], 5))
		if fel != "dev" or dev == INTERFATA_WG:
			return _("Ruta către serverul WireGuard nu este disponibilă. Verifică legătura la internet.")
	return _("Serverul WireGuard nu a confirmat legătura în timpul alocat. Verifică adresa serverului, cheile și accesul UDP.")


def _incheieTentativaWg(plan, motiv, expirata=True):
	"""Under the network lock: releases only the attempt confirmed in the plan and sus.json."""
	sus = _citesteJson(CALE_SUS) or {}
	if (_citestePlan() != plan or not plan.get("tentativa") or
			sus.get("tentativa") != plan["tentativa"] or sus.get("fel") != "wireguard" or
			sus.get("dev") != INTERFATA_WG):
		return False
	blocare = plan.get("oprire_totala") and not sus.get("netns")
	# We do not remove any protection rules between attempts. The sentinel remains in the table even when the kernel
	# automatically removes the routes of the deleted interface; existing IPv4/IPv6 rules remain continuously in force.
	if blocare and _ip("-4", "route", "replace", "unreachable", "default", "metric", METRICA_BLOCARE,
			"table", TABELA)[0] != 0:
		_STARE.update(eroare=_("Nu pot păstra blocarea traficului la expirarea WireGuard. Vezi jurnalul VPN."),
			eroare_cont=False, ip=None)
		return False
	if sus.get("netns"):
		cod, _text = _ip("-n", NETNS, "link", "del", INTERFATA_WG)
	else:
		cod, _text = _ip("link", "del", INTERFATA_WG)
	if cod != 0:
		if not sus.get("netns"):
			_stergeReguli((PRIO_DNS,))
			refaDns()
		_STARE.update(eroare=_("Tentativa WireGuard a expirat, dar interfața nu a putut fi eliberată. Vezi jurnalul VPN."),
			eroare_cont=False, legatura="WAIT", ip=None, dns_suspendat=True)
		return False
	if sus.get("netns"):
		if _textResolv(CALE_RESOLV_NETNS).startswith(TEXT_RESOLV):
			_sterge(CALE_RESOLV_NETNS)
	elif blocare:
		_stergeReguli((PRIO_DNS,))
		refaDns()
		scoateHosts()
	else:
		curataRetea()
	_sterge(CALE_SUS)
	_STARE.update(eroare=motiv, eroare_cont=False, legatura="", adresa_tunel="", ip=None)
	if expirata:
		jurnal("WireGuard: tentativa incheiata fara confirmare dupa %d s" % TIMP_CONECTARE_S)
	else:
		jurnal("WireGuard: tentativa anterioara eliberata pentru repornire")
	return True


def pasPaza(acum=None, greu=True):
	"""A guard pass (and in tests): link status; with `greu`, DNS, chosen mode addresses and restart."""
	acum = acum or time.time()
	if greu and _dnsPornireRamas() and not LUCRARI.stare()["lucreaza"]:
		with _LACAT_RETEA:
			if not LUCRARI.stare()["lucreaza"] and not _curataDnsPornire():
				_STARE["eroare"] = _("Nu pot elibera ruta temporară către DNS. Vezi jurnalul VPN.")
				return
			if _STARE.get("eroare") == _("Nu pot elibera ruta temporară către DNS. Vezi jurnalul VPN."):
				_STARE["eroare"] = ""
	_culegeCopilul()
	s = setari()
	proces = _identitateOpenvpn()
	fel, conectat, viu = _citesteLegatura()
	if greu and not viu and _dnsRamas() and not LUCRARI.stare()["lucreaza"]:
		with _LACAT_RETEA:
			if not vpnViu() and not LUCRARI.stare()["lucreaza"]:
				refaDns()
	if not conectat:
		confirmare = _citesteLegatura()
		if confirmare[1]:
			fel, conectat, viu = confirmare
		elif confirmare != (fel, conectat, viu):
			# An unstable observation must not start downtime or authorize recovery actions.
			return
	if conectat:
		_STARE.update(eroare="", eroare_cont=False)
		_STARE["neconectat_de"] = 0
		_STARE["reporniri"] = 0
	elif not _STARE["neconectat_de"]:
		_STARE["neconectat_de"] = acum
	if not greu or not s["pornit"] or LUCRARI.stare()["lucreaza"]:
		return
	plan = _citestePlan()
	# the name is found before the network lock (hundreds of hosts would hold up any VPN job)
	ales_nou = fixate_noi = None
	# "Use tunnel DNS" in the chosen mode, without total shutdown: a dead WireGuard tunnel (interface remains, so nothing is
	# removed) would leave the whole receiver without names, and support; True = dead (home DNS until it returns), False = alive
	dns_mort = None
	if viu and fel in ("wireguard", "amneziawg") and plan.get("dns_tunel") and plan.get("mod") == "ales" and \
			not plan.get("oprire_totala"):
		varsta = strangereMana(amnezia=fel == "amneziawg")
		if varsta is not None and varsta <= TUNEL_MORT_S:
			dns_mort = False
		elif _STARE.get("dns_suspendat"):
			# Home DNS does not pass through the tunnel: a probe via the WireGuard interface requests a new handshake (if
			# the server has returned, the next pass sees it and puts back the tunnel DNS)
			dns_mort = True
			pus = (_citesteJson(CALE_SUS) or {}).get("dns_pus") or []
			if pus:
				_ruleaza([PYTHON, _caleScript(), "wireguard-proba", pus[0]], 5)
		else:
			pus = (_citesteJson(CALE_SUS) or {}).get("dns_pus") or []
			dns_mort = not pus or intrebaDns(pus[0], termen=2) == 0
	if viu and conectat and plan.get("mod") == "ales":
		if acum - _STARE["ales_cand"] > ALES_IMPROSPATARE_S:
			_STARE["ales_cand"] = acum
			ales_nou = ipuriAles(s)
		if plan.get("fixeaza") and (acum - (_FIXATE.get("cand") or 0) > FIXARE_S or not blocHostsPus()):
			fixate_noi = aflaFixate(s)
	if viu and not conectat and fel == "openvpn":
		motiv, de_cont = eroareOpenvpn()
		if motiv:
			_STARE.update(eroare=motiv, eroare_cont=de_cont)
	if viu and fel in ("ikev2", "l2tp"):
		# charon renews the link by itself (dpd_action=restart); the guard only sees if it has it now
		_STARE["sa_ok"] = legaturaIpsec()
	with _LACAT_RETEA:
		# A user job may have replaced the client while this guard was waiting for the lock.
		if LUCRARI.stare()["lucreaza"] or not setari()["pornit"]:
			return
		if dns_mort and not _STARE.get("dns_suspendat"):
			_stergeReguli((PRIO_DNS,))
			refaDns()
			_STARE["dns_suspendat"] = True
			jurnal("WireGuard nu raspunde: DNS-ul de acasa pus la loc pana revine tunelul")
		elif dns_mort is False and _STARE.get("dns_suspendat"):
			_STARE["dns_suspendat"] = False
			sus = _citesteJson(CALE_SUS) or {}
			pus = sus.get("dns_pus") or []
			if pus and not sus.get("retele"):
				aplicaComenzi(comenziDnsTunel(pus))
			if pus:
				aplicaDns(pus)
			jurnal("tunelul raspunde iar: DNS-ul tunelului pus la loc")
		if viu and not conectat and fel in ("wireguard", "amneziawg") and _STARE["neconectat_de"] and \
				acum - _STARE["neconectat_de"] >= TIMP_CONECTARE_S:
			if _citestePlan() != plan:
				return
			confirmare = _citesteLegatura()
			if confirmare[1]:
				_STARE.update(eroare="", eroare_cont=False, neconectat_de=0, reporniri=0)
				return
			if confirmare != (fel, False, True):
				return
			if fel == "wireguard" and plan.get("tentativa"):
				motiv = _motivWg(plan)
				if not _incheieTentativaWg(plan, motiv):
					return
				viu = False
			# AS205 (tamiciav7): a "new" file from the same city had the same Endpoint; what works is the file of one server
			# with its name kept (the server is read from the name, NWG1)
			motiv = _("Serverul WireGuard nu răspunde. Ia de la furnizor fișierul unui server anume și lasă-i numele "
				"cum vine (de pildă fr1258-nordvpn.conf).")
			if fel == "amneziawg":
				motiv = _("The AmneziaWG server did not confirm the connection. Check the server address, keys and matching obfuscation parameters.")
			if viu and _STARE["eroare"] != motiv:
				jurnal("WireGuard: fara confirmare dupa %d s" % TIMP_CONECTARE_S)
			if viu:
				_STARE.update(eroare=motiv, eroare_cont=False)
		if fel == "openvpn" or proces is not None or plan.get("fel") == "openvpn":
			if (viu and proces is None) or _identitateOpenvpn() != proces:
				return
			if not conectat:
				asteptat = (fel, conectat, viu)
				if viu:
					motiv, de_cont = eroareOpenvpn()
				for n in range(2):
					confirmare = _citesteLegatura()
					if confirmare != asteptat:
						if confirmare[1]:
							_STARE.update(eroare="", eroare_cont=False, neconectat_de=0, reporniri=0)
						return
				if _identitateOpenvpn() != proces or LUCRARI.stare()["lucreaza"]:
					return
				if viu and de_cont:
					_STARE.update(eroare=motiv, eroare_cont=True)
					_opresteTot()
					salveazaSetari(pornit=False)
					return
		if viu and conectat:
			sus = _citesteJson(CALE_SUS) or {}
			# without "Use tunnel DNS" exactly as before (only in all mode); with it, servers set at startup
			if plan.get("dns_tunel"):
				# while the tunnel is considered dead, home DNS remains (tunnel DNS is not put back)
				dns = [] if _STARE.get("dns_suspendat") else (sus.get("dns_pus") or [])
			elif plan.get("mod") == "tot":
				dns = sus.get("dns") or list(DNS_REZERVA)
			else:
				dns = []
			if sus.get("fel") and dns and aplicaDns(dns):
				jurnal("DNS-ul VPN-ului pus din nou (l-a schimbat altcineva)")
			if plan.get("mod") == "ales" and (ales_nou is not None or fixate_noi is not None):
				if _citestePlan() != plan:
					return
				if fixate_noi is not None:
					plan = puneFixate(plan, fixate_noi)
					if ales_nou is not None:
						ales_nou += [ip for ips in fixate_noi.values() for ip in ips if ip not in ales_nou]
				vechi = list(plan.get("ales") or [])
				if ales_nou and set(ales_nou) != set(vechi):
					# first the new rules, then remove those that are no longer needed: not a single moment where chosen sources exit directly
					de_pus = [ip for ip in ales_nou if ip not in vechi]
					multime = set(ales_nou)
					de_scos = [ip for ip in vechi if ip not in multime]
					aplicaComenzi(comenziReguliAles(de_pus))
					aplicaComenzi([["-4", "rule", "del", "to", ip + "/32", "lookup", TABELA, "priority", PRIO_ALES]
						for ip in de_scos])
					plan["ales"] = ales_nou
					_scrieAtomic(CALE_PLAN, json.dumps(plan), 0o600)
			return
		# in navigator mode it does not stop: the navigator still does not exit directly, and openvpn returns by itself
		if viu and fel not in ("wireguard", "") and not plan.get("oprire_totala") and plan.get("mod") != "navigator" and \
				_STARE["neconectat_de"] and \
				acum - _STARE["neconectat_de"] > CADERE_LUNGA_S:
			jurnal("fara legatura de %d s: opresc openvpn, internetul merge direct pana la repornire" % (
				acum - _STARE["neconectat_de"]))
			_opresteTot()
			viu = False
		if viu:
			return
		motiv, de_cont = eroareProtocol(fel or plan.get("fel", ""))
		if de_cont:
			_STARE.update(eroare=motiv, eroare_cont=True)
			_opresteTot()
			salveazaSetari(pornit=False)
			jurnal("numele sau parola nu sunt bune: VPN-ul ramane oprit")
			return
		if not plan.get("oprire_totala") and plan.get("mod") != "navigator":
			curataRetea()
		if not _STARE["urmatoarea"]:
			pauza = REPORNIRI_S[min(_STARE["reporniri"], len(REPORNIRI_S) - 1)]
			_STARE["urmatoarea"] = acum + pauza
			jurnal("VPN-ul a cazut; repornesc peste %d s" % pauza)
			return
		if acum < _STARE["urmatoarea"]:
			return
		_STARE["urmatoarea"] = 0
		_STARE["reporniri"] += 1
	LUCRARI.porneste(LUCRARE_PORNESTE, _repornesteDupaCadere)


def _repornesteDupaCadere():
	if not setari()["pornit"]:
		return True, ""
	reusit, mesaj = _pornesteAcum()
	if LUCRARI.anulareWg():
		return False, ""
	if not reusit:
		_STARE["eroare"] = mesaj
	return reusit, mesaj


def _bucla():
	n = 0
	while not _PAZA["opreste"]:
		try:
			pasPaza(greu=(n % (PAZA_GREA_S // PAZA_S) == 0))
		except Exception as eroare:
			jurnal("paza: %r" % (eroare,))
		n += 1
		time.sleep(PAZA_S)
		if not setari()["pornit"] and not vpnViu() and not LUCRARI.stare()["lucreaza"] and not _dnsRamas() and not _dnsPornireRamas():
			break
	_PAZA["fir"] = None


# ---------------------------------------------------------------- tasks (one thread at a time)

class Lucrari(object):
	"""Runs one job (function that returns (success, message, ...)) on a separate thread. `sincron` runs it
	immediately (PC tests)."""

	def __init__(self):
		self._lacat = threading.Lock()
		self._curenta = None
		self._ultima = None
		self._numar = 0
		self.sincron = False
		self._anulare_wg = threading.Event()

	def porneste(self, nume, functie, *argumente):
		"""Number of the started job, or None if one is already running."""
		with self._lacat:
			if self._curenta is not None:
				return None
			self._numar += 1
			self._anulare_wg.clear()
			if nume in ("porneste", "reporneste", "reporneste-acum"):
				_STARE["wg_tentativa"] = None
			numar = self._numar
			self._curenta = {"id": numar, "nume": nume}
		if self.sincron:
			self._ruleaza(numar, nume, functie, argumente)
		else:
			fir = threading.Thread(target=self._ruleaza, args=(numar, nume, functie, argumente), name="HdsVpn-" + nume)
			fir.daemon = True
			fir.start()
		return numar

	def _ruleaza(self, numar, nume, functie, argumente):
		try:
			rez = functie(*argumente)
			reusit, mesaj = bool(rez[0]), rez[1]
		except Exception as eroare:
			reusit, mesaj = False, _("Eroare pe receptor: %s") % ascunde(eroare)
			jurnal("lucrarea %s: %r" % (nume, eroare))
		# Closing the job and accepting the shutdown are atomic. A request coming after the last function
		# check is consumed here; one coming after publication will start a new shutdown job.
		with self._lacat:
			anuleaza = self._anulare_wg.is_set()
			if anuleaza:
				self._curenta["nume"] = LUCRARE_OPRESTE
				self._anulare_wg.clear()
			else:
				self._ultima = {"id": numar, "nume": nume, "reusit": reusit, "mesaj": mesaj, "ora": time.time()}
				self._curenta = None
		if anuleaza:
			try:
				reusit, mesaj = _jobOpreste()
			except Exception as eroare:
				reusit, mesaj = False, _("Eroare pe receptor: %s") % ascunde(eroare)
			with self._lacat:
				self._ultima = {"id": numar, "nume": LUCRARE_OPRESTE, "reusit": reusit, "mesaj": mesaj, "ora": time.time()}
				self._curenta = None

	def cereOprireWg(self):
		with self._lacat:
			if (self._curenta and self._curenta["nume"] in ("porneste", "reporneste", "reporneste-acum") and
					_STARE.get("wg_tentativa")):
				self._anulare_wg.set()
				return self._curenta["id"]
		return None

	def anulareWg(self):
		return self._anulare_wg.is_set()

	def stare(self):
		with self._lacat:
			return {"lucreaza": self._curenta["nume"] if self._curenta else None,
				"ultima": dict(self._ultima) if self._ultima else None}


LUCRARI = Lucrari()

LUCRARE_PORNESTE = "porneste"
LUCRARE_OPRESTE = "opreste"
LUCRARE_STICK = "stick"
LUCRARE_IP = "ip"
LUCRARE_INSTALEAZA = "instaleaza"
LUCRARE_REPORNESTE = "reporneste"
LUCRARE_REPORNESTE_ACUM = "reporneste-acum"
LUCRARE_VITEZA = "viteza"
LUCRARE_DNS = "dns"
# WARP (44a992925): Screens/HdsVpn.py and HdsWebControl/vpn_web.py start the job with this name; it was missing, and Yes to WARP
# stopped the interface with AttributeError (AS458, tamiciav7, 05.12.2026). Text remains the default from textLucrare.
LUCRARE_ADAUGA = "adauga"


def _esecPornire(mesaj, era_pornit):
	if _STARE.get("wg_preluat") is False:
		# Network was not taken over: no pre-existing process or tunnel belongs to this refused attempt.
		viu = vpnViu()
		salveazaSetari(pornit=bool(era_pornit and viu))
		_STARE["wg_preflight_eroare"] = {"profil": setari()["profil"], "mesaj": mesaj}
		if not viu:
			# The VPN is off from here on: the block kept by the total shutdown for the next try goes away too.
			with _LACAT_RETEA:
				_opresteTot()
	else:
		salveazaSetari(pornit=False)
		with _LACAT_RETEA:
			_opresteTot()
	return False, mesaj


def _jobPorneste():
	era_pornit = setari()["pornit"]
	_STARE["wg_preluat"] = None
	s = salveazaSetari(pornit=True)
	reusit, mesaj = _pornesteAcum()
	if LUCRARI.anulareWg():
		return False, ""
	if not reusit:
		return _esecPornire(mesaj, era_pornit)
	if _STARE.get("legatura") == "CONNECTED" or interfataExista(INTERFATA_WG) or wgInNetns():
		ip = _aflaIpDupaPornire()
		if LUCRARI.anulareWg():
			return False, ""
		_STARE["ip"] = ip
		if ip:
			mesaj = "%s %s" % (mesaj, textIp(ip))
	jurnal("VPN pornit (%s, %s)" % (s["furnizor"], modEfectiv(s)))
	return True, mesaj


def _jobOpreste():
	salveazaSetari(pornit=False)
	return _opresteAcum()


def _jobReporneste():
	if not setari()["pornit"]:
		return True, _("Setarea este salvată.")
	_STARE["wg_preluat"] = None
	reusit, mesaj = _pornesteAcum()
	if LUCRARI.anulareWg():
		return False, ""
	if not reusit:
		return _esecPornire(mesaj, True)
	return True, _("Setarea este salvată; VPN-ul a pornit din nou.")


def _jobRepornesteAcum():
	""""Restart VPN" button: same server, link made again (tunnel, routes and DNS are removed first,
	in _startNow)."""
	if not setari()["pornit"]:
		return False, _("VPN-ul este oprit. Pornește-l întâi.")
	_STARE["wg_preluat"] = None
	reusit, mesaj = _pornesteAcum()
	if LUCRARI.anulareWg():
		return False, ""
	if not reusit:
		return _esecPornire(mesaj, True)
	mesaj = _("VPN-ul a pornit din nou.")
	if _STARE.get("legatura") == "CONNECTED" or interfataExista(INTERFATA_WG) or wgInNetns():
		ip = _aflaIpDupaPornire()
		if LUCRARI.anulareWg():
			return False, ""
		_STARE["ip"] = ip
		if ip:
			mesaj = "%s %s" % (mesaj, textIp(ip))
	jurnal("VPN pornit din nou de om")
	return True, mesaj


# ---------------------------------------------------------------- speed test

_VITEZA_CURL = re.compile(r"(\d{3}) (\d+) ([\d.]+) ([\d.]+)")


def _vitezaCurl(adresa, netns):
	"""{"mbit", "ms", "mb"} downloading from `adresa` at most TIMP_VITEZA_S (curl; from NETNS in navigator mode)."""
	argv = ([PROGRAM_IP, "netns", "exec", NETNS] if netns else []) + [PROGRAM_CURL, "-sS", "-o", "/dev/null", "-m",
		str(TIMP_VITEZA_S), "-A", UA, "-w", "\n%{http_code} %{size_download} %{speed_download} %{time_connect}\n", adresa]
	cod, text = _ruleaza(argv, TIMP_VITEZA_S + 10)
	gasite = _VITEZA_CURL.findall(text or "")
	# 28 = time finished: it is the usual way of stopping on fast links, received bytes are counted
	if cod not in (0, 28) or not gasite:
		jurnal("viteza de la %s: cod %s %s" % (adresa, cod, (text or "").strip()[-200:]))
		return None
	http, marime, viteza, conectare = gasite[-1]
	if http != "200" or int(marime) <= 0:
		jurnal("viteza de la %s: HTTP %s, %s octeti" % (adresa, http, marime))
		return None
	return {"mbit": round(float(viteza) * 8 / 1e6, 1), "ms": int(round(float(conectare) * 1000)),
		"mb": round(int(marime) / 1e6, 1)}


def _vitezaPython(adresa):
	"""Like _speedCurl, without curl (base namespace)."""
	try:
		from urllib.request import Request, urlopen
	except ImportError:
		return None
	try:
		inceput = time.time()
		r = urlopen(Request(adresa, headers={"User-Agent": UA}), timeout=TIMP_IP_S)
		conectare = time.time() - inceput
		if getattr(r, "status", 200) != 200:
			return None
		primit, start = 0, time.time()
		while time.time() - start < TIMP_VITEZA_S:
			bucata = r.read(65536)
			if not bucata:
				break
			primit += len(bucata)
		durata = max(time.time() - start, 0.001)
	except Exception as eroare:
		jurnal("viteza de la %s: %s" % (adresa, eroare))
		return None
	if primit <= 0:
		return None
	return {"mbit": round(primit * 8 / durata / 1e6, 1), "ms": int(round(conectare * 1000)), "mb": round(primit / 1e6, 1)}


def testViteza():
	"""Speed test (on the job thread): via VPN when started and connected, otherwise direct. (success, message)."""
	s = setari()
	plan = _citestePlan()
	sus = _citesteJson(CALE_SUS) or {}
	pornit = bool(s["pornit"] and vpnViu())
	netns = pornit and bool(sus.get("netns") or plan.get("mod") == "navigator")
	if not pornit:
		cum = "fara"
	elif plan.get("mod") == "ales":
		cum = "direct"
	else:
		cum = "vpn"
	rez = None
	for adresa in SERVICII_VITEZA:
		if netns or _executabil(PROGRAM_CURL):
			rez = _vitezaCurl(adresa, netns)
		else:
			rez = _vitezaPython(adresa)
		if rez:
			break
	if not rez:
		return False, _("Testul de viteză nu a mers. Verifică legătura la internet.")
	p = profil(s["profil"]) if pornit else None
	rez.update(cum=cum, cand=int(time.time()), server=p["titlu"] if p else "")
	_STARE["viteza"] = rez
	jurnal("viteza: %s Mbit/s, %s ms (%s)" % (rez["mbit"], rez["ms"], cum))
	return True, textViteza(rez)


def pornesteVpn():
	numar = LUCRARI.porneste(LUCRARE_PORNESTE, _jobPorneste)
	if numar is not None:
		from Components import HdsVpnProgram
		HdsVpnProgram.manual()
	return numar


def pornesteRepornirea():
	return LUCRARI.porneste(LUCRARE_REPORNESTE_ACUM, _jobRepornesteAcum)


def pornesteViteza():
	return LUCRARI.porneste(LUCRARE_VITEZA, testViteza)


def pornesteDns():
	return LUCRARI.porneste(LUCRARE_DNS, testDns)


def opresteVpn():
	numar = LUCRARI.cereOprireWg()
	if numar is None:
		numar = LUCRARI.porneste(LUCRARE_OPRESTE, _jobOpreste)
	if numar is not None:
		from Components import HdsVpnProgram
		HdsVpnProgram.manual()
	return numar


def pornesteStick():
	return LUCRARI.porneste(LUCRARE_STICK, adaugaDePeStick)


def pornesteIp():
	return LUCRARI.porneste(LUCRARE_IP, verificaIp)


def pornesteInstalarea(fel):
	return LUCRARI.porneste(LUCRARE_INSTALEAZA, instaleaza, fel)


def schimba(**schimbari):
	"""Change settings from the screen or page: (success, message, restart job number or None). With
	VPN started, a change of server, mode, total shutdown or addresses restarts it."""
	s = setari()
	if "program_ora" in schimbari and not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", str(schimbari["program_ora"])):
		return False, _("Scrie ora în forma 03:00."), None
	if "program_minute" in schimbari:
		try:
			minute = int(schimbari["program_minute"])
			if not 1 <= minute <= 1440:
				raise ValueError()
		except (ValueError, TypeError):
			return False, _("Alege între 1 și 1440 de minute."), None
		schimbari["program_minute"] = minute
	if "program" in schimbari:
		schimbari["program"] = bool(schimbari["program"])
	if "masoara" in schimbari:
		if len(schimbari) != 1:
			return False, _("Choose one VPN action at a time."), None
		numar = LUCRARI.porneste("servere", _masoaraServere)
		if numar is None:
			return False, _("Wait for the current VPN task to finish."), None
		return True, _("Measuring VPN servers in the background..."), numar
	if "favorit_curent" in schimbari:
		p = profil(s["profil"])
		if p is None:
			return False, _("Choose a server first."), None
		favorite = list(s["favorite"])
		if schimbari.pop("favorit_curent"):
			if p["id"] not in favorite:
				favorite.append(p["id"])
		elif p["id"] in favorite:
			favorite.remove(p["id"])
		schimbari["favorite"] = favorite[:MAX_MEMBRI]
	if "furnizor" in schimbari and not grupCunoscut(schimbari["furnizor"]):
		return False, _("Furnizorul nu este cunoscut."), None
	if "mod" in schimbari and schimbari["mod"] not in MODURI:
		return False, _("Alege ce trece prin VPN."), None
	if "profil" in schimbari:
		p = profil(schimbari["profil"])
		grup = schimbari.get("furnizor", s["furnizor"])
		if schimbari["profil"] and (p is None or p.get("grup") != grup):
			return False, _("Serverul nu este al acestui furnizor."), None
	if "adrese" in schimbari:
		schimbari["adrese"] = [a for a in schimbari["adrese"] if adresaBuna(a)][:MAX_ADRESE]
	if s["pornit"] and s["pastreaza_tunel"] and set(schimbari) == {"profil"} and schimbari["profil"] != s["profil"]:
		numar = LUCRARI.porneste("servere", _schimbaEndpointWg, s["profil"], schimbari["profil"])
		if numar is None:
			return False, _("Wait for the current VPN task to finish."), None
		return numar is not None, _("Checking the new WireGuard endpoint; the current tunnel is kept."), numar
	for k in ("oprire_totala", "la_pornire", "iptv", "iconita_bara", "recomandate", "pastreaza_tunel", "dns_tunel",
			"fixeaza_gazde"):
		if k in schimbari:
			schimbari[k] = bool(schimbari[k])
	if s["pornit"] and "furnizor" in schimbari and schimbari["furnizor"] != s["furnizor"]:
		return False, _("Oprește întâi VPN-ul, apoi schimbă furnizorul."), None
	if "furnizor" in schimbari and schimbari["furnizor"] != s["furnizor"] and "profil" not in schimbari:
		schimbari["profil"] = ""
	nou = salveazaSetari(**schimbari)
	# dns_tunel: rules and resolv.conf are set at tunnel startup, so a change with VPN running restarts it
	cheie = ("profil", "mod", "oprire_totala", "adrese", "iptv", "dns_tunel", "fixeaza_gazde")
	if nou["pornit"] and any(nou[k] != s[k] for k in cheie if k in schimbari):
		numar = LUCRARI.porneste(LUCRARE_REPORNESTE, _jobReporneste)
		if numar is None:
			return True, _("Setarea este salvată; se aplică la următoarea pornire a VPN-ului."), None
		return True, _("Setarea este salvată; VPN-ul pornește din nou."), numar
	return True, _("Setarea este salvată."), None


def _schimbaEndpointWg(vechi_id, nou_id):
	"""Endpoint roaming for one compatible WireGuard peer, with an explicit rollback."""
	with _LACAT_RETEA:
		s = setari()
		plan = _citestePlan()
		vechi, nou = profil(vechi_id), profil(nou_id)
		refuz = _("These servers need a new tunnel. The current connection is kept. Turn off Keep the WireGuard tunnel to connect normally.")
		if not s["pornit"] or s["profil"] != vechi_id or not vechi or not nou or vechi["fel"] != "wireguard" or nou["fel"] != "wireguard" or plan.get("profil") != vechi_id or _STARE.get("legatura") != "CONNECTED":
			return False, refuz
		a, b = analizeazaWg(textProfil(vechi)), analizeazaWg(textProfil(nou))
		if not a["ok"] or not b["ok"] or len(a["peers"]) != 1 or len(b["peers"]) != 1:
			return False, refuz
		if any(a.get(k) != b.get(k) for k in ("adrese", "dns", "mtu", "plin")) or cheiePrivataWg(textProfil(vechi)) != cheiePrivataWg(textProfil(nou)):
			return False, refuz
		pa, pb = a["peers"][0], b["peers"][0]
		if {k:v for k,v in pa.items() if k != "endpoint"} != {k:v for k,v in pb.items() if k != "endpoint"}:
			return False, refuz
		servere, _rele = _rezolvaServere(nou)
		if not servere:
			return False, _("The new server address could not be found. The current connection is kept.")
		ip, port, _protocol = servere[0]
		pre = [PROGRAM_IP, "netns", "exec", NETNS] if plan["mod"] == "navigator" else []
		def wg(*args):
			return _ruleaza(pre + [PROGRAM_WG] + list(args), 3)
		cod, endpoints = wg("show", INTERFATA_WG, "endpoints")
		endpoints = [r.split() for r in endpoints.splitlines()]
		old = next((r[1] for r in endpoints if len(r) == 2 and r[0] == pa["cheie"]), "")
		if cod or not re.fullmatch(r"[0-9.]+:[0-9]{1,5}", old):
			return False, refuz
		def primit():
			cod, text = wg("show", INTERFATA_WG, "transfer")
			for r in text.splitlines():
				p = r.split()
				if cod == 0 and len(p) == 3 and p[0] == pa["cheie"] and p[1].isdigit():
					return int(p[1])
			return None
		inainte = primit()
		if inainte is None:
			return False, refuz
		ruta_noua = plan["mod"] == "tot" and ip not in plan.get("servere", [])
		if ruta_noua and _ip("-4", "rule", "add", "to", ip+"/32", "lookup", "main", "priority", PRIO_SERVER)[0]:
			return False, _("The new server route could not be prepared. The current connection is kept.")
		def scoate_ruta():
			if ruta_noua:
				_ip("-4", "rule", "del", "to", ip+"/32", "lookup", "main", "priority", PRIO_SERVER)
		cod, _text = wg("set", INTERFATA_WG, "peer", pa["cheie"], "endpoint", "%s:%s" % (ip,port))
		if cod:
			scoate_ruta()
			return False, _("The new endpoint was refused. The current connection is kept.")
		try:
			_initiazaWg(b, plan["mod"] == "navigator")
			limita = time.monotonic() + 8
			while time.monotonic() < limita:
				rx = primit()
				if rx is not None and rx > inainte:
					nou_plan = dict(plan, profil=nou_id, servere=[ip], cand=int(time.time()))
					_scrieAtomic(CALE_PLAN, json.dumps(nou_plan), 0o600)
					salveazaSetari(profil=nou_id)
					if plan["mod"] == "tot":
						for vechi_ip in plan.get("servere", []):
							if vechi_ip != ip:
								_ip("-4", "rule", "del", "to", vechi_ip+"/32", "lookup", "main", "priority", PRIO_SERVER)
					_STARE.update(ip=None, viteza=None)
					return True, _("WireGuard endpoint changed without removing the tunnel.")
				time.sleep(0.25)
		finally:
			if setari()["profil"] == vechi_id:
				ret, _text = wg("set", INTERFATA_WG, "peer", pa["cheie"], "endpoint", old)
				if ret:
					_STARE["eroare"] = _("The previous WireGuard endpoint could not be restored. Restart the VPN.")
				else:
					scoate_ruta()
				_scrieAtomic(CALE_PLAN, json.dumps(plan), 0o600)
		return False, _STARE.get("eroare") or _("The new endpoint did not reply. The previous endpoint was restored.")


def _masoaraServere():
	from Components import HdsVpnSelectie as S
	s = setari()
	p = profil(s["profil"]) or {}
	n = S.masoara(__import__(__name__, fromlist=["stare"]), profiluriGrup(s["furnizor"]), p.get("tara", ""))
	return True, _("VPN server measurements updated: %d ping replies. Unavailable values remain blank.") % n


def selectieServere(lista, s):
	try:
		from Components import HdsVpnSelectie as S
		date, cand = S.citeste()
		lista = S.ordoneaza(lista, s["favorite"], s["recomandate"], date)
	except ImportError:
		date, cand = {}, 0
	rez = []
	for p in lista:
		d = date.get(p["id"], {})
		eticheta = p["titlu"]
		if p["id"] in s["favorite"]:
			eticheta = "* " + eticheta
		mesuri = []
		if d.get("ms") is not None:
			mesuri.append("%g ms" % d["ms"])
		if d.get("load") is not None:
			mesuri.append(_("Load: %d%%") % d["load"])
		if mesuri:
			eticheta += " (" + ", ".join(mesuri) + ")"
		rez.append(dict(p, eticheta=eticheta, favorit=p["id"] in s["favorite"], masurare=dict(d), masurat=cand))
	return rez


# ---------------------------------------------------------------- program installation (extension feed)

def bazaImaginii():
	for rand in (_citeste(CALE_MODEL, 4096) or "").splitlines():
		if rand.startswith("version="):
			v = rand.split("=", 1)[1].strip()
			if re.match(r"^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\Z", v):
				return v
	return ""


def canalSiArhitecturi():
	"""(channel, base, architectures) according to the update feed on the receiver (probe or public); without it: public, base
	from /etc/hdsatelit-model, image architectures. Base is always the written one (0.7.9, UNF9): extension packages
	(kernel-module-tun-<kernel>) are those of the written image kernel, not of the unique feed in addresses."""
	canal, baza, arh = "public", "", []
	try:
		from Components import HdsActualizari as HA
	except ImportError:
		HA = None
	if HA is not None:
		try:
			c, surse, b = HA.canalul()
			if c:
				canal = "proba" if c.startswith("proba") else "public"
				baza = bazaImaginii() or b
				arh = [x[2] for x in surse if x[2] not in arh]
		except Exception as eroare:
			jurnal("canalul feedului: %r" % (eroare,))
	baza = baza or bazaImaginii()
	return canal, baza, arh or list(ARHITECTURI_EXTENSII)


def textConfExtensii(canal, baza, arhitecturi):
	r = ["# HD Satelit: feedul de extensii al imaginii %s (programele VPN si altele care nu sunt in imagine)." % baza,
		"# Scris de Setari > Retea & Internet > VPN. Nu e feedul actualizarilor."]
	for a in arhitecturi:
		if re.match(r"^[a-z0-9][a-z0-9_\-]{0,63}\Z", a):
			r.append("src/gz %s%s %s/%s/%s/%s" % (PREFIX_SURSA_EXTENSII, a, ADRESA_EXTENSII, canal, baza, a))
	return "\n".join(r) + "\n"


# Sources written by textConfExtensii; their lists are placed by opkg update in the lists folder (lists_dir), with the source name.
PREFIX_SURSA_EXTENSII = "hdsatelit-extensii-"
DOSAR_LISTE_OPKG = "/var/lib/opkg/lists"
_SURSA_EXTENSII = re.compile(r"^src(?:/gz)?\s+(" + re.escape(PREFIX_SURSA_EXTENSII) + r"[a-z0-9][a-z0-9_\-]{0,63})\s")


def _dosarListe():
	"""lists_dir from opkg configuration (path on receiver), otherwise the usual place."""
	try:
		from Components import HdsPachete as P
		return P.citeste_configurarea(RADACINA or "/").lists_dir or DOSAR_LISTE_OPKG
	except Exception:
		return DOSAR_LISTE_OPKG


def surseConfExtensii():
	"""Source names from /etc/opkg/hdsatelit-extensii.conf (only those written by us)."""
	randuri = (_citeste(CALE_CONF_EXTENSII) or "").splitlines()
	return [m.group(1) for m in (_SURSA_EXTENSII.match(r.strip()) for r in randuri) if m]


def stergeConfExtensii():
	"""Removes the extension feed from opkg sources: the file and its downloaded lists. Without it, a feed that does not
	have the programs (or does not respond) is no longer requested at every subsequent opkg update (Extensions, update
	search, support), as has happened since 0.6 on receivers that tried installation once (3 x 404 at every
	update). install() writes it again when needed. True if it was."""
	nume = surseConfExtensii()
	if not _sterge(CALE_CONF_EXTENSII):
		return False
	dosar = _dosarListe()
	for n in nume:
		for f in (n, n + ".sig"):
			_sterge("%s/%s" % (dosar.rstrip("/"), f))
	return True


def curataConfExtensiiRamas():
	"""At interface startup: the file left from a failed installation on an older image (until 0.7.7 it remained even
	after failure) is removed when none of its sources has a downloaded list, meaning the feed never responded. After a
	successful installation the lists exist, so the file remains. True if it removed it."""
	if not os.path.exists(_cale(CALE_CONF_EXTENSII)):
		return False
	dosar = _dosarListe().rstrip("/")
	if any(os.path.exists(_cale("%s/%s" % (dosar, n))) for n in surseConfExtensii()):
		return False
	if stergeConfExtensii():
		jurnal("feedul de extensii nu a raspuns niciodata: %s scos din sursele opkg" % CALE_CONF_EXTENSII)
		return True
	return False


def _ocupatOpkg():
	"""Another opkg is running now. Its lock is /run/opkg.lock (on some images /var/run/opkg.lock): read from /proc/locks
	with HdsActualizari.opkg_ocupat, without being taken; only where that does not load (PC tests), with lockf."""
	try:
		from Components import HdsExtensiiLucru as X
		if X.lucrareInCurs() or X.descarcareInCurs():
			return True
	except Exception:
		pass
	try:
		from Components import HdsActualizari as HA
		return bool(HA.opkg_ocupat(RADACINA or "/"))
	except Exception:
		pass
	return any(os.path.exists(_cale(c)) and _lacatViu(_cale(c)) for c in ("/run/opkg.lock", "/var/run/opkg.lock"))


def _lacatViu(cale):
	"""True if another program holds the opkg lock (lockf, like libopkg)."""
	try:
		import fcntl
	except ImportError:
		return False
	try:
		with open(cale, "ab") as f:
			fcntl.lockf(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
			fcntl.lockf(f.fileno(), fcntl.LOCK_UN)
		return False
	except (OSError, IOError):
		return True


def pregatesteFeedExtensii(canal, baza, arh):
	"""Share the base image's opkg sources with extensions requiring VPN tools."""
	text = textConfExtensii(canal, baza, arh)
	if _citeste(CALE_CONF_EXTENSII) == text:
		return False
	_scrieAtomic(CALE_CONF_EXTENSII, text, 0o644)
	return True


def listePentruPanou():
	"""The external panel invokes opkg directly, outside the installer."""
	canal, baza, arh = canalSiArhitecturi()
	if not baza or _ocupatOpkg():
		return
	if not pregatesteFeedExtensii(canal, baza, arh):
		dosar = _dosarListe().rstrip("/")
		liste = [_cale(dosar + "/" + n) for n in surseConfExtensii()]
		try:
			if liste and all(0 <= time.time() - os.path.getmtime(f) < 3600 for f in liste):
				return
		except OSError:
			pass
	# Bound the wait for a direct installation. Never refresh unrelated feeds.
	from Components.HdsPachete import cu_lista
	cod, _text = cu_lista([PROGRAM_OPKG, "-f", CALE_CONF_EXTENSII, "update"], lambda a: _ruleaza(a, 15), RADACINA or "/")         # COR2412A
	if cod:
		jurnal("VPN panel: opkg update %s" % cod)
		curataConfExtensiiRamas()


def instaleaza(fel):
	"""Installs VPN programs from the base extension feed. (success, message)."""
	if fel not in FELURI and fel != "warp":
		return False, _("Felul VPN-ului nu este cunoscut.")
	poate, motiv = nucleuPoate(fel)
	if not poate:
		return False, motiv
	if not _executabil(PROGRAM_OPKG):
		return False, _("Instalarea pachetelor nu este disponibilă în această imagine.")
	canal, baza, arh = canalSiArhitecturi()
	if not baza:
		return False, _("Nu știu imaginea de bază a receptorului, deci nici feedul de extensii.")
	if _ocupatOpkg():
		return False, _("Altă instalare rulează acum. Așteaptă să se termine.")
	pregatesteFeedExtensii(canal, baza, arh)
	_MODULE_DISC.clear()
	nume = pachete(fel)
	try:
		fd = os.open(_cale(CALE_JURNAL_OPKG), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
		iesire = os.fdopen(fd, "wb")
	except OSError:
		iesire = None
	try:
		jurnal("opkg update, apoi opkg install %s" % " ".join(nume))
		cod, _t = _ruleaza([PROGRAM_OPKG] + _argumenteUpdate(RADACINA or "/"), TIMP_OPKG_UPDATE_S, iesire)
		if cod != 0:
			jurnal("opkg update: cod %s" % cod)
		from Components.HdsPachete import cu_lista
		cod, _t = cu_lista([PROGRAM_OPKG, "install", "--no-install-recommends"] + nume, lambda a: _ruleaza(a, TIMP_OPKG_INSTALL_S, iesire),
			RADACINA or "/")         # COR2412A
	finally:
		if iesire is not None:
			iesire.close()
	try:
		from Components import HdsExtensiiLucru as X
		X.catalogVechi()
	except Exception:
		pass
	# 0.7.9 (BLD8): packages downloaded by opkg reside in /var/cache/opkg, in RAM; deleted after installation.
	try:
		from Components import HdsCuratenie
		HdsCuratenie.golesteCacheOpkgDupa([PROGRAM_OPKG, "install"] + list(nume))
	except Exception:
		pass
	_MODULE_DISC.clear()
	if fel not in ("wireguard", "warp"):
		incarcaTun()
	elif not areWireguardInNucleu():
		_ruleaza([PROGRAM_MODPROBE, "wireguard"], 20)
	if cod == 0 and programe().get(fel):
		return True, _("Programele VPN sunt instalate.")
	# installation failed: the feed does not remain in opkg sources (otherwise every subsequent opkg update requests it again)
	if stergeConfExtensii():
		jurnal("instalarea a cazut: %s scos din sursele opkg" % CALE_CONF_EXTENSII)
	if fel in ("wireguard", "warp") and wireguardIndisponibil():
		# the feed does not have the kernel module for this receiver
		return False, _(TEXT_WG_INDISPONIBIL)
	if cod == -2:
		return False, _("Instalarea nu a terminat la timp. Verifică legătura la internet.")
	# opkg (wget -q) only says "wget returned 5" when the certificate fails; common help sees if the clock is to blame
	ceas = _mesajCeas((_citeste(CALE_JURNAL_OPKG, 262144) or "")[-4096:])
	if ceas:
		return False, ceas
	return False, _("Programele VPN nu s-au instalat. Feedul de extensii al imaginii %s nu le are încă sau nu răspunde.") % baza


# ---------------------------------------------------------------- receiver startup

def _asteaptaRuta(secunde=60):
	for _i in range(secunde):
		text = _citeste("/proc/net/route", 65536) or ""
		for rand in text.splitlines()[1:]:
			parti = rand.split()
			if len(parti) > 2 and parti[1] == "00000000":
				return True
		time.sleep(1)
	return False


def _jobLaPornire():
	"""Startup with the receiver. If it does not work due to the network (server not found, does not respond), VPN remains
	requested and the guard tries again (10, 30, 60 s, then every 5 minutes); if something is missing (chosen server,
	programs, account), VPN is no longer requested."""
	_asteaptaRuta()
	s = setari()
	p = profil(s["profil"])
	if p is None or p.get("grup") != s["furnizor"] or not programe().get(p["fel"]) or (
			p["fel"] == "openvpn" and p.get("cere_cont") and not areCont()):
		return _jobPorneste()
	reusit, mesaj = _pornesteAcum()
	if LUCRARI.anulareWg():
		return False, ""
	if not reusit:
		_STARE["eroare"] = mesaj
		if not _STARE.get("eroare_cont"):
			_pornestePaza()
		else:
			salveazaSetari(pornit=False)
			with _LACAT_RETEA:
				_opresteTot()
	return reusit, mesaj


def _pornesteFaraProgram():
	"""From mytest.py, at interface startup: tracks a running VPN (interface restart does not stop it), starts
	VPN if the user requested this at receiver startup, otherwise removes what remains."""
	global _ICONITA_BARA
	try:
		_migreazaNordvpn()
	except Exception as eroare:
		jurnal("WireGuard: NordVPN migration failed (%s)" % type(eroare).__name__)
	try:
		curataConfExtensiiRamas()
	except Exception as eroare:
		jurnal("feedul de extensii ramas: %r" % (eroare,))
	try:
		s = setari()
		_ICONITA_BARA = s["iconita_bara"]
		if vpnViu():
			_secreteDinCont()
			_pornestePaza()
			jurnal("VPN-ul mergea deja: il urmaresc")
			return
		# /etc/hosts is on disk (the plan in /var/run is not): after a receiver reboot the fixed address block would remain
		if blocHostsPus():
			scoateHosts()
		with _LACAT_RETEA:
			refaDns()
			if not _curataDnsPornire():
				_STARE["eroare"] = _("Nu pot elibera ruta temporară către DNS. Vezi jurnalul VPN.")
				_pornestePaza()
		if s["pornit"] and s["la_pornire"]:
			LUCRARI.porneste(LUCRARE_PORNESTE, _jobLaPornire)
			return
		if s["pornit"]:
			salveazaSetari(pornit=False)
		if _dnsRamas():
			_pornestePaza()
		if os.path.exists(_cale(CALE_PLAN)) or os.path.exists(_cale(CALE_RESOLV_INAINTE)):
			curataRetea()
			_sterge(CALE_PLAN)
	except Exception as eroare:
		jurnal("pornirea: %r" % (eroare,))


def porneste():
	_pornesteFaraProgram()
	from Components import HdsVpnProgram
	import sys
	HdsVpnProgram.instaleaza(sys.modules[__name__])


# ---------------------------------------------------------------- status and texts

# Icon in channel bar and tunnels of other plugins (03.12.2026, "logo vpn resta rosso", SF8008): an external WireGuard
# plugin raises its own tunnel (wg0, with wg-quick) and icon remained red, because it only looks at the image VPN.
# When image VPN is down, color comes from any tunnel that is not ours: a WireGuard interface (DEVTYPE from uevent)
# or tun/tap (OpenVPN and others), brought up and having received data from server. Only files from /sys, no commands
# (runs on interface thread, like the rest of stareBara), read at most once every TUNEL_STRAIN_S.
DOSAR_RETEA = "/sys/class/net"
TUNEL_STRAIN_S = 2.0
_INTERFETE_PROPRII = frozenset((INTERFATA_OPENVPN, INTERFATA_WG, INTERFATA_OC, INTERFATA_IPSEC, INTERFATA_PPP,
	INTERFATA_SS))
_TUNEL_STRAIN = [None, ""]


def _citesteSys(cale):
	try:
		with open(cale, "r") as f:
			return f.read(4096).strip()
	except (IOError, OSError):
		return ""


def _ruteImplicite():
	"""Interfaces handling internet traffic in the main routing table (/proc/net/route, file, no commands): 0.0.0.0/0
	or the 0.0.0.0/1 + 128.0.0.0/1 pair (redirect-gateway def1 for OpenVPN, wg-quick without its own table)."""
	rez = set()
	for rand in _citesteSys(_cale("/proc/net/route")).splitlines()[1:]:
		c = rand.split()
		if len(c) >= 8 and (c[1], c[7]) in (("00000000", "00000000"), ("00000000", "00000080"), ("00000080", "00000080")):
			rez.add(c[0])
	return rez


def tunelStrain():
	"""Name of the first VPN tunnel not belonging to the image (wg0 of a WireGuard plugin, tun0 of an OpenVPN started by another
	plugin), which is up (IFF_UP) and has received data (rx_bytes > 0); "" if none. Like our WireGuard
	(_citesteLegatura), an old handshake does not mean it is down: it is enough that the server has responded once, and a tunnel
	up to a server that never responded remains red. For tun/tap (OpenVPN and others), a program holding the device (carrier 1)
	and internet traffic through it (default route) is also required, so that a virtual network of another kind (a private
	network between devices) or a tunnel left without a program does not light up the icon."""
	dosar = _cale(DOSAR_RETEA)
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return ""
	rute = None
	for n in nume:
		if n in _INTERFETE_PROPRII or n.startswith("hdsvpn"):
			continue
		d = os.path.join(dosar, n)
		uevent = _citesteSys(os.path.join(d, "uevent")).split()
		wireguard = "DEVTYPE=wireguard" in uevent or "DEVTYPE=amneziawg" in uevent or (
			n.startswith(("wg", "awg")) and _citesteSys(os.path.join(d, "type")) == "65534")
		if not wireguard and not os.path.exists(os.path.join(d, "tun_flags")):
			continue
		try:
			urcata = int(_citesteSys(os.path.join(d, "flags")) or "0", 16) & 0x1
			primit = int(_citesteSys(os.path.join(d, "statistics", "rx_bytes")) or "0")
		except ValueError:
			continue
		if not urcata or primit <= 0:
			continue
		if not wireguard:
			if _citesteSys(os.path.join(d, "carrier")) != "1":
				continue
			if rute is None:
				rute = _ruteImplicite()
			if n not in rute:
				continue
		return n
	return ""


def stareBara():
	"""Cached status for the badge: no management socket or subprocess on the UI thread."""
	if not _ICONITA_BARA:
		return ""
	acum = time.monotonic()
	proaspat = 0 <= acum - _STARE.get("verificat", 0) < 30
	if proaspat and _STARE.get("legatura") == "CONNECTED":
		return "pornit"
	if proaspat and _STARE.get("legatura"):
		# Image VPN is running, but not (yet) connected: it determines the color.
		return "oprit"
	# Image VPN is not running: a tunnel from another plugin, up and alive, lights up the icon.
	if _TUNEL_STRAIN[0] is None or not 0 <= acum - _TUNEL_STRAIN[0] < TUNEL_STRAIN_S:
		try:
			_TUNEL_STRAIN[:] = [acum, tunelStrain()]
		except Exception:
			_TUNEL_STRAIN[:] = [acum, ""]
	return "pornit" if _TUNEL_STRAIN[1] else "oprit"


def furnizoriVizibili(s=None):
	"""Groups shown on the screen and page: those with at least one type that can run on this receiver's kernel (and the one currently
	chosen, whatever it may be)."""
	s = s or setari()
	return [f for f in furnizori() if f == s["furnizor"] or any(felPosibil(x) for x in (("warp",) if f == "warp" else feluriGrup(f)))]


def feluriAdauga():
	"""Types that can be entered manually (Add VPN, Enter data manually) on this receiver: [(type, text)]."""
	return [(f, textFel(f)) for f in ("ikev2", "openconnect", "l2tp", "shadowsocks") if felPosibil(f)]


def stare():
	"""Everything the screen and web page show, without secrets."""
	s = setari()
	lista = selectieServere(ordineServere(profiluriGrup(s["furnizor"])), s)
	p = profil(s["profil"])
	if p is not None and p.get("grup") != s["furnizor"]:
		p = None
	fel = p["fel"] if p else felFurnizor(s["furnizor"])
	lucrare = LUCRARI.stare()
	sus = _citesteJson(CALE_SUS) or {}
	viu = vpnViu()
	plan = _citestePlan()
	preflight = _STARE.get("wg_preflight_eroare") or {}
	eroare_preflight = preflight.get("mesaj", "") if preflight.get("profil") == s["profil"] else ""
	if lucrare["lucreaza"] in (LUCRARE_PORNESTE, LUCRARE_REPORNESTE, LUCRARE_REPORNESTE_ACUM):
		legatura = "se_conecteaza"
	elif eroare_preflight:
		legatura = "eroare"
	elif not viu and not s["pornit"]:
		legatura = "oprit"
	elif viu and _STARE["legatura"] == "CONNECTED":
		legatura = "conectat"
	elif s["pornit"] and (plan.get("oprire_totala") or plan.get("mod") == "navigator"):
		legatura = "blocat"
	elif viu:
		legatura = "eroare" if _STARE["eroare"] else "se_conecteaza"
	else:
		legatura = "eroare" if _STARE["eroare"] else "oprit"
	cap, motiv_cap = capabil(fel)
	lipsa = campuriLipsa(p) if p else []
	campuri = (["nume", "parola"] if fel == "openvpn" else list(p.get("campuri") or [])) if p else (
		["nume", "parola"] if fel == "openvpn" else [])
	moduri = moduriPosibile(fel)
	mod = modEfectiv(s)
	return {
		"furnizor": s["furnizor"], "fel": fel, "mod": mod if mod in moduri else moduri[0],
		"oprire_totala": s["oprire_totala"], "la_pornire": s["la_pornire"], "pornit": s["pornit"], "iptv": s["iptv"],
		"program": s["program"], "program_ora": s["program_ora"], "program_minute": s["program_minute"],
		"adrese": list(s["adrese"]), "iconita_bara": s["iconita_bara"],
		"recomandate": s["recomandate"], "favorit_curent": bool(p and p["id"] in s["favorite"]), "pastreaza_tunel": s["pastreaza_tunel"],
		"profil": ({"id": p["id"], "titlu": p["titlu"], "fel": p["fel"], "gazde": list(p.get("gazde") or []),
			"plin": p.get("plin", True), "cere_cont": bool(p.get("cere_cont")), "tara": p.get("tara") or "",
			"nume_tara": numeTara(p.get("tara"))} if p else None),
		"profiluri": [{k: x.get(k) for k in ("id", "titlu", "tara", "eticheta", "favorit", "masurare", "masurat")} for x in lista],
		"tari": tariServere(lista),
		"viteza": dict(_STARE["viteza"]) if _STARE.get("viteza") else None,
		"dns_tunel": s["dns_tunel"],
		"fixeaza_gazde": s["fixeaza_gazde"],
		"refuzuri": [dict(x) for x in _STARE.get("refuzuri") or []],
		"fixate": sorted((_FIXATE.get("perechi") or {}).keys()),
		"dns": dict(_STARE["dns"]) if _STARE.get("dns") else None,
		"dns_propune": bool(_STARE.get("dns") and _STARE["dns"].get("propune") and not s["dns_tunel"]),
		"nr_profiluri": len(lista),
		"cont": areCont() if fel == "openvpn" else bool(p) and not any(c in lipsa for c in ("nume", "parola")),
		"campuri": campuri,
		"date_acces": contSalvat() if fel == "openvpn" else (secreteProfil(p) if p else {}),
		"configurare_text": (ascunde(textProfil(p)) if fel == "wireguard" else textProfil(p)) if p else "",
		"campuri_lipsa": lipsa,
		"programe": programe(),
		"lipsesc": cap == "instaleaza",
		"indisponibil": cap == "nu",
		"text_indisponibil": motiv_cap if cap == "nu" else "",
		"wg_indisponibil": fel == "wireguard" and cap == "nu",
		"furnizori": furnizoriVizibili(s),
		"moduri": moduri,
		"feluri_adauga": feluriAdauga(),
		"pin_propus": (_STARE.get("pin_propus") or "") if fel == "openconnect" else "",
		"legatura": legatura,
		"poate_opri": bool(_STARE.get("wg_tentativa") and lucrare["lucreaza"] in
			(LUCRARE_PORNESTE, LUCRARE_REPORNESTE, LUCRARE_REPORNESTE_ACUM)),
		"eroare": (eroare_preflight or _STARE["eroare"]) if legatura in ("eroare", "oprit", "blocat") else "",
		"ip": dict(_STARE["ip"]) if (_STARE["ip"] and legatura == "conectat") else None,
		"interfata": sus.get("dev", ""),
		"retele": list(sus.get("retele") or []),
		"netns": bool(sus.get("netns")),
		"lucrare": lucrare,
	}


def textFel(fel):
	"""VPN type name (proper names, the same in all languages)."""
	return {"openvpn": "OpenVPN", "wireguard": "WireGuard", "amneziawg": "AmneziaWG", "ikev2": "IKEv2/IPsec",
		"openconnect": "OpenConnect (Cisco AnyConnect, GlobalProtect, Fortinet)", "shadowsocks": "Shadowsocks",
		"l2tp": "L2TP/IPsec"}.get(fel, fel)


def textFurnizor(f):
	x = _GRUPURI_ADAUGATE.get(f)
	if isinstance(x, dict):
		return x["text"]
	return {"hma": _("HMA (HideMyAss), fișiere OpenVPN"), "nordvpn": _("NordVPN, fișiere OpenVPN"),
		"surfshark": _("Surfshark, fișiere OpenVPN"), "protonvpn": _("Proton VPN, fișiere OpenVPN"),
		"openvpn": _("OpenVPN, fișier propriu"), "wireguard": _("WireGuard, fișier propriu"),
		"amneziawg": _("AmneziaWG, own configuration file"),
		"warp": "Cloudflare WARP",
		"pia": _("PIA, fișiere OpenVPN"), "mullvad": _("Mullvad, WireGuard"),
		"ikev2": _("IKEv2/IPsec, server propriu"), "openconnect": _("OpenConnect (Cisco AnyConnect și altele)"),
		"shadowsocks": _("Shadowsocks, adresa ss://"), "l2tp": _("L2TP/IPsec, server propriu")}.get(f, f)


def textCont(f):
	"""Username and password label, by provider."""
	if f == "hma":
		return _("Intră cu numele și parola HMA")
	if f in FURNIZORI_SERVICIU:
		return _("Numele și parola de serviciu")
	return _("Numele și parola contului")


def textExplicatieCont(f):
	if f == "hma":
		return _("Numele și parola contului HMA. Datele se văd și după salvare. Se scriu mai ușor din telefon, "
			"în interfața web.")
	if f in FURNIZORI_SERVICIU:
		return _("Datele de serviciu pentru configurarea manuală (nu emailul și parola contului); le găsești în contul "
			"furnizorului. Datele se văd și după salvare. Se scriu mai ușor din telefon, în interfața web.")
	return _("Ale contului la furnizor (la HMA, cele ale contului HMA). Datele se văd și după salvare. Se scriu "
		"mai ușor din telefon, în interfața web.")


def textMod(mod):
	return {"navigator": _("Numai navigatorul și HbbTV"), "tot": _("Tot traficul, în afară de rețeaua din casă"),
		"ales": _("Numai IPTV și adresele alese")}.get(mod, mod)


def textModNavigator():
	# on conditional: the choice is visible even with the VPN off, when nothing passes through it; fits on 3 lines on the screen.
	return _("Cu VPN-ul pornit, numai navigatorul și HbbTV trec prin VPN; restul receptorului merge direct. Navigatorul "
		"nu vede atunci rețeaua din casă și, dacă VPN-ul cade, nu iese pe internet până revine. Un navigator deschis "
		"înainte trece prin VPN după ce îl redeschizi.")


def textExplicatieMod(s):
	"""Explanation of the "What passes through VPN" choice (screen and web page)."""
	if s["mod"] == "navigator":
		return textModNavigator()
	if s["mod"] == "ales":
		text = _("Numai sursele IPTV din liste și adresele scrise în interfața web trec prin VPN (adrese scrise: %d). "
			"DNS-ul rămâne cel de acasă. HbbTV și navigatorul nu trec prin VPN în acest mod.") % len(s["adrese"])
		if s.get("dns_tunel"):
			text += " " + _("Cu Folosește DNS-ul tunelului, DNS-ul trece și el prin VPN.")
		return text
	return _("Tot ce iese din receptor în internet (HbbTV, IPTV, navigatorul, descărcările) trece prin VPN. Rețeaua din "
		"casă (interfața web, SSH, telefoanele) rămâne directă.")


def textLegatura(s):
	return {"oprit": _("Oprit"), "se_conecteaza": _("Se conectează..."), "conectat": _("Conectat"),
		"blocat": _("Fără legătură: navigatorul nu iese pe internet până revine VPN-ul") if s["mod"] == "navigator" else
			_("Fără legătură: internetul este oprit până revine VPN-ul"),
		"eroare": _("Nu s-a conectat")}.get(s["legatura"], "")


def textIp(ip):
	if not ip:
		return ""
	loc = ", ".join(x for x in (ip.get("oras"), ip.get("tara")) if x)
	return _("Adresa văzută pe internet: %s") % ip["ip"] + (" (%s)" % loc if loc else "")


def textViteza(v, scurt=False):
	"""Speed test result: download speed, latency, and routing path."""
	if not v:
		return ""
	viteza = "%.1f Mbit/s" % v["mbit"]
	if scurt:
		return viteza
	cum = {"vpn": _("prin VPN, serverul %s") % v.get("server", "") if v.get("server") else _("prin VPN"),
		"direct": _("direct, nu prin VPN: prin VPN trec numai adresele alese"),
		"fara": _("fără VPN")}.get(v.get("cum"), "")
	text = _("Viteza de descărcare: %s, timpul de răspuns: %d ms") % (viteza, v["ms"])
	return "%s (%s)" % (text, cum) if cum else text


def textDns(d, scurt=False):
	"""DNS test result (testDns): brief for the screen row, otherwise servers with their interface, how many names
	were found, and what to do."""
	if not d:
		return ""
	if scurt:
		return {"tunel": _("prin tunel"), "afara": _("în afara tunelului"), "blocat": _("blocat de VPN"),
			"necunoscut": _("neclar"), "fara_vpn": _("VPN oprit"), "fara_dns": _("fără server DNS")}.get(d["stare"], "")
	servere = ", ".join("%s (%s)" % (x["ip"], x["dev"]) if x.get("dev") else x["ip"] for x in d.get("servere") or [])
	text = {"tunel": _("DNS prin tunel: %s."),
		"afara": _("DNS în afara tunelului: %s. Cererile DNS ocolesc VPN-ul și se văd la furnizorul de internet."),
		"blocat": _("DNS blocat (%s): nimic nu iese pe lângă tunel, dar numele nu se găsesc până revine VPN-ul."),
		"necunoscut": _("Nu se vede pe unde pleacă DNS-ul spre %s."),
		"fara_vpn": _("VPN-ul este oprit: DNS-ul merge direct, prin %s."),
		}.get(d["stare"])
	r = [text % servere if text else _("Receptorul nu are niciun server DNS în /etc/resolv.conf.")]
	intrebate = [x for x in d.get("servere") or [] if x.get("prin") != "blocat"]
	if intrebate:
		gasite = max(x.get("nume", 0) for x in intrebate)
		r.append(_("Nume găsite: %d din %d.") % (gasite, d.get("total", len(NUME_PROBA_DNS))) if gasite else
			_("Serverul DNS nu a răspuns."))
	if d.get("netns"):
		r.append(_("Testul e pentru navigator și HbbTV; restul receptorului folosește DNS-ul de acasă."))
	if d["stare"] == "afara" and d.get("propune"):
		r.append(_("Alege Da la Folosește DNS-ul tunelului ca DNS-ul să treacă prin VPN."))
	elif d["stare"] == "afara" and d.get("dns_tunel") and d.get("retele"):
		r.append(_("Fișierul WireGuard nu are un server DNS în rețelele care trec prin tunel."))
	elif d["stare"] == "afara" and d.get("dns_tunel") and d.get("pornit"):
		r.append(_("Repornește VPN-ul și fă testul din nou."))
	return " ".join(r)


def textExplicatieDnsTunel():
	return _("Da: cât VPN-ul e pornit, cererile DNS merg prin tunel, la serverul DNS din configurarea lui, și în modul cu "
		"adresele alese. La oprire revine DNS-ul de acasă. Nu: ca până acum.")


def textExplicatieFixeaza():
	return _("Da: numele scrise la Alte adrese rămân pe adresele trecute prin VPN (receptorul le fixează și le "
		"reîmprospătează la 2 minute), ca să nu iasă pe lângă VPN când serverul își schimbă adresa. Nu: ca până acum.")


def textExplicatieTestDns():
	return _("Arată dacă cererile DNS pleacă prin tunelul VPN sau îl ocolesc spre DNS-ul furnizorului de internet.")


def textDetalii(s):
	"""Rows below the main status: server, what passes through VPN, address seen on the internet, or reason for an error."""
	r = []
	if s["profil"]:
		r.append(_("Serverul: %s") % s["profil"]["titlu"])
	else:
		r.append(_("Serverul: niciunul ales"))
	# with VPN off, "Through VPN" is not written: nothing passes through it (the choice is only visible in its own row).
	if s["legatura"] == "oprit":
		pass
	elif s["retele"]:
		r.append(_("Prin VPN: numai rețelele din fișier (%s)") % ", ".join(s["retele"][:3]))
	else:
		r.append(_("Prin VPN: %s") % textMod(s["mod"]))
	if s["ip"]:
		r.append(textIp(s["ip"]))
	if s["eroare"]:
		r.append(s["eroare"])
	return r


def textLucrare(nume):
	return {
		LUCRARE_PORNESTE: _("Se pornește VPN-ul..."),
		LUCRARE_OPRESTE: _("Se oprește VPN-ul..."),
		LUCRARE_STICK: _("Se citesc fișierele de pe stick..."),
		LUCRARE_IP: _("Se află adresa văzută pe internet..."),
		LUCRARE_INSTALEAZA: _("Se instalează programele VPN (câteva minute)..."),
		LUCRARE_REPORNESTE: _("VPN-ul pornește din nou cu setarea nouă..."),
		LUCRARE_REPORNESTE_ACUM: _("VPN-ul pornește din nou..."),
		LUCRARE_VITEZA: _("Se măsoară viteza (cel mult 10 secunde)..."),
		LUCRARE_DNS: _("Se testează DNS-ul..."),
	}.get(nume, _("Se lucrează..."))


def textProgrameLipsa(fel):
	if fel == "amneziawg":
		return _("AmneziaWG requires amneziawg-go and amneziawg-tools from the image extension feed.")
	if fel == "openconnect":
		return _("Lipsește programul OpenConnect. Se instalează din feedul de extensii HD Satelit.")
	if fel == "ikev2":
		return _("Lipsește programul strongSwan (IKEv2). Se instalează din feedul de extensii HD Satelit.")
	if fel == "shadowsocks":
		return _("Lipsesc programele Shadowsocks (ss-local și hev-socks5-tunnel). Se instalează din feedul de "
			"extensii HD Satelit.")
	if fel == "l2tp":
		return _("Lipsesc programele L2TP (xl2tpd, pppd și strongSwan). Se instalează din feedul de extensii HD "
			"Satelit.")
	if fel == "wireguard":
		return _("Lipsește programul WireGuard (wireguard-tools). Se instalează din feedul de extensii HD Satelit.")
	return _("Lipsește programul OpenVPN (openvpn și tun.ko). Se instalează din feedul de extensii HD Satelit.")


def textCumIeiFisierele(furnizor):
	if furnizor == "warp":
		return _("Create a WARP profile on this receiver, or import an existing WARP WireGuard configuration.")
	if furnizor == "amneziawg":
		return _("Export an AmneziaWG configuration from your provider or server and import the .conf file here.")
	x = _GRUPURI_ADAUGATE.get(furnizor)
	if isinstance(x, dict) and x.get("cum"):
		return x["cum"]
	if furnizor == "pia":
		return _("PIA: scrii numele și parola la Alege furnizorul (fără fișiere) și alegi țara. Merg și fișierele "
			"OpenVPN de la PIA, pe stick în dosarul hdsatelit/vpn.")
	if furnizor == "mullvad":
		return _("Mullvad: scrii numărul contului la Alege furnizorul (fără fișiere) și alegi țara. Merge și fișierul "
			"WireGuard (.conf) din contul Mullvad, pe stick în dosarul hdsatelit/vpn.")
	if furnizor == "ikev2":
		return _("Furnizorul îți dă adresa serverului, numele și parola pentru IKEv2 (la NordVPN, Surfshark și Proton "
			"VPN sunt cele de serviciu). Alege Adaugă VPN, apoi Scriu datele de mână. Certificatul CA al furnizorului, "
			"dacă îl dă, și profilurile .sswan sau .mobileconfig pune-le pe stick în dosarul hdsatelit/vpn.")
	if furnizor == "openconnect":
		return _("Pentru Cisco AnyConnect, GlobalProtect, Pulse, Fortinet și celelalte: adresa serverului (https://...), "
			"numele și parola. Alege Adaugă VPN, apoi Scriu datele de mână, sau lipește adresa în interfața web.")
	if furnizor == "shadowsocks":
		return _("Adresa ss:// sau fișierul JSON de la furnizor: pune-l pe stick în dosarul hdsatelit/vpn sau lipește-l "
			"în interfața web, la Adaugă VPN.")
	if furnizor == "l2tp":
		return _("Adresa serverului, cheia comună (PSK), numele și parola. Alege Adaugă VPN, apoi Scriu datele de "
			"mână; merge și profilul .mobileconfig.")
	if furnizor == "hma":
		return _("HMA a oprit în 2023 configurarea manuală (routere, Linux): nu mai dă fișiere OpenVPN și nici parole "
			"pentru alte aparate, iar codul de activare merge numai în aplicațiile HMA (Windows, Mac, Android, iOS). Dacă "
			"HMA îți dă totuși fișierele, pune-le pe stick în dosarul hdsatelit/vpn sau trimite-le din telefon. "
			"Configurare oficială pentru routere, cu fișiere OpenVPN și date de serviciu, au NordVPN, Surfshark și "
			"Proton VPN.")
	if furnizor == "nordvpn":
		return _("În contul NordVPN: Set up NordVPN manually. Fișierele OpenVPN (câte unul pe server, sau arhiva "
			"ovpn.zip din ajutorul lor pentru Linux) pune-le pe stick în dosarul hdsatelit/vpn sau trimite-le din "
			"telefon. Numele și parola sunt cele de serviciu (Service credentials), nu emailul contului.")
	if furnizor == "surfshark":
		return _("În contul Surfshark: VPN, Manual setup, OpenVPN. Fișierele (fila Locations sau arhiva din ajutorul lor "
			"pentru Linux) pune-le pe stick în dosarul hdsatelit/vpn sau trimite-le din telefon. Numele și parola sunt "
			"cele din fila Credentials, nu emailul contului. Pentru WireGuard alege furnizorul WireGuard.")
	if furnizor == "protonvpn":
		return _("În contul Proton: Downloads, OpenVPN configuration files (câte unul pe server). Pune-le pe stick în "
			"dosarul hdsatelit/vpn sau trimite-le din telefon. Numele și parola sunt cele de OpenVPN din Account, nu "
			"cele de logare. Pentru WireGuard alege furnizorul WireGuard.")
	if furnizor == "wireguard":
		return _("Fișierul WireGuard (.conf) îl dă furnizorul tău sau serverul tău. Pune-l pe stick în dosarul "
			"hdsatelit/vpn sau trimite-l din telefon, din interfața web.")
	return _("Fișierul OpenVPN (.ovpn) îl dă furnizorul tău. Pune-l pe stick în dosarul hdsatelit/vpn (merge și "
		"arhiva .zip, cu certificatele alături) sau trimite-l din telefon, din interfața web.")


def main(argv):
	if len(argv) == 3 and argv[1] == "wireguard-proba":
		return probaWg(argv[2])
	if len(argv) >= 3 and argv[1] == "dns-intreaba":
		# DNS test in navigator mode: started with ip netns exec (_intrebaDnsNetns), queries from NETNS.
		servere = serverePeDns("".join("nameserver %s\n" % x for x in argv[2:5]))
		print(json.dumps(dict((x, intrebaDns(x)) for x in servere)))
		return 0
	if len(argv) >= 2 and argv[1] in ("openvpn-sus", "openvpn-jos"):
		try:
			return scriptOpenvpn(argv[1][8:], os.environ)
		except Exception as eroare:
			jurnal("scriptul %s: %r" % (argv[1], eroare))
			return 0
	if len(argv) >= 2 and argv[1] in ("openconnect-script", "ppp-sus", "ppp-jos"):
		try:
			if argv[1] == "openconnect-script":
				return scriptOpenconnect(os.environ)
			return scriptPpp(argv[1][4:], argv[2:], os.environ)
		except Exception as eroare:
			jurnal("scriptul %s: %r" % (argv[1], eroare))
			return 0
	print("folosire: %s openvpn-sus | openvpn-jos (pornit de openvpn)" % argv[0])
	return 2


def _argumenteUpdate(rad="/"):
	"""OPK1 (0.8.0): ['update'], or ['-f', <conf>, 'update'] when a dead foreign source is skipped (HdsSurseOpkg)"""
	try:
		try:
			from Components import HdsSurseOpkg
		except ImportError:
			import HdsSurseOpkg
		return HdsSurseOpkg.argumente_update(rad)
	except Exception as e:
		print("[HdsSurseOpkg] %r" % (e,))
		return ["update"]


if __name__ == "__main__":
	sys.exit(main(sys.argv))
