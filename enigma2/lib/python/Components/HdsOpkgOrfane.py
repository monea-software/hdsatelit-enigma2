# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Repararea intrarilor externe fara fisiere, numai sub lacatul opkg."""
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


def _cale(radacina, cale):
	return os.path.join(radacina, cale.lstrip('/'))


def selecteaza(date, fisiere_info, protejate=()):
	"""Pastreaza exact octetii celorlalte strofe; o singura urma info opreste scoaterea."""
	bucati = re.split(br'(\r?\n[ \t]*\r?\n)', date)
	rez, scoase = [], []
	for i, bloc in enumerate(bucati):
		if i % 2:
			rez.append(bloc)
			continue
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
		candidat = bool(_NUME.fullmatch(nume)) and nume not in protejate and 'hds' not in nume
		candidat = candidat and campuri.get(b'status', b'').split() == [b'install', b'ok', b'half-installed']
		candidat = candidat and not any(k in campuri for k in (b'conffiles', b'essential', b'protected'))
		if candidat and not any(n.startswith(nume + '.') or n == nume for n in fisiere_info):
			scoase.append(nume)
		else:
			rez.append(bloc)
	return b''.join(rez), scoase


def repara(radacina='/', status_file='/var/lib/opkg/status', info_dir='/var/lib/opkg/info',
		protejat=(), lacate=('/run/opkg.lock', '/var/run/opkg.lock')):
	"""O copie privata, apoi replace atomic; lacatul si metadatele sunt reverificate inainte de scriere.

	Nicio configurare, script sau fisier al extensiei nu este citit ori sters.
	"""
	import fcntl
	status = _cale(radacina, status_file)
	info = _cale(radacina, info_dir)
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
		st = os.lstat(status)
		if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_STATUS:
			raise OSError('status opkg invalid')
		with open(status, 'rb') as f:
			date = f.read(MAX_STATUS + 1)
		if len(date) > MAX_STATUS:
			raise OSError('status opkg prea mare')
		fisiere_info = sorted(os.listdir(info))  # Nu tratam un director inaccesibil ca lista goala.
		nou, scoase = selecteaza(date, fisiere_info, protejat)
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
