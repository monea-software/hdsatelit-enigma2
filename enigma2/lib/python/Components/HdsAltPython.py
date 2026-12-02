# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAltPython.py: imaginea nu incarca in enigma2 un modul .so (sau o biblioteca) legat de alt Python decat al ei.
#
# Un modul de extensie facut pentru alt Python (de pilda 3.7) cere in antetul ELF (DT_NEEDED) libpython3.7m.so.1.0.
# Daca biblioteca aceea exista pe receptor, dlopen o incarca langa libpython3.14 al imaginii: cele doua interpretoare
# isi impart numele functiilor, iar interfata cade mai tarziu, cu semnalul 11 in libpython3.7m (raportul 919342,
# SF8008, 0.7.0: sase porniri in opt minute). Fara biblioteca, dlopen da numai ImportError.
#
# Paza (pazeste(), chemata o data de Components/PluginComponent.py, inainte de citirea pluginurilor):
#   - importlib: ExtensionFileLoader.create_module citeste intai antetul ELF al fisierului; un modul legat de alt
#     libpython (direct, sau printr-o biblioteca din dosarul lui ori din RPATH/RUNPATH) da AltPython (un ImportError),
#     fara dlopen. Pluginul primeste eroarea ca pe orice import cazut: incarcatorul il trece in lista celor care nu se
#     pot deschide, iar o eroare la folosire merge la Components/HdsPluginExtern (mesajul pe ecran si raportul);
#   - ctypes: dlopen-ul din _ctypes (deci CDLL, cdll.LoadLibrary) refuza, cu OSError, o biblioteca libpythonX.Y a altui
#     Python si un fisier (cale cu /) legat de una;
#   - Cython: un modul facut de Cython pentru alt Python nu cere libpython in antet (ia functiile din programul care il
#     incarca), deci antetul nu-l arata. La incarcare Cython compara versiunea cu care a fost facut cu cea de acum si,
#     cand difera, da numai un avertisment (RuntimeWarning "compile time Python version 3.13 of module ... does not match
#     runtime version 3.14"), apoi merge mai departe cu structurile celuilalt Python si poate cadea cu semnalul 11
#     (Satelliweb Live Feeds 3.0, facut pentru 3.13: toate cele sase module cad la import pe 3.14). Paza face din acest
#     avertisment o eroare (primul filtru din warnings, numai pentru textul lui Cython), deci modulul se opreste chiar
#     la verificare, inainte de orice altceva, iar eroarea devine AltPython, ca mai sus.
# Un fisier care nu se poate citi, sau care nu e ELF, trece ca inainte: ce nu se stie nu opreste niciodata nimic.
# Antetul se citeste in Python (program headers, segmentul dinamic, tabela de nume), cateva citiri mici pe fisier;
# rezultatul se tine minte dupa cale, marime si ora.
# Modulul nu importa nimic din enigma2 (probele de pe PC il folosesc direct).

import os
import re
import struct
import sys

ACUM = tuple(sys.version_info[:2])

# libpython3.7m.so.1.0, libpython3.14.so.1.0, libpython2.7.so.1.0 (nu libpython3.so, ABI-ul stabil)
_LIBPY = re.compile(r"^libpython(\d{1,2})\.(\d{1,3})[a-z]*\.so(?:\.[0-9.]+)?$")
# bibliotecile C si C++ ale sistemului: nu se cauta langa modul (cate un stat mai putin pe fiecare)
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
_pazit = [False]


class AltPython(ImportError):
	"""Modulul (sau biblioteca) e legat de alt Python decat al imaginii; nu s-a incarcat. hdsAltPython: "3.7"."""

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
	"""(major, minor) pentru numele unei biblioteci libpythonX.Y, altfel None"""
	m = _LIBPY.match(os.path.basename(nume or ""))
	return (int(m.group(1)), int(m.group(2))) if m else None


def _strain(nume):
	v = versiuneLib(nume)
	return textVersiune(v) if v is not None and v != ACUM else None


# ------------------------------------------------------------------ antetul ELF

def legaturiDinFisier(f):
	"""{"needed": [...], "rpath": [...], "soname": ""} din antetul ELF al unui fisier deschis binar (seek/read), sau
	None (nu e ELF, e stricat sau nu are segment dinamic). Nu arunca pentru un fisier oarecare."""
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
		# numai numele cerute, nu toata tabela (la un modul mare are sute de KB)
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


def legaturi(cale):
	"""legaturiDinFisier pentru o cale, cu memoria (cale, marime, ora); None si cand fisierul nu se poate citi."""
	try:
		st = os.stat(cale)
	except (OSError, ValueError, TypeError):
		return None
	cheie = (st.st_size, getattr(st, "st_mtime_ns", st.st_mtime))
	vechi = _cache.get(cale)
	if vechi is not None and vechi[0] == cheie:
		return vechi[1]
	rez = None
	try:
		with open(cale, "rb") as f:
			rez = legaturiDinFisier(f)
	except (OSError, ValueError):
		rez = None
	if len(_cache) >= MAX_CACHE:
		_cache.clear()
	_cache[cale] = (cheie, rez)
	return rez


def altPythonDirect(cale):
	"""Versiunea celuilalt Python ("3.7") pentru care e facut fisierul (e chiar libpythonX.Y sau il cere direct), sau
	None. Fara biblioteci vecine."""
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
	"""(versiune, prin) cand fisierul e legat de alt Python: direct (prin = None) sau printr-o biblioteca din dosarul lui
	ori din RPATH/RUNPATH (prin = calea ei); altfel None."""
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
	"""Versiunea celuilalt Python pentru un fisier ELF dat ca octeti (copia setarilor, un .ipk), sau None."""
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


# ------------------------------------------------------------------ fisiere .pyc fara sursa, facute de alt Python
# 0.7.5 (TJA, 15.11.2026; rapoartele pluginurilor externe 399305 si 796072, SF8008 0.7.4 si 0.7.5): un plugin pus numai
# ca .pyc (fara .py langa), compilat de alt Python (IPTVPlayer cu .pyc de Python 3.13), cadea la import cu ImportError
# "bad magic number in 'Plugins.Extensions.IPTVPlayer': b'\xf3\r\r\n'", iar lista pluginurilor care nu se deschid arata
# omului textul acesta tehnic. Primii doi octeti ai fisierului (little endian) sunt numarul magic al versiunii care l-a
# compilat; din el iese versiunea, iar eroarea devine AltPython, cu textul care exista deja pe ecran ("facut pentru
# Python 3.13, imaginea are Python 3.14") si cauza alt-python in raport. Numerele: inceputul fiecarei versiuni, din
# Lib/importlib/_bootstrap_external.py (pana la 3.13) si Include/internal/pycore_magic_number.h (3.14: 3600..3627).
_MAGIC_PY3 = ((3000, (3, 0)), (3150, (3, 1)), (3180, (3, 2)), (3190, (3, 3)), (3250, (3, 4)), (3320, (3, 5)),
	(3360, (3, 6)), (3390, (3, 7)), (3400, (3, 8)), (3420, (3, 9)), (3430, (3, 10)), (3450, (3, 11)), (3500, (3, 12)),
	(3550, (3, 13)), (3600, (3, 14)), (3650, (3, 15)))
_MAGIC_PY3_SFARSIT = 3700        # dupa 3.15 nu se stie: nimic schimbat
_MAGIC_PY27 = (62171, 62211)     # Python 2.7 (de la 2.7a0 la 2.7 final)
_BAD_MAGIC = "bad magic number in "


def versiuneMagic(numar):
	"""(major, minor) pentru numarul magic al unui .pyc (primii doi octeti, little endian), sau None cand nu se stie"""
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
	"""AltPython pentru ImportError-ul lui Python la un .pyc fara sursa facut de alt Python ("bad magic number in ..."),
	cu calea si numele modulului din exceptie; None pentru orice altceva (alta eroare, fisierul necitit, un numar
	necunoscut sau chiar al versiunii de acum: atunci fisierul e stricat, nu facut de alt Python). Rezultatul se tine
	pe exceptie (fisierul se citeste o singura data)."""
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


# ------------------------------------------------------------------ module .so cu un nume din C-API-ul altui Python
# 0.7.5 (MI6, 15.11.2026; raportul pluginului extern 439857, MultiStalkerPro, SF8008 0.7.5): un modul Cython facut pentru
# Python 3.12 sau mai vechi (plugin.so, fara eticheta cpython-3XX in nume si fara libpython in antet) cade chiar la dlopen,
# inainte de verificarea versiunii lui Cython: ImportError "plugin.so: undefined symbol: _PyThreadState_UncheckedGet".
# Lista pluginurilor care nu se deschid arata omului textul acesta tehnic. Un nume lipsa care e din C-API-ul lui Python
# (incepe cu Py sau _Py) inseamna modul facut pentru alt Python: eroarea devine AltPython, cu versiunea din eticheta
# numelui fisierului (exacta), din tabelul de mai jos ("3.12 sau mai vechi") sau, altfel, "alt Python". Un nume lipsa care
# nu e al lui Python (o biblioteca C lipsa sau de alta versiune) ramane eroarea de pana acum.
# Tabelul: numai nume a caror disparitie e sigura. _PyThreadState_UncheckedGet: functie exportata pana la 3.12, in 3.13
# devenita PyThreadState_GetUnchecked (gh-108867, What's New 3.13, C API); Cython o cheama pentru Python 3.6..3.12
# (__Pyx_PyThreadState_Current), deci modulul e facut pentru 3.12 sau mai vechi.
# _PyUnicode_Ready: declarat si definit in CPython 3.11.0, absent din 3.12.0
# (Include/cpython/unicodeobject.h si Objects/unicodeobject.c, python/cpython).
# PyUnicode_READY, functia publica de compatibilitate din 3.12, este alt simbol.
SIMBOLURI_DISPARUTE = {"_PyThreadState_UncheckedGet": (3, 12), "_PyUnicode_Ready": (3, 11)}
_SIMBOL_LIPSA = re.compile(r"undefined symbol: ((?:_{1,2})?Py[A-Za-z0-9_]*)")
_ETICHETA_SO = re.compile(r"\.cpython-3([0-9]{1,3})[a-z]*(?:-[^/]*)?\.so$")


class AltPythonSimbol(AltPython):
	"""Un modul .so care cere un nume din C-API-ul altui Python. maxim: (3, 12) = facut pentru 3.12 sau mai vechi; None =
	pentru alt Python (versiunea nu se stie). hdsAltPython: "<=3.12" sau "?" (adevarat, ca la AltPython)."""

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
	"""AltPython (sau AltPythonSimbol) pentru ImportError-ul lui dlopen la un modul .so care cere un nume din C-API-ul lui
	Python pe care Python-ul imaginii nu-l are ("undefined symbol: _PyThreadState_UncheckedGet"); None pentru orice
	altceva: alta eroare, un nume care nu e al lui Python, un fisier care nu e .so, eticheta cpython chiar a versiunii de acum
	(atunci nu e vorba de alt Python) sau un nume din tabel care exista totusi in Python-ul de acum."""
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
	"""Exceptia care poarta hdsAltPython (AltPython sau OSError-ul din ctypes): ea insasi sau una din lantul ei
	(__cause__, __context__), cand pluginul a prins-o si a dat alta; un .pyc fara sursa facut de alt Python da AltPython-ul
	lui (altPythonPyc); altfel None."""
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
	"""Versiunea celuilalt Python ("3.7") din exceptie sau din lantul ei, altfel None."""
	e = exceptieDinLant(exc)
	return e.hdsAltPython if e is not None else None


# ------------------------------------------------------------------ paza

def verificaModul(cale, nume=None):
	"""AltPython cand modulul de la cale e legat de alt Python; altfel nimic (si cand nu se stie)."""
	try:
		r = altPython(cale) if cale else None
	except Exception:
		r = None
	if r:
		print("[HdsAltPython] %s nu se incarca: e facut pentru Python %s%s" % (cale, r[0], (" (prin %s)" % r[1]) if r[1] else ""))
		raise AltPython(cale, r[0], nume, r[1])


def _numeDlopen(nume):
	"""(versiune, prin) pentru ce primeste dlopen-ul din ctypes, sau None"""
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
	"""dlopen-ul din _ctypes, cu paza (o singura data)."""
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


# Avertismentul Cython pentru alt Python: Cython 3 ("compile time Python version 3.13 of module 'x' does not match
# runtime version 3.14") si Cython 0.29 ("compiletime version 3.13 of module 'x' does not match runtime version 3.14").
# FILTRU_CYTHON se potriveste de la inceputul textului, fara litere mari sau mici (cum citeste warnings filtrele).
FILTRU_CYTHON = r"compile ?time (?:python )?version \d+\.\d+ of module "
_CYTHON_ALT = re.compile(r"compile ?time (?:Python )?version (\d+)\.(\d+) of module '([^']*)'", re.I)


def _filtruCython():
	"""Avertismentul Cython pentru alt Python devine eroare: filtrul nostru e primul din warnings.filters (un plugin
	care pune simplefilter("ignore") il impinge in jos; se pune din nou inaintea fiecarui modul de extensie). Nu arunca."""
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
	"""AltPython pentru eroarea facuta din avertismentul Cython (modulul e facut pentru alt Python), altfel None."""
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
	"""Pune paza o singura data. True daca e pusa (acum sau inainte)."""
	if _pazit[0]:
		return True
	from importlib import machinery
	L = machinery.ExtensionFileLoader
	creeaza, executa = L.create_module, L.exec_module

	def create_module(self, spec):
		cale, nume = getattr(spec, "origin", None) or getattr(self, "path", None), getattr(spec, "name", None)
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
