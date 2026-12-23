# Modified by moneasoftware.com and hdsatelit.com, 2026
# Hotplug for HDSatelit Image: follows kernel device events and keeps the partition list of
# harddiskmanager in step when USB sticks, disks and card readers are added or removed.
# Other plugins keep using hotplugNotifier from this module:
# every entry is called as fnc(device, media_state) with "1" = added and "0" = removed.
# USB devices (0.7.4): the same events go to Components/HdsDriverLipsa, which installs from our feed the driver of a
# Wi-Fi stick or USB network adapter that has none on the receiver (the map of USB IDs is made from the built packages).
import errno
import socket
from traceback import print_exc

from enigma import eTimer
from Components.Harddisk import harddiskmanager, isPhotoFrameStorage, photoFrameGone
from Plugins.Plugin import PluginDescriptor

NETLINK_KOBJECT_UEVENT = 15
KERNEL_EVENTS_GROUP = 1
POLL_INTERVAL_MS = 1000
# the base system (udev mount.sh) mounts first, enigma2 gives the stable name (/media/hdd, /media/usb) after this
# wait, and mounts the partition itself on that name only when nothing mounted it
MOUNT_WAIT_MS = 2000
# at start: the partitions the system mounted before enigma2 got their names when Components.Harddisk was loaded;
# this first pass names those mounted since then, the others are mounted by enigma2 after the longer wait
BOOT_NAMES_WAIT_MS = 300
BOOT_MOUNT_WAIT_MS = 10000
IGNORED_PREFIXES = ("loop", "ram", "mtdblock", "romblock", "zram", "dm-", "nbd")

hotplugNotifier = []


def notifyListeners(device, media_state):
	# one listener that fails must not stop the others
	for fnc in hotplugNotifier[:]:
		try:
			fnc(device, media_state)
		except Exception:
			print("[Hotplug] listener failed for %s:" % device)
			print_exc()


def parseUevent(data):
	"""kernel uevent: "ACTION@DEVPATH" then "KEY=VALUE" fields separated by zero bytes"""
	fields = data.split(b"\0")
	if not fields or b"@" not in fields[0]:
		return None
	event = {}
	for field in fields[1:]:
		key, sep, value = field.partition(b"=")
		if sep:
			event[key.decode("utf-8", "replace")] = value.decode("utf-8", "replace")
	return event


def physicalDevpath(event):
	"""DEVPATH of a block event when it tells where the device sits (/devices/..., current kernels); None on old sysfs
	(kernel 3.13 of the Vu+ Duo2: /block/sdb/sdb1, without the bus), so Harddisk finds the place from
	/sys/block/<disk>/device (0.8.0, MNT1: a stick plugged in again was "not a USB or SATA disk")"""
	devpath = event.get("DEVPATH") or ""
	return devpath if devpath.startswith("/devices/") else None


def handleEvent(event):
	if event.get("SUBSYSTEM") == "usb":
		usbEvent(event)
		return
	if event.get("SUBSYSTEM") != "block":
		return
	device = event.get("DEVNAME", "")
	if device.startswith("/dev/"):
		device = device[5:]
	if not device or device.startswith(IGNORED_PREFIXES):
		return
	action = event.get("ACTION")
	# LCD1412A: the disk of a photo frame in Mass Storage is left to LCD4linux, which switches it to Mini Monitor (no
	# partition read, no mount, no notice on screen); when it goes away its name is free again
	if action in ("add", "change") and isPhotoFrameStorage(device):
		print("[Hotplug] %s: disk of a photo frame, left to LCD4linux" % device)
		return
	if action == "remove" and photoFrameGone(device):
		print("[Hotplug] %s: photo frame disk gone" % device)
		return
	if action == "add":
		print("[Hotplug] added %s" % device)
		harddiskmanager.addHotplugPartition(device, physicalDevpath(event))
		harddiskmanager.scheduleMount(device, MOUNT_WAIT_MS)
		notifyListeners(device, "1")
		storageNotice("add", device)
	elif action == "remove":
		print("[Hotplug] removed %s" % device)
		harddiskmanager.removeHotplugPartition(device)
		notifyListeners(device, "0")
		storageNotice("remove", device)
	elif action == "change" and event.get("DISK_MEDIA_CHANGE") == "1":
		# card readers and optical drives: the medium changed, the device stays
		print("[Hotplug] medium changed on %s" % device)
		harddiskmanager.removeHotplugPartition(device)
		harddiskmanager.addHotplugPartition(device, physicalDevpath(event))
		harddiskmanager.scheduleMount(device, MOUNT_WAIT_MS)
		notifyListeners(device, "1")
		storageNotice("add", device)


def storageNotice(action, device):
	"""0.8.0: the notice on screen when a stick, disk or card is plugged in or removed (Components/HdsAnuntStocare)"""
	try:
		from Components import HdsAnuntStocare
		HdsAnuntStocare.eveniment(action, device)
	except Exception:
		print("[Hotplug] storage notice failed for %s:" % device)
		print_exc()


def usbEvent(event):
	"""a USB device or interface added or removed: the driver from our feed when the receiver has none for it"""
	try:
		from Components import HdsDriverLipsa
		HdsDriverLipsa.eveniment(event)
	except Exception:
		print("[Hotplug] USB event failed: %s" % event.get("DEVPATH"))
		print_exc()


def injectEvent(event):
	"""for tests and tools: handle an event given as a dict, as if it came from the kernel"""
	try:
		handleEvent(event)
	except Exception:
		print("[Hotplug] event failed: %s" % event)
		print_exc()


class UeventListener:
	def __init__(self):
		self.sock = None
		self.timer = None
		self.notifier = None

	def start(self):
		if self.sock is not None:
			return True
		# A native socket call can raise SystemError while constructing OSError.
		# Retry once with a fresh socket, never with a partially configured one.
		for attempt in range(2):
			sock = None
			try:
				sock = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, NETLINK_KOBJECT_UEVENT)
				sock.bind((0, KERNEL_EVENTS_GROUP))
				sock.setblocking(False)
				break
			except (OSError, AttributeError, SystemError) as err:
				if sock is not None:
					try:
						sock.close()
					except (OSError, SystemError) as closeErr:
						print("[Hotplug] closing kernel socket failed (%s)" % closeErr)
				if isinstance(err, SystemError) and attempt == 0:
					print("[Hotplug] retrying kernel socket setup (%s)" % err)
					continue
				print("[Hotplug] kernel device events not available (%s)" % err)
				return False
		self.sock = sock
		# PRF0212D (02.12.2026, Eduard 11:17: faster than any other image): the socket is read when the kernel sends
		# an event (eSocketNotifier, POLLIN), so the main loop no longer wakes every second for it while nothing is
		# plugged in. Where a notifier cannot be made, a timer reads the non-blocking socket once a second, as before.
		try:
			from enigma import eSocketNotifier
			# POLLIN | POLLERR: a full queue (ENOBUFS, a burst of events) is reported as POLLERR; asked for, it calls
			# dataAvailable, whose recv takes the error, instead of the main loop seeing it unhandled at every round
			notifier = eSocketNotifier(sock.fileno(), 1 | 8)
			notifier.callback.append(self.dataAvailable)
			self.notifier = notifier
		except Exception as err:
			print("[Hotplug] no notifier for kernel events (%s): reading once a second" % err)
			timer = eTimer()
			timer.callback.append(self.dataAvailable)
			timer.start(POLL_INTERVAL_MS, False)
			self.timer = timer
		print("[Hotplug] listening for kernel device events")
		return True

	def stop(self):
		if self.timer is not None:
			self.timer.stop()
			self.timer = None
		if self.notifier is not None:
			self.notifier.stop()        # out of the main loop before the socket closes (no POLLNVAL on a closed fd)
			if self.dataAvailable in self.notifier.callback:
				self.notifier.callback.remove(self.dataAvailable)
			self.notifier = None
		if self.sock is not None:
			self.sock.close()
			self.sock = None

	def dataAvailable(self, _what=None):
		retried = False
		while self.sock is not None:
			try:
				data = self.sock.recv(16384)
			except BlockingIOError:
				return
			except (OSError, SystemError) as err:
				# One retry per callback keeps the notifier on transient errors.
				# Repeated failures must yield to the main loop, even on the timer.
				if isinstance(err, SystemError) and not retried:
					print("[Hotplug] retrying kernel event read (%s)" % err)
					retried = True
					continue
				if getattr(err, "errno", None) == errno.ENOBUFS:
					# events lost in a burst: the error is taken, the next ones are read
					print("[Hotplug] kernel events lost in a burst (%s)" % err)
					continue
				print("[Hotplug] reading kernel events failed (%s)" % err)
				if self.notifier is not None:
					# PRF0212D: a socket in error would wake the notifier at every round: back to the timer
					self.notifier.stop()
					self.notifier = None
					self.timer = eTimer()
					self.timer.callback.append(self.dataAvailable)
					self.timer.start(POLL_INTERVAL_MS, False)
				return
			if not data:
				return
			event = parseUevent(data)
			if event:
				injectEvent(event)


listener = UeventListener()


def autostart(reason, **kwargs):
	if reason == 0:
		listener.start()
		# devices already present at start
		harddiskmanager.scheduleMount(None, BOOT_NAMES_WAIT_MS, mountedOnly = True)
		harddiskmanager.scheduleMount(None, BOOT_MOUNT_WAIT_MS)
	else:
		listener.stop()


def sessionstart(reason, session=None, **kwargs):
	# the drivers of USB sticks left in the socket at start, and the messages on screen, need the session
	if reason == 0 and session is not None:
		try:
			from Components import HdsDriverLipsa
			HdsDriverLipsa.porneste(session)
		except Exception:
			print_exc()
		try:
			from Components import HdsAnuntStocare
			HdsAnuntStocare.porneste(session)
		except Exception:
			print_exc()
		try:
			from Components import HdsTimeshiftRamas
			HdsTimeshiftRamas.porneste()
		except Exception:
			print_exc()


def Plugins(**kwargs):
	return [PluginDescriptor(name="Hotplug", description=_("Follows added and removed storage devices"), where=PluginDescriptor.WHERE_AUTOSTART, needsRestart=True, fnc=autostart),
		PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, needsRestart=True, fnc=sessionstart)]
