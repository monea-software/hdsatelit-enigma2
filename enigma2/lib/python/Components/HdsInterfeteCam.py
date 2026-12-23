# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Web interfaces of CAMs on the receiver, while running. Only in the HDSatelit image.

The only source for the "CAM Interfaces" page in the web interface (HdsWebControl) and for any TV screen
showing the same list.

Basic rule: this file must not contain the name of any cam, any port of any cam, or any path related to a specific
cam. A cam is recognized by signs that every cam has, and the displayed name is given by the cam itself. Process signs:
S1 listens on
  /tmp/camd.socket: enigma2 connects there as a client to request decryption (lib/dvb/pmt.cpp); S2 keeps the
  card reader open (/dev/sci*) or /dev/dvb/adapter*/ca*, without holding a frontend (a cam does not tune the
      tuner; a stream server that tunes by itself is not a cam); S3 its
  executable is a file of a package installed from the opkg category of access modules or the package that placed
      a module script in /etc/init.d (<type>.<x>, types by shape, see DOSAR_SCRIPTURI); S4 its executable
  is written (with simple variables expanded) in a module script /etc/init.d/<type>.<x>, other than the empty
      location, and is not part of a non-cam package. Always removed:
the process we are running in (enigma2), pid 1, and kernel threads. Children of a cam go with it. Installed
but stopped cams also appear (the scripts and packages above), without interfaces.

Ports: /proc/net/tcp and tcp6, state 0A (listening), linked to the process via inodes in /proc/<pid>/fd. The process's
own ports (including our interface's) are not included.

HTTP test, on each port, on its own thread, only towards the receiver's own address, read-only:
  1. connection with timeout;
  2. wait without sending anything: a port that speaks first (card sharing) is not web and receives
     no bytes from us (this way no wrong login appears in the CAM log);
  3. a single GET /, at most 16 KB, with timeout;
  4. a TLS retry, when the response is a TLS alert or the connection closes;
  5. at most one redirect, on the same host and port. Interface
name: page title at 2xx; at 401/403 Server header, then realm (an error page title doesn't say what program it
is); otherwise Server. CAM name: its page title (2xx); then the description from its startup script or
package; then Server or realm from an interface that asks for a password; then the script suffix, package
name, process name (/proc/<pid>/comm). Description takes precedence over headers because, for an interface
with a password, headers are usually generic. It is text
from another program: shown only as text, never as HTML.

Does not start or stop anything, does not write anything to disk, does not read CAM configuration files, and does not
send anything outside the receiver. Everything slow is done on a separate thread (search()), with timeouts, and the
result is kept for a few seconds. The module does not depend on enigma, so it can be tested on a PC (System class)."""
import copy
import html
import os
import posixpath
import re
import socket
import struct
import sys
import threading
import time
try:
	from urllib.parse import urljoin, urlsplit
except ImportError:  # Python 2 (only for old tests)
	from urlparse import urljoin, urlsplit
try:
	from Components.HdsPachete import Configurare, categorie_din_nume, citeste_configurarea, nume_scurt, nume_valid, \
		strofe_din_text
except ImportError:  # probes on PC: module loaded alone, from the Components folder
	from HdsPachete import Configurare, categorie_din_nume, citeste_configurarea, nume_scurt, nume_valid, strofe_din_text

# clock for timeouts: receiver time jumps at startup (TDT, NTP)
_ceas = getattr(time, 'monotonic', time.time)

# ---------------------------------------------------------------- paths: system and enigma2, none of a cam

# enigma2 connects here as a client to request decryption (lib/dvb/pmt.cpp); the CAM that decrypts listens here
SOCKET_DECRIPTARE = '/tmp/camd.socket'
# exists when a CAM is currently decrypting (written by CAMs; doesn't say which)
FISIER_ECM = '/tmp/ecm.info'
# OE-Alliance init layout: a category has a .None placeholder or a selection link.
# If both disappear, only the standard categories can be recovered by name.
DOSAR_SCRIPTURI = '/etc/init.d'
SUFIX_GOL = 'None'
TIPAR_FEL_PRINCIPAL = re.compile(r'cam$', re.I)
_NUME_FEL = re.compile(r'^[A-Za-z][A-Za-z0-9_-]{0,31}$')
_SCRIPT_STANDARD = re.compile(r'(softcam|cardserver)\.[A-Za-z0-9][A-Za-z0-9._+-]{0,63}')
_DATE_ACCES = ('.conf', '.server', '.user', '.key', '.keys')
# access module package category (key given by Components/HdsPachete.py, categorie_din_nume, which
# recognizes it by the word shape in the package name)
CATEGORIE_ACCES = 'acces'
PREFIX_PLUGIN = 'enigma2-plugin-'
DOSAR_PLUGINURI = '/usr/lib/enigma2/python/Plugins/'

_CITITOR_CARD = re.compile(r'^/dev/sci\d+$')
_CA = re.compile(r'^/dev/dvb/adapter\d+/ca\d+$')
_FRONTEND = re.compile(r'^/dev/dvb/adapter\d+/frontend\d+$')

# ---------------------------------------------------------------- limite

LIMITA_CONECTARE = 0.5       # seconds, connecting to a port
ASTEPTARE_TACERE = 0.3       # seconds of waiting without sending anything (a port that speaks first is not web)
LIMITA_CITIRE = 1.5          # seconds for response (and for TLS retry, and for redirect)
LIMITA_CAUTARE = 8.0         # seconds for the entire search; what doesn't get verified remains "unverified"
MEMORARE = 20.0              # seconds the result is used without a new search
OCTETI_MAXIM = 16 * 1024     # maximum read from a response
PORTURI_MAXIM = 12           # maximum ports to verify in a search
NUME_MAXIM = 80              # signs in a displayed name
PROCESE_MAXIM = 4000
FD_MAXIM = 4096              # maximum descriptors read per process
SCRIPT_MAXIM = 64 * 1024
LISTA_MAXIM = 1024 * 1024    # a file info/<pachet>.list
TEXT_MAXIM = 4 * 1024 * 1024  # /proc/net/*, opkg status

_REDIRECTARI = (301, 302, 303, 307, 308)
_PORT_IMPLICIT = {'http': 80, 'https': 443}
_GAZDE_LOCALE = ('127.0.0.1', '::1', 'localhost')


def _cale(radacina, p):
	if not radacina or radacina == '/':
		return p
	return os.path.join(radacina, p.lstrip('/'))


class Sistem(object):
	"""All system reads pass through here. On the receiver: root '/', pid_propriu = the process we are running in
	(enigma2). For tests, it is replaced with a fake system (a /proc from dictionaries)."""

	def __init__(self, radacina='/', pid_propriu=None):
		self.radacina = radacina or '/'
		self.pid_propriu = os.getpid() if pid_propriu is None else pid_propriu

	def cale(self, p):
		return _cale(self.radacina, p)

	def listeaza(self, p):
		if sys.platform == 'win32' and self.radacina == '/' and p == '/proc':
			from Components.HdsWindowsInfo import procese
			return [str(x['pid']) for x in procese()]
		return os.listdir(self.cale(p))

	def legatura(self, p):
		if sys.platform == 'win32' and self.radacina == '/' and re.fullmatch(r'/proc/\d+/exe', p):
			from Components.HdsWindowsInfo import proces
			return proces(int(p.split('/')[2]))['exe'].replace('\\', '/')
		return os.readlink(self.cale(p))

	def citeste(self, p, maxim=TEXT_MAXIM):
		if sys.platform == 'win32' and self.radacina == '/' and re.fullmatch(r'/proc/\d+/comm', p):
			from Components.HdsWindowsInfo import proces
			return os.path.basename(proces(int(p.split('/')[2]))['exe'])[:maxim]
		# PRF0212A (02.12.2026): os.open/os.read instead of open(); full module reading (HdsModuleCitire thread, every
		# 2 min and on any change) and discovery pass through /proc of all processes, and on ZGEMMA H8.2H Plus an open()
		# costs ~0.6-1 ms of processor, os.read ~0.15 ms. Throws OSError like open().
		fd = os.open(self.cale(p), os.O_RDONLY | getattr(os, 'O_BINARY', 0))
		try:
			parti = []
			n = 0
			while n < maxim:
				b = os.read(fd, min(65536, maxim - n))
				if not b:
					break
				parti.append(b)
				n += len(b)
		finally:
			os.close(fd)
		return b''.join(parti).decode('utf-8', 'replace')

	def exista(self, p):
		return os.path.lexists(self.cale(p))

	def executabil(self, p):
		c = self.cale(p)
		return os.path.isfile(c) and os.access(c, os.X_OK)

	def semn(self, p):
		"""Content identity and execution right; destinations are verified only when used."""
		c = self.cale(p)
		st = os.stat(c)
		return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_mode)

	def tinta(self, p):
		"""path without links, like os.path.realpath, but via link(): works with the fake system too"""
		parti = [x for x in p.split('/') if x]
		rez = '/'
		sarituri = 0
		while parti:
			x = parti.pop(0)
			if x == '.':
				continue
			if x == '..':
				rez = posixpath.dirname(rez)
				continue
			urm = posixpath.join(rez, x)
			try:
				t = self.legatura(urm)
			except (OSError, ValueError):
				rez = urm
				continue
			sarituri += 1
			if sarituri > 32:  # link loop
				return urm
			if t.startswith('/'):
				rez = '/'
			parti = [y for y in t.split('/') if y] + parti
		return rez


# ---------------------------------------------------------------- /proc

def adresa_din_hex(h, ordine=None):
	"""Address from /proc/net/tcp and tcp6. The kernel writes each 32-bit word in processor order (on
	an ARM receiver: 127.0.0.1 = 0100007F)."""
	f = '<I' if (ordine or sys.byteorder) == 'little' else '>I'
	if len(h) == 8:
		return socket.inet_ntop(socket.AF_INET, struct.pack(f, int(h, 16)))
	if len(h) == 32:
		octeti = b''.join(struct.pack(f, int(h[i:i + 8], 16)) for i in range(0, 32, 8))
		return socket.inet_ntop(socket.AF_INET6, octeti)
	raise ValueError(h)


def porturi_in_ascultare(sistem, ordine=None):
	"""{inode: (address, port)} for TCP sockets that are listening (state 0A), from /proc/net/tcp and tcp6"""
	rez = {}
	for f in ('/proc/net/tcp', '/proc/net/tcp6'):
		try:
			text = sistem.citeste(f)
		except (OSError, IOError):
			continue
		for r in text.splitlines()[1:]:
			c = r.split()
			if len(c) < 10 or c[3] != '0A':
				continue
			try:
				h, p = c[1].split(':')
				inode = int(c[9])
				if inode:
					rez[inode] = (adresa_din_hex(h, ordine), int(p, 16))
			except (ValueError, OSError, struct.error):
				continue
	return rez


def inode_decriptare(sistem):
	"""unix socket inodes with path SOCKET_DECRIPTARE: the one listening and those accepted from enigma2 (the
	enigma2 end of the link has no path)"""
	rez = set()
	try:
		text = sistem.citeste('/proc/net/unix')
	except (OSError, IOError):
		return rez
	for r in text.splitlines()[1:]:
		c = r.split()
		if len(c) >= 8 and c[7] == SOCKET_DECRIPTARE:
			try:
				rez.add(int(c[6]))
			except ValueError:
				pass
	return rez


class Proces(object):
	__slots__ = ('pid', 'ppid', 'exe', 'comm', 'socketuri', 'dispozitive')

	def __init__(self, pid):
		self.pid = pid
		self.ppid = 0
		self.exe = ''
		self.comm = ''
		self.socketuri = set()     # inode-uri
		self.dispozitive = set()   # /dev/...


def _ppid(stat):
	# /proc/<pid>/stat: "pid (comm) state ppid ..."; comm can have spaces and parentheses
	try:
		return int(stat[stat.rindex(')') + 1:].split()[1])
	except (ValueError, IndexError):
		return 0


def citeste_proces(sistem, pid):
	"""The process, or None for kernel threads (no exe) and for processes that exited in the meantime."""
	baza = '/proc/%d' % pid
	try:
		exe = sistem.legatura(baza + '/exe')
	except (OSError, ValueError):
		return None
	p = Proces(pid)
	if exe.endswith(' (deleted)'):
		exe = exe[:-len(' (deleted)')]
	p.exe = exe
	try:
		p.comm = sistem.citeste(baza + '/comm', 256).strip()
	except (OSError, IOError):
		pass
	try:
		p.ppid = _ppid(sistem.citeste(baza + '/stat', 4096))
	except (OSError, IOError):
		pass
	try:
		fds = sistem.listeaza(baza + '/fd')
	except OSError:
		fds = []
	for fd in fds[:FD_MAXIM]:
		try:
			t = sistem.legatura(baza + '/fd/' + fd)
		except (OSError, ValueError):
			continue
		if t.startswith('socket:['):
			try:
				p.socketuri.add(int(t[8:-1]))
			except ValueError:
				pass
		elif t.startswith('/dev/'):
			p.dispozitive.add(t)
	return p


def citeste_procese(sistem):
	"""{pid: Process}, without pid 1 and without kernel threads (own process is included: ports to exclude are taken from it)"""
	try:
		pids = sorted(int(x) for x in sistem.listeaza('/proc') if x.isdigit())
	except OSError:
		return {}
	rez = {}
	for pid in pids[:PROCESE_MAXIM]:
		if pid == 1:
			continue
		p = citeste_proces(sistem, pid)
		if p is not None:
			rez[pid] = p
	return rez


# ---------------------------------------------------------------- module types and scripts (<type>.<x>)

_ANTET = re.compile(r'^#[ \t]*(Short-Description|Description)[ \t]*:[ \t]*(.*)$', re.M)
_ATRIBUIRE = re.compile(r'''^[ \t]*(?:export[ \t]+|readonly[ \t]+|local[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)=("[^"\n]*"|'[^'\n]*'|[^\s;&|#]*)''', re.M)
_VARIABILA = re.compile(r'\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))')
_CALE_ABSOLUTA = re.compile(r'(?<![A-Za-z0-9_./$-])(/[A-Za-z0-9_.+-][A-Za-z0-9_.+/-]*)')


def fel_script_standard(nume):
	"""Only the two init categories supplied by the image can be inferred from a script alone."""
	m = _SCRIPT_STANDARD.fullmatch(nume)
	if m and not nume.lower().endswith(_DATE_ACCES) and not nume.endswith('.' + SUFIX_GOL):
		return m.group(1)


def feluri_din_nume(nume, legatura):
	"""Discover categories by placeholder or selection link, even for custom categories.
	Standard scripts remain visible while both entries are missing. Never write during discovery.
	"""
	toate = set(nume)
	candidati = set()
	standard = set()
	for n in toate:
		c = n.split('.', 1)[0]
		if _NUME_FEL.match(c):
			candidati.add(c)
			if c not in toate and c not in standard and fel_script_standard(n):
				standard.add(c)
	rez = []
	for c in candidati:
		if c in standard or c + '.' + SUFIX_GOL in toate:
			rez.append(c)
			continue
		t = legatura(c)
		if t:
			b = posixpath.basename(t)
			if b.startswith(c + '.') and len(b) > len(c) + 1:
				rez.append(c)
	rez.sort(key=lambda f: (not TIPAR_FEL_PRINCIPAL.search(f), f.lower(), f))
	return rez


def feluri(sistem):
	"""Access module types on the receiver (feluri_din_nume on DOSAR_SCRIPTURI); [] when the folder is not read."""
	try:
		nume = sistem.listeaza(DOSAR_SCRIPTURI)
	except OSError:
		return []

	def legatura(n):
		try:
			return sistem.legatura(DOSAR_SCRIPTURI + '/' + n)
		except (OSError, ValueError):
			return None
	return feluri_din_nume(nume, legatura)


def e_script_modul(nume, feluri_):
	"""<type>.<x> for a type in `feluri_`, other than the empty location"""
	for f in feluri_:
		if nume.startswith(f + '.') and len(nume) > len(f) + 1:
			return nume[len(f) + 1:] != SUFIX_GOL
	return False


def _desface(text, valori):
	return _VARIABILA.sub(lambda m: valori.get(m.group(1) or m.group(2), m.group(0)), text)


# CAM0612A (AS545, Novaler 4K PRO 0.8.0): many module scripts of other authors take the module name from their own name
# (CAM=$(basename $0 | sed s#^softcam\.##), or via readlink $0), then DAEMON=/usr/bin/$CAM. Without this name, the program
# path remained "/usr/bin/$CAM", so the module screen couldn't say the program is missing. The variable taken from the
# script name receives the script suffix (<type>.<suffix>), and simple assignments after it are expanded with it.
_NUME_DIN_SCRIPT = re.compile(r'''(?:^|&&|\|\||;)[ \t]*(?:export[ \t]+|local[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)=["']?(?:\$\(|`)'''
	r'''[^\n]*(?:\$0|\$\{0\}|basename)''', re.M)


def variabile_script(text, sufix=None):
	"""simple assignments in the script (VAR=value, without $( ) and without `), with previous variables expanded; with `sufix`
	(CAM0612A), and variables taken from the script name (_NAME_FROM_SCRIPT) receive the suffix"""
	valori = {}
	if sufix:
		for m in _NUME_DIN_SCRIPT.finditer(text):
			valori.setdefault(m.group(1), sufix)
	for m in _ATRIBUIRE.finditer(text):
		v = m.group(2)
		simplu = v[:1] == "'"
		if v[:1] in ('"', "'"):
			v = v[1:-1]
		if '$(' in v or '`' in v:
			continue
		valori[m.group(1)] = v if simplu else _desface(v, valori)
	return valori


# CAM0612A (06.12.2026, AS543, Vu+ Solo2 0.8.0): A module script calling for help via /usr/bin/python3 (or sh, bash, busybox)
# was writing the interpreter into its program list; /usr/bin/python3 is a symlink to python3.14, and the image watchdog
# (hds-watchdog.py) is a python3 process with comm "python3", so it was mistaken for the started module: the module
# appeared as "running" with the watchdog's PID, and selecting another module failed with "failed to stop". Interpreters
# and multi-call binaries are not a module's programs: they remain in Script.cai (as before, thus also Emulator.verifiable),
# but do not match any process (_script_starts).
_INTERPRETOR = re.compile(r'^(?:python[0-9.]*|perl[0-9.]*|lua[0-9.]*|(?:a|ba|da|k|z)?sh|busybox(?:\.[a-z]+)?|toybox|env)$')


def e_interpretor(scris, tinta=None):
	"""True when the path written in the script (or its target without symlinks) is an interpreter or a multi-call binary."""
	for c in (scris, tinta):
		nume = posixpath.basename((c or '').replace('\\', '/'))
		if sys.platform == 'win32':
			nume = nume.lower().removesuffix('.exe')
		if c and _INTERPRETOR.match(nume):
			return True
	return False


class Script(object):
	__slots__ = ('nume', 'cale', 'sufix', 'descriere', 'cai', 'interpretor', 'ales')

	def __init__(self, nume):
		self.nume = nume
		self.cale = DOSAR_SCRIPTURI + '/' + nume
		self.sufix = nume.split('.', 1)[1]
		self.descriere = ''
		self.cai = {}              # path written in the script (executable) -> path without symlinks.
		self.interpretor = ''      # #!: path without symlinks.
		self.ales = False          # the symlink of its type selection points to it.


def _citeste_script(sistem, nume, dependente=None):
	s = Script(nume)
	try:
		text = sistem.citeste(s.cale, SCRIPT_MAXIM)
	except (OSError, IOError):
		return s
	if dependente is not None:
		dependente.append((s.cale, _semnScript(sistem, s.cale), False))
	antet = {}
	for m in _ANTET.finditer(text):
		if m.group(2).strip():
			antet.setdefault(m.group(1), m.group(2).strip())
	valori = variabile_script(text, s.sufix)
	s.descriere = antet.get('Short-Description') or antet.get('Description') or valori.get('DESC', '')
	cai = set()
	for m in _CALE_ABSOLUTA.finditer(_desface(text, valori)):
		c = m.group(1).rstrip('/')
		if c:
			cai.add(c)
		if len(cai) >= 200:
			break
	for c in sorted(cai):
		if dependente is not None:
			dependente.append((c, _semnScript(sistem, c), False))
		if sistem.executabil(c):
			s.cai[c] = _tintaScript(sistem, c, dependente)
	if text.startswith('#!'):
		prima = text[2:].split('\n', 1)[0].split()
		if prima:
			s.interpretor = _tintaScript(sistem, prima[0], dependente)
	return s


_scripturi_lacat = threading.Lock()
_scripturi_citite = {}


def _semnScript(sistem, cale, rezolva=False):
	try:
		try:
			semn = sistem.semn(cale)
		except (OSError, ValueError):
			semn = None
		return (semn, sistem.tinta(cale)) if rezolva else semn
	except (AttributeError, OSError, ValueError):
		return None


def _tintaScript(sistem, cale, dependente):
	if dependente is not None:
		semn = _semnScript(sistem, cale, True)
		dependente.append((cale, semn, True))
		if semn is not None:
			return semn[1]
	return sistem.tinta(cale)


def _copieScript(s):
	# Each reader can change the selection or attributes of their own list.
	c = object.__new__(Script)
	for atribut in Script.__slots__:
		setattr(c, atribut, dict(s.cai) if atribut == 'cai' else getattr(s, atribut))
	return c


def citeste_script(sistem, nume):
	"""A single parse per file between threads; script or program changes invalidate it."""
	cale = DOSAR_SCRIPTURI + '/' + nume
	semn = _semnScript(sistem, cale)
	if semn is None:
		return _citeste_script(sistem, nume)
	cheie = os.path.abspath(sistem.cale(cale))
	with _scripturi_lacat:
		# Another reader may finish parsing while we wait for the lock.
		semn = _semnScript(sistem, cale)
		vechi = _scripturi_citite.get(cheie)
		if semn is not None and vechi is not None and vechi[0] == semn and all(
				_semnScript(sistem, c, rezolva) == s for c, s, rezolva in vechi[1]):
			return _copieScript(vechi[2])
		dependente = []
		rez = _citeste_script(sistem, nume, dependente)
		if dependente and semn is not None and _semnScript(sistem, cale) == semn and all(
				_semnScript(sistem, c, rezolva) == s for c, s, rezolva in dependente):
			_scripturi_citite[cheie] = (semn, dependente, rez)
		else:
			_scripturi_citite.pop(cheie, None)
		return _copieScript(rez)


def citeste_scripturi(sistem, feluri_=None):
	"""{name: Script} for module scripts /etc/init.d/<type>.<x>, without the empty location; `ales` after the
	choice link of each type. `feluri_`: types(system) when missing."""
	if feluri_ is None:
		feluri_ = feluri(sistem)
	try:
		nume = sorted(n for n in sistem.listeaza(DOSAR_SCRIPTURI) if e_script_modul(n, feluri_))
	except OSError:
		return {}
	rez = dict((n, citeste_script(sistem, n)) for n in nume)
	for l in feluri_:
		try:
			t = posixpath.basename(sistem.legatura(DOSAR_SCRIPTURI + '/' + l))
		except (OSError, ValueError):
			continue
		if t in rez:
			rez[t].ales = True
	return rez


def _scriptul_porneste(script, proces):
	"""True when the process is one started by a script: its executable is written in the script. A path that is a
	link to an executable is only counted when the process bears its name (comm): a tool with multiple names (/bin/sleep
	-> busybox) does not make any other process of it a cam. Interpreters (e_interpretor) are never counted: a
	python3 or sh process is anyone running a script (CAM0612A)."""
	if proces.exe == script.interpretor or e_interpretor(proces.exe, proces.exe):
		return False
	for scris, tinta in script.cai.items():
		if e_interpretor(scris, tinta):
			continue
		if scris == proces.exe:
			return True
		if tinta == proces.exe and posixpath.basename(scris)[:15] == proces.comm[:15]:
			return True
	return False


# ---------------------------------------------------------------- packages (opkg files, without starting opkg)

def _dependente(text):
	rez = []
	for parte in (text or '').split(','):
		n = parte.split('|', 1)[0].strip().split(' ', 1)[0].split('(', 1)[0].strip()
		if n and n not in rez:
			rez.append(n)
	return rez


def _e_executabil(sistem, cale, mod):
	if cale.startswith(DOSAR_SCRIPTURI + '/'):
		return False
	if mod:
		try:
			m = int(mod, 8)
		except ValueError:
			m = None
		if m is not None:
			return (m & 0o170000) == 0o100000 and bool(m & 0o111)
	return sistem.executabil(cale)


class Opkg(object):
	"""What is needed here from opkg files: installed packages, who holds the searched paths, cam packages."""

	def __init__(self):
		self.instalate = {}         # name -> [dependencies]
		self.proprietar = {}        # path (only searched ones) -> package
		self.pachete_cam = set()    # from the category of access modules or those that have placed a module script (<type>.<x>)
		self.executabile = {}       # pachet cam -> {cai}
		self.scripturi = {}         # cam package -> {script name}
		self.dependinte_cam = set()  # packages that cam packages depend on
		self.info_dir = Configurare().info_dir

	def descriere(self, sistem, pachet):
		"""first line of Description (info/<package>.control), written by the package itself"""
		try:
			strofe = strofe_din_text(sistem.citeste(posixpath.join(self.info_dir, pachet + '.control'), 65536))
		except (OSError, IOError):
			return ''
		if not strofe:
			return ''
		return strofe[0].get('description', '').split('\n', 1)[0].strip()


def citeste_opkg(sistem, cautate, feluri_=None):
	if feluri_ is None:
		feluri_ = feluri(sistem)
	o = Opkg()
	try:
		conf = citeste_configurarea(sistem.radacina)
	except Exception:
		conf = Configurare()
	o.info_dir = conf.info_dir
	try:
		text = sistem.citeste(conf.status_file)
	except (OSError, IOError):
		return o
	for s in strofe_din_text(text):
		n = s.get('package', '')
		st = s.get('status', '').split()
		if not nume_valid(n) or 'installed' not in st or 'not-installed' in st:
			continue
		o.instalate[n] = _dependente(s.get('depends', ''))
	for n in sorted(o.instalate):
		try:
			linii = sistem.citeste(posixpath.join(conf.info_dir, n + '.list'), LISTA_MAXIM).splitlines()
		except (OSError, IOError):
			continue
		e_cam = categorie_din_nume(n) == CATEGORIE_ACCES
		fisiere = []
		for r in linii:
			parti = r.split('\t')
			cale = parti[0].strip()
			if not cale:
				continue
			if cale in cautate:
				o.proprietar.setdefault(cale, n)
			if posixpath.dirname(cale) == DOSAR_SCRIPTURI and e_script_modul(posixpath.basename(cale), feluri_):
				e_cam = True
				o.scripturi.setdefault(n, set()).add(posixpath.basename(cale))
			fisiere.append((cale, parti[1].strip() if len(parti) > 1 else ''))
		if e_cam:
			o.pachete_cam.add(n)
			o.executabile[n] = set(c for c, m in fisiere if _e_executabil(sistem, c, m))
	for n in o.pachete_cam:
		o.dependinte_cam.update(o.instalate.get(n, ()))
	return o


# ---------------------------------------------------------------- HTTP test

def curata_nume(text, maxim=NUME_MAXIM):
	"""A name received from another program, good for display: without HTML tags, with entities expanded, without control
	characters, with collapsed spaces, at most `maxim` signs."""
	text = re.sub(r'<[^>]*>', ' ', text or '')
	text = html.unescape(text)
	text = ''.join(ch if ch.isprintable() else ' ' for ch in text)
	text = ' '.join(text.split())
	if len(text) > maxim:
		text = text[:maxim - 1].rstrip() + '…'
	return text


_TITLU = re.compile(br'<title[^>]*>(.*?)</title', re.I | re.S)
_SET_CARACTERE = re.compile(br'''charset\s*=\s*["']?([A-Za-z0-9_.:-]+)''', re.I)
_REALM = re.compile(r'''realm\s*=\s*(?:"([^"]*)"|([^,\s]+))''', re.I)


def titlu_pagina(corp, tip=''):
	m = _TITLU.search(corp)
	if not m:
		return ''
	brut = m.group(1)
	coduri = []
	for sursa in (tip.encode('latin-1', 'replace'), corp[:m.start()]):
		c = _SET_CARACTERE.search(sursa)
		if c:
			coduri.append(c.group(1).decode('ascii', 'replace'))
	coduri.append('utf-8')
	for cod in coduri:
		try:
			return curata_nume(brut.decode(cod))
		except (LookupError, UnicodeDecodeError):
			continue
	return curata_nume(brut.decode('cp1252', 'replace'))


def analizeaza_raspuns(date):
	"""(code, headers, body) or None when not an HTTP response. Headers: lowercase names, first value."""
	if not date.startswith(b'HTTP/'):
		return None
	cap, sep, corp = date.partition(b'\r\n\r\n')
	if not sep:
		cap, sep, corp = date.partition(b'\n\n')
	linii = cap.decode('latin-1').replace('\r', '').split('\n')
	m = re.match(r'HTTP/\d(?:\.\d)?\s+(\d{3})', linii[0])
	if not m:
		return None
	antete = {}
	for l in linii[1:]:
		k, sep, v = l.partition(':')
		if sep and k.strip():
			antete.setdefault(k.strip().lower(), v.strip())
	return int(m.group(1)), antete, corp


def nume_din_raspuns(cod, antete, corp):
	"""(name, source): at 2xx page title, then Server; at 401/403 Server, then realm (an error page title does not say
	what the program is); otherwise Server."""
	server = curata_nume(antete.get('server', ''))
	if 200 <= cod < 300:
		t = titlu_pagina(corp, antete.get('content-type', ''))
		if t:
			return t, 'titlu'
	elif cod in (401, 403):
		if server:
			return server, 'server'
		m = _REALM.search(antete.get('www-authenticate', ''))
		r = curata_nume(m.group(1) if m and m.group(1) is not None else (m.group(2) if m else ''))
		if r:
			return r, 'realm'
		return '', ''
	if server:
		return server, 'server'
	return '', ''


def _gazda_antet(gazda, port):
	return ('[%s]:%d' if ':' in gazda else '%s:%d') % (gazda, port)


def _cale_redirectare(locatie, gazda, port, schema):
	"""(scheme, path) to follow, or ('', '') when the redirect leads elsewhere (different host, different port). The
	scheme can change: an interface only on TLS responds to http with a redirect to https on the same port (this
	is what a test cam does)."""
	if not locatie:
		return '', ''
	try:
		u = urlsplit(urljoin('%s://%s/' % (schema, _gazda_antet(gazda, port)), locatie))
		p = u.port if u.port is not None else _PORT_IMPLICIT.get(u.scheme)
	except ValueError:
		return '', ''
	if u.scheme not in _PORT_IMPLICIT or p != port or (u.hostname or '') not in (gazda,) + _GAZDE_LOCALE:
		return '', ''
	cale = (u.path or '/') + ('?' + u.query if u.query else '')
	if not re.match(r'^/[\x21-\x7e]*$', cale) or len(cale) > 512:
		return '', ''
	return u.scheme, cale


def _context_tls():
	import ssl
	ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
	ctx.check_hostname = False
	ctx.verify_mode = ssl.CERT_NONE   # only the title of a page on the receiver itself; cam certificates are self-generated.
	try:
		ctx.set_ciphers('DEFAULT:@SECLEVEL=0')
	except ssl.SSLError:
		pass
	return ctx


def _are_tls():
	try:
		import ssl  # noqa: F401
		return True
	except ImportError:
		return False


def _citeste_raspuns(s, termen):
	"""(data, reason): reads until OCTETI_MAXIM, until the connection closes, or until timeout. A connection
	closed without any response byte is 'closed' (could be a TLS port that doesn't know what to do with our text)."""
	date = b''
	while len(date) < OCTETI_MAXIM:
		ramas = termen - _ceas()
		if ramas <= 0:
			return date, 'termen'
		s.settimeout(ramas)
		try:
			bucata = s.recv(OCTETI_MAXIM - len(date))
		except socket.timeout:
			return date, 'termen'
		except (OSError, ValueError):
			return date, 'inchis'
		if not bucata:
			return date, 'gata' if date else 'inchis'
		date += bucata
	return date, 'gata'


def _o_cerere(gazda, port, cale, tls, tacere, conectare, citire):
	"""A connection and at most one GET. (data, reason), reason: 'vorbeste_primul' (sent something before we sent:
	we didn't send any byte), 'refused', 'closed', 'timeout', 'done'."""
	s = socket.socket(socket.AF_INET6 if ':' in gazda else socket.AF_INET, socket.SOCK_STREAM)
	try:
		s.settimeout(conectare)
		try:
			s.connect((gazda, port))
		except (OSError, ValueError):
			return b'', 'refuzat'
		if tacere > 0:
			s.settimeout(tacere)
			try:
				primit = s.recv(1)
			except socket.timeout:
				primit = None
			except OSError:
				return b'', 'inchis'
			if primit:
				return b'', 'vorbeste_primul'
			if primit is not None:
				return b'', 'inchis'
		termen = _ceas() + citire
		if tls:
			s.settimeout(citire)
			try:
				s = _context_tls().wrap_socket(s)
			except (OSError, ValueError):  # ssl.SSLError is also an OSError.
				return b'', 'inchis'
		cerere = ('GET %s HTTP/1.0\r\nHost: %s\r\nUser-Agent: HDSatelit\r\nAccept: text/html\r\nConnection: close\r\n\r\n'
			% (cale, _gazda_antet(gazda, port))).encode('ascii')
		try:
			s.settimeout(max(0.05, termen - _ceas()))
			s.sendall(cerere)
		except (OSError, ValueError):
			return b'', 'inchis'
		return _citeste_raspuns(s, termen)
	finally:
		try:
			s.close()
		except OSError:
			pass


def _pare_tls(date):
	return date[:1] in (b'\x15', b'\x16')


def _e_flux(antete):
	"""A port responding with image or sound (Content-Type video/ or audio/) sends a stream, not a page: the
	open button would start a stream in the browser (Eduard, 05.11.2026, module relay port)."""
	tip = antete.get('content-type', '').strip().lower()
	return tip.startswith('video/') or tip.startswith('audio/')


def proba_http(gazda, port, conectare=LIMITA_CONECTARE, tacere=ASTEPTARE_TACERE, citire=LIMITA_CITIRE, cerere=None):
	"""Port test. {'status', 'schema', 'cod_http', 'name', 'sursa_nume'}; status: 'web', 'nu_e_web' (speaks first or
	responds something other than HTTP), 'nu_raspunde'. `cerere`: _a_request, or another with the same shape (for
	tests: responses read on the receiver)."""
	cerere = cerere or _o_cerere
	rez = {'stare': 'nu_raspunde', 'schema': 'http', 'cod_http': None, 'nume': '', 'sursa_nume': ''}
	date, motiv = cerere(gazda, port, '/', False, tacere, conectare, citire)
	if motiv == 'vorbeste_primul':
		rez['stare'] = 'nu_e_web'
		return rez
	schema = 'http'
	parea_tls = _pare_tls(date)
	if parea_tls or (not date and motiv == 'inchis'):
		if not _are_tls():
			rez['stare'] = 'nu_e_web' if parea_tls else 'nu_raspunde'
			return rez
		date, motiv = cerere(gazda, port, '/', True, 0, conectare, citire)
		schema = 'https'
	if not date:
		rez['stare'] = 'nu_e_web' if parea_tls else 'nu_raspunde'
		return rez
	raspuns = analizeaza_raspuns(date)
	if raspuns is None:
		rez['stare'] = 'nu_e_web'
		return rez
	cod, antete, corp = raspuns
	if cod in _REDIRECTARI:
		schema2, cale = _cale_redirectare(antete.get('location', ''), gazda, port, schema)
		if cale:
			date2, _motiv = cerere(gazda, port, cale, schema2 == 'https', 0, conectare, citire)
			r2 = analizeaza_raspuns(date2) if date2 else None
			if r2 is not None:
				cod, antete, corp = r2
				schema = schema2
	if _e_flux(antete):
		rez['stare'] = 'nu_e_web'
		return rez
	rez['stare'] = 'web'
	rez['schema'] = schema
	rez['cod_http'] = cod
	rez['nume'], rez['sursa_nume'] = nume_din_raspuns(cod, antete, corp)
	return rez


def _probeaza(tinte, termen, conectare, tacere, citire, sonda=None):
	"""Each port on its own thread, all at once; {key: result} only for those finished before timeout. `sonda`:
	proba_http, or another with the same shape (for tests: results read on the receiver)."""
	sonda = sonda or proba_http
	rezultate = {}
	lacat = threading.Lock()
	fire = []
	for tinta in tinte:
		cheie, gazda, port = tinta[:3]
		rezerva = tinta[3] if len(tinta) > 3 else None

		def lucru(cheie=cheie, gazda=gazda, port=port, rezerva=rezerva):
			try:
				r = sonda(gazda, port, conectare, tacere, citire)
				# a port listening on '::' (IPv6 and IPv4 on the same socket) is probed first on ::1; a receiver without an
				# IPv6 loopback address ("Cannot assign requested address") responds to it only on 127.0.0.1.
				if rezerva and r.get('stare') == 'nu_raspunde':
					r = sonda(rezerva, port, conectare, tacere, citire)
			except Exception:
				r = {'stare': 'nu_raspunde', 'schema': 'http', 'cod_http': None, 'nume': '', 'sursa_nume': ''}
			with lacat:
				rezultate[cheie] = r
		t = threading.Thread(target=lucru)
		t.daemon = True
		t.start()
		fire.append(t)
	for t in fire:
		ramas = termen - _ceas()
		if ramas <= 0:
			break
		t.join(ramas)
	with lacat:
		return dict(rezultate)


# ---------------------------------------------------------------- receiver address

def ip_receptor(sistem=None, ordine=None):
	"""Receiver's IPv4 address on the local network, the one towards the default gateway from /proc/net/route. Does not send anything:
	a connected UDP socket only chooses the source address. '' when unknown."""
	sistem = sistem or Sistem()
	try:
		text = sistem.citeste('/proc/net/route')
	except (OSError, IOError):
		return ''
	for r in text.splitlines()[1:]:
		c = r.split()
		if len(c) < 3 or c[1] != '00000000' or c[2] == '00000000':
			continue
		s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		try:
			s.connect((adresa_din_hex(c[2], ordine), 9))
			return s.getsockname()[0]
		except (OSError, ValueError, struct.error):
			return ''
		finally:
			s.close()
	return ''


def adresa(interfata, gazda):
	"""Address to open from the browser (schema://host:port/), or '' when the interface is not web or only listens on
	the receiver. `gazda`: receiver address as known by the one opening it (on the web, the one in the browser bar)."""
	if not interfata.get('web') or interfata.get('doar_local'):
		return ''
	g = interfata.get('gazda') or gazda
	if not g:
		return ''
	if ':' in g and not g.startswith('['):
		g = '[' + g + ']'
	return '%s://%s:%d/' % (interfata.get('schema') or 'http', g, interfata['port'])


def cu_adrese(rezultat, gazda=None):
	"""A copy of the result with 'address' on each interface; default host: ip_receptor from result."""
	r = copy.deepcopy(rezultat)
	g = gazda or r.get('ip_receptor') or ''
	for c in r.get('cam_uri', ()):
		for i in c.get('interfete', ()):
			i['adresa'] = adresa(i, g)
	return r


# ---------------------------------------------------------------- search

class _Cam(object):
	def __init__(self, cheie):
		self.cheie = cheie          # ('package', name), ('script', name) or ('process', exe)
		self.pachet = ''
		self.script = None
		self.procese = []
		self.semne = set()
		self.porturi = {}           # port -> {addresses it listens on}


def _al(cam_uri, cheie):
	c = cam_uri.get(cheie)
	if c is None:
		c = cam_uri[cheie] = _Cam(cheie)
	return c


def _e_local(adresa_ascultare):
	return adresa_ascultare.startswith('127.') or adresa_ascultare == '::1' or adresa_ascultare.startswith('::ffff:127.')


def _fara_prefix_v4(adresa_ascultare):
	return adresa_ascultare[7:] if adresa_ascultare.startswith('::ffff:') else adresa_ascultare


def _gazda_proba(adrese):
	"""(host for test, doar_local, specific address or ''), from the addresses a port listens on"""
	if '0.0.0.0' in adrese:
		return '127.0.0.1', False, ''
	if '::' in adrese:
		return '::1', False, ''
	anume = sorted(a for a in adrese if not _e_local(a))
	if anume:
		a = _fara_prefix_v4(anume[0])
		return a, False, a
	return _fara_prefix_v4(sorted(adrese)[0]), True, ''


def _nume_cam(sistem, opkg, c, interfete):
	"""(name, source): page title (2xx); description from script or package; Server or realm;
	script suffix; package name; process name."""
	web = [i for i in interfete if i['stare'] == 'web' and i['nume']]
	web.sort(key=lambda i: (i['doar_local'], not (200 <= (i['cod_http'] or 0) < 300), i['port']))
	for i in web:
		if i['sursa_nume'] == 'titlu':
			return i['nume'], 'titlu'
	if c.script is not None and curata_nume(c.script.descriere):
		return curata_nume(c.script.descriere), 'script'
	if c.pachet:
		d = curata_nume(opkg.descriere(sistem, c.pachet))
		if d:
			return d, 'pachet'
	if web:
		return web[0]['nume'], web[0]['sursa_nume']
	if c.script is not None:
		return curata_nume(c.script.sufix), 'script'
	if c.pachet:
		return curata_nume(nume_scurt(c.pachet)), 'pachet'
	for p in c.procese:
		n = curata_nume(p.comm or posixpath.basename(p.exe))
		if n:
			return n, 'proces'
	return '', ''


def _fel(opkg, c):
	"""'emulator' (in access module list: module script or module package), 'plugin' (enigma2 extension package
	or folder) or 'program'."""
	if c.script is not None or c.pachet in opkg.pachete_cam:
		return 'emulator'
	if c.pachet.startswith(PREFIX_PLUGIN) or any(p.exe.startswith(DOSAR_PLUGINURI) for p in c.procese):
		return 'plugin'
	return 'program'


def cauta(sistem=None, porturi_excluse=(), limita=LIMITA_CAUTARE, conectare=LIMITA_CONECTARE,
		tacere=ASTEPTARE_TACERE, citire=LIMITA_CITIRE, ordine=None, sonda=None):
	"""Full search. Blocks for a few seconds: called only on a separate thread (see search()).

	Result:
	  {'result': True, 'cautat_la', 'duration', 'decripteaza_acum', 'ip_receptor', 'unverified',
	   'cam_uri': [{'name', 'sursa_nume' (title|server|realm|script|package|process), 'type' (emulator|plugin|program),
	                'started', 'chosen', 'signs', 'package', 'script',
	                'interfaces': [{'port', 'schema', 'doar_local', 'host', 'status' (web|nu_e_web|nu_raspunde|
	                               unverified), 'web', 'verified', 'cod_http', 'cere_parola', 'name', 'sursa_nume'}]}]}
	Names and ports all come from cams, at runtime. Address to open: address() or cu_adrese()."""
	inceput = _ceas()
	termen = inceput + limita
	sistem = sistem or Sistem()

	procese = citeste_procese(sistem)
	propriu = procese.pop(sistem.pid_propriu, None)
	ascultare = porturi_in_ascultare(sistem, ordine)
	decriptare = inode_decriptare(sistem)
	feluri_ = feluri(sistem)
	scripturi = citeste_scripturi(sistem, feluri_)
	cautate = set()
	for p in procese.values():
		cautate.add(p.exe)
	for s in scripturi.values():
		cautate.add(s.cale)
		cautate.update(s.cai)
		cautate.update(s.cai.values())
	opkg = citeste_opkg(sistem, cautate, feluri_)

	cam_uri = {}
	# 1. scripts: of a cam package (the one that installed the script or the one holding the executable written in it) or
	#    manually placed.
	cheie_script = {}
	for s in sorted(scripturi.values(), key=lambda s: (not s.ales, s.nume)):
		prop = opkg.proprietar.get(s.cale)
		if prop not in opkg.pachete_cam:
			prop = None
			for c in sorted(s.cai):
				for cale in (c, s.cai[c]):
					if opkg.proprietar.get(cale) in opkg.pachete_cam:
						prop = opkg.proprietar[cale]
						break
				if prop:
					break
		cheie = ('pachet', prop) if prop else ('script', s.nume)
		cam = _al(cam_uri, cheie)
		cam.pachet = prop or ''
		if cam.script is None:
			cam.script = s
		cheie_script[s.nume] = cheie
	# 2. cam packages that have something to start (an executable or a script); those with only data do not.
	for n in sorted(opkg.pachete_cam):
		if opkg.executabile.get(n) or opkg.scripturi.get(n):
			_al(cam_uri, ('pachet', n)).pachet = n
	# 3. processes with signs.
	pe_proces = {}
	for p in sorted(procese.values(), key=lambda p: p.pid):
		semne = set()
		if p.socketuri & decriptare:
			semne.add('S1')
		if any(_CITITOR_CARD.match(d) or _CA.match(d) for d in p.dispozitive) and \
				not any(_FRONTEND.match(d) for d in p.dispozitive):
			semne.add('S2')
		prop = opkg.proprietar.get(p.exe)
		if prop in opkg.pachete_cam:
			semne.add('S3')
		gasit = None
		if prop is None or prop in opkg.pachete_cam or prop in opkg.dependinte_cam:
			for s in sorted(scripturi.values(), key=lambda s: (not s.ales, s.nume)):
				if _scriptul_porneste(s, p):
					gasit = s
					semne.add('S4')
					break
		if not semne:
			continue
		if gasit is not None:
			cheie = cheie_script[gasit.nume]
		elif prop:
			cheie = ('pachet', prop)
		else:
			cheie = ('proces', p.exe)
		cam = _al(cam_uri, cheie)
		if cheie[0] == 'pachet':
			cam.pachet = cheie[1]
		cam.procese.append(p)
		cam.semne |= semne
		pe_proces[p.pid] = cheie
	# 4. children of a cam and other processes with the same executable enter with it.
	for _runda in range(8):
		exe_cam = dict((procese[pid].exe, cheie) for pid, cheie in pe_proces.items())
		adaugat = False
		for p in sorted(procese.values(), key=lambda p: p.pid):
			if p.pid in pe_proces:
				continue
			cheie = pe_proces.get(p.ppid) or exe_cam.get(p.exe)
			if cheie:
				pe_proces[p.pid] = cheie
				cam_uri[cheie].procese.append(p)
				adaugat = True
		if not adaugat:
			break

	# 5. ports it listens on; excluding those of the process itself and those requested.
	excluse = set(porturi_excluse or ())
	if propriu is not None:
		for i in propriu.socketuri:
			if i in ascultare:
				excluse.add(ascultare[i][1])
	for cam in cam_uri.values():
		for p in cam.procese:
			for i in p.socketuri:
				if i in ascultare and ascultare[i][1] not in excluse:
					cam.porturi.setdefault(ascultare[i][1], set()).add(ascultare[i][0])

	ordonate = sorted(cam_uri.values(), key=lambda c: (not c.procese, not (c.script is not None and c.script.ales),
		c.cheie))
	tinte = []
	gazde = {}
	for cam in ordonate:
		for port in sorted(cam.porturi):
			gazde[(cam.cheie, port)] = _gazda_proba(cam.porturi[port])
			rezerva = '127.0.0.1' if gazde[(cam.cheie, port)][0] == '::1' and '::' in cam.porturi[port] else None
			tinte.append(((cam.cheie, port), gazde[(cam.cheie, port)][0], port, rezerva))
	verificate = _probeaza(tinte[:PORTURI_MAXIM], termen, conectare, tacere, citire, sonda)

	lista = []
	for cam in ordonate:
		interfete = []
		for port in sorted(cam.porturi):
			gazda, doar_local, anume = gazde[(cam.cheie, port)]
			r = verificate.get((cam.cheie, port))
			stare = r['stare'] if r else 'neverificat'
			interfete.append({
				'port': port,
				'schema': r['schema'] if r else 'http',
				'doar_local': doar_local,
				'gazda': anume,
				'stare': stare,
				'web': stare == 'web',
				'verificat': r is not None,
				'cod_http': r['cod_http'] if r else None,
				'cere_parola': bool(r and r['cod_http'] == 401),
				'nume': r['nume'] if r else '',
				'sursa_nume': r['sursa_nume'] if r else '',
			})
		nume, sursa = _nume_cam(sistem, opkg, cam, interfete)
		lista.append({
			'nume': nume,
			'sursa_nume': sursa,
			'fel': _fel(opkg, cam),
			'pornit': bool(cam.procese),
			'ales': bool(cam.script is not None and cam.script.ales),
			'semne': sorted(cam.semne),
			'pachet': cam.pachet,
			'script': cam.script.nume if cam.script is not None else '',
			'interfete': interfete,
		})
	return {
		'result': True,
		'cautat_la': int(time.time()),
		'durata': round(_ceas() - inceput, 2),
		'decripteaza_acum': sistem.exista(FISIER_ECM),
		'ip_receptor': ip_receptor(sistem, ordine),
		'neverificate': max(0, len(tinte) - PORTURI_MAXIM),
		'cam_uri': lista,
	}


# ---------------------------------------------------------------- on a separate thread, only one search at a time

class CautareCam(object):
	"""A search on a separate thread. The thread does not touch anything in the interface: at the end it sets `rezultat` and then
	the `gata` signal. On the TV it is read with a eTimer; on the web, the request thread waits with wait()."""

	def __init__(self, **argumente):
		self.argumente = argumente
		self.pornit = _ceas()
		self.terminat_la = None
		self.rezultat = None
		self.eroare = None
		self._gata = threading.Event()

	@property
	def gata(self):
		return self._gata.is_set()

	def porneste(self):
		t = threading.Thread(target=self._lucreaza)
		t.daemon = True
		t.start()
		return self

	def _lucreaza(self):
		try:
			if os.name == 'posix' and not any(k in self.argumente for k in ('sistem', 'sonda')):
				from Tools.HdsProcesLent import ruleaza
				# The child excludes the entire interface process, not just its own PID.
				self.rezultat = ruleaza('Components.HdsInterfeteCam',
					{'argumente': self.argumente, 'pid_propriu': os.getpid()},
					timeout=max(30, self.argumente.get('limita', LIMITA_CAUTARE) + 10))
			else:
				self.rezultat = cauta(**self.argumente)
		except Exception as e:
			self.eroare = '%s: %s' % (e.__class__.__name__, e)
			self.rezultat = {'result': False, 'message': self.eroare, 'cam_uri': []}
		self.terminat_la = _ceas()
		self._gata.set()

	def asteapta(self, secunde=None):
		"""the result, after at most `secunde`; None if not finished"""
		self._gata.wait(secunde)
		return self.rezultat if self.gata else None


_lacat = threading.Lock()
_ultima = [None]


def cautare(reincarca=False, memorare=MEMORARE, **argumente):
	"""Search to use now, without waiting: the one in progress (only one at a time: two browsers requesting at the same time
	receive the same), the one finished at most `memorare` seconds ago (when reload is not requested), otherwise a new
	one, started now on a separate thread."""
	with _lacat:
		c = _ultima[0]
		if c is not None:
			if not c.gata:
				return c
			if not reincarca and c.eroare is None and _ceas() - c.terminat_la < memorare:
				return c
		c = _ultima[0] = CautareCam(**argumente).porneste()
		return c


def rezultat(reincarca=False, asteptare=LIMITA_CAUTARE + 2, **argumente):
	"""For a work thread (web request): the result, after at most `asteptare` seconds; None if not finished. Not
	called on the main thread of enigma2."""
	return cautare(reincarca, **argumente).asteapta(asteptare)


if __name__ == '__main__':
	if sys.argv[1:] != ['--hds-proces']:
		raise SystemExit(2)
	import json
	cerere = json.loads(sys.stdin.buffer.read(32769))
	rez = cauta(sistem=Sistem(pid_propriu=int(cerere['pid_propriu'])), **cerere['argumente'])
	json.dump(rez, sys.stdout, ensure_ascii=True)
