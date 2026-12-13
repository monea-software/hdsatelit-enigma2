# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Conservarea surselor originale verificate, fara importul extensiei.

Arhivele raman pachete externe originale. Nu descarcam adresa mobila a
autorului drept substitut pentru o versiune. Numai amprentele fixate aici
pot furniza sursa; fisierele extensiei nu sunt rescrise.
"""
import hashlib
import os
import stat
import tarfile
import tempfile


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


BAZA = 'usr/lib/enigma2/python/Plugins/Extensions/EsIPTVPlayer'
PACHET = 'enigma2-plugin-extensions-es-iptvplayer'
ARHIVA = '17349dac2594effcdf9be043a80a3ac182cfb96138bcb532f63d1f0dd65e5a3a'
SURSA = '264d837b79aac5428cdf37381f9c62d60ec49b0fb96311b583bc0c3307d6ac68'
FISIERE = {
	'plugin.so': '7517bdaed360224e8e5f79dda92e6da6d51d1b8640ae8adc615ea9d75db4bf16',
	'mainhub.py': '022df9fb9749db5b8ebba5f518740657948b599db6dd8df7a5db46c86a5b0be9',
	'esbridge.py': 'c0f4aea36d40b4c96083f4aeed5d749362b7deea50da300320a55d61fef9602a',
	'screens.py': '389aa9b6960f5e2f17079a19ff1908a4f2e1bd9c36b7bf764bc9cad9429df393',
	'engine.py': '6e7c2753e02fc78b3d833cf505a1aff2dd03d52dc83972f86a07b62490bfbe42',
	'version.txt': '1523e9e982ff804c6d979e1bb2c6f3d7bae35307e8ce458bffc0d12a442b98da',
}
STOC = 'var/lib/hdsatelit/surse-extensii'
MAX_FISIER = 4 * 1024 * 1024
MAX_ARHIVA = 8 * 1024 * 1024


def _sha(date):
	return hashlib.sha256(date).hexdigest()


def _cale(radacina, relativa, creare=False):
	"""Nicio componenta symlink, inclusiv inaintea unui fisier inca absent."""
	radacina = os.path.abspath(radacina)
	parti = relativa.split('/')
	if any(p in ('', '.', '..') or '\\' in p or ':' in p for p in parti):
		raise ValueError('cale relativa nevalida')
	cale = radacina
	for i, p in enumerate(parti):
		cale = os.path.join(cale, p)
		try:
			s = os.lstat(cale)
		except FileNotFoundError:
			if creare and i < len(parti) - 1:
				os.mkdir(cale, 0o700)
				_sincronDosar(os.path.dirname(cale))
				continue
			# Verificam si restul numelui, chiar daca parintele lipseste.
			continue
		if stat.S_ISLNK(s.st_mode) or (i < len(parti)-1 and not stat.S_ISDIR(s.st_mode)):
			raise ValueError('legatura sau parinte nevalid')
	return cale


def _citeste(cale, maxim=MAX_FISIER, legaturi=1):
	flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
	with os.fdopen(os.open(cale, flags), 'rb') as f:
		s = os.fstat(f.fileno())
		if not stat.S_ISREG(s.st_mode) or s.st_nlink != legaturi or s.st_size > maxim:
			raise ValueError('fisier nevalid')
		date = f.read(maxim+1)
		if len(date) > maxim:
			raise ValueError('fisier prea mare')
		return date


def _elf(date):
	if len(date) < 52 or date[:4] != b'\x7fELF' or date[4] not in (1, 2) or date[5] not in (1, 2) or date[6] != 1:
		return None
	marime = 52 if date[4] == 1 else 64
	ordine = 'little' if date[5] == 1 else 'big'
	off = 40 if date[4] == 1 else 52
	masina = int.from_bytes(date[18:20], ordine)
	if len(date) < marime or int.from_bytes(date[20:24], ordine) != 1 or not masina or \
			int.from_bytes(date[off:off+2], ordine) != marime:
		return None
	return date[4], date[5], masina


def _proces():
	try:
		with open('/proc/self/exe', 'rb') as f:
			return _elf(f.read(64))
	except OSError:
		return None


def _sincronDosar(cale):
	# Windows nu permite deschiderea directoarelor; pe receptor fsync este obligatoriu.
	if os.name == 'nt':
		return
	fd = os.open(cale, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
	try:
		os.fsync(fd)
	finally:
		os.close(fd)


def _recupereazaLegatura(cale, prefix):
	"""Moarte dupa link si inainte de unlink: retrage numai geamanul nostru.

	Un hardlink strain, un fisier diferit sau mai multe legaturi raman refuzate.
	"""
	try:
		s = os.lstat(cale)
	except FileNotFoundError:
		return
	if not stat.S_ISREG(s.st_mode) or s.st_nlink != 2:
		return
	gemeni = []
	with os.scandir(os.path.dirname(cale)) as intrari:
		for e in intrari:
			if e.name.startswith(prefix):
				st = os.lstat(e.path)
				if stat.S_ISREG(st.st_mode) and (st.st_dev, st.st_ino) == (s.st_dev, s.st_ino):
					gemeni.append(e.path)
	if len(gemeni) == 1 and _sha(_citeste(cale, legaturi=2)) == SURSA:
		os.unlink(gemeni[0])
		_sincronDosar(os.path.dirname(cale))


def _sursaArhiva(cale):
	date = _citeste(cale, MAX_ARHIVA)
	if _sha(date) != ARHIVA:
		raise ValueError('SHA arhiva diferit')
	# Citim chiar octetii verificati; fara extractall si fara executie.
	import io
	with tarfile.open(fileobj=io.BytesIO(date), mode='r:gz') as t:
		vazute, total, sursa = set(), 0, None
		for m in t:
			n = m.name.rstrip('/')
			parti = n.split('/')
			if n in vazute or any(p in ('', '.', '..') or '\\' in p or ':' in p for p in parti) or \
					(not m.isfile() and not m.isdir()):
				raise ValueError('membru arhiva nevalid')
			vazute.add(n)
			total += m.size
			if len(vazute) > 10000 or total > 64*1024*1024:
				raise ValueError('arhiva prea mare')
			if n == BAZA+'/plugin.py':
				if not m.isfile() or m.size > MAX_FISIER:
					raise ValueError('sursa arhiva nevalida')
				sursa = t.extractfile(m).read(MAX_FISIER+1)
		if sursa is None or _sha(sursa) != SURSA:
			raise ValueError('sursa originala absenta sau diferita')
		return sursa


class Conservare:
	"""Un singur fisier publicat prin link atomic, cu pregatire durabila reluabila.

	Pregatirea nu schimba extensia. La eroare de publicare retragem numai
	linkul creat de noi; sursa pregatita ramane pentru recuperare.
	"""
	def __init__(self, radacina='/'):
		self.radacina = radacina
		self.pregatita = None

	def _sursa(self):
		return _cale(self.radacina, BAZA+'/plugin.py')

	def _stage(self):
		return _cale(self.radacina, STOC+'/'+SURSA+'.py', creare=True)

	def _salveaza(self, date):
		if _sha(date) != SURSA:
			raise ValueError('SHA sursa diferit')
		cale = self._stage()
		_recupereazaLegatura(cale, '.sursa-')
		if os.path.lexists(cale):
			if _sha(_citeste(cale)) != SURSA:
				raise ValueError('copia sursei este diferita')
			self.pregatita = cale
			return
		fd, tmp = tempfile.mkstemp(prefix='.sursa-', dir=os.path.dirname(cale))
		try:
			with os.fdopen(fd, 'wb') as f:
				f.write(date)
				f.flush()
				os.fsync(f.fileno())
			os.chmod(tmp, 0o600)
			# Nu suprascriem o copie concurenta.
			os.link(tmp, cale)
			os.unlink(tmp)
			_sincronDosar(os.path.dirname(cale))
			self.pregatita = cale
		finally:
			if os.path.lexists(tmp):
				os.unlink(tmp)

	def pregateste(self):
		stage = self._stage()
		_recupereazaLegatura(stage, '.sursa-')
		if os.path.lexists(stage):
			if _sha(_citeste(stage)) != SURSA:
				raise ValueError('copia sursei este diferita')
			self.pregatita = stage
		_recupereazaLegatura(self._sursa(), '.hds-sursa-')
		try:
			date = _citeste(self._sursa())
		except FileNotFoundError:
			date = None
		if date is not None and _sha(date) == SURSA:
			self._salveaza(date)
			return
		# Instalatorul autorului poate sterge si arhiva din /tmp.
		# Copia verificata trebuie sa existe inainte de pornirea lui.
		for relativa in ('var/cache/hdsatelit/extensii-originale/'+ARHIVA+'.tar.gz', 'tmp/es-iptvplayer.tar.gz'):
			cale = _cale(self.radacina, relativa)
			if os.path.lexists(cale):
				self._salveaza(_sursaArhiva(cale))
				return

	def incheie(self, oprit=False):
		if oprit and self.pregatita is None:
			return ''
		binar = _cale(self.radacina, BAZA+'/plugin.so')
		try:
			date = _citeste(binar)
		except FileNotFoundError:
			return ''
		elf, proces = _elf(date), _proces()
		if elf is None or proces is None or elf == proces:
			return ''
		if _sha(date) != FISIERE['plugin.so']:
			return _t('Binarul incompatibil nu are o sursă originală verificată pentru această versiune.')
		for nume, sha in FISIERE.items():
			if _sha(_citeste(_cale(self.radacina, BAZA+'/'+nume))) != sha:
				return _t('Componentele extensiei au versiuni diferite. Sursa nu a fost înlocuită.')
		tinta = self._sursa()
		_recupereazaLegatura(tinta, '.hds-sursa-')
		if os.path.lexists(tinta):
			if _sha(_citeste(tinta)) == SURSA:
				return ''
			return _t('Sursa existentă este diferită de originalul verificat. Fișierul a fost păstrat.')
		stage = self._stage()
		_recupereazaLegatura(stage, '.sursa-')
		if not os.path.lexists(stage):
			for relativa in ('var/cache/hdsatelit/extensii-originale/'+ARHIVA+'.tar.gz', 'tmp/es-iptvplayer.tar.gz'):
				cale = _cale(self.radacina, relativa)
				if os.path.lexists(cale):
					self._salveaza(_sursaArhiva(cale))
					break
		if not os.path.lexists(stage):
			return _t('Lipsește sursa originală verificată a extensiei EsIPTVPlayer 1.1. Binarul a fost păstrat.')
		date = _citeste(stage)
		if _sha(date) != SURSA:
			raise ValueError('copia sursei este diferita')
		# Stage si destinatia pot fi pe volume diferite: pregatim in directorul tinta.
		fd, tmp = tempfile.mkstemp(prefix='.hds-sursa-', dir=os.path.dirname(tinta))
		publicat = False
		try:
			with os.fdopen(fd, 'wb') as f:
				f.write(date)
				f.flush()
				os.fsync(f.fileno())
			os.chmod(tmp, 0o644)
			# Revalidare dupa I/O, inaintea singurei scrieri in extensie.
			for nume, sha in FISIERE.items():
				if _sha(_citeste(_cale(self.radacina, BAZA+'/'+nume))) != sha:
					raise ValueError('componente schimbate in timpul pregatirii')
			self._sursa()
			os.link(tmp, tinta)
			publicat = True
			_sincronDosar(os.path.dirname(tinta))
		except BaseException:
			if publicat and os.path.samefile(tmp, tinta):
				os.unlink(tinta)
				_sincronDosar(os.path.dirname(tinta))
			raise
		finally:
			os.unlink(tmp)
		return ''
