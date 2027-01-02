# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""BlueZ input pairing for TV and web. Full addresses stay inside this module."""
import builtins
from contextlib import contextmanager
import fnmatch
import glob
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time

try:
	from Components import HdsBluetoothRestaurare
except ImportError:
	HdsBluetoothRestaurare = None

_ADDRESS = r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}"
_PRIVATE_ADDRESS = re.compile(r"(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}")
_DEVICE = re.compile(r"^Device (" + _ADDRESS + r")(?:[ \t]+([^\r\n]*))?\r?$", re.M)
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_PROMPT = r"(?:^|[\r\n])(?:\[[^\r\n]*\]#[ \t]*)?"
_HID = ("00001124-", "00001812-")
OMISE = "/var/lib/hdsatelit/btreconnect-omise"


def _inRomana():
	try:
		from Components.Language import language
		return language.getLanguage()[:2] == "ro"
	except Exception:
		return False


def _aceInRepaus(info):
	# A bonded ACE800BT may sleep immediately after pairing. Do not claim it is connected.
	return all(re.search(r"(?m)^\s*" + field + r"\s*$", info) for field in
		("Name: ACE800BT", "Paired: yes", "Bonded: yes", "Trusted: yes", "Connected: no")) and _HID[1] in info.lower()


def _omite(address, omis=True):
	# The disassociation intent is kept separate from the base and BlueZ keys.
	path = os.path.join(OMISE, address.upper().replace(":", ""))
	if omis:
		os.makedirs(OMISE, mode=0o700, exist_ok=True)
		with open(path, "w", encoding="ascii") as f:
			f.write("")
	else:
		try:
			os.unlink(path)
		except FileNotFoundError:
			pass


@contextmanager
def _radioMeniu(director="/run/hds-btreconnect", termen=6.0):
	"""The menu requests the controller; the helper closes its own client before yielding."""
	import fcntl
	os.makedirs(director, exist_ok=True)
	cerere = radio = None
	try:
		cerere = os.open(os.path.join(director, "meniu.lock"), os.O_CREAT | os.O_RDWR, 0o600)
		try:
			fcntl.flock(cerere, fcntl.LOCK_EX | fcntl.LOCK_NB)
		except BlockingIOError:
			raise RuntimeError("radio_busy")
		radio = os.open(os.path.join(director, "radio.lock"), os.O_CREAT | os.O_RDWR, 0o600)
		pana = time.monotonic() + termen
		while True:
			try:
				fcntl.flock(radio, fcntl.LOCK_EX | fcntl.LOCK_NB)
				break
			except BlockingIOError:
				if time.monotonic() >= pana:
					raise RuntimeError("radio_busy")
				time.sleep(0.05)
		yield
	finally:
		# Closing descriptors releases locks even on errors/process shutdown.
		if radio is not None:
			os.close(radio)
		if cerere is not None:
			os.close(cerere)


def _usb_bluetooth(root="/sys/bus/usb/devices", alias_file=None):
	devices = []
	aliases = []
	try:
		alias_file = alias_file or "/lib/modules/%s/modules.alias" % os.uname().release
		with open(alias_file, encoding="ascii") as f:
			for line in f:
				parts = line.split()
				if len(parts) == 3 and parts[0] == "alias" and parts[2] == "btusb" and parts[1].startswith("usb:"):
					aliases.append(parts[1].lower())
	except (AttributeError, OSError, UnicodeError):
		pass
	for path in glob.glob(root + "/*"):
		try:
			def read(name):
				with open(os.path.join(path, name), encoding="ascii") as f:
					return f.read().strip().lower()
			if os.path.isfile(os.path.join(path, "bInterfaceClass")):
				match = (read("bInterfaceClass"), read("bInterfaceSubClass"), read("bInterfaceProtocol")) in (("e0", "01", "01"), ("e0", "01", "04"))
			else:
				match = (read("idVendor"), read("idProduct")) == ("0a5c", "2045")
			if not match:
				match = os.path.basename(os.path.realpath(path + "/driver")) == "btusb"
			if not match and aliases:
				modalias = read("modalias")
				match = any(fnmatch.fnmatchcase(modalias, alias) for alias in aliases)
			if match:
				devices.append(path)
		except (OSError, UnicodeError):
			continue
	return devices


def _builtin_modules():
	try:
		with open("/lib/modules/%s/modules.builtin" % os.uname().release, encoding="ascii") as f:
			return {os.path.basename(line.strip()).split(".ko", 1)[0].replace("-", "_") for line in f}
	except (AttributeError, OSError, UnicodeError):
		return set()


def _load_usb_modules():
	devices = _usb_bluetooth()
	if not devices:
		return "no_controller"
	builtin = _builtin_modules()
	program = shutil.which("modprobe")
	if not program and "btusb" not in builtin:
		return "driver_missing"
	for module in ("btusb", "hidp", "uhid", "hid_generic"):
		if module in builtin or not program:
			continue
		try:
			result = subprocess.run([program, module], stdin=subprocess.DEVNULL,
				stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
			if result.returncode:
				print("[HdsBluetooth] module_load_failed module=%s code=%d" % (module, result.returncode))
				if module == "btusb":
					return "driver_missing"
				# HID requirements depend on the remote's service, not on discovery.
		except (OSError, subprocess.TimeoutExpired):
			print("[HdsBluetooth] module_load_failed module=%s" % module)
			if module == "btusb":
				return "driver_missing"
	# Probe completion is asynchronous, especially when firmware must be loaded.
	for attempt in range(10):
		if glob.glob("/sys/class/bluetooth/hci*"):
			return ""
		time.sleep(0.2)
	bound = any(os.path.basename(os.path.realpath(path + "/driver")) == "btusb" for path in devices)
	return "controller_init" if bound else "adapter_unsupported"


def _(text):
	return getattr(builtins, "_", lambda s: s)(text)


def _clean(text):
	text = _PRIVATE_ADDRESS.sub("", _ANSI.sub("", str(text)))
	return " ".join(text.split())[:80]


def _input(info):
	return any(uuid in info.lower() for uuid in _HID) or bool(re.search(r"Icon: input-", info))


def _device_kind(fields, info):
	# bluetoothctl prints hex values, sometimes followed by decimal in parentheses.
	def number(key):
		value = fields.get(key, "").split()
		if value:
			try:
				return int(value[0], 0)
			except ValueError:
				pass
		return 0

	appearance = number("Appearance")
	cod = number("Class")
	# Peripheral minor class bits 5..2 describe the subtype independently
	# of the keyboard and pointing flags in bits 7..6.
	peripheral = (cod & 0x1f00) == 0x0500
	subtype = cod & 0x3c if peripheral else 0
	if appearance in (0x0180, 0x03ca) or subtype == 0x0c:
		return _("telecomandă")
	if appearance in (0x03c3, 0x03c4) or subtype in (0x04, 0x08):
		return _("controler de jocuri")
	icon = fields.get("Icon")
	if appearance == 0x03c1:
		return _("tastatură")
	if appearance == 0x03c2:
		return _("mouse")
	# The pointing flag alone does not distinguish a mouse from a touchpad.
	flags = cod & 0xc0 if peripheral else 0
	if flags == 0xc0:
		return _("tastatură cu dispozitiv de indicare")
	if flags == 0x40 or icon == "input-keyboard":
		return _("tastatură")
	if icon == "input-mouse":
		return _("mouse")
	if flags == 0x80:
		return _("dispozitiv de indicare")
	if icon == "input-gaming":
		return _("controler de jocuri")
	if peripheral or appearance >> 6 == 0x0f or _input(info):
		return "HID"
	return ""


def _device_label(address, name, info):
	name = _clean(name)
	if name:
		return name, False
	# A name may have arrived between 'devices' and 'info'.
	fields = dict(re.findall(r"^[ \t]*(Alias|Name|Class|Appearance|Icon):[ \t]*([^\r\n]*)", info, re.M))
	name = _clean(fields.get("Alias", "")) or _clean(fields.get("Name", ""))
	if name:
		return name, False
	kind = _device_kind(fields, info)
	label = _("Dispozitiv fără nume")
	if kind:
		label += " (%s)" % kind
	return "%s %s" % (label, address[-5:].upper()), True


def _pair(program, args, timeout, env, display=None):
	# BlueZ skips --agent registration when pair is a command-line argument.
	if len(args) != 2 or args[0] != "pair" or not re.fullmatch(_ADDRESS, args[1]):
		raise ValueError("pair")
	deadline = time.monotonic() + timeout
	condition = threading.Condition()
	state = {"registered": False, "paired": False, "sent": False,
		"failed": False, "closed": False, "controller_missing": False}
	# Interactive bluetoothctl reads and writes history. Keep it out of user files.
	with tempfile.TemporaryDirectory(prefix="hds-bluetooth-") as cache:
		env = dict(env, XDG_CACHE_HOME=cache)
		command = [program, "--agent", "NoInputNoOutput"]
		if display:
			command[-1] = "DisplayOnly"
		p = subprocess.Popen(command,
			stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
		reader = None
		try:
			def read():
				text = ""
				try:
					while True:
						chunk = p.stdout.readline(4096)
						if not chunk:
							break
						text = (text + _ANSI.sub("", chunk.decode("utf-8", "replace")))[-8192:]
						if display:
							code = re.search(r"\[agent\][ \t]+Passkey:[ \t]*([0-9]{6})\b", text)
							if code:
								display(code[1])
						with condition:
							state["registered"] |= bool(re.search(_PROMPT + r"Agent registered(?:\r?\n|$)", text))
							state["paired"] |= state["sent"] and bool(re.search(_PROMPT + r"Pairing successful(?:\r?\n|$)", text))
							state["controller_missing"] |= bool(re.search(_PROMPT + r"No default controller\b", text, re.I))
							state["failed"] |= bool(re.search(_PROMPT + r"(?:Failed\b|No default controller\b|Invalid command\b|Device [^\r\n]+ not available\b)", text, re.I))
							condition.notify_all()
				except (OSError, ValueError):
					with condition:
						state["failed"] = True
				finally:
					with condition:
						state["closed"] = True
						condition.notify_all()

			def wait(key):
				with condition:
					condition.wait_for(lambda: state[key] or state["failed"] or state["closed"],
						timeout=max(0, deadline - time.monotonic()))
					if state["failed"] or (state["closed"] and not state[key]):
						raise RuntimeError("no_controller" if state["controller_missing"] else "bluez")
					if not state[key]:
						raise subprocess.TimeoutExpired(program, timeout)

			reader = threading.Thread(target=read, daemon=True)
			reader.start()
			wait("registered")
			with condition:
				state["sent"] = True
				p.stdin.write(("pair " + args[1] + "\n").encode("ascii"))
				p.stdin.flush()
			wait("paired")
			return 0, "Pairing successful"
		finally:
			if p.poll() is None:
				try:
					p.terminate()
				except ProcessLookupError:
					pass  # The client exited between poll and terminate.
				try:
					p.wait(timeout=1)
				except subprocess.TimeoutExpired:
					p.kill()
					p.wait()
			if reader is not None and reader.ident is not None:
				reader.join(timeout=1)
			p.stdin.close()
			p.stdout.close()


def _run(args, timeout=8, agent=False):
	program = shutil.which("bluetoothctl")
	if not program:
		raise RuntimeError("missing")
	env = dict(os.environ, LC_ALL="C", LANG="C")
	if agent:
		return _pair(program, args, timeout, env, display=agent if callable(agent) else None)
	cmd = [program, "--timeout", str(timeout)] + list(args)
	# No shell, no output in the journal, and a hard limit independent of BlueZ.
	p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
		stderr=subprocess.STDOUT, timeout=timeout + 3, env=env)
	return p.returncode, _ANSI.sub("", p.stdout.decode("utf-8", "replace"))


class Manager:
	def __init__(self, run=None):
		self.run = run or _run
		self.lock = threading.Lock()
		self.busy = False
		self.devices = {}
		self.rows = []
		self.message = ""
		self.ready = False

	def stare(self):
		with self.lock:
			return {"result": True, "ocupat": self.busy, "message": self.message,
				"gata": self.ready, "dispozitive": [dict(r) for r in self.rows]}

	def porneste(self, actiune, ident="", tip="telecomanda"):
		with self.lock:
			if self.busy:
				return {"result": False, "message": _("Bluetooth lucrează acum. Așteaptă să termine.")}
			if actiune not in ("citeste", "cauta", "asociaza", "dezasociaza"):
				return {"result": False, "message": _("Comandă Bluetooth necunoscută.")}
			address = self.devices.get(ident)
			if actiune in ("asociaza", "dezasociaza") and not address:
				return {"result": False, "message": _("Dispozitivul nu mai este în listă. Caută din nou.")}
			self.busy = True
			self.message = _("Se caută dispozitive Bluetooth, cel mult 20 de secunde...") if actiune == "cauta" else _("Se verifică legătura Bluetooth...")
		try:
			threading.Thread(target=self._lucreaza, args=(actiune, address, tip), daemon=True).start()
		except Exception:
			with self.lock:
				self.busy = False
				self.message = _("Bluetooth nu a putut porni. Încearcă din nou.")
			return {"result": False, "message": self.message}
		return {"result": True}

	def _cere(self, args, timeout=8, agent=False):
		code, output = self.run(args, timeout=timeout, agent=agent)
		if re.search(_PROMPT + r"(?:No default controller|No controller available)\b", output, re.I):
			raise RuntimeError("no_controller")
		if code != 0 or re.search(_PROMPT + r"(?:Failed\b|Invalid command\b|Device " + _ADDRESS + r" not available\b)", output, re.I):
			raise RuntimeError("bluez")
		return output

	def _controler(self):
		code, output = self.run(["list"])
		if code == 0 and re.search(r"^Controller " + _ADDRESS + r"\b", output, re.M):
			cause = _load_usb_modules()
			if cause in ("driver_missing", "hid_driver_missing"):
				raise RuntimeError(cause)
			return
		cause = _load_usb_modules()
		code, output = self.run(["list"])
		if cause == "hid_driver_missing":
			raise RuntimeError(cause)
		if not re.search(r"^Controller " + _ADDRESS + r"\b", output, re.M):
			if code and "controller" not in output.lower():
				raise RuntimeError("bluez")
			raise RuntimeError(cause or "controller_init")

	def _lista(self):
		output = self._cere(["devices"])
		devices, rows = {}, []
		with self.lock:
			old = {v: k for k, v in self.devices.items()}
		for address, name in _DEVICE.findall(output)[:32]:
			try:
				info = self._cere(["info", address], timeout=3)
			except (RuntimeError, OSError, subprocess.TimeoutExpired):
				continue  # A device can disappear while the scan results are read.
			# Some LE remotes publish their HID service only after pairing.
			if not _input(info) and ("UUID:" in info or "Paired: yes" in info):
				continue
			ident = old.get(address) or secrets.token_hex(12)
			devices[ident] = address
			label, unnamed = _device_label(address, name, info)
			row = {"id": ident, "nume": label,
				"asociata": bool(re.search(r"Paired: yes", info)),
				"conectata": bool(re.search(r"Connected: yes", info))}
			if unnamed:
				row["fara_nume"] = True
			rows.append(row)
		with self.lock:
			self.devices, self.rows = devices, rows
			self.ready = True

	def _verifica_hid(self, info):
		# A name or an input icon does not establish a transport. A dual-service
		# remote can still use classic HID when UHID or LE is unavailable.
		services = "\n".join(re.findall(r"^\s*UUID:[ \t]*([^\r\n]+)", info, re.M | re.I)).lower()
		if _HID[1] not in services or _HID[0] in services:
			return
		if not os.path.exists("/dev/uhid"):
			raise RuntimeError("le_uhid_missing")
		controller = self._cere(["show"])
		# HCI versions before Bluetooth 4.0 cannot offer LE. A newer version
		# alone does not prove LE support; missing properties remain unknown.
		version = re.search(r"^\s*Version:[ \t]*(0x[0-9a-f]+|[0-9]+)\b", controller, re.M | re.I)
		if version and int(version.group(1), 16 if version.group(1).lower().startswith("0x") else 10) < 6:
			raise RuntimeError("le_unavailable")

	def _arataCod(self, code):
		with self.lock:
			self.message = _("Tastează %s pe tastatura Bluetooth și apasă ENTER.") % code

	def _lucreaza(self, actiune, address, tip="telecomanda"):
		if actiune in ("cauta", "asociaza"):
			try:
				with _radioMeniu():
					self._lucreazaRadio(actiune, address, tip)
			except (OSError, RuntimeError) as error:
				with self.lock:
					self.message = _("Reconectarea Bluetooth nu a eliberat controlerul. Încearcă din nou după câteva secunde.")
					self.busy = False
				print("[HdsBluetooth] radio=%s" % type(error).__name__)
		else:
			self._lucreazaRadio(actiune, address, tip)

	def _lucreazaRadio(self, actiune, address, tip="telecomanda"):
		try:
			self._controler()
			if HdsBluetoothRestaurare is not None:
				HdsBluetoothRestaurare.importa()
			if actiune == "cauta":
				self._cere(["power", "on"])
				# The discovery session belongs to this short lived client only.
				self._cere(["scan", "on"], timeout=20)
			elif actiune == "asociaza":
				inRepaus = False
				_omite(address, False)
				info = self._cere(["info", address], timeout=3)
				self._verifica_hid(info)
				if not re.search(r"Paired: yes", info):
					self._cere(["pair", address], timeout=35, agent=self._arataCod if tip == "tastatura" else True)
					info = self._cere(["info", address], timeout=3)
					if not re.search(r"Paired: yes", info):
						raise RuntimeError("pair")
					if HdsBluetoothRestaurare is not None:
						HdsBluetoothRestaurare.perecheNoua()
					self._verifica_hid(info)
				if not _input(info):
					raise RuntimeError("not_input")
				try:
					self._cere(["trust", address])
				except RuntimeError as e:
					if str(e) != 'bluez': raise
					raise RuntimeError('trust')
				if not re.search(r"Connected: yes", info):
					try:
						self._cere(["connect", address], timeout=15)
					except RuntimeError as err:
						if str(err) != "bluez" or "Name: ACE800BT" not in info:
							raise
				info = self._cere(["info", address], timeout=3)
				if not re.search(r"Connected: yes", info):
					if not _aceInRepaus(info):
						raise RuntimeError("connect")
					inRepaus = True
			elif actiune == "dezasociaza":
				_omite(address)
				try:
					self._cere(["remove", address])
					if any(a.upper() == address.upper() for a, name in _DEVICE.findall(self._cere(["devices"]))):
						raise RuntimeError("remove")
				except Exception:
					_omite(address, False)
					raise
				if HdsBluetoothRestaurare is not None:
					HdsBluetoothRestaurare.perecheNoua()
			self._lista()
			if glob.glob("/sys/class/input/event*/device/name"):
				from Components.HdsBluetoothTaste import aplica
				aplica()
			if actiune == "asociaza":
				if inRepaus:
					message = _("Telecomanda ACE800BT este asociată. Apasă o tastă pentru reconectare.")
					if message.startswith("Telecomanda") and not _inRomana():
						# this text comes with a correction, which cannot bring catalogues: English where they do not have it
						message = "The ACE800BT remote is paired. Press a key on it to reconnect."
				elif tip == "controler":
					message = _("Controlerul este asociat și conectat. Butoanele lui merg acum ca o telecomandă (ALBASTRU: tastele lui).")
				else:
					message = _("Tastatura este asociată și conectată.") if tip == "tastatura" else _("Telecomanda este asociată și conectată.")
			elif actiune == "dezasociaza":
				message = _("Dispozitivul Bluetooth a fost dezasociat. Poți asocia altul.")
			elif self.rows:
				if tip == "controler":
					message = _("Alege controlerul pentru asociere.")
				else:
					message = _("Alege tastatura pentru asociere.") if tip == "tastatura" else _("Alege telecomanda pentru asociere.")
			elif tip == "controler":
				message = _("Nu am găsit niciun controler. PS4: SHARE + PS, PS5: CREATE + PS, ținute până clipește repede lumina; Xbox: butonul de asociere. Apoi caută din nou.")
			else:
				message = _("Nu am găsit nicio tastatură. Pune tastatura în modul de asociere și pornește căutarea.") if tip == "tastatura" else _("Nu am găsit nicio telecomandă. Pune telecomanda în modul de asociere și pornește căutarea.")
		except Exception as error:
			cause = str(error) if isinstance(error, RuntimeError) else "bluez"
			messages = {
				"no_controller": _("Nu este disponibil niciun controler Bluetooth. Imaginea nu a detectat un adaptor activ."),
				"driver_missing": _("Adaptorul Bluetooth USB este detectat, dar driverul nu a putut fi încărcat. Lipsesc modulele necesare sau nu corespund nucleului. Reparăm suportul în imagine."),
				"hid_driver_missing": _("Controlerul Bluetooth este disponibil, dar lipsesc driverele HID pentru telecomandă. Reparăm pachetele necesare în imagine."),
				"le_uhid_missing": _("Telecomanda folosește Bluetooth LE, dar suportul UHID nu este disponibil pe receptor."),
				"le_unavailable": _("Telecomanda folosește Bluetooth LE, dar adaptorul activ nu oferă LE."),
				"adapter_unsupported": _("Adaptorul Bluetooth USB este detectat, dar driverul imaginii nu îl recunoaște. Reparăm suportul pentru acest adaptor în imagine."),
				"controller_init": _("Driverul Bluetooth este încărcat, dar controlerul nu a pornit. Verificăm inițializarea și firmware-ul în imagine."),
				"missing": _("Programul Bluetooth lipsește din imagine. Reparăm pachetele necesare."),
				"not_input": _("Dispozitivul asociat nu oferă funcția de telecomandă Bluetooth."),
				"trust": _("Telecomanda s-a asociat, dar permisiunea de reconectare nu s-a putut salva. Încearcă asocierea din nou."),
			}
			print("[HdsBluetooth] action=%s cause=%s" % (actiune, cause if cause in messages or cause in ("pair", "connect", "bluez") else "bluez"))
			message = messages.get(cause) or _("Bluetooth nu răspunde sau asocierea nu a reușit. Pune telecomanda în modul de asociere și caută din nou.")
			with self.lock:
				self.ready = False
				self.devices, self.rows = {}, []
		finally:
			with self.lock:
				self.message = message
				self.busy = False


manager = Manager()
