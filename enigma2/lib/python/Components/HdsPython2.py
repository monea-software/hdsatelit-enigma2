# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Packages made only for Python 2 (0.6.8): recognition before installation and the substitute from our
feeds. Only in the HDSatelit image.

The image has Python 3. A plugin made for old images, with Python 2, does not start here; installed, it remained
on the receiver without working (or brought with it Python 2 packages from an old feed). Extensions (the screen
on the TV and web page, via Components/HdsExtensiiLucru.py) ask this module BEFORE opkg and, for a Python 2-only
package, install nothing: it says why and proposes the substitute for Python 3 from our feeds, if it exists.

Signs (a sure sign stops installation; "don't know" never stops it):
  - Python 2 DEPENDENCIES from control (Depends / Pre-Depends request only Python 2 packages: python, python-core,
    python-twisted-web, python2.7, libpython2.7 ...; python3-* names are fine): from 0.7.4 they no longer stop
    (see DEPENDINTE_PERECHI): names are kept in Verdict.dependinte, content is read further (a .pyo, a .so, or a Python
    2 folder stop as before), and installation puts the python3 pairs in their place (pairs()), with opkg
    --force-depends; the plugin is then translated upon loading;
  - HARD, from control: the package itself is a Python 2 library (python-<name>);
  - HARD, from list: the package comes from a feed of images with Python 2 (a source whose group, same address without the
    last folder, has Python 2 itself: python-core 2.x), only for types with Python code (FELURI_COD) and when it requests
    nothing from Python 3;
  - HARD, from the content of an .ipk file (only read, in memory, without anything written to disk and without anything
    run): files under /usr/lib/python2.x, .pyo/.pyc files with the magic number of Python 2 (first two bytes,
    little endian, from 20000 up; Python 3 has 3000-3999), .so libraries linked to libpython2;
  - WEAK, from content (from 0.7.4 they no longer stop: the package is installed and the plugin is translated upon
    loading, see TRADUCERE_LA_INCARCARE and Components/HdsPython2Traducere.py; before they stopped when the package had nothing for Python
    3): .py source that does not compile in Python 3 (print without parentheses, except X, e ...), imports of modules
    that no longer exist in Python 3 (urllib2, urlparse, cookielib ...) made without fallback (an import from a try
    or an if is not counted: there is usually the variant for the
other version). A package from a feed is judged first by the list. One from a foreign source, of a code type, which by
the list is neither Python 2 nor Python 3, is downloaded first (opkg --download-only) and read from the opkg cache before
installation (Components/HdsExtensiiLucru.Lucrare). An .ipk file is read on the file search
thread (Components/HdsPachete.CautareIpk), with time, byte, and file limits.

The substitute: same name, name without old suffix (-py2, -python2 ...), name with new suffix (-py3, -python3),
INLOCUITORI table (old name -> new name) and DOSARE table (plugin folder from file -> our package), made from
data with a tool outside the image (fa_tabel_inlocuitori.py). The choice
between candidates (only from our feeds, only for Python 3) is made by Components/HdsExtensiiLucru.py, which knows
the feeds. The module
does not depend on enigma, so it can be tried on PC too."""
import ast
import hashlib
import io
import os
import re
import struct
import sys
import tarfile
import time
import warnings
import zlib
from collections import OrderedDict
from threading import Lock

_ceas = getattr(time, 'monotonic', time.time)

# ---------------------------------------------------------------- marks (reason codes)
DEPENDINTA = 'dependinta'       # Depends / Pre-Depends request Python 2 packages (detail: the name)
BIBLIOTECA = 'biblioteca'       # the package itself is a Python 2 library (python-<name>)
DOSAR = 'dosar'                 # files under /usr/lib/python2.x (detail: the path)
COMPILAT = 'compilat'           # .pyo/.pyc with the magic number of Python 2 (detail: the file)
LEGAT = 'legat'                 # .so linked to libpython2 (detail: the file)
SURSA = 'sursa'                 # .py that does not compile in Python 3 (detail: the file and line)
MODULE = 'module'               # imports of modules removed from Python 3, without fallback (detail: the module)
FEED = 'feed'                   # comes from a feed of images with Python 2 (detail: the source name)

# package types (Components/HdsPachete.CATEGORII) that have Python code: only for them is it judged by feed and
# is the package read before installation (channel lists, logos, drivers have no Python code)
FELURI_COD = ('extensions', 'systemplugins', 'skins')
# types that, from a foreign source and without answer by list, are downloaded and read before installation
# (extensions and system plugins are code; a skin is mostly XML and images)
FELURI_VERIFICATE = ('extensions', 'systemplugins')

# Python 2 package names: python, python2, python2.7, python-<something> (python-core, python-twisted-web ...),
# libpython2.7 (and -1.0); never python3*
_PY2_PACHET = re.compile(r'^(?:python(?:2(?:\.[0-9]+)?)?(?:-[a-z0-9+.\-]+)?|libpython2(?:\.[0-9]+)?(?:-[0-9.]+)?)\Z')
_PY2_CALE = re.compile(r'(?:^|/)usr/lib/python2(?:\.[0-9]+)?/')

# modules that no longer exist in Python 3 (have another name or were removed)
MODULE_PY2 = frozenset((
	'urllib2', 'urlparse', 'cookielib', 'httplib', 'HTMLParser', 'htmlentitydefs', 'Queue', 'ConfigParser',
	'cPickle', 'cStringIO', 'StringIO', 'commands', '__builtin__', 'xmlrpclib', 'SimpleXMLRPCServer', 'SocketServer',
	'BaseHTTPServer', 'SimpleHTTPServer', 'CGIHTTPServer', 'Cookie', 'thread', 'dummy_thread', 'exceptions', 'sets',
	'md5', 'sha', 'new', 'popen2', 'anydbm', 'dbhash', 'whichdb', 'dumbdbm', 'gdbm', 'UserDict', 'UserList',
	'UserString', 'copy_reg', 'repr', 'robotparser', 'Tkinter', 'tkMessageBox', 'ttk', 'mimetools', 'rfc822',
	'mimify', 'MimeWriter', 'multifile', 'htmllib', 'sgmllib', 'compiler', 'imputil', 'ihooks', 'statvfs', 'user',
	'fpformat', 'dircache', 'mhlib', 'stringold'))
# names taken directly from urllib in Python 2 (in Python 3 they are in urllib.request / urllib.parse)
URLLIB_PY2 = frozenset(('urlopen', 'urlencode', 'quote', 'quote_plus', 'unquote', 'unquote_plus', 'urlretrieve',
	'urlcleanup', 'URLopener', 'FancyURLopener', 'pathname2url', 'url2pathname', 'getproxies', 'splittype',
	'splithost', 'basejoin'))

# limits of reading an .ipk file (on the search thread; a lack of response does not hold the interface)
_IPK_MAXIM = 64 * 1024 * 1024        # how much is read at most from an .ipk file (compressed bytes)
_DATE_MAXIM = 96 * 1024 * 1024       # how much is unpacked at most from data.tar
_MEMBRI_MAXIM = 20000
_PY_MAXIM = 60                       # how many .py files are compiled at most
_PY_OCTETI = 512 * 1024              # a larger .py file is skipped
_SO_OCTETI = 8 * 1024 * 1024         # a larger .so is skipped
TIMP_MAXIM = 6.0                     # seconds for a file (then "don't know")
GRAMATICA = (3, 13)                  # grammar with which the .py source is compiled (see din_sursa)

_ERORI = (tarfile.TarError, OSError, EOFError, ValueError, zlib.error, struct.error)
try:
	import lzma
	_ERORI += (lzma.LZMAError,)
except ImportError:
	pass


# ---------------------------------------------------------------- verdict

class Verdict(object):
	"""python2: True (surely only for Python 2), False (surely for Python 3) or None (unknown: it installs as
	before). reasons: [(code, detail)], the first is the one shown. folders: plugin folders from file
	('Extensions/Name'), for substitute. cut: reading stopped at a limit. weak: signs that stop only when
	the package has nothing for Python 3 (source that does not compile, imports): a package built for Python
	3 can have old scripts on the side (measured on real packages, unelte/recunoastere.py)."""
	__slots__ = ('python2', 'motive', 'dosare', 'taiat', 'python3', 'alt3', 'fisiere', 'slabe', 'altpy', 'nativ', 'traducere',
		'dependinte', 'py_acum', 'so_fara', 'pyc_alt', 'pyc_acum', 'surse', 'plugin_maxim')

	def __init__(self):
		self.python2 = None
		self.motive = []
		self.dosare = []
		self.taiat = False
		self.python3 = False         # something made for Python 3 was seen (python3-* dependency, Python 3 .pyc)
		self.alt3 = ''               # a .pyc made for another version of Python 3 (only for log and measurements)
		self.fisiere = 0
		self.slabe = []
		self.altpy = None            # (file, "3.7"): a .so linked to a different Python 3 version than the image's
		self.py_acum = False         # 0.7.5: an .so for the image's Python was also seen (by name or by libpython)
		self.nativ = ''              # first program or library (ELF) from package 0.7.6
		# (MI5): first .so module (ELF) without .cpython-3X tag, not linked to libpython and not .abi3.so (e.g., a Cython module
		# like Ostende.so), anywhere in the archive, not only when it is the first ELF (v.nativ): Extensions looks for it
		# when the filename says another Python 3 (HdsExtensiiLucru.altPythonPachet)
		self.so_fara = ''
		self.plugin_maxim = None  # Advisory only, never a package filter.
		# 0.7.5 (MI6, TODO 15.11 10:52 (pyc other Python)): .pyc files outside __pycache__ (the only ones Python loads without
		# source) made by another Python version 3: [(path, "3.13")]; pyc_acum: one of the image's Python; sources: .py paths
		# in the package (alt_python searches for source next to .pyc)
		self.pyc_alt = []
		self.pyc_acum = False
		self.surse = set()
		self.traducere = False       # only weak signs (Python 2 source): it installs and translates upon loading
		self.dependinte = []         # Python 2 packages requested in Depends (0.7.4: replaced at installation with python3 pairs)

	def adauga(self, cod, detaliu):
		self.python2 = True
		if (cod, detaliu) not in self.motive and len(self.motive) < 8:
			self.motive.append((cod, detaliu))

	@property
	def motiv(self):
		return self.motive[0] if self.motive else (None, '')

	def __repr__(self):
		return 'Verdict(python2=%r, motive=%r, dosare=%r, taiat=%r)' % (self.python2, self.motive, self.dosare, self.taiat)


# ---------------------------------------------------------------- control: dependencies and names

def _alternative(text):
	"""[[name, ...], ...]: Depends groups (separated by comma), each with its alternatives (|), without versions"""
	rez = []
	for parte in (text or '').split(','):
		grupa = []
		for alt in parte.split('|'):
			n = alt.strip().split(' ', 1)[0].split('(', 1)[0].strip().lower()
			if n:
				grupa.append(n)
		if grupa:
			rez.append(grupa)
	return rez


def e_pachet_python2(nume):
	"""True for the name of a Python 2 package (python-core, python2.7, libpython2.7 ...)"""
	return bool(nume) and _PY2_PACHET.match(nume.strip().lower()) is not None


def e_pachet_python3(nume):
	n = (nume or '').strip().lower()
	return n.startswith('python3') or n.startswith('libpython3')


_dependinteAnalizate = OrderedDict()
_lacatDependinte = Lock()
_octetiDependinte = 0


def _rezumat_dependinte(text):
	"""Only immutable data, independent of Verdict and pair policy."""
	dependinte, vazute, python3 = [], set(), False
	for grupa in _alternative(text):
		if all(e_pachet_python2(n) for n in grupa):
			nume = grupa[0]
			if nume not in vazute:
				vazute.add(nume)
				dependinte.append(nume)
		elif any(e_pachet_python3(n) for n in grupa):
			python3 = True
	return tuple(dependinte), python3


def _dependinte_analizate(text):
	"""LRU: at most 128 texts and 256 KiB of data, without keeping verdicts."""
	global _octetiDependinte
	text = text or ''
	# Very large texts are evaluated completely, but do not occupy permanent memory.
	if len(text) > 32768:
		return _rezumat_dependinte(text)
	with _lacatDependinte:
		gasit = _dependinteAnalizate.get(text)
		if gasit is not None:
			_dependinteAnalizate.move_to_end(text)
			return gasit[0]
		# Calculation under lock avoids two parsings of the same text on different threads.
		rezultat = _rezumat_dependinte(text)
		# Conservative budget: up to 4 bytes/character for text, one more
		# for retained ASCII names, plus objects and links in LRU. We no
		# longer measure each name separately for texts encountered only once.
		marime = 512 + 5 * len(text) + 128 * len(rezultat[0])
		if marime <= 256 * 1024:
			while _dependinteAnalizate and (len(_dependinteAnalizate) >= 128
					or _octetiDependinte + marime > 256 * 1024):
				_vechi, (_rezultat, octeti) = _dependinteAnalizate.popitem(last=False)
				_octetiDependinte -= octeti
			_dependinteAnalizate[text] = (rezultat, marime)
			_octetiDependinte += marime
		return rezultat


def din_dependinte(text, verdict=None):
	"""verdict after Depends (or Pre-Depends): a group with only Python 2 alternatives enters v.dependencies (since 0.7.4; previously,
	with DEPENDINTE_PERECHI disabled, it was a hard sign: Python 2)"""
	v = verdict if verdict is not None else Verdict()
	dependinte, python3 = _dependinte_analizate(text)
	if DEPENDINTE_PERECHI:
		for nume in dependinte:
			if len(v.dependinte) >= 40:
				break
			if nume not in v.dependinte:
				v.dependinte.append(nume)
	else:
		for nume in dependinte:
			v.adauga(DEPENDINTA, nume)
	if python3:
		v.python3 = True
	return v


def din_control(strofa, verdict=None):
	"""verdict after control fields (dict with lowercase keys, as in Components/HdsPachete.py)"""
	v = verdict if verdict is not None else Verdict()
	strofa = strofa or {}
	nume = (strofa.get('package') or '').strip().lower()
	if nume.startswith('python-') and e_pachet_python2(nume):
		v.adauga(BIBLIOTECA, nume)
	for camp in ('pre-depends', 'depends'):
		din_dependinte(strofa.get(camp, ''), v)
	if v.python3 and v.python2 is None:
		v.python2 = False
	return v


def e_python2_insusi(strofa):
	"""stanza from the list is actually Python 2 (python-core, python or python2.7 with version 2.x): its feed belongs
	to a Python 2 image"""
	n = (strofa.get('package') or '').strip().lower()
	if n not in ('python-core', 'python', 'python2.7', 'python2.7-core'):
		return False
	v = (strofa.get('version') or '').split(':')[-1].strip()
	return v.startswith('2.')


def grup_sursa(adresa):
	"""address without the last folder: sources of the same feed (all, processor, model) share the same group"""
	a = (adresa or '').strip().rstrip('/')
	return a.rsplit('/', 1)[0] if '/' in a.split('://', 1)[-1] else a


# ---------------------------------------------------------------- magic number of compiled files

def versiune_compilat(cap):
	"""2 or 3 after the first 4 bytes of a .pyc/.pyo (magic number, little endian, then \\r\\n); None otherwise"""
	if not cap or len(cap) < 4 or cap[2:4] != b'\r\n':
		return None
	m = struct.unpack('<H', cap[:2])[0]
	if m >= 20000:
		return 2
	if 3000 <= m < 4000:
		return 3
	return None


def _magic_curent():
	try:
		import importlib.util
		return importlib.util.MAGIC_NUMBER
	except Exception:
		return b''


# ---------------------------------------------------------------- source: compilation and imports

class _Importuri(ast.NodeVisitor):
	"""module imports removed from Python 3, outside a try or if block (usually a fallback)"""

	def __init__(self):
		self.gasite = []

	def _nimic(self, _nod):
		pass

	visit_Try = visit_If = _nimic
	if hasattr(ast, 'TryStar'):
		visit_TryStar = _nimic

	def visit_Import(self, nod):
		for a in nod.names:
			if a.name.split('.', 1)[0] in MODULE_PY2:
				self.gasite.append(a.name.split('.', 1)[0])

	def visit_ImportFrom(self, nod):
		if nod.level:
			return
		m = (nod.module or '').split('.', 1)[0]
		if m in MODULE_PY2:
			self.gasite.append(m)
		elif nod.module == 'urllib':
			for a in nod.names:
				if a.name in URLLIB_PY2:
					self.gasite.append('urllib.%s' % a.name)
					break

	def visit_Attribute(self, nod):
		# urllib.urlencode(...), urllib.quote(...) after "import urllib" (in Python 3 they are in urllib.parse)
		if isinstance(nod.value, ast.Name) and nod.value.id == 'urllib' and nod.attr in URLLIB_PY2:
			self.gasite.append('urllib.%s' % nod.attr)
		self.generic_visit(nod)


_verdicturiSursa = OrderedDict()
_lacatVerdicturi = Lock()


def din_sursa(date, nume='plugin.py'):
	"""(code, detail) when .py source (bytes) is only for Python 2, otherwise None. Only compiles (in tree,
	without running anything); a non-syntax error (null bytes, deep recursion) returns nothing."""
	# Only the verdict is kept: returned trees remain independent and can be modified by the caller.
	# Sources are not kept in memory. Content, name, and grammar uniquely identify the check.
	cheie = None
	if isinstance(date, (bytes, str)) and isinstance(nume, str):
		amprenta = hashlib.sha256(date if isinstance(date, bytes) else date.encode('utf-8', 'surrogatepass')).digest()
		cheie = (type(date), amprenta, nume, GRAMATICA)
		with _lacatVerdicturi:
			if cheie in _verdicturiSursa:
				_verdicturiSursa.move_to_end(cheie)
				return _verdicturiSursa[cheie]
	rezultat, arbore = din_sursa_arbore(date, nume)
	# A temporary memory/recursion error is not a verdict to be remembered.
	if cheie is not None and (arbore is not None or rezultat is not None):
		with _lacatVerdicturi:
			_verdicturiSursa[cheie] = rezultat
			if len(_verdicturiSursa) > 256:
				_verdicturiSursa.popitem(last=False)
	return rezultat


def din_sursa_arbore(date, nume='plugin.py'):
	"""(result of din_sursa, ast tree or None). HDSatelit 0.7.6 (FRZ, report 2150): whoever else researches the tree
	(Components/HdsPython2Traducere.semneStatice, implicit relative imports) takes it from here, without a second analysis of the same file
	(on ARM analysis is the expensive part: 20 s on the interface thread for a large plugin)."""
	if (b'\x00' if isinstance(date, bytes) else '\x00') in date:
		# null bytes trigger SyntaxError from Python 3.12 (previously ValueError): a corrupted file, not Python 2 code
		return None, None
	try:
		with warnings.catch_warnings():
			warnings.simplefilter('ignore')
			# Python 3.13 grammar (of the receiver), and when a newer one runs: Python 3.14 again accepts "except
			# A, B:" without parentheses (as a tuple), so the old "except X, e:" from Python 2 is no longer an error
			arbore = ast.parse(date, nume, 'exec', feature_version=GRAMATICA)
	except SyntaxError as e:
		return (SURSA, '%s:%s' % (os.path.basename(nume), getattr(e, 'lineno', '') or '?')), None
	except (ValueError, TypeError, RecursionError, MemoryError, UnicodeError):
		return None, None
	try:
		v = _Importuri()
		v.visit(arbore)
	except RecursionError:
		return None, arbore
	if v.gasite:
		return (MODULE, v.gasite[0]), arbore
	return None, arbore


# ---------------------------------------------------------------- the .ipk file

class _Felie(object):
	"""a piece of an open file (data.tar.* member from the ar archive), read in stream, up to `marime` bytes"""

	def __init__(self, fh, marime):
		self.fh = fh
		self.ramas = marime

	def read(self, n=-1):
		if self.ramas <= 0:
			return b''
		if n is None or n < 0 or n > self.ramas:
			n = self.ramas
		b = self.fh.read(n)
		self.ramas -= len(b)
		return b


def _dosar_plugin(cale):
	"""'Extensions/Name' for a file in an enigma2 plugin, otherwise ''"""
	m = re.search(r'/enigma2/python/Plugins/([A-Za-z0-9_]+)/([A-Za-z0-9_.\-]+)/', cale)
	return '%s/%s' % (m.group(1), m.group(2)) if m else ''


def _citeste(t, m, maxim):
	fh = t.extractfile(m)
	if fh is None:
		return b''
	return fh.read(maxim)


_ELF = b'\x7fELF'
_LIBPY3 = re.compile(br'libpython3\.([0-9]{1,3})[a-z]*\.so')


def _alt_libpython3(date):
	""""3.7" when a .so requests the libpython of a different Python 3 version than the image's, otherwise ''"""
	import sys
	for m in _LIBPY3.finditer(date):
		minor = int(m.group(1))
		if sys.version_info[0] == 3 and minor != sys.version_info[1]:
			return '3.%d' % minor
	return ''


def _libpython3_acum(date):
	"""True when a .so requests the image's own libpython"""
	import sys
	return sys.version_info[0] == 3 and any(int(m.group(1)) == sys.version_info[1] for m in _LIBPY3.finditer(date))


# 0.7.5 (MA9, TODO 06.11 05:30): an extension module carries the version it was built for in its name
# (modul.cpython-37m-arm-linux-gnueabihf.so, modul.cpython-314-arm-linux-gnueabihf.so). Cython-built modules do not request
# libpython in the header, so the name is the only sign read without running anything; .abi3.so (stable ABI) works on any 3.x.
_ETICHETA_SO = re.compile(r'\.cpython-3([0-9]{1,3})[a-z]*(?:-[^/]*)?\.so$')


def _eticheta_so(nume):
	"""the minor from the .cpython-3X tag of a .so name ("37m" -> 7), otherwise None"""
	m = _ETICHETA_SO.search(nume)
	return int(m.group(1)) if m else None


def alt_python(v):
	""""3.7" when the package has .so modules built only for a different Python 3 than the image's (none for the current Python,
	reading not stopped at a limit), otherwise ''. A package with modules for multiple versions, side by side, passes: upon
	loading, Python chooses its own. What is unknown does not stop anything. Likewise (MI6 0.7.5) a plugin provided only as
	a .pyc of another Python 3 (alt_python_pyc)."""
	if v is None or v.python2 or v.taiat:
		return ''
	if v.altpy and not v.py_acum:
		return v.altpy[1]
	return alt_python_pyc(v)


# the first magic number of each Python 3 version (as in Components/HdsAltPython.py, _MAGIC_PY3)
_MAGIC_PY3 = ((3360, 6), (3390, 7), (3400, 8), (3420, 9), (3430, 10), (3450, 11), (3500, 12), (3550, 13), (3600, 14),
	(3650, 15))
_INTRARI_PLUGIN = ('plugin.pyc', '__init__.pyc')
_MINOR_ACUM = sys.version_info[1]


def _minor_magic(cap):
	"""Python 3 minor (6..15) after the magic number of a .pyc, otherwise None"""
	m = struct.unpack('<H', cap[:2])[0]
	if not _MAGIC_PY3[0][0] <= m < 3700:
		return None
	minor = None
	for inceput, v in _MAGIC_PY3:
		if m < inceput:
			break
		minor = v
	return minor


def alt_python_pyc(v):
	""""3.13" when a plugin entry (plugin.pyc or __init__.pyc, outside __pycache__) is compiled by another Python 3
	and has no plugin.py / __init__.py next to it, and the package has no .pyc for the image's Python: the plugin
	cannot load (IPTVPlayer with Python 3.13 .pyc, reports 399305 and 796072, SF8008). Otherwise ''."""
	if v is None or v.python2 or v.taiat or getattr(v, 'pyc_acum', False):
		return ''
	for cale, ver in getattr(v, 'pyc_alt', ()):
		if cale.rsplit('/', 1)[-1] in _INTRARI_PLUGIN and cale[:-1] not in v.surse:
			# Source for these two versions is recovered automatically
			# upon loading (HdsPycCompat); installation must reach that point.
			# Native modules remain checked separately in alt_python().
			if ver in ('3.11', '3.12'):
				continue
			return ver
	return ''


def _din_data_tar(sursa, v, inceput, timp_maxim):
	"""traverses data.tar (stream) and completes the verdict; stops at the first certain sign or at a limit"""
	py = 0
	magic = _magic_curent()
	with tarfile.open(fileobj=sursa, mode='r|*') as t:
		for k, m in enumerate(t):
			if k >= _MEMBRI_MAXIM or m.offset_data > _DATE_MAXIM or _ceas() - inceput > timp_maxim:
				v.taiat = True
				return
			if not m.isfile():
				continue
			v.fisiere += 1
			cale = '/' + m.name.lstrip('./')
			d = _dosar_plugin(cale)
			if d and d not in v.dosare and len(v.dosare) < 8:
				v.dosare.append(d)
			nume = cale.rsplit('/', 1)[-1]
			if nume.endswith('.py') and len(v.surse) < 4096:
				v.surse.add(cale)
			if _PY2_CALE.search(cale):
				v.adauga(DOSAR, cale)
				return
			if nume.endswith('.pyo') or nume.endswith('.pyc'):
				cap = _citeste(t, m, 16)
				ver = versiune_compilat(cap)
				if ver == 2:
					v.adauga(COMPILAT, nume)
					return
				if ver == 3:
					v.python3 = True
					if magic and cap[:4] != magic and not v.alt3:
						v.alt3 = nume
					if '/__pycache__/' not in cale:
						if magic and cap[:4] == magic:
							v.pyc_acum = True
						elif len(v.pyc_alt) < 32:
							minor = _minor_magic(cap)
							if minor is not None and minor != _MINOR_ACUM:
								v.pyc_alt.append((cale, '3.%d' % minor))
			elif nume.endswith('.so') or '.so.' in nume:
				minor = _eticheta_so(nume)
				if minor is not None:
					if minor == sys.version_info[1]:
						v.py_acum = True
					elif v.altpy is None:
						v.altpy = (nume, '3.%d' % minor)
				# a Python module without a tag (not a libx.so.1 library, not .abi3.so, which works on any Python 3)
				fara = not v.so_fara and minor is None and nume.endswith('.so') and not nume.endswith('.abi3.so')
				if m.size <= _SO_OCTETI:
					date = _citeste(t, m, _SO_OCTETI)
					if b'libpython2.' in date:
						v.adauga(LEGAT, nume)
						return
					if b'libpython3.' in date:
						fara = False
						v.python3 = True
						alt = _alt_libpython3(date)
						if alt and v.altpy is None:
							v.altpy = (nume, alt)
						if _libpython3_acum(date):
							v.py_acum = True
					if date[:4] == _ELF and not v.nativ:
						v.nativ = nume
					if fara and date[:4] == _ELF:
						v.so_fara = nume
					if d and cale.endswith('/Plugins/' + d + '/plugin.so') and not v.plugin_maxim:
						try:
							from Components.HdsAltPython import maximPythonPlugin
						except ImportError:
							from HdsAltPython import maximPythonPlugin
						maxim = maximPythonPlugin(date)
						if maxim and tuple(sys.version_info[:2]) > maxim:
							v.plugin_maxim = maxim
				elif not v.nativ or fara:
					elf = _citeste(t, m, 4) == _ELF
					if elf and not v.nativ:
						v.nativ = nume
					if elf and fara:
						v.so_fara = nume
			elif not v.nativ and '.' not in nume and m.size >= 52:
				# a program without an extension (exteplayer3, a plugin helper)
				if _citeste(t, m, 4) == _ELF:
					v.nativ = nume
			elif nume.endswith('.py') and not v.slabe:
				# a weak sign does not stop reading: it searches further for what is built for Python 3 (.pyc, .so)
				if py < _PY_MAXIM and m.size <= _PY_OCTETI:
					py += 1
					r = din_sursa(_citeste(t, m, _PY_OCTETI), cale)
					if r is not None:
						v.slabe.append(r)
				elif py >= _PY_MAXIM:
					v.taiat = True


def din_ipk(cale, verdict=None, timp_maxim=TIMP_MAXIM, cu_control=True):
	"""verdict of an .ipk file after control and content (ar archive like Debian or tar.gz like old opkg-build).
	Nothing unpacked to disk, nothing run; any read error leaves what was found until then.
	`cu_control`=False: content only (signature measurements, one by one)."""
	v = verdict if verdict is not None else Verdict()
	inceput = _ceas()
	try:
		if os.path.getsize(cale) > _IPK_MAXIM:
			v.taiat = True
			return v
		with open(cale, 'rb') as fh:
			cap = fh.read(8)
			if cap == b'!<arch>\n':
				for _k in range(16):
					antet = fh.read(60)
					if len(antet) < 60:
						break
					nume = antet[:16].strip().rstrip(b'/').decode('ascii', 'replace')
					try:
						marime = int(antet[48:58].strip() or b'0')
					except ValueError:
						break
					if nume.startswith('control.tar') and 0 < marime <= 1024 * 1024 and cu_control:
						din_control(_control(fh.read(marime)), v)
						if marime % 2:
							fh.read(1)
						if v.python2:
							return v
						continue
					if nume.startswith('data.tar') and marime > 0:
						_din_data_tar(_Felie(fh, marime), v, inceput, timp_maxim)
						break
					fh.seek(marime + (marime % 2), 1)
			else:
				fh.seek(0)
				with tarfile.open(fileobj=fh, mode='r:*') as t:
					membri = dict((m.name.lstrip('./'), m) for m in t.getmembers()[:16])
					c = membri.get('control.tar.gz')
					if c is not None and 0 < c.size <= 1024 * 1024 and cu_control:
						din_control(_control(t.extractfile(c).read()), v)
					d = next((membri[n] for n in membri if n.startswith('data.tar')), None)
					if not v.python2 and d is not None:
						_din_data_tar(t.extractfile(d), v, inceput, timp_maxim)
	except _ERORI:
		pass
	except (RecursionError, MemoryError):
		v.taiat = True
	return _incheie(v)


# 0.7.4 (Eduard, 12.11.2026 04:51): a package that has only Python 2 source (only weak signs: source that does not compile in
# Python 3, imports of removed modules) no longer stops at installation: the plugin is translated to Python 3 at first load
# (Components/HdsPython2Traducere.py). Hard signs (files compiled by Python 2, libraries linked to libpython2, Python 2
# dependencies, feed of a Python 2 image) stop as before: there is no source to translate or the package requires Python 2 itself.
TRADUCERE_LA_INCARCARE = True

# 0.7.4 (decision 5 of the translator batch, 12.11.2026): an old package whose only Python 2 sign is that it requires Python
# 2 packages (python-core, python-twisted-web ...) installs: in their place, Python 3 pairs are used (pairs(): python-X -> python3-X,
# removed or merged names -> the package that has them now), with opkg install --force-depends, then the plugin is translated at
# first load. What has no pair does not stop installation: the user is notified in a window, and a truly missing module is brought
# in at load time by Components/HdsModuleLipsa.py. Content is read as for any package: .pyo/.pyc, .so or Python 2 folder stop it.
# Tested on receiver (opkg with libsolv): after an installation with --force-depends, regular installs, updates, and deletions
# proceed without complaints.
DEPENDINTE_PERECHI = True

# names of Python 2 packages without a pair with the same name in Python 3 -> the Python 3 package that now contains their
# modules (python3 manifest in OE: argparse, ipaddress, lzma, pkgutil, re, subprocess, textwrap, zlib, urllib are in python3-core)
PERECHI_SPECIALE = {
	'python': 'python3-core', 'python2': 'python3-core', 'python2.7': 'python3-core', 'python-lang': 'python3-core',
	'python-re': 'python3-core', 'python-subprocess': 'python3-core', 'python-textutils': 'python3-core',
	'python-argparse': 'python3-core', 'python-zlib': 'python3-core', 'python-ipaddress': 'python3-core',
	'python-lzma': 'python3-core', 'python-pkgutil': 'python3-core', 'python-robotparser': 'python3-core',
	'python-imaging': 'python3-pillow', 'python-pil': 'python3-pillow', 'python2.7-core': 'python3-core',
	'python-gdata': 'python3-gdata-python3',
}


def candidati_pereche(nume):
	"""names of Python packages 3 that can take the place of Python package 2 `nume`, in order of attempt"""
	n = (nume or '').strip().lower()
	rez = []
	if n.startswith('libpython2'):
		return ['python3-core']
	if n.startswith('python-'):
		rez.append('python3-' + n[len('python-'):])
	s = PERECHI_SPECIALE.get(n)
	if s and s not in rez:
		rez.append(s)
	return rez


def perechi(dependinte, bune):
	"""(pairs, without): for each Python package 2 from `dependinte`, the first candidat_pereche for which good(name) is
	true (the package is installed or comes from our feeds: the caller decides), without repetitions; `fara`: the Python
	name 2 without a pair"""
	rez, fara = [], []
	for d in dependinte or ():
		gasit = next((c for c in candidati_pereche(d) if bune(c)), None)
		if gasit is None:
			if d not in fara:
				fara.append(d)
		elif gasit not in rez:
			rez.append(gasit)
	return rez, fara


def _incheie(v):
	if v.python2 is None and v.slabe and not v.python3:
		if TRADUCERE_LA_INCARCARE:
			v.traducere = True
		else:
			for m in v.slabe:
				v.adauga(*m)
	if v.python2 is None and v.python3:
		v.python2 = False
	return v


def _control(date):
	"""fields from control.tar.* (dict with lowercase keys), {} if unreadable"""
	try:
		with tarfile.open(fileobj=io.BytesIO(date), mode='r:*') as t:
			for m in t:
				if m.isfile() and m.name.lstrip('./') == 'control' and m.size <= 65536:
					text = t.extractfile(m).read().decode('utf-8', 'replace')
					return _strofa(text)
	except _ERORI:
		pass
	return {}


def _strofa(text):
	cur = {}
	ultima = None
	for r in text.split('\n'):
		if not r.strip():
			if cur:
				break
			continue
		if r[0] in ' \t':
			if ultima is not None:
				cur[ultima] += '\n' + r.strip()
			continue
		if ':' in r:
			k, val = r.split(':', 1)
			ultima = k.strip().lower()
			cur[ultima] = val.strip()
	return cur


# ---------------------------------------------------------------- replacement: candidate names

# suffixes added by some feeds to old packages, respectively to new ones
SUFIXE_VECHI = ('-py2', '-python2', '-py27', '-python27')
SUFIXE_NOI = ('-py3', '-python3')

# old name -> new name (the package for Python 3 from our feeds). Made from data of the
# fa_tabel_inlocuitori.py tool (see above): packages from old Python 2 feeds that put plugin.py* in the same plugin
# folder as a package from our feeds, under a different name. Currently there are none: the only enigma2
# plugin in our feeds (web interface from the Monea Software feed) has the same name in old feeds, which candidates()
# tries anyway; its additions from the feed do not put plugin.py in its folder and do not enter the table.
INLOCUITORI = {
}
# plugin folder (from the .ipk file) -> our package, from the same tool (folders where our package puts plugin.py*).
# Currently empty: the same single plugin, with the same name also in old files (its name is not written
# in the image code, like any foreign name).
DOSARE = {
}


def candidati(nume, dosare=()):
	"""names of packages that could replace package `nume` (without itself at the end), in order of attempt"""
	n = (nume or '').strip().lower()
	rez = []

	def pune(x):
		if x and x not in rez:
			rez.append(x)
	pune(INLOCUITORI.get(n))
	baza = n
	for s in SUFIXE_VECHI:
		if n.endswith(s):
			baza = n[:-len(s)]
			pune(baza)
			break
	for s in SUFIXE_NOI:
		pune(baza + s)
	for d in dosare or ():
		pune(DOSARE.get(d))
	pune(n)
	return rez
