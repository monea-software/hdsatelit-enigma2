# Modificat de moneasoftware.com si hdsatelit.com, 2026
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

# singura forma primita de la getEnigmaVersionString() din executabil: versiunea din AC_INIT si data, „0.1.5 2026-10-01”
_VERSIUNE_NUCLEU = re.compile(r"^\d+\.\d+\.\d+ \d{4}-\d{2}-\d{2}$")
# regulile modelului pentru care e construita imaginea (aceleasi ca in Components/HdsPazaModel.py)
FISIER_REGULI_MODEL = "/etc/hdsatelit-model"


# Imaginile comune mai multor modele (aceeasi masina, aceeasi arhiva): numele aratat vine din tipul placii scris de driver
# (/proc/stb/info/boxtype, fara spatii, cu litere mici), nu din „model=” al regulilor, care numeste numai primul model (PUB0512C,
# 05.12.2026, JAKITAKI pe forumul 829: pe un Zgemma H9S SE, Despre imagine arata „Zgemma H9.2H SE”). Valorile sunt cele din
# boxtype= al regulilor (hdsatelit-modele/zgemmah92hse si zgemmah9combo, cu sursele lor): H9.2H.SE pe H9.2H SE (iesire reala
# publica), h9se / h9s.se / h9.s.se pe H9S SE, h9.2s.se pe H9.2S SE; „H9 Combo” pe H9 COMBO si „H9Twin” pe H9 TWIN. Un tip
# necunoscut lasa numele din reguli, ca pana acum.
VARIANTE_MODEL = {
	"zgemmah92hse": {"h9.2h.se": "Zgemma H9.2H SE", "h9se": "Zgemma H9S SE", "h9sse": "Zgemma H9S SE",
		"h9s.se": "Zgemma H9S SE", "h9.s.se": "Zgemma H9S SE", "h9.2s.se": "Zgemma H9.2S SE"},
	"zgemmah9combo": {"h9combo": "Zgemma H9 COMBO", "h9twin": "Zgemma H9 TWIN"},
}


# cipurile HiSilicon din /proc/stb/info/chipset ("3798mv200", "hi3716mv430" pe ZGEMMA H8.2H Plus): numele cu firma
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
		try:
			# „with" fiindca vechiul file.close() statea DUPA return, deci nu se executa niciodata pe drumul bun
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
					# 19 cifre (Makefile.am): o parte a versiunii are doua cifre, deci fiecare parte sta pe doua
					# cifre, 0000310... = 0.3.10 (aceeasi regula ca HdsJurnalVersiuni.desparte_build)
					lung = version.strip()
					if len(lung) == 19 and lung.isdigit() and lung.isascii():
						major, minor, revision = str(int(lung[1:3])), str(int(lung[3:5])), str(int(lung[5:7]))
						year, month, day = lung[7:11], lung[11:13], lung[13:15]
					date = '-'.join((year, month, day))
					if image_type == '0':
						version = '.'.join((major, minor, revision))
						return ' '.join((version, date))
					else:
						image_type = "Experimental"
						return ' '.join((image_type, date))
		except IOError:
			pass

		return "unavailable"

	def getEnigmaVersionString(self):
		"""Versiunea si data executabilului, „x.y.z AAAA-LL-ZZ”. Se primeste numai forma aceasta, verificata intreaga:
		un executabil care intoarce altceva (data lipita de numele ramurii din care s-a construit, rezerva de import,
		„(no branch)” fara dosarul .git) nu ajunge pe ecran; atunci randul arata versiunea imaginii din
		/etc/image-version, aceeasi forma."""
		try:
			ver = str(getEnigmaVersionString() or "").strip()
			if _VERSIUNE_NUCLEU.match(ver):
				return ver
		except Exception:
			pass
		return self.getImageVersionString()

	def getKernelVersionString(self):
		# fara comanda externa: numele versiunii vine direct din os.uname()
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
		"""O valoare din regulile modelului (/etc/hdsatelit-model, scrise la construirea imaginii): „model” (de exemplu
		„Amiko Viper 4K V20”) sau „machinebuild” („viper4kv20”). Primul rand cu cheia; numai litere, cifre, spatii si
		. _ - + ( ), cel mult 60 de caractere; "" cand fisierul sau cheia lipseste (emulatorul, alta imagine)."""
		for rand in self._readFile(FISIER_REGULI_MODEL).splitlines():
			rand = rand.strip()
			if rand.startswith("#") or "=" not in rand:
				continue
			k, sep, v = rand.partition("=")
			if k.strip() == cheie:
				return "".join(ch for ch in v.strip() if ch.isalnum() or ch in " ._-+()").strip()[:60]
		return ""

	def numeVarianta(self):
		"""Numele modelului pentru imaginile comune (VARIANTE_MODEL), dupa tipul placii din driver; "" cand nu e cazul."""
		tabel = VARIANTE_MODEL.get(self.valoareDinReguli("machinebuild"))
		if not tabel:
			return ""
		return tabel.get(re.sub(r"\s+", "", self._readFile("/proc/stb/info/boxtype")).lower(), "")

	def numeModelReguli(self):
		"""„model=” din reguli sau, pentru imaginile comune, numele variantei care ruleaza."""
		return self.numeVarianta() or self.valoareDinReguli("model")

	def _esteViper4kV10(self):
		"""Primul Amiko Viper 4K (V10, masina viper4k), dupa Components/HdsPlatforma.py: regulile modelului sau boxtype.
		Numele lui de gazda ("viper4k") l-ar fi facut V20 la randul de mai jos."""
		try:
			from Components import HdsPlatforma
			return HdsPlatforma.esteV10()
		except Exception:
			return False

	def _esteViper4kV20(self):
		"""Semnalul real folosit deja in getReceiverName() -- extras separat ca sa poata fi
		refolosit si de getBrand()/getModel(), fara sa se duplice logica de detectie in mai multe locuri."""
		boxtype = self._readFile("/proc/stb/info/boxtype").lower()
		hostname = self._readFile("/etc/hostname").lower()
		return (boxtype == "u57" or "viper4k" in hostname) and not self._esteViper4kV10()

	def getBrand(self):
		"""Marca receptorului, separat de model (inainte era scris "Amiko" neconditionat in
		Components/SystemInfo.py -- pe un al doilea receptor, non-Amiko, ar fi aratat gresit peste tot unde
		SystemInfo["brand"]/["displaybrand"] e citit). Acelasi semnal ca getReceiverName(): intai
		/etc/image-version (marca_masina), apoi maparea boxtype/hostname deja validata. Sir gol (nu o marca
		ghicita) cand hardware-ul nu e recunoscut."""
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
		"""Modelul receptorului, fara marca (inainte era scris "Viper 4K" neconditionat in
		Components/SystemInfo.py). Acelasi semnal ca getBrand()/getReceiverName()."""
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
		# 1. Verificam intai /etc/image-version pentru marca si model specifice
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

		# 2. Numele din regulile modelului (acelasi pe V20; pe un alt model din familie, numele lui; pe imaginile comune numele
		# variantei care ruleaza, VARIANTE_MODEL)
		model = self.numeModelReguli()
		if model:
			return model

		# 3. Mapari specifice pe baza de boxtype si hostname (rezerva, fara reguli)
		if self._esteViper4kV20():
			return "Amiko Viper 4K V20"
		if self._esteViper4kV10():
			return "Amiko Viper 4K V10"

		# 4. Alte receptoare STB (/proc/stb/info), ignorand valorile stub de compatibilitate
		for path in ("/proc/stb/info/boxtype", "/proc/stb/info/model", "/proc/stb/info/vumodel"):
			name = self._readFile(path)
			if name and name.lower() not in ("dm8000", "ultimo", "unknown", "none"):
				return name

		# 4. Detectie emulator PC (lipsa /proc/stb sau arhitectura x86_64)
		if not os.path.exists("/proc/stb") or os.uname().machine in ("x86_64", "i686", "amd64"):
			return "Receptor Virtual HD Satelit (Emulator PC)"

		return self._readFile("/etc/hostname") or "HD Satelit"

	def getChipset(self):
		cs = self._readFile("/proc/stb/info/chipset")
		if cs:
			if cs.lower() in ("3798mv200", "hi3798mv200"):
				return "HiSilicon Hi3798MV200 (15000 DMIPS)"
			return numeHiSilicon(cs) or cs
		if not os.path.exists("/proc/stb") or os.uname().machine in ("x86_64", "i686", "amd64"):
			return "Virtual / Software (Emulator PC %s)" % os.uname().machine
		return "Nespecificat"

	def getCPUInfo(self):
		# (model, numar de nuclee); cheile difera intre x86, ARM si MIPS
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

		# Identificare chipset STB (HiSilicon etc.)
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
		# (total MB, liber MB, ocupat MB) pentru sistemul de fisiere din path
		try:
			s = os.statvfs(path)
		except OSError:
			return (0, 0, 0)
		total = s.f_blocks * s.f_frsize // (1024 * 1024)
		free = s.f_bavail * s.f_frsize // (1024 * 1024)
		return (total, free, max(total - free, 0))

	def formatSize(self, megabytes):
		# sub 1024 MB in MB, peste in GB cu o zecimala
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

# numele cerute de pluginuri, pe obiectul about
def _tipImagine(self):
	return "release"


About.getImageTypeString = _tipImagine
About.getChipSetString = lambda self: self.getChipset()
About.getCPUString = lambda self: self.getCPUInfo()


# ---------------------------------------------------------------- hardware details ("Receptor si procesor", TV and web)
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
				# cale is already under radacina (glob above)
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


def colecteazaDetalii(radacina="/"):
	"""Background thread only: {key: raw value} for what the board shows; a missing key = the board does not show it."""
	d = {}
	for nume in ("vumodel", "model", "boxtype"):
		v = _curat(_citesteDetalii(radacina, "/proc/stb/info/" + nume, 256) or "", 30)
		if v:
			d["placa"] = v
			break
	for pas in (_detaliiCpu, _detaliiFlash, _detaliiDrivere):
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
	"""[(interfata, adresa IPv4)] pentru interfetele cu adresa, fara lo; numele din About.py al altor imagini (RefreshBouquet).
	Citit cu SIOCGIFCONF, ca la ele; o eroare da lista goala."""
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
