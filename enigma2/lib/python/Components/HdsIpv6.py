# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIpv6.py: "IPv6" setting (Settings > Network and Internet > IPv6, hds_ipv6 section from setup.xml; in web, IPv6 card
# from /network page, retea_web.py).
#
# IPv6 is OFF by default. The truth is the sign file /etc/hds-ipv6-pornit: exists = IPv6 on, missing = off; it does
# not exist by default. The image layer reads the same sign at system boot, before network and enigma2 (the
# hds-ipv6 script in rcS sets net.ipv6.conf.all and default.disable_ipv6; port /usr/bin/odhcp6c does not start
# the DHCPv6 client without the sign). Here:
# - the config.usage.hds_ipv6 setting follows the sign at startup; a change (TV, web) writes or deletes the sign
#   (safe write: .new file, then moved over) and applies on the spot:
#     off: odhcp6c client stopped (SIGTERM), if running, then disable_ipv6 = 1 on all and default: kernel removes
#             IPv6 addresses from all cards and does not put them on those that appear later (a USB Wi-Fi card);
#     on: disable_ipv6 = 0, then client started on started cards that do not have it, with ifup arguments: card
#             with "iface <card> inet6 dhcp" row in /etc/network/interfaces like busybox ifup (-Ntry -t120), others
#             like /etc/network/if-up.d/odhcp6c (-Nnone); -s /usr/sbin/odhcp6c-update when the script exists;
# - at interface startup (InitUsageConfig) the state is applied once: on an image without the layer above, the system
#   started IPv6 and the client before enigma2; on, only disable_ipv6 = 0 (clients are started by ifup, as before);
# - after the network starts again from Python (Components/Network.py: restartNetwork, activateInterface;
#   Components/HdsComutareRetea.py: ifup), off is applied again, because ifup starts the client (without gate on
#   an image without layer); on does nothing there (as before);
# - state(): the actual state (the sign, disable_ipv6, running clients, IPv6 addresses from /proc/net/if_inet6) and
#   the rows to show, for the screen (hdsStare attribute of the setting: Screens/Setup.py shows them above the help text
#   and re-reads them every few seconds) and for the web. IPv4 is not
# touched. The setting does not enter the settings copy (Components/HdsCopieSetari.SCOT): the sign is the receiver state.
#
# The file imports nothing from enigma2 on load: PC tests provide their own paths (PATHS) and program startup.

import os
import signal
import socket

CAI = {
	"semn": "/etc/hds-ipv6-pornit",
	"conf": "/proc/sys/net/ipv6/conf",
	"inet6": "/proc/net/if_inet6",
	"proc": "/proc",
	"interfaces": "/etc/network/interfaces",
	"sysfs": "/sys/class/net",
	"actualizare": "/usr/sbin/odhcp6c-update",
}
CLIENT = "odhcp6c"
# first row of the flag (only for manual reading)
MOTIV_SEMN = "pornit din setari"
IFF_UP = 0x1


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: texts are translated on display."""
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


T_OPRIT = N_("Oprit acum: plăcile de rețea nu au adrese IPv6, iar clientul IPv6 nu rulează.")
T_PORNIT = N_("Pornit acum.")
T_ADRESE = N_("Adrese IPv6: %s")
T_FARA_ADRESE = N_("Nicio adresă IPv6 încă.")
T_CLIENT = N_("Clientul IPv6 rulează pe: %s")
T_FARA_CLIENT = N_("Clientul IPv6 nu rulează.")
T_RAMAS_PORNIT = N_("Setarea e oprită, dar receptorul are încă IPv6. Se oprește de tot la următoarea pornire.")
T_RAMAS_OPRIT = N_("Setarea e pornită, dar IPv6 e încă oprit. Pornește de tot la următoarea pornire.")
T_NECITIT = N_("Starea IPv6 nu se poate citi pe acest receptor.")


def _jurnal(text):
	print("[HdsIpv6] %s" % text)


def _citeste(cale, maxim=65536):
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			return f.read(maxim)
	except (IOError, OSError):
		return None


# ---------------------------------------------------------------- the flag

def pornit():
	"""True if the flag exists (IPv6 enabled). Factory default: False."""
	return os.path.exists(CAI["semn"])


def scrieSemn(da):
	"""da=True: sets the flag (written first to .nou, then moved over); da=False: deletes it. True if successful."""
	semn = CAI["semn"]
	try:
		if da:
			if not os.path.exists(semn):
				nou = semn + ".nou"
				with open(nou, "w", encoding="utf-8") as f:
					f.write(MOTIV_SEMN + "\n")
					f.flush()
					os.fsync(f.fileno())
				os.replace(nou, semn)
		elif os.path.exists(semn):
			os.remove(semn)
		return True
	except (IOError, OSError) as eroare:
		_jurnal("nu pot schimba %s: %s" % (semn, eroare))
		return False


# ---------------------------------------------------------------- core

def disable():
	"""{"all": 0|1|None, "default": 0|1|None} from /proc/sys/net/ipv6/conf (None: cannot be read)."""
	rez = {}
	for c in ("all", "default"):
		t = _citeste(os.path.join(CAI["conf"], c, "disable_ipv6"), 16)
		rez[c] = int(t.strip()) if t is not None and t.strip() in ("0", "1") else None
	return rez


def scrieDisable(valoare):
	"""disable_ipv6 = value (0 or 1) for all and default. List of errors (empty if successful)."""
	erori = []
	for c in ("all", "default"):
		cale = os.path.join(CAI["conf"], c, "disable_ipv6")
		try:
			with open(cale, "w", encoding="ascii") as f:
				f.write("%d\n" % valoare)
		except (IOError, OSError) as eroare:
			erori.append("%s: %s" % (cale, eroare))
	for e in erori:
		_jurnal("nu pot scrie disable_ipv6: %s" % e)
	return erori


def adrese():
	"""[(interface, short address, "global"|"local"|"other")] from /proc/net/if_inet6, excluding lo."""
	t = _citeste(CAI["inet6"])
	rez = []
	for rand in (t or "").splitlines():
		c = rand.split()
		if len(c) < 6 or c[5] == "lo" or len(c[0]) != 32:
			continue
		grupe = [c[0][i:i + 4] for i in range(0, 32, 4)]
		try:
			scris = ":".join("%x" % int(g, 16) for g in grupe)
			scris = socket.inet_ntop(socket.AF_INET6, socket.inet_pton(socket.AF_INET6, scris))
		except (ValueError, OSError, AttributeError):
			pass
		domeniu = {"00": "globala", "20": "locala"}.get(c[3], "alta")
		rez.append((c[5], scris, domeniu))
	return rez


# ---------------------------------------------------------------- DHCPv6 client

def clienti():
	"""[(pid, interface)] for each odhcp6c process (process name; interface = last argument)."""
	rez = []
	try:
		intrari = os.listdir(CAI["proc"])
	except OSError:
		return rez
	for x in intrari:
		if not x.isdigit():
			continue
		nume = _citeste(os.path.join(CAI["proc"], x, "comm"), 64)
		if nume is None or nume.strip() != CLIENT:
			continue
		linie = _citeste(os.path.join(CAI["proc"], x, "cmdline"), 4096) or ""
		arg = [a for a in linie.split("\0") if a]
		rez.append((int(x), arg[-1] if len(arg) > 1 else ""))
	return sorted(rez)


def opresteClientii():
	"""SIGTERM to each odhcp6c (client releases addresses and exits). Number of processes that received the signal."""
	n = 0
	for pid, placa in clienti():
		try:
			os.kill(pid, signal.SIGTERM)
			n += 1
		except OSError as eroare:
			_jurnal("nu pot opri clientul %d (%s): %s" % (pid, placa, eroare))
	return n


def _randuriInterfaces():
	return [r.strip().split() for r in (_citeste(CAI["interfaces"]) or "").splitlines()]


def placiConfigurate():
	"""Interfaces from /etc/network/interfaces with an "iface <interface> inet ..." line (excluding lo), in file order."""
	rez = []
	for c in _randuriInterfaces():
		if len(c) >= 3 and c[0] == "iface" and c[2] in ("inet", "inet6") and c[1] != "lo" and c[1] not in rez:
			rez.append(c[1])
	return rez


def _pornita(placa):
	t = _citeste(os.path.join(CAI["sysfs"], placa, "flags"), 32)
	try:
		return bool(int(t.strip(), 16) & IFF_UP)
	except (ValueError, AttributeError):
		return False


def argumenteClient(placa):
	"""odhcp6c arguments for the interface, as in ifup (excluding program name)."""
	inet6 = any(len(c) >= 4 and c[0] == "iface" and c[1] == placa and c[2] == "inet6" and c[3] == "dhcp"
		for c in _randuriInterfaces())
	pid = "/var/run/odhcp6c.%s.pid" % placa
	arg = ["-s", CAI["actualizare"]] if os.path.exists(CAI["actualizare"]) else []
	if inet6:
		return arg + ["-Ntry", "-t120", "-d", "-p", pid, placa]
	return arg + ["-Nnone", "-d", "-p", pid, placa]


_consola = []


def _porneste(argv):
	"""Starts the program without waiting (odhcp6c -d goes to background automatically): enigma2 console, like Network.py; on PC
	(without enigma2) subprocess. Tests replace the function."""
	try:
		from Components.Console import Console
		if not _consola:
			_consola.append(Console())
		_consola[0].ePopen((argv[0],) + tuple(argv))
		return True
	except ImportError:
		import subprocess
		subprocess.Popen(argv, close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
			stderr=subprocess.DEVNULL)
		return True


PORNIRE = [_porneste]


def pornesteClientii():
	"""Client on configured and started interfaces that lack it. List of interfaces where it was started."""
	au = set(p for _pid, p in clienti())
	pornite = []
	for placa in placiConfigurate():
		if placa in au or not _pornita(placa):
			continue
		try:
			PORNIRE[0]([CLIENT] + argumenteClient(placa))
			pornite.append(placa)
		except Exception as eroare:
			_jurnal("nu pot porni clientul pe %s: %s" % (placa, eroare))
	return pornite


# ---------------------------------------------------------------- applying

def aplica(da, clientii=True):
	"""Apply immediately: da=False stops clients, then disable_ipv6 = 1; da=True disable_ipv6 = 0, then (with clients)
	starts missing clients. {"errors": [...], "stopped": n, "started": [...]}."""
	rez = {"erori": [], "opriti": 0, "porniti": []}
	if da:
		rez["erori"] = scrieDisable(0)
		if clientii:
			rez["porniti"] = pornesteClientii()
	else:
		rez["opriti"] = opresteClientii()
		rez["erori"] = scrieDisable(1)
	_jurnal("%s: disable_ipv6 %s, clienti opriti %d, porniti %s%s" % ("pornit" if da else "oprit", 0 if da else 1,
		rez["opriti"], ",".join(rez["porniti"]) or "-", (", erori: %d" % len(rez["erori"])) if rez["erori"] else ""))
	return rez


def seteaza(da):
	"""User choice: flag written or deleted, then immediate application. True if the flag changed (application occurs regardless,
	so the status matches the choice as much as possible)."""
	ok = scrieSemn(da)
	aplica(da)
	return ok


def laPornire():
	"""At interface startup: flag status, without new clients (if enabled, ifup starts them, as before)."""
	return aplica(pornit(), clientii=False)


def dupaRetea():
	"""After ifup / network restart from Python: stopped status is applied again (ifup might have started the client)."""
	if not pornit():
		return aplica(False)
	return None


# ---------------------------------------------------------------- status for screen and web

def stare():
	"""Actual state: {"sign", "disable", "pornit_acum", "clients", "addresses", "lines"} (lines translated)."""
	d = disable()
	c = clienti()
	a = adrese()
	semn = pornit()
	if d["all"] is None:
		pornit_acum = None
	else:
		pornit_acum = d["all"] == 0
	return {"semn": semn, "disable": d, "pornit_acum": pornit_acum, "clienti": c, "adrese": a,
		"linii": linii(semn, pornit_acum, c, a)}


def linii(semn, pornit_acum, c, a):
	"""Rows to display (screen and web), translated."""
	if pornit_acum is None:
		return [_t(T_NECITIT)]
	rez = []
	if not pornit_acum and not a and not c:
		rez.append(_t(T_OPRIT))
	else:
		if pornit_acum:
			rez.append(_t(T_PORNIT))
		rez.append(_t(T_ADRESE) % ", ".join("%s (%s)" % (adr, placa) for placa, adr, _d in a) if a else _t(T_FARA_ADRESE))
		rez.append(_t(T_CLIENT) % ", ".join(sorted(set(p or "?" for _pid, p in c))) if c else _t(T_FARA_CLIENT))
	if not semn and (pornit_acum or a or c):
		rez.append(_t(T_RAMAS_PORNIT))
	elif semn and not pornit_acum:
		rez.append(_t(T_RAMAS_OPRIT))
	return rez


# ---------------------------------------------------------------- setting

# last value set by the setting (or read at startup): notification changes something only when the value is different,
# so saving a screen (all rows) does not apply twice
_aplicata = [None]


def _aplicaSetarea(element):
	valoare = bool(element.value)
	if valoare == _aplicata[0]:
		return
	if seteaza(valoare):
		_aplicata[0] = valoare


def initConfig():
	"""From InitUsageConfig: config.usage.hds_ipv6 follows the flag; a change from screen or web sets or removes the flag
	and applies immediately ("Cancel" puts the saved value back, with its application). Then the flag status is applied
	once (laPornire)."""
	from Components.config import config, ConfigYesNo
	element = ConfigYesNo(default=False)
	config.usage.hds_ipv6 = element
	element.value = pornit()
	_aplicata[0] = bool(element.value)
	element.save()
	element.callNotifiersOnSaveAndCancel = True
	element.addNotifier(_aplicaSetarea, initial_call=False)
	element.hdsStare = lambda: stare()["linii"]   # current status in the settings screen (Screens/Setup.py)
	try:
		laPornire()
	except Exception as eroare:
		_jurnal("aplicarea la pornire: %s" % eroare)
