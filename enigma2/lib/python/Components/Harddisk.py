# Modified by moneasoftware.com and hdsatelit.com, 2026
from os import listdir, statvfs, makedirs, stat, major, minor, path, access, environ, readlink, symlink, unlink, rmdir, replace, fsync
from Tools.Directories import SCOPE_HDD, resolveFilename
from Tools.CList import CList
from Tools.BoundFunction import boundFunction
from Tools.BlockDevices import isSpecialMmcArea, rootDeviceName
from .SystemInfo import SystemInfo
import re
import json
import subprocess
import time
import threading
from Components.Console import Console

def MajorMinor(path):
	rdev = stat(path).st_rdev
	return (major(rdev),minor(rdev))

def sysBlockPath(name):
	"""sysfs folder of a block device: /sys/class/block/<name>, or on old sysfs (no /sys/class/block, Vu+ Duo2 with
	kernel 3.13) /sys/block/<disk> and /sys/block/<disk>/<partition>; Tools.BlockDevices.sysBlockPath with this module's
	path and constants (probes replace them)"""
	return _blocuri().sysBlockPath(name, path.exists, SYS_CLASS_BLOCK, SYS_BLOCK_DIR)

def _blocuri():
	"""Tools.BlockDevices; when this file is loaded without the Tools package (probes on a PC give their own small
	Tools.BlockDevices), the file next to Components"""
	import os as _os
	import sys as _sys
	m = _sys.modules.get("hds_block_devices")
	if m is not None:
		return m
	try:
		from Tools import BlockDevices as m
		if hasattr(m, "sysBlockPath"):
			return m
	except ImportError:
		pass
	import importlib.util
	# lib/python: next to this file, else the folder of the Components package (code run without __file__)
	radacini = [_os.path.dirname(_os.path.dirname(_os.path.abspath(globals()["__file__"])))] if "__file__" in globals() else []
	radacini += [_os.path.dirname(_os.path.abspath(p)) for p in getattr(_sys.modules.get("Components"), "__path__", None) or []]
	baza = next((_os.path.join(r, "Tools", "BlockDevices") for r in radacini
		if _os.path.exists(_os.path.join(r, "Tools", "BlockDevices.py")) or _os.path.exists(_os.path.join(r, "Tools", "BlockDevices.pyc"))), None)
	if baza is None:
		raise ImportError("Tools.BlockDevices not found")
	spec = importlib.util.spec_from_file_location("hds_block_devices", baza + (".py" if _os.path.exists(baza + ".py") else ".pyc"))
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	_sys.modules["hds_block_devices"] = m
	return m

_notedEmptyFolders = set()


def noteEmptyFolders(root, found):
	"""Once per place and start: which empty folders a mount will cover and when they were made, so the next report names
	who made them (a program that made /media/usb/camd and /media/usb/config before the stick was mounted, AS272)."""
	key = (root, tuple(sorted(found)))
	if key in _notedEmptyFolders:
		return
	_notedEmptyFolders.add(key)
	rows = []
	for entry in sorted(found)[:12]:
		try:
			info = stat(entry)
			rows.append("%s (made %s, owner %d)" % (path.relpath(entry, root),
				time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(info.st_ctime)), info.st_uid))
		except OSError:
			rows.append(path.relpath(entry, root))
	print("[Harddisk] %s has only empty folders, a mount may cover them: %s" % (root, ", ".join(rows)))


def emptyDirectoryTree(place, mounts=None):
	"""A mount may cover empty directories left by startup, never files, links or another mount.

	Nothing is removed. Bound the inspection so an unexpected large tree cannot delay mounting.
	"""
	root = path.normpath(place)
	prefix = path.join(root, "")
	mounts = readMounts() if mounts is None else mounts
	if path.islink(root) or any(path.normpath(m) == root or path.normpath(m).startswith(prefix)
		for _source, m in mounts):
		return False
	try:
		pending = [(root, 0)]
		seen = 0
		found = []
		while pending:
			folder, depth = pending.pop()
			entries = listdir(folder)
			seen += len(entries)
			if seen > 256 or depth >= 8 and entries:
				return False
			for name in entries:
				entry = path.join(folder, name)
				if path.islink(entry) or not path.isdir(entry):
					return False
				pending.append((entry, depth + 1))
				found.append(entry)
		if found:
			noteEmptyFolders(root, found)
		return True
	except OSError:
		return False


def readFile(filename):
	file = open(filename, encoding="utf-8", errors="replace")
	with file:
		return file.read().strip()

def runCommand(args, data = None):
	"""exit code of a program started with an argument list, without a shell (HDSatelit: mount points
	and device paths no longer go into os.system strings); 127 like /bin/sh when the program cannot start"""
	try:
		if data is None:
			return subprocess.call(args)
		return subprocess.run(args, input = data).returncode
	except OSError:
		return 127

MOUNTS_FILE = "/proc/mounts"
MEDIA_ROOT = "/media/"
DEVICE_NAME_RX = re.compile(r"^[a-z][a-z0-9]*$")
OCTAL_ESCAPE_RX = re.compile(r"\\([0-7]{3})")

def unescapeMountPath(p):
	# spaces and tabs in paths are written as octal escapes, like \040
	return OCTAL_ESCAPE_RX.sub(lambda m: chr(int(m.group(1), 8)), p)

class _MountSnapshot(list):
	"""Aliases are resolved once per mount read."""
	def __init__(self, pairs=()):
		list.__init__(self, pairs)
		self.real_sources = {}

	def realSource(self, source):
		if source not in self.real_sources:
			self.real_sources[source] = path.realpath(source)
		return self.real_sources[source]


def readMounts(mounts = None):
	"""(source, mountpoint) pairs of the mounted filesystems; HDS_PROBA_MOUNTS replaces /proc/mounts in tests"""
	name = mounts or environ.get("HDS_PROBA_MOUNTS") or MOUNTS_FILE
	result = _MountSnapshot()
	try:
		with open(name, encoding="utf-8", errors="surrogateescape") as f:
			for line in f:
				parts = line.split()
				if len(parts) >= 2:
					result.append((parts[0], unescapeMountPath(parts[1])))
	except (IOError, OSError):
		pass
	return result

def mountPairs(mounts = None):
	"""mounts as (source, mountpoint) pairs, like readMounts(). Plugins written for other images pass the rows of their
	getProcMounts() (source, mountpoint, type, options, ...; the mountpoint may keep \\040 for a space) to
	getMountedPartitions and Partition.mounted; a pair already read here stays as it is; None or a file name is read."""
	if isinstance(mounts, _MountSnapshot):
		return mounts
	if mounts is None or isinstance(mounts, str):
		return readMounts(mounts)
	perechi = _MountSnapshot()
	for rand in mounts:
		if isinstance(rand, (list, tuple)) and len(rand) >= 2:
			perechi.append((rand[0], rand[1]) if len(rand) == 2 else (rand[0], unescapeMountPath(rand[1])))
	return perechi

def findMountpoints(device, mounts = None):
	"""every place where /dev/<device> is mounted now, in /proc/mounts order; the name must match exactly (sda is not
	sda1)"""
	return _mountpointsIn(device, readMounts(mounts))

def _mountpointsIn(device, pairs):
	"""findMountpoints on (source, mountpoint) pairs already read (getMountedPartitions reads /proc/mounts once)"""
	wanted = "/dev/" + device
	real = pairs.realSource if isinstance(pairs, _MountSnapshot) else path.realpath
	return [mountpoint for source, mountpoint in pairs
		if source == wanted or (source.startswith("/dev/") and real(source) == wanted)]


def findMountpoint(device, mounts = None):
	"""where /dev/<device> is mounted now, or None"""
	found = findMountpoints(device, mounts)
	return found[0] if found else None

# Storage devices get stable names under /media, in this order: /media/hdd is where recordings and timeshift go
# (SCOPE_HDD is /hdd/movie/, /hdd -> media/hdd), the others are for more sticks and cards.
MEDIA_NAMES = ("hdd", "usb", "usb2", "usb3", "usb4", "usb5", "usb6", "usb7", "usb8")
# 0.7.5 (MNT): the old name a stick or disk may also be given by hand in Montarea discurilor (as in the OE-Alliance images)
CHOSEN_EXTRA = "mmc"
# HDSatelit 0.7.5 (forum 789, darog69): /media/mmc is the stable name of an SD card in the card slot of the receiver (never the
# eMMC the image runs from). The old names (MEDIA_NAMES and mmc) of a partition the system mounted in /run/media are real
# mountpoints, a bind of that mount, as in the OE-Alliance images where /media/hdd is the mountpoint: the converters and plugins
# of themes written for those images look for /media/hdd in /proc/mounts or with os.path.ismount, and a link is neither.
# The label names and the names chosen by the user stay links. When the bind cannot be made, the old link is made.
MMC_NAME = "mmc"
BIND_NAMES = MEDIA_NAMES + (MMC_NAME,)
# hidden switch: "0" makes links again for the old names (as before 0.7.5)
MEDIA_BIND_ENV = "HDS_MEDIA_BIND"
BIND_TIMEOUT = 10
SYSTEM_MOUNT_BASE = "/run/media/"
CHECKED_MOUNT = "/etc/udev/scripts/hds-check-mount"
# The base system mounts USB partitions itself before enigma2 starts: the generic udev-extraconf mount.sh of
# openembedded-core, in /run/media/<LABEL>-<device> (/run is on the internal flash). That mount stays where it is
# (the flash procedure and the boot hook use that path); the stable name is a link in /media, a tmpfs that is empty
# after every start, so a link never outlives the mount and nothing is written to the internal flash.
# A partition nothing has mounted after a short wait is mounted by enigma2 directly on the stable name.
SYS_CLASS_BLOCK = "/sys/class/block/"
# 0.8.0 (MNT1): old sysfs (kernel 3.13 of the Vu+ Duo2) has no /sys/class/block; partitions are then under their disk here
SYS_BLOCK_DIR = "/sys/block/"
UUID_DIR = "/dev/disk/by-uuid/"
# written by udev (write-deviceinfo.rules, device-info.sh) for every partition with a filesystem
FSTYPE_DIR = "/dev/fstype/"
FILESYSTEMS_FILE = "/proc/filesystems"
# UUID of the partition that had /media/hdd last: with several devices present, it gets /media/hdd again after a
# restart. Written only when that partition changes.
HDD_UUID_FILE = "/etc/enigma2/hds-disc-hdd"
# 0.8.0 (SBD1): "mmc" = memory cards take /media/mmc and never /media/hdd; "vechi" = installation from before 0.8.0, a card
# keeps the order of names it had (HarddiskManager.readCardMode)
CARD_MODE_FILE = "/etc/enigma2/hds-card-nume"
# 0.8.0 (SBD1): {uuid: [old place, chosen place]} of a disk that takes its chosen name at the next start; its paths follow
# it then (HarddiskManager.applyPendingPaths)
PENDING_PATHS_FILE = "/etc/enigma2/hds-cai-amanate.json"
LABEL_DIR = "/dev/disk/by-label/"
MEDIA_NAMES_FILE = "/etc/enigma2/hds-media-names.json"
# Hidden switch for installations that need only the traditional names.
MEDIA_LABELS_ENV = "HDS_MEDIA_LABELS"
NOT_MOUNTED_FS = ("swap", "LVM2_member", "linux_raid_member", "crypto_LUKS", "zfs_member")
# the second mount of the disk the image runs from (HarddiskManager.addSystemDisk): the filesystem is already mounted, so
# it takes milliseconds; a start never waits for it longer than this (seconds)
SYSTEM_MOUNT_TIMEOUT = 15
# the links of the partitions already mounted at start are awaited at most this long before the plugins load (seconds;
# HarddiskManager.waitStableNames); what is not ready by then is finished after the main loop starts, as before
STABLE_NAMES_WAIT = 3
# vfat file names in UTF-8 (the kernel default here is iso8859-1: names from the EPG would be unreadable on a PC)
UTF8_FS = ("vfat",)
# udev runs mount.sh before device-info.sh: a known type means mount.sh is done; while it is not known yet (udev
# busy, the receiver loaded), look again every 2 s, up to this many times
FSTYPE_RETRIES = 5
# 0.8.0 (MNT1): what a mount plan returns when its deadline passed (HarddiskManager.mountIfNeeded tries it again)
LATE_PLAN = {"late": True}
# The fstab mount has priority over the Hotplug attempt.
FSTAB_MOUNT_PENDING = "/dev/.hds-mountall-activ"
GONE_CHECK_MS = 3000
UUID_RX = re.compile(r"^[0-9A-Za-z-]{1,64}$")
# a disk on the SATA bus of the board (the internal or eSATA disk of the Octagon SF8008 and of the first Amiko Viper 4K):
# its device in sysfs sits under an ATA port, /devices/.../ata1/host0/target0:0:0/0:0:0:0; a USB disk sits under
# .../usb1/..., the eMMC under .../mmc0/... (never an ATA port)
ATA_PORT_RX = re.compile(r"/ata[0-9]+/")
_boot_slots = set()
# devices already read as not a boot slot (uevent without rootfsN/kernelN and no rootfsN label): mounted() asks for every
# hotplug partition at each getMountedPartitions on the enigma2 thread, and the answer only changes with the device, so
# it is forgotten when the device is added or removed (addHotplugPartition, removeHotplugPartition)
_not_boot_slots = set()

def isSataPhysdev(physdev):
	"""physdev (the device path of the disk in sysfs, without /sys) is on an ATA port and not behind USB"""
	return bool(physdev) and "/usb" not in physdev and ATA_PORT_RX.search(physdev + "/") is not None

def isUnder(p, base):
	"""p is inside base (base ends with /), not base itself: /media/hdd is under /media/, /media is not"""
	p = (p or "").rstrip("/") + "/"
	return p.startswith(base) and p != base

def isMediaName(p):
	"""/media/hdd, /media/usb, ... (with or without the last /)"""
	p = (p or "").rstrip("/")
	return p.startswith(MEDIA_ROOT) and p[len(MEDIA_ROOT):] in BIND_NAMES

_MMC_DEVICE = re.compile(r"(mmcblk[0-9]+)(?:p([0-9]+))?")

def isSdCard(device):
	"""a partition of an SD card in the card slot (/sys/block/mmcblkN/device/type is SD), not the eMMC (MMC) the image runs
	from, not an eMMC boot area"""
	m = _MMC_DEVICE.fullmatch(device or "")
	if not m or isSpecialMmcArea(device):
		return False
	try:
		return readFile("/sys/block/%s/device/type" % m.group(1)) == "SD"
	except (IOError, OSError):
		return False

def _mmcProductName(device):
	"""The MMC product name belongs to the parent disk, independently of the filesystem label."""
	mmc = _MMC_DEVICE.fullmatch(device)
	if not mmc:
		return ""
	for root in (SYS_BLOCK_DIR, SYS_CLASS_BLOCK):
		try:
			name = readFile(root + mmc.group(1) + "/device/name")
			if name:
				return name
		except OSError:
			pass
	return ""

# LCD1412A (forum 948, gobi2000, Amiko Viper 4K V10): a Samsung SPF photo frame starts as a disk (Mass Storage) and
# LCD4linux switches it over USB to Mini Monitor a moment later, so the disk goes away again. With LCD4linux installed the
# disk of such a frame is not read (blkid on the main thread), not mounted and not announced, at start and when plugged in;
# without LCD4linux the frame stays a normal disk. IDs: the "Mass Storage" entries of LCD4linux Photoframe.get_known_devices.
PHOTO_FRAME_STORAGE_IDS = frozenset((
	"04e8:200e", "04e8:2033", "04e8:2025", "04e8:200c", "04e8:2035", "04e8:201c", "04e8:2012", "04e8:200a",
	"04e8:204f", "04e8:2016", "04e8:2027", "04e8:2039", "04e8:2037", "04e8:204b", "04e8:204d",
))
LCD4LINUX_DIR = "/usr/lib/enigma2/python/Plugins/Extensions/LCD4linux"
_photo_frame_devices = set()

def usbIdOfBlock(device):
	"""vendor:product (lower case hex) of the USB device a disk or partition sits on; None when it is not on USB. Up from
	the sysfs folder of the device; on old sysfs (Vu+ Duo2, kernel 3.13: /sys/block/<disk> is a real folder) up from
	/sys/block/<disk>/device, the link to the place on the bus, as addHotplugPartition does"""
	disk = re.sub(r"[0-9]+$", "", device)
	for start in (sysBlockPath(device), SYS_BLOCK_DIR + disk + "/device"):
		try:
			p = path.realpath(start)
		except (OSError, ValueError):
			continue
		for _ in range(24):
			try:
				return "%s:%s" % (readFile(p + "/idVendor").lower(), readFile(p + "/idProduct").lower())
			except (IOError, OSError):
				parent = path.dirname(p)
				if parent == p:
					break
				p = parent
	return None

def isPhotoFrameStorage(device):
	"""the disk (or a partition) of a Samsung photo frame in Mass Storage, left to LCD4linux when it is installed; read
	from sysfs at every call (a remove lost in a burst does not hide the next disk with the same name)"""
	if not device or not device.startswith("sd") or not path.isdir(LCD4LINUX_DIR):
		return False
	if usbIdOfBlock(device) in PHOTO_FRAME_STORAGE_IDS:
		_photo_frame_devices.add(device)
		return True
	_photo_frame_devices.discard(device)
	return False

def photoFrameGone(device):
	"""True when the device removed was the disk of a photo frame or one of its partitions (the frame seen at start has
	only its disk in the list); the name is free again for the next disk"""
	if device in _photo_frame_devices:
		_photo_frame_devices.discard(device)
		return True
	return any(device.startswith(disk) and device[len(disk):].lstrip("p").isdigit() for disk in _photo_frame_devices)

# 0.8.0 (SBD1, LinuxSat 164215, skylab, Octagon SF8008 4K): the card slot of some receivers is a USB card reader on the
# internal hub, so the card is /dev/sdX like a stick (removable 0) and took /media/hdd before the disk of the user (also
# when an image runs from a slot on the card). Its physdev ends in the hub port of the slot; OE-Alliance reads the same
# ports as internal on this model. A card there gets /media/mmc, like a card seen as mmc (isSdCard), so /media/hdd stays
# for the disk. Key: the machine build (SystemInfo machinebuild, else MACHINEBUILD= or MODEL= from /proc/cmdline).
CARD_READER_PORTS = {
	"sf8008": ("/usb1/1-1/1-1.4/1-1.4:1.0/",),
}
_masina_citita = {}

def machineBuild():
	"""the machine build of the receiver (sf8008, ...), read once; "" when unknown"""
	if "v" not in _masina_citita:
		nume = ""
		try:
			nume = SystemInfo.get("machinebuild") or ""
		except Exception:
			nume = ""
		if nume == "unknown":
			# SystemInfo not read yet
			nume = ""
		if not nume:
			try:
				cmd = readFile("/proc/cmdline")
			except (IOError, OSError):
				cmd = ""
			m = re.search(r"(?:^|\s)(?:MACHINEBUILD|MODEL)=([A-Za-z0-9_]+)", cmd)
			nume = m.group(1) if m else ""
		_masina_citita["v"] = nume
	return _masina_citita["v"]

def machineFamily(nume=None):
	"""the board family of a machine build, like SystemInfo.getBoxName (sf8008m before sf8008: another board)"""
	nume = machineBuild() if nume is None else nume
	for familie in ("sf8008m", "sf8008"):
		if nume.startswith(familie):
			return familie
	return nume

def dreamDataMounts():
	"""Instant mountinfo, including the real device of /dev/root. Worker thread only."""
	with open("/proc/self/mountinfo", encoding="utf-8") as f:
		text = f.read(262145)
	if len(text) > 262144:
		raise ValueError("mountinfo too large")
	rows = []
	for line in text.splitlines():
		left, right = line.split(" - ", 1)
		a, b = left.split(), right.split()
		if len(a) < 6 or len(b) < 3 or not re.fullmatch(r"[0-9]+:[0-9]+", a[2]):
			raise ValueError("invalid mountinfo")
		rows.append((a[2], unescapeMountPath(a[3]), unescapeMountPath(a[4]), b[0]))
	if not any(r[2] == "/" for r in rows):
		raise ValueError("root absent from mountinfo")
	return rows

def dreamDataIdentity():
	"""One/Two data: the disk from the profile, PARTNAME and LABEL, never a partition index."""
	with open("/etc/hdsatelit-model", encoding="utf-8") as f:
		text = f.read(16385)
	if len(text) > 16384:
		return
	rules = {}
	for line in text.splitlines():
		line = line.strip()
		if not line or line.startswith("#") or "=" not in line:
			continue
		key, value = (s.strip() for s in line.split("=", 1))
		if key in rules:
			return
		rules[key] = value
	if rules.get("format") != "1" or rules.get("distro") != "hdsatelit":
		return
	if rules.get("machine") not in ("dreamone", "dreamtwo") or rules.get("familie") != "meson64":
		return
	if rules.get("machinebuild") != rules["machine"] or machineBuild() != rules["machine"]:
		return
	disks = set()
	for key in ("kernel_part", "rootfs_part"):
		m = re.fullmatch(r"(mmcblk[0-9]+)p[1-9][0-9]*", rules.get(key, ""))
		if not m:
			return
		disks.add(m.group(1))
	if len(disks) != 1:
		return
	disk = disks.pop()
	if readFile(sysBlockPath(disk) + "/removable") != "0" or readFile(sysBlockPath(disk) + "/device/type") != "MMC":
		return
	# DAT1412A (14.12.2026): the Dream kernel (AS1102, juandon) names sysfs entries by label (boot, dreambox-data,
	# dreambox-rootfs, ...), not mmcblk0pN; /proc/partitions keeps mmcblk0pN with the same major:minor (179:N). diskPartitions
	# links them by major:minor; the kernel and root are excluded by both name and major:minor.
	parts = _blocuri().diskPartitions(disk, None, listdir, path.exists, readFile, SYS_CLASS_BLOCK, SYS_BLOCK_DIR, "/proc/partitions")
	if len(parts) > 64:
		return
	excluded = (rules["kernel_part"], rules["rootfs_part"])
	excludedDevno = set(p["devno"] for p in parts if p["device"] in excluded and p["devno"])
	found = []
	for p in parts:
		values = dict(line.split("=", 1) for line in readFile(sysBlockPath(p["sysfs"]) + "/uevent").splitlines() if "=" in line)
		if values.get("PARTNAME") == "dreambox-data" or p["sysfs"] == "dreambox-data":
			found.append((p["sysfs"], p["device"], p["devno"]))
	if len(found) != 1 or found[0][1] in excluded or found[0][2] in excludedDevno:
		return
	sysName, device, devno = found[0]
	# No blkid cache: an old label from udev does not authorize mounting another partition.
	probe = subprocess.run(["blkid", "-c", "/dev/null", "-o", "export", "/dev/" + device],
		stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=2)
	values = dict(line.split("=", 1) for line in probe.stdout.splitlines() if "=" in line)
	if probe.returncode or values.get("LABEL") != "dreambox-data" or values.get("TYPE") not in ("ext2", "ext3", "ext4"):
		return
	if not re.fullmatch(r"[0-9a-fA-F-]{36}", values.get("UUID", "")):
		return
	if readFile(sysBlockPath(sysName) + "/dev") != devno or not re.fullmatch(r"[0-9]+:[0-9]+", devno):
		return
	return {"device": device, "devno": devno, "uuid": values["UUID"], "fstype": values["TYPE"]}

def isCardReaderDisk(disk, physdev=None):
	"""disk sdX sits behind the card reader of the receiver (CARD_READER_PORTS), not a stick or disk on a USB port"""
	if not re.match(r"^sd[a-z]+$", disk or ""):
		return False
	ports = CARD_READER_PORTS.get(machineFamily(), ())
	if not ports:
		return False
	if physdev is None:
		try:
			physdev = path.realpath("/sys/block/%s/device" % disk)
		except OSError:
			return False
	return any(port in (physdev or "") + "/" for port in ports)

def isCardPartition(device):
	"""a partition (or the disk) of a memory card: in a card slot seen as mmc, or behind the card reader of the receiver"""
	if isSdCard(device):
		return True
	m = re.match(r"^(sd[a-z]+)[0-9]*$", device or "")
	return bool(m) and isCardReaderDisk(m.group(1))

def isAliasOf(alias, mountpoint):
	"""alias is a link that leads to mountpoint"""
	if not alias or not mountpoint:
		return False
	alias = alias.rstrip("/")
	try:
		if alias in [m.rstrip("/") for s, m in readMounts()]:
			return False
		target = readlink(alias)
		if not path.isabs(target):
			target = path.join(path.dirname(alias), target)
		return path.normpath(target) == path.normpath(mountpoint)
	except (OSError, ValueError):
		return False

def linkAlive(place, mounts = None):
	"""a link in /media still leads somewhere; a link into /run/media or /media must also lead onto a mounted device,
	not onto a folder left behind on the internal flash or in the RAM of /media (udev leaves the empty folder when it
	cannot unmount)"""
	if mounts is None:
		mounts = readMounts()
	try:
		target = readlink(place)
		if not path.isabs(target):
			target = path.join(path.dirname(place), target)
		target = path.normpath(target)
	except OSError:
		return False
	if not (isUnder(target, SYSTEM_MOUNT_BASE) or isUnder(target, MEDIA_ROOT)):
		return True
	holder = "/"
	for source, mountpoint in mounts:
		mountpoint = mountpoint.rstrip("/") or "/"
		if (target == mountpoint or target.startswith(mountpoint.rstrip("/") + "/")) and len(mountpoint) > len(holder):
			holder = mountpoint
	return holder not in ("/", MEDIA_ROOT.rstrip("/"))

def deviceUuid(device):
	"""UUID of the filesystem on /dev/<device>, from the udev links in /dev/disk/by-uuid (no blkid process), or None"""
	try:
		names = listdir(UUID_DIR)
	except OSError:
		return None
	for name in names:
		try:
			if path.basename(readlink(UUID_DIR + name)) == device:
				return name
		except OSError:
			pass
	return None

def uuidPresent(uuid):
	return bool(uuid) and path.lexists(UUID_DIR + uuid)

def decodeDeviceLabel(label):
	"""udev escapes bytes as \\xNN, including spaces and UTF-8 bytes; no command is needed."""
	return re.sub(r"(?:\\x[0-9a-fA-F]{2})+", lambda m: bytes.fromhex(m.group().replace("\\x", "")).decode("utf-8", "replace"), label)

def deviceLabel(device):
	"""Filesystem label from udev, otherwise from /run/media/<label>-<device>."""
	if not device or not DEVICE_NAME_RX.fullmatch(device):
		return ""
	try:
		for name in sorted(listdir(LABEL_DIR)):
			try:
				if path.basename(readlink(LABEL_DIR + name)) == device:
					return decodeDeviceLabel(name)
			except OSError:
				pass
	except OSError:
		pass
	for mountpoint in findMountpoints(device):
		if isUnder(mountpoint, SYSTEM_MOUNT_BASE):
			name = path.basename(mountpoint.rstrip("/"))
			if name.endswith("-" + device):
				return decodeDeviceLabel(name[:-len(device) - 1])
	return ""

def storagePathName(place, device=None, mounts=None, detalii=None):
	"""UI uses cached strings or plain snapshots; filesystem reads belong to a worker."""
	if not place or not isinstance(place, str):
		return place or ""
	if detalii is not None:
		# Reuse plain metadata already captured by a caller; no I/O on this path.
		return _storagePathText(place, *detalii)
	import threading
	if threading.current_thread() is not threading.main_thread():
		return _storagePathNamePeFir(place, device, mounts)
	from Components.HdsStocareDisc import cere
	# Freeze caller-owned rows without reading a mount-table file on the UI.
	rows = mounts if mounts is None or isinstance(mounts, str) else tuple(tuple(row) for row in mounts)
	result = cere(("storage-name", place, device, rows, _storageNamesGeneration),
		lambda: _storagePathNamePeFir(place, device, rows), termen=2, varsta=30)
	return result["valoare"] if result["stare"] == "gata" else place or ""


_storageNamesGeneration = 0


def storageNamesChanged():
	global _storageNamesGeneration
	_storageNamesGeneration += 1


def _storagePathNamePeFir(place, device=None, mounts=None):
	"""Display only: keep the original path as the value, never stat a remote share."""
	if not place or not isinstance(place, str):
		return place or ""
	rows = mountPairs(mounts)
	key = place.rstrip("/") or "/"
	def owner(value):
		return next(((s, m.rstrip("/") or "/") for s, m in sorted(rows, key=lambda r: len(r[1]), reverse=True)
			if value == m.rstrip("/") or value.startswith(m.rstrip("/") + "/")), ("", ""))
	source, mount = owner(key)
	# Resolve only local aliases. A network mount is identified without touching it.
	if source.startswith("/dev/") or not source or mount in ("/", "/media"):
		if key.startswith(("/media/net/", "/media/autofs/", "/autofs/")):
			return place
		if key.startswith(("/media/", "/run/media/", "/mnt/", "/hdd")):
			try:
				# Inspect local components only; never lstat a remote descendant.
				parts, current, links = key.split("/"), "", 0
				while parts:
					part = parts.pop(0)
					if not part or part == ".":
						continue
					if part == "..":
						current = path.dirname(current)
						continue
					candidate = current.rstrip("/") + "/" + part
					source, mount = owner(candidate)
					if candidate.startswith(("/media/net/", "/media/autofs/", "/autofs/")) or (source and
						not source.startswith("/dev/") and mount not in ("/", "/media")):
						break
					if path.islink(candidate):
						links += 1
						if links > 40:
							return place
						target = readlink(candidate)
						if target.startswith("/"):
							current = ""
						parts = target.split("/") + parts
					else:
						current = candidate
			except (OSError, ValueError):
				pass
	if source.startswith("//") or ":/" in source:
		# Only the share path is public, never the server authority or user info.
		remote = source[2:].partition("/")[2] if source.startswith("//") else source.partition(":/")[2]
		share = unescapeMountPath(remote).rstrip("/").rsplit("/", 1)[-1]
		return _storagePathText(place, share, 0)
	if not device and source.startswith("/dev/") and mount not in ("/", "/media"):
		device = path.basename(path.realpath(source))
	if not device or not DEVICE_NAME_RX.fullmatch(device):
		return place
	base = re.sub(r"p[0-9]+$", "", device) if device.startswith(("mmcblk", "nvme")) else re.sub(r"[0-9]+$", "", device)
	model = ""
	for root in ("/sys/block/" + base, sysBlockPath(base)):
		try:
			model = readFile(root + "/device/model")
			if model:
				break
		except OSError:
			pass
	name = model or deviceLabel(device) or _mmcProductName(base)
	if not name:
		return place
	# Kernel sector counts are always in 512-byte units, including 4K-sector drives.
	size = 0
	for filename in (sysBlockPath(device) + "/size", "/sys/block/" + base + "/size"):
		try:
			size = int(readFile(filename)) * 512
			if size > 0:
				break
		except (OSError, ValueError):
			pass
	return _storagePathText(place, name, size)


def _storagePathText(place, name, size):
	"""Format an immutable metadata snapshot, with no filesystem or native calls."""
	name = " ".join((name or "").encode("utf-8", "replace").decode("utf-8").split())[:160]
	if not name:
		return place
	capacity = ""
	if size > 0:
		unit, factor = ("TB", 10 ** 12) if size >= 10 ** 12 else ("GB", 10 ** 9)
		capacity = ("%.1f" % (size / factor)).rstrip("0").rstrip(".").replace(".", ",") + " " + unit
	return "%s  (%s%s)" % (place, name, ", " + capacity if capacity else "")


def mediaLabelName(label):
	"""A single safe path component; reserved names stay with their existing owners."""
	name = "".join(c if c.isalnum() or c in "-_" else "_" for c in label)[:32]
	if not name or name.casefold() in set(BIND_NAMES) | {"net", "autofs"}:
		return ""
	return name

def deviceFsType(device):
	"""filesystem type found by udev on /dev/<device>: the name; "" when udev writes these files but has none for the
	device (no filesystem, or udev not finished yet); None when there is no such information (mount -t auto decides)"""
	try:
		return readFile(FSTYPE_DIR + device)
	except (IOError, OSError):
		return "" if path.isdir(FSTYPE_DIR) else None

def kernelFilesystems():
	"""filesystem types the kernel can mount now (/proc/filesystems, without the nodev ones)"""
	result = set()
	try:
		with open(FILESYSTEMS_FILE) as f:
			for line in f:
				parts = line.split()
				if len(parts) == 1:
					result.add(parts[0])
	except (IOError, OSError):
		pass
	return result

def mountArguments(device, fstype, target):
	"""argument list for mount (program, argv0, arguments): -t <type> only for a type the kernel knows (ntfs goes
	through -t auto to the mount.ntfs-3g helper listed in /etc/filesystems), utf8 only for vfat (other filesystems
	refuse the option)"""
	fsarg = fstype if fstype and fstype in kernelFilesystems() else "auto"
	options = "noatime,utf8" if fstype in UTF8_FS else "noatime"
	return ("mount", "mount", "-t", fsarg, "-o", options, "/dev/" + device, target)

def isBootSlot(device):
	# The partition name comes from the kernel, without reading the file system.
	if device in _boot_slots:
		return True
	if device in _not_boot_slots:
		return False
	try:
		from Components.HdsPornireMultipla import _cheiValori, _text
		name = _cheiValori(_text(sysBlockPath(device) + "/uevent")).get("PARTNAME", "")
		if re.fullmatch(r"(?:rootfs|kernel)[0-9]+", name):
			_boot_slots.add(device)
			return True
		if re.fullmatch(r"rootfs[0-9]+", deviceLabel(device), re.IGNORECASE):
			_boot_slots.add(device)
			return True
		_not_boot_slots.add(device)
		return False
	except (ImportError, OSError, ValueError):
		return False

def probeFsType(device):
	"""filesystem type on /dev/<device> read by blkid (only when udev has none); "" when there is none or blkid fails.
	Called only on the reading thread."""
	if not DEVICE_NAME_RX.fullmatch(device or ""):
		return ""
	try:
		data = subprocess.run(["blkid", "-p", "-s", "TYPE", "-o", "value", "/dev/" + device],
			stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2)
		value = data.stdout.decode("utf-8", "replace").strip() if data.returncode == 0 else ""
		return value if re.fullmatch(r"[A-Za-z0-9_]{1,32}", value) else ""
	except (OSError, subprocess.SubprocessError):
		return ""

def probeBootSlot(device):
	# Called only on the read thread, once upon connection.
	if isBootSlot(device):
		return True
	try:
		data = subprocess.run(["blkid", "-p", "-s", "LABEL", "-o", "value", "/dev/" + device],
			stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2)
		if data.returncode not in (0, 2):
			raise OSError("eticheta indisponibila")
		label = data.stdout.decode("utf-8", "replace").strip()
		if re.fullmatch(r"rootfs[0-9]+", label, re.IGNORECASE):
			_boot_slots.add(device)
			return True
		return False
	except (OSError, subprocess.SubprocessError):
		raise OSError("eticheta indisponibila")

DEVTYPE_UDEV = 0
DEVTYPE_DEVFS = 1

def modelPaths(phys):
	"""where the model of a block device may be, given its sysfs path without "/sys": the device folder itself (at start),
	the disk of a hotplug event (.../block/sda) and the disk of a partition event (.../block/sda/sda1)"""
	base = "/sys" + phys.rstrip("/")
	return [base + "/model", base + "/device/model", path.dirname(base) + "/device/model"]


class Harddisk:
	def __init__(self, device):
		self.device = device

		if access("/run/udev", 0) or access("/dev/.udev", 0):
			self.type = DEVTYPE_UDEV
		elif access("/dev/.devfsd", 0):
			self.type = DEVTYPE_DEVFS
		else:
			# Without udev and devfs, /dev is static; device names are like udev.
			self.type = DEVTYPE_UDEV

		self.max_idle_time = 0
		self.idle_running = False
		self.timer = None

		self.dev_path = ''
		self.disk_path = ''
		self.phys_path = path.realpath(self.sysfsPath('device'))

		if self.type == DEVTYPE_UDEV:
			self.dev_path = '/dev/' + self.device
			self.disk_path = self.dev_path

		elif self.type == DEVTYPE_DEVFS:
			tmp = readFile(self.sysfsPath('dev')).split(':')
			s_major = int(tmp[0])
			s_minor = int(tmp[1])
			for disc in listdir("/dev/discs"):
				dev_path = path.realpath('/dev/discs/' + disc)
				disk_path = dev_path + '/disc'
				try:
					rdev = stat(disk_path).st_rdev
				except OSError:
					continue
				if s_major == major(rdev) and s_minor == minor(rdev):
					self.dev_path = dev_path
					self.disk_path = disk_path
					break

		print("new Harddisk", self.device, '->', self.dev_path, '->', self.disk_path)
		self.startIdle()

	def __lt__(self, ob):
		return self.device < ob.device

	def partitionPath(self, n):
		if self.type == DEVTYPE_UDEV:
			return self.dev_path + n
		elif self.type == DEVTYPE_DEVFS:
			return self.dev_path + '/part' + n

	def sysfsPath(self, filename):
		return path.realpath('/sys/block/' + self.device + '/' + filename)

	def stop(self):
		if self.timer:
			self.timer.stop()
			self.timer.callback.remove(self.runIdle)

	def bus(self):
		# CF (7025 specific)
		if self.type == DEVTYPE_UDEV:
			ide_cf = False	# FIXME
		elif self.type == DEVTYPE_DEVFS:
			ide_cf = self.device[:2] == "hd" and "host0" not in self.dev_path

		internal = "pci" in self.phys_path

		if ide_cf:
			ret = "External (CF)"
		elif internal:
			ret = "Internal"
		else:
			ret = "External"
		return ret

	def diskSize(self):
		try:
			cap = int(readFile(self.sysfsPath('size')))
		except (OSError, ValueError):
			return 0
		return cap // 1000 * 512 // 1000

	def capacity(self):
		cap = self.diskSize()
		if cap == 0:
			return ""
		return "%d.%03d GB" % (cap//1000, cap%1000)

	def model(self):
		if self.device.startswith("mmcblk"):
			return _mmcProductName(self.device) or self.device
		try:
			if self.device[:2] == "hd":
				model = readFile('/proc/ide/' + self.device + '/model')
				if model:
					return model
			elif self.device[:2] == "sd":
				vendor = readFile(self.sysfsPath('device/vendor'))
				model = readFile(self.sysfsPath('device/model'))
				if vendor and model:
					return vendor + '(' + model + ')'
			else:
				assert False, "no hdX or sdX"
		except OSError:
			pass
		return _("Disc %s: metadate indisponibile") % self.device

	def findMount(self):
		"""HDSatelit: name required by other image plugins (foreign web interface): where a disk partition is currently mounted
		(/dev/sda1 for sda, /dev/mmcblk1p1 for mmcblk1), or None. The first location from /proc/mounts."""
		disc = path.realpath(self.dev_path or ("/dev/" + self.device))
		for source, mountpoint in readMounts():
			if not source.startswith("/dev/"):
				continue
			real = path.realpath(source)
			if isBootSlot(path.basename(real)):
				continue
			rest = real[len(disc):] if real.startswith(disc) else None
			if rest is not None and (rest == "" or rest.isdigit() or (rest[:1] == "p" and rest[1:].isdigit())):
				return mountpoint
		return None

	def free(self):
		# 09.11.2026: old synchronous API. A read in progress does not mean the disk is absent.
		mountpoint = self.findMount()
		if mountpoint:
			try:
				value = statvfs(mountpoint)
				return value.f_bfree // 1000 * value.f_bsize // 1000
			except OSError:
				pass
		return -1

	def freeAsync(self):
		# 09.11.2026: background reading is requested explicitly, with None while waiting.
		from Components.HdsStocareDisc import statvfs as statCache
		mountpoint = self.findMount()
		value = statCache(mountpoint) if mountpoint else None
		return value.f_bfree // 1000 * value.f_bsize // 1000 if value is not None else None

	def numPartitions(self):
		numPart = -1
		if self.type == DEVTYPE_UDEV:
			try:
				devdir = listdir('/dev')
			except OSError:
				return -1
			for filename in devdir:
				if filename.startswith(self.device):
					numPart += 1

		elif self.type == DEVTYPE_DEVFS:
			try:
				idedir = listdir(self.dev_path)
			except OSError:
				return -1
			for filename in idedir:
				if filename.startswith("disc"):
					numPart += 1
				if filename.startswith("part"):
					numPart += 1
		return numPart

	def unmount(self):
		try:
			with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as mounts:
				lines = mounts.readlines()
		except IOError:
			return -1

		cmd = ["umount"]

		for line in lines:                                                                          
			parts = line.split()
			if len(parts) < 2:
				continue
			real_path = path.realpath(parts[0])                                                 
			if not real_path[-1].isdigit():                                                     
				continue                                                                    
			try:                                                                                
				if MajorMinor(real_path) == MajorMinor(self.partitionPath(real_path[-1])):
					# every mount of the partition (since 0.7.5 /media/hdd can be a bind of the system's mount)
					cmd.append(unescapeMountPath(parts[1]))
			except OSError:
				pass

		return runCommand(cmd)

	def createPartition(self):
		# the partition table goes to sfdisk on its standard input (was printf ... | sfdisk)
		return runCommand(["sfdisk", "-f", "-uS", self.disk_path], data = b"8,\n;0,0\n;0,0\n;0,0\ny\n")

	def mkfs(self):
		cmd = ["mkfs.ext3"]
		if self.diskSize() > 4 * 1024:
			cmd += ["-T", "largefile"]
		cmd += ["-m0", "-O", "dir_index", self.partitionPath("1")]
		return runCommand(cmd)

	def mount(self):
		try:
			fstab = open("/etc/fstab", encoding="utf-8", errors="surrogateescape")
		except IOError:
			return -1

		lines = fstab.readlines()
		fstab.close()

		res = -1
		for line in lines:
			parts = line.strip().split(" ")
			real_path = path.realpath(parts[0])                                                 
			if not real_path[-1].isdigit():                                                     
				continue                                                                    
			try:                                                                                
				if MajorMinor(real_path) == MajorMinor(self.partitionPath(real_path[-1])):
					res = runCommand(["mount", "-t", "ext3", parts[0]])
					break
			except OSError:
				pass

		return res

	def createMovieFolder(self):
		try:
			makedirs(resolveFilename(SCOPE_HDD))
		except OSError:
			return -1
		return 0

	def fsck(self):
		# We autocorrect any failures
		# TODO: we could check if the fs is actually ext3
		return runCommand(["fsck.ext3", "-f", "-p", self.partitionPath("1")])

	def killPartition(self, n):
		part = self.partitionPath(n)

		if access(part, 0):
			res = runCommand(["dd", "bs=512", "count=3", "if=/dev/zero", "of=" + part])
		else:
			res = 0

		return res

	errorList = [ _("Everything is fine"), _("Creating partition failed"), _("Mkfs failed"), _("Mount failed"), _("Create movie folder failed"), _("Fsck failed"), _("Please Reboot"), _("Filesystem contains uncorrectable errors"), _("Unmount failed")]

	def initialize(self):
		self.unmount()

		# Udev tries to mount the partition immediately if there is an
		# old filesystem on it when fdisk reloads the partition table.
		# To prevent that, we overwrite the first 3 sectors of the
		# partition, if the partition existed before. That's enough for
		# ext3 at least.
		self.killPartition("1")

		if self.createPartition() != 0:
			return -1

		if self.mkfs() != 0:
			return -2

		if self.mount() != 0:
			return -3

		if self.createMovieFolder() != 0:
			return -4

		return 0

	def check(self):
		self.unmount()

		res = self.fsck()
		if res & 2 == 2:
			return -6

		if res & 4 == 4:
			return -7

		if res != 0 and res != 1:
			# A sum containing 1 will also include a failure
			return -5

		if self.mount() != 0:
			return -3

		return 0

	def getDeviceDir(self):
		return self.dev_path

	def getDeviceName(self):
		return self.disk_path

	# the HDD idle poll daemon.
	# as some harddrives have a buggy standby timer, we are doing this by hand here.
	# first, we disable the hardware timer. then, we check every now and then if
	# any access has been made to the disc. If there has been no access over a specifed time,
	# we set the hdd into standby.
	def readStats(self):
		try:
			l = readFile("/sys/block/%s/stat" % self.device)
			(nr_read, _, _, _, nr_write) = l.split()[:5]
			return int(nr_read), int(nr_write)
		except (OSError, ValueError):
			return -1,-1

	def startIdle(self):
		self.last_access = time.time()
		self.last_stat = 0
		self.is_sleeping = False
		from enigma import eTimer

		# disable HDD standby timer
		Console().ePopen(("hdparm", "hdparm", "-S0", self.disk_path))
		self.timer = eTimer()
		self.timer.callback.append(self.runIdle)
		self.idle_running = True
		self.setIdleTime(self.max_idle_time) # kick the idle polling loop

	def runIdle(self):
		if not self.max_idle_time:
			return
		t = time.time()

		idle_time = t - self.last_access

		stats = self.readStats()
		print("nr_read", stats[0], "nr_write", stats[1])
		l = sum(stats)
		print("sum", l, "prev_sum", self.last_stat)

		if l != self.last_stat and l >= 0: # access
			print("hdd was accessed since previous check!")
			self.last_stat = l
			self.last_access = t
			idle_time = 0
			self.is_sleeping = False
		else:
			print("hdd IDLE!")

		print("[IDLE]", idle_time, self.max_idle_time, self.is_sleeping)
		if idle_time >= self.max_idle_time and not self.is_sleeping:
			self.setSleep()
			self.is_sleeping = True

	def setSleep(self):
		Console().ePopen(("hdparm", "hdparm", "-y", self.disk_path))

	def setIdleTime(self, idle):
		self.max_idle_time = idle
		if self.idle_running:
			if not idle:
				self.timer.stop()
			else:
				self.timer.start(idle * 100, False)  # poll 10 times per period.

	def isSleeping(self):
		return self.is_sleeping

class Partition:
	def __init__(self, mountpoint, device = None, description = "", force_mounted = False, is_hotplug = None):
		self.mountpoint = mountpoint
		self._description = description
		self.force_mounted = force_mounted
		self.is_hotplug = force_mounted if is_hotplug is None else is_hotplug
		self.device = device

	@property
	def description(self):
		fallback = _("Discul de pornire") if getattr(self, "system_disk", False) else self._description
		place = self.mountpoint
		if not place:
			return fallback
		text = storagePathName(place, self.device)
		return text if text != place else fallback

	@description.setter
	def description(self, value):
		self._description = value

	def stat(self):
		# 09.11.2026: legacy callers receive the final result of this read.
		if not self.mountpoint or self.device and isBootSlot(self.device):
			return None
		return statvfs(self.mountpoint)

	def statAsync(self):
		# 09.11.2026: screens that collect later explicitly choose the asynchronous cache.
		from Components.HdsStocareDisc import statvfs as statCache
		if not self.mountpoint or self.device and isBootSlot(self.device):
			return None
		return statCache(self.mountpoint)

	def freeAsync(self):
		s = self.statAsync()
		return s.f_bavail * s.f_bsize if s is not None else None

	def totalAsync(self):
		s = self.statAsync()
		return s.f_blocks * s.f_bsize if s is not None else None

	def free(self):
		try:
			s = self.stat()
			return s.f_bavail * s.f_bsize if s is not None else None
		except (OSError, TypeError):
			return None

	def total(self):
		try:
			s = self.stat()
			return s.f_blocks * s.f_bsize if s is not None else None
		except (OSError, TypeError):
			return None

	def tabbedDescription(self):
		# HDSatelit: names from other images (MediaScanner and their recording list): description and location, with a Tab between them;
		# network mounts already have a human-given name.
		if (self.mountpoint or "").startswith(("/media/net", "/media/autofs")):
			return self.description
		return "%s\t%s" % (self.description, self.mountpoint)

	def mounted(self, mounts = None):
		# mounts: the (source, mountpoint) pairs of readMounts(), when the caller has them already (getMountedPartitions),
		# or the getProcMounts() rows a plugin from another image passes (mountPairs)
		if self.device and isBootSlot(self.device):
			return False
		if self.force_mounted:
			return True
		mounts = mountPairs(mounts)
		if self.device and self.is_hotplug:
			# hotplug partitions: the mountpoint is whatever /proc/mounts says now, unless the partition is shown under
			# its stable name (/media/hdd, a link to where the system mounted it, or since 0.7.5 a bind of that mount: one of
			# the mountpoints found)
			found = _mountpointsIn(self.device, mounts)
			mountpoint = found[0] if found else None
			if mountpoint is None:
				return False
			if (self.mountpoint or "").rstrip("/") in [m.rstrip("/") for m in found]:
				return True
			if self.mountpoint != mountpoint and not isAliasOf(self.mountpoint, mountpoint):
				self.mountpoint = mountpoint
			return True
		return any(self.mountpoint == mountpoint and not (source.startswith("/dev/") and
			isBootSlot(path.basename(path.realpath(source)))) for source, mountpoint in mounts)

	def filesystem(self, mounts = None):
		"""the filesystem type of this partition (ext4, vfat ...) from /proc/mounts, "" when it is not mounted; the name and
		argument of other images (NeoBoot passes their getProcMounts() rows). The device is looked for first: here the
		mountpoint can be /media/hdd, a link or a bind of where the system mounted it, which /proc/mounts does not show."""
		if not self.mountpoint:
			return ""
		randuri = []
		if mounts is not None and not isinstance(mounts, str):
			# the (source, mountpoint) pairs read here have no type: then /proc/mounts is read
			randuri = [r for r in mounts if isinstance(r, (list, tuple)) and len(r) >= 3]
		if not randuri:
			randuri = [r for r in getProcMounts() if len(r) >= 3]
		if self.device:
			dev = "/dev/" + self.device
			for r in randuri:
				if r[0] == dev or (r[0].startswith("/dev/") and path.realpath(r[0]) == dev):
					return r[2]
		loc = self.mountpoint.rstrip("/") or "/"
		real = path.realpath(loc)
		for r in randuri:
			m = unescapeMountPath(r[1]).rstrip("/") or "/"
			if m == loc or m == real:
				return r[2]
		return ""

class SystemDiskPartition(Partition):
	"""The partition of the external disk the image runs from, mounted a second time on a stable name (see
	HarddiskManager.addSystemDisk). Its device is also on /, so mounted() looks at the stable name only."""
	def __init__(self, mountpoint, device, description, physdev, removable = False):
		Partition.__init__(self, mountpoint, device, description, is_hotplug = True)
		self.system_disk = True
		self.physdev = physdev
		self.has_partitions = False
		self.is_cdrom = False
		self.usb = "/usb" in physdev
		self.sata = not self.usb and isSataPhysdev(physdev)
		self.removable = removable

	def mounted(self, mounts = None):
		if getattr(self, "date_imagine", None):
			from Components.HdsStocare import dateImagineMontate
			return dateImagineMontate(self.date_imagine, self.mountpoint)
		found = _mountpointsIn(self.device, mountPairs(mounts))
		return any(self.mountpoint == m or isAliasOf(self.mountpoint, m) for m in found)

DEVICEDB_SR = \
	{"dm8000":
		{
			"/devices/pci0000:01/0000:01:00.0/host0/target0:0:0/0:0:0:0": _("DVD Drive"),
			"/devices/pci0000:01/0000:01:00.0/host1/target1:0:0/1:0:0:0": _("DVD Drive"),
			"/devices/platform/brcm-ehci-1.1/usb2/2-1/2-1:1.0/host3/target3:0:0/3:0:0:0": _("DVD Drive"),
		},
	"dm800":
	{
	},
	"dm7025":
	{
	}
	}

DEVICEDB = \
	{"dm8000":
		{
			"/devices/platform/brcm-ehci.0/usb1/1-1/1-1.1/1-1.1:1.0": _("Front USB Slot"),
			"/devices/platform/brcm-ehci.0/usb1/1-1/1-1.2/1-1.2:1.0": _("Back, upper USB Slot"),
			"/devices/platform/brcm-ehci.0/usb1/1-1/1-1.3/1-1.3:1.0": _("Back, lower USB Slot"),
			"/devices/platform/brcm-ehci.0/usb1/1-1/1-1.1/1-1.1:1.0": _("Front USB Slot"),
			"/devices/platform/brcm-ehci-1.1/usb2/2-1/2-1:1.0/": _("Internal USB Slot"),
			"/devices/platform/brcm-ohci-1.1/usb4/4-1/4-1:1.0/": _("Internal USB Slot"),
		},
	"dm800":
	{
		"/devices/platform/brcm-ehci.0/usb1/1-2/1-2:1.0": "Upper USB Slot",
		"/devices/platform/brcm-ehci.0/usb1/1-1/1-1:1.0": "Lower USB Slot",
	},
	"dm7025":
	{
		"/devices/pci0000:00/0000:00:14.1/ide1/1.0": "CF Card Slot", #hdc
		"/devices/pci0000:00/0000:00:14.1/ide0/0.0": "Internal Harddisk"
	}
	}

class HarddiskManager:
	def __init__(self):
		self.hdd = [ ]
		self.cd = ""
		self.partitions = [ ]
		self.devices_scanned_on_init = [ ]
		# hotplug partitions not listed yet (not mounted, or waiting for their stable name): device -> Partition
		self.pending = {}
		# stable name given to a partition mounted elsewhere: device -> /media/<name> (a link)
		self.aliases = {}
		# mount commands running now: device -> target
		self.busy = {}
		# how many times the filesystem type was not known yet: device -> count
		self.fstype_tries = {}
		self.mount_timers = {}
		self.console = None
		self.stale_checked = False
		self.media_recovery_error = True
		self.hdd_uuid = ""
		self.media_names = {}
		# before any disk is named at this start (SBD1)
		self.card_names_mode = self.readCardMode()
		self.label_aliases = {}
		self.chosen_aliases = {}
		self.media_alias_targets = {}
		self.media_stable = {}
		self.media_deferred = {}
		self.media_messages = {}
		self.media_name_timer = None
		self.media_name_lock = threading.RLock()
		self.media_allocation_lock = threading.RLock()
		self.mount_errors = {}
		self.mount_timeouts = set()
		self._initializing = True

		self.on_partition_list_change = CList()

		# fixed mountpoints first, so a partition mounted on one of them is not listed twice
		p = [
					("/media/hdd", _("Harddisk")),
					("/media/card", _("Card")),
					("/media/cf", _("Compact Flash")),
					("/media/mmc1", _("MMC Card")),
					("/media/net", _("Network Mount")),
					("/media/ram", _("Ram Disk")),
					("/media/usb", _("USB Stick")),
					("/", _("Internal Flash"))
				]

		self.partitions.extend([ Partition(mountpoint = x[0], description = x[1]) for x in p ])

		try:
			cmdline = readFile("/proc/cmdline")
		except IOError:
			cmdline = ""
		self.system_disk = rootDeviceName(cmdline, readMounts())
		external_root = self.externalRoot()
		# The large disk partition the image boots from (or None): it takes /media/hdd before a remembered stick.
		self.system_partition = external_root["partitie"] if external_root else None
		# 0.8.0 (HDD0312A): the disk of the image found only in mountinfo (a ZGEMMA started from its stick) holds /media/hdd
		# only as a fallback, when no other partition takes it (_systemMountPlan, hddOwnerWaits)
		self.system_fallback = bool(external_root and external_root.get("rezerva"))
		self.system_root_data = bool(external_root and external_root.get("dosar_date"))
		self.system_data_status = ""
		if external_root:
			self.system_disk = external_root["disc"]
		from Components.HdsMontareDiscuri import recuperareLaPornire
		recuperareLaPornire(self, lambda: self._enumeraDupaRecuperare(external_root))

	def _enumeraDupaRecuperare(self, external_root):
		# Called on main only after recovery and metadata reads finish on the worker.
		if self.media_recovery_error:
			self._initializing = False
			return
		self.enumerateBlockDevices()
		self.ensureDreamData()
		if external_root and not external_root.get("rezerva"):
			# before the sticks, so /hdd/movie/ is on the disk; a stick that had /media/hdd gives it up, unless the name
			# was chosen by hand for it (hddOwnerWaits, media_names)
			self.addSystemDisk(external_root)
		# partitions the base system mounted before enigma2 started get their stable names now: before any screen (a
		# timer recording right after a wake-up needs /media/hdd) and before any listener, so a stick present at start
		# does not raise an "add" event (the media scanner would walk it and show a message over the first screen).
		# Links only: no command runs while the modules are still loading.
		for device in self.pendingDevices():
			if device in self.pending:
				self.mountIfNeeded(device, True, True)
		if external_root and external_root.get("rezerva"):
			# 0.8.0 (HDD0312A): the stick of a ZGEMMA started from it (the slot is seen only in mountinfo) is mounted after
			# the other disks and sticks, in the same queue: it takes /media/hdd only when none of them took it, so a
			# receiver with a disk keeps its recordings where they were; without any disk /hdd leads onto the stick
			self.addSystemDisk(external_root)
		# Only module startup may wait; an eTimer continuation must serve remote and web.
		if not getattr(self, "_hds_recovery_delayed", False):
			self.waitStableNames()
		self._initializing = False
		# UsageConfig may have applied this before the delayed enumeration completed.
		import sys
		config = getattr(sys.modules.get("Components.config"), "config", None)
		standby = getattr(getattr(config, "usage", None), "hdd_standby", None)
		if standby is not None:
			for name, hdd in self.HDDList():
				hdd.setIdleTime(int(standby.value))
		# Initial add notifications were suppressed; existing bars still need the count.
		if getattr(self, "_hds_recovery_delayed", False) and getattr(self, "on_partition_list_change", None):
			for part in self.partitions:
				if getattr(part, "device", None):
					self.on_partition_list_change("change", part)

	def _dreamDataAlive(self, request):
		import sys
		return (getattr(self, "_dream_data_request", None) is request and
			not getattr(sys.modules.get("Screens.Standby"), "iesireCeruta", None))

	def ensureDreamData(self):
		"""A single request; reads on the worker, commands and notification on the UI."""
		if machineBuild() not in ("dreamone", "dreamtwo") or getattr(self, "_dream_data_request", None) is not None:
			return False
		request = {"dream_data": True}
		self._dream_data_request = request
		def ready(result):
			if not self._dreamDataAlive(request):
				self._dream_data_request = None
				return
			plan = result.get("valoare") if result["stare"] == "gata" else None
			if not plan:
				self._dream_data_request = None
				print("[Harddisk] internal data: %s" % (result.get("eroare") or "not identified or unavailable"))
				return
			request.update(plan)
			if plan.get("mounted"):
				self._dreamDataPublished(request)
				return
			device = plan["device"]
			if device in self.busy or device in self.mount_timeouts:
				self._dream_data_request = None
				return
			self.busy[device] = "/data"
			if not self.run(plan["args"], self._dreamDataFinished, [request]):
				self.busy.pop(device, None)
				self._dream_data_request = None
		if not self._queueMountPlan(("date-interne",), self.dreamDataPlan, ready, termen=4):
			self._dream_data_request = None
			return False
		return True

	def dreamDataPlan(self):
		from Components.HdsStocareMontare import inTermen
		with self.media_allocation_lock:
			rows = dreamDataMounts()
			data = [r for r in rows if r[2] == "/data"]
			if data:
				# Init or the user has already chosen the source. We do not change it.
				return {"mounted": "/data"} if len(data) == 1 else None
			identity = dreamDataIdentity()
			if not identity or not inTermen():
				return
			mounted = [r for r in rows if r[0] == identity["devno"]]
			if any(r[2] in ("/", "/oldroot", "/boot") or r[1] != "/" for r in mounted):
				return
			if mounted:
				return {"mounted": mounted[0][2]}
			if path.lexists("/data"):
				if path.islink("/data") or not path.isdir("/data") or listdir("/data"):
					return
			elif inTermen():
				makedirs("/data")
			if not inTermen():
				return
			# Review init after reading identity; we do not overwrite a mount that arrived in the meantime.
			current = dreamDataMounts()
			if rows != current:
				data = [r for r in current if r[2] == "/data"]
				return {"mounted": "/data"} if len(data) == 1 else None
			identity["args"] = mountArguments(identity["device"], identity["fstype"], "/data")
			return identity

	def _dreamDataPublished(self, request):
		if not self._dreamDataAlive(request):
			return
		place = request["mounted"]
		p = next((p for p in self.partitions if p.mountpoint == place), None)
		if p is None:
			# Fixed location, no hdd name, USB, media scanner, or recording preferences.
			p = Partition(place, description=_("Date interne"))
			self.partitions.append(p)
		self._dream_data_request = None
		self.on_partition_list_change("change", p)

	def _dreamDataFinished(self, data, retval, extra_args):
		request = extra_args[0]
		device = request["device"]
		# After the timeout, the process may still be working; the second mount remains forbidden.
		if device in self.mount_timeouts:
			return
		self.busy.pop(device, None)
		if not self._dreamDataAlive(request):
			self._dream_data_request = None
			return
		def verify():
			return any(r[:3] == (request["devno"], "/", "/data") and r[3] == request["fstype"] for r in dreamDataMounts())
		def ready(result):
			if result["stare"] == "gata" and result["valoare"] and self._dreamDataAlive(request):
				request["mounted"] = "/data"
				self._dreamDataPublished(request)
			else:
				self._dream_data_request = None
				print("[Harddisk] internal data: mount not confirmed (%s)" % retval)
		if not self._queueMountPlan(("date-interne-verificare",), verify, ready):
			self._dream_data_request = None

	def waitStableNames(self, termen = STABLE_NAMES_WAIT):
		"""The plans above run one device after another (_queueMountPlan), and the next one starts from the answer of
		the previous one, which an eTimer brings: before the main loop only the first device would get its link. The
		plugins are imported before the main loop and some read /media/<name> right then (a softcam manager with its
		binaries on /media/usb puts its folders back to the defaults when they are missing). So wait here, at most
		`termen` seconds, for the links of the partitions already mounted; the disk work stays on the worker threads."""
		if not getattr(self, "_mount_plan_queue", None):
			return True
		inceput = time.monotonic()
		try:
			from Components.HdsStocareMontare import culegeAcum
			gata = culegeAcum(self, lambda: not self._mount_plan_queue, termen)
		except Exception as err:
			print("[Harddisk] stable names at start: %s" % err)
			return False
		print("[Harddisk] stable names at start: %s in %.2f s" % ("ready" if gata else "not all ready", time.monotonic() - inceput))
		return gata

	def externalRoot(self):
		"""the image runs from a big external disk, in a folder of its partition (Components/HdsStocare.discRadacina)"""
		try:
			from Components.HdsStocare import discRadacina, dateRadacina, discPartajatMontat
			return discRadacina() or dateRadacina() or discPartajatMontat()
		except Exception as err:
			print("[Harddisk] where the image runs from: %s" % err)
			return None

	def addSystemDisk(self, root):
		def gata(rez):
			if rez["stare"] != "gata" or rez["valoare"] is None:
				# HDD0312A: the plan passed its deadline (a slow start, as on the ZGEMMA started from its stick): tried again
				# on the same timer as the fallback; before, the disk stayed out until Montarea discurilor was opened
				if self.retryFallback(root):
					print("[Harddisk] %s: the plan of the disk of the image was late (%s); trying again" % (root["partitie"], rez["stare"]))
				else:
					print("[Harddisk] %s: the plan of the disk of the image was late (%s), no try left; Montarea discurilor mounts it again" % (root["partitie"], rez["stare"]))
				return
			if not rez["valoare"]:
				return
			if isinstance(rez["valoare"], dict):
				# HDD0312A: a disk is still being named or mounted; the fallback looks again a little later
				self.retryFallback(root)
				return
			place, args = rez["valoare"]
			if args:
				self.busy[root["partitie"]] = place
				self.run(args, self.systemMountFinished, [root, place], timeout=SYSTEM_MOUNT_TIMEOUT)
			else:
				self.addSystemPartition(root, place)
		return self._queueMountPlan(("sistem", root["partitie"]), lambda: self.systemMountPlan(root), gata)

	def _queueMountPlan(self, key, reader, callback, termen=3):
		if getattr(self, "media_recovery_error", False):
			return False
		# 09.11.2026: worker lock does not guarantee request order. The
		# queue keeps the boot disk, then the order from pendingOrder,
		# without any waiting on the UI thread.
		if not hasattr(self, "_mount_plan_queue"):
			self._mount_plan_queue = []
		if any(task[0] == key for task in self._mount_plan_queue):
			return False
		self._mount_plan_queue.append((key, reader, callback, termen))
		if len(self._mount_plan_queue) == 1:
			self._startMountPlan()
		return True

	def _startMountPlan(self):
		if not self._mount_plan_queue:
			return
		from Components.HdsStocareMontare import executa
		key, reader, callback, termen = self._mount_plan_queue[0]
		def gata(rez):
			try:
				callback(rez)
			finally:
				self._mount_plan_queue.pop(0)
				self._startMountPlan()
		if not executa(self, key, reader, gata, termen=termen):
			# 0.8.0 (MNT1): the same work is already running outside the queue; gata would never come and the queue would
			# stop for every disk
			print("[Harddisk] %s: the same work is already running, skipped" % (key,))
			self._mount_plan_queue.pop(0)
			self._startMountPlan()

	def systemMountPlan(self, root):
		with self.media_allocation_lock:
			return self._systemMountPlan(root)

	def _systemMountPlan(self, root):
		# Recordings are stored in the partition root, outside the image folder.
		from Components.HdsStocareMontare import inTermen
		if not inTermen():
			return
		if root.get("dosar_date"):
			return self._systemDataPlan(root)
		device = root["partitie"]
		mountpoints = findMountpoints(device)
		stable = [m.rstrip("/") for m in mountpoints if isMediaName(m)]
		hdd = MEDIA_ROOT + "hdd"
		if hdd in stable and self.media_names.get(deviceUuid(device)) in (None, "hdd"):
			return hdd, None
		if stable and not self.canRestoreHdd(device, mountpoints):
			return stable[0], None
		else:
			no_hdd = False
			if root.get("rezerva"):
				state = self.fallbackHdd(root.get("incercare", 0) >= len(self.FALLBACK_RETRY_MS))
				if state == "wait":
					return {"wait": True}
				no_hdd = state == "no"
			name = self.freeMediaName(deviceUuid(device), no_hdd)
			if stable and name != "hdd":
				return stable[0], None
			if name is None:
				print("[Harddisk] no free name under %s for %s" % (MEDIA_ROOT, device))
				return False
			place = MEDIA_ROOT + name
			if not inTermen():
				return
			try:
				if path.islink(place):
					unlink(place)
				if not path.isdir(place):
					makedirs(place)
			except OSError as err:
				print("[Harddisk] could not prepare %s: %s" % (place, err))
				return False
			args = mountArguments(device, deviceFsType(device), place)
			if environ.get("HDS_PROBA_MOUNT"):
				print("[Harddisk] test mode, would run: %s" % " ".join(args[1:]))
				return False
			if not inTermen():
				return
			self.busy[device] = place
			return place, args

	def canRestoreHdd(self, device, mountpoints):
		"""A USB name given at boot does not exclude the hdd for the single disk.
		We retain the manually chosen name and the priority of another data disk."""
		# On a simple UI restart we retain the single mount. On boot
		# with multiple aliases or an hdd folder remaining on tmpfs,
		# we check whether the recordings name is still missing.
		if not path.isdir(MEDIA_ROOT + "hdd") and len({m.rstrip("/") for m in mountpoints if isUnder(m, MEDIA_ROOT)}) < 2:
			return False
		uuid = deviceUuid(device)
		if self.media_names.get(uuid) not in (None, "hdd") or self.cardLeavesHdd(uuid):
			return False
		if any(d != device and self.fallbackCandidate(d, p) for d, p in list(self.pending.items())):
			return False
		return not any(p.device and p.device != device and not getattr(p, "fallback", False)
			and isMediaName(p.mountpoint) for p in self.partitions)

	def _systemDataPlan(self, root):
		"""Only a work-data bind on the USB root; never expose its whole filesystem.
		Called with media_allocation_lock on the mount worker."""
		from Components.HdsStocare import DOSAR_DATE_IMAGINE, dateImagineMontate, pregatesteDateImagine
		from Components.HdsStocareMontare import inTermen
		device, place = root["partitie"], MEDIA_ROOT + "hdd"
		if root.get("dosar_date") != DOSAR_DATE_IMAGINE:
			return False
		if dateImagineMontate(root, place):
			self.system_data_status = "montat"
			return place, None
		if device in self.mount_timeouts or device in self.busy:
			return {"wait": True}
		final = root.get("incercare", 0) >= len(self.FALLBACK_RETRY_MS)
		# A data disk is preferred even when its owner chose another media name.
		# Wait for its startup mount before deciding whether it is usable.
		for p in list(self.partitions) + list(self.pending.values()):
			dev = getattr(p, "device", None)
			if not dev or dev == device or getattr(p, "is_cdrom", False) or getattr(p, "has_partitions", False):
				continue
			if not (getattr(p, "usb", False) or getattr(p, "sata", False) or isCardPartition(dev)) or isBootSlot(dev):
				continue
			places = findMountpoints(dev)
			rows = [r for r in getProcMounts() if len(r) >= 4 and unescapeMountPath(r[1]) in places]
			fstype = next((r[2] for r in rows), "") or deviceFsType(dev)
			if not fstype and not final and dev in self.pending:
				return {"wait": True}
			if not fstype or fstype in NOT_MOUNTED_FS:
				continue
			if any("rw" in r[3].split(",") for r in rows):
				self.system_data_status = "nefolosit"
				return False
			if not final and dev in self.pending and not places:
				return {"wait": True}
		state = self.fallbackHdd(final)
		if state == "wait":
			return {"wait": True}
		# Unlike a multiboot partition, this folder has no purpose under another
		# name. An eligible data disk always wins; no work data is moved live.
		if state != "yes" or not self.mediaPlaceFree(place) or path.islink(place):
			self.system_data_status = "nefolosit"
			return False
		try:
			if path.isdir(place) and listdir(place):
				self.system_data_status = "nefolosit"
				return False
			if not pregatesteDateImagine(root, inTermen) or not inTermen():
				self.system_data_status = "nefolosit"
				return False
			if not path.isdir(place):
				makedirs(place)
		except OSError as err:
			print("[Harddisk] USB work folder: %s" % err)
			self.system_data_status = "nefolosit"
			return False
		if not inTermen() or environ.get("HDS_PROBA_MOUNT"):
			return False
		self.busy[device] = place
		return place, ["mount", "mount", "--bind", DOSAR_DATE_IMAGINE, place]

	# HDD0312A: on the stick the image runs from at least this much stays free before it holds /media/hdd (plugin caches,
	# timeshift and recordings write there; the same stick keeps the settings). Below the guard of a recording on the disk
	# of the image (HdsLocInregistrari.LIBER_OPRIRE, 1 GiB): a stick a long recording filled up to the guard keeps the name.
	FALLBACK_HDD_FREE = 512 * 1024 ** 2
	# HDD0312A: while a disk the system did not mount waits for enigma2 to mount it (the boot pass of the Hotplug plugin,
	# 10 s after the main loop starts, then the mount itself, up to 15 s), the fallback looks again after these waits; the
	# timers run only in the main loop, so the first one ends when the loop starts. After the last one it decides anyway.
	FALLBACK_RETRY_MS = (15000, 15000, 15000, 15000)

	def fallbackCandidate(self, device, p):
		"""a partition waiting in pending that enigma2 itself will mount and that could take /media/hdd: a USB or SATA one
		with a filesystem, not a boot slot, not given another name by hand, not a card that leaves /media/hdd, not one that
		waits for the partition remembered in hds-disc-hdd (the same rules as freeMediaName)"""
		if getattr(p, "is_cdrom", False) or getattr(p, "has_partitions", False) or isBootSlot(device):
			return False
		if not (getattr(p, "usb", False) or getattr(p, "sata", False)):
			# enigma2 mounts only these itself (_mountPlan); a card is named only when the system mounted it
			return False
		fstype = deviceFsType(device)
		if fstype == "" or fstype in NOT_MOUNTED_FS:
			return False
		uuid = deviceUuid(device)
		chosen = self.media_names.get(uuid, "") if uuid else ""
		if chosen and chosen != "hdd":
			return False
		if self.cardLeavesHdd(uuid) or self.hddOwnerWaits(uuid):
			return False
		return True

	def fallbackHdd(self, final = False, root_path = "/"):
		"""0.8.0 (HDD0312A): may the stick of a ZGEMMA started from it (system_fallback) take /media/hdd now? "wait": a partition
		that could take the name is still waiting to be mounted by enigma2 or is being mounted (not on the last try); "no":
		less than FALLBACK_HDD_FREE free on it (root_path is on the same partition), so it takes the next free name; "yes":
		freeMediaName decides as for any disk (those the base system mounted got their names before this plan)."""
		if not final:
			for device, p in list(self.pending.items()):
				if device in self.aliases:
					# it already has its name (its announcement comes after this plan in the queue)
					continue
				if device in self.busy or self.fallbackCandidate(device, p):
					print("[Harddisk] %s may still take /media/hdd; the disk of the image waits" % device)
					return "wait"
		try:
			s = statvfs(root_path)
			free = int(s.f_bavail) * int(s.f_frsize)
		except (OSError, AttributeError, TypeError, ValueError) as err:
			print("[Harddisk] free space on the disk of the image: %s" % err)
			return "no"
		if free < self.FALLBACK_HDD_FREE:
			print("[Harddisk] only %d MB free on the disk of the image: it does not take /media/hdd" % (free // (1024 * 1024)))
			return "no"
		return "yes"

	def retryFallback(self, root):
		"""the next try of the fallback plan (FALLBACK_RETRY_MS), on an eTimer of the main loop; key "sistem:<partition>"
		in mount_timers, so Montarea discurilor sees the mount as in progress (HdsMontareDiscuri._pornireInLucru)"""
		n = root.get("incercare", 0)
		if n >= len(self.FALLBACK_RETRY_MS):
			return False
		key = "sistem:" + root["partitie"]
		old = self.mount_timers.pop(key, None)
		if old is not None:
			old.stop()
		nou = dict(root, incercare=n + 1)
		def again():
			self.mount_timers.pop(key, None)
			self.addSystemDisk(nou)
		from enigma import eTimer
		timer = eTimer()
		timer.callback.append(again)
		timer.start(self.FALLBACK_RETRY_MS[n], True)
		self.mount_timers[key] = timer
		return True

	def systemMountFinished(self, data, retval, extra_args):
		root, place = extra_args
		self.busy.pop(root["partitie"], None)
		if root.get("dosar_date"):
			from Components.HdsStocare import dateImagineMontate
			if not dateImagineMontate(root, place):
				self.system_data_status = "nefolosit"
				if root["partitie"] in self.mount_timeouts:
					# The old bind can still complete: keep its target reserved
					# until the real process answer, including a failed kill.
					self.busy[root["partitie"]] = place
				# The timeout can precede the real mount answer. The next plan
				# first reconciles mountinfo, without a second bind of a live command.
				self.retryFallback(root)
				return
			self.system_data_status = "montat"
			if any(getattr(p, "date_imagine", None) and p.device == root["partitie"] for p in self.partitions):
				return
			self.addSystemPartition(root, place)
			return
		mounted = findMountpoints(root["partitie"])
		if place not in mounted:
			self.removeEmptyDir(place)
			# If the additional mount fails, we do not lose the already mounted disk.
			for other in mounted:
				if isMediaName(other):
					self.addSystemPartition(root, other.rstrip("/"))
					break
			return
		if retval:
			# HDD0312A (.129, 03.12): the mount is started before the main loop; when the loop starts later than
			# SYSTEM_MOUNT_TIMEOUT, the deadline timer can come before the answer of mount and say 124, though the partition
			# is mounted: it was left out of the manager until Montarea discurilor was opened (reparaNecunoscute)
			print("[Harddisk] %s: mount answered %s, but it is mounted on %s; listed" % (root["partitie"], retval, place))
		self.addSystemPartition(root, place)

	def addSystemPartition(self, root, place):
		device = root["partitie"]
		if root.get("dosar_date") and (device in self.pending or any(p.device == device for p in self.partitions)):
			return True
		try:
			# An image can also boot from a large stick: it shows it as a stick, not a hard disk.
			removable = readFile("/sys/block/%s/removable" % root["disc"]) == "1"
		except (IOError, OSError):
			removable = False
		p = SystemDiskPartition(place, device, _("Discul de pornire"), root["real"], removable)
		# HDD0312A: the stick of a ZGEMMA started from it is only the fallback for /media/hdd (not remembered in hds-disc-hdd,
		# not preferred without a question by Locul inregistrarilor)
		p.fallback = bool(root.get("rezerva"))
		p.date_imagine = dict(root) if root.get("dosar_date") else None
		# 09.11.2026: delayed collection at boot does not start MediaScanner.
		p.notify_mount = False
		self.announceMounted(device, place, p)
		return True

	def getPartitionInfo(self, part):
		"""a partition lives under its disk in sysfs (/sys/class/block/sda1 -> .../block/sda/sda1; on old sysfs
		/sys/block/sda/sda1)"""
		diskpath = path.dirname(path.realpath(sysBlockPath(part)))
		disk = path.basename(diskpath)
		error = False
		removable = False
		try:
			removable = bool(int(readFile(diskpath + "/removable")))
		except (IOError, ValueError):
			error = True
		blacklisted = isSpecialMmcArea(disk) or disk == getattr(self, "system_disk", None) or isBootSlot(part)
		try:
			medium_found = int(readFile(sysBlockPath(part) + "/size")) > 0
		except (OSError, ValueError):
			medium_found = False
		return error, blacklisted, removable, False, [], medium_found

	def getBlockDevInfo(self, blockdev):
		# Raw NAND views are never user disks, regardless of the driver's major.
		if re.fullmatch(r"(?:romblock|mtdblock)[0-9]+", blockdev):
			return False, True, False, False, [], False
		devpath = "/sys/block/" + blockdev
		if not path.exists(devpath) and path.exists(sysBlockPath(blockdev) + "/partition"):
			return self.getPartitionInfo(blockdev)
		error = False
		removable = False
		blacklisted = False
		is_cdrom = False
		partitions = []
		try:
			removable = bool(int(readFile(devpath + "/removable")))
			dev = int(readFile(devpath + "/dev").split(':')[0])
			if dev in (1, 7, 31, 43): # ram, loop, mtdblock, nbd
				blacklisted = True
			if isSpecialMmcArea(blockdev) or blockdev == getattr(self, "system_disk", None):
				blacklisted = True # eMMC boot areas and the disk holding the system
			if blockdev[0:2] == 'sr':
				is_cdrom = True
			if blockdev[0:2] == 'hd':
				try:
					media = readFile("/proc/ide/%s/media" % blockdev)
					if "cdrom" in media:
						is_cdrom = True
				except IOError:
					error = True
			# check for partitions
			if not is_cdrom:
				for partition in listdir(devpath):
					if partition[0:len(blockdev)] != blockdev:
						continue
					partitions.append(partition)
			else:
				self.cd = blockdev
		except (OSError, ValueError):
			error = True
		# The size from sysfs does not spin up the disk, unlike opening /dev.
		try:
			medium_found = int(readFile(devpath + "/size")) > 0
		except (OSError, ValueError):
			medium_found = not removable

		return error, blacklisted, removable, is_cdrom, partitions, medium_found

	def enumerateBlockDevices(self):
		print("enumerating block devices...")
		try:
			devices = listdir("/sys/block")
		except OSError:
			return
		for blockdev in devices:
			error, blacklisted, removable, is_cdrom, partitions, medium_found = self.addHotplugPartition(blockdev)
			if not error and not blacklisted:
				if medium_found:
					for part in partitions:
						self.addHotplugPartition(part)
				self.devices_scanned_on_init.append((blockdev, removable, is_cdrom, medium_found))

	def is_hard_mounted(self, device):
		"""mounted on one of the fixed mountpoints (/media/hdd, /media/usb, /, ...), so already listed"""
		mountpoint = findMountpoint(device)
		if mountpoint is None:
			return False
		fixed = [x.mountpoint.rstrip("/") or "/" for x in self.partitions if not x.is_hotplug and x.mountpoint]
		return (mountpoint.rstrip("/") or "/") in fixed

	def knownPartition(self, device):
		return device in self.pending or any(x.device == device for x in self.partitions)

	def addHotplugPartition(self, device, physdev = None):
		if isPhotoFrameStorage(device):
			# LCD1412A: the disk of a photo frame that LCD4linux switches to Mini Monitor (blacklisted: no partitions read)
			print("[Harddisk] %s: disk of a photo frame, left to LCD4linux" % device)
			return False, True, False, False, [], False
		storageNamesChanged()
		_not_boot_slots.discard(device)
		# 0.8.0 (MNT1, AS268, Vu+ Duo2 with kernel 3.13): on the old sysfs, the event DEVPATH is /block/sdb/sdb1, without the
		# bus location (no /usb): the stick came out as 'not a USB or SATA disk'. A DEVPATH not under /devices/ does not say
		# where the disk is, so the location is found from /sys/block/<disk>/device, as at boot.
		if physdev and not physdev.startswith("/devices/"):
			physdev = None
		if not physdev:
			dev, part = self.splitDeviceName(device)
			try:
				physdev = path.realpath('/sys/block/' + dev + '/device')[4:]
			except OSError:
				physdev = dev
				print("couldn't determine blockdev physdev for device", device)

		error, blacklisted, removable, is_cdrom, partitions, medium_found = self.getBlockDevInfo(device)
		print("found block device '%s':" % device, end=' ')

		if blacklisted:
			print("blacklisted")
		else:
			if error:
				print("error querying properties")
			elif not medium_found:
				print("no medium")
			else:
				print("ok, removable=%s, cdrom=%s, partitions=%s" % (removable, is_cdrom, partitions))

			if error or not medium_found:
				return error, blacklisted, removable, is_cdrom, partitions, medium_found

			l = len(device)
			if l:
				# see if this is a harddrive
				if not device[l-1].isdigit() and not removable and not is_cdrom:
					try:
						hdd = Harddisk(device)
					except (OSError, ValueError, IndexError):
						return True, blacklisted, removable, is_cdrom, partitions, medium_found
					self.hdd.append(hdd)
					self.hdd.sort()
					SystemInfo["Harddisk"] = len(self.hdd) > 0

				usb = "/usb" in (physdev or "") and not is_cdrom
				# a SATA disk gets a stable name and is mounted like a USB one; the system disk is blacklisted above
				sata = not usb and not is_cdrom and isSataPhysdev(physdev)
				if (not removable or medium_found) and not self.knownPartition(device) and (usb or sata or not self.is_hard_mounted(device)):
					# device is the device name, without /dev
					# physdev is the physical device path, which we (might) use to determine the userfriendly name
					description = self.getUserfriendlyDeviceName(device, physdev)
					mountpoints = findMountpoints(device)
					p = Partition(mountpoint = mountpoints[0] if mountpoints else None, description = description, device = device, is_hotplug = True)
					p.physdev = physdev or ""
					p.has_partitions = bool(partitions)
					p.is_cdrom = is_cdrom
					p.usb = usb
					p.sata = sata
					# an SD card the system mounted gets /media/mmc (a bind of the system's mount), like the sticks
					p.sd = not usb and not sata and not is_cdrom and isSdCard(device)
					p.removable = removable
					p.notify_mount = not getattr(self, "_initializing", False)
					stable = None
					if mountpoints and not (usb or sata or p.sd):
						# not USB or SATA (fstab, the system), or already on its stable name (enigma2 started again)
						self.announceMounted(device, stable or mountpoints[0], p)
					else:
						# listed after a short wait, on its stable name: a link to where the base system mounted it,
						# or mounted there by enigma2 when nothing else mounted it
						self.pending[device] = p

		return error, blacklisted, removable, is_cdrom, partitions, medium_found

	def run(self, args, callback = None, extra_args = None, timeout=15):
		"""mount/umount as an argument list, without a shell; HDS_PROBA_MOUNT only prints it (probes); False if not run"""
		if isinstance(args, str):
			raise TypeError("an argument list is needed, not a shell line")
		if environ.get("HDS_PROBA_MOUNT"):
			print("[Harddisk] test mode, would run: %s" % " ".join(args[1:]))
			return False
		if self.console is None:
			self.console = Console()
		from enigma import eTimer
		timer = eTimer()
		state = {"done": False, "name": None, "timeout": False}
		device = next((a[5:] for a in args if isinstance(a, str) and a.startswith("/dev/")), None)
		work_data = bool(extra_args and isinstance(extra_args[0], dict) and extra_args[0].get("dosar_date"))
		if work_data:
			device = extra_args[0]["partitie"]
		dream_data = bool(extra_args and isinstance(extra_args[0], dict) and extra_args[0].get("dream_data"))
		if not hasattr(self, "command_timers"):
			self.command_timers = {}
		key = id(timer)
		self.command_timers[key] = timer
		def finished(data, retval, values):
			if state["done"]:
				if state["timeout"] and device:
					self.mount_timeouts.discard(device)
					if (work_data or dream_data) and callback:
						callback(data, retval, values)
				return
			state["done"] = True
			timer.stop()
			self.command_timers.pop(key, None)
			if callback:
				callback(data, retval, values)
		def expired():
			if state["done"]:
				return
			state["timeout"] = True
			if device:
				self.mount_timeouts.add(device)
			finished(_("Discul nu răspunde la timp. Încearcă din nou."), 124, extra_args or [])
			if state["name"]:
				self.console.kill(state["name"])
		timer.callback.append(expired)
		before = set(getattr(self.console, "appContainers", {}))
		self.console.ePopen(tuple(args), finished, extra_args or [])
		names = set(getattr(self.console, "appContainers", {})) - before
		state["name"] = next(iter(names), None)
		if not state["done"]:
			timer.start(int(timeout * 1000), True)
		return True

	def lazyUnmount(self, mountpoint, callback = None, extra_args = None):
		return self.run(("umount", "umount", "-l", mountpoint), callback, extra_args)

	def readHddUuid(self):
		try:
			uuid = readFile(HDD_UUID_FILE)
		except (IOError, OSError):
			return ""
		return uuid if UUID_RX.match(uuid) else ""

	def rememberHdd(self, uuid, valid=None):
		"""the partition now on /media/hdd; the file changes only when another partition takes /media/hdd"""
		if not uuid or not UUID_RX.match(uuid) or uuid == self.hdd_uuid:
			return
		temp = HDD_UUID_FILE + ".nou"
		try:
			from Components.HdsStocareMontare import inTermen
			if not inTermen() or valid is not None and not valid():
				return
			# 09.11.2026: the legacy call remembers the owner even when the
			# file cannot be written; cancellable preparation waits for the save.
			if valid is None:
				self.hdd_uuid = uuid
			with open(temp, "w") as f:
				f.write(uuid + "\n")
				f.flush()
				fsync(f.fileno())
			if not inTermen() or valid is not None and not valid():
				try:
					unlink(temp)
				except OSError:
					pass
				return
			replace(temp, HDD_UUID_FILE)
			self.hdd_uuid = uuid
		except (IOError, OSError) as err:
			print("[Harddisk] could not write %s: %s" % (HDD_UUID_FILE, err))

	def cardLeavesHdd(self, uuid):
		"""The partition with this UUID is on a memory card (isCardPartition) and does not take /media/hdd. Installations from
		before 0.8.0 keep their names: a card that had /media/hdd (hds-disc-hdd) keeps it until another disk is given
		/media/hdd by hand (Montarea discurilor), then it moves to /media/mmc; any other card keeps the old order (legacyCards)."""
		if not uuid or not UUID_RX.match(uuid):
			return False
		try:
			device = path.basename(readlink(UUID_DIR + uuid))
		except OSError:
			return False
		if not isCardPartition(device):
			return False
		other_hdd = any(n == "hdd" and u != uuid for u, n in self.media_names.items())
		if uuid == self.hdd_uuid:
			# it had /media/hdd: it gives it up only to a disk given /media/hdd by hand
			return other_hdd
		if self.legacyCards():
			return False
		# coordinator 24.11: with no real disk at start the card takes /media/hdd as before (recordings, timeshift and the
		# guide work with nothing to choose); it moves to /media/mmc only when a real disk is there or was chosen by hand
		return other_hdd or self.realDiskPresent(device)

	def realDiskPresent(self, exclude=None):
		"""a real disk is connected now: a USB or SATA partition that is not removable (an external or internal hard disk,
		not a stick), not a memory card, not a boot slot (listed, or waiting for its name at start)"""
		for p in list(self.partitions) + list(self.pending.values()):
			device = getattr(p, "device", None)
			if not device or device == exclude or getattr(p, "is_cdrom", False):
				continue
			if not (getattr(p, "usb", False) or getattr(p, "sata", False)) or getattr(p, "removable", True):
				continue
			if isCardPartition(device) or isBootSlot(device) or getattr(p, "has_partitions", False):
				continue
			# a new disk with no filesystem yet (or only swap) would leave /media/hdd empty until it is formatted
			fstype = deviceFsType(device)
			if fstype == "" or fstype in NOT_MOUNTED_FS:
				continue
			return True
		return False

	def legacyCards(self):
		"""installation from before 0.8.0 (CARD_MODE_FILE says "vechi"): a card keeps the old order of names"""
		mode = getattr(self, "card_names_mode", None)
		if mode is None:
			mode = self.card_names_mode = self.readCardMode()
		return mode == "vechi"

	def readCardMode(self):
		"""Read once, at the first start of 0.8.0 before any disk is named: "vechi" when an earlier version already named
		disks here (hds-disc-hdd or hds-media-names.json exist), "mmc" for a new installation, written once in CARD_MODE_FILE
		so the answer stays the same later (0.8.0 itself writes those two files)."""
		try:
			mode = readFile(CARD_MODE_FILE)
			if mode in ("vechi", "mmc"):
				return mode
		except (IOError, OSError):
			pass
		if path.exists(HDD_UUID_FILE) or path.exists(MEDIA_NAMES_FILE):
			# nothing written: on an installation from before 0.8.0 the file stays missing and the answer stays "vechi"
			return "vechi"
		# a new installation: written once, before 0.8.0 writes the two files
		mode = "mmc"
		try:
			with open(CARD_MODE_FILE, "w") as f:
				f.write(mode + "\n")
		except (IOError, OSError) as err:
			print("[Harddisk] could not write %s: %s" % (CARD_MODE_FILE, err))
		return mode

	def readPendingPaths(self):
		try:
			with open(PENDING_PATHS_FILE, encoding="utf-8") as f:
				values = json.load(f)
			return values if isinstance(values, dict) else {}
		except (IOError, OSError, ValueError):
			return {}

	def writePendingPaths(self, values):
		try:
			if not values:
				if path.exists(PENDING_PATHS_FILE):
					unlink(PENDING_PATHS_FILE)
				return True
			temp = PENDING_PATHS_FILE + ".nou"
			with open(temp, "w", encoding="utf-8") as f:
				json.dump(values, f, sort_keys=True)
				f.write("\n")
			replace(temp, PENDING_PATHS_FILE)
			return True
		except OSError as err:
			print("[Harddisk] could not write %s: %s" % (PENDING_PATHS_FILE, err))
			return False

	def applyPendingPaths(self, uuid, mountpoint):
		"""0.8.0 (SBD1): the disk chosen by hand now has the name it was waiting for (after the restart): the folders of the
		recordings, the timers and the place of the TV guide follow it from its old name (HdsMontareDiscuri.mutaCaile), a
		few seconds later on the enigma2 thread, when the settings are loaded. Until then nothing moved, so nothing was
		written on the card that still had the name."""
		if not uuid or not path.exists(PENDING_PATHS_FILE):
			return False
		entry = self.readPendingPaths().get(uuid)
		if not isinstance(entry, list) or len(entry) != 2 or (mountpoint or "").rstrip("/") != entry[1].rstrip("/"):
			return False
		def apply():
			self.mount_timers.pop("cai:" + uuid, None)
			try:
				from Components.HdsMontareDiscuri import mutaCaile
				print("[Harddisk] paths follow %s: %s" % (entry[1], mutaCaile(entry[0], entry[1])))
			except Exception as err:
				print("[Harddisk] paths %s -> %s: %r" % (entry[0], entry[1], err))
			values = self.readPendingPaths()
			values.pop(uuid, None)
			self.writePendingPaths(values)
		from enigma import eTimer
		timer = eTimer()
		timer.callback.append(apply)
		self.mount_timers["cai:" + uuid] = timer
		timer.start(5000, True)
		return True

	def mediaPlaceOwner(self, place):
		"""the device that holds /media/<name> now (a link or bind made here, a mount being made, a mount), or None"""
		place = (place or "").rstrip("/")
		for device, alias in list(self.aliases.items()):
			if (alias or "").rstrip("/") == place:
				return device
		for device, target in list(self.busy.items()):
			if (target or "").rstrip("/") == place:
				return device
		for source, mountpoint in readMounts():
			if mountpoint.rstrip("/") == place and source.startswith("/dev/"):
				return path.basename(path.realpath(source))
		return None

	def ownerYieldsPlace(self, owner, device):
		"""/media/<name> held by a memory card or by the disk the image runs from is given to another disk chosen by hand at
		the next start of the receiver: the card cannot be unmounted from the menu when the image runs from it, so a refusal
		would leave the user without a way (skylab, LinuxSat 164215). Returns "card", "pornire" or ""."""
		if not owner or owner == device:
			return ""
		if isCardPartition(owner):
			return "card"
		if owner == getattr(self, "system_partition", None):
			return "pornire"
		return ""

	def hddOwnerWaits(self, uuid):
		"""/media/hdd is kept for the partition that had it before, while that one is present and known here"""
		owner = self.hdd_uuid
		if not owner or uuid == owner or not uuidPresent(owner):
			return False
		system = getattr(self, "system_partition", None)
		if getattr(self, "system_fallback", False) and system and owner == deviceUuid(system):
			# 0.8.0 (HDD0312A): the stick of a ZGEMMA started from it, remembered from before (it had /media/hdd as a plain
			# stick, booted from the internal memory), is only the fallback now: it does not keep the name from a disk
			return False
		# 0.8.0 (SBD1): /media/hdd chosen by hand for this disk (Montarea discurilor) wins over the partition remembered in
		# hds-disc-hdd (the card or the disk the image runs from gave it up, ownerYieldsPlace)
		if uuid and self.media_names.get(uuid) == "hdd":
			return False
		# The large disk the image boots from takes /media/hdd without a setting (Wlad, forum 948): /media/hdd
		# remembered for a stick no longer stops it. The name chosen by hand for the stick (media_names) stops it further,
		# from freeMediaName (reserved). On receivers booting from internal memory, nothing changes.
		system = getattr(self, "system_partition", None)
		if system and uuid and uuid == deviceUuid(system) and not getattr(self, "system_fallback", False):
			# 0.8.0 (HDD0312A): not for the stick of a ZGEMMA started from it, which only fills /media/hdd when no other
			# partition claims it (the one remembered in hds-disc-hdd keeps it)
			return False
		try:
			device = path.basename(readlink(UUID_DIR + owner))
		except OSError:
			return False
		return self.knownPartition(device) and device not in self.aliases and MEDIA_ROOT + "hdd" not in [x.mountpoint for x in self.partitions if x.device == device]

	def readMediaNames(self):
		try:
			with open(MEDIA_NAMES_FILE, encoding="utf-8") as f:
				values = json.load(f)
			if isinstance(values, dict):
				result = {}
				for u, n in sorted(values.items()):
					if isinstance(u, str) and UUID_RX.fullmatch(u) and isinstance(n, str) and n and \
						(n in MEDIA_NAMES or mediaLabelName(n) == n) and n not in result.values():
						result[u] = n
				return result
		except (OSError, ValueError):
			pass
		return {}

	def writeMediaNames(self, values, valid=None):
		if valid is not None and not valid():
			return False
		if values == self.media_names:
			return True
		temp = MEDIA_NAMES_FILE + ".nou"
		try:
			with open(temp, "w", encoding="utf-8") as f:
				json.dump(values, f, ensure_ascii=False, sort_keys=True)
				f.write("\n")
				f.flush()
				fsync(f.fileno())
			if valid is not None and not valid():
				unlink(temp)
				return False
			replace(temp, MEDIA_NAMES_FILE)
			if valid is not None and not valid():
				return False
			self.media_names = values
			return True
		except OSError as err:
			print("[Harddisk] could not write %s: %s" % (MEDIA_NAMES_FILE, err))
			return False

	def mediaPartition(self, device):
		if not device or isBootSlot(device):
			return None
		return next((p for p in list(self.partitions) + list(self.pending.values()) if p.device == device and p.is_hotplug and
			(getattr(p, "usb", False) or getattr(p, "sata", False))), None)

	def mediaAssignmentFree(self, name, uuid):
		return not any(n == name and u != uuid for u, n in self.media_names.items())

	def mediaPlaceFree(self, place, device=None):
		"""An existing name belongs to this device, or is really free; never take another live name."""
		mounts = readMounts()
		if device and any(place.rstrip("/") == m.rstrip("/") or isAliasOf(place, m) for m in findMountpoints(device)):
			return True
		uuid = deviceUuid(device) if device else None
		if any(MEDIA_ROOT + n == place and u != uuid for u, n in self.media_names.items()):
			return False
		if place in self.busy.values() or place in self.aliases.values():
			return False
		if any(m.rstrip("/") == place for s, m in mounts):
			return False
		try:
			if path.islink(place):
				return not linkAlive(place, mounts)
			if path.isdir(place):
				return emptyDirectoryTree(place, mounts)
			return not path.lexists(place)
		except OSError:
			return False

	def mediaLink(self, alias, target, device, valid=None):
		from Components.HdsStocareMontare import inTermen
		def alive():
			return inTermen() and (valid is None or valid())
		if not alive():
			return False
		if alias == target:
			return True
		if isAliasOf(alias, target):
			value = readlink(alias)
			if not alive():
				return False
			self.media_alias_targets.setdefault(device, {})[alias] = value
			return True
		if alias.rstrip("/") in [m.rstrip("/") for m in findMountpoints(device)]:
			# already the bind of this partition (an old name, BIND_NAMES)
			return True
		if not self.mediaPlaceFree(alias, device):
			return False
		if not alive():
			return False
		try:
			if path.islink(alias):
				if not alive():
					return False
				unlink(alias)
			if path.basename(alias.rstrip("/")) in BIND_NAMES and self.bindName(target, alias):
				return alive()
			if path.isdir(alias):
				if not alive():
					return False
				rmdir(alias)
			if not alive():
				return False
			symlink(target, alias)
			# 09.11.2026: even an already started system call can finish
			# after removal. We remove only the link just created by this job.
			if not alive():
				if path.islink(alias) and readlink(alias) == target:
					unlink(alias)
				return False
			self.media_alias_targets.setdefault(device, {})[alias] = target
			return True
		except OSError as err:
			print("[Harddisk] could not make %s: %s" % (alias, err))
			return False

	def labelAlias(self, device, target, valid=None):
		def alive():
			return valid is None or valid()
		if environ.get(MEDIA_LABELS_ENV) == "0":
			return ""
		base = mediaLabelName(deviceLabel(device))
		if not base or not alive():
			return ""
		for number in range(1, 1000):
			if not alive():
				return ""
			suffix = "-%d" % number if number > 1 else ""
			name = base[:32 - len(suffix)] + suffix
			alias = MEDIA_ROOT + name
			if self.mediaPlaceFree(alias, device):
				if self.mediaLink(alias, target, device, valid=valid) and alive():
					self.label_aliases[device] = alias
					return alias
				return ""
			# A repeated label gets a suffix; an unrelated occupied place is left alone.
			other = next((path.basename(path.realpath(s)) for s, m in readMounts() if s.startswith("/dev/") and
				(alias == m.rstrip("/") or isAliasOf(alias, m))), None)
			if not other:
				owner = next((u for u, n in self.media_names.items() if n == name and uuidPresent(u)), None)
				if owner:
					try:
						other = path.basename(readlink(UUID_DIR + owner))
					except OSError:
						pass
			if not other or mediaLabelName(deviceLabel(other)) != base:
				return ""
		return ""

	def mediaNameBusy(self, device):
		from Components.HdsDiscuri import stareInregistrari
		from Components.HdsLocInregistrari import _canonicSigur, _tabel
		state = stareInregistrari()
		files = state.get("fisiere", [])
		if state.get("in_curs", 0) > len(files):
			return True
		try:
			import NavigationInstance
			# Prepared timers already hold a filename; keep that path until their recording finishes.
			files = files + [t.Filename for t in NavigationInstance.instance.RecordTimer.timer_list if
				getattr(t, "state", 0) == 1 and not getattr(t, "justplay", False) and getattr(t, "Filename", "")]
		except (ImportError, AttributeError):
			pass
		mounts = [path.realpath(m).rstrip("/") + "/" for m in findMountpoints(device) if m != "/"]
		table = _tabel()
		for filename in files + [state.get("timeshift", "")]:
			# Network paths must not trigger blocking realpath calls on the main thread.
			if filename:
				real = _canonicSigur(filename, tabel=table).rstrip("/") + "/"
				if any(real.startswith(m) for m in mounts):
					return True
		return False

	def mediaNameInfo(self, device):
		p = self.mediaPartition(device)
		uuid = deviceUuid(device) if p else None
		value = self.media_names.get(uuid, "")
		choices = []
		if uuid and UUID_RX.fullmatch(uuid):
			choices = [["", _("Automat")]]
			label = path.basename(self.label_aliases.get(device, "")) or mediaLabelName(deviceLabel(device))
			# 0.7.5 (MNT, tamiciav7 LinuxSat 164125): all old names, as in Disk Mounting (hdd, usb, usb2..usb8, mmc) and
			# label; freeMediaName then takes the chosen one first, so the disk no longer receives /media/hdd as well.
			for name in list(MEDIA_NAMES) + [CHOSEN_EXTRA] + ([label] if label else []):
				if name == value or self.mediaAssignmentFree(name, uuid):
					choices.append([name, MEDIA_ROOT + name])
			if value and value not in [c[0] for c in choices]:
				choices.append([value, MEDIA_ROOT + value])
		oferta = ""
		if choices:
			with self.media_name_lock:
				if not hasattr(p, "_hds_media_connection"):
					p._hds_media_connection = str(time.perf_counter_ns())
			# Public identity of the offer, not authorization. Each read has its own timeout.
			oferta = json.dumps([device, uuid, p._hds_media_connection, time.monotonic() + 120, time.perf_counter_ns()])
		return {"oferta": oferta, "valoare": value, "alegeri": choices, "amanat": bool(value and p and p.mountpoint != MEDIA_ROOT + value),
			"mesaj": self.media_messages.get(device, ""), "uuid": uuid}

	def mediaNameOfferValid(self, device, oferta, connection=True, readUuid=True):
		"""Displayed offer: UUID, connection, and timeout. None keeps the contract of legacy callers."""
		if oferta is None:
			return True
		try:
			if not isinstance(oferta, str) or not oferta or len(oferta) > 1024:
				return False
			dev, uuid, legatura, pana, numar = json.loads(oferta)
			p = self.mediaPartition(device) if readUuid else next((p for p in list(self.partitions) + list(self.pending.values()) if p.device == device), None)
			acum = time.monotonic()
			return bool(dev == device and isinstance(uuid, str) and UUID_RX.fullmatch(uuid) and p is not None
				and isinstance(numar, int) and numar > 0 and isinstance(pana, (int, float)) and acum <= pana <= acum + 120
				and (not connection or legatura == getattr(p, "_hds_media_connection", None))
				and (not readUuid or deviceUuid(device) == uuid))
		except (ValueError, TypeError):
			return False

	def scheduleMediaNames(self):
		return

	def applyMediaName(self, device, value, checkBusy=True):
		return self.setMediaName(device, value)["result"]

	def retryMediaNames(self):
		return

	def setMediaName(self, device, value, valid=None, oferta=None):
		with self.media_name_lock:
			return self.saveNextMediaName(device, value, valid, oferta=oferta)

	def saveNextMediaName(self, device, value, valid=None, oferta=None):
		if not self.mediaNameOfferValid(device, oferta):
			return {"result": False, "message": _("Discul s-a schimbat sau oferta a expirat. Actualizează lista discurilor și alege din nou."), "amanat": False}
		if getattr(self, "media_recovery_error", False):
			return {"result": False, "message": _("A previous disk exchange must be recovered before another mount. Data have been kept."), "amanat": False}
		from Components.HdsMontareDiscuri import estePornirea, textPornire
		if estePornirea(device, self):
			return {"result": False, "message": textPornire(), "amanat": False}
		info = self.mediaNameInfo(device)
		if not isinstance(value, str) or not info["alegeri"]:
			return {"result": False, "message": _("Discul nu are un UUID cunoscut sau nu mai este conectat."), "amanat": False}
		if value not in [c[0] for c in info["alegeri"]]:
			return {"result": False, "message": _("Alege un nume din listă."), "amanat": False}
		uuid = info["uuid"]
		identity_changed = False
		def current():
			nonlocal identity_changed
			if identity_changed or (valid is not None and not valid()):
				return False
			identity_changed = self.mediaPartition(device) is None or deviceUuid(device) != uuid or not self.mediaNameOfferValid(device, oferta)
			return not identity_changed
		def changed():
			return {"result": False, "message": _("Discul s-a schimbat sau nu mai este conectat. Actualizează lista discurilor și alege din nou."), "amanat": False}
		if not current():
			return changed() if identity_changed else {"result": False, "message": _("Nu am putut ține minte numele discului. Încearcă din nou."), "amanat": False}
		# 09.11.2026: even a name currently occupied by another disk remains protected.
		yields = ""
		if value and self.mediaAssignmentFree(value, uuid) and not self.mediaPlaceFree(MEDIA_ROOT + value, device):
			# 0.8.0 (SBD1): the card (or the disk the image runs from) gives the name up at the next start
			owner = self.mediaPlaceOwner(MEDIA_ROOT + value)
			yields = self.ownerYieldsPlace(owner, device)
			if not yields:
				# the message names the disk that holds the place (model or label and size), when it is known
				shown = storagePathName(MEDIA_ROOT + value, owner) if owner else ""
				disc = shown[len(MEDIA_ROOT + value):].strip()[1:-1].strip() if shown.startswith(MEDIA_ROOT + value + "  (") else ""
				if disc:
					return {"result": False, "message": _("Numele %(loc)s este ținut acum de alt disc: %(disc)s. Alege alt nume.") %
						{"loc": MEDIA_ROOT + value, "disc": disc}, "amanat": False}
		if value and not yields and (not self.mediaAssignmentFree(value, uuid) or not self.mediaPlaceFree(MEDIA_ROOT + value, device)):
			return {"result": False, "message": _("Numele %s este ocupat de alt disc sau dosar. Alege alt nume.") % (MEDIA_ROOT + value), "amanat": False}
		values = dict(self.media_names)
		if not current():
			return changed() if identity_changed else {"result": False, "message": _("Nu am putut ține minte numele discului. Încearcă din nou."), "amanat": False}
		if value:
			values[uuid] = value
		else:
			values.pop(uuid, None)
		if not self.writeMediaNames(values, current):
			if identity_changed:
				return changed()
			return {"result": False, "message": _("Nu am putut ține minte numele discului. Încearcă din nou."), "amanat": False}
		if yields:
			# nothing is unmounted now (the card may hold the running image, a recording may write on it): the names change
			# at the next start, the card takes /media/mmc (freeMediaName, cardLeavesHdd)
			if yields == "card" and self.mediaPlaceFree(MEDIA_ROOT + MMC_NAME, owner):
				text = _("Am ținut minte alegerea: discul ia %s după repornirea receptorului, iar cardul trece pe /media/mmc.")
			elif yields == "card":
				text = _("Am ținut minte alegerea: discul ia %s după repornirea receptorului, iar cardul primește alt nume.")
			else:
				text = _("Am ținut minte alegerea: discul ia %s după repornirea receptorului, iar discul de pornire primește alt nume.")
			old = next((x.mountpoint for x in list(self.partitions) if x.device == device and x.mountpoint), "")
			if old and old.rstrip("/") != MEDIA_ROOT + value:
				pending = self.readPendingPaths()
				pending[uuid] = [old.rstrip("/"), MEDIA_ROOT + value]
				self.writePendingPaths(pending)
			self.media_messages[device] = text % (MEDIA_ROOT + value)
			return {"result": True, "message": self.media_messages[device], "amanat": True, "dupa_repornire": True}
		self.media_messages[device] = _("Punctul de montare a fost salvat. Se folosește la următoarea montare a discului.")
		return {"result": True, "message": self.media_messages[device], "amanat": True}

	def freeMediaName(self, uuid, noHdd = False):
		"""first free stable name: not mounted, not given or being mounted, not a link that still leads somewhere
		(linkAlive), not a folder with files in it (an empty folder or a dead link is replaced); noHdd: never /media/hdd
		(the disk of the image that only fills it as a fallback, HDD0312A)"""
		if getattr(self, "media_recovery_error", False):
			return None
		mounts = readMounts()
		mounted = set((mountpoint.rstrip("/") or "/") for source, mountpoint in mounts)
		reserved = set(self.busy.values()) | set(self.aliases.values())
		reserved.update(MEDIA_ROOT + n for u, n in self.media_names.items() if u != uuid)
		# 09.11.2026: the traditional name remains as a compatibility alias; the
		# preference is added only when the new mount is announced.
		# 0.7.5 (MNT): an old human-chosen name (hdd, usb, usb2..usb8, mmc) is tried first, with the same checks; this way a
		# stick chosen as "usb" no longer takes /media/hdd first. A name by label remains only a link (announceMounted).
		chosen = self.media_names.get(uuid, "") if uuid else ""
		names = list(MEDIA_NAMES)
		if chosen in names or chosen == CHOSEN_EXTRA:
			# a card chosen "mmc" (or usb..) by hand does not fall back on /media/hdd either
			drop_hdd = chosen != "hdd" and self.cardLeavesHdd(uuid)
			names = [chosen] + [n for n in names if n != chosen and not (drop_hdd and n == "hdd")]
		elif chosen != CHOSEN_EXTRA and self.cardLeavesHdd(uuid):
			# 0.8.0 (SBD1): a memory card (also the one the image runs from) takes /media/mmc and never /media/hdd, which
			# stays for the disk; a card that already had /media/hdd keeps it (cardLeavesHdd)
			names = [MMC_NAME] + [n for n in names if n != "hdd"]
		for name in names:
			place = MEDIA_ROOT + name
			if place in mounted or place in reserved:
				continue
			if name == "hdd" and (noHdd or self.hddOwnerWaits(uuid)):
				continue
			try:
				if path.islink(place):
					if linkAlive(place, mounts):
						continue
					return name
				if path.isdir(place):
					if not emptyDirectoryTree(place, mounts):
						continue
					return name
				if path.lexists(place):
					continue
			except OSError:
				continue
			return name
		return None

	def stableMountpoint(self, device, mountpoints):
		"""the stable name a partition already has: mounted on it, or a link to its mount (after enigma2 restarts)"""
		preferred = self.media_names.get(deviceUuid(device), "")
		names = list(BIND_NAMES)
		if preferred and preferred not in names:
			names.append(preferred)
		for name in names:
			alias = MEDIA_ROOT + name
			if any(isAliasOf(alias, m) for m in mountpoints):
				self.media_alias_targets.setdefault(device, {})[alias] = readlink(alias)
		if MEDIA_ROOT + "hdd" in mountpoints and preferred in ("", "hdd"):
			return MEDIA_ROOT + "hdd"
		for mountpoint in mountpoints:
			if mountpoint.rstrip("/") in [MEDIA_ROOT + n for n in names]:
				return mountpoint.rstrip("/")
		for name in names:
			alias = MEDIA_ROOT + name
			if any(isAliasOf(alias, mountpoint) for mountpoint in mountpoints):
				self.aliases[device] = alias
				return alias
		return None

	def bindName(self, source, alias):
		"""an old name (BIND_NAMES) as a real mountpoint: a bind of where the system mounted the partition. The place is free
		(no link, an empty folder or nothing); True only when /proc/mounts shows the bind, otherwise the folder made here is
		removed again and the caller makes the link"""
		if environ.get(MEDIA_BIND_ENV) == "0" or path.basename(alias.rstrip("/")) not in BIND_NAMES:
			return False
		try:
			if not path.isdir(alias):
				makedirs(alias)
			elif not emptyDirectoryTree(alias):
				# Files, links and nested mounts are never covered.
				return False
			subprocess.run(["mount", "--bind", source, alias], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
				timeout=BIND_TIMEOUT)
		except (OSError, ValueError, subprocess.SubprocessError) as err:
			print("[Harddisk] bind of %s on %s: %s" % (source, alias, err))
		if alias.rstrip("/") in [m.rstrip("/") for s, m in readMounts()]:
			return True
		print("[Harddisk] bind of %s on %s not made, a link instead" % (source, alias))
		try:
			if path.isdir(alias) and not path.islink(alias) and not listdir(alias):
				rmdir(alias)
		except OSError:
			pass
		return False

	def makeAlias(self, device, mountpoint, name=None):
		"""/media/<name> where the base system mounted the partition: a bind (old names, BIND_NAMES) or a link; None if no
		name is free. `name`: only this name (mmc for an SD card), if it is free"""
		if name is None:
			name = self.freeMediaName(deviceUuid(device))
		elif not self.mediaPlaceFree(MEDIA_ROOT + name, device):
			name = None
		if name is None:
			print("[Harddisk] no free name under %s for %s" % (MEDIA_ROOT, device))
			return None
		alias = MEDIA_ROOT + name
		from Components.HdsStocareMontare import inTermen
		if not inTermen():
			return None
		try:
			if path.islink(alias):
				unlink(alias)
			if self.bindName(mountpoint, alias):
				if not inTermen():
					# removed meanwhile: removeHotplugPartition and stalePlan unmount what is under /media
					return None
				self.aliases[device] = alias
				print("[Harddisk] %s (mounted on %s) is also mounted on %s" % (device, mountpoint, alias))
				return alias
			if path.isdir(alias):
				rmdir(alias)
			symlink(mountpoint, alias)
		except OSError as err:
			print("[Harddisk] could not make %s for %s: %s" % (alias, device, err))
			return None
		self.aliases[device] = alias
		self.media_alias_targets.setdefault(device, {})[alias] = mountpoint
		print("[Harddisk] %s (mounted on %s) is %s" % (device, mountpoint, alias))
		return alias

	def removeEmptyDir(self, place):
		if threading.current_thread() is threading.main_thread():
			from Components.HdsStocareMontare import executa
			executa(self, ("dosar-gol", place), lambda: self.removeEmptyDir(place))
			return
		"""a stable name left as an empty folder in /media (not a link, not mounted)"""
		if not isMediaName(place):
			return
		place = place.rstrip("/")
		try:
			if not path.islink(place) and path.isdir(place) and place not in [m.rstrip("/") for s, m in readMounts()]:
				rmdir(place)
		except OSError:
			pass

	def scheduleMount(self, device = None, delay_ms = 2000, mountedOnly = False):
		"""after a short wait: list the partition on its stable name (a link if the system mounted it, else enigma2
		mounts it there); device None = every partition still waiting (devices present at start); mountedOnly = only
		those the system has mounted already"""
		from enigma import eTimer
		key = device or (mountedOnly and "*mounted" or "*")
		old = self.mount_timers.pop(key, None)
		if old is not None:
			old.stop()
		timer = eTimer()
		if device:
			timer.callback.append(boundFunction(self.mountIfNeeded, device))
		else:
			timer.callback.append(boundFunction(self.mountPending, mountedOnly))
		timer.start(delay_ms, True)
		self.mount_timers[key] = timer

	# 0.7.7 (DRG, darog69, Vu+ Duo4K, forum 789 #2619): a mount preparation that exceeds the timeout (worker thread slow at boot, or
	# too many threads occupied) no longer removes the partition from lists: it is retried after 5, 15, and 30 s. Only after the
	# third failed attempt does it remain out, as before (a disk that really does not respond does not keep the interface occupied).
	MOUNT_RETRY_DELAYS_MS = (5000, 15000, 30000)

	def retryLater(self, device, ce, rez=None):
		"""True when the preparation of the `device` partition is retried (scheduleMount); False after the last attempt."""
		if not hasattr(self, "mount_retries"):
			self.mount_retries = {}
		n = self.mount_retries.get(device, 0)
		stare = (rez or {}).get("stare", "?")
		# And the error text (e.g., label unavailable, from probeBootSlot): in the log, one can see why the manager loses
		# a stick or disk (the /mount-disks page and the TV screen remained empty).
		eroare = (rez or {}).get("eroare") or ""
		if eroare:
			stare = "%s: %s" % (stare, eroare)
		if n >= len(self.MOUNT_RETRY_DELAYS_MS) or not path.exists(sysBlockPath(device)):
			print("[Harddisk] %s: %s a ramas fara raspuns (%s) si dupa %d reincercari; partitia ramane in afara listei" % (
				device, ce, stare, n))
			self.mount_retries.pop(device, None)
			return False
		self.mount_retries[device] = n + 1
		print("[Harddisk] %s: %s fara raspuns la timp (%s); incerc din nou peste %d s" % (
			device, ce, stare, self.MOUNT_RETRY_DELAYS_MS[n] // 1000))
		self.scheduleMount(device, self.MOUNT_RETRY_DELAYS_MS[n])
		return True

	def pendingOrder(self, device, uuids = None):
		# the partition that had /media/hdd first, then fixed disks before sticks, then by name
		p = self.pending[device]
		owner = not self.hdd_uuid or (deviceUuid(device) if uuids is None else uuids.get(device)) != self.hdd_uuid
		return (owner, bool(getattr(p, "removable", True)), device)

	def pendingDevices(self):
		"""A single view of UUIDs for ordering the same queue."""
		uuids = {}
		if self.hdd_uuid:
			try:
				names = listdir(UUID_DIR)
			except OSError:
				names = []
			for name in names:
				try:
					uuids.setdefault(path.basename(readlink(UUID_DIR + name)), name)
				except OSError:
					pass
		return sorted(self.pending, key=lambda device: self.pendingOrder(device, uuids))

	def mountPending(self, mountedOnly = False):
		self.mount_timers.pop(mountedOnly and "*mounted" or "*", None)
		if not self.stale_checked:
			self.stale_checked = True
			self.cleanStale()
		for device in self.pendingDevices():
			if device in self.pending:
				self.mountIfNeeded(device, True, mountedOnly)

	def cleanStale(self):
		from Components.HdsStocareMontare import executa
		def gata(rez):
			if rez["stare"] == "gata":
				for mountpoint in rez["valoare"]:
					self.lazyUnmount(mountpoint, self.unmountFinished, [mountpoint])
		executa(self, "curata", self.stalePlan, gata)

	def stalePlan(self):
		"""left from devices pulled out while enigma2 was not running: mounts whose device is gone (only under /media
		and /run/media) and stable names that no longer lead onto a mounted device"""
		gone = []
		for source, mountpoint in readMounts():
			if not source.startswith("/dev/") or not (isUnder(mountpoint, MEDIA_ROOT) or isUnder(mountpoint, SYSTEM_MOUNT_BASE)):
				continue
			name = source[len("/dev/"):]
			if DEVICE_NAME_RX.match(name) and not path.exists(sysBlockPath(name)):
				print("[Harddisk] %s is gone, unmounting %s" % (source, mountpoint))
				gone.append(mountpoint)
		try:
			names = listdir(MEDIA_ROOT)
		except OSError:
			names = list(MEDIA_NAMES)
		for name in names:
			place = MEDIA_ROOT + name
			try:
				if not path.islink(place):
					continue
				target = readlink(place)
				# Only storage links: leave unrelated hand-made /media links alone.
				managed = name in MEDIA_NAMES or isUnder(target, SYSTEM_MOUNT_BASE) or isMediaName(target)
				if managed and not linkAlive(place):
					unlink(place)
			except OSError:
				pass
		return gone

	def mountIfNeeded(self, device, quiet = False, mountedOnly = False):
		self.mount_timers.pop(device, None)
		# On PC only the boot scripts and explicit user actions may mount disks.
		if path.exists("/etc/hdsatelit-os"):
			self.pending.pop(device, None)
			return
		p = self.pending.get(device)
		if p is None or device in self.busy or device in self.mount_timeouts:
			return
		def gata(rez):
			if self.pending.get(device) is not p:
				return
			if rez["stare"] != "gata":
				self.mount_errors[device] = {"motiv": _("Discul nu răspunde la timp. Încearcă din nou."), "detalii": rez.get("eroare", ""), "numai_citire": False}
				if not self.retryLater(device, "planul de montare", rez):
					self.pending.pop(device, None)
				return
			plan = rez["valoare"] or {}
			if plan.get("late"):
				# 0.8.0 (MNT1): the plan passed its deadline (slow start, a disk spinning up): tried again, with a line in
				# the log, instead of leaving the partition waiting forever without a word; the short pass at start that only
				# names mounted partitions leaves it to the pass that mounts
				if mountedOnly:
					print("[Harddisk] %s: naming pass late, left to the mount pass" % device)
				elif not self.retryLater(device, "planul de montare", {"stare": "termen"}):
					self.pending.pop(device, None)
			elif plan.get("exclude"):
				print("[Harddisk] %s este un loc de pornire al unei imagini; nu intra in lista discurilor" % device)
				self.pending.pop(device, None)
			elif plan.get("retry"):
				self.scheduleMount(device)
			elif plan.get("mounted"):
				self.announceMounted(device, plan["mounted"])
			elif plan.get("args"):
				target = plan["target"]
				self.busy[device] = target
				args = plan["args"]
				# The shared helper can be waiting for udev or repairing a dirty disk.
				# Leave the usual mount timeout unchanged on older base systems.
				if args[0] == CHECKED_MOUNT:
					started = self.run(args, self.mountFinished, [device, target], timeout=600)
				else:
					started = self.run(args, self.mountFinished, [device, target])
				if not started:
					self.busy.pop(device, None)
		if not self._queueMountPlan(("disc", device), lambda: self.mountPlan(device, p, quiet, mountedOnly), gata, termen=4):
			# 0.8.0 (MNT1): a plan for this partition is still waiting in the queue (the pass at start that only names the
			# mounted ones); this request was lost without a word: it comes again after that one
			if not mountedOnly:
				print("[Harddisk] %s: a mount plan is still waiting, trying again in 2 s" % device)
				self.scheduleMount(device, 2000)

	def mountPlan(self, device, p, quiet, mountedOnly):
		with self.media_allocation_lock:
			return self._mountPlan(device, p, quiet, mountedOnly)

	def _mountPlan(self, device, p, quiet, mountedOnly):
		from Components.HdsStocareMontare import inTermen
		if not inTermen():
			return LATE_PLAN
		if self.pending.get(device) is not p:
			return
		if not getattr(p, "slot_checked", False):
			if probeBootSlot(device):
				return {"exclude": True}
			if not inTermen():
				return LATE_PLAN
			if self.pending.get(device) is not p:
				return
			p.slot_checked = True
		mountpoints = findMountpoints(device)
		if not inTermen():
			return LATE_PLAN
		if self.pending.get(device) is not p:
			return
		if mountpoints:
			stable = None
			if getattr(p, "usb", False) or getattr(p, "sata", False):
				stable = self.stableMountpoint(device, mountpoints)
				if not stable:
					stable = self.makeAlias(device, mountpoints[0])
				elif (mountedOnly and stable.startswith(MEDIA_ROOT + "usb") and not path.islink(stable)
					and self.canRestoreHdd(device, mountpoints) and self.freeMediaName(deviceUuid(device)) == "hdd"):
					stable = self.makeAlias(device, stable, "hdd") or stable
			elif getattr(p, "sd", False):
				stable = self.stableMountpoint(device, mountpoints) or self.makeAlias(device, mountpoints[0], MMC_NAME)
			return {"mounted": stable or mountpoints[0]}
		if mountedOnly or p.has_partitions or p.is_cdrom:
			return
		if path.isdir(FSTAB_MOUNT_PENDING):
			return {"retry": True}
		if not getattr(p, "usb", False) and not getattr(p, "sata", False):
			# internal flash and eMMC partitions are never mounted from here (at start quietly: there are many); a USB-like
			# name is always written in the log (0.8.0, MNT1: on the Vu+ Duo2 nothing said why a stick stayed unmounted)
			if not quiet or device.startswith("sd"):
				print("[Harddisk] %s is not a USB or SATA disk, not mounted" % device)
			return
		if not DEVICE_NAME_RX.match(device):
			print("[Harddisk] unexpected device name %r, not mounted" % device)
			return
		fstype = deviceFsType(device)
		if fstype == "":
			# udev has not written the type yet, or there is no filesystem: look again a few times
			tries = self.fstype_tries.get(device, 0)
			if tries < FSTYPE_RETRIES:
				self.fstype_tries[device] = tries + 1
				return {"retry": True}
			# 0.8.0 (MNT1): udev may never learn about a filesystem made after it saw the partition (formatted from the menu
			# on old sysfs, where the "add" written after mkfs had no file to go to): ask blkid, as the base system does
			fstype = probeFsType(device)
			if not inTermen():
				return LATE_PLAN
			if not fstype:
				print("[Harddisk] %s: no filesystem known (udev and blkid), not mounted" % device)
				return
			print("[Harddisk] %s: filesystem %s found by blkid (udev had none)" % (device, fstype))
		if fstype in NOT_MOUNTED_FS:
			print("[Harddisk] %s holds %s, not mounted" % (device, fstype))
			return
		name = self.freeMediaName(deviceUuid(device))
		if name is None:
			print("[Harddisk] no free name under %s for %s" % (MEDIA_ROOT, device))
			return
		target = MEDIA_ROOT + name
		if not inTermen():
			return LATE_PLAN
		if self.pending.get(device) is not p:
			return
		try:
			if path.islink(target):
				unlink(target)
			if not path.isdir(target):
				makedirs(target)
		except OSError as err:
			print("[Harddisk] could not prepare %s: %s" % (target, err))
			return
		print("[Harddisk] mounting %s on %s" % (device, target))
		if not inTermen():
			return LATE_PLAN
		if self.pending.get(device) is not p:
			return
		self.busy[device] = target
		args = mountArguments(device, fstype, target)
		from os import X_OK
		if access(CHECKED_MOUNT, X_OK):
			args = (CHECKED_MOUNT, CHECKED_MOUNT, "/bin/mount") + args[2:]
		return {"args": args, "target": target}

	def mountFinished(self, data, retval, extra_args):
		device, target = extra_args
		self.busy.pop(device, None)
		if retval:
			self.mount_errors[device] = {"motiv": _("Discul nu a putut fi montat."),
				"detalii": (data or "").strip()[:2000], "numai_citire": False}
			if retval == 124:
				self.pending.pop(device, None)
		mountpoints = findMountpoints(device)
		if device not in self.pending:
			# pulled out while mounting: nothing stays on the stable name
			if target in mountpoints and not path.exists(sysBlockPath(device)):
				self.lazyUnmount(target, self.unmountFinished, [target])
			return
		if target in mountpoints:
			if len(mountpoints) > 1:
				# the base system mounted it at the same moment: one mount only, the system's, with the link
				print("[Harddisk] %s is also mounted on %s, keeping that one" % (device, [m for m in mountpoints if m != target][0]))
				self.busy[device] = target
				if not self.lazyUnmount(target, self.dropFinished, [device, target]):
					self.busy.pop(device, None)
				return
			self.announceMounted(device, target)
		elif mountpoints:
			self.removeEmptyDir(target)
			self.mountIfNeeded(device, True)
		else:
			print("[Harddisk] mounting %s on %s failed (%s): %s" % (device, target, retval, (data or "").strip()))
			self.removeEmptyDir(target)

	def dropFinished(self, data, retval, extra_args):
		device, target = extra_args
		self.busy.pop(device, None)
		self.removeEmptyDir(target)
		if device in self.pending:
			self.mountIfNeeded(device, True)

	def unmountFinished(self, data, retval, extra_args):
		self.removeEmptyDir(extra_args[0])

	def announceMounted(self, device, mountpoint, p = None):
		p = p or self.pending.get(device)
		if p is None:
			return
		self.pending[device] = p
		def prepare():
			# 09.11.2026: two announcements cannot simultaneously choose the
			# same label alias. The lock wait remains only on the worker.
			with self.media_allocation_lock:
				return prepareLocked()
		def prepareLocked():
			from Components.HdsStocareMontare import inTermen
			def valid():
				return inTermen() and self.pending.get(device) is p
			if not valid():
				return
			displayed = mountpoint
			uuid = deviceUuid(device)
			# 09.11.2026: removal invalidates the identity, even if the
			# UUID/label/path read finishes before the general timeout.
			if not valid():
				return
			if mountpoint.rstrip("/") == MEDIA_ROOT + "hdd" and not getattr(p, "fallback", False):
				# HDD0312A: the stick of a ZGEMMA started from it holds /media/hdd only as a fallback; remembering it would
				# keep the name from a disk at the next start and forget the disk that had it
				self.rememberHdd(uuid, valid=valid)
			elif mountpoint.rstrip("/") == MEDIA_ROOT + "hdd" and not getattr(p, "date_imagine", None):
				# HDD0312A: /hdd/movie/ (the factory place of recordings, where plugins put their buffer) exists on the stick at
				# once, as the OE-Alliance images make the recordings folder at start; it is at the top of the partition,
				# outside the folders of the images, so it stays after an update
				movie = MEDIA_ROOT + "hdd/movie"
				try:
					if not path.isdir(movie):
						makedirs(movie)
						print("[Harddisk] %s made on the disk of the image" % movie)
				except OSError as err:
					print("[Harddisk] %s: %s" % (movie, err))
			if not valid():
				return
			if (getattr(p, "usb", False) or getattr(p, "sata", False)) and not getattr(p, "date_imagine", None):
				target = path.realpath(mountpoint) if path.islink(mountpoint) else mountpoint
				if not valid():
					return
				self.media_stable[device] = mountpoint
				self.labelAlias(device, target, valid=valid)
				if not valid():
					return
				# 09.11.2026: the saved choice is applied here, before add,
				# also keeping the traditional alias used by recordings.
				value = self.media_names.get(uuid, "")
				if value and self.mediaLink(MEDIA_ROOT + value, target, device, valid=valid):
					displayed = MEDIA_ROOT + value
					if displayed != mountpoint:
						self.chosen_aliases[device] = displayed
			places = set(findMountpoints(device))
			readonly = any(len(row) >= 4 and unescapeMountPath(row[1]) in places and "ro" in row[3].split(",")
				for row in getProcMounts())
			return {"numai_citire": readonly, "mountpoint": displayed, "uuid": uuid}
		def gata(rez):
			if self.pending.get(device) is not p:
				return
			self.pending.pop(device, None)
			if rez["stare"] != "gata":
				self.mount_errors[device] = {"motiv": _("Discul nu răspunde la timp. Încearcă din nou."),
					"detalii": rez.get("eroare", ""), "numai_citire": False}
				# 0.7.7 (DRG): the partition remains pending and is announced again; before, it remained out of the lists forever,
				# even though the /media/<name> mount had been done (darog69, Vu+ Duo4K: /mount-disks without disks).
				if self.retryLater(device, "anuntul montarii", rez):
					self.pending[device] = p
				return
			getattr(self, "mount_retries", {}).pop(device, None)
			if rez["valoare"]["numai_citire"]:
				self.mount_errors[device] = {"motiv": _("Discul este montat numai pentru citire."),
					"detalii": self.mount_errors.get(device, {}).get("detalii", ""), "numai_citire": True}
			else:
				self.mount_errors.pop(device, None)
			p.mountpoint = rez["valoare"]["mountpoint"]
			self.partitions.append(p)
			self.fstype_tries.pop(device, None)
			if getattr(p, "notify_mount", True):
				self.on_partition_list_change("add", p)
			self.applyPendingPaths(rez["valoare"].get("uuid"), p.mountpoint)
		# 09.11.2026: labels also follow the order of requests, not
		# the order in which the OS schedules preparation threads.
		self._queueMountPlan(("anunta", device), prepare, gata)

	def goneCheck(self, device):
		"""after a removal: the system's own unmount fails while files are still open; the device is gone, so any mount
		of it left under /media or /run/media is unmounted lazily"""
		self.mount_timers.pop("gone:" + device, None)
		if path.exists(sysBlockPath(device)):
			return
		for mountpoint in findMountpoints(device):
			if isUnder(mountpoint, MEDIA_ROOT) or isUnder(mountpoint, SYSTEM_MOUNT_BASE):
				print("[Harddisk] %s is gone, unmounting %s" % (device, mountpoint))
				self.lazyUnmount(mountpoint, self.unmountFinished, [mountpoint])

	def removeHotplugPartition(self, device):
		_photo_frame_devices.discard(device)
		storageNamesChanged()
		_boot_slots.discard(device)
		_not_boot_slots.discard(device)
		from Components.HdsStocareDisc import uita
		uita(("slot-disc", device))
		timer = self.mount_timers.pop(device, None)
		if timer is not None:
			timer.stop()
		self.pending.pop(device, None)
		self.busy.pop(device, None)
		self.fstype_tries.pop(device, None)
		self.media_deferred.pop(device, None)
		self.media_messages.pop(device, None)
		self.media_stable.pop(device, None)
		self.label_aliases.pop(device, None)
		self.chosen_aliases.pop(device, None)
		self.mount_errors.pop(device, None)
		getattr(self, "mount_retries", {}).pop(device, None)
		aliases = self.media_alias_targets.pop(device, {})
		def removeAliases():
			for alias, target in aliases.items():
				try:
					if path.islink(alias) and readlink(alias) == target:
						unlink(alias)
				except OSError as err:
					print("[Harddisk] could not remove %s: %s" % (alias, err))
		from Components.HdsStocareMontare import executa
		executa(self, ("scoate", device), removeAliases)
		for x in self.partitions[:]:
			if x.is_hotplug and x.device == device:
				self.partitions.remove(x)
				self.on_partition_list_change("remove", x)
		self.aliases.pop(device, None)
		mountpoints = findMountpoints(device)
		for mountpoint in mountpoints:
			if isUnder(mountpoint, MEDIA_ROOT):
				# mounted by enigma2 on its stable name; the device is gone, a lazy unmount frees the place
				self.lazyUnmount(mountpoint, self.unmountFinished, [mountpoint])
		if [m for m in mountpoints if not isUnder(m, MEDIA_ROOT)]:
			# the system unmounts its own mounts (udev mount.sh); look again once it is done
			from enigma import eTimer
			timer = eTimer()
			timer.callback.append(boundFunction(self.goneCheck, device))
			timer.start(GONE_CHECK_MS, True)
			self.mount_timers["gone:" + device] = timer
		l = len(device)
		if l and not device[l-1].isdigit():
			for hdd in self.hdd:
				if hdd.device == device:
					hdd.stop()
					self.hdd.remove(hdd)
					break
			SystemInfo["Harddisk"] = len(self.hdd) > 0

	def HDDCount(self):
		return len(self.hdd)

	def HDDList(self):
		list = [ ]
		for hd in self.hdd:
			if not path.exists(hd.sysfsPath('')):
				continue
			hdd = hd.model() + " - " + hd.bus()
			cap = hd.capacity()
			if cap != "":
				hdd += " (" + cap + ")"
			else:
				hdd += " (%s)" % _("capacitate indisponibilă")
			list.append((hdd, hd))
		return list

	def getCD(self):
		return self.cd

	def getAutofsMountpoint(self, device):
		"""where the device is mounted (the media player asks this for the CD drive)"""
		return findMountpoint(device) or MEDIA_ROOT + device

	def getMountedPartitions(self, onlyhotplug = False, mounts = None):
		# /proc/mounts read once for the whole list, not once per partition (ConfigLocations and FileList call this on the
		# enigma2 thread); a Partition subclass from outside the image with the old mounted() signature is asked as before.
		# mounts: what the caller read already, as in other images (NeoBoot passes the rows of getProcMounts())
		mounts = _MountSnapshot(mountPairs(mounts))
		ale_noastre = (Partition.mounted, SystemDiskPartition.mounted)
		parts = [x for x in self.partitions if (x.is_hotplug or not onlyhotplug) and
			(x.mounted(mounts) if getattr(type(x), "mounted", None) in ale_noastre else x.mounted())]
		# a device on a fixed place (/media/hdd, /media/usb) is listed once, with its own name
		taken = set(x.mountpoint.rstrip("/") for x in parts if x.is_hotplug and x.mountpoint)
		taken.update(self.media_stable.get(x.device, "").rstrip("/") for x in parts if x.is_hotplug)
		parts = [x for x in parts if x.is_hotplug or not x.mountpoint or (x.mountpoint.rstrip("/") or "/") not in taken]
		devs = set([x.device for x in parts])
		for devname in devs.copy():
			if not devname:
				continue
			dev, part = self.splitDeviceName(devname)
			if part and dev in devs: # if this is a partition and we still have the wholedisk, remove wholedisk
				devs.remove(dev)

		# return all devices which are not removed due to being a wholedisk when a partition exists
		return [x for x in parts if not x.device or x.device in devs]

	def splitDeviceName(self, devname):
		mmc = _MMC_DEVICE.fullmatch(devname)
		if mmc:
			return mmc.group(1), int(mmc.group(2) or 0)
		# this works for: sdaX, hdaX, sr0 (which is in fact dev="sr0", part=""). It doesn't work for other names like mtdblock3, but they are blacklisted anyway.
		dev = devname[:3]
		part = devname[3:]
		for p in part:
			if not p.isdigit():
				return devname, 0
		return dev, part and int(part) or 0

	def getUserfriendlyDeviceName(self, dev, phys):
		device = dev
		dev, part = self.splitDeviceName(dev)
		name = _mmcProductName(dev)
		if name:
			return name if part <= 1 else "%s (%s)" % (name, device)
		# Enumeration can run before language selection. Keep the cached fallback language-neutral.
		description = device
		have_model_descr = False
		# At hotplug phys points to the event, at startup to the device directory.
		for model_path in modelPaths(phys):
			try:
				model = readFile(model_path)
			except IOError:
				continue
			if model:
				description = model
				have_model_descr = True
				break
		else:
			print("couldn't read model of %s (%s)" % (dev, phys))
		from Tools.HardwareInfo import HardwareInfo
		if dev.find('sr') == 0 and dev[2].isdigit():
			devicedb = DEVICEDB_SR
		else:
			devicedb = DEVICEDB
		for physdevprefix, pdescription in list(devicedb.get(HardwareInfo().device_name,{}).items()):
			if phys.startswith(physdevprefix):
				if have_model_descr:
					description = pdescription + ' - ' + description
				else:
					description = pdescription
		# not wholedisk and not partition 1
		if part and part != 1 and description != device:
			description += " (Partition %d)" % part
		return description

	def addMountedPartition(self, device, desc):
		already_mounted = False
		for x in self.partitions[:]:
			if x.mountpoint == device:
				already_mounted = True
		if not already_mounted:
			self.partitions.append(Partition(mountpoint = device, description = desc))

	def removeMountedPartition(self, mountpoint):
		for x in self.partitions[:]:
			if x.mountpoint == mountpoint:
				self.partitions.remove(x)
				self.on_partition_list_change("remove", x)

# Names required by plugins; defined BEFORE the manager creation (harddiskmanager row below): at boot, the manager
# announces disks already mounted on a thread (announceMounted uses getProcMounts) before the rest of the module is
# read, and a name defined after that row gives NameError and the disk dropped out of the list (Disk mounting empty).
def getProcMounts():
	"""Rows from /proc/mounts, split; [] when unreadable."""
	try:
		with open("/proc/mounts", "r", errors="replace") as f:
			return [r.split() for r in f if r.strip()]
	except OSError:
		return []


def bytesToHumanReadable(size_bytes, binary=False):
	baza = 1024.0 if binary else 1000.0
	marime = float(size_bytes)
	for unitate in ("B", "kB", "MB", "GB", "TB"):
		if marime < baza or unitate == "TB":
			return "%.1f %s" % (marime, unitate) if unitate != "B" else "%d B" % marime
		marime /= baza


harddiskmanager = HarddiskManager()

# HDSatelit (CRF, forum 1276): the first large disk connected receives recordings alone when the location is on a stick and the user hasn't chosen
# another (Components/HdsLocInregistrari.pazesteDiscMare; on PC, without eTimer, it does nothing).
try:
	from Components.HdsLocInregistrari import pazesteDiscMare
	pazesteDiscMare(harddiskmanager)
except Exception as e:
	print("[Harddisk] discul mare pentru inregistrari: %r" % (e,))
