# Modified by moneasoftware.com and hdsatelit.com, 2026
import os
import platform
import re

try:
	from enigma import eDVBResourceManager
	_can_measure = eDVBResourceManager.getInstance().canMeasureFrontendInputPower()
except Exception:
	_can_measure = False

from Tools.Directories import fileExists, resolveFilename, SCOPE_PLUGINS
from Tools.HardwareInfo import HardwareInfo, getModelName

SystemInfo = { }
# Receivers with a package of their own: Go needs Linux 3.2 and has no SH4 port, ZeroTier is built for the same processors.
_arhitectura = platform.machine().lower() if platform.system() == 'Linux' else ''
SystemInfo['HdsZeroTier'] = _arhitectura in ('arm', 'armv5l', 'armv6l', 'armv7l', 'armv8l', 'aarch64', 'mips', 'mipsel')
SystemInfo['HdsTailscale'] = SystemInfo['HdsZeroTier'] and not re.match(r'2\.|3\.[01]\D', platform.release())
try:
	from enigma import eFCCServiceManager
	SystemInfo["FastChannelChange"] = eFCCServiceManager.getInstance().isAvailable()
except (ImportError, AttributeError):
	SystemInfo["FastChannelChange"] = False
SystemInfo["HdsIrCodeSet"] = getModelName() in ("hd51", "ax51", "mutant51") and os.path.exists("/proc/stb/ir/rc/type")

#FIXMEE...
def getNumVideoDecoders():
	idx = 0
	while fileExists("/dev/dvb/adapter0/video%d"%(idx), 'f'):
		idx += 1
	return idx

SystemInfo["NumVideoDecoders"] = getNumVideoDecoders()
# No model is enabled until the four-window driver path passes hardware tests.
from Components.HdsQuadPip import capabilitati as _hdsQuadPipCapabilitati
SystemInfo["HdsQuadPip"] = _hdsQuadPipCapabilitati()["disponibil"]
SystemInfo["CanMeasureFrontendInputPower"] = _can_measure


def countFrontpanelLEDs():
	leds = 0
	if fileExists("/proc/stb/fp/led_set_pattern"):
		leds += 1

	while fileExists("/proc/stb/fp/led%d_pattern" % leds):
		leds += 1

	return leds

SystemInfo["NumFrontpanelLEDs"] = countFrontpanelLEDs()
SystemInfo["FrontpanelDisplay"] = fileExists("/dev/dbox/oled0") or fileExists("/dev/dbox/lcd0")
SystemInfo["FrontpanelDisplayGrayscale"] = fileExists("/dev/dbox/oled0")
# Plugins can query before InitLcd. We read the instance already created by
# Enigma2; detection does not open another device from Python.
try:
	from enigma import eDBoxLCD
	_afisaj_nativ = eDBoxLCD.getInstance()
	SystemInfo["Display"] = bool(_afisaj_nativ is not None and _afisaj_nativ.detected())
except Exception:
	SystemInfo["Display"] = False
SystemInfo["DeepstandbySupport"] = HardwareInfo().get_device_name() != "dm800"
# Manufacturer functions appear only with the package installed in the model image.
def _functieImagine(nume):
	try:
		from Components.HdsFunctiiImagine import disponibil
		return disponibil(nume)
	except Exception as eroare:
		print("[SystemInfo] HdsFunctiiImagine (%s): %r" % (nume, eroare))
		return False


SystemInfo["HdsVfdProducator"] = _functieImagine("afisaj")
SystemInfo["HdsCodTelecomanda"] = _functieImagine("telecomanda")
# HasH265Encoder si HasTranscoding: pe model, la pasul 5 de mai jos (profilul masinii si codorul placii), nu fixe.


try:
	_device_name = getModelName()
except Exception:
	_device_name = ""

SystemInfo["model"] = _device_name or "viper4k"
SystemInfo["boxtype"] = _device_name or "viper4k"

# SoC brand/model/family/display kernel (previously hardcoded as "Amiko"/"Viper 4K"/"hisilicon"/"4.4.35",
# unconditionally -- on a second receiver, with a different brand/SoC/architecture, it would have displayed
# incorrectly wherever these SystemInfo keys are read, including SystemInfo["ArchIsARM"], used by stock
# Enigma2 code for architecture-dependent UI logic (ARM vs MIPS). Real detection, same pattern already used
# in HdsStartWizard/BoxInfo (Components.About, about.getReceiverName()/getChipset()) -- without
# circular import, About.py does not import SystemInfo.
try:
	from Components.About import about as _about
	_marca = _about.getBrand()
	_modelul = _about.getModel()
	_chipset_text = _about.getChipset() or ""
	_kernel_text = _about.getKernelVersionString()
	# Build name from model rules (/etc/hdsatelit-model), fallback when the driver does not provide a name.
	_about_mb = _about.valoareDinReguli("machinebuild")
except Exception:
	_marca = ""
	_modelul = ""
	_chipset_text = ""
	_kernel_text = ""
	_about_mb = ""

SystemInfo["brand"] = _marca
SystemInfo["displaybrand"] = _marca or "HD Satelit"
SystemInfo["displaymodel"] = _modelul or "HD Satelit"
SystemInfo["distro"] = "hdsatelit"
SystemInfo["displaydistro"] = "HD Satelit"
SystemInfo["displaytype"] = ""
# Machine for plugins (machinebuild, model, boxtype): first the one from image rules (/etc/hdsatelit-model: viper4kv20,
# viper4kv30, viper4kv40...), because the board driver writes an old Dreambox name ("dm8000") to /proc/stb/info/model,
# and a plugin would think it is running on a different receiver. The
# raw name from HardwareInfo remains for hardware consumers.
SystemInfo["machinebuild"] = _device_name or _about_mb or "unknown"
SystemInfo["model"] = SystemInfo["machinebuild"]
SystemInfo["boxtype"] = SystemInfo["machinebuild"]
SystemInfo["socfamily"] = "hisilicon" if "hisilicon" in _chipset_text.lower() else ""
try:
	_arhitectura = os.uname().machine.lower()
except Exception:
	_arhitectura = ""
SystemInfo["architecture"] = _arhitectura
SystemInfo["ArchIsARM"] = int(_arhitectura.startswith(("arm", "aarch64")))
# Build base version, for plugins that display it (foreign web interfaces: "OE version"). A foreign name with version
# 5.5 was hardcoded, which is incorrect: the image is built on base 6.0 since 0.7.0. If
# /usr/lib/enigma.info ever contains oe=, the value there takes precedence.
SystemInfo["oe"] = "6.0"
try:
	with open("/usr/lib/enigma.info") as _f:
		for _rand in _f:
			if _rand.startswith("oe="):
				_oe = _rand.split("=", 1)[1].strip().strip("'\"")
				if _oe:
					SystemInfo["oe"] = _oe
except (IOError, OSError):
	pass
# Image version from /etc/image-version ("0.6.7"), same as in About; no separate build number, so
# plugins that concatenate them ("version.build") show only the version.
try:
	_versiune_imagine = _about.getImageVersionString().split(" ")[0]
except Exception:
	_versiune_imagine = ""
SystemInfo["imageversion"] = _versiune_imagine if _versiune_imagine[:1].isdigit() else ""
SystemInfo["imagebuild"] = ""
SystemInfo["driversdate"] = "2026-09-16"
SystemInfo["kernel"] = _kernel_text or "unknown"

# 0.2.6: The HDSatelit skin panel (hdsatelit-skin package,
# Plugins/Extensions/HdsSkinSetari) has its entry in Settings > Interface and appearance (data/menu.xml,
# requires="HdsSkinSetari"); without the skin package, the entry is hidden instead of crashing on open.
SystemInfo["HdsSkinSetari"] = fileExists(resolveFilename(SCOPE_PLUGINS, "Extensions/HdsSkinSetari/ecrane.py"))
# 0.3.2: SystemInfo["HdsSubtitleDownloader"] removed: subtitle downloading is in the image (Components/HdsSubtitrariInternet),
# the hds_descarcare_subtitrari entry in data/menu.xml no longer requires
# it. VPN (Components/HdsVpn.py) only with its programs in the image (openvpn or wg, since 0.4.0; same paths as
# HdsVpn.PROGRAM_OPENVPN and HdsVpn.PROGRAM_WG, same rule as HdsVpn.disponibil()): without them, the menu entry
# (data/menu.xml, requires="HdsVpn"), the /vpn web page, startup from mytest.py, and browser prefix are missing, and the
# module does not even load.
SystemInfo["HdsVpn"] = os.access("/usr/sbin/openvpn", os.X_OK) or os.access("/usr/bin/wg", os.X_OK)
# "Decode later" recordings (Components/HdsDecodare.py) only with the decoding program on the receiver (same path as
# HdsDecodare.CALE_PROGRAM): without it, the rows in setup.xml (requires="HdsDecodare") and /settings are missing.
SystemInfo["HdsDecodare"] = os.access("/usr/bin/hds-decodare", os.X_OK)
# DAB+ radio via USB (data/menu.xml, requires="HdsDabUsb"; 10.11.2026, 0.7.3): the row and page in the web menu only with the
# DabTerestru plugin installed (same path as Components/HdsDabUsb.PLUGIN). Its packages are not yet in the feed, so the row no longer
# leads to a screen that has nothing to install; the condition will be removed when the packages are in the feed and tested.
SystemInfo["HdsDabUsb"] = os.path.isfile("/usr/lib/enigma2/python/Plugins/Extensions/DabTerestru/plugin.py") or os.path.isfile("/usr/lib/enigma2/python/Plugins/Extensions/DabTerestru/plugin.pyc")
# DiSEqC test (data/menu.xml, requires="HdsProbaDiseqc"; LOT2212Q): since 0.8.0 the plugin is a package of its own. Where it is not
# installed, OK on the row stopped the interface (No module named 'Plugins.SystemPlugins.DiseqcTester').
SystemInfo["HdsProbaDiseqc"] = any(os.path.isfile("/usr/lib/enigma2/python/Plugins/SystemPlugins/DiseqcTester/plugin" + x) for x in (".py", ".pyc"))
# Web browser (data/menu.xml, requires="HdsNavigator" for "Web browser" and "Web browser settings"; SNV, 0.7.6): only with the
# launcher on the receiver (same path as HdsNavigator/lansator.CALE_LANSATOR). On Vu+ Solo SE and other MIPS, the browser is
# not in the image until it passes the WPE WebKit gate for mips32el; entries return automatically when the package is installed.
SystemInfo["HdsNavigator"] = os.access("/usr/bin/hds-navigator", os.X_OK)
# CAN2112B: the image of a receiver with small memory names here the packages it keeps for the stick (Components/HdsCompletariAutomate).
try:
	SystemInfo["HdsCompletari"] = os.path.getsize("/etc/hds-completari-automate") > 1
except OSError:
	SystemInfo["HdsCompletari"] = False
# Account-based services (data/menu.xml, requires="HdsServiciiNative"; UNI0212A, observation REV0212A): Max and Disney+ require
# Widevine decryption via the hds-ocdm GStreamer element, which enigma2-hdsatelit requests only on arm (RDEPENDS:${PN}:append:arm
# = " hds-ocdm-gstreamer"). On MIPS (and where the package is missing), the row no longer leads to a screen that cannot play,
# neither on the TV nor in the web menu; it returns automatically when the element is on the receiver.
SystemInfo["HdsServiciiNative"] = os.path.isfile("/usr/lib/gstreamer-1.0/libgsthdswvdecrypt.so")
_yt_baza = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Screens", "HdsYouTube.")
SystemInfo["HdsYouTube"] = os.path.exists(_yt_baza + "py") or os.path.exists(_yt_baza + "pyc")
# HD Satelit OS (image for PC x64, PCX1112B): "Startup", A/B slots, sticks, and key list (data/menu.xml, requires="HdsPornirePC"); only with
# the flag set by the hdspc-slot-ab recipe (not on receivers and not in HD Satelit Windows/Linux office programs).
SystemInfo["HdsPornirePC"] = os.path.exists("/etc/hdsatelit-os")
# HD Satelit Windows (WIN1112C): programul de pe Windows are stickurile (pregatit pentru receptor, HD Satelit OS), lista tastelor si „Versiunile programului”,
# dar nu „Pornire” (sistemul calculatorului ramane Windows) si nici sloturile A/B.
SystemInfo["HdsProgramWindows"] = os.name == "nt" and bool(os.environ.get("HDS_PROGRAM"))
SystemInfo["HdsStickPC"] = SystemInfo["HdsPornirePC"] or SystemInfo["HdsProgramWindows"]
SystemInfo["HdsVersiuniWindows"] = SystemInfo["HdsProgramWindows"]
SystemInfo["HdsSetariAplicatie"] = bool(os.environ.get("HDS_PROGRAM")) or SystemInfo["HdsPornirePC"]
# PCP1312A: „Tunerele calculatorului” (Screens/HdsTunerePC.py) pe HD Satelit OS si in HD Satelit Linux, nu pe receptoare si nu pe Windows (BDA)
SystemInfo["HdsTunerePC"] = SystemInfo["HdsPornirePC"] or os.environ.get("HDS_PROGRAM") == "linux"
# List of images in the shutdown menu: bootoptions or kexec already installed. The same
# capability shows the list in the web interface as well.
try:
	from Components import HdsPornireMultipla as _pornireMultipla
	SystemInfo["HdsMultiboot"] = _pornireMultipla.disponibil()
	SystemInfo["HdsMultibootEroare"] = ""
except Exception as _e:
	print("[SystemInfo] HdsMultiboot: %s" % type(_e).__name__)
	SystemInfo["HdsMultiboot"] = False
	SystemInfo["HdsMultibootEroare"] = type(_e).__name__
# ZGEMMA H8.2H Plus / H8.2H SE: images on stick (Components/HdsPornireStick.py, MB1 27.11.2026): the Images on stick entry
# in the Power menu and the "stick" card in /power. Separate from HdsMultiboot: that one also opens the update
# write paths (HdsSoftwareUpdate), which on NAND would write to internal memory.
def _areInstalareInterna():
	# A missing or partially upgraded installer must not hide the boot selector.
	try:
		return bool(_pornireStick.viperIntern())
	except (AttributeError, NameError, OSError):
		return False

try:
	from Components import HdsPornireStick as _pornireStick
	SystemInfo["HdsPornireStick"] = _pornireStick.disponibil()
	SystemInfo["HdsInstalareInterna"] = bool(SystemInfo.get("HdsMultiboot") and _areInstalareInterna())
except Exception as _e:
	print("[SystemInfo] HdsPornireStick: %r" % (_e,))
	SystemInfo["HdsPornireStick"] = False
	SystemInfo["HdsInstalareInterna"] = False
# Vu+ 4K booted directly from flash, without multiboot: the Vu+ Multiboot (Kexec) entry in the Power menu and its
# card in /power (Components/HdsPornireMultipla.py, kexecInstalabil; KXC 15.11.2026); until the first
# tester trial, only with the machine's kexec-multiboot package installed or with /etc/enigma2/hds-kexec-proba (KXH).
try:
	if not SystemInfo["HdsMultibootEroare"] and not SystemInfo["HdsMultiboot"]:
		SystemInfo["HdsKexecInstalabil"] = _pornireMultipla.kexecInstalabil()
	else:
		SystemInfo["HdsKexecInstalabil"] = False
except Exception as _e:
	print("[SystemInfo] HdsKexecInstalabil: %r" % (_e,))
	SystemInfo["HdsKexecInstalabil"] = False


# One shared reader for the menu and web; its worker only publishes a result.
import threading as _pmThreading
import time as _pmTime

_pmZavor = _pmThreading.Lock()
_pmCitire = None
_pmCand = 0
SystemInfo["HdsMultibootCitire"] = False


def _sloturiCompatPornireMultipla(dupa=0):
	"""Wired only: same ro inventory as Tools, None when reading is not verified."""
	from Tools.MultiBoot import MultiBoot
	rez = MultiBoot._citesteInventar(dupa=dupa)
	sloturi = rez["sloturi"]
	return None if sloturi is None else dict((loc, dict(date)) for loc, date in sloturi.items())


def recitestePornireMultipla(porneste=True, proaspat=False):
	"""Return pending status; publish a completed read without waiting for IO."""
	global _pmCitire, _pmCand
	with _pmZavor:
		if _pmCitire is not None:
			if "rezultat" not in _pmCitire:
				if proaspat:
					_pmCitire["repeta"] = True
				return True
			repeta = _pmCitire.get("repeta", False)
			SystemInfo.update(_pmCitire["rezultat"])
			_pmCitire = None
			_pmCand = _pmTime.monotonic()
			SystemInfo["HdsMultibootCitire"] = False
			if not repeta and (not porneste or not proaspat):
				return False
			porneste, proaspat = True, True
		if not porneste or (not proaspat and _pmTime.monotonic() - _pmCand < 2):
			return False
		_pmCitire = citire = {}
		cerut = _pmTime.monotonic()
		SystemInfo["HdsMultibootCitire"] = True
		# An old false result cannot prove that installing Kexec is safe now.
		SystemInfo["HdsKexecInstalabil"] = False

		def citeste():
			try:
				disponibil = bool(_pornireMultipla.disponibil())
				instalabil = bool(_pornireMultipla.kexecInstalabil())
				rezultat = {"HdsInstalareInterna": bool(disponibil and _areInstalareInterna()),
					"HdsMultiboot": disponibil, "HdsKexecInstalabil": instalabil, "HdsMultibootEroare": ""}
				try:
					sloturi = _sloturiCompatPornireMultipla(dupa=cerut) if disponibil else {}
					rezultat["canMultiBoot"] = sloturi or {}
					if sloturi is None:
						rezultat["HdsMultibootEroare"] = "OSError"
				except Exception as eroare:
					# An unread list does not cancel the already verified device capability.
					rezultat["canMultiBoot"] = {}
					rezultat["HdsMultibootEroare"] = type(eroare).__name__
			except Exception as eroare:
				# Read failure is distinct from a successful unsupported result.
				print("[SystemInfo] HdsMultiboot: %s" % type(eroare).__name__)
				rezultat = {"HdsInstalareInterna": False, "HdsMultiboot": False, "HdsKexecInstalabil": False, "HdsMultibootEroare": type(eroare).__name__,
					"canMultiBoot": {}}
			with _pmZavor:
				citire["rezultat"] = rezultat

		fir = _pmThreading.Thread(target=citeste, name="HdsMultiboot-capacitate")
		fir.daemon = True
		try:
			fir.start()
		except RuntimeError:
			citire["rezultat"] = {"HdsMultiboot": False, "HdsKexecInstalabil": False, "HdsMultibootEroare": "RuntimeError",
				"canMultiBoot": {}}
		return True


def _pornesteSloturiCompat():
	"""Prepare the extension inventory even without opening the multiboot menu."""
	if not SystemInfo.get("HdsMultiboot"):
		return
	vechi = SystemInfo.get("canMultiBoot")
	with _pmZavor:
		if _pmCitire is None:
			SystemInfo["HdsMultibootCitire"] = True
	def citeste():
		try:
			sloturi = _sloturiCompatPornireMultipla()
		except Exception as eroare:
			print("[SystemInfo] inventarul locurilor: %s" % type(eroare).__name__)
			with _pmZavor:
				if SystemInfo.get("canMultiBoot") is vechi and _pmCitire is None:
					SystemInfo["HdsMultibootEroare"] = type(eroare).__name__
					SystemInfo["HdsMultibootCitire"] = False
			return
		with _pmZavor:
			if SystemInfo.get("canMultiBoot") is vechi and _pmCitire is None:
				SystemInfo["canMultiBoot"] = sloturi or {}
				SystemInfo["HdsMultibootEroare"] = "OSError" if sloturi is None else ""
				SystemInfo["HdsMultibootCitire"] = False
	fir = _pmThreading.Thread(target=citeste, name="HdsMultiboot-inventar", daemon=True)
	try:
		fir.start()
	except RuntimeError:
		with _pmZavor:
			if SystemInfo.get("canMultiBoot") is vechi and _pmCitire is None:
				SystemInfo["HdsMultibootEroare"] = "RuntimeError"
				SystemInfo["HdsMultibootCitire"] = False


class BoxInfoClass:
	def getItem(self, key, default=None):
		val = SystemInfo.get(key)
		if val is not None:
			return val
		if default is not None:
			return default
		if key == "ArchIsARM":
			return 1
		if key in ("model", "displaytype", "boxtype", "brand", "displaybrand", "displaymodel", "machinebuild", "socfamily", "distro", "displaydistro", "oe", "imageversion", "imagebuild", "driversdate", "kernel"):
			return ""
		return default


	def get(self, key, default=None):
		return self.getItem(key, default)

	def setItem(self, key, value):
		SystemInfo[key] = value

	def keys(self):
		return SystemInfo.keys()

	def items(self):
		return SystemInfo.items()

	def __getitem__(self, key):
		return self.getItem(key)

	def __contains__(self, key):
		return key in SystemInfo


BoxInfo = BoxInfoClass()

# Names required by plugins
def getBoxDisplayName():
	return (BoxInfo.getItem("displaybrand") or BoxInfo.getItem("brand") or "", BoxInfo.getItem("displaymodel") or BoxInfo.getItem("model") or "")


def getBoxType():
	return BoxInfo.getItem("model") or ""


def getMachineName():
	return BoxInfo.getItem("displaymodel") or BoxInfo.getItem("model") or ""


MODEL = BoxInfo.getItem("model")
DISPLAYBRAND = BoxInfo.getItem("displaybrand") or BoxInfo.getItem("brand") or ""

# The image type is the same as shown on the About page.
try:
	IMAGETYPE = _about.getImageTypeString()
except (AttributeError, NameError):
	IMAGETYPE = ""
SystemInfo.setdefault("imagetype", IMAGETYPE)


# ---------------------------------------------------------------------------------------------------------------------
# Compatibility with plugins and skins written for other Enigma2 images (OEA4, 11.11.2026). Only ADD: a key that already
# has a value above remains unchanged (test_systeminfo_boxinfo_oea_074.py compares the dict before and after the
# block). Plugins read SystemInfo["Key"] without protection, so a missing key stops them with a KeyError; here they
# receive the board value or, where the image lacks the function, False. /usr/lib/enigma.info
# remains intentionally small (hdsatelit-image.bb), so board keys come from Components/HdsBoxInfoModele.py (generated
# from machine confs) and from what is visible on the receiver (/proc, /dev, /etc/init.d).
def _oeaFisier(cale):
	return os.path.isfile(cale)


def _oeaAcces(cale):
	try:
		return os.access(cale, os.R_OK)
	except Exception:
		return False


def _oeaRand(cale, implicit=""):
	try:
		with open(cale) as f:
			return f.readline().strip()
	except Exception:
		return implicit


def _oeaPune(cheie, valoare):
	"""Set the key only when missing or empty ("" or None); False/0 set by us remain."""
	if SystemInfo.get(cheie) in (None, ""):
		SystemInfo[cheie] = valoare


def _oeaPlugin(nume):
	for fel in ("Extensions", "SystemPlugins"):
		for ext in (".py", ".pyc"):
			if os.path.isfile("/usr/lib/enigma2/python/Plugins/%s/%s/plugin%s" % (fel, nume, ext)):
				return True
	return False


_oeaChei = set(SystemInfo.keys())  # our keys, from before the layer.

# 1. Standard info files (/usr/lib/enigma.info, /usr/lib/enigma.conf): their keys only where missing.
_oeaInfo, _oeaConf = [], []
for _cale, _lista in (("/usr/lib/enigma.info", _oeaInfo), ("/usr/lib/enigma.conf", _oeaConf)):
	try:
		with open(_cale) as _f:
			_randuri = [_r.rstrip("\n") for _r in _f]
	except (IOError, OSError):
		continue
	if _lista is _oeaInfo:
		_date = [_r for _r in _randuri if not _r.startswith("checksum")]
		_suma = [_r.split("=", 1)[1].strip() for _r in _randuri if _r.startswith("checksum") and "=" in _r]
		try:
			import hashlib as _hashlib
			SystemInfo.setdefault("checksumerror", not _suma or _hashlib.md5(("\n".join(_date + [""])).encode("utf-8", "ignore")).hexdigest() != _suma[0])
		except Exception:
			pass
	for _r in _randuri:
		if _r.startswith(("#", "checksum")) or "=" not in _r:
			continue
		_k, _v = (_x.strip() for _x in _r.split("=", 1))
		if not _k:
			continue
		_lista.append(_k)
		try:
			from ast import literal_eval as _literal
			_v = _literal(_v)
		except Exception:
			pass
		if _lista is _oeaConf and _k not in _oeaChei:
			SystemInfo[_k] = _v  # enigma.conf = user override, as in other Enigma2 images; only over layer keys.
		else:
			_oeaPune(_k, _v)
_oeaInfo.sort()
_oeaConf.sort()
SystemInfo.setdefault("checksumerror", False)
SystemInfo.setdefault("overrideactive", bool(_oeaConf))

# 2. Board values (platform, mediaservice, rcname, displaytype, mtd*, kernelfile, hdmi, ci...) on machinebuild.
try:
	from Components.HdsBoxInfoModele import valori as _valoriPlaca
	for _k, _v in _valoriPlaca(SystemInfo.get("machinebuild")).items():
		if _k != "machine_features":
			_oeaPune(_k, _v)
except Exception as _e:
	print("[SystemInfo] HdsBoxInfoModele: %r" % (_e,))

# 3. Image name in standard format: all ours. imgversion:
# the version currently running (/etc/image-version, changed by every package update), over the one from /usr/lib/enigma.info
# from step 1, which until 0.7.5 remained on the flashed image (Octagon 13.11.2026: 0.7.1 with 0.7.4 installed).
if SystemInfo.get("imageversion"):
	SystemInfo["imgversion"] = SystemInfo["imageversion"]
_oeaPune("imgversion", SystemInfo.get("imageversion", ""))
_oeaPune("developername", SystemInfo.get("distro", ""))
_oeaPune("imglanguage", "multilang")
try:
	import sys as _sys
	_oeaPune("python", "%d.%d" % _sys.version_info[:2])
except Exception:
	pass
for _k, _v in (("hdmi", False), ("yuv", False), ("rca", False), ("avjack", False), ("scart", False), ("scartyuv", False),
		("noscartswitch", False), ("dvi", False), ("svideo", False), ("minitv", False), ("hdmihdin", False), ("hdmifhdin", False),
		("wol", False), ("wwol", False), ("ci", False), ("transcoding", False), ("multitranscoding", False), ("fhdskin", True),
		("wqhdskin", False), ("e2egl", False), ("smallflash", False), ("middleflash", False), ("multilib", False),
		("vfdsymbol", False), ("kexecmb", False), ("chkrootmb", False), ("hasUBIMB", False), ("dboxlcd", False),
		("singlecore", False), ("rctype", 0), ("rcidnum", 2), ("hdmistandbymode", 0), ("timerwakeupmode", 0)):
	SystemInfo.setdefault(_k, _v)  # emulator and an unknown receiver: standard default values.
SystemInfo.setdefault("platform", SystemInfo.get("model", ""))
SystemInfo.setdefault("mediaservice", "servicegstreamer")
SystemInfo.setdefault("rcname", "")
# OE-Alliance (OEA10): remote control model name (its image folder) under the name required by RemoteControlSelection and other plugins.
SystemInfo.setdefault("rc_model", SystemInfo.get("rcname") or "dmm1")
SystemInfo.setdefault("mtdblack", "mtd")
SystemInfo.setdefault("compiledate", "")
for _k in ("mtdkernel", "mtdrootfs", "mtdbootfs", "kernelfile", "rootfile", "imagedir", "imagefs", "mkubifs", "ubinize", "fpu", "blindscanbinary"):
	SystemInfo.setdefault(_k, "")


# 4. Module functions required by plugins (same names and returned values as in other Enigma2 images; the code is ours).
SOFTCAM = "/etc/init.d/softcam"
NOEMU = "/etc/enigma2/noemu"
DEGREE = "°"


def getBoxName():
	"""Short receiver name used by plugins for searches (family, where multiple models have the same board)."""
	nume = SystemInfo.get("machinebuild") or ""
	for familie in ("sf8008m", "sf8008", "ustym4kpro"):
		if nume.startswith(familie):
			return familie
	return nume


def getChipsetString():
	cip = _oeaRand("/proc/stb/info/chipset", "")
	if not cip:
		return "Undefined"
	return cip.lower().replace("brcm", "").replace("bcm", "").replace("sti", "")


def getKernelVersion():
	return SystemInfo.get("kernel", "")


def getDemodVersion():
	return _oeaRand("/proc/stb/info/nim_firmware_version", "") or None


def getRCFile(ext):
	baza = "/usr/share/enigma2/hardware/"
	cale = baza + "%s.%s" % (SystemInfo.get("rcname") or "dmm1", ext)
	return cale if os.path.isfile(cale) else baza + "dmm1.%s" % ext


def _listaInit():
	try:
		return os.listdir("/etc/init.d")
	except OSError:
		return []


def hasInitCam():
	return any(x.startswith("softcam.") and not x.endswith("None") for x in _listaInit())


def hasInitCardServer():
	return any(x.startswith("cardserver.") and not x.endswith("None") for x in _listaInit())


def hasSoftcamEmu():
	if os.path.isfile(NOEMU):
		return False
	try:
		return any(x.endswith(".emu") for x in os.listdir("/etc"))
	except OSError:
		return False


def hasSoftcam():
	if os.path.isfile(NOEMU):
		return False
	return any(x.startswith(("softcam.", "cardserver.")) and not x.endswith("None") for x in _listaInit())


def getCurrentSoftcam():
	try:
		return os.readlink(SOFTCAM).replace("softcam.", "") if os.path.islink(SOFTCAM) else "None"
	except OSError:
		return "None"


def getSysSoftcam():
	cam = os.path.basename(getCurrentSoftcam()).lower()
	for nume in ("oscam", "ncam", "cccam"):
		if cam.startswith(nume):
			return nume
	return ""


def getSoftcams():
	cams = sorted(x.replace("softcam.", "") for x in _listaInit() if x.startswith("softcam."))
	if "None" in cams:
		cams.remove("None")
		cams.insert(0, "None")
	return cams


def updateSysSoftCam():
	SystemInfo["ShowOscamInfo"] = getSysSoftcam() in ("oscam", "ncam")
	SystemInfo["ShowCCCamInfo"] = getSysSoftcam() == "cccam"
	SystemInfo["HasSoftcamEmu"] = hasSoftcamEmu()
	SystemInfo["Softcams"] = getSoftcams()
	SystemInfo["CurrentSoftcam"] = getCurrentSoftcam()


def getWakeOnLANType(fisier):
	valoare = _oeaRand(fisier, "") if fisier else ""
	for perechi in (("off", "on"), ("0", "1")):
		if valoare in perechi:
			return perechi
	return ("disable", "enable")


class VideoCodec:
	"""Codec name by video stream type (iServiceInformation.sVideoType)."""
	NAMES = ("MPEG2", "AVC", "H263", "VC1", "MPEG4-VC", "VC1-SM", "MPEG1", "HEVC", "VP8", "VP9", "XVID", "N/A 11", "N/A 12",
		"DIVX 3.11", "DIVX 4", "DIVX 5", "AVS", "N/A 17", "VP6", "N/A 19", "N/A 20", "SPARK")
	EXTRA_NAMES = {40: "AVS2"}

	@staticmethod
	def getName(videoType, default="N/A"):
		return VideoCodec.NAMES[videoType] if 0 <= videoType < len(VideoCodec.NAMES) else VideoCodec.EXTRA_NAMES.get(videoType, default)


# 5. Keys seen on the receiver (/proc/stb, /dev, plugins, services). No reads on /proc/stb/video/zapmode (SF8008).
try:
	from enigma import eGetEnigmaDebugLvl as _nivel
	_nivelJurnal = int(_nivel())
except Exception:
	_nivelJurnal = 0
try:
	from enigma import eDVBCIInterfaces as _ci
	_sloturiCi = int(_ci.getInstance().getNumOfSlots())
except Exception:
	try:
		_sloturiCi = len([x for x in os.listdir("/dev") if x.startswith("ci") and x[2:].isdigit()])
	except OSError:
		_sloturiCi = 0
try:
	from enigma import eDVBCSAEngine as _csa
	_softCsa = bool(_csa.isAvailable())
except Exception:
	_softCsa = False
_cmdline = _oeaRand("/proc/cmdline", "")
_arh = SystemInfo.get("architecture") or ""
_soc = SystemInfo.get("socfamily") or ""
_tipAfisaj = SystemInfo.get("displaytype") or ""
_mb = SystemInfo.get("machinebuild") or ""
_multiboot = bool(SystemInfo.get("HdsMultiboot"))
_afisajFata = bool(SystemInfo.get("FrontpanelDisplay"))
try:
	_bpp = int(_oeaRand("/proc/stb/lcd/bpp", "0") or "0", 16)
except ValueError:
	_bpp = 0
for _k, _v in (
	("DebugLevel", _nivelJurnal),
	("InDebugMode", _nivelJurnal >= 4),
	("KernelVersion", SystemInfo.get("kernel", "")),
	("RemoteEnable", False),
	("RemoteRepeat", 100),
	("RemoteDelay", 700),
	("HDMI-PreEmphasis", _oeaFisier("/proc/stb/hdmi/preemphasis")),
	("12V_Output", False),
	("3DMode", _oeaAcces("/proc/stb/fb/3dmode") or _oeaAcces("/proc/stb/fb/primary/3d")),
	("3DZNorm", _oeaAcces("/proc/stb/fb/znorm") or _oeaAcces("/proc/stb/fb/primary/zoffset")),
	("7segment", _tipAfisaj == "7segment"),
	("AmlogicFamily", _soc.startswith(("aml", "meson")) or os.path.exists("/proc/device-tree/amlogic-dt-id")),
	("ArchIsARM64", _arh == "aarch64" or "64" in _arh),
	("Blindscan", _oeaPlugin("Blindscan")),
	("Satfinder", _oeaPlugin("Satfinder")),
	("BoxName", getBoxName()),
	("canMultiBoot", {}),
	("HasNewNativeMultiboot", os.path.exists("/.newMB")),
	("HasKexecMultiboot", "kexec=1" in _cmdline),
	("cankexec", False),
	("HasChkrootMultiboot", False),
	("canchkroot", False),
	("CanNotDoSimultaneousTranscodeAndPIP", _mb in ("vusolo4k",)),
	("canRecovery", ("usb_update.bin", "none") if _mb in ("sf8008", "sf8008m", "ustym4kpro", "viper4k", "gbtrio4k", "og2s4k", "gbtrio4kpro", "ustym4ks2ottx") else False),
	("CanUse3DModeChoices", _oeaFisier("/proc/stb/fb/3dmode_choices")),
	("ChipsetString", getChipsetString()),
	("CIPlusHelper", os.path.exists("/usr/bin/ciplushelper")),
	("DefaultDisplayBrightness", 5),
	("DNSCrypt", _oeaFisier("/usr/bin/dnscrypt-proxy")),
	("FBLCDDisplay", _oeaAcces("/proc/stb/fb/sd_detach")),
	("Fan", _oeaAcces("/proc/stb/fp/fan")),
	("ForceLNBPowerChanged", _oeaAcces("/proc/stb/frontend/fbc/force_lnbon")),
	("ForceToneBurstChanged", _oeaAcces("/proc/stb/frontend/fbc/force_toneburst")),
	("GBWOL", _oeaFisier("/usr/bin/gigablue_wol")),
	("grautec", _oeaFisier("/tmp/usbtft")),
	("GraphicLCD", False),
	("HasExternalPIP", _oeaAcces("/proc/stb/vmpeg/1/external")),
	("HasFullHDSkinSupport", True),
	("HasHiSi", os.path.exists("/proc/hisi")),
	("hasPIPVisibleProc", _oeaAcces("/proc/stb/vmpeg/1/visible")),
	("HasGPT", False),
	("HasMMC", "root=/dev/mmcblk" in _cmdline or (_multiboot and "root=/dev/sda" in _cmdline)),
	("HasSDmmc", False),
	("HasSDswap", False),
	("HaveCISSL", _oeaAcces("/etc/ssl/certs/customer.pem") and _oeaAcces("/etc/ssl/certs/device.pem")),
	("HaveID", _oeaAcces("/etc/.id")),
	("HAVEINITCAM", hasInitCam()),
	("HAVEINITCARDSERVER", hasInitCardServer()),
	("HasSoftCSA", _softCsa),
	("HaveTouchSensor", False),
	("HDMICEC", os.path.exists("/dev/hdmi_cec") or os.path.exists("/dev/cec") or os.path.exists("/dev/misc/hdmi_cec0")),
	("HiSilicon", _soc.startswith("hisi") or os.path.exists("/proc/hisi") or os.path.exists("/usr/bin/hihalt") or os.path.exists("/usr/lib/hisilicon")),
	("LcdDisplay", os.path.exists("/dev/dbox/lcd0")),
	("LcdLiveTV", _oeaAcces("/proc/stb/fb/sd_detach") or _oeaAcces("/proc/stb/lcd/live_enable")),
	("LcdLiveTVPiP", _oeaAcces("/proc/stb/lcd/live_decoder")),
	("LCDMiniTV", os.path.exists("/proc/stb/lcd/mode")),
	("LCDSKIN", os.path.exists("/usr/share/enigma2/display")),
	("LEDButtons", False),
	("LEDColorControl", os.path.exists("/proc/stb/fp/led_color")),
	("LEDPowerColor", os.path.exists("/proc/stb/fp/ledpowercolor")),
	("LEDStandbyColor", os.path.exists("/proc/stb/fp/ledstandbycolor")),
	("LEDSuspendColor", os.path.exists("/proc/stb/fp/ledsuspendledcolor")),
	("MiddleFlash", bool(SystemInfo.get("middleflash")) and not SystemInfo.get("smallflash")),
	("MiniTV", _oeaAcces("/proc/stb/fb/sd_detach") or _oeaAcces("/proc/stb/lcd/live_enable")),
	("OledDisplay", os.path.exists("/dev/dbox/oled0")),
	("Power4x7On", os.path.exists("/proc/stb/fp/power4x7on")),
	("Power4x7Standby", os.path.exists("/proc/stb/fp/power4x7standby")),
	("Power4x7Suspend", os.path.exists("/proc/stb/fp/power4x7suspend")),
	("PowerLed", os.path.exists("/proc/stb/power/powerled")),
	("PowerLed2", os.path.exists("/proc/stb/power/powerled2")),
	("RecoveryMode", _oeaAcces("/proc/stb/fp/boot_mode")),
	("SmallFlash", bool(SystemInfo.get("smallflash"))),
	("SmallBoxWizard", os.path.exists("/etc/smallbox-wizard.done")),
	("SoftCam", hasSoftcam()),
	("StandbyPowerLed", os.path.exists("/proc/stb/power/standbyled")),
	("STi", _soc.startswith("sti")),
	("SuspendPowerLed", os.path.exists("/proc/stb/power/suspendled")),
	("VideoDestinationConfigurable", os.path.exists("/proc/stb/vmpeg/0/dst_left") or os.path.exists("/sys/class/video/axis")),
	("XcoreVFD", False),
	("DisplaySetup", True),
	("DM9X0", _mb == "dm900"),
	("dFlash", os.path.exists("/usr/lib/enigma2/python/Plugins/Extensions/dFlash")),
	("CommonInterface", _sloturiCi),
	("CommonInterfaceCIDelay", _oeaAcces("/proc/stb/tsmux/rmx_delay")),
	("inadyn", os.path.exists("/etc/init.d/inadyn-mt")),
	("minidlna", os.path.exists("/etc/init.d/minidlna")),
	("ushare", os.path.exists("/etc/init.d/ushare")),
	("nfsserver", os.path.exists("/etc/init.d/nfsserver")),
	("samba", os.path.exists("/etc/init.d/samba")),
	("zerotier", os.path.exists("/etc/init.d/zerotier")),
	("AISubs", os.path.exists("/etc/init.d/aisocket")),
	("CanDescrambleInStandby", any(x in _oeaRand("/proc/stb/tsmux/ci0_input_choices", "") for x in ("PVR", "DVR0"))),
	("CanOfflineDecode", False),
	("OScamInstalled", False),
	("InfoBarEpg", False),
	("CanRefreshTemplates", False),
	("HasRTLSDR", False),
	("HasDABSettings", False),
	("CanScanDAB", False),
	("RfModulator", False),
	("Harddisk", False),
	("ScartSwitch", False),
	("CanChangeOsdAlpha", False),
	("CanChangeOsdPosition", _oeaAcces("/proc/stb/fb/dst_left")),
	("CanChangeOsdPositionAML", False),
	("OSD3DCalibration", _oeaAcces("/proc/stb/fb/3dmode")),
	# playback state, changed by screens to standard; here only the initial value.
	("SeekStatePlay", False),
	("StatePlayPause", False),
	("StandbyState", False),
	("FastChannelChange", False),
	("FCCactive", False),
):
	SystemInfo.setdefault(_k, _v)
# Sound and image: by standard these keys come with config.av.* settings that our image does not have (we adjust sound
# in our sound screens); True without their setting would make the plugin look for a missing setting. So False.
for _k in ("CanDownmixAAC", "CanDownmixAACPlus", "CanDownmixDTS", "CanAACTranscode", "CanAC3plusTranscode", "CanAC4",
		"CanDTSHD", "CanTrueHD", "CanWMAPRO", "CanBTAudio", "CanBTAudioDelay", "Can3DSurround", "Can3DSpeaker",
		"CanAutoVolume", "CanPcmMultichannel", "supportPcmMultichannel", "Canaudiosource", "Canedidchecking", "HDRSupport",
		"havecolorspace", "havecolorimetry", "haveboxmode", "havehdmicolordepth", "havedeinterlace", "havesyncmode",
		"haveamlhdrsupport", "havehdmihdrtype", "havehdmihdrosd", "have24hz"):
	SystemInfo.setdefault(_k, False)
# Same keys, in the format required by some plugins written on the same base (Videomode, AutoResolution, QuadPiP, settings panels).
for _k in ("HasColorimetry", "HasHdrType", "HasQuadpip"):
	SystemInfo.setdefault(_k, False)
SystemInfo.setdefault("MachineBrand", SystemInfo.get("displaybrand", ""))
SystemInfo.setdefault("MBbootdevice", "")
SystemInfo.setdefault("OSDCalibration", bool(SystemInfo.get("CanChangeOsdPosition") or SystemInfo.get("CanChangeOsdAlpha")))
SystemInfo.setdefault("PIPAvailable", (SystemInfo.get("NumVideoDecoders") or 1) > 1)
SystemInfo.setdefault("RCImage", getRCFile("png"))
SystemInfo.setdefault("RCMapping", getRCFile("xml"))
SystemInfo.setdefault("FanPWM", bool(SystemInfo.get("Fan")) and _oeaAcces("/proc/stb/fp/fan_pwm"))
SystemInfo.setdefault("ColorFrontpanelDisplay", bool(_afisajFata and _tipAfisaj not in ("7segment", "textlcd") and (_bpp > 8 or _tipAfisaj.startswith("colorlcd"))))
SystemInfo.setdefault("LCDMiniTVPiP", bool(SystemInfo.get("LCDMiniTV")))
SystemInfo.setdefault("LCDSKINSetup", bool(SystemInfo.get("LCDSKIN")) and _tipAfisaj != "7segment")
SystemInfo.setdefault("HDMIin", bool(SystemInfo.get("hdmifhdin") or SystemInfo.get("hdmihdin")))
SystemInfo.setdefault("HDMIinPiP", bool(SystemInfo.get("HDMIin")))
SystemInfo.setdefault("USETunersetup", bool(SystemInfo.get("ForceLNBPowerChanged") or SystemInfo.get("ForceToneBurstChanged")))
SystemInfo.setdefault("WakeOnLAN", next((x for x in ("/proc/stb/power/wol", "/proc/stb/fp/wol", "/proc/stb/fp/phy_powered") if _oeaAcces(x)), False))
SystemInfo.setdefault("WakeOnLANType", getWakeOnLANType(SystemInfo.get("WakeOnLAN") or ""))
SystemInfo.setdefault("ZapMode", bool(SystemInfo.get("HdsZapMode")))
SystemInfo.setdefault("ConfigDisplay", _afisajFata and _tipAfisaj != "7segment")
SystemInfo.setdefault("dBackup", not SystemInfo.get("dFlash") and os.path.exists("/usr/lib/enigma2/python/Plugins/Extensions/dBackup"))
SystemInfo.setdefault("ImageBackup", not SystemInfo.get("dFlash") and not SystemInfo.get("dBackup"))
SystemInfo.setdefault("servicehisilicon", SystemInfo.get("mediaservice") == "servicehisilicon" and _oeaPlugin("ServiceHisilicon"))
for _slot in range(SystemInfo.get("CommonInterface") or 0):
	SystemInfo.setdefault("CI%dSupportsHighBitrates" % _slot, _oeaAcces("/proc/stb/tsmux/ci%d_tsclk" % _slot))
	SystemInfo.setdefault("CI%dRelevantPidsRoutingSupport" % _slot, _oeaAcces("/proc/stb/tsmux/ci%d_relevant_pids_routing" % _slot))
SystemInfo.setdefault("InformationCommitLogs", [])
# Board encoder (TRC): transcoding a channel to a phone (transtreamproxy on port 8002, on Vu+ with encoder) and the plugins that adjust
# it. On model: machine declares it in the profile (transcoding / multitranscoding, step 2, from machine conf; a receiver without
# a profile passes only after the board) and the driver shows the encoder (/proc/stb/encoder/0 or /dev/bcm_enc0). H.265
# only when the encoder offers it (vcodec_choices); H.265 decoding does not mean encoding.
try:
	from Components.HdsBoxInfoModele import valori as _valoriCodor
	_profilCunoscut = bool(_valoriCodor(_mb))
except Exception:
	_profilCunoscut = False
# DM900 keeps its encoder detection by device, as before the new profile.
_codorPlaca = bool(SystemInfo.get("transcoding") or SystemInfo.get("multitranscoding") or not _profilCunoscut or _mb == "dm900") and (
	os.path.isdir("/proc/stb/encoder/0") or os.path.exists("/dev/bcm_enc0"))
SystemInfo.setdefault("HasTranscoding", _codorPlaca)
SystemInfo.setdefault("HasH265Encoder", _codorPlaca and "h265" in _oeaRand("/proc/stb/encoder/0/vcodec_choices").lower().split())
try:
	updateSysSoftCam()
except Exception as _e:
	print("[SystemInfo] updateSysSoftCam: %r" % (_e,))


# 6. BoxInfo methods required by plugins, besides getItem/setItem above.
def _oeaSetItem(self, item, value, immutable=False):
	SystemInfo[item] = value
	return True


def _oeaDeleteItem(self, item):
	if item in SystemInfo:
		del SystemInfo[item]
		return True
	return False


BoxInfoClass.setItem = _oeaSetItem
BoxInfoClass.setMutableItem = lambda self, item, value: SystemInfo.__setitem__(item, value)
BoxInfoClass.deleteItem = _oeaDeleteItem
BoxInfoClass.getItemsList = lambda self: sorted(SystemInfo.keys())
BoxInfoClass.getEnigmaInfoList = lambda self: list(_oeaInfo)
BoxInfoClass.getEnigmaConfList = lambda self: list(_oeaConf)
BoxInfoClass.getImageVersionString = lambda self: str(SystemInfo.get("imageversion", ""))
BoxInfoClass.getKernelVersionString = lambda self: SystemInfo.get("kernel", "")


def _oeaCpuSerial(self):
	try:
		with open("/proc/cpuinfo") as f:
			for rand in f:
				cheie, _, serie = rand.partition(":")
				if cheie.strip() == "Serial":
					serie = serie.strip()
					if serie.lower().removeprefix("0x").strip("0"):
						return serie
	except Exception:
		pass
	return "Undefined"


def _oeaUptime(self):
	try:
		secunde = int(float(_oeaRand("/proc/uptime", "0").split()[0]))
	except Exception:
		return "-"
	zile, rest = divmod(secunde, 86400)
	ore, rest = divmod(rest, 3600)
	return ("%d Days " % zile if zile else "") + "%d Hours %d Minutes" % (ore, rest // 60)


def _oeaVersiuneOpkg(self, nume):
	try:
		with open("/var/lib/opkg/info/%s.control" % nume) as f:
			for rand in f:
				if rand.startswith("Version:"):
					return rand[9:].split("+")[0].strip()
	except (IOError, OSError):
		pass
	return "Not Installed"


BoxInfoClass.getCPUSerial = _oeaCpuSerial
BoxInfoClass.getBoxUptime = _oeaUptime
BoxInfoClass.getVersionFromOpkg = _oeaVersiuneOpkg
BoxInfoClass.getCPUArch = lambda self: "ARM64" if SystemInfo.get("ArchIsARM64") else ("ARM" if SystemInfo.get("ArchIsARM") else "Mipsel")
BoxInfoClass.getCPUBrand = lambda self: "HiSilicon" if SystemInfo.get("HiSilicon") else ("Broadcom" if (SystemInfo.get("socfamily") or "").startswith("bcm") else "Undefined")
BoxInfoClass.getFlashType = lambda self: "Small - Tiny image" if SystemInfo.get("SmallFlash") else ("Middle - Lite image" if SystemInfo.get("MiddleFlash") else "Normal - Standard image")

# 7. Module names (read once, as in other Enigma2 images).
ARCHITECTURE = SystemInfo.get("architecture", "")
BRAND = SystemInfo.get("brand", "")
SOC_FAMILY = SystemInfo.get("socfamily", "")
DISPLAYTYPE = SystemInfo.get("displaytype", "")
MTDROOTFS = SystemInfo.get("mtdrootfs", "")
MTDKERNEL = SystemInfo.get("mtdkernel", "")
DISPLAYMODEL = SystemInfo.get("displaymodel", "")
DISPLAYBRAND = DISPLAYBRAND or SystemInfo.get("displaybrand", "")
MACHINEBUILD = SystemInfo.get("machinebuild", "")
MACHINENAME = DISPLAYMODEL
BOXTYPE = SystemInfo.get("boxtype", "")
CHKROOTMB = SystemInfo.get("chkrootmb", False)
UBIMB = SystemInfo.get("hasUBIMB", False)

def _hdsAdaptorBluetooth():
	"""A Bluetooth adapter known to the kernel (/sys/class/bluetooth/hci*), with or without BlueZ installed."""
	try:
		return any(n.startswith("hci") for n in os.listdir("/sys/class/bluetooth"))
	except OSError:
		return False


# Native Bluetooth pairing is visible on supported boards, with BlueZ installed, or with an adapter in the kernel: the
# screen brings BlueZ itself when a headset is chosen (BTF1; freak-sat, SF8008: without bluetoothctl the menu was hidden).
SystemInfo["HdsBluetooth"] = getModelName() == "gbquad4kpro" or os.path.isfile("/usr/bin/bluetoothctl") or \
	_hdsAdaptorBluetooth()

_pornesteSloturiCompat()
