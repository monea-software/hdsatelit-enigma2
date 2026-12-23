# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Tools.StbHardware: names that external plugins import for the front panel and device identity.

Plugins (e.g., EPGImport, plugin.py:35) perform `from Tools.StbHardware import ...` on load; without the module, they
fail to load entirely. Our note: the front panel goes through Tools/DreamboxHardware.py, already used by mytest.py, and
the identity comes from image rules, then from /proc/stb..
Nothing is thrown and nothing is touched during module loading.

What does not exist on the device returns a safe value, the same every time:
- getFPWasTimerWakeup -> False (manual power-on: the plugin does not return the device to full shutdown);
- getFPWakeuptime -> 0, getFPVersion -> None, getBoxProc/getBoxProcType/getBoxRCType -> "unknown",
  getHWSerial -> "unavailable"; writes (setFPWakeuptime, setRTCtime, setRTCoffset) do nothing.
"""

from os.path import exists
from time import localtime, time

NECUNOSCUT = "unknown"
FARA_SERIE = "unavailable"

_TREZIRE = "/proc/stb/fp/was_timer_wakeup"
_RTC_OFFSET = "/proc/stb/fp/rtc_offset"

# initial read, from Navigation or from the first request: (wake-up from timer, read error)
_trezire = None


def _citeste(*cai):
	"""The first file in the paths that can be read and is not empty, without spaces; otherwise None."""
	for cale in cai:
		try:
			with open(cale, "r", encoding="utf-8", errors="replace") as f:
				text = f.read().strip()
		except OSError:
			continue
		if text:
			return text
	return None


def getFPVersion():
	try:
		from Tools.DreamboxHardware import getFPVersion as citeste
		return citeste()
	except Exception as e:
		print("[StbHardware] versiunea panoului: %r" % (e,))
		return None


def setFPWakeuptime(wutime):
	try:
		from Tools.DreamboxHardware import setFPWakeuptime as scrie
		scrie(wutime)
	except Exception as e:
		print("[StbHardware] ora de trezire: %r" % (e,))


def getFPWakeuptime():
	try:
		from Tools.DreamboxHardware import getFPWakeuptime as citeste
		return citeste()
	except Exception as e:
		print("[StbHardware] ora de trezire: %r" % (e,))
		return 0


def setRTCtime(wutime):
	try:
		from Tools.DreamboxHardware import setRTCtime as scrie
		scrie(wutime)
	except Exception as e:
		print("[StbHardware] ceasul panoului: %r" % (e,))


def setRTCoffset(forsleep=None):
	"""Front panel clock offset from UTC, in seconds (current timezone), only where the node exists.
	forsleep: accepted for callers, the node receives the same value."""
	if not exists(_RTC_OFFSET):
		return
	try:
		with open(_RTC_OFFSET, "w", encoding="ascii") as f:
			f.write(str(localtime(time()).tm_gmtoff))
	except OSError as e:
		print("[StbHardware] abaterea ceasului: %r" % (e,))


def _citesteTrezirea():
	"""(wake-up from timer, error). The node is read from procfs; on devices without it, via the old device."""
	text = _citeste(_TREZIRE)
	if text is not None:
		try:
			return bool(int(text)), False
		except ValueError:
			return False, True
	try:
		from Tools.DreamboxHardware import getFPWasTimerWakeup as citeste
		return bool(citeste()), False
	except Exception as e:
		print("[StbHardware] trezirea de la ceas: %r" % (e,))
		return False, True


def rememberFPWasTimerWakeup(was_timer_wakeup):
	"""Keep the initial read from Navigation, before it clears the flag from the driver."""
	global _trezire
	if _trezire is None:
		_trezire = bool(was_timer_wakeup), False


def getFPWasTimerWakeup(check=False):
	"""True when the device started by itself, from the timer. It is read only once: plugins ask even long after startup.
	Navigation keeps the read before clearing; without it, the first request reads and clears the flag. An interface
	restart reads the already cleared flag and it no longer counts as a wake-up.
	check=True returns the pair (value, read error)."""
	global _trezire
	if _trezire is None:
		_trezire = _citesteTrezirea()
		if _trezire[0]:
			clearFPWasTimerWakeup()
	return _trezire if check else _trezire[0]


def clearFPWasTimerWakeup():
	"""Clear the flag from the driver; the getFPWasTimerWakeup response for the current startup remains."""
	try:
		from Tools.DreamboxHardware import clearFPWasTimerWakeup as sterge
		sterge()
	except Exception as e:
		print("[StbHardware] stergerea trezirii: %r" % (e,))


def getBoxProc():
	"""Image model, then board model, same as in reports."""
	from Tools.HardwareInfo import getModelName
	return getModelName()


def getBoxProcType():
	return _citeste("/proc/stb/info/type") or NECUNOSCUT


def serieHardware(citeste):
	"""First device series, no padding values. CPU and disk have their own series."""
	for cale in ("/proc/stb/info/sn", "/proc/stb/info/serial", "/proc/stb/info/serial_number",
			"/sys/class/dmi/id/product_serial"):
		serie = (citeste(cale) or "").strip().rstrip("\x00").strip()
		if not serie.isprintable() or "\ufffd" in serie or len(serie) > 128:
			continue
		text = serie.casefold()
		if text in ("1", "unknown", "undefined", "none", "null", "n/a", FARA_SERIE,
				"to be filled by o.e.m.", "default string", "system serial number"):
			continue
		if text.removeprefix("0x").strip("0 :-"):
			return serie
	return ""


def getHWSerial():
	return serieHardware(_citeste) or FARA_SERIE


def getBoxRCType():
	return _citeste("/proc/stb/ir/rc/type") or NECUNOSCUT
