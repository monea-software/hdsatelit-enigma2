# Modified by moneasoftware.com and hdsatelit.com, 2026
from fcntl import ioctl
from struct import pack, unpack, error as StructError
from os.path import isdir

def getFPVersion():
	ret = None
	try:
		ret = int(open("/proc/stb/fp/version", "r").read())
	except (IOError, ValueError):
		try:
			with open("/dev/dbox/fp0", "rb") as fp:
				ret = ioctl(fp.fileno(),0)
		except (IOError, ValueError, SystemError):
			print("getFPVersion failed!")
	return ret

def setFPWakeuptime(wutime):
	try:
		open("/proc/stb/fp/wakeup_time", "w").write(str(wutime))
	except IOError:
		try:
			fp = open("/dev/dbox/fp0")
			ioctl(fp.fileno(), 6, pack('L', wutime)) # set wake up
		except IOError:
			print("setFPWakeupTime failed!")

def setRTCtime(wutime):
	# This driver node changes the Linux clock instead of a hardware RTC.
	if isdir("/sys/module/hi_dvb"):
		return
	try:
		open("/proc/stb/fp/rtc", "w").write(str(wutime))
	except IOError:
		try:
			fp = open("/dev/dbox/fp0")
			ioctl(fp.fileno(), 0x101, pack('L', wutime)) # set wake up
		except IOError:
			print("setRTCtime failed!")

def getFPWakeuptime():
	ret = 0
	try:
		ret = int(open("/proc/stb/fp/wakeup_time", "r").read())
	except (IOError, ValueError):
		try:
			with open("/dev/dbox/fp0", "rb") as fp:
				ret = unpack('L', ioctl(fp.fileno(), 5, pack('L', 0)))[0]
		except (IOError, ValueError, SystemError, StructError):
			print("getFPWakeupTime failed!")
	return ret

def getFPWasTimerWakeup():
	# The node may be empty on the first read during cold boot.
	try:
		for _ in range(2):
			with open("/proc/stb/fp/was_timer_wakeup", "r") as node:
				value = node.read().strip()
			if value:
				return int(value) == 1
	except (OSError, ValueError, SystemError):
		pass

	try:
		# Drivers write either a byte or a 32-bit word. Leave unused bytes zero.
		flag = bytearray(4)
		with open("/dev/dbox/fp0", "rb") as fp:
			ioctl(fp.fileno(), 9, flag, True)
		# Only 1 in either byte order confirms a timer. 0xffffffff is unknown.
		return flag in (b"\x01\0\0\0", b"\0\0\0\x01")
	except (OSError, ValueError, SystemError):
		print("wasTimerWakeup failed!")
		return False

def clearFPWasTimerWakeup():
	try:
		with open("/proc/stb/fp/was_timer_wakeup", "w") as node:
			node.write("0")
	except (OSError, ValueError, SystemError):
		try:
			with open("/dev/dbox/fp0", "rb") as fp:
				ioctl(fp.fileno(), 10)
		except (OSError, ValueError, SystemError):
			print("clearFPWasTimerWakeup failed!")
