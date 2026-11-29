# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Block device names: which disk a partition belongs to and which disk holds the running system.
No enigma imports, so it can be tested on a PC."""
import re

PARTITION_P_RX = re.compile(r"^(mmcblk[0-9]+|nvme[0-9]+n[0-9]+)p[0-9]+$")
SPECIAL_MMC_RX = re.compile(r"^mmcblk[0-9]+(rpmb|boot[0-9]+)$")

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

# 0.8.0 (MNT1, 28.11.2026, Vu+ Duo2 cu nucleul 3.13): pe sysfs-ul vechi (CONFIG_SYSFS_DEPRECATED) /sys/class/block nu
# exista; discul e un dosar adevarat in /sys/block/<disc>, partitia sta sub el (/sys/block/sda/sda1), iar locul pe magistrala
# (usb, ata) se afla numai din legatura /sys/block/<disc>/device. Functiile de mai jos dau aceleasi forme de cai pe ambele.
# Functiile de fisiere (exists, listdir, realpath) se pot da din afara: probele de pe PC folosesc un sistem de fisiere fals.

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
