# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsWlan.py: logica ecranelor Wi-Fi (Screens/WlanSetup.py), aceeasi pe televizor si in interfata web
# (Plugins/Extensions/HdsWebControl/retea_web.py, pagina /network):
# - textele securitatii, ale motivelor de refuz al parolei si ale starii legaturii (securityText, reasonText, stateText),
#   randurile ecranului "WiFi status" (statusLines) si reteaua la care e legata placa acum (connectedSsid);
# - ConectareWlan: conectarea la o retea (inainte in WlanConnectScreen): setarile vechi tinute minte, blocul retelei
#   scris in wpa_supplicant.conf, placa pornita din nou, asteptarea legaturii (30 s) si a adresei IP (20 s) si, la esec
#   sau la renuntare, setarile vechi puse inapoi. Ecranul si pagina web primesc textul de aratat (`show`) si sfarsitul
#   (`finished(result)`); parola sta numai pana se face blocul retelei, nu se scrie in jurnal si nu se arata.
# Comenzile le dau WlanControl (wpa_cli, wpa_supplicant) si iNetwork (ifdown / ifup), fara shell, pe consola enigma2.
#
# Modulul nu importa nimic din enigma2 la incarcare (WlanControl, eTimer si iNetwork se iau la folosire), ca probele de
# pe PC sa-l incarce cu module false.

import os
import time

from Components import WlanTools

INTERFACES_FILE = "/etc/network/interfaces"
ASSOCIATE_TIMEOUT = 30
ADDRESS_TIMEOUT = 20
POLL_MS = 1000
OPERATION_TIMEOUT = 30
RESTORE_TIMEOUT = 20


def securityText(security):
	return {
		WlanTools.SECURITY_OPEN: _("Open"),
		WlanTools.SECURITY_OWE: _("Open, encrypted"),
		WlanTools.SECURITY_WEP: _("WEP, not supported"),
		WlanTools.SECURITY_WPA: "WPA",
		WlanTools.SECURITY_WPA2: "WPA2",
		WlanTools.SECURITY_WPA2_WPA3: "WPA2/WPA3",
		WlanTools.SECURITY_WPA3: "WPA3",
		WlanTools.SECURITY_ENTERPRISE: _("Enterprise, not supported"),
	}.get(security, security)


def reasonText(reason):
	return {
		"Parola Wi-Fi poate avea cel mult 63 de octeți în UTF-8.": _("Parola Wi-Fi poate avea cel mult 63 de octeți în UTF-8."),
		"Numele rețelei Wi-Fi trebuie să aibă între 1 și 32 de octeți.": _("Numele rețelei Wi-Fi trebuie să aibă între 1 și 32 de octeți."),
		"This kind of network security is not supported": _("This kind of network security is not supported"),
		"The password may only contain letters, digits and the usual signs": _("The password may only contain letters, digits and the usual signs"),
		"The password must have at least 8 characters": _("The password must have at least 8 characters"),
		"The password may have at most 63 characters": _("The password may have at most 63 characters"),
		"For WPA3 the password may not contain quotes or backslashes": _("For WPA3 the password may not contain quotes or backslashes"),
	}.get(reason, reason)


def stateText(state):
	return {
		"COMPLETED": _("connected"),
		"SCANNING": _("searching"),
		"ASSOCIATING": _("connecting"),
		"ASSOCIATED": _("connecting"),
		"AUTHENTICATING": _("connecting"),
		"4WAY_HANDSHAKE": _("checking the password"),
		"GROUP_HANDSHAKE": _("checking the password"),
		"DISCONNECTED": _("not connected"),
		"INACTIVE": _("not connected"),
		"INTERFACE_DISABLED": _("adapter switched off"),
	}.get(state, state or _("unknown"))


# securitatile pe care le poate avea o retea ascunsa, in ordinea alegerii de pe televizor
HIDDEN_SECURITY = (WlanTools.SECURITY_WPA2, WlanTools.SECURITY_WPA2_WPA3, WlanTools.SECURITY_WPA3, WlanTools.SECURITY_WPA,
	WlanTools.SECURITY_OPEN)


def connectedSsid(status):
	"""SSID-ul (octeti) retelei la care e legata placa, sau None (din wpa_cli status)."""
	if status.get("wpa_state") == "COMPLETED":
		return WlanTools.decodeSsid(status.get("ssid", ""))
	return None


def nivelProc(iface, cale="/proc/net/wireless"):
	"""Puterea semnalului (dBm) din /proc/net/wireless, pentru placile care nu raspund la signal_poll; None altfel."""
	return WlanTools.procWirelessLevel(iface, cale)


def statusLines(status, values, nivel=None):
	"""Randurile ecranului "WiFi status" din wpa_cli status si signal_poll. `nivel`: dBm din /proc/net/wireless (nivelProc),
	folosit cand signal_poll nu da RSSI (unele drivere raspund FAIL): puterea semnalului se vede si atunci."""
	lines = []
	if status.get("ssid"):
		lines.append(_("Network: %s") % WlanTools.ssidName(WlanTools.decodeSsid(status["ssid"])))
	lines.append(_("State: %s") % stateText(status.get("wpa_state", "")))
	rssi = values.get("RSSI", "")
	if not rssi.lstrip("-").isdigit() and nivel is not None and status.get("wpa_state") == "COMPLETED":
		rssi = str(int(nivel))
	if rssi.lstrip("-").isdigit():
		lines.append(_("Signal: %s dBm (%d%%)") % (rssi, WlanTools.signalPercent(int(rssi))))
	if values.get("LINKSPEED"):
		lines.append(_("Speed: %s Mbit/s") % values["LINKSPEED"])
	frequency = status.get("freq") or values.get("FREQUENCY") or ""
	if frequency.isdigit() and WlanTools.band(int(frequency)):
		lines.append(_("Band: %s GHz") % WlanTools.band(int(frequency)))
	if status.get("key_mgmt"):
		lines.append(_("Security: %s") % status["key_mgmt"])
	if status.get("ip_address"):
		lines.append(_("IP address: %s") % status["ip_address"])
	return lines


def readBytes(path):
	try:
		with open(path, "rb") as f:
			return f.read()
	except (IOError, OSError):
		return None


def writeBack(path, data, private):
	"""puts a file back exactly as it was (None = it did not exist); True on success"""
	try:
		if data is None:
			if os.path.exists(path):
				os.unlink(path)
			return True
		tmp = path + ".tmp"
		fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600 if private else 0o644)
		try:
			rest = data
			while rest:
				rest = rest[os.write(fd, rest):]
			os.fsync(fd)
		finally:
			os.close(fd)
		os.replace(tmp, path)
		return True
	except (IOError, OSError) as err:
		print("[WlanSetup] restoring %s failed: %s" % (path, err.strerror or err))
		return False


class ConectareWlan(object):
	"""Conectarea placii `iface` la reteaua `ssid` (octeti). `show(text)` primeste fiecare text de aratat, `finished(result)`
	sfarsitul (True conectat, False nu; setarile vechi sunt atunci inapoi). `running` e True cat se lucreaza, `result`
	e None pana la sfarsit. Pentru probe: `network` (iNetwork), `control` (fabrica WlanControl), `timer` (fabrica eTimer),
	`interfaces` (calea lui /etc/network/interfaces)."""

	def __init__(self, iface, ssid, security, password, hidden=False, show=None, finished=None, network=None,
			control=None, timer=None, interfaces=None):
		if control is None:
			from Components.WlanControl import WlanControl as control
		if timer is None:
			from enigma import eTimer as timer
		self.iface = iface
		self.ssid = ssid
		self.name = WlanTools.ssidName(ssid)
		self.security = security
		self.password = password
		self.hidden = hidden
		self.show = show or (lambda text: None)
		self.finished = finished or (lambda result: None)
		self.network = network
		self.interfaces = interfaces or INTERFACES_FILE
		self.result = None
		self.running = False
		self.closed = False
		self.pending = False
		self.phase = ""
		self.seconds = 0
		self.reason = ""
		self.text = ""
		self.address = ""
		self.backup = {}
		self._wpa2_tried = False
		self._generation = 0
		self._started = False
		self._restoring = False
		self._changed = False
		self._phaseStarted = time.monotonic()
		self._controlFactory = control
		self._networkId = None
		self._staleAddresses = set()
		self._addressCleared = False
		self._finalConf = ""
		self.oldUp = self.oldDhcp = self.oldConfigStrings = None
		self.control = control(iface)
		self.timer = timer()
		self.timer.callback.append(self.poll)

	def net(self):
		if self.network is None:
			from Components.Network import iNetwork
			self.network = iNetwork
		return self.network

	def setText(self, text):
		self.text = text
		if not self.closed:
			self.show(text)

	def enterPhase(self, phase):
		self._generation += 1
		self.phase = phase
		self.seconds = 0
		self.pending = False
		self._phaseStarted = time.monotonic()

	def guarded(self, callback, restoring=False):
		"""Each continuation belongs to one phase and may run only once."""
		generation = self._generation
		called = [False]
		def done(*args):
			if called[0] or generation != self._generation or self.result is not None:
				return
			if self.closed and not restoring:
				return
			called[0] = True
			callback(*args)
		return done

	def stop(self):
		"""Detach the UI, but finish rollback of an unfinished transaction."""
		self.closed = True
		if self.running:
			self.fail(_("Cancelled."))
		elif not self._restoring:
			self._generation += 1
			self.timer.stop()
			self.control.stop()

	def begin(self):
		if self.closed or self._started:
			return
		self._started = True
		net = self.net()
		self.running = True
		self.setText(_("Saving the settings for %s...") % self.name)
		self.oldUp = net.getAdapterAttribute(self.iface, "up")
		self.oldDhcp = net.getAdapterAttribute(self.iface, "dhcp")
		self.oldConfigStrings = net.getAdapterAttribute(self.iface, "configStrings")
		for path in (WlanTools.SUPPLICANT_CONF, self.interfaces):
			self.backup[path] = readBytes(path)
		password, self.password = self.password, None
		try:
			block = WlanTools.networkBlock(self.ssid, self.security, password, self.hidden)
		except ValueError as err:
			self.fail(reasonText(str(err)), restore=False)
			return
		del password
		old = self.backup[WlanTools.SUPPLICANT_CONF]
		self._finalConf = WlanTools.updateConf(old.decode("utf-8", "surrogateescape") if old else "", self.ssid, block)
		if not WlanTools.writeConfAtomic(WlanTools.SUPPLICANT_CONF, WlanTools.connectionConf(self._finalConf, self.ssid)):
			self.fail(_("The WiFi settings could not be saved."), restore=False)
			return
		self._changed = True
		driver = WlanTools.getWlanDriver(self.iface) or "nl80211"
		net.setAdapterAttribute(self.iface, "up", True)
		if self.oldDhcp is None:
			net.setAdapterAttribute(self.iface, "dhcp", True)
		net.setAdapterAttribute(self.iface, "configStrings", WlanTools.interfaceLines(driver))
		try:
			net.writeNetworkConfig()
		except (IOError, OSError):
			self.fail(_("The network settings could not be saved."))
			return
		self.setText(_("Starting WiFi on %s...") % self.iface)
		self.enterPhase("snapshot")
		self.timer.start(POLL_MS, False)
		self.control.status(self.guarded(self.beforeDown))

	def beforeDown(self, status):
		if status.get("ip_address"):
			self._staleAddresses.add(status["ip_address"])
		self.startInterface()

	def startInterface(self):
		self.enterPhase("down")
		self.net().deactivateInterface(self.iface, self.guarded(self.deactivated))

	def deactivated(self, ok=True):
		if self.closed or not self.running:
			return
		if not ok:
			self.fail(_("Could not connect to %s. Check the password and the signal.") % self.name)
			return
		self.enterPhase("clear-address")
		self.control.addressCleared(self.guarded(self.cleared))

	def cleared(self, empty):
		self._addressCleared = bool(empty)
		self.enterPhase("up")
		self.net().activateInterface(self.iface, self.guarded(self.activated))

	def activated(self, ok=True):
		if self.closed or not self.running:
			return
		if not ok:
			self.fail(_("Could not connect to %s. Check the password and the signal.") % self.name)
			return
		self.enterPhase("select")
		self.control.selectNetwork(self.ssid, self.guarded(self.selected))

	def selected(self, identity):
		if identity is None:
			self.fail(_("Could not connect to %s. Check the password and the signal.") % self.name)
			return
		self._networkId = str(identity)
		self.enterPhase("associate")

	def poll(self):
		if self.result is not None or not (self.running or self._restoring):
			return
		self.seconds += 1
		elapsed = max(self.seconds, time.monotonic() - self._phaseStarted)
		limit = (ADDRESS_TIMEOUT if self.phase == "address" else
			ASSOCIATE_TIMEOUT if self.phase == "associate" else
			RESTORE_TIMEOUT if self._restoring else OPERATION_TIMEOUT)
		if elapsed >= limit:
			if self._restoring:
				self.reason += "\n" + _("The previous settings could not be written back completely.")
				self.finishFailed()
			elif self.phase == "associate" and self.retryWpa2():
				pass
			elif self.phase == "address":
				self.fail(_("Connected to %s, but no IP address was received.") % self.name)
			else:
				self.fail(_("Could not connect to %s. Check the password and the signal.") % self.name)
			return
		if self.closed or not self.running or self.pending or self.phase not in ("associate", "address"):
			return
		self.pending = True
		self.control.status(self.guarded(self.gotStatus))

	def gotStatus(self, status):
		self.pending = False
		if self.closed or not self.running:
			return
		state = status.get("wpa_state", "")
		matched = (state == "COMPLETED" and connectedSsid(status) == self.ssid and
			self._networkId is not None and status.get("id") == self._networkId)
		address = status.get("ip_address")
		if not matched:
			if address:
				self._staleAddresses.add(address)
				self._addressCleared = False
			self.setText(_("Connecting to %s (%d s)...") % (self.name, self.seconds))
			# Keep the address deadline when association is lost; repeated old statuses must not extend it.
			if self.phase == "associate" and self.seconds >= ASSOCIATE_TIMEOUT:
				if not self.retryWpa2():
					self.fail(_("Could not connect to %s. Check the password and the signal.") % self.name)
			return
		if self.phase == "associate":
			self.enterPhase("address")
		if not address:
			self._addressCleared = True
		if address and (address not in self._staleAddresses or self._addressCleared or self.oldDhcp is False):
			self.succeed(address)
		elif self.seconds >= ADDRESS_TIMEOUT:
			self.fail(_("Connected to %s, but no IP address was received.") % self.name)
		else:
			self.setText(_("Connected to %s, waiting for an IP address (%d s)...") % (self.name, self.seconds))

	def retryWpa2(self):
		if self.security != WlanTools.SECURITY_WPA2_WPA3 or self._wpa2_tried:
			return False
		self._wpa2_tried = True
		try:
			if self._finalConf:
				text = WlanTools.wpa2Fallback(self._finalConf, self.ssid)
			else:
				with open(WlanTools.SUPPLICANT_CONF, encoding="utf-8") as stream:
					text = WlanTools.wpa2Fallback(stream.read(), self.ssid)
			if text is None or not WlanTools.writeConfAtomic(WlanTools.SUPPLICANT_CONF, WlanTools.connectionConf(text, self.ssid)):
				return False
		except OSError:
			return False
		self._finalConf = text
		self._networkId = None
		self._addressCleared = False
		if self.control is not None:
			self.control.stop()
			self.control = self._controlFactory(self.iface)
		self.setText(_("Trying WPA2 on %s...") % self.name)
		self.startInterface()
		return True

	def succeed(self, address):
		if self.closed or not self.running or self.result is not None:
			return
		if not WlanTools.writeConfAtomic(WlanTools.SUPPLICANT_CONF, self._finalConf):
			self.fail(_("The WiFi settings could not be saved."))
			return
		self.running = False
		self._generation += 1
		self.timer.stop()
		self.control.stop()
		self.result = True
		self.address = address
		self.net().getInterfaces()
		self.setText(_("Connected to %s.\nIP address: %s") % (self.name, address))
		self.finished(True)

	def cancel(self):
		"""Rosu cat se lucreaza: setarile vechi inapoi."""
		if self.running:
			self.fail(_("Cancelled."))

	def fail(self, reason, restore=True):
		if self.result is not None or self._restoring:
			return
		self.running = False
		self._generation += 1
		self.control.stop()
		self.reason = reason
		if not restore or not self._changed:
			self.finishFailed()
			return
		self._restoring = True
		self.enterPhase("restore-down")
		self.timer.start(POLL_MS, False)
		self.setText(reason + "\n" + _("Restoring the previous settings..."))
		ok = True
		for path, data in self.backup.items():
			ok = writeBack(path, data, path == WlanTools.SUPPLICANT_CONF) and ok
		self.restoreAttribute("up", self.oldUp)
		self.restoreAttribute("dhcp", self.oldDhcp)
		self.restoreAttribute("configStrings", self.oldConfigStrings)
		if not ok:
			self.reason += "\n" + _("The previous settings could not be written back completely.")
		self.net().deactivateInterface(self.iface, self.guarded(self.restoredDown, restoring=True))

	def restoreAttribute(self, name, value):
		if value is None:
			self.net().removeAdapterAttribute(self.iface, name)
		else:
			self.net().setAdapterAttribute(self.iface, name, value)

	def restoredDown(self, ok=True):
		if not ok:
			self.reason += "\n" + _("The previous settings could not be written back completely.")
		if self.oldUp is True:
			self.enterPhase("restore-up")
			self.net().activateInterface(self.iface, self.guarded(self.restoredUp, restoring=True))
		else:
			self.restoredUp()

	def restoredUp(self, ok=True):
		self.finishFailed(_("The previous settings are back.") if ok else
			_("The previous settings could not be written back completely."))

	def finishFailed(self, extra=""):
		if self.result is not None:
			return
		self._restoring = False
		self._generation += 1
		self.timer.stop()
		self.result = False
		self.setText(self.reason + ("\n" + extra if extra else ""))
		if not self.closed:
			self.finished(False)
