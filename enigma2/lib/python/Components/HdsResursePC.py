# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Computer resources, separate from receiver flash/RAM limits."""
import ntpath
import os
import shutil
import sys

MARCAJ_OS = "/etc/hdsatelit-os"
LIBER_MINIM_PC = 5 * 1000 ** 3


def pePC():
	program = os.environ.get("HDS_PROGRAM", "")
	return (os.environ.get("HDS_PC") == "1" or program in ("windows", "linux")
		or bool(program and (os.path.isabs(program) or ntpath.isabs(program)))
		or os.path.exists(MARCAJ_OS))


def versiunePC(cale="/etc/image-version"):
	"""LNX3112A: the number of HD Satelit Linux and HD Satelit OS between two versions of the receivers ("0.8.2.3"), from imageversion=; "" on a receiver and for a number of
	three parts. The row version= (0082...) has no place for the fourth: with it the program called itself 0.8.2 on the screen, on the web page and in reports.
	Only for showing: "Check for updates" goes by the packages, not by this number."""
	if not pePC():
		return ""
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("imageversion="):
					v = rand.split("=", 1)[1].strip()
					return v if v.count(".") > 2 and v.replace(".", "").isdigit() else ""
	except OSError:
		pass
	return ""


def caleProgram():
	program = os.environ.get("HDS_PROGRAM", "")
	if program and program not in ("windows", "linux") and (os.path.isabs(program) or ntpath.isabs(program)):
		return program
	if os.path.exists(MARCAJ_OS):
		return "/"
	return os.path.dirname(os.path.realpath(sys.executable))


def discProgram(cale=None):
	"""(real disk, total, free), without percentage and without the launcher's virtual disk."""
	cale = cale or caleProgram()
	if os.path.isfile(cale):
		cale = os.path.dirname(cale)
	u = shutil.disk_usage(cale)
	if os.name == "nt":
		disc = ntpath.splitdrive(os.path.realpath(cale))[0]
	else:
		disc = "/"
		cale = os.path.realpath(cale)
		try:
			with open("/proc/self/mountinfo") as f:
				for rand in f:
					p = rand.split()
					if len(p) > 5:
						m = p[4].replace("\\040", " ").replace("\\134", "\\")
						if (cale == m or cale.startswith(m.rstrip("/") + "/")) and len(m) > len(disc):
							disc = m
		except OSError:
			pass
	return disc, u.total, u.free


def memorieKb():
	"""RAM fizic disponibil, kB. Windows: API nativ; Linux/OS: MemAvailable al gazdei."""
	if os.name == "nt":
		import ctypes
		class Stare(ctypes.Structure):
			_fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
				(n, ctypes.c_uint64) for n in ("total", "free", "page_total", "page_free", "virtual_total", "virtual_free", "extended")]
		s = Stare()
		s.length = ctypes.sizeof(s)
		if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
			raise OSError("GlobalMemoryStatusEx")
		# Windows PageFile includes RAM: we do not report it a second time as Linux swap.
		return {"MemTotal": s.total // 1024, "MemFree": s.free // 1024, "MemAvailable": s.free // 1024,
			"SwapTotal": max(0, s.page_total - s.total) // 1024,
			"SwapFree": min(max(0, s.page_total - s.total), s.page_free) // 1024}
	date = {}
	with open("/proc/meminfo") as f:
		for rand in f:
			p = rand.split()
			if len(p) >= 2 and p[0].endswith(":") and p[1].isdigit():
				date[p[0][:-1]] = int(p[1])
	return date
