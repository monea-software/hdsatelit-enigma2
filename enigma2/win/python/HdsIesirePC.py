# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HD Satelit Windows, the end of the program (WIN3012A, 30.12.2026).

After the window was closed, enigma2.exe stayed for half a minute more without any window: the settings, the channel list and the guide were written after 3 s, and the rest
was only the clean-up of Python (Py_Finalize), which gives nothing back to anyone, the process ends anyway. Whoever clicked the icon in that time got "is already running".
Now the process ends as soon as everything is written, with the exit code that was asked for (the launcher starts the program again at 3 and 5).

leaga() is called by mytest.py before anything takes quitMainloop from enigma: the code asked for by any screen or plugin is kept here and written to CALE for the launcher
(win/launcher/hdsatelit.c, codulIesirii). Without a code the window was closed by its X (SDL_QUIT: 0).
incheie() is called by Components/HdsPaznic.laSfarsitulIesirii, the first function of atexit: after all the saves, C++ and Python."""
import os
import sys

CALE = "/tmp/hds-iesire"
_cod = [None]


def in_program():
	"""True only inside enigma2.exe: the module is also loaded by tests and by the separate Python processes."""
	return sys.platform == "win32" and "_enigma" in sys.builtin_module_names


def tine_minte(cod, cale=CALE):
	try:
		_cod[0] = int(cod)
		with open(cale, "w") as f:
			f.write("cod=%d\n" % _cod[0])
	except (OSError, TypeError, ValueError):
		pass


def leaga(enigma=None):
	if enigma is None:
		import enigma
	veche = enigma.quitMainloop
	if getattr(veche, "hds_pc", False):
		return

	def quitMainloop(cod=0, *alte):
		tine_minte(cod)
		return veche(cod, *alte)
	quitMainloop.hds_pc = True
	enigma.quitMainloop = quitMainloop


def incheie(opreste=None):
	"""Ends the process now. The other functions of atexit still run (logs, temporary folders); the one that called us does nothing the second time."""
	if opreste is None and not in_program():
		return False
	import atexit
	cod = _cod[0] or 0
	try:
		atexit._run_exitfuncs()
	except BaseException:
		pass
	for f in (sys.stdout, sys.stderr):
		try:
			f.flush()
		except Exception:
			pass
	if opreste is not None:
		return opreste(cod)
	import ctypes
	k = ctypes.WinDLL("kernel32")
	k.GetCurrentProcess.restype = ctypes.c_void_p
	k.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
	k.TerminateProcess(k.GetCurrentProcess(), cod)
	return True
