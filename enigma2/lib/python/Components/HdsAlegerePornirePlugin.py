# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Alegerea pornirii se confirma numai dupa salvarea intreaga pe disc."""
import builtins
from contextvars import ContextVar
import errno
from functools import wraps
import os
import re
import stat
import sys
import tempfile
import threading

_MODUL = 'Plugins.Extensions.OpenMultiboot.OMBManagerList'
_context = ContextVar('hds_alegere_pornire', default=None)
_cautator = [None]


class _SalvareEsuata(Exception):

	def __init__(self, cauza, cale):
		super().__init__(str(cauza))
		self.cauza, self.cale = cauza, cale


class _Scriere:
	"""Fisier temporar pe acelasi volum; tinta ramane intacta pana la close reusit."""
	def __init__(self, cale):
		self.cale, self.temporar, self.fisier, self.inchis = cale, None, None, False
		fd = None
		try:
			try:
				vechi = os.lstat(cale)
			except FileNotFoundError:
				vechi = None
			if vechi is not None and not stat.S_ISREG(vechi.st_mode):
				raise OSError(errno.EINVAL, 'Tinta alegerii nu este un fisier obisnuit', cale)
			fd, self.temporar = tempfile.mkstemp(prefix='.hds-nextboot-', dir=os.path.dirname(cale))
			if vechi is not None:
				if hasattr(os, 'fchmod'):
					os.fchmod(fd, stat.S_IMODE(vechi.st_mode))
				else:
					os.chmod(self.temporar, stat.S_IMODE(vechi.st_mode))
				if hasattr(os, 'fchown'):
					acum = os.fstat(fd)
					if (acum.st_uid, acum.st_gid) != (vechi.st_uid, vechi.st_gid):
						os.fchown(fd, vechi.st_uid, vechi.st_gid)
			self.fisier = os.fdopen(fd, 'w')
			fd = None
		except BaseException as exc:
			if fd is not None:
				os.close(fd)
			self.anuleaza()
			if isinstance(exc, OSError):
				raise _SalvareEsuata(exc, cale) from exc
			raise

	def anuleaza(self):
		self.inchis = True
		if self.fisier is not None:
			try:
				self.fisier.close()
			except OSError:
				pass
		if self.temporar is not None:
			try:
				os.unlink(self.temporar)
			except OSError:
				pass

	def write(self, text):
		try:
			return self.fisier.write(text)
		except OSError as exc:
			self.anuleaza()
			raise _SalvareEsuata(exc, self.cale) from exc

	def close(self):
		if self.inchis:
			return
		try:
			self.fisier.flush()
			os.fsync(self.fisier.fileno())
			self.fisier.close()
			os.replace(self.temporar, self.cale)
			self.inchis = True
		except OSError as exc:
			self.anuleaza()
			raise _SalvareEsuata(exc, self.cale) from exc

	def __enter__(self):
		return self

	def __exit__(self, tip, valoare, stiva):
		if tip is None:
			self.close()
		else:
			self.anuleaza()
		return False


def _tinta(cale, director):
	try:
		cale = os.fsdecode(cale)
		return os.path.isabs(cale) and os.path.realpath(os.path.dirname(cale)) == director and \
			(os.path.basename(cale) == '.nextboot' or re.fullmatch(r'\.[A-Za-z0-9][A-Za-z0-9_.-]{0,63}-nextboot', os.path.basename(cale)) is not None)
	except (TypeError, ValueError):
		return False


def _deschide(cale, mode='r', *args, **kwargs):
	context = _context.get()
	if context is not None and mode == 'w' and not args and not kwargs and _tinta(cale, context[0]):
		fisier = _Scriere(os.fsdecode(cale))
		context[1].append(fisier)
		return fisier
	return builtins.open(cale, mode, *args, **kwargs)


def _anunta(ecran, eroare):
	numar = eroare.cauza.errno
	if numar in (errno.ENOSPC, errno.EDQUOT):
		motiv = _('Spațiul sau numărul de fișiere disponibile pe volum s-a epuizat. Eliberați spațiu, apoi alegeți din nou imaginea.')
	elif numar == errno.EROFS:
		motiv = _('Volumul este disponibil numai pentru citire. Verificați volumul înainte de a încerca din nou.')
	elif numar in (errno.EACCES, errno.EPERM):
		motiv = _('Nu există drept de scriere în dosarul alegerii.')
	else:
		motiv = _('Verificați discul și dosarul alegerii înainte de a încerca din nou.')
	text = _('Nu am putut salva alegerea pentru următoarea pornire.') + '\n' + motiv + '\n' + \
		_('Alegerea anterioară a rămas păstrată. Receptorul nu a fost repornit.')
	print('[HdsAlegerePornirePlugin] salvare nereusita, errno=%s; alegerea anterioara pastrata.' % numar)
	try:
		from Screens.MessageBox import MessageBox
		ecran.session.open(MessageBox, text, type=MessageBox.TYPE_ERROR, timeout=0)
	except Exception as exc:
		print('[HdsAlegerePornirePlugin] mesaj indisponibil: %s' % type(exc).__name__)


def _dupaImport(modul):
	cls = getattr(modul, 'OMBManagerList', None)
	original = getattr(cls, 'confirmNextbootCB', None)
	if not isinstance(cls, type) or cls.__module__ != _MODUL or not callable(original) or \
			not callable(getattr(cls, 'confirmRebootCB', None)):
		return False
	if getattr(original, 'hdsAlegereIntreaga', False):
		return True
	if getattr(original, '__globals__', None) is not vars(modul):
		return False
	if vars(modul).get('open', builtins.open) is not builtins.open:
		return False

	@wraps(original)
	def confirma(self, *args, **kwargs):
		director = getattr(self, 'data_dir', None)
		if not isinstance(director, str) or not os.path.isabs(director):
			return original(self, *args, **kwargs)
		fisiere = []
		token = _context.set((os.path.realpath(director), fisiere))
		try:
			return original(self, *args, **kwargs)
		except _SalvareEsuata as exc:
			_anunta(self, exc)
			return None
		finally:
			_context.reset(token)
			for fisier in fisiere:
				if not fisier.inchis:
					fisier.anuleaza()

	confirma.hdsAlegereIntreaga = True
	modul.open = _deschide
	cls.confirmNextbootCB = confirma
	return True


class _Incarcator:
	def __init__(self, original):
		self.original = original

	def __getattr__(self, nume):
		return getattr(self.original, nume)

	def create_module(self, spec):
		return self.original.create_module(spec) if hasattr(self.original, 'create_module') else None

	def exec_module(self, modul):
		self.original.exec_module(modul)
		_dupaImport(modul)


class _Cautator:
	def __init__(self):
		self.radacina, self.local = None, threading.local()

	def find_spec(self, nume, cale=None, tinta=None):
		if nume != _MODUL or self.radacina is None or getattr(self.local, 'activ', False):
			return None
		self.local.activ = True
		try:
			for finder in tuple(sys.meta_path):
				if finder is self or not hasattr(finder, 'find_spec'):
					continue
				spec = finder.find_spec(nume, cale, tinta)
				if spec is not None:
					origin, loader = getattr(spec, 'origin', None), getattr(spec, 'loader', None)
					if isinstance(origin, str) and origin.endswith(('.py', '.pyc')) and \
							os.path.realpath(os.path.dirname(origin)) == os.path.realpath(self.radacina) and \
							loader is not None and hasattr(loader, 'exec_module') and hasattr(loader, 'get_code'):
						spec.loader = _Incarcator(loader)
						return spec
		finally:
			self.local.activ = False
		return None


def pregateste(categorie, nume, cale):
	if (categorie, nume) != ('Extensions', 'OpenMultiboot') or not isinstance(cale, str) or not os.path.isabs(cale) or \
			not cale.replace('\\', '/').rstrip('/').endswith('/Plugins/Extensions/OpenMultiboot'):
		return False
	if _cautator[0] is None:
		_cautator[0] = _Cautator()
	_cautator[0].radacina = cale
	if _cautator[0] not in sys.meta_path:
		sys.meta_path.insert(0, _cautator[0])
	modul = sys.modules.get(_MODUL)
	if modul is not None and os.path.realpath(os.path.dirname(getattr(modul, '__file__', ''))) == os.path.realpath(cale):
		_dupaImport(modul)
	return True
