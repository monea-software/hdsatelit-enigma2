# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPazaWifi.py: the Wi-Fi guard (0.7.7). A USB Wi-Fi adapter that loses connection restarts its chip by itself,
# without human intervention (no setting, no text on screen, no receiver reboot).
#
# Why (support 906594, Octagon SF8008 V3, Realtek RTL8822CU, driver 88x2cu; 15.11 and 10.11.2026): the chip remained "deaf"
# (frames to router without confirmation, then 12 minutes, other times 2 hours, of searching without hearing the router anymore),
# although wpa_supplicant was searching all the time; ifdown/ifup does not reinitialize the chip. Only a full chip initialization
# (receiver reboot) connected it immediately. Power saving is already disabled in the driver (IPS_mode=0, LPS_mode=0).
#
# CE: on the network log clock (Components/HdsJurnalSistem.py, at 30 s, on its thread, with the status it reads
# anyway from /sys), for each Wi-Fi adapter:
#   - connected (link up): everything is cleared; if it came after a chip reboot, a line in the log (reconnected);
#   - without connection UNINTERRUPTED at least PRAG_S (card seen connected since interface boot) or PRAG_NELEGATA_S (never
#     connected since then, and the receiver has no other card with connection and address: otherwise internet works on
#     cable and Wi-Fi left in settings is not touched), if the card is configured by the user ("auto" and wpa-conf
#     in /etc/network/interfaces) and is USB: /usr/bin/hds-wifi-reporneste.py (tools/), on a separate thread: ifdown,
#     chip disconnected and connected again (2, 4... attempts: USB port reset), ifup.
#   - after an attempt without connection, the next one only after PAUZE_S (3 min, 10 min, 30 min, then one hour): a router
#     turned off overnight is a common thing, and restarting the chip does not hurt anything, but it shouldn't be
# done often either. The guard does NOT disarm itself: after a chip restart that leaves the adapter down (or wpa_supplicant
# off), the adapter remains in its care while in settings,
# until it connects. NO: while switching to another network is working (Components/HdsComutareRetea.py) or while the receiver
# stays on another path after it (it keeps the routes, and it also does the return to Wi-Fi), or an update is installed (the
# same motiv_ocupat); any human network action (Network restart, adapter off/on, connecting: Components/Network.py; network
# search: Components/WlanControl.py, NOT reading the status, requested always by the bar and the /network page)
# resets the counter; one restart at a time. After restart: adapter kernel settings and IPv6 off, again (dupa_repornire).
# LOG: hds-retea.log
# (HdsJurnal "network", "wifi"): the attempt (how long it stayed without connection, type, program code) and the connection
# after it. Without network name, without addresses.
#
# The module imports nothing from enigma2 on load: PC tests provide the clock, status, system, and thread start.
#
# From 0.8.0, the file also keeps the NETWORK GUARD (section at the end, PaznicRetea): the same file run alone, as a separate
# process from enigma2 (`python3 -I -S -B HdsPazaWifi.py guard`), which brings back the Wi-Fi stick fallen from USB and restarts
# the adapter left without address or without client. The "Repair network automatically" setting (initConfig) stops both.

import os
import subprocess
import sys
import threading
import time

PRAG_S = 90.0
PRAG_NELEGATA_S = 300.0
PAUZE_S = (180.0, 600.0, 1800.0, 3600.0)
PROGRAM = "/usr/bin/hds-wifi-reporneste.py"
# like tools/enigma2.sh with hds-actualizare-intrerupta.py: python3 isolated, without site and without .pyc (program has
# only standard library), so it depends neither on the execute bit nor on /usr/bin/env
PYTHON = ("python3", "-I", "-S", "-B")
TERMEN_PROGRAM_S = 150
CALE_INTERFACES = "/etc/network/interfaces"
SYS_NET = "/sys/class/net/"


def _citeste(cale, maxim=262144):
	try:
		with open(cale, "rb") as f:
			return f.read(maxim).decode("utf-8", "replace")
	except (IOError, OSError):
		return ""


def configurate(text):
	"""Adapters that the user wants started with Wi-Fi: "auto <adapter>" and wpa-conf (or wpa-ssid) in its stanza."""
	auto, wpa = set(), set()
	cur = None
	for rand in text.splitlines():
		p = rand.split()
		if not p or p[0].startswith("#"):
			continue
		if p[0] in ("auto", "allow-auto"):
			auto.update(p[1:])
			cur = None
		elif p[0] == "iface" and len(p) >= 2:
			cur = p[1]
		elif p[0] in ("mapping", "source", "allow-hotplug"):
			cur = None
		elif cur is not None and p[0] in ("wpa-conf", "wpa-ssid"):
			wpa.add(cur)
	return auto & wpa


def eUsb(iface, radacina=""):
	"""The adapter is on USB (its path in sysfs goes through the usb subsystem)."""
	if not iface or "/" in iface:
		return False
	dev = os.path.realpath(radacina + SYS_NET + iface + "/device")
	return os.path.basename(os.path.realpath(dev + "/subsystem")) == "usb" and ":" in os.path.basename(dev)


def wifiDinProc(text):
	"""Some WEXT drivers only register in /proc/net/wireless."""
	return {line.split(":", 1)[0].strip() for line in text.splitlines() if ":" in line}


def socketWpaActiv(path):
	"""Probe an existing UNIX datagram endpoint without sending commands or removing it."""
	import errno
	import socket
	try:
		with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as probe:
			probe.setblocking(False)
			return probe.connect_ex(path) not in (errno.ENOENT, errno.ECONNREFUSED)
	except (OSError, AttributeError):
		# An inconclusive probe must not cause another supplicant to start.
		return True


def eWifi(iface, radacina=""):
	base = radacina + SYS_NET + iface
	return (os.path.isdir(base + "/wireless") or os.path.exists(base + "/phy80211")
		or iface in wifiDinProc(_citeste(radacina + "/proc/net/wireless")))


# receiver's Wi-Fi network (HSP1512A, Components/HdsReteaWifiReceptor.py): board in access point mode has no
# Wi-Fi client and doesn't need one; watchdogs bypass it while the file exists (in /var/run, so deleted on reboot)
SEMN_PUNCT_ACCES = "/var/run/hds-retea-wifi/placa"


def placa_punct(radacina=""):
	"""Board from access point mode, or ""."""
	try:
		with open(radacina + SEMN_PUNCT_ACCES, "r") as f:
			return f.read(64).strip()
	except (IOError, OSError):
		return ""


def deRepornit(placi, radacina="", program=PROGRAM):
	"""USB Wi-Fi cards in `placi` for Network restart (Network.restartNetwork); nothing without program."""
	if not os.path.exists(radacina + program):
		return []
	return [p for p in placi if eWifi(p, radacina) and eUsb(p, radacina)]


def motiv_ocupat():
	"""The text for which the watchdog is waiting now, or "": network switching is working or the receiver has switched to another
	path (SWITCHED: it keeps the routes and adapters in order, and returning to Wi-Fi is done by it), an update is being
	installed (or, as with switching, a network channel is being recorded)."""
	c = sys.modules.get("Components.HdsComutareRetea")
	if c is None:
		return ""
	try:
		unic = c._unic[0]
		if unic is not None and unic.lucreaza:
			return "lucreaza trecerea pe alta retea"
		if unic is not None and unic.mod != c.NORMAL:
			return "receptorul a trecut pe alta retea"
		return c.motiv_ocupat() or ""
	except Exception:
		return ""


def dupa_repornire():
	"""After chip restart (on its thread): the interface is different in the kernel, so its settings from /proc are set
	again (HdsComutareRetea.pregateste_nucleul; and "default" already has them), and IPv6 off is applied again after
	ifup (HdsIpv6.dupaRetea), as after any ifup in the image."""
	c = sys.modules.get("Components.HdsComutareRetea")
	if c is not None:
		try:
			c.pregateste_nucleul()
		except Exception as e:
			print("[HdsPazaWifi] setarile nucleului: %r" % (e,))
	try:
		from Components import HdsIpv6
		HdsIpv6.dupaRetea()
	except Exception as e:
		print("[HdsPazaWifi] IPv6 dupa ifup: %r" % (e,))


def _jurnal(nivel, text):
	try:
		from Components import HdsJurnal
		(HdsJurnal.avert if nivel == "avert" else HdsJurnal.info)("retea", "wifi", text)
	except Exception:
		print("[HdsPazaWifi] %s" % text)


def _porneste_fir(tinta):
	fir = threading.Thread(target=tinta, name="HdsPazaWifi")
	fir.daemon = True
	fir.start()


def ruleaza_program(iface, usb, program=PROGRAM, termen=TERMEN_PROGRAM_S):
	"""(code, text) from /usr/bin/hds-wifi-reporneste.py; 127 without program, 124 on time."""
	argv = list(PYTHON) + [program] + (["--usb"] if usb else []) + [iface]
	try:
		r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=termen)
		return r.returncode, r.stdout.decode("utf-8", "replace").strip()
	except FileNotFoundError:
		return 127, ""
	except subprocess.TimeoutExpired:
		return 124, ""
	except OSError as e:
		return 126, str(e)


class Paza(object):
	"""Status and decisions. tic(status) from the network log thread; restart on its thread (porneste_fir)."""

	def __init__(self, ceas=None, interfaces=None, usb=None, ocupat=None, program=None, porneste_fir=None,
			jurnal=None, dupa=None):
		self.ceas = ceas or time.monotonic
		self.interfaces = interfaces or (lambda: _citeste(CALE_INTERFACES))
		self.usb = usb or eUsb
		self.ocupat = ocupat or motiv_ocupat
		self.program = program or ruleaza_program
		self.porneste_fir = porneste_fir or _porneste_fir
		self.jurnal = jurnal or _jurnal
		self.dupa = dupa or dupa_repornire
		self._zavor = threading.Lock()
		self.placi = {}
		self.lucreaza = False
		self.t_amanat = None
		self._generatie = object()
		self.ultimul_ocupat = ""

	def amana(self, acum=None):
		"""A user network action (or Network restart): the no-connection counter starts again from now. It comes from the
		interface thread, so it only remembers the time, without lock (tick holds the lock while reading files); tick applies
		it."""
		self.t_amanat = self.ceas() if acum is None else acum
		self._generatie = object()

	def _placa(self, iface, acum):
		return self.placi.setdefault(iface, {"jos_din": None, "legata": False, "incercari": 0, "urmatoarea": None,
			"t_reset": None, "generatie": object()})

	def tic(self, stare, acum=None):
		"""status = HdsJurnalSistem.stareRetea(): {card: {"wifi", "up", "ipv4"...}}. Returns the card for which it
		started a restart, or None."""
		acum = self.ceas() if acum is None else acum
		alta_merge = any(s.get("sus") and s.get("ipv4") for s in stare.values())
		de_pornit = None
		generatie = self._generatie
		t_amanat = self.t_amanat
		with self._zavor:
			for iface, p in self.placi.items():
				if not stare.get(iface, {}).get("wifi"):
					p["generatie"] = object()
			for iface, s in stare.items():
				if not s.get("wifi"):
					continue
				p = self._placa(iface, acum)
				if s.get("sus"):
					p["generatie"] = object()
					if p["incercari"] and p["t_reset"] is not None:
						self.jurnal("info", "%s legata din nou dupa repornirea cipului (incercarea %d, la %d s dupa ea)"
							% (iface, p["incercari"], int(max(0, acum - p["t_reset"]))))
					p.update(jos_din=None, legata=True, incercari=0, urmatoarea=None, t_reset=None)
				elif p["jos_din"] is None:
					p["jos_din"] = acum
			if t_amanat is not None:
				for p in self.placi.values():
					if p["jos_din"] is not None and p["jos_din"] < t_amanat:
						p["jos_din"] = min(t_amanat, acum)
			if self.lucreaza:
				return None
			for iface in sorted(self.placi):
				s = stare.get(iface)
				p = self.placi[iface]
				if not s or not s.get("wifi") or s.get("sus") or p["jos_din"] is None:
					continue
				prag = PRAG_S if p["legata"] else PRAG_NELEGATA_S
				if acum - p["jos_din"] < prag or (p["urmatoarea"] is not None and acum < p["urmatoarea"]):
					continue
				if not p["legata"] and alta_merge:
					continue
				if iface not in configurate(self.interfaces()) or not self.usb(iface) or iface == placa_punct():
					continue
				motiv = self.ocupat()
				if motiv:
					if motiv != self.ultimul_ocupat:
						self.jurnal("info", "%s fara legatura, repornirea cipului asteapta: %s" % (iface, motiv))
					self.ultimul_ocupat = motiv
					return None
				self.ultimul_ocupat = ""
				p["incercari"] += 1
				self.lucreaza = True
				de_pornit = (iface, p["incercari"], int(acum - p["jos_din"]), generatie, p["generatie"])
				break
		if de_pornit is None:
			return None
		# outside the lock: the thread (or, in tests, the work done on the spot) takes it again at the end
		self._lanseaza(*de_pornit)
		return de_pornit[0]

	def _valabila(self, iface, generatie, generatie_placa):
		# Only the worker reads disk/sysfs here. The UI invalidates a queued
		# decision without waiting for the watchdog lock or for this I/O.
		if generatie is not self._generatie:
			return False
		if iface not in configurate(self.interfaces()) or not self.usb(iface) or self.ocupat():
			return False
		with self._zavor:
			p = self.placi.get(iface)
			return (generatie is self._generatie and p is not None
				and generatie_placa is p["generatie"] and p["jos_din"] is not None)

	def _anuleaza(self, iface, incercarea):
		with self._zavor:
			p = self.placi.get(iface)
			if p is not None:
				# A skipped command is not an attempt and must not increase backoff.
				p["incercari"] = min(p["incercari"], incercarea - 1)
			self.lucreaza = False
		self.jurnal("info", "%s: repornirea cipului anulata, starea retelei s-a schimbat" % iface)

	def _lanseaza(self, iface, incercarea, fara_s, generatie, generatie_placa):
		usb = incercarea % 2 == 0
		fel = "reset USB" if usb else "dezlegare/legare"
		self.jurnal("avert", "%s fara legatura de %d s: repornirea cipului Wi-Fi programata (incercarea %d, %s)"
			% (iface, fara_s, incercarea, fel))

		def lucru():
			cod, text = 126, ""
			pornit = False
			try:
				if not self._valabila(iface, generatie, generatie_placa):
					return
				pornit = True
				cod, text = self.program(iface, usb)
				self.dupa()
			except Exception as e:
				text = text or str(e)
				if not pornit:
					self.jurnal("avert", "%s: reverificarea repornirii cipului a esuat" % iface)
			finally:
				if pornit:
					self._gata(iface, incercarea, cod, text)
				else:
					self._anuleaza(iface, incercarea)
		try:
			self.porneste_fir(lucru)
		except Exception as e:
			self._gata(iface, incercarea, 126, str(e))

	def _gata(self, iface, incercarea, cod, text):
		acum = self.ceas()
		with self._zavor:
			p = self.placi.get(iface)
			if p is not None and p["incercari"] == incercarea and p["jos_din"] is not None:
				p["t_reset"] = acum
				p["urmatoarea"] = acum + PAUZE_S[min(incercarea, len(PAUZE_S)) - 1]
			self.lucreaza = False
		if cod == 0:
			self.jurnal("info", "%s: %s" % (iface, text or "cipul pornit din nou"))
		else:
			self.jurnal("avert", "%s: repornirea cipului n-a mers (cod %d) %s" % (iface, cod, text))


_unic = [None]


def paza():
	if _unic[0] is None:
		_unic[0] = Paza()
	return _unic[0]


_paznic_cerut = [False]


def tic(stare):
	"""From HdsJurnalSistem._tick (network log thread), with status already read. At the first clock it starts the network
	watchdog (separate process below), if tools/enigma2.sh hasn't already started it; with "Repair network automatically" = No it
	does not restart the chip either."""
	if not _paznic_cerut[0]:
		_paznic_cerut[0] = True
		try:
			porneste_paznic()
		except Exception as e:
			print("[HdsPazaWifi] paznicul retelei: %r" % (e,))
	if os.path.exists(SEMN_OPRIT):
		return None
	return paza().tic(stare)


def amana():
	"""From Components/Network.py and Components/WlanControl.py: the user (or interface) is working with the network now. And the
	network watchdog (separate process) waits for PAUZA_OM_S from the STAMPILA_OM file time."""
	try:
		paza().amana()
	except Exception:
		pass
	try:
		with open(STAMPILA_OM, "w"):
			pass
		os.utime(STAMPILA_OM, None)
	except (IOError, OSError):
		pass


def initConfig():
	"""config.usage.hds_retea_repara ("Repair network automatically", Yes by default; setup.xml hds_retea_comutare, row 2,
	and the card from the /network web page). No = SEMN_OPRIT sign, read by the network watchdog every clock and by tic():
	neither network watchdog, nor Wi-Fi chip restart. Called from Components/UsageConfig.py."""
	from Components.config import config, ConfigYesNo
	u = config.usage
	if "hds_retea_repara" not in u.content.items:
		u.hds_retea_repara = ConfigYesNo(default=True)
		u.hds_retea_repara.addNotifier(aplicaSetarea, initial_call=True, immediate_feedback=False)
	return u.hds_retea_repara


def aplicaSetarea(element=None, cale=None):
	"""SEMN_OPRIT sign after setting: written at No, deleted at Yes (only when not already like that: no writes to flash
	at every boot)."""
	cale = cale or SEMN_OPRIT
	pornita = True if element is None else bool(element.value)
	try:
		if pornita and os.path.exists(cale):
			os.remove(cale)
		elif not pornita and not os.path.exists(cale):
			with open(cale, "w") as f:
				f.write("Repara singur reteaua: Nu\n")
	except (IOError, OSError) as e:
		print("[HdsPazaWifi] semnul setarii: %r" % (e,))


# ====================================================================================================================
# NETWORK WATCHDOG (0.8.0, NET1, Eduard 25.11.2026 08:07): a separate process, independent of enigma2
# ====================================================================================================================
#
# Why (Amiko Viper 4K V20, 25.11.2026 01:40): the USB Wi-Fi stick (RTL8188FU, port 1-2) fell off the bus right during firmware
# loading at boot ("USB disconnect", writes -71 then -19); the kernel did not enumerate it at all, the wlan0 adapter did
# not appear anymore, and the receiver (only on Wi-Fi) stayed 4,5 hours without network until the human stopped it by hand.
# The Wi-Fi guard above works only with a PRESENT adapter and only while enigma2 is running. Eduard: "often when the power
# went out, the net didn't work anymore ... not even on cable": the receiver boots in ~30 s, the router in 2-3 minutes;
# udhcpc from ifup ("-R -b -t 10 -T 1 -A 3", busybox from OE-Alliance) does not give up, but if ifup failed at
# boot (adapter missing, wpa_supplicant didn't start) or the DHCP client died, no one calls it anymore.
#
# HOW: `python3 -I -S -B HdsPazaWifi.py guard`, started by tools/enigma2.sh before enigma2 (at each boot of it from
# inittab; without Python when the guard is already running) and, as a backup, from tic() above, once per interface
# boot. One guard at a time (flock on PID_PAZNIC). At CEAS_S it reads /etc/network/interfaces and /sys; for "auto" adapters
# in interfaces, it makes at most one step per clock, after PRAG_PAZNIC_S since it saw the absence, with increasing pauses:
#   - configured Wi-Fi card MISSING: USB port where it was seen connected (STARE_USB, written only when it
#     changes, to be known even after a restart: after disconnection sysfs no longer shows it). If the port is empty
#     or has the same device (VID:PID) without a network card: ITS power off and on (ClearPortFeature /
#     SetPortFeature PORT_POWER via usbfs, on its hub; like taking the stick out and putting it back), only if the hub
#     switches ports one by one (or all its other ports are empty); otherwise, if the stick is there, only it taken
#     out and put back logically (authorized 0/1); then ifdown -f / ifup -f. A USB reset is not enough: interface
#     without driver remains without driver (tested on V20). NEVER a port with another device (a disk can
#     record), never a whole hub or the controller; at most len(PAUZE_USB_S) attempts on boot;
#   - adapter present, but stopped (without IFF_UP), Wi-Fi without wpa_supplicant, or DHCP with link, without address and
#     without live udhcpc: ifdown -f, then ifup -f (ifup starts the only udhcpc of the adapter; never killall udhcpc);
#   - DHCP with link and live udhcpc, but without address: SIGUSR1 (request address now, not at its turn);
#   - Wi-Fi with wpa_supplicant alive, but unassociated: `wpa_cli reassociate` (chip is restarted by the Wi-Fi watchdog from
# enigma2). DOES nothing: with "Repair network automatically" setting = No (SEMN_OPRIT, set by initConfig), for a card
# without "auto" (turned off by user in Network) or with address written by user (static: switching to another network
# moves it), if the user worked with the network in the last PAUZA_OM_S (STAMPILA_OM, from delay()), while opkg runs (an update)
# or a chip restart (its hds-wifi-reporneste.py lock, also held by the watchdog while taking a step), if a card has
# connection and address (network works). A network recording cannot suffer: steps are taken only when no card has
# network. LOG: hds-retea.log, "watchdog" module: what it saw, what it did and if it helped (card has connection and address
# again). PC tests provide false system (System class); only standard library.

SEMN_OPRIT = "/etc/hds-retea-fara-reparare"
STAMPILA_OM = "/var/run/hds-retea-om"
PID_PAZNIC = "/var/run/hds-paza-retea.pid"
STARE_USB = "/etc/hds-retea-wifi-usb"
LACAT_REPORNIRE = "/var/run/hds-wifi-reporneste.lock"
CALE_JURNAL = "/home/root/logs/hds-retea.log"
SYS_USB = "/sys/bus/usb/devices/"
IFUP = "/sbin/ifup"
IFDOWN = "/sbin/ifdown"
CEAS_S = 30.0
PRAG_PAZNIC_S = 60.0
PAUZA_OM_S = 120.0
PAUZE_IFUP_S = (60.0, 180.0, 600.0, 1800.0, 3600.0)
PAUZE_DHCP_S = (60.0, 120.0, 300.0, 600.0)
PAUZE_ASOCIERE_S = (120.0, 300.0, 900.0, 1800.0, 3600.0)
PAUZE_USB_S = (120.0, 300.0, 900.0, 1800.0, 3600.0)
ASTEAPTA_PLACA_S = 25.0
# address arrived in at most this much after the end of a step is from it ("it helped"); later, from something else
DUPA_PAS_S = 45.0
# EMPTY port (stick dropped from bus, like on V20 at 25.11 01:40): port power off 2 s and on brings it back. Tested
# on V20 (25.11 10:14-10:25, on cable): stick removed from bus with /sys/bus/usb/devices/1-2/remove (port remains powered,
# linked, but inactive, like after a real drop), the watchdog restarted the port and wlan0 had an address at +90 s,
# 3 times out of 3. Note (test from 09:04): on the ehci of this kernel a port left UNPOWERED is not seen in the kernel
# as disconnection (adapter remains, with link reported by driver), so power is always turned back on. False
# = only one line in the log.
PORT_GOL_REPORNIT = True
RADACINA_RECEPTOR = "/proc/stb"


def stanze(text):
	"""{adapter: {"auto": bool, "mod": "dhcp"/"static"/..., "wpa": bool}} from /etc/network/interfaces (without lo)."""
	r = {}
	auto = set()
	cur = None
	for rand in text.splitlines():
		p = rand.split()
		if not p or p[0].startswith("#"):
			continue
		if p[0] in ("auto", "allow-auto"):
			auto.update(p[1:])
			cur = None
		elif p[0] == "iface" and len(p) >= 2:
			cur = p[1]
			r.setdefault(cur, {"mod": p[3] if len(p) >= 4 else "", "wpa": False})
		elif p[0] in ("mapping", "source", "allow-hotplug"):
			cur = None
		elif cur is not None and p[0] in ("wpa-conf", "wpa-ssid"):
			r[cur]["wpa"] = True
	for n, s in r.items():
		s["auto"] = n in auto
	return dict((n, s) for n, s in r.items() if n != "lo" and "/" not in n)


def port_din_cale(cale):
	"""USB port of an adapter from its real path in sysfs: .../usb1/1-2/1-2:1.0 -> "1-2"; otherwise None."""
	b = os.path.basename(cale.rstrip("/"))
	if ":" not in b:
		return None
	port = b.split(":")[0]
	return port if hub_si_port(port) is not None else None


def hub_si_port(port):
	"""("usb1", 2) for "1-2", ("1-1", 3) for "1-1.3"; None for anything else."""
	try:
		bus, rest = port.split("-", 1)
		if "." in rest:
			sus, nr = rest.rsplit(".", 1)
			if not sus or not all(x.isdigit() for x in sus.split(".")):
				return None
			return "%d-%s" % (int(bus), sus), int(nr)
		return "usb%d" % int(bus), int(rest)
	except (ValueError, AttributeError):
		return None


def _jurnal_paznic(nivel, text):
	"""A line in hds-retea.log, in the format of Components/HdsJurnal.py, written directly (watchdog does not run in enigma2)."""
	try:
		rand = "%s [%s] [paznic] %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
			"AVERT" if nivel == "avert" else "INFO", " ".join(("%s" % text).split())[:900])
		d = os.path.dirname(CALE_JURNAL)
		if not os.path.isdir(d):
			os.makedirs(d)
		try:
			if os.path.getsize(CALE_JURNAL) >= 256 * 1024:
				if os.path.exists(CALE_JURNAL + ".1"):
					os.replace(CALE_JURNAL + ".1", CALE_JURNAL + ".2")
				os.replace(CALE_JURNAL, CALE_JURNAL + ".1")
		except OSError:
			pass
		fd = os.open(CALE_JURNAL, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
		try:
			os.write(fd, rand.encode("utf-8", "replace"))
		finally:
			os.close(fd)
	except Exception:
		pass


class Sistem(object):
	"""Everything the watchdog reads and touches on the receiver; PC tests provide a fake one."""

	def __init__(self):
		self._sock = None

	def acum(self):
		return time.monotonic()

	def ceas(self):
		return time.time()

	def dormi(self, s):
		time.sleep(s)

	def citeste(self, cale, maxim=262144):
		return _citeste(cale, maxim)

	def exista(self, cale):
		return os.path.exists(cale)

	def mtime(self, cale):
		try:
			return os.stat(cale).st_mtime
		except OSError:
			return None

	def realpath(self, cale):
		return os.path.realpath(cale)

	def listeaza(self, cale):
		try:
			return sorted(os.listdir(cale))
		except OSError:
			return []

	def scrie(self, cale, text):
		try:
			nou = cale + ".nou"
			with open(nou, "w") as f:
				f.write(text)
				f.flush()
				os.fsync(f.fileno())
			os.replace(nou, cale)
			return True
		except (IOError, OSError):
			return False

	def ipv4(self, iface):
		"""Main IPv4 address of the adapter (SIOCGIFADDR), or ""."""
		import fcntl
		import socket
		import struct
		try:
			if self._sock is None:
				self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
			r = fcntl.ioctl(self._sock.fileno(), 0x8915, struct.pack("256s", iface[:15].encode()))
			return socket.inet_ntoa(r[20:24])
		except (IOError, OSError):
			return ""

	def viu(self, cale_pid, nume):
		"""PID from file, if alive and is program `nume` (/proc/<pid>/comm); otherwise 0."""
		t = _citeste(cale_pid, 64).strip()
		if not t.isdigit():
			return 0
		return int(t) if _citeste("/proc/%s/comm" % t, 64).strip() == nume else 0

	def ruleaza(self, nume):
		"""A process with name `nume` (/proc/<pid>/comm) is running now."""
		for p in self.listeaza("/proc"):
			if p.isdigit() and _citeste("/proc/%s/comm" % p, 64).strip() == nume:
				return True
		return False

	def semnal(self, pid, sig):
		try:
			os.kill(pid, sig)
			return True
		except OSError:
			return False

	def comanda(self, argv, termen=60):
		try:
			r = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
				timeout=termen)
			return r.returncode, " ".join(r.stdout.decode("utf-8", "replace").split())[-300:]
		except FileNotFoundError:
			return 127, ""
		except subprocess.TimeoutExpired:
			return 124, ""
		except OSError as e:
			return 126, str(e)

	def ia_lacat(self):
		"""hds-wifi-reporneste.py lock, no waiting: descriptor, None if someone else holds it, -1 without lock."""
		import fcntl
		try:
			fd = os.open(LACAT_REPORNIRE, os.O_RDWR | os.O_CREAT, 0o644)
		except OSError:
			return -1
		try:
			fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
			return fd
		except (IOError, OSError):
			os.close(fd)
			return None

	def lasa_lacat(self, fd):
		if fd is not None and fd >= 0:
			try:
				os.close(fd)
			except OSError:
				pass

	def nod_usb(self, dispozitiv):
		bus = _citeste(SYS_USB + dispozitiv + "/busnum", 16).strip()
		dev = _citeste(SYS_USB + dispozitiv + "/devnum", 16).strip()
		if not (bus.isdigit() and dev.isdigit()):
			return None
		return "/dev/bus/usb/%03d/%03d" % (int(bus), int(dev))

	def _control(self, nod, tip, cerere, valoare, index, lungime=0):
		"""USBDEVFS_CONTROL on usbfs node (struct usbdevfs_ctrltransfer, native layout: also on 64-bit)."""
		import ctypes
		import fcntl
		import struct
		buf = ctypes.create_string_buffer(max(lungime, 1))
		s = struct.pack("@BBHHHIP", tip, cerere, valoare, index, lungime, 2000, ctypes.addressof(buf) if lungime else 0)
		ioc = (3 << 30) | (len(s) << 16) | (ord("U") << 8) | 0
		fd = os.open(nod, os.O_RDWR)
		try:
			fcntl.ioctl(fd, ioc, s)
		finally:
			os.close(fd)
		return buf.raw[:lungime]

	def hub_individual(self, hub):
		"""True: hub switches power of each port (wHubCharacteristics, bits 0-1 = 01); False: all at once or
		none; None: unread."""
		nod = self.nod_usb(hub)
		if nod is None:
			return None
		try:
			d = self._control(nod, 0xA0, 6, 0x2900, 0, 9)  # GET_DESCRIPTOR, hub descriptor
			return (bytearray(d)[3] & 3) == 1
		except (IOError, OSError, IndexError):
			return None

	def alimentare_port(self, hub, port, pornit):
		"""SetPortFeature / ClearPortFeature(PORT_POWER) on `port` of the hub (uhubctl request, through usbfs)."""
		nod = self.nod_usb(hub)
		if nod is None:
			raise OSError("hub-ul %s nu are nod in /dev/bus/usb" % hub)
		self._control(nod, 0x23, 3 if pornit else 1, 8, port)

	def reautorizeaza(self, dispozitiv):
		"""USB device unplugged and plugged back logically (authorized 0, then 1): its interfaces are recreated and the driver
		starts them over, without touching another port."""
		cale = SYS_USB + dispozitiv + "/authorized"
		with open(cale, "w") as f:
			f.write("0")
		time.sleep(1.0)
		with open(cale, "w") as f:
			f.write("1")

	def jurnal(self, nivel, text):
		_jurnal_paznic(nivel, text)


def _pauza(pauze, n):
	return pauze[min(max(n, 1), len(pauze)) - 1]


def _placa_noua():
	return {"rau": None, "din": None, "n": 0, "urm": None, "pas": "", "t_pas": None}


class PaznicRetea(object):
	"""Network watchdog decisions; tic() once every CEAS_S."""

	def __init__(self, sistem=None, stare_usb=STARE_USB):
		self.s = sistem or Sistem()
		self.stare_usb = stare_usb
		self.pornit = self.s.acum()
		self.placi = {}
		self.ultimul_motiv = None
		self.memorie_usb = self._citeste_memoria()

	# ---- USB port memory of Wi-Fi cards (remains even after a restart)

	def _citeste_memoria(self):
		m = {}
		for rand in self.s.citeste(self.stare_usb, 4096).splitlines():
			p = rand.split()
			if len(p) == 3 and hub_si_port(p[1]) is not None:
				m[p[0]] = (p[1], p[2])
		return m

	def _tine_minte(self, iface, port, vidpid):
		if self.memorie_usb.get(iface) == (port, vidpid):
			return
		self.memorie_usb[iface] = (port, vidpid)
		text = "".join("%s %s %s\n" % (n, v[0], v[1]) for n, v in sorted(self.memorie_usb.items()))
		if self.s.scrie(self.stare_usb, text):
			self.s.jurnal("info", "%s tinuta minte pe portul USB %s (%s)" % (iface, port, vidpid))

	def _vidpid(self, dispozitiv):
		v = self.s.citeste(SYS_USB + dispozitiv + "/idVendor", 16).strip()
		p = self.s.citeste(SYS_USB + dispozitiv + "/idProduct", 16).strip()
		return "%s:%s" % (v, p) if v and p else ""

	# ---- state

	def _stare(self, iface):
		r = {"exista": self.s.exista(SYS_NET + iface), "wifi": False, "legatura": False, "pornita": False, "ipv4": ""}
		if not r["exista"]:
			return r
		r["wifi"] = (self.s.exista(SYS_NET + iface + "/wireless") or self.s.exista(SYS_NET + iface + "/phy80211")
			or iface in wifiDinProc(self.s.citeste("/proc/net/wireless")))
		r["legatura"] = self.s.citeste(SYS_NET + iface + "/carrier", 16).strip() == "1"
		try:
			r["pornita"] = int(self.s.citeste(SYS_NET + iface + "/flags", 32).strip() or "0", 16) & 1 == 1
		except ValueError:
			r["pornita"] = False
		r["ipv4"] = self.s.ipv4(iface)
		if r["wifi"] and r["legatura"]:
			port = port_din_cale(self.s.realpath(SYS_NET + iface + "/device"))
			if port and self.s.exista(SYS_USB + port):
				vp = self._vidpid(port)
				if vp:
					self._tine_minte(iface, port, vp)
		return r

	def _motiv_asteptare(self):
		if self.s.exista(SEMN_OPRIT):
			return "setarea Repara singur reteaua e Nu"
		t = self.s.mtime(STAMPILA_OM)
		if t is not None and 0 <= self.s.ceas() - t < PAUZA_OM_S:
			return "omul lucreaza cu reteaua"
		if self.s.ruleaza("opkg"):
			return "se instaleaza o actualizare"
		return ""

	def _problema(self, iface, cfg, st):
		"""(type, text) for what is not working with the adapter, or (None, "")."""
		if not st["exista"]:
			if cfg["wpa"]:
				return "lipsa", "placa Wi-Fi %s lipseste" % iface
			return None, ""
		wifi = cfg["wpa"]
		if wifi and not st["wifi"]:
			return None, ""
		# with address and link it works; a cable unplugged (address remained, without link) is not the watchdog's job, but an
		# unassociated Wi-Fi keeps its old address (udhcpc does not clear it on link loss), so address alone is not enough
		if st["ipv4"] and (st["legatura"] or not wifi):
			return None, ""
		if not st["pornita"]:
			return "oprita", "%s nu e pornita" % iface
		if wifi and not self.s.viu("/var/run/wpa_supplicant.%s.pid" % iface, "wpa_supplicant"):
			path = "/var/run/wpa_supplicant/" + iface
			if not self.s.exista(path) or not socketWpaActiv(path):
				return "fara-wpa", "%s fara wpa_supplicant" % iface
		if wifi and not st["legatura"]:
			return "neasociat", "%s nu e legata la reteaua Wi-Fi" % iface
		if st["ipv4"] or not st["legatura"] or cfg["mod"] != "dhcp":
			return None, ""
		if self.s.viu("/var/run/udhcpc.%s.pid" % iface, "udhcpc"):
			return "fara-adresa", "%s are legatura, dar nu are adresa (udhcpc o cere)" % iface
		return "fara-dhcp", "%s are legatura, dar nu are adresa si nici client DHCP" % iface

	def tic(self):
		"""One clock: reads status, writes what was repaired, takes at most one step. Returns (adapter, step) or None."""
		acum = self.s.acum()
		cfg = stanze(self.s.citeste(CALE_INTERFACES))
		# Board in access point mode (receiver Wi-Fi network, HSP1512A) is not the watchdog's concern
		ap = (self.s.citeste(SEMN_PUNCT_ACCES) or "").strip() if self.s.exista(SEMN_PUNCT_ACCES) else ""
		stari = dict((n, self._stare(n)) for n, c in cfg.items() if c["auto"] and n != ap)
		merge = sorted(n for n, st in stari.items() if st["exista"] and st["legatura"] and st["ipv4"])
		probleme = {}
		for n in sorted(stari):
			fel, text = self._problema(n, cfg[n], stari[n])
			p = self.placi.setdefault(n, _placa_noua())
			if fel is None:
				if p["rau"] is not None and stari[n]["ipv4"]:
					if p["pas"] and acum - p["t_pas"] <= DUPA_PAS_S:
						self.s.jurnal("info", "%s merge din nou (legatura si adresa), la %d s dupa pasul: %s (a ajutat)"
							% (n, int(max(0, acum - p["t_pas"])), p["pas"]))
					elif p["pas"]:
						self.s.jurnal("info", "%s merge din nou (legatura si adresa), la %d s dupa ultimul meu pas (%s): nu de la el"
							% (n, int(max(0, acum - p["t_pas"])), p["pas"]))
					else:
						self.s.jurnal("info", "%s merge din nou (legatura si adresa), fara niciun pas al paznicului" % n)
				self.placi[n] = _placa_noua()
				continue
			if p["rau"] != fel:
				# other type of absence (e.g., network switching stops the adapter left without address): the
				# counter continues from the first absence, pauses start over
				p.update(rau=fel, din=acum if p["din"] is None else p["din"], n=0, urm=None)
				self.s.jurnal("info", "am vazut: %s" % text)
			probleme[n] = fel
		for n in [n for n in self.placi if n not in stari]:
			del self.placi[n]
		if not probleme:
			self.ultimul_motiv = None
			return None
		motiv = ("reteaua merge pe %s" % ", ".join(merge)) if merge else self._motiv_asteptare()
		if motiv:
			if motiv != self.ultimul_motiv:
				self.s.jurnal("info", "nu fac nimic acum: %s" % motiv)
			self.ultimul_motiv = motiv
			if motiv == "omul lucreaza cu reteaua":
				for p in self.placi.values():
					if p["din"] is not None:
						p["din"] = acum
			return None
		self.ultimul_motiv = None
		for n in sorted(probleme):
			fel = probleme[n]
			p = self.placi[n]
			if acum - max(p["din"], self.pornit) < PRAG_PAZNIC_S or (p["urm"] is not None and acum < p["urm"]):
				continue
			if fel == "lipsa" and p["n"] >= len(PAUZE_USB_S):
				continue
			lacat = self.s.ia_lacat()
			if lacat is None:
				self.s.jurnal("info", "%s: astept, paznicul Wi-Fi reporneste cipul acum" % n)
				return None
			try:
				p["n"] += 1
				pas = self._pas(n, fel, p["n"])
			finally:
				self.s.lasa_lacat(lacat)
			acum = self.s.acum()
			pauze = {"lipsa": PAUZE_USB_S, "fara-adresa": PAUZE_DHCP_S, "neasociat": PAUZE_ASOCIERE_S}.get(fel, PAUZE_IFUP_S)
			p["urm"] = acum + (_pauza(pauze, p["n"]) if pas else PAUZE_IFUP_S[-1])
			if pas:
				p["pas"], p["t_pas"] = pas, acum
				return n, pas
		return None

	# ---- steps

	def _reporneste_placa(self, iface):
		c1, t1 = self.s.comanda([IFDOWN, "-f", iface], 60)
		c2, t2 = self.s.comanda([IFUP, "-f", iface], 90)
		return c2, t2 or t1

	def _pas(self, iface, fel, n):
		"""Takes the step; returns what it did (for log), or "" if it did nothing."""
		if fel == "fara-adresa":
			pid = self.s.viu("/var/run/udhcpc.%s.pid" % iface, "udhcpc")
			if not pid or not self.s.semnal(pid, 10):  # SIGUSR1 = request address now
				return ""
			self.s.jurnal("info", "%s fara adresa: i-am cerut lui udhcpc sa ceara adresa acum (incercarea %d)" % (iface, n))
			return "cererea DHCP din nou"
		if fel == "neasociat":
			c, t = self.s.comanda(["wpa_cli", "-i", iface, "reassociate"], 20)
			self.s.jurnal("info", "%s neasociat: am cerut asocierea din nou, wpa_cli reassociate (incercarea %d, cod %d)"
				% (iface, n, c))
			return "asocierea Wi-Fi din nou"
		if fel in ("fara-wpa", "oprita", "fara-dhcp"):
			c, t = self._reporneste_placa(iface)
			self.s.jurnal("avert" if c else "info", "%s: am pornit placa din nou, ifdown -f si ifup -f (incercarea %d, cod %d) %s"
				% (iface, n, c, t))
			return "pornirea placii din nou (ifup)"
		if fel == "lipsa":
			return self._readu_usb(iface, n)
		return ""

	def _porturi_ocupate(self, hub):
		"""Devices on hub ports, from sysfs: "1-1", "1-2" for usb1; "1-1.2" for 1-1."""
		return [d for d in self.s.listeaza(SYS_USB) if ":" not in d and (hub_si_port(d) or ("",))[0] == hub]

	def _readu_usb(self, iface, n):
		m = self.memorie_usb.get(iface)
		if m is None:
			if n == 1:
				self.s.jurnal("info", "%s lipseste, dar n-am vazut-o niciodata pe USB: nu stiu ce port sa repornesc" % iface)
			return ""
		port, vidpid = m
		hub, nr = hub_si_port(port)
		acolo = self._vidpid(port) if self.s.exista(SYS_USB + port) else ""
		if acolo and acolo != vidpid:
			self.s.jurnal("info", "%s lipseste, dar pe portul %s e alt dispozitiv (%s): nu-l ating" % (iface, port, acolo))
			return ""
		# port is empty (stick dropped from bus) or has our stick without network adapter (driver didn't start): port
		# power off and on, like unplugging and plugging the stick (chip starts from zero); without switching on each
		# port and with other devices on the hub, only the stick there, unplugged and plugged back logically
		if not acolo and not PORT_GOL_REPORNIT:
			if n == 1:
				self.s.jurnal("avert", "%s lipseste: stickul a cazut de pe portul USB %s (portul e gol); il aduce inapoi "
					"oprirea receptorului din priza" % (iface, port))
			return ""
		ind = self.s.hub_individual(hub)
		ocupate = [d for d in self._porturi_ocupate(hub) if d != port]
		if ind is True or (ind is False and not ocupate):
			try:
				self.s.alimentare_port(hub, nr, False)
			except (IOError, OSError) as e:
				self.s.jurnal("avert", "%s: portul USB %s nu s-a oprit: %s" % (iface, port, e))
				return ""
			self.s.dormi(2.0)
			try:
				self.s.alimentare_port(hub, nr, True)
			except (IOError, OSError) as e:
				self.s.dormi(1.0)
				try:
					self.s.alimentare_port(hub, nr, True)
				except (IOError, OSError):
					self.s.jurnal("avert", "%s: portul USB %s nu s-a pornit la loc: %s" % (iface, port, e))
					return "oprirea portului USB %s" % port
			fel = "oprirea si pornirea portului USB %s" % port
		elif acolo:
			try:
				self.s.reautorizeaza(port)
			except (IOError, OSError) as e:
				self.s.jurnal("avert", "%s: stickul de pe portul %s nu s-a scos si pus din nou: %s" % (iface, port, e))
				return ""
			fel = "stickul de pe portul USB %s scos si pus din nou (authorized 0/1)" % port
		else:
			self.s.jurnal("info", "%s lipseste: hub-ul %s nu poate opri numai portul %d%s; nu-l ating"
				% (iface, hub, nr, (" (pe alte porturi: %s)" % ", ".join(ocupate)) if ocupate else ""))
			return ""
		self.s.jurnal("avert", "%s lipseste: %s (incercarea %d din %d)" % (iface, fel, n, len(PAUZE_USB_S)))
		capat = self.s.acum() + ASTEAPTA_PLACA_S
		while self.s.acum() < capat and not self.s.exista(SYS_NET + iface):
			self.s.dormi(1.0)
		if not self.s.exista(SYS_NET + iface):
			self.s.jurnal("avert", "%s nu a aparut in %d s dupa %s" % (iface, int(ASTEAPTA_PLACA_S), fel))
			return fel
		c, t = self._reporneste_placa(iface)
		self.s.jurnal("info", "%s a aparut din nou; am pornit-o, ifdown -f si ifup -f (cod %d) %s" % (iface, c, t))
		return fel


def paznic_viu():
	"""PID of the running network watchdog, or 0."""
	t = _citeste(PID_PAZNIC, 64).strip()
	if t.isdigit() and "HdsPazaWifi" in _citeste("/proc/%s/cmdline" % t, 4096):
		return int(t)
	return 0


def porneste_paznic(program=None):
	"""Network watchdog in its own session, if not already running (enigma2 does not wait for it and does not hold it). Only on
	a receiver (/proc/stb): neither on PC, nor in the enigma2 emulator, where ifup/ifdown would touch the computer's network."""
	if not os.path.isdir(RADACINA_RECEPTOR) or paznic_viu():
		return False
	program = program or os.path.abspath(__file__)
	if program.endswith((".pyc", ".pyo")) and os.path.exists(program[:-1]):
		program = program[:-1]
	if not os.path.exists(program):
		return False
	try:
		subprocess.Popen(list(PYTHON) + [program, "paznic"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
			stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True)
		return True
	except OSError:
		return False


def bucla(paznic=None, ceas_s=CEAS_S):
	"""Network watchdog, until receiver shutdown; 0 without starting if another holds the lock."""
	import fcntl
	try:
		fd = os.open(PID_PAZNIC, os.O_RDWR | os.O_CREAT, 0o644)
		fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
	except (IOError, OSError):
		return 0
	os.ftruncate(fd, 0)
	os.write(fd, ("%d\n" % os.getpid()).encode())
	paznic = paznic or PaznicRetea()
	paznic.s.jurnal("info", "paznicul retelei pornit (pid %d); placi Wi-Fi tinute minte pe USB: %s" % (os.getpid(),
		", ".join("%s pe portul %s" % (n, v[0]) for n, v in sorted(paznic.memorie_usb.items())) or "niciuna"))
	cazut = False
	while True:
		try:
			paznic.tic()
			cazut = False
		except Exception as e:
			if not cazut:
				paznic.s.jurnal("avert", "paznicul retelei: %r" % (e,))
			cazut = True
		time.sleep(ceas_s)


if __name__ == "__main__":
	if sys.argv[1:2] == ["paznic"]:
		sys.exit(bucla() or 0)
	if sys.argv[1:2] == ["o-data"]:
		print(PaznicRetea().tic())
		sys.exit(0)
	print("folosire: HdsPazaWifi.py paznic | o-data")
	sys.exit(1)
