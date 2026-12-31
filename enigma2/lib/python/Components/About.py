# Modified by moneasoftware.com and hdsatelit.com, 2026
import glob
import os
import re
import sys
import threading

try:
	from Tools.Directories import resolveFilename, SCOPE_SYSETC
except ImportError:
	SCOPE_SYSETC = 0
	def resolveFilename(scope, filename):
		return os.path.join("/etc", filename)

try:
	from enigma import getEnigmaVersionString
except ImportError:
	def getEnigmaVersionString():
		return "HD Satelit"

try:
	_
except NameError:
	def _(text):
		return text

# the only format received from getEnigmaVersionString() in the executable: version from AC_INIT and date, "0.1.5 2026-10-01"
_VERSIUNE_NUCLEU = re.compile(r"^\d+\.\d+\.\d+ \d{4}-\d{2}-\d{2}$")
# model rules for which the image is built (same as in Components/HdsPazaModel.py)
FISIER_REGULI_MODEL = "/etc/hdsatelit-model"


# Images common to multiple models (same machine, same archive): the displayed name comes from the board type written by the
# driver (/proc/stb/info/boxtype, no spaces, lowercase), not from the "model=" in the rules, which only names the first model (PUB0512C,
# 05.12.2026, JAKITAKI on forum 829: on a Zgemma H9S SE, About image shows "Zgemma H9.2H SE"). The values are those from the
# boxtype= of the rules (hdsatelit-modele/zgemmah92hse and zgemmah9combo, with their sources): H9.2H.SE on H9.2H SE (actual public
# output), h9se / h9s.se / h9.s.se on H9S SE, h9.2s.se on H9.2S SE; "H9 Combo" on H9 COMBO and "H9Twin" on H9 TWIN. An unknown
# type keeps the name from the rules, as before.
VARIANTE_MODEL = {
	"zgemmah92hse": {"h9.2h.se": "Zgemma H9.2H SE", "h9se": "Zgemma H9S SE", "h9sse": "Zgemma H9S SE",
		"h9s.se": "Zgemma H9S SE", "h9.s.se": "Zgemma H9S SE", "h9.2s.se": "Zgemma H9.2S SE"},
	"zgemmah9combo": {"h9combo": "Zgemma H9 COMBO", "h9twin": "Zgemma H9 TWIN"},
}


# HiSilicon chips from /proc/stb/info/chipset ("3798mv200", "hi3716mv430" on ZGEMMA H8.2H Plus): name with manufacturer
_HISILICON = re.compile(r"^(?:hi)?(3[0-9]{3}[a-z]{1,2}v[0-9]{3}[a-z]?)$", re.I)


def numeHiSilicon(cip):
	m = _HISILICON.match((cip or "").strip())
	return ("HiSilicon Hi%s" % m.group(1).upper()) if m else None


class About:
	def __init__(self):
		pass

	def getVersionString(self):
		return self.getImageVersionString()

	def getImageVersionString(self):
		if sys.platform == 'win32':
			from Components.HdsWindowsInfo import metadata
			d = metadata()
			return '%s (%s)' % (d.get('version', 'HD Satelit Windows'), d.get('build', 'Windows x64'))
		try:
			# "with" because the old file.close() was AFTER return, so it never executed on the successful path
			with open(resolveFilename(SCOPE_SYSETC, 'image-version'), 'r') as file:
				lines = file.readlines()
			for x in lines:
				splitted = x.split('=')
				if splitted[0] == "version":
					#     YYYY MM DD hh mm
					#0120 2005 11 29 01 16
					#0123 4567 89 01 23 45
					version = splitted[1]
					image_type = version[0] # 0 = release, 1 = experimental
					major = version[1]
					minor = version[2]
					revision = version[3]
					year = version[4:8]
					month = version[8:10]
					day = version[10:12]
					# 19 digits (Makefile.am): a part of the version has two digits, so each part stays on two
					# digits, 0000310... = 0.3.10 (same rule as HdsJurnalVersiuni.desparte_build)
					lung = version.strip()
					if len(lung) == 19 and lung.isdigit() and lung.isascii():
						major, minor, revision = str(int(lung[1:3])), str(int(lung[3:5])), str(int(lung[5:7]))
						year, month, day = lung[7:11], lung[11:13], lung[13:15]
					date = '-'.join((year, month, day))
					if image_type == '0':
						version = '.'.join((major, minor, revision))
						from Components.HdsResursePC import versiunePC
						return ' '.join((versiunePC() or version, date))
					else:
						image_type = "Experimental"
						return ' '.join((image_type, date))
		except IOError:
			pass

		return "unavailable"

	def constructieOficiala(self, image_version=None, reguli=FISIER_REGULI_MODEL):
		"""Who built the image: True = HD Satelit ("constructie=oficiala" in /etc/image-version, put in the interface package
		by our build environment only, so it also comes with an update from our feed), False = someone else, from our public
		source code (allowed by the GPL; the label only tells the user whose build it is, nothing is blocked), None = not
		known, nothing is shown: file missing, unreadable or without version=, or no model rules. The rules
		(/etc/hdsatelit-model) are written only by the image recipe, so HD Satelit Windows, HD Satelit Linux and the
		emulator, installed without that recipe, never get the label."""
		try:
			with open(image_version or resolveFilename(SCOPE_SYSETC, 'image-version'), 'r', encoding="utf-8", errors="replace") as f:
				randuri = [x.strip() for x in f.read(4096).splitlines()]
		except (IOError, OSError):
			return None
		if not any(x.startswith("version=") and x[8:].strip().isdigit() for x in randuri):
			return None
		if "constructie=oficiala" in randuri:
			return True
		return False if os.path.isfile(reguli) else None

	def textConstructie(self, image_version=None, reguli=FISIER_REGULI_MODEL):
		"""(label, explanation) for an image built by someone else, None for ours and for the unknown case. The same text on
		the TV (Screens/Information.py, Screens/About.py), on the web page /information/about and in the assistance "info"."""
		if self.constructieOficiala(image_version, reguli) is not False:
			return None
		return (_("Construcție neoficială"),
			_("Făcută de altcineva din codul nostru public. Imaginea oficială e pe stb.hdsatelit.com"))

	def getEnigmaVersionString(self):
		"""Executable version and date, "x.y.z YYYY-MM-DD". Only this format is received, verified in full: an executable
		that returns something else (date glued to the branch name from which it was built, import reserve, "(no branch)"
		without the .git folder) does not reach the screen; then the row shows the image version from
		/etc/image-version, same format."""
		if sys.platform == 'win32':
			from Components.HdsWindowsInfo import metadata
			return metadata().get('enigma', str(getEnigmaVersionString()))
		try:
			ver = str(getEnigmaVersionString() or "").strip()
			if _VERSIUNE_NUCLEU.match(ver):
				return ver
		except Exception:
			pass
		return self.getImageVersionString()

	def getKernelVersionString(self):
		if sys.platform == 'win32':
			from Components.HdsWindowsInfo import sistem
			return sistem()
		# no external command: version name comes directly from os.uname()
		try:
			return os.uname().release.split('-')[0]
		except Exception:
			return _("unknown")

	def _readFile(self, path):
		try:
			with open(path) as f:
				return f.read().strip()
		except (IOError, OSError):
			return ""

	def valoareDinReguli(self, cheie):
		"""A value from the model rules (/etc/hdsatelit-model, written during image build): "model" (e.g., "Amiko
		Viper 4K V20") or "machinebuild" ("viper4kv20"). First row with the key; only letters, digits, spaces and
		. _ - + ( ), at most 60 characters; "" when the file or key is missing (emulator, other image)."""
		for rand in self._readFile(FISIER_REGULI_MODEL).splitlines():
			rand = rand.strip()
			if rand.startswith("#") or "=" not in rand:
				continue
			k, sep, v = rand.partition("=")
			if k.strip() == cheie:
				return "".join(ch for ch in v.strip() if ch.isalnum() or ch in " ._-+()").strip()[:60]
		return ""

	def numeVarianta(self):
		"""Model name for common images (VARIANTE_MODEL), based on the board type from the driver; "" when not applicable."""
		tabel = VARIANTE_MODEL.get(self.valoareDinReguli("machinebuild"))
		if not tabel:
			return ""
		return tabel.get(re.sub(r"\s+", "", self._readFile("/proc/stb/info/boxtype")).lower(), "")

	def numeModelReguli(self):
		""""model=" from the rules or, for common images, the name of the running variant."""
		return self.numeVarianta() or self.valoareDinReguli("model")

	def _esteViper4kV10(self):
		"""First Amiko Viper 4K (V10, machine viper4k), according to Components/HdsPlatforma.py: model rules or boxtype.
		Its hostname ("viper4k") would have made it V20 in the row below."""
		try:
			from Components import HdsPlatforma
			return HdsPlatforma.esteV10()
		except Exception:
			return False

	def _esteViper4kV20(self):
		"""The actual signal already used in getReceiverName() -- extracted separately so it
		can be reused by getBrand()/getModel(), without duplicating detection logic in multiple places."""
		boxtype = self._readFile("/proc/stb/info/boxtype").lower()
		hostname = self._readFile("/etc/hostname").lower()
		return (boxtype == "u57" or "viper4k" in hostname) and not self._esteViper4kV10()

	def getBrand(self):
		"""Receiver brand, separated from model (previously "Amiko" was hardcoded in
		Components/SystemInfo.py -- on a second receiver, non-Amiko, it would have looked wrong everywhere
		SystemInfo["brand"]/["displaybrand"] is read). Same signal as getReceiverName(): first
		/etc/image-version (marca_masina), then the already validated boxtype/hostname mapping. Empty string (not a guessed
		brand) when the hardware is not recognized."""
		try:
			with open(resolveFilename(SCOPE_SYSETC, 'image-version'), 'r') as f:
				for line in f:
					k, sep, v = line.partition("=")
					if k.strip().lower() == "machine_brand" and v.strip():
						return v.strip()
		except (IOError, OSError):
			pass
		marca, sep, model = self.numeModelReguli().partition(" ")
		if sep:
			return marca
		if self._esteViper4kV20() or self._esteViper4kV10():
			return "Amiko"
		return ""

	def getModel(self):
		"""Receiver model, without brand (previously "Viper 4K" was written unconditionally
		in Components/SystemInfo.py). Same signal as getBrand()/getReceiverName()."""
		try:
			with open(resolveFilename(SCOPE_SYSETC, 'image-version'), 'r') as f:
				for line in f:
					k, sep, v = line.partition("=")
					if k.strip().lower() in ("machine_name", "model") and v.strip():
						return v.strip()
		except (IOError, OSError):
			pass
		marca, sep, model = self.numeModelReguli().partition(" ")
		if sep:
			return model
		if self._esteViper4kV20():
			return "Viper 4K"
		if self._esteViper4kV10():
			return "Viper 4K V10"
		return self._readFile("/proc/stb/info/boxtype") or ""

	def getReceiverName(self):
		if sys.platform == 'win32':
			return 'HD Satelit Windows (%s)' % os.environ.get('COMPUTERNAME', 'PC')
		# 1. We check /etc/image-version first for specific brand and model
		brand = ""
		model = ""
		try:
			with open(resolveFilename(SCOPE_SYSETC, 'image-version'), 'r') as f:
				for line in f:
					k, sep, v = line.partition("=")
					k = k.strip().lower()
					v = v.strip()
					if k == "machine_brand":
						brand = v
					elif k in ("machine_name", "model"):
						model = v
		except (IOError, OSError):
			pass

		if brand and model:
			if model.lower().startswith(brand.lower()):
				return model
			return "%s %s" % (brand, model)
		elif model:
			return model

		# 2. Name from the model rules (same on V20; on another model in the family, its name; on common images the name of
		# the running variant, VARIANTE_MODEL)
		model = self.numeModelReguli()
		if model:
			return model

		# 3. Specific mappings based on boxtype and hostname (fallback, without rules)
		if self._esteViper4kV20():
			return "Amiko Viper 4K V20"
		if self._esteViper4kV10():
			return "Amiko Viper 4K V10"

		# 4. Other STB receivers (/proc/stb/info), ignoring compatibility stub values
		for path in ("/proc/stb/info/boxtype", "/proc/stb/info/model", "/proc/stb/info/vumodel"):
			name = self._readFile(path)
			if name and name.lower() not in ("dm8000", "ultimo", "unknown", "none"):
				return name

		if os.path.exists("/etc/hdsatelit-os"):
			return "HD Satelit OS"

		# 4. PC emulator detection (missing /proc/stb or x86_64 architecture)
		if not os.path.exists("/proc/stb") or os.uname().machine in ("x86_64", "i686", "amd64"):
			return "Receptor Virtual HD Satelit (Emulator PC)"

		return self._readFile("/etc/hostname") or "HD Satelit"

	def getChipset(self):
		if sys.platform == 'win32':
			return ''
		cs = self._readFile("/proc/stb/info/chipset")
		if cs:
			if cs.lower() in ("3798mv200", "hi3798mv200"):
				return "HiSilicon Hi3798MV200 (15000 DMIPS)"
			return numeHiSilicon(cs) or cs
		if "hk1,hk1box" in self._readFile("/proc/device-tree/compatible").split("\0"):
			return "Amlogic S905X3 (SM1)"
		# X96 mini (CTV1912A): the mainline P281 tree of the S905W
		if "amlogic,s905w" in self._readFile("/proc/device-tree/compatible").split("\0"):
			return "Amlogic S905W (GXL)"
		# HK1 RBOX R1 (RBX2012A): our mainline tree of the RK3318 box
		if "hk1,rbox-r1" in self._readFile("/proc/device-tree/compatible").split("\0"):
			return "Rockchip RK3318"
		boards = self._readFile("/proc/device-tree/compatible").split("\0")
		if "hk1,hk1box" in boards or "mecool,mecoolk5" in boards:
			return "Amlogic S905X3 (SM1)"
		if os.path.exists("/etc/hdsatelit-os") or os.environ.get("HDS_PROGRAM") == "linux":
			for line in self._readFile("/proc/cpuinfo").splitlines():
				if line.startswith("model name"):
					return line.partition(":")[2].strip()
		if not os.path.exists("/proc/stb") or os.uname().machine in ("x86_64", "i686", "amd64"):
			return "Virtual / Software (Emulator PC %s)" % os.uname().machine
		return "Nespecificat"

	def getCPUInfo(self):
		if sys.platform == 'win32':
			from Components.HdsWindowsInfo import procesor
			return procesor()
		# (model, number of cores); keys differ between x86, ARM and MIPS
		model = ""
		cores = 0
		cpu_text = self._readFile("/proc/cpuinfo")
		for line in cpu_text.splitlines():
			key, sep, value = line.partition(":")
			key = key.strip().lower()
			val = value.strip()
			if key == "processor" and val.isdigit():
				cores += 1
			elif not model:
				if key in ("model name", "system type", "cpu model"):
					model = val
				elif key == "processor" and not val.isdigit():
					model = val
				elif key == "hardware" and val and val.lower() != "bigfish":
					model = val

		# STB chipset identification (HiSilicon etc.)
		chipset = self._readFile("/proc/stb/info/chipset")
		if chipset:
			chipset_name = numeHiSilicon(chipset) or chipset
			if model and "hisilicon" not in model.lower():
				model = "%s (%s)" % (model, chipset_name)
			elif not model:
				model = chipset_name

		if not model:
			model = _("ARMv7 Processor") if cores else _("unknown")

		return (model, max(cores, 1))

	def getRAMInfo(self):
		# (total MB, disponibil MB)
		values = {}
		for line in self._readFile("/proc/meminfo").splitlines():
			key, sep, value = line.partition(":")
			parts = value.split()
			if parts and parts[0].isdigit():
				values[key.strip()] = int(parts[0]) // 1024
		available = values.get("MemAvailable", values.get("MemFree", 0))
		return (values.get("MemTotal", 0), available)

	def getStorageInfo(self, path="/"):
		# (total MB, free MB, used MB) for the file system in path
		try:
			s = os.statvfs(path)
		except OSError:
			return (0, 0, 0)
		total = s.f_blocks * s.f_frsize // (1024 * 1024)
		free = s.f_bavail * s.f_frsize // (1024 * 1024)
		return (total, free, max(total - free, 0))

	def formatSize(self, megabytes):
		# under 1024 MB in MB, over in GB with one decimal
		if megabytes < 0:
			return _("unknown")
		if megabytes < 1024:
			return _("%d MB") % megabytes
		return _("%.1f GB") % (megabytes / 1024.0)

	def getPythonVersionString(self):
		"""The Python the image runs on, from the running interpreter (no file read): "3.12.10 (32 de biti)"."""
		vi = sys.version_info
		biti = 64 if sys.maxsize > 2 ** 32 else 32
		return _("%(versiune)s (%(biti)d de biți)") % {"versiune": "%d.%d.%d" % (vi[0], vi[1], vi[2]), "biti": biti}

	def getUptimeString(self):
		try:
			if sys.platform == 'win32':
				from Components.HdsWindowsInfo import uptime
				seconds = int(uptime())
			else:
				seconds = int(float(self._readFile("/proc/uptime").split()[0]))
		except (IndexError, ValueError):
			return _("unknown")
		days, rest = divmod(seconds, 86400)
		hours, rest = divmod(rest, 3600)
		minutes = rest // 60
		if days:
			return _("%d days, %d h %d min") % (days, hours, minutes)
		return _("%d h %d min") % (hours, minutes)

about = About()

# names required by plugins, on the about object
def _tipImagine(self):
	return "release"


About.getImageTypeString = _tipImagine
About.getChipSetString = lambda self: self.getChipset()
About.getCPUString = lambda self: self.getCPUInfo()


# ---------------------------------------------------------------- hardware details ("Receiver and processor", TV and web)
# Read once per enigma2 run on a daemon thread; the UI thread never reads these files. The thread hands its result over
# by one assignment (_DETALII["gata"]); the UI thread moves it to _DETALII["date"] (detaliiHardware), so what a screen
# has shown can only change on the UI thread. No lock, no join, no wait on the UI thread. A read that hangs in the
# kernel keeps its thread; no second thread is started and the screens stay as before (no section).
# Values are raw (no translated text): the screens build the rows, with a short reason for what the board does not show.
# Only fixed nodes are read (no walk of /proc/stb, no *_apply or *event* node, no subprocess).
RADACINA_DETALII = "/"
_DETALII = {"fir": None, "gata": None, "date": None}
_MTD_INTREG = ("all", "whole", "nand", "flash", "full", "complete")
_FS_NAND = ("ubifs", "jffs2", "yaffs2", "yaffs")
_OPKG_INFO = ("/var/lib/opkg/info", "/usr/lib/opkg/info")
_DRIVERE = ("*-dvb-modules-*.control", "*-dvb-proxy-*.control", "*-platform-util-*.control")


def _caleDetalii(radacina, c):
	if not radacina or radacina == "/":
		return c
	return os.path.join(radacina, c.lstrip("/"))


def _citesteDetalii(radacina, c, maxim=65536, binar=False):
	try:
		with open(_caleDetalii(radacina, c), "rb") as f:
			date = f.read(maxim)
	except (IOError, OSError):
		return None
	return date if binar else date.decode("utf-8", "replace")


def _curat(text, maxim=60):
	"""One line, printable characters only, repeated spaces folded."""
	text = "".join(ch for ch in (text or "") if ch.isprintable())
	return " ".join(text.split())[:maxim]


def _detaliiCpu(radacina, d):
	text = _citesteDetalii(radacina, "/proc/cpuinfo") or ""
	for linie in text.splitlines():
		k, sep, v = linie.partition(":")
		k, v = k.strip().lower(), _curat(v)
		if not sep or not v:
			continue
		if k == "cpu model" and "nucleu_cpu" not in d:
			d["nucleu_cpu"] = v
		elif k == "model name" and "nucleu_cpu" not in d:
			d["nucleu_cpu"] = v
	# cpu MHz may be the current frequency; it cannot describe the maximum.
	khz = _citesteDetalii(radacina, "/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq")
	try:
		d["mhz"] = max(0, int((khz or "").strip()) // 1000)
	except ValueError:
		pass
	if not d.get("mhz"):
		for c in ("/proc/device-tree/cpus/cpu@0/clock-frequency", "/sys/firmware/devicetree/base/cpus/cpu@0/clock-frequency"):
			b = _citesteDetalii(radacina, c, 16, binar=True)
			if b and len(b) in (4, 8):
				d["mhz"] = int.from_bytes(b, "big") // 1000000
				break
	if not d.get("mhz"):
		d.pop("mhz", None)


def _detaliiFlash(radacina, d):
	"""Type of the internal memory after the root file system, and its size: the whole eMMC chip, or the MTD partitions
	added up (not when a partition covers the whole chip: then the sum would count it twice)."""
	dev, fs = "", ""
	for linie in (_citesteDetalii(radacina, "/proc/mounts") or "").splitlines():
		parti = linie.split()
		if len(parti) >= 3 and parti[1] == "/" and parti[2] != "rootfs":
			dev, fs = parti[0], parti[2]
	if not fs:
		return
	d["flash_fs"] = _curat(fs, 12).upper()
	mmc = re.match(r"^/dev/(mmcblk\d+)", dev)
	if fs in _FS_NAND or dev.startswith(("ubi", "/dev/mtdblock", "mtd")):
		d["flash_tip"] = "NAND"
		total = 0
		for linie in (_citesteDetalii(radacina, "/proc/mtd") or "").splitlines():
			m = re.match(r'^mtd\d+:\s+([0-9a-fA-F]+)\s+[0-9a-fA-F]+\s+"([^"]*)"', linie.strip())
			if not m:
				continue
			if m.group(2).strip().lower() in _MTD_INTREG:
				total = 0
				break
			total += int(m.group(1), 16)
		if total:
			d["flash_mtd_mb"] = total // (1024 * 1024)
	elif mmc:
		d["flash_tip"] = "eMMC"
		try:
			d["flash_mb"] = int((_citesteDetalii(radacina, "/sys/block/%s/size" % mmc.group(1)) or "").strip()) * 512 // (1024 * 1024)
		except ValueError:
			pass


def _detaliiDrivere(radacina, d):
	"""The date of the driver package (Version: ...-YYYYMMDD-...) and its name, from the opkg list on the receiver."""
	for dosar in _OPKG_INFO:
		for tipar in _DRIVERE:
			try:
				gasite = sorted(glob.glob(os.path.join(_caleDetalii(radacina, dosar), tipar)))
			except Exception:
				gasite = []
			for cale in gasite:
				versiune = ""
				# path is already under root (glob above)
				for linie in (_citesteDetalii("/", cale, 8192) or "").splitlines():
					if linie.startswith("Version:"):
						versiune = _curat(linie[8:], 40)
						break
				if not versiune:
					continue
				d["drivere_pachet"] = _curat(os.path.basename(cale)[:-len(".control")], 50)
				m = re.search(r"(?<!\d)(20\d\d)(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)", versiune)
				d["drivere"] = "%s-%s-%s" % m.groups() if m else versiune
				return


def _detaliiSerie(radacina, d):
	from Tools.StbHardware import serieHardware
	d["serie"] = serieHardware(lambda cale: _citesteDetalii(radacina, cale, 256))


def colecteazaDetalii(radacina="/"):
	"""Background thread only: {key: raw value} for what the board shows; a missing key = the board does not show it."""
	d = {}
	# Some drivers report a generic compatibility model even when boxtype identifies the board.
	for nume in ("vumodel", "hwmodel", "gbmodel", "boxtype", "model"):
		v = _curat(_citesteDetalii(radacina, "/proc/stb/info/" + nume, 256) or "", 30)
		if v and v.lower() not in ("unknown", "none", "n/a", "0"):
			d["placa"] = v
			break
	for pas in (_detaliiSerie, _detaliiCpu, _detaliiFlash, _detaliiDrivere):
		try:
			pas(radacina, d)
		except Exception as e:
			print("[About] detalii hardware %s: %r" % (pas.__name__, e))
	fp = _curat(_citesteDetalii(radacina, "/proc/stb/fp/version", 64) or "", 20)
	if fp:
		d["fp"] = fp
	return d


def _lucreazaDetalii(radacina):
	try:
		rez = colecteazaDetalii(radacina)
	except Exception as e:
		print("[About] detalii hardware: %r" % (e,))
		rez = {}
	_DETALII["gata"] = rez


def detaliiHardware():
	"""UI thread: the hardware details in memory (a dict, maybe empty, once read), or None while they are being read.
	The first call starts the background read; a finished read is published here. No file access."""
	if _DETALII["date"] is None:
		gata = _DETALII["gata"]
		if gata is not None:
			_DETALII["date"] = gata
		elif _DETALII["fir"] is None:
			fir = threading.Thread(target=_lucreazaDetalii, args=(RADACINA_DETALII,), name="hds-detalii-hardware")
			fir.daemon = True
			_DETALII["fir"] = fir
			try:
				fir.start()
			except Exception as e:
				print("[About] detalii hardware, firul: %r" % (e,))
	return _DETALII["date"]


def detaliiPublicate():
	"""UI thread: what detaliiHardware() last published (None before), without starting or publishing anything."""
	return _DETALII["date"]


# the screens use the about object (Screens/Information.py: from Components.About import about)
About.detaliiHardware = lambda self: detaliiHardware()
About.detaliiPublicate = lambda self: detaliiPublicate()


def GetIPsFromNetworkInterfaces():
	"""[(interface, IPv4 address)] for interfaces with an address, excluding lo; names from About.py of other images (RefreshBouquet). Read
	with SIOCGIFCONF, like them; an error returns an empty list."""
	import array
	import socket
	import struct
	import sys
	marime_rand = 40 if sys.maxsize > 2 ** 32 else 32
	rez = []
	try:
		import fcntl
		s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		try:
			cate = 8
			while True:
				lungime = cate * marime_rand
				zona = array.array("B", bytes(lungime))
				folosit = struct.unpack("iL", fcntl.ioctl(s.fileno(), 0x8912, struct.pack("iL", lungime, zona.buffer_info()[0])))[0]
				if folosit < lungime:
					break
				cate *= 2
		finally:
			s.close()
		date = zona.tobytes()
		for i in range(0, folosit, marime_rand):
			nume = date[i:i + 16].split(b"\0", 1)[0].decode("ascii", "replace")
			if nume and nume != "lo":
				rez.append((nume, socket.inet_ntoa(date[i + 20:i + 24])))
	except (ImportError, OSError, ValueError, struct.error) as e:
		print("[About] GetIPsFromNetworkInterfaces:", e)
	return rez
