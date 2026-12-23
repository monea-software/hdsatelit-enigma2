# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPachetePornire: Python packages that the interface startup depends on and their protection during installation (0.7.5, CTU, TODO 15.11 07:08).
#
# Why (Ustym 4K PRO, report 340957, 0.7.4): a foreign package installed with opkg replaced the image's python3-attrs and twisted.
# enigma2 crashed at every startup in "import e2reactor" (mytest.py) with attr.exceptions.UnannotatedAttributeError (an old version
# of attrs, without the deferred annotations from Python 3.14), and safe mode didn't help: it crashes before plugins. A package
# written only in Python has no .so modules, so the refusal for another Python (HdsPython2.alt_python) doesn't catch it.
#
# Here:
#   - PACHETE_PORNIRE and PREFIXE_PORNIRE: packages without which mytest.py does not pass twisted's import (Python, attrs,
#     twisted and their dependencies, as in the image manifest). The same list is in tools/hds-actualizare-intrerupta.py
#     (the program imports nothing from enigma2); test_ctu_lista_pornire_075 test compares them.
#   - verify(path): an .ipk that would replace one of them, installed now, is refused (Components/HdsExtensiiLucru.py,
#     From file tab on TV and web page, and foreign source packages after download, with their dependencies): name same
#       package name, but the file is not the one from the HD Satelit feed lists (sum SHA256 different); replaces
#       another name, with Replaces, Provides or Conflicts on one of them; files another
#       name, with a file that belongs to one of them (/var/lib/opkg/info/<package>.list). A new package
#     (python3-foo, requested by a plugin) is not stopped: only the startup packages installed now are protected.
#
# Only standard library and nothing from enigma2 at load: PC tests use it directly. Nothing is unpacked to
# disk and nothing is run from the package.

import gzip
import hashlib
import io
import os
import tarfile

PACHETE_PORNIRE = frozenset((
	'python3', 'python3-core', 'python3-attrs', 'python3-automat', 'python3-cffi', 'python3-constantly',
	'python3-cryptography', 'python3-hyperlink', 'python3-idna', 'python3-incremental', 'python3-pyasn1',
	'python3-pyasn1-modules', 'python3-pyopenssl', 'python3-service-identity', 'python3-six', 'python3-typing-extensions',
	'python3-zopeinterface',
))
PREFIXE_PORNIRE = ('python3-twisted', 'libpython3')

STATUS = '/var/lib/opkg/status'
INFO = '/var/lib/opkg/info'
LISTE = '/var/lib/opkg/lists'
DOSAR_CONF = '/etc/opkg'
# HD Satelit sources: /etc/opkg/hdsatelit-feed.conf (image) and the other hdsatelit-*.conf (additions, drivers)
PREFIX_CONF = 'hdsatelit'

_AR = b'!<arch>\n'
_MAXIM_CONTROL = 1 << 20
_MAXIM_MEMBRI = 200000


def al_pornirii(nume):
	"""True for a package that interface startup depends on"""
	return isinstance(nume, str) and (nume in PACHETE_PORNIRE or nume.startswith(PREFIXE_PORNIRE))


def _cale(radacina, cale):
	return os.path.join(radacina or '/', cale.lstrip('/'))


# ---------------------------------------------------------------- the .ipk file

class _Bucata(object):
	"""a piece of an open file, read line by line (tarfile in stream mode), without being copied into memory"""

	def __init__(self, fh, inceput, marime):
		self.fh = fh
		self.ramas = marime
		fh.seek(inceput)

	def read(self, n=-1):
		if self.ramas <= 0:
			return b''
		if n is None or n < 0 or n > self.ramas:
			n = self.ramas
		date = self.fh.read(n)
		self.ramas -= len(date)
		return date


def _membri_ar(fh):
	"""[(name, start, size)] of an .ipk in ar format"""
	rez = []
	fh.seek(len(_AR))
	for _k in range(16):
		antet = fh.read(60)
		if len(antet) < 60:
			break
		nume = antet[:16].strip().rstrip(b'/').decode('ascii', 'replace')
		try:
			marime = int(antet[48:58].strip() or b'0')
		except ValueError:
			break
		rez.append((nume, fh.tell(), marime))
		fh.seek(marime + (marime % 2), 1)
	return rez


def _control(text):
	d = {}
	cheie = None
	for rand in text.splitlines():
		if rand[:1] in (' ', '\t'):
			continue
		k, semn, v = rand.partition(':')
		if semn and k.strip():
			cheie = k.strip().lower()
			d[cheie] = v.strip()
		elif not rand.strip() and cheie:
			break
	return d


def _din_tar(t, control):
	"""(control, files) from the tar archive opened in stream mode"""
	fisiere = []
	ctrl = {}
	for n, m in enumerate(t):
		if n > _MAXIM_MEMBRI:
			break
		nume = '/' + m.name.lstrip('./')
		if control:
			if m.isfile() and nume == '/control' and m.size <= _MAXIM_CONTROL:
				f = t.extractfile(m)
				if f is not None:
					ctrl = _control(f.read().decode('utf-8', 'replace'))
					break
		elif not m.isdir() and nume != '/':
			fisiere.append(nume)
	return ctrl, fisiere


def citeste_ipk(cale):
	""".ipk control file: control fields with lowercase keys and file paths (no directories), with /
	prefix; ({}, []) if unreadable"""
	control, fisiere = {}, []
	try:
		with open(cale, 'rb') as fh:
			if fh.read(8) != _AR:
				# Legacy opkg-build: a tar.gz containing control.tar.gz and data.tar.gz
				fh.seek(0)
				with tarfile.open(fileobj=fh, mode='r:*') as t:
					for m in t:
						if m.isfile() and m.name.lstrip('./').startswith(('control.tar', 'data.tar')):
							f = t.extractfile(m)
							if f is None:
								continue
							with tarfile.open(fileobj=io.BytesIO(f.read()), mode='r:*') as s:
								if m.name.lstrip('./').startswith('control.tar'):
									control = _din_tar(s, True)[0]
								else:
									fisiere = _din_tar(s, False)[1]
				return control, fisiere
			for nume, inceput, marime in _membri_ar(fh):
				if nume.startswith('control.tar') and 0 < marime <= _MAXIM_CONTROL:
					with tarfile.open(fileobj=_Bucata(fh, inceput, marime), mode='r|*') as t:
						control = _din_tar(t, True)[0]
				elif nume.startswith('data.tar') and marime > 0:
					with tarfile.open(fileobj=_Bucata(fh, inceput, marime), mode='r|*') as t:
						fisiere = _din_tar(t, False)[1]
	except (tarfile.TarError, OSError, EOFError, ValueError, LookupError, MemoryError) as e:
		print('[HdsPachetePornire] %s nu se poate citi: %s' % (os.path.basename(cale or ''), e))
	except Exception as e:  # lzma, zlib, zstd: decompression module errors
		print('[HdsPachetePornire] %s nu se poate citi: %s' % (os.path.basename(cale or ''), e))
	return control, fisiere


# ---------------------------------------------------------------- ce e instalat

def instalate(radacina='/'):
	"""{name: version} of installed packages (opkg status)."""
	rez = {}
	try:
		with open(_cale(radacina, STATUS), 'r', encoding='utf-8', errors='replace') as f:
			text = f.read()
	except (IOError, OSError):
		return rez
	for strofa in text.split('\n\n'):
		d = _control(strofa)
		st = d.get('status', '').split()
		if d.get('package') and 'installed' in st and 'not-installed' not in st:
			rez[d['package']] = d.get('version', '')
	return rez


def fisiere_pornire(radacina='/', inst=None):
	"""{path: package} of installed boot package files"""
	rez = {}
	for nume in sorted(inst if inst is not None else instalate(radacina)):
		if not al_pornirii(nume):
			continue
		try:
			with open(_cale(radacina, '%s/%s.list' % (INFO, nume)), 'r', encoding='utf-8', errors='replace') as f:
				for rand in f:
					c = rand.rstrip('\n').split('\t', 1)[0].strip()
					if c.startswith('/'):
						rez.setdefault(c, nume)
		except (IOError, OSError):
			pass
	return rez


def sume_feed(radacina='/'):
	"""SHA256 sums of packages from downloaded HD Satelit source lists (/etc/opkg/hdsatelit*.conf)"""
	sume = set()
	try:
		confuri = sorted(n for n in os.listdir(_cale(radacina, DOSAR_CONF)) if n.startswith(PREFIX_CONF) and
			n.endswith('.conf'))
	except OSError:
		return sume
	for n in confuri:
		try:
			with open(_cale(radacina, '%s/%s' % (DOSAR_CONF, n)), 'r', encoding='utf-8', errors='replace') as f:
				surse = [r.split()[1] for r in f if r.split()[:1] in (['src'], ['src/gz']) and len(r.split()) >= 3]
		except (IOError, OSError):
			continue
		for s in surse:
			for cand in (s, s + '.gz'):
				cale = _cale(radacina, '%s/%s' % (LISTE, cand))
				if not os.path.isfile(cale):
					continue
				try:
					deschide = gzip.open if cand.endswith('.gz') else open
					with deschide(cale, 'rt', encoding='utf-8', errors='replace') as f:
						for rand in f:
							if rand.startswith('SHA256sum:'):
								sume.add(rand.split(':', 1)[1].strip().lower())
				except (IOError, OSError, EOFError, ValueError):
					pass
				break
	return sume


def _sha256(cale):
	h = hashlib.sha256()
	with open(cale, 'rb') as f:
		while True:
			b = f.read(1 << 16)
			if not b:
				break
			h.update(b)
	return h.hexdigest()


def _nume_din(camp):
	"""Names from a Depends/Replaces/Provides/Conflicts field (without versions and alternatives)"""
	rez = []
	for parte in (camp or '').replace('|', ',').split(','):
		n = parte.strip().split(' ', 1)[0].split('(', 1)[0].strip()
		if n:
			rez.append(n)
	return rez


# ---------------------------------------------------------------- the decision

def verifica(cale, radacina='/', inst=None, sume=None):
	"""None when the package does not affect boot packages, otherwise {type, package, version, replaced, installed,
	file} (type: name, replaces, or files; see header)"""
	inst = instalate(radacina) if inst is None else inst
	pazite = dict((n, v) for n, v in inst.items() if al_pornirii(n))
	if not pazite:
		return None
	control, fisiere = citeste_ipk(cale)
	nume = control.get('package', '')
	versiune = control.get('version', '')

	def al_nostru():
		try:
			return _sha256(cale) in (sume_feed(radacina) if sume is None else sume)
		except (IOError, OSError):
			return False

	rez = {'pachet': nume, 'versiune': versiune, 'fisier': ''}
	if nume in pazite:
		if al_nostru():
			return None
		rez.update(fel='nume', inlocuit=nume, instalata=pazite[nume])
		return rez
	for camp in ('replaces', 'provides', 'conflicts'):
		for n in _nume_din(control.get(camp)):
			if n in pazite and n != nume:
				if al_nostru():
					return None
				rez.update(fel='inlocuieste', inlocuit=n, instalata=pazite[n])
				return rez
	if fisiere:
		ale_lor = fisiere_pornire(radacina, pazite)
		for f in fisiere:
			p = ale_lor.get(f)
			if p and p != nume:
				if al_nostru():
					return None
				rez.update(fel='fisiere', inlocuit=p, instalata=pazite[p], fisier=f)
				return rez
	return None
