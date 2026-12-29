# Modified by moneasoftware.com and hdsatelit.com, 2026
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
		# REV0212C (Update 5): --autoremove remains for deleting extensions. Chosen language, English and Romanian cannot
		# leave as dependencies: _pastreazaComune (HdsPachete.pastreaza_instalate) makes them user-installed beforehand, like
		# common players; when it cannot, --autoremove exits the command. Previously it exited on any receiver, because
		# the /etc/hds-limbi-feed mark is placed on all models. Deleting a catalog remains without --autoremove.
		if any(isinstance(p, str) and p.startswith('enigma2-hdsatelit-po-') for p in packages):
			options = tuple(o for o in options if o != '--autoremove')
			# LRS0912A: enigma2-hdsatelit (models with low memory) and po-toate declare Depends on ro and en catalogs: without
			# --force-depends opkg refuses deletion (and the main package would bring them back at every update, until the
			# recipe no longer requests them). Menu language remains refused above, before the command.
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


def _protejeazaTmp():
	try:
		from Components.HdsOpkgOrfane import verifica_tmp
		verifica_tmp(os.path.dirname(_TMP))
	except Exception as e:
		print('[Ipkg] /tmp guard:', e)


def _pastreazaComune(arguments):
	"""VOD0112A (asistenta AS346, 01.12.2026): before an opkg remove --autoremove, the players and libraries shared by several
	plugins (ServiceApp, exteplayer3, gstplayer...) and the packages built into the image become user-installed
	(Components/HdsPachete.pastreaza_instalate), so --autoremove no longer takes them with the plugin that brought them. When
	that cannot be done (another opkg holds the lock, the status file cannot be written), --autoremove leaves the command:
	`arguments` is changed in place, it is the list that runs."""
	# This worker also covers packages installed before the guard was introduced.
	if arguments and arguments[0] in ('remove', 'install', 'upgrade') and not any(
			opt in arguments for opt in ('--noaction', '--download-only')):
		_protejeazaTmp()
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
	"""0.7.9 (BLD8, 23.11.2026): Components/HdsCuratenie.golesteCacheOpkgDupa (packages downloaded by opkg stay in RAM)"""
	try:
		from Components import HdsCuratenie
	except ImportError:
		try:
			import HdsCuratenie
		except ImportError:
			return
	HdsCuratenie.golesteCacheOpkgDupa(arguments)


def _dupaOpkg(lista, cod, functie = None):
	"""COR2412A: on the worker, before anything reads what opkg has left: the list beside takes the place of the good one
	(HdsPachete.ListaOpkg); then the last step there was, before EVENT_DONE"""
	def lucru():
		lista.incheie(cod)
		if functie is not None:
			functie()
	return lucru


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


# NCM0712A (07.12.2026, AS644): on the receiver /tmp is a link (-> /var/volatile/tmp). Some foreign packages (RAED's NCam:
# V15.8, V16.0) have /tmp in their file list; when updating or deleting them, opkg 0.10 considers the link a package file and
# deletes it, when no other package has it in the list (robi's Vu+ Duo 4K SE, 07.12 20:45: „Removing obsolete file /tmp.”).
# Then opkg's temporary folder (/tmp/opkg-*) is no longer found, opkg exits with 255 and leaves the package "unpacked",
# and the interface remains without /tmp until reboot. Therefore: opkg receives --tmp-dir on the real folder behind
# the link (which does not disappear), and after opkg the link is put back if missing.
_TMP = '/tmp'
# where the link leads on our receivers (/var/volatile is tmpfs); we use it when /tmp is not a link before opkg: total absence
# or folder created on internal memory by whoever wrote to /tmp after an old update lost the link (NCM0712A probe on .122:
# link removed, then downloading lists created the /tmp/hds-liste-semnate folder by itself; without repair, the folder
# would have remained on internal memory even after reboot)
_TMP_IMPLICIT = '/var/volatile/tmp'
_montat = os.path.ismount
# mount table (and --bind mounts, which ismount does not see on the same filesystem)
_MONTARI = '/proc/self/mountinfo'


def _montariSub(cai):
	"""True when there is a mount point at or below one of the paths in the mount table; True also when the table cannot
	be read (then nothing is moved). The image sometimes mounts under /tmp: boot partition (HdsPornireMultipla, rw),
	linked root (HdsCopieImagine), import sources; a move across filesystems would copy and then DELETE their content."""
	try:
		with open(_MONTARI, 'rb') as f:
			randuri = f.read().decode('utf-8', 'surrogateescape').splitlines()
	except Exception:
		return True
	cai = [c.rstrip('/') or '/' for c in cai if c]
	for r in randuri:
		parti = r.split(' ')
		if len(parti) < 5:
			continue
		# paths in the table have spaces and special characters written in octal (\040 ...)
		punct = re.sub(r'\\([0-7]{3})', lambda m: chr(int(m.group(1), 8)), parti[4])
		for c in cai:
			if punct == c or punct.startswith(c + '/') or punct.startswith(c + os.sep):
				return True
	return False


def _potMuta(dosar, tinta):
	"""None when what is in the folder can be moved to the target, otherwise the reason: a device node (never deleted
	or moved), a socket or a pipe (cannot be copied to another filesystem, and without them their program remains
	disconnected: enigma2 makes /tmp/.listen.camd.socket only once, at boot) or not enough space in the target (tmpfs full: it
	would move halfway)."""
	import stat
	total = 0
	for rad, dosare, fisiere in os.walk(dosar):
		for n in dosare + fisiere:
			mod = os.lstat(os.path.join(rad, n)).st_mode
			if stat.S_ISCHR(mod) or stat.S_ISBLK(mod):
				return "a device node (%s)" % os.path.join(rad, n)
			if stat.S_ISSOCK(mod) or stat.S_ISFIFO(mod):
				return "a socket or pipe in use (%s)" % os.path.join(rad, n)
			if stat.S_ISREG(mod):
				total += os.lstat(os.path.join(rad, n)).st_size
	try:
		v = os.statvfs(tinta)
		liber = v.f_bavail * v.f_frsize
	except (AttributeError, OSError):
		liber = None
	if liber is not None and liber < total + (1 << 20):
		return "not enough room in %s (%d bytes needed, %d free)" % (tinta, total, liber)
	return None


def _muta(sursa, dest):
	"""move source to dest, the new one wins (what someone wrote in the /tmp folder after the link was lost is newer than what
	was in the link folder); folders are merged. Called only after _montariSub and _potMuta (nothing mounted, no device
	node, socket or pipe, space). A mount made in the meantime (e.g., by HdsPornireMultipla on another thread) stops the move."""
	import shutil
	if os.path.ismount(sursa):
		raise OSError("mounted meanwhile: %s" % sursa)
	if os.path.isdir(sursa) and not os.path.islink(sursa) and os.path.isdir(dest) and not os.path.islink(dest):
		for n in os.listdir(sursa):
			_muta(os.path.join(sursa, n), os.path.join(dest, n))
		os.rmdir(sursa)
		return
	if os.path.lexists(dest):
		if os.path.isdir(dest) and not os.path.islink(dest):
			shutil.rmtree(dest)
		else:
			os.remove(dest)
	shutil.move(sursa, dest)


def _faLegatura(tinta, cand):
	"""/tmp missing or real folder (not a mount point) -> link to target; what was in the folder moves to the link folder (_muta:
	the new one wins, folders are merged). True when it placed the link."""
	if os.path.islink(_TMP):
		return False
	if os.path.isdir(_TMP):
		if _montat(_TMP):
			return False
		real = tinta if os.path.isabs(tinta) else os.path.join(os.path.dirname(_TMP) or '/', tinta)
		if not os.path.isdir(real):
			print("[Ipkg] /tmp is a directory %s and %s is missing; left as it is" % (cand, real))
			return False
		if _montariSub([_TMP, os.path.realpath(_TMP), real, os.path.realpath(real)]):
			print("[Ipkg] /tmp is a directory %s, but something is mounted under it or under %s; left as it is" % (cand, real))
			return False
		motiv = _potMuta(_TMP, real)
		if motiv:
			print("[Ipkg] /tmp is a directory %s, left as it is: %s" % (cand, motiv))
			return False
		n = 0
		for nume in os.listdir(_TMP):
			_muta(os.path.join(_TMP, nume), os.path.join(real, nume))
			n += 1
		os.rmdir(_TMP)
		print("[Ipkg] /tmp was a directory %s; %d entries moved to %s" % (cand, n, real))
	elif os.path.lexists(_TMP):
		return False
	os.symlink(tinta, _TMP)
	print("[Ipkg] the /tmp link was gone %s; put back ->" % cand, tinta)
	return True


def _legaturaTmp():
	"""(link target of /tmp as written, real folder) or (None, None) when /tmp is not a link to a folder. When /tmp
	is not a link (missing, or folder on internal memory) and _TMP_IMPLICIT is the folder on the /var/volatile tmpfs,
	the link is put back first."""
	try:
		if not os.path.islink(_TMP) and os.path.isdir(_TMP_IMPLICIT) and not os.path.islink(_TMP_IMPLICIT) and (
				not os.path.lexists(_TMP) or _montat(os.path.dirname(_TMP_IMPLICIT))):
			_faLegatura(_TMP_IMPLICIT, "before opkg")
		if os.path.islink(_TMP):
			tinta = os.readlink(_TMP)
			real = os.path.realpath(_TMP)
			if tinta and real != _TMP and os.path.isdir(real) and not os.path.islink(real):
				return tinta, real
	except Exception as e:
		# any error: /tmp remains as is, opkg starts as before
		print("[Ipkg] /tmp check:", e)
	return None, None


def _tmpOpkg(real):
	"""Let opkg create its own opkg-* directory outside the tree cleaned by postinst scripts."""
	for dosar in (os.path.dirname(_TMP_IMPLICIT), '/run'):
		if _montat(dosar) and os.access(dosar, os.W_OK | os.X_OK):
			cale = os.path.realpath(dosar)
			tmp = real or os.path.realpath(_TMP)
			if cale != os.sep and cale != tmp and not cale.startswith(tmp + os.sep):
				return cale
	return real


def _punTmpLaLoc(tinta):
	"""restores the /tmp link lost during opkg (and when someone made /tmp a folder in the meantime); True when it restored
	it"""
	if not tinta:
		return False
	try:
		return _faLegatura(tinta, "after opkg (removed by a package or its script)")
	except Exception as e:
		# any error: /tmp remains as is, and cmdFinished continues (EVENT_DONE)
		print("[Ipkg] the /tmp link could not be put back:", e)
		return False


def _revalideazaStergerea(arguments):
	"""LMB1: a deletion is verified again right before opkg (chosen language, English and Romanian remain). UNI0212B: when the
	verification yields nothing, the command remains exactly in the given order (VOD0112A: package, then --autoremove); otherwise,
	it takes the form rebuilt by opkgArguments (without --autoremove when deleting a catalog), or None upon refusal."""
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
		self._listaEsuata = False
		self._functieFinalFundal = None
		self._finalFundal = None
		# OPK1: probing the sources ('proba') or waiting for the opkg lock ('zavor') before opkg starts
		self._asteptare = None
		self._lockRetries = 0
		self._lockCaught = False
		self._argumenteCmd = None
		self._networkRetries = 0
		self._networkFailure = False
		self._hdsNetworkFailure = False
		self._rezervaRetry = False
		self._hdsHttpProba = None
		self._hdsHttpVerificat = False
		self._hdsPeRezerva = False
		self._hdsFailedIndexes = set()
		self._hdsBackupNotified = False
		self._prefixCmd = []
		self._program = None
		self._tmpLegatura = None	# NCM0712A: link target of /tmp when opkg started
		# COR2412A: HdsPachete.ListaOpkg of the command that runs, and (it, the exit code) while its end is still to be done
		self._lista = None
		self._deIncheiat = None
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
		self._hdsNetworkFailure = False
		self._rezervaRetry = False
		self._hdsBackupNotified = False
		program = opkgProgram()
		if isinstance(arguments, (list, tuple)) and arguments and arguments[0] == 'remove':
			# Revalidation after confirmation and waiting for another operation: language can be changed from web.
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
			if arguments[0] == 'update':
				# RPA0612A (AS562): a /etc/opkg/*.conf with CRLF hides all its sources from opkg; small files, read
				# here, rewritten only when they have \r (pregateste_update does the same on the probe thread)
				S.normalizeaza_capete()
			if arguments[0] == 'update' and S.de_probat():
				self._startProbe(program, list(arguments))
				return
			if arguments[0] in ('install', 'upgrade') and S.rezerva_activa():
				self._startProbe(program, list(arguments), numai_rezerva=True)
				return
			if arguments[0] in _LOCKING and S.zavor_ocupat():
				self._startWait(program, list(arguments), [])
				return
		except Exception as e:
			print("[Ipkg] HdsSurseOpkg:", e)
		self._execute(program, arguments, [])

	def _execute(self, program, arguments, prefix):
		# COR2412A: any command waits on the worker when a stopped opkg has left its list
		if _pachete().lista_ramasa() or arguments[0] == 'remove' or (arguments[0] in ('install', 'upgrade', 'configure') and
			os.path.isdir('/usr/lib/enigma2/python/Components')):
			# The file list must be read before deletion, but not on the UI.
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
		veche, self._lista = self._lista, None
		def citeste():
			try:
				if veche is not None:            # COR2412A: another opkg had the lock, ours did nothing
					veche.incheie(255)
				if arguments[0] in ('install', 'upgrade') and not any(
						x in arguments for x in ('--download-only', '--noaction')):
					try:
						from Components import HdsSwap
						print('[Ipkg] memoria inainte de instalare:', HdsSwap.pregatesteInstalarea())
					except Exception as eroare:
						print('[Ipkg] memoria:', type(eroare).__name__)
				if arguments[0] in ('install', 'upgrade', 'remove'):
					_pastreazaComune(arguments)
					rezultat['pyc'] = _pycInainte(arguments)
				if arguments[0] in ('install', 'upgrade', 'remove') and not any(o in arguments for o in ('--noaction', '--download-only')) and self._componenteTema is None:
					from Components.HdsComponenteTema import salveaza, restaureaza
					try:
						rezultat['tema'] = salveaza()
					except Exception as eroare:
						# EXD2212A: on a full flash the copy (up to 4 MB) does not fit; a removal goes on without it, as in
						# 0.8.0, otherwise the user cannot remove anything to make room.
						if arguments[0] != 'remove':
							raise
						print('[Ipkg] removal without the copy of the theme components:', type(eroare).__name__)
					if self._asteptare is not stare:
						restaureaza(rezultat.pop('tema', None))
				if self._asteptare is stare:
					# last, the good list no longer changes until opkg
					sursele = _surse().revalideaza_prefix(prefix)[0] if arguments[0] in ('install', 'upgrade') else prefix
					lista = _pachete().ListaOpkg(list(sursele) + arguments)
					comanda = lista.incepe()
					if self._asteptare is stare:
						rezultat['lista'], rezultat['optiuni'] = lista, comanda[:len(comanda) - len(arguments)]
					else:
						lista.incheie(None)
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

	def _executePregatit(self, program, arguments, prefix, pyc=None, optiuni=None):
		"""starts opkg; `prefix` (['-f', file] from HdsSurseOpkg) goes only on the command line, never in the lists
		that describe the command (_argumenteCmd, the .pyc snapshot, the cache cleaning). `optiuni`: instead of it, with the list beside"""
		if arguments[0] == 'remove':
			arguments = _revalideazaStergerea(arguments)
			if arguments is None:
				lista, self._lista = self._lista, None
				_pachete().incheie_pe_fir(lista, None)
				self.runCmd(None)
				return
		# Each retry reports its own outcome, including an immediate lock failure.
		self._listaEsuata = False
		self._pregatesteInventar = arguments[0] in ('install', 'remove', 'upgrade') and not any(
			optiune in arguments for optiune in ('--download-only', '--noaction'))
		if arguments[0] in ('update', 'install', 'upgrade'):
			prefix, self._hdsPeRezerva = _surse().revalideaza_prefix(prefix)
		else:
			self._hdsPeRezerva = False
		# Report the actual route after the lock wait, once per list refresh.
		if arguments[0] == 'update' and self._hdsPeRezerva and not self._hdsBackupNotified:
			self._hdsBackupNotified = True
			if not self._note(_surse().text_rezerva()):
				return
		print("[Ipkg] executing", program, list(prefix) + list(arguments))
		self._hdsFailedIndexes.clear()
		self._lockCaught = False
		self._networkFailure = False
		self._hdsNetworkFailure = False
		self._hdsHttpProba = None
		self._hdsHttpVerificat = False
		self._program = program
		self._argumenteCmd = list(arguments)
		self._prefixCmd = list(prefix)
		self._pycRamase = pyc
		self._decoder = codecs.getincrementaldecoder('utf-8')('replace')
		# Keep the original argument list for retries and restore the /tmp link separately.
		self._tmpLegatura, real = _legaturaTmp()
		dosar = _tmpOpkg(real) if arguments[0] in _LOCKING else None
		tmp = ['--tmp-dir', dosar] if dosar else []
		self.cmd.appClosed.append(self.cmdFinished)
		self.cmd.dataAvail.append(self.cmdData)
		if self.cmd.execute(program, 'opkg', *(list(optiuni or prefix) + tmp + list(arguments))):
			self.cmdFinished(-1)

	# ---------------------------------------------------------------- OPK1: probe and lock wait
	def _note(self, text):
		"""a line of the image (HdsSurseOpkg.PREFIX_NOTA) for the listeners; False when a listener started another
		command meanwhile"""
		token = self._inventarToken
		self.callCallbacks(self.EVENT_LINE, text)
		return token == self._inventarToken

	def _startProbe(self, program, arguments, numai_rezerva=False):
		rezultat = {}

		def probe():
			try:
				S = _surse()
				rezultat['p'] = S.Pregatire(S.prefix_rezerva()) if numai_rezerva else S.pregateste_update()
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

	def _startHttpProbe(self, retval):
		rezultat = {}
		url = self._hdsHttpProba
		def probe():
			try:
				rezultat['cod'] = _surse().status_http_hds(url)
			except Exception:
				rezultat['cod'] = None
		fir = threading.Thread(target=probe, name='hds-opkg-http')
		fir.daemon = True
		ceas = _timer()
		ceas.callback.append(self._waitTick)
		self._asteptare = {'etapa': 'http', 'fir': fir, 'ceas': ceas, 'rezultat': rezultat, 'retval': retval}
		fir.start()
		ceas.start(100, True)

	def _waitTick(self):
		a = self._asteptare
		if a is None:
			return
		if a['etapa'] == 'http':
			if 'cod' not in a['rezultat']:
				a['ceas'].start(100, True)
				return
			from Components import HdsTransportRezerva as R
			cod = a['rezultat']['cod']
			self._cancelWait()
			self._hdsHttpVerificat = True
			if cod is not None and R.cod_cazut(cod):
				self._networkFailure = self._hdsNetworkFailure = True
			self.cmdFinished(a['retval'])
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
			self._lista = a['rezultat'].get('lista')
			self._executePregatit(a['program'], a['argumente'], a['prefix'], a['rezultat'].get('pyc'), a['rezultat'].get('optiuni'))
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
		# NCM0712A: /tmp link back, before someone writes to /tmp after opkg
		tinta, self._tmpLegatura = self._tmpLegatura, None
		_punTmpLaLoc(tinta)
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
		if (retval != 0 and not oprit and self._hdsHttpProba and not self._hdsHttpVerificat and argumente and
				(argumente[0] == 'update' or '--download-only' in argumente)):
			self._startHttpProbe(retval)
			return
		if retval == 0 and argumente and (argumente[0] == 'update' or '--download-only' in argumente):
			from Components import HdsTransportRezerva as R
			adresa_feed = 'https://stb.hdsatelit.com/feed/public/'
			if self._hdsPeRezerva is False:
				R.reusit(adresa_feed)
		if (retval != 0 and not oprit and self._hdsNetworkFailure and argumente and
				(argumente[0] == 'update' or '--download-only' in argumente)):
			from Components import HdsTransportRezerva as R
			adresa_feed = 'https://stb.hdsatelit.com/feed/public/'
			# One update may already have lost two distinct HDS downloads.
			# A repeated diagnostic for the same index counts only once.
			if self._hdsPeRezerva is False:
				R.ratat(adresa_feed)
				if len(self._hdsFailedIndexes) >= 2:
					R.ratat(adresa_feed)
			elif self._hdsPeRezerva is True:
				R._rezervaCazuta(adresa_feed)
			if self._hdsPeRezerva is False and R.adresa(adresa_feed) != adresa_feed and not self._rezervaRetry:
				self._rezervaRetry = True
				if argumente[0] == 'update':
					self._startProbe(self._program, list(argumente))
				else:
					self._startProbe(self._program, list(argumente), numai_rezerva=True)
				return
		if (retval != 0 and not oprit and self._networkFailure and not self._rezervaRetry and self._networkRetries < 1 and argumente and
				(argumente[0] == 'update' or '--download-only' in argumente)):
			# Only downloads are resumed. An installation's scripts are not executed a second time.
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
		# A failed or interrupted installation may also have published a new .list.
		if self._pregatesteInventar and argumente and argumente[0] in ('install', 'upgrade') and os.path.islink(_TMP):
			precedent = self._functieFinalFundal
			def verificaListe():
				_protejeazaTmp()
				if precedent is not None:
					precedent()
			self._functieFinalFundal = verificaListe
		# COR2412A: whatever its exit code; stopped by the user = None
		lista, self._lista = self._lista, None
		if lista is not None and lista.scrie and (hasattr(os, 'sync') or lista.lista is not None):
			self._deIncheiat = (lista, None if oprit else retval)
		# A failed update needs source names and incomplete packages, but its
		# lists may still be replaced by the guards before EVENT_DONE.
		diagnostic = retval != 0 and self._listaEsuata
		if oprit or not (self._pregatesteInventar or diagnostic):
			self._termina(retval)
			return
		# EVENT_DONE consumers read status and feed lists. Prepare those on a worker,
		# then deliver the same events on the UI thread, with a validated snapshot.
		try:
			HdsPachete = _pachete()
			from enigma import eTimer
			self._inventarCeas = eTimer()
			self._inventarCeas.callback.append(self._verificaInventar)
			citire = HdsPachete.CitireInventar(doar_diagnostic=True) if diagnostic else HdsPachete.CitireInventar()
			if self._deIncheiat and self._functieFinalFundal is None and self._componenteTema is None:
				# no other last step to wait for: on this worker, and EVENT_DONE still finds the snapshot
				citire.inainte, self._deIncheiat = _dupaOpkg(*self._deIncheiat), None
			self._inventar = (self._inventarToken, retval, citire.porneste(), 0)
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
				noua = HdsPachete.CitireInventar(doar_diagnostic=citire.doar_diagnostic)
				self._inventar = (token, retval, noua.porneste(), incercare + 1)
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
		incheie, self._deIncheiat = getattr(self, '_deIncheiat', None), None
		if incheie:
			functie = _dupaOpkg(*incheie, functie)
		if functie is not None:
			# Used by list download: no EVENT_DONE before signature guard.
			self._finalFundal = {'functie': functie, 'gata': False, 'pornit': False, 'retval': retval, 'oprit': False}
			try:
				ceas = _timer()
				self._finalFundal['ceas'] = ceas
				ceas.callback.append(self._pasFinalFundal)
			except Exception:
				# Without the interface pump, the verification order takes precedence.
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
		# 0.7.9 (BLD8): after real install/upgrade/remove, .ipk files downloaded from /var/cache/opkg (RAM) are deleted
		argumente, self._argumenteCmd = getattr(self, '_argumenteCmd', None), None
		if argumente:
			_golesteCacheOpkg(argumente)
		self.callCallbacks(self.EVENT_DONE, retval)

	def pregatesteFinalulInFundal(self, functie):
		"""IO guard of an update download; called on UI before startCmd."""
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
		from Components import HdsTransportRezerva as R
		if self._argumenteCmd and self._argumenteCmd[0] == 'update' and 'failed to download' in data.lower():
			self._listaEsuata = True
		urluri_hds = [u.rstrip('.,;') for u in re.findall(r'https://[^\s\"\'<>]+', data)
			if R.serviciu(R.canonica(u.rstrip('.,;'))) == 'feed']
		failure = re.search(r'\bwget returned (4|5|7)\b', data.lower())
		if failure:
			self._networkFailure = True
			self._hdsNetworkFailure = self._hdsNetworkFailure or bool(urluri_hds)
			if failure.group(1) == '4' and self._argumenteCmd and self._argumenteCmd[0] == 'update' and urluri_hds:
				source, _, filename = urluri_hds[-1].partition('?')[0].rpartition('/')
				if filename in ('Packages.gz', 'Packages') and len(self._hdsFailedIndexes) < 2:
					self._hdsFailedIndexes.add(source)
		if re.search(r'\bwget returned 8\b', data.lower()) and urluri_hds:
			self._hdsHttpProba = urluri_hds[-1]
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
			# The guard can replace lists: remains busy until the end of the already started verification.
			self._finalFundal['oprit'] = True
			return
		# HDSatelit: eConsoleAppContainer.kill() closes the pipes without appClosed (lib/base/console.cpp), so the
		# callers never got EVENT_DONE and waited for ever (the progress window of HdsExtensii stayed open, every key
		# ignored) and the killed opkg stayed a zombie. Now the end is reported here and the child is reaped.
		asteptare = self._asteptare or {}
		if self._cancelWait():
			# OPK1: stopped while probing the sources or waiting for the lock: opkg never ran
			_pachete().incheie_pe_fir((asteptare.get('rezultat') or {}).get('lista'), None)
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
