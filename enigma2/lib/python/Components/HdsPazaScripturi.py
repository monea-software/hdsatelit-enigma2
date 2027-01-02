# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Boot scripts of access modules installed from packages put themselves back when someone else deletes them (0.7.7). Only
in the HDSatelit image.

Why: some module packages from other authors delete with a broad pattern, including other modules' scripts (e.g., `rm
-rf /etc/init.d/softcam.oscam*` in an OSCam package's post-removal script). After removing such a package, modules from our
feed remained installed (opkg knows them, their programs are in place), but without a script: they no longer appeared in
Conditional Access and did not start at receiver boot, and the user did not know why.

How: for each package installed from the access modules category (HdsPachete.categorie_din_nume), the <type>.<x> scripts in /etc/init.d
written in its file list (<info_dir>/<package>.list) are copied to COPIES as long as they exist (and again when changed, during an
update). When such a script is missing, even though the package is still installed and keeps it in the list, it is replaced from the
copy, with the same content, executable. Nothing is installed or downloaded; the choice link is not touched (with the script
back, the previous choice works again). As long as opkg is working (its lock is held, visible in /proc/locks), nothing is replaced:
an update can remove and add files. Copies of removed packages are deleted.

If the original script was lost before the first backup, try the installed external NCam or OSCam executable first.
Only unresolved paths declared by installed packages go into LIPSA_FARA_COPIE. The existing background feed repair
attempts a reinstall once per boot, when opkg is idle and the receiver has a default route.
by the user. Called from HdsModuleAcces (before the shown list and after interface boot). Also works on PC (tests: `sistem` with
a test root). Do not discard."""
import os
import posixpath
import re
import stat
import threading
import uuid

try:
	from Components.HdsInterfeteCam import CATEGORIE_ACCES, DOSAR_SCRIPTURI, SCRIPT_MAXIM, Sistem, e_script_modul, feluri, \
		_CALE_ABSOLUTA, _DATE_ACCES, _desface, variabile_script, fel_script_standard, SUFIX_GOL
	from Components.HdsPachete import categorie_din_nume, citeste_configurarea, nume_valid, strofe_din_text
except ImportError:  # PC tests: module loaded from the Components folder
	from HdsInterfeteCam import CATEGORIE_ACCES, DOSAR_SCRIPTURI, SCRIPT_MAXIM, Sistem, e_script_modul, feluri, \
		_CALE_ABSOLUTA, _DATE_ACCES, _desface, variabile_script, fel_script_standard, SUFIX_GOL
	from HdsPachete import categorie_din_nume, citeste_configurarea, nume_valid, strofe_din_text

COPII = '/var/lib/hds-scripturi-module'
LACAT_OPKG = '/run/opkg.lock'
LACATE = '/proc/locks'
LISTA_MAXIM = 1024 * 1024
STARE_MAXIM = 8 * 1024 * 1024
_lacat = threading.RLock()
_memorie = {'cheie': None, 'pachete': {}}    # opkg state read last time: (mtime, size) -> {package: [script path]} scripts
# held by an installed package that are missing without us having a copy (deleted before the first copy); at each synchronization
LIPSA_FARA_COPIE = set()
_lipsa_plan = {'radacina': None, 'lipsa': None, 'pachete': (), 'semne': {}}
INCERCARE = '/tmp/.hds-scripturi-reinstalare'   # tmpfs: a single reinstallation on receiver boot
RUTE = '/proc/net/route'
TERMEN_UPDATE_S = 300
TERMEN_INSTALARE_S = 600
_reinstalare = {'lucrare': None}
_NUME_SCRIPT = re.compile(r'^[A-Za-z][A-Za-z0-9_-]{0,31}\.[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$')


def _semn(cale):
	try:
		s = os.lstat(cale)
	except FileNotFoundError:
		return None
	rez = [s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns]
	if stat.S_ISLNK(s.st_mode):
		try:
			t = os.stat(cale)
			tinta = [t.st_dev, t.st_ino, t.st_mode, t.st_size, t.st_mtime_ns, t.st_ctime_ns]
		except FileNotFoundError:
			tinta = None
		rez.extend([os.path.realpath(cale), tinta])
	return rez


class Fotografie(Sistem):
	"""Read-only. Remembers directories too, including appearances after scanning."""
	def __init__(self, sistem):
		super().__init__(sistem.radacina)
		self.sistem = sistem
		self.semne = {}
		self.urmarite = set()

	def cale(self, p):
		c = self.sistem.cale(p)
		self.semne.setdefault(p, _semn(c))
		self.urmarite.add(p)
		return c

	def citeste(self, p, maxim=STARE_MAXIM):
		self.cale(p)
		return self.sistem.citeste(p, maxim)

	def listeaza(self, p):
		self.cale(p)
		return self.sistem.listeaza(p)

	def legatura(self, p):
		self.cale(p)
		return self.sistem.legatura(p)

	def executabil(self, p):
		self.cale(p)
		return self.sistem.executabil(p)

	def configurare(self):
		for p in ('/etc/opkg.conf', '/etc/opkg', '/etc/opkg/opkg.conf'):
			self.cale(p)
		try:
			for n in self.listeaza('/etc/opkg'):
				if n.endswith('.conf'):
					self.cale('/etc/opkg/' + n)
		except OSError:
			pass
		return citeste_configurarea(self.radacina)

	def incheie(self, fel, generatie, operatii, lipsa=()):
		if any(_semn(self.sistem.cale(p)) != s for p, s in self.semne.items()):
			raise ValueError('Stare schimbata in timpul scanarii')
		return dict(versiune=1, identitate=uuid.uuid4().hex, generatie=generatie,
			radacina=self.radacina, fel=fel, semne=self.semne, operatii=operatii,
			lipsa=sorted(lipsa), pid=os.getpid())


def _operatie(s, fel, cale, date=None, surse=(), fapte=(), **kw):
	# Missing parents are tracked: their appearance invalidates the plan.
	dependente = list(surse)
	for p in (cale,) + tuple(surse):
		s.cale(p)
		q = posixpath.dirname(p)
		while q and q != '/':
			s.cale(q)
			if q not in dependente:
				dependente.append(q)
			q = posixpath.dirname(q)
	return dict(fel=fel, cale=cale, date=date, surse=dependente, fapte=list(fapte), **kw)


def pregateste_plan(sistem=None, generatie=0, separat=None):
	"""On worker: real reads are sent to the existing data process.

	Systems injected by tests keep their local contract. No function or
	instance is sent to the child; only the root and generation.
	"""
	sistem = sistem or Sistem()
	if separat is None:
		separat = os.name == 'posix' and sistem.radacina in ('/', '')
	if separat:
		from Tools.HdsProcesLent import ruleaza
		return ruleaza('Components.HdsPazaScripturi',
			dict(radacina=sistem.radacina, generatie=generatie))
	return _plan_local(sistem, generatie)


class AplicarePlan(object):
	"""A single finite step: a stat check or a file transaction.

	The owner provides the generation at EVERY step. The lock is not held between
	ticks. On refusal/error, already completed steps remain valid, and the current
	one reverts atomically; the next scan resumes only the remaining differences.
	"""
	def __init__(self, sistem, plan, fel, identitate, generatie, executa):
		if plan.get('versiune') != 1 or plan.get('fel') != fel or \
				plan.get('radacina') != sistem.radacina or plan.get('identitate') != identitate or \
				plan.get('generatie') != generatie:
			raise ValueError('Identitate de plan invalida')
		self.sistem, self.plan, self.executa = sistem, plan, executa
		self.semne = dict(plan['semne'])
		self.aliasuri = {}
		for p, s in self.semne.items():
			if s and len(s) > 6:
				self.aliasuri.setdefault(s[6], set()).add(p)
		self.verificari = iter(self.semne)
		self.operatii = iter(plan['operatii'])
		self.generatie = generatie
		self.facute = []
		self.gata = False
		self.reusit = False
		self._validat = False
		self._final = None
		# Directories detect appearances/disappearances, configuration and
		# status invalidate all actions, not just the following file.
		self.garzi = plan['garzi']

	def _verifica(self, p):
		if _semn(self.sistem.cale(p)) != self.semne[p]:
			raise ValueError('Plan invechit')

	def pas(self, generatie, *, asteapta=False):
		# GUI ticks must return immediately. Only the synchronous worker may
		# sleep on contention. A timeout consumes no step or validation.
		if not _lacat.acquire(timeout=0.020 if asteapta else 0):
			return True
		try:
			return self._pas(generatie)
		finally:
			_lacat.release()

	def _pas(self, generatie):
		if self.gata:
			return False
		try:
			if generatie != self.generatie:
				raise ValueError('Plan anulat')
			if not self._validat:
				try:
					self._verifica(next(self.verificari))
					return True
				except StopIteration:
					self._validat = True
					return True
			try:
				op = next(self.operatii)
			except StopIteration:
				if self._final is None:
					self._final = iter(self.semne)
				try:
					self._verifica(next(self._final))
					return True
				except StopIteration:
					pass
				for p in self.garzi:
					self._verifica(p)
				self.gata = True
				self.reusit = True
				return False
			for p in self.garzi:
				self._verifica(p)
			for p in [op['cale']] + op['surse']:
				self._verifica(p)
			if opkg_lucreaza(self.sistem):
				raise ValueError('opkg ocupat')
			rezultat = self.executa(self.sistem, op)
			# Only dependencies changed by this transaction. An external modification
			# from another source is not absorbed into the snapshot.
			modificate = [op['cale']] + op.get('schimbate', [])
			actualizate, tinte = set(), set()
			for p in modificate:
				q = p
				while q and q != '/':
					if q in self.semne:
						vechi = self.semne[q]
						if vechi and len(vechi) > 6:
							self.aliasuri[vechi[6]].discard(q)
						self.semne[q] = _semn(self.sistem.cale(q))
						nou = self.semne[q]
						if nou and len(nou) > 6:
							self.aliasuri.setdefault(nou[6], set()).add(q)
						actualizate.add(q)
						tinte.add(os.path.realpath(self.sistem.cale(q)))
					q = posixpath.dirname(q)
			for tinta in tinte:
				for p in self.aliasuri.get(tinta, ()):
					if p in actualizate:
						continue
					acum = _semn(self.sistem.cale(p))
					if not acum or acum[:7] != self.semne[p][:7]:
						raise ValueError('Legatura schimbata')
					self.semne[p] = acum
			if rezultat is not False:
				self.facute.extend(tuple(x) for x in op['fapte'])
			return True
		except Exception:
			self.gata = True
			raise


class PregatirePlanuri(object):
	"""Owner in parent: one read and a single last successor.

	The reader and clock are those of the interface. Callbacks remain here; the
	child receives exclusively the closed dictionary from pregateste_plan.
	"""
	def __init__(self, cititor, programeaza=None):
		self.cititor = cititor
		self.programeaza = programeaza
		self.ceas = None
		self.generatie = 0
		self.ocupat = False
		self.urmatoare = None
		self.aplicare = None
		self._cerere = None

	def in_curs(self):
		return self.ocupat

	def cere(self, sistem, dupa):
		self.generatie += 1
		self.urmatoare = (sistem, dupa, self.generatie)
		if not self.ocupat:
			self._incepe()

	def anuleaza(self):
		self.generatie += 1
		self.urmatoare = None
		# The pure read in progress is harvested through the existing mechanism. We do not
		# start another child in parallel with the one of the withdrawn request.

	def _incepe(self):
		if self.urmatoare is None:
			self.ocupat = False
			return
		self.ocupat = True
		self._cerere, self.urmatoare = self.urmatoare, None
		self.modul = 0
		self.fapte = []
		self._citeste()

	def _citeste(self):
		s, _, g = self._cerere
		if g != self.generatie:
			self._termina(ValueError('Pregatire inlocuita'))
			return
		if self.modul == 0:
			import sys
			m = sys.modules[__name__]
		else:
			try:
				from Components import HdsAdaptorModule as m
			except ImportError:
				import HdsAdaptorModule as m
		self.m = m
		def lucru():
			if m.__name__ == __name__:
				_recupereazaNcam(s)
			p = m.pregateste_plan(s, g)
			return m.aplica_plan(s, p, p['identitate'], g)
		try:
			if not self.cititor.porneste(lucru, self._gata_plan):
				raise RuntimeError('Cititor ocupat')
		except Exception as e:
			self._termina(e)

	def _gata_plan(self, aplicare, eroare):
		if eroare is not None:
			self._termina(eroare)
			return
		self.aplicare = aplicare
		try:
			self._agendeaza()
		except Exception as e:
			self._termina(e)

	def _agendeaza(self):
		if self.programeaza is not None:
			self.programeaza(self._tic)
			return
		if self.ceas is None:
			from enigma import eTimer
			self.ceas = eTimer()
			self.ceas.callback.append(self._tic)
		self.ceas.start(1, True)

	def _tic(self):
		try:
			if self.aplicare.pas(self.generatie):
				self._agendeaza()
				return
			if self.modul == 0:
				publica_plan(self.aplicare)
			self.fapte.extend(self.aplicare.facute)
			self.aplicare = None
			self.modul += 1
			if self.modul < 2:
				self._citeste()
			else:
				self._termina(None)
		except Exception as e:
			self._termina(e)

	def _termina(self, eroare):
		_, dupa, g = self._cerere
		self.aplicare = None
		self.ocupat = False
		try:
			if g == self.generatie:
				dupa(self.fapte, eroare)
		except Exception as e:
			_jurnal('callback pregatire: %r' % (e,))
		finally:
			if not self.ocupat:
				self._incepe()


def _drept_script(sistem, cale):
	"""DSC7 (RULE 0, 22.11.2026): module script without run permission receives it (chmod +x). Only functional checks
	remain: regular file (not link or directory), without run permission already set, not empty, opkg not working."""
	try:
		st = os.stat(cale, follow_symlinks=False)
		if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o111 or st.st_size == 0 or opkg_lucreaza(sistem):
			return False
		os.chmod(cale, stat.S_IMODE(st.st_mode) | 0o111)
		return True
	except (OSError, IOError):
		return False


def _drepturi_scripturi(sistem):
	"""Run permission for module scripts in /etc/init.d that lack it (other packages sometimes forget chmod) and,
	CAM0612A, for programs written in them (_program_rights)."""
	if opkg_lucreaza(sistem):
		return []
	try:
		dosar = sistem.cale(DOSAR_SCRIPTURI)
		feluri_ = feluri(sistem)
		facute = []
		for nume in sorted(os.listdir(dosar)):
			if not _NUME_SCRIPT.fullmatch(nume) or nume.lower().endswith(_DATE_ACCES):
				continue
			if e_script_modul(nume, feluri_):
				if _drept_script(sistem, os.path.join(dosar, nume)):
					facute.append(('drept de rulare', DOSAR_SCRIPTURI + '/' + nume))
				facute.extend(_drepturi_programe(sistem, DOSAR_SCRIPTURI + '/' + nume))
		for fel in feluri_:
			facute.extend(_drepturi_dosar(sistem, '/usr/' + fel + 's'))
		return facute
	except (OSError, IOError):
		return []


# CAM0612A (06.12.2026, forum 789 #6239, stora1976, Vu+ Duo 4K 0.8.0; JAKITAKI lines from 18.11, Satedu p190564): module
# packages from other authors sometimes put their PROGRAM without run permission (copied from /tmp in postinst, without
# chmod), and their boot script exits without starting anything; module managers of other images chmod 755 module
# programs before boot. Here, same as for scripts: a regular file (not link), not written by opkg right now, non-empty,
# without any run permission, which is a program (ELF header or "#!") and is written in a module script or sits in the
# type's program folder (/usr/<type>s), receives run permission (chmod +x). Configurations and keys (text without "#!")
# are never touched: they lack the program header.
_ANTET_PROGRAM = (b'\x7fELF', b'#!')
_PROGRAME_MAXIM = 64
_FARA_DREPT = ('/etc/', '/proc/', '/sys/', '/dev/')


def _e_program_fara_drept(cale):
	try:
		st = os.stat(cale, follow_symlinks=False)
		if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o111 or st.st_size < 4:
			return False
		with open(cale, 'rb') as fh:
			antet = fh.read(4)
		return antet.startswith(_ANTET_PROGRAM)
	except (OSError, IOError):
		return False


def _da_drept(sistem, p):
	c = sistem.cale(p)
	if not _e_program_fara_drept(c):
		return False
	try:
		os.chmod(c, stat.S_IMODE(os.stat(c, follow_symlinks=False).st_mode) | 0o111)
		return True
	except OSError:
		return False


def _drepturi_programe(sistem, script):
	"""[('run permission', path)] for programs without permission written in `script` (absolute paths, with simple variables
	expanded, as when reading the list)."""
	try:
		text = sistem.citeste(script, SCRIPT_MAXIM)
	except (OSError, IOError):
		return []
	facute, vazute = [], set()
	for m in _CALE_ABSOLUTA.finditer(_desface(text, variabile_script(text, posixpath.basename(script).split('.', 1)[-1]))):
		p = m.group(1).rstrip('/')
		if not p or p in vazute or p.startswith(_FARA_DREPT):
			continue
		vazute.add(p)
		if len(vazute) > _PROGRAME_MAXIM * 4:
			break
		if _da_drept(sistem, p):
			facute.append(('drept de rulare', p))
	return facute


def _drepturi_dosar(sistem, dosar):
	"""[('run permission', path)] for programs without permission from a type's program folder (/usr/<type>s)."""
	try:
		nume = sorted(os.listdir(sistem.cale(dosar)))[:_PROGRAME_MAXIM]
	except OSError:
		return []
	return [('drept de rulare', dosar + '/' + n) for n in nume if _da_drept(sistem, dosar + '/' + n)]


def _jurnal(text):
	print("[HdsPazaScripturi] %s" % text)


def _cheie_stare(sistem, fisier):
	try:
		st = os.stat(sistem.cale(fisier))
	except OSError:
		return None
	return (st.st_mtime, st.st_size)


def _program_local(sistem, pachet, randuri):
	"""External packages may install the program and script from a temporary payload."""
	if pachet not in ('enigma2-plugin-softcams-ncam', 'enigma2-plugin-softcams-oscam'):
		return None
	try:
		from Components.HdsPachete import lista_softcam_nostru
	except ImportError:
		from HdsPachete import lista_softcam_nostru
	if lista_softcam_nostru(randuri):
		return None
	nume = pachet.rsplit('-', 1)[1]
	cai = {r.split('\t', 1)[0].strip() for r in randuri}
	# A package with its own differently named launcher needs no second entry.
	if any(p.startswith(DOSAR_SCRIPTURI + '/softcam.') for p in cai) and DOSAR_SCRIPTURI + '/softcam.' + nume not in cai:
		return None
	posibile = ['/usr/softcams/' + nume, '/usr/bin/' + nume]
	declarate = [p for p in posibile if p in cai]
	temporar = any(p.startswith('/tmp/') and posixpath.basename(p) == nume for p in cai)
	if temporar:
		declarate.extend(p for p in posibile if p not in declarate)
	for p in declarate:
		st = _semn(sistem.cale(p))
		if st and stat.S_ISREG(st[2]) and st[3] and sistem.executabil(p):
			return p
	return None


def _script_local(s, program):
	"""Build a launcher for the original executable, without copying or starting it."""
	try:
		from Components import HdsModulPropriu as M
	except ImportError:
		import HdsModulPropriu as M
	if not M._bun(s.cale(program), M.masinaNoastra()):
		return None
	nume = posixpath.basename(program)
	baza = M.DOSAR_CONFIG
	dosare = (baza + '/' + nume, baza, '/etc/tuxbox/' + nume, '/var/tuxbox/config', '/usr/keys')
	# Record paths in the snapshot without reading configuration contents.
	config = next((d for d in dosare if os.path.isfile(s.cale(d + '/' + nume + '.conf'))), dosare[0])
	return (M.SCRIPT.replace('/usr/@FEL@s/$CAM', program).replace('@FEL@', 'softcam')
		.replace('@CAM@', nume).replace('@CONFDIR@', config).replace('@TITLU@', 'NCam' if nume == 'ncam' else 'OSCam'))


def scripturile_pachetelor(sistem, conf=None, memoreaza=True, locale=None):
	"""Map installed packages to their scripts. Only a fresh plan can infer an
	unlisted script from a local executable. Never cache that inference."""
	if locale is not None:
		memoreaza = False
	conf = conf or citeste_configurarea(sistem.radacina)
	cheie = (sistem.radacina, _cheie_stare(sistem, conf.status_file))
	if memoreaza and cheie[1] is not None and _memorie['cheie'] == cheie:
		return _memorie['pachete']
	feluri_ = feluri(sistem)
	rez = {}
	try:
		text = sistem.citeste(conf.status_file, STARE_MAXIM)
	except (OSError, IOError):
		text = ''
	for s in strofe_din_text(text):
		n = s.get('package', '')
		st = s.get('status', '').split()
		if not nume_valid(n) or 'installed' not in st or 'not-installed' in st or categorie_din_nume(n) != CATEGORIE_ACCES:
			continue
		try:
			randuri = sistem.citeste(posixpath.join(conf.info_dir, n + '.list'), LISTA_MAXIM).splitlines()
		except (OSError, IOError):
			continue
		for r in randuri:
			cale = r.split('\t', 1)[0].strip()
			if posixpath.dirname(cale) == DOSAR_SCRIPTURI and e_script_modul(posixpath.basename(cale), feluri_):
				rez.setdefault(n, []).append(cale)
		if locale is not None:
			program = _program_local(sistem, n, randuri)
			if program:
				cale = DOSAR_SCRIPTURI + '/softcam.' + posixpath.basename(program)
				scripturi = rez.setdefault(n, [])
				locale[n, cale] = (program, cale in scripturi)
				if cale not in scripturi:
					scripturi.append(cale)
	if memoreaza:
		_memorie.update(cheie=cheie, pachete=rez)
	return rez


def opkg_lucreaza(sistem):
	"""True when someone holds the opkg lock (LACAT_OPKG, searched by inode in LOCKS)."""
	try:
		ino = os.stat(sistem.cale(LACAT_OPKG)).st_ino
	except OSError:
		return False
	try:
		text = sistem.citeste(LACATE, 256 * 1024)
	except (OSError, IOError):
		return False
	for r in text.splitlines():
		parti = r.split()
		for p in parti:
			if p.count(':') == 2 and p.rsplit(':', 1)[1] == str(ino):
				return True
	return False


def _scrie(cale, date):
	dosar, nume = os.path.split(cale)
	if not os.path.isdir(dosar):
		os.makedirs(dosar)
	nou = os.path.join(dosar, '.%s.hds-%d' % (nume, os.getpid()))
	try:
		with open(nou, 'wb') as fh:
			fh.write(date)
		os.chmod(nou, 0o755)
		os.replace(nou, cale)
	except (OSError, IOError):
		try:
			os.remove(nou)
		except OSError:
			pass
		raise


def _citeste_octeti(cale):
	with open(cale, 'rb') as fh:
		return fh.read(SCRIPT_MAXIM + 1)


def _plan_local(sistem, generatie=0):
	s = Fotografie(sistem)
	conf = s.configurare()
	# Read fresh manifests even for in-place updates with unchanged timestamps.
	locale = {}
	pachete = scripturile_pachetelor(s, conf, locale=locale)
	s.cale(conf.info_dir)
	s.cale(COPII)
	operatii, pastrate, lipsa = [], set(), set()
	feluri_ = feluri(s)
	try:
		nume_scripturi = sorted(s.listeaza(DOSAR_SCRIPTURI))
	except OSError:
		nume_scripturi = []
	categorii = set()
	for n in nume_scripturi:
		if not _NUME_SCRIPT.fullmatch(n) or n.lower().endswith(_DATE_ACCES) or not e_script_modul(n, feluri_):
			continue
		p = DOSAR_SCRIPTURI + '/' + n
		st = _semn(s.cale(p))
		fel = fel_script_standard(n)
		if fel and fel not in categorii and st and stat.S_ISREG(st[2]) and st[3]:
			categorii.add(fel)
			link = DOSAR_SCRIPTURI + '/' + fel
			gol = link + '.' + SUFIX_GOL
			if fel + '.' + SUFIX_GOL not in nume_scripturi:
				operatii.append(_operatie(s, 'categorie', gol, surse=(p, link), schimbate=[link], categorie=fel))
		if st and stat.S_ISREG(st[2]) and not st[2] & 0o111 and st[3]:
			operatii.append(_operatie(s, 'drept', p, mod=stat.S_IMODE(st[2]),
				fapte=[('drept de rulare', p)]))
	for pachet in sorted(pachete):
		manifest = posixpath.join(conf.info_dir, pachet + '.list')
		for cale in pachete[pachet]:
			nume = posixpath.basename(cale)
			copie = posixpath.join(COPII, pachet, nume)
			pastrate.add((pachet, nume))
			real = s.cale(cale)
			st = _semn(real)
			sc = _semn(s.cale(copie))
			if st is not None:
				if not stat.S_ISREG(st[2]):
					continue
				if sc and (sc[3], sc[4]) == (st[3], st[4]):
					continue
				date = _citeste_octeti(real)
				if len(date) > SCRIPT_MAXIM:
					continue
				try:
					vechi = _citeste_octeti(s.cale(copie))
				except OSError:
					vechi = None
				fapte = [('copiat', cale)] if vechi != date else []
				operatii.append(_operatie(s, 'copie', copie, date.decode('latin1'),
					surse=(cale, manifest), fapte=fapte, scrie=vechi != date, ora=st[4]))
			elif not sc or not stat.S_ISREG(sc[2]):
				if (pachet, cale) in locale:
					program, declarat = locale[pachet, cale]
					text = _script_local(s, program)
					if text:
						operatii.append(_operatie(s, 'restaureaza', cale, text,
							surse=(program, manifest), fapte=[('refacut din programul local', cale)]))
						continue
					if not declarat:
						continue  # Never request a reinstall for an inferred path.
				lipsa.add(cale)
			else:
				date = _citeste_octeti(s.cale(copie))
				if len(date) <= SCRIPT_MAXIM:
					operatii.append(_operatie(s, 'restaureaza', cale, date.decode('latin1'),
						surse=(copie, manifest), fapte=[('pus la loc', cale)]))
	try:
		dosare = sorted(s.listeaza(COPII))
	except OSError:
		dosare = []
	for pachet in dosare:
		d = COPII + '/' + pachet
		manifest = posixpath.join(conf.info_dir, pachet + '.list')
		try:
			fisiere = sorted(s.listeaza(d))
		except OSError:
			continue
		for n in fisiere:
			if (pachet, n) not in pastrate and not n.startswith('.'):
				operatii.append(_operatie(s, 'sterge', d + '/' + n,
					surse=(manifest,), fapte=[('copie stearsa', pachet + '/' + n)]))
		operatii.append(_operatie(s, 'dosar', d, surse=(manifest,)))
	plan = s.incheie('paza', generatie, operatii, lipsa)
	plan['pachete_lipsa'] = sorted(p for p, cai in pachete.items() if any(c in lipsa for c in cai))
	plan['garzi'] = [p for p in s.semne if p.startswith('/etc/opkg') or
		p in (conf.status_file, conf.info_dir, DOSAR_SCRIPTURI, COPII)]
	return plan


def _executa_plan(sistem, op):
	c = sistem.cale(op['cale'])
	fel = op['fel']
	if fel == 'categorie':
		# Use the same exclusive creation as the synchronous menu preparation.
		try:
			from Components.HdsModuleAcces import _reface_scriptul_gol
		except ImportError:
			from HdsModuleAcces import _reface_scriptul_gol
		_reface_scriptul_gol(sistem, op['categorie'])
	elif fel == 'drept':
		rezultat = _drept_script(sistem, c)
		if rezultat is False and os.name == 'posix' and not os.lstat(c).st_mode & 0o111:
			raise OSError('Dreptul de rulare nu a fost aplicat')
		return rezultat
	elif fel in ('copie', 'restaureaza'):
		if fel == 'restaureaza' or op['scrie']:
			_scrie(c, op['date'].encode('latin1'))
		if fel == 'copie':
			try:
				os.utime(c, ns=(op['ora'], op['ora']))
			except OSError:
				pass  # as in the initial contract: copy date is just optimization
	elif fel == 'sterge':
		os.remove(c)
	elif fel == 'dosar':
		try:
			os.rmdir(c)
		except OSError:
			pass  # non-empty folder remains, including hidden files
	else:
		raise ValueError('Operatie de paza necunoscuta')


def aplica_plan(sistem, plan, identitate, generatie):
	return AplicarePlan(sistem, plan, 'paza', identitate, generatie, _executa_plan)


def publica_plan(aplicare):
	if not aplicare.reusit:
		raise ValueError('Plan neincheiat')
	lipsa = set(aplicare.plan['lipsa'])
	for p in sorted(lipsa - LIPSA_FARA_COPIE):
		aplicare.facute.append(('lipsa fara copie', p))
	LIPSA_FARA_COPIE.clear()
	LIPSA_FARA_COPIE.update(lipsa)
	_lipsa_plan.update(radacina=aplicare.sistem.radacina, lipsa=lipsa,
		pachete=aplicare.plan['pachete_lipsa'],
		semne={p: s for p, s in aplicare.semne.items() if
			(p in aplicare.garzi and p not in (DOSAR_SCRIPTURI, COPII)) or
			p.endswith('.list') or p in lipsa or (s is None and p.startswith(COPII + '/'))})


def _recupereazaNcam(sistem):
	"""Avoid loading the installer unless the archive or the legacy adapter is present."""
	try:
		cale = sistem.cale('/tmp/enigma2-plugin-softcams-ncam_V15.8-r0_all.ipk')
		script = sistem.cale('/etc/init.d/softcam.ncam')
		if os.path.lexists(script):
			# Cheap size filter only. The installer checks both file digests under the opkg lock.
			if os.lstat(script).st_size != 1040:
				return
			cale = None
		elif not os.path.isfile(cale) or os.path.islink(cale):
			return
		try:
			from Components import HdsExtensiiLucru
		except ImportError:
			import HdsExtensiiLucru
		HdsExtensiiLucru.recupereazaNcam(sistem.radacina, cale)
	except Exception as e:
		_jurnal('NCam IPK: %s' % type(e).__name__)


def _sincronizeaza(sistem):
	_recupereazaNcam(sistem)
	plan = pregateste_plan(sistem)
	a = aplica_plan(sistem, plan, plan['identitate'], plan['generatie'])
	while a.pas(plan['generatie']):
		pass
	publica_plan(a)
	return a.facute


def pachete_de_reinstalat(sistem):
	"""[package] installed whose <type>.<x> script is in LIPSA_FARA_COPIE (after the last sync)"""
	if _lipsa_plan['radacina'] == sistem.radacina and _lipsa_plan['lipsa'] == LIPSA_FARA_COPIE:
		if any(_semn(sistem.cale(p)) != s for p, s in _lipsa_plan['semne'].items()):
			return []  # the owner asks for a new scan, does not reinstall an old plan
		return list(_lipsa_plan['pachete'])
	pachete = scripturile_pachetelor(sistem)
	return sorted(p for p, cai in pachete.items() if any(c in LIPSA_FARA_COPIE for c in cai))


def are_retea(sistem):
	"""True when the receiver has a default route (destination 00000000 in ROUTES)"""
	try:
		text = sistem.citeste(RUTE, 64 * 1024)
	except (OSError, IOError):
		return False
	for r in text.splitlines()[1:]:
		parti = r.split()
		if len(parti) > 3 and parti[1] == '00000000':
			try:
				if int(parti[3], 16) & 1:
					return True
			except ValueError:
				continue
	return False


def reinstaleaza(rad, pachete, ruleaza=None, al_nostru=None, opkg=None):
	"""On worker thread: opkg update, then `install --force-reinstall` on each package from our feed. [(package, result)];
	result: 'done', 'foreign' (not from our feed), 'no opkg' or 'code <n>: <last lines>'."""
	try:
		from Components import HdsModulNepornit as N
		from Components import HdsReinstalare as R
	except ImportError:  # probes on PC
		import HdsModulNepornit as N
		import HdsReinstalare as R
	ruleaza = ruleaza or N._ruleaza
	al_nostru = al_nostru or N._al_nostru
	comanda = R._opkg(rad, opkg)
	if comanda is None:
		return [(p, 'fara opkg') for p in pachete]
	cod, iesire = ruleaza(comanda + _argumenteUpdate(rad), TERMEN_UPDATE_S)
	if cod != 0:
		_jurnal("opkg update: cod %s (%s)" % (cod, N._scurt(iesire)))
	rez = []
	for p in pachete:
		if not al_nostru(p):
			rez.append((p, 'strain'))
			continue
		cod, iesire = ruleaza(comanda + ['install', '--force-reinstall', p], TERMEN_INSTALARE_S)
		rez.append((p, 'gata' if cod == 0 else 'cod %s: %s' % (cod, N._scurt(iesire))))
	return rez


def _dupa_reinstalare(rezultat, eroare, sistem=None, dupa=None):
	"""On enigma2 thread: lines in log, script copies put back, then HdsModuleAccess starts the chosen module that is not running
	(excluding the one stopped by the user)."""
	_reinstalare['lucrare'] = None
	if eroare:
		_jurnal("reinstalarea: %s" % eroare)
	for p, r in rezultat or []:
		_jurnal("reinstalarea %s: %s" % (p, r))
	sincronizeaza(sistem)
	try:
		if dupa is None:
			try:
				from Components import HdsModuleAcces as H
			except ImportError:
				import HdsModuleAcces as H
			H.uita_esecurile()     # CAM0612A: the pause after a failure does not keep the module repaired now
			dupa = H.dupa_pornirea_interfetei
		dupa()
	except Exception as e:
		_jurnal("dupa reinstalare: %r" % (e,))


def porneste_reinstalarea(sistem, lucrare=None, ruleaza=None, al_nostru=None, opkg=None, dupa=None):
	"""Automatic reinstallation of packages with deleted scripts without backup (see above). Returns packages sent for reinstallation,
	or [] when not applicable now (nothing missing, attempt on this boot already done, one in progress, opkg working, no network).
	`lucrare(functie, la_sfarsit)` (HdsImportSurse.Lucrare), `ruleaza`, `al_nostru`, `opkg` and `dupa` are passed to probes. Do not
	discard."""
	try:
		if _reinstalare['lucrare'] is not None or sistem.exista(INCERCARE):
			return []
		pachete = pachete_de_reinstalat(sistem)
		if not pachete or opkg_lucreaza(sistem) or not are_retea(sistem):
			return []
		with open(sistem.cale(INCERCARE), 'w') as fh:
			fh.write(' '.join(pachete) + '\n')
		_jurnal("scripturi sterse fara copie (%s): reinstalez din feedul HD Satelit %s" % (
			', '.join(sorted(LIPSA_FARA_COPIE)), ', '.join(pachete)))
		if lucrare is None:
			from Components.HdsImportSurse import Lucrare as lucrare
		rad = sistem.radacina
		_reinstalare['lucrare'] = True    # busy before thread: work that finishes on the spot releases itself
		obiect = lucrare(lambda: reinstaleaza(rad, pachete, ruleaza, al_nostru, opkg),
			lambda r, e: _dupa_reinstalare(r, e, sistem, dupa))
		if _reinstalare['lucrare'] is True:
			_reinstalare['lucrare'] = obiect   # kept alive until the end (the work eTimer)
		return pachete
	except Exception as e:
		_reinstalare['lucrare'] = None
		_jurnal("porneste_reinstalarea: %r" % (e,))
		return []


def _automat(sistem):
	"""automatic reinstallation works only on the receiver (root /) and from the enigma2 thread (work eTimer)"""
	return sistem.radacina in ('/', '') and threading.current_thread() is threading.main_thread()


def reinstaleaza_daca_lipsesc(sistem):
	"""On the enigma2 thread, after a sync done on another thread (PSC6, HdsModuleAcces.pregateste_la_schimbare): automatic
	reinstallation of deleted scripts without a copy, with the same conditions as at the end of sync. Do not discard."""
	try:
		if LIPSA_FARA_COPIE and _automat(sistem):
			porneste_reinstalarea(sistem)
	except Exception as e:
		_jurnal("reinstalarea: %r" % (e,))


def sincronizeaza(sistem=None, reinstalare=True):
	"""Copies installed module scripts and replaces the deleted ones (see above). [(action, path)]: ('copied', ...), ('replaced',
	...), ('copy deleted', <package>/<name>), ('missing without copy', ...) (once, when it appears). `reinstalare`=False: without
	automatic reinstallation at the end (sync runs on another thread; reinstaleaza_daca_lipsesc comes later on the enigma2
	thread). Do not discard."""
	sistem = sistem or Sistem()
	try:
		with _lacat:
			facute = _sincronizeaza(sistem)
	except Exception as e:
		_jurnal("sincronizarea: %r" % (e,))
		return []
	for fapta, cale in facute:
		if fapta != 'copiat':
			_jurnal("%s %s" % (fapta, cale))
	if reinstalare:
		reinstaleaza_daca_lipsesc(sistem)
	return facute


def _argumenteUpdate(rad="/"):
	"""OPK1 (0.8.0): ['update'], or ['-f', <conf>, 'update'] when a dead foreign source is skipped (HdsSurseOpkg)"""
	try:
		try:
			from Components import HdsSurseOpkg
		except ImportError:
			import HdsSurseOpkg
		return HdsSurseOpkg.argumente_update(rad)
	except Exception as e:
		print("[HdsSurseOpkg] %r" % (e,))
		return ["update"]


def _serveste_plan():
	# Closed entry of the HdsProcesLent mechanism, no effects, no exec.
	import json
	import sys
	os.setpriority(os.PRIO_PROCESS, 0, 19)
	q = json.loads(sys.stdin.buffer.read(32769))
	if set(q) != {'radacina', 'generatie'} or type(q['radacina']) is not str or type(q['generatie']) is not int:
		raise ValueError('Cerere de plan invalida')
	p = _plan_local(Sistem(q['radacina']), q['generatie'])
	p['nice'] = os.getpriority(os.PRIO_PROCESS, 0)
	sys.stdout.write(json.dumps(p, ensure_ascii=True))


if __name__ == '__main__':
	import sys
	if sys.argv[1:] != ['--hds-proces'] or os.name != 'posix':
		raise SystemExit(2)
	_serveste_plan()
