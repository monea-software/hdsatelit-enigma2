# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""LOT2212A (RAC12125, RAT1312B): a thread refused by the system gets a second chance, for the image and for plugins.

From the automatic reports (Vu+ Solo 4K, Duo 4K SE, Uno 4K SE, Zero 4K, SF8008, GigaBlue, Novaler): enigma2 stopped with
"RuntimeError: can't start new thread" with 25-45 threads and hundreds of MB of free memory; a MemoryError appeared in the same
process. The system refused the 8 MB of address space asked for the stack of each thread, not the thread itself: either the
process has a memory limit (set by something that runs inside enigma2), or the receiver is small (DM800se, 180 MB).

What it does, only after a refusal: puts back the memory limits of the process, if something lowered them, then asks once more
with a smaller stack (STIVA). When it is refused again, the error reaches the caller exactly as before. A thread that starts
the first time is not touched in any way."""

import _thread
import threading

STIVA = 512 * 1024		# 16 times what musl gives, 2 times the thread of the HTTP player (hdsfluxhttp.cpp)
_numar = {"rezerva": 0, "refuz": 0, "limite": 0}
_originale = {}
_lacat = _thread.allocate_lock()


def _limite():
	"""Memory limits lowered inside the process are put back; returns the list of what was changed, for the log."""
	schimbate = []
	try:
		import resource
	except ImportError:
		return schimbate
	for nume in ("RLIMIT_AS", "RLIMIT_DATA"):
		try:
			care = getattr(resource, nume)
			moale, tare = resource.getrlimit(care)
			if moale == resource.RLIM_INFINITY:
				continue
			try:
				resource.setrlimit(care, (resource.RLIM_INFINITY, resource.RLIM_INFINITY))
			except (ValueError, OSError):
				if moale == tare:
					continue
				resource.setrlimit(care, (tare, tare))
			schimbate.append("%s %d" % (nume, moale))
		except (AttributeError, ValueError, OSError):
			pass
	return schimbate


def _stare():
	"""What the process has at the refusal: address space, threads, the rule of the kernel for memory promises."""
	rez = []
	try:
		with open("/proc/self/status") as f:
			for rand in f:
				if rand.startswith(("VmSize:", "VmRSS:", "Threads:")):
					rez.append(" ".join(rand.split()))
		with open("/proc/sys/vm/overcommit_memory") as f:
			rez.append("overcommit " + f.read(8).strip())
	except (OSError, ValueError, MemoryError):
		pass
	return ", ".join(rez)


def _jurnal(cheie, text):
	# 1, 2, 4, 8 ...: a plugin that asks every second does not fill the log.
	n = _numar[cheie] = _numar[cheie] + 1
	if n & (n - 1) == 0:
		print("[HdsFirRezerva] %s (de %d ori); %s" % (text, n, _stare()))


def _cuRezerva(original, inainte=None):
	"""inainte(args): what the second attempt needs before it (the handle of a threading.Thread)."""
	def porneste(*args, **kwargs):
		try:
			return original(*args, **kwargs)
		except (RuntimeError, MemoryError) as e:
			# "threads can only be started once", the end of the interpreter and the like are not refusals of the system.
			if isinstance(e, RuntimeError) and "can't start new thread" not in str(e):
				raise
		with _lacat:
			schimbate = _limite()
			if schimbate:
				_jurnal("limite", "limita de memorie a procesului ridicata: %s" % "; ".join(schimbate))
			veche = _thread.stack_size(STIVA)
			try:
				if inainte is not None:
					inainte(args)
				rez = original(*args, **kwargs)
			except (RuntimeError, MemoryError):
				_jurnal("refuz", "firul nu porneste nici cu stiva mica")
				raise
			finally:
				_thread.stack_size(veche)
		_jurnal("rezerva", "fir pornit cu stiva mica, dupa un refuz")
		return rez
	porneste._hdsOriginal = original
	return porneste


def _manerNou(args):
	# Python 3.13+: the handle of a refused thread remains "already started" (measured on 3.14); start() takes it from here.
	fabrica = getattr(threading, "_ThreadHandle", None)
	if fabrica is not None and hasattr(args[0], "_os_thread_handle"):
		args[0]._os_thread_handle = fabrica()


def instaleaza():
	"""From mytest.py, before plugins: _thread.start_new_thread and threading.Thread.start."""
	if _originale:
		return
	_originale["start_new_thread"] = _thread.start_new_thread
	_originale["Thread.start"] = threading.Thread.start
	_thread.start_new_thread = _cuRezerva(_thread.start_new_thread)
	threading.Thread.start = _cuRezerva(threading.Thread.start, _manerNou)
