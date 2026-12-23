# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Skins (enigma2-plugin-skins-* packages) are installed as in OE-Alliance images, using --force-overwrite: some provide a
file already present in the image (e.g., Components/Converter/genre.py or Components/Renderer/Pixmap.py), and without the
option, opkg rejects the skin. The image must remain intact after removing the skin.

What opkg does (measured on the test receiver, opkg 0.10.0, 12.11.2026): with --force-overwrite, the file becomes the
skin's (its row disappears from <info>/enigma2-hdsatelit.list and appears in the skin's list), and upon skin removal,
opkg deletes it. Therefore, before installation, image files provided by the skin are copied here, along with their
row from the image package list; after any opkg operation in Extensions and at every interface boot (refa), those no
longer held by any package are restored:
- the skin still holds them: they remain its own;
- the image package holds them again (e.g., after an image update): the copy is no longer needed and is deleted;
- another package holds them (another skin installed on top): the copy moves to that package and is restored when it is also removed;
- no one holds them (skin removed, from Extensions, another panel, or command line): the file and the row from the image
  package list are restored. Skin files
that belonged to another skin are not copied (the image copy, if it exists, stays with the previous skin)."""

import json
import os
import shutil
import stat
import tarfile
import zlib

try:
	from Components import HdsPachete as P
except ImportError:          # PC tests
	import HdsPachete as P

PREFIX = 'enigma2-plugin-skins-'
OPTIUNI_INSTALARE = ('--force-overwrite',)
OPTIUNI_REINSTALARE = ('--force-reinstall',)  # only for an already registered skin
OPTIUNI_ACTUALIZARE = ('--force-overwrite',)
DOSAR = '/var/lib/hds-teme-suprascrise'   # on flash (/var/lib persists on reboot; /var/volatile is in RAM)
NUME_LISTA = 'lista.json'
FISIERE_MAX = 20000          # members read from an .ipk
MARIME_MAX = 64 * 1024 * 1024   # unzipped bytes read from an .ipk (headers only; content is skipped)

_ERORI = (tarfile.TarError, OSError, EOFError, ValueError, zlib.error)
try:
	import lzma
	_ERORI += (lzma.LZMAError,)
except ImportError:
	pass


def _jurnal(text):
	print('[HdsTemeSuprascrise] %s' % text)


def eTema(nume):
	"""name of a skin package (enigma2-plugin-skins-<name>)"""
	return isinstance(nume, str) and nume.startswith(PREFIX) and len(nume) > len(PREFIX) and P.nume_valid(nume)


def _cale(radacina, p):
	return os.path.join(radacina, p.lstrip('/')) if radacina not in ('', '/') else p


def _dosarInfo(radacina):
	try:
		return _cale(radacina, P.citeste_configurarea(radacina).info_dir)
	except Exception:
		return _cale(radacina, P.DOSAR_INFO)


# ---------------------------------------------------------------- files from an .ipk

def _numeMembri(fh):
	"""paths of regular files in data.tar (absolute, as in opkg lists); without unpacking to disk"""
	rez = []
	with tarfile.open(fileobj=fh, mode='r|*') as t:
		for m in t:
			if m.isfile():
				n = '/' + m.name.lstrip('./').lstrip('/')
				if '/../' not in n + '/':
					rez.append(n)
			if len(rez) >= FISIERE_MAX or m.offset_data > MARIME_MAX:
				break
	return rez


class _Bucata(object):
	"""an archive member read sequentially (tarfile in stream mode reads forward only)"""

	def __init__(self, fh, marime):
		self.fh = fh
		self.ramas = marime

	def read(self, n=-1):
		if self.ramas <= 0:
			return b''
		if n is None or n < 0 or n > self.ramas:
			n = self.ramas
		d = self.fh.read(n)
		self.ramas -= len(d)
		return d


def fisiereIpk(cale):
	"""(package name, [file paths]) from an .ipk (like Debian or tar.gz like old opkg-build);
	(name, []) or ('', []) if unreadable."""
	control = P.citeste_control_ipk(cale)
	nume = control.get('package', '')
	try:
		with open(cale, 'rb') as fh:
			if fh.read(8) == b'!<arch>\n':
				for _k in range(16):
					antet = fh.read(60)
					if len(antet) < 60:
						break
					n = antet[:16].strip().rstrip(b'/').decode('ascii', 'replace')
					marime = int(antet[48:58].strip() or b'0')
					if n.startswith('data.tar'):
						return nume, _numeMembri(_Bucata(fh, marime))
					fh.seek(marime + (marime % 2), 1)
				return nume, []
			fh.seek(0)
			with tarfile.open(fileobj=fh, mode='r:*') as t:
				for m in t:
					if m.isfile() and m.name.lstrip('./').startswith('data.tar'):
						date = t.extractfile(m)
						if date is not None:
							return nume, _numeMembri(date)
	except _ERORI as e:
		_jurnal('nu pot citi %s: %s' % (os.path.basename(cale), e))
	return nume, []


# ---------------------------------------------------------------- opkg lists

def _randuriLista(cale):
	try:
		with open(cale, 'rb') as f:
			return f.read().decode('utf-8', 'surrogateescape').splitlines()
	except (IOError, OSError):
		return []


def proprietari(cai, radacina='/'):
	"""{path: (package, its list row)} for given paths, from all <info>/*.list"""
	cai = set(cai)
	rez = {}
	if not cai:
		return rez
	dosar = _dosarInfo(radacina)
	try:
		nume = sorted(n for n in os.listdir(dosar) if n.endswith('.list'))
	except OSError:
		return rez
	for n in nume:
		for r in _randuriLista(os.path.join(dosar, n)):
			c = r.split('\t', 1)[0].rstrip('/')
			if c in cai:
				rez.setdefault(c, []).append((n[:-5], r))
	return rez


def _scrieAtomic(cale, octeti):
	tmp = cale + '.hds-tmp'
	with open(tmp, 'wb') as f:
		f.write(octeti)
		f.flush()
		os.fsync(f.fileno())
	os.replace(tmp, cale)


def _citesteLista(dosar_tema):
	try:
		with open(os.path.join(dosar_tema, NUME_LISTA), 'rb') as f:
			d = json.loads(f.read().decode('utf-8'))
		if isinstance(d, dict) and isinstance(d.get('fisiere'), dict):
			return d
	except (IOError, OSError, ValueError, UnicodeDecodeError):
		pass
	return {'v': 1, 'fisiere': {}}


def _scrieLista(dosar_tema, d):
	if not d['fisiere']:
		shutil.rmtree(dosar_tema, ignore_errors=True)
		return
	if not os.path.isdir(dosar_tema):
		os.makedirs(dosar_tema)
	_scrieAtomic(os.path.join(dosar_tema, NUME_LISTA), json.dumps(d, ensure_ascii=False, sort_keys=True, indent=1).encode('utf-8'))


def _copie(dosar_tema, cale):
	return os.path.join(dosar_tema, 'fisiere', cale.lstrip('/'))


def _dosarTema(tema, radacina):
	return os.path.join(_cale(radacina, DOSAR), tema)


# ---------------------------------------------------------------- before installation

def pastreaza(tema, fisiere, radacina='/'):
	"""Copies image files (of a package other than a skin) that skin `tema` will overwrite, with their row from the
	package list. A copy already made (a skin update) remains the first one. Returns the paths copied now."""
	if not eTema(tema) or not fisiere:
		return []
	dosar_tema = _dosarTema(tema, radacina)
	d = _citesteLista(dosar_tema)
	noi = []
	for cale, lista in sorted(proprietari(fisiere, radacina).items()):
		if cale in d['fisiere']:
			continue
		ale_altora = [(p, r) for p, r in lista if p != tema]
		if not ale_altora or any(eTema(p) for p, _r in ale_altora):
			continue
		pachet, rand = ale_altora[0]
		real = _cale(radacina, cale)
		try:
			st = os.lstat(real)
		except OSError:
			continue
		if not stat.S_ISREG(st.st_mode):
			continue
		copie = _copie(dosar_tema, cale)
		try:
			if not os.path.isdir(os.path.dirname(copie)):
				os.makedirs(os.path.dirname(copie))
			shutil.copy2(real, copie)
		except (IOError, OSError) as e:
			_jurnal('copia lui %s: %s' % (cale, e))
			continue
		d['fisiere'][cale] = {'pachet': pachet, 'rand': rand}
		noi.append(cale)
	if noi:
		try:
			_scrieLista(dosar_tema, d)
		except (IOError, OSError) as e:
			_jurnal('lista copiilor %s: %s' % (tema, e))
			return []
		_jurnal('%s: copiate inainte de instalare %s' % (tema, ', '.join(noi)))
	return noi


def pastreazaDinIpk(cale_ipk, radacina='/'):
	"""pastreaza() for a skin .ipk; nothing else is touched. Returns the copied paths."""
	nume, fisiere = fisiereIpk(cale_ipk)
	if not eTema(nume):
		return []
	return pastreaza(nume, fisiere, radacina)


# ---------------------------------------------------------------- after work and at boot

def _adaugaRand(radacina, pachet, rand):
	lista = os.path.join(_dosarInfo(radacina), pachet + '.list')
	randuri = _randuriLista(lista)
	if rand in randuri:
		return
	randuri.append(rand)
	_scrieAtomic(lista, ('\n'.join(randuri) + '\n').encode('utf-8', 'surrogateescape'))


def refa(radacina='/'):
	"""Restores image files no longer held by any package (see file header). Returns the restored paths.
	Without copies (the usual case), it reads nothing else."""
	baza = _cale(radacina, DOSAR)
	try:
		teme = sorted(n for n in os.listdir(baza) if eTema(n))
	except OSError:
		return []
	puse = []
	dosar_info = _dosarInfo(radacina)
	for tema in teme:
		dosar_tema = os.path.join(baza, tema)
		d = _citesteLista(dosar_tema)
		acum = proprietari(d['fisiere'], radacina)
		for cale in sorted(d['fisiere']):
			e = d['fisiere'][cale]
			cine = [p for p, _r in acum.get(cale, ())]
			if tema in cine:
				continue                          # skin is still installed and holds it
			copie = _copie(dosar_tema, cale)
			if e.get('pachet') in cine or not os.path.exists(os.path.join(dosar_info, str(e.get('pachet')) + '.list')):
				pass                              # image's again, or image package is gone: copy no longer needed
			elif cine:
				# another skin took over: the copy switches to it
				alta = cine[0]
				if eTema(alta):
					dosar_alta = os.path.join(baza, alta)
					da = _citesteLista(dosar_alta)
					if cale not in da['fisiere']:
						try:
							if not os.path.isdir(os.path.dirname(_copie(dosar_alta, cale))):
								os.makedirs(os.path.dirname(_copie(dosar_alta, cale)))
							shutil.copy2(copie, _copie(dosar_alta, cale))
							da['fisiere'][cale] = e
							_scrieLista(dosar_alta, da)
						except (IOError, OSError) as er:
							_jurnal('copia lui %s la %s: %s' % (cale, alta, er))
							continue
			else:
				real = _cale(radacina, cale)
				try:
					if not os.path.isdir(os.path.dirname(real)):
						os.makedirs(os.path.dirname(real))
					tmp = real + '.hds-tmp'
					shutil.copy2(copie, tmp)
					os.replace(tmp, real)
					_adaugaRand(radacina, e['pachet'], e['rand'])
				except (IOError, OSError, KeyError) as er:
					_jurnal('punerea la loc a lui %s: %s' % (cale, er))
					continue
				puse.append(cale)
			del d['fisiere'][cale]
		try:
			_scrieLista(dosar_tema, d)
		except (IOError, OSError) as er:
			_jurnal('lista copiilor %s: %s' % (tema, er))
	try:
		os.rmdir(baza)                            # empty: nothing starts at boot
	except OSError:
		pass
	if puse:
		_jurnal('puse la loc dupa stergerea temelor: %s' % ', '.join(puse))
	return puse


def laPornire():
	"""refa() on a separate thread, at interface boot (a skin removed from another panel or command line)"""
	try:
		if not os.path.isdir(DOSAR):
			return
		import threading
		fir = threading.Thread(target=refa, name='HdsTemeSuprascrise')
		fir.daemon = True
		fir.start()
	except Exception as e:
		_jurnal('la pornire: %s' % e)
