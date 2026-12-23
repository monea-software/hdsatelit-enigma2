# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Repair stale package records and shared /tmp ownership under the opkg lock."""
import contextlib
import os
import re
import stat
import tempfile
import threading

_NUME = re.compile(r'enigma2-plugin-(?:extensions|systemplugins|skins)-[a-z0-9][a-z0-9+.\-]{0,100}\Z')
_CAMP = re.compile(br'^([A-Za-z][A-Za-z0-9-]*):[ \t]*(.*)$', re.M)
MAX_STATUS = 16 * 1024 * 1024
_REPARA = threading.Lock()
# Flags that opkg writes on a request it could not finish; "hold" is the user's choice and is never touched.
_STEAGURI_CERERE = frozenset((b'ok', b'prefer', b'user'))


def cerere_neterminata(stare):
	"""Status words of a package that opkg was asked to install, but never installed. A local IPK leaves "install prefer
	not-installed"; a feed package leaves "install ok not-installed" when its dependency was installed and its own download
	failed (LOT22125, AS386). libsolv takes both as one more job of every later command."""
	return len(stare) == 3 and stare[0] == b'install' and stare[2] == b'not-installed' and \
		set(stare[1].split(b',')) <= _STEAGURI_CERERE


def _cale(radacina, cale):
	return os.path.join(radacina, cale.lstrip('/'))


def selecteaza(date, fisiere_info, protejate=(), cereri=None, blocaje=None):
	"""Preserve unrelated records byte for byte, including any with info files."""
	bucati = re.split(br'(\r?\n[ \t]*\r?\n)', date)
	rez, scoase = [], []
	for i in range(0, len(bucati), 2):
		bloc = bucati[i]
		campuri = {}
		for key, value in _CAMP.findall(bloc):
			key = key.lower()
			if key in campuri:
				campuri = {}
				break
			campuri[key] = value.strip()
		try:
			nume = campuri.get(b'package', b'').decode('ascii')
		except UnicodeError:
			nume = ''
		stare = campuri.get(b'status', b'').split()
		if cereri is None:
			candidat = bool(_NUME.fullmatch(nume)) and 'hds' not in nume and stare == [b'install', b'ok', b'half-installed']
		else:
			# A failed install may leave a pending request, with no files installed.
			candidat = False
			if cerere_neterminata(stare):
				if nume in cereri:
					candidat = not cereri[nume] or campuri.get(b'version') == cereri[nume].encode('utf-8')
				elif blocaje and _NUME.fullmatch(nume) and 'hds' not in nume:
					# Rebuild the solver ID under the lock. Never split hyphenated names or revisions.
					ident = b'%s-%s.%s' % (campuri[b'package'], campuri.get(b'version', b''), campuri.get(b'architecture', b''))
					dep = blocaje.get(ident)
					if dep:
						candidat = any(d.split()[:1] == [dep] for d in re.split(br'[,|]', campuri.get(b'depends', b'')))
		candidat = candidat and nume not in protejate
		candidat = candidat and not any(k in campuri for k in (b'conffiles', b'essential', b'protected'))
		if candidat and not any(n.startswith(nume + '.') or n == nume for n in fisiere_info):
			scoase.append(nume)
		else:
			rez.extend(bucati[i:i + 2])
	return b''.join(rez), scoase


_FARA_SURSA = re.compile(r'^\s*(?:error:\s*|\*\s*)?(?:get_pkg_url:\s*)?Package ([a-z0-9][a-z0-9+.-]*) is not available from any configured src\.?\s*$')


def fara_sursa(linii, cerute):
	"""Only the unwanted packages that opkg tried to fetch without a source."""
	return {m.group(1): '' for linie in linii if (m := _FARA_SURSA.match(linie)) and m.group(1) not in cerute}


_LIPSA = re.compile(r'^\s*- nothing provides (\S+)(?: [<>=]+ \S+)? needed by (\S+)\s*$')
_RENUNTA = re.compile(r'^\s*- do not ask to install (\S+)\s*$')


def cereri_blocate(linii):
	"""Require both the dependency error and libsolv's matching request to drop."""
	lipsa, renunta = {}, set()
	for linie in linii:
		m = _LIPSA.match(linie)
		if m:
			lipsa[m[2]] = m[1]
		elif (m := _RENUNTA.match(linie)):
			renunta.add(m[1])
	return {n.encode(): lipsa[n].encode() for n in renunta if n in lipsa}


def curata_cereri(radacina, cereri, jurnal, blocaje=None, protejate=()):
	"""After opkg exits, leave the original error in place if cleanup fails."""
	if not cereri and not blocaje:
		return []
	try:
		try:
			from Components import HdsPachete as P
		except ImportError:
			import HdsPachete as P
		c = P.citeste_configurarea(radacina)
		cereri = {n: v for n, v in cereri.items() if P.nume_valid(n)}
		scoase = repara(radacina, c.status_file, c.info_dir, protejat=protejate, cereri=cereri, blocaje=blocaje,
			lacate=(c.lock_file, '/run/opkg.lock', '/var/run/opkg.lock'))
		if scoase:
			P.invalideaza_pentru_opkg()
			jurnal('opkg status: cereri de instalare esuate scoase: ' + ', '.join(scoase))
		return scoase
	except (ImportError, OSError, ValueError) as e:
		jurnal('opkg status: curatarea cererilor a esuat: ' + type(e).__name__)
		return []


@contextlib.contextmanager
def _sub_lacat(radacina, lacate):
	import fcntl
	with contextlib.ExitStack() as stack:
		if not _REPARA.acquire(False):
			raise OSError('reparatie opkg deja in curs')
		stack.callback(_REPARA.release)
		inodes = set()
		for cale in lacate:
			fd = os.open(_cale(radacina, cale), os.O_RDWR | os.O_CREAT, 0o600)
			stack.callback(os.close, fd)
			st = os.fstat(fd)
			identitate = st.st_dev, st.st_ino
			if identitate in inodes:
				continue
			inodes.add(identitate)
			fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
		yield


_TMP_ROW = re.compile(br'/tmp/?(?:[ \t]+[0-7]{5,7})?[ \t]*\r?\n?')
_verificat = None


def _semn(radacina):
	return tuple((s.st_dev, s.st_ino, s.st_ctime_ns) for s in (
		os.stat(_cale(radacina, '/var/lib/opkg/status')), os.stat(_cale(radacina, '/var/lib/opkg/info'))))


def verifica_tmp(radacina='/', doar_semn=False):
	"""In probe mode only report pending work. Repair on the worker, never replacing a live /tmp."""
	global _verificat
	tmp = _cale(radacina, '/tmp')
	try:
		try:
			tinta = os.readlink(tmp)
		except FileNotFoundError:
			tinta = 'var/volatile/tmp'
			if not os.path.isdir(_cale(radacina, tinta)):
				return False
			if doar_semn:
				return True
			os.symlink(tinta, tmp)
			print('[opkg] restored /tmp -> var/volatile/tmp')
		except OSError:
			return False
		if tinta not in ('var/volatile/tmp', '/var/volatile/tmp'):
			return False
		semn = radacina, _semn(radacina)
		if semn == _verificat:
			return False
		if doar_semn:
			return True
		# Only base-files may own the system link. Never change files staged below it.
		with os.scandir(_cale(radacina, '/var/lib/opkg/info')) as liste:
			for item in liste:
				if item.name.endswith('.list') and item.name != 'base-files.list' and item.is_file(follow_symlinks=False):
					_curata_lista(radacina, item.path)
		# A concurrent install (or our own rename) causes one more pass at the next check.
		_verificat = semn
	except (OSError, ImportError) as e:
		if not isinstance(e, FileNotFoundError):
			print('[opkg] /tmp guard deferred:', e)
	return False


def _curata_lista(radacina, cale):
	fd = os.open(cale, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
	with os.fdopen(fd, 'rb') as f:
		st = os.fstat(fd)
		if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
			return
		# Stream large manifests. Only take the lock for a confirmed match.
		if any(_TMP_ROW.fullmatch(line) for line in f if line.startswith(b'/tmp')):
			_rescrie_lista(radacina, cale, f, st)


def _rescrie_lista(radacina, cale, sursa, st):
	with _sub_lacat(radacina, ('/run/opkg.lock',)):
		fd, copie = tempfile.mkstemp(prefix='.hds-list-', dir=os.path.dirname(cale))
		try:
			with os.fdopen(fd, 'wb') as f:
				sursa.seek(0)
				f.writelines(line for line in sursa if not _TMP_ROW.fullmatch(line))
				f.flush()
				os.fchown(fd, st.st_uid, st.st_gid)
				os.fchmod(fd, stat.S_IMODE(st.st_mode))
				os.fsync(fd)
			acum = os.lstat(cale)
			if (st.st_dev, st.st_ino, st.st_ctime_ns, st.st_size) != (
					acum.st_dev, acum.st_ino, acum.st_ctime_ns, acum.st_size):
				raise OSError('package list changed during /tmp repair')
			os.replace(copie, cale)
			copie = None
		finally:
			if copie is not None:
				os.unlink(copie)


def repara(radacina='/', status_file='/var/lib/opkg/status', info_dir='/var/lib/opkg/info',
		protejat=(), lacate=('/run/opkg.lock', '/var/run/opkg.lock'), cereri=None, blocaje=None):
	"""Keep a private copy and recheck metadata before replacing status atomically.

	No configuration, script or file of the extension is read or deleted. cereri: failed install requests to drop.
	"""
	status = _cale(radacina, status_file)
	info = _cale(radacina, info_dir)
	with _sub_lacat(radacina, lacate):
		st = os.lstat(status)
		if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_STATUS:
			raise OSError('status opkg invalid')
		with open(status, 'rb') as f:
			date = f.read(MAX_STATUS + 1)
		if len(date) > MAX_STATUS:
			raise OSError('status opkg prea mare')
		fisiere_info = sorted(os.listdir(info))  # We do not treat an inaccessible directory as an empty list.
		nou, scoase = selecteaza(date, fisiere_info, protejat, cereri, blocaje)
		if not scoase:
			return []
		dosar = os.path.dirname(status)
		copie_fd, copie = tempfile.mkstemp(prefix='status.hds-inainte-', dir=dosar)
		with os.fdopen(copie_fd, 'wb') as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		fd, temporar = tempfile.mkstemp(prefix='.status-hds-', dir=dosar)
		try:
			with os.fdopen(fd, 'wb') as f:
				f.write(nou)
				f.flush()
				os.fsync(f.fileno())
				os.fchown(f.fileno(), st.st_uid, st.st_gid)
				os.fchmod(f.fileno(), stat.S_IMODE(st.st_mode))
			with open(status, 'rb') as f:
				if f.read(MAX_STATUS + 1) != date:
					raise OSError('status opkg schimbat in timpul reparatiei')
			acum = os.lstat(status)
			if (acum.st_dev, acum.st_ino, acum.st_mtime_ns) != (st.st_dev, st.st_ino, st.st_mtime_ns):
				raise OSError('identitatea status opkg s-a schimbat')
			if sorted(os.listdir(info)) != fisiere_info:
				raise OSError('metadatele opkg s-au schimbat in timpul reparatiei')
			os.replace(temporar, status)
			folder = os.open(dosar, os.O_RDONLY | os.O_DIRECTORY)
			try:
				os.fsync(folder)
			finally:
				os.close(folder)
		finally:
			if os.path.exists(temporar):
				os.unlink(temporar)
		return scoase
