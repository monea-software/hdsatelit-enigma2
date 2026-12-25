# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""opkg rewrites its package list (/var/lib/opkg/status) in place, at its end: a power cut then leaves it empty or cut, and nothing can be
installed any more. Here opkg works on a list beside it, moved over the good one in one step after everything is on the flash. Cut at any
moment before, the good list is whole and says what was there before.

	lista = ListaAlaturata(jurnal=write_a_row)
	cod = subprocess.call(['opkg'] + lista.incepe() + ['install', ...])
	lista.incheie(cod)

The same object for both; incheie() always, whatever the code. Rules and cases: LEGE.txt. Python 3.7, standard library only."""
import glob
import os
import threading
import time

try:
	import fcntl
except ImportError:		# tests on the PC
	fcntl = None

CONFIGURARI = '/etc/opkg/*.conf'		# what opkg reads by itself, in this order (the first dest is the default one)
STATUS = '/var/lib/opkg/status'
LACAT = '/run/opkg.lock'		# of opkg 0.10
COADA = '.hds-noua'
DOSAR_CONF = '/tmp'
REZERVA = 1024 * 1024		# left free beside the new list
ASTEPTARE_LACAT_S = 600
ASTEPTARE_DISC_S = 60


def omorat(cod):
	"""subprocess gives -signal, the console of enigma2 and the shell 128 + signal; opkg itself ends with 0 or 255"""
	return cod is None or cod < 0 or 128 < cod <= 192


def strofe(date):
	"""[(name, text)] of a whole list, None for one that does not read whole"""
	if date and not date.endswith(b'\n\n'):
		return None
	rez = []
	for text in date.split(b'\n\n'):
		if not text.strip():
			continue
		campuri = dict((r.split(b':', 1) + [b''])[:2] for r in text.strip(b'\n').split(b'\n') if r[:1] not in (b' ', b'\t'))
		if not campuri.get(b'Package', b'').strip() or b'Version' not in campuri or len(campuri.get(b'Status', b'').split()) != 3:
			return None
		rez.append((campuri[b'Package'].strip(), text.strip(b'\n')))
	return rez


def _citeste(cale):
	try:
		with open(cale, 'rb') as f:
			return f.read()
	except (IOError, OSError):
		return None


def _pe_disc(cale):
	"""fsync of a file or a folder"""
	dosar = os.path.isdir(cale)
	if dosar and fcntl is None:
		return
	fd = os.open(cale, os.O_RDONLY if dosar else os.O_RDWR)
	try:
		os.fsync(fd)
	finally:
		os.close(fd)


def _discul(dosar):
	"""Everything written on the disk of this folder (the info/*.list and the files of the packages too). syncfs waits only for this disk;
	os.sync, without it, for all of them, a dead network share included, so not longer than ASTEPTARE_DISC_S."""
	try:
		import ctypes
		fd = os.open(dosar, os.O_RDONLY)
		try:
			if ctypes.CDLL(None, use_errno=True).syncfs(fd) == 0:
				return True
		finally:
			os.close(fd)
	except Exception:
		pass
	if not hasattr(os, 'sync'):
		return True
	fir = threading.Thread(target=os.sync)
	fir.daemon = True
	fir.start()
	fir.join(ASTEPTARE_DISC_S)
	return not fir.is_alive()


class ListaAlaturata(object):
	_nr = 0

	def __init__(self, radacina='', conf=None, jurnal=None):
		"""radacina: only for the tests on the PC. conf: the files of `-f`, if the command had its own ones; without it, those opkg reads"""
		self.r = radacina.rstrip('/')
		self.conf = conf
		self.jurnal = jurnal or (lambda rand: None)
		self.liste, self.cale_conf, self.lacat = [], None, None

	# ------------------------------------------------------------ before opkg

	def incepe(self):
		"""-> ['-f', the settings with the list beside], or [] (those of `conf`): opkg works as until now, in place"""
		ca_azi = [x for f in self.conf or () for x in ('-f', f)]
		if self.liste:
			return ca_azi
		if not self._ia_lacatul(2):
			self.jurnal('lista alaturata: alt opkg lucreaza')		# ours will say it too, as until now
			return ca_azi
		try:
			randuri, status, dosare = self._configurarea()
			for d in dosare:
				self._copiaza((self.r + d.rstrip('/') + status) if self.r else (d.rstrip('/') + status))
			if not self.liste:
				raise OSError('nicio lista')
			ListaAlaturata._nr += 1
			self.cale_conf = os.path.join(self.r + DOSAR_CONF, 'hds-opkg-%d-%d.conf' % (os.getpid(), ListaAlaturata._nr))
			with open(self.cale_conf, 'w') as f:
				f.write('\n'.join(randuri + ['option status_file %s%s' % (status, COADA)]) + '\n')
			return ['-f', self.cale_conf]
		except (IOError, OSError, ValueError) as e:
			self.jurnal('lista alaturata: nu se poate (%s); opkg lucreaza ca pana acum' % e)
			self._curata()
			return ca_azi
		finally:
			self._lasa_lacatul()

	def _configurarea(self):
		"""(rows without status_file, its value, the folders of the dests, the default one first)"""
		randuri, status, dosare = [], None, []
		for cale in self.conf or sorted(glob.glob(self.r + CONFIGURARI)):
			with open(cale, 'r', encoding='utf-8', errors='surrogateescape') as f:
				for rand in f.read().splitlines():
					p = rand.split()
					if p[:2] == ['option', 'status_file']:
						status = status or p[2].strip('"')		# opkg keeps the first one
						continue
					if p[:1] == ['dest'] and len(p) > 2 and p[2] not in dosare:
						dosare.append(p[2])
					randuri.append(rand)
		return randuri, status or STATUS, dosare or ['/']

	def _copiaza(self, cale):
		"""One list per dest: the name in the settings is the same for all of them"""
		if os.path.islink(cale):
			raise OSError('%s e o legatura' % cale)
		date = _citeste(cale)
		noua = cale + COADA
		if date is None and not os.path.isdir(os.path.dirname(cale)):
			return self.liste.append([cale, noua, b'', None])		# a stick that is not there: opkg makes the folder and an empty list
		f = open(noua, 'a+b')		# never cut before it is known that nobody uses it
		try:
			if fcntl is not None:
				fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
		except (IOError, OSError):
			f.close()
			raise OSError('o alta instalare nu s-a incheiat')
		self.liste.append([cale, noua, date or b'', f])
		f.truncate(0)
		if date is None:
			return
		if hasattr(os, 'statvfs'):
			v = os.statvfs(os.path.dirname(cale))
			if v.f_bavail * v.f_frsize < len(date) + REZERVA:
				raise OSError('loc putin langa %s' % cale)
		f.write(date)
		f.flush()

	# ------------------------------------------------------------ after opkg

	def incheie(self, cod):
		"""-> True: the list of now is the one opkg has left (or it had nothing to change)"""
		if not self.liste:
			return True		# in place, as until now
		if omorat(cod):
			self.jurnal('lista alaturata: opkg a fost oprit (cod %s); ramane lista dinainte' % cod)
			self._curata()
			return False
		noi = []
		for nr, (cale, noua, veche, f) in enumerate(self.liste):
			date = _citeste(noua) or b''
			if date == veche:
				continue
			# the last package of a stick may go; the list of the receiver is never empty
			if not strofe(date) and not (nr and cod == 0 and not date):
				self.jurnal('lista alaturata: %s nu se citeste intreaga; ramane lista dinainte' % noua)
				self._curata()
				return False
			noi.append((cale, noua, veche, date, f))
		if noi and not self._ia_lacatul(ASTEPTARE_LACAT_S):
			self.jurnal('lista alaturata: alt opkg lucreaza de %d s; nu mai astept' % ASTEPTARE_LACAT_S)
		bine = True
		try:
			for dosar in sorted(set(os.path.dirname(x[0]) for x in noi)):
				if not _discul(dosar):
					self.jurnal('lista alaturata: discul nu a terminat in %d s' % ASTEPTARE_DISC_S)
			for cale, noua, veche, date, f in noi:		# the default dest first: what is on the stick needs what is inside
				acum = _citeste(cale) or b''
				if acum != veche:
					self._uneste(cale, noua, veche, date, acum)
				if fcntl is None and f:
					f.close()
				_pe_disc(noua)
				os.replace(noua, cale)
				_pe_disc(os.path.dirname(cale))
		except (IOError, OSError) as e:
			self.jurnal('lista alaturata: nu s-a mutat (%s); ramane lista dinainte' % e)
			bine = False
		finally:
			self._lasa_lacatul()
			self._curata()
		return bine

	def _uneste(self, cale, noua, veche, date, acum):
		"""Another opkg (SSH, the script of a plugin) wrote the good list meanwhile: what ours has changed goes over what is there now"""
		inainte, ale_mele, rez = dict(strofe(veche) or ()), dict(strofe(date)), strofe(acum)
		if rez is None:
			return self.jurnal('lista alaturata: %s de acum nu e intreaga; se pune cea noua' % cale)
		rez = dict(rez)
		for nume in set(inainte) | set(ale_mele):
			if ale_mele.get(nume) != inainte.get(nume):
				rez.pop(nume, None)
				if nume in ale_mele:
					rez[nume] = ale_mele[nume]
		self.jurnal('lista alaturata: alt opkg a schimbat lista intre timp; schimbarile s-au unit')
		with open(noua, 'wb') as f:
			f.write(b''.join(rez[n] + b'\n\n' for n in sorted(rez)))

	# ------------------------------------------------------------ small things

	def _curata(self):
		for _cale, noua, _veche, f in self.liste:
			try:
				# only the file that is ours: after the move the name is free for the next one
				if os.path.exists(noua) and (fcntl is None or not f or os.fstat(f.fileno()).st_ino == os.stat(noua).st_ino):
					if fcntl is None and f:
						f.close()
					os.unlink(noua)
			except OSError:
				pass
			if f:
				f.close()
		if self.cale_conf:
			try:
				os.unlink(self.cale_conf)
			except OSError:
				pass
		self.liste, self.cale_conf = [], None

	def _ia_lacatul(self, secunde):
		"""The lock of opkg, so that nobody writes the list while it is read or moved. Never held while our opkg runs"""
		if fcntl is None:
			return True
		sfarsit = time.monotonic() + secunde
		while True:
			fd = None
			try:
				fd = os.open(self.r + LACAT, os.O_RDWR | os.O_CREAT, 0o644)
				fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
				self.lacat = fd
				return True
			except (IOError, OSError):
				if fd is not None:
					os.close(fd)
			if time.monotonic() >= sfarsit:
				return False
			time.sleep(0.2)

	def _lasa_lacatul(self):
		if self.lacat is not None:
			os.close(self.lacat)
			self.lacat = None


def ramasa(radacina='', status=STATUS):
	"""At the start of the receiver: True when the last opkg was cut. The good list is the old one; what is left of the new one goes away"""
	cale = radacina.rstrip('/') + status + COADA
	try:
		with open(cale, 'rb') as f:
			if fcntl is not None:
				fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)		# refused: it works right now
		os.unlink(cale)
		return True
	except (IOError, OSError):
		return False
