# Modificat de moneasoftware.com si hdsatelit.com, 2026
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
	was_wakeup = False
	try:
		was_wakeup = int(open("/proc/stb/fp/was_timer_wakeup", "r").read()) and True or False
	except:
		try:
			fp = open("/dev/dbox/fp0")
			was_wakeup = unpack('B', ioctl(fp.fileno(), 9, ' '))[0] and True or False
		except IOError:
			print("wasTimerWakeup failed!")
	return was_wakeup

def clearFPWasTimerWakeup():
	try:
		open("/proc/stb/fp/was_timer_wakeup", "w").write('0')
	except:
		try:
			fp = open("/dev/dbox/fp0")
			ioctl(fp.fileno(), 10)
		except IOError:
			print("clearFPWasTimerWakeup failed!")
