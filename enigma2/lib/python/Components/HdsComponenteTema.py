# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Keeps components requested by theme XMLs during package changes.

Does not import or change theme code. Local copy covers sources removed by
opkg at upgrade/remove and compiled files cleaned by postrm. New files win.
"""
import ast
import copy
import fnmatch
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET

COMPONENTE = '/usr/lib/enigma2/python/Components'
COPII = '/var/lib/hds-componente-tema'
_NUME = re.compile(r'^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*$', re.ASCII)
_SCHEMA_REFERINTE = 1
_MAXIM_CACHE = 4 * 1024 * 1024
_MAXIM_INTRARI = 1024
_MAXIM_XML = 512
_CHEIE_CACHE = re.compile(r'^(xml|py):[0-9a-f]{64}$')


def _sir_cache(value):
	return type(value) is str and len(value) <= 65536


def _rezultat_cache(fel, value):
	"""Strict validation of summaries; no tree or executable object."""
	if fel == 'xml':
		if type(value) is not dict or set(value) != {'refs', 'include'}:
			return False
		refs, include = value['refs'], value['include']
		return (type(refs) is list and len(refs) <= 8192 and
			all(type(r) is list and len(r) == 2 and r[0] in ('Converter', 'Renderer') and
				_sir_cache(r[1]) for r in refs) and
			type(include) is list and len(include) <= 8192 and all(_sir_cache(n) for n in include))
	if fel != 'py' or type(value) is not list or len(value) > 8192:
		return False
	for r in value:
		if (type(r) is not list or len(r) != 4 or r[0] not in ('import', 'from') or
			type(r[1]) is not int or not 0 <= r[1] <= 4096 or not _sir_cache(r[2]) or
			type(r[3]) is not list or not 1 <= len(r[3]) <= 4096 or not all(_sir_cache(n) for n in r[3])):
			return False
		if r[0] == 'import' and (r[1] != 0 or r[2] != ''):
			return False
	return True


class _CacheReferinte:
	"""Results based on content; source file is read in full at every request."""
	def __init__(self, radacina):
		self.cale = _cale(radacina, COPII + '/referinte.json')
		self.intrari = {}
		self.schimbat = False
		try:
			with open(self.cale, 'rb') as f:
				continut = io.BytesIO()
				ramas = _MAXIM_CACHE + 1
				while ramas:
					bloc = f.read(min(65536, ramas))
					if not bloc:
						break
					continut.write(bloc)
					ramas -= len(bloc)
				date = continut.getvalue()
				continut.close()
			if len(date) > _MAXIM_CACHE:
				return
			date = json.loads(date)
			if (type(date) is not dict or set(date) != {'schema', 'sha256', 'intrari'} or
				type(date['schema']) is not int or date['schema'] != _SCHEMA_REFERINTE or
				type(date['sha256']) is not str or not re.fullmatch(r'[0-9a-f]{64}', date['sha256']) or
				type(date['intrari']) is not dict or len(date['intrari']) > _MAXIM_INTRARI):
				return
			xml = 0
			for cheie, value in date['intrari'].items():
				if type(cheie) is not str or not _CHEIE_CACHE.fullmatch(cheie):
					return
				fel = cheie.partition(':')[0]
				xml += fel == 'xml'
				if xml > _MAXIM_XML or not _rezultat_cache(fel, value):
					return
			continut = json.dumps(date['intrari'], ensure_ascii=True, separators=(',', ':')).encode('utf-8')
			if hashlib.sha256(continut).hexdigest() != date['sha256']:
				return
			self.intrari = date['intrari']
		except (OSError, ValueError, UnicodeError, TypeError, RecursionError):
			pass

	def citeste(self, fel, continut, parseaza):
		cheie = fel + ':' + hashlib.sha256(continut).hexdigest()
		if cheie in self.intrari:
			value = self.intrari.pop(cheie)
			self.intrari[cheie] = value
			return copy.deepcopy(value)
		value = parseaza(continut)
		if _rezultat_cache(fel, value):
			self.intrari[cheie] = copy.deepcopy(value)
			self.schimbat = True
			while len(self.intrari) > _MAXIM_INTRARI:
				self.intrari.pop(next(iter(self.intrari)))
			while sum(k.startswith('xml:') for k in self.intrari) > _MAXIM_XML:
				self.intrari.pop(next(k for k in self.intrari if k.startswith('xml:')))
		return value

	def scrie(self):
		if not self.schimbat:
			return
		temporar = None
		try:
			# Encoding only once per input, with exact byte ceiling.
			inceput = '{"schema":%d,"sha256":"%s","intrari":{' % (_SCHEMA_REFERINTE, '0' * 64)
			marime, parti = len(inceput) + 2, []
			for cheie, value in reversed(tuple(self.intrari.items())):
				fragment = (json.dumps(cheie) + ':' + json.dumps(value, ensure_ascii=True,
					separators=(',', ':'))).encode('utf-8')
				cost = len(fragment) + bool(parti)
				if marime + cost <= _MAXIM_CACHE:
					parti.append(fragment)
					marime += cost
			intrari = b'{' + b','.join(reversed(parti)) + b'}'
			inceput = '{"schema":%d,"sha256":"%s","intrari":' % (
				_SCHEMA_REFERINTE, hashlib.sha256(intrari).hexdigest())
			continut = inceput.encode('ascii') + intrari + b'}'
			baza = os.path.dirname(self.cale)
			os.makedirs(baza, mode=0o700, exist_ok=True)
			fd, temporar = tempfile.mkstemp(prefix='.referinte-', dir=baza)
			with os.fdopen(fd, 'wb') as f:
				os.chmod(temporar, 0o600)
				f.write(continut)
				f.flush()
				os.fsync(f.fileno())
			os.replace(temporar, self.cale)
			temporar = None
		except (OSError, ValueError, UnicodeError, TypeError, RecursionError):
			pass
		finally:
			if temporar is not None:
				try:
					os.unlink(temporar)
				except OSError:
					pass


def _xml_referinte(continut):
	rez = {'refs': [], 'include': []}
	for el in ET.parse(io.BytesIO(continut)).getroot().iter():
		if el.tag == 'convert' and el.get('type'):
			rez['refs'].append(['Converter', el.get('type').strip()])
		if el.get('render'):
			rez['refs'].append(['Renderer', el.get('render').strip()])
		if el.tag == 'include' and el.get('filename'):
			rez['include'].append(el.get('filename'))
	return rez


def lipsaDinExtensie(cai, radacina='/'):
	"""Check plugin XML against installed components without loading plugin code."""
	import stat
	import sys
	from importlib.machinery import EXTENSION_SUFFIXES
	prefix = '/usr/lib/enigma2/python/Plugins/'
	limita = 1024 * 1024
	cerute = set()
	for cale in cai:
		if not cale.startswith(prefix) or not cale.endswith('.xml') or '..' in cale.split('/'):
			continue
		try:
			fisier = _cale(radacina, cale)
			st = os.stat(fisier)
			if not stat.S_ISREG(st.st_mode) or st.st_size > limita:
				continue
			with open(fisier, 'rb') as f:
				xml = f.read(limita + 1)
			if len(xml) <= limita and b'<widget' in xml:
				cerute.update((fel, nume) for fel, nume in _xml_referinte(xml)['refs'] if nume.isidentifier())
		except (OSError, ET.ParseError, ValueError, LookupError):
			continue

	# The image also provides virtual modules. Check the live registry and the
	# filesystem anew after each installation, not the skin's startup cache.
	virtuale = getattr(sys.modules.get('Components.Converter'), '_NUME', {})
	sufixe = ['.py', '.pyc', '.so', '/__init__.py', '/__init__.pyc'] + EXTENSION_SUFFIXES
	for fel, nume in sorted(cerute):
		pachet = 'Components.' + fel
		if nume in virtuale.get(pachet, ()):
			continue
		baza = _cale(radacina, COMPONENTE + '/' + fel + '/' + nume)
		if not any(os.path.isfile(baza + ext) for ext in sufixe):
			yield pachet + '.' + nume


def _python_importuri(continut):
	text = continut.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
	rez = []
	for el in ast.walk(ast.parse(text)):
		if isinstance(el, ast.Import):
			rez.append(['import', 0, '', [a.name for a in el.names]])
		elif isinstance(el, ast.ImportFrom):
			rez.append(['from', el.level, el.module or '', [a.name for a in el.names]])
	return rez


def _cale(radacina, cale):
	return os.path.join(radacina, cale.lstrip('/')) if radacina != '/' else cale


def referinte(radacina='/'):
	"""{(Converter|Renderer, name)}; None if inventory cannot be complete.

	All themes, including unselected ones and links to a disk. Includes
	with other names are also read; real identity stops cycles.
	"""
	radacina = radacina or '/'
	cache = _CacheReferinte(radacina)
	coada, vazute, directoare = [], set(), set()
	def eroare(e):
		raise e
	try:
		for baza, sablon in (('/etc/enigma2', 'skin_user*.xml'), ('/usr/share/enigma2', 'skin*.xml')):
			loc = _cale(radacina, baza)
			if not os.path.exists(loc):
				continue
			for dosar, sub, fisiere in os.walk(loc, followlinks=True, onerror=eroare):
				real = os.path.realpath(dosar)
				if real in directoare:
					sub[:] = []
					continue
				directoare.add(real)
				coada.extend(os.path.join(dosar, n) for n in fisiere if fnmatch.fnmatchcase(n, sablon))
		rez = set()
		while coada:
			cale = coada.pop()
			real = os.path.realpath(cale)
			if real in vazute:
				continue
			vazute.add(real)
			with open(cale, 'rb') as f:
				date = cache.citeste('xml', f.read(), _xml_referinte)
			rez.update(tuple(r) for r in date['refs'])
			for nume in date['include']:
				inc = _cale(radacina, nume) if nume.startswith('/') else os.path.join(os.path.dirname(cale), nume)
				# Include-ul se rezolva in contextul actual, chiar la continut identic.
				if os.path.isfile(inc):
					coada.append(inc)
		return _dependinte(rez, radacina, cache)
	except (OSError, ET.ParseError, ValueError):
		# No component is declared unused based on an incomplete read.
		return None
	finally:
		cache.scrie()


def componenta(cale):
	"""Identity of a .py/.pyc/.pyo/.py2 from common theme folders."""
	prefix = COMPONENTE + '/'
	if not cale.startswith(prefix):
		return None
	parti = cale[len(prefix):].split('/')
	if len(parti) < 2 or parti[0] not in ('Converter', 'Renderer'):
		return None
	if '__pycache__' in parti:
		if parti[-2] != '__pycache__' or not parti[-1].endswith(('.pyc', '.pyo')):
			return None
		parti = parti[:-2] + [parti[-1].split('.')[0] + '.pyc']
	nume, ext = os.path.splitext(parti[-1])
	if ext == '.so':
		nume = nume.split('.')[0]
	nume = '.'.join(parti[1:-1] + [nume])
	if ext not in ('.py', '.pyc', '.pyo', '.py2', '.so') or not _NUME.fullmatch(nume):
		return None
	return parti[0], nume


def _inventar(radacina):
	rez = {}
	baza = _cale(radacina, COMPONENTE)
	for fel in ('Converter', 'Renderer'):
		loc = os.path.join(baza, fel)
		if not os.path.isdir(loc):
			continue
		def eroare(e):
			raise e
		for dosar, sub, fisiere in os.walk(loc, onerror=eroare):
			for n in fisiere:
				p = os.path.join(dosar, n)
				rel = os.path.relpath(p, baza).replace(os.sep, '/')
				c = componenta(COMPONENTE + '/' + rel)
				if c:
					rez.setdefault(c, []).append(rel)
	return rez


def _dependinte(refs, radacina, cache=None):
	"""Local imports read statically; no theme module is executed."""
	cache = cache if cache is not None else _CacheReferinte(radacina)
	inv = _inventar(radacina)
	coada, vazute = list(refs), set()
	def adauga(fel, nume):
		prefix = 'Components.' + fel + '.'
		if nume.startswith(prefix):
			nume = nume[len(prefix):]
		if (fel, nume) not in inv and (fel, nume + '.__init__') in inv:
			nume += '.__init__'
		if (fel, nume) in inv and (fel, nume) not in refs:
			refs.add((fel, nume))
			coada.append((fel, nume))
	while coada:
		fel, nume = coada.pop()
		if (fel, nume) in vazute:
			continue
		vazute.add((fel, nume))
		parti = nume.split('.')
		for i in range(1, len(parti)):
			adauga(fel, '.'.join(parti[:i] + ['__init__']))
		surse = [r for r in inv.get((fel, nume), ()) if r.endswith('.py')]
		if not surse:
			if (fel, nume) in inv:
				return None  # dependencies of a compiled-only module cannot be read statically
			continue
		try:
			with open(_cale(radacina, COMPONENTE + '/' + surse[0]), 'rb') as f:
				importuri = cache.citeste('py', f.read(), _python_importuri)
		except (SyntaxError, UnicodeError):
			return None
		for tip_import, nivel, modul, nume_importate in importuri:
			if tip_import == 'import':
				cerute = list(nume_importate)
			else:
				mod = modul
				if nivel:
					mod = '.'.join(parti[:-nivel] + ([mod] if mod else []))
				cerute = [mod] + [mod + '.' + n if mod else n for n in nume_importate]
			for cerut in cerute:
				for tip in ('Converter', 'Renderer'):
					adauga(tip, cerut)
				adauga(fel, '.'.join(parti[:-1] + [cerut]))
	return refs


def folosita(cale, refs):
	c = componenta(cale)
	return c is not None and (refs is None or c in refs)


def salveaza(radacina='/', dosar=None):
	"""Copy of used components; None when there is nothing to keep.

	Copy errors reach the caller: a mutation does not start with an incomplete copy.
	"""
	radacina = radacina or '/'
	refs = referinte(radacina)
	grupuri = [f for c, f in _inventar(radacina).items() if refs is None or c in refs]
	if not grupuri:
		return None
	if dosar is None:
		baza = _cale(radacina, COPII)
		os.makedirs(baza, mode=0o700, exist_ok=True)
		dosar = tempfile.mkdtemp(prefix='opkg-', dir=baza)
		try:
			return _copiaza(grupuri, dosar, radacina)
		except BaseException:
			# EXD2212A: a partial copy must not keep the last free space of a full flash.
			shutil.rmtree(dosar, ignore_errors=True)
			raise
	return _copiaza(grupuri, dosar, radacina)


def _copiaza(grupuri, dosar, radacina):
	os.makedirs(dosar, mode=0o700, exist_ok=True)
	lista = []
	manifest = os.path.join(dosar, 'lista.json')
	if os.path.isfile(manifest):
		with open(manifest, encoding='utf-8') as f:
			lista = json.load(f)
	for fisiere in grupuri:
		for rel in fisiere:
			p = _cale(radacina, COMPONENTE + '/' + rel)
			dest = os.path.join(dosar, rel)
			# Multiple scripts of the same transaction do not lose the initial copy.
			if not os.path.exists(dest):
				os.makedirs(os.path.dirname(dest), exist_ok=True)
				shutil.copy2(p, dest)
			if rel not in lista:
				lista.append(rel)
	with open(manifest, 'w', encoding='utf-8') as f:
		json.dump(lista, f)
	return dosar


def restaureaza(dosar, radacina='/'):
	"""Restores only missing components; a new source does not receive old compiled files."""
	if not dosar:
		return []
	with open(os.path.join(dosar, 'lista.json'), encoding='utf-8') as f:
		lista = json.load(f)
	puse, existente = [], set()
	for c, fisiere in _inventar(radacina).items():
		for rel in fisiere:
			if rel.endswith('.py') or rel not in lista:
				existente.add(c)
				break
			with open(_cale(radacina, COMPONENTE + '/' + rel), 'rb') as f, open(os.path.join(dosar, rel), 'rb') as vechi:
				if f.read() != vechi.read():
					existente.add(c)
					break
	for rel in lista:
		if componenta(COMPONENTE + '/' + rel) in existente:
			continue
		dest = _cale(radacina, COMPONENTE + '/' + rel)
		if os.path.lexists(dest):
			continue
		os.makedirs(os.path.dirname(dest), exist_ok=True)
		shutil.copy2(os.path.join(dosar, rel), dest)
		puse.append(rel)
	shutil.rmtree(dosar)
	return puse


def pachet_inainte(nume):
	if not re.fullmatch(r'[a-z0-9][a-z0-9+.\-]*', nume):
		raise ValueError('Nume de pachet nevalid')
	# Recovers an interrupted operation before starting a new copy.
	pachet_dupa(nume)
	return salveaza(dosar=COPII + '/' + nume)


def pachet_dupa(nume):
	if not re.fullmatch(r'[a-z0-9][a-z0-9+.\-]*', nume):
		raise ValueError('Nume de pachet nevalid')
	dosar = COPII + '/' + nume
	if os.path.isfile(dosar + '/lista.json'):
		return restaureaza(dosar)


if __name__ == '__main__':
	import sys
	{'inainte': pachet_inainte, 'dupa': pachet_dupa}[sys.argv[1]](sys.argv[2])
