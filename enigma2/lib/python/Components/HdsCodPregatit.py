# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Pregateste codul modulelor pe lucrator; executia si obiectele native raman la importul obisnuit."""
import _thread
import os
import sys
import time
from importlib import machinery

MAX_MODULE = 96
MAX_OCTETI = 8 * 1024 * 1024
EXPIRA_S = 180.0
_cod = {}
_generatie = 0
_cautator = None
_pornit = False
_pana = 0.0
_pluginPregatit = None
_supraveghetor = None
_lacatPaza = _thread.allocate_lock()
_lacatCod = _thread.allocate_lock()


class _Notificari:
	"""Bariera cu notificari reale, citite exclusiv de firul de supraveghere.

	Un simplu numar de generatie citit pe UI ar avea o cursa cu notificarea
	inca necitita. Fiecare consum cere golirea cozii inainte de raspuns.
	Nu exista TTL de coerenta si nici bucla de sondare a discului.
	"""
	MAX_CAI = 512
	ASTEPTARE = 0.1

	def __init__(self):
		import threading
		self._cv = threading.Condition()
		self._cereri = []
		self._oprit = False
		self._fd = self._montari = None
		self._cai = set()
		self._generatie = 0
		self._util = True
		self._initializat = False
		self._pid = os.getpid()
		self._fir = threading.Thread(target=self._lucru, name='hds-cod-notificari', daemon=True)
		self._fir.start()

	def cere(self, operatie, cai=()):
		if self._pid != os.getpid() or not self._fir.is_alive():
			return None
		cerere = [operatie, cai, False, None]
		with self._cv:
			if self._oprit or not self._util:
				return None
			self._cereri.append(cerere)
			self._cv.notify()
			pana = time.monotonic() + self.ASTEPTARE
			while not cerere[2] and self._util and not self._oprit:
				ramas = pana - time.monotonic()
				if ramas <= 0:
					# Un raspuns intarziat nu mai poate autoriza codul pregatit.
					self._util = False
					self._cv.notify_all()
					return None
				self._cv.wait(ramas)
			return cerere[3] if cerere[2] else None

	def inchide(self):
		if self._pid != os.getpid():
			return
		with self._cv:
			self._oprit = True
			self._cv.notify_all()
		self._fir.join(self.ASTEPTARE * 2)

	def _deschide(self):
		import ctypes
		import select
		# Montarea peste un director nu produce inotify. /proc/self/mounts
		# anunta separat schimbarea topologiei prin POLLPRI/POLLERR.
		self._montari = os.open('/proc/self/mounts', os.O_RDONLY | os.O_CLOEXEC)
		self._poll = select.poll()
		self._poll.register(self._montari, select.POLLPRI | select.POLLERR)
		self._citesteMontari()
		self._libc = ctypes.CDLL(None, use_errno=True)
		self._libc.inotify_init1.argtypes = [ctypes.c_int]
		self._libc.inotify_init1.restype = ctypes.c_int
		self._libc.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
		self._libc.inotify_add_watch.restype = ctypes.c_int
		fd = self._libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
		if fd < 0:
			raise OSError(ctypes.get_errno(), 'inotify_init1')
		self._fd = fd

	def _citesteMontari(self):
		os.lseek(self._montari, 0, os.SEEK_SET)
		date = bytearray()
		while True:
			parte = os.read(self._montari, 65536)
			if not parte:
				break
			date.extend(parte)
			if len(date) > 1024 * 1024:
				raise OSError('montari prea multe')
		self._sisteme = []
		for rand in bytes(date).splitlines():
			campuri = rand.split()
			if len(campuri) >= 3:
				cale = campuri[1]
				for cod, caracter in ((b'\\040', b' '), (b'\\011', b'\t'), (b'\\012', b'\n'), (b'\\134', b'\\')):
					cale = cale.replace(cod, caracter)
				self._sisteme.append((os.fsdecode(cale), campuri[2]))
		self._sisteme.sort(key=lambda x: len(x[0]), reverse=True)

	def _local(self, cale):
		for punct, tip in self._sisteme:
			if punct == '/' or cale == punct or cale.startswith(punct + '/'):
				# Sursele pe retea, FUSE, 9p/DrvFS ori overlay raman verificate.
				return tip in (b'ext2', b'ext3', b'ext4', b'xfs', b'btrfs', b'tmpfs')
		return False

	def _inscrie(self, cai):
		import stat
		toate = set()
		for cale in cai:
			if not isinstance(cale, str) or not os.path.isabs(cale):
				return None
			cale = os.path.abspath(cale)
			try:
				if os.path.realpath(cale) != cale or not self._local(cale):
					return None
				mod = os.stat(cale).st_mode
			except OSError:
				# Un candidat absent (de exemplu __pycache__) nu pierde
				# supravegherea altor fisiere deja pregatite.
				return None
			if not (stat.S_ISDIR(mod) or stat.S_ISREG(mod)):
				return None
			toate.add(cale)
			# Parintii detecteaza si inlocuirea atomica a unui arbore intreg.
			while cale != '/':
				cale = os.path.dirname(cale)
				toate.add(cale)
		if len(self._cai | toate) > self.MAX_CAI:
			return None
		for cale in toate - self._cai:
			if self._libc.inotify_add_watch(self._fd, os.fsencode(cale), 0x0000afce) < 0:
				return None
			self._cai.add(cale)
		self._goleste()
		return self._generatie

	def _evenimente(self, date):
		import struct
		poz = 0
		while poz < len(date):
			if len(date) - poz < 16:
				raise OSError('notificare incompleta')
			_wd, masca, _cookie, lungime = struct.unpack_from('iIII', date, poz)
			poz += 16 + lungime
			if poz > len(date) or masca & 0x0000ec00:
				# Overflow, unmount, ignored sau disparitia/mutarea directorului.
				raise OSError('supraveghere pierduta')
			self._generatie += 1

	def _goleste(self):
		if self._poll.poll(0):
			raise OSError('topologia montarilor s-a schimbat')
		# O avalansa nu tine interfata captiva; se revine la calea verificata.
		for _ in range(32):
			try:
				date = os.read(self._fd, 65536)
			except BlockingIOError:
				return
			if not date:
				raise OSError('supraveghere inchisa')
			self._evenimente(date)
		raise OSError('prea multe notificari')

	def _lucru(self):
		try:
			self._deschide()
			self._initializat = True
			while True:
				with self._cv:
					while not self._cereri and not self._oprit and self._util:
						self._cv.wait()
					if self._oprit or not self._util:
						break
					cereri, self._cereri = self._cereri, []
				self._goleste()
				for cerere in cereri:
					valoare = self._inscrie(cerere[1]) if cerere[0] == 'inscrie' else self._generatie
					with self._cv:
						cerere[3], cerere[2] = valoare, True
						self._cv.notify_all()
		except Exception:
			pass
		finally:
			with self._cv:
				self._util = False
				self._cv.notify_all()
			for fd in (self._fd, self._montari):
				if fd is not None:
					try:
						os.close(fd)
					except OSError:
						pass


def _paza(cai):
	global _supraveghetor
	if sys.platform != 'linux':
		return None
	# Numai pregatirea poate reface supravegherea pierduta. Consumatorul UI
	# nu creeaza fire/FD si nu reincearca operatii de filesystem.
	for _ in range(2):
		with _lacatPaza:
			paza = _supraveghetor
			if paza is not None and not paza._util and paza._initializat:
				paza.inchide()
				if not paza._fir.is_alive():
					_supraveghetor = None
			if _supraveghetor is None:
				_supraveghetor = _Notificari()
			paza = _supraveghetor
		valoare = paza.cere('inscrie', tuple(cai))
		if valoare is not None:
			return (paza, valoare)
		if paza._util or not paza._initializat:
			break
	return None


def _proaspat(jeton):
	return jeton is not None and jeton[0].cere('verifica') == jeton[1]


def inchideSupravegherea():
	"""Elibereaza descriptorii; toate jetoanele existente devin neutilizabile."""
	global _supraveghetor
	with _lacatPaza:
		paza = _supraveghetor
		if paza is not None:
			paza.inchide()
			# Daca o operatie de nucleu intarzie, nu cream alte fire/FD peste ea.
			if not paza._fir.is_alive():
				_supraveghetor = None


def _semnCod(cale):
	s = os.stat(cale)
	return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


# VPR1412A 14.12.2026: pyc-ul de langa sursa (Python-ul imaginii il tine acolo, nu in __pycache__) e folosit cand
# sursa nu s-a schimbat dupa el; altfel sursa se compileaza, ca in IHC1012A. Pe H8, 42 de module ale temei (822 KB)
# costau 11,4 s CPU compilate din sursa si 0,5 s din pyc: compilarea tinea lacatul Python in toata pornirea
# (prima bataie 89 s fata de 47 s pe a35), iar cu supravegherea cazuta compila si pe firul interfetei, la import.
PYC_TOLERANTA_NS = 2 * 1000 * 1000 * 1000


def _pycSigur(cale, stat=os.stat):
	"""True cand pyc-ul nu e mai vechi decat ultima schimbare a sursei (ctime, deci si inlocuirea fisierului);
	antetul lui (secunda si marimea sursei) il verifica apoi get_code. Fara pyc sau fara stat: False."""
	try:
		from importlib.util import cache_from_source
		sursa = stat(cale)
		pyc = stat(cache_from_source(cale))
	except (OSError, ValueError, NotImplementedError, TypeError):
		return False
	return sursa.st_ctime_ns <= pyc.st_ctime_ns + PYC_TOLERANTA_NS


def codSursa(loader, nume, scrie=False):
	"""Codul unui SourceFileLoader: din pyc-ul valid cand sursa nu e mai noua decat el, altfel din sursa citita acum.
	Pe lucrator (scrie=False) nu se scrie niciun pyc."""
	if _pycSigur(loader.path):
		if scrie:
			return loader.get_code(nume)
		loader.set_data = lambda *a, **k: None
		try:
			return loader.get_code(nume)
		finally:
			try:
				del loader.set_data
			except AttributeError:
				pass
	return loader.source_to_code(loader.get_data(loader.path), loader.path)


def _semneCautare(cai):
	semne = []
	for cale in cai:
		try:
			semne.append(_semnCod(cale))
		except (OSError, TypeError, ValueError):
			semne.append(None)
	return tuple(semne)

# Numai module observate la construirea primelor ecrane; nimic nu este executat de lucrator.
MODULE = (
	'Components.Converter.HdsCommon', 'Components.Converter.HdsInfo',
	'Components.Converter.HdsConvertoareStraine', 'Components.Converter.HdsLang',
	'Components.Converter.HdsTransmis', 'Components.HdsTransmisie', 'Components.HdsEcm',
	'Components.HdsPiconBare', 'Components.HdsPictogramaBare', 'Components.HdsMarireText',
	'Components.HdsNumeStandard', 'Components.HdsCanalTinut', 'Components.HdsTasteRapide',
	'Components.Sources.HbbtvApplication', 'Components.Sources.RdsDecoder',
	'Screens.SecondInfoBar', 'Screens.HdsVremea', 'Screens.HdsVpnBara', 'Screens.HdsCeasPermanent',
	'Components.Renderer.Picon', 'Tools.PiconResolver',
	'Components.HdsServiceListSablon', 'Components.HdsAspectLista', 'Screens.HdsCautareCanale',
	'Components.HdsAfisajColor', 'Components.HdsAfisajDate', 'Components.HdsAfisajCompat',
)


class _Incarcator:
	def __init__(self, original, cod, semn=None, jeton=None, cautare=()):
		self.original, self.cod, self.semn = original, cod, semn
		self.jeton = jeton
		self.generatie = _generatie
		self.cautare = cautare

	def create_module(self, spec):
		return self.original.create_module(spec)

	def exec_module(self, modul):
		cod, self.cod = self.cod, None
		acelasi = _proaspat(self.jeton) and self.generatie == _generatie
		if not acelasi or cod is None:
			if type(self.original) is machinery.SourceFileLoader:
				# Sursa actuala; pyc-ul numai cand sursa nu s-a schimbat dupa el (VPR1412A, codSursa).
				cod = codSursa(self.original, modul.__name__, scrie=True)
			else:
				return self.original.exec_module(modul)
		exec(cod, modul.__dict__)

	def __getattr__(self, nume):
		return getattr(self.original, nume)


def _invalideazaCai(cai):
	"""Rezolvarea proaspata a unui singur modul: numai cautatorii directoarelor in care se cauta el (VPR1412A).
	PathFinder.invalidate_caches() golea cache-ul TUTUROR directoarelor din sys.path; cu supravegherea cazuta, la fiecare
	modul pregatit consumat, iar fiecare import de dupa relista directoarele (_fill_cache in pornirea 0.8.1)."""
	for cale in (sys.path if cai is None else cai):
		cautator = sys.path_importer_cache.get(cale)
		if cautator is not None and hasattr(cautator, 'invalidate_caches'):
			try:
				cautator.invalidate_caches()
			except Exception:
				pass


def elibereazaExpirate(acum):
	with _lacatCod:
		if acum >= _pana:
			_cod.clear()


def specificatie(nume, cai):
	"""O singura folosire; cautarea se reface daca notificarea nu o mai acopera."""
	cheie = (cai is None, tuple(sys.path if cai is None else cai))
	with _lacatCod:
		if time.monotonic() >= _pana:
			_cod.clear()
			return None
		valoare = _cod.pop(nume, None)
		if valoare is None:
			return None
		if valoare[0] != cheie:
			# Pastram intrarea pentru locul ei, fara sa inlocuim una noua.
			_cod.setdefault(nume, valoare)
			return None
	spec = valoare[1]
	if not _proaspat(spec.loader.jeton):
		# Fallback coerent inclusiv pe filesystem cu timestamp slab: rezolvare
		# proaspata si sursa recitita, niciodata codul pregatit neverificat.
		_invalideazaCai(cai)
		spec = machinery.PathFinder.find_spec(nume, list(cai) if cai is not None else None)
		if spec is not None and type(spec.loader) is machinery.SourceFileLoader and os.path.isfile(spec.origin + '.hds-pyc.json'):
			# Un modul recuperat ulterior revine la adaptorul sau obisnuit.
			return None
		if spec is not None and type(spec.loader) in (machinery.SourceFileLoader, machinery.SourcelessFileLoader):
			spec.loader = _Incarcator(spec.loader, None)
	return spec


class _Cautator:
	def find_spec(self, nume, path=None, target=None):
		return specificatie(nume, path) if target is None else None

	def invalidate_caches(self):
		global _generatie
		with _lacatCod:
			_generatie += 1
			_cod.clear()


def pregateste(cereri, peFir=True, dependinte=None, verifica=False):
	"""Citeste si valideaza bytecode-ul pe un singur lucrator, fara importuri de module tinta."""
	global _cautator, _pana
	with _lacatCod:
		if _cautator is None:
			_cautator = _Cautator()
			sys.meta_path.insert(0, _cautator)
		_pana = time.monotonic() + EXPIRA_S
		generatie = _generatie
	stare = {"gata": False, "module": 0}
	def lucru():
		octeti = 0
		try:
			coada = [(nume, cai, 0) for nume, cai in cereri[:MAX_MODULE]]
			vazute = set()
			while coada and len(vazute) < MAX_MODULE:
				nume, cai, nivel = coada.pop(0)
				if nume in vazute:
					continue
				vazute.add(nume)
				if generatie != _generatie or time.monotonic() >= _pana:
					break
				if nume in sys.modules:
					continue
				try:
					# Urmarim toate locurile de cautare INAINTE de rezolvarea numelui.
					baze = tuple(cai) if cai is not None else tuple(sys.path)
					jeton = _paza(baze)
					pachete = tuple(os.path.join(c, nume.rpartition('.')[2]) for c in baze if isinstance(c, str))
					if jeton is not None:
						alte = _paza(tuple(c for c in pachete if os.path.isdir(c)))
						if alte != jeton:
							jeton = None
					caiSemne = baze + pachete
					semne = _semneCautare(caiSemne)
					spec = machinery.PathFinder.find_spec(nume, list(baze))
					if spec is None or type(spec.loader) not in (machinery.SourceFileLoader, machinery.SourcelessFileLoader):
						continue
					sursa = type(spec.loader) is machinery.SourceFileLoader
					if sursa and os.path.isfile(spec.origin + '.hds-pyc.json'):
						continue
					stats = _semnCod(spec.origin)
					if jeton is not None:
						fisier = _paza((spec.origin,))
						if fisier is None or fisier != jeton:
							jeton = None
					marime = stats[2]
					if marime > 1024 * 1024 or octeti + marime > MAX_OCTETI:
						continue
					if sursa:
						# Niciun pyc nou si nicio incredere intr-un pyc cu secunda
						# si marimea potrivite, dar cu sursa deja inlocuita.
						# Niciun pyc scris aici; pyc-ul existent numai daca sursa nu e mai noua (VPR1412A, codSursa).
						cod = codSursa(spec.loader, nume)
					else:
						cod = spec.loader.get_code(nume)
					if cod is None or _semnCod(spec.origin) != stats:
						continue
					if _semneCautare(caiSemne) != semne:
						continue
					if jeton is not None and not _proaspat(jeton):
						continue
					if dependinte and sursa and nivel < 2:
						for alt in _dependinte(spec.loader.get_source(nume), nume, bool(spec.submodule_search_locations)):
							if alt.startswith(dependinte) and len(coada) < MAX_MODULE * 3:
								coada.extend((n, c, nivel + 1) for n, c in cereriPentru(alt))
					spec.loader = _Incarcator(spec.loader, cod, stats, jeton, (caiSemne, semne))
					with _lacatCod:
						if generatie == _generatie and nume not in sys.modules:
							while _cod and (len(_cod) >= MAX_MODULE or
									sum(v[2] for v in tuple(_cod.values())) + marime > MAX_OCTETI):
								_cod.pop(next(iter(_cod), None), None)
							_cod[nume] = ((cai is None, baze), spec, marime)
							octeti += marime
							stare['module'] += 1
				except Exception:
					# Sintaxa sau bytecode-ul strain raman la incarcatorul lor obisnuit.
					continue
		finally:
			stare['gata'] = True
	if peFir:
		try:
			_thread.start_new_thread(lucru, ())
		except Exception:
			stare['gata'] = True
	else:
		lucru()
	return stare


def cereriPentru(nume):
	"""Cai derivate fara import si fara citire de disc; parintii se executa apoi pe UI."""
	import os
	cereri = []
	parti = nume.split('.')
	for i in range(1, len(parti) + 1):
		modul = '.'.join(parti[:i])
		if modul in sys.modules:
			continue
		cai = None
		if i > 1:
			for j in range(i - 1, 0, -1):
				baza = getattr(sys.modules.get('.'.join(parti[:j])), '__path__', None)
				if baza is not None:
					cai = [os.path.join(c, *parti[j:i - 1]) for c in baza]
					break
			if cai is None:
				cai = [os.path.join(c, *parti[:i - 1]) for c in sys.path if isinstance(c, str)]
		cereri.append((modul, cai))
	return cereri


def _dependinte(sursa, nume, pachet=False):
	import ast
	from importlib.util import resolve_name
	if sursa is None:
		return ()
	gasite = set()
	for i, nod in enumerate(ast.walk(ast.parse(sursa))):
		if i >= 4096:
			break
		if isinstance(nod, ast.Import):
			gasite.update(a.name for a in nod.names)
		elif isinstance(nod, ast.ImportFrom):
			baza = nod.module or ''
			if nod.level:
				try:
					baza = resolve_name('.' * nod.level + baza, nume if pachet else nume.rpartition('.')[0])
				except (ImportError, ValueError):
					continue
			gasite.add(baza)
			gasite.update(baza + '.' + a.name for a in nod.names if a.name != '*')
	return sorted(gasite)


def pregatestePlugin(plugin):
	"""Pornita la selectia extensiei; nu asteapta si nu apeleaza nicio functie din plugin."""
	from Components.HdsPregatireExtensii import esteE2i, pregateste
	return pregateste() if esteE2i(plugin) else None



def porneste(teme=()):
	global _pornit
	if _pornit:
		return
	_pornit = True
	nume = list(MODULE)
	try:
		raw = sys.modules['Components.config'].config.osd.language.value.lower().replace('-', '_')
		for cod in (raw, raw.split('_')[0]):
			if cod.isidentifier() and len(cod) <= 16 and cod != 'en':
				nume.append('Components.Converter.HdsLang_' + cod)
	except (KeyError, AttributeError, TypeError):
		pass
	vazute = 0
	for _cale, dom in teme:
		for element in dom.iter():
			vazute += 1
			clasa = element.get('type') if element.tag == 'convert' else element.get('render')
			if clasa and clasa.isidentifier():
				modul = 'Components.%s.%s' % ('Converter' if element.tag == 'convert' else 'Renderer', clasa)
				if modul not in nume:
					nume.append(modul)
			if len(nume) >= MAX_MODULE or vazute >= 4096:
				break
		if len(nume) >= MAX_MODULE or vazute >= 4096:
			break
	cereri = []
	for modul in nume:
		pachet, _, _clasa = modul.rpartition('.')
		cai = getattr(sys.modules.get(pachet), '__path__', None)
		if cai is None:
			import os
			parti = pachet.split('.')
			for i in range(len(parti) - 1, 0, -1):
				baza = getattr(sys.modules.get('.'.join(parti[:i])), '__path__', None)
				if baza is not None:
					cai = [os.path.join(c, *parti[i:]) for c in baza]
					break
		if cai is not None:
			cereri.append((modul, tuple(cai)))
	pregateste(cereri)
