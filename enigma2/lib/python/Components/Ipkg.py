# Modificat de moneasoftware.com si hdsatelit.com, 2026
import codecs
import os
import re
import threading
import time

from enigma import eConsoleAppContainer

# HDSatelit: opkg is always started with a list of arguments (execvp), never through /bin/sh.
# Before, the command was one string ("opkg install " + name) run by /bin/sh -c, and the names came from opkg
# output, package lists and .xml files of packages: a name like "x; rm -rf /" was a shell command.
# Now every package is checked before it becomes an argument: a package name must match the opkg pattern
# (lower case letters, digits, + - ., never a leading '-'), a package file must be an existing .ipk with an
# absolute path inside the places packages are installed from. Anything else is refused with EVENT_ERROR.

# \Z, not $: $ also matches before a trailing newline
_PACKAGE_NAME = re.compile(r'^[a-z0-9][a-z0-9+.\-]{0,120}\Z')
# where a package file may be installed from: removable and network storage, /tmp (downloads), the defaults of
# the image (DreamInfoHandler)
# HDSatelit 0.6.20: the real path is checked, and the system mounts sticks and disks in /run/media/<label>-<device>
# (/media/hdd and /hdd lead there, Components/Harddisk.py) while /tmp leads to /var/volatile/tmp
PACKAGE_FILE_ROOTS = ('/media/', '/hdd/', '/mnt/', '/autofs/', '/tmp/', '/run/media/', '/var/volatile/tmp/',
	'/usr/share/enigma2/')
_COMMANDS = ('update', 'upgrade', 'install', 'remove', 'list', 'list_installed', 'list-installed', 'list-upgradable')
# HDSatelit 0.6.8: --download-only, packages from foreign sources are downloaded and read before they are installed
# (Components/HdsExtensiiLucru.py, packages made only for Python 2)
# --force-overwrite and --force-reinstall: only for skins (enigma2-plugin-skins-*), as in OE-Alliance (HdsExtensiiLucru.optiuniTema)
_OPTIONS = ('--autoremove', '--noaction', '--force-depends', '--download-only', '--force-overwrite', '--force-reinstall',
	'--force-downgrade', '--dest=hdsstick')
# HDSatelit 0.7.5: the packages of the image skin (HDSatelit) are never removed from the image (the skin list and the
# web page /skin cannot delete it, and the receiver falls back to it when the skin on screen is deleted)
PROTECTED_REMOVE = frozenset(('hdsatelit-skin', 'enigma2', 'enigma2-hdsatelit',
	'enigma2-plugin-extensions-pictureplayer', 'enigma2-plugin-systemplugins-hotplug',
	'enigma2-plugin-systemplugins-videomode', 'enigma2-plugin-systemplugins-skinselector',
	'enigma2-plugin-extensions-hdswebcontrol', 'enigma2-plugin-extensions-hdsatelit-comun'))
_PROGRAMS = ('/usr/bin/opkg', '/bin/opkg', '/usr/sbin/opkg', '/usr/local/bin/opkg')


def opkgProgram():
	"""the full path of opkg, or None when the receiver has none"""
	for program in _PROGRAMS:
		if os.path.isfile(program) and os.access(program, os.X_OK):
			return program
	return None


def isPackageName(name):
	return isinstance(name, str) and _PACKAGE_NAME.match(name) is not None


def packageFile(path, roots = PACKAGE_FILE_ROOTS):
	"""the real path of an .ipk file that may be installed, else None"""
	if not isinstance(path, str) or not path.startswith('/') or not path.lower().endswith('.ipk'):
		return None
	if any(ord(c) < 32 or c == '\x7f' for c in path):
		return None
	try:
		# a file name that is not UTF-8 (a FAT stick mounted without utf8) holds surrogates: it cannot become an
		# argument (the conversion to a C string fails half way through starting opkg)
		path.encode('utf-8')
	except UnicodeEncodeError:
		return None
	real = os.path.realpath(path)
	if not real.lower().endswith('.ipk') or not os.path.isfile(real):
		return None
	if roots and not any(real.startswith(root) for root in roots):
		return None
	return real


def packageArgument(package, roots = PACKAGE_FILE_ROOTS):
	"""a package name or the real path of a package file, as one argument for opkg; None when refused"""
	if isPackageName(package):
		return package
	return packageFile(package, roots)


def opkgArguments(command, packages = (), options = (), roots = PACKAGE_FILE_ROOTS):
	"""the arguments for opkg (without the program), or None when the command, an option or a package is refused"""
	if command not in _COMMANDS:
		return None
	if isinstance(packages, str):
		packages = (packages,)
	try:
		packages = tuple(packages)
	except TypeError:
		return None
	if command == 'remove':
		try:
			from Components.HdsLimbiFeed import protejat
		except ImportError:
			from HdsLimbiFeed import protejat
		if any(protejat(p) for p in packages):
			return None
		# REV0212C (Actualizarea 5): --autoremove ramane la stergerea extensiilor. Limba aleasa, engleza si romana nu pot
		# pleca drept dependinte: _pastreazaComune (HdsPachete.pastreaza_instalate) le face instalate de utilizator inainte,
		# ca pe playerele comune; cand nu poate, --autoremove iese din comanda. Inainte iesea pe orice receptor, fiindca
		# marcajul /etc/hds-limbi-feed e pus pe toate modelele. Stergerea unui catalog ramane fara --autoremove.
		if any(isinstance(p, str) and p.startswith('enigma2-hdsatelit-po-') for p in packages):
			options = tuple(o for o in options if o != '--autoremove')
			# LRS0912A: enigma2-hdsatelit (modelele cu memorie mica) si po-toate declara Depends pe cataloagele ro si en: fara
			# --force-depends opkg refuza stergerea (si pachetul principal le-ar aduce inapoi la fiecare actualizare, pana
			# ce reteta nu le mai cere). Limba meniului ramane refuzata mai sus, dinaintea comenzii.
			if '--force-depends' not in options:
				options += ('--force-depends',)
	arguments = [command]
	for option in options:
		if option not in _OPTIONS and not (isinstance(option, str) and option.startswith('--add-ignore-recommends=') and isPackageName(option.partition('=')[2])):
			return None
		arguments.append(option)
	for package in packages:
		if command == 'remove' and package in PROTECTED_REMOVE:
			print("[Ipkg] package of the image refused for remove: %r" % (package,))
			return None
		argument = packageArgument(package, roots)
		if argument is None:
			print("[Ipkg] package refused: %r" % (package,))
			return None
		arguments.append(argument)
	if command in ('install', 'remove') and len(arguments) == 1 + len(options):
		return None
	return arguments


def splitPackages(package):
	"""args['package'] of the callers: one package file (the path may hold spaces) or names separated by spaces"""
	if isinstance(package, (list, tuple)):
		return list(package)
	package = package or ''
	if package.startswith('/') and packageFile(package) is not None:
		return [package]
	return package.split()


def _pycInainte(arguments):
	"""HDSatelit 0.7.5: before an opkg remove, the .py files of the packages (Components/HdsPycRamase.py)"""
	try:
		from Components import HdsPycRamase
		return HdsPycRamase.instantaneu(arguments)
	except Exception as e:
		print("[Ipkg] HdsPycRamase:", e)
		return None


def _pastreazaComune(arguments):
	"""VOD0112A (asistenta AS346, 01.12.2026): before an opkg remove --autoremove, the players and libraries shared by several
	plugins (ServiceApp, exteplayer3, gstplayer...) and the packages built into the image become user-installed
	(Components/HdsPachete.pastreaza_instalate), so --autoremove no longer takes them with the plugin that brought them. When
	that cannot be done (another opkg holds the lock, the status file cannot be written), --autoremove leaves the command:
	`arguments` is changed in place, it is the list that runs."""
	if not isinstance(arguments, list) or '--autoremove' not in arguments:
		return
	try:
		rez = _pachete().pastreaza_instalate()
	except Exception as e:
		print("[Ipkg] pastreaza_instalate:", type(e).__name__)
		rez = None
	if rez is None:
		while '--autoremove' in arguments:
			arguments.remove('--autoremove')
		print("[Ipkg] --autoremove left out: the shared players and the image packages could not be kept")


def _pycDupa(stare):
	"""after opkg: the .pyc written at runtime and the empty directories of the removed packages are deleted"""
	try:
		from Components import HdsPycRamase
		HdsPycRamase.curata(stare)
	except Exception as e:
		print("[Ipkg] HdsPycRamase:", e)


def _golesteCacheOpkg(arguments):
	"""0.7.9 (BLD8, 23.11.2026): Components/HdsCuratenie.golesteCacheOpkgDupa (pachetele descarcate de opkg stau in RAM)"""
	try:
		from Components import HdsCuratenie
	except ImportError:
		try:
			import HdsCuratenie
		except ImportError:
			return
	HdsCuratenie.golesteCacheOpkgDupa(arguments)


def _surse():
	"""Components/HdsSurseOpkg.py (OPK1): dead foreign sources skipped at update, waiting for the opkg lock"""
	try:
		from Components import HdsSurseOpkg
	except ImportError:
		import HdsSurseOpkg
	return HdsSurseOpkg


# OPK1 (0.8.0): commands that take /run/opkg.lock; they wait for another opkg instead of failing with "Could not lock"
_LOCKING = ('update', 'upgrade', 'install', 'remove')
# tests replace it: function() -> object with callback (list), start(ms, single_shot), stop()
TIMER_FACTORY = None


def _timer():
	if TIMER_FACTORY is not None:
		return TIMER_FACTORY()
	from enigma import eTimer
	return eTimer()


def _reap(pid):
	"""waitpid for a child just killed with SIGKILL, at most ~0.2 s (a child stuck in the kernel is left alone)"""
	if pid is None or pid <= 0:
		return
	for _i in range(20):
		try:
			if os.waitpid(pid, os.WNOHANG)[0]:
				return
		except OSError:
			return
		time.sleep(0.01)


def _pachete():
	"""The package reader, also when this module is loaded alone by PC tools."""
	try:
		from Components import HdsPachete
	except ImportError:
		import HdsPachete
	return HdsPachete


def _revalideazaStergerea(arguments):
	"""LMB1: o stergere se verifica din nou chiar inaintea lui opkg (limba aleasa, engleza si romana raman). UNI0212B: cand
	verificarea nu scoate nimic, comanda ramane exact in ordinea data (VOD0112A: pachetul, apoi --autoremove); altfel
	se ia forma refacuta de opkgArguments (fara --autoremove la stergerea unui catalog), sau None la refuz."""
	pachete = [p for p in arguments[1:] if not p.startswith('--')]
	optiuni = [p for p in arguments[1:] if p.startswith('--')]
	valid = opkgArguments('remove', pachete, optiuni)
	if valid is not None and sorted(valid) == sorted(arguments):
		return list(arguments)
	return valid


class IpkgComponent:
	EVENT_INSTALL = 0
	EVENT_DOWNLOAD = 1
	EVENT_INFLATING = 2
	EVENT_CONFIGURING = 3
	EVENT_REMOVE = 4
	EVENT_UPGRADE = 5
	EVENT_LISTITEM = 9
	EVENT_DONE = 10
	EVENT_ERROR = 11
	EVENT_MODIFIED = 12
	EVENT_LINE = 13		# HDSatelit: every line opkg writes (stdout and stderr), for a log

	CMD_INSTALL = 0
	CMD_LIST = 1
	CMD_REMOVE = 2
	CMD_UPDATE = 3
	CMD_UPGRADE = 4

	def __init__(self, ipkg = 'opkg'):
		# the old parameter named the program; only opkg is run, from its full path
		self.ipkg = ipkg
		self.cmd = eConsoleAppContainer()
		self.cache = None
		self.callbackList = []
		self.retval = None
		self.fetchedList = []
		# the output of opkg comes as bytes; decoded as it comes (a character cut between two reads waits for its end)
		self._decoder = None
		# HDSatelit 0.7.5: what opkg remove leaves behind (.pyc, __pycache__) is cleaned at the end, before EVENT_DONE
		self._pycRamase = None
		self._componenteTema = None
		self._inventarToken = 0
		self._inventar = None
		self._inventarCeas = None
		self._pregatesteInventar = True
		self._functieFinalFundal = None
		self._finalFundal = None
		# OPK1: probing the sources ('proba') or waiting for the opkg lock ('zavor') before opkg starts
		self._asteptare = None
		self._lockRetries = 0
		self._lockCaught = False
		self._argumenteCmd = None
		self._networkRetries = 0
		self._networkFailure = False
		self._prefixCmd = []
		self._program = None
		self.setCurrentCommand()

	def setCurrentCommand(self, command = None):
		self.currentCommand = command

	def runCmd(self, arguments):
		"""arguments: the list from opkgArguments(); a string is not accepted any more (it went through the shell)"""
		self._anuleazaInventar()
		self._cancelWait()
		getattr(_pachete(), 'invalideaza_pentru_opkg', _pachete().invalideaza_strofe)()
		self.retval = None
		self.cache = None
		self._lockRetries = 0
		self._lockCaught = False
		self._networkRetries = 0
		self._networkFailure = False
		program = opkgProgram()
		if isinstance(arguments, (list, tuple)) and arguments and arguments[0] == 'remove':
			# Revalidare dupa confirmare si asteptarea altei operatii: limba poate fi schimbata din web.
			arguments = _revalideazaStergerea(arguments)
		if not isinstance(arguments, (list, tuple)) or not arguments or program is None:
			print("[Ipkg] not run:", arguments, "(opkg missing)" if program is None else "(refused)")
			token = self._inventarToken
			self.callCallbacks(self.EVENT_ERROR, None)
			if token == self._inventarToken:
				self.retval = -1
				self.callCallbacks(self.EVENT_DONE, -1)
			return
		# OPK1: an update with foreign sources probes them first (on a thread); a locking command waits for another
		# opkg. Otherwise (our sources only, lock free) opkg starts right here, as before.
		try:
			S = _surse()
			if arguments[0] == 'update' and S.de_probat():
				self._startProbe(program, list(arguments))
				return
			if arguments[0] in _LOCKING and S.zavor_ocupat():
				self._startWait(program, list(arguments), [])
				return
		except Exception as e:
			print("[Ipkg] HdsSurseOpkg:", e)
		self._execute(program, arguments, [])

	def _execute(self, program, arguments, prefix):
		if arguments[0] == 'remove' or (arguments[0] in ('install', 'upgrade') and
			os.path.isdir('/usr/lib/enigma2/python/Components')):
			# Lista fisierelor trebuie citita inainte de stergere, dar nu pe UI.
			self._startPyc(program, list(arguments), list(prefix))
			return
		self._executePregatit(program, arguments, prefix)

	def _startPyc(self, program, arguments, prefix):
		rezultat = {'gata': False}
		ceas = _timer()
		ceas.callback.append(self._waitTick)
		stare = {'etapa': 'pyc', 'program': program, 'argumente': arguments, 'prefix': prefix,
			'ceas': ceas, 'fir': None, 'rezultat': rezultat, 'inceput': time.time(), 'anuntat': False}
		self._asteptare = stare
		def citeste():
			try:
				_pastreazaComune(arguments)
				rezultat['pyc'] = _pycInainte(arguments)
				if not any(o in arguments for o in ('--noaction', '--download-only')) and self._componenteTema is None:
					from Components.HdsComponenteTema import salveaza, restaureaza
					rezultat['tema'] = salveaza()
					if self._asteptare is not stare:
						restaureaza(rezultat.pop('tema', None))
			except Exception as e:
				rezultat['eroare'] = type(e).__name__
			finally:
				rezultat['gata'] = True
		try:
			ceas.start(20, True)
			import _thread
			_thread.start_new_thread(citeste, ())
		except Exception:
			self._cancelWait()
			token = self._inventarToken
			self.callCallbacks(self.EVENT_ERROR, None)
			if token == self._inventarToken:
				self._termina(-1)

	def _executePregatit(self, program, arguments, prefix, pyc=None):
		"""starts opkg; `prefix` (['-f', file] from HdsSurseOpkg) goes only on the command line, never in the lists
		that describe the command (_argumenteCmd, the .pyc snapshot, the cache cleaning)"""
		if arguments[0] == 'remove':
			arguments = _revalideazaStergerea(arguments)
			if arguments is None:
				self.runCmd(None)
				return
		# Feed updates have ordered guards that may replace a list during EVENT_DONE.
		# Keep that path and read-only/download-only commands as before this repair.
		self._pregatesteInventar = arguments[0] in ('install', 'remove', 'upgrade') and not any(
			optiune in arguments for optiune in ('--download-only', '--noaction'))
		print("[Ipkg] executing", program, list(prefix) + list(arguments))
		self._lockCaught = False
		self._networkFailure = False
		self._program = program
		self._argumenteCmd = list(arguments)
		self._prefixCmd = list(prefix)
		self._pycRamase = pyc
		self._decoder = codecs.getincrementaldecoder('utf-8')('replace')
		self.cmd.appClosed.append(self.cmdFinished)
		self.cmd.dataAvail.append(self.cmdData)
		if self.cmd.execute(program, 'opkg', *(list(prefix) + list(arguments))):
			self.cmdFinished(-1)

	# ---------------------------------------------------------------- OPK1: probe and lock wait
	def _note(self, text):
		"""a line of the image (HdsSurseOpkg.PREFIX_NOTA) for the listeners; False when a listener started another
		command meanwhile"""
		token = self._inventarToken
		self.callCallbacks(self.EVENT_LINE, text)
		return token == self._inventarToken

	def _startProbe(self, program, arguments):
		rezultat = {}

		def probe():
			try:
				rezultat['p'] = _surse().pregateste_update()
			except Exception as e:
				print("[Ipkg] source probe:", e)
				rezultat['p'] = None
		fir = threading.Thread(target=probe, name='hds-opkg-probe')
		fir.daemon = True
		ceas = _timer()
		ceas.callback.append(self._waitTick)
		self._asteptare = {'etapa': 'proba', 'program': program, 'argumente': arguments, 'prefix': [],
			'ceas': ceas, 'fir': fir, 'rezultat': rezultat, 'inceput': time.time(), 'anuntat': False}
		fir.start()
		ceas.start(100, True)

	def _startWait(self, program, arguments, prefix):
		self._cancelWait()
		ceas = _timer()
		ceas.callback.append(self._waitTick)
		self._asteptare = {'etapa': 'zavor', 'program': program, 'argumente': arguments, 'prefix': prefix,
			'ceas': ceas, 'fir': None, 'rezultat': None, 'inceput': time.time(), 'anuntat': False}
		self._waitTick()

	def _waitTick(self):
		a = self._asteptare
		if a is None:
			return
		if a['etapa'] == 'pyc':
			if not a['rezultat']['gata']:
				a['ceas'].start(20, True)
				return
			self._cancelWait()
			if a['rezultat'].get('eroare'):
				print('[Ipkg] theme components could not be saved:', a['rezultat']['eroare'])
				self._termina(-1)
				return
			self._componenteTema = a['rezultat'].get('tema') or self._componenteTema
			self._executePregatit(a['program'], a['argumente'], a['prefix'], a['rezultat'].get('pyc'))
			return
		S = _surse()
		if a['etapa'] == 'retea':
			a['etapa'], a['inceput'] = 'zavor', time.time()
		if a['etapa'] == 'proba':
			if 'p' not in a['rezultat']:
				a['ceas'].start(100, True)
				return
			p = a['rezultat']['p']
			for text in (p.note if p is not None else []):
				if not self._note(text) or self._asteptare is not a:
					return
			a['etapa'], a['prefix'], a['inceput'] = 'zavor', list(p.prefix) if p is not None else [], time.time()
		if S.zavor_ocupat() and time.time() - a['inceput'] < S.ZAVOR_ASTEPTARE_S:
			if not a['anuntat']:
				a['anuntat'] = True
				print("[Ipkg] another opkg holds the lock, waiting:", a['argumente'])
				if not self._note(S.text_asteptare()) or self._asteptare is not a:
					return
			a['ceas'].start(int(S.ZAVOR_PAS_S * 1000), True)
			return
		if a['etapa'] == 'zavor' and S.zavor_ocupat():
			# waited ZAVOR_ASTEPTARE_S: run once more and let the real "Could not lock" through (no new wait)
			print("[Ipkg] the opkg lock is still held after %d s, running anyway" % S.ZAVOR_ASTEPTARE_S)
			self._lockRetries = S.ZAVOR_REINCERCARI
		self._cancelWait()
		getattr(_pachete(), 'invalideaza_pentru_opkg', _pachete().invalideaza_strofe)()
		self._execute(a['program'], a['argumente'], a['prefix'])

	def _cancelWait(self):
		"""True when a probe or a lock wait was running (its timer stopped; a probe thread just ends unused)"""
		a, self._asteptare = self._asteptare, None
		if a is not None and a.get('ceas') is not None:
			a['ceas'].stop()
			try:
				a['ceas'].callback.remove(self._waitTick)
			except ValueError:
				pass
		return a is not None

	def startCmd(self, cmd, args = None):
		if getattr(self, '_finalFundal', None) is not None:
			self.callCallbacks(self.EVENT_ERROR, None)
			return
		args = args or {}
		self.setCurrentCommand(cmd)
		if cmd == self.CMD_UPDATE:
			arguments = opkgArguments('update')
		elif cmd == self.CMD_UPGRADE:
			arguments = opkgArguments('upgrade', args.get('packages', ()), args.get('test_only') and ('--noaction',) or ())
		elif cmd == self.CMD_LIST:
			self.fetchedList = []
			arguments = opkgArguments(args.get('installed_only') and 'list_installed' or 'list')
		elif cmd == self.CMD_INSTALL:
			arguments = opkgArguments('install', splitPackages(args.get('package')))
		elif cmd == self.CMD_REMOVE:
			arguments = opkgArguments('remove', splitPackages(args.get('package')), args.get('autoremove') and ('--autoremove',) or ())
		else:
			arguments = None
		self.runCmd(arguments)

	def cmdFinished(self, retval, oprit = False):
		if self._inventar is not None:
			return
		token = self._inventarToken
		try:
			self.cmd.appClosed.remove(self.cmdFinished)
			self.cmd.dataAvail.remove(self.cmdData)
		except ValueError:
			pass
		if self._decoder is not None:
			rest = self._decoder.decode(b'', True)
			self._decoder = None
			if rest:
				self.cache = (self.cache or '') + rest
		if self.cache:
			rest, self.cache = self.cache, None
			self.parseLine(rest)
		if token != self._inventarToken:
			return
		if self._lockCaught and not oprit and retval != 0:
			# OPK1: another opkg took the lock between the check and the start; opkg did nothing: wait, run again
			self._lockCaught = False
			self._lockRetries += 1
			self._pycRamase = None
			arguments, self._argumenteCmd = self._argumenteCmd, None
			print("[Ipkg] opkg lock taken by another opkg, waiting (retry %d)" % self._lockRetries)
			self._startWait(self._program, arguments, self._prefixCmd)
			return
		self._lockCaught = False
		argumente = self._argumenteCmd or []
		if (retval != 0 and not oprit and self._networkFailure and self._networkRetries < 1 and argumente and
				(argumente[0] == 'update' or '--download-only' in argumente)):
			# Numai descarcarile se reiau. Scripturile unei instalari nu se executa a doua oara.
			try:
				ceas = _timer()
			except ImportError:
				ceas = None
			if ceas is not None:
				self._networkRetries += 1
				self.retval = None
				self._pycRamase = None
				ceas.callback.append(self._waitTick)
				self._asteptare = {'etapa': 'retea', 'program': self._program, 'argumente': list(argumente),
					'prefix': list(self._prefixCmd), 'ceas': ceas, 'fir': None, 'rezultat': None,
					'inceput': time.time(), 'anuntat': False}
				print('[Ipkg] network interrupted; retrying the download once in 2 s')
				ceas.start(2000, True)
				return
		if oprit or not self._pregatesteInventar:
			self._termina(retval)
			return
		# EVENT_DONE consumers read status and feed lists. Prepare those on a worker,
		# then deliver the same events on the UI thread, with a validated snapshot.
		try:
			HdsPachete = _pachete()
			from enigma import eTimer
			self._inventarCeas = eTimer()
			self._inventarCeas.callback.append(self._verificaInventar)
			self._inventar = (self._inventarToken, retval, HdsPachete.CitireInventar().porneste(), 0)
			self._inventarCeas.start(20, True)
			return
		except Exception:
			self._anuleazaInventar()
			token = self._inventarToken
			self.callCallbacks(self.EVENT_ERROR, None)
			if token != self._inventarToken:
				return
			retval = retval or -1
		self._termina(retval)

	def _anuleazaInventar(self):
		self._inventarToken += 1
		if self._inventar is not None:
			self._inventar[2].anulat = True
		self._inventar = None
		if self._inventarCeas is not None:
			self._inventarCeas.stop()
			self._inventarCeas.callback.remove(self._verificaInventar)
			self._inventarCeas = None

	def _verificaInventar(self):
		pending = self._inventar
		if pending is None:
			return
		token, retval, citire, incercare = pending
		if token != self._inventarToken:
			return
		if not citire.gata:
			self._inventarCeas.start(20, True)
			return
		try:
			if citire.eroare:
				raise OSError('Package inventory could not be read')
			if not citire.verificat:
				citire.verifica()
				self._inventarCeas.start(20, True)
				return
			if not citire.publica():
				if incercare >= 2:
					raise OSError('Package inventory keeps changing')
				HdsPachete = _pachete()
				self._inventar = (token, retval, HdsPachete.CitireInventar().porneste(), incercare + 1)
				self._inventarCeas.start(20, True)
				return
		except Exception:
			self._anuleazaInventar()
			token = self._inventarToken
			self.callCallbacks(self.EVENT_ERROR, None)
			if token == self._inventarToken:
				self._termina(retval or -1)
			return
		self._anuleazaInventar()
		try:
			self._termina(retval)
		finally:
			citire.retrage()

	def _termina(self, retval):
		if getattr(self, '_finalFundal', None) is not None:
			return
		if self._componenteTema is not None:
			precedent = getattr(self, '_functieFinalFundal', None)
			def puneComponente():
				from Components.HdsComponenteTema import restaureaza
				stare, self._pycRamase = self._pycRamase, None
				if stare:
					_pycDupa(stare)
				copie, self._componenteTema = self._componenteTema, None
				try:
					puse = restaureaza(copie)
				except Exception:
					print('[Ipkg] theme component copy kept for recovery:', copie)
					raise
				if puse:
					print('[Ipkg] theme components restored:', ', '.join(puse))
				if precedent is not None:
					precedent()
			self._functieFinalFundal = puneComponente
		functie, self._functieFinalFundal = getattr(self, '_functieFinalFundal', None), None
		if functie is not None:
			# Folosit de descarcarea listelor: niciun EVENT_DONE inaintea pazei semnaturii.
			self._finalFundal = {'functie': functie, 'gata': False, 'pornit': False, 'retval': retval, 'oprit': False}
			try:
				ceas = _timer()
				self._finalFundal['ceas'] = ceas
				ceas.callback.append(self._pasFinalFundal)
			except Exception:
				# Fara pompa interfetei, ordinea verificarii are intaietate.
				self._finalFundal = None
				try:
					functie()
				except Exception as eroare:
					print('[Ipkg] final preparation failed: %s' % type(eroare).__name__)
					retval = retval or -1
			else:
				self._pasFinalFundal()
				return
		self.retval = retval
		# before EVENT_DONE: the callers reload the plugin list then (a plugin.pyc left behind would still be a plugin)
		stare, self._pycRamase = getattr(self, '_pycRamase', None), None
		if stare:
			_pycDupa(stare)
		# 0.7.9 (BLD8): dupa install/upgrade/remove reale, .ipk-urile descarcate din /var/cache/opkg (RAM) se sterg
		argumente, self._argumenteCmd = getattr(self, '_argumenteCmd', None), None
		if argumente:
			_golesteCacheOpkg(argumente)
		self.callCallbacks(self.EVENT_DONE, retval)

	def pregatesteFinalulInFundal(self, functie):
		"""Paza IO a unei descarcari update; apelata pe UI inainte de startCmd."""
		if not callable(functie) or self._finalFundal is not None or self._functieFinalFundal is not None:
			raise ValueError('Final preparation already registered or invalid')
		self._functieFinalFundal = functie

	def _pasFinalFundal(self):
		stare = self._finalFundal
		if stare is None:
			return
		if not stare['pornit']:
			def citeste():
				try:
					stare['functie']()
				except Exception as eroare:
					stare['eroare'] = type(eroare).__name__
				finally:
					stare['gata'] = True
			try:
				import _thread
				_thread.start_new_thread(citeste, ())
			except Exception as eroare:
				if 'refuz' not in stare:
					print('[Ipkg] final preparation waits for a worker: %s' % type(eroare).__name__)
					stare['refuz'] = True
				stare['ceas'].start(1000, True)
				return
			stare['pornit'] = True
		if not stare['gata']:
			stare['ceas'].start(20, True)
			return
		stare['ceas'].stop()
		stare['ceas'].callback.remove(self._pasFinalFundal)
		self._finalFundal = None
		retval = stare['retval']
		if stare.get('eroare'):
			print('[Ipkg] final preparation failed: %s' % stare['eroare'])
			retval = retval or -1
		if stare['oprit']:
			retval = -1
		self._termina(retval)

	def cmdData(self, data):
		token = self._inventarToken
		if isinstance(data, bytes):
			if self._decoder is None:
				self._decoder = codecs.getincrementaldecoder('utf-8')('replace')
			data = self._decoder.decode(data)
			if not data:
				return
		if self.cache is None:
			self.cache = data
		else:
			self.cache += data

		if '\n' in data:
			splitcache = self.cache.split('\n')
			if self.cache[-1] == '\n':
				iteration = splitcache
				self.cache = None
			else:
				iteration = splitcache[:-1]
				self.cache = splitcache[-1]
			for mydata in iteration:
				if token != self._inventarToken:
					break
				if mydata != '':
					self.parseLine(mydata)

	def parseLine(self, data):
		token = self._inventarToken
		if re.search(r'\bwget returned 4\b', data.lower()):
			self._networkFailure = True
		if self._argumenteCmd and self._argumenteCmd[0] in _LOCKING and ('lock' in data):
			try:
				S = _surse()
				if S.zavor_prins(data) and self._lockRetries < S.ZAVOR_REINCERCARI:
					# OPK1: kept out of the log and the screen; cmdFinished waits for the lock and runs opkg again
					self._lockCaught = True
					return
			except Exception as e:
				print("[Ipkg] HdsSurseOpkg:", e)
		self.callCallbacks(self.EVENT_LINE, data)
		if token != self._inventarToken:
			return
		if self.currentCommand == self.CMD_LIST:
			item = data.split(' - ', 2)
			self.fetchedList.append(item)
			self.callCallbacks(self.EVENT_LISTITEM, item)
		else:
			try:
				if data.find('Downloading') == 0:
					self.callCallbacks(self.EVENT_DOWNLOAD, data.split(' ', 5)[1].strip())
				elif data.find('Upgrading') == 0:
					self.callCallbacks(self.EVENT_UPGRADE, data.split(' ', 1)[1].split(' ')[0])
				elif data.find('Installing') == 0:
					self.callCallbacks(self.EVENT_INSTALL, data.split(' ', 1)[1].split(' ')[0])
				elif data.find('Removing') == 0:
					self.callCallbacks(self.EVENT_REMOVE, data.split(' ', 1)[1].split(' ')[1])
				elif data.find('Configuring') == 0:
					self.callCallbacks(self.EVENT_CONFIGURING, data.split(' ', 1)[1].split(' ')[0])
				elif data.find('An error occurred') == 0:
					self.callCallbacks(self.EVENT_ERROR, None)
				elif data.find('Failed to download') == 0:
					self.callCallbacks(self.EVENT_ERROR, None)
				elif data.find('ipkg_download: ERROR:') == 0:
					self.callCallbacks(self.EVENT_ERROR, None)
				elif data.find('    Configuration file \'') >= 0:
					# Note: the config file update question doesn't end with a newline, so
					# if we get multiple config file update questions, the next ones
					# don't necessarily start at the beginning of a line
					self.callCallbacks(self.EVENT_MODIFIED, data.split(' \'', 1)[1][:-1])
			except IndexError:
				# a shorter line than expected (another opkg version): only the log gets it
				pass

	def callCallbacks(self, event, param = None):
		token = self._inventarToken
		for callback in self.callbackList[:]:
			if token != self._inventarToken:
				break
			callback(event, param)

	def addCallback(self, callback):
		self.callbackList.append(callback)

	def removeCallback(self, callback):
		if callback in self.callbackList:
			self.callbackList.remove(callback)

	def getFetchedList(self):
		return self.fetchedList

	def stop(self):
		if getattr(self, '_finalFundal', None) is not None:
			# Paza poate inlocui listele: ramane ocupat pana la sfarsitul verificarii deja pornite.
			self._finalFundal['oprit'] = True
			return
		# HDSatelit: eConsoleAppContainer.kill() closes the pipes without appClosed (lib/base/console.cpp), so the
		# callers never got EVENT_DONE and waited for ever (the progress window of HdsExtensii stayed open, every key
		# ignored) and the killed opkg stayed a zombie. Now the end is reported here and the child is reaped.
		if self._cancelWait():
			# OPK1: stopped while probing the sources or waiting for the lock: opkg never ran
			self._anuleazaInventar()
			self._pycRamase = None
			self._argumenteCmd = None
			self._termina(-1)
			return
		pending = self._inventar is not None
		if pending:
			self._anuleazaInventar()
		running = self.cmd.running()
		pid = self.cmd.getPID() if running else -1
		self.cmd.kill()
		if running:
			_reap(pid)
			self.cmdFinished(-1, oprit = True)
		elif pending:
			self._termina(-1)

	def isRunning(self):
		return self.cmd.running() or self._inventar is not None or self._asteptare is not None or getattr(self, '_finalFundal', None) is not None

	def write(self, what):
		if what:
			# We except unterminated commands
			what += "\n"
			self.cmd.write(what, len(what))
