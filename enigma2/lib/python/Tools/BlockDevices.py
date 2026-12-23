# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Block device names: which disk a partition belongs to and which disk holds the running system.
No enigma imports, so it can be tested on a PC."""
import re
import os


def runtimePartitionLayout(root=None, rules=None, cmdline=""):
	"""Read bounded sysfs geometry, without block reads, UUIDs or arbitrary labels.
	The installed model is a base layout; runtime root/kernel identify the running slot.
	This diagnostic never changes the model or authorises a partition write.
	"""
	disk = internalMmcDisk(root, rules)
	if not disk:
		return {"error": "model-disks-conflict"}
	fields = [x.split("=", 1) for x in cmdline.split() if "=" in x]
	if any(sum(k == key for k, _v in fields) > 1 for key in ("root", "kernel", "rootsubdir")):
		return {"error": "boot-parameter-repeated"}
	p = dict(fields)
	def device(key):
		v = p.get(key, "")
		return v[5:] if re.fullmatch(r"/dev/" + re.escape(disk) + r"p[1-9][0-9]*", v) else ""
	def read(name, field):
		try:
			with open(os.path.join(root or "/", "sys/class/block", name, field), encoding="ascii") as f:
				return f.read(4097)
		except (OSError, UnicodeError):
			return ""
	if not os.path.isdir(os.path.join(root or "/", "sys/class/block")):
		return {"error": "sysfs-unavailable"}
	parts = []
	# DAT1412A: and entries named by label (kernel Dreambox One/Two), with the name <disc>pN after major:minor.
	for entry in diskPartitions(disk, root):
		name = entry["sysfs"]
		if len(parts) >= 64:
			return {"error": "too-many-partitions"}
		start, size = read(name, "start").strip(), read(name, "size").strip()
		if not (re.fullmatch(r"[0-9]{1,18}", start) and re.fullmatch(r"[0-9]{1,18}", size) and int(size) > 0):
			continue
		label = next((x[9:] for x in read(name, "uevent").splitlines() if x.startswith("PARTNAME=")), "") or (
			name if name != entry["device"] else "")
		label = label if re.fullmatch(r"(?:(?:boot|kernel|linuxkernel|rootfs|linuxrootfs|recovery)[0-9]{0,2}|userdata)", label, re.I) else ""
		parts.append({"device": entry["device"], "start_sectors": int(start), "size_sectors": int(size), "label": label})
	known = {x["device"] for x in parts}
	kernel, rootfs = device("kernel"), device("root")
	sub = p.get("rootsubdir", "")
	return {"disk": disk, "partitions": parts, "kernel": kernel, "root": rootfs,
		"subdir": sub if re.fullmatch(r"linuxrootfs[1-9][0-9]?", sub) else "",
		"runtime_verified": bool(kernel in known and rootfs in known and kernel != rootfs),
		"base_matches": bool(rules and kernel == rules.get("kernel_part") and rootfs == rules.get("rootfs_part"))}

# PRF0312B (03.12.2026): at interface start the harddisk manager asks for every partition (251 calls on .129), and each call
# read and parsed /etc/hdsatelit-model again (~0.6 s on the interface thread). The parsed rules are kept per file and
# reused while the file is the same (path, size, mtime, inode); a changed or new file is read again.
_MODEL_RULES = {}


def _modelRules(path):
	"""{kernel_part, rootfs_part} from the model file ({} when missing), or None for conflicting repeated keys."""
	try:
		st = os.stat(path)
		sign = (st.st_size, st.st_mtime_ns, st.st_ino, st.st_dev)
	except OSError:
		_MODEL_RULES.pop(path, None)
		return {}
	old = _MODEL_RULES.get(path)
	if old is not None and old[0] == sign:
		return dict(old[1]) if old[1] is not None else None
	rules = {}
	try:
		with open(path, encoding="utf-8") as f:
			for line in f.read(16384).splitlines():
				key, sep, value = line.partition("=")
				if sep and key in ("kernel_part", "rootfs_part"):
					if key in rules:
						rules = None
						break
					rules[key] = value.strip()
	except OSError:
		return {}
	_MODEL_RULES[path] = (sign, rules)
	return dict(rules) if rules is not None else None


PARTITION_P_RX = re.compile(r"^(mmcblk[0-9]+|nvme[0-9]+n[0-9]+)p[0-9]+$")
SPECIAL_MMC_RX = re.compile(r"^mmcblk[0-9]+(rpmb|boot[0-9]+)$")

def internalMmcDisk(root=None, rules=None):
	"""Internal eMMC from the installed model, independent of a USB/card boot.
	Conflicting model partitions fail closed. Older images without a model retain mmcblk0.
	Never infer the internal disk from root=, which can name removable storage.
	"""
	if rules is None:
		rules = _modelRules(os.path.join(root or "/", "etc", "hdsatelit-model"))
		if rules is None:
			return ""
	disks = set()
	for key in ("kernel_part", "rootfs_part"):
		m = re.fullmatch(r"(mmcblk[0-9]+)p[1-9][0-9]*", rules.get(key, ""))
		if m:
			disks.add(m.group(1))
	return next(iter(disks)) if len(disks) == 1 else ("" if disks else "mmcblk0")

def isInternalMmcPartition(device, root=None, rules=None):
	disk = internalMmcDisk(root, rules)
	return bool(disk and re.fullmatch(r"/dev/" + re.escape(disk) + r"p[1-9][0-9]*", device or ""))

def nativeImagePair(cmdline, rules):
	"""Edision GPT pairs from its image class: boot, kernel1/rootfs1 ... kernel4/rootfs4.
	Return the exact running pair or None. A card, subdirectory, conflicting
	kernel or repeated parameter cannot select an internal image for writing.
	"""
	if rules.get("machine") not in ("osmio4k", "osmio4kplus", "osmini4k"):
		return None
	if rules.get("kernel_part") != "mmcblk1p2" or rules.get("rootfs_part") != "mmcblk1p3":
		return None
	fields = [arg.split("=", 1) for arg in (cmdline or "").split() if "=" in arg]
	if any(sum(k == key for k, _ in fields) > 1 for key in ("root", "kernel", "rootsubdir", "rootfstype")):
		return None
	p = dict(fields)
	if "rootsubdir" in p or p.get("rootfstype", "ext4") != "ext4" or "kexec" in p:
		return None
	for slot in range(1, 5):
		kernel, rootfs = "/dev/mmcblk1p%d" % (2 * slot), "/dev/mmcblk1p%d" % (2 * slot + 1)
		if p.get("root") == rootfs and p.get("kernel", kernel) == kernel:
			return kernel, rootfs
	return None

def diskOfPartition(name):
	"""mmcblk0p10 -> mmcblk0, nvme0n1p2 -> nvme0n1, sda1 -> sda; a disk name is returned unchanged"""
	m = PARTITION_P_RX.match(name)
	if m:
		return m.group(1)
	if name.startswith("mmcblk") or name.startswith("nvme"):
		return name
	return name.rstrip("0123456789")

SYS_CLASS_BLOCK = "/sys/class/block"
SYS_BLOCK = "/sys/block"

# 0.8.0 (MNT1, 28.11.2026, Vu+ Duo2 with kernel 3.13): on the old sysfs (CONFIG_SYSFS_DEPRECATED) /sys/class/block does
# not exist; the disk is a real folder in /sys/block/<disc>, the partition stays under it (/sys/block/sda/sda1), and the location
# on the bus (usb, ata) is found only from the /sys/block/<disc>/device link. The functions below give the same path formats
# for both. File functions (exists, listdir, realpath) can be provided from outside: tests on PC use a fake file system.

def _oldSysfs(exists, class_dir, block_dir):
	return not exists(class_dir) and exists(block_dir)

def sysBlockPath(name, exists=None, class_dir=SYS_CLASS_BLOCK, block_dir=SYS_BLOCK):
	"""sysfs folder of a block device (disk or partition): <class_dir>/<name> when the kernel has /sys/class/block;
	on old sysfs /sys/block/<disk> for a disk and /sys/block/<disk>/<partition> for a partition"""
	import os.path
	exists = exists or os.path.exists
	class_dir, block_dir = class_dir.rstrip("/"), block_dir.rstrip("/")
	cls = class_dir + "/" + name
	if exists(cls) or not _oldSysfs(exists, class_dir, block_dir):
		return cls
	if exists(block_dir + "/" + name):
		return block_dir + "/" + name
	return block_dir + "/" + diskOfPartition(name) + "/" + name

def sysBlockNames(listdir=None, exists=None, class_dir=SYS_CLASS_BLOCK, block_dir=SYS_BLOCK):
	"""names of all block devices (disks and partitions), like listdir(/sys/class/block); on old sysfs from /sys/block"""
	import os
	listdir = listdir or os.listdir
	exists = exists or os.path.exists
	class_dir, block_dir = class_dir.rstrip("/"), block_dir.rstrip("/")
	if not _oldSysfs(exists, class_dir, block_dir):
		return listdir(class_dir)
	names = []
	for disk in listdir(block_dir):
		names.append(disk)
		try:
			names.extend(n for n in listdir(block_dir + "/" + disk) if n.startswith(disk) and n != disk)
		except OSError:
			pass
	return names

# DAT1412A (14.12.2026): kernel Dreambox One/Two (AS1102, juandon session, MOH Boot) names partitions eMMC in sysfs by
# GPT label (boot, dreambox-data, dreambox-rootfs, ...), not mmcblk0pN; /proc/partitions and /dev keep mmcblk0pN with the
# same major:minor (179:N). Our kernel names them mmcblk0pN in sysfs as well. Searches for <disc>pN in sysfs found nothing under
# the Dream kernel; diskPartitions gives both, with the name mmcblk0pN linked after major:minor
# (MediuImagine.partitiiGptPeDisc, runtimePartitionLayout; Harddisk.dreamDataIdentity does the same with its functions).

def _readSmall(p):
	try:
		with open(p, encoding="ascii") as f:
			return f.read(4097).strip()
	except (OSError, UnicodeError):
		return ""

def diskPartitions(disk, root=None, listdir=None, exists=None, read=None, class_dir=None, block_dir=None, proc_partitions=None):
	"""[{"sysfs": entry name in /sys/class/block, "device": <disc>pN, "devno": "major:minor"}] for disk partitions, in the order
	of entries. <disc>pN entries remain as before. An entry with a different name (label, Dream kernel) is a disk partition when
	its major:minor is that of a <disc>pN in /proc/partitions, from where the name also comes; without a pair, it is left
	aside. [] when sysfs is not read. File functions (listdir, exists, read: text of a file, IOError/OSError if missing) and
	paths can be provided from outside, like for sysBlockNames (Harddisk and its tests); otherwise under `root`."""
	rad = root or "/"
	class_dir = class_dir or os.path.join(rad, "sys/class/block")
	block_dir = block_dir or os.path.join(rad, "sys/block")
	proc_partitions = proc_partitions or os.path.join(rad, "proc/partitions")
	exists = exists or os.path.exists
	read = read or _readSmall
	def text(p):
		try:
			return (read(p) or "").strip()
		except (IOError, OSError, UnicodeError):
			return ""
	rx = re.compile(re.escape(disk) + r"p[1-9][0-9]*")
	try:
		names = sysBlockNames(listdir, exists, class_dir, block_dir)
	except OSError:
		return []
	proc = {}
	for line in text(proc_partitions).splitlines():
		c = line.split()
		if len(c) == 4 and c[0].isdigit() and c[1].isdigit() and rx.fullmatch(c[3]):
			proc["%s:%s" % (c[0], c[1])] = c[3]
	parts = []
	for name in sorted(names):
		devno = text(sysBlockPath(name, exists, class_dir, block_dir).rstrip("/") + "/dev")
		device = name if rx.fullmatch(name) else proc.get(devno, "")
		if device:
			parts.append({"sysfs": name, "device": device, "devno": devno})
	return parts

def physicalBlockPath(real, realpath=None, block_dir=SYS_BLOCK):
	"""real = the resolved sysfs path of a block device. On current sysfs it is already its place on the buses
	(/sys/devices/.../usb1/.../block/sda/sda1) and comes back unchanged. On old sysfs it is /sys/block/sda/sda1: the place
	of the disk comes from /sys/block/sda/device, with the same form (.../0:0:0:0/block/sda/sda1)."""
	import os.path
	realpath = realpath or os.path.realpath
	norm = (real or "").replace("\\", "/")
	base = block_dir.replace("\\", "/").rstrip("/") + "/"
	if not norm.startswith(base):
		return real
	rest = norm[len(base):].strip("/")
	disk = rest.split("/")[0]
	if not disk:
		return real
	try:
		dev = realpath(base + disk + "/device").replace("\\", "/").rstrip("/")
	except (OSError, ValueError):
		return real
	if dev == (base + disk + "/device"):
		# no link: nothing better is known
		return real
	return dev + "/block/" + rest

def sysBlockDevicePath(name, exists=None, realpath=None, class_dir=SYS_CLASS_BLOCK, block_dir=SYS_BLOCK):
	"""place of a block device on the buses (to see usb / ata in it), the same form on old and current sysfs"""
	import os.path
	realpath = realpath or os.path.realpath
	return physicalBlockPath(realpath(sysBlockPath(name, exists, class_dir, block_dir)), realpath, block_dir)

def isSpecialMmcArea(name):
	"""eMMC boot and replay protected areas: never storage for recordings"""
	return SPECIAL_MMC_RX.match(name) is not None

def rootDeviceName(cmdline, mounts):
	"""disk holding the system: root=/dev/... from the kernel command line, else the device mounted on /
	mounts is a list of (source, mountpoint) pairs"""
	for arg in cmdline.split():
		if arg.startswith("root=/dev/"):
			return diskOfPartition(arg[len("root=/dev/"):])
	for source, mountpoint in mounts:
		if mountpoint == "/" and source.startswith("/dev/"):
			return diskOfPartition(source[len("/dev/"):])
	return None
