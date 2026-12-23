# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""What opkg remove leaves behind for a package with .py files (TODO 13.11 21:30).

opkg deletes only files in the package list (info_dir/<package>.list). Compiled files written at runtime are not in the list: <name>.pyc
/ <name>.pyo next to the source (on the receiver they stay next to the .py), __pycache__/<name>.cpython-*.pyc and the original
.py2 of the Python 2 translator (Components/HdsPython2Traducere.py). They and their folder remain; for a plugin in
Plugins/Extensions, a remaining plugin.pyc makes the empty folder a plugin that appears in the list (with old code) without a package.

A single measure, in Components/Ipkg.py (IpkgComponent: Extensions, web interface /api/extensions-delete, skins, any
opkg remove started from the interface):
  snapshot(arguments) before opkg: .py files of requested packages (and, at --autoremove, of packages installed as
                          dependencies, Auto-Installed: yes), from their lists, while they still exist;
  clean(snapshot) after opkg, before EVENT_DONE (so before Extensions re-reads plugins): for each package no longer
                          installed (its list has disappeared) delete the compiled versions of its .py files and
                          their remaining empty folders. Only files bearing
the name of a .py of the deleted package are touched, and only folders where the package had .py (never the common
parent folder, e.g., Plugins/Extensions); a folder is deleted only if empty (os.rmdir). Packages deleted
from the console (opkg remove without interface) are covered by the hds-pyc-curat class in the image layer.
"""
import os

# next to source: old compiled files and the original kept by the Python 2 translator
EXT_LANGA = ('.pyc', '.pyo', '.py2')
DOSAR_CACHE = '__pycache__'
# how many dependency packages (--autoremove) are read at most; the rest are not cleaned (opkg deletes them anyway)
MAX_PACHETE = 400


def _jurnal(text):
	print('[HdsPycRamase] %s' % text)


def _cale(radacina, p):
	if not radacina or radacina == '/':
		return p
	return os.path.join(radacina, p.lstrip('/'))


def _dosare_opkg(radacina='/'):
	"""(info_dir, status_file) from opkg configuration, with usual paths when unreadable"""
	info, status = '/var/lib/opkg/info', '/var/lib/opkg/status'
	try:
		from Components import HdsPachete as P
		conf = P.citeste_configurarea(radacina)
		info, status = conf.info_dir or info, conf.status_file or status
	except Exception as e:
		_jurnal('configurarea opkg: %s' % e)
	return _cale(radacina, info), _cale(radacina, status)


def pachete_sterse(argumente):
	"""(packages, autoremove) for arguments of an opkg remove (list from Ipkg.opkgArguments), otherwise None"""
	if not isinstance(argumente, (list, tuple)):
		return None
	optiuni = [a for a in argumente if isinstance(a, str) and a.startswith('-')]
	rest = [a for a in argumente if isinstance(a, str) and not a.startswith('-')]
	if not rest or rest[0] != 'remove' or len(rest) < 2:
		return None
	return rest[1:], '--autoremove' in optiuni


def _dependinte_automate(status):
	"""names of packages installed as dependencies (Auto-Installed: yes): --autoremove can delete them too"""
	try:
		from Components import HdsPachete as P
		strofe = P.citeste_strofe(status)
	except Exception as e:
		_jurnal('starea pachetelor: %s' % e)
		return []
	rez = []
	for s in strofe:
		st = s.get('status', '').split()
		if 'installed' in st and 'not-installed' not in st and s.get('auto-installed', '').strip().lower() == 'yes':
			rez.append(s.get('package', ''))
	return [n for n in rez if n]


def fisiere_py(lista):
	"""paths of .py files in a package list (rows may have a link target after a tab)"""
	rez = []
	try:
		with open(lista, 'r', encoding='utf-8', errors='replace') as fh:
			for r in fh:
				cale = r.split('\t', 1)[0].strip()
				if cale.endswith('.py') and cale.startswith('/'):
					rez.append(cale)
	except OSError:
		pass
	return rez


def instantaneu(argumente, radacina='/'):
	"""{package: [.py files]} before an opkg remove; None for any other command or without .py files"""
	cerute = pachete_sterse(argumente)
	if cerute is None:
		return None
	pachete, autoremove = cerute
	info, status = _dosare_opkg(radacina)
	nume = list(pachete)
	if autoremove:
		nume += [n for n in _dependinte_automate(status) if n not in nume][:MAX_PACHETE]
	rez = {}
	for n in nume:
		if '/' in n or n.startswith('.'):
			continue  # an .ipk file or a name that is not a package
		py = fisiere_py(os.path.join(info, n + '.list'))
		if py:
			rez[n] = py
	return rez or None


def _sterge(cale):
	try:
		if os.path.isfile(cale) or os.path.islink(cale):
			os.remove(cale)
			return True
	except OSError:
		pass
	return False


def _rmdir(cale):
	try:
		os.rmdir(cale)  # only empty
		return True
	except OSError:
		return False


def curata_fisiere(py, radacina='/'):
	"""deletes remaining compiled versions of given .py files (which no longer exist) and their remaining empty folders;
	returns (deleted files, deleted folders)"""
	fisiere = 0
	dosare = set()
	from Components.HdsComponenteTema import referinte, folosita
	refs = referinte(radacina)
	for p in py:
		if folosita(p, refs):
			continue
		sursa = _cale(radacina, p)
		if os.path.exists(sursa):
			continue  # the file is still there (of another package or brought back): its compiled versions remain
		dosar, nume = os.path.split(os.path.normpath(sursa))
		baza = nume[:-3]
		dosare.add(dosar)
		for ext in EXT_LANGA:
			if _sterge(os.path.join(dosar, baza + ext)):
				fisiere += 1
		cache = os.path.join(dosar, DOSAR_CACHE)
		try:
			din_cache = os.listdir(cache)
		except OSError:
			din_cache = []
		for f in din_cache:
			# __pycache__/<nume>.<eticheta>[.opt-N].pyc
			if f.startswith(baza + '.') and f.endswith(('.pyc', '.pyo')) and f.count('.') >= 2:
				if _sterge(os.path.join(cache, f)):
					fisiere += 1
	sterse = 0
	# deepest first: an empty subfolder leaves the parent empty
	for dosar in sorted(dosare, key=lambda d: d.count(os.sep), reverse=True):
		if _rmdir(os.path.join(dosar, DOSAR_CACHE)):
			sterse += 1
		if _rmdir(dosar):
			sterse += 1
	return fisiere, sterse


def curata(stare, radacina='/'):
	"""after opkg: for packages in the snapshot that are no longer installed, remaining compiled files and empty folders"""
	if not stare:
		return 0, 0
	info, _status = _dosare_opkg(radacina)
	fisiere = dosare = 0
	for n, py in stare.items():
		if os.path.exists(os.path.join(info, n + '.list')):
			continue  # still installed (opkg did not delete it)
		f, d = curata_fisiere(py, radacina)
		fisiere += f
		dosare += d
		if f or d:
			_jurnal('%s: %d fisiere compilate si %d dosare ramase dupa stergere, sterse' % (n, f, d))
	return fisiere, dosare
