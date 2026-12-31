# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAltPython.py: the image does not load in enigma2 a .so module (or library) linked to a different Python than its own.
#
# An extension module made for another Python (e.g., 3.7) requests in the ELF header (DT_NEEDED) libpython3.7m.so.1.0.
# If that library exists on the receiver, dlopen loads it next to the image's libpython3.14: the two interpreters
# share function names, and the interface crashes later, with signal 11 in libpython3.7m (report 919342, SF8008,
# 0.7.0: six boots in eight minutes). Without the library, dlopen only gives ImportError.
#
# Watchdog (pazeste(), called once by Components/PluginComponent.py, before reading plugins):
#   - importlib: ExtensionFileLoader.create_module reads the ELF header of the file first; a module linked to a
#     different libpython (directly, or via a library in its folder or RPATH/RUNPATH) results in AltPython (an
#     ImportError), without dlopen. The plugin receives the error like any failed import: the loader adds it to the
#     list of unopenable files, and a usage error goes to Components/HdsPluginExtern (screen message and report);
#   - ctypes: dlopen from _ctypes (i.e., CDLL, cdll.LoadLibrary) refuses, with OSError, a libpythonX.Y library of another
#     Python and a file (path with /) linked to one;
#   - Cython: a module made by Cython for another Python does not request libpython in the header (it takes functions
#     from the program loading it), so the header does not show it. Upon loading, Cython compares the version it was
#     built with to the current one and, when they differ, gives only a warning (RuntimeWarning "compile time Python
#     version 3.13 of module ... does not match runtime version 3.14"), then proceeds with the other Python's
#     structures and may crash with signal 11 (Satelliweb Live Feeds 3.0, made for 3.13: all six modules crash on import
#     on 3.14). The guard turns this warning into an error (first filter in warnings, only for Cython's text), so the
#     module stops right at the check, before anything else, and the error becomes
# AltPython, as above. A file that cannot be read, or is not ELF, passes as before: what is unknown never stops
# anything. The header is read in Python (program headers, dynamic segment, name table), a few small reads on the
# file; the result is cached by path, size, and
# time. The module imports nothing from enigma2 (PC tests use it directly).

import os
import re
import struct
import sys

ACUM = tuple(sys.version_info[:2])

# libpython3.7m.so.1.0, libpython3.14.so.1.0, libpython2.7.so.1.0 (not libpython3.so, the stable ABI)
_LIBPY = re.compile(r"^libpython(\d{1,2})\.(\d{1,3})[a-z]*\.so(?:\.[0-9.]+)?$")
# system C and C++ libraries: not searched near the module (one less stat for each)
_RUNTIME = re.compile(r"^(?:libc|libm|libpthread|libdl|librt|libutil|libgcc_s|libstdc\+\+|libatomic|ld-linux[\w.-]*)\.so(?:\.|$)")

PT_LOAD, PT_DYNAMIC = 1, 2
DT_NULL, DT_NEEDED, DT_STRTAB, DT_STRSZ, DT_SONAME, DT_RPATH, DT_RUNPATH = 0, 1, 5, 10, 14, 15, 29
MAX_PH = 128
MAX_DYN = 4096
MAX_STR = 2 * 1024 * 1024
MAX_NUME = 4096
MAX_CACHE = 4096
MAX_VECINI = 32

_cache = {}
_scurte = {}      # path: bytes missing at the end (verificaIntreg), read together with _cache
_pazit = [False]


class AltPython(ImportError):
	"""The module (or library) is linked to a different Python than the image's; it was not loaded. hdsAltPython: "3.7"."""

	def __init__(self, cale, versiune, nume=None, prin=None):
		self.hdsAltPython = versiune
		self.prin = prin
		text = "%s: built for Python %s, this image has Python %s; not loaded" % (cale, versiune, textVersiune(ACUM))
		if prin:
			text += " (through %s)" % prin
		ImportError.__init__(self, text, name=nume, path=cale)


def textVersiune(v):
	return "%d.%d" % tuple(v[:2])


def versiuneLib(nume):
	"""(major, minor) for the name of a libpythonX.Y library, otherwise None"""
	m = _LIBPY.match(os.path.basename(nume or ""))
	return (int(m.group(1)), int(m.group(2))) if m else None


def _strain(nume):
	v = versiuneLib(nume)
	return textVersiune(v) if v is not None and v != ACUM else None


# ------------------------------------------------------------------ ELF header

def legaturiDinFisier(f):
	"""{"needed": [...], "rpath": [...], "soname": ""} from the ELF header of a file opened in binary mode (seek/read),
	or None (not ELF, corrupted, or no dynamic segment). Does not raise for an arbitrary file."""
	try:
		return _legaturi(f)
	except (struct.error, ValueError, OverflowError, OSError, IndexError, MemoryError):
		return None


def _citesteLa(f, poz, n):
	f.seek(poz)
	b = f.read(n)
	if len(b) != n:
		raise ValueError("scurt")
	return b


def _legaturi(f):
	f.seek(0)
	cap = f.read(64)
	if cap[:4] != b"\x7fELF" or len(cap) < 52:
		return None
	clasa, ordine = cap[4], cap[5]
	if clasa not in (1, 2) or ordine not in (1, 2) or (clasa == 2 and len(cap) < 64):
		return None
	o = "<" if ordine == 1 else ">"
	if clasa == 1:
		phoff, = struct.unpack(o + "I", cap[28:32])
		phentsize, phnum = struct.unpack(o + "HH", cap[42:46])
		fph, mph = o + "IIIIIIII", 32
	else:
		phoff, = struct.unpack(o + "Q", cap[32:40])
		phentsize, phnum = struct.unpack(o + "HH", cap[54:58])
		fph, mph = o + "IIQQQQQQ", 56
	if not phoff or not phnum or phnum > MAX_PH or phentsize < mph:
		return None
	ph = _citesteLa(f, phoff, phentsize * phnum)
	incarcate, dinamic = [], None
	for i in range(phnum):
		c = struct.unpack(fph, ph[i * phentsize:i * phentsize + mph])
		if clasa == 1:
			tip, offset, vaddr, filesz = c[0], c[1], c[2], c[4]
		else:
			tip, offset, vaddr, filesz = c[0], c[2], c[3], c[5]
		if tip == PT_LOAD:
			incarcate.append((vaddr, filesz, offset))
		elif tip == PT_DYNAMIC and dinamic is None:
			dinamic = (offset, filesz)
	if dinamic is None:
		return None
	marime = 8 if clasa == 1 else 16
	n = min(dinamic[1] // marime, MAX_DYN)
	date = _citesteLa(f, dinamic[0], n * marime)
	fd = o + ("iI" if clasa == 1 else "qQ")
	needed, rpath, soname, strtab, strsz = [], [], [], None, None
	for i in range(n):
		tag, val = struct.unpack(fd, date[i * marime:(i + 1) * marime])
		if tag == DT_NULL:
			break
		if tag == DT_NEEDED:
			needed.append(val)
		elif tag in (DT_RPATH, DT_RUNPATH):
			rpath.append(val)
		elif tag == DT_SONAME:
			soname.append(val)
		elif tag == DT_STRTAB:
			strtab = val
		elif tag == DT_STRSZ:
			strsz = val
	if strtab is None or not strsz:
		return None
	poz = None
	for vaddr, filesz, offset in incarcate:
		if vaddr <= strtab < vaddr + filesz:
			poz = strtab - vaddr + offset
			break
	if poz is None:
		return None
	strsz = min(strsz, MAX_STR)

	def nume(k):
		# only the required names, not the whole table (a large module has hundreds of KB)
		if k >= strsz:
			raise ValueError("nume")
		f.seek(poz + k)
		b = f.read(min(MAX_NUME, strsz - k))
		sfarsit = b.find(b"\0")
		return b[:sfarsit if sfarsit >= 0 else len(b)].decode("utf-8", "replace")

	cai = []
	for k in rpath:
		cai.extend(x for x in nume(k).split(":") if x)
	return {"needed": [nume(k) for k in needed], "rpath": cai, "soname": nume(soname[0]) if soname else ""}


def _lipsaLaSfarsit(f, marime):
	"""How many bytes the file lacks for what its own program headers load; 0 when whole, or not an ELF."""
	try:
		f.seek(0)
		cap = f.read(64)
		if cap[:4] != b"\x7fELF" or cap[4] not in (1, 2) or cap[5] not in (1, 2) or len(cap) < (52 if cap[4] == 1 else 64):
			return 0
		o = "<" if cap[5] == 1 else ">"
		phoff, = struct.unpack(o + "I", cap[28:32]) if cap[4] == 1 else struct.unpack(o + "Q", cap[32:40])
		phentsize, phnum = struct.unpack(o + "HH", cap[42:46] if cap[4] == 1 else cap[54:58])
		if not phoff or not 0 < phnum <= MAX_PH:
			return 0
		f.seek(phoff)
		ph, sfarsit = f.read(phentsize * phnum), phoff + phentsize * phnum
		for i in range(len(ph) // phentsize):
			b = ph[i * phentsize:(i + 1) * phentsize]
			if struct.unpack(o + "I", b[:4])[0] == PT_LOAD:
				offset, filesz = struct.unpack(o + "I8xI", b[4:20]) if cap[4] == 1 else struct.unpack(o + "Q16xQ", b[8:40])
				sfarsit = max(sfarsit, offset + filesz)
		return max(0, sfarsit - marime)
	except (struct.error, ValueError, OverflowError, OSError, IndexError, MemoryError, ZeroDivisionError):
		return 0


_proces = _isa = None
_incompatibile = {}


def _procesor(f):
	"""Use the process ABI, including when a 32 bit process runs on a 64 bit kernel."""
	global _proces, _isa
	f.seek(0)
	h = f.read(64)
	if len(h) < 52 or h[:4] != b"\x7fELF" or h[4] not in (1, 2) or h[5] not in (1, 2):
		return
	if _proces is None:
		try:
			with open("/proc/self/exe", "rb") as exe:
				_proces = exe.read(64)
		except OSError:
			_proces = b""
	if len(_proces) < 52 or _proces[:4] != b"\x7fELF":
		return
	if h[4:6] != _proces[4:6] or h[18:20] != _proces[18:20]:
		return "ELF class, byte order or machine"
	order = "little" if h[5] == 1 else "big"
	machine = int.from_bytes(h[18:20], order)
	flags = 36 if h[4] == 1 else 48
	mode = int.from_bytes(h[flags:flags + 4], order)
	host = int.from_bytes(_proces[flags:flags + 4], order)
	if machine == 40 and (mode & 0x600, host & 0x600) in ((0x200, 0x400), (0x400, 0x200)):
		return "ARM float ABI"
	if machine != 8:
		return
	if _isa is None:
		_isa = ""
		try:
			with open("/proc/cpuinfo", encoding="ascii", errors="replace") as cpu:
				for line in cpu:
					if line.partition(":")[0].strip().lower() == "isa":
						_isa = line.partition(":")[2].lower()
						break
		except OSError:
			pass
	# Release 6 is not backwards compatible. r3/r5 may share the r2 e_flags value.
	arch = {5: (32, 1), 6: (64, 1), 7: (32, 2), 8: (64, 2), 9: (32, 6), 10: (64, 6)}.get(mode >> 28)
	available = [(int(w), int(r)) for w, r in re.findall(r"\bmips(32|64)r([12356])\b", _isa)]
	# the level of the running process is good by definition, whatever an old kernel lists
	if arch and mode >> 28 != host >> 28 and available and not any(w >= arch[0] and r >= arch[1] and (r == 6) == (arch[1] == 6) for w, r in available):
		return "MIPS%dr%d" % arch
	if (mode ^ host) & 0x20:
		return "MIPS O32/N32 ABI"


def verificaIntreg(cale, nume=None):
	"""CAD2412A: an ImportError for a module cut short on the disk (a download or a memory that ended before the file). dlopen maps the missing
	end and the first touch is signal 7: ustym4kpro, 20.12.2026, five starts in a row down to safe mode. Whole or unknown: nothing."""
	legaturi(cale)
	motiv = _incompatibile.get(cale)
	if motiv:
		raise ImportError("%s: %s" % (cale, motiv), name=nume, path=cale)
	lipsa = _scurte.get(cale)
	if lipsa:
		print("[HdsAltPython] %s nu se incarca: ii lipsesc %d octeti de la sfarsit" % (cale, lipsa))
		raise ImportError("%s: fisier taiat, lipsesc %d octeti" % (cale, lipsa), name=nume, path=cale)


def legaturi(cale):
	"""legaturiDinFisier for a path, with memory (path, size, time); None also when the file cannot be read."""
	try:
		st = os.stat(cale)
	except (OSError, ValueError, TypeError):
		return None
	cheie = (st.st_size, getattr(st, "st_mtime_ns", st.st_mtime), st.st_ino, st.st_ctime_ns)
	vechi = _cache.get(cale)
	if vechi is not None and vechi[0] == cheie:
		return vechi[1]
	if len(_cache) >= MAX_CACHE:
		_cache.clear()
		_scurte.clear()
		_incompatibile.clear()
	_scurte.pop(cale, None)
	_incompatibile.pop(cale, None)
	try:
		with open(cale, "rb") as f:
			_incompatibile[cale] = _procesor(f)
			f.seek(0)
			rez = legaturiDinFisier(f)
			_scurte[cale] = _lipsaLaSfarsit(f, st.st_size)
	except (OSError, ValueError):
		return None
	_cache[cale] = (cheie, rez)
	return rez


def altPythonDirect(cale):
	"""The version of the other Python ("3.7") for which the file is made (it is libpythonX.Y itself or requests it directly), or
	None. No neighboring libraries."""
	v = _strain(cale)
	if v:
		return v
	l = legaturi(cale)
	if not l:
		return None
	for n in l["needed"]:
		v = _strain(n)
		if v:
			return v
	return None


def altPython(cale):
	"""(version, via) when the file is linked to another Python: directly (via = None) or via a library in its folder
	or RPATH/RUNPATH (via = its path); otherwise None."""
	v = _strain(cale)
	if v:
		return v, None
	l = legaturi(cale)
	if not l:
		return None
	for n in l["needed"]:
		v = _strain(n)
		if v:
			return v, None
	dosar = os.path.dirname(os.path.abspath(cale))
	dosare = [dosar] + [r.replace("$ORIGIN", dosar).replace("${ORIGIN}", dosar) for r in l["rpath"]]
	vazute = 0
	for n in l["needed"]:
		if "/" in n or _RUNTIME.match(n):
			continue
		for d in dosare:
			c = os.path.join(d, n)
			if not os.path.isfile(c):
				continue
			vazute += 1
			v = altPythonDirect(c)
			if v:
				return v, c
			break
		if vazute >= MAX_VECINI:
			break
	return None


def altPythonOcteti(date):
	"""The version of the other Python for an ELF file given as bytes (settings copy, an .ipk), or None."""
	import io
	l = legaturiDinFisier(io.BytesIO(date))
	if not l:
		return None
	for n in l["needed"]:
		v = _strain(n)
		if v:
			return v
	return _strain(l["soname"]) if l["soname"] else None


def eElf(date):
	return date[:4] == b"\x7fELF"


# ------------------------------------------------------------------ .pyc files without source, made by other Python
# 0.7.5 (TJA, 15.11.2026; external plugin reports 399305 and 796072, SF8008 0.7.4 and 0.7.5): a plugin placed only as .pyc
# (no .py nearby), compiled by another Python (IPTVPlayer with Python 3.13 .pyc), crashed on import with ImportError "bad
# magic number in 'Plugins.Extensions.IPTVPlayer': b'\xf3\r\r\n'", and the list of plugins that do not open shows the user
# this technical text. The first two bytes of the file (little endian) are the magic number of the version that compiled
# it; from it, the version is derived, and the error becomes AltPython, with the text already existing on screen ("made
# for Python 3.13, image has Python 3.14") and the alt-python cause in the report. Numbers: start of each version, from
# Lib/importlib/_bootstrap_external.py (up to 3.13) and Include/internal/pycore_magic_number.h (3.14: 3600..3627).
_MAGIC_PY3 = ((3000, (3, 0)), (3150, (3, 1)), (3180, (3, 2)), (3190, (3, 3)), (3250, (3, 4)), (3320, (3, 5)),
	(3360, (3, 6)), (3390, (3, 7)), (3400, (3, 8)), (3420, (3, 9)), (3430, (3, 10)), (3450, (3, 11)), (3500, (3, 12)),
	(3550, (3, 13)), (3600, (3, 14)), (3650, (3, 15)))
_MAGIC_PY3_SFARSIT = 3700        # after 3.15 unknown: nothing changed
_MAGIC_PY27 = (62171, 62211)     # Python 2.7 (from 2.7a0 to 2.7 final)
_BAD_MAGIC = "bad magic number in "


def versiuneMagic(numar):
	"""(major, minor) for the magic number of a .pyc (first two bytes, little endian), or None when unknown"""
	if _MAGIC_PY27[0] <= numar <= _MAGIC_PY27[1]:
		return (2, 7)
	if not _MAGIC_PY3[0][0] <= numar < _MAGIC_PY3_SFARSIT:
		return None
	v = None
	for inceput, versiune in _MAGIC_PY3:
		if numar < inceput:
			break
		v = versiune
	return v


def altPythonPyc(exc):
	"""AltPython for Python's ImportError on a .pyc without source made by another Python ("bad magic number in ..."),
	with the path and module name from the exception; None for anything else (other error, unreadable file, unknown
	number, or even the current version's: then the file is corrupted, not made by another Python). The result is
	cached on the exception (file is read only once)."""
	if not isinstance(exc, ImportError) or not str(exc).startswith(_BAD_MAGIC):
		return None
	gata = getattr(exc, "hdsAltPythonPyc", None)
	if gata is not None:
		return gata or None
	alt = None
	cale = getattr(exc, "path", None)
	try:
		with open(cale, "rb") as f:
			cap = f.read(4)
		v = versiuneMagic(int.from_bytes(cap[:2], "little")) if len(cap) == 4 and cap[2:4] == b"\r\n" else None
	except Exception:
		v = None
	if v is not None and v != ACUM:
		print("[HdsAltPython] %s nu se incarca: e compilat de Python %s" % (cale, textVersiune(v)))
		alt = AltPython(cale, textVersiune(v), getattr(exc, "name", None))
	try:
		exc.hdsAltPythonPyc = alt or False
	except Exception:
		pass
	return alt


# ------------------------------------------------------------------ .so modules with a name from another Python C-API
# 0.7.5 (MI6, 15.11.2026; external plugin report 439857, MultiStalkerPro, SF8008 0.7.5): a Cython module made for Python
# 3.12 or older (plugin.so, without cpython-3XX tag in name and without libpython in header) crashes at dlopen, before
# Cython version check: ImportError "plugin.so: undefined symbol: _PyThreadState_UncheckedGet". The list of plugins
# that do not open shows the user this technical text. A missing name that is from Python's C-API (starts with Py or
# _Py) means the module was made for another Python: the error becomes AltPython, with the version from the filename
# tag (exact), from the table below ("3.12 or older") or, otherwise, "other Python". A missing name that is not Python's
# (a missing C library or different version) remains the previous error. Table: only names
# whose disappearance is certain. _PyThreadState_UncheckedGet: function exported until 3.12, in 3.13 became
# PyThreadState_GetUnchecked (gh-108867, What's New 3.13, C API); Cython calls it for Python 3.6..3.12
# (__Pyx_PyThreadState_Current), so the module is made for 3.12 or older.
# _PyUnicode_Ready: declared and defined in CPython 3.11.0, absent from 3.12.0
# (Include/cpython/unicodeobject.h and Objects/unicodeobject.c, python/cpython).
# PyUnicode_READY, the public compatibility function from 3.12, is a different symbol.
SIMBOLURI_DISPARUTE = {"_PyThreadState_UncheckedGet": (3, 12), "_PyUnicode_Ready": (3, 11)}
_SIMBOL_LIPSA = re.compile(r"undefined symbol: ((?:_{1,2})?Py[A-Za-z0-9_]*)")
_ETICHETA_SO = re.compile(r"\.cpython-3([0-9]{1,3})[a-z]*(?:-[^/]*)?\.so$")


def maximPythonPlugin(date):
	"""Inspect plugin.so without loading it. Only strong, undefined API symbols count."""
	if len(date) < 64 or date[:4] != b'\x7fELF' or date[4] not in (1, 2) or date[5] not in (1, 2):
		return None
	if b'PyInit_plugin\0' not in date or not any(k.encode('ascii') + b'\0' in date for k in SIMBOLURI_DISPARUTE):
		return None
	mic = date[4] == 1
	ordine = '<' if date[5] == 1 else '>'
	if struct.unpack_from(ordine + 'H', date, 16)[0] != 3:  # ET_DYN
		return None
	sect = struct.Struct(ordine + ('10I' if mic else 'IIQQQQIIQQ'))
	sym = struct.Struct(ordine + ('IIIBBH' if mic else 'IBBHQQ'))
	start, = struct.unpack_from(ordine + ('I' if mic else 'Q'), date, 32 if mic else 40)
	pas, numar = struct.unpack_from(ordine + 'HH', date, 46 if mic else 58)
	if pas != sect.size or numar > 4096 or start + pas * numar > len(date):
		return None
	for i in range(numar):
		h = sect.unpack_from(date, start + i * pas)
		if h[1] != 11:  # SHT_DYNSYM
			continue
		offset, size, link = h[4:7]
		if link >= numar or h[9] != sym.size or offset + size > len(date) or size % sym.size or size > 65536 * sym.size:
			return None
		tab = sect.unpack_from(date, start + link * pas)
		base, length = tab[4:6]
		if tab[1] != 3 or not length or base + length > len(date) or date[base + length - 1]:  # SHT_STRTAB
			return None
		init, maxim = False, None
		for pos in range(offset, offset + size, sym.size):
			s = sym.unpack_from(date, pos)
			info, index = (s[3], s[5]) if mic else (s[1], s[3])
			if info >> 4 != 1 or s[0] >= length:  # STB_GLOBAL
				continue
			at = base + s[0]
			end = date.find(b'\0', at, min(base + length, at + 64))
			if end < 0:
				continue
			nume = date[at:end]
			if index:
				if nume == b'PyInit_plugin':
					init = True
			else:
				v = SIMBOLURI_DISPARUTE.get(nume.decode('ascii', 'replace'))
				if v and (maxim is None or v < maxim):
					maxim = v
		return maxim if init else None
	return None


class AltPythonSimbol(AltPython):
	"""A .so module that requests a name from another Python's C-API. max: (3, 12) = made for 3.12 or older; None
	= for another Python (version unknown). hdsAltPython: "<=3.12" or "?" (true, like AltPython)."""

	def __init__(self, cale, simbol, maxim=None, nume=None):
		self.hdsAltPython = ("<=" + textVersiune(maxim)) if maxim else "?"
		self.prin = None
		self.simbol = simbol
		self.maxim = maxim
		if maxim:
			text = "%s: built for Python %s or older, this image has Python %s; not loaded (undefined symbol %s)" % (
				cale, textVersiune(maxim), textVersiune(ACUM), simbol)
		else:
			text = "%s: built for another Python, this image has Python %s; not loaded (undefined symbol %s)" % (
				cale, textVersiune(ACUM), simbol)
		ImportError.__init__(self, text, name=nume, path=cale)


def altPythonSimbol(exc):
	"""AltPython (or AltPythonSimbol) for the dlopen ImportError of a .so module that requests a name from Python's C-API
	that the image's Python does not have ("undefined symbol: _PyThreadState_UncheckedGet"); None for anything else:
	another error, a name that is not Python's, a file that is not .so, the cpython label of the current version itself (then
	it's not about another Python), or a name from the table that exists in the current Python anyway."""
	if not isinstance(exc, ImportError) or isinstance(exc, AltPython):
		return None
	gata = getattr(exc, "hdsAltPythonSimbol", None)
	if gata is not None:
		return gata or None
	alt = _altPythonSimbol(exc)
	try:
		exc.hdsAltPythonSimbol = alt or False
	except Exception:
		pass
	return alt


def _altPythonSimbol(exc):
	text = str(exc)
	m = _SIMBOL_LIPSA.search(text)
	if not m:
		return None
	simbol = m.group(1)
	cale = getattr(exc, "path", None) or text[:m.start()].rstrip(": ")
	baza = os.path.basename(cale or "")
	if not (baza.endswith(".so") or ".so." in baza):
		return None
	t = _ETICHETA_SO.search(baza)
	if t:
		v = (3, int(t.group(1)))
		if v == ACUM:
			return None
		alt = AltPython(cale, textVersiune(v), getattr(exc, "name", None))
	else:
		maxim = SIMBOLURI_DISPARUTE.get(simbol)
		if maxim is not None and ACUM <= maxim:
			return None
		alt = AltPythonSimbol(cale, simbol, maxim, getattr(exc, "name", None))
	print("[HdsAltPython] %s nu se incarca: cere %s, care nu e in Python %s" % (cale, simbol, textVersiune(ACUM)))
	return alt


def exceptieDinLant(exc):
	"""The exception carrying hdsAltPython (AltPython or the OSError from ctypes): itself or one in its chain (__cause__,
	__context__), when the plugin caught it and raised another; a .pyc without source made by another Python gives its AltPython
	(altPythonPyc); otherwise None."""
	vazute = 0
	while exc is not None and vazute < 16:
		if getattr(exc, "hdsAltPython", None):
			return exc
		alt = altPythonPyc(exc)
		if alt is None:
			alt = altPythonSimbol(exc)
		if alt is not None:
			return alt
		exc = exc.__cause__ or exc.__context__
		vazute += 1
	return None


def versiuneDinExceptie(exc):
	"""The version of the other Python ("3.7") from the exception or its chain, otherwise None."""
	e = exceptieDinLant(exc)
	return e.hdsAltPython if e is not None else None


# ------------------------------------------------------------------ guard

def verificaModul(cale, nume=None):
	"""AltPython when the module at the path is linked to another Python; otherwise nothing (also when unknown)."""
	try:
		r = altPython(cale) if cale else None
	except Exception:
		r = None
	if r:
		print("[HdsAltPython] %s nu se incarca: e facut pentru Python %s%s" % (cale, r[0], (" (prin %s)" % r[1]) if r[1] else ""))
		raise AltPython(cale, r[0], nume, r[1])


def _numeDlopen(nume):
	"""(version, via) for what the ctypes dlopen receives, or None"""
	if nume is None:
		return None
	if isinstance(nume, bytes):
		nume = os.fsdecode(nume)
	if not isinstance(nume, str):
		return None
	v = _strain(nume)
	if v:
		return v, None
	if ("/" in nume or os.sep in nume) and os.path.isfile(nume):
		return altPython(nume)
	return None


def dlopenPazit(dlopen):
	"""dlopen from _ctypes, with guard (only once)."""
	if getattr(dlopen, "hdsPazit", False):
		return dlopen

	def pazit(nume, *a, **k):
		try:
			r = _numeDlopen(nume)
		except Exception:
			r = None
		if r:
			print("[HdsAltPython] ctypes: %s nu se incarca: e facut pentru Python %s" % (nume, r[0]))
			e = OSError("%s: built for Python %s, this image has Python %s; not loaded" % (nume, r[0], textVersiune(ACUM)))
			e.hdsAltPython = r[0]
			raise e
		if isinstance(nume, (str, bytes, os.PathLike)):
			path = os.fsdecode(nume)
			if "/" in path or os.sep in path:
				try:
					verificaIntreg(path)
				except ImportError as exc:
					raise OSError(str(exc)) from exc
		return dlopen(nume, *a, **k)

	pazit.hdsPazit = True
	pazit.__name__ = getattr(dlopen, "__name__", "dlopen")
	pazit.__doc__ = getattr(dlopen, "__doc__", None)
	return pazit


def _pazesteCtypes():
	m = sys.modules.get("_ctypes")
	if m is not None and hasattr(m, "dlopen"):
		m.dlopen = dlopenPazit(m.dlopen)
	c = sys.modules.get("ctypes")
	if c is not None and hasattr(c, "_dlopen"):
		c._dlopen = dlopenPazit(c._dlopen)


# Cython warning for another Python: Cython 3 ("compile time Python version 3.13 of module 'x' does not match
# runtime version 3.14") and Cython 0.29 ("compiletime version 3.13 of module 'x' does not match runtime version
# 3.14"). FILTRU_CYTHON matches from the beginning of the text, case-insensitive (how warnings read filters).
FILTRU_CYTHON = r"compile ?time (?:python )?version \d+\.\d+ of module "
_CYTHON_ALT = re.compile(r"compile ?time (?:Python )?version (\d+)\.(\d+) of module '([^']*)'", re.I)


def _filtruCython():
	"""Cython warning for another Python becomes an error: our filter is the first in warnings.filters (a plugin
	that sets simplefilter("ignore") pushes it down; it is set again before each extension module). Does not raise."""
	try:
		import warnings
		f = warnings.filters
		if f:
			a, m, c = f[0][0], f[0][1], f[0][2]
			if a == "error" and c is RuntimeWarning and getattr(m, "pattern", m) == FILTRU_CYTHON:
				return
		warnings.filterwarnings("error", message=FILTRU_CYTHON, category=RuntimeWarning)
	except Exception:
		pass


def altPythonCython(exc, cale=None, nume=None):
	"""AltPython for the error created from the Cython warning (module is made for another Python), otherwise None."""
	if not isinstance(exc, RuntimeWarning):
		return None
	m = _CYTHON_ALT.search(str(exc))
	if m is None:
		return None
	v = (int(m.group(1)), int(m.group(2)))
	if v == ACUM:
		return None
	print("[HdsAltPython] %s nu se incarca: modulul Cython %s e facut pentru Python %s" % (cale, m.group(3), textVersiune(v)))
	return AltPython(cale or m.group(3), textVersiune(v), nume)


def pazeste():
	"""Sets the guard once. True if set (now or before)."""
	if _pazit[0]:
		return True
	from importlib import machinery
	L = machinery.ExtensionFileLoader
	creeaza, executa = L.create_module, L.exec_module

	def create_module(self, spec):
		cale, nume = getattr(spec, "origin", None) or getattr(self, "path", None), getattr(spec, "name", None)
		if cale:
			verificaIntreg(cale, nume)
		verificaModul(cale, nume)
		_filtruCython()
		try:
			try:
				return creeaza(self, spec)
			except ImportError as exc:
				if not cale or not any("/Plugins/" + c + "/" in str(cale).replace("\\", "/") for c in ("Extensions", "SystemPlugins")) \
						or ("undefined symbol: swr_" not in str(exc) and "cannot open shared object file:" not in str(exc)):
					raise
				from Components.HdsFfmpegCompat import completeaza as completeazaPrivat
				from Components.HdsBiblioteciMedia import completeaza
				if not completeazaPrivat(cale, exc) and not completeaza(cale, exc):
					raise
				return creeaza(self, spec)
		except RuntimeWarning as e:
			alt = altPythonCython(e, cale, nume)
			if alt is None:
				raise
			raise alt from e

	def exec_module(self, module):
		_filtruCython()
		try:
			executa(self, module)
		except RuntimeWarning as e:
			alt = altPythonCython(e, getattr(self, "path", None), getattr(module, "__name__", None))
			if alt is None:
				raise
			raise alt from e
		if getattr(module, "__name__", "") == "_ctypes":
			_pazesteCtypes()

	create_module.hdsPazit = True
	L.create_module = create_module
	L.exec_module = exec_module
	_pazesteCtypes()
	_pazit[0] = True
	return True
