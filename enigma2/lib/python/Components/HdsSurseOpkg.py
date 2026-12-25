# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Dead opkg sources and the opkg lock (OPK1, 0.8.0, AS217).

Why: opkg 0.10.0 of the image downloads with `wget -q -Y --dns-timeout=10 --connect-timeout=30` (fixed in libopkg,
no option). A source whose server never answers (a feed written by a foreign plugin manager, a host blocked by the
network of the user) costs 30 s per address and try: 360 s for GitHub Pages (4 IPv4 addresses x 3 tries). During
that time opkg holds /run/opkg.lock, Software update looks frozen and every install fails with "Could not lock".
OE-Alliance does not probe the sources and does not wait for the lock (Components/Opkg.py only reports
EVENT_OPKG_IN_USE and the network error afterwards).

What this module does:
- before an `opkg update` started by the image, every foreign source in /etc/opkg/*.conf is probed once, all in
  parallel, with wget itself (--spider --tries=1, short timeouts, so the same IPv4 preference and DNS path as opkg);
- a source that gives no answer at all (wget exit 4, or still running at the deadline) is skipped for this run only:
  opkg gets `-f /tmp/hds-opkg-update.conf`, one file with the content of every /etc/opkg/*.conf in the order opkg
  reads them, with the src line of that source commented out. A timeout does not change the files of the user.
  Proven on the receiver: `opkg -f FILE` (or --conf) loads only the given files, not /etc/opkg/*.conf, and an
  update that skips a source keeps the list already downloaded from it (/var/lib/opkg/lists/<name>);
- any HTTP answer (405, 5xx), a TLS or certificate error counts as alive: opkg fails fast there, it does not hang;
- OSP0412A (AS425, 04.12.2026): a foreign source whose package list is gone from its server (HTTP 404 or 410, read
  from the server response of the probe, wget -S; opkg says "wget returned 8" and Software update ends with an error
  at every update; seen with an old feed file put back from a settings backup) is skipped for this run the same way,
  with its own note. Only the final status counts (after redirects); 405 to the HEAD of --spider stays alive;
- our sources are never skipped. A public index transfer checks the route before opkg. One of ours also serves as a
  reference: when it does not answer either (no internet, DNS down), nothing is skipped and no note names a foreign
  source; without a default route nothing is probed;
- results are kept PASTRARE_S seconds (Extensii and Software update one after the other probe once).

No enigma import: the functions run on the PC tests with a root directory (radacina)."""
import os
import re
import subprocess
import tempfile
import time

try:
	from Components import HdsTransportRezerva as TransportRezerva
	from Components import HdsFeedMigratie as Feed
except ImportError:
	import HdsTransportRezerva as TransportRezerva
	import HdsFeedMigratie as Feed

try:
	from urllib.parse import urlsplit
except ImportError:  # Python 2 (old tests only)
	from urlparse import urlsplit

TERMEN_PROBA_S = 5          # wget --dns-timeout / --connect-timeout / --read-timeout of one probe
TERMEN_TOTAL_S = 7          # all probes run together; still running at this point = no answer
PASTRARE_S = 120            # a probe result is reused for this long
CONF_TEMPORAR = '/tmp/hds-opkg-update.conf'
DOSAR_CONF = '/etc/opkg'
DOMENII_NOASTRE = ('hdsatelit.com', 'moneasoftware.com')
SCHEME_PROBATE = ('http', 'https', 'ftp')
# wget exit codes: 4 = network failure (connect timeout, unreachable, DNS); everything else means some answer
COD_FARA_RASPUNS = 4
COD_EROARE_SERVER = 8       # the server answered with an error status (which one: the -S response, stare_wget)
CODURI_LISTA_LIPSA = (404, 410)
LISTA_LIPSA = 'lipsa'       # probe result: the server says the list is not there (truthy: the source answers)
_RE_STARE_HTTP = re.compile(r'^\s*HTTP/[0-9.]+\s+([0-9]{3})\b', re.M)
WGET = ('/usr/bin/wget', '/bin/wget')
# lines the image adds to the opkg output (IpkgComponent EVENT_LINE): already translated, shown as they are
PREFIX_NOTA = '[HDS] '
# opkg lock: how long an image command waits for another opkg (Software update, SSH, a plugin) before it runs anyway
ZAVOR_ASTEPTARE_S = 20 * 60
ZAVOR_PAS_S = 1.0
ZAVOR_ASTEPTARE_FIR_S = 5 * 60   # argumente_update (workers with a subprocess opkg): shorter, they have own deadlines
ZAVOR_REINCERCARI = 5      # "Could not lock" right after the lock looked free (race): wait again, at most this often

# tests replace these
PROBA = None                # function([url, ...], termen) -> {url: True/False}
OCUPAT = None               # function(root) -> bool
RETEA = None                # function(radacina) -> bool (True = there is a default route)

_cache = {}                 # url -> (time, alive)


def _t(text):
	"""enigma2 translation (_ from builtins), or the text itself on the PC tests"""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _cale(radacina, cale):
	if not radacina or radacina == '/':
		return cale
	return os.path.join(radacina, cale.lstrip('/'))


def _jurnal(text):
	print('[HdsSurseOpkg] %s' % text)


def este_nota(linie):
	return isinstance(linie, str) and linie.startswith(PREFIX_NOTA)


def text_nota(linie):
	return linie[len(PREFIX_NOTA):] if este_nota(linie) else linie


def nota(text):
	return PREFIX_NOTA + text


def gazda(adresa):
	try:
		return (urlsplit(adresa or '').hostname or '').lower()
	except ValueError:
		return ''


def a_noastra(adresa):
	"""a source of HD Satelit / Monea Software (any scheme): never probed, never skipped"""
	g = gazda(adresa)
	return any(g == d or g.endswith('.' + d) for d in DOMENII_NOASTRE)


def fisiere_conf(radacina='/'):
	"""the files opkg 0.10 reads without -f: /etc/opkg/*.conf, sorted (glob order)"""
	dosar = _cale(radacina, DOSAR_CONF)
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return []
	return [os.path.join(dosar, n) for n in nume if n.endswith('.conf') and os.path.isfile(os.path.join(dosar, n))]


def _citeste(cale):
	try:
		with open(cale, 'r', encoding='utf-8', errors='replace') as f:
			return f.read()
	except (IOError, OSError):
		return None


def surse(radacina='/'):
	"""[(name, url, gz, file)] of the active src / src/gz lines, first declaration of a name only (as opkg)"""
	rez, vazute = [], set()
	for cale in fisiere_conf(radacina):
		text = _citeste(cale)
		if text is None:
			continue
		for rand in text.splitlines():
			p = rand.split()
			if len(p) >= 3 and p[0] in ('src', 'src/gz') and p[1] not in vazute:
				vazute.add(p[1])
				rez.append((p[1], p[2], p[0] == 'src/gz', cale))
	return rez


def _probata(adresa):
	try:
		return urlsplit(adresa).scheme.lower() in SCHEME_PROBATE
	except ValueError:
		return False


def adresa_probei(adresa, gz):
	return adresa.rstrip('/') + ('/Packages.gz' if gz else '/Packages')


def _wget():
	for p in WGET:
		if os.path.isfile(p) and os.access(p, os.X_OK):
			return p
	return None


def stare_wget(cod, iesire=''):
	"""The probe result from the exit code of wget and (with -S) its output: False = no answer (4), LISTA_LIPSA = the
	server answered 404/410 as final status (8), True = any other answer."""
	if cod == COD_FARA_RASPUNS:
		return False
	if cod == COD_EROARE_SERVER:
		stari = _RE_STARE_HTTP.findall(iesire or '')
		if stari and int(stari[-1]) in CODURI_LISTA_LIPSA:
			return LISTA_LIPSA
	return True


def proba_wget(adrese, termen=TERMEN_PROBA_S, total=TERMEN_TOTAL_S, stari=False):
	"""{url: alive} for all urls at once; one request each, no retries. Without wget everything counts as alive.
	stari=True (OSP0412A): wget -S, and a list gone from the server (stare_wget) gives LISTA_LIPSA."""
	program = _wget()
	if program is None:
		return dict((a, True) for a in adrese)
	procese, iesiri = {}, {}
	for a in adrese:
		try:
			# the -S output goes to a temporary file, not a pipe: a full pipe would stop wget until the deadline
			iesiri[a] = tempfile.TemporaryFile() if stari else None
			procese[a] = subprocess.Popen([program] + (['-S'] if stari else ['-q']) + ['--spider', '--tries=1',
				'--dns-timeout=%d' % termen, '--connect-timeout=%d' % termen, '--read-timeout=%d' % termen, '-O',
				'/dev/null', a], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
				stderr=iesiri[a] if stari else subprocess.DEVNULL, close_fds=True)
		except (OSError, ValueError):
			procese[a] = None
	rez = {}
	sfarsit = time.time() + total
	while True:
		for a, p in procese.items():
			if a in rez:
				continue
			if p is None:
				rez[a] = True
				continue
			cod = p.poll()
			if cod is not None:
				if stari:
					try:
						f = iesiri[a]
						f.seek(0, os.SEEK_END)
						f.seek(max(0, f.tell() - 65536))     # the last status is at the end
						iesire = f.read().decode('utf-8', 'replace')
					except (OSError, ValueError, AttributeError):
						iesire = ''
					rez[a] = stare_wget(cod, iesire)
				else:
					rez[a] = cod != COD_FARA_RASPUNS
		if len(rez) == len(procese) or time.time() >= sfarsit:
			break
		time.sleep(0.1)
	for a, p in procese.items():
		if a not in rez:
			rez[a] = False
			try:
				p.kill()
				p.wait()
			except OSError:
				pass
	for f in iesiri.values():
		if f is not None:
			f.close()
	return rez


def _proba(adrese):
	acum = time.time()
	rez, de_probat = {}, []
	for a in adrese:
		c = _cache.get(a)
		if c is not None and acum - c[0] < PASTRARE_S:
			rez[a] = c[1]
		else:
			de_probat.append(a)
	if de_probat:
		noi = PROBA(de_probat, TERMEN_PROBA_S) if PROBA else proba_wget(de_probat, TERMEN_PROBA_S, stari=True)
		for a in de_probat:
			v = noi.get(a, True)
			rez[a] = v if v == LISTA_LIPSA else bool(v)
			_cache[a] = (acum, rez[a])
	return rez


def uita_probele():
	_cache.clear()


def are_retea(radacina='/'):
	"""False only when there is no default route at all (Components/HdsActualizari.fara_retea)"""
	if RETEA is not None:
		return bool(RETEA(radacina))
	try:
		try:
			from Components.HdsActualizari import fara_retea
		except ImportError:
			from HdsActualizari import fara_retea
		return not fara_retea(radacina)
	except Exception:
		return True


def de_probat(radacina='/'):
	"""Use the worker for source migration, foreign probes and backup transport."""
	return any(Feed.needs_check(a) or (_probata(a) and not a_noastra(a)) or TransportRezerva.adresa(a) != a or
		(TransportRezerva.github(a) and _wget())
		for _n, a, _g, _f in surse(radacina))


def _index_intreg(program, url, termen):
	"""HEAD can succeed while the body stops at 457 bytes. Bound the whole GET."""
	import zlib
	if termen <= 0:
		return False
	try:
		p = subprocess.run([program, '-nv', '-S', '--tries=1', '--max-redirect=0', '-O', '-', url],
			stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=termen)
		if p.returncode == COD_EROARE_SERVER:
			coduri = _RE_STARE_HTTP.findall((p.stderr or b'').decode('utf-8', 'replace'))
			if coduri and not TransportRezerva.cod_cazut(int(coduri[-1])):
				return None  # Do not mask an application error on the primary.
		if p.returncode:
			return False
		if url.endswith('.gz'):
			stream = zlib.decompressobj(16 + zlib.MAX_WBITS)
			stream.decompress(p.stdout, 16 * 1024 * 1024)
			return stream.eof
		return True
	except (OSError, subprocess.TimeoutExpired, zlib.error):
		return False


def _alege_transport(lista):
	program = _wget()
	if not program:
		return
	indexuri = [adresa_probei(a, g) for _n, a, g, _f in lista if TransportRezerva.github(a)]
	if not indexuri:
		return
	# Prefer the common index, independent of the order of the .conf files.
	ref = next((a for a in indexuri if '/all/Packages' in a), indexuri[0])
	tinta = TransportRezerva.adresa(ref)
	pe_github = tinta == TransportRezerva.github(ref)
	if not pe_github:
		stare = _index_intreg(program, tinta, TERMEN_PROBA_S)
		if stare or (stare is None and tinta == ref):
			return
	# A partially staged mirror must not replace working sources for another model.
	sfarsit = time.monotonic() + TERMEN_TOTAL_S
	if all(_index_intreg(program, TransportRezerva.github(a), sfarsit - time.monotonic())
			for a in dict.fromkeys(indexuri)):
		if not pe_github:
			TransportRezerva.activeaza_github()
	elif pe_github:
		TransportRezerva._rezervaCazuta(ref)


def rezerva_activa(radacina='/'):
	return any(TransportRezerva.adresa(a) != a for _n, a, _g, _f in surse(radacina))


def prefix_rezerva(radacina='/'):
	"""Same temporary context for dependencies and final local installation."""
	cale = scrie_conf_temporar(radacina, set()) if rezerva_activa(radacina) else None
	return ['-f', cale] if cale else []


def revalideaza_prefix(prefix):
	"""Just before exec: lock may exceed five-minute reserve.
	Return actual host used, not selector state at finish."""
	if not prefix:
		prefix = prefix_rezerva()
	if not prefix:
		return [], False
	if len(prefix) != 2 or prefix[0] != '-f' or os.path.basename(prefix[1]) != os.path.basename(CONF_TEMPORAR):
		return prefix, None
	text = _citeste(prefix[1])
	if text is None:
		return prefix, None
	randuri, pe_rezerva = [], False
	for rand in text.splitlines():
		p = rand.split()
		if len(p) >= 3 and p[0] in ('src', 'src/gz'):
			canonica = TransportRezerva.canonica(p[2])
			tinta = TransportRezerva.adresa(canonica)
			pe_rezerva = pe_rezerva or tinta != canonica
			if tinta != p[2]:
				p[2] = tinta
				rand = ' '.join(p)
		randuri.append(rand)
	nou = '\n'.join(randuri) + '\n'
	if nou != text:
		temporar = None
		try:
			fd, temporar = tempfile.mkstemp(prefix='.hds-rezerva-', dir=os.path.dirname(prefix[1]))
			with os.fdopen(fd, 'w', encoding='utf-8') as f:
				f.write(nou)
			os.replace(temporar, prefix[1])
		except OSError:
			return prefix, None
		finally:
			if temporar is not None and os.path.exists(temporar):
				try:
					os.unlink(temporar)
				except OSError:
					pass
	return prefix, pe_rezerva


def status_http_hds(adresa):
	"""For ambiguous wget exit8: small GET, on worker, with total timeout. No state changes."""
	if not TransportRezerva.serviciu(TransportRezerva.canonica(adresa)):
		return None
	program = _wget()
	if not program:
		return None
	try:
		p = subprocess.run([program, '-S', '--tries=1', '--dns-timeout=3', '--connect-timeout=3',
			'--read-timeout=3', '--max-redirect=0', '--header=Range: bytes=0-0', '-O', os.devnull, adresa],
			stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=TERMEN_TOTAL_S)
		coduri = _RE_STARE_HTTP.findall(p.stderr.decode('utf-8', 'replace'))
		return int(coduri[-1]) if coduri else (0 if p.returncode in (4, 5, 7) else None)
	except (OSError, subprocess.TimeoutExpired):
		return 0


class Pregatire(object):
	"""prefix: arguments before the opkg command (['-f', file] or []); sarite: [(name, url, file)]; note: texts for
	the screen (already translated)"""
	def __init__(self, prefix=None, sarite=None, note=None):
		self.prefix = prefix or []
		self.sarite = sarite or []
		self.note = note or []


def adresa_actuala(adresa):
	"""Public address moved by editor; custom variants remain identical."""
	if adresa in ("http://j00zek.one.pl/opkg-j00zka-P3", "http://j00zek.one.pl/opkg-j00zka-P3/",
			"https://j00zek.one.pl/opkg-j00zka-P3", "https://j00zek.one.pl/opkg-j00zka-P3/"):
		return "https://j00zek.github.io/eeRepo"
	return adresa


def actualizeaza_surse_mutate(radacina='/'):
	"""Keep local copy and move only exact public address announced by editor."""
	import stat
	import tempfile
	rez = []
	for cale in fisiere_conf(radacina):
		temporar = None
		try:
			if os.path.islink(cale):
				continue
			with open(cale, 'rb') as f:
				stare = os.fstat(f.fileno())
				date = f.read(65537)
			if len(date) > 65536 or not stat.S_ISREG(stare.st_mode):
				continue
			randuri = []
			for rand in date.splitlines(keepends=True):
				p = rand.split()
				if len(p) >= 3 and p[0] in (b'src', b'src/gz'):
					adresa = p[2].decode('ascii', 'replace')
					if adresa_actuala(adresa) != adresa:
						rand = rand.replace(p[2], adresa_actuala(adresa).encode('ascii'), 1)
				randuri.append(rand)
			nou = b''.join(randuri)
			if nou == date:
				continue
			mod = stat.S_IMODE(stare.st_mode)
			try:
				fd = os.open(cale + '.inainte-hds-mutare', os.O_WRONLY | os.O_CREAT | os.O_EXCL, mod)
			except FileExistsError:
				pass
			else:
				with os.fdopen(fd, 'wb') as f:
					f.write(date)
					f.flush()
					os.fsync(f.fileno())
			fd, temporar = tempfile.mkstemp(prefix='.hds-feed-', dir=os.path.dirname(cale))
			with os.fdopen(fd, 'wb') as f:
				f.write(nou)
				f.flush()
				os.fsync(f.fileno())
			os.chmod(temporar, mod)
			with open(cale, 'rb') as f:
				if os.path.islink(cale) or f.read(65537) != date:
					continue
			os.replace(temporar, cale)
			rez.append(os.path.basename(cale))
		except OSError as e:
			_jurnal('source address migration: %s' % type(e).__name__)
		finally:
			if temporar is not None and os.path.exists(temporar):
				try:
					os.unlink(temporar)
				except OSError:
					pass
	return rez


# the same for the image commands that run opkg update from /bin/sh (busybox: printf, grep, tr, cat, rm; no sed, whose
# busybox regex has no \r): put before "; opkg update"
CAPETE_SH = (r"""c=$(printf '\r'); for f in /etc/opkg/*.conf; do [ -f "$f" ] && grep -q "$c" "$f" && """
	r"""tr -d '\r' < "$f" > "$f.hds-capete" && cat "$f.hds-capete" > "$f"; rm -f "$f.hds-capete"; done""")


def normalizeaza_capete(radacina='/'):
	"""RPA0612A (AS562, 06.12.2026): /etc/opkg/*.conf written with CRLF line ends. opkg 0.10 takes the \\r as part of
	the line ("trailing garbage") and ignores every source of that file: on the receiver of Renard
	/etc/opkg/hdsatelit-feed.conf had 7 lines with \\r (the package hdsatelit-feed 0.1.4 writes LF; the file was
	rewritten on the receiver, an editor on Windows or a copy), so the receiver no longer saw our updates. Here every
	\\r goes out of the files that have one (CRLF -> LF, a lone \\r -> LF), in place, through a temporary file in the
	same folder (its name does not end with .conf, opkg never reads it), with the same mode. Files without \\r are
	only read. Called before every opkg update of the image (pregateste_update, IpkgComponent) and at the start of
	enigma2 (mytest.py). Returns the names of the files fixed."""
	import stat
	rez = []
	for cale in fisiere_conf(radacina):
		temporar = None
		try:
			if os.path.islink(cale):
				cale = os.path.realpath(cale)
				if not os.path.isfile(cale):
					continue
			with open(cale, 'rb') as f:
				stare = os.fstat(f.fileno())
				date = f.read(65537)
			if b'\r' not in date or len(date) > 65536 or not stat.S_ISREG(stare.st_mode):
				continue
			nou = date.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
			fd, temporar = tempfile.mkstemp(prefix='.hds-capete-', dir=os.path.dirname(cale))
			with os.fdopen(fd, 'wb') as f:
				f.write(nou)
				f.flush()
				os.fsync(f.fileno())
			os.chmod(temporar, stat.S_IMODE(stare.st_mode))
			os.replace(temporar, cale)
			temporar = None
			rez.append(os.path.basename(cale))
			_jurnal('%s: CRLF line ends removed (opkg ignored the sources of this file)' % cale)
		except OSError as e:
			_jurnal('line ends of %s: %s' % (cale, type(e).__name__))
		finally:
			if temporar is not None and os.path.exists(temporar):
				try:
					os.unlink(temporar)
				except OSError:
					pass
	return rez


def pregateste_update(radacina='/'):
	"""Probes the foreign sources (blocking, at most TERMEN_TOTAL_S) and returns a Pregatire. Call it off the UI
	thread (IpkgComponent does) or from a worker."""
	normalizeaza_capete(radacina)
	actualizeaza_surse_mutate(radacina)
	lista = surse(radacina)
	if any(Feed.needs_check(a) for _n, a, _g, _f in lista):
		Feed.repair(radacina)
		lista = surse(radacina)
	retea = are_retea(radacina)
	if retea:
		_alege_transport(lista)
	rezerva = any(TransportRezerva.adresa(a) != a for _n, a, _g, _f in lista)
	def pregatire_rezerva():
		cale = scrie_conf_temporar(radacina, set()) if rezerva else None
		return Pregatire(['-f', cale] if cale else [])
	mutate = [(n, a) for n, a, _g, _f in lista if adresa_actuala(a) != a]
	lista = [(n, adresa_actuala(a), g, f) for n, a, g, f in lista]
	straine = [(n, a, g, f) for n, a, g, f in lista if _probata(a) and not a_noastra(a)]
	if not straine or not retea:
		return pregatire_rezerva()
	referinta = [adresa_probei(TransportRezerva.adresa(a), g) for _n, a, g, _f in lista if a_noastra(a) and _probata(a)][:1]
	adrese = [adresa_probei(a, g) for _n, a, g, _f in straine]
	vii = _proba(adrese + referinta)
	if referinta and not vii.get(referinta[0], True):
		_jurnal('our source %s gives no answer either: nothing skipped (network problem)' % gazda(referinta[0]))
		return pregatire_rezerva()
	moarte = [(n, a, f) for n, a, g, f in straine if not vii.get(adresa_probei(a, g), True)]
	fara_lista = [(n, a, f) for n, a, g, f in straine if vii.get(adresa_probei(a, g)) == LISTA_LIPSA]
	if not moarte and not fara_lista and not mutate and not rezerva:
		return Pregatire()
	cale = scrie_conf_temporar(radacina, set(n for n, _a, _f in moarte + fara_lista))
	if cale is None:
		return Pregatire()
	note = []
	for n, _a in mutate:
		_jurnal('source %s: using the current public repository address' % n)
	for n, a, f in moarte:
		_jurnal('source %s (%s, %s) gives no answer in %d s: skipped for this opkg update' % (
			n, a, os.path.basename(f), TERMEN_TOTAL_S))
		note.append(nota(_t('Sursa de pachete „%s” (%s) nu răspunde; o sar de data asta.') % (n, gazda(a) or a)))
	for n, a, f in fara_lista:
		_jurnal('source %s (%s, %s): the package list is not on the server (404/410): skipped for this opkg update' % (
			n, a, os.path.basename(f)))
		note.append(nota(_t('Sursa de pachete „%s” (%s) nu mai are lista de pachete pe server; o sar de data asta.') % (
			n, gazda(a) or a)))
	return Pregatire(['-f', CONF_TEMPORAR if not radacina or radacina == '/' else cale], moarte + fara_lista, note)


def scrie_conf_temporar(radacina, sarite):
	"""CONF_TEMPORAR: every /etc/opkg/*.conf in opkg order, the src lines of `sarite` commented out; None on error"""
	parti = []
	for cale in fisiere_conf(radacina):
		text = _citeste(cale)
		if text is None:
			continue
		randuri = ['# %s' % cale]
		for rand in text.splitlines():
			p = rand.split()
			if len(p) >= 3 and p[0] in ('src', 'src/gz') and p[1] in sarite:
				rand = '# hds: no answer, skipped for this update: ' + rand
			elif len(p) >= 3 and p[0] in ('src', 'src/gz') and adresa_actuala(p[2]) != p[2]:
				p[2] = adresa_actuala(p[2])
				rand = ' '.join(p)
			if len(p) >= 3 and p[0] in ('src', 'src/gz') and p[1] not in sarite:
				tinta = TransportRezerva.adresa(p[2])
				if tinta != p[2]:
					p[2] = tinta
					rand = ' '.join(p)
			randuri.append(rand)
		parti.append('\n'.join(randuri))
	tinta = _cale(radacina, CONF_TEMPORAR)
	temporar = tinta + '.%d' % os.getpid()
	try:
		dosar = os.path.dirname(tinta)
		if not os.path.isdir(dosar):
			os.makedirs(dosar)
		with open(temporar, 'w', encoding='utf-8') as f:
			f.write('\n'.join(parti) + '\n')
		os.replace(temporar, tinta)
		return tinta
	except (IOError, OSError) as e:
		_jurnal('%s: %s' % (tinta, e))
		try:
			os.unlink(temporar)
		except OSError:
			pass
		return None


def _termina_ramasa(radacina):
	try:
		try:
			from Components import HdsPachete
		except ImportError:      # PC tests: module loaded from the Components folder
			import HdsPachete
		HdsPachete.termina_ramasa(radacina)
	except Exception as e:
		_jurnal('opkg list: %s' % type(e).__name__)


def argumente_update(radacina='/'):
	"""For the callers that run opkg themselves (subprocess, on a worker): the arguments after the program,
	['-f', CONF_TEMPORAR, 'update'] when a foreign source is skipped, else ['update']. Blocking: first waits up to
	ZAVOR_ASTEPTARE_FIR_S for another opkg (the update and the install that usually follows it would get 255).
	COR2412A: then what a stopped opkg has left beside the good list is finished or thrown away."""
	try:
		if not asteapta_zavorul(radacina, ZAVOR_ASTEPTARE_FIR_S):
			_jurnal('another opkg still holds the lock after %d s; running anyway' % ZAVOR_ASTEPTARE_FIR_S)
		_termina_ramasa(radacina)
		return pregateste_update(radacina).prefix + ['update']
	except Exception as e:
		_jurnal('probe: %r' % (e,))
		return ['update']


# ---------------------------------------------------------------- the opkg lock

def zavor_ocupat(radacina='/'):
	"""another opkg holds /run/opkg.lock (Components/HdsActualizari.opkg_ocupat, read from /proc/locks)"""
	if OCUPAT is not None:
		return bool(OCUPAT(radacina))
	try:
		try:
			from Components.HdsActualizari import opkg_ocupat
		except ImportError:
			from HdsActualizari import opkg_ocupat
		return bool(opkg_ocupat(radacina))
	except Exception:
		return False


def text_rezerva():
	return nota(_t('Descărcarea de pe serverul principal a eșuat. Încerc serverul de rezervă.'))


def text_asteptare():
	return nota(_t('Aștept să termine altă operație cu pachetele...'))


def zavor_prins(linie):
	"""the lines opkg 0.10 writes when another opkg holds the lock (seen on the receiver, exit 255):
	"error: opkg_lock: Could not lock /run/opkg.lock: Resource temporarily unavailable."
	"error: opkg_cmd_exec: Command failed to capture privilege lock: Resource temporarily unavailable." """
	return isinstance(linie, str) and ('Could not lock' in linie or 'capture privilege lock' in linie)


def asteapta_zavorul(radacina='/', termen=ZAVOR_ASTEPTARE_S, pas=ZAVOR_PAS_S):
	"""blocking (workers only): True when the lock is free, False after `termen` seconds"""
	sfarsit = time.time() + termen
	while zavor_ocupat(radacina):
		if time.time() >= sfarsit:
			return False
		time.sleep(pas)
	return True
