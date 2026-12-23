# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Downloading the open source of a plugin from Extensions (0.6.6). Only in the
HDSatelit image; used by the TV screen (Screens/HdsExtensii.py, blue button "Download source") and the web page
/extensions (Plugins/Extensions/HdsWebControl/extensii_web.py, same button).

- The button appears ONLY for a package that has the line "Source archive: <file>" in its description (HdsPachete.arhiva_sursa) and comes
  from a source with a known address: the archive sits next to the package in the feed, so its address is the source address, plus the folder
  from Filename (when it has one), plus the archive name. This is how external plugin feed packages are (moneasoftware.com); the source
  is not visible on the site, only on the receiver.
- Priority: USB stick (if space permits), then disk (if no stick or stick
  full); receiver internal memory never. The prompt shows size and location.
- Then download (GET) to <loc>/surse/<file>.partial, with progress, moved to <file> only when complete (as server
  said); on any error (network, loc, stop) the partial file is deleted.
- On server archive error (404, 403, no network, etc.): human-readable message, no crash.
Network and I/O run on a separate thread; screen and page read status (one download at
a time: page and TV show the same). Texts refer to the plugin only by its list title.
Module is enigma-independent for PC testing (root, fake mounts, open)."""
import os
import re
import socket
import time
try:
	from urllib.request import Request, urlopen
	from urllib.error import HTTPError, URLError
except ImportError:  # Python 2 (only for old tests)
	from urllib2 import Request, urlopen, HTTPError, URLError
try:
	import _thread as _fire
except ImportError:  # Python 2 (only for old tests)
	import thread as _fire

try:
	from Components import HdsPachete as P
except ImportError:  # probes on PC: module loaded alone, from the Components folder
	import HdsPachete as P
try:
	from Components import HdsNavigator as N
except ImportError:
	import HdsNavigator as N

UA = 'hdsatelit-receptor/1'
DOSAR = 'surse'                    # <stick or disk>/surse/<archive>
REZERVA = 4 * 1024 * 1024          # Free space on stick or disk exceeding archive size.
REZERVA_FARA_MARIME = 256 * 1024 * 1024   # When server does not report size.
TIMP_HEAD = 20
TIMP_CITIRE = 30
BUCATA = 64 * 1024
# Storage locations: mounts under /media and /run/media (stick, disk; image mounts stick to
# /run/media/<label>-sda1 and links /media/hdd to it, Components/Harddisk.py); no network, memory (tmpfs),
# or automounts. Only /proc/mounts entries: a /run/media folder without a stick is internal memory.
RADACINI_MONTARI = ('/media/', '/run/media/')
RADACINA_LEGATURI = '/media'
TIPURI_FARA = ('tmpfs', 'ramfs', 'devtmpfs', 'proc', 'sysfs', 'autofs', 'squashfs', 'overlay', 'iso9660', 'udf')

_DOSAR_FISIER = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._+~\-]{0,120}(?:/[A-Za-z0-9][A-Za-z0-9._+~\-]{0,120}){0,4}\Z')


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: text is translated upon use."""
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print('[HdsSursaPachet] %s' % text)


TEXT_NEGASIT = N_('Sursa deschisă (open source) nu a fost găsită în acest feed pentru acest plugin.')


# ---------------------------------------------------------------- archive address

def adresa_arhivei(catalog, p):
	"""(address, file) of a package source archive, or None (if "Source archive:" row or http/https
	source is missing); button shown only if not None."""
	if p is None or not getattr(p, 'arhiva', '') or not getattr(p, 'sursa', ''):
		return None
	baza = (catalog.configurare.adresa(p.sursa) or '').rstrip('/')
	if not baza.startswith(('https://', 'http://')) or '?' in baza or '#' in baza:
		return None
	f = getattr(p, 'fisier', '') or ''
	if '/' in f:
		dosar = f.rsplit('/', 1)[0]
		while dosar.startswith('./'):
			dosar = dosar[2:]
		if dosar:
			if not _DOSAR_FISIER.match(dosar) or '..' in dosar.split('/'):
				return None
			baza = baza + '/' + dosar
	return baza + '/' + p.arhiva, p.arhiva


# ---------------------------------------------------------------- location

def _liber(cale):
	try:
		st = os.statvfs(cale)
		return st.f_bavail * st.f_frsize
	except (OSError, AttributeError):
		return None


def _legatura(punct, radacina=RADACINA_LEGATURI):
	"""Name under /media pointing to mount (/media/hdd -> /run/media/HD SATELIT-sda1) for display;
	dot if none."""
	try:
		real = os.path.realpath(punct)
		for n in sorted(os.listdir(radacina)):
			p = os.path.join(radacina, n)
			if os.path.islink(p) and os.path.realpath(p) == real:
				return p
	except OSError:
		pass
	return punct


def locuri(montari=None, liber=None, amovibil=None, legatura=None):
	"""[(point, type, liber_octeti)] of sticks and disks mounted under /media or /run/media, sticks
	first: type 'stick' (/sys/block/<disk>/removable = 1) or 'disk'; point is the name under /media when the
	image put a link to the mount. No network, memory or read-only mounts."""
	montari = N.readMountTable() if montari is None else montari
	liber = liber or _liber
	amovibil = amovibil or N.removableDisk
	legatura = legatura or _legatura
	rez = []
	for punct, (sursa, tip) in sorted(montari.items()):
		if not punct.startswith(RADACINI_MONTARI) or tip in TIPURI_FARA or tip in N.NETWORK_FS:
			continue
		if N.isNetworkSource(sursa, tip) or not sursa.startswith('/dev/'):
			continue
		if punct.startswith(('/media/net', '/media/autofs')):
			continue
		dispozitiv = sursa[5:]
		e_stick = amovibil(dispozitiv)
		fel = 'stick' if e_stick or (e_stick is None and N._usbDisk(dispozitiv) and punct.startswith('/media/usb')) else 'disc'
		rez.append((legatura(punct), fel, liber(punct)))
	rez.sort(key=lambda x: (x[1] != 'stick', x[0]))
	return rez


def alege_loc(marime, montari=None, liber=None, amovibil=None, scriere=None, legatura=None):
	"""(point, type) where the archive of `marime` bytes is saved (None = unknown): first stick with enough space,
	otherwise first disk with enough space; (None, None) when neither (internal memory is never used)"""
	nevoie = (marime + REZERVA) if marime else REZERVA_FARA_MARIME
	scriere = scriere or (lambda cale: os.access(cale, os.W_OK))
	for punct, fel, l in locuri(montari, liber, amovibil, legatura):
		if l is not None and l >= nevoie and scriere(punct):
			return punct, fel
	return None, None


# Size warning in prompt: "large" from 100 MB, "very large" from 1 GB (none below 100 MB).
MARE = 100 * 1024 * 1024
FOARTE_MARE = 1024 * 1024 * 1024
_SUFIX_DISPOZITIV = re.compile(r'-(?:sd[a-z]+[0-9]*|mmcblk[0-9]+p[0-9]+|nvme[0-9]+n[0-9]+p[0-9]+)\Z')


def eticheta_loc(punct):
	"""Stick or disk label ("HD SATELIT") from /run/media/<label>-sda1 mount name (Harddisk.py);
	'' if none."""
	try:
		nume = os.path.basename(os.path.realpath(punct or '').rstrip('/'))
	except (OSError, ValueError):
		return ''
	if not os.path.realpath(punct or '').startswith('/run/media/'):
		return ''
	eticheta = _SUFIX_DISPOZITIV.sub('', nume).strip()
	return '' if not eticheta or eticheta == nume and nume.startswith(('sd', 'mmcblk')) else eticheta


def text_loc(fel, eticheta=''):
	"""HD SATELIT stick, X disk; no label: USB stick, disk."""
	if eticheta:
		return (_t(N_('stick-ul %s')) if fel == 'stick' else _t(N_('discul %s'))) % eticheta
	return _t(N_('stick-ul USB')) if fel == 'stick' else _t(N_('disc'))


# ---------------------------------------------------------------- download

class Descarcare(object):
	"""A package source download, from size request to file on stick. Phases: 'size' (HEAD on
	wire) -> 'question' (size and location known) | 'not-found' (archive does not respond) | 'no-space';
	'question' -> start() -> 'working' -> 'ready' | 'error' | 'stopped'. Fields written by thread; `faza` last."""

	def __init__(self, adresa, fisier, titlu, feed, deschide=None, montari=None, liber=None, amovibil=None,
			scriere=None):
		self.adresa = adresa
		self.fisier = fisier
		self.titlu = titlu              # Plugin title from list.
		self.feed = feed                # Feed name, as in Extensions.
		self.deschide = deschide or urlopen
		self._loc = (montari, liber, amovibil, scriere)
		self.faza = 'marime'
		self.marime = None
		self.citit = 0
		self.punct = None
		self.fel = None
		self.cale = ''
		self.motiv = ''
		self.cod = None                 # Server response to HEAD (for log).
		self.eticheta = ''              # Stick or disk label ("HD SATELIT") if available.
		self.pornit = time.time()
		self._opreste = False

	# -- 1. Size and location

	def afla(self, pe_fir=True):
		if pe_fir:
			_fire.start_new_thread(self._afla, ())
		else:
			self._afla()
		return self

	def _afla(self):
		try:
			r = self.deschide(Request(self.adresa, headers={'User-Agent': UA, 'Cache-Control': 'no-cache'},
				method='HEAD'), timeout=TIMP_HEAD)
			try:
				self.cod = getattr(r, 'status', None) or r.getcode()
				lungime = r.headers.get('Content-Length')
			finally:
				try:
					r.close()
				except Exception:
					pass
			if self.cod != 200:
				raise ValueError('HTTP %s' % self.cod)
			try:
				self.marime = int(lungime) if lungime is not None else None
			except ValueError:
				self.marime = None
			if self.marime is not None and self.marime <= 0:
				raise ValueError('marime %s' % self.marime)
		except HTTPError as e:
			self.cod = e.code
			self._negasit('HTTP %s' % e.code)
			return
		except (URLError, socket.timeout, socket.error, OSError, ValueError) as e:
			self._negasit(str(getattr(e, 'reason', e)))
			return
		except Exception as e:
			self._negasit('%s: %s' % (e.__class__.__name__, e))
			return
		montari, liber, amovibil, scriere = self._loc
		self.punct, self.fel = alege_loc(self.marime, montari, liber, amovibil, scriere)
		self.eticheta = eticheta_loc(self.punct) if self.punct else ''
		if self.punct is None:
			self.faza = 'fara-loc'
			return
		self.cale = '%s/%s/%s' % (self.punct.rstrip('/'), DOSAR, self.fisier)
		self.faza = 'intrebare'

	def _negasit(self, detaliu):
		_jurnal('sursa negasita: %s (%s)' % (self.adresa, detaliu))
		self.motiv = detaliu
		self.faza = 'negasit'

	# -- 2. download

	def porneste(self, pe_fir=True):
		if self.faza != 'intrebare':
			return False
		self.faza = 'lucru'
		self.citit = 0
		self.pornit = time.time()
		if pe_fir:
			_fire.start_new_thread(self._descarca, ())
		else:
			self._descarca()
		return True

	def opreste(self):
		"""Abort request: thread stops at next chunk and deletes partial file."""
		if self.faza == 'lucru':
			self._opreste = True
			return True
		return False

	def _descarca(self):
		partial = self.cale + '.partial'
		try:
			os.makedirs(os.path.dirname(self.cale), exist_ok=True)
		except OSError as e:
			return self._eroare(e, partial)
		try:
			r = self.deschide(Request(self.adresa, headers={'User-Agent': UA, 'Cache-Control': 'no-cache'}),
				timeout=TIMP_CITIRE)
			try:
				cod = getattr(r, 'status', None) or r.getcode()
				if cod != 200:
					raise HTTPError(self.adresa, cod, 'HTTP %s' % cod, None, None)
				with open(partial, 'wb') as f:
					while True:
						if self._opreste:
							break
						bucata = r.read(BUCATA)
						if not bucata:
							break
						f.write(bucata)
						self.citit += len(bucata)
						if self.marime is not None and self.citit > self.marime:
							raise ValueError('mai mult decat a spus serverul')
					f.flush()
					os.fsync(f.fileno())
			finally:
				try:
					r.close()
				except Exception:
					pass
			if self._opreste:
				self._sterge(partial)
				self.faza = 'oprit'
				return
			if self.marime is not None and self.citit != self.marime:
				raise ValueError('descarcat %d din %d' % (self.citit, self.marime))
			os.replace(partial, self.cale)
		except HTTPError as e:
			return self._eroare('HTTP %s' % e.code, partial, negasit=True)
		except Exception as e:
			return self._eroare(e, partial)
		self.faza = 'gata'
		_jurnal('sursa descarcata: %s (%d octeti)' % (self.cale, self.citit))

	@staticmethod
	def _sterge(cale):
		try:
			os.remove(cale)
		except OSError:
			pass

	def _eroare(self, e, partial, negasit=False):
		self._sterge(partial)
		self.motiv = str(getattr(e, 'strerror', None) or getattr(e, 'reason', None) or e)
		_jurnal('descarcarea sursei: %s (%s)' % (self.adresa, self.motiv))
		if negasit:
			self.faza = 'negasit'
			return
		self.loc_plin = getattr(e, 'errno', None) == 28
		self.faza = 'eroare'

	# -- Texts, identical on TV and page.

	def procent(self):
		if not self.marime:
			return 0
		return max(0, min(100, int(self.citit * 100 // self.marime)))

	def text_negasit(self):
		return '%s\n%s' % (_t(TEXT_NEGASIT), _t('Feedul: %s · Pluginul: %s') % (self.feed, self.titlu))

	def text_fara_loc(self):
		return _t('Nu am găsit un stick USB sau un disc cu loc liber destul pentru sursa pluginului %s (%s). Pune un '
			'stick USB și încearcă din nou. În memoria receptorului nu se descarcă.') % (self.titlu, self.text_marime())

	def text_marime(self):
		return P.marime_text(self.marime) if self.marime else _t('mărime necunoscută')

	def loc_text(self):
		return text_loc(self.fel, self.eticheta)

	def intrebare(self):
		"""Download source Alfa 2.26.09-11968 (1.2 MB) to HD SATELIT stick?"""
		if self.marime:
			return _t('Descarci sursa %s (%s) pe %s?') % (self.titlu, self.text_marime(), self.loc_text())
		return _t('Descarci sursa %s pe %s?') % (self.titlu, self.loc_text())

	def randuri(self):
		"""[(label, value)] of prompt: archive, size, location (stick/disk and path), feed."""
		return [(_t('Arhiva'), self.fisier), (_t('Mărimea'), self.text_marime()),
			(_t('Locul'), '%s: %s' % (self.loc_text(), self.cale)), (_t('Feedul'), self.feed)]

	def avertisment(self):
		"""Only for large files: "large" from 100 MB, "very large" from 1 GB; else ''."""
		if self.marime and self.marime >= FOARTE_MARE:
			return _t('E un fișier foarte mare (%s); descărcarea poate dura mult.') % self.text_marime()
		if self.marime and self.marime >= MARE:
			return _t('E un fișier mare (%s).') % self.text_marime()
		return ''

	def detalii(self):
		"""Prompt rows on web page: same as on TV, then warning (only for large file)."""
		a = self.avertisment()
		return ['%s: %s' % r for r in self.randuri()] + ([a] if a else [])

	def text_progres(self):
		if self.marime:
			return _t('%s din %s') % (P.marime_text(self.citit) or '0 B', P.marime_text(self.marime))
		return P.marime_text(self.citit) or '0 B'

	def text_sfarsit(self):
		if self.faza == 'gata':
			return _t('Gata. Sursa pluginului %s este în %s') % (self.titlu, self.cale)
		if self.faza == 'oprit':
			return _t('Descărcarea a fost oprită. Nu a rămas niciun fișier pe jumătate.')
		if self.faza == 'negasit':
			return self.text_negasit()
		if getattr(self, 'loc_plin', False):
			return _t('Nu mai este loc pe %s. Nu a rămas niciun fișier pe jumătate.') % self.loc_text()
		return _t('Descărcarea sursei nu a reușit. Verifică legătura la internet și încearcă din nou. Nu a rămas niciun '
			'fișier pe jumătate.')

	def stare(self):
		"""Status for web page (JSON)."""
		return {'faza': self.faza, 'titlu': self.titlu, 'feed': self.feed, 'fisier': self.fisier,
			'marime': self.marime, 'citit': self.citit, 'procent': self.procent(), 'progres': self.text_progres(),
			'cale': self.cale if self.faza == 'gata' else '', 'mesaj': self.text_sfarsit() if self.faza in
			('gata', 'oprit', 'negasit', 'eroare') else (self.text_fara_loc() if self.faza == 'fara-loc' else '')}


# Current process download (TV and web page): at most one active.
_CURENTA = {'d': None}


def curenta():
	return _CURENTA['d']


def in_lucru():
	d = _CURENTA['d']
	return d is not None and d.faza in ('marime', 'lucru')


def noua(catalog, p, titlu, feed, **kw):
	"""(Download, None) started with size check, or (None, reason) if another is active or package has no source."""
	if in_lucru():
		return None, _t('Se descarcă deja o sursă. Așteaptă să se termine.')
	a = adresa_arhivei(catalog, p)
	if a is None:
		return None, '%s\n%s' % (_t(TEXT_NEGASIT), _t('Feedul: %s · Pluginul: %s') % (feed, titlu))
	pe_fir = kw.pop('pe_fir', True)
	d = Descarcare(a[0], a[1], titlu, feed, **kw)
	_CURENTA['d'] = d
	d.afla(pe_fir)
	return d, None


def uita(d):
	"""A download not yet started (size or prompt) where user clicked Cancel or closed window;
	no longer current (web page card removed); started or finished ones remain."""
	if d is not None and _CURENTA['d'] is d and d.faza in ('marime', 'intrebare'):
		_CURENTA['d'] = None


def fisier_descarcat():
	"""Path of last downloaded archive (for web page: file provided to browser), or None."""
	d = _CURENTA['d']
	if d is None or d.faza != 'gata' or not d.cale or not os.path.isfile(d.cale):
		return None
	return d.cale
