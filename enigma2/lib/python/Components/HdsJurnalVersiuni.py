# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HD Satelit image version log: what changed from one version to another, written for user
understanding.

Data stays in a single file, installed next to other image data:
  /usr/share/enigma2/jurnal-versiuni.json (in repo: data/jurnal-versiuni.json)
Its form:
  {"versiuni": [{"versiune": "0.2.0", "build": "0010202609241212", "data": "24.09.2026",
    "intrari": [{"fel": "new|fixed|improved", "ro": "text", "en": "text", "de": "text", ...}]}]}
ro and en are mandatory, other languages are not: text() takes interface language,
then English. List is from newest to oldest version. "build" is the version= row from /etc/image-version
of that build (Makefile.am), in one of two forms:
  16 digits each version part has one digit (0.3.9): 0 + XYZ + AAAALLZZhhmm, e.g., 0039202610121200; 19
  digits one part has two digits (0.3.10): 0 + XX + YY + ZZ + AAAALLZZhhmm, e.g., 0000310202610131200.
First digit is type (0 version, 1 trial). Two builds are compared by cheie_build() (type, x, y, z, date),
not as strings: between two 16-digit builds the order is the same as strings, and 0.3.9 < 0.3.10.

Module is the only source for the screen in interface and for web interface. Writes nothing to file and throws
no exceptions to screen: a missing, empty or broken file means empty lists. Imports nothing from enigma
at load, so it can be tested on PC (teste/test_jurnal_versiuni.py); config is touched only through
ultima_vazuta() and retine_vazuta(), which import it only at call."""
import io
import json
import os
import threading
from collections import OrderedDict
from collections.abc import Mapping
from types import MappingProxyType

FISIER = 'jurnal-versiuni.json'
IMAGE_VERSION = '/etc/image-version'
# how long a build is (version= from Makefile.am): 0<major><minor><revision><AAAALLZZhhmm> with one digit per part,
# and the form with two digits per part, when one of them exceeds 9 (0.3.10)
LUNGIME_BUILD = 16
LUNGIME_BUILD_LUNG = 19
# entry types, in the order they show on screen
FELURI = ('nou', 'reparat', 'imbunatatit')


def N_(text):
	"""Mark a text for xgettext (--keyword=N_) without translating it now."""
	return text


# type names: Romanian and English (web page, probes); on TV the Romanian name goes through translation
# (eticheta_tradusa), to be in interface language
ETICHETE = {
	'nou': (N_('Nou'), 'New'),
	'reparat': (N_('Reparat'), 'Fixed'),
	'imbunatatit': (N_('Îmbunătățit'), 'Improved'),
}
# config key where screen keeps the last version seen by user (build, not version name)
CHEIE_CONFIG = 'config.hdsatelit.jurnal.ultimaVazuta'


def _cale_implicita():
	"""Where the file is searched: first image location, then data/ folder of repo (PC and emulator)."""
	cai = []
	try:
		from Tools.Directories import resolveFilename, SCOPE_SKIN
		cai.append(resolveFilename(SCOPE_SKIN, FISIER))
	except Exception:
		cai.append(os.path.join('/usr/share/enigma2', FISIER))
	aici = os.path.dirname(os.path.abspath(__file__))
	cai.append(os.path.normpath(os.path.join(aici, '..', '..', '..', 'data', FISIER)))
	for c in cai:
		if c and os.path.exists(c):
			return c
	return cai[0]


def desparte_build(build):
	"""(type, x, y, z, date) from a 16 or 19 digit build (see above): numbers as int, date as 12-digit string.
	None for any other form (and for 17 digits, like old image 0.1.10: 0.1.10 or 0.11.0 cannot be
	told)."""
	if not isinstance(build, str) or not build.isdigit() or not build.isascii():
		return None
	if len(build) == LUNGIME_BUILD:
		return int(build[0]), int(build[1]), int(build[2]), int(build[3]), build[4:]
	if len(build) == LUNGIME_BUILD_LUNG:
		return int(build[0]), int(build[1:3]), int(build[3:5]), int(build[5:7]), build[7:]
	return None


def build_bun(build):
	"""True if build has one of the two forms"""
	return desparte_build(build) is not None


def cheie_build(build):
	"""Order key of a build: (type, x, y, z, date). A broken or empty build has the smallest key."""
	d = desparte_build(build)
	return d if d is not None else (-1,)


def versiune_din_build(build):
	"""Version written "0.3.10" from a build; empty string for trial or broken build."""
	d = desparte_build(build)
	if d is None or d[0] != 0:
		return ''
	return '%d.%d.%d' % d[1:4]


def build_curent(cale=None):
	"""Build currently running, read from /etc/image-version. Empty string if file missing or version=
	row does not have one of the two forms (16 or 19 digits)."""
	cale = cale or IMAGE_VERSION
	try:
		with io.open(cale, 'r', encoding='utf-8', errors='replace') as f:
			text = f.read(4096)
	except Exception:
		return ''
	for rand in text.splitlines():
		if not rand.startswith('version'):
			continue
		cheie, _semn, valoare = rand.partition('=')
		if cheie.strip() != 'version':
			continue
		valoare = valoare.strip()
		return valoare if build_bun(valoare) else ''
	return ''


def _textele(x):
	"""Entry type and texts, in all languages it has."""
	return MappingProxyType(dict((k, t) for k, t in x.items() if isinstance(t, str)))


def _intrare_buna(x):
	if not isinstance(x, dict):
		return False
	if x.get('fel') not in FELURI:
		return False
	for cheie in ('ro', 'en'):
		v = x.get(cheie)
		if not isinstance(v, str) or not v.strip():
			return False
	return True


def _versiune_buna(v):
	if not isinstance(v, dict):
		return False
	if not build_bun(v.get('build')):
		return False
	if not isinstance(v.get('versiune'), str) or not v.get('versiune'):
		return False
	if not isinstance(v.get('intrari'), list):
		return False
	return True


def _citeste(cale):
	"""Synchronous HDS witness, kept for comparison tools.
	Version list, from newest to oldest. Empty list if file missing or broken. Versions
	and entries missing something are skipped, the rest remain."""
	try:
		with io.open(cale, 'r', encoding='utf-8') as f:
			date = json.load(f)
	except Exception:
		return []
	if not isinstance(date, dict):
		return []
	brute = date.get('versiuni')
	if not isinstance(brute, list):
		return []
	rez = []
	for v in brute:
		if not _versiune_buna(v):
			continue
		rez.append(MappingProxyType({
			'versiune': v['versiune'],
			'build': v['build'],
			'data': v.get('data') if isinstance(v.get('data'), str) else '',
			'intrari': tuple(
				_textele(x) for x in v['intrari'] if _intrare_buna(x)
			),
		}))
	# order in file is already from new to old; we ensure it, so list does not depend on who writes the file
	rez.sort(key=lambda v: cheie_build(v['build']), reverse=True)
	return rez


TERMEN_PROCES = 60.0
MESAJ_MAX = 32768
TRANSFER_MAX = 1024 * 1024 * 1024
_ultimul_proces = {}


def _porneste_proces():
	import subprocess
	import sys
	# sys.executable can be enigma2, being an embedded interpreter.
	interpret = sys.executable if os.name == 'nt' else '/usr/bin/python3'
	cale = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'HdsJurnalVersiuniProces.py')
	optiuni = {'stdin': subprocess.PIPE, 'stdout': subprocess.PIPE, 'stderr': subprocess.DEVNULL}
	if os.name == 'nt':
		optiuni['creationflags'] = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
	return subprocess.Popen([interpret, '-I', '-S', '-B', cale], **optiuni)


def _citeste_proces(cale):
	"""Limited transport on worker. Does not parse source JSON in GUI process.

	A partial catalog is never published. Watchdog closes child even if
	it no longer writes anything; finally closes descriptors and collects it.
	"""
	import struct
	import time
	import uuid
	ident = uuid.uuid4().hex
	proces = _porneste_proces()
	ceas = threading.Timer(TERMEN_PROCES, lambda: proces.kill() if proces.poll() is None else None)
	ceas.daemon = True
	ceas.start()
	transfer = 0
	mesaje = 0
	maxim = 0
	def exact(n):
		brut = bytearray()
		while len(brut) < n:
			fragment = proces.stdout.read(n - len(brut))
			if not fragment:
				raise EOFError('catalog incomplet')
			brut.extend(fragment)
		return brut
	def citeste():
		nonlocal transfer, mesaje, maxim
		n = struct.unpack('!I', exact(4))[0]
		if not 0 < n <= MESAJ_MAX or transfer + n > TRANSFER_MAX:
			raise ValueError('limita protocol')
		transfer += n
		mesaje += 1
		maxim = max(maxim, n)
		mesaj = json.loads(exact(n))
		if not isinstance(mesaj, list) or not mesaj:
			raise ValueError('protocol')
		# Reassembly does not hold GIL for the duration of the entire catalog.
		if mesaje % 16 == 0:
			time.sleep(0)
		return mesaj
	try:
		cerere = json.dumps({'protocol': 1, 'id': ident, 'cale': cale}, ensure_ascii=True).encode('ascii')
		if len(cerere) > 8192:
			raise ValueError('cale prea lunga')
		proces.stdin.write(struct.pack('!I', len(cerere)) + cerere)
		proces.stdin.close()
		prim = citeste()
		if len(prim) != 5 or prim[:3] != ['inceput', 1, ident] or prim[3] != proces.pid:
			raise ValueError('copil nepotrivit')
		rez, v, intrari, x = [], None, None, None
		numar_intrari = 0
		chei = texte = None
		while True:
			m = citeste()
			fel = m[0]
			if fel == 'versiune' and v is None and len(m) == 1:
				v, intrari = {}, []
			elif fel == 'intrare' and v is not None and x is None and len(m) == 1:
				x = {}
			elif fel == 'camp' and v is not None and chei is None and len(m) == 1:
				chei, texte = [], []
			elif (fel == 'valoare' and v is not None and chei is None and len(m) == 3
				and all(isinstance(t, str) and len(t) <= 2048 for t in m[1:])):
				(x if x is not None else v)[m[1]] = m[2]
			elif fel in ('cheie', 'text') and chei is not None and len(m) == 2 and isinstance(m[1], str) and len(m[1]) <= 2048:
				(chei if fel == 'cheie' else texte).append(m[1])
			elif fel == 'sfarsit_camp' and chei is not None and len(m) == 1:
				(x if x is not None else v)[''.join(chei)] = ''.join(texte)
				chei = texte = None
			elif fel == 'sfarsit_intrare' and x is not None and chei is None and len(m) == 1:
				if x.get('fel') not in FELURI or not all(isinstance(x.get(k), str) for k in ('ro', 'en')):
					raise ValueError('intrare incompleta')
				intrari.append(MappingProxyType(x))
				numar_intrari += 1
				x = None
			elif fel == 'sfarsit_versiune' and v is not None and x is None and chei is None and len(m) == 1:
				if set(v) != {'versiune', 'build', 'data'} or not build_bun(v.get('build')):
					raise ValueError('metadate incomplete')
				v['intrari'] = tuple(intrari)
				rez.append(MappingProxyType(v))
				v = intrari = None
			elif (fel == 'gata' and len(m) == 5 and m[1] == ident and v is None
				and m[2] == len(rez) and m[3] == numar_intrari and isinstance(m[4], (int, float))):
				break
			else:
				raise ValueError('ordine protocol')
		if proces.wait(timeout=2) != 0:
			raise RuntimeError('copil cazut')
		if proces.stdout.read(1):
			raise ValueError('date dupa sfarsit')
		semn = tuple(prim[4]) if prim[4] is not None else None
		_ultimul_proces.clear()
		_ultimul_proces.update(pid=proces.pid, mesaje=mesaje, mesaj_max=maxim,
			octeti=transfer, versiuni=m[2], intrari=m[3], durata=m[4], parsari=1)
		return rez, semn
	finally:
		ceas.cancel()
		if proces.poll() is None:
			proces.kill()
		proces.wait()
		for f in (proces.stdin, proces.stdout):
			if not f.closed:
				f.close()



# Only Python data here. Lock is not held during reading/parsing; requests for
# the same path wait for the same preparation. UI handover is separate.
_cache = OrderedDict()
_in_lucru = {}
_lacat = threading.Lock()


def _amprenta(cale):
	try:
		s = os.stat(cale)
		return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
	except OSError:
		return None


def _catalog(cale):
	"""Synchronous read for workers/tools. UI uses pregateste().

	Cache invalidated by file identity, size and times, including on
	deletion or repair. Only the short version list is new at call;
	common entries and texts are immutable, without full copy on UI.
	"""
	while True:
		amprenta = _amprenta(cale)
		with _lacat:
			vechi = _cache.get(cale)
			if vechi is not None and vechi[0] == amprenta:
				_cache.move_to_end(cale)
				return vechi
			asteapta = _in_lucru.get(cale)
			if asteapta is None:
				asteapta = threading.Event()
				_in_lucru[cale] = asteapta
				break
		asteapta.wait()
	try:
		# File can be replaced even during reading. We do not publish old read
		# result under new fingerprint and do not keep expired history on error.
		esecuri = 0
		for _incercare in range(3):
			amprenta = _amprenta(cale)
			try:
				date, semn = _citeste_proces(cale) if amprenta is not None else ([], None)
			except Exception:
				esecuri += 1
				if esecuri >= 2:
					raise
				continue
			if semn == amprenta and _amprenta(cale) == amprenta:
				with _lacat:
					_cache[cale] = (amprenta, tuple(date))
					_cache.move_to_end(cale)
					while len(_cache) > 4:
						_cache.popitem(last=False)
				return amprenta, tuple(date)
		raise RuntimeError('catalog inlocuit repetat')
	finally:
		with _lacat:
			_in_lucru.pop(cale).set()


def versiuni(cale=None):
	"""Synchronous API for tools/workers; UI uses pregateste()."""
	cale = os.path.abspath(cale or _cale_implicita())
	_semn, date = _catalog(cale)
	return [dict(v) for v in date]


class _Snapshot(list):
	def actual(self):
		return _amprenta(self.cale) == self.amprenta


_prima = {}
# pregateste(complet=NOI): the versions from the top of "What's new" (sectiuni()[0]) whole, and none of the older ones
NOI = 'noi'


def _pagina(cale, limba, curent, complet, vazut=None):
	"""Read verified blocks on a worker. Retain only the first page in one language.
	complet: False = the first 24 entries, NOI = the versions not seen yet (vazut, the build remembered by the screen) whole,
	True = everything. lista.partial says that there are more versions than these."""
	import hashlib
	semn = _amprenta(cale)
	index = cale + '.idx'
	indice = _amprenta(index)
	if not semn or not indice or indice[3] < semn[3]:
		return None
	cheie = (semn, indice, limba, curent)
	if not complet:
		retinut = _prima.get(cheie)
		if retinut is not None:
			return retinut
	with open(index, 'r', encoding='utf-8') as f:
		size, meta = json.load(f)
	if size != semn[2]:
		return None
	lista = _Snapshot()
	lista.cale, lista.amprenta = cale, semn
	lista.partial = False
	lista.limba = limba
	with open(cale, 'rb') as f:
		total = 0
		instalate = _instalate(meta, curent)
		cate = len(versiuni_noi(meta, vazut, curent) or instalate[:1]) if complet == NOI else len(instalate)
		for i, v in enumerate(instalate):
			if i >= cate:
				lista.partial = True
				break
			xs = []
			for start, length, digest in v['parts']:
				if not complet and total >= 24:
					lista.partial = True
					break
				f.seek(start)
				block = f.read(length)
				if hashlib.sha256(block).hexdigest() != digest:
					return None
				for x in json.loads(b'[' + block + b']'):
					if _intrare_buna(x):
						xs.append(MappingProxyType({'fel': x['fel'], limba: text(x, limba)}))
						total += 1
			if xs or not v['intrari']:
				lista.append(MappingProxyType(dict(v, total=v['intrari'], intrari=tuple(xs))))
			if lista.partial:
				break
	lista.meta = meta
	if not complet and lista.actual():
		_prima.clear()
		_prima[cheie] = lista
	return lista


def pregateste(publica, cale=None, timer=None, limba=None, curent=None, complet=False, vazut=None):
	"""Started on UI; I/O, parsing and filtering on worker, publica(list, error)
	only from eTimer on UI. Returned object is kept and closed on abandonment.
	No synchronous fallback path when worker cannot be started.
	complet and vazut: see _pagina; an install without the index gives all the versions, whatever is asked.
	"""
	from Components.HdsDateFundal import Citire
	def citeste():
		cale_reala = os.path.abspath(cale or _cale_implicita())
		if limba:
			try:
				pagina = _pagina(cale_reala, limba, curent, complet, vazut)
				if pagina is not None:
					return pagina
			except (OSError, ValueError, TypeError, KeyError, IndexError):
				pass  # Older or incomplete installs still have the original reader.
		semn, date = _catalog(cale_reala)
		lista = _Snapshot(dict(v) for v in date)
		lista.cale, lista.amprenta = cale_reala, semn
		return lista
	def preda(rezultat, eroare):
		if eroare:
			publica(None, eroare)
		elif not rezultat.actual():
			# Replaced after reading, before UI tick: resume without old data.
			cerere.cere()
		else:
			publica(rezultat, None)
	cerere = Citire(citeste, preda, timer=timer)
	cerere.cere()
	return cerere


def versiunea_care_ruleaza(lista=None, curent=None):
	"""Version currently installed: newest in list whose build is not newer than the one
	running. None if build is unknown or list has no suitable version."""
	if lista is None:
		lista = versiuni()
	if curent is None:
		curent = build_curent()
	if not curent or not build_bun(curent):
		return None
	c = cheie_build(curent)
	for v in lista:
		if cheie_build(v['build']) <= c:
			return v
	return None


def _instalate(lista, curent):
	"""Versions in list that are not newer than the running build (all, when build is unknown)."""
	if not curent or not build_bun(curent):
		return list(lista)
	c = cheie_build(curent)
	return [v for v in lista if not cheie_build(v['build']) > c]


def versiuni_noi(lista=None, vazut=None, curent=None):
	"""Versions the user has not seen yet, from newest to oldest. vazut = build remembered
	  in config. Empty, None or broken means new settings (freshly flashed receiver or deleted
	         settings): then only the running version is new, not the whole log from the first version;
	  curent = running build; empty or None means "unknown", and then no top margin is set."""
	if lista is None:
		lista = versiuni()
	if curent is None:
		curent = build_curent()
	instalate = _instalate(lista, curent)
	if vazut and build_bun(vazut):
		# vazut can be 16 digits (remembered by a version up to 0.3.9) and list 19: keys are compared
		cv = cheie_build(vazut)
		return [v for v in instalate if cheie_build(v['build']) > cv]
	return instalate[:1]


def intrari_noi(lista=None, vazut=None, curent=None):
	"""What is new since the last version seen by user: [(version, entry), ...], from newest to
	oldest version, entries in file order. Versions counted as new are chosen by versiuni_noi()."""
	rez = []
	for v in versiuni_noi(lista, vazut, curent):
		for x in v['intrari']:
			rez.append((v, x))
	return rez


def sectiuni(lista=None, vazut=None, curent=None):
	"""The two parts of "What's new" screen (and web page): (top, bottom).
	  top = versions not yet seen; when user has seen them all, the running version;
	  bottom = other installed versions, from newest to oldest (excluding top ones)."""
	if lista is None:
		lista = versiuni()
	if curent is None:
		curent = build_curent()
	instalate = _instalate(lista, curent)
	sus = versiuni_noi(lista, vazut, curent) or instalate[:1]
	builduri = set(v['build'] for v in sus)
	return sus, [v for v in instalate if v['build'] not in builduri]


def numar_intrari_noi(lista=None, vazut=None, curent=None):
	"""How many new entries the user has to see (0 if up to date)."""
	return sum(len(v['intrari']) for v in versiuni_noi(lista, vazut, curent))


def text(intrare, limba='ro'):
	"""Entry text in requested language; if missing, English, then Romanian."""
	if not isinstance(intrare, Mapping):
		return ''
	for cheie in (limba, 'en', 'ro'):
		v = intrare.get(cheie)
		if isinstance(v, str) and v.strip():
			return v
	return ''


def eticheta(fel, limba='ro'):
	"""Group name ("New", "Fixed", "Improved") in requested language."""
	ro, en = ETICHETE.get(fel, ('', ''))
	return ro if limba == 'ro' else en


def eticheta_tradusa(fel):
	"""Type name in interface language (enigma2 translation of Romanian name); on PC the Romanian name."""
	ro = ETICHETE.get(fel, ('', ''))[0]
	if not ro:
		return ''
	try:
		return _(ro)  # noqa: F821
	except NameError:
		return ro


def pe_feluri(intrari):
	"""Entries grouped by type, in order from FELURI: [(type, [entries]), ...]; empty groups do not appear."""
	rez = []
	for fel in FELURI:
		bucata = [x for x in intrari if x.get('fel') == fel]
		if bucata:
			rez.append((fel, bucata))
	return rez


def _config_jurnal():
	"""Log config branch, created on first request. None if not running in UI (PC, tests)."""
	try:
		from Components.config import config, ConfigSubsection, ConfigText
	except Exception:
		return None
	try:
		# hasattr(config, ...) is NOT safe: ConfigSubsection.__getattr__ raises KeyError (not AttributeError)
		# for a missing key, and Python 3's hasattr() only catches AttributeError. Search directly in
		# content.items, as in Components/UsageConfig.py.
		if 'hdsatelit' not in config.content.items:
			config.hdsatelit = ConfigSubsection()
		if 'jurnal' not in config.hdsatelit.content.items:
			config.hdsatelit.jurnal = ConfigSubsection()
		if 'ultimaVazuta' not in config.hdsatelit.jurnal.content.items:
			config.hdsatelit.jurnal.ultimaVazuta = ConfigText(default='', fixed_size=False)
		return config.hdsatelit.jurnal
	except Exception:
		return None


def ultima_vazuta():
	"""Log build last seen by the user; empty string if never seen."""
	jurnal = _config_jurnal()
	if jurnal is None:
		return ''
	try:
		v = jurnal.ultimaVazuta.value or ''
	except Exception:
		return ''
	return v if build_bun(v) else ''


def retine_vazuta(build=None):
	"""Remember that the user has seen the log up to the given build (default, the running one).
	True if saving succeeded."""
	if build is None:
		build = build_curent()
	if not build:
		return False
	jurnal = _config_jurnal()
	if jurnal is None:
		return False
	try:
		from Components.config import configfile
		jurnal.ultimaVazuta.value = build
		jurnal.ultimaVazuta.save()
		# .save() only moves the value to memory; without configfile.save(), a power pull would show the log a
		# second time (this is how it is written in other image screens).
		configfile.save()
		return True
	except Exception:
		return False

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['versiuni'])
