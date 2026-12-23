# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Translator of plugins written in Python 2 (0.7.4, Eduard 12.11.2026 04:51): an external plugin that does not load only
because it is written in Python 2 (print without parentheses, except X, e, 0777, ur'', <>, `x`, has_key, iteritems, xrange,
unicode, urllib2, cPickle, StringIO, implicit relative imports, tabs mixed with spaces ...) is translated to Python 3 at load
time, once, then loaded again, without restarting the interface.

When: Components/PluginComponent.py, at the import of a crashed plugin (try()). Signs (semnPython2): a syntax error in a
plugin file, an import of a neighbor module from the same plugin without a dot (implicit relative import), an import of a
module that exists only in Python 2 (HdsPython2.MODULE_PY2), an old name not found (unicode, xrange ...). Image plugins are
never touched (HdsPluginExtern.PLUGINURI_IMAGINE).

How:
  - engine: fissix (continuation of lib2to3, removed from Python 3.13; PSF license), with the usual 2to3 fixers, without the
    optional ones (idioms, buffer, set_literal, ws_comma), plus two of our own: Python 2 division (a / b between integers = integer
    division; hds_py2_div, only without `from __future__ import division`) and `from .__init__ import` -> `from . import`. The engine
    is not in the image (small image): it is the python3-fissix package from our feed; when missing, the import fails with
    ModuleNotFoundError('fissix'), and Components/HdsModuleLipsa.py brings it itself and re-reads the list (usual plan);
  - before the engine: tabs mixed with spaces at the beginning of lines written only with spaces according to the Python
    2 rule (a tab leads to the next multiple of 8), outside multiline strings (same meaning; Python 3 refuses the mix);
  - a file that already compiles in Python 3 is translated with grammar without the print statement (print(a, b) remains a call);
  - names that the translation does not fix (cmp, file, coerce, division) come from Components/HdsPython2Compat.py, through a single
    line put only in translated files that use them; the Python of other plugins remains untouched;
  - all or nothing: if a file cannot be translated or does not compile after translation, nothing is written; a file that
    cannot be imported as a module (plugin~.py, editor copy) and is not translated remains as is (CM3, importable);
  - the original remains next to the translation (<name>.py2); the translation is remembered by the SHA-256 sum of the files (STATE): an
    already translated file is not translated a second time; a plugin update (opkg writes the original again) is translated again;
  - in log: "translated from Python 2: <plugin>"; if the plugin still crashes after translation, the usual report of external plugins
    (Components/HdsPluginExtern.py), and the list of plugins that don't open says "Translated from Python 2; ...".
What is not translated (human message, no crash): plugin only with compiled files (.pyo/.pyc of Python 2, no source), native modules
made for Python 2 (already stopped by Components/HdsAltPython.py), source that cannot be read even as Python 2. A native
module (.so) found, but which doesn't load (other Python, missing name at dlopen) is not a sign of Python 2 (nativNeincarcat).

Does not import anything from enigma (tests on PC). ROOT puts a folder in front of the STATE path, only for tests. Does not throw from try()."""
import ast
import hashlib
import io
import json
import keyword
import os
import re
import stat
import sys
import threading
import time
try:
	import _thread as _fire_joase
except ImportError:  # pragma: no cover
	import thread as _fire_joase

# increases when translation changes. A plugin translated with an older version that crashes at import is translated again from
# originals (try, traduceDosar). 2 (0.7.5, report 781623, Styles plugin): a folder without __init__ is no longer a neighbor module
# (`from skin import loadSkin` remains the interface import); plugin.py, __init__.py and `#!` files imported by neighbors are 3
# modules: tokenization on expanded copy, without losing tabs from multiline strings.
VERSIUNE = 3
RADACINA = ""
STARE = "/var/lib/hds-python2/traduse.json"
MOTOR = "fissix"
SUFIX_ORIGINAL = ".py2"
PRELUDIU = "from Components.HdsPython2Compat import *  # HDSatelit: tradus din Python 2"
MAX_FISIERE = 400                 # a plugin with multiple .py files is not translated (time on receiver)
MAX_OCTETI = 2 * 1024 * 1024      # a larger .py file is not translated
TIMP_MAXIM = 240.0                # seconds for a plugin (interface watchdog has 5 minutes per plugin, Components/HdsPaznic.py)

# optional 2to3 fixers (change style, not meaning, or can be wrong): not used
_FARA = frozenset(("fix_idioms", "fix_buffer", "fix_set_literal", "ws_comma", "fix_ws_comma"))
# names from Components/HdsPython2Compat.py: the translated file that uses one receives PRELUDE
NUME_COMPAT = frozenset(("cmp", "file", "coerce", "unicode", "basestring", "long", "xrange", "unichr", "raw_input", "reduce",
	"execfile", "reload", "intern", "apply", "buffer", "hds_py2_div", "hds_py2_idiv"))
# old names that, when not found at import (NameError), indicate Python 2 code
_NUME_PY2 = NUME_COMPAT - frozenset(("hds_py2_div", "hds_py2_idiv"))
_ATRIBUTE_PY2 = re.compile(r"has no attribute '(has_key|iteritems|itervalues|iterkeys|letters|lowercase|uppercase|maxint|"
	r"getcwdu|izip|imap|ifilter|izip_longest|im_func|im_self|func_name|func_code|next)'")
_COOKIE = re.compile(br"^[ \t\f]*#.*?coding[:=][ \t]*([-\w.]+)")

# result of a translation (Result.state)
TRADUS = "tradus"                 # files written, plugin loads again
DEJA = "deja"                     # was already translated (nothing to do)
NIMIC = "nimic"                   # nothing to change (not Python 2 code that we know how to translate)
FARA_MOTOR = "fara_motor"         # python3-fissix package missing
NETRADUS = "netradus"             # a file cannot be translated safely (reason: file and line)
COMPILAT = "compilat"             # only files compiled by Python 2, no source
PREA_MARE = "prea_mare"


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsPython2Traducere] %s" % text)


def _c(cale):
	return RADACINA + cale if RADACINA else cale


class Rezultat(object):
	__slots__ = ("stare", "fisiere", "motiv", "secunde", "detalii")

	def __init__(self, stare, fisiere=0, motiv="", secunde=0.0, detalii=None):
		self.stare = stare
		self.fisiere = fisiere            # how many files were written (translated)
		self.motiv = motiv                # technical text (file, line, message)
		self.secunde = secunde
		self.detalii = detalii or []

	def __repr__(self):
		return "Rezultat(%r, fisiere=%r, motiv=%r, secunde=%.2f)" % (self.stare, self.fisiere, self.motiv, self.secunde)


# ---------------------------------------------------------------- state (what was translated)

def _citesteStare():
	try:
		with open(_c(STARE), "r", encoding="utf-8") as f:
			date = json.load(f)
		if isinstance(date, dict) and isinstance(date.get("pluginuri"), dict):
			if not isinstance(date.get("verificate"), dict):
				date["verificate"] = {}
			return date
	except (OSError, ValueError):
		pass
	return {"format": 1, "pluginuri": {}, "verificate": {}}


# HDSatelit 0.7.6 (FRZ): STATE is written also from the source verification thread (_working); writes pass through the lock and each thread
# has its own temporary file (two writes in the same .tmp would have left a mixed JSON, and all state would have been lost)
# PLG 0.7.7: two locks. _stateLock holds the reading, changing and writing of STATE (with fsync on internal memory, hundreds of ms
# when the disk is busy); _lock holds only the process memory (thread queue, signatures, what was translated) and is never held
# during a disk read or write. Previously a single lock: pump (at 2 s on the interface thread), dupaImport and
# _requestVerification were waiting for the progress fsync written by the verification thread at 5 s.
_lacat = threading.RLock()
_lacatStare = threading.RLock()
_surseRecuperate = threading.local()


def _actualizeaza(schimba):
	"""reading, changing, and writing STATUS in a single step under its lock: change(status) -> True when there is something to write"""
	with _lacatStare:
		stare = _citesteStare()
		if schimba(stare):
			_scrieStare(stare)


def _scrieStare(date):
	cale = _c(STARE)
	with _lacatStare:
		_scrieFisierStare(cale, date)


def _scrieFisierStare(cale, date):
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		tmp = "%s.tmp%d" % (cale, threading.get_ident())
		with open(tmp, "w", encoding="utf-8") as f:
			json.dump(date, f, ensure_ascii=False, indent=1, sort_keys=True)
			f.flush()
			os.fsync(f.fileno())
		os.replace(tmp, cale)
	except OSError as exc:
		_jurnal("starea nu s-a scris: %s" % exc)


def _cheie(cale):
	return os.path.normpath(cale).replace("\\", "/")


def _punePlugin(cheie, intrare_noua):
	def schimba(stare):
		stare["pluginuri"][cheie] = intrare_noua
		return True
	_actualizeaza(schimba)


def intrare(cale):
	"""what STATUS knows about the plugin in the path folder (dict) or None"""
	return _citesteStare()["pluginuri"].get(_cheie(cale))


def eTradus(cale):
	"""True if the plugin in the path was translated from Python 2 (for text in the list of plugins that do not open)"""
	e = intrare(cale)
	return bool(e and e.get("stare") == TRADUS)


def _suma(date):
	return hashlib.sha256(date).hexdigest()


# ---------------------------------------------------------------- signs

def _lant(exc):
	vazute = []
	while exc is not None and exc not in vazute and len(vazute) < 8:
		vazute.append(exc)
		exc = exc.__cause__ or exc.__context__
	return vazute


# PY2 0.7.7 (support 751207, GigaBlue UHD Trio 4K 0.7.6, external plugin Wireguard 14.8 only with plugin.so): a native module FOUND, but not
# loaded (dlopen: "plugin.so: undefined symbol: _PyUnicode_Ready"; Components/HdsAltPython.py: "built for Python 3.13") gives an ImportError
# with path = .so file and name = short module name ("plugin"). The name is of a file in the plugin folder, but it is not an
# implicit relative import: the module was found and is made for a different Python, and translating the sources does not fix it. Before:
# Python 2 sign, python3-fissix brought from feed for nothing and "translation" of the plugin (13.4s on the thread that reads the list,
# after opkg the interface thread), then the same error. A NOT FOUND module (no path) remains a sign.
_NATIV_TEXT = re.compile(r"^(\S+?\.(?:so(?:\.[0-9.]+)?|pyd)): ")


def _fisierNativ(cale):
	baza = os.path.basename(cale or "")
	return baza.endswith(".so") or ".so." in baza or baza.endswith(".pyd")


def nativNeincarcat(e):
	"""True when it is the ImportError of a native module (.so) found but not loaded: made for another Python (hdsAltPython), a
	missing name at dlopen, a corrupted file. The path from path or, when the plugin passed only text, from the beginning of the text."""
	if not isinstance(e, ImportError) or isinstance(e, ModuleNotFoundError):
		return False
	if getattr(e, "hdsAltPython", None):
		return True
	cale = getattr(e, "path", None)
	if not cale:
		m = _NATIV_TEXT.match(str(e))
		cale = m.group(1) if m else None
	return _fisierNativ(cale)


def _subDosar(fisier, cale):
	if not fisier:
		return False
	f = os.path.normpath(os.path.abspath(fisier))
	d = os.path.normpath(os.path.abspath(cale))
	return f == d or f.startswith(d + os.sep)


def _moduleVecine(cale, maxim=MAX_FISIERE):
	"""names of modules in the plugin folder (.py files and folders with __init__.py), no matter how deep"""
	nume = set()
	n = 0
	for radacina, dosare, fisiere in os.walk(cale):
		dosare[:] = [d for d in dosare if d != "__pycache__"]
		for f in fisiere:
			if f.endswith(".py") or f.endswith(SUFIX_ORIGINAL):
				nume.add(f.rsplit(".", 1)[0])
				n += 1
			elif f.endswith(".so"):
				# neighboring native module (nume.so, name.cpython-27-arm.so): its import without a dot is still an implicit relative one
				nume.add(f.split(".", 1)[0])
			elif f == "__init__.py":
				nume.add(os.path.basename(radacina))
		if n > maxim:
			break
	return nume


def _clasaLocalaNeimportata(eroare, cale):
	"""Class from a local star import caught by the plugin, lost after import as a global module."""
	nume = getattr(eroare, "name", None)
	if not isinstance(nume, str) or not re.fullmatch(r"[A-Za-z_]\w{0,79}", nume):
		return False
	cadru = eroare.__traceback__
	try:
		for _ in range(64):
			if cadru is None:
				break
			fisier, rand = cadru.tb_frame.f_code.co_filename, cadru.tb_lineno
			if cadru.tb_frame.f_code.co_name == "<module>" and _subDosar(os.path.realpath(fisier), os.path.realpath(cale)):
				try:
					with open(fisier, "rb") as stream:
						date = stream.read(MAX_OCTETI + 1)
					if len(date) > MAX_OCTETI:
						return False
					arbore = ast.parse(_decodeaza(date)[0], fisier)
					if not any(isinstance(n, ast.ClassDef) and n.lineno == rand and
						any(isinstance(b, ast.Name) and b.id == nume for b in n.bases) for n in ast.walk(arbore)):
						return False
					imports = [n for n in ast.walk(arbore) if isinstance(n, ast.ImportFrom) and not n.level and
						n.lineno < rand and any(a.name == "*" for a in n.names) and n.module and re.fullmatch(r"[A-Za-z_]\w*", n.module)]
					for nod in imports[:16]:
						vecin = os.path.realpath(os.path.join(os.path.dirname(fisier), nod.module + ".py"))
						if not _subDosar(vecin, os.path.realpath(cale)):
							continue
						try:
							with open(vecin, "rb") as stream:
								date = stream.read(MAX_OCTETI + 1)
							if len(date) > MAX_OCTETI:
								continue
							sursa = ast.parse(_decodeaza(date)[0], vecin)
							exporturi = [n.value for n in sursa.body if isinstance(n, ast.Assign) and
								any(isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets)]
							if exporturi and (not isinstance(exporturi[-1], (ast.List, ast.Tuple)) or
								nume not in [n.value for n in exporturi[-1].elts if isinstance(n, ast.Constant)]):
								continue
							if any(isinstance(n, ast.ClassDef) and n.name == nume for n in sursa.body) and \
								any(isinstance(n, ast.ImportFrom) and n.level for n in ast.walk(sursa)):
								return True
						except (OSError, SyntaxError, ValueError, UnicodeError, LookupError, RecursionError, MemoryError):
							continue
					return False
				except (OSError, SyntaxError, ValueError, UnicodeError, LookupError, RecursionError, MemoryError):
					return False
			cadru = cadru.tb_next
	finally:
		del cadru
	return False


def semnPython2(exc, cale):
	"""True when the plugin import exception from the path shows Python 2 code (see header)"""
	try:
		from Components.HdsPython2 import MODULE_PY2
	except Exception:
		MODULE_PY2 = frozenset(("urllib2", "urlparse", "cookielib", "httplib", "HTMLParser", "Queue", "ConfigParser", "cPickle",
			"cStringIO", "StringIO", "commands", "__builtin__", "thread", "md5", "sha", "sets", "new", "UserDict"))
	vecine = None
	for e in _lant(exc):
		if isinstance(e, SyntaxError):
			if _subDosar(getattr(e, "filename", None), cale):
				return True
		elif isinstance(e, ImportError):
			if nativNeincarcat(e):
				# PY2 0.7.7: native module found, made for another Python; not a sign (other exceptions in the chain remain)
				continue
			nume = getattr(e, "name", None) or ""
			if not nume and "No module named" in str(e):
				m = re.search(r"No module named '([^']+)'", str(e))
				nume = m.group(1) if m else ""
			if not nume:
				continue
			sus = nume.split(".")[0]
			if sus == "__init__" or sus in MODULE_PY2:
				return True
			if vecine is None:
				vecine = _moduleVecine(cale)
			if sus in vecine and "." not in nume:
				return True
		elif isinstance(e, NameError):
			if _clasaLocalaNeimportata(e, cale):
				return True
			if getattr(e, "name", None) in _NUME_PY2:
				return True
			m = re.search(r"name '(\w+)' is not defined", str(e))
			if m and m.group(1) in _NUME_PY2:
				return True
		elif isinstance(e, AttributeError):
			if _ATRIBUTE_PY2.search(str(e)):
				return True
	return False


# ---------------------------------------------------------------- reading and writing sources

def _decodeaza(date):
	"""(text, encoding for writing, cookie_pastrat). Python 2 was reading bytes; a file without declaration, which is not
	UTF-8, is read as latin-1 (each byte remains the same character) and written back as UTF-8."""
	if date.startswith(b"\xef\xbb\xbf"):
		return date[3:].decode("utf-8", "strict"), "utf-8", True
	codare = None
	for rand in date.split(b"\n", 2)[:2]:
		m = _COOKIE.match(rand)
		if m:
			codare = m.group(1).decode("ascii", "replace")
			break
	if codare:
		try:
			import codecs
			codecs.lookup(codare)
			return date.decode(codare), codare, True
		except (LookupError, UnicodeDecodeError):
			pass
	try:
		return date.decode("utf-8"), "utf-8", bool(codare)
	except UnicodeDecodeError:
		return date.decode("latin-1"), "utf-8", False


def _faraCookieStrain(text, codare_scriere, cookie_pastrat):
	"""if the file declares an encoding that I did not keep (I read latin-1 and we write UTF-8), the declaration is written as utf-8"""
	if cookie_pastrat:
		return text
	randuri = text.split("\n", 2)
	for i in range(min(2, len(randuri))):
		if re.match(r"^[ \t\f]*#.*?coding[:=]", randuri[i]):
			randuri[i] = "# -*- coding: utf-8 -*-"
	return "\n".join(randuri)


def repara_taburi(text, tokenize_mod):
	"""beginning of lines with mixed tabs and spaces, only with spaces, according to Python 2 rule (tab = next
	multiple of 8); lines inside a multi-line string remain untouched. Returns the text (the same object if there
	was nothing to change)."""
	randuri = text.split("\n")
	indentari = [r[:len(r) - len(r.lstrip(" \t"))] for r in randuri]
	are_tab = any("\t" in i for i in indentari)
	are_spatiu = any(" " in i for i, r in zip(indentari, randuri) if r.strip())
	if not (are_tab and are_spatiu):
		return text
	in_sir = set()
	try:
		# The modern C tokenizer already refuses mixed indentation. The copy for
		# tokenization has tabs expanded; we keep only the line NUMBERS, then
		# rewrite the indentation of the original text, never the content of the strings.
		for tok in tokenize_mod.generate_tokens(io.StringIO(text.expandtabs(8)).readline):
			(r1, _c1), (r2, _c2) = tok[2], tok[3]
			if r2 > r1:
				in_sir.update(range(r1 + 1, r2 + 1))   # lines after the first, numbered from 1
	except Exception:
		return text
	noi = []
	for nr, (r, ind) in enumerate(zip(randuri, indentari), 1):
		if ind and "\t" in ind and nr not in in_sir:
			noi.append(ind.expandtabs(8) + r[len(ind):])
		else:
			noi.append(r)
	return "\n".join(noi)


def _parseaza(text, cale):
	import warnings
	with warnings.catch_warnings():
		warnings.simplefilter("ignore")
		return ast.parse(text, cale)


def _compileaza(text, cale):
	"""None if the text compiles in the current Python; otherwise (line, message)"""
	import warnings
	try:
		with warnings.catch_warnings():
			warnings.simplefilter("ignore")
			compile(text, cale, "exec", dont_inherit=True)
		return None
	except SyntaxError as exc:
		return (exc.lineno or 0, exc.msg or str(exc))
	except (ValueError, TypeError) as exc:
		return (0, str(exc))


def _globaleInCorp(corp):
	"""global statements in a function body (and from if/for/while/try/with inside it), excluding functions and classes within it"""
	rez = []
	for nod in corp:
		if isinstance(nod, ast.Global):
			rez.append(nod)
		elif isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
			continue
		else:
			for camp in ("body", "orelse", "finalbody", "handlers"):
				sub = getattr(nod, camp, None)
				if isinstance(sub, list):
					rez.extend(_globaleInCorp([s for s in sub if isinstance(s, ast.AST)]))
	return rez


def _singurPeRand(r, nod):
	"""the node statement is the only one on line r: before only spaces, after only spaces or a comment. CM3 (0.7.8, public
	package IPTVupdater 1.5, report 977353): `global HD ## Warning: Unused global`, as a code checker leaves in old plugins;
	previously the comment stopped the move, and the file was not translated. Columns in ast are in UTF-8 bytes."""
	b = r.encode("utf-8", "surrogateescape")
	inainte, dupa = b[:nod.col_offset], b[nod.end_col_offset:].strip()
	return not inainte.strip() and (not dupa or dupa.startswith(b"#"))


def ridicaGlobal(text, cale):
	"""Python 2 accepted `global x` even after x was used in the function (with a warning): the declaration holds for the entire function.
	Python 3 refuses it. Declarations moved to the beginning of the function body have the same meaning. Only when each global is alone
	on its line; otherwise the text remains unchanged."""
	try:
		arbore = _parseaza(text, cale)
	except SyntaxError:
		return text
	randuri = text.split("\n")
	mutari = []      # (line of the first statement in the body, indentation, name, [lines to delete])
	for nod in ast.walk(arbore):
		if not isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef)) or not nod.body:
			continue
		glob = _globaleInCorp(nod.body)
		if not glob:
			continue
		corp = nod.body
		prim = corp[1] if (len(corp) > 1 and isinstance(corp[0], ast.Expr) and isinstance(corp[0].value, ast.Constant)
			and isinstance(corp[0].value.value, str)) else corp[0]
		if prim in glob and len(glob) == 1:
			continue
		de_sters = []
		for g in glob:
			r = randuri[g.lineno - 1]
			if g.end_lineno != g.lineno or not _singurPeRand(r, g):
				return text
			de_sters.append(g.lineno - 1)
		nume = []
		for g in glob:
			for n in g.names:
				if n not in nume:
					nume.append(n)
		r0 = randuri[prim.lineno - 1]
		mutari.append((prim.lineno - 1, r0[:len(r0) - len(r0.lstrip())], nume, de_sters))
	# at the global module level it does nothing (in Python 2 not even repeated after an assignment); it becomes pass
	for g in _globaleInCorp(arbore.body):
		r = randuri[g.lineno - 1]
		if g.end_lineno != g.lineno or not _singurPeRand(r, g):
			return text
		mutari.append((None, "", [], [g.lineno - 1]))
	if not mutari:
		return text
	sterse = set(i for m in mutari for i in m[3])
	inserate = dict((m[0], m[1] + "global " + ", ".join(m[2])) for m in mutari if m[0] is not None)
	noi = []
	for i, r in enumerate(randuri):
		if i in inserate:
			noi.append(inserate[i])
		if i in sterse:
			# the line remains (empty, with indentation), so that line numbers do not change and a block does not remain empty
			noi.append(r[:len(r) - len(r.lstrip())] + "pass")
			continue
		noi.append(r)
	return "\n".join(noi)


class _NumeFolosite(ast.NodeVisitor):
	def __init__(self):
		self.citite = set()
		self.definite = set()

	def visit_Name(self, nod):
		if isinstance(nod.ctx, ast.Load):
			self.citite.add(nod.id)
		else:
			self.definite.add(nod.id)

	def visit_FunctionDef(self, nod):
		self.definite.add(nod.name)
		self.generic_visit(nod)

	visit_AsyncFunctionDef = visit_FunctionDef

	def visit_ClassDef(self, nod):
		self.definite.add(nod.name)
		self.generic_visit(nod)

	def visit_Import(self, nod):
		for a in nod.names:
			self.definite.add((a.asname or a.name).split(".")[0])

	def visit_ImportFrom(self, nod):
		for a in nod.names:
			self.definite.add(a.asname or a.name)


# HDSatelit 0.7.6 (NB2, plugin report 266302, NeoBoot v10 on Vu+ Solo 4K 0.7.5): files/devices.py has at the module level
# `if not fileExists('/usr/lib/python2.7'): open = file`. Syntax is Python 3, no old imports, and the file is imported only at the
# disk label (goSetDiskLabel, from a screen callback): neither the list reading nor the source verification saw it, so the interface
# crashed with NameError "name 'file' is not defined". Now an old name read and undefined anywhere in the file is a sign of
# Python 2 (semneStatice, _ePython2), and the translation puts the PRELUDE line (name from HdsPython2Compat) in the
# file. Cheap filter before analysis: whole name, not attribute (.file), not string ('file'), followed by ( ) , : ] } or
# end of line (no `file=` from print(..., file=...), no `file.` and no word from phrases).
_NUME_CANDIDAT = re.compile(br"(?<![\w.'\"])(?:" + b"|".join(n.encode("ascii") for n in sorted(_NUME_PY2)) +
	br")\b(?=[ \t]*(?:[(),:\]}]|\r?$))", re.M)
# a `from X import *` from these packages can bring even the old name (six.moves.xrange, past.builtins.unicode), same for PRELUDE;
# `from Components.config import *` and other interface modules do not bring old names
_STEA_COMPAT = frozenset(("six", "past", "future", "builtins", "__builtin__"))
_MODUL_COMPAT = "Components.HdsPython2Compat"


# PLG 0.7.7 (GT IPTV Player Pro 1.9.4 from our external feed): youtube_vendor/compat.py has, like youtube-dl, `if
# version_info[0] == 2:` with unicode, basestring, long and unichr, and the `else:` branch for Python 3. With the NB2 rule above
# semneStatice it gave "Python 2 name basestring" and a Python 3 plugin that works was translated in the background (compat.py rewritten,
# minutes of analysis on the receiver with the Python lock held, then list read again and plugin imported again on the interface thread).
# Now: a branch of a test on its Python version that in Python 3 never runs is not researched (neither names read, nor those defined
# there), and a name read on the spot in the body of a try that catches NameError does not give NameError. A test that is not on version
# (NeoBoot: `if not fileExists('/usr/lib/python2.7'):`) is researched in both branches, as before.
_NUME_TEST = {"PY2": False, "PY3": True, "IS_PY2": False, "IS_PY3": True, "PY3K": True, "IS_PY3K": True, "PYTHON2": False,
	"PYTHON3": True, "PYTHON_2": False, "PYTHON_3": True, "isPY2": False, "isPY3": True}
# ACZ1512A (15.12.2026): ArchivCZSK writes the test in lowercase (py3compat.py: is_py3 = True; contentprovider.py:
# `if is_py3: importlib.reload(m) else: reload(m)`). The name was not in the table, the `else:` branch was investigated,
# "reload" came out as a Python 2 sign, and the image translated in the background a working Python 3 plugin (15 files, with
# its add-ons) and imported it again with it running: second ArchivCZSK class, empty ("Missing dependency: tools.archivczsk"
# at any add-on) and add-on integrity check failed ("Integrity check ... failed", reinstall with interface restart). Now
# the name is searched without case sensitivity (is_py3, py3, isPy3, IS_PY3...).
_NUME_TEST_MIC = dict((k.lower(), v) for k, v in _NUME_TEST.items())
_NUME_TEST_MIC.update({"is_python2": False, "is_python3": True, "py_2": False, "py_3": True})


def _testNume(nume):
	"""True / False for a version test name (PY3, is_py3, IS_PY2...), None for any other name"""
	if nume in _NUME_TEST:
		return _NUME_TEST[nume]
	return _NUME_TEST_MIC.get(nume.lower())
_VERSIUNE_ACUM = tuple(sys.version_info[:3])
_COMPARATII = {ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b, ast.Lt: lambda a, b: a < b,
	ast.LtE: lambda a, b: a <= b, ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a >= b}


def _valoareVersiune(nod):
	"""sys.version_info / version_info (tuple), [0], [:2], .major, .minor in the current Python; otherwise None"""
	if isinstance(nod, ast.Name) and nod.id == "version_info":
		return _VERSIUNE_ACUM
	if isinstance(nod, ast.Attribute):
		if nod.attr == "version_info" and isinstance(nod.value, ast.Name) and nod.value.id == "sys":
			return _VERSIUNE_ACUM
		if nod.attr in ("major", "minor"):
			v = _valoareVersiune(nod.value)
			if isinstance(v, tuple):
				return v[0] if nod.attr == "major" else v[1]
		return None
	if isinstance(nod, ast.Subscript):
		v = _valoareVersiune(nod.value)
		if not isinstance(v, tuple):
			return None
		s = nod.slice
		if isinstance(s, ast.Constant) and type(s.value) is int and 0 <= s.value < len(v):
			return v[s.value]
		if isinstance(s, ast.Slice) and s.step is None and isinstance(s.upper, ast.Constant) and type(s.upper.value) is int and \
				0 < s.upper.value <= len(v) and (s.lower is None or (isinstance(s.lower, ast.Constant) and s.lower.value == 0)):
			return v[:s.upper.value]
	return None


def _constantaVersiune(nod):
	"""an integer or a tuple of integers written in the source, otherwise None"""
	if isinstance(nod, ast.Constant) and type(nod.value) is int:
		return nod.value
	if isinstance(nod, ast.Tuple) and nod.elts and all(isinstance(e, ast.Constant) and type(e.value) is int for e in nod.elts):
		return tuple(e.value for e in nod.elts)
	return None


def testVersiune(nod):
	"""True / False: how much a version test evaluates to in the current Python (sys.version_info[0] == 2, version_info >= (3,
	4), sys.version_info.major < 3, PY2, six.PY3, str is bytes, not, and, or); None when the test is not (only) on version"""
	if isinstance(nod, ast.UnaryOp) and isinstance(nod.op, ast.Not):
		v = testVersiune(nod.operand)
		return None if v is None else not v
	if isinstance(nod, ast.BoolOp):
		valori = [testVersiune(x) for x in nod.values]
		if isinstance(nod.op, ast.And):
			if False in valori:
				return False
			return True if all(v is True for v in valori) else None
		if True in valori:
			return True
		return False if all(v is False for v in valori) else None
	if isinstance(nod, ast.Name):
		return _testNume(nod.id)
	if isinstance(nod, ast.Attribute) and isinstance(nod.value, ast.Name):
		return _testNume(nod.attr)
	if isinstance(nod, ast.Compare) and len(nod.ops) == 1:
		stanga, dreapta, op = nod.left, nod.comparators[0], nod.ops[0]
		if isinstance(stanga, ast.Name) and isinstance(dreapta, ast.Name) and set((stanga.id, dreapta.id)) == set(("str", "bytes")):
			# `str is bytes` / `bytes == str`: true only in Python 2
			if isinstance(op, (ast.Is, ast.Eq)):
				return False
			if isinstance(op, (ast.IsNot, ast.NotEq)):
				return True
			return None
		f = _COMPARATII.get(type(op))
		if f is None:
			return None
		a, b = _valoareVersiune(stanga), _constantaVersiune(dreapta)
		if a is None or b is None:
			a, b = _constantaVersiune(stanga), _valoareVersiune(dreapta)
		if a is None or b is None or type(a) is not type(b):
			return None
		return bool(f(a, b))
	return None


def _prindeNameError(tip):
	"""True when the except clause names NameError itself (alone or in a tuple): reserve written for Python 3. `except:` and `except
	Exception:` do not: Python 2 code enclosed in a try that catches everything no longer crashes, but it doesn't work either (NB2)."""
	if isinstance(tip, ast.Tuple):
		return any(_prindeNameError(e) for e in tip.elts)
	return isinstance(tip, ast.Name) and tip.id == "NameError"


class _NumeVechi(_NumeFolosite):
	"""like _UsedNames, plus what else binds a name: function and lambda parameters, `except ... as e`, `global`/`nonlocal`,
	match patterns; everywhere in the file, in any branch whose test is not on version (at NeoBoot the test is on a file and in Python
	3 the branch with the old name actually runs; PRELUDE only defines the old name, it changes nothing else). PLG 0.7.7: without
	the branches that the version test stops in Python 3 and without names read on the spot in a try that catches NameError."""

	def __init__(self):
		_NumeFolosite.__init__(self)
		self.stea = False
		self._prins = 0         # how many tries that catch NameError encompass the code currently being investigated (which runs on the spot)

	def visit_Name(self, nod):
		if self._prins and isinstance(nod.ctx, ast.Load) and nod.id in _NUME_PY2:
			return
		_NumeFolosite.visit_Name(self, nod)

	def visit_If(self, nod):
		v = testVersiune(nod.test)
		self.visit(nod.test)
		if v is not False:
			for n in nod.body:
				self.visit(n)
		if v is not True:
			for n in nod.orelse:
				self.visit(n)

	def visit_IfExp(self, nod):
		v = testVersiune(nod.test)
		self.visit(nod.test)
		if v is not False:
			self.visit(nod.body)
		if v is not True:
			self.visit(nod.orelse)

	def visit_Try(self, nod):
		prinde = any(_prindeNameError(h.type) for h in nod.handlers)
		self._prins += 1 if prinde else 0
		try:
			for n in nod.body:
				self.visit(n)
		finally:
			self._prins -= 1 if prinde else 0
		for n in list(nod.handlers) + list(nod.orelse) + list(nod.finalbody):
			self.visit(n)

	visit_TryStar = visit_Try

	def _faraTry(self, nod, vizita):
		# the body of a function or lambda runs later, not under the try in which it is defined
		prins, self._prins = self._prins, 0
		try:
			vizita(self, nod)
		finally:
			self._prins = prins

	def visit_FunctionDef(self, nod):
		self._faraTry(nod, _NumeFolosite.visit_FunctionDef)

	visit_AsyncFunctionDef = visit_FunctionDef

	def visit_Lambda(self, nod):
		self._faraTry(nod, ast.NodeVisitor.generic_visit)

	def visit_arg(self, nod):
		self.definite.add(nod.arg)
		self.generic_visit(nod)

	def visit_ExceptHandler(self, nod):
		if nod.name:
			self.definite.add(nod.name)
		self.generic_visit(nod)

	def visit_Global(self, nod):
		self.definite.update(nod.names)

	visit_Nonlocal = visit_Global

	def visit_MatchAs(self, nod):
		if nod.name:
			self.definite.add(nod.name)
		self.generic_visit(nod)

	def visit_MatchStar(self, nod):
		if nod.name:
			self.definite.add(nod.name)

	def visit_MatchMapping(self, nod):
		if nod.rest:
			self.definite.add(nod.rest)
		self.generic_visit(nod)

	def visit_ImportFrom(self, nod):
		_NumeFolosite.visit_ImportFrom(self, nod)
		modul = nod.module or ""
		# ACZ1512A: and the compatibility module of the plugin itself (ArchivCZSK: `from ..py3compat import *`, which in Python
		# 3 sets long = int, unicode = str...; same for compat.py, pycompat.py): old names read after it are defined by it
		if any(a.name == "*" for a in nod.names) and (modul == _MODUL_COMPAT or modul.split(".", 1)[0] in _STEA_COMPAT or
				"compat" in modul.rsplit(".", 1)[-1].lower()):
			self.stea = True


def numePython2(arbore):
	"""first old name from Python 2 (_NUME_PY2: file, unicode, xrange, cmp ...) read in a file's tree and undefined anywhere in
	it (in Python 3 it gives NameError when it reaches there), otherwise None"""
	v = _NumeVechi()
	v.visit(arbore)
	if v.stea:
		return None
	lipsa = (v.citite & _NUME_PY2) - v.definite
	return min(lipsa) if lipsa else None


def _cuPreludiu(text, cale):
	"""the translated text, with PRELUDE after the module docstring (or before the first statement) when it uses a name from
	Components/HdsPython2Compat.py that it does not define itself"""
	try:
		arbore = _parseaza(text, cale)
	except SyntaxError:
		return text
	v = _NumeFolosite()
	v.visit(arbore)
	if not ((v.citite & NUME_COMPAT) - v.definite):
		return text
	randuri = text.split("\n")
	corp = arbore.body
	if not corp:
		return text
	if isinstance(corp[0], ast.Expr) and isinstance(getattr(corp[0], "value", None), ast.Constant) and \
			isinstance(corp[0].value.value, str):
		# after the docstring and after the imports from __future__ (they must remain first)
		poz = corp[0].end_lineno
		for nod in corp[1:]:
			if isinstance(nod, ast.ImportFrom) and nod.module == "__future__":
				poz = nod.end_lineno
			else:
				break
	else:
		poz = 0
		for nod in corp:
			if isinstance(nod, ast.ImportFrom) and nod.module == "__future__":
				poz = nod.end_lineno
			else:
				break
		if poz == 0:
			prim = corp[0]
			poz = min([prim.lineno] + [d.lineno for d in getattr(prim, "decorator_list", [])]) - 1
	randuri.insert(poz, PRELUDIU)
	return "\n".join(randuri)


# ---------------------------------------------------------------- engine

_motor = {}


def motorDisponibil():
	try:
		import fissix  # noqa: F401
		return True
	except Exception:
		return False


def _fixerImpartire(fixer_base, fixer_util, token, syms):
	"""a / b -> hds_py2_div(a, b) and a /= b -> a = hds_py2_idiv(a, b), as in Python 2 (without `from __future__ import division`)"""
	from fissix.pytree import Leaf, Node

	def _float(nod):
		return nod.type == token.NUMBER and not nod.value.lower().startswith("0x") and \
			("." in nod.value or "e" in nod.value.lower() or nod.value.lower().endswith("j"))

	class FixHdsImpartire(fixer_base.BaseFix):
		BM_compatible = False
		order = "post"
		PATTERN = """
			term< any+ >
			|
			expr_stmt< any '/=' any >
		"""

		def start_tree(self, tree, filename):
			super(FixHdsImpartire, self).start_tree(tree, filename)
			self.sari = "division" in getattr(tree, "future_features", ())

		def match(self, nod):
			if self.sari:
				return False
			if nod.type == syms.term:
				return any(c.type == token.SLASH for c in nod.children)
			if nod.type == syms.expr_stmt and len(nod.children) == 3:
				return nod.children[1].type == token.SLASHEQUAL
			return False

		def transform(self, nod, rezultate):
			if nod.type == syms.expr_stmt:
				tinta, _op, val = nod.children
				if tinta.type not in (token.NAME, syms.power):
					return None
				apel = fixer_util.Call(Name_("hds_py2_idiv"), [tinta.clone(), fixer_util.Comma(), _faraPrefix(val.clone())],
					prefix=" ")
				nou = Node(syms.expr_stmt, [tinta.clone(), Leaf(token.EQUAL, "=", prefix=" "), apel])
				nou.prefix = nod.prefix
				return nou
			copii = [c.clone() for c in nod.children]
			prefix = copii[0].prefix
			copii[0].prefix = ""
			acum = [copii[0]]
			i = 1
			while i < len(copii):
				op, dreapta = copii[i], copii[i + 1]
				if op.type == token.SLASH and not (_float(acum[-1]) if len(acum) == 1 else False) and not _float(dreapta):
					stanga = acum[0] if len(acum) == 1 else Node(syms.term, acum)
					stanga.prefix = ""
					acum = [fixer_util.Call(Name_("hds_py2_div"), [stanga, fixer_util.Comma(), _faraPrefix(dreapta)])]
				else:
					acum.extend([op, dreapta])
				i += 2
			nou = acum[0] if len(acum) == 1 else Node(syms.term, acum)
			nou.prefix = prefix
			return nou

	def Name_(text):
		return fixer_util.Name(text)

	def _faraPrefix(n):
		n.prefix = " "
		return n

	return FixHdsImpartire


_INIT_PACHET = ("__init__.py", "__init__.pyc", "__init__.pyo", "__init__" + SUFIX_ORIGINAL)


def ePachet(dosar):
	"""True when the folder is a package for Python 2 (has __init__.py, .pyc, .pyo or our original __init__.py2)"""
	return any(os.path.exists(os.path.join(dosar, n)) for n in _INIT_PACHET)


def _fixerImport():
	"""fix_import from fissix, with the neighboring module as in Python 2: a folder is a neighboring module only when it is a package (has
	__init__). fissix counts any folder with the same name (report 781623: Styles/skin/, with xml and images, turned `from skin import loadSkin`
	into `from .skin import`, and in Python 3 the folder became an empty package: "unknown location")."""
	from fissix.fixes.fix_import import FixImport

	class FixHdsImport(FixImport):
		def probably_a_local_import(self, imp_name):
			if imp_name.startswith("."):
				return False
			imp_name = imp_name.split(".", 1)[0]
			dosar = os.path.dirname(self.filename)
			if not ePachet(dosar):
				return False
			baza = os.path.join(dosar, imp_name)
			if os.path.abspath(baza + ".py") in getattr(_surseRecuperate, "date", {}):
				return True
			for ext in (".py", ".pyc", ".so", ".sl", ".pyd"):
				if os.path.exists(baza + ext):
					return True
			return os.path.isdir(baza) and ePachet(baza)
	return FixHdsImport


def _unelte():
	"""(tool with Python 2 grammar, tool without print statement), done once"""
	if "unelte" in _motor:
		return _motor["unelte"]
	import logging
	from fissix import fixer_base, fixer_util, pygram
	from fissix.pgen2 import token
	from fissix.refactor import RefactoringTool, get_fixers_from_package
	logging.getLogger("RefactoringTool").setLevel(logging.ERROR)
	fixere = [f for f in get_fixers_from_package("fissix.fixes") if f.rsplit(".", 1)[-1] not in _FARA]
	Impartire = _fixerImpartire(fixer_base, fixer_util, token, pygram.python_symbols)
	ImportVecin = _fixerImport()

	def _importulNostru(lista, unealta):
		return [ImportVecin(unealta.options, unealta.fixer_log) if type(f).__name__ == "FixImport" else f for f in lista]

	class Unealta(RefactoringTool):
		def get_fixers(self):
			pre, post = RefactoringTool.get_fixers(self)
			pre, post = _importulNostru(pre, self), _importulNostru(post, self)
			post.append(Impartire(self.options, self.fixer_log))
			return pre, post

		def log_error(self, msg, *args, **kwds):
			raise

	from fissix.pgen2 import tokenize as tok
	_motor["tokenize"] = tok
	_motor["unelte"] = (Unealta(fixere, {"print_function": False}), Unealta(fixere, {"print_function": True}))
	# for scripts (run with `python fisier.py`): no relative imports (there `import neighbor` is correct even in Python 3)
	fara_import = [f for f in fixere if not f.endswith(".fix_import")]
	_motor["scripturi"] = (Unealta(fara_import, {"print_function": False}), Unealta(fara_import, {"print_function": True}))
	# „imports only”: a file that compiles in Python 3 and has only old imports (implicit relative import, Python 2 modules)
	# in a Python 3 plugin: only the imports are fixed; the division and the rest of its code remain as they are

	class NumaiImporturi(RefactoringTool):
		def get_fixers(self):
			pre, post = RefactoringTool.get_fixers(self)
			return _importulNostru(pre, self), _importulNostru(post, self)

		def log_error(self, msg, *args, **kwds):
			raise
	importuri = [f for f in fixere if f.rsplit(".", 1)[-1] in _IMPORTURI]
	_motor["importuri"] = NumaiImporturi(importuri, {"print_function": True})
	_motor["importuri_script"] = NumaiImporturi([f for f in importuri if not f.endswith(".fix_import")], {"print_function": True})
	return _motor["unelte"]


_IMPORTURI = frozenset(("fix_import", "fix_imports", "fix_imports2", "fix_urllib"))


def eScript(text):
	"""True for a file that runs as a program (#! on the first line, like NeoBoot ex_init.py run with `python ex_init.py`): there
	its folder is in sys.path, so an import without a dot of a neighbor works even in Python 3 and is not a Python 2 sign. A block
	`if __name__ == "__main__"` alone does not make a file a program: many modules have it for testing and are imported as modules
	(SimpleRSS GoogleReader.py, VideoColorSpace plugin.py)."""
	if isinstance(text, bytes):
		return text.startswith(b"#!")
	return text.startswith("#!")


_MODULE_MEREU = ("plugin.py", "__init__.py")   # the interface imports them, regardless of whether they have `#!` on the first line


def _importDe(nume):
	n = re.escape(nume)
	return re.compile(r"^[ \t]*(?:from[ \t]+\.?%s(?:\.\w+)*[ \t]+import\b|import[ \t]+[^\n#]*\b%s\b|"
		r"from[ \t]+\.[ \t]+import[ \t]+[^\n#]*\b%s\b)" % (n, n, n), re.M)


def eScriptFisier(text, cale, memo=None):
	"""eScript, after file: plugin.py, __init__.py and a `#!` file imported by a module from the same folder are modules, not
	programs (see _folderModules). Many old plugins have `#!/usr/bin/python` on plugin.py and their modules (report 781623, Styles:
	plugin.py, Styles.py, PicLoader.py); without fixing the imports, `from __init__ import _` and `from PicLoader
	import ...` remained, which in Python 3 find nothing. A real program (NeoBoot ex_init.py, run with `python
	ex_init.py`) is not imported by any module (extract.py is imported only by ex_init.py, also a program).
	DAB0712A: and without `#!`, a file started as a program by a neighbor, with everything it imports from the folder
	(_folderPrograms). memo: a dict on one pass (a check, a translation), so the folder is not read again for each file."""
	if not cale:
		return eScript(text)
	baza = os.path.basename(cale)
	if baza in _MODULE_MEREU:
		return False
	module, programe = _dosarPlugin(os.path.dirname(cale), memo)
	nume = baza.rsplit(".", 1)[0]
	if nume in programe:
		return True
	return eScript(text) and nume not in module


_module_dosar = {}

# DAB0712A (support AS663, 07.12.2026; same mistake at PantaSatNIP flute_receiver.py, AS601): a Python 3 plugin that starts its
# files as programs (PantaSatDAB plugin.py: subprocess.Popen([PYTHON, "-u", os.path.join(QUI, "dab_service.py")]), without `#!`)
# has its neighbors import it without a dot, correct in Python 3 (program folder is sys.path[0]). The check saw the implicit
# relative import there, and the translation put `from . import dab_engine`: the engine crashed with "attempted relative import
# with no known parent package" ("Engine stopped (code 1)"). The started name is searched as text, only in the folder with
# plugin.py: between quotes, after "/" or "\", or after "python[3] [-u]" (not "x.pyc", "x.py2"), on a line of code (not in a
# comment), with a start sign on the same line or the 3 before it (_START_SIGN), and not in the file itself (docstring "python3
# x.py" of x). Review: a log string ("dab_engine.py"), a list of files to check or a comment with the source address are not starts.
_LANSAT = re.compile(br"(?:[\"'/\\]|\bpython[\d.]*(?:[ \t]+-\w+)*[ \t]+)([A-Za-z_]\w*)\.py(?![\w.])")
# "python" only as a command name (PYTHON, "/usr/bin/python3", "python3 -u"), not as part of the installation
# path (/usr/lib/enigma2/python/Plugins/...: a fileExists check or a file list is not a start)
_SEMN_PORNIRE = re.compile(br"(?<![a-z])python[\d.]*(?![\w./])|sys\.executable|popen|subprocess|os\.system|spawn|\bexec[lv]|"
	br"econsoleappcontainer|\.execute\(", re.I)
# imports of a neighbor, with the same forms as _importFrom (and `from . import X` from already translated files): group 1 = name after
# `from` (without the relative dot), group 2 = what is imported from a `from .` (and between parentheses, on multiple lines),
# group 3 = list of an `import`
_IMPORT_VECIN = re.compile(br"^[ \t]*(?:from[ \t]+\.?([A-Za-z_]\w*)(?:\.\w+)*[ \t]+import\b|"
	br"from[ \t]+\.[ \t]+import[ \t]+(\([^)]*\)|[^\n#;]+)|import[ \t]+([^\n#;]+))", re.M)
_NUME = re.compile(br"[A-Za-z_]\w*")
# a line with "import" (and its open parentheses, on multiple lines)
_RAND_CU_IMPORT = re.compile(br"^[^\n]*import(?:[^\n(]|\([^)]*\))*", re.M)


def _faraComentariu(rand):
	"""the line (bytes) without the comment at the end: `#` outside quotes"""
	if b"#" not in rand:
		return rand
	ghilimea = None
	i = 0
	while i < len(rand):
		c = rand[i:i + 1]
		if ghilimea is not None:
			if c == b"\\":
				i += 2
				continue
			if c == ghilimea:
				ghilimea = None
		elif c in (b"'", b'"'):
			ghilimea = c
		elif c == b"#":
			return rand[:i]
		i += 1
	return rand


def _lansateDin(date, propriu, nume):
	"""names from `nume` that the data text (file `propriu`) starts as programs (see _LAUNCHED)"""
	gasite = set()
	for m in _LANSAT.finditer(date):
		n = m.group(1).decode("ascii", "replace")
		if n == propriu or n not in nume or n + ".py" in _MODULE_MEREU or n in gasite:
			continue
		inceput = date.rfind(b"\n", 0, m.start()) + 1
		sfarsit = date.find(b"\n", m.end())
		if sfarsit < 0:
			sfarsit = len(date)
		if m.end() - inceput > len(_faraComentariu(date[inceput:sfarsit])):
			continue                    # the name is in a comment
		a = inceput
		for _i in range(3):
			if a == 0:
				break
			a = date.rfind(b"\n", 0, a - 1) + 1
		if any(_SEMN_PORNIRE.search(_faraComentariu(r)) for r in date[a:sfarsit].split(b"\n")):
			gasite.add(n)
	return gasite


def _importateDe(date, nume):
	"""names from `nume` (folder's .py files) that the data text imports as modules, as _importFrom"""
	gasite = set()
	for m in _IMPORT_VECIN.finditer(date):
		if m.group(1) is not None:
			lista = [m.group(1)]
		else:
			# "a.b as c, d" -> a, d (the first name of each part)
			lista = [_NUME.match(p.strip(b"() \t\r\n\\")) for p in (m.group(2) or m.group(3)).split(b",")]
			lista = [x.group(0) for x in lista if x is not None]
		for n in lista:
			n = n.decode("ascii", "replace")
			if n in nume:
				gasite.add(n)
	return gasite


def _pomeniteLaImport(date, nume):
	"""names from `nume` found on any line with "import" (import, from, __import__, importlib.import_module), however
	written: broad, so a module loaded by the interface is never taken for a program"""
	gasite = set()
	for rand in _RAND_CU_IMPORT.findall(date):
		for n in _NUME.findall(rand):
			n = n.decode("ascii", "replace")
			if n in nume:
				gasite.add(n)
	return gasite


def _moduleDosar(dosar):
	"""names of .py files in the folder that are modules: those without `#!`, plugin.py, __init__.py, then, until nothing new
	appears, any file `#!` imported by a module (plugin.py -> A.py `#!` -> B.py `#!`: both are modules). Tracked by file size
	and timestamp."""
	return _dosarPlugin(dosar)[0]


def _programeDosar(dosar):
	"""DAB0712A: names of .py files in the folder run as programs, regardless of how they start: those launched by a file in the same folder
	(_LANSAT, _lansateDin) and, until nothing new appears, what they import from the folder. Only in the folder with plugin.py: a subfolder
	(package) cannot know what the interface loads from it, so nothing there is a program (as before). Never includes what the interface
	loads: plugin.py, __init__.py and everything they mention (and what those mention) on a line with "import"
	(_pomeniteLaImport); a file both imported by the interface and launched remains a module, as before."""
	return _dosarPlugin(dosar)[1]


def _dosarPlugin(dosar, memo=None):
	"""(modules, programs) of the folder (_moduleDosar, _programeDosar), tracked by file size and timestamp; memo (a dict per
	pass) holds the result without listing the folder for every file"""
	if memo is not None and dosar in memo:
		return memo[dosar]
	try:
		virtuale = {os.path.basename(f): date for f, date in getattr(_surseRecuperate, "date", {}).items()
			if os.path.dirname(f) == os.path.abspath(dosar)}
		nume = sorted(set(f for f in os.listdir(dosar) if f.endswith(".py")).union(virtuale))
		semn = tuple((f, "original", _suma(virtuale[f])) if f in virtuale else
			(f, os.stat(os.path.join(dosar, f)).st_size, os.stat(os.path.join(dosar, f)).st_mtime_ns) for f in nume)
	except OSError:
		return frozenset(), frozenset()
	stiut = _module_dosar.get(dosar)
	if stiut and stiut[0] == semn:
		rez = stiut[1]
	else:
		rez = _calculeazaDosar(dosar, nume, virtuale)
		if len(_module_dosar) > 64:
			_module_dosar.clear()
		_module_dosar[dosar] = (semn, rez)
	if memo is not None:
		memo[dosar] = rez
	return rez


# DAB0712A: on receivers where the previous translation already put `from . import` in a program, the plugin loads (only
# the program crashes), so nothing required re-translation. refaProgrameleTraduse (on the check thread, once after image
# update, via VERSIUNE_SEMNE) reverses only what fix_import did: `from . import X` -> `import X`, `from .X import` -> `from
# X import`, on files that are still our translation, have the original next to them (.py2) without any relative import, and
# are programs by the current rule. The rest of the file translation remains untouched.
_RELATIV = re.compile(br"^[ \t]*from[ \t]+\.(?:[ \t]|[A-Za-z_])", re.M)
_FROM_PUNCT_IMPORT = re.compile(br"^([ \t]*)from[ \t]+\.[ \t]+import[ \t]+", re.M)
_FROM_PUNCT_MODUL = re.compile(br"^([ \t]*)from[ \t]+\.(?=[A-Za-z_])", re.M)


def faraImportRelativ(date):
	"""the inverse of fix_import on text (bytes), on the same line: `from . import X` -> `import X`, `from .X import` -> `from X import`"""
	return _FROM_PUNCT_MODUL.sub(br"\1from ", _FROM_PUNCT_IMPORT.sub(br"\1import ", date))


def programeTraduseVechi(cale, memo=None):
	"""[(rel, date, original)]: plugin files translated by us with relative imports that are now programs by the current
	rule (see above); read-only"""
	e = intrare(cale)
	if not e or e.get("stare") != TRADUS:
		return []
	rez = []
	for rel, d in sorted((e.get("fisiere") or {}).items()):
		if not isinstance(d, dict) or not rel.endswith(".py") or not d.get("tradus") or d.get("original") == d.get("tradus"):
			continue
		f = os.path.join(cale, rel)
		try:
			with open(f, "rb") as fh:
				date = fh.read(MAX_OCTETI + 1)
			with open(f + "2", "rb") as fh:
				original = fh.read(MAX_OCTETI + 1)
		except OSError:
			continue
		if _suma(date) != d.get("tradus") or _suma(original) != d.get("original"):
			continue    # changed by someone else (an update, a manual fix): not our business
		if _RELATIV.search(date) is None or _RELATIV.search(original) is not None:
			continue
		if eScriptFisier(original, f, memo):
			rez.append((rel, date, original))
	return rez


def refaProgrameleTraduse(cale):
	"""restores absolute imports in programs translated with relative imports (programeTraduseVechi). Returns the list of
	repaired files. Do not discard."""
	reparate = []
	try:
		memo = {}
		for rel, date, original in programeTraduseVechi(cale, memo):
			f = os.path.join(cale, rel)
			nou = faraImportRelativ(date)
			if nou == date:
				continue
			# review: each returned line must be an actual line from the original (`from __init__ import _` reached us as `from . import
			# _`, and the inverse would be `import _`, which is wrong); otherwise, the file remains as is
			randuri_originale = set(r.rstrip(b"\r") for r in original.split(b"\n"))
			if any(r.rstrip(b"\r") not in randuri_originale for r, v in zip(nou.split(b"\n"), date.split(b"\n")) if r != v):
				_jurnal("%s: %s ramane cum e (randurile intoarse nu sunt ale originalului)" % (_cheie(cale), rel))
				continue
			try:
				text = _decodeaza(nou)[0]
			except UnicodeDecodeError:
				continue
			if _compileaza(text, f) is not None:
				_jurnal("%s: %s ramane cum e (fara importurile relative nu se compileaza)" % (_cheie(cale), rel))
				continue
			try:
				_scrieVerificat(f, nou, date)
			except OSError as exc:
				_jurnal("%s: %s nu s-a scris: %s" % (_cheie(cale), rel, exc))
				continue
			_stergeCompilate(f)
			reparate.append(rel)
			vechi, tradus = _suma(date), _suma(nou)

			def schimba(stare, rel=rel, vechi=vechi, tradus=tradus):
				d = ((stare["pluginuri"].get(_cheie(cale)) or {}).get("fisiere") or {}).get(rel)
				if not isinstance(d, dict) or d.get("tradus") != vechi:
					return False
				d["tradus"] = tradus
				return True
			_actualizeaza(schimba)
		if reparate:
			_jurnal("%s: programe pornite de plugin, importurile absolute puse la loc: %s" % (_cheie(cale), ", ".join(reparate)))
	except Exception as e:
		_jurnal("%s: punerea la loc a importurilor din programe a cazut: %r" % (_cheie(cale), e))
	return reparate


def _calculeazaDosar(dosar, nume, virtuale):
	texte = {}
	for f in nume[:MAX_FISIERE]:
		try:
			if f in virtuale:
				texte[f[:-3]] = virtuale[f]
			else:
				with open(os.path.join(dosar, f), "rb") as fh:
					texte[f[:-3]] = fh.read(MAX_OCTETI)
		except OSError:
			pass
	module = set(n for n, d in texte.items() if n + ".py" in _MODULE_MEREU or not d.startswith(b"#!"))
	de_cautat = list(module)
	while de_cautat:
		m = texte[de_cautat.pop()].decode("utf-8", "replace")
		for n in texte:
			if n not in module and _importDe(n).search(m):
				module.add(n)
				de_cautat.append(n)
	# DAB0712A: programs launched by neighbors and what they import, excluding what the interface loads
	lansate = set()
	if "plugin" in texte:
		for propriu, d in texte.items():
			lansate |= _lansateDin(d, propriu, texte)
	programe = set()
	if lansate:
		interfata = set(n for n in texte if n + ".py" in _MODULE_MEREU)
		de_cautat = list(interfata)
		while de_cautat:
			for n in _pomeniteLaImport(texte[de_cautat.pop()], texte):
				if n not in interfata:
					interfata.add(n)
					de_cautat.append(n)
		programe = lansate - interfata
		de_cautat = list(programe)
		while de_cautat:
			for n in _importateDe(texte[de_cautat.pop()], texte):
				if n not in programe and n not in interfata:
					programe.add(n)
					de_cautat.append(n)
	return frozenset(module), frozenset(programe)


def vecineDosar(dosar):
	"""names of modules in the same folder (Python 2's implicit relative import searches only in the file's package)"""
	if True:
		nume = set()
		try:
			for f in os.listdir(dosar):
				p = os.path.join(dosar, f)
				if f.endswith(".py") or f.endswith(SUFIX_ORIGINAL):
					nume.add(f.rsplit(".", 1)[0])
				elif f.endswith(".so"):
					nume.add(f.split(".", 1)[0])
				elif os.path.isdir(p) and (os.path.exists(os.path.join(p, "__init__.py")) or
						os.path.exists(os.path.join(p, "__init__" + SUFIX_ORIGINAL))):
					nume.add(f)
		except OSError:
			pass
	return nume


_INIT_RELATIV = re.compile(r"^(\s*from\s+)\.__init__(\s+import\b)", re.M)
# names removed from Python after Python 2 (3.3-3.12), with the same meaning under the new name: changed only in translated files
_ABC = ("Mapping", "MutableMapping", "Sequence", "MutableSequence", "Set", "MutableSet", "Iterable", "Iterator", "Callable",
	"Hashable", "Sized", "Container", "KeysView", "ItemsView", "ValuesView", "MappingView", "Generator", "Awaitable", "Coroutine")
_COLLECTIONS_ABC = re.compile(r"\bcollections\.(%s)\b" % "|".join(_ABC))
_FROM_COLLECTIONS = re.compile(r"^([ \t]*)from[ \t]+collections[ \t]+import[ \t]+([\w \t,]+)$", re.M)
_BASE64 = re.compile(r"\bbase64\.(encodestring|decodestring)\b")
_IS_ALIVE = re.compile(r"\.isAlive\(\)")
_TIME_CLOCK = re.compile(r"\btime\.clock\(\)")
_FROM_BASE64 = re.compile(r"^([ \t]*from[ \t]+base64[ \t]+import[ \t]+)([\w \t,]+)$", re.M)
_MAKETRANS = re.compile(r"\bstring\.maketrans\(")
_FROM_STRING = re.compile(r"^([ \t]*)from[ \t]+string[ \t]+import[ \t]+([\w \t,]+)$", re.M)


def numeScoase(text):
	"""base64.encodestring/decodestring -> encodebytes/decodebytes, collections.Mapping & co. -> collections.abc,
	Thread.isAlive() -> is_alive() (when the file itself does not have an isAlive method), time.clock() -> time.perf_counter()"""
	nou = _BASE64.sub(lambda m: "base64." + ("encodebytes" if m.group(1) == "encodestring" else "decodebytes"), text)
	nou = _TIME_CLOCK.sub("time.perf_counter()", nou)
	nou = _MAKETRANS.sub("str.maketrans(", nou)

	def din_base64(m):
		nume = [n.strip() for n in m.group(2).split(",") if n.strip()]
		vechi = {"encodestring": "encodebytes", "decodestring": "decodebytes"}
		if not any(n in vechi for n in nume):
			return m.group(0)
		return m.group(1) + ", ".join(("%s as %s" % (vechi[n], n)) if n in vechi else n for n in nume)
	nou = _FROM_BASE64.sub(din_base64, nou)

	def din_string(m):
		nume = [n.strip() for n in m.group(2).split(",") if n.strip()]
		if "maketrans" not in nume:
			return m.group(0)
		rest = [n for n in nume if n != "maketrans"]
		# on the same line (line numbers remain the same)
		text = m.group(1) + "maketrans = str.maketrans"
		return text + ("; from string import %s" % ", ".join(rest) if rest else "")
	nou = _FROM_STRING.sub(din_string, nou)
	if "def isAlive" not in nou:
		nou = _IS_ALIVE.sub(".is_alive()", nou)

	def din_collections(m):
		nume = [n.strip() for n in m.group(2).split(",") if n.strip()]
		abc = [n for n in nume if n.split()[0] in _ABC]
		if not abc:
			return m.group(0)
		rest = [n for n in nume if n not in abc]
		# on the same line (line numbers remain the same)
		text = "%sfrom collections.abc import %s" % (m.group(1), ", ".join(abc))
		return text + ("; from collections import %s" % ", ".join(rest) if rest else "")
	nou = _FROM_COLLECTIONS.sub(din_collections, nou)
	if _COLLECTIONS_ABC.search(nou):
		nou = _COLLECTIONS_ABC.sub(r"collections.abc.\1", nou)
		# collections.abc does not come alone with `import collections`; line placed next to `import collections`
		nou = re.sub(r"^(\s*)import collections\s*$", r"\1import collections, collections.abc", nou, count=0, flags=re.M)
	return nou


def traduceText(text, cale, numai_importuri=False, memo=None):
	"""(translated text, None) or (None, (line, message)). path is the true file path (implicit relative
	imports are recognized by neighbor files). numai_importuri: only old imports (see _unelte). memo: eScriptFisier."""
	py2, py3 = _unelte()
	script = eScriptFisier(text, cale, memo)
	if script:
		py2, py3 = _motor["scripturi"]
	text = repara_taburi(text, _motor["tokenize"])
	if not text.endswith("\n"):
		text += "\n"
	if numai_importuri:
		unealta = _motor["importuri_script" if script else "importuri"]
	else:
		unealta = py3 if _compileaza(text, cale) is None else py2
	try:
		arbore = unealta.refactor_string(text, cale)
	except Exception as exc:
		rand = 0
		ctx = getattr(exc, "context", None)
		try:
			rand = ctx[1][0]
		except (TypeError, IndexError):
			pass
		return None, (rand, "%s: %s" % (type(exc).__name__, (str(exc).splitlines() or [""])[0][:160]))
	if arbore is None:
		return None, (0, "nu s-a putut citi")
	nou = _INIT_RELATIV.sub(r"\1.\2", str(arbore))
	nou = numeScoase(nou)
	nou = _cuPreludiu(nou, cale)
	eroare = _compileaza(nou, cale)
	if eroare is not None and "global declaration" in eroare[1]:
		nou = ridicaGlobal(nou, cale)
		eroare = _compileaza(nou, cale)
	if eroare is not None:
		return None, eroare
	return nou, None


def _fisierePy(cale):
	rez = []
	for radacina, dosare, fisiere in os.walk(cale):
		# ACZ1512A: a folder with addon.xml in it (under the plugin root) is an add-on or an add-on repository that the plugin
		# itself fetches and keeps up to date (ArchivCZSK: resources/repositories/addons, verified by fingerprint at each opening).
		# The image does not overwrite it: a translation would break its integrity check and would be lost upon its update;
		# its code is loaded by the plugin, not enigma2.
		dosare[:] = sorted(d for d in dosare if d != "__pycache__" and
			not os.path.isfile(os.path.join(radacina, d, "addon.xml")))
		for f in sorted(fisiere):
			if f.endswith(".py"):
				rez.append(os.path.join(radacina, f))
	return rez


def _citesteOptional(cale, maxim=MAX_OCTETI):
	try:
		if os.path.islink(cale):
			raise OSError("legatura in sursa")
		with open(cale, "rb") as f:
			if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
				raise OSError("sursa nu este fisier obisnuit")
			return f.read(maxim + 1)
	except FileNotFoundError:
		return None


def _surseLipsa(cale, stare):
	"""Only on worker/child: a missing file does not turn any .py2 into an authentic original."""
	e = stare.get("pluginuri", {}).get(_cheie(cale))
	if not isinstance(e, dict) or e.get("stare") != TRADUS:
		return {}
	versiune = e.get("versiune")
	fisiere = e.get("fisiere")
	if (type(versiune) is not int or not 1 <= versiune <= VERSIUNE or
		not isinstance(fisiere, dict) or len(fisiere) > MAX_FISIERE):
		return {}
	lipsa = {}
	try:
		# The usual case does not read the content of any already translated file.
		if not any(isinstance(rel, str) and importabil(rel) and not os.path.lexists(os.path.join(cale, rel))
			for rel in fisiere):
			return {}
		for rel, sume in fisiere.items():
			if not isinstance(rel, str) or not importabil(rel) or "\\" in rel:
				raise ValueError("cale nevalida in stare")
			f = os.path.abspath(os.path.join(cale, rel))
			if os.path.commonpath([os.path.abspath(cale), f]) != os.path.abspath(cale):
				raise ValueError("cale iesita din plugin")
			if os.path.normcase(os.path.realpath(f)) != os.path.normcase(f):
				raise ValueError("legatura in calea sursei")
			if not isinstance(sume, dict) or any(not isinstance(sume.get(k), str) or
				re.fullmatch(r"[0-9a-f]{64}", sume[k]) is None for k in ("original", "tradus")):
				raise ValueError("sume nevalide in stare")
			actual = _citesteOptional(f)
			if actual is not None:
				if _suma(actual) != sume["tradus"]:
					raise ValueError("%s: sursa actualizata, copia veche nu se aplica" % rel)
				continue
			original = _citesteOptional(f + "2")
			if original is None or len(original) > MAX_OCTETI or _suma(original) != sume["original"]:
				raise ValueError("%s: lipseste originalul autentic" % rel)
			lipsa[f] = original
	except (OSError, ValueError) as exc:
		_jurnal("%s: recuperare incompleta: %s" % (_cheie(cale), exc))
		return {}
	return lipsa


def _numaiCompilate(cale):
	"""True when the plugin has Python 2 plugin.pyo / plugin.pyc and no plugin.py"""
	if os.path.exists(os.path.join(cale, "plugin.py")):
		return False
	for n in ("plugin.pyo", "plugin.pyc"):
		try:
			with open(os.path.join(cale, n), "rb") as f:
				cap = f.read(4)
		except OSError:
			continue
		try:
			from Components.HdsPython2 import versiune_compilat
		except Exception:
			return False
		if versiune_compilat(cap) == 2:
			return True
	return False


_scriereAsteptata = threading.local()


def _scrieVerificat(cale, date, asteptat):
	"""Links writing to the content in the plan, including upon return after an error."""
	vechi = getattr(_scriereAsteptata, "intrare", None)
	_scriereAsteptata.intrare = (cale, asteptat)
	try:
		_scrie(cale, date)
	finally:
		_scriereAsteptata.intrare = vechi


def _scrie(cale, date):
	import tempfile
	# BPY2: verifies the destination after preparation and fsync of the temporary file.
	# Include identitatea, ca o inlocuire cu acelasi continut sa nu fie pierduta.
	def citeste():
		try:
			with open(cale, "rb") as f:
				s = os.fstat(f.fileno())
				if not stat.S_ISREG(s.st_mode) or os.path.islink(cale):
					raise OSError("destinatie nesigura")
				return (s.st_ino, s.st_mtime_ns, s.st_ctime_ns, s.st_mode, f.read(MAX_PLAN_TRADUCERE + 1))
		except FileNotFoundError:
			return None
	asteptat = citeste()
	plan = getattr(_scriereAsteptata, "intrare", None)
	if plan is not None and plan[0] == cale and (None if asteptat is None else asteptat[-1]) != plan[1]:
		raise OSError("destinatia nu mai corespunde planului")
	fd, tmp = tempfile.mkstemp(prefix=".hds-py2-", dir=os.path.dirname(cale))
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		try:
			os.chmod(tmp, os.stat(cale).st_mode & 0o7777)
		except OSError:
			os.chmod(tmp, 0o644)
		if citeste() != asteptat:
			raise OSError("destinatie schimbata in timpul scrierii")
		if plan is not None and plan[0] == cale and plan[1] is None:
			# Creation is exclusive even if a source appears after the last check.
			os.link(tmp, cale)
		else:
			os.replace(tmp, cale)
	finally:
		try:
			os.remove(tmp)
		except FileNotFoundError:
			pass


def sintaxaPython2(f, date=None):
	"""True when the file has Python 2 syntax (does not compile in the current Python or under 3.13 grammar): only then is
	all its code translated, with Python 2 splitting"""
	try:
		if date is None:
			with open(f, "rb") as fh:
				date = fh.read(MAX_OCTETI + 1)
		text = _decodeaza(date)[0]
	except (OSError, UnicodeDecodeError):
		return False
	if _compileaza(text, f) is not None:
		return True
	try:
		from Components.HdsPython2 import din_sursa, SURSA
		r = din_sursa(date, f)
		return r is not None and r[0] == SURSA
	except Exception:
		return False


def _ePython2(f, vecine, date=None, memo=None):
	"""True when the .py file is Python 2: it does not compile in the current Python or under 3.13 grammar, imports Python 2 modules,
	reads an undefined old name (numePython2), or imports a neighbor module without a dot (which does not exist as an absolute
	import)"""
	try:
		if date is None:
			with open(f, "rb") as fh:
				date = fh.read(MAX_OCTETI + 1)
		text = _decodeaza(date)[0]
	except (OSError, UnicodeDecodeError):
		return False
	if _compileaza(text, f) is not None:
		return True
	try:
		from Components.HdsPython2 import din_sursa_arbore
		r, arbore = din_sursa_arbore(date, f)
		if r is not None:
			return True
		if arbore is None:
			return False
		if eScriptFisier(date, f, memo):
			return False
		# NB2 (0.7.6): an old name read and undefined (NeoBoot files/devices.py `open = file`): translation only for imports, which
		# puts PRELUDIU in the file
		if _NUME_CANDIDAT.search(date) is not None and numePython2(arbore):
			return True
		v = _ImporturiVecine(vecineDosar(os.path.dirname(f)))
		v.visit(arbore)
		return bool(v.gasite)
	except Exception:
		return False


def importabil(rel):
	"""CM3 (0.7.8): the .py file (path relative to the plugin) can be imported as a module: every folder and file name
	are Python names (not plugin~.py, an editor backup, nor "plugin (2).py" or "x-vechi.py"). Translation is
	all-or-nothing only on files that can be imported: on IPTVupdater 1.5 (report 977353, public package) the
	plugin~.py copy, which no one imports, stopped the translation of the entire plugin at each list read."""
	parti = rel.replace("\\", "/")[:-3].split("/") if rel.endswith(".py") else [""]
	return all(p.isidentifier() and not keyword.iskeyword(p) for p in parti)


def _lasat(cale, rel, motiv):
	"""a file that cannot be imported as a module (importable) and is not translated remains as is; the plugin continues to be translated"""
	_jurnal("%s: %s ramane netradus (nu se importa ca modul): %s" % (_cheie(cale), rel, motiv))


def traduceDosar(cale, timp_maxim=TIMP_MAXIM, tot=None, pauza=0.0, _plan=None):
	"""Keeps authentic virtual modules only while the child prepares the plan."""
	vechi = getattr(_surseRecuperate, "date", {})
	try:
		_surseRecuperate.date = _surseLipsa(cale, _citesteStare()) if _plan is not None else {}
		return _traduceDosar(cale, timp_maxim, tot, pauza, _plan)
	finally:
		_surseRecuperate.date = vechi


def _traduceDosar(cale, timp_maxim=TIMP_MAXIM, tot=None, pauza=0.0, _plan=None):
	"""translates the plugin from the path folder (see header). Returns Result. tot: True = entire plugin (it was seen that it does
	not load in Python 3: it is a Python 2 plugin), None = by plugin.py syntax (the plugin loaded, so its Python 3 part is not touched).
	pauza: seconds to wait before each file after the first (on the check thread, so the interface takes the Python lock)."""
	inceput = time.monotonic()
	if _numaiCompilate(cale):
		return Rezultat(COMPILAT, motiv="plugin.pyo")
	if not motorDisponibil():
		return Rezultat(FARA_MOTOR)
	stare = _citesteStare()
	cheie = _cheie(cale)
	vechi = stare["pluginuri"].get(cheie) or {}
	stiute = (vechi.get("fisiere") or {}) if vechi.get("versiune") == VERSIUNE else {}
	# translations of an older version of the translator: the file that is still that translation is translated again from the original
	# (.py2), only when .py2 is indeed the original tracked (after an opkg update the current file is the original)
	traduse_vechi = (vechi.get("fisiere") or {}) if vechi and vechi.get("versiune") != VERSIUNE else {}
	fisiere = _fisierePy(cale)
	# Recovery is planned only in the isolated child, never on the interface's synchronous path.
	lipsa = getattr(_surseRecuperate, "date", {}) if _plan is not None else {}
	fisiere = sorted(set(fisiere).union(lipsa))
	if len(fisiere) > MAX_FISIERE:
		return Rezultat(PREA_MARE, motiv="%d fisiere .py" % len(fisiere))
	de_scris = []       # (path, original, translated)
	pastrate = {}
	vecine = _moduleVecine(cale)
	memo = {}           # folder -> (modules, programs), once per translation (eScriptFisier)
	# the entire plugin when it does not load at all in Python 3 (it tries) or when plugin.py has Python 2 syntax; otherwise (a Python 3 plugin with a few old files, e.g., a
	# module loaded only when needed) only the old files: those with full Python 2 syntax, those that compile in Python 3 and have
	# only old imports only at imports (NeoBoot files/Harddisk.py: `import Task` on a branch, but `/` is the real division)
	if tot is None:
		intrare_plugin = os.path.join(cale, "plugin.py")
		tot = sintaxaPython2(intrare_plugin, lipsa.get(intrare_plugin))
	for i_fisier, f in enumerate(fisiere):
		if pauza and i_fisier:
			time.sleep(pauza)
		rel = os.path.relpath(f, cale).replace("\\", "/")
		try:
			if f in lipsa:
				date = lipsa[f]
			else:
				with open(f, "rb") as fh:
					date = fh.read(MAX_OCTETI + 1)
		except OSError as exc:
			return Rezultat(NETRADUS, motiv="%s: %s" % (rel, exc))
		if len(date) > MAX_OCTETI:
			if not importabil(rel):
				_lasat(cale, rel, "%d octeti" % len(date))
				continue
			return Rezultat(PREA_MARE, motiv="%s: %d octeti" % (rel, len(date)))
		suma = _suma(date)
		stiut = stiute.get(rel)
		if f not in lipsa and stiut and suma == stiut.get("tradus"):
			pastrate[rel] = stiut          # is our translation; it is not translated a second time
			continue
		actual = None if f in lipsa else date
		din_original = f in lipsa
		tv = traduse_vechi.get(rel)
		if f not in lipsa and tv and suma == tv.get("tradus"):
			try:
				with open(f + "2", "rb") as fh:
					original = fh.read(MAX_OCTETI + 1)
			except OSError:
				original = None
			if original is not None and _suma(original) == tv.get("original"):
				date, din_original = original, True
		iesire = None
		numai_importuri = False
		sari = False
		if not tot and not sintaxaPython2(f, date):
			if not _ePython2(f, vecine, date, memo):
				sari = True
			numai_importuri = True
		if not sari:
			try:
				text, codare, cookie = _decodeaza(date)
			except UnicodeDecodeError as exc:
				if not importabil(rel):
					_lasat(cale, rel, exc)
					continue
				return Rezultat(NETRADUS, motiv="%s: %s" % (rel, exc))
			nou, eroare = traduceText(text, f, numai_importuri, memo)
			if eroare is not None:
				if not importabil(rel):
					_lasat(cale, rel, "randul %s: %s" % (eroare[0], eroare[1]))
					continue
				return Rezultat(NETRADUS, motiv="%s, randul %s: %s" % (rel, eroare[0], eroare[1]))
			if time.monotonic() - inceput > timp_maxim:
				return Rezultat(NETRADUS, motiv="timpul (%d s)" % timp_maxim, secunde=time.monotonic() - inceput)
			if not (nou == text or (nou == text + "\n" and not text.endswith("\n"))):
				nou = _faraCookieStrain(nou, codare, cookie)
				try:
					iesire = nou.encode(codare)
				except (UnicodeEncodeError, LookupError):
					iesire = _faraCookieStrain(nou, "utf-8", False).encode("utf-8")
		if iesire is None or iesire == date:
			if not din_original:
				continue
			iesire = date               # the original has nothing left to translate: it is put back
		if iesire == actual:
			pastrate[rel] = {"original": _suma(date), "tradus": suma}
			continue
		de_scris.append((f, rel, date, iesire))
	secunde = time.monotonic() - inceput
	if _plan is not None:
		# BPY1: the child prepares the translation, without writes to the plugin or STARE.
		_plan.update(de_scris=de_scris, pastrate=pastrate, vechi=bool(traduse_vechi), secunde=secunde)
		return Rezultat(TRADUS if de_scris else (DEJA if pastrate else NIMIC),
			fisiere=len(de_scris), secunde=secunde, detalii=[v[1] for v in de_scris])
	if not de_scris:
		if traduse_vechi and pastrate:
			# the old translation was already the current one: remembered with the new version (no longer checked at each startup)
			_punePlugin(cheie, {"stare": TRADUS, "versiune": VERSIUNE, "cand": int(time.time()),
				"secunde": round(secunde, 2), "fisiere": pastrate})
		return Rezultat(DEJA if pastrate else NIMIC, secunde=secunde)
	# everything has been translated and compiles: only now is something written
	scrise = []
	try:
		for f, rel, original, iesire in de_scris:
			_scrie(f + "2" if f.endswith(".py") else f + SUFIX_ORIGINAL, original)
			_scrie(f, iesire)
			_stergeCompilate(f)
			scrise.append(rel)
			pastrate[rel] = {"original": _suma(original), "tradus": _suma(iesire)}
	except OSError as exc:
		# restored what was already written: the plugin remains as it was
		for f, rel, original, _i in de_scris:
			if rel in scrise:
				try:
					_scrie(f, original)
				except OSError:
					pass
		return Rezultat(NETRADUS, motiv="scrierea: %s" % exc, secunde=secunde)
	_punePlugin(cheie, {"stare": TRADUS, "versiune": VERSIUNE, "cand": int(time.time()), "secunde": round(secunde, 2),
		"fisiere": pastrate})
	for rel in scrise:
		_jurnal("%s: fisier convertit: %s" % (cheie, rel))
	return Rezultat(TRADUS, fisiere=len(scrise), secunde=secunde, detalii=scrise)


def _stergeCompilate(f):
	"""<name>.pyc / <name>.pyo next to a rewritten .py file: compiled from the previous text (on the receiver they sit next to the source
	and would continue to load in place of the new text); Python recreates them from the current text"""
	for ext in (".pyc", ".pyo"):
		try:
			os.remove(f[:-3] + ext)
		except OSError:
			pass


def puneOriginalele(cale, _cerere=None, _nativ=None):
	"""Redoes only its own unchanged translations. Returns the number of files."""
	cerere = _cerere or {"anulat": threading.Event(), "asteapta": anuleazaTraducerea(cale)}
	for activa in cerere["asteapta"]:
		if not activa["gata"].wait(2):
			_jurnal("originalele asteapta oprirea scrierii traducerii")
			return 0
	cheie = _cheie(cale)
	scrise = []
	with _lacatStare:
		stare = _citesteStare()
		intrare_veche = stare["pluginuri"].get(cheie)
		if not intrare_veche or cerere["anulat"].is_set():
			return 0
		if _nativ is None and intrare_veche.get("nativ"):
			_nativ = _nativPastrat(cale)
		ramase = dict(intrare_veche.get("fisiere") or {})
		try:
			for rel, sume in list(ramase.items()):
				if cerere["anulat"].is_set():
					raise OSError("refacerea originalelor a fost anulata")
				f = os.path.join(cale, rel)
				try:
					with open(f, "rb") as fh:
						actual = fh.read()
					with open(f + "2", "rb") as fh:
						original = fh.read()
				except OSError:
					continue
				if _suma(actual) != sume.get("tradus") or _suma(original) != sume.get("original"):
					continue
				_scrieVerificat(f, original, actual)
				scrise.append((f, original, actual))
				ramase.pop(rel)
			if cerere["anulat"].is_set():
				raise OSError("refacerea originalelor a fost anulata")
			if _nativ is not None:
				noua = dict(intrare_veche, stare=NETRADUS, fisiere=ramase,
					nativ=_nativ, versiune_nativa=_semnVersiuneNativa(cale, _nativ))
				stare["pluginuri"][cheie] = noua
			elif ramase:
				noua = dict(intrare_veche, stare=NETRADUS, fisiere=ramase)
				stare["pluginuri"][cheie] = noua
			else:
				noua = None
				stare["pluginuri"].pop(cheie, None)
			if noua != intrare_veche:
				for camp in ("verificate", "semne", "progres"):
					stare.get(camp, {}).pop(cheie, None)
				_scrieStare(stare)
				if _citesteStare()["pluginuri"].get(cheie) != noua:
					raise OSError("starea originalelor nu a fost salvata")
				cerere["schimbat"] = True
		except OSError as exc:
			for f, original, actual in reversed(scrise):
				try:
					_scrieVerificat(f, actual, original)
				except OSError as eroare:
					_jurnal("%s: %s" % (f, eroare))
			_jurnal("originalele nu s-au refacut: %s" % exc)
			return 0
	for f, _original, _actual in scrise:
		_stergeCompilate(f)
	return len(scrise)


_restaurariOriginale = {}


def _dateEroareNativa(exc):
	return {"mesaj": str(exc), "name": getattr(exc, "name", None), "path": getattr(exc, "path", None),
		"hdsAltPython": getattr(exc, "hdsAltPython", None)}


def _eroareNativa(date):
	exc = ImportError(date["mesaj"], name=date.get("name"), path=date.get("path"))
	if date.get("hdsAltPython"):
		exc.hdsAltPython = date["hdsAltPython"]
	return exc


# where the loader searches for a library named without a path ("libx.so.1: cannot open shared object file")
_DOSARE_BIBLIOTECI = ("/lib", "/usr/lib")


def _fisiereNative(cale, nativ):
	"""Files named by the native error: path and the one at the beginning of the text (as in nativNeincarcat).
	A name without a path is searched in the plugin folder and in library folders, never relative to the current folder."""
	if not nativ:
		return []
	m = _NATIV_TEXT.match(nativ.get("mesaj") or "")
	locuri = []
	for f in (nativ.get("path"), m.group(1) if m else None):
		if not f:
			continue
		for loc in [f] if os.path.isabs(f) else [os.path.normpath(os.path.join(d, f)) for d in (cale,) + _DOSARE_BIBLIOTECI]:
			if loc not in locuri:
				locuri.append(loc)
	return locuri


def _semnVersiuneNativa(cale, nativ=None):
	"""Version of sources and binaries, plus the crashed native module (and when it is in another
	folder); read only on the worker thread."""
	h = hashlib.sha256()
	h.update(repr(tuple(sys.version_info[:2])).encode("ascii"))
	for f in _fisiereNative(cale, nativ):
		try:
			s = os.stat(f)
			semn = (s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
		except OSError:
			semn = None
		h.update(repr(("nativ", f, semn)).encode("utf-8", "surrogateescape"))
	for rad, dosare, fisiere in os.walk(cale):
		dosare[:] = sorted(d for d in dosare if d != "__pycache__")
		for nume in sorted(fisiere):
			if not (nume.endswith((".py", ".py2")) or _fisierNativ(nume)):
				continue
			f = os.path.join(rad, nume)
			s = os.stat(f)
			h.update(repr((os.path.relpath(f, cale), s.st_ino, s.st_size,
				s.st_mtime_ns, s.st_ctime_ns)).encode("utf-8", "surrogateescape"))
	return h.hexdigest()


def _nativPastrat(cale):
	"""The native reason remains valid only for the restored version."""
	e = intrare(cale) or {}
	if e.get("nativ") and e.get("versiune_nativa") == _semnVersiuneNativa(cale, e["nativ"]):
		return e["nativ"]
	return None


def _cereOriginalele(cale, exc):
	"""Upon a crashed native import, only the request is placed in memory on the interface."""
	cheie = _cheie(cale)
	with _lacat:
		if _inchideTraducerile or cheie in _restaurariOriginale:
			return
		asteapta = anuleazaTraducerea(cale)
		cerere = {"anulat": threading.Event(), "asteapta": asteapta, "nativ": _dateEroareNativa(exc)}
		_restaurariOriginale[cheie] = cerere
	fir = _FirVerificare()
	fir.originale = (cale, cheie, cerere)
	try:
		_pornesteFir(_refaceOriginalele, fir)
	except Exception:
		with _lacat:
			_restaurariOriginale.pop(cheie, None)
		raise
	_pornestePompa()


def _cereOriginaleleCadere(cale):
	"""TRD6: the translation requested after a crash caused the plugin to no longer load: originals back on a worker thread, then the
	"no sign" verdict for the redone files, so the background check does not translate it again in a loop. On the interface, only
	the request in memory."""
	cheie = _cheie(cale)
	with _lacat:
		if _inchideTraducerile or cheie in _restaurariOriginale:
			return
		cerere = {"anulat": threading.Event(), "asteapta": [], "nativ": None, "cadere": True}
		_restaurariOriginale[cheie] = cerere
	fir = _FirVerificare()
	fir.originale = (cale, cheie, cerere)
	try:
		_pornesteFir(_refaceOriginalele, fir)
	except Exception as exc:
		with _lacat:
			_restaurariOriginale.pop(cheie, None)
		_jurnal("originalele dupa cadere nu s-au cerut: %r" % (exc,))
		return
	_pornestePompa()


def _refaceOriginalele(fir):
	"""Redoing on the worker thread; the pump pushes the result to the interface."""
	cale, cheie, cerere = fir.originale
	try:
		for activa in cerere["asteapta"]:
			while not activa["gata"].wait(0.1):
				if cerere["anulat"].is_set():
					return
		cerere["asteapta"] = []
		puneOriginalele(cale, _cerere=cerere, _nativ=cerere["nativ"])
		if cerere.get("cadere") and cerere.get("schimbat") and not cerere["anulat"].is_set():
			_tineMinteVerdict(cheie, semnatura(cale), None)
		with _lacat:
			if cerere.get("schimbat") and not cerere["anulat"].is_set() and not _inchideTraducerile:
				_fundal["gasite"].append(cheie)
	except Exception as exc:
		_jurnal("originalele nu s-au refacut: %r" % (exc,))
	finally:
		with _lacat:
			if _restaurariOriginale.get(cheie) is cerere:
				_restaurariOriginale.pop(cheie, None)
		fir.terminat()


# ---------------------------------------------------------------- link with plugin loading

def _pluginImagine(categorie, nume):
	try:
		from Components.HdsPluginExtern import PLUGINURI_IMAGINE
		return "%s/%s" % (categorie, nume) in PLUGINURI_IMAGINE
	except Exception:
		return categorie == "Extensions" and nume.startswith("Hds")


def _scoateModulele(prefix, cale=None):
	import types
	for n, m in list(sys.modules.items()):
		fisier = m.__dict__.get("__file__") if isinstance(m, types.ModuleType) else None
		if not (n == prefix or n.startswith(prefix + ".") or
			(cale is not None and isinstance(fisier, str) and _subDosar(fisier, cale))):
			continue
		sys.modules.pop(n, None)
	try:
		import importlib
		importlib.invalidate_caches()
	except Exception:
		pass


class _ImporturiVecine(ast.NodeVisitor):
	"""imports without dots of neighbor modules in the plugin (Python 2's implicit relative import), outside a try or an if
	(there it is usually the fallback for the other version)"""

	def __init__(self, vecine):
		self.vecine = vecine
		self.gasite = []

	def visit_Module(self, nod):
		# The author explicitly requested absolute imports, including in Python
		# 2. Old imports and Python 2 syntax are checked separately.
		if any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and
			any(a.name == "absolute_import" for a in n.names) for n in nod.body):
			return
		self.generic_visit(nod)

	def _nimic(self, _nod):
		pass

	visit_Try = _nimic
	if hasattr(ast, "TryStar"):
		visit_TryStar = _nimic

	def visit_If(self, nod):
		# an if on version (sys.version_info, PY2/PY3, six) is a fallback for the other version; any other if is investigated
		test = ast.dump(nod.test)
		if "version" in test or "PY2" in test or "PY3" in test or "six" in test:
			return
		self.generic_visit(nod)

	def _vezi(self, nume):
		sus = (nume or "").split(".", 1)[0]
		if sus in self.vecine and _absolutLipsa(sus):
			self.gasite.append(sus)

	def visit_Import(self, nod):
		for a in nod.names:
			self._vezi(a.name)

	def visit_ImportFrom(self, nod):
		if not nod.level:
			self._vezi(nod.module)


_absolute = {}


def _absolutLipsa(nume):
	"""True when `import name` (absolute) finds nothing in Python 3: then a neighbor module with the same name is the implicit relative import"""
	if nume not in _absolute:
		try:
			import importlib.util
			_absolute[nume] = nume in sys.builtin_module_names or importlib.util.find_spec(nume) is None
		except (ImportError, ValueError, AttributeError):
			_absolute[nume] = True
		if nume == "__init__":
			_absolute[nume] = True
	return _absolute[nume]


# source check rules (semneStatice): increases when the check sees new signs. 2 (0.7.6, NB2): old names read and undefined
# (numePython2). Other than VERSIUNE: does not translate anything from originals again, only re-checks. 3 (DAB0712A): programs launched by
# a neighbor and what they import do not have implicit relative import; the one-time re-check also restores the absolute imports
# of programs translated before (refaProgrameleTraduse, PantaSatDAB, PantaSatNIP).
VERSIUNE_SEMNE = 3


def semnatura(cale):
	"""sum of names, sizes, and timestamps of the plugin's .py files (without reading them): changes at any update"""
	h = hashlib.sha256()
	# NB2 (0.7.6): the version of source check rules enters the signature: a plugin verified clean with the previous rules
	# ("verified" in STARE) is checked again once after the image update (on the check thread), with the new rules
	h.update(b"semne %d\n" % VERSIUNE_SEMNE)
	for f in _fisierePy(cale)[:MAX_FISIERE + 1]:
		try:
			s = os.stat(f)
		except OSError:
			continue
		h.update(("%s\0%d\0%d\n" % (os.path.relpath(f, cale), s.st_size, s.st_mtime_ns)).encode("utf-8", "surrogateescape"))
	return h.hexdigest()


# text forms that can be Python 2 (filter before analysis; a match is not a sign, only a reason for analysis): print without
# parentheses, except X, e:, `x`, <>, 0777, ur'', exec without parentheses, raise X, y, tabs mixed with spaces
_CANDIDAT = re.compile(br"^[ \t]*print(?:[ \t]+[^\s(=.]|[ \t]*$)|except[ \t]+[^:\n#]+,[ \t]*\w+[ \t]*:|`|<>|"
	br"(?<![\w.:\"'%-])0[0-7]{2,}(?![\w.:])|"
	br"\b[uU][rR]['\"]|^[ \t]*exec[ \t]+[^\s(=]|^[ \t]*raise[ \t]+[\w.]+[ \t]*,|^(?: +\t|\t+ )", re.M)

# Strings and comments are not code. The expression also includes Python 2 ur''
# strings, which Python 3's tokenize sees as a name ur followed by STRING.
_TEXT_FARA_COD = re.compile(br"(?P<ur>\b[uU][rR])?(?P<format>\b(?:[fF][rR]?|[rR][fF]))?(?:\"\"\"(?:\\[\s\S]|(?!\"\"\")[^\\])*(?:\"\"\"|\Z)|"
	br"'''(?:\\[\s\S]|(?!''')[^\\])*(?:'''|\Z)|"
	br'"(?:\\[\s\S]|[^"\\\r\n])*"|\'(?:\\[\s\S]|[^\'\\\r\n])*\')|\#[^\r\n]*')


def _numaiCod(date):
	"""Masks string content and comments, keeping lines and ur."""
	def ascunde(m):
		s = m.group()
		if m.group("format"):
			return _codSirFormatat(s)
		nou = re.sub(br"[^\r\n]", b" ", s)
		if m.group("ur"):
			return s[:3] + nou[3:]
		# A string operand must remain visible for print/exec without parentheses.
		if not s.startswith(b"#"):
			return b"x" + nou[1:]
		return nou
	return _TEXT_FARA_COD.sub(ascunde, date)


def _codSirFormatat(s):
	"""In f-string only expressions are code, not the displayed text."""
	import tokenize
	if not hasattr(tokenize, "FSTRING_START"):
		return s  # Older Python: conservative filter, no missed signs.
	text = s.decode("latin-1")
	randuri = text.splitlines(True)
	offset = [0]
	for r in randuri:
		offset.append(offset[-1] + len(r))
	nou = bytearray(re.sub(br"[^\r\n]", b" ", s))
	try:
		for t in tokenize.generate_tokens(io.StringIO(text).readline):
			if t.type in (tokenize.NAME, tokenize.NUMBER, tokenize.OP, tokenize.ERRORTOKEN):
				a, b = offset[t.start[0] - 1] + t.start[1], offset[t.end[0] - 1] + t.end[1]
				nou[a:b] = s[a:b]
	except (tokenize.TokenError, IndentationError, IndexError):
		return s
	return bytes(nou)


TIMP_DEPASIT = ("", "timpul")   # source check stopped by time (not finished)


def semneStatice(cale, timp_maxim=30.0, de_la=0, la_pas=None, pauza=0.0):
	"""(file, reason) when the plugin source shows Python 2 code that does not crash on import (in functions): Python 2 syntax under
	3.13 grammar (Python 3.14 gets `except X, e:` back, with a different meaning), imports of modules removed from Python 3,
	implicit relative imports, old names read and undefined (NB2: "nume Python 2 file"); otherwise None; TIMP_DEPASIT when it stopped
	at timp_maxim. Read and analysis only, nothing run. HDSatelit
	0.7.6 (FRZ, report 2150): de_la = how many files (in the order of _fisierePy) are already verified without a sign, from a
	previous read stopped by time: they are skipped; la_pas(n) is called after each file verified without a sign (n = how many are
	done), so progress is remembered; pauza (seconds) after each analyzed file, when running on the check thread: the Python lock
	reaches the interface thread between two files."""
	try:
		from Components.HdsPython2 import din_sursa_arbore
	except Exception:
		return None
	inceput = time.monotonic()
	fisiere = _fisierePy(cale)
	if len(fisiere) > MAX_FISIERE:
		return None
	vecine = _moduleVecine(cale)
	# cheap filter (measured on the test receiver: full analysis of 14 plugins took 43 s on ARM): a file is analyzed only when its
	# text has a form that can be Python 2 or an import of a neighbor module or a Python 2 module
	try:
		from Components.HdsPython2 import MODULE_PY2
	except Exception:
		MODULE_PY2 = frozenset()
	nume_imp = sorted(n for n in (set(vecine) | set(MODULE_PY2)) if re.match(r"^\w+$", n))
	imp = re.compile(br"^[ \t]*(?:from|import)[ \t]+(?:" + b"|".join(re.escape(n.encode("ascii", "ignore")) for n in nume_imp) +
		br")\b|\burllib\.(?:urlopen|urlencode|quote|unquote|urlretrieve)\b|^[ \t]*from[ \t]+urllib[ \t]+import", re.M) if nume_imp else None
	vecine_dosar = {}       # folder -> vecineDosar(folder), once per check (before: at each file with imports)
	memo = {}               # folder -> (modules, programs), once per check (eScriptFisier)
	for i, f in enumerate(fisiere):
		if i < de_la:
			continue
		if i > de_la and la_pas is not None:
			la_pas(i)
		if time.monotonic() - inceput > timp_maxim:
			return TIMP_DEPASIT
		try:
			with open(f, "rb") as fh:
				date = fh.read(MAX_OCTETI + 1)
		except OSError:
			continue
		if len(date) > MAX_OCTETI:
			continue
		cod = _numaiCod(date)
		forma = _CANDIDAT.search(cod) is not None
		importuri = imp is not None and imp.search(cod) is not None
		nume_vechi = _NUME_CANDIDAT.search(cod) is not None
		if not (forma or importuri or nume_vechi):
			continue
		rel = os.path.relpath(f, cale).replace("\\", "/")
		r, arbore = din_sursa_arbore(date, f)
		if pauza:
			time.sleep(pauza)
		if r is not None:
			return rel, "%s %s" % r
		if not (importuri or nume_vechi) or arbore is None:
			continue
		try:
			if eScriptFisier(date, f, memo):
				continue
			# NB2 (0.7.6): old name read and undefined (NeoBoot files/devices.py `open = file`), from the same tree
			n = numePython2(arbore) if nume_vechi else None
			if n:
				return rel, "nume Python 2 %s" % n
			if not importuri:
				continue
			dosar = os.path.dirname(f)
			if dosar not in vecine_dosar:
				vecine_dosar[dosar] = vecineDosar(dosar)
			v = _ImporturiVecine(vecine_dosar[dosar])
			v.visit(arbore)
		except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError, UnicodeError):
			continue
		if v.gasite:
			return rel, "import relativ implicit %s" % v.gasite[0]
	return None


# how much the source check can take in one plugin list read, when running on the thread that reads the list (FUNDAL False): measured
# on the test receiver ~0.1 s per file; what doesn't fit is checked at the next read, from where it left off (STARE "progres")
BUGET_CITIRE_S = 20.0
_buget = {"ramas": BUGET_CITIRE_S}

# HDSatelit 0.7.6 (FRZ, reports 2150 and 2136, Uno 4K SE and SF8008, 0.7.5): the source check held the interface thread for 20.2 s and
# 22.1 s (ast.parse <- Ipkg.cmdFinished: after each opkg from Extensions the plugin list is read again) and 21.4 s at startup ("TiviMateE2
# (import)"): the entire 20 s budget, at EACH read, because a large plugin doesn't finish within the budget, the signature wasn't written
# and the check started from the first file. Now: on the receiver (FUNDAL) the check runs on a worker thread, after reading; progress
# is remembered in STARE ("progres", on signature); the found sign is remembered ("semne") and the list is read again on the interface
# thread, where translation and re-import work as before. FUNDAL False (old tests on PC): check on the spot, with the budget.
FUNDAL = True
INTARZIERE_FUNDAL_S = 60.0        # the thread waits this much before the first plugin (interface startup takes 40-50 s on ARM)
PAUZA_FUNDAL_S = 0.1              # after each analyzed file (~0.1 s): the Python lock is half the time with the interface
TIMP_FUNDAL_S = 600.0             # a plugin on the worker thread; what remains is resumed from where it left off, at the next
# read FRZ 0.7.7 (tester package 2445, Vu+ Uno 4K SE 0.7.6: 18,2 s in ast.parse <- HdsPython2.din_sursa_arbore <- pump): after a sign found in
# the background, dupaImport translated the plugin (an analysis and fissix on each file, ~400 at IPTVplayer) ON THE INTERFACE THREAD, in the read
# requested by the pump. Now the translation is done on the verification thread as well, with a pause between files and its time (the clock
# runs even in pauses and while the thread waits for the lock, so longer than TIMP_MAXIM); on the interface thread remain the removal of
# modules and the re-import of the translated plugin (same cost as importing it at boot).
TIMP_TRADUCERE_FUNDAL_S = 900.0
PAS_PROGRES_S = 5.0               # progress is written to STATE at most once every so many seconds
PAS_POMPA_MS = 2000               # the clock on the interface thread that monitors signs found in the background
NICE_FUNDAL = 10
_fundal = {"fir": None, "acum": None, "coada": [], "gasite": [], "pompa": None, "traduse": {}}
# FRD (package 2206: 6.7 s in signature <- ActionMap.action): a plugin's signature (os.walk and one stat per .py, up
# to 401) is done only on the verification thread; it remains here, in process memory, key -> (light sign, signature).
# The light sign is the stat of plugin.py (inode, size, time): opkg overwrites all package files on any install
# or update, so plugin.py too. A file changed manually without plugin.py is detected at the next interface boot.
_semnaturi = {}
_citireInitiala = True
_firRecuperare = None
_recuperariVazute = {}


def _radacinaPluginuri():
	from Tools.Directories import SCOPE_PLUGINS, resolveFilename
	return os.path.abspath(resolveFilename(SCOPE_PLUGINS))


def _lucrareExtensiiActiva():
	# Only the memory of an already loaded manager; no import or opkg work here.
	modul = sys.modules.get("Components.HdsExtensiiLucru")
	lucrare = getattr(modul, "STARE", {}).get("lucrare")
	return getattr(lucrare, "faza", None) == "lucru"


def _recupereazaMizou(radacina, fir):
	"""Only the package manifest can authenticate files outside translation history."""
	cale = os.path.join(radacina, "Extensions", "Mizou1984Store")
	if not os.path.isfile(os.path.join(cale, "plugin.py2")) or all(os.path.lexists(os.path.join(cale, n))
			for n in ("plugin.py", "__init__.py", "plugin.png", "auto_updater.sh")):
		return
	cheie = _cheie(cale)

	def oprit():
		return (_inchideTraducerile or fir.oprit.is_set() or cheie in _anulateTraducere or
			_lucrareExtensiiActiva())

	try:
		from Components import HdsExtensiiLucru as L
		if cheie != _cheie(_c("/" + L.MIZOU_BAZA)) or oprit():
			return
		refacut = L.recupereazaMizouInstalat(RADACINA or "/", oprit)
		if refacut is None:
			return
		if refacut:
			with _lacat:
				if not oprit() and cheie not in _fundal["gasite"]:
					_fundal["gasite"].append(cheie)
	except Exception as exc:
		_jurnal("Mizou: recuperare incompleta (%s)" % type(exc).__name__)
	# Do not let the generic translator publish just the entry point after a failure.
	return cheie


def _cautaSurseLipsa(fir):
	"""Inventory of own history, without scanning or reading STATE on the interface thread."""
	global _firRecuperare
	try:
		if INTARZIERE_FUNDAL_S:
			# Event allows closing without leaving a thread asleep for a minute.
			if fir.oprit.wait(INTARZIERE_FUNDAL_S):
				return
		if _lucrareExtensiiActiva():
			return
		radacina = _radacinaPluginuri()
		gestionat = _recupereazaMizou(radacina, fir)
		if _lucrareExtensiiActiva() or fir.oprit.is_set():
			return
		stare = _citesteStare()
		for cheie, e in list(stare["pluginuri"].items()):
			with _lacat:
				if _inchideTraducerile or fir.oprit.is_set():
					return
				if cheie == gestionat or cheie in _anulateTraducere:
					continue
			if not isinstance(cheie, str) or not isinstance(e, dict):
				continue
			cale = os.path.abspath(cheie)
			rel = os.path.relpath(cale, radacina).replace("\\", "/").split("/")
			if len(rel) != 2 or not all(p.isidentifier() and not keyword.iskeyword(p) for p in rel):
				continue
			if _pluginImagine(*rel) or not os.path.isdir(cale):
				continue
			if not _surseLipsa(cale, stare):
				continue
			# The same refusal does not trigger a loop of re-reads. The engine or a new source invalidates it immediately.
			import importlib.util
			motor = importlib.util.find_spec(MOTOR)
			amprenta = (_amprentaTraducere(cale), e, bool(motor), PYTHON3)
			vazut = _recuperariVazute.get(cheie)
			if vazut is not None and vazut[0] == amprenta and time.monotonic() - vazut[1] < 30:
				continue
			_recuperariVazute[cheie] = (amprenta, time.monotonic())
			with _lacat:
				if cheie not in _anulateTraducere and not fir.oprit.is_set():
					_cereVerificarea(rel[0], rel[1], cale, cheie, None)
	except Exception as exc:
		_jurnal("inventarul surselor generate lipsa: %r" % (exc,))
	finally:
		with _lacat:
			if _firRecuperare is fir:
				_firRecuperare = None
		fir.terminat()


def _semnUsor(st):
	return (getattr(st, "st_ino", 0), st.st_size, st.st_mtime_ns)


def incepeCitirea():
	"""From Components/PluginComponent.py, at the start of each plugin list read: the verification budget from the source"""
	global _citireInitiala, _firRecuperare
	# Keep the read phase: firstRun becomes False before the child finishes.
	componenta = sys.modules.get("Components.PluginComponent")
	_citireInitiala = bool(getattr(getattr(componenta, "plugins", None), "firstRun", False))
	_buget["ramas"] = BUGET_CITIRE_S
	if FUNDAL and PROCES:
		fir = None
		with _lacat:
			if not _inchideTraducerile and _firRecuperare is None:
				fir = _FirVerificare()
				fir.oprit = threading.Event()
				_firRecuperare = fir
		if fir is not None:
			try:
				_pornesteFir(_cautaSurseLipsa, fir)
			except Exception as exc:
				with _lacat:
					if _firRecuperare is fir:
						_firRecuperare = None
				fir.terminat()
				_jurnal("inventarul recuperarii nu a pornit: %r" % (exc,))
		_pornestePompa()


def _progres(stare, cheie, sem):
	"""how many plugin files are already verified without a sign (for the same signature), otherwise 0"""
	p = (stare.get("progres") or {}).get(cheie) or {}
	try:
		return int(p.get("fisiere", 0)) if p.get("sem") == sem else 0
	except (TypeError, ValueError):
		return 0


def _tineMinteProgres(cheie, sem, n):
	def schimba(stare):
		stare.setdefault("progres", {})[cheie] = {"sem": sem, "fisiere": int(n)}
		return True
	_actualizeaza(schimba)


def _tineMinteVerdict(cheie, sem, semn):
	"""None sign: plugin is clean (verified); otherwise the found sign, until translation (signs). Progress is ignored."""
	def schimba(stare):
		stare.setdefault("progres", {}).pop(cheie, None)
		if semn is None:
			stare.setdefault("verificate", {})[cheie] = sem
			stare.setdefault("semne", {}).pop(cheie, None)
		else:
			stare.setdefault("semne", {})[cheie] = {"sem": sem, "semn": [semn[0], semn[1]]}
		return True
	_actualizeaza(schimba)


def _semnPastrat(stare, cheie, sem):
	"""the sign found by the verification thread for the same signature, as a tuple, otherwise None"""
	g = (stare.get("semne") or {}).get(cheie) or {}
	if g.get("sem") != sem:
		return None
	s = g.get("semn") or ["?", "?"]
	return (str(s[0]), str(s[1] if len(s) > 1 else ""))


def _verificaPeLoc(categorie, nume, cale, cheie, sem, stare):
	"""verification on the thread reading the list (BACKGROUND False), within the read budget, resumed from where it left off"""
	if _buget["ramas"] <= 0:
		# this read's budget is exhausted (first boot after update, many plugins): the plugin is verified at the next read
		return TIMP_DEPASIT
	gata = [_progres(stare, cheie, sem)]
	t0 = time.monotonic()
	semn = semneStatice(cale, timp_maxim=max(1.0, _buget["ramas"]), de_la=gata[0], la_pas=lambda n: gata.__setitem__(0, n))
	durata = time.monotonic() - t0
	_buget["ramas"] -= durata
	if durata > 0.5:
		_jurnal("%s/%s: verificarea din sursa %.1f s" % (categorie, nume, durata))
	if semn is TIMP_DEPASIT:
		_tineMinteProgres(cheie, sem, gata[0])
	return semn


def _ePrincipal():
	return threading.current_thread() is threading.main_thread()


NUME_FIR = "HdsPython2Verificare"


class _FirVerificare(object):
	"""Verification thread handle (instead of threading.Thread): runs until the end of _work; join and is_alive without
	the thread lock (MI8)."""
	name = NUME_FIR

	def __init__(self):
		self._gata = threading.Event()

	def is_alive(self):
		return not self._gata.is_set()

	def join(self, timeout=None):
		self._gata.wait(timeout)

	def terminat(self):
		self._gata.set()


def _pornesteFir(tinta, fir):
	"""New thread without waiting for its start: threading.Thread.start waits for the new thread to receive the Python lock, and while
	another thread holds it, the interface hangs (FRD, like HdsStareOsd.Reader). Probes can replace it."""
	_fire_joase.start_new_thread(tinta, (fir,))


def _cereVerificarea(categorie, nume, cale, cheie, sem, usor=None, reia=False):
	"""puts the plugin in the verification thread queue (once) and starts the thread, if it's not running. sem None: signature is found by the
	thread (FRD), with the light sign `usor` for the _signatures memory. The thread starts without threading.Thread.start (MI8: start was
	waiting for the Python lock, once per list read when the thread wasn't running)."""
	fir_nou = None
	with _lacat:
		if _inchideTraducerile:
			return
		if ((_fundal["acum"] == cheie and not reia) or any(c[3] == cheie for c in _fundal["coada"])
			or cheie in _proceseTraducere or cheie in _publicariTraducere
			or cheie in _validariTraducere or cheie in _publicariGata):
			return
		_anulateTraducere.discard(cheie)
		_fundal["coada"].append((categorie, nume, cale, cheie, sem, usor))
		fir = _fundal["fir"]
		if fir is None or not fir.is_alive():
			fir_nou = _FirVerificare()
			_fundal["fir"] = fir_nou
	if fir_nou is not None:
		try:
			_pornesteFir(_lucreaza, fir_nou)
		except Exception as e:
			_jurnal("firul verificarii nu a pornit: %r" % (e,))
			with _lacat:
				if _fundal["fir"] is fir_nou:
					_fundal["fir"] = None
			fir_nou.terminat()
	_pornestePompa()


def _lucreaza(fir=None):
	"""verification thread: plugins from the queue, one by one; nothing from enigma (only files and STATE)"""
	try:
		try:
			threading.current_thread().name = NUME_FIR
		except Exception:
			pass
		try:
			os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), NICE_FUNDAL)
		except (AttributeError, OSError):
			pass
		if INTARZIERE_FUNDAL_S > 0 and not any(len(c) < 3 for c in list(_cereriCadere.values())):
			# TRD6: after a runtime crash the user waits for the translated plugin; the wait is only for the interface boot
			time.sleep(INTARZIERE_FUNDAL_S)
		while True:
			with _lacat:
				if not _fundal["coada"]:
					if _fundal["fir"] is fir or fir is None:
						_fundal["fir"] = None
					_fundal["acum"] = None
					return
				categorie, nume, cale, cheie, sem, usor = _fundal["coada"].pop(0)
				_fundal["acum"] = cheie
			try:
				_verificaInFundal(categorie, nume, cale, cheie, sem, usor)
			except Exception as e:
				_jurnal("%s/%s: verificarea din fundal a cazut: %r" % (categorie, nume, e))
	finally:
		if fir is not None:
			with _lacat:
				if _fundal["fir"] is fir:
					_fundal["fir"] = None
			fir.terminat()


def _verificaInFundal(categorie, nume, cale, cheie, sem, usor=None):
	with _lacat:
		if _inchideTraducerile or cheie in _anulateTraducere:
			return
		cerere_import = _cereriImportTraducere.pop(cheie, None)
		cerere_cadere = _cereriCadere.pop(cheie, None)
	if cerere_cadere is not None and cerere_import is None:
		# TRD6: crash "python2" at runtime: the whole plugin, and files that compile in Python 3 (traduceDupaCadere)
		if not motorDisponibil():
			# without python3-fissix the request remains (and the promised message); first the FARA_MOTOR result reaches dupaImport,
			# which requests the engine (Components/HdsModuleLipsa.py); the list reading after installation starts from here, without
			# another crash. Subsequent passes without the engine publish nothing (no loop list readings).
			with _lacat:
				if not _inchideTraducerile and cheie in _cadereAnunt:
					_cereriCadere[cheie] = cerere_cadere[:2] + ("motor",)
					if len(cerere_cadere) < 3:
						_fundal["traduse"][cheie] = (Rezultat(FARA_MOTOR), cerere_cadere[:2])
						_fundal["gasite"].append(cheie)
			return
		# the plugin loaded in Python 3: current rule (all=None), so its Python 3 files remain untouched
		_jurnal("%s/%s: cadere Python 2 la rulare (%s): traduc partile vechi ale pluginului" % (categorie, nume, cerere_cadere[1]))
		_traduceInFundal(categorie, nume, cale, cheie, cerere_cadere[:2])
		return
	nativ = _nativPastrat(cale)
	if nativ is not None:
		with _lacat:
			if cerere_import is not None and not _inchideTraducerile and cheie not in _anulateTraducere:
				_importuriDeActivat.discard(cheie)
				_fundal["traduse"][cheie] = (Rezultat("nativ_incompatibil", detalii=nativ), None)
				_fundal["gasite"].append(cheie)
		return
	# A directory with only plugin.py2 does not reach import. Consistent history is the proof,
	# not the import exception nor the simple presence of a copy with the .py2 suffix.
	if PROCES and not _lucrareExtensiiActiva() and _surseLipsa(cale, _citesteStare()):
		_jurnal("%s/%s: refac numai sursele generate lipsa; integritatea fisierelor auxiliare ramane neverificata" %
			(categorie, nume))
		_traduceInFundal(categorie, nume, cale, cheie, ("plugin.py", "sursa generata lipsa"))
		return
	if cerere_import is not None:
		e = intrare(cale)
		vechi = bool(e and e.get("stare") == TRADUS and e.get("versiune") != VERSIUNE)
		semn = vechi or semnPython2(cerere_import[2], cale)
		if not semn and cerere_import[4] is None:
			with _lacat:
				_importuriDeActivat.discard(cheie)
			return
		_traduceInFundal(categorie, nume, cale, cheie, cerere_import[:2], echec=cerere_import[2],
			importa=cerere_import[3], verificat=cerere_import[4], forteaza=bool(semn))
		return
	proaspata = semnatura(cale)
	if proaspata != sem:
		# FRD: signature is found here, not on the thread reading the list (None sign: first time; other: plugin changed since
		# request, and a .py changed without plugin.py); memory is rebuilt, then what STATE knows for the current signature
		sem = proaspata
		with _lacat:
			_semnaturi[cheie] = (usor, sem)
		stare = _citesteStare()
		if stare.get("verificate", {}).get(cheie) == sem:
			return
	else:
		stare = _citesteStare()
	# DAB0712A: programs translated before with `from . import` (plugin loads, only the program crashed): absolute imports restored;
	# written files change the signature, and verification proceeds with the new signature
	if ((stare.get("pluginuri") or {}).get(cheie) or {}).get("stare") == TRADUS and refaProgrameleTraduse(cale):
		sem = semnatura(cale)
		with _lacat:
			_semnaturi[cheie] = (usor, sem)
		stare = _citesteStare()
	semn = _semnPastrat(stare, cheie, sem)
	if semn is not None:
		# sign found before (another read, another interface boot): translation still here (FRZ 0.7.7)
		_traduceInFundal(categorie, nume, cale, cheie, semn)
		return
	gata = [_progres(stare, cheie, sem)]
	scris = [time.monotonic()]

	def la_pas(n):
		gata[0] = n
		if time.monotonic() - scris[0] >= PAS_PROGRES_S:
			scris[0] = time.monotonic()
			_tineMinteProgres(cheie, sem, n)

	t0 = time.monotonic()
	in_proces, semn = _semneInProces(cale, TIMP_FUNDAL_S, gata[0], la_pas)
	with _lacat:
		if _inchideTraducerile or cheie in _anulateTraducere:
			return
	if not in_proces:
		semn = semneStatice(cale, timp_maxim=TIMP_FUNDAL_S, de_la=gata[0], la_pas=la_pas, pauza=PAUZA_FUNDAL_S)
	durata = time.monotonic() - t0
	if durata > 0.5:
		_jurnal("%s/%s: verificarea din sursa (in fundal%s) %.1f s" % (categorie, nume, ", proces separat" if in_proces else "",
			durata))
	if semn is TIMP_DEPASIT:
		_tineMinteProgres(cheie, sem, gata[0])
		return
	if semnatura(cale) != sem:
		return
	_tineMinteVerdict(cheie, sem, semn)
	if semn is not None:
		_jurnal("%s/%s: cod de Python 2 in %s (%s), gasit in fundal: il traduc tot aici" % (categorie, nume, semn[0], semn[1]))
		_traduceInFundal(categorie, nume, cale, cheie, semn)


# PLG 0.7.7 (measured on test Octagon SF8008, with GT IPTV Player Pro 1.9.4 installed): ast.parse is a C call that holds the Python
# lock while analyzing. On the verification thread, GTI's large files (main.py 376 KB: 1.79 s on ARM, 4 more over 1 s) stopped
# the interface thread 8-9 times for 1-3 s each during the 45-60 s of verification (once after install, update, or image
# update). Now source verification runs in a separate python3 process (nice 10, different interpreter, without the enigma2
# lock; ~37 MB memory while running, measured on GTI): the verification thread only reads what the process writes (steps, for progress,
# and the sign). Without python3, when the process doesn't start or write the sign, verification runs on the thread, as before.
# Translation (only plugins actually written in Python 2, rare) remains on the verification thread.
PYTHON3 = "/usr/bin/python3"      # never sys.executable: in enigma2 it is not an interpreter
PROCES = True
TIMP_PROCES_IN_PLUS_S = 60.0      # the process stops by itself at TIMP_FUNDAL_S; after that much more the thread stops it
_COPIL = """import json, os, sys
radacina, cale, de_la, timp, parinte = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), int(sys.argv[5])
try:
    os.nice(max(0, 10 - os.nice(0)))
except Exception:
    pass
sys.path.insert(0, radacina)
import builtins
if not hasattr(builtins, "_"):
    builtins._ = lambda s: s
from Components import HdsPython2Traducere as T
def pas(n):
    if os.getppid() != parinte:
        sys.exit(0)
    sys.stdout.write("pas %d\\n" % n)
    sys.stdout.flush()
s = T.semneStatice(cale, timp_maxim=timp, de_la=de_la, la_pas=pas)
sys.stdout.write("semn %s\\n" % json.dumps(None if s is None else list(s)))
sys.stdout.flush()
"""


def _semneInProces(cale, timp_maxim, de_la, la_pas):
	"""semneStatice in a separate python3 process: (True, sign) or (False, None) when it failed (the check then runs on the
	thread). la_pas(n) is called on this thread as the process writes the steps."""
	if not PROCES or not os.access(PYTHON3, os.X_OK):
		return False, None
	import subprocess
	radacina = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
	try:
		p = subprocess.Popen([PYTHON3, "-I", "-B", "-c", _COPIL, radacina, cale, str(int(de_la)), repr(float(timp_maxim)),
			str(os.getpid())], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, close_fds=True)
	except (OSError, ValueError) as e:
		_jurnal("verificarea in proces separat nu a pornit: %r" % (e,))
		return False, None
	ceas = threading.Timer(timp_maxim + TIMP_PROCES_IN_PLUS_S, p.kill)
	ceas.daemon = True
	ceas.start()
	cheie = _cheie(cale)
	with _lacat:
		_proceseVerificare[cheie] = p
		if _inchideTraducerile or cheie in _anulateTraducere:
			p.kill()
	gasit, semn = False, None
	try:
		for rand in p.stdout:
			rand = rand.decode("utf-8", "replace").strip()
			if rand.startswith("pas "):
				try:
					la_pas(int(rand[4:]))
				except ValueError:
					pass
			elif rand.startswith("semn "):
				try:
					v = json.loads(rand[5:])
				except ValueError:
					continue
				if v is None or (isinstance(v, list) and len(v) == 2):
					gasit, semn = True, (None if v is None else (str(v[0]), str(v[1])))
	finally:
		ceas.cancel()
		try:
			p.stdout.close()
		except Exception:
			pass
		try:
			p.wait(10)
		except Exception:
			p.kill()
			try:
				p.wait(5)
			except Exception:
				pass
		with _lacat:
			if _proceseVerificare.get(cheie) is p:
				_proceseVerificare.pop(cheie, None)
	with _lacat:
		if _inchideTraducerile or cheie in _anulateTraducere:
			return True, TIMP_DEPASIT
	if not gasit:
		_jurnal("verificarea in proces separat nu a dat semnul (cod %s): o fac pe fir" % (p.returncode,))
		return False, None
	if semn == TIMP_DEPASIT:
		semn = TIMP_DEPASIT
	return True, semn


_proceseTraducere = {}
_proceseVerificare = {}
_anulateTraducere = set()
_publicariTraducere = {}
_validariTraducere = {}
_publicariGata = {}
_importuriDeActivat = set()
_asteaptaActivarea = set()
_cereriImportTraducere = {}
# TRD6 (MI9): crashes with cause "python2" at runtime (Components/HdsPluginExtern.py). _crashRequests: key -> sign, for the check
# thread (translation of the entire plugin); _crashRequested: keys requested in the interface session (once per plugin); _crashAnnounce:
# keys waiting for the message for the user after translation (dupaImport, on the interface thread)
_cereriCadere = {}
_cadereCerute = set()
_cadereAnunt = {}
_inchideTraducerile = False
MEMORIE_TRADUCERE = 512 * 1024 * 1024
MAX_PLAN_TRADUCERE = 64 * 1024 * 1024
_REIMPORT = "reimport-verificat"


class _SchimbariPlugin:
	"""Kernel notifications, without disk reads on interface query."""
	def __init__(self, cale, recursiv=True):
		import ctypes
		self.maner = None
		self.schimbare = False
		self.recursiv = recursiv
		self.program = None
		self.terminat = threading.Event()
		if sys.platform == "win32":
			from ctypes import wintypes
			class Overlapped(ctypes.Structure):
				_fields_ = [("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t),
					("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD), ("hEvent", wintypes.HANDLE)]
			self.api = ctypes.WinDLL("kernel32", use_last_error=True)
			self.api.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
				wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
			self.api.CreateFileW.restype = wintypes.HANDLE
			self.api.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
			self.api.CreateEventW.restype = wintypes.HANDLE
			self.api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
			self.api.CloseHandle.argtypes = [wintypes.HANDLE]
			self.api.CancelIoEx.argtypes = [wintypes.HANDLE, wintypes.LPVOID]
			self.api.GetOverlappedResult.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.LPVOID, wintypes.BOOL]
			self.api.ReadDirectoryChangesW.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
				wintypes.BOOL, wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID, wintypes.LPVOID]
			h = self.api.CreateFileW(cale, 1, 7, None, 3, 0x42000000, None)
			if h in (None, ctypes.c_void_p(-1).value):
				raise OSError("notificarile pluginului nu au pornit")
			self.maner = h
			self.operatie = Overlapped()
			self.operatie.hEvent = self.api.CreateEventW(None, True, False, None)
			self.tampon = ctypes.create_string_buffer(65536)
			if not self.operatie.hEvent or not self.api.ReadDirectoryChangesW(h, self.tampon,
				len(self.tampon), recursiv, 0x1F, None, ctypes.byref(self.operatie), None):
				self.elibereaza()
				raise OSError("coada notificarilor nu a pornit")
		elif sys.platform.startswith("linux"):
			self.api = ctypes.CDLL(None, use_errno=True)
			self.api.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
			fd = self.api.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
			if fd < 0:
				raise OSError("notificarile pluginului nu au pornit")
			self.maner = fd
			try:
				for rad, dosare, _fisiere in (os.walk(cale) if recursiv else [(cale, [], [])]):
					dosare[:] = [d for d in dosare if d != "__pycache__" and not os.path.islink(os.path.join(rad, d))]
					if len(dosare) > MAX_FISIERE * 6:
						raise OSError("prea multe dosare pentru notificari")
					if self.api.inotify_add_watch(fd, os.fsencode(rad), 0xFC6) < 0:
						raise OSError("notificarile unui dosar nu au pornit")
			except Exception:
				self.elibereaza()
				raise
		else:
			raise OSError("notificarile pluginului nu sunt disponibile")

	def schimbat(self):
		if self.maner is None or self.schimbare or self.terminat.is_set():
			return True
		if self.program is not None and self.program.schimbat():
			self.schimbare = True
			return True
		if sys.platform == "win32":
			self.schimbare = self.api.WaitForSingleObject(self.operatie.hEvent, 0) != 258
		else:
			import struct
			try:
				for _lot in range(4):
					# Kernel event queue, not plugin files.
					date = os.read(self.maner, 65536)
					if not date:
						self.schimbare = True
						break
					poz = 0
					while poz < len(date):
						_wd, masca, _cookie, n = struct.unpack_from("iIII", date, poz)
						nume = date[poz + 16:poz + 16 + n].split(b"\0", 1)[0]
						poz += 16 + n
						if not self.recursiv or (masca & 0xEC00) or (masca & 0x40000000 and nume != b"__pycache__") or nume.endswith((b".py", b".py2", b".so", b".pyd")):
							self.schimbare = True
					if self.schimbare:
						break
				else:
					self.schimbare = True
			except BlockingIOError:
				pass
			except OSError:
				self.schimbare = True
		return self.schimbare

	def inchide(self):
		# Interface thread only signals; native release may wait for disk.
		self.terminat.set()
		if self.program is not None:
			self.program.inchide()

	def elibereaza(self):
		if self.program is not None:
			self.program.elibereaza()
		maner, self.maner = self.maner, None
		if maner is not None:
			if sys.platform == "win32":
				import ctypes
				from ctypes import wintypes
				n = wintypes.DWORD()
				self.api.CancelIoEx(maner, ctypes.byref(self.operatie))
				self.api.GetOverlappedResult(maner, ctypes.byref(self.operatie), ctypes.byref(n), True)
				self.api.CloseHandle(maner)
				if self.operatie.hEvent:
					self.api.CloseHandle(self.operatie.hEvent)
			else:
				os.close(maner)
		self.terminat.set()


def _pazesteImportul(notificari):
	"""Only in background: CM3 and notifications until consumption on the main one."""
	import importlib
	HdsPluginExtern = importlib.import_module("Components.HdsPluginExtern")
	if HdsPluginExtern.imagineSchimbataPeDisc():
		return False
	try:
		cale = os.readlink(getattr(HdsPluginExtern, "EXECUTABIL_PORNIT", "/proc/self/exe"))
	except (OSError, ValueError, NotImplementedError):
		# On PC enigma2 does not run; the CM3 contract remains the same.
		cale = ""
	if os.path.basename(cale.removesuffix(" (deleted)")) == "enigma2":
		notificari.program = _SchimbariPlugin(os.path.dirname(cale.removesuffix(" (deleted)")), recursiv=False)
	# Also covers replacing the program before arming the notification.
	return not HdsPluginExtern.imagineSchimbataPeDisc()


def _amprentaTraducere(cale):
	"""Precise metadata, including originals and native modules; no link tracking."""
	rez = []
	if os.path.islink(cale) or not os.path.isdir(cale):
		raise OSError("dosarul pluginului nu este sigur")
	s = os.stat(cale)
	rez.append([".", s.st_ino, 0, 0, 0, s.st_mode])
	for rad, dosare, fisiere in os.walk(cale):
		dosare[:] = sorted(d for d in dosare if d != "__pycache__")
		for n in dosare + sorted(fisiere):
			f = os.path.join(rad, n)
			if os.path.islink(f):
				if n.endswith((".py", ".py2")):
					raise OSError("legatura in sursele pluginului")
				continue
			if n in dosare or n.endswith((".py", ".py2", ".so", ".pyd")):
				s = os.stat(f)
				rez.append([os.path.relpath(f, cale), s.st_ino, 0 if n in dosare else s.st_size,
					0 if n in dosare else s.st_mtime_ns, 0 if n in dosare else s.st_ctime_ns, s.st_mode])
				if len(rez) > MAX_FISIERE * 6:
					raise OSError("prea multe fisiere in plugin")
	return rez


def anuleazaTraducerea(cale=None):
	"""Cancels a request or closes translations; the child is stopped and reaped."""
	global _inchideTraducerile
	cheie = _cheie(cale) if cale is not None else None
	anulate = []
	with _lacat:
		if cheie is None:
			_inchideTraducerile = True
			if _firRecuperare is not None:
				_firRecuperare.oprit.set()
		else:
			_anulateTraducere.add(cheie)
		for k, cerere in list(_restaurariOriginale.items()):
			if cheie is None or k == cheie:
				cerere["anulat"].set()
		for k, p in list(_proceseVerificare.items()):
			if cheie is None or k == cheie:
				try:
					p.kill()
				except OSError:
					pass
		for k, cerere in list(_proceseTraducere.items()):
			if cheie is None or k == cheie:
				anulate.append(cerere)
				cerere["anulat"].set()
				p = cerere.get("proces")
				if p is not None and p.poll() is None:
					try:
						p.kill()
					except OSError:
						pass
		for k in list(_publicariTraducere):
			if cheie is None or k == cheie:
				_publicariTraducere.pop(k)[2][4]["anulat"].set()
		for registru in (_validariTraducere, _publicariGata):
			for k, v in list(registru.items()):
				if cheie is None or k == cheie:
					v[2][4]["anulat"].set()
					if registru is _publicariGata:
						v[4].inchide()
						registru.pop(k, None)
		_importuriDeActivat.difference_update([k for k in _importuriDeActivat if cheie is None or k == cheie])
		_asteaptaActivarea.difference_update([k for k in _asteaptaActivarea if cheie is None or k == cheie])
		for k in list(_fundal["traduse"]):
			if cheie is None or k == cheie:
				_fundal["traduse"].pop(k, None)
		for registru in (_cereriImportTraducere, _cereriCadere, _cadereAnunt):
			for k in list(registru):
				if cheie is None or k == cheie:
					registru.pop(k, None)
		_fundal["gasite"][:] = [k for k in _fundal["gasite"] if cheie is not None and k != cheie]
		_fundal["coada"][:] = [c for c in _fundal["coada"] if cheie is not None and c[3] != cheie]
	return anulate


_COPIL_TRADUCERE = '''import sys
sys.path.insert(0, sys.argv[1])
if sys.argv[2]:
    sys.path.insert(0, sys.argv[2])
from Components import HdsPython2Traducere as T
T._pregatesteTraducerea(sys.argv[3], float(sys.argv[4]), int(sys.argv[5]))
'''


def _dovadaImport(exc, cale):
	"""On the worker thread: only input syntax, no assumptions about dependencies."""
	sintaxa = []
	intrari = {os.path.abspath(os.path.join(cale, n)) for n in ("plugin.py", "__init__.py")}
	for eroare in _lant(exc):
		# A conditional module may no longer be imported after an update.
		if isinstance(eroare, SyntaxError) and eroare.filename and os.path.abspath(eroare.filename) in intrari:
			sintaxa.append(eroare.filename)
	return {"sintaxa": sintaxa}


def _importNeschimbat(cale, dovada):
	"""Only in child: current syntax; stack does not confirm already imported modules."""
	def citeste(f):
		if not _subDosar(f, cale) or os.path.islink(f):
			raise OSError("sursa importului nu este sigura")
		with open(f, "rb") as fh:
			date = fh.read(MAX_OCTETI + 1)
		if len(date) > MAX_OCTETI:
			raise OSError("sursa importului este prea mare")
		return compile(date, f, "exec", dont_inherit=True)
	try:
		# An old syntax error is not proof of the current version.
		for f in dovada["sintaxa"]:
			try:
				citeste(f)
			except SyntaxError as exc:
				if semnPython2(exc, cale):
					return True
	except (OSError, SyntaxError, ValueError, TypeError):
		return False
	return False


def _pregatesteTraducerea(dosar, timp, parinte):
	"""Isolated child input: limited resources, only source analysis."""
	import math
	if sys.platform.startswith("linux"):
		# The kernel stops the child even if the parent dies during a C call.
		import ctypes
		import signal
		if ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL, 0, 0, 0) != 0:
			raise OSError("paza procesului copil nu a pornit")
		if os.getppid() != parinte:
			return
	try:
		import resource
		resource.setrlimit(resource.RLIMIT_AS, (MEMORIE_TRADUCERE, MEMORIE_TRADUCERE))
		resource.setrlimit(resource.RLIMIT_CPU, (max(1, int(math.ceil(timp))), max(2, int(math.ceil(timp)) + 1)))
		resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_PLAN_TRADUCERE, MAX_PLAN_TRADUCERE))
		resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
		os.nice(max(0, NICE_FUNDAL - os.nice(0)))
	except ImportError:
		pass  # Windows PC: the term is also imposed by the parent.
	def paznic():
		limita = time.monotonic() + timp
		while time.monotonic() < limita and os.getppid() == parinte:
			time.sleep(0.1)
		os._exit(124)
	threading.Thread(target=paznic, daemon=True).start()
	with open(os.path.join(dosar, "cerere.json"), encoding="utf-8") as f:
		cerere = json.load(f)
	cale = cerere["cale"]
	if _amprentaTraducere(cale) != cerere["amprenta"]:
		return
	_citeste = cerere["stare"]
	global _citesteStare
	_citesteStare = lambda: _citeste
	plan = {}
	tot = cerere["tot"]
	dovada = cerere.get("import")
	if dovada is not None:
		# For an outdated request only current source analysis remains.
		tot = True if _importNeschimbat(cale, dovada) else None
	if cerere.get("fara_traducere"):
		r = Rezultat(NIMIC)
	else:
		r = traduceDosar(cale, timp_maxim=timp, tot=tot, _plan=plan)
	if _amprentaTraducere(cale) != cerere["amprenta"]:
		return
	date = {"rezultat": {k: getattr(r, k) for k in Rezultat.__slots__}, "fisiere": [], "intrare": None}
	pastrate = plan.get("pastrate", {})
	total = 0
	for i, (f, rel, original, tradus) in enumerate(plan.get("de_scris", [])):
		total += len(original) + len(tradus)
		if total > MAX_PLAN_TRADUCERE:
			return
		continut = _citesteOptional(f)
		actual = None if continut is None else _suma(continut)
		for sufix, continut in (("in", original), ("out", tradus)):
			with open(os.path.join(dosar, "%d.%s" % (i, sufix)), "wb") as fh:
				fh.write(continut)
		date["fisiere"].append([rel, actual])
		pastrate[rel] = {"original": _suma(original), "tradus": _suma(tradus)}
	if r.stare == TRADUS or (plan.get("vechi") and pastrate):
		date["intrare"] = {"stare": TRADUS, "versiune": VERSIUNE, "cand": int(time.time()),
			"secunde": round(r.secunde, 2), "fisiere": pastrate}
	with open(os.path.join(dosar, "rezultat.json"), "w", encoding="utf-8") as f:
		json.dump(date, f)


def _aplicaTraducerea(cale, dosar, date, amprenta, cerere):
	"""On the worker thread: re-verification, atomic writes, return to error."""
	if cerere["anulat"].is_set() or _amprentaTraducere(cale) != amprenta:
		return False
	if "stare_recuperare" in cerere and (_lucrareExtensiiActiva() or intrare(cale) != cerere["stare_recuperare"]):
		return False
	plan = []
	for i, (rel, suma) in enumerate(date["fisiere"]):
		f = os.path.abspath(os.path.join(cale, rel))
		if os.path.commonpath([os.path.abspath(cale), f]) != os.path.abspath(cale) or not f.endswith(".py"):
			return False
		actual = _citesteOptional(f)
		if (None if actual is None else _suma(actual)) != suma:
			return False
		with open(os.path.join(dosar, "%d.in" % i), "rb") as fh:
			original = fh.read(MAX_OCTETI + 1)
		with open(os.path.join(dosar, "%d.out" % i), "rb") as fh:
			tradus = fh.read(MAX_PLAN_TRADUCERE + 1)
		try:
			with open(f + "2", "rb") as fh:
				rezerva = fh.read(MAX_OCTETI + 1)
		except FileNotFoundError:
			rezerva = None
		if rezerva is not None and len(rezerva) > MAX_OCTETI:
			return False
		if actual is None and (rezerva != original or "stare_recuperare" not in cerere):
			return False
		plan.append((f, actual, original, tradus, rezerva))
	scrise = []
	create = {}
	try:
		for f, actual, original, tradus, rezerva in plan:
			if cerere["anulat"].is_set():
				raise OSError("traducere anulata")
			if "stare_recuperare" in cerere and _lucrareExtensiiActiva():
				raise OSError("recuperarea asteapta instalarea sau stergerea extensiilor")
			# Plugin update is not overwritten even between two writes.
			if _citesteOptional(f) != actual:
				raise OSError("plugin schimbat")
			scrise.append((f, actual, tradus, rezerva, original))
			if actual is not None and ("stare_recuperare" not in cerere or rezerva != original):
				_scrieVerificat(f + "2", original, rezerva)
			if _citesteOptional(f) != actual or _citesteOptional(f + "2") != original:
				raise OSError("plugin schimbat inaintea inlocuirii")
			_scrieVerificat(f, tradus, actual)
			if actual is None:
				create[f] = os.stat(f)
			_stergeCompilate(f)
		if cerere["anulat"].is_set():
			raise OSError("traducere anulata")
		if "stare_recuperare" in cerere and (_lucrareExtensiiActiva() or intrare(cale) != cerere["stare_recuperare"]):
			raise OSError("starea recuperarii s-a schimbat")
		# Do not publish a translation if another file was updated upon application.
		atinse = set(os.path.relpath(f, cale) for f, _a, _o, _t, _r in plan)
		atinse.update(n + "2" for n in list(atinse))
		atinse.update(n[:-3] + ext for n in list(atinse) if n.endswith(".py") for ext in (".pyc", ".pyo"))
		acum = _amprentaTraducere(cale)
		vechi = {a[0]: a for a in amprenta if not stat.S_ISDIR(a[-1]) and a[0] not in atinse}
		nou = {a[0]: a for a in acum if not stat.S_ISDIR(a[-1]) and a[0] not in atinse}
		if vechi != nou:
			raise OSError("plugin schimbat la aplicare")
		for f, _actual, original, tradus, _rezerva in plan:
			with open(f, "rb") as fh:
				if fh.read(MAX_PLAN_TRADUCERE + 1) != tradus:
					raise OSError("traducere schimbata la aplicare")
			with open(f + "2", "rb") as fh:
				if fh.read(MAX_OCTETI + 1) != original:
					raise OSError("original schimbat la aplicare")
		for f, _actual, _original, _tradus, _rezerva in plan:
			_jurnal("%s: fisier convertit: %s" % (_cheie(cale), os.path.relpath(f, cale)))
		return acum
	except OSError:
		for f, actual, tradus, rezerva, original in reversed(scrise):
			try:
				with open(f, "rb") as fh:
					inca_tradus = fh.read(MAX_PLAN_TRADUCERE + 1) == tradus
				if inca_tradus:
					if actual is None:
						s = os.stat(f)
						propriu = create.get(f)
						if propriu is not None and (s.st_ino, s.st_mtime_ns, s.st_ctime_ns) == (
							propriu.st_ino, propriu.st_mtime_ns, propriu.st_ctime_ns):
							os.remove(f)
					else:
						_scrieVerificat(f, actual, tradus)
				with open(f + "2", "rb") as fh:
					inca_original = fh.read(MAX_OCTETI + 1) == original
				if inca_original and actual is not None:
					if rezerva is None:
						os.remove(f + "2")
					else:
						_scrieVerificat(f + "2", rezerva, original)
			except OSError:
				pass
		return False


def _traduceInProces(cale, timp, tot=None, echec=None, importa=None, verificat=None, forteaza=False):
	"""One child per plugin; no re-doing heavy work on the thread on error."""
	import subprocess
	import tempfile
	import importlib.util
	cheie = _cheie(cale)
	cerere = {"anulat": threading.Event(), "gata": threading.Event(), "proces": None, "importa": importa}
	with _lacat:
		if _inchideTraducerile or cheie in _anulateTraducere or cheie in _proceseTraducere or cheie in _publicariTraducere:
			return None
		_proceseTraducere[cheie] = cerere
	p = None
	reusit = False
	try:
		if not os.access(PYTHON3, os.X_OK):
			return None
		amprenta = _amprentaTraducere(cale)
		stare = _citesteStare()
		if _surseLipsa(cale, stare):
			cerere["stare_recuperare"] = stare["pluginuri"][_cheie(cale)]
			if _lucrareExtensiiActiva():
				return None
		if verificat is not None and amprenta != verificat:
			return None
		dovada = _dovadaImport(echec, cale) if echec is not None and verificat is None else None
		if dovada is not None and not dovada["sintaxa"]:
			# Only regenerable cache; new import must read current source. Preparation
			# does not require a child and remains on the worker thread.
			fisiere = _fisierePy(cale)
			if len(fisiere) > MAX_FISIERE:
				return None
			for sursa in fisiere:
				cache = importlib.util.cache_from_source(sursa)
				if os.path.islink(os.path.dirname(cache)):
					raise OSError("legatura in cache-ul pluginului")
				for f in (cache, sursa[:-3] + ".pyc", sursa[:-3] + ".pyo"):
					try:
						os.remove(f)
					except FileNotFoundError:
						pass
			if cerere["anulat"].is_set() or _amprentaTraducere(cale) != amprenta:
				return None
			sem = semnatura(cale)
			reusit = True
			return Rezultat(_REIMPORT), None, amprenta, sem, cerere
		with tempfile.TemporaryDirectory(prefix="hds-py2-") as dosar:
			with open(os.path.join(dosar, "cerere.json"), "w", encoding="utf-8") as f:
				json.dump({"cale": cale, "tot": forteaza if verificat is not None else tot,
					"stare": stare, "amprenta": amprenta,
					"fara_traducere": verificat is not None and not forteaza,
					"import": dovada}, f)
			spec = importlib.util.find_spec(MOTOR)
			motor = os.path.dirname(os.path.dirname(spec.origin)) if spec and spec.origin else ""
			rad = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
			p = subprocess.Popen([PYTHON3, "-I", "-B", "-c", _COPIL_TRADUCERE, rad, motor, dosar,
				repr(float(timp)), str(os.getpid())], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
				stderr=subprocess.DEVNULL, close_fds=True)
			with _lacat:
				cerere["proces"] = p
			limita = time.monotonic() + timp
			while p.poll() is None:
				if cerere["anulat"].is_set() or time.monotonic() >= limita:
					_jurnal("traducerea in proces separat a fost anulata sau a depasit timpul")
					p.kill()
					p.wait()
					return None
				cerere["anulat"].wait(min(0.1, max(0.001, limita - time.monotonic())))
			if p.returncode or cerere["anulat"].is_set():
				_jurnal("traducerea in proces separat s-a oprit (cod %s)" % p.returncode)
				return None
			with open(os.path.join(dosar, "rezultat.json"), encoding="utf-8") as f:
				date = json.load(f)
			r = Rezultat(**date["rezultat"])
			amprenta_noua = _aplicaTraducerea(cale, dosar, date, amprenta, cerere)
			if amprenta_noua is False:
				return None
			amprenta = amprenta_noua
			sem = semnatura(cale)
			reusit = True
			return r, date["intrare"], amprenta, sem, cerere
	except (OSError, ValueError, TypeError, KeyError) as e:
		_jurnal("traducerea in proces separat nu s-a terminat: %r" % (e,))
		return None
	finally:
		if p is not None:
			if p.poll() is None:
				try:
					p.kill()
				except OSError:
					pass
			p.wait()
		with _lacat:
			if not reusit and _proceseTraducere.get(cheie) is cerere:
				_proceseTraducere.pop(cheie, None)
		cerere["gata"].set()


def _traduceInFundal(categorie, nume, cale, cheie, semn, tot=None, echec=None, importa=None, verificat=None, forteaza=False):
	"""On the check thread (FRZ 0.7.7): plugin translation with the found sign. The result remains in _background["translated"] until the list
	reading requested by the pump, when dupaImport (on the interface thread) does only what enigma requires: the translated module imported again,
	or the engine request (python3-fissix). The signature of the translated files is remembered here, so that dupaImport does not request anything
	else afterwards."""
	t0 = time.monotonic()
	if PROCES:
		gata = _traduceInProces(cale, TIMP_TRADUCERE_FUNDAL_S, tot=tot, echec=echec,
			importa=importa, verificat=verificat, forteaza=forteaza)
		if gata is not None:
			with _lacat:
				if not gata[4]["anulat"].is_set() and not _inchideTraducerile:
					_publicariTraducere[cheie] = (cale, semn, gata)
					_fundal["gasite"].append(cheie)
				if _proceseTraducere.get(cheie) is gata[4]:
					_proceseTraducere.pop(cheie, None)
		elif cheie in _cadereAnunt:
			# TRD6: translation requested after a crash did not happen (process, time): the user finds out, at list read, that it was not possible
			with _lacat:
				if not _inchideTraducerile and cheie not in _anulateTraducere:
					_fundal["traduse"][cheie] = (Rezultat(NETRADUS, motiv="traducerea nu s-a terminat"), semn)
					_fundal["gasite"].append(cheie)
		return
	try:
		r = traduceDosar(cale, timp_maxim=TIMP_TRADUCERE_FUNDAL_S, tot=tot, pauza=PAUZA_FUNDAL_S)
	except Exception as e:
		_jurnal("%s/%s: traducerea din fundal a cazut: %r" % (categorie, nume, e))
		return
	if r.stare == FARA_MOTOR:
		# as before: verification resumes after python3-fissix arrives (sign is forgotten, plugin remains as loaded)
		_tineMinteVerdict(cheie, semnatura(cale), None)
		_uitaVerificarea(cale)
		with _lacat:
			_semnaturi.pop(cheie, None)
	else:
		sem = semnatura(cale)
		_tineMinteVerdict(cheie, sem, None)
		try:
			usor = _semnUsor(os.stat(os.path.join(cale, "plugin.py")))
		except OSError:
			usor = None
		with _lacat:
			if usor is None:
				_semnaturi.pop(cheie, None)
			else:
				_semnaturi[cheie] = (usor, sem)
	_jurnal("%s/%s: tradus in fundal: %s (%.1f s)" % (categorie, nume, r.stare, time.monotonic() - t0))
	with _lacat:
		_fundal["traduse"][cheie] = (r, semn)
		_fundal["gasite"].append(cheie)     # the pump reads the list again; dupaImport imports the translated plugin


def _pornestePompa():
	"""the clock on the interface thread (created only there) which, after a sign found in the background, reads the plugin list again"""
	if not _ePrincipal():
		return
	try:
		if _fundal["pompa"] is None:
			from enigma import eTimer
			t = eTimer()
			t.callback.append(pompa)
			_fundal["pompa"] = t
		if not _fundal["pompa"].isActive():
			_fundal["pompa"].start(PAS_POMPA_MS, False)
	except Exception as e:
		# on PC (without enigma) probes call pump() manually
		_fundal["pompa"] = None
		if not isinstance(e, ImportError):
			_jurnal("ceasul verificarii: %r" % (e,))


def _recitesteLista():
	"""only list reading (like reincarcaPluginuri after opkg, but without cleaning orphaned locations, which deletes files).
	0.7.7 (UPD): not when the image program has changed on disk under the interface (new plugins would crash in the old process;
	translation happens at the next boot)"""
	import importlib
	from Components.HdsPluginExtern import imagineSchimbataPeDisc
	if imagineSchimbataPeDisc():
		_jurnal("lista pluginurilor nu se citeste din nou: programul imaginii s-a schimbat pe disc (interfata trebuie repornita)")
		return
	from Components.PluginComponent import plugins
	from Tools.Directories import resolveFilename, SCOPE_PLUGINS
	from Components import HdsModuleLipsa
	sesiune = HdsModuleLipsa._stare.get("sesiune")
	if _asteaptaActivarea and sesiune is None:
		# Control import does not cache a version until the session.
		for cale in list(_asteaptaActivarea):
			prefix = "Plugins." + ".".join(cale.replace("\\", "/").split("/")[-2:])
			_scoateModulele(prefix, cale)
		return
	cai = set(_asteaptaActivarea) if sesiune is not None else set()
	inainte = list(plugins.pluginList) if cai else []
	importlib.invalidate_caches()
	plugins.readPluginList(resolveFilename(SCOPE_PLUGINS))
	if cai:
		# needsRestart=False already enters the list; it too must receive SESSIONSTART.
		for cale in cai:
			noi = [p for p in plugins.pluginList if p.path == cale and p not in inainte]
			amanati = plugins.amanateToate.setdefault(cale, [])
			amanati.extend(p for p in noi if p not in amanati)
		plugins.activeazaAcum(cai, sesiune)
		_importuriDeActivat.difference_update(cai)
		_asteaptaActivarea.difference_update(cai)


def _valideazaPublicarea(fir):
	"""Disk only in background; pump receives only the result from memory."""
	cheie, publicare = fir.publicare
	cale, semn, gata = publicare
	r, intrare_noua, amprenta, sem, cerere = gata
	notificari = None
	publicat = False
	anterioara = None
	try:
		notificari = _SchimbariPlugin(cale)
		if r.stare == _REIMPORT and not _pazesteImportul(notificari):
			cerere["anulat"].set()
			_jurnal("importul de control este amanat: programul imaginii s-a schimbat pe disc (interfata trebuie repornita)")
			return
		actuala = _amprentaTraducere(cale)
		if cerere["anulat"].is_set() or actuala != amprenta or notificari.schimbat():
			return
		if "stare_recuperare" in cerere and (_lucrareExtensiiActiva() or intrare(cale) != cerere["stare_recuperare"]):
			return
		anterioara = _citesteStare() if r.stare != _REIMPORT else None
		if intrare_noua is not None:
			if "stare_recuperare" in cerere:
				def confirma(stare):
					if stare["pluginuri"].get(cheie) != cerere["stare_recuperare"]:
						raise OSError("starea recuperarii s-a schimbat inaintea publicarii")
					stare["pluginuri"][cheie] = intrare_noua
					return True
				_actualizeaza(confirma)
			else:
				_punePlugin(cheie, intrare_noua)
			# Existing writing logs errors; re-reading confirms the result.
			if _citesteStare()["pluginuri"].get(cheie) != intrare_noua:
				raise OSError("starea traducerii nu a fost salvata")
		if r.stare == FARA_MOTOR:
			_uitaVerificarea(cale)
		elif r.stare != _REIMPORT:
			_tineMinteVerdict(cheie, sem, None)
		if cerere["anulat"].is_set() or _amprentaTraducere(cale) != amprenta:
			return
		try:
			usor = _semnUsor(os.stat(os.path.join(cale, "plugin.py")))
		except OSError:
			usor = None
		with _lacat:
			if not cerere["anulat"].is_set() and not _inchideTraducerile:
				_publicariGata[cheie] = (cale, semn, gata, usor, notificari)
				publicat = True
	except Exception as exc:
		_jurnal("rezultatul traducerii nu se publica: %r" % (exc,))
	finally:
		if notificari is not None:
			if publicat:
				# Windows cancels the notification when the thread that created it ends. The
				# thread waits only for the pump's consumption, with its own term.
				if not notificari.terminat.wait(60):
					cerere["anulat"].set()
			notificari.elibereaza()
		if anterioara is not None and (not publicat or cerere["anulat"].is_set() or notificari.schimbare):
			def revine(stare):
				schimbat = False
				for camp, asteptat in (("pluginuri", intrare_noua), ("verificate", sem)):
					d = stare.setdefault(camp, {})
					if asteptat is not None and d.get(cheie) == asteptat:
						veche = anterioara.get(camp, {}).get(cheie)
						if veche is None:
							d.pop(cheie, None)
						else:
							d[cheie] = veche
						schimbat = True
				return schimbat
			_actualizeaza(revine)
		with _lacat:
			if r.stare == _REIMPORT and (not publicat or cerere["anulat"].is_set() or notificari.schimbare):
				_importuriDeActivat.discard(cheie)
			if _validariTraducere.get(cheie) is publicare:
				_validariTraducere.pop(cheie, None)
		fir.terminat()


def pompa(reciteste=None):
	"""On the interface thread: after the signs found in the background, the plugin list is read again (PluginComponent.
	readPluginList, like after opkg): dupaImport finds the sign in STATE, translates and imports again on the spot. Returns True when it requested
	the reading. The clock stops when the thread has finished and there is nothing left to do."""
	if PROCES and not _ePrincipal():
		return False
	with _lacat:
		gasite = list(_fundal["gasite"])
		del _fundal["gasite"][:]
		publicari = [(k, _publicariTraducere.pop(k)) for k in gasite if k in _publicariTraducere]
		pregatite = list(_publicariGata.items())
		_publicariGata.clear()
		fir = _fundal["fir"]
		viu = (bool(_restaurariOriginale) or (fir is not None and fir.is_alive()) or
			(_firRecuperare is not None and _firRecuperare.is_alive()))
	for cheie, publicare in publicari:
		gasite = [k for k in gasite if k != cheie]
		validare = _FirVerificare()
		validare.publicare = (cheie, publicare)
		with _lacat:
			_validariTraducere[cheie] = publicare
		try:
			_pornesteFir(_valideazaPublicarea, validare)
		except Exception as exc:
			with _lacat:
				_validariTraducere.pop(cheie, None)
			_jurnal("validarea traducerii nu a pornit: %r" % (exc,))
	for cheie, (cale, semn, gata, usor, notificari) in pregatite:
		r, _intrare, _amprenta, sem, cerere = gata
		if cerere["anulat"].is_set() or notificari.schimbat():
			cerere["anulat"].set()
			with _lacat:
				_importuriDeActivat.discard(cheie)
			notificari.inchide()
			continue
		if r.stare == _REIMPORT:
			# Import and Enigma2 objects remain only on the main thread. Old
			# modules in cache cannot confirm the new version of the dependency.
			try:
				prefix = "Plugins." + ".".join(cheie.replace("\\", "/").split("/")[-2:])
				_scoateModulele(prefix, cale)
				fara_cache = sys.dont_write_bytecode
				try:
					sys.dont_write_bytecode = True
					# Cache cleaning can leave time for an opkg update.
					if cerere["anulat"].is_set() or notificari.schimbat():
						cerere["anulat"].set()
						notificari.inchide()
						continue
					cerere["importa"]()
				finally:
					sys.dont_write_bytecode = fara_cache
			except Exception as exc:
				_scoateModulele(prefix, cale)
				if not notificari.schimbat():
					categorie, nume = cheie.replace("\\", "/").split("/")[-2:]
					with _lacat:
						if not cerere["anulat"].is_set() and not _inchideTraducerile and cheie not in _anulateTraducere:
							_validariTraducere.pop(cheie, None)
							_cereriImportTraducere[cheie] = ("plugin.py", "import Python 2", exc, cerere["importa"], _amprenta)
							_cereVerificarea(categorie, nume, cale, cheie, None, reia=True)
				notificari.inchide()
				continue
			if notificari.schimbat() or cerere["anulat"].is_set():
				_scoateModulele(prefix, cale)
				notificari.inchide()
				continue
			r = Rezultat(NIMIC)
		if r.stare == FARA_MOTOR and "stare_recuperare" in cerere:
			# Without plugin.py there is no import to request the missing engine.
			categorie, nume = cheie.replace("\\", "/").split("/")[-2:]
			_dupaTraducere(categorie, nume, cale, None, lambda: None, r)
		with _lacat:
			_semnaturi[cheie] = (usor, sem)
			_fundal["traduse"][cheie] = (r, semn, notificari)
			if cheie in _importuriDeActivat and r.stare in (TRADUS, DEJA, NIMIC):
				_asteaptaActivarea.add(cheie)
		gasite.append(cheie)
	with _lacat:
		fir = _fundal["fir"]
		viu = (viu or (fir is not None and fir.is_alive()) or
			bool(_validariTraducere or _publicariGata or _publicariTraducere or _asteaptaActivarea))
		if reciteste is None and _asteaptaActivarea:
			from Components import HdsModuleLipsa
			if HdsModuleLipsa._stare.get("sesiune") is not None:
				gasite.extend(k for k in _asteaptaActivarea if k not in gasite)
	if not viu and not gasite and _fundal["pompa"] is not None:
		try:
			_fundal["pompa"].stop()
		except Exception:
			pass
	if not gasite:
		return False
	try:
		if reciteste is None:
			reciteste = _recitesteLista
		reciteste()
	except Exception as e:
		_jurnal("citirea listei dupa verificare: %r" % (e,))
	finally:
		# Validated results are valid only for this list read.
		with _lacat:
			for cheie, _publicare in pregatite:
				_fundal["traduse"].pop(cheie, None)
				_publicare[4].inchide()
	return True


def _iaTraducerea(cale, cheie):
	"""Consumes in memory the result verified by the worker thread for this read."""
	with _lacat:
		gata = _fundal["traduse"].pop(cheie, None)
	if gata is not None and len(gata) > 2 and gata[2].schimbat():
		return None
	return gata


def dupaImport(categorie, nume, cale, plugin, importa):
	"""From Components/PluginComponent.py, after a successful import: an external plugin whose Python 2 code is only in functions
	(crashes only upon opening) is recognized from source, once per file version (signature in STATE), translated and re-imported.
	Returns the module to use; throws the second import exception if the translated plugin crashes on import. On the receiver
	(BACKGROUND) recognition runs on the verification thread: the plugin remains as loaded, and the sign found there is
	translated at the next list read (requested by itself, see pump)."""
	try:
		if _pluginImagine(categorie, nume):
			return plugin
		if not (FUNDAL and PROCES):
			try:
				st_plugin = os.stat(os.path.join(cale, "plugin.py"))
			except OSError:
				return plugin
		gata = _iaTraducerea(cale, _cheie(cale)) if FUNDAL else None
	except Exception as e:
		_jurnal("%s/%s: verificarea a cazut: %r" % (categorie, nume, e))
		return plugin
	# Re-import error belongs to the loader, including missing dependency.
	if gata is not None:
		return _dupaTraducere(categorie, nume, cale, plugin, importa, gata[0])
	try:
		if FUNDAL and _cheie(cale) in _cereriCadere:
			# TRD6: a request after a crash waiting for the engine (python3-fissix) resumes at every list read
			_cereVerificarea(categorie, nume, cale, _cheie(cale), None)
			return plugin
		if FUNDAL and PROCES:
			cheie = _cheie(cale)
			_cereVerificarea(categorie, nume, cale, cheie, None)
			return plugin
		cheie = _cheie(cale)
		if FUNDAL:
			# FRD: on the thread reading the list only plugin.py stat; signature comes from memory made by the verification thread
			usor = _semnUsor(st_plugin)
			tinut = _semnaturi.get(cheie)
			if tinut is None or tinut[0] != usor:
				_cereVerificarea(categorie, nume, cale, cheie, None, usor)
				return plugin
			sem = tinut[1]
		else:
			sem = semnatura(cale)
		# PLG 0.7.7: STATE (JSON on internal memory) is read only here, not for every foreign plugin at every list read: at
		# interface boot the signature memory is empty, so nothing is read from STATE on the interface thread
		stare = _citesteStare()
		if stare.setdefault("verificate", {}).get(cheie) == sem:
			return plugin
		semn = _semnPastrat(stare, cheie, sem)
		if FUNDAL:
			# no sign: verification; with sign kept (found before): translation; both on the verification thread (FRZ 0.7.7)
			_cereVerificarea(categorie, nume, cale, cheie, sem, tinut[0])
			return plugin
		if semn is None:
			semn = _verificaPeLoc(categorie, nume, cale, cheie, sem, stare)
			if semn is TIMP_DEPASIT:
				return plugin       # stopped by time, not finished: resumes at the next read, from where it left off
			if semn is None:
				_tineMinteVerdict(cheie, sem, None)
				return plugin
		_jurnal("%s/%s: cod de Python 2 in %s (%s)" % (categorie, nume, semn[0], semn[1]))
		r = traduceDosar(cale)
		_tineMinteVerdict(_cheie(cale), semnatura(cale), None)
		with _lacat:
			_semnaturi.pop(_cheie(cale), None)   # translated files have a different signature: the thread finds it at the next read
	except Exception as e:
		_jurnal("%s/%s: verificarea a cazut: %r" % (categorie, nume, e))
		return plugin
	if r.stare == FARA_MOTOR:
		_uitaVerificarea(cale)
	return _dupaTraducere(categorie, nume, cale, plugin, importa, r)


def traduceDupaCadere(categorie, nume, cale, exc):
	"""TRD6 (MI9): from Components/HdsPluginExtern.py, on the enigma2 thread, at an error with cause "python2" at runtime in an external
	plugin that loaded (a part written in Python 2 that the load-time translation didn't catch). Request only: the whole plugin is
	translated on the check thread (traduceDosar with the current rule: Python part 3 untouched), the pump requests the list reading, dupaImport imports the translated plugin and
	only then does the user receive the message (HdsPluginExtern.anuntaTraducere). Once per plugin in the interface session. No disk
	on the calling thread. True when the request is queued (the message will come), otherwise False. Do not throw."""
	try:
		if not FUNDAL or _pluginImagine(categorie, nume):
			return False
		cheie = _cheie(cale)
		with _lacat:
			if _inchideTraducerile or cheie in _cadereCerute:
				return False
			_cadereCerute.add(cheie)
			cerere = ("rulare", "%s: %s" % (exc.__class__.__name__, str(exc)[:200]))
			_cereriCadere[cheie] = cerere
			_cadereAnunt[cheie] = nume
		_cereVerificarea(categorie, nume, cale, cheie, None, reia=True)
		with _lacat:
			la_coada = _fundal["acum"] == cheie or any(c[3] == cheie for c in _fundal["coada"])
			# already taken by the thread: it is not the same request (removed or put back as engine wait)
			if not la_coada and _cereriCadere.get(cheie) is cerere:
				# other work on the same plugin (translation, validation): request does not enter; a subsequent crash may do it
				_cereriCadere.pop(cheie, None)
				_cadereAnunt.pop(cheie, None)
				_cadereCerute.discard(cheie)
				return False
		return True
	except Exception as e:
		_jurnal("%s/%s: traducerea dupa cadere nu s-a cerut: %r" % (categorie, nume, e))
		return False


def _anuntaCadere(cale, tradus):
	"""TRD6: message for the user after translation requested by a crash (on the interface thread, from _afterTranslation)"""
	with _lacat:
		nume = _cadereAnunt.pop(_cheie(cale), None)
	if nume is None:
		return
	try:
		from Components.HdsPluginExtern import anuntaTraducere
		anuntaTraducere(nume, tradus)
	except Exception as e:
		_jurnal("mesajul traducerii dupa cadere: %r" % (e,))


def _amanaCodTradus(categorie, nume, plugin):
	componenta = sys.modules.get("Components.PluginComponent")
	gestionar = getattr(componenta, "plugins", None)
	registru = getattr(gestionar, "_codIncarcat", None)
	amana = getattr(registru, "amana", None)
	return bool(callable(amana) and amana(categorie, nume, plugin))


def _dupaTraducere(categorie, nume, cale, plugin, importa, r):
	"""on the thread reading the list, after plugin translation (on the spot or on the verification thread): what enigma requests"""
	if r.stare == FARA_MOTOR:
		# TRD6: no engine is not a response: request after a crash waits for python3-fissix (_verifyInBackground), message remains
		# without engine: plugin remains as is (it loaded); verification resumes after python3-fissix arrives
		_jurnal("%s/%s: lipseste traducatorul (python3-fissix)" % (categorie, nume))
		try:
			from Components import HdsModuleLipsa
			HdsModuleLipsa.cere(ModuleNotFoundError("No module named '%s'" % MOTOR, name=MOTOR), cale, nume, "incarcare")
		except Exception as e:
			_jurnal("HdsModuleLipsa: %r" % (e,))
		return plugin
	if r.stare != TRADUS:
		if r.stare in (COMPILAT, PREA_MARE, NETRADUS):
			_jurnal("%s/%s: scris pentru Python 2, netradus: %s" % (categorie, nume, r.motiv))
		_anuntaCadere(cale, False)
		return plugin
	_jurnal("tradus din Python 2: %s/%s (%d fișiere, %.1f s)" % (categorie, nume, r.fisiere, r.secunde))
	if _amanaCodTradus(categorie, nume, plugin):
		_jurnal("%s/%s: codul incarcat ramane in memorie pana la repornirea interfetei" % (categorie, nume))
		with _lacat:
			_cadereAnunt.pop(_cheie(cale), None)
		return plugin
	_scoateModulele(".".join(["Plugins", categorie, nume]))
	try:
		modul = importa()
	except Exception:
		with _lacat:
			dupa_cadere = _cheie(cale) in _cadereAnunt
		if dupa_cadere:
			# TRD6: plugin loads before translation; translated it doesn't load: originals back on a thread (existing
			# path, _restoreOriginals), list is read again and the plugin remains as it was; "could not" message is true
			_cereOriginaleleCadere(cale)
		_anuntaCadere(cale, False)
		raise
	_anuntaCadere(cale, True)
	return modul


def _uitaVerificarea(cale):
	_actualizeaza(lambda stare: stare.get("verificate", {}).pop(_cheie(cale), None) is not None)


class Python2Netradus(ImportError):
	"""the plugin is written in Python 2 and could not be safely translated; text is for the user (Components/PluginComponent.py)"""


def textOm(rezultat):
	if rezultat.stare == COMPILAT:
		return _t("Scris pentru Python 2, numai cu fișiere compilate (fără sursă): nu se poate traduce")
	if rezultat.stare == PREA_MARE:
		return _t("Scris pentru Python 2; prea mare pentru traducerea pe receptor")
	return _t("Scris pentru Python 2; nu s-a putut traduce sigur")


def incearca(categorie, nume, cale, exc, importa):
	"""From Components/PluginComponent.py, when the plugin import failed with exc. import(): import again. Returns the
	plugin module (translated and loaded) or None (not Python 2 code or it was already translated: the error remains the initial
	one). Throws the exception of the second import (the translated plugin still crashes), ModuleNotFoundError('fissix') when the engine
	is missing (Components/HdsModuleLipsa.py brings it) or Python2Netradus."""
	try:
		if _pluginImagine(categorie, nume):
			return None
		# PY2 0.7.7: import stopped on a native module of the plugin made for another Python (.so with a missing name, "built
		# for Python 3.13"): no translation and no python3-fissix; plugin list says it is made for another Python version
		# (Components/PluginComponent.py, alt_python, from Components/HdsAltPython.py)
		if nativNeincarcat(exc):
			if FUNDAL:
				_cereOriginalele(cale, exc)
			else:
				puneOriginalele(cale, _nativ=_dateEroareNativa(exc))
			return None
		with _lacat:
			if _cheie(cale) in _restaurariOriginale:
				return None
		gata = _iaTraducerea(cale, _cheie(cale)) if FUNDAL and PROCES else None
		if FUNDAL and PROCES:
			if gata is not None:
				r = gata[0]
			else:
				cheie = _cheie(cale)
				with _lacat:
					_cereriImportTraducere[cheie] = ("plugin.py", "import Python 2", exc, importa, None)
					if _citireInitiala:
						_importuriDeActivat.add(cheie)
				_cereVerificarea(categorie, nume, cale, cheie, None)
				return None
		else:
			# Old crashed translation is rebuilt from originals.
			nativ = _nativPastrat(cale)
			if nativ is not None:
				r = Rezultat("nativ_incompatibil", detalii=nativ)
			else:
				e = intrare(cale)
				tradus_vechi = bool(e and e.get("stare") == TRADUS and e.get("versiune") != VERSIUNE)
				if not tradus_vechi and not semnPython2(exc, cale):
					return None
				r = traduceDosar(cale, tot=True)
	except Exception as e:
		_jurnal("%s/%s: traducerea a cazut: %r" % (categorie, nume, e))
		return None
	if r.stare == "nativ_incompatibil":
		raise _eroareNativa(r.detalii) from exc
	if r.stare == FARA_MOTOR:
		_jurnal("%s/%s: scris pentru Python 2; lipseste traducatorul (python3-fissix)" % (categorie, nume))
		eroare = ModuleNotFoundError("No module named '%s'" % MOTOR, name=MOTOR)
		raise eroare from exc
	if r.stare in (COMPILAT, PREA_MARE, NETRADUS):
		_jurnal("%s/%s: scris pentru Python 2, netradus: %s" % (categorie, nume, r.motiv))
		eroare = Python2Netradus("%s (%s)" % (textOm(r), r.motiv))
		eroare.python2 = r
		raise eroare from exc
	if r.stare != TRADUS:
		return None
	_jurnal("tradus din Python 2: %s/%s (%d fișiere, %.1f s)" % (categorie, nume, r.fisiere, r.secunde))
	_scoateModulele(".".join(["Plugins", categorie, nume]))
	return importa()


def _inchidereTraduceri():
	anuleazaTraducerea()
	with _lacat:
		procese = [c.get("proces") for c in _proceseTraducere.values()] + list(_proceseVerificare.values())
	for p in procese:
		if p is not None:
			try:
				p.wait(2)
			except Exception:
				pass


import atexit
atexit.register(_inchidereTraduceri)
