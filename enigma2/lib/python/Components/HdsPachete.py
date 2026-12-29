# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Extension manager data (Screens/HdsExtensii.py). Only in HDSatelit image.

Reads directly, without commands, files that opkg keeps on the receiver:
  - configuration (/etc/opkg/*.conf): sources (src, src/gz), architectures, folders, signature verification;
  - lists downloaded by `opkg update` (a Packages file on source, in lists_dir);
  - installed package status (status_file) and files of each package (info_dir/<package>.list).
Installation, deletion, and update are done by opkg (Components/Ipkg.py, without shell); nothing is started here.

Safety: texts in lists (names, descriptions) are only displayed. A package can be installed only if its name
passes nume_valid() and exists in a configured source (HD Satelit or one added by the user in
/etc/opkg/hds-surse-utilizator.conf, written only from here, with verified names and addresses); a .ipk file only
from stick, disk, network or /tmp. Packages outside the HD Satelit source are shown as such (source and address).
The module does not depend on enigma, so it can be tested on PC (root parameter)."""
import os
import posixpath
import re
import stat
import tarfile
import io
import json
import time
import zlib
import hashlib
import sys
from collections import OrderedDict
from threading import RLock, local, main_thread
from types import SimpleNamespace
from sys import getsizeof
try:
	from urllib.parse import urlsplit
except ImportError:  # Python 2 (only for old tests)
	from urlparse import urlsplit
try:
	import _thread as _fire
except ImportError:  # Python 2 (only for old tests)
	import thread as _fire

def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself if it doesn't exist (PC probes)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text
# file that turns a package folder into a plugin: plugin.py/.pyc/.pyo or compiled as a native module (plugin.so,
# plugin.cpython-314-<arch>.so, plugin.abi3.so), same as PluginComponent.numeFisierePlugin
_DOSAR_PLUGIN = re.compile(r'^(.*?/Plugins/[^/]+/[^/]+)(?:/|$)')
_FISIER_PLUGIN = re.compile(
	r'^(.*?/Plugins/[^/]+/[^/]+)/plugin(?:\.py|\.pyc|\.pyo|\.so|\.cpython-[^/]+\.so|\.abi3\.so)$')
# clock for search duration: receiver time jumps at startup (TDT, NTP), and "responds slowly" must not appear from
# the jump (Python 2: time.time)
_ceas = getattr(time, 'monotonic', time.time)

# FIR1512A (15.12.2026): workers reading the catalog (Extensions on TV and web page, plans, updates) are Python
# threads in the enigma2 process. They hold the GIL in slices of 5 ms, and the interface waits for its turn after
# every disk read: on Zgemma H8.2H (HiSilicon, like SF8008) the catalog thread carried a probe "key" (20 os.stat
# + 1 ms Python, one at 300 ms) from 13 ms median to 44 ms, with p95 1,5 s (and ast.parse, see HdsVersiunePlugin).
# Long loops call _yield(): on a worker, as long as a key or zap window lasts (Tools.HdsFereastraZap: 1 s after
# key, 3 s after zap) work stops, but at most ASTEPTARE_MAXIMA_S in a row (whoever presses without stopping
# still sees their list); the key or zap before the thread's first _yield (e.g., OK that opened Extensions and requested
# the catalog) do not stop it: the requested work starts immediately. Otherwise it releases the GIL
# PAUZA_LUCRU_S after every FELIE_LUCRU_S of work. With
# them the probe key: 13 ms median, p95 22 ms, none over 50 ms. On the main thread _yield does nothing.
FELIE_LUCRU_S = .002
PAUZA_LUCRU_S = .001
ASTEPTARE_MAXIMA_S = 4.0
PAS_ASTEPTARE_S = .05
_ID_PRINCIPAL = main_thread().ident
_stare_fir = local()
# work slice is measured with fine clock: time.monotonic has 16ms steps on some systems (Windows, Python 3.12)
_ceas_felie = getattr(time, 'perf_counter', _ceas)


def _cedeaza():
	if _fire.get_ident() == _ID_PRINCIPAL:
		return
	st = _stare_fir
	inceput = getattr(st, 'inceput', None)
	if inceput is None:
		inceput = st.inceput = _ceas()
	zap = sys.modules.get('Tools.HdsFereastraZap')
	fereastra = getattr(zap, 'ramas', None)
	if fereastra is not None:
		def ramas():
			try:
				return fereastra(de_la=inceput)
			except TypeError:            # HdsFereastraZap from before de_la
				return fereastra()
		try:
			r = ramas()
			if not r:
				st.de_la = None          # no window: next wait starts from zero
			else:
				de_la = getattr(st, 'de_la', None)
				if de_la is None:
					de_la = st.de_la = _ceas()
				while r and _ceas() - de_la < ASTEPTARE_MAXIMA_S:
					time.sleep(min(PAS_ASTEPTARE_S, r))
					st.felie = _ceas_felie()
					r = ramas()
		except Exception:
			pass
	if _ceas_felie() - getattr(st, 'felie', 0.0) >= FELIE_LUCRU_S:
		time.sleep(PAUZA_LUCRU_S)
		st.felie = _ceas_felie()
try:
	from Components.HdsNavigator import readMountTable, NETWORK_FS
except ImportError:  # PC tests: module loaded alone, from Components folder
	from HdsNavigator import readMountTable, NETWORK_FS
try:
	from Components import HdsPluginuriImagine as I
except ImportError:  # probes on PC
	import HdsPluginuriImagine as I
# packages only for Python 2 (0.6.8): by feed list (Package.python2) and by file (FisierIpk.python2)
try:
	from Components import HdsPython2 as H
except ImportError:  # PC tests
	try:
		import HdsPython2 as H
	except ImportError:  # module loaded alone, from a path: neighbor in the same folder
		import importlib.util
		_spec = importlib.util.spec_from_file_location('HdsPython2',
			os.path.join(os.path.dirname(os.path.abspath(__file__)), 'HdsPython2.py'))
		H = importlib.util.module_from_spec(_spec)
		_spec.loader.exec_module(H)

PREFIX = 'enigma2-plugin-'
# 0.7.7 (BSC, e-mail 6525, Vu+ Solo SE): packages without extension prefixes that the image adds from the feed on demand (Vu+
# blind scan program, Components/HdsCautareOarba.InstalareVuplus). They enter the catalog (_toate: planInstalare and their
# name-based search), but not the Extensions lists (se_arata requires the prefix). Until 0.7.6, the catalog only held
# enigma2-plugin-*, so the Vu+ program was never found: after downloading the list, it would say "not in the internet list".
PACHETE_APLICATII = frozenset(('hds-navigator', 'enigma2-hdsatelit-youtube'))
# JLF1312A (0.8.2): media servers (Components/HdsServereMedia: DLNA with MiniDLNA or Gerbera, Navidrome, Jellyfin), added at
# first boot from Menu > Settings > Network > Media servers; hds-servere-media comes as a dependency for each.
PACHETE_SERVERE_MEDIA = frozenset(('hds-servere-media', 'minidlna', 'gerbera', 'navidrome', 'jellyfin-server'))
PACHETE_LA_CERERE = frozenset(('vuplus-blindscan-dvbs-utils', 'hds-calibration-assets')) | PACHETE_APLICATII | PACHETE_SERVERE_MEDIA

def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use with _t."""
	return text


FOOTONSAT_DESCRIPTION = N_('Vezi programul meciurilor, scorurile în direct și canalele care transmit meciurile prin satelit.')

OWN_PACKAGE_TEXTS = {
	'hds-calibration-assets': (N_('Semnale de calibrare'), N_('Semnale video pentru reglarea imaginii și sincronizarea sunetului.')),
	'enigma2-plugin-extensions-ajpanel-unelte': (N_('AJPanel optional tools'), N_('Installs command-line tools for AJPanel. Install AJPanel itself separately; this package has no screen.')),
	'enigma2-plugin-extensions-ipaudio-dependinte': (N_('IPAudioPro optional tools'), N_("Provides audio utilities and Python modules for a compatible IPAudioPro plugin. Install the author's plugin separately.")),
	'enigma2-plugin-extensions-opkg-tools': (N_('GNU ar for IPK packages'), N_('Installs GNU ar from binutils for reading and creating IPK and DEB packages. This package has no screen.')),
	'p7zip': (N_('7-Zip compatibility package'), N_('Provides 7za through 7-Zip for plugins that request p7zip. This package has no screen.')),
	# NSF0512A (Eduard 05.12 22:09): when the small browser is good and where YouTube and Netflix work
	'enigma2-plugin-extensions-hdsnavigatormic': (N_('Navigator web mic'), N_('Bun pentru pagini simple, știri, forumuri și site-ul nostru: pornește repede și folosește cam 30 MB. YouTube și Netflix merg în navigatorul mare sau în aplicațiile lor.')),
}


# categories, in tab order; label and icon (skin: lists/ext_<icon>_<88|160>.png, HdsExtensiiImage)
CATEGORII = (
	('limbi', N_('Limbi'), 'altele'),
	('extensions', N_('Extensii'), 'extensii'),
	('systemplugins', N_('Setări de sistem'), 'sistem'),
	('skins', N_('Skinuri'), 'skinuri'),
	('acces', N_('Acces condiționat'), 'emulatoare'),
	('settings', N_('Liste de canale'), 'liste'),
	('picons', N_('Sigle canale'), 'sigle'),
	('drivers', N_('Drivere'), 'sistem'),
	('display', N_('Afișaj'), 'sistem'),
	('weblinks', N_('Legături web'), 'extensii'),
	('altele', N_('Altele'), 'altele'),
)
# category of access module packages in enigma2 feeds: a single word (lowercase only) ending in "cams"
TIPAR_CATEGORIE_ACCES = re.compile(r'^[a-z]+cams$')
ETICHETE = dict((c, e) for c, e, _i in CATEGORII)
ICOANE = dict((c, i) for c, _e, i in CATEGORII)
ORDINE = dict((c, n) for n, (c, _e, _i) in enumerate(CATEGORII))

# packages that are hidden (installed only as dependencies): common code for HD Satelit plugins
ASCUNSE = frozenset(('enigma2-plugin-extensions-hdsatelit-comun',))
SUFIXE_ASCUNSE = ('-dev', '-dbg', '-doc', '-src', '-staticdev', '-po', '-meta')
# team test packages (unelte/proba_receptor) live in the public feed but are put only by the remote help; listed only when
# already installed on this receiver (pirobi1, LinuxSat 164215 #973188)
PREFIX_PROBA = 'enigma2-plugin-hds-proba-'

# an opkg package name: lowercase letters, digits, and + - . ; never starting with '-' (it would be read as
# an option) (same pattern as in Components/Ipkg.py, which re-verifies it just before starting opkg)
# \Z, not $: $ allows a newline at the end ("Package: x" followed by a " ." line in the list)
_NUME = re.compile(r'^[a-z0-9][a-z0-9+.\-]{0,120}\Z')

# HD Satelit sources: address on hdsatelit.com (or a subdomain); the others are external sources
DOMENIU_HDS = 'hdsatelit.com'
# OPK1: prefix of the lines the image adds to the opkg output (same value as Components/HdsSurseOpkg.PREFIX_NOTA)
PREFIX_NOTA = '[HDS] '
# file with user-added sources (written only by the manager)
FISIER_SURSE_UTILIZATOR = '/etc/opkg/hds-surse-utilizator.conf'
_NUME_SURSA = re.compile(r'^[a-z0-9][a-z0-9_.\-]{0,31}\Z')
_ADRESA_SURSA = re.compile(r'^https?://[A-Za-z0-9](?:[A-Za-z0-9.\-]{0,252})(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~%/+\-]*)?\Z')
# where a .ipk file can be installed from (as in Components/Ipkg.py: PACKAGE_FILE_ROOTS, without the image folder)
RADACINI_FISIERE = ('/media', '/hdd', '/mnt', '/autofs', '/tmp')
# where the real path of an .ipk to be installed might also be (0.6.20): the system mounts sticks and disks in
# /run/media/<label>-<device> (Components/Harddisk.py, SYSTEM_MOUNT_BASE), and /media/hdd and /hdd are links to there;
# /tmp is a link to /var/volatile/tmp. Without them, no file from a stick or disk would install from the From
# file tab (reproduced on the receiver)
RADACINI_REALE = ('/run/media', '/var/volatile/tmp')
# network locations where .ipk file search does not enter automatically (only when the user opens them): the
# usual enigma2 image ones and any network mount from /proc/mounts (types from Components/HdsNavigator.py, plus
# autofs: an entry in the automount folder starts the mount); a //server/... source is also network
LOCURI_RETEA = ('/media/net', '/media/autofs', '/autofs')
TIPURI_RETEA = tuple(NETWORK_FS) + ('autofs', 'ncpfs', 'fuse.rclone')

def nume_valid(nume):
	return isinstance(nume, str) and _NUME.match(nume) is not None


# ---------------------------------------------------------------- versions (dpkg/opkg algorithm)

def _ordine(c):
	if c.isdigit():
		return 0
	if c.isascii() and c.isalpha():
		return ord(c)
	if c == '~':
		return -1
	return ord(c) + 256


def _verrevcmp(a, b):
	i = j = 0
	la, lb = len(a), len(b)
	while i < la or j < lb:
		while (i < la and not a[i].isdigit()) or (j < lb and not b[j].isdigit()):
			ac = _ordine(a[i]) if i < la and not a[i].isdigit() else 0
			bc = _ordine(b[j]) if j < lb and not b[j].isdigit() else 0
			if ac != bc:
				return -1 if ac < bc else 1
			if i < la and not a[i].isdigit():
				i += 1
			if j < lb and not b[j].isdigit():
				j += 1
		while i < la and a[i] == '0':
			i += 1
		while j < lb and b[j] == '0':
			j += 1
		diferenta = 0
		while i < la and a[i].isdigit() and j < lb and b[j].isdigit():
			if not diferenta:
				diferenta = ord(a[i]) - ord(b[j])
			i += 1
			j += 1
		if i < la and a[i].isdigit():
			return 1
		if j < lb and b[j].isdigit():
			return -1
		if diferenta:
			return -1 if diferenta < 0 else 1
	return 0


def _desparte(v):
	v = (v or '').strip()
	epoca = 0
	if ':' in v:
		e, v = v.split(':', 1)
		try:
			epoca = int(e)
		except ValueError:
			epoca = 0
	if '-' in v:
		v, rev = v.rsplit('-', 1)
	else:
		rev = ''
	return epoca, v, rev


def compara_versiuni(a, b):
	"""-1, 0 or 1, like `opkg compare-versions`."""
	ea, va, ra = _desparte(a)
	eb, vb, rb = _desparte(b)
	if ea != eb:
		return -1 if ea < eb else 1
	r = _verrevcmp(va, vb)
	if r:
		return r
	return _verrevcmp(ra, rb)


# NCM0712A (07.12.2026): access modules (softcam) placed by someone from elsewhere, with same package name as
# ours. Since 06.12 our NCam has epoch 1 (F70R0612: image build made 15.8+git109230, newer than feed-070), so for opkg
# any 1:... is newer than any version without epoch. Someone else's NCam V16.0-r0 (JAKITAKI, forum 827; robiul, AS644)
# appeared then in Updates as "update" to 1:15.8+git10956 and "Update all" downgrades it (until epoch it didn't
# appear: for opkg V16.0 > 15.8+git...). Rule: an installed softcam is OURS when its opkg info list has file
# /usr/share/hdsatelit/cam/<module>.json (we put it on all our packages, from feed and from image, since 28.10.2026; the
# one before, 0+git10902, is anyway smaller). Over a foreign one, a version that wins ONLY by epoch (its epoch
# higher) is an update only if it's newer and without epoch, as before epoch (V16.0 and 16.0 stay, 15.6 updates). For
# the same base release keep opkg ordering on our builds (15.8+git109230-r7 -> 1:15.8+git10956).
PREFIX_SOFTCAM = 'enigma2-plugin-softcams-'
NCAM = PREFIX_SOFTCAM + 'ncam'
DOSAR_INFO_CAM = '/usr/share/hdsatelit/cam/'


def e_softcam(nume):
	return isinstance(nume, str) and nume.startswith(PREFIX_SOFTCAM)


def fara_epoca(v):
	"""Version without epoch ("1:15.8+git10956+43aae89-r2" -> "15.8+git10956+43aae89-r2")."""
	return (v or '').strip().split(':', 1)[-1] if ':' in (v or '') else (v or '').strip()


def versiune_de_actualizat(nume, noua, instalata):
	"""Check update eligibility without changing opkg ordering for dependency resolution."""
	if compara_versiuni(noua, instalata) <= 0:
		return False
	# The feed adds an epoch to AIO Panel. It must not turn 18.2.3 -> 1:18.2.1+hds2-r0
	# into an upgrade. Keep epoch and revision updates within the same release.
	if nume in ('enigma2-plugin-extensions-panelaio', 'enigma2-plugin-systemplugins-panelaio'):
		return compara_versiuni(fara_epoca(noua), fara_epoca(instalata)) >= 0
	return True


def lista_softcam_nostru(randuri):
	"""True when the lines of a package's opkg list (info_dir/<package>.list, "path<TAB>mode") have the info file of
	an access module made by us (/usr/share/hdsatelit/cam/<module>.json)."""
	for r in randuri or ():
		r = r.split('\t', 1)[0].strip()
		if r.startswith(DOSAR_INFO_CAM) and r.endswith('.json') and '/' not in r[len(DOSAR_INFO_CAM):]:
			return True
	return False


def sursa_noastra(adresa):
	"""address of one of our feeds (hdsatelit.com and its subdomains, the external feed on moneasoftware.com): only there does it
	put our epoch; an epoch from another feed remains its own and opkg decides on its own"""
	try:
		gazda_ = (urlsplit(adresa or '').hostname or '').lower()
	except ValueError:
		return False
	return any(gazda_ == g or gazda_.endswith('.' + g) for g in (DOMENIU_HDS, 'moneasoftware.com'))


def softcam_al_nostru(nume, radacina='/', conf=None):
	"""True when the installed softcam `nume` is made by us (its opkg list from info_dir has /usr/share/hdsatelit/cam/*.json)."""
	try:
		dosar = conf.info_dir if conf is not None else citeste_configurarea(radacina).info_dir
	except Exception:
		dosar = DOSAR_INFO
	return lista_softcam_nostru(_randuri(os.path.join(_cale(radacina, dosar), nume + '.list')))


def schimba_sursa_ncam(instalat, candidat, dosar_info, al_nostru):
	"""Compare installed provenance with the selected HDS feed, independently of epoch."""
	campuri = ('maintainer', 'source')
	control = {}
	if not all(instalat.get(k) for k in campuri):
		# Some opkg versions omit these fields in status. Ignore stale control files.
		for s in citeste_strofe(os.path.join(dosar_info, NCAM + '.control')):
			if s.get('package') == NCAM and s.get('version') == instalat.get('version'):
				control = s
				break
	identificat = False
	for k in campuri:
		vechi = (instalat.get(k) or control.get(k) or '').strip().casefold()
		nou = candidat.get(k, '').strip().casefold()
		if vechi and nou:
			if vechi != nou:
				return True
			identificat = True
	# Legacy indexes with no provenance on either side retain the epoch rule.
	return not al_nostru and not identificat and any(
		instalat.get(k) or control.get(k) or candidat.get(k) for k in campuri)


def _baza_softcam(versiune):
	"""Extract the numeric release before build metadata, ignoring an optional V prefix."""
	m = re.match(r'[vV]?([0-9]+(?:\.[0-9]+)*)', versiune)
	if not m:
		return ''
	parts = m.group(1).split('.')
	# Keep 16, 16.0 and 16.0.0 on the same release.
	while len(parts) > 1 and not parts[-1].strip('0'):
		parts.pop()
	return '.'.join(parts)


def coboara_softcam_strain(nume, noua, instalata, al_nostru):
	"""Reject older releases from any feed, then apply the foreign package epoch rule."""
	if not e_softcam(nume) or not noua or not instalata:
		return False
	epoca_noua, versiune_noua, _ = _desparte(noua)
	epoca_instalata, versiune_instalata, _ = _desparte(instalata)
	# Neither a mirror nor a package marker can turn V16.0 -> 1:15.8+git into an upgrade.
	baza_noua = _baza_softcam(versiune_noua)
	baza_instalata = _baza_softcam(versiune_instalata)
	if baza_noua and baza_instalata and _verrevcmp(baza_noua, baza_instalata) < 0:
		return True
	if epoca_noua <= epoca_instalata:
		return False
	if callable(al_nostru):
		try:
			al_nostru = al_nostru()
		except Exception:
			al_nostru = None
	if al_nostru:
		return False
	return compara_versiuni(fara_epoca(noua), fara_epoca(instalata)) <= 0


# ---------------------------------------------------------------- texts

def marime_text(octeti):
	"""34 KB, 1.2 MB, 2.3 GB (Romanian comma); '' if unknown."""
	try:
		n = int(octeti)
	except (TypeError, ValueError):
		return ''
	if n <= 0:
		return ''
	if n < 1024:
		return '%d B' % n
	if n < 1024 * 1024:
		return '%d KB' % max(1, int(round(n / 1024.0)))
	mb = n / (1024.0 * 1024.0)
	if mb < 10:
		return ('%.1f MB' % mb).replace('.', ',')
	if mb < 1024:
		return '%d MB' % int(round(mb))
	gb = mb / 1024.0
	if gb < 10:
		return ('%.1f GB' % gb).replace('.', ',')
	return '%d GB' % int(round(gb))


_ANSI = re.compile(r'\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-_]')
_CONTROALE = re.compile(r'[\x00-\x09\x0b-\x1f\x7f]')


def text_utf8(text):
	"""text that can be sent to the interface: a filename that is not UTF-8 (FAT stick mounted without utf8) comes from
	Python with surrogates (surrogateescape), which the list would pass on as NULL (elistboxcontent.cpp) and setText
	refuses; here they become '?'"""
	text = text or ''
	try:
		text.encode('utf-8')
		return text
	except UnicodeEncodeError:
		return text.encode('utf-8', 'replace').decode('utf-8')


def e_utf8(text):
	"""True if the text (a path) can be given as an argument to a program: no surrogates"""
	try:
		text.encode('utf-8')
		return True
	except (UnicodeEncodeError, AttributeError):
		return False


def _curat(text, maxim=400):
	"""Text in lists, for display only: no terminal sequences or control characters, at most `maximum`
	characters."""
	text = _ANSI.sub('', text_utf8(text))
	text = _CONTROALE.sub(' ', text)
	text = re.sub(r'[ \t]+', ' ', text).strip()
	if len(text) > maxim:
		text = text[:maxim - 1].rstrip() + '…'
	return text


def _functie_incape(incape):
	"""`incape`: number of characters that fit or a function(text) -> True when text fits (width measured on screen)"""
	if callable(incape):
		return incape
	return lambda text: len(text) <= incape


def _cel_mai_lung(incape, k_maxim, fa):
	"""do(k) with the largest k in 0..k_maximum that fits (width increases with k); None when even do(0) does not fit"""
	if not incape(fa(0)):
		return None
	jos, sus = 0, k_maxim
	while jos < sus:
		k = (jos + sus + 1) // 2
		if incape(fa(k)):
			jos = k
		else:
			sus = k - 1
	return fa(jos)


def scurt_sfarsit(text, incape):
	"""text truncated at the end with "..." to fit (see _function_fits)"""
	incape = _functie_incape(incape)
	text = text or ''
	if incape(text):
		return text
	rez = _cel_mai_lung(incape, len(text) - 1, lambda k: text[:k].rstrip() + '…')
	return rez if rez is not None else '…'


def scurt_la_cuvant(text, incape):
	"""text cut after the last whole word that fits, with "..." (see _fits_function); for a paragraph on multiple
	lines, where `incape` measures the height of the laid-out text. The comma or semicolon before the cut does not remain
	next to "...". When not even the first word fits, the cut is as in scurt_sfarsit."""
	incape = _functie_incape(incape)
	text = text or ''
	if incape(text):
		return text
	parti = re.findall(r'\S+\s*', text)
	rez = None
	if len(parti) > 1:
		rez = _cel_mai_lung(incape, len(parti) - 1, lambda k: ''.join(parti[:k]).rstrip().rstrip(',;:') + '…')
	if rez is None or rez == '…':
		return scurt_sfarsit(text, incape)
	return rez


def scurt_mijloc(text, incape):
	"""a path shortened with "..." in the middle to fit (see _function_fits): the filename remains whole and folders before it are
	cut (/media/usb/Pach.../nume.ipk); when even the name does not fit, the beginning of the path and the end of the name
	are visible, with "..." between them"""
	incape = _functie_incape(incape)
	text = text or ''
	if incape(text):
		return text
	i = text.rfind('/')
	if i > 0:
		dosar, nume = text[:i], text[i:]
		rez = _cel_mai_lung(incape, len(dosar) - 1, lambda k: dosar[:k] + '…' + nume)
		if rez is not None:
			return rez
	n = len(text)
	rez = _cel_mai_lung(incape, n - 1, lambda k: text[:k // 3] + '…' + text[n - (k - k // 3):] if k else '…')
	return rez if rez is not None else '…'


def categorie_din_nume(nume):
	"""Category from the package name (enigma2-plugin-<category>-<name>). The category of access modules is recognized
	by shape, without its name in the code: a word ending in "cams" (TIPAR_CATEGORIE_ACCES) gives the key 'acces'."""
	if esteLimba(nume):
		return 'limbi'
	if not nume.startswith(PREFIX):
		return 'altele'
	rest = nume[len(PREFIX):]
	cat = rest.split('-', 1)[0]
	if cat in ETICHETE:
		return cat
	return 'acces' if TIPAR_CATEGORIE_ACCES.match(cat) else 'altele'


def nume_scurt(nume):
	if nume.startswith(PREFIX):
		rest = nume[len(PREFIX):]
		if '-' in rest:
			return rest.split('-', 1)[1]
		return rest
	return nume


def in_catalog(nume):
	"""True for packages kept in the catalog (_toate): extensions (PREFIX) and those brought by the image on demand"""
	return nume.startswith(PREFIX) or nume in PACHETE_LA_CERERE or esteLimba(nume)


# Proper names of languages are not translated. Romanian keys and sentences are translated upon display.
LIMBI_EXTENSII = {
	'ka': (N_('Georgian'), 'ქართული', ''),  # TRL1312A: as in the Windows branch (WLB1212A), no new text
	'zh': (N_('Chinese'), '中文', ''),
	'en': (N_('Engleză'), 'English', N_('Meniurile receptorului în engleză.')),
	'ro': (N_('Română'), 'Română', N_('Meniurile receptorului în română.')),
	'de': (N_('Germană'), 'Deutsch', N_('Meniurile receptorului în germană.')),
	'bg': (N_('Bulgară'), 'Български', N_('Meniurile receptorului în bulgară.')),
	'ca': (N_('Catalană'), 'Català', N_('Meniurile receptorului în catalană.')),
	'da': (N_('Daneză'), 'Dansk', N_('Meniurile receptorului în daneză.')),
	'el': (N_('Greacă'), 'Ελληνικά', N_('Meniurile receptorului în greacă.')),
	'et': (N_('Estonă'), 'Eesti', N_('Meniurile receptorului în estonă.')),
	'fi': (N_('Finlandeză'), 'Suomi', N_('Meniurile receptorului în finlandeză.')),
	'fr': (N_('Franceză'), 'Français', N_('Meniurile receptorului în franceză.')),
	'es': (N_('Spaniolă'), 'Español', N_('Meniurile receptorului în spaniolă.')),
	'it': (N_('Italiană'), 'Italiano', N_('Meniurile receptorului în italiană.')),
	'hu': (N_('Maghiară'), 'Magyar', N_('Meniurile receptorului în maghiară.')),
	'pl': (N_('Poloneză'), 'Polski', N_('Meniurile receptorului în poloneză.')),
	'pt': (N_('Portugheză'), 'Português', N_('Meniurile receptorului în portugheză.')),
	'nl': (N_('Neerlandeză'), 'Nederlands', N_('Meniurile receptorului în neerlandeză.')),
	'ru': (N_('Rusă'), 'Русский', N_('Meniurile receptorului în rusă.')),
	'tr': (N_('Turcă'), 'Türkçe', N_('Meniurile receptorului în turcă.')),
	'cs': (N_('Cehă'), 'Čeština', N_('Meniurile receptorului în cehă.')),
	'uk': (N_('Ucraineană'), 'Українська', N_('Meniurile receptorului în ucraineană.')),
	'sk': (N_('Slovacă'), 'Slovenčina', N_('Meniurile receptorului în slovacă.')),
	'hr': (N_('Croată'), 'Hrvatski', N_('Meniurile receptorului în croată.')),
	'sr': (N_('Sârbă'), 'Српски', N_('Meniurile receptorului în sârbă.')),
	'sl': (N_('Slovenă'), 'Slovenščina', N_('Meniurile receptorului în slovenă.')),
	'sv': (N_('Suedeză'), 'Svenska', N_('Meniurile receptorului în suedeză.')),
	'no': (N_('Norvegiană'), 'Norsk', N_('Meniurile receptorului în norvegiană.')),
	'lt': (N_('Lituaniană'), 'Lietuvių', N_('Meniurile receptorului în lituaniană.')),
	'lv': (N_('Letonă'), 'Latviešu', N_('Meniurile receptorului în letonă.')),
	'is': (N_('Islandeză'), 'Íslenska', N_('Meniurile receptorului în islandeză.')),
	'fy': (N_('Frizonă'), 'Frysk', N_('Meniurile receptorului în frizonă.')),
	'ar': (N_('Arabă'), 'العربية', N_('Meniurile receptorului în arabă.')),
	'uz': (N_('Uzbecă'), 'O‘zbekcha', N_('Meniurile receptorului în uzbecă.')),
	'sq': (N_('Albaneză'), 'Shqip', N_('Meniurile receptorului în albaneză.')),
}
_LIMBA_PACHET = re.compile(r'(?:-po-|-locale-|-meta-(?:.*-)?languages?-)([a-z]{2,3})(?:[-_]([a-z0-9]{2,8}))?$')


def codLimba(nume):
	if (nume or '').endswith(('-dbg', '-dev', '-doc', '-src', '-staticdev')):
		return ''
	m = _LIMBA_PACHET.search(nume or '')
	return m.group(1) if m else ''


def _pachetTraduceri(nume):
	if (nume or '').endswith(('-dbg', '-dev', '-doc', '-src', '-staticdev')):
		return False
	return bool(codLimba(nume)) or bool(re.search(r'-meta-.*languages?(?:-|$)', nume or '')) or (nume or '').endswith(('-po', '-locale'))


def esteLimba(nume):
	"""LMB1312A (Eduard 13.12.2026 04:51): only the full languages of the image (menus), i.e., the Languages tab."""
	return bool(re.fullmatch(r'enigma2-hdsatelit-po-[a-z]{2,3}', nume or ''))


def esteTraducere(nume):
	"""Translation of an extension or library (libfontconfig-locale-ka, avahi-locale, ...): it is not an image language. It
	has no row anywhere; it installs itself along with the extension, in the menu language (HdsExtensiiLucru.traduceriNoi)."""
	return _pachetTraduceri(nume) and not esteLimba(nume)


def recipeta(strofa):
	"""OE recipe the package comes from (OE field, otherwise Source without _version.bb)"""
	oe = (strofa.get('oe') or '').strip()
	if oe:
		return oe
	return re.sub(r'(?:_[^_]*)?\.bb$', '', (strofa.get('source') or '').strip())


def bazaTraducere(nume):
	"""'libfontconfig-locale-ka' -> 'libfontconfig'; 'enigma2-plugin-extensions-x-po' -> 'enigma2-plugin-extensions-x'"""
	return re.split(r'-po(?:-|$)|-locale(?:-|$)|-meta-', nume or '', maxsplit=1)[0]


def traduceriPentru(strofe, nume, cod):
	"""LMB1312A: from feed stanzas, package translations `nume` for language `cod` (and those with all languages,
	-po/-locale without code). Link: same OE recipe, otherwise the name (libfontconfig1 -> libfontconfig-locale-ka)."""
	reteta = {}
	for s in strofe:
		n = s.get('package', '')
		if n and n not in reteta:
			reteta[n] = recipeta(s)
	ale_lor = set(reteta.get(n, '') for n in nume) - {''}
	rez = []
	for t in reteta:
		if not esteTraducere(t) or t in nume:
			continue
		c = codLimba(t)
		if c and c != cod:
			continue
		baza = bazaTraducere(t)
		if (reteta[t] and reteta[t] in ale_lor) or any(n == baza or (n.startswith(baza) and n[len(baza):].isdigit()) for n in nume):
			rez.append(t)
	return sorted(rez)


def numeLimba(nume):
	c = codLimba(nume)
	if c in LIMBI_EXTENSII:
		a, propriu, _d = LIMBI_EXTENSII[c]
		return '%s (%s)' % (_t(a), propriu)
	if c:
		return _t('Limbă: %s') % c
	return _t('Traduceri pentru extensii')


def descriereLimba(nume):
	c = codLimba(nume)
	if nume.startswith('enigma2-hdsatelit-po-') and c in LIMBI_EXTENSII:
		return _t(LIMBI_EXTENSII[c][2])
	if c:
		return _t('Traducerea extensiei în %s.') % numeLimba(nume)
	return _t('Traduceri folosite de extensiile instalate.')


def limbaMeniului(nume):
	try:
		from Components import HdsLimbiFeed as LF
	except ImportError:
		import HdsLimbiFeed as LF
	return bool(codLimba(nume)) and codLimba(nume) == LF.cod(LF.activa() or LF.aleasa())


def limbaProtejata(nume):
	if not esteLimba(nume):
		return False
	try:
		from Components.HdsLimbiFeed import protejat
	except ImportError:
		from HdsLimbiFeed import protejat
	if codLimba(nume):
		return protejat('enigma2-hdsatelit-po-' + codLimba(nume))
	return False


def pachetTehnic(nume):
	return (nume or '').endswith(SUFIXE_ASCUNSE) or nume_scurt(nume or '').startswith(('lib', 'python3-')) or esteTraducere(nume)


def se_arata(nume):
	if esteLimba(nume):
		return True
	if esteTraducere(nume) or not nume.startswith(PREFIX) or nume in ASCUNSE:
		return False
	if pachetTehnic(nume):
		return False
	return True


# ---------------------------------------------------------------- opkg files

def _cale(radacina, p):
	if not radacina or radacina == '/':
		return p
	return os.path.join(radacina, p.lstrip('/'))


DOSAR_INFO = '/var/lib/opkg/info'


class Configurare(object):
	def __init__(self):
		self.surse = []                 # (name, address)
		self.fisier_sursa = {}          # name -> .conf file where it is written
		self.arhitecturi = {}           # arhitectura -> prioritate
		self.lists_dir = '/var/lib/opkg/lists'
		self.status_file = '/var/lib/opkg/status'
		self.info_dir = DOSAR_INFO
		self.lock_file = '/run/opkg.lock'
		self.cache_dir = '/var/cache/opkg'  # option cache_dir: downloaded packages (in RAM on the receiver)
		self.tmp_dir = None             # opkg: option tmp_dir, then TMPDIR, then /tmp
		self.semnatura = False          # option check_signature 1

	def nume_surse(self):
		return [n for n, _a in self.surse]

	def adresa(self, nume):
		for n, a in self.surse:
			if n == nume:
				return a
		return ''

	def e_hdsatelit(self, nume):
		return sursa_hdsatelit(self.adresa(nume))

	def e_a_utilizatorului(self, nume):
		fisier = self.fisier_sursa.get(nume, '')
		return bool(fisier) and os.path.basename(fisier) == os.path.basename(FISIER_SURSE_UTILIZATOR)


def sursa_hdsatelit(adresa):
	"""address of an HD Satelit source: on hdsatelit.com or on one of its subdomains"""
	try:
		parti = urlsplit(adresa or '')
		gazda = (parti.hostname or '').lower()
	except ValueError:
		return False
	# https only: on http the list and packages can be changed on the way (router, network), so they are not shown as verified
	if parti.scheme != 'https':
		return False
	return gazda == DOMENIU_HDS or gazda.endswith('.' + DOMENIU_HDS)


def gazda(adresa):
	try:
		return (urlsplit(adresa or '').hostname or '').lower()
	except ValueError:
		return ''


def _adresa_sursa_actuala(adresa):
	if "j00zek.one.pl" not in adresa:
		return adresa
	try:
		from Components.HdsSurseOpkg import adresa_actuala
	except ImportError:
		try:
			from HdsSurseOpkg import adresa_actuala
		except ImportError:
			return adresa
	return adresa_actuala(adresa)


def citeste_configurarea(radacina='/'):
	c = Configurare()
	fisiere = []
	principal = _cale(radacina, '/etc/opkg/opkg.conf')
	if os.path.isfile(principal):
		fisiere.append(principal)
	vechi = _cale(radacina, '/etc/opkg.conf')
	if os.path.isfile(vechi):
		fisiere.append(vechi)
	dosar = _cale(radacina, '/etc/opkg')
	try:
		for f in sorted(os.listdir(dosar)):
			p = os.path.join(dosar, f)
			if f.endswith('.conf') and p not in fisiere and os.path.isfile(p):
				fisiere.append(p)
	except OSError:
		pass
	vazute = set()
	for p in fisiere:
		try:
			with open(p, 'r', encoding='utf-8', errors='replace') as fh:
				randuri = fh.read().splitlines()
		except OSError:
			continue
		for r in randuri:
			parti = r.split()
			if not parti or parti[0].startswith('#'):
				continue
			cheie = parti[0]
			if cheie in ('src', 'src/gz') and len(parti) >= 3:
				if parti[1] not in vazute:
					vazute.add(parti[1])
					c.surse.append((parti[1], _adresa_sursa_actuala(parti[2])))
					c.fisier_sursa[parti[1]] = p
			elif cheie == 'arch' and len(parti) >= 3:
				try:
					c.arhitecturi[parti[1]] = int(parti[2])
				except ValueError:
					pass
			elif cheie == 'option' and len(parti) >= 3:
				if parti[1] == 'lists_dir':
					c.lists_dir = parti[-1]
				elif parti[1] == 'status_file':
					c.status_file = parti[2]
				elif parti[1] == 'info_dir':
					c.info_dir = parti[2]
				elif parti[1] == 'lock_file' and parti[2].startswith('/'):
					c.lock_file = parti[2]
				elif parti[1] == 'cache_dir':
					c.cache_dir = parti[2]
				elif parti[1] == 'tmp_dir':
					c.tmp_dir = parti[2]
				elif parti[1] == 'check_signature':
					c.semnatura = parti[2] not in ('0', 'false', 'no')
			elif cheie == 'lists_dir' and len(parti) >= 2:
				c.lists_dir = parti[-1]
	return c


def _verifica_cale(cale):
	if not isinstance(cale, str) or not cale.startswith('/') or '\\' in cale or '\x00' in cale:
		raise ValueError('cale inventar invalida')
	if '..' in cale.split('/') or re.search(r'[\x00-\x1f]', cale):
		raise ValueError('traversare inventar')


def cale_manifest(radacina, cale, legaturi=True):
	"""POSIX resolution in the virtual root, including absolute link targets.

	Does not use the host's realpath for an absolute link from offline root.
	Metadata is requested without links; inventory can follow receiver links.
	"""
	_verifica_cale(cale)
	root = os.path.realpath(radacina or '/')
	rest, parti, salturi = cale.split('/'), [], 0
	while rest:
		p = rest.pop(0)
		if p in ('', '.'):
			continue
		if p == '..':
			if not parti:
				raise ValueError('legatura in afara radacinii')
			parti.pop()
			continue
		local = os.path.join(root, *parti, p)
		if os.path.islink(local):
			if not legaturi:
				raise ValueError('metadate prin legatura')
			salturi += 1
			if salturi > 40:
				raise ValueError('ciclu de legaturi')
			tinta = os.readlink(local)
			if '\\' in tinta:
				raise ValueError('legatura inventar invalida')
			if tinta.startswith('/'):
				parti = []
			rest = tinta.split('/') + rest
		else:
			parti.append(p)
	return os.path.join(root, *parti), '/' + posixpath.join(*parti) if parti else '/'


_MOD_FISIER = re.compile(r'0?10[0-7]{4}\Z')      # S_IFREG in octal, as opkg writes the mode of a file


def pregatire_manifeste(radacina, conf):
	"""Reads INSTALLED lists, not Packages, and proposes only directory removals.

	All lists are necessary: opkg chooses dependencies/autoremove as well.
	Files, own links, and private directories outside temporaries remain intact.
	"""
	info, _ = cale_manifest(radacina, conf.info_dir, False)
	try:
		nume = sorted(os.listdir(info))
	except FileNotFoundError:
		return {}
	temporare = ['/tmp', '/var/tmp', '/var/volatile/tmp']
	tmp = getattr(conf, 'tmp_dir', None) or os.environ.get('TMPDIR') or '/tmp'
	if not tmp.startswith('/'):
		raise ValueError('director temporar opkg relativ')
	temporare.append(tmp)
	comune = {'/'}
	for cale in temporare + [conf.info_dir, conf.status_file, conf.lock_file, conf.cache_dir,
			'/var/lib/hdsatelit/manifeste-opkg']:
		_, real = cale_manifest(radacina, cale)
		# The status/lock file does not become a common directory, only its parents.
		if cale in (conf.status_file, conf.lock_file):
			real = real.rpartition('/')[0] or '/'
		while real and real != '/':
			comune.add(real)
			real = real.rpartition('/')[0]
	baze = [cale_manifest(radacina, c)[1] for c in temporare]
	# Match the configured names too, without treating every link to a
	# temporary directory as a system link.
	aliasuri = {posixpath.normpath('/' + c.lstrip('/')) for c in temporare}

	def in_temporare(real):
		return any(real == b or real.startswith(b.rstrip('/') + '/') for b in baze)

	# CNF2312B: ~22.000 rows on a receiver, and each asked the disk ~12 times before every opkg command (as in OPK1 and TMS1 before).
	# A row with the mode of a file cannot be a folder to take out, and the folders repeat.
	dosare = {}

	def loc(p):
		"""(place of the row itself, its place with the links followed, the latter in the root of the receiver)"""
		parent, _, ultim = p.rstrip('/').rpartition('/')
		if parent not in dosare:
			dosare[parent] = cale_manifest(radacina, parent or '/')
		baza, real = dosare[parent]
		lexical = os.path.join(baza, ultim)
		if ultim in ('', '.') or os.path.islink(lexical):
			return (lexical,) + cale_manifest(radacina, p)
		return lexical, lexical, real.rstrip('/') + '/' + ultim

	liste, proprietari = {}, {}
	for n in nume:
		if not n.endswith('.list') or not nume_valid(n[:-5]):
			continue
		_cedeaza()
		cale = os.path.join(info, n)
		st = os.lstat(cale)
		if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
			raise ValueError('lista instalata nesigura')
		fd = os.open(cale, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
		with os.fdopen(fd, 'rb') as f:
			acum = os.fstat(f.fileno())
			if (st.st_dev, st.st_ino) != (acum.st_dev, acum.st_ino):
				raise ValueError('lista inlocuita concurent')
			raw = f.read(16 * 1024 * 1024 + 1)
		if len(raw) > 16 * 1024 * 1024:
			raise ValueError('lista instalata prea mare')
		randuri = []
		for rand in raw.splitlines(keepends=True):
			parti = rand.rstrip(b'\r\n').decode('utf-8', 'surrogateescape').split('\t', 1)
			p = parti[0]
			if not p:
				randuri.append((rand, None, False))
				continue
			if not p.startswith('/') and '..' not in p.split('/'):
				# Some old lists contain unknown rows. We do not interpret them as
				# directories and do not remove them from the package inventory.
				randuri.append((rand, None, False))
				continue
			_verifica_cale(p)
			if len(parti) == 2 and _MOD_FISIER.match(parti[1]):
				randuri.append((rand, None, False))
				continue
			lexical, local, real = loc(p)
			alias = posixpath.normpath('/' + p.lstrip('/')) in aliasuri
			director = os.path.isdir(local)
			# Ipkg can restore /tmp after this scan, just before opkg runs.
			# A missing temporary root is still shared, as are directories
			# explicitly recorded under it that may reappear during unpacking.
			if alias and not director and not os.path.lexists(local):
				director = True
			if len(parti) == 2:
				try:
					mod = int(parti[1], 8)
					if stat.S_ISDIR(mod):
						director = director or (in_temporare(real) and not os.path.lexists(local))
					else:
						director = director and alias and stat.S_ISLNK(mod)
				except ValueError:
					director = False  # Preserve unknown records byte for byte.
			# Keep package-owned links even when their targets are directories.
			if os.path.islink(lexical) and not alias:
				director = False
			randuri.append((rand, real, director))
			if director:
				proprietari.setdefault(real, set()).add(n)
		liste[n] = (cale, raw, stat.S_IMODE(st.st_mode), randuri)
	rez = {}
	for n, (cale, raw, mod, randuri) in liste.items():
		def comun(real):
			return real in comune or len(proprietari.get(real, ())) > 1 or in_temporare(real)
		nou = b''.join(rand for rand, real, director in randuri if not (director and comun(real)))
		if nou != raw:
			rez[n] = {'vechi': raw.hex(), 'nou': nou.hex(), 'mod': mod,
				'suma': hashlib.sha256(raw).hexdigest(), 'suma_noua': hashlib.sha256(nou).hexdigest()}
	return rez


_strofe_pregatite = {}
# PLG1512A: (thread, path) -> signature of the last successful read of the list on that thread (_strofe_stabile, _amprenta_citirii)
_ultime_semne = {}
_diagnostic_pregatit = None
_generatie_strofe = 0
_date_indici = OrderedDict()
_zavor_indici = RLock()
_MARIME_INDICI = 24 * 1024 * 1024
_date_metadate = OrderedDict()
_octeti_metadate = 0
_MAXIM_METADATE = 16384
_MARIME_METADATE = 48 * 1024 * 1024


def elibereazaIndicii():
	"""Drop duplicate parser data, preserving the published catalog and active transactions."""
	global _octeti_metadate
	with _zavor_indici:
		_date_indici.clear()
		_date_metadate.clear()
		_octeti_metadate = 0


def invalideaza_strofe():
	"""Called on the UI thread when a new package command starts."""
	global _strofe_pregatite, _diagnostic_pregatit, _generatie_strofe, _octeti_metadate
	with _zavor_indici:
		_generatie_strofe += 1
		_strofe_pregatite = {}
		_diagnostic_pregatit = None
		_date_indici.clear()
		_date_metadate.clear()
		_octeti_metadate = 0
	return _generatie_strofe


def invalideaza_pentru_opkg():
	"""Withdraws the snapshot and ongoing reads, keeping only re-verifiable data.
	Kept indices are reused only after full SHA reading, and metadata has the key
	via the complete stanza. The ceilings of the two caches remain the same.
	"""
	global _strofe_pregatite, _diagnostic_pregatit, _generatie_strofe
	with _zavor_indici:
		_generatie_strofe += 1
		_strofe_pregatite = {}
		_diagnostic_pregatit = None
	return _generatie_strofe


def _metadate_strofe(s):
	return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


class _InventarSchimbat(OSError):
	pass


class _CitireInvalidata(OSError):
	pass


def _semnatura_strofe(cale):
	"""Verification on worker: stat alone does not identify a rewrite of the same size.
	Binary streaming read avoids reparsing and does not keep a second copy of the index.
	The interface uses the published snapshot, without this verification for each row.
	"""
	try:
		s = os.stat(cale)
		# Plan callers use the same function for directories as well.
		# Only regular files are indices that can be read.
		if not stat.S_ISREG(s.st_mode):
			return _metadate_strofe(s)
		with io.open(cale, 'rb') as fh:
			inainte = _metadate_strofe(os.fstat(fh.fileno()))
			precedenta = None
			# Two identical scans also catch writing during the first read,
			# when even descriptor metadata does not distinguish contents.
			for _scanare in range(2):
				fh.seek(0)
				amprenta = hashlib.sha256()
				while True:
					bloc = fh.read(256 * 1024)
					if not bloc:
						break
					amprenta.update(bloc)
				curenta = amprenta.digest()
				if precedenta is not None and precedenta != curenta:
					raise _InventarSchimbat('Package inventory changed during reading')
				precedenta = curenta
			if inainte != _metadate_strofe(os.fstat(fh.fileno())):
				raise _InventarSchimbat('Package inventory changed during reading')
		# On some systems, stat on path has times from the directory inventory,
		# different from the current descriptor ones. Here we verify replacement;
		# size/times and content were read from the descriptor.
		if inainte[:2] != _metadate_strofe(os.stat(cale))[:2]:
			raise _InventarSchimbat('Package inventory changed during reading')
	except FileNotFoundError:
		return None
	return inainte + (amprenta.digest(),)


def _date_stabile(cale, fel, parseaza, erori='replace'):
	"""Limited cache of opkg reads; signatures are verified on the caller's worker. An
	opkg operation invalidates even already started reads, not just published entries.
	Internal data is not given to callers for modification.
	"""
	cheie = (os.path.abspath(cale), fel)
	generatie = _generatie_strofe
	for _incercare in range(3):
		try:
			inainte = _semnatura_strofe(cale)
		except _InventarSchimbat:
			continue
		if inainte is None:
			return None, []
		with _zavor_indici:
			if generatie != _generatie_strofe:
				raise _CitireInvalidata('Inventarul opkg a fost invalidat in timpul citirii')
			vechi = _date_indici.get(cheie)
		if vechi is not None and vechi[1] == inainte:
			with _zavor_indici:
				if generatie != _generatie_strofe:
					raise _CitireInvalidata('Inventarul opkg a fost invalidat in timpul citirii')
				if _date_indici.get(cheie) is vechi:
					_date_indici.move_to_end(cheie)
				return inainte, vechi[2]
		try:
			with open(cale, 'rb') as fh:
				continut = fh.read()
		except FileNotFoundError:
			continue
		# We parse exactly the bytes identified by the signature, including if the writer
		# returns to the initial content between the two verifications (A/B/A).
		if hashlib.sha256(continut).digest() != inainte[-1]:
			continue
		text = continut.decode('utf-8', errors=erori).replace('\r\n', '\n').replace('\r', '\n')
		del continut
		date = parseaza(text)
		if generatie != _generatie_strofe:
			raise _CitireInvalidata('Inventarul opkg a fost invalidat in timpul citirii')
		try:
			dupa = _semnatura_strofe(cale)
		except _InventarSchimbat:
			continue
		if inainte == dupa:
			with _zavor_indici:
				if generatie != _generatie_strofe:
					raise _CitireInvalidata('Inventarul opkg a fost invalidat in timpul citirii')
				# Parsed dicts and strings occupy more than the text on disk.
				cost = max(1024, len(text) * 8)
				if cost <= _MARIME_INDICI:
					_date_indici[cheie] = (generatie, inainte, date, cost)
					_date_indici.move_to_end(cheie)
					while len(_date_indici) > 128 or sum(x[3] for x in _date_indici.values()) > _MARIME_INDICI:
						_date_indici.popitem(last=False)
			return inainte, date
	raise OSError('Package inventory changed during reading')


def _date_acum(cale, fel, parseaza, erori='replace'):
	"""CNF2312B: a command that starts meanwhile (another opkg which waited for the lock) only means one more read. Taken for an empty
	file, it made a good installation 'not installed', and a package that stayed 'removed'."""
	for _incercare in range(4):
		try:
			return _date_stabile(cale, fel, parseaza, erori)
		except _CitireInvalidata:
			pass
	return _date_stabile(cale, fel, parseaza, erori)


def _strofe_stabile(cale, citeste=_date_stabile):
	semn, date = citeste(cale, 'strofe', strofe_din_text)
	# PLG1512A: signature of the last successful read of each thread (HdsPachete.incarca takes it for Catalog.amprente_liste)
	if len(_ultime_semne) > 256:
		_ultime_semne.clear()
	_ultime_semne[(_fire.get_ident(), os.path.abspath(cale))] = semn
	return semn, [dict(s) for s in date]


def randuri_lista(cale):
	"""Verified opkg list, including in-place/replace, without reparsing on reopening."""
	return list(_date_acum(cale, 'lista', str.splitlines, 'surrogateescape')[1])


def _cai_inventar(conf):
	return (conf.status_file, conf.lists_dir, conf.info_dir, tuple(conf.surse))


class CitireInventar(object):
	"""Plain Python data only; the worker never calls an Enigma object or a callback."""
	def __init__(self, doar_diagnostic=False):
		self.doar_diagnostic = doar_diagnostic
		self.generatie = _generatie_strofe
		self.gata = False
		self.strofe = {}
		self.eroare = False
		self.anulat = False
		self.verificat = False
		self.valid = False
		self.cai = None
		self.inainte = None      # called first on the worker (Ipkg: ListaOpkg.incheie)
		self.diagnostic = ((), ())

	def porneste(self):
		_fire.start_new_thread(self._citeste, ())
		return self

	def _citeste(self):
		try:
			if self.inainte is not None:
				self.inainte()
			conf = citeste_configurarea()
			self.cai = _cai_inventar(conf)
			cai = [conf.status_file]
			if not self.doar_diagnostic:
				cai.extend(os.path.join(conf.lists_dir, s) for s, _adresa in conf.surse)
			for cale in cai:
				if self.anulat:
					return
				_cedeaza()
				self.strofe[os.path.abspath(cale)] = _strofe_stabile(cale)
			status = self.strofe[os.path.abspath(conf.status_file)][1]
			# Status also covers incomplete installs without any info files.
			self.diagnostic = (tuple(conf.surse), tuple(sorted(set(s.get('package', '') for s in status
				if nume_valid(s.get('package', '')) and
				any(stare in s.get('status', '').split() for stare in STARI_NECONFIGURATE)))))
			if self.doar_diagnostic:
				return
			for s in status:
				if self.anulat:
					return
				n = s.get('package', '')
				if nume_valid(n) and in_catalog(n) and 'installed' in s.get('status', '').split():
					_cedeaza()
					cale = os.path.abspath(os.path.join(conf.info_dir, n + '.control'))
					self.strofe[cale] = _strofe_stabile(cale)
		except Exception:
			self.eroare = True
		finally:
			self.gata = True

	def verifica(self):
		"""Schedule the final disk checks without blocking the UI timer."""
		self.gata = False
		self.valid = False
		self.verificat = True
		_fire.start_new_thread(self._verifica, ())

	def _verifica(self):
		self.valid = False
		try:
			if self.anulat or self.cai != _cai_inventar(citeste_configurarea()):
				return
			for cale, (semnatura, _strofe) in self.strofe.items():
				if self.anulat or semnatura != _semnatura_strofe(cale):
					return
			self.valid = True
		except Exception:
			self.eroare = True
		finally:
			self.gata = True

	def publica(self):
		"""UI thread only: publish already checked Python data, with no disk access."""
		global _strofe_pregatite, _diagnostic_pregatit
		if not self.gata or self.eroare or not self.valid or self.anulat or self.generatie != _generatie_strofe:
			return False
		if not self.doar_diagnostic:
			_strofe_pregatite = self.strofe
		# The dialog may open after the asynchronous catalog refresh.
		_diagnostic_pregatit = (self.generatie, self.diagnostic)
		return True

	def retrage(self):
		"""The snapshot is scoped to EVENT_DONE, never a persistent stale cache."""
		global _strofe_pregatite
		if _strofe_pregatite is self.strofe:
			_strofe_pregatite = {}


def citeste_strofe(cale):
	"""Packages / status / .control files: one dict per package (keys in lowercase). Continuation lines
	(starting with space) are added to the previous field; ' .' is an empty line."""
	try:
		pregatit = _strofe_pregatite.get(os.path.abspath(cale))
		if pregatit is not None:
			# Callers have always owned their result, including the dictionaries.
			return [dict(s) for s in pregatit[1]]
		return _strofe_stabile(cale, _date_acum)[1]
	except OSError:
		return []


def _amprenta_citirii(cale):
	"""PLG1512A: sha256 of the bytes from which citeste_strofe(path) just took the stanzas on this thread: signature of
	the verified read from disk (_strofe_stabile) or of the inventory snapshot, without an extra read; None when
	unknown (read failed): then, after an opkg update, the catalog is read again, as before."""
	cheie = os.path.abspath(cale)
	semn = _ultime_semne.pop((_fire.get_ident(), cheie), None)
	if semn is None:
		pregatit = _strofe_pregatite.get(cheie)
		semn = pregatit[0] if pregatit is not None else None
	return semn[-1] if semn and isinstance(semn[-1], bytes) else None


def amprente_liste(radacina='/', conf=None):
	"""PLG1512A (15.12.2026): source -> sha256 of its downloaded list, for sources with a list (like Catalog.amprente_liste).
	Reads lists from disk (~1 MB on receiver): only on a worker thread, never on the interface thread."""
	conf = conf or citeste_configurarea(radacina)
	dosar = _cale(radacina, conf.lists_dir)
	rez = {}
	for sursa, _adresa in conf.surse:
		f = os.path.join(dosar, sursa)
		if not os.path.isfile(f):
			continue
		try:
			semn = _semnatura_strofe(f)
		except (OSError, _InventarSchimbat):
			semn = None
		rez[sursa] = semn[-1] if semn else None
	return rez


def strofe_din_text(text):
	rez = []
	cur = {}
	ultima = None
	for i, r in enumerate(text.split('\n')):
		if not i & 255:
			_cedeaza()
		if not r.strip():
			if cur:
				rez.append(cur)
			cur = {}
			ultima = None
			continue
		if r[0] in ' \t':
			if ultima is not None:
				r2 = r.strip()
				cur[ultima] += '\n' + ('' if r2 == '.' else r2)
			continue
		if ':' not in r:
			continue
		k, v = r.split(':', 1)
		ultima = k.strip().lower()
		cur[ultima] = v.strip()
	if cur:
		rez.append(cur)
	return rez


def _int(v):
	try:
		return int(v)
	except (TypeError, ValueError):
		return 0


def _dependente(text):
	rez = []
	for parte in (text or '').split(','):
		for alt in parte.split('|'):
			n = alt.strip().split(' ', 1)[0].split('(', 1)[0].strip()
			if n and n not in rez:
				rez.append(n)
				break
	return rez


# ---------------------------------------------------------------- catalog

class Pachet(object):
	__slots__ = ('nume', 'categorie', 'titlu', 'subtitlu', 'descriere', 'versiune', 'versiune_instalata',
		'marime', 'marime_instalat', 'sursa', 'depinde', 'din_imagine', 'arhitectura', 'dosar_plugin', 'sectiune', 'fisier', 'arhiva',
		'python2', 'dependinte_py2', 'destinatie', 'versiune_plugin', 'softcam_nostru', 'stare_instalare', 'licenta',
		'schimba_sursa')

	def __init__(self, nume):
		self.nume = nume
		self.categorie = categorie_din_nume(nume)
		self.titlu = nume_scurt(nume)
		self.subtitlu = ''
		self.descriere = ''
		self.licenta = ''
		self.versiune = ''              # newest version from sources ('' = not in any source)
		self.versiune_instalata = ''    # '' = not installed
		self.stare_instalare = ''
		self.destinatie = ''           # application put on stick, otherwise root
		self.marime = 0
		self.marime_instalat = 0
		self.sursa = ''
		self.depinde = []
		self.din_imagine = False
		self.arhitectura = ''
		self.dosar_plugin = ''
		self.versiune_plugin = ''
		self.sectiune = ''              # Section from the source list, in lowercase
		self.fisier = ''                # Filename from the source list (package path relative to source address)
		self.arhiva = ''                # source archive next to the package (line "Source archive:" in description)
		# version from sources is only for Python 2 (after Depends from the list, Components/HdsPython2.py): (code, detail)
		# of the reason, otherwise None. Such a package does not install and is not an update (0.6.8)
		self.python2 = None
		# 0.7.4: Python 2 packages requested in Depends by the version from sources (python-core ...); upon installation, python3 pairs
		# are put in their place (Components/HdsPython2.perechi, Components/HdsExtensiiLucru.perechiPython3)
		self.dependinte_py2 = []
		# NCM0712A: for an installed softcam, True when opkg decides on its own: its opkg list has /usr/share/hdsatelit/cam/<module>.json
		# (made by us) or the new version comes from a different feed than ours; None = unknown (considered foreign at
		# epoch; see coboara_softcam_strain)
		self.softcam_nostru = None
		self.schimba_sursa = False

	@property
	def instalat(self):
		return bool(self.versiune_instalata) and not self.incomplet

	@property
	def incomplet(self):
		return self.stare_instalare in ('half-installed', 'half-configured', 'unpacked', 'missing-files')

	@property
	def disponibil(self):
		return bool(self.versiune)

	@property
	def actualizare(self):
		# 0.7.4 (PY3): not even when version from sources requires Python packages 2 (dependinte_py2): opkg doesn't update it by name,
		# not even with --force-depends (tested on receiver); old installed package stays
		# as is STK0512A: and packages on stick (destination hdsstick, in catalog only while stick is inserted): opkg puts new
		# version in destination of old one (opkg 0.10.0 libsolv, opkg_solver_libsolv.c), and planActualizare requires
		# --dest=hdsstick, so that new dependencies also work on stick
		# Exclude older softcam releases and epoch-only upgrades of foreign packages.
		return self.instalat and self.disponibil and not self.schimba_sursa and not self.python2 and not self.dependinte_py2 and \
			versiune_de_actualizat(self.nume, self.versiune, self.versiune_instalata) and not (e_softcam(self.nume) and
			coboara_softcam_strain(self.nume, self.versiune, self.versiune_instalata, getattr(self, 'softcam_nostru', None)))

	@property
	def se_poate_sterge(self):
		# and those that came with the image (confirmation says this and if they can be put back)
		return (self.instalat or self.incomplet) and nume_valid(self.nume) and not I.pachetProtejat(self.nume) and not limbaProtejata(self.nume)

	@property
	def se_poate_instala(self):
		return self.disponibil and nume_valid(self.nume) and not self.python2 and (not self.instalat or self.actualizare)

	@property
	def plugin_lipsa(self):
		return self.stare_instalare == 'missing-files'

	def texte(self, rezumat, extins):
		"""Title (short, for list), the line below the title, and the description from details."""
		if self.nume in OWN_PACKAGE_TEXTS:
			rezumat, extins = [_t(text) for text in OWN_PACKAGE_TEXTS[self.nume]]
		elif self.nume == 'enigma2-plugin-extensions-ajpanel' and rezumat == 'Enigma2 Tools':
			# The generic vendor summary otherwise puts the tools ahead of the actual plugin.
			rezumat, extins = 'AJPanel', extins or rezumat
		elif self.nume == 'enigma2-plugin-extensions-footonsat' and extins:
			# Translate the feed's first line only. Keep the authors, licence and source.
			first, sep, rest = extins.partition('\n')
			if first == FOOTONSAT_DESCRIPTION:
				extins = _t(first) + sep + rest
		rezumat = _curat(rezumat, 120)
		extins = _curat(extins, 600)
		if rezumat and len(rezumat) <= 34:
			self.titlu = rezumat
			self.subtitlu = extins.split('\n', 1)[0] if extins else ''
			self.descriere = extins
		else:
			scurt = nume_scurt(self.nume).replace('-', ' ')
			self.titlu = scurt[:1].upper() + scurt[1:]
			self.subtitlu = rezumat
			self.descriere = (rezumat + ('\n' + extins if extins else '')).strip()


# description line naming the source archive, placed next to the package in the feed (external plugin feed packages:
# "Source archive: <name>-<version>.tar.gz, next to this package in the feed."); only a filename, no folders
_ARHIVA_SURSA = re.compile(r'(?:^|\n)[ \t]*Source archive:[ \t]*([A-Za-z0-9][A-Za-z0-9._+~\-]{0,200}?\.(?:tar\.gz|tar\.xz|tar\.bz2|tar\.zst|tgz|zip))(?=[\s,;]|\Z)')


def arhiva_sursa(descriere):
	"""name of the source archive from a package description (line "Source archive: <file>"), or ''"""
	m = _ARHIVA_SURSA.search(descriere or '')
	return m.group(1) if m else ''


def _text_descriere(strofa):
	d = strofa.get('description', '')
	if '\n' in d:
		rezumat, extins = d.split('\n', 1)
	else:
		rezumat, extins = d, ''
	extins = '\n'.join(x for x in extins.split('\n')).strip()
	return rezumat, extins


def licenta_pachet(s):
	"""License declared by the package; old recipe descriptions have the License field."""
	text = s.get('license', '')
	if not text:
		m = re.search(r'^License:\s*([A-Za-z0-9.+() /-]+?)(?:,|;|$)',
			s.get('description', ''), re.M | re.I)
		text = m.group(1) if m else ''
	return _curat(text, 160).replace('\n', ' ').strip()


def _metadate_pachet(s, sursa):
	"""Data exclusively from the index, frozen before applying the installed state."""
	p = Pachet(s['package'])
	p.versiune = s.get('version', '')
	p.arhitectura = s.get('architecture', '')
	p.marime = _int(s.get('size'))
	p.marime_instalat = _int(s.get('installed-size'))
	p.sursa = sursa
	p.depinde = _dependente(s.get('depends', ''))
	p.texte(*_text_descriere(s))
	p.licenta = licenta_pachet(s)
	p.fisier = s.get('filename', '')
	p.sectiune = s.get('section', '').strip().lower()
	p.arhiva = arhiva_sursa(s.get('description', ''))
	v2 = H.din_control(s)
	p.python2 = v2.motiv if v2.python2 else v2.python2
	p.dependinte_py2 = list(v2.dependinte)
	return (p.nume, p.categorie, p.titlu, p.subtitlu, p.descriere, p.versiune,
		p.marime, p.marime_instalat, p.sursa, tuple(p.depinde), p.arhitectura,
		p.sectiune, p.fisier, p.arhiva, p.python2, tuple(p.dependinte_py2), p.licenta), p


def _pachet_din_metadate(date):
	"""A new object for each catalog; only strings/tuples are shared."""
	p = Pachet.__new__(Pachet)
	(p.nume, p.categorie, p.titlu, p.subtitlu, p.descriere, p.versiune,
		p.marime, p.marime_instalat, p.sursa, depinde, p.arhitectura,
		p.sectiune, p.fisier, p.arhiva, p.python2, dependinte_py2, p.licenta) = date
	p.depinde = list(depinde)
	p.dependinte_py2 = list(dependinte_py2)
	p.versiune_instalata = p.destinatie = p.dosar_plugin = p.versiune_plugin = ''
	p.stare_instalare = ''
	p.din_imagine = False
	p.softcam_nostru = None
	p.schimba_sursa = False
	return p


def _marime_metadate(date):
	# Intentional overestimation: repeated references are also counted, plus the entry's
	# place in OrderedDict. Only immutable values from the parser are allowed.
	return getsizeof(date) + sum(getsizeof(x) +
		(sum(getsizeof(v) for v in x) if isinstance(x, tuple) else 0) for x in date)


def _pachet_sursa(s, sursa, generatie):
	global _octeti_metadate
	# Key by full content, including control fields added later. Packages with
	# custom texts are translated upon each load into the current language.
	cheie = (sursa, H.DEPENDINTE_PERECHI) + tuple(v for camp in sorted(s.items()) for v in camp)
	memoreaza = s['package'] not in OWN_PACKAGE_TEXTS
	with _zavor_indici:
		vechi = _date_metadate.get(cheie) if memoreaza and generatie == _generatie_strofe else None
		if vechi is not None:
			_date_metadate.move_to_end(cheie)
	if vechi is not None:
		return _pachet_din_metadate(vechi[0])
	date, p = _metadate_pachet(s, sursa)
	if memoreaza:
		marime = _marime_metadate(cheie) + _marime_metadate(date) + 256
		with _zavor_indici:
			if generatie == _generatie_strofe and marime <= _MARIME_METADATE:
				precedent = _date_metadate.pop(cheie, None)
				if precedent is not None:
					_octeti_metadate -= precedent[1]
				while _date_metadate and (len(_date_metadate) >= _MAXIM_METADATE or
						_octeti_metadate + marime > _MARIME_METADATE):
					_octeti_metadate -= _date_metadate.popitem(last=False)[1][1]
				_date_metadate[cheie] = (date, marime)
				_octeti_metadate += marime
	return p


class Catalog(object):
	def __init__(self):
		self.configurare = Configurare()
		self.pachete = {}               # name -> Package (only those displayed)
		self.dupa_dosar = {}            # plugin folder (.../Plugins/Cat/Nume) -> package name
		self.varsta_liste = 0           # mtime of the newest list (0 = no list)
		self.surse_cu_lista = []
		self.erori = []
		self._toate = {}                # and hidden packages (dependencies), for the confirmation text
		self.generatie_versiuni = 0     # local additions received on the main thread
		# 0.7.4: python3*/libpython3* packages from lists (name -> (newest version, its source)) and installed ones: pairs
		# for Python 2 dependencies of old packages (Components/HdsExtensiiLucru.perechiPython3)
		self.python3 = {}
		self.python3_instalate = set()
		# PLG1512A (15.12.2026): source -> sha256 of the read list (amprente_liste), so that after an opkg update with the
		# same lists the screen does not read the entire catalog again (HdsExtensiiLucru.listeNeschimbate)
		self.amprente_liste = {}

	def categorii(self):
		"""Categories that have at least one package, in tab order, with their count."""
		numar = {}
		for p in self.pachete.values():
			numar[p.categorie] = numar.get(p.categorie, 0) + 1
		return [(c, _t(ETICHETE[c]), numar[c]) for c, _e, _i in CATEGORII if c in numar]

	def din_categoria(self, categorie):
		rez = [p for p in self.pachete.values() if p.categorie == categorie]
		rez.sort(key=lambda p: (p.titlu.lower(), p.nume))
		return rez

	def actualizari(self):
		rez = [p for p in self.pachete.values() if p.actualizare]
		rez.sort(key=lambda p: (p.titlu.lower(), p.nume))
		return rez

	def cauta(self, text):
		t = (text or '').strip().lower()
		if not t:
			return []
		rez = [p for p in self.pachete.values()
			if t in p.titlu.lower() or t in p.nume.lower() or t in p.subtitlu.lower()]
		rez.sort(key=lambda p: (not p.titlu.lower().startswith(t), p.titlu.lower(), p.nume))
		return rez

	def pachet_pentru_dosar(self, dosar):
		n = self.dupa_dosar.get((dosar or '').rstrip('/'))
		return self.pachete.get(n) if n else None

	def dependente_de_instalat(self, pachet):
		"""Dependencies from sources that are not installed (only for the confirmation text), with displayable names."""
		rez = []
		for n in pachet.depinde:
			p = self._toate.get(n)
			if p is not None and not p.instalat and p.disponibil:
				rez.append(p)
		return rez


def _arhitectura_buna(arh, arhitecturi):
	if not arhitecturi:
		return True
	return arh in arhitecturi


DOSAR_PLUGINURI = '/usr/lib/enigma2/python/Plugins/'


def _lipsestePlugin(radacina, dosar):
	'''Only diagnose a missing entry point in a readable plugin category.'''
	if not dosar.startswith(DOSAR_PLUGINURI) or '..' in dosar.split('/'):
		return False
	cale = _cale(radacina, dosar)
	try:
		with os.scandir(cale) as entries:
			return not any(_FISIER_PLUGIN.fullmatch(dosar + '/' + e.name) and e.is_file() for e in entries)
	except FileNotFoundError:
		return os.path.isdir(os.path.dirname(cale))
	except (OSError, ValueError):
		return False


def incarca(radacina='/'):
	"""The entire catalog. Does not throw exceptions: what cannot be read ends up in catalog.erori."""
	cat = Catalog()
	generatie = _generatie_strofe
	try:
		cat.configurare = citeste_configurarea(radacina)
	except Exception as e:
		cat.erori.append('configurare: %s' % e)
	conf = cat.configurare
	toate = {}
	ncam_feed = None

	# 1. lists from sources
	dosar_liste = _cale(radacina, conf.lists_dir)
	cu_python2 = set()               # sources that have Python 2 itself (python-core 2.x): old image feeds
	for sursa, _adresa in conf.surse:
		f = os.path.join(dosar_liste, sursa)
		if not os.path.isfile(f):
			continue
		# PLG1512A: the read sign below is taken only from this read (_amprenta_citirii)
		_ultime_semne.pop((_fire.get_ident(), os.path.abspath(f)), None)
		try:
			cat.varsta_liste = max(cat.varsta_liste, int(os.path.getmtime(f)))
		except OSError:
			pass
		cat.surse_cu_lista.append(sursa)
		for i, s in enumerate(citeste_strofe(f)):
			if not i & 31:
				_cedeaza()
			n = s.get('package', '')
			if not nume_valid(n) or not in_catalog(n):
				if H.e_python2_insusi(s):
					cu_python2.add(sursa)
				elif nume_valid(n) and H.e_pachet_python3(n) and _arhitectura_buna(s.get('architecture', ''), conf.arhitecturi):
					v3 = s.get('version', '')
					vechi3 = cat.python3.get(n)
					if vechi3 is None or compara_versiuni(v3, vechi3[0]) > 0:
						cat.python3[n] = (v3, sursa)
				continue
			arh = s.get('architecture', '')
			if not _arhitectura_buna(arh, conf.arhitecturi):
				continue
			# The store ships native modules for one CPython minor per package.
			# Filter offers only. Installed copies must still be removable.
			if n.startswith('enigma2-plugin-extensions-novalerstore-py3.') and \
					n != 'enigma2-plugin-extensions-novalerstore-py%d.%d' % sys.version_info[:2]:
				continue
			p = toate.get(n)
			v = s.get('version', '')
			if p is not None and p.versiune:
				r = compara_versiuni(v, p.versiune)
				# same version: architecture with higher priority (like opkg)
				if r < 0 or (r == 0 and conf.arhitecturi.get(arh, 0) <= conf.arhitecturi.get(p.arhitectura, 0)):
					continue
			toate[n] = _pachet_sursa(s, sursa, generatie)
			if n == NCAM:
				ncam_feed = s if sursa_noastra(_adresa) else None
		# PLG1512A: fingerprint of the bytes from which the list was just read (without reading it again)
		cat.amprente_liste[sursa] = _amprenta_citirii(f)

	# 1b. packages with Python code from image feeds with Python 2 (source group has python-core 2.x), which do not require
	# anything from Python 3: made for Python 2 (0.6.8)
	if cu_python2:
		grupe = set(H.grup_sursa(conf.adresa(x)) for x in cu_python2)
		for p in toate.values():
			if p.python2 is None and p.sursa and p.categorie in H.FELURI_COD and \
					H.grup_sursa(conf.adresa(p.sursa)) in grupe:
				p.python2 = (H.FEED, p.sursa)

	# 2. installed packages
	status = _cale(radacina, conf.status_file)
	instalate = []
	for i, s in enumerate(citeste_strofe(status)):
		if not i & 63:
			_cedeaza()
		n = s.get('package', '')
		st = s.get('status', '')
		stare = st.split()[-1:]
		incomplet = stare and stare[0] in ('half-installed', 'half-configured', 'unpacked')
		if not n or (not incomplet and ('installed' not in st.split() or 'not-installed' in st)):
			continue
		instalate.append((n, s))
		if not incomplet and H.e_pachet_python3(n):
			cat.python3_instalate.add(n)
	dosar_info = _cale(radacina, conf.info_dir)
	for n, s in instalate:
		if not in_catalog(n) or not nume_valid(n):
			continue
		p = toate.get(n)
		if p is None:
			_cedeaza()
			p = toate[n] = Pachet(n)
			control = citeste_strofe(os.path.join(dosar_info, n + '.control'))
			sursa_text = control[0] if control else s
			p.texte(*_text_descriere(sursa_text))
			p.licenta = licenta_pachet(sursa_text)
			p.arhiva = arhiva_sursa(sursa_text.get('description', ''))
			p.marime_instalat = _int(sursa_text.get('installed-size'))
			p.depinde = _dependente(s.get('depends', ''))
		p.versiune_instalata = s.get('version', '') or '?'
		p.stare_instalare = s.get('status', '').split()[-1]

	# 3. which plugin (folder) holds each installed package
	liste_instalate = {}
	for n, _s in instalate:
		if not n.startswith('enigma2'):
			continue
		_cedeaza()
		fisiere = liste_instalate[n] = []
		for r in _randuri(os.path.join(dosar_info, n + '.list')):
			r = r.split('\t', 1)[0].strip()
			if not r or r == '.':
				continue
			fisiere.append(r.rstrip('/'))
			# and the plugin compiled as a native module (plugin.so, plugin.cpython-314-<arch>.so), as in PluginComponent.numeFisierePlugin
			intrare = _FISIER_PLUGIN.match(r)
			if intrare:
				dosar = intrare.group(1)
				cat.dupa_dosar[dosar] = n
				if n in toate:
					toate[n].dosar_plugin = dosar
		# NCM0712A: the installed softcam is ours (has /usr/share/hdsatelit/cam/<module>.json) or third-party; and when the
		# new version comes from a feed other than ours, opkg decides (its epoch is not ours)
		if e_softcam(n) and n in toate:
			p = toate[n]
			p.softcam_nostru = lista_softcam_nostru(fisiere) or bool(p.sursa and not sursa_noastra(conf.adresa(p.sursa)))
			if n == NCAM and ncam_feed:
				p.schimba_sursa = schimba_sursa_ncam(_s, ncam_feed, dosar_info, p.softcam_nostru)

	# The catalog is read on the worker thread; TV/web rendering uses only the captured value.
	try:
		from Components.HdsVersiunePlugin import diferita
	except ImportError:
		from HdsVersiunePlugin import diferita
	for p in toate.values():
		if p.versiune_instalata and p.dosar_plugin:
			_cedeaza()
			def gata(value, p=p):
				if p.versiune_plugin != value:
					p.versiune_plugin = value
					cat.generatie_versiuni += 1
			p.versiune_plugin = diferita(_cale(radacina, p.dosar_plugin), p.versiune_instalata, gata=gata)

	# Some packages separate a plugin's internal modules. They remain
	# for dependencies, but are not standalone extensions.
	interne = set()
	for n, fisiere in liste_instalate.items():
		if n not in toate or toate[n].dosar_plugin:
			continue
		radacini = set()
		for r in fisiere:
			m = _DOSAR_PLUGIN.match(r)
			if m:
				radacini.add(m.group(1))
		if len(radacini) != 1:
			continue
		parinte = radacini.pop()
		if parinte not in cat.dupa_dosar:
			continue
		if all(r == parinte or r.startswith(parinte + '/') or
				parinte.startswith(r + '/') for r in fisiere):
			interne.add(n)

	# Packages from the stick (NAV8; from STK0512A any package from the feed that didn't fit in internal memory) have their
	# own opkg base: they count as installed, with their destination (deletion and update go there too), only while the stick
	# is inserted. Their lists have the destination prefix in front (stable link /etc/hds-stick/radacina/usr/... from 0.8.0,
	# real path of the stick from STK0612A): the plugin folder is read without it (S.relDinLista), like those in the root.
	try:
		from Components import HdsAplicatiiStick as S
		if S.gasesteStick(radacina):
			info_stick = os.path.join(S._dosarOpkg(radacina), 'info')
			for n, versiune in S.instalate(radacina).items():
				if not in_catalog(n) or not nume_valid(n) or (n in toate and toate[n].instalat):
					continue
				p = toate.get(n)
				if p is None:
					p = toate[n] = Pachet(n)
					control = citeste_strofe(os.path.join(info_stick, n + '.control'))
					if control:
						p.texte(*_text_descriere(control[0]))
						p.licenta = licenta_pachet(control[0])
						p.marime_instalat = _int(control[0].get('installed-size'))
						p.depinde = _dependente(control[0].get('depends', ''))
				p.versiune_instalata, p.destinatie = versiune, S.DEST
				p.stare_instalare = 'installed'
				if H.e_pachet_python3(n):
					cat.python3_instalate.add(n)
				if e_softcam(n):
					# NCM0712A: like those in the root, after the path without the destination prefix
					cai = []
					for r in _randuri(os.path.join(info_stick, n + '.list')):
						rel = S.relDinLista(r)
						cai.append('/' + rel if rel is not None else r)
					p.softcam_nostru = lista_softcam_nostru(cai) or bool(p.sursa and not sursa_noastra(conf.adresa(p.sursa)))
					if n == NCAM and ncam_feed:
						status_stick = os.path.join(S._dosarOpkg(radacina), 'status')
						# Match the last installed record selected by HdsAplicatiiStick.instalate.
						inst = next((s for s in reversed(citeste_strofe(status_stick)) if s.get('package') == n and
							s.get('version') == versiune and 'installed' in s.get('status', '').split()), {'version': versiune})
						p.schimba_sursa = schimba_sursa_ncam(inst, ncam_feed, info_stick, p.softcam_nostru)
				if not n.startswith('enigma2') or p.dosar_plugin:
					continue
				for r in _randuri(os.path.join(info_stick, n + '.list')):
					rel = S.relDinLista(r)
					r = '/' + rel if rel is not None else r.split('\t', 1)[0].strip()
					intrare = _FISIER_PLUGIN.match(r)
					if intrare:
						cat.dupa_dosar[intrare.group(1)] = n
						p.dosar_plugin = intrare.group(1)
	except ImportError:
		pass
	except (OSError, UnicodeError, ValueError) as e:
		cat.erori.append('application storage: %s' % e)

	# The manifest remains the one from build time, even after updating a package. We
	# keep complete data for dependencies; extension lists show only what the user installs.
	din_imagine = I.pacheteImagine(radacina)
	for n, p in toate.items():
		p.din_imagine = n in din_imagine
	cat._toate = toate
	arata_imagine = getattr(I, 'arataPacheteImagine', lambda rad: False)(radacina)
	cat.pachete = dict((n, p) for n, p in toate.items()
		if n in PACHETE_APLICATII or n == 'hds-calibration-assets' or (se_arata(n) and (not p.din_imagine or arata_imagine or esteLimba(n)) and n not in interne and not (n.startswith(PREFIX_PROBA) and not p.instalat)))
	try:
		from Components import HdsIPAudio
		HdsIPAudio.completeazaCatalog(cat, Pachet, radacina)
	except ImportError:
		pass
	# Check the final catalogue after package-specific sources have supplied their own metadata.
	# Some vendor stubs have no entry point in their manifest. Only infer known directories.
	for n, name in (('enigma2-plugin-extensions-ipaudioplus-py3.14', 'IPAudioPlus'),
			('enigma2-plugin-extensions-ipaudiopro', 'IPaudioPro')):
		p = cat.pachete.get(n)
		if p and p.instalat and not p.destinatie and not p.dosar_plugin:
			dosar = DOSAR_PLUGINURI + 'Extensions/' + name
			if _lipsestePlugin(radacina, dosar):
				p.stare_instalare = 'missing-files'
	for dosar, n in cat.dupa_dosar.items():
		p = cat.pachete.get(n)
		if p and p.instalat and not p.destinatie and _lipsestePlugin(radacina, dosar):
			p.stare_instalare = 'missing-files'
	return cat


def marime_din_fisiere(nume, dosar_info=None):
	"""How many bytes the regular files of an installed package occupy, from info_dir/<package>.list; 0 if unknown."""
	total = 0
	for r in _randuri(os.path.join(dosar_info or DOSAR_INFO, nume + '.list')):
		try:
			s = os.lstat(r.split('\t', 1)[0].strip())
		except (OSError, ValueError):
			continue
		if stat.S_ISREG(s.st_mode):
			total += s.st_size
	return total


def _randuri(cale):
	try:
		if cale.endswith('.list'):
			return randuri_lista(cale)
		with open(cale, 'r', encoding='utf-8', errors='replace') as fh:
			return fh.read().splitlines()
	except OSError:
		return []


def text_varsta(momentul, acum=None):
	"""„azi, 14:32", „ieri, 09:10", „31.12, 18:00"."""
	if not momentul:
		return ''
	acum = acum or time.time()
	a = time.localtime(acum)
	m = time.localtime(momentul)
	if (a.tm_year, a.tm_yday) == (m.tm_year, m.tm_yday):
		zi = _t('azi')
	elif (acum - momentul) < 2 * 86400 and time.localtime(acum - 86400).tm_yday == m.tm_yday:
		zi = _t('ieri')
	else:
		zi = '%02d.%02d' % (m.tm_mday, m.tm_mon)
	return '%s, %02d:%02d' % (zi, m.tm_hour, m.tm_min)


# ---------------------------------------------------------------- user-added sources

_FARA_DIACRITICE = dict(zip(map(ord, 'ăâîșşțţĂÂÎȘŞȚŢ'), 'aaissttAAISSTT'))


def curata_nume_sursa(text):
	"""from what the user wrote: lowercase letters without diacritics, spaces become '-', other signs disappear"""
	text = (text or '').strip().translate(_FARA_DIACRITICE).lower()
	text = re.sub(r'\s+', '-', text)
	text = re.sub(r'[^a-z0-9_.\-]', '', text)
	return text.lstrip('-_.')[:32]


def verifica_sursa(nume, adresa, existente=(), noua=False):
	"""None if the source can be added, otherwise the reason, for the screen. Opkg reads the file by words and lines,
	so a name or address with spaces, quotes, or newlines could add options: they do not pass the patterns."""
	if not nume or not _NUME_SURSA.match(nume):
		return _t('Numele poate avea doar litere mici, cifre și semnele - _ . (cel mult 32).')
	if nume in existente:
		return _t('Există deja un feed cu numele „%s”.') % nume
	if not adresa or len(adresa) > 300 or not _ADRESA_SURSA.match(adresa):
		return _t('Adresa trebuie să înceapă cu http:// sau https:// și să nu aibă spații sau semne speciale.')
	if noua:
		try:
			cale = urlsplit(adresa).path
		except ValueError:
			return _t('Adresa trebuie să înceapă cu http:// sau https:// și să nu aibă spații sau semne speciale.')
		if re.search(r'/file-download/[0-9]+/*(?:Packages(?:\.gz)?)?/*$', cale, re.I):
			return _t('Adresa feedului indică o descărcare de fișier. Este necesară adresa listei de pachete oferită de autor.')
	return None


def citeste_surse_utilizator(radacina='/'):
	"""[(name, address)] from the user file; a line that does not pass verification is skipped"""
	rez = []
	for r in _randuri(_cale(radacina, FISIER_SURSE_UTILIZATOR)):
		parti = r.split()
		if len(parti) == 3 and parti[0] in ('src', 'src/gz') and verifica_sursa(parti[1], parti[2], [n for n, _a in rez]) is None:
			rez.append((parti[1], parti[2]))
	return rez


def scrie_surse_utilizator(surse, radacina='/'):
	"""writes the user file only with verified `src/gz name address` lines; first .new, then rename.
	Returns None or the error text."""
	randuri = ['# Surse de pachete adaugate din gestionarul de extensii HDSatelit. Nu sunt verificate de HD Satelit.']
	vazute = []
	for nume, adresa in surse:
		motiv = verifica_sursa(nume, adresa, vazute)
		if motiv:
			return motiv
		vazute.append(nume)
		randuri.append('src/gz %s %s' % (nume, adresa))
	cale = _cale(radacina, FISIER_SURSE_UTILIZATOR)
	nou = cale + '.nou'
	try:
		dosar = os.path.dirname(cale)
		if not os.path.isdir(dosar):
			os.makedirs(dosar)
		if not surse:
			if os.path.exists(cale):
				os.remove(cale)
			return None
		with open(nou, 'w', encoding='utf-8') as fh:
			fh.write('\n'.join(randuri) + '\n')
			fh.flush()
			os.fsync(fh.fileno())
		os.replace(nou, cale)       # like rename on the receiver; and over an existing file on PC (probes)
	except (OSError, IOError) as e:
		try:
			os.remove(nou)
		except OSError:
			pass
		return _t('Fișierul feedurilor nu s-a putut scrie (%s).') % (getattr(e, 'strerror', None) or e)
	return None


# ---------------------------------------------------------------- cache-ul opkg

# opkg 0.10 lock from the image: /run/opkg.lock (compiled value, opkg.conf has no lock_file; seen on the receiver during an
# installation). /var/run leads to /var/volatile/run, a different folder: with /var/run/opkg.lock, curata_cache
# took a lock that opkg does not use and deleted packages while another opkg was running. Same path as
# Components/HdsActualizari.LACAT_OPKG (not imported from there: HdsActualizari imports this module).
LACAT_OPKG = '/run/opkg.lock'


def curata_cache(radacina='/', lacat=LACAT_OPKG):
	"""Deletes packages (.ipk) downloaded by opkg in cache_dir after an installation: on the receiver the cache is
	in RAM (/var/cache -> /var/volatile/cache) and opkg kept them until reboot (0.6.6; an image package is ~20 MB). Only
	with the opkg lock taken (lockf, no waiting): while another opkg is running nothing is touched (it might even install
	a file from there). Here the lock is taken intentionally (a few milliseconds, while files are deleted), so another
	opkg does not start right then. The lock file is not created: opkg deletes it on exit, so its absence = no opkg, and others
	look for it by simple existence (HdsBetaTester.opkgLucreaza); one left after a stopped opkg is treated like any other. Lists
	from cache (*_Packages.gz) remain. Returns the number of deleted files, or None when another opkg is running."""
	conf = citeste_configurarea(radacina)
	dosar = _cale(radacina, conf.cache_dir)
	try:
		nume = [n for n in os.listdir(dosar) if n.endswith('.ipk')]
	except OSError:
		return 0
	if not nume:
		return 0
	fd = None
	try:
		import fcntl
	except ImportError:            # probes on Windows: without lock
		fcntl = None
	if fcntl is not None:
		try:
			fd = os.open(_cale(radacina, lacat), os.O_RDWR)
		except OSError as e:
			import errno
			if e.errno != errno.ENOENT:
				return None
			fd = None              # without file no opkg runs (it creates and deletes it itself)
	if fd is not None:
		try:
			fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
		except (IOError, OSError):
			os.close(fd)
			return None
	sterse = 0
	try:
		for n in nume:
			p = os.path.join(dosar, n)
			try:
				if os.path.isfile(p) and not os.path.islink(p):
					os.remove(p)
					sterse += 1
			except OSError:
				pass
	finally:
		if fd is not None:
			try:
				fcntl.lockf(fd, fcntl.LOCK_UN)
			except (IOError, OSError):
				pass
			os.close(fd)
	return sterse


# ---------------------------------------------------------------- common players and image packages: without --autoremove

# VOD0112A (AS346 support, 01.12.2026, SF8008 0.8.0): deleting an extension from Extensions (opkg remove --autoremove
# enigma2-plugin-extensions-lukatv) also deleted ServiceApp, which came as its dependency; GT IPTV Player Pro used it without
# requesting it in Depends and no stream started anymore. The image's opkg (0.10, libsolv; tested under qemu with itself)
# deletes on --autoremove any package with "Auto-Installed: yes" that is no longer required by another. Neither `opkg
# install` over it, nor `opkg flag user` remove the flag, and `opkg flag hold` would stop it from updates too. Therefore, before
# a deletion with --autoremove (Components/Ipkg.py, on the previous thread), players and libraries used by multiple extensions and
# packages added at image build become user-installed: the "Auto-Installed: yes" line is removed from their stanza. The rest of the
# file remains byte by byte; dependencies of an extension that are neither common nor image-related leave with it, as before.
PACHETE_COMUNE = frozenset((
	'enigma2-plugin-systemplugins-serviceapp', 'exteplayer3', 'gstplayer', 'gstplayer2', 'libgstplayer-1.0-0', 'ffmpeg',
	'rtmpdump', 'librtmp1', 'uchardet', 'hlsdl', 'f4mdump', 'duktape', 'streamlink', 'streamlinksrv', 'python3-streamlink',
	'python3-yt-dlp', 'python3-youtube-dl', 'yt-dlp', 'wget', 'curl', 'gstreamer1.0-libav',
	'enigma2-plugin-extensions-streamlinkwrapper', 'enigma2-plugin-extensions-ytdlpwrapper', 'enigma2-plugin-extensions-ytdlwrapper',
))
PREFIXE_COMUNE = ('gstreamer1.0-plugins-', 'gstreamer1.0-libav', 'python3-yt-dlp', 'python3-streamlink', 'libavcodec', 'libavformat',
	'libavutil', 'libswresample', 'libswscale', 'libavfilter')
_AUTOMAT = re.compile(r'^auto-installed:\s*yes\s*$', re.I)
_AUTOMAT_ORIUNDE = re.compile(r'^auto-installed:\s*yes\s*$', re.I | re.M)


def pachet_comun(nume):
	"""A player or library used by multiple extensions, often without requesting it in Depends."""
	return nume in PACHETE_COMUNE or nume.startswith(PREFIXE_COMUNE)


def fara_marcaj_automat(text, pastreaza):
	"""(the text of the status file without "Auto-Installed: yes" for packages where pastreaza(name) is true, names
	changed). All other lines remain as they were, with their order and spaces."""
	rez, schimbate, strofa = [], [], []

	def inchide():
		nume = ''
		for r in strofa:
			if r[:8].lower() == 'package:':
				nume = r.split(':', 1)[1].strip()
		if nume and pastreaza(nume):
			noi = [r for r in strofa if not _AUTOMAT.match(r)]
			if len(noi) != len(strofa):
				schimbate.append(nume)
				strofa[:] = noi
		rez.extend(strofa)
		del strofa[:]

	for r in text.split('\n'):
		if r.strip():
			strofa.append(r)
		else:
			inchide()
			rez.append(r)
	inchide()
	return '\n'.join(rez), schimbate


def limbi_protejate(radacina='/'):
	"""LMB1 / REV0212C: names of catalog packages that never leave (English, Romanian, and the chosen language)."""
	try:
		from Components import HdsLimbiFeed as L
	except ImportError:
		import HdsLimbiFeed as L
	rad = radacina or '/'
	return frozenset(L.PREFIX + c for c in ('en', 'ro', L.cod(L.aleasa(rad))))


def pastreaza_instalate(radacina='/', imagine=None, lacat=LACAT_OPKG):
	"""Common packages (pachet_comun), image ones (build manifest, HdsPluginuriImagine.pacheteImagine), and protected language
	catalogs (limbi_protejate, REV0212C), installed as dependencies, become user-installed, so `opkg remove --autoremove`
	does not delete them. Only with the opkg lock taken (like
	in curata_cache) and only when there is something to change; writing is atomic (different file, fsync, rename). -> list
	of changed names ([] = nothing to do), or None when not possible (another opkg running, manifest or status file
	cannot be read or written): then Components/Ipkg.py deletes without --autoremove."""
	try:
		conf = citeste_configurarea(radacina)
		cale = _cale(radacina, conf.status_file)
		with open(cale, 'rb') as fh:
			text = fh.read().decode('utf-8', 'surrogateescape')
	except (OSError, IOError) as e:
		import errno
		if getattr(e, 'errno', None) == errno.ENOENT:
			return []              # no installed package: nothing to keep (and opkg would crash anyway)
		print('[HdsPachete] starea pachetelor: %s' % type(e).__name__)
		return None
	if not _AUTOMAT_ORIUNDE.search(text):
		return []
	if imagine is None:
		try:
			try:
				from Components.HdsPluginuriImagine import pacheteImagine
			except ImportError:
				from HdsPluginuriImagine import pacheteImagine
			imagine = pacheteImagine('' if radacina == '/' else radacina)
		except Exception as e:
			print('[HdsPachete] pachetele imaginii: %s' % type(e).__name__)
			return None
	imagine = frozenset(imagine or ())
	try:
		limbi = limbi_protejate(radacina)
	except Exception as e:
		print('[HdsPachete] limbile protejate: %s' % type(e).__name__)
		return None

	def pastreaza(nume):
		return pachet_comun(nume) or nume in imagine or nume in limbi

	if not fara_marcaj_automat(text, pastreaza)[1]:
		return []
	fd = None
	try:
		import fcntl
	except ImportError:            # probes on Windows: without lock
		fcntl = None
	if fcntl is not None:
		try:
			fd = os.open(_cale(radacina, lacat), os.O_RDWR)
		except OSError as e:
			import errno
			if e.errno != errno.ENOENT:
				return None
			fd = None              # without file no opkg runs (it creates and deletes it itself)
	if fd is not None:
		try:
			fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
		except (IOError, OSError):
			os.close(fd)
			return None
	tmp = cale + '.hds-pastrate'
	try:
		with open(cale, 'rb') as fh:
			text = fh.read().decode('utf-8', 'surrogateescape')
		nou, schimbate = fara_marcaj_automat(text, pastreaza)
		if schimbate:
			mod = stat.S_IMODE(os.stat(cale).st_mode)
			with open(tmp, 'wb') as fh:
				fh.write(nou.encode('utf-8', 'surrogateescape'))
				fh.flush()
				os.fsync(fh.fileno())
			os.chmod(tmp, mod)
			os.replace(tmp, cale)
			print('[HdsPachete] instalate de utilizator acum (nu mai pleaca la --autoremove): %s' % ', '.join(schimbate))
		return schimbate
	except (OSError, IOError) as e:
		print('[HdsPachete] starea pachetelor, scrierea: %s' % type(e).__name__)
		try:
			os.remove(tmp)
		except OSError:
			pass
		return None
	finally:
		if fd is not None:
			try:
				fcntl.lockf(fd, fcntl.LOCK_UN)
			except (IOError, OSError):
				pass
			os.close(fd)


# ---------------------------------------------------------------- the list of opkg, whole over a power cut

# LOT2212U: the text of lista_alaturata.py, one tab to the right and otherwise unchanged; the same in Components/HdsPachete.py and in
# tools/hds-actualizare-intrerupta.py, which runs before the interface (teste/test_cor2_lista_alaturata.py compares them)
def _lista_alaturata():
	"""opkg rewrites its package list (/var/lib/opkg/status) in place, at its end: a power cut then leaves it empty or cut, and nothing can be
	installed any more. Here opkg works on a list beside it, moved over the good one in one step after everything is on the flash. Cut at any
	moment before, the good list is whole and says what was there before.

		lista = ListaAlaturata(jurnal=write_a_row)
		cod = subprocess.call(['opkg'] + lista.incepe() + ['install', ...])
		lista.incheie(cod)

	A caller that dies while its opkg works (`killall -9 enigma2` in the script of a package) leaves the list to who comes next: incepe() or
	ramasa() finish it. The settings in /tmp say of which start of the receiver they are: of this one = no power cut since, so what opkg has left
	is what it wrote.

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
	SEMN, SEMN_PORNIRE = '# hds-lista ', '# hds-pornire '		# in the settings: the good lists of this opkg, for who has to finish them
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


	def _pornirea():
		"""which start of the receiver this is"""
		return (_citeste('/proc/sys/kernel/random/boot_id') or b'').decode('ascii', 'replace').strip()


	def _buna(date, veche):
		"""Whole. When the list from before does not read whole by itself (a package without Version, from another tool), its end is enough"""
		return strofe(date) or (strofe(veche) is None and date.endswith(b'\n\n'))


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
				self._lasata()
				randuri, status, dosare = self._configurarea()
				for d in dosare:
					self._copiaza((self.r + d.rstrip('/') + status) if self.r else (d.rstrip('/') + status))
				if not self.liste:
					raise OSError('nicio lista')
				ListaAlaturata._nr += 1
				self.cale_conf = os.path.join(self.r + DOSAR_CONF, 'hds-opkg-%d-%d.conf' % (os.getpid(), ListaAlaturata._nr))
				with open(self.cale_conf, 'w') as f:
					f.write('\n'.join(randuri + ['option status_file %s%s' % (status, COADA)] +
						[SEMN_PORNIRE + _pornirea()] + [SEMN + x[0] for x in self.liste]) + '\n')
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
				if not _buna(date, veche) and not (nr and cod == 0 and not date):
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

		# ------------------------------------------------------------ of a caller that is no more

		def _lasata(self):
			"""Only with the lock of opkg: then an opkg without its caller has written everything, info/*.list too. What it has left takes the
			place of the good lists, like in incheie(). -> True: it was stopped, or the power went out: the good lists stay"""
			oprita = False
			for conf in glob.glob(os.path.join(self.r + DOSAR_CONF, 'hds-opkg-[0-9]*.conf')):
				randuri = (_citeste(conf) or b'').decode('utf-8', 'surrogateescape').splitlines()
				cai = [x[len(SEMN):] for x in randuri if x.startswith(SEMN)]
				if not cai or any(self._lucreaza(cale + COADA) for cale in cai):
					continue
				noi = [(cale, _citeste(cale + COADA), _citeste(cale) or b'') for cale in cai]
				noi = [x for x in noi if x[1] is not None and x[1] != x[2]]
				# the last package of a stick may go; the list of the receiver, the first one, is never empty
				if noi and SEMN_PORNIRE + _pornirea() in randuri and all(_buna(date, acum) and self._terminat(cale, date, acum) or
						not date and cale != cai[0] for cale, date, acum in noi):
					for cale, date, acum in noi:
						self._pastreaza(cale, date, acum)
						_discul(os.path.dirname(cale))
						_pe_disc(cale + COADA)
						os.replace(cale + COADA, cale)
						_pe_disc(os.path.dirname(cale))
					self.jurnal('lista alaturata: cine a pornit opkg nu mai e; lista lasata de opkg e pusa la loc')
				else:
					oprita = True
				for cale in cai:
					_sterge(cale + COADA)
				_sterge(conf)
			return oprita

		def _terminat(self, cale, date, acum):
			"""opkg 0.10 writes <package>.list when it unpacks, before its list: an installed package without one would have files without an owner"""
			def versiunea(text):
				return [r for r in text.split(b'\n') if r.startswith(b'Version:')]
			info, vechi = os.path.join(os.path.dirname(cale), 'info'), dict(strofe(acum) or ())
			for nume, text in strofe(date) or ():
				if versiunea(text) != versiunea(vechi.get(nume, b'')) and any(r.startswith(b'Status:') and r.endswith(b' installed') for r in text.split(b'\n')):
					if not os.path.exists(os.path.join(info, os.fsdecode(nume) + '.list')):
						return False
			return True

		def _pastreaza(self, cale, date, acum):
			"""opkg deletes <package>.control with the package. One that is only in the good list and still has it was not removed: another opkg
			put it there meanwhile, or the new list was cut exactly between two packages, when it still reads whole"""
			info, sunt = os.path.join(os.path.dirname(cale), 'info'), set(n for n, _t in strofe(date) or ())
			lipsa = [t for n, t in strofe(acum) or () if n not in sunt and os.path.exists(os.path.join(info, os.fsdecode(n) + '.control'))]
			if lipsa:
				with open(cale + COADA, 'wb') as f:
					f.write(date + b''.join(t + b'\n\n' for t in lipsa))

		def _lucreaza(self, noua):
			"""its caller lives and holds it"""
			if fcntl is None or not os.path.exists(noua):
				return False
			with open(noua, 'rb') as f:
				try:
					fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
					return False
				except (IOError, OSError):
					return True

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
					if os.fstat(fd).st_ino == os.stat(self.r + LACAT).st_ino:		# opkg deletes its file at the end: not a deleted one
						self.lacat = fd
						return True
					os.close(fd)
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


	def _sterge(cale):
		try:
			os.unlink(cale)
		except OSError:
			pass


	def ramasa(radacina='', status=STATUS, jurnal=None, asteptare=0):
		"""At the start of the receiver and before any opkg: finishes what an opkg without its caller has left (it may still work: `asteptare`
		seconds for it). True when the last opkg was cut: the good list is the old one, what is left of the new one goes away"""
		lista = ListaAlaturata(radacina, jurnal=jurnal)
		noua = lista.r + status + COADA
		if not os.path.exists(noua) or lista._lucreaza(noua) or not lista._ia_lacatul(asteptare):
			return False
		try:
			oprita = lista._lasata()
			for dosar in lista._configurarea()[2]:		# without the settings in /tmp: a power cut
				noua = lista.r + dosar.rstrip('/') + status + COADA
				if os.path.exists(noua) and not lista._lucreaza(noua):
					_sterge(noua)
					oprita = True
			return oprita
		except (IOError, OSError) as e:
			lista.jurnal('lista alaturata: nu s-a putut incheia: %s' % e)
			return False
		finally:
			lista._lasa_lacatul()

	return locals()


LISTA = SimpleNamespace(**_lista_alaturata())


_PE_RECEPTOR = os.name == 'posix'      # the tests on Windows have no receiver at "/"
_SCRIU_LISTA = ('install', 'upgrade', 'remove', 'configure', 'flag')


def schimba_lista(argumente):
	"""True for an opkg command (list, with or without the program) that writes its list"""
	argumente = [a for a in argumente or () if isinstance(a, str)]
	return any(a in _SCRIU_LISTA for a in argumente) and not any(a in ('--noaction', '--download-only') for a in argumente)


def _jurnal_lista(rand):
	print('[HdsPachete] ' + rand)
	try:
		scrie_jurnal_rotit(DOSAR_JURNALE + '/hds-extensii.log', '%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), rand))
	except Exception as e:           # never stops what opkg has left
		print('[HdsPachete] jurnalul: %s' % type(e).__name__)


def _operatia(radacina):
	return _cale(radacina, Configurare().status_file) + '.hds-operatie'


class ListaOpkg(object):
	"""COR2412A: the one place where every opkg of the interface gets the list beside (LISTA.ListaAlaturata) and gives it back. Only on
	a worker: incepe() copies ~1 MB, incheie() waits for the disk.

	comanda: with or without the program; [options of opkg first] is what goes right after the program."""
	def __init__(self, comanda, radacina='/'):
		self.radacina, self.comanda, self.lista = radacina, list(comanda), None
		self.scrie = schimba_lista(self.comanda)

	def incepe(self):
		"""-> the command to run"""
		termina_ramasa(self.radacina)
		if not self.scrie or self.radacina == '/' and not _PE_RECEPTOR:
			return self.comanda
		comanda, conf = list(self.comanda), []
		while '-f' in comanda[:-1]:
			i = comanda.index('-f')
			conf.append(comanda[i + 1])
			del comanda[i:i + 2]
		try:
			self._noteaza(comanda)
			self.lista = LISTA.ListaAlaturata('' if self.radacina == '/' else self.radacina, conf or None, _jurnal_lista)
			locul = next(k for k, a in enumerate(comanda) if a in _SCRIU_LISTA or a.startswith('-'))      # after the program
			return comanda[:locul] + self.lista.incepe() + comanda[locul:]
		except Exception as e:
			print('[HdsPachete] lista opkg alaturata: %s: %s' % (type(e).__name__, e))
			return self.comanda

	def _noteaza(self, comanda):
		"""What is asked for, for the message after a power cut (text_intrerupta)"""
		i = next(k for k, a in enumerate(comanda) if a in _SCRIU_LISTA)
		pachete = [posixpath.basename(a).split('_', 1)[0] for a in comanda[i + 1:] if not a.startswith('-')]
		with open(_operatia(self.radacina), 'w') as f:
			json.dump({'fel': comanda[i], 'pachete': pachete, 'proces': _procesul()}, f)
			f.flush()
			os.fsync(f.fileno())

	def incheie(self, cod):
		"""After opkg, whatever its code; None = stopped. The list of opkg takes the place of the good one, everything on the disk."""
		lista, self.lista = self.lista, None
		if not self.scrie:
			return
		try:
			if lista is not None:
				pe_loc = not lista.liste
				lista.incheie(cod)
				invalideaza_strofe()
				if not pe_loc:
					return
			pe_disc(self.radacina)       # opkg wrote in place, as until now
		except Exception as e:
			print('[HdsPachete] lista opkg alaturata: %s: %s' % (type(e).__name__, e))
		finally:
			_sterge(_operatia(self.radacina))


def cu_lista(comanda, ruleaza, radacina='/'):
	"""ruleaza(command) with the list beside; its result is a code, a (code, ...) or what subprocess.run gives. Only on a worker."""
	lista, cod = ListaOpkg(comanda, radacina), None
	try:
		rez = ruleaza(lista.incepe())
		cod = rez[0] if isinstance(rez, tuple) else getattr(rez, 'returncode', rez)
		return rez
	finally:
		lista.incheie(cod)


def incheie_pe_fir(lista, cod):
	"""For who learns on the interface thread that its opkg has ended"""
	if lista is not None:
		_fire.start_new_thread(lista.incheie, (cod,))


def incheie_dupa(lista, proces):
	"""For who no longer waits for its opkg (subprocess.Popen), which goes on"""
	def asteapta():
		while proces.poll() is None:
			time.sleep(1)
		lista.incheie(proces.returncode)
	_fire.start_new_thread(asteapta, ())


def _procesul():
	try:
		with open('/proc/sys/kernel/random/boot_id') as f:
			pornire = f.read().strip()
	except (IOError, OSError):
		pornire = ''
	return '%s:%d' % (pornire, os.getpid())


def _sterge(cale):
	try:
		os.remove(cale)
	except OSError:
		pass


def lista_ramasa(radacina='/'):
	"""One os.path.exists: is there a list beside? (also while an opkg works)"""
	return os.path.exists(_cale(radacina, Configurare().status_file) + LISTA.COADA)


def termina_ramasa(radacina='/', spune=True, asteptare=0):
	"""Before any opkg and at the start, on a worker: what an opkg without its caller has left beside is finished, or thrown away when it was
	stopped (LISTA.ramasa). `spune`: Extensions says once what was stopped. asteptare: seconds for an opkg that still works."""
	if not lista_ramasa(radacina):
		return
	try:
		operatie = _operatia(radacina)
		oprita = LISTA.ramasa('' if radacina == '/' else radacina, citeste_configurarea(radacina).status_file, _jurnal_lista, asteptare)
		if lista_ramasa(radacina):       # it still works
			return
		invalideaza_strofe()
		if oprita:
			with open(operatie) as f:
				d = json.load(f)
			nume = [n for n in d['pachete'] if nume_valid(n) and n.startswith(PREFIX)]
			_jurnal_lista('opkg oprit la jumatate (%s %s): ramane lista dinainte' % (d['fel'], ' '.join(d['pachete'])))
			if spune and nume and d.get('proces') != _procesul():
				with open(operatie[:-len('operatie')] + 'intrerupta', 'w') as f:
					json.dump({'fel': d['fel'], 'pachete': nume}, f)
		_sterge(operatie)
	except Exception as e:
		print('[HdsPachete] lista opkg ramasa: %s: %s' % (type(e).__name__, e))


def termina_la_pornire(radacina='/', spune=True):
	"""From the start of the interface"""
	if lista_ramasa(radacina):
		_fire.start_new_thread(termina_ramasa, (radacina, spune, 1200))


ASTEPTARE_DISC_S = 60


def pe_disc(radacina='/', asteptare=ASTEPTARE_DISC_S):
	"""What the interface wrote reaches the disk too (3 s after "done", a power cut left two .pyc of a new extension empty). Only on a
	worker: seconds on a slow flash; a network disk that no longer answers would hold sync for ever."""
	sync = getattr(os, 'sync', None)
	if sync is None:             # tests on Windows
		return False
	gata = _fire.allocate_lock()
	gata.acquire()

	def scrie():
		try:
			sync()
		finally:
			gata.release()
	_fire.start_new_thread(scrie, ())
	if gata.acquire(True, asteptare):
		return True
	print('[HdsPachete] sync nu s-a terminat in %d s (un disc care nu raspunde?)' % asteptare)
	return False


TEXTE_INTRERUPTA = {'remove': N_('%s nu a fost șters.'), 'upgrade': N_('%s nu a fost actualizat.')}
_INTRERUPTA = {'text': '', 'tv': False}


def text_intrerupta(catalog=None, tv=False, radacina='/'):
	"""What a power cut stopped, for Extensions: once on TV; on the web page until the interface restarts or a new job starts."""
	cale = _cale(radacina, Configurare().status_file) + '.hds-intrerupta'
	if os.path.exists(cale):
		try:
			with open(cale) as f:
				d = json.load(f)
			toate = catalog.pachete if catalog is not None else {}
			nume = ', '.join(toate[n].titlu if n in toate else nume_scurt(str(n)) for n in d['pachete'][:3])
			_INTRERUPTA.update(tv=False, text='%s %s' % (_t(TEXTE_INTRERUPTA.get(d.get('fel'), N_('%s nu a fost instalat.'))) % nume,
				_t(N_('Încearcă din nou.'))))
		except (ValueError, KeyError, TypeError):
			pass
		os.remove(cale)
	if tv:
		text = '' if _INTRERUPTA['tv'] else _INTRERUPTA['text']
		_INTRERUPTA['tv'] = True
		return text
	return _INTRERUPTA['text']


# ---------------------------------------------------------------- unconfigured packages and disk logs

# states from Status (opkg) of a package unpacked but unconfigured: its post-installation script (postinst)
# failed or installation stopped halfway
STARI_NECONFIGURATE = ('unpacked', 'half-configured', 'half-installed')
# logs that must remain after restart stay in the logs folder on internal memory (shown by System
# Logs on TV and web interface); each at most MARIME_JURNAL, plus an old copy (<name>.1)
DOSAR_JURNALE = '/home/root/logs'
MARIME_JURNAL = 128 * 1024
def fara_parola(text):
	"""Full text, including usernames and passwords from addresses (RULE 0, ASI7: in the image nothing is masked until after
	1.0; the extension log on the receiver shows source addresses as they are). The name remains for those who call it."""
	return text if isinstance(text, str) else str(text)


def pachete_neconfigurate(radacina='/', conf=None):
	"""Names of packages from opkg status left unconfigured (STARI_NECONFIGURATE), in order. opkg 0.8.0 tries to
	configure them again at the end of ANY installation (opkg_configure_packages) and exits with 255 when one fails
	again, even if the requested packages installed fine."""
	conf = conf or citeste_configurarea(radacina)
	rez = []
	for s in citeste_strofe(_cale(radacina, conf.status_file)):
		n = s.get('package', '')
		stare = s.get('status', '').split()
		if n and any(x in stare for x in STARI_NECONFIGURATE):
			rez.append(n)
	return sorted(set(rez))


def scrie_jurnal_rotit(cale, text, maxim=MARIME_JURNAL, sincron=False):
	"""Adds text to log `cale`. When it would exceed `maxim` bytes, the log so far moves to <path>.1 (only one old
	one; the previous one is lost), so at most 2 x max stay on disk. The folder must exist (on receiver DOSAR_JURNALE
	is created by the guardian at startup; not created from here, so PC probes don't write outside their folders);
	no symbolic links (O_NOFOLLOW, and a link placed instead of the file is not followed), new file with
	permissions 0600. sync: fsync after write (a hard restart of the receiver, e.g., from HW watchdog, otherwise
	leaves the last minute's lines as zeros on eMMC). sync=SINCRON_FUNDAL: writing remains here (row order and rotation
	are the caller's), and fsync is done by a separate thread (sincronizeaza_in_fundal). False on any error (does
	not throw)."""
	date = (text if isinstance(text, str) else str(text)).encode('utf-8', 'replace')[:maxim]
	fundal = sincron == SINCRON_FUNDAL
	try:
		if not os.path.isdir(os.path.dirname(cale) or '.') or os.path.islink(cale):
			return False
		if os.path.isfile(cale) and os.path.getsize(cale) + len(date) > maxim:
			os.replace(cale, cale + '.1')
			if fundal:
				sincronizeaza_in_fundal(cale + '.1')
		fd = os.open(cale, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0) |
			getattr(os, 'O_BINARY', 0), 0o600)
		try:
			os.write(fd, date)
			if sincron and not fundal:
				os.fsync(fd)
		finally:
			os.close(fd)
		if fundal:
			sincronizeaza_in_fundal(cale)
		return True
	except (IOError, OSError):
		return False


# log fsync on a separate thread (0.7.5 ASM, TODO 15.11 00:02 (HdsPachete in thread)): on Vu+ Solo SE, during update,
# HdsActualizari._log performed fsync on thread enigma2 for every line written by opkg, and opkg wrote to internal
# memory at the same time: the main thread stalled 2,8-4 s (HdsPaznic, assistance 011723) and keys delayed up to 1,4 s.
# Now thread enigma2 only writes (in kernel memory, a few microseconds); fsync is done by a single thread per file, which
# resumes once if more lines were written while it was working (requests during it do not start other threads). What was
# written remains even after interface restart (kernel memory is not lost); fsync keeps the lines even after a hard
# restart, as before, with a delay of at most the duration of an fsync.
SINCRON_FUNDAL = 'fundal'


class _ScriitorJurnale:
	"""A single queue, in order of requests, with memory limit and exit barrier."""
	def __init__(self):
		import threading
		from collections import deque
		self._cond = threading.Condition()
		self._coada = deque()
		self._octeti = self._cerut = self._scris = 0
		self._pornit = False

	def trimite(self, cale, text, maxim, sincron):
		import _thread
		date = (text if isinstance(text, str) else str(text)).encode('utf-8', 'replace')[:maxim]
		with self._cond:
			if self._octeti + len(date) > 1024 * 1024:
				print('[HdsPachete] jurnalul asteapta discul; coada este plina')
				return False
			if not self._pornit:
				try:
					_thread.start_new_thread(self._ruleaza, ())
				except Exception:
					return False
				self._pornit = True
			self._cerut += 1
			self._coada.append((self._cerut, cale, date, maxim, sincron))
			self._octeti += len(date)
			self._cond.notify()
		return True

	def _ruleaza(self):
		import threading
		threading.current_thread().name = 'HdsJurnaleDisc'
		while True:
			with self._cond:
				while not self._coada:
					self._cond.wait()
				cerut, cale, date, maxim, sincron = self._coada.popleft()
			try:
				if not scrie_jurnal_rotit(cale, date.decode('utf-8', 'replace'), maxim, bool(sincron)):
					print('[HdsPachete] jurnalul nu a putut fi scris')
			except Exception as eroare:
				print('[HdsPachete] jurnalul: %s' % type(eroare).__name__)
			finally:
				with self._cond:
					self._octeti -= len(date)
					self._scris = cerut
					self._cond.notify_all()

	def asteapta(self, timeout=2):
		with self._cond:
			cerut = self._cerut
			return self._cond.wait_for(lambda: self._scris >= cerut, timeout)


_scriitorJurnale = _ScriitorJurnale()


def scrie_jurnal_fundal(cale, text, maxim=MARIME_JURNAL, sincron=False):
	"""Accepts a line without I/O on the caller; the result confirms only queuing."""
	return _scriitorJurnale.trimite(cale, text, maxim, sincron)


import atexit
atexit.register(_scriitorJurnale.asteapta)

_sincron_fundal = {}            # path -> True when another fsync is needed after the current one
_lacat_sincron = _fire.allocate_lock()


def sincronizeaza_in_fundal(cale):
	"""fsync on `cale` on a separate thread; True when a new thread started, False when one is already working (resumes)."""
	with _lacat_sincron:
		if cale in _sincron_fundal:
			_sincron_fundal[cale] = True
			return False
		_sincron_fundal[cale] = False
	try:
		_fire.start_new_thread(_sincronizeaza, (cale,))
	except Exception:
		with _lacat_sincron:
			_sincron_fundal.pop(cale, None)
		return False
	return True


def _sincronizeaza(cale):
	while True:
		try:
			fd = os.open(cale, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0))
			try:
				os.fsync(fd)
			finally:
				os.close(fd)
		except (IOError, OSError):
			pass
		with _lacat_sincron:
			if _sincron_fundal.get(cale):
				_sincron_fundal[cale] = False
				continue
			_sincron_fundal.pop(cale, None)
			return


# ---------------------------------------------------------------- .ipk files from stick, disk or network

def fisier_ipk_permis(cale, radacina='/'):
	"""real path of an .ipk that can be installed (existent, in RADACINI_FISIERE or RADACINI_REALE), otherwise None"""
	if not isinstance(cale, str) or not cale.startswith('/') or not cale.lower().endswith('.ipk'):
		return None
	if any(ord(c) < 32 or c == '\x7f' for c in cale) or not e_utf8(cale):
		return None
	reala = os.path.realpath(_cale(radacina, cale))
	baza = os.path.realpath(radacina) if radacina and radacina != '/' else ''
	if baza:
		if not reala.startswith(baza + os.sep):
			return None
		interior = '/' + os.path.relpath(reala, baza).replace(os.sep, '/')
	else:
		interior = reala
	if not interior.lower().endswith('.ipk') or not os.path.isfile(reala):
		return None
	if not any(interior == r or interior.startswith(r + '/') for r in RADACINI_FISIERE + RADACINI_REALE):
		return None
	return interior


def locuri_retea():
	"""network locations (paths without '/' at the end): LOCURI_RETEA and every network mount from /proc/mounts
	(HDS_PROBA_MOUNTS for probes, via Components/HdsNavigator.py readMountTable). Only reads the table,
	does not touch mounts. System root is never among them."""
	locuri = list(LOCURI_RETEA)
	for punct, (sursa, tip) in sorted(readMountTable().items()):
		if punct != '/' and punct.startswith('/') and (tip in TIPURI_RETEA or sursa.startswith('//')) and punct not in locuri:
			locuri.append(punct)
	return locuri


def _sub(cale, locuri):
	return any(cale == l or cale.startswith(l + '/') for l in locuri)


def _numele_exista(radacina, cale):
	"""path exists, found from the parent folder list (without stat on it: it might be a network mount that does not respond)"""
	parinte, nume = cale.rsplit('/', 1)
	try:
		return nume in os.listdir(_cale(radacina, parinte or '/'))
	except OSError:
		return False


def _tinta_radacinii(radacina, cale, sare):
	"""where root `cale` leads when it is a link (in image HDSatelit /hdd -> media/hdd and /mnt -> media), found textually with
	os.readlink; path when it is not a link. On a target that is a network location lstat is no longer performed."""
	for _k in range(8):
		if _sub(cale, sare):
			break
		try:
			if not os.path.islink(_cale(radacina, cale)):
				break
			t = os.readlink(_cale(radacina, cale)).replace(os.sep, '/')
		except OSError:
			break
		# an absolute target is in the image (root), a relative one is relative to the link folder
		cale = posixpath.normpath(t if t.startswith('/') else posixpath.join(posixpath.dirname(cale), t))
	return cale


def e_plugin_ipk(cale, nume=''):
	"""True for an enigma2 plugin package (enigma2-plugin-*), from the package name or else the file name"""
	baza = (nume or posixpath.basename(cale or '')).lower()
	return baza.startswith('enigma2-plugin-')


from collections import deque
from itertools import islice
from threading import Event

# COR2412B: a search stops after TIMP_CAUTARE_IPK seconds and shows what it has found; "Continue" goes on from there, longer, because the
# user asked for it. The control of the files found is read for at most TIMP_CONTROL_IPK more.
TIMP_CAUTARE_IPK = 2.0
TIMP_CONTINUARE_IPK = 5.0
TIMP_CONTROL_IPK = 2.0
# a disk that has not answered for this long (it starts, it is damaged) is left to its thread and the others are read meanwhile
TACERE_IPK = 0.5
# a folder with more entries than this lets the others pass first
PORTIE_IPK = 1500
# big folders without packages put there by the user (recordings, picons, posters, images of receivers, bins of other systems): read after all
# the others, not left out
_DOSARE_LA_URMA = re.compile(r'^(movies?|recordings?|timeshift|[a-z]{0,2}picons?.*|posters?|backdrops?|images?|imagebackups?|(open-?)?multiboot.*|'
	r'system volume information|\$recycle\.bin|found\.\d+|lost\+found)$', re.I)


def _semn_disc(cale):
	"""which disk is at `cale` now: another stick can come under the same name"""
	try:
		s = os.stat(cale)
		return s.st_dev, s.st_ino, os.statvfs(cale).f_blocks if hasattr(os, 'statvfs') else 0
	except OSError:
		return ()


class _FirIpk(object):
	"""one thread of a search: where it is and when it last moved"""

	def __init__(self, maxim_nume=3000, cedeaza=False):
		self.gata = Event()
		self.loc = None
		self.la = 0.0
		self.nume = maxim_nume       # how many names it may still find
		self.cedeaza = cedeaza
		self.felie, self.pasi = 0.0, 0
		self.eroare = None

	def pas(self, termen):
		"""at every entry: False when the search has to stop. On a thread it also gives the interface its turn (as _cedeaza, but without
		waiting for the end of a key press: that would use up the whole time of the search)"""
		self.la = _ceas()
		self.pasi += 1
		if self.cedeaza and not self.pasi % 16 and _ceas_felie() - self.felie >= FELIE_LUCRU_S:
			time.sleep(PAUZA_LUCRU_S)
			self.felie = _ceas_felie()
		return self.nume > 0 and (termen is None or self.la < termen)


class _LocIpk(object):
	"""One place of the search: /tmp, a mounted stick or disk, or the rest of /media. It keeps its folders still to be read, each with the
	number of entries already read, so the search can go on later; nothing stays open on a stick, which could not be taken out.
	One thread at a time is inside (`ocupat`)."""

	def __init__(self, cheie, nivel):
		self.cheie = cheie                         # (path shown, path without the link, source and type of its mount)
		self.cale, self.tinta = cheie[:2]
		self.nivel = nivel                         # its depth under the root of the search
		self.sare = []                             # network locations in it
		self.semn = None
		self.ocupat = False
		self.vizite = 0
		self.inceput = self.refa = True
		self.de_la_capat()

	def de_la_capat(self):
		self.coada = deque([(self.cale, self.nivel, 0)])      # (folder, depth, entries already read)
		self.tarzii = deque()
		self.gasite = {}                           # {real path: (path, size, date)}
		self.intalnite = []                        # network locations met and skipped
		self.vazute = set()                        # the folders of its root, already in the queue
		self.ascunse = 0

	def rand(self):
		"""order between places: the roots of all of them, then their first level, and so on; the big folders at the end"""
		if self.inceput:
			return 0, 0, self.vizite
		coada = self.coada or self.tarzii
		return int(not self.coada), coada[0][1] - self.nivel, self.vizite

	def citeste(self, p, fir, termen):
		"""reads its next folder"""
		if self.inceput:
			self.inceput = False
			semn = _semn_disc(_cale(p.radacina, self.cale))
			if self.refa or semn != self.semn:
				self.de_la_capat()
				self.semn, self.refa = semn, False
			else:
				# the search goes on: what was put in the root meanwhile, from another computer
				ascunse = self.ascunse
				self._dosar(p, fir, termen, self.cale, self.nivel, 0, PORTIE_IPK, False)
				self.ascunse = ascunse
				return
		coada = self.coada or self.tarzii
		tarziu = coada is self.tarzii
		cale, nivel, citite = coada.popleft()
		# a bigger part each time: the entries already read have to be passed over again
		n = self._dosar(p, fir, termen, cale, nivel, citite, max(PORTIE_IPK, citite), tarziu)
		if n is None:
			return
		if n - citite >= PORTIE_IPK:
			self.tarzii.append((cale, nivel, n))
		else:
			coada.appendleft((cale, nivel, n))

	def _dosar(self, p, fir, termen, dosar, nivel, citite, portie, tarziu):
		"""reads a folder from the entry `citite` on; None at its end, otherwise how many entries were read"""
		n = citite
		try:
			with os.scandir(_cale(p.radacina, dosar)) as intrari:
				if citite:
					deque(islice(intrari, citite), maxlen=0)
				for e in intrari:
					if not fir.pas(termen) or n - citite >= portie:
						return n
					n += 1
					try:
						self._intrare(p, fir, e, dosar, nivel, tarziu)
					except OSError:
						continue
		except OSError:
			pass                                       # it cannot be read, or not to its end (a damaged stick): the search goes on
		return None

	def _intrare(self, p, fir, e, dosar, nivel, tarziu):
		if e.name.startswith('.'):
			self.ascunse += 1
		# checked by name, before is_dir: a network location is not touched
		elif self.sare and _sub(dosar + '/' + e.name, self.sare):
			loc = self.tinta + dosar[len(self.cale):] + '/' + e.name       # the name without the link
			if loc not in self.intalnite:
				self.intalnite.append(loc)
		elif e.is_dir(follow_symlinks=False):
			cale = dosar + '/' + e.name
			# another place, or (on a boot stick) the installed system and its copies
			if cale in p.proprii or p.dosar_sistem(dosar, e.name) or nivel >= p.adancime:
				return
			if dosar == self.cale:
				if cale in self.vazute:
					return
				self.vazute.add(cale)
			(self.tarzii if tarziu or _DOSARE_LA_URMA.match(e.name) else self.coada).append((cale, nivel + 1, 0))
		elif e.name.lower().endswith('.ipk') and e.is_file(follow_symlinks=False):
			reala = os.path.realpath(e.path)
			st = e.stat(follow_symlinks=False)
			if reala not in self.gasite:
				fir.nume -= 1
			self.gasite[reala] = (dosar + '/' + e.name, st.st_size, int(st.st_mtime))


class _ParcurgereIpk(object):
	"""The places of a search and the way through them. It stays after the search, so that "Continue" goes on from where it was."""

	def __init__(self, radacina='/', radacini=RADACINI_FISIERE, adancime=5, retea=None, inainte=None):
		self.radacina, self.radacini, self.adancime, self.retea = radacina, radacini, adancime, retea
		# a new search starts from the beginning, but a place that still holds a thread does not get a second one
		self.locuri = [l for l in inainte.locuri if l.ocupat] if inainte is not None else []
		for l in self.locuri:
			l.refa = True
		self.intalnite = []
		self.proprii = set()
		self.sisteme = {}
		self.zavor = _fire.allocate_lock()
		self.fir = None

	def aseaza(self):
		"""The places of now, /tmp (in RAM) first. One that is still here, with the same mount, keeps what it has found and what it still has
		to read; /tmp is read again every time."""
		vechi = dict((l.cheie, l) for l in self.locuri)
		self.locuri, self.intalnite, self.proprii = [], [], set()
		montari = readMountTable() if self.retea is None else {}
		if self.retea is None:
			sare, radacini = locuri_retea(), self.radacini
		else:
			sare = []
			permise = [r for r in self.retea if _sub(r, self.radacini)]
			# a location included in another (/media/net and /media/net/nas) is traversed only once
			radacini = [r for r in permise if not any(a != r and _sub(r, [a]) for a in permise)]
		toate = sorted((x.rstrip('/') or '/' for x in radacini), key=lambda x: x != '/tmp')
		citite, din_legaturi = [], []
		for r in toate:
			# a mount point is not a link: it is not touched here, its disk may not answer
			tinta = _tinta_radacinii(self.radacina, r, sare + list(montari)) if sare else r
			if _sub(tinta, sare):
				# a network location or a link to one (/hdd when /media/hdd is an nfs mount); the name is searched in the parent
				# folder only when that one is not on the network either
				if tinta not in self.intalnite and not _sub(posixpath.dirname(tinta), sare) and _numele_exista(self.radacina, tinta):
					self.intalnite.append(tinta)
			elif tinta != r and _sub(tinta, toate):
				# /mnt -> media, /hdd -> media/hdd: read once, with /media, under its true name
				if tinta not in toate:
					din_legaturi.append(tinta)
			elif tinta != r or os.path.isdir(_cale(self.radacina, r)):
				citite.append((r, tinta))

		def pune(cale, tinta, nivel):
			if cale in self.proprii:
				return
			cheie = (cale, tinta, montari.get(tinta))
			loc = vechi.get(cheie) or _LocIpk(cheie, 0 if cale in din_legaturi else nivel)
			loc.sare = [cale + l[len(tinta):] for l in sare if l.startswith(tinta.rstrip('/') + '/')]
			loc.inceput, loc.vizite = True, 0
			if cale == '/tmp':
				loc.refa = True
			self.locuri.append(loc)
			self.proprii.add(cale)
		for r, tinta in citite:
			pune(r, tinta, 0)
			# every mounted stick or disk is a place of its own
			for punct in sorted(montari):
				parti = punct[len(tinta.rstrip('/')) + 1:].split('/')
				if punct.startswith(tinta.rstrip('/') + '/') and not _sub(punct, sare) and len(parti) <= self.adancime and \
						not any(x.startswith('.') for x in parti):
					pune(r.rstrip('/') + '/' + '/'.join(parti), punct, len(parti))
		for t in din_legaturi:
			pune(t, t, 0)
		if '/media' in self.proprii:
			# a stick that has only a link in /media (links are not followed there) is read where the system mounted it
			surse = set(l.cheie[2][0] for l in self.locuri if l.cheie[2])
			for punct, (sursa, _tip) in sorted(montari.items()):
				if _sub(punct, ('/run/media',)) and sursa.startswith('/dev/') and sursa not in surse:
					pune(punct, punct, 1)

	def dosar_sistem(self, parinte, nume):
		if nume not in ('usr', 'etc', 'var', 'lib', 'lib64', 'bin', 'sbin', 'proc', 'sys', 'dev', 'lost+found'):
			return False
		if parinte not in self.sisteme:
			# Only a recognized Linux tree, not any user folder named lib or usr.
			real = _cale(self.radacina, parinte)
			self.sisteme[parinte] = all(os.path.isdir(os.path.join(real, n)) for n in ('usr', 'etc', 'var'))
		return self.sisteme[parinte]

	def ramase(self):
		"""the places not read to the end"""
		return [l.cale for l in self.locuri if l.ocupat or l.inceput or l.coada or l.tarzii]

	def _ia(self, fir, termen, loc=None):
		"""takes a place for this thread: `loc`, or the one whose turn it is; None when there is none or another thread took over"""
		with self.zavor:
			acum = _ceas()
			if self.fir is not fir or (termen is not None and acum >= termen):
				return None
			if loc is None:
				libere = [l for l in self.locuri if not l.ocupat and (l.inceput or l.coada or l.tarzii)]
				if not libere:
					return None
				loc = min(libere, key=_LocIpk.rand)
				loc.vizite += 1
			elif loc.ocupat:
				return None
			loc.ocupat = True
			fir.la, fir.loc = acum, loc
			return loc

	def _lasa(self, fir):
		fir.loc.ocupat = False
		fir.loc = None

	def umbla(self, fir, termen, maxim_dosare=4000):
		while maxim_dosare > 0 and fir.nume > 0:
			loc = self._ia(fir, termen)
			if loc is None:
				return
			maxim_dosare -= 1
			try:
				loc.citeste(self, fir, termen)
			finally:
				self._lasa(fir)

	def locul(self):
		"""{path: the place it was found in}"""
		rez = {}
		for l in self.locuri:
			for x in l.gasite.copy().values():
				rez.setdefault(x[0], l)
		return rez

	def control(self, fir, termen, fisiere, citite):
		"""reads the control of `fisiere` {(path, size, date): place} into `citite`; the files of a place that does not answer stay for later"""
		for x, loc in fisiere.items():
			cheie = x + (self.radacina,)
			if cheie not in citite and self._ia(fir, termen, loc) is not None:
				try:
					citite[cheie] = FisierIpk(x[0], x[1], x[2], radacina=self.radacina)
				finally:
					self._lasa(fir)

	def cu_paza(self, lucru, termen, locuri):
		"""`lucru(fir)`, which works in `locuri`, on a thread, waited for until `termen`. The thread that is inside a place that does not answer
		stays there alone and another one goes on with the others."""
		def pe_fir(fir):
			try:
				lucru(fir)
			except Exception as e:
				fir.eroare = e
			finally:
				fir.gata.set()
		while True:
			fir = self.fir = _FirIpk(cedeaza=True)
			_fire.start_new_thread(pe_fir, (fir,))
			while not fir.gata.wait(.02) and not (fir.loc is not None and _ceas() - fir.la >= TACERE_IPK) and _ceas() < termen + .2:
				pass
			if fir.eroare is not None:
				raise fir.eroare
			ocupate = [l for l in locuri if l.ocupat]
			if fir.gata.is_set():
				# only places held by earlier threads are left: until one of them answers
				while ocupate and all(l.ocupat for l in ocupate) and _ceas() < termen:
					time.sleep(.02)
			if not ocupate or _ceas() >= termen:
				self.fir = None
				return

	def rezultat(self, maxim, info=None):
		"""[(path, size, date)], in order, at most `maxim`"""
		gasite = {}
		for l in self.locuri:
			for reala, x in l.gasite.copy().items():
				gasite.setdefault(reala, x)

		def ordine(x):
			# plugins first, then the newest: a stick with a copy of a feed (hundreds of newer python3-* libraries) hid the
			# person's plugins at the end of the list or past the cut (FAA7MED, GigaBlue UHD TRIO 4K, forum 588 #3880)
			return not e_plugin_ipk(x[0]), -x[2], x[0]
		rez = sorted(gasite.values(), key=ordine)
		taiat = len(rez) > maxim
		if taiat:
			# what the user has just put in /tmp is not the one left out
			rez = sorted(sorted(rez, key=lambda x: not x[0].startswith('/tmp/'))[:maxim], key=ordine)
		if info is not None:
			info['mai'] = self.ramase()
			info['taiat'] = taiat or bool(info['mai'])
			info['retea'] = sorted(set(l for l in self.intalnite + [x for y in self.locuri for x in y.intalnite] if _sub(l, RADACINI_FISIERE)))
			info['ascunse'] = sum(l.ascunse for l in self.locuri)
		return rez


def cauta_fisiere_ipk(radacina='/', radacini=RADACINI_FISIERE, adancime=5, maxim=300, maxim_dosare=4000, info=None,
		maxim_nume=3000, retea=None, timp_maxim=TIMP_CAUTARE_IPK):
	"""[(path, size, date)] of .ipk files from roots, first plugins (enigma2-plugin-*), then the newest. Depth 5 (was 4):
	/media is level 0 and the stick level 1, so files four folders down on a stick are found (three before). Does not
	follow links, skips hidden folders and
	unreadable ones; stops at `maxim_nume` names found or `maxim_dosare` folders and returns the newest `maxim` (so a
	folder with thousands of old .ipk files does not hide the newly copied package). Network locations (locuri_retea)
	are not opened: a network folder that does not respond held the search for tens of seconds, and an entry in the
	automount folder triggers mounting; no status check is performed on them either (verification is by name, before
	is_dir). A root that is a link is verified by its target (/mnt -> media would be traversed /media/net under the
	name /mnt/net). Those encountered end up in info['retea']. With `retea` (list of network locations opened by the
	user, usually info['retea'] of the previous search) it searches only in them, excluding locations where installation
	is not possible (RADACINI_FISIERE).
	`info` (dict), if provided, receives 'taiat': True when more were found than are returned or the search did not get to the end,
	'mai': the places not read to the end, 'retea' and 'ascunse' (how many hidden entries were skipped).
	In this thread; CautareIpk does the same on its own threads and can go on later."""
	p = _ParcurgereIpk(radacina, radacini, adancime, retea)
	p.aseaza()
	fir = p.fir = _FirIpk(maxim_nume)
	p.umbla(fir, None if timp_maxim is None else _ceas() + timp_maxim, maxim_dosare)
	return p.rezultat(maxim, info)


def text_mai_cauta():
	"""the row (TV) and the button (web page) that go on with a search that did not get to the end"""
	return '%s · %s' % (_t('Caută fișiere'), _t('Continuă'))


class CautareIpk(object):
	"""Searching for .ipk files in a separate thread. Traversing folders and reading the control file from each file was blocking
	the interface thread (seconds on a slow stick, tens of seconds on an unresponsive network). The thread does not touch the
	interface: at the end, it fills the fields and sets `gata`, the last one; the screen (Screens/HdsExtensii.py) reads them from
	the main thread, with a eTimer. The thread starts with _thread.start_new_thread, as in Hds/DabT2/fundal.py:
	it does not wait for it to start, and a thread hung on a network does not block the
	exit from enigma2."""

	def __init__(self, retea=None, radacina='/', parcurgere=None, timp=TIMP_CAUTARE_IPK):
		self.retea = retea            # None: stick, disk, memory; otherwise network locations opened by the user
		self.radacina = radacina
		self.parcurgere = parcurgere or _ParcurgereIpk(radacina)
		self.timp = timp
		self.pornit = _ceas()
		self.gata = False
		self.fisiere = []             # [FisierIpk], those that can be read first, then the newest ones
		self.taiat = False
		self.mai = False              # it stopped before the end: mai_cauta_ipk goes on
		self.locuri_ramase = []       # the places not read to the end
		self.ascunse = 0
		self.locuri_retea = []        # network locations encountered and skipped (only for search without network)
		self.eroare = None
		self.durata = 0.0

	def porneste(self):
		_fire.start_new_thread(self._lucreaza, ())
		return self

	def text_oprita(self):
		"""why the list may be incomplete, '' when everything was read"""
		return _t('Căutarea s-a oprit după %d secunde.') % max(1, int(round(self.durata))) if self.mai else ''

	def _cauta(self, info, citite):
		"""[(path, size, date)]; the files are read into `citite`"""
		if self.retea is not None:
			gasite = cauta_fisiere_ipk(self.radacina, info=info, retea=self.retea, timp_maxim=None)
			info['mai'] = []
			for x in gasite:
				cheie = x + (self.radacina,)
				if cheie not in citite:
					citite[cheie] = FisierIpk(x[0], x[1], x[2], retea=True, radacina=self.radacina)
			return gasite
		p = self.parcurgere
		p.aseaza()
		termen = _ceas() + self.timp
		p.cu_paza(lambda fir: p.umbla(fir, termen), termen, p.locuri)
		gasite, locul = p.rezultat(300, info), p.locul()
		de_citit = dict((x, locul[x[0]]) for x in sorted(gasite, key=lambda x: not x[0].startswith('/tmp/'))
			if x + (self.radacina,) not in citite and x[0] in locul)
		if de_citit:
			termen = _ceas() + TIMP_CONTROL_IPK
			p.cu_paza(lambda fir: p.control(fir, termen, de_citit, citite), termen, set(de_citit.values()))
		return gasite

	def _lucreaza(self):
		try:
			info = {}
			fel = self.retea is not None
			citite = dict(_citite.get(fel) or {})
			gasite = [x + (self.radacina,) for x in self._cauta(info, citite)]
			# a single assignment: those found now remain for the next search of the same kind
			_citite[fel] = noi = dict((x, citite[x]) for x in gasite if x in citite)
			fisiere = sorted(noi.values(), key=lambda f: (not f.citit, not e_plugin_ipk(f.cale, f.nume), -f.data, f.cale))
			# At opening, we read only control, without extracting data. Content verification remains at the
			# user-requested installation (planFisier), also on a separate thread.
			self.locuri_ramase = info.get('mai') or []
			self.mai = bool(self.locuri_ramase) or len(noi) < len(gasite)
			self.fisiere, self.taiat, self.locuri_retea = fisiere, bool(info.get('taiat')) or self.mai, info.get('retea') or []
			self.ascunse = info.get('ascunse') or 0
		except Exception as e:
			self.eroare = '%s: %s' % (e.__class__.__name__, e)
		self.durata = _ceas() - self.pornit
		self.gata = True


# how long (seconds, from search start) to verify found files on a thread for Python 2
TIMP_PYTHON2 = 10.0

# .ipk files already read (control and Python 2 verdict), by search type (False: stick, disc, /tmp; True: network),
# by (path, size, date, root): a new search does not read or extract them again (12.11.2026: on SF8008 each
# search of 10 packages took 10s of processor, and Sky decoding stopped). Only those found in the last search
# of each type are kept; at most one search of each type runs at once (cautare_ipk), so each thread writes
# only its entry, from a single assignment.
_citite = {}

# ongoing searches, at most one of each type (no network, in network): a reopened screen links to the one running. A thread
# stuck on an unresponsive network cannot be stopped; this way, another one is not started next to it.
_cautari = {}


def cautare_ipk(retea=None, radacina='/'):
	"""the search running of the requested type, otherwise a new one, started now"""
	fel = 'local' if retea is None else 'retea'
	c = _cautari.get(fel)
	if c is None or c.gata:
		inainte = c.parcurgere if c is not None and c.radacina == radacina else None
		c = _cautari[fel] = CautareIpk(retea, radacina, _ParcurgereIpk(radacina, inainte=inainte)).porneste()
	return c


def mai_cauta_ipk(timp=TIMP_CONTINUARE_IPK):
	"""The last search without network, from where it stopped: what it had found stays, /tmp and the root of every disk are read again. A new
	one, from the beginning, when there was none or it got to the end; a disk that has changed is read from the beginning too."""
	c = _cautari.get('local')
	if c is None:
		return cautare_ipk()
	if c.gata:
		if not c.mai:
			return cautare_ipk(radacina=c.radacina)
		c = _cautari['local'] = CautareIpk(None, c.radacina, c.parcurgere, timp).porneste()
	return c


def cautare_in_curs(retea=False):
	c = _cautari.get('retea' if retea else 'local')
	return c is not None and not c.gata


def ultima_cautare(retea=False):
	"""the search of the requested type, ongoing or the last finished (started by screen or web page), or None"""
	return _cautari.get('retea' if retea else 'local')


_CONTROL_MAXIM = 1024 * 1024
# how much to extract at most from a tar to reach control: no limit, a 1 MB control.tar.gz full of the same
# byte (or an old .ipk, tar.gz, with large data before its control) held the interface for tens of seconds,
# for each file in the From file tab (getmembers() extracted everything)
_TAR_MAXIM = 16 * 1024 * 1024
_ERORI_ARHIVA = (tarfile.TarError, OSError, EOFError, ValueError, zlib.error)
try:
	import lzma
	_ERORI_ARHIVA += (lzma.LZMAError,)
except ImportError:
	pass


def _membri(t):
	"""members of a tar, one by one, up to _TAR_MAXIM extracted bytes"""
	for m in t:
		yield m
		if m.offset_data + max(0, m.size) > _TAR_MAXIM:
			return


def _control_din_tar(date):
	try:
		with tarfile.open(fileobj=io.BytesIO(date), mode='r:*') as t:
			for m in _membri(t):
				if m.isfile() and m.name.lstrip('./') == 'control' and m.size <= 65536:
					fh = t.extractfile(m)
					if fh is not None:
						text = fh.read().decode('utf-8', 'replace')
						strofe = strofe_din_text(text)
						return strofe[0] if strofe else {}
	except _ERORI_ARHIVA:
		pass
	return {}


def citeste_control_ipk(cale):
	"""fields from control of an .ipk (ar like Debian or tar.gz like old opkg-build), keys in lowercase;
	{} if the file cannot be read. Nothing is unpacked to disk and nothing is run from the package."""
	try:
		with open(cale, 'rb') as fh:
			cap = fh.read(8)
			if cap == b'!<arch>\n':
				for _k in range(16):         # an .ipk has 3 members; thousands of headers in a file do not hold the interface
					antet = fh.read(60)
					if len(antet) < 60:
						break
					nume = antet[:16].strip().rstrip(b'/').decode('ascii', 'replace')
					try:
						marime = int(antet[48:58].strip() or b'0')
					except ValueError:
						break
					if nume.startswith('control.tar') and 0 < marime <= _CONTROL_MAXIM:
						return _control_din_tar(fh.read(marime))
					fh.seek(marime + (marime % 2), 1)
				return {}
			fh.seek(0)
			with tarfile.open(fileobj=fh, mode='r:*') as t:
				for m in _membri(t):
					if m.isfile() and m.name.lstrip('./').startswith('control.tar') and 0 < m.size <= _CONTROL_MAXIM:
						date = t.extractfile(m)
						if date is not None:
							return _control_din_tar(date.read())
	except _ERORI_ARHIVA:
		pass
	return {}


class FisierIpk(object):
	"""a package from a file: path, size and what the control file says (only for display)"""

	def __init__(self, cale, marime=0, data=0, retea=False, radacina='/'):
		self.cale = cale                # the true path (may have surrogates, see utf8), for opkg
		self.marime = marime
		self.data = data
		self.retea = retea              # found in a network location (user-requested search) the
		# name and path for the screen; a name that is not UTF-8 cannot be given to the interface or to opkg
		self.utf8 = e_utf8(cale)
		self.nume_fisier = _curat(os.path.basename(cale), 255)
		self.cale_text = _curat(cale, 400)
		control = citeste_control_ipk(_cale(radacina, cale))
		nume = control.get('package', '')
		self.nume = nume if nume_valid(nume) else ''
		self.versiune_control = control.get('version', '')
		self.versiune = _curat(self.versiune_control, 40)
		self.licenta = licenta_pachet(control)
		self.arhitectura = _curat(control.get('architecture', ''), 40)
		rezumat, extins = _text_descriere(control) if control else ('', '')
		self.rezumat = _curat(rezumat, 120)
		self.descriere = _curat(extins, 600)
		self.depinde = _dependente(control.get('depends', ''))
		# 0.7.6 (EX2): Entire Depends, with requested versions (depends above keeps only the name, for the screen): after it,
		# Extensions finds out if the file requires a newer version of the image (HdsExtensiiLucru.imagineTrasaFisier)
		self.depinde_text = _curat(control.get('depends', ''), 4000)
		self.citit = bool(self.nume)
		# package only for Python 2 (0.6.8): Components/HdsPython2.Verdict, found on the search thread (verificaPython2) or,
		# if it didn't manage, at installation confirmation; None = not yet verified
		self._citire = _cale(radacina, cale)
		self.verdict = None
		if control:
			v = H.din_control(control)
			if v.python2:
				self.verdict = v

	def verificaPython2(self, timp_maxim=H.TIMP_MAXIM, refa=False):
		"""the verdict after control and content (only once; `refa`: once more when the first read stopped at a
		limit without an answer); only read, nothing run"""
		v = self.verdict
		if v is None or (refa and v.taiat and v.python2 is None):
			self.verdict = H.din_ipk(self._citire, timp_maxim=timp_maxim)
		return self.verdict

	@property
	def python2(self):
		"""(code, detail) of the reason when the file is only for Python 2, otherwise None (and when not verified)"""
		v = self.verdict
		return v.motiv if v is not None and v.python2 else None

	@property
	def dependinte_py2(self):
		"""0.7.4: Python 2 packages requested in Depends (after verification; at installation, python3 pairs are put in place)"""
		v = self.verdict
		return list(v.dependinte) if v is not None and not v.python2 else []

	@property
	def titlu(self):
		if esteLimba(self.nume):
			return numeLimba(self.nume)
		if self.rezumat and len(self.rezumat) <= 40:
			return self.rezumat
		if self.nume:
			scurt = nume_scurt(self.nume).replace('-', ' ')
			return scurt[:1].upper() + scurt[1:]
		return self.nume_fisier

	@property
	def categorie(self):
		return categorie_din_nume(self.nume) if self.nume else 'altele'


# ---------------------------------------------------------------- opkg output, in plain language

_RE_DESCARC = re.compile(r'^Downloading (\S+?)\.?$')
_RE_INSTALEZ = re.compile(r'^Installing (\S+) \(([^)]*)\)')
_RE_ACTUALIZEZ = re.compile(r'^Upgrading (\S+) (?:on \S+ )?from (\S+) to (\S+?)\.{0,3}$')
_RE_STERG = re.compile(r'^Removing (?:package )?(\S+)')
_RE_CONFIGUREZ = re.compile(r'^Configuring (\S+?)\.?$')
_RE_LA_ZI = re.compile(r'^Package (\S+) \(([^)]*)\) installed in \S+ is up to date')
_RE_DEPENDENT = re.compile(r'^\*\s*print_dependents_warning:\s+(\S+)$')
_RE_LISTA = re.compile(r'^(?:Updated source |Updated list of available packages in \S+/)\'?([A-Za-z0-9_.\-]+?)\'?\.?$')


def _baza_adresei(adresa):
	a = adresa.rstrip('/')
	return a.rsplit('/', 1)[-1] or a


def cu_versiune(titlu, versiune):
	"""the title with the version after it ("DAB+ from satellite 0.1.6"); when the title already has the version ("Radio online
	0.2.5"), only the title. Same rule as HdsExtensiiLucru.numeCuVersiune (INS2, 0.8.0)."""
	v = (versiune or '').split(':')[-1]
	baza = v.rsplit('-', 1)[0] if re.search(r'-r[0-9]', v) else v
	cifre = re.findall(r'[0-9]+', baza)
	titlu = titlu or ''
	if not cifre or '.'.join(cifre[:2]) in titlu:
		return titlu
	return ('%s %s' % (titlu, baza)).strip()


def linie_jurnal(linie, titluri=None, fisier=False):
	"""(type, text) for the short progress log: type 'step', 'error' or '' (pointless line here). The text
	from the opkg output is only displayed (cleaned of control characters). `titluri`: package name -> title shown
	in the list, so the log speaks about "DAB+ from satellite", not about enigma2-plugin-extensions-hdsdab."""
	titluri = titluri or {}

	def t(nume):
		return titluri.get(nume) or nume_scurt(nume)
	# OPK1: lines of the image itself (Components/HdsSurseOpkg.PREFIX_NOTA), already translated
	if isinstance(linie, str) and linie.startswith(PREFIX_NOTA):
		return 'pas', _curat(linie[len(PREFIX_NOTA):], 200)
	l = _curat(linie, 200)
	if not l or l == 'Collected errors:':
		return '', ''
	# at an opkg update, it removes old files that the new package no longer has ("Removing obsolete file X."): it is not
	# the deletion of a package (the line would have been "Deleting obsolete")
	if l.startswith('Removing obsolete file'):
		return '', ''
	m = _RE_DESCARC.match(l)
	if m:
		fisier = _baza_adresei(m.group(1))
		nume = fisier.split('_', 1)[0]
		if fisier.endswith('.ipk') and nume in titluri:
			return 'pas', _t('Se descarcă %s') % titluri[nume]
		if fisier.startswith('Packages'):
			return 'pas', _t('Se descarcă lista de la %s') % (gazda(m.group(1)) or fisier)
		return 'pas', _t('Se descarcă %s') % fisier
	m = _RE_ACTUALIZEZ.match(l)
	if m:
		return 'pas', _t('Se actualizează %s de la %s la %s') % (t(m.group(1)), m.group(2), m.group(3))
	m = _RE_INSTALEZ.match(l)
	if m:
		# INS2 (0.8.0): the title from the feed sometimes has the version ("Radio online 0.2.5"); it is not written twice anymore
		return 'pas', _t('Se instalează %s') % cu_versiune(t(m.group(1)), m.group(2))
	m = _RE_STERG.match(l)
	if m:
		return 'pas', _t('Se șterge %s') % t(m.group(1).rstrip('.'))
	m = _RE_CONFIGUREZ.match(l)
	if m:
		return 'pas', _t('Se configurează %s') % t(m.group(1))
	m = _RE_LA_ZI.match(l)
	if m:
		return 'pas', _t('%s %s este deja la zi') % (t(m.group(1)), m.group(2))
	m = _RE_LISTA.match(l)
	if m:
		return 'pas', _t('Lista feedului %s este la zi') % m.group(1)
	if l.startswith('Signature check'):
		return 'pas', _t('Semnătura listei a fost verificată')
	# lines that only repeat the error already stated (the reason is on the line before); opkg's texts, in English
	# whatever the menu language: compared, not translated (no _t)
	for zgomot in ('Cannot install package', 'Failed to unpack data', 'These might cease to work', 'Force removal of',
			'force-removal-of-dependent', 'with --force', "Couldn't retrieve", 'No packages removed', 'Collected errors'):
		if zgomot in l:
			return '', ''
	m = _RE_DEPENDENT.match(l)
	if m:
		return 'eroare', _t('Are nevoie de el: %s') % t(m.group(1))
	motiv = motiv_eroare([l], implicit='', ceas=False, fisier=fisier)
	if motiv or l.startswith('*') or 'error' in l.lower() or 'fail' in l.lower():
		return 'eroare', motiv or l.lstrip('* ')
	return '', ''


def _ceas_scurt(linii):
	""""Clock is behind" in a line (Components/HdsCeasHttps.py) when opkg could not verify the source certificate due to
	the receiver's clock (opkg with wget -q says only "wget returned 5"); otherwise None."""
	try:
		from Components import HdsCeasHttps
		return HdsCeasHttps.scurt(list(linii))
	except Exception:
		return None


# opkg's downloads (wget): "wget returned 8" = the server responded with an error (e.g., 404 for a list that does not exist on the
# server, as was the external plugin feed on a processor without a folder); 4 = network, 5 = certificate. When the server responded, the
# internet is working, so the internet message would be untrue. A network line in the same output leaves the internet message.
_RE_SERVER_EROARE = re.compile(r'failed to download (\S+?),? wget returned 8\b')
_RE_RETEA = re.compile(r'wget returned [45]\b|network is unreachable|bad address|could not resolve|timed out|connection refused')
# opkg update lines for a successfully downloaded list (same as _RE_LISTA, below, on the lowercase text)
_RE_LISTA_DESCARCATA = re.compile(r"updated source |updated list of available packages in ")


def _server_a_raspuns(t):
	"""'list' when the server responded with an error to a package list (Packages, Packages.gz), 'package' for an .ipk, None
	otherwise (and when the output also has a network line). `t`: opkg's output, in lowercase."""
	adrese = _RE_SERVER_EROARE.findall(t)
	if not adrese or _RE_RETEA.search(t):
		return None
	if any(a.rstrip('.').endswith('.ipk') for a in adrese):
		return 'pachet'
	return 'lista'


_RE_POSTINST = re.compile(r'(?:package ["\x27]([a-z0-9+.-]+)["\x27] postinst script|'
	 r'opkg_configure: ([a-z0-9+.-]+)\.postinst) returned(?: status)? [1-9][0-9]*\b')
_RE_CONFIGURARE = re.compile(r'(?:^|\s)configuring ([a-z0-9+.-]+?)\.?\s*$')


def _motiv_configurare(linii):
	"""Each failed postinst with its messages, including when opkg collects errors at the end."""
	nume, sectiuni, activ = [], {}, None
	for linie in linii:
		mic = linie.lower()
		m = _RE_CONFIGURARE.search(mic)
		if m:
			activ = m.group(1)
			sectiuni.setdefault(activ, [])
			continue
		m = _RE_POSTINST.search(mic)
		if m:
			n = m.group(1) or m.group(2)
			if n not in nume:
				nume.append(n)
		elif activ is not None:
			sectiuni[activ].append(mic)
	if not nume:
		return ''
	texte = []
	for n in nume:
		# Without delimiters and with a single package, opkg's old output is unambiguous.
		context = '\n'.join(sectiuni.get(n, ())) if sectiuni else ('\n'.join(linii).lower() if len(nume) == 1 else '')
		if 'install script not found' in context:
			text = _t('Configurarea pachetului %s a eșuat: lipsește un script de instalare.')
		elif 'unsupported version of python' in context:
			text = _t('Configurarea pachetului %s a eșuat: instalatorul a raportat o problemă cu versiunea Python a imaginii.')
		elif 'update-alternatives:' in context and 'exists and is not a link' in context:
			text = _t('Configurarea pachetului %s a eșuat: un fișier existent blochează legătura executabilului. Fișierul a fost păstrat.')
		elif "can't stat" in context and 'no such file or directory' in context:
			text = _t('Configurarea pachetului %s a eșuat: lipsește un fișier cerut de instalator.')
		elif re.search(r'(?:wget|curl).*server returned error|http/[0-9.]+ [45][0-9]{2}\b', context):
			text = _t('Configurarea pachetului %s a eșuat: serverul folosit de instalator a răspuns cu o eroare.')
		else:
			text = _t('Configurarea pachetului %s a eșuat. Detaliile sunt în jurnalul extensiilor.')
		texte.append(text % n)
	return '\n'.join(texte)


def detaliu_descarcare(linii, conf=None):
	"""The missing package and the source file, without URL, account, password or assumptions about HTTP."""
	rez = []
	text = '\n'.join(linii)
	for m in re.finditer(_RE_SERVER_EROARE.pattern, text, re.I):
		adresa = m.group(1).rstrip(',.')
		try:
			fisier = posixpath.basename(urlsplit(adresa).path)
		except ValueError:
			continue
		parti = fisier.rsplit('_', 2)
		if len(parti) != 3 or not fisier.endswith('.ipk') or not nume_valid(parti[0]):
			continue
		pachet = parti[0]
		potrivite = [(len(baza), nume) for nume, baza in (getattr(conf, 'surse', ()) or ())
			if adresa.startswith(baza.rstrip('/') + '/')]
		fisier_sursa = ''
		if potrivite:
			nume = max(potrivite)[1]
			fisier_sursa = os.path.basename((getattr(conf, 'fisier_sursa', {}) or {}).get(nume, ''))
		if fisier_sursa and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}\.conf', fisier_sursa):
			rand = _t('Nu am putut descărca pachetul %s din sursa %s.') % (pachet, fisier_sursa)
		else:
			rand = _t('Nu am putut descărca pachetul %s.') % pachet
		if rand not in rez:
			rez.append(rand)
	return '\n'.join(rez[:4])


# PKG1412A (14.12.2026, FEX1412E, jamp: Custom IPTV Archive Maker Pro 9.0 from USB): outputs of opkg 0.10.0 with libsolv from
# the image (tested under qemu-arm with runda-0013/PKG1412A/proba_opkg.sh). A local .ipk never comes "from feed":
# - same version already installed: "Refusing to load file '<path>' as it matches the installed version of <name> (<ver>)."
#   plus "No candidates to install <path>" (planFisier now puts --force-reinstall, so it only arrives here from other places);
# - missing dependency: "nothing provides <dep>[ >= <ver>] needed by <name>-<ver>.<arch>" (opkg says only the first one, on the problem);
# - different architecture: "package <name>-<ver>.<arch> does not have a compatible architecture"; without Architecture: "is not
#   installable";
# - missing file (stick removed): "No candidates to install <path>"; a name without a list: "No candidates to install <name>".
_RE_ACEEASI_VERSIUNE = re.compile(r"refusing to load file '[^']*' as it matches the installed version of (\S+) \(([^)]*)\)", re.I)
_RE_NIMIC_NU_OFERA = re.compile(r'nothing provides (.+?) needed by \S+', re.I)
_RE_ALT_PROCESOR = re.compile(r'package (\S+) does not have a compatible architecture', re.I)
# Keep paths with spaces intact. Older opkg messages quote the name instead of adding " (null)!".
_RE_FARA_CANDIDATI = re.compile(
	r'\b(no candidates to install|unknown package|cannot find package)[ \t:]+(.+?)(?: \(null\))?[!.]?[ \t\r]*$', re.I | re.M)


def _motiv_solver(text, fisier, complet=True):
	"""reason from the opkg solver errors (libsolv) or '' (see above). `fisier`: the job was installing a local .ipk, so a name
	without candidates is a dependency of it, not an extension missing from the feed. full: the entire output, not just one line."""
	m = _RE_ACEEASI_VERSIUNE.search(text)
	if m:
		return _t('Versiunea %s a extensiei %s este deja instalată.') % (m.group(2), m.group(1))
	lipsa = []
	for m in _RE_NIMIC_NU_OFERA.finditer(text):
		d = m.group(1).strip()
		if d not in lipsa:
			lipsa.append(d)
	if lipsa:
		return _t('Extensia are nevoie de %s, care nu se află în feedurile receptorului.') % ', '.join(lipsa[:4])
	m = _RE_ALT_PROCESOR.search(text)
	if m:
		return _t('Extensia este făcută pentru alt procesor (%s), nu pentru acest receptor.') % m.group(1).rsplit('.', 1)[-1]
	if re.search(r'package \S+ is not installable', text, re.I):
		return _t('Extensia nu este făcută pentru acest receptor.')
	for m in _RE_FARA_CANDIDATI.finditer(text):
		candidat = m.group(1).lower() == 'no candidates to install'
		if not fisier and not candidat:
			continue
		x = m.group(2).strip("'\"")
		if x.startswith('/') or x.lower().endswith('.ipk'):
			# Only a full solver report distinguishes a missing file from a rejected version.
			if complet and candidat:
				return _t('Fișierul %s nu se mai găsește. Verifică dacă stickul sau discul este încă conectat.') % posixpath.basename(x)
			return _t('Fișierul %s nu a putut fi încărcat.') % posixpath.basename(x)
		if fisier and nume_valid(x.lower()):
			return _t('Extensia are nevoie de %s, care nu se află în feedurile receptorului.') % x
	return ''


_EXTRAGERE_IPK = re.compile(r'\bpkg_extract(?:_[a-z_]+)?:\s*(.*)', re.I)


def extragere_esuata(linii, cale=None):
	"""During installation with dependencies, another defective archive does not identify the chosen IPK."""
	for linie in linii:
		m = _EXTRAGERE_IPK.search(linie)
		if m and (not cale or m[1].rstrip().rstrip('.').endswith("from package '%s'" % cale)):
			return True
	return False


def _motiv_principal(linii, implicit, ceas, fisier=False):
	"""the most likely reason for an opkg error, stated simply. clock: also "clock is behind" (screen status
	line); log lines (linie_jurnal) do not require it. file: the job was installing a local .ipk (PKG1412A)."""
	t = '\n'.join(linii).lower()
	if 'no space left' in t or 'only have' in t and 'available' in t:
		return _t('Nu mai este loc în memoria receptorului.')
	if re.search(r'\bwget returned 3\b', t):
		return _t('Descărcarea a eșuat la citirea sau scrierea fișierului pe receptor.')
	if 'could not obtain administrative lock' in t or 'could not lock' in t:
		return _t('Altă instalare rulează acum. Încearcă din nou peste un minut.')
	if extragere_esuata(linii) and not any(e in t for e in ('read-only file system', 'permission denied', 'input/output error')):
		return _t('Fișierul .ipk este deteriorat. Descarcă-l din nou.')
	if ceas:
		m = _ceas_scurt(linii)
		if m:
			return m
	if 'is depended upon by' in t or 'dependent' in t and 'remove' in t:
		return _t('Alte extensii au nevoie de aceasta. Șterge-le întâi pe ele.')
	solver = _motiv_solver('\n'.join(linii), fisier, complet=ceas)
	if solver:
		return solver
	if not fisier and ('unknown package' in t or 'cannot find package' in t or 'no candidates to install' in t):
		return _t('Extensia nu se mai află în feed. Descarcă din nou lista (tasta albastră).')
	if 'incompatible with the architectures' in t or 'not compatible with' in t:
		return _t('Extensia nu este făcută pentru acest receptor.')
	if 'signature' in t and ('fail' in t or 'invalid' in t or 'bad' in t):
		return _t('Semnătura feedului nu se potrivește. Extensia nu a fost instalată.')
	if 'mismatch' in t or 'truncated input file' in t:
		# 'Truncated input file': archive half-downloaded (line 816, tester logs from 31.10)
		return _t('Fișierul descărcat este deteriorat. Încearcă din nou.')
	server = _server_a_raspuns(t)
	if server == 'lista':
		adrese = _RE_SERVER_EROARE.findall(t)
		if any(re.search(r'/file-download/[0-9]+/+/packages(?:\.gz)?$', a) for a in adrese):
			return _t('Adresa feedului indică o descărcare de fișier. Este necesară adresa listei de pachete oferită de autor.')
		if _RE_LISTA_DESCARCATA.search(t):
			return _t('Serverul a răspuns cu o eroare la o listă de pachete. Alte liste s-au descărcat.')
		return _t('Serverul a răspuns cu o eroare la lista de pachete. Accesul poate fi refuzat sau lista poate lipsi.')
	if server == 'pachet':
		return _t('Serverul a răspuns cu o eroare la descărcarea extensiei. Accesul poate fi refuzat sau fișierul poate lipsi.')
	# opkg download errors remain priority. A wget from postinst does not say, however,
	# that the receiver's internet is off: the installer's server may refuse the request.
	configurare = _motiv_configurare(linii)
	if configurare and not _RE_RETEA.search(t) and 'failed to download' not in t:
		return configurare
	if 'failed to download' in t or 'wget' in t or 'curl' in t or 'download failed' in t or 'network is unreachable' in t \
			or 'bad address' in t or 'could not resolve' in t or 'timed out' in t or 'connection refused' in t:
		return _t('Nu s-a putut descărca. Verifică legătura la internet.')
	if 'clash' in t or 'file conflicts' in t:
		return _t('Extensia ar scrie peste fișierele alteia. Nu a fost instalată.')
	if 'malformed' in t or 'error unpacking' in t or 'not a valid' in t or 'failed to extract' in t:
		return _t('Fișierul extensiei nu se poate citi.')
	if 'not installed' in t and 'remove' in t:
		return _t('Extensia nu este instalată.')
	if re.search(r'postinst(?: script)? returned(?: status)? [1-9][0-9]*\b', t):
		if configurare:
			return configurare
		return _t('Configurarea unui pachet a eșuat. Detaliile sunt în jurnalul extensiilor.')
	return _t(implicit)


def _liste_indisponibile(linii, surse):
	"""Identify only the lists reported as failed, without reads or access addresses."""
	rez = []
	for m in re.finditer(r'failed to download (\S+?),? wget returned [0-9]+\b', '\n'.join(linii), re.I):
		adresa = m.group(1).rstrip(',.')
		try:
			parti = urlsplit(adresa)
		except ValueError:
			continue
		if posixpath.basename(parti.path).lower() not in ('packages', 'packages.gz'):
			continue
		potrivite = [(len(baza), nume) for nume, baza in surse
			if adresa.startswith(baza.rstrip('/') + '/') and re.fullmatch(r'[A-Za-z0-9_.+\-]{1,120}', nume)]
		if potrivite:
			nume = max(potrivite)[1]
		else:
			# Without published configuration: only host and list name, without account,
			# password, parameters or fragments of the source address.
			nume = '%s/%s' % (gazda(adresa), posixpath.basename(parti.path))
		if nume not in rez:
			rez.append(nume)
	return rez


def motiv_eroare(linii, implicit=N_('Operațiunea nu a reușit.'), ceas=True, fisier=False):
	"""Priority reason and independent defects, common to screen and page. The
	validated inventory summary remains until the next opkg command. It is
	not re-read on UI, nor at asynchronous result display. The line log
	(ceas=False) does not repeat package status at every line. file: the job was
	installing a local .ipk (PKG1412A): a package not found is a dependency of the file, not the extension from the feed.
	"""
	linii = list(linii)
	motiv = _motiv_principal(linii, implicit, ceas, fisier)
	if not ceas:
		return motiv
	surse, incomplete = (), ()
	if _diagnostic_pregatit is not None and _diagnostic_pregatit[0] == _generatie_strofe:
		surse, incomplete = _diagnostic_pregatit[1]
	texte = [motiv] if motiv else []
	liste = _liste_indisponibile(linii, surse)
	if liste:
		texte.append(_t('Liste indisponibile: %s.') % ', '.join(liste))
	configurare = _motiv_configurare(linii)
	if configurare and configurare != motiv:
		texte.append(configurare)
	# An identified postinst already states that package's status. Other incomplete
	# installations remain distinct, even if opkg update does not mention them.
	configurate = set((m.group(1) or m.group(2)) for linie in linii for m in _RE_POSTINST.finditer(linie.lower()))
	for nume in incomplete:
		if nume not in configurate:
			if any('failed to download' in linie.lower() for linie in linii):
				texte.append(_t('Instalarea pachetului %s este incompletă. După rezolvarea erorilor de descărcare, reîncearcă instalarea din Extensii.') % nume)
			else:
				texte.append(_t('Instalarea pachetului %s este incompletă. Reîncearcă instalarea din Extensii.') % nume)
	return '\n'.join(texte)
