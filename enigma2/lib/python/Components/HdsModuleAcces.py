# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Access modules installed on the receiver: list, choice, startup, stop, and restart. Only in HDSatelit
image.

Used by "Conditional Access Modules" screen (Screens/CamSetup.py) and web page /conditional-access
(Plugins/Extensions/HdsWebControl/acces_conditionat_web.py). Reading (types, installed scripts, chosen link, which
process starts a script) comes from Components/HdsInterfeteCam.py; here only what changes something is added:
chosen link and script commands.

Module package convention from feeds enigma2 (OE-A): each installed module places a script
/etc/init.d/<type>.<name> that knows start, stop, and restart; <type>.None is the empty slot placed by
the image; link /etc/init.d/<type> points to the selected script, and at receiver boot the type's rc link calls
it. Types (of regular modules, card servers) are found by format, at runtime (HdsInterfeteCam.types), and
programs of a type reside in /usr/<type>s (dosar_programe). Type names, module names, and their paths are
provided by the receiver and scripts at runtime: no type or module name, path, or port is written in this file.
The only intentional exception: NUME_MODULE_CUNOSCUTE (MDA, 14.11.2026, at the end of the file), so the module started
by another manager can be seen; module names are allowed again in the image (Eduard, 12.11.2026 05:18).

Rules:
  - the only thing ever started is a <type>.<x> script (type from feluri()) from /etc/init.d, with one of the words
    start, stop, restart, without command interpreter: eConsoleAppContainer.execute(path, path, word) = execvp;
    NCI1812A: on the receiver the script goes through LANSATOR_TRANZITIE (execute(launcher, launcher, path, word)),
    which keeps one access-module change at a time and gives the module the IPv4 library (tools/hds-cam-tranzitie.c);
  - a script is started only if it is an executable file that stays right in /etc/init.d (not a link to another place)
    and only if it appears in the list read right then;
  - no process receives any signal from us; what is running is found in /proc/<pid>/exe and comm, compared against the
    executables written in the script (HdsInterfeteCam._scriptul_porneste);
  - choice = link swapped in one piece: new link next to it, then os.replace;
  - nothing blocks the enigma2 thread: scripts run in eConsoleAppContainer, with a timeout. The container is kept alive until
    the script finishes, because destroying it would forcibly stop the script's entire process group (and an emulator
    started by it without its own session). A script that does not finish is not stopped: it is only said that it did
    not finish.
The module also loads on PC (tests): enigma is requested only when a script or a clock is actually started."""
import codecs
import json
import os
import posixpath
import re
import tempfile
import threading
import time

TEXT_CCCAM = "NCam și OSCam pot citi CCcam.cfg din dosarul lor de configurare."

try:
	from Components.HdsInterfeteCam import DOSAR_SCRIPTURI, FD_MAXIM, FISIER_ECM, PROCESE_MAXIM, SUFIX_GOL, \
		Proces, Sistem, _scriptul_porneste, citeste_scripturi, curata_nume, e_script_modul, feluri as _feluri, fel_script_standard, \
		_CA, _CITITOR_CARD, _FRONTEND, citeste_proces, inode_decriptare, porturi_in_ascultare, e_interpretor
except ImportError:  # PC tests: module loaded from the Components folder
	from HdsInterfeteCam import DOSAR_SCRIPTURI, FD_MAXIM, FISIER_ECM, PROCESE_MAXIM, SUFIX_GOL, \
		Proces, Sistem, _scriptul_porneste, citeste_scripturi, curata_nume, e_script_modul, feluri as _feluri, fel_script_standard, \
		_CA, _CITITOR_CARD, _FRONTEND, citeste_proces, inode_decriptare, porturi_in_ascultare, e_interpretor

ACTIUNI = ('start', 'stop', 'restart')
CERERI = ('alege', 'porneste', 'opreste', 'reporneste')

LIMITA_SCRIPT = 60.0     # seconds; after this much it is said that the script did not finish (the script does not stop)
VERIFICARI = 6           # after script: how many times the process is searched for, at one second
IESIRE_MAXIM = 8192      # how much is kept from what the script writes
IESIRE_RANDURI = 3       # how many lines of the script's response are shown
PROGRAME_MAXIM = 64
ECM_MAXIM = 4096
DESCRIERE_MAXIM = 120
CONFIG_WEB_MAXIM = 256 * 1024
SCRIPT_CONFIG_MAXIM = 64 * 1024
VERSIUNE_MAXIM = 64
INFORMATII_MAXIM = 4096
# Module packages from our feed put <suffix>.json here, with "version" = the author's actual version (like "15.8+ (git
# 10909, 91d9ec1)" or "2.26.11-11975"). The folder belongs to the image and its feed, not to any module; a module
# from another feed does not have the file and the version is searched for in its script title.
DOSAR_INFORMATII = '/usr/share/hdsatelit/cam'

# PC/SC (USB card reader, CCID; 0.8.0): an access module built with PC/SC requires the pcscd service and the ccid driver,
# which do not come with it (its packages only require pcsc-lite-lib), so the module wrote "PCSC failed establish context".
# Before starting a module (start, choose, restart), only when a USB card reader is connected (a USB interface with
# class 0x0B, Smart Card, in /sys/bus/usb/devices): missing packages are installed from the feed (pcsc-lite and
# ccid are in the external feed) and pcscd is started if it is not running. Without a reader nothing new (not even on
# receivers with low memory). Installation and startup run via /bin/sh in eConsoleAppContainer, on the enigma2 thread
# without waiting; the module starts after them (and if they failed: a line in the log).
PCSC_PACHETE = ('pcsc-lite', 'ccid')
PCSCD = '/usr/sbin/pcscd'
PCSC_CCID = '/usr/lib/pcsc/drivers/ifd-ccid.bundle'
PCSC_SCRIPT = '/etc/init.d/pcscd'
USB_DISPOZITIVE = '/sys/bus/usb/devices'
USB_CLASA_CARD = '0b'
PCSC_LIMITA = 180.0      # seconds: installation from feed; after this much the module starts anyway

_SUFIX_BUN = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$')
# NCI1812A (18.12.2026): every module script started here runs through the image transition helper
# (tools/hds-cam-tranzitie.c): one module change at a time for any module (the same lock and wait as hds-cam-transition.py
# of our NCam package) and the IPv4 resolver library in LD_PRELOAD of the module (tools/hds-rezolvare-ipv4.c), so an NCam or
# OSCam from another feed or compiled by the user gets the fixes of our package too. Missing helper (a test root, an older
# interface package): the script runs directly, as before.
LANSATOR_TRANZITIE = '/usr/bin/hds-cam-tranzitie'
_STERS = ' (deleted)'


class SistemAcces(Sistem):
	"""The system in HdsInterfeteCam (all reads) plus the module's only write: the chosen link."""

	def e_legatura(self, p):
		return os.path.islink(self.cale(p))

	def pune_legatura(self, p, tinta):
		"""p becomes a link to `tinta` (a name in the same folder), in one piece: new link next to it, then
		os.replace. Whoever reads at the same time sees the old link or the new one, never a gap."""
		try:
			from Components import HdsReinstalare as R
		except ImportError:
			import HdsReinstalare as R
		with R._ZAVOR_ALEGERI:
			try:
				self._pune_legatura(p, tinta)
			finally:
				uita_felurile()
			c = os.path.abspath(self.cale(p))
			R._ALEGERI[c] = R._ALEGERI.get(c, 0) + 1
		if p == '/etc/init.d/softcam':
			_comenzi_pluginuri(self)

	def _pune_legatura(self, p, tinta):
		"""Write on the worker thread, under the lock shared with restoration."""
		c = self.cale(p)
		dosar, nume = os.path.split(c)
		nou = os.path.join(dosar, '.' + nume + '.nou')
		if os.path.lexists(nou):
			os.remove(nou)
		os.symlink(tinta, nou)
		try:
			os.replace(nou, c)
		except OSError:
			try:
				os.remove(nou)
			except OSError:
				pass
			raise


# ---------------------------------------------------------------- reading

if os.name == 'nt':
	try:
		from Components.HdsAccesWindows import SistemWindows
	except ImportError:
		from HdsAccesWindows import SistemWindows
	class SistemAcces(SistemWindows, SistemAcces):
		pass

# FEL6 (TODO 17.11 15:10, MG4): feluri() runs on the enigma2 thread (Green/Red from the web page, Operatie.__init__,
# startup), and listing /etc/init.d drops and resumes the Python lock at each entry (80 entries: 0.2 ms alone, 126 ms
# while another Python thread works, ~0.3 s on the test receiver while the IPTV guide runs). Types are remembered by (root,
# mtime_ns, inode, device) of the folder: as long as the folder has not changed, a call costs a single os.stat. Any
# installed or removed package and any changed link (os.replace) changes the folder's mtime. A folder changed in the
# last FELURI_PROASPAT seconds is always read (some file systems have a coarse clock, up to 2 s), and choosing a module
# (pune_legatura) forgets everything. Only for systems that read the disk itself (also lists the link from System);
# a test system with its reads and SistemCuMemorie work as before.
FELURI_PROASPAT = 2.0
_FELURI_TINUTE = {}   # root -> (folder key, types)


def _cheie_feluri(sistem):
	"""(root, mtime_ns, inode, device) of the scripts folder, or None when types cannot be remembered"""
	tip = type(sistem)
	if getattr(tip, 'listeaza', None) is not Sistem.listeaza or getattr(tip, 'legatura', None) is not Sistem.legatura:
		return None
	proprii = getattr(sistem, '__dict__', {})
	if 'listeaza' in proprii or 'legatura' in proprii:
		return None
	try:
		st = os.stat(sistem.cale(DOSAR_SCRIPTURI))
	except (OSError, ValueError, TypeError, AttributeError):
		return None
	if time.time() - st.st_mtime < FELURI_PROASPAT:
		return None
	return (sistem.radacina, st.st_mtime_ns, st.st_ino, st.st_dev)


def uita_felurile():
	"""Remembered types are read again on the next call (after a change made by us in the folder)."""
	_FELURI_TINUTE.clear()


def feluri(sistem=None):
	"""Module types on the receiver, in the order from the screen (HdsInterfeteCam.feluri): first the regular modules, then
	the others (card servers). Their names are given by the receiver. Remembered as long as the folder does not change (FEL6,
	above); a new list is always returned."""
	sistem = sistem or SistemAcces()
	cheie = _cheie_feluri(sistem)
	if cheie is not None:
		tinut = _FELURI_TINUTE.get(cheie[0])
		if tinut is not None and tinut[0] == cheie:
			return list(tinut[1])
	rez = _feluri(sistem)
	if cheie is not None:
		_FELURI_TINUTE[cheie[0]] = (cheie, tuple(rez))
	return rez


def dosar_programe(fel):
	"""The folder where a type's packages put their programs (OE-A convention: type name in plural, in /usr);
	read-only, to say which program has no script."""
	return '/usr/' + fel + 's'


class Emulator(object):
	__slots__ = ('fel', 'sufix', 'script', 'cale', 'descriere', 'versiune', 'ales', 'pids', 'verificabil')

	def __init__(self, fel, script):
		self.fel = fel
		self.sufix = script.sufix
		self.script = script.nume        # <fel>.<x>
		self.cale = script.cale          # /etc/init.d/<fel>.<x>
		self.descriere = curata_nume(script.descriere, DESCRIERE_MAXIM)
		self.versiune = ''               # actual module version (versiune_modul), shown next to the name
		self.ales = bool(script.ales)
		self.pids = []
		# the script writes an executable: it can be seen if it is running. CAM0612A: interpreters and tools with multiple names
		# (python3, sh, busybox) are not counted, because they do not match any process (HdsInterfeteCam.e_interpretor)
		self.verificabil = any(not e_interpretor(c, t) for c, t in script.cai.items())


class Stare(object):
	"""What is installed and what is running for a type (a type from feluri())."""

	def __init__(self, fel):
		self.fel = fel
		self.emulatoare = []      # Emulator, by suffix
		self.ales = ''            # the suffix the link points to (SUFIX_GOL or '' = none)
		self.legatura = 'lipsa'   # 'link', 'missing' or 'file' (a real file in its place: do not touch)
		self.are_gol = False      # exists <type>.None
		self.fara_script = []     # programs in dosar_programe(fel) that no script starts
		self.ecm = []             # lines from FISIER_ECM (written by the emulator currently decrypting)

	def emulator(self, sufix):
		for e in self.emulatoare:
			if e.sufix == sufix:
				return e
		return None

	def ales_emulator(self):
		for e in self.emulatoare:
			if e.ales:
				return e
		return None

	def pornite(self):
		return [e for e in self.emulatoare if e.pids]


def pornire_externa(sistem, st):
	"""Keep the external choice out of init, watchdog and the reader's wire format."""
	if getattr(st, 'ales', None) not in ('', SUFIX_GOL) or getattr(st, 'legatura', None) not in ('legatura', 'lipsa'):
		return {}
	if not any(e.pids for e in st.emulatoare):
		return {}
	try:
		adaptor = _modul_pregatire('HdsAdaptorModule')
		e = adaptor.pornire_externa(sistem, st, _imparte_cuvinte)
		if e is not None:
			return {'fel': st.fel, 'sufix': e.sufix, 'cale': adaptor.PORNIRE}
	except (AttributeError, ImportError, OSError, ValueError):
		pass
	return {}


def _script_sigur(sistem, s):
	"""an executable file that sits right in the scripts folder, with a suffix without strange signs"""
	if not _SUFIX_BUN.match(s.sufix) or not sistem.executabil(s.cale):
		return False
	return posixpath.dirname(sistem.tinta(s.cale)) == sistem.tinta(DOSAR_SCRIPTURI)


def scripturile(sistem, fel):
	"""[Script] for <type>.<x> (without .None), only those good to start; the chosen one first, then by name"""
	return _scripturi_fel(sistem, fel, citeste_scripturi(sistem))


def _scripturi_fel(sistem, fel, toate):
	bune = [s for n, s in toate.items() if n.startswith(fel + '.') and _script_sigur(sistem, s)]
	bune.sort(key=lambda s: (not s.ales, s.sufix.lower(), s.sufix))
	return bune


def _procese_ales(sistem, script, candidati):
	"""Resolve a dynamic launcher by live executable name plus a PID file or a matching profile."""
	confirmate = set()
	for d in reversed(DOSARE_PID):
		pid = _citeste_pid(sistem, '%s/%s.pid' % (d, script.sufix))
		if pid in candidati:
			confirmate.add(pid)
			break
	dosare = None
	for pid in (() if confirmate else candidati):
		try:
			argv = sistem.citeste('/proc/%d/cmdline' % pid, 8192).split('\0')
		except (OSError, ValueError):
			continue
		dosar = dosar_configurare_web(argv[1:])
		if not dosar:
			continue
		if dosare is None:
			dosare = _dosare_din_script(sistem, script.cale) or [
				posixpath.join(d, script.sufix) for d in DOSARE_CONFIG_OBISNUITE]
		if dosar in dosare:
			confirmate.add(pid)
	# A supervisor may share the binary with the worker but only the worker writes the PID file.
	# Keep unrelated instances of the same executable in the external list.
	if confirmate and len(confirmate) < len(candidati):
		for pid in candidati:
			try:
				status = sistem.citeste('/proc/%d/status' % pid, 4096)
			except (OSError, ValueError):
				continue
			m = re.search(r'^PPid:\s*([0-9]+)', status, re.M)
			if m:
				parinte = int(m.group(1))
				if candidati.get(parinte) == candidati[pid] and (pid in confirmate or parinte in confirmate):
					confirmate.update((parinte, pid))
	return sorted(confirmate)


def pornite(sistem, scripturi):
	"""Assign each live PID to the first matching script. Explicit executable paths take priority."""
	tinte = set()
	for s in scripturi:
		tinte.update(s.cai)
		tinte.update(s.cai.values())
	rez = {}
	ales = next((s for s in scripturi if s.ales), None)
	if not tinte and not ales:
		return rez
	candidati = {}
	final = '/' + ales.sufix if ales else None
	try:
		pids = sorted(int(x) for x in sistem.listeaza('/proc') if x.isdigit())
	except OSError:
		return rez
	for pid in pids[:PROCESE_MAXIM]:
		if pid == 1 or pid == sistem.pid_propriu:
			continue
		baza = '/proc/%d' % pid
		try:
			# With no explicit paths, reuse the comm scan shared with the external list.
			if not tinte and sistem.citeste(baza + '/comm', 256).strip() != ales.sufix[:15]:
				continue
			exe = sistem.legatura(baza + '/exe')
		except (OSError, ValueError):
			continue
		if exe.endswith(_STERS):
			exe = exe[:-len(_STERS)]
		if exe in tinte:
			p = Proces(pid)
			p.exe = exe
			try:
				p.comm = sistem.citeste(baza + '/comm', 256).strip()
			except (OSError, IOError):
				pass
			script = next((s for s in scripturi if _scriptul_porneste(s, p)), None)
			if script:
				rez.setdefault(script.nume, []).append(pid)
				continue
		if final and exe.endswith(final) and exe != ales.interpretor and not e_interpretor(exe):
			candidati[pid] = exe
	if candidati and ales.nume not in rez:
		pids_ales = _procese_ales(sistem, ales, candidati)
		if pids_ales:
			rez[ales.nume] = pids_ales
	return rez


def programe_fara_script(sistem, scripturi, fel):
	"""names of programs in dosar_programe(fel) that no script writes (cannot be started from the screen)"""
	dosar = dosar_programe(fel)
	try:
		nume = sorted(sistem.listeaza(dosar))
	except OSError:
		return []
	folosite = set()
	for s in scripturi:
		folosite.update(s.cai)
		folosite.update(s.cai.values())
	rez = []
	for n in nume[:PROGRAME_MAXIM]:
		c = dosar + '/' + n
		if sistem.executabil(c) and c not in folosite and sistem.tinta(c) not in folosite:
			rez.append(curata_nume(n))
	return rez


def randuri_ecm(sistem):
	try:
		text = sistem.citeste(FISIER_ECM, ECM_MAXIM)
	except (OSError, IOError):
		return []
	return [r for r in (curata_nume(x, DESCRIERE_MAXIM) for x in text.splitlines()) if r]


def memorie(sistem, pid):
	"""VmRSS and Threads lines from /proc/<pid>/status, as the kernel writes them"""
	try:
		text = sistem.citeste('/proc/%d/status' % int(pid), 4096)
	except (OSError, IOError, ValueError):
		return []
	return [' '.join(r.split()) for r in text.splitlines() if r.startswith(('VmRSS:', 'Threads:'))]


def _versiune_buna(text, sufix):
	text = curata_nume(text, VERSIUNE_MAXIM)
	if not text or not any(c.isdigit() for c in text) or text.lower() in sufix.lower():
		return ''
	return text


_DATA_SURSEI = re.compile(r'^([0-9]{4})-([0-9]{2})-([0-9]{2})$')


def _cu_data_sursei(versiune, data):
	"""FAL1612L (AS1031): the version with the date of the author's commit ("data_sursei" of the information file,
	YYYY-MM-DD) as DD.MM.YYYY: "15.8+ (git 10923, b5f72b5)" -> "15.8+ (10.12.2026, git 10923, b5f72b5)",
	"2.26.11-11975" -> "2.26.11-11975 (10.12.2026)". Unchanged when the date is bad or missing, when the version
	already has it (packages that write it themselves) or when the result would be longer than VERSIUNE_MAXIM."""
	m = _DATA_SURSEI.match(data) if isinstance(data, str) else None
	if not m:
		return versiune
	an, luna, zi = (int(x) for x in m.groups())
	try:
		import datetime
		datetime.date(an, luna, zi)
	except ValueError:
		return versiune
	text = '%02d.%02d.%04d' % (zi, luna, an)
	if text in versiune:
		return versiune
	p = re.match(r'^(.*\S) \((.+)\)$', versiune)
	rez = '%s (%s, %s)' % (p.group(1), text, p.group(2)) if p else '%s (%s)' % (versiune, text)
	return rez if len(rez) <= VERSIUNE_MAXIM else versiune


def versiune_modul(sistem, sufix, descriere=''):
	"""The real version of the module, shown next to its name (screen and web page): "versiune" of
	DOSAR_INFORMATII/<sufix>.json (our packages), with the date of the author's commit ("data_sursei", FAL1612L);
	otherwise the first word of the script title that starts with a digit ("Modul 2.26.11-11975" -> 2.26.11-11975).
	'' when unknown or when the name already has it (a script modul_15.8). Read only, the module is not run."""
	if not _SUFIX_BUN.match(sufix or ''):
		return ''
	try:
		date = json.loads(sistem.citeste('%s/%s.json' % (DOSAR_INFORMATII, sufix), INFORMATII_MAXIM))
		v = date.get('versiune') if isinstance(date, dict) else None
		if isinstance(v, str) and _versiune_buna(v, sufix):
			return _cu_data_sursei(_versiune_buna(v, sufix), date.get('data_sursei'))
	except (OSError, IOError, ValueError):
		pass
	for cuvant in (descriere or '').split():
		cuvant = cuvant.strip(',;:()[]')
		if len(cuvant) >= 2 and re.match(r'^[vV]?[0-9]', cuvant):
			return _versiune_buna(cuvant, sufix)
	return ''


def citeste(sistem=None, fel=None, procese=True):
	"""Status for a type (without type: the first from feluri()). Fast (a few small files and /proc/*/exe), so it also works on
	the enigma2 thread."""
	sistem = sistem or SistemAcces()
	if fel is None:
		fel = (feluri(sistem) or [''])[0]
	st = Stare(fel)
	leg = DOSAR_SCRIPTURI + '/' + fel
	try:
		b = posixpath.basename(sistem.legatura(leg))
		st.legatura = 'legatura'
		if b.startswith(fel + '.'):
			st.ales = b[len(fel) + 1:]
	except (OSError, ValueError):
		st.legatura = 'fisier' if sistem.exista(leg) else 'lipsa'
	st.are_gol = sistem.executabil(leg + '.' + SUFIX_GOL)
	# Use one snapshot for both the running and unclaimed executables.
	toate = citeste_scripturi(sistem)
	scripturi = _scripturi_fel(sistem, fel, toate)
	pids = pornite(sistem, scripturi) if procese else {}
	for s in scripturi:
		e = Emulator(fel, s)
		e.ales = st.legatura == 'legatura' and s.sufix == st.ales
		e.pids = pids.get(s.nume, [])
		e.versiune = versiune_modul(sistem, s.sufix, e.descriere)
		st.emulatoare.append(e)
	st.emulatoare.sort(key=lambda e: (e.sufix.lower(), e.sufix))
	st.fara_script = programe_fara_script(sistem, toate.values(), fel) if fel else []
	st.ecm = randuri_ecm(sistem)
	return st


def _modul_pregatire(nume):
	try:
		return __import__('Components.' + nume, fromlist=[nume])
	except ImportError:  # PC tests: module loaded from the Components folder
		return __import__(nume)


def pregateste_scripturi(sistem, reinstalare=True):
	"""0.7.7, before reading the list: (1) modules placed as scripts of a module manager in Extensions (outside /etc/init.d)
	receive their <type>.<id> script written by the image, so they appear in the list like any module
	(Components/HdsAdaptorModule.py); (2) module scripts installed from packages, deleted by removing another package, are put back
	from their copy (Components/HdsPazaScripturi.py). `reinstalare`=False (preparation on a thread, PSC6): without
	automatic package reinstallation, which only starts from the enigma2 thread (HdsPazaScripturi.reinstaleaza_daca_lipsesc). Do not
	discard."""
	_reface_scriptul_gol(sistem)
	for nume in ('HdsPazaScripturi', 'HdsAdaptorModule'):
		try:
			m = _modul_pregatire(nume)
			if nume == 'HdsPazaScripturi':
				m.sincronizeaza(sistem, reinstalare=reinstalare)
			else:
				m.sincronizeaza(sistem)
		except Exception as e:
			_jurnal("%s: %r" % (nume, e))
	_comenzi_pluginuri(sistem)


# Some extensions know only the short name and require "-b" after writing. We go
# through init so that sources from root are also reread, with the setting from image.
_VARIANTE = {'oscam': ('oscam', 'oscam-emu', 'oscam-smod', 'oscam-modern', 'oscam-retuned'), 'ncam': ('ncam',)}
_ZAVOR_COMENZI = threading.Lock()


def _lansator(nume, tranzitie=True):
	# The choice is read on call, including after a change made from outside the interface.
	# NCI1812A: the start and the restart go through the image transition helper when it is there (LANSATOR_TRANZITIE);
	# tranzitie=False gives the exact text of the earlier images, which _comanda_scurta still replaces.
	tinte = '|'.join('softcam.' + v for v in _VARIANTE[nume])
	if tranzitie:
		cap = ('tranzitie=\n[ -x %s ] && tranzitie=%s\n' % (LANSATOR_TRANZITIE, LANSATOR_TRANZITIE))
		prin = '$tranzitie '
	else:
		cap = prin = ''
	return ('''#!/bin/sh
# HD Satelit: comanda scurta a modulului ales
%sales=$(readlink /etc/init.d/softcam)
case "$ales" in
	/etc/init.d/*) ales=${ales#/etc/init.d/} ;;
esac
case "$ales" in
	%s) activ=${ales#softcam.} ;;
	*) activ= ;;
esac
if [ "$#" -eq 1 ] && [ "$1" = -b ]; then
	[ -n "$activ" ] || exit 1
	exec %s/etc/init.d/softcam restart
fi
program=%s
if [ ! -x "/usr/softcams/$program" ]; then
	[ -n "$activ" ] || exit 1
	program=$activ
fi
if [ "$#" -eq 0 ]; then
	exec %s"/etc/init.d/softcam.$program" start
fi
exec "/usr/softcams/$program" "$@"
''' % (cap, tinte, prin, nume, prin)).encode('ascii')


def _comanda_scurta(sistem, nume, activa):
	cale = sistem.cale('/usr/bin/' + nume)
	binar = '/usr/softcams/' + nume
	text = _lansator(nume)
	try:
		initial = os.lstat(cale)
	except FileNotFoundError:
		initial = None
	exista = initial is not None
	if not activa and (not exista or sistem.executabil(binar)):
		return
	if exista and not os.path.islink(cale):
		if not os.path.isfile(cale) or os.stat(cale).st_size > 2048:
			return
		with open(cale, 'rb') as f:
			vechi = f.read(2049)
		if vechi == text:
			if not activa and os.path.samestat(initial, os.lstat(cale)):
				os.unlink(cale)
			return
		# Only the exact forms from package and from bin_links. A personal script remains untouched.
		init = '/etc/init.d/softcam.' + nume
		if vechi not in (
			_lansator(nume, tranzitie=False),
			('#!/bin/sh\nif [ "$#" -eq 0 ]; then\nexec %s start\nfi\nexec %s "$@"\n' % (init, binar)).encode(),
			("#!/bin/sh\n# HDS: bare launch uses the complete init transition.\n"
			 "if [ \"$#\" -eq 0 ]; then\nexec '%s' start\nfi\nexec '%s' \"$@\"\n" % (init, binar)).encode()):
			return
	elif exista and os.readlink(cale).replace(os.sep, '/') != binar:
		return
	if not activa:
		return
	fd, nou = tempfile.mkstemp(prefix='.hds-comanda-', dir=os.path.dirname(cale))
	try:
		with os.fdopen(fd, 'wb') as f:
			f.write(text)
		os.chmod(nou, 0o755)
		if exista:
			acum = os.lstat(cale)
			if os.path.samestat(initial, acum) and initial.st_mtime_ns == acum.st_mtime_ns:
				os.replace(nou, cale)
		else:
			os.link(nou, cale)
	finally:
		if os.path.exists(nou):
			os.unlink(nou)


def _dosar_scurt(sistem, ales):
	# The intermediary identifies our link on module change. A real folder
	# or a link placed by user is not moved and not deleted.
	baza = sistem.cale('/etc/tuxbox/config')
	cale = os.path.join(baza, 'oscam')
	marca = '.hds-oscam-activ'
	dest = os.path.join(baza, marca)
	if os.path.lexists(cale) and not (os.path.islink(cale) and os.readlink(cale) == marca):
		return
	if os.path.lexists(dest) and not (os.path.islink(dest) and os.readlink(dest) in _VARIANTE['oscam']):
		return
	if ales not in _VARIANTE['oscam'][1:] or not os.path.isdir(os.path.join(baza, ales)):
		if os.path.islink(cale):
			os.unlink(cale)
		if os.path.islink(dest):
			os.unlink(dest)
		return
	if not os.path.islink(dest):
		os.symlink(ales, dest, target_is_directory=True)
	elif os.readlink(dest) != ales:
		# On receiver the link is changed in one piece. Windows does not
		# allow direct replacement of a link to a directory.
		with tempfile.TemporaryDirectory(prefix='.hds-ales-', dir=baza) as tmp:
			nou = os.path.join(tmp, marca)
			os.symlink(ales, nou, target_is_directory=True)
			if os.name == 'nt':
				os.unlink(dest)
			os.replace(nou, dest)
	if not os.path.islink(cale):
		os.symlink(marca, cale, target_is_directory=True)


def _comenzi_pluginuri(sistem):
	"""On interface startup, after installation and on selection from menu or web. Does not condition startup."""
	if os.name == 'nt' and getattr(sistem, 'acces_nativ', lambda: False)():
		return
	with _ZAVOR_COMENZI:
		ales = ''
		try:
			tinta = os.readlink(sistem.cale('/etc/init.d/softcam')).removeprefix('/etc/init.d/')
			if tinta.startswith('softcam.'):
				sufix = tinta[8:]
				if any(sufix in v for v in _VARIANTE.values()) and sistem.executabil('/etc/init.d/' + tinta) \
						and sistem.executabil('/usr/softcams/' + sufix):
					ales = sufix
		except (OSError, ValueError):
			pass
		try:
			_dosar_scurt(sistem, ales)
		except OSError as e:
			_jurnal('dosar modul: errno=%s' % e.errno)
		for nume, variante in _VARIANTE.items():
			try:
				_comanda_scurta(sistem, nume, ales in variante)
			except OSError as e:
				_jurnal('comanda modul: errno=%s' % e.errno)


def _opkg_lucreaza(sistem):
	try:
		from Components import HdsPazaScripturi as P
	except ImportError:
		import HdsPazaScripturi as P
	return bool(P.opkg_lucreaza(sistem))


def _retine_scripturi_recuperate(sistem, fel, dosar):
	"""Recovered modules predate the repair. Do not treat them as new installations."""
	stiute = _citeste_json(sistem, FISIER_STIUTE)
	if not stiute or not isinstance(stiute.get('feluri'), dict):
		return  # The first watchdog scan already takes a baseline.
	vechi = stiute['feluri'].get(fel, [])
	if not isinstance(vechi, list):
		return
	recuperate = [n for n in os.listdir(dosar) if fel_script_standard(n) == fel and n not in vechi]
	if recuperate:
		stiute['feluri'][fel] = vechi + sorted(recuperate)
		_scrie_json(sistem, FISIER_STIUTE, stiute)


def _reface_scriptul_gol(sistem, fel='softcam'):
	"""Restore only missing entries. Never replace a selection, including a dangling link."""
	nou = None
	try:
		dosar = sistem.cale(DOSAR_SCRIPTURI)
		os.makedirs(dosar, exist_ok=True)
		link = os.path.join(dosar, fel)
		gol = link + '.' + SUFIX_GOL
		if not os.path.lexists(gol):
			if _opkg_lucreaza(sistem):
				return
			if not os.path.lexists(link):
				_retine_scripturi_recuperate(sistem, fel, dosar)
			fd, nou = tempfile.mkstemp(prefix='.hds-modul-gol-', dir=dosar)
			with os.fdopen(fd, 'w', encoding='ascii', newline='\n') as f:
				f.write('#!/bin/sh\nexit 0\n')
			os.chmod(nou, 0o755)
			try:
				os.link(nou, gol)
			except FileExistsError:
				pass
		if not os.path.lexists(link):
			try:
				os.symlink(fel + '.' + SUFIX_GOL, link)
			except FileExistsError:
				pass
	except OSError as e:
		_jurnal('refacere script gol: errno=%s' % e.errno)
	finally:
		if nou is not None:
			try:
				os.unlink(nou)
			except OSError:
				pass


def feluri_de_aratat(sistem=None, pregateste=True):
	"""[Status]: the first type (regular modules) always, the others (card servers) only when they have at least one
	script. `pregateste`=False: without pregateste_scripturi (reading on a thread, see CitirePeFir; scripts are prepared by the
	enigma2 thread)."""
	sistem = sistem or SistemAcces()
	if pregateste:
		pregateste_scripturi(sistem)
	rez = []
	for i, fel in enumerate(feluri(sistem)):
		st = citeste(sistem, fel)
		if i == 0 or st.emulatoare:
			rez.append(st)
	return rez


def dosar_configurare_web(argumente):
	"""Same convention as intrare_cam: -c FOLDER, --config-dir FOLDER or --config-dir=FOLDER."""
	dosar = None
	for i, a in enumerate(argumente):
		if a in ('-c', '--config-dir') and i + 1 < len(argumente):
			dosar = argumente[i + 1]
		elif a.startswith('--config-dir='):
			dosar = a.split('=', 1)[1]
	if not dosar or not dosar.startswith('/') or any(ord(c) < 32 or ord(c) == 127 for c in dosar):
		return None
	return posixpath.normpath(dosar)


_SPATII_SCRIPT = ' \t\r\n'
_SEMNE_SCRIPT = ';&|<>'
# Lines that do not start the module: script utilities and command interpreters, recognized by name
# (sh and all those ending in sh), so their -c argument (a command) is not taken as a folder.
_UNELTE_SCRIPT = ('echo', 'printf', 'test', '[', 'cat', 'env')
_INTERPRETOR_SCRIPT = re.compile(r'^[a-z]{0,3}sh$')


def _imparte_cuvinte(text):
	"""Splits a script line into words, without running it: spaces separate words, a string of signs ;&|<> is a word
	of its own, '...' keeps everything, in "..." backslash escapes only " and backslash, outside backslash escapes any
	sign, # outside quotes starts a comment (and in the middle of a word: _cuvinte_config_script escapes before #
	which in shell would not start a comment). Unclosed quotes or backslash at the end -> ValueError.
	Same rules as shlex.shlex(text, posix=True, punctuation_chars=';&|<>') with whitespace_split, which the CAM
	screen rule does not allow in this file (equivalence test: teste/test_module_cuvinte_script_071.py)."""
	cuvinte, cuvant, are_cuvant, i, n = [], [], False, 0, len(text)
	while i < n:
		c = text[i]
		if c in _SPATII_SCRIPT:
			if are_cuvant:
				cuvinte.append(''.join(cuvant))
				cuvant, are_cuvant = [], False
			i += 1
		elif c in _SEMNE_SCRIPT:
			if are_cuvant:
				cuvinte.append(''.join(cuvant))
				cuvant, are_cuvant = [], False
			j = i
			while j < n and text[j] in _SEMNE_SCRIPT:
				j += 1
			cuvinte.append(text[i:j])
			i = j
		elif c == '#':
			break
		elif c == '\\':
			if i + 1 >= n:
				raise ValueError('No escaped character')
			cuvant.append(text[i + 1])
			are_cuvant = True
			i += 2
		elif c == "'":
			j = text.find("'", i + 1)
			if j < 0:
				raise ValueError('No closing quotation')
			cuvant.append(text[i + 1:j])
			are_cuvant = True
			i = j + 1
		elif c == '"':
			i += 1
			while True:
				if i >= n:
					raise ValueError('No closing quotation')
				d = text[i]
				if d == '"':
					i += 1
					break
				if d == '\\' and i + 1 < n and text[i + 1] in '"\\':
					cuvant.append(text[i + 1])
					i += 2
				else:
					cuvant.append(d)
					i += 1
			are_cuvant = True
		else:
			cuvant.append(c)
			are_cuvant = True
			i += 1
	if are_cuvant:
		cuvinte.append(''.join(cuvant))
	return cuvinte


_PARTI_SHELL = re.compile(r"""'[^']*'|"(?:\\.|[^"\\])*"|\\.|[^'"\\]+""")
_EXPANSIUNE_SHELL = re.compile(r'\\.|\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))|\$|`')
_ATRIBUIRE_CONFIG = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)=')
_MARCA_CONFIG = re.compile('\x01([0-9]+)\x02')


def _cuvinte_config_script(linie, valori):
	"""Only words and simple variables; no shell evaluation or command substitution."""
	if '\x01' in linie or '\x02' in linie:
		return []
	inlocuiri = []
	atribuire = re.match(r'^\s*(?:(?:export|readonly|local)\s+)?[A-Za-z_][A-Za-z0-9_]*=', linie)
	def parte(m):
		text = m.group(0)
		if text.startswith(("'", '\\')):
			return text
		if not text.startswith('"'):
			# _imparte_cuvinte (like shlex) takes any # as the start of a comment; shell only at the beginning of a word.
			text = ''.join('\\#' if c == '#' and m.start() + i > 0 and
				linie[m.start() + i - 1] not in ' \t\r\n;&|<>()' else c for i, c in enumerate(text))
		def expansiune(v):
			if v.group(0).startswith('\\'):
				return v.group(0)
			valoare = valori.get(v.group(1) or v.group(2))
			# Without quotes, the shell can split the value or expand a file pattern.
			if not atribuire and not text.startswith('"') and valoare is not None and re.search(r'[\s*?\[]', valoare):
				valoare = None
			inlocuiri.append(valoare)
			return '\x01%d\x02' % (len(inlocuiri) - 1)
		return _EXPANSIUNE_SHELL.sub(expansiune, text)
	try:
		cuvinte = _imparte_cuvinte(_PARTI_SHELL.sub(parte, linie))
		for i, cuvant in enumerate(cuvinte):
			if any(inlocuiri[int(m.group(1))] is None for m in _MARCA_CONFIG.finditer(cuvant)):
				return []
			cuvinte[i] = _MARCA_CONFIG.sub(lambda m: inlocuiri[int(m.group(1))], cuvant)
		return cuvinte
	except ValueError:
		return []


# Module scripts from our feed (from 13.11.2026) choose the folder only at startup, CONFDIR=$(choose_confdir): the package
# folder (OWNDIR, where installation puts the initial configuration) or the original place where the user keeps their files
# (one of the ORIGDIRS); the one chosen at the last startup is written in LASTDIR. Without running the script (only start,
# stop and restart are started here), the three are read as simple assignments.
_ALEGERE_LA_PORNIRE = re.compile(r'''^[ \t]*CONFDIR=["']?\$\([ \t]*choose_confdir[ \t]*\)["']?[ \t]*$''', re.M)


def _dosar_bun(dosar):
	return dosar_configurare_web(['--config-dir', dosar]) if isinstance(dosar, str) else None


_script_cache = {}
_script_lock = threading.Lock()


def _citeste_script_config(text):
	# A poll may ask for the same script three times. Cache only the static
	# directory hints. The live selection file is still read on each call.
	import hashlib
	key = hashlib.sha256(text[:SCRIPT_CONFIG_MAXIM].encode("utf-8", "surrogatepass")).digest()
	with _script_lock:
		hit = _script_cache.get(key)
	if hit is None:
		dirs, values = _analizeaza_script_config(text)
		hit = frozenset(dirs), {k: values[k] for k in ("OWNDIR", "ORIGDIRS", "LASTDIR", "CONF") if k in values}
		with _script_lock:
			if len(_script_cache) >= 16:
				_script_cache.pop(next(iter(_script_cache)))
			_script_cache[key] = hit
	return set(hit[0]), hit[1].copy()


def _analizeaza_script_config(text):
	"""(folders from script startups, simple assignments from the top level)"""
	valori, dosare, nivel = {}, set(), 0
	for linie in text[:SCRIPT_CONFIG_MAXIM].replace('\\\r\n', '').replace('\\\n', '').splitlines():
		if re.match(r'^\s*(if|case|for|while|until)\b', linie):
			nivel += 1
		elif re.match(r'^\s*(fi|esac|done)\b', linie):
			nivel = max(0, nivel - 1)
		cuvinte = _cuvinte_config_script(linie, valori)
		if not cuvinte:
			# A subsequent dynamic assignment must not leave the old value valid.
			atribuire = re.match(r'^\s*(?:(?:export|readonly|local)\s+)?([A-Za-z_][A-Za-z0-9_]*)=', linie)
			if atribuire:
				valori.pop(atribuire.group(1), None)
			continue
		# Some launchers keep entire start branch on one line,
		# with a check before command. We work on words, not on text
		# between quotes, and do not interpret script.
		if cuvinte[0] == 'start)':
			cuvinte = cuvinte[1:]
			if ';' in cuvinte:
				i = cuvinte.index(';')
				if cuvinte[0] not in ('pidof', 'test', '[') or cuvinte[i - 3:i] != ['&&', 'exit', '0']:
					continue
				cuvinte = cuvinte[i + 1:]
			if not cuvinte or not cuvinte[0].startswith('/') or ';' in cuvinte:
				continue
		for i, cuvant in enumerate(cuvinte):
			if cuvant and all(c in ';&|<>' for c in cuvant):
				if any(_ATRIBUIRE_CONFIG.match(c) for c in cuvinte[i + 1:]):
					# We do not evaluate chained commands or conditional assignments via && / ||.
					for c in cuvinte:
						m = _ATRIBUIRE_CONFIG.match(c)
						if m:
							valori.pop(m.group(1), None)
					cuvinte = []
				else:
					cuvinte = cuvinte[:i]
				break
		if cuvinte and cuvinte[0] in ('export', 'readonly', 'local'):
			cuvinte = cuvinte[1:]
		while cuvinte and _ATRIBUIRE_CONFIG.match(cuvinte[0]):
			nume, valoare = cuvinte.pop(0).split('=', 1)
			if nivel:
				valori.pop(nume, None)
			else:
				valori[nume] = valoare
		if nivel and cuvinte and cuvinte[0] == 'start)':
			cuvinte = cuvinte[1:]
		if cuvinte and cuvinte[0] == 'exec':
			cuvinte = cuvinte[1:]
		if not cuvinte:
			continue
		program = cuvinte[0]
		nume_program = posixpath.basename(program)
		if nume_program in _UNELTE_SCRIPT or _INTERPRETOR_SCRIPT.match(nume_program):
			continue
		if posixpath.basename(program) == 'start-stop-daemon':
			# Module options are after --; the tool's options are not the module configuration.
			if '--start' not in cuvinte or '--' not in cuvinte:
				continue
			if 'DAEMON' in valori:
				if '--exec' not in cuvinte or cuvinte[cuvinte.index('--exec') + 1:][:1] != [valori['DAEMON']]:
					continue
			cuvinte = cuvinte[cuvinte.index('--') + 1:]
		elif not program.startswith('/'):
			continue
		elif 'DAEMON' in valori and program != valori['DAEMON']:
			continue
		dosar = dosar_configurare_web(cuvinte)
		if dosar is not None:
			dosare.add(dosar)
	return dosare, valori


def dosare_alese_din_script(text, valori=None):
	"""Return (OWNDIR, allowed directories, LASTDIR) for dynamic launchers."""
	text = text[:SCRIPT_CONFIG_MAXIM]
	if not _ALEGERE_LA_PORNIRE.search(text):
		return None
	if valori is None:
		_dosare, valori = _citeste_script_config(text)
	propriu = _dosar_bun(valori.get('OWNDIR'))
	if propriu is None:
		return None
	locuri = [propriu] + [d for d in (_dosar_bun(x) for x in valori.get('ORIGDIRS', '').split()) if d]
	ultimul = valori.get('LASTDIR')
	ultimul = ultimul if isinstance(ultimul, str) and ultimul.startswith('/') else None
	return propriu, locuri, ultimul


def dosar_configurare_din_script(text):
	"""Arguments of a direct startup or start-stop-daemon, with simple assignments. Ambiguous -> unknown. A script that
	chooses the folder at startup gives the package folder (OWNDIR)."""
	dosare, _valori = _citeste_script_config(text)
	if len(dosare) == 1:
		return next(iter(dosare))
	if not dosare:
		ales = dosare_alese_din_script(text)
		if ales:
			return ales[0]
	return None


def dosar_ales_ultima_data(sistem, text, generatie=None):
	"""Only accept LASTDIR from the script's allowed directories and its own runtime tree."""
	ales = dosare_alese_din_script(text)
	if not ales or not ales[2]:
		return None
	if generatie and (posixpath.dirname(generatie) != posixpath.join(ales[0], '.hds-import') or
			not re.fullmatch(r'gen-[\w-]+|current', posixpath.basename(generatie))):
		return None
	try:
		dosar = _dosar_bun(sistem.citeste(ales[2], 256).strip())
	except (OSError, IOError, ValueError):
		return None
	return dosar if dosar in ales[1] else None


def dosare_configurare(sistem=None, stari=None, pentru_pluginuri=False):
	"""Keep the live process directory for monitoring. Editors need the persistent source."""
	sistem = sistem or SistemAcces()
	if stari is None:
		stari = feluri_de_aratat(sistem, pregateste=False) if pentru_pluginuri else feluri_de_aratat(sistem)
	rez = []
	for st in stari:
		for e in st.emulatoare:
			plugin = configurare_plugin(sistem, e) if pentru_pluginuri else None
			if plugin:
				# The .conf check already confirmed the source directory.
				rez.append({'fel': st.fel, 'sufix': e.sufix, 'plugin': plugin, 'exista': True,
					'dosar': posixpath.dirname(plugin['fisier']).rstrip('/') + '/'})
				continue
			dosar = None
			for pid in e.pids[:PROGRAME_MAXIM]:
				try:
					argumente = sistem.citeste('/proc/%d/cmdline' % pid, 8192).split('\0')[1:]
					dosar = dosar_configurare_web(argumente)
				except (OSError, IOError, ValueError):
					continue
				if dosar is not None:
					break
			if dosar is None:
				try:
					text = sistem.citeste(e.cale, SCRIPT_CONFIG_MAXIM)
					dosar = dosar_ales_ultima_data(sistem, text) or dosar_configurare_din_script(text)
				except (OSError, IOError, ValueError):
					pass
			if pentru_pluginuri and dosar and '.hds-import' in dosar.split('/'):
				dosar = None
			rez.append({'fel': st.fel, 'sufix': e.sufix, 'dosar': dosar.rstrip('/') + '/' if dosar else '',
				'exista': bool(dosar and os.path.isdir(sistem.cale(dosar)))})
	return rez


def nume_configurari_web(comm, exe):
	"""Process/executable name and their root, in the same order as the browser; no module names in code. At the end
	also the same names in lowercase (a program renamed with uppercase still reads the configuration in lowercase)."""
	rez = []
	for nume in (comm, posixpath.basename(exe or '')):
		for n in (nume, re.split(r'[-_.]', nume or '')[0]):
			if n and _SUFIX_BUN.match(n) and n + '.conf' not in rez:
				rez.append(n + '.conf')
	for n in list(rez):
		if n.lower() not in rez:
			rez.append(n.lower())
	if any(n.lower() == 'novacampro.conf' for n in rez) and 'oscam.conf' not in rez:
		rez.insert(0, 'oscam.conf')
	return rez


def port_web_din_randuri(randuri):
	"""Only httpport from [webif]. Does not keep or return other settings; + means HTTPS. OSW2012A: read the way the
	module reads it when [webif] (or httpport) is written more than once: the LAST httpport gives the port, while a "+"
	met on the way keeps HTTPS on (a receiver with "+8888" then "8888" serves HTTPS on 8888)."""
	sectiune, valoare, ssl = '', None, False
	for rand in randuri:
		r = rand.decode('utf-8', 'replace') if isinstance(rand, bytes) else rand
		r = r.split('#', 1)[0].split(';', 1)[0].strip()
		if r.startswith('[') and r.endswith(']'):
			sectiune = r[1:-1].strip().lower()
		elif sectiune == 'webif' and re.match(r'^httpport\s*=', r, re.IGNORECASE):
			valoare = r.split('=', 1)[1].strip()
			ssl = ssl or valoare.startswith('+')
	if valoare is None or not re.match(r'^\+?[0-9]{1,5}$', valoare):
		return None
	port = int(valoare)
	return {'port': port, 'protocol': 'https' if ssl else 'http'} if 0 < port < 65536 else None


def date_web_din_randuri(randuri):
	"""Adds values for display, keeping the port reader unchanged."""
	randuri = list(randuri)
	rez = port_web_din_randuri(randuri)
	if rez is None:
		return None
	sectiune = ""
	for rand in randuri:
		r = (rand.decode("utf-8", "replace") if isinstance(rand, bytes) else rand).strip()
		antet = r.split("#", 1)[0].split(";", 1)[0].strip()
		if antet.startswith("[") and antet.endswith("]"):
			sectiune = antet[1:-1].strip().lower()
		elif sectiune == "webif" and r and not r.startswith(("#", ";")) and "=" in r:
			k, v = r.split("=", 1)
			k = k.strip().lower()
			if k in ("httpuser", "httppwd"):
				rez["utilizator" if k == "httpuser" else "parola"] = v.strip()
	return rez


def _port_web_configurare(sistem, cale):
	"""Limited reading, line by line; configuration content is not copied or written to the log."""
	def randuri(fisier):
		ramas = CONFIG_WEB_MAXIM
		while ramas > 0:
			rand = fisier.readline(ramas + 1)
			if not rand or len(rand) > ramas:
				return
			ramas -= len(rand)
			yield rand
	try:
		with open(sistem.cale(cale), 'rb') as fisier:
			return date_web_din_randuri(randuri(fisier))
	except (OSError, IOError, ValueError):
		return None


def eticheta_modul(e):
	"""Module name to show: the suffix, with the actual version next to it when known
	(„module 15.8+ (git 10909, 91d9ec1)”)."""
	return e.sufix + (' ' + e.versiune if e.versiune else '')


# Where to search for the configuration of a module started WITHOUT -c / --config-dir (then the module reads the folder written
# in its program, which we cannot find without running it): first the folders from its script, then the usual places for modules
# from enigma2 feeds, each also with the module name folder in it (<loc>/<name>, like /etc/tuxbox/config/<name>). Intentional
# exception to the no-paths-at-top-of-file rule, like NUME_MODULE_CUNOSCUTE. A folder found this way is believed only if
# the module's processes are actually listening on the read port (porturi_procese); only httpport is read, as before.
DOSARE_CONFIG_OBISNUITE = ('/etc/tuxbox/config', '/var/tuxbox/config', '/usr/keys', '/var/keys', '/var/etc',
	'/usr/local/etc', '/etc')
DOSARE_GHICITE_MAXIM = 64


def porturi_procese(sistem, pids, ascultare=None):
	"""TCP ports on which `pids` processes of a module listen (the watchdog and its child: the socket is usually held by
	the child), from /proc/net/tcp, /proc/net/tcp6, and /proc/<pid>/fd. `ascultare` = {inode: (address, port)} read
	once by the caller, or None. Read-only, no connection."""
	if ascultare is None:
		ascultare = porturi_in_ascultare(sistem)
	rez = set()
	for pid in pids[:PROGRAME_MAXIM]:
		try:
			p = citeste_proces(sistem, pid)
		except Exception:
			p = None
		if p is None:
			continue
		for inode in p.socketuri:
			if inode in ascultare:
				rez.add(ascultare[inode][1])
	return rez


def dosare_ghicite(nume_conf, dosare_script=()):
	"""Folders where to search for the configuration of a module started without -c, in order: those from its script,
	then DOSARE_CONFIG_OBISNUITE, each first with the module name folder (names from `nume_conf` and their beginnings up to a
	dash: a program renamed <name>-<something> usually keeps its configuration in the <name> folder). No duplicates, at
	most DOSARE_GHICITE_MAXIM."""
	radacini = []
	for n in nume_conf:
		r = n[:-len('.conf')] if n.endswith('.conf') else n
		parti = r.split('-')
		for i in range(len(parti), 0, -1):
			p = '-'.join(parti[:i])
			if p and p not in radacini:
				radacini.append(p)
	rez = []
	for d in list(dosare_script or ()) + [posixpath.join(b, r) for b in DOSARE_CONFIG_OBISNUITE for r in radacini + ['']]:
		d = posixpath.normpath(d) if d else ''
		if d.startswith('/') and d not in rez:
			rez.append(d)
	return rez[:DOSARE_GHICITE_MAXIM]


def _interfata_din_dosar(sistem, dosar, nume_conf):
	"""{port, protocol} from the first <folder>/<name> configuration that exists (order from `nume_conf`), or None."""
	for nume in nume_conf:
		cale = posixpath.join(dosar, nume)
		if os.path.isfile(sistem.cale(cale)):
			return _port_web_configurare(sistem, cale)
	return None


def _dosare_din_script(sistem, cale):
	"""Folder chosen at last boot and the one written in the module script (as dosare_configurare), without running it."""
	try:
		text = sistem.citeste(cale, SCRIPT_CONFIG_MAXIM)
	except (OSError, IOError, ValueError):
		return []
	return [d for d in (dosar_ales_ultima_data(sistem, text), dosar_configurare_din_script(text)) if d]


def interfata_modul(sistem, pids, cale_script=None, citite=None):
	"""{port, protocol} of the web interface of a running module (its processes `pids`), or None. The folder from the
	command line (-c, --config-dir) is trusted as before. When no process has the folder in the command line, it searches
	in dosare_ghicite (first the script folders `cale_script`), and the found port is trusted only if the module's
	processes are actually listening on it. `citite` = {} held by the caller, so /proc/net/tcp is read only once."""
	citite = {} if citite is None else citite
	nume_toate, are_dosar = [], False
	for pid in pids[:PROGRAME_MAXIM]:
		baza = '/proc/%d' % pid
		try:
			argumente = sistem.citeste(baza + '/cmdline', 8192).split('\0')[1:]
			comm = sistem.citeste(baza + '/comm', 256).strip()
			exe = sistem.legatura(baza + '/exe')
		except (OSError, IOError, ValueError):
			continue
		if exe.endswith(_STERS):
			exe = exe[:-len(_STERS)]
		nume_conf = nume_configurari_web(comm, exe)
		dosar = dosar_configurare_web(argumente)
		if dosar is None:
			nume_toate.extend(n for n in nume_conf if n not in nume_toate)
			continue
		are_dosar = True
		interfata = _interfata_din_dosar(sistem, dosar, nume_conf)
		if interfata:
			return interfata
	if are_dosar or not nume_toate:
		return None
	porturi = None
	dosare = _dosare_din_script(sistem, cale_script) if cale_script else []
	for dosar in dosare_ghicite(nume_toate, dosare):
		interfata = _interfata_din_dosar(sistem, dosar, nume_toate)
		if not interfata:
			continue
		if porturi is None:
			if 'ascultare' not in citite:
				citite['ascultare'] = porturi_in_ascultare(sistem)
			porturi = porturi_procese(sistem, pids, citite['ascultare'])
		if interfata['port'] in porturi:
			return interfata
	return None


def interfete_web(sistem=None, stari=None, externe=True):
	"""Active modules that have a web interface: [{type, suffix, version, label, protocol, port}], port/protocol from their
	configuration, without connections. Called on a separate thread. A single source for the screen, Conditional
	Access page, first web page and top bar (GET /api/conditional-access-interfaces); the address is made by each from
	the receiver's address: <protocol>://<host>:<port>/. First the modules from the list (types in their order), then
	those started by another program (pornite_de_alt_program): these have type '', suffix and label = process name and
	pid = their first PID (of their line on the screen and Conditional Access page)."""
	sistem = sistem or SistemAcces()
	stari = feluri_de_aratat(sistem) if stari is None else stari
	rez = []
	citite = {}
	for st in stari:
		for e in st.emulatoare:
			if not e.pids:
				continue
			interfata = interfata_modul(sistem, e.pids, e.cale, citite)
			if interfata:
				rez.append(dict(interfata, fel=st.fel, sufix=e.sufix, versiune=e.versiune, eticheta=eticheta_modul(e)))
	if not externe:
		return rez
	for a in pornite_de_alt_program(sistem, stari, descriptori=False):
		interfata = interfata_modul(sistem, a['pids'], None, citite)
		if interfata:
			rez.append(dict(interfata, fel='', sufix=a['nume'], versiune='', eticheta=a['nume'], pid=a['pids'][0]))
	return rez


# ---------------------------------------------------------------- web panel disabled in configuration (0.8.0
# OSC0) processed (Vu+ Uno4K, forum 800): oscam.conf without [webif], so no address opens the module panel, and the screen
# didn't say why. For a module running without a web interface (interfete_web didn't find it) its configuration is searched
# (folder from command line, otherwise guessed folders, like interfata_modul): if it exists and has no httpport in [webif]
# (or httpport = 0), the module screen and Conditional Access page say "Web panel is disabled in module configuration",
# and a key adds it: [webif] with httpport = PANOU_PORT and httpallowed for home networks (like our files from the feed),
# rest of configuration untouched, old copy next to it (<name>.conf.no-panel), then module restarted. Modules without
# .conf configuration (CCcam and others) do not appear. Read-only until key press.
PANOU_PORT = 8888
PANOU_PERMIS = '127.0.0.1,192.168.0.0-192.168.255.255,10.0.0.0-10.255.255.255,172.16.0.0-172.31.255.255'
PANOU_COPIE = '.fara-panou'
# the configuration files whose web panel is httpport in [webif] (OSCam and its forks, NCam), by name
CONFIGURARI_WEBIF = ('oscam.conf', 'ncam.conf')


def fara_dvbapi(sistem=None, stari=None):
	"""Running OSCam/NCam with a proven active directory and missing/disabled DVB API. Worker only."""
	_ = _tr_dvbapi
	sistem = sistem or SistemAcces()
	stari = feluri_de_aratat(sistem) if stari is None else stari
	rez = _fara_dvbapi_date(sistem, stari)
	for rand in rez:
		lipsa = rand.pop('lipsa')
		rand['mesaj'] = (_('Module cannot decrypt: configuration missing in %s.') if lipsa else
			_('Module cannot decrypt: DVB API is disabled in %s.')) % rand['cale']
	return rez


def _fara_dvbapi_date(sistem, stari):
	"""Decision snapshot; translation remains in parent, common to TV/web."""
	rez = []
	for st in stari:
		for e in st.emulatoare:
			if not e.pids:
				continue
			cale = None
			for pid in e.pids[:PROGRAME_MAXIM]:
				try:
					base = '/proc/%d' % pid
					exe = sistem.legatura(base + '/exe').removesuffix(_STERS)
					nume = next((n for n in nume_configurari_web(sistem.citeste(base + '/comm', 256).strip(), exe)
						if n in CONFIGURARI_WEBIF), None)
					if not nume:
						continue
					dosar = dosar_configurare_web(sistem.citeste(base + '/cmdline', 8192).split('\0')[1:])
					if not dosar and e.cale:
						dosar = dosar_ales_ultima_data(sistem, sistem.citeste(e.cale, SCRIPT_CONFIG_MAXIM))
					if dosar:
						cale = posixpath.join(dosar, nume)
						break
				except (OSError, ValueError):
					continue
			if not cale:
				continue
			randuri = _citeste_configurare(sistem, cale)
			if randuri is None and os.path.lexists(sistem.cale(cale)):
				continue  # unreadable or symbolic: do not offer to replace it
			if _dvbapi_pornit(randuri or []):
				continue
			rez.append({'fel': st.fel, 'sufix': e.sufix, 'cale': cale,
				'eticheta': eticheta_modul(e), 'tip': 'dvbapi',
			'lipsa': randuri is None})
	return rez


def _tr_dvbapi(text):
	try:
		return _(text)
	except NameError:
		return text


def _dvbapi_pornit(randuri):
	sectiune, enabled = '', ''
	for rand in randuri:
		r = rand.split('#', 1)[0].split(';', 1)[0].strip().lower()
		if r.startswith('[') and r.endswith(']'):
			sectiune = r[1:-1].strip()
		elif sectiune == 'dvbapi' and re.match(r'^enabled\s*=', r):
			enabled = r.split('=', 1)[1].strip()
	return enabled == '1'


def _dosar_programe(sistem, dosar):
	return _modul_pregatire('HdsAccesLocal').in_dosar_programe(sistem.cale(dosar), sistem.radacina)


def completeaza_dvbapi(cale, sistem=None):
	"""Only called after an explicit action; preserve all other settings and a byte-exact backup."""
	sistem = sistem or SistemAcces()
	# Resolve the running module again: never accept a path supplied by the browser.
	if _dosar_programe(sistem, cale) or not any(x['cale'] == cale for x in fara_dvbapi(sistem)):
		return False
	p = sistem.cale(cale)
	randuri = _citeste_configurare(sistem, cale)
	if randuri is None and os.path.lexists(p):
		return False
	noi, sectiune, exista = [], '', False
	for rand in randuri or ['[global]', '']:
		r = rand.split('#', 1)[0].split(';', 1)[0].strip().lower()
		if r.startswith('[') and r.endswith(']'):
			sectiune = r[1:-1].strip()
			noi.append(rand)
			if sectiune == 'dvbapi':
				exista = True
				noi.append('enabled = 1')
			continue
		if sectiune == 'dvbapi' and re.match(r'^enabled\s*=', r):
			continue
		noi.append(rand)
	if not exista:
		noi += ['', '[dvbapi]', 'enabled = 1', '']
	try:
		import tempfile
		import shutil
		dosar = os.path.dirname(p)
		os.makedirs(dosar, exist_ok=True)
		if os.path.realpath(dosar) != os.path.abspath(dosar):
			return False
		mod = os.stat(p).st_mode & 0o777 if randuri is not None else 0o600
		copie = p + '.fara-dvbapi'
		if randuri is not None and not os.path.lexists(copie):
			shutil.copy2(p, copie)
		fd, nou = tempfile.mkstemp(prefix='.hds-dvbapi-', dir=dosar)
		try:
			with os.fdopen(fd, 'w', encoding='utf-8', errors='surrogateescape', newline='') as f:
				f.write('\n'.join(noi))
			os.chmod(nou, mod)
			os.replace(nou, p)
		finally:
			if os.path.exists(nou):
				os.unlink(nou)
	except (OSError, ValueError):
		return False
	_jurnal('DVB API activat in %s; modulul trebuie repornit' % cale)
	return True


def _sursa_plugin(sistem, script, dosar):
	"""Resolve choose_confdir without executing the script or scanning other lists."""
	if dosar and '.hds-import' not in dosar.split('/'):
		return dosar
	if not script:
		return None
	try:
		text = sistem.citeste(script, SCRIPT_CONFIG_MAXIM)
	except (OSError, ValueError):
		return None
	return dosar_ales_ultima_data(sistem, text, dosar)


def configurare_plugin(sistem, emulator):
	"""Return only the format and editable file name. Never read or combine account lists."""
	if not emulator.pids:
		return None
	cale = configurare_modul(sistem, emulator.pids, emulator.cale, pentru_plugin=True)
	if not cale or posixpath.basename(cale) not in CONFIGURARI_WEBIF:
		return None
	return {'tip': posixpath.basename(cale)[:-5], 'fisier': cale[:-5] + '.server'}


def text_configurare_plugin(plugin):
	"""Shared by CamSetup and the web folder list."""
	tip = {'oscam': 'OSCam', 'ncam': 'NCam'}[plugin['tip']]
	return _('În setările pluginului, alege formatul %s și fișierul %s. După salvare, repornește modulul de acces.') % (tip, plugin['fisier'])


def configurare_modul(sistem, pids, cale_script=None, pentru_plugin=False):
	"""Find the running .conf. Plugin targets require an explicit path or a verified launch marker."""
	nume_toate = []
	for pid in pids[:PROGRAME_MAXIM]:
		baza = '/proc/%d' % pid
		try:
			argumente = sistem.citeste(baza + '/cmdline', 8192).split('\0')[1:]
			comm = sistem.citeste(baza + '/comm', 256).strip()
			exe = sistem.legatura(baza + '/exe')
		except (OSError, IOError, ValueError):
			continue
		if exe.endswith(_STERS):
			exe = exe[:-len(_STERS)]
		nume_conf = nume_configurari_web(comm, exe)
		dosar = dosar_configurare_web(argumente)
		if pentru_plugin:
			nume_conf = [n for n in nume_conf if n in CONFIGURARI_WEBIF]
			if dosar:
				dosar = _sursa_plugin(sistem, cale_script, dosar)
				if not dosar:
					return None
		if dosar is not None:
			for nume in nume_conf:
				cale = posixpath.join(dosar, nume)
				if os.path.isfile(sistem.cale(cale)):
					return cale
			if pentru_plugin:
				return None
			continue
		nume_toate.extend(n for n in nume_conf if n not in nume_toate)
	if not nume_toate:
		return None
	if pentru_plugin:
		# A parent without arguments must not override its child's explicit directory.
		ultimul = _sursa_plugin(sistem, cale_script, None)
		dosare = [ultimul] if ultimul else []
	else:
		dosare = dosare_ghicite(nume_toate, _dosare_din_script(sistem, cale_script) if cale_script else [])
	for dosar in dosare:
		for nume in nume_toate:
			cale = posixpath.join(dosar, nume)
			if os.path.isfile(sistem.cale(cale)):
				return cale
	return None


def _citeste_configurare(sistem, cale):
	"""Configuration lines (text), or None (missing, too large, link)."""
	p = sistem.cale(cale)
	try:
		if os.path.islink(p) or not os.path.isfile(p) or os.path.getsize(p) > CONFIG_WEB_MAXIM:
			return None
		with open(p, 'r', encoding='utf-8', errors='surrogateescape', newline='') as f:
			return f.read().split('\n')
	except (OSError, IOError, ValueError):
		return None


def jurnale_de_pastrat(sistem, emulator):
	"""Only the paths of the module's temporary logs, found while the process is still running."""
	loc = _loc_acces_local(sistem, emulator.cale, emulator.pids)
	if loc is None:
		return ()
	randuri = _citeste_configurare(sistem, posixpath.join(loc[0], loc[1] + '.conf'))
	sectiune, cai = '', []
	for rand in randuri or ():
		rand = rand.strip()
		if not rand or rand.startswith(('#', ';')):
			continue
		if rand.startswith('['):
			sectiune = rand.lower()
		elif sectiune == '[global]' and '=' in rand:
			cheie, valoare = rand.split('=', 1)
			if cheie.strip().lower() == 'logfile':
				for cale in valoare.split(';'):
					cale = posixpath.normpath(cale.strip())
					if cale.startswith('/tmp/') and cale not in cai:
						cai.append(cale)
	return tuple(cai)


def _jurnale_deschise(sistem, pids):
	"""A running module can keep logging even when its configuration is unavailable."""
	for pid in pids[:PROGRAME_MAXIM]:
		dosar = '/proc/%d/fd' % pid
		try:
			descriptori = sistem.listeaza(dosar)
		except OSError:
			continue
		for fd in descriptori[:FD_MAXIM]:
			try:
				cale = sistem.legatura(dosar + '/' + fd)
			except (OSError, ValueError):
				continue
			if cale.startswith('/tmp/') and cale.lower().endswith('.log'):
				yield cale


def _identitate_modul(sistem, pid):
	"""Include the kernel start time when available to detect a reused PID."""
	exe = _exe_proces(sistem, pid)
	try:
		date = sistem.citeste('/proc/%d/stat' % pid, 4096)
		start = int(date[date.rindex(')') + 1:].split()[19])
	except (OSError, ValueError, IndexError):
		start = None
	return exe, start


def resurse_la_stergere(sistem, scoase):
	"""Identify live resources by the selected script and process, never by a shared name prefix."""
	alese = [s for s in citeste_scripturi(sistem).values() if s.ales and s.cale not in scoase]
	procese = pornite(sistem, alese)
	for s in alese:
		pids = procese.get(s.nume, [])
		identitati = {pid: _identitate_modul(sistem, pid) for pid in pids}
		if not pids or any(not exe or exe in scoase for exe, _start in identitati.values()):
			continue
		e = Emulator(s.nume.split('.', 1)[0], s)
		e.pids = pids
		cai = set(jurnale_de_pastrat(sistem, e))
		cai.update(_jurnale_deschise(sistem, pids))
		cai.add(FISIER_ECM)
		pidfile = fisier_pid(sistem, pids)
		if pidfile:
			# A surviving supervisor does not make a dead worker's PID valid.
			cai.discard(pidfile)
			for pid in pids:
				if _pid_in_fisier(sistem, pidfile, (pid,)):
					yield s, {pid: identitati[pid]}, (pidfile,)
					break
		yield s, identitati, cai


def modul_inca_ales(sistem, script, identitati):
	"""Never reintroduce stale runtime files after a stop or a change of selection."""
	try:
		tinta = sistem.legatura(DOSAR_SCRIPTURI + '/' + script.nume.split('.', 1)[0])
	except (OSError, ValueError):
		return False
	return posixpath.basename(tinta) == script.nume and sistem.exista(script.cale) and any(
		_identitate_modul(sistem, pid) == semn for pid, semn in identitati.items())


def pastreaza_jurnale(sistem, sufix, cai):
	"""After shutdown: a single copy, the last 512 KiB, before another module overwrites the log."""
	import stat
	import tempfile
	for cale in cai:
		nou = None
		try:
			p = sistem.cale(cale)
			if not stat.S_ISREG(os.stat(p).st_mode):
				continue
			with open(p, 'rb') as sursa:
				sursa.seek(max(0, os.fstat(sursa.fileno()).st_size - 512 * 1024))
				coada = sursa.read(512 * 1024)
			fd, nou = tempfile.mkstemp(prefix='.hds-jurnal-', dir=os.path.dirname(p))
			with os.fdopen(fd, 'wb') as copie:
				copie.write(coada)
			os.replace(nou, p + '.' + sufix + '-anterior')
			nou = None
		except (OSError, ValueError) as e:
			_jurnal('jurnalul %s al %s nu a fost pastrat: %s' % (cale, sufix, type(e).__name__))
		finally:
			if nou is not None:
				try:
					os.unlink(nou)
				except OSError:
					pass


_ACCES_LOCAL_REZULTATE = {}


_SURSA_RETUNED = '.hds-retuned-source'


def _sursa_retuned(sistem, st):
	"""Capture the old directory before stop. Never guess from a directory scan."""
	vechi = st.ales_emulator()
	pornite = st.pornite()
	if pornite and vechi not in pornite:
		vechi = pornite[0] if len(pornite) == 1 else None
	if not vechi or vechi.sufix == 'oscam-retuned' or 'oscam' not in vechi.sufix.lower():
		return None
	try:
		script = sistem.citeste(st.emulator('oscam-retuned').cale, SCRIPT_CONFIG_MAXIM)
		alegere = dosare_alese_din_script(script)
		if not alegere or _SURSA_RETUNED not in script:
			return None
		dosar = next((d['dosar'].rstrip('/') for d in dosare_configurare(sistem, [st])
			if d['sufix'] == vechi.sufix), None)
		# A generated directory is temporary. Only its own launcher knows the persistent source.
		if dosar and posixpath.basename(posixpath.dirname(dosar)) == '.hds-import':
			text = sistem.citeste(vechi.cale, SCRIPT_CONFIG_MAXIM)
			veche = dosare_alese_din_script(text)
			if (veche and posixpath.dirname(dosar) == posixpath.join(veche[0], '.hds-import')
					and re.fullmatch(r'gen-[\w-]+|current', posixpath.basename(dosar))):
				dosar = dosar_ales_ultima_data(sistem, text)
		if dosar in alegere[1] and os.path.isfile(sistem.cale(dosar + '/oscam.conf')):
			return sistem.cale(alegere[0]), dosar
	except (OSError, ValueError):
		pass
	return None


def _pastreaza_sursa_retuned(sursa):
	"""Publish only the directory name after the selection has succeeded."""
	import tempfile
	propriu, dosar = sursa
	try:
		fd, cale = tempfile.mkstemp(dir=propriu)
		try:
			with os.fdopen(fd, 'wb') as f:
				f.write((dosar + '\n').encode('utf-8'))
			os.replace(cale, os.path.join(propriu, _SURSA_RETUNED))
		finally:
			if os.path.exists(cale):
				os.unlink(cale)
	except OSError:
		_jurnal('Retuned: could not save the selected configuration directory.')


def _dosar_retuned(sistem, text):
	"""Use the pending source for preparation even if LASTDIR still refers to a previous run."""
	if _SURSA_RETUNED in text and 'CAM=oscam-retuned\n' in text:
		ales = dosare_alese_din_script(text)
		if ales:
			try:
				sursa = sistem.citeste(ales[0] + '/' + _SURSA_RETUNED, 256).strip()
				if sursa in ales[1] and os.path.isfile(sistem.cale(sursa + '/oscam.conf')):
					return sursa
			except (OSError, ValueError):
				pass
	return None


def _dosar_la_pornire(sistem, text, nume, valori, anterior):
	"""Resolve the HDS startup directory without executing the launcher."""
	helper = '/usr/lib/enigma2/python/Components/HdsAccesLocal.py'
	# New launchers prepare the actual directory themselves. A second pass
	# would erase the repair report or edit the previous directory instead.
	if re.search(r'(?m)^access_local\(\) \{\s+helper=' + re.escape(helper) + r'[ \t]*$', text) and \
			re.search(r'(?m)^[ \t]*/usr/bin/python3 "\$helper" "\$CONFDIR" ' + nume + r'[ \t]*$', text) and \
			re.search(r'(?m)^[ \t]*access_local(?:[ \t]*\|\| return 1)?[ \t]*$', text) and \
			os.path.isfile(sistem.cale(helper)) and not getattr(sistem, 'acces_nativ', lambda: False)():
		return None
	# Older HDS packages have no hook. Match their specific selection order,
	# leaving other launchers (including explicit source overrides) alone.
	# The script cache retains paths only, so read the package marker directly.
	header = '# Starting configuration from the HD Satelit image, made at first install.'
	if "HEADER='%s'" % header not in text.splitlines() or not re.search(
			r'(?m)^choose_confdir\(\) \{\s+if user_config "\$OWNDIR"; then', text):
		return anterior
	ales = dosare_alese_din_script(text, valori)
	if not ales:
		return anterior
	propriu, locuri, _ultimul = ales
	for dosar in dict.fromkeys(locuri):
		conf = posixpath.join(dosar, nume + '.conf')
		server = posixpath.join(dosar, nume + '.server')
		if os.path.isfile(sistem.cale(conf)):
			if (nume == 'ncam' and dosar != propriu) or sistem.citeste(conf, len(header)) != header:
				return dosar
		if os.path.isfile(sistem.cale(server)):
			# Stop at the first reader, even in lists larger than the panel limit.
			with open(sistem.cale(server), 'rb') as f:
				if any(r.lstrip()[:8].lower() == b'[reader]' for r in f):
					return dosar
	return propriu


def _loc_acces_local(sistem, script, pids=(), pornire=False):
	"""Prefer a running process. Only startup may predict a new directory."""
	cale = configurare_modul(sistem, list(pids), script) if pids else None
	if cale and posixpath.basename(cale) in ('oscam.conf', 'ncam.conf'):
		# In the private copy of OSCam the configuration is a link to the file of the user, unless it was replaced
		# there: the file itself is the one to read, to match and to watch.
		if '/.hds-import/gen-' in cale and os.path.islink(sistem.cale(cale)):
			tinta = sistem.legatura(cale)
			if posixpath.basename(tinta) == posixpath.basename(cale):
				cale = tinta
		return posixpath.dirname(cale), posixpath.basename(cale)[:-5]
	for pid in pids[:PROGRAME_MAXIM]:
		try:
			if dosar_configurare_web(sistem.citeste('/proc/%d/cmdline' % pid, 8192).split('\0')[1:]) is not None:
				return None  # the process's explicit folder does not have the recognized configuration
		except (OSError, ValueError):
			pass
	try:
		text = sistem.citeste(script, SCRIPT_CONFIG_MAXIM)
	except (OSError, ValueError):
		return None
	dosar = _dosar_retuned(sistem, text) or dosar_ales_ultima_data(sistem, text) or dosar_configurare_din_script(text)
	if dosar:
		# Use the executable family, never unrelated files in the same directory.
		_dosare, valori = _citeste_script_config(text)
		nume = posixpath.basename(valori.get('CONF', ''))[:-5]
		if nume not in ('oscam', 'ncam'):
			nume = 'ncam' if 'ncam' in script.lower() else 'oscam'
		if pornire and not pids and _ALEGERE_LA_PORNIRE.search(text):
			dosar = _dosar_la_pornire(sistem, text, nume, valori, dosar)
			if not dosar:
				return None
		if re.search(r'(?i)(?:oscam|ncam|novacampro)', script + '\n' + text) and \
				os.path.isfile(sistem.cale(posixpath.join(dosar, nume + '.conf'))):
			return dosar, nume
	return None


def oscam_extern(sufix):
	"""The two forms of OSCam launcher from xc-oscam package."""
	return sufix.lower() == 'oscamemu' or bool(re.fullmatch(r'oscam_\d+\.\d+-r\d+', sufix, re.I))


def pregateste_acces_local(sistem, script, pids=(), numai_profil=False, valideaza=None):
	"""Prepare local access on the worker before launching the module."""
	loc = _loc_acces_local(sistem, script, pids, pornire=not numai_profil)
	if loc is None:
		return
	m = _modul_pregatire('HdsAccesLocal')
	sufix = posixpath.basename(script).split('.', 1)[-1].lower()
	# Modules with their own format and revalidation after update do not go
	# through the historical account matching. This remains available to standard modules.
	nativ = sufix in ('oscam', 'oscam-emu', 'ncam', 'novacampro') or oscam_extern(sufix)
	if numai_profil or sufix == 'novacampro':
		rez = m.potriveste_profil(sistem.cale(loc[0]), loc[1], sistem.radacina.rstrip('/\\'),
			nativ=nativ, valideaza=valideaza)
	else:
		rez = m.potriveste(sistem.cale(loc[0]), loc[1], sistem.radacina.rstrip('/\\'), nativ=nativ)
	# Direct launchers also restart after a stable upload, with a selection validator.
	# Leave standalone profile checks and the image's private import sources alone.
	if (loc[1] == 'oscam' and (sufix.startswith('oscam_') or sufix == 'oscamemu')
			and (not numai_profil or valideaza is not None)
			and not (rez.get('anulat') or rez.get('eroare'))):
		m.potriveste_cititoare_directe(sistem.cale(loc[0]), sistem.radacina.rstrip('/\\'), valideaza)
	_ACCES_LOCAL_REZULTATE[(sistem.radacina, loc[0])] = rez
	if rez:
		_jurnal(m.text(rez))
	return rez


def semn_acces_local(sistem, loc):
	"""Status only, no content. Also sees replacements that preserve size and mtime."""
	rez = []
	for ext in ('conf', 'user', 'server'):
		try:
			s = os.stat(sistem.cale(posixpath.join(loc[0], loc[1] + '.' + ext)))
			rez.append((s.st_dev, s.st_ino, s.st_ctime_ns, s.st_mtime_ns, s.st_size))
		except OSError:
			rez.append(None)
	return tuple(rez)


def nota_varianta_oscam(_, sistem=None, modul=None):
	"""Report build capabilities only when the version file identifies a live OSCam process."""
	sistem = sistem or SistemAcces()
	try:
		if modul is None:
			# B46 has no screen snapshot. Read the selection without scanning /proc.
			legatura = posixpath.basename(sistem.legatura(DOSAR_SCRIPTURI + '/softcam'))
			if not legatura.startswith('softcam.') or oprit_de_om(sistem, 'softcam'):
				return ''
			sufix = legatura[len('softcam.'):]
		else:
			sufix = modul.sufix
		if not sufix.lower().startswith('oscam') or not _SUFIX_BUN.fullmatch(sufix):
			return ''
		cale = '/tmp/.%s/oscam.version' % sufix
		if not os.path.isfile(sistem.cale(cale)):
			return ''
		raport = sistem.citeste(cale, 16384)
		if len(raport) >= 16384 or not raport.endswith('\n'):
			return ''
		campuri = {}
		for linie in raport.splitlines():
			nume, sep, valoare = linie.partition(':')
			nume = nume.strip().lower()
			if nume in ('pid', 'emulator support') and (not sep or nume in campuri):
				return ''
			if sep:
				campuri[nume] = valoare.strip().lower()
		pid = int(campuri.get('pid', ''))
		if pid <= 1 or (modul is not None and pid not in modul.pids):
			return ''
		if posixpath.basename(_exe_proces(sistem, pid)).lower() != sufix.lower():
			return ''
	except (OSError, ValueError):
		return ''
	# Older builds omit the field entirely. Ignore headers without the later reader section.
	suport = campuri.get('emulator support')
	if (suport is None and campuri.get('version') and campuri.get('dvb api support') in ('yes', 'no')
			and any(k == 'cardreader' or k.startswith('reader ') for k in campuri)):
		suport = 'no'
	if suport == 'no':
		return _('Versiunea activă de OSCam nu indică suport pentru emulator.')
	return ''


def rand_acces_local(sistem, emulator, traduce=lambda x: x):
	"""Shared by CamSetup and the web view. Do not expose private data."""
	rez = _stare_acces_local(sistem, emulator)
	text = _modul_pregatire('HdsAccesLocal').text(rez, traduce) if rez else ''
	nota = nota_varianta_oscam(traduce, sistem, emulator) if emulator.pids else ''
	text = ' '.join(filter(None, (nota, text)))
	if emulator.pids and emulator.fel == 'softcam':
		aviz = _modul_pregatire('HdsDiagnosticAcces').text_prioritati(emulator.pids, traduce)
		if aviz:
			return aviz + ('\n' + text if text else '')
	return text


def _stare_acces_local(sistem, emulator):
	"""Read the same report for both the screen and WebControl."""
	loc = _loc_acces_local(sistem, emulator.cale, emulator.pids)
	if loc is None:
		return None
	# The private runtime copy contains module files only. The launcher
	# writes the report in the source directory recorded in LASTDIR.
	if emulator.pids and re.search(r'/\.hds-import/gen-[^/]+$', loc[0]):
		try:
			sursa = dosar_ales_ultima_data(sistem, sistem.citeste(emulator.cale, SCRIPT_CONFIG_MAXIM))
		except (OSError, ValueError):
			sursa = None
		if sursa:
			loc = (sursa, loc[1])
	rez = _ACCES_LOCAL_REZULTATE.get((sistem.radacina, loc[0]))
	if not rez or not rez.get('eroare'):
		rez = _citeste_stare_acces_local(sistem, loc)
	return rez


def _citeste_stare_acces_local(sistem, loc):
	return _modul_pregatire('HdsAccesLocal').citeste_stare(sistem.cale(loc[0]), sistem.radacina.rstrip('/\\'))


def argv_pregatit(sistem, fel, sufix, cuvant, numai_profil=False, valideaza=None):
	"""Command, None or diagnostic of program that must be rebuilt before launch."""
	argv = argv_script(sistem, fel, sufix, cuvant)
	if argv and cuvant in ('start', 'restart'):
		diagnostic = _modul_pregatire('HdsModulNepornit').program_stricat(sistem, fel, sufix)
		if diagnostic:
			return diagnostic
		try:
			pids = ()
			if numai_profil or sufix.lower() == 'novacampro':
				e = citeste(sistem, fel).emulator(sufix)
				pids = e.pids if e is not None else ()
			rez = pregateste_acces_local(sistem, DOSAR_SCRIPTURI + '/' + fel + '.' + sufix,
				pids=pids, numai_profil=numai_profil, valideaza=valideaza)
			if (numai_profil or sufix.lower() == 'novacampro') and rez and (rez.get('eroare') or rez.get('anulat')):
				return None
		except Exception:
			if numai_profil or sufix.lower() == 'novacampro':
				return None
			_jurnal('Potrivirea accesului local nu a terminat; modulul porneste cu fisierele existente.')
	return argv


def _ales_pentru_profil(sistem, fel, sufix):
	"""A single link and the Stop flag. Does not scan processes on the GUI thread."""
	while type(sistem) is SistemCuMemorie:
		sistem = sistem._sistem
	try:
		return sistem.legatura(DOSAR_SCRIPTURI + '/' + fel) in (
			fel + '.' + sufix, DOSAR_SCRIPTURI + '/' + fel + '.' + sufix) and not oprit_de_om(sistem, fel)
	except (OSError, ValueError):
		return False


def _semn_alegere_profil(sistem, fel):
	try:
		s = os.lstat(sistem.cale(DOSAR_SCRIPTURI + '/' + fel))
		return s.st_dev, s.st_ino, s.st_ctime_ns, s.st_mtime_ns
	except OSError:
		return None


def _are_global(randuri):
	"""True when the configuration has the [global] section (the type of configurations with httpport in [webif]); otherwise, it is a file
	with a different type of panel (port= etc.) and nothing is said about it."""
	for rand in randuri:
		r = rand.split('#', 1)[0].split(';', 1)[0].strip().lower()
		if r == '[global]':
			return True
	return False


def fara_panou_web(sistem=None, stari=None, interfete=None):
	"""Modules running without web interface because their configuration has no httpport in [webif]: [{type,
	suffix, label, path}]. `interfete` = result of interfete_web (those with a panel are no longer read). On a thread."""
	sistem = sistem or SistemAcces()
	stari = feluri_de_aratat(sistem) if stari is None else stari
	cu_panou = set((i.get('fel'), i.get('sufix')) for i in (interfete or ()))
	rez, port = [], None    # port: port_panou_propus, read once, only when it's a module without a panel
	for st in stari:
		for e in st.emulatoare:
			if not e.pids or (st.fel, e.sufix) in cu_panou:
				continue
			cale = configurare_modul(sistem, e.pids, e.cale)
			randuri = _citeste_configurare(sistem, cale) if cale else None
			# AS207: a broken oscam.conf / ncam.conf without [global] (one line, or a copy of oscam.server) is still the
			# configuration of a module with httpport in [webif]; the file name says so
			if randuri is not None and (_are_global(randuri) or posixpath.basename(cale) in CONFIGURARI_WEBIF) and \
					port_web_din_randuri(randuri) is None:
				if port is None:
					port = port_panou_propus(sistem)
				rez.append({'fel': st.fel, 'sufix': e.sufix, 'eticheta': eticheta_modul(e), 'cale': cale, 'port': port})
	return rez


def port_panou_propus(sistem=None):
	"""OSP0412A (AS425): the port set by the web panel button. PANOU_PORT, or the first free port from it when the receiver
	or a running extension holds it (OpenWebif brought from the settings copy on 8888); same choice as at module startup
	(HdsAccesLocal.porturi_ocupate, port_liber). With the No setting or on an error, PANOU_PORT. Reads files: on
	a thread."""
	sistem = sistem or SistemAcces()
	try:
		m = _modul_pregatire('HdsAccesLocal')
		radacina = sistem.radacina.rstrip('/\\')
		if not m.activata(radacina, m.SETARE_PORT_PANOU):
			return PANOU_PORT
		ocupate = m.porturi_ocupate(radacina)
		return (m.port_liber(ocupate, PANOU_PORT) if ocupate else None) or PANOU_PORT
	except Exception:
		return PANOU_PORT


def panou_in_randuri(randuri, port=PANOU_PORT):
	"""Configuration lines with the web panel started: httpport = port in [webif] (placed instead of an unsuitable httpport,
	e.g., 0, or added at the beginning of the section), or a new [webif] section at the end, with httpallowed for
	home networks. The other lines remain the same. None when the panel already has a good port."""
	randuri = list(randuri)
	if port_web_din_randuri(randuri) is not None:
		return None
	iesire, sectiune, gasit, pus = [], '', False, False
	for rand in randuri:
		r = rand.split('#', 1)[0].split(';', 1)[0].strip()
		if r.startswith('[') and r.endswith(']'):
			sectiune = r[1:-1].strip().lower()
			iesire.append(rand)
			if sectiune == 'webif' and not gasit:
				gasit = True
				iesire.append('httpport = %d' % port)
				pus = True
			continue
		if sectiune == 'webif' and re.match(r'^httpport\s*=', r, re.IGNORECASE):
			continue     # the unsuitable port (0, empty): replaced by the line placed at the beginning of the section
		iesire.append(rand)
	if not pus:
		while iesire and not iesire[-1].strip():
			iesire.pop()
		iesire += ['', '[webif]', 'httpport = %d' % port, 'httpallowed = %s' % PANOU_PERMIS, '']
	return iesire


def porneste_panou_web(cale, sistem=None, port=None):
	"""Add the web panel to the `cale` configuration (panou_in_randuri), with the old copy next to it (path + PANOU_COPIE,
	only once: the copy of the first state remains). Without `port`, port_panou_propus (OSP0412A: not the port held by
	OpenWebif). Returns the panel port from the file (a number, so true) and False on an error; the module reads it at restart
	(the caller does it)."""
	sistem = sistem or SistemAcces()
	if _dosar_programe(sistem, cale):
		return False
	randuri = _citeste_configurare(sistem, cale)
	if randuri is None:
		return False
	if port is None:
		port = port_panou_propus(sistem)
	noi = panou_in_randuri(randuri, port)
	if noi is None:
		return (port_web_din_randuri(randuri) or {}).get('port') or True
	p = sistem.cale(cale)
	try:
		mod = os.stat(p).st_mode & 0o7777
		copie = p + PANOU_COPIE
		if not os.path.exists(copie):
			import shutil
			shutil.copy2(p, copie)     # the old file, byte by byte
		nou = p + '.nou'
		with open(nou, 'w', encoding='utf-8', errors='surrogateescape', newline='') as f:
			f.write('\n'.join(noi))
		os.chmod(nou, mod)
		os.replace(nou, p)
	except (OSError, IOError, ValueError) as e:
		_jurnal("panoul web in %s: %r" % (cale, e))
		return False
	_jurnal("panoul web pornit in %s (portul %d, copia veche %s%s)" % (cale, port, cale, PANOU_COPIE))
	return port


# ---------------------------------------------------------------- home network password Module
# web interfaces start without user and password at home (that's how our configurations come:
# only httpallowed with home networks). Only if the user sets their local password and checks "Module web interfaces"
# (Components/HdsParolaLocala.py), in the [webif] section of each configuration httpuser = root and httppwd = their
# password are written, after the MARCA_PAROLA row; without the check, only rows after the mark are removed (those
# manually added by the user remain). The module reads them at the next boot.
MARCA_PAROLA = '# parola din reteaua de acasa (Setari > Retea > Parola receptorului)'


def parola_web_in_randuri(randuri, parola):
	"""Lines of a configuration with the password set (text password) or removed (None) in [webif]. Returns the new list, or
	None when the file does not have [webif] (it is not a web interface configuration) or nothing changes."""
	iesire, sectiune, are_webif, sari = [], '', False, False
	for rand in randuri:
		r = rand.strip()
		if r.startswith('[') and r.endswith(']'):
			if sectiune == 'webif' and parola is not None:
				iesire.extend([MARCA_PAROLA, 'httpuser = root', 'httppwd = %s' % parola])
			sectiune = r[1:-1].strip().lower()
			are_webif = are_webif or sectiune == 'webif'
			iesire.append(rand)
			continue
		if r == MARCA_PAROLA:
			sari = True
			continue
		if sari and re.match(r'^(httpuser|httppwd)\s*=', r, re.IGNORECASE):
			continue
		sari = False
		if sectiune == 'webif' and parola is not None and re.match(r'^(httpuser|httppwd)\s*=', r, re.IGNORECASE):
			continue  # user's password replaces what was written here
		iesire.append(rand)
	if sectiune == 'webif' and parola is not None:
		while iesire and not iesire[-1].strip():
			iesire.pop()
		iesire.extend([MARCA_PAROLA, 'httpuser = root', 'httppwd = %s' % parola, ''])
	if not are_webif or iesire == list(randuri):
		return None
	return iesire


def puneParolaWeb(parola, sistem=None):
	"""Sets (text) or removes (None) the password from the [webif] of all found (and stopped) module
	configurations. Returns True if there was no write error."""
	sistem = sistem or SistemAcces()
	bine = True
	vazute = set()
	for d in dosare_configurare(sistem):
		dosar = d.get('dosar')
		if not dosar or dosar in vazute or not d.get('exista') or _dosar_programe(sistem, dosar):
			continue
		vazute.add(dosar)
		try:
			nume_fisiere = sorted(os.listdir(sistem.cale(dosar)))
		except OSError:
			continue
		for nume in nume_fisiere:
			if not nume.endswith('.conf'):
				continue
			cale = sistem.cale(posixpath.join(dosar, nume))
			if '/.hds-import/gen-' in dosar:
				cale = os.path.realpath(cale)  # the private copy of OSCam has a link to the file of the user
			try:
				if os.path.islink(cale) or not os.path.isfile(cale) or os.path.getsize(cale) > CONFIG_WEB_MAXIM:
					continue
				with open(cale, 'r', encoding='utf-8', errors='surrogateescape') as f:
					text = f.read()
				noi = parola_web_in_randuri(text.split('\n'), parola)
				if noi is None:
					continue
				mod = os.stat(cale).st_mode & 0o7777
				nou = cale + '.nou'
				with open(nou, 'w', encoding='utf-8', errors='surrogateescape') as f:
					f.write('\n'.join(noi))
				os.chmod(nou, mod)
				os.replace(nou, cale)
			except (OSError, IOError, ValueError):
				bine = False
	return bine


def cititor_usb_card(sistem):
	"""True when a USB card reader is connected (an interface with class 0x0B, Smart Card / CCID)."""
	try:
		nume = sistem.listeaza(USB_DISPOZITIVE)
	except (OSError, IOError):
		return False
	for n in nume:
		if ':' not in n:
			continue    # interfaces are in the form 1-1:1.0; the rest are the devices and buses
		try:
			clasa = (sistem.citeste(USB_DISPOZITIVE + '/' + n + '/bInterfaceClass', 16) or '').strip().lower()
		except (OSError, IOError):
			continue
		if clasa == USB_CLASA_CARD:
			return True
	return False


def pcscd_ruleaza(sistem):
	try:
		pids = [x for x in sistem.listeaza('/proc') if x.isdigit()]
	except OSError:
		return False
	for pid in pids:
		try:
			if sistem.citeste('/proc/%s/comm' % pid, 64).strip() == 'pcscd':
				return True
		except (OSError, IOError):
			continue
	return False


def _capeteSh():
	"""removing CRLF from /etc/opkg/*.conf, before an opkg update started from /bin/sh (RPA0612A)"""
	try:
		from Components.HdsSurseOpkg import CAPETE_SH
	except ImportError:  # PC tests: module loaded from the Components folder
		from HdsSurseOpkg import CAPETE_SH
	return CAPETE_SH


_LISTA_PCSC = []         # HdsPachete.ListaOpkg of the command made below, until _fa_pcsc takes it


def comanda_pcsc(sistem):
	"""Command (text for /bin/sh) that installs pcsc-lite and ccid and starts pcscd, or None when not needed: without a
	USB card reader, or with everything installed and pcscd started."""
	try:
		if not cititor_usb_card(sistem):
			return None
		lipsa = [nume for nume, cale in zip(PCSC_PACHETE, (PCSCD, PCSC_CCID)) if not sistem.exista(cale)]
		if not lipsa and pcscd_ruleaza(sistem):
			return None
	except Exception as e:
		# a failed read does not stop the module from starting
		_jurnal("PC/SC: citirea cititorului: %r" % (e,))
		return None
	parti = ['r=0']
	if lipsa:
		# RPA0612A: a /etc/opkg/*.conf with CRLF would hide opkg sources (Components/HdsSurseOpkg.CAPETE_SH)
		comanda = ['opkg', 'install'] + lipsa
		try:
			# COR2412A: opkg works on a list beside the good one; this is the worker, _fa_pcsc starts the command and ends the list
			from Components import HdsPachete
			lista = HdsPachete.ListaOpkg(comanda)
			comanda = lista.incepe()
			_LISTA_PCSC[:] = [lista]

			def netrebuita():
				time.sleep(60)
				if lista in _LISTA_PCSC:           # the operation ended before _fa_pcsc: nothing will run
					_LISTA_PCSC.remove(lista)
					lista.incheie(None)
			threading.Thread(target=netrebuita, daemon=True).start()
		except ImportError:          # PC tests
			pass
		parti.append(_capeteSh() + '; opkg update >/dev/null 2>&1; %s; r=$?' % ' '.join(comanda))
	# pcscd outputs away from the container pipe (otherwise the step would wait until timeout)
	parti.append('if [ -x %s ]; then %s start >/dev/null 2>&1; else %s >/dev/null 2>&1; fi' % (PCSC_SCRIPT,
		PCSC_SCRIPT, PCSCD))
	parti.append('exit $r')
	return '; '.join(parti)


def argv_script(sistem, fel, sufix, actiune):
	"""Return execvp arguments for the current script, or None if unavailable."""
	if actiune not in ACTIUNI or not fel or not _SUFIX_BUN.match(sufix or '') or fel not in feluri(sistem):
		return None
	nume = fel + '.' + sufix
	if not e_script_modul(nume, (fel,)):
		return None
	for s in scripturile(sistem, fel):
		if s.nume == nume:
			if os.name == 'nt' and getattr(sistem, 'acces_nativ', lambda: False)():
				try:
					from Components.HdsAccesWindows import argv
				except ImportError:
					from HdsAccesWindows import argv
				return argv(sistem, sufix, actiune)
			cale = sistem.cale(s.cale)
			if sistem.executabil(LANSATOR_TRANZITIE):
				lansator = sistem.cale(LANSATOR_TRANZITIE)
				return (lansator, lansator, cale, actiune)
			if actiune in ('start', 'restart') and sufix.lower() == 'novacampro' and '/usr/bin/novacampro' in s.cai:
				# The extension can replace the script at any time. Scope the
				# library path to this launch instead of editing the script.
				dosar = _modul_pregatire('HdsBibliotecaLipsa').biblioteciNova(sistem)
				if dosar:
					vechi = os.environ.get('LD_LIBRARY_PATH')
					cai = dosar + (':' + vechi if vechi else '')
					return ('/usr/bin/env', '/usr/bin/env', 'LD_LIBRARY_PATH=' + cai, cale, actiune)
			return (cale, cale, actiune)
	return None


# ---------------------------------------------------------------- script boot, without blocking

_in_lucru = []      # scripts that have not finished: container kept alive until appClosed
_curenta = [None]   # one operation at a time (screen and web page)
_generatie = [0]    # 0.7.7: increments at the end of each operation (generatie())


def in_curs():
	o = _curenta[0]
	return o if o is not None and not o.gata else None


def generatie():
	"""0.7.7: a number that increases at the end of each operation (Operation._finish). A thread read (CitirePeFir) started
	before it increases is old: the screen discards it and reads again."""
	return _generatie[0]


class Executor(object):
	"""start(argv, la_final) -> True if script started; la_final(code, output) comes on thread enigma2 when
	script finishes. argv = (path, path, action): program, argv0, argument, without command interpreter."""

	def porneste(self, argv, la_final):
		from enigma import eConsoleAppContainer
		c = eConsoleAppContainer()
		# eConsoleAppContainer provides bytes: decoded as they arrive (a character split between two reads comes out whole).
		lucru = {'container': c, 'iesire': [], 'marime': 0,
			'decodor': codecs.getincrementaldecoder('utf-8')('replace')}

		def date(text):
			if isinstance(text, (bytes, bytearray)):
				text = lucru['decodor'].decode(text)
			if lucru['marime'] < IESIRE_MAXIM:
				lucru['iesire'].append(text[:IESIRE_MAXIM - lucru['marime']])
				lucru['marime'] += len(text)

		def inchis(cod):
			del c.appClosed[:]
			del c.dataAvail[:]
			if lucru in _in_lucru:
				_in_lucru.remove(lucru)
			date(lucru['decodor'].decode(b'', True))
			la_final(cod, ''.join(lucru['iesire']))

		c.dataAvail.append(date)
		c.appClosed.append(inchis)
		_in_lucru.append(lucru)
		if c.execute(*argv):
			del c.appClosed[:]
			del c.dataAvail[:]
			_in_lucru.remove(lucru)
			return False
		return True


class Temporizator(object):
	"""an eTimer with a single trigger; stop() cancels it"""

	def __init__(self, secunde, functie):
		from enigma import eTimer
		self.ceas = eTimer()
		self.ceas.callback.append(functie)
		self.ceas.start(int(secunde * 1000), True)

	def opreste(self):
		self.ceas.stop()


def diagnostic_modul(sistem, fel, sufix):
	"""CAM0612A: why <type>.<suffix> cannot start (Components/HdsModulNepornit.diagnostic: {reason, program, detail,
	din_feed}), or None. Read-only: script and ELF header of its programs. Does not throw."""
	if not fel or not _SUFIX_BUN.match(sufix or ''):
		return None
	try:
		return _modul_pregatire('HdsModulNepornit').diagnostic(sistem, fel, sufix)
	except Exception as e:
		_jurnal('diagnosticul %s.%s: %r' % (fel, sufix, e))
		return None


def text_jurnal(rezultat):
	"""CAM0612A: the log line of an operation that finished unsuccessfully: the reason, code, and script response
	and diagnostic, so the log package sent by the receiver says by itself why a module did not start."""
	parti = [str(rezultat.get('motiv'))]
	if rezultat.get('cod') is not None:
		parti.append('codul %s' % rezultat.get('cod'))
	if rezultat.get('raspuns'):
		parti.append('raspunsul: %s' % rezultat.get('raspuns'))
	d = rezultat.get('diagnostic')
	if d:
		parti.append('diagnostic: %s %s%s' % (d.get('motiv'), d.get('program'), (' (%s)' % d['detaliu']) if d.get('detaliu') else ''))
	return '; '.join(parti)


def raspuns_scurt(iesire):
	"""the last lines written by the script, cleaned, as text to show (does not go through translation)"""
	randuri = [r for r in (curata_nume(x, DESCRIERE_MAXIM) for x in (iesire or '').splitlines()) if r]
	return ' / '.join(randuri[-IESIRE_RANDURI:])


class Operatie(object):
	"""A user request, performed step by step, each script after the previous one finished:
	  select <suffix> stops the chosen emulator and running ones, changes link, starts new emulator (SUFIX_GOL
	                    = none: only stop and link to <type>.None); start <suffix>
	  its script with start; stop stops
	  scripts of running ones (or the chosen one, when none seen running); restart restarts the script of the
	  chosen one (or the given one). After each script, the expected
	state is checked in /proc (at most VERIFICATIONS seconds). la_pas(action, name) says what starts;
	la_final(result) comes once, with {'ok', 'reason', 'type', 'name', 'code', 'response', 'error',
	'seconds', 'ramane_ales'}. Reasons: selected, none, started, stopped, restarted, ruleaza_deja,
	nimic_pornit, niciunul_ales, busy, unknown, nu_e_legatura, link, nu_a_pornit, nu_s_a_oprit, timeout,
	stare_schimbata (auto-start no longer allowed on re-read). 0.7.7:
	on receiver (real system, citire_pe_fir) boot state, script of each step and state after each script are
	read on a thread (_on_thread); `cititor` (CitirePeFir) is provided for tests.
	`dupa_interfata` revalidates absent selection and intentional stop in this fresh read."""

	def __init__(self, cerere, fel=None, sufix=None, sistem=None, executor=None, temporizator=None,
			la_pas=None, la_final=None, limita=LIMITA_SCRIPT, verificari=VERIFICARI, cititor=None, dupa_interfata=False,
			dupa_configurare=False, proba_jurnal=None):
		sistem = sistem or SistemAcces()
		lista = feluri(sistem)
		if fel is None and lista:
			fel = lista[0]
		if cerere not in CERERI or fel not in lista:
			raise ValueError(cerere)
		self.cerere = cerere
		self.fel = fel
		self.sufix = sufix
		self.dupa_interfata = bool(dupa_interfata and cerere == 'porneste')
		self.dupa_configurare = bool(dupa_configurare and cerere == 'reporneste')
		self.proba_jurnal = proba_jurnal if self.dupa_configurare else None
		self._generatie_profil = generatie()
		self._alegere_profil = _semn_alegere_profil(sistem, fel) if self.dupa_configurare else None
		self._admis_dupa_interfata = True
		self.sistem = sistem
		self.executor = executor or Executor()
		self.temporizator = temporizator or Temporizator
		self.la_pas = la_pas
		self.la_final = la_final
		self.limita = limita
		self.verificari = verificari
		self.gata = False
		self.rezultat = None
		self._extern = False         # set by _citeste_plan; a subclass with its own plan (HdsCeas.OperatieCeas) keeps False
		self._pasi = []
		self._jurnale_oprite = {}
		self._sursa_retuned = None
		self._pas = None
		self._ceas = None
		self._ramase = 0
		self._cod = None
		self._iesire = ''
		self._final = ('', '')
		self._ramane_ales = False
		self.cititor = cititor
		self._citiri = 0
		self._scrie_legatura = False
		self._pas_pcsc = None
		self._inceput = time.time()   # CAM0612A: operation time, for refa_canalul_dupa_modul

	# ------------------------------------------------ thread read (0.7.7) The
	# state of a type (read: link, scripts, /proc for each process) and the script of a step (argv_script) make several hundred
	# system calls on the receiver. On thread enigma2, while another Python thread calculated (IPTV guide import in minutes after
	# interface boot), each call waited for the Python lock ~5 ms: Green, Red, and the selection made by the guard kept
	# the interface 3-4,5 s (test receiver, with guide without pauses). Now reads go on a thread (CitirePeFir), and the
	# plan, script, and link remain on thread enigma2, in the same order: in the same test Green press responds in ~1 s
	# and interface doesn't hang. On a test system (root in a folder) everything runs instantly, as before.
	def _pe_fir(self, lucru, mai_departe, nume='', limita=None):
		"""work(system) on a thread, then mai_departe(result) on thread enigma2. Result coming after operation end (or an
		older read) is discarded; a read that crashes or doesn't finish in `limita` seconds ends the operation."""
		sistem = self.sistem
		if not citire_pe_fir(sistem):
			mai_departe(lucru(sistem))
			return
		self._citiri += 1
		semn = self._citiri

		def gata(rezultat, eroare):
			if self.gata or semn != self._citiri:
				return
			self._opreste_ceasul()
			if eroare is not None:
				self._scrie_legatura = False
				_jurnal("%s %s: citirea starii: %r" % (self.cerere, self.fel, eroare))
				self._termina(False, 'necunoscut', nume=curata_nume(nume))
				return
			mai_departe(rezultat)
		try:
			if self.cititor is None:
				self.cititor = CitirePeFir()
			self._ceas = self.temporizator(limita or self.limita, lambda: self._termen_citire(semn, nume, limita))
			pornita = self.cititor.porneste(lambda: lucru(SistemCuMemorie(sistem)), gata)
		except Exception as e:
			# read didn't start (thread, clock): operation ends, so the operation lock (in_curs) doesn't remain taken
			_jurnal("%s %s: citirea pe fir nu a pornit: %r" % (self.cerere, self.fel, e))
			self._scrie_legatura = False
			self._termina(False, 'necunoscut', nume=curata_nume(nume))
			return
		if not pornita:
			# Thread refusal does not move disk work to the interface thread.
			self._opreste_ceasul()
			self._scrie_legatura = False
			self._termina(False, 'ocupat')

	def _termen_citire(self, semn, nume, limita=None):
		if self.gata or semn != self._citiri:
			return
		self._ceas = None
		if self._scrie_legatura:
			# The thread cannot be stopped during writing. The reservation
			# remains until the result comes, so a new choice is not overwritten.
			return
		self._termina(False, 'termen', nume=curata_nume(nume), secunde=int(limita or self.limita))

	# ------------------------------------------------ plan
	def _citeste_plan(self, sistem):
		st = citeste(sistem, self.fel)
		self._extern = self.cerere == 'alege' and self.sufix not in (None, '', SUFIX_GOL) and (
			pornire_externa(sistem, st).get('sufix') == self.sufix)
		if self.cerere == 'alege' and st.ales != self.sufix:
			if self.fel == 'softcam' and self.sufix == 'oscam-retuned' and st.emulator(self.sufix):
				self._sursa_retuned = _sursa_retuned(sistem, st)
			for e in st.emulatoare:
				if e.sufix != self.sufix and (e.ales or e.pids):
					self._jurnale_oprite[e.sufix] = jurnale_de_pastrat(sistem, e)
		if self.dupa_interfata:
			# The initial result can be as old as the GUI finishing startup.
			# This read is fresh, on the thread, before any start command.
			self._admis_dupa_interfata = _ales_de_pornit(sistem, st) == (self.fel, self.sufix)
		return st

	def porneste(self):
		"""True if started; otherwise the result is already given by la_final. On the receiver, the status is read on a thread:
		then porneste() returns True, and a plan that cannot be executed (already running, unknown module) also comes via la_final,
		a bit later. The operation is in progress (in_curs) right from porneste()."""
		if in_curs() is not None:
			self._termina(False, 'ocupat')
			return False
		fel = self.fel
		if citire_pe_fir(self.sistem):
			_curenta[0] = self
			self._pe_fir(self._citeste_plan, self._dupa_citire, self.sufix or '')
			return True
		st = self._citeste_plan(self.sistem)
		if not self._planifica(st):
			return False
		self._cu_pcsc()
		_curenta[0] = self
		self._urmatorul()
		return True

	def _dupa_citire(self, st):
		if self._planifica(st):
			self._cu_pcsc()
			self._urmatorul()

	def _planifica(self, st):
		if self.dupa_interfata and not self._admis_dupa_interfata:
			self._termina(True, 'stare_schimbata')
			return False
		ales = st.ales_emulator()
		if self.dupa_configurare and (ales is None or ales.sufix != self.sufix or
				(not ales.pids and self.proba_jurnal != 'revenire') or
				not self._profil_inca_ales()):
			self._termina(True, 'stare_schimbata')
			return False
		if self.cerere in ('alege', 'porneste') and self.sufix not in (None, '', SUFIX_GOL):
			tinta = st.emulator(self.sufix)
			if tinta is None:
				self._termina(False, 'necunoscut', nume=curata_nume(self.sufix))
				return False
		else:
			tinta = None
		if tinta is not None and self._extern:
			self._termina(True, 'ruleaza_deja', nume=tinta.sufix)
			return False
		if self.cerere == 'alege' and tinta is not None and tinta is ales:
			self.cerere = 'porneste'
		if self.cerere == 'porneste':
			if tinta is None:
				self._termina(False, 'necunoscut', nume=curata_nume(self.sufix or ''))
				return False
			de_oprit = [e for e in st.pornite() if e is not tinta]
			if tinta.pids and not de_oprit:
				self._termina(True, 'ruleaza_deja', nume=tinta.sufix)
				return False
			self._pasi = [('script', e.sufix, 'stop') for e in de_oprit]
			if not tinta.pids:
				self._pasi.append(('script', tinta.sufix, 'start'))
			self._final = ('pornit', tinta.sufix)
			self._ramane_ales = tinta.ales
			return True
		if self.cerere == 'alege':
			if st.legatura == 'fisier':
				self._termina(False, 'nu_e_legatura', nume=DOSAR_SCRIPTURI + '/' + self.fel)
				return False
			de_oprit = []
			for e in ([ales] if ales is not None else []) + st.pornite():
				if e is not tinta and e not in de_oprit:
					de_oprit.append(e)
			self._pasi = [('script', e.sufix, 'stop') for e in de_oprit]
			self._pasi.append(('leaga', tinta.sufix if tinta is not None else SUFIX_GOL, ''))
			if tinta is not None:
				self._pasi.append(('script', tinta.sufix, 'start'))
				self._final = ('ales', tinta.sufix)
			else:
				self._final = ('niciunul', '')
			return True
		if self.cerere == 'opreste':
			if self.sufix:
				e = st.emulator(self.sufix)
				de_oprit = [e] if e is not None else []
			else:
				de_oprit = st.pornite() or ([ales] if ales is not None else [])
			if not de_oprit:
				self._termina(False, 'nimic_pornit')
				return False
			self._pasi = [('script', e.sufix, 'stop') for e in de_oprit]
			self._final = ('oprit', ', '.join(e.sufix for e in de_oprit))
			self._ramane_ales = any(e.ales for e in de_oprit)
			return True
		# reporneste
		e = st.emulator(self.sufix) if self.sufix else ales
		if e is None:
			self._termina(False, 'niciunul_ales')
			return False
		self._pasi = [('script', e.sufix, 'restart')]
		self._final = ('repornit', e.sufix)
		return True

	# ------------------------------------------------ steps
	def _cu_pcsc(self):
		"""PC/SC step before the first script that starts a module (see PCSC_PACHETE)."""
		if self.proba_jurnal:
			return
		for i, (fel_pas, _sufix, actiune) in enumerate(self._pasi):
			if fel_pas == 'script' and actiune in ('start', 'restart'):
				self._pasi.insert(i, ('pcsc', '', ''))
				return

	def _fa_pcsc(self, comanda):
		"""On the enigma2 thread: installing and starting pcscd, then the next step (and when they didn't work)."""
		lista = _LISTA_PCSC.pop() if _LISTA_PCSC else None

		def incheie(cod):
			if lista is not None:
				from Components import HdsPachete
				HdsPachete.incheie_pe_fir(lista, cod)
		if comanda is None or self.gata:
			incheie(None)
			self._urmatorul()
			return
		_jurnal("%s %s: cititor USB de carduri: %s" % (self.cerere, self.fel, comanda))
		semn = object()
		self._pas_pcsc = semn

		def gata(cod, iesire):
			incheie(cod)
			if self.gata or self._pas_pcsc is not semn:
				return
			self._pas_pcsc = None
			self._opreste_ceasul()
			if cod:
				_jurnal("%s %s: PC/SC: codul %s: %s" % (self.cerere, self.fel, cod, raspuns_scurt(iesire)))
			self._urmatorul()

		def termen():
			if self.gata or self._pas_pcsc is not semn:
				return
			self._pas_pcsc = None
			self._ceas = None
			_jurnal("%s %s: PC/SC: instalarea n-a terminat in %d s, modulul porneste oricum" % (self.cerere, self.fel,
				int(PCSC_LIMITA)))
			self._urmatorul()
		self._ceas = self.temporizator(PCSC_LIMITA, termen)
		if not self.executor.porneste(('/bin/sh', '/bin/sh', '-c', comanda), gata):
			incheie(None)
			self._pas_pcsc = None
			self._opreste_ceasul()
			_jurnal("%s %s: PC/SC: comanda n-a pornit" % (self.cerere, self.fel))
			self._urmatorul()

	def _urmatorul(self):
		if self.gata:
			return
		if not self._pasi:
			self._termina(True, self._final[0], nume=self._final[1], ramane_ales=self._ramane_ales)
			return
		fel_pas, sufix, actiune = self._pasi.pop(0)
		if fel_pas == 'pcsc':
			self._pe_fir(comanda_pcsc, self._fa_pcsc, 'pcscd')
			return
		if fel_pas == 'leaga' and sufix == SUFIX_GOL:
			self._fa_pasul(fel_pas, sufix, actiune, None)
			return
		fel = self.fel
		cuvant = 'start' if fel_pas == 'leaga' else actiune
		if self.proba_jurnal and cuvant == 'restart':
			# Configuration is already prepared or restored. We do not rewrite profile.
			self._pe_fir(lambda s: argv_script(s, fel, sufix, cuvant),
				lambda argv: self._fa_pasul(fel_pas, sufix, actiune, argv), sufix)
			return
		if self.dupa_configurare:
			self._pe_fir(lambda s: argv_pregatit(s, fel, sufix, cuvant, numai_profil=True,
				valideaza=self._profil_inca_ales),
				lambda argv: self._fa_pasul(fel_pas, sufix, actiune, argv), sufix)
			return
		self._pe_fir(lambda s: argv_pregatit(s, fel, sufix, cuvant) if fel_pas == 'script' else argv_script(s, fel, sufix, cuvant),
			lambda argv: self._fa_pasul(fel_pas, sufix, actiune, argv), sufix)

	def _fa_pasul(self, fel_pas, sufix, actiune, argv):
		"""On thread enigma2: the link or the step script; `argv` = argv_script read just before (None: not ready to start)."""
		if self.dupa_configurare and not self._profil_inca_ales():
			self._termina(True, 'stare_schimbata')
			return
		if fel_pas == 'leaga':
			if sufix != SUFIX_GOL and argv is None:
				# the new script disappeared in the meantime: the link does not move to a script that is no longer there
				self._termina(False, 'necunoscut', nume=curata_nume(sufix))
				return
			fel = self.fel
			def leaga(sistem):
				try:
					sistem.pune_legatura(DOSAR_SCRIPTURI + '/' + fel, fel + '.' + sufix)
					if self._sursa_retuned:
						_pastreaza_sursa_retuned(self._sursa_retuned)
					return None
				except (OSError, ValueError) as e:
					return curata_nume(getattr(e, 'strerror', None) or str(e))
			def legat(eroare):
				self._scrie_legatura = False
				if eroare is not None:
					self._termina(False, 'legatura', eroare=eroare)
				else:
					self._urmatorul()
			self._scrie_legatura = True
			self._pe_fir(leaga, legat, sufix)
			return
		self._pas = (sufix, actiune)
		if isinstance(argv, dict) and argv.get('motiv') == 'program_stricat':
			# A single repair cycle. After opkg we reread including script,
			# without responses from SistemCuMemorie from before reinstallation.
			n = _modul_pregatire('HdsModulNepornit')

			def repara(sistem):
				if not n.repara_program(self.sistem, argv['program']):
					return None
				return argv_pregatit(sistem, self.fel, sufix, actiune, numai_profil=self.dupa_configurare,
					valideaza=self._profil_inca_ales if self.dupa_configurare else None)

			def reparat(nou):
				if isinstance(nou, tuple):
					self._fa_pasul(fel_pas, sufix, actiune, nou)
				else:
					self._termina(False, 'nu_a_pornit', nume=sufix, diagnostic=nou or argv)

			self._pe_fir(repara, reparat, sufix, n.TERMEN_UPDATE_S + n.TERMEN_INSTALARE_S + self.limita)
			return
		if argv is None:
			self._termina(False, 'necunoscut', nume=curata_nume(sufix))
			return
		if self.la_pas is not None:
			self.la_pas(actiune, sufix)
		self._cod, self._iesire = None, ''
		if actiune in ('start', 'restart'):
			self._inceput = time.time()   # CAM0612A: startup time of the new module (the old module could still write ecm.info)
		self._ceas = self.temporizator(self.limita, self._termen)
		pas = self._pas
		if not self.executor.porneste(argv, lambda cod, iesire: self._script_gata(pas, cod, iesire)):
			self._opreste_ceasul()
			self._termina(False, 'nu_s_a_oprit' if actiune == 'stop' else 'nu_a_pornit', nume=sufix)

	def _profil_inca_ales(self):
		return not self.gata and self._generatie_profil == generatie() and \
			self._alegere_profil == _semn_alegere_profil(self.sistem, self.fel) and \
			_ales_pentru_profil(self.sistem, self.fel, self.sufix) and \
			self._alegere_profil == _semn_alegere_profil(self.sistem, self.fel)

	def _script_gata(self, pas, cod, iesire):
		if self.gata or pas is not self._pas:
			return   # finished in the meantime (timeout): the script went on by itself
		self._opreste_ceasul()
		self._cod, self._iesire = cod, iesire
		self._ramase = self.verificari
		self._verifica()

	def _verifica(self):
		if self.gata:
			return
		fel = self.fel
		self._pe_fir(lambda s: citeste(s, fel), self._dupa_verificare, self._pas[0])

	def _dupa_verificare(self, st):
		sufix, actiune = self._pas
		asteptat = actiune != 'stop'
		e = st.emulator(sufix)
		if e is not None and not e.verificabil:
			# the script does not write any executable: the process cannot be seen, the script code remains. CAM0612A: a script that exits
			# with 0 even though its program is missing or cannot start (diagnostic_modul) has not started anything.
			ok = self._cod == 0 and (not asteptat or diagnostic_modul(self.sistem, self.fel, sufix) is None)
		else:
			ok = bool(e is not None and e.pids) == asteptat
		if ok:
			if actiune == 'stop' and sufix in self._jurnale_oprite:
				cai = self._jurnale_oprite.pop(sufix)
				self._pe_fir(lambda s: pastreaza_jurnale(s, sufix, cai),
					lambda _r: self._urmatorul(), sufix)
				return
			self._urmatorul()
			return
		if self._ramase > 0 and (e is None or e.verificabil):
			self._ramase -= 1
			self._ceas = self.temporizator(1.0, self._verifica)
			return
		self._termina(False, 'nu_s_a_oprit' if actiune == 'stop' else 'nu_a_pornit', nume=sufix, cod=self._cod,
			raspuns=raspuns_scurt(self._iesire))

	def _termen(self):
		if self.gata or self._pas is None:
			return
		self._ceas = None
		self._termina(False, 'termen', nume=self._pas[0], secunde=int(self.limita))

	def _opreste_ceasul(self):
		c, self._ceas = self._ceas, None
		if c is not None:
			c.opreste()

	def _termina(self, ok, motiv, **extra):
		if self.gata:
			return
		self.gata = True
		self._opreste_ceasul()
		c = self.cititor
		if c is not None and c.in_curs():
			c.opreste()      # a thread read still in progress: its result is discarded
		self.rezultat = {'ok': ok, 'motiv': motiv, 'fel': self.fel, 'nume': '', 'cod': None, 'raspuns': '',
			'eroare': '', 'secunde': 0, 'ramane_ales': False}
		self.rezultat.update(extra)
		if motiv == 'nu_a_pornit' and 'diagnostic' not in extra:
			# CAM0612A: why it did not start (missing program, no permission, different processor, a library), for message and log
			self.rezultat['diagnostic'] = diagnostic_modul(self.sistem, self.fel, self.rezultat.get('nume') or '')
		if _curenta[0] is self:
			_curenta[0] = None
		_generatie[0] += 1   # 0.7.7: a read started before (screen, web page) is old
		tine_minte_oprirea(self.rezultat, self.sistem)   # 0.7.5: Red on the chosen module is not started again after the interface
		if ok and motiv in ('ales', 'pornit', 'repornit'):
			# CAM0612A: the module started now can be started again after the interface, without a pause (see _FAILED_AFTER_INTERFACE)
			_ESUATE_DUPA_INTERFATA.pop(_cheie_esec(self.sistem, self.fel, self.rezultat.get('nume')), None)
		f = self.la_final
		if f is not None:
			f(self.rezultat)
		_dupa_operatie(self.rezultat)
		if self.proba_jurnal != 'inceput':
			refa_canalul_dupa_modul(self.rezultat, self.sistem, self.temporizator, self._inceput)

	def desprinde(self, la_final=None):
		"""the screen closes: the steps continue, the result goes to `la_final` (or nowhere)."""
		self.la_pas = None
		self.la_final = la_final


def _dupa_operatie(rezultat):
	"""0.7.4: after a module has been selected, started or restarted (from the TV or web), the port guard
	(Components/HdsPorturi.py) looks again, shortly after, if two services request the same port. Does not
	throw. 0.7.4 (P4): a module that did not start because its program is missing a library that the external feed has (OpenSSL
	1.0/1.1/3, libcrypt.so.1, /lib/ld-linux.so.3) receives it by itself and starts again (Components/HdsBibliotecaLipsa.py)."""
	if not rezultat.get('ok') and rezultat.get('motiv') == 'nu_a_pornit':
		try:
			from Components import HdsBibliotecaLipsa
			HdsBibliotecaLipsa.dupaCadereModul(rezultat.get('fel'), rezultat.get('nume'))
		except Exception:
			pass
		return
	if not rezultat.get('ok') or rezultat.get('motiv') not in ('ales', 'pornit', 'repornit'):
		return
	try:
		from Components import HdsPorturi
		HdsPorturi.dupa_schimbare()
	except Exception:
		pass


# ---------------------------------------------------------------- the scrambled channel restored after the new module
# (CAM0612A) AS548 (Novaler 4K PRO, Morocco, 06.12.2026): OSCam-emu chosen with an open BISS channel; the first ECM left
# before the emulator reader was ready ("no suitable readers found"), it went to the network readers and expired, and dvbapi
# did not retry: black screen until a new manual zap. Now, after a module has been chosen, started or successfully restarted:
# after REFA_CANAL_S seconds, if it is the same channel, the channel is scrambled (sIsCrypted or CAIDs in PMT) or the T2-MI stream
# started is encrypted (Hds.DabT2.pornire.flux_criptat), and no module has written FISIER_ECM since the beginning of the operation
# (so nothing decrypted with the new module), the decoder has no image (sVideoHeight 0) and no CI module is ready in a slot (a CI
# decrypts without FISIER_ECM), the channel is played once again (like a zap on the same channel: enigma2 sends CA PMT again).
# A channel that is visible is not touched; a single attempt per operation. Rule 10: it is a mistake (black until a manual zap
# after a successful choice), not a new behavior to choose, so no setting.
REFA_CANAL_S = 8.0
_refaceri = []      # pending timers (kept alive)


def _jurnal_canal(text):
	print("[HdsModuleAcces] %s" % text)


def _canal_codat(nav):
	"""True when the currently played service is coded (sIsCrypted or CAIDs in PMT) or it is the started T2-MI stream, encrypted. Does not throw."""
	try:
		from enigma import iServiceInformation as I
		s = nav.getCurrentService()
		info = s and s.info()
		if info is not None:
			if info.getInfo(I.sIsCrypted) == 1:
				return True
			obiect = info.getInfoObject(I.sCAIDs)
			if isinstance(obiect, (list, tuple)) and any(int(v) & 0xFFFF for v in obiect):
				return True
	except Exception:
		pass
	try:
		import sys
		t2 = sys.modules.get('Hds.DabT2.pornire')
		return bool(t2 is not None and t2.flux_criptat())
	except Exception:
		return False


def _are_imagine(nav):
	"""True when the decoder has an image (sVideoHeight > 0); False when not or when it cannot be determined. Does not throw."""
	try:
		from enigma import iServiceInformation as I
		s = nav.getCurrentService()
		info = s and s.info()
		return bool(info is not None and int(info.getInfo(I.sVideoHeight)) > 0)
	except Exception:
		return False


def _ci_pregatit():
	"""True when a CI module is ready in a slot (sloturi_ci, status 2): it can decrypt without FISIER_ECM."""
	return any(cod == 2 for _slot, cod, _nume in sloturi_ci())


def ecm_dupa(sistem, inceput):
	"""True when FISIER_ECM was written from `inceput` (a module responded to an ECM). Only the file time."""
	try:
		return os.stat(sistem.cale(FISIER_ECM)).st_mtime >= inceput - 1
	except (OSError, AttributeError):
		return False


def refa_canalul_dupa_modul(rezultat, sistem, temporizator=None, inceput=None, nav=None, codat=None, imagine=None, ci=None):
	"""See above. Only on the receiver (the real system) or with `nav` given (tests also give `codat(nav)`, `imagine(nav)`, `ci()`). Do not
	discard."""
	try:
		if not rezultat.get('ok') or rezultat.get('motiv') not in ('ales', 'pornit', 'repornit'):
			return
		if nav is None:
			if not citire_pe_fir(sistem):
				return
			import NavigationInstance
			nav = NavigationInstance.instance
		if nav is None:
			return
		ref = nav.getCurrentlyPlayingServiceReference()
		text = ref.toString() if ref is not None else ''
		if not text:
			return
		inceput = time.time() if inceput is None else inceput
		codat = codat or _canal_codat
		imagine = imagine or _are_imagine
		ci = ci or _ci_pregatit
		ceas = temporizator or Temporizator

		def verifica():
			if loc and loc[0] in _refaceri:
				_refaceri.remove(loc[0])
			try:
				acum = nav.getCurrentlyPlayingServiceReference()
				if acum is None or acum.toString() != text or not codat(nav) or ecm_dupa(sistem, inceput) or imagine(nav) or ci():
					return
				_jurnal_canal("%s.%s a pornit, canalul codat nu s-a decriptat in %d s: il redau o data din nou" %
					(rezultat.get('fel'), rezultat.get('nume'), int(REFA_CANAL_S)))
				nav.stopService()
				try:
					nav.playService(acum, checkParentalControl=False)
				except TypeError:
					nav.playService(acum)
			except Exception as e:
				_jurnal_canal("refacerea canalului: %r" % (e,))
		loc = []
		loc.append(ceas(REFA_CANAL_S, verifica))
		_refaceri.append(loc[0])
	except Exception as e:
		_jurnal_canal("refacerea canalului: %r" % (e,))


# ---------------------------------------------------------------- reading on a thread (0.7.7)
# The 4-7 s block of the module screen, measured on two receivers (0.7.6, Python 3.14): a screen refresh (at 5 s) and
# a web page request /conditional-access (at 5 s) cause on thread enigma2 ~1200 system calls (types, scripts read twice,
# /proc for three searches). Only 0,3-0,4 s hold; while another Python thread calculates (in the first minutes after
# interface boot, IPTV guide import, HdsIptvEpg, ~3 minutes at ~97%), each call waits for the Python lock ~5 ms, so 4,8-7,4
# s. Now: (1) a read remembers what it read (SistemCuMemorie), so the same links, folders and files are requested only
# once; (2) the screen and web page read on a separate thread (CitirePeFir) and write the result on thread enigma2. Choosing,
# starting and stopping (Operation) remain on thread enigma2, as before.
class SistemCuMemorie(object):
	"""A system (SistemAcces or a test one) whose readings are remembered as long as the object lives (a single
	screen or web page read). Read-only: choice and writes do not pass through here."""

	def __init__(self, sistem):
		self._sistem = sistem
		self._tinute = {}
		self.radacina = getattr(sistem, 'radacina', '/')
		self.pid_propriu = sistem.pid_propriu

	def _tine(self, cheie, functie, *argumente):
		try:
			bun, valoare = self._tinute[cheie]
		except KeyError:
			try:
				bun, valoare = True, functie(*argumente)
			except (OSError, IOError, ValueError) as e:
				bun, valoare = False, e
			self._tinute[cheie] = (bun, valoare)
		if bun:
			return valoare
		raise type(valoare)(*valoare.args)

	def cale(self, p):
		return self._sistem.cale(p)

	def listeaza(self, p):
		return list(self._tine(('listeaza', p), self._sistem.listeaza, p))

	def legatura(self, p):
		return self._tine(('legatura', p), self._sistem.legatura, p)

	def citeste(self, p, *argumente):
		return self._tine(('citeste', p) + argumente, self._sistem.citeste, p, *argumente)

	def exista(self, p):
		return self._tine(('exista', p), self._sistem.exista, p)

	def executabil(self, p):
		return self._tine(('executabil', p), self._sistem.executabil, p)

	def tinta(self, p):
		return Sistem.tinta(self, p)

	def __getattr__(self, nume):
		# anything else (writes, test system helpers) goes directly to the underlying system
		return getattr(self._sistem, nume)


def semn_scripturi(sistem):
	"""What changes when a module script appears, disappears or is replaced: the time and inode of the script folder
	and the adapter folder (Components/HdsAdaptorModule.FOLDER). Two system calls: the screen asks it at every
	refresh and calls pregateste_scripturi (on thread enigma2) only when it has changed."""
	dosare = [DOSAR_SCRIPTURI]
	try:
		try:
			from Components import HdsAdaptorModule as A
		except ImportError:  # probes on PC
			import HdsAdaptorModule as A
		dosare.append(A.DOSAR)
	except Exception:
		pass
	semn = []
	for d in dosare:
		try:
			st = os.stat(sistem.cale(d))
			semn.append((d, st.st_ino, st.st_mtime_ns))
		except (OSError, AttributeError):
			semn.append((d, None))
	return tuple(semn)


class ModuleCitite(object):
	"""Replaced HdsModuleAcces with Components/HdsStreamRelay.state(H=...): states are already read on the thread (screen,
	web page), so the relay logic (which module is running or selected) no longer reads modules on the enigma2
	thread. On the test receiver, with the screen open, this reading alone kept the main thread busy for 3-7 s per refresh."""

	def __init__(self, stari):
		self.stari = stari

	def SistemAcces(self):
		return None

	def feluri_de_aratat(self, sistem=None, pregateste=True):
		return self.stari


# PSC6 (TODO 17.11 15:10, MG4): on the receiver, preparation (HdsAdaptorModule and HdsPazaScripturi: listings, script reads, opkg status,
# copies) ran on thread enigma2 after any change in /etc/init.d, from the module screen refresh, from GET /conditional-access
# and from Decryption Information; each system call waits for the Python lock while another thread works (IPTV guide). Now it runs
# on a thread (CitirePeFir), only one at a time; a change seen while running is remembered and triggers a single run after it (no
# matter how many requests come in the meantime). On thread enigma2 remain semn_scripturi (two os.stat) and, at the end, the
# automatic reinstallation of scripts deleted without a copy (HdsPazaScripturi.reinstaleaza_daca_lipsesc, the eTimer of
# its work). Preparation is not related to the screen: closing the screen does not stop it (it only writes to the script
# folders). A test system (a root in a folder, without `cititor`) prepares on the spot, as before.
_pregatite = {'semn': None, 'cititor': None, 'din_nou': False}


def pregateste_la_schimbare(sistem, cititor=None):
	"""pregateste_scripturi only when something has changed in the script folders (semn_scripturi, two system calls); on the receiver
	(or with `cititor`, at tests) on a thread, see PSC6 above. The module screen, web page and Decryption Information
	then read on a thread, without preparation. Do not discard."""
	try:
		semn = semn_scripturi(sistem)
		if semn == _pregatite['semn']:
			return
		if cititor is None and not citire_pe_fir(sistem):
			_pregatite['semn'] = semn
			pregateste_scripturi(sistem)
			return
		c = _pregatite['cititor']
		if c is not None and c.in_curs():
			_pregatite['din_nou'] = True
			return
		c = _pregatite['cititor'] = cititor or CitirePeFir()   # a new one for each preparation (rare: only on a change)
		_pregatite['semn'] = semn
		_pregatite['din_nou'] = False

		def gata(_rezultat, eroare):
			if eroare is not None:
				_jurnal("pregatirea scripturilor: %r" % (eroare,))
			try:
				_modul_pregatire('HdsPazaScripturi').reinstaleaza_daca_lipsesc(sistem)
			except Exception as e:
				_jurnal("HdsPazaScripturi: %r" % (e,))
			if _pregatite['din_nou']:
				_pregatite['din_nou'] = False
				pregateste_la_schimbare(sistem, cititor)

		c.porneste(lambda: pregateste_scripturi(sistem, reinstalare=False), gata)
	except Exception as e:
		_pregatite['semn'] = None    # preparation did not start: the next request tries again
		_jurnal("pregatirea scripturilor: %r" % (e,))


def citire_pe_fir(sistem):
	"""True when reading runs on a thread: the receiver's real system (root /). A test system (a root in a
	folder) is read on the spot, so tests see the result immediately."""
	return getattr(sistem, 'radacina', '/') in ('/', '')


def porniri_panou(sistem=None):
	"""Module identity and age of the most recent process. Read-only, on the search
	thread. PID + starttime avoids confusing a reused PID. Age comes from uptime, not calendar time."""
	sistem = sistem or SistemAcces()
	stari = feluri_de_aratat(sistem, pregateste=False)
	grupuri = [(st.fel, st.ales, e.sufix, e.pids) for st in stari for e in st.emulatoare if e.pids]
	grupuri += [('', '', a['cale'], a['pids']) for a in pornite_de_alt_program(sistem, stari)]
	try:
		uptime = float(sistem.citeste('/proc/uptime', 128).split()[0])
		hz = os.sysconf('SC_CLK_TCK')
	except (OSError, ValueError, IndexError, AttributeError):
		uptime, hz = None, 100
	semne, varste = [], []
	for fel, ales, sufix, pids in grupuri:
		for pid in pids:
			try:
				stat = sistem.citeste('/proc/%d/stat' % pid, 4096)
				campuri = stat[stat.rindex(')') + 1:].split()
				if campuri[0] in ('Z', 'X'):
					continue
				start = int(campuri[19])  # field 22, after pid and (comm)
				exe = sistem.legatura('/proc/%d/exe' % pid)
			except (OSError, ValueError, IndexError):
				# Unknown identity: we do not assume the process just started.
				start, exe = None, ''
			semne.append((fel, ales, sufix, pid, start, exe))
			if start is not None and uptime is not None and hz > 0:
				varsta = uptime - start / float(hz)
				if varsta >= 0:
					varste.append(varsta)
	return tuple(sorted(semne)), min(varste) if varste else None


def cauta_panou(sistem=None):
	"""Actual HTTP search and identities before/after, without preparation or module restart."""
	sistem = sistem or SistemAcces()
	C = _modul_pregatire('HdsInterfeteCam')
	# A slow HTTP probe can cross the startup threshold before returning.
	inainte, varsta = porniri_panou(sistem)
	g = generatie()
	rez = dict(C.cauta(sistem=sistem))
	dupa, varsta_finala = porniri_panou(sistem)
	if varsta is None:
		varsta = varsta_finala
	rez['panou_procese'] = dupa
	rez['panou_recent'] = varsta is not None and varsta < 20
	rez['panou_schimbat'] = inainte != dupa or g != generatie()
	return rez


class CautarePanou(object):
	"""Worker without callback to the screen. Closing discards the object; the thread only finishes local reads."""

	def __init__(self):
		import threading
		self.rezultat = None
		self._gata = threading.Event()
		t = threading.Thread(target=self._lucreaza, name='HdsPanouCam')
		t.daemon = True
		t.start()

	@property
	def gata(self):
		return self._gata.is_set()

	def _lucreaza(self):
		try:
			self.rezultat = cauta_panou()
		except Exception as e:
			_jurnal('cautarea panoului: %s' % type(e).__name__)
			self.rezultat = {'result': False, 'cam_uri': []}
		finally:
			self._gata.set()


class CitirePeFir(object):
	"""porneste(task, la_sfarsit): task() on a separate thread; la_sfarsit(result, error) comes on thread enigma2, from a
	eTimer that watches PAS_MS. Only one at a time: while running, porneste() returns False. opreste() (screen closes): the
	incoming result is discarded. `fir(functie)` and `fabrica_ceas` are given for tests."""
	PAS_MS = 100

	def __init__(self, fir=None, fabrica_ceas=None):
		self._fir = fir
		self._fabrica_ceas = fabrica_ceas
		self._lucru = None
		self._ceas = None

	def in_curs(self):
		return self._lucru is not None

	def porneste(self, lucru, la_sfarsit):
		if self._lucru is not None:
			return False
		stare = {'la_sfarsit': la_sfarsit, 'generatie': generatie()}

		def ruleaza():
			# The closure remains in the parent, including its writes and guards.
			# Only reads from the closed table can pass through the pipe.
			anterior = getattr(_CONTEXT_CITIRI, 'stare', None)
			_CONTEXT_CITIRI.stare = {'activ': self._fir is None, 'generatie': stare['generatie'], 'oprit': stare.get('oprit', False)}
			stare['context'] = _CONTEXT_CITIRI.stare
			try:
				stare['rezultat'] = lucru()
			except Exception as e:
				stare['eroare'] = e
			finally:
				_CONTEXT_CITIRI.stare = anterior
				stare['gata'] = True

		if self._ceas is None:
			fabrica = self._fabrica_ceas
			if fabrica is None:
				from enigma import eTimer as fabrica
			self._ceas = fabrica()
			self._ceas.callback.append(self._verifica)
		self._lucru = stare
		try:
			# We start tracking before the thread: a refused clock does not
			# leave a write free after the caller has received an error.
			self._ceas.start(self.PAS_MS, False)
			if self._fir is not None:
				self._fir(ruleaza)
			else:
				import _thread
				_thread.start_new_thread(ruleaza, ())
		except Exception:
			self.opreste()
			raise
		return True

	def _verifica(self):
		stare = self._lucru
		if stare is None or not stare.get('gata'):
			return
		self._ceas.stop()
		self._lucru = None
		stare['la_sfarsit'](stare.get('rezultat'), stare.get('eroare'))

	def opreste(self):
		stare = self._lucru
		if stare is not None:
			stare['oprit'] = True
			if stare.get('context') is not None:
				stare['context']['oprit'] = True
		self._lucru = None
		if self._ceas is not None:
			self._ceas.stop()
			del self._ceas.callback[:]
			self._ceas = None

# ---------------------------------------------------------------- module guard (0.7.7) Two
# things requested after comparing others' module managers, started from the factory, without settings and without new texts: (1)
#   SINGLE CHOICE: a module installed from Extensions, from the web page, with opkg or from another manager becomes the only one chosen
#       and started (same operation as Green), when its type has no module chosen and the user has not chosen None (SEMN_NICIUNUL, set
#       by tine_minte_oprirea, kept across reboots). Only a NEW script: compared to the list of seen ones (FISIER_STIUTE; at the first
#       run the list is made without choosing anything, so a receiver brought up to date with None chosen before the sign does not
#       start a module by itself), seen at two consecutive checks, with opkg free, without another module command in progress, without
#       the Red sign and without another running module. Two new ones at once: the first by name. An evaluated script enters the list,
#       chosen or not, so it does not start much later, unexpectedly.
#   (2) FALL GUARD: the chosen module, seen running, which disappeared at two consecutive checks without our stop, is started again
#       (Operation starts), with a line in the log, at most INCERCARI_PE_ORA attempts in the last 60 minutes (kept in /tmp, across
#       interface reboot). Difference from intentional stop: the module's pid file (from its command line, otherwise a *.pid
#       containing its pid). The OSCam family (and NCam) deletes it on clean exit (stopped from its web page, with the script, with SIGTERM
#       from another manager) and leaves it on fall (SIGKILL from lack of memory, SIGABRT, SIGSEGV without its internal guard). Remaining
#       pid file = fall; deleted = intentionally stopped, not restarted; without a pid file it cannot be distinguished, so it is
#       not restarted. Not even when: Red sign, command in progress, opkg working, same program or another module running started by
#       another program (another manager replaced
# it). Easy check, on thread enigma2, at PAS_PAZA_S: two stats (semn_scripturi) and one link /proc/<pid>/exe for each
# module seen running. Full reading (same as the screen, plus pid files) runs on a thread (CitirePeFir) only when something
# has changed: a script, a disappeared process, a finished command, or once at PAS_COMPLET_S.
SEMN_NICIUNUL = '/etc/enigma2/.hds-modul-niciunul.'      # + fel
FISIER_STIUTE = '/etc/enigma2/.hds-module-stiute.json'
FISIER_INCERCARI = '/tmp/.hds-paza-module.json'
def _optimizareAcces(nume):
	try:
		from Components.HdsSoftCsa import optimizare
		return optimizare(nume)
	except ImportError:
		return False


def _paza_fara_pid():
	"""Explicit contract: the selected module remains running until Stop from the image."""
	try:
		from Components.config import config
		return bool(config.misc.hds_acces_paza_fara_pid.value)
	except Exception:
		return False


PAS_PAZA_S = 15.0
PAS_COMPLET_S = 120.0
INCERCARI_PE_ORA = 3
DOSARE_PID = ('/var/run', '/run', '/tmp', '/var/tmp')
DOSARE_PID_MAXIM = 64
STIUTE_MAXIM = 64 * 1024


def _ceas_monoton():
	return time.monotonic()


def _scrie_json(sistem, cale, date):
	c = sistem.cale(cale)
	nou = c + '.nou'
	with open(nou, 'w') as fh:
		json.dump(date, fh, sort_keys=True)
	os.replace(nou, c)


def _citeste_json(sistem, cale):
	try:
		date = json.loads(sistem.citeste(cale, STIUTE_MAXIM))
		return date if isinstance(date, dict) else None
	except (OSError, IOError, ValueError):
		return None


def _citeste_pid(sistem, cale):
	try:
		numar = sistem.citeste(cale, 64).split()[0]
		return int(numar) if numar.isdecimal() else None
	except (OSError, IOError, ValueError, IndexError):
		return None


def _pid_in_fisier(sistem, cale, pids):
	return _citeste_pid(sistem, cale) in pids


def fisier_pid(sistem, pids):
	"""The pid file of the module running with `pids`: the one from the command line (--pidfile FILE, --pidfile=FILE, -B FILE), if it contains
	one of the pids; otherwise a *.pid from DOSARE_PID or from /tmp/.<x>/ that contains one of them. None when it doesn't have one."""
	pids = set(pids or [])
	for pid in sorted(pids):
		try:
			argv = sistem.citeste('/proc/%d/cmdline' % pid, 4096).split('\0')
		except (OSError, IOError):
			continue
		for i, a in enumerate(argv):
			cale = None
			if a in ('--pidfile', '-B') and i + 1 < len(argv):
				cale = argv[i + 1]
			elif a.startswith('--pidfile='):
				cale = a.split('=', 1)[1]
			if cale and cale.startswith('/') and _pid_in_fisier(sistem, posixpath.normpath(cale), pids):
				return posixpath.normpath(cale)
	dosare = list(DOSARE_PID)
	try:
		dosare += ['/tmp/' + n for n in sorted(sistem.listeaza('/tmp')) if n.startswith('.') and _SUFIX_BUN.match(n[1:])]
	except OSError:
		pass
	for d in dosare[:DOSARE_PID_MAXIM]:
		try:
			nume = sorted(sistem.listeaza(d))
		except OSError:
			continue
		for n in nume[:PROGRAME_MAXIM]:
			if n.endswith('.pid') and _pid_in_fisier(sistem, d + '/' + n, pids):
				return d + '/' + n
	return None


def citeste_paza(sistem=None, fisiere_pid=None):
	"""Full guard reading (on a thread): for each type, the scripts, the chosen one, if it is running (pids, executable, pid file),
	if something of its own is running started by another program; existence of remembered pid files (`fisiere_pid`), opkg, signs.
	Read-only."""
	sistem = SistemCuMemorie(sistem or SistemAcces())
	stari = feluri_de_aratat(sistem, pregateste=False)
	alte = pornite_de_alt_program(sistem, stari, descriptori=False)
	rez = {'feluri': {}, 'fisiere_pid': {}, 'opkg': False,
		'stiute': _citeste_json(sistem, FISIER_STIUTE), 'incercari': _citeste_json(sistem, FISIER_INCERCARI)}
	for i, st in enumerate(stari):
		e = st.ales_emulator()
		f = {'scripturi': sorted(x.script for x in st.emulatoare), 'ales': e.sufix if e is not None else None,
			'categorie_lipsa': st.legatura == 'lipsa' and not st.are_gol,
			'legatura': st.legatura, 'pornite': sorted(x.sufix for x in st.pornite()), 'pids': [], 'exe': '', 'pid_fisier': None,
			'verificabil': bool(e is not None and e.verificabil), 'niciunul': sistem.exista(SEMN_NICIUNUL + st.fel),
			'oprit': oprit_de_om(sistem, st.fel)}
		if e is not None and e.pids:
			f['pids'] = list(e.pids)
			f['exe'] = _exe_proces(sistem, e.pids[0])
			f['pid_fisier'] = fisier_pid(sistem, e.pids)
			if st.fel == 'softcam' and e.sufix == 'ncam' and not f['oprit'] and not f['niciunul']:
				try:
					conf = configurare_modul(sistem, e.pids)
					if conf and posixpath.basename(conf) == 'ncam.conf':
						m = _modul_pregatire('HdsAccesLocal')
						f['sloturi'] = m.sloturi_in_asteptare(sistem.cale(posixpath.dirname(conf)),
							sistem.radacina.rstrip('/\\'))
						f['inserate'] = [d for d in f['sloturi'] if m._card_sci(sistem.cale(d))]
				except (OSError, ValueError, ImportError):
					pass
		scripturi = scripturile(sistem, st.fel)
		# A relocated binary can be outside the package directory but already accounted for by PID.
		externe = set(alt_program_pornit(sistem, st.fel, scripturi)).difference(f['pids'])
		f['alt_program'] = bool(externe) or (i == 0 and bool(alte))
		rez['feluri'][st.fel] = f
	for cale in fisiere_pid or ():
		rez['fisiere_pid'][cale] = sistem.exista(cale)
	try:
		rez['opkg'] = _opkg_lucreaza(sistem)
	except Exception:
		pass
	return rez


def ridica_limita_fisiere(sistem, pids):
	"""FAC2212A (AS1436): a launcher that says `ulimit 1024` instead of `ulimit -s 1024` caps every file the module writes
	at 1024 blocks of 512 bytes. The log then stays at exactly 524288 bytes and never reaches the rotation of the module;
	started at receiver boot, where SIGXFSZ is not ignored, the module is killed at every log line instead. The package
	belongs to its author, so its script stays as it is: the limit is taken off the running processes (the supervisor too,
	its next worker inherits it). Returns the processes changed. Kernels before 2.6.36 have no prlimit: nothing happens."""
	schimbate = []
	if sistem.radacina.rstrip('/\\'):
		return schimbate
	try:
		import resource
		fara = resource.RLIM_INFINITY
		for pid in pids:
			try:
				limita = resource.prlimit(pid, resource.RLIMIT_FSIZE)
				if limita[0] == fara:
					continue
				resource.prlimit(pid, resource.RLIMIT_FSIZE, (fara, fara))
			except (OSError, ValueError):
				continue
			schimbate.append(pid)
			_jurnal("procesul %d: limita de %d octeti pe fisier, pusa de scriptul modulului, a fost ridicata" % (pid, limita[0]))
	except (ImportError, AttributeError):
		pass
	return schimbate


def _redare_ocupata():
	"""Never restart a live module during recording or timeshift."""
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
		if nav is None or nav.getRecordings():
			return True
		service = nav.getCurrentService()
		ts = service and service.timeshift()
		return bool(ts and ts.isTimeshiftActive())
	except Exception:
		return True


def _import_ocupat():
	"""True while a settings import is running (Components/HdsImportSurse.busy); False when it cannot be determined"""
	try:
		try:
			from Components import HdsImportSurse as I
		except ImportError:  # probes on PC
			import HdsImportSurse as I
		return bool(I.ocupat())
	except Exception:
		return False


def _tmp_opkg(sistem, doar_semn=False):
	try:
		from Components.HdsOpkgOrfane import verifica_tmp
		return verifica_tmp(sistem.radacina, doar_semn)
	except (ImportError, AttributeError):
		return False


class PazaModule(object):
	"""Guard (1) and (2) from above. step() = easy check (from clock); now() = full reading, for example when opening the module
	screen. `sistem`, `operatie`, `cititor`, `ceas`, `fabrica_ceas` and `import_ocupat` are given for tests. While a settings
	import runs (Components/HdsImportSurse.busy: the copy put on the receiver reinstalls the module packages and chooses the module
	from the copy itself) and at the first reading after it, the guard does nothing and the current scripts enter the list of seen
	ones: modules put by the import are not taken as installed by the user."""

	def __init__(self, sistem=None, operatie=None, cititor=None, ceas=None, fabrica_ceas=None, import_ocupat=None):
		self.sistem = sistem or SistemAcces()
		self.import_ocupat = import_ocupat or _import_ocupat
		self.dupa_import = False
		self.Op = operatie or Operatie
		self.cititor = cititor or CitirePeFir()
		self.ceas = ceas or _ceas_monoton
		self.fabrica_ceas = fabrica_ceas
		self.ceas_pas = None
		self.vii = {}          # type -> {'suffix', 'pids', 'exe', 'pid_fisier', 'missing'}: the chosen module seen running
		self.vazute = {}       # type -> new scripts seen at the previous reading
		self.semn = None
		self.generatie = None
		self.ultima = None
		self.in_lucru = False   # an operation started by the guard, until la_final
		self.asteapta_legatura = False
		self.sloturi = ()
		self.inserate = set()

	# ------------------------------------------------ clock
	def porneste(self):
		if self.ceas_pas is not None:
			return
		fabrica = self.fabrica_ceas
		if fabrica is None:
			from enigma import eTimer as fabrica
		self.ceas_pas = fabrica()
		self.ceas_pas.callback.append(self.pas)
		self.ceas_pas.start(int(PAS_PAZA_S * 1000), False)
		try:
			from enigma import eHdsAccesEvents
			self.evenimente = eHdsAccesEvents.getInstance()
			self.evenimente.lost.get().append(self.legatura_pierduta)
		except (ImportError, AttributeError):
			pass

	def legatura_pierduta(self):
		"""The closed socket requests process confirmation, without starting a live process."""
		if not _optimizareAcces("hds_acces_evenimente") or in_curs() is not None:
			return
		if self.cititor.in_curs():
			self.asteapta_legatura = True
			return
		for v in self.vii.values():
			if not any(self._viu(pid, v['exe']) for pid in v['pids']):
				v['lipsa'] = max(v['lipsa'], 1)
		self.acum()


	def pas(self):
		"""Easy check; full reading only when something has changed. Do not discard."""
		try:
			if self.trebuie_citit():
				self.acum()
			elif self.sloturi and not self.cititor.in_curs() and not self.in_lucru and in_curs() is None:
				# Check only paused devices between full snapshots. Confirm the selection again on insertion.
				def lucru():
					m = _modul_pregatire('HdsAccesLocal')
					return any(m._card_sci(self.sistem.cale(d)) for d in self.sloturi)

				def gata(prezent, eroare):
					if prezent or self.asteapta_legatura:
						self.acum()
				if citire_pe_fir(self.sistem):
					self.cititor.porneste(lucru, gata)
				else:
					gata(lucru(), None)
		except Exception as e:
			_jurnal("paza: %r" % (e,))

	def trebuie_citit(self):
		if self.cititor.in_curs() or self.in_lucru:
			return False
		if self.import_ocupat() or self.dupa_import:
			return True
		if self.ultima is None or self.ceas() - self.ultima >= PAS_COMPLET_S or generatie() != self.generatie:
			return True
		if semn_scripturi(self.sistem) != self.semn or any(self.vazute.values()):
			return True
		if _tmp_opkg(self.sistem, doar_semn=True):
			return True
		for v in self.vii.values():
			if not any(self._viu(pid, v['exe']) for pid in v['pids']):
				return True
		return False

	def _viu(self, pid, exe):
		e = _exe_proces(self.sistem, pid)
		return bool(e) and e == exe

	def acum(self):
		"""Full reading on a thread (on the spot on a test system), then decision on the enigma2 thread. Do not discard."""
		if self.cititor.in_curs() or self.in_lucru:
			return
		g = generatie()
		semn = semn_scripturi(self.sistem)
		pid_uri = [v['pid_fisier'] for v in self.vii.values() if v.get('pid_fisier')]
		sistem = self.sistem

		def lucru():
			# Direct opkg commands bypass Ipkg. Reuse this worker after a database change.
			_tmp_opkg(sistem)
			citit = citeste_paza(sistem, pid_uri)
			for f in citit['feluri'].values():
				ridica_limita_fisiere(sistem, f['pids'])
			return citit

		def gata(rezultat, eroare):
			if eroare is not None:
				_jurnal("paza: citirea %r" % (eroare,))
			elif rezultat is not None and g == generatie():
				self.semn, self.generatie, self.ultima = semn, g, self.ceas()
				self.hotaraste(rezultat)
			if self.asteapta_legatura:
				self.asteapta_legatura = False
				self.legatura_pierduta()
		try:
			if citire_pe_fir(sistem):
				self.cititor.porneste(lucru, gata)
			else:
				gata(lucru(), None)
		except Exception as e:
			_jurnal("paza: %r" % (e,))

	# ------------------------------------------------ the decision
	def hotaraste(self, c):
		"""On thread enigma2, from full reading `c` (citeste_paza): at most one operation started. With a module command in progress,
		nothing (not even the status changes): the reading after it decides."""
		if in_curs() is not None or self.in_lucru:
			return
		if self.import_ocupat() or self.dupa_import:
			self.dupa_import = self.import_ocupat()
			self.vii = {}
			self.vazute = {}
			self._scrie_stiute(dict((fel, f['scripturi']) for fel, f in c['feluri'].items()))
			return
		actiuni = []
		self._caderi(c, actiuni)
		self._alegeri(c, actiuni)
		f = c['feluri'].get('softcam', {})
		prezente = set(f.get('inserate', ()))
		self.inserate.intersection_update(prezente)
		self.sloturi = tuple(d for d in f.get('sloturi', ()) if d not in self.inserate)
		if (prezente - self.inserate and not actiuni and not c['opkg'] and not f['alt_program']
				and f['ales'] == 'ncam' and f['pids'] and not f['oprit'] and not f['niciunul']
				and not _redare_ocupata() and any(self._viu(pid, f['exe']) for pid in f['pids'])):
			self.inserate.update(prezente)
			actiuni.append(('reporneste', 'softcam', 'ncam'))
		if actiuni and in_curs() is None:
			cerere, fel, sufix = actiuni[0]
			self._operatie(cerere, fel, sufix)

	def _caderi(self, c, actiuni):
		for fel, f in sorted(c['feluri'].items()):
			v = self.vii.get(fel)
			if f['ales'] is not None and f['pids']:
				self.vii[fel] = {'sufix': f['ales'], 'pids': f['pids'], 'exe': f['exe'], 'pid_fisier': f['pid_fisier'], 'lipsa': 0}
				continue
			if v is None:
				continue
			if f['ales'] != v['sufix']:
				del self.vii[fel]          # the user (or another program) chose something else
				continue
			v['lipsa'] += 1
			if v['lipsa'] < 2:
				continue
			nume = '%s.%s' % (fel, v['sufix'])
			del self.vii[fel]
			if f['oprit']:
				continue                   # Red: stopped by user
			motiv = None
			if c['opkg']:
				motiv = 'opkg lucreaza'
			elif f['alt_program']:
				motiv = 'ruleaza un modul pornit de alt program'
			elif f['pornite']:
				motiv = 'ruleaza alt modul al felului'
			elif not v['pid_fisier'] and not _paza_fara_pid():
				motiv = 'fara fisier pid nu se poate deosebi caderea de oprirea voita'
			elif v['pid_fisier'] and not c['fisiere_pid'].get(v['pid_fisier']):
				motiv = 'oprit curat (fisierul pid %s a fost sters)' % v['pid_fisier']
			if motiv:
				_jurnal("paza: %s nu mai ruleaza; nu il pornesc: %s" % (nume, motiv))
				continue
			if not self._incercare_permisa(nume, c):
				_jurnal("paza: %s a cazut, dar a fost pornit de %d ori in ultima ora: astept" % (nume, INCERCARI_PE_ORA))
				continue
			if v['pid_fisier']:
				_jurnal("paza: %s a cazut (fisierul pid %s a ramas): il pornesc din nou" % (nume, v['pid_fisier']))
			else:
				_jurnal("paza: %s nu mai ruleaza, fara fisier pid; mentinerea pornirii este aleasa: il pornesc din nou" % nume)
			actiuni.append(('porneste', fel, v['sufix']))

	def _alegeri(self, c, actiuni):
		stiute = c['stiute'] if 'stiute' in c else _citeste_json(self.sistem, FISIER_STIUTE)
		feluri = c['feluri']
		if stiute is None or not isinstance(stiute.get('feluri'), dict):
			self._scrie_stiute(dict((fel, f['scripturi']) for fel, f in feluri.items()))
			self.vazute = {}
			return
		lista = dict((fel, set(x for x in s if isinstance(x, str))) for fel, s in stiute['feluri'].items() if isinstance(s, list))
		schimbat = False
		vazute = {}
		for fel, f in sorted(feluri.items()):
			acum = set(f['scripturi'])
			vechi = lista.get(fel, set())
			if not c['opkg'] and vechi - acum:
				lista[fel] = vechi & acum      # removed scripts leave the list (a new installation is new again)
				schimbat = True
			noi = acum - lista.get(fel, set())
			if not noi:
				continue
			gata = noi & self.vazute.get(fel, set())
			vazute[fel] = noi - gata
			if not gata:
				continue
			if c['opkg'] or in_curs() is not None or self.in_lucru or actiuni:
				vazute[fel] = noi             # transient (or another operation started now): next time
				continue
			lista.setdefault(fel, set()).update(gata)
			schimbat = True
			for nou in sorted(gata):
				try:
					from Components import HdsImportExtra
					HdsImportExtra.ofera_cititoare_noi(fel, nou[len(fel) + 1:], self.sistem)
				except (ImportError, AttributeError) as eroare:
					_jurnal("oferta cititoare: %s" % type(eroare).__name__)
			motiv = None
			if f.get('categorie_lipsa'):
				motiv = 'lipseste legatura alegerii'
			elif f['ales'] is not None:
				motiv = 'e ales %s.%s' % (fel, f['ales'])
			elif f['legatura'] == 'fisier':
				motiv = 'legatura alegerii e un fisier'
			elif f['niciunul']:
				motiv = 'omul a ales Niciunul'
			elif f['oprit']:
				motiv = 'oprit de om'
			elif f['pornite'] or f['alt_program']:
				motiv = 'ruleaza alt modul'
			nou = sorted(gata)[0]
			if motiv:
				_jurnal("paza: modulul nou %s nu e ales singur: %s" % (', '.join(sorted(gata)), motiv))
				continue
			_jurnal("paza: modulul nou %s, niciun modul ales: il aleg si il pornesc" % nou)
			actiuni.append(('alege', fel, nou[len(fel) + 1:]))
		self.vazute = vazute
		if schimbat:
			self._scrie_stiute(dict((fel, sorted(s)) for fel, s in lista.items()))

	def _scrie_stiute(self, feluri):
		try:
			_scrie_json(self.sistem, FISIER_STIUTE, {'feluri': feluri})
		except (OSError, IOError, ValueError) as e:
			_jurnal("paza: lista modulelor stiute: %r" % (e,))

	def _incercare_permisa(self, nume, c=None):
		"""At most INCERCARI_PE_ORA attempts in the last 3600 s (system monotonic clock, same across interface reboot); the
		attempt is now written in FISIER_INCERCARI."""
		acum = self.ceas()
		date = ((c['incercari'] if c is not None and 'incercari' in c else _citeste_json(self.sistem, FISIER_INCERCARI)) or {})
		toate = date.get('incercari') if isinstance(date.get('incercari'), dict) else {}
		ale_lui = [t for t in toate.get(nume, []) if isinstance(t, (int, float)) and 0 <= acum - t < 3600]
		if len(ale_lui) >= INCERCARI_PE_ORA:
			return False
		toate[nume] = ale_lui + [acum]
		try:
			_scrie_json(self.sistem, FISIER_INCERCARI, {'incercari': toate})
		except (OSError, IOError, ValueError) as e:
			_jurnal("paza: incercarile: %r" % (e,))
		return True

	def _operatie(self, cerere, fel, sufix):
		self.in_lucru = True

		def gata(rezultat):
			self.in_lucru = False
			_jurnal("paza: %s %s.%s: %s" % (cerere, fel, sufix,
				text_jurnal(rezultat) if not rezultat.get('ok') else rezultat.get('motiv')))
		try:
			if not self.Op(cerere, fel=fel, sufix=sufix, sistem=self.sistem, la_final=gata).porneste():
				self.in_lucru = False
		except Exception as e:
			self.in_lucru = False
			_jurnal("paza: %s %s.%s: %r" % (cerere, fel, sufix, e))


_paza = [None]


def paza():
	"""Image module guard (one per process), started at the first call. Do not discard."""
	try:
		if _paza[0] is None:
			_paza[0] = PazaModule()
			_paza[0].acum()
		_paza[0].porneste()
		from Components.HdsPazaCititoare import porneste as porneste_paza_cititoare
		porneste_paza_cititoare()
	except Exception as e:
		_jurnal("paza: %r" % (e,))
	return _paza[0]


def paza_acum():
	"""Full guard reading right now (opening the module screen): a module installed just before is seen immediately."""
	p = paza()
	if p is not None:
		p.acum()


# ---------------------------------------------------------------- after interface reboot (0.7.5)
# darog69, forum 789 #2047 (Vu+ Duo 4K, 12.11.2026): the access module chosen and started from the module screen stopped at every interface
# reboot. The image did not stop it: a module manager from Extensions, left installed with the same module chosen, does
# "killall" on the module name at interface shutdown (so also on ours), and at boot it cannot start it from its paths. At receiver
# boot it works, because rc starts the chosen module before the interface. Now, just like at receiver boot: after every
# interface boot, the chosen module of each type that is not running is started again, once, through its script (Operation
# "starts", same as Green), with three exceptions:
#   - the user stopped it himself (Red, from screen or web) since the last receiver boot: sign MARCAJ_OPRIT + <type>,
#     in /tmp, so forgotten at receiver boot, when rc starts it anyway;
#   - a process with the name of a type's program is running from a place other than our programs (same module started by another
#     manager, e.g., with the program on a stick): we don't start a second module over it;
#   - a script that does not write any program (it cannot be seen if it is running).
# Limit: if the user keeps two managers on the same module, with good paths in both, at receiver boot the image's one wins, and after
# interface reboot the other one might win (it looks at 2 s after loading, we at INTARZIERE_INTERFATA). It works that way too; the
# answer for the user remains "a single manager".
MARCAJ_OPRIT = '/tmp/.hds-modul-oprit.'   # + fel
INTARZIERE_INTERFATA = 5.0                # seconds: the module stopped from the old interface had time to exit completely
_SUFIX_FEL = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$')
# CAM0612A (forum 789 #6239, stora1976, Vu+ Duo 4K): a chosen module that does not start (script exits, program does not appear)
# was started again at every check after the interface, and a second check started while the first was running gave "busy" and
# another retry after 10 s, to no avail. Now: a module started right then by another command (another check, the user, the guard)
# is not started again and its "busy" does not bring a retry; a module that did not start (MOTIVE_FARA_REINCERCARE)
# is no longer started by itself PAUZA_DUPA_ESEC_S seconds (across interface reboot, in the process memory enigma2
# no; a module started successfully by the user or the guard clears the pause). The module screen starts it anytime.
_ESUATE_DUPA_INTERFATA = {}     # (root, type, suffix) -> monotonic failure timer
MOTIVE_FARA_REINCERCARE = ('nu_a_pornit', 'termen', 'necunoscut')
PAUZA_DUPA_ESEC_S = 300.0


def _cheie_esec(sistem, fel, sufix):
	return (getattr(sistem, 'radacina', '/') if sistem is not None else '/', fel, sufix)


def uita_esecurile():
	"""CAM0612A: after a repair done by the image (e.g., scripts reinstalled by HdsPazaScripturi), modules that didn't start
	before can be started again after the interface, without pause."""
	_ESUATE_DUPA_INTERFATA.clear()


def _porneste_acelasi(cheie):
	"""True when the operation in progress starts or chooses the very module `cheie` = (type, suffix)"""
	o = in_curs()
	return o is not None and cheie is not None and o.cerere in ('porneste', 'alege') and (o.fel, o.sufix) == cheie


_dupa_interfata = []                      # pending timers (kept alive)
_citiri_dupa_interfata = []               # 0.7.7: current thread reads (kept alive until callback)


def _jurnal(text):
	print("[HdsModuleAcces] %s" % text)


def oprit_de_om(sistem, fel):
	"""True when the user stopped the type's selected module since the last receiver startup"""
	return bool(_SUFIX_FEL.match(fel or '')) and sistem.exista(MARCAJ_OPRIT + fel)


def tine_minte_oprirea(rezultat, sistem=None):
	"""From Operation._terminate: Red on the selected module sets the sign; any successful selection or start clears it. Do not discard."""
	try:
		if not rezultat.get('ok'):
			return
		fel = rezultat.get('fel') or ''
		motiv = rezultat.get('motiv')
		if not _SUFIX_FEL.match(fel):
			return
		if motiv == 'oprit':
			if not rezultat.get('ramane_ales'):
				return
			oprit = True
		elif motiv in ('ales', 'niciunul', 'pornit', 'repornit', 'ruleaza_deja'):
			oprit = False
		else:
			return
		sistem = sistem or SistemAcces()
		cale = sistem.cale(MARCAJ_OPRIT + fel)
		if oprit:
			with open(cale, 'w'):
				pass
		elif os.path.lexists(cale):
			os.remove(cale)
		# 0.7.7: None chosen by the user (screen, web page) is remembered across reboots: the guard does not choose a new module by itself; a
		# module chosen by the user clears the sign
		niciunul = sistem.cale(SEMN_NICIUNUL + fel)
		if motiv == 'niciunul':
			with open(niciunul, 'w'):
				pass
		elif motiv == 'ales' and os.path.lexists(niciunul):
			os.remove(niciunul)
	except (OSError, IOError, AttributeError, ValueError):
		pass


def alt_program_pornit(sistem, fel, scripturi=None):
	"""[pid] of processes that bear the name of a program of the type (from dosar_programe(type), written or not in a script), but
	do not run from our programs: the same module started by someone else. The name comes from /proc/<pid>/comm (15 signs)."""
	if scripturi is None:
		scripturi = scripturile(sistem, fel)
	dosar = dosar_programe(fel)
	nume = set()
	ale_noastre = set()
	for s in scripturi:
		for scris, tinta in s.cai.items():
			if posixpath.dirname(scris) == dosar or posixpath.dirname(tinta) == dosar:
				nume.add(posixpath.basename(scris)[:15])
				nume.add(posixpath.basename(tinta)[:15])
				ale_noastre.update((scris, tinta))
	try:
		for n in sorted(sistem.listeaza(dosar))[:PROGRAME_MAXIM]:
			c = dosar + '/' + n
			if sistem.executabil(c):
				nume.add(n[:15])
				ale_noastre.update((c, sistem.tinta(c)))
	except OSError:
		pass
	nume.discard('')
	rez = []
	if not nume:
		return rez
	try:
		pids = sorted(int(x) for x in sistem.listeaza('/proc') if x.isdigit())
	except OSError:
		return rez
	for pid in pids[:PROCESE_MAXIM]:
		if pid == 1 or pid == sistem.pid_propriu:
			continue
		baza = '/proc/%d' % pid
		try:
			comm = sistem.citeste(baza + '/comm', 256).strip()
		except (OSError, IOError):
			continue
		if comm[:15] not in nume:
			continue
		try:
			exe = sistem.legatura(baza + '/exe')
		except (OSError, ValueError):
			continue   # process exiting right now or kernel process
		if exe.endswith(_STERS):
			exe = exe[:-len(_STERS)]
		if exe not in ale_noastre:
			rez.append(pid)
	return rez


def _ales_de_pornit(sistem, st):
	"""Absent selection allowed now, common to initial reading and operation revalidation."""
	e = st.ales_emulator()
	if e is None or not e.verificabil or e.pids or oprit_de_om(sistem, st.fel):
		return None
	altele = alt_program_pornit(sistem, st.fel, scripturile(sistem, st.fel))
	if altele:
		_jurnal("%s.%s nu ruleaza, dar acelasi program ruleaza din alt loc (pid %s): nu pornesc al doilea"
			% (st.fel, e.sufix, ' '.join(str(p) for p in altele[:4])))
		return None
	if st.pornite():
		# Another module of the type runs, started by a manager from Extensions: it is not stopped for an old choice.
		_jurnal("%s.%s nu ruleaza, dar ruleaza alt modul al felului (%s): nu il opresc"
			% (st.fel, e.sufix, ', '.join(x.sufix for x in st.pornite())))
		return None
	return st.fel, e.sufix


def de_pornit_dupa_interfata(sistem=None, pregateste=True):
	"""[(type, suffix)]: the chosen module of each type that is not running now and must be started again (see above). `pregateste`=False:
	without pregateste_scripturi (0.7.7: reading from a thread from dupa_pornirea_interfetei; scripts are prepared by thread enigma2)."""
	sistem = sistem or SistemAcces()
	if pregateste:
		pregateste_scripturi(sistem)
	rez = []
	for fel in feluri(sistem):
		st = citeste(sistem, fel)
		ales = _ales_de_pornit(sistem, st)
		if ales is not None:
			rez.append(ales)
	return rez


def dupa_pornirea_interfetei(sistem=None, operatie=None, temporizator=None, intarziere=None, cititor=None):
	"""From HdsModuleLipsa.starts (after session creation, at every interface boot): after `intarziere` seconds, the chosen
	modules that are not running start again, one after another. If another module command is running right then ("busy",
	for example missing library brought from feed), another attempt after 10 s. `operatie` and `temporizator` are for
	tests, as is `cititor` (class CitirePeFir). On the receiver (citire_pe_fir) the module status is read on a thread (0.7.7). Do not
	discard."""
	Op = operatie or Operatie
	ceas = temporizator or Temporizator
	verificare = {'ocupat': False, 'din_nou': False}

	def pune_ceas(secunde, functie):
		loc = []

		def bate():
			if loc and loc[0] in _dupa_interfata:
				_dupa_interfata.remove(loc[0])
			functie()
		loc.append(ceas(secunde, bate))
		_dupa_interfata.append(loc[0])

	def elibereaza(incercari, amanare=None):
		verificare['ocupat'] = False
		if amanare is not None:
			verificare['din_nou'] = False
			pune_ceas(amanare, lambda: verifica(incercari))
		elif verificare['din_nou']:
			verificare['din_nou'] = False
			pune_ceas(0, lambda: verifica(incercari))

	def verifica(incercari):
		# If GUI was busy, 0 and 5 s clocks might hit together. The reserve remains, but waits
		# for the reading and start already begun, without another parallel turn through /proc.
		if verificare['ocupat']:
			verificare['din_nou'] = True
			return
		verificare['ocupat'] = True
		try:
			s = sistem or SistemAcces()
			pe_fir = citire_pe_fir(s)
			if not pe_fir:
				ramase = de_pornit_dupa_interfata(sistem)
		except Exception as e:
			_jurnal("dupa pornirea interfetei: %r" % (e,))
			elibereaza(incercari)
			return
		if not pe_fir:
			porneste_pe_rand(ramase, incercari)
			return
		# 0.7.7: on the receiver, scripts are prepared on thread enigma2 (only when something has changed), and reading types and
		# /proc (each type, plus alt_program_pornit) runs on a thread; starts remain on thread enigma2, in the callback. On
		# the test receiver, the reading held thread enigma2 0,47 s at 5 s after interface boot (while boot threads work, each system
		# call waits for the Python lock). The reader stays in _readings_after_interface until the callback (its clock has no other
		# master), a new one at every check. PSC6:
		# script preparation (when something has changed) runs on the same thread, before reading, so a replaced script is
		# seen and started right at this check; automatic reinstallation then comes on thread enigma2, in the callback.
		de_pregatit = False
		try:
			semn = semn_scripturi(s)
			alt = _pregatite.get('cititor')
			# a preparation started by someone else (web page, screen) and unfinished: we do it here too, before reading;
			# HdsPazaScripturi/HdsAdaptorModule locks wait for the other, and the second pass changes nothing
			if semn != _pregatite['semn'] or (alt is not None and alt.in_curs()):
				_pregatite['semn'] = semn
				de_pregatit = True
		except Exception as e:
			_jurnal("pregatirea scripturilor: %r" % (e,))

		def citeste():
			if de_pregatit:
				pregateste_scripturi(s, reinstalare=False)
			return de_pornit_dupa_interfata(SistemCuMemorie(s), pregateste=False)
		c = None
		try:
			c = (cititor or CitirePeFir)()
			_citiri_dupa_interfata.append(c)

			def gata(rezultat, eroare):
				if c in _citiri_dupa_interfata:
					_citiri_dupa_interfata.remove(c)
				if de_pregatit:
					try:
						_modul_pregatire('HdsPazaScripturi').reinstaleaza_daca_lipsesc(s)
					except Exception as e:
						_jurnal("HdsPazaScripturi: %r" % (e,))
				if eroare is not None:
					_jurnal("dupa pornirea interfetei: %r" % (eroare,))
					elibereaza(incercari)
					return
				porneste_pe_rand(rezultat or [], incercari)
			c.porneste(citeste, gata)
		except Exception as e:
			if c in _citiri_dupa_interfata:
				_citiri_dupa_interfata.remove(c)
			if de_pregatit:
				_pregatite['semn'] = None    # preparation did not start: the next check tries again
			_jurnal("dupa pornirea interfetei: %r" % (e,))
			elibereaza(incercari)

	def porneste_pe_rand(ramase, incercari):
		curent = ['', None]

		def urmatorul(rezultat=None):
			if rezultat is not None:
				cheie = curent[1]
				motiv = rezultat.get('motiv')
				_jurnal("%s: %s" % (curent[0], text_jurnal(rezultat) if not rezultat.get('ok') else motiv))
				if motiv in MOTIVE_FARA_REINCERCARE and cheie is not None:
					_ESUATE_DUPA_INTERFATA[_cheie_esec(sistem, cheie[0], cheie[1])] = _ceas_monoton()
				if motiv == 'ocupat' and incercari > 1 and not _porneste_acelasi(cheie):
					elibereaza(incercari - 1, 10.0)
					return
			if not ramase:
				elibereaza(incercari)
				return
			fel, sufix = ramase.pop(0)
			cheie = (fel, sufix)
			curent[0], curent[1] = fel + '.' + sufix, cheie
			if _porneste_acelasi(cheie):
				# CAM0612A: the same module is started right now (by another check, by the user, or by the guard): not again, without "busy"
				_jurnal("%s.%s e pornit chiar acum de alta comanda: nu il pornesc a doua oara" % (fel, sufix))
				curent[1] = None
				urmatorul()
				return
			t = _ESUATE_DUPA_INTERFATA.get(_cheie_esec(sistem, fel, sufix))
			if t is not None and 0 <= _ceas_monoton() - t < PAUZA_DUPA_ESEC_S:
				# CAM0612A (forum 789 #6239): it didn't start a few minutes ago; starting again would give the same result
				_jurnal("%s.%s e ales, dar nu a pornit acum %d s: nu il mai pornesc singur (se porneste din ecranul modulelor)"
					% (fel, sufix, int(_ceas_monoton() - t)))
				curent[1] = None
				urmatorul()
				return
			_jurnal("%s.%s e ales, dar nu ruleaza dupa pornirea interfetei: il pornesc din nou" % (fel, sufix))
			try:
				Op('porneste', fel=fel, sufix=sufix, sistem=sistem, la_final=urmatorul, dupa_interfata=True).porneste()
			except Exception as e:
				_jurnal("pornirea %s.%s: %r" % (fel, sufix, e))
				curent[1] = None
				urmatorul()
		# Only an automatic start that is really pending waits for the clock check of the boot (FAE16128). The queue stays
		# reserved meanwhile, and Operatie reads the selection and a manual stop again before the script.
		if ramase:
			import sys
			ceas_sistem = sys.modules.get('Components.HdsCeas')
			if ceas_sistem is not None:
				ceas_sistem.inainteDePornireaModulului(urmatorul)
				return
		urmatorul()

	try:
		if intarziere is None:
			if _optimizareAcces("hds_acces_pornire_rapida"):
				# Reading can advance while the rest of the interface is created. The operation
				# remains in the reader's callback on the main thread, with all existing checks.
				if citire_pe_fir(sistem or SistemAcces()):
					verifica(2)
				else:
					pune_ceas(0, lambda: verifica(2))
			intarziere = INTARZIERE_INTERFATA
		pune_ceas(intarziere, lambda: verifica(2))
	except Exception as e:
		_jurnal("dupa pornirea interfetei: %r" % (e,))
	if sistem is None and operatie is None:
		paza()   # 0.7.7: module guard (single selection, fallback guard), once per process


# ---------------------------------------------------------------- running outside the list (MDA, 14.11.2026)
# darog69 (forum 479 #2447, AX HD51): OSCam started by another module manager, with the program on a stick, and a CI
# module in the slot. The list shows only scripts from /etc/init.d, so the screen said "None (selected)" and "No module
# installed", even though a module was decrypting. The screen and web page now show what is running: process name (comm),
# executable, and PID, nothing else (no arguments, settings folder paths, or configuration). Signs, like at
# HdsInterfeteCam.search: name of a known access module (also works with modules linked as a client to socket enigma2,
# with protocol 3, which do not keep any path seen in /proc/net/unix); otherwise, only when no module from the list
# is running and something is decrypting (decryption socket or FISIER_ECM), the process holding the socket (S1) or a
# card reader / CA device without a tuner (S2). Nothing is started, stopped, or sent to the process.
# CAM0612A: and novacam (NovaCam Pro, Novaler manufacturer plugin, forum 789 #6239)
NUME_MODULE_CUNOSCUTE = re.compile(r'^(oscam|ncam|cccam|mgcamd|wicardd|gbox|doscam|newcs|camd3|evocamd|rqcamd|mbox|'
	r'softcam|novacam)', re.I)
ALTE_MAXIM = 4
# Reading descriptors (rare case, no known name) is remembered as follows: /tmp/ecm.info remains even after stopping
# the module, and the screen and web page query every 5 to 5 seconds.
TINUT_DESCRIPTORI_S = 60.0
_descriptori = {'t': None, 'sistem': None, 'rez': {}}


def _exe_proces(sistem, pid):
	try:
		exe = sistem.legatura('/proc/%d' % pid + '/exe')
	except (OSError, ValueError):
		return ''
	return exe[:-len(_STERS)] if exe.endswith(_STERS) else exe


def _pare_modul(p, decriptare):
	"""S1 or S2 from HdsInterfeteCam.search"""
	if p.socketuri & decriptare:
		return True
	return any(_CITITOR_CARD.match(d) or _CA.match(d) for d in p.dispozitive) and \
		not any(_FRONTEND.match(d) for d in p.dispozitive)


def pornite_de_alt_program(sistem=None, stari=None, descriptori=True):
	"""[{'name', 'path', 'pids'}]: access modules that are running, but not from the scripts in the list (started by another
	module manager or manually, for example with the program on a stick). Own process, pid 1 and script processes from `stari`
	do not enter; processes with the same executable (watchdog and child) are a single row. Fast: comm and exe for all
	processes; descriptors are read only in the rare case above, and only with `descriptori` (interfete_web, often requested
	by the first web page, remains at known names). Do not discard."""
	try:
		sistem = sistem or SistemAcces()
		if stari is None:
			stari = feluri_de_aratat(sistem)
		ale_noastre = set()
		for st in stari:
			for e in st.emulatoare:
				ale_noastre.update(e.pids)
		pids = sorted(int(x) for x in sistem.listeaza('/proc') if x.isdigit())[:PROCESE_MAXIM]
	except Exception:
		return []
	pids = [pid for pid in pids if pid != 1 and pid != sistem.pid_propriu and pid not in ale_noastre]
	gasite = {}
	for pid in pids:
		try:
			comm = sistem.citeste('/proc/%d' % pid + '/comm', 256).strip()
		except (OSError, IOError):
			continue
		if not NUME_MODULE_CUNOSCUTE.match(comm):
			continue
		exe = _exe_proces(sistem, pid)
		if exe:
			gasite.setdefault(exe, {'nume': curata_nume(comm), 'cale': curata_nume(exe, DESCRIERE_MAXIM), 'pids': [],
				'sters': program_sters(sistem, pid)})
			gasite[exe]['pids'].append(pid)
	if descriptori and not gasite and not ale_noastre:
		gasite = _dupa_descriptori(sistem, pids)
	return sorted(gasite.values(), key=lambda a: (a['pids'][0], a['cale']))[:ALTE_MAXIM]


def program_sters(sistem, pid):
	"""CAM0612A (AS545, Novaler 4K PRO): True when the process runs from a program that is no longer on disk (kernel writes
	" (deleted)" after /proc/<pid>/exe) and its path no longer exists: after a reboot, the module no longer starts. After
	a package update, the old process also shows " (deleted)", but the new program stays at the same path: then False."""
	try:
		exe = sistem.legatura('/proc/%d' % pid + '/exe')
	except (OSError, ValueError):
		return False
	return exe.endswith(_STERS) and not sistem.exista(exe[:-len(_STERS)])


def _dupa_descriptori(sistem, pids):
	"""{exe: row} after signs S1 / S2, only when something is decrypting; remembered TINUT_DESCRIPTORI_S for the same
	system (each process with all its descriptors is the most expensive read here)."""
	acum = time.time()
	t = _descriptori['t']
	if _descriptori['sistem'] is sistem and t is not None and 0 <= acum - t < TINUT_DESCRIPTORI_S:
		return dict(_descriptori['rez'])
	gasite = {}
	try:
		decriptare = inode_decriptare(sistem)
		semne = bool(decriptare) or sistem.exista(FISIER_ECM)
	except Exception:
		decriptare, semne = set(), False
	for pid in pids if semne else []:
		try:
			p = citeste_proces(sistem, pid)
		except Exception:
			p = None
		if p is None or not p.exe or not _pare_modul(p, decriptare):
			continue
		gasite.setdefault(p.exe, {'nume': curata_nume(p.comm or posixpath.basename(p.exe)),
			'cale': curata_nume(p.exe, DESCRIERE_MAXIM), 'pids': []})
		gasite[p.exe]['pids'].append(pid)
	_descriptori.update(t=acum, sistem=sistem, rez=dict(gasite))
	return gasite


def sloturi_ci(ui=None, interfete=None):
	"""[(slot, state, name)] for CI slots with an inserted module: state 1 = starting, 2 = ready (with the name given by the module),
	3 = slot stopped from the Common Interface screen. Empty slots (0) and non-existent ones (-1) are not included. `ui`
	= eDVBCI_UI, `interfete` = eDVBCIInterfaces (probes return some false). Without enigma (PC): []. Do not discard."""
	try:
		if ui is None or interfete is None:
			from enigma import eDVBCI_UI, eDVBCIInterfaces
			ui = ui or eDVBCI_UI.getInstance()
			interfete = interfete or eDVBCIInterfaces.getInstance()
		n = int(interfete.getNumOfSlots() or 0)
	except Exception:
		return []
	rez = []
	for slot in range(n):
		try:
			cod = int(ui.getState(slot))
			if cod in (1, 2, 3):
				rez.append((slot, cod, curata_nume(ui.getAppName(slot) or '') if cod == 2 else ''))
		except Exception:
			continue
	return rez


# ------------------------------------------------ pure reads from worker
_COPIL_CITIRI = False
_CONTEXT_CITIRI = threading.local()
_CITIRI_LOCALE = {}
_METODE_DISC = {n: getattr(Sistem, n) for n in ('cale', 'listeaza', 'legatura', 'citeste', 'exista', 'executabil', 'tinta')}


def diagnostic_nepornit(sistem, fel, sufix):
	"""ELF/data diagnostics only. Installation and texts remain with the
	caller. Bridge for serialized integration of the caller from outside this file."""
	return _modul_pregatire('HdsModulNepornit').diagnostic(sistem, fel, sufix)


def _sistem_serializabil(sistem):
	"""Unmodified disk reader only. Fixtures and systems with side effects keep
	their identity, methods, and execution in the parent."""
	while type(sistem) is SistemCuMemorie:
		if set(sistem.__dict__) != {'_sistem', '_tinute', 'radacina', 'pid_propriu'}:
			return False
		sistem = sistem._sistem
	return type(sistem) in (Sistem, SistemAcces) and set(sistem.__dict__) == {'radacina', 'pid_propriu'} and \
		all(getattr(type(sistem), n) is f for n, f in _METODE_DISC.items())


def _separa_citirea(nume, functie):
	from functools import wraps

	@wraps(functie)
	def citire(sistem=None, *argumente, **optiuni):
		context = getattr(_CONTEXT_CITIRI, 'stare', None)
		if _COPIL_CITIRI or os.name != 'posix' or not context or not context['activ']:
			return functie(sistem, *argumente, **optiuni)
		sistem = sistem or SistemAcces()
		if not _sistem_serializabil(sistem):
			return functie(sistem, *argumente, **optiuni)
		# Default preparation can write/adapt scripts. Remains in the parent;
		# pure calls from inside pass individually through this bridge.
		if nume == 'feluri_de_aratat' and (argumente[0] if argumente else optiuni.get('pregateste', True)) is not False:
			return functie(sistem, *argumente, **optiuni)
		if nume in ('interfete_web', 'fara_panou_web', 'dosare_configurare', 'pornite_de_alt_program') and \
				(argumente[0] if argumente else optiuni.get('stari')) is None:
			return functie(sistem, *argumente, **optiuni)
		if context['oprit']:
			raise RuntimeError('Citire anulata')
		from Tools import HdsModuleProces as P
		try:
			date = P.impacheteaza((argumente, optiuni))
		except TypeError:
			# Compatibility for a non-serializable argument, never pickle.
			return functie(sistem, *argumente, **optiuni)
		rez = P._proces.cere(dict(citire=nume, radacina=os.path.abspath(sistem.radacina),
			pid=sistem.pid_propriu, generatie=context['generatie'], argumente=date))
		if context['oprit']:
			raise RuntimeError('Citire anulata')
		if context['generatie'] != generatie():
			raise RuntimeError('Fotografia modulelor a fost invalidata')
		context['fotografie'] = {k: rez[k] for k in ('versiune', 'numar', 'generatie', 'pid', 'nice', 'perete_s', 'cpu_s')}
		return P.despacheteaza(rez['date'])
	return citire


for _nume_citire in (
	'feluri', 'citeste_scripturi', 'scripturile', 'citeste', 'memorie',
	'feluri_de_aratat', 'pornite_de_alt_program', 'alt_program_pornit',
	'interfete_web', 'fara_panou_web', 'dosare_configurare',
	'configurare_modul', '_loc_acces_local', '_citeste_stare_acces_local',
	'citeste_proces', 'inode_decriptare', 'diagnostic_nepornit', '_fara_dvbapi_date',
):
	_CITIRI_LOCALE[_nume_citire] = globals()[_nume_citire]
	globals()[_nume_citire] = _separa_citirea(_nume_citire, globals()[_nume_citire])
del _nume_citire
